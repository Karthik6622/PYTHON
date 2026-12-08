import { skillPresent } from "./ats";
import { Env } from "./types";

export interface Job {
  id: string; title: string; company: string; location: string; remote: boolean; url: string; source: string;
  posted: string; salary: string; tags: string[]; snippet: string; match?: number; matched?: string[];
}

const strip = (h: string) => (h || "").replace(/<[^>]+>/g, " ").replace(/&nbsp;|&amp;|&#\d+;|&[a-z]+;/g, " ").replace(/\s+/g, " ").trim();
const cache = new Map<string, { at: number; jobs: Job[] }>();
const TTL = 10 * 60_000;

async function get(url: string, ms = 7000): Promise<any> {
  const res = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0 (compatible; RKResumeAI/1.0)", Accept: "application/json" }, signal: AbortSignal.timeout(ms) });
  if (!res.ok) throw new Error(`${res.status}`);
  return res.json();
}

async function remotive(q: string): Promise<Job[]> {
  const j = await get(`https://remotive.com/api/remote-jobs?search=${encodeURIComponent(q)}&limit=40`);
  return (j.jobs || []).map((x: any): Job => ({ id: "rm" + x.id, title: x.title, company: x.company_name, location: x.candidate_required_location || "Remote", remote: true, url: x.url, source: "Remotive", posted: x.publication_date, salary: x.salary || "", tags: x.tags || [], snippet: strip(x.description).slice(0, 320) }));
}
async function arbeitnow(): Promise<Job[]> {
  const j = await get("https://www.arbeitnow.com/api/job-board-api", 9000);
  return (j.data || []).map((x: any): Job => ({ id: "an" + x.slug, title: x.title, company: x.company_name, location: x.location || "", remote: !!x.remote, url: x.url, source: "Arbeitnow", posted: new Date((x.created_at || 0) * 1000).toISOString(), salary: "", tags: x.tags || [], snippet: strip(x.description).slice(0, 320) }));
}
async function remoteok(): Promise<Job[]> {
  const j = await get("https://remoteok.com/api", 9000);
  return (Array.isArray(j) ? j : []).filter((x: any) => x.position).map((x: any): Job => ({ id: "ro" + x.id, title: x.position, company: x.company, location: x.location || "Remote", remote: true, url: x.url || x.apply_url, source: "RemoteOK", posted: x.date, salary: x.salary_min ? `$${x.salary_min}-${x.salary_max}` : "", tags: x.tags || [], snippet: strip(x.description).slice(0, 320) }));
}
/** Optional: set ADZUNA_APP_ID and ADZUNA_APP_KEY (free at developer.adzuna.com) to add local jobs for India, US, UK and more. */
const ADZUNA: Record<string, string> = { IN: "in", US: "us", GB: "gb", CA: "ca", AU: "au", DE: "de", FR: "fr", SG: "sg", NL: "nl", NZ: "nz", ZA: "za", BR: "br", PL: "pl", IT: "it", ES: "es", MX: "mx" };
async function adzuna(env: Env, q: string, country: string, where: string): Promise<Job[]> {
  const cc = ADZUNA[country];
  if (!env.ADZUNA_APP_ID || !env.ADZUNA_APP_KEY || !cc) return [];
  const j = await get(`https://api.adzuna.com/v1/api/jobs/${cc}/search/1?app_id=${env.ADZUNA_APP_ID}&app_key=${env.ADZUNA_APP_KEY}&results_per_page=40&what=${encodeURIComponent(q)}${where ? `&where=${encodeURIComponent(where)}` : ""}&content-type=application/json`);
  return (j.results || []).map((x: any): Job => ({ id: "az" + x.id, title: strip(x.title), company: x.company?.display_name || "", location: x.location?.display_name || "", remote: /remote/i.test(x.title + x.description), url: x.redirect_url, source: "Adzuna", posted: x.created, salary: x.salary_min ? `${Math.round(x.salary_min)}-${Math.round(x.salary_max)}` : "", tags: [x.category?.label].filter(Boolean), snippet: strip(x.description).slice(0, 320) }));
}

const tokens = (q: string) => q.toLowerCase().split(/[^a-z0-9+#.]+/).filter((t) => t.length > 1 && !["and", "the", "for", "with", "senior", "junior", "lead"].includes(t));

/** Look up a listing from the server-side cache by id (apply links are only released through the unlock endpoint). */
export function findJob(id: string): Job | null {
  for (const pool of cache.values()) { const j = pool.jobs.find((x) => x.id === id); if (j) return j; }
  return null;
}

const GENERIC = new Set(["engineer", "developer", "manager", "specialist", "analyst", "consultant", "associate", "executive", "officer", "professional", "remote", "staff", "principal"]);
export interface SearchOpts { q: string; location?: string; country?: string; remote?: boolean; days?: number; skills?: string[]; source?: string }
export async function searchJobs(env: Env, o: SearchOpts): Promise<{ jobs: Job[]; sources: string[]; failed: string[] }> {
  const q = o.q.trim().slice(0, 80);
  const key = `${q}|${o.location || ""}|${o.country || ""}`.toLowerCase();
  let pool = cache.get(key);
  const failed: string[] = [];
  if (!pool || Date.now() - pool.at > TTL) {
    const core0 = tokens(q).filter((t) => !GENERIC.has(t));
    const queries = [...new Set([q, core0.join(" "), core0[0] || ""].filter((x) => x.length > 1))].slice(0, 3); // phrase + core words: Remotive's search is literal
    const remotiveAll = Promise.all(queries.map((x) => remotive(x).catch(() => [] as Job[]))).then((r) => [...new Map(r.flat().map((j) => [j.id, j])).values()]);
    const tasks: [string, Promise<Job[]>][] = [["Remotive", remotiveAll], ["Arbeitnow", arbeitnow()], ["RemoteOK", remoteok()], ["Adzuna", adzuna(env, q, o.country || "", o.location || "")]];
    const res = await Promise.allSettled(tasks.map((t) => t[1]));
    const jobs: Job[] = [];
    res.forEach((r, i) => { if (r.status === "fulfilled") jobs.push(...r.value); else failed.push(tasks[i][0]); });
    pool = { at: Date.now(), jobs };
    if (jobs.length) cache.set(key, pool);
    if (cache.size > 60) cache.clear();
  }
  const qt = tokens(q);
  const core = qt.filter((t) => !GENERIC.has(t)); // "QA Automation Engineer": QA and Automation decide relevance; "engineer" alone must not match Data Engineer
  const cutoff = o.days ? Date.now() - o.days * 86400_000 : 0;
  const skills = (o.skills || []).slice(0, 40);
  const SYN: Record<string, string[]> = { qa: ["qa", "quality", "test", "testing", "tester", "sdet"], test: ["test", "testing", "tester", "qa", "sdet"], automation: ["automation", "automated"], developer: ["developer", "engineer", "programmer"], ai: ["ai", "ml", "llm", "genai", "machine"], frontend: ["frontend", "front-end", "react", "ui"], backend: ["backend", "back-end", "server"] };
  const syn = (t: string) => SYN[t] || [t];
  const scored = pool.jobs.map((j) => {
    const titleWords = new Set(tokens(j.title));
    const tagWords = new Set(tokens(j.tags.join(" ")));
    const inTitle = (t: string) => syn(t).some((s) => titleWords.has(s));
    const inTags = (t: string) => syn(t).some((s) => tagWords.has(s));
    const titleHit = qt.filter(inTitle).length;
    const hits = qt.filter((t) => inTitle(t) || inTags(t)).length;
    const coreHit = core.filter(inTitle).length; // whole-word hits of the role words in the job TITLE
    const text = `${j.title} ${j.tags.join(" ")} ${j.snippet}`;
    const matched = skills.filter((s) => skillPresent(s, text));
    const rel = qt.length ? (titleHit * 3 + (hits - titleHit)) / (qt.length * 3) : 0;
    const match = Math.min(99, Math.round(100 * (0.6 * Math.min(1, rel) + 0.4 * (skills.length ? Math.min(1, matched.length / Math.max(4, skills.length * 0.5)) : 0.3))));
    return { ...j, match, matched: matched.slice(0, 6), _rel: titleHit + hits, _core: coreHit, _need: core.length ? Math.ceil(core.length / 2) : 0 };
  }).filter((j) => (!qt.length || j._rel > 0) && j._core >= j._need && j.match >= 22 && (!o.remote || j.remote) && (!cutoff || !j.posted || new Date(j.posted).getTime() >= cutoff) && (!o.source || j.source === o.source)
    && (!o.location || j.remote || j.location.toLowerCase().includes(o.location.toLowerCase())));
  scored.sort((a, b) => b.match - a.match || (new Date(b.posted).getTime() || 0) - (new Date(a.posted).getTime() || 0));
  return { jobs: scored.slice(0, 60).map(({ _rel, _core, _need, ...j }) => j), sources: [...new Set(pool.jobs.map((j) => j.source))], failed };
}
