"""The agent: watches a mailbox, reads papers, settles facts, writes the Word file and keeps the Gmail draft up to date."""
import base64
import hashlib
import json
import logging
import re
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from email.message import EmailMessage

from . import config, db, docx_check, docx_fill, facts as F, intake
from .google import Busy, Gmail, Reconnect

if config.DEMO_MODE:
    from . import demo as brain
    from .demo import DemoGmail as Gmail  # noqa: F811
else:
    from . import claude as brain
from .claude import CannotRead, Unavailable

log = logging.getLogger("desk.agent")
locks = defaultdict(threading.RLock)  # one per matter
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
INTERNAL = "INTERNAL - DO NOT SEND"
KEEP_VERSIONS = 30
LEGAL_WORDS = '{sarfaesi "section 14" "13(2)" "demand notice" "loan agreement" "sanction letter" patta filename:patta filename:notice}'


def stage(mid, text):
    db.run("UPDATE matters SET status='working', stage=?, error='', updated=? WHERE id=?", text, time.time(), mid)


def paper_rows(mid):
    return db.all_("SELECT * FROM papers WHERE matter=? ORDER BY created, rowid", mid)


def paper_kinds(rows):
    return [{"kind": k} for r in rows for k in json.loads(r["kinds"])]


# ---------- taking papers in ----------
def new_matter(user, title, thread=None, sender="", subject="", body=""):
    mid = db.new_id()
    now = time.time()
    db.run("INSERT INTO matters(id, user, thread, status, stage, title, sender, subject, body, created, updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
           mid, user, thread, "working", "Waiting to start", title[:160], sender, subject[:300], db.seal(body), now, now)
    return mid


def over_limit(user):
    return db.one("SELECT COUNT(*) n FROM matters WHERE user=? AND created>?", user, time.time() - 86400)["n"] >= config.DAILY_LIMIT


def add_papers(mid, files):
    """files: [(name, bytes)]. The same file twice is kept once. Returns how many new papers were added."""
    have = {r["sha"] for r in paper_rows(mid)}
    n = 0
    for name, data in files:
        for p in intake.accept(name, data):
            sha = hashlib.sha256(p["data"] or p["name"].encode()).hexdigest()
            if sha in have:
                continue
            have.add(sha)
            pid = db.new_id()
            db.write_file(pid + ".paper", p["data"])
            db.run("INSERT INTO papers(id, matter, name, mime, size, pages, sha, problem, created) VALUES(?,?,?,?,?,?,?,?,?)",
                   pid, mid, p["name"], p["mime"], len(p["data"]), p["pages"], sha, p["problem"], time.time())
            n += 1
    return n


# ---------- reading and settling ----------
def read_papers(mid):
    rows = [r for r in paper_rows(mid) if not r["problem"]]
    if sum(r["pages"] for r in rows) > config.MAX_PAGES:
        raise CannotRead(f"These papers come to more than {config.MAX_PAGES} pages. Remove the ones that aren't needed and try again.")
    todo = [r for r in rows if not r["readings"]]
    if not todo:
        return
    done = 0
    stage(mid, f"Reading paper 1 of {len(todo)}")

    def work(r):
        paper = {"mime": r["mime"], "pages": r["pages"], "data": db.read_file(r["id"] + ".paper")}
        out = {"parts": [], "notes": [], "unreadable_pages": []}
        for data, mime, offset in intake.chunks(paper):
            got = brain.read(data, mime, r["name"])
            for p in got["parts"]:
                p["first_page"] += offset
                p["last_page"] += offset
            for n in got["notes"]:
                n["page"] = min(max(1, n["page"] + offset), max(1, r["pages"]))
            out["parts"] += got["parts"]
            out["notes"] += got["notes"]
            out["unreadable_pages"] += [x + offset for x in got["unreadable_pages"]]
        return r["id"], out

    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(work, r) for r in todo]
        first = None
        for j in jobs:  # keep what was read, even when another paper fails, so a retry doesn't pay twice
            try:
                pid, out = j.result()
            except Exception as e:
                first = first or e
                continue
            kinds = list(dict.fromkeys(p["kind"] for p in out["parts"]))
            db.run("UPDATE papers SET readings=?, kinds=? WHERE id=?", db.seal(out), json.dumps(kinds), pid)
            done += 1
            stage(mid, f"Reading paper {min(done + 1, len(todo))} of {len(todo)}")
        if first:
            raise first


