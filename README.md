# VizExperts – AI-Based CAD vs Real Image Inspection System

Checks whether every component visible in a CAD model is present in a photograph of the physical
assembly (**Problem Statement 1, implemented**), and describes how the system would be extended to verify
component location and dimensions (**Problem Statement 2, architecture only**).

| | Status | Where |
|---|---|---|
| PS1 – presence inspection | implemented, tested | `src/`, `main.py`, `app.py`, `outputs/` |
| PS2 – location & dimension verification | design only (not implemented) | `architecture/` |
| Final compliance checklist | | `FINAL_SUBMISSION_REPORT.md` |
| Independent final-audit report (bugs fixed, verification) | | `FINAL_AUDIT_REPORT.md` |

**Full documentation set** (in `docs/`): `SYSTEM_ARCHITECTURE.md`, `ALGORITHM_EXPLANATION.md`,
`TESTING_AND_VALIDATION.md`, `KNOWN_LIMITATIONS.md`, `REQUIREMENT_COMPLIANCE_MATRIX.md`, `USER_GUIDE.md`,
`VIVA_PREPARATION.md` (28 Q&A), `DEMONSTRATION_GUIDE.md` (5-minute live script).
Problem Statement 2 design: `architecture/architecture_explanation.md`.

---

## Screenshots

All images below are genuine outputs of the running project (no stock or mock-ups).

**Streamlit dashboard** — one inspection, one source of truth across cards, tabs and downloads:

![Dashboard](docs/screenshots/14_dashboard_results.jpg)

