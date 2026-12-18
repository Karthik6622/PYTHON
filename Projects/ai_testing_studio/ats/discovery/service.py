"""Discovery orchestration: pre-flight check, isolated Playwright worker, locator repository, AI understanding."""

from __future__ import annotations

import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ats.ai.agents import AuthRequirementAgent, LocatorIntelligenceAgent, WebDiscoveryAgent
from ats.config import ROOT_DIR, get_settings
from ats.discovery.authcheck import auth_signals, build_authentication
from ats.discovery.diagnostics import explain_launch_failure
from ats.discovery.page_insight import understand_pages
from ats.discovery.preflight import preflight
from ats.errors import DiscoveryError
from ats.locators.builder import build_locators
from ats.logging_setup import get_logger
from ats.models import DiscoveryResult, LocatorSpec, PageSnapshot
from ats.progress import report
from ats.repository import Project, Repository
from ats.security import mask

LOGGER = get_logger("discovery")
_ANALYSIS_LOCK = threading.Lock()
Progress = Callable[[str], None]

INSTALL_HINT = "Install the browser tooling with: pip install playwright  and  python -m playwright install chromium"
LAUNCH_FAILURE_MARKERS = (
    "TargetClosedError", "BrowserType.launch", "shared libraries", "Host system is missing dependencies", "Target closed",
    "browser has been closed", "Browser closed", "Failed to launch",
)


def playwright_available() -> bool:
    return importlib.util.find_spec("playwright") is not None


def storage_state_path(file_name: str) -> Path | None:
    """Resolve a storage-state file inside the secure folder (file name only; no path traversal)."""
    if not file_name:
        return None
    path = get_settings().secure_dir / Path(file_name).name
    return path if path.is_file() else None


def run_worker(
    job: dict[str, Any], timeout: int, on_progress: Progress | None = None, cancel: threading.Event | None = None, extra_env: dict[str, str] | None = None
) -> dict[str, Any]:
    """Run the worker; if the browser binary is missing, install Chromium once and retry. Raises ``DiscoveryError`` on failure.

    ``extra_env`` (for example the sign-in variables of saved connections) is added to the worker's environment only.
    """
    try:
        return _run_worker_once(job, timeout, on_progress, cancel, extra_env)
    except BrowserMissingError:
        if on_progress:
            on_progress("Chromium is not installed yet; installing it now (one-time download)")
        install_browser()
        try:
            return _run_worker_once(job, timeout, on_progress, cancel, extra_env)
        except BrowserMissingError as exc:
            raise DiscoveryError("The browser is not installed. " + INSTALL_HINT) from exc


class BrowserMissingError(DiscoveryError):
    """Playwright is present but the Chromium binary is not."""


def install_browser(timeout: int = 900) -> None:
    """Download Chromium for Playwright (fixed argv, no shell)."""
    try:
        done = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "playwright", "install", "chromium"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DiscoveryError(f"The browser could not be installed automatically ({type(exc).__name__}). " + INSTALL_HINT) from exc
    if done.returncode != 0:
        LOGGER.error("Browser install failed: %s", mask((done.stdout + done.stderr)[-500:]))
        raise DiscoveryError("The browser could not be installed automatically. " + INSTALL_HINT)


