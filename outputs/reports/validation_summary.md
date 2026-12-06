# Validation summary

This document separates three different kinds of evidence. They must not be confused.

## A. Automated software tests

- Last recorded pytest run: `47 passed in 106.48s (0:01:46)` (see `outputs/test_results/pytest_results.txt`)

## B. Visual engineering validation

Every generated image in `outputs/` was opened and checked against the photographs. The table compares system decisions with the developer's **visual labels** (`dataset/visual_annotations.json`). These labels are not supplier ground truth.

### Registration

| Dataset | Photo | Method | Alignment score | Displaced baseline | Status |
|---|---|---|---|---|---|
| dataset | BG_00.png | edge_refine | 0.889 | 0.644 | validated |
| dataset | BG_00_TestImage.png | edge_refine | 0.873 | 0.636 | validated |
| dataset | BG_00_TestImage2.png | edge_refine | 0.877 | 0.638 | validated |
| dataset | BG_00_TestImage3.png | edge_refine | 0.888 | 0.640 | validated |
| dataset/TestCase2 | BG_00.png | edge_refine | 0.953 | 0.787 | validated |

### Component decisions vs visual labels

- Inspectable component decisions: 64
- Agree with visual label: 63
- UNCERTAIN (deferred to manual review; never counted as absent): 1
- Missed defects (system PRESENT, visually absent): 0
- False alarms (system ABSENT, visually present): 0

#### dataset / BG_00 -> PASS
- 14 decisions agree with the visual label

#### dataset / BG_00_TestImage -> FAIL
- correctly flagged missing: #10 large_washer_1 (visual: absent, system: ABSENT)
- correctly flagged missing: #24 hex nut style 1 gradeab_iso-7_BRep_1.021 (visual: absent, system: ABSENT)
- 14 decisions agree with the visual label

#### dataset / BG_00_TestImage2 -> PASS
- 14 decisions agree with the visual label

#### dataset / BG_00_TestImage3 -> REVIEW
- **uncertain**: #25 hex nut style 1 gradeab_iso-7_BRep_1.017 (visual: absent, system: UNCERTAIN)
- 13 decisions agree with the visual label

#### dataset/TestCase2 / BG_00 -> FAIL
- correctly flagged missing: #30 Bolts_M8_2 (visual: absent, system: ABSENT)
- correctly flagged missing: #31 Bolts_M8_1 (visual: absent, system: ABSENT)
- 8 decisions agree with the visual label

## C. Detection accuracy

**Not established.** No independent ground-truth labels were supplied, and 5 photographs of 2 assemblies (64 component decisions, 5 visually missing parts) are far too few to estimate precision, recall or accuracy. The decision thresholds in `config/inspection_config.json` were chosen while inspecting these same photographs, so section B is a consistency check, not an unbiased test.
