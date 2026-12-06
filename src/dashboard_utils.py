"""Dashboard processing functions, kept free of Streamlit so they can be unit-tested.

app.py only handles layout; every check and computation happens here.
"""
from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from . import visualization as viz
from .data_loader import InputValidationError, load_component_map, load_image, load_mask
from .inspection import InspectionResult, run_inspection
from .report_generator import csv_text, json_report, summary_markdown

IMAGE_TYPES = ["png", "webp", "jpg", "jpeg", "bmp", "tif", "tiff"]
MAX_UPLOAD_MB = 200


@dataclass
class InputCheck:
    ok: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    info: Dict[str, str] = field(default_factory=dict)
    previews: Dict[str, np.ndarray] = field(default_factory=dict)   # BGR


def _ext_ok(name: Optional[str], allowed: List[str]) -> bool:
    return bool(name) and Path(name).suffix.lower().lstrip(".") in allowed


def list_sample_datasets(base: Path) -> Dict[str, Dict]:
    """Discover dataset folders (FG_*, Mask_*, *.json, BG_*). Missing or empty base -> {}."""
    out: Dict[str, Dict] = {}
    if not base.is_dir():
        return out
    for folder in [base] + sorted(p for p in base.iterdir() if p.is_dir()):
        files = [p for p in folder.iterdir() if p.is_file()]
        cad = sorted(p for p in files if p.stem.upper().startswith("FG") and _ext_ok(p.name, IMAGE_TYPES))
        mask = sorted(p for p in files if p.stem.lower().startswith("mask") and _ext_ok(p.name, IMAGE_TYPES))
        js = sorted(p for p in files if p.suffix.lower() == ".json" and p.name != "visual_annotations.json")
        reals = sorted(p for p in files if p.stem.upper().startswith("BG") and _ext_ok(p.name, IMAGE_TYPES))
        if cad and mask and js and reals:
            out["Main dataset" if folder == base else folder.name] = {
                "cad": cad[0], "mask": mask[0], "json": js[0], "reals": reals}
    return out


def _thumb(img: np.ndarray, max_side: int = 900) -> np.ndarray:
    s = min(1.0, max_side / max(img.shape[:2]))
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else img


