"""Render architecture/system_architecture.png (layered layout).

The Mermaid source (system_architecture.mmd) is the editable text version of the
same diagram; this script produces a compact, print-friendly PNG with one
horizontal band per layer.   Usage:  python architecture/render_architecture.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

IMPL = dict(fc="#e6f4ea", ec="#2e9e4f", ls="-")
EXT = dict(fc="#fff4e0", ec="#e8920c", ls="--")
OUT = dict(fc="#eef2fb", ec="#3b5bdb", ls="-")

LAYERS = [
    ("1  CAD & CAMERA INPUT", [
        ("CAD render + segmentation\nmask + JSON stencil map", IMPL),
        ("Real camera photograph", IMPL),
        ("CAD model (STEP) + PMI:\nnominal dims, tolerances", EXT),
        ("Camera intrinsics K,\ndistortion, fixture pose", EXT)]),
    ("2  IMAGE PREPROCESSING", [
        ("Input validation &\nquality gates (blur, exposure)", IMPL),
        ("Luminance normalisation\nCLAHE, denoising", IMPL),
        ("Gradient / edge maps\n(appearance-robust)", IMPL),
        ("Resolution handling\nmask-CAD consistency", IMPL)]),
    ("3  CALIBRATION &\n    LENS CORRECTION", [
        ("Intrinsic calibration\n(Zhang, ChArUco target)", EXT),
        ("Lens undistortion\n(radial + tangential)", EXT),
        ("Perspective correction\nmetric plane rectification", EXT),
        ("Scale verification\n(gauge artefact per shift)", EXT)]),
    ("4  CAD-TO-CAMERA\n    REGISTRATION", [
        ("Candidates: scale prior,\nSIFT/ORB+RANSAC, ECC", IMPL),
        ("Edge-alignment refinement\n(oriented edge support)", IMPL),
        ("Validation vs displaced\nbaseline, reject if unreliable", IMPL),
        ("6-DoF pose (PnP) +\nrender-and-compare", EXT)]),
    ("5  COMPONENT\n    EXTRACTION", [
        ("Mask decoding + JSON map\nall entries audited", IMPL),
        ("Visibility & depth order\nhidden / unused / limited", IMPL),
        ("Projection of CAD regions\ninto photo coordinates", IMPL),
        ("CAD geometry extraction\nfeatures, nominal mm", EXT)]),
    ("6  PRESENCE INSPECTION", [
        ("Owned-outline edge support\n+ local pose search", IMPL),
        ("Concentric hole test\n(empty hole vs part)", IMPL),
        ("Contrast / NCC\nsecondary cues", IMPL),
        ("Sibling consistency\n(supporting evidence)", IMPL)]),
    ("7  LOCATION VERIFICATION", [
        ("Local search in window\n(predicted +- max offset)", EXT),
        ("Fit part (template / circle /\nhexagon / keypoints)", EXT),
        ("Measured position in\npart frame (mm)", EXT),
        ("dx, dy, |dp|, d-theta\n+ standard uncertainty", EXT)]),
    ("8  DIMENSIONAL\n    VERIFICATION", [
        ("Sub-pixel edge profiles\nalong CAD edge normals", EXT),
        ("Primitive fitting: lines,\ncircles, across-flats", EXT),
        ("Pixel -> mm conversion\n(rectified scale / depth)", EXT),
        ("Measured dimension\n+ standard uncertainty", EXT)]),
    ("9  TOLERANCE &\n    UNCERTAINTY", [
        ("Tolerance table per part\n(LSL / USL, T_pos)", EXT),
        ("Uncertainty budget (GUM)\nu_c, U = k * u_c", EXT),
        ("Guard bands (ISO 14253-1)\nconform / ambiguous zones", EXT)]),
    ("10  FINAL DECISION ENGINE", [
        ("Presence decision\nPRESENT/ABSENT/UNCERTAIN", IMPL),
        ("Registration & visibility\ngates (never 'missing'\nfor hidden parts)", IMPL),
        ("MISPLACED / OVERSIZED /\nUNDERSIZED / UNCERTAIN", EXT)]),
    ("11  REPORTS & DASHBOARD", [
        ("Annotated images,\nevidence gallery", IMPL),
        ("CSV / JSON reports,\nvisibility & registration", IMPL),
        ("Streamlit dashboard", IMPL),
        ("Deviation plots, SPC,\nMES / QMS export", EXT)]),
]


def render(path: Path) -> None:
    W, band_h, gap = 20.0, 1.45, 0.45
    H = len(LAYERS) * (band_h + gap) + 1.9
    fig, ax = plt.subplots(figsize=(W * 0.8, H * 0.8), dpi=150)
    ax.set_xlim(0, W + 1.0); ax.set_ylim(0, H); ax.axis("off")
    ax.text(W / 2, H - 0.45, "VizExperts - CAD vs Real Inspection: implemented prototype (PS1) and proposed extension (PS2)",
            ha="center", va="center", fontsize=17, weight="bold", color="#1d2430")
    # legend
    for i, (lbl, st) in enumerate([("GREEN / SOLID = implemented in Problem Statement 1", IMPL),
                                   ("ORANGE / DASHED = proposed extension (Problem Statement 2)", EXT),
                                   ]):
        x = 1.0 + i * 9.6
        ax.add_patch(FancyBboxPatch((x, H - 1.25), 0.6, 0.35, boxstyle="round,pad=0.02",
                                    fc=st["fc"], ec=st["ec"], ls=st["ls"], lw=1.8))
        ax.text(x + 0.8, H - 1.07, lbl, va="center", fontsize=11)
    y = H - 1.75
    centres = []
    for title, nodes in LAYERS:
        top = y
        ax.add_patch(FancyBboxPatch((0.2, top - band_h), W - 0.4, band_h, boxstyle="round,pad=0.02",
                                    fc="#f7f8fa", ec="#c9ced6", lw=1.2))
        ax.text(0.45, top - band_h / 2, title.replace("  ", "  ", 1), rotation=0, va="center", ha="left", fontsize=10.5,
                weight="bold", color="#33404f")
        x0, x1 = 5.6, W - 0.45
        n = len(nodes)
        bw = (x1 - x0 - 0.25 * (n - 1)) / n
        for i, (txt, st) in enumerate(nodes):
            bx = x0 + i * (bw + 0.25)
            ax.add_patch(FancyBboxPatch((bx, top - band_h + 0.15), bw, band_h - 0.3,
                                        boxstyle="round,pad=0.03", fc=st["fc"], ec=st["ec"],
                                        ls=st["ls"], lw=1.8))
            ax.text(bx + bw / 2, top - band_h / 2, txt, ha="center", va="center",
                    fontsize=9.8 if n <= 4 else 11, weight="bold" if st is OUT else "normal")
        centres.append((top, top - band_h))
        y = top - band_h - gap
    for (t0, b0), (t1, b1) in zip(centres, centres[1:]):
        ax.add_patch(FancyArrowPatch((W / 2 + 2, b0 - 0.02), (W / 2 + 2, t1 + 0.02),
                                     arrowstyle="-|>", mutation_scale=22, lw=2.2, color="#4a5563"))
    # registration gate -> decision engine (side arrow)
    reg_mid = (centres[3][0] + centres[3][1]) / 2
    dec_mid = (centres[9][0] + centres[9][1]) / 2
    ax.plot([W - 0.2, W + 0.25, W + 0.25], [reg_mid, reg_mid, dec_mid], ls="--", lw=1.6, color="#d13b3b")
    ax.add_patch(FancyArrowPatch((W + 0.25, dec_mid), (W - 0.2, dec_mid), arrowstyle="-|>",
                                 mutation_scale=18, lw=1.6, color="#d13b3b"))
    ax.text(W + 0.35, (reg_mid + dec_mid) / 2, "registration unreliable\n-> all UNCERTAIN", rotation=90,
            va="center", ha="left", fontsize=9.5, color="#d13b3b")
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "system_architecture.png"
    render(out)
    print(f"wrote {out}")
