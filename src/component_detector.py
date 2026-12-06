"""Per-component evidence extraction in the real photograph.

For every valid CAD component, mapped into the photo by the validated
registration, the following appearance-robust cues are measured:

1. boundary_support  (primary, geometric)
   Oriented edge support along the part's *own* outline. Outline points are
   kept only if (a) they are visible edges in the CAD render and (b) the part
   owns that boundary: it borders the background, or a part that lies behind
   it. Boundaries shared with a part in front (a washer's inner edge belongs to
   the bolt) or with a part of undetermined depth order are excluded.
   For compact parts (fasteners) a small local pose search is run over
   rotation (a nut's angle about its axis is arbitrary), scale (+-10 %
   perspective/size tolerance) and translation (+-4 px residual registration).

2. concentric test   (primary, geometric; compact solid parts only)
   Compares edge support of the outline shrunk to 60-80 % with that at
   100-120 % of nominal size, in the photo and in the CAD render. An empty hole
   or recess left by a missing fastener produces edges at a *smaller* radius
   than the fastener silhouette; a real head produces its silhouette at the
   nominal radius. The excess of the photo's ratio over the CAD ratio becomes
   ``shape_factor`` (1 = consistent, 0 = hole-like).

3. local_contrast, structure_ncc  (secondary)
   Edge energy of the part vs its surrounding ring (relative to the render),
   and gradient-pattern NCC.

4. appearance descriptor (for sibling consistency, decided in presence_checker).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Set, Tuple

import cv2
import numpy as np

from .geometry import bbox_of, oriented_support, sample_mask_boundary, transform_normals, warp_mask


@dataclass
class FrameData:
    """Pre-computed per-image data at working resolution."""
    gray: np.ndarray
    gx: np.ndarray
    gy: np.ndarray
    mag: np.ndarray
    tau: float


@dataclass
class ComponentEvidence:
    boundary_support: Optional[float] = None
    outline_points_total: int = 0
    outline_points_used: int = 0        # CAD-visible and owned
    best_rotation_deg: float = 0.0
    best_scale: float = 1.0
    best_shift_px: Tuple[int, int] = (0, 0)
    concentric_inner: Optional[float] = None
    concentric_outer: Optional[float] = None
    concentric_ratio: Optional[float] = None
    cad_concentric_ratio: Optional[float] = None
    shape_factor: float = 1.0
    structure_ncc: Optional[float] = None
    local_contrast: Optional[float] = None
    real_contrast_ratio: Optional[float] = None
    cad_contrast_ratio: Optional[float] = None
    fraction_inside_image: float = 0.0
    observability: str = "GOOD"          # GOOD | LIMITED | OUT_OF_FRAME
    real_mask: Optional[np.ndarray] = field(default=None, repr=False)
    real_bbox_work: Optional[Tuple[int, int, int, int]] = None
    outline_real_pts: Optional[np.ndarray] = field(default=None, repr=False)
    outline_supported: Optional[np.ndarray] = field(default=None, repr=False)
    notes: list = field(default_factory=list)

    def as_dict(self) -> Dict:
        r = lambda v: None if v is None else round(float(v), 4)
        return {
            "boundary_support": r(self.boundary_support),
            "outline_points_total": self.outline_points_total,
            "outline_points_used": self.outline_points_used,
            "best_rotation_deg": round(self.best_rotation_deg, 1),
            "best_scale": round(self.best_scale, 3),
            "best_shift_px_work": list(self.best_shift_px),
            "concentric_inner": r(self.concentric_inner),
            "concentric_outer": r(self.concentric_outer),
            "concentric_ratio": r(self.concentric_ratio),
            "cad_concentric_ratio": r(self.cad_concentric_ratio),
            "shape_factor": r(self.shape_factor),
            "structure_ncc": r(self.structure_ncc),
            "local_contrast": r(self.local_contrast),
            "real_contrast_ratio": r(self.real_contrast_ratio),
            "cad_contrast_ratio": r(self.cad_contrast_ratio),
            "fraction_inside_image": r(self.fraction_inside_image),
            "observability": self.observability,
        }


def build_frame(gray: np.ndarray, cfg: dict, roi: Optional[np.ndarray] = None) -> FrameData:
    from .preprocessing import gradients
    gx, gy, mag = gradients(gray, 1.0)
    p = cfg["presence"]
    vals = mag[roi] if roi is not None and roi.any() else mag
    tau = max(p["gradient_threshold_min"], float(np.quantile(vals, p["gradient_threshold_quantile"])))
    return FrameData(gray, gx, gy, mag, tau)


def _ring(mask: np.ndarray, inner: int, outer: int) -> np.ndarray:
    m = mask.astype(np.uint8)
    a = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * outer + 1, 2 * outer + 1)))
    b = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * inner + 1, 2 * inner + 1)))
    return (a > 0) & (b == 0)


def _contrast_ratio(mag: np.ndarray, mask: np.ndarray, size: float) -> Optional[float]:
    """Mean gradient magnitude on/inside the part vs. in a surrounding ring."""
    k = int(max(2, round(0.03 * size)))
    inner = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    ring = _ring(mask, k + 2, 3 * k + 6)
    if inner.sum() < 10 or ring.sum() < 10:
        return None
    return float(mag[inner].mean() + 1e-3) / float(mag[ring].mean() + 1e-3)


def _local_pose(cxy, angle_deg, scale) -> np.ndarray:
    """3x3 similarity about point cxy (CAD working coordinates)."""
    t = np.radians(angle_deg)
    c, s = np.cos(t) * scale, np.sin(t) * scale
    cx, cy = cxy
    return np.array([[c, -s, cx - c * cx + s * cy], [s, c, cy - s * cx - c * cy], [0, 0, 1]], float)


def _support(P, N, H, frame: FrameData, search: int, cos_min: float) -> np.ndarray:
    rp, rn = transform_normals(P, N, H)
    return oriented_support(rp, rn, frame.gx, frame.gy, search, frame.tau, cos_min)


def owned_outline_points(cad_mask_w: np.ndarray, comp_id: int, label_w: Optional[np.ndarray],
                         behind_ids: Set[int], step: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Outline points of the part and a boolean 'owned' flag per point.

    A point is owned if the label just outside it is background (0) or a part
    that lies *behind* this one (``behind_ids``)."""
    pts, nrm = sample_mask_boundary(cad_mask_w, step=step)
    if len(pts) == 0 or label_w is None:
        return pts, nrm, np.ones(len(pts), bool)
    h, w = label_w.shape
    owned = np.ones(len(pts), bool)
    for sgn in (1, -1):
        q = np.round(pts + sgn * 3 * nrm).astype(int)
        q[:, 0] = np.clip(q[:, 0], 0, w - 1)
        q[:, 1] = np.clip(q[:, 1], 0, h - 1)
        nb = label_w[q[:, 1], q[:, 0]]
        other = (nb != comp_id) & (nb != 0)
        owned &= ~(other & ~np.isin(nb, list(behind_ids)))
    return pts, nrm, owned


