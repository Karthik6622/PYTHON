"""Records the practical part of one lesson from content.py and verifies every file and every command output.

Usage on the cloud machine: python job.py   (lesson number in the LESSON environment variable)
"""

import contextlib
import ctypes
import json
import os
import re
import subprocess
import time
import traceback
import urllib.request

import pyautogui

import record_lesson as r
import stage
from course import LESSONS

NUMBER = int(os.environ["LESSON"])
LESSON = LESSONS[NUMBER]
PROJECT = r.PROJECT
OUT = os.path.join(r.OUT, f"lesson{NUMBER:02d}")
FIRST = """import { test, expect } from '@playwright/test';

test('get started link opens the installation page', async ({ page }) => {
  await page.goto('https://playwright.dev/');
  await page.getByRole('link', { name: 'Get started' }).click();
  await expect(page.getByRole('heading', { name: 'Installation' })).toBeVisible();
});
"""
TSCONFIG = {"compilerOptions": {"strict": True, "pretty": False, "target": "esnext", "module": "nodenext", "noEmit": True, "allowImportingTsExtensions": True,
                                "types": ["node"]}, "include": ["basics/**/*.ts"]}
written = {}
STEP, skipped, facts = [None], set(), {}


# ----------------------------------------------------------------- exact typing
class _Key(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("extra", ctypes.c_void_p),
                ("pad", ctypes.c_ulonglong)]


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("key", _Key)]


def type_exact(text, interval=0.045):
    """Sends characters as Unicode, so symbols like < > ` $ arrive exactly whatever the keyboard layout."""
    for char in text:
        if char == "\n":
            pyautogui.press("enter")
        else:
            for flags in (0x0004, 0x0004 | 0x0002):
                event = _Input(1, _Key(0, ord(char), flags, 0, None, 0))
                ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event))
        time.sleep(interval)


# ----------------------------------------------------------------- set up (not recorded)
def setup():
    r.prepare(keep_node=True, extra_settings={
        "window.zoomLevel": 1, "editor.fontSize": 22, "terminal.integrated.fontSize": 20, "editor.lineHeight": 1.45,
        "workbench.activityBar.location": "hidden", "editor.cursorSurroundingLines": 6, "breadcrumbs.enabled": False,
        "editor.stickyScroll.enabled": False, "chat.disableAIFeatures": LESSON.get("ai", False) is False,
        "terminal.integrated.stickyScroll.enabled": False,
        "security.workspace.trust.enabled": False, "explorer.autoReveal": True, "terminal.integrated.initialHint": False,
        "terminal.integrated.suggest.enabled": False, "editor.inlineSuggest.enabled": False, "javascript.suggest.autoImports": False,
        "typescript.suggest.autoImports": False, "[yaml]": {"editor.autoIndent": "none", "editor.insertSpaces": True, "editor.tabSize": 2},
        "[json]": {"editor.autoIndent": "none"}, "[jsonc]": {"editor.autoIndent": "none"}})
    r.ps("Set-ExecutionPolicy -Scope CurrentUser RemoteSigned -Force")
    for folder in ("WindowsPowerShell", "PowerShell"):
        path = os.path.join(os.path.expanduser("~"), "Documents", folder)
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, "Microsoft.PowerShell_profile.ps1"), "w") as handle:
            handle.write("Set-PSReadLineOption -PredictionSource None -ErrorAction SilentlyContinue\n")
    installer = os.path.join(os.environ["TEMP"], "vscode.exe")
    urllib.request.urlretrieve("https://update.code.visualstudio.com/latest/win32-x64-user/stable", installer)
    subprocess.run([installer, "/VERYSILENT", "/NORESTART", "/MERGETASKS=!runcode,addtopath"], check=True)
    os.makedirs(PROJECT, exist_ok=True)
    env = stage.fresh_env()

    def shell(command):
        subprocess.run(command, cwd=PROJECT, env=env, shell=True, check=True)

    shell("node --version")
    shell("npm init --yes playwright@latest -- --quiet --lang=ts")
    with open(os.path.join(PROJECT, "tests", "first.spec.ts"), "w", encoding="utf-8") as handle:
        handle.write(FIRST)
    if LESSON.get("ts"):  # TypeScript setup shown on camera in video 7
        shell("npm install -D typescript@5")
        shell("npm pkg set type=module")
        os.makedirs(os.path.join(PROJECT, "basics"), exist_ok=True)
        with open(os.path.join(PROJECT, "tsconfig.json"), "w") as handle:
            json.dump(TSCONFIG, handle, indent=2)
    if LESSON.get("clean", True):
        for name in ("example.spec.ts", "first.spec.ts"):
            with contextlib.suppress(OSError):
                os.remove(os.path.join(PROJECT, "tests", name))
    if LESSON.get("use"):  # a setting an earlier video added to the config
        config = os.path.join(PROJECT, "playwright.config.ts")
        with open(config, encoding="utf-8") as handle:
            text = handle.read()
        with open(config, "w", encoding="utf-8") as handle:
            handle.write(re.sub(r"// baseURL:.*", lambda _: LESSON["use"], text, count=1))
    for path, text in LESSON.get("files", {}).items():  # supporting files the lesson starts from
        os.makedirs(os.path.dirname(full(path)) or PROJECT, exist_ok=True)
        with open(full(path), "w", encoding="utf-8") as handle:
            handle.write(text)
    for command in LESSON.get("setup", []):
        shell(command)


