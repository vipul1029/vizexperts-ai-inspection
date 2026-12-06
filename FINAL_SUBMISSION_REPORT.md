# Final Submission Report – VizExperts AI Developer Intern Assignment

**Project:** VizExperts – AI-Based CAD vs Real Image Inspection System
**Package:** `VizExperts_AI_Inspection_FINAL.zip`
**Status legend:** ✅ met · ⚠️ met with a stated limitation · ❌ not met

---

## 1. Summary of results

| Photo | Overall | ABSENT (missing) | UNCERTAIN | Registration (score vs displaced baseline) |
|---|---|---|---|---|
| BG_00 | PASS | – | – | 0.889 vs 0.299 ✔ |
| BG_00_TestImage | FAIL | #10 large_washer_1, #24 hex nut …BRep_1.021 | – | 0.873 vs 0.293 ✔ |
| BG_00_TestImage2 | PASS | – | – | 0.877 vs 0.344 ✔ |
| BG_00_TestImage3 | REVIEW | – | #25 hex nut …BRep_1.017 | 0.888 vs 0.306 ✔ |
| TestCase2 / BG_00 | FAIL | #30 Bolts_M8_2, #31 Bolts_M8_1 | – | 0.953 vs 0.470 ✔ |

* **JSON components processed:** 32 per photo, all reported.
  * Main assembly: 14 inspectable, 15 hidden in the CAD view (sliver-only mask regions), 3 not in the mask.
  * TestCase2: 8 inspectable, 24 not inspectable.
* **Automated tests:** 47 passed, 0 skipped, 0 failed (`outputs/test_results/pytest_results.txt`);
  includes 6 new regression tests for the reported contradictions and a real Streamlit `AppTest` run.
  See `FINAL_AUDIT_REPORT.md` for the independent final-audit findings and corrections.
* **Output consistency:** `tools/verify_outputs.py` reports 37 images, 5 inspections and 160 component rows,
  all consistent.
* **Comparison with the developer's visual labels** (not supplier ground truth): 63 agree, 1 uncertain,
  0 missed defects, 0 false alarms. This is **not** a measured accuracy.

---

## 2. What was modified in this final iteration

| Area | Change | File(s) |
|---|---|---|
| Boundary ownership (bug fix) | Outline points shared with a part in front, or with a part of undetermined depth order, are no longer counted against a part. Depth order comes from convex-hull containment in the mask, which also works for the open, C-shaped visible regions of washers. Previously the shared boundary with the bolt stub pulled M8_nuts_3 down to UNCERTAIN. | `component_detector.py`, `inspection.py` |
| Local pose search | Replaces the noisy NCC offset (it often hit the ±6 px search limit) that the old code used to shift masks. Compact parts: rotation ±30°, scale ±10 %, translation ±4 px. Large parts: translation only. The real-image mask and bbox now come from the best-fitting pose. | `component_detector.py` |
| Concentric hole test (new cue) | Distinguishes an empty hole from a present fastener by comparing edge support at shrunk (60–80 %) and enlarged (100–120 %) outlines, in the photo and in the render. | `component_detector.py` |
| Decision rules | Sibling appearance is now *supporting evidence only*: it can corroborate an unconfirmed part as ABSENT but can never overturn geometric confirmation (that conflict gives UNCERTAIN). PRESENT requires geometric confirmation and no hole signature. | `presence_checker.py` |
| Visibility status | New field, separate from presence: VISIBLE / LIMITED_OBSERVABILITY / OUT_OF_REAL_FRAME / NOT_VISIBLE_IN_CAD_VIEW / NOT_IN_MASK. Hidden or limited parts are never ABSENT; they are flagged as needing another camera angle. | `inspection.py`, `component_detector.py` |
| Registration diagnostics | Score-vs-displacement profile (0–20 px), transform decomposition (scale, rotation, shear, translation, perspective), all candidates recorded. | `image_registration.py` |
| Input validation | A mask whose aspect ratio differs from the CAD image is rejected; resolution-only differences are resampled with a warning. | `inspection.py`, `dashboard_utils.py` |
| Visual outputs | Every tag carries ID, name, status and score; tags avoid covering parts and leader lines never cross tags. Shared boundaries are drawn once. The missing view uses outline, dashed box and crosshair with no fill. New views: evidence gallery, component summary, visibility report. Registration diagnostics are larger and more detailed. | `visualization.py` |
| Reports | Required files in `outputs/reports/`: `component_inspection.csv/.json`, `inspection_summary.md`, `component_visibility_audit.csv`, `registration_report.json`, `validation_summary.md`; per-photo reports in `per_image/`. | `report_generator.py`, `main.py` |
| Dashboard | Processing moved to a testable module. Adds previews (CAD, photo, colourised mask), validation of missing, empty, unsupported, corrupt and mismatched files, missing/uncertain/visibility tables, prominent registration-failure banner, downloads for every image plus a ZIP, and version-tolerant Streamlit calls. | `app.py`, `dashboard_utils.py` |
| Tests | 18 → 41 tests: hole vs bolt, sibling rules, limited observability, visibility for every entry, mask aspect rejection, all views readable, missing view not filled, batch-report consistency, 7 invalid-upload cases, dataset discovery (missing/empty), download bundle, app execution in 4 scenarios. | `tests/` |
| PS2 architecture | Redrawn as the requested 11-stage pipeline with GREEN/SOLID vs ORANGE/DASHED. The explanation now includes equations (pinhole, distortion, calibration error, homography, PnP, pixel→mm, deviations, ISO 1101 position, GUM uncertainty, ISO 14253-1 guard bands). | `architecture/` |
| Packaging | Clean folder regenerated from scratch (no stale outputs), output consistency checker, curated screenshots. | `tools/`, `docs/screenshots/` |

