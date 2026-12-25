/** The website preview (GitHub Pages): the demo without a server. It starts from what the real app recorded
 *  (web/preview/data.json) and follows the same rules as app/facts.py. Each visitor has their own copy, in their own tab.
 *  web/preview/parity.mjs plays the same steps here and on the real app, and compares the answers. */
import recorded from "../preview/data.json";
import site from "../preview/site.json";
import type { Card, Check, Desk, Ev, Fact, Held, Matter as Sent, Question, Section, Settings } from "./api";

type Matter = Omit<Sent, "questions"> & { questions: Question[] };
type Kept = { at: number; matter: Matter; sections: Section[] };
const data = recorded as unknown as { date: string; settings: Settings; matters: Record<string, Kept>; desk: Desk; desk_at: number; held: Held[] };
class Refuse extends Error { constructor(message: string, public status = 400) { super(message); } }
const copy = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

// ---------- the clock: the visitor's time of day, on the day the made-up papers were written for ----------
const midnight = new Date(); midnight.setHours(0, 0, 0, 0);
export const shift = Math.round((new Date(data.date + "T00:00:00").getTime() - midnight.getTime()) / 864e5) * 864e5;
const now = () => (Date.now() + shift) / 1000;
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const dmy = (s: string) => s.split("-").reverse().join("-");

// ---------- numbers and dates, as in app/hindi.py ----------
const ONES = "शून्य एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पन्द्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरेपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरेसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे".split(" ");
const intWords = (n: number): string => {
  if (n < 100) return ONES[n];
  const out: string[] = [];
  for (const [size, name] of [[1e7, "करोड़"], [1e5, "लाख"], [1000, "हजार"], [100, "सौ"]] as const) if (n >= size) { out.push(`${intWords(Math.floor(n / size))} ${name}`); n %= size; }
  if (n) out.push(ONES[n]);
  return out.join(" ");
};
const split = (v: string) => { const [a, b = ""] = v.split("."); return [Number(a), b.padEnd(2, "0").slice(0, 2)] as const; };
const words = (v: string) => { const [n, p] = split(v); return intWords(n) + (Number(p) ? " दशमलव " + [...p].map((c) => ONES[+c]).join(" ") : ""); };
const indian = (v: string) => { const [n, p] = split(v), s = String(n), tail = s.slice(-3), head = s.slice(0, -3); return (head ? head.replace(/\B(?=(\d\d)+$)/g, ",") + "," : "") + tail + (Number(p) ? "." + p : ""); };
const amount = (s: string) => { const t = s.replace(/rs\.?|inr|₹|\/-|\/=|\s|,/gi, ""); return /^\d{1,13}(\.\d{1,2})?$/.test(t) && Number(t) > 0 ? t.replace(/^0+(?=\d)/, "") : null; };
const date = (s: string) => {
  let m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/), y = 0, mo = 0, d = 0;
  if (m) [y, mo, d] = m.slice(1).map(Number); else if ((m = s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/))) [d, mo, y] = m.slice(1).map(Number); else return null;
  const x = new Date(y, mo - 1, d);
  return x.getFullYear() === y && x.getMonth() === mo - 1 && x.getDate() === d && y >= 1950 && y <= 2100 ? iso(x) : null;
};

