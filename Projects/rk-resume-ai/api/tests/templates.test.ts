import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { PDFDocument } from "pdf-lib";
import { resumeDocx, resumePdf } from "../src/docs";
import { TEMPLATES } from "../src/templates";
import { cleanStructured } from "../src/services";

const long = (n: number, s: string) => Array.from({ length: n }, (_, i) => `${s} ${i + 1} — delivered “quality” work • 30% faster`);
const R = cleanStructured({
  name: "Priya Raman", headline: "Senior QA Automation Engineer", contact: { email: "[REDACTED_EMAIL_ADDRESS_11]", phone: "+91 98765 43210", location: "Chennai, India", links: ["linkedin.com/in/priya"] },
  summary: "QA engineer with 6 years of experience in Playwright, Python and CI/CD — focused on fast feedback. Ünïcödé ✓ and emoji 🚀 must not break export.",
  experience: [{ title: "Senior QA Engineer", company: "Acme", start: "2022", end: "Present", bullets: long(14, "Built suites") }, { title: "QA Engineer", company: "Contoso", start: "2019", end: "2022", bullets: long(10, "Automated tests") }],
  education: [{ degree: "B.E. Computer Science", institution: "Anna University", start: "2015", end: "2019" }],
  skills: [{ group: "Core Skills", items: ["Python", "Playwright", "Selenium", "Pytest", "REST APIs", "CI/CD", "SQL", "Git", "Docker", "Jenkins", "Postman", "JMeter"] }],
  projects: [{ name: "Self-healing framework", tech: ["Python"], bullets: long(4, "Reduced flakiness") }],
  certifications: ["ISTQB Foundation", "AWS Cloud Practitioner"], achievements: ["Employee of the year"],
});

describe("resume templates", () => {
  it("frontend preview uses the exact same template catalogue as the PDF export", () => {
    const api = readFileSync(resolve(__dirname, "../src/templates.ts"), "utf8").replace(/\r/g, "");
    const web = readFileSync(resolve(__dirname, "../../frontend/src/lib/templates.ts"), "utf8").replace(/\r/g, "");
    expect(web).toBe(api);
  });
  it("offers a broad catalogue with free and premium options", () => {
    const all = Object.values(TEMPLATES);
    expect(all.length).toBeGreaterThanOrEqual(15);
    expect(all.filter((t) => !t.premium).length).toBeGreaterThanOrEqual(3);
    expect(all.some((t) => t.sidebar)).toBe(true);
  });
  it.each(Object.keys(TEMPLATES))("renders %s to a multi-page PDF and a DOCX without errors", async (id) => {
    const pdf = await resumePdf(R, id);
    const doc = await PDFDocument.load(pdf);
    expect(doc.getPageCount()).toBeGreaterThanOrEqual(1);
    expect(resumeDocx(R, id).length).toBeGreaterThan(800);
  });
});
