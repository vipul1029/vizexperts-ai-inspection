# Problem Statement 2 – Architecture for Location and Dimension Verification

> **Scope.** This is a **design**, not an implementation. In `system_architecture.png` (editable source
> `system_architecture.mmd`, renderer `render_architecture.py`):
>
> * **GREEN / SOLID** blocks are implemented and tested in the Problem Statement 1 prototype (`src/`).
> * **ORANGE / DASHED** blocks are proposed for Problem Statement 2 and are **not implemented**.
>
> Physical dimensions **cannot** be measured accurately from a single uncalibrated 2-D photograph, which is
> what the supplied dataset contains. With no intrinsics, no scale reference and unknown depth, only ratios
> in pixels are available. Millimetre results need the calibration chain described in §3.

---

## 1. Pipeline overview

| # | Stage | Status | Main output |
|---|---|---|---|
| 1 | CAD & camera input | partly implemented | render, mask, JSON, photo; (ext.) CAD model with PMI, camera parameters |
| 2 | Image preprocessing | implemented | validated, normalised images, gradient maps |
| 3 | Camera calibration & lens correction | **extension** | K, distortion coefficients, undistorted/rectified image, scale |
| 4 | CAD-to-camera registration | implemented (2-D); pose = extension | CAD→image transform + validated alignment score |
| 5 | Component extraction | implemented; CAD geometry = extension | per-part regions, visibility, depth order; (ext.) nominal geometry in mm |
| 6 | Component presence inspection | implemented | PRESENT / ABSENT / UNCERTAIN + evidence |
| 7 | Component location verification | **extension** | Δx, Δy, Δθ with uncertainty |
| 8 | Component dimensional verification | **extension** | measured dimensions with uncertainty |
| 9 | Tolerance & uncertainty evaluation | **extension** | conformity zones with guard bands |
| 10 | Final decision engine | presence implemented; rest extension | per part: PRESENT, MISSING, MISPLACED, OVERSIZED, UNDERSIZED, UNCERTAIN |
| 11 | Reports & dashboard | implemented; SPC/MES = extension | images, CSV/JSON, dashboard |

---

## 2. Reference coordinate systems

| Frame | Symbol | Definition |
|---|---|---|
| Part / CAD frame | {P} | origin and axes from the CAD datums (A/B/C), unit mm |
| Camera frame | {C} | optical centre, Z along the optical axis, unit mm |
| Image frame | {I} | pixel coordinates (u, v) |
| Inspection plane | {Π} | for planar faces: a metric 2-D frame on the face (mm) |

All deviations are expressed in **{P}** (or {Π} for planar faces), because tolerances on the drawing are
defined there. The transform chain is

$$\mathbf{u} \;\sim\; \mathbf{K}\,[\mathbf{R}\;|\;\mathbf{t}]\;{}^{C}\!\mathbf{T}_{P}\;\mathbf{X}_P$$

where ${}^{C}\mathbf{T}_{P}$ (the part pose) comes from stage 4 and $\mathbf{K}$ from stage 3.

---

## 3. Camera intrinsic calibration and lens correction (stage 3)

**Pinhole model.** A point $\mathbf{X}_C = (X, Y, Z)^\top$ in the camera frame projects to

$$s\begin{bmatrix}u\\v\\1\end{bmatrix} = \mathbf{K}\begin{bmatrix}X\\Y\\Z\end{bmatrix},\qquad
\mathbf{K}=\begin{bmatrix}f_x & 0 & c_x\\ 0 & f_y & c_y\\ 0&0&1\end{bmatrix}$$

$f_x, f_y$ are the focal lengths in pixels, $(c_x, c_y)$ is the principal point and $s = Z$ is the depth.

**Lens distortion** (Brown–Conrady), with normalised coordinates $x = X/Z,\; y = Y/Z,\; r^2 = x^2 + y^2$:

