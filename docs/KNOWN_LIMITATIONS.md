# Known Limitations

Stated honestly. None of these are hidden, and none are "worked around" by faking data.

## 1. Detection accuracy is not established
No independent ground-truth labels were supplied, and the decision thresholds were chosen while
inspecting the same 5 photographs used to check results. The agreement with the developer's visual labels
is a **consistency check, not a measured accuracy**. Five photographs of two assemblies are far too few to
estimate precision, recall or accuracy. **No accuracy percentage is claimed.**

## 2. Single camera viewpoint
Only one photo per assembly is available. Many CAD components are hidden in that view:
- Main assembly: of 32 JSON entries, 14 are inspectable, 15 are hidden in the CAD view (mask slivers only),
  3 have no mask pixels.
- TestCase2: 8 inspectable, 24 not inspectable.

Hidden / not-in-mask / out-of-frame parts are reported as **NOT_INSPECTED** (with a reason) — **never**
as missing. Verifying them requires additional camera angles.

## 3. No millimetre measurement (Problem Statement 2 is design only)
Physical dimensions cannot be measured from a single uncalibrated 2-D photograph. This needs the
calibration chain described in `architecture/architecture_explanation.md`: camera intrinsics, lens
distortion, a metric scale reference, 6-DoF pose, and nominal CAD dimensions. The supplied dataset
contains none of these, so PS2 is documented as an architecture, not implemented. No dimensional result
is produced or claimed.

## 4. The concentric (empty-hole) test has a precondition
It assumes the empty hole/recess is visibly **smaller** than the fastener silhouette. A fastener whose
hole is the same apparent size as its head, or a recess the same size as the part, would not show the
"edges at a smaller radius" signature.

## 5. Registration assumes similar framing
The initial guess assumes the render and photo share roughly the same framing (scale/translation plus mild
perspective). A large viewpoint change would need the PS2 pose module. Unreliable registrations are
detected and cause all decisions to become UNCERTAIN rather than producing misleading results.

## 6. Confidence is a heuristic score, not a probability
`confidence_score` ∈ [0,1] is `geometric evidence × sibling factor`. It is **not** a calibrated
probability and should not be read as one. Calibration would require a labelled production set.

## 7. Extra / unexpected parts are not reported
The system checks whether each *CAD-visible* component is present. A physical part that is present but not
in the CAD view is not flagged.

## 8. Specific unresolved case
TestImage3 #25 remains **UNCERTAIN**: the scribble closely follows the bolt-head silhouette, so geometry
is ambiguous while appearance contradicts the siblings. Forcing it to ABSENT would require raising the
outline-confirmation threshold specifically for this image (tuning on the test set), which was not done.

## 9. Dashboard browser test scope
The dashboard was verified headlessly (Streamlit `AppTest`) and in headless Chromium (Playwright). A full
manual click-through on an end-user Windows machine with a full `pip install -r requirements.txt` in a
brand-new virtual environment remains the recommended final pre-submission smoke test.
