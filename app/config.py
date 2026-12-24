import os
from pathlib import Path


def _flag(name, default=""):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


def _list(name):
    return [x.strip().lower() for x in os.environ.get(name, "").split(",") if x.strip()]


DATA_DIR = Path(os.environ.get("DATA_DIR", "./data")).resolve()
DEMO_MODE = _flag("DEMO_MODE")
APP_SECRET = os.environ.get("APP_SECRET", "")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
ALLOWED_EMAILS = _list("ALLOWED_EMAILS")
ALLOWED_DOMAINS = [d.lstrip("@") for d in _list("ALLOWED_DOMAINS")]
MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
SCAN_MINUTES = max(5, int(os.environ.get("SCAN_MINUTES", "60")))
DAILY_LIMIT = int(os.environ.get("DAILY_MATTER_LIMIT", "25"))
MAX_PAGES = int(os.environ.get("MAX_PAGES_PER_MATTER", "300"))
MAX_FILE_MB = int(os.environ.get("MAX_FILE_MB", "25"))
WORKERS = int(os.environ.get("WORKERS", "2"))
HTTPS = BASE_URL.startswith("https://")


def problems():
    """What stops the app from starting safely. Printed in plain words."""
    out = []
    if len(APP_SECRET) < 32:
        out.append("APP_SECRET must be set to a random text of at least 32 characters.")
    if DEMO_MODE:
        return out
    if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET):
        out.append("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be set.")
    if not (ALLOWED_EMAILS or ALLOWED_DOMAINS):
        out.append("Set ALLOWED_EMAILS or ALLOWED_DOMAINS, or anyone with a Google account could sign in and use your Claude credits.")
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("ANTHROPIC_PROFILE")
            or os.environ.get("ANTHROPIC_FEDERATION_RULE_ID")):
        out.append("ANTHROPIC_API_KEY must be set.")
    if not HTTPS and "localhost" not in BASE_URL and "127.0.0.1" not in BASE_URL:
        out.append("BASE_URL must start with https:// when the app isn't on your own computer.")
    return out


def allowed(email):
    e = email.lower()
    return e in ALLOWED_EMAILS or e.rsplit("@", 1)[-1] in ALLOWED_DOMAINS
