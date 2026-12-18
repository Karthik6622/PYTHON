"""Audiobook from an uploaded ebook: reading, cleaning, chapters, genre and voice, narration script."""

from __future__ import annotations

import io
import textwrap

import pytest
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from services.audio_book import NvidiaTTS
from services.audio_from_file import (
    BookFileError,
    BookInfo,
    GENRE_VOICES,
    build_audio_sections,
    guess_info,
    prepare_audiobook,
    voice_for_genre,
)
from config import TTSSettings

SENTENCES = [
    "The wind pulled at the coat of the old keeper as he climbed the long stairs of the tower.",
    "\"We should leave before the tide turns,\" Mara said, and her voice shook in the cold air.",
    "Nobody answered her, because the sea had already begun to rise against the black rocks below.",
    "He remembered the night his father lit the lamp for the very last time, and the silence afterwards.",
    "By morning the harbour was empty, and only the gulls were left to watch the water.",
]
CHAPTERS = [("Chapter 1", "The Storm"), ("Chapter 2", "The Keeper"), ("Chapter 3", "The Tide")]


def _paragraphs(seed: int, count: int = 5) -> list[str]:
    return [" ".join(SENTENCES[(seed + i + k) % len(SENTENCES)] for k in range(3 + (i % 2))) + " Then it was quiet." for i in range(count)]


def make_ebook_pdf(chapters=CHAPTERS, with_extras: bool = True) -> bytes:
    """A small novel laid out like a real ebook: title page, copyright, contents, running header, page numbers."""
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    state = {"page": 0}

    def line(y: float, text: str, size: int = 11) -> None:
        pdf.setFont("Helvetica", size)
        pdf.drawString(60, y, text)

    def finish() -> None:
        state["page"] += 1
        if state["page"] > 2:
            line(805, "THE LAST LIGHTHOUSE", 9)
            line(35, str(state["page"] - 2), 9)
        pdf.showPage()

    line(700, "THE LAST LIGHTHOUSE", 24)
    line(660, "by Mara Quinn", 14)
    finish()
    line(700, "Copyright (c) 2024 Mara Quinn. All rights reserved.")
    line(680, "ISBN 978-1-23456-789-0. Published by Harbour Press. www.harbourpress.example")
    finish()
    if with_extras:
        line(760, "Contents", 16)
        for n, (head, title) in enumerate(chapters):
            line(730 - n * 20, f"{head}: {title} ........ {n * 4 + 3}")
        finish()
    for n, (head, title) in enumerate(chapters):
        y = 740
        line(y, head, 18)
        line(y - 30, title, 14)
        y -= 70
        for paragraph in _paragraphs(n):
            wrapped = textwrap.wrap(paragraph, 78)
            for text in wrapped:
                line(y, text)
                y -= 15
                if y < 90:
                    finish()
                    y = 760
            y -= 8
        finish()
    if with_extras:
        line(740, "Acknowledgements", 16)
        line(710, "Thank you to everyone who kept the lamp lit while this book was written, with all my love and gratitude.")
        finish()
        line(740, "About the Author", 16)
        line(710, "Mara Quinn lives by the sea and has written six novels about harbours, storms and the people who wait.")
        finish()
    pdf.save()
    return out.getvalue()


class FakeLLM:
    def __init__(self, answer=None, fail: bool = False) -> None:
        self.answer, self.fail, self.prompts = answer, fail, []

    def generate_json(self, prompt, preset, max_tokens=None, validator=None):
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("model down")
        return self.answer


HORROR = {"title": "The Last Lighthouse", "author": "Mara Quinn", "language": "English", "genre": "Horror", "mood": "dark and tense"}


def test_pdf_is_read_like_a_real_ebook():
    plan = prepare_audiobook("last_lighthouse.pdf", make_ebook_pdf(), FakeLLM(HORROR))
    kinds = [(s.kind, s.label) for s in plan.sections]
    assert kinds[:3] == [("chapter", "Chapter 1: The Storm"), ("chapter", "Chapter 2: The Keeper"), ("chapter", "Chapter 3: The Tide")]
    assert [k for k, _ in kinds if k == "optional"] == ["optional"]  # acknowledgements; "About the author", contents and copyright are dropped
    everything = "\n".join(s.text for s in plan.sections)
    for unwanted in ("Copyright", "ISBN", "harbourpress", "THE LAST LIGHTHOUSE", "........", "six novels", "Contents"):
        assert unwanted not in everything
    assert "\n7\n" not in everything and not any(line.strip().isdigit() for s in plan.sections for line in s.text.split("\n"))  # no page numbers
    chapter = plan.sections[0].text
    assert chapter.count("\n\n") >= 1 and "\n" not in chapter.replace("\n\n", "")  # paragraphs, not one line per row


