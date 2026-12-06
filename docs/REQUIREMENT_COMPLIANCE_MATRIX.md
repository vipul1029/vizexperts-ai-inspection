# Requirement Compliance Matrix

Status legend: ✅ implemented & verified · ✅(design) architecture only · ⚠️ implemented with a stated
limitation · ❌ not done. Every ✅ row cites concrete evidence (code path, test, or output file), not just
documentation.

---

## Problem Statement 1 — working CAD-vs-real presence inspection

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Read the physical part photograph | ✅ | `data_loader.load_image` (PNG/JPEG/WEBP/BMP/TIFF); `tests/test_pipeline.py` |
| 2 | Read the CAD reference image | ✅ | same loader; RGBA composited |
| 3 | Read the CAD component mask | ✅ | `data_loader.load_mask` detects label channel from data (R channel here); `dataset_inspection_report_*.json` |
| 4 | Read the name→stencil JSON map | ✅ | `data_loader.load_component_map`; key/duplicate/bad-entry warnings |
| 5 | Identify individual components (mask + JSON) | ✅ | `mask_processor.extract_components`; all 32 entries audited in `component_visibility_audit.csv` |
| 6 | PRESENT / ABSENT per inspectable component | ✅ | `presence_checker.decide`; `outputs/reports/component_inspection.csv` |
| 7 | Highlight parts present in both images | ✅ | green outlines + tags, `outputs/real/*_real_inspection.jpg` |
| 8 | Highlight parts absent in the photo | ✅ | red dashed outline at expected location, `outputs/real/*_missing_components.jpg` |
| 9 | Clear comparison images & results | ✅ | side-by-side, evidence gallery, component summary, visibility report + CSV/JSON/MD |
| 10 | Results from image analysis, no hard-coded answers | ✅ | no image-specific values in `src/` (dataset-specific abbreviation removed; grep clean) |
| 11 | Uncertainty explicit; hidden parts never "missing" | ✅ | 4 detected states + 5 visibility states; `test_reported_bugs.py`, `verify_outputs.py` assertion |
| 12 | Registration validated before inspection | ✅ | `image_registration.register` worst-case displaced baseline; `registration_report.json`; `test_pipeline.py` reject test |
| 13 | Empty hole distinguished from installed fastener | ✅ | concentric `shape_factor`; `test_v2_features.py::test_empty_hole_is_not_a_present_bolt`; TestCase2 evidence |
| 14 | Single authoritative result across all surfaces | ✅ | one `ComponentResult`; `verify_outputs.py` cross-checks status **and** score; `test_reported_bugs.py` |
| 15 | CSV report | ✅ | `report_generator`; `component_inspection.csv`, per-image CSVs |
| 16 | JSON report | ✅ | `component_inspection.json`, per-image JSONs |
| 17 | Inspection summary | ✅ | `inspection_summary.md`, per-image summaries |
| 18 | Dataset audit | ✅ | `dataset_inspection_report_*.md/.json` (mask encoding, component table, inconsistencies) |
| 19 | Error handling / input validation | ✅ | `InputValidationError`; mask/CAD aspect check; `test_v2_features.py` 7 invalid-upload cases |
| 20 | Automated tests | ✅ | 47 passed (`pytest_results.txt`) |
| 21 | Streamlit dashboard (sample + upload, previews, downloads) | ✅ | `app.py`; Streamlit `AppTest` + real-browser screenshots 13–15 |

## Problem Statement 2 — location & dimension verification architecture

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 22 | Correct physical location | ✅(design) | `architecture/architecture_explanation.md` §7; diagram stages 7/10 |
| 23 | Position difference vs CAD | ✅(design) | Δp/Δθ equations §2, §7 |
| 24 | Dimensions match CAD | ✅(design) | §8 (sub-pixel edges, primitive fitting) |
| 25 | Oversized / undersized | ✅(design) | §9 guard-band decision table |
| 26 | Tolerances & uncertainty | ✅(design) | §9 GUM budget, ISO 14253-1 |
| 27 | Calibration, distortion, perspective, pose, pixel→mm | ✅(design) | §3–§6 with equations |
| 28 | Implemented vs proposed clearly separated | ✅ | GREEN/SOLID vs ORANGE/DASHED in diagram; scope note; no PS2 code claimed |
| 29 | No mm claim from uncalibrated photo | ✅ | explicit statement in architecture + `KNOWN_LIMITATIONS.md` |

## Final-iteration / audit requirements

| Requirement | Status | Evidence |
|---|---|---|
| Source audit, real bugs fixed | ✅ | `FINAL_AUDIT_REPORT.md` §3 (UI magic bug, registration margin, dead code, uint16 mask, hard-coded name, fabricated claims) |
| No threshold tuning to pass test images | ✅ | config thresholds unchanged across audits; improvements are structural |
| Registration reliability preserved/improved | ✅ | worst-case baseline over 8 directions |
| All outputs consistent | ✅ | `tools/verify_outputs.py` passes |
| Fresh-extraction works | ✅ | `TESTING_AND_VALIDATION.md` §C (24 passed from extracted ZIP) |
| Documentation set | ✅ | `README`, `FINAL_SUBMISSION_REPORT`, `FINAL_AUDIT_REPORT`, and `docs/` (this matrix, architecture, algorithm, testing, limitations, user guide) |
| Accuracy percentage | ❌ (by design) | not objectively measurable without independent ground truth — see `KNOWN_LIMITATIONS.md` |

---

**Compliance summary (objectively measurable items only):** Of the 21 PS1 requirements, **21 are
implemented and verified**. The 8 PS2 requirements are delivered as an **architecture/design** (as the
single-view uncalibrated dataset permits nothing more) and are labelled as such. Detection **accuracy** is
deliberately *not* quantified because no independent ground truth exists.