## 3. Investigated cases

| Case | Before | After | Evidence (see `outputs/evidence/*_evidence_gallery.jpg`) |
|---|---|---|---|
| **A. TestCase2: two missing bolts** | UNCERTAIN | **ABSENT** (resolved) | Photo edges fit a *smaller concentric* outline: support ratio 1.59 / 1.62 vs CAD 0.33 / 0.58, so shape factor 0. The gallery shows the expected hexagon around an empty round hole. Outline support alone (0.71 / 0.61) would not have been enough. |
| **B. M8_nuts_3** | UNCERTAIN | **PRESENT** (resolved) | The defect was methodological: its boundary with the bolt stub (undetermined depth order) was being scored. With ownership-aware outlines, support is 0.92–0.96 in all 4 photos. |
| **C. TestImage: missing large washer** | ABSENT | ABSENT (confirmed) | Owned outline support 0.28 (washer) and 0.20 (bolt head) vs ≥ 0.93 for the other washers; the paint patch is flat. Decided by geometry alone. |
| **D. TestImage3: scribbled bolt head** | ABSENT | **UNCERTAIN** (deliberately) | The scribble's boundary closely follows the bolt silhouette (outline support 0.77, concentric ratio 1.01 ≈ CAD 0.93). Its appearance clearly differs from confirmed siblings (similarity 0.82 vs ≥ 0.94). Under the rule "sibling consistency is supporting evidence only", geometry and appearance conflict, so the part is UNCERTAIN and the photo is flagged REVIEW (the defect is not passed). The earlier ABSENT relied mainly on the sibling cue, which the brief excludes as primary evidence. |

**Remaining uncertain case:** #25 in TestImage3 (reason above). It could become ABSENT only by raising the
outline-confirmation threshold from 0.70 to about 0.85, i.e. tuning on the test image. That was not done.

## 4. All 32 JSON components (main assembly)

* Mask decoding verified from the data: 24-bit BMP; labels in the **R channel** (B and G are 0); 29 non-zero
  values; no values outside the JSON.
* 14 components have a valid connected region: #2, 6–10, 16, 22–27, 32.
* 15 components exist only as anti-aliasing slivers (largest piece ≤ 181 px; e.g. side_cover 925 pieces,
  4333 px): #1, 3, 4, 5, 11–15, 17–21, 28. They are hidden in this CAD view, so another view is required.
