import { memo, ReactNode, useEffect, useRef } from "react";
import { useCalm } from "./ui";

// ---------- small drawing tools ----------
const f = (n: number) => +n.toFixed(1);
/** A pointed Rajasthani arch standing on (x, y). */
const arch = (x: number, y: number, w: number, h: number) => `M${f(x - w / 2)} ${f(y)}V${f(y - h * 0.5)}C${f(x - w / 2)} ${f(y - h * 0.76)} ${f(x - w * 0.16)} ${f(y - h * 0.8)} ${f(x)} ${f(y - h)}C${f(x + w * 0.16)} ${f(y - h * 0.8)} ${f(x + w / 2)} ${f(y - h * 0.76)} ${f(x + w / 2)} ${f(y - h * 0.5)}V${f(y)}Z`;
const onion = (x: number, y: number, w: number) => `M${f(x - w * 0.42)} ${f(y)}C${f(x - w * 0.68)} ${f(y - w * 0.42)} ${f(x - w * 0.16)} ${f(y - w * 0.56)} ${f(x)} ${f(y - w * 0.86)}C${f(x + w * 0.16)} ${f(y - w * 0.56)} ${f(x + w * 0.68)} ${f(y - w * 0.42)} ${f(x + w * 0.42)} ${f(y)}Z`;

/** A little domed pavilion. */
function Chhatri({ x, y, w }: { x: number; y: number; w: number }) {
  const h = w * 0.62;
  return <g><path className="wall" d={`M${x - w / 2} ${y}h${w}v${-h}h${-w}z`} />{[-1, 0, 1].map((i) => <path key={i} className="win" d={arch(x + i * w * 0.31, y, w * 0.23, h * 0.84)} />)}<rect className="trim" x={x - w * 0.6} y={y - h - 5} width={w * 1.2} height="6" rx="3" /><path className="dome" d={onion(x, y - h - 4, w)} /><path className="pin" d={`M${x} ${y - h - 4 - w * 0.84}v${-w * 0.2}`} /><circle className="trim" cx={x} cy={y - h - 6 - w * 1.04} r={w * 0.045 + 1} /></g>;
}
/** One screened balcony of the Hawa Mahal. */
function Bay({ x, y, w, h }: { x: number; y: number; w: number; h: number }) {
  return <g><rect className="wall" x={x - w / 2} y={y - h} width={w} height={h} /><rect className="bay" x={x - w * 0.37} y={y - h * 0.8} width={w * 0.74} height={h * 0.72} rx="2" /><path className="win" d={arch(x, y - h * 0.16, w * 0.4, h * 0.52)} /><path className="dome" d={`M${f(x - w * 0.45)} ${f(y - h * 0.78)}Q${f(x)} ${f(y - h * 1.2)} ${f(x + w * 0.45)} ${f(y - h * 0.78)}Z`} /><rect className="trim" x={x - w * 0.44} y={y - h * 0.12} width={w * 0.88} height={h * 0.09} rx="2" /></g>;
}
const Palace = memo(function Palace() {
  const base = 330, w = 33, h = 37, tiers = [15, 13, 9, 7, 3];
  return (
    <g>
      {tiers.map((n, t) => <g key={t}>{[...Array(n)].map((_, i) => <Bay key={i} x={800 + (i - (n - 1) / 2) * w} y={base - t * h} w={w} h={h} />)}<rect className="trim" x={800 - (n * w) / 2 - 5} y={base - (t + 1) * h - 2} width={n * w + 10} height="4" rx="2" /></g>)}
      <Chhatri x={800} y={base - 5 * h - 2} w={30} /><Chhatri x={800 - 5.5 * w} y={base - 2 * h - 2} w={22} /><Chhatri x={800 + 5.5 * w} y={base - 2 * h - 2} w={22} /><Chhatri x={800 - 7 * w} y={base - h - 2} w={24} /><Chhatri x={800 + 7 * w} y={base - h - 2} w={24} />
    </g>
  );
});
const Wing = ({ x, n }: { x: number; n: number }) => (
  <g><rect className="wall" x={x} y="236" width={n * 46} height="110" />{[...Array(n)].map((_, i) => <g key={i}><path className="bay" d={arch(x + 23 + i * 46, 330, 36, 78)} /><path className="win" d={arch(x + 23 + i * 46, 330, 24, 62)} /></g>)}<path className="trim" d={[...Array(n * 4)].map((_, i) => `M${x + 1 + i * 11.5} 238v-9q4.7 -7 9.4 0v9z`).join("")} /><Chhatri x={x + 26} y={230} w={38} /><Chhatri x={x + n * 46 - 26} y={230} w={38} /></g>
);
/** A bush of blossom: many small round petals in three tints. */
const Bloom = ({ x, y, s }: { x: number; y: number; s: number }) => <g transform={`translate(${x} ${y}) scale(${s})`}><ellipse className="leaf" cx="0" cy="8" rx="78" ry="38" />{[...Array(46)].map((_, i) => { const a = i * 2.4, r = Math.sqrt(i / 46); return <circle key={i} className={"b" + (i % 3)} cx={f(Math.cos(a) * r * 82)} cy={f(Math.sin(a) * r * 38)} r={f(7 + (i * 7) % 6)} />; })}</g>;

