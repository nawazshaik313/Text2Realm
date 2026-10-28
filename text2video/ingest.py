"""Read study material: PDF, screenshots/photos, .txt/.md, .docx.

* PDF text via PyMuPDF; scanned pages are OCR'd.
* Figures inside PDFs are extracted so they can appear in the video (image element).
* Screenshots / photos of notes are read with (in order of preference):
    1. a local Ollama vision model (e.g. qwen2.5vl:7b) - reads formulas and describes diagrams
    2. Tesseract OCR (brew install tesseract)
    3. Claude vision (if ANTHROPIC_API_KEY is set)
"""
import base64
import io
import os
import shutil

import requests
from PIL import Image

IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic"}
VISION_PROMPT = ("Transcribe ALL text in this study material image exactly (keep headings, bullet points, numbers). "
                 "Write formulas in LaTeX. Then, if there is a diagram, chart, circuit or figure, describe it in one or two "
                 "sentences starting with 'Diagram:'. Output plain text only.")


def _b64(img, max_side=1600):
    im = img.convert("RGB")
    k = max_side / max(im.size)
    if k < 1:
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


class Reader:
    def __init__(self, ocr="auto", vision_model="", host="http://localhost:11434", log=print):
        self.ocr, self.vision_model, self.host, self.log = ocr, vision_model, host.rstrip("/"), log
        self._engine = None

    # ------------------------------------------------------------------ OCR / vision
    def _ollama_has(self, model):
        try:
            names = [m["name"] for m in requests.get(f"{self.host}/api/tags", timeout=5).json().get("models", [])]
            return model in names or any(n.split(":")[0] == model.split(":")[0] for n in names if ":" not in model)
        except Exception:
            return False

    def engine(self):
        if self._engine:
            return self._engine
        order = [self.ocr] if self.ocr != "auto" else ["vision", "tesseract", "claude"]
        for e in order:
            if e == "vision" and self.vision_model and self._ollama_has(self.vision_model):
                self._engine = "vision"
            elif e == "tesseract" and shutil.which("tesseract"):
                try:
                    import pytesseract  # noqa: F401
                    self._engine = "tesseract"
                except ImportError:
                    pass
            elif e == "claude" and os.environ.get("ANTHROPIC_API_KEY"):
                self._engine = "claude"
            if self._engine:
                break
        self._engine = self._engine or "none"
        self.log(f"  image reader: {self._engine}")
        return self._engine

    def read_image(self, img):
        e = self.engine()
        try:
            if e == "vision":
                body = {"model": self.vision_model, "stream": False, "options": {"temperature": 0},
                        "messages": [{"role": "user", "content": VISION_PROMPT, "images": [_b64(img)]}]}
                r = requests.post(f"{self.host}/api/chat", json=body, timeout=600)
                r.raise_for_status()
                return r.json().get("message", {}).get("content", "").strip()
            if e == "tesseract":
                import pytesseract
                g = img.convert("L")
                if max(g.size) < 1400:
                    k = 1400 / max(g.size)
                    g = g.resize((int(g.width * k), int(g.height * k)), Image.LANCZOS)
                return pytesseract.image_to_string(g).strip()
            if e == "claude":
                body = {"model": os.environ.get("T2V_CLAUDE_VISION_MODEL", "claude-sonnet-5-5"), "max_tokens": 2000,
                        "messages": [{"role": "user", "content": [
                            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _b64(img)}},
                            {"type": "text", "text": VISION_PROMPT}]}]}
                r = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=300,
                                  headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
                r.raise_for_status()
                return "".join(b.get("text", "") for b in r.json().get("content", []))
        except Exception as ex:
            self.log(f"  image reading failed ({e}): {ex}")
        return ""

    # ------------------------------------------------------------------ files
    def read_pdf(self, path, assets, max_pages=60, max_figs=12):
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz  # older PyMuPDF
        doc = fitz.open(path)
        texts, figs = [], []
        base = os.path.splitext(os.path.basename(path))[0][:20].replace(" ", "_")
        for pno in range(min(len(doc), max_pages)):
            page = doc[pno]
            txt = page.get_text("text").strip()
            scanned = len(txt) < 40
            if scanned:
                pix = page.get_pixmap(dpi=170)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                txt = self.read_image(img)
            if txt:
                texts.append(f"[page {pno + 1}]\n{txt}")
            if scanned or len(figs) >= max_figs:
                continue
            for k, info in enumerate(page.get_images(full=True)):
                xref = info[0]
                try:
                    pm = fitz.Pixmap(doc, xref)
                    if pm.n - pm.alpha >= 4:
                        pm = fitz.Pixmap(fitz.csRGB, pm)
                    if pm.width < 160 or pm.height < 120:
                        continue
                    name = f"{base}_p{pno + 1}_{k + 1}.png"
                    out = os.path.join(assets, name)
                    pm.save(out)
                    cap = ""
                    rects = page.get_image_rects(xref)
                    if rects:
                        r0 = rects[0]
                        below = fitz.Rect(r0.x0 - 20, r0.y1, r0.x1 + 20, r0.y1 + 45)
                        cap = " ".join(page.get_text("text", clip=below).split())[:90]
                    figs.append({"file": name, "path": out, "page": pno + 1, "caption": cap,
                                 "size": [pm.width, pm.height]})
                except Exception:
                    continue
        return "\n\n".join(texts), figs

    def read_any(self, path, assets):
        ext = os.path.splitext(path)[1].lower()
        name = os.path.basename(path)
        if ext == ".pdf":
            return self.read_pdf(path, assets)
        if ext in IMG_EXT:
            img = Image.open(path)
            img.load()
            out = os.path.join(assets, name.rsplit(".", 1)[0][:30].replace(" ", "_") + ".png")
            img.convert("RGB").save(out)
            text = self.read_image(img)
            return f"[screenshot {name}]\n{text}", [{"file": os.path.basename(out), "path": out, "page": None,
                                                    "caption": f"screenshot {name}", "size": list(img.size)}]
        if ext in (".txt", ".md", ".markdown", ".csv"):
            with open(path, encoding="utf-8", errors="ignore") as f:
                return f.read(), []
        if ext == ".docx":
            try:
                import docx
            except ImportError:
                raise RuntimeError("Reading .docx needs: pip install python-docx")
            d = docx.Document(path)
            return "\n".join(p.text for p in d.paragraphs if p.text.strip()), []
        if ext == ".pptx":
            try:
                from pptx import Presentation
            except ImportError:
                raise RuntimeError("Reading .pptx needs: pip install python-pptx")
            pr = Presentation(path)
            lines = []
            for i, sl in enumerate(pr.slides):
                lines.append(f"[slide {i + 1}]")
                for sh in sl.shapes:
                    if sh.has_text_frame:
                        lines += [p.text for p in sh.text_frame.paragraphs if p.text.strip()]
            return "\n".join(lines), []
        raise RuntimeError(f"Unsupported file type: {name} (use PDF, PNG/JPG, TXT/MD, DOCX, PPTX)")


def load_inputs(paths, assets, ocr="auto", vision_model="", host="http://localhost:11434", log=print):
    """Returns (text, figures)."""
    os.makedirs(assets, exist_ok=True)
    reader = Reader(ocr, vision_model, host, log)
    texts, figs = [], []
    for p in paths:
        if not os.path.exists(p):
            raise RuntimeError(f"Input file not found: {p}")
        log(f"Reading {os.path.basename(p)} ...")
        t, f = reader.read_any(p, assets)
        log(f"  {len(t)} characters, {len(f)} figure(s)")
        if t.strip():
            texts.append(t)
        figs += f
    return "\n\n".join(texts), figs
