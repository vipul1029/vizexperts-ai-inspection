"""CAD -> real image registration.

Several candidate transforms are estimated and each is scored with the same
*quantitative* alignment metric (oriented edge support of the CAD component
outlines in the real photo). The best candidate that passes geometric sanity
checks is selected. If no candidate passes the minimum score, the result is
flagged as unreliable and the presence stage downgrades decisions to UNCERTAIN.

Candidates
----------
identity        : pure resolution scaling (CAD frame == camera frame)
sift_homography : SIFT on CLAHE luminance + Lowe ratio test + RANSAC
orb_homography  : ORB + Hamming matching + RANSAC
ecc_affine      : ECC maximisation on gradient-magnitude images (affine)
ecc_homography  : ECC maximisation on gradient-magnitude images (homography)

ECC on gradient magnitude is used because CAD renders and photos share
geometry (edges) far more than intensity.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .geometry import oriented_support, sample_mask_boundary, transform_normals, transform_points
from .preprocessing import gradients, normalized_gray, resize_keep_aspect, scale_factor, scale_matrix


@dataclass
class CandidateResult:
    method: str
    H: Optional[np.ndarray]
    score: float = 0.0
    sane: bool = False
    detail: str = ""
    inliers: int = 0


@dataclass
class RegistrationResult:
    H: np.ndarray                     # CAD full-res px -> real full-res px
    method: str
    score: float
    reliable: bool
    candidates: List[CandidateResult] = field(default_factory=list)
    message: str = ""
    shifted_baseline_score: float = 0.0   # score of best H displaced by 3x tolerance
    shift_profile: Dict[str, float] = field(default_factory=dict)   # score vs displacement (reg px)
    decomposition: Dict[str, float] = field(default_factory=dict)   # scale/rotation/shear/perspective

    def to_dict(self) -> Dict:
        return {
            "method": self.method,
            "alignment_score": round(self.score, 4),
            "shifted_baseline_score": round(self.shifted_baseline_score, 4),
            "reliable": self.reliable,
            "message": self.message,
            "score_vs_displacement_reg_px": self.shift_profile,
            "transform_decomposition": self.decomposition,
            "homography_cad_to_real": np.round(self.H, 6).tolist(),
            "candidates": [
                {"method": c.method, "score": round(c.score, 4), "sane": c.sane,
                 "inliers": c.inliers, "detail": c.detail}
                for c in self.candidates
            ],
        }


# --------------------------------------------------------------------------- #
def _sanity(H: Optional[np.ndarray], H_ref: np.ndarray, cad_shape, max_shift_frac: float) -> Tuple[bool, str]:
    """Reject degenerate / implausible homographies (relative to the scale guess)."""
    if H is None or not np.all(np.isfinite(H)):
        return False, "no transform"
    h, w = cad_shape
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float64)
    a = transform_points(corners, H)
    b = transform_points(corners, H_ref)
    diag = float(np.hypot(*(b[2] - b[0])))
    shift = float(np.max(np.linalg.norm(a - b, axis=1)))
    if shift > max_shift_frac * diag:
        return False, f"corner shift {shift:.0f}px too large"
    area = cv2.contourArea(a.astype(np.float32))
    ref_area = cv2.contourArea(b.astype(np.float32))
    if ref_area <= 0 or not (0.5 < area / ref_area < 2.0):
        return False, "implausible scale change"
    if not cv2.isContourConvex(a.astype(np.float32).reshape(-1, 1, 2)):
        return False, "non-convex warp (fold-over)"
    return True, f"max corner shift {shift:.1f}px"


class _Scorer:
    """Oriented-edge alignment score in the registration frame."""

    def __init__(self, fg_mask_reg: np.ndarray, real_gray_reg: np.ndarray, cfg: dict):
        rc = cfg["registration"]
        self.pts, self.nrm = sample_mask_boundary(fg_mask_reg, step=2)
        self.gx, self.gy, mag = gradients(real_gray_reg, 1.0)
        self.tau = max(cfg["presence"]["gradient_threshold_min"],
                       float(np.quantile(mag, cfg["presence"]["gradient_threshold_quantile"])))
        self.tol = int(rc["edge_tolerance_px"])
        self.cos = cfg["presence"]["normal_alignment_cos"]

    def score(self, H_reg: np.ndarray) -> float:
        if len(self.pts) == 0:
            return 0.0
        p, n = transform_normals(self.pts, self.nrm, H_reg)
        return float(oriented_support(p, n, self.gx, self.gy, self.tol, self.tau, self.cos).mean())


def _feature_homography(cad_g, real_g, cad_mask, detector: str, cfg: dict) -> CandidateResult:
    rc = cfg["registration"]
    try:
        if detector == "sift":
            if not hasattr(cv2, "SIFT_create"):
                return CandidateResult("sift_homography", None, detail="SIFT unavailable")
            det = cv2.SIFT_create(nfeatures=8000)
            norm = cv2.NORM_L2
        else:
            det = cv2.ORB_create(nfeatures=8000, fastThreshold=10)
            norm = cv2.NORM_HAMMING
        k1, d1 = det.detectAndCompute(cad_g, cad_mask)
        k2, d2 = det.detectAndCompute(real_g, None)
        name = f"{detector}_homography"
        if d1 is None or d2 is None or len(k1) < 8 or len(k2) < 8:
            return CandidateResult(name, None, detail="too few keypoints")
        matcher = cv2.BFMatcher(norm)
        knn = matcher.knnMatch(d1, d2, k=2)
        good = [m for pair in knn if len(pair) == 2
                for m, n in [pair] if m.distance < rc["ratio_test"] * n.distance]
        if len(good) < 8:
            return CandidateResult(name, None, detail=f"only {len(good)} ratio-test matches")
        src = np.float32([k1[m.queryIdx].pt for m in good])
        dst = np.float32([k2[m.trainIdx].pt for m in good])
        H, inl = cv2.findHomography(src, dst, cv2.RANSAC, rc["ransac_reproj_threshold"],
                                    maxIters=5000, confidence=0.999)
        n_in = int(inl.sum()) if inl is not None else 0
        if H is None or n_in < rc["min_inliers"]:
            return CandidateResult(name, None, inliers=n_in,
                                   detail=f"{len(good)} matches, {n_in} inliers (< {rc['min_inliers']})")
        return CandidateResult(name, H, inliers=n_in, detail=f"{len(good)} matches, {n_in} RANSAC inliers")
    except cv2.error as exc:
        return CandidateResult(f"{detector}_homography", None, detail=f"OpenCV error: {exc}")


def _ecc(cad_grad, real_grad, cad_mask, H_init, motion: str, cfg: dict) -> CandidateResult:
    rc = cfg["registration"]
    name = f"ecc_{motion}"
    mtype = cv2.MOTION_HOMOGRAPHY if motion == "homography" else cv2.MOTION_AFFINE
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, rc["ecc_iterations"], rc["ecc_epsilon"])
    W = H_init.astype(np.float32).copy()
    if mtype == cv2.MOTION_AFFINE:
        W = (W / W[2, 2])[:2].copy()
    try:
        # coarse-to-fine: half resolution first, then full registration resolution
        for s in (0.5, 1.0):
            S = scale_matrix(s, s).astype(np.float32)
            t = resize_keep_aspect(cad_grad, s)
            i = resize_keep_aspect(real_grad, s)
            m = resize_keep_aspect(cad_mask, s, nearest=True)
            if mtype == cv2.MOTION_AFFINE:
                W3 = np.vstack([W, [0, 0, 1]])
                Ws = (S @ W3 @ np.linalg.inv(S))[:2].astype(np.float32)
            else:
                Ws = (S @ W @ np.linalg.inv(S)).astype(np.float32)
            cc, Ws = cv2.findTransformECC(t, i, Ws, mtype, crit, m, 5)
            Si = np.linalg.inv(S)
            if mtype == cv2.MOTION_AFFINE:
                W = (Si @ np.vstack([Ws, [0, 0, 1]]) @ S)[:2].astype(np.float32)
            else:
                W = (Si @ Ws @ S).astype(np.float32)
        H = np.vstack([W, [0, 0, 1]]) if mtype == cv2.MOTION_AFFINE else W
        return CandidateResult(name, H.astype(np.float64), detail=f"ECC correlation {cc:.3f}")
    except cv2.error as exc:
        return CandidateResult(name, None, detail=f"ECC did not converge: {str(exc).splitlines()[-1][:80]}")


def _edge_refine(start: CandidateResult, scorer: "_Scorer", fg_reg: np.ndarray) -> CandidateResult:
    """Direct maximisation of the oriented-edge alignment score by pattern
    search over a similarity correction (dx, dy, scale, rotation) applied about
    the object centroid, starting from the best candidate so far."""
    ys, xs = np.nonzero(fg_reg)
    cx, cy = (float(xs.mean()), float(ys.mean())) if len(xs) else (0.0, 0.0)

    def corr(p):
        dx, dy, s, th = p
        c, si = np.cos(th) * s, np.sin(th) * s
        C = np.array([[1, 0, cx], [0, 1, cy], [0, 0, 1]], float)
        R = np.array([[c, -si, 0], [si, c, 0], [0, 0, 1]], float)
        Ci = np.array([[1, 0, -cx], [0, 1, -cy], [0, 0, 1]], float)
        T = np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float)
        return T @ C @ R @ Ci @ start.H

    p = np.array([0.0, 0.0, 1.0, 0.0])
    steps = np.array([4.0, 4.0, 0.01, 0.005])
    best = scorer.score(corr(p))
    for _ in range(60):
        improved = False
        for i in range(4):
            for sign in (1, -1):
                q = p.copy()
                q[i] += sign * steps[i]
                s = scorer.score(corr(q))
                if s > best + 1e-4:
                    best, p, improved = s, q, True
        if not improved:
            steps /= 2
            if steps[0] < 0.5:
                break
    return CandidateResult("edge_refine", corr(p),
                           detail=f"from {start.method}: dx={p[0]:.1f}, dy={p[1]:.1f}, "
                                  f"scale={p[2]:.4f}, rot={np.degrees(p[3]):.2f}deg (reg px)")


def register(cad_bgr: np.ndarray, real_bgr: np.ndarray, fg_mask: np.ndarray, cfg: dict) -> RegistrationResult:
    """Estimate the CAD -> real homography at full resolution.

    ``fg_mask`` is the boolean union of all valid CAD component regions (CAD
    full resolution); it limits feature detection and ECC to the object.
    """
    rc = cfg["registration"]
    L = cfg["processing"]["registration_long_side"]
    sc = scale_factor(cad_bgr.shape, L)
    sr = scale_factor(real_bgr.shape, L)
    S_c, S_r = scale_matrix(sc, sc), scale_matrix(sr, sr)

    cad_g = normalized_gray(resize_keep_aspect(cad_bgr, sc), cfg)
    real_g = normalized_gray(resize_keep_aspect(real_bgr, sr), cfg)
    fg_reg = resize_keep_aspect(fg_mask.astype(np.uint8), sc, nearest=True)
    roi = cv2.dilate(fg_reg, np.ones((15, 15), np.uint8))

    # initial guess: frames correspond up to resolution scaling
    hc, wc = cad_bgr.shape[:2]
    hr, wr = real_bgr.shape[:2]
    H_guess_full = scale_matrix(wr / wc, hr / hc)
    H_guess = S_r @ H_guess_full @ np.linalg.inv(S_c)

    scorer = _Scorer(fg_reg.astype(bool), real_g, cfg)
    methods = rc["methods"]
    cands: List[CandidateResult] = []

    def evaluate(c: CandidateResult):
        ok, why = _sanity(c.H, H_guess, cad_g.shape[:2], rc["max_corner_shift_frac"])
        c.sane = ok
        if c.H is not None:
            c.score = scorer.score(c.H)
            c.detail = (c.detail + "; " if c.detail else "") + why
        cands.append(c)

    if "identity" in methods:
        evaluate(CandidateResult("identity", H_guess.copy(), detail="resolution scaling only"))
    for det in ("sift", "orb"):
        if f"{det}_homography" in methods:
            evaluate(_feature_homography(cad_g, real_g, roi, det, cfg))

    # ECC refinement starts from the best sane candidate so far
    sane = [c for c in cands if c.sane and c.H is not None]
    init = max(sane, key=lambda c: c.score).H if sane else H_guess
    _, _, cad_grad = gradients(cad_g, 1.5)
    _, _, real_grad = gradients(real_g, 1.5)
    cad_grad = cv2.normalize(cad_grad, None, 0, 1, cv2.NORM_MINMAX)
    real_grad = cv2.normalize(real_grad, None, 0, 1, cv2.NORM_MINMAX)
    for motion in ("affine", "homography"):
        if f"ecc_{motion}" in methods:
            evaluate(_ecc(cad_grad, real_grad, roi, init, motion, cfg))

    sane = [c for c in cands if c.sane and c.H is not None]
    if "edge_refine" in methods and sane:
        start = max(sane, key=lambda c: c.score)
        evaluate(_edge_refine(start, scorer, fg_reg))

    sane = [c for c in cands if c.sane and c.H is not None]
    if sane:
        best = max(sane, key=lambda c: c.score)
        H_reg = best.H
    else:
        best = CandidateResult("identity", H_guess, scorer.score(H_guess))
        H_reg = H_guess

    H_full = np.linalg.inv(S_r) @ H_reg @ S_c
    H_full /= H_full[2, 2]
    # Discriminability check. A correct alignment must be a sharp peak: displacing it
    # should drop the score clearly. We use the WORST CASE (maximum) over 8 displacement
    # directions at 3x tolerance, not a single diagonal probe -- an assembly with long
    # straight edges can let the warp slide along one axis with little score loss, and
    # that worst axis, not the diagonal, is the real ambiguity the baseline must capture.
    d3 = 3 * rc["edge_tolerance_px"]
    dirs = [(d3, 0), (-d3, 0), (0, d3), (0, -d3), (d3, d3), (d3, -d3), (-d3, d3), (-d3, -d3)]
    shifted = max(scorer.score(np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float) @ H_reg)
                  for dx, dy in dirs)
    profile = {}
    for d in (0, 2, 4, 8, 12, 20):
        vals = [scorer.score(np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float) @ H_reg)
                for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d))] if d else [best.score]
        # report the worst (max) nearby score per ring, consistent with the reliability test
        profile[str(d)] = round(float(np.max(vals)), 4)
    reliable = bool(best.score >= rc["min_alignment_score"] and best.score > shifted + 0.1)
    msg = (f"Selected {best.method} (alignment score {best.score:.3f}; displaced baseline {shifted:.3f}). "
           + ("Registration validated." if reliable else
              "Registration NOT reliable: presence decisions are downgraded to UNCERTAIN."))
    return RegistrationResult(H_full, best.method, best.score, reliable, cands, msg, shifted,
                              profile, decompose_homography(H_full, H_guess_full))


def decompose_homography(H: np.ndarray, H_ref: np.ndarray) -> Dict[str, float]:
    """Human-readable summary of the CAD->real transform relative to the pure
    resolution-scaling prior: scale, rotation, shear, translation, perspective."""
    R = np.linalg.inv(H_ref) @ H
    R = R / R[2, 2]
    A = R[:2, :2]
    sx = float(np.hypot(A[0, 0], A[1, 0]))
    rot = float(np.degrees(np.arctan2(A[1, 0], A[0, 0])))
    det = float(np.linalg.det(A))
    sy = det / sx if sx > 1e-9 else 0.0
    shear = float((A[0, 0] * A[0, 1] + A[1, 0] * A[1, 1]) / max(det, 1e-9))
    return {"scale_x": round(sx, 5), "scale_y": round(sy, 5), "rotation_deg": round(rot, 3),
            "shear": round(shear, 5), "translation_x_px": round(float(R[0, 2]), 2),
            "translation_y_px": round(float(R[1, 2]), 2),
            "perspective_g": round(float(R[2, 0]), 8), "perspective_h": round(float(R[2, 1]), 8)}
