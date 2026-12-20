"""Version 1.0 shared settings and bank/scene planning."""
from dataclasses import dataclass, field, asdict, replace
import json, math, os, re
from pathlib import Path
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

VERSION = "1.0"
FPS = 12
WIDTH, HEIGHT = 128, 96
FRAME_BYTES = WIDTH * HEIGHT * 3
ENCODED_BYTES = 2048
GROUP_FRAMES = 144
MAX_GROUPS = 64
MAX_FRAMES = MAX_GROUPS * GROUP_FRAMES
SAMPLE_RATE = 12604
GROUP_BYTES = 512 * 1024
DPCM_BYTES = 5 * 4081

@dataclass(frozen=True)
class Profile:
    width: int
    height: int
    fps: int
    stages: int
    tiles: int
    first_rows: int
    x: int
    y: int
    @property
    def rows(self): return self.height//8
    @property
    def cols(self): return self.width//8
    @property
    def tail(self): return self.tiles*16-(self.stages-2)*240
    @property
    def rgb_bytes(self): return self.width*self.height*3

PROFILES={
    "classic":Profile(128,96,12,5,56,4,8,8),
    "smooth":Profile(128,96,15,4,40,5,8,8),
    "wide":Profile(160,112,12,5,48,9,6,8),
    "turbo":Profile(128,96,20,3,24,6,8,8)
}
DMC_PROFILES={"economy":(9,160), "standard":(10,142), "high":(12,106)}
def get_profile(opts=None):
    p=PROFILES[getattr(opts,"profile","classic")]
    return replace(p,fps=10) if getattr(opts,"region","ntsc")=="pal" else p

def playback_fps(opts=None):
    pr=get_profile(opts)
    if not getattr(opts,"sync_audio",False):return float(pr.fps)
    return (50.00698 if getattr(opts,"region","ntsc")=="pal" else 60.09881)/pr.stages

def source_audio_rate(opts=None):
    return dmc_settings(opts)[1]*get_profile(opts).fps/playback_fps(opts)

def dmc_settings(opts=None):
    index,divider=DMC_PROFILES[getattr(opts,"audio_quality","standard")]
    if getattr(opts,"region","ntsc")=="pal":
        divider={9:148,10:132,12:98}[index];rate=1662607/divider
    else:rate=1789773/divider
    # DMC starts must be aligned to 64-byte addresses.
    preroll=64*max(1,round(rate/playback_fps(opts)/8/64))
    return index,rate,preroll

def group_frames(opts):
    p=get_profile(opts)
    _,rate,pre=dmc_settings(opts)
    capacity=240 if opts.compression!="legacy" else 236
    return min(p.fps*12,capacity,int((DPCM_BYTES*8-pre*8)/rate*playback_fps(opts))) if opts.audio else min(p.fps*12,capacity)

def logical_limit(opts):
    return 128 if opts.compression!="legacy" else MAX_GROUPS

def max_frames(opts):
    return group_frames(opts)*logical_limit(opts)

def max_duration(opts):
    return max_frames(opts)/get_profile(opts).fps

@dataclass(frozen=True)
class Scene:
    time: str
    name: str

@dataclass
class Options:
    workers: str = "auto"
    audio: bool = True
    aspect: str = "stretch"
    start_menu: bool = True
    end_menu: bool = True
    title: str = ""
    start_label: str = "START"
    replay_label: str = "PLAY AGAIN?"
    scenes: list[Scene] = field(default_factory=list)
    compact: bool = False
    profile: str = "classic"
    audio_quality: str = "standard"
    quality: str = "balanced"
    deduplicate: bool = True
    playback_controls: bool = True
    trim_start: str = "0"
    trim_end: str = ""
    compression: str = "legacy"
    region: str = "ntsc"
    dither: int = 0
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0
    gain_db: float = 0.0
    normalize: bool = True
    menu_background: str = ""
    menu_theme: str = "classic"
    subtitle_file: str = ""
    backend: str = "cpu"
    loop: bool = False
    sync_audio: bool = False
    menu_title_row: int = 8
    menu_button_row: int = 12
    menu_button_col: int = 0
    menu_gap: int = 3
    menu_scene_row: int = 5
    scene_label: str = "SCENE SELECTION"
    menu_cursor: str = ">"
    menu_palette: str = ""
    video_palette: str = "auto"
    subtitle_color: str = "white"
    subtitle_position: str = "bottom"
    subtitle_lines: int = 2
    audio_offset_ms: int = 0
    audio_filter: str = "standard"

    @classmethod
    def load(cls, path):
        if path is None:
            return cls()
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        d["scenes"] = [Scene(**s) for s in d.get("scenes", [])]
        return cls(**d)

    def save(self, path):
        Path(path).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

