import { beforeEach, describe, expect, it, vi } from "vitest";
import { PDFDocument, StandardFonts } from "pdf-lib";
import { handle, resetLimits } from "../src/index";
import { MemoryBackend, mutate } from "../src/store";
import { signToken, startUser } from "../src/accounts";
import { hmacHex } from "../src/razorpay";
import { buildChanges, enforceNaukriLimits, applyChanges, cleanStructured } from "../src/services";
import { cleanBullets } from "../src/improve";
import { resumeDocx, resumePdf } from "../src/docs";
import { buildParsed, docxText, pdfText } from "../src/parse";
import { scoreResume, skillMatcher, skillPresent } from "../src/ats";
import { Env } from "../src/types";

const env: Env = {
  AUTH_SECRET: "test-secret-test-secret-test-secret", ADMIN_PASSWORD: "Admin-Pass-123", TEST_ACCOUNT_PASSWORD: "Test-Pass-123", NVIDIA_API_KEY: "nv", RAZORPAY_KEY_ID: "rzp_test_x", RAZORPAY_KEY_SECRET: "secret123",
  RAZORPAY_WEBHOOK_SECRET: "whsec", GITHUB_DB_TOKEN: "x", GITHUB_DB_REPO: "a/b", ADMIN_EMAILS: "boss@example.com", TEST_ACCOUNT_EMAIL: "boss@example.com",
};
const people: Record<string, { id: string; email: string }> = {
  alice: { id: "u-alice", email: "alice@example.com" }, bob: { id: "u-bob", email: "bob@example.com" }, boss: { id: "u-boss", email: "boss@example.com" },
};
let backend: MemoryBackend;
const tokens: Record<string, string> = {};
/** Every user folder and the shared folder merged into one object, so tests can look at (and adjust) the data. Records are the real objects. */
const store = {
  get db(): any {
    const out: any = {};
    for (const s of backend.stores.values()) for (const [k, v] of Object.entries<any>(s.db as any)) {
      if (Array.isArray(v)) out[k] = [...(out[k] || []), ...v];
      else if (v && typeof v === "object") out[k] = Object.assign(out[k] || {}, v);
    }
    return out;
  },
};
let rzPayments: Record<string, any>;
let aiReply: (prompt: string) => any;
let failChatModel = false;
let streamParts = ["Use the ", "STAR method."];

beforeEach(async () => {
  resetLimits();
  backend = new MemoryBackend();
  for (const [name, p] of Object.entries(people)) { // sign-up is tested on its own below; here the people simply have accounts
    const u = { ...startUser(env, p.email, name), id: p.id };
    await mutate(backend.user(p.id), "seed", (db) => { db.users[p.id] = u; db.creds[p.id] = { pw: "x", recovery: "x", valid_after: 0, fails: 0, locked_until: 0, updated_at: "" }; }, ["users"]);
    await mutate(backend.global, "seed", (db) => { db.directory[p.id] = { id: p.id, email: p.email, name, created_at: u.created_at, tier: 0, plan: "free" }; }, ["directory"]);
    tokens[name] = await signToken(env, { id: p.id, email: p.email, name });
  }
  rzPayments = {};
  failChatModel = false;
  streamParts = ["Use the ", "STAR method."];
  aiReply = (p) => {
    if (p.includes("Rewrite these resume lines")) return { lines: ["Built automated regression suites using Playwright"] };
    if (p.includes("Write ONE professional summary")) return { text: "QA engineer with Python and Playwright experience building reliable automated test suites." };
    if (p.includes("Extract the hiring requirements")) return { title: "QA Engineer", required_skills: ["Playwright", "Python"], preferred_skills: ["Docker"], tools: [] };
    if (p.includes("A scoring engine")) return { strengths: ["clear"], issues: [], recommendations: [1, 2, 3, 4, 5].map((i) => ({ area: "a" + i, severity: "high", issue: "i", why: "w", how: "h", suggested_wording: "s" })), keyword_suggestions: [] };
    if (p.includes("Compare the resume")) return { experience_alignment: "ok", relevant_projects: [], gaps: [], suggestions: [] };
    if (p.includes("Write Naukri")) return { resume_headline: "H".repeat(300), profile_summary: "S. ".repeat(600), key_skills: ["Python", "Python", "QA"], project_descriptions: [{ name: "p", role_description: "R".repeat(400) }] };
    if (p.includes("Rewrite the summary")) return { summary: "Delivered 99% faster pipelines", experience: [{ index: 0, bullets: ["Built Playwright suites"] }], skills_order: ["Python", "Rust"], questions: ["Which CI?"] };
    if (p.includes("Extract the resume")) return { name: "Alice", experience: [{ company: "Acme", title: "QA", bullets: ["Wrote tests"] }], skills: [{ group: "S", items: ["Python", "Playwright"] }] };
    return {};
  };
  vi.stubGlobal("fetch", vi.fn(async (input: any, init: any = {}) => {
    const url = String(input);
    if (url.includes("/chat/completions")) {
      const req = JSON.parse(init.body);
      if (req.stream) { // server-sent events, like the real API
        if (failChatModel && String(req.model).includes("lightning")) return new Response("{}", { status: 404 });
        const ev = (o: unknown) => `data: ${JSON.stringify(o)}\n\n`;
        const body = streamParts.map((t) => ev({ choices: [{ delta: { content: t } }] })).join("") + ev({ choices: [], usage: { prompt_tokens: 50, completion_tokens: 30, total_tokens: 80 } }) + "data: [DONE]\n\n";
        return new Response(body, { headers: { "content-type": "text/event-stream" } });
      }
      const prompt = req.messages[1].content;
      return Response.json({ choices: [{ message: { content: JSON.stringify(aiReply(prompt)) } }], usage: { prompt_tokens: 60, completion_tokens: 40, total_tokens: 100 } });
    }
    if (url === "https://api.razorpay.com/v1/orders") {
      const b = JSON.parse(init.body);
      return Response.json({ id: "order_" + Math.random().toString(36).slice(2, 10), amount: b.amount, currency: b.currency });
    }
    if (url.startsWith("https://remotive.com/api/remote-jobs")) return Response.json({ jobs: [
      { id: 1, title: "QA Automation Engineer", company_name: "Acme", url: "https://jobs.test/1", candidate_required_location: "Worldwide", publication_date: new Date().toISOString(), tags: ["python", "playwright"], description: "<p>Python and Playwright automation</p>" },
      { id: 2, title: "Chef", company_name: "Food", url: "https://jobs.test/2", candidate_required_location: "Remote", publication_date: new Date().toISOString(), tags: [], description: "cooking" }] });
    if (url.startsWith("https://api.lever.co/v0/postings/paytm")) return Response.json([
      { id: "x1", text: "QA Automation Engineer", categories: { location: "Chennai, India" }, hostedUrl: "https://jobs.test/l1", createdAt: Date.now(), descriptionPlain: "Python and Selenium automation. Salary Rs 12-18 LPA. 3-5 years of experience required." },
      { id: "x2", text: "QA Automation Engineer", categories: { location: "Zurich, Switzerland" }, hostedUrl: "https://jobs.test/l2", createdAt: Date.now(), descriptionPlain: "Python automation in Zurich." },
      { id: "x3", text: "QA Automation Engineer", categories: { location: "Remote - Colombia" }, workplaceType: "remote", hostedUrl: "https://jobs.test/l3", createdAt: Date.now(), descriptionPlain: "Python automation, Colombia only." }]);
    if (url.includes("arbeitnow.com") || url.includes("remoteok.com")) return new Response("down", { status: 500 });
    const m = url.match(/razorpay\.com\/v1\/payments\/(\w+)(\/capture)?$/);
    if (m) {
      const p = rzPayments[m[1]];
      if (!p) return new Response("{}", { status: 400 });
      if (m[2]) p.status = "captured";
      return Response.json(p);
    }
    return new Response("nope", { status: 500 });
  }));
});

async function call(method: string, path: string, o: { as?: string; body?: unknown; form?: FormData; raw?: string; headers?: Record<string, string> } = {}) {
  const headers: Record<string, string> = { ...(o.headers || {}) };
  if (o.as) headers.authorization = `Bearer ${tokens[o.as] || o.as}`;
  let body: any = o.raw;
  if (o.body !== undefined) { body = JSON.stringify(o.body); headers["content-type"] = "application/json"; }
  if (o.form) body = o.form;
  const res = await handle(new Request("https://app.test" + path, { method, headers, body }), env, backend);
  return { status: res.status, data: await res.json().catch(() => null) as any };
}

async function pdfBytes(lines: string[]) {
  const doc = await PDFDocument.create();
  const font = await doc.embedFont(StandardFonts.Helvetica);
  const page = doc.addPage([595, 842]);
  lines.forEach((l, i) => page.drawText(l, { x: 40, y: 800 - i * 16, size: 11, font }));
  return await doc.save();
}
const RESUME = ["Alice Tester", "alice@example.com  +91 98765 43210", "Summary", "QA engineer with Python and Playwright experience building reliable automated test suites for web products and APIs.",
  "Experience", "QA Engineer, Acme  Jan 2021 - Present", "- Wrote Playwright tests for checkout flows", "- Automated regression with Python", "Education", "B.E. Computer Science 2016 - 2020", "Skills", "Python, Playwright, Selenium, SQL, Git, Docker, REST APIs, CI"];

async function upload(as: string) {
  const form = new FormData();
  form.append("file", new File([await pdfBytes(RESUME) as BlobPart], "alice.pdf", { type: "application/pdf" }));
  return call("POST", "/api/resumes", { as, form });
}
const grant = (id: string, tier: number, balance: number) => { store.db.users[id].tier = tier; store.db.users[id].balance = balance; store.db.users[id].expires_at = new Date(Date.now() + 86400_000).toISOString(); };