**PRESENT vs ABSENT** on a real photo (overall FAIL: washer #10 and nut #24 missing):

![Present and absent components](docs/screenshots/03_TestImage_real_inspection_FAIL.jpg)

**Empty hole vs installed bolt** — the two missing M8 bolts are ABSENT by geometry (edges fit a smaller
concentric outline than the bolt silhouette), not accepted as present:

![Empty-hole evidence](docs/screenshots/09_TestCase2_evidence_empty_holes.jpg)

**Problem Statement 2 architecture** (proposed; green = implemented in PS1, orange dashed = proposed):

![PS2 architecture](docs/screenshots/12_architecture_PS2.png)

---

## 1. Quick start (Windows 10/11, PowerShell or cmd)

```bat
git clone https://github.com/vipul1029/vizexperts-ai-inspection.git
cd vizexperts-ai-inspection
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
streamlit run app.py
python -m pytest -q tests
```

* Python 3.10–3.13, 64-bit.
* `python main.py` inspects all 5 supplied photographs in about 1 minute and writes everything to `outputs/`.
* `streamlit run app.py` opens the dashboard at http://localhost:8501.
* Optional: `python tools\verify_outputs.py` checks that all generated images and reports are mutually
  consistent. `python architecture\render_architecture.py` regenerates the architecture diagram.
* Linux/macOS: `python3 -m venv venv && source venv/bin/activate`, then the same commands.

Single inspection from the command line:
```bat
python main.py --cad dataset\FG_00.png --real dataset\BG_00_TestImage.png --mask dataset\Mask_00_00.bmp --json dataset\0000.json
```
Exit code: 0 = PASS, 1 = FAIL or REVIEW, 2 = invalid input.

---

## 2. Problem and inputs

| Assignment name | Supplied file | Notes |
|---|---|---|
| `*_CAD.png` (CAD reference) | `dataset/FG_00.png` | 4032×3024 RGBA render |
| `*_Real.jpeg` (photo) | `dataset/BG_00.png`, `BG_00_TestImage.png`, `BG_00_TestImage2.png`, `BG_00_TestImage3.png` | 4032×3024 |
| `*_Mask.png` (component mask) | `dataset/Mask_00_00.bmp` | labels stored in the **R channel only** |
| `*_PartNamesToPixelMap.json` | `dataset/0000.json` | 32 entries |
| second assembly (from the ZIP) | `dataset/TestCase2/` | 2902×2176, rear plate, own mask/JSON |

The loader accepts PNG, JPEG, WEBP, BMP and TIFF, so `.jpeg` / `.webp` files work unchanged. Files are
recognised by name pattern: `FG*` = CAD, `BG*` = photos, `Mask*` = mask, `*.json` = map.

## 3. What the system reports

Every JSON component gets two **independent** fields:

* **visibility_status**: `VISIBLE` · `LIMITED_OBSERVABILITY` (mostly occluded in the CAD view) ·
  `OUT_OF_REAL_FRAME` · `NOT_VISIBLE_IN_CAD_VIEW` (hidden; only anti-aliasing slivers in the mask) ·
  `NOT_IN_MASK` (stencil value has no pixels).
* **detected_status**: `PRESENT` · `ABSENT` · `UNCERTAIN` · `NOT_INSPECTED`.

A component that is hidden or not observable is **never** reported as missing; the report states that
another camera angle is needed. The `confidence_score` is a heuristic **evidence score** in [0, 1], not a
calibrated probability.

## 4. Method (Problem Statement 1)

```
inputs ─► validation ─► mask decoding (label channel detected) ─► JSON mapping (all entries audited)
  ─► component extraction: visible region / slivers / unused, depth order from mask topology
  ─► registration: candidates (scale prior, SIFT/ORB+RANSAC, ECC) ─► edge-alignment refinement
       ─► validation against a deliberately displaced baseline (unreliable ⇒ every decision UNCERTAIN)
  ─► per component: local pose search ─► evidence ─► decision ─► images + reports
```

**Registration** (`src/image_registration.py`). Each candidate transform is scored by *oriented edge
support*: the fraction of CAD component-outline points that have a photo edge with the same orientation
within ±4 px. The best plausible candidate is refined by direct pattern search over translation, scale and
rotation. It is accepted only if its score is ≥ 0.45 **and** clearly above the same transform displaced by
12 px. The report also contains a score-vs-displacement profile and a decomposition of the transform
(scale, rotation, shear, translation).
*Observed:* SIFT/ORB find only 0–8 cross-modal matches (render vs photo) and are rejected. The edge
refinement scores 0.87–0.95 against 0.29–0.47 for the displaced baseline on all 5 photos.

**Presence evidence** (`src/component_detector.py`):

1. **Owned-outline edge support** (primary). The test uses only outline points that (a) are visible edges in
   the render and (b) belong to the part. Boundaries shared with a part in front, or with a part of unknown
   depth order, are excluded; e.g. a washer's inner edge is the bolt's outline. Depth order comes from the
   mask: B lies in front of A if B lies inside A's convex hull. Compact parts get a local pose search
   (±30° rotation, because a nut's angle about its axis is arbitrary; ±10 % scale; ±4 px shift).
2. **Concentric hole test** (primary, compact parts). Compares edge support of the outline shrunk to
   60–80 % with that at 100–120 % of nominal size, in the photo and in the render. An empty hole leaves
   edges at a smaller radius than a fastener's silhouette. This stops an empty hole from being accepted as
   a present bolt.
3. **Local contrast, structure NCC** (secondary).
4. **Sibling consistency** (supporting only). Appearance vs strongly-confirmed parts of the same type
   (same JSON name stem).

**Decision** (`src/presence_checker.py`, thresholds in `config/inspection_config.json`):

* PRESENT needs geometric confirmation: score ≥ 0.50, outline support ≥ 0.70 and no hole signature.
* ABSENT if the geometry alone says so (≤ 0.30), or if the geometry is unconfirmed *and* sibling evidence
  corroborates it.
* Sibling appearance can never overturn a geometrically confirmed part; that conflict gives UNCERTAIN.
* Limited observability or an unreliable registration never yields ABSENT.

## 5. Results (`python main.py`)

| Photo | Overall | ABSENT | UNCERTAIN |
|---|---|---|---|
| BG_00 | PASS | – | – |
| BG_00_TestImage | FAIL | #10 large_washer_1, #24 hex nut …1.021 | – |
| BG_00_TestImage2 | PASS | – (retouched patch, bolt present: no false alarm) | – |
| BG_00_TestImage3 | REVIEW | – | #25 hex nut …1.017 (scribbled out: outline partly traced, appearance contradicts siblings) |
| TestCase2/BG_00 | FAIL | #30 Bolts_M8_2, #31 Bolts_M8_1 (empty holes, hole signature) | – |

* Main assembly: 32 JSON entries → 14 inspectable, 15 hidden in the CAD view, 3 not in the mask.
* TestCase2: 8 inspectable, 24 not inspectable.

## 6. Outputs

| Folder / file | Content |
|---|---|
| `outputs/cad/` | annotated CAD reference (ID + name per part) |
| `outputs/real/*_real_inspection.jpg` | photo; every tag shows ID, name, status and score (green/red/orange) |
| `outputs/real/*_missing_components.jpg` | expected locations of ABSENT/UNCERTAIN parts (outline, no fill) |
| `outputs/comparisons/*_side_by_side.jpg` | CAD vs photo + component table |
| `outputs/comparisons/*_registration_check.jpg` | warped outlines, checkerboard, metrics, displacement profile |
| `outputs/evidence/*_evidence_gallery.jpg` | why each flagged part was flagged (CAD crop, photo crop with found/missing edges, sibling) |
| `outputs/evidence/*_component_summary.jpg`, `*_visibility_report.jpg` | evidence table; visibility of all 32 entries |
| `outputs/reports/component_inspection.csv/.json` | all photos × all components with evidence |
| `outputs/reports/inspection_summary.md` | counts, registration quality, reasons for every flagged part |
| `outputs/reports/component_visibility_audit.csv` | visibility status and reason for every entry |
| `outputs/reports/registration_report.json` | all candidates, scores, displacement profile, decomposition |
| `outputs/reports/validation_summary.md` | automated tests vs visual validation vs (unestablished) accuracy |
| `outputs/reports/dataset_inspection_report_*.md/.json` | file, mask encoding and component audit |
| `outputs/reports/per_image/` | per-photo CSV/JSON/summary (identical to the dashboard downloads) |
| `docs/screenshots/` | curated images for submission |

## 7. Dashboard (`streamlit run app.py`)

1. **Sidebar:** choose *Supplied sample dataset* or *Upload files*. Uploads are validated (missing/empty
   files, file types, image decoding, JSON structure, mask-vs-CAD dimensions, mask/JSON match), with
   CAD/photo/mask previews.
2. Optionally adjust the PRESENT/ABSENT thresholds, then **Run Inspection**.
3. You get summary cards, registration status (a failure is shown prominently), and tables of missing and
   uncertain parts with reasons.
4. Tabs: real image, missing components, side-by-side, CAD reference, evidence, visibility, registration,
   component table.
5. **Downloads:** CSV, JSON, summary, every annotated image, or one ZIP.

Dashboard logic lives in `src/dashboard_utils.py` and is unit-tested. The dashboard was **verified in a
real browser** (Streamlit 1.65.0 driven by Playwright + Chromium — see `tools/capture_dashboard.py` and
screenshots `docs/screenshots/13–15`), and `tests/test_app.py` executes it headlessly via Streamlit's own
`AppTest` harness (falling back to a stub module if Streamlit is absent). The browser test exposed a
Streamlit-magic rendering bug (a bare ternary printed a `DeltaGenerator` docstring under the empty
"Missing/Uncertain components" lists) which has been fixed — see `FINAL_AUDIT_REPORT.md`.

## 8. Project structure

```
vizexperts-ai-inspection/
├── app.py                 Streamlit dashboard (layout only)
├── main.py                CLI: batch / single inspection, reports, validation summary
├── config/inspection_config.json   all thresholds and parameters
├── src/
│   ├── config.py  data_loader.py  mask_processor.py  preprocessing.py  geometry.py
│   ├── image_registration.py  component_detector.py  presence_checker.py  inspection.py
│   ├── visualization.py  report_generator.py  dashboard_utils.py
├── tests/                 47 automated tests (+ streamlit_stub.py, test_reported_bugs.py)
├── tools/verify_outputs.py   output consistency checker
├── architecture/          PS2: diagram (.png), Mermaid source (.mmd), renderer, explanation
├── dataset/               original data (unchanged) + TestCase2 + visual_annotations.json
├── outputs/               generated images and reports
├── docs/                  full documentation set + screenshots/ (see list above)
├── .github/workflows/     CI (lint + pipeline + tests)
├── FINAL_SUBMISSION_REPORT.md  FINAL_AUDIT_REPORT.md
└── LICENSE  requirements.txt  requirements-dev.txt  pyproject.toml  README.md  .gitignore
```

Developer setup (lint + tests): `pip install -r requirements-dev.txt` then `ruff check .` and
`python -m pytest -q`.

## 9. Testing and validation

Three kinds of evidence are kept separate (details in `outputs/reports/validation_summary.md`):

* **Automated tests:** 47 tests, 0 skipped (41 original + 6 regression tests for the reported bugs). They
  cover JSON parsing, mask decoding, extraction, bboxes, transforms, registration and its rejection,
  presence and missing detection, the hole case, uncertainty rules, visibility, visualisation, reports,
  invalid inputs, dashboard functions, app execution, and single-source-of-truth consistency across every
  reporting surface.
* **Visual engineering validation:** all output images were reviewed. Compared with the developer's
  visual labels (`dataset/visual_annotations.json`, not supplier ground truth): 63 of 64 inspectable
  decisions agree and 1 is UNCERTAIN, with 0 missed defects and 0 false alarms.
* **Detection accuracy:** **not established.** There is no independent ground truth, 5 photos is far too
  small a sample, and the thresholds were chosen on these same photos.

## 10. Known limitations

* Thresholds are tuned on the 5 supplied photos and need calibration on a labelled production set.
* TestImage3: the scribble closely follows the bolt-head silhouette, so geometry is ambiguous. The part is
  UNCERTAIN (flagged for review), not ABSENT.
* The concentric hole test relies on the hole being visibly smaller than the fastener silhouette.
* Single viewpoint: 18 of 32 parts (main assembly) cannot be verified.
* Extra parts that are not in the CAD view are not reported.
* The registration prior assumes a similar framing of render and photo; large viewpoint changes need the
  PS2 pose module.
* No millimetre measurement: there is no calibration data (see PS2).
* Detection accuracy is not established (thresholds tuned on the same 5 photos used to check results).