def text_ok(value, max_chars, label, empty=False):
    if not isinstance(value, str) or (not empty and not value.strip()):
        raise ValueError(f"{label} cannot be empty.")
    if len(value) > max_chars or any(not 32 <= ord(c) <= 126 for c in value):
        raise ValueError(f"{label}: max {max_chars} printable ASCII characters.")

def time_seconds(value):
    try:
        parts = str(value).strip().split(":")
        if not 1 <= len(parts) <= 3:
            raise ValueError
        values = [Decimal(x) for x in parts]
        if not all(v.is_finite() and v >= 0 for v in values):
            raise ValueError
        if len(values) > 1 and (any(v != v.to_integral_value() for v in values[:-1]) or values[-1] >= 60):
            raise ValueError
        if len(values) == 3 and values[1] >= 60:
            raise ValueError
        result = sum(v * 60 ** i for i,v in enumerate(reversed(values)))
        if result > Decimal(86400):
            raise ValueError
        return result
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError(f"Invalid timestamp: {value!r}. Use seconds or MM:SS[.sss].") from None

def scene_frame(value, fps=FPS):
    return int((time_seconds(value) * fps).to_integral_value(rounding=ROUND_HALF_UP))

def display_time(frame,fps=FPS):
    seconds = frame // fps
    return f"{seconds//60}:{seconds%60:02d}" + (f".{round((frame%fps)*1000/fps):03d}" if frame % fps else "")

def validate_options(opts):
    if opts.profile not in PROFILES:raise ValueError("Unknown playback profile.")
    if opts.audio_quality not in DMC_PROFILES:raise ValueError("Unknown audio quality.")
    if opts.quality not in ("fast","balanced","enhanced"):raise ValueError("Unknown color quality.")
    if opts.compression not in ("legacy","packed","delta","delta-plus","smart"):raise ValueError("Unknown storage mode.")
    if opts.region not in ("ntsc","pal"):raise ValueError("Unknown TV region.")
    if opts.region=="pal" and opts.profile not in ("classic","wide"):raise ValueError("PAL currently supports Classic and Wide only.")
    if opts.profile=="turbo" and opts.compression=="legacy":raise ValueError("Turbo requires packed storage.")
    if opts.backend not in ("cpu","auto","gpu"):raise ValueError("Unknown graphics backend.")
    if opts.subtitle_file and not Path(opts.subtitle_file).is_file():raise ValueError("Subtitle file not found.")
    if opts.menu_theme not in ("classic","blue","amber","green"):raise ValueError("Unknown menu theme.")
    for key,lo,hi in (("dither",0,100),("brightness",-100,100),("contrast",.25,2),("saturation",0,2),("gain_db",-30,12)):
        try:v=float(getattr(opts,key))
        except (ValueError,TypeError):raise ValueError(f"Invalid {key}.") from None
        if not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f"{key} must be between {lo} and {hi}.")
        setattr(opts,key,int(v) if key=="dither" else v)
    for key,lo,hi in (("menu_title_row",1,28),("menu_button_row",1,28),("menu_button_col",0,30),("menu_gap",1,12),("menu_scene_row",1,10),("subtitle_lines",1,2),("audio_offset_ms",-2000,2000)):
        try:
            value=float(getattr(opts,key))
            if not value.is_integer() or not lo<=value<=hi:raise ValueError
            setattr(opts,key,int(value))
        except (TypeError,ValueError,OverflowError):raise ValueError(f"Invalid {key}: {lo}–{hi}.") from None
    if opts.menu_button_col==1:raise ValueError("Menu button column must be 0 (auto) or 2–30.")
    if opts.audio_filter not in ("standard","voice","wide"):raise ValueError("Unknown audio filter.")
    if opts.video_palette not in ("auto","mono","warm","cool"):raise ValueError("Unknown video palette.")
    if opts.subtitle_color not in ("white","yellow","cyan"):raise ValueError("Unknown subtitle color.")
    if opts.subtitle_position not in ("top","bottom"):raise ValueError("Unknown subtitle position.")
    text_ok(opts.menu_cursor,1,"Menu cursor")
    text_ok(opts.scene_label,24,"Scene selector label")
    start=time_seconds(opts.trim_start)
    if opts.trim_end and time_seconds(opts.trim_end)<=start:raise ValueError("Trim end must be after trim start.")
    text_ok(opts.title, 28, "Title", True)
    text_ok(opts.start_label, 24, "Start label")
    text_ok(opts.replay_label, 24, "Replay label")
    if opts.aspect not in ("stretch", "fit", "crop"):
        raise ValueError("Invalid aspect mode.")
    if len(opts.scenes) > 9:
        raise ValueError("At most 9 scenes are supported.")
    if opts.scenes and not (opts.start_menu or (opts.end_menu and not opts.loop) or opts.playback_controls):
        raise ValueError("Enable at least one menu to use scenes.")
    last = -1
    for scene in opts.scenes:
        text_ok(scene.name, 27, "Scene name")
        f = scene_frame(scene.time,get_profile(opts).fps)
        if f <= last:
            raise ValueError("Scenes must have distinct timestamps in increasing order.")
        last = f
    from menu_layout import menu_pages,palette_for
    palette_for(opts);menu_pages(opts)
    return opts