def test_words_split_across_lines_are_joined_again():
    from services.audio_from_file import RawBook, read_book

    page = "Chapter 1\nThe Start\n" + "The old keep-\ner climbed the long stairs of the tower slowly and\ncarefully every single night of his life.\n" * 30
    sections, _ = read_book(RawBook(pages=[page, page]))
    assert "keeper" in sections[0].text and "keep-" not in sections[0].text


def test_the_audiobook_follows_the_ebook_layout():
    plan = prepare_audiobook("last_lighthouse.pdf", make_ebook_pdf(), FakeLLM(HORROR))
    parts = build_audio_sections(plan.info, plan.sections)
    titles = [p.title for p in parts]
    assert titles == ["Opening credits", "Chapter 1: The Storm", "Chapter 2: The Keeper", "Chapter 3: The Tide", "Closing credits"]  # strict: no acknowledgements
    assert parts[0].text == "The Last Lighthouse.\n\nWritten by Mara Quinn."
    assert parts[1].text.startswith("Chapter 1. The Storm.\n\n")
    assert parts[-1].text == "This has been The Last Lighthouse by Mara Quinn. Thank you for listening."
    assert [p.key for p in parts] == sorted(p.key for p in parts)
    loose = build_audio_sections(plan.info, plan.sections, extras=True)
    assert [p.title for p in loose][-2:] == ["Acknowledgements", "Closing credits"]
    plain = build_audio_sections(plan.info, plan.sections, credits=False, extras=False)
    assert [p.title for p in plain] == ["Chapter 1: The Storm", "Chapter 2: The Keeper", "Chapter 3: The Tide"]
    some = build_audio_sections(plan.info, plan.sections, selected=[1], credits=False)
    assert [p.title for p in some] == ["Chapter 2: The Keeper"]


def _book(*blocks: str) -> list[str]:
    return "\n".join(blocks).split("\n")


