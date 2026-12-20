import unittest,tempfile,sys,shutil,subprocess,json
from pathlib import Path
from dataclasses import replace
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from settings import *
from menu_layout import menu_pages,render_menu,palette_for
from presets import apply_preset,recommend,compare
from video_codec import _encode_rgb_frame,decode_frame,_RGB_PAL
from subtitles import overlay
from converter import convert,probe_video,trim_range,run_ffmpeg,audio_extract_args
from build import build_rom
from diagnostics import verify_rom,_version,check_release,find_program
from cpu_stage import StageCPU

class TestV09(unittest.TestCase):
    def test_delta_plus_actual_decoder(self):
        rng=np.random.default_rng(29);a=rng.integers(0,256,(5,240),np.uint8);b=rng.integers(0,256,(5,240),np.uint8)
        records=[]
        for n in range(16):
            base=(a if n%2==0 else b).copy();base[:,n]=n
            records.append(b"".join(row.tobytes().ljust(256,b"\0") for row in base).ljust(2048,b"\0"))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"frames").write_bytes(b"".join(records))
            opts=Options(audio=False,compact=True,compression="delta")
            x=build_rom(p/"frames",None,p/"old.nes",ROOT/"font.bin",opts,False)
            opts.compression="delta-plus"
            y=build_rom(p/"frames",None,p/"new.nes",ROOT/"font.bin",opts,False)
            self.assertLess(y["video_payload"],x["video_payload"])
            cpu=StageCPU((p/"new.nes").read_bytes()[16:16+GROUP_BYTES])
            for frame in reversed(range(16)):
                for stage in range(5):
                    self.assertEqual(cpu.run(y["labels"]["stage_load"],0,frame,stage),records[frame][stage*256:stage*256+240])
            self.assertEqual(verify_rom(p/"new.nes")["mapper"],268)
    def test_menu_layout_and_emitted_tables(self):
        opts=Options(audio=False,compact=True,compression="packed",title="DEMO",start_label="WATCH",menu_title_row=4,menu_button_row=10,menu_button_col=5,menu_gap=4,menu_scene_row=8,menu_cursor="*",scene_label="CHAPTERS",menu_palette="0F 28 00 10",scenes=[Scene("0","One"),Scene("1","Two")])
        pages=menu_pages(opts);self.assertEqual(pages[0],[(4,14,"DEMO",False),(10,5,"WATCH",True),(14,5,"CHAPTERS",True)])
        rgb=render_menu(opts,(ROOT/"font.bin").read_bytes(),0)
        self.assertEqual(rgb.shape,(240,256,3));self.assertIn(tuple(_RGB_PAL[40]),set(map(tuple,rgb.reshape(-1,3))))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"f").write_bytes(bytes(2048)*24)
            result=build_rom(p/"f",None,p/"rom.nes",ROOT/"font.bin",opts,False)
            rom=(p/"rom.nes").read_bytes();labels=result["labels"]
            read=lambda label,n:rom[16+63*8192+labels[label]-0xe000:16+63*8192+labels[label]-0xe000+n]
            count=sum(map(len,pages));actual=[h*256+l for h,l in zip(read("row_hi",count),read("row_lo",count))]
            self.assertEqual(actual,[0x2000+r*32+c for page in pages for r,c,_,_ in page])
            self.assertEqual(read("cursor_lo",6)[0],(10*32+3)&255)
            self.assertEqual(verify_rom(p/"rom.nes")["bank_count"],1)
            (p/"bad.nes").write_bytes(rom[:-1])
            with self.assertRaises(ValueError):verify_rom(p/"bad.nes")
        with self.assertRaises(ValueError):validate_options(replace(opts,menu_button_row=4,menu_button_col=14))
    def test_subtitles_and_palettes(self):
        for prof in PROFILES:
            for pos in ("top","bottom"):
                opts=Options(profile=prof,quality="fast",compression="packed",video_palette="mono",subtitle_color="cyan",subtitle_position=pos,subtitle_lines=1,dither=50)
                pr=get_profile(opts);rgb=np.random.default_rng(95).integers(0,256,(pr.height,pr.width,3),dtype=np.uint8)
                blob,_=_encode_rgb_frame(rgb,pr,opts.quality,opts,"HELLO NES")
                actual=decode_frame(blob,pr)
                target,_=overlay(rgb,"HELLO NES",pr,opts)
                sl=slice(0,16) if pos=="top" else slice(-16,None)
                self.assertTrue(np.array_equal(actual[sl],target[sl]),(prof,pos))
        for name in ("mono","warm","cool"):
            opts=Options(video_palette=name,quality="fast");pr=get_profile(opts)
            rgb=np.full((pr.height,pr.width,3),(190,70,100),np.uint8)
            blob,_=_encode_rgb_frame(rgb,pr,opts.quality,opts)
            actual=decode_frame(blob,pr)
            if name=="mono":self.assertTrue(np.array_equal(actual[:,:,0],actual[:,:,1]))
    def test_presets_and_versions(self):
        orig=Options(title="MY VIDEO",region="pal",scenes=[Scene("0","One")])
        for name in ("fast","balanced","quality","small-rom"):
            o=validate_options(apply_preset(orig,name));self.assertEqual(o.title,orig.title);self.assertEqual(o.region,"pal");self.assertEqual(o.scenes,orig.scenes)
        name,o=recommend(orig,{"width":320,"audio":True},10);self.assertEqual(name,"quality")
        self.assertEqual(orig.profile,"classic");self.assertGreater(_version("v0.10"),_version("v0.9"))
    def test_tools_and_release_check(self):
        from unittest.mock import patch,MagicMock
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/("Mesen.exe" if __import__("os").name=="nt" else "Mesen")
            p.write_bytes(b"fixture")
            self.assertEqual(Path(find_program("Mesen",[td])),p.resolve())
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'{"tag_name":"v1.1"}'
        with patch("diagnostics.urllib.request.urlopen",return_value=response):
            self.assertEqual(check_release(),("v1.1",True))
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_offset_comparison_conversion(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);v=p/"v.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=s=128x96:r=12:d=1.5","-f","lavfi","-i","sine=frequency=400:duration=1.5","-c:v","mpeg4","-c:a","aac","-shortest",str(v)],check=True)
            opts=Options(audio_offset_ms=300,workers="1",compact=True,compression="delta-plus",quality="fast",sync_audio=True)
            import threading
            run_ffmpeg(audio_extract_args(v,0,1,opts,p/"raw"),1,lambda *_:None,threading.Event())
            a=np.fromfile(p/"raw",dtype="<i2");rate=round(source_audio_rate(opts))
            self.assertEqual(len(a),rate);self.assertLess(np.max(np.abs(a[:rate//5])),5);self.assertGreater(np.max(np.abs(a[rate//2:])),100)
            result=convert(v,p/"test.nes",opts=opts,log=lambda _:None)
            self.assertEqual(result["report"]["audio_offset_ms"],300);self.assertEqual(verify_rom(p/"test.nes")["mapper"],268)
            rows=compare(v,opts,probe_video(v),1.5);self.assertEqual(len(rows),4)
            self.assertTrue(all(r.get("frames",0)>0 for r in rows),rows)
if __name__=="__main__":unittest.main()