// ---------- facts, checks and questions, as in app/facts.py ----------
const CAN = new Set(["notice.mode", "notice.returned"]); // choices that don't change the wording of the draft
const NO = "This preview can't make that change. The real site can.";
function clean(f: Fact, value: string) {
  let s = value.normalize("NFC").replace(/₹/g, "Rs. ").replace(/\s+/g, " ").trim();
  if (!s || (f.kind === "choice" ? !CAN.has(f.path) && !f.path.endsWith(".agricultural") && s !== f.v : f.path.startsWith("lender.") && s !== f.v)) throw new Refuse(NO);
  if (s.length > 900) throw new Refuse(`${name(f)} is too long.`);
  if (/\[[A-Z][^\]]*\]/.test(s)) throw new Refuse(`${name(f)} can't contain a template label in square brackets.`);
  if (f.kind === "choice" && !f.choices!.includes(s)) throw new Refuse(`${name(f)} must be one of: ${f.choices!.join(", ")}.`);
  if (f.kind === "date") { const d = date(s); if (!d) throw new Refuse(`${name(f)} must be a real date, such as 05-03-2026.`); return d; }
  if (f.kind === "money") { const n = amount(s); if (!n) throw new Refuse(`${name(f)} must be an amount, such as 28,50,000.`); return n; }
  if (f.kind === "year" && !/^20\d\d$/.test(s)) throw new Refuse("The year must have four digits, such as 2027.");
  s = s.replace(/[०-९]/g, (c) => String("०१२३४५६७८९".indexOf(c)));
  if (f.kind === "hindi" && (!/[\u0905-\u0939]/.test(s) || !/^[\u0900-\u097f\s.\-()/,:\u200c]+$/.test(s))) throw new Refuse(`${name(f)} must be written in Hindi letters.`);
  return s;
}
const name = (f: Fact) => f.short;
const shown = (f: Fact, v: string) => (!v ? v : f.kind === "date" ? dmy(v) : f.kind === "money" ? "Rs. " + indian(v) : v);
const val = (m: Matter, path: string) => m.facts.find((f) => f.path === path)?.v ?? "";
const served = (m: Matter): [string, boolean] => (val(m, "notice.served_date") ? [val(m, "notice.served_date"), true] : [val(m, "notice.date"), false]);
const first = (m: Matter) => { const [d] = served(m); if (!d) return ""; const x = new Date(d + "T00:00:00"); x.setDate(x.getDate() + 61); return iso(x); };

function checks(m: Matter, others: string[]): Check[] {
  const out: Check[] = [], today = iso(new Date(Date.now() + shift));
  const add = (level: Check["level"], title: string, detail = "", path: string | null = null) => out.push({ level, title, detail, path });
  if (!/cholamandalam/i.test(val(m, "lender.name"))) add("fail", "This is a different lender", "The template holds only Cholamandalam's approved details. No draft is made until this lender's details are added.", "lender.name");
  const order = [["loan.date", "loan"], ["loan.npa_date", "NPA"], ["notice.date", "13(2) notice"]].map(([p, n]) => [val(m, p), n, p]);
  if (order.every((x, i) => !i || order[i - 1][0] < x[0])) add("pass", "Dates run in order", "Loan, then NPA, then 13(2) notice.");
  else add("fail", "The dates are out of order", order.map(([d, n]) => `${n} ${dmy(d)}`).join(", ") + ".", "loan.npa_date");
  for (const [d, n, p] of [...order, [val(m, "dues.date"), "dues", "dues.date"]]) if (d > today) add("fail", `The ${n} date is in the future`, dmy(d), p);
  const [start, sure] = served(m), from = first(m), paper = val(m, "notice.mode") === "newspaper", early = today < from;
  add(early ? "fail" : sure && !paper ? "pass" : "warn", early ? `Do not file before ${dmy(from)}` : "60 days have passed since the notice",
    `Counted from ${dmy(start)}, ${paper && sure ? "the newspaper publication. The lawyer must confirm this" : sure ? "the date it was served" : "the notice date, because no service date is known"}.`, "notice.served_date");
  const loan = val(m, "loan.amount"), dues = val(m, "dues.amount");
  add("pass", "Amounts in words match the figures", "The words are worked out from the figures.");
  if (+dues > +loan * 5 || +dues * 20 < +loan) add("warn", "The dues look unusual next to the loan amount", `Loan Rs. ${indian(loan)}, dues Rs. ${indian(dues)}.`, "dues.amount");
  m.facts.filter((f) => /^borrowers\.\d+\.address$/.test(f.path)).forEach((f, i) => { if (f.v && !/(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)/.test(f.v)) add("warn", `Borrower ${i + 1}'s address has no 6-digit PIN code`, "", f.path); });
  if (val(m, "notice.returned") === "yes") add("fail", "The posted notice came back undelivered", "Affidavit paragraph 8 says it was served. The lawyer must look at this.", "notice.returned");
  m.facts.filter((f) => f.path.endsWith(".agricultural")).forEach((f, i) => { if (f.v === "yes") add("fail", `Property ${i + 1} looks like agricultural land`, "SARFAESI does not apply to agricultural land. Ask the lawyer.", f.path); });
  const plain = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
  if (others.some((o) => plain(o) === plain(val(m, "loan.id")))) add("warn", "Another matter here has the same Loan ID", "Check this isn't a second copy of the same case.", "loan.id");
  return out;
}