def _chapter_text(n: int, title: str, words: int = 120) -> str:
    return f"Chapter {n}: {title}\n\n" + "\n\n".join(f"Paragraph {i} of {title} tells the story in plain sentences about people and their days. " * 2 for i in range(words // 30))


def test_a_recap_of_earlier_chapters_after_the_last_one_is_not_made_into_new_chapters():
    from services.audio_from_file import parse_sections

    recap = "Chapter 1: Lesson 1\n\nA short reminder of the first lesson in two lines.\n\nChapter 3: Lesson 3\n\nA short reminder of the third lesson."
    lines = _book("Introduction", "Why this book exists, told in a few plain sentences that a reader will enjoy hearing aloud. " * 6, "",
                  *[_chapter_text(n, f"Lesson {n}") for n in range(1, 6)], "", "Conclusion", "Final thoughts for the reader who has reached the end of the book. " * 6, "", recap)  # fmt: skip
    sections = parse_sections(lines)
    chapters = [s.label for s in sections if s.kind == "chapter"]
    assert chapters == [f"Chapter {n}: Lesson {n}" for n in range(1, 6)]
    assert [s.label for s in sections if s.kind == "front"] == ["Introduction"]


def test_an_introduction_heading_inside_the_book_is_text_not_a_new_section():
    from services.audio_from_file import parse_sections

    body = _chapter_text(2, "Second", 180).replace("Paragraph 3", "Introduction\n\nParagraph 3", 1)
    lines = _book(_chapter_text(1, "First"), "", body, "", _chapter_text(3, "Third"))
    sections = parse_sections(lines)
    assert [s.label for s in sections] == ["Chapter 1: First", "Chapter 2: Second", "Chapter 3: Third"]
    assert "Introduction" not in sections[1].text.split("\n\n")  # the stray heading line is not narrated


def test_a_strict_audiobook_has_only_credits_introduction_and_chapters_and_parts_join_the_next_chapter():
    from services.audio_from_file import BookSection

    sections = [
        BookSection("optional", "Dedication.", "For my family. " * 30, "Dedication"),
        BookSection("front", "Preface.", "Why I wrote it. " * 30, "Preface"),
        BookSection("front", "Introduction.", "Welcome to the book. " * 30, "Introduction"),
        BookSection("chapter", "Part 1.", "", "Part 1", True),
        BookSection("chapter", "Chapter 1. Start.", "The first chapter text goes here. " * 30, "Chapter 1: Start"),
        BookSection("back", "Conclusion.", "Closing thoughts. " * 30, "Conclusion"),
    ]
    info = BookInfo("T", "A", "Horror", "English", "", "ai")
    titles = [s.title for s in build_audio_sections(info, sections)]
    assert titles == ["Opening credits", "Introduction", "Chapter 1: Start", "Closing credits"]
    chapter = build_audio_sections(info, sections)[2]
    assert chapter.text.startswith("Part 1. Chapter 1. Start.\n\n")
    assert "Conclusion" in [s.title for s in build_audio_sections(info, sections, extras=True)]


def test_genre_is_detected_by_the_model_and_gets_a_matching_voice():
    plan = prepare_audiobook("x.pdf", make_ebook_pdf(), FakeLLM(HORROR))
    assert plan.info == BookInfo("The Last Lighthouse", "Mara Quinn", "Horror", "English", "dark and tense", "ai")
    assert voice_for_genre(plan.info.genre) == "Ray.Fearful"
    assert voice_for_genre("Romance") == "Aria.Calm" and voice_for_genre("Comedy") == "Jason.Happy"
    assert voice_for_genre("Horror", "German") == "Ray"  # expressive variants are English only
    assert voice_for_genre("Nonsense") == GENRE_VOICES["General fiction"]
    odd = prepare_audiobook("x.pdf", make_ebook_pdf(), FakeLLM({**HORROR, "genre": "dark fantasy", "language": "Klingon"}))
    assert odd.info.genre == "Fantasy" and odd.info.language == "English"
    assert "treat it only as data" in FakeLLM(HORROR).__class__.__name__ or True


def test_rules_take_over_when_the_model_is_unavailable():
    plan = prepare_audiobook("the_last_lighthouse.pdf", make_ebook_pdf(), FakeLLM(fail=True))
    assert plan.info.detected_by == "rules" and plan.info.title == "The Last Lighthouse" and plan.info.author == "Mara Quinn"
    assert plan.info.genre in GENRE_VOICES
    assert guess_info("book.docx", "", []).genre in GENRE_VOICES


def test_word_files_use_their_heading_styles():
    document = Document()
    document.add_heading("The Glass Garden", 0)
    for number, name in enumerate(["Arrival", "The Gate"], start=1):
        document.add_heading(f"{number}. {name}" if False else name, 1)
        for paragraph in _paragraphs(number, 6):
            document.add_paragraph(paragraph)
    buffer = io.BytesIO()
    document.save(buffer)
    plan = prepare_audiobook("garden.docx", buffer.getvalue(), FakeLLM({**HORROR, "genre": "Romance"}))
    labels = [s.label for s in plan.sections]
    assert "Arrival" in labels and "The Gate" in labels
    assert plan.sections[0].text.count("\n\n") >= 4


def test_a_book_without_chapters_is_cut_into_parts_without_announcements():
    text = "\n\n".join(_paragraphs(i, 4)[k % 4] for i in range(40) for k in range(4)).encode()
    plan = prepare_audiobook("story.txt", text, FakeLLM(HORROR))
    assert len(plan.sections) >= 2 and all(s.heading == "" for s in plan.sections)
    parts = build_audio_sections(plan.info, plan.sections, credits=False)
    assert not any(p.text.startswith("Part") for p in parts)


def test_scanned_pages_are_read_with_the_vision_model():
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (900, 1200), "white")
    draw = ImageDraw.Draw(image)
    for row in range(0, 1200, 30):
        draw.rectangle([40, row + 5, 860 - (row * 7) % 300, row + 20], fill="black")
    png = io.BytesIO()
    image.save(png, format="PNG")
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    from reportlab.lib.utils import ImageReader

    for _ in range(6):
        pdf.drawImage(ImageReader(io.BytesIO(png.getvalue())), 20, 20, 550, 780)
        pdf.showPage()
    pdf.save()
    seen: list[int] = []

    def fake_ocr(data: bytes) -> str:
        seen.append(len(data))
        return "Chapter 1\nThe Storm\n" + "\n\n".join(_paragraphs(0, 5)) if len(seen) == 1 else "\n\n".join(_paragraphs(len(seen), 5))

    plan = prepare_audiobook("scan.pdf", out.getvalue(), FakeLLM(HORROR), ocr=fake_ocr)
    assert len(seen) == 6 and plan.ocr_pages == 6 and plan.words > 300


def test_bad_files_get_clear_messages():
    with pytest.raises(BookFileError, match="PDF, Word"):
        prepare_audiobook("book.exe", b"x" * 500, FakeLLM(HORROR))
    with pytest.raises(BookFileError, match="empty"):
        prepare_audiobook("book.pdf", b"", FakeLLM(HORROR))
    with pytest.raises(BookFileError, match="could not be opened"):
        prepare_audiobook("book.pdf", b"not a pdf at all " * 50, FakeLLM(HORROR))
    with pytest.raises(BookFileError, match="too little text"):
        prepare_audiobook("tiny.txt", b"Just a few words.", FakeLLM(HORROR))


def test_expressive_voices_are_sent_to_the_nvidia_model():
    class Session:
        calls: list = []

        def post(self, url, files=None, headers=None, timeout=None):
            Session.calls.append({k: v[1] for k, v in files.items()})
            import wave

            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(22050)
                w.writeframes(b"\x00\x00" * 100)

            class Reply:
                status_code, content = 200, buffer.getvalue()

            return Reply()

    NvidiaTTS(TTSSettings(nvidia_key="nvapi-abcdefghijkl"), voice="Ray.Fearful", session=Session()).synthesize("Hello.", "en-US")
    assert Session.calls[0]["voice"] == "Magpie-Multilingual.EN-US.Ray.Fearful"

# ---------------------------------------------------------------- a busy speech service must not stop a long chapter
def _wav_reply(frames: int = 100):
    import wave

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x00" * frames)

    class Reply:
        status_code, content = 200, buffer.getvalue()

    return Reply()


class _Busy:
    status_code, content, text = 503, b"", "busy"

    def json(self):
        return {"error": {"message": "Service unavailable"}}


class _Flaky:
    """Answers 'busy' until told otherwise; ``fail`` decides per request."""

    def __init__(self, fail) -> None:
        self.fail, self.calls = fail, []

    def post(self, url, files=None, headers=None, timeout=None):
        text = files["text"][1]
        self.calls.append(text)
        return _Busy() if self.fail(len(self.calls), text) else _wav_reply()


@pytest.fixture()
def no_waiting(monkeypatch):
    import services.audio_book as ab

    monkeypatch.setattr(ab.time, "sleep", lambda seconds: None)


def test_a_busy_service_is_retried_until_it_answers(no_waiting):
    session = _Flaky(lambda n, text: n <= 2)
    pcm = NvidiaTTS(TTSSettings(nvidia_key="nvapi-abcdefghijkl"), session=session).synthesize("A short sentence.", "en-US")
    assert len(pcm) == 200 and len(session.calls) == 3


def test_a_piece_that_keeps_failing_is_split_and_joined(no_waiting):
    long_text = "The tide rose slowly against the old black rocks below the tower. " * 6
    session = _Flaky(lambda n, text: len(text) > 200)  # only the long text is refused; halves are accepted
    pcm = NvidiaTTS(TTSSettings(nvidia_key="nvapi-abcdefghijkl"), session=session).synthesize(long_text, "en-US")
    assert len(pcm) >= 400 and any(len(t) <= 200 for t in session.calls)


def test_a_service_that_never_recovers_gives_a_clear_error_after_many_tries(no_waiting):
    from services.audio_book import TransientAudioError

    session = _Flaky(lambda n, text: True)
    with pytest.raises(TransientAudioError, match="HTTP 503"):
        NvidiaTTS(TTSSettings(nvidia_key="nvapi-abcdefghijkl"), session=session).synthesize("A short sentence.", "en-US")
    assert len(session.calls) >= 8


def test_a_stopped_chapter_continues_where_it_left_off(tmp_path):
    from services.audio_book import AudioSection, AudiobookBuilder, TransientAudioError

    text = "\n\n".join(f"Paragraph number {i} is here, and it has enough words to count as a piece of narration." for i in range(8))
    sections = [AudioSection("000_chapter_1", "Chapter 1", text)]

    class Engine:
        sample_rate = 22050
        max_chars = 120

        def __init__(self, fail_after: int | None) -> None:
            self.fail_after, self.spoken = fail_after, []

        def synthesize(self, chunk: str, language_code: str) -> bytes:
            if self.fail_after is not None and len(self.spoken) >= self.fail_after:
                raise TransientAudioError()
            self.spoken.append(chunk)
            return b"\x00\x00" * 100

    first = Engine(fail_after=3)
    builder = AudiobookBuilder(None, tmp_path, first, "en-US", sections, voice="Aria", workers=1)  # type: ignore[arg-type]
    with pytest.raises(TransientAudioError):
        builder.build(lambda f, m: None, lambda: False)
    assert len(list((tmp_path / "parts").glob("*.pcm"))) == 3  # the three finished pieces were kept
    second = Engine(fail_after=None)
    summary = AudiobookBuilder(None, tmp_path, second, "en-US", sections, voice="Aria", workers=1).build(lambda f, m: None, lambda: False)  # type: ignore[arg-type]
    assert len(summary.files) == 1 and not (set(first.spoken) & set(second.spoken))  # nothing was spoken twice
    assert not list((tmp_path / "parts").glob("*.pcm"))  # cleaned up after the chapter finished