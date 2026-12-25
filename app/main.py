"""The web app: sign in with Google, the dashboard's API, and the built dashboard itself."""
import json
import logging
import re
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from . import agent, config, db, facts as F, google
from .claude import CannotRead, Unavailable

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
WEB = Path(__file__).parent.parent / "web" / "dist"


@asynccontextmanager
async def life(app):
    bad = config.problems()
    if bad:
        raise SystemExit("The app can't start yet:\n- " + "\n- ".join(bad))
    if config.setup():
        logging.warning("Not set up yet. Open %s to see what is missing.", config.BASE_URL)
    db.init()
    if config.DEMO_MODE:
        from . import demo
        demo.seed()
    agent.start()
    yield
    agent.stop.set()


app = FastAPI(title="Section 14 Desk", docs_url=None, redoc_url=None, openapi_url=None, lifespan=life)


@app.middleware("http")
async def guard(request: Request, call_next):
    # Changes must come from our own page: other sites can't add this header without the browser asking us first.
    if request.method not in ("GET", "HEAD") and request.headers.get("x-desk") != "1":
        return JSONResponse({"detail": "This request didn't come from the dashboard."}, 403)
    r = await call_next(request)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "same-origin")
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
                         "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
    if config.HTTPS:
        r.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if request.url.path.startswith("/api"):
        r.headers["Cache-Control"] = "no-store"
    return r


app.add_middleware(SessionMiddleware, secret_key=config.APP_SECRET or secrets.token_hex(32), session_cookie="desk", max_age=14 * 86400, same_site="lax", https_only=config.HTTPS)


# ---------- who is asking ----------
def me(request: Request):
    uid = request.session.get("uid")
    u = db.one("SELECT * FROM users WHERE id=?", uid) if uid else None
    if not u or u["session"] != request.session.get("v") or not (config.DEMO_MODE or config.allowed(u["email"])):
        raise HTTPException(401, "Please sign in.")
    return u


def mine(mid: str, u=Depends(me)):
    m = db.one("SELECT * FROM matters WHERE id=? AND user=?", mid, u["id"])
    if not m:
        raise HTTPException(404, "That matter isn't here any more.")
    return m


def idle(m):
    if m["status"] == "working":
        raise HTTPException(409, "The agent is working on this matter. Try again when it finishes.")


# ---------- sign in ----------
@app.get("/auth/google")
def auth_start(request: Request):
    if config.DEMO_MODE:
        return RedirectResponse("/")
    if config.setup():
        return RedirectResponse("/?problem=" + quote("This site isn't set up yet."))
    url, state, verifier = google.start()
    request.session["oauth"] = [state, verifier, int(time.time())]
    return RedirectResponse(url)


@app.get("/auth/callback")
def auth_done(request: Request, code: str = "", state: str = "", error: str = ""):
    want = request.session.pop("oauth", None)
    back = lambda why: RedirectResponse("/?problem=" + quote(why))
    if error:
        return back("Google sign-in was cancelled.")
    if config.setup():
        return back("This site isn't set up yet.")
    if not want or not code or not secrets.compare_digest(want[0], state) or time.time() - want[2] > 900:
        return back("That sign-in link was too old. Please try again.")
    try:
        token, who = google.finish(code, want[1])
    except google.Reconnect as e:
        return back(str(e))
    except Exception:
        logging.exception("sign-in")
        return back("Google can't be reached just now. Please try again.")
    email = (who.get("email") or "").lower()
    if not email or not who.get("email_verified") or not config.allowed(email):
        google.revoke(token)
        return back("This Google account isn't on the list for this site. Ask the person who runs it to add you.")
    granted = token.get("scope", "").split()
    row = db.one("SELECT * FROM users WHERE email=?", email)
    if not (google.READ_SCOPE in granted and google.DRAFT_SCOPE in granted):
        return back("Gmail wasn't connected, because a permission box was left empty. Please try again and tick both Gmail boxes.")
    if row and not token.get("refresh_token"):
        token["refresh_token"] = (db.unseal(row["token"]) or {}).get("refresh_token")
    if not token.get("refresh_token"):
        return back("Google didn't give lasting access. Remove this app at myaccount.google.com/permissions, then try again.")
    uid = row["id"] if row else db.new_id()
    if row:
        db.run("UPDATE users SET token=?, gmail='on', name=? WHERE id=?", db.seal(token), who.get("name", ""), uid)
    else:
        db.run("INSERT INTO users(id, email, name, token, gmail, created) VALUES(?,?,?,?,'on',?)", uid, email, who.get("name", ""), db.seal(token), time.time())
    db.event(uid, "mail", "Gmail is connected.")
    request.session.update(uid=uid, v=db.one("SELECT session FROM users WHERE id=?", uid)["session"])
    return RedirectResponse("/")