function questions(m: Matter, answers: Record<string, string>, base: Matter): Question[] {
  const qs: Question[] = [], at = (p: string) => m.facts.find((f) => f.path === p)!;
  const ask = (id: string, text: string, suggest: string, f: Fact | null, choices: string[] | null, why: string) =>
    qs.push({ id, text, suggest, path: f?.path ?? null, choices, why, kind: f?.kind ?? "text", answered: id in answers || f?.by === "you", answer: f ? f.v : answers[id] ?? "" });
  const names = [at("main.name_hi"), at("prayer.district_hi"), ...m.facts.filter((f) => f.path.startsWith("properties.") && f.path.endsWith("_hi"))].filter((f) => f.v);
  for (const f of m.facts) {
    if (f.path === "filing.year") ask("year", "Which year will this be filed in?", f.v, f, null, "The year is printed in 7 places.");
    else if (!names.includes(f) && f.state === "check" && f.by === "agent") ask("check:" + f.path, `Is this right? ${f.label}.`, f.v, f, f.choices, f.note);
  }
  const same = new Map<string, Fact[]>();
  names.forEach((f) => same.set(f.v, [...(same.get(f.v) ?? []), f]));
  same.forEach((fs, v) => ask("spell:" + fs[0].path, `Is this Hindi spelling right? ${fs[0].label}.`, v, fs.find((f) => f.by !== "you") ?? fs[0], null, "It was spelled from the English name."));
  for (const q of base.questions) if (!q.path) ask(q.id, q.text, q.suggest, null, q.choices, q.why); // the reply, and what the papers themselves raised
  return qs;
}

// ---------- the visitor's own desk ----------
type Job = { kind: "scan" | "draft" | "gmail"; at: number; id?: string; why?: string };
type State = { in: boolean; settings: Settings; last: number; next: number; scans: number[]; events: Ev[]; matters: Matter[]; answers: Record<string, Record<string, string>>; held: Held[]; jobs: Job[]; found: boolean };
const KEY = "section14-preview-" + data.desk_at;
const answered = (m: Matter) => Object.fromEntries(m.questions.filter((q) => !q.path && q.answered).map((q) => [q.id, q.answer]));

function fresh(): State {
  const t = now(), move = t - data.desk_at, ms = ["a1", "b2", "c3"].map((k) => timed(copy(data.matters[k].matter), move));
  return { in: false, settings: copy(data.settings), last: data.desk.agent.last_scan! + move, next: data.desk.agent.next_scan! + move, scans: data.desk.agent.scans.map((x) => x + move),
    events: data.desk.events.map((e) => ({ ...e, at: e.at + move })), matters: ms, answers: Object.fromEntries(ms.map((m) => [m.id, answered(m)])), held: [], jobs: [], found: false };
}
function timed(m: Matter, move: number) { m.created += move; m.updated += move; m.versions.forEach((v) => { v.at += move; }); m.events.forEach((e) => { e.at += move; }); return m; }
let s: State;
try { s = JSON.parse(sessionStorage.getItem(KEY) ?? "null") ?? fresh(); } catch { s = fresh(); }
const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(s)); } catch { /* private window: it lasts until the page is closed */ } };

const say = (kind: string, text: string, matter: string | null, at = now()) => { s.events = [{ id: Math.max(0, ...s.events.map((e) => e.id)) + 1, matter, kind, text, at }, ...s.events]; };
const find = (id: string) => { const m = s.matters.find((x) => x.id === id); if (!m) throw new Refuse("That matter isn't here any more.", 404); return m; };
const s_ = (n: number) => (n === 1 ? "" : "s");

