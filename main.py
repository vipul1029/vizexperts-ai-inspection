"""Command-line entry point.

Batch mode (default) - inspects every real photo in every dataset folder:
    python main.py
    python main.py --dataset dataset --dataset dataset/TestCase2

Single inspection:
    python main.py --cad dataset/FG_00.png --real dataset/BG_00_TestImage.png ^
                   --mask dataset/Mask_00_00.bmp --json dataset/0000.json

Exit codes: 0 = batch finished / single PASS, 1 = single FAIL or REVIEW, 2 = invalid input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

from src import visualization as viz
from src.config import PROJECT_ROOT, load_config
from src.data_loader import InputValidationError, load_component_map, load_mask
from src.inspection import EXPECTED_VISIBLE, InspectionResult, run_inspection
from src.mask_processor import extract_components
from src.report_generator import (dataset_report, dataset_report_markdown, summary_dict, write_batch_reports,
                                  write_reports)

IMG_EXT = (".png", ".webp", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")

# view name -> output sub-folder
VIEW_DIRS = {"cad_annotated": "cad", "real_inspection": "real", "missing_components": "real",
             "side_by_side": "comparisons", "registration_check": "comparisons",
             "evidence_gallery": "evidence", "component_summary": "evidence", "visibility_report": "evidence"}


def find_dataset_files(folder: Path) -> Dict[str, object]:
    """Locate CAD image (FG_*), mask (Mask_*), JSON map and real photos (BG_*) by name pattern."""
    if not folder.is_dir():
        raise InputValidationError(f"Dataset folder not found: {folder}")
    files = [p for p in folder.iterdir() if p.is_file()]

    def pick(pred, what):
        c = sorted(p for p in files if pred(p))
        if not c:
            raise InputValidationError(f"No {what} found in {folder}")
        return c[0]
    cad = pick(lambda p: p.stem.upper().startswith("FG") and p.suffix.lower() in IMG_EXT, "CAD image (FG_*)")
    mask = pick(lambda p: p.stem.lower().startswith("mask") and p.suffix.lower() in IMG_EXT, "mask (Mask_*)")
    js = pick(lambda p: p.suffix.lower() == ".json" and p.name != "visual_annotations.json", "JSON mapping")
    reals = sorted(p for p in files if p.stem.upper().startswith("BG") and p.suffix.lower() in IMG_EXT)
    if not reals:
        raise InputValidationError(f"No real photographs (BG_*) found in {folder}")
    return {"cad": cad, "mask": mask, "json": js, "reals": reals}


def dataset_tag(folder: Path) -> str:
    try:
        rel = folder.resolve().relative_to((PROJECT_ROOT / "dataset").resolve())
        return "main" if str(rel) == "." else str(rel).replace("/", "_").replace("\\", "_")
    except ValueError:
        return folder.name


def save_outputs(res: InspectionResult, cfg: dict, out: Path, stem: str, cad_stem: Optional[str]) -> Dict[str, str]:
    paths = {}
    for name, img in viz.render_all(res, cfg).items():
        if name == "cad_annotated":
            if cad_stem is None:
                continue
            p = out / "cad" / f"{cad_stem}_cad_annotated.jpg"
        else:
            p = out / VIEW_DIRS[name] / f"{stem}_{name}.jpg"
        p.parent.mkdir(parents=True, exist_ok=True)
        viz.save_image(p, img)
        paths[name] = _rel(p)
    for k, p in write_reports(res, out / "reports" / "per_image", stem).items():
        paths[k] = _rel(p)
    return paths


def _rel(p: Path) -> str:
    """Project-relative path for reports (absolute if outside the project)."""
    try:
        return Path(p).resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(p)


def write_dataset_report(folder: Path, files: Dict, cfg: dict, out: Path) -> Dict:
    labels, decoding = load_mask(files["mask"])
    specs, warns = load_component_map(files["json"], files["mask"].name)
    analysis = extract_components(labels, specs, cfg, keep_masks=False)
    named = {"cad": files["cad"], "mask": files["mask"], "json": files["json"]}
    for r in files["reals"]:
        named[f"real:{r.stem}"] = r
    notes = []
    if not any(p.suffix.lower() == ".webp" for p in named.values()):
        notes.append("Assignment text lists .webp files; the supplied images are PNG (handled transparently).")
    rep = dataset_report(named, analysis, decoding, specs, warns, notes)
    tag = dataset_tag(folder)
    d = out / "reports"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"dataset_inspection_report_{tag}.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    (d / f"dataset_inspection_report_{tag}.md").write_text(dataset_report_markdown(rep, f"dataset ({tag})"),
                                                           encoding="utf-8")
    return rep


# --------------------------------------------------------------------------- #
def validate_against_annotations(results: List[tuple], ann_path: Path) -> Dict:
    """Compare outputs with the developer's visual annotations (NOT ground truth)."""
    ann = json.loads(ann_path.read_text(encoding="utf-8")) if ann_path.is_file() else {}
    per_image = []
    totals = {"agree": 0, "uncertain": 0, "missed_defect": 0, "false_alarm": 0, "unlabelled": 0}
    for ds_key, real_stem, res in results:
        a = ann.get(ds_key, {}).get(real_stem)
        rec = {"dataset": ds_key, "image": real_stem, "overall_status": res.overall_status,
               "agree": [], "uncertain": [], "missed_defect": [], "false_alarm": []}
        for c in res.components:
            if c.expected_status != EXPECTED_VISIBLE:
                continue
            if a is None:
                totals["unlabelled"] += 1
                continue
            truth = "absent" if c.component.name in a.get("absent", []) else a.get("default", "present")
            st = c.detected_status
            if st == "UNCERTAIN":
                key = "uncertain"
            elif (st == "PRESENT") == (truth == "present"):
                key = "agree"
            elif truth == "absent":
                key = "missed_defect"
            else:
                key = "false_alarm"
            rec[key].append(f"#{c.component.stencil_value} {c.component.name} (visual: {truth}, system: {st})")
            totals[key] += 1
        per_image.append(rec)
    return {"source": ann_path.name, "note": ann.get("_source", ""), "totals": totals, "images": per_image}


