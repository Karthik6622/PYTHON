"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ExternalLink, Gauge, MapPin, Radar, Search, Unlock, Wifi } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { AgentProgress, Card, Empty, Modal, ScoreRing, Title, useLoad, useStreamJob } from "./ui";
import { ResumePicker } from "./panes";

const ago = (iso?: string) => {
  if (!iso) return "";
  const d = (Date.now() - new Date(iso).getTime()) / 86400_000;
  return d < 1 ? "today" : d < 2 ? "yesterday" : d < 30 ? `${Math.floor(d)}d ago` : `${Math.floor(d / 30)}mo ago`;
};

export function JobRadar() {
  const { me, refresh, guard, notify, nav } = useApp();
  const [rid, setRid] = useState<string>(nav.arg?.resume || "");
  const [profile, setProfile] = useState<any>(null);
  const [profLoading, setProfLoading] = useState(false);
  const [q, setQ] = useState(""); const [desc, setDesc] = useState("");
  const [location, setLocation] = useState(""); const [remote, setRemote] = useState(false); const [days, setDays] = useState(0); const [source, setSource] = useState(""); const [sort, setSort] = useState("match");
  const [res, setRes] = useState<any>(null); const [searching, setSearching] = useState(false);
  const [unlocked, setUnlocked] = useState<Record<string, string>>({});
  const [fit, setFit] = useState<any>(null);

  // 1) understand the resume: title + description + skills
  useEffect(() => {
    if (!rid) return;
    let dead = false;
    setProfLoading(true); setProfile(null);
    api("/resumes/" + rid + "/profile", { method: "POST" }).then((p) => { if (dead) return; setProfile(p); setQ(p.title || ""); setDesc(p.description || ""); setLocation(""); }).catch(guard).finally(() => !dead && setProfLoading(false));
    return () => { dead = true; };
  }, [rid]); // eslint-disable-line

  const search = useCallback(async (title = q) => {
    if (title.trim().length < 2) return;
    setSearching(true);
    try {
      const sp = new URLSearchParams({ q: title.trim(), location, skills: (profile?.skills || []).slice(0, 25).join(",") });
      if (remote) sp.set("remote", "1"); if (days) sp.set("days", String(days)); if (source) sp.set("source", source);
      const r = await api("/radar/search?" + sp.toString());
      setRes(r);
      setUnlocked((u) => ({ ...u, ...Object.fromEntries(r.jobs.filter((j: any) => j.unlocked).map((j: any) => [j.id, j.url])) }));
    } catch (e) { guard(e); } finally { setSearching(false); }
  }, [q, location, remote, days, source, profile]); // eslint-disable-line

  useEffect(() => { if (profile?.title) search(profile.title); }, [profile]); // eslint-disable-line
  useEffect(() => { if (res) search(); }, [remote, days, source]); // eslint-disable-line

  const jobs = useMemo(() => {
    const j = [...(res?.jobs || [])];
    if (sort === "new") j.sort((a, b) => new Date(b.posted).getTime() - new Date(a.posted).getTime());
    return j;
  }, [res, sort]);

  async function apply(job: any) {
    try {
      const r = await api("/radar/unlock", { method: "POST", json: { id: job.id } });
      setUnlocked((u) => ({ ...u, [job.id]: r.url }));
      await refresh();
      window.open(r.url, "_blank", "noopener,noreferrer");
    } catch (e) { guard(e); }
  }

  const free = me?.free_applies ?? 0;
  return (<>
    <Title sub="We read your resume, work out your target role, and pull live openings from job boards. Apply directly — some applies are free, more need credits." right={<span className="chip font-mono text-[#c6ff3d]"><Unlock size={13} />{free} free applies left · 1 credit = 5 more</span>}>Job Radar</Title>

    <Card className="space-y-3">
      <ResumePicker value={rid} onChange={setRid} />
      {profLoading && <AgentProgress pct={45} label="Our AI agent is reading your resume to find your target role…" steps={["Reading your resume", "Detecting title & skills", "Preparing job search"]} title="Understanding your profile" />}
      {profile && !profLoading && (<>
        <div className="grid gap-3 md:grid-cols-[1fr_1.4fr]">
          <div><label className="muted text-xs">Target job title (from your resume)</label><input className="input mt-1" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} placeholder="e.g. Automation Test Engineer" /></div>
          <div><label className="muted text-xs">Profile description</label><textarea className="input mt-1 min-h-[3rem] text-sm" value={desc} onChange={(e) => setDesc(e.target.value)} rows={2} /></div>
        </div>
        <div className="flex flex-wrap gap-1.5">{(profile.skills || []).slice(0, 14).map((s: string) => <span key={s} className="chip">{s}</span>)}</div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative lg:col-span-2"><MapPin size={14} className="muted absolute left-3 top-3.5" /><input className="input !pl-9" placeholder="Location (city / country)" value={location} onChange={(e) => setLocation(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} /></div>
          <select className="input" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Posted"><option value={0}>Any time</option><option value={3}>Last 3 days</option><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option></select>
          <select className="input" value={source} onChange={(e) => setSource(e.target.value)} aria-label="Source"><option value="">All sources</option>{(res?.sources || []).map((s: string) => <option key={s}>{s}</option>)}</select>
          <label className="input flex cursor-pointer items-center gap-2"><input type="checkbox" checked={remote} onChange={(e) => setRemote(e.target.checked)} />Remote only</label>
        </div>
        <div className="flex flex-wrap items-center gap-3"><button className="btn btn-primary" disabled={searching} onClick={() => search()}><Search size={16} />{searching ? "Searching live boards…" : "Search jobs"}</button>
          <select className="input !w-auto" value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort"><option value="match">Best match</option><option value="new">Newest first</option></select>
          {res && <span className="muted flex items-center gap-1 text-xs"><Wifi size={12} />Live from {res.sources.join(", ") || "job boards"} · {new Date(res.fetched_at).toLocaleTimeString()}</span>}</div>
        {res?.failed?.length > 0 && <p className="text-xs text-[#ffd37d]">Some sources were unreachable just now ({res.failed.join(", ")}); results may be partial.</p>}
      </>)}
    </Card>

    <div className="mt-6 space-y-3">
      {searching && !res && [0, 1, 2].map((i) => <div key={i} className="skeleton h-32" />)}
      {res && !jobs.length && <Empty text="No openings matched right now. Try a broader title, remove the location, or switch off Remote only." />}
      {jobs.map((j) => (
        <Card key={j.id} className="glow-card">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2"><h3 className="text-lg font-bold">{j.title}</h3>{j.remote && <span className="chip text-[#35e8ff]">Remote</span>}<span className="chip">{j.source}</span></div>
              <div className="muted mt-1 text-sm">{j.company} · {j.location || "—"} · {ago(j.posted)}{j.salary ? ` · ${j.salary}` : ""}</div>
              <p className="muted mt-2 line-clamp-2 text-sm">{j.snippet}</p>
              {j.matched?.length > 0 && <div className="mt-2 flex flex-wrap gap-1.5">{j.matched.map((s: string) => <span key={s} className="chip text-[#c6ff3d]">✓ {s}</span>)}</div>}
            </div>
            <div className="flex flex-col items-center gap-3"><ScoreRing score={j.match} size={72} label="match" />
              <div className="flex gap-2">
                {unlocked[j.id] ? <a className="btn btn-primary" href={unlocked[j.id]} target="_blank" rel="noopener noreferrer">Open application <ExternalLink size={14} /></a> : <button className="btn btn-primary" onClick={() => apply(j)}>Apply</button>}
                <button className="btn" title="AI fit check (1 credit)" onClick={() => setFit({ job: j })}><Gauge size={15} />Fit</button></div></div>
          </div>
        </Card>))}
    </div>
    <FitModal data={fit} rid={rid} onClose={() => setFit(null)} />
    <p className="muted mt-6 text-xs">Listings come from public job boards (Remotive, Arbeitnow, RemoteOK; Adzuna adds India/US/UK local jobs when enabled). We link to the employer&apos;s own application page and never apply on your behalf.</p>
  </>);
}

