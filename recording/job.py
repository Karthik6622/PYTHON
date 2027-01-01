"""Records the practical parts of lessons 3 and 4. Narration is added later, so each step just holds a moment."""

import contextlib
import json
import os
import subprocess
import time
import traceback
import urllib.request

import pyautogui

import record_lesson as r
import stage

PROJECT = r.PROJECT
FIRST = """import { test, expect } from '@playwright/test';

test('get started link opens the installation page', async ({ page }) => {
  await page.goto('https://playwright.dev/');
  await page.getByRole('link', { name: 'Get started' }).click();
  await expect(page.getByRole('heading', { name: 'Installation' })).toBeVisible();
});
"""
ROW = ".explorer-folders-view .monaco-list-row"


def setup():
    r.prepare(keep_node=True, extra_settings={"security.workspace.trust.enabled": False, "explorer.autoReveal": False})
    r.ps("Set-ExecutionPolicy -Scope CurrentUser RemoteSigned -Force")
    installer = os.path.join(os.environ["TEMP"], "vscode.exe")
    urllib.request.urlretrieve("https://update.code.visualstudio.com/latest/win32-x64-user/stable", installer)
    subprocess.run([installer, "/VERYSILENT", "/NORESTART", "/MERGETASKS=!runcode,addtopath"], check=True)
    os.makedirs(PROJECT, exist_ok=True)
    env = stage.fresh_env()
    subprocess.run("npm init --yes playwright@latest -- --quiet --lang=ts", cwd=PROJECT, env=env, shell=True, check=True)
    with open(os.path.join(PROJECT, "tests", "first.spec.ts"), "w", encoding="utf-8") as handle:
        handle.write(FIRST)
    r.log(os.listdir(PROJECT))


def open_code():
    exe = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Microsoft VS Code", "Code.exe")
    subprocess.Popen([exe, PROJECT, "--remote-debugging-port=9223", "--remote-allow-origins=*"], env=stage.fresh_env())
    r.code.spot(".monaco-workbench", timeout=120)
    time.sleep(8)
    r.vscode_front()
    stage.press("escape")
    stage.press("ctrl", "`")
    r.code.wait("PS ", 60)
    time.sleep(4)


def step(key, seconds=2.5):
    r.mark("line", key=key)
    r.log("STEP", key)
    time.sleep(seconds)


def open_file(name):
    r.code.click(ROW, name)
    time.sleep(1.5)


def select(name, needle, lines=1):
    """Highlights the lines that are being explained, starting at the first line containing `needle`."""
    with open(os.path.join(PROJECT, name), encoding="utf-8") as handle:
        number = next(i for i, line in enumerate(handle.read().splitlines(), 1) if needle in line)
    stage.click(1250, 300, 0.4)
    stage.press("ctrl", "g")
    stage.type_text(f"{number}\n", 0.08)
    time.sleep(0.4)
    stage.press("home")
    for _ in range(lines):
        pyautogui.hotkey("shift", "down")
        time.sleep(0.12)


def command(text, wait, key, timeout=180):
    r.focus_terminal()
    r.term("cls")
    step(key, 0.5)
    r.term(text)
    r.code.wait(wait, timeout)
    time.sleep(3)


def lesson03():
    step("s_open", 3)
    open_file("package.json")
    step("s_package")
    select("package.json", '"scripts"', 1)
    step("s_scripts")
    select("package.json", '"devDependencies"', 4)
    step("s_deps")
    open_file("package-lock.json")
    step("s_lock")
    r.code.click(ROW, "node_modules")
    step("s_modules", 3)
    r.code.click(ROW, "node_modules")
    open_file("playwright.config.ts")
    step("s_config")
    select("playwright.config.ts", "import { defineConfig", 1)
    step("c_import")
    select("playwright.config.ts", "testDir", 1)
    step("c_testdir")
    select("playwright.config.ts", "fullyParallel", 1)
    step("c_parallel")
    select("playwright.config.ts", "forbidOnly", 1)
    step("c_forbid")
    select("playwright.config.ts", "retries:", 1)
    step("c_retries")
    select("playwright.config.ts", "workers:", 1)
    step("c_workers")
    select("playwright.config.ts", "reporter:", 1)
    step("c_reporter")
    select("playwright.config.ts", "use: {", 7)
    step("c_use")
    select("playwright.config.ts", "projects: [", 16)
    step("c_projects", 3)
    r.code.click(ROW, "tests")
    time.sleep(1)
    if "first.spec.ts" not in (r.code.run("document.querySelector('.explorer-folders-view').textContent") or ""):
        r.code.click(ROW, "tests")
    open_file("example.spec.ts")
    step("s_example", 3)
    open_file(".gitignore")
    step("s_gitignore", 3)
    command("npx playwright test", "passed (", "s_run")
    step("s_results", 4)
    step("s_end", 3)


