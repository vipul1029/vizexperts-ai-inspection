"""Automated tests. Synthetic data keeps them fast and gives exact ground truth;
the last group runs on the supplied dataset when it is present."""
import json

import cv2
import numpy as np
import pytest

from src.config import validate_config
from src.data_loader import InputValidationError, load_component_map, load_image, load_mask
from src.geometry import oriented_support, transform_normals, transform_points, warp_mask
from src.image_registration import register
from src.inspection import EXPECTED_VISIBLE, NOT_IN_MASK, run_inspection
from src.mask_processor import extract_components
from src.presence_checker import ABSENT, PRESENT, UNCERTAIN, decide, type_stem
from src.component_detector import ComponentEvidence
from src.report_generator import REPORT_COLUMNS, csv_text, json_report

from conftest import ROOT, mapping

DATA = ROOT / "dataset"


# ------------------------------------------------------------ JSON loading
def test_json_loading_preserves_order_and_names(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps(mapping()))
    specs, warns = load_component_map(p, "Mask_test.bmp")
    assert [s.stencil_value for s in specs] == list(range(1, 10)) + [40]
    assert specs[0].name == "plate" and specs[-1].name == "unused_part"
    assert warns == []


def test_json_key_mismatch_is_reported(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps(mapping()))
    _, warns = load_component_map(p, "Other.bmp")
    assert any("does not match" in w for w in warns)


def test_json_duplicates_and_invalid_entries(tmp_path):
    p = tmp_path / "d.json"
    p.write_text(json.dumps({"m": [{"Name": "a", "StencilValue": 1}, {"Name": "b", "StencilValue": 1}]}))
    _, warns = load_component_map(p)
    assert any("Stencil value 1" in w for w in warns)
    p.write_text(json.dumps({"m": [{"Name": "a"}]}))
    with pytest.raises(InputValidationError):
        load_component_map(p)
    p.write_text("{not json")
    with pytest.raises(InputValidationError):
        load_component_map(p)


# ------------------------------------------------------------ mask decoding
def test_mask_decoding_detects_label_channel(synthetic_dir):
    labels, dec = load_mask(synthetic_dir / "Mask_test.bmp")
    assert dec.channel_used == "R" and dec.encoding == "single_varying_channel"
    assert set(np.unique(labels)) == set(range(0, 10))


def test_mask_decoding_grayscale_and_packed(tmp_path):
    g = np.zeros((50, 50), np.uint8); g[10:20, 10:20] = 3
    cv2.imwrite(str(tmp_path / "g.png"), g)
    lab, dec = load_mask(tmp_path / "g.png")
    assert dec.encoding == "single_channel" and lab.max() == 3
    c = np.zeros((50, 50, 3), np.uint8); c[5:10, 5:10] = (1, 2, 3)
    c[20:30, 20:30] = (0, 0, 5)
    cv2.imwrite(str(tmp_path / "c.png"), c)
    lab, dec = load_mask(tmp_path / "c.png")
    assert dec.encoding == "packed_rgb"
    assert lab[7, 7] == 3 + 256 * 2 + 65536 * 1 and lab[25, 25] == 5


# ------------------------------------------------------------ stencil mapping / extraction
def test_component_extraction_and_bboxes(synthetic_dir, cfg):
    labels, _ = load_mask(synthetic_dir / "Mask_test.bmp")
    specs, _ = load_component_map(synthetic_dir / "map.json")
    an = extract_components(labels, specs, cfg)
    by = {c.name: c for c in an.components}
    assert len(an.components) == len(specs)                     # every JSON entry kept
    assert an.unused_json_values == [40] and not by["unused_part"].valid
    assert an.unexpected_mask_values == []
    b = by["bolt_1"]
    assert b.valid and b.stencil_value == 6
    x, y, w, h = b.bbox
    ys, xs = np.nonzero(labels == 6)
    assert (x, y, w, h) == (xs.min(), ys.min(), xs.max() - xs.min() + 1, ys.max() - ys.min() + 1)
    assert abs(b.centroid[0] - xs.mean()) < 1e-6 and b.region_area == len(xs)
    # washer and bolt with overlapping footprints are never merged
    assert not np.any(by["washer_1"].mask & by["bolt_1"].mask)


