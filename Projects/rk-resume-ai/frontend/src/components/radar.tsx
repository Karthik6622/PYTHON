"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Briefcase, ChevronDown, Clock, ExternalLink, Gauge, Globe2, GraduationCap, Info, Wallet, Loader2, MapPin, Mic, Search, Unlock, Wifi, X } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "./ctx";
import { AgentProgress, Card, CreditTag, Empty, Modal, ScoreRing, Title, useStreamJob } from "./ui";
import { ResumePicker } from "./panes";
import { CountryPicker } from "./country";

const ago = (iso?: string) => {
  if (!iso) return "";
  const d = (Date.now() - new Date(iso).getTime()) / 86400_000;
  return d < 1 ? "today" : d < 2 ? "yesterday" : d < 30 ? `${Math.floor(d)}d ago` : `${Math.floor(d / 30)}mo ago`;
};
const COUNTRY_NAME: Record<string, string> = { IN: "India", US: "the United States", GB: "the United Kingdom", AE: "the UAE", SG: "Singapore", AU: "Australia", CA: "Canada", DE: "Germany", FR: "France", NL: "the Netherlands", IT: "Italy", ES: "Spain", IE: "Ireland", NZ: "New Zealand", ZA: "South Africa", BR: "Brazil", MX: "Mexico", PL: "Poland" };
const PAGE = 25;

