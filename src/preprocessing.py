"""Image preprocessing: resizing, colour normalisation, denoising, gradients and
quality checks. CAD renders and photographs differ strongly in colour, lighting
and texture, so downstream stages work on *normalised luminance* and *gradient
structure* rather than raw colour.
"""
from __future__ import annotations

from typing import Dict, Tuple

import cv2
import numpy as np


def scale_factor(shape: Tuple[int, int], long_side: int) -> float:
    """Scale that maps an image's long side to ``long_side`` (never upsamples)."""
    h, w = shape[:2]
    return min(1.0, float(long_side) / float(max(h, w)))


def resize_keep_aspect(img: np.ndarray, scale: float, nearest: bool = False) -> np.ndarray:
    if abs(scale - 1.0) < 1e-9:
        return img.copy()
    h, w = img.shape[:2]
    size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
    interp = cv2.INTER_NEAREST if nearest else (cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    return cv2.resize(img, size, interpolation=interp)


def scale_matrix(sx: float, sy: float) -> np.ndarray:
    return np.array([[sx, 0, 0], [0, sy, 0], [0, 0, 1]], dtype=np.float64)


def normalized_gray(img_bgr: np.ndarray, cfg: dict) -> np.ndarray:
    """Luminance with CLAHE contrast enhancement and light Gaussian denoising."""
    p = cfg["processing"]
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    l_chan = lab[..., 0]
    clahe = cv2.createCLAHE(clipLimit=p["clahe_clip_limit"],
                            tileGridSize=(p["clahe_tile_grid"], p["clahe_tile_grid"]))
    g = clahe.apply(l_chan)
    if p["denoise_sigma"] > 0:
        g = cv2.GaussianBlur(g, (0, 0), p["denoise_sigma"])
    return g


def gradients(gray: np.ndarray, sigma: float = 1.0) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Scharr gradients (gx, gy, magnitude) of a lightly smoothed float image."""
    g = gray.astype(np.float32)
    if sigma > 0:
        g = cv2.GaussianBlur(g, (0, 0), sigma)
    gx = cv2.Scharr(g, cv2.CV_32F, 1, 0) / 16.0
    gy = cv2.Scharr(g, cv2.CV_32F, 0, 1) / 16.0
    return gx, gy, cv2.magnitude(gx, gy)


def quality_checks(img_bgr: np.ndarray) -> Dict[str, object]:
    """Simple image quality indicators with pass/warn flags."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    small = resize_keep_aspect(gray, scale_factor(gray.shape, 1000))
    sharp = float(cv2.Laplacian(small, cv2.CV_64F).var())
    mean = float(gray.mean())
    std = float(gray.std())
    sat_hi = float((gray >= 250).mean())
    sat_lo = float((gray <= 5).mean())
    warnings = []
    if sharp < 30:
        warnings.append("Image may be blurred (low Laplacian variance)")
    if mean < 40:
        warnings.append("Image is very dark")
    if mean > 220:
        warnings.append("Image is very bright")
    if std < 15:
        warnings.append("Image has very low contrast")
    if sat_hi > 0.10:
        warnings.append("More than 10% of pixels are saturated")
    return {
        "width": int(img_bgr.shape[1]), "height": int(img_bgr.shape[0]),
        "sharpness_laplacian_var": round(sharp, 2),
        "mean_brightness": round(mean, 2), "contrast_std": round(std, 2),
        "saturated_fraction": round(sat_hi, 4), "black_fraction": round(sat_lo, 4),
        "warnings": warnings,
    }
