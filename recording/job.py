"""Rehearsal: only the steps after the Node.js install, with no narration waits. Not used in the video."""

import time
import urllib.request

import record_lesson as lesson
from narration import LINES

lesson.DURATIONS.update({key: 1.0 for key in LINES})


def main():
    lesson.prepare()
    lesson.ps("Set-ExecutionPolicy -Scope CurrentUser RemoteSigned -Force")
    msi = lesson.os.path.join(lesson.os.environ["TEMP"], "node.msi")
    base = "https://nodejs.org/dist/latest-v26.x/"
    name = next(line.split()[-1] for line in urllib.request.urlopen(base + "SHASUMS256.txt").read().decode().splitlines() if line.endswith("x64.msi"))
    urllib.request.urlretrieve(base + name, msi)
    lesson.ps(f"Start-Process msiexec -ArgumentList '/i', '{msi}', '/qn' -Wait")
    lesson.log("windows after preparation", lesson.stage.windows())
    recorder = lesson.start_recording()
    timer = lesson.watchdog(recorder, 22 * 60)
    try:
        edge = lesson.stage.Edge(lesson.os.path.join(lesson.os.environ["TEMP"], "lesson-edge"))
        for name, step in (("vscode", lambda: lesson.install_vscode(edge)), ("project", lesson.create_project), ("tour", lesson.tour),
                           ("write", lesson.write_test), ("run", lesson.run_and_fix)):
            step()
            time.sleep(1)
            lesson.shot("stage_" + name)
    finally:
        timer.cancel()
        lesson.shot("last")
        recorder.communicate(b"q", timeout=120)
        lesson.save_events()
    lesson.verify_off_camera()


main()