def all_notes(mid):
    notes, papers = [], []
    for r in paper_rows(mid):
        got = db.unseal(r["readings"])
        if not got:
            continue
        papers.append({"name": r["name"], "contains": [{k: p[k] for k in ("kind", "title", "first_page", "last_page", "legibility")} for p in got["parts"]]})
        for n in got["notes"]:
            notes.append({"no": len(notes) + 1, "paper": r["name"], "paper_id": r["id"], **n})
    return notes, papers


def to_facts(s, notes):
    by_no = {n["no"]: n for n in notes}
    out = {}

    def put(path, v, always_check=False):
        src = [{"paper": by_no[i]["paper_id"], "name": by_no[i]["paper"], "page": by_no[i]["page"], "quote": by_no[i]["exact_words"][:300]}
               for i in v["from_notes"][:4] if i in by_no]
        try:
            value = F.clean(path, v["value"])
            note = v["note"]
        except F.BadValue:
            value, note = "", f"The papers seem to say “{v['value'][:60]}”, but that can't be used as it is."
        state = "missing" if not value else "ok" if v["sure"] and not always_check else "check"
        if state == "ok" and not src and F.field(path)[1] != "choice":
            state, note = "check", note or "No page was given for this."
        out[path] = F.make(value, state, note, src)

    for path, key in {"loan.id": "loan_id", "loan.date": "loan_date", "loan.amount": "loan_amount", "loan.npa_date": "npa_date",
                      "dues.amount": "dues_amount", "dues.date": "dues_date", "notice.date": "notice_date", "notice.mode": "notice_mode",
                      "notice.served_date": "notice_served_date", "notice.returned": "notice_returned", "lender.name": "lender_name",
                      "lender.branch": "lender_branch", "lender.registered_office": "lender_registered_office",
                      "lender.corporate_office": "lender_corporate_office", "main.title": "main_borrower_title"}.items():
        put(path, s[key])
    put("main.name_hi", s["main_borrower_hi"], True)
    put("prayer.district_hi", s["prayer_district_hi"], True)
    for i, b in enumerate(s["borrowers"][:F.MAX_BORROWERS]):
        for k in F.BORROWER_KEYS:
            put(f"borrowers.{i}.{k}", b[k])
    for i, p in enumerate(s["properties"][:F.MAX_PROPERTIES]):
        for j, o in enumerate(p["owners"][:F.MAX_OWNERS]):
            for k in F.OWNER_KEYS:
                put(f"properties.{i}.owners.{j}.{k}", o[k], k.endswith("_hi"))
        for k in F.PROPERTY_KEYS:
            put(f"properties.{i}.{k}", p[k])
    for k in ("lender.registered_office", "lender.corporate_office"):
        if not out[k]["v"]:
            out[k] = F.make(F.LENDER_ADDRESS, "check", "The papers don't give it. This is the address in the template.")
    return out


def draft(user, mid, why):
    """The whole job for one matter: read what is new, settle everything again, write the file."""
    with locks[mid]:
        m = db.one("SELECT * FROM matters WHERE id=?", mid)
        if not m:
            return
        read_papers(mid)
        notes, papers = all_notes(mid)
        if not notes:
            rows = paper_rows(mid)
            bad = next((f"{r['name']}: {r['problem']}" for r in rows if r["problem"]), "")
            raise CannotRead(bad or "None of these papers has facts for a Section 14 draft.")
        stage(mid, "Comparing the papers")
        case = db.load_case(mid)
        kept = {p: f for p, f in case["facts"].items() if f["by"] == "you"}
        confirmed = {p: F.display(p, f["v"]) for p, f in kept.items()}
        if case.get("shaped"):
            confirmed["number of borrowers"] = F.count(case["facts"], "borrowers")
            confirmed["number of properties"] = F.count(case["facts"], "properties")
        plain = [{k: v for k, v in n.items() if k != "paper_id"} for n in notes]
        s = brain.reconcile(plain, papers, db.unseal(m["body"], "") or "", confirmed)
        new = to_facts(s, notes)
        for p, f in kept.items():
            if p in new or "." in p and not re.search(r"\d", p):
                new[p] = f
        case["facts"] = F.complete(new)
        case["summary"] = s["summary"][:600]
        case["about"] = {"section14": s["is_section14"], "several": s["several_loans"]}
        case["extra"] = [{"text": q["text"][:400], "suggest": q["suggested_answer"][:300], "path": None} for q in s["questions"][:12]]
        name = next((F.val(new, p) for p in ("borrowers.0.name",) if F.val(new, p)), "")
        if name:
            db.run("UPDATE matters SET title=? WHERE id=?", name[:160], mid)
        stage(mid, "Writing the Word file")
        rebuild(user, mid, case, why)


