"""Section 7, step 6 of the skill: prove the finished Word file is right, by reading it back."""
import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
import zipfile
from functools import lru_cache
from pathlib import Path

from lxml import etree

from . import devlys
from .docx_fill import NS, TEMPLATE, W, highlight, is_hindi, raw, runs, text
from .facts import count, display, field, office_differs, val

_one_at_a_time = threading.Lock()  # pdfium freezes if two threads use it together
FONTS = {"DevLys 010": {"28", "36"}, "Times New Roman": {"22", "28"}}


def _para_text(p, plain_only=False):
    return "".join(text(r) for r in runs(p) if not (plain_only and highlight(r)))


@lru_cache
def _template():
    with zipfile.ZipFile(TEMPLATE) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        others = {n: z.read(n) for n in z.namelist() if n != "word/document.xml"}
    whole = "\n".join(_para_text(p) for p in root.iter(W + "p"))
    return whole + "\n" + re.sub(r"\(Property No\. \d\) ", "", whole), others


def expected_places(facts):
    """How many times each fact must appear. The numbers are the skill's, section 5."""
    np_ = count(facts, "properties")
    want = {"loan.id": 6, "loan.date": 3, "loan.amount": 6, "loan.npa_date": 3, "dues.amount": 6, "dues.date": 3,
            "notice.date": 4, "prayer.district_hi": 1, "main.name_hi": 3, "filing.year": 7}
    for i in range(count(facts, "borrowers")):
        want[f"borrowers.{i}.name"] = want[f"borrowers.{i}.address"] = 2
    for i in range(np_):
        for k in ("description", "area", "north", "south", "east", "west"):
            want[f"properties.{i}.{k}"] = 4
        for j in range(count(facts, "owners", f"properties.{i}.")):
            want[f"properties.{i}.owners.{j}.name_hi"] = 4
    for k in ("lender.registered_office", "lender.corporate_office"):
        if office_differs(facts, k):
            want[k] = 2
    return want


def verify(data, reading, facts):
    """Returns a list of problems. Empty means every check passed."""
    bad = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        rest = {n: z.read(n) for n in z.namelist() if n != "word/document.xml"}
    original, others = _template()
    if rest != others:
        bad.append("Something other than the document text changed.")
    if b"Mangal" in b"".join(rest.values()):
        bad.append("Mangal font found.")
    for p in root.iter(W + "p"):
        rs = runs(p)
        full = "".join(text(r) for r in rs)
        if re.search(r"\[[A-Z][^\]]*\]", full):
            bad.append("A template label is left: " + full[:80])
        chunk = ""
        for r in rs + [None]:
            if r is not None and not highlight(r):
                chunk += text(r)
                continue
            if chunk.strip() and chunk not in original and not re.fullmatch(r"\s*\d\.?\s*|\(Property No\. \d+\)", chunk):
                core = re.sub(r"^\(Property No\. \d+\)", "", chunk)
                if core.strip() and core not in original:
                    bad.append("Unmarked text differs from the template: " + chunk[:80])
            chunk = ""
        for r in rs:
            rp = r.find(W + "rPr")
            f = rp.find(W + "rFonts")
            names = {f.get(W + a) for a in ("ascii", "hAnsi", "eastAsia", "cs")}
            size = {rp.find(W + "sz").get(W + "val"), rp.find(W + "szCs").get(W + "val")}
            if len(names) != 1 or next(iter(names)) not in FONTS or len(size) != 1 or not size <= FONTS[next(iter(names))]:
                bad.append(f"Wrong font or size: {names} {size}")
            t = raw(r)
            if re.search(r"[\u0900-\u097f]", t):
                bad.append("Hindi that isn't in DevLys: " + t[:40])
            if is_hindi(r) and t.strip():
                u = devlys.d2u(t)
                try:
                    if devlys.d2u(devlys.u2d(u)) != u:
                        raise ValueError
                except ValueError:
                    bad.append("Broken Hindi letters: " + u[:40])
    seen = {}
    texts = {}

    def walk(ps):
        for p in ps:
            prev = None
            for s in p.get("s", []):
                if s.get("p") and s["p"] != prev:
                    seen[s["p"]] = seen.get(s["p"], 0) + 1
                if s.get("p"):
                    texts.setdefault(s["p"], set()).add(s["t"])
                prev = s.get("p")
    for sec in reading:
        for b in sec["blocks"]:
            if b["k"] == "p":
                walk([b])
            else:
                for row in b["rows"]:
                    for c in row:
                        walk(c["ps"])
    for path, n in expected_places(facts).items():
        if seen.get(path, 0) != n:
            bad.append(f"{path} appears {seen.get(path, 0)} times, not {n}")
    whole = "\n".join(_para_text(p) for p in root.iter(W + "p"))
    for path, n in expected_places(facts).items():
        v = val(facts, path)
        if v:
            shown = display(path, v)
            shown = devlys.nf(shown) if field(path)[1] == "hindi" else shown
            if shown not in whole and shown not in devlys.nf(whole):
                bad.append(f"{path} can't be read back from the file")
    return bad


def has_devlys():
    if not shutil.which("fc-list"):
        return False
    out = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=30).stdout
    return "devlys 010" in out.lower()


def pages(data):
    with _one_at_a_time:
        return _pages(data)


def _pages(data):
    """Render with LibreOffice and look for layout problems. Returns {"ran", "real_font", "pages", "problems"}."""
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        return {"ran": False, "real_font": False, "pages": 0, "problems": []}
    import pypdfium2
    real = has_devlys()
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "check.docx"
        src.write_bytes(data)
        env = {**os.environ, "HOME": tmp}
        try:
            subprocess.run([office, f"-env:UserInstallation=file://{tmp}/profile", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                           capture_output=True, timeout=150, env=env, check=True)
            pdf = pypdfium2.PdfDocument((Path(tmp) / "check.pdf").read_bytes())
        except (subprocess.SubprocessError, OSError):
            return {"ran": False, "real_font": real, "pages": 0, "problems": []}
        problems = []
        n = len(pdf)
        for i in range(n):
            page = pdf[i]
            tp = page.get_textpage()
            chars = len(re.sub(r"\s", "", tp.get_text_bounded()))
            if chars < 60:
                problems.append(f"Page {i + 1} is nearly empty.")
            width = page.get_width()
            if any(tp.get_rect(k)[2] > width - 8 for k in range(tp.count_rects())):
                problems.append(f"Text runs off the right side of page {i + 1}.")
        pdf.close()
    return {"ran": True, "real_font": real, "pages": n, "problems": problems if real else []}