describe("auth", () => {
  it("rejects missing, invalid and tampered sessions", async () => {
    expect((await call("GET", "/api/me")).status).toBe(401);
    expect((await call("GET", "/api/me", { as: "nobody" })).status).toBe(401);
    const [h, b, sig] = tokens.alice.split(".");
    expect((await call("GET", "/api/me", { as: `${h}.${b}.${sig.slice(0, -2)}xx` })).status).toBe(401);
    const forged = Buffer.from(JSON.stringify({ sub: "u-boss", email: people.boss.email, name: "x", iat: 1, exp: 9999999999 })).toString("base64url");
    expect((await call("GET", "/api/me", { as: `${h}.${forged}.${sig}` })).status).toBe(401); // a changed payload no longer matches the signature
    expect((await call("GET", "/api/me", { as: await signToken(env, { id: "u-ghost", email: "ghost@example.test", name: "g" }) })).status).toBe(401); // valid token, no such account
  });
  it("creates the account on first call with 2 free ATS checks", async () => {
    const r = await call("GET", "/api/me", { as: "alice" });
    expect(r.data).toMatchObject({ email: "alice@example.com", plan: "free", credits: 0, free_ats_remaining: 2, is_admin: false });
  });
});

describe("uploads", () => {
  it("parses a real PDF and lists it only for its owner", async () => {
    const up = await upload("alice");
    expect(up.status).toBe(200);
    expect(up.data.sections).toContain("experience");
    expect((await call("GET", "/api/resumes", { as: "alice" })).data).toHaveLength(1);
    expect((await call("GET", "/api/resumes", { as: "bob" })).data).toHaveLength(0);
  });
  it("blocks IDOR: another user's resume looks like it does not exist", async () => {
    const up = await upload("alice");
    await call("GET", "/api/me", { as: "bob" });
    const r = await call("GET", `/api/resumes/${up.data.id}`, { as: "bob" });
    expect(r.status).toBe(404);
    expect((await call("DELETE", `/api/resumes/${up.data.id}`, { as: "bob" })).status).toBe(404);
  });
  it("rejects fake and active-content files", async () => {
    const f1 = new FormData(); f1.append("file", new File(["MZ not a pdf"], "evil.pdf", { type: "application/pdf" }));
    expect((await call("POST", "/api/resumes", { as: "alice", form: f1 })).data.error.code).toBe("unsupported_file");
  });
  it("reads PDFs that carry link/script actions instead of rejecting them", async () => {
    const base = await pdfBytes(RESUME);
    const tail = new TextEncoder().encode("\n% /JavaScript (app.alert(1))\n/OpenAction /AA\n");
    const bytes = new Uint8Array(base.length + tail.length); bytes.set(base); bytes.set(tail, base.length);
    const f = new FormData(); f.append("file", new File([bytes as BlobPart], "export.pdf", { type: "application/pdf" }));
    const r = await call("POST", "/api/resumes", { as: "alice", form: f });
    expect(r.status).toBe(200);
    expect(r.data.sections).toContain("experience");
  });
});

describe("ATS jobs and credits", () => {
  it("free users get exactly 2 basic analyses, then are asked to upgrade", async () => {
    const up = await upload("alice");
    for (let i = 0; i < 2; i++) {
      const j = await call("POST", "/api/jobs/ats", { as: "alice", body: { resume_id: up.data.id } });
      expect(j.data.status).toBe("done");
      const a = await call("GET", `/api/analyses/${j.data.result.analysis_id}`, { as: "alice" });
      expect(a.data.score).toBeGreaterThan(30);
      expect(a.data.advice.recommendations).toHaveLength(4);
    }
    // after the 2 AI-reviewed checks the score is still free, rule-based and instant (no AI, no charge)
    const third = await call("POST", "/api/jobs/ats", { as: "alice", body: { resume_id: up.data.id } });
    expect(third.status).toBe(200);
    expect(third.data.result.ai).toBe(false);
    const a3 = await call("GET", `/api/analyses/${third.data.result.analysis_id}`, { as: "alice" });
    expect(a3.data.score).toBeGreaterThan(30);
    expect(a3.data.advice.recommendations.length).toBeGreaterThan(0);
  });
  it("streams real progress events and a final result", async () => {
    const up = await upload("alice");
    const res = await handle(new Request("https://app.test/api/jobs/ats?stream=1", { method: "POST", headers: { authorization: `Bearer ${tokens.alice}`, "content-type": "application/json" }, body: JSON.stringify({ resume_id: up.data.id }) }), env, backend);
    const events = (await res.text()).trim().split("\n").map((l) => JSON.parse(l));
    const pcts = events.filter((e) => e.type === "progress").map((e) => e.pct);
    expect(pcts.length).toBeGreaterThan(4);
    expect([...pcts].sort((a, b) => a - b)).toEqual(pcts);
    expect(events.at(-1)).toMatchObject({ type: "done", job: { status: "done" } });
  });
  it("job-description scoring needs a paid plan and charges one credit", async () => {
    const up = await upload("alice");
    expect((await call("POST", "/api/jobs/ats", { as: "alice", body: { resume_id: up.data.id, job_description: "Need Playwright and Python" } })).data.error.code).toBe("upgrade_required");
    grant("u-alice", 1, 3);
    const j = await call("POST", "/api/jobs/ats", { as: "alice", body: { resume_id: up.data.id, job_description: "Need Playwright and Python" } });
    expect(j.status).toBe(200);
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(2);
  });
  it("restores the credit when the AI fails", async () => {
    const up = await upload("alice");
    grant("u-alice", 1, 3);
    aiReply = () => { throw new Error("boom"); };
    vi.stubGlobal("fetch", vi.fn(async () => new Response("err", { status: 500 })));
    const j = await call("POST", "/api/jobs/ats", { as: "alice", body: { resume_id: up.data.id } });
    expect(j.status).toBe(200); // the rule-based score and tips are still delivered
    expect(j.data.result.ai).toBe(false);
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(3); // and nothing is charged
  });
  it("job matching scores from real skill evidence", async () => {
    const up = await upload("alice");
    grant("u-alice", 1, 2);
    const j = await call("POST", "/api/jobs/match", { as: "alice", body: { resume_id: up.data.id, job_description: "We need Playwright, Python and Docker experience for QA.", job_title: "QA" } });
    const m = await call("GET", `/api/matches/${j.data.result.match_id}`, { as: "alice" });
    expect(m.data.result.existing_skills).toEqual(expect.arrayContaining(["Playwright", "Python"]));
    expect(m.data.score).toBeGreaterThan(50);
  });
});

describe("truthful optimizer", () => {
  const original: any = { name: "A", headline: "", contact: { email: "", phone: "", location: "", links: [] }, summary: "I test things", experience: [{ company: "Acme", title: "QA", location: "", start: "", end: "", bullets: ["Wrote tests"] }], education: [], skills: [{ group: "S", items: ["Python"] }], projects: [], certifications: [], achievements: [], languages: [] };
  it("drops invented numbers and unknown skills", () => {
    const r = buildChanges(original, { summary: "Cut runtime by 87%", experience: [{ index: 0, bullets: ["Built suites"] }], skills_order: ["Python", "Rust"] }, []);
    expect(r.changes.find((c: any) => c.id === "summary")).toBeUndefined();
    expect(r.dropped_unverified.length).toBe(1);
    expect(r.optimized.skills[0].items).toEqual(["Python"]);
    expect(r.changes.find((c: any) => c.id === "exp-0")).toBeDefined();
  });
  it("applies only accepted changes and never adds skills", () => {
    const r = buildChanges(original, { summary: "Clear summary", experience: [{ index: 0, bullets: ["Built suites"] }] }, []);
    const out = applyChanges(original, r.changes, ["exp-0"], {});
    expect(out.summary).toBe("I test things");
    expect(out.experience[0].bullets).toEqual(["Built suites"]);
    const sk = applyChanges(original, [{ id: "skills", optimized: "Python, Rust" }], ["skills"], {});
    expect(sk.skills[0].items).toEqual(["Python"]);
  });
  it("end-to-end optimize needs Professional and makes a reviewable draft", async () => {
    const up = await upload("alice");
    grant("u-alice", 1, 2);
    expect((await call("POST", "/api/jobs/optimize", { as: "alice", body: { resume_id: up.data.id } })).data.error.code).toBe("upgrade_required");
    grant("u-alice", 2, 2);
    const j = await call("POST", "/api/jobs/optimize", { as: "alice", body: { resume_id: up.data.id } });
    const v = await call("GET", `/api/versions/${j.data.result.version_id}`, { as: "alice" });
    expect(v.data.review.changes.some((c: any) => c.id === "summary")).toBe(false);
    expect(v.data.review.questions).toContain("Which CI?");
  });
});

describe("naukri", () => {
  it("enforces character limits in code", () => {
    const out = enforceNaukriLimits({ resume_headline: "x ".repeat(200), profile_summary: "word ".repeat(500), key_skills: ["a", "a", "b"], project_descriptions: [{ role_description: "y ".repeat(300) }] }, { headline: 120, summary: 1000, role_desc: 250, key_skills: 30 });
    expect(out.resume_headline.length).toBeLessThanOrEqual(120);
    expect(out.profile_summary.length).toBeLessThanOrEqual(1000);
    expect(out.key_skills).toEqual(["a", "b"]);
    expect(out.project_descriptions[0].role_description.length).toBeLessThan(250);
  });
});

