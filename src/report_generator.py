"""CSV / JSON / Markdown reports.

Per inspection (one photo):   inspection_rows, csv_text, json_report, summary_markdown
Batch (all photos):           write_batch_reports -> component_inspection.csv/json,
                              inspection_summary.md, component_visibility_audit.csv,
                              registration_report.json
Dataset audit:                dataset_report, dataset_report_markdown
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .data_loader import image_format, load_image
from .mask_processor import mask_dataset_rows

EVIDENCE_NOTE = ("confidence_score is a heuristic evidence score in [0,1] (geometric evidence x sibling factor); "
                 "it is NOT a calibrated probability.")

REPORT_COLUMNS = [
    "component_id", "component_name", "stencil_value", "cad_mask_valid", "visibility_status",
    "expected_status", "detected_status", "confidence_score", "cad_bbox", "real_bbox", "expected_real_bbox",
    "inspection_status", "decided_by", "remarks",
    "boundary_support", "outline_points_used", "outline_points_total", "shape_factor", "concentric_ratio",
    "cad_concentric_ratio", "local_contrast", "structure_ncc", "peer_similarity", "peer_factor",
    "geometric_score"]

VISIBILITY_COLUMNS = ["dataset", "image", "component_id", "component_name", "raw_pixel_count", "n_fragments",
                      "visible_region_area", "cad_bbox", "cad_mask_valid", "visibility_status",
                      "outline_points_used", "outline_points_total", "detected_status", "reason"]


def _bbox_str(bb) -> str:
    return "" if bb is None else "x={},y={},w={},h={}".format(*bb)


def inspection_rows(result) -> List[Dict]:
    rows = []
    for c in result.components:
        e = c.evidence or {}
        rows.append({
            "component_id": c.component.stencil_value,
            "component_name": c.component.name,
            "stencil_value": c.component.stencil_value,
            "cad_mask_valid": c.component.valid,
            "visibility_status": c.visibility_status,
            "expected_status": c.expected_status,
            "detected_status": c.detected_status,
            "confidence_score": c.confidence_score,
            "cad_bbox": list(c.cad_bbox) if c.cad_bbox else None,
            "real_bbox": list(c.real_bbox) if c.real_bbox else None,
            "expected_real_bbox": list(c.expected_real_bbox) if c.expected_real_bbox else None,
            "inspection_status": c.inspection_status,
            "decided_by": c.decided_by,
            "remarks": c.remarks,
            **{k: e.get(k) for k in ("boundary_support", "outline_points_used", "outline_points_total",
                                     "shape_factor", "concentric_ratio", "cad_concentric_ratio",
                                     "local_contrast", "structure_ncc", "peer_similarity", "peer_factor",
                                     "geometric_score")},
        })
    return rows


def _write_csv(rows: Sequence[Dict], columns: List[str]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        r = dict(r)
        for k in ("cad_bbox", "real_bbox", "expected_real_bbox"):
            if k in r and isinstance(r[k], (list, tuple)):
                r[k] = _bbox_str(r[k])
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in columns})
    return buf.getvalue()


def csv_text(result) -> str:
    return _write_csv(inspection_rows(result), REPORT_COLUMNS)


def summary_dict(result) -> Dict:
    k = result.counts()
    reg = result.registration
    return {
        "cad_image": result.cad_name,
        "real_image": result.real_name,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_status": result.overall_status,
        "total_json_components": k["json_components"],
        "inspectable_components": k["inspected"],
        "non_inspectable_components": k["NOT_INSPECTED"],
        "present": k["PRESENT"], "absent": k["ABSENT"], "uncertain": k["UNCERTAIN"],
        "registration": {"method": reg.method, "alignment_score": round(reg.score, 4),
                         "displaced_baseline_score": round(reg.shifted_baseline_score, 4),
                         "reliable": reg.reliable},
        "missing_components": [c.component.name for c in result.components if c.detected_status == "ABSENT"],
        "uncertain_components": [{"name": c.component.name, "reason": c.remarks}
                                 for c in result.components if c.detected_status == "UNCERTAIN"],
        "not_inspectable_components": [{"name": c.component.name, "visibility": c.visibility_status}
                                       for c in result.components if c.detected_status == "NOT_INSPECTED"],
        "unused_json_stencil_values": result.mask_analysis.unused_json_values,
        "unexpected_mask_values": result.mask_analysis.unexpected_mask_values,
        "runtime_s": result.runtime_s,
        "score_note": EVIDENCE_NOTE,
    }


def json_report(result) -> Dict:
    p = result.config["presence"]
    return {
        "summary": summary_dict(result),
        "registration": result.registration.to_dict(),
        "input_quality": {"cad": result.quality_cad, "real": result.quality_real},
        "warnings": result.json_warnings + result.mask_notes,
        "thresholds": {k: p[k] for k in ("present_threshold", "absent_threshold",
                                         "min_boundary_support_for_present", "min_shape_factor_for_present",
                                         "weights")},
        "components": [dict(r, evidence=c.evidence) for r, c in zip(inspection_rows(result), result.components)],
    }


def summary_markdown(result) -> str:
    s = summary_dict(result)
    reg = s["registration"]
    L = [f"# Inspection summary: {result.real_name}", "",
         f"- CAD reference: `{result.cad_name}`",
         f"- **Overall result: {s['overall_status']}**",
         f"- JSON components: {s['total_json_components']} | inspectable: {s['inspectable_components']} | "
         f"not inspectable: {s['non_inspectable_components']}",
         f"- PRESENT {s['present']} | ABSENT {s['absent']} | UNCERTAIN {s['uncertain']}",
         f"- Registration: {reg['method']}, alignment {reg['alignment_score']:.3f} vs displaced baseline "
         f"{reg['displaced_baseline_score']:.3f} -> {'validated' if reg['reliable'] else 'UNRELIABLE'}", ""]
    if s["missing_components"]:
        L += ["## Missing (ABSENT)", ""] + [f"- {n}" for n in s["missing_components"]] + [""]
    if s["uncertain_components"]:
        L += ["## Uncertain (manual review) and why", ""] + \
             [f"- **{u['name']}**: {u['reason']}" for u in s["uncertain_components"]] + [""]
    L += ["## Components", "", "| ID | Component | Visibility | Status | Score | Outline | Shape | Sibling |",
          "|---|---|---|---|---|---|---|---|"]
    f = lambda v: "" if v is None else f"{v:.2f}"
    for c in result.components:
        e = c.evidence or {}
        L.append(f"| {c.component.stencil_value} | {c.component.name} | {c.visibility_status} | "
                 f"{c.detected_status} | {f(c.confidence_score)} | {f(e.get('boundary_support'))} | "
                 f"{f(e.get('shape_factor'))} | {f(e.get('peer_similarity'))} |")
    L += ["", f"_{EVIDENCE_NOTE}_", ""]
    return "\n".join(L)


def write_reports(result, out_dir: Path, stem: str) -> Dict[str, Path]:
    """Per-image reports."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {"csv": out_dir / f"{stem}_report.csv", "json": out_dir / f"{stem}_report.json",
             "summary": out_dir / f"{stem}_summary.md"}
    paths["csv"].write_text(csv_text(result), encoding="utf-8")
    paths["json"].write_text(json.dumps(json_report(result), indent=2), encoding="utf-8")
    paths["summary"].write_text(summary_markdown(result), encoding="utf-8")
    return paths


