import { ApiError, DB, User, nowIso, uid } from "./types";

export const COSTS: Record<string, number> = { ats_detailed: 1, job_match: 1, optimize: 1, naukri: 1, apply_pack: 1, improve: 1, interview: 1 };

export const FEATURES: Record<string, number> = {
  ats_basic: 0, ats_detailed: 1, job_match: 1, download_pdf: 1, premium_templates: 1,
  optimize: 2, naukri: 2, download_docx: 2, builder_ai: 2,
  advanced_match: 3, version_history: 3,
};
export const PLAN_FOR_TIER = ["free", "starter", "professional", "premium"];

export const PLANS = [
  { id: "free", name: "Free", price_inr: 0, credits: 0, tier: 0, expiry_days: 0, active: true, features: ["2 AI-reviewed ATS checks", "Free Resume Improver fixes", "3 ATS templates"] },
  { id: "starter", name: "Starter", price_inr: 49, credits: 5, tier: 1, expiry_days: 365, active: true, features: ["5 credits for AI actions", "AI-reviewed and job-match ATS checks",   "AI fit check on any live job", "All premium resume templates", "Unlimited AI writing help in the builder", "PDF downloads"] },
    { id: "professional", name: "Professional", price_inr: 149, credits: 20, tier: 2, expiry_days: 365, active: true, features: ["20 credits for AI actions", "Everything in Starter", "AI resume rewrites with before/after", "Naukri Profile Builder", "PDF and DOCX downloads"] },
  { id: "premium", name: "Premium", price_inr: 299, credits: 50, tier: 3, expiry_days: 365, active: true, features: ["50 credits — lowest price per credit", "Everything in Professional", "Advanced job matching", "Resume version history"] },
];
export const POLICY = "1 credit = 1 AI improvement. Credits are valid for 365 days from your latest purchase. If an AI operation fails, the credit is returned automatically. Payments are one-time; there is no subscription.";

export const planById = (id: string) => PLANS.find((p) => p.id === id);

/** Display prices per currency (major units). Razorpay must have international payments enabled for non-INR currencies. */
export const PRICES: Record<string, Record<string, number>> = {
  starter: { INR: 49, USD: 2, EUR: 2, GBP: 2, AED: 8, SGD: 3, AUD: 3, CAD: 3 },
  professional: { INR: 149, USD: 5, EUR: 5, GBP: 4, AED: 19, SGD: 7, AUD: 8, CAD: 7 },
  premium: { INR: 299, USD: 9, EUR: 9, GBP: 8, AED: 35, SGD: 13, AUD: 14, CAD: 13 },
};
export const CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED", "SGD", "AUD", "CAD"];
export const COUNTRIES: [string, string, string][] = [
  ["IN", "India", "INR"], ["US", "United States", "USD"], ["GB", "United Kingdom", "GBP"], ["AE", "United Arab Emirates", "AED"], ["SG", "Singapore", "SGD"],
  ["AU", "Australia", "AUD"], ["CA", "Canada", "CAD"], ["DE", "Germany", "EUR"], ["FR", "France", "EUR"], ["NL", "Netherlands", "EUR"], ["IT", "Italy", "EUR"], ["ES", "Spain", "EUR"],
  ["IE", "Ireland", "EUR"], ["NZ", "New Zealand", "USD"], ["ZA", "South Africa", "USD"], ["BR", "Brazil", "USD"], ["MX", "Mexico", "USD"], ["PL", "Poland", "USD"], ["XX", "Other country", "USD"],
];
export const priceFor = (planId: string, currency: string): number | null => PRICES[planId]?.[currency] ?? null;

export function creditsValid(u: User): boolean {
  return !u.expires_at || new Date(u.expires_at).getTime() > Date.now();
}
export const effectiveBalance = (u: User) => (creditsValid(u) ? u.balance : 0);

export function requireFeature(u: User, feature: string): void {
  const need = FEATURES[feature];
  if (u.tier < need) throw new ApiError(402, "upgrade_required", `This feature needs the ${PLAN_FOR_TIER[need][0].toUpperCase() + PLAN_FOR_TIER[need].slice(1)} plan or higher.`, { feature, required_plan: PLAN_FOR_TIER[need] });
}

const hasLedger = (db: DB, userId: string, type: string, ref: string) => db.ledger.some((l) => l.user_id === userId && l.type === type && l.ref === ref);
const addLedger = (db: DB, userId: string, type: string, change: number, ref: string, balance: number) =>
  db.ledger.push({ id: uid(), user_id: userId, type, change, ref, balance_after: balance, at: nowIso() });