def check_inputs(cad: Optional[bytes], real: Optional[bytes], mask: Optional[bytes], js: Optional[bytes],
                 names: Dict[str, Optional[str]]) -> InputCheck:
    """Validate the four inputs before inspection and build previews.

    Checks: presence of all files, empty files, size limit, file-type extension,
    image decoding, JSON structure, mask encoding, mask vs CAD dimensions, and
    whether the mask contains any of the JSON stencil values."""
    chk = InputCheck(ok=False)
    data = {"cad": cad, "real": real, "mask": mask, "json": js}
    labels_for = {"cad": "CAD image", "real": "Real photograph", "mask": "Segmentation mask", "json": "JSON mapping"}
    for k, v in data.items():
        if v is None:
            chk.errors.append(f"{labels_for[k]}: file missing")
        elif len(v) == 0:
            chk.errors.append(f"{labels_for[k]}: file is empty")
        elif len(v) > MAX_UPLOAD_MB * 1024 * 1024:
            chk.errors.append(f"{labels_for[k]}: file exceeds {MAX_UPLOAD_MB} MB")
    for k in ("cad", "real", "mask"):
        if names.get(k) and not _ext_ok(names[k], IMAGE_TYPES):
            chk.errors.append(f"{labels_for[k]}: unsupported file type '{Path(names[k]).suffix}' "
                              f"(allowed: {', '.join(IMAGE_TYPES)})")
    if names.get("json") and Path(names["json"]).suffix.lower() != ".json":
        chk.errors.append(f"JSON mapping: unsupported file type '{Path(names['json']).suffix}'")
    if chk.errors:
        return chk

    imgs = {}
    for k in ("cad", "real"):
        try:
            imgs[k] = load_image(data[k])
            chk.previews[k] = _thumb(imgs[k])
            chk.info[k] = f"{imgs[k].shape[1]}x{imgs[k].shape[0]}"
        except InputValidationError as exc:
            chk.errors.append(f"{labels_for[k]}: {exc}")
    labels = None
    try:
        labels, dec = load_mask(data["mask"])
        chk.previews["mask"] = viz.mask_preview(labels)
        chk.info["mask"] = f"{labels.shape[1]}x{labels.shape[0]}, labels in {dec.channel_used} ({dec.encoding})"
    except InputValidationError as exc:
        chk.errors.append(f"{labels_for['mask']}: {exc}")
    specs = None
    try:
        specs, warns = load_component_map(data["json"], names.get("mask"))
        chk.warnings += warns
        chk.info["json"] = f"{len(specs)} components"
    except InputValidationError as exc:
        chk.errors.append(f"{labels_for['json']}: {exc}")

    if labels is not None and "cad" in imgs:
        hm, wm = labels.shape[:2]
        hc, wc = imgs["cad"].shape[:2]
        if (hm, wm) != (hc, wc):
            if abs(wm / hm - wc / hc) / (wc / hc) > 0.01:
                chk.errors.append(f"Mask dimensions {wm}x{hm} do not match the CAD image {wc}x{hc} "
                                  f"(different aspect ratio): the mask must come from the same CAD render")
            else:
                chk.warnings.append(f"Mask {wm}x{hm} and CAD {wc}x{hc} differ in resolution only; "
                                    f"the mask will be resampled")
    if labels is not None and specs is not None:
        present = set(np.unique(labels).tolist())
        hits = [s for s in specs if s.stencil_value in present]
        if not hits:
            chk.errors.append("None of the JSON stencil values occur in the mask: mask and JSON do not belong together")
        elif len(hits) < len(specs):
            chk.warnings.append(f"{len(specs) - len(hits)} JSON stencil values do not occur in the mask "
                                f"(reported as NOT_IN_MASK)")
    chk.ok = not chk.errors
    return chk


def run_dashboard_inspection(cad, real, mask, js, cfg: dict, names: Dict[str, Optional[str]]
                             ) -> Tuple[InspectionResult, Dict[str, np.ndarray]]:
    res = run_inspection(cad, real, mask, js, cfg, mask_filename=names.get("mask"),
                         cad_name=names.get("cad") or "CAD", real_name=names.get("real") or "REAL")
    return res, viz.render_all(res, cfg)


def flagged(result: InspectionResult) -> Dict[str, List[Dict]]:
    out = {"missing": [], "uncertain": [], "not_inspectable": []}
    for c in result.components:
        row = {"ID": c.component.stencil_value, "Component": c.component.name,
               "Score": c.confidence_score, "Visibility": c.visibility_status, "Reason": c.remarks}
        if c.detected_status == "ABSENT":
            out["missing"].append(row)
        elif c.detected_status == "UNCERTAIN":
            out["uncertain"].append(row)
        elif c.detected_status == "NOT_INSPECTED":
            out["not_inspectable"].append(row)
    return out


def build_downloads(result: InspectionResult, images: Dict[str, np.ndarray]) -> Dict[str, Tuple[str, bytes, str]]:
    """label -> (file name, bytes, mime type); includes a ZIP of everything."""
    stem = Path(result.real_name).stem
    d: Dict[str, Tuple[str, bytes, str]] = {
        "CSV report": (f"{stem}_component_inspection.csv", csv_text(result).encode("utf-8"), "text/csv"),
        "JSON report": (f"{stem}_component_inspection.json",
                        json.dumps(json_report(result), indent=2).encode("utf-8"), "application/json"),
        "Summary (.md)": (f"{stem}_inspection_summary.md", summary_markdown(result).encode("utf-8"), "text/markdown"),
    }
    for name, img in images.items():
        d[f"{name}.jpg"] = (f"{stem}_{name}.jpg", viz.encode_jpg(img), "image/jpeg")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for fname, data, _ in d.values():
            z.writestr(fname, data)
    d["Everything (.zip)"] = (f"{stem}_inspection_bundle.zip", buf.getvalue(), "application/zip")
    return d
