"""Records lesson 1 on a clean GitHub Windows machine: real installs, real typing, real test results."""

import asyncio
import contextlib
import ctypes
import faulthandler
import glob
import json
import os
import shutil
import subprocess
import threading
import time
import traceback
import urllib.request

import cv2
import edge_tts
import imageio_ffmpeg
import numpy as np
import pyautogui
import websocket
from pywinauto import Desktop

import stage
from narration import LINES

OUT = os.path.abspath("out")
VOICE_DIR = os.path.join(OUT, "voice")
HOME = os.path.expanduser("~")
DOWNLOADS = os.path.join(HOME, "Downloads")
PROJECT = os.path.join(HOME, "playwright-course")
VOICE, RATE = "en-US-AndrewNeural", "-4%"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
EVENTS, DURATIONS = [], {}
os.makedirs(VOICE_DIR, exist_ok=True)


def log(*parts):
    print(f"[{time.strftime('%H:%M:%S')}]", *parts, flush=True)


def shot(name):
    pyautogui.screenshot(os.path.join(OUT, f"{name}.png"))


def ps(command):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command], capture_output=True, text=True)


# ----------------------------------------------------------------- narration
async def speak_all():
    for key, text in LINES.items():
        audio = os.path.join(VOICE_DIR, f"{key}.mp3")
        for attempt in range(8):
            try:
                words = []
                with open(audio, "wb") as handle:
                    async for chunk in edge_tts.Communicate(text, VOICE, rate=RATE, boundary="WordBoundary").stream():
                        if chunk["type"] == "audio":
                            handle.write(chunk["data"])
                        elif chunk["type"] == "WordBoundary":
                            words.append((chunk["offset"] / 1e7, (chunk["offset"] + chunk["duration"]) / 1e7, chunk["text"]))
                if words:
                    DURATIONS[key] = words[-1][1] + 0.3
                    with open(os.path.join(VOICE_DIR, f"{key}.json"), "w", encoding="utf-8") as handle:
                        json.dump({"text": text, "words": words}, handle)
                    break
            except Exception as error:
                log("tts retry", key, error)
            await asyncio.sleep(3)
        else:
            raise SystemExit("no voice for " + key)


def mark(kind, **data):
    EVENTS.append({"kind": kind, "time": time.time(), **data})


@contextlib.contextmanager
def say(key, zoom=None):
    """Speak one line while the enclosed actions happen; stay on screen until the line ends."""
    start = time.time()
    mark("line", key=key, zoom=zoom)
    log("LINE", key)
    yield
    time.sleep(max(0, DURATIONS[key] - (time.time() - start)) + 0.5)
    mark("line_end", key=key)


@contextlib.contextmanager
def fast():
    mark("fast_start")
    yield
    mark("fast_end")


def chapter(title):
    mark("chapter", title=title)


def box(window, pad=40):
    r = window.rectangle()
    return [r.left - pad, r.top - pad, r.width() + 2 * pad, r.height() + 2 * pad]


# ----------------------------------------------------------------- consoles
def consoles():
    return [w for w in Desktop(backend="uia").windows() if "powershell" in w.window_text().lower()]


def console_text(win):
    try:
        documents = [win] + win.descendants()
        for item in documents:
            try:
                return item.iface_text.DocumentRange.GetText(-1)
            except Exception:
                continue
    except Exception:
        pass
    return ""


def wait_console(win, needle, timeout=30, count=1):
    end = time.time() + timeout
    while time.time() < end:
        if console_text(win).lower().count(needle.lower()) >= count:
            return True
        time.sleep(0.5)
    log("console did not show", needle, "::", console_text(win)[-600:])
    return False


def run_dialog_powershell():
    before = {w.handle for w in consoles()}
    stage.press("win", "r")
    time.sleep(1.5)
    stage.type_text("powershell", 0.1)
    time.sleep(0.6)
    stage.press("enter")
    for _ in range(40):
        time.sleep(0.5)
        new = [w for w in consoles() if w.handle not in before]
        if new:
            time.sleep(2.5)
            win = new[0]
            win.move_window(260, 140, 1400, 760) if hasattr(win, "move_window") else None
            with contextlib.suppress(Exception):
                win.set_focus()
            return win
    raise RuntimeError("PowerShell did not open: " + str(stage.windows()))


