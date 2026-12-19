import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FONT = ROOT / "font.bin"
FFMPEG = ROOT / "ffmpeg.exe"  # Optional: bundled into the .exe if present

cmd = [
    sys.executable,
    "-m",
    "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--windowed",
    "--name",
    "NESVideoConverter",
    "--hidden-import",
    "numpy",
    "--hidden-import",
    "scipy.signal",
]

if FONT.is_file():
    cmd += ["--add-data", f"{FONT};."]
if FFMPEG.is_file():
    cmd += ["--add-data", f"{FFMPEG};."]

cmd.append(str(ROOT / "gui.py"))

print("Running:", " ".join(cmd))
subprocess.run(cmd, check=True)