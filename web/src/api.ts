import { useCallback, useEffect, useRef, useState } from "react";

export type Card = { id: string; status: "working" | "answers" | "ready" | "blocked" | "failed"; stage: string; error: string; title: string; sender: string; created: number; updated: number; archived: number; loan_id: string; dues: string; district: string; papers: number; questions: number; asked: number; notice: string; file_from: string; version: number };
export type Ev = { id: number; matter: string | null; kind: string; text: string; at: number };
export type Held = { id: string; from: string; subject: string; files: string[]; at: number };
export type Desk = { agent: { gmail: "on" | "off" | "reconnect"; watching: boolean; last_scan: number | null; next_scan: number | null; every: number; busy: boolean; senders: number; now: number; scans: number[] }; matters: Card[]; held: Held[]; events: Ev[] };
export type Src = { paper: string; name: string; page: number; quote: string };
export type Fact = { path: string; label: string; short: string; kind: "text" | "hindi" | "date" | "money" | "year" | "choice"; choices: string[] | null; required: boolean; shown: string; words: string; v: string; state: "ok" | "check" | "missing"; note: string; src: Src[]; by: "agent" | "you" };
export type Question = { id: string; text: string; suggest: string; path: string | null; choices: string[] | null; why: string; kind: Fact["kind"]; answered: boolean; answer: string };
export type Check = { level: "pass" | "warn" | "fail"; title: string; detail: string; path: string | null };
export type Paper = { id: string; name: string; pages: number; size: number; problem: string; read: boolean; parts: { kind: string; from: number; to: number; legibility: string }[]; unreadable: number[] };
export type Version = { no: number; why: string; at: number; layout: { ran: boolean; real_font: boolean; pages: number; problems: string[] } | null };
export type Talk = { who: "you" | "agent"; text: string; changed?: { label: string; from: string; to: string; path: string }[]; at: number };
export type Matter = Card & { subject: string; summary: string; facts: Fact[]; questions: Question[]; checks: Check[]; lawyer: string[]; papers: Paper[]; missing: { draft: string[]; filing: string[] }; versions: Version[]; talk: Talk[]; client_text: string; client_drafted: boolean; in_gmail: boolean; events: Ev[] };
export type Seg = { t: string; b?: 1; h?: "yellow" | "green"; p?: string; big?: 1 };
export type Para = { k: "p"; a: string; n: number; s: Seg[]; gap?: 1 };
export type Tbl = { k: "t"; grid: number[]; rows: { span: number; ps: Para[] }[][]; box: boolean };
export type Section = { id: string; title: string; blocks: (Para | Tbl)[] };
export type Settings = { senders: string[]; watching: boolean; consent: boolean; internal_draft: boolean; lookback_days: number; email: string; gmail: string; every: number };

/** Only in the website preview (npm run pages). In the real app this is null, and none of it is in the build. */
const preview = import.meta.env.MODE === "pages" ? await import("./preview") : null;
export const nowMs = () => Date.now() + (preview?.shift ?? 0);
export const file = (path: string): { href: string; download?: string; onClick?: () => void } => (preview ? preview.file(path) : { href: "/api" + path });
/** The preview keeps its pages after a #, because GitHub Pages has only one real page. */
export const link = (to: string) => (preview ? "#" + to : to);
export const here = () => (preview ? location.hash.slice(1) || "/" : location.pathname);
export const leave = () => { if (preview) { location.hash = "/"; location.reload(); } else location.href = "/"; };

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  if (preview) {
    try { return await preview.answer(path, method, body); }
    catch (e) { const { message, status } = e as ApiError; if (status === 401) window.dispatchEvent(new Event("signed-out")); throw new ApiError(message, status); }
  }
  let r: Response;
  try {
    r = await fetch("/api" + path, {
      method,
      headers: { "x-desk": "1", ...(body && !(body instanceof FormData) ? { "content-type": "application/json" } : {}) },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("The site can't be reached. Check your internet connection.", 0);
  }
  if (r.status === 401) { window.dispatchEvent(new Event("signed-out")); }
  if (!r.ok) {
    const d = await r.json().catch(() => null);
    throw new ApiError(typeof d?.detail === "string" ? d.detail : "That didn't work. Please try again.", r.status);
  }
  return r.json();
}

/** Loads a path and keeps it fresh. `every` can depend on the data, so we ask more often while the agent works. */
const kept = new Map<string, unknown>();
window.addEventListener("signed-out", () => kept.clear());
/** Fetches a page's data just before it opens, so it doesn't start empty. Waits half a second at most. */
export const prime = (path: string) => Promise.race([api(path).then((d) => { kept.set(path, d); }, () => {}), new Promise((r) => setTimeout(r, 500))]);
export function useLive<T>(path: string, every: (d: T) => number) {
  const [data, setData] = useState<T | null>((kept.get(path) as T) ?? null);
  const [error, setError] = useState<ApiError | null>(null);
  const gap = useRef(every);
  gap.current = every;
  const run = useRef({ on: false, asked: 0, shown: 0, timer: 0 });
  /** Every refresh, by clock or by a button, sets the next one from what it found. */
  const load = useCallback(async (): Promise<T | null> => {
    const r = run.current, n = ++r.asked;
    let d: T | null = null, bad: ApiError | null = null;
    try { d = await api<T>(path); } catch (e) { bad = e as ApiError; }
    if (!r.on || r !== run.current || n < r.shown) return d; // left the page, or a newer answer is already shown
    r.shown = n;
    if (d) { kept.set(path, d); setData(d); }
    setError(bad);
    clearTimeout(r.timer);
    r.timer = window.setTimeout(load, d ? gap.current(d) : 8000);
    return d;
  }, [path]);
  useEffect(() => {
    const r = { on: true, asked: 0, shown: 0, timer: 0 };
    run.current = r;
    setData((kept.get(path) as T) ?? null);
    load();
    const seen = () => { if (document.hidden) clearTimeout(r.timer); else load(); };
    document.addEventListener("visibilitychange", seen);
    return () => { r.on = false; clearTimeout(r.timer); document.removeEventListener("visibilitychange", seen); };
  }, [load]);
  return { data, error, load };
}
