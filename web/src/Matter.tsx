import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, Fact, file, Matter, Question, Section, useLive } from "./api";
import { ago, Confirm, go, Icon, Link, plural, Punch, Stamp, useAct, useNow } from "./ui";
import { Reading, STATUS } from "./Desk";
import { Engraving } from "./engrave";
import { Petals } from "./scene";
import { Thread } from "./Thread";
import { Sheet } from "./Sheet";

type Tab = "questions" | "facts" | "checks" | "papers" | "history";
type Save = (path: string, value: string) => Promise<boolean>;

function Source({ f }: { f: Fact }) {
  if (f.by === "you") return <span className="src">Confirmed by you</span>;
  if (!f.src.length) return null;
  const s = f.src[0];
  return <a className="src" {...file(`/papers/${s.paper}#page=${s.page}`)} target="_blank" rel="noreferrer" title={s.quote ? `“${s.quote}”` : undefined}>{s.name}, <span className="keep">page {s.page} <Icon n="out" size={12} /></span></a>;
}

/** The right input for each kind of fact. */
function Editor({ kind, choices, start, label, busy, onSave, onCancel }: { kind: Fact["kind"]; choices: string[] | null; start: string; label: string; busy: boolean; onSave: (v: string) => void; onCancel?: () => void }) {
  const [v, set] = useState(start);
  if (choices) return <div className="row choices" role="group" aria-label={label}>{choices.map((c) => <button key={c} type="button" className={"btn" + (c === start ? " solid" : "")} disabled={busy} onClick={() => onSave(c)}>{c}</button>)}{onCancel && <button type="button" className="btn quiet" onClick={onCancel}>Cancel</button>}</div>;
  const hint = { date: "DD-MM-YYYY", money: "28,50,000", hindi: "हिन्दी में लिखें", year: "2027", text: "", choice: "" }[kind];
  return (
    <form className="editor" onSubmit={(e) => { e.preventDefault(); onSave(v); }}>
      {kind === "text" ? <textarea autoFocus aria-label={label} value={v} rows={v.length > 60 ? 3 : 1} onChange={(e) => set(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); onSave(v); } if (e.key === "Escape") onCancel?.(); }} />
        : <input autoFocus aria-label={label} value={v} placeholder={hint} lang={kind === "hindi" ? "hi" : undefined} onChange={(e) => set(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") onCancel?.(); }} />}
      <div className="row"><button className="btn solid" disabled={busy || !v.trim()}>Save</button>{onCancel && <button type="button" className="btn quiet" onClick={onCancel}>Cancel</button>}</div>
    </form>
  );
}
const typed = (kind: Fact["kind"], v: string, shown: string) => (kind === "date" ? shown : kind === "money" ? shown.replace(/^Rs\. /, "") : v);

/** One question at a time. Enter says yes. */
function Ask({ q, m, busy, onAnswer, onSee }: { q: Question; m: Matter; busy: boolean; onAnswer: (v: string) => void; onSee: (p: string) => void }) {
  const [other, setOther] = useState(false);
  const f = q.path ? m.facts.find((x) => x.path === q.path) : undefined;
  const nice = q.suggest && f && f.v === q.suggest ? f.shown : q.suggest;
  const yesNo = q.choices?.length === 2 && q.choices.includes("yes");
  const typing = !q.suggest || other || yesNo;
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || e.repeat || typing || busy || document.querySelector("dialog[open]")) return;
      if ((e.target as HTMLElement).closest("button, a, input, textarea, select, summary, [role=button]")) return;
      e.preventDefault(); onAnswer(q.suggest);
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  });
  return (
    <article className="ask-card">
      <h3>{q.text}</h3>
      {q.why && <p className="muted">{q.why}{f && f.src.length > 0 && <> <Source f={f} /></>}</p>}
      {typing
        ? <Editor kind={q.kind} choices={q.choices} label={q.text} start={other && f ? typed(q.kind, f.v, f.shown) : yesNo ? "" : other ? q.suggest : ""} busy={busy} onSave={onAnswer} onCancel={other ? () => setOther(false) : undefined} />
        : <><p className="suggest" lang={/[\u0900-\u097f]/.test(nice) ? "hi" : undefined}><mark className="green">{nice}</mark></p>
            <div className="row"><button className="btn solid" disabled={busy} onClick={() => onAnswer(q.suggest)}><Icon n="check" /> Yes, use this</button><button className="btn" onClick={() => setOther(true)}>Change it</button>{q.path && <button className="btn quiet see" onClick={() => onSee(q.path!)}>See it in the draft</button>}</div></>}
    </article>
  );
}

