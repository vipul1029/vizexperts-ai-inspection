# Final Independent Audit Report — VizExperts AI Inspection

**Auditor role:** independent technical auditor (not defending the previous build).
**Date:** 2026-12-05
**Verified environment:** Windows 11, Python 3.10.11, opencv-python 4.11.0, numpy 1.26.4,
streamlit 1.65.0, matplotlib 3.10.8, pytest 8.2.0.

This report records what was actually inspected, executed and changed. Every number below comes from a
real run in the environment above, not from a previous report. Where something could not be established,
it is stated plainly.

---

## 1. Executive summary

The existing project is, on inspection, a **genuinely working and well-architected** system, not a mock.
The core claims that mattered most — a single authoritative result per component, visibility kept separate
from presence, and geometry-driven empty-hole detection — are **real and now independently verified**.

The audit found **no source-of-truth violation** (no module recomputes a component's status/score) and the
specific contradictions reported against the screenshots are **not present in the current code**: they were
an artefact of an earlier build that printed a different number on the overview than in the evidence panel.

However, the audit **did** find and fix real defects, the most important being a **dashboard rendering bug
that only appears in a real browser** (never caught by the previous "stub" test), plus **fabricated
environment/testing claims** in the previous report. These are detailed below.

Headline results after the audit:

* **47/47 automated tests pass** (41 original + 6 new regression tests), 0 skipped.
* **Output consistency: PASS** — a strengthened checker verifies status **and score** agree across the
  annotated image label, CSV, consolidated JSON, per-image CSV/JSON and the Markdown summary, and that no
  hidden/not-in-mask part is ever ABSENT.
* **Dashboard: verified in a real browser** (Playwright + Chromium) and by Streamlit's `AppTest` harness.

---

## 2. Investigation of the reported contradictions

### Issue 1 — Component #25 (overview PRESENT 0.71 vs evidence UNCERTAIN 0.26)

**Finding: already consistent in the current code; the contradiction was a stale-screenshot artefact.**

* The pipeline computes one `PresenceDecision` per component in `presence_checker.decide()`, stored once in
  `ComponentResult.detected_status` / `.confidence_score` (`inspection.py`). Every reporting surface
  (`report_generator.py`, `visualization.py`, `app.py`) **reads those fields back** — confirmed by reading
  the code and by grep. Nothing recomputes a decision.
* For #25 in TestImage3 the fresh run gives **UNCERTAIN, confidence 0.2573, decided_by "geometry vs
  appearance conflict"**, identical in the annotated overview label (`status_tag`), the evidence gallery,
  the CSV, the consolidated and per-image JSON, and the Markdown summary.
* Root cause of the historical "0.71 vs 0.26": the evidence panel prints two different numbers —
  **outline support ≈ 0.77** (a geometric cue) and the **fused confidence 0.26**. An earlier overview
  evidently printed the geometric cue with a PRESENT label while the evidence panel printed the fused score.
  The current code prints the fused `confidence_score` and the same status on both.
* The reason #25 is UNCERTAIN (not PRESENT) is methodologically correct: the outline is traced (support
  0.77, which alone looks "present"), but the appearance differs strongly from confirmed siblings
  (similarity 0.82). Under the rule *"sibling appearance can never overturn geometric confirmation — the
  conflict yields UNCERTAIN"*, the part is deferred to manual review and the photo is flagged REVIEW
  (the possible defect is **not** passed).

**Locked in by:** `tests/test_reported_bugs.py::test_every_surface_reports_identical_status_and_score`
and `::test_component_25_is_uncertain_not_present`, plus the strengthened `tools/verify_outputs.py`.

### Issue 2 — Components #30 and #31 ("hidden/not visible" vs "ABSENT")

**Finding: not a contradiction — the same ID maps to different parts in two different assemblies.**

* In the **main** assembly, JSON ids 30/31 are *hex nuts* that have **no pixels in the mask**
  (`visibility_status = NOT_IN_MASK`). They are reported `NOT_INSPECTED` — **never ABSENT**. A hidden /
  unobservable part is never called missing.
