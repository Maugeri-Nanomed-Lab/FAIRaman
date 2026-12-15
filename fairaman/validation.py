"""
fairaman/validation.py

Post-write sanity check: verifies that the data written into an HDF5/NeXus
file is numerically identical to the in-memory spectral data that was
converted, before the user is told the conversion succeeded.
"""

from pathlib import Path

import h5py
import numpy as np
import re
import pandas as pd
from fairaman.writers.hdf5_writer import compute_file_hash
from fairaman import COORDINATE_MODE_REGULAR, COORDINATE_MODE_POINTS
from fairaman.schema import NEXUS_SCHEMA, flatten_schema


def _count_source_rows(path: Path) -> tuple[int, int]:
    """Count non-empty rows and fully numeric rows of a text file,
    independently of the importer."""
    n_lines = n_numeric = 0
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            n_lines += 1
            tokens = [t for t in re.split(r"[\s,;]+", line) if t]
            try:
                [float(t) for t in tokens]
                n_numeric += 1
            except ValueError:
                pass
    return n_lines, n_numeric


def _check_against_source(f, data_grp, source_path: Path, rs_h5) -> list[str]:
    """Checks that compare the HDF5 output with the original source file."""
    issues = []

    # 1. Checksum of the source file
    if "HASH" in f:
        stored = f["HASH"][()]
        if isinstance(stored, bytes):
            stored = stored.decode()
        if compute_file_hash(source_path) != stored:
            issues.append("stored checksum does not match the source file")
    else:
        issues.append("checksum of the source file is missing from the HDF5 output")

    # 2. Raman shift axis must not contain repeated values
    if rs_h5.size > 1 and np.unique(rs_h5).size != rs_h5.size:
        issues.append("Raman shift axis contains repeated values "
                      "(the file layout may have been misinterpreted)")

    # 3. Text files: number of data rows in the source file
    if source_path.suffix.lower() in (".txt", ".csv", ".dat"):
        n_lines, n_numeric = _count_source_rows(source_path)
        if n_lines - n_numeric > 1:
            issues.append(f"source file contains {n_lines - n_numeric - 1} "
                          f"non-numeric rows besides the header")
        n_wn = rs_h5.size
        n_spec = int(data_grp.attrs.get("spectral_count", -1))
        if n_numeric not in (n_wn, n_spec * n_wn, n_spec):
            issues.append(f"source file has {n_numeric} data rows, which does not "
                          f"match the HDF5 output ({n_spec} spectra x {n_wn} values)")
    return issues