@app.post("/api/demo")
def enter_demo(request: Request):
    if not config.DEMO_MODE:
        raise HTTPException(404)
    u = db.one("SELECT * FROM users LIMIT 1")
    request.session.update(uid=u["id"], v=u["session"])
    return {"ok": True}


@app.post("/api/signout")
def sign_out(request: Request, everywhere: bool = False):
    if everywhere and request.session.get("uid"):
        db.run("UPDATE users SET session=session+1 WHERE id=?", request.session["uid"])
    request.session.clear()
    return {"ok": True}


@app.get("/healthz")
def health():
    db.one("SELECT 1")
    return {"ok": True}


# ---------- the desk ----------
@app.get("/api/me")
def whoami(request: Request):
    try:
        u = me(request)
    except HTTPException:
        return {"user": None, "demo": config.DEMO_MODE, "setup": config.setup()}
    return {"user": {"email": u["email"], "name": u["name"]}, "demo": config.DEMO_MODE}


def card(m):
    out = {k: m[k] for k in ("id", "status", "stage", "error", "title", "sender", "created", "updated", "archived")}
    case = db.load_case(m["id"])
    fs = case["facts"]
    rows = agent.paper_rows(m["id"])
    qs = agent.questions_for(case, rows) if fs else []
    first = F.earliest_filing(fs) if fs else None
    out.update(loan_id=F.val(fs, "loan.id"), dues=F.display("dues.amount", F.val(fs, "dues.amount")), district=F.val(fs, "prayer.district_hi"),
               papers=len(rows), questions=sum(not q["answered"] for q in qs), asked=len(qs),
               notice=F.served_on(fs)[0].isoformat() if first else "", file_from=first.isoformat() if first else "",
               version=db.one("SELECT MAX(no) n FROM versions WHERE matter=?", m["id"])["n"] or 0)
    return out


@app.get("/api/desk")
def desk(u=Depends(me)):
    st = db.settings(u)
    q = "SELECT * FROM events WHERE user=? "
    return {
        "agent": {"gmail": u["gmail"], "watching": st["watching"] and st["consent"], "last_scan": u["last_scan"], "next_scan": u["next_scan"], "every": config.SCAN_MINUTES,
                  "busy": bool(db.one("SELECT 1 FROM jobs WHERE user=? AND kind IN ('scan','draft')", u["id"])), "senders": len(st["senders"]), "now": time.time(),
                  "scans": [e["at"] for e in db.all_(q + "AND kind='scan' AND at>? ORDER BY id DESC LIMIT 48", u["id"], time.time() - 86400)]},
        "matters": [card(m) for m in db.all_("SELECT * FROM matters WHERE user=? ORDER BY archived, updated DESC LIMIT 200", u["id"])],
        "held": [{"id": r["id"], "from": r["sender"], "subject": r["subject"], "files": json.loads(r["files"]), "at": r["at"]}
                 for r in db.all_("SELECT * FROM messages WHERE user=? AND state='held' ORDER BY at DESC LIMIT 30", u["id"])],
        "events": [{k: e[k] for k in ("id", "matter", "kind", "text", "at")} for e in db.all_(q + "ORDER BY id DESC LIMIT 40", u["id"])],
    }


@app.post("/api/scan")
def scan_now(u=Depends(me)):
    st = db.settings(u)
    if u["gmail"] != "on":
        raise HTTPException(409, "Connect Gmail first.")
    if not st["consent"]:
        raise HTTPException(409, "Turn on watching in Settings first.")
    db.run("UPDATE users SET next_scan=? WHERE id=?", time.time() + config.SCAN_MINUTES * 60, u["id"])
    db.enqueue("scan", f"scan:{u['id']}", u["id"])
    agent.wake.set()
    return {"ok": True}


class Held(BaseModel):
    action: str = Field(pattern="^(take|trust|ignore)$")


