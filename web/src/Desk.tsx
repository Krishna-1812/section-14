import { DragEvent, PointerEvent, useRef, useState } from "react";
import { api, Card, Desk, link, prime, useLive } from "./api";
import { Engraving } from "./engrave";
import { Flower, Sky } from "./scene";
import { ago, clock, go, Icon, Lamp, Link, plural, Punch, Stamp, useAct, useNow } from "./ui";

export const STATUS: Record<Card["status"], string> = { working: "Working", answers: "Needs answers", ready: "Ready for the lawyer", blocked: "Stopped", failed: "Didn't finish" };

/** Sheets passing under a reading light, shown only while the agent really is reading. */
export const Reading = () => <div className="reading" aria-hidden="true"><i /><i /><i><u /><u /><u /><u /><u /></i><b /></div>;

function Hero({ d, onScan, onFiles, busy }: { d: Desk; onScan: () => void; onFiles: (f: FileList) => void; busy: string }) {
  const now = useNow();
  const pick = useRef<HTMLInputElement>(null);
  const dial = useRef<HTMLDivElement>(null);
  const a = d.agent;
  const on = a.gmail === "on" && a.watching;
  const working = d.matters.find((m) => m.status === "working");
  const left = Math.max(0, (a.next_scan ?? now) - now);
  const part = on && a.next_scan ? Math.min(1, Math.max(0, 1 - left / (a.every * 60))) : 0;
  const mins = Math.ceil(left / 60);
  const waiting = d.matters.filter((m) => !m.archived && m.status === "answers" && m.questions > 0);
  const asks = waiting.reduce((n, m) => n + m.questions, 0);
  const title = working ? "Reading new papers" : a.busy ? "Checking Gmail" : a.gmail === "reconnect" ? "Gmail needs connecting again" : a.gmail === "off" ? "Gmail isn't connected" : !a.watching ? "Not watching yet"
    : asks ? `${plural(asks, "question")} ${asks === 1 ? "needs" : "need"} your answer` : d.matters.length ? "Nothing needs you now" : "Waiting for the first papers";
  const sub = working ? `${working.title}. ${working.stage}.` : a.gmail !== "on" ? "New papers won't be picked up until you connect it." : !a.watching ? "Add your clients' email addresses and the agent starts checking every hour."
    : `Next check at ${clock(a.next_scan ?? now)}. Watching ${plural(a.senders, "sender")}.`;
  return (
    <header className="hero field">
      <Sky kites={d.matters.filter((m) => !m.archived).map((m) => ({ id: m.id, tone: m.status }))} />
      <Engraving seed="section fourteen" live dial={dial} part={part} busy={a.busy || !!working} weight={0.9} />
      <nav className="top"><Link to="/" className="brand">Section 14 Desk</Link><div className="row"><Lamp /><Link to="/settings" className="ghost"><Icon n="gear" /> <span>Settings</span></Link></div></nav>
      <div className="hero-in">
        <div className="hero-text">
          <h1 aria-live="polite">{title}</h1>
          <p>{sub}</p>
          <div className="row">
            {a.gmail !== "on" ? <a className="btn paper big" href="/auth/google"><Icon n="mail" /> Connect Gmail</a>
              : !a.watching ? <button className="btn paper big" onClick={() => go("/settings")}>Choose who to watch</button>
              : asks > 0 && <button className="btn paper big" onClick={async () => { await prime(`/matters/${waiting[0].id}`); go(`/matter/${waiting[0].id}`); }}>Start answering <Icon n="next" /></button>}
            {on && <button className={"btn big " + (asks ? "line" : "paper")} onClick={onScan} disabled={a.busy || !!busy}><Icon n="scan" /> Check now</button>}
            <button className="btn line big" onClick={() => pick.current?.click()} disabled={!!busy}><Icon n="up" /> {busy === "up" ? "Uploading" : "Upload papers"}</button>
            <input ref={pick} type="file" multiple hidden accept=".pdf,.jpg,.jpeg,.png,.webp,.tif,.tiff,.heic,.docx,.zip" onChange={(e) => { if (e.target.files?.length) onFiles(e.target.files); e.target.value = ""; }} />
          </div>
        </div>
        <div className="dial" ref={dial}>
          {a.busy || working ? <Reading /> : on ? <p><b>{mins > 99 ? Math.round(mins / 60) : mins}</b><span>{mins > 99 ? "hours" : mins === 1 ? "minute" : "minutes"}<br />to next check</span></p> : <p><b className="off">Off</b></p>}
        </div>
      </div>
    </header>
  );
}