def measure_component(cad_mask_w: np.ndarray, H_w: np.ndarray, cad: FrameData, real: FrameData,
                      cad_grad_in_real: np.ndarray, cfg: dict,
                      cad_fg_w: Optional[np.ndarray] = None,
                      label_w: Optional[np.ndarray] = None, comp_id: int = -1,
                      behind_ids: Optional[Set[int]] = None,
                      encloses_others: bool = False) -> ComponentEvidence:
    """Compute presence evidence for one component.

    Args:
        cad_mask_w: boolean component mask at CAD working resolution.
        H_w: homography CAD-work px -> real-work px (validated registration).
        cad / real: gradient data for both images (working res).
        cad_grad_in_real: CAD gradient magnitude warped into the real frame.
        cad_fg_w: union of all valid CAD components (working res).
        label_w: CAD label map of valid components at working res (0 elsewhere).
        comp_id: this component's stencil value in ``label_w``.
        behind_ids: stencil values of parts lying behind this one (they enclose it).
        encloses_others: True if other valid parts lie inside this part's outline
            (e.g. a washer around a bolt): the concentric test is then not applicable.
    """
    p = cfg["presence"]
    ev = ComponentEvidence()
    hr, wr = real.gray.shape
    warped = warp_mask(cad_mask_w, H_w, (hr, wr))
    area_cad_in_real = float(np.abs(np.linalg.det(H_w[:2, :2]))) * float(cad_mask_w.sum())
    ev.fraction_inside_image = float(min(1.0, warped.sum() / max(area_cad_in_real, 1.0)))
    if warped.sum() < p["min_inspectable_area_px"] or ev.fraction_inside_image < 0.5:
        ev.observability = "OUT_OF_FRAME"
        ev.notes.append(f"Only {ev.fraction_inside_image:.0%} of the expected region lies inside the photo")
        return ev

    # ---- outline points: CAD-visible and owned by this part ----
    pts, nrm, owned = owned_outline_points(cad_mask_w, comp_id, label_w, behind_ids or set(),
                                           int(p["boundary_sample_step_px"]))
    ev.outline_points_total = int(len(pts))
    if len(pts):
        cad_vis = oriented_support(pts, nrm, cad.gx, cad.gy, 2, cad.tau, p["normal_alignment_cos"])
        use = cad_vis & owned
    else:
        use = np.zeros(0, bool)
    ev.outline_points_used = int(use.sum())
    P, N = pts[use], nrm[use]
    if (ev.outline_points_used < p["min_observable_outline_points"]
            or ev.outline_points_used < p["min_observable_outline_fraction"] * max(1, ev.outline_points_total)):
        ev.observability = "LIMITED"
        ev.notes.append(f"Only {ev.outline_points_used}/{ev.outline_points_total} outline points are visible "
                        f"and owned by this part in the CAD view (mostly occluded): another camera angle is "
                        f"needed for a reliable decision")

    # ---- local pose search (compact parts) ----
    cad_diag = float(np.hypot(*cad_mask_w.shape))
    cbb = bbox_of(cad_mask_w)
    compact = cbb is not None and np.hypot(cbb[2], cbb[3]) <= p["pose_search_max_size_frac"] * cad_diag
    ys_, xs_ = np.nonzero(cad_mask_w)
    cxy = (float(xs_.mean()), float(ys_.mean()))
    search = int(p["boundary_search_px"])
    cos_min = p["normal_alignment_cos"]
    if compact:
        r = p["rotation_search_deg"]
        angles = np.arange(-r, r + 1e-6, p["rotation_search_step_deg"])
        scales = np.array(p["nominal_scale_band"])
        sh = int(p["shift_search_px"])
        shifts = [(dx, dy) for dx in (-sh, 0, sh) for dy in (-sh, 0, sh)] if sh > 0 else [(0, 0)]
    else:
        # large parts: translation only (residual registration error)
        sh = int(p["shift_search_px"])
        angles, scales = np.array([0.0]), np.array([1.0])
        shifts = [(dx, dy) for dx in (-sh, 0, sh) for dy in (-sh, 0, sh)] if sh > 0 else [(0, 0)]

    best = (-1.0, 0.0, 1.0, (0, 0), None)
    if len(P) >= 3:
        for a in angles:
            for s in scales:
                M = _local_pose(cxy, a, s)
                for dx, dy in shifts:
                    T = np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float)
                    sup = _support(P, N, T @ H_w @ M, real, search, cos_min)
                    # small preference for the nominal pose breaks ties deterministically
                    val = sup.mean() - 1e-3 * (abs(a) / 5 + abs(s - 1) / 0.05 + (abs(dx) + abs(dy)) / 4)
                    if val > best[0]:
                        best = (val, a, s, (dx, dy), sup)
        _, a, s, (dx, dy), sup = best
        ev.boundary_support = float(sup.mean())
        ev.best_rotation_deg, ev.best_scale, ev.best_shift_px = float(a), float(s), (int(dx), int(dy))
        T = np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float)
        H_pose = T @ H_w @ _local_pose(cxy, a, s)
        ev.outline_real_pts, _ = transform_normals(P, N, H_pose)
        ev.outline_supported = sup
    else:
        H_pose = H_w
        ev.notes.append("No usable outline points: boundary test not possible")

    ev.real_mask = warp_mask(cad_mask_w, H_pose, (hr, wr))
    ev.real_bbox_work = bbox_of(ev.real_mask)

    # ---- concentric (hole / recess) test for compact solid parts ----
    if compact and not encloses_others and len(P) >= 12:
        def band(frame, H, scs):
            out = 0.0
            for s_ in scs:
                for a_ in angles:
                    out = max(out, float(_support(P, N, H @ _local_pose(cxy, a_, s_), frame,
                                                  search, cos_min).mean()))
            return out
        T = np.array([[1, 0, ev.best_shift_px[0]], [0, 1, ev.best_shift_px[1]], [0, 0, 1]], float)
        inner_s, outer_s = p["concentric_inner_scales"], p["concentric_outer_scales"]
        ev.concentric_inner = band(real, T @ H_w, inner_s)
        ev.concentric_outer = band(real, T @ H_w, outer_s)
        ev.concentric_ratio = ev.concentric_inner / max(ev.concentric_outer, 0.05)
        ci, co = band(cad, np.eye(3), inner_s), band(cad, np.eye(3), outer_s)
        ev.cad_concentric_ratio = ci / max(co, 0.05)
        excess = ev.concentric_ratio - max(1.0, ev.cad_concentric_ratio)
        lo, hi = p["concentric_excess_start"], p["concentric_excess_full"]
        ev.shape_factor = float(np.clip(1.0 - (excess - lo) / (hi - lo), 0.0, 1.0))
        if ev.shape_factor < 1.0:
            ev.notes.append(f"Edges fit a smaller concentric outline better than the part silhouette "
                            f"(ratio {ev.concentric_ratio:.2f} vs CAD {ev.cad_concentric_ratio:.2f}): "
                            f"signature of an empty hole/recess")

    # ---- structure NCC (secondary cue; its offset is NOT used for geometry) ----
    bb = bbox_of(warped)
    sz = int(p["template_search_px"])
    x, y, w, h = bb
    tx0, ty0, tx1, ty1 = max(0, x - 3), max(0, y - 3), min(wr, x + w + 3), min(hr, y + h + 3)
    sx0, sy0, sx1, sy1 = tx0 - sz, ty0 - sz, tx1 + sz, ty1 + sz
    if sx0 >= 0 and sy0 >= 0 and sx1 <= wr and sy1 <= hr:
        tmpl = np.sqrt(cad_grad_in_real[ty0:ty1, tx0:tx1]).astype(np.float32)
        tmask = cv2.dilate(warped[ty0:ty1, tx0:tx1].astype(np.uint8), np.ones((5, 5), np.uint8))
        img = np.sqrt(real.mag[sy0:sy1, sx0:sx1]).astype(np.float32)
        if tmpl[tmask > 0].std() > 1e-3:
            res = cv2.matchTemplate(img, tmpl, cv2.TM_CCOEFF_NORMED, mask=tmask.astype(np.float32))
            res = np.nan_to_num(res, nan=-1.0, posinf=-1.0, neginf=-1.0)
            ev.structure_ncc = float(np.clip(res.max(), -1, 1))

    # ---- local contrast (only when surroundings are part of the assembly) ----
    size = float(np.sqrt(w * h))
    rr = _contrast_ratio(real.mag, ev.real_mask, size)
    cad_size = float(np.sqrt(cad_mask_w.sum()))
    cr = _contrast_ratio(cad.mag, cad_mask_w, cad_size)
    ev.real_contrast_ratio, ev.cad_contrast_ratio = rr, cr
    ring_on_object = 1.0
    if cad_fg_w is not None:
        k = int(max(2, round(0.03 * cad_size)))
        ring = _ring(cad_mask_w, k + 2, 3 * k + 6)
        ring_on_object = float(cad_fg_w[ring].mean()) if ring.any() else 0.0
    if rr is not None and cr is not None:
        if ring_on_object < p["contrast_min_ring_on_object"]:
            ev.notes.append("Part borders the scene background; contrast cue not comparable (skipped)")
        elif cr > 1.15:
            ev.local_contrast = float(np.clip((rr - 1.0) / (cr - 1.0), 0.0, 1.0))
        else:
            ev.notes.append("CAD part does not stand out from its surroundings; contrast cue skipped")
    return ev


# --------------------------------------------------------------------------- #
# Appearance descriptor for sibling (peer) consistency
# --------------------------------------------------------------------------- #
def appearance_descriptor(bgr: np.ndarray, mask: np.ndarray) -> Optional[np.ndarray]:
    """Normalised [luminance histogram (16 bins) | local-texture histogram (8 bins)]
    over the (slightly eroded) component region."""
    inner = cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    if inner.sum() < 30:
        return None
    L = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)[..., 0]
    g = cv2.GaussianBlur(L.astype(np.float32), (0, 0), 1.5)
    lap = np.abs(cv2.Laplacian(g, cv2.CV_32F))
    h1 = np.histogram(L[inner], 16, (0, 256))[0].astype(np.float64)
    h2 = np.histogram(np.clip(lap[inner], 0, 7.99), 8, (0, 8))[0].astype(np.float64)
    return np.concatenate([h1 / h1.sum(), h2 / h2.sum()])


def descriptor_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Mean Bhattacharyya coefficient of the two sub-histograms (1 = identical)."""
    return float(np.sum(np.sqrt(a * b)) / 2.0)
