import * as fs from 'fs';
import * as path from 'path';
import type { Locator, Page } from '@playwright/test';
import { loadLocators, resolve } from './locators';
import { Pages } from '../pages';

const rt: any = require('./runtime');
const ROOT = path.join(__dirname, '..');
const FIND_TIMEOUT_MS = Number(process.env.FIND_TIMEOUT || 20) * 1000;

function readJson(name: string): any {
  const file = path.join(ROOT, 'config', name);
  return fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, 'utf-8')) : {};
}

export class App {
  readonly page: Page;
  readonly baseUrl: string;
  readonly testCaseId: string;
  readonly steps: Record<string, unknown>[] = [];
  readonly consoleLog: string[] = [];
  readonly warnings: string[] = [];
  readonly fallbacks: Record<string, unknown> = {};
  failure: Record<string, unknown> = {};
  view = '';
  readonly pages: Pages;
  private readonly specs = loadLocators();
  private readonly views = readJson('views.json');
  private readonly auth = readJson('auth.json');
  private readonly resolved: Record<string, any> = {};

  constructor(page: Page, baseUrl: string, testCaseId: string) {
    this.page = page;
    this.baseUrl = baseUrl.replace(/\/+$/, '') + '/';
    this.testCaseId = testCaseId;
    this.pages = new Pages(this);
    page.setDefaultTimeout(FIND_TIMEOUT_MS);
    page.on('console', (m) => {
      if (m.type() === 'error' || m.type() === 'warning') this.consoleLog.push(`${m.type()}: ${m.text().slice(0, 300)}`);
    });
    page.on('pageerror', (e) => this.consoleLog.push(`pageerror: ${String(e).slice(0, 300)}`));
  }

  /** Substitute {{env:NAME}} placeholders from the environment (values never appear in code or reports). */
  val(text: string): string {
    return text.replace(/\{\{env:([A-Za-z_][A-Za-z0-9_]*)\}\}/g, (_m, name: string) => {
      const value = process.env[name];
      if (value === undefined) throw new Error(`Environment variable ${name} is not set`);
      return value;
    });
  }

  /** The element's selector: the one that was verified to match exactly one element in this step (see step()). */
  locator(key: string): Locator {
    const spec = this.specs[key];
    if (!spec) throw new Error(`Unknown element key: ${key}`);
    const chosen = this.resolved[key];
    if (!chosen) return resolve(this.page, spec.preferred);
    let found = resolve(this.page, chosen.selector);
    if (chosen.narrow) found = found.locator('visible=true');
    return chosen.narrow === 'first' ? found.first() : found;
  }

  private async resolveKey(key: string, wait: boolean): Promise<void> {
    const spec = this.specs[key];
    if (!spec) throw new Error(`Unknown element key: ${key}`);
    this.resolved[key] = await rt.findSelector(this.page, key, spec, this.fallbacks, wait);
    if (wait) await rt.reveal(this.page, spec, this.locator(key));
  }

  private startUrl(): string {
    const start = String(this.views.start_url || '');
    const pathname = start ? new URL(start).pathname : '/';
    return new URL(pathname.replace(/^\/+/, ''), this.baseUrl).toString();
  }

  async goto(target: string): Promise<void> {
    const url = /^https?:\/\//.test(target) ? target : new URL(target.replace(/^\/+/, ''), this.baseUrl).toString();
    await rt.openPage(this.page, url, this.warnings);
  }

  async signIn(): Promise<void> {
    const user = this.auth.username_env || 'TEST_APP_USERNAME';
    const pass = this.auth.password_env || 'TEST_APP_PASSWORD';
    if (!['env_credentials', 'login_workflow'].includes(this.auth.mode) || !process.env[user] || !process.env[pass]) {
      throw new Error(`This test needs a signed-in session: set the credential variables ${user} and ${pass}`);
    }
    const problem = await rt.signIn(this.page, process.env[user], process.env[pass], this.auth, this.startUrl(), this.warnings);
    if (problem) throw new Error(problem);
  }

  /** Put a fresh browser on a discovered view: open (and sign in when needed), then repeat the recorded clicks. */
  async openView(key: string, retry = true): Promise<void> {
    const view = (this.views.views || {})[key];
    if (!view) { await this.goto('/'); return; }
    if (view.signed_in) await this.signIn();
    else await rt.openPage(this.page, this.startUrl(), this.warnings);
    for (const recorded of view.steps || []) {
      if (!(await rt.clickControl(this.page, recorded))) throw new Error(`Could not reach the '${view.name || key}' view: the control '${recorded.label}' was not found`);
    }
    if (!(await rt.arrived(this.page, view))) {
      // a replay that landed elsewhere (a click on a page that was still rendering) is repeated once from a fresh page
      if (retry) { await this.openView(key, false); return; }
      this.warnings.push(`The '${view.name || key}' view could not be confirmed by its headings ${JSON.stringify(view.headings)}.`);
    }
    this.view = key;
  }

  async settle(maxMs = 4000): Promise<void> {
    await rt.settle(this.page, maxMs, 600);
  }

  async select(locator: Locator, label: string): Promise<void> {
    await rt.selectOption(this.page, locator, label);
    await this.settle();
  }

  /** Click like a person: a styled control that is not 'actionable' is clicked by force, then through the DOM. */
  async click(locator: Locator, double = false): Promise<void> {
    await rt.forceClick(locator, double);
    await this.settle();
  }

  async check(locator: Locator, checked = true): Promise<void> {
    await rt.forceCheck(locator, checked);
    await this.settle();
  }

  async step(description: string, meta: { action?: string; element?: string }, body: () => Promise<void>): Promise<void> {
    const record: Record<string, unknown> = { index: this.steps.length + 1, description, action: meta.action || '', element: meta.element || '', status: 'running' };
    this.steps.push(record);
    try {
      if (meta.element) {
        if (meta.action === 'expect_hidden') await this.resolveKey(meta.element, false).catch(() => undefined);
        else await this.resolveKey(meta.element, true);
      }
      await body();
      record.status = 'passed';
    } catch (error) {
      record.status = 'failed';
      record.error = String((error as Error).message || error).slice(0, 1500);
      this.failure = { step: record.index, action: meta.action || '', element: meta.element || '', error: record.error };
      throw error;
    }
  }

  async finish(failed: boolean): Promise<void> {
    const folder = path.join(ROOT, 'reports', 'evidence', this.testCaseId);
    fs.mkdirSync(folder, { recursive: true });
    fs.writeFileSync(path.join(folder, 'steps.json'), JSON.stringify(this.steps, null, 2));
    if (Object.keys(this.fallbacks).length) fs.writeFileSync(path.join(folder, 'fallbacks.json'), JSON.stringify(this.fallbacks, null, 2));
    if (!failed) return;
    const info: Record<string, unknown> = { test_case_id: this.testCaseId, console: this.consoleLog.slice(-20), view: this.view, warnings: this.warnings.slice(-5), ...this.failure };
    try {
      info.url = this.page.url();
      info.title = await this.page.title();
      fs.writeFileSync(path.join(folder, 'dom.html'), (await this.page.content()).slice(0, 500000));
      await this.page.screenshot({ path: path.join(folder, 'screenshot.png') });
    } catch (error) {
      info.evidence_error = String(error).slice(0, 200);
    }
    fs.writeFileSync(path.join(folder, 'failure.json'), JSON.stringify(info, null, 2));
  }
}