/** Everything that follows from the facts is worked out again. */
function settle(m: Matter) {
  const others = s.matters.filter((x) => x.id !== m.id && !x.archived).map((x) => x.loan_id);
  m.facts.forEach((f) => { f.shown = shown(f, f.v); f.words = f.kind === "money" && f.v ? words(f.v) : ""; });
  if (!m.facts.length) return m;
  m.questions = questions(m, s.answers[m.id] ?? {}, data.matters[m.id].matter);
  m.checks = checks(m, others);
  Object.assign(m, { loan_id: val(m, "loan.id"), dues: "Rs. " + indian(val(m, "dues.amount")), district: val(m, "prayer.district_hi"), notice: served(m)[0], file_from: first(m), asked: m.questions.length });
  return m;
}
function write(m: Matter, why: string, at = now()) {
  settle(m);
  if (m.error && data.matters[m.id].matter.status === "blocked") { m.status = "blocked"; m.stage = ""; m.updated = at; say("stop", m.error, m.id, at); return; }
  const left = m.questions.filter((q) => !q.answered).length, no = m.version + 1;
  m.versions.unshift({ no, why, at, layout: null });
  Object.assign(m, { version: no, status: left ? "answers" : "ready", stage: "", updated: at });
  say("draft", `${why}. Draft ${no} is written` + (left ? `, with ${left} question${s_(left)} left.` : " and ready for the lawyer."), m.id, at);
}
function arrive(id: string, from: string, at: number) {
  const m = copy(data.matters[id].matter);
  s.answers[id] = {};
  Object.assign(m, { status: "working", stage: "Waiting to start", title: m.subject, version: 0, versions: [], facts: [], questions: [], checks: [], lawyer: [], summary: "", loan_id: "", dues: "", district: "", notice: "", file_from: "", in_gmail: false, events: [], created: at, updated: at });
  m.papers.forEach((p) => { p.read = false; p.parts = []; });
  s.matters.push(m);
  say("paper", `${m.papers.length} paper${s_(m.papers.length)} from ${from}.`, id, at);
  s.jobs.push({ kind: "draft", at, id, why: "Papers read" });
}

/** Moves the agent's work on to the present moment. */
function tick() {
  const t = now();
  if (s.settings.watching && t >= s.next && !s.jobs.some((j) => j.kind === "scan")) { s.jobs.push({ kind: "scan", at: t }); s.next = t + 3600; }
  for (const j of [...s.jobs]) {
    const gone = t - j.at, done = () => { s.jobs = s.jobs.filter((x) => x !== j); };
    if (j.kind === "scan" && gone >= 0.9) {
      done(); s.last = t; s.scans.unshift(t);
      if (s.found) { say("scan", "Checked Gmail. Nothing new.", null, t); continue; }
      s.found = true;
      arrive("d4", data.matters.d4.matter.sender, t);
      const known = s.settings.senders.some((x) => x === data.held[0].from || (x.startsWith("@") && data.held[0].from.endsWith(x)));
      if (known) arrive("e5", data.held[0].from, t); else s.held = [{ ...data.held[0], at: t - 900 }];
      say("scan", `Checked Gmail. ${known ? "2 new emails from your clients." : "1 new email from your clients, 1 from someone new, waiting for your OK."}`, null, t);
    }
    const m = j.id ? s.matters.find((x) => x.id === j.id) : undefined;
    if (j.kind !== "scan" && !m) { done(); continue; }
    if (j.kind === "draft" && m) {
      const n = m.papers.length, reading = m.papers.some((p) => !p.read) ? 1.1 * n : 0;
      if (gone < reading) m.stage = `Reading paper ${Math.min(n, 1 + Math.floor(gone / 1.1))} of ${n}`;
      else if (gone < reading + 1.6) m.stage = "Comparing the papers";
      else {
        done();
        if (!m.facts.length) {
          const b = copy(data.matters[m.id].matter);
          Object.assign(m, { title: b.title, facts: b.facts, papers: b.papers, summary: b.summary, lawyer: b.lawyer });
        }
        write(m, j.why!, t);
        if (m.status !== "blocked" && !m.in_gmail) s.jobs.push({ kind: "gmail", at: t, id: m.id });
      }
    }
    if (j.kind === "gmail" && m && gone >= 1.5) { done(); m.in_gmail = true; if (m.versions[0]) m.versions[0].layout = data.matters[m.id].matter.versions[0].layout; say("mail", "An internal Gmail draft holds the Word file and the questions.", m.id, t); }
  }
}