def open_code():
    os.environ.pop("CI", None)  # behave like a viewer's own computer: no automatic retries
    exe = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Microsoft VS Code", "Code.exe")
    subprocess.Popen([exe, PROJECT, "--remote-debugging-port=9223", "--remote-allow-origins=*"], env=stage.fresh_env())
    r.code.spot(".monaco-workbench", timeout=120)
    time.sleep(8)
    r.vscode_front()
    stage.press("escape")
    stage.press("ctrl", "`")
    r.code.wait("PS ", 60)
    time.sleep(5)


# ----------------------------------------------------------------- actions
def full(path):
    return os.path.join(PROJECT, *path.split("/"))


def read(path):
    with open(full(path), encoding="utf-8") as handle:
        return handle.read().replace("\r\n", "\n")


def editor_click():
    stage.click(1250, 300, 0.4)


def open_file(path):
    stage.press("ctrl", "p")
    time.sleep(0.8)
    type_exact(path.split("/")[-1], 0.05)
    time.sleep(0.8)
    stage.press("enter")
    time.sleep(1.2)
    current[0] = path


def goto_line(number):
    editor_click()
    stage.press("ctrl", "g")
    type_exact(f"{number}\n", 0.08)
    time.sleep(0.5)


def line_of(path, needle):
    return next(i for i, line in enumerate(read(path).split("\n"), 1) if needle in line)


def save_and_check(path):
    stage.press("ctrl", "s")
    time.sleep(1.2)
    found = read(path).rstrip()
    if found != written[path].rstrip():
        raise RuntimeError(f"{path} differs from the script:\n{found!r}\nexpected\n{written[path]!r}")


current = [None]
panel = [True]


def show_panel(visible):
    if panel[0] != visible:
        stage.press("ctrl", "j")
        panel[0] = visible
        time.sleep(0.8)


def do_note(step):
    time.sleep(1.5)


def click_row(name):
    """Clicks the Explorer row whose label is exactly `name` (not a folder that merely contains it)."""
    found = r.code.run("""(() => { const el = [...document.querySelectorAll('.explorer-folders-view .monaco-list-row')]
        .find(e => e.textContent.trim() === %s); if (!el) return null; const b = el.getBoundingClientRect(), z = window.devicePixelRatio;
        return {x: window.screenX + (b.left + b.width / 2) * z, y: window.screenY + (b.top + b.height / 2) * z}; })()""" % json.dumps(name))
    if not found:
        raise RuntimeError("no explorer row named " + name)
    stage.click(found["x"], found["y"])


def do_new(step):
    path = step["path"]
    show_panel(False)
    folder, name = (path.rsplit("/", 1) + [""])[:2] if "/" in path else ("", path)
    row = ".explorer-folders-view .monaco-list-row"
    same = [p for p in written if p.startswith(folder + "/")]
    stage.glide(200, 420)
    if folder in ("basics", "tests", "pages"):
        os.makedirs(full(folder), exist_ok=True)
        time.sleep(1)
        click_row(same[-1].split("/")[-1] if same else folder)
    else:
        name = path  # typing folders with the name creates them
        stage.click(200, 805)  # empty space in the Explorer selects the project root
    time.sleep(1)
    r.code.click(".explorer-viewlet .action-label, .pane-header .action-label", "new file")
    time.sleep(1)
    type_exact(name, 0.09)
    time.sleep(0.5)
    stage.press("enter")
    time.sleep(2)
    written[path] = ""
    current[0] = path
    if not os.path.exists(full(path)):
        raise RuntimeError("file was not created: " + path)


