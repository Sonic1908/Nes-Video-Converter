"""Build the Windows executable locally using PyInstaller."""
import importlib.util,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
    if os.name!="nt":raise SystemExit("Run this Windows build on Windows.")
    # PyInstaller produces executables for the current OS, not Windows on Linux.
    cmd=[sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onefile","--windowed","--name","NESVideoConverter-v1.0","--hidden-import","scipy.signal","--add-data",f"{ROOT/'font.bin'}{os.pathsep}.","--add-data",f"{ROOT/'font8x8_basic.h'}{os.pathsep}."]
    cmd.extend(["--icon",str(ROOT/"app.ico"),"--add-data",f"{ROOT/'app_icon.png'}{os.pathsep}."])
    if importlib.util.find_spec("tkinterdnd2"):cmd.extend(["--collect-all","tkinterdnd2"])
    for name in ("ffmpeg.exe","ffprobe.exe","ffmpeg","ffprobe"):
        p=ROOT/name
        if p.is_file():cmd.extend(["--add-binary",f"{p}{os.pathsep}."])
    cmd.append(str(ROOT/"gui.py"))
    subprocess.run(cmd,cwd=ROOT,check=True)

if __name__=="__main__":main()
