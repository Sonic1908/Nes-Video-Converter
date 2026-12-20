"""Generate original synthetic compact ROM fixtures. Run in a scratch folder."""
import sys,subprocess
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from converter import convert
from settings import Options,Scene,plan_groups,get_profile
from video_codec import _encode_rgb_frame
from audio_codec import encode_audio
from build import build_rom
def main():
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc=s=160x120:r=30:d=4","-f","lavfi","-i","sine=frequency=440:sample_rate=44100:duration=4","-c:v","mpeg4","-c:a","aac","-shortest","av07.mp4"],check=True)
    im=Image.new("RGB",(256,240),(15,15,30));d=ImageDraw.Draw(im)
    for y in range(0,240,16):d.rectangle((0,y,256,y+7),fill=(35+y//2,35+y//2,35+y//2))
    d.ellipse((160,20,236,96),fill=(235,235,235));im.save("background.png")
    menu=dict(scenes=[Scene("0","Beginning"),Scene("1","Second scene"),Scene("2","Final scene")],title="NES VIDEO 0.7",menu_background="background.png",menu_theme="blue")
    for name,kwargs in [
      ("packed",menu),("same-legacy",dict(menu,compression="legacy")),
      ("turbo",dict(profile="turbo",dither=25)),("pal",dict(region="pal")),("pal-wide",dict(region="pal",profile="wide")),
      ("smooth",dict(profile="smooth",audio_quality="high")),("wide",dict(profile="wide",quality="enhanced"))]:
        base=dict(workers="1",compact=True,compression="packed");base.update(kwargs)
        convert("av07.mp4",name+".nes",opts=Options(**base),overwrite=True)
    opts=Options(workers="1",profile="classic",compression="packed",compact=True,scenes=[Scene(str(i),"Scene "+str(i)) for i in (0,12,24,36,48,60,72,84,192)])
    pr=get_profile(opts);frame,_=_encode_rgb_frame(np.full((pr.height,pr.width,3),255,np.uint8),pr)
    n=12*195;Path("long.bin").write_bytes(frame*n);starts,_,_=plan_groups(n,opts)
    encode_audio(None,"long.dmc",starts,opts=opts)
    build_rom("long.bin","long.dmc","long.nes",ROOT/"font.bin",opts,True)
if __name__=="__main__":main()
