import { useEffect, useState } from "react";
import { api, leave, Settings } from "./api";
import { Engraving } from "./engrave";
import { Confirm, go, Icon, Lamp, Link, useAct } from "./ui";

export function SettingsPage({ demo }: { demo: boolean }) {
  const [s, set] = useState<Settings | null>(null);
  const [add, setAdd] = useState("");
  const [ask, setAsk] = useState(false);
  const { act, busy } = useAct();
  useEffect(() => { act("load", async () => set(await api<Settings>("/settings"))); }, []);
  if (!s) return <div className="boot" />;
  const save = (next: Settings, said?: string) => act("save", async () => set(await api<Settings>("/settings", "PUT", next)), said);
  const addOne = async () => { const v = add.trim(); if (v && await save({ ...s, senders: [...s.senders, v] })) setAdd(""); };
  return (
    <>
      <header className="bar field"><Engraving seed="settings" live weight={0.8} /><nav className="top"><Link to="/" className="ghost"><Icon n="back" /> Desk</Link></nav><h1>Settings</h1></header>
      <main className="settings">
        <section>
          <h2>Gmail</h2>
          {demo ? <>
            <p><b>This is a demo, so your own Gmail can't be connected here.</b></p>
            <p className="muted">It uses a made-up mailbox. To see it work, go back to the desk and press <b>Check now</b>. On your own site, a Connect Gmail button appears here.</p>
            <div className="row"><button className="btn solid" onClick={() => go("/")}>Back to the desk</button></div>
          </> : <>
          <p>{s.gmail === "on" ? <>Connected as <b>{s.email}</b>.</> : s.gmail === "reconnect" ? "Google ended the connection. Connect again to go on." : "Not connected."}</p>
          <p className="muted">Google's permission is called “manage drafts and send emails”, because Google has no drafts-only choice. This app has no code that sends.</p>
          <div className="row">
            {s.gmail !== "on" && <a className="btn solid" href="/auth/google"><Icon n="mail" /> Connect Gmail</a>}
            {s.gmail !== "off" && <button className="btn" onClick={() => setAsk(true)}>Disconnect</button>}
          </div>
          </>}
        </section>
        <section>
          <h2>Clients to watch</h2>
          <p className="muted">Papers from these addresses are read straight away. For everyone at a company, use <b>@company.com</b>. Papers from anyone else wait for your OK.</p>
          <ul className="chips">{s.senders.map((x) => <li key={x}>{x}<button aria-label={`Remove ${x}`} disabled={!!busy} onClick={() => save({ ...s, senders: s.senders.filter((y) => y !== x), watching: s.watching && s.senders.length > 1 })}><Icon n="x" size={14} /></button></li>)}</ul>
          <form className="row" onSubmit={(e) => { e.preventDefault(); addOne(); }}>
            <label className="grow"><span className="sr">Client's email address</span><input value={add} onChange={(e) => setAdd(e.target.value)} placeholder="name@company.com" autoComplete="off" spellCheck={false} /></label>
            <button className="btn" disabled={!add.trim() || !!busy}>Add</button>
          </form>
          <label className="tick"><input type="checkbox" checked={s.consent} disabled={!!busy} onChange={(e) => save({ ...s, consent: e.target.checked, watching: s.watching && e.target.checked })} /><span>These clients agree to their papers being read by an AI service (Claude, made by Anthropic).</span></label>
          <label className="tick"><input type="checkbox" checked={s.watching} disabled={!!busy || !s.consent || !s.senders.length} onChange={(e) => save({ ...s, watching: e.target.checked }, e.target.checked ? "Watching has started" : "Watching is off")} /><span><b>Check Gmail every {s.every === 60 ? "hour" : `${s.every} minutes`}</b></span></label>
        </section>
        <section>
          <h2>Drafts</h2>
          <label className="tick"><input type="checkbox" checked={s.internal_draft} disabled={!!busy} onChange={(e) => save({ ...s, internal_draft: e.target.checked })} /><span>Keep a copy in my Gmail drafts, marked “INTERNAL - DO NOT SEND”, with the Word file and the questions.</span></label>
          <label className="tick"><select value={s.lookback_days} disabled={!!busy} onChange={(e) => save({ ...s, lookback_days: +e.target.value })}>{[1, 3, 7, 14, 30].map((n) => <option key={n} value={n}>{n === 1 ? "1 day" : `${n} days`}</option>)}</select><span>How far back the first check looks, and the check after you add a client.</span></label>
        </section>
        <section>
          <h2>Colours</h2>
          <p className="muted">Night colours are easier on the eyes after dark.</p>
          <div className="row"><Lamp /></div>
        </section>
        <section>
          <h2>Leave</h2>
          <div className="row">
            <button className="btn" onClick={() => act("out", async () => { await api("/signout", "POST"); leave(); })}>Sign out</button>
            {!demo && <button className="btn quiet" onClick={() => act("all", async () => { await api("/signout?everywhere=true", "POST"); leave(); })}>Sign out on every device</button>}
          </div>
        </section>
      </main>
      {ask && <Confirm title="Disconnect Gmail?" text="The hourly checks stop. Your matters and drafts stay here." yes="Disconnect" onNo={() => setAsk(false)} onYes={() => { setAsk(false); act("off", async () => { await api("/disconnect", "POST"); go("/"); }, "Gmail is disconnected"); }} />}
    </>
  );
}