# ---------- writing ----------
def questions_for(case, rows):
    return F.questions(case["facts"], case["answers"], case["extra"], paper_kinds(rows))


def rebuild(user, mid, case, why, soon=True):
    """Write the file from the facts, prove it, and store it as the next version. Runs in well under a second."""
    fs = case["facts"] = F.complete(case["facts"])
    rows = paper_rows(mid)
    block = ""
    if not case.get("about", {}).get("section14", True):
        block = "These papers don't look like a Section 14 matter."
    elif F.val(fs, "lender.name") and not F.lender_known(fs):
        block = f"The lender is {F.val(fs, 'lender.name')}. The template holds only Cholamandalam's approved details, so no draft was made."
    if block:
        case["reading"] = []
        db.save_case(mid, case)
        db.run("UPDATE matters SET status='blocked', stage='', error=?, updated=? WHERE id=?", block, time.time(), mid)
        db.event(user, "stop", block, mid)
        return
    data, reading = docx_fill.fill(fs)
    bad = docx_check.verify(data, reading, fs)
    if bad:
        log.error("draft %s failed its own checks: %s", mid, [b.split(":")[0] for b in bad][:8])
        raise CannotRead("The Word file didn't pass its own checks, so it wasn't saved. The facts are kept. Please report this.")
    no = (db.one("SELECT MAX(no) n FROM versions WHERE matter=?", mid)["n"] or 0) + 1
    db.write_file(f"{mid}.v{no}", data)
    db.run("INSERT INTO versions(matter, no, why, verified, created) VALUES(?,?,?,?,?)", mid, no, why[:300], "yes", time.time())
    old = db.all_("SELECT no FROM versions WHERE matter=? AND no<=?", mid, no - KEEP_VERSIONS)
    for r in old:
        db.file_path(f"{mid}.v{r['no']}").unlink(missing_ok=True)
        db.run("DELETE FROM versions WHERE matter=? AND no=?", mid, r["no"])
    case["reading"] = reading
    db.save_case(mid, case)
    left = sum(not q["answered"] for q in questions_for(case, rows))
    db.run("UPDATE matters SET status=?, stage='', error='', updated=? WHERE id=?", "answers" if left else "ready", time.time(), mid)
    db.event(user, "draft", f"{why}. Draft {no} is written" + (f", with {left} question{'s' * (left != 1)} left." if left else " and ready for the lawyer."), mid)
    db.enqueue("finish", f"finish:{mid}", user, {"mid": mid}, 0 if soon else 40)


def finish(user, mid):
    """Slower work after a draft: look at the pages, then create or replace the Gmail draft."""
    v = db.one("SELECT MAX(no) n FROM versions WHERE matter=?", mid)
    if not v or not v["n"]:
        return
    data = db.read_file(f"{mid}.v{v['n']}")
    db.run("UPDATE versions SET layout=? WHERE matter=? AND no=?", json.dumps(docx_check.pages(data)), mid, v["n"])
    u = db.one("SELECT * FROM users WHERE id=?", user)
    if u["gmail"] == "on" and db.settings(u)["internal_draft"]:
        with locks[mid]:
            m = db.one("SELECT * FROM matters WHERE id=?", mid)
            case = db.load_case(mid)
            msg = internal_message(u["email"], m, case, paper_rows(mid), data)
            draft_id = Gmail(user).save_draft(msg, draft_id=case.get("gmail_draft"))
            first = not case.get("gmail_draft")
            case["gmail_draft"] = draft_id
            db.save_case(mid, case)
        if first:
            db.event(user, "mail", "An internal Gmail draft holds the Word file and the questions.", mid)


