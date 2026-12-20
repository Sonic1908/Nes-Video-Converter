"""Offline structural verification, tool discovery and explicit release checks."""
from pathlib import Path
import os,shutil,hashlib,json,re,urllib.request
from settings import VERSION,GROUP_BYTES
RELEASES="https://github.com/Sonic1908/Nes-Video-Converter/releases"
API="https://api.github.com/repos/Sonic1908/Nes-Video-Converter/releases/latest"
def find_program(name,roots=()):
    names=[name+".exe",name] if os.name=="nt" else [name,name.lower()]
    for root in roots:
        for n in names:
            path=Path(root)/n
            if path.is_file():return str(path.resolve())
    for n in names:
        found=shutil.which(n)
        if found:return found
    if os.name=="nt":
        for env in ("LOCALAPPDATA","ProgramFiles","ProgramFiles(x86)","USERPROFILE"):
            base=os.getenv(env)
            if not base:continue
            for folder in (name,name.lower(),"ffmpeg/bin","Programs/Mesen","scoop/shims","scoop/apps/ffmpeg/current/bin"):
                for n in names:
                    p=Path(base)/folder/n
                    if p.is_file():return str(p.resolve())
    return None

def verify_rom(path):
    p=Path(path);data=p.read_bytes()
    if len(data)<16 or data[:4]!=b"NES\x1a":raise ValueError("Invalid NES header.")
    h=data[:16];mapper=(h[6]>>4)|(h[7]&240)|((h[8]&15)<<8)
    if h[7]&12!=8 or mapper!=268 or h[5]!=0 or h[6]&4:raise ValueError("Expected NES 2.0 mapper 268, CHR RAM, no trainer.")
    size=(h[4]|((h[9]&15)<<8))*16384
    if len(data)!=size+16 or size%GROUP_BYTES:raise ValueError("PRG length does not match header.")
    count=size//GROUP_BYTES
    if count<1 or count>64 or count&(count-1):raise ValueError("Unexpected mapper bank count.")
    fixed=data[16+63*8192:16+GROUP_BYTES]
    if any(data[16+i*GROUP_BYTES+63*8192:16+(i+1)*GROUP_BYTES]!=fixed for i in range(count)):
        raise ValueError("Fixed player bank differs between mapper windows.")
    vectors=[int.from_bytes(fixed[i:i+2],"little") for i in (8186,8188,8190)]
    if not all(0xe000<=v<0xfffa for v in vectors):raise ValueError("Invalid 6502 vectors.")
    return {"mapper":mapper,"format":"NES 2.0","bank_count":count,"bytes":len(data),"region":"pal" if h[12]&3==1 else "ntsc","vectors":vectors,"sha256":hashlib.sha256(data).hexdigest(),"verification":"Structure only; play in Mesen to verify timing and sound."}

def _version(tag):
    m=re.fullmatch(r"v?(\d+\.\d+(?:\.\d+)?)",tag)
    if not m:raise ValueError("Release tag is not a stable numeric version.")
    result=list(map(int,m[1].split(".")))
    return tuple((result+[0]*3)[:3])

def check_release():
    req=urllib.request.Request(API,headers={"Accept":"application/vnd.github+json","User-Agent":"NESVideoConverter/"+VERSION})
    with urllib.request.urlopen(req,timeout=8) as response:
        data=json.loads(response.read(512*1024))
    tag=data["tag_name"]
    return tag,_version(tag)>_version(VERSION)
