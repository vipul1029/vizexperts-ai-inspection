# Inspection summary (all photographs)

Generated 2026-12-06 05:38 UTC. confidence_score is a heuristic evidence score in [0,1] (geometric evidence x sibling factor); it is NOT a calibrated probability.

| Dataset | Photo | Overall | JSON parts | Inspectable | Not inspectable | PRESENT | ABSENT | UNCERTAIN | Registration |
|---|---|---|---|---|---|---|---|---|---|
| dataset | BG_00.png | **PASS** | 32 | 14 | 18 | 14 | 0 | 0 | edge_refine 0.889 vs 0.644 (ok) |
| dataset | BG_00_TestImage.png | **FAIL** | 32 | 14 | 18 | 12 | 2 | 0 | edge_refine 0.873 vs 0.636 (ok) |
| dataset | BG_00_TestImage2.png | **PASS** | 32 | 14 | 18 | 14 | 0 | 0 | edge_refine 0.877 vs 0.638 (ok) |
| dataset | BG_00_TestImage3.png | **REVIEW** | 32 | 14 | 18 | 13 | 0 | 1 | edge_refine 0.888 vs 0.640 (ok) |
| dataset/TestCase2 | BG_00.png | **FAIL** | 32 | 8 | 24 | 6 | 2 | 0 | edge_refine 0.953 vs 0.787 (ok) |

## dataset / BG_00.png: PASS

- All inspectable components PRESENT.

## dataset / BG_00_TestImage.png: FAIL

- **ABSENT** #10 large_washer_1 (score 0.10, decided by geometry): Expected outline not found in photo (support 0.28)
- **ABSENT** #24 hex nut style 1 gradeab_iso-7_BRep_1.021 (score 0.06, decided by geometry): Expected outline not found in photo (support 0.20)

## dataset / BG_00_TestImage2.png: PASS

- All inspectable components PRESENT.

## dataset / BG_00_TestImage3.png: REVIEW

- **UNCERTAIN** #25 hex nut style 1 gradeab_iso-7_BRep_1.017 (score 0.26, decided by geometry vs appearance conflict): Outline confirmed (support 0.77) but appearance differs strongly from sibling parts (similarity 0.82): manual review

## dataset/TestCase2 / BG_00.png: FAIL

- **ABSENT** #30 Bolts_M8_2 (score 0.00, decided by geometry): Edges fit a smaller concentric outline better than the part silhouette (ratio 1.59 vs CAD 0.33): signature of an empty hole/recess
- **ABSENT** #31 Bolts_M8_1 (score 0.00, decided by geometry): Edges fit a smaller concentric outline better than the part silhouette (ratio 1.62 vs CAD 0.58): signature of an empty hole/recess

Per-component evidence: `component_inspection.csv`. Visibility of all JSON entries: `component_visibility_audit.csv`. Alignment metrics: `registration_report.json`.
