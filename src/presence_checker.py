"""Evidence fusion and PRESENT / ABSENT / UNCERTAIN decisions.

Scores (all heuristic evidence scores in [0, 1], NOT calibrated probabilities)
-----------------------------------------------------------------------------
    geometric_base  = weighted mean of available cues
                      (boundary_support, local_contrast, structure_ncc / ncc_full_credit)
    geometric_score = geometric_base * shape_factor        (shape_factor: concentric/hole test)
    evidence_score  = geometric_score * peer_factor        (reported as confidence_score)

Decision rules
--------------
* PRESENT  requires geometric confirmation: geometric_score >= present_threshold,
           boundary_support >= min_boundary_support_for_present and no hole signature.
           If sibling appearance strongly contradicts (peer_factor < peer_conflict_factor)
           the part is UNCERTAIN instead: appearance alone never overrules geometry.
* ABSENT   if geometric_score <= absent_threshold (geometry alone), or if geometry did
           not confirm the part AND sibling inconsistency brings evidence_score to
           <= absent_threshold (sibling consistency is supporting evidence only).
* UNCERTAIN otherwise, with an explicit reason.
* A part with LIMITED observability (mostly occluded in the CAD view) or outside the
  photo is never ABSENT; it becomes UNCERTAIN with a request for another view.
* Unreliable registration turns every decision into UNCERTAIN.

``peer_factor`` comes from the appearance similarity to *anchor siblings*: other
instances of the same part type (same JSON name stem) with similar CAD size and
appearance whose own outline is strongly confirmed, so missing parts cannot
vouch for each other.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

from .component_detector import ComponentEvidence, descriptor_similarity

PRESENT, ABSENT, UNCERTAIN = "PRESENT", "ABSENT", "UNCERTAIN"
NOT_INSPECTED = "NOT_INSPECTED"


def type_stem(name: str) -> str:
    """Part-type stem: trailing instance index removed ('M8_nuts_3' -> 'm8_nuts')."""
    return re.sub(r"[\s_\-\.]*\d+$", "", name.strip()).lower()


@dataclass
class PresenceDecision:
    status: str
    score: Optional[float]
    geometric_base: Optional[float] = None
    geometric_score: Optional[float] = None
    peer_similarity: Optional[float] = None
    peer_factor: float = 1.0
    peers: List[str] = field(default_factory=list)
    decided_by: str = ""
    remarks: List[str] = field(default_factory=list)


def peer_groups(names: Dict[int, str], areas: Dict[int, float], cad_desc: Dict[int, Optional[np.ndarray]],
                cfg: dict) -> Dict[int, List[int]]:
    """For each component, comparable siblings (same type stem, similar CAD area
    and CAD appearance)."""
    pc = cfg["presence"]["peer"]
    out: Dict[int, List[int]] = {}
    for a in names:
        peers = []
        for b in names:
            if a == b or type_stem(names[a]) != type_stem(names[b]):
                continue
            if cad_desc.get(a) is None or cad_desc.get(b) is None:
                continue
            ratio = max(areas[a], areas[b]) / max(1.0, min(areas[a], areas[b]))
            if ratio > pc["area_ratio_max"]:
                continue
            if descriptor_similarity(cad_desc[a], cad_desc[b]) < pc["cad_similarity_min"]:
                continue
            peers.append(b)
        out[a] = peers
    return out


def decide(ev: ComponentEvidence, peer_sim: Optional[float], peer_names: List[str],
           registration_reliable: bool, cfg: dict) -> PresenceDecision:
    p = cfg["presence"]
    w = p["weights"]
    remarks = list(ev.notes)

    if ev.real_mask is None:
        return PresenceDecision(UNCERTAIN, None, decided_by="not observable",
                                remarks=remarks + ["Expected location not inspectable in the photo"])

    cues, weights = [], []
    if ev.boundary_support is not None:
        cues.append(ev.boundary_support); weights.append(w["boundary_support"])
    if ev.local_contrast is not None:
        cues.append(ev.local_contrast); weights.append(w["local_contrast"])
    if ev.structure_ncc is not None:
        cues.append(float(np.clip(ev.structure_ncc / p["ncc_full_credit"], 0, 1)))
        weights.append(w["structure_ncc"])
    if not cues:
        return PresenceDecision(UNCERTAIN, None, decided_by="no evidence", remarks=remarks + ["No usable evidence"])
    base = float(np.dot(cues, weights) / sum(weights))
    geo = base * ev.shape_factor

    factor = 1.0
    pc = p["peer"]
    if pc["enabled"] and peer_sim is not None:
        t = (peer_sim - pc["similarity_low"]) / (pc["similarity_high"] - pc["similarity_low"])
        factor = float(pc["min_factor"] + (1 - pc["min_factor"]) * np.clip(t, 0, 1))
    score = geo * factor

    bs = ev.boundary_support
    bs_ok = bs is not None and bs >= p["min_boundary_support_for_present"]
    shape_ok = ev.shape_factor >= p["min_shape_factor_for_present"]
    present_geo = geo >= p["present_threshold"] and bs_ok and shape_ok

    if present_geo:
        if factor < p["peer"]["peer_conflict_factor"]:
            status, by = UNCERTAIN, "geometry vs appearance conflict"
            remarks.append(f"Outline confirmed (support {bs:.2f}) but appearance differs strongly from "
                           f"sibling parts (similarity {peer_sim:.2f}): manual review")
        else:
            status, by = PRESENT, "geometry"
    elif geo <= p["absent_threshold"]:
        status, by = ABSENT, "geometry"
        if bs is not None and bs < 0.5:
            remarks.append(f"Expected outline not found in photo (support {bs:.2f})")
    elif score <= p["absent_threshold"]:
        status, by = ABSENT, "geometry unconfirmed + sibling appearance"
        remarks.append(f"Outline not confirmed (support {bs:.2f}) and appearance differs from confirmed "
                       f"sibling parts (similarity {peer_sim:.2f})")
    else:
        status, by = UNCERTAIN, "insufficient evidence"
        why = []
        if not bs_ok:
            why.append(f"outline only partially found (support {bs:.2f} < "
                       f"{p['min_boundary_support_for_present']})")
        if not shape_ok:
            why.append("hole-like concentric edge pattern")
        if geo < p["present_threshold"]:
            why.append(f"geometric score {geo:.2f} between thresholds")
        remarks.append("Uncertain: " + "; ".join(why or ["evidence between thresholds"]))

    if factor < 0.95 and status != ABSENT and peer_sim is not None and "sibling" not in " ".join(remarks):
        remarks.append(f"Appearance differs somewhat from sibling parts (similarity {peer_sim:.2f})")
    if status == ABSENT and ev.observability != "GOOD":
        status, by = UNCERTAIN, "limited observability"
        remarks.append("Would be ABSENT, but the part is mostly occluded in this view: never reported missing "
                       "without a clear view; another camera angle is required")
    if not registration_reliable and status != UNCERTAIN:
        remarks.append(f"Would be {status} but registration is unreliable")
        status, by = UNCERTAIN, "registration unreliable"
    return PresenceDecision(status, score, base, geo, peer_sim, factor, peer_names, by, remarks)
