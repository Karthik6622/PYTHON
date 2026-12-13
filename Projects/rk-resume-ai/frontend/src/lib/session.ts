/** The login token (a signed session from our own server) is kept in this browser until the user logs out or it expires (30 days). */
const KEY = "resumenova.session";

function readPayload(token: string): { exp: number; email?: string; name?: string } | null {
  try {
    const part = token.split(".")[1];
    return JSON.parse(atob(part.replace(/-/g, "+").replace(/_/g, "/")));
  } catch { return null; }
}

export function getToken(): string {
  try {
    const t = localStorage.getItem(KEY) || "";
    if (!t) return "";
    const p = readPayload(t);
    if (!p || p.exp * 1000 < Date.now()) { localStorage.removeItem(KEY); return ""; }
    return t;
  } catch { return ""; }
}
export function setToken(token: string) { try { localStorage.setItem(KEY, token); } catch { /* private mode: the user just logs in again next time */ } }
export function signOut() { try { localStorage.removeItem(KEY); } catch { /* nothing to clear */ } }
export const isSignedIn = () => !!getToken();
export function sessionInfo(): { email?: string; name?: string } | null { const t = getToken(); return t ? readPayload(t) : null; }
