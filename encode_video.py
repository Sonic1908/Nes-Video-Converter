"""Encode RGB24 frames for the selected profile using configurable multiprocessing."""
import argparse,multiprocessing
from video_codec import encode_video
from settings import Options, PROFILES

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rgb");p.add_argument("output");p.add_argument("--workers",default="auto");p.add_argument("--options");p.add_argument("--profile",choices=PROFILES)
    a=p.parse_args()
    opts=Options.load(a.options)
    if a.profile:opts.profile=a.profile
    def report(i,n):
        if i%60==0 or i==n: print(f"Video: {i}/{n} ({100*i/n:.1f}%)",flush=True)
    print(encode_video(a.rgb,a.output,a.workers,report,opts=opts))

if __name__=="__main__":multiprocessing.freeze_support();main()