export function JobRadar() {
  const { me, refresh, guard, nav, country, setCountry, go } = useApp();
  const [rid, setRid] = useState<string>(nav.arg?.resume || "");
  const [profile, setProfile] = useState<any>(null);
  const [profLoading, setProfLoading] = useState(false);
  const [q, setQ] = useState("");
  const [location, setLocation] = useState(""); const [work, setWork] = useState<"" | "only" | "no">(""); const [days, setDays] = useState(0); const [sort, setSort] = useState("match");
  const [res, setRes] = useState<any>(null); const [searching, setSearching] = useState(false);
  const [unlocked, setUnlocked] = useState<Record<string, string>>({});
  const [fit, setFit] = useState<any>(null);
  const [shown, setShown] = useState(PAGE);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [detail, setDetail] = useState<Record<string, any>>({});
  const seq = useRef(0);
  const skills: string[] = profile?.skills || [];
  const cname = COUNTRY_NAME[country] || "your country";

  useEffect(() => {
    if (!rid) return;
    let dead = false;
    setProfLoading(true); setProfile(null);
    api("/resumes/" + rid + "/profile", { method: "POST" }).then((p) => { if (dead) return; setProfile(p); setQ(p.title || ""); }).catch(guard).finally(() => !dead && setProfLoading(false));
    return () => { dead = true; };
  }, [rid]); // eslint-disable-line

  const params = useCallback((extra: Record<string, string> = {}) => {
    const sp = new URLSearchParams({ q: q.trim(), country, location: location.trim(), skills: skills.slice(0, 25).join(","), ...extra });
    if (work) sp.set("remote", work); if (days) sp.set("days", String(days));
    return sp;
  }, [q, country, location, skills, work, days]);

  /** Only the newest search may show its results: an older, slower search (e.g. for the previous country) is discarded. */
  const search = useCallback(async (over: Record<string, string> = {}) => {
    if (q.trim().length < 2) return;
    const my = ++seq.current;
    setSearching(true); setOpen({});
    try {
      const r = await api("/radar/search?" + params(over).toString());
      if (my !== seq.current) return;
      setRes(r); setShown(PAGE);
      setUnlocked((u) => ({ ...u, ...Object.fromEntries(r.jobs.filter((j: any) => j.unlocked).map((j: any) => [j.id, j.url])) }));
    } catch (e) { if (my === seq.current) guard(e); } finally { if (my === seq.current) setSearching(false); }
  }, [q, params]); // eslint-disable-line

  useEffect(() => { if (profile?.title) search(); }, [profile]); // eslint-disable-line
  useEffect(() => { if (res) search(); }, [work, days, location]); // eslint-disable-line
  // A new country means new jobs AND new cities: clear the old city filter, results and details, then search again.
  const firstCountry = useRef(true);
  useEffect(() => {
    if (firstCountry.current) { firstCountry.current = false; return; }
    setLocation(""); setRes(null); setOpen({}); setDetail({});
    search({ country, location: "" });
  }, [country]); // eslint-disable-line

  const jobs = useMemo(() => {
    const j = [...(res?.jobs || [])];
    if (sort === "new") j.sort((a, b) => new Date(b.posted).getTime() - new Date(a.posted).getTime());
    return j;
  }, [res, sort]);

  /** The arrow (or a click on the card) opens the full job description right under the job; clicking again closes it. */
  const toggle = useCallback(async (job: any) => {
    const willOpen = !open[job.id];
    setOpen((o) => ({ ...o, [job.id]: willOpen }));
    if (!willOpen || detail[job.id]) return;
    try {
      const d = await api("/radar/job?" + params({ id: job.id }).toString());
      setDetail((m) => ({ ...m, [job.id]: d }));
    } catch (e) { setDetail((m) => ({ ...m, [job.id]: { error: true } })); guard(e); }
  }, [open, detail, params]); // eslint-disable-line

  async function apply(job: any) {
    try {
      const r = await api("/radar/unlock?" + params().toString(), { method: "POST", json: { id: job.id } });
      setUnlocked((u) => ({ ...u, [job.id]: r.url }));
      await refresh();
      window.open(r.url, "_blank", "noopener,noreferrer");
    } catch (e) { guard(e); }
  }

  const free = me?.free_applies ?? 0;
  const paid = (me?.tier ?? 0) >= 1;
  const ApplyBtn = ({ j }: { j: any }) => unlocked[j.id]
    ? <a className="btn btn-primary" href={unlocked[j.id]} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}>Open application <ExternalLink size={14} /></a>
    : <button className="btn btn-primary" title={free > 0 ? `Free apply — ${free} left` : "Uses 1 credit for 5 more applies"} onClick={(e) => { e.stopPropagation(); apply(j); }}>Apply {free > 0 ? <CreditTag free={`${free} free applies left`} className="!border-black/20 !bg-black/15 !text-[#04110a]" /> : <CreditTag className="!border-black/20 !bg-black/15 !text-[#04110a]" />}</button>;
  const FitBtn = ({ j }: { j: any }) => <button className="btn" disabled={!paid} title={paid ? "AI fit check against the full job description (1 credit)" : "Available on paid plans"} onClick={(e) => { e.stopPropagation(); setFit({ job: j }); }}><Gauge size={15} />Fit check {paid && <CreditTag />}</button>;

  return (<>
    <Title sub={`Live openings in ${cname} and remote roles open to ${cname}, matched to your resume. Change the country below or from the top-right picker. Use the arrow on a job to read its full description.`} right={<span className="chip font-mono text-[#c6ff3d]"><Unlock size={13} />{free} free applies left · 1 credit = 5 more</span>}>Job Finder</Title>

    <Card className="space-y-3">
      <div className="grid gap-3 md:grid-cols-[1fr_auto] md:items-end"><div><span className="muted text-xs">Resume</span><ResumePicker value={rid} onChange={setRid} /></div><div><span className="muted block text-xs">Country</span><div className="mt-1 flex items-center gap-2"><CountryPicker value={country} onChange={setCountry} /><span className="text-sm font-semibold">{cname.replace(/^the /, "").replace(/^\w/, (c) => c.toUpperCase())}</span></div></div></div>
      {profLoading && <AgentProgress pct={45} label="Reading your resume to find your target role…" steps={["Reading your resume", "Detecting title & skills", "Preparing job search"]} title="Understanding your profile" />}
      {profile && !profLoading && (<>
        <div className="grid gap-3 md:grid-cols-[1.4fr_1fr]">
          <div><label className="muted text-xs">Target job title (from your resume)</label><input className="input mt-1" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} placeholder="e.g. Automation Test Engineer" /></div>
          <div className="relative"><label className="muted text-xs">City</label><MapPin size={14} className="muted absolute left-3 top-[2.15rem]" /><input className="input mt-1 !pl-9" placeholder={`Any city in ${cname}`} defaultValue={location} key={location} onKeyDown={(e) => { if (e.key === "Enter") setLocation((e.target as HTMLInputElement).value); }} onBlur={(e) => setLocation(e.target.value)} />{location && <button aria-label="Clear city" className="muted absolute right-3 top-[2.15rem]" onClick={() => setLocation("")}><X size={14} /></button>}</div>
        </div>
        {res?.cities?.length > 0 && <div className="flex flex-wrap gap-1.5"><button className={cn("chip cursor-pointer", !location && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")} onClick={() => setLocation("")}>All {COUNTRY_NAME[country] ? cname.replace(/^the /, "") : ""}</button>{res.cities.map((c: any) => <button key={c.name} className={cn("chip cursor-pointer", location.toLowerCase() === c.name.toLowerCase() && "!border-[#35e8ff] !bg-[#35e8ff]/10 text-[#35e8ff]")} onClick={() => setLocation(c.name)}>{c.name} <span className="muted font-mono">{c.count}</span></button>)}</div>}
        <div className="flex flex-wrap items-center gap-2">
          {([["", "All work types"], ["no", "On-site & hybrid"], ["only", "Remote only"]] as const).map(([v, l]) => <button key={v} className={cn("chip cursor-pointer", work === v && "!border-[#c6ff3d] !bg-[#c6ff3d]/10 text-[#c6ff3d]")} onClick={() => setWork(v)}>{l}</button>)}
          <select className="input !w-auto !py-1.5 text-sm" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Posted"><option value={0}>Any time</option><option value={3}>Last 3 days</option><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option></select>
          <select className="input !w-auto !py-1.5 text-sm" value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort"><option value="match">Best match</option><option value="new">Newest first</option></select>
          <button className="btn btn-primary ml-auto" disabled={searching} onClick={() => search()}>{searching ? <Loader2 size={16} className="animate-spin" /> : <Search size={16} />}{searching ? "Searching live boards…" : "Search jobs"}</button>
        </div>
        {skills.length > 0 && <div className="flex flex-wrap gap-1.5"><span className="muted text-xs">Matching on:</span>{skills.slice(0, 12).map((s: string) => <span key={s} className="chip !py-0.5 text-[11px]">{s}</span>)}</div>}
        {res && <p className="muted flex items-center gap-1 text-xs"><Wifi size={12} />{res.local ?? res.total} live openings in {cname} from {res.sources.length} employers and job boards · updated {new Date(res.fetched_at).toLocaleTimeString()}</p>}
      </>)}
    </Card>

    <div className="mt-6 space-y-3">
        {res?.widened && <Card className="flex items-start gap-3 !border-[#35e8ff]/30 text-sm"><Info size={18} className="mt-0.5 shrink-0 text-[#35e8ff]" /><p><b>{res.local ? `Only ${res.local} matching ${res.local === 1 ? "role" : "roles"} in ${cname} right now.` : `No exact matches in ${cname} right now.`}</b> <span className="muted">So you still have options, we added closely related roles and the newest matching openings in other countries below. Each one is labelled.</span></p></Card>}
        {searching && !res && [0, 1, 2].map((i) => <div key={i} className="skeleton h-32" />)}
        {res && !jobs.length && <Empty text={location ? `No ${q} openings in ${location} right now. Try "All" cities or a broader title.` : "No openings matched right now. Try a broader title or switch work type to All."} />}
        {jobs.slice(0, shown).map((j) => {
          const d = detail[j.id];
          const active = !!open[j.id];
          return (
            <Card key={j.id} className={cn("glow-card transition", active && "!border-[#35e8ff]/60")}>
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div role="button" tabIndex={0} aria-expanded={active} onClick={() => toggle(j)} onKeyDown={(e) => e.key === "Enter" && toggle(j)} className="min-w-0 flex-1 cursor-pointer">
                  <div className="flex flex-wrap items-center gap-2"><h3 className="text-lg font-bold">{j.title}</h3>{j.remote && <span className="chip text-[#35e8ff]">Remote</span>}
                    {j.scope === "global" && <span className="chip text-[#ffb84d]" title={`Not in ${cname}: shown because there are few matching roles there right now`}><Globe2 size={11} />Outside {cname.replace(/^the /, "")}</span>}
                    {j.scope === "related" && <span className="chip text-[#ffd37d]" title="A related role: the title is close to yours but not the same">Related role</span>}</div>
                  <div className="muted mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm"><span className="flex items-center gap-1"><Briefcase size={13} />{j.company}</span><span className="flex items-center gap-1"><MapPin size={13} />{j.location || "—"}</span>{j.posted && <span className="flex items-center gap-1"><Clock size={13} />{ago(j.posted)}</span>}{j.salary && <span className="text-[#c6ff3d]">{j.salary}</span>}</div>
                  {j.snippet && !active && <p className="muted mt-2 line-clamp-2 text-sm">{j.snippet}</p>}
                  {j.matched?.length > 0 && <div className="mt-2 flex flex-wrap gap-1.5">{j.matched.map((s: string) => <span key={s} className="chip text-[#c6ff3d]">✓ {s}</span>)}</div>}
                </div>
                <div className="flex items-center justify-between gap-3 sm:flex-col"><ScoreRing score={j.match} size={72} label="match" />
                  <div className="flex flex-wrap justify-end gap-2 sm:justify-center"><ApplyBtn j={j} /><FitBtn j={j} /></div></div>
              </div>
              <button className={cn("mt-3 flex w-full items-center justify-center gap-1.5 rounded-lg border border-white/10 py-1.5 text-xs font-semibold transition hover:border-[#35e8ff]/60 hover:bg-[#35e8ff]/5", active ? "text-white" : "text-[#35e8ff]")} aria-expanded={active} aria-label={active ? "Hide job description" : "Show job description"} onClick={() => toggle(j)}>
                {active ? "Hide job description" : "View job description"}<ChevronDown size={16} className={cn("text-[#35e8ff] transition", active && "rotate-180")} />
              </button>
              {active && <div className="mt-4 border-t border-white/10 pt-4">
                <div className="mb-3 flex flex-wrap gap-2"><button className="btn !py-1.5 text-sm" title="Practise interview questions for this job" onClick={() => go("interview", { preset: "jd", resume: rid, role: j.title, jd: `${j.title} at ${j.company}\n${d?.description || j.snippet || ""}`.slice(0, 12000) })}><Mic size={15} />Interview prep for this job</button><button className="btn !py-1.5 text-sm" onClick={() => toggle(j)}><X size={14} />Close</button></div>
                <JobDetail d={d} />
              </div>}
            </Card>);
        })}
        {jobs.length > shown && <button className="btn w-full" onClick={() => setShown((n) => n + PAGE)}>Show more ({jobs.length - shown} more)</button>}
    </div>
    <FitModal data={fit} rid={rid} qs={params().toString()} onClose={() => setFit(null)} />
    <p className="muted mt-6 text-xs">Listings come directly from employers&apos; career pages and trusted job boards. Apply links open the employer&apos;s own application page; we never apply on your behalf.</p>
  </>);
}

function JobDetail({ d }: { d: any }) {
  if (!d) return <div className="space-y-2"><div className="skeleton h-5 w-2/3" /><div className="skeleton h-24" /><div className="skeleton h-40" /></div>;
  if (d.error) return <p className="muted text-sm">Details are not available for this listing. Use Apply to see it on the employer&apos;s site.</p>;
  const h = d.highlights || {};
  const facts: [any, string, string][] = [[Wallet, "Salary", h.salary || "Not disclosed"], [Briefcase, "Experience", h.experience || "Not specified"], [Clock, "Employment", h.employment || "Not specified"], [GraduationCap, "Education", h.education || "Not specified"]];
  return (
    <div className="space-y-4 text-sm">
      <div className="grid grid-cols-2 gap-2">{facts.map(([I, k, v]) => <div key={k} className="rounded-xl border border-white/10 bg-white/[.03] p-2.5"><div className="muted flex items-center gap-1 text-[11px]"><I size={12} />{k}</div><div className={cn("mt-0.5 font-semibold", /^Not /.test(v) && "muted font-normal")}>{v}</div></div>)}</div>
      {h.skills?.length > 0 && <div><div className="muted text-xs">Skills asked for</div><div className="mt-1.5 flex flex-wrap gap-1.5">{h.skills.map((s: string) => <span key={s} className={cn("chip !py-0.5 text-[11px]", h.you_have?.some((y: string) => y.toLowerCase() === s.toLowerCase()) ? "text-[#c6ff3d]" : "")}>{h.you_have?.some((y: string) => y.toLowerCase() === s.toLowerCase()) ? "✓ " : ""}{s}</span>)}</div>
        {h.missing?.length > 0 && <p className="muted mt-2 text-xs">Not in your resume: <span className="text-[#ffd37d]">{h.missing.join(", ")}</span></p>}</div>}
      <div><div className="muted text-xs">Job description</div><div className="mt-1.5 max-h-[50vh] overflow-auto whitespace-pre-line rounded-xl border border-white/10 bg-white/[.02] p-3 text-[13px] leading-relaxed text-white/85">{d.description || "The employer has not published a full description here. Open the application to read it."}</div></div>
    </div>
  );
}

function FitModal({ data, rid, qs, onClose }: { data: any; rid: string; qs: string; onClose: () => void }) {
  const job = useStreamJob();
  const [out, setOut] = useState<any>(null);
  useEffect(() => { setOut(null); }, [data]);
  async function go() {
    const j = data.job;
    const text = `${j.title} at ${j.company}. ${j.snippet || ""} Skills: ${(j.tags || []).join(", ")}`;
    const r = await job.run(`/jobs/match?${qs}`, { resume_id: rid, job_id: j.id, list_match: j.match, job_description: text.padEnd(40, " "), job_title: j.title });
    if (r) setOut(await api(`/matches/${r.match_id}`));
  }
  const m = out?.result;
  return (
    <Modal open={!!data} onClose={onClose}>
      <h2 className="pr-8 text-xl font-bold">AI fit check</h2>
      <p className="muted text-sm">{data?.job.title} · {data?.job.company}</p>
      {!out && !job.running && <><p className="muted mt-3 text-sm">AI reads the full job description, compares it with your resume and tells you honestly where you fit and what is missing.</p><button className="btn btn-primary mt-4" onClick={go}>Run fit check <CreditTag /></button></>}
      {job.running && <div className="mt-4"><AgentProgress pct={job.pct} label={job.label} steps={["Reading the job", "Extracting required skills", "Comparing with your resume", "Judging your fit"]} title="Checking fit" /></div>}
      {out && <div className="mt-4 space-y-3"><div className="flex items-center gap-4"><ScoreRing score={out.score} size={88} label="fit" /><div className="text-sm">{m.insight?.experience_alignment}</div></div>
        {m.parts && <div className="grid grid-cols-2 gap-2 text-xs"><div className="rounded-xl border border-white/10 bg-white/[.03] p-2.5"><div className="muted">Title &amp; profile match</div><b className="text-base">{m.parts.listing}%</b></div><div className="rounded-xl border border-white/10 bg-white/[.03] p-2.5"><div className="muted">Skills this job asks for</div><b className="text-base">{m.parts.matched} of {m.parts.asked}</b> <span className="muted">in your resume</span></div><p className="muted col-span-2">Overall fit blends both. The full description often lists many tools, so the fit can be lower than the listing match — the missing skills below show exactly why.</p></div>}
        {m.existing_skills?.length > 0 && <div><div className="muted text-xs">You have</div><div className="mt-1 flex flex-wrap gap-1.5">{m.existing_skills.map((s: string) => <span key={s} className="chip text-[#c6ff3d]">✓ {s}</span>)}</div></div>}
        {m.unverified_skills?.length > 0 && <div><div className="muted text-xs">Not shown in your resume</div><div className="mt-1 flex flex-wrap gap-1.5">{m.unverified_skills.map((s: string) => <span key={s} className="chip text-[#ffd37d]">{s}</span>)}</div></div>}
        {m.insight?.suggestions?.map((s: any, i: number) => <p key={i} className="text-sm"><b>{s.what}: </b><span className="muted">{s.how}</span></p>)}</div>}
    </Modal>
  );
}