describe("documents", () => {
  it("builds a draft and exports a real PDF and DOCX by plan", async () => {
    await call("GET", "/api/me", { as: "alice" });
    const d = await call("POST", "/api/versions", { as: "alice", body: { title: "T", template: "classic_ats", content: { name: "Alice", summary: "Hello", experience: [{ title: "QA", company: "Acme", bullets: ["Did a thing"] }] } } });
    expect(d.status).toBe(200);
    expect((await call("POST", "/api/documents", { as: "alice", body: { version_id: d.data.id, format: "docx" } })).data.error.code).toBe("upgrade_required");
    grant("u-alice", 2, 5);
    const pdf = await call("POST", "/api/documents", { as: "alice", body: { version_id: d.data.id, format: "pdf" } });
    expect(pdf.data.url.startsWith("data:application/pdf;base64,JVBER")).toBe(true);
    const docx = await call("POST", "/api/documents", { as: "alice", body: { version_id: d.data.id, format: "docx" } });
    expect(docx.data.url.startsWith("data:application/vnd.openxmlformats")).toBe(true);
  });
});

describe("payments", () => {
  async function order(as: string, plan = "professional") {
    await call("GET", "/api/me", { as });
    return (await call("POST", "/api/create-order", { as, body: { plan_id: plan } })).data;
  }
  const sign = (o: string, p: string) => hmacHex(env.RAZORPAY_KEY_SECRET, `${o}|${p}`);

  it("prices come from the server, not the client", async () => {
    await call("GET", "/api/me", { as: "alice" });
    const o = await call("POST", "/api/create-order", { as: "alice", body: { plan_id: "professional", amount: 100 } });
    expect(o.data.amount).toBe(14900);
    expect(o.data.key_id).toBe("rzp_test_x");
    expect(JSON.stringify(o.data)).not.toContain("secret123");
    expect((await call("POST", "/api/create-order", { as: "alice", body: { plan_id: "free" } })).status).toBe(400);
  });

  it("grants credits without payment only to the configured test account", async () => {
    const g = await call("POST", "/api/create-order", { as: "boss", body: { plan_id: "professional" } });
    expect(g.data).toMatchObject({ test_mode: true, status: "paid", credits: 20 });
    expect((await call("GET", "/api/me", { as: "boss" })).data).toMatchObject({ credits: 20, test_account: true });
    const other = await call("GET", "/api/me", { as: "bob" });
    expect(other.data.test_account).toBe(false);
    expect(other.data.credits).toBe(0);
  });
  it("rejects bad signatures and missing fields without granting", async () => {
    const o = await order("alice");
    rzPayments.pay_1 = { id: "pay_1", order_id: o.order_id, amount: o.amount, currency: "INR", status: "captured" };
    expect((await call("POST", "/api/verify-payment", { as: "alice", body: { razorpay_order_id: o.order_id, razorpay_payment_id: "pay_1", razorpay_signature: "bad" } })).data.error.code).toBe("bad_signature");
    expect((await call("POST", "/api/verify-payment", { as: "alice", body: { razorpay_order_id: o.order_id } })).data.error.code).toBe("missing_fields");
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(0);
  });
  it("grants credits once for a verified payment, even if confirmed twice", async () => {
    const o = await order("alice");
    rzPayments.pay_2 = { id: "pay_2", order_id: o.order_id, amount: o.amount, currency: "INR", status: "captured", method: "card" };
    const body = { razorpay_order_id: o.order_id, razorpay_payment_id: "pay_2", razorpay_signature: await sign(o.order_id, "pay_2") };
    expect((await call("POST", "/api/verify-payment", { as: "alice", body })).data).toMatchObject({ status: "paid", granted: true });
    expect((await call("POST", "/api/payments/confirm", { as: "alice", body })).data.granted).toBe(false);
    const me = (await call("GET", "/api/me", { as: "alice" })).data;
    expect(me).toMatchObject({ credits: 20, plan: "professional" });
  });
  it("captures authorized payments and rejects amount tampering and foreign orders", async () => {
    const o = await order("alice");
    rzPayments.pay_3 = { id: "pay_3", order_id: o.order_id, amount: o.amount, currency: "INR", status: "authorized" };
    const sig = await sign(o.order_id, "pay_3");
    expect((await call("POST", "/api/verify-payment", { as: "bob", body: { razorpay_order_id: o.order_id, razorpay_payment_id: "pay_3", razorpay_signature: sig } })).status).toBe(404);
    expect((await call("POST", "/api/verify-payment", { as: "alice", body: { razorpay_order_id: o.order_id, razorpay_payment_id: "pay_3", razorpay_signature: sig } })).data.granted).toBe(true);
    const o2 = await order("alice", "starter");
    rzPayments.pay_4 = { id: "pay_4", order_id: o2.order_id, amount: 100, currency: "INR", status: "captured" };
    expect((await call("POST", "/api/verify-payment", { as: "alice", body: { razorpay_order_id: o2.order_id, razorpay_payment_id: "pay_4", razorpay_signature: await sign(o2.order_id, "pay_4") } })).data.error.code).toBe("payment_mismatch");
  });
  it("webhooks need a valid signature, are idempotent, and refunds take credits back", async () => {
    const o = await order("alice", "starter");
    const ev = JSON.stringify({ event: "payment.captured", payload: { payment: { entity: { id: "pay_w", order_id: o.order_id, amount: o.amount, currency: "INR", status: "captured", notes: { user_id: "u-alice" } } } } }); // Razorpay sends the notes we set on the order
    expect((await call("POST", "/api/payments/webhook", { raw: ev, headers: { "x-razorpay-signature": "bad" } })).status).toBe(400);
    const hdr = { "x-razorpay-signature": await hmacHex("whsec", ev), "x-razorpay-event-id": "evt1" };
    expect((await call("POST", "/api/payments/webhook", { raw: ev, headers: hdr })).data.ok).toBe(true);
    expect((await call("POST", "/api/payments/webhook", { raw: ev, headers: hdr })).data.duplicate).toBe(true);
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(5);
    const rf = JSON.stringify({ event: "refund.processed", payload: { payment: { entity: { id: "pay_w", notes: { user_id: "u-alice" } } }, refund: { entity: { payment_id: "pay_w", amount: o.amount } } } });
    await call("POST", "/api/payments/webhook", { raw: rf, headers: { "x-razorpay-signature": await hmacHex("whsec", rf), "x-razorpay-event-id": "evt2" } });
    expect((await call("GET", "/api/me", { as: "alice" })).data).toMatchObject({ credits: 0, plan: "free" });
  });
});

describe("admin", () => {
  it("is limited to ADMIN_EMAILS and can delete data, which is audited", async () => {
    const up = await upload("alice");
    await call("GET", "/api/me", { as: "boss" });
    expect((await call("GET", "/api/admin/data", { as: "alice" })).status).toBe(403);
    const data = await call("GET", "/api/admin/data", { as: "boss" });
    expect(data.data.users.find((u: any) => u.id === "u-alice")).toMatchObject({ id: "u-alice", plan: "free" });
    expect(JSON.stringify(data.data)).not.toContain("pbkdf2");
    expect((await call("DELETE", `/api/admin/records/resumes/${up.data.id}?user=u-alice`, { as: "boss" })).data.deleted).toBe(true);
    expect(Object.keys(store.db.resumes)).toHaveLength(0);
    expect((await call("DELETE", "/api/admin/users/u-alice", { as: "boss" })).data.deleted).toBe(true);
    expect(store.db.users["u-alice"]).toBeUndefined();
    expect(store.db.audit.map((a: any) => a.action)).toEqual(["delete_record", "delete_user"]);
  });
});

describe("customer feedback", () => {
  it("anyone can send it, but only admins can read, update or delete it", async () => {
    expect((await call("POST", "/api/feedback", { as: "alice", body: { type: "issue", message: "short" } })).status).toBe(400);
    const sent = await call("POST", "/api/feedback", { as: "alice", body: { type: "issue", message: "The PDF download cuts off my LinkedIn link.", rating: 4, page: "improver" } });
    expect(sent.data.sent).toBe(true);
    await call("POST", "/api/feedback", { as: "bob", body: { type: "suggestion", message: "Please add a dark PDF template option." } });
    expect((await call("GET", "/api/admin/feedback", { as: "alice" })).status).toBe(403);
    expect((await call("GET", "/api/admin/feedback", { as: "bob" })).status).toBe(403);
    const mine = await call("GET", "/api/feedback/mine", { as: "alice" });
    expect(mine.data.map((f: any) => f.message)).toEqual(["The PDF download cuts off my LinkedIn link."]); // never someone else's
    const all = await call("GET", "/api/admin/feedback", { as: "boss" });
    expect(all.data).toHaveLength(2);
    expect(all.data.find((f: any) => f.user_id === "u-alice")).toMatchObject({ email: people.alice.email, type: "issue", status: "new", rating: 4 });
    expect((await call("PATCH", `/api/admin/feedback/${sent.data.id}`, { as: "alice", body: { status: "resolved" } })).status).toBe(403);
    expect((await call("PATCH", `/api/admin/feedback/${sent.data.id}`, { as: "boss", body: { status: "resolved", admin_note: "Fixed" } })).data.status).toBe("resolved");
    expect((await call("DELETE", `/api/admin/feedback/${sent.data.id}`, { as: "bob" })).status).toBe(403);
    expect((await call("DELETE", `/api/admin/feedback/${sent.data.id}`, { as: "boss" })).data.deleted).toBe(true);
    expect(Object.keys(store.db.feedback)).toHaveLength(1);
  });
});

