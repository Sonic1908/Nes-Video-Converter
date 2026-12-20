"""Encode extracted PCM audio with the shared bank planner."""
import argparse
from settings import Options,plan_groups
from audio_codec import encode_audio

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw");p.add_argument("output");p.add_argument("frames",type=int)
    p.add_argument("--options");p.add_argument("--silent",action="store_true")
    a=p.parse_args();opts=Options.load(a.options)
    starts,_,_=plan_groups(a.frames,opts)
    encode_audio(None if a.silent or not opts.audio else a.raw,a.output,starts,lambda i,n:print(f"Audio: {i}/{n}",flush=True),opts=opts)

if __name__=="__main__":main()
