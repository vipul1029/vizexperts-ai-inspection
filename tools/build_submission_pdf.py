"""Build the single-file Google-Form submission PDF from GENUINE project outputs.

Every image embedded here is a real artifact produced by `python main.py` /
`streamlit run app.py` (dashboard captured with Playwright). No stock or
fabricated images. Output: VizExperts_AI_Inspection_Submission.pdf (< 1 MB).

Run:  python tools/build_submission_pdf.py [output_path]
Optional: set SUBMISSION_BY to add a "Submitted by: ..." line on the cover.
"""
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
# Default output is the repo root; override with a CLI argument. No machine-specific path.
OUT_PDF = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "VizExperts_AI_Inspection_Submission.pdf"
SUBMISSION_BY = os.environ.get("SUBMISSION_BY", "")   # optional; keeps personal info out of the repo

PAGE_W, PAGE_H = 1240, 1754          # A4 portrait at ~150 DPI (readable, compact)
MARGIN = 58
JPEG_QUALITY = 72                    # tuned so the whole PDF stays < 1 MB
# Font directory: Windows ships Arial; fall back to a bundled DejaVu via PIL's default elsewhere.
FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"


def font(bold=False, size=34):
    name = "arialbd.ttf" if bold else "arial.ttf"
    try:
        return ImageFont.truetype(str(FONTS / name), size)
    except OSError:
        # Non-Windows / missing Arial: use a commonly available sans-serif.
        for alt in ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "Arial.ttf"):
            try:
                return ImageFont.truetype(alt, size)
            except OSError:
                continue
        return ImageFont.load_default()


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def new_page():
    return Image.new("RGB", (PAGE_W, PAGE_H), "white")


def draw_header(pg, title, subtitle=None):
    d = ImageDraw.Draw(pg)
    d.rectangle([0, 0, PAGE_W, 150], fill=(29, 36, 48))
    d.text((MARGIN, 44), title, font=font(True, 46), fill="white")
    if subtitle:
        d.text((MARGIN, 104), subtitle, font=font(False, 26), fill=(180, 190, 200))
    return 190


def draw_caption(pg, y, lines, color=(40, 46, 56)):
    d = ImageDraw.Draw(pg)
    fnt = font(False, 27)
    for ln in lines:
        d.text((MARGIN, y), ln, font=fnt, fill=color)
        y += 38
    return y