@app.post("/api/held/{message_id}")
def held(message_id: str, body: Held, u=Depends(me)):
    r = db.one("SELECT * FROM messages WHERE user=? AND id=? AND state='held'", u["id"], message_id)
    if not r:
        raise HTTPException(404, "That email has already been dealt with.")
    if body.action == "ignore":
        db.run("UPDATE messages SET state='ignored' WHERE user=? AND id=?", u["id"], message_id)
        return {"ok": True}
    agent.approve(u["id"], message_id)
    if body.action == "trust":
        st = db.settings(u)
        if r["sender"] and r["sender"] not in st["senders"]:
            st["senders"].append(r["sender"])
            db.run("UPDATE users SET settings=? WHERE id=?", json.dumps(st), u["id"])
    agent.wake.set()
    return {"ok": True}


# ---------- papers ----------
async def take_files(files):
    out, total = [], 0
    if len(files) > 40:
        raise HTTPException(413, "Please add at most 40 files at a time.")
    for f in files:
        data = await f.read(agent.intake.LIMIT + 1)
        total += len(data)
        if total > agent.intake.LIMIT * 5:
            raise HTTPException(413, "These files are too large together. Add them in smaller groups.")
        out.append((f.filename or "paper", data))
    return out


@app.post("/api/matters")
async def upload(files: list[UploadFile] = File(...), note: str = Form(""), u=Depends(me)):
    if agent.over_limit(u["id"]):
        raise HTTPException(429, "Today's limit of new matters is reached. Try again tomorrow.")
    data = await take_files(files)
    mid = agent.new_matter(u["id"], agent.intake.safe_name(data[0][0]), body=note[:6000])
    agent.add_papers(mid, data)
    db.event(u["id"], "paper", f"{len(data)} file{'s' * (len(data) != 1)} uploaded.", mid)
    db.enqueue("draft", f"draft:{mid}", u["id"], {"mid": mid, "why": "Papers read"})
    agent.wake.set()
    return {"id": mid}


@app.post("/api/matters/{mid}/papers")
async def more_papers(files: list[UploadFile] = File(...), m=Depends(mine), u=Depends(me)):
    idle(m)
    n = agent.add_papers(m["id"], await take_files(files))
    if n:
        agent.stage(m["id"], "Waiting to start")
        db.event(u["id"], "paper", f"{n} paper{'s' * (n != 1)} added.", m["id"])
        db.enqueue("draft", f"draft:{m['id']}", u["id"], {"mid": m["id"], "why": "New papers read"})
        agent.wake.set()
    return {"added": n}


@app.delete("/api/papers/{pid}")
def remove_paper(pid: str, u=Depends(me)):
    p = db.one("SELECT p.*, m.status FROM papers p JOIN matters m ON m.id=p.matter WHERE p.id=? AND m.user=?", pid, u["id"])
    if not p:
        raise HTTPException(404, "That paper isn't here any more.")
    idle(p)
    db.run("DELETE FROM papers WHERE id=?", pid)
    db.file_path(pid + ".paper").unlink(missing_ok=True)
    db.event(u["id"], "edit", f"Paper removed: {p['name']}. Press Read again to update the facts.", p["matter"])
    return {"ok": True}


@app.get("/api/papers/{pid}")
def see_paper(pid: str, u=Depends(me)):
    p = db.one("SELECT p.* FROM papers p JOIN matters m ON m.id=p.matter WHERE p.id=? AND m.user=?", pid, u["id"])
    if not p:
        raise HTTPException(404, "That paper isn't here any more.")
    show = p["mime"] in ("application/pdf", "image/jpeg", "text/plain")
    mime = {"text/plain": "text/plain; charset=utf-8"}.get(p["mime"], p["mime"]) if show else "application/octet-stream"
    head = {"Content-Disposition": f"{'inline' if show else 'attachment'}; filename*=UTF-8''{quote(p['name'])}"}
    if p["mime"] != "application/pdf":  # the browser's PDF viewer doesn't work inside a sandbox
        head["Content-Security-Policy"] = "sandbox; default-src 'none'; img-src 'self'"
    return Response(db.read_file(pid + ".paper"), media_type=mime, headers=head)


