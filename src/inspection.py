"""End-to-end inspection pipeline (Problem Statement 1).

    load & validate -> mask/JSON component extraction -> preprocessing ->
    registration (validated) -> per-component evidence -> peer consistency ->
    decision -> result object (consumed by visualisation + reporting)
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np

from .component_detector import (FrameData, appearance_descriptor, build_frame,
                                  descriptor_similarity, measure_component)
from .data_loader import InputValidationError, Source, load_component_map, load_image, load_mask
from .geometry import transform_points
from .image_registration import RegistrationResult, register
from .mask_processor import CadComponent, MaskAnalysis, extract_components
from .preprocessing import normalized_gray, quality_checks, resize_keep_aspect, scale_factor, scale_matrix
from .presence_checker import (ABSENT, NOT_INSPECTED, PRESENT, UNCERTAIN, decide, peer_groups)

EXPECTED_VISIBLE = "EXPECTED_VISIBLE"
NOT_VISIBLE_IN_CAD = "NOT_VISIBLE_IN_CAD_VIEW"
NOT_IN_MASK = "NOT_IN_MASK"

# visibility_status values (separate from the presence decision)
VIS_VISIBLE = "VISIBLE"
VIS_LIMITED = "LIMITED_OBSERVABILITY"
VIS_OUT_OF_FRAME = "OUT_OF_REAL_FRAME"
VIS_HIDDEN_CAD = "NOT_VISIBLE_IN_CAD_VIEW"
VIS_NOT_IN_MASK = "NOT_IN_MASK"


@dataclass
class ComponentResult:
    component: CadComponent
    expected_status: str
    detected_status: str
    confidence_score: Optional[float]
    inspection_status: str
    cad_bbox: Optional[tuple]
    expected_real_bbox: Optional[tuple]   # projected CAD location (always available when inspected)
    real_bbox: Optional[tuple]            # only for PRESENT parts (never fabricated)
    remarks: str
    visibility_status: str = "VISIBLE"
    decided_by: str = ""
    evidence: Dict = field(default_factory=dict)
    evidence_obj: Optional[object] = field(default=None, repr=False)
    real_mask_work: Optional[np.ndarray] = field(default=None, repr=False)
    cad_mask_work: Optional[np.ndarray] = field(default=None, repr=False)


@dataclass
class InspectionResult:
    cad_name: str
    real_name: str
    components: List[ComponentResult]
    mask_analysis: MaskAnalysis
    registration: RegistrationResult
    json_warnings: List[str]
    mask_notes: List[str]
    quality_cad: Dict
    quality_real: Dict
    cad_work: np.ndarray = field(repr=False)
    real_work: np.ndarray = field(repr=False)
    H_work: np.ndarray = field(repr=False)
    cad_scale: float = 1.0
    real_scale: float = 1.0
    runtime_s: float = 0.0
    config: Dict = field(default_factory=dict, repr=False)

    @property
    def overall_status(self) -> str:
        st = [c.detected_status for c in self.components if c.expected_status == EXPECTED_VISIBLE]
        if not self.registration.reliable:
            return "REVIEW"
        if ABSENT in st:
            return "FAIL"
        if UNCERTAIN in st:
            return "REVIEW"
        return "PASS"

    def counts(self) -> Dict[str, int]:
        out = {"json_components": len(self.components),
               "inspected": 0, PRESENT: 0, ABSENT: 0, UNCERTAIN: 0, NOT_INSPECTED: 0}
        for c in self.components:
            out[c.detected_status] = out.get(c.detected_status, 0) + 1
            if c.expected_status == EXPECTED_VISIBLE:
                out["inspected"] += 1
        return out


def _hull(mask: np.ndarray) -> np.ndarray:
    """Filled convex hull of a binary mask (handles open, C-shaped visible regions)."""
    pts = cv2.findNonZero(mask.astype(np.uint8))
    out = np.zeros(mask.shape, np.uint8)
    if pts is not None:
        cv2.fillConvexPoly(out, cv2.convexHull(pts), 1)
    return out > 0


def _bbox_to_full(bb, s):
    if bb is None:
        return None
    x, y, w, h = bb
    return (int(round(x / s)), int(round(y / s)), int(round(w / s)), int(round(h / s)))


def run_inspection(cad_src: Source, real_src: Source, mask_src: Source, json_src: Source,
                   cfg: dict, mask_filename: Optional[str] = None,
                   cad_name: str = "CAD", real_name: str = "REAL") -> InspectionResult:
    """Run the full presence inspection. Raises InputValidationError on bad input."""
    t0 = time.time()
    cad = load_image(cad_src)
    real = load_image(real_src)
    labels, decoding = load_mask(mask_src)
    if mask_filename is None and isinstance(mask_src, (str, Path)):
        mask_filename = Path(mask_src).name
    specs, json_warnings = load_component_map(json_src, mask_filename)

    if labels.shape[:2] != cad.shape[:2]:
        # The mask lives in the CAD coordinate frame. A pure resolution difference
        # is resampled; a different aspect ratio means the files do not belong together.
        ar_m = labels.shape[1] / labels.shape[0]
        ar_c = cad.shape[1] / cad.shape[0]
        if abs(ar_m - ar_c) / ar_c > 0.01:
            raise InputValidationError(
                f"Mask size {labels.shape[1]}x{labels.shape[0]} is incompatible with CAD image "
                f"{cad.shape[1]}x{cad.shape[0]} (different aspect ratio)")
        json_warnings.append(f"Mask size {labels.shape[1]}x{labels.shape[0]} differs from CAD image "
                             f"{cad.shape[1]}x{cad.shape[0]}; mask resampled (nearest) to CAD size")
        labels = cv2.resize(labels.astype(np.float32), (cad.shape[1], cad.shape[0]),
                            interpolation=cv2.INTER_NEAREST).astype(np.int64)

    analysis = extract_components(labels, specs, cfg)
    valid = [c for c in analysis.components if c.valid]
    fg = np.zeros(labels.shape, bool)
    for c in valid:
        fg |= c.mask

    reg = register(cad, real, fg, cfg)

    L = cfg["processing"]["work_long_side"]
    sc, sr = scale_factor(cad.shape, L), scale_factor(real.shape, L)
    cad_w, real_w = resize_keep_aspect(cad, sc), resize_keep_aspect(real, sr)
    H_w = scale_matrix(sr, sr) @ reg.H @ np.linalg.inv(scale_matrix(sc, sc))

    fg_w = resize_keep_aspect(fg.astype(np.uint8), sc, nearest=True)
    roi_cad = cv2.dilate(fg_w, np.ones((15, 15), np.uint8)) > 0
    roi_real = cv2.warpPerspective(roi_cad.astype(np.uint8), H_w, (real_w.shape[1], real_w.shape[0])) > 0
    cadF: FrameData = build_frame(normalized_gray(cad_w, cfg), cfg, roi_cad)
    realF: FrameData = build_frame(normalized_gray(real_w, cfg), cfg, roi_real)
    cad_grad_in_real = cv2.warpPerspective(cadF.mag, H_w, (real_w.shape[1], real_w.shape[0]))

    # ---- evidence for each valid component ----
    evid, cad_masks_w, real_desc, cad_desc, areas, names = {}, {}, {}, {}, {}, {}
    for c in valid:
        cad_masks_w[c.stencil_value] = resize_keep_aspect(c.mask.astype(np.uint8), sc, nearest=True) > 0
    # depth order from mask topology: B lies in front of A if B is (mostly) enclosed by
    # A's convex hull but not vice versa (bolt inside its washer, everything inside the box)
    label_w = np.zeros(next(iter(cad_masks_w.values())).shape, np.int32) if cad_masks_w else None
    filled = {}
    for c in valid:
        label_w[cad_masks_w[c.stencil_value]] = c.stencil_value
        filled[c.stencil_value] = _hull(cad_masks_w[c.stencil_value])
    encloses = {c.stencil_value: set() for c in valid}
    for a in valid:
        for b in valid:
            if a is b:
                continue
            ma, mb = cad_masks_w[a.stencil_value], cad_masks_w[b.stencil_value]
            a_holds_b = mb.any() and (filled[a.stencil_value] & mb).sum() >= 0.7 * mb.sum()
            b_holds_a = ma.any() and (filled[b.stencil_value] & ma).sum() >= 0.7 * ma.sum()
            if a_holds_b and not b_holds_a:
                encloses[a.stencil_value].add(b.stencil_value)
    for c in valid:
        v = c.stencil_value
        m = cad_masks_w[v]
        behind = {a for a, inner in encloses.items() if v in inner}
        ev = measure_component(m, H_w, cadF, realF, cad_grad_in_real, cfg, fg_w > 0,
                               label_w=label_w, comp_id=v, behind_ids=behind,
                               encloses_others=bool(encloses[v]))
        evid[v] = ev
        names[v] = c.name
        areas[v] = float(c.region_area)
        cad_desc[v] = appearance_descriptor(cad_w, m)
        real_desc[v] = appearance_descriptor(real_w, ev.real_mask) if ev.real_mask is not None else None

    groups = peer_groups(names, areas, cad_desc, cfg)

    results: List[ComponentResult] = []
    for c in analysis.components:
        if not c.valid:
            exp = NOT_IN_MASK if c.raw_pixel_count == 0 else NOT_VISIBLE_IN_CAD
            why = ("JSON entry has no pixels in the mask: no geometry available" if exp == NOT_IN_MASK else
                   c.validity_reason + "; the part is hidden in this CAD view, so it cannot be verified from "
                   "this camera angle (another view is required)")
            results.append(ComponentResult(
                c, exp, NOT_INSPECTED, None, "NOT_INSPECTED", c.raw_bbox, None, None, why,
                visibility_status=VIS_NOT_IN_MASK if exp == NOT_IN_MASK else VIS_HIDDEN_CAD))
            continue
        ev = evid[c.stencil_value]
        anchor_bs = cfg["presence"]["peer"]["anchor_min_boundary_support"]
        peers = [p for p in groups.get(c.stencil_value, [])
                 if real_desc.get(p) is not None and evid[p].boundary_support is not None
                 and evid[p].boundary_support >= anchor_bs]
        peer_sim = None
        if (len(peers) >= cfg["presence"]["peer"]["min_peers"]
                and real_desc.get(c.stencil_value) is not None):
            peer_sim = max(descriptor_similarity(real_desc[c.stencil_value], real_desc[p]) for p in peers)
        dec = decide(ev, peer_sim, [names[p] for p in peers], reg.reliable, cfg)

        proj = transform_points(np.array([[c.bbox[0], c.bbox[1]], [c.bbox[0] + c.bbox[2], c.bbox[1]],
                                          [c.bbox[0] + c.bbox[2], c.bbox[1] + c.bbox[3]],
                                          [c.bbox[0], c.bbox[1] + c.bbox[3]]], float), reg.H)
        x0, y0 = proj.min(axis=0)
        x1, y1 = proj.max(axis=0)
        expected_bb = (int(round(x0)), int(round(y0)), int(round(x1 - x0)), int(round(y1 - y0)))
        real_bb = _bbox_to_full(ev.real_bbox_work, sr) if dec.status == PRESENT else None
        insp = {PRESENT: "PASS", ABSENT: "FAIL_MISSING", UNCERTAIN: "REVIEW"}[dec.status]
        evidence = ev.as_dict()
        rnd = lambda v: None if v is None else round(float(v), 4)
        evidence.update({"geometric_base": rnd(dec.geometric_base), "geometric_score": rnd(dec.geometric_score),
                         "peer_similarity": rnd(dec.peer_similarity),
                         "peer_factor": round(dec.peer_factor, 4), "peers": dec.peers,
                         "decided_by": dec.decided_by})
        vis = {"GOOD": VIS_VISIBLE, "LIMITED": VIS_LIMITED, "OUT_OF_FRAME": VIS_OUT_OF_FRAME}[ev.observability]
        results.append(ComponentResult(
            c, EXPECTED_VISIBLE, dec.status,
            None if dec.score is None else round(float(dec.score), 4),
            insp, c.bbox, expected_bb, real_bb,
            "; ".join(dec.remarks) if dec.remarks else "Consistent evidence",
            vis, dec.decided_by, evidence, ev, ev.real_mask, cad_masks_w[c.stencil_value]))

    return InspectionResult(
        cad_name, real_name, results, analysis, reg, json_warnings, decoding.notes,
        quality_checks(cad), quality_checks(real), cad_w, real_w, H_w, sc, sr,
        round(time.time() - t0, 2), cfg)
