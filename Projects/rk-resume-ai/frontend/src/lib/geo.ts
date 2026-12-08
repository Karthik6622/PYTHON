export const COUNTRIES: [string, string, string][] = [
  ["IN", "India", "INR"], ["US", "United States", "USD"], ["GB", "United Kingdom", "GBP"], ["AE", "United Arab Emirates", "AED"], ["SG", "Singapore", "SGD"],
  ["AU", "Australia", "AUD"], ["CA", "Canada", "CAD"], ["DE", "Germany", "EUR"], ["FR", "France", "EUR"], ["NL", "Netherlands", "EUR"], ["IT", "Italy", "EUR"], ["ES", "Spain", "EUR"],
  ["IE", "Ireland", "EUR"], ["NZ", "New Zealand", "USD"], ["ZA", "South Africa", "USD"], ["BR", "Brazil", "USD"], ["MX", "Mexico", "USD"], ["PL", "Poland", "USD"], ["XX", "Other country", "USD"],
];

/** Display prices; the server holds the authoritative copy and ignores any amount sent by the browser. */
export const PRICES: Record<string, Record<string, number>> = {
  free: { INR: 0, USD: 0, EUR: 0, GBP: 0, AED: 0, SGD: 0, AUD: 0, CAD: 0 },
  starter: { INR: 49, USD: 2, EUR: 2, GBP: 2, AED: 8, SGD: 3, AUD: 3, CAD: 3 },
  professional: { INR: 149, USD: 5, EUR: 5, GBP: 4, AED: 19, SGD: 7, AUD: 8, CAD: 7 },
  premium: { INR: 299, USD: 9, EUR: 9, GBP: 8, AED: 35, SGD: 13, AUD: 14, CAD: 13 },
};

const TZ: Record<string, string> = { "Asia/Kolkata": "IN", "Asia/Calcutta": "IN", "Asia/Dubai": "AE", "Asia/Singapore": "SG", "Europe/London": "GB", "Europe/Berlin": "DE", "Europe/Paris": "FR", "Europe/Amsterdam": "NL", "Europe/Dublin": "IE", "Europe/Madrid": "ES", "Europe/Rome": "IT", "Australia/Sydney": "AU", "Australia/Melbourne": "AU", "America/Toronto": "CA", "America/Vancouver": "CA" };

export function detectCountry(): string {
  try {
    const saved = localStorage.getItem("rk_country");
    if (saved && COUNTRIES.some((c) => c[0] === saved)) return saved;
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (TZ[tz]) return TZ[tz];
    if (tz.startsWith("America/")) return "US";
    const region = (navigator.language.split("-")[1] || "").toUpperCase();
    if (COUNTRIES.some((c) => c[0] === region)) return region;
  } catch {}
  return "IN";
}

export const currencyOf = (country: string) => COUNTRIES.find((c) => c[0] === country)?.[2] || "USD";
export const flag = (cc: string) => (cc === "XX" ? "🌍" : String.fromCodePoint(...[...cc].map((c) => 127397 + c.charCodeAt(0))));
export function money(amount: number, currency: string) {
  try { return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: amount % 1 ? 2 : 0 }).format(amount); } catch { return `${currency} ${amount}`; }
}
