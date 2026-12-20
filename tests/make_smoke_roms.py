"""Generate the small original synthetic ROMs for the Mesen Lua tests.
Run in a new working directory: python /path/to/tests/make_smoke_roms.py
"""
import subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from converter import convert
from settings import Options,Scene
def main():
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i","testsrc2=size=160x120:rate=12:duration=3","-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=3","-c:v","mpeg4","-c:a","aac","-shortest","av.mp4"],check=True)
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i","color=c=blue:size=160x90:rate=12:duration=1.5","-c:v","mpeg4","silent.mp4"],check=True)
    convert("av.mp4","av.nes",opts=Options(workers="1",aspect="fit",title="MY VIDEO",start_label="PLAY",replay_label="REPLAY",scenes=[Scene("0","Beginning"),Scene("1","Second scene"),Scene("2","Final scene")],compact=True),overwrite=True)
    convert("silent.mp4","silent.nes",opts=Options(workers="1",compact=True),overwrite=True)
    convert("av.mp4","autoplay.nes",opts=Options(workers="1",audio=False,start_menu=False,end_menu=False),overwrite=True)
    print("Run Mesen 2 Lua tests against av.nes, silent.nes and autoplay.nes. Configure NES controller on port 1; enable script file I/O.")
if __name__=="__main__":main()