def verify_conversion(data: dict, h5_path: Path, source_path: Path = None,
                       rtol: float = 1e-6, atol: float = 1e-9) -> tuple[bool, list[str]]:
    """
    Compare the spectral data just written to `h5_path` against the original
    in-memory canonical dictionary (`data`, as returned by `process_wdf` /
    `process_txt_spectrum`).

    Returns
    -------
    (ok, issues) : tuple[bool, list[str]]
        `ok` is True only if every check passes. `issues` lists every
        mismatch found, for reporting to the user.
    """
    issues: list[str] = []

    try:
        with h5py.File(h5_path, "r") as f:
            entry = f["ENTRY"]
            data_grp = entry["data"]

            # ── Raman shift axis ──────────────────────────────────────────
            rs_h5 = np.asarray(data_grp["raman_shift"][()], dtype=np.float64)
            rs_orig = np.asarray(data["raman_shift"], dtype=np.float64)
            if rs_h5.shape != rs_orig.shape:
                issues.append(
                    f"raman_shift shape mismatch: h5={rs_h5.shape} orig={rs_orig.shape}"
                )
            elif not np.allclose(rs_h5, rs_orig, rtol=rtol, atol=atol, equal_nan=True):
                issues.append("raman_shift values differ between HDF5 and original data")

            # ── Geometry mode ─────────────────────────────────────────────
            mode = data.get("coordinate_mode", COORDINATE_MODE_POINTS)
            h5_mode = data_grp.attrs.get("coordinate_mode")
            if h5_mode != mode:
                issues.append(f"coordinate_mode mismatch: h5='{h5_mode}' orig='{mode}'")

            if mode == COORDINATE_MODE_REGULAR:
                cube_orig = np.asarray(data["cube"], dtype=np.float64)
                cube_h5 = np.asarray(data_grp["intensity"][()], dtype=np.float64)
                if cube_h5.shape != cube_orig.shape:
                    issues.append(
                        f"intensity cube shape mismatch: h5={cube_h5.shape} orig={cube_orig.shape}"
                    )
                elif not np.allclose(cube_h5, cube_orig, rtol=rtol, atol=atol, equal_nan=True):
                    issues.append("intensity cube values differ between HDF5 and original data")

                x_h5 = np.asarray(data_grp["x"][()], dtype=np.float64)
                y_h5 = np.asarray(data_grp["y"][()], dtype=np.float64)
                x_orig = np.asarray(data["x_axis"], dtype=np.float64)
                y_orig = np.asarray(data["y_axis"], dtype=np.float64)
                if x_h5.shape != x_orig.shape or not np.allclose(x_h5, x_orig, rtol=rtol, atol=atol):
                    issues.append("x_axis mismatch between HDF5 and original data")
                if y_h5.shape != y_orig.shape or not np.allclose(y_h5, y_orig, rtol=rtol, atol=atol):
                    issues.append("y_axis mismatch between HDF5 and original data")

                expected_count = int(cube_orig.shape[0] * cube_orig.shape[1])

            else:  # point_coordinates
                spec_orig = np.asarray(data["spectra"], dtype=np.float64)
                spec_h5 = np.asarray(data_grp["intensity"][()], dtype=np.float64)
                if spec_h5.shape != spec_orig.shape:
                    issues.append(
                        f"spectra shape mismatch: h5={spec_h5.shape} orig={spec_orig.shape}"
                    )
                elif not np.allclose(spec_h5, spec_orig, rtol=rtol, atol=atol, equal_nan=True):
                    issues.append("spectra values differ between HDF5 and original data")

                x_h5 = np.asarray(data_grp["x"][()], dtype=np.float64)
                y_h5 = np.asarray(data_grp["y"][()], dtype=np.float64)
                x_orig = np.asarray(data["x"], dtype=np.float64)
                y_orig = np.asarray(data["y"], dtype=np.float64)
                if x_h5.shape != x_orig.shape or not np.allclose(x_h5, x_orig, rtol=rtol, atol=atol):
                    issues.append("x coordinates mismatch between HDF5 and original data")
                if y_h5.shape != y_orig.shape or not np.allclose(y_h5, y_orig, rtol=rtol, atol=atol):
                    issues.append("y coordinates mismatch between HDF5 and original data")

                expected_count = int(spec_orig.shape[0])

            h5_count = int(data_grp.attrs.get("spectral_count", -1))
            if h5_count != expected_count:
                issues.append(
                    f"spectral_count mismatch: h5={h5_count} expected={expected_count}"
                )

            # ── Auxiliary images (WDF only) ─────────────────────────────────
            if data.get("white_light") is not None:
                if "auxiliary" not in entry or "white_light" not in entry["auxiliary"]:
                    issues.append("white_light image missing from HDF5 output")
                else:
                    wl_h5 = np.asarray(entry["auxiliary"]["white_light"]["image"][()])
                    wl_orig = np.asarray(data["white_light"])
                    if wl_h5.shape != wl_orig.shape:
                        issues.append(
                            f"white_light image shape mismatch: h5={wl_h5.shape} orig={wl_orig.shape}"
                        )
                    elif not np.array_equal(wl_h5, wl_orig):
                        issues.append("white_light image pixel data differs from original")

                        # ── Checks against the original source file ───────────────────
            if source_path is not None:
                issues += _check_against_source(f, data_grp, Path(source_path), rs_h5)

    except Exception as exc:
        issues.append(f"Validation could not be completed: {exc}")

    return (len(issues) == 0, issues)

# ── Sample / project metadata check ──────────────────────────

def _stored_text(value) -> str:
    """Return a value read from the HDF5 file as stripped text."""
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    elif isinstance(value, np.generic):
        value = value.item()
    return str(value).strip()


def _same_value(stored: str, expected: str) -> bool:
    """Compare as text; if both are numbers, compare as numbers."""
    if stored == expected:
        return True
    try:
        return float(stored) == float(expected)
    except ValueError:
        return False

def verify_metadata(h5_path: Path, flat_data: dict,
                    excel_row: dict | None = None,
                    excel_mapping: dict | None = None) -> tuple[bool, list[str]]:
    """Check the metadata written to h5_path against the assembled
    metadata and the matched Excel row."""
    issues: list[str] = []
    excel_row = excel_row or {}
    excel_mapping = excel_mapping or {}

    try:
        with h5py.File(h5_path, "r") as f:

            def _read(path: str):
                h5_key = path.replace(".", "/")
                if h5_key not in f:
                    return None
                return _stored_text(f[h5_key][()])

            # 1. File content equals the assembled metadata
            for path in flatten_schema(NEXUS_SCHEMA):
                stored = _read(path)
                if stored is None:
                    issues.append(f"{path}: field missing in HDF5 file")
                    continue
                val = flat_data.get(path)
                expected = "" if val is None else str(val).strip()
                if not _same_value(stored, expected):
                    issues.append(f"{path}: HDF5='{stored}' expected='{expected}'")

            # 2. File content contains the values of the matched Excel row
            for column, path in excel_mapping.items():
                if not path or path == "Do not map":
                    continue
                val = excel_row.get(column)
                if val is None or (pd.api.types.is_scalar(val) and pd.isna(val)):
                    continue
                expected = str(val).strip()
                if not expected:
                    continue
                stored = _read(path)
                if stored is None or expected not in stored:
                    issues.append(
                        f"Excel column '{column}' -> {path}: "
                        f"HDF5='{stored}' Excel='{expected}'"
                    )

    except Exception as exc:
        issues.append(f"Metadata check could not be completed: {exc}")

    return (len(issues) == 0, issues)