# ---------- the drafts left in Gmail ----------
def file_name(title):
    return f"Section 14 - {intake.safe_name(title)[:80].strip(' .') or 'client'}.docx"


def key_facts(fs):
    rows = [("Borrowers", ", ".join(F.val(fs, f"borrowers.{i}.name", "?") for i in range(F.count(fs, "borrowers"))))]
    rows += [(F.label(p), F.display(p, F.val(fs, p)) or "missing") for p in ("loan.id", "loan.date", "loan.amount", "loan.npa_date", "dues.amount", "dues.date", "notice.date")]
    return rows


def internal_message(to, m, case, rows, data):
    fs = case["facts"]
    qs = [q for q in questions_for(case, rows) if not q["answered"]]
    draft_missing, filing_missing = F.missing_papers(paper_kinds(rows))
    first = F.earliest_filing(fs)
    L = ["This is an internal draft. Please don't send it.", ""]
    if first and date.today() < first:
        L += [f"DO NOT FILE BEFORE {first:%d-%m-%Y}. 60 days from the notice haven't passed.", ""]
    L += ["Key facts", *[f"- {a}: {b}" for a, b in key_facts(fs)], ""]
    if qs:
        L += ["Questions", *[f"{i}. {q['text']}" + (f" Suggested answer: {F.display(q['path'], q['suggest']) if q['path'] else q['suggest']}" if q["suggest"] else "") for i, q in enumerate(qs, 1)], ""]
    if draft_missing + filing_missing:
        L += ["Papers not received yet", *[f"- {x}" for x in draft_missing + filing_missing], ""]
    L += ["For the lawyer", *[f"- {x}" for x in F.wording_changes(fs) + F.LAWYER_LIST], "",
          "Yellow in the Word file means changed for this client. Green means please check.",
          "The Hindi shows correctly only on a computer that has the DevLys 010 font.",
          f"Answer the questions here: {config.BASE_URL}/matter/{m['id']}"]
    msg = EmailMessage()
    msg["To"], msg["From"] = to, to
    msg["Subject"] = f"{INTERNAL} - Section 14 - {_line(m['title'])}"
    msg.set_content("\n".join(L))
    msg.add_attachment(data, maintype=DOCX.split("/")[0], subtype=DOCX.split("/")[1], filename=file_name(m["title"]))
    return msg


def _line(s):
    return re.sub(r"[\r\n]+", " ", s)[:200]


def client_text(case, rows):
    a, b = F.missing_papers(paper_kinds(rows))
    bad = [f"{r['name']}: {r['problem']}" for r in rows if r["problem"]]
    fs = case["facts"]
    facts_ = [F.label(p) for p, f in fs.items() if f["state"] == "missing" and F.field(p)[3] and F.field(p)[1] != "hindi" and F.field(p)[1] != "choice"]
    if not (a or b or bad or facts_):
        return ""
    L = ["Dear Sir/Madam,", "", "Thank you for the papers. To complete the Section 14 application, please send the following:", ""]
    n = 0
    for x in a + b + bad + facts_:
        n += 1
        L.append(f"{n}. {x}")
    return "\n".join(L + ["", "Please also confirm whether the borrower replied to the 13(2) notice.", "", "Regards,"])


def client_draft(user, mid, body):
    """A polite request to the client, left as a Gmail draft in the same conversation. The person sends it."""
    with locks[mid]:
        m = db.one("SELECT * FROM matters WHERE id=?", mid)
        if not m["sender"]:
            raise CannotRead("These papers were uploaded, so there's no email to answer.")
        u = db.one("SELECT email FROM users WHERE id=?", user)
        case = db.load_case(mid)
        msg = EmailMessage()
        msg["To"], msg["From"] = m["sender"], u["email"]
        msg["Subject"] = "Re: " + re.sub(r"(?i)^re:\s*", "", _line(m["subject"]))
        if case.get("reply_to"):
            msg["In-Reply-To"] = msg["References"] = _line(case["reply_to"])
        msg.set_content(body)
        case["client_draft"] = Gmail(user).save_draft(msg, m["thread"], case.get("client_draft"))
        db.save_case(mid, case)
    db.event(user, "mail", f"A reply to {m['sender']} is waiting in your Gmail drafts.", mid)