def test_fragment_only_and_unexpected_values(cfg):
    labels = np.zeros((400, 400), np.int32)
    labels[50:150, 50:150] = 1
    labels[::37, ::41] = 2                     # scattered single-pixel slivers
    labels[300:320, 300:320] = 9               # value not in JSON
    from src.data_loader import ComponentSpec
    an = extract_components(labels, [ComponentSpec("a", 1), ComponentSpec("b", 2)], cfg)
    assert an.components[0].valid and not an.components[1].valid
    assert an.fragment_only_values == [2] and an.unexpected_mask_values == [9]


# ------------------------------------------------------------ coordinate transforms
def test_point_and_mask_transforms():
    H = np.array([[1.0, 0, 10], [0, 1.0, -5], [0, 0, 1]])
    assert np.allclose(transform_points(np.array([[0, 0], [3, 4]]), H), [[10, -5], [13, -1]])
    S = np.diag([0.5, 0.5, 1.0])
    p, n = transform_normals(np.array([[10.0, 10.0]]), np.array([[1.0, 0.0]]), S)
    assert np.allclose(p, [[5, 5]]) and np.allclose(n, [[1, 0]])
    m = np.zeros((50, 50), bool); m[10:20, 10:20] = True
    w = warp_mask(m, H, (50, 50))
    assert w[6:14, 21:29].all() and not w[10:20, 10:20].all()


def test_oriented_support_requires_matching_edge():
    img = np.zeros((100, 100), np.float32); img[:, 50:] = 100
    gx = cv2.Sobel(img, cv2.CV_32F, 1, 0) / 8; gy = cv2.Sobel(img, cv2.CV_32F, 0, 1) / 8
    pts = np.array([[50.0, y] for y in range(10, 90, 5)])
    good = oriented_support(pts, np.tile([[1.0, 0.0]], (len(pts), 1)), gx, gy, 2, 5.0)
    wrong_orient = oriented_support(pts, np.tile([[0.0, 1.0]], (len(pts), 1)), gx, gy, 2, 5.0)
    far = oriented_support(pts - [20, 0], np.tile([[1.0, 0.0]], (len(pts), 1)), gx, gy, 2, 5.0)
    assert good.all() and not wrong_orient.any() and not far.any()


# ------------------------------------------------------------ registration
def test_registration_recovers_shift_and_validates(synthetic_dir, small_cfg):
    cad = load_image(synthetic_dir / "FG.png")
    real = load_image(synthetic_dir / "real_ok.png")
    labels, _ = load_mask(synthetic_dir / "Mask_test.bmp")
    reg = register(cad, real, labels > 0, small_cfg)
    assert reg.reliable and reg.score > reg.shifted_baseline_score + 0.1
    p = transform_points(np.array([[400.0, 300.0]]), reg.H)[0]
    assert np.hypot(p[0] - 406, p[1] - 296) < 3.0          # true shift (6, -4)


def test_registration_flags_unrelated_image(synthetic_dir, small_cfg, tmp_path):
    cad = load_image(synthetic_dir / "FG.png")
    labels, _ = load_mask(synthetic_dir / "Mask_test.bmp")
    noise = (np.random.RandomState(3).rand(600, 800, 3) * 255).astype(np.uint8)
    noise = cv2.GaussianBlur(noise, (0, 0), 4)
    reg = register(cad, noise, labels > 0, small_cfg)
    assert not reg.reliable


# ------------------------------------------------------------ presence / missing handling
def test_end_to_end_detects_removed_bolt(synthetic_dir, small_cfg):
    d = synthetic_dir
    ok = run_inspection(d / "FG.png", d / "real_ok.png", d / "Mask_test.bmp", d / "map.json", small_cfg)
    bad = run_inspection(d / "FG.png", d / "real_missing.png", d / "Mask_test.bmp", d / "map.json", small_cfg)
    st_ok = {c.component.name: c.detected_status for c in ok.components}
    st_bad = {c.component.name: c.detected_status for c in bad.components}
    assert st_bad["bolt_2"] == ABSENT
    assert all(st_ok[n] == PRESENT for n in st_ok if n != "unused_part")
    assert st_bad["washer_2"] == PRESENT                     # washer under the removed bolt stays
    assert bad.overall_status == "FAIL" and ok.overall_status == "PASS"
    unused = [c for c in bad.components if c.component.name == "unused_part"][0]
    assert unused.expected_status == NOT_IN_MASK and unused.real_bbox is None
    absent = [c for c in bad.components if c.detected_status == ABSENT][0]
    assert absent.real_bbox is None and absent.expected_real_bbox is not None   # no fabricated bbox


