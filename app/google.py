"""Gmail over its REST API: sign in, search, read, download, and keep drafts.

There is no function here that sends an email, and tests/test_never_sends.py fails if one is ever added.
"""
import base64
import hashlib
import logging
import re
import secrets
import time
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parseaddr
from urllib.parse import urlencode

import httpx

from . import config, db

log = logging.getLogger("desk.google")
READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
DRAFT_SCOPE = "https://www.googleapis.com/auth/gmail.compose"
SCOPES = ["openid", "email", "profile", READ_SCOPE, DRAFT_SCOPE]
API = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URL = "https://oauth2.googleapis.com/token"
http = httpx.Client(timeout=60)


class Reconnect(RuntimeError):
    """The person has to connect Gmail again."""


class Busy(RuntimeError):
    """Worth trying again later."""


# ---------- sign in ----------
def start():
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": config.GOOGLE_CLIENT_ID, "redirect_uri": config.BASE_URL + "/auth/callback", "response_type": "code",
        "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent select_account", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    return url, state, verifier


def finish(code, verifier):
    r = http.post(TOKEN_URL, data={"code": code, "client_id": config.GOOGLE_CLIENT_ID, "client_secret": config.GOOGLE_CLIENT_SECRET,
                                   "redirect_uri": config.BASE_URL + "/auth/callback", "grant_type": "authorization_code", "code_verifier": verifier})
    if r.status_code != 200:
        log.warning("google sign-in refused: %s", r.json().get("error") if "json" in r.headers.get("content-type", "") else r.status_code)
        raise Reconnect("Google didn't accept the sign-in. Please try again.")
    t = r.json()
    who = http.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": "Bearer " + t["access_token"]})
    who.raise_for_status()
    t["expires_at"] = time.time() + t.get("expires_in", 3600)
    return t, who.json()


def revoke(token):
    try:
        http.post("https://oauth2.googleapis.com/revoke", data={"token": token.get("refresh_token") or token.get("access_token")})
    except httpx.HTTPError:
        log.warning("couldn't tell Google to remove access")


# ---------- one person's mailbox ----------
class Gmail:
    def __init__(self, user_id):
        self.user_id = user_id
        row = db.one("SELECT token, email FROM users WHERE id=?", user_id)
        self.email = row["email"]
        self.token = db.unseal(row["token"])
        if not self.token:
            raise Reconnect("Gmail isn't connected.")

    def _access(self, force=False):
        if force or self.token["expires_at"] < time.time() + 60:
            try:
                r = http.post(TOKEN_URL, data={"client_id": config.GOOGLE_CLIENT_ID, "client_secret": config.GOOGLE_CLIENT_SECRET,
                                               "refresh_token": self.token.get("refresh_token", ""), "grant_type": "refresh_token"})
            except httpx.HTTPError as e:
                raise Busy("Google can't be reached.") from e
            if r.status_code in (400, 401):
                raise Reconnect("Google ended this connection.")
            if r.status_code != 200:
                raise Busy("Google is busy.")
            t = r.json()
            self.token = {**self.token, **t, "expires_at": time.time() + t.get("expires_in", 3600)}
            db.run("UPDATE users SET token=? WHERE id=?", db.seal(self.token), self.user_id)
        return self.token["access_token"]

    def call(self, method, path, **kw):
        for attempt in range(2):
            try:
                r = http.request(method, API + path, headers={"Authorization": "Bearer " + self._access(force=attempt == 1)}, **kw)
            except httpx.HTTPError as e:
                raise Busy("Gmail can't be reached.") from e
            if r.status_code == 401 and attempt == 0:
                continue
            break
        if r.status_code == 401:
            raise Reconnect("Google ended this connection.")
        if r.status_code == 404:
            return None
        if r.status_code == 403 and "insufficient" in r.text.lower():
            raise Reconnect("Gmail permission is missing.")
        if r.status_code in (403, 429) or r.status_code >= 500:
            raise Busy("Gmail is busy.")
        r.raise_for_status()
        return r.json()

    def search(self, query, limit=200):
        out, page = [], None
        while len(out) < limit:
            r = self.call("GET", "/messages", params={"q": query, "maxResults": 100, **({"pageToken": page} if page else {})}) or {}
            out += r.get("messages", [])
            page = r.get("nextPageToken")
            if not page:
                break
        return out[:limit]

    def message(self, mid):
        m = self.call("GET", f"/messages/{mid}", params={"format": "full"})
        return parse(m) if m else None

    def attachment(self, mid, aid):
        r = self.call("GET", f"/messages/{mid}/attachments/{aid}")
        return base64.urlsafe_b64decode(r["data"] + "==") if r else b""

    def save_draft(self, msg: EmailMessage, thread=None, draft_id=None):
        """Create a draft, or replace the one we made before. Returns its id."""
        body = {"message": {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode(), **({"threadId": thread} if thread else {})}}
        if draft_id:
            r = self.call("PUT", f"/drafts/{draft_id}", json=body)
            if r:
                return r["id"]
        r = self.call("POST", "/drafts", json=body)
        if not r:
            raise Busy("Gmail couldn't save the draft.")
        return r["id"]


def _header(headers, name):
    v = next((h["value"] for h in headers if h["name"].lower() == name), "")
    try:
        return str(make_header(decode_header(v)))
    except (ValueError, LookupError):
        return v


def parse(m):
    heads = m["payload"].get("headers", [])
    name, addr = parseaddr(_header(heads, "from"))
    files, plain, rich = [], [], []

    def walk(p):
        body = p.get("body", {})
        fn, mime = p.get("filename") or "", p.get("mimeType", "")
        if fn and (body.get("attachmentId") or body.get("data")):
            hs = p.get("headers", [])
            inline = "inline" in _header(hs, "content-disposition").lower() or bool(_header(hs, "content-id"))
            files.append({"name": fn, "mime": mime, "size": body.get("size", 0), "id": body.get("attachmentId"), "data": body.get("data"), "inline": inline})
        elif mime in ("text/plain", "text/html") and body.get("data"):
            t = base64.urlsafe_b64decode(body["data"] + "==").decode("utf8", "replace")
            (plain if mime == "text/plain" else rich).append(t)
        for q in p.get("parts", []):
            walk(q)

    walk(m["payload"])
    txt = "\n".join(plain) or re.sub(r"\s+\n", "\n", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script).*?</\1>", "", "\n".join(rich))))
    auth = " ".join(h["value"].lower() for h in heads if h["name"].lower() == "authentication-results")
    return {"id": m["id"], "thread": m["threadId"], "at": int(m.get("internalDate", 0)) / 1000, "from": addr.lower(), "from_name": name,
            "subject": _header(heads, "subject"), "message_id": _header(heads, "message-id"), "text": txt[:20000], "files": files,
            "forged": "dmarc=fail" in auth}