# ---------- watching the mailbox ----------
def known_sender(addr, senders):
    a = addr.lower()
    return any(a == s or (s.startswith("@") and a.endswith(s)) for s in senders)


def useful(files):
    """Leave out logos and signature pictures."""
    return [f for f in files if not (f["inline"] and f["mime"].startswith("image/") and f["size"] < 60_000)]


def scan(user):
    u = db.one("SELECT * FROM users WHERE id=?", user)
    st = db.settings(u)
    if u["gmail"] != "on" or not st["consent"]:
        return
    began = time.time()
    since = int((u["last_ok"] - 86400) if u["last_ok"] else began - st["lookback_days"] * 86400)
    g = Gmail(user)
    base = f"has:attachment -in:drafts -in:sent -in:chats after:{since}"
    hits = {}
    senders = [s for s in st["senders"] if s]
    for a in range(0, len(senders), 20):
        for x in g.search(f"{base} from:({' OR '.join(s.lstrip('@') for s in senders[a:a + 20])})"):
            hits[x["id"]] = 1
    for x in g.search(f"{base} {LEGAL_WORDS}", 50):
        hits.setdefault(x["id"], 0)
    got = held = 0
    for mid in hits:
        if db.one("SELECT 1 FROM messages WHERE user=? AND id=?", user, mid):
            continue
        msg = g.message(mid)
        if not msg or msg["subject"].startswith(INTERNAL):
            continue
        files = useful(msg["files"])
        trusted = known_sender(msg["from"], senders) and not msg["forged"]
        state = "skip" if not files else "taken" if trusted else "held"
        if state == "taken":
            if not take(user, g, msg, files):
                continue  # over today's limit: look again next time
            got += 1
        held += state == "held"
        db.run("INSERT OR IGNORE INTO messages(user, id, thread, state, sender, subject, files, at) VALUES(?,?,?,?,?,?,?,?)", user, mid, msg["thread"], state,
               msg["from"], msg["subject"][:300], json.dumps([intake.safe_name(f["name"]) for f in files], ensure_ascii=False), msg["at"])
    db.run("UPDATE users SET last_scan=?, last_ok=? WHERE id=?", began, began, user)
    said = [f"{got} new email{'s' * (got != 1)} from your clients"] if got else []
    said += [f"{held} from someone new, waiting for your OK"] if held else []
    db.event(user, "scan", "Checked Gmail. " + (", ".join(said) + "." if said else "Nothing new."))


def take(user, g, msg, files):
    """Start a matter from an email, or add its papers to the matter of the same conversation."""
    m = db.one("SELECT * FROM matters WHERE user=? AND thread=?", user, msg["thread"])
    if not m and over_limit(user):
        db.event(user, "stop", f"Today's limit of {config.DAILY_LIMIT} new matters is reached. The rest will be picked up tomorrow.")
        return False
    data = []
    for f in files:
        if f["size"] > intake.LIMIT:
            data.append((f["name"], b"0" * (intake.LIMIT + 1)))
        elif f["data"]:
            data.append((f["name"], base64.urlsafe_b64decode(f["data"] + "==")))
        else:
            data.append((f["name"], g.attachment(msg["id"], f["id"])))
    mid = m["id"] if m else new_matter(user, msg["subject"] or msg["from"], msg["thread"], msg["from"], msg["subject"], msg["text"])
    with locks[mid]:
        n = add_papers(mid, data)
        case = db.load_case(mid)
        case["reply_to"] = msg["message_id"]
        db.save_case(mid, case)
        if m and not n:
            return True
        if m:
            db.run("UPDATE matters SET archived=0, body=?, updated=? WHERE id=?", db.seal(((db.unseal(m["body"], "") or "") + "\n---\n" + msg["text"])[-20000:]), time.time(), mid)
        stage(mid, "Waiting to start")
    db.event(user, "paper", f"{n} paper{'s' * (n != 1)} from {msg['from']}" + (" added to this matter." if m else "."), mid)
    db.enqueue("draft", f"draft:{mid}", user, {"mid": mid, "why": "New papers read" if m else "Papers read"})
    return True


