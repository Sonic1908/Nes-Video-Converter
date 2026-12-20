"""Single reusable pipeline for the command-line and GUI in NES Video Converter 1.0."""
import argparse, collections, json, math, multiprocessing, os, queue, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
from settings import *
from video_codec import _encode_rgb_frame, decode_frame, encode_video
from audio_codec import encode_audio,decode_dmc
from build import build_rom
from packing import estimate_rom
from checkpoint import Job,default_job,read_job
from rom_report import make_report,save_report
from subtitles import load_srt,cue_text
from acceleration import resolve_backend
import numpy as np

class Cancelled(RuntimeError): pass

def app_dir():
    return Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parent

def resource_path(name):
    return Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent))/name

def find_tool(name,required=True):
    names=[name+".exe",name] if os.name=="nt" else [name,name+".exe"]
    for root in [resource_path("."),app_dir()]:
        for item in names:
            candidate=root/item
            if candidate.is_file():return str(candidate)
    from diagnostics import find_program
    roots=[Path(os.environ["FFMPEG_HOME"])/"bin",Path(os.environ["FFMPEG_HOME"])] if os.environ.get("FFMPEG_HOME") else []
    found=find_program(name,roots)
    if found:return found
    if required:raise FileNotFoundError(f"{name} not found. Install FFmpeg or put its executable(s) beside the application.")
    return None

def creationflags():
    return getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0

def probe_video(source):
    ffprobe=find_tool("ffprobe",False)
    duration=0.0
    if ffprobe:
        try:
            p=subprocess.run([ffprobe,"-v","error","-show_streams","-show_format","-of","json",str(source)],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=25,creationflags=creationflags(),check=True)
            info=json.loads(p.stdout)
            streams=info.get("streams",[])
            video=next((s for s in streams if s.get("codec_type")=="video" and not s.get("disposition",{}).get("attached_pic")),None)
            if video is None:raise ValueError("No video stream found.")
            for field in (video.get("duration"),info.get("format",{}).get("duration")):
                try:
                    value=float(field)
                    if math.isfinite(value) and value>0: duration=value;break
                except (TypeError,ValueError):pass
            return {"duration":duration,"audio":any(s.get("codec_type")=="audio" for s in streams),"width":video.get("width"),"height":video.get("height"),"video_map":f"0:{video['index']}"}
        except (OSError,subprocess.SubprocessError,json.JSONDecodeError,KeyError):
            pass
    p=subprocess.run([find_tool("ffmpeg"),"-hide_banner","-i",str(source)],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=25,creationflags=creationflags())
    s=p.stderr
    match=re.search(r"Stream #0:(\d+).*Video:",s)
    if not match:raise ValueError("No video stream found, or FFmpeg could not read this file.")
    match_d=re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)",s)
    if match_d:duration=int(match_d[1])*3600+int(match_d[2])*60+float(match_d[3])
    return {"duration":duration,"audio":bool(re.search(r"Stream #0:\d+.*Audio:",s)),"video_map":f"0:{match[1]}"}

def filter_string(aspect,profile=None):
    pr=profile or PROFILES["classic"];w,h=pr.width,pr.height
    if aspect=="fit":return f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
    if aspect=="crop":return f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},setsar=1"
    return f"scale={w}:{h}:flags=lanczos,setsar=1"

def trim_range(info,opts):
    start=float(time_seconds(opts.trim_start))
    source_duration=info["duration"]
    end=float(time_seconds(opts.trim_end)) if opts.trim_end else source_duration
    if source_duration and (start>=source_duration or end>source_duration+.05):
        raise ValueError("Trim range is outside the source video.")
    if source_duration:end=min(end,source_duration)
    length=end-start if end else 0
    if end and length<=0:raise ValueError("Trim end must be after start.")
    return start,length


def audio_extract_args(source,trim_begin,length,opts,output,preview_start=0):
    # Positive offset delays audio; negative advances it. Never pull audio from before trim.
    desired=trim_begin+preview_start-opts.audio_offset_ms/1000
    seek=max(trim_begin,desired)
    delay=max(0,round((seek-desired)*1000))
    af=["-af",f"adelay={delay}:all=1,apad"] if opts.audio_offset_ms else []
    return ["-ss",seek,"-i",source,"-map","0:a:0","-vn",*af,"-t",length,"-ac",1,"-ar",round(source_audio_rate(opts)),"-f","s16le",output]

