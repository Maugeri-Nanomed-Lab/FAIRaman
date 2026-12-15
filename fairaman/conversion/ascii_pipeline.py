"""
Conversion pipeline — ASCII/TXT batch mode.

Two layers:
    convert_ascii_batch() — pure logic. Takes plain paths/booleans, returns a
                             ConversionResult. No Tkinter dependency.
    run_conversion_txt()  — thin GUI wrapper around convert_ascii_batch().
"""

import traceback
from pathlib import Path
from typing import Callable, Optional

import tkinter as tk
from tkinter import ttk, messagebox

from fairaman.metadata_management import (
    _load_metadata_sources, _assemble_flat_data, match_excel_rows,
    check_core_fields, _flat_data_by_stem,
)
from fairaman.validation import verify_conversion, verify_metadata
from fairaman.readers.ascii_reader import process_txt_spectrum
from fairaman.writers.hdf5_writer import write_hdf5_nexus, export_json, export_csv
from fairaman.gui_helpers import _show_completion_report, _confirm_match_report, _confirm_core_report
from fairaman.conversion.wdf_pipeline import ConversionResult

def _list_ascii_files(spectra_dir, txt_path) -> list:
    spectra_dir = Path(spectra_dir)
    meta_resolved = Path(txt_path).resolve()
    spectra_files = [
        p for p in spectra_dir.glob("*.txt") if p.resolve() != meta_resolved
    ]
    spectra_files += sorted(spectra_dir.glob("*.csv"))
    spectra_files += sorted(spectra_dir.glob("*.dat"))
    return spectra_files


def convert_ascii_batch(
    spectra_dir: Path,
    txt_path: Path,
    out_dir: Path,
    txt_meta,
    excel_map,
    filename_col,
    empty_row,
    frames,
    write_hdf5: bool = True,
    write_json: bool = False,
    write_csv: bool = False,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
) -> ConversionResult:
    """
    Convert every ASCII spectral file (.txt/.csv/.dat) in `spectra_dir` into
    the requested output formats. `txt_path` (the metadata TXT file) is
    excluded from the input list even if it lives in the same folder.

    See `convert_wdf_batch` for the meaning of the shared parameters.

    Raises
    ------
    ValueError
        If `spectra_dir` doesn't exist or contains no spectral files.
    """
    spectra_dir = Path(spectra_dir)
    out_dir = Path(out_dir)

    if not spectra_dir.is_dir():
        raise ValueError(f"Invalid spectra directory: {spectra_dir}")

    out_dir.mkdir(parents=True, exist_ok=True)

    spectra_files = _list_ascii_files(spectra_dir, txt_path)

    if not spectra_files:
        raise ValueError(
            f"No spectral files (.txt/.csv/.dat) found in: {spectra_dir}"
        )

    total, success_count, failed = len(spectra_files), 0, []

    match_report = None
    if filename_col:
        match_report = match_excel_rows([f.stem for f in spectra_files], excel_map)
        print("[FAIRaman] Excel matching report:\n" + match_report.summary())

    for idx, sp_path in enumerate(spectra_files, 1):
        try:
            if progress_callback is not None:
                progress_callback(idx, total, sp_path.name)

            stem = sp_path.stem

            if filename_col:
                excel_row = match_report.assignments.get(stem)
                if stem in match_report.ambiguous:
                    msg = (
                        f"{sp_path.name}: ambiguous Excel match, candidates: "
                        f"{match_report.ambiguous[stem]}. Rename the file or "
                        f"the Excel key so that exactly one row matches."
                    )
                    failed.append(msg)
                    print(f"[FAIRaman] SKIP {stem}: {msg}")
                    continue
                if excel_row is None:
                    msg = f"{sp_path.name}: no Excel row matched stem='{stem}'."
                    failed.append(msg)
                    print(f"[FAIRaman] SKIP {stem}: {msg}")
                    continue
            else:
                excel_row = empty_row

            flat_data = _assemble_flat_data(txt_meta, excel_row, frames)
            metadata  = {"flat_data": flat_data, "excel_row": excel_row,
                         "txt_meta": txt_meta}
            spec_data = process_txt_spectrum(sp_path)

            if write_hdf5:
                h5_path = out_dir / f"{stem}.h5"
                write_hdf5_nexus(h5_path, spec_data, metadata)

                ok, issues = verify_conversion(spec_data, h5_path, source_path=sp_path)
                print(f"[FAIRaman] Spectral check {sp_path.name}: "
                      f"{'OK' if ok else 'FAILED'}")

                excel_mapping = (frames["excel"].get_mapping()
                                 if "excel" in frames else {})
                
                meta_ok, meta_issues = verify_metadata(
                    h5_path, metadata["flat_data"], excel_row, excel_mapping
                )
                print(f"[FAIRaman] Metadata check {sp_path.name}: "
                      f"{'OK' if meta_ok else 'FAILED'}")

                if not ok or not meta_ok:
                    msg = ""
                    if not ok:
                        msg += ("Spectral check failed:\n  - "
                                + "\n  - ".join(issues) + "\n")
                    if not meta_ok:
                        msg += ("Metadata check failed:\n  - "
                                + "\n  - ".join(meta_issues))
                    raise ValueError(msg)
                print(f"[FAIRaman] ✅ {sp_path.name} → {h5_path.name}")

            if write_json:
                export_json(metadata, out_dir / f"{stem}.json")
            if write_csv:
                export_csv(spec_data, out_dir / f"{stem}.csv")

            success_count += 1

        except Exception as exc:
            failed.append(f"{sp_path.name}: {exc}")
            print(f"[FAIRaman] ERROR processing {sp_path.name}:")
            traceback.print_exc()

    return ConversionResult(total=total, success_count=success_count,
                             failed=failed, out_dir=out_dir)


