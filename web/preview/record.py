"""Records what the real app produces in demo mode, for the website preview (GitHub Pages).

Start the app fresh with DEMO_MODE=1, then run: python web/preview/record.py http://localhost:8000
"""
import json
import re
import shutil
import sys
import time
import urllib.request
from datetime import date
from http.cookiejar import CookieJar
from pathlib import Path

HERE = Path(__file__).parent
BASE = sys.argv[1] + "/api"
web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


def raw(path, body=None):
    r = urllib.request.Request(BASE + path, method="GET" if body is None else "POST", data=None if body is None else json.dumps(body).encode(), headers={"x-desk": "1", "content-type": "application/json"})
    return web.open(r, timeout=30).read()


call = lambda path, body=None: json.loads(raw(path, body))


def settled(n):
    """Wait until every matter is done, its pages are looked at and its Gmail draft is saved."""
    for _ in range(120):
        d = call("/desk")
        ms = [call("/matters/" + m["id"]) for m in d["matters"]]
        if len(ms) >= n and not d["agent"]["busy"] and all(m["status"] == "blocked" or m["in_gmail"] and m["versions"][0]["layout"] for m in ms):
            return d, ms
        time.sleep(0.5)
    raise SystemExit("The app didn't settle.")


call("/demo", {})
out = {"date": date.today().isoformat(), "settings": call("/settings"), "matters": {}}
files = HERE / "files"
shutil.rmtree(files, ignore_errors=True)
files.mkdir()
ids, now = {}, 0


def keep(key, m):
    ids[m["id"]] = key
    for i, p in enumerate(m["papers"]):
        ids[p["id"]] = f"{key}-{i + 1}"
        (files / f"{key}-{i + 1}.pdf").write_bytes(raw("/papers/" + p["id"]))
    for v in m["versions"]:
        (files / f"{key}-v{v['no']}.docx").write_bytes(raw(f"/matters/{m['id']}/word?version={v['no']}"))
    out["matters"][key] = {"at": now, "matter": m, "sections": call(f"/matters/{m['id']}/reading")["sections"]}


d, ms = settled(3)
now = d["agent"]["now"]
out["desk"], out["desk_at"] = d, now
for m in ms:
    keep({"DEMO0HE1140027": "a1", "DEMO0LAP220913": "b2"}.get(m["loan_id"], "c3"), m)
call("/scan", {})
time.sleep(1)
d, ms = settled(4)
now = d["agent"]["now"]
out["held"] = d["held"]
keep("d4", next(m for m in ms if m["id"] not in ids))
call("/held/" + d["held"][0]["id"], {"action": "take"})
time.sleep(1)
d, ms = settled(5)
now = d["agent"]["now"]
keep("e5", next(m for m in ms if m["id"] not in ids))
# the same drafts once every suggested answer is accepted
for real, key in list(ids.items()):
    if key in ("a1", "d4"):
        while q := next((q for q in call("/matters/" + real)["questions"] if not q["answered"]), None):
            call(f"/matters/{real}/answer", {"id": q["id"], "value": q["suggest"]})
        (files / f"{key}-done.docx").write_bytes(raw(f"/matters/{real}/word"))
s = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
for real, key in ids.items():
    s = s.replace(real, key)
assert not re.search(r'"[0-9a-f]{32}"', s)
(HERE / "data.json").write_text(s, encoding="utf-8")
print({k: (v["matter"]["title"], v["matter"]["status"], len(v["matter"]["questions"])) for k, v in out["matters"].items()}, len(s))