# ---------- one matter ----------
@app.get("/api/matters/{mid}")
def matter(m=Depends(mine)):
    case = db.load_case(m["id"])
    fs = case["facts"]
    rows = agent.paper_rows(m["id"])
    kinds = agent.paper_kinds(rows)
    others = []
    if fs:
        for o in db.all_("SELECT id FROM matters WHERE user=? AND id<>? AND archived=0 ORDER BY updated DESC LIMIT 100", m["user"], m["id"]):
            others.append(F.val(db.load_case(o["id"])["facts"], "loan.id"))
    papers = []
    for r in rows:
        got = db.unseal(r["readings"]) or {}
        papers.append({"id": r["id"], "name": r["name"], "pages": r["pages"], "size": r["size"], "problem": r["problem"], "read": bool(got),
                       "parts": [{"kind": F.PAPER_KINDS[p["kind"]], "from": p["first_page"], "to": p["last_page"], "legibility": p["legibility"]} for p in got.get("parts", [])],
                       "unreadable": got.get("unreadable_pages", [])})
    chk = F.checks(fs, kinds, others=others) if fs else []
    if case.get("about", {}).get("several"):
        chk.insert(0, {"level": "fail", "title": "These papers belong to more than one loan", "detail": "The draft uses only one of them. Start a separate matter for the other.", "path": None})
    a, b = F.missing_papers(kinds)
    vs = [{"no": v["no"], "why": v["why"], "at": v["created"], "layout": json.loads(v["layout"]) if v["layout"] else None}
          for v in db.all_("SELECT * FROM versions WHERE matter=? ORDER BY no DESC", m["id"])]
    return {**card(m), "subject": m["subject"], "summary": case["summary"],
            "facts": [{"path": p, "label": F.label(p), "short": F.field(p)[0], "kind": F.field(p)[1], "choices": F.field(p)[2], "required": F.field(p)[3],
                       "shown": F.display(p, f["v"]), "words": F.words_for(f["v"]) if F.field(p)[1] == "money" else "", **f} for p, f in fs.items()],
            "questions": agent.questions_for(case, rows) if fs else [], "checks": chk, "lawyer": F.wording_changes(fs) + F.LAWYER_LIST if fs else [],
            "papers": papers, "missing": {"draft": a, "filing": b}, "versions": vs, "talk": case.get("talk", [])[-30:],
            "client_text": agent.client_text(case, rows) if m["sender"] and fs else "", "client_drafted": bool(case.get("client_draft")),
            "in_gmail": bool(case.get("gmail_draft")),
            "events": [{k: e[k] for k in ("id", "kind", "text", "at")} for e in db.all_("SELECT * FROM events WHERE matter=? ORDER BY id DESC LIMIT 60", m["id"])]}


@app.get("/api/matters/{mid}/reading")
def reading(m=Depends(mine)):
    return {"version": db.one("SELECT MAX(no) n FROM versions WHERE matter=?", m["id"])["n"] or 0, "sections": db.load_case(m["id"]).get("reading") or []}


