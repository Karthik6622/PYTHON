"use client";
import Link from "next/link";
import { Logo } from "./logo";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { CheckCircle2, Copy, Download, KeyRound } from "lucide-react";
import { ApiFailure, api } from "@/lib/api";
import { isSignedIn, setToken } from "@/lib/session";
import { cn, passwordStrength } from "@/lib/utils";
import { Stage } from "./fx";

type Mode = "login" | "signup" | "forgot";

const email = z.string().trim().email("Enter a valid email");
const password = z.string().min(8, "At least 8 characters").max(72, "At most 72 characters").regex(/[A-Za-z]/, "Add at least one letter").regex(/\d/, "Add at least one number");
const schemas = {
  login: z.object({ email, password: z.string().min(1, "Enter your password") }),
  forgot: z.object({ email, recovery_code: z.string().trim().min(8, "Enter the recovery code you saved"), password, confirm: z.string() })
    .refine((v) => v.password === v.confirm, { path: ["confirm"], message: "Passwords do not match" }),
  signup: z.object({ name: z.string().trim().min(2, "Enter your name"), email, password, confirm: z.string() })
    .refine((v) => v.password === v.confirm, { path: ["confirm"], message: "Passwords do not match" }),
};

/** Shown once after sign-up or a password reset: this code is how a forgotten password is recovered (there is no email step). */
function RecoveryCode({ code, onDone }: { code: string; onDone: () => void }) {
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const copy = async () => { try { await navigator.clipboard.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* the code is visible to copy by hand */ } };
  const download = () => {
    const url = URL.createObjectURL(new Blob([`ResumeNova AI recovery code\n\n${code}\n\nKeep this somewhere safe. If you forget your password, use "Forgot password" with this code to choose a new one.\n`], { type: "text/plain" }));
    const a = document.createElement("a"); a.href = url; a.download = "resumenova-recovery-code.txt"; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
  };
  return (
    <div className="mt-5" role="status">
      <div className="mx-auto grid h-16 w-16 place-items-center rounded-full bg-[#c6ff3d]/15"><KeyRound size={30} className="text-[#c6ff3d]" /></div>
      <h1 className="mt-4 text-center text-2xl font-bold">Save your recovery code</h1>
      <p className="muted mt-2 text-center text-sm">If you ever forget your password, this code lets you set a new one. It is shown only once, so keep it somewhere safe.</p>
      <p className="mt-4 select-all rounded-xl border border-[#c6ff3d]/40 bg-[#c6ff3d]/10 p-4 text-center font-mono text-xl font-bold tracking-wider text-[#c6ff3d]">{code}</p>
      <div className="mt-3 grid grid-cols-2 gap-2"><button className="btn" onClick={copy}><Copy size={14} />{copied ? "Copied" : "Copy"}</button><button className="btn" onClick={download}><Download size={14} />Download</button></div>
      <label className="mt-4 flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={saved} onChange={(e) => setSaved(e.target.checked)} />I have saved my recovery code</label>
      <button className="btn btn-primary mt-4 w-full" disabled={!saved} onClick={onDone}><CheckCircle2 size={16} />Continue to my workspace</button>
    </div>
  );
}

function GetRecoveryCode() {
  const [open, setOpen] = useState(false);
  const [em, setEm] = useState("");
  const [pw, setPw] = useState("");
  const [code, setCode] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  async function submit() {
    setErr(""); setBusy(true);
    try { const r = await api("/auth/get-recovery-code", { method: "POST", json: { email: em.trim(), password: pw } }); setCode(r.recovery_code); setPw(""); }
    catch (e) { setErr(e instanceof ApiFailure ? e.message : "Something went wrong. Please try again."); }
    finally { setBusy(false); }
  }
  const copy = async () => { try { await navigator.clipboard.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* the code is visible to copy by hand */ } };
  if (!open) return <p className="mt-3 text-sm"><button type="button" className="text-[#35e8ff]" onClick={() => setOpen(true)}>Get recovery code</button></p>;
  return (
    <div className="mt-4 space-y-3 rounded-xl border border-white/10 p-4">
      <h2 className="font-semibold">Get a recovery code</h2>
      {code ? (<>
        <p className="muted text-sm">Your new recovery code (any older code no longer works). Copy it, then use it above to set a new password.</p>
        <p className="select-all rounded-xl border border-[#c6ff3d]/40 bg-[#c6ff3d]/10 p-3 text-center font-mono text-lg font-bold tracking-wider text-[#c6ff3d]">{code}</p>
        <button type="button" className="btn w-full" onClick={copy}><Copy size={14} />{copied ? "Copied" : "Copy"}</button>
      </>) : (<>
        <p className="muted text-sm">Enter your registered email and your current password to confirm it is you.</p>
        <input className="input" type="email" autoComplete="email" placeholder="Email" value={em} onChange={(e) => setEm(e.target.value)} />
        <input className="input" type="password" autoComplete="current-password" placeholder="Current password" value={pw} onChange={(e) => setPw(e.target.value)} />
        {err && <p role="alert" className="text-sm text-red-400">{err}</p>}
        <button type="button" className="btn btn-primary w-full" disabled={busy || !em || !pw} onClick={submit}>{busy ? "Checking…" : "Get recovery code"}</button>
      </>)}
    </div>
  );
}

