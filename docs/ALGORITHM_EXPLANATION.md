# Algorithm Explanation

How the VizExperts AI Inspection System decides whether each CAD component is present in a photograph.
All parameters named below live in `config/inspection_config.json`; none are hard-coded per image.

---

## 1. Why appearance alone is not enough

A CAD render and a real photograph differ strongly in colour, lighting, texture and background. The
system therefore relies primarily on **geometry** (edges/outlines at the expected location) and uses
appearance only as supporting evidence. Raw colour is never matched directly.

---

## 2. Mask decoding and component extraction

- `load_mask` detects the label channel **from the data**: single-channel is used directly; if exactly
  one colour channel varies, that channel holds the labels (the supplied mask stores labels in the R
  channel); identical channels → grayscale; otherwise 8-bit channels are packed `R + 256·G + 65536·B`
  (16-bit multi-channel is rejected, because radix-256 packing would alias).
- `extract_components` runs connected-components per JSON stencil value. A component is **valid**
  (inspectable) only if it has a connected region ≥ `mask.min_component_area_px` (150 px) and
  ≥ `min_component_area_frac` of the image. Values that appear only as anti-aliasing slivers are marked
  `NOT_VISIBLE_IN_CAD_VIEW` (hidden in this view); values with no pixels are `NOT_IN_MASK`.

## 3. Preprocessing

`normalized_gray` = LAB luminance + CLAHE (clip 2.0, 8×8 tiles) + light Gaussian denoise.
`gradients` = Scharr gx, gy and magnitude on a lightly smoothed float image. All geometric evidence is
computed on these gradient fields, not on colour.

## 4. CAD → real registration (`image_registration.py`)

Several candidate transforms are estimated and **scored by the same quantitative metric**:

> **Alignment score** = fraction of CAD component-outline points that have an orientation-consistent
> photo edge within `edge_tolerance_px` (4 px, registration frame). "Orientation-consistent" means the
> photo gradient direction aligns with the outline normal (cosine ≥ `normal_alignment_cos`).

Candidates: `identity` (resolution scaling), `sift_homography`, `orb_homography`, `ecc_affine`,
`ecc_homography` (ECC runs on gradient-magnitude images because geometry transfers across modalities far
better than intensity), then `edge_refine` — a direct pattern search over (dx, dy, scale, rotation) that
maximises the alignment score starting from the best candidate.

Each candidate passes a **sanity check** (`_sanity`): finite, bounded corner shift, plausible scale
(0.5–2.0), convex (no fold-over). The highest-scoring sane candidate is selected.

**Reliability (discriminability) check.** A correct alignment must be a sharp peak. The selected
transform is displaced by 3× tolerance (12 px) in **8 directions** (4 axis-aligned + 4 diagonal); the
baseline is the **worst-case (maximum) score** over those directions. Registration is `reliable` only if

```
best_score >= registration.min_alignment_score (0.45)  AND  best_score > worst_case_baseline + 0.1
```

Using the worst case (not a single diagonal probe) prevents an assembly with long straight edges — which
can "slide" along one axis with little score loss — from passing a sloppy alignment. If registration is
**not** reliable, every component decision is downgraded to UNCERTAIN (never ABSENT).

*Observed on the supplied data:* SIFT/ORB find very few cross-modal matches and are rejected; the
edge-refine transform scores 0.87–0.95 against worst-case baselines of 0.64–0.79 (margins 0.165–0.247).

## 5. Per-component evidence (`component_detector.py`)

For each valid component, mapped into the photo by the validated homography:

1. **Owned-outline edge support (primary).** Oriented edge support along the part's *own* outline.
   A boundary point is used only if (a) it is a visible edge in the CAD render and (b) the part owns it —
   it borders the background or a part lying *behind* it. Boundaries shared with a part in front (a
   washer's inner edge belongs to the bolt) or with a part of undetermined depth order are excluded.
   Depth order is inferred from mask topology (B is in front of A if B is enclosed by A's convex hull).
   Compact parts get a small **local pose search** — rotation ±30° (a nut's angle about its axis is
   arbitrary), scale ±10 %, translation ±4 px — and the best-fitting pose supplies the real bbox/mask.

2. **Concentric hole test (primary, compact solid parts).** Compares edge support of the outline shrunk
   to 60–80 % against 100–120 % of nominal size, in both the photo and the render. An empty hole / recess
   left by a missing fastener produces edges at a *smaller* radius than the fastener silhouette. The
   excess of the photo's inner/outer ratio over the CAD ratio becomes `shape_factor` (1 = consistent,
   0 = hole-like). This is what lets the system tell an **empty hole from an installed bolt** even though
   both produce some edges at the expected location.

3. **Local contrast & structure NCC (secondary).** Edge energy of the part vs a surrounding ring
   (relative to the render), and gradient-pattern normalised cross-correlation. The NCC offset is a cue
   only; it is never used to move the geometry.

4. **Appearance descriptor (for sibling consistency).** A normalised [luminance histogram | local-texture
   histogram] over the component region; sibling similarity is the Bhattacharyya coefficient.

## 6. Decision (`presence_checker.py`)

Scores (all heuristic, in [0,1], **not** calibrated probabilities):

```
geometric_base  = weighted mean of available cues (boundary_support 0.70, local_contrast 0.15,
                  structure_ncc 0.15)
geometric_score = geometric_base × shape_factor          (shape_factor from the concentric test)
confidence      = geometric_score × peer_factor          (peer_factor from sibling appearance)
```

Rules:

- **PRESENT** requires geometric confirmation: `geometric_score ≥ present_threshold` (0.50),
  `boundary_support ≥ min_boundary_support_for_present` (0.70) and `shape_factor ≥ 0.90` (no hole
  signature). If sibling appearance strongly contradicts (peer_factor < 0.70) the part becomes
  **UNCERTAIN** — *appearance never overrules confirmed geometry.*
- **ABSENT** if geometry alone says so (`geometric_score ≤ absent_threshold`, 0.30), or if geometry is
  unconfirmed **and** sibling inconsistency brings the confidence to ≤ absent_threshold (sibling evidence
  is supporting only; missing parts cannot vouch for each other because peers must themselves be
  strongly confirmed).
- **UNCERTAIN** otherwise, with an explicit reason.
- A part with **LIMITED** observability or **out of frame** is never ABSENT → UNCERTAIN (needs another
  view).
- **Unreliable registration** → every decision becomes UNCERTAIN.

## 7. Worked cases (supplied data)

- *TestCase2 #30/#31 (M8 bolts, empty holes):* outline support 0.71/0.61 (edges exist!) but the
  concentric ratio 1.59/1.62 vs CAD 0.33/0.58 ⇒ `shape_factor = 0` ⇒ **ABSENT by geometry**.
- *TestImage #10 large washer (painted over):* owned-outline support 0.10 ⇒ **ABSENT by geometry**.
- *TestImage3 #25 hex nut (scribbled):* outline traced (support 0.77) but appearance unlike confirmed
  siblings (similarity 0.82) ⇒ geometry/appearance conflict ⇒ **UNCERTAIN** (photo flagged REVIEW; the
  possible defect is not passed).
- *Main-assembly #30/#31 (hex nuts with no mask pixels):* `NOT_IN_MASK` ⇒ **NOT_INSPECTED** — the same
  IDs are different parts in a different assembly and are never called missing.

## 8. What is deliberately NOT done

- No threshold is tuned to make a specific supplied image pass.
- No component is forced into PRESENT/ABSENT; UNCERTAIN is a first-class outcome.
- No confidence value is presented as a calibrated probability.
- No millimetre measurement (that is PS2, design only).
