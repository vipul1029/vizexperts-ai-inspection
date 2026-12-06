"""Geometry helpers shared by registration and presence verification:
point/normal transformation through homographies, contour sampling and the
*oriented boundary support* measure.

Oriented boundary support asks: "along the expected outline of a part, does the
real image contain an intensity edge with the same orientation?" It compares
geometry, not colour, so it is robust to the large appearance gap between a
CAD render and a photograph.
"""
from __future__ import annotations

from typing import List, Tuple

import cv2
import numpy as np


def transform_points(points: np.ndarray, H: np.ndarray) -> np.ndarray:
    """Apply a 3x3 homography to an (N, 2) array of xy points."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(pts) == 0:
        return pts
    ones = np.ones((len(pts), 1))
    hom = np.hstack([pts, ones]) @ np.asarray(H, dtype=np.float64).T
    w = hom[:, 2:3]
    w[np.abs(w) < 1e-12] = 1e-12
    return hom[:, :2] / w


def transform_normals(points: np.ndarray, normals: np.ndarray, H: np.ndarray,
                      eps: float = 1.0) -> Tuple[np.ndarray, np.ndarray]:
    """Transform points and their unit normals (via a finite difference)."""
    p0 = transform_points(points, H)
    p1 = transform_points(points + eps * normals, H)
    d = p1 - p0
    norm = np.linalg.norm(d, axis=1, keepdims=True)
    norm[norm < 1e-9] = 1.0
    return p0, d / norm


def mask_contours(mask: np.ndarray, min_len: int = 8) -> List[np.ndarray]:
    """All contours (outer + holes) of a binary mask, as (N, 2) float arrays."""
    m = mask.astype(np.uint8)
    contours, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    return [c.reshape(-1, 2).astype(np.float64) for c in contours if len(c) >= min_len]


def sample_contour(contour: np.ndarray, step: int = 2, k: int = 3) -> Tuple[np.ndarray, np.ndarray]:
    """Sample a closed contour every ``step`` points and estimate unit normals
    from the tangent between neighbours ``k`` positions apart."""
    c = np.asarray(contour, dtype=np.float64).reshape(-1, 2)
    n = len(c)
    if n < 2 * k + 1:
        return np.empty((0, 2)), np.empty((0, 2))
    idx = np.arange(0, n, max(1, step))
    tangent = c[(idx + k) % n] - c[(idx - k) % n]
    tnorm = np.linalg.norm(tangent, axis=1, keepdims=True)
    tnorm[tnorm < 1e-9] = 1.0
    tangent /= tnorm
    normals = np.stack([-tangent[:, 1], tangent[:, 0]], axis=1)
    return c[idx], normals


def sample_mask_boundary(mask: np.ndarray, step: int = 2) -> Tuple[np.ndarray, np.ndarray]:
    pts, nrm = [], []
    for c in mask_contours(mask):
        p, n = sample_contour(c, step)
        if len(p):
            pts.append(p)
            nrm.append(n)
    if not pts:
        return np.empty((0, 2)), np.empty((0, 2))
    return np.vstack(pts), np.vstack(nrm)


def oriented_support(points: np.ndarray, normals: np.ndarray, gx: np.ndarray, gy: np.ndarray,
                     search: int, tau: float, cos_min: float = 0.5) -> np.ndarray:
    """For each point, search +/- ``search`` px along its normal for an image
    gradient whose component along the normal is >= ``tau`` and whose direction
    is within acos(cos_min) of the normal. Returns a boolean support array.
    Points falling outside the image are reported as unsupported."""
    if len(points) == 0:
        return np.zeros(0, dtype=bool)
    H, W = gx.shape
    offsets = np.arange(-search, search + 1, dtype=np.float64)
    xs = points[:, 0:1] + offsets[None, :] * normals[:, 0:1]
    ys = points[:, 1:2] + offsets[None, :] * normals[:, 1:2]
    xi = np.round(xs).astype(np.int64)
    yi = np.round(ys).astype(np.int64)
    inside = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
    xi = np.clip(xi, 0, W - 1)
    yi = np.clip(yi, 0, H - 1)
    gxs, gys = gx[yi, xi], gy[yi, xi]
    proj = np.abs(gxs * normals[:, 0:1] + gys * normals[:, 1:2])
    mag = np.hypot(gxs, gys) + 1e-6
    ok = inside & (proj >= tau) & (proj / mag >= cos_min)
    point_inside = (points[:, 0] >= 0) & (points[:, 0] < W) & (points[:, 1] >= 0) & (points[:, 1] < H)
    return ok.any(axis=1) & point_inside


def warp_mask(mask: np.ndarray, H: np.ndarray, out_shape: Tuple[int, int]) -> np.ndarray:
    """Warp a binary mask with homography ``H`` (source -> destination)."""
    h, w = out_shape
    warped = cv2.warpPerspective(mask.astype(np.uint8) * 255, H, (w, h),
                                 flags=cv2.INTER_LINEAR, borderValue=0)
    return warped >= 128


def bbox_of(mask: np.ndarray):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1))
