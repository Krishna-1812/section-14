import io, time
import pytest
from fastapi.testclient import TestClient
from app import agent, config, db, demo, facts as F, google
from app.main import app

H = {"x-desk": "1"}

@pytest.fixture(scope="module")
def c():
    with TestClient(app) as c:
        demo.DELAY = 0
        assert c.get("/api/desk").status_code == 401
        c.headers.update(H); c.post("/api/demo")
        yield c

def desk(c): return c.get("/api/desk").json()
def find(c, s): return next(m for m in desk(c)["matters"] if m["title"].startswith(s))
def settle(c, n=200):
    for _ in range(n):
        if not desk(c)["agent"]["busy"]: return
        time.sleep(.1)
    raise AssertionError("still busy")

def test_seeded(c):
    st = {m["title"]: m["status"] for m in desk(c)["matters"]}
    assert st == {"Devendra Namuna": "answers", "Meena Udaharan": "ready", "Prakash Example": "blocked"}

def test_changes_need_the_header(c):
    assert c.post("/api/scan", headers={"x-desk": "0"}).status_code == 403

def test_scan_drafts_known_and_holds_stranger(c):
    assert c.post("/api/scan").status_code == 200
    time.sleep(.3); settle(c)
    d = desk(c)
    assert find(c, "Gopal")["status"] == "answers" and len(d["held"]) == 1
    c.post("/api/scan"); time.sleep(.3); settle(c)
    assert len(desk(c)["matters"]) == 4  # the same email never makes two drafts

def test_answer_all_questions_then_ready(c):
    mid = find(c, "Devendra")["id"]
    for _ in range(40):
        m = c.get(f"/api/matters/{mid}").json()
        q = next((q for q in m["questions"] if not q["answered"]), None)
        if not q: break
        r = c.post(f"/api/matters/{mid}/answer", json={"id": q["id"], "value": q["suggest"] or "yes"}); assert r.status_code == 200, (q, r.text)
    assert m["status"] == "ready"
    r = c.get(f"/api/matters/{mid}/word"); assert r.content[:2] == b"PK" and "Devendra" in r.headers["content-disposition"]
    # a later reading must not undo what the person confirmed
    c.post(f"/api/matters/{mid}/facts", json={"changes": {"properties.0.area": "188.33"}})
    c.post(f"/api/matters/{mid}/again"); time.sleep(.3); settle(c)
    m = c.get(f"/api/matters/{mid}").json()
    assert next(f for f in m["facts"] if f["path"] == "properties.0.area")["v"] == "188.33" and m["status"] == "ready"

def test_edits_are_checked(c):
    mid = find(c, "Meena")["id"]
    assert c.post(f"/api/matters/{mid}/facts", json={"changes": {"loan.date": "31-02-2024"}}).status_code == 400
    assert c.post(f"/api/matters/{mid}/shape", json={"op": "remove", "kind": "borrowers", "index": 0}).status_code == 400
    assert c.post(f"/api/matters/{mid}/shape", json={"op": "add", "kind": "borrowers"}).status_code == 200
    assert find(c, "Meena")["status"] == "answers"
    assert c.post(f"/api/matters/{mid}/shape", json={"op": "remove", "kind": "borrowers", "index": 1}).status_code == 200
    assert find(c, "Meena")["status"] == "ready"

def test_other_people_cannot_see(c):
    mid = find(c, "Meena")["id"]; pid = c.get(f"/api/matters/{mid}").json()["papers"][0]["id"]
    uid = db.new_id(); db.run("INSERT INTO users(id,email,settings) VALUES(?,?,'{}')", uid, "z@example.org")
    app.dependency_overrides[agent] = None; del app.dependency_overrides[agent]
    from app import main
    app.dependency_overrides[main.me] = lambda: db.one("SELECT * FROM users WHERE id=?", uid)
    try:
        for u in (f"/api/matters/{mid}", f"/api/matters/{mid}/word", f"/api/matters/{mid}/reading", f"/api/papers/{pid}"): assert c.get(u).status_code == 404
        assert c.get("/api/desk").json()["matters"] == []
    finally:
        app.dependency_overrides.clear(); db.run("DELETE FROM users WHERE id=?", uid)

def test_settings_rules(c):
    s = {"senders": ["a@b.com"], "watching": True, "consent": True, "internal_draft": True, "lookback_days": 3}
    assert c.put("/api/settings", json={**s, "consent": False}).status_code == 400
    assert c.put("/api/settings", json={**s, "senders": ["@gmail.com"]}).status_code == 400
    assert c.put("/api/settings", json={**s, "senders": ["x) OR from:(y"]}).status_code == 400
    assert c.put("/api/settings", json={**s, "senders": ["a@b.com", "@firm.in"]}).status_code == 200

def test_files_on_disk_are_encrypted(c):
    blob = b"".join(p.read_bytes() for p in (config.DATA_DIR / "files").iterdir())
    assert b"%PDF" not in blob and b"PK\x03\x04" not in blob and "Namuna".encode() not in blob

def test_delete_removes_everything(c):
    mid = find(c, "Prakash")["id"]
    ids = [r["id"] for r in db.all_("SELECT id FROM papers WHERE matter=?", mid)]
    assert c.delete(f"/api/matters/{mid}").status_code == 200
    assert not any(db.file_path(i + ".paper").exists() for i in ids) and not list((config.DATA_DIR / "files").glob(mid + "*"))

def test_internal_draft(c):
    mid = find(c, "Gopal")["id"]; m = db.one("SELECT * FROM matters WHERE id=?", mid)
    msg = agent.internal_message("you@example.com", m, db.load_case(mid), agent.paper_rows(mid), b"PK")
    body = msg.get_body().get_content()
    assert msg["Subject"].startswith("INTERNAL - DO NOT SEND") and msg["To"] == "you@example.com" and "DO NOT FILE BEFORE" in body and "Questions" in body

def test_busy_is_retried_and_then_reported(c, monkeypatch):
    mid = find(c, "Gopal")["id"]; uid = db.one("SELECT user FROM matters WHERE id=?", mid)["user"]
    monkeypatch.setattr(agent, "draft", lambda *a: (_ for _ in ()).throw(agent.Unavailable("Claude is busy.")))
    db.enqueue("draft", f"draft:{mid}", uid, {"mid": mid, "why": "x"})
    for _ in range(100):
        j = db.one("SELECT * FROM jobs WHERE key=?", f"draft:{mid}")
        if not j: break
        if j["state"] == "queued": db.run("UPDATE jobs SET run_at=0 WHERE id=?", j["id"])
        time.sleep(.05)
    m = db.one("SELECT * FROM matters WHERE id=?", mid)
    assert m["status"] == "failed" and "5 times" in m["error"]