$$x_d = x(1 + k_1 r^2 + k_2 r^4 + k_3 r^6) + 2p_1 xy + p_2(r^2 + 2x^2)$$
$$y_d = y(1 + k_1 r^2 + k_2 r^4 + k_3 r^6) + p_1(r^2 + 2y^2) + 2p_2 xy$$

$k_i$ are radial and $p_i$ tangential coefficients.

**Procedure.** Image a ChArUco/checkerboard target in 15–30 poses covering the field of view. Estimate
$\mathbf{K}, k_i, p_i$ by minimising the reprojection error (Zhang's method, `cv2.calibrateCamera`):

$$E_{rms} = \sqrt{\tfrac{1}{N}\textstyle\sum_i \lVert \mathbf{u}_i - \pi(\mathbf{K}, \mathbf{d}, \mathbf{R}_j, \mathbf{t}_j, \mathbf{X}_i)\rVert^2}$$

Accept the calibration only if $E_{rms} < 0.3$ px. Each image is then undistorted with `cv2.undistort` /
remap tables before measurement.

**Perspective correction** (planar inspection face). With ≥4 points of known metric position on the face
(datum holes, fiducials or CAD corners), estimate the plane homography $\mathbf{H}_\Pi$:

$$\mathbf{x}_\Pi \sim \mathbf{H}_\Pi^{-1}\,\mathbf{u}, \qquad \mathbf{H}_\Pi = \mathbf{K}\,[\mathbf{r}_1\;\mathbf{r}_2\;\mathbf{t}]$$

Warping by $\mathbf{H}_\Pi^{-1}$ gives a fronto-parallel image of the face in which one pixel corresponds
to a known number of millimetres.

---

## 4. 3-D pose estimation (stage 4, extension)

The prototype estimates a 2-D homography between render and photo, which is enough for presence checks.
For metric location of 3-D parts, the full 6-DoF pose is estimated from correspondences between CAD 3-D
points $\mathbf{X}_i$ (datum features) and image points $\mathbf{u}_i$:

$$(\mathbf{R}^*, \mathbf{t}^*) = \arg\min_{\mathbf{R},\mathbf{t}} \sum_i \rho\!\left(\lVert \mathbf{u}_i - \pi(\mathbf{K}(\mathbf{R}\mathbf{X}_i + \mathbf{t}))\rVert\right)$$

This is solved with `cv2.solvePnPRansac`, with $\rho$ a robust loss. It is then refined by
**render-and-compare**: re-render the CAD model at the current pose and minimise the oriented-edge distance
between rendered silhouette edges and photo edges (the same oriented edge support already used in PS1).
The pose covariance $\Sigma_{Rt}$ from the final Jacobian feeds the uncertainty budget.

---

## 5. CAD geometry extraction (stage 5, extension)

For each part, read from the CAD model (STEP + PMI, or a dimension table keyed by the JSON part name):

* reference position ${}^{P}\mathbf{p}_{nom}$ (feature origin, e.g. bolt axis point on the face) and orientation;
* nominal dimensions $d_{nom}$ to be checked (outer diameter, across-flats, edge lengths, hole diameter);
* tolerances: position tolerance $T_{pos}$ and size limits $[d_{nom}+t_-, d_{nom}+t_+]$.

Example configuration:

```json
{"large_washer_*": {"position_mm": 1.0, "outer_diameter_mm": {"nominal": 30.0, "lower": -0.4, "upper": 0.4}},
 "M10_nuts_*":     {"position_mm": 0.8, "across_flats_mm":   {"nominal": 16.0, "lower": -0.27, "upper": 0.0}}}
```

---

## 6. Pixel-to-millimetre conversion

* **Rectified plane** (stage 3): positions follow directly from $\mathbf{x}_\Pi = \mathbf{H}_\Pi^{-1}\mathbf{u}$,
  and lengths are measured in {Π}.
* **Known depth / pose** (stage 4): for a feature at depth $Z$ and roughly fronto-parallel,

  $$\Delta X \approx \frac{Z}{f_x}\,\Delta u, \qquad s_{mm/px} = \frac{Z}{f}$$

  A relative depth error propagates one-to-one into scale: $\delta s / s = \delta Z / Z$.
* **Out-of-plane features** need the pose (or stereo / structured light): a 2 mm height step at
  Z = 400 mm already changes the local scale by 0.5 %.
* **Resolution**: one pixel corresponds to $s_{mm/px}$. Sub-pixel edge fitting reaches about 0.1–0.2 px
  with good lighting, which bounds the achievable measurement uncertainty.

---

## 7. Location verification (stage 7)

1. Predict the part location from CAD + pose and open a search window of radius
   $T_{pos} + 3\,u_{reg}$, where $u_{reg}$ is the registration uncertainty.
2. Localise the part inside the window: template/edge matching for rigid parts, circle or hexagon fitting
   (Hough initialisation + least squares) for fasteners, keypoints for complex parts. The PS1 local pose
   search over rotation, scale and translation is the 2-D precursor of this step.
3. Transform the measured feature point into the part frame: ${}^{P}\mathbf{p}_{meas}$.

**Position deviation**

$$\Delta\mathbf{p} = {}^{P}\mathbf{p}_{meas} - {}^{P}\mathbf{p}_{nom} = (\Delta x, \Delta y),\qquad
\lvert\Delta\mathbf{p}\rvert = \sqrt{\Delta x^2 + \Delta y^2},\qquad \Delta\theta = \theta_{meas} - \theta_{nom}$$

For an ISO 1101 *position* tolerance with a cylindrical tolerance zone of diameter $T_{pos}$, the feature
conforms if $2\lvert\Delta\mathbf{p}\rvert \le T_{pos}$.

## 8. Dimensional verification (stage 8)

1. Sample intensity profiles along the CAD-predicted edge normals. Locate each edge with sub-pixel
   precision by fitting an error-function or Gaussian-derivative model to the profile.
2. Fit primitives (lines → lengths, circles → diameters, hexagons → across-flats) with robust least squares.
3. Convert to millimetres (§6).

**Dimensional deviation**

$$\Delta d = d_{meas} - d_{nom}, \qquad \text{relative: } \Delta d / d_{nom}$$

---

## 9. Manufacturing tolerance and measurement uncertainty (stage 9)

**Tolerance limits.** $LSL = d_{nom} + t_-$, $USL = d_{nom} + t_+$, so the tolerance width is $T = USL - LSL$.

**Measurement uncertainty** (GUM, JCGM 100). For a measurand $y = f(x_1, \dots, x_n)$ the combined standard
uncertainty is

$$u_c(y) = \sqrt{\sum_i \left(\frac{\partial f}{\partial x_i}\right)^2 u^2(x_i) \;+\; 2\sum_{i<j}\frac{\partial f}{\partial x_i}\frac{\partial f}{\partial x_j}\,u(x_i, x_j)}$$

Example: for a length $d = s \cdot L_{px}$ (scale × pixel length),

$$u_c^2(d) = (L_{px}\,u_s)^2 + (s\,u_{L})^2$$

$u_s$ comes from calibration / scale verification. $u_L$ combines edge localisation (≈0.1–0.3 px per edge,
$\sqrt{2}$ for two edges), residual lens distortion and registration residual. For position, add the pose
uncertainty propagated through the projection Jacobian $\mathbf{J}$: $\Sigma_p = \mathbf{J}\,\Sigma_{Rt}\,\mathbf{J}^\top$.

**Expanded uncertainty:** $U = k\,u_c$ with coverage factor $k = 2$ (≈95 %).
**Capability requirement:** the test-uncertainty ratio $T / (2U) \ge 4$. If it is not met, the station cannot
make a reliable conformity decision for that feature, and the feature is reported as such.

**Decision with guard bands** (ISO 14253-1):

| Condition | Result |
|---|---|
| $LSL + U \le d_{meas} \le USL - U$ | conforming (dimension OK) |
| $d_{meas} - U > USL$ | **OVERSIZED** |
| $d_{meas} + U < LSL$ | **UNDERSIZED** |
| $2(\lvert\Delta\mathbf{p}\rvert + U_p) \le T_{pos}$ | location OK |
| $2(\lvert\Delta\mathbf{p}\rvert - U_p) > T_{pos}$ | **MISPLACED** |
| measurement interval overlaps a limit | **UNCERTAIN** (ambiguity zone → re-measure or manual check) |

## 10. Final decision engine (stage 10)

Per part, in priority order:

1. Registration or quality gate failed → **UNCERTAIN** *(implemented)*.
2. Part not visible in this view (hidden, unused stencil, out of frame, limited observability) → *not
   inspectable / UNCERTAIN*, never MISSING *(implemented)*.
3. Presence ABSENT → **MISSING** *(implemented)*.
4. Presence PRESENT → location check → MISPLACED / OK / UNCERTAIN *(extension)*.
5. Location OK → dimension check → OVERSIZED / UNDERSIZED / OK / UNCERTAIN *(extension)*.

Each result carries its evidence (scores, deviations, $U$) for traceability.

## 11. Reports and dashboard (stage 11)

*Implemented:* annotated images, evidence gallery, component/visibility/registration CSV and JSON reports,
Streamlit dashboard.
*Extension:* deviation vectors and dimension call-outs on images, SPC charts per feature (X̄–R, Cpk),
export to MES/QMS, image archive per serial number.

---

## 12. Data flow summary (inputs → outputs)

| Module | Input | Output |
|---|---|---|
| Calibration | target images | K, d, $E_{rms}$ |
| Preprocessing | raw image, K, d | undistorted, normalised image, quality flags |
| Registration / pose | image, CAD render/model | ${}^{C}\mathbf{T}_{P}$ or H, alignment score, $\Sigma_{Rt}$ |
| Component extraction | mask, JSON, CAD model, pose | regions, visibility, nominal geometry |
| Presence | regions + image | PRESENT / ABSENT / UNCERTAIN, evidence |
| Location | region, pose, scale | Δp, Δθ, $u_p$ |
| Dimensions | edges, scale | $d_{meas}$, $u_d$ |
| Tolerance & uncertainty | deviations, U, tolerance table | conformity per feature |
| Decision | all of the above | final status per part |
| Reporting | final statuses + evidence | images, CSV/JSON, dashboard |

## 13. Technical limitations

* **Single uncalibrated photograph** (the supplied data): no metric scale, no depth, so no millimetre
  measurement is possible.
* **Monocular depth ambiguity:** out-of-plane displacement is unobservable without a pose model, stereo or
  structured light.
* **Calibration quality bounds accuracy:** focus, distortion model, thermal drift.
* **Render-vs-photo appearance gap:** geometric cues are preferred (as in PS1).
* **Occlusion:** 18 of the 32 JSON parts are hidden in the supplied CAD view; they need other camera views.
* **Specular metal:** reflections bias edge positions; diffuse dome or polarised lighting is recommended.
* **Thresholds** need calibration on a labelled production set, and a Gauge R&R study is needed before release.

## 14. Path to industrial production

1. Fixed inspection cell: rigid mount, fixed-focus or telecentric lens, diffuse lighting, part fixture with datums.
2. Calibration regime: intrinsics at installation; scale check with a gauge artefact each shift; automatic lock-out on drift.
3. Multi-view or 3-D sensing for hidden parts and heights; per-view decisions fused.
4. Measurement system analysis (Gauge R&R, bias, linearity) per feature before release.
5. A learned detector trained on domain-randomised CAD renders, used as an independent second opinion to the geometric checks.
6. Versioned configuration, audit trail per unit, operator review queue for UNCERTAIN results, and reviewed cases fed back into threshold calibration.
