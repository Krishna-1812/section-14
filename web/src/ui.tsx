import { createContext, ReactNode, useContext, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { link, nowMs } from "./api";

// ---------- moving between pages ----------
const still = matchMedia("(prefers-reduced-motion: reduce)");
export function useCalm() {
  const [calm, set] = useState(still.matches);
  useEffect(() => { const f = () => set(still.matches); still.addEventListener("change", f); return () => still.removeEventListener("change", f); }, []);
  return calm;
}
/** Opens a page. Where the browser can, the picture on one page turns into the picture on the next. */
export function go(to: string) {
  const turn = () => { history.pushState(null, "", link(to)); flushSync(() => window.dispatchEvent(new Event("popstate"))); window.scrollTo(0, 0); };
  if (document.startViewTransition && !still.matches) document.startViewTransition(turn); else turn();
}
export function Link({ to, children, ...rest }: { to: string; children: ReactNode } & React.AnchorHTMLAttributes<HTMLAnchorElement>) {
  return <a href={link(to)} {...rest} onClick={(e) => { if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return; e.preventDefault(); go(to); }}>{children}</a>;
}

// ---------- times ----------
export const clock = (s: number) => new Date(s * 1000).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" }).toLowerCase();
export const day = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
export function ago(s: number, now: number) {
  const m = Math.max(0, Math.round((now - s) / 60));
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  if (m < 1440) return `${Math.round(m / 60)} hr ago`;
  return new Date(s * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}
export function useNow(every = 1000) {
  const [now, set] = useState(nowMs() / 1000);
  useEffect(() => { const t = setInterval(() => set(nowMs() / 1000), every); return () => clearInterval(t); }, [every]);
  return now;
}
export const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;

// ---------- messages ----------
const Toast = createContext<(text: string, bad?: boolean) => void>(() => {});
export const useToast = () => useContext(Toast);
export function ToastHost({ children }: { children: ReactNode }) {
  const [t, set] = useState<{ text: string; bad?: boolean; id: number } | null>(null);
  useEffect(() => { if (t) { const x = setTimeout(() => set(null), t.bad ? 7000 : 3500); return () => clearTimeout(x); } }, [t]);
  useEffect(() => { const f = (e: Event) => set({ text: (e as CustomEvent<string>).detail, bad: true, id: Date.now() }); addEventListener("say", f); return () => removeEventListener("say", f); }, []);
  return (
    <Toast.Provider value={(text, bad) => set({ text, bad, id: Date.now() })}>
      {children}
      <div className="toast-spot" role="status" aria-live="polite">{t && <div key={t.id} className={"toast" + (t.bad ? " bad" : "")}>{t.text}</div>}</div>
    </Toast.Provider>
  );
}
/** Runs a request once at a time and shows its error in plain words. */
export function useAct() {
  const toast = useToast();
  const [busy, set] = useState("");
  const act = async (name: string, f: () => Promise<unknown>, done?: string) => {
    if (busy) return false;
    set(name);
    try { await f(); if (done) toast(done); return true; }
    catch (e) { toast((e as Error).message, true); return false; }
    finally { set(""); }
  };
  return { act, busy };
}

// ---------- icons ----------
const P: Record<string, string> = {
  moon: "M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z", sun: "M12 8a4 4 0 1 0 .01 0M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4", next: "M9 5l7 7-7 7",
  down: "M12 4v11m0 0 4.5-4.5M12 15l-4.5-4.5M5 20h14", up: "M12 20V9m0 0 4.5 4.5M12 9l-4.5 4.5M5 4h14", check: "m5 12.5 4.5 4.5L19 7.5", x: "M6 6l12 12M18 6 6 18",
  back: "M15 5l-7 7 7 7", mail: "M4 6h16v12H4zM4 7l8 6 8-6", paper: "M7 3h7l4 4v14H7zM14 3v4h4", gear: "M4 7h10m4 0h2M4 17h2m4 0h10M16 7a2 2 0 1 0-.01 0M8 17a2 2 0 1 0-.01 0",
  warn: "M12 4 3 20h18zM12 10v5m0 2.2v.1", stop: "M12 3a9 9 0 1 0 .01 0M12 7.5v6m0 2.6v.1", edit: "M5 19h3L19 8l-3-3L5 16z", send: "M5 12h13m0 0-5-5m5 5-5 5", redo: "M19 12a7 7 0 1 1-2-4.9M19 4v4h-4", plus: "M12 5v14M5 12h14", bin: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13", scan: "M11 5a6 6 0 1 0 .01 0M20 20l-4.7-4.7", out: "M14 5h5v5M19 5l-8 8M17 14v5H5V7h5",
};
export const Icon = ({ n, size = 18 }: { n: string; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={P[n]} /></svg>
);

// ---------- the night colours ----------
const dark = matchMedia("(prefers-color-scheme: dark)");
const root = document.documentElement;
let chosen: string | null = null;
try { chosen = localStorage.getItem("lamp"); } catch { /* private window */ }
const light = () => { root.dataset.lamp = (chosen ?? (dark.matches ? "on" : "off")); window.dispatchEvent(new Event("lamp")); };
light();
dark.addEventListener("change", light);
export function Lamp() {
  const [on, set] = useState(root.dataset.lamp === "on");
  useEffect(() => { const f = () => set(root.dataset.lamp === "on"); addEventListener("lamp", f); return () => removeEventListener("lamp", f); }, []);
  const flip = () => { chosen = on ? "off" : "on"; try { localStorage.setItem("lamp", chosen); } catch { /* private window */ } light(); };
  return <button className="ghost lamp" onClick={flip}><Icon n={on ? "sun" : "moon"} /> <span>{on ? "Day" : "Night"}</span></button>;
}

/** The 60 days after the notice, as 60 holes. One is punched each day. */
export function Punch({ from, until }: { from: string; until: string }) {
  if (!from || !until) return <p className="punch-say">No notice date yet</p>;
  const gone = Math.max(0, Math.floor((nowMs() - new Date(from + "T00:00:00").getTime()) / 864e5));
  const left = Math.ceil((new Date(until + "T00:00:00").getTime() - nowMs()) / 864e5);
  const holes = left > 0 ? Math.min(59, gone) : 60;
  return (
    <div className={"punch" + (left > 0 ? " wait" : "")}>
      <div className="holes" role="img" aria-label={left > 0 ? `${holes} of 60 days have passed` : "60 days have passed"}>{[...Array(60)].map((_, i) => <i key={i} className={i < holes ? "p" : i === holes ? "today" : ""} />)}</div>
      <p className="punch-say">{left > 0 ? <>Don't file before <b>{day(until)}</b></> : "60 days have passed"}</p>
    </div>
  );
}

export const Stamp = ({ children, tone = "" }: { children: ReactNode; tone?: string }) => <span className={"stamp " + tone}><span>{children}</span></span>;

export function Confirm({ title, text, yes, onYes, onNo }: { title: string; text: string; yes: string; onYes: () => void; onNo: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} className="ask" onCancel={(e) => { e.preventDefault(); onNo(); }} onClick={(e) => { if (e.target === ref.current) onNo(); }}>
      <h2>{title}</h2><p>{text}</p>
      <div className="row end"><button className="btn" onClick={onNo}>Cancel</button><button className="btn danger" onClick={onYes}>{yes}</button></div>
    </dialog>
  );
}
