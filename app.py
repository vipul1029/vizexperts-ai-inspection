"""Streamlit dashboard: VizExperts - AI-Based CAD vs Real Image Inspection System.

Run with:  streamlit run app.py
All processing lives in src/dashboard_utils.py (unit-tested); this file is layout only.
"""
from __future__ import annotations

import cv2
import streamlit as st

from src.config import PROJECT_ROOT, load_config
from src.dashboard_utils import (IMAGE_TYPES, build_downloads, check_inputs, flagged, list_sample_datasets,
                                 run_dashboard_inspection)
from src.data_loader import InputValidationError
from src.report_generator import inspection_rows, summary_markdown

st.set_page_config(page_title="VizExperts - CAD vs Real Inspection", page_icon="🔩", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.4rem; max-width: 1500px;}
.vx-card {border-radius: 10px; padding: 12px 16px; background: #f6f7f9; border: 1px solid #e3e6ea;}
.vx-card .lbl {font-size: .76rem; color: #5b6470; text-transform: uppercase; letter-spacing: .04em;}
.vx-card .val {font-size: 1.65rem; font-weight: 700; color: #1d2430;}
.vx-pill {display:inline-block; padding: 3px 12px; border-radius: 999px; font-weight: 700; color: white;}
.vx-PASS, .vx-ok {background:#2e9e4f;} .vx-FAIL, .vx-bad {background:#d13b3b;} .vx-REVIEW {background:#e8920c;}
</style>""", unsafe_allow_html=True)


def _call_versions(fn, *args, variants=()):
    """Call ``fn`` trying each kwargs variant in turn; the first that does not raise
    a Streamlit/TypeError wins. Keeps the UI working across Streamlit versions whose
    width/use_container_width APIs differ."""
    last = None
    for kw in variants:
        try:
            return fn(*args, **kw)
        except Exception as exc:  # StreamlitAPIException / TypeError across versions
            last = exc
    if last is not None:
        raise last


def show_image(img_bgr, caption=None):
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    _call_versions(st.image, rgb,
                   variants=({"caption": caption, "width": "stretch"},          # Streamlit >= 1.49
                             {"caption": caption, "use_container_width": True},  # 1.x releases
                             {"caption": caption}))                              # last resort


def show_table(rows):
    _call_versions(st.dataframe, rows,
                   variants=({"width": "stretch", "hide_index": True},
                             {"use_container_width": True, "hide_index": True},
                             {"hide_index": True},
                             {}))


def card(col, label, value):
    col.markdown(f"<div class='vx-card'><div class='lbl'>{label}</div><div class='val'>{value}</div></div>",
                 unsafe_allow_html=True)


st.title("VizExperts – AI-Based CAD vs Real Image Inspection System")
st.caption("Checks whether every component visible in the CAD model is present in a photograph of the assembly. "
           "CAD component regions (segmentation mask + JSON stencil map) are registered onto the photo and each part "
           "is verified with geometric evidence. Results: PRESENT · ABSENT · UNCERTAIN; hidden parts are reported "
           "as not inspectable, never as missing.")

cfg = load_config()

# ----------------------------------------------------------------------------- inputs
with st.sidebar:
    st.header("1 · Inputs")
    mode = st.radio("Input source", ["Supplied sample dataset", "Upload files"])
    raw, names = None, {}
    if mode == "Supplied sample dataset":
        ds = list_sample_datasets(PROJECT_ROOT / "dataset")
        if not ds:
            st.error("No sample dataset found in ./dataset (expected FG_*, Mask_*, *.json and BG_* files).")
        else:
            ds_name = st.selectbox("Dataset", list(ds))
            d = ds[ds_name]
            real_path = st.selectbox("Real photograph", d["reals"], format_func=lambda p: p.name)
            raw = {k: p.read_bytes() for k, p in (("cad", d["cad"]), ("real", real_path), ("mask", d["mask"]),
                                                  ("json", d["json"]))}
            names = {"cad": d["cad"].name, "real": real_path.name, "mask": d["mask"].name, "json": d["json"].name}
    else:
        ups = {"cad": st.file_uploader("CAD image", type=IMAGE_TYPES),
               "real": st.file_uploader("Real photograph", type=IMAGE_TYPES),
               "mask": st.file_uploader("CAD segmentation mask", type=IMAGE_TYPES),
               "json": st.file_uploader("JSON component mapping", type=["json"])}
        missing = [k for k, v in ups.items() if v is None]
        if missing:
            st.info("Upload all four files. Missing: " + ", ".join(missing))
        raw = {k: (v.getvalue() if v is not None else None) for k, v in ups.items()}
        names = {k: (v.name if v is not None else None) for k, v in ups.items()}
        if missing:
            raw = None

    st.header("2 · Decision thresholds")
    pres = st.slider("PRESENT threshold", 0.30, 0.90, float(cfg["presence"]["present_threshold"]), 0.01)
    absn = st.slider("ABSENT threshold", 0.05, 0.60, float(cfg["presence"]["absent_threshold"]), 0.01)
    bad_thr = absn >= pres
    if bad_thr:
        st.error("ABSENT threshold must be below PRESENT threshold")
    st.caption("Defaults: config/inspection_config.json. Scores between the thresholds are UNCERTAIN.")

check = check_inputs(raw.get("cad"), raw.get("real"), raw.get("mask"), raw.get("json"), names) if raw else None

# ----------------------------------------------------------------------------- previews
if check is not None:
    with st.expander("Input previews and validation", expanded=not check.ok):
        for e in check.errors:
            st.error(e)
        for w in check.warnings:
            st.warning(w)
        pc = st.columns(3)
        for col, key, title in zip(pc, ("cad", "real", "mask"), ("CAD image", "Real photograph", "Segmentation mask")):
            with col:
                st.markdown(f"**{title}** · {check.info.get(key, '')}")
                if key in check.previews:
                    show_image(check.previews[key])
        if "json" in check.info:
            st.caption(f"JSON mapping: {check.info['json']}")

# ----------------------------------------------------------------------------- run
st.subheader("Inspection")
run = st.button("▶ Run Inspection", type="primary", disabled=check is None or not check.ok or bad_thr)
if run and check is not None and check.ok:
    cfg["presence"]["present_threshold"], cfg["presence"]["absent_threshold"] = pres, absn
    with st.status("Running inspection pipeline…", expanded=True) as stat:
        try:
            st.write("Extracting CAD components, registering CAD to photo, measuring evidence…")
            res, imgs = run_dashboard_inspection(raw["cad"], raw["real"], raw["mask"], raw["json"], cfg, names)
            st.session_state["result"], st.session_state["images"] = res, imgs
            stat.update(label=f"Inspection finished in {res.runtime_s}s", state="complete", expanded=False)
        except InputValidationError as exc:
            stat.update(label="Input error", state="error")
            st.error(str(exc))
        except Exception as exc:  # surface unexpected failures instead of crashing the app
            stat.update(label="Inspection failed", state="error")
            st.exception(exc)

res = st.session_state.get("result")
if res is None:
    st.info("Select inputs in the sidebar, check the previews, then press **Run Inspection**.")
    st.stop()
imgs = st.session_state["images"]
k = res.counts()
reg = res.registration

# ----------------------------------------------------------------------------- dashboard
st.markdown(f"**Overall result:** <span class='vx-pill vx-{res.overall_status}'>{res.overall_status}</span>"
            f" &nbsp;`{res.real_name}` vs `{res.cad_name}`", unsafe_allow_html=True)
c = st.columns(6)
card(c[0], "JSON components", k["json_components"])
card(c[1], "Inspectable", k["inspected"])
card(c[2], "Present", k["PRESENT"])
card(c[3], "Missing", k["ABSENT"])
card(c[4], "Uncertain", k["UNCERTAIN"])
card(c[5], "Not inspectable", k["NOT_INSPECTED"])
st.markdown(f"**Image registration:** <span class='vx-pill {'vx-ok' if reg.reliable else 'vx-bad'}'>"
            f"{'VALIDATED' if reg.reliable else 'FAILED – all decisions UNCERTAIN'}</span> &nbsp;{reg.method}, "
            f"alignment {reg.score:.3f} vs displaced baseline {reg.shifted_baseline_score:.3f}",
            unsafe_allow_html=True)
if not reg.reliable:
    st.error("Registration could not be validated: component regions may not correspond to the photo, so no part "
             "is reported PRESENT or ABSENT. Check that the photo shows the same view as the CAD render.")
for w in res.json_warnings + res.quality_real.get("warnings", []):
    st.warning(w)

fl = flagged(res)
cm, cu = st.columns(2)
with cm:
    st.markdown(f"#### Missing components ({len(fl['missing'])})")
    if fl["missing"]:
        show_table(fl["missing"])
    else:
        st.success("None")
with cu:
    st.markdown(f"#### Uncertain components ({len(fl['uncertain'])})")
    if fl["uncertain"]:
        show_table(fl["uncertain"])
    else:
        st.success("None")

tabs = st.tabs(["Real image", "Missing components", "Side-by-side", "CAD reference", "Evidence",
                "Visibility", "Registration", "Component table"])
with tabs[0]:
    show_image(imgs["real_inspection"], "Green = present · red = missing (expected location) · orange = uncertain")
with tabs[1]:
    show_image(imgs["missing_components"])
with tabs[2]:
    show_image(imgs["side_by_side"])
with tabs[3]:
    show_image(imgs["cad_annotated"])
with tabs[4]:
    show_image(imgs["evidence_gallery"])
    show_image(imgs["component_summary"])
with tabs[5]:
    show_image(imgs["visibility_report"])
    show_table(fl["not_inspectable"])
with tabs[6]:
    show_image(imgs["registration_check"])
    st.json(reg.to_dict(), expanded=False)
with tabs[7]:
    rows = inspection_rows(res)
    if st.toggle("Show only inspectable components", value=True):
        rows = [r for r in rows if r["expected_status"] == "EXPECTED_VISIBLE"]
    show_table(rows)
    st.caption("confidence_score is a heuristic evidence score in [0, 1], not a calibrated probability. "
               "real_bbox is reported only for parts confirmed PRESENT.")
with st.expander("Inspection summary"):
    st.markdown(summary_markdown(res))

# ----------------------------------------------------------------------------- downloads
st.subheader("Downloads")
dl = build_downloads(res, imgs)
cols = st.columns(4)
for i, (label, (fname, data, mime)) in enumerate(dl.items()):
    cols[i % 4].download_button(label, data, fname, mime, key=f"dl_{i}")
