"""Looks at the recording machine before the lesson is recorded. Writes screenshots and a report to out/."""

import glob
import json
import os
import shutil
import subprocess
import time
import traceback
import urllib.request

import pyautogui

import stage

OUT = os.path.abspath("out")
os.makedirs(OUT, exist_ok=True)


def shot(name):
    pyautogui.screenshot(os.path.join(OUT, f"{name}.png"))


def say(*parts):
    print(*parts, flush=True)


def step(function):
    try:
        function()
    except Exception:
        say("STEP FAILED", function.__name__, traceback.format_exc())
        shot("fail_" + function.__name__)


def machine():
    say("resolution", stage.set_resolution())
    for tool in ("node", "npm", "code", "git", "winget"):
        say(tool, shutil.which(tool))
    say("windows", stage.windows())
    say(subprocess.run("tasklist | findstr /i explorer", shell=True, capture_output=True, text=True).stdout or "no explorer")
    say(subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_OperatingSystem).Caption; Get-ExecutionPolicy -List"], capture_output=True, text=True).stdout)
    shot("01_desktop")


def remove_node():
    script = ("Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* | Where-Object DisplayName -eq 'Node.js' | "
              "ForEach-Object { Start-Process msiexec -ArgumentList '/x', $_.PSChildName, '/qn' -Wait; 'removed ' + $_.DisplayVersion }")
    say(subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True).stdout)
    say("node on PATH after removal:", shutil.which("node", path=stage.fresh_env()["Path"]))
    say("leftover folder", glob.glob(r"C:\Program Files\nodejs\*")[:8])


def browser():
    edge = stage.Edge(os.path.join(os.environ["TEMP"], "probe-edge"))
    shot("02_edge")
    edge.go("nodejs.org/en/download")
    time.sleep(5)
    shot("03_nodejs")
    links = edge.run("[...document.querySelectorAll('a,button')].filter(e => e.offsetParent !== null).map(e => [e.innerText.trim(), e.href || ''])")
    say("NODE LINKS", json.dumps(links))
    say("page text", edge.run("document.querySelector('main').innerText.slice(0, 1500)"))
    href = next(h for _, h in links if h.endswith("x64.msi"))
    say("msi", href)
    edge.click_text(".msi")
    time.sleep(20)
    shot("04_downloaded")
    say("downloads", os.listdir(os.path.expanduser(r"~\Downloads")))
    say("windows", stage.windows())
    edge.go("code.visualstudio.com")
    shot("05_vscode_site")
    say("VSCODE LINKS", json.dumps(edge.run("[...document.querySelectorAll('a,button')].filter(e => e.offsetParent !== null).map(e => [e.innerText.trim(), e.href || '']).slice(0, 60)")))


def installer():
    downloads = os.path.expanduser(r"~\Downloads")
    files = glob.glob(os.path.join(downloads, "node-*.msi"))
    if not files:
        files = [os.path.join(downloads, "node-probe.msi")]
        urllib.request.urlretrieve("https://nodejs.org/dist/latest-v24.x/" + next(
            line.split()[-1] for line in urllib.request.urlopen("https://nodejs.org/dist/latest-v24.x/SHASUMS256.txt").read().decode().splitlines()
            if line.endswith("x64.msi")), files[0])
    subprocess.Popen(["msiexec", "/i", files[0]])
    time.sleep(12)
    say("windows", stage.windows())
    win = stage.window(r"Node\.js.*Setup", backend="win32")
    for page in range(1, 12):
        shot(f"06_wizard_{page}")
        controls = [(c.friendly_class_name(), c.window_text()[:90], c.is_enabled()) for c in win.children() if c.is_visible() and c.window_text()]
        say("PAGE", page, controls)
        texts = " ".join(t for _, t, _ in controls).lower()
        if any(t.replace("&", "") == "Finish" for _, t, _ in controls):
            stage.click_element(next(c for c in win.children() if c.window_text().replace("&", "") == "Finish"))
            break
        if "accept the terms" in texts:
            stage.click_element(next(c for c in win.children() if "accept the terms" in c.window_text().replace("&", "").lower()))
        buttons = [c for c in win.children() if c.is_visible() and c.window_text().replace("&", "") in ("Next", "Install") and c.is_enabled()]
        if buttons:
            stage.click_element(buttons[-1])
            time.sleep(3)
        else:
            time.sleep(20)
        win = stage.window(r"Node\.js.*Setup", backend="win32")
    say(subprocess.run("node --version && npm --version", shell=True, env=stage.fresh_env(), capture_output=True, text=True))


def terminal():
    stage.console_font()
    stage.open_powershell(os.path.expanduser("~"))
    time.sleep(6)
    say("windows", stage.windows())
    stage.type_text("node --version\nnpm --version\n")
    time.sleep(5)
    shot("07_terminal")


for part in (machine, remove_node, browser, installer, terminal):
    step(part)
say("PROBE DONE")