def validation_markdown(val: Dict, reg_rows: List[Dict], test_summary: Optional[str]) -> str:
    t = val["totals"]
    n = t["agree"] + t["uncertain"] + t["missed_defect"] + t["false_alarm"]
    L = ["# Validation summary", "",
         "This document separates three different kinds of evidence. They must not be confused.", "",
         "## A. Automated software tests", "",
         f"- {test_summary}" if test_summary else
         "- Run `python -m pytest -q tests`; the result of the last run is in `outputs/test_results/pytest_results.txt`.",
         "", "## B. Visual engineering validation", "",
         "Every generated image in `outputs/` was opened and checked against the photographs. The table compares "
         "system decisions with the developer's **visual labels** (`dataset/visual_annotations.json`). These "
         "labels are not supplier ground truth.", "",
         "### Registration", "",
         "| Dataset | Photo | Method | Alignment score | Displaced baseline | Status |", "|---|---|---|---|---|---|"]
    for r in reg_rows:
        L.append(f"| {r['dataset']} | {r['image']} | {r['method']} | {r['score']:.3f} | {r['baseline']:.3f} | "
                 f"{'validated' if r['reliable'] else 'UNRELIABLE'} |")
    L += ["", "### Component decisions vs visual labels", "",
          f"- Inspectable component decisions: {n}",
          f"- Agree with visual label: {t['agree']}",
          f"- UNCERTAIN (deferred to manual review; never counted as absent): {t['uncertain']}",
          f"- Missed defects (system PRESENT, visually absent): {t['missed_defect']}",
          f"- False alarms (system ABSENT, visually present): {t['false_alarm']}", ""]
    for img in val["images"]:
        L.append(f"#### {img['dataset']} / {img['image']} -> {img['overall_status']}")
        for k in ("missed_defect", "false_alarm", "uncertain"):
            for item in img[k]:
                L.append(f"- **{k}**: {item}")
        for item in [x for x in img["agree"] if "system: ABSENT" in x]:
            L.append(f"- correctly flagged missing: {item}")
        L.append(f"- {len(img['agree'])} decisions agree with the visual label")
        L.append("")
    L += ["## C. Detection accuracy", "",
          "**Not established.** No independent ground-truth labels were supplied, and 5 photographs of 2 "
          "assemblies (64 component decisions, 5 visually missing parts) are far too few to estimate "
          "precision, recall or accuracy. The decision thresholds in `config/inspection_config.json` were chosen "
          "while inspecting these same photographs, so section B is a consistency check, not an unbiased test.", ""]
    return "\n".join(L)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="VizExperts CAD vs real image component inspection")
    ap.add_argument("--dataset", action="append", help="dataset folder (repeatable)")
    ap.add_argument("--cad"); ap.add_argument("--real"); ap.add_argument("--mask"); ap.add_argument("--json")
    ap.add_argument("--config", help="path to configuration JSON")
    ap.add_argument("--out", default=str(PROJECT_ROOT / "outputs"))
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    out = Path(args.out)

    try:
        if args.real or args.cad or args.mask or args.json:
            if not all([args.cad, args.real, args.mask, args.json]):
                ap.error("--cad, --real, --mask and --json are all required for a single inspection")
            res = run_inspection(args.cad, args.real, args.mask, args.json, cfg,
                                 cad_name=Path(args.cad).name, real_name=Path(args.real).name)
            paths = save_outputs(res, cfg, out, Path(args.real).stem, Path(args.cad).stem)
            print(json.dumps({"summary": summary_dict(res), "outputs": paths}, indent=2))
            return 0 if res.overall_status == "PASS" else 1

        folders = [Path(d) for d in (args.dataset or [])]
        if not folders:
            base = PROJECT_ROOT / "dataset"
            if not base.is_dir():
                raise InputValidationError(f"Dataset folder not found: {base}")
            folders = [base] + sorted(p for p in base.iterdir() if p.is_dir())
        items, all_results, reg_rows, index = [], [], [], {}
        for folder in folders:
            files = find_dataset_files(folder)
            tag = dataset_tag(folder)
            ds_key = "dataset" if tag == "main" else f"dataset/{tag}"
            rep = write_dataset_report(folder, files, cfg, out)
            print(f"\n=== Dataset {tag}: {rep['json_entries']} JSON entries, {rep['valid_components']} visible "
                  f"components, {len(rep['inconsistencies'])} dataset notes")
            for i, real in enumerate(files["reals"]):
                res = run_inspection(files["cad"], real, files["mask"], files["json"], cfg,
                                     cad_name=files["cad"].name, real_name=real.name)
                stem = f"{tag}__{real.stem}"
                paths = save_outputs(res, cfg, out, stem, tag if i == 0 else None)
                k = res.counts()
                print(f"  {real.name:26s} {res.overall_status:6s} present={k['PRESENT']:2d} absent={k['ABSENT']} "
                      f"uncertain={k['UNCERTAIN']} not_inspectable={k['NOT_INSPECTED']} "
                      f"reg={res.registration.method}({res.registration.score:.2f}) {res.runtime_s}s")
                for c in res.components:
                    if c.detected_status in ("ABSENT", "UNCERTAIN"):
                        print(f"      {c.detected_status:9s} #{c.component.stencil_value} {c.component.name} "
                              f"({c.confidence_score}, {c.decided_by})")
                items.append((ds_key, res))
                all_results.append((ds_key, real.stem, res))
                reg_rows.append({"dataset": ds_key, "image": real.name, "method": res.registration.method,
                                 "score": res.registration.score,
                                 "baseline": res.registration.shifted_baseline_score,
                                 "reliable": res.registration.reliable})
                index[stem] = {"summary": summary_dict(res), "outputs": paths}

        rep_dir = out / "reports"
        write_batch_reports(items, rep_dir)
        val = validate_against_annotations(all_results, PROJECT_ROOT / "dataset" / "visual_annotations.json")
        tr = out / "test_results"
        tr.mkdir(parents=True, exist_ok=True)
        pyt = tr / "pytest_results.txt"
        test_summary = None
        if pyt.is_file():
            last = [ln for ln in pyt.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
            test_summary = f"Last recorded pytest run: `{last[-1].strip()}` (see `outputs/test_results/pytest_results.txt`)" if last else None
        (rep_dir / "validation_summary.md").write_text(validation_markdown(val, reg_rows, test_summary),
                                                       encoding="utf-8")
        (tr / "visual_validation.json").write_text(json.dumps(val, indent=2), encoding="utf-8")
        (tr / "batch_index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
        print(f"\nVisual-label comparison: {val['totals']}")
        print(f"Reports: {_rel(rep_dir)}")
        return 0
    except InputValidationError as exc:
        print(f"INPUT ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
