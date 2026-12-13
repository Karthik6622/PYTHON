import { ApiError, DB, Env, nowIso, uid } from "./types";
import { applyRefund, grantPurchase, planById, priceFor } from "./credits";
import { Backend, Store, mutate, view } from "./store";
import { syncDirectory } from "./accounts";

const hex = (buf: ArrayBuffer) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

export async function hmacHex(secret: string, message: string): Promise<string> {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(message)));
}

/** Constant-time string comparison. */
export function safeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

export const configured = (env: Env) => !!(env.RAZORPAY_KEY_ID && env.RAZORPAY_KEY_SECRET);

async function rz(env: Env, method: string, path: string, body?: unknown): Promise<any> {
  if (!configured(env)) throw new ApiError(503, "payments_unavailable", "Payments are temporarily unavailable. Please try again shortly.");
  const res = await fetch(`https://api.razorpay.com/v1${path}`, {
    method,
    headers: { Authorization: "Basic " + btoa(`${env.RAZORPAY_KEY_ID}:${env.RAZORPAY_KEY_SECRET}`), "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401) throw new ApiError(401, "payment_auth_failed", "We could not reach the payment service. Please try again shortly.");
  if (!res.ok) throw new ApiError(500, "payment_provider_error", "The payment provider returned an error. Please try again.");
  return res.json();
}

/** Step 1 — the price comes from the server-side price table, never from the request. Minimum 100 minor units (paise/cents). */
export async function createOrder(env: Env, store: Store, userId: string, planId: string, currency = "INR") {
  const plan = planById(planId);
  currency = String(currency || "INR").toUpperCase();
  const price = priceFor(planId, currency);
  if (!plan || !plan.active || plan.price_inr <= 0 || price === null) throw new ApiError(400, "invalid_plan", "That package is not available in this currency.");
  const amount = Math.round(price * 100);
  if (amount < 100) throw new ApiError(400, "invalid_amount", "Amount must be at least 100 minor units.");
  let data: any;
  try {
    data = await rz(env, "POST", "/orders", { amount, currency, receipt: `rk_${userId.slice(0, 8)}_${Date.now()}`.slice(0, 40), notes: { user_id: userId, plan_id: plan.id } });
  } catch (e) {
    if (currency !== "INR" && e instanceof ApiError && e.status === 500) throw new ApiError(400, "currency_unavailable", `Payments in ${currency} are not enabled on this store yet. Please choose INR, or contact support.`);
    throw e;
  }
  await mutate(store, "order created", (db) => {
    db.orders[data.id] = { id: data.id, razorpay_order_id: data.id, user_id: userId, plan_id: plan.id, amount_paise: amount, currency, credits: plan.credits, status: "created", created_at: nowIso() };
  }, ["billing"]);
  return { order_id: data.id, amount, currency, key_id: env.RAZORPAY_KEY_ID, plan: { id: plan.id, name: plan.name } };
}

/** QA account only (gated by the caller): credits are granted without any payment, still through the normal ledger. */
export async function grantTestCredits(store: Store, userId: string, planId: string) {
  const plan = planById(planId);
  if (!plan || !plan.active || plan.price_inr <= 0) throw new ApiError(400, "invalid_plan", "That package is not available.");
  const id = `test_${uid()}`;
  await mutate(store, "test credits", (db) => {
    const order = { id, razorpay_order_id: id, user_id: userId, plan_id: plan.id, amount_paise: 0, currency: "INR", credits: plan.credits, status: "created", created_at: nowIso() };
    db.orders[id] = order;
    grantPurchase(db, order, `${id}_pay`);
  }, ["billing", "users"]);
  return { test_mode: true, status: "paid", credits: plan.credits };
}

function recordPayment(db: DB, order: any, rp: any) {
  const status = ({ captured: "paid", authorized: "pending", failed: "failed", refunded: "refunded", created: "created" } as any)[rp.status] || "pending";
  let pay = db.payments[rp.id];
  if (!pay) pay = db.payments[rp.id] = { id: rp.id, razorpay_payment_id: rp.id, user_id: order.user_id, order_id: order.id, amount_paise: Number(rp.amount || 0), currency: rp.currency || "INR", method: String(rp.method || "").slice(0, 30), status, created_at: nowIso() };
  else if (!["refunded", "partially_refunded"].includes(pay.status)) pay.status = status;
  return pay;
}

/** Step 3 — verify HMAC-SHA256(order_id|payment_id) AND the real payment at Razorpay before granting anything. */
/** After a sale: keep the shared directory (plan) and the owner's revenue totals in step. */
async function noteSale(base: Backend | undefined, store: Store, userId: string, amountPaise: number) {
  if (!base) return;
  const u = await view(store, (db) => db.users[userId], ["users"]);
  if (u) await syncDirectory(base, u);
  if (amountPaise > 0) await mutate(base.global, "sale", (db) => { db.stats.paid_payments = (db.stats.paid_payments || 0) + 1; db.stats.revenue_paise = (db.stats.revenue_paise || 0) + amountPaise; }, ["stats"]);
}

export async function verifyPayment(env: Env, store: Store, userId: string, orderId: string, paymentId: string, signature: string, base?: Backend) {
  if (!orderId || !paymentId || !signature) throw new ApiError(400, "missing_fields", "razorpay_order_id, razorpay_payment_id and razorpay_signature are required.");
  const order = await view(store, (db) => db.orders[orderId]);
  if (!order || order.user_id !== userId) throw new ApiError(404, "order_not_found", "We could not find that order.");
  const expected = await hmacHex(env.RAZORPAY_KEY_SECRET, `${orderId}|${paymentId}`);
  if (!safeEqual(expected, signature)) throw new ApiError(400, "bad_signature", "Payment verification failed. If money was deducted, it will be reconciled automatically.");
  let rp = await rz(env, "GET", `/payments/${encodeURIComponent(paymentId)}`);
  if (rp.order_id !== order.razorpay_order_id || Number(rp.amount) !== order.amount_paise || rp.currency !== order.currency) throw new ApiError(400, "payment_mismatch", "The payment does not match this order.");
  if (rp.status === "authorized") rp = await rz(env, "POST", `/payments/${encodeURIComponent(paymentId)}/capture`, { amount: order.amount_paise, currency: order.currency }).catch(() => rp);
  if (rp.status === "failed") {
    await mutate(store, "payment failed", (db) => { recordPayment(db, db.orders[orderId], rp); db.orders[orderId].status = "failed"; });
    throw new ApiError(402, "payment_failed", "The payment did not go through. You have not been charged.");
  }
  const out = await mutate(store, "payment verified", (db) => {
    const o = db.orders[orderId];
    recordPayment(db, o, rp);
    if (rp.status === "captured") return { status: "paid", granted: grantPurchase(db, o, paymentId) };
    o.status = "pending";
    return { status: "pending", granted: false };
  });
  if (out.granted) await noteSale(base, store, userId, order.amount_paise);
  return out;
}

/** Razorpay tells us about a payment; the order's notes (set when we created it) say which user's folder to update. */
export async function handleWebhook(env: Env, base: Backend, raw: string, signature: string, eventId: string) {
  if (!env.RAZORPAY_WEBHOOK_SECRET || !signature || !safeEqual(await hmacHex(env.RAZORPAY_WEBHOOK_SECRET, raw), signature)) throw new ApiError(400, "bad_signature", "Invalid webhook signature.");
  const payload = JSON.parse(raw);
  const id = eventId || (await hmacHex("event", raw));
  const fresh = await mutate(base.global, "webhook seen", (db) => {
    if (db.webhook_events[id]) return false;
    db.webhook_events[id] = nowIso();
    const keys = Object.keys(db.webhook_events); if (keys.length > 2000) for (const k of keys.slice(0, keys.length - 2000)) delete db.webhook_events[k]; // keep the list short
    return true;
  }, ["stats"]);
  if (!fresh) return { ok: true, duplicate: true };
  const ev = payload.event as string;
  const pay = payload.payload?.payment?.entity || {};
  const orderId = String(pay.order_id || payload.payload?.order?.entity?.id || "");
  let userId = String(pay.notes?.user_id || payload.payload?.order?.entity?.notes?.user_id || "");
  if (!userId && orderId) userId = String((await rz(env, "GET", `/orders/${encodeURIComponent(orderId)}`).catch(() => null))?.notes?.user_id || "");
  if (!userId && payload.payload?.refund?.entity?.payment_id) {
    const p = await rz(env, "GET", `/payments/${encodeURIComponent(payload.payload.refund.entity.payment_id)}`).catch(() => null);
    userId = String(p?.notes?.user_id || "") || String((p?.order_id && (await rz(env, "GET", `/orders/${encodeURIComponent(p.order_id)}`).catch(() => null))?.notes?.user_id) || "");
  }
  if (!userId) return { ok: true, ignored: true };
  const store = base.user(userId);
  let sold = 0;
  const out = await mutate(store, "webhook " + String(ev).slice(0, 30), (db) => {
    if (["payment.captured", "order.paid", "payment.authorized", "payment.failed"].includes(ev) && pay.order_id) {
      const order = db.orders[pay.order_id];
      if (order && Number(pay.amount) === order.amount_paise) {
        recordPayment(db, order, pay);
        if (["payment.captured", "order.paid"].includes(ev) && pay.status === "captured") { if (grantPurchase(db, order, pay.id)) sold = order.amount_paise; }
        else if (ev === "payment.failed") order.status = "failed";
      }
    } else if (["refund.processed", "refund.created", "payment.refunded"].includes(ev)) {
      const ref = payload.payload?.refund?.entity || {};
      const p = db.payments[ref.payment_id || pay.id];
      if (p) applyRefund(db, p, Number(ref.amount ?? pay.amount_refunded ?? p.amount_paise));
    }
    return { ok: true };
  });
  await noteSale(base, store, userId, sold);
  return out;
}