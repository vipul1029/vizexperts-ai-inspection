# User Guide

A step-by-step guide to install, run and demonstrate the VizExperts AI Inspection System on Windows.

---

## 1. Install (Windows 10/11, PowerShell or cmd)

```bat
cd VizExperts_AI_Inspection
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Requires 64-bit Python 3.10–3.13. Verified with Python 3.10.11, opencv-python 4.11.0, numpy 1.26.4,
streamlit 1.65.0, matplotlib 3.10.8, pytest 8.2.0.

## 2. Run the full inspection (command line)

```bat
python main.py
```

Inspects every photograph in every dataset folder and writes all images and reports to `outputs\`.
Console shows, per photo: overall PASS/FAIL/REVIEW, present/absent/uncertain counts, registration score,
and each flagged component with its reason.

Single inspection:

```bat
python main.py --cad dataset\FG_00.png --real dataset\BG_00_TestImage.png ^
               --mask dataset\Mask_00_00.bmp --json dataset\0000.json
```

Exit codes: `0` = batch finished / single PASS, `1` = single FAIL or REVIEW, `2` = invalid input.

## 3. Launch the dashboard

```bat
streamlit run app.py
```

Opens at http://localhost:8501. In the sidebar: pick **Supplied sample dataset** (choose a dataset and
photo) or **Upload files** (CAD image, photo, mask, JSON). Optionally adjust the PRESENT/ABSENT thresholds,
then press **Run Inspection**. You get summary cards, registration status, missing/uncertain tables, eight
result tabs (real image, missing, side-by-side, CAD, evidence, visibility, registration, component table)
and downloads (CSV, JSON, summary, every image, or one ZIP).

## 4. Verify everything

```bat
python -m pytest -q                 :: 47 automated tests
python tools\verify_outputs.py      :: cross-checks all reports/images are consistent
```

Optional — regenerate dashboard screenshots in a real browser (needs Playwright):

```bat
pip install playwright
python -m playwright install chromium
python tools\capture_dashboard.py
```

## 5. Where to look

| You want… | Open… |
|---|---|
| Annotated photo (green/red/orange tags) | `outputs\real\*_real_inspection.jpg` |
| Expected locations of missing parts | `outputs\real\*_missing_components.jpg` |
| CAD vs photo + table | `outputs\comparisons\*_side_by_side.jpg` |
| Why a part was flagged | `outputs\evidence\*_evidence_gallery.jpg` |
| Visibility of all 32 JSON entries | `outputs\evidence\*_visibility_report.jpg` |
| Registration diagnostics | `outputs\comparisons\*_registration_check.jpg` |
| Machine-readable results | `outputs\reports\component_inspection.csv` / `.json` |
| Human summary | `outputs\reports\inspection_summary.md` |

Colour code everywhere: **GREEN = PRESENT · RED = ABSENT · ORANGE = UNCERTAIN · GREY = NOT INSPECTABLE.**

## 6. Suggested demonstration script (5 minutes)

1. `python main.py` — show the console summary: BG_00 PASS, TestImage **FAIL** (washer #10 + nut #24
   missing), TestImage2 PASS (a retouched patch does **not** cause a false alarm), TestImage3 **REVIEW**
   (nut #25 UNCERTAIN), TestCase2 **FAIL** (two M8 bolts missing — empty holes).
2. Open `outputs\real\main__BG_00_TestImage_real_inspection.jpg` — red tags on the two missing parts.
3. Open `outputs\evidence\TestCase2__BG_00_evidence_gallery.jpg` — show the empty-hole signature
   (edges fit a smaller concentric outline than the bolt silhouette) next to a real sibling bolt.
4. Open `outputs\evidence\main__BG_00_TestImage3_evidence_gallery.jpg` — show #25 UNCERTAIN: outline
   traced but appearance unlike siblings.
5. `streamlit run app.py` — run BG_00 live, show the cards, tabs and downloads.
6. Open `outputs\reports\component_inspection.csv` — show that the dashboard, images and CSV all agree.

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| `INPUT ERROR: …` | a file is missing/corrupt or the mask aspect ratio doesn't match the CAD image |
| Registration "NOT reliable" banner | the photo is not the same view as the CAD render; all decisions become UNCERTAIN by design |
| `streamlit: command not found` | `pip install -r requirements.txt` inside the activated venv |
| Dashboard shows a stray docstring | ensure you are running the final build (this was a fixed Streamlit-magic bug) |
