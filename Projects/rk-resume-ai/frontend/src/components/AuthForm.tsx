"use client";
import Link from "next/link";
import { Logo } from "./logo";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { CheckCircle2, Loader2, Mail } from "lucide-react";
import { isConfigured, supabase } from "@/lib/api";
import { cn, passwordStrength } from "@/lib/utils";
import { Stage } from "./fx";

type Mode = "login" | "signup" | "forgot";

const email = z.string().email("Enter a valid email");
const schemas = {
  login: z.object({ email, password: z.string().min(1, "Enter your password") }),
  forgot: z.object({ email }),
  signup: z.object({ name: z.string().min(2, "Enter your name"), email, password: z.string().min(8, "At least 8 characters"), confirm: z.string() })
    .refine((v) => v.password === v.confirm, { path: ["confirm"], message: "Passwords do not match" }),
};

const POLL_MS = 12_000;      // stays well inside the sign-in rate limit
const GIVE_UP_MS = 30 * 60_000;

/** Full-screen success notice that closes itself after a few seconds. */
export function VerifiedPopup({ name, onDone, seconds = 4 }: { name?: string; onDone: () => void; seconds?: number }) {
  const [left, setLeft] = useState(seconds);
  useEffect(() => {
    const t = setInterval(() => setLeft((s) => s - 1), 1000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => { if (left <= 0) onDone(); }, [left, onDone]);
  return (
    <div className="fixed inset-0 z-[70] grid place-items-center bg-black/70 p-5 backdrop-blur-sm" role="dialog" aria-modal="true" aria-label="Email verified">
      <div className="glass hud w-full max-w-sm p-8 text-center">
        <div className="mx-auto grid h-20 w-20 place-items-center rounded-full bg-[#c6ff3d]/15 shadow-[0_0_60px_-8px_rgba(198,255,61,.8)]"><CheckCircle2 size={44} className="text-[#c6ff3d]" /></div>
        <h2 className="mt-5 text-2xl font-extrabold">Email verified</h2>
        <p className="muted mt-2 text-sm">{name ? `Welcome, ${name}. ` : ""}Your account is active. Taking you to your workspace…</p>
        <div className="bar mt-5 !h-1.5"><i style={{ width: `${Math.min(100, ((seconds - left) / seconds) * 100)}%`, transition: "width 1s linear" }} /></div>
        <button className="btn btn-primary mt-5 w-full" onClick={onDone}>Continue now</button>
      </div>
    </div>
  );
}

export default function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [awaiting, setAwaiting] = useState<string>("");          // email we are waiting to be verified
  const [verified, setVerified] = useState<string | null>(null); // display name once verified
  const [cooldown, setCooldown] = useState(0);
  const creds = useRef<{ email: string; password: string } | null>(null); // kept in memory only, never stored
  const lastCheck = useRef(0);
  const { register, handleSubmit, watch, formState: { errors } } = useForm<any>({ resolver: zodResolver(schemas[mode] as any) });
  const pw = watch("password") || "";
  const strength = passwordStrength(pw);
  const sb = supabase();

  /** Tries to sign in with the credentials just entered. It only succeeds once the email link has been opened — on ANY device. */
  const check = useCallback(async (): Promise<boolean> => {
    if (!sb || !creds.current || Date.now() - lastCheck.current < 4000) return false;
    lastCheck.current = Date.now();
    const { data, error } = await sb.auth.signInWithPassword(creds.current);
    if (!error && data.session) {
      creds.current = null;
      setVerified(String(data.user?.user_metadata?.name || "").split(" ")[0]);
      return true;
    }
    if (error && !/not confirmed/i.test(error.message)) { // a different problem (wrong password, rate limit…): stop waiting and say so
      if (/rate|too many/i.test(error.message)) return false;
      creds.current = null; setAwaiting("");
      setMsg({ ok: false, text: "We couldn't sign you in. Please log in with your email and password." });
    }
    return false;
  }, [sb]);

  useEffect(() => {
    if (!awaiting) return;
    const start = Date.now();
    const timer = setInterval(() => { if (Date.now() - start > GIVE_UP_MS) { clearInterval(timer); creds.current = null; setAwaiting(""); setMsg({ ok: false, text: "The verification link expired. Please sign up again or log in to get a new one." }); } else check(); }, POLL_MS);
    const wake = () => { if (document.visibilityState === "visible") check(); };
    document.addEventListener("visibilitychange", wake); window.addEventListener("focus", wake);
    check();
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", wake); window.removeEventListener("focus", wake); };
  }, [awaiting, check]);

  useEffect(() => { // already signed in (the session is kept until you log out): go straight to the dashboard
    if (mode === "forgot" || !sb) return;
    sb.auth.getSession().then(({ data }) => { if (data.session && data.session.user?.email_confirmed_at) window.location.replace("/dashboard/"); }).catch(() => {});
  }, [mode, sb]);

  useEffect(() => { if (cooldown <= 0) return; const t = setTimeout(() => setCooldown(cooldown - 1), 1000); return () => clearTimeout(t); }, [cooldown]);

  async function onSubmit(v: any) {
    if (!sb) return;
    setBusy(true); setMsg(null);
    const origin = window.location.origin;
    try {
      if (mode === "login") {
        const { error } = await sb.auth.signInWithPassword({ email: v.email, password: v.password });
        if (error) {
          if (/not confirmed/i.test(error.message)) { creds.current = { email: v.email, password: v.password }; setAwaiting(v.email); setCooldown(30); return; }
          throw error;
        }
        router.push("/dashboard/");
      } else if (mode === "signup") {
        const { data, error } = await sb.auth.signUp({ email: v.email, password: v.password, options: { data: { name: v.name }, emailRedirectTo: `${origin}/verified/` } });
        if (error) throw error;
        if (data.session) { router.push("/dashboard/"); return; }
        if (data.user && data.user.identities && data.user.identities.length === 0) {
          setMsg({ ok: false, text: "This email is already registered. Log in instead, or use \"Forgot password\"." });
        } else { creds.current = { email: v.email, password: v.password }; setAwaiting(v.email); setCooldown(30); }
      } else {
        const { error } = await sb.auth.resetPasswordForEmail(v.email, { redirectTo: `${origin}/login/` });
        if (error) throw error;
        setMsg({ ok: true, text: "If that email exists, a reset link is on its way." });
      }
    } catch (e: any) {
      const raw = String(e?.message || "");
      setMsg({ ok: false, text: mode === "login" ? "Invalid email or password." : /rate limit|too many|over_email/i.test(raw) ? "Too many emails were requested. Please wait a few minutes and try again." : "We couldn't complete that. Please check your details and try again." });
    } finally { setBusy(false); }
  }

  async function resend() {
    if (!sb || !awaiting || cooldown > 0) return;
    const { error } = await sb.auth.resend({ type: "signup", email: awaiting, options: { emailRedirectTo: `${window.location.origin}/verified/` } });
    setMsg(error ? { ok: false, text: /rate|too many/i.test(error.message) ? "Please wait a minute before asking for another email." : "We couldn't resend the email. Please try again shortly." } : { ok: true, text: "A new verification email is on its way." });
    setCooldown(45);
  }

  async function google() {
    setMsg(null);
    const { error } = (await sb?.auth.signInWithOAuth({ provider: "google", options: { redirectTo: `${window.location.origin}/dashboard/` } })) || {};
    if (error) setMsg({ ok: false, text: "Google sign-in is unavailable right now. Please use email instead." });
  }

  const title = { login: "Welcome back", signup: "Create your account", forgot: "Reset your password" }[mode];
  const err = (k: string) => errors[k] && <p className="mt-1 text-xs text-[#ff8c8c]">{String(errors[k]?.message)}</p>;

  return (
    <main className="grid min-h-screen place-items-center px-5 py-10">
      <Stage />
      {verified !== null && <VerifiedPopup name={verified} onDone={() => router.push("/dashboard/")} />}
      <div className="glass w-full max-w-md p-7">
        <Link href="/" className="inline-flex text-base" aria-label="ResumeNova AI home"><Logo size={28} /></Link>

        {awaiting ? (
          <div className="mt-6 text-center" role="status" aria-live="polite">
            <div className="relative mx-auto grid h-20 w-20 place-items-center rounded-full bg-[#35e8ff]/10"><span className="absolute inset-0 animate-ping rounded-full bg-[#35e8ff]/10" /><Mail size={34} className="relative text-[#35e8ff]" /></div>
            <h1 className="mt-5 text-2xl font-bold">Verify your email</h1>
            <p className="muted mt-2 text-sm">We sent a secure link to <b className="text-white">{awaiting}</b>. Open it on any device — this page signs you in automatically the moment it is verified.</p>
            <div className="mt-5 flex items-center justify-center gap-2 text-xs text-[#35e8ff]"><Loader2 size={14} className="animate-spin" />Waiting for verification…</div>
            {msg && <p className={cn("mt-4 rounded-xl border p-3 text-sm", msg.ok ? "border-[#c6ff3d]/40 bg-[#c6ff3d]/10 text-[#c6ff3d]" : "border-[#ff8c8c]/40 bg-[#ff8c8c]/10 text-[#ff8c8c]")}>{msg.text}</p>}
            <p className="muted mt-4 text-xs">Can&apos;t find it? Check Spam or Promotions.</p>
            <button className="btn mt-4 w-full" disabled={cooldown > 0} onClick={resend}>{cooldown > 0 ? `Resend email in ${cooldown}s` : "Resend verification email"}</button>
            <button className="muted mt-3 text-xs underline" onClick={() => { creds.current = null; setAwaiting(""); setMsg(null); }}>Use a different email</button>
          </div>
        ) : (<>
          <h1 className="mt-3 text-2xl font-bold">{title}</h1>
          {!isConfigured && <p className="mt-3 rounded-xl border border-[#ffb84d]/40 bg-[#ffb84d]/10 p-3 text-sm text-[#ffd37d]">Sign-in is temporarily unavailable. Please try again in a few minutes.</p>}
          <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4" noValidate>
            {mode === "signup" && <div><label className="text-sm">Full name</label><input className="input mt-1" autoComplete="name" {...register("name")} />{err("name")}</div>}
            <div><label className="text-sm">Email</label><input className="input mt-1" type="email" autoComplete="email" {...register("email")} />{err("email")}</div>
            {mode !== "forgot" && <div><label className="text-sm">Password</label><input className="input mt-1" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} {...register("password")} />{err("password")}
              {mode === "signup" && pw && <div className="mt-2"><div className="flex gap-1">{[0, 1, 2, 3].map((i) => <span key={i} className={cn("h-1.5 flex-1 rounded", i < strength.score ? "bg-[#c6ff3d]" : "bg-white/10")} />)}</div><p className="muted mt-1 text-xs">{strength.label}</p></div>}</div>}
            {mode === "signup" && <div><label className="text-sm">Confirm password</label><input className="input mt-1" type="password" autoComplete="new-password" {...register("confirm")} />{err("confirm")}</div>}
            {msg && <p role="status" className={cn("rounded-xl border p-3 text-sm", msg.ok ? "border-[#c6ff3d]/40 bg-[#c6ff3d]/10 text-[#c6ff3d]" : "border-[#ff8c8c]/40 bg-[#ff8c8c]/10 text-[#ff8c8c]")}>{msg.text}</p>}
            <button className="btn btn-primary w-full" disabled={busy || !isConfigured}>{busy ? "Please wait…" : title}</button>
          </form>
          {mode !== "forgot" && <button className="btn mt-3 w-full" onClick={google} disabled={!isConfigured}>Continue with Google</button>}
          <p className="muted mt-5 text-sm">
            {mode === "login" && <>New here? <Link className="text-[#35e8ff]" href="/signup/">Sign up</Link> · <Link className="text-[#35e8ff]" href="/forgot-password/">Forgot password?</Link></>}
            {mode === "signup" && <>Already registered? <Link className="text-[#35e8ff]" href="/login/">Log in</Link></>}
            {mode === "forgot" && <Link className="text-[#35e8ff]" href="/login/">Back to login</Link>}
          </p>
        </>)}
      </div>
    </main>
  );
}
