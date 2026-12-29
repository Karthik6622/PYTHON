"""NVIDIA Nemotron video understanding (``nvidia/nemotron-3-nano-omni-30b-a3b-reasoning``).

Integration pattern reused from the working Personal Partner app: the OpenAI-compatible NVIDIA endpoint
(``https://integrate.api.nvidia.com/v1``), images sent as ``image_url`` data URLs, thinking switched off through
``chat_template_kwargs``. The whole video is never uploaded: frames are sampled per time chunk (scene changes first,
then an even spread) and each chunk is analysed separately, so long videos stay within payload limits.
"""

from __future__ import annotations

import base64
import difflib
import json
import logging
import re
import tempfile
from pathlib import Path
from typing import Callable

from config import Settings
from models.errors import NemotronError
from models.schemas import Scene, Segment, SpeakerInfo, VideoAnalysis, VideoInfo
from utils.video_utils import detect_scene_changes, extract_frame

LOGGER = logging.getLogger("dubbing.nemotron")

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINKING_OFF = (
    {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}},
    {},
)
_FATAL = {"AuthenticationError", "PermissionDeniedError", "APIConnectionError", "APITimeoutError", "RateLimitError", "NotFoundError"}

_CHUNK_PROMPT = """You are analysing frames sampled from one section of a video (from {start:.1f}s to {end:.1f}s).
Each frame is labelled with its timestamp. Describe what is happening. Reply with ONLY a JSON object:
{{"summary": "2-3 sentences about this section",
 "scenes": [{{"start": <seconds>, "end": <seconds>, "description": "what is shown or happening"}}],
 "speakers": [{{"speaker_id": "speaker_1", "description": "who they are / how they appear"}}],
 "visible_text": ["important on-screen words, names, product or UI labels, spelled exactly"]}}
Rules: scene times must stay within {start:.1f}-{end:.1f}; describe only what is visible; do not invent dialogue; use an empty list when unsure.{context}"""

_REVIEW_PROMPT = """You are proofreading an automatic speech transcript of a video.
Video summary: {summary}
On-screen text and terms: {terms}
Scenes: {scenes}

Transcript segments (JSON):
{segments}

Fix ONLY clear recognition errors that the context proves (misspelled names, product terms, technical words, obvious homophones).
Never add, remove or reorder content and never rewrite style. Keep each text about the same length.
If a segment's speaker is clearly different from the neighbouring ones (the video shows several speakers), you may set speaker to "speaker_2", etc.
Reply with ONLY a JSON object: {{"corrections": [{{"id": <segment id>, "text": "corrected text", "speaker": "speaker_1", "reason": "short reason"}}]}}
Return {{"corrections": []}} when nothing needs fixing."""


