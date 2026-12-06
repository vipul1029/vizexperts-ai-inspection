"""Tests for detection rules, visibility, visualisation, batch reports and dashboard functions."""
import io
import json
import zipfile

import cv2
import numpy as np
import pytest

from src import visualization as viz
from src.component_detector import ComponentEvidence
from src.dashboard_utils import build_downloads, check_inputs, flagged, list_sample_datasets
from src.data_loader import InputValidationError
from src.inspection import run_inspection
from src.presence_checker import ABSENT, PRESENT, UNCERTAIN, decide
from src.report_generator import REPORT_COLUMNS, VISIBILITY_COLUMNS, write_batch_reports


def _run(d, real, cfg):
    return run_inspection(d / "FG.png", d / real, d / "Mask_test.bmp", d / "map.json", cfg,
                          mask_filename="Mask_test.bmp", real_name=real)


# ------------------------------------------------------------ detection rules
def test_empty_hole_is_not_a_present_bolt(synthetic_dir, small_cfg):
    res = _run(synthetic_dir, "real_hole.png", small_cfg)
    st = {c.component.name: c for c in res.components}
    assert st["bolt_3"].detected_status == ABSENT
    assert st["bolt_3"].evidence["shape_factor"] < 0.5          # hole signature, not threshold lowering
    assert st["washer_3"].detected_status == PRESENT
    assert all(st[f"bolt_{i}"].detected_status == PRESENT for i in (1, 2, 4))


def test_sibling_evidence_cannot_overrule_confirmed_geometry(cfg):
    ev = ComponentEvidence(boundary_support=0.95, local_contrast=0.9, structure_ncc=0.4,
                           real_mask=np.ones((4, 4), bool))
    d = decide(ev, peer_sim=0.40, peer_names=["x", "y"], registration_reliable=True, cfg=cfg)
    assert d.status == UNCERTAIN and d.decided_by == "geometry vs appearance conflict"


def test_sibling_evidence_supports_unconfirmed_geometry(cfg):
    ev = ComponentEvidence(boundary_support=0.60, local_contrast=0.5, structure_ncc=0.1,
                           real_mask=np.ones((4, 4), bool))
    assert decide(ev, None, [], True, cfg).status == UNCERTAIN           # geometry alone: undecided
    assert decide(ev, 0.40, ["x", "y"], True, cfg).status == ABSENT      # corroborated by siblings


def test_limited_observability_never_absent(cfg):
    ev = ComponentEvidence(boundary_support=0.0, local_contrast=0.0, structure_ncc=0.0,
                           real_mask=np.ones((4, 4), bool), observability="LIMITED")
    d = decide(ev, None, [], True, cfg)
    assert d.status == UNCERTAIN and "another camera angle" in " ".join(d.remarks)


def test_out_of_frame_is_uncertain(cfg):
    d = decide(ComponentEvidence(observability="OUT_OF_FRAME"), None, [], True, cfg)
    assert d.status == UNCERTAIN


def test_visibility_status_for_every_json_entry(synthetic_dir, small_cfg):
    res = _run(synthetic_dir, "real_ok.png", small_cfg)
    vis = {c.component.name: c.visibility_status for c in res.components}
    assert len(vis) == 10
    assert vis["unused_part"] == "NOT_IN_MASK"
    assert all(v == "VISIBLE" for n, v in vis.items() if n != "unused_part")


def test_mask_with_wrong_aspect_ratio_is_rejected(synthetic_dir, small_cfg, tmp_path):
    m = cv2.imread(str(synthetic_dir / "Mask_test.bmp"))
    cv2.imwrite(str(tmp_path / "bad_mask.bmp"), m[:, :500])
    with pytest.raises(InputValidationError):
        run_inspection(synthetic_dir / "FG.png", synthetic_dir / "real_ok.png", tmp_path / "bad_mask.bmp",
                       synthetic_dir / "map.json", small_cfg)