const Cloud = ({ c }: { c: string }) => <svg className={"cloud " + c} viewBox="0 0 220 80" aria-hidden="true"><path d="M20 70c-24 0-24-30 0-31 0-22 32-28 42-11 9-27 52-28 60 0 17-13 42-3 40 18 30-5 40 24 14 24z" /></svg>;
const Birds = () => <svg className="birds" viewBox="0 0 160 60" aria-hidden="true">{[[20, 30, 1], [58, 16, 0.8], [92, 34, 0.7], [128, 20, 0.6]].map(([x, y, s], i) => <g key={i} transform={`translate(${x} ${y}) scale(${s})`}><path style={{ animationDelay: `${i * -0.23}s` }} d="M-14 -5Q-6 -9 0 0Q6 -9 14 -5" /></g>)}</svg>;
export type KiteOf = { id: string; tone: string };
const Kite = ({ tone, i }: { tone: string; i: number }) => <svg className={`kite k${i} s-${tone}`} viewBox="0 0 120 300" aria-hidden="true"><path className="string" d="M60 62Q30 180 92 300" /><g className="sail"><path className="k1" d="M60 6 104 58 60 118 16 58Z" /><path className="k2" d="M60 6 104 58 60 58Z M60 118 16 58 60 58Z" /><path className="rib" d="M60 6V118M16 58Q60 26 104 58" /><path className="k3" d="m60 114-15 24h30z" /></g></svg>;