def command(text):
    stage.type_text(text, 0.08)
    time.sleep(0.5)
    stage.press("enter")


def focus_by_click(win):
    """Click the window's title bar, as a person would, to bring it forward."""
    with contextlib.suppress(Exception):
        win.set_focus()
    r = win.rectangle()
    stage.click(r.left + r.width() // 2, r.top + 14)


# ----------------------------------------------------------------- VS Code
class Code:
    """Reads the VS Code screen through DevTools so we know when to click; input stays real."""

    PORT = 9223

    def __init__(self):
        self.id = 0

    def run(self, expression):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.PORT}/json", timeout=10) as response:
            pages = [p for p in json.load(response) if p["type"] == "page" and "workbench" in p["url"]]
        socket = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], timeout=30)
        self.id += 1
        socket.send(json.dumps({"id": self.id, "method": "Runtime.evaluate", "params": {"expression": expression, "returnByValue": True}}))
        while True:
            message = json.loads(socket.recv())
            if message.get("id") == self.id:
                socket.close()
                return message["result"]["result"].get("value")

    def spot(self, selector, text="", timeout=30):
        script = """(() => {{
          const el = [...document.querySelectorAll({s})].find(e => e.offsetParent !== null &&
              ((e.getAttribute('aria-label') || '') + ' ' + e.textContent).toLowerCase().includes({t}));
          if (!el) return null;
          const r = el.getBoundingClientRect(), z = window.devicePixelRatio;
          return {{x: window.screenX + (r.left + r.width / 2) * z, y: window.screenY + (r.top + r.height / 2) * z}};
        }})()""".format(s=json.dumps(selector), t=json.dumps(text.lower()))
        end = time.time() + timeout
        while time.time() < end:
            with contextlib.suppress(Exception):
                found = self.run(script)
                if found:
                    return found
            time.sleep(0.7)
        raise RuntimeError(f"VS Code element not found: {selector} {text}")

    def click(self, selector, text="", **kw):
        spot = self.spot(selector, text, **kw)
        stage.click(spot["x"], spot["y"])

    def terminal(self):
        with contextlib.suppress(Exception):
            return (self.run("[...document.querySelectorAll('.xterm-rows > div')].map(d => d.textContent).join('\\n')") or "").replace("\xa0", " ")
        return ""

    def wait(self, needle, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            if needle.lower() in self.terminal().lower():
                return True
            time.sleep(0.7)
        log("terminal did not show", needle, "::", self.terminal()[-1200:])
        return False


code = Code()


def focus_terminal():
    code.click(".terminal-wrapper .xterm-screen")


def term(text):
    """Types a command in the VS Code terminal and presses Enter only once the screen shows it correctly."""
    for _ in range(3):
        stage.type_text(text, 0.08)
        time.sleep(0.9)
        rows = [row for row in code.terminal().split("\n") if row.strip()]
        if rows and text in "".join(rows[-2:]):
            stage.press("enter")
            return
        log("terminal shows", rows[-2:], "instead of", text)
        stage.press("escape")
        time.sleep(1)
    raise RuntimeError("could not type: " + text)


def trust_folder():
    """Answers VS Code's workspace trust question, if it is on screen."""
    script = """(() => {
      const el = [...document.querySelectorAll('.monaco-dialog-box .monaco-button')].find(e => {
        const t = e.textContent.toLowerCase(); return t.includes('trust') && !t.includes("don't") && !t.startsWith('no'); });
      if (!el) return null;
      const r = el.getBoundingClientRect(), z = window.devicePixelRatio;
      return {x: window.screenX + (r.left + r.width / 2) * z, y: window.screenY + (r.top + r.height / 2) * z, text: el.textContent};
    })()"""
    for _ in range(8):
        with contextlib.suppress(Exception):
            found = code.run(script)
            if found:
                log("trust button", found["text"])
                with say("trust"):
                    stage.click(found["x"], found["y"])
                time.sleep(2)
                return True
        time.sleep(0.8)
    return False


# ----------------------------------------------------------------- off-camera preparation
def prepare(keep_node=False, extra_settings=None):
    stage.set_resolution()
    remove = ("Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* | Where-Object DisplayName -eq 'Node.js' | "
              "ForEach-Object { Start-Process msiexec -ArgumentList '/x', $_.PSChildName, '/qn' -Wait }")
    if not keep_node:
        ps(remove)
        shutil.rmtree(r"C:\Program Files\nodejs", ignore_errors=True)
        shutil.rmtree(os.path.join(os.environ["APPDATA"], "npm"), ignore_errors=True)
    for folder in (os.path.join(HOME, "Desktop"), r"C:\Users\Public\Desktop"):
        for link in glob.glob(os.path.join(folder, "*.lnk")):
            with contextlib.suppress(OSError):
                os.remove(link)
    # classic console window, large font
    stage.console_font(24)
    ps("New-Item -Path 'HKCU:\\Console\\%%Startup' -Force | Out-Null; "
       "foreach($n in 'DelegationConsole','DelegationTerminal'){ Set-ItemProperty 'HKCU:\\Console\\%%Startup' $n '{B23D10C0-E52E-411E-9D5B-C09FDF709C7D}' }")
    # the default on Windows client computers
    log(ps("Set-ExecutionPolicy -Scope CurrentUser Restricted -Force; Get-ExecutionPolicy -List | Out-String").stdout)
    ps("New-Item -Path 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Edge' -Force | Out-Null; "
       "Set-ItemProperty 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Edge' HideFirstRunExperience 1 -Type DWord; "
       "Set-ItemProperty 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Edge' DefaultBrowserSettingEnabled 0 -Type DWord")
    settings = os.path.join(os.environ["APPDATA"], "Code", "User")
    os.makedirs(settings, exist_ok=True)
    with open(os.path.join(settings, "settings.json"), "w", encoding="utf-8") as handle:
        json.dump({
            "window.zoomLevel": 1, "editor.fontSize": 18, "terminal.integrated.fontSize": 17, "editor.minimap.enabled": False,
            "window.newWindowDimensions": "maximized", "workbench.startupEditor": "none", "workbench.welcomePage.experimentalOnboarding": False,
            "chat.disableAIFeatures": True, "update.mode": "none", "telemetry.telemetryLevel": "off", "extensions.ignoreRecommendations": True,
            "editor.autoClosingBrackets": "never", "editor.autoClosingQuotes": "never", "editor.autoIndent": "none",
            "editor.quickSuggestions": False, "editor.suggestOnTriggerCharacters": False, "editor.parameterHints.enabled": False,
            "editor.acceptSuggestionOnEnter": "off", "editor.hover.enabled": False, "terminal.integrated.gpuAcceleration": "off",
            "workbench.secondarySideBar.defaultVisibility": "hidden", "git.openRepositoryInParentFolders": "never",
            "terminal.integrated.defaultProfile.windows": "Windows PowerShell",
            "workbench.colorTheme": "Default Dark Modern", "window.restoreWindows": "none",
            **(extra_settings or {}),
        }, handle, indent=1)
    # the cloud image shows a one-off "System Properties" notice on the desktop
    user32 = ctypes.windll.user32
    for _ in range(3):
        handle = user32.FindWindowW(None, "System Properties")
        if not handle:
            break
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        log("closing notice:", ps(f"(Get-Process -Id {pid.value}).ProcessName").stdout.strip())
        user32.PostMessageW(handle, 0x0010, 0, 0)  # WM_CLOSE
        time.sleep(1)
        if user32.IsWindow(handle):
            log(ps(f"Stop-Process -Id {pid.value} -Force").stderr[:300])
            time.sleep(1)
    for win in Desktop(backend="uia").windows():
        if win.window_text() and win.window_text() not in ("Taskbar", "Program Manager"):
            with contextlib.suppress(Exception):
                win.minimize()
    log("windows", stage.windows())


def start_recording():
    raw = os.path.join(OUT, "raw.mp4")
    process = subprocess.Popen([FFMPEG, "-y", "-v", "error", "-f", "gdigrab", "-framerate", "30", "-draw_mouse", "1", "-i", "desktop",
                                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-g", "60", raw],
                               stdin=subprocess.PIPE)
    time.sleep(3)
    return process


# ----------------------------------------------------------------- lesson
def open_download(installer):
    """Clicks "Open file" in Edge's downloads list, as a student would."""
    for _ in range(10):
        with contextlib.suppress(Exception):
            links = [e for e in Desktop(backend="uia").window(title_re=".*Edge.*", found_index=0).descendants()
                     if e.window_text() == "Open file"]
            if links:
                stage.click_element(links[0])  # the newest download is listed first
                return
        time.sleep(1)
        with contextlib.suppress(Exception):
            stage.window(r".*Edge.*", timeout=3).set_focus()
        stage.press("ctrl", "j")
    log("no Open file link; starting the installer directly", installer)
    os.startfile(installer)


def install_node():
    chapter("Check for Node.js")
    with say("precheck_open"):
        old = run_dialog_powershell()
    with say("precheck_run", box(old)):
        command("node --version")
    wait_console(old, "not recognized")
    with say("precheck_error", box(old)):
        pass
    old.minimize()

    chapter("Download Node.js")
    edge = stage.Edge(os.path.join(os.environ["TEMP"], "lesson-edge"))
    win = stage.window(r".*Edge.*")
    win.minimize()
    time.sleep(1)
    with say("site"):
        buttons = [b for b in Desktop(backend="uia").window(title="Taskbar").descendants(control_type="Button")
                   if "edge" in b.window_text().lower() and "running" in b.window_text().lower()]
        if buttons:
            stage.click_element(buttons[-1])
        else:
            win.restore()
        time.sleep(1.5)
        edge.go("nodejs.org/en/download")
    with say("lts", [380, 160, 960, 540]):
        stage.glide(620, 262)
    with say("download"):
        edge.click_text("Windows Installer (.msi)")
    installer = None
    with fast():
        for _ in range(180):
            found = glob.glob(os.path.join(DOWNLOADS, "node-*.msi"))
            if found:
                installer = found[0]
                break
            time.sleep(1)
    time.sleep(1)
    with say("openfile"):
        open_download(installer)
    return old, edge


def node_wizard():
    chapter("Install Node.js with the Setup Wizard")

    def wizard():
        return stage.window(r"Node\.js Setup", timeout=60, backend="win32")

    def button(win, label):
        return next(c for c in win.children() if c.is_visible() and c.window_text().replace("&", "") == label)

    win = wizard()
    time.sleep(1)
    zoom = box(win, 90)
    with say("w_welcome", zoom):
        time.sleep(3)
    stage.click_element(button(win, "Next"))
    time.sleep(1.5)
    win = wizard()
    with say("w_license", zoom):
        time.sleep(2)
        stage.click_element(next(c for c in win.children() if "accept the terms" in c.window_text().replace("&", "").lower()))
    stage.click_element(button(win, "Next"))
    time.sleep(1.5)
    for key in ("w_folder", "w_custom", "w_tools"):
        win = wizard()
        with say(key, zoom):
            pass
        stage.click_element(button(win, "Next"))
        time.sleep(1.5)
    win = wizard()
    with say("w_ready", zoom):
        pass
    stage.click_element(button(win, "Install"))
    time.sleep(1)
    with say("w_progress", zoom):
        pass
    with fast():
        for _ in range(600):
            win = wizard()
            if any(c.window_text().replace("&", "") == "Finish" and c.is_visible() for c in win.children()):
                break
            time.sleep(1)
    with say("w_finish", zoom):
        time.sleep(2)
    stage.click_element(button(win, "Finish"))
    time.sleep(2)


def verify_node(old):
    chapter("Fix: 'node is not recognized'")
    with say("old_window"):
        for w in Desktop(backend="uia").windows():
            if "Edge" in w.window_text():
                w.minimize()
        old.restore()
        time.sleep(1)
        focus_by_click(old)
        command("node --version")
    wait_console(old, "not recognized", count=2)
    with say("old_explain", box(old)):
        time.sleep(DURATIONS["old_explain"] - 2.5)
        command("exit")
    time.sleep(1.5)
    with say("new_window"):
        win = run_dialog_powershell()
    with say("node_ok", box(win)):
        command("node --version")
        wait_console(win, "v2")
    chapter("Fix: 'running scripts is disabled'")
    with say("npm_try", box(win)):
        command("npm --version")
    wait_console(win, "disabled")
    with say("npm_error", box(win)):
        pass
    with say("policy", box(win)):
        command("Set-ExecutionPolicy -Scope CurrentUser RemoteSigned")
    wait_console(win, "[Y] Yes")
    with say("policy_yes", box(win)):
        command("y")
    time.sleep(1)
    with say("npm_ok", box(win)):
        command("npm --version")
        time.sleep(3)
    shot("verify_node")
    log(console_text(win)[-900:])
    command("exit")
    time.sleep(1)


def install_vscode(edge):
    chapter("Install VS Code")
    # only for the recorder: lets it read the VS Code screen; the student types the same "code ." command
    profile = os.path.join(HOME, "Documents", "WindowsPowerShell")
    os.makedirs(profile, exist_ok=True)
    with open(os.path.join(profile, "Microsoft.PowerShell_profile.ps1"), "w") as handle:
        handle.write('function code { & "$env:LOCALAPPDATA\\Programs\\Microsoft VS Code\\Code.exe" @args --remote-debugging-port=9223 '
                     '"--remote-allow-origins=*" }\n')
    with say("vs_site"):
        edge_window = stage.window(r".*Edge.*")
        edge_window.restore()
        edge.go("code.visualstudio.com")
    with say("vs_download"):
        edge.click_text("Download for Windows")
    installer = None
    with fast():
        for _ in range(400):
            found = glob.glob(os.path.join(DOWNLOADS, "VSCodeUserSetup*.exe"))
            if found:
                installer = found[0]
                break
            time.sleep(1)
    time.sleep(2)
    with say("vs_open"):
        open_download(installer)
    vscode_wizard()
    time.sleep(4)
    # safety net: "code ." must start the first VS Code window, so close one the installer may have launched
    log(ps("$p = Get-Process Code -ErrorAction SilentlyContinue; \"running Code processes: $($p.Count)\"; $p | Stop-Process -Force").stdout)


def untick_launch(wizard):
    """Finds the solid blue ticked box on the last installer page and clicks it."""
    r = wizard.rectangle()
    left, top = r.left + r.width() // 3, r.top + r.height() // 4
    image = np.array(pyautogui.screenshot(region=(left, top, r.width() // 2, r.height() // 3)).convert("RGB")).astype(int)
    red, green, blue = image[..., 0], image[..., 1], image[..., 2]
    mask = ((blue > 140) & (red < 70) & (green < 150)).astype(np.uint8)
    solid = cv2.erode(mask, np.ones((4, 4), np.uint8))  # removes coloured fringes around text
    count, _, stats, centres = cv2.connectedComponentsWithStats(cv2.dilate(solid, np.ones((9, 9), np.uint8)))
    boxes = [i for i in range(1, count) if 12 <= stats[i][2] <= 40 and 12 <= stats[i][3] <= 40]
    if boxes:
        x, y = centres[boxes[0]]
    else:
        log("ticked box not detected, using its usual position")
        x, y = r.left + r.width() * 0.372 - left, r.top + r.height() * 0.415 - top
    stage.click(left + x, top + y)


def vscode_wizard():
    def controls():
        found = []
        for top in Desktop(backend="win32").windows():
            if top.is_visible() and (top.window_text().startswith("Setup") or top.class_name() in ("TWizardForm", "#32770")):
                found.append((top, [c for c in top.descendants() if c.is_visible()]))
        return found

    seen, zoom = set(), None
    end = time.time() + 900
    names = {"license agreement": "vs_license", "select destination location": "vs_folder", "select start menu folder": "vs_menu",
             "select additional tasks": "vs_tasks", "ready to install": "vs_ready"}
    while time.time() < end:
        time.sleep(1.5)
        for top, items in controls():
            texts = [c.window_text().replace("&", "") for c in items]
            low = " | ".join(texts).lower()

            def button(label):
                return next((c for c, t in zip(items, texts) if t == label and c.is_enabled()), None)

            if "not meant to be run as" in low:
                with say("vs_admin", box(top, 120)):
                    time.sleep(2)
                stage.click_element(button("OK"))
                break
            if top.class_name() != "TWizardForm":
                continue
            zoom = box(top, 60)
            finish = button("Finish")
            if finish:
                with say("vs_finish", zoom):
                    time.sleep(1.5)
                    untick_launch(top)
                stage.click_element(finish)
                time.sleep(3)
                return
            page = next((key for title, key in names.items() if title in low), None)
            if page and page not in seen:
                seen.add(page)
                with say(page, zoom):
                    time.sleep(1.5)
                    if page == "vs_license":
                        stage.click_element(next(c for c, t in zip(items, texts) if t.lower() == "i accept the agreement"))
                target = button("Install") or button("Next")
                if not target:
                    target = next(c for c in top.descendants() if c.window_text().replace("&", "") in ("Next", "Install") and c.is_visible())
                stage.click_element(target)
                if page == "vs_ready":
                    time.sleep(1)
                    with say("vs_progress", zoom):
                        pass
                    mark("fast_start")
                    while not any(c.window_text().replace("&", "") == "Finish" for _, its in controls() for c in its):
                        time.sleep(1)
                    mark("fast_end")
            elif not page:
                log("unknown installer page", texts[:20])
    raise RuntimeError("VS Code setup did not finish")


def create_project():
    chapter("Create the project folder")
    for w in Desktop(backend="uia").windows():
        if "Edge" in w.window_text():
            w.minimize()
    with say("folder_window"):
        win = run_dialog_powershell()
    with say("mkdir", box(win)):
        command("mkdir playwright-course")
        time.sleep(1.5)
        command("cd playwright-course")
    with say("code_open", box(win)):
        time.sleep(2)
        command("code .")
    with fast():
        code.spot(".monaco-workbench", timeout=90)
        time.sleep(6)
    vs = stage.window(r".*Visual Studio Code.*")
    stage.maximize(vs)
    time.sleep(1)
    shot("vscode_open")
    with contextlib.suppress(Exception):
        win.minimize()
    stage.press("escape")  # closes the "updates disabled for administrators" popup of the test machine
    asked = trust_folder()
    with say("vs_ready_ui"):
        stage.glide(200, 300, 1.5)

    chapter("Create a Playwright project")
    with say("terminal"):
        time.sleep(3)
        stage.press("ctrl", "`")
    if not asked and trust_folder():
        if not code.terminal():
            stage.press("ctrl", "`")
    code.wait("PS ", 40)
    time.sleep(4)
    focus_terminal()
    with say("init"):
        term("npm init playwright@latest")
    answer_prompts()


def answer_prompts():
    prompts = [("ok to proceed", "p_proceed"), ("typescript or javascript", "p_language"), ("end-to-end tests", "p_folder"),
               ("github actions", "p_actions"), ("install playwright browsers", "p_browsers")]
    done, end = set(), time.time() + 900
    while time.time() < end:
        screen = code.terminal().lower()
        if "happy hacking" in screen:
            break
        if "is not recognized" in screen or "npm error" in screen:
            raise RuntimeError("project setup failed: " + screen[-600:])
        for needle, key in prompts:
            if needle in screen and key not in done:
                done.add(key)
                with say(key):
                    time.sleep(max(1.5, DURATIONS[key] - 1))
                    if key == "p_proceed":
                        command("y")
                    elif key == "p_actions":
                        command("n")
                    else:
                        stage.press("enter")
                if key == "p_browsers":
                    time.sleep(3)
                    with say("installing"):
                        pass
                    mark("fast_start")
                    code.wait("happy hacking", 900)
                    mark("fast_end")
                break
        time.sleep(1)
    log("prompts answered", done)
    log(code.terminal()[-1500:])
    if not os.path.exists(os.path.join(PROJECT, "playwright.config.ts")):
        raise RuntimeError("project was not created")
    with say("init_done"):
        pass
    with say("version"):
        term("cls")
        term("npx playwright --version")
        code.wait("Version ", 40)
    with say("version_ok"):
        pass
    shot("version")


def tour():
    chapter("Tour the project files")
    row = ".explorer-folders-view .monaco-list-row"
    with say("tour_config"):
        code.click(row, "playwright.config.ts")
        time.sleep(6)
        stage.glide(900, 420, 1)
        pyautogui.scroll(-400)
    with say("tour_package"):
        code.click(row, "package.json")
    with say("tour_example"):
        code.click(row, "tests")
        time.sleep(1.5)
        code.click(row, "example.spec.ts")


def write_test():
    chapter("Write your first test")
    row = ".explorer-folders-view .monaco-list-row"
    stage.press("ctrl", "w")
    stage.press("ctrl", "w")
    stage.press("ctrl", "w")
    with say("newfile"):
        code.click(row, "tests")
        time.sleep(1)
        if not os.path.exists(os.path.join(PROJECT, "tests")) or "example.spec.ts" not in (code.run("document.querySelector('.explorer-folders-view').textContent") or ""):
            code.click(row, "tests")
        code.click(".explorer-viewlet .action-label, .pane-header .action-label", "new file")
        time.sleep(1)
        command("first.spec.ts")
    code.spot(".tabs-container .tab", "first.spec.ts")
    time.sleep(1)
    lines = [("c_import", "import { test, expect } from '@playwright/test';\n\n"),
             ("c_test", "test('get started link opens the installation page', async ({ page }) => {\n"),
             ("c_goto", "  await page.goto('https://playwright.dev/');\n"),
             ("c_click", "  await page.getByRole('link', { name: 'Get started' }).click();\n"),
             ("c_expect", "  await expect(page.getByRole('heading', { name: 'Installation' })).toBeVisible();\n});")]
    for key, text in lines:
        with say(key):
            stage.type_text(text, 0.065)
    with say("save"):
        time.sleep(1)
        stage.press("ctrl", "s")
    time.sleep(1)
    with open(os.path.join(PROJECT, "tests", "first.spec.ts"), encoding="utf-8") as handle:
        written = handle.read().replace("\r\n", "\n")
    log("file written:\n" + written)
    if written.rstrip() != "".join(t for _, t in lines):
        raise RuntimeError("the typed file differs from the intended code")


def run_test(wait_for):
    focus_terminal()
    term("cls")
    term("npx playwright test first --project=chromium --headed")
    return code.wait(wait_for, 120)


def replace_on_line_six(old, new):
    stage.click(900, 300)
    stage.press("ctrl", "g")
    command("6")
    stage.press("ctrl", "f")
    time.sleep(0.6)
    stage.press("ctrl", "a")
    stage.type_text(old)
    time.sleep(0.6)
    stage.press("escape")
    time.sleep(0.6)
    stage.type_text(new, 0.12)
    stage.press("ctrl", "s")


def vscode_front():
    vs = stage.window(r".*Visual Studio Code.*")
    stage.maximize(vs)
    time.sleep(1.5)


def report_window():
    """The browser window Playwright opened for the HTML report, maximized so it can be read."""
    try:
        win = stage.window(r".*Playwright Test Report.*", timeout=30)
    except Exception as error:
        log("report window not found", error, stage.windows())
        return None
    stage.maximize(win)
    time.sleep(1)
    return win


def run_and_fix():
    chapter("Run the test")
    with say("run"):
        ok = run_test(" passed")
    with say("passed"):
        pass
    shot("passed")
    log(code.terminal()[-900:])
    if not ok:
        raise RuntimeError("first run did not pass")

    chapter("Make it fail, then read the error")
    with say("break"):
        replace_on_line_six("Installation", "Install Guide")
    with say("run_fail"):
        run_test("failed")
    code.wait("Serving HTML report", 60)
    time.sleep(2)
    report_window()
    with say("failed"):
        pass
    shot("failed")
    log(code.terminal()[-2000:])
    with say("report_fail"):
        time.sleep(3)
        stage.glide(960, 600)
        pyautogui.scroll(-500)
        time.sleep(4)
        pyautogui.scroll(-500)
    shot("report_fail")
    with say("stop"):
        vscode_front()
        focus_terminal()
        time.sleep(2)
        stage.press("ctrl", "c")
    time.sleep(2)
    if "terminate batch job" in code.terminal().lower()[-300:]:
        command("y")
    with say("fix"):
        replace_on_line_six("Install Guide", "Installation")
        ok = run_test(" passed")
    with say("fixed"):
        pass
    shot("fixed")
    log(code.terminal()[-900:])
    if not ok:
        raise RuntimeError("run after the fix did not pass")

    chapter("Open the HTML report")
    with say("report"):
        term("npx playwright show-report")
        code.wait("Serving HTML report", 40)
    time.sleep(3)
    report_window()
    with say("report_ok"):
        time.sleep(2)
        for _ in range(5):
            report = report_window()
            found = [e for e in (report.descendants() if report else [])
                     if e.window_text().startswith("get started link") and e.rectangle().height() < 120]
            if found:
                stage.click_element(found[0])
                break
            time.sleep(1.5)
        else:
            log("test name not found in the report")
    shot("report_ok")
    chapter("Recap and practice task")
    with say("recap"):
        vscode_front()
        focus_terminal()
        stage.press("ctrl", "c")
        time.sleep(1)
        code.click(".explorer-folders-view .monaco-list-row", "first.spec.ts")
    with say("practice"):
        stage.glide(700, 330, 2)
    with say("outro"):
        pass
    time.sleep(2)


def lesson():
    chapter("Welcome")
    with say("intro"):
        pass
    with say("agenda"):
        pass
    with say("disclose"):
        pass
    old, edge = install_node()
    node_wizard()
    verify_node(old)
    install_vscode(edge)
    create_project()
    tour()
    write_test()
    run_and_fix()


def verify_off_camera():
    """Independent checks after recording: type check, all browsers, and the practice solution."""
    results = {}
    env = stage.fresh_env()

    def run(name, cmd):
        done = subprocess.run(cmd, shell=True, cwd=PROJECT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        results[name] = {"command": cmd, "exit": done.returncode, "output": (done.stdout + done.stderr)[-1500:]}
        log(name, done.returncode, results[name]["output"])

    target = os.path.join(OUT, "project")
    os.makedirs(os.path.join(target, "tests"), exist_ok=True)
    for file in ("package.json", "playwright.config.ts", "tests/first.spec.ts", "tests/example.spec.ts"):
        if os.path.exists(os.path.join(PROJECT, file)):
            shutil.copy(os.path.join(PROJECT, file), os.path.join(target, file))
    with open(os.path.join(PROJECT, "tests", "practice.spec.ts"), "w", encoding="utf-8") as handle:
        handle.write("import { test, expect } from '@playwright/test';\n\ntest('home page title contains Playwright', async ({ page }) => {\n"
                     "  await page.goto('https://playwright.dev/');\n  await expect(page).toHaveTitle(/Playwright/);\n});\n")
    shutil.copy(os.path.join(PROJECT, "tests", "practice.spec.ts"), os.path.join(target, "tests", "practice.spec.ts"))
    run("versions", "node --version && npm --version && npx playwright --version")
    run("all_browsers", "npx playwright test --reporter=line")
    run("typecheck", "npm install -D typescript@5 && npx tsc --noEmit --skipLibCheck --target es2022 --module nodenext tests/first.spec.ts tests/practice.spec.ts")
    with open(os.path.join(OUT, "verification.json"), "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=1)


def watchdog(recorder, seconds):
    """If something hangs, keep the evidence: screenshot, stack of the stuck line, events and the recording."""
    def abort():
        log("WATCHDOG: taking too long")
        faulthandler.dump_traceback(all_threads=True)
        with contextlib.suppress(Exception):
            shot("failure")
        with contextlib.suppress(Exception):
            recorder.communicate(b"q", timeout=90)
        save_events()
        os._exit(1)

    timer = threading.Timer(seconds, abort)
    timer.daemon = True
    timer.start()
    return timer


def save_events():
    with open(os.path.join(OUT, "events.json"), "w", encoding="utf-8") as handle:
        json.dump({"record_end": time.time(), "events": EVENTS, "clicks": stage.CLICKS, "durations": DURATIONS}, handle)


def main():
    asyncio.run(speak_all())
    log("narration seconds", round(sum(DURATIONS.values())))
    prepare()
    recorder = start_recording()
    timer = watchdog(recorder, 32 * 60)
    failed = None
    try:
        lesson()
    except Exception:
        failed = traceback.format_exc()
        log(failed)
        shot("failure")
        log("windows", stage.windows())
    timer.cancel()
    mark("end")
    recorder.communicate(b"q", timeout=120)
    save_events()
    if failed:
        raise SystemExit(1)
    verify_off_camera()
if __name__ == "__main__":
    main()