def approve(user, message_id):
    g = Gmail(user)
    msg = g.message(message_id)
    if not msg:
        raise CannotRead("That email isn't in Gmail any more.")
    if not take(user, g, msg, useful(msg["files"])):
        raise CannotRead("Today's limit of new matters is reached. Try again tomorrow.")
    db.run("UPDATE messages SET state='taken' WHERE user=? AND id=?", user, message_id)


# ---------- the worker ----------
stop = threading.Event()
wake = threading.Event()


def claim():
    with db.tx() as c:
        r = c.execute("""SELECT * FROM jobs WHERE state='queued' AND run_at<=? AND key NOT IN (SELECT key FROM jobs WHERE state='running')
                         ORDER BY run_at LIMIT 1""", (time.time(),)).fetchone()
        if r:
            c.execute("UPDATE jobs SET state='running', tries=tries+1 WHERE id=?", (r["id"],))
        return r


def perform(j):
    d = json.loads(j["data"])
    if j["kind"] == "scan":
        scan(j["user"])
    elif j["kind"] == "draft":
        draft(j["user"], d["mid"], d["why"])
    elif j["kind"] == "finish":
        finish(j["user"], d["mid"])


def fail(j, text):
    d = json.loads(j["data"])
    if j["kind"] == "draft":
        db.run("UPDATE matters SET status='failed', stage='', error=?, updated=? WHERE id=?", text, time.time(), d["mid"])
    if j["kind"] == "scan":
        db.run("UPDATE users SET last_scan=? WHERE id=?", time.time(), j["user"])
    db.event(j["user"], "stop", text, d.get("mid"))


def run_one():
    j = claim()
    if not j:
        return False
    again = None
    try:
        perform(j)
    except Reconnect as e:
        db.run("UPDATE users SET gmail='reconnect' WHERE id=?", j["user"])
        if j["kind"] == "scan":
            db.event(j["user"], "stop", f"{e} Connect Gmail again to go on.")
    except CannotRead as e:
        fail(j, str(e))
    except (Unavailable, Busy) as e:
        if j["tries"] + 1 >= 5:
            fail(j, f"{e} I tried 5 times. Please try again later.")
        else:
            again = min(1800, 60 * 3 ** j["tries"])
            if j["kind"] == "draft":
                stage(json.loads(j["data"])["mid"], f"{e} Trying again in {max(1, again // 60)} min")
    except Exception:
        log.exception("job %s failed", j["kind"])
        fail(j, "Something went wrong on our side. Your papers are safe. Please try again.")
    with db.tx() as c:
        if again and not c.execute("SELECT 1 FROM jobs WHERE key=? AND state='queued'", (j["key"],)).fetchone():
            c.execute("UPDATE jobs SET state='queued', run_at=? WHERE id=?", (time.time() + again, j["id"]))
        else:
            c.execute("DELETE FROM jobs WHERE id=?", (j["id"],))
    return True


def worker():
    while not stop.is_set():
        try:
            if not run_one():
                wake.wait(1.0)
                wake.clear()
        except Exception:
            log.exception("worker")
            stop.wait(5)


def due_scans():
    now = time.time()
    for u in db.all_("SELECT * FROM users WHERE gmail='on' AND (next_scan IS NULL OR next_scan<=?)", now):
        if db.settings(u)["watching"]:
            db.run("UPDATE users SET next_scan=? WHERE id=?", now + config.SCAN_MINUTES * 60, u["id"])
            db.enqueue("scan", f"scan:{u['id']}", u["id"])


def clock():
    while not stop.is_set():
        try:
            due_scans()
        except Exception:
            log.exception("clock")
        stop.wait(15)


def start():
    db.run("UPDATE jobs SET state='queued', run_at=? WHERE state='running'", time.time())  # work cut off by a restart
    stop.clear()
    for f, name in [(clock, "clock")] + [(worker, f"worker-{i}") for i in range(config.WORKERS)]:
        threading.Thread(target=f, name=name, daemon=True).start()
