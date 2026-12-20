import sys,tempfile,unittest,shutil,subprocess,threading
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from settings import *
from release_tools import *
from packing import resolve_smart,pack_video
from build import build_rom
from converter import convert
from diagnostics import verify_rom
from audio_codec import encode_audio
from acceleration import palette_distances
from cpu_stage import StageCPU

class TestV10(unittest.TestCase):
    def test_smart_actual_allocation(self):
        rng=np.random.default_rng(123)
        bases=rng.integers(0,256,(5,240),dtype=np.uint8)
        records=[]
        for i in range(432):
            stage=bases.copy();stage[:,0]=i%256;stage[:,1]=i//256
            records.append(b"".join(x.tobytes().ljust(256,b"\0") for x in stage).ljust(2048,b"\0"))
        video=b"".join(records)
        opts=Options(audio=False,compact=True,compression="smart",deduplicate=False)
        starts,ends,_=plan_groups(432,opts)
        self.assertEqual(resolve_smart(video,starts,ends,opts,False).compression,"delta-plus")
        self.assertEqual(resolve_smart(video[:2048], [0],[1],opts,False).compression,"packed")
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"frames").write_bytes(video)
            r=build_rom(p/"frames",None,p/"smart.nes",ROOT/"font.bin",opts,False)
            self.assertEqual(r["compression"],"delta-plus");self.assertEqual(r["requested_compression"],"smart")
            self.assertEqual(verify_rom(p/"smart.nes")["bank_count"],1)
            cpu=StageCPU((p/"smart.nes").read_bytes()[16:16+GROUP_BYTES])
            for group,frame in ((0,0),(0,100),(1,42),(2,143)):
                for stage in range(5):
                    self.assertEqual(cpu.run(r["labels"]["stage_load"],group,frame,stage),records[group*144+frame][stage*256:stage*256+240])

    def test_space_plan_shared_volume(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            # Existing same-volume paths must combine requirements.
            with self.assertRaises(OSError):check_space(p,p/"out",70,60,usage=lambda _:SimpleNamespace(free=100))
            r=check_space(p,p/"out",30,25,usage=lambda _:SimpleNamespace(free=100))
            self.assertEqual(r[0][1],55)
            self.assertGreater(space_plan(Options(),10,True),space_plan(Options(),10,False))

    def test_queue_profiles_history_and_portable(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);src=p/"source.mp4";src.write_bytes(b"fake");src2=p/"second.mp4";src2.write_bytes(b"fake")
            opts=Options(scenes=[Scene("0","Scene")],compression="packed")
            j=JobSpec.snapshot(src,p/"one.nes",opts,ROOT/"font.bin")
            opts.scenes.append(Scene("1","Other"));opts.compression="smart"
            j2=JobSpec.snapshot(src2,p/"two.nes",opts,ROOT/"font.bin")
            self.assertEqual(len(j.options.scenes),1);self.assertEqual(j.options.compression,"packed")
            validate_queue([j,j2])
            with self.assertRaises(ValueError):validate_queue([j,replace(j2,output=j.output)])
            with self.assertRaises(ValueError):JobSpec.snapshot(src,p/"not-a-rom.txt",opts,ROOT/"font.bin")
            save_profile("Custom",opts,p);self.assertEqual(get_profile_saved("Custom",p),opts)
            delete_profile("Custom",p);self.assertFalse(load_profiles(p))
            record_history(j,"Completed",{"storage":"packed","file_bytes":524304},root=p)
            record_history(j2,"Error",error="example",root=p)
            self.assertEqual([r["status"] for r in history(p)],["Error","Completed"])
            with patch("converter.app_dir",return_value=p):
                (p/"portable.flag").touch();self.assertEqual(data_dir(),p/"data")
    def test_audio_filter_and_distance(self):
        a=np.random.default_rng(12).integers(0,256,(6,256,3),dtype=np.int32)
        b=np.random.default_rng(15).integers(0,256,(64,3),dtype=np.int32)
        self.assertTrue(np.array_equal(palette_distances(a,b),((a[:,:,None,:]-b[None,None,:,:])**2).sum(-1)))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);rate=round(source_audio_rate(Options()))
            (np.sin(np.arange(rate)*2*np.pi*3700/rate)*20000).astype("<i2").tofile(p/"a.raw")
            encode_audio(p/"a.raw",p/"standard",[0],opts=Options(audio_filter="standard"))
            encode_audio(p/"a.raw",p/"wide",[0],opts=Options(audio_filter="wide"))
            self.assertEqual((p/"wide").stat().st_size,DPCM_BYTES)
            self.assertNotEqual((p/"wide").read_bytes(),(p/"standard").read_bytes())
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg required")
    def test_preflight_and_smart_report(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);v=p/"v.mp4";o=p/"v.nes"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=blue:s=128x96:r=12:d=1","-c:v","mpeg4",str(v)],check=True)
            opts=Options(workers="1",compact=True,compression="smart")
            with patch("release_tools.shutil.disk_usage",return_value=SimpleNamespace(free=0)):
                # check_space has default bound at definition, mock the actual helper instead.
                with patch("release_tools.check_space",side_effect=OSError("No disk")):
                    with self.assertRaises(OSError):convert(v,o,opts=opts,log=lambda _:None)
            self.assertFalse(o.exists())
            r=convert(v,o,opts=opts,log=lambda _:None)
            self.assertEqual(r["report"]["requested_storage"],"smart")
            self.assertEqual(r["report"]["storage"],"packed")
            self.assertEqual(verify_rom(o)["mapper"],268)
if __name__=="__main__":unittest.main()