def test_unreliable_registration_downgrades_to_uncertain(cfg):
    ev = ComponentEvidence(boundary_support=0.95, local_contrast=1.0, structure_ncc=0.5,
                           real_mask=np.ones((5, 5), bool))
    assert decide(ev, None, [], True, cfg).status == PRESENT
    assert decide(ev, None, [], False, cfg).status == UNCERTAIN
    ev0 = ComponentEvidence(boundary_support=0.0, local_contrast=0.0, structure_ncc=0.0,
                            real_mask=np.ones((5, 5), bool))
    assert decide(ev0, None, [], True, cfg).status == ABSENT
    mid = ComponentEvidence(boundary_support=0.55, local_contrast=0.9, structure_ncc=0.3,
                            real_mask=np.ones((5, 5), bool))
    assert decide(mid, None, [], True, cfg).status == UNCERTAIN    # weak outline never PRESENT


def test_type_stem():
    assert type_stem("M8_nuts_3") == "m8_nuts"
    assert type_stem("hex nut style 1 gradeab_iso-7_BRep_1.019") == type_stem("hex nut style 1 gradeab_iso-7_BRep_1.002")
    assert type_stem("Side cover-1") == "side cover"


# ------------------------------------------------------------ invalid input
def test_invalid_inputs(tmp_path, cfg):
    with pytest.raises(InputValidationError):
        load_image(tmp_path / "missing.png")
    (tmp_path / "bad.png").write_bytes(b"not an image")
    with pytest.raises(InputValidationError):
        load_image(tmp_path / "bad.png")
    with pytest.raises(InputValidationError):
        load_image(b"")
    with pytest.raises(ValueError):
        validate_config({**cfg, "presence": {**cfg["presence"], "absent_threshold": 0.9}})


# ------------------------------------------------------------ reports
def test_report_generation(synthetic_dir, small_cfg):
    d = synthetic_dir
    res = run_inspection(d / "FG.png", d / "real_missing.png", d / "Mask_test.bmp", d / "map.json", small_cfg)
    text = csv_text(res)
    header = text.splitlines()[0].split(",")
    assert header == REPORT_COLUMNS
    assert len(text.strip().splitlines()) == 1 + len(res.components)
    js = json_report(res)
    json.dumps(js)                                            # serialisable
    assert js["summary"]["missing_components"] == ["bolt_2"]
    assert js["summary"]["unused_json_stencil_values"] == [40]


# ------------------------------------------------------------ supplied dataset (integration)
needs_data = pytest.mark.skipif(not (DATA / "Mask_00_00.bmp").is_file(), reason="dataset not present")


@needs_data
def test_supplied_dataset_mask_audit(cfg):
    labels, dec = load_mask(DATA / "Mask_00_00.bmp")
    specs, _ = load_component_map(DATA / "0000.json", "Mask_00_00.bmp")
    an = extract_components(labels, specs, cfg, keep_masks=False)
    assert len(specs) == 32 and len(an.components) == 32
    assert dec.channel_used == "R"
    assert an.unused_json_values == [29, 30, 31] and an.unexpected_mask_values == []
    assert sum(c.valid for c in an.components) == 14


@needs_data
def test_supplied_dataset_registration_is_valid(cfg):
    for name in ("BG_00.png", "BG_00_TestImage.png"):
        res = run_inspection(DATA / "FG_00.png", DATA / name, DATA / "Mask_00_00.bmp", DATA / "0000.json", cfg)
        assert res.registration.reliable
        assert len(res.components) == 32
        assert all(c.detected_status != "NOT_INSPECTED" for c in res.components
                   if c.expected_status == EXPECTED_VISIBLE)
