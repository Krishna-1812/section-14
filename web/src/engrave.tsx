import { RefObject, useEffect, useRef } from "react";
import { useCalm } from "./ui";

/** Banknote engraving, drawn from a seed. The same loan ID always gives the same pattern, and no two look alike. */
type Ring = { r: number; amp: number; n: number; m: number; lines: number; dir: number };
function recipe(seed: string, whole: boolean): Ring[] {
  let h = 2166136261;
  for (const c of seed) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  const rnd = () => { h = (h + 0x6d2b79f5) | 0; let t = Math.imul(h ^ (h >>> 15), 1 | h); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const int = (a: number, b: number) => a + Math.floor(rnd() * (b - a + 1));
  // four families that look clearly different: petals, a star, fine lace, a loose weave
  const [n, amp, n2, amp2] = [[int(5, 8), 0.15, int(9, 13), 0.08], [int(14, 19), 0.11, int(4, 6), 0.1], [int(26, 36), 0.075, int(16, 22), 0.06], [int(9, 12), 0.19, int(28, 36), 0.04]][int(0, 3)];
  // on a client's paper there is no number in the middle, so the pattern runs to the centre
  if (whole) return [
    { r: 0.97 - amp * 1.25, amp: amp * 1.25, n, m: int(2, 5), lines: int(13, 18), dir: 1 },
    { r: 0.5, amp: 0.1 + rnd() * 0.13, n: int(3, 14), m: int(2, 5), lines: int(9, 14), dir: -1.4 },
    { r: 0.23, amp: 0.08 + rnd() * 0.12, n: int(3, 9), m: 2, lines: int(7, 11), dir: 2 },
  ];
  return [
    { r: 0.96 - amp, amp, n, m: int(2, 6), lines: int(14, 20), dir: 1 },
    { r: 0.63, amp: amp2, n: n2, m: int(2, 5), lines: 12, dir: -1.4 },
    { r: 0.48, amp: 0.02 + rnd() * 0.02, n: int(12, 30), m: 3, lines: 7, dir: 2 },
  ];
}

type Look = { t: number; part?: number; busy?: boolean; ribbon?: boolean; at: [number, number, number]; hand?: [number, number] | null; inks: string[]; weight: number };
function draw(x: CanvasRenderingContext2D, w: number, h: number, rings: Ring[], o: Look) {
  const [cx, cy, R] = o.at;
  x.clearRect(0, 0, w, h);
  const ink = x.createLinearGradient(cx - R, cy - R, cx + R, cy + R);
  o.inks.forEach((c, i) => ink.addColorStop(i / Math.max(1, o.inks.length - 1), c));
  x.strokeStyle = ink;
  x.lineWidth = o.weight;
  const point = (px: number, py: number, first: boolean) => {
    if (o.hand) { // the pattern swells under the pointer, like a lens on the paper
      const dx = px - o.hand[0], dy = py - o.hand[1], d2 = dx * dx + dy * dy, s = R * 0.3;
      if (d2 < s * s * 6) { const f = 0.34 * Math.exp(-d2 / (s * s)); px += dx * f; py += dy * f; }
    }
    first ? x.moveTo(px, py) : x.lineTo(px, py);
  };
  if (o.ribbon) {
    x.globalAlpha = 0.28;
    for (let i = 0; i < 22; i++) {
      x.beginPath();
      const p = (i / 22) * Math.PI * 2;
      for (let a = -10; a <= w + 10; a += 7) {
        const u = a / w;
        point(a, cy + R * 0.12 + Math.sin(u * 5.2 + o.t * 0.5) * R * 0.16 + Math.sin(u * 17 + p + o.t) * R * (0.16 + 0.13 * Math.sin(u * 7 + p * 2 - o.t * 0.4)), a === -10);
      }
      x.stroke();
    }
    // clear the paper under the seal so the two patterns don't fight
    x.save(); x.globalAlpha = 1; x.globalCompositeOperation = "destination-out"; x.beginPath(); x.arc(cx, cy, R * 1.02, 0, 7); x.fill(); x.restore();
  }
  for (const g of rings) {
    x.globalAlpha = 0.72;
    const steps = Math.min(720, Math.max(160, Math.round(R * 2.2))), edge = new Float32Array(steps + 1);
    for (let i = 0; i < g.lines; i++) {
      const p = (i / g.lines) * Math.PI * 2 + o.t * g.dir;
      x.beginPath();
      for (let s = 0; s <= steps; s++) {
        const a = (s / steps) * Math.PI * 2;
        const q = R * (g.r + g.amp * Math.cos(g.n * a + p) * (0.72 + 0.28 * Math.cos(g.m * a - p)));
        if (q > edge[s]) edge[s] = q;
        point(cx + q * Math.cos(a), cy + q * Math.sin(a), !s);
      }
      x.stroke();
    }
    // a wash of watercolour under the lines, out to their exact edge, so each ring reads as petals
    x.save(); x.globalCompositeOperation = "destination-over"; x.globalAlpha = 0.2; x.fillStyle = o.inks[rings.indexOf(g) % o.inks.length]; x.beginPath();
    edge.forEach((q, s) => { const a = (s / steps) * Math.PI * 2; point(cx + q * Math.cos(a), cy + q * Math.sin(a), !s); });
    x.fill(); x.restore();
  }
  if (o.part !== undefined) {
    x.lineCap = "round";
    for (let i = 0; i < 60; i++) {
      const a = (i / 60) * Math.PI * 2 - Math.PI / 2;
      const chase = o.busy ? Math.max(0, 1 - ((((o.t * 9 - i) % 60) + 60) % 60) / 26) : i < o.part * 60 ? 1 : 0;
      x.globalAlpha = 0.28 + 0.72 * chase;
      x.lineWidth = i % 5 ? 2 : 4;
      x.beginPath();
      x.moveTo(cx + R * 1.0 * Math.cos(a), cy + R * 1.0 * Math.sin(a));
      x.lineTo(cx + R * (1.05 + 0.03 * chase) * Math.cos(a), cy + R * (1.05 + 0.03 * chase) * Math.sin(a));
      x.stroke();
    }
  }
  x.globalAlpha = 1;
}

/**
 * Fills its parent. `dial` is the element the seal is centred on; without it, the seal sits at the right edge.
 * live: always moving. Otherwise it moves only while the pointer is over the parent.
 */
export function Engraving({ seed, live = false, busy = false, part, ribbon = false, dial, weight = 0.8 }: { seed: string; live?: boolean; busy?: boolean; part?: number; ribbon?: boolean; dial?: RefObject<HTMLElement | null>; weight?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const calm = useCalm();
  const now = useRef({ busy, part });
  now.current = { busy, part };
  const paint = useRef(() => {});
  useEffect(() => { paint.current(); }, [busy, part]);
  useEffect(() => {
    const c = ref.current!, box = c.parentElement!, x = c.getContext("2d")!;
    const rings = recipe(seed, !dial);
    let w = 0, h = 0, at: [number, number, number] = [0, 0, 1], inks: string[] = [], hand: [number, number] | null = null;
    let t = 2, speed = 0, born = performance.now(), open = calm ? 1 : 0, frame = 0, last = 0, seen = true, over = false;
    const once = () => draw(x, w, h, rings, { t, ...now.current, ribbon, at: [at[0], at[1], at[2] * (0.55 + 0.45 * open)], hand, inks, weight });
    paint.current = once;
    const size = () => {
      const b = c.getBoundingClientRect(), s = Math.min(live ? 1.5 : 2, devicePixelRatio || 1);
      w = c.offsetWidth; h = c.offsetHeight;
      c.width = Math.round(w * s); c.height = Math.round(h * s);
      x.setTransform(s, 0, 0, s, 0, 0);
      const d = dial?.current?.getBoundingClientRect();
      at = d ? [d.left - b.left + d.width / 2, d.top - b.top + d.height / 2, d.width / 2.2] : [w - h * 0.6, h * 0.5, h * 0.7];
      colours();
    };
    const colours = () => { const g = getComputedStyle(c); inks = ["--l1", "--l2", "--l3"].map((k) => g.getPropertyValue(k).trim() || "#9b86d8"); once(); };
    const moving = () => seen && !document.hidden && !calm && (live || over || open < 1);
    const step = (ms: number) => {
      frame = 0;
      if (!moving()) return;
      if (ms - last > 30) { // about 30 pictures a second is plenty
        const dt = Math.min(0.1, (ms - last) / 1000); last = ms;
        speed += ((now.current.busy ? 1.5 : live ? 0.13 : 0.7) - speed) * 0.06;
        open = Math.min(1, 1 - (1 - Math.min(1, (ms - born) / 1300)) ** 4); // it blooms once, when it first appears
        t += dt * speed + (1 - open) * 0.05;
        once();
      }
      frame = requestAnimationFrame(step);
    };
    const wake = () => { if (!frame && moving()) { last = performance.now(); frame = requestAnimationFrame(step); } };
    const move = (e: PointerEvent) => { const b = c.getBoundingClientRect(); hand = e.pointerType === "mouse" ? [e.clientX - b.left, e.clientY - b.top] : null; };
    const enter = () => { over = true; wake(); };
    const leave = () => { over = false; hand = null; if (!live) once(); };
    const ro = new ResizeObserver(size); ro.observe(box); if (dial?.current) ro.observe(dial.current);
    const io = new IntersectionObserver(([e]) => { seen = e.isIntersecting; wake(); }); io.observe(c);
    const host = live ? box : (box.closest("a") ?? box);
    if (!calm) { host.addEventListener("pointermove", move as EventListener); host.addEventListener("pointerenter", enter); host.addEventListener("pointerleave", leave); }
    addEventListener("lamp", colours); document.addEventListener("visibilitychange", wake);
    size(); wake();
    return () => { cancelAnimationFrame(frame); ro.disconnect(); io.disconnect(); host.removeEventListener("pointermove", move as EventListener); host.removeEventListener("pointerenter", enter); host.removeEventListener("pointerleave", leave); removeEventListener("lamp", colours); document.removeEventListener("visibilitychange", wake); };
  }, [seed, live, ribbon, calm, weight, dial]);
  return <canvas ref={ref} className="engraving" aria-hidden="true" />;
}
