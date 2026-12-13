/** The part of Cloudflare D1 (the built-in database) that we use. */
export interface D1Like {
  prepare(sql: string): { bind(...v: unknown[]): any; first<T = any>(): Promise<T | null>; all<T = any>(): Promise<{ results: T[] }>; run(): Promise<{ meta: { changes?: number } }> };
  batch(stmts: any[]): Promise<any[]>;
}

export interface Env {
  DB?: D1Like; // Cloudflare D1 database (binding "DB"): where accounts and data are stored, no outside key needed
  GOOGLE_CLIENT_ID?: string; GOOGLE_CLIENT_SECRET?: string; // "Continue with Google" (optional; the button appears when both are set)
  GITHUB_CLIENT_ID?: string; GITHUB_CLIENT_SECRET?: string; // "Continue with GitHub" (optional)
  AUTH_SECRET: string; // signs login tokens (long random string); never leaves the server
  ADMIN_PASSWORD?: string; // first-login password for the ADMIN_EMAILS accounts (they cannot be registered on the sign-up page)
  TEST_ACCOUNT_PASSWORD?: string; // first-login password for the TEST_ACCOUNT_EMAIL account
  NVIDIA_API_KEY: string;
  AI_BASE_URL?: string;
  AI_MODEL?: string;
  AI_MODEL_FAST?: string;
  AI_MODEL_PREMIUM?: string;
  AI_VISION_MODEL?: string;
  AI_VOICE_MODEL?: string; // speech-to-text for voice answers (default: Nemotron 3 Nano Omni)
  // AI Interview Studio: all model choices live here and in ai.ts, never in route code
  NVIDIA_BASE_URL?: string; // defaults to AI_BASE_URL, then https://integrate.api.nvidia.com/v1
  NVIDIA_INTERVIEW_MODEL?: string; // question generation, project analysis, answer feedback
  NVIDIA_CHAT_MODEL?: string; // fast conversational model for Ask Interview AI
  RAZORPAY_KEY_ID: string;
  RAZORPAY_KEY_SECRET: string;
  RAZORPAY_WEBHOOK_SECRET?: string;
  GITHUB_DB_TOKEN: string;
  GITHUB_DB_REPO: string; // owner/repo (must be PRIVATE)
  GITHUB_DB_PATH?: string; // legacy single-file database (read once for migration)
  GITHUB_DB_DIR?: string; // folder for the split database files, default "data"
  ADZUNA_APP_ID?: string; // optional: adds local job listings (India/US/UK...) to the job radar
  ADZUNA_APP_KEY?: string;
  GITHUB_DB_BRANCH?: string;
  ADMIN_EMAILS?: string;
  TEST_ACCOUNT_EMAIL?: string;
  ALLOWED_ORIGIN?: string;
  DEV_MEMORY_DB?: string; // "1" = throw-away in-memory database for LOCAL development only
  DEV_TIER?: string; // with DEV_MEMORY_DB: start new local users on this plan tier (0-3)
}

export interface User {
  id: string; email: string; name: string; created_at: string;
  tier: number; plan: string; balance: number; expires_at: string | null; free_ats: number; free_applies?: number; free_ai?: number; free_dl?: number; free_interviews?: number; country?: string;
}

export interface Creds { pw: string; recovery: string; valid_after: number; ver?: number; fails: number; locked_until: number; updated_at: string }
export interface DirectoryEntry { id: string; email: string; name: string; created_at: string; tier: number; plan: string }

export interface DB {
  users: Record<string, User>;
  creds: Record<string, Creds>;
  directory: Record<string, DirectoryEntry>;
  stats: Record<string, number>;
  resumes: Record<string, any>;
  analyses: Record<string, any>;
  matches: Record<string, any>;
  naukri: Record<string, any>;
  versions: Record<string, any>;
  improve: Record<string, any>;
  interviews: Record<string, any>;
  feedback: Record<string, any>;
  jobs: Record<string, any>;
  jds: Record<string, any>;
  orders: Record<string, any>;
  payments: Record<string, any>;
  ledger: any[];
  audit: any[];
  ai_log: any[];
  webhook_events: Record<string, string>;
  admins: string[];
}

export const emptyDB = (): DB => ({
  users: {}, creds: {}, directory: {}, stats: {}, resumes: {}, analyses: {}, matches: {}, naukri: {}, versions: {}, improve: {}, interviews: {}, feedback: {}, jobs: {}, jds: {},
  orders: {}, payments: {}, ledger: [], audit: [], ai_log: [], webhook_events: {}, admins: [],
});

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public extra: Record<string, unknown> = {}) {
    super(message);
  }
}

export const uid = () => crypto.randomUUID();
export const nowIso = () => new Date().toISOString();
