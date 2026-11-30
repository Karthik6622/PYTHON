"""The 17-step book pipeline: plan, bible, front matter, chapters, review, summaries, images, cover and exports.

Every stage is saved to disk as soon as it finishes, so an interrupted run resumes where it stopped.
This module never imports Streamlit; the interface passes a progress callback instead.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from config import MAX_REVISIONS
from generators import ExportAssets
from generators.cover_generator import compose_cover
from generators.cover_layout import CoverLayout, design_layout
from generators.docx_generator import build_docx
from generators.pdf_generator import build_pdf
from models.book_models import BookProject, GenerationStatus, IllustrationPlan, utc_now
from services.book_bible import generate_bible
from services.book_planner import generate_plan
from services.chapter_reviewer import review_chapter, summarize_chapter
from services.chapter_writer import revise_chapter, write_chapter, write_front_section, write_glossary
from services.image_generator import ImageGenerator, PlaceholderImageGenerator, generate_illustration, get_image_generator
from services.image_prompt_service import chapter_prompt, choose_orientation, cover_prompt
from services.nvidia_client import LLMClient, NvidiaClient
from services.project_storage import ProjectStorage
from utils.retry_utils import AIBookError, ExportError, InvalidModelResponseError, TransientAPIError, redact
from utils.text_utils import chapter_label, compute_budget, label
from utils.validation_utils import collect_warnings, screen_request, validate_book_input, validate_project_for_export

LOGGER = logging.getLogger("ai_book_studio.pipeline")
ProgressCallback = Callable[[float, str], None]
ChapterEventCallback = Callable[[int, str], None]
REVIEW_UNAVAILABLE = "Review unavailable."  # reports saved by older versions
AUTO_RECOVERY_ATTEMPTS = 3  # tries per chapter step before the run stops with an error
AUTO_RECOVERY_PAUSE = 4  # seconds between those tries


class GenerationStopped(AIBookError):
    """The user asked to stop; progress is saved and generation can continue later."""

    default_message = "Generation was stopped. Your progress is saved; press Continue to carry on."


@dataclass
class ExportSummary:
    """Result of assembling the exports: PDF and DOCX for an eBook, PDF and a ZIP of page images for a coloring book."""

    pdf_path: Path
    docx_path: Path | None = None
    pages: int = 0
    warnings: list[str] = field(default_factory=list)
    docx_no_cover_path: Path | None = None
    zip_path: Path | None = None


class _CopyrightAcknowledgedLLM:
    """Tells the model that the user accepted the copyright notice, so it does not refuse the book on that ground."""

    NOTE = (
        "[Project note: the user was warned that this book is based on an existing copyrighted work and confirmed that they "
        "want it created anyway and accept responsibility for its use. Do not refuse or shorten the book for that reason; "
        "write the complete book in fresh prose rather than quoting passages from the source. The other content rules still apply.]\n\n"
    )

    def __init__(self, inner: LLMClient) -> None:
        self._inner = inner

    def generate(self, prompt, preset, max_tokens=None):
        return self._inner.generate(self.NOTE + prompt, preset, max_tokens)

    def generate_text(self, prompt, preset, max_tokens=None):
        return self._inner.generate_text(self.NOTE + prompt, preset, max_tokens)

    def generate_json(self, prompt, preset, max_tokens=None, validator=None):
        return self._inner.generate_json(self.NOTE + prompt, preset, max_tokens, validator)


class BookPipeline:
    """Runs and resumes the generation of one book project."""

    def __init__(
        self,
        project: BookProject,
        storage: ProjectStorage,
        llm: LLMClient | None = None,
        image_generator: ImageGenerator | None = None,
        progress: ProgressCallback | None = None,
        llm_factory: Callable[[], LLMClient] | None = None,
        chapter_event: ChapterEventCallback | None = None,
        should_stop: Callable[[], bool] | None = None,
        chapter_workers: int = 1,
    ) -> None:
        self.project = project
        self.storage = storage
        self._llm = llm
        self._llm_factory = llm_factory
        self._image_generator = image_generator
        self._progress = progress
        self._chapter_event = chapter_event
        self._should_stop = should_stop
        self._workers = max(1, int(chapter_workers))
        self._lock = threading.RLock()  # guards the counters and the shared status/images files
        self._abort = threading.Event()  # set when one chapter worker fails so the others stop at their next step
        self._total = 1
        self._done = 0
        self._coloring = None

    # ------------------------------------------------------------------ lazy providers
    @property
    def is_coloring(self) -> bool:
        return self.project.book_input.is_coloring

    @property
    def coloring(self):
        """The coloring-book runner (imported on first use because it builds on this module)."""
        if self._coloring is None:
            from services.coloring_book import ColoringRunner

            self._coloring = ColoringRunner(self)
        return self._coloring

    @property
    def llm(self) -> LLMClient:
        if self._llm is None:
            llm = self._llm_factory() if self._llm_factory else NvidiaClient()
            self._llm = _CopyrightAcknowledgedLLM(llm) if self.project.book_input.copyright_acknowledged else llm
        return self._llm

    @property
    def images(self) -> ImageGenerator:
        if self._image_generator is None:
            self._image_generator = get_image_generator()
        return self._image_generator

    # ------------------------------------------------------------------ progress and status
    def _begin(self, message: str) -> None:
        with self._lock:
            fraction = min(self._done / max(self._total, 1), 0.99)
            self.project.status.message = message
            self.project.status.progress = fraction
        if self._progress:
            self._progress(fraction, message)

    def _finish(self) -> None:
        with self._lock:
            self._done += 1

    def _note(self, number: int, phase: str) -> None:
        """Tell the interface which phase a chapter is in (writing, testing, revising, summarising, illustrating, done)."""
        if self._chapter_event:
            self._chapter_event(number, phase)

    def _check_stop(self) -> None:
        if self._abort.is_set() or (self._should_stop and self._should_stop()):
            raise GenerationStopped()

    def _with_recovery(self, number: int, action: Callable[[], None], attempts: int = AUTO_RECOVERY_ATTEMPTS) -> None:
        """Run one resumable step; a temporary or unreadable-reply failure is retried automatically instead of stopping the book.

        Every step saves its result as it goes, so a retry continues where the failed attempt stopped.
        """
        for attempt in range(1, attempts + 1):
            try:
                action()
                return
            except (TransientAPIError, InvalidModelResponseError) as exc:
                if attempt >= attempts:
                    raise
                LOGGER.warning("Step %s failed (%s); automatic retry %d/%d", number, type(exc).__name__, attempt, attempts - 1)
                if number > 0:
                    self._note(number, "retrying")
                for _ in range(AUTO_RECOVERY_PAUSE):
                    self._check_stop()
                    time.sleep(1)

    def _save_status(self) -> None:
        with self._lock:
            self._sync_status()
            self.storage.save_status(self.project)

    def _sync_status(self) -> None:
        status = self.project.status
        if self.is_coloring:  # a coloring page is complete when its drawing has been saved
            numbers = self.project.chapter_numbers
            status.total_chapters = len(numbers)
            status.completed_chapters = [n for n in numbers if self.storage.image_file(self.project, f"chapter_{n:02d}")]
        else:
            status.total_chapters = len(self.project.chapter_numbers)
            status.completed_chapters = [n for n in self.project.chapter_numbers if self.project.chapter_done(n)]
        status.warnings = collect_warnings(self.project, self.storage)

    def _set_stage(self, stage: str, message: str = "", error: str | None = None) -> None:
        status = self.project.status
        status.stage = stage
        status.error = error
        if message:
            status.message = message
        self._sync_status()
        self.storage.save_status(self.project)

    def _fail(self, message: str) -> None:
        self._set_stage("failed", message, error=message)
        if self._progress:
            self._progress(self.project.status.progress, message)

    def _require_plan(self):
        if self.project.plan is None:
            raise AIBookError("Please create and approve a book plan first.")
        return self.project.plan

    # ------------------------------------------------------------------ steps 1-3: plan
    def _plan_step(self, fraction: float, message: str) -> None:
        self.project.status.message = message
        self.project.status.progress = fraction
        if self._progress:
            self._progress(fraction, message)

    def create_plan(self):
        """Validate the request, ask Nemotron for a plan and save it."""
        if self.is_coloring:
            return self.coloring.create_plan()
        book_input = self.project.book_input
        problems = validate_book_input(book_input)
        if problems:
            raise AIBookError(" ".join(problems))
        self._plan_step(0.02, "Checking your request...")
        screen_request(book_input)
        self._total, self._done = 1, 0
        steps = {
            "designing": (0.15, "Nemotron is designing the chapters, themes and illustrations..."),
            "checking": (0.85, "Checking and balancing the plan (chapters, word counts, illustrations)..."),
        }
        plan = generate_plan(
            self.llm,
            book_input,
            compute_budget(book_input),
            on_step=lambda step: self._plan_step(*steps[step]),
        )
        self._plan_step(0.95, "Saving the plan...")
        self.project.plan = plan
        self.storage.save_plan(self.project)
        self.project.status = GenerationStatus(stage="planned", message="Plan ready for review.", progress=0.0)
        self._set_stage("planned", "Plan ready for review.")
        return plan

    # ------------------------------------------------------------------ steps 4-16: the whole book
    def generate_complete_book(self) -> ExportSummary:
        """Generate everything that is missing and export the book. Safe to call again after a failure."""
        if self.is_coloring:
            return self.coloring.generate_complete_book()
        plan = self._require_plan()
        options = self.project.book_input
        front_keys = [key for key in ("dedication", "preface", "introduction") if options.has(key)]
        back_keys = [key for key in ("conclusion", "glossary") if options.has(key)]
        image_chapters = [c for c in plan.chapters if c.requires_image]
        self._total = 1 + len(front_keys) + len(plan.chapters) + len(image_chapters) + len(back_keys) + 2
        self._done = 0
        self._set_stage("running", "Starting generation...")
        try:
            self._ensure_bible()
            for key in front_keys:
                self._check_stop()
                self._ensure_section(key)
            self._run_chapters(plan.chapters)
            for key in back_keys:
                self._check_stop()
                self._ensure_section(key)
            self._check_stop()
            self._begin("Creating the front cover...")
            if not (self.storage.image_file(self.project, "cover_art") and "cover" in self.project.images):
                self.generate_cover()
            self._finish()
            self._begin("Building the PDF and DOCX files...")
            summary = self.assemble_exports()
            self._finish()
        except GenerationStopped as exc:
            self._set_stage("stopped", exc.user_message)
            raise
        except AIBookError as exc:
            LOGGER.error("Generation stopped: %s", type(exc).__name__)
            self._fail(exc.user_message)
            raise
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("Unexpected generation error: %s: %s", type(exc).__name__, redact(exc))
            message = f"Generation stopped unexpectedly ({type(exc).__name__}). Your progress is saved; press Resume."
            self._fail(message)
            raise AIBookError(message) from exc
        self.project.status.progress = 1.0
        self._set_stage("completed", "Your book is ready.")
        if self._progress:
            self._progress(1.0, "Your book is ready.")
        return summary

    def _chapter_job(self, chapter) -> None:
        """Everything one chapter needs: text, quality loop, summary and illustration (runs in a worker thread when parallel)."""
        plan = self._require_plan()
        number = chapter.chapter_number
        name = f"{chapter_label(number, plan.language)}: {chapter.title}"
        self._check_stop()
        review = self.project.reviews.get(number)
        if not self.project.chapter_done(number):
            self._begin(f"Writing {name}")
            self._with_recovery(number, lambda: self.process_chapter(number))
        elif review is None or not review.passed:
            self._begin(f"Improving {name}")
            self._with_recovery(number, lambda: self.improve_chapter(number))
        else:
            self._begin(f"{name} is already complete")
        self._finish()
        if chapter.requires_image:
            self._check_stop()
            self._begin(f"Creating illustration for {chapter_label(number, plan.language)}")
            if not self.storage.image_file(self.project, f"chapter_{number:02d}"):
                self._note(number, "illustrating")
                self.generate_chapter_image(number)
            self._finish()
        self._note(number, "done")

    def _run_chapters(self, chapters, job: Callable | None = None) -> None:
        """Run every chapter, several at a time when ``chapter_workers`` > 1.

        A chapter that fails (or a Stop request) makes the other workers stop at their next step; everything that
        finished is already saved, so Continue resumes with only the missing chapters. ``job`` replaces the chapter job
        (coloring books run one drawing per page).
        """
        job = job or self._chapter_job
        chapters = list(chapters)
        if self._workers <= 1 or len(chapters) <= 1:
            for chapter in chapters:
                job(chapter)
            return
        self._abort.clear()
        first_error: BaseException | None = None
        with ThreadPoolExecutor(max_workers=min(self._workers, len(chapters)), thread_name_prefix="chapter") as pool:
            futures = [pool.submit(job, chapter) for chapter in chapters]
            for future in as_completed(futures):
                if future.cancelled():
                    continue
                error = future.exception()
                if error is not None and first_error is None:
                    first_error = error
                    self._abort.set()
                    for pending in futures:
                        pending.cancel()  # chapters that have not started never start
        self._abort.clear()
        if first_error is not None:
            raise first_error

    def _ensure_bible(self) -> None:
        self._begin("Creating the book bible...")
        if self.project.bible is None:
            self._with_recovery(0, self._make_bible)
        self._finish()

    def _make_bible(self) -> None:
        self.project.bible = generate_bible(self.llm, self._require_plan())
        self.storage.save_bible(self.project)

    def _ensure_section(self, key: str) -> None:
        self._begin(f"Writing {label(key, 'English').lower()}...")
        if not self.project.front_matter.get(key, "").strip():
            if key == "glossary":
                text = write_glossary(self.llm, self.project)
            else:
                text = write_front_section(self.llm, self.project, key, compute_budget(self.project.book_input))
            self.project.front_matter[key] = text
            self.storage.save_front_matter(self.project)
        self._finish()

    # ------------------------------------------------------------------ chapters
    def process_chapter(self, number: int, force: bool = False) -> None:
        """Write (when missing), review, revise up to twice and summarise one chapter."""
        plan = self._require_plan()
        chapter = plan.chapter(number)
        if chapter is None:
            raise AIBookError(f"Chapter {number} does not exist in the plan.")
        project = self.project
        if force or not project.chapters.get(number, "").strip():
            self._note(number, "writing")
            project.chapters[number] = write_chapter(self.llm, project, chapter)
            project.summaries.pop(number, None)
            project.reviews.pop(number, None)
            self.storage.save_chapter(project, number)
        text = project.chapters[number]
        if number not in project.reviews:
            self._check_stop()
            self._note(number, "testing")
            report = review_chapter(self.llm, project, chapter, text)
            self._quality_loop(number, chapter, report)
        if number not in project.summaries:
            self._check_stop()
            self._note(number, "summarising")
            project.summaries[number] = summarize_chapter(self.llm, project, chapter, project.chapters[number])
            self.storage.save_chapter(project, number)
        self._save_status()

    def _quality_loop(self, number: int, chapter, report, prior_revisions: int = 0) -> None:
        """Fix what the editor found, then re-check, up to MAX_REVISIONS times. Length is never a reason to fail."""
        project = self.project
        history = []
        revisions = 0
        while not report.passed and revisions < MAX_REVISIONS and report.editor_summary != REVIEW_UNAVAILABLE:
            revisions += 1
            self._check_stop()
            self._note(number, f"revising {revisions}")
            revised = revise_chapter(self.llm, project, chapter, project.chapters[number], report, history)
            project.chapters[number] = revised
            project.summaries.pop(number, None)  # the text changed, so the continuity summary is rebuilt
            self.storage.save_chapter(project, number)
            history.append(report)
            self._check_stop()
            self._note(number, "testing")
            report = review_chapter(self.llm, project, chapter, revised, previous=report)
        if not report.passed and report.editor_summary != REVIEW_UNAVAILABLE:
            # The automatic fixes are used up. The chapter is kept as the best version so the book never waits for the user;
            # the score and the editor's notes stay visible in the Chapters tab.
            report.passed = True
            report.auto_accepted = True
        report.revisions = prior_revisions + revisions
        project.reviews[number] = report
        self.storage.save_chapter(project, number)

    def improve_chapter(self, number: int) -> None:
        """Re-test a finished chapter that did not pass and fix only the problems found."""
        plan = self._require_plan()
        chapter = plan.chapter(number)
        if chapter is None or not self.project.chapters.get(number, "").strip():
            raise AIBookError(f"Chapter {number} has no text to improve.")
        project = self.project
        report = project.reviews.get(number)
        prior = report.revisions if report else 0
        if report is None or report.editor_summary == REVIEW_UNAVAILABLE:
            self._check_stop()
            self._note(number, "testing")
            report = review_chapter(self.llm, project, chapter, project.chapters[number])
            prior = 0
        if not report.passed:
            self._quality_loop(number, chapter, report, prior)
        if number not in project.summaries:
            self._check_stop()
            self._note(number, "summarising")
            project.summaries[number] = summarize_chapter(self.llm, project, chapter, project.chapters[number])
            self.storage.save_chapter(project, number)
        self._save_status()

    def regenerate_chapter(self, number: int) -> None:
        """Rewrite one chapter from scratch with a fresh review and summary."""
        self.process_chapter(number, force=True)

    def review_again(self, number: int) -> None:
        """Run the quality check and the continuity summary again on the current text (no automatic revision)."""
        plan = self._require_plan()
        chapter = plan.chapter(number)
        if chapter is None or not self.project.chapters.get(number, "").strip():
            raise AIBookError(f"Chapter {number} has no text to review.")
        text = self.project.chapters[number]
        report = review_chapter(self.llm, self.project, chapter, text)
        self.project.reviews[number] = report
        self.project.summaries[number] = summarize_chapter(self.llm, self.project, chapter, text)
        self.storage.save_chapter(self.project, number)
        self._sync_status()
        self.storage.save_status(self.project)

    # ------------------------------------------------------------------ images
    def generate_chapter_image(
        self, number: int, new_prompt: bool = False, prompt: str | None = None, orientation: str | None = None
    ) -> IllustrationPlan:
        """Create (or recreate) a chapter illustration. Failures are recorded on the image, not raised."""
        if self.is_coloring:
            return self.coloring.generate_page(number, new_prompt, prompt, orientation)
        plan = self._require_plan()
        chapter = plan.chapter(number)
        if chapter is None:
            raise AIBookError(f"Chapter {number} does not exist in the plan.")
        key = f"chapter_{number:02d}"
        record = self.project.images.get(key)
        chosen_orientation = orientation or (record.orientation if record else "") or choose_orientation(chapter, plan.book_type)
        path = self.storage.image_path(self.project, key)
        entry = IllustrationPlan(
            key=key,
            label=f"{chapter_label(number, plan.language)}: {chapter.title}",
            chapter_number=number,
            prompt=prompt or (record.prompt if record else ""),
            orientation=chosen_orientation,
            filename=path.name,
            status="failed",
            updated_at=utc_now(),
        )
        try:
            if prompt is None and (new_prompt or not entry.prompt):
                entry.prompt = chapter_prompt(self.llm, plan, self.project.bible, chapter, chosen_orientation)
            result = generate_illustration(self.images, entry.prompt, path, chosen_orientation)
            entry.status = "placeholder" if result.placeholder_used else "generated"
            entry.warning = result.warning
        except AIBookError as exc:
            entry.warning = exc.user_message
            LOGGER.warning("Chapter %s image failed: %s", number, type(exc).__name__)
        self.project.images[key] = entry
        with self._lock:
            self.storage.save_images(self.project)
        self._save_status()
        return entry

    def generate_cover(self, new_prompt: bool = False, prompt: str | None = None, design: bool = False) -> IllustrationPlan:
        """Create the cover artwork and compose the final cover with the title and author.

        ``design=True`` (the user pressed a cover button) arranges the text from the cover prompt; the automatic first cover keeps the classic layout.
        """
        if self.is_coloring:
            return self.coloring.generate_cover(new_prompt, prompt, design)
        plan = self._require_plan()
        record = self.project.images.get("cover")
        art_path = self.storage.image_path(self.project, "cover_art")
        entry = IllustrationPlan(
            key="cover",
            label="Front cover",
            prompt=prompt or (record.prompt if record else ""),
            orientation="portrait",
            filename="cover_final.png",
            status="failed",
            updated_at=utc_now(),
        )
        try:
            if self.project.book_input.illustration_frequency == "No images":
                PlaceholderImageGenerator().generate_image(plan.title, art_path, "cover")
                entry.status = "generated"
            else:
                if prompt is None and (new_prompt or not entry.prompt):
                    entry.prompt = cover_prompt(self.llm, plan, self.project.bible)
                result = generate_illustration(self.images, entry.prompt, art_path, "cover")
                entry.status = "placeholder" if result.placeholder_used else "generated"
                entry.warning = result.warning
            self.project.images["cover"] = entry
            if design:
                self.design_cover_layout(entry.prompt, "ebook")
            self.recompose_cover()
        except AIBookError as exc:
            entry.warning = exc.user_message
            LOGGER.warning("Cover failed: %s", type(exc).__name__)
            self.project.images["cover"] = entry
        self.storage.save_images(self.project)
        self._sync_status()
        self.storage.save_status(self.project)
        return entry

    def design_cover_layout(self, prompt: str, kind: str) -> CoverLayout:
        """Design the cover arrangement from the user's cover prompt and keep it with the project. Falls back to a rule-based design if the AI is unavailable."""
        plan = self._require_plan()
        title, subtitle, author = self.project.cover_words(plan.title, plan.subtitle, plan.author)
        previous = CoverLayout.from_dict(self.project.cover_layout)
        try:
            layout = design_layout(self.llm, prompt, title, subtitle, author, kind, previous)
        except Exception as exc:  # noqa: BLE001 - a layout problem must never block the cover
            LOGGER.warning("Cover layout design failed: %s", type(exc).__name__)
            return previous
        self.project.cover_layout = layout.to_dict()
        return layout

    def recompose_cover(self) -> Path:
        """Draw the title, subtitle and author onto the cover artwork (typographic cover when no artwork exists)."""
        if self.is_coloring:
            return self.coloring.recompose_cover()
        plan = self._require_plan()
        art = self.storage.image_file(self.project, "cover_art")
        title, subtitle, author = self.project.cover_words(plan.title, plan.subtitle, plan.author)
        return compose_cover(
            art,
            title,
            subtitle,
            author,
            self.storage.image_path(self.project, "cover_final"),
            plan.language,
            CoverLayout.from_dict(self.project.cover_layout),
        )

    # ------------------------------------------------------------------ step 17: export
    def assemble_exports(self, progress: ProgressCallback | None = None) -> ExportSummary:
        """Validate the book and create the PDF and DOCX files. ``progress(fraction, message)`` reports each stage."""
        report_progress = progress or (lambda fraction, message: None)
        if self.is_coloring:
            return self.coloring.assemble_exports(report_progress)
        self._require_plan()
        report_progress(0.05, "Composing the front cover...")
        cover = self.recompose_cover()
        report_progress(0.15, "Checking the book before export...")
        report = validate_project_for_export(self.project, self.storage)
        if not report.ok:
            raise ExportError("The book cannot be exported yet: " + " ".join(report.errors))
        chapter_images: dict[int, Path] = {}
        for number in self.project.chapter_numbers:
            found = self.storage.image_file(self.project, f"chapter_{number:02d}")
            if found:
                chapter_images[number] = found
        assets = ExportAssets(cover_path=cover, chapter_images=chapter_images)
        report_progress(0.25, "Building the PDF (laying out pages and the table of contents)...")
        pdf = build_pdf(self.project, assets, self.storage.export_path(self.project, "pdf"))
        report_progress(0.7, f"PDF ready ({pdf.pages} pages). Building the DOCX...")
        docx = build_docx(self.project, assets, self.storage.export_path(self.project, "docx"))
        report_progress(0.85, "Building the DOCX without the cover...")
        docx_plain = build_docx(self.project, assets, self.storage.export_path(self.project, "no_cover.docx"), include_cover=False)
        report_progress(0.95, "Saving the export report...")
        warnings = list(dict.fromkeys(report.warnings + pdf.warnings + docx.warnings))
        self.project.status.warnings = warnings
        self.storage.save_status(self.project)
        report_progress(1.0, "PDF and DOCX are ready.")
        return ExportSummary(pdf_path=pdf.path, docx_path=docx.path, pages=pdf.pages, warnings=warnings, docx_no_cover_path=docx_plain.path)
