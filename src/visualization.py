"""Annotated visual outputs.

Colour code (BGR in config): GREEN = PRESENT, RED = ABSENT, ORANGE = UNCERTAIN,
GREY = NOT INSPECTABLE.

  annotate_cad            CAD reference, every visible component outlined + "#ID name"
  annotate_real           photo with "#ID name STATUS score" tags
  missing_visualization   expected locations of ABSENT / UNCERTAIN parts (outline only, no fill)
  side_by_side            CAD vs photo + component table
  evidence_gallery        per flagged part: CAD crop, photo crop with supported/unsupported
                          outline points, best sibling crop, evidence values
  component_summary       table image of the inspectable components and their evidence
  visibility_report       table image of all JSON components and their visibility status
  registration_overlay    warped outlines, checkerboard, score-vs-displacement profile
"""
from __future__ import annotations

import colorsys
import re
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .geometry import mask_contours
from .presence_checker import ABSENT, NOT_INSPECTED, PRESENT, UNCERTAIN

FONT = cv2.FONT_HERSHEY_SIMPLEX
DARK = (32, 32, 32)
WHITE = (255, 255, 255)


def status_colors(cfg) -> Dict[str, Tuple[int, int, int]]:
    v = cfg["visualization"]
    return {PRESENT: tuple(v["present_color_bgr"]), ABSENT: tuple(v["absent_color_bgr"]),
            UNCERTAIN: tuple(v["uncertain_color_bgr"]), NOT_INSPECTED: tuple(v["not_inspectable_color_bgr"])}


def distinct_colors(n: int) -> List[Tuple[int, int, int]]:
    out = []
    for i in range(n):
        r, g, b = colorsys.hsv_to_rgb((i * 0.618034) % 1.0, 0.85, 1.0)
        out.append((int(b * 255), int(g * 255), int(r * 255)))
    return out