/** The last 24 hours as a garland. A bead for each check, a flower for each time something happened. */
function Tape({ d, now }: { d: Desk; now: number }) {
  const at = (s: number) => 1 - (now - s) / 86400, swags = 8;
  const dip = (u: number) => { const k = (u * swags) % 1; return 16 + 26 * 4 * k * (1 - k); };
  const put = (s: number) => ({ left: `${at(s) * 100}%`, top: dip(at(s)) });
  const hours = [...Array(9)].map((_, i) => { const t = new Date((now - i * 3 * 3600) * 1000); t.setMinutes(0, 0, 0); return t.getTime() / 1000; }).filter((s) => now - s < 84600 && now - s > 3000);
  const happened = d.events.filter((e) => e.matter && now - e.at < 86400);
  const checks = d.agent.scans.filter((s) => now - s < 86400);
  return (
    <div className="tape" role="img" aria-label={`In the last 24 hours the agent checked Gmail ${checks.length} times and did ${plural(happened.length, "thing")}`}>
      <div className="tape-in">
        <svg viewBox="0 0 800 60" preserveAspectRatio="none"><path d={[...Array(swags)].map((_, i) => `M${i * 100} 16Q${i * 100 + 50} 68 ${i * 100 + 100} 16`).join("")} /></svg>
        {checks.map((s) => <i key={s} style={put(s)} title={`Checked Gmail at ${clock(s)}`} />)}
        {happened.map((e) => <b key={e.id} className={"e-" + e.kind} style={put(e.at)} title={`${clock(e.at)}. ${e.text}`}><Flower /></b>)}
        {hours.map((s, i) => <span key={s} className={i % 2 ? "odd" : ""} style={{ left: `${at(s) * 100}%` }}>{new Date(s * 1000).toLocaleTimeString("en-IN", { hour: "numeric" }).toLowerCase()}</span>)}
        <em>Now</em>
      </div>
    </div>
  );
}