function change(m: Matter, changes: Record<string, string>, confirm: string[], why: string) {
  const next = new Map<string, string>(), done: string[] = [];
  for (const [p, v] of Object.entries(changes)) { const f = m.facts.find((x) => x.path === p); if (!f) throw new Refuse("That fact isn't in this draft any more."); next.set(p, clean(f, v)); done.push(f.label); }
  for (const p of confirm) { const f = m.facts.find((x) => x.path === p); if (f?.v) { next.set(p, f.v); done.push(f.label); } }
  for (const [p, v] of next) Object.assign(m.facts.find((x) => x.path === p)!, { v, state: "ok", note: "", by: "you" });
  write(m, `${why}: ${done.slice(0, 4).join(", ")}${done.length > 4 ? "…" : ""}`);
}

/** The draft as recorded, with the visitor's facts put in their places. */
function reading(m: Matter): Section[] {
  const base = data.matters[m.id], was = new Map(base.matter.facts.map((f) => [f.path, f])), is = new Map(m.facts.map((f) => [f.path, f]));
  const out = copy(base.sections);
  const fix = (x: unknown): void => {
    if (Array.isArray(x)) return x.forEach(fix);
    if (!x || typeof x !== "object") return;
    const g = x as { t?: string; p?: string; h?: string };
    const a = g.p && was.get(g.p), b = g.p && is.get(g.p);
    if (a && b && typeof g.t === "string") {
      const text = g.t.trim();
      if (text === a.shown) g.t = g.t.replace(text, () => b.shown); else if (a.words && text === a.words) g.t = g.t.replace(text, () => b.words);
      if (b.by === "you" && (a.state !== "ok" || a.v !== b.v)) g.h = "yellow";
    }
    Object.values(x).forEach(fix);
  };
  fix(out);
  return out;
}

const card = (m: Matter): Card => ({ id: m.id, status: m.status, stage: m.stage, error: m.status === "blocked" ? m.error : "", title: m.title, sender: m.sender, created: m.created, updated: m.updated, archived: m.archived, loan_id: m.loan_id, dues: m.dues, district: m.district, papers: m.papers.length, questions: m.questions.filter((q) => !q.answered).length, asked: m.questions.length, notice: m.notice, file_from: m.file_from, version: m.version });
const desk = (): Desk => ({
  agent: { gmail: "on", watching: s.settings.watching, last_scan: s.last, next_scan: s.next, every: 60, busy: s.jobs.some((j) => j.kind !== "gmail"), senders: s.settings.senders.length, now: now(), scans: s.scans.filter((x) => x > now() - 86400).slice(0, 48) },
  matters: [...s.matters].sort((a, b) => a.archived - b.archived || b.updated - a.updated).map(card), held: s.held, events: s.events.slice(0, 40),
});

