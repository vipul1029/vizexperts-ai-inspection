# Viva Preparation — VizExperts AI Inspection System

Concise, technically honest answers for a university viva. Everything here reflects what the code actually
does. Where a capability is *not* present (e.g. calibrated accuracy, mm measurement), the answer says so.

---

## A. Project overview

**Q1. What does this project do?**
It checks whether every component that is visible in a CAD model is actually present in a photograph of the
assembled product. For each component it outputs PRESENT, ABSENT, UNCERTAIN, or NOT_INSPECTED, with visual
evidence and machine-readable reports. This is Problem Statement 1. Problem Statement 2 (measuring
component *location* and *dimensions* in millimetres) is delivered as an architecture/design only.

**Q2. What are the inputs?**
Four files per assembly: a CAD render (`FG_*.png`), a photograph (`BG_*.png`), a segmentation mask
(`Mask_*.bmp`) where each component has a stencil value, and a JSON map from component name → stencil value
(`*.json`).

**Q3. What is the output?**
Annotated images (CAD, photo, side-by-side, missing-components, evidence gallery, component summary,
visibility report, registration check), plus CSV/JSON/Markdown reports, and an overall PASS/FAIL/REVIEW per
photo. A Streamlit dashboard presents all of this interactively.

**Q4. Which technologies?**
Python, OpenCV (image processing, SIFT/ORB, ECC, template matching), NumPy, Streamlit (dashboard),
Matplotlib (only to render the PS2 architecture diagram), pytest (tests).

## B. The computer-vision pipeline

**Q5. Walk me through the pipeline.**
Load & validate inputs → decode the mask label channel and parse the JSON map → extract one region per
stencil value and classify its visibility → preprocess (normalised luminance + gradients) → register the
CAD onto the photo and validate that registration → for each component, measure geometric evidence at its
expected location → fuse the evidence into a decision → emit one result object that feeds every image and
report.

**Q6. Why not just compare colours between CAD and photo?**
A CAD render and a real photo differ hugely in colour, lighting, texture and background. Colour matching is
unreliable. The system matches **geometry** — edges and outlines — which transfers across the two
modalities far better, and uses appearance only as supporting evidence.

**Q7. How is the mask decoded?**
`load_mask` detects the label channel from the data rather than assuming it: single-channel used directly;
if one colour channel varies, that channel holds the labels (the supplied mask uses the R channel);
identical channels → grayscale; otherwise 8-bit channels are packed as R+256·G+65536·B. A 16-bit
multi-channel mask is rejected because that packing would alias.

**Q8. How are components identified?**
`extract_components` runs connected-components per stencil value. A component is inspectable only if it has
a connected region above a minimum area; values that appear only as anti-aliasing slivers are "hidden in
CAD view"; values with no pixels are "not in mask".

## C. Registration

**Q9. How do you align the CAD to the photo?**
Several candidate transforms are estimated — identity (resolution scaling), SIFT and ORB homographies with
RANSAC, and ECC on gradient-magnitude images (affine and homography) — then an edge-refine step directly
maximises an alignment score. Each candidate passes a sanity check (bounded shift, plausible scale, no
fold-over), and the highest-scoring sane candidate is chosen.

**Q10. What is the alignment score?**
The fraction of CAD component-outline points that have an orientation-consistent photo edge within a
tolerance (4 px). "Orientation-consistent" means the photo's gradient direction matches the outline normal.

**Q11. How do you know the registration is trustworthy?**
A discriminability test: the chosen transform is displaced by 3× tolerance in 8 directions (4 axis + 4
diagonal) and we take the **worst-case** (highest) displaced score. Registration is reliable only if the
peak score ≥ 0.45 **and** exceeds that worst-case baseline by > 0.1. If not reliable, every decision is
downgraded to UNCERTAIN — we never report presence/absence on a bad alignment.

**Q12. Why worst-case over 8 directions instead of one probe?**
An assembly with long straight edges can "slide" along one axis with little score loss. A single diagonal
probe would miss that ambiguity; the worst-case over several directions captures the real risk. On the
supplied data the peaks (0.87–0.95) still beat the worst-case baselines (0.64–0.79) with margins
0.165–0.247.

## D. Component detection & decision

**Q13. How do you decide if one component is present?**
Primarily by **owned-outline edge support**: how much of the part's own outline (points it owns, not shared
with a part in front) has matching edges in the photo at its expected location, after a small local pose
search (rotation/scale/shift). This is combined with a concentric hole test, local contrast, structure NCC,
and sibling appearance.

**Q14. How do you tell an empty hole from an installed bolt?** *(key question)*
With a **concentric test**: compare edge support of the outline shrunk to 60–80 % vs 100–120 % of nominal
size, in both the photo and the render. An empty hole/recess produces edges at a *smaller* radius than the
fastener silhouette. If the photo's inner/outer ratio exceeds the CAD's, `shape_factor` drops toward 0 and
the component cannot be PRESENT — even though some edges exist at the location. In TestCase2 the two missing
M8 bolts have outline support 0.71/0.61 (edges present!) but shape_factor 0, so they are correctly ABSENT.

