"""One-page study summary as PDF (fpdf2): title, key points, flashcards, quiz with answers."""

import contextlib
from pathlib import Path

from fpdf import FPDF

# A Unicode font so Hindi (Devanagari) and symbols print. First one found wins.
FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",  # macOS
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",  # Debian/Docker (fonts-dejavu-core)
]
# Used for characters the main font lacks (DejaVu has no Devanagari): the Docker image installs fonts-lohit-deva.
FALLBACKS = ["/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf"]


def _font(pdf: FPDF) -> str:
    for f in FONTS:
        if Path(f).exists():
            pdf.add_font("body", "", f)
            extra = [p for p in FALLBACKS if Path(p).exists()]
            for i, p in enumerate(extra):
                pdf.add_font(f"fallback{i}", "", p)
            if extra:
                pdf.set_fallback_fonts([f"fallback{i}" for i in range(len(extra))])
            # proper Devanagari shaping when uharfbuzz is installed; plain Latin works without it
            with contextlib.suppress(Exception):
                pdf.set_text_shaping(True)
            return "body"
    return "helvetica"


def summary_pdf(title: str, audience: str, kit: dict, scenes: list[str]) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, 18)
    pdf.add_page()
    font = _font(pdf)
    w = pdf.epw

    def line(height, text):
        # each block starts again at the left margin on the next line (fpdf2's default stays on the right)
        pdf.multi_cell(w, height, text, new_x="LMARGIN", new_y="NEXT")

    def heading(text, size=13):
        pdf.ln(3)
        pdf.set_font(font, size=size)
        pdf.set_text_color(60, 50, 200)
        line(7, text)
        pdf.set_text_color(20, 20, 30)
        pdf.set_font(font, size=10.5)

    pdf.set_font(font, size=20)
    line(10, title or "Study summary")
    pdf.set_font(font, size=10)
    pdf.set_text_color(100, 100, 110)
    line(6, f"Audience: {audience}  ·  made with text2video")
    pdf.set_text_color(20, 20, 30)

    heading("Key points")
    for p in kit.get("summary") or scenes[:6]:
        line(6, f"•  {p}")
    if kit.get("flashcards"):
        heading("Flashcards")
        for c in kit["flashcards"]:
            line(6, f"{c['front']}:  {c['back']}")
            pdf.ln(1)
    if kit.get("quiz"):
        heading("Check yourself")
        for i, q in enumerate(kit["quiz"], 1):
            line(6, f"{i}. {q['question']}")
            for j, o in enumerate(q["options"]):
                line(5.5, f"     {'ABCD'[j]}) {o}")
            pdf.ln(1)
        heading("Answers", 11)
        line(6, "   ".join(f"{i}: {'ABCD'[q['answer']]}" for i, q in enumerate(kit["quiz"], 1)))
    return bytes(pdf.output())
