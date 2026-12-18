"""Text hardening for the narrator: what is sent to the voice must be plain, ordinary words.

Voices fall back to spelling a word out ("p, r, o, j, e, c, t") when the text they receive is not an ordinary word: a hidden character in
the middle of it (soft hyphen, zero-width space and joiners that PDF and Word files leave behind), letters separated by spaces, a ligature
or full-width form, glued words ("projectPlan", "project_plan") or a word written in capitals. ``normalize_for_speech`` removes all of that.
Words that are still said wrongly can be listed in ``pronunciations.txt`` (``word = how to say it``, one per line) and are replaced
everywhere before the text is spoken.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from config import DATA_DIR

FIXES_FILE = DATA_DIR / "pronunciations.txt"

# characters that are invisible but break a word for a speech engine
_INVISIBLE = dict.fromkeys(
    [0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x180E, *range(0x200B, 0x2010), *range(0x202A, 0x202F), *range(0x2060, 0x2070), 0xFE0E, 0xFE0F, 0xFEFF, 0xFFFC],
    None,
)
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2212\u2043\uFE63\uFF0D"), "-")
_LETTER_SPACED = re.compile(r"(?<![A-Za-z'’])(?:[A-Za-z] ){3,}[A-Za-z](?![A-Za-z'’])")  # "p r o j e c t"
_ALL_CAPS = re.compile(r"(?<![A-Za-z0-9])[A-Z]{5,}(?![A-Za-z0-9])")  # "PROJECT" (a short acronym such as FBI or NASA is left alone)
_CAPS_RUN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2,}(?:[ \t]+[A-Z]{2,})+(?![A-Za-z0-9])")  # "PROJECT PLAN", "KEY TAKEAWAYS"


def _quiet_caps(match: re.Match[str]) -> str:
    """A run of capital words is a shouted phrase or a heading, not acronyms, when it holds a long word or three or more words."""
    run = match.group(0)
    words = run.split()
    return run.lower() if len(words) >= 3 or any(len(w) >= 5 for w in words) else run
_GLUED = re.compile(r"(?<=[a-z]{3})(?=[A-Z][a-z])")  # "projectPlan" -> "project Plan" ("YouTube" and "iPhone" are left alone)
_SYMBOLS = re.compile(r"[\u2190-\u2BFF\u2600-\u27BF\U0001F000-\U0001FAFF]")  # arrows, dingbats, emoji and pictographs


def normalize_for_speech(text: str) -> str:
    """The same text with everything removed that makes a voice spell a word or stumble."""
    if not text:
        return text
    text = unicodedata.normalize("NFKC", text)  # ligatures (fi, fl), full-width letters, non-breaking and thin spaces
    text = text.translate(_INVISIBLE).translate(_DASHES)
    text = _SYMBOLS.sub(" ", text)
    text = text.replace("\u00b0", " degrees ").replace("_", " ")
    text = _LETTER_SPACED.sub(lambda m: m.group(0).replace(" ", ""), text)
    text = _GLUED.sub(" ", text)
    text = _CAPS_RUN.sub(_quiet_caps, text)
    text = _ALL_CAPS.sub(lambda m: m.group(0).lower(), text)
    text = re.sub(r"[^\S\n]+", " ", text)
    return re.sub(r" ?\n ?", "\n", text).strip()


# ------------------------------------------------------------------ word list
def parse_fixes(text: str) -> dict[str, str]:
    fixes: dict[str, str] = {}
    for line in (text or "").splitlines():
        word, sep, say = line.partition("=")
        word, say = word.strip(), say.strip()
        if sep and word and say and len(word) <= 60 and len(say) <= 80:
            fixes[word] = say
    return fixes


@lru_cache(maxsize=4)
def _cached(path: str, stamp: float) -> dict[str, str]:
    try:
        return parse_fixes(Path(path).read_text(encoding="utf-8"))
    except OSError:
        return {}


def load_fixes(path: Path | None = None) -> dict[str, str]:
    target = path or FIXES_FILE
    try:
        stamp = target.stat().st_mtime
    except OSError:
        return {}
    return _cached(str(target), stamp)


def save_fixes(text: str, path: Path | None = None) -> int:
    target = path or FIXES_FILE
    fixes = parse_fixes(text)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(f"{w} = {s}" for w, s in fixes.items()) + ("\n" if fixes else ""), encoding="utf-8")
    return len(fixes)


def apply_fixes(text: str, fixes: dict[str, str]) -> str:
    """Replace each listed word wherever it appears as a whole word (any capitalisation; the replacement is used as written)."""
    for word, say in fixes.items():
        text = re.sub(rf"(?<![\w'’]){re.escape(word)}(?![\w'’])", say.replace("\\", "\\\\"), text, flags=re.I)
    return text


def prepare(text: str, fixes: dict[str, str] | None = None) -> str:
    """Normalise, then apply the user's word list (the list in ``pronunciations.txt`` unless one is given)."""
    cleaned = normalize_for_speech(text)
    fixes = load_fixes() if fixes is None else fixes
    return apply_fixes(cleaned, fixes) if fixes else cleaned


__all__ = ["FIXES_FILE", "apply_fixes", "load_fixes", "normalize_for_speech", "parse_fixes", "prepare", "save_fixes"]