describe("upload check", () => {
  it("turns away files that are not resumes, with a clear message", async () => {
    const send = async (lines: string[], name = "file.pdf") => { const form = new FormData(); form.append("file", new File([await pdfBytes(lines) as BlobPart], name, { type: "application/pdf" })); return call("POST", "/api/resumes", { as: "alice", form }); };
    const cover = await send(["THE SILENT RIVER", "A Novel", "by Jane Author", "Bestselling author of The Long Night. A gripping story of love, loss and the courage to begin again."], "ebook-cover.pdf");
    expect(cover.status).toBe(400);
    expect(cover.data.error.code).toBe("not_a_resume");
    expect(cover.data.error.message).toContain("ebook-cover.pdf");
    const simple = await send(["Ravi Kumar", "ravi.kumar@example.com", "Sales executive with five years of field sales experience in FMCG distribution across Tamil Nadu."]);
    expect(simple.status).toBe(200); // a short but real resume still passes
  });
});

describe("PDF export", () => {
  it("keeps long contact links inside the page for every template", async () => {
    const { TEMPLATES } = await import("../src/templates");
    const link = "https://www.linkedin.com/in/" + "very-long-profile-name-".repeat(5) + "123456789";
    const r = cleanStructured({ name: "Karthik Ramasamy Venkatasubramanian", headline: "Senior QA Automation Engineer | Playwright | Python | API Testing | CI/CD", contact: { email: "karthik.qa@example.com", phone: "+91 98765 43210", location: "Chennai, Tamil Nadu, India", links: [link, "github.com/karthik-automation"] }, summary: "QA engineer.", experience: [], education: [], skills: [{ group: "S", items: ["Python"] }] });
    for (const t of Object.values<any>(TEMPLATES)) {
      const p = await pdfText(await resumePdf(r, t.id));
      expect(p.text.replace(/\s+/g, "")).toContain("very-long-profile-name-");
    }
  });
});

describe("account", () => {
  it("exports and deletes only the caller's data", async () => {
    await upload("alice"); await upload("bob");
    const ex = await call("GET", "/api/account/export", { as: "alice" });
    expect(ex.data.resumes).toHaveLength(1);
    await call("DELETE", "/api/account", { as: "alice" });
    expect(Object.values(store.db.resumes).every((r: any) => r.user_id === "u-bob")).toBe(true);
  });
});

describe("store", () => {
  it("retries on write conflicts without losing updates", async () => {
    await call("GET", "/api/me", { as: "alice" });
    await call("GET", "/api/me", { as: "bob" });
    await Promise.all([call("PATCH", "/api/me", { as: "alice", body: { full_name: "A1" } }), call("PATCH", "/api/me", { as: "bob", body: { full_name: "B1" } })]);
    expect(store.db.users["u-alice"].name).toBe("A1");
    expect(store.db.users["u-bob"].name).toBe("B1");
  });
});

describe("job radar", () => {
  it("shows ranked live jobs, keeps apply links locked, and meters unlocks", async () => {
    const r = await call("GET", "/api/radar/search?q=QA%20Automation%20Engineer&skills=Python,Playwright&country=IN", { as: "alice" });
    expect(r.status).toBe(200);
    expect(r.data.jobs.filter((j: any) => j.scope === "local" || j.scope === "remote").map((j: any) => j.location).sort()).toEqual(["Chennai, India", "Worldwide"]); // right country + remote roles open to it
    expect(r.data).toMatchObject({ local: 2, widened: true }); // few local roles: recent roles elsewhere are added after them, clearly marked
    expect(r.data.jobs.slice(0, 2).every((j: any) => j.scope !== "global")).toBe(true);
    expect(r.data.jobs.filter((j: any) => j.scope === "global").length).toBeGreaterThan(0);
    expect(r.data.jobs.every((j: any) => j.url === undefined)).toBe(true);
    expect(r.data.cities).toEqual([{ name: "Chennai", count: 1 }]);
    const chennai = await call("GET", "/api/radar/search?q=QA%20Automation%20Engineer&country=IN&location=chennai", { as: "alice" });
    expect(chennai.data.jobs.map((j: any) => j.location)).toEqual(["Chennai, India"]); // a city filter shows only that city
    const det = await call("GET", `/api/radar/job?id=${encodeURIComponent(chennai.data.jobs[0].id)}&q=QA%20Automation%20Engineer&country=IN&skills=Python`, { as: "alice" });
    expect(det.data.highlights).toMatchObject({ experience: "3–5 years", skills: expect.arrayContaining(["Python", "Selenium"]), you_have: ["Python"] });
    expect(det.data.highlights.salary).toMatch(/12/);
    expect(det.data.job.url).toBeUndefined();
    expect(r.data.failed.length).toBeGreaterThan(0); // sources being down never break search
    r.data.jobs.splice(0, r.data.jobs.length, ...r.data.jobs.filter((j: any) => j.title === "QA Automation Engineer" && j.source === "Remotive"));
    const id = r.data.jobs[0].id;
    const u1 = await call("POST", "/api/radar/unlock", { as: "alice", body: { id } });
    expect(u1.data).toMatchObject({ url: "https://jobs.test/1", free_applies: 4 });
    expect((await call("POST", "/api/radar/unlock", { as: "alice", body: { id } })).data.free_applies).toBe(4); // re-opening is free
    store.db.users["u-alice"].free_applies = 0;
    expect((await call("POST", "/api/radar/unlock", { as: "alice", body: { id: "nope" } })).status).toBe(404);
    const other = await call("GET", "/api/radar/search?q=QA%20Automation&country=IN", { as: "alice" });
    backend.stores.get("u/u-alice")!.db.ledger = backend.stores.get("u/u-alice")!.db.ledger.filter((l: any) => l.type !== "apply");
    expect((await call("POST", "/api/radar/unlock", { as: "alice", body: { id: other.data.jobs[0].id } })).data.error.code).toBe("insufficient_credits");
    grant("u-alice", 1, 2);
    const paid = await call("POST", "/api/radar/unlock", { as: "alice", body: { id: other.data.jobs[0].id } });
    expect(paid.data.free_applies).toBe(4); // 1 credit bought 5 applies, 1 used
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(1);
  });
});

describe("currencies", () => {
  it("prices orders in the visitor's currency from a server table", async () => {
    await call("GET", "/api/me", { as: "alice" });
    const usd = await call("POST", "/api/create-order", { as: "alice", body: { plan_id: "professional", currency: "USD", amount: 1 } });
    expect(usd.data).toMatchObject({ amount: 500, currency: "USD" });
    expect((await call("POST", "/api/create-order", { as: "alice", body: { plan_id: "professional", currency: "XYZ" } })).status).toBe(400);
    const plans = await call("GET", "/api/plans");
    expect(plans.data.plans.find((p: any) => p.id === "starter").prices).toMatchObject({ INR: 49, USD: 2 });
    expect((await call("PATCH", "/api/me", { as: "alice", body: { country: "ae" } })).data.country).toBe("AE");
  });
});

describe("builder AI", () => {
  it("gives free users a few assists, grounds improvements, and meters the draft for free", async () => {
    aiReply = () => ({ suggestions: ["Automated regression using Playwright", "Cut runtime by 90%"], notes: [] });
    const r = await call("POST", "/api/ai/suggest", { as: "alice", body: { kind: "improve", text: "Did regression with Playwright" } });
    expect(r.data.suggestions).toEqual(["Automated regression using Playwright"]); // the invented 90% is dropped
    expect((await call("GET", "/api/me", { as: "alice" })).data.free_ai).toBe(7);
    store.db.users["u-alice"].free_ai = 0;
    expect((await call("POST", "/api/ai/suggest", { as: "alice", body: { kind: "summary" } })).data.error.code).toBe("upgrade_required");
    const d = await call("POST", "/api/versions", { as: "alice", body: { title: "T", template: "classic_ats", content: { name: "Alice", summary: "QA engineer with Python experience building reliable automated test suites for web products.", experience: [{ title: "QA", company: "Acme", bullets: ["Automated 40 regression tests"] }] } } });
    const m = await call("POST", `/api/versions/${d.data.id}/ats`, { as: "alice", body: {} });
    expect(m.data.score).toBeGreaterThan(0);
    expect(m.data.tips.length).toBeGreaterThan(0);
  });
});

