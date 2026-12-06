"""CAD segmentation-mask processing.

Turns the integer label map + JSON mapping into one ``CadComponent`` per JSON
entry. A component is *valid* (inspectable) only if its stencil value forms a
real region in the mask. Values that appear only as scattered anti-aliasing
slivers (typical for parts hidden behind other parts in the render) are kept in
the report but flagged as not visible in the CAD view.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .data_loader import ComponentSpec


@dataclass
class CadComponent:
    name: str
    stencil_value: int
    json_index: int
    raw_pixel_count: int = 0
    n_fragments: int = 0
    region_area: int = 0                 # area of the retained (visible) region
    bbox: Optional[Tuple[int, int, int, int]] = None   # x, y, w, h of retained region
    raw_bbox: Optional[Tuple[int, int, int, int]] = None  # bbox of ALL pixels with this value
    centroid: Optional[Tuple[float, float]] = None
    contour: Optional[np.ndarray] = None  # largest outer contour (N,1,2) int32
    valid: bool = False
    validity_reason: str = ""
    mask: Optional[np.ndarray] = field(default=None, repr=False)  # bool, full CAD resolution

    @property
    def short_name(self) -> str:
        """Display-only compact name; dataset-independent (no part name hard-coded).
        Reports always use the full ``name``."""
        n = self.name.strip()
        if len(n) <= 30:
            return n
        import re
        parts = [p for p in re.split(r"[_\s]+", n) if p]
        if len(parts) >= 2:
            head = re.sub(r"[^A-Za-z0-9]", "", parts[0]).lower()
            cand = f"{head}_{parts[-1]}" if head else parts[-1]
            if 0 < len(cand) <= 30:
                return cand
        return n


@dataclass
class MaskAnalysis:
    components: List[CadComponent]
    label_values: Dict[int, int]          # value -> pixel count (incl. background)
    unused_json_values: List[int]         # JSON values with zero pixels
    unexpected_mask_values: List[int]     # mask values not in JSON (excl. background)
    fragment_only_values: List[int]       # present but only as slivers
    min_area_px: int
    shape: Tuple[int, int]


def min_region_area(shape: Tuple[int, int], cfg: dict) -> int:
    h, w = shape
    mcfg = cfg["mask"]
    return int(max(mcfg["min_component_area_px"], mcfg["min_component_area_frac"] * h * w))


def extract_components(labels: np.ndarray, specs: List[ComponentSpec], cfg: dict,
                       keep_masks: bool = True) -> MaskAnalysis:
    """Extract every JSON component from the label map.

    The retained region of a component is its largest connected component plus
    any other connected component at least ``secondary_fragment_ratio`` times as
    large (so a part split in two by an occluder is not truncated), while
    1-2 px anti-aliasing slivers are discarded.
    """
    if labels.ndim != 2:
        raise ValueError("labels must be a 2-D array")
    mcfg = cfg["mask"]
    bg = mcfg["background_value"]
    min_area = min_region_area(labels.shape, cfg)
    values, counts = np.unique(labels, return_counts=True)
    label_values = {int(v): int(c) for v, c in zip(values, counts)}
    json_values = {s.stencil_value for s in specs}

    comps: List[CadComponent] = []
    fragment_only: List[int] = []
    for spec in specs:
        comp = CadComponent(spec.name, spec.stencil_value, spec.json_index)
        count = label_values.get(spec.stencil_value, 0)
        comp.raw_pixel_count = count
        if spec.stencil_value == bg:
            comp.validity_reason = "Stencil value equals the background value"
            comps.append(comp)
            continue
        if count == 0:
            comp.validity_reason = "Stencil value not present in mask"
            comps.append(comp)
            continue

        binary = (labels == spec.stencil_value).astype(np.uint8)
        ys, xs = np.nonzero(binary)
        comp.raw_bbox = (int(xs.min()), int(ys.min()),
                         int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1))
        n, cc, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
        comp.n_fragments = n - 1
        areas = stats[1:, cv2.CC_STAT_AREA]
        largest = int(areas.max())
        if largest < min_area:
            comp.validity_reason = (f"Only scattered fragments ({n - 1} pieces, largest {largest}px "
                                    f"< {min_area}px): hidden/occluded in CAD view")
            fragment_only.append(spec.stencil_value)
            comps.append(comp)
            continue

        keep_ids = [i + 1 for i, a in enumerate(areas)
                    if a >= max(min_area * 0.25, mcfg["secondary_fragment_ratio"] * largest)]
        region = np.isin(cc, keep_ids)
        ys, xs = np.nonzero(region)
        comp.region_area = int(region.sum())
        comp.bbox = (int(xs.min()), int(ys.min()),
                     int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1))
        comp.centroid = (float(xs.mean()), float(ys.mean()))
        contours, _ = cv2.findContours(region.astype(np.uint8), cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_NONE)
        comp.contour = max(contours, key=cv2.contourArea)
        comp.valid = True
        dropped = comp.raw_pixel_count - comp.region_area
        comp.validity_reason = "Valid visible region" + (
            f" ({dropped} sliver px discarded)" if dropped else "")
        if keep_masks:
            comp.mask = region
        comps.append(comp)

    unused = sorted(v for v in json_values if label_values.get(v, 0) == 0 and v != bg)
    unexpected = sorted(v for v in label_values if v != bg and v not in json_values)
    return MaskAnalysis(comps, label_values, unused, unexpected, sorted(fragment_only),
                        min_area, labels.shape)


def component_crop(image: np.ndarray, comp: CadComponent, pad: int = 10) -> Optional[np.ndarray]:
    """Return a reference crop of ``image`` around a valid component (masked outside)."""
    if not comp.valid or comp.bbox is None or comp.mask is None:
        return None
    x, y, w, h = comp.bbox
    H, W = image.shape[:2]
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
    crop = image[y0:y1, x0:x1].copy()
    m = comp.mask[y0:y1, x0:x1]
    crop[~m] = (crop[~m] * 0.25).astype(crop.dtype)
    return crop


def mask_dataset_rows(analysis: MaskAnalysis) -> List[dict]:
    """Rows for the dataset inspection report."""
    rows = []
    for c in analysis.components:
        rows.append({
            "component_name": c.name,
            "stencil_value": c.stencil_value,
            "raw_pixel_count": c.raw_pixel_count,
            "n_fragments": c.n_fragments,
            "visible_region_area": c.region_area,
            "bbox_xywh": list(c.bbox) if c.bbox else None,
            "raw_bbox_xywh": list(c.raw_bbox) if c.raw_bbox else None,
            "centroid_xy": [round(c.centroid[0], 1), round(c.centroid[1], 1)] if c.centroid else None,
            "valid_mask_region": c.valid,
            "remarks": c.validity_reason,
        })
    return rows