def run_conversion_txt(state: dict, frames: dict,
                        var_hdf5: tk.BooleanVar, var_json: tk.BooleanVar,
                        var_csv: tk.BooleanVar, progress_var: tk.StringVar,
                        progress_bar: ttk.Progressbar, root: tk.Tk,
                        var_validate: "tk.BooleanVar | None" = None) -> None:
    """
    GUI wrapper: reads Tkinter state/widgets, runs `convert_ascii_batch`,
    and reports the outcome via the progress bar and dialogs.
    """
    if not all(state["paths"].get(k) for k in ("spectra_dir", "txt", "out")):
        messagebox.showerror(
            "Error",
            "Please select: Spectra folder, Metadata TXT file, Output folder."
        )
        return

    try:
        txt_meta, _, excel_map, filename_col, empty_row = (
            _load_metadata_sources(state, frames)
        )
    except Exception as exc:
        messagebox.showerror("Error", f"Could not load metadata:\n{exc}")
        return

    if filename_col and Path(state["paths"]["spectra_dir"]).is_dir():
        stems = ([f.stem for f in _list_ascii_files(state["paths"]["spectra_dir"],
                                                state["paths"]["txt"])]
             if Path(state["paths"]["spectra_dir"]).is_dir() else [])
        match_report = match_excel_rows(stems, excel_map) if filename_col else None
        if match_report is not None and not _confirm_match_report(match_report):
            progress_var.set("Conversion cancelled.")
            return

    if var_validate is not None and var_validate.get():
        core_report = check_core_fields(
            _flat_data_by_stem(stems, match_report, txt_meta, empty_row, frames)
        )
        print("[FAIRaman] " + core_report.summary())
        if not _confirm_core_report(core_report):
            progress_var.set("Conversion cancelled.")
            return

    def _on_progress(idx: int, total: int, filename: str) -> None:
        progress_bar["maximum"] = total
        progress_var.set(f"Processing {idx}/{total}: {filename}")
        progress_bar["value"] = idx
        root.update_idletasks()

    try:
        result = convert_ascii_batch(
            spectra_dir=state["paths"]["spectra_dir"],
            txt_path=state["paths"]["txt"],
            out_dir=state["paths"]["out"],
            txt_meta=txt_meta,
            excel_map=excel_map,
            filename_col=filename_col,
            empty_row=empty_row,
            frames=frames,
            write_hdf5=var_hdf5.get(),
            write_json=var_json.get(),
            write_csv=var_csv.get(),
            progress_callback=_on_progress,
        )
    except ValueError as exc:
        messagebox.showerror("Error", str(exc))
        return

    _show_completion_report(progress_var, result.success_count, result.total,
                             result.failed, result.out_dir)