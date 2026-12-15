"""
Conversion pipeline — WDF batch mode.

Two layers:
    convert_wdf_batch()  — pure logic. Takes plain paths/booleans, returns a
                            ConversionResult. No Tkinter dependency — usable
                            from a script, notebook, or another GUI.
    run_conversion_wdf() — thin GUI wrapper. Reads Tkinter widgets/state,
                            calls convert_wdf_batch(), updates the progress
                            bar, and shows dialogs.
"""

import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import tkinter as tk
from tkinter import ttk, messagebox

from fairaman.metadata_management import (
    _assemble_flat_data, _load_metadata_sources, match_excel_rows,
    check_core_fields, _flat_data_by_stem, WDF_AUTO_FILLED,
)
from fairaman.gui_helpers import _show_completion_report, _confirm_match_report, _confirm_core_report
from fairaman.readers.wdf_reader import process_wdf
from fairaman.validation import verify_conversion, verify_metadata
from fairaman.writers.hdf5_writer import write_hdf5_nexus, export_json, export_csv

@dataclass
class ConversionResult:
    """Outcome of a batch conversion run."""
    total: int
    success_count: int
    failed: list = field(default_factory=list)
    out_dir: Optional[Path] = None

def _list_wdf_files(wdf_dir) -> list:
    return sorted({f for f in Path(wdf_dir).glob("*") if f.suffix.lower() == ".wdf"})


def convert_wdf_batch(
    wdf_dir: Path,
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
    Convert every WDF file in `wdf_dir` into the requested output formats.

    Parameters
    ----------
    wdf_dir
        Folder containing the .wdf files to convert.
    out_dir
        Folder where outputs are written (created if missing).
    txt_meta, excel_map, filename_col, empty_row, frames
        Metadata already loaded via `_load_metadata_sources` (or assembled
        by hand for non-GUI use).
    write_hdf5, write_json, write_csv
        Which output formats to produce for each file.
    progress_callback
        Optional callable `(index, total, filename) -> None`, invoked before
        each file is processed. Pass `None` for silent operation (e.g. in a
        script). A GUI wrapper can use this to update a progress bar.

    Returns
    -------
    ConversionResult
        Summary of the run: total files, successes, and per-file failures.

    Raises
    ------
    ValueError
        If `wdf_dir` doesn't exist or contains no .wdf files.
    """
    wdf_dir = Path(wdf_dir)
    out_dir = Path(out_dir)

    if not wdf_dir.is_dir():
        raise ValueError(f"Invalid WDF directory: {wdf_dir}")

    out_dir.mkdir(parents=True, exist_ok=True)

    #wdf_files = sorted({f for f in wdf_dir.glob("*") if f.suffix.lower() == ".wdf"})
    wdf_files = _list_wdf_files(wdf_dir)
    if not wdf_files:
        raise ValueError(f"No WDF files found in: {wdf_dir}")

    total, success_count, failed = len(wdf_files), 0, []

    match_report = None
    if filename_col:
        match_report = match_excel_rows([f.stem for f in wdf_files], excel_map)
        print("[FAIRaman] Excel matching report:\n" + match_report.summary())

    for idx, wdf_path in enumerate(wdf_files, 1):
        try:
            if progress_callback is not None:
                progress_callback(idx, total, wdf_path.name)

            stem = wdf_path.stem

            if filename_col:
                excel_row = match_report.assignments.get(stem)
                if stem in match_report.ambiguous:
                    msg = (
                        f"{wdf_path.name}: ambiguous Excel match, candidates: "
                        f"{match_report.ambiguous[stem]}. Rename the file or "
                        f"the Excel key so that exactly one row matches."
                    )
                    failed.append(msg)
                    print(f"[FAIRaman] SKIP {stem}: {msg}")
                    continue
                if excel_row is None:
                    msg = f"{wdf_path.name}: no Excel row matched stem='{stem}'."
                    failed.append(msg)
                    print(f"[FAIRaman] SKIP {stem}: {msg}")
                    continue
            else:
                excel_row = empty_row

            flat_data = _assemble_flat_data(txt_meta, excel_row, frames)
            metadata  = {"flat_data": flat_data, "excel_row": excel_row,
                         "txt_meta": txt_meta}
            spec_data = process_wdf(wdf_path)

            if write_hdf5:
                h5_path = out_dir / f"{stem}.h5"
                write_hdf5_nexus(h5_path, spec_data, metadata)

                ok, issues = verify_conversion(spec_data, h5_path, source_path=wdf_path)
                print(f"[FAIRaman] Spectral check {wdf_path.name}: "
                      f"{'OK' if ok else 'FAILED'}")

                excel_mapping = (frames["excel"].get_mapping()
                                 if "excel" in frames else {})
                meta_ok, meta_issues = verify_metadata(
                    h5_path, metadata["flat_data"], excel_row, excel_mapping
                )
                print(f"[FAIRaman] Metadata check {wdf_path.name}: "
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
                print(f"[FAIRaman] ✅ {wdf_path.name} → {h5_path.name}")

            if write_json:
                export_json(metadata, out_dir / f"{stem}.json")
            if write_csv:
                export_csv(spec_data, out_dir / f"{stem}.csv")

            success_count += 1

        except Exception as exc:
            failed.append(f"{wdf_path.name}: {exc}")
            print(f"[FAIRaman] ERROR processing {wdf_path.name}:")
            traceback.print_exc()

    return ConversionResult(total=total, success_count=success_count,
                             failed=failed, out_dir=out_dir)


def run_conversion_wdf(state: dict, frames: dict,
                        var_hdf5: tk.BooleanVar, var_json: tk.BooleanVar,
                        var_csv: tk.BooleanVar, progress_var: tk.StringVar,
                        progress_bar: ttk.Progressbar, root: tk.Tk,
                        var_validate: "tk.BooleanVar | None" = None) -> None:
    """
    GUI wrapper: reads Tkinter state/widgets, runs `convert_wdf_batch`,
    and reports the outcome via the progress bar and dialogs.
    """
    if not all(state["paths"].get(k) for k in ("wdf", "txt", "out")):
        messagebox.showerror(
            "Error", "Please select: WDF folder, Metadata TXT file, Output folder."
        )
        return

    try:
        txt_meta, _, excel_map, filename_col, empty_row = (
            _load_metadata_sources(state, frames)
        )
    except Exception as exc:
        messagebox.showerror("Error", f"Could not load metadata:\n{exc}")
        return

    if filename_col and Path(state["paths"]["wdf"]).is_dir():
        stems = ([f.stem for f in _list_wdf_files(state["paths"]["wdf"])]
             if Path(state["paths"]["wdf"]).is_dir() else [])
        match_report = match_excel_rows(stems, excel_map) if filename_col else None
        if match_report is not None and not _confirm_match_report(match_report):
            progress_var.set("Conversion cancelled.")
            return

    if var_validate is not None and var_validate.get():
        core_report = check_core_fields(
            _flat_data_by_stem(stems, match_report, txt_meta, empty_row, frames),
            auto_filled=WDF_AUTO_FILLED,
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
        result = convert_wdf_batch(
            wdf_dir=state["paths"]["wdf"],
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