"""Turn whatever a client attaches into papers Claude can read: PDF, PNG/JPEG or plain text."""
import io
import zipfile
from pathlib import PurePosixPath

import docx
import pillow_heif
import pypdf
from PIL import Image, ImageOps, UnidentifiedImageError

from . import config

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = 120_000_000
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".heic", ".heif", ".gif"}
LIMIT = config.MAX_FILE_MB * 1024 * 1024
CHUNK_PAGES, CHUNK_BYTES = 30, 18 * 1024 * 1024


def safe_name(name):
    n = "".join(c for c in name.replace("\\", "/").split("/")[-1] if c.isprintable() and c not in '<>:"|?*')
    return (n or "paper")[-120:]


def _bad(name, mime, data, why):
    return {"name": safe_name(name), "mime": mime or "application/octet-stream", "data": data, "pages": 0, "problem": why}


def accept(name, data, depth=0):
    """Returns a list of {name, mime, data, pages, problem}. `problem` is a plain sentence when a file can't be read."""
    ext = PurePosixPath(name.lower()).suffix
    if len(data) > LIMIT:
        return [_bad(name, "", b"", f"This file is larger than {config.MAX_FILE_MB} MB.")]
    if not data:
        return [_bad(name, "", b"", "This file is empty.")]
    if data[:5] == b"%PDF-" or ext == ".pdf":
        try:
            r = pypdf.PdfReader(io.BytesIO(data))
            if r.is_encrypted and not r.decrypt(""):
                return [_bad(name, "application/pdf", data, "This PDF has a password. Ask for a copy without one.")]
            if r.is_encrypted:
                w = pypdf.PdfWriter(clone_from=r)
                o = io.BytesIO()
                w.write(o)
                data = o.getvalue()
            return [{"name": safe_name(name), "mime": "application/pdf", "data": data, "pages": len(r.pages), "problem": ""}]
        except Exception:  # pypdf raises many kinds of error for damaged files
            return [_bad(name, "application/pdf", data, "This PDF is damaged and doesn't open.")]
    if ext in IMAGES:
        try:
            im = Image.open(io.BytesIO(data))
            frames = getattr(im, "n_frames", 1)
            out = []
            for i in range(min(frames, 40)):
                im.seek(i)
                f = ImageOps.exif_transpose(im).convert("RGB")
                f.thumbnail((2400, 2400))
                o = io.BytesIO()
                f.save(o, "JPEG", quality=88)
                label = safe_name(name) if frames == 1 else f"{safe_name(name)} ({i + 1})"
                out.append({"name": label, "mime": "image/jpeg", "data": o.getvalue(), "pages": 1, "problem": ""})
            return out
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            return [_bad(name, "", data, "This picture doesn't open.")]
    if ext == ".docx":
        try:
            _zip_ok(data)
            d = docx.Document(io.BytesIO(data))
            lines = [p.text for p in d.paragraphs] + [" | ".join(c.text for c in r.cells) for t in d.tables for r in t.rows]
            t = "\n".join(x for x in lines if x.strip())
            if not t:
                return [_bad(name, "", data, "This Word file has no text. If it holds scans, send them as a PDF.")]
            return [{"name": safe_name(name), "mime": "text/plain", "data": t[:400000].encode(), "pages": 1, "problem": ""}]
        except Exception:  # python-docx raises many kinds of error for damaged files
            return [_bad(name, "", data, "This Word file doesn't open.")]
    if ext == ".zip" and depth == 0:
        try:
            z = _zip_ok(data)
            out = []
            for i in z.infolist():
                if i.is_dir() or "__MACOSX" in i.filename or PurePosixPath(i.filename).name.startswith("."):
                    continue
                if i.flag_bits & 1:
                    return [_bad(name, "", data, "This zip has a password. Ask for a copy without one.")]
                out += accept(i.filename, z.read(i), 1)
            return out or [_bad(name, "", data, "This zip is empty.")]
        except (zipfile.BadZipFile, ValueError, RuntimeError, NotImplementedError):
            return [_bad(name, "", data, "This zip doesn't open, or it's too large.")]
    return [_bad(name, "", data, "I can't read this kind of file. Ask for a PDF or a photo.")]


def _zip_ok(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    if len(z.infolist()) > 500 or sum(i.file_size for i in z.infolist()) > LIMIT * 4:
        raise ValueError("too large")
    return z


def chunks(paper):
    """Split long PDFs so each request stays small. Yields (bytes, mime, page offset)."""
    if paper["mime"] != "application/pdf" or (paper["pages"] <= CHUNK_PAGES and len(paper["data"]) <= CHUNK_BYTES):
        yield paper["data"], paper["mime"], 0
        return
    r = pypdf.PdfReader(io.BytesIO(paper["data"]))
    size = CHUNK_PAGES
    if len(paper["data"]) > CHUNK_BYTES:
        size = max(1, min(size, int(paper["pages"] * CHUNK_BYTES / len(paper["data"]) * 0.8)))
    for a in range(0, len(r.pages), size):
        w = pypdf.PdfWriter()
        for p in r.pages[a:a + size]:
            w.add_page(p)
        o = io.BytesIO()
        w.write(o)
        yield o.getvalue(), "application/pdf", a
