"use client";
import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, Globe2 } from "lucide-react";
import { COUNTRIES, currencyOf, flag } from "@/lib/geo";

/** Top-right country switcher. Changing it changes the currency prices are shown and charged in. */
export function CountryPicker({ value, onChange }: { value: string; onChange: (cc: string) => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", h); document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); document.removeEventListener("keydown", k); };
  }, []);
  const cur = COUNTRIES.find((c) => c[0] === value) || COUNTRIES[0];
  return (
    <div ref={ref} className="relative">
      <button className="btn !px-3 !py-2" aria-haspopup="listbox" aria-expanded={open} aria-label="Choose country and currency" onClick={() => setOpen(!open)}>
        <span className="text-base leading-none">{flag(cur[0])}</span><span className="hidden font-mono text-xs sm:inline">{cur[2]}</span><ChevronDown size={14} className={open ? "rotate-180 transition" : "transition"} />
      </button>
      {open && (
        <div className="glass absolute right-0 z-50 mt-2 max-h-80 w-64 overflow-auto p-1.5" role="listbox">
          <div className="muted flex items-center gap-2 px-2 py-1.5 text-xs"><Globe2 size={13} />Country · currency for pricing</div>
          {COUNTRIES.map(([cc, name, cur2]) => (
            <button key={cc} role="option" aria-selected={cc === value} className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left text-sm hover:bg-white/10" onClick={() => { onChange(cc); setOpen(false); }}>
              <span>{flag(cc)}</span><span className="flex-1 truncate">{name}</span><span className="muted font-mono text-xs">{cur2}</span>{cc === value && <Check size={14} className="text-[#c6ff3d]" />}
            </button>))}
        </div>)}
    </div>
  );
}
export { currencyOf };
