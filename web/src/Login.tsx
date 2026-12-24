import { useRef } from "react";
import { api } from "./api";
import { Engraving } from "./engrave";
import { Sky } from "./scene";
import { Icon, Lamp, useAct } from "./ui";

export function Login({ demo, onIn }: { demo: boolean; onIn: () => void }) {
  const { act, busy } = useAct();
  const dial = useRef<HTMLDivElement>(null);
  const problem = new URLSearchParams(location.search).get("problem");
  return (
    <main className="login field">
      <Sky kites={["answers", "ready", "working"].map((tone) => ({ id: tone, tone }))} />
      <Engraving seed="section fourteen" live dial={dial} part={0.7} busy={!!busy} weight={1} />
      <nav className="top"><span className="brand">Section 14 Desk</span><Lamp /></nav>
      <div className="login-in">
        <div className="login-body">
          <h1>The papers arrive.<br />The draft is ready.</h1>
          <p className="lede">An agent checks your Gmail every hour, reads each client's papers and writes the Section 14 set in Hindi. You answer what the papers can't.</p>
          {problem && <p className="problem" role="alert"><Icon n="warn" /> {problem}</p>}
          <div className="row">
            {demo
              ? <button className="btn paper big" disabled={!!busy} onClick={() => act("in", async () => { await api("/demo", "POST"); onIn(); })}>Open the demo</button>
              : <a className="btn paper big" href="/auth/google"><Icon n="mail" /> Connect Gmail</a>}
            <p className="small">It saves drafts. It never sends email.</p>
          </div>
        </div>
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
