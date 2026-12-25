import { useRef, useState } from "react";
import { api } from "./api";
import { Engraving } from "./engrave";
import { Sky } from "./scene";
import { Icon, Lamp, useAct } from "./ui";

/** What the person who hosts the site still has to fill in. No settings are shown, only whether they are there. */
export type Setup = { done: { google: boolean; claude: boolean; people: boolean; disk?: boolean }; redirect: string };
function ToDo({ s }: { s: Setup }) {
  const [copied, set] = useState(false);
  // Right after a host gives the site its address, the app may not know it until its next restart.
  const redirect = s.redirect.includes("//localhost") ? location.origin + "/auth/callback" : s.redirect;
  const item = (ok: boolean, title: string, body: React.ReactNode) => <li className={ok ? "ok" : ""}><i>{ok && <Icon n="check" size={16} />}</i><div><b>{title}</b>{ok ? <p>Done</p> : body}</div></li>;
  return (
    <section className="setup">
      <h1>Almost ready</h1>
      <p>Fill these in under Variables on your hosting page, then deploy. After that, your users can connect Gmail.</p>
      <ul>
        {s.done.disk === false && item(false, "Storage", <p>Add a volume to this service and mount it at <code>/data</code>. Without it, every update wipes the papers and drafts.</p>)}
        {item(s.done.google, "Google", <><p><code>GOOGLE_CLIENT_ID</code> and <code>GOOGLE_CLIENT_SECRET</code>. Google asks for this redirect address:</p><div className="copy"><code>{redirect}</code><button className="btn" onClick={() => navigator.clipboard.writeText(redirect).then(() => set(true), () => {})}>{copied ? "Copied" : "Copy"}</button></div></>)}
        {item(s.done.claude, "Claude", <p><code>ANTHROPIC_API_KEY</code>, from platform.claude.com.</p>)}
        {item(s.done.people, "Who may sign in", <p><code>ALLOWED_EMAILS</code>, the full address of each person, separated by commas. For a whole company, use @firm.com.</p>)}
      </ul>
    </section>
  );
}

export function Login({ demo, setup, app, onIn }: { demo: boolean; setup?: Setup | null; app?: string; onIn: () => void }) {
  const { act, busy } = useAct();
  const dial = useRef<HTMLDivElement>(null);
  const problem = new URLSearchParams(location.search).get("problem");
  return (
    <main className="login field">
      <Sky kites={["answers", "ready", "working"].map((tone) => ({ id: tone, tone }))} />
      <Engraving seed="section fourteen" live dial={dial} part={0.7} busy={!!busy} weight={1} />
      <nav className="top"><span className="brand">Section 14 Desk</span><Lamp /></nav>
      <div className="login-in">
        {setup ? <ToDo s={setup} /> : <div className="login-body">
          <h1>The papers arrive.<br />The draft is ready.</h1>
          <p className="lede">An agent checks your Gmail every hour, reads each client's papers and writes the Section 14 set in Hindi. You answer what the papers can't.</p>
          {problem && <p className="problem" role="alert"><Icon n="warn" /> {problem}</p>}
          <div className="row">
            {app && <a className="btn paper big" href={app + "/auth/google"}><Icon n="mail" /> Connect Gmail</a>}
            {demo
              ? <button className={"btn big " + (app ? "line" : "paper")} disabled={!!busy} onClick={() => act("in", async () => { await api("/demo", "POST"); onIn(); })}>Open the demo</button>
              : <a className="btn paper big" href="/auth/google"><Icon n="mail" /> Connect Gmail</a>}
            <p className="small">It saves drafts. It never sends email. <a href={import.meta.env.BASE_URL + "privacy.html"}>Privacy</a></p>
          </div>
        </div>}
        <div className="login-dial" ref={dial} aria-hidden="true">
          <div className="exhibit" lang="hi">
            <b>प्रार्थना-पत्र</b>
            <p>प्रार्थी द्वारा दिनांक <mark style={{ animationDelay: ".7s" }}>14-03-2023</mark> को ऋण राशि <mark style={{ animationDelay: "1.3s" }}>Rs. 28,50,000</mark>/- (अक्षरे <mark style={{ animationDelay: "1.9s" }}>अट्ठाईस लाख पचास हजार</mark> रूपये) का ऋण स्वीकृत किया गया तथा सूचना <mark className="g" style={{ animationDelay: "2.7s" }}>तामील की गई है।</mark></p>
          </div>
        </div>
      </div>
    </main>
  );
}
