"""Playwright + Python (pytest) project renderer."""

from __future__ import annotations

import json
from pathlib import Path

from ats.generation.adapters.common import (
    ENV_EXAMPLE,
    ENV_PLACEHOLDER,
    GITIGNORE,
    FrameworkAdapter,
    RenderContext,
    attr_of,
    case_function_name,
    comment_safe,
    locators_json,
    module_slug,
    pascal,
    py_ident,
    py_str,
    readme,
    step_text,
)
from ats.models import AutomationStep

TESTS_DIR = "tests/web"  # every channel keeps its tests (and conftest.py) in its own folder: tests/web, tests/api, tests/mobile
RUNTIME_DIR = Path(__file__).with_name("runtime_py")
DISCOVERY_DIR = Path(__file__).resolve().parents[2] / "discovery"


def _runtime(name: str) -> str:
    return (RUNTIME_DIR / name).read_text(encoding="utf-8")


LOCATORS_PY = _runtime("locators.py")
APP_PY = _runtime("app.py")
CONFTEST_PY = _runtime("conftest.py")
# Shared with discovery: the generated tests open, sign in and navigate with exactly the code that explored the application.
NAV_PY = (DISCOVERY_DIR / "runtime_nav.py").read_text(encoding="utf-8")
ACTIONS_JS = (DISCOVERY_DIR / "actions.js").read_text(encoding="utf-8")

BASE_PAGE_PY = '''from __future__ import annotations

from playwright.sync_api import Locator


class BasePage:
    path = "/"

    def __init__(self, app) -> None:
        self.app = app

    def locator(self, key: str) -> Locator:
        return self.app.locator(key)

    def open(self) -> None:
        self.app.goto(self.path)
'''

PYTEST_INI = """[pytest]
testpaths = tests
addopts = -p no:cacheprovider --junitxml=reports/junit.xml --screenshot=only-on-failure --tracing=retain-on-failure --output=reports/artifacts
junit_family = xunit2
markers =
    tc(id): the test case identifier this test implements
"""


def _val(text: str) -> str:
    return f"app.val({py_str(text)})" if ENV_PLACEHOLDER.search(text) else py_str(text)