function tilt(e: PointerEvent<HTMLElement>) {
  if (e.pointerType !== "mouse" || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const el = e.currentTarget, b = el.getBoundingClientRect(), x = (e.clientX - b.left) / b.width, y = (e.clientY - b.top) / b.height;
  el.style.setProperty("--ry", `${(x - 0.5) * 11}deg`); el.style.setProperty("--rx", `${(0.5 - y) * 9}deg`);
}
const flat = (e: PointerEvent<HTMLElement>) => ["--rx", "--ry"].forEach((k) => e.currentTarget.style.removeProperty(k));

function Note({ m, i = 0 }: { m: Card; i?: number }) {
  const field = useRef<HTMLDivElement>(null);
  const to = `/matter/${m.id}`;
  return (
    <li style={{ animationDelay: `${i * 90}ms` }}>
      <a href={link(to)} className={"bond s-" + m.status} onPointerMove={tilt} onPointerLeave={flat}
        onClick={async (e) => { if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return; e.preventDefault(); await prime(`/matters/${m.id}`); field.current?.style.setProperty("view-transition-name", "field"); go(to); }}>
        <div className="bond-paper">
          <div className="bond-field field" ref={field}>
            <Engraving seed={m.loan_id || m.id} busy={m.status === "working"} live={m.status === "working"} weight={0.75} />
            <p className="serial">{m.loan_id || "New papers"}</p>
            <p className="amount">{m.dues ? m.dues.replace("Rs. ", "₹") : ""}</p>
          </div>
          <div className="bond-body">
            <h3>{m.title}</h3>
            <p className="where">{m.district ? <span lang="hi">{m.district}</span> : m.sender || "Uploaded"}</p>
            {m.status === "working" ? <p className="say">{m.stage}</p> : m.status === "blocked" || m.status === "failed" ? <p className="say">{m.error}</p> : <Punch from={m.notice} until={m.file_from} />}
          </div>
        </div>
        {m.status === "answers" ? <span className="tab-tag"><b>{m.questions}</b> {m.questions === 1 ? "question" : "questions"}</span> : <Stamp tone={m.status}>{m.status === "ready" ? "Ready" : STATUS[m.status]}</Stamp>}
      </a>
    </li>
  );
}

export function DeskPage() {
  const { data: d, error, load } = useLive<Desk>("/desk", (x) => (x.agent.busy || x.matters.some((m) => m.status === "working") ? 1500 : 15000));
  const { act, busy } = useAct();
  const [over, setOver] = useState(false);
  const [old, setOld] = useState(false);
  const [all, setAll] = useState(false);
  const now = useNow(30000);
  if (!d) return error ? <main className="broken"><h1>The desk didn't open</h1><p>{error.message}</p><button className="btn" onClick={load}>Try again</button></main> : <div className="boot field" />;

  const upload = (files: FileList) => act("up", async () => {
    const f = new FormData();
    [...files].forEach((x) => f.append("files", x));
    const r = await api<{ id: string }>("/matters", "POST", f);
    go(`/matter/${r.id}`);
  });
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); if (e.dataTransfer.files.length) upload(e.dataTransfer.files); };
  const live = d.matters.filter((m) => !m.archived), done = d.matters.filter((m) => m.archived);
  const answer = (id: string, action: string, said?: string) => act(action, async () => { await api(`/held/${id}`, "POST", { action }); await load(); }, said);

  return (
    <div onDragOver={(e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); setOver(true); } }} onDragLeave={(e) => { if (e.currentTarget === e.target || !e.relatedTarget) setOver(false); }} onDrop={drop}>
      {over && <div className="drop">Drop one client's papers to start a draft</div>}
      <Hero d={d} busy={busy} onFiles={upload} onScan={() => act("scan", async () => { await api("/scan", "POST"); await load(); })} />
      <Tape d={d} now={now} />
      <main className="desk">
        {d.held.map((h) => (
          <section className="held" key={h.id}>
            <span className="envelope" aria-hidden="true"><i /></span>
            <div><h2>Someone new sent papers</h2><p><b>{h.from}</b> {ago(h.at, now)}. {h.subject || "No subject"}</p><p className="muted">{h.files.join(", ")}</p><p className="muted">Nothing has been read yet.</p></div>
            <div className="row">
              <button className="btn solid" disabled={!!busy} onClick={() => answer(h.id, "take", "The agent is reading them")}>Draft this</button>
              <button className="btn" disabled={!!busy} onClick={() => answer(h.id, "trust", "Added to your list")}>Always trust</button>
              <button className="btn quiet" disabled={!!busy} onClick={() => answer(h.id, "ignore")}>Ignore</button>
            </div>
          </section>))}
        <section>
          <h2>Matters</h2>
          {live.length ? <ul className="bonds">{live.map((m, i) => <Note key={m.id} m={m} i={i} />)}</ul>
            : <div className="empty"><h3>No matters yet</h3><p>Drop a client's papers anywhere on this page, or let the agent find them in Gmail.</p></div>}
          {done.length > 0 && <><button className="btn quiet" onClick={() => setOld(!old)} aria-expanded={old}>{old ? "Hide" : "Show"} {plural(done.length, "finished matter")}</button>{old && <ul className="bonds old">{done.map((m) => <Note key={m.id} m={m} />)}</ul>}</>}
        </section>
      </main>
      <section className="log-band">
        <div>
          <h2>What the agent did</h2>
          <ol className="log">{d.events.slice(0, all ? 30 : 9).map((e) => { const t = d.matters.find((m) => m.id === e.matter)?.title; return (
            <li key={e.id} className={"e-" + e.kind}><time>{ago(e.at, now)}</time>{e.matter ? <Link to={`/matter/${e.matter}`}>{t && <b>{t}. </b>}{e.text}</Link> : <span>{e.text}</span>}</li>); })}</ol>
          {d.events.length > 9 && <button className="btn quiet" onClick={() => setAll(!all)}>{all ? "Show less" : "Show more"}</button>}
        </div>
      </section>
    </div>
  );
}
