import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import load_config  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


def _hexagon(cx, cy, r, rot=0.0):
    a = np.radians(np.arange(6) * 60 + rot)
    return np.stack([cx + r * np.cos(a), cy + r * np.sin(a)], 1).astype(np.int32)


def make_scene(remove=(), photo=False, shift=(0, 0), seed=0, holes=()):
    """Synthetic assembly: a plate (value 1) with four washers (2-5) and four
    hex bolt heads (6-9). ``photo=True`` renders a 'real photo' version with a
    different palette, textured background, noise, small shift and random
    bolt rotations; components listed in ``remove`` are painted over."""
    rng = np.random.RandomState(seed)
    H, W = 600, 800
    labels = np.zeros((H, W), np.uint8)
    dx, dy = shift
    if photo:
        img = (rng.rand(H, W, 3) * 60 + 150).astype(np.uint8)
        img = cv2.GaussianBlur(img, (0, 0), 2)
        for y in range(0, H, 40):                       # patterned "bedsheet"
            cv2.line(img, (0, y), (W, y + 20), (120, 140, 150), 2)
        plate_col, washer_col, bolt_col = (110, 110, 112), (190, 190, 195), (160, 165, 170)
    else:
        img = np.zeros((H, W, 3), np.uint8)
        plate_col, washer_col, bolt_col = (90, 70, 30), (60, 60, 60), (40, 40, 45)
    pts = np.array([[200, 120], [600, 120], [600, 480], [200, 480]]) + [dx, dy]
    cv2.fillPoly(img, [pts], plate_col)
    cv2.fillPoly(labels, [np.array([[200, 120], [600, 120], [600, 480], [200, 480]])], 1)
    centres = [(280, 200), (520, 200), (280, 400), (520, 400)]
    for i, (cx, cy) in enumerate(centres):
        wv, bv = 2 + i, 6 + i
        cv2.circle(labels, (cx, cy), 42, wv, -1)
        cv2.fillPoly(labels, [_hexagon(cx, cy, 26)], bv)
        if wv not in remove:
            cv2.circle(img, (cx + dx, cy + dy), 42, washer_col, -1, cv2.LINE_AA)
            cv2.circle(img, (cx + dx, cy + dy), 42, (30, 30, 30), 2, cv2.LINE_AA)
        if bv in holes:                      # removed bolt leaves an empty, smaller round hole
            cv2.circle(img, (cx + dx, cy + dy), 15, (35, 35, 40), -1, cv2.LINE_AA)
        elif bv not in remove:
            rot = rng.uniform(-20, 20) if photo else 0.0
            cv2.fillPoly(img, [_hexagon(cx + dx, cy + dy, 26, rot)], bolt_col, cv2.LINE_AA)
            cv2.polylines(img, [_hexagon(cx + dx, cy + dy, 26, rot)], True, (20, 20, 20), 2, cv2.LINE_AA)
            cv2.putText(img, "8.8", (cx + dx - 14, cy + dy + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (90, 90, 90), 1)
    if photo:
        img = np.clip(img.astype(np.int16) + rng.randint(-6, 7, img.shape), 0, 255).astype(np.uint8)
    return img, labels


def mapping():
    names = ["plate"] + [f"washer_{i}" for i in range(1, 5)] + [f"bolt_{i}" for i in range(1, 5)]
    entries = [{"NodeId": 0, "Name": n, "StencilValue": v} for v, n in enumerate(names, start=1)]
    entries.append({"NodeId": 0, "Name": "unused_part", "StencilValue": 40})   # not in mask
    return {"Mask_test.bmp": entries}


@pytest.fixture
def synthetic_dir(tmp_path):
    cad, labels = make_scene()
    real_ok, _ = make_scene(photo=True, shift=(6, -4), seed=1)
    real_missing, _ = make_scene(remove=(7,), photo=True, shift=(6, -4), seed=1)   # bolt_2 removed
    real_hole, _ = make_scene(photo=True, shift=(6, -4), seed=1, holes=(8,))       # bolt_3 -> empty hole
    cv2.imwrite(str(tmp_path / "real_hole.png"), real_hole)
    cv2.imwrite(str(tmp_path / "FG.png"), cad)
    cv2.imwrite(str(tmp_path / "real_ok.png"), real_ok)
    cv2.imwrite(str(tmp_path / "real_missing.png"), real_missing)
    bgr = np.zeros(labels.shape + (3,), np.uint8)
    bgr[..., 2] = labels                                  # labels in R channel, like the supplied mask
    cv2.imwrite(str(tmp_path / "Mask_test.bmp"), bgr)
    (tmp_path / "map.json").write_text(json.dumps(mapping()))
    return tmp_path


@pytest.fixture
def small_cfg(cfg):
    import copy
    c = copy.deepcopy(cfg)
    c["processing"]["work_long_side"] = 800
    c["processing"]["registration_long_side"] = 800
    return c