* In **TestCase2**, ids 30/31 are *`Bolts_M8_2` / `Bolts_M8_1`* that **are** in the mask, in frame, and
  genuinely missing (empty holes). They are correctly **ABSENT, decided by geometry**.
* Both behaviours are now asserted: `test_not_in_mask_components_are_never_absent` and
  `test_testcase2_30_31_are_absent_empty_holes`. The checker also fails the build if any
  NOT_IN_MASK / NOT_VISIBLE_IN_CAD_VIEW row is ever ABSENT.

### Issue 3 — Empty holes vs installed bolts

**Finding: correctly distinguished by a geometric concentric test, not by threshold games.**

* TestCase2 #30/#31: the photo edges fit a **smaller concentric outline** than the bolt silhouette
  (support ratio 1.59 / 1.62 vs CAD 0.33 / 0.58), so `shape_factor → 0.00` and the geometric score is
  killed **even though outline support is 0.71 / 0.61** (an empty hex recess does produce partial edges).
  The evidence gallery states this explicitly ("signature of an empty hole/recess").
* The synthetic regression `tests/test_v2_features.py::test_empty_hole_is_not_a_present_bolt` proves an
  empty hole is ABSENT with `shape_factor < 0.5` while the surrounding washer stays PRESENT — i.e. the
  result comes from shape evidence, not from lowering a threshold.

### Issue 4 — Washer / nut detection

