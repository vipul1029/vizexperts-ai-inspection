# System Architecture

VizExperts AI Inspection System — CAD vs real-image component presence inspection.

This document describes the **implemented** system (Problem Statement 1). Problem Statement 2
(location/dimension verification) is a **design only**; see `architecture/architecture_explanation.md`
and the "PS1 vs PS2" note at the end.

---

## 1. High-level data flow (Problem Statement 1)

```
 Inputs                         Processing                                   Outputs
 ------                         ----------                                   -------
 CAD render (FG_*.png) ─┐
 Photo      (BG_*.png)  ─┤  1. load & validate  (data_loader)
 Mask       (Mask_*.bmp)─┤  2. decode mask + JSON map (mask_processor,        annotated CAD
 JSON map   (*.json)   ──┘     data_loader)                                   annotated photo
                            3. component extraction + visibility              side-by-side
                               (mask_processor)                               missing-components
                            4. preprocessing: normalised luminance,           evidence gallery
                               gradients (preprocessing)                      component summary
                            5. CAD→photo registration + reliability           visibility report
                               check (image_registration)                     registration check
                            6. per-component evidence (component_detector)     CSV / JSON / MD
                            7. decision PRESENT/ABSENT/UNCERTAIN               dashboard
                               (presence_checker)
                            8. one ComponentResult per part (inspection)
                            9. visualisation + reports (visualization,
                               report_generator)
```

The entire pipeline is orchestrated by `src/inspection.py::run_inspection`, which returns a single
`InspectionResult` object. **Every** output generator (images, CSV, JSON, Markdown, dashboard) reads
from that one object — there is no re-computation of status or score anywhere downstream. This is the
project's "single source of truth" guarantee.

---

## 2. Module map (`src/`)

| Module | Responsibility | Key public functions |
|---|---|---|
| `config.py` | Load/merge `config/inspection_config.json`; project paths | `load_config`, `PROJECT_ROOT` |
| `data_loader.py` | Read images (PNG/JPEG/WEBP/BMP/TIFF), decode mask label channel, parse JSON map; input validation | `load_image`, `load_mask`, `load_component_map` |
| `mask_processor.py` | Connected-component extraction per stencil value; visibility classification; dataset audit rows | `extract_components`, `mask_dataset_rows` |
| `preprocessing.py` | Resize (aspect-preserving), CLAHE luminance, Scharr gradients, image-quality checks | `normalized_gray`, `gradients`, `quality_checks` |
| `geometry.py` | Point/normal transforms, boundary sampling, oriented edge support, bbox/contours | `transform_points`, `oriented_support`, `sample_mask_boundary` |
| `image_registration.py` | Candidate transforms (identity/SIFT/ORB/ECC) + edge-refine; alignment scoring; reliability check | `register` |
| `component_detector.py` | Per-component evidence: owned-outline support, concentric hole test, contrast, NCC, appearance descriptor | `measure_component`, `appearance_descriptor` |
| `presence_checker.py` | Evidence fusion → PRESENT/ABSENT/UNCERTAIN; peer (sibling) grouping | `decide`, `peer_groups` |
| `inspection.py` | End-to-end orchestration; builds `ComponentResult` / `InspectionResult` | `run_inspection` |
| `visualization.py` | All annotated images (CAD, real, side-by-side, missing, evidence, summary, visibility, registration) | `render_all`, `status_tag` |
| `report_generator.py` | CSV/JSON/Markdown reports (per-image and batch), dataset audit | `write_reports`, `write_batch_reports`, `inspection_rows` |
| `dashboard_utils.py` | Testable processing behind the Streamlit app: input validation, inspection, download bundle | `check_inputs`, `run_dashboard_inspection`, `build_downloads`, `flagged` |

Entry points: `main.py` (CLI, batch/single), `app.py` (Streamlit dashboard), `tools/verify_outputs.py`
(output consistency checker), `tools/capture_dashboard.py` (browser screenshots).

---

## 3. The central result objects (`inspection.py`)

```
ComponentResult                         InspectionResult
  component       (CadComponent)          cad_name, real_name
  expected_status (EXPECTED_VISIBLE…)     components : List[ComponentResult]   <-- single source of truth
  detected_status PRESENT/ABSENT/         registration (RegistrationResult)
                  UNCERTAIN/NOT_INSPECTED  mask_analysis, quality_cad/real
  confidence_score (0..1 heuristic)       overall_status  (PASS/FAIL/REVIEW)   <-- documented policy
  visibility_status (5 states)            counts()
  cad_bbox / expected_real_bbox /
  real_bbox (only when PRESENT)
  evidence (dict), decided_by, remarks
```

**Status vocabulary (kept deliberately separate):**

- `detected_status`: `PRESENT` · `ABSENT` · `UNCERTAIN` · `NOT_INSPECTED`
- `visibility_status`: `VISIBLE` · `LIMITED_OBSERVABILITY` · `OUT_OF_REAL_FRAME` ·
  `NOT_VISIBLE_IN_CAD_VIEW` · `NOT_IN_MASK`

A hidden / not-in-mask / out-of-frame part is `NOT_INSPECTED` (or UNCERTAIN) — **never** ABSENT.

**Overall-status policy** (`InspectionResult.overall_status`):

1. registration not reliable → **REVIEW**
2. else any inspectable part ABSENT → **FAIL**
3. else any inspectable part UNCERTAIN → **REVIEW**
4. else → **PASS**

---

## 4. Technologies

- Python 3.10–3.13
- OpenCV (`opencv-python`) — image I/O, feature detection (SIFT/ORB), ECC, template matching, drawing
- NumPy — array maths
- Streamlit — dashboard
- Matplotlib — only for rendering the PS2 architecture diagram
- pytest — automated tests
- (optional) Playwright + Chromium — browser screenshots of the dashboard

---

## 5. PS1 vs PS2

| | PS1 (this system) | PS2 (design) |
|---|---|---|
| Goal | Is each CAD-visible component present in the photo? | Location & dimensional verification (mm) |
| Status | **Implemented, tested** | **Architecture only** — see `architecture/` |
| Output | PRESENT/ABSENT/UNCERTAIN + evidence | Δposition, dimensions, tolerances (proposed) |

PS2 requires camera calibration, a metric scale reference and nominal CAD dimensions that the supplied
single-view uncalibrated dataset does not contain; therefore it is documented, not implemented. No
millimetre measurement is produced or claimed. See `KNOWN_LIMITATIONS.md`.
