import { skillMatcher, skillPresent } from "./ats";
import { Env } from "./types";

export interface Job {
  id: string; title: string; company: string; location: string; remote: boolean; url: string; source: string;
  posted: string; salary: string; tags: string[]; snippet: string; description?: string; match?: number; matched?: string[];
  /** local = in the chosen country, remote = remote and open to it, related = close title match, global = recent role elsewhere shown when the country has few. */
  scope?: "local" | "remote" | "related" | "global";
}

/* ------------------------------------------------------------------ helpers */
const ENT: Record<string, string> = { "&nbsp;": " ", "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&apos;": "'", "&rsquo;": "'", "&lsquo;": "'", "&ndash;": "–", "&mdash;": "—", "&bull;": "•", "&middot;": "·" };
const decode = (s: string) => s.replace(/&[a-z#0-9]+;/gi, (m) => ENT[m.toLowerCase()] ?? (/^&#(\d+);$/.test(m) ? String.fromCharCode(Number(m.slice(2, -1))) : " "));
/** HTML (possibly entity-escaped, as Greenhouse sends it) to readable text that keeps paragraphs and bullets. */
export function toText(html: string): string {
  let s = String(html || "");
  if (/&lt;\w+/.test(s) && !/<\w+/.test(s)) s = decode(s);
  s = s.replace(/<\s*(br|\/p|\/div|\/h\d|\/ul|\/ol|\/tr)\s*\/?>/gi, "\n").replace(/<\s*li[^>]*>/gi, "\n• ").replace(/<[^>]+>/g, " ");
  return decode(s).replace(/[ \t\u00a0]+/g, " ").replace(/ *\n */g, "\n").replace(/\n{3,}/g, "\n\n").trim();
}
const flat = (s: string) => s.replace(/\s+/g, " ").trim();
const cache = new Map<string, { at: number; v: any }>();
const TTL = 15 * 60_000;
async function memo<T>(key: string, fn: () => Promise<T>, ttl = TTL): Promise<T> {
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < ttl) return hit.v as T;
  const v = await fn();
  if (Array.isArray(v)) for (const j of v as any[]) if (j && typeof j.description === "string" && j.description.length > 6000) j.description = j.description.slice(0, 6000); // keeps the cache small
  cache.set(key, { at: Date.now(), v });
  if (cache.size > 120) for (const k of [...cache.keys()].slice(0, 40)) cache.delete(k);
  return v;
}
async function get(url: string, ms = 8000): Promise<any> {
  const res = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0 (compatible; ResumeNovaAI/1.0)", Accept: "application/json" }, signal: AbortSignal.timeout(ms), cf: { cacheTtl: 600, cacheEverything: true } } as RequestInit);
  if (!res.ok) throw new Error(`${res.status}`);
  return res.json();
}

/* ------------------------------------------------------------------ geography */
const CITIES: Record<string, string[]> = {
  IN: ["Chennai", "Bengaluru", "Hyderabad", "Pune", "Mumbai", "Delhi NCR", "Kolkata", "Ahmedabad", "Kochi", "Coimbatore", "Jaipur", "Chandigarh", "Indore", "Thiruvananthapuram", "Nagpur", "Mysuru"],
  US: ["San Francisco", "New York", "Seattle", "Austin", "Boston", "Chicago", "Los Angeles", "Denver", "Atlanta", "Dallas"],
  GB: ["London", "Manchester", "Edinburgh", "Birmingham", "Bristol", "Cambridge", "Leeds"],
  DE: ["Berlin", "Munich", "Hamburg", "Frankfurt", "Cologne", "Stuttgart"],
  CA: ["Toronto", "Vancouver", "Montreal", "Ottawa", "Calgary"],
  AU: ["Sydney", "Melbourne", "Brisbane", "Perth", "Canberra"],
  SG: ["Singapore"], AE: ["Dubai", "Abu Dhabi"], FR: ["Paris", "Lyon"], NL: ["Amsterdam", "Rotterdam"], IE: ["Dublin"], ES: ["Madrid", "Barcelona"], IT: ["Milan", "Rome"],
};
const ALIAS: Record<string, string[]> = {
  bengaluru: ["bengaluru", "bangalore", "bengalooru"], gurugram: ["gurugram", "gurgaon"], "delhi ncr": ["delhi", "new delhi", "noida", "gurgaon", "gurugram", "ghaziabad", "faridabad", "greater noida"],
  mumbai: ["mumbai", "navi mumbai", "thane", "bombay"], mysuru: ["mysuru", "mysore"], thiruvananthapuram: ["thiruvananthapuram", "trivandrum"], kochi: ["kochi", "cochin", "ernakulam"],
  "new york": ["new york", "nyc", ", ny"], "san francisco": ["san francisco", "sf bay", "bay area", "palo alto", "mountain view", "san jose", "sunnyvale"],
};
const COUNTRY_WORDS: Record<string, RegExp> = {
  IN: /\bindia\b|\bind\b|chennai|bengaluru|bangalore|hyderabad|pune\b|mumbai|delhi|gurgaon|gurugram|noida|kolkata|ahmedabad|kochi|coimbatore|jaipur|chandigarh|indore|thiruvananthapuram|trivandrum|nagpur|mysuru|mysore|vadodara|lucknow|bhubaneswar|visakhapatnam|madurai|trichy|tiruchirappalli|navi mumbai|thane/i,
  US: /united states|\busa\b|\bu\.s\.|\bus\b|, (ca|ny|tx|wa|ma|il|co|ga|fl|va|nc|or|dc|nj|az|pa|oh|mi|mn|ut)\b|san francisco|new york|seattle|austin|boston|chicago|los angeles|denver|atlanta|dallas/i,
  GB: /united kingdom|\buk\b|england|scotland|wales|london|manchester|edinburgh|birmingham|bristol|cambridge|leeds|glasgow/i,
  DE: /germany|deutschland|berlin|munich|münchen|hamburg|frankfurt|cologne|köln|stuttgart|düsseldorf|leipzig/i,
  CA: /canada|toronto|vancouver|montreal|ottawa|calgary|, (on|bc|ab|qc)\b/i,
  AU: /australia|sydney|melbourne|brisbane|perth|canberra|adelaide/i,
  SG: /singapore/i, AE: /united arab emirates|\buae\b|dubai|abu dhabi|sharjah/i, FR: /france|paris|lyon|toulouse/i, NL: /netherlands|amsterdam|rotterdam|utrecht|eindhoven/i,
  IE: /ireland|dublin|cork|galway/i, ES: /spain|madrid|barcelona|valencia/i, IT: /italy|milan|milano|rome|roma|turin/i, NZ: /new zealand|auckland|wellington/i, ZA: /south africa|cape town|johannesburg/i,
  BR: /brazil|brasil|são paulo|sao paulo|rio de janeiro/i, MX: /mexico|méxico|mexico city|guadalajara|monterrey/i, PL: /poland|warsaw|krakow|wroclaw|gdansk/i,
};
const OPEN_REMOTE = /worldwide|anywhere|global|international|any location|all countries/i;
const COUNTRY_NAME_RX = /^(india|ind|united states|usa|us|united kingdom|uk|england|scotland|germany|deutschland|canada|australia|singapore|united arab emirates|uae|france|netherlands|ireland|spain|italy|new zealand|south africa|brazil|mexico|poland|europe|emea|apac|americas|latam|north america|argentina|colombia|chile|peru|uruguay|costa rica|portugal|sweden|denmark|norway|finland|belgium|austria|switzerland|czechia|romania|ukraine|israel|turkey|egypt|nigeria|kenya|japan|china|korea|philippines|vietnam|indonesia|malaysia|thailand|pakistan|bangladesh|sri lanka)$/i;
export const inCountry = (loc: string, cc: string) => !!loc && !!COUNTRY_WORDS[cc]?.test(loc);
const mentionsOtherCountry = (loc: string, cc: string) => Object.entries(COUNTRY_WORDS).some(([k, rx]) => k !== cc && rx.test(loc));
const isRemote = (s: string) => /remote|work from home|wfh|anywhere|distributed/i.test(s);
const GENERIC_REMOTE = /\b(remote|distributed|hybrid|work from home|wfh|anywhere|flexible|global|worldwide|home[- ]based|virtual|on-?site|office)\b/gi;
/** A remote role counts for the user's country when it is open worldwide, names the country, or names no place at all. */
function remoteOpen(loc: string, cc: string): boolean {
  if (!loc || OPEN_REMOTE.test(loc)) return true;
  if (inCountry(loc, cc)) return true;
  if (cc === "IN" && /\basia\b|apac|asia[- ]pacific/i.test(loc)) return true;
  if (/emea|europe|\beu\b/i.test(loc) && ["DE", "FR", "NL", "IT", "ES", "IE", "PL", "GB"].includes(cc)) return true;
  return !loc.replace(GENERIC_REMOTE, "").replace(/[^a-z]+/gi, "").trim(); // "Remote - Colombia" names another place, so it is not open to this country
}
const cityTerms = (t: string) => { const k = t.trim().toLowerCase(); return ALIAS[k] || [...new Set([k, ...Object.entries(ALIAS).filter(([, v]) => v.includes(k)).flatMap(([a, v]) => [a, ...v])])]; };
const cityMatch = (loc: string, city: string) => { const l = loc.toLowerCase(); return cityTerms(city).some((t) => l.includes(t)); };

/* ------------------------------------------------------------------ job boards (public, no key) */
interface Board { t: "gh" | "lv" | "ab" | "sr"; slug: string; name: string }
const B = (t: Board["t"], slug: string, name = slug): Board => ({ t, slug, name });
const INDIA_BOARDS: Board[] = [
  B("lv", "paytm", "Paytm"), B("lv", "meesho", "Meesho"), B("lv", "zeta", "Zeta"), B("lv", "cred", "CRED"), B("lv", "mindtickle", "Mindtickle"), B("lv", "jumpcloud", "JumpCloud"),
  B("gh", "groww", "Groww"), B("gh", "stripe", "Stripe"), B("gh", "databricks", "Databricks"), B("gh", "okta", "Okta"), B("gh", "mongodb", "MongoDB"), B("gh", "zscaler", "Zscaler"), B("gh", "rubrik", "Rubrik"),
  B("gh", "gitlab", "GitLab"), B("gh", "twilio", "Twilio"), B("gh", "elastic", "Elastic"), B("gh", "toast", "Toast"), B("gh", "roblox", "Roblox"), B("gh", "newrelic", "New Relic"), B("gh", "sumologic", "Sumo Logic"),
  B("gh", "druva", "Druva"), B("gh", "datadog", "Datadog"), B("gh", "coinbase", "Coinbase"), B("gh", "airbnb", "Airbnb"), B("gh", "samsara", "Samsara"),
  B("ab", "openai", "OpenAI"), B("ab", "snowflake", "Snowflake"),
];
const GLOBAL_BOARDS: Board[] = [
  B("gh", "stripe", "Stripe"), B("gh", "databricks", "Databricks"), B("gh", "okta", "Okta"), B("gh", "mongodb", "MongoDB"), B("gh", "gitlab", "GitLab"), B("gh", "twilio", "Twilio"), B("gh", "elastic", "Elastic"),
  B("gh", "datadog", "Datadog"), B("gh", "coinbase", "Coinbase"), B("gh", "airbnb", "Airbnb"), B("gh", "cloudflare", "Cloudflare"), B("gh", "reddit", "Reddit"), B("gh", "pinterest", "Pinterest"),
  B("gh", "dropbox", "Dropbox"), B("gh", "robinhood", "Robinhood"), B("gh", "asana", "Asana"), B("gh", "brex", "Brex"), B("gh", "affirm", "Affirm"), B("gh", "instacart", "Instacart"), B("gh", "discord", "Discord"),
  B("gh", "grafanalabs", "Grafana Labs"), B("gh", "intercom", "Intercom"), B("gh", "zscaler", "Zscaler"), B("gh", "toast", "Toast"), B("gh", "flexport", "Flexport"), B("gh", "roblox", "Roblox"),
  B("lv", "spotify", "Spotify"), B("lv", "palantir", "Palantir"), B("ab", "openai", "OpenAI"), B("ab", "snowflake", "Snowflake"), B("ab", "notion", "Notion"),
];
/** Companies hiring across Europe, the Middle East and Asia-Pacific, so those countries get local roles and not only US ones. Every slug was checked to answer. */
const CORE_BOARDS: Board[] = [
  B("gh", "stripe", "Stripe"), B("gh", "databricks", "Databricks"), B("gh", "mongodb", "MongoDB"), B("gh", "gitlab", "GitLab"), B("gh", "datadog", "Datadog"), B("gh", "cloudflare", "Cloudflare"),
  B("gh", "okta", "Okta"), B("gh", "elastic", "Elastic"), B("gh", "twilio", "Twilio"), B("gh", "figma", "Figma"), B("gh", "algolia", "Algolia"), B("gh", "fivetran", "Fivetran"),
  B("lv", "spotify", "Spotify"), B("lv", "palantir", "Palantir"), B("lv", "nielsen", "Nielsen"), B("ab", "openai", "OpenAI"), B("ab", "deel", "Deel"), B("ab", "posthog", "PostHog"),
];
const EU_BOARDS: Board[] = [
  B("gh", "wise", "Wise"), B("gh", "monzo", "Monzo"), B("gh", "deliveroo", "Deliveroo"), B("gh", "n26", "N26"), B("gh", "gocardless", "GoCardless"), B("gh", "trivago", "trivago"),
  B("gh", "celonis", "Celonis"), B("gh", "wolt", "Wolt"), B("gh", "typeform", "Typeform"), B("gh", "adyen", "Adyen"), B("gh", "bitpanda", "Bitpanda"), B("gh", "sumup", "SumUp"),
  B("gh", "flix", "Flix"), B("gh", "mirakl", "Mirakl"), B("gh", "contentful", "Contentful"), B("lv", "jobandtalent", "Jobandtalent"), B("lv", "farfetch", "Farfetch"),
  B("ab", "bolt", "Bolt"), B("ab", "paddle", "Paddle"), B("ab", "multiverse", "Multiverse"), B("ab", "synthesia", "Synthesia"), B("ab", "elevenlabs", "ElevenLabs"), B("ab", "carwow", "carwow"),
];
const ME_APAC_BOARDS: Board[] = [
  B("gh", "careem", "Careem"), B("gh", "wise", "Wise"), B("gh", "adyen", "Adyen"), B("gh", "sumup", "SumUp"), B("gh", "zscaler", "Zscaler"), B("gh", "coinbase", "Coinbase"),
  B("gh", "airbnb", "Airbnb"), B("gh", "samsara", "Samsara"), B("ab", "snowflake", "Snowflake"), B("ab", "elevenlabs", "ElevenLabs"), B("ab", "airtable", "Airtable"), B("ab", "zapier", "Zapier"),
];
const LATAM_BOARDS: Board[] = [
  B("gh", "coinbase", "Coinbase"), B("gh", "airbnb", "Airbnb"), B("gh", "toast", "Toast"), B("gh", "robinhood", "Robinhood"), B("gh", "squarespace", "Squarespace"), B("gh", "duolingo", "Duolingo"),
  B("gh", "pagerduty", "PagerDuty"), B("gh", "webflow", "Webflow"), B("gh", "vercel", "Vercel"), B("ab", "ramp", "Ramp"), B("ab", "linear", "Linear"), B("ab", "vanta", "Vanta"), B("ab", "supabase", "Supabase"),
];
const EU = ["GB", "DE", "FR", "NL", "IE", "ES", "IT", "PL"];
/** Each country searches the boards most likely to hire there; the lists stay under ~40 fetches so a cold search fits Cloudflare's per-request limit. */
const boardsFor = (cc: string): Board[] => {
  if (cc === "IN") return INDIA_BOARDS;
  if (cc === "US" || cc === "CA") return GLOBAL_BOARDS;
  const extra = EU.includes(cc) ? EU_BOARDS : ["AE", "SG", "AU", "NZ", "ZA"].includes(cc) ? ME_APAC_BOARDS : ["BR", "MX"].includes(cc) ? LATAM_BOARDS : [];
  const seen = new Set<string>();
  return [...extra, ...CORE_BOARDS].filter((b) => !seen.has(b.slug) && !!seen.add(b.slug));
};
const SR_COMPANIES = ["BoschGroup", "Experian", "Freshworks", "NielsenIQ", "Visa", "ServiceNow"];

const ghList = (b: Board) => memo(`gh:${b.slug}`, async (): Promise<Job[]> => {
  const j = await get(`https://boards-api.greenhouse.io/v1/boards/${b.slug}/jobs`, 12000);
  return (j.jobs || []).map((x: any): Job => ({ id: `gh:${b.slug}:${x.id}`, title: x.title, company: b.name, location: x.location?.name || "", remote: isRemote(x.location?.name || ""), url: x.absolute_url, source: b.name, posted: x.first_published || x.updated_at || "", salary: "", tags: [], snippet: "" }));
});
const lvList = (b: Board) => memo(`lv:${b.slug}`, async (): Promise<Job[]> => {
  const j = await get(`https://api.lever.co/v0/postings/${b.slug}?mode=json`, 12000);
  return (Array.isArray(j) ? j : []).map((x: any): Job => {
    const loc = x.categories?.allLocations?.join("; ") || x.categories?.location || "";
    const s = x.salaryRange;
    return { id: `lv:${b.slug}:${x.id}`, title: x.text, company: b.name, location: loc, remote: x.workplaceType === "remote" || isRemote(loc), url: x.hostedUrl, source: b.name, posted: x.createdAt ? new Date(x.createdAt).toISOString() : "", salary: s?.min ? `${s.currency || ""} ${Number(s.min).toLocaleString("en-US")} – ${Number(s.max).toLocaleString("en-US")}${s.interval ? " " + s.interval.replace("per-", "/") : ""}`.trim() : "", tags: [x.categories?.team, x.categories?.commitment].filter(Boolean), snippet: flat(x.descriptionPlain || "").slice(0, 320), description: String(x.descriptionPlain || "") + "\n" + (x.lists || []).map((l: any) => `${l.text}\n${toText(l.content)}`).join("\n") + "\n" + String(x.additionalPlain || "") };
  });
});
const abList = (b: Board) => memo(`ab:${b.slug}`, async (): Promise<Job[]> => {
  const j = await get(`https://api.ashbyhq.com/posting-api/job-board/${b.slug}?includeCompensation=true`, 12000);
  return (j.jobs || []).map((x: any): Job => ({ id: `ab:${b.slug}:${x.id}`, title: x.title, company: b.name, location: [x.location, ...(x.secondaryLocations || []).map((s: any) => s.location)].filter(Boolean).join("; "), remote: !!x.isRemote || isRemote(x.location || ""), url: x.jobUrl, source: b.name, posted: x.publishedAt || "", salary: x.compensation?.compensationTierSummary || x.compensation?.scrapeableCompensationSalarySummary || "", tags: [x.department, x.team, x.employmentType].filter(Boolean), snippet: flat(x.descriptionPlain || "").slice(0, 320), description: x.descriptionPlain || "" }));
});
async function srList(company: string, q: string, cc: string): Promise<Job[]> {
  return memo(`sr:${company}:${q}:${cc}`, async () => {
    const j = await get(`https://api.smartrecruiters.com/v1/companies/${company}/postings?limit=100&q=${encodeURIComponent(q)}${COUNTRY_WORDS[cc] ? `&country=${cc.toLowerCase()}` : ""}`, 10000);
    return (j.content || []).map((x: any): Job => ({ id: `sr:${company}:${x.id}`, title: x.name, company: x.company?.name || company, location: [x.location?.city, x.location?.region, String(x.location?.country || "").toUpperCase()].filter(Boolean).join(", "), remote: !!x.location?.remote, url: `https://jobs.smartrecruiters.com/${company}/${x.id}`, source: x.company?.name || company, posted: x.releasedDate || "", salary: "", tags: [x.function?.label, x.typeOfEmployment?.label].filter(Boolean), snippet: "" }));
  });
}

/* feeds that include the description in the listing */
const ROLE_NOISE = new Set(["engineer", "developer", "manager", "specialist", "analyst", "consultant", "associate", "executive", "officer", "professional", "remote", "staff", "principal", "senior", "junior", "lead", "and", "the", "for", "with"]);
const tokens = (q: string) => q.toLowerCase().split(/[^a-z0-9+#.]+/).filter((t) => t.length > 1 && !["and", "the", "for", "with", "senior", "junior", "lead"].includes(t));
async function remotive(q: string): Promise<Job[]> {
  return memo(`rm:${q}`, async () => {
    const j = await get(`https://remotive.com/api/remote-jobs?search=${encodeURIComponent(q)}&limit=40`);
    return (j.jobs || []).map((x: any): Job => ({ id: "rm:" + x.id, title: x.title, company: x.company_name, location: x.candidate_required_location || "Worldwide", remote: true, url: x.url, source: "Remotive", posted: x.publication_date, salary: x.salary || "", tags: x.tags || [], snippet: flat(toText(x.description)).slice(0, 320), description: toText(x.description) }));
  });
}
const JOBICY_GEO: Record<string, string> = { IN: "india", US: "usa", GB: "uk", DE: "germany", CA: "canada", AU: "australia", SG: "singapore", FR: "france", NL: "netherlands", IE: "ireland", ES: "spain", IT: "italy", PL: "poland", BR: "brazil", MX: "mexico", ZA: "south-africa", NZ: "new-zealand", AE: "uae" };
async function jobicy(q: string, cc: string): Promise<Job[]> {
  const geo = JOBICY_GEO[cc];
  return memo(`jb:${q}:${cc}`, async () => {
    const j = await get(`https://jobicy.com/api/v2/remote-jobs?count=50${geo ? `&geo=${geo}` : ""}&tag=${encodeURIComponent(q.split(/\s+/).slice(0, 2).join(" "))}`);
    return (j.jobs || []).map((x: any): Job => ({ id: "jb:" + x.id, title: decode(x.jobTitle), company: decode(x.companyName), location: Array.isArray(x.jobGeo) ? x.jobGeo.join(", ") : x.jobGeo || "Worldwide", remote: true, url: x.url, source: "Jobicy", posted: x.pubDate, salary: x.salaryMin ? `${x.salaryCurrency || ""} ${Number(x.salaryMin).toLocaleString("en-US")} – ${Number(x.salaryMax || x.salaryMin).toLocaleString("en-US")}${x.salaryPeriod ? " /" + x.salaryPeriod : ""}`.trim() : "", tags: [].concat(x.jobIndustry || [], x.jobType || []) as string[], snippet: flat(toText(x.jobExcerpt || "")).slice(0, 320), description: toText(x.jobDescription || x.jobExcerpt || "") }));
  });
}
async function remoteok(): Promise<Job[]> {
  return memo("ro", async () => {
    const j = await get("https://remoteok.com/api", 10000);
    return (Array.isArray(j) ? j : []).filter((x: any) => x.position).map((x: any): Job => ({ id: "ro:" + x.id, title: x.position, company: x.company, location: x.location || "Worldwide", remote: true, url: x.url || x.apply_url, source: "RemoteOK", posted: x.date, salary: x.salary_min ? `$${x.salary_min.toLocaleString("en-US")} – $${x.salary_max.toLocaleString("en-US")}` : "", tags: x.tags || [], snippet: flat(toText(x.description)).slice(0, 320), description: toText(x.description) }));
  });
}
async function arbeitnow(): Promise<Job[]> {
  return memo("an", async () => {
    const j = await get("https://www.arbeitnow.com/api/job-board-api", 10000);
    return (j.data || []).map((x: any): Job => ({ id: "an:" + x.slug, title: x.title, company: x.company_name, location: x.location || "", remote: !!x.remote, url: x.url, source: "Arbeitnow", posted: new Date((x.created_at || 0) * 1000).toISOString(), salary: "", tags: x.tags || [], snippet: flat(toText(x.description)).slice(0, 320), description: toText(x.description) }));
  });
}
/** Optional: ADZUNA_APP_ID and ADZUNA_APP_KEY (free at developer.adzuna.com) add salaries and more local listings. */
const ADZUNA: Record<string, string> = { IN: "in", US: "us", GB: "gb", CA: "ca", AU: "au", DE: "de", FR: "fr", SG: "sg", NL: "nl", NZ: "nz", ZA: "za", BR: "br", PL: "pl", IT: "it", ES: "es", MX: "mx" };
async function adzuna(env: Env, q: string, cc: string, where: string): Promise<Job[]> {
  const a = ADZUNA[cc];
  if (!env.ADZUNA_APP_ID || !env.ADZUNA_APP_KEY || !a) return [];
  return memo(`az:${q}:${cc}:${where}`, async () => {
    const j = await get(`https://api.adzuna.com/v1/api/jobs/${a}/search/1?app_id=${env.ADZUNA_APP_ID}&app_key=${env.ADZUNA_APP_KEY}&results_per_page=50&what=${encodeURIComponent(q)}${where ? `&where=${encodeURIComponent(where)}` : ""}&content-type=application/json`);
    return (j.results || []).map((x: any): Job => ({ id: "az:" + x.id, title: decode(x.title), company: x.company?.display_name || "", location: x.location?.display_name || "", remote: isRemote(x.title + x.description), url: x.redirect_url, source: "Adzuna", posted: x.created, salary: x.salary_min ? `${Math.round(x.salary_min).toLocaleString("en-US")} – ${Math.round(x.salary_max).toLocaleString("en-US")}` : "", tags: [x.category?.label].filter(Boolean), snippet: flat(toText(x.description)).slice(0, 320), description: toText(x.description) }));
  });
}

/* ------------------------------------------------------------------ search */
const pool = new Map<string, Job>(); // id -> listing, so apply links and details can be looked up later
export function findJob(id: string): Job | null { return pool.get(id) || null; }
const remember = (jobs: Job[]) => { for (const j of jobs) pool.set(j.id, j); if (pool.size > 30000) for (const k of [...pool.keys()].slice(0, 10000)) pool.delete(k); };

const GENERIC = new Set(["engineer", "developer", "manager", "specialist", "analyst", "consultant", "associate", "executive", "officer", "professional", "remote", "staff", "principal"]);
const SYN: Record<string, string[]> = { qa: ["qa", "quality", "test", "testing", "tester", "sdet"], test: ["test", "testing", "tester", "qa", "sdet", "quality"], automation: ["automation", "automated", "sdet"], developer: ["developer", "engineer", "programmer"], ai: ["ai", "ml", "llm", "genai", "machine"], frontend: ["frontend", "front-end", "react", "ui"], backend: ["backend", "back-end", "server"], data: ["data", "analytics"], devops: ["devops", "sre", "platform", "infrastructure"] };
const syn = (t: string) => SYN[t] || [t];

export interface SearchOpts { q: string; location?: string; country?: string; remote?: "only" | "no" | ""; days?: number; skills?: string[]; source?: string }
type Scored = Job & { match: number; matched: string[] };
interface Base { unique: Scored[]; extra: Scored[]; sources: string[]; failed: string[]; cities: { name: string; count: number }[] }

const NOT_CITY = /\b(only|select|update|locations?|various|multiple|anywhere|nationwide|remote|hybrid|office|offices|flexible|worldwide|global|distributed|home|other|tbd|relocation)\b/i;
const LEAD_COUNTRY = /^(united states|united kingdom|canada|india|australia|germany|singapore|usa|u\.s\.a?\.?|us|uk|ca|in|au|de|sg)\b[\s:\-–,]*(?:[A-Z]{2}\b[\s:\-–,]*)?/i;
/** The city a listing is in: a known city, otherwise the first place name of its location with country and state prefixes removed. */
function cityOf(loc: string, cc: string, known: string[]): string {
  const k = known.find((c) => cityMatch(loc, c));
  if (k) return k;
  let first = loc.split(/[;,/|(]/)[0].replace(GENERIC_REMOTE, " ").replace(/[-–]/g, " ").replace(/\s+/g, " ").trim();
  first = first.replace(LEAD_COUNTRY, "").trim();
  if (first.length < 3 || first.length > 28 || /\d/.test(first) || NOT_CITY.test(first) || COUNTRY_NAME_RX.test(first)) return "";
  return first.toLowerCase().replace(/(^|[\s-])(\S)/g, (_m, a, c) => a + c.toUpperCase());
}

/** Everything that depends only on the query, country and skills. It is cached, so changing a filter (city, work type, date) costs almost nothing.
 *  The order matters for speed: a cheap text test first, then geography, and only the few listings that survive are scored in detail
 *  (scoring every listing of every board used to take ~800 ms of CPU, which Cloudflare cuts off with error 1102). */
async function baseSearch(env: Env, q: string, cc: string, skills: string[]): Promise<Base> {
  const qt = tokens(q);
  const core = qt.filter((t) => !GENERIC.has(t) && !ROLE_NOISE.has(t));
  const core0 = core.join(" ");
  const boards = boardsFor(cc);
  const tasks: [string, Promise<Job[]>][] = [
    ...boards.map((b): [string, Promise<Job[]>] => [b.name, b.t === "gh" ? ghList(b) : b.t === "lv" ? lvList(b) : abList(b)]),
    ...(COUNTRY_WORDS[cc] ? SR_COMPANIES.slice(0, cc === "IN" ? 4 : 3).map((c): [string, Promise<Job[]>] => [c, srList(c, core0 || q, cc)]) : []),
    ["Jobicy", jobicy(core0 || q, cc)], ["Remotive", remotive(core0 || q)], ["RemoteOK", remoteok()],
    ...(["DE", "NL", "FR", "IT", "ES", "PL", "IE"].includes(cc) ? [["Arbeitnow", arbeitnow()] as [string, Promise<Job[]>]] : []),
    ["Adzuna", adzuna(env, q, cc, "")],
  ];
  const settled = await Promise.allSettled(tasks.map((t) => t[1]));
  const failed: string[] = [];
  const lists: Job[][] = [];
  settled.forEach((r, i) => { if (r.status === "fulfilled") lists.push(r.value); else failed.push(tasks[i][0]); });

  const needles = [...new Set(qt.flatMap(syn))];
  const geo = !!COUNTRY_WORDS[cc];
  const matchSkills = skillMatcher(skills);
  const need = core.length ? Math.ceil(core.length / 2) : 0;
  const seen = new Set<string>();
  const unique: Scored[] = [];
  const extra: Scored[] = []; // weaker matches kept aside for countries with few listings
  for (const list of lists) for (const j of list) {
    if (!j || !j.title || !j.id) continue;
    // 1. cheap text test: the title or tags must contain a word of the query
    if (needles.length) { const lt = (j.title + " " + (j.tags?.join(" ") || "")).toLowerCase(); if (!needles.some((n) => lt.includes(n))) continue; }
    // 2. geography: jobs in the chosen country, plus remote roles that are open to it
    const loc = j.location || "";
    const local = !geo || inCountry(loc, cc);
    const open = !local && j.remote && remoteOpen(loc, cc);
    let scope: Job["scope"] = local ? "local" : open ? "remote" : "global";
    if (scope === "global" && extra.length >= 250) continue;
    // 3. exact relevance on whole words
    const title = String(j.title).trim();
    const titleWords = new Set(tokens(title));
    const tagWords = new Set(tokens((j.tags || []).join(" ")));
    const inTitle = (t: string) => syn(t).some((s) => titleWords.has(s));
    const inTags = (t: string) => syn(t).some((s) => tagWords.has(s));
    const titleHit = qt.filter(inTitle).length;
    const hits = qt.filter((t) => inTitle(t) || inTags(t)).length;
    if (qt.length && hits === 0) continue;
    const weak = core.filter(inTitle).length < need;
    if (weak && (scope === "global" || extra.length >= 250)) continue;
    if (weak && core.length && !core.some((t) => syn(t).some((w) => `${title} ${(j.tags || []).join(" ")} ${j.snippet || ""}`.toLowerCase().includes(w)))) continue; // a related role must still mention the field (e.g. "bank")
    if (weak) scope = "related";
    const dupe = `${title}|${j.company || ""}|${loc}`.toLowerCase();
    if (seen.has(dupe)) continue;
    // 4. skill match, only for what is left
    const matched = matchSkills(`${title} ${(j.tags || []).join(" ")} ${j.snippet || ""}`);
    const hasText = !!(j.snippet || j.tags?.length);
    const rel = qt.length ? (titleHit * 3 + (hits - titleHit)) / (qt.length * 3) : 0;
    // Feeds without a description cannot be skill-checked yet: use a neutral skill part instead of penalising them (the detail view and fit check read the full text).
    const skillPart = !skills.length ? 0.3 : hasText ? Math.min(1, matched.length / Math.max(4, skills.length * 0.5)) : 0.45;
    const match = Math.min(99, Math.round(100 * (0.6 * Math.min(1, rel) + 0.4 * skillPart)));
    if (match < 15) continue;
    seen.add(dupe);
    const row: Scored = { ...j, title, company: String(j.company || "").trim(), location: loc, tags: j.tags || [], snippet: j.snippet || "", match, matched: matched.slice(0, 6), scope };
    (scope === "local" || scope === "remote" ? unique : extra).push(row);
  }
  const counts = new Map<string, number>();
  const known = CITIES[cc] || [];
  for (const j of unique) {
    if (geo && !inCountry(j.location, cc)) continue;
    const city = cityOf(j.location, cc, known);
    if (city) counts.set(city, (counts.get(city) || 0) + 1);
  }
  const cities = [...counts.entries()].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count).slice(0, 16);
  return { unique, extra, sources: [...new Set([...unique, ...extra].map((j) => j.source))].slice(0, 40), failed: failed.slice(0, 8), cities };
}

const FILL_TO = 15;
export async function searchJobs(env: Env, o: SearchOpts): Promise<{ jobs: Job[]; sources: string[]; failed: string[]; cities: { name: string; count: number }[]; total: number; local: number; widened: boolean }> {
  const q = o.q.trim().slice(0, 80);
  const cc = (o.country || "").toUpperCase();
  const skills = (o.skills || []).slice(0, 40);
  const base = await memo(`base:${q.toLowerCase()}|${cc}|${skills.join("|").toLowerCase()}`, () => baseSearch(env, q, cc, skills), 10 * 60_000);

  const cutoff = o.days ? Date.now() - o.days * 86400_000 : 0;
  const where = (o.location || "").trim();
  const out = base.unique.filter((j) => (!cutoff || !j.posted || new Date(j.posted).getTime() >= cutoff) && (!o.source || j.source === o.source)
    && (o.remote === "only" ? j.remote : o.remote === "no" ? !j.remote || inCountry(j.location, cc) : true)
    && (!where || cityMatch(j.location, where) || (COUNTRY_WORDS[cc] && where.toLowerCase() === (cc === "IN" ? "india" : "") && inCountry(j.location, cc))));
  out.sort((a, b) => b.match - a.match || (new Date(b.posted).getTime() || 0) - (new Date(a.posted).getTime() || 0));
  const local = out.length;
  // Few roles in this country: add close title matches, then the newest matching roles elsewhere, so every country shows something useful.
  // Not when the user picked a city, because then they asked for that place only.
  let widened = false;
  if (out.length < FILL_TO && !where) {
    const recent = (a: Scored, b: Scored) => (new Date(b.posted).getTime() || 0) - (new Date(a.posted).getTime() || 0);
    const ok = (j: Scored) => (!cutoff || !j.posted || new Date(j.posted).getTime() >= cutoff) && (!o.source || j.source === o.source) && (o.remote !== "only" || j.remote);
    const related = base.extra.filter((j) => j.scope === "related" && ok(j)).sort((a, b) => b.match - a.match || recent(a, b));
    const global = base.extra.filter((j) => j.scope === "global" && ok(j)).sort((a, b) => recent(a, b) || b.match - a.match);
    const add = [...related, ...global].slice(0, Math.max(0, 40 - out.length));
    widened = add.length > 0;
    out.push(...add);
  }
  const jobs = out.slice(0, 200);
  remember(jobs);
  return { jobs: jobs.map(({ description, ...j }) => j as Job), sources: base.sources, failed: base.failed, cities: base.cities, total: out.length, local, widened };
}

/* ------------------------------------------------------------------ details */
const SKILL_WORDS = ["Python", "Java", "JavaScript", "TypeScript", "Node.js", "React", "Angular", "Vue", "C#", ".NET", "C++", "Go", "Golang", "Rust", "Kotlin", "Swift", "PHP", "Ruby", "Scala", "SQL", "NoSQL", "MongoDB", "PostgreSQL", "MySQL", "Redis", "Kafka", "Spark", "Hadoop", "AWS", "Azure", "GCP", "Docker", "Kubernetes", "Terraform", "Jenkins", "CI/CD", "Git", "Linux", "REST", "GraphQL", "Microservices", "Selenium", "Playwright", "Cypress", "Appium", "Pytest", "JUnit", "TestNG", "Postman", "JMeter", "Cucumber", "BDD", "Jira", "Agile", "Scrum", "Machine Learning", "Deep Learning", "NLP", "LLM", "Generative AI", "TensorFlow", "PyTorch", "Pandas", "Tableau", "Power BI", "Excel", "Salesforce", "SAP", "Figma", "Android", "iOS", "Flutter", "Automation", "Test Automation", "API Testing", "Performance Testing", "Manual Testing", "Regression", "Security", "DevOps", "SRE", "Networking", "Communication", "Leadership", "Product Management", "Data Analysis", "ETL", "Airflow", "Snowflake", "Databricks", "Elasticsearch", "RabbitMQ", "OAuth", "Embedded", "RTOS", "Verilog"];
const MONEY = /(?:₹|Rs\.?|INR|\$|USD|€|EUR|£|GBP|AED|SGD|AUD|CAD)\s?\d[\d,.]*\s?(?:k|K|m|M|lakhs?|lpa|LPA|crores?|cr)?(?:\s?(?:-|–|—|to)\s?(?:₹|Rs\.?|INR|\$|USD|€|EUR|£|GBP|AED|SGD|AUD|CAD)?\s?\d[\d,.]*\s?(?:k|K|m|M|lakhs?|lpa|LPA|crores?|cr)?)?(?:\s?(?:per|\/|a)\s?(?:year|yr|annum|month|hour|hr))?|\d[\d.]*\s?(?:-|–|to)\s?\d[\d.]*\s?(?:LPA|lpa|lakhs?)/;
export function highlights(text: string, salary: string, tags: string[], title: string, resumeSkills: string[] = []) {
  const body = `${title}\n${text}`;
  const found = SKILL_WORDS.filter((s) => skillPresent(s, body));
  const exp = body.match(/(\d{1,2})\s*\+?\s*(?:-|–|to)?\s*(\d{1,2})?\s*\+?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:relevant\s+|professional\s+|hands[- ]on\s+)?(?:experience|exp)?/i);
  const money = salary || (body.match(MONEY)?.[0] || "").trim();
  const type = (body.match(/\b(full[- ]time|part[- ]time|contract(?:or)?|internship|intern|freelance|permanent|temporary)\b/i)?.[1] || (tags.find((t) => /time|contract|intern/i.test(t)) ?? "")).replace(/^\w/, (c) => c.toUpperCase());
  const edu = body.match(/\b(bachelor'?s?|b\.\s?tech|btech|b\.e\.|m\.\s?tech|mtech|master'?s?|mba|ph\.?d|diploma)\b[^.\n]{0,50}/i)?.[0] || "";
  const have = resumeSkills.filter((s) => skillPresent(s, body));
  return { salary: money.slice(0, 70), experience: exp ? `${exp[1]}${exp[2] ? "–" + exp[2] : "+"} years` : "", skills: found.slice(0, 14), employment: type, education: flat(edu).slice(0, 80), you_have: have.slice(0, 10), missing: found.filter((s) => !resumeSkills.some((r) => r.toLowerCase() === s.toLowerCase())).slice(0, 8) };
}

export async function jobDetail(id: string, resumeSkills: string[]): Promise<{ job: Omit<Job, "url">; description: string; highlights: ReturnType<typeof highlights> } | null> {
  const j = findJob(id);
  if (!j) return null;
  let text = j.description || "";
  let salary = j.salary;
  if (!text) {
    const [t, slug, ref] = id.split(":");
    try {
      if (t === "gh") {
        const d = await memo(`ghd:${id}`, () => get(`https://boards-api.greenhouse.io/v1/boards/${slug}/jobs/${ref}?pay_transparency=true`, 9000), 30 * 60_000);
        text = toText(d.content || "");
        const pr = (d.pay_input_ranges || [])[0];
        if (pr && !salary) salary = `${pr.currency_type || ""} ${Math.round(pr.min_cents / 100).toLocaleString("en-US")} – ${Math.round(pr.max_cents / 100).toLocaleString("en-US")}`.trim();
      } else if (t === "sr") {
        const d = await memo(`srd:${id}`, () => get(`https://api.smartrecruiters.com/v1/companies/${slug}/postings/${ref}`, 9000), 30 * 60_000);
        const s = d.jobAd?.sections || {};
        text = ["jobDescription", "qualifications", "additionalInformation"].map((k) => toText(s[k]?.text || "")).filter(Boolean).join("\n\n");
      }
    } catch { /* fall back to the snippet below */ }
  }
  text = (text || j.snippet || "").trim().slice(0, 7000);
  const { description: _d, url: _u, ...rest } = j;
  return { job: { ...rest, salary }, description: text, highlights: highlights(text, salary, j.tags, j.title, resumeSkills) };
}