* 3 JSON values have no pixels: #29, 30, 31.
* Every entry appears in `component_visibility_audit.csv`, `component_inspection.csv` and the visibility
  report image with its reason. No geometry is invented for non-extractable entries (no real bbox, no
  outline).

---

## 5. Compliance checklist – original assignment

### Problem Statement 1 – working code

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Read the physical part image (`*_Real.jpeg`) | ✅ | `data_loader.load_image`; JPEG/PNG/WEBP/BMP/TIFF; supplied photos are PNG |
| 2 | Read the CAD reference image (`*_CAD.png`) | ✅ | same loader; RGBA composited |
| 3 | Read the CAD component mask (`*_Mask.png`) | ✅ | `load_mask` detects the label channel from data (R channel here); supplied as .bmp |
| 4 | Read the name→pixel-value JSON (`*_PartNamesToPixelMap.json`) | ✅ | `load_component_map`; key mismatch, duplicates and bad entries reported |
| 5 | Identify individual components using mask + JSON | ✅ | `mask_processor.extract_components`; all 32 entries; dataset audit reports |
| 6 | Determine PRESENT / ABSENT per inspectable component | ✅ | PRESENT/ABSENT/UNCERTAIN with evidence; `component_inspection.csv` |
| 7 | Highlight parts present in both CAD and real images | ✅ | green outlines + tags (`outputs/real/*_real_inspection.jpg`, side-by-side) |
| 8 | Highlight parts absent in the real image | ✅ | red dashed outline at expected location (`*_missing_components.jpg`) |
| 9 | Clear visual comparison images and inspection results | ✅ | side-by-side, evidence gallery, component summary, visibility report, CSV/JSON/MD |
| – | Results from image analysis, no hard-coded answers | ✅ | no filenames or image-specific values in `src/`; visual labels are used only by the validation report |
| – | Uncertainty explicit, hidden parts never "missing" | ✅ | visibility status + decision rules; tested |
| – | Registration validated before inspection | ✅ | displaced-baseline test; unreliable ⇒ all UNCERTAIN; tested |
| – | Dashboard with sample + upload modes, previews, downloads | ✅ | implemented, unit-tested, executed by Streamlit `AppTest`, **and browser-tested** (Playwright+Chromium); see screenshots 13–15 |

### Problem Statement 2 – high-level architecture

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Correct physical location | ✅ (design) | stages 7, 10; §7 of `architecture_explanation.md` |
| 2 | Position difference from CAD reference | ✅ (design) | Δp, Δθ equations, reference frames §2 |
| 3 | Dimensions match CAD model | ✅ (design) | stage 8, sub-pixel edges, primitive fitting §8 |
| 4 | Oversized / undersized | ✅ (design) | guard-band decision table §9 |
| 5 | Tolerances and uncertainty handling | ✅ (design) | GUM budget, expanded uncertainty, ISO 14253-1, TUR ≥ 4 §9 |
| – | Calibration, perspective correction, 3-D pose, CAD geometry, pixel→mm | ✅ (design) | §3–§6 with equations |
| – | Clearly separated from PS1 | ✅ | GREEN/SOLID vs ORANGE/DASHED in the diagram and Mermaid source; scope note; no PS2 code |
| – | No claim of mm measurement from an uncalibrated photo | ✅ | explicit statement in the explanation and README |

### Final-iteration requirements