def short(name: str, n: int = 30) -> str:
    """Readable short name (display only; reports always use the full component name).

    Dataset-independent: a long CAD export name is compacted to its first
    descriptive word plus the trailing instance token (which keeps instances
    distinct, e.g. ``...BRep_1.017`` -> ``hex_1.017``). No part name is
    hard-coded. Short names are returned unchanged.
    """
    name = name.strip()
    if len(name) <= n:
        return name
    parts = [p for p in re.split(r"[_\s]+", name) if p]
    if len(parts) >= 2:
        head = re.sub(r"[^A-Za-z0-9]", "", parts[0]).lower()
        cand = f"{head}_{parts[-1]}" if head else parts[-1]
        if 0 < len(cand) <= n:
            return cand
    tail = max(6, n // 3)
    return name[: n - tail - 2] + ".." + name[-tail:]


def _runs(c, keep):
    """Split contour points into consecutive runs where keep is True."""
    out, cur = [], []
    for p_, k_ in zip(c, keep):
        if k_:
            cur.append(p_)
        elif cur:
            out.append(np.array(cur)); cur = []
    if cur:
        out.append(np.array(cur))
    return [r for r in out if len(r) > 10]


def _outline(img, mask, color, thickness, dashed=False, exclude=None):
    """Draw a part outline. Segments lying on ``exclude`` (other parts) are skipped,
    so a part's holes around other parts are not drawn as if they were its own edges."""
    if exclude is not None:
        segs = []
        for c in mask_contours(mask, min_len=3):
            c = c.astype(np.int32)
            keep = ~exclude[np.clip(c[:, 1], 0, exclude.shape[0] - 1), np.clip(c[:, 0], 0, exclude.shape[1] - 1)]
            segs += _runs(c, keep)
        for sgm in segs:
            sgm = sgm.reshape(-1, 1, 2)
            if dashed:
                for i in range(0, len(sgm) - 1, 14):
                    q = sgm[i:i + 8]
                    if len(q) > 1:
                        cv2.polylines(img, [q], False, (0, 0, 0), thickness + 2, cv2.LINE_AA)
                        cv2.polylines(img, [q], False, color, thickness, cv2.LINE_AA)
            else:
                cv2.polylines(img, [sgm], False, (0, 0, 0), thickness + 2, cv2.LINE_AA)
                cv2.polylines(img, [sgm], False, color, thickness, cv2.LINE_AA)
        return
    cs = [c.reshape(-1, 1, 2).astype(np.int32) for c in mask_contours(mask, min_len=3)]
    if not dashed:
        cv2.drawContours(img, cs, -1, (0, 0, 0), thickness + 2, cv2.LINE_AA)
        cv2.drawContours(img, cs, -1, color, thickness, cv2.LINE_AA)
        return
    for c in cs:
        c = c.reshape(-1, 2)
        for i in range(0, len(c) - 1, 14):
            seg = c[i:i + 8]
            if len(seg) > 1:
                cv2.polylines(img, [seg.reshape(-1, 1, 2)], False, (0, 0, 0), thickness + 2, cv2.LINE_AA)
                cv2.polylines(img, [seg.reshape(-1, 1, 2)], False, color, thickness, cv2.LINE_AA)


def _dashed_rect(img, p0, p1, color, t=2, dash=14):
    x0, y0 = p0
    x1, y1 = p1
    for (a, b) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        L = int(np.hypot(b[0] - a[0], b[1] - a[1]))
        for s in range(0, L, 2 * dash):
            e = min(L, s + dash)
            pa = (int(a[0] + (b[0] - a[0]) * s / max(L, 1)), int(a[1] + (b[1] - a[1]) * s / max(L, 1)))
            pb = (int(a[0] + (b[0] - a[0]) * e / max(L, 1)), int(a[1] + (b[1] - a[1]) * e / max(L, 1)))
            cv2.line(img, pa, pb, color, t, cv2.LINE_AA)


def _text(img, txt, org, scale=0.55, color=WHITE, thick=1):
    cv2.putText(img, txt, (int(org[0]), int(org[1])), FONT, scale, color, thick, cv2.LINE_AA)
    return cv2.getTextSize(txt, FONT, scale, thick)[0]


class LabelPlacer:
    """Greedy non-overlapping tag placement around anchors, with leader lines.
    Occupied boxes include already-placed tags; candidate rings grow outward."""

    def __init__(self, shape, avoid: Optional[np.ndarray] = None):
        self.h, self.w = shape[:2]
        self.boxes: List[Tuple[int, int, int, int]] = []
        # integral image of pixels that tags must not cover (small parts)
        self.integral = cv2.integral(avoid.astype(np.uint8)) if avoid is not None else None

    def _free(self, box):
        if box[0] < 0 or box[1] < 0 or box[2] >= self.w or box[3] >= self.h:
            return False
        if self.integral is not None:
            I = self.integral
            x0, y0, x1, y1 = box
            if I[y1 + 1, x1 + 1] - I[y0, x1 + 1] - I[y1 + 1, x0] + I[y0, x0] > 0:
                return False
        if any(not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]) for b in self.boxes):
            return False
        return True

    def place(self, anchor, size):
        tw, th = size
        ax, ay = anchor
        for r in (0, 40, 70, 100, 135, 175, 220, 270, 330):
            for k in range(16 if r else 1):
                a = k * np.pi / 8 - np.pi / 2
                x = int(ax + r * np.cos(a) - tw / 2)
                y = int(ay + r * np.sin(a) - th / 2)
                box = (x - 3, y - 3, x + tw + 3, y + th + 3)
                if self._free(box):
                    self.boxes.append(box)
                    return x, y
        x, y = int(np.clip(ax, 0, self.w - tw - 1)), int(np.clip(ay, th, self.h - th - 1))
        self.boxes.append((x, y, x + tw, y + th))
        return x, y


class TagLayer:
    """Collects tags, then draws all leader lines first and all tag boxes on top,
    so no leader line crosses another tag's text."""

    def __init__(self):
        self.items = []

    def add(self, img, placer, anchor, text, color, scale=0.55, mask=None):
        tag(img, placer, anchor, text, color, scale, mask, layer=self)

    def flush(self, img):
        for kind, args in sorted(self.items, key=lambda t: 0 if t[0] == "line" else 1):
            if kind == "line":
                a, b, color = args
                cv2.line(img, a, b, (0, 0, 0), 3, cv2.LINE_AA)
                cv2.line(img, a, b, color, 1, cv2.LINE_AA)
                cv2.circle(img, a, 4, color, -1, cv2.LINE_AA)
            else:
                _draw_box(img, *args)
        self.items = []


