"""Grounding of generated scripts: every step is checked against what discovery observed, and fixed or trimmed when it is not true.

A script is a walk through the application. This module walks the same path on paper:
  * the walk starts on the view of the first element; a click on a navigation control moves it to the view that control opens;
  * an element of another view is replaced by its twin on the current view (the same menu item exists once per view) or the script
    stops there instead of waiting for an element that cannot be on screen;
  * an action must fit the element (no clicking a heading, no typing into a button): a fitting twin is used, otherwise the script stops;
  * an expected text must be something that element - or at least that view - was observed to show. Anything else is corrected to what
    the element really says, moved to the element that really carries it, or rejected. The wording of the test case
    itself is never evidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ats.discovery.facts import Evidence, closest_raw, element_raw_texts, element_texts, norm
from ats.models import AutomationStep, LocatorSpec

CLICKABLE = {"button", "link", "tab", "menuitem", "menuitemradio", "menuitemcheckbox", "radio", "checkbox", "switch", "option", "treeitem"}
TYPEABLE = {"textbox", "searchbox", "spinbutton"}
ENV_RE = re.compile(r"\{\{env:[A-Za-z_][A-Za-z0-9_]*\}\}")
ASSERTION_PREFERENCE = ("heading", "alert", "status", "caption")


def role_of(spec: LocatorSpec) -> str:
    return (spec.role or spec.tag or "").lower()


def flexible_match(value: str, spec: LocatorSpec) -> str:
    """The text the element shows when it is ``value`` apart from white space (a radio group reads "NormalRomantic", not "Normal Romantic")."""
    compact = re.sub(r"\s+", "", value or "")
    if len(compact) < 3:
        return ""
    pattern = re.compile(r"\s*".join(re.escape(c) for c in compact), re.I)
    for raw in element_raw_texts(spec):
        found = pattern.search(raw)
        if found:
            return found.group(0).strip()
    return ""


def compatible(action: str, spec: LocatorSpec) -> bool:
    role, tag = role_of(spec), (spec.tag or "").lower()
    if action in {"click", "dblclick"}:
        return role in CLICKABLE or tag in {"button", "a", "summary"}
    if action in {"check", "uncheck"}:
        return role in {"checkbox", "radio", "switch"}
    if action in {"fill", "clear"}:
        return role in TYPEABLE or tag in {"input", "textarea"} and role not in CLICKABLE
    if action == "select":
        return role == "combobox" or tag == "select"
    if action == "press":
        return role in TYPEABLE | {"combobox", "button", "link"} or tag in {"input", "textarea"}
    return True  # hover and every expect_* work on any element


@dataclass
class Walk:
    """State of the paper walk through one script."""

    locators: dict[str, LocatorSpec]
    evidence: Evidence | None
    views: dict[str, Any]
    view: str = ""
    typed: dict[str, str] = field(default_factory=dict)
    stale: dict[str, str] = field(default_factory=dict)  # typed values that a later click or Enter may have cleared
    drop: bool = False  # set by a check for a step that must be left out of the script
    submitted: bool = False  # the last step submitted a form (a button/link click or Enter after typing): the next view may differ
    notes: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.by_view: dict[str, list[LocatorSpec]] = {}
        for spec in self.locators.values():
            self.by_view.setdefault(spec.page_key, []).append(spec)
        self.opens: dict[tuple[bool, str, str], str] = {}  # (signed_in, role, label) of a navigation control -> the view it opens
        for key, view in (self.views.get("views") or {}).items():
            steps = view.get("steps") or []
            if steps and steps[-1].get("role") != "url":
                self.opens[(bool(view.get("signed_in")), steps[-1].get("role", ""), norm(steps[-1].get("label")))] = key

    # ------------------------------------------------------------------ helpers
    def twin(self, spec: LocatorSpec, view: str, action: str = "") -> LocatorSpec | None:
        """The element of ``view`` that is the same thing as ``spec`` (same name and, for an action, a fitting role)."""
        wanted = element_texts(spec) or {norm(spec.name)}
        for other in self.by_view.get(view, []):
            if other.element_key == spec.element_key or (action and not compatible(action, other)):
                continue
            if role_of(other) == role_of(spec) and norm(other.name) == norm(spec.name) and norm(spec.name):
                return other
        for other in self.by_view.get(view, []):
            if other.element_key == spec.element_key or (action and not compatible(action, other)):
                continue
            if wanted & element_texts(other) and (not action or compatible(action, other)):
                return other
        return None

    def signed_in(self, view: str) -> bool:
        return bool(((self.views.get("views") or {}).get(view) or {}).get("signed_in"))

    # ------------------------------------------------------------------ one step
    def check(self, index: int, step: AutomationStep) -> tuple[AutomationStep | None, str]:
        """(the step to keep, or None and why the script must stop here)."""
        if not step.element:
            if step.action == "goto":
                self.view = ""  # a fresh page load: the next element decides the view again
                self.typed.clear()
            return step, ""
        spec = self.locators[step.element]
        # 1. the action must fit the element
        if not compatible(step.action, spec):
            fit = self.twin(spec, spec.page_key, step.action)
            if fit is None:
                return None, f"step {index}: '{step.action}' does not fit {role_of(spec) or 'this element'} '{spec.name}'"
            self.notes.append(f"Step {index}: {step.action} on '{spec.name}' (a {role_of(spec) or 'static element'}) was moved to the {role_of(fit)} with that name.")
            step, spec = step.model_copy(update={"element": fit.element_key}), fit
        # 2. the element must be on the view the walk is on
        if not self.view:
            self.view = spec.page_key
        elif spec.page_key != self.view:
            other = self.twin(spec, self.view, step.action if step.action in {"click", "dblclick", "check", "uncheck", "fill", "clear", "select", "press"} else "")
            if other is not None:
                step, spec = step.model_copy(update={"element": other.element_key}), other
            elif self.submitted and not self.signed_in(self.view) and self.signed_in(spec.page_key):
                # a sign-in form was submitted: the application now shows a signed-in view
                self.notes.append(f"Step {index}: after signing in, the script continues on the '{spec.page_key}' view.")
                self.view = spec.page_key
            else:
                return None, f"step {index}: '{spec.name}' is on the '{spec.page_key}' view, but the script is on the '{self.view}' view"
        self.submitted = False
        # 3. expectations must be true to the observed page
        if step.action.startswith("expect_") and step.action in {"expect_text", "expect_value"} and not ENV_RE.search(step.value or ""):
            step = self.ground_text(index, step, spec)
            if step is None:
                return None, f"step {index}: expected text or value was not observed on '{spec.name}'"
        if step.action == "select" and step.value:
            options = (spec.evidence or {}).get("options") or []
            if options and step.value not in options:
                return None, f"step {index}: option {step.value!r} was not observed in '{spec.name}'"
        if step.action in {"fill", "clear"}:
            self.typed[spec.element_key] = step.value or ""
        # a button, link or Enter may submit or re-render the form: what was typed is no longer known to be there afterwards
        if (step.action in {"click", "dblclick"} and role_of(spec) in {"button", "link"}) or step.action == "press":
            self.submitted = bool(self.typed) or step.action == "press"
            self.stale.update(self.typed)
            self.typed.clear()
        # 4. a click on a navigation control moves the walk to the view it opens
        if step.action in {"click", "check"}:
            target = self.opens.get((self.signed_in(self.view), role_of(spec), norm(spec.name)))
            if target:
                self.view = target
        return step, ""

    def ground_text(self, index: int, step: AutomationStep, spec: LocatorSpec) -> AutomationStep | None:
        value = (step.value or "").strip()
        if step.action == "expect_value":
            if self.stale.get(spec.element_key) == value and spec.element_key not in self.typed:
                # "the value is still there after submitting" was never observed (an application may clear or re-render the form)
                self.notes.append(f"Step {index}: the check that '{spec.name}' still holds {value!r} after the form was submitted was left out: discovery never observed that.")
                self.drop = True
                return step
            return step if self.typed.get(spec.element_key, (spec.evidence or {}).get("value")) == value else None
        if self.evidence is None:
            return step
        options = [str(o) for o in (spec.evidence or {}).get("options") or []]
        if step.action == "expect_text" and options and not any(value in o for o in options):
            # a dropdown's text is its option labels run together: check one option the model listed, not the whole list
            listed = [o for o in options if o and o in value]
            if listed:
                self.notes.append(f"Step {index}: the check on '{spec.name}' looks for its option {listed[0]!r} (one option, not the whole list).")
                return step.model_copy(update={"value": listed[0]})
        level = self.evidence.level(value, spec, spec.page_key)
        if level == "element":
            if step.action == "expect_text" and not self.in_text_content(value, spec):
                # the words are the element's accessible name (aria-label, label, placeholder), not text it renders: a text check
                # would read an empty string. The locator already finds the element by that name, so seeing it proves the same thing.
                self.notes.append(f"Step {index}: '{value}' is the accessible name of '{spec.name}', not its text, so the step checks that it is visible.")
                return step.model_copy(update={"action": "expect_visible", "value": None})
            return step
        spaced = flexible_match(value, spec)
        if spaced and step.action == "expect_text":
            self.notes.append(f"Step {index}: expected text {value!r} is written as {spaced!r} on the page (the same words, different spacing).")
            return step.model_copy(update={"value": spaced})
        if step.action == "expect_text":
            for holder in sorted(self.evidence.holders(value, spec.page_key), key=lambda s: (role_of(s) not in ASSERTION_PREFERENCE, s.element_key)):
                self.notes.append(f"Step {index}: '{value}' is shown by '{holder.name or holder.element_key}', so the check moved to that element.")
                return step.model_copy(update={"element": holder.element_key})
            near = closest_raw(value, spec, cutoff=0.85)
            if near:
                self.notes.append(f"Step {index}: expected text {value!r} corrected to what '{spec.name}' shows: {near!r}.")
                return step.model_copy(update={"value": near})
            if self.evidence.level(value, None, self.view or spec.page_key) == "view":
                # a message this view showed (after an action discovery tried, such as a failed sign-in) with no element to hold it before
                self.notes.append(f"Step {index}: '{value}' was shown on this view after an action, so the step checks the page shows it.")
                return step.model_copy(update={"action": "expect_page_text", "element": None})
        return None

    @staticmethod
    def in_text_content(value: str, spec: LocatorSpec) -> bool:
        """Would a Playwright text check on this element see ``value``? Discovery drops empty values, so no ``text`` means no rendered text."""
        ev = spec.evidence or {}
        if not ev:
            return True  # nothing recorded about this element (an old repository): give it the benefit of the doubt
        wanted = re.sub(r"\s+", " ", value or "").strip()
        rendered = [ev.get("text") or "", ev.get("value") or "", *(ev.get("options") or [])]
        return any(wanted in re.sub(r"\s+", " ", str(raw)) for raw in rendered if raw)

    def ground_page_text(self, index: int, step: AutomationStep) -> tuple[AutomationStep | None, str]:
        """expect_page_text must be a text the current view (or, before the first element, the application) was observed to show."""
        value = (step.value or "").strip()
        if not value or ENV_RE.search(value):
            return None, f"step {index}: a page text check needs observed text"
        if self.evidence is None:
            return step, ""
        if self.evidence.level(value, None, self.view) in ("view", "app" if not self.view else "view"):
            return step, ""
        return None, f"step {index}: the text {value!r} was not observed on the '{self.view or 'application'}' view"

    def ground_page_checks(self, index: int, step: AutomationStep) -> tuple[AutomationStep | None, str]:
        """expect_url_contains / expect_title_contains must name something the application's URLs or titles contain."""
        value = (step.value or "").strip()
        if ENV_RE.search(value) or self.evidence is None:
            return step, ""
        supported = self.evidence.url_supported(value) if step.action == "expect_url_contains" else self.evidence.title_supported(value)
        if supported:
            return step, ""
        self.notes.append(f"Step {index}: {step.action} {value!r} was not observed anywhere in the application and was left out.")
        return None, ""