class PlaywrightPythonAdapter(FrameworkAdapter):
    key = "playwright_python"
    views = True  # tests start on a discovered view (sign-in and recorded clicks are replayed by the runtime)
    test_imports = ("import re", "", "import pytest", "from playwright.sync_api import expect")
    selenium = False

    def runtime_files(self, ctx: RenderContext) -> dict[str, str]:
        return {
            "utils/locators.py": LOCATORS_PY,
            "utils/app.py": APP_PY,
            f"{TESTS_DIR}/conftest.py": CONFTEST_PY.replace('"__BASE_URL__"', py_str(ctx.base_url)),
            "utils/nav.py": NAV_PY,
            "utils/actions.js": ACTIONS_JS,
            "config/views.json": json.dumps(ctx.views or {"views": {}}, indent=2, ensure_ascii=False) + "\n",
            "config/auth.json": json.dumps(ctx.auth or {}, indent=2) + "\n",
            "pytest.ini": PYTEST_INI,
            "pages/base_page.py": BASE_PAGE_PY,
            "requirements.txt": f"pytest>=8.0\npytest-playwright>=0.5\npytest-xdist>=3.5\nplaywright=={ctx.playwright_version}\n",
        }

    def readme_text(self, ctx: RenderContext) -> str:
        return readme(
            ctx, "Playwright + Python",
            "pip install -r requirements.txt\nplaywright install chromium firefox webkit",
            f"pytest --browser {ctx.browser if ctx.browser in ('chromium', 'firefox', 'webkit') else 'chromium'}",
        )  # fmt: skip

    def render(self, ctx: RenderContext) -> dict[str, str]:
        files: dict[str, str] = {}
        used: dict[str, list[str]] = {}
        for item in ctx.cases:
            for step in item.script.steps:
                if step.element:
                    spec = ctx.locators[step.element]
                    used.setdefault(spec.page_key, [])
                    if step.element not in used[spec.page_key]:
                        used[spec.page_key].append(step.element)

        def ref(key: str) -> str:
            return f"app.pages.{py_ident(ctx.locators[key].page_key, 'page')}.{attr_of(key)}"

        for module_key, items in ctx.modules().items():
            files[f"{TESTS_DIR}/test_{module_slug(module_key)}.py"] = self._tests(module_key, items, ref, ctx.locators)
        for page_key, keys in used.items():
            files[f"pages/{py_ident(page_key, 'page')}_page.py"] = self._page(ctx, page_key, keys)
        files["pages/__init__.py"] = self._pages_init(used)
        files["utils/__init__.py"] = ""
        files["tests/__init__.py"] = ""
        files[f"{TESTS_DIR}/__init__.py"] = ""
        files.update(self.runtime_files(ctx))
        files["config/locators.json"] = locators_json(ctx, selenium=self.selenium)
        files["README.md"] = self.readme_text(ctx)
        files[".gitignore"] = GITIGNORE
        files[".env.example"] = ENV_EXAMPLE
        return files

    # ------------------------------------------------------------------
    def _tests(self, module: str, items: list, ref, ctx_locators: dict) -> str:  # type: ignore[no-untyped-def]
        lines = [f'"""Automated tests for module: {comment_safe(module)} (generated by RK Testing Studio)."""', "", *self.test_imports, ""]
        for item in items:
            tc, script = item.test_case, item.script
            lines += [
                "",
                f"@pytest.mark.tc({py_str(tc.test_case_id)})",
                f"def {case_function_name(tc.test_case_id, tc.title)}(app):",
                f'    """{tc.test_case_id}: {comment_safe(tc.title)}',
                "",
                f"    Scenario: {tc.scenario_id}",
                f"    Expected: {comment_safe(tc.expected_result, 240)}",
            ]
            if script.notes:
                lines.append(f"    Note: {comment_safe(script.notes, 240)}")
            lines.append('    """')
            steps = list(script.steps)
            start = self._start_view(steps, ctx_locators) if self.views else None
            if start:
                while steps and steps[0].action == "goto":  # the runtime opens the start view itself
                    steps.pop(0)
                lines.append(f"    with app.step({py_str('Open the application on the ' + start + ' view')}, action='open_view', element=''):")
                lines.append(f"        app.open_view({py_str(start)})")
            for step in steps:
                lines.append(f"    with app.step({py_str(step_text(step, tc))}, action={py_str(step.action)}, element={py_str(step.element or '')}):")
                lines.append(f"        {self._statement(step, ref)}")
            if not script.steps:
                lines.append("    pytest.skip('No automatable steps')")
        return "\n".join(lines) + "\n"

    @staticmethod
    def _start_view(steps: list[AutomationStep], locators: dict) -> str | None:
        """The discovered view the first element of the script lives on."""
        for step in steps:
            if step.element and step.element in locators:
                return locators[step.element].page_key or None
        return None

    @staticmethod
    def _statement(step: AutomationStep, ref) -> str:  # type: ignore[no-untyped-def]
        loc = ref(step.element) if step.element else ""
        v = _val(step.value or "")
        settle = "; app.settle()"
        mapping = {
            "goto": f"app.goto({v})",
            "click": f"app.click({loc})",
            "dblclick": f"app.click({loc}, double=True)",
            "fill": f"{loc}.fill({v})",
            "clear": f"{loc}.clear()",
            "select": f"app.select({loc}, {v})",
            "check": f"app.check({loc})",
            "uncheck": f"app.check({loc}, checked=False)",
            "press": f"{loc}.press({v}){settle}",
            "hover": f"{loc}.hover()",
            "expect_visible": f"expect({loc}).to_be_visible()",
            "expect_hidden": f"expect(app.locator({py_str(step.element or '')}, wait=False)).to_be_hidden()",
            "expect_text": f"expect({loc}).to_contain_text({v})",
            "expect_value": f"expect({loc}).to_have_value({v})",
            "expect_enabled": f"expect({loc}).to_be_enabled()",
            "expect_disabled": f"expect({loc}).to_be_disabled()",
            "expect_url_contains": f"expect(app.page).to_have_url(re.compile(re.escape({v})))",
            "expect_title_contains": f"expect(app.page).to_have_title(re.compile(re.escape({v})))",
            "expect_page_text": f"expect(app.page.get_by_text({v}).first).to_be_visible()",
        }
        return mapping[step.action]

    @staticmethod
    def _page(ctx: RenderContext, page_key: str, keys: list[str]) -> str:
        url = next((ctx.locators[k].page_url for k in keys if ctx.locators[k].page_url), "/")
        from urllib.parse import urlparse

        path = urlparse(url).path or "/"
        if urlparse(url).query:
            path += "?" + urlparse(url).query
        lines = [
            "from __future__ import annotations", "", "from playwright.sync_api import Locator", "", "from pages.base_page import BasePage", "", "",
            f"class {pascal(page_key)}Page(BasePage):",
            f'    """Page object for {comment_safe(path)}"""', "", f"    path = {py_str(path)}",
        ]  # fmt: skip
        for key in keys:
            spec = ctx.locators[key]
            lines += [
                "", "    @property", f"    def {attr_of(key)}(self) -> Locator:",
                f'        """{comment_safe(spec.intent or spec.name or spec.role or key, 80)}"""', f"        return self.locator({py_str(key)})",
            ]  # fmt: skip
        return "\n".join(lines) + "\n"

    @staticmethod
    def _pages_init(used: dict[str, list[str]]) -> str:
        lines = ["from __future__ import annotations", ""]
        for page_key in used:
            lines.append(f"from pages.{py_ident(page_key, 'page')}_page import {pascal(page_key)}Page")
        lines += ["", "", "class Pages:", "    def __init__(self, app) -> None:"]
        lines += [f"        self.{py_ident(k, 'page')} = {pascal(k)}Page(app)" for k in used] or ["        pass"]
        return "\n".join(lines) + "\n"
