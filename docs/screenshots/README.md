# Submission screenshots

| File | Shows |
|---|---|
| 01_cad_reference_annotated.jpg | CAD reference: 14 visible components outlined with ID + name; hidden/unused IDs listed |
| 02_BG_00_real_inspection_PASS.jpg | Reference photo: all 14 inspectable parts PRESENT (tags: ID, name, status, score) |
| 03_TestImage_real_inspection_FAIL.jpg | Top-right washer (#10) and bolt head (#24) ABSENT |
| 04_TestImage_missing_components.jpg | Expected location of the missing parts (outline, dashed box, crosshair; no fill) |
| 05_TestImage2_no_false_alarm.jpg | Retouched patch around a bolt that is still present: no false alarm |
| 06_TestImage3_side_by_side.jpg | CAD vs photo + component table; scribbled bolt head flagged UNCERTAIN |
| 07_TestImage3_evidence_uncertain.jpg | Why #25 is UNCERTAIN: outline traced by the scribble, appearance unlike siblings |
| 08_TestCase2_side_by_side.jpg | Second assembly: two plate bolts ABSENT |
| 09_TestCase2_evidence_empty_holes.jpg | Hole signature: edges fit a smaller concentric outline (empty hole) |
| 10_visibility_report_32_components.jpg | Visibility status and reason for all 32 JSON components |
| 11_registration_diagnostics.jpg | Warped outlines, checkerboard, metrics, score vs deliberate displacement |
| 12_architecture_PS2.png | Problem Statement 2 architecture (green = implemented, orange dashed = proposed) |
| 13_dashboard_initial.jpg | Streamlit dashboard, initial state (sidebar inputs + threshold sliders) |
| 14_dashboard_results.jpg | Dashboard after Run Inspection: PASS, summary cards, VALIDATED registration, tabs, annotated image |
| 15_dashboard_evidence_tab.jpg | Dashboard Evidence tab (per-component evidence gallery + summary) |

**Dashboard screenshots 13–15 are real browser captures.** Streamlit 1.65.0 was installed in the final-audit
environment and the dashboard was driven with Playwright + Chromium (see `tools/capture_dashboard.py`); it was
also executed headlessly by Streamlit's own `AppTest` harness in `tests/test_app.py`. Screenshots 01–12 are
pipeline outputs copied from `outputs/`.
