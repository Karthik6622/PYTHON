import { afterEach, describe, expect, it, vi } from "vitest";
import { makeWav, speakable, splitForSpeech, synthesize, transcribe, wavPcm } from "../src/voice";
import { Env } from "../src/types";

const env = { NVIDIA_API_KEY: "nv" } as Env;
afterEach(() => vi.unstubAllGlobals());

const wavOf = (samples: number, rate = 22050) => makeWav([new Uint8Array(samples * 2).fill(7)], rate);

describe("interview voice", () => {
  it("cleans text so the voice never reads out symbols", () => {
    expect(speakable("**Tell me** about `yourself` 😀 — see [this](http://x.y)\n\n```code```")).toBe("Tell me about yourself — see this");
  });

  it("splits long questions into sentence-sized pieces", () => {
    const text = "This is a sentence about a project. ".repeat(40);
    const parts = splitForSpeech(text);
    expect(parts.length).toBeGreaterThan(1);
    expect(parts.every((p) => p.length <= 450)).toBe(true);
    expect(splitForSpeech("x".repeat(1000)).every((p) => p.length <= 450)).toBe(true);
  });

  it("writes and reads WAV files", () => {
    const w = wavPcm(wavOf(100, 22050));
    expect(w.rate).toBe(22050);
    expect(w.pcm.length).toBe(200);
    expect(() => wavPcm(new Uint8Array(60))).toThrow();
  });

  it("speaks with the documented NVIDIA Magpie form, joins the pieces and retries a busy service", async () => {
    const forms: Record<string, string>[] = [];
    let busy = 1;
    vi.stubGlobal("fetch", vi.fn(async (url: any, init: any) => {
      expect(String(url)).toContain("invocation.api.nvcf.nvidia.com/v1/audio/synthesize");
      expect(init.headers.Authorization).toBe("Bearer nv");
      if (busy-- > 0) return new Response("{}", { status: 429 });
      forms.push(Object.fromEntries((init.body as any).entries()) as any);
      return new Response(wavOf(50) as unknown as BodyInit);
    }));
    vi.spyOn(globalThis, "setTimeout").mockImplementation(((fn: any) => { fn(); return 0 as any; }) as any);
    const wav = await synthesize(env, "Hello there. " + "Tell me about a hard project you led. ".repeat(20), "Jason");
    expect(forms[0]).toMatchObject({ language: "en-US", voice: "Magpie-Multilingual.EN-US.Jason", encoding: "LINEAR_PCM", sample_rate_hz: "22050" });
    expect(forms.length).toBeGreaterThan(1);
    expect(wavPcm(wav).pcm.length).toBe(forms.length * 100);
    vi.restoreAllMocks();
  });

  it("falls back to the default voice for an unknown name, and says so clearly when the service refuses", async () => {
    let seen = "";
    vi.stubGlobal("fetch", vi.fn(async (_u: any, init: any) => { seen = String((init.body as FormData).get("voice")); return new Response(wavOf(10) as unknown as BodyInit); }));
    await synthesize(env, "Hi.", "Robot");
    expect(seen).toBe("Magpie-Multilingual.EN-US.Aria");
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 401 })));
    await expect(synthesize(env, "Hi.", "Aria")).rejects.toMatchObject({ code: "voice_unavailable" });
  });

  it("turns a recording into text, trying the second audio format when the first is refused", async () => {
    const shapes: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_u: any, init: any) => {
      const body = JSON.parse(init.body);
      const part = body.messages[0].content[1];
      shapes.push(part.type);
      if (part.type === "audio_url") return new Response("{}", { status: 400 });
      return Response.json({ choices: [{ message: { content: "<think>hmm</think>\"I led the migration.\"" } }] });
    }));
    expect(await transcribe(env, wavOf(1000))).toBe("I led the migration.");
    expect(shapes).toEqual(["audio_url", "input_audio"]);
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ choices: [{ message: { content: "[no speech]" } }] })));
    expect(await transcribe(env, wavOf(1000))).toBe("");
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 500 })));
    await expect(transcribe(env, wavOf(1000))).rejects.toMatchObject({ code: "transcribe_failed" });
  });
});
