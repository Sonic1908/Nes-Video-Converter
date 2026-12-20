"""Portable project files and safe batch output planning."""
from dataclasses import asdict
from pathlib import Path
import json
from settings import Options, Scene, validate_options

PATH_KEYS=("input","output","font","temp","mesen")
def save_project(path, opts, paths):
    data={"format":"NESVideoConverter-project","version":1,"options":asdict(validate_options(opts)),
          "paths":{k:str(paths.get(k,"")) for k in PATH_KEYS},
          "keep_temp":bool(paths.get("keep_temp",False))}
    Path(path).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf-8")

def load_project(path):
    data=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data,dict) or data.get("format")!="NESVideoConverter-project" or data.get("version")!=1:
        raise ValueError("Unsupported project file.")
    try:
        o=dict(data["options"]);o["scenes"]=[Scene(**s) for s in o.get("scenes",[])]
        opts=validate_options(Options(**o))
        paths={k:v for k,v in data.get("paths",{}).items() if k in PATH_KEYS and isinstance(v,str)}
        paths["keep_temp"]=data.get("keep_temp") is True
        return opts,paths
    except (KeyError,TypeError,AttributeError) as exc:raise ValueError("Invalid project data.") from exc

def plan_batch(inputs, directory):
    root=Path(directory).resolve()
    if root.exists() and not root.is_dir():raise ValueError("Select an output folder.")
    jobs=[];seen=set();sources={Path(p).resolve() for p in inputs}
    for p in inputs:
        src=Path(p).resolve()
        if not src.is_file():raise ValueError(f"Missing source: {src.name}")
        dest=root/(src.stem+".nes")
        key=str(dest).casefold()
        if key in seen:raise ValueError(f"Duplicate output name: {dest.name}. Rename source files first.")
        if dest.resolve() in sources:raise ValueError("Output overlaps a source file.")
        seen.add(key);jobs.append((src,dest))
    if not jobs:raise ValueError("Choose at least one input.")
    return jobs