function FitModal({ data, rid, onClose }: { data: any; rid: string; onClose: () => void }) {
  const job = useStreamJob();
  const [out, setOut] = useState<any>(null);
  useEffect(() => { setOut(null); }, [data]);
  async function go() {
    const text = `${data.job.title} at ${data.job.company}. ${data.job.snippet}. Skills: ${(data.job.tags || []).join(", ")}`;
    const r = await job.run("/jobs/match", { resume_id: rid, job_description: text.length < 40 ? text + " ".repeat(40) : text, job_title: data.job.title });
    if (r) setOut(await api(`/matches/${r.match_id}`));
  }
  const m = out?.result;
  return (
    <Modal open={!!data} onClose={onClose}>
      <h2 className="pr-8 text-xl font-bold">AI fit check</h2>
      <p className="muted text-sm">{data?.job.title} · {data?.job.company}</p>
      {!out && !job.running && <><p className="muted mt-3 text-sm">Our AI agent compares the job requirements with your resume and tells you honestly where you fit and what is missing. Uses 1 credit.</p><button className="btn btn-primary mt-4" onClick={go}>Run fit check</button></>}
      {job.running && <div className="mt-4"><AgentProgress pct={job.pct} label={job.label} steps={["Reading the job", "Extracting required skills", "Comparing with your resume", "AI judging your fit"]} title="Checking fit" /></div>}
      {out && <div className="mt-4 space-y-3"><div className="flex items-center gap-4"><ScoreRing score={out.score} size={88} label="fit" /><div className="text-sm">{m.insight?.experience_alignment}</div></div>
        {m.existing_skills?.length > 0 && <div><div className="muted text-xs">You have</div><div className="mt-1 flex flex-wrap gap-1.5">{m.existing_skills.map((s: string) => <span key={s} className="chip text-[#c6ff3d]">✓ {s}</span>)}</div></div>}
        {m.unverified_skills?.length > 0 && <div><div className="muted text-xs">Not shown in your resume</div><div className="mt-1 flex flex-wrap gap-1.5">{m.unverified_skills.map((s: string) => <span key={s} className="chip text-[#ffd37d]">{s}</span>)}</div></div>}
        {m.insight?.suggestions?.map((s: any, i: number) => <p key={i} className="text-sm"><b>{s.what}: </b><span className="muted">{s.how}</span></p>)}</div>}
    </Modal>
  );
}