def _run_worker_once(
    job: dict[str, Any], timeout: int, on_progress: Progress | None = None, cancel: threading.Event | None = None, extra_env: dict[str, str] | None = None
) -> dict[str, Any]:
    """Run ``ats.discovery.worker`` as a subprocess and return its JSON result."""
    if not playwright_available():
        raise DiscoveryError(f"Playwright is not installed. {INSTALL_HINT}")
    with tempfile.TemporaryDirectory(prefix="ats_job_") as tmp:
        job_file, out_file = Path(tmp) / "job.json", Path(tmp) / "out.json"
        job = {**job, "output": str(out_file)}
        job_file.write_text(json.dumps(job), encoding="utf-8")
        process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            [sys.executable, "-m", "ats.discovery.worker", str(job_file)],
            cwd=str(ROOT_DIR),
            env={**os.environ, **(extra_env or {})},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        deadline = time.time() + timeout
        timer = threading.Timer(timeout, process.kill)
        timer.start()
        tail: list[str] = []
        try:
            assert process.stdout is not None
            for line in process.stdout:
                line = line.rstrip()
                if line.startswith("PROGRESS "):
                    try:
                        message = json.loads(line[9:]).get("message", "")
                    except ValueError:
                        message = ""
                    if message and on_progress:
                        on_progress(message)
                elif line:
                    tail.append(line)
                    tail = tail[-15:]
                if cancel is not None and cancel.is_set():
                    process.kill()
                    raise DiscoveryError("Discovery was cancelled.")
            process.wait()
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()
        if time.time() > deadline and not out_file.exists():
            raise DiscoveryError("Discovery timed out. Reduce the page limit or depth and try again.")
        if not out_file.exists():
            LOGGER.error("Worker produced no output: %s", mask(" | ".join(tail)))
            crash = " | ".join(tail)
            if any(marker in crash for marker in LAUNCH_FAILURE_MARKERS):
                raise DiscoveryError(explain_launch_failure(mask(crash)))
            raise DiscoveryError("The browser worker stopped unexpectedly. " + (mask(tail[-1])[:200] + " " if tail else "") + INSTALL_HINT)
        data = json.loads(out_file.read_text(encoding="utf-8"))
    if "error" in data:
        text = str(data["error"])
        if "Executable doesn't exist" in text or "playwright install" in text:
            raise BrowserMissingError("The browser is not installed. " + INSTALL_HINT)
        if any(marker in text for marker in LAUNCH_FAILURE_MARKERS):
            raise DiscoveryError(explain_launch_failure(mask(text)))
        raise DiscoveryError(f"Browser analysis failed: {mask(text)[:300]}")
    return data


def build_digest(result: DiscoveryResult, max_items: int = 40) -> list[dict[str, Any]]:
    """Compact per-page summary sent to the model (no raw DOM, no values)."""
    digest = []
    for page in result.pages:
        items = []
        for el in page.elements:
            if not el.get("visible"):
                continue
            label = el.get("name") or el.get("label") or el.get("placeholder") or el.get("text")
            if not label and not el.get("testid"):
                continue
            items.append(
                {k: v for k, v in {
                    "role": el.get("role") or el.get("tag"), "name": str(label or "")[:60], "type": el.get("type"),
                    "required": el.get("required") or None, "testid": el.get("testid") or None,
                    "options": (el.get("options") or [])[:8] or None,
                    "href": (el.get("href") or "")[:80] or None,
                }.items() if v}  # fmt: skip
            )
            if len(items) >= max_items:
                break
        digest.append(
            {
                "page_key": page.page_key, "view": page.view_name or page.title, "url": page.final_url or page.url, "title": page.title,
                "signed_in": page.signed_in, "reached_by": page.reached_by, "headings": page.headings[:8],
                "elements": items, "forms": [{"fields": len(f.get("fields", [])), "submit": f.get("submit", ""), "method": f.get("method")} for f in page.forms],
                "tables": page.tables[:3], "components": page.components, "requires_auth": page.requires_auth,
                "api_calls": sorted({f"{n['method']} {n['url']}" for n in page.network})[:6],
                "console_errors": page.console_errors[:3],
            }
        )  # fmt: skip
    return digest


