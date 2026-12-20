"""FFmpeg scene-change proposals, not semantic chapter recognition."""
import re,subprocess
from settings import Scene,get_profile
def detect_scenes(source,opts,threshold=.35,min_gap=1.0):
    from converter import probe_video,trim_range,find_tool,creationflags
    if not 0<threshold<1:raise ValueError("Threshold must be between 0 and 1.")
    info=probe_video(source);begin,length=trim_range(info,opts)
    if not length:raise ValueError("Video duration is unknown.")
    pr=get_profile(opts)
    args=[find_tool("ffmpeg"),"-hide_banner","-nostdin","-loglevel","info","-ss",str(begin),"-i",str(source),
          "-map",info["video_map"],"-t",str(length),"-an","-vf",f"scale=160:90,select='gt(scene,{threshold:.4f})',showinfo","-f","null","-"]
    p=subprocess.run(args,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=300,creationflags=creationflags())
    if p.returncode:raise RuntimeError("FFmpeg scene detection failed: "+p.stderr[-500:])
    # Start PTS is reset by input seeking. Round to the converter's nominal frame time.
    times=[0.]
    for value in re.findall(r"pts_time:([0-9.eE+\-]+)",p.stderr):
        t=round(float(value)*pr.fps)/pr.fps
        if t-times[-1]>=min_gap and t<length-1/pr.fps:times.append(t)
        if len(times)>=9:break
    return [Scene(f"{t:.4f}".rstrip("0").rstrip(".") or "0",f"Scene {i+1}") for i,t in enumerate(times)]