def _draw_box(img, x, y, tw, th, pad, text, color, scale):
    cv2.rectangle(img, (x, y), (x + tw + 2 * pad, y + th + 2 * pad), color, -1)
    cv2.rectangle(img, (x, y), (x + tw + 2 * pad, y + th + 2 * pad), (0, 0, 0), 1)
    lum = 0.114 * color[0] + 0.587 * color[1] + 0.299 * color[2]
    cv2.putText(img, text, (x + pad, y + th + pad - 1), FONT, scale, (0, 0, 0) if lum > 140 else WHITE, 1,
                cv2.LINE_AA)


def tag(img, placer, anchor, text, color, scale=0.55, mask=None, layer=None):
    """Draw a tag near ``anchor``; with ``mask`` the leader line starts on the part's
    outline (nearest point to the tag) so it never crosses the part itself."""
    (tw, th), _ = cv2.getTextSize(text, FONT, scale, 1)
    pad = 5
    x, y = placer.place(anchor, (tw + 2 * pad, th + 2 * pad))
    cx, cy = x + (tw + 2 * pad) // 2, y + (th + 2 * pad) // 2
    if mask is not None:
        cs = mask_contours(mask, min_len=3)
        if cs:
            pts = np.vstack(cs)
            i = int(np.argmin((pts[:, 0] - cx) ** 2 + (pts[:, 1] - cy) ** 2))
            anchor = (float(pts[i, 0]), float(pts[i, 1]))
    line = None
    if np.hypot(cx - anchor[0], cy - anchor[1]) > 14:
        line = ((int(anchor[0]), int(anchor[1])), (cx, cy), color)
    box = (x, y, tw, th, pad, text, color, scale)
    if layer is not None:
        if line:
            layer.items.append(("line", line))
        layer.items.append(("box", box))
        return
    if line:
        layer_ = TagLayer()
        layer_.items = [("line", line), ("box", box)]
        layer_.flush(img)
    else:
        _draw_box(img, *box)


def _hull_mask(m):
    pts = cv2.findNonZero(m.astype(np.uint8))
    out = np.zeros(m.shape, np.uint8)
    if pts is not None:
        cv2.fillConvexPoly(out, cv2.convexHull(pts), 1)
    return out > 0


def _others(masks, i, grow=12):
    """Union (dilated) of the parts lying IN FRONT of part i, using the same depth-order rule
    as the detector: B is in front of A if B lies mostly inside A's convex hull but not vice
    versa. Boundary segments on those parts are drawn by the front parts themselves."""
    hi = _hull_mask(masks[i])
    out = np.zeros(masks[i].shape, np.uint8)
    for j, m in enumerate(masks):
        if j == i or not m.any():
            continue
        if (hi & m).sum() >= 0.7 * m.sum() and not ((_hull_mask(m) & masks[i]).sum() >= 0.7 * masks[i].sum()):
            out |= m.astype(np.uint8)
    return cv2.dilate(out, np.ones((2 * grow + 1, 2 * grow + 1), np.uint8)) > 0


def _small_parts(masks, shape, frac=0.03, grow=6):
    """Union of (slightly dilated) part masks smaller than ``frac`` of the image: tags avoid them."""
    out = np.zeros(shape[:2], np.uint8)
    for m in masks:
        if m is not None and m.sum() < frac * out.size:
            out |= m.astype(np.uint8)
    return cv2.dilate(out, np.ones((2 * grow + 1, 2 * grow + 1), np.uint8)) > 0


def _centroid(mask) -> Tuple[float, float]:
    ys, xs = np.nonzero(mask)
    return float(xs.mean()), float(ys.mean())


def _label_anchor(mask) -> Tuple[float, float]:
    """Point on the part used as tag anchor (centroid, snapped into the region)."""
    cx, cy = _centroid(mask)
    if mask[int(round(cy)), int(round(cx))]:
        return cx, cy
    ys, xs = np.nonzero(mask)
    i = int(np.argmin((xs - cx) ** 2 + (ys - cy) ** 2))
    return float(xs[i]), float(ys[i])


def status_tag(c) -> str:
    sc = "" if c.confidence_score is None else f" {c.confidence_score:.2f}"
    return f"#{c.component.stencil_value} {short(c.component.name, 22)} {c.detected_status}{sc}"