describe("resume improver", () => {
  it("builds a plan, applies free fixes instantly and charges for AI rewrites", async () => {
    const up = await upload("alice");
    const plan = await call("POST", "/api/improve/plan", { as: "alice", body: { resume_id: up.data.id } });
    expect(plan.status).toBe(200);
    const kinds = plan.data.suggestions.map((s: any) => s.kind);
    expect(kinds).toEqual(expect.arrayContaining(["section_order", "ai_summary", "ai_bullets"]));
    expect(plan.data.suggestions.find((s: any) => s.kind === "section_order").paid).toBe(false);
    expect(plan.data.suggestions.find((s: any) => s.kind === "ai_bullets")).toMatchObject({ locked: true });
    expect(plan.data.suggestions.find((s: any) => s.kind === "ai_bullets").why).toBeUndefined();
    expect(plan.data.suggestions.find((s: any) => s.kind === "section_order").detail.length).toBeGreaterThan(0);
    const base = plan.data.score;
    const order = plan.data.suggestions.find((s: any) => s.id === "section_order");
    const free = await call("POST", "/api/improve/apply", { as: "alice", body: { resume_id: up.data.id, id: "section_order" } });
    expect(free.data).toMatchObject({ charged: false });
    expect(free.data.content.section_order[0]).toBe("summary");
    // the points shown are the points measured: estimate == recorded gain == score change
    expect(free.data.last.gain).toBe(order.impact);
    expect(free.data.score).toBe(base + free.data.last.gain);
    const afterFree = free.data.score;
    const noCredit = await call("POST", "/api/improve/apply", { as: "alice", body: { resume_id: up.data.id, id: "ai_bullets_0" } });
    expect(noCredit.status).toBe(402);
    grant("u-alice", 1, 2);
    const paid = await call("POST", "/api/improve/apply", { as: "alice", body: { resume_id: up.data.id, id: "ai_bullets_0" } });
    expect(paid.data.status).toBe("done");
    expect(paid.data.result.content.experience[0].bullets[0]).toBe("Built automated regression suites using Playwright");
    expect(paid.data.result.score).toBe(afterFree + paid.data.result.last.gain);
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(1);
    // leaving and coming back keeps the work, the score and the applied list
    const again = await call("POST", "/api/improve/plan", { as: "alice", body: { resume_id: up.data.id } });
    expect(again.data.score).toBe(paid.data.result.score);
    expect(again.data.applied.map((x: any) => x.id)).toEqual(["section_order", "ai_bullets_0"]);
    expect(again.data.suggestions.some((s: any) => s.id === "section_order")).toBe(false);
    const undone = await call("POST", "/api/improve/undo", { as: "alice", body: { resume_id: up.data.id } });
    expect(undone.data.score).toBe(afterFree);
    expect((await call("POST", "/api/improve/plan", { as: "alice", body: { resume_id: up.data.id, reset: true } })).data.score).toBe(base);
  });
  it("never lets AI add facts: invented numbers fall back to the original line", async () => {
    const up = await upload("alice");
    await call("POST", "/api/improve/plan", { as: "alice", body: { resume_id: up.data.id } });
    aiReply = (p) => (p.includes("Rewrite these resume lines") ? { lines: ["Cut regression time by 87%"] } : p.includes("Extract the resume") ? { name: "Alice", experience: [{ company: "Acme", title: "QA", bullets: ["Wrote tests"] }], skills: [] } : {});
    grant("u-alice", 1, 2);
    const r = await call("POST", "/api/improve/apply", { as: "alice", body: { resume_id: up.data.id, id: "ai_bullets_0" } });
    expect(r.data.result.content.experience[0].bullets).toEqual(["Wrote tests"]);
  });
  it("cleans inline bullets and gives each account one free PDF", async () => {
    expect(cleanBullets(["Tech: Python • Built suites • built suites", "- own coverage"])).toEqual(["Tech: Python", "Built suites", "Own coverage"]);
    await call("GET", "/api/me", { as: "alice" });
    const d = await call("POST", "/api/versions", { as: "alice", body: { title: "T", template: "classic_ats", content: { name: "Alice", summary: "Hello" } } });
    expect((await call("POST", "/api/documents", { as: "alice", body: { version_id: d.data.id, format: "pdf" } })).status).toBe(200);
    expect((await call("POST", "/api/documents", { as: "alice", body: { version_id: d.data.id, format: "docx" } })).data.error.code).toBe("upgrade_required");
  });
});

describe("ATS score does not depend on file format", () => {
  it("scores the same content within a few points as PDF and as DOCX", async () => {
    const r = cleanStructured({
      name: "Priya Raman", headline: "Senior QA Automation Engineer", contact: { email: "priya@example.com", phone: "+91 98765 43210", location: "Chennai, India", links: ["linkedin.com/in/priya"] },
      summary: "QA engineer with 6 years of experience in Playwright, Python and CI/CD, building reliable automation for web and API products with a focus on fast feedback for developers.",
      experience: [{ title: "Senior QA Engineer", company: "Acme", start: "Jan 2022", end: "Present", bullets: ["Built Playwright suites covering checkout", "Automated 300 API tests with Pytest", "Reduced regression time by 40%", "Mentored 4 engineers on API testing"] },
        { title: "QA Engineer", company: "Contoso", start: "Jun 2019", end: "Dec 2021", bullets: ["Designed Selenium framework for web apps", "Integrated tests into Jenkins pipelines", "Tested REST APIs with Postman", "Improved defect triage across 3 teams"] }],
      education: [{ degree: "B.E. Computer Science", institution: "Anna University", start: "2015", end: "2019" }],
      skills: [{ group: "Core Skills", items: ["Python", "Playwright", "Selenium", "Pytest", "REST APIs", "CI/CD", "SQL", "Git", "Jenkins", "Postman"] }],
      certifications: ["ISTQB Foundation"], languages: ["English", "Tamil"],
    });
    for (const tpl of ["classic_ats", "modern_professional", "executive_minimal"]) {
      const docx = scoreResume(buildParsed(docxText(resumeDocx(r, tpl)), 0)).score;
      const p = await pdfText(await resumePdf(r, tpl));
      const pdf = scoreResume(buildParsed(p.text, p.pages)).score;
      expect(Math.abs(pdf - docx)).toBeLessThanOrEqual(4);
    }
  });
});

describe("job match ATS", () => {
  it("keeps its own score and improvements apart from the general ATS check", async () => {
    const up = await upload("alice");
    grant("u-alice", 1, 5);
    const prev = aiReply;
    aiReply = (p) => (p.includes("Extract the hiring requirements") ? { title: "QA Engineer", required_skills: ["Playwright", "Python"], preferred_skills: ["Kubernetes"], tools: [] } : prev(p));
    const job = await call("POST", "/api/jobs/ats", { as: "alice", body: { resume_id: up.data.id, job_title: "QA Engineer", job_description: "We need a QA engineer with Playwright, Python and Kubernetes experience for our checkout team." } });
    const a = await call("GET", `/api/analyses/${job.data.result.analysis_id}`, { as: "alice" });
    expect(a.data.kind).toBe("job");
    expect(a.data.report.keyword_detail.missing_preferred).toContain("Kubernetes");
    const plan = await call("POST", "/api/improve/plan", { as: "alice", body: { resume_id: up.data.id, analysis_id: a.data.id } });
    expect(plan.data).toMatchObject({ mode: "job", base: a.data.score });
    expect(plan.data.job.can_add).toContain("Kubernetes");
    const added = await call("POST", "/api/improve/apply", { as: "alice", body: { resume_id: up.data.id, analysis_id: a.data.id, id: "add_skills", skills: ["Kubernetes"] } });
    expect(added.data.job.matching).toContain("Kubernetes");
    expect(added.data.score).toBeGreaterThan(plan.data.score);
    expect(added.data.score).toBe(plan.data.score + added.data.last.gain);
    const general = await call("POST", "/api/improve/plan", { as: "alice", body: { resume_id: up.data.id } });
    expect(general.data.mode).toBe("general");
    expect(general.data.applied).toHaveLength(0); // the job session never leaks into the general one
    expect((await call("GET", "/api/analyses", { as: "alice" })).data.map((x: any) => x.kind)).toEqual(["job"]);
  });
});

describe("admin user management", () => {
  it("shows a user's data, adjusts credits and plan, and audits every change", async () => {
    await upload("alice");
    await call("GET", "/api/me", { as: "boss" });
    expect((await call("POST", "/api/admin/users/u-alice/credits", { as: "alice", body: { change: 5 } })).status).toBe(403);
    const add = await call("POST", "/api/admin/users/u-alice/credits", { as: "boss", body: { change: 7, reason: "goodwill" } });
    expect(add.data.credits).toBe(7);
    expect((await call("POST", "/api/admin/users/u-alice/credits", { as: "boss", body: { change: -10 } })).data.credits).toBe(0); // never below zero
    await call("POST", "/api/admin/users/u-alice/credits", { as: "boss", body: { change: 3 } });
    expect((await call("PATCH", "/api/admin/users/u-alice", { as: "boss", body: { tier: 2, free_applies: 9 } })).data).toMatchObject({ plan: "professional", credits: 3, free_applies: 9 });
    const d = await call("GET", "/api/admin/users/u-alice", { as: "boss" });
    expect(d.data.resumes).toHaveLength(1);
    expect(d.data.ledger.filter((l: any) => l.type === "admin").map((l: any) => l.change)).toEqual([3, -7, 7]);
    const txt = await call("GET", `/api/admin/users/u-alice/resumes/${d.data.resumes[0].id}`, { as: "boss" });
    expect(txt.data.text).toContain("Alice Tester");
    expect((await call("GET", "/api/billing", { as: "alice" })).data.transactions[0].label).toMatch(/by support/);
    expect(store.db.audit.map((x: any) => x.action)).toEqual(["add_credits", "remove_credits", "add_credits", "edit_user"]);
  });
});

describe("templates and credits", () => {
  it("lets every paid plan use premium templates and charges signature templates once per resume", async () => {
    await call("GET", "/api/me", { as: "alice" });
    const list = await call("GET", "/api/templates", { as: "alice" });
    expect(list.data.find((t: any) => t.id === "tech_lead_pro")).toMatchObject({ locked: true, credits: 3 });
    const d = await call("POST", "/api/versions", { as: "alice", body: { title: "T", template: "classic_ats", content: { name: "Alice", summary: "Hello" } } });
    expect((await call("POST", "/api/documents", { as: "alice", body: { version_id: d.data.id, format: "pdf", template: "tech_lead_pro" } })).data.error.code).toBe("upgrade_required");
    grant("u-alice", 1, 5);
    expect((await call("GET", "/api/templates", { as: "alice" })).data.find((t: any) => t.id === "tech_lead_pro").locked).toBe(false);
    const first = await call("POST", "/api/documents", { as: "alice", body: { version_id: d.data.id, format: "pdf", template: "tech_lead_pro" } });
    expect(first.data.charged).toBe(3);
    expect((await call("POST", "/api/documents", { as: "alice", body: { version_id: d.data.id, format: "pdf", template: "tech_lead_pro" } })).data.charged).toBe(0);
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(2);
  });
});

