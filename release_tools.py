"""Release workflow: snapshots, local history, and safe disk/path preflight."""
from pathlib import Path
from dataclasses import dataclass,asdict,replace
from copy import deepcopy
from datetime import datetime,timezone
import math,os,shutil,tempfile,json
from settings import Options,Scene,validate_options,get_profile,source_audio_rate,plan_groups,DPCM_BYTES,VERSION
from checkpoint import atomic_json

def data_dir():
    # Portable edition keeps app settings beside the EXE only when explicitly enabled.
    from converter import app_dir
    root=app_dir()
    if (root/"portable.flag").is_file():return root/"data"
    return Path(os.environ.get("APPDATA",Path.home()/".config"))/"NESVideoConverter"

def same_path(a,b):
    a,b=Path(a),Path(b)
    if a.resolve()==b.resolve():return True
    try:return a.samefile(b)
    except OSError:return False

def protected_output(output,inputs):
    output=Path(output)
    if output.suffix.lower()!=".nes":raise ValueError("Output filename must end in .nes.")
    if any(same_path(output,x) for x in inputs if x):raise ValueError("Output overlaps a source or asset file.")

@dataclass
class JobSpec:
    source:Path
    output:Path
    options:Options
    font:Path
    temp:str|None=None
    keep:bool=False
    recover:bool=True
    checkpoint:Path|None=None

    @classmethod
    def snapshot(cls,source,output,opts,font,temp=None,keep=False,recover=True,checkpoint=None):
        if not str(source).strip() or not str(output).strip():raise ValueError("Choose an input video and output ROM.")
        o=validate_options(deepcopy(opts))
        for k in ("subtitle_file","menu_background"):
            if getattr(o,k):setattr(o,k,str(Path(getattr(o,k)).resolve()))
        src,out,f=map(lambda v:Path(v).resolve(),(source,output,font))
        if not src.is_file():raise ValueError("Choose a valid input video.")
        if not f.is_file() or f.stat().st_size!=1536:raise ValueError("Font must be 1536 bytes.")
        protected_output(out,[src,f,o.subtitle_file,o.menu_background])
        return cls(src,out,o,f,str(Path(temp).resolve()) if temp else None,keep,recover,Path(checkpoint).resolve() if checkpoint else None)

def validate_queue(jobs):
    if not jobs:raise ValueError("Add at least one job.")
    inputs=[x for j in jobs for x in (j.source,j.font,j.options.subtitle_file,j.options.menu_background) if x]
    outputs=[]
    for j in jobs:
        if not j.source.is_file():raise ValueError(f"Missing source: {j.source}")
        if not j.font.is_file():raise ValueError(f"Missing font: {j.font}")
        validate_options(j.options)
        protected_output(j.output,inputs)
        if any(same_path(j.output,p) or str(j.output).casefold()==str(p).casefold() for p in outputs):
            raise ValueError("Duplicate queue output. Choose distinct ROM names.")
        outputs.append(j.output)

def parent_existing(path):
    p=Path(path).resolve()
    while not p.exists():p=p.parent
    return p if p.is_dir() else p.parent

def check_space(temp_dir,output_dir,temp_bytes,output_bytes,usage=shutil.disk_usage):
    """Aggregate estimates on shared volumes; do not count existing output as free."""
    requests={}
    for path,bytes_needed in ((temp_dir,temp_bytes),(output_dir,output_bytes)):
        root=parent_existing(path);device=root.stat().st_dev
        if device not in requests:requests[device]=[root,0]
        requests[device][1]+=int(bytes_needed)
    for root,need in requests.values():
        free=usage(root).free
        if free<need:
            raise OSError(f"Not enough free disk space on {root}: need about {need/1024**2:.1f} MiB, available {free/1024**2:.1f} MiB.")
    return [(str(root),need,usage(root).free) for root,need in requests.values()]

def space_plan(opts,duration,has_audio):
    """Conservative known-duration working bytes (incl. 16 MiB reserve)."""
    if duration<=0:return 0
    p=get_profile(opts);n=max(1,math.ceil(duration*p.fps)+1)
    audio=math.ceil(duration*source_audio_rate(opts))*2 + 128*(DPCM_BYTES+4096) if has_audio else 0
    return n*(p.rgb_bytes+2048)+audio+16*1024**2

def read_json(path,default):
    try:return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError):return default

def load_profiles(root=None):
    data=read_json((Path(root) if root else data_dir())/"profiles.json",{})
    return data if isinstance(data,dict) else {}

def save_profile(name,opts,root=None):
    name=name.strip()
    if not 1<=len(name)<=64:raise ValueError("Profile name must contain 1–64 characters.")
    data=load_profiles(root)
    o=validate_options(deepcopy(opts))
    for k in ("subtitle_file","menu_background"):
        if getattr(o,k):setattr(o,k,str(Path(getattr(o,k)).resolve()))
    data[name]=asdict(o);atomic_json((Path(root) if root else data_dir())/"profiles.json",data)

def get_profile_saved(name,root=None):
    data=dict(load_profiles(root)[name]);data["scenes"]=[Scene(**s) for s in data.get("scenes",[])]
    return validate_options(Options(**data))

def delete_profile(name,root=None):
    data=load_profiles(root);data.pop(name,None);atomic_json((Path(root) if root else data_dir())/"profiles.json",data)

def history(root=None):
    data=read_json((Path(root) if root else data_dir())/"history.json",[])
    return data if isinstance(data,list) else []

def record_history(job,status,report=None,error="",root=None):
    data=history(root)
    row={"date":datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),"version":VERSION,"source":str(job.source),"output":str(job.output),"status":status,"profile":job.options.profile,"compression":(report or {}).get("storage",job.options.compression),"bytes":(report or {}).get("file_bytes"),"sha256":(report or {}).get("sha256"),"error":str(error)[:1000]}
    data.insert(0,row);atomic_json((Path(root) if root else data_dir())/"history.json",data[:200])
    return row