def do_type(step):
    path = current[0]
    show_panel(False)
    editor_click()
    stage.press("ctrl", "end")
    type_exact(step["code"], LESSON.get("typing", 0.035))
    written[path] += step["code"]
    time.sleep(0.6)
    save_and_check(path)


def do_edit(step):
    path = current[0]
    show_panel(False)
    number = line_of(path, step["needle"])
    goto_line(number)
    stage.press("end")
    pyautogui.hotkey("shift", "home")
    time.sleep(1.2)
    type_exact(step["text"])
    lines = written[path].split("\n")
    old = lines[number - 1]
    lines[number - 1] = old[:len(old) - len(old.lstrip())] + step["text"]
    written[path] = "\n".join(lines)
    save_and_check(path)


def do_show(step):
    show_panel(False)
    if current[0] != step["path"]:
        open_file(step["path"])
        written.setdefault(step["path"], read(step["path"]))
    goto_line(step.get("line") or line_of(step["path"], step["needle"]))
    stage.press("home")
    for _ in range(step["lines"]):
        pyautogui.hotkey("shift", "down")
        time.sleep(0.12)
    time.sleep(1.5)


def wait_prompt(timeout=240):
    """The command has finished when the last terminal row is an empty prompt again."""
    end = time.time() + timeout
    while time.time() < end:
        rows = [row.strip() for row in r.code.terminal().split("\n") if row.strip()]
        if rows and re.search(r"^PS [^>]*>$", rows[-1]):
            return
        time.sleep(0.7)
    raise RuntimeError("command did not finish: " + r.code.terminal()[-800:])


def term(command):
    """Types a command and presses Enter once the terminal shows it (ignoring line wrapping)."""
    plain = re.sub(r"\s", "", command)
    for _ in range(3):
        stage.type_text(command, 0.06)
        time.sleep(1)
        if plain in re.sub(r"\s", "", r.code.terminal())[-len(plain) - 40:]:
            stage.press("enter")
            return
        r.log("terminal does not show", command, "::", r.code.terminal()[-300:])
        stage.press("escape")
        time.sleep(1)
    raise RuntimeError("could not type: " + command)


def terminal_command(command):
    show_panel(True)
    r.focus_terminal()
    term("cls")
    time.sleep(0.5)
    term(command)


def do_run(step):
    terminal_command(step["command"])
    time.sleep(1.5)
    wait_prompt()
    time.sleep(2)
    screen = r.code.terminal()
    r.log("OUTPUT", step["command"], "\n", screen.strip()[-900:])
    wanted = step["expect"].lower()
    for _ in range(12):  # long errors: scroll up so the viewer can read the important line
        if wanted in screen.lower():
            return
        stage.press("shift", "pageup")
        time.sleep(1)
        screen = r.code.terminal()
    raise RuntimeError(f"expected {step['expect']!r} from {step['command']}")


def do_web_open(step):
    import browser
    browser.open_(step["source"], PROJECT, step.get("login", False))


def do_web_show(step):
    import browser
    if not browser.show(step["how"], step["args"]):
        skipped.add(step["target"])
        r.mark("skip", key=STEP[0])


def do_web_inspect(step):
    import browser
    if step["target"] in skipped:
        r.mark("skip", key=STEP[0])
        return
    facts[step["target"]] = browser.inspect()


def do_web_prove(step):
    import browser
    if step["target"] in skipped:
        r.mark("skip", key=STEP[0])
        return
    css, xpath = browser.selectors(facts[step["target"]])
    query = css if step["kind"] == "css" else xpath
    browser.prove(query)
    r.mark("card", key=STEP[0], pairs=[[step["kind"].upper().replace("XPATH", "XPath"), query], ["We use", step["chosen"]]])


def do_web_click(step):
    import browser
    if not browser.click(step["text"]):
        r.mark("skip", key=STEP[0])


def do_web_scroll(step):
    import browser
    browser.scroll(step.get("amount", 600))


def do_web_close(step):
    import browser
    browser.close()
    r.vscode_front()


def do_serve(step):
    """Starts the Trace Viewer or report server behind the scenes, so the browser can open it."""
    subprocess.Popen(["powershell", "-NoProfile", "-Command", step["command"]], cwd=PROJECT, env=stage.fresh_env())
    time.sleep(12)