describe("naukri profile builder", () => {
  it("still creates a full profile when one part of the AI work fails", async () => {
    const up = await upload("alice");
    grant("u-alice", 2, 3);
    aiReply = (p) => {
      if (p.includes("employment_description, project_descriptions")) throw new Error("timeout");
      if (p.includes("Naukri profile")) return { resume_headline: "QA Automation Engineer", profile_summary: "QA engineer.", key_skills: ["Python"], education: [{ degree: "B.E.", institute: "X", year: "2020" }] };
      return {};
    };
    const r = await call("POST", "/api/jobs/naukri", { as: "alice", body: { resume_id: up.data.id, options: {} } });
    expect(r.data.status).toBe("done");
    expect(r.data.result.partial).toBe(true);
    const n = await call("GET", `/api/naukri/${r.data.result.naukri_id}`, { as: "alice" });
    expect(n.data.sections.resume_headline).toBe("QA Automation Engineer");
    expect(n.data.sections.employment_description.length).toBeGreaterThan(0); // filled from the resume itself
  });
});

describe("job search speed-up", () => {
  it("the fast skill matcher gives the same answers as the original check", () => {
    const skills = ["JavaScript", "js", "Node.js", "k8s", "Kubernetes", "C++", "Machine Learning", "CI/CD", "Page Object Model (POM)", "SQL", "Go"];
    const texts = ["Senior JS developer, node and kubernetes", "We use k8s and CI/CD with C++", "machine learning engineer (SQL)", "Playwright tester", "Go developer, POM", ""];
    const match = skillMatcher(skills);
    for (const t of texts) expect(match(t)).toEqual(skills.filter((s) => skillPresent(s, t)));
  });
});

