# Testing and Validation

This document separates three different kinds of evidence. They must not be confused.

**Verified environment:** Windows 11, Python 3.10.11, opencv-python 4.11.0, numpy 1.26.4,
streamlit 1.65.0, matplotlib 3.10.8, pytest 8.2.0.

---

## A. Automated software tests

Command:

```bat
python -m pytest -q
```

**Result of the last full run: 47 passed, 0 skipped, 0 failed.** Runtime varies with machine load
(~150–330 s; the real-data and Streamlit `AppTest` cases dominate). The raw log is saved to
`outputs/test_results/pytest_results.txt`.

### Test files

| File | Count | Covers |
|---|---|---|
| `tests/test_pipeline.py` | 18 | JSON parsing, mask decoding, component mapping, image loading, geometry/transform, registration recovery **and rejection**, end-to-end removed-bolt detection, unreliable-registration downgrade, no fabricated bbox |
| `tests/test_v2_features.py` | ~15 | empty-hole vs bolt, sibling rules (cannot overrule geometry; can support), limited observability, out-of-frame, visibility for every JSON entry, mask aspect rejection, all views render & are readable, missing view not filled, batch-report consistency, 7 invalid-upload cases, dataset discovery, download bundle |
| `tests/test_app.py` | 4 | runs `app.py` end to end via Streamlit `AppTest` (real Streamlit when installed, else a stub): sample mode, upload mode, invalid upload rejected, missing upload disables Run |
| `tests/test_reported_bugs.py` | 6 | regression tests for the three reported contradictions (see below) |

### Regression tests (`test_reported_bugs.py`)

These run the real supplied datasets and lock in the fixes:

- `test_every_surface_reports_identical_status_and_score` — overview label, CSV, consolidated JSON and the
  Markdown summary all carry the same (status, score) for every component (single source of truth).
- `test_component_25_is_uncertain_not_present` — #25 is UNCERTAIN; the headline score is the low fused
  score, not the high outline-support cue.
- `test_not_in_mask_components_are_never_absent` — hidden / not-in-mask parts are NOT_INSPECTED, never ABSENT.
- `test_testcase2_30_31_are_absent_empty_holes` — TestCase2 ids 30/31 are ABSENT, decided by geometry.
- `test_registration_is_reliable_on_supplied_data` — reliability margin > 0.1 on supplied data.
- `test_disk_csv_matches_fresh_run_for_component_25` — the stored CSV agrees with a fresh run.

## B. Output consistency check

```bat
python tools\verify_outputs.py
```

**Result: "37 images checked, 5 inspections, 160 component rows — All outputs consistent."**

It verifies, for every inspection, that: CSV status counts == JSON summary; CSV rows == total JSON
components; the visibility audit, per-image CSV **and** per-image JSON agree with the consolidated CSV on
both **status and confidence_score**; the overall status appears in the summary Markdown; the full set of
output images exists; and **no NOT_IN_MASK / NOT_VISIBLE_IN_CAD_VIEW component is ever ABSENT**.

## C. Fresh-extraction verification

The final ZIP was extracted into an empty folder and run from there:

- `python main.py` → exit 0; all 5 photographs inspected; outputs regenerated.
- `python tools/verify_outputs.py` → "All outputs consistent."
- `python -m pytest tests/test_pipeline.py tests/test_reported_bugs.py -q` → **24 passed**.

## D. Dashboard verification

- **Streamlit `AppTest`** (headless, real Streamlit 1.65.0) in `tests/test_app.py`: the app loads with no
  exception, the Run Inspection button produces a result (PASS, 32 components, registration reliable),
  8 tabs and 12 download buttons render.
- **Real browser** (`tools/capture_dashboard.py`, Playwright + Chromium): the dashboard was rendered and
  driven in Chromium; screenshots are in `docs/screenshots/13–15`. This test exposed a Streamlit "magic"
  rendering bug (a bare ternary printed a `DeltaGenerator` docstring under the empty Missing/Uncertain
  lists), which was fixed and re-verified.

## E. Per-image inspection results (`python main.py`)

| Dataset | Photo | Overall | PRESENT | ABSENT | UNCERTAIN | NOT_INSPECTED | Registration |
|---|---|---|---|---|---|---|---|
| main | BG_00 | PASS | 14 | 0 | 0 | 18 | 0.889 vs 0.644 |
| main | BG_00_TestImage | FAIL | 12 | 2 | 0 | 18 | 0.873 vs 0.636 |
| main | BG_00_TestImage2 | PASS | 14 | 0 | 0 | 18 | 0.877 vs 0.638 |
| main | BG_00_TestImage3 | REVIEW | 13 | 0 | 1 | 18 | 0.887 vs 0.640 |
| TestCase2 | BG_00 | FAIL | 6 | 2 | 0 | 24 | 0.953 vs 0.787 |

(Registration column = alignment score vs worst-case displaced baseline; all reliable.)

## F. Detection accuracy — NOT established

There is **no independent ground truth**. Thresholds were chosen while inspecting these same 5
photographs, so a comparison against the developer's visual labels (63 agree, 1 uncertain, 0 missed,
0 false alarm) is a **consistency check, not a measured accuracy**. Five photographs of two assemblies are
far too few to estimate precision/recall. No accuracy percentage is claimed.
