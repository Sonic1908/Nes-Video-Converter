import json, os, shutil, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from settings import Options,Scene,plan_groups,choose_workers,rom_groups,scene_frame
from video_codec import _encode_rgb_frame,decode_frame,encode_video,_RGB_PAL
from audio_codec import encode_audio
from font_tools import generate_font
from build import build_rom
from converter import convert,preview,Cancelled

class TestCodec(unittest.TestCase):
    def test_worker_ram(self):
        g=1024**3
        for ram,count in [(4,2),(8,4),(16,8),(32,12),(64,16)]:
            self.assertEqual(choose_workers("auto",cpu=32,memory=(ram*g,ram*g)),count)
        self.assertEqual(choose_workers("auto",cpu=4,memory=(64*g,64*g)),4)
        self.assertEqual(choose_workers("auto",cpu=16,memory=(16*g,2*g)),1)
        self.assertEqual(choose_workers("auto",total_frames=1,cpu=16,memory=(16*g,16*g)),1)

    def test_plan(self):
        opts=Options(scenes=[Scene("0","Beginning"),Scene("0:01","Second"),Scene("2.25","Third")])
        starts,ends,groups=plan_groups(200,opts)
        self.assertEqual(starts,[0,12,27,171]);self.assertEqual(ends,[12,27,171,200]);self.assertEqual(groups,[0,1,2])
        with self.assertRaises(ValueError):plan_groups(12,opts)
        with self.assertRaises(ValueError):plan_groups(9216,Options(scenes=[Scene("1","Too many banks")]))
        self.assertEqual(scene_frame("1:01.25"),735)
        self.assertEqual(rom_groups(3,True),4)
        self.assertEqual(rom_groups(3,False),64)

    def test_preview_color(self):
        a=np.full((96,128,3),255,np.uint8)
        b,_=_encode_rgb_frame(a)
        self.assertEqual(len(b),2048)
        self.assertTrue(np.array_equal(decode_frame(b),a))
        a[:,:64]=[0,0,0]
        b,_=_encode_rgb_frame(a)
        self.assertEqual(decode_frame(b).shape,a.shape)
        self.assertTrue(np.array_equal(decode_frame(b),a))

    def test_determinism(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            rng=np.random.default_rng(11)
            f=rng.integers(0,256,(3,96,128,3),dtype=np.uint8)
            f.tofile(p/"in.rgb")
            encode_video(p/"in.rgb",p/"one.bin",1)
            if (getattr(os,"process_cpu_count",os.cpu_count)() or 1)>1:
                encode_video(p/"in.rgb",p/"two.bin",2)
                self.assertEqual((p/"one.bin").read_bytes(),(p/"two.bin").read_bytes())
            self.assertEqual((p/"one.bin").stat().st_size,3*2048)

    def test_font(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(generate_font(ROOT/"font8x8_basic.h",Path(d)/"font.bin"),(ROOT/"font.bin").read_bytes())

    def test_rom_and_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);frames=bytes(2048)*36
            (p/"frames.bin").write_bytes(frames)
            opts=Options(compact=True,scenes=[Scene("1","Second"),Scene("2","Third")])
            starts,_,_=plan_groups(36,opts)
            encode_audio(None,p/"audio.bin",starts)
            r=build_rom(p/"frames.bin",p/"audio.bin",p/"out.nes",ROOT/"font.bin",opts)
            self.assertEqual(r["chapter_groups"],[1,2]);self.assertEqual(r["allocated_groups"],4)
            self.assertEqual(r["size"],4*512*1024+16)
            header=(p/"out.nes").read_bytes()[:16]
            self.assertEqual(header[:4],b"NES\x1a");self.assertEqual(header[4],128)
            with self.assertRaises(ValueError):
                build_rom(p/"frames.bin",p/"audio.bin",p/"wrong.nes",ROOT/"font.bin",Options(compact=True,scenes=[Scene("0.5","Other"),Scene("2","Last")]))
            opts.compact=False
            build_rom(p/"frames.bin",p/"audio.bin",p/"full.nes",ROOT/"font.bin",opts)
            self.assertEqual((p/"full.nes").stat().st_size,32*1024**2+16)

    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg not installed")
    def test_silent_pipeline_and_cancel(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);temp=p/"user-data";temp.mkdir();sentinel=temp/"keep.txt";sentinel.write_text("do not delete")
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i","color=c=red:s=128x96:r=12:d=0.3","-c:v","mpeg4",str(p/"silent.mp4")],check=True)
            progress=[]
            output=p/"out.nes"
            r=convert(p/"silent.mp4",output,ROOT/"font.bin",Options(workers="1",compact=True),temp_root=temp,log=lambda m:None,on_progress=progress.append)
            self.assertEqual(r["allocated_groups"],1)
            self.assertTrue(sentinel.is_file());self.assertEqual(list(temp.iterdir()),[sentinel])
            self.assertEqual(progress[-1]["percent"],100)
            self.assertTrue(all(a["percent"]<=b["percent"] for a,b in zip(progress,progress[1:])))
            old=output.read_bytes()
            ev=threading.Event()
            def on_progress(data):
                if data["stage"]=="Encoding video":ev.set()
            with self.assertRaises(Cancelled):
                convert(p/"silent.mp4",output,ROOT/"font.bin",Options(workers="1",compact=True),temp_root=temp,log=lambda m:None,on_progress=on_progress,cancel=ev,overwrite=True)
            self.assertEqual(output.read_bytes(),old);self.assertTrue(sentinel.is_file())
            original,nes=preview(p/"silent.mp4",0,Options())
            self.assertEqual(original.shape,nes.shape)
            self.assertTrue(len(np.unique(nes.reshape(-1,3),axis=0))<=13)

if __name__=="__main__":unittest.main()
