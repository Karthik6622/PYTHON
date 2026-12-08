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
        const { error } = await sb.auth.signUp({ email: v.email, password: v.password, options: { data: { name: v.name }, emailRedirectTo: `${origin}/login/` } });
        if (error) throw error;
        setMsg({ ok: true, text: "Check your inbox to verify your email, then log in." });
      } else {
        const { error } = await sb.auth.resetPasswordForEmail(v.email, { redirectTo: `${origin}/login/` });
        if (error) throw error;
        setMsg({ ok: true, text: "If that email exists, a reset link is on its way." });
      }
    } catch (e: any) {
      setMsg({ ok: false, text: mode === "login" ? "Invalid email or password." : e?.message || "Something went wrong." });
    } finally { setBusy(false); }
  }

  async function google() {
    await sb?.auth.signInWithOAuth({ provider: "google", options: { redirectTo: `${window.location.origin}/dashboard/` } });
  }

  const title = { login: "Welcome back", signup: "Create your account", forgot: "Reset your password" }[mode];
  const err = (k: string) => errors[k] && <p className="mt-1 text-xs text-red-400">{String(errors[k]?.message)}</p>;

  return (
    <main className="grid min-h-screen place-items-center px-5">
      <Stage />
      <div className="glass w-full max-w-md p-7">
        <Link href="/" className="text-sm muted">← RK Resume <span className="grad font-bold">AI</span></Link>
        <h1 className="mt-3 text-2xl font-bold">{title}</h1>
        {!isConfigured && <p className="mt-3 rounded-lg bg-amber-500/10 p-3 text-sm text-amber-300">Authentication is not configured on this deployment yet. The owner needs to set the Supabase and API environment variables.</p>}
        <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4" noValidate>
          {mode === "signup" && <div><label className="text-sm">Full name</label><input className="input mt-1" autoComplete="name" {...register("name")} />{err("name")}</div>}
          <div><label className="text-sm">Email</label><input className="input mt-1" type="email" autoComplete="email" {...register("email")} />{err("email")}</div>
          {mode !== "forgot" && <div><label className="text-sm">Password</label><input className="input mt-1" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} {...register("password")} />{err("password")}
            {mode === "signup" && pw && <div className="mt-2"><div className="flex gap-1">{[0, 1, 2, 3].map((i) => <span key={i} className={cn("h-1.5 flex-1 rounded", i < strength.score ? "bg-[#b6ff3b]" : "bg-white/10")} />)}</div><p className="muted mt-1 text-xs">{strength.label}</p></div>}</div>}
          {mode === "signup" && <div><label className="text-sm">Confirm password</label><input className="input mt-1" type="password" autoComplete="new-password" {...register("confirm")} />{err("confirm")}</div>}
          {msg && <p role="status" className={cn("rounded-lg p-3 text-sm", msg.ok ? "bg-emerald-500/10 text-emerald-300" : "bg-red-500/10 text-red-300")}>{msg.text}</p>}
          <button className="btn btn-primary w-full" disabled={busy || !isConfigured}>{busy ? "Please wait…" : title}</button>
        </form>
        {mode !== "forgot" && <button className="btn btn-ghost mt-3 w-full" onClick={google} disabled={!isConfigured}>Continue with Google</button>}
        <p className="muted mt-5 text-sm">
          {mode === "login" && <>New here? <Link className="text-[#ff9a1f]" href="/signup/">Sign up</Link> · <Link className="text-[#ff9a1f]" href="/forgot-password/">Forgot password?</Link></>}
          {mode === "signup" && <>Already registered? <Link className="text-[#ff9a1f]" href="/login/">Log in</Link></>}
          {mode === "forgot" && <Link className="text-[#ff9a1f]" href="/login/">Back to login</Link>}
        </p>
      </div>
    </main>
  );
}
