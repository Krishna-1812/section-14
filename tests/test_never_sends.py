"""Rule 1 of the skill: never send an email. Google has no draft-only permission, so the code itself is the guard."""
import re
from pathlib import Path
import httpx
from app import google

APP = Path(__file__).parent.parent / "app"

def test_no_code_can_send():
    for f in APP.rglob("*.py"):
        s = f.read_text(encoding="utf8")
        assert not re.search(r"messages/send|drafts/send|smtplib|sendmail|gmail\.send", s), f.name

def test_every_gmail_call_is_a_read_or_a_draft():
    s = (APP / "google.py").read_text()
    calls = re.findall(r'self\.call\("(\w+)", f?"([^"]+)"', s)
    assert len(calls) == s.count("self.call(")
    for method, path in calls:
        assert method == "GET" or path.startswith("/drafts"), (method, path)