/** Take credits for an operation. Idempotent per (user, ref): a repeated reference never charges twice. */
export function spend(db: DB, u: User, operation: string, ref: string, amount?: number): number {
  const cost = amount ?? COSTS[operation] ?? 0;
  if (!cost || hasLedger(db, u.id, "spend", ref)) return cost;
  if (!creditsValid(u) && u.balance > 0) throw new ApiError(402, "credits_expired", "Your credits have expired. Please buy a new package.");
  if (u.balance < cost) throw new ApiError(402, "insufficient_credits", "You do not have enough credits for this action.", { balance: u.balance, needed: cost });
  u.balance -= cost;
  addLedger(db, u.id, "spend", -cost, ref, u.balance);
  return cost;
}

/** Return credits for an operation that failed. Only once, and only if it was charged. */
export function restore(db: DB, u: User, ref: string): void {
  const spent = db.ledger.find((l) => l.user_id === u.id && l.type === "spend" && l.ref === ref);
  if (!spent || hasLedger(db, u.id, "restore", ref)) return;
  u.balance += -spent.change;
  addLedger(db, u.id, "restore", -spent.change, ref, u.balance);
}

export function useFreeAts(db: DB, u: User, ref: string): void {
  if (hasLedger(db, u.id, "free_ats", ref)) return; // idempotent: a retried write must not use a second free check
  if (u.free_ats <= 0) throw new ApiError(402, "free_limit_reached", "You have used your 2 free ATS analyses. Buy a package for more.", { required_plan: "starter" });
  u.free_ats -= 1;
  addLedger(db, u.id, "free_ats", 0, ref, u.balance);
}
export function restoreFreeAts(db: DB, u: User, ref: string): void {
  const i = db.ledger.findIndex((l) => l.user_id === u.id && l.type === "free_ats" && l.ref === ref);
  if (i >= 0) { db.ledger.splice(i, 1); u.free_ats += 1; }
}

/** A free allowance kept on the user record (for example one free interview session). Idempotent per ref, like useFreeAts. */
export type FreeField = "free_interviews";
const FREE_DEFAULT: Record<FreeField, number> = { free_interviews: 1 };
export function useFreeUnit(db: DB, u: User, ref: string, field: FreeField): void {
  if (hasLedger(db, u.id, "free:" + field, ref)) return;
  if ((u[field] ?? FREE_DEFAULT[field]) <= 0) throw new ApiError(402, "free_limit_reached", "You have used your free interview session. Buy credits to create more.", { required_plan: "starter" });
  u[field] = (u[field] ?? FREE_DEFAULT[field]) - 1;
  addLedger(db, u.id, "free:" + field, 0, ref, u.balance);
}
export function restoreFreeUnit(db: DB, u: User, ref: string, field: FreeField): void {
  const i = db.ledger.findIndex((l) => l.user_id === u.id && l.type === "free:" + field && l.ref === ref);
  if (i >= 0) { db.ledger.splice(i, 1); u[field] = (u[field] ?? FREE_DEFAULT[field]) + 1; }
}

/** Grant credits for a VERIFIED payment. Returns false if this payment was already granted. */
export function grantPurchase(db: DB, order: any, paymentId: string): boolean {
  if (hasLedger(db, order.user_id, "purchase", paymentId)) return false;
  const u = db.users[order.user_id];
  const plan = planById(order.plan_id)!;
  const expiry = new Date(Date.now() + (plan.expiry_days || 365) * 86400_000).toISOString();
  u.balance = effectiveBalance(u) + order.credits;
  u.expires_at = expiry;
  if (plan.tier > u.tier) { u.tier = plan.tier; u.plan = plan.id; }
  order.status = "paid";
  addLedger(db, u.id, "purchase", order.credits, paymentId, u.balance);
  return true;
}

/** Reverse a full refund: take back the credits (never below zero) and recompute the tier from remaining paid orders. */
export function applyRefund(db: DB, payment: any, refundedPaise: number): void {
  const order = db.orders[payment.order_id];
  const full = refundedPaise >= payment.amount_paise;
  payment.refunded_paise = Math.min(refundedPaise, payment.amount_paise);
  payment.status = full ? "refunded" : "partially_refunded";
  if (!order || !full) return;
  const ref = `refund:${payment.razorpay_payment_id}`;
  if (hasLedger(db, payment.user_id, "refund", ref)) return;
  const u = db.users[payment.user_id];
  order.status = "refunded";
  u.balance = Math.max(0, u.balance - order.credits);
  addLedger(db, u.id, "refund", -order.credits, ref, u.balance);
  const best = Math.max(0, ...Object.values(db.orders).filter((o: any) => o.user_id === u.id && o.status === "paid").map((o: any) => planById(o.plan_id)!.tier));
  u.tier = best;
  u.plan = PLAN_FOR_TIER[best];
}
