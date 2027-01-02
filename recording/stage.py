"""Drives a real Windows desktop the way a person would: visible mouse, real keys, real windows."""

import ctypes
import json
import os
import subprocess
import time
import urllib.request
import winreg

import pyautogui
import websocket
from pywinauto import Desktop

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0
CLICKS = []  # (wall clock time, x, y) used to draw click rings


def glide(x, y, seconds=0.7):
    pyautogui.moveTo(x, y, seconds, pyautogui.easeInOutQuad)


def click(x, y, seconds=0.7, double=False):
    glide(x, y, seconds)
    time.sleep(0.25)
    CLICKS.append((time.time(), int(x), int(y)))
    pyautogui.click(clicks=2 if double else 1, interval=0.1)
    time.sleep(0.3)


def click_element(element, **kw):
    box = element.rectangle()
    click((box.left + box.right) // 2, (box.top + box.bottom) // 2, **kw)


def type_text(text, interval=0.07):
    pyautogui.write(text, interval=interval)


def press(*keys):
    if len(keys) > 1:
        pyautogui.hotkey(*keys, interval=0.05)
    else:
        pyautogui.press(keys[0])
    time.sleep(0.25)


def window(title_re, timeout=60, backend="uia"):
    spec = Desktop(backend=backend).window(title_re=title_re, found_index=0)
    spec.wait("visible", timeout=timeout)
    return spec.wrapper_object()


def windows():
    return [w.window_text() for w in Desktop(backend="uia").windows() if w.window_text()]


def maximize(win):
    """Fills the top 940 pixels. The strip below stays free for the on-screen explanation."""
    try:
        win.set_focus()
        ctypes.windll.user32.ShowWindow(win.handle, 9)
        ctypes.windll.user32.SetWindowPos(win.handle, 0, -7, 0, 1934, 947, 0x0040)
    except Exception as error:
        print("maximize failed", error)


def fresh_env():
    """The environment a newly opened window gets: PATH as currently stored in the registry."""
    env = dict(os.environ)
    parts = []
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as handle:
                parts.append(os.path.expandvars(winreg.QueryValueEx(handle, "Path")[0]))
        except OSError:
            pass
    env["Path"] = ";".join(parts)
    env.pop("PATH", None) if "PATH" in env and "Path" in env else None
    return env


def open_powershell(cwd):
    """A visible Windows PowerShell window, like the one from the Start menu."""
    return subprocess.Popen(["conhost.exe", "powershell.exe", "-NoLogo", "-NoProfile", "-NoExit"], cwd=cwd,
                            env=fresh_env(), creationflags=subprocess.CREATE_NEW_CONSOLE)


def console_font(size=24):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Console") as key:
        winreg.SetValueEx(key, "FaceName", 0, winreg.REG_SZ, "Consolas")
        winreg.SetValueEx(key, "FontSize", 0, winreg.REG_DWORD, size << 16)
        winreg.SetValueEx(key, "FontFamily", 0, winreg.REG_DWORD, 54)
        winreg.SetValueEx(key, "WindowSize", 0, winreg.REG_DWORD, (30 << 16) | 110)
        winreg.SetValueEx(key, "ScreenBufferSize", 0, winreg.REG_DWORD, (3000 << 16) | 110)


class Edge:
    """Real Microsoft Edge. DevTools is only used to find where things are; clicks are real mouse clicks."""

    PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

    def __init__(self, profile):
        subprocess.Popen([self.PATH, f"--user-data-dir={profile}", "--remote-debugging-port=9222", "--remote-allow-origins=*",
                          "--no-first-run", "--no-default-browser-check", "--start-maximized", "--disable-sync",
                          "--disable-features=msEdgeSidebarV2,msImplicitSignin,msShoppingTrigger", "about:blank"])
        time.sleep(6)
        self.id = 0

    def run(self, expression):
        with urllib.request.urlopen("http://127.0.0.1:9222/json") as response:
            pages = [p for p in json.load(response) if p["type"] == "page" and not p["url"].startswith("edge://")]
        socket = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], timeout=30)
        self.id += 1
        socket.send(json.dumps({"id": self.id, "method": "Runtime.evaluate", "params": {"expression": expression, "returnByValue": True}}))
        while True:
            message = json.loads(socket.recv())
            if message.get("id") == self.id:
                socket.close()
                return message["result"]["result"].get("value")

    def go(self, address):
        """Clicks the address bar and types the address like a student would."""
        win = window(r".*Edge.*")
        maximize(win)
        press("ctrl", "l")
        box = self.run("({x: window.screenX, w: window.outerWidth, y: window.screenY + window.outerHeight - window.innerHeight})")
        glide(box["x"] + box["w"] // 3, box["y"] - 25)
        CLICKS.append((time.time(), box["x"] + box["w"] // 3, box["y"] - 25))
        type_text(address, 0.09)
        press("enter")
        time.sleep(5)
        for _ in range(3):
            if not str(self.run("location.href")).startswith("chrome-error"):
                break
            press("f5")
            time.sleep(6)

    def locate(self, text, tag="a,button", scroll=True):
        """Screen position of the first visible link or button whose text contains `text`."""
        script = """(() => {{
          const wanted = {text!r}.toLowerCase();
          const el = [...document.querySelectorAll({tag!r})].find(e => e.offsetParent !== null &&
              (e.innerText + ' ' + (e.getAttribute('aria-label') || '')).toLowerCase().includes(wanted));
          if (!el) return null;
          if ({scroll}) el.scrollIntoView({{block: 'center', behavior: 'smooth'}});
          return true;
        }})()""".format(text=text, tag=tag, scroll="true" if scroll else "false")
        for _ in range(30):
            if self.run(script):
                break
            time.sleep(1)
        else:
            raise RuntimeError(f"not on page: {text}")
        time.sleep(1.2)
        return self.run(script.replace("return true;", """const r = el.getBoundingClientRect();
          return {x: window.screenX + (window.outerWidth - window.innerWidth) / 2 + r.left + r.width / 2,
                  y: window.screenY + window.outerHeight - window.innerHeight + r.top + r.height / 2,
                  href: el.href || ''};""").replace(f"if ({'true' if scroll else 'false'}) el.scrollIntoView({{block: 'center', behavior: 'smooth'}});", ""))

    def click_text(self, text, **kw):
        spot = self.locate(text, **kw)
        click(spot["x"], spot["y"])
        return spot

    def scroll(self, amount, steps=8):
        for _ in range(steps):
            pyautogui.scroll(-amount // steps)
            time.sleep(0.12)


def set_resolution():
    subprocess.run(["powershell", "-NoProfile", "-Command", "Set-DisplayResolution -Width 1920 -Height 1080 -Force"], capture_output=True)
    time.sleep(3)
    return ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
