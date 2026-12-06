"""Consistency check of generated outputs (run after `python main.py`).

Checks that every output image decodes, that the consolidated CSV/JSON reports,
per-image reports, visibility audit and registration report agree with each other,
and that every photo has its full set of images.
Usage:  python tools/verify_outputs.py
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
problems = []

images = sorted(OUT.rglob("*.jpg"))
for p in images:
    im = cv2.imread(str(p))
    if im is None or min(im.shape[:2]) < 200:
        problems.append(f"unreadable or tiny image: {p}")

rows = list(csv.DictReader((OUT / "reports" / "component_inspection.csv").open(encoding="utf-8")))
js = json.loads((OUT / "reports" / "component_inspection.json").read_text(encoding="utf-8"))
vis = list(csv.DictReader((OUT / "reports" / "component_visibility_audit.csv").open(encoding="utf-8")))
reg = json.loads((OUT / "reports" / "registration_report.json").read_text(encoding="utf-8"))
md = (OUT / "reports" / "inspection_summary.md").read_text(encoding="utf-8")

by_img = defaultdict(list)
for r in rows:
    by_img[(r["dataset"], r["image"])].append(r)
if len(js["inspections"]) != len(by_img) or len(reg["registrations"]) != len(by_img):
    problems.append("number of inspections differs between CSV, JSON and registration report")
for insp in js["inspections"]:
    key = (insp["dataset"], insp["summary"]["real_image"])
    csv_counts = Counter(r["detected_status"] for r in by_img[key])
    s = insp["summary"]
    if (csv_counts["PRESENT"], csv_counts["ABSENT"], csv_counts["UNCERTAIN"], csv_counts["NOT_INSPECTED"]) != \
            (s["present"], s["absent"], s["uncertain"], s["non_inspectable_components"]):
        problems.append(f"{key}: CSV counts {dict(csv_counts)} != JSON summary")
    if len(by_img[key]) != s["total_json_components"]:
        problems.append(f"{key}: CSV rows != total JSON components")
    vrows = [v for v in vis if (v["dataset"], v["image"]) == key]
    if [v["detected_status"] for v in vrows] != [r["detected_status"] for r in by_img[key]]:
        problems.append(f"{key}: visibility audit disagrees with inspection CSV")
    if f"**{s['overall_status']}**" not in md:
        problems.append(f"{key}: overall status missing from inspection_summary.md")
    tag = "main" if key[0] == "dataset" else key[0].split("/")[-1]
    stem = f"{tag}__{Path(key[1]).stem}"
    for sub, name in (("real", "real_inspection"), ("real", "missing_components"), ("comparisons", "side_by_side"),
                      ("comparisons", "registration_check"), ("evidence", "evidence_gallery"),
                      ("evidence", "component_summary"), ("evidence", "visibility_report")):
        if not (OUT / sub / f"{stem}_{name}.jpg").is_file():
            problems.append(f"missing image {sub}/{stem}_{name}.jpg")
    per = list(csv.DictReader((OUT / "reports" / "per_image" / f"{stem}_report.csv").open(encoding="utf-8")))
    if [p["detected_status"] for p in per] != [r["detected_status"] for r in by_img[key]]:
        problems.append(f"{key}: per-image report disagrees with consolidated CSV")
    # --- single source of truth: SCORE must match everywhere, not just status ---
    if [p["confidence_score"] for p in per] != [r["confidence_score"] for r in by_img[key]]:
        problems.append(f"{key}: per-image confidence_score disagrees with consolidated CSV")
    per_js = json.loads((OUT / "reports" / "per_image" / f"{stem}_report.json").read_text(encoding="utf-8"))
    cons = {(str(c["component_id"]), c["detected_status"],
             "" if c["confidence_score"] is None else round(float(c["confidence_score"]), 4))
            for c in insp["components"]}
    peri = {(str(c["component_id"]), c["detected_status"],
             "" if c["confidence_score"] is None else round(float(c["confidence_score"]), 4))
            for c in per_js["components"]}
    if cons != peri:
        problems.append(f"{key}: consolidated JSON vs per-image JSON (id/status/score) differ")
    # CSV and the consolidated JSON must agree on (id, status, score) for every component
    for cr in by_img[key]:
        jc = next((c for c in insp["components"] if str(c["component_id"]) == cr["component_id"]), None)
        if jc is None:
            problems.append(f"{key}: component {cr['component_id']} in CSV missing from JSON")
            continue
        if jc["detected_status"] != cr["detected_status"]:
            problems.append(f"{key}: #{cr['component_id']} status CSV {cr['detected_status']} != JSON {jc['detected_status']}")
        cs = "" if cr["confidence_score"] == "" else round(float(cr["confidence_score"]), 4)
        js_ = "" if jc["confidence_score"] is None else round(float(jc["confidence_score"]), 4)
        if cs != js_:
            problems.append(f"{key}: #{cr['component_id']} score CSV {cs} != JSON {js_}")
    # a component with no mask pixels / hidden in CAD must NEVER be ABSENT (hidden != missing)
    for cr in by_img[key]:
        if cr["visibility_status"] in ("NOT_IN_MASK", "NOT_VISIBLE_IN_CAD_VIEW") and cr["detected_status"] == "ABSENT":
            problems.append(f"{key}: #{cr['component_id']} is {cr['visibility_status']} but marked ABSENT (hidden!=missing)")

print(f"{len(images)} images checked, {len(by_img)} inspections, {len(rows)} component rows")
if problems:
    print("PROBLEMS:\n  " + "\n  ".join(problems))
    sys.exit(1)
print("All outputs consistent.")