function put(b: Settings) {
  const senders: string[] = [];
  for (const raw of b.senders) {
    const x = raw.trim().toLowerCase();
    if (!x) continue;
    if (!/^([a-z0-9._%+-]+)?@[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(x)) throw new Refuse(`“${x.slice(0, 60)}” isn't an email address. Use name@company.com, or @company.com for everyone there.`);
    if (["@gmail.com", "@yahoo.com", "@outlook.com", "@hotmail.com", "@rediffmail.com", "@yahoo.in", "@yahoo.co.in"].includes(x)) throw new Refuse(`${x} would let anyone in. Add the full address instead.`);
    if (!senders.includes(x)) senders.push(x);
  }
  if (b.watching && !b.consent) throw new Refuse("Please tick the box about your clients' agreement before turning on watching.");
  if (b.watching && !senders.length) throw new Refuse("Add at least one client's email address to watch.");
  s.settings = { ...s.settings, senders, watching: b.watching, consent: b.consent, internal_draft: b.internal_draft, lookback_days: b.lookback_days };
}

function run(path: string, method: string, body: any): unknown {
  const [, top, id, what] = path.split("/"), ok = { ok: true };
  if (top === "me") return { user: s.in ? { email: "you@example.com", name: "Demo" } : null, demo: true, app: site.app };
  if (top === "demo") { s.in = true; return ok; }
  if (path.startsWith("/signout")) { s = fresh(); return ok; } // signing out puts the preview back to its start
  if (!s.in) throw new Refuse("Please sign in.", 401);
  tick();
  if (top === "desk") return desk();
  if (top === "scan") { if (!s.jobs.some((j) => j.kind === "scan")) s.jobs.push({ kind: "scan", at: now() }); s.next = now() + 3600; return ok; }
  if (top === "settings") { if (method === "PUT") put(body); return s.settings; }
  if (top === "held") {
    const h = s.held.find((x) => x.id === id);
    if (!h) throw new Refuse("That email has already been dealt with.", 404);
    s.held = [];
    if (body.action !== "ignore") arrive("e5", h.from, now());
    if (body.action === "trust") s.settings.senders.push(h.from);
    return ok;
  }
  if (top === "disconnect") throw new Refuse("This preview isn't connected to a real Gmail, so there's nothing to disconnect.");
  if (top === "matters" && !id) throw new Refuse("This preview can't read real papers. Press Check now to see the agent read made-up ones.");
  if (top !== "matters") throw new Refuse(NO);
  const m = find(id);
  if (!what && method === "GET") {
    settle(m);
    return { ...m, ...card(m), questions: m.questions, papers: m.papers, checks: m.checks, talk: m.talk, events: s.events.filter((e) => e.matter === id).map(({ matter: _, ...e }) => e) };
  }
  if (what === "reading") return { version: m.version, sections: m.version ? reading(m) : [] };
  if (what === "archive") { m.archived = body.archived ? 1 : 0; return ok; }
  if (what === "client-draft") { m.client_drafted = true; say("mail", `A reply to ${m.sender} is waiting in your Gmail drafts.`, id); return ok; }
  if (m.status === "working") throw new Refuse("The agent is working on this matter. Please wait a moment.", 409);
  if (!what && method === "DELETE") { s.matters = s.matters.filter((x) => x !== m); s.events = s.events.filter((e) => e.matter !== id); say("edit", "A matter and its papers were deleted.", null); return ok; }
  if (what === "facts") { change(m, body.changes ?? {}, body.confirm ?? [], body.changes && Object.keys(body.changes).length ? "Changed by you" : "Confirmed by you"); return ok; }
  if (what === "answer") {
    const q = settle(m).questions.find((x) => x.id === body.id);
    if (!q) throw new Refuse("That question isn't open any more.", 404);
    if (q.path) {
      const old = val(m, q.path);
      const same = q.id.startsWith("spell:") ? m.facts.filter((f) => f.path.endsWith("_hi") && f.v === old).map((f) => f.path) : [q.path];
      change(m, Object.fromEntries(same.map((p) => [p, body.value])), [], "Answered");
    } else { s.answers[id][q.id] = String(body.value).trim(); write(m, "A question was answered"); }
    return ok;
  }
  if (what === "tell") {
    const reply = "This is the demo, so I can't understand free text here. Click any fact to change it. On your real site, I make the change you type.";
    m.talk = [...m.talk, { who: "you", text: body.text, at: now() }, { who: "agent", text: reply, changed: [], at: now() }];
    return { reply, changed: [] };
  }
  if (what === "again") { m.status = "working"; m.stage = "Waiting to start"; s.jobs.push({ kind: "draft", at: now(), id, why: "Papers read again" }); return ok; }
  throw new Refuse(NO);
}

export async function answer(path: string, method = "GET", body?: unknown): Promise<any> {
  await new Promise((r) => setTimeout(r, 90)); // a moment, so buttons show that something happened
  try { return copy(run(path, method, body)); } finally { save(); }
}

/** Where a paper or a Word file is, among the files published with the preview. */
export function file(path: string) {
  const [, top, id, rest = ""] = path.split("/");
  const at = (n: string) => import.meta.env.BASE_URL + "preview/" + n;
  if (top === "papers") { const [p, hash] = id.split("#"); return { href: `${at(p + ".pdf")}${hash ? "#" + hash : ""}` }; }
  const m = s.matters.find((x) => x.id === id)!, base = data.matters[id].matter, no = Number(rest.split("version=")[1] ?? m.version);
  const kept = base.versions.some((v) => v.no === no);
  const typed = m.facts.some((f) => f.v !== base.facts.find((b) => b.path === f.path)?.v), all = no === m.version && !typed && m.status === "ready" && (id === "a1" || id === "d4");
  const which = kept ? `v${no}` : all ? "done" : id === "b2" ? "v2" : "v1";
  return { href: at(`${id}-${which}.docx`), download: `Section 14 - ${m.title}.docx`,
    onClick: kept || all ? undefined : () => window.dispatchEvent(new CustomEvent("say", { detail: "This preview gives you the sample Word file, without your own changes. The real site puts them in." })) };
}