function Deck({ m, at, setAt, busy, onAnswer, onSee }: { m: Matter; at: string; setAt: (id: string) => void; busy: boolean; onAnswer: (q: Question, v: string) => void; onSee: (p: string) => void }) {
  const left = m.questions.filter((q) => !q.answered);
  const q = left.find((x) => x.id === at) ?? left[0];
  const i = left.indexOf(q);
  return (
    <div className="deck">
      <div className="stubs" role="group" aria-label={`${plural(left.length, "question")} left`}>
        {m.questions.map((x, n) => <button key={x.id} disabled={x.answered} aria-current={x === q} className={x.answered ? "done" : ""} title={x.text} aria-label={x.answered ? `Question ${n + 1}, answered` : `Question ${n + 1}. ${x.text}`} onClick={() => setAt(x.id)}>{x.answered ? <Icon n="check" size={14} /> : n + 1}</button>)}
      </div>
      <div className={"pile p" + Math.min(3, left.length)}><Ask key={q.id + q.suggest} q={q} m={m} busy={busy} onSee={onSee} onAnswer={(v) => { setAt(left[i + 1]?.id ?? left[0].id); onAnswer(q, v); }} /></div>
      {left.length > 1 && <div className="deck-foot"><span className="keys"><kbd>Enter</kbd> says yes</span><button className="btn quiet" onClick={() => setAt(left[(i + 1) % left.length].id)}>Skip for now <Icon n="next" size={15} /></button></div>}
    </div>
  );
}

function FactRow({ f, open, busy, onOpen, onSave, onConfirm, onSee }: { f: Fact; open: boolean; busy: boolean; onOpen: (p: string) => void; onSave: Save; onConfirm: (p: string) => void; onSee: (p: string) => void }) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => { if (open) ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [open]);
  return (
    <li ref={ref} className={"fact" + (open ? " open" : "")}>
      <button className="fact-head" aria-expanded={open} onClick={() => { onOpen(open ? "" : f.path); if (!open) onSee(f.path); }}>
        <span className="fact-label">{f.short}</span>
        <span className="fact-value">{f.v ? <mark className={f.state === "ok" ? "yellow" : "green"} lang={f.kind === "hindi" || /[\u0900-\u097f]/.test(f.v) ? "hi" : undefined}>{f.shown}</mark> : <em className={f.required ? "need" : undefined}>{f.required ? "Missing" : "Not known"}</em>}</span>
      </button>
      {!open && f.note && <p className="note">{f.note}</p>}
      {open && (
        <div className="fact-more">
          {f.words && <p className="muted" lang="hi">{f.words} रूपये</p>}
          {f.note && <p className="note">{f.note}</p>}
          {f.by !== "you" && f.src.map((s, i) => <p key={i} className="quote">“{s.quote}”<br /><a className="src" {...file(`/papers/${s.paper}#page=${s.page}`)} target="_blank" rel="noreferrer">{s.name}, <span className="keep">page {s.page} <Icon n="out" size={12} /></span></a></p>)}
          {f.by === "you" && <Source f={f} />}
          {f.state === "check" && f.v && <button className="btn" disabled={busy} onClick={() => onConfirm(f.path)}><Icon n="check" /> This is right</button>}
          <Editor key={f.v} kind={f.kind} choices={f.choices} label={f.label} start={typed(f.kind, f.v, f.shown)} busy={busy} onSave={async (v) => { if (await onSave(f.path, v)) onOpen(""); }} onCancel={() => onOpen("")} />
        </div>)}
    </li>
  );
}