def plan_groups(n, opts):
    validate_options(opts)
    if not 1 <= n <= max_frames(opts):
        raise ValueError(f"Video must contain 1–{max_frames(opts)} frames (duration limit {max_duration(opts):.1f}s for this profile).")
    chapter_frames = [scene_frame(s.time,get_profile(opts).fps) for s in opts.scenes]
    if any(f >= n for f in chapter_frames):
        raise ValueError("Scene timestamp is outside the video.")
    cuts = sorted(set([0, n, *chapter_frames]))
    starts = [f for a,b in zip(cuts,cuts[1:]) for f in range(a,b,group_frames(opts))]
    if len(starts)>logical_limit(opts):
        raise ValueError(f"Scenes require {len(starts)} logical groups but this mode supports {logical_limit(opts)}. Shorten video or reduce scene points.")
    return starts, starts[1:] + [n], [starts.index(f) for f in chapter_frames]

def rom_groups(used, compact):
    if not 1 <= used <= MAX_GROUPS:
        raise ValueError("Invalid bank count.")
    return 1 << (used - 1).bit_length() if compact else MAX_GROUPS

def memory_info():
    """Return physical total and currently available RAM in bytes, if known."""
    try:
        import psutil
        m=psutil.virtual_memory()
        return m.total, m.available
    except (ImportError, OSError):
        pass
    try:
        if os.name=="nt":
            import ctypes
            from ctypes import wintypes
            class Mem(ctypes.Structure):
                _fields_=[("length",wintypes.DWORD),("load",wintypes.DWORD)]+[(n,ctypes.c_ulonglong) for n in ("total","available","page","avpage","virtual","avvirtual","extended")]
            m=Mem();m.length=ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return m.total,m.available
        if Path("/proc/meminfo").exists():
            fields={line.split(":")[0]:int(line.split()[1])*1024 for line in Path("/proc/meminfo").read_text().splitlines() if len(line.split())>=3 and line.split()[2]=="kB"}
            return fields.get("MemTotal"),fields.get("MemAvailable")
        total=os.sysconf("SC_PAGE_SIZE")*os.sysconf("SC_PHYS_PAGES")
        av=os.sysconf("SC_PAGE_SIZE")*os.sysconf("SC_AVPHYS_PAGES")
        return total,av
    except (OSError, ValueError, AttributeError, KeyError):
        pass
    return None,None

def choose_workers(request="auto", total_frames=None, cpu=None, memory=None):
    cpu=max(1, cpu or (getattr(os,"process_cpu_count",os.cpu_count)() or 1))
    total,av=memory if memory is not None else memory_info()
    gib=1024**3
    if str(request).lower()=="auto":
        # Conservative RAM-based policy, also based on free RAM and logical CPUs.
        if total is None: tier=2
        elif total<5*gib: tier=2
        elif total<10*gib: tier=4
        elif total<20*gib: tier=8
        elif total<40*gib: tier=12
        else: tier=16
        available_cap=max(1,int((av-1.25*gib)//(0.5*gib))) if av is not None else tier
        count=min(cpu,tier,available_cap)
    else:
        try: count=int(request)
        except (TypeError,ValueError): raise ValueError("Workers must be auto or a positive integer.") from None
        if not 1<=count<=cpu: raise ValueError(f"Workers must be 1–{cpu}.")
    return min(count,total_frames) if total_frames else count
