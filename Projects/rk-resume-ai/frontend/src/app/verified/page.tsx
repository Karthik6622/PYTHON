"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { supabase } from "@/lib/api";
import { Stage } from "@/components/fx";

/** Landing page of the email-verification link. Works on whichever device opened the email. */
export default function Verified() {
  const router = useRouter();
  const [state, setState] = useState<"checking" | "here" | "elsewhere" | "error">("checking");
  const [left, setLeft] = useState(5);

  useEffect(() => {
    const hash = new URLSearchParams(location.hash.replace(/^#/, ""));
    const query = new URLSearchParams(location.search);
    if (hash.get("error") || query.get("error")) { setState("error"); return; }
    const sb = supabase();
    let tries = 0;
    const t = setInterval(async () => {
      tries++;
      const { data } = (await sb?.auth.getSession()) || { data: { session: null } };
      if (data.session) { clearInterval(t); setState("here"); }
      else if (tries >= 4) { clearInterval(t); setState("elsewhere"); }
    }, 500);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (state !== "here" && state !== "elsewhere") return;
    const t = setInterval(() => setLeft((s) => s - 1), 1000);
    return () => clearInterval(t);
  }, [state]);
  useEffect(() => { if (left <= 0 && state === "here") router.push("/dashboard/"); }, [left, state, router]);

  return (
    <main className="grid min-h-screen place-items-center px-5">
      <Stage />
      <div className="glass hud w-full max-w-md p-9 text-center">
        {state === "checking" && <><div className="skeleton mx-auto h-20 w-20 !rounded-full" /><p className="muted mt-5 text-sm">Confirming your email…</p></>}
        {state === "error" && <>
          <div className="mx-auto grid h-20 w-20 place-items-center rounded-full bg-[#ffb84d]/10"><AlertTriangle size={40} className="text-[#ffb84d]" /></div>
          <h1 className="mt-5 text-2xl font-extrabold">This link has expired</h1>
          <p className="muted mt-2 text-sm">Verification links work once and expire after a while. Log in and we will send you a fresh one.</p>
          <Link href="/login/" className="btn btn-primary mt-6 w-full">Go to login</Link></>}
        {(state === "here" || state === "elsewhere") && <>
          <div className="mx-auto grid h-24 w-24 place-items-center rounded-full bg-[#c6ff3d]/15 shadow-[0_0_70px_-8px_rgba(198,255,61,.8)]"><CheckCircle2 size={52} className="text-[#c6ff3d]" /></div>
          <h1 className="mt-5 text-3xl font-extrabold">Email verified</h1>
          {state === "here"
            ? <><p className="muted mt-2 text-sm">Your account is active. Opening your workspace in {Math.max(left, 0)}s…</p><div className="bar mt-5 !h-1.5"><i style={{ width: `${((5 - Math.max(left, 0)) / 5) * 100}%`, transition: "width 1s linear" }} /></div><Link href="/dashboard/" className="btn btn-primary mt-6 w-full">Continue now</Link></>
            : <><p className="muted mt-2 text-sm">Your account is active. If you were signing up on another device, it will sign you in automatically within a few seconds.</p><Link href="/login/" className="btn btn-primary mt-6 w-full">Log in here instead</Link></>}
        </>}
      </div>
    </main>
  );
}
