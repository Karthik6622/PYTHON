"""Voices offered by the existing NVIDIA Magpie multilingual TTS integration (same lists as the AI Book Studio audiobook feature).

Nothing here is invented: the service does not publish gender or accent metadata, so none is shown. Style variants
(for example ``Aria.Calm``) exist for English only, exactly as in the audiobook generator.
"""

from __future__ import annotations

from dataclasses import dataclass

LANGUAGES = {"English (US)": "en-US", "Spanish (US)": "es-US", "French": "fr-FR", "German": "de-DE", "Hindi": "hi-IN", "Japanese": "ja-JP"}

_BASE = ["Aria", "Mia", "Jason", "Leo", "Sofia", "Ray", "Diego", "Pascal", "Isabela", "Louise"]
VOICES_BY_LANGUAGE = {
    "en-US": _BASE, "es-US": _BASE, "fr-FR": _BASE, "de-DE": _BASE,
    "hi-IN": ["Aria", "Jason", "Leo", "Sofia", "Diego", "Pascal", "Isabela", "Louise"],
    "ja-JP": ["Louise", "Isabela", "Jason", "Ray", "Pascal", "HouZhen", "Siwei", "Long"],
}
# Expressive English variants (voice id = Magpie-Multilingual.EN-US.<Name>.<Style>)
EN_STYLE_VOICES = [
    "Aria", "Aria.Calm", "Aria.Neutral", "Aria.Sad", "Mia", "Mia.Calm", "Mia.Neutral", "Jason", "Jason.Calm", "Jason.Neutral", "Jason.Happy",
    "Leo", "Leo.Calm", "Leo.Neutral", "Leo.Sad", "Sofia", "Sofia.Calm", "Sofia.Neutral", "Sofia.Fearful", "Ray", "Ray.Calm", "Ray.Neutral",
    "Ray.Fearful", "Diego", "Pascal", "Isabela", "Louise",
]


@dataclass(frozen=True)
class VoiceOption:
    name: str
    voice_id: str
    language: str
    style: str  # "" for the base voice


def voice_id(language: str, name: str) -> str:
    return f"Magpie-Multilingual.{language.upper()}.{name}"


def voice_names(language: str) -> list[str]:
    if language == "en-US":
        return list(EN_STYLE_VOICES)
    return list(VOICES_BY_LANGUAGE.get(language, []))


def resolve_voice(language: str, name: str) -> str:
    """The requested voice when the service offers it for this language, otherwise the language's first voice."""
    names = voice_names(language)
    if not names:
        raise ValueError(f"Language '{language}' is not available.")
    return name if name in names else names[0]


def list_voices(language: str) -> list[VoiceOption]:
    options = []
    for name in voice_names(language):
        base, _, style = name.partition(".")
        options.append(VoiceOption(name, voice_id(language, name), language, style))
    return options


def language_label(code: str) -> str:
    return next((label for label, value in LANGUAGES.items() if value == code), code)
