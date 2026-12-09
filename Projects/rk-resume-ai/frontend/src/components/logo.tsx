import { useId } from "react";
import { cn } from "@/lib/utils";

/** ResumeNova AI mark: a resume page with a bright "nova" star, on a violet-to-cyan tile. The same drawing is used for the browser tab icon (public/favicon.svg). */
export function LogoMark({ size = 32, className }: { size?: number; className?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" className={cn("shrink-0", className)} aria-hidden="true">
      <defs>
        <linearGradient id={`bg${id}`} x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse"><stop stopColor="#8b5cf6" /><stop offset="0.55" stopColor="#4f7cff" /><stop offset="1" stopColor="#35e8ff" /></linearGradient>
        <linearGradient id={`ln${id}`} x1="9" y1="0" x2="21" y2="0" gradientUnits="userSpaceOnUse"><stop stopColor="#8b5cf6" /><stop offset="1" stopColor="#35e8ff" /></linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#bg${id})`} />
      <path d="M9.5 7h8.2l5.3 5.3V24a2 2 0 0 1-2 2H9.5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Z" fill="#fff" />
      <path d="M17.7 7v3.8a1.5 1.5 0 0 0 1.5 1.5H23" fill="#dbe4ff" />
      <rect x="10.3" y="15.2" width="9.6" height="1.7" rx=".85" fill={`url(#ln${id})`} />
      <rect x="10.3" y="18.6" width="7.4" height="1.7" rx=".85" fill={`url(#ln${id})`} opacity=".75" />
      <rect x="10.3" y="22" width="5.2" height="1.7" rx=".85" fill={`url(#ln${id})`} opacity=".5" />
      <path d="M24.2 2.6c.5 3.4 1.7 4.6 5.1 5.1-3.4.5-4.6 1.7-5.1 5.1-.5-3.4-1.7-4.6-5.1-5.1 3.4-.5 4.6-1.7 5.1-5.1Z" fill="#c6ff3d" stroke="#0b1022" strokeWidth="1.1" strokeLinejoin="round" />
    </svg>
  );
}

/** Mark plus the "ResumeNova AI" wordmark. */
export function Logo({ size = 32, className }: { size?: number; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5 font-extrabold tracking-tight", className)}>
      <LogoMark size={size} />
      <span className="leading-none">Resume<span className="neon">Nova</span> <span className="rounded-md border border-white/15 bg-white/5 px-1.5 py-0.5 align-middle text-[0.62em] font-bold tracking-wider text-white/80">AI</span></span>
    </span>
  );
}
