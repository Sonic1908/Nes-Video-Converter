"""Synthetic four-second A/V clips for smooth_test.lua and wide_test.lua."""
import subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from converter import convert
from settings import Options
def main():
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc=s=160x120:r=30:d=4","-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=4","-c:v","mpeg4","-c:a","aac","-shortest","profile-av.mp4"],check=True)
    convert("profile-av.mp4","smooth.nes",opts=Options(workers="1",compact=True,profile="smooth",audio_quality="high"),overwrite=True)
    convert("profile-av.mp4","wide.nes",opts=Options(workers="1",compact=True,profile="wide",quality="enhanced"),overwrite=True)
if __name__=="__main__":main()
