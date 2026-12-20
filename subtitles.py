"""Minimal SRT parser and 8x8 NES glyph overlay. Timings are in source seconds."""
from dataclasses import dataclass
from pathlib import Path
from bisect import bisect_right
import re,unicodedata,textwrap
import numpy as np

@dataclass(frozen=True)
class Cue:
    start:float
    end:float
    text:str

def _timestamp(t):
    h,m,s,ms=map(int,re.split(r"[:,.]",t))
    if m>=60 or s>=60:raise ValueError("Invalid SRT timestamp.")
    return h*3600+m*60+s+ms/1000

def load_srt(path):
    text=Path(path).read_text(encoding="utf-8-sig",errors="strict")
    pattern=r"(?m)^(\d{1,2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[,.]\d{3})[^\r\n]*\r?\n"
    cues=[]
    for block in re.split(r"\n\s*\n",text.replace("\r\n","\n").strip()):
        if not block.strip():continue
        m=re.search(pattern,block)
        if not m:raise ValueError("Invalid SRT cue: expected HH:MM:SS,mmm --> HH:MM:SS,mmm.")
        start,end=map(_timestamp,m.groups())
        if end<=start:raise ValueError("SRT cue end must follow start.")
        line=re.sub(r"<[^>]*>","",block[m.end():])
        line=" ".join(line.split())
        line=unicodedata.normalize("NFKD",line).encode("ascii","ignore").decode()
        if line:cues.append(Cue(start,end,line))
    return sorted(cues,key=lambda c:(c.start,c.end))

def cue_text(cues,seconds):
    # SRT sometimes includes overlaps. Prefer the most recent active cue.
    for c in reversed(cues[:bisect_right(cues,seconds,key=lambda c:c.start)]):
        if seconds<c.end:return c.text
    return ""

def subtitle_palette(opts=None):
    color={"white":32,"yellow":40,"cyan":44}[getattr(opts,"subtitle_color","white")]
    return [15,color,0,16]

def wrap_subtitle(text,profile,opts=None):
    if not text:return []
    width=profile.width//8
    lines=textwrap.wrap(text,width=width,break_long_words=True,break_on_hyphens=False)
    count=1 if profile.tiles<=24 else getattr(opts,"subtitle_lines",2)
    if len(lines)>count:
        lines=lines[:count];lines[-1]=lines[-1][:max(0,width-3)].rstrip()+"..."
    return lines

_FONT=None
def overlay(rgb,text,profile,opts=None):
    """Return RGB image and number of reserved bottom rows (pixels)."""
    global _FONT
    lines=wrap_subtitle(text,profile,opts)
    if not lines:return rgb,0
    if _FONT is None:
        _FONT=np.frombuffer(Path(__file__).with_name("font.bin").read_bytes(),np.uint8).reshape(96,16)
    out=rgb.copy()
    # NES attribute palettes are 16x16; reserve a complete row of attribute blocks.
    from video_codec import _RGB_PAL
    top=getattr(opts,"subtitle_position","bottom")=="top"
    base=0 if top else profile.height-16
    out[base:base+16]=0
    y=base if len(lines)==2 or top else base+8
    foreground=_RGB_PAL[subtitle_palette(opts)[1]].astype(np.uint8)
    for line in lines:
        start=((profile.width//8-len(line))//2)*8
        for j,c in enumerate(line):
            index=ord(c)-32
            if not 0<=index<96:index=ord("?")-32
            bits=np.unpackbits(_FONT[index,:8,None],axis=1).astype(np.uint8)
            out[y:y+8,start+j*8:start+(j+1)*8]=bits[:,:,None]*foreground
        y+=8
    return out,16
