"""
Regression tests for the ASCII importer:
a long-format file with a single x/y position was read as several spectra,
and non-numeric values were dropped without a warning.
"""
import numpy as np
import pytest

from fairaman.readers.ascii_reader import process_txt_spectrum

SHIFTS = [400.0, 401.0, 402.0, 403.0, 404.0]

def _n_spectra(data):
    if data.get("spectra") is not None:
        return data["spectra"].shape[0]
    cube = data["cube"]
    return cube.shape[0] * cube.shape[1]


def test_long_format_single_point_is_one_spectrum(tmp_path):
    f = tmp_path / "one_point_long.txt"
    lines = ["x\ty\traman_shift\tintensity"]
    lines += [f"0\t0\t{s}\t{100 + i}" for i, s in enumerate(SHIFTS)]
    f.write_text("\n".join(lines))

    data = process_txt_spectrum(f)

    assert _n_spectra(data) == 1
    np.testing.assert_allclose(data["raman_shift"], SHIFTS)


def test_non_numeric_value_is_rejected_with_row_number(tmp_path):
    f = tmp_path / "nonnumeric_value.txt"
    lines = [f"{s}\t{100 + i}" for i, s in enumerate(SHIFTS)]
    lines[2] = "402.0\tabc"
    f.write_text("\n".join(lines))

    with pytest.raises(ValueError, match="row 3"):
        process_txt_spectrum(f)


def test_two_column_file_keeps_all_values(tmp_path):
    f = tmp_path / "single.txt"
    lines = [f"{s}\t{100 + i}" for i, s in enumerate(SHIFTS)]
    f.write_text("\n".join(lines))

    data = process_txt_spectrum(f)

    assert _n_spectra(data) == 1
    assert len(data["raman_shift"]) == len(SHIFTS)
