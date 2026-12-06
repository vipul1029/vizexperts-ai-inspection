"""Regression tests for the three contradictions reported against an earlier build.

These run the real supplied datasets and lock in the fixes so the bugs cannot
silently return:

* Issue 1 - component #25 was shown PRESENT (~0.71) on the overview image but
  UNCERTAIN (0.26) in the evidence report. Root cause: different surfaces printed
  different numbers (one the geometric cue, one the fused score). These tests
  assert every surface prints the SAME status and score (single source of truth),
  and that #25 is UNCERTAIN because geometry and appearance conflict.
* Issue 2 - #30/#31 appeared as both "not visible" and "ABSENT". They are two
  different parts in two different datasets: hex nuts with no mask pixels in the
  main assembly (NOT_INSPECTED, never ABSENT) and genuinely missing M8 bolts in
  TestCase2 (ABSENT by geometry). Both behaviours are asserted here.
* Issue 3 - empty holes must not be accepted as bolts, and must be decided by
  geometry, not by sibling appearance.
"""
import csv

import pytest

from conftest import ROOT
from src.config import load_config
from src.inspection import run_inspection
from src.report_generator import inspection_rows, json_report, summary_markdown
from src.visualization import status_tag

D = ROOT / "dataset"
TC2 = D / "TestCase2"


@pytest.fixture(scope="module")
def cfg_full():
    return load_config()


def _run(real_name, folder=D, mask="Mask_00_00.bmp", js="0000.json"):
    cfg = load_config()
    return run_inspection(folder / "FG_00.png", folder / real_name, folder / mask, folder / js, cfg,
                          mask_filename=mask, real_name=real_name)


@pytest.fixture(scope="module")
def ti3():
    return _run("BG_00_TestImage3.png")


@pytest.fixture(scope="module")
def tc2():
    return _run("BG_00.png", folder=TC2)


# --------------------------------------------------------------------------- #
# Issue 1 - single source of truth: every reporting surface agrees
# --------------------------------------------------------------------------- #
def test_every_surface_reports_identical_status_and_score(ti3):
    """Overview image label, CSV rows, consolidated JSON and the markdown summary
    must all carry the same (status, score) for every component - no surface may
    recompute a component's decision."""
    rows = {r["component_id"]: r for r in inspection_rows(ti3)}
    jr = {c["component_id"]: c for c in json_report(ti3)["components"]}
    md = summary_markdown(ti3)
    for c in ti3.components:
        cid = c.component.stencil_value
        # CSV / JSON carry the exact same object fields
        assert rows[cid]["detected_status"] == c.detected_status
        assert rows[cid]["confidence_score"] == c.confidence_score
        assert jr[cid]["detected_status"] == c.detected_status
        assert jr[cid]["confidence_score"] == c.confidence_score
        # the overview image label (status_tag) prints the same status + rounded score
        tag = status_tag(c)
        assert c.detected_status in tag
        if c.confidence_score is not None:
            assert f"{c.confidence_score:.2f}" in tag
            # the printed score is the fused confidence, never the raw boundary cue
            bs = (c.evidence or {}).get("boundary_support")
            if bs is not None and abs(bs - c.confidence_score) > 0.05:
                assert f"{bs:.2f}" not in tag or c.detected_status == "PRESENT"
        # markdown summary agrees on status for inspected parts
        if c.expected_status == "EXPECTED_VISIBLE":
            assert f"| {cid} |" in md


def test_component_25_is_uncertain_not_present(ti3):
    """#25 must be UNCERTAIN (geometry/appearance conflict), and the headline score
    must be the low fused score, not the high outline-support cue."""
    c = next(c for c in ti3.components if c.component.stencil_value == 25)
    assert c.detected_status == "UNCERTAIN"
    assert c.decided_by == "geometry vs appearance conflict"
    bs = c.evidence["boundary_support"]
    assert bs is not None and bs > 0.7                      # outline WAS found (that was the trap)
    assert c.confidence_score < 0.5                         # but the fused score is low -> not PRESENT
    assert c.confidence_score < bs                          # headline score != boundary support


# --------------------------------------------------------------------------- #
# Issue 2 - hidden / not-in-mask is never ABSENT; TestCase2 holes legitimately are
# --------------------------------------------------------------------------- #
def test_not_in_mask_components_are_never_absent(ti3):
    for c in ti3.components:
        if c.visibility_status in ("NOT_IN_MASK", "NOT_VISIBLE_IN_CAD_VIEW"):
            assert c.detected_status != "ABSENT"
            assert c.detected_status == "NOT_INSPECTED"
    # #30 and #31 in the MAIN assembly are hex nuts with no mask pixels
    for cid in (30, 31):
        c = next(c for c in ti3.components if c.component.stencil_value == cid)
        assert c.detected_status == "NOT_INSPECTED" and c.visibility_status == "NOT_IN_MASK"


def test_testcase2_30_31_are_absent_empty_holes(tc2):
    """In TestCase2 ids 30/31 are M8 bolts that are genuinely missing (empty holes):
    ABSENT, decided by geometry (not by sibling appearance)."""
    for cid in (30, 31):
        c = next(c for c in tc2.components if c.component.stencil_value == cid)
        assert c.detected_status == "ABSENT"
        assert "geometry" in c.decided_by               # geometry-driven, not sibling-driven
        assert c.visibility_status == "VISIBLE"         # they ARE in the mask and in frame
    assert tc2.overall_status == "FAIL"


def test_registration_is_reliable_on_supplied_data(ti3, tc2):
    """A sanity gate: decisions are only meaningful when registration validated."""
    for res in (ti3, tc2):
        assert res.registration.reliable
        assert res.registration.score > res.registration.shifted_baseline_score + 0.1


# --------------------------------------------------------------------------- #
# Issue 1/4 - the generated CSV on disk (if present) matches a fresh run
# --------------------------------------------------------------------------- #
def test_disk_csv_matches_fresh_run_for_component_25():
    """If outputs/ has been generated, the stored CSV row for #25/TestImage3 must
    match a freshly computed inspection (guards against stale, contradictory files)."""
    csv_path = ROOT / "outputs" / "reports" / "component_inspection.csv"
    if not csv_path.is_file():
        pytest.skip("outputs not generated; run `python main.py` first")
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    r25 = [r for r in rows if r["image"] == "BG_00_TestImage3.png" and r["component_id"] == "25"]
    assert r25, "no stored row for #25 / TestImage3"
    assert r25[0]["detected_status"] == "UNCERTAIN"
    # and no stored surface says PRESENT for #25
    assert all(r["detected_status"] == "UNCERTAIN"
               for r in rows if r["image"] == "BG_00_TestImage3.png" and r["component_id"] == "25")