def place_image(pg, img_path, box):
    """Fit image within box=(x0,y0,x1,y1), centered, preserving aspect."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    im = Image.open(img_path).convert("RGB")
    scale = min(bw / im.width, bh / im.height)
    nw, nh = max(1, int(im.width * scale)), max(1, int(im.height * scale))
    im = im.resize((nw, nh), Image.LANCZOS)
    ox, oy = x0 + (bw - nw) // 2, y0          # center horizontally, top-align vertically
    pg.paste(im, (ox, oy))
    d = ImageDraw.Draw(pg)
    d.rectangle([ox - 1, oy - 1, ox + nw, oy + nh], outline=(205, 210, 216), width=2)
    return oy + nh


# --------------------------------------------------------------------------- pages
pages = []

# ---- Page 1: cover ----
p = new_page()
d = ImageDraw.Draw(p)
d.rectangle([0, 0, PAGE_W, PAGE_H], fill="white")
d.rectangle([0, 0, PAGE_W, 16], fill=(46, 158, 79))
d.text((MARGIN, 300), "VizExperts AI Inspection", font=font(True, 82), fill=(29, 36, 48))
d.text((MARGIN, 410), "CAD vs Real Image Component Inspection System", font=font(False, 40), fill=(70, 80, 92))
d.line([MARGIN, 500, PAGE_W - MARGIN, 500], fill=(205, 210, 216), width=3)
y = 560
d.text((MARGIN, y), "AI Developer Intern Assignment - Output Submission", font=font(True, 32), fill=(29, 36, 48)); y += 80
d.text((MARGIN, y), "Problem Statement 1   [IMPLEMENTED]", font=font(True, 30), fill=(30, 110, 55)); y += 44
for ln in [
    "Component presence inspection: PRESENT / ABSENT / UNCERTAIN /",
    "NOT_INSPECTED, with annotated images, CSV/JSON reports and dashboard.",
]:
    d.text((MARGIN + 24, y), ln, font=font(False, 28), fill=(50, 58, 70)); y += 40
y += 20
d.text((MARGIN, y), "Problem Statement 2   [DESIGN / PROPOSED]", font=font(True, 30), fill=(190, 110, 20)); y += 44
d.text((MARGIN + 24, y), "Location & dimensional verification architecture (not implemented).",
       font=font(False, 28), fill=(50, 58, 70)); y += 60
for ln in [
    "All screenshots here are genuine outputs of the running project",
    "(python main.py and streamlit run app.py); none are stock or fabricated.",
]:
    d.text((MARGIN, y), ln, font=font(False, 28), fill=(50, 58, 70)); y += 40
y += 26
d.text((MARGIN, y), "Datasets inspected: 5 photographs across 2 assemblies", font=font(False, 28), fill=(50, 58, 70)); y += 42
d.text((MARGIN, y), "Automated tests: 47 passed   |   Outputs verified consistent", font=font(False, 28), fill=(50, 58, 70)); y += 54
d.text((MARGIN, y), "Note: detection accuracy is not quantified (no independent ground", font=font(False, 25), fill=(150, 100, 20)); y += 36
d.text((MARGIN, y), "truth); no millimetre measurement is claimed (PS2 is design only).", font=font(False, 25), fill=(150, 100, 20))
if SUBMISSION_BY:
    d.text((MARGIN, PAGE_H - 120), f"Submitted by: {SUBMISSION_BY}", font=font(False, 28), fill=(90, 98, 110))
pages.append(p)

# ---- Page 2: Screenshot 1 - dashboard overview ----
p = new_page()
y = draw_header(p, "1 - Application / Dashboard Overview",
                "Streamlit industrial QC dashboard (live browser capture)")
bottom = place_image(p, SHOTS / "14_dashboard_results.jpg", (MARGIN, y, PAGE_W - MARGIN, PAGE_H - 230))
draw_caption(p, bottom + 25, wrap(ImageDraw.Draw(p),
    "Dashboard after running the sample dataset BG_00: overall result PASS, summary cards "
    "(32 JSON components, 14 inspectable, 14 present, 0 missing, 18 not inspectable), registration "
    "VALIDATED, and result tabs. Every number comes from one shared inspection result.",
    font(False, 27), PAGE_W - 2 * MARGIN))
pages.append(p)

# ---- Page 3: Screenshot 2 - CAD vs Real comparison ----
p = new_page()
y = draw_header(p, "2 - CAD vs Real Comparison",
                "Side-by-side: CAD reference (left) and real photograph (right)")
bottom = place_image(p, ROOT / "outputs/comparisons/main__BG_00_TestImage_side_by_side.jpg",
                     (MARGIN, y, PAGE_W - MARGIN, PAGE_H - 230))
draw_caption(p, bottom + 25, wrap(ImageDraw.Draw(p),
    "The CAD components are registered onto the photo. Parts present in both images are outlined in "
    "green; parts missing from the photo are marked in red at their expected CAD location. A component "
    "table summarises each decision.",
    font(False, 27), PAGE_W - 2 * MARGIN))
pages.append(p)

# ---- Page 4: Screenshot 3 - present & absent ----
p = new_page()
y = draw_header(p, "3 - PRESENT and ABSENT Components",
                "Real photograph BG_00_TestImage - overall FAIL")
bottom = place_image(p, SHOTS / "03_TestImage_real_inspection_FAIL.jpg",
                     (MARGIN, y, PAGE_W - MARGIN, PAGE_H - 260))
draw_caption(p, bottom + 25, wrap(ImageDraw.Draw(p),
    "Green tags = PRESENT, red = ABSENT, orange = UNCERTAIN, grey = not inspectable. Here two parts are "
    "correctly detected ABSENT - #10 large_washer_1 and #24 hex nut - decided by geometry (owned-outline "
    "edge support), each tagged with ID, name, status and evidence score.",
    font(False, 27), PAGE_W - 2 * MARGIN))
pages.append(p)

# ---- Page 5: Screenshot 4 - component results incl UNCERTAIN + empty hole ----
p = new_page()
y = draw_header(p, "4 - Component Results: UNCERTAIN & Empty-Hole",
                "Evidence galleries generated from the real inspection data")
half = (PAGE_H - 260 - y) // 2
b1 = place_image(p, SHOTS / "07_TestImage3_evidence_uncertain.jpg",
                 (MARGIN, y, PAGE_W - MARGIN, y + half - 10))
b2 = place_image(p, SHOTS / "09_TestCase2_evidence_empty_holes.jpg",
                 (MARGIN, y + half + 10, PAGE_W - MARGIN, y + 2 * half))
draw_caption(p, max(b2, y + 2 * half) + 20, wrap(ImageDraw.Draw(p),
    "Top: #25 hex nut is UNCERTAIN - its outline is traced (support 0.77) but appearance conflicts with "
    "confirmed siblings, so it is flagged for review, not forced to a decision. Bottom: two empty M8 bolt "
    "holes are correctly ABSENT - edges fit a smaller concentric outline than the bolt silhouette (hole "
    "signature), so they are not accepted as present bolts.",
    font(False, 26), PAGE_W - 2 * MARGIN))
pages.append(p)

# ---- Page 6: Screenshot 5 - inspection report / component table ----
p = new_page()
y = draw_header(p, "5 - Inspection Results & Reports",
                "Component-wise table and downloadable CSV / JSON (dashboard)")
bottom = place_image(p, SHOTS / "15_dashboard_evidence_tab.jpg",
                     (MARGIN, y, PAGE_W - MARGIN, PAGE_H - 260))
draw_caption(p, bottom + 25, wrap(ImageDraw.Draw(p),
    "Per-component results (ID, name, status, score, outline/shape/sibling cues, visibility, decided-by) "
    "with CSV / JSON / summary / ZIP downloads. The dashboard, annotated images and CSV/JSON all read the "
    "same result object, so classifications never contradict each other across outputs.",
    font(False, 27), PAGE_W - 2 * MARGIN))
pages.append(p)

# ---- Page 7: Screenshot 6 - PS2 architecture ----
p = new_page()
y = draw_header(p, "6 - Problem Statement 2 Architecture  [PROPOSED]",
                "Location & dimensional verification - design only, not implemented")
bottom = place_image(p, ROOT / "architecture/system_architecture.png",
                     (MARGIN, y, PAGE_W - MARGIN, PAGE_H - 300))
draw_caption(p, bottom + 25, wrap(ImageDraw.Draw(p),
    "Proposed pipeline: CAD/image input - camera calibration & lens correction - CAD-to-camera "
    "registration - component extraction - location verification - dimensional verification - tolerance "
    "& uncertainty - decision - reports. GREEN/SOLID blocks are implemented in PS1; ORANGE/DASHED are "
    "proposed for PS2. Millimetre measurement requires a calibrated camera, a metric scale reference and "
    "nominal CAD dimensions, which the single-view dataset does not provide - so no mm result is claimed.",
    font(False, 25), PAGE_W - 2 * MARGIN))
pages.append(p)

# --------------------------------------------------------------------------- save
# Combine pages with img2pdf, which embeds the JPEG bytes directly (no re-encode),
# so the PDF size == sum of the page JPEGs and quality control is real. Adaptively
# lower content-page quality until the file is comfortably under 1 MB. The cover
# (index 0) is text and stays crisp.
import img2pdf  # noqa: E402

TARGET_KB = 970
TMP = ROOT / "tools" / "_pdf_pages"
TMP.mkdir(exist_ok=True)


def build(quality):
    paths = []
    for i, pg in enumerate(pages):
        q = 88 if i == 0 else quality
        fp = TMP / f"page_{i}.jpg"
        pg.save(fp, format="JPEG", quality=q, optimize=True)
        paths.append(str(fp))
    layout = img2pdf.get_layout_fun((img2pdf.in_to_pt(8.27), img2pdf.in_to_pt(11.69)))  # A4
    with open(OUT_PDF, "wb") as f:
        f.write(img2pdf.convert(paths, layout_fun=layout))
    return os.path.getsize(OUT_PDF) / 1024


size_kb = None
for quality in (78, 70, 62, 55, 48, 42, 36):
    size_kb = build(quality)
    print(f"try content-quality={quality} -> {size_kb:.1f} KB")
    if size_kb < TARGET_KB:
        print(f"  accepted (content-quality={quality})")
        break

if os.environ.get("KEEP_PAGES") != "1":
    for fp in TMP.glob("page_*.jpg"):
        fp.unlink()
    TMP.rmdir()

print(f"\nPDF written: {OUT_PDF}")
print(f"pages: {len(pages)} | size: {size_kb:.1f} KB | under 1 MB: {size_kb < 1024}")