| Requirement | Status | Note |
|---|---|---|
| Source audit, bugs fixed | ✅ | see §2: ownership bug, noisy NCC offset, outline drawing, mask aspect validation, empty-dataset handling |
| Improved detection without hard-coding or lowered thresholds | ✅ | new geometric cues; ABSENT threshold unchanged (0.30) |
| Empty hole never accepted as a bolt | ✅ | concentric test; synthetic test + TestCase2 |
| Visibility status separate from presence | ✅ | 5 visibility states |
| All 32 entries audited | ✅ | §4 |
| Registration: validation, rejection, overlays, diagnostics, metrics in report | ✅ | `registration_report.json`, `*_registration_check.jpg`; rejection tested |
| Colour code GREEN/RED/ORANGE/GREY | ✅ | consistent across all views and the dashboard |
| Every annotation has ID, name, status, score | ✅ | tags on photo views; the CAD view shows ID + name (no status exists there) |
| Required reports | ✅ | all six files present in `outputs/reports/` |
| Dashboard tested in browser | ✅ | Playwright + Chromium against `streamlit run app.py`; screenshots 13–15; a magic-render bug was found and fixed |
| All tests pass, none skipped | ✅ | 47 / 47 |
| Fresh installation from README | ✅ | `pip install streamlit` succeeded; full pipeline, tests, verifier and dashboard all run |
| Detection accuracy | not established | no independent ground truth; stated in `validation_summary.md` |

---

## 6. Testing status – what was and was not done

> **Final-audit correction (2026-12-05).** The three rows below were updated after the independent audit;
> the earlier version of this table overstated the build environment and understated the testing. The
> **verified** final-audit environment is **Python 3.10.11, opencv-python 4.11.0, numpy 1.26.4,
> streamlit 1.65.0, matplotlib 3.10.8, pytest 8.2.0** (not "Python 3.13 / OpenCV 5.0 / NumPy 2.5"). See
> `FINAL_AUDIT_REPORT.md`.

| Kind | Done | Not done |
|---|---|---|
| Automated software tests | 47 tests pass, 0 skipped (41 original + 6 new regression tests) | – |
| Dashboard | every line of `app.py` executed by `tests/test_app.py`; with Streamlit installed the test uses Streamlit's `AppTest` harness. The app was **also rendered in a real browser** (Playwright + Chromium, `tools/capture_dashboard.py`), which exposed a Streamlit-magic bug (a bare ternary printed a `DeltaGenerator` docstring) — **fixed and re-verified** | – |
| Fresh installation | project extracted into an empty folder; `pip install streamlit` succeeded; `main.py`, `pytest`, `tools/verify_outputs.py` and `streamlit run app.py` all run with opencv-python 4.11.0 / numpy 1.26.4 / Python 3.10.11 | full `pip install -r requirements.txt` from a clean venv on an end-user Windows machine (recommended final check) |
| Visual validation | every output image reviewed; strengthened consistency checker passes (now also cross-checks `confidence_score`, per-image JSON, and "hidden != ABSENT") | – |
| Accuracy | – | not measurable without independent labelled data |

## 7. Known limitations

1. Thresholds were set while inspecting the same 5 photos; they need calibration on a labelled production set.
2. TestImage3 #25 remains UNCERTAIN (geometry and appearance conflict).
3. The hole test assumes the hole is visibly smaller than the fastener silhouette.
4. One viewpoint: 18 of 32 parts (main) and 24 of 32 (TestCase2) cannot be verified.
5. Extra parts that are absent from the CAD view are not reported.
6. Registration assumes similar framing of render and photo; large viewpoint changes need the PS2 pose module.
7. No millimetre measurement (no calibration data); PS2 is design only.
8. Thresholds are shared across the 5 supplied photos (tuning set == evaluation set), so the "63 agree"
   figure is a consistency check, not an independent accuracy. A held-out labelled set is still needed.

## 8. Windows commands

```bat
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
streamlit run app.py
python -m pytest -q tests
python tools\verify_outputs.py
```

## 9. Locations

| What | Where |
|---|---|
| Submission screenshots | `docs/screenshots/` (12 images, listed in `docs/screenshots/README.md`) |
| Required reports | `outputs/reports/` |
| Annotated images | `outputs/cad/`, `outputs/real/`, `outputs/comparisons/`, `outputs/evidence/` |
| Test logs | `outputs/test_results/` (`pytest_results.txt`, `main_run_log.txt`, `verify_outputs_log.txt`) |
| PS2 architecture | `architecture/system_architecture.png`, `.mmd`, `architecture_explanation.md` |
| Final ZIP | `VizExperts_AI_Inspection_FINAL.zip` |