def run_ffmpeg(args, duration, update, cancel, pause=None):
    cmd=[find_tool("ffmpeg"),"-hide_banner","-nostdin","-y","-loglevel","error","-progress","pipe:1","-nostats",*map(str,args)]
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,creationflags=creationflags())
    messages=queue.Queue()
    def reader():
        try:
            for line in proc.stdout:messages.put(line.strip())
        finally:messages.put(None)
    threading.Thread(target=reader,daemon=True).start()
    recent=collections.deque(maxlen=12);suspended=False
    try:
        while True:
            if cancel.is_set():raise Cancelled("Cancelled by user.")
            if pause is not None:
                want=pause.is_set()
                if want!=suspended and proc.poll() is None:
                    import psutil
                    try:
                        process=psutil.Process(proc.pid)
                        if want:process.suspend()
                        else:process.resume()
                        suspended=want
                    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
                if want and suspended:time.sleep(.1);continue
            try:line=messages.get(timeout=.1)
            except queue.Empty:continue
            if line is None:break
            if line.startswith("out_time_us="):
                try:
                    sec=int(line.split("=",1)[1])/1_000_000
                    if duration>0:update(max(0,min(sec,duration)),duration)
                except ValueError:pass
            elif "=" not in line and line:recent.append(line)
        rc=proc.wait()
        if rc:raise RuntimeError("FFmpeg failed: "+(" | ".join(recent) or f"exit code {rc}"))
    finally:
        if proc.poll() is None:
            if suspended:
                try:
                    import psutil
                    psutil.Process(proc.pid).resume()
                except Exception:pass
            proc.terminate()
            try:proc.wait(timeout=2)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        if proc.stdout:proc.stdout.close()

class Progress:
    # Global percent is a weighted estimate; per-stage units are measured.
    stages={"Extracting video":(0,10),"Extracting audio":(10,15),"Encoding video":(15,90),"Encoding audio":(90,98),"Building ROM":(98,100)}
    def __init__(self, emit):
        self.emit=emit;self.started=time.monotonic();self.last=0;self.previous=None
        self.stage_started=self.started
    def update(self,stage,done,total):
        now=time.monotonic()
        changed=stage!=self.previous
        if changed:
            self.stage_started=now;self.previous=stage
        if not changed and done<total and now-self.last<.12:return
        self.last=now
        a,b=self.stages[stage]
        ratio=min(1,max(0,done/total)) if total else 0
        pct=min(99.9,a+(b-a)*ratio)
        elapsed=now-self.started
        speed=done/max(.001,now-self.stage_started) if stage=="Encoding video" and done else None
        eta=elapsed*(100-pct)/pct if pct>=1 and elapsed>=1 else None
        self.emit(dict(stage=stage,done=done,total=total,percent=pct,eta=eta,elapsed=elapsed,speed=speed))
    def done(self):
        self.emit(dict(stage="Done",done=1,total=1,percent=100,eta=0,elapsed=time.monotonic()-self.started,speed=None))

def preview(source, seconds, opts=None):
    opts=opts or Options();pr=get_profile(opts)
    if not math.isfinite(float(seconds)) or seconds<0:raise ValueError("Invalid preview time.")
    info=probe_video(source)
    start,length=trim_range(info,opts)
    if length and seconds>=length:raise ValueError("Preview time is outside trimmed range.")
    seconds+=start
    p=subprocess.run([find_tool("ffmpeg"),"-hide_banner","-nostdin","-v","error","-ss",str(seconds),"-i",str(source),"-map",info["video_map"],"-frames:v","1","-vf",filter_string(opts.aspect,pr),"-an","-f","rawvideo","-pix_fmt","rgb24","-threads","1","pipe:1"],capture_output=True,timeout=30,creationflags=creationflags())
    if p.returncode or len(p.stdout)!=pr.rgb_bytes:
        raise RuntimeError("No preview image found at that time.")
    rgb=np.frombuffer(p.stdout,np.uint8).reshape(pr.height,pr.width,3)
    text=cue_text(load_srt(opts.subtitle_file),seconds) if opts.subtitle_file else ""
    data,_=_encode_rgb_frame(rgb,pr,opts.quality,opts,text)
    return rgb,decode_frame(data,pr)

