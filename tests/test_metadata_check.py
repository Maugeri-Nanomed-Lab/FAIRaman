"""
Regression tests for the post-write metadata check:
the sample metadata written to each HDF5 file must equal the metadata of
the Excel row matched to that file.
"""
import h5py
import pandas as pd

from fairaman.conversion.ascii_pipeline import convert_ascii_batch
from fairaman.metadata import parse_txt_metadata
from fairaman.validation import verify_metadata

SHIFTS = [400.0, 401.0, 402.0, 403.0, 404.0]

MAPPING = {
    "sample_id": "SAMPLE.sample_id",
    "donor_age": "SAMPLE.SAMPLE_DONOR.donor_age",
    "date": "SAMPLE.SAMPLE_INFO.sample_creation_date",
    "site": "SAMPLE.SAMPLE_INFO.anatomical_site",
}


class _Frame:
    def __init__(self, mapping):
        self._mapping = mapping

    def get_mapping(self):
        return self._mapping


def _convert(tmp_path):
    spectra = tmp_path / "spectra"
    spectra.mkdir()
    for name in ("A1", "B2"):
        lines = [f"{s}\t{100 + i}" for i, s in enumerate(SHIFTS)]
        (spectra / f"{name}.txt").write_text("\n".join(lines))
    meta_txt = tmp_path / "meta.txt"
    meta_txt.write_text("")

    # Numbers, a date and an empty cell, as pandas reads them from Excel
    rows = [
        {"filename": "A1", "sample_id": "S-001", "donor_age": 45,
         "date": pd.Timestamp("2024-03-01"), "site": "breast"},
        {"filename": "B2", "sample_id": "S-002", "donor_age": 61.5,
         "date": pd.NaT, "site": float("nan")},
    ]
    excel_map = [(f"row {i + 2}", r["filename"], r) for i, r in enumerate(rows)]

    result = convert_ascii_batch(
        spectra_dir=spectra, txt_path=meta_txt, out_dir=tmp_path / "out",
        txt_meta=parse_txt_metadata(meta_txt), excel_map=excel_map,
        filename_col="filename", empty_row={},
        frames={"excel": _Frame(MAPPING)},
    )
    return result, tmp_path / "out"


def test_metadata_check_passes_for_correct_files(tmp_path):
    result, out = _convert(tmp_path)
    assert result.failed == []
    with h5py.File(out / "A1.h5", "r") as f:
        assert f["SAMPLE/sample_id"][()].decode() == "S-001"
    with h5py.File(out / "B2.h5", "r") as f:
        assert f["SAMPLE/SAMPLE_INFO/anatomical_site"][()].decode() == ""


def test_metadata_check_detects_wrong_sample_value(tmp_path):
    _, out = _convert(tmp_path)
    h5_path = out / "A1.h5"
    flat = {"SAMPLE.sample_id": "S-001"}
    row = {"sample_id": "S-001"}
    mapping = {"sample_id": "SAMPLE.sample_id"}

    with h5py.File(h5_path, "a") as f:          # simulate a wrong assignment
        del f["SAMPLE/sample_id"]
        f["SAMPLE"].create_dataset("sample_id", data="S-002")

    ok, issues = verify_metadata(h5_path, flat, row, mapping)
    assert not ok
    assert any("SAMPLE.sample_id" in i for i in issues)