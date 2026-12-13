import { ApiError, Env } from "./types";
import { apiBase } from "./ai";

/** Voice for the mock interview: the interviewer speaks (NVIDIA Magpie text-to-speech) and the candidate answers out loud
 *  (NVIDIA Nemotron Omni speech-to-text). Both models are the same ones the Personal Partner app uses. English only. */
export const TTS_URL = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/synthesize";
export const TTS_RATE = 22050; // the endpoint rejects 24 kHz
export const STT_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning";
export const VOICES = ["Aria", "Mia", "Jason", "Leo", "Sofia", "Ray"] as const; // interviewer voices offered in the app
const CHUNK_CHARS = 450; // keeps every reply well under the endpoint's ~4 MB response limit
const MAX_SPOKEN_CHARS = 1200;
export const MAX_AUDIO_BYTES = 6 * 1024 * 1024; // about three minutes of 16 kHz mono speech

/** Remove markdown, emoji and symbols so the voice does not read them out. */
export function speakable(text: string): string {
  return String(text || "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/[*_`#>~|]+/g, "")
    .replace(/[\u{1F000}-\u{1FFFF}\u{2600}-\u{27BF}\uFE0F]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function splitForSpeech(text: string, limit = CHUNK_CHARS, max = MAX_SPOKEN_CHARS): string[] {
  const out: string[] = [];
  let current = "";
  for (let sentence of text.slice(0, max).trim().split(/(?<=[.!?])\s+/)) {
    while (sentence.length > limit) {
      const cut = Math.max(sentence.lastIndexOf(" ", limit), 1);
      if (current) { out.push(current); current = ""; }
      out.push(sentence.slice(0, cut).trim());
      sentence = sentence.slice(cut).trim();
    }
    if (!sentence) continue;
    if (current && current.length + 1 + sentence.length > limit) { out.push(current); current = sentence; }
    else current = `${current} ${sentence}`.trim();
  }
  if (current) out.push(current);
  return out.filter(Boolean);
}

/** The PCM samples of a WAV file (16-bit mono is what the speech service returns). */
export function wavPcm(bytes: Uint8Array): { rate: number; pcm: Uint8Array } {
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const tag = (o: number) => String.fromCharCode(bytes[o], bytes[o + 1], bytes[o + 2], bytes[o + 3]);
  if (bytes.length < 44 || tag(0) !== "RIFF" || tag(8) !== "WAVE") throw new ApiError(502, "voice_failed", "The voice service sent back audio that could not be played.");
  let rate = TTS_RATE, pos = 12;
  while (pos + 8 <= bytes.length) {
    const size = v.getUint32(pos + 4, true), id = tag(pos);
    if (id === "fmt ") rate = v.getUint32(pos + 12, true);
    if (id === "data") return { rate, pcm: bytes.subarray(pos + 8, Math.min(bytes.length, pos + 8 + size)) };
    pos += 8 + size + (size % 2);
  }
  throw new ApiError(502, "voice_failed", "The voice service sent back audio that could not be played.");
}
export function makeWav(parts: Uint8Array[], rate: number): Uint8Array {
  const total = parts.reduce((n, p) => n + p.length, 0);
  const out = new Uint8Array(44 + total), v = new DataView(out.buffer);
  const put = (o: number, s: string) => { for (let i = 0; i < s.length; i++) out[o + i] = s.charCodeAt(i); };
  put(0, "RIFF"); v.setUint32(4, 36 + total, true); put(8, "WAVE"); put(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); put(36, "data"); v.setUint32(40, total, true);
  let o = 44; for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}

const BUSY = [408, 409, 425, 429, 500, 502, 503, 504];
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function speakChunk(env: Env, text: string, voice: string): Promise<Uint8Array> {
  for (let attempt = 0; attempt < 5; attempt++) {
    const form = new FormData();
    form.set("text", text); form.set("language", "en-US"); form.set("voice", `Magpie-Multilingual.EN-US.${voice}`);
    form.set("encoding", "LINEAR_PCM"); form.set("sample_rate_hz", String(TTS_RATE));
    let res: Response | null = null;
    try { res = await fetch(TTS_URL, { method: "POST", headers: { Authorization: `Bearer ${env.NVIDIA_API_KEY}` }, body: form }); } catch { res = null; }
    if (res && res.ok) return new Uint8Array(await res.arrayBuffer());
    if (res && (res.status === 401 || res.status === 403)) throw new ApiError(503, "voice_unavailable", "The interviewer voice is not available right now.");
    if (res && !BUSY.includes(res.status)) throw new ApiError(502, "voice_failed", "The interviewer voice could not read that out. You can read the question on screen.");
    await sleep(700 * 2 ** attempt + Math.random() * 300); // a busy service almost always works on the next try
  }
  throw new ApiError(503, "voice_busy", "The interviewer voice is busy right now. You can read the question on screen and try the voice again in a moment.");
}

/** Turn text into spoken English (a WAV file). */
export async function synthesize(env: Env, text: string, voice: string): Promise<Uint8Array> {
  if (!env.NVIDIA_API_KEY) throw new ApiError(503, "voice_unavailable", "The interviewer voice is not available right now.");
  const chunks = splitForSpeech(speakable(text));
  if (!chunks.length) throw new ApiError(400, "invalid", "There is nothing to read aloud.");
  const name = (VOICES as readonly string[]).includes(voice) ? voice : VOICES[0];
  const parts: Uint8Array[] = [];
  let rate = TTS_RATE;
  for (let i = 0; i < chunks.length; i += 2) { // two at a time keeps long questions quick without upsetting the service
    const got = await Promise.all(chunks.slice(i, i + 2).map((c) => speakChunk(env, c, name)));
    for (const g of got) { const w = wavPcm(g); rate = w.rate; parts.push(w.pcm); }
  }
  return makeWav(parts, rate);
}

const PROMPT = "Transcribe the speech in this audio word for word, in the language that is spoken. Reply with only the transcript and nothing else. If there is no speech, reply with exactly: [no speech]";
const b64 = (bytes: Uint8Array) => { let s = ""; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000)); return btoa(s); };

/** Turn a recorded answer (a WAV file) into text. Returns "" when nobody spoke. */
export async function transcribe(env: Env, wav: Uint8Array): Promise<string> {
  if (!env.NVIDIA_API_KEY) throw new ApiError(503, "voice_unavailable", "Voice answers are not available right now. You can type your answer instead.");
  const data = b64(wav);
  const model = env.AI_VOICE_MODEL || STT_MODEL;
  const shapes = [{ type: "audio_url", audio_url: { url: `data:audio/wav;base64,${data}` } }, { type: "input_audio", input_audio: { data, format: "wav" } }];
  let lastStatus = 0;
  for (const part of shapes) {
    let res: Response | null = null;
    try {
      res = await fetch(`${apiBase(env)}/chat/completions`, {
        method: "POST", headers: { Authorization: `Bearer ${env.NVIDIA_API_KEY}`, "Content-Type": "application/json" },
        body: JSON.stringify({ model, messages: [{ role: "user", content: [{ type: "text", text: PROMPT }, part] }], temperature: 0, max_tokens: 1024, stream: false, chat_template_kwargs: { enable_thinking: false } }),
      });
    } catch { res = null; }
    if (!res) continue;
    lastStatus = res.status;
    if (res.ok) {
      const j: any = await res.json().catch(() => null);
      const text = String(j?.choices?.[0]?.message?.content ?? "").replace(/<think>[\s\S]*?<\/think>/gi, "").trim().replace(/^"|"$/g, "").trim();
      return /^\[?no speech\]?$/i.test(text) ? "" : text;
    }
  }
  throw new ApiError(lastStatus === 429 ? 503 : 502, "transcribe_failed", "We could not understand that recording. Please try again, or type your answer.");
}
