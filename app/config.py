import os
from pathlib import Path


def _get(name):
    """A setting, or nothing. Hosting forms may insist on some text, so "later" counts as not filled in yet."""
    v = os.environ.get(name, "").strip()
    return "" if v.lower() in ("later", "todo", "none", "-") else v


def _flag(name, default=""):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


def _list(name):
    return [x.strip().lower() for x in _get(name).split(",") if x.strip()]


DATA_DIR = Path(os.environ.get("DATA_DIR", "./data")).resolve()
DEMO_MODE = _flag("DEMO_MODE")
APP_SECRET = os.environ.get("APP_SECRET", "")
RAILWAY = any(k.startswith("RAILWAY_") for k in os.environ)
_host = _get("RAILWAY_PUBLIC_DOMAIN")  # Railway tells the app its own address, without https://
BASE_URL = (_get("BASE_URL") or (_host and "https://" + _host) or "http://localhost:8000").rstrip("/")
GOOGLE_CLIENT_ID = _get("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = _get("GOOGLE_CLIENT_SECRET")
_who = _list("ALLOWED_EMAILS")  # name@firm.com for one person, @firm.com for everyone at a company
PUBLIC = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.in", "outlook.com", "hotmail.com", "rediffmail.com"}
ALLOWED_EMAILS = [x for x in _who if "@" in x[1:]]
ALLOWED_DOMAINS = [d for d in [x.lstrip("@") for x in _who if "@" not in x[1:]] + [d.lstrip("@") for d in _list("ALLOWED_DOMAINS")] if d not in PUBLIC]
MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
SCAN_MINUTES = max(5, int(os.environ.get("SCAN_MINUTES", "60")))
DAILY_LIMIT = int(os.environ.get("DAILY_MATTER_LIMIT", "25"))
MAX_PAGES = int(os.environ.get("MAX_PAGES_PER_MATTER", "300"))
MAX_FILE_MB = int(os.environ.get("MAX_FILE_MB", "25"))
WORKERS = int(os.environ.get("WORKERS", "2"))
HTTPS = BASE_URL.startswith("https://")


def problems():
    """What stops the app from starting at all. Printed in plain words."""
    out = []
    if len(APP_SECRET) < 32:
        out.append("APP_SECRET must be set to a random text of at least 32 characters.")
    if DEMO_MODE:
        return out
    if not HTTPS and "localhost" not in BASE_URL and "127.0.0.1" not in BASE_URL:
        out.append("BASE_URL must start with https:// when the app isn't on your own computer.")
    return out


def setup():
    """What is still to be filled in. Until this is all done, the site shows a setup page and nobody can sign in."""
    if DEMO_MODE:
        return None
    done = {
        "google": bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET),
        "claude": any(_get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "ANTHROPIC_FEDERATION_RULE_ID")),
        "people": bool(ALLOWED_EMAILS or ALLOWED_DOMAINS),
    }
    if RAILWAY:  # a new Railway service has no disk until someone adds a volume, and then every update would wipe the drafts
        done["disk"] = os.path.ismount(DATA_DIR)
    return None if all(done.values()) else {"done": done, "redirect": BASE_URL + "/auth/callback"}


def allowed(email):
    e = email.lower()
    return e in ALLOWED_EMAILS or e.rsplit("@", 1)[-1] in ALLOWED_DOMAINS
