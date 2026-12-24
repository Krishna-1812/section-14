"""SQLite storage. Papers, drafts, email tokens and facts are encrypted with a key made from APP_SECRET."""
import base64
import hashlib
import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

from cryptography.fernet import Fernet, InvalidToken

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT UNIQUE, name TEXT, token BLOB, gmail TEXT DEFAULT 'off',
  settings TEXT DEFAULT '{}', last_scan REAL, last_ok REAL, next_scan REAL, session INTEGER DEFAULT 1, created REAL);
CREATE TABLE IF NOT EXISTS matters(id TEXT PRIMARY KEY, user TEXT, thread TEXT, status TEXT, stage TEXT DEFAULT '', error TEXT DEFAULT '',
  title TEXT, sender TEXT DEFAULT '', subject TEXT DEFAULT '', body BLOB, created REAL, updated REAL, archived INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS matters_user ON matters(user, updated);
CREATE TABLE IF NOT EXISTS papers(id TEXT PRIMARY KEY, matter TEXT, name TEXT, mime TEXT, size INTEGER, pages INTEGER, sha TEXT,
  kinds TEXT DEFAULT '[]', problem TEXT DEFAULT '', readings BLOB, created REAL);
CREATE INDEX IF NOT EXISTS papers_matter ON papers(matter);
CREATE TABLE IF NOT EXISTS versions(matter TEXT, no INTEGER, why TEXT, verified TEXT, layout TEXT DEFAULT '', created REAL, PRIMARY KEY(matter, no));
CREATE TABLE IF NOT EXISTS messages(user TEXT, id TEXT, thread TEXT, state TEXT, sender TEXT, subject TEXT, files TEXT, at REAL, PRIMARY KEY(user, id));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, user TEXT, matter TEXT, kind TEXT, text TEXT, at REAL);
CREATE INDEX IF NOT EXISTS events_user ON events(user, id);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, kind TEXT, key TEXT, user TEXT, data TEXT, state TEXT DEFAULT 'queued',
  tries INTEGER DEFAULT 0, run_at REAL, created REAL);
CREATE INDEX IF NOT EXISTS jobs_due ON jobs(state, run_at);
"""

_local = threading.local()
_fernet = None


def conn():
    c = getattr(_local, "c", None)
    if c is None:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(config.DATA_DIR / "desk.db", timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        _local.c = c
    return c


def init():
    conn().executescript(SCHEMA)
    (config.DATA_DIR / "files").mkdir(exist_ok=True)
    mark = config.DATA_DIR / "key-check"
    if mark.exists():
        try:
            fernet().decrypt(mark.read_bytes())
        except InvalidToken:
            raise SystemExit("APP_SECRET is not the one this data was saved with. Put the old APP_SECRET back.")
    else:
        mark.write_bytes(fernet().encrypt(b"ok"))


@contextmanager
def tx():
    c = conn()
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


def one(sql, *a):
    return conn().execute(sql, a).fetchone()


def all_(sql, *a):
    return conn().execute(sql, a).fetchall()


def run(sql, *a):
    return conn().execute(sql, a)


def new_id():
    return uuid.uuid4().hex


# ---------- encryption ----------
def fernet():
    global _fernet
    if _fernet is None:
        _fernet = Fernet(base64.urlsafe_b64encode(hashlib.scrypt(config.APP_SECRET.encode(), salt=b"section14-desk", n=2**14, r=8, p=1, dklen=32)))
    return _fernet


def seal(obj):
    return fernet().encrypt(json.dumps(obj, ensure_ascii=False).encode())


def unseal(blob, default=None):
    return json.loads(fernet().decrypt(blob)) if blob else default


def file_path(name):
    return config.DATA_DIR / "files" / name


def write_file(name, data):
    p = file_path(name)
    tmp = p.with_name(p.name + f".{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_bytes(fernet().encrypt(data))
    tmp.replace(p)


def read_file(name):
    return fernet().decrypt(file_path(name).read_bytes())


# ---------- small helpers ----------
def event(user, kind, text, matter=None):
    run("INSERT INTO events(user, matter, kind, text, at) VALUES(?,?,?,?,?)", user, matter, kind, text, time.time())
    run("DELETE FROM events WHERE user=? AND id < (SELECT MAX(id) FROM events) - 5000", user)


DEFAULT_SETTINGS = {"senders": [], "watching": False, "consent": False, "internal_draft": True, "lookback_days": 3}


def settings(user):
    return {**DEFAULT_SETTINGS, **json.loads(user["settings"] or "{}")}


def enqueue(kind, key, user, data=None, delay=0):
    """One queued job per key. A second request for the same key moves the waiting one instead of adding another."""
    with tx() as c:
        row = c.execute("SELECT id FROM jobs WHERE key=? AND state='queued'", (key,)).fetchone()
        if row:
            c.execute("UPDATE jobs SET data=?, run_at=?, tries=0 WHERE id=?", (json.dumps(data or {}), time.time() + delay, row["id"]))
        else:
            c.execute("INSERT INTO jobs(kind, key, user, data, run_at, created) VALUES(?,?,?,?,?,?)",
                      (kind, key, user, json.dumps(data or {}), time.time() + delay, time.time()))


def load_case(mid):
    p = file_path(f"{mid}.case")
    if not p.exists():
        return {"facts": {}, "answers": {}, "extra": [], "summary": "", "reading": [], "gmail_draft": None, "client_draft": None}
    return json.loads(read_file(f"{mid}.case"))


def save_case(mid, case):
    write_file(f"{mid}.case", json.dumps(case, ensure_ascii=False).encode())


def delete_matter(mid):
    for r in all_("SELECT id FROM papers WHERE matter=?", mid):
        file_path(r["id"] + ".paper").unlink(missing_ok=True)
    for r in all_("SELECT no FROM versions WHERE matter=?", mid):
        file_path(f"{mid}.v{r['no']}").unlink(missing_ok=True)
    file_path(f"{mid}.case").unlink(missing_ok=True)
    with tx() as c:
        for t, col in (("papers", "matter"), ("versions", "matter"), ("events", "matter"), ("matters", "id")):
            c.execute(f"DELETE FROM {t} WHERE {col}=?", (mid,))
        c.execute("DELETE FROM jobs WHERE key IN (?,?)", (f"draft:{mid}", f"finish:{mid}"))
