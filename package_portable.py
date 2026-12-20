"""Package the locally built Windows executable without user configuration/history."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parent
def main():
    exe=ROOT/"dist"/"NESVideoConverter-v1.0.exe"
    if not exe.is_file() or exe.open("rb").read(2)!=b"MZ":raise SystemExit("Build the Windows EXE first (build_windows.bat).")
    output=exe.parent/"NESVideoConverter-v1.0-Portable.zip"
    with ZipFile(output,"w",ZIP_DEFLATED,compresslevel=6) as z:
        z.write(exe,exe.name)
        for name in ("readme.md","README_ES.md","NOTICE.txt","app.ico"):
            z.write(ROOT/name,name)
        z.writestr("portable.flag","Keep configuration, profiles, recovery and history in the local data folder.\n")
        z.writestr("START.txt","Extract the entire archive to a writable folder. Launch the EXE. Install FFmpeg or place trusted ffmpeg.exe and ffprobe.exe beside the EXE.\n")
    print(output)
if __name__=="__main__":main()