@app.get("/api/matters/{mid}/word")
def word(version: int = 0, m=Depends(mine)):
    v = db.one("SELECT no FROM versions WHERE matter=? AND no=?", m["id"], version) if version else db.one("SELECT MAX(no) no FROM versions WHERE matter=?", m["id"])
    if not v or not v["no"]:
        raise HTTPException(404, "There's no Word file yet.")
    name = agent.file_name(m["title"])
    return Response(db.read_file(f"{m['id']}.v{v['no']}"), media_type=agent.DOCX, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


def change(m, changes, confirm=(), why="Facts changed"):
    """Apply a person's changes. They win over anything the agent reads later."""
    idle(m)
    with agent.locks[m["id"]]:
        case = db.load_case(m["id"])
        fs = case["facts"]
        if not fs:
            raise HTTPException(409, "There are no facts to change yet.")
        done = []
        for path, value in changes.items():
            if path not in fs:
                raise HTTPException(400, "That fact isn't in this draft any more.")
            v = F.clean(path, value)
            fs[path] = {**fs[path], "v": v, "state": "ok" if v else "missing", "note": "", "by": "you"}
            done.append(F.label(path))
        for path in confirm:
            if path in fs and fs[path]["v"]:
                fs[path] = {**fs[path], "state": "ok", "note": "", "by": "you"}
                done.append(F.label(path))
        agent.rebuild(m["user"], m["id"], case, f"{why}: {', '.join(done[:4])}{'…' if len(done) > 4 else ''}" if done else why, soon=False)


class Edit(BaseModel):
    changes: dict[str, str] = Field(default_factory=dict, max_length=60)
    confirm: list[str] = Field(default_factory=list, max_length=200)


@app.post("/api/matters/{mid}/facts")
def edit(body: Edit, m=Depends(mine)):
    change(m, body.changes, body.confirm, "Changed by you" if body.changes else "Confirmed by you")
    return {"ok": True}


class Answer(BaseModel):
    id: str = Field(max_length=200)
    value: str = Field(max_length=1000)


@app.post("/api/matters/{mid}/answer")
def answer(body: Answer, m=Depends(mine)):
    idle(m)
    with agent.locks[m["id"]]:
        case = db.load_case(m["id"])
        q = next((q for q in agent.questions_for(case, agent.paper_rows(m["id"])) if q["id"] == body.id), None)
        if not q:
            raise HTTPException(404, "That question isn't open any more.")
        if q["path"]:
            old = F.val(case["facts"], q["path"])
            same = [q["path"]]
            if body.id.startswith("spell:"):  # one answer fixes the same name everywhere
                same = [p for p, f in case["facts"].items() if p.endswith("_hi") and f["v"] == old]
            change(m, {p: body.value for p in same}, why="Answered")
        else:
            case["answers"][body.id] = body.value.strip()
            agent.rebuild(m["user"], m["id"], case, "A question was answered", soon=False)
    return {"ok": True}


class Shape(BaseModel):
    op: str
    kind: str
    index: int | None = None


@app.post("/api/matters/{mid}/shape")
def shape(body: Shape, m=Depends(mine)):
    idle(m)
    with agent.locks[m["id"]]:
        case = db.load_case(m["id"])
        if not case["facts"]:
            raise HTTPException(409, "There are no facts to change yet.")
        case["facts"] = F.shape(case["facts"], body.op, body.kind, body.index)
        case["shaped"] = True
        one = "borrower" if body.kind == "borrowers" else "property"
        agent.rebuild(m["user"], m["id"], case, f"You {'added' if body.op == 'add' else 'removed'} a {one}", soon=False)
    return {"ok": True}


class Say(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@app.post("/api/matters/{mid}/tell")
def tell(body: Say, m=Depends(mine)):
    """Plain-language corrections. Claude only proposes fact changes: they pass the same checks as typed ones."""
    idle(m)
    case = db.load_case(m["id"])
    fs = case["facts"]
    if not fs:
        raise HTTPException(409, "There are no facts to change yet.")
    notes, _ = agent.all_notes(m["id"])
    got = agent.brain.instruct(body.text, {p: F.display(p, f["v"]) for p, f in fs.items()}, [{k: v for k, v in n.items() if k != "paper_id"} for n in notes])
    good, reply = {}, got["reply"][:1200]
    for c in got["changes"][:40]:
        if c["path"] not in fs:
            continue
        try:
            v = F.clean(c["path"], c["value"])
        except F.BadValue as e:
            reply += f" {e}"
            continue
        if v != fs[c["path"]]["v"]:
            good[c["path"]] = c["value"]
    with agent.locks[m["id"]]:
        case = db.load_case(m["id"])
        changed = [{"label": F.label(p), "from": F.display(p, F.val(case["facts"], p)), "to": F.display(p, F.clean(p, v)), "path": p} for p, v in good.items() if p in case["facts"]]
        case.setdefault("talk", []).extend([{"who": "you", "text": body.text, "at": time.time()}, {"who": "agent", "text": reply, "changed": changed, "at": time.time()}])
        case["talk"] = case["talk"][-60:]
        db.save_case(m["id"], case)
        if changed:
            change(m, {c["path"]: good[c["path"]] for c in changed}, why="You told the agent")
    return {"reply": reply, "changed": changed}


@app.post("/api/matters/{mid}/again")
def again(m=Depends(mine)):
    idle(m)
    agent.stage(m["id"], "Waiting to start")
    db.enqueue("draft", f"draft:{m['id']}", m["user"], {"mid": m["id"], "why": "Papers read again"})
    agent.wake.set()
    return {"ok": True}


class Mail(BaseModel):
    text: str = Field(min_length=1, max_length=6000)


@app.post("/api/matters/{mid}/client-draft")
def to_client(body: Mail, m=Depends(mine)):
    agent.client_draft(m["user"], m["id"], body.text)
    return {"ok": True}


class Archive(BaseModel):
    archived: bool


@app.post("/api/matters/{mid}/archive")
def archive(body: Archive, m=Depends(mine)):
    db.run("UPDATE matters SET archived=? WHERE id=?", int(body.archived), m["id"])
    return {"ok": True}


@app.delete("/api/matters/{mid}")
def delete(m=Depends(mine)):
    idle(m)
    with agent.locks[m["id"]]:
        db.delete_matter(m["id"])
    db.event(m["user"], "edit", "A matter and its papers were deleted.")
    return {"ok": True}


# ---------- settings ----------
class Settings(BaseModel):
    senders: list[str] = Field(max_length=200)
    watching: bool
    consent: bool
    internal_draft: bool
    lookback_days: int = Field(ge=1, le=30)


@app.get("/api/settings")
def get_settings(u=Depends(me)):
    return {**db.settings(u), "email": u["email"], "gmail": u["gmail"], "every": config.SCAN_MINUTES}


@app.put("/api/settings")
def put_settings(body: Settings, u=Depends(me)):
    clean = []
    for s in body.senders:
        s = s.strip().lower()
        if not s:
            continue
        if not re.fullmatch(r"([a-z0-9._%+\-]+)?@[a-z0-9\-]+(\.[a-z0-9\-]+)+", s):
            raise HTTPException(400, f"“{s[:60]}” isn't an email address. Use name@company.com, or @company.com for everyone there.")
        if s in ("@gmail.com", "@yahoo.com", "@outlook.com", "@hotmail.com", "@rediffmail.com", "@yahoo.in", "@yahoo.co.in"):
            raise HTTPException(400, f"{s} would let anyone in. Add the full address instead.")
        if s not in clean:
            clean.append(s)
    if body.watching and not body.consent:
        raise HTTPException(400, "Please tick the box about your clients' agreement before turning on watching.")
    if body.watching and not clean:
        raise HTTPException(400, "Add at least one client's email address to watch.")
    was = db.settings(u)
    new = {**body.model_dump(), "senders": clean}
    db.run("UPDATE users SET settings=? WHERE id=?", json.dumps(new), u["id"])
    if new["watching"] and (not was["watching"] or set(clean) - set(was["senders"])):
        if set(clean) - set(was["senders"]):  # look back again, so a newly added client's recent emails aren't missed
            db.run("UPDATE users SET last_ok=NULL WHERE id=?", u["id"])
            db.run(f"DELETE FROM messages WHERE user=? AND state='held' AND sender IN ({','.join('?' * len(clean))})", u["id"], *clean)
        db.run("UPDATE users SET next_scan=0 WHERE id=?", u["id"])
    return {**new, "email": u["email"], "gmail": u["gmail"], "every": config.SCAN_MINUTES}


@app.post("/api/disconnect")
def disconnect(u=Depends(me)):
    if u["token"] and not config.DEMO_MODE:
        google.revoke(db.unseal(u["token"]))
    db.run("UPDATE users SET token=NULL, gmail='off' WHERE id=?", u["id"])
    db.event(u["id"], "mail", "Gmail is disconnected. Nothing is being watched.")
    return {"ok": True}


# ---------- plain-language errors ----------
@app.exception_handler(F.BadValue)
def bad_value(_, e):
    return JSONResponse({"detail": str(e)}, 400)


@app.exception_handler(CannotRead)
def cannot(_, e):
    return JSONResponse({"detail": str(e)}, 409)


@app.exception_handler(Unavailable)
@app.exception_handler(google.Busy)
def busy(_, e):
    return JSONResponse({"detail": f"{e} Please try again in a minute."}, 503)


@app.exception_handler(google.Reconnect)
def reconnect(_, e):
    return JSONResponse({"detail": f"{e} Connect Gmail again in Settings."}, 409)


# ---------- the dashboard's files ----------
@app.get("/{path:path}")
def site(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    f = (WEB / path).resolve()
    if path and f.is_relative_to(WEB) and f.is_file():
        return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else None)
    if not (WEB / "index.html").exists():
        return Response("The dashboard isn't built yet. Run: cd web && npm install && npm run build", 503)
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