# ------------------------------------------------------------ visualisation
def test_all_views_render_and_are_readable(synthetic_dir, small_cfg, tmp_path):
    res = _run(synthetic_dir, "real_missing.png", small_cfg)
    views = viz.render_all(res, small_cfg)
    assert set(views) == set(viz.ALL_VIEWS)
    for name, img in views.items():
        assert img.dtype == np.uint8 and img.ndim == 3 and min(img.shape[:2]) >= 200, name
        assert img.std() > 5, f"{name} looks blank"
        p = tmp_path / f"{name}.jpg"
        viz.save_image(p, img)
        assert cv2.imread(str(p)) is not None
    # missing view highlights the missing part without filling it: inside pixels keep photo texture
    c = [x for x in res.components if x.detected_status == ABSENT][0]
    inner = cv2.erode(c.real_mask_work.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    miss = views["missing_components"]
    assert np.abs(miss[inner].astype(int) - (res.real_work[inner] * 0.55).astype(int)).mean() < 3


# ------------------------------------------------------------ batch reports
def test_batch_reports_are_consistent(synthetic_dir, small_cfg, tmp_path):
    a = _run(synthetic_dir, "real_ok.png", small_cfg)
    b = _run(synthetic_dir, "real_missing.png", small_cfg)
    paths = write_batch_reports([("synthetic", a), ("synthetic", b)], tmp_path)
    for p in paths.values():
        assert p.is_file() and p.stat().st_size > 0
    lines = paths["component_inspection_csv"].read_text().strip().splitlines()
    assert lines[0].split(",") == ["dataset", "image"] + REPORT_COLUMNS
    assert len(lines) == 1 + 2 * len(a.components)
    vis = paths["component_visibility_audit_csv"].read_text().strip().splitlines()
    assert vis[0].split(",") == VISIBILITY_COLUMNS and len(vis) == 1 + 2 * len(a.components)
    js = json.loads(paths["component_inspection_json"].read_text())
    assert js["inspections"][1]["summary"]["missing_components"] == ["bolt_2"]
    assert "not a calibrated probability" in js["score_note"].lower() or "NOT a calibrated" in js["score_note"]
    reg = json.loads(paths["registration_report_json"].read_text())
    assert len(reg["registrations"]) == 2 and "score_vs_displacement_reg_px" in reg["registrations"][0]
    md = paths["inspection_summary_md"].read_text()
    assert "bolt_2" in md and "FAIL" in md


# ------------------------------------------------------------ dashboard processing functions
def _bytes(d):
    return {k: (d / f).read_bytes() for k, f in
            (("cad", "FG.png"), ("real", "real_ok.png"), ("mask", "Mask_test.bmp"), ("json", "map.json"))}


NAMES = {"cad": "FG.png", "real": "real_ok.png", "mask": "Mask_test.bmp", "json": "map.json"}


def test_check_inputs_valid(synthetic_dir):
    b = _bytes(synthetic_dir)
    chk = check_inputs(b["cad"], b["real"], b["mask"], b["json"], NAMES)
    assert chk.ok and set(chk.previews) == {"cad", "real", "mask"}
    assert any("do not occur in the mask" in w for w in chk.warnings)      # unused_part


@pytest.mark.parametrize("case", ["missing", "empty", "bad_ext", "bad_json", "not_image", "json_mismatch",
                                  "mask_aspect"])
def test_check_inputs_rejects_bad_uploads(synthetic_dir, case):
    b = _bytes(synthetic_dir)
    names = dict(NAMES)
    if case == "missing":
        b["mask"] = None
    elif case == "empty":
        b["real"] = b""
    elif case == "bad_ext":
        names["cad"] = "FG.gif"
    elif case == "bad_json":
        b["json"] = b"{ not json"
    elif case == "not_image":
        b["real"] = b"plain text, not an image"
    elif case == "json_mismatch":
        b["json"] = json.dumps({"m": [{"Name": "x", "StencilValue": 200}]}).encode()
    elif case == "mask_aspect":
        m = cv2.imdecode(np.frombuffer(b["mask"], np.uint8), cv2.IMREAD_UNCHANGED)
        b["mask"] = cv2.imencode(".bmp", m[:, :400])[1].tobytes()
    chk = check_inputs(b["cad"], b["real"], b["mask"], b["json"], names)
    assert not chk.ok and chk.errors


def test_sample_dataset_discovery(tmp_path, synthetic_dir):
    assert list_sample_datasets(tmp_path / "does_not_exist") == {}
    assert list_sample_datasets(tmp_path) == {}                            # empty dataset folder
    ds = tmp_path / "ds"
    ds.mkdir()
    for src, dst in (("FG.png", "FG_00.png"), ("real_ok.png", "BG_00.png"), ("Mask_test.bmp", "Mask_00.bmp"),
                     ("map.json", "0000.json")):
        (ds / dst).write_bytes((synthetic_dir / src).read_bytes())
    found = list_sample_datasets(ds)
    assert list(found) == ["Main dataset"] and found["Main dataset"]["reals"][0].name == "BG_00.png"


def test_downloads_bundle(synthetic_dir, small_cfg):
    res = _run(synthetic_dir, "real_missing.png", small_cfg)
    imgs = viz.render_all(res, small_cfg)
    dl = build_downloads(res, imgs)
    for label in ("CSV report", "JSON report", "Summary (.md)", "Everything (.zip)"):
        assert dl[label][1]
    assert json.loads(dl["JSON report"][1])["summary"]["absent"] == 1
    z = zipfile.ZipFile(io.BytesIO(dl["Everything (.zip)"][1]))
    assert len(z.namelist()) == len(dl) - 1
    f = flagged(res)
    assert [r["Component"] for r in f["missing"]] == ["bolt_2"] and len(f["not_inspectable"]) == 1