def do_view(step):
    """Opens a produced file, such as a screenshot, inside VS Code."""
    r.vscode_front()
    show_panel(False)
    stage.press("ctrl", "p")
    time.sleep(1)
    type_exact(step["name"], 0.08)
    time.sleep(1.5)
    stage.press("enter")
    time.sleep(3)
    current[0] = None


def do_slides(step):
    pass  # slides are drawn by the renderer


def do_command(step):
    """Runs a VS Code command from the command palette."""
    r.vscode_front()
    stage.press("f1")
    time.sleep(1.5)
    type_exact(step["name"], 0.06)
    time.sleep(1.5)
    stage.press("enter")
    time.sleep(step.get("seconds", 6))


def do_window(step):
    """Runs a command that opens its own window (inspector, codegen, trace viewer) and shows it."""
    terminal_command(step["command"])
    ui_window[0] = stage.window(step["title"], timeout=120)
    stage.maximize(ui_window[0])
    time.sleep(step.get("seconds", 8))


def do_window_close(step):
    ui_window[0].close()
    time.sleep(3)
    r.vscode_front()
    r.focus_terminal()
    stage.press("ctrl", "c")
    time.sleep(3)
    r.code.click(".panel .codicon-trash")  # close the used terminal, so the next command starts in a clean one
    time.sleep(1.5)
    stage.press("ctrl", "`")
    panel[0] = True
    r.code.wait("PS ", 60)
    time.sleep(3)


def do_mcp_start(step):
    """Starts the MCP server from the Start lens VS Code shows above mcp.json."""
    show_panel(False)
    r.code.click(".codelens-decoration a", "start", timeout=90)
    for _ in range(8):  # VS Code asks once whether you trust the server
        with contextlib.suppress(Exception):
            button = r.code.spot(".monaco-dialog-box .monaco-button", "trust", timeout=1)
            stage.click(button["x"], button["y"])
            break
        time.sleep(1)
    r.code.spot(".codelens-decoration a", "running", timeout=240)
    time.sleep(6)


ui_window = [None]


def do_ui_open(step):
    terminal_command("npx playwright test --ui")
    ui_window[0] = stage.window(r".*Playwright Test.*", timeout=90)
    stage.maximize(ui_window[0])
    time.sleep(6)


def do_ui_run(step):
    stage.click(135, 117)
    time.sleep(2)
    buttons = [b for b in ui_window[0].descendants(control_type="Button") if b.window_text().lower().startswith("run all")]
    if buttons:
        stage.click_element(buttons[0])
    time.sleep(25)


def do_ui_one(step):
    stage.click(190, 214)
    time.sleep(12)


def do_ui_close(step):
    ui_window[0].close()
    time.sleep(2)
    r.vscode_front()
    r.focus_terminal()
    stage.press("ctrl", "c")
    time.sleep(3)


def do_report_open(step):
    terminal_command("npx playwright show-report")
    r.code.wait("Serving HTML report", 60)
    r.report_window()
    time.sleep(4)


def do_report_close(step):
    r.vscode_front()
    r.focus_terminal()
    stage.press("ctrl", "c")
    time.sleep(3)


def main():
    os.makedirs(OUT, exist_ok=True)
    setup()
    open_code()
    process = subprocess.Popen([r.FFMPEG, "-y", "-v", "error", "-f", "gdigrab", "-framerate", "30", "-draw_mouse", "1", "-i", "desktop", "-c:v", "libx264",
                                "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-g", "60", os.path.join(OUT, "raw.mp4")], stdin=subprocess.PIPE)
    time.sleep(3)
    failed = False
    try:
        for index, step in enumerate(LESSON["steps"]):
            key = f"s{index:02d}"
            STEP[0] = key
            r.log("STEP", key, step["do"], step["say"][:60])
            r.mark("line", key=key)
            globals()["do_" + step["do"]](step)
            r.mark("line_end", key=key)
    except Exception:
        failed = True
        r.log(traceback.format_exc())
        pyautogui.screenshot(os.path.join(OUT, "failure.png"))
        with contextlib.suppress(Exception):
            r.log("terminal:", r.code.terminal()[-1500:])
    r.mark("end")
    process.communicate(b"q", timeout=120)
    with open(os.path.join(OUT, "events.json"), "w", encoding="utf-8") as handle:
        json.dump({"events": r.EVENTS, "clicks": stage.CLICKS}, handle)
    if failed:
        raise SystemExit(1)
    r.log("RECORDED lesson", NUMBER)


main()
