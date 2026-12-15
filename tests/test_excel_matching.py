"""
Regression tests for matching spectral files to rows of the sample-metadata
Excel file (reviewer comment: ambiguous and duplicate filename keys were
resolved silently, and the result depended on the order of the rows).
"""
import pandas as pd
import pytest

from fairaman.metadata_management import (
    _get_excel_row,
    _load_metadata_sources,
    match_excel_rows,
)


def _entries(*keys):
    """Excel entries as built by _load_metadata_sources: (label, key, row)."""
    return [
        (f"row {i + 2} ('{k}')", k, {"filename": k, "sample_id": f"ID{i}"})
        for i, k in enumerate(keys)
    ]


def test_exact_match_is_preferred_over_separator_match():
    report = match_excel_rows(["S_1", "S1"], _entries("S1", "S_1"))
    assert report.assignments["S_1"]["filename"] == "S_1"
    assert report.assignments["S1"]["filename"] == "S1"
    assert report.match_level == {"S_1": "exact", "S1": "exact"}
    assert not report.ambiguous


def test_extension_in_excel_key_still_counts_as_exact():
    report = match_excel_rows(["map_01"], _entries("map_01.wdf"))
    assert report.match_level["map_01"] == "exact"


@pytest.mark.parametrize("keys", [("S_1", "S-1"), ("S-1", "S_1")])
def test_two_rows_matching_after_ignoring_separators_is_ambiguous(keys):
    report = match_excel_rows(["S1"], _entries(*keys))
    assert "S1" in report.ambiguous
    assert len(report.ambiguous["S1"]) == 2
    assert "S1" not in report.assignments          # no silent assignment


def test_result_does_not_depend_on_row_order():
    keys = ("sample_A", "Sample-B", "sampleC.txt", "other")
    stems = ["sample_a", "sampleb", "sample_c", "missing"]
    a = match_excel_rows(stems, _entries(*keys))
    b = match_excel_rows(stems, _entries(*reversed(keys)))
    assert ({s: r["filename"] for s, r in a.assignments.items()}
            == {s: r["filename"] for s, r in b.assignments.items()})
    assert set(a.ambiguous) == set(b.ambiguous)
    assert a.unmatched_files == b.unmatched_files


def test_duplicate_keys_after_case_and_extension_are_reported_not_overwritten():
    report = match_excel_rows(["Sample", "sample"],
                              _entries("Sample.wdf", "sample"))
    assert list(report.duplicate_keys) == ["sample"]
    assert len(report.duplicate_keys["sample"]) == 2
    # Each file still gets its own exactly-matching row.
    assert report.assignments["Sample"]["filename"] == "Sample.wdf"
    assert report.assignments["sample"]["filename"] == "sample"


def test_case_only_duplicates_are_ambiguous_for_a_third_spelling():
    report = match_excel_rows(["SAMPLE"], _entries("Sample.wdf", "sample"))
    assert "SAMPLE" in report.ambiguous


def test_identical_keys_are_ambiguous():
    report = match_excel_rows(["A"], _entries("A", "A"))
    assert "A" in report.ambiguous
    assert report.duplicate_keys


def test_row_shared_by_two_files_through_fuzzy_match_is_ambiguous():
    report = match_excel_rows(["a_1", "a-1"], _entries("a1"))
    assert set(report.ambiguous) == {"a_1", "a-1"}
    assert not report.assignments


def test_input_files_with_same_stem_are_ambiguous():
    report = match_excel_rows(["S1", "S1"], _entries("S1"))
    assert "S1" in report.ambiguous
    assert not report.assignments


def test_unmatched_files_and_rows_are_reported():
    report = match_excel_rows(["S1", "S9"], _entries("S1", "S2"))
    assert report.unmatched_files == ["S9"]
    assert report.unmatched_rows == ["row 3 ('S2')"]
    assert report.has_issues
    text = report.summary()
    assert "S9" in text and "S2" in text


def test_clean_batch_has_no_issues():
    report = match_excel_rows(["S1", "S2"], _entries("S1.txt", "S2.txt"))
    assert not report.has_issues


def test_get_excel_row_returns_none_on_ambiguity_and_accepts_old_dict():
    assert _get_excel_row("S1", _entries("S_1", "S-1")) is None
    row = _get_excel_row("s1", {"s1": {"sample_id": "X"}})
    assert row == {"sample_id": "X"}


def test_load_metadata_sources_keeps_every_row(tmp_path):
    txt = tmp_path / "meta.txt"
    txt.write_text("project_name: Test\n")
    xlsx = tmp_path / "samples.xlsx"
    pd.DataFrame({
        "filename": ["Sample.wdf", "sample", None, "S_2"],
        "sample_id": ["A", "B", "C", "D"],
    }).to_excel(xlsx, index=False)

    state = {"paths": {"txt": txt, "excel": xlsx}}
    _, _, entries, filename_col, _ = _load_metadata_sources(state, {})

    assert filename_col == "filename"
    # Both "Sample.wdf" and "sample" are kept (previously the second
    # overwrote the first); the empty row is skipped.
    assert [e[1] for e in entries] == ["Sample.wdf", "sample", "S_2"]
    assert entries[0][0] == "row 2 ('Sample.wdf')"
    assert entries[2][2]["sample_id"] == "D"


def test_ascii_batch_skips_ambiguous_files(tmp_path):
    from fairaman.conversion.ascii_pipeline import convert_ascii_batch

    spectra = tmp_path / "spectra"
    spectra.mkdir()
    body = "\n".join(f"{600 + i}\t{100 + i}" for i in range(50))
    (spectra / "S1.txt").write_text(body)
    (spectra / "S2.txt").write_text(body)
    meta = tmp_path / "meta.txt"
    meta.write_text("project_name: Test\n")

    result = convert_ascii_batch(
        spectra_dir=spectra, txt_path=meta, out_dir=tmp_path / "out",
        txt_meta={}, excel_map=_entries("S_1", "S-1", "S2"),
        filename_col="filename", empty_row={}, frames={},
    )
    assert result.success_count == 1
    assert len(result.failed) == 1
    assert "S1.txt" in result.failed[0] and "ambiguous" in result.failed[0]
    assert not (tmp_path / "out" / "S1.h5").exists()
    assert (tmp_path / "out" / "S2.h5").exists()