# --------------------------------------------------------------------------- #
# Batch (all photos) reports
# --------------------------------------------------------------------------- #
def visibility_rows(result, dataset: str) -> List[Dict]:
    rows = []
    for c in result.components:
        comp = c.component
        e = c.evidence or {}
        rows.append({"dataset": dataset, "image": result.real_name, "component_id": comp.stencil_value,
                     "component_name": comp.name, "raw_pixel_count": comp.raw_pixel_count,
                     "n_fragments": comp.n_fragments, "visible_region_area": comp.region_area,
                     "cad_bbox": list(comp.bbox) if comp.bbox else None, "cad_mask_valid": comp.valid,
                     "visibility_status": c.visibility_status,
                     "outline_points_used": e.get("outline_points_used"),
                     "outline_points_total": e.get("outline_points_total"),
                     "detected_status": c.detected_status,
                     "reason": comp.validity_reason if not comp.valid else (
                         "inspectable" if c.visibility_status == "VISIBLE" else c.remarks)})
    return rows


def write_batch_reports(items: List[Tuple[str, object]], out_dir: Path) -> Dict[str, Path]:
    """items: list of (dataset_tag, InspectionResult)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, vis, regs, summaries = [], [], [], []
    for ds, res in items:
        for r in inspection_rows(res):
            rows.append({"dataset": ds, "image": res.real_name, **r})
        vis += visibility_rows(res, ds)
        regs.append({"dataset": ds, "image": res.real_name, **res.registration.to_dict()})
        summaries.append((ds, res))
    paths = {
        "component_inspection_csv": out_dir / "component_inspection.csv",
        "component_inspection_json": out_dir / "component_inspection.json",
        "inspection_summary_md": out_dir / "inspection_summary.md",
        "component_visibility_audit_csv": out_dir / "component_visibility_audit.csv",
        "registration_report_json": out_dir / "registration_report.json",
    }
    paths["component_inspection_csv"].write_text(_write_csv(rows, ["dataset", "image"] + REPORT_COLUMNS),
                                                 encoding="utf-8")
    paths["component_inspection_json"].write_text(json.dumps({
        "score_note": EVIDENCE_NOTE,
        "inspections": [{"dataset": ds, **json_report(res)} for ds, res in items]}, indent=2), encoding="utf-8")
    paths["component_visibility_audit_csv"].write_text(_write_csv(vis, VISIBILITY_COLUMNS), encoding="utf-8")
    paths["registration_report_json"].write_text(json.dumps({
        "metric": ("alignment score = fraction of CAD component-outline points with an orientation-consistent "
                   "photo edge within tolerance; reliability requires score >= min_alignment_score and a margin "
                   "> 0.1 over the WORST-CASE (maximum) score of the same transform displaced by 3x tolerance in "
                   "8 directions (4 axis-aligned + 4 diagonal)"),
        "registrations": regs}, indent=2), encoding="utf-8")

    L = ["# Inspection summary (all photographs)", "",
         f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}. {EVIDENCE_NOTE}", "",
         "| Dataset | Photo | Overall | JSON parts | Inspectable | Not inspectable | PRESENT | ABSENT | UNCERTAIN | "
         "Registration |", "|---|---|---|---|---|---|---|---|---|---|"]
    for ds, res in summaries:
        k = res.counts()
        reg = res.registration
        L.append(f"| {ds} | {res.real_name} | **{res.overall_status}** | {k['json_components']} | {k['inspected']} | "
                 f"{k['NOT_INSPECTED']} | {k['PRESENT']} | {k['ABSENT']} | {k['UNCERTAIN']} | {reg.method} "
                 f"{reg.score:.3f} vs {reg.shifted_baseline_score:.3f} ({'ok' if reg.reliable else 'UNRELIABLE'}) |")
    for ds, res in summaries:
        flagged = [c for c in res.components if c.detected_status in ("ABSENT", "UNCERTAIN")]
        L += ["", f"## {ds} / {res.real_name}: {res.overall_status}", ""]
        if not flagged:
            L.append("- All inspectable components PRESENT.")
        for c in flagged:
            L.append(f"- **{c.detected_status}** #{c.component.stencil_value} {c.component.name} "
                     f"(score {c.confidence_score:.2f}, decided by {c.decided_by}): {c.remarks}")
    L += ["", "Per-component evidence: `component_inspection.csv`. Visibility of all JSON entries: "
              "`component_visibility_audit.csv`. Alignment metrics: `registration_report.json`.", ""]
    paths["inspection_summary_md"].write_text("\n".join(L), encoding="utf-8")
    return paths


# --------------------------------------------------------------------------- #
# Dataset inspection report
# --------------------------------------------------------------------------- #
def dataset_report(files: Dict[str, Path], analysis, decoding, specs, json_warnings: List[str],
                   extra_notes: Optional[List[str]] = None) -> Dict:
    file_rows = []
    for role, p in files.items():
        info = {"role": role, "filename": p.name,
                "format": image_format(p) if p.suffix.lower() != ".json" else "JSON",
                "size_bytes": p.stat().st_size}
        if p.suffix.lower() != ".json":
            if role == "mask":
                info.update({"width": decoding.raw_shape[1], "height": decoding.raw_shape[0],
                             "channels": decoding.raw_shape[2] if len(decoding.raw_shape) == 3 else 1})
            else:
                im = load_image(p)
                info.update({"width": im.shape[1], "height": im.shape[0]})
        file_rows.append(info)
    inconsistencies = list(json_warnings)
    sizes = {(r["width"], r["height"]) for r in file_rows if "width" in r}
    if len(sizes) > 1:
        inconsistencies.append(f"Images have different resolutions: {sorted(sizes)}")
    if analysis.unused_json_values:
        inconsistencies.append(f"JSON stencil values with no mask pixels: {analysis.unused_json_values}")
    if analysis.unexpected_mask_values:
        inconsistencies.append(f"Mask values not described in JSON: {analysis.unexpected_mask_values}")
    if analysis.fragment_only_values:
        inconsistencies.append("Stencil values present only as anti-aliasing slivers (part hidden in CAD view): "
                               f"{analysis.fragment_only_values}")
    inconsistencies += list(extra_notes or [])
    return {
        "files": file_rows,
        "mask_decoding": {"raw_shape": list(decoding.raw_shape), "dtype": decoding.raw_dtype,
                          "encoding": decoding.encoding, "label_channel": decoding.channel_used,
                          "notes": decoding.notes},
        "mask_unique_values_including_background": len(analysis.label_values),
        "mask_unique_component_values": len([v for v in analysis.label_values if v != 0]),
        "mask_value_pixel_counts": {str(k): v for k, v in sorted(analysis.label_values.items())},
        "json_entries": len(specs),
        "valid_components": sum(c.valid for c in analysis.components),
        "min_region_area_px": analysis.min_area_px,
        "components": mask_dataset_rows(analysis),
        "inconsistencies": inconsistencies,
    }


def dataset_report_markdown(rep: Dict, title: str) -> str:
    L = [f"# Dataset inspection report: {title}", "", "## Files", "",
         "| Role | Filename | Format | Width | Height | Bytes |", "|---|---|---|---|---|---|"]
    for f in rep["files"]:
        L.append(f"| {f['role']} | {f['filename']} | {f['format']} | {f.get('width', '')} | "
                 f"{f.get('height', '')} | {f['size_bytes']} |")
    md = rep["mask_decoding"]
    L += ["", "## Mask", "",
          f"- Raw array: shape {md['raw_shape']}, dtype {md['dtype']}; encoding `{md['encoding']}` "
          f"(labels in channel {md['label_channel']})"] + [f"- {n}" for n in md["notes"]] + [
          f"- Unique mask values: {rep['mask_unique_values_including_background']} incl. background "
          f"({rep['mask_unique_component_values']} component values)",
          f"- JSON entries: {rep['json_entries']}; components with a valid visible region: {rep['valid_components']}",
          f"- Minimum region area for validity: {rep['min_region_area_px']} px", "",
          "## Components", "",
          "| Stencil | Name | Raw px | Fragments | Visible area | BBox (x,y,w,h) | Valid | Remarks |",
          "|---|---|---|---|---|---|---|---|"]
    for c in rep["components"]:
        bb = c["bbox_xywh"] or c["raw_bbox_xywh"]
        L.append(f"| {c['stencil_value']} | {c['component_name']} | {c['raw_pixel_count']} | {c['n_fragments']} | "
                 f"{c['visible_region_area']} | {'' if bb is None else ','.join(map(str, bb))} | "
                 f"{'yes' if c['valid_mask_region'] else 'no'} | {c['remarks']} |")
    L += ["", "_BBox: visible region for valid components; bounding box of all stray pixels otherwise._",
          "", "## Dataset inconsistencies", ""] + [f"- {i}" for i in rep["inconsistencies"]] + [""]
    return "\n".join(L)
