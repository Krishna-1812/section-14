// Plays the same steps on the real app (demo mode, freshly started) and on the website preview, and compares every answer.
// node preview/parity.mjs http://localhost:8000      (run it on the day data.json was recorded: the made-up dates count from "today")
import { build } from "vite";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { isDeepStrictEqual } from "node:util";

const out = mkdtempSync(join(tmpdir(), "parity-"));
await build({ configFile: false, logLevel: "error", build: { ssr: "src/preview.ts", outDir: out, rollupOptions: { output: { entryFileNames: "preview.mjs" } } } });
const mine = await import(join(out, "preview.mjs"));
let cookie = "";
const real = async (path, method = "GET", body) => {
  const r = await fetch(process.argv[2] + "/api" + path, { method, headers: { "x-desk": "1", "content-type": "application/json", cookie }, body: body && JSON.stringify(body) });
  cookie = r.headers.get("set-cookie")?.split(";")[0] ?? cookie;
  const d = await r.json();
  if (!r.ok) throw Object.assign(new Error(d.detail), { status: r.status });
  return d;
};
const sides = [real, mine.answer], ids = [{}, {}];
let same = 0, bad = 0;
const strip = (x) => Array.isArray(x) ? x.map(strip) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).filter(([k]) => !["id", "at", "created", "updated", "layout", "size", "paper", "now", "scans", "last_scan", "next_scan", "matter", "in_gmail", "app", "setup"].includes(k)).map(([k, v]) => [k, strip(v)])) : x;
const noMail = (x) => { const y = strip(x); if (y?.events) y.events = y.events.filter((e) => !e.text.startsWith("An internal Gmail")).map((e) => e.text).sort(); return y; };
const diff = (a, b, at = "") => { if (isDeepStrictEqual(a, b)) return []; if (a && b && typeof a === "object" && typeof b === "object") return [...new Set([...Object.keys(a), ...Object.keys(b)])].flatMap((k) => diff(a[k], b[k], at + "." + k)); return [`${at}: real ${JSON.stringify(a)?.slice(0, 160)} | preview ${JSON.stringify(b)?.slice(0, 160)}`]; };
async function both(what, path, method, body) {
  const got = await Promise.all(sides.map(async (f, i) => { try { return noMail(await f(typeof path === "function" ? path(ids[i]) : path, method, typeof body === "function" ? body(ids[i]) : body)); } catch (e) { return { refused: e.message, status: e.status }; } }));
  const d = diff(...got);
  d.length ? bad++ : same++;
  if (d.length) console.log("DIFFERENT", what, "\n  " + d.slice(0, 6).join("\n  "));
  return got[1];
}
const idle = async () => { for (let i = 0; i < 100; i++) { const d = await Promise.all(sides.map((f) => f("/desk"))); if (d.every((x) => !x.agent.busy && x.matters.every((m) => m.status !== "working"))) return d; await new Promise((r) => setTimeout(r, 300)); } throw new Error("never idle"); };
const learn = async () => (await idle()).forEach((d, i) => d.matters.forEach((m) => { const key = m.loan_id + (m.sender.startsWith("someone") ? "x" : ""); ids[i][key] = m.id; }));
const see = async (what, k) => { await both(what, (t) => `/matters/${t[k]}`); await both(what + " (draft)", (t) => `/matters/${t[k]}/reading`); };
const post = (what, k, end, body) => both(what, (t) => `/matters/${t[k]}${end}`, "POST", body);
const [A, B, C, D, E] = ["DEMO0HE1140027", "DEMO0LAP220913", "OTHER-77120", "DEMO0HE1158841", "DEMO0HE1140027x"];

await both("not signed in", "/desk"); await both("me", "/me"); await both("enter", "/demo", "POST"); await both("me", "/me");
await learn(); await both("desk", "/desk"); for (const k of [A, B, C]) await see("start " + k, k);
await both("scan", "/scan", "POST"); await new Promise((r) => setTimeout(r, 1500)); await learn(); await both("desk after scan", "/desk"); await see("new matter", D);
await both("take", (t) => "/held/m-x", "POST", { action: "trust" }); await learn(); await see("held matter", E); await see("its twin", A); await both("take twice", "/held/m-x", "POST", { action: "take" });
for (const k of [D, A, E]) for (;;) {
  const m = await mine.answer(`/matters/${ids[1][k]}`, "GET"), q = m.questions.find((x) => !x.answered);
  if (!q) break;
  await post(`${k} answer ${q.id}`, k, "/answer", { id: q.id, value: q.suggest }); await see(`${k} after ${q.id}`, k);
}
const edits = { "loan.date": "05/03/2024", "loan.amount": "Rs. 1,05,07,009.50", "dues.amount": "12345678", "loan.npa_date": "2020-01-01", "notice.served_date": "01-12-2026", "notice.date": "30-12-2026", "main.name_hi": "राम कुमार", "borrowers.0.name": "Ram  Kumar", "borrowers.0.address": "House 4, Churu",
  "properties.0.north": "Plot No. ३३८", "properties.0.area": "99.5", "properties.0.description": "Patta No. 1, NP Churu", "filing.year": "2028", "prayer.district_hi": "बीकानेर", "loan.id": "demo0lap 220913", "notice.returned": "yes", "notice.mode": "newspaper", "properties.0.agricultural": "yes", "properties.0.owners.0.relative_hi": "श्याम लाल" };
for (const [p, v] of Object.entries(edits)) { await post(`edit ${p}`, D, "/facts", { changes: { [p]: v } }); await see(`after edit ${p}`, D); }
for (const [p, v] of Object.entries({ "loan.date": "31-02-2024", "loan.amount": "ten", "filing.year": "27", "main.name_hi": "Ram", "loan.id": "[LOAN ID]", "notice.mode": "pigeon", "no.such": "x" })) await post(`refuse ${p}`, D, "/facts", { changes: { [p]: v } });
await post("confirm", A, "/facts", { confirm: ["loan.id", "loan.date"] }); await see("after confirm", A);
await post("answer a closed question", D, "/answer", { id: "nothing", value: "x" }); await post("tell", D, "/tell", { text: "hello" }); await post("client draft", D, "/client-draft", { text: "Dear" }); await see("after client draft", D);
await post("try again, other lender", C, "/again"); await learn(); await see("still stopped", C);
await post("read again", B, "/again"); await learn(); await see("read again", B);
await post("archive", B, "/archive", { archived: true }); await both("desk, one finished", "/desk");
const set = { senders: ["recovery@client.example"], watching: false, consent: true, internal_draft: true, lookback_days: 3 };
for (const x of [{}, { senders: ["not an email"] }, { senders: ["@gmail.com"] }, { watching: true, consent: false }, { watching: true, senders: [] }]) await both("settings " + JSON.stringify(x), "/settings", "PUT", { ...set, ...x });
await both("settings", "/settings"); await both("delete", (t) => `/matters/${t[D]}`, "DELETE"); await both("gone", (t) => `/matters/${t[D]}`); await both("desk at the end", "/desk"); await both("sign out", "/signout", "POST"); await both("signed out", "/me");
console.log(`${same} the same, ${bad} different`);
process.exit(bad ? 1 : 0);
