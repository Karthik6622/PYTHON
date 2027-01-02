"""Opens the real website in Edge, shows the target element, inspects it in DevTools and proves the selector."""

import glob
import json
import os
import pathlib
import tempfile
import time

import pyautogui
from playwright.sync_api import sync_playwright

import record_lesson as r
import stage

_state = {"play": None, "context": None, "page": None, "devtools": False, "target": None, "scale": None}


def _window():
    return stage.window(r".*(Microsoft.{0,3} ?Edge|DevTools).*", timeout=30)


def open_(source, project, login=False):
    scale = 1.15 if "localhost" in source.get("url", "") else 1.5  # tool screens need more room than web pages
    if _state["context"] is not None and _state["scale"] != scale:
        close()
    if _state["context"] is None:
        _state["scale"] = scale
        profile = tempfile.mkdtemp(prefix="rk-web-")
        os.makedirs(os.path.join(profile, "Default"))
        with open(os.path.join(profile, "Default", "Preferences"), "w") as handle:
            json.dump({"devtools": {"preferences": {"currentDockState": '"right"', "uiTheme": '"dark"', "help.show-release-note": "false"}}}, handle)
        _state["play"] = sync_playwright().start()
        _state["context"] = _state["play"].chromium.launch_persistent_context(
            profile, channel="msedge", headless=False, no_viewport=True,
            args=["--window-position=0,0", "--window-size=1920,940", f"--force-device-scale-factor={scale}",
                  "--disable-features=msEdgeSidebarV2,msImplicitSignin,msShoppingTrigger", "--no-first-run"],
            chromium_sandbox=True, ignore_default_args=["--enable-automation", "--no-sandbox"])
        _state["page"] = _state["context"].pages[0] if _state["context"].pages else _state["context"].new_page()
        stage.maximize(_window())
    page = _state["page"]
    if "url" in source:
        page.goto(source["url"])
    else:
        if "file" in source:
            path = pathlib.Path(project, source["file"])
        elif "glob" in source:
            path = pathlib.Path(max(glob.glob(os.path.join(project, source["glob"]), recursive=True), key=os.path.getmtime))
        else:
            path = pathlib.Path(tempfile.gettempdir(), "practice.html")
            path.write_text("<!doctype html><meta charset='utf-8'><title>Practice page</title>"
                            "<body style='font:22px Segoe UI;padding:30px'>" + source["html"], encoding="utf-8")
        page.goto(path.as_uri())
    page.wait_for_load_state("load")
    if login:
        page.get_by_placeholder("Username").fill("standard_user")
        page.get_by_placeholder("Password").fill("secret_sauce")
        page.get_by_role("button", name="Login").click()
        page.wait_for_url("**/inventory.html")
    if "todomvc" in source.get("url", ""):  # one item, so that the list and counter exist to be inspected
        box = page.get_by_placeholder("What needs to be done?")
        box.fill("Learn Playwright")
        box.press("Enter")
    time.sleep(3)


def _find(how, args, timeout=6000):
    page = _state["page"]
    method = {"role": page.get_by_role, "placeholder": page.get_by_placeholder, "label": page.get_by_label, "text": page.get_by_text,
              "testid": page.get_by_test_id, "css": page.locator}[how]
    found = method(args[0], name=args[1]) if how == "role" and len(args) > 1 else method(args[0])
    found = found.first
    found.wait_for(state="visible", timeout=timeout)
    return found


def _screen_point(element):
    """Where the middle of the element is on the real screen."""
    element.scroll_into_view_if_needed()
    box = element.bounding_box()
    at = _state["page"].evaluate("""() => ({x: window.screenX, y: window.screenY, top: window.outerHeight - window.innerHeight,
        ratio: window.devicePixelRatio, side: _devtoolsSide = window.__side ?? (window.__side = (window.outerWidth - window.innerWidth) / 2)})""")
    return ((at["x"] + at["side"] + box["x"] + box["width"] / 2) * at["ratio"],
            (at["y"] + at["top"] + box["y"] + box["height"] / 2) * at["ratio"])


def show(how, args):
    """Outlines the element we are about to automate and points at it. False when the page does not have it."""
    try:
        element = _find(how, args)
    except Exception as error:  # the element appears only after an action; leave this inspection out
        r.log("not on page", how, args, error)
        return False
    _state["target"] = element
    element.evaluate("e => { e.style.outline = '4px solid #ff3366'; e.style.outlineOffset = '3px'; }")
    stage.glide(*_screen_point(element), seconds=1.4)
    time.sleep(2.5)
    return True


def inspect():
    """DevTools inspect mode, then a real click on the element, as a student would do it. Returns facts about it."""
    element = _state["target"]
    element.evaluate("e => { e.style.outline = ''; }")
    _state["page"].evaluate("() => { window.__side = (window.outerWidth - window.innerWidth) / 2; }")
    stage.press("ctrl", "shift", "c")
    time.sleep(5 if not _state["devtools"] else 2)
    _state["devtools"] = True
    x, y = _screen_point(element)
    stage.glide(x, y, seconds=1.4)
    time.sleep(2.5)  # the tooltip shows tag, size, accessible name and role
    stage.click(x, y, 0.2)
    time.sleep(3)
    return element.evaluate("""e => ({tag: e.tagName.toLowerCase(), id: e.id, name: e.getAttribute('name'), cls: e.classList[0] || '',
        test: e.getAttribute('data-test') || e.getAttribute('data-testid'), text: (e.innerText || e.value || '').trim().slice(0, 30)})""")


def selectors(facts):
    """A CSS selector and an XPath for the inspected element, from its own attributes."""
    tag = facts["tag"]
    if facts["id"]:
        return f"#{facts['id']}", f"//{tag}[@id='{facts['id']}']"
    for attribute, value in (("data-test", facts["test"]), ("name", facts["name"])):
        if value:
            return f"[{attribute}=\"{value}\"]", f"//{tag}[@{attribute}='{value}']"
    if facts["cls"]:
        return f"{tag}.{facts['cls']}", f"//{tag}[contains(@class,'{facts['cls']}')]"
    if facts["text"] and "\n" not in facts["text"] and "'" not in facts["text"]:
        return tag, f"//{tag}[normalize-space()='{facts['text']}']"
    return tag, f"//{tag}"


def prove(query):
    """Types a selector into the search box of the Elements panel, which reports how many elements match."""
    stage.press("ctrl", "f")
    time.sleep(1)
    stage.press("ctrl", "a")
    stage.type_text(query, 0.11)
    time.sleep(3.5)


def click(text):
    """A real click on visible text, used to walk through the Trace Viewer and the HTML report."""
    page = _state["page"]
    for found in (page.get_by_role("tab", name=text), page.get_by_text(text, exact=True), page.get_by_text(text)):
        try:
            found.first.wait_for(state="visible", timeout=2500)
        except Exception:
            continue
        before = page.url
        link = found.first.evaluate("e => !!e.closest('a')")
        stage.click(*_screen_point(found.first), seconds=1.1)
        time.sleep(2.5)
        if link and page.url == before:
            found.first.click()
            time.sleep(2.5)
        return True
    r.log("nothing to click for", text)
    return False


def scroll(amount):
    stage.glide(700, 500)
    for _ in range(6):
        pyautogui.scroll(-amount // 6)
        time.sleep(0.25)
    time.sleep(2)


def close():
    if _state["context"]:
        _state["context"].close()
        _state["play"].stop()
    _state.update(play=None, context=None, page=None, devtools=False, target=None)
