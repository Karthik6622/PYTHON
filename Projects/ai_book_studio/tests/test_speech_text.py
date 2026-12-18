"""Text hardening for the narrator and the current-plan view of the audio folder (no network)."""

from __future__ import annotations

import json

from services.audio_book import AudioFile, existing_audio, set_current_keys, split_for_speech
from services.speech_text import apply_fixes, normalize_for_speech, parse_fixes, prepare


def test_hidden_characters_inside_a_word_are_removed():
    word = "pro\u00adject pro\u200bject pro\u200dject pro\ufeffject proj\u2060ect"
    assert normalize_for_speech(word) == "project project project project project"


def test_ligatures_full_width_and_odd_spaces_become_plain_text():
    assert normalize_for_speech("the \ufb01rst of\u00a0\u2009two \uff50\uff52\uff4f\uff4a\uff45\uff43\uff54") == "the first of two project"


def test_letter_spaced_glued_and_capital_words_become_ordinary_words():
    assert normalize_for_speech("We finished the p r o j e c t today") == "We finished the project today"
    assert normalize_for_speech("the projectPlan and PowerPoint, YouTube and iPhone") == "the project Plan and Power Point, YouTube and iPhone"
    assert normalize_for_speech("the PROJECT_PLAN for the FBI and NASA") == "the project plan for the FBI and NASA"
    assert normalize_for_speech("a b and c d") == "a b and c d"  # ordinary short letters are not joined


def test_emoji_and_arrows_are_not_read_out_and_paragraphs_survive():
    assert normalize_for_speech("Step one \u27a1 go \U0001f680 now.\n\nSecond   paragraph.") == "Step one go now.\n\nSecond paragraph."


def test_the_word_list_replaces_whole_words_only(tmp_path):
    fixes = parse_fixes("project = pro-ject\n# no equals sign\nbad =\nGIF = jiff")
    assert fixes == {"project": "pro-ject", "GIF": "jiff"}
    assert apply_fixes("The Project and projects, my project's plan, a gif.", fixes) == "The pro-ject and projects, my project's plan, a jiff."
    assert prepare("A pro\u00adject plan", fixes) == "A pro-ject plan"


def test_the_narrator_receives_hardened_text():
    chunks = split_for_speech("The pro\u00adject plan is PROJECT_PLAN ready.\n\nSecond.")
    assert chunks == ["The project plan is project plan ready.", "Second."]


def _manifest(folder, keys):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text(json.dumps({k: {"title": k, "seconds": 1.0} for k in keys}), encoding="utf-8")
    for k in keys:
        (folder / f"{k}.mp3").write_bytes(b"x" * 10)


def test_audio_of_an_older_plan_is_not_listed_once_the_plan_is_known(tmp_path):
    _manifest(tmp_path, ["000_opening", "001_chapter_1", "027_chapter_1", "028_conclusion", "029_closing"])
    assert len(existing_audio(tmp_path)) == 5  # no plan known yet: everything is shown
    set_current_keys(tmp_path, ["000_opening", "001_chapter_1", "029_closing"])
    assert [a.key for a in existing_audio(tmp_path)] == ["000_opening", "001_chapter_1", "029_closing"]
    assert isinstance(existing_audio(tmp_path)[0], AudioFile)