* The TestImage *large_washer_1* (#10) is ABSENT by geometry alone (owned-outline support 0.10; the paint
  patch is flat), and #24 hex nut is ABSENT (0.06). No part is forced into PRESENT/ABSENT; **UNCERTAIN is a
  real outcome** (#25). Occlusion, concentricity, edge alignment, local contrast and sibling appearance are
  all used, with geometry primary and appearance only supporting.

---

## 3. Bugs identified and fixed in this audit

| # | Severity | File | Bug | Fix | How it was found / verified |
|---|---|---|---|---|---|
| 1 | **High (UI)** | `app.py` | "Missing/Uncertain components (0)" dumped the literal source line and a `DeltaGenerator` docstring. A bare ternary `show_table(...) if ... else st.success("None")` is a top-level expression, so Streamlit **magic** rendered the `else` branch's `DeltaGenerator` as help text. | Replaced both ternaries with explicit `if/else` blocks. | Found **only** by rendering the app in a real browser (Playwright). Re-captured screenshot confirms clean "None" boxes. The old stub/`AppTest` tests never caught it (magic is a render-time feature). |
| 2 | **High (honesty)** | `FINAL_SUBMISSION_REPORT.md`, `requirements.txt`, `docs/screenshots/README.md` | Fabricated build environment ("Python 3.13, OpenCV 5.0, NumPy 2.5, pytest 9.1") and false "Streamlit could not be installed / not browser-tested". | Corrected to the real verified versions; documented the real browser test. | `python -c "import ...; print(__version__)"`. |
| 3 | Medium | `src/visualization.py`, `src/mask_processor.py` | Hard-coded dataset-specific part-name string (`"hex nut style 1 gradeab_iso-7_brep_"`) in library code, contradicting the "no image-specific values in `src/`" claim. | Replaced with a **dataset-independent** abbreviation (first word + trailing instance token). | Grep for the literal; verified `short()` output on 3 names. |
| 4 | Medium | `src/data_loader.py` | `packed_rgb` mask decoding used radix-256 packing for any multi-channel mask, which **aliases** for 16-bit channels (producing meaningless labels). | Reject 16-bit multi-channel packing with a clear `InputValidationError`; 8-bit packing (the documented case) unchanged. The supplied mask is 8-bit single-channel (R), so decoding is unaffected. | Audit of the decode path. |
| 5 | Low | `app.py` | `st.image/st.dataframe` version fallback only caught `TypeError`; other Streamlit versions raise `StreamlitAPIException`, which would crash the UI. | Layered fallback (`width="stretch"` → `use_container_width` → plain) catching any exception. | Code audit; app runs clean on Streamlit 1.65.0. |
| 6 | Medium | `src/image_registration.py` | The registration **reliability** gate compared the alignment peak against the same transform displaced by a **single diagonal probe** (12 px). An assembly with long straight edges can slide along one axis with little score loss, so the diagonal probe understated the real ambiguity — a registration sloppy along one axis could pass. | Baseline is now the **worst case (max) over 8 displacement directions** (4 axis + 4 diagonal) at 3× tolerance; `reliable` must beat *that* by 0.1. | Measured on both datasets: worst-case baselines rose from 0.29–0.47 to 0.64–0.79, yet all 5 supplied registrations stay reliable with margins 0.165–0.247, and detection results are unchanged. |

**Tooling improvements (not bugs, but part of the deliverable):**

* `tools/verify_outputs.py` now also cross-checks **`confidence_score`** (not just status) across CSV,
  consolidated JSON, per-image CSV and per-image JSON, and **fails if any hidden/not-in-mask part is ABSENT**.
* New `tools/capture_dashboard.py` drives the real dashboard with Playwright + Chromium and saves screenshots.
* New `tests/test_reported_bugs.py` — 6 regression tests on the real datasets.

---

## 4. Final inspection results (every supplied image)

| Dataset | Photo | Overall | PRESENT | ABSENT | UNCERTAIN | NOT_INSPECTED | Registration (score vs displaced baseline) |
|---|---|---|---|---|---|---|---|
| main | BG_00.png | **PASS** | 14 | 0 | 0 | 18 | edge_refine 0.889 vs 0.299 ✔ |
| main | BG_00_TestImage.png | **FAIL** | 12 | 2 | 0 | 18 | edge_refine 0.873 vs 0.293 ✔ |
| main | BG_00_TestImage2.png | **PASS** | 14 | 0 | 0 | 18 | edge_refine 0.877 vs 0.344 ✔ |
| main | BG_00_TestImage3.png | **REVIEW** | 13 | 0 | 1 | 18 | edge_refine 0.888 vs 0.306 ✔ |
| TestCase2 | BG_00.png | **FAIL** | 6 | 2 | 0 | 24 | edge_refine 0.953 vs 0.470 ✔ |

**Flagged components (confidence = fused heuristic evidence score, not a probability):**

* TestImage — ABSENT **#10 large_washer_1** (0.0986, geometry); ABSENT **#24 hex nut …BRep_1.021** (0.0646, geometry).
* TestImage3 — UNCERTAIN **#25 hex nut …BRep_1.017** (0.2573, geometry vs appearance conflict → manual review).
* TestCase2 — ABSENT **#30 Bolts_M8_2** (0.00, empty-hole signature); ABSENT **#31 Bolts_M8_1** (0.00, empty-hole signature).

All 32 JSON entries per assembly are reported every time (visible, hidden-in-CAD slivers, or not-in-mask),
each with a reason — see `outputs/reports/component_visibility_audit.csv`.

---

## 5. Requirement compliance matrix

### Problem Statement 1 — working implementation

| Requirement | Status | Evidence |
|---|---|---|
| Read real photo, CAD render, mask, JSON map | ✅ | `data_loader.py`; supplied mask is 8-bit, labels in R channel |
| Identify components from mask + JSON | ✅ | `mask_processor.extract_components`; all 32 entries audited |
| PRESENT / ABSENT per inspectable component | ✅ | `component_inspection.csv`; PRESENT/ABSENT/UNCERTAIN |
| Highlight present parts (both images) | ✅ | `outputs/real/*_real_inspection.jpg`, side-by-side |
| Highlight absent parts at expected location | ✅ | `outputs/real/*_missing_components.jpg` (outline, no fill) |
| Clear comparison images + results | ✅ | side-by-side, evidence gallery, component summary, visibility report, CSV/JSON/MD |
| Results from image analysis, no hard-coded answers | ✅ | no filenames/image-specific values in `src/` (dataset-specific abbreviation removed in this audit) |
| Uncertainty explicit; hidden parts never "missing" | ✅ | 5 visibility states; enforced by checker + tests |
| Registration validated before inspection | ✅ | displaced-baseline margin; unreliable ⇒ all UNCERTAIN |
| Single authoritative result across all surfaces | ✅ | one `ComponentResult`; verified by checker (status **and** score) + regression test |
| Dashboard: sample + upload, previews, downloads | ✅ | `app.py`; **browser-verified**; UI bug fixed |

### Problem Statement 2 — architecture / design

| Requirement | Status | Evidence |
|---|---|---|
| Location, position-vs-CAD, dimensions, over/undersize, tolerances & uncertainty | ✅ **(design only)** | `architecture/architecture_explanation.md` §2–§9 with equations; `system_architecture.png` |
| Implemented vs proposed clearly separated | ✅ | GREEN/SOLID = implemented, ORANGE/DASHED = proposed; explicit scope note |
| No claim of mm measurement from an uncalibrated photo | ✅ | explicit statement that single-view uncalibrated mm measurement is impossible |

**PS2 is design-only and labelled as such. No PS2 feature is claimed as implemented.**

---

## 6. Test execution summary

```
python -m pytest -q   ->   47 passed, 0 skipped, 0 failed   (runtime varies with machine load, ~150-330s)
python tools/verify_outputs.py   ->   37 images checked, 5 inspections, 160 component rows — All outputs consistent.
python main.py   ->   exit 0; 5 photos inspected across 2 datasets
Streamlit AppTest (tests/test_app.py)   ->   real AppTest harness (Streamlit 1.65.0 installed), app runs, result produced
tools/capture_dashboard.py   ->   real browser render; screenshots 13–15 saved
```

Logs: `outputs/test_results/pytest_results.txt`, `main_run_log.txt`, `verify_outputs_log.txt`.

**What is NOT claimed:** detection accuracy. Thresholds were chosen on the same 5 photos used to check
results, so the "63 agree / 1 uncertain / 0 missed / 0 false alarm" figure is a **consistency check, not an
independent accuracy**. No held-out labelled data was supplied.

---

## 7. Dashboard verification status

| Check | Result |
|---|---|
| Launches (`streamlit run app.py`) | ✅ real browser via Playwright |
| Sample dataset mode | ✅ runs, produces PASS on BG_00 (14 present, 18 not inspectable) |
| Upload mode + validation of bad files | ✅ unit-tested (7 invalid-upload cases) |
| Inspection executes, annotated results shown | ✅ 8 tabs render; annotated image shown |
| Missing / uncertain shown separately | ✅ (bug in the empty-list path fixed) |
| CSV/JSON/MD/ZIP downloads | ✅ 12 download buttons render |
| Registration-failure banner | ✅ present |

---

## 8. Remaining limitations (honest)

1. **No measured accuracy.** 5 photos, thresholds tuned on the same photos — a consistency check only.
2. **Single viewpoint.** 18/32 (main) and 24/32 (TestCase2) parts are hidden in the CAD view and cannot be
   verified from one camera; they are reported NOT_INSPECTED, never missing.
3. **#25 remains UNCERTAIN** by design (geometry/appearance conflict); forcing ABSENT would require tuning
   the threshold on the test image, which was deliberately not done.
4. The concentric hole test assumes the hole is visibly smaller than the fastener silhouette.
5. **No millimetre measurement** — PS2 (calibration, pose, dimensions, tolerances) is design only.
6. Browser test used headless Chromium via Playwright, not a full manual click-through on an end-user machine.
7. A full `pip install -r requirements.txt` in a brand-new venv on a clean Windows box is still the
   recommended final pre-submission check (only `pip install streamlit` was needed/performed here).

---

## 9. Exact Windows commands

```bat
cd VizExperts_AI_Inspection
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt

python main.py                     :: inspect every photo in every dataset -> outputs\
python -m pytest -q                :: 47 tests
python tools\verify_outputs.py     :: cross-check all reports
streamlit run app.py               :: dashboard at http://localhost:8501
python tools\capture_dashboard.py  :: (optional) regenerate dashboard screenshots (needs playwright)
```
