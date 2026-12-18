"""Two-model page understanding: every discovered view is read by two different models at the same time, and only what is true to the page is kept.

* The vision model looks at the screenshot together with the view's facts (what it shows, how it is laid out).
* A second model from another family reads the same facts as text (what the controls do, which journeys they make up).

Both answer the same question: what is this view for, and which user journeys does it support (goal, the controls used in order, what to
check). The answers are merged: a journey whose controls are not all on the view is dropped (a model must not invent a button), journeys
the two models describe alike are merged and marked as agreed, and agreed journeys come first. Scenario and test case design then work from
journeys grounded in the real page instead of from a general guess about the application.
"""

from __future__ import annotations

import difflib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from pydantic import Field

from ats.ai.base import Agent
from ats.config import get_settings
from ats.discovery.facts import norm, shared_controls, view_facts
from ats.logging_setup import get_logger
from ats.models import DiscoveryResult, PageSnapshot, _Model

LOGGER = get_logger("page_insight")
MAX_PAGES = 12
MAX_FLOWS = 8


class PageFlow(_Model):
    name: str
    goal: str = ""
    kind: str = "positive"  # positive | negative | validation | navigation
    controls: list[str] = Field(default_factory=list)  # names of the view's controls, in the order they are used
    check: str = ""  # what proves the journey worked (only something the view shows or a view it opens)


class PageInsight(_Model):
    purpose: str = ""
    flows: list[PageFlow] = Field(default_factory=list)


class PageInsightAgent(Agent):
    name = "page_insight"
    thinking = False
    temperature = 0.2

    def read(self, facts: dict[str, Any], screenshot: bytes | None, model: str, project_id: str = "") -> PageInsight:
        return self.invoke("discovery.page", {"view": facts}, PageInsight, project_id=project_id, images=[screenshot] if screenshot else None, models=[model])


def _control_names(page: PageSnapshot) -> dict[str, str]:
    """Normalised name -> name as shown, for every element of the view a person can use or read."""
    names: dict[str, str] = {}
    for el in page.elements:
        for key in ("name", "label", "text", "placeholder"):
            raw = str(el.get(key) or "").strip()
            if raw and len(raw) <= 80:
                names.setdefault(norm(raw), raw)
    return names


def _real(control: str, names: dict[str, str]) -> str:
    """The view's own wording of a control a model named (exact, or a close match), or '' when the view has no such control."""
    key = norm(control)
    if not key:
        return ""
    if key in names:
        return names[key]
    near = difflib.get_close_matches(key, list(names), n=1, cutoff=0.82)
    return names[near[0]] if near else ""


def _grounded(insight: PageInsight | None, names: dict[str, str], source: str) -> list[dict[str, Any]]:
    """The model's journeys whose every control exists on the view, with the controls spelled as the view spells them."""
    out = []
    for flow in (insight.flows if insight else [])[:MAX_FLOWS * 2]:
        controls = [_real(c, names) for c in flow.controls]
        if not flow.name or not controls or not all(controls):
            continue
        out.append({"name": flow.name.strip()[:90], "goal": flow.goal.strip()[:200], "kind": flow.kind or "positive", "controls": controls,
                    "check": flow.check.strip()[:160], "seen_by": [source]})  # fmt: skip
    return out


def merge(first: list[dict[str, Any]], second: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One list of journeys: those both models describe (same controls, or nearly the same name) are merged and marked as agreed."""
    merged = [dict(f) for f in first]
    for flow in second:
        twin = next((m for m in merged if [norm(c) for c in m["controls"]] == [norm(c) for c in flow["controls"]]
                     or difflib.SequenceMatcher(None, norm(m["name"]), norm(flow["name"])).ratio() >= 0.8), None)  # fmt: skip
        if twin is None:
            merged.append(dict(flow))
        elif flow["seen_by"][0] not in twin["seen_by"]:
            twin["seen_by"] = [*twin["seen_by"], *flow["seen_by"]]
            twin["check"] = twin["check"] or flow["check"]
    for flow in merged:
        flow["agreed"] = len(flow["seen_by"]) > 1
    merged.sort(key=lambda f: (not f["agreed"], f["kind"] != "positive"))
    return merged[:MAX_FLOWS]


def understand_pages(discovery: DiscoveryResult, project_id: str = "", agent: PageInsightAgent | None = None, repository: Any = None,
                     progress: Any = None) -> int:  # fmt: skip
    """Fill ``page.insight`` for the discovered views, two models per view, all views at once. Returns how many views were understood."""
    settings = get_settings().model
    if not settings.configured:
        return 0
    agent = agent or PageInsightAgent(repository=repository)
    first_model = settings.vision_name or settings.name
    second_model = settings.second_name or settings.fast_name or settings.name
    shared = shared_controls(discovery)
    pages = discovery.pages[:MAX_PAGES]

    def ask(page: PageSnapshot, model: str, with_image: bool) -> PageInsight | None:
        facts = view_facts(page, shared, max_controls=40)
        shot = None
        if with_image and page.screenshot and Path(page.screenshot).is_file():
            shot = Path(page.screenshot).read_bytes()
        try:
            return agent.read(facts, shot, model, project_id)
        except Exception as exc:  # noqa: BLE001 - one model failing leaves the other's view of the page
            LOGGER.warning("Page insight for %s with %s failed: %s", page.page_key, model, type(exc).__name__)
            return None

    jobs = [(page, model, model == first_model) for page in pages for model in dict.fromkeys([first_model, second_model])]
    with ThreadPoolExecutor(max_workers=min(8, len(jobs) or 1), thread_name_prefix="insight") as pool:
        answers = list(pool.map(lambda job: ask(*job), jobs))
    by_page: dict[str, list[tuple[str, PageInsight | None]]] = {}
    for (page, model, _), answer in zip(jobs, answers):
        by_page.setdefault(page.page_key, []).append((model, answer))
    understood = 0
    for page in pages:
        names = _control_names(page)
        results = by_page.get(page.page_key, [])
        flows: list[dict[str, Any]] = []
        for model, answer in results:
            flows = merge(flows, _grounded(answer, names, model.split("/")[-1]))
        purpose = next((a.purpose.strip() for _, a in results if a and a.purpose.strip()), "")
        if purpose or flows:
            page.insight = {"purpose": purpose[:300], "flows": flows, "models": [m.split("/")[-1] for m, a in results if a]}
            understood += 1
    return understood


__all__ = ["PageInsight", "PageInsightAgent", "merge", "understand_pages"]
