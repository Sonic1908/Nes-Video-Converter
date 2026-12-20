"""DMC mono encoder. Each mapper bank contains five 4081-byte DMC chunks."""
from pathlib import Path
import json
import numpy as np
from scipy.signal import butter, sosfiltfilt, sosfilt
from settings import DPCM_BYTES, Options, get_profile, dmc_settings, playback_fps

DMC_RATE = 1789773 / 142

def encode_audio(raw_file, output, starts, progress=None, check_cancel=None, opts=None):
    opts=opts or Options(); profile=get_profile(opts); index,rate,pre=dmc_settings(opts)
    progress=progress or (lambda *a:None)
    check_cancel=check_cancel or (lambda:None)
    raw=np.fromfile(raw_file,dtype="<i2").astype(np.float64)/32768 if raw_file else np.zeros(0)
    if raw.size:
        band={"standard":(100,2800),"voice":(150,3200),"wide":(55,4200)}[opts.audio_filter]
        sos=butter(2,band,btype="bandpass",fs=rate,output="sos")
        try:raw=sosfiltfilt(sos,raw)
        except ValueError:raw=sosfilt(sos,raw)
        peak=max(.03,float(np.quantile(np.abs(raw),.995))) if opts.normalize else 1.0
        raw*=10**(opts.gain_db/20)
        raw=np.tanh(raw/peak*1.4)*37+64
    bits=DPCM_BYTES*8
    levels=[]
    with open(output,"wb") as f:
        for g,frame in enumerate(starts):
            check_cancel()
            # Aligned pre-roll matches the profile bank switch lead;
            # direct seek skips the pre-roll and restores its DAC level.
            start=round(frame/playback_fps(opts)*rate)-(pre*8 if g else 0)
            if start<0:x=np.concatenate((np.full(-start,64.0),raw[:max(0,start+bits)]))
            else:x=raw[start:start+bits]
            data=bytearray(DPCM_BYTES)
            d=64;seek=64
            for i in range(bits):
                if i%16384==0:check_cancel()
                target=x[i] if i<len(x) else 64
                if target>=d:
                    if d<=125:d+=2
                    data[i//8]|=1<<(i&7)
                elif d>=2:d-=2
                if i==pre*8-1 and g:seek=d
            f.write(data);levels.append(seek)
            progress(g+1,len(starts))
    Path(str(output)+".dac").write_bytes(bytes(levels))
    Path(str(output)+".meta.json").write_text(json.dumps({"starts":list(starts),"preroll_bits":pre*8,"fps":profile.fps,"dmc_index":index,"region":opts.region,"sync_audio":opts.sync_audio}),encoding="utf-8")
    return len(levels)

def dac_states(data, offsets):
    """DAC value before each requested byte; DMC bits are LSB first."""
    d=64;out={};cursor=0
    for offset in sorted(set(offsets)):
        for byte in data[cursor:offset]:
            for bit in range(8):d=min(126,d+2) if byte&(1<<bit) else max(0,d-2)
        out[offset]=d;cursor=offset
    return out

def resume_table(data,group,count,opts):
    """Four fixed 256-byte arrays for local frame resume in PRG bank 59."""
    _,rate,pre=dmc_settings(opts);fps=playback_fps(opts)
    rows=[];offsets=[]
    for i in range(count):
        byte=(round(i/fps*rate)//8)+(pre if group else 0)
        chunk=min(4,byte//4081);offset=min(4032,((byte-chunk*4081)//64)*64)
        offset=max(0,offset)
        rows.append((chunk,(chunk&1)*64+offset//64,255-offset//16))
        offsets.append(chunk*4081+offset)
    states=dac_states(data,offsets)
    return b"".join(bytes([r[j] for r in rows]).ljust(256,b"\0") for j in range(3))+bytes([states[o] for o in offsets]).ljust(256,b"\x40")

def decode_dmc(data, num_samples=None, dac=64):
    """Approximate decoded mono PCM for preview (not analog emulation)."""
    n=min(len(data)*8,num_samples or len(data)*8);out=np.empty(n,dtype="<i2")
    for i in range(n):
        dac=min(126,dac+2) if (data[i//8]>>(i&7))&1 else max(0,dac-2)
        out[i]=(dac-64)*480
    return out
