"use client";
import { useEffect, useRef, useState } from "react";

/** Paper backdrop: dot grid, grain and a few drifting sticker shapes. */
export function Stage() {
  return (
    <div className="stage" aria-hidden="true">
      <div className="shape s1" /><div className="shape s2" /><div className="shape s3" /><div className="shape s4" />
      <div className="noise" />
    </div>
  );
}

/** Fades and slides children in when they scroll into view. */
export function Reveal({ children, delay = 0, className = "" }: { children: React.ReactNode; delay?: number; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { el.classList.add("in"); io.disconnect(); } }, { threshold: 0.12 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return <div ref={ref} className={`reveal ${className}`} style={{ transitionDelay: `${delay}ms` }}>{children}</div>;
}

/** Card that lifts on hover (hard-shadow style). Colour is passed as a Tailwind background class. */
export function Tilt({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`glass glow-card ${className}`}>{children}</div>;
}

/** Counts up to a number when visible. */
export function CountUp({ to, ms = 1400, suffix = "" }: { to: number; ms?: number; suffix?: string }) {
  const [n, setN] = useState(0);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      if (reduce) return setN(to);
      const t0 = performance.now();
      const tick = (t: number) => { const p = Math.min(1, (t - t0) / ms); setN(Math.round(to * (1 - Math.pow(1 - p, 3)))); if (p < 1) requestAnimationFrame(tick); };
      requestAnimationFrame(tick);
    });
    io.observe(el);
    return () => io.disconnect();
  }, [to, ms]);
  return <span ref={ref}>{n}{suffix}</span>;
}

/** Types the given phrases one after another. */
export function Typer({ words }: { words: string[] }) {
  const [i, setI] = useState(0), [txt, setTxt] = useState(""), [del, setDel] = useState(false);
  useEffect(() => {
    if (typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setTxt(words[0]); return; }
    const w = words[i % words.length];
    const t = setTimeout(() => {
      if (!del) { setTxt(w.slice(0, txt.length + 1)); if (txt.length + 1 === w.length) setTimeout(() => setDel(true), 1400); }
      else { setTxt(w.slice(0, txt.length - 1)); if (txt.length - 1 === 0) { setDel(false); setI(i + 1); } }
    }, del ? 35 : 70);
    return () => clearTimeout(t);
  }, [txt, del, i, words]);
  return <span className="mark cursor">{txt || "\u00a0"}</span>;
}
