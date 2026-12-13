import { ApiFailure, config } from "./api";
import { getToken } from "./session";

/** Browser side of the voice mock interview: play the interviewer's voice, and record the candidate's spoken answer as a 16 kHz mono WAV. */

export const INTERVIEWER_VOICES = [
  { id: "Jason", label: "Jason · calm, professional (male)" },
  { id: "Aria", label: "Aria · warm, clear (female)" },
  { id: "Leo", label: "Leo · steady (male)" },
  { id: "Sofia", label: "Sofia · friendly (female)" },
  { id: "Ray", label: "Ray · deep (male)" },
  { id: "Mia", label: "Mia · bright (female)" },
];
export const MAX_ANSWER_SECONDS = 180;

export const voiceSupported = () => typeof window !== "undefined" && typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices?.getUserMedia;

async function call(path: string, init: RequestInit): Promise<Response> {
  const token = getToken();
  let res: Response;
  try { res = await fetch(`${config.apiUrl}/api${path}`, { ...init, headers: { ...(init.headers as Record<string, string>), ...(token ? { Authorization: `Bearer ${token}` } : {}) } }); }
  catch { throw new ApiFailure(0, "network", "We could not reach the server. Please check your internet connection."); }
  if (!res.ok) {
    let code = "error", message = "Something went wrong. Please try again.";
    try { const j = await res.json(); code = j?.error?.code || code; message = j?.error?.message || message; } catch { /* keep the default */ }
    throw new ApiFailure(res.status, code, message);
  }
  return res;
}

const cache = new Map<string, string>(); // spoken lines already fetched in this tab (replaying a question costs nothing)
export async function fetchSpeech(text: string, voice: string): Promise<string> {
  const key = `${voice}|${text}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const res = await call("/voice/speak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, voice }) });
  const url = URL.createObjectURL(await res.blob());
  if (cache.size > 40) { for (const [k, v] of cache) { URL.revokeObjectURL(v); cache.delete(k); if (cache.size <= 30) break; } }
  cache.set(key, url);
  return url;
}

/** Plays one spoken line at a time. A new line (or stop()) cuts off the one before it. */
export class Speaker {
  private audio: HTMLAudioElement | null = null;
  private token = 0;
  async say(text: string, voice: string, onState?: (s: "loading" | "playing" | "done" | "blocked") => void): Promise<void> {
    this.stop();
    const mine = ++this.token;
    onState?.("loading");
    const url = await fetchSpeech(text, voice);
    if (mine !== this.token) return; // a newer line took over while this one was loading
    const a = new Audio(url);
    this.audio = a;
    await new Promise<void>((resolve) => {
      a.onended = () => { onState?.("done"); resolve(); };
      a.onerror = () => { onState?.("done"); resolve(); };
      a.play().then(() => onState?.("playing")).catch(() => { onState?.("blocked"); resolve(); }); // the browser may need a tap before it plays sound
    });
  }
  stop() { this.token++; if (this.audio) { this.audio.pause(); this.audio = null; } }
}

/** Records the microphone until stop() is called. */
export class AnswerRecorder {
  private rec: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private chunks: Blob[] = [];
  async start(): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
    this.chunks = [];
    this.rec = new MediaRecorder(this.stream);
    this.rec.ondataavailable = (e) => { if (e.data.size) this.chunks.push(e.data); };
    this.rec.start(250);
  }
  stop(): Promise<Blob> {
    return new Promise((resolve) => {
      const rec = this.rec;
      const done = () => { this.stream?.getTracks().forEach((t) => t.stop()); this.stream = null; resolve(new Blob(this.chunks, { type: rec?.mimeType || "audio/webm" })); };
      if (!rec || rec.state === "inactive") return done();
      rec.onstop = done;
      rec.stop();
    });
  }
  cancel() { try { if (this.rec && this.rec.state !== "inactive") { this.rec.onstop = null; this.rec.stop(); } } catch { /* already stopped */ } this.stream?.getTracks().forEach((t) => t.stop()); this.stream = null; this.chunks = []; }
}

/** Convert whatever the browser recorded (webm, mp4...) into a small 16 kHz mono 16-bit WAV. */
export async function toWav16k(blob: Blob): Promise<Blob> {
  const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
  try {
    const decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
    const rate = 16000;
    const off = new OfflineAudioContext(1, Math.max(1, Math.ceil(decoded.duration * rate)), rate);
    const src = off.createBufferSource(); src.buffer = decoded; src.connect(off.destination); src.start();
    const pcm = (await off.startRendering()).getChannelData(0);
    const out = new DataView(new ArrayBuffer(44 + pcm.length * 2));
    const put = (o: number, s: string) => { for (let i = 0; i < s.length; i++) out.setUint8(o + i, s.charCodeAt(i)); };
    put(0, "RIFF"); out.setUint32(4, 36 + pcm.length * 2, true); put(8, "WAVE"); put(12, "fmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
    out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); put(36, "data"); out.setUint32(40, pcm.length * 2, true);
    for (let i = 0; i < pcm.length; i++) out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, pcm[i])) * 0x7fff, true);
    return new Blob([out.buffer], { type: "audio/wav" });
  } finally { void ctx.close(); }
}

export async function transcribeAnswer(recording: Blob): Promise<string> {
  const wav = await toWav16k(recording);
  const res = await call("/voice/transcribe", { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav });
  return String((await res.json())?.text || "");
}