describe("AI Interview Studio", () => {
  let seq = 0;
  const generator = (p: string) => {
    const n = Number(p.match(/Create exactly (\d+)/)![1]);
    const cats = [...p.matchAll(/- (\d+) × (\w+) \(/g)].flatMap((m) => Array(Number(m[1])).fill(m[2]));
    return { questions: Array.from({ length: n }, (_, i) => ({ category: cats[i] || "technical", difficulty: "intermediate", question: `Question ${++seq}: how did you apply Playwright when testing the checkout flow?`, basis: i % 2 ? "Playwright" : "Invented Kubernetes platform", follow_ups: ["Why that approach?", "How would it scale?"], answer: "Model answer text.", explanation: "Because…", criteria: ["Mentions locators", "Mentions CI"], code: { language: "python", snippet: "print('x')" } })) };
  };
  const baseReply = () => aiReply;
  const withInterviewAi = () => {
    const prev = baseReply();
    aiReply = (p) => p.includes("Create exactly") ? generator(p)
      : p.includes("Evaluate the candidate's answer") ? { score: 7.5, verdict: "Solid answer.", strengths: ["Clear"], improvements: ["Add a metric"], missing_points: ["CI"], better_answer: "A better answer.", follow_up: "How did you measure it?" }
      : p.includes("mock-interview report") ? { summary: "You did well.", strengths: ["Clear"], focus_areas: ["Depth"], study_plan: ["Practise"] }
      : prev(p);
  };
  const cfg = (o: Record<string, unknown> = {}) => ({ role: "QA Automation Engineer", level: "4–6 years", difficulty: "Intermediate", types: ["Mixed Interview"], count: 10, style: "Direct questions", answer_pref: "short", duration: 30, ...o });
  const generate = (as: string, resume_id: string, config: any, extra: any = {}) => call("POST", "/api/interview/sessions", { as, body: { resume_id, preset: "resume", config, ...extra } });

  it("builds a reviewable profile from the resume and keeps suggestions apart from what it says", async () => {
    const up = await upload("alice");
    const r = await call("POST", "/api/interview/profile", { as: "alice", body: { resume_id: up.data.id, role: "QA Automation Engineer" } });
    expect(r.status).toBe(200);
    expect(r.data.profile.skills.languages).toContain("Python");
    expect(r.data.profile.skills.testing).toContain("Playwright");
    expect(r.data.profile.suggested.length).toBeGreaterThan(0); // role-related areas the resume does not mention
    expect(r.data.profile.suggested).not.toContain("Playwright");
    expect((await call("POST", "/api/interview/profile", { as: "bob", body: { resume_id: up.data.id } })).status).toBe(404); // someone else's resume
  });

  it("validates the configuration", async () => {
    const up = await upload("alice"); withInterviewAi();
    for (const bad of [{ role: "" }, { count: 99 }, { count: 5 }, { count: 30 }, { level: "Wizard" }, { types: ["Nonsense"] }, { duration: 7 }, { jd: "too short" }]) {
      const r = await generate("alice", up.data.id, cfg(bad));
      expect(r.status).toBe(400);
      expect(r.data.error.code).toBe("invalid_config");
    }
  });

  it("generates personalised questions, drops bases that are not on the resume, and gives a free account one free session", async () => {
    const up = await upload("alice"); withInterviewAi();
    const r = await generate("alice", up.data.id, cfg());
    expect(r.status).toBe(200);
    expect(r.data).toMatchObject({ status: "done", charged: 0 });
    const s = await call("GET", `/api/interview/sessions/${r.data.result.session_id}`, { as: "alice" });
    expect(s.data.questions).toHaveLength(10);
    expect(new Set(s.data.questions.map((q: any) => q.question)).size).toBe(10);
    expect(s.data.questions.filter((q: any) => q.basis === "Playwright").every((q: any) => q.source === "resume")).toBe(true);
    expect(s.data.questions.filter((q: any) => q.source === "role").every((q: any) => q.basis === "")).toBe(true); // "Invented Kubernetes platform" was dropped
    expect(s.data.questions[0].answer).toBeTruthy();
    expect(s.data.tokens).toBeGreaterThan(0);
    expect((await call("GET", "/api/me", { as: "alice" })).data.free_interviews).toBe(0);
    expect((await call("GET", `/api/interview/sessions/${r.data.result.session_id}`, { as: "bob" })).status).toBe(404);
    const second = await generate("alice", up.data.id, cfg());
    expect(second.status).toBe(402); // no free session left and no credits
    expect(store.db.ai_log.some((l: any) => l.operation === "interview" && l.tokens > 0)).toBe(true); // token usage is tracked
    expect(JSON.stringify(store.db.ai_log)).not.toContain("Alice"); // never any resume text
  });

  it("charges by size, adds deep reasoning, refunds on failure and reports a missing key clearly", async () => {
    const up = await upload("alice"); withInterviewAi();
    grant("u-alice", 1, 10);
    const big = await generate("alice", up.data.id, cfg({ count: 25, answer_pref: "criteria" }));
    expect(big.data.charged).toBe(2);
    expect((await call("GET", `/api/interview/sessions/${big.data.result.session_id}`, { as: "alice" })).data.questions).toHaveLength(25);
    const deep = await generate("alice", up.data.id, cfg({ count: 10, deep: true }));
    expect(deep.data.charged).toBe(2); // 1 + 1 for deep reasoning
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(6);
    aiReply = (p) => { if (p.includes("Create exactly")) throw new Error("boom"); return {}; };
    const failed = await generate("alice", up.data.id, cfg());
    expect(failed.status).toBe(502);
    expect((await call("GET", "/api/me", { as: "alice" })).data.credits).toBe(6); // the credit came back
    const noKey = await handle(new Request("https://app.test/api/interview/sessions", { method: "POST", headers: { authorization: `Bearer ${tokens.alice}`, "content-type": "application/json" }, body: JSON.stringify({ resume_id: up.data.id, config: cfg() }) }), { ...env, NVIDIA_API_KEY: "" }, backend);
    expect(noKey.status).toBe(503);
    expect((await noKey.json() as any).error.code).toBe("ai_not_configured");
  });

  it("gives feedback on answers, saves questions, tracks progress, writes a report and exports", async () => {
    const up = await upload("alice"); withInterviewAi();
    const g = await generate("alice", up.data.id, cfg({ count: 10 }));
    const id = g.data.result.session_id;
    const q = (await call("GET", `/api/interview/sessions/${id}`, { as: "alice" })).data.questions[0];
    expect((await call("POST", `/api/interview/sessions/${id}/answer`, { as: "alice", body: { qid: q.id, answer: "no" } })).status).toBe(400);
    const a = await call("POST", `/api/interview/sessions/${id}/answer`, { as: "alice", body: { qid: q.id, answer: "I used Playwright with page objects and ran it in CI on every pull request." } });
    expect(a.data).toMatchObject({ answered: 1, total: 10, average: 7.5 });
    expect(a.data.feedback).toMatchObject({ score: 7.5, follow_up: "How did you measure it?" });
    expect((await call("GET", "/api/me", { as: "alice" })).data.free_ai).toBe(7);
    expect((await call("POST", `/api/interview/sessions/${id}/save`, { as: "alice", body: { qid: q.id } })).data.saved).toEqual([q.id]);
    const saved = await call("GET", "/api/interview/saved", { as: "alice" });
    expect(saved.data).toHaveLength(1);
    expect(saved.data[0].answer.feedback.score).toBe(7.5);
    const prog = await call("GET", "/api/interview/progress", { as: "alice" });
    expect(prog.data).toMatchObject({ sessions: 1, answered: 1, average: 7.5, readiness: "Interview-ready" });
    const fin = await call("POST", `/api/interview/sessions/${id}/finish`, { as: "alice" });
    expect(fin.data).toMatchObject({ summary: "You did well.", average: 7.5 });
    expect((await call("GET", "/api/interview/sessions", { as: "alice" })).data[0]).toMatchObject({ id, status: "completed", answered: 1 });
    expect((await call("POST", `/api/interview/sessions/${id}/export`, { as: "alice", body: { format: "md" } })).status).toBe(402); // exports are a paid feature
    grant("u-alice", 1, 2);
    const md = await call("POST", `/api/interview/sessions/${id}/export`, { as: "alice", body: { format: "md" } });
    expect(Buffer.from(md.data.url.split(",")[1], "base64").toString()).toContain(q.question);
    const pdf = await call("POST", `/api/interview/sessions/${id}/export`, { as: "alice", body: { format: "pdf" } });
    expect(pdf.data.url.startsWith("data:application/pdf")).toBe(true);
    expect((await call("DELETE", `/api/interview/sessions/${id}`, { as: "bob" })).status).toBe(404);
    expect((await call("DELETE", `/api/interview/sessions/${id}`, { as: "alice" })).data.deleted).toBe(true);
  });

  it("returns the free assist when feedback fails", async () => {
    const up = await upload("alice"); withInterviewAi();
    grant("u-alice", 1, 5);
    const id = (await generate("alice", up.data.id, cfg({ count: 10 }))).data.result.session_id;
    store.db.users["u-alice"].tier = 0; // back to a free account to check the allowance
    aiReply = (p) => { if (p.includes("Evaluate the candidate's answer")) throw new Error("boom"); return {}; };
    const q = store.db.interviews[id].questions[0];
    expect((await call("POST", `/api/interview/sessions/${id}/answer`, { as: "alice", body: { qid: q.id, answer: "An honest answer about testing." } })).status).toBe(502);
    expect(store.db.users["u-alice"].free_ai ?? 8).toBe(8);
  });

  it("streams the chat reply, falls back when the fast model is unavailable, and counts the free assist", async () => {
    await call("GET", "/api/me", { as: "alice" });
    store.db.users["u-alice"].balance = 3; store.db.users["u-alice"].expires_at = new Date(Date.now() + 86400_000).toISOString(); // has credits, free-tier assists
    const chat = async (body: unknown) => { const res = await handle(new Request("https://app.test/api/interview/chat", { method: "POST", headers: { authorization: `Bearer ${tokens.alice}`, "content-type": "application/json" }, body: JSON.stringify(body) }), env, backend); return { status: res.status, events: (await res.text()).trim().split("\n").filter(Boolean).map((l) => JSON.parse(l)) }; };
    const ok = await chat({ messages: [{ role: "user", content: "How do I answer 'tell me about yourself'?" }] });
    expect(ok.events.filter((e) => e.type === "delta").map((e) => e.text).join("")).toBe("Use the STAR method.");
    expect(ok.events.at(-1)).toMatchObject({ type: "done", tokens: 80 });
    expect(store.db.users["u-alice"].free_ai).toBe(7);
    failChatModel = true;
    const fb = await chat({ messages: [{ role: "user", content: "Another question" }] });
    expect(fb.events.some((e) => e.type === "notice")).toBe(true);
    expect(fb.events.at(-1).type).toBe("done");
    expect((await chat({ messages: [] })).status).toBe(400);
    store.db.users["u-alice"].free_ai = 0;
    expect((await chat({ messages: [{ role: "user", content: "More?" }] })).status).toBe(402);
  });

  it("is visible to admins as usage and counts, and is removed with the user's data", async () => {
    const up = await upload("alice"); withInterviewAi();
    await generate("alice", up.data.id, cfg({ count: 10 }));
    await call("GET", "/api/me", { as: "boss" });
    const ov = await call("GET", "/api/admin/overview", { as: "boss" });
    expect(ov.data.users).toBe(3);
    expect(store.db.ai_log.some((l: any) => l.operation === "interview" && l.tokens > 0)).toBe(true);
    expect((await call("GET", "/api/admin/users/u-alice", { as: "boss" })).data.interviews).toHaveLength(1);
    await call("DELETE", "/api/account", { as: "alice" });
    expect(Object.keys(store.db.interviews)).toHaveLength(0);
  });
});

describe("AI Interview Studio free plan", () => {
  it("keeps only the basics free and unlocks everything else with credits", async () => {
    const up = await upload("alice");
    aiReply = (p) => p.includes("Create exactly") ? { questions: Array.from({ length: Number(p.match(/Create exactly (\d+)/)![1]) }, (_, i) => ({ category: "technical", question: `Free plan question number ${i}-${Math.random()} about Playwright testing?`, basis: "Playwright", follow_ups: [], answer: "A." })) } : {};
    const base = { role: "QA Automation Engineer", level: "4–6 years", difficulty: "Intermediate", types: ["Mixed Interview"], count: 10, style: "Direct questions", answer_pref: "short", duration: 30 };
    const make = (o: any, extra: any = {}) => call("POST", "/api/interview/sessions", { as: "alice", body: { resume_id: up.data.id, preset: "resume", config: { ...base, ...o }, ...extra } });
    expect((await call("GET", "/api/interview/options", { as: "alice" })).data.premium).toBe(false);
    const jd = "We need a QA automation engineer with Playwright, Python and API testing experience.";
    for (const [o, extra] of [[{ count: 20 }, {}], [{ answer_pref: "detailed" }, {}], [{ types: ["Coding"] }, {}], [{ deep: true }, {}], [{ jd }, {}], [{}, { preset: "coding" }], [{}, { mode: "mock" }]] as const) {
      const r = await make(o, extra);
      expect(r.status).toBe(402);
      expect(r.data.error.code).toBe("upgrade_required");
    }
    expect((await call("POST", "/api/interview/chat", { as: "alice", body: { messages: [{ role: "user", content: "hi" }] } })).status).toBe(402);
    const form = new FormData(); form.append("file", new File(["We need a QA automation engineer with Playwright and Python."], "jd.txt", { type: "text/plain" }));
    expect((await call("POST", "/api/interview/jd", { as: "alice", form })).status).toBe(402);
    const ok = await make({}); // the one basic session is free
    expect(ok.data).toMatchObject({ status: "done", charged: 0 });
    grant("u-alice", 1, 5);
    expect((await call("GET", "/api/interview/options", { as: "alice" })).data.premium).toBe(true);
    const paid = await make({ types: ["Coding"], answer_pref: "code" }, { preset: "coding" });
    expect(paid.data.status).toBe("done");
  });
});

describe("AI Interview Studio job relevance", () => {
  it("asks a bank-manager job's own questions, not coding, even with a QA resume", async () => {
    const up = await upload("alice");
    grant("u-alice", 1, 5);
    const prompts: string[] = [];
    aiReply = (p) => {
      if (p.includes("Extract the hiring requirements")) return { title: "Bank Branch Manager", domain: "Retail banking", responsibilities: ["Manage branch operations", "Grow deposits and loans"], required_skills: ["Credit appraisal", "KYC"] };
      if (p.includes("Create exactly")) { prompts.push(p); return { questions: Array.from({ length: Number(p.match(/Create exactly (\d+)/)![1]) }, (_, i) => ({ category: "scenario", question: `Bank question ${i}-${Math.random()}: how would you handle a KYC escalation?`, basis: "jd", follow_ups: [] })) }; }
      return {};
    };
    const jd = "Bank Branch Manager. Manage branch operations, grow deposits and loans, ensure KYC and AML compliance, lead the branch team.";
    const r = await call("POST", "/api/interview/sessions", { as: "alice", body: { resume_id: up.data.id, preset: "jd", config: { role: "Bank Manager", level: "4–6 years", difficulty: "Intermediate", types: ["Mixed Interview"], count: 12, style: "Direct questions", answer_pref: "questions", duration: 30, jd } } });
    expect(r.data.status).toBe("done");
    const all = prompts.join("\n");
    expect(all).toContain('This interview is for THIS job: "Bank Branch Manager" in Retail banking');
    expect(all).toContain("bridge questions"); // QA resume, banking job
    expect(all).not.toMatch(/× (coding|system_design|architecture) \(/);
    expect(all).toContain("core professional knowledge a Bank Branch Manager needs");
  });
});


describe("sign-up, log-in and password recovery endpoints", () => {
  it("lets a new person sign up, use the app, log out of old sessions after a reset, and get help from the admin", async () => {
    const up = await call("POST", "/api/auth/signup", { body: { name: "Meera", email: "Meera@Example.com", password: "Sunny-day-7" } });
    expect(up.status).toBe(200);
    expect(up.data.recovery_code).toMatch(/^[A-Z2-9]{4}(-[A-Z2-9]{4}){3}$/);
    expect(JSON.stringify(up.data)).not.toContain("pbkdf2");
    const me = await call("GET", "/api/me", { as: up.data.token });
    expect(me.data).toMatchObject({ email: "meera@example.com", name: "Meera", plan: "free", free_ats_remaining: 2, is_admin: false });
    expect((await call("POST", "/api/auth/signup", { body: { name: "Meera", email: "meera@example.com", password: "Sunny-day-7" } })).data.error.code).toBe("email_taken");
    expect((await call("POST", "/api/auth/signup", { body: { name: "X", email: "not-an-email", password: "Sunny-day-7" } })).status).toBe(400);
    expect((await call("POST", "/api/auth/signup", { body: { name: "X", email: "weak@example.com", password: "short" } })).data.error.code).toBe("weak_password");
    expect((await call("POST", "/api/auth/login", { body: { email: "meera@example.com", password: "nope-nope-1" } })).status).toBe(401);
    const back = await call("POST", "/api/auth/login", { body: { email: " MEERA@example.com ", password: "Sunny-day-7" } });
    expect(back.data.user.name).toBe("Meera");
    // forgot password: the saved recovery code + a new password
    const forgot = await call("POST", "/api/auth/forgot", { body: { email: "meera@example.com", recovery_code: up.data.recovery_code, new_password: "Fresh-start-8" } });
    expect(forgot.status).toBe(200);
    expect((await call("GET", "/api/me", { as: up.data.token })).status).toBe(401); // sessions from before the reset are signed out
    expect((await call("GET", "/api/me", { as: forgot.data.token })).status).toBe(200);
    // lost the code too: the admin sets a new password and passes on the new recovery code
    expect((await call("POST", `/api/admin/users/${up.data.user.id}/reset-password`, { as: "alice", body: { new_password: "Admin-set-9" } })).status).toBe(403);
    const reset = await call("POST", `/api/admin/users/${up.data.user.id}/reset-password`, { as: "boss", body: { new_password: "Admin-set-9" } });
    expect(reset.data.recovery_code).toMatch(/^[A-Z2-9]{4}-/);
    expect((await call("POST", "/api/auth/login", { body: { email: "meera@example.com", password: "Admin-set-9" } })).status).toBe(200);
    // change password from inside the app, then delete the account for good
    expect((await call("POST", "/api/auth/password", { as: forgot.data.token, body: { current_password: "x", new_password: "Newest-one-1" } })).status).toBe(401);
    const login = await call("POST", "/api/auth/login", { body: { email: "meera@example.com", password: "Admin-set-9" } });
    const changed = await call("POST", "/api/auth/password", { as: login.data.token, body: { current_password: "Admin-set-9", new_password: "Newest-one-1" } });
    expect(changed.status).toBe(200);
    expect((await call("GET", "/api/me", { as: login.data.token })).status).toBe(401); // the token from before the change is signed out
    expect((await call("DELETE", "/api/account", { as: changed.data.token })).data.deleted).toBe(true);
    expect((await call("POST", "/api/auth/login", { body: { email: "meera@example.com", password: "Newest-one-1" } })).status).toBe(401);
    expect(backend.stores.get(`u/${up.data.user.id}`)?.db.users ?? {}).toEqual({}); // the account's folder is gone
  });

  it("creates the admin account from the owner's password and recognises it as admin", async () => {
    expect((await call("POST", "/api/auth/signup", { body: { name: "Boss", email: "boss@example.com", password: "Intruder-1-pass" } })).data.error.code).toBe("email_reserved");
    await mutate(backend.global, "x", (db) => { delete db.directory["u-boss"]; }, ["directory"]); await backend.eraseUser("u-boss"); // start from a site where the admin has never logged in
    const r = await call("POST", "/api/auth/login", { body: { email: "boss@example.com", password: "Admin-Pass-123" } });
    expect(r.status).toBe(200);
    expect((await call("GET", "/api/admin/overview", { as: r.data.token })).data.users).toBeGreaterThan(0);
  });
});

describe("mock interview voice endpoints", () => {
  const wav = () => { const pcm = new Uint8Array(4000).fill(5); const h = new Uint8Array(44), v = new DataView(h.buffer); const put = (o: number, s: string) => [...s].forEach((c, i) => (h[o + i] = c.charCodeAt(0))); put(0, "RIFF"); v.setUint32(4, 36 + pcm.length, true); put(8, "WAVE"); put(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 16000, true); v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); put(36, "data"); v.setUint32(40, pcm.length, true); return new Uint8Array([...h, ...pcm]); };
  it("needs credits, then speaks and transcribes", async () => {
    expect((await call("POST", "/api/voice/speak", { as: "alice", body: { text: "Tell me about yourself." } })).status).toBe(402);
    expect((await call("POST", "/api/voice/transcribe", { as: "alice", raw: "x".repeat(2000) })).status).toBe(402);
    grant("u-alice", 1, 5);
    const realFetch = (globalThis.fetch as any);
    vi.stubGlobal("fetch", vi.fn(async (input: any, init: any = {}) => {
      const url = String(input);
      if (url.includes("/audio/synthesize")) return new Response(wav() as unknown as BodyInit);
      if (url.endsWith("/chat/completions")) return Response.json({ choices: [{ message: { content: "I would start with the STAR method." } }] });
      return realFetch(input, init);
    }));
    const res = await handle(new Request("https://app.test/api/voice/speak", { method: "POST", headers: { authorization: `Bearer ${tokens.alice}`, "content-type": "application/json" }, body: JSON.stringify({ text: "Tell me about yourself.", voice: "Jason" }) }), env, backend);
    expect(res.status).toBe(200); expect(res.headers.get("content-type")).toBe("audio/wav");
    expect((await res.arrayBuffer()).byteLength).toBeGreaterThan(44);
    expect((await call("POST", "/api/voice/speak", { as: "alice", body: { text: "   " } })).status).toBe(400);
    expect((await call("POST", "/api/voice/speak", { as: "bob", body: { text: "Hi" } })).status).toBe(402); // someone else's credits do not count
    const rec = await handle(new Request("https://app.test/api/voice/transcribe", { method: "POST", headers: { authorization: `Bearer ${tokens.alice}`, "content-type": "audio/wav" }, body: wav() as unknown as BodyInit }), env, backend);
    expect((await rec.json() as any).text).toBe("I would start with the STAR method.");
    expect((await call("POST", "/api/voice/transcribe", { as: "alice", raw: "tiny" })).status).toBe(400);
    expect((await call("POST", "/api/voice/speak", { body: { text: "Hi" } })).status).toBe(401);
  });
});

describe("Continue with Google / GitHub", () => {
  const withKeys = { ...env, GOOGLE_CLIENT_ID: "g-id", GOOGLE_CLIENT_SECRET: "g-secret", GITHUB_CLIENT_ID: "h-id", GITHUB_CLIENT_SECRET: "h-secret" };
  const go = (path: string, headers: Record<string, string> = {}, e: Env = withKeys) => handle(new Request("https://app.test" + path, { headers }), e, backend);
  it("shows only the providers that are set up", async () => {
    expect(await (await go("/api/auth/providers", {}, env)).json()).toEqual({ google: false, github: false });
    expect(await (await go("/api/auth/providers")).json()).toEqual({ google: true, github: true });
    expect((await go("/api/auth/oauth/google/start", {}, env)).headers.get("location")).toContain("#error=");
  });
  it("signs a new person in with Google, finds the same account next time, and refuses a bad or reused state", async () => {
    const start = await go("/api/auth/oauth/google/start");
    expect(start.status).toBe(302);
    const to = new URL(start.headers.get("location")!);
    expect(to.host).toBe("accounts.google.com");
    expect(to.searchParams.get("redirect_uri")).toBe("https://app.test/api/auth/oauth/google/callback");
    const state = to.searchParams.get("state")!, nonce = /rn_oauth=([^;]+)/.exec(start.headers.get("set-cookie")!)![1];
    vi.stubGlobal("fetch", vi.fn(async (input: any) => {
      const u = String(input);
      if (u.includes("oauth2.googleapis.com/token")) return Response.json({ access_token: "at" });
      if (u.includes("openidconnect.googleapis.com")) return Response.json({ email: "Neha@Example.com", email_verified: true, name: "Neha Rao" });
      return new Response("nope", { status: 500 });
    }));
    const ok = await go(`/api/auth/oauth/google/callback?code=abc&state=${encodeURIComponent(state)}`, { cookie: `rn_oauth=${nonce}` });
    const loc = ok.headers.get("location")!;
    expect(loc).toContain("/login/#sso=");
    const token = loc.split("#sso=")[1];
    expect((await call("GET", "/api/me", { as: token })).data).toMatchObject({ email: "neha@example.com", name: "Neha Rao", plan: "free" });
    const again = await go(`/api/auth/oauth/google/callback?code=abc&state=${encodeURIComponent(state)}`, { cookie: `rn_oauth=${nonce}` });
    expect(again.headers.get("location")).toContain("#sso="); // the same person gets the same account
    expect(Object.values(store.db.directory).filter((d: any) => d.email === "neha@example.com")).toHaveLength(1);
    expect((await go(`/api/auth/oauth/google/callback?code=abc&state=${encodeURIComponent(state)}`, { cookie: "rn_oauth=other" })).headers.get("location")).toContain("#error="); // wrong browser
    expect((await go(`/api/auth/oauth/google/callback?code=abc&state=x.y.z`, { cookie: `rn_oauth=${nonce}` })).headers.get("location")).toContain("#error="); // forged state
  });
  it("uses only a verified GitHub email, and refuses unverified ones", async () => {
    const start = await go("/api/auth/oauth/github/start");
    const state = new URL(start.headers.get("location")!).searchParams.get("state")!, nonce = /rn_oauth=([^;]+)/.exec(start.headers.get("set-cookie")!)![1];
    let verified = false;
    vi.stubGlobal("fetch", vi.fn(async (input: any) => {
      const u = String(input);
      if (u.includes("github.com/login/oauth/access_token")) return Response.json({ access_token: "at" });
      if (u.endsWith("/user/emails")) return Response.json([{ email: "dev@example.com", primary: true, verified }]);
      if (u.endsWith("/user")) return Response.json({ login: "dev1", name: "Dev One" });
      return new Response("nope", { status: 500 });
    }));
    const cb = () => go(`/api/auth/oauth/github/callback?code=abc&state=${encodeURIComponent(state)}`, { cookie: `rn_oauth=${nonce}` });
    expect((await cb()).headers.get("location")).toContain("#error=");
    verified = true;
    expect((await cb()).headers.get("location")).toContain("#sso=");
  });
  it("lets the admin sign in with a verified Google email without the admin password", async () => {
    const start = await go("/api/auth/oauth/google/start");
    const state = new URL(start.headers.get("location")!).searchParams.get("state")!, nonce = /rn_oauth=([^;]+)/.exec(start.headers.get("set-cookie")!)![1];
    await mutate(backend.global, "x", (db) => { delete db.directory["u-boss"]; }, ["directory"]); await backend.eraseUser("u-boss");
    vi.stubGlobal("fetch", vi.fn(async (input: any) => String(input).includes("token") ? Response.json({ access_token: "at" }) : Response.json({ email: people.boss.email, email_verified: true, name: "Boss" })));
    const cb = await go(`/api/auth/oauth/google/callback?code=abc&state=${encodeURIComponent(state)}`, { cookie: `rn_oauth=${nonce}` });
    const token = cb.headers.get("location")!.split("#sso=")[1];
    expect((await call("GET", "/api/me", { as: token })).data.is_admin).toBe(true);
  });
});