"""Lossless stage RLE, delta, and packing of several logical groups into one mapper window."""
from dataclasses import dataclass,replace
from functools import lru_cache
from math import ceil
from settings import GROUP_BYTES, DPCM_BYTES, get_profile, plan_groups, rom_groups
BANK=8192
META_FONT=0x1300
META_BACKGROUND=0x1a00

@dataclass
class Placement:
    physical:int
    metadata:int
    audio:int

def pack_stage(data):
    """PackBits-style: 0..127 literal length-1; 128..255 repeated length-1."""
    if len(data)!=240:raise ValueError("Expected 240 bytes per stage.")
    out=bytearray();i=0
    def run(j):
        k=j+1
        while k<len(data) and k-j<128 and data[k]==data[j]:k+=1
        return k-j
    while i<len(data):
        n=run(i)
        if n>=3:out.extend((0x80|(n-1),data[i]));i+=n
        else:
            start=i;i+=n
            while i<len(data) and i-start<128:
                n=run(i)
                if n>=3 or i-start+n>128:break
                i+=n
            out.append(i-start-1);out.extend(data[start:i])
    return bytes(out) if len(out)<240 else data

def unpack_stage(data,compressed):
    if not compressed:return data
    i=0;out=bytearray()
    while i<len(data):
        c=data[i];i+=1;n=(c&127)+1
        if c&128:out.extend(bytes([data[i]])*n);i+=1
        else:out.extend(data[i:i+n]);i+=n
    if len(out)!=240:raise ValueError("Malformed stage.")
    return bytes(out)

class PackingCapacityError(ValueError):pass

def pack_video(video,starts,ends,opts,has_audio,check_cancel=lambda:None,measure=False):
    # Cache RLE across logical groups (bounded) without retaining frame arrays.
    encode_stage=lru_cache(maxsize=4096)(pack_stage)
    pr=get_profile(opts);physical=[];placements=[];used=0;unique_total=0;stored=0;stage_count=0;delta_count=0
    for start,end in zip(starts,ends):
        check_cancel();banks=[bytearray()];seen={};refs=[];unique=set();anchors={};relocations=[]
        for n in range(start,end):
            if (n-start)%16==0:check_cancel()
            frame=video[n*2048:(n+1)*2048];unique.add(frame)
            row=[]
            for stage in range(pr.stages):
                raw=frame[stage*256:stage*256+240]
                if opts.deduplicate and raw in seen:ref=seen[raw]
                else:
                    code=encode_stage(raw);mode=int(len(code)<240)
                    if opts.compression in ("delta","delta-plus") and stage in anchors:
                        # Delta+ evaluates up to four standalone anchors. Same bounded decoder.
                        for previous,anchor in anchors[stage]:
                            changes=bytes(x for i,(a,b) in enumerate(zip(previous,raw)) if a!=b for x in (i,b))
                            if len(changes)<=192 and 4+len(changes)<len(code):
                                bank,off,kind=anchor
                                code=bytes([bank,off&255,0xa0+(off>>8)|(0x40 if kind else 0)])+changes+b"\xff"
                                mode=2
                    if len(banks[-1])+len(code)>BANK:banks.append(bytearray())
                    ref=(len(banks)-1,len(banks[-1]),mode)
                    if mode==2:
                        relocations.append((ref[0],ref[1]));delta_count+=1
                    else:anchors[stage]=[(raw,ref)]+anchors.get(stage,[])[:3 if opts.compression=="delta-plus" else 0]
                    banks[-1].extend(code);seen[raw]=ref;stored+=len(code);stage_count+=1
                row.append(ref)
            refs.append(row)
        unique_total+=len(unique) if opts.deduplicate else end-start
        audio_banks=3 if has_audio else 0
        required=1+audio_banks+len(banks)
        if required>63:raise PackingCapacityError("Packed logical group exceeds mapper window.")
        if not physical or used+required>63:
            physical.append(None if measure else bytearray(b"\xff"*GROUP_BYTES));used=0
        if len(physical)>64:raise PackingCapacityError("Packed video exceeds 32 MiB; shorten clip or use a smaller profile.")
        pos=Placement(len(physical)-1,used,used+1)
        placements.append(pos);base=used+1+audio_banks
        if measure:
            used+=required;continue
        outer=physical[-1];meta=used*BANK
        for frame,row in enumerate(refs):
            for stage,(bank,offset,mode) in enumerate(row):
                page=meta+1024+stage*768
                outer[page+frame]=base+bank
                outer[page+256+frame]=offset&255
                outer[page+512+frame]=(0x20+(offset>>8)) if mode==2 else (0xa0+(offset>>8)) | (0x40 if mode else 0)
        for bank,offset in relocations:banks[bank][offset]+=base
        for i,bank in enumerate(banks):
            start_off=(base+i)*BANK;outer[start_off:start_off+len(bank)]=bank
        used+=required
    return physical,placements,{"unique_frames":unique_total,"video_payload":stored,"stored_stages":stage_count,"delta_stages":delta_count}

def resolve_smart(video,starts,ends,opts,has_audio,check_cancel=lambda:None):
    """Choose actual allocation, prefer Packed on tie. Delta+ only when it saves a physical ROM allocation."""
    packed=replace(opts,compression="packed")
    delta=replace(opts,compression="delta-plus")
    try:
        banks,_,_=pack_video(video,starts,ends,packed,has_audio,check_cancel,measure=True)
        size=rom_groups(len(banks),opts.compact)
    except PackingCapacityError:size=None
    if size is not None and (size==1 or not opts.compact):return packed
    try:
        banks,_,_=pack_video(video,starts,ends,delta,has_audio,check_cancel,measure=True)
        delta_size=rom_groups(len(banks),opts.compact)
    except PackingCapacityError:
        if size is not None:return packed
        raise
    return delta if size is None or delta_size<size else packed

def estimate_rom(n,opts,has_audio):
    starts,ends,_=plan_groups(n,opts)
    if opts.compression=="legacy":
        size=rom_groups(len(starts),opts.compact)*GROUP_BYTES+16
        return size,size,len(starts)
    def physical_count(worst):
        count=1;used=0
        for a,b in zip(starts,ends):
            needed=1+(3 if has_audio else 0)+(ceil((b-a)*get_profile(opts).stages/34) if worst else 1)
            if used+needed>63:count+=1;used=0
            used+=needed
        return count
    lo,hi=physical_count(False),physical_count(True)
    if lo>64:raise ValueError("Even minimum packing exceeds 32 MiB.")
    return rom_groups(lo,opts.compact)*GROUP_BYTES+16, (rom_groups(hi,opts.compact)*GROUP_BYTES+16 if hi<=64 else None),len(starts)
