"""Technical report generated from the actual iNES/NES 2.0 output."""
from pathlib import Path
import hashlib
from settings import VERSION,get_profile,dmc_settings,playback_fps
from checkpoint import atomic_json

def make_report(output,result,opts,has_audio):
    p=Path(output);h=hashlib.sha256()
    with p.open("rb") as f:
        header=f.read(16);h.update(header)
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    if header[:4]!=b"NES\x1a":raise ValueError("Invalid NES header.")
    pr=get_profile(opts);_,rate,_=dmc_settings(opts)
    return {"converter_version":VERSION,"rom":p.name,"sha256":h.hexdigest(),"format":"NES 2.0",
        "mapper":(header[6]>>4)|(header[7]&240)|((header[8]&15)<<8),
        "region":opts.region,"profile":opts.profile,"resolution":[pr.width,pr.height],
        "nominal_fps":pr.fps,"timing_fps":playback_fps(opts),"frames":result["frames"],
        "duration_seconds":result["frames"]/pr.fps,"file_bytes":p.stat().st_size,
        "logical_groups":result["groups"],"physical_groups":result["physical_groups"],
        "allocated_groups":result["allocated_groups"],"storage":result.get("compression",opts.compression),"requested_storage":result.get("requested_compression",opts.compression),
        "video_payload_bytes":result["video_payload"],"delta_stages":result.get("delta_stages",0),
        "unique_frames":result["unique_frames"],"pcm_dmc_hz":round(rate,2) if has_audio else None,
        "subtitles":bool(opts.subtitle_file),"loop":opts.loop,"sync_audio":opts.sync_audio,
        "audio_filter":opts.audio_filter,"audio_offset_ms":opts.audio_offset_ms,"video_palette":opts.video_palette,"subtitle_color":opts.subtitle_color,"subtitle_position":opts.subtitle_position,"scene_count":len(opts.scenes),"verification":"Header, byte count, fixed player banks, CPU vectors and SHA-256; not a hardware compatibility certificate."}

def save_report(path,report):
    if Path(path).suffix.lower()!=".json":raise ValueError("ROM report must use the .json extension.")
    atomic_json(path,report)
