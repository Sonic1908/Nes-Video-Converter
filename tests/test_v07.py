import sys, tempfile, unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from settings import *
from packing import pack_stage,unpack_stage,pack_video,estimate_rom,BANK,META_FONT,META_BACKGROUND
from build import build_rom
from video_codec import _encode_rgb_frame,decode_frame,adjust_rgb
from audio_codec import encode_audio,decode_dmc
from menu_art import make_background

class TestV07(unittest.TestCase):
    def test_rle(self):
        rng=np.random.default_rng(7)
        cases=[bytes(240),b"a"*128+b"b"*112,bytes(range(240)),
               bytes(range(127))+b"z"*113,bytes(range(128))+b"z"*112]
        for i in range(100):
            data=rng.integers(0,256,240,dtype=np.uint8)
            if i%2==0:data[i:i+50]=3
            cases.append(data.tobytes())
        for data in cases:
            code=pack_stage(data)
            self.assertLessEqual(len(code),240)
            self.assertEqual(unpack_stage(code,len(code)<240),data)
        self.assertLess(len(pack_stage(bytes(240))),10)

    def test_packed_metadata_and_estimate(self):
        rng=np.random.default_rng(20)
        # Mix incompressible and run-length data, with repeated stages.
        frames=[]
        for i in range(40):
            stages=[bytes([i])*240,rng.integers(0,256,240,dtype=np.uint8).tobytes(),bytes([0])*240,bytes([i])*240,bytes(240)]
            frames.append(b"".join(s.ljust(256,b"\0") for s in stages).ljust(2048,b"\0"))
        opts=Options(compression="packed",compact=True,scenes=[Scene("1","Second"),Scene("2","Third")])
        starts,ends,_=plan_groups(len(frames),opts);physical,places,stats=pack_video(b"".join(frames),starts,ends,opts,True)
        self.assertEqual(len(physical),1)
        for g,(a,b) in enumerate(zip(starts,ends)):
            p=places[g];outer=physical[p.physical]
            for i in range(a,b):
                for stage in range(5):
                    page=p.metadata*BANK+1024+stage*768+i-a
                    addr=outer[page+256]+((outer[page+512]&31)<<8)
                    start=outer[page]*BANK+addr
                    if outer[page+512]&64:
                        # Determine compressed code length from its self-delimiting 240 output bytes.
                        pos=start;n=0
                        while n<240:
                            c=outer[pos];pos+=1;n+=(c&127)+1;pos+=1 if c&128 else (c&127)+1
                        data=unpack_stage(bytes(outer[start:pos]),True)
                    else:data=outer[start:start+240]
                    self.assertEqual(data,frames[i][stage*256:stage*256+240])
        self.assertLess(stats["video_payload"],len(frames)*2048)
        lo,hi,_=estimate_rom(40,opts,True)
        self.assertLessEqual(lo,524304);self.assertGreaterEqual(hi,524304)

    def test_actual_rom_smaller(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);opts=Options(audio=False,compression="packed",compact=True,scenes=[Scene("1","One"),Scene("2","Two")])
            data,_=_encode_rgb_frame(np.zeros((96,128,3),np.uint8))
            (p/"frames").write_bytes(data*36)
            packed=build_rom(p/"frames",None,p/"p.nes",ROOT/"font.bin",opts,False)
            opts.compression="legacy"
            legacy=build_rom(p/"frames",None,p/"l.nes",ROOT/"font.bin",opts,False)
            self.assertEqual(packed["groups"],legacy["groups"]);self.assertEqual(packed["physical_groups"],1)
            self.assertEqual(packed["size"],524304);self.assertEqual(legacy["size"],2097168)
            self.assertLess(packed["video_payload"],legacy["video_payload"])

    def test_region_turbo(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for key,region,fps in [("turbo","ntsc",20),("classic","pal",10),("wide","pal",10)]:
                opts=Options(profile=key,region=region,audio=False,compression="packed",compact=True)
                pr=get_profile(opts);self.assertEqual(pr.fps,fps)
                rgb=np.zeros((pr.height,pr.width,3),np.uint8);data,_=_encode_rgb_frame(rgb,pr)
                (p/"f").write_bytes(data*10)
                build_rom(p/"f",None,p/"a.nes",ROOT/"font.bin",opts,False)
                self.assertEqual((p/"a.nes").read_bytes()[12],1 if region=="pal" else 0)
            with self.assertRaises(ValueError):validate_options(Options(profile="smooth",region="pal"))
            with self.assertRaises(ValueError):validate_options(Options(profile="turbo"))

    def test_adjustments(self):
        img=np.full((96,128,3),[60,120,180],np.uint8)
        self.assertTrue(np.array_equal(adjust_rgb(img,Options()),img))
        self.assertGreater(adjust_rgb(img,Options(brightness=20)).mean(),img.mean())
        gray=adjust_rgb(img,Options(saturation=0))
        self.assertTrue(np.array_equal(gray[:,:,0],gray[:,:,2]))
        enc,_=_encode_rgb_frame(img,opts=Options(dither=70))
        self.assertEqual(decode_frame(enc).shape,img.shape)
        with self.assertRaises(ValueError):validate_options(Options(contrast=3))

    def test_audio_gain(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            rate=dmc_settings(Options())[1];n=int(rate)
            np.asarray(np.sin(2*np.pi*440*np.arange(n)/rate)*10000,dtype="<i2").tofile(p/"raw")
            encode_audio(p/"raw",p/"l",[0],opts=Options(gain_db=-18,normalize=False))
            encode_audio(p/"raw",p/"h",[0],opts=Options(gain_db=6,normalize=False))
            low=decode_dmc((p/"l").read_bytes(),n).astype(float)
            high=decode_dmc((p/"h").read_bytes(),n).astype(float)
            self.assertGreater(np.std(high),np.std(low)*2)

    def test_background_and_max_groups(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            Image.new("RGB",(128,120),"#757575").save(p/"art.png")
            art=make_background(p/"art.png");self.assertEqual(len(art),1536)
            self.assertTrue(all(96<=x<128 for x in art[:960]))
            opts=Options(profile="wide",compression="packed",audio=False,compact=True,menu_background=str(p/"art.png"),title="X"*28,start_label="Y"*24,replay_label="Z"*24,scenes=[Scene(str(i*12),"S"*27) for i in range(9)])
            pr=get_profile(opts);rgb=np.zeros((pr.height,pr.width,3),np.uint8);data,_=_encode_rgb_frame(rgb,pr)
            (p/"frames").write_bytes(data*max_frames(opts))
            result=build_rom(p/"frames",None,p/"long.nes",ROOT/"font.bin",opts,False)
            self.assertEqual(result["groups"],128);self.assertLess(result["physical_groups"],64);self.assertLess(result["code_bytes"],8186)
            rom=(p/"long.nes").read_bytes()
            self.assertEqual(rom[16+META_FONT:16+META_FONT+1536],(ROOT/"font.bin").read_bytes())
            self.assertEqual(rom[16+META_BACKGROUND:16+META_BACKGROUND+1536],art)

if __name__=="__main__":unittest.main()
