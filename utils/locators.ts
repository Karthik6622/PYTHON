import * as fs from 'fs';
import * as path from 'path';
import type { Locator, Page } from '@playwright/test';

export type Selector = { kind: string; value: string; name?: string; exact?: boolean };
export type LocatorSpec = { preferred: Selector } & Record<string, unknown>;

const FILE = path.join(__dirname, '..', 'config', 'locators.json');

export function loadLocators(): Record<string, LocatorSpec> {
  return JSON.parse(fs.readFileSync(FILE, 'utf-8'));
}

// No silent fallback: a stale locator must fail loudly so it can be analysed (and healed with approval).
export const resolve: (page: Page, s: Selector) => Locator = require('./runtime').resolve;