def _extract_json(text: str) -> dict:
    text = _THINK_RE.sub("", text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object")
    return json.loads(text[start : end + 1])


def describe_error(exc: Exception) -> str:
    name = type(exc).__name__
    if name in {"AuthenticationError", "PermissionDeniedError"}:
        return "NVIDIA rejected the API key. Check NVIDIA_API_KEY in your .env file."
    if name == "APITimeoutError":
        return "NVIDIA Nemotron took too long to answer. Try again, or raise NEMOTRON_TIMEOUT_SECONDS."
    if name == "RateLimitError":
        return "NVIDIA Nemotron is busy (rate limit). Wait a moment and try again."
    if name == "NotFoundError":
        return "The Nemotron model or endpoint was not found. Check NVIDIA_MODEL and NVIDIA_BASE_URL."
    if name == "APIConnectionError":
        return "Could not reach NVIDIA. Check your internet connection and NVIDIA_BASE_URL."
    if name == "BadRequestError":
        return "NVIDIA Nemotron rejected the request (the model may be unavailable or the input too large)."
    return f"NVIDIA Nemotron request failed ({name})."


class NemotronVideoService:
    def __init__(self, settings: Settings, client=None) -> None:
        self.settings = settings
        self._client = client

    # -- client -----------------------------------------------------------
    def _get_client(self):
        if self._client is None:
            if not self.settings.nvidia_api_key:
                raise NemotronError("Add NVIDIA_API_KEY to your .env file to enable video analysis.")
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise NemotronError("The OpenAI SDK is missing. Run: pip install -r requirements.txt") from exc
            self._client = OpenAI(api_key=self.settings.nvidia_api_key, base_url=self.settings.nvidia_base_url, max_retries=0, timeout=self.settings.nemotron_timeout)
        return self._client

    def _chat(self, content: list[dict] | str, max_tokens: int = 2048) -> str:
        client = self._get_client()
        messages = [{"role": "user", "content": content}]
        last: Exception | None = None
        for options in _THINKING_OFF:
            try:
                response = client.chat.completions.create(
                    model=self.settings.nemotron_model, messages=messages, temperature=0.2, top_p=0.95,
                    max_tokens=max_tokens, stream=False, **options,
                )
                text = response.choices[0].message.content if response.choices else None
                if isinstance(text, str) and text.strip():
                    return text
                last = NemotronError("The model returned an empty reply.")
            except Exception as exc:
                last = exc
                if type(exc).__name__ in _FATAL:
                    break
        if isinstance(last, NemotronError):
            raise last
        raise NemotronError(describe_error(last or RuntimeError())) from last

    def _chat_json(self, content, max_tokens: int = 2048) -> dict:
        for attempt in range(2):
            text = self._chat(content, max_tokens)
            try:
                return _extract_json(text)
            except (ValueError, json.JSONDecodeError):
                LOGGER.warning("Nemotron reply was not valid JSON (attempt %d)", attempt + 1)
        raise NemotronError("Nemotron did not return structured JSON. Please try again.")

    # -- frame sampling -------------------------------------------------------
    def plan_frames(self, duration: float, scene_changes: list[float]) -> list[list[float]]:
        """Chunks of frame timestamps: every chunk gets scene-change frames first, then an even spread."""
        chunk = self.settings.chunk_seconds
        per_chunk = self.settings.frames_per_chunk
        chunks: list[list[float]] = []
        start = 0.0
        while start < duration - 0.05:
            end = min(start + chunk, duration)
            span = end - start
            wanted = max(2, min(per_chunk, int(span // 5) + 1))
            picks = [t for t in scene_changes if start <= t < end]
            if len(picks) > wanted // 2:
                step = len(picks) / max(wanted // 2, 1)
                picks = [picks[int(i * step)] for i in range(max(wanted // 2, 1))]
            fill = max(wanted - len(picks), 1)
            even = [start + span * (i + 0.5) / fill for i in range(fill)]
            stamps = sorted({round(min(t, max(end - 0.1, 0)), 2) for t in picks + even})
            chunks.append(stamps[:per_chunk])
            start = end
        return chunks

    # -- analysis ------------------------------------------------------------
    def analyze(self, video: VideoInfo, transcript: list[Segment] | None = None, progress: Callable[[float, str], None] | None = None, cancel=None) -> VideoAnalysis:
        progress = progress or (lambda fraction, message: None)
        path = Path(video.path)
        progress(0.0, "Detecting scene changes")
        scenes_at = detect_scene_changes(path, cancel=cancel)
        chunks = self.plan_frames(video.duration, scenes_at)
        total_frames = sum(len(c) for c in chunks)
        LOGGER.info("Analysing %d chunk(s), %d frames, %d scene changes", len(chunks), total_frames, len(scenes_at))

        summaries: list[str] = []
        scenes: list[Scene] = []
        speakers: dict[str, str] = {}
        terms: list[str] = []
        analysed = 0
        with tempfile.TemporaryDirectory(prefix="frames_") as tmp:
            for index, stamps in enumerate(chunks):
                if cancel:
                    cancel.check()
                start = 0.0 if index == 0 else index * self.settings.chunk_seconds
                end = min((index + 1) * self.settings.chunk_seconds, video.duration)
                content: list[dict] = [{"type": "text", "text": ""}]
                for stamp in stamps:
                    frame = extract_frame(path, stamp, Path(tmp) / f"f_{index}_{stamp}.jpg", self.settings.frame_width)
                    url = "data:image/jpeg;base64," + base64.b64encode(frame.read_bytes()).decode("ascii")
                    content.append({"type": "text", "text": f"Frame at {stamp:.1f}s:"})
                    content.append({"type": "image_url", "image_url": {"url": url}})
                context = ""
                if transcript:
                    lines = [f"[{s.start:.1f}s] {s.text}" for s in transcript if s.end > start and s.start < end][:40]
                    if lines:
                        context = "\nSpoken words in this section (for context only):\n" + "\n".join(lines)
                content[0]["text"] = _CHUNK_PROMPT.format(start=start, end=end, context=context)
                data = self._chat_json(content)
                analysed += len(stamps)
                summaries.append(str(data.get("summary", "")).strip())
                for raw in data.get("scenes", []) or []:
                    try:
                        s, e = float(raw["start"]), float(raw["end"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    s, e = max(start, min(s, end)), max(start, min(e, end))
                    if e > s and str(raw.get("description", "")).strip():
                        scenes.append(Scene(round(s, 2), round(e, 2), str(raw["description"]).strip()))
                for raw in data.get("speakers", []) or []:
                    if isinstance(raw, dict) and raw.get("speaker_id"):
                        speakers.setdefault(str(raw["speaker_id"]), str(raw.get("description", "")).strip())
                for term in data.get("visible_text", []) or []:
                    if isinstance(term, str) and term.strip() and term.strip() not in terms:
                        terms.append(term.strip())
                progress(analysed / total_frames, f"Analysed {analysed} of {total_frames} frames")

        scenes.sort(key=lambda s: s.start)
        return VideoAnalysis(
            video_summary=self._merge_summaries(summaries),
            scenes=scenes,
            speakers=[SpeakerInfo(k, v) for k, v in speakers.items()],
            visible_text=terms[:60],
            frames_analyzed=analysed,
            model=self.settings.nemotron_model,
        )

    def _merge_summaries(self, summaries: list[str]) -> str:
        summaries = [s for s in summaries if s]
        if len(summaries) <= 1:
            return summaries[0] if summaries else ""
        try:
            text = self._chat(
                "Combine these section summaries of one video into a single summary of at most 4 sentences. Reply with the summary only.\n\n"
                + "\n".join(f"Section {i + 1}: {s}" for i, s in enumerate(summaries)),
                max_tokens=400,
            )
            return _THINK_RE.sub("", text).strip()
        except NemotronError:
            LOGGER.warning("Summary merge failed; joining section summaries instead")
            return " ".join(summaries)

    # -- transcript review -----------------------------------------------------
    def review_transcript(self, segments: list[Segment], analysis: VideoAnalysis | None, progress: Callable[[float, str], None] | None = None, cancel=None) -> tuple[list[Segment], list[str]]:
        """Use the video context to fix clear recognition errors. Returns (segments, notes).

        Safety net: a correction is applied only when it stays close to the recognised text, so the model cannot invent dialogue.
        """
        progress = progress or (lambda fraction, message: None)
        notes: list[str] = []
        by_id = {s.id: s for s in segments}
        summary = analysis.video_summary if analysis else ""
        terms = ", ".join(analysis.visible_text[:40]) if analysis else ""
        scene_text = " | ".join(f"{s.start:.0f}-{s.end:.0f}s {s.description}" for s in (analysis.scenes[:20] if analysis else []))
        batch_size = 40
        for offset in range(0, len(segments), batch_size):
            if cancel:
                cancel.check()
            batch = segments[offset : offset + batch_size]
            payload = json.dumps([{"id": s.id, "start": round(s.start, 1), "speaker": s.speaker, "text": s.text} for s in batch], ensure_ascii=False)
            data = self._chat_json(_REVIEW_PROMPT.format(summary=summary or "n/a", terms=terms or "n/a", scenes=scene_text or "n/a", segments=payload), max_tokens=3000)
            for item in data.get("corrections", []) or []:
                if not isinstance(item, dict):
                    continue
                seg = by_id.get(item.get("id"))
                new_text = " ".join(str(item.get("text", "")).split())
                if seg is None or not new_text:
                    continue
                if new_text != seg.text:
                    ratio = difflib.SequenceMatcher(None, seg.text.lower(), new_text.lower()).ratio()
                    length = len(new_text) / max(len(seg.text), 1)
                    if ratio >= 0.7 and 0.7 <= length <= 1.4:
                        notes.append(f"Segment {seg.id}: '{seg.text}' -> '{new_text}' ({item.get('reason', 'context')})")
                        seg.text, seg.words = new_text, []
                    else:
                        LOGGER.info("Rejected a large rewrite of segment %s", seg.id)
                speaker = str(item.get("speaker", "")).strip()
                if re.fullmatch(r"speaker_\d+", speaker):
                    seg.speaker = speaker
            progress(min(offset + batch_size, len(segments)) / len(segments), f"Reviewed {min(offset + batch_size, len(segments))} of {len(segments)} segments")
        return segments, notes