export default function AuthScreen({ mode }: { mode: Mode }) {
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [recovery, setRecovery] = useState("");
  const { register, handleSubmit, watch, formState: { errors } } = useForm<any>({ resolver: zodResolver(schemas[mode] as any) });
  const pw = watch("password") || "";
  const strength = passwordStrength(pw);

  const [providers, setProviders] = useState<{ google?: boolean; github?: boolean }>({});
  useEffect(() => {
    const hash = new URLSearchParams(window.location.hash.replace(/^#/, "")); // the server sends Google / GitHub sign-in results back in the page address
    const sso = hash.get("sso"), error = hash.get("error");
    if (sso) { setToken(sso); window.location.replace("/dashboard/"); return; }
    if (error) { setMsg({ ok: false, text: error }); history.replaceState(null, "", window.location.pathname); }
    if (isSignedIn()) { window.location.replace("/dashboard/"); return; } // the login is kept until you log out: go straight in
    if (mode !== "forgot") api("/auth/providers").then(setProviders).catch(() => {});
  }, [mode]);

  async function onSubmit(v: any) {
    setBusy(true); setMsg(null);
    try {
      if (mode === "login") {
        const r = await api("/auth/login", { method: "POST", json: { email: v.email, password: v.password } });
        setToken(r.token); window.location.replace("/dashboard/");
      } else if (mode === "signup") {
        const r = await api("/auth/signup", { method: "POST", json: { name: v.name, email: v.email, password: v.password } });
        setToken(r.token); setRecovery(r.recovery_code);
      } else {
        const r = await api("/auth/forgot", { method: "POST", json: { email: v.email, recovery_code: v.recovery_code, new_password: v.password } });
        setToken(r.token); setRecovery(r.recovery_code);
      }
    } catch (e) {
      setMsg({ ok: false, text: e instanceof ApiFailure ? e.message : "We couldn't complete that. Please try again." });
    } finally { setBusy(false); }
  }

  const title = { login: "Welcome back", signup: "Create your account", forgot: "Choose a new password" }[mode];
  const err = (k: string) => errors[k] && <p className="mt-1 text-xs text-[#ff8c8c]">{String(errors[k]?.message)}</p>;

  return (
    <main className="grid min-h-screen place-items-center px-5 py-10">
      <Stage />
      <div className="glass w-full max-w-md p-7">
        <Link href="/" className="inline-flex text-base" aria-label="ResumeNova AI home"><Logo size={28} /></Link>
        {recovery ? <RecoveryCode code={recovery} onDone={() => window.location.replace("/dashboard/")} /> : (<>
          <h1 className="mt-3 text-2xl font-bold">{title}</h1>
          {mode === "forgot" && <p className="muted mt-2 text-sm">Enter your email, the recovery code you saved when you signed up, and a new password. Lost the code too? Ask the site owner to reset your password.</p>}
          <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4" noValidate>
            {mode === "signup" && <div><label className="text-sm">Full name</label><input className="input mt-1" autoComplete="name" {...register("name")} />{err("name")}</div>}
            <div><label className="text-sm">Email</label><input className="input mt-1" type="email" autoComplete="email" {...register("email")} />{err("email")}</div>
            {mode === "forgot" && <div><label className="text-sm">Recovery code</label><input className="input mt-1 font-mono uppercase" autoComplete="off" placeholder="XXXX-XXXX-XXXX-XXXX" {...register("recovery_code")} />{err("recovery_code")}</div>}
            <div><label className="text-sm">{mode === "forgot" ? "New password" : "Password"}</label><input className="input mt-1" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} {...register("password")} />{err("password")}
              {mode !== "login" && pw && <div className="mt-2"><div className="flex gap-1">{[0, 1, 2, 3].map((i) => <span key={i} className={cn("h-1.5 flex-1 rounded", i < strength.score ? "bg-[#c6ff3d]" : "bg-white/10")} />)}</div><p className="muted mt-1 text-xs">{strength.label}</p></div>}</div>
            {mode !== "login" && <div><label className="text-sm">Confirm password</label><input className="input mt-1" type="password" autoComplete="new-password" {...register("confirm")} />{err("confirm")}</div>}
            {msg && <p role="status" className={cn("rounded-xl border p-3 text-sm", msg.ok ? "border-[#c6ff3d]/40 bg-[#c6ff3d]/10 text-[#c6ff3d]" : "border-[#ff8c8c]/40 bg-[#ff8c8c]/10 text-[#ff8c8c]")}>{msg.text}</p>}
            <button className="btn btn-primary w-full" disabled={busy}>{busy ? "Please wait…" : title}</button>
          </form>
          {mode !== "forgot" && (providers.google || providers.github) && <div className="mt-4 space-y-2"><p className="muted text-center text-xs">or</p>
            {providers.google && <a className="btn w-full" href="/api/auth/oauth/google/start">Continue with Google</a>}
            {providers.github && <a className="btn w-full" href="/api/auth/oauth/github/start">Continue with GitHub</a>}</div>}
          <p className="muted mt-5 text-sm">
            {mode === "login" && <>New here? <Link className="text-[#35e8ff]" href="/signup/">Sign up</Link> · <Link className="text-[#35e8ff]" href="/forgot-password/">Forgot password?</Link></>}
            {mode === "signup" && <>Already registered? <Link className="text-[#35e8ff]" href="/login/">Log in</Link></>}
            {mode === "forgot" && <Link className="text-[#35e8ff]" href="/login/">Back to login</Link>}
          </p>
          {mode === "forgot" && <GetRecoveryCode />}
        </>)}
      </div>
    </main>
  );
}
