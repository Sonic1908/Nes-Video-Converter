import sys,tempfile,subprocess,shutil,unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from settings import *
from video_codec import _encode_rgb_frame,decode_frame
from audio_codec import encode_audio,resume_table
from converter import convert,preview_clip
from project import save_project,load_project,plan_batch
from build import build_rom

class TestV06(unittest.TestCase):
    def test_profiles(self):
        for key,pr in PROFILES.items():
            opts=Options(profile=key,compression="packed" if key=="turbo" else "legacy")
            rgb=np.full((pr.height,pr.width,3),255,np.uint8)
            rgb[:,:pr.width//2]=0
            for quality in ("balanced","enhanced"):
                enc,_=_encode_rgb_frame(rgb,pr,quality)
                self.assertEqual(len(enc),2048)
                self.assertTrue(np.array_equal(decode_frame(enc,pr),rgb))
            self.assertEqual(scene_frame("1",pr.fps),pr.fps)
            self.assertEqual(group_frames(opts),pr.fps*12)
            self.assertLess(group_frames(Options(profile=key,audio_quality="high")),pr.fps*12)
    def test_audio_resumption(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);opts=Options(profile="smooth",audio_quality="high")
            rate=dmc_settings(opts)[1]
            np.array(np.sin(np.arange(int(rate))*2*np.pi*440/rate)*18000,dtype="<i2").tofile(p/"raw")
            encode_audio(p/"raw",p/"dmc",[0,15],opts=opts)
            data=(p/"dmc").read_bytes()[:DPCM_BYTES]
            tbl=resume_table(data,0,15,opts)
            self.assertEqual(len(tbl),1024)
            self.assertEqual(tbl[0],0)
            self.assertEqual(tbl[256],0)
            self.assertEqual(tbl[512],255)
            self.assertEqual(tbl[768],64)
            self.assertGreater(tbl[256+12],0)
    def test_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"frames").write_bytes(bytes(2048)*10)
            opts=Options(audio=False,compact=True)
            res=build_rom(p/"frames",None,p/"a.nes",ROOT/"font.bin",opts,False)
            self.assertEqual(res["unique_frames"],1)
            opts.deduplicate=False
            res=build_rom(p/"frames",None,p/"b.nes",ROOT/"font.bin",opts,False)
            self.assertEqual(res["unique_frames"],10)
    def test_project_batch(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);opts=Options(profile="wide",trim_start="1",trim_end="2",scenes=[Scene("0","Opening")])
            save_project(p/"movie.nesproj",opts,{"input":"video.mp4","keep_temp":True})
            o,paths=load_project(p/"movie.nesproj");self.assertEqual(o,opts);self.assertEqual(paths["input"],"video.mp4");self.assertTrue(paths["keep_temp"])
            a=p/"a.mp4";b=p/"b.mp4";a.touch();b.touch()
            self.assertEqual([o.name for _,o in plan_batch([a,b],p/"out")],["a.nes","b.nes"])
            with self.assertRaises(ValueError):plan_batch([a,a],p)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg/ffprobe required")
    def test_trim_and_motion_preview(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);src=p/"av.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=s=160x112:r=30:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","mpeg4","-c:a","aac","-shortest",str(src)],check=True)
            opts=Options(workers="1",compact=True,profile="smooth",trim_start="0.5",trim_end="1.5",audio_quality="high")
            result=convert(src,p/"trim.nes",opts=opts,log=lambda _:None)
            self.assertEqual(result["frames"],15)
            preview_clip(src,0,p/"preview.mp4",opts,length=.5)
            data=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(p/"preview.mp4")]))
            self.assertEqual({s["codec_type"] for s in data["streams"]},{"video","audio"})
            v=next(s for s in data["streams"] if s["codec_type"]=="video")
            self.assertEqual((v["width"],v["height"]),(256,192))
if __name__=="__main__":unittest.main()