def convert(source,output,font=None,opts=None,temp_root=None,keep_temp=False,log=print,on_progress=None,cancel=None,overwrite=False,pause=None,checkpoint=None):
    opts=validate_options(replace(opts) if opts else Options())
    for field in ("subtitle_file","menu_background"):
        if getattr(opts,field):setattr(opts,field,str(Path(getattr(opts,field)).resolve()))
    original_opts=opts
    pr=get_profile(opts);_,audio_rate,_=dmc_settings(opts);extract_rate=round(source_audio_rate(opts))
    if opts.subtitle_file:load_srt(opts.subtitle_file)
    backend=resolve_backend(opts.backend)
    source=Path(source).resolve();output=Path(output).resolve()
    font=Path(font or resource_path("font.bin")).resolve()
    if not source.is_file():raise FileNotFoundError("Choose a valid input video.")
    from release_tools import protected_output,check_space,space_plan
    protected_output(output,[source,font,opts.subtitle_file,opts.menu_background])
    if output.suffix.lower()!=".nes":raise ValueError("Output filename must end in .nes.")
    if output.exists() and not overwrite:raise FileExistsError("Output already exists. Enable overwrite to replace it.")
    if not font.is_file() or font.stat().st_size!=1536:raise ValueError("font.bin must be exactly 1536 bytes.")
    cancel=cancel or threading.Event()
    def check():
        if cancel.is_set():raise Cancelled("Cancelled by user.")
        while pause is not None and pause.is_set():
            if cancel.wait(.1):raise Cancelled("Cancelled by user.")
    check()
    p=Progress(on_progress or (lambda data:None))
    info=probe_video(source);trim_begin,duration=trim_range(info,opts)
    opts=replace(opts,audio=bool(opts.audio and info["audio"]))
    if duration>max_duration(opts)+.05:raise ValueError(f"Trimmed duration {duration:.1f}s exceeds {max_duration(opts):.1f}s limit for this profile.")
    has_audio=opts.audio and info["audio"]
    workers=1 if backend=="gpu" else choose_workers(opts.workers)
    total,available=memory_info()
    mem=lambda v:f"{v/1024**3:.1f} GiB" if v is not None else "unknown"
    log(f"Profile: {pr.width}x{pr.height} · {pr.fps} FPS · {pr.tiles} tiles · DMC {audio_rate:.0f} Hz")
    log(f"Selected duration: {duration:.2f}s" if duration else "Input duration unknown; exact frame count will be checked.")
    log(f"RAM: {mem(total)} total / {mem(available)} available · workers: {workers}")
    log("DMC audio enabled." if has_audio else "No audio: DMC playback disabled.")
    # Conservative preflight before extracting. Existing output is never counted as free.
    work_root=Path(checkpoint) if checkpoint else Path(temp_root or tempfile.gettempdir())
    required=space_plan(opts,duration,has_audio)
    if checkpoint and work_root.is_dir():
        # Existing temp files are replaceable. Only subtract known generated data.
        required=max(16*1024**2,required-sum((work_root/n).stat().st_size for n in ("frames.rgb","audio.raw","frames.bin","audio.bin") if (work_root/n).is_file()))
    if duration>0:
        n_est=max(1,round(duration*pr.fps))
        try:_,upper,_=estimate_rom(n_est,opts,has_audio)
        except ValueError:upper=None  # Actual extracted frame count decides capacity.
    else:upper=None
    check_space(work_root,output.parent,required,upper or (32*1024**2+16))
    log(f"Disk preflight: estimated work {required/1024**2:.1f} MiB; ROM reservation {(upper or (32*1024**2+16))/1024**2:.1f} MiB.")
    if temp_root:Path(temp_root).mkdir(parents=True,exist_ok=True)
    job=Job(checkpoint,source,output,font,original_opts) if checkpoint else None
    folder=job.folder if job else Path(tempfile.mkdtemp(prefix="nesv10-",dir=temp_root))
    if job:log(f"Recovery checkpoint: {job.manifest}")
    temp_rom=None;success=False
    try:
        check()
        f=folder/"frames.rgb";a=folder/"audio.raw";vb=folder/"frames.bin";ab=folder/"audio.bin"
        p.update("Extracting video",0,duration)
        if job and job.valid("rgb",[f]):
            log("Recovered extracted video.")
        else:
            if job:
                job.data["stages"]={};job.mark_frames(0)
                vb.unlink(missing_ok=True)
            run_ffmpeg(["-ss",trim_begin,"-i",source,"-map",info["video_map"],*(["-t",duration] if duration else []),"-vf",f"fps={pr.fps},"+filter_string(opts.aspect,pr),"-frames:v",max_frames(opts)+1,"-an","-f","rawvideo","-pix_fmt","rgb24","-threads","1",f],duration,lambda i,n:p.update("Extracting video",i,n),cancel,pause)
            if job:
                if not f.stat().st_size or f.stat().st_size%pr.rgb_bytes:raise ValueError("Invalid extracted frame data.")
                job.mark("rgb",[f])
        size=f.stat().st_size
        if not size or size%pr.rgb_bytes:raise ValueError("Invalid extracted frame data.")
        n=size//pr.rgb_bytes
        starts,ends,scenes=plan_groups(n,opts)
        p.update("Extracting video",1,1)
        lo,hi,_=estimate_rom(n,opts,has_audio)
        log(f"{n} frames, {len(starts)} logical groups; estimated ROM {lo/1024**2:.2f}–{hi/1024**2:.2f} MiB." if hi else f"{n} frames, {len(starts)} logical groups; content-dependent size, up to 32 MiB.")
        if has_audio:
            p.update("Extracting audio",0,n/pr.fps)
            if job and job.valid("pcm",[a]):log("Recovered extracted audio.")
            else:
                if job:job.data["stages"].pop("dmc",None);job.save()
                run_ffmpeg(audio_extract_args(source,trim_begin,n/pr.fps,opts,a),n/pr.fps,lambda i,n:p.update("Extracting audio",i,n),cancel,pause)
                if job:job.mark("pcm",[a])
            if not a.stat().st_size:
                has_audio=False;log("Empty audio stream; using silent playback.")
        p.update("Extracting audio",1,1);check()
        p.update("Encoding video",0,n)
        if job:
            # Ignore uncommitted bytes after a crash, even if the file appears longer.
            committed=min(job.data.get("frames",0),n,vb.stat().st_size//2048 if vb.exists() else 0)
            if vb.exists():
                with vb.open("r+b") as stream:stream.truncate(committed*2048)
            job.mark_frames(committed)
        stats=encode_video(f,vb,opts.workers,lambda i,n:p.update("Encoding video",i,n),check,opts,resume=bool(job),checkpoint=job.mark_frames if job else None)
        log(f"Video encoded with {stats['workers']} workers ({stats['backend']}); resumed {stats['resumed_frames']} frames.")
        p.update("Encoding audio",0,len(starts));check()
        if has_audio:
            files=[ab,Path(str(ab)+".dac"),Path(str(ab)+".meta.json")]
            if job and job.valid("dmc",files):log("Recovered DMC audio.")
            else:
                encode_audio(a,ab,starts,lambda i,n:p.update("Encoding audio",i,n),check,opts)
                if job:job.mark("dmc",files)
        p.update("Encoding audio",1,1);check()
        output.parent.mkdir(parents=True,exist_ok=True)
        fd,tname=tempfile.mkstemp(prefix=f".{output.stem}-",suffix=".tmp",dir=output.parent);os.close(fd);temp_rom=Path(tname)
        p.update("Building ROM",0,1)
        check_space(folder,output.parent,0,hi or (32*1024**2+16))
        result=build_rom(vb,ab,temp_rom,font,opts,has_audio,lambda i,n:p.update("Building ROM",i,n),check)
        check()
        from diagnostics import verify_rom
        verify_rom(temp_rom)
        check()
        if output.exists() and not overwrite:raise FileExistsError("Output appeared during conversion; not overwritten.")
        os.replace(temp_rom,output);temp_rom=None
        success=True;log(f"ROM storage: {result['compression']} (requested {opts.compression}).");result["report"]=make_report(output,result,opts,has_audio);p.done();log(f"Stored {result['unique_frames']} unique frame records / {n} timeline frames; video payload {result['video_payload']/1024:.1f} KiB, {result['physical_groups']} physical mapper banks.")
        log(f"Saved: {output} ({result['size']/1024**2:.2f} MiB)")
        if keep_temp:log(f"Temporary files: {folder}")
        return result
    finally:
        if temp_rom is not None:temp_rom.unlink(missing_ok=True)
        if job:
            try:
                if success:
                    job.data["complete"]=True;job.save()
                    if not keep_temp:
                        for name in ("frames.rgb","audio.raw","frames.bin","audio.bin","audio.bin.dac","audio.bin.meta.json"):
                            (folder/name).unlink(missing_ok=True)
                        job.data["frames"]=0;job.data["stages"]={};job.save()
                else:log(f"Resume with recovery manifest: {job.manifest}")
            finally:job.close()
        elif not keep_temp:shutil.rmtree(folder,ignore_errors=True)

def preview_clip(source,seconds,output,opts=None,length=3.0,cancel=None):
    opts=validate_options(opts or Options());pr=get_profile(opts);_,rate,_=dmc_settings(opts)
    if not math.isfinite(float(seconds)) or seconds<0:raise ValueError("Invalid preview time.")
    if not 0<length<=5:raise ValueError("Motion preview length must be 0–5 seconds.")
    info=probe_video(source);start,available=trim_range(info,opts)
    if available:
        if seconds>=available:raise ValueError("Preview time is outside trimmed range.")
        length=min(length,available-seconds)
    source=Path(source).resolve();output=Path(output).resolve()
    if source==output or output.suffix.lower()!=".mp4":raise ValueError("Preview requires a separate .mp4 file.")
    cancel=cancel or threading.Event()
    check=lambda:None if not cancel.is_set() else (_ for _ in ()).throw(Cancelled("Preview cancelled."))
    with tempfile.TemporaryDirectory(prefix="nes-preview-") as d:
        p=Path(d); rgb=p/"source.rgb";decoded=p/"decoded.rgb";raw=p/"input.pcm";audio=p/"dmc.bin";pcm=p/"output.pcm"
        noop=lambda *a:None
        run_ffmpeg(["-ss",start+seconds,"-i",source,"-map",info["video_map"],"-t",length,"-vf",f"fps={pr.fps},"+filter_string(opts.aspect,pr),"-an","-pix_fmt","rgb24","-f","rawvideo","-threads","1",rgb],length,noop,cancel)
        n=rgb.stat().st_size//pr.rgb_bytes
        if not n:raise ValueError("No images in preview interval.")
        frames=np.fromfile(rgb,np.uint8).reshape(n,pr.height,pr.width,3)
        cues=load_srt(opts.subtitle_file) if opts.subtitle_file else []
        with open(decoded,"wb") as f:
            for i,frame in enumerate(frames):
                check();data,_=_encode_rgb_frame(frame,pr,opts.quality,opts,cue_text(cues,start+seconds+i/pr.fps));f.write(decode_frame(data,pr).tobytes())
        cmd=["-f","rawvideo","-pixel_format","rgb24","-video_size",f"{pr.width}x{pr.height}","-framerate",playback_fps(opts) if opts.sync_audio else pr.fps,"-i",decoded]
        if opts.audio and info["audio"]:
            run_ffmpeg(audio_extract_args(source,start,n/pr.fps,opts,raw,seconds),n/pr.fps,noop,cancel)
            encode_audio(raw,audio,[0],check_cancel=check,opts=opts)
            decode_dmc(audio.read_bytes(),round(n/playback_fps(opts)*rate)).tofile(pcm)
            cmd+=["-f","s16le","-ar",round(rate),"-ac",1,"-i",pcm,"-c:a","aac","-ar",44100]
        output.parent.mkdir(parents=True,exist_ok=True)
        tmp=p/"preview.mp4"
        run_ffmpeg(cmd+["-vf","scale=iw*2:ih*2:flags=neighbor","-c:v","mpeg4","-q:v",3,"-pix_fmt","yuv420p","-t",n/pr.fps,tmp],n/pr.fps,noop,cancel)
        # Copy completed preview only; source and existing destination remain safe on conversion failure.
        fd,tname=tempfile.mkstemp(prefix=".preview-",suffix=".tmp",dir=output.parent);os.close(fd)
        try:shutil.copyfile(tmp,tname);os.replace(tname,output)
        finally:Path(tname).unlink(missing_ok=True)
    return output

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",nargs="?");p.add_argument("output",nargs="?")
    p.add_argument("--font");p.add_argument("--options");p.add_argument("--workers")
    p.add_argument("--profile",choices=PROFILES);p.add_argument("--audio-quality",choices=DMC_PROFILES);p.add_argument("--quality",choices=["fast","balanced","enhanced"]);p.add_argument("--trim-start");p.add_argument("--trim-end");p.add_argument("--no-controls",action="store_true")
    p.add_argument("--compression",choices=["legacy","packed","delta","delta-plus","smart"]);p.add_argument("--region",choices=["ntsc","pal"])
    p.add_argument("--dither",type=int);p.add_argument("--brightness",type=float);p.add_argument("--contrast",type=float);p.add_argument("--saturation",type=float)
    p.add_argument("--gain-db",type=float);p.add_argument("--no-normalize",action="store_true")
    p.add_argument("--menu-background");p.add_argument("--menu-theme",choices=["classic","blue","amber","green"])
    p.add_argument("--subtitle-file");p.add_argument("--backend",choices=["cpu","auto","gpu"]);p.add_argument("--loop",action="store_true");p.add_argument("--sync-audio",action="store_true")
    p.add_argument("--preset",choices=["fast","balanced","quality","small-rom","auto"]);p.add_argument("--audio-offset-ms",type=int);p.add_argument("--audio-filter",choices=["standard","voice","wide"]);p.add_argument("--video-palette",choices=["auto","mono","warm","cool"]);p.add_argument("--subtitle-color",choices=["white","yellow","cyan"]);p.add_argument("--subtitle-position",choices=["top","bottom"]);p.add_argument("--subtitle-lines",type=int)
    p.add_argument("--checkpoint",help="Persistent recovery directory");p.add_argument("--resume",help="Resume from job.json (positional video/output may be omitted)")
    p.add_argument("--report",help="Write technical ROM report to a JSON file")
    p.add_argument("--silent",action="store_true");p.add_argument("--compact",action="store_true")
    p.add_argument("--overwrite",action="store_true");p.add_argument("--keep-temp",action="store_true");p.add_argument("--temp")
    a=p.parse_args()
    if a.resume:
        try:a.video,a.output,a.font,opts=read_job(a.resume);a.checkpoint=str(Path(a.resume).resolve().parent)
        except (OSError,ValueError,KeyError,TypeError) as exc:p.error(str(exc))
    else:
        if not a.video or not a.output:p.error("video and output are required unless --resume is used")
        opts=Options.load(a.options)
    if a.preset:
        for key in ("trim_start","trim_end","region"):
            if getattr(a,key) is not None:setattr(opts,key,getattr(a,key))
        if a.silent:opts.audio=False
        from presets import apply_preset,recommend
        try:
            if a.preset=="auto":
                info=probe_video(a.video);_,length=trim_range(info,opts);_,opts=recommend(opts,info,length)
            else:opts=apply_preset(opts,a.preset)
        except (ValueError,OSError,RuntimeError) as exc:p.error(str(exc))
    if a.workers is not None:opts.workers=a.workers
    for key in ("profile","audio_quality","quality","trim_start","trim_end","compression","region","dither","brightness","contrast","saturation","gain_db","menu_background","menu_theme","subtitle_file","backend","audio_offset_ms","audio_filter","video_palette","subtitle_color","subtitle_position","subtitle_lines"):
        if getattr(a,key) is not None:setattr(opts,key,getattr(a,key))
    if a.loop:opts.loop=True
    if a.sync_audio:opts.sync_audio=True
    if a.no_controls:opts.playback_controls=False
    if a.no_normalize:opts.normalize=False
    if a.silent:opts.audio=False
    if a.compact:opts.compact=True
    def status(d):
        print(f"{d['percent']:5.1f}%  {d['stage']}  {d['done']:.0f}/{d['total']:.0f}",flush=True)
    try:
        if a.report and Path(a.report).suffix.lower()!=".json":raise ValueError("Report must use .json.")
        if a.report and Path(a.report).resolve() in {Path(x).resolve() for x in (a.video,a.output,a.font,opts.subtitle_file,opts.menu_background) if x}:raise ValueError("Report must have its own file path.")
        if a.report and Path(a.report).exists() and not a.overwrite:raise FileExistsError("Report already exists.")
        result=convert(a.video,a.output,a.font,opts,a.temp,a.keep_temp,on_progress=status,overwrite=a.overwrite,checkpoint=a.checkpoint)
        if a.report:save_report(a.report,result["report"])
    except (ValueError,RuntimeError,OSError) as exc:
        print(f"ERROR: {exc}",file=sys.stderr);return 1
    return 0

if __name__=="__main__":
    multiprocessing.freeze_support();raise SystemExit(main())
