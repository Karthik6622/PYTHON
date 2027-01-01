"""Rehearsal: only the steps after the Node.js install, with no narration waits. Not used in the video."""

import time

import record_lesson as lesson
from narration import LINES

lesson.DURATIONS.update({key: 1.0 for key in LINES})


def main():
    lesson.prepare()
    lesson.ps("Set-ExecutionPolicy -Scope CurrentUser RemoteSigned -Force")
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