function groups(m: Matter) {
  const out: { title: string; kind?: "borrowers" | "properties"; index?: number; facts: Fact[] }[] = [];
  const put = (title: string, f: Fact, kind?: "borrowers" | "properties", index?: number) => {
    let g = out.find((x) => x.title === title);
    if (!g) out.push((g = { title, kind, index, facts: [] }));
    g.facts.push(f);
  };
  for (const f of m.facts) {
    const x = f.path.match(/^(borrowers|properties)\.(\d+)/);
    if (x) put(`${x[1] === "borrowers" ? "Borrower" : "Property"} ${+x[2] + 1}`, f, x[1] as "borrowers", +x[2]);
    else if (/^(main|prayer|filing)\./.test(f.path)) put("Names and filing", f);
    else if (f.path.startsWith("lender.")) put("Lender", f);
    else put("Loan and notice", f);
  }
  const order = (t: string) => (t.startsWith("Loan") ? 0 : t.startsWith("Borrower") ? 1 : t.startsWith("Property") ? 2 : t.startsWith("Names") ? 3 : 4);
  return out.sort((a, b) => order(a.title) - order(b.title) || (a.index ?? 0) - (b.index ?? 0));
}

export function MatterPage({ id }: { id: string }) {
  const { data: m, error, load } = useLive<Matter>(`/matters/${id}`, (x) => (x.status === "working" ? 1200 : x.versions[0] && !x.versions[0].layout ? 3000 : 20000));
  const [read, setRead] = useState<{ version: number; sections: Section[] } | null>(null);
  const [tab, setTab] = useState<Tab>("questions");
  const [open, setOpen] = useState("");
  const [on, setOn] = useState("");
  const [side, setSide] = useState<"work" | "draft">("work");
  const [say, setSay] = useState("");
  const [ask, setAsk] = useState(false);
  const [mail, setMail] = useState<string | null>(null);
  const { act, busy } = useAct();
  const now = useNow(30000);
  const pick = useRef<HTMLInputElement>(null);
  const picked = useRef(false);
  const times = useRef<Record<string, number>>({});
  const pane = useRef<HTMLElement>(null);
  const spot = useRef<HTMLElement | null>(null);
  const [at, setAt] = useState("");
  const [slam, setSlam] = useState(false);
  const was = useRef("");

  useEffect(() => { if (m?.version && m.status !== "working" && m.version !== read?.version) api<{ version: number; sections: Section[] }>(`/matters/${id}/reading`).then(setRead).catch(() => {}); }, [m?.version, m?.status, id, read?.version]);
  useEffect(() => { if (m && !picked.current && m.status !== "working") { picked.current = true; setTab(m.questions.some((q) => !q.answered) ? "questions" : m.facts.length ? "facts" : "papers"); } }, [m]);
  useEffect(() => { if (m) document.title = `${m.title} - Section 14 Desk`; return () => { document.title = "Section 14 Desk"; }; }, [m?.title]);

  /** Show a fact in the draft. Pressing again moves to its next place. */
  const see = useCallback((path: string, quiet = false) => {
    setOn(path); if (!quiet) setSide("draft");
    requestAnimationFrame(() => {
      const all = document.querySelectorAll<HTMLElement>(`[data-path="${path}"]`);
      spot.current = null;
      if (!all.length) return;
      const i = (times.current[path] = quiet ? 0 : ((times.current[path] ?? -1) + 1) % all.length);
      const el = (spot.current = all[i]), box = pane.current!, wide = box.scrollHeight > box.clientHeight + 4 && innerWidth >= 1080;
      const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
      if (wide) box.scrollTo({ top: box.scrollTop + el.getBoundingClientRect().top - box.getBoundingClientRect().top - box.clientHeight * 0.4, behavior });
      else if (!quiet) el.scrollIntoView({ block: "center", behavior });
    });
  }, []);
  const lookUp = useCallback((path: string, el?: HTMLElement) => { spot.current = el ?? document.querySelector<HTMLElement>(`[data-path="${path}"]`); setOn(path); setTab("facts"); setOpen(path); setSide("work"); }, []);
  // the draft always shows what the open question is about
  const ask1 = m && m.status !== "working" && tab === "questions" ? (m.questions.find((q) => q.id === at && !q.answered) ?? m.questions.find((q) => !q.answered)) : undefined;
  useEffect(() => { if (tab !== "questions") return; if (ask1?.path && read) see(ask1.path, true); else if (!ask1?.path) { setOn(""); spot.current = null; } }, [ask1?.id, ask1?.path, tab, read, see]);
  useEffect(() => { if (!m) return; if (was.current === "answers" && m.status === "ready") { setSlam(true); const t = setTimeout(() => setSlam(false), 2600); was.current = m.status; return () => clearTimeout(t); } was.current = m.status; }, [m?.status]);
  const seen = useMemo(() => (m ? groups(m) : []), [m]);

  if (!m) return error ? <main className="broken"><h1>This matter didn't open</h1><p>{error.message}</p><button className="btn" onClick={() => go("/")}>Back to the desk</button></main> : <div className="boot" />;
  const working = m.status === "working";
  const lock = working || !!busy;
  const left = m.questions.filter((q) => !q.answered), given = m.questions.filter((q) => q.answered);
  const post = (path: string, body?: unknown, method = "POST") => async () => { await api(`/matters/${id}${path}`, method, body); await load(); };
  const save: Save = (path, value) => act("save", post("/facts", { changes: { [path]: value } }), "Saved. The draft is updated");
  const bad = m.checks.filter((c) => c.level === "fail").length;
  const v = m.versions[0];
  const TABS: [Tab, string, number][] = [["questions", "Questions", left.length], ["facts", "Facts", 0], ["checks", "Checks", bad], ["papers", "Papers", 0], ["history", "History", 0]];
  const addFiles = (files: FileList) => act("up", async () => { const f = new FormData(); [...files].forEach((x) => f.append("files", x)); await api(`/matters/${id}/papers`, "POST", f); await load(); }, "The agent is reading them");

  return (
    <div className="matter">
      <header className={"case field s-" + m.status} style={{ viewTransitionName: "field" }}>
        <Engraving seed={m.loan_id || m.id} live busy={working} weight={0.8} /><Petals n={9} />
        <nav className="top"><Link to="/" className="ghost"><Icon n="back" /> Desk</Link>{m.version > 0 && !working && <a className="btn paper" {...file(`/matters/${id}/word`)}><Icon n="down" /> Word file</a>}</nav>
        <div className="case-in">
          <div><h1>{m.title}</h1><p><b>{STATUS[m.status]}</b>{m.loan_id && <span className="num">{m.loan_id}</span>}{m.sender && <span>From {m.sender}</span>}{m.in_gmail && <span>Copy in your Gmail drafts</span>}</p></div>
          {m.file_from && <Punch from={m.notice} until={m.file_from} />}
        </div>
      </header>

      {m.version > 0 && <div className="flip" role="group" aria-label="Show"><button aria-pressed={side === "work"} onClick={() => setSide("work")}>Work</button><button aria-pressed={side === "draft"} onClick={() => setSide("draft")}>Draft</button></div>}

      <div className={"split show-" + side + (m.version ? "" : " no-draft")}>
        <main className="work">
          {working && <div className="now"><Reading /><div><b>{m.stage || "Starting"}</b><p>You can leave this page. The work goes on.</p></div></div>}
          {(m.status === "failed" || m.status === "blocked") && <div className="stopped" role="alert"><Icon n="stop" /><div><b>{m.status === "blocked" ? "No draft was made" : "The agent couldn't finish"}</b><p>{m.error}</p><button className="btn" disabled={lock} onClick={() => act("again", post("/again"))}><Icon n="redo" /> Try again</button></div></div>}
          {m.summary && <p className="summary">{m.summary}</p>}

          <div className="tabs" role="tablist">{TABS.map(([k, name, n]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{name}{n > 0 && <span className={"count" + (k === "checks" ? " red" : "")}>{n}</span>}</button>)}</div>

          <div role="tabpanel" className="panel">
            {tab === "questions" && <>
              {left.length > 0 ? <Deck m={m} at={at} setAt={setAt} busy={lock} onSee={(p) => see(p)} onAnswer={(q, val) => act("ans", post("/answer", { id: q.id, value: val }))} />
                : m.facts.length > 0 && m.status !== "blocked" && <div className="empty"><Stamp tone="ready">Ready</Stamp><h3>Every question is answered</h3><p>Download the Word file, open it on a computer with the DevLys 010 font, and give it to the lawyer.</p></div>}
              {given.length > 0 && <details className="given"><summary>{plural(given.length, "answer")} so far</summary><ul>{given.map((q) => { const f = m.facts.find((x) => x.path === q.path); return <li key={q.id}><span>{q.text}</span><b>{f ? f.shown : q.answer}</b>{q.path && <button className="btn quiet" onClick={() => lookUp(q.path!)}>Change</button>}</li>; })}</ul></details>}
            </>}

            {tab === "facts" && <>
              <p className="key"><mark className="yellow">Yellow</mark> is from the papers. <mark className="green">Green</mark> needs a check. The Word file uses the same colours.</p>
              {seen.map((g) => { const many = seen.filter((x) => x.kind === g.kind).length > 1; return (
                <section key={g.title} className="group"><h3>{g.title}{g.kind && many && <button className="btn quiet" disabled={lock} aria-label={`Remove ${g.title}`} onClick={() => act("shape", post("/shape", { op: "remove", kind: g.kind, index: g.index }), `${g.title} is removed`)}>Remove</button>}</h3>
                  <ul>{g.facts.map((f) => <FactRow key={f.path} f={f} open={open === f.path} busy={lock} onOpen={(p) => { setOpen(p); setOn(p); }} onSave={save} onSee={(p) => { if (matchMedia("(min-width: 1080px)").matches) see(p); }} onConfirm={(p) => act("ok", post("/facts", { confirm: [p] }), "Confirmed")} />)}</ul></section>); })}
              {m.facts.length > 0 && <div className="row"><button className="btn" disabled={lock} onClick={() => act("shape", post("/shape", { op: "add", kind: "borrowers" }), "A borrower is added")}><Icon n="plus" /> Borrower</button><button className="btn" disabled={lock} onClick={() => act("shape", post("/shape", { op: "add", kind: "properties" }), "A property is added")}><Icon n="plus" /> Property</button></div>}
            </>}

            {tab === "checks" && <>
              <ul className="checks">{[...m.checks].sort((a, b) => "fwp".indexOf(a.level[0]) - "fwp".indexOf(b.level[0])).map((c, i) => <li key={i} className={c.level}><Icon n={c.level === "pass" ? "check" : c.level === "warn" ? "warn" : "stop"} /><div><b>{c.title}</b>{c.detail && <p>{c.detail}</p>}{c.path && c.level !== "pass" && <button className="btn quiet" onClick={() => lookUp(c.path!)}>Look at this fact</button>}</div></li>)}
                {v && <li className="pass"><Icon n="check" /><div><b>The Word file was read back and matches the template</b><p>Every fact is in the right number of places, no label is left, and unmarked legal wording is unchanged.</p></div></li>}
                {v?.layout && <li className={v.layout.problems.length ? "fail" : v.layout.ran && v.layout.real_font ? "pass" : "warn"}><Icon n={v.layout.problems.length ? "stop" : v.layout.ran && v.layout.real_font ? "check" : "warn"} /><div><b>{!v.layout.ran ? "The pages weren't looked at" : v.layout.problems.length ? "Some pages need a look" : v.layout.real_font ? `${v.layout.pages} pages, no layout problems found` : "The pages weren't checked in the real font"}</b><p>{v.layout.problems.join(" ") || (v.layout.real_font ? "Still have a quick look in Word before printing." : "The DevLys 010 font isn't installed on this site. Look at every page in Word before printing.")}</p></div></li>}
              </ul>
              {m.lawyer.length > 0 && <section className="group"><h3>For the lawyer</h3><ul className="plain">{m.lawyer.map((x) => <li key={x}>{x}</li>)}</ul></section>}
            </>}

            {tab === "papers" && <>
              <ul className="papers">{m.papers.map((p) => <li key={p.id} className={p.problem ? "bad" : ""}><Icon n="paper" size={22} /><div><a {...file(`/papers/${p.id}`)} target="_blank" rel="noreferrer"><b>{p.name}</b></a><p>{p.problem || (p.read ? p.parts.map((x) => `${x.kind}${p.pages > 1 ? `, page${x.to > x.from ? `s ${x.from}-${x.to}` : ` ${x.from}`}` : ""}${x.legibility === "clear" ? "" : x.legibility === "partly" ? " (partly readable)" : " (hard to read)"}`).join(". ") : "Not read yet")}</p>{p.unreadable.length > 0 && <p className="note">Couldn't read page {p.unreadable.join(", ")}</p>}</div><button className="btn quiet" aria-label={`Remove ${p.name}`} disabled={lock} onClick={() => act("rm", async () => { await api(`/papers/${p.id}`, "DELETE"); await load(); }, "Removed. Press Read again to update the facts")}><Icon n="bin" /></button></li>)}</ul>
              <div className="row"><button className="btn" disabled={lock} onClick={() => pick.current?.click()}><Icon n="plus" /> Add papers</button><button className="btn" disabled={lock} onClick={() => act("again", post("/again"))}><Icon n="redo" /> Read again</button><input ref={pick} type="file" hidden multiple onChange={(e) => { if (e.target.files?.length) addFiles(e.target.files); e.target.value = ""; }} /></div>
              {m.facts.length > 0 && m.missing.draft.length + m.missing.filing.length > 0 && <section className="group"><h3>Not received yet</h3><ul className="plain">{[...m.missing.draft, ...m.missing.filing].map((x) => <li key={x}>{x}</li>)}</ul></section>}
              {m.client_text && (mail === null ? <button className="btn" onClick={() => setMail(m.client_text)}><Icon n="mail" /> {m.client_drafted ? "Change the reply to the client" : "Draft a reply asking for them"}</button>
                : <div className="mail"><label htmlFor="mail">To {m.sender}. It stays in your Gmail drafts until you send it.</label><textarea id="mail" rows={12} value={mail} onChange={(e) => setMail(e.target.value)} /><div className="row"><button className="btn solid" disabled={!!busy || !mail.trim()} onClick={() => act("mail", post("/client-draft", { text: mail }), "Saved in your Gmail drafts").then((ok) => ok && setMail(null))}>Save to Gmail drafts</button><button className="btn quiet" onClick={() => setMail(null)}>Cancel</button></div></div>)}
            </>}

            {tab === "history" && <>
              <ul className="versions">{m.versions.map((x) => <li key={x.no}><b>Draft {x.no}</b><div><p>{x.why}</p><time>{ago(x.at, now)}</time></div><a className="btn quiet" {...file(`/matters/${id}/word?version=${x.no}`)} aria-label={`Download draft ${x.no}`}><Icon n="down" /></a></li>)}</ul>
              <div className="row"><button className="btn" onClick={() => act("arc", post("/archive", { archived: !m.archived }), m.archived ? "Back on the desk" : "Moved to finished")}>{m.archived ? "Put back on the desk" : "Mark as finished"}</button><button className="btn quiet red" disabled={lock} onClick={() => setAsk(true)}><Icon n="bin" /> Delete this matter</button></div>
            </>}
          </div>

          {m.facts.length > 0 && (
            <section className="tell">
              {m.talk.length > 0 && <ol className="talk">{m.talk.slice(-6).map((t, i) => <li key={i} className={t.who}><p>{t.text}</p>{t.changed?.map((c) => <button key={c.path} onClick={() => see(c.path)}><span>{c.label}</span><s>{c.from || "blank"}</s><mark className="yellow">{c.to || "blank"}</mark></button>)}</li>)}</ol>}
              <form onSubmit={(e) => { e.preventDefault(); const t = say.trim(); if (t) act("tell", post("/tell", { text: t })).then((ok) => ok && setSay("")); }}>
                <label className="sr" htmlFor="say">Tell the agent what to change</label>
                <textarea id="say" rows={1} value={say} disabled={lock} placeholder={busy === "tell" ? "Thinking" : "Tell the agent what to change"} onChange={(e) => setSay(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form!.requestSubmit(); } }} />
                <button className="btn solid" aria-label="Send to the agent" disabled={lock || !say.trim()}><Icon n="send" /></button>
              </form>
            </section>)}
        </main>

        {m.version > 0 && (
          <section className="draft" aria-label="The draft" ref={pane}>
            <nav className="jump">{read?.sections.map((s) => <button key={s.id} onClick={() => { spot.current = null; document.getElementById("s-" + s.id)?.scrollIntoView({ block: "start", behavior: "smooth" }); }}>{s.title}</button>)}</nav>
            {read && <Sheet sections={read.sections} onPick={lookUp} on={on} />}
          </section>)}
      </div>
      {m.version > 0 && on && (tab === "questions" || (tab === "facts" && open === on)) && <Thread k={on + tab} from={tab === "questions" ? ".ask-card" : ".fact.open"} to={spot} pane={pane} />}
      {slam && <div className="slam" role="status"><Petals n={90} burst /><Stamp tone="ready">Ready for the lawyer</Stamp></div>}
      {ask && <Confirm title="Delete this matter?" text="Its papers, facts and every draft on this site are deleted for good. Your emails in Gmail aren't touched." yes="Delete" onNo={() => setAsk(false)} onYes={() => { setAsk(false); act("del", async () => { await api(`/matters/${id}`, "DELETE"); go("/"); }, "Deleted"); }} />}
    </div>
  );
}
