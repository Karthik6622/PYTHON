"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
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

export default function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [sentTo, setSentTo] = useState("");
  const { register, handleSubmit, watch, formState: { errors } } = useForm<any>({ resolver: zodResolver(schemas[mode] as any) });
  const pw = watch("password") || "";
  const strength = passwordStrength(pw);
  const sb = supabase();

  async function onSubmit(v: any) {
    if (!sb) return;
    setBusy(true); setMsg(null);
    const origin = window.location.origin;
    try {
      if (mode === "login") {
        const { error } = await sb.auth.signInWithPassword({ email: v.email, password: v.password });
        if (error) throw error;
        router.push("/dashboard/");
      } else if (mode === "signup") {
        const { data, error } = await sb.auth.signUp({ email: v.email, password: v.password, options: { data: { name: v.name }, emailRedirectTo: `${origin}/login/` } });
        if (error) throw error;
        if (data.session) { router.push("/dashboard/"); return; } // email confirmation is switched off in Supabase
        if (data.user && data.user.identities && data.user.identities.length === 0) {
          setMsg({ ok: false, text: "This email is already registered. Log in instead, or use 'Forgot password'." });
        } else {
          setSentTo(v.email);
          setMsg({ ok: true, text: `We sent a verification link to ${v.email}. Open it, then log in. It can take a minute — check Spam/Promotions too.` });
        }
      } else {
        const { error } = await sb.auth.resetPasswordForEmail(v.email, { redirectTo: `${origin}/login/` });
        if (error) throw error;
        setMsg({ ok: true, text: "If that email exists, a reset link is on its way." });
      }
    } catch (e: any) {
      const raw = String(e?.message || "");
      const text = mode === "login"
        ? (/not confirmed/i.test(raw) ? "Please verify your email first — check your inbox (and Spam), or resend the link below." : "Invalid email or password.")
        : /rate limit|too many|over_email/i.test(raw) ? "Too many emails were requested. Please wait a few minutes and try again."
        : raw || "Something went wrong.";
      if (mode === "login" && /not confirmed/i.test(raw)) setSentTo(v.email);
      setMsg({ ok: false, text });
    } finally { setBusy(false); }
  }

  async function resend() {
    if (!sb || !sentTo) return;
    setBusy(true);
    const { error } = await sb.auth.resend({ type: "signup", email: sentTo, options: { emailRedirectTo: `${window.location.origin}/login/` } });
    setMsg(error ? { ok: false, text: /rate|too many/i.test(error.message) ? "Please wait a minute before asking for another email." : error.message } : { ok: true, text: "Verification email sent again." });
    setBusy(false);
  }

  async function google() {
    setMsg(null);
    const { error } = (await sb?.auth.signInWithOAuth({ provider: "google", options: { redirectTo: `${window.location.origin}/dashboard/` } })) || {};
    if (error) setMsg({ ok: false, text: error.message });
  }

  const title = { login: "Welcome back", signup: "Create your account", forgot: "Reset your password" }[mode];
  const err = (k: string) => errors[k] && <p className="mt-1 text-xs text-red-600">{String(errors[k]?.message)}</p>;

  return (
    <main className="grid min-h-screen place-items-center px-5">
      <Stage />
      <div className="glass w-full max-w-md p-7">
        <Link href="/" className="text-sm muted">← RK Resume <span className="grad font-bold">AI</span></Link>
        <h1 className="mt-3 text-2xl font-bold">{title}</h1>
        {!isConfigured && <p className="mt-3 rounded-lg bg-amber-500/10 p-3 text-sm text-amber-700">Authentication is not configured on this deployment yet. The owner needs to set the Supabase and API environment variables.</p>}
        <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4" noValidate>
          {mode === "signup" && <div><label className="text-sm">Full name</label><input className="input mt-1" autoComplete="name" {...register("name")} />{err("name")}</div>}
          <div><label className="text-sm">Email</label><input className="input mt-1" type="email" autoComplete="email" {...register("email")} />{err("email")}</div>
          {mode !== "forgot" && <div><label className="text-sm">Password</label><input className="input mt-1" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} {...register("password")} />{err("password")}
            {mode === "signup" && pw && <div className="mt-2"><div className="flex gap-1">{[0, 1, 2, 3].map((i) => <span key={i} className={cn("h-1.5 flex-1 rounded", i < strength.score ? "bg-[#00c48c]" : "bg-black/10")} />)}</div><p className="muted mt-1 text-xs">{strength.label}</p></div>}</div>}
          {mode === "signup" && <div><label className="text-sm">Confirm password</label><input className="input mt-1" type="password" autoComplete="new-password" {...register("confirm")} />{err("confirm")}</div>}
          {msg && <p role="status" className={cn("rounded-xl border p-3 text-sm", msg.ok ? "border-[#c6ff3d]/40 bg-[#c6ff3d]/10 text-[#c6ff3d]" : "border-[#ff8c8c]/40 bg-[#ff8c8c]/10 text-[#ff8c8c]")}>{msg.text}</p>}
          {sentTo && mode !== "forgot" && <button type="button" className="btn btn-ghost w-full" disabled={busy} onClick={resend}>Resend verification email</button>}
          <button className="btn btn-primary w-full" disabled={busy || !isConfigured}>{busy ? "Please wait…" : title}</button>
        </form>
        {mode !== "forgot" && <button className="btn btn-ghost mt-3 w-full" onClick={google} disabled={!isConfigured}>Continue with Google</button>}
        <p className="muted mt-5 text-sm">
          {mode === "login" && <>New here? <Link className="text-[#ff6b2c]" href="/signup/">Sign up</Link> · <Link className="text-[#ff6b2c]" href="/forgot-password/">Forgot password?</Link></>}
          {mode === "signup" && <>Already registered? <Link className="text-[#ff6b2c]" href="/login/">Log in</Link></>}
          {mode === "forgot" && <Link className="text-[#ff6b2c]" href="/login/">Back to login</Link>}
        </p>
      </div>
    </main>
  );
}
