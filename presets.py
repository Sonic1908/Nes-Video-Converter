"""Presets and a sampled comparison; do not silently change project options."""
from dataclasses import replace
from settings import get_profile,plan_groups,max_duration
from packing import estimate_rom,pack_video
import time
import numpy as np

PRESETS=("fast","balanced","quality","small-rom")
def apply_preset(opts,name):
    if name not in PRESETS:raise ValueError("Unknown preset.")
    data={
        "fast":dict(profile="classic",quality="fast",compression="packed",audio_quality="economy",compact=True),
        "balanced":dict(profile="classic",quality="balanced",compression="packed",audio_quality="standard",compact=True),
        "quality":dict(profile="wide",quality="enhanced",compression="packed",audio_quality="high",compact=True),
        "small-rom":dict(profile="classic",quality="fast",compression="delta-plus",audio_quality="economy",compact=True)
    }[name]
    return replace(opts,**data)

def recommend(opts,info,length):
    if length<=0:raise ValueError("Video duration unknown.")
    names=("quality","balanced","small-rom","fast") if length<=120 and (info.get("width") or 0)>=320 else ("balanced","small-rom","fast","quality")
    for name in names:
        candidate=apply_preset(opts,name)
        candidate.audio=bool(opts.audio and info.get("audio"))
        n=max(1,round(length*get_profile(candidate).fps))
        try:
            lo,hi,_=estimate_rom(n,candidate,candidate.audio)
            if hi is not None:return name,candidate
        except ValueError:continue
    raise ValueError("No preset has a conservative capacity estimate. Shorten the clip or reduce scenes.")

def compare(source,opts,info,length):
    """Three time samples/preset. Error is RGB RMSE vs each profile's resized source."""
    from converter import probe_video,trim_range,preview
    from video_codec import _encode_rgb_frame
    from converter import find_tool,filter_string,creationflags
    from subtitles import cue_text,load_srt
    import subprocess
    begin,_=trim_range(info,opts)
    points=sorted(set(min(max(0,length-.09),length*f) for f in (.1,.5,.85)))
    answers=[]
    for name in PRESETS:
        c=apply_preset(opts,name);c.audio=bool(opts.audio and info["audio"]);pr=get_profile(c)
        try:
            lo,hi,_=estimate_rom(max(1,round(length*pr.fps)),c,c.audio)
            cues=load_srt(c.subtitle_file) if c.subtitle_file else []
            samples=[];errors=[];timing=[]
            from video_codec import decode_frame
            for t in points:
                p=subprocess.run([find_tool("ffmpeg"),"-nostdin","-v","error","-ss",str(begin+t),"-i",str(source),"-map",info["video_map"],"-frames:v","1","-vf",filter_string(c.aspect,pr),"-an","-f","rawvideo","-pix_fmt","rgb24","-threads","1","pipe:1"],capture_output=True,timeout=30,creationflags=creationflags())
                if p.returncode or len(p.stdout)!=pr.rgb_bytes:continue
                rgb=np.frombuffer(p.stdout,np.uint8).reshape(pr.height,pr.width,3)
                before=time.perf_counter();encoded,_=_encode_rgb_frame(rgb,pr,c.quality,c,cue_text(cues,begin+t));timing.append(time.perf_counter()-before)
                errors.append(float(np.sqrt(np.mean((rgb.astype(float)-decode_frame(encoded,pr))**2))))
                samples.append(encoded)
            if not samples:raise ValueError("No sample frames.")
            _,_,stats=pack_video(b"".join(samples),[0],[len(samples)],c,False)
            answers.append({"name":name,"profile":c.profile,"frames":len(samples),"rmse":round(float(np.mean(errors)),1),"ms":round(float(np.mean(timing))*1000,1),"payload":round(stats["video_payload"]/len(samples)),"low":lo,"high":hi})
        except (ValueError,RuntimeError,OSError) as e:answers.append({"name":name,"error":str(e)})
    return answers