class DiscoveryService:
    def __init__(
        self,
        repo: Repository,
        discovery_agent: WebDiscoveryAgent | None = None,
        locator_agent: LocatorIntelligenceAgent | None = None,
        connections: Any = None,
        auth_agent: AuthRequirementAgent | None = None,
    ) -> None:
        self.connections = connections  # saved connections: their variables reach the worker's environment (sign-in credentials)
        self.repo = repo
        self.discovery_agent = discovery_agent or WebDiscoveryAgent(repository=repo)
        self.locator_agent = locator_agent or LocatorIntelligenceAgent(repository=repo)
        self.auth_agent = auth_agent or AuthRequirementAgent(repository=repo)

    # ------------------------------------------------------------------ main entry
    def run(self, project: Project, on_progress: Progress | None = None, cancel: threading.Event | None = None) -> DiscoveryResult:
        def say(message: str, fraction: float | None = None, ceiling: float | None = None) -> None:
            report(on_progress, message, fraction, ceiling)

        settings = get_settings()
        
        # Check if Playwright is available
        if not playwright_available():
            raise DiscoveryError(
                "Playwright is not installed. Please run: `pip install playwright && python -m playwright install chromium`"
            )
        
        discovery_id = self.repo.start_discovery(project.id)
        try:
            say("Checking that the website is reachable", 0.02)
            check = preflight(project.url, project.limits.ignore_https_errors)
            if not check.ok:
                raise DiscoveryError(check.message)
            out_dir = settings.projects_dir / project.id / "discovery"
            out_dir.mkdir(parents=True, exist_ok=True)
            job = {
                "mode": "discover", "start_url": check.final_url or project.url, "limits": project.limits.model_dump(),
                "output_dir": str(out_dir), "auth": project.auth.model_dump(), "include_screenshots": project.limits.include_screenshots,
                "ignore_https_errors": project.limits.ignore_https_errors, "allow_private": settings.allow_private_network,
                "browser": "chromium", "time_budget_seconds": max(settings.discovery_timeout_seconds - 30, 60),
                "storage_state": str(storage_state_path(project.auth.storage_state_file) or ""),
                "headless": True,
            }
            if project.url != job["start_url"]:
                job["limits"]["allowed_domains"] = [*job["limits"]["allowed_domains"], project.url]
            explored = 0
            expected_views = max(project.limits.max_pages, 1)

            def worker_progress(message: str) -> None:
                nonlocal explored
                if message.startswith("Exploring the public"):
                    say(message, 0.6, 0.78)
                elif message.startswith("Exploring:"):
                    explored += 1
                    say(message, 0.10 + 0.5 * (1 - math.exp(-explored / max(expected_views * 0.5, 1))), 0.78)
                elif message.startswith("Signing in"):
                    say(message, 0.07, 0.1)
                else:
                    say(message, None, 0.78)

            extra_env = self.connections.environment(project.id) if self.connections is not None else {}
            raw = run_worker(job, settings.discovery_timeout_seconds, worker_progress, cancel, extra_env)
            result = DiscoveryResult(
                start_url=project.url,
                pages=[PageSnapshot.model_validate(p) for p in raw["pages"]],
                skipped=raw.get("skipped", []),
                warnings=[*check.warnings, *raw.get("warnings", [])],
            )
            if not result.pages:
                raise DiscoveryError("; ".join(result.warnings) or "No pages could be analysed.")
            say(f"Building the locator repository from {sum(len(p.elements) for p in result.pages)} elements", 0.82)
            specs = build_locators(result)
            # The AI steps read the finished crawl and write different parts of the result, so they run at the same time.
            with ThreadPoolExecutor(max_workers=4, thread_name_prefix="discovery-ai") as pool:
                understanding = pool.submit(self._ai_understanding, project, result, say)
                insight = pool.submit(self._page_insight, project, result, say)
                auth = pool.submit(self._auth_check, project, result, say)
                enriched = pool.submit(self._enrich, project, specs, say, result)
                understanding.result(), insight.result(), auth.result()
                specs = enriched.result()
            self.repo.replace_locators(project.id, specs)
            self.repo.finish_discovery(discovery_id, "completed", result)
            self.repo.audit(project.id, "agent:web_discovery", "discovery.completed", "discovery", {"pages": len(result.pages), "locators": len(specs)})
            say("Discovery complete", 1.0)
            return result
        except DiscoveryError as exc:
            self.repo.finish_discovery(discovery_id, "failed", None, exc.user_message)
            self.repo.audit(project.id, "system", "discovery.failed", "discovery", {"error": exc.user_message})
            raise
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Discovery crashed")
            self.repo.finish_discovery(discovery_id, "failed", None, "Unexpected error during discovery.")
            raise DiscoveryError(f"Unexpected error during discovery: {mask(str(exc))[:200]}") from exc

    # ------------------------------------------------------------------ AI helpers (best effort: discovery data stays valid without them)
    def _page_insight(self, project: Project, result: DiscoveryResult, say: Progress) -> None:
        if not get_settings().model.configured:
            return
        say(f"Two AI models are reading each of the {min(len(result.pages), 12)} views in parallel", 0.86, 0.9)
        try:
            understood = understand_pages(result, project.id, repository=self.repo)
            LOGGER.info("Page insight: %s of %s views understood", understood, len(result.pages))
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Page insight skipped: %s", mask(str(exc)))

    def _ai_understanding(self, project: Project, result: DiscoveryResult, say: Progress) -> None:
        if not get_settings().model.configured:
            result.warnings.append("The AI model is not configured, so the application summary was skipped.")
            return
        say("Asking the Web Discovery Agent to understand the application", 0.85, 0.93)
        try:
            screenshots = [Path(p.screenshot).read_bytes() for p in result.pages[:3] if p.screenshot and Path(p.screenshot).is_file()]
            analysis = self.discovery_agent.analyze(
                project.url, project.description, build_digest(result), screenshots, project_id=project.id
            )
            result.summary = analysis.summary
            with _ANALYSIS_LOCK:  # the sign-in check writes its part of the analysis at the same time
                result.analysis = {**analysis.model_dump(mode="json"), **{k: v for k, v in result.analysis.items() if k == "authentication"}}
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Discovery analysis skipped: %s", mask(str(exc)))
            result.warnings.append("The AI application summary could not be produced; discovery data is still complete.")

    def _auth_check(self, project: Project, result: DiscoveryResult, say: Progress) -> None:
        """Does the application need sign-in details? The page evidence always counts; the model adds to it when configured."""
        signals = auth_signals(result)
        check = None
        if get_settings().model.configured:
            say("Checking whether the application needs sign-in details", 0.93, 0.94)
            try:
                check = self.auth_agent.check(project.url, project.description, build_digest(result), signals, project_id=project.id)
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("Sign-in check skipped: %s", mask(str(exc)))
                result.warnings.append("The AI sign-in check could not be produced; the sign-in evidence from the pages is still shown.")
        with _ANALYSIS_LOCK:
            result.analysis = {**result.analysis, "authentication": build_authentication(signals, check)}

    def _enrich(self, project: Project, specs: list[LocatorSpec], say: Progress, result: DiscoveryResult) -> list[LocatorSpec]:
        if not specs or not get_settings().model.configured:
            return specs
        say("Locator Intelligence Agent is annotating elements", 0.94, 0.99)
        try:
            candidates = [
                {"element_key": s.element_key, "role": s.role, "name": s.name, "tag": s.tag, "page": s.page_key,
                 "preferred": s.preferred.display(), "landmark": s.component}
                for s in specs if s.stability < 0.9 or not s.name
            ][:80]  # fmt: skip
            if not candidates:
                return specs
            enriched = {e.element_key: e for e in self.locator_agent.enrich(candidates, project_id=project.id).elements}
            for spec in specs:
                item = enriched.get(spec.element_key)
                if item:
                    spec.intent = item.intent
                    if item.fragile:
                        spec.stability = min(spec.stability, 0.5)
                    if item.note:
                        spec.evidence["note"] = item.note
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Locator enrichment skipped: %s", mask(str(exc)))
            result.warnings.append("Locator annotation by AI was skipped.")
        return specs

    # ------------------------------------------------------------------ authentication helpers
    def capture_session(self, project: Project, login_url: str, name: str = "", timeout: int = 600) -> str:
        """Open a visible browser on this machine so the person can sign in; stores the Playwright storage state."""
        settings = get_settings()
        file_name = (name or f"{project.id}_state") + ".json"
        out = settings.secure_dir / Path(file_name).name
        data = run_worker({"mode": "capture_session", "login_url": login_url, "storage_state_out": str(out), "timeout_seconds": timeout}, timeout + 30)
        if not data.get("saved"):
            raise DiscoveryError("No session was captured. Sign in and keep the browser open until it closes itself or you close it.")
        self.repo.audit(project.id, "user", "auth.session_captured", "auth", {"file": out.name})
        return out.name

    @staticmethod
    def validate_selectors_live(url: str, selectors: list[dict[str, Any]], storage_state: str = "") -> list[dict[str, Any]]:
        data = run_worker({"mode": "validate_url", "url": url, "selectors": selectors, "storage_state": storage_state}, 120)
        return data["results"]