def _banner(img, result):
    st = result.overall_status
    col = {"PASS": (60, 170, 60), "FAIL": (40, 40, 210), "REVIEW": (0, 150, 235)}[st]
    txt = f"{result.real_name}: {st}"
    (w, h), _ = cv2.getTextSize(txt, FONT, 1.0, 2)
    cv2.rectangle(img, (0, 0), (w + 30, h + 28), col, -1)
    cv2.putText(img, txt, (15, h + 14), FONT, 1.0, WHITE, 2, cv2.LINE_AA)


def _legend(img, cfg, y=None):
    sc = status_colors(cfg)
    items = [(PRESENT, "PRESENT"), (ABSENT, "ABSENT (expected location)"), (UNCERTAIN, "UNCERTAIN")]
    y = img.shape[0] - 18 if y is None else y
    x = 12
    cv2.rectangle(img, (0, y - 30), (img.shape[1], img.shape[0]), (25, 25, 25), -1)
    for k, lbl in items:
        cv2.rectangle(img, (x, y - 18), (x + 22, y), sc[k], -1)
        (w, _) = _text(img, lbl, (x + 30, y - 3), 0.6, WHITE, 1)
        x += w + 60
    _text(img, "score = heuristic evidence score (not a probability)", (x, y - 3), 0.55, (200, 200, 200), 1)


def _table(width: int, title: str, header: List[str], colx: List[int], rows: List[Tuple[Tuple, List[str]]],
           footer: List[str] = (), row_h: int = 34, scale: float = 0.6) -> np.ndarray:
    h = 70 + 44 + row_h * len(rows) + 30 * len(footer) + 30
    img = np.full((h, width, 3), 248, np.uint8)
    cv2.rectangle(img, (0, 0), (width, 60), DARK, -1)
    _text(img, title, (18, 40), 0.85, WHITE, 2)
    y = 100
    for x, hd in zip(colx, header):
        _text(img, hd, (x, y), scale, (80, 80, 80), 2)
    cv2.line(img, (10, y + 10), (width - 10, y + 10), (180, 180, 180), 1)
    y += 10 + row_h
    for i, (col, cells) in enumerate(rows):
        if i % 2 == 0:
            cv2.rectangle(img, (10, y - row_h + 9), (width - 10, y + 9), (238, 240, 243), -1)
        cv2.rectangle(img, (14, y - row_h + 14), (30, y + 4), col, -1)
        for x, cell in zip(colx, cells):
            _text(img, cell, (x, y), scale, DARK, 1)
        y += row_h
    y += 10
    for f in footer:
        _text(img, f, (18, y), 0.55, (90, 90, 90), 1)
        y += 30
    return img


# --------------------------------------------------------------------------- #
def annotate_cad(result, cfg) -> np.ndarray:
    img = result.cad_work.copy()
    valid = [c for c in result.components if c.cad_mask_work is not None]
    cols = distinct_colors(len(valid))
    masks = [c.cad_mask_work for c in valid]
    for i, (col, c) in enumerate(zip(cols, valid)):
        _outline(img, c.cad_mask_work, col, 3, exclude=_others(masks, i))
    placer = LabelPlacer(img.shape, _small_parts(masks, img.shape))
    layer = TagLayer()
    for col, c in sorted(zip(cols, valid), key=lambda z: z[1].component.region_area):
        layer.add(img, placer, _label_anchor(c.cad_mask_work),
                  f"#{c.component.stencil_value} {short(c.component.name, 22)}", col, mask=c.cad_mask_work)
    layer.flush(img)
    hidden = [c for c in result.components if c.cad_mask_work is None]
    cv2.rectangle(img, (0, img.shape[0] - 70), (img.shape[1], img.shape[0]), (25, 25, 25), -1)
    _text(img, f"CAD reference: {len(valid)} visible components outlined. {len(hidden)} JSON components "
               f"are hidden in this view or absent from the mask (see visibility report).",
          (14, img.shape[0] - 40), 0.62, WHITE, 1)
    _text(img, "Not visible: #" + ", #".join(str(c.component.stencil_value) for c in hidden),
          (14, img.shape[0] - 12), 0.55, (190, 190, 190), 1)
    return img


