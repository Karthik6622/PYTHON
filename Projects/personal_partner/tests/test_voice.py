import io
import wave

import pytest

from src import voice


def _wav(frames: int = 160) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16000)
        writer.writeframes(b"\x00\x00" * frames)
    return buffer.getvalue()


def test_speakable_text_removes_markdown_and_emoji():
    text = "**Correction:** No correction needed ✓\n---\nHey love 😊 [link](http://x.y) `code`"
    cleaned = voice.speakable_text(text)
    assert "*" not in cleaned and "---" not in cleaned and "😊" not in cleaned and "http" not in cleaned
    assert "Hey love" in cleaned and "link" in cleaned


def test_split_for_speech_respects_limit():
    text = "This is a sentence. " * 30 + "word " * 100
    chunks = voice.split_for_speech(text)
    assert chunks and all(len(chunk) <= voice.TTS_CHUNK_CHARS for chunk in chunks)
    assert sum(len(c) for c in chunks) <= voice.TTS_MAX_CHARS


def test_merge_wav_joins_frames():
    merged = voice.merge_wav([_wav(100), _wav(50)])
    with wave.open(io.BytesIO(merged), "rb") as reader:
        assert reader.getnframes() == 150


def test_transcribe_prefers_nvidia(monkeypatch):
    monkeypatch.setattr(voice, "_nvidia_transcribe", lambda wav: "hello there")
    monkeypatch.setattr(voice, "_whisper_transcribe", lambda wav: pytest.fail("Whisper should not be used"))
    assert voice.transcribe_audio(_wav()) == "hello there"


def test_transcribe_falls_back_to_whisper(monkeypatch):
    def broken(wav):
        raise voice.VoiceError("nvidia down")

    monkeypatch.setattr(voice, "_nvidia_transcribe", broken)
    monkeypatch.setattr(voice, "groq_configured", lambda: True)
    monkeypatch.setattr(voice, "_whisper_transcribe", lambda wav: "from whisper")
    assert voice.transcribe_audio(_wav()) == "from whisper"


def test_transcribe_reports_nvidia_error_without_groq_key(monkeypatch):
    def broken(wav):
        raise voice.VoiceError("nvidia down")

    monkeypatch.setattr(voice, "_nvidia_transcribe", broken)
    monkeypatch.setattr(voice, "groq_configured", lambda: False)
    with pytest.raises(voice.VoiceError, match="nvidia down"):
        voice.transcribe_audio(_wav())


def test_transcribe_rejects_empty_audio():
    with pytest.raises(voice.VoiceError):
        voice.transcribe_audio(b"")


def test_transcribe_fast_prefers_whisper(monkeypatch):
    monkeypatch.setattr(voice, "groq_configured", lambda: True)
    monkeypatch.setattr(voice, "_whisper_transcribe", lambda wav: "fast whisper")
    monkeypatch.setattr(voice, "_nvidia_transcribe", lambda wav: pytest.fail("NVIDIA should not be tried first"))
    assert voice.transcribe_audio(_wav(), fast=True) == "fast whisper"


def test_transcribe_fast_falls_back_to_nvidia(monkeypatch):
    def broken(wav):
        raise voice.VoiceError("whisper down")

    monkeypatch.setattr(voice, "groq_configured", lambda: True)
    monkeypatch.setattr(voice, "_whisper_transcribe", broken)
    monkeypatch.setattr(voice, "_nvidia_transcribe", lambda wav: "from nvidia")
    assert voice.transcribe_audio(_wav(), fast=True) == "from nvidia"


def test_clean_transcript_handles_thinking_and_silence():
    assert voice._clean_transcript("<think>hmm</think>Hi there") == "Hi there"
    assert voice._clean_transcript("[no speech]") == ""


def test_voice_for_partner(monkeypatch):
    monkeypatch.setattr(voice, "_configured", lambda name, default="": "")
    assert voice.voice_for({"mode": "Romantic", "partner": "Boyfriend"}) == "Jason"
    assert voice.voice_for({"mode": "Normal"}) == "Aria"


def test_synthesize_requires_nvidia_key(monkeypatch):
    monkeypatch.setattr(voice, "_configured", lambda name, default="": "")
    with pytest.raises(voice.VoiceError, match="NVIDIA_API_KEY"):
        voice.synthesize_speech("Hello there.")


def test_speech_language_follows_the_script():
    assert voice.speech_language("Hello, how was your day?") == "en-US"
    assert voice.speech_language("Hi 😊 thanks!") == "en-US"
    with pytest.raises(voice.VoiceError, match="English only"):
        voice.speech_language("नमस्ते, आप कैसे हैं?")


class _Reply:
    def __init__(self, status: int = 200, content: bytes = b"", body: dict | None = None) -> None:
        self.status_code, self.content, self._body = status, content, body

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def test_synthesize_posts_the_documented_form_and_joins_chunks(monkeypatch):
    calls: list[dict] = []

    def fake_post(url, headers=None, files=None, timeout=None):
        calls.append({"url": url, "headers": headers, "fields": {k: v[1] for k, v in files.items()}})
        return _Reply(content=_wav(100))

    monkeypatch.setattr(voice, "_configured", lambda name, default="": "nvapi-abcdefghijkl" if name == "NVIDIA_API_KEY" else default)
    monkeypatch.setattr(voice.httpx, "post", fake_post)
    text = "This is a sentence for the voice. " * 20
    audio = voice.synthesize_speech(text, "Jason")
    assert len(calls) >= 2  # long replies are spoken in several requests
    first = calls[0]
    assert first["url"].endswith("/v1/audio/synthesize") and first["headers"]["Authorization"] == "Bearer nvapi-abcdefghijkl"
    assert first["fields"]["language"] == "en-US" and first["fields"]["voice"] == "Magpie-Multilingual.EN-US.Jason"
    assert first["fields"]["encoding"] == "LINEAR_PCM" and first["fields"]["sample_rate_hz"] == "22050"
    with wave.open(io.BytesIO(audio), "rb") as reader:
        assert reader.getnframes() == 100 * len(calls)


def test_synthesize_retries_server_errors_and_hides_the_key(monkeypatch):
    key = "nvapi-abcdefghijkl"
    replies = [_Reply(500, body={"error": {"message": "Internal server error."}}), _Reply(content=_wav(40))]
    monkeypatch.setattr(voice, "_configured", lambda name, default="": key if name == "NVIDIA_API_KEY" else default)
    monkeypatch.setattr(voice.time, "sleep", lambda s: None)
    monkeypatch.setattr(voice.httpx, "post", lambda *a, **k: replies.pop(0))
    assert voice.synthesize_speech("Hello there.")
    monkeypatch.setattr(voice.httpx, "post", lambda *a, **k: _Reply(401, body={"error": {"message": f"bad {key}"}}))
    with pytest.raises(voice.VoiceError) as info:
        voice.synthesize_speech("Hello again.")  # different text: identical replies are now served from the cache
    assert "rejected the API key" in str(info.value) and key not in str(info.value)