**Q15. What are the decision thresholds?**
PRESENT needs geometric_score ≥ 0.50, boundary_support ≥ 0.70, and shape_factor ≥ 0.90 (no hole
signature). ABSENT if geometric_score ≤ 0.30 (or unconfirmed geometry corroborated by sibling
inconsistency). Otherwise UNCERTAIN. Values are in `config/inspection_config.json` and were **not** tuned
to make specific test images pass.

**Q16. What is the role of sibling consistency?**
Appearance is compared to other strongly-confirmed instances of the same part type. It is **supporting
evidence only**: it can corroborate an unconfirmed part as ABSENT, but it can never overturn geometric
confirmation — if geometry confirms a part but appearance disagrees, the result is UNCERTAIN, not ABSENT.
Missing parts cannot "vouch" for each other because peers must themselves be strongly confirmed.

**Q17. What is `confidence_score`? Is it a probability?**
No. It is a heuristic evidence score in [0,1] = geometric_score × sibling factor. It is explicitly **not** a
calibrated probability; calibration would require a labelled dataset we do not have.

## E. Consistency & correctness

**Q18. How do you guarantee the dashboard, images and CSV agree?**
There is a single `ComponentResult` per component, produced once by the decision stage. Every output
generator reads from it — none recomputes status or score. A consistency checker (`tools/verify_outputs.py`)
verifies status **and** score match across the CSV, consolidated JSON, per-image CSV/JSON and the summary,
and that no hidden part is ever ABSENT. Regression tests assert the same.

**Q19. The same component ID showed different results once — explain.**
Those were two *different* assemblies. In the main assembly, ids 30/31 are hex nuts with no mask pixels →
NOT_INSPECTED. In TestCase2, ids 30/31 are M8 bolts that are genuinely missing → ABSENT. Same number,
different parts, different datasets — not a contradiction. An earlier build also printed the geometric cue
(≈0.77) as the headline on one image and the fused score (0.26) on another for component #25; the current
build prints the fused score and the same status everywhere.

**Q20. Can a hidden component be reported as missing?**
No — by design and by test. Hidden (CAD-view), not-in-mask, and out-of-frame components are NOT_INSPECTED
(or UNCERTAIN), never ABSENT. This is enforced in the decision logic, in the consistency checker, and in a
regression test.

## F. Problem Statement 2 & honesty

**Q21. Is Problem Statement 2 implemented?**
No. It is an **architecture/design** (see `architecture/architecture_explanation.md`): camera calibration,
lens distortion, perspective correction, 6-DoF pose, pixel→mm, tolerances and uncertainty. The supplied
single-view uncalibrated dataset has no intrinsics, scale reference or nominal dimensions, so millimetre
measurement is impossible from it. Implemented vs proposed blocks are colour-coded in the diagram.

**Q22. What is your detection accuracy?**
Not established. There is no independent ground truth, and the thresholds were set on the same 5 photos used
to check results, so any agreement figure is a consistency check, not a measured accuracy. I deliberately do
not quote a precision/recall/accuracy percentage.

## G. Testing & limitations

**Q23. How is it tested?**
47 automated pytest tests: JSON/mask/mapping, geometry, registration (recovery and rejection), presence and
missing detection, empty-hole, sibling rules, visibility, visualisation, report consistency, invalid
inputs, dashboard execution (Streamlit AppTest), plus 6 regression tests for the previously reported bugs.
The dashboard was also rendered in a real browser (Playwright + Chromium). The ZIP was re-extracted and the
tests re-run from the fresh copy.

**Q24. What are the main limitations?**
Single viewpoint (many parts not inspectable), no measured accuracy, no mm measurement (PS2 is design), the
concentric test assumes the hole is smaller than the fastener, and confidence is heuristic not calibrated.
Full list in `docs/KNOWN_LIMITATIONS.md`.

**Q25. How would you handle false positives / false negatives?**
The design is conservative: geometry is primary, appearance can only support, hidden parts are never
flagged missing, and ambiguous cases go to UNCERTAIN (REVIEW) rather than a forced PASS/FAIL. To actually
*quantify* and reduce false rates you would need a labelled multi-view dataset to measure precision/recall
and then calibrate the thresholds — which is future work, not claimed here.

**Q26. What would you add next?**
Multi-view fusion (to inspect currently-hidden parts), threshold calibration on labelled data with reported
precision/recall, and implementing the PS2 metrology chain once calibration data and nominal CAD dimensions
are available.

**Q27. Why is TestImage3 #25 UNCERTAIN and not ABSENT?**
The nut is scribbled over; the scribble's outline closely follows the real silhouette (support 0.77) so
geometry looks present, but the appearance is unlike confirmed siblings. Geometry and appearance conflict,
so the honest output is UNCERTAIN and the photo is flagged REVIEW — the possible defect is not passed.
Forcing ABSENT would mean tuning a threshold to that one image.

**Q28. If the photo is a completely different view, what happens?**
Registration fails the reliability test, a prominent banner is shown, and all component decisions become
UNCERTAIN — the system refuses to produce misleading PRESENT/ABSENT results.
