import { RefObject, useEffect, useRef } from "react";
import { useCalm } from "./ui";

/** File thread from the open question or fact to its exact place in the draft. It follows both as they scroll. */
export function Thread({ from, to, pane, k }: { from: string; to: RefObject<HTMLElement | null>; pane: RefObject<HTMLElement | null>; k: string }) {
  const svg = useRef<SVGSVGElement>(null);
  const calm = useCalm();
  useEffect(() => {
    let frame = 0, born = performance.now(), sway = 0, lastY = 0, moved = born;
    const top = svg.current!; // kept, because the page can close between two frames
    const [line, shade, a, b] = [...top.children] as SVGElement[];
    const step = (ms: number) => {
      frame = requestAnimationFrame(step);
      const s = document.querySelector(from)?.getBoundingClientRect(), e = to.current?.isConnected ? to.current.getClientRects()[0] : null, p = pane.current?.getBoundingClientRect();
      const show = s && e && p && p.width > 0 && innerWidth >= 1080 && e.bottom > p.top + 50 && e.top < p.bottom && s.bottom > 0 && s.top < innerHeight - 80;
      if (!show) { top.style.opacity = "0"; return; }
      const grow = calm ? 1 : Math.min(1, (ms - born) / 520), ease = 1 - (1 - grow) ** 3;
      const x1 = s.right - 14, y1 = s.top + 28, x2 = x1 + (e.left - 3 - x1) * ease, y2 = y1 + (e.top + e.height / 2 - y1) * ease;
      if (!calm) { sway += (y2 - lastY) * 0.25; sway *= 0.86; }
      if (Math.abs(y2 - lastY) > 0.5) moved = ms;
      lastY = y2;
      top.style.opacity = ms - moved > 1600 ? "0.3" : "1"; // once you have seen the place, it steps back so you can read
      const sag = Math.min(90, 26 + Math.abs(x2 - x1) * 0.12) + Math.max(-60, Math.min(60, sway));
      const d = `M${x1} ${y1}C${x1 + (x2 - x1) * 0.4} ${y1 + sag} ${x1 + (x2 - x1) * 0.62} ${y2 + sag} ${x2} ${y2}`;
      line.setAttribute("d", d); shade.setAttribute("d", d);
      a.setAttribute("cx", `${x1}`); a.setAttribute("cy", `${y1}`); b.setAttribute("cx", `${x2}`); b.setAttribute("cy", `${y2}`);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [from, to, pane, k, calm]);
  return <svg ref={svg} className="thread" aria-hidden="true"><path className="t1" /><path className="t2" /><circle r="5" /><circle r="4" /></svg>;
}