def lesson04():
    open_file("playwright.config.ts")
    r.code.click(ROW, "tests")
    open_file("first.spec.ts")
    step("r_open", 3)
    command("npx playwright test", "passed (", "r_all")
    command("npx playwright test --headed --project=chromium", "passed (", "r_headed")
    command("npx playwright test first.spec.ts --project=chromium", "passed (", "r_file")
    command('npx playwright test -g "get started link" --project=chromium', "passed (", "r_title")
    command("npx playwright test first.spec.ts:3 --project=firefox", "passed (", "r_line")
    r.focus_terminal()
    r.term("cls")
    step("r_script", 0.5)
    r.term('npm pkg set scripts.test="playwright test"')
    time.sleep(4)
    open_file("package.json")
    select("package.json", '"test"', 1)
    step("r_script_view", 3)
    command("npm test", "passed (", "r_npmtest")
    open_file("first.spec.ts")
    r.focus_terminal()
    r.term("cls")
    step("r_ui", 0.5)
    r.term("npx playwright test --ui")
    window = stage.window(r".*Playwright Test.*", timeout=90)
    stage.maximize(window)
    time.sleep(5)
    step("r_ui_open", 3)
    stage.press("f5")
    time.sleep(2)
    step("r_ui_run", 25)
    window.close()
    time.sleep(2)
    r.vscode_front()
    r.focus_terminal()
    stage.press("ctrl", "c")
    time.sleep(2)
    command("npx playwright show-report", "Serving HTML report", "r_report", 60)
    r.report_window()
    step("r_report_view", 5)
    r.vscode_front()
    r.focus_terminal()
    stage.press("ctrl", "c")
    step("r_end", 3)


def record(name, steps):
    out = os.path.join(r.OUT, name)
    os.makedirs(out, exist_ok=True)
    r.EVENTS.clear()
    stage.CLICKS.clear()
    process = subprocess.Popen([r.FFMPEG, "-y", "-v", "error", "-f", "gdigrab", "-framerate", "30", "-draw_mouse", "1", "-i", "desktop", "-c:v", "libx264",
                                "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-g", "60", os.path.join(out, "raw.mp4")], stdin=subprocess.PIPE)
    time.sleep(3)
    ok = True
    try:
        steps()
    except Exception:
        ok = False
        r.log(traceback.format_exc())
        pyautogui.screenshot(os.path.join(out, "failure.png"))
        r.log("terminal:", r.code.terminal()[-1500:])
    r.mark("end")
    process.communicate(b"q", timeout=120)
    with open(os.path.join(out, "events.json"), "w", encoding="utf-8") as handle:
        json.dump({"events": r.EVENTS, "clicks": stage.CLICKS}, handle)
    for file in ("package.json", "playwright.config.ts", "tests/example.spec.ts", ".gitignore"):
        with contextlib.suppress(OSError), open(os.path.join(PROJECT, file), encoding="utf-8") as source:
            r.log(f"----- {file}\n{source.read()}")
    return ok


def main():
    setup()
    r.DURATIONS.update({"trust": 1})
    open_code()
    results = [record("lesson03", lesson03)]
    stage.press("ctrl", "k")
    stage.press("ctrl", "w")
    subprocess.run("taskkill /F /IM msedge.exe", shell=True, capture_output=True)
    r.code.click(ROW, "tests")
    results.append(record("lesson04", lesson04))
    r.log("RESULTS", results)
    if not all(results):
        raise SystemExit(1)


main()
