"""The first start on a host, before Google and Claude are filled in."""
import json
import os
import subprocess
import sys
import tempfile

import pytest

RUN = """
import json
from fastapi.testclient import TestClient
import os
os.path.ismount = lambda p: MOUNTED
from app import config
from app.main import app
with TestClient(app, base_url="https://desk.up.railway.app") as c:
    go = lambda p: c.get(p, follow_redirects=False)
    print(json.dumps({"me": c.get("/api/me").json(), "desk": c.get("/api/desk").status_code, "health": c.get("/healthz").status_code, "demo": c.post("/api/demo", headers={"x-desk": "1"}).status_code,
        "start": go("/auth/google").headers["location"], "back": go("/auth/callback?code=x&state=y").headers["location"],
        "who": [config.allowed(e) for e in ("a@firm.in", "B@firm.in", "one@gmail.com", "two@gmail.com", "x@evilfirm.in")]}))
"""


def start(mounted=True, **env):
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC", "GOOGLE", "ALLOWED", "BASE_URL", "DEMO"))}
    r = subprocess.run([sys.executable, "-c", f"MOUNTED = {mounted}\n" + RUN], capture_output=True, text=True, timeout=60,
                       env={**clean, "DATA_DIR": tempfile.mkdtemp(), "APP_SECRET": "s" * 44, "RAILWAY_PUBLIC_DOMAIN": "desk.up.railway.app", **env})
    return r, json.loads(r.stdout) if r.returncode == 0 else None


FULL = {"GOOGLE_CLIENT_ID": "id", "GOOGLE_CLIENT_SECRET": "secret", "ANTHROPIC_API_KEY": "key", "ALLOWED_EMAILS": "@firm.in, one@gmail.com"}


@pytest.mark.parametrize("env", [{}, {k: "later" for k in FULL}, {**FULL, "ALLOWED_EMAILS": "@gmail.com"}])
def test_shows_what_is_missing_and_lets_nobody_in(env):
    _, got = start(**env)
    assert got["me"]["setup"]["redirect"] == "https://desk.up.railway.app/auth/callback" and not got["me"]["setup"]["done"]["people"]
    assert got["health"] == 200 and got["desk"] == 401 and got["demo"] == 404 and got["who"] == [False] * 5
    assert got["start"].startswith("/?problem=") and got["back"].startswith("/?problem=")


def test_connects_gmail_once_filled_in():
    _, got = start(**FULL)
    assert got["me"]["setup"] is None and got["who"] == [True, True, True, False, False]
    assert got["start"].startswith("https://accounts.google.com/") and "desk.up.railway.app%2Fauth%2Fcallback" in got["start"]


def test_railway_without_a_volume_is_not_ready():
    _, got = start(mounted=False, **FULL)
    assert got["me"]["setup"]["done"] == {"google": True, "claude": True, "people": True, "disk": False}
    assert got["start"].startswith("/?problem=")


def test_never_starts_without_a_secret():
    r, _ = start(APP_SECRET="short", **FULL)
    assert r.returncode != 0 and "APP_SECRET" in r.stderr
