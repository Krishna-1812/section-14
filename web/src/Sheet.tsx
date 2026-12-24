import { memo } from "react";
import { Para, Section, Tbl } from "./api";

type Pick = (path: string, el?: HTMLElement) => void;

function Line({ p, onPick, on }: { p: Para; onPick: Pick; on: string }) {
  if (p.gap) return <div className="gap" />;
  const last = p.s.length - 1;
  return (
    <p className={"a-" + p.a + (p.n ? " numbered" : "") + (p.s.some((s) => s.big) ? " big" : "")} data-n={p.n || undefined}>
      {p.s.map((s, i) => {
        const body = i === last && /\t\s*$/.test(s.t) ? <>{s.t.replace(/[\t\n]+$/, "")}<span className="leader" /></> : s.t;
        const cls = s.b ? "b" : undefined;
        if (!s.h) return <span key={i} className={cls}>{body}</span>;
        if (!s.p) return <mark key={i} className={`${s.h} ${cls ?? ""}`} title="Wording changed or to be checked by the lawyer">{body}</mark>;
        return <mark key={i} role="button" tabIndex={0} data-path={s.p} className={`${s.h} ${cls ?? ""}${on === s.p ? " on" : ""}`} onClick={(e) => onPick(s.p!, e.currentTarget)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(s.p!, e.currentTarget); } }}>{body}</mark>;
      })}
    </p>
  );
}

function Grid({ t, onPick, on }: { t: Tbl; onPick: Pick; on: string }) {
  return (
    <div className={"grid" + (t.box ? " box" : "")}>
      {t.rows.map((r, i) => {
        let at = 0;
        const cols = r.map((c) => { const w = t.grid.slice(at, at + c.span).reduce((a, b) => a + b, 0); at += c.span; return w; });
        return <div className="grid-row" key={i} style={{ gridTemplateColumns: cols.map((w) => `minmax(0, ${w}fr)`).join(" ") }}>{r.map((c, j) => <div key={j} className={r.length > 1 && c.ps.length === 1 && c.ps[0].s.reduce((n, s) => n + s.t.length, 0) < 4 ? "tight" : undefined}>{c.ps.map((p, k) => <Line key={k} p={p} onPick={onPick} on={on} />)}</div>)}</div>;
      })}
    </div>
  );
}

export const Sheet = memo(function Sheet({ sections, onPick, on }: { sections: Section[]; onPick: Pick; on: string }) {
  return (
    <div className="sheets" lang="hi">
      {sections.map((s) => (
        <article className="sheet" key={s.id} id={"s-" + s.id} aria-label={s.title}>
          {s.blocks.map((b, i) => (b.k === "p" ? <Line key={i} p={b} onPick={onPick} on={on} /> : <Grid key={i} t={b} onPick={onPick} on={on} />))}
        </article>))}
    </div>
  );
});