def annotate_real(result, cfg) -> np.ndarray:
    img = result.real_work.copy()
    sc = status_colors(cfg)
    insp = [c for c in result.components if c.real_mask_work is not None]
    masks = [c.real_mask_work for c in insp]
    for i, c in enumerate(insp):
        _outline(img, c.real_mask_work, sc[c.detected_status], 3 if c.detected_status == PRESENT else 4,
                 dashed=c.detected_status != PRESENT, exclude=_others(masks, i))
    placer = LabelPlacer(img.shape, _small_parts(masks, img.shape))
    placer.boxes.append((0, 0, 520, 60))
    placer.boxes.append((0, img.shape[0] - 50, img.shape[1], img.shape[0]))
    layer = TagLayer()
    for c in sorted(insp, key=lambda c: c.component.region_area):
        layer.add(img, placer, _label_anchor(c.real_mask_work), status_tag(c), sc[c.detected_status],
                  mask=c.real_mask_work)
    layer.flush(img)
    _banner(img, result)
    _legend(img, cfg)
    return img


def missing_visualization(result, cfg) -> np.ndarray:
    """Expected positions of ABSENT / UNCERTAIN parts: outline + dashed box + crosshair,
    without filling over the physical surface."""
    sc = status_colors(cfg)
    img = (result.real_work.astype(np.float32) * 0.55).astype(np.uint8)
    flagged = [c for c in result.components
               if c.real_mask_work is not None and c.detected_status in (ABSENT, UNCERTAIN)]
    placer = LabelPlacer(img.shape, _small_parts(
        [c.real_mask_work for c in result.components if c.real_mask_work is not None], img.shape, grow=40))
    placer.boxes.append((0, 0, 520, 60))
    placer.boxes.append((0, img.shape[0] - 50, img.shape[1], img.shape[0]))
    for c in flagged:
        col = sc[c.detected_status]
        _outline(img, c.real_mask_work, col, 3, dashed=True)
        x, y, w, h = cv2.boundingRect(c.real_mask_work.astype(np.uint8))
        _dashed_rect(img, (x - 10, y - 10), (x + w + 10, y + h + 10), col, 2)
        cx, cy = x + w // 2, y + h // 2
        for d in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            cv2.line(img, (cx + d[0] * (w // 2 + 14), cy + d[1] * (h // 2 + 14)),
                     (cx + d[0] * (w // 2 + 34), cy + d[1] * (h // 2 + 34)), col, 3, cv2.LINE_AA)
    layer = TagLayer()
    for c in flagged:
        word = "MISSING" if c.detected_status == ABSENT else "CHECK"
        layer.add(img, placer, _label_anchor(c.real_mask_work),
                  f"{word}: #{c.component.stencil_value} {short(c.component.name, 24)} ({c.confidence_score:.2f})",
                  sc[c.detected_status], 0.65, mask=c.real_mask_work)
    layer.flush(img)
    if not flagged:
        msg = "No missing or uncertain components detected"
        (w, h), _ = cv2.getTextSize(msg, FONT, 1.2, 3)
        cv2.putText(img, msg, ((img.shape[1] - w) // 2, img.shape[0] // 2), FONT, 1.2, WHITE, 3, cv2.LINE_AA)
    _banner(img, result)
    _legend(img, cfg)
    return img


def side_by_side(result, cfg) -> np.ndarray:
    cad = annotate_cad(result, cfg)
    real = annotate_real(result, cfg)
    h = max(cad.shape[0], real.shape[0])

    def fit(a):
        s = h / a.shape[0]
        return cv2.resize(a, (int(a.shape[1] * s), h))
    top = np.hstack([fit(cad), np.full((h, 14, 3), 255, np.uint8), fit(real)])
    return np.vstack([top, component_summary(result, cfg, width=top.shape[1])])


def component_summary(result, cfg, width: int = 2400) -> np.ndarray:
    sc = status_colors(cfg)
    insp = [c for c in result.components if c.expected_status == "EXPECTED_VISIBLE"]
    k = result.counts()
    f = width / 2400
    colx = [int(x * f) for x in (44, 110, 560, 760, 960, 1110, 1260, 1410, 1580)]
    rows = []
    for c in insp:
        e = c.evidence
        fmt = lambda v: "-" if v is None else f"{v:.2f}"
        rows.append((sc[c.detected_status], [
            str(c.component.stencil_value), short(c.component.name, 34), c.detected_status,
            fmt(c.confidence_score), fmt(e.get("boundary_support")), fmt(e.get("shape_factor")),
            fmt(e.get("peer_similarity")), c.visibility_status.replace("_", " ").lower(),
            (c.decided_by or "")[:40]]))
    reg = result.registration
    return _table(width, f"Component-wise inspection: {result.real_name}  |  overall {result.overall_status}  |  "
                         f"PRESENT {k['PRESENT']}  ABSENT {k['ABSENT']}  UNCERTAIN {k['UNCERTAIN']}  |  "
                         f"{k['NOT_INSPECTED']} of {k['json_components']} JSON parts not inspectable",
                  ["ID", "Component", "Status", "Score", "Outline", "Shape", "Sibling", "Visibility", "Decided by"],
                  colx, rows,
                  [f"Registration: {reg.method}, alignment {reg.score:.3f} vs displaced baseline "
                   f"{reg.shifted_baseline_score:.3f} ({'validated' if reg.reliable else 'UNRELIABLE'}).  "
                   "Outline = oriented edge support of the part's own outline; Shape = concentric/hole test "
                   "(1 = consistent); Sibling = appearance similarity to confirmed parts of the same type.",
                   "Scores are heuristic evidence scores in [0,1], not probabilities."],
                  scale=0.62 * max(0.8, f))


def visibility_report(result, cfg) -> np.ndarray:
    sc = status_colors(cfg)
    vis_col = {"VISIBLE": sc[PRESENT], "LIMITED_OBSERVABILITY": sc[UNCERTAIN],
               "OUT_OF_REAL_FRAME": sc[UNCERTAIN], "NOT_VISIBLE_IN_CAD_VIEW": sc[NOT_INSPECTED],
               "NOT_IN_MASK": (120, 120, 120)}
    rows = []
    for c in sorted(result.components, key=lambda c: c.component.stencil_value):
        why = {"VISIBLE": "inspectable",
               "LIMITED_OBSERVABILITY": "mostly occluded in CAD view: another camera angle needed",
               "OUT_OF_REAL_FRAME": "expected region outside the photo",
               "NOT_VISIBLE_IN_CAD_VIEW": f"hidden: only {c.component.n_fragments} sliver fragments, "
                                          f"{c.component.raw_pixel_count} px; another camera angle needed",
               "NOT_IN_MASK": "stencil value has no pixels in the mask"}[c.visibility_status]
        rows.append((vis_col[c.visibility_status], [
            str(c.component.stencil_value), short(c.component.name, 40), c.visibility_status,
            c.detected_status, why]))
    k = result.counts()
    return _table(2400, f"Component visibility audit: {k['json_components']} JSON components  |  "
                        f"{k['inspected']} inspectable  |  {k['NOT_INSPECTED']} not inspectable",
                  ["ID", "Component", "Visibility", "Presence", "Reason"],
                  [44, 110, 640, 1060, 1300], rows,
                  ["Hidden or unused components are never reported as missing: their presence cannot be "
                   "verified from this single camera view."], row_h=32, scale=0.58)


def _crop(img, bb, pad_frac=0.6, out_h=260):
    x, y, w, h = bb
    p = int(max(w, h) * pad_frac)
    H, W = img.shape[:2]
    x0, y0, x1, y1 = max(0, x - p), max(0, y - p), min(W, x + w + p), min(H, y + h + p)
    c = img[y0:y1, x0:x1]
    s = out_h / max(1, c.shape[0])
    return cv2.resize(c, (max(1, int(c.shape[1] * s)), out_h)), (x0, y0, s)


def evidence_gallery(result, cfg, include_present_ref: bool = True) -> np.ndarray:
    """One row per ABSENT/UNCERTAIN part: CAD crop | photo crop with expected outline
    points (green = edge found, red = no edge) | best confirmed sibling | evidence."""
    sc = status_colors(cfg)
    flagged = [c for c in result.components if c.detected_status in (ABSENT, UNCERTAIN)
               and c.real_mask_work is not None]
    W, rh = 2000, 300
    rows = []
    header = np.full((70, W, 3), 32, np.uint8)
    _text(header, f"Evidence for flagged components: {result.real_name}", (18, 45), 0.9, WHITE, 2)
    _text(header, "photo dots: green = expected edge found, red = no edge", (1150, 45), 0.65, (210, 210, 210), 1)
    rows.append(header)
    if not flagged:
        r = np.full((200, W, 3), 248, np.uint8)
        _text(r, "No ABSENT or UNCERTAIN components in this photograph.", (24, 80), 0.9, DARK, 2)
        _text(r, "Per-component evidence for all parts: component summary image and component_inspection.csv.",
              (24, 130), 0.7, (90, 90, 90), 1)
        rows.append(r)
    by_name = {c.component.name: c for c in result.components}
    for c in flagged:
        row = np.full((rh, W, 3), 248, np.uint8)
        col = sc[c.detected_status]
        cv2.rectangle(row, (0, 0), (10, rh), col, -1)
        cad_bb = cv2.boundingRect(c.cad_mask_work.astype(np.uint8))
        cimg = result.cad_work.copy()
        _outline(cimg, c.cad_mask_work, (255, 0, 255), 2)
        a, _ = _crop(cimg, cad_bb)
        rimg = result.real_work.copy()
        ev = c.evidence_obj
        rbb = cv2.boundingRect(c.real_mask_work.astype(np.uint8))
        if ev is not None and ev.outline_real_pts is not None:
            for (px, py), ok in zip(ev.outline_real_pts, ev.outline_supported):
                cv2.circle(rimg, (int(px), int(py)), 3, (60, 200, 60) if ok else (40, 40, 230), -1, cv2.LINE_AA)
        b, _ = _crop(rimg, rbb)
        tiles = [("CAD reference", a), ("Photo at expected location", b)]
        peer_name = None
        e = c.evidence
        if e.get("peers"):
            peer_name = e["peers"][0]
        if peer_name and by_name[peer_name].real_mask_work is not None:
            pr = by_name[peer_name]
            pimg = result.real_work.copy()
            _outline(pimg, pr.real_mask_work, sc[pr.detected_status], 2)
            p_, _ = _crop(pimg, cv2.boundingRect(pr.real_mask_work.astype(np.uint8)))
            tiles.append((f"Confirmed sibling #{pr.component.stencil_value}", p_))
        # titles are clipped to their tile width below
        x = 20
        for title, t in tiles:
            t = t[:, : min(t.shape[1], 360)]
            row[30:30 + t.shape[0] - 0, x:x + t.shape[1]] = t[: rh - 30]
            _text(row, title[: max(8, t.shape[1] // 9)], (x, 22), 0.48, DARK, 1)
            x += t.shape[1] + 20
        fmt = lambda v: "-" if v is None else f"{v:.2f}"
        lines = [f"#{c.component.stencil_value} {short(c.component.name, 34)}",
                 f"{c.detected_status}   score {fmt(c.confidence_score)}   ({c.decided_by})",
                 f"outline support {fmt(e.get('boundary_support'))}  ({e.get('outline_points_used')} pts)",
                 f"shape factor {fmt(e.get('shape_factor'))}  concentric ratio "
                 f"{fmt(e.get('concentric_ratio'))} vs CAD {fmt(e.get('cad_concentric_ratio'))}",
                 f"sibling similarity {fmt(e.get('peer_similarity'))}   contrast {fmt(e.get('local_contrast'))}"]
        rem = c.remarks
        while rem and len(lines) < 9:
            lines.append(rem[:70])
            rem = rem[70:]
        y = 40
        for i, ln in enumerate(lines):
            _text(row, ln, (x + 10, y), 0.6 if i < 2 else 0.5, col if i == 1 else DARK, 2 if i < 2 else 1)
            y += 30
        rows.append(row)
        rows.append(np.full((6, W, 3), 210, np.uint8))
    return np.vstack(rows)


def registration_overlay(result, cfg) -> np.ndarray:
    """Left: CAD outlines warped onto the photo. Right: checkerboard of the warped
    render and the photo. Bottom: metrics and score-vs-displacement profile."""
    real = result.real_work
    h, w = real.shape[:2]
    over = real.copy()
    for c in result.components:
        if c.cad_mask_work is None:
            continue
        warped = cv2.warpPerspective(c.cad_mask_work.astype(np.uint8), result.H_work, (w, h)) > 0
        _outline(over, warped, (255, 0, 255), 2)
    cad_w = cv2.warpPerspective(result.cad_work, result.H_work, (w, h))
    cad_w = cv2.normalize(cad_w, None, 0, 255, cv2.NORM_MINMAX)
    tile = max(40, w // 16)
    yy, xx = np.mgrid[0:h, 0:w]
    checker = ((yy // tile + xx // tile) % 2).astype(bool)
    chk = real.copy()
    chk[checker] = cad_w[checker]
    reg = result.registration
    for im, t in ((over, "CAD component outlines warped onto photo (magenta)"),
                  (chk, "Checkerboard: warped CAD render / photo")):
        cv2.rectangle(im, (0, 0), (w, 56), DARK, -1)
        cv2.putText(im, t, (15, 38), FONT, 0.9, WHITE, 2, cv2.LINE_AA)
    out = np.hstack([over, np.full((h, 12, 3), 255, np.uint8), chk])
    bar = np.full((250, out.shape[1], 3), 245, np.uint8)
    _text(bar, f"Selected: {reg.method}  |  alignment score {reg.score:.3f}  |  displaced-baseline score "
               f"{reg.shifted_baseline_score:.3f}  |  {'VALIDATED' if reg.reliable else 'UNRELIABLE'}",
          (20, 45), 1.1, DARK, 2)
    d = reg.decomposition
    if d:
        _text(bar, f"Transform vs resolution prior: scale {d['scale_x']:.4f}/{d['scale_y']:.4f}, rotation "
                   f"{d['rotation_deg']:.2f} deg, shear {d['shear']:.4f}, translation ({d['translation_x_px']:.1f}, "
                   f"{d['translation_y_px']:.1f}) px", (20, 100), 0.95, DARK, 2)
    cands = "  ".join(f"{c.method}={c.score:.2f}{'' if c.sane else '(rejected)'}" for c in reg.candidates)
    _text(bar, "Candidates: " + cands, (20, 150), 0.9, DARK, 2)
    if reg.shift_profile:
        prof = "  ".join(f"{k}px:{v:.2f}" for k, v in reg.shift_profile.items())
        _text(bar, "Alignment score vs deliberate displacement (registration px): " + prof, (20, 200), 0.9, DARK, 2)
    return np.vstack([out, bar])


def save_image(path, img, max_side: int = 3200, quality: int = 92) -> None:
    s = min(1.0, max_side / max(img.shape[:2]))
    if s < 1:
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    ext = str(path).lower().rsplit(".", 1)[-1]
    params = [cv2.IMWRITE_JPEG_QUALITY, quality] if ext in ("jpg", "jpeg") else []
    ok, buf = cv2.imencode("." + ext, img, params)
    if not ok:
        raise IOError(f"Could not encode image {path}")
    buf.tofile(str(path))


def encode_jpg(img, quality: int = 92) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise IOError("JPEG encoding failed")
    return buf.tobytes()


def mask_preview(labels: np.ndarray, max_side: int = 1200) -> np.ndarray:
    """Colourised label map for previews (background black)."""
    s = min(1.0, max_side / max(labels.shape[:2]))
    lab = cv2.resize(labels.astype(np.float32), None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST).astype(np.int64)
    vals = [v for v in np.unique(lab) if v != 0]
    lut = {v: c for v, c in zip(vals, distinct_colors(len(vals)))}
    out = np.zeros(lab.shape + (3,), np.uint8)
    for v, c in lut.items():
        out[lab == v] = c
    return out


ALL_VIEWS = {
    "cad_annotated": annotate_cad,
    "real_inspection": annotate_real,
    "missing_components": missing_visualization,
    "side_by_side": side_by_side,
    "evidence_gallery": evidence_gallery,
    "component_summary": component_summary,
    "visibility_report": visibility_report,
    "registration_check": registration_overlay,
}


def render_all(result, cfg) -> Dict[str, np.ndarray]:
    return {k: fn(result, cfg) for k, fn in ALL_VIEWS.items()}