/** Petals on the wind. They lean away from the pointer. With `burst`, they fly out once from the middle. */
export function Petals({ n = 24, burst = false }: { n?: number; burst?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const calm = useCalm();
  useEffect(() => {
    if (calm) return;
    const c = ref.current!, x = c.getContext("2d")!, host = c.parentElement!;
    let w = 0, h = 0, frame = 0, last = performance.now(), seen = true, wind = 0;
    const size = () => { const s = Math.min(2, devicePixelRatio || 1); w = c.offsetWidth; h = c.offsetHeight; c.width = w * s; c.height = h * s; x.setTransform(s, 0, 0, s, 0, 0); };
    size();
    const tints = ["#f7b4c6", "#fbd0da", "#d9c8f5", "#ffd3bd", "#c9e0f7"];
    const all = [...Array(n)].map((_, i) => {
      const a = Math.random() * 6.28, v = 160 + Math.random() * 420;
      return { x: burst ? w / 2 : Math.random() * w, y: burst ? h / 2 : Math.random() * h, vx: burst ? Math.cos(a) * v * 1.4 : 0, vy: burst ? Math.sin(a) * v - 140 : 0, s: 5 + Math.random() * 7, r: a, p: Math.random() * 6, t: tints[i % 5], life: burst ? 1.7 + Math.random() : 1e9 };
    });
    const step = (ms: number) => {
      frame = 0;
      if (!seen || document.hidden) return;
      const dt = Math.min(0.05, (ms - last) / 1000); last = ms; wind *= 0.985;
      x.clearRect(0, 0, w, h);
      for (const q of all) {
        q.p += dt; q.vx *= 1 - dt * 1.6; q.vy *= 1 - dt * 1.6; q.life -= dt;
        q.x += (q.vx + 14 + Math.sin(q.p * 1.1) * 22 + wind * q.s * 0.12) * dt; q.y += (q.vy + 13 + q.s * 2.2) * dt; q.r += dt * (0.4 + Math.sin(q.p) * 0.7);
        if (!burst) { if (q.y > h + 14) { q.y = -14; q.x = Math.random() * w; } if (q.x > w + 14) q.x = -14; if (q.x < -14) q.x = w + 14; }
        if (q.life <= 0) continue;
        x.save(); x.translate(q.x, q.y); x.rotate(q.r); x.scale(1, 0.55 + 0.45 * Math.abs(Math.sin(q.p * 1.3))); x.globalAlpha = Math.min(0.9, q.life);
        x.fillStyle = q.t; x.beginPath(); x.moveTo(0, -q.s); x.bezierCurveTo(q.s, -q.s * 0.7, q.s * 0.8, q.s * 0.7, 0, q.s); x.bezierCurveTo(-q.s * 0.8, q.s * 0.7, -q.s, -q.s * 0.7, 0, -q.s); x.fill(); x.restore();
      }
      frame = requestAnimationFrame(step);
    };
    const wake = () => { if (!frame && seen && !document.hidden) { last = performance.now(); frame = requestAnimationFrame(step); } };
    const move = (e: PointerEvent) => { wind = Math.max(-160, Math.min(160, wind + e.movementX * 1.6)); };
    const ro = new ResizeObserver(size); ro.observe(c);
    const io = new IntersectionObserver(([e]) => { seen = e.isIntersecting; wake(); }); io.observe(c);
    host.addEventListener("pointermove", move); document.addEventListener("visibilitychange", wake); wake();
    return () => { cancelAnimationFrame(frame); ro.disconnect(); io.disconnect(); host.removeEventListener("pointermove", move); document.removeEventListener("visibilitychange", wake); };
  }, [n, burst, calm]);
  return <canvas ref={ref} className="petals" aria-hidden="true" />;
}

/** The pastel morning behind a page. Layers slide a little with the pointer, near ones more than far ones. */
export function Sky({ kites = [], children }: { kites?: KiteOf[]; children?: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const calm = useCalm();
  useEffect(() => {
    const host = ref.current!.parentElement!;
    if (calm) return;
    const move = (e: PointerEvent) => { if (e.pointerType !== "mouse") return; const b = host.getBoundingClientRect(); ref.current?.style.setProperty("--mx", ((e.clientX - b.left) / b.width - 0.5).toFixed(3)); ref.current?.style.setProperty("--my", ((e.clientY - b.top) / b.height - 0.5).toFixed(3)); };
    host.addEventListener("pointermove", move);
    return () => host.removeEventListener("pointermove", move);
  }, [calm]);
  return (
    <div className="sky" ref={ref} aria-hidden="true">
      <div className="stars" />
      <div className="far"><Cloud c="c1" /><Cloud c="c2" /><Cloud c="c3" /><Birds /></div>
      {children}
      <div className="kites">{kites.slice(0, 5).map((k, i) => <Kite key={k.id} tone={k.tone} i={i} />)}</div>
      <svg className="city" viewBox="0 0 1600 340" preserveAspectRatio="xMidYMax slice">
        <g className="hills"><path className="h1" d="M0 340V206Q120 130 260 184T520 150T800 172T1080 138T1360 180T1600 142V340Z" /><path className="h2" d="M0 340V262Q180 196 360 240T760 226T1180 232T1600 206V340Z" /></g>
        <g className="near"><Wing x={90} n={8} /><Wing x={1142} n={8} /><Palace /><rect className="ground" x="0" y="328" width="1600" height="12" /></g>
        <g className="front"><Bloom x={40} y={330} s={1.35} /><Bloom x={486} y={340} s={0.72} /><Bloom x={1124} y={340} s={0.76} /><Bloom x={1566} y={328} s={1.45} /></g>
      </svg>
      <Petals />
    </div>
  );
}

export const Flower = ({ className = "" }: { className?: string }) => <svg className={"flower " + className} viewBox="0 0 24 24" aria-hidden="true">{[0, 72, 144, 216, 288].map((a) => <ellipse key={a} cx="12" cy="6.4" rx="4" ry="5.4" transform={`rotate(${a} 12 12)`} />)}<circle cx="12" cy="12" r="2.6" /></svg>;
