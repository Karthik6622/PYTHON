"""Cloud job for one video: record it, render it on the same machine, and keep only the finished files."""
import os
import pathlib
import shutil
import subprocess
import sys

n = f"lesson{int(os.environ['LESSON']):02d}"
root = pathlib.Path(__file__).resolve().parent.parent
subprocess.run([sys.executable, str(root / "recording" / "record_steps.py")], check=True)

recorded = pathlib.Path("out") / n
(root / "work" / n).mkdir(parents=True, exist_ok=True)
for name in ("raw.mp4", "events.json"):
    shutil.copy(recorded / name, root / "work" / n / name)
subprocess.run([sys.executable, "produce2.py", os.environ["LESSON"]], cwd=root, check=True)
shutil.copytree(root / "output" / n, pathlib.Path("out") / "final" / n)
shutil.rmtree(recorded)
