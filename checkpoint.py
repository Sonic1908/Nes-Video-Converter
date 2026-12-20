"""Crash-tolerant JSON checkpoint + frame-boundary recovery. No arbitrary pickle."""
from pathlib import Path
from dataclasses import asdict
import hashlib,json,os,tempfile
from settings import Options,Scene,VERSION,validate_options

def identity(path):
    p=Path(path).resolve();s=p.stat()
    return {"path":str(p),"size":s.st_size,"mtime_ns":s.st_mtime_ns}

def atomic_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".manifest-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(data,f,indent=2,ensure_ascii=False);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)

def signature(source,output,font,opts):
    from dataclasses import replace
    opts=replace(opts,subtitle_file=str(Path(opts.subtitle_file).resolve()) if opts.subtitle_file else "",menu_background=str(Path(opts.menu_background).resolve()) if opts.menu_background else "")
    return {"version":VERSION,"source":identity(source),"output":str(Path(output).resolve()),"font":identity(font),
            "subtitle":identity(opts.subtitle_file) if opts.subtitle_file else None,
            "background":identity(opts.menu_background) if opts.menu_background else None,
            "options":asdict(opts)}

def default_job(source,output,font,opts,root=None):
    # Per configuration, so selecting changed settings starts a separate job.
    data=signature(source,output,font,opts)
    digest=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()[:16]
    from release_tools import data_dir
    folder=Path(root) if root else data_dir()/"recovery"
    return folder/f"nesv10-{digest}"

class Job:
    def __init__(self,folder,source,output,font,opts):
        self.folder=Path(folder).resolve()
        self.manifest=self.folder/"job.json"
        expect=signature(source,output,font,opts)
        if self.manifest.is_file():
            self.data=json.loads(self.manifest.read_text(encoding="utf-8"))
            if self.data.get("format")!="NESVideoConverter-recovery" or self.data.get("signature")!=expect:
                raise ValueError("Recovery settings/source changed. Start a new checkpoint; existing data was preserved.")
        else:
            if self.folder.exists() and any(self.folder.iterdir()):
                raise ValueError("Recovery folder is not empty and has no matching manifest.")
            self.folder.mkdir(parents=True,exist_ok=True)
            self.data={"format":"NESVideoConverter-recovery","signature":expect,"stages":{},"frames":0}
            self.save()
        self.lock=self.folder/"job.lock"
        # Exclusive process lock. Process death releases OS locks (unlike a lockfile sentinel).
        self.handle=open(self.lock,"a+b")
        try:
            if os.name=="nt":
                import msvcrt
                self.handle.seek(0);self.handle.write(b"0");self.handle.flush();self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.handle.close();raise RuntimeError("This recovery job is running in another process.")
        self.data=json.loads(self.manifest.read_text(encoding="utf-8"))
        if self.data.get("signature")!=expect:
            self.handle.close();raise ValueError("Recovery identity changed.")
    def save(self):atomic_json(self.manifest,self.data)
    def valid(self,stage,files):
        entry=self.data["stages"].get(stage)
        return entry is not None and all(p.is_file() and p.stat().st_size==entry.get(p.name) for p in files)
    def mark(self,stage,files):
        for p in files:
            with p.open("r+b") as f:os.fsync(f.fileno())
        self.data["stages"][stage]={p.name:p.stat().st_size for p in files};self.save()
    def mark_frames(self,count):
        self.data["frames"]=int(count);self.save()
    def close(self):self.handle.close()

def read_job(manifest):
    data=json.loads(Path(manifest).read_text(encoding="utf-8"))
    if data.get("format")!="NESVideoConverter-recovery":raise ValueError("Not a NES Video Converter recovery job.")
    sig=data["signature"]
    if sig["version"]!=VERSION:raise ValueError("Recovery job was created by another version.")
    o=dict(sig["options"]);o["scenes"]=[Scene(**s) for s in o.get("scenes",[])]
    return sig["source"]["path"],sig["output"],sig["font"]["path"],validate_options(Options(**o))
