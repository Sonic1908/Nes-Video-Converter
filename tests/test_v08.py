import sys, unittest,tempfile,threading,subprocess,shutil,json,time,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from settings import *
from video_codec import _encode_rgb_frame,decode_frame
from subtitles import load_srt,cue_text,overlay
from acceleration import palette_distances,resolve_backend,available_gpu
from packing import pack_video
from build import build_rom
from converter import convert,preview,Cancelled,preview_clip,run_ffmpeg,Progress
from checkpoint import read_job,default_job
from scene_detect import detect_scenes
from rom_report import save_report
from cpu_stage import StageCPU

class TestV08(unittest.TestCase):
    def test_delta_actual_machine_code(self):
        # Create many similar stages mixed with RLE bases/raw bases.
        rng=np.random.default_rng(42);base=[bytearray(rng.integers(0,256,240,dtype=np.uint8).tobytes()) for _ in range(5)]
        base[1][:140]=bytes(140)
        frames=[]
        for n in range(36):
            rows=[]
            for i,b in enumerate(base):
                row=bytearray(b)
                if n%12:row[150+n%12]=n+i
                rows.append(bytes(row).ljust(256,b"\0"))
            frames.append(b"".join(rows).ljust(2048,b"\0"))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"f").write_bytes(b"".join(frames))
            opts=Options(audio=False,compression="delta",compact=True,scenes=[Scene("1","One"),Scene("2","Two")])
            res=build_rom(p/"f",None,p/"d.nes",ROOT/"font.bin",opts,False)
            self.assertGreater(res["delta_stages"],0)
            self.assertEqual(res["physical_groups"],1)
            outer=(p/"d.nes").read_bytes()[16:16+GROUP_BYTES]
            cpu=StageCPU(outer)
            # Exercise the emitted 6502 decoder itself for every frame and stage, including seeking.
            for n in reversed(range(36)):
                for stage in range(5):
                    self.assertEqual(cpu.run(res["labels"]["stage_load"],n//12,n%12,stage),frames[n][stage*256:stage*256+240])
            opts.compression="packed"
            ref=build_rom(p/"f",None,p/"p.nes",ROOT/"font.bin",opts,False)
            self.assertLess(res["video_payload"],ref["video_payload"])

    def test_subtitles_exact(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"sub.srt";p.write_text("1\n00:00:01,000 --> 00:00:02,000\nHóla NES\n\n2\n00:00:02,000 --> 00:00:03,000\nSecond\n",encoding="utf8")
            cues=load_srt(p);self.assertEqual(cue_text(cues,1.0),"Hola NES");self.assertEqual(cue_text(cues,2),"Second");self.assertEqual(cue_text(cues,3),"")
            for name in PROFILES:
                opts=Options(profile=name,compression="packed",dither=80)
                pr=get_profile(opts);rgb=np.random.default_rng(5).integers(0,256,(pr.height,pr.width,3),np.uint8)
                target,_=overlay(rgb,"HELLO NES",pr)
                code,_=_encode_rgb_frame(rgb,pr,opts.quality,opts,"HELLO NES")
                decoded=decode_frame(code,pr)
                self.assertTrue(np.array_equal(decoded[-16:],target[-16:]),name)
    def test_palette_exact_and_backend(self):
        a=np.random.default_rng(8).integers(0,256,(3,8,3),dtype=np.int32)
        b=np.random.default_rng(9).integers(0,256,(64,3),dtype=np.int32)
        expected=((a[:,:,None,:]-b[None,None,:,:])**2).sum(-1)
        self.assertTrue(np.array_equal(palette_distances(a,b),expected))
        self.assertIn(resolve_backend("auto"),("cpu","gpu"))
        if not available_gpu():
            with self.assertRaises(RuntimeError):resolve_backend("gpu")
    def test_timing_and_loop(self):
        opts=Options(sync_audio=True,loop=True,compression="packed",audio=False,compact=True)
        self.assertGreater(playback_fps(opts),12)
        self.assertLess(source_audio_rate(opts),dmc_settings(opts)[1])
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"f").write_bytes(bytes(2048)*2)
            res=build_rom(p/"f",None,p/"loop.nes",ROOT/"font.bin",opts,False)
            self.assertNotIn("stopped",res["labels"])
            self.assertIn(b"\x4c"+res["labels"]["launch"].to_bytes(2,"little"),(p/"loop.nes").read_bytes())
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_recovery_and_report(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);source=p/"v.mp4";out=p/"a.nes";other=p/"b.nes";folder=p/"checkpoint"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=s=128x96:r=12:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","mpeg4","-c:a","aac","-shortest",str(source)],check=True)
            sub=p/"captions.srt";sub.write_text("1\n00:00:00,000 --> 00:00:02,000\nHELLO\n")
            opts=Options(workers="1",compression="delta",compact=True,subtitle_file=str(sub),sync_audio=True)
            ev=threading.Event()
            def cancel(d):
                if d["stage"]=="Encoding video" and d["done"]>=3:ev.set()
            from unittest.mock import patch
            actual_update=Progress.update
            def every_frame(self,*args):
                self.last=0;return actual_update(self,*args)
            with patch.object(Progress,"update",every_frame),self.assertRaises(Cancelled):
                convert(source,out,opts=opts,checkpoint=folder,cancel=ev,on_progress=cancel,log=lambda _:None)
            self.assertFalse(out.exists());manifest=json.loads((folder/"job.json").read_text())
            count=manifest["frames"];self.assertGreaterEqual(count,3);self.assertLess(count,24)
            # Simulate trailing uncommitted partial frame data.
            with (folder/"frames.bin").open("ab") as f:f.write(bytes(2048+17))
            src,target,font,o=read_job(folder/"job.json");self.assertEqual(str(source),src);self.assertEqual(str(out),target)
            logs=[]
            result=convert(source,out,font,o,checkpoint=folder,log=logs.append)
            self.assertTrue(any(f"resumed {count} frames" in x for x in logs))
            convert(source,other,font,o,log=lambda _:None)
            self.assertEqual(out.read_bytes(),other.read_bytes())
            report=result["report"];self.assertEqual(report["mapper"],268);self.assertEqual(report["sha256"],hashlib.sha256(out.read_bytes()).hexdigest())
            save_report(p/"report.json",report);self.assertEqual(json.loads((p/"report.json").read_text())["frames"],24)
            self.assertFalse((folder/"frames.rgb").exists())
            original,nes=preview(source,.25,opts);self.assertFalse(np.array_equal(original,nes))
            preview_clip(source,0,p/"clip.mp4",opts,length=.5);self.assertTrue((p/"clip.mp4").is_file())
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg required")
    def test_pause_ffmpeg(self):
        pause=threading.Event();cancel=threading.Event();errors=[]
        def worker():
            try:run_ffmpeg(["-re","-f","lavfi","-i","testsrc=s=32x32:r=8:d=1.6","-f","null","-"],1.6,lambda *_:None,cancel,pause)
            except Exception as exc:errors.append(exc)
        t=threading.Thread(target=worker,daemon=True);t.start()
        try:
            time.sleep(.4);pause.set();time.sleep(1.8)
            self.assertTrue(t.is_alive());pause.clear();t.join(6)
            self.assertFalse(t.is_alive());self.assertFalse(errors,errors)
        finally:
            cancel.set();pause.clear();t.join(4)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_detect_scenes(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"scene.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=black:s=128x96:r=12:d=1.5","-f","lavfi","-i","color=white:s=128x96:r=12:d=1.5","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0","-c:v","mpeg4",str(p)],check=True)
            cues=detect_scenes(p,Options())
            self.assertEqual(cues[0].time,"0");self.assertTrue(any(abs(float(c.time)-1.5)<.2 for c in cues[1:]),cues)
if __name__=="__main__":unittest.main()
