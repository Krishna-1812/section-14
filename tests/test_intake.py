import base64, io, zipfile
import pypdf, pytest
from PIL import Image
from app import google, intake

def pdf(n=1, pw=None):
    w = pypdf.PdfWriter()
    for _ in range(n): w.add_blank_page(300, 400)
    if pw: w.encrypt(pw)
    o = io.BytesIO(); w.write(o); return o.getvalue()

def test_kinds():
    assert intake.accept("a.pdf", pdf(3))[0]["pages"] == 3
    assert "password" in intake.accept("a.pdf", pdf(1, "x"))[0]["problem"]
    assert "damaged" in intake.accept("a.pdf", b"%PDF-junk")[0]["problem"]
    assert "can't read" in intake.accept("a.exe", b"MZ")[0]["problem"]
    o = io.BytesIO(); Image.new("RGB", (5000, 100)).save(o, "PNG")
    assert intake.accept("../../x.png", o.getvalue())[0]["mime"] == "image/jpeg"
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f: f.writestr("in/a.pdf", pdf()); f.writestr("__MACOSX/a", "x"); f.writestr("b.zip", b"PK")
    got = intake.accept("p.zip", z.getvalue()); assert [bool(g["problem"]) for g in got] == [False, True]
    assert "/" not in intake.safe_name("../../etc/passwd")

def test_long_pdf_is_split_without_losing_pages():
    p = intake.accept("a.pdf", pdf(75))[0]
    parts = list(intake.chunks(p))
    assert [o for _, _, o in parts] == [0, 30, 60] and sum(len(pypdf.PdfReader(io.BytesIO(d)).pages) for d, _, _ in parts) == 75

def test_gmail_parse():
    b = lambda s: base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")
    m = {"id": "1", "threadId": "t", "internalDate": "1000", "payload": {"mimeType": "multipart/mixed", "headers": [{"name": "From", "value": '"A B" <A@Firm.in>'}, {"name": "Subject", "value": "=?utf-8?b?4KSo4KSu?="}, {"name": "Authentication-Results", "value": "mx; dmarc=fail"}],
         "parts": [{"mimeType": "text/plain", "body": {"data": b("hello")}}, {"filename": "x.pdf", "mimeType": "application/pdf", "headers": [], "body": {"attachmentId": "q", "size": 5}}]}}
    p = google.parse(m)
    assert p["from"] == "a@firm.in" and p["subject"] == "नम" and p["forged"] and p["text"] == "hello" and p["files"][0]["id"] == "q"
