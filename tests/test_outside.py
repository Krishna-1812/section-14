"""The real Claude and Gmail code, against stand-in servers."""
import base64, json, threading, time
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import anthropic, httpx, pytest
from app import claude, config, db, google

seen = []
plan = []

class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        seen.append((dict(self.headers), body))
        status, stop, text = plan.pop(0)
        if status != 200:
            b = json.dumps({"type": "error", "error": {"type": "x", "message": "x"}}).encode()
            self.send_response(status); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        self.send_response(200); self.send_header("content-type", "text/event-stream"); self.send_header("connection", "close"); self.end_headers()
        ev = [{"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": body["model"], "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
              {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}, {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}}, {"type": "content_block_stop", "index": 0},
              {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 5}}, {"type": "message_stop"}]
        for e in ev: self.wfile.write(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())

@pytest.fixture(autouse=True)
def server(monkeypatch):
    s = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(claude, "_client", anthropic.Anthropic(api_key="k", base_url=f"http://127.0.0.1:{s.server_port}", max_retries=0))
    seen.clear(); plan.clear()
    yield
    s.shutdown()

GOOD = json.dumps({"parts": [{"kind": "patta", "title": "x", "first_page": 1, "last_page": 1, "legibility": "clear"}], "notes": [], "unreadable_pages": []})

def test_read_sends_the_pdf_and_no_tools():
    plan.append((200, "end_turn", GOOD))
    assert claude.read(b"%PDF-1.4", "application/pdf", "a.pdf")["parts"][0]["kind"] == "patta"
    h, b = seen[0]
    assert b["model"] == "claude-opus-5-6" and "tools" not in b and b["thinking"] == {"type": "adaptive"} and b["output_config"]["format"]["type"] == "json_schema" and b["fallbacks"] == "default"
    assert b["messages"][0]["content"][0]["source"]["media_type"] == "application/pdf"
    assert "nullable" not in json.dumps(b["output_config"]) and "anyOf" not in json.dumps(b["output_config"])

def test_bad_shape_is_asked_again_then_given_up():
    plan.extend([(200, "schema_enforcement_failed", "{"), (200, "end_turn", GOOD)])
    assert claude.read(b"x", "text/plain", "a")["notes"] == []
    plan.extend([(200, "end_turn", "{"), (200, "end_turn", "{")])
    with pytest.raises(claude.Unavailable): claude.read(b"x", "text/plain", "a")

@pytest.mark.parametrize("status,kind", [(401, claude.CannotRead), (402, claude.CannotRead), (403, claude.CannotRead), (404, claude.CannotRead), (413, claude.CannotRead), (400, claude.CannotRead), (429, claude.Unavailable), (500, claude.Unavailable), (529, claude.Unavailable)])
def test_errors(status, kind):
    plan.append((status, "", ""))
    with pytest.raises(kind): claude.read(b"x", "text/plain", "a")

def test_refusal():
    plan.append((200, "refusal", ""))
    with pytest.raises(claude.CannotRead): claude.read(b"x", "text/plain", "a")

# ---------- Gmail ----------
@pytest.fixture
def box(monkeypatch):
    db.init()
    uid = db.new_id()
    db.run("INSERT INTO users(id,email,token,gmail,settings) VALUES(?,?,?,'on','{}')", uid, uid + "@x.in", db.seal({"access_token": "old", "refresh_token": "r", "expires_at": 0}))
    calls = []
    state = {"token": 200, "gone": False}
    def handler(q):
        calls.append((q.method, q.url.path, q.headers.get("authorization")))
        if q.url.host == "oauth2.googleapis.com": return httpx.Response(state["token"], json={"access_token": "new", "expires_in": 3600} if state["token"] == 200 else {"error": "invalid_grant"})
        if q.headers["authorization"] != "Bearer new": return httpx.Response(401)
        if q.url.path.endswith("/messages"): return httpx.Response(200, json={"messages": [{"id": "1"}], "nextPageToken": "p"} if "pageToken" not in q.url.params else {"messages": [{"id": "2"}]})
        if "/drafts/" in q.url.path: return httpx.Response(404 if state["gone"] else 200, json={"id": "d1"})
        if q.url.path.endswith("/drafts"): calls.append(json.loads(q.content)); return httpx.Response(200, json={"id": "d2"})
        return httpx.Response(503)
    monkeypatch.setattr(google, "http", httpx.Client(transport=httpx.MockTransport(handler)))
    yield uid, calls, state
    db.run("DELETE FROM users WHERE id=?", uid)

def test_token_is_refreshed_and_pages_followed(box):
    uid, calls, _ = box
    assert [m["id"] for m in google.Gmail(uid).search("x")] == ["1", "2"]
    assert db.unseal(db.one("SELECT token FROM users WHERE id=?", uid)["token"])["access_token"] == "new"

def test_ended_access_asks_to_reconnect(box):
    box[2]["token"] = 400
    with pytest.raises(google.Reconnect): google.Gmail(box[0]).search("x")

def test_draft_is_replaced_or_made_again(box):
    uid, calls, state = box
    m = EmailMessage(); m["To"] = "a@b.in"; m.set_content("hi")
    g = google.Gmail(uid)
    assert g.save_draft(m, draft_id="d1") == "d1"
    state["gone"] = True
    assert g.save_draft(m, "thread9", "d1") == "d2"
    sent = calls[-1]["message"]; assert sent["threadId"] == "thread9" and b"To: a@b.in" in base64.urlsafe_b64decode(sent["raw"])
    assert not any("send" in str(c) for c in calls)

def test_busy(box):
    with pytest.raises(google.Busy): google.Gmail(box[0]).message("zz")
