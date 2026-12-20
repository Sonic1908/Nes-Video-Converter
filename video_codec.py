"""1.0 NES color/tile encoder; shared by CLI and GUI."""
import numpy as np
from settings import PROFILES,get_profile,Options,max_frames,time_seconds
from subtitles import load_srt,cue_text,overlay,subtitle_palette
from acceleration import resolve_backend,palette_distances
from itertools import combinations
from collections import OrderedDict

FRAME_BYTES = 128 * 96 * 3
WIDTH, HEIGHT = 128, 96

_RGB_PAL = np.array([int(c, 16) for c in """
626262 001fb2 2404c8 5200b2 730076 800024 730b00 522800 244400 005700 005c00 005324 003c76 000000 000000 000000
ababab 0d57ff 4b30ff 8a13ff bc08d6 d21269 c72e00 9d5400 607b00 209800 00a300 009942 007db4 000000 000000 000000
ffffff 53aeff 9085ff d365ff ff57ff ff5dcf ff7757 fa9e00 bdc700 7ae700 43f611 26ef7e 2cd5f6 4e4e4e 000000 000000
ffffff b6e1ff ced1ff e9c3ff ffc0ff ffc4e5 ffcece ffe1b6 e6f09b ccf99b b8f9b8 a9f9d3 a9edf6 b8b8b8 000000 000000
""".split()], dtype=np.uint32)
_RGB_PAL = np.stack([(_RGB_PAL >> 16) & 255, (_RGB_PAL >> 8) & 255, _RGB_PAL & 255], axis=-1).astype(np.int32)
_VALID = np.array([i for i in range(64) if i % 16 <= 12 or i in (15, 45, 61)])
_BASE_PAL = [
    (15, 0, 16, 32), (15, 1, 17, 33), (15, 6, 23, 54), (15, 7, 39, 55),
    (15, 5, 21, 54), (15, 9, 25, 41), (15, 12, 28, 44), (15, 2, 18, 35),
    (15, 6, 7, 55), (15, 16, 39, 55), (15, 21, 37, 32), (15, 17, 44, 32),
    (15, 9, 42, 32), (15, 0, 16, 55), (15, 1, 6, 55), (15, 6, 17, 32),
]
_LUT_BITS = np.array([bin(i).count("1") for i in range(256)], dtype=np.int64)


def _popcount_u64(arr: np.ndarray) -> np.ndarray:
    if hasattr(np, "bitwise_count"):
        return np.bitwise_count(arr)
    return _LUT_BITS[arr.view(np.uint8).reshape(arr.shape + (8,))].sum(axis=-1)


def adjust_rgb(a,opts):
    if opts is None or (opts.brightness==0 and opts.contrast==1 and opts.saturation==1):return a
    rgb=a.astype(np.float32);gray=rgb@np.array([.299,.587,.114],np.float32)
    rgb=gray[:,:,None]+(rgb-gray[:,:,None])*opts.saturation
    rgb=(rgb-127.5)*opts.contrast+127.5+opts.brightness*2.55
    return np.clip(rgb,0,255).astype(np.uint8)

def _encode_rgb_frame(a_u8: np.ndarray, profile=None, quality="balanced",opts=None,subtitle=""):
    pr=profile or PROFILES["classic"]
    h,w=pr.height,pr.width
    if a_u8.shape!=(h,w,3):raise ValueError("Input frame size does not match profile.")
    bh,bw=h//16,w//16
    nt=pr.rows*pr.cols
    blocks_n=bh*bw
    a,reserved = overlay(adjust_rgb(a_u8,opts),subtitle,pr,opts)
    top=getattr(opts,"subtitle_position","bottom")=="top"
    reserved_blocks=slice(0,bw) if top else slice(blocks_n-bw,blocks_n)
    reserved_tiles=slice(0,2*pr.cols) if top else slice(nt-2*pr.cols,nt)
    style=getattr(opts,"video_palette","auto")
    valid=_VALID if style=="auto" else np.array({
        "mono":[15,0,16,32,45,61],
        "warm":[15,0,16,32,5,6,7,8,21,22,23,24,37,38,39,40,53,54,55,56],
        "cool":[15,0,16,32,1,2,3,9,10,11,12,17,18,19,25,26,27,28,33,34,35,41,42,43,44,49,50,51,57,58,59,60]
    }[style])
    allowed=set(valid.tolist())
    fallback=[x for x in valid if x!=15]
    a=a.astype(np.int32)
    blocks = a.reshape(bh,16,bw,16,3).transpose(0,2,1,3,4).reshape(blocks_n,256,3)
    d = palette_distances(blocks,_RGB_PAL,resolve_backend(opts.backend) if opts else "cpu")
    near = valid[d[:, :, valid].argmin(-1)]
    cands = {p for p in _BASE_PAL if set(p)<=allowed}
    if not cands:cands.add((15,*fallback[:3]))
    for r in (near if quality!="fast" else []):
        cnt = np.bincount(r, minlength=64)
        top = [int(x) for x in np.argsort(cnt)[::-1] if x != 15 and cnt[x] > 0][:3]
        while len(top) < 3:
            top.append(next(x for x in fallback if x not in top))
        cands.add((15, *top))
        if quality=="enhanced":
            extra=[int(x) for x in np.argsort(cnt)[::-1] if x!=15 and cnt[x]>0][:4]
            if len(extra)==4:
                for choice in combinations(extra,3):cands.add((15,*choice))
    pal = np.array(sorted(cands), dtype=np.uint8)
    err = np.stack([d[:, :, p].min(-1).sum(-1) for p in pal], axis=1)
    best = np.full(blocks_n, 1e30)
    choices = []
    for _ in range(4):
        k = int(np.argmin(np.minimum(best[:, None], err).sum(0)))
        choices.append(k)
        best = np.minimum(best, err[:, k])
    if quality=="enhanced":
        # Coordinate descent across selected palette candidates.
        for i in range(4):
            others=[c for j,c in enumerate(choices) if j!=i]
            other=err[:,others].min(1)
            choices[i]=int(np.minimum(other[:,None],err).sum(0).argmin())
    p = pal[choices]
    if reserved:
        p[3]=subtitle_palette(opts)
        assign=np.stack([d[:,:,q].min(-1).sum(-1) for q in p],axis=1).argmin(1)
        assign[reserved_blocks]=3
    else:assign = err[:, choices].argmin(1)
    idx = np.empty((blocks_n,256),np.uint8)
    attrs = np.zeros(64, np.uint8)
    dither=None
    if opts is not None and opts.dither:
        bayer=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]],np.float32)
        offset=np.tile((bayer-7.5)/7.5,(4,4)).reshape(256,1)*(opts.dither*.70)
        dither=np.clip(blocks+offset[None,:,:],0,255)
    for k, choice in enumerate(assign):
        if dither is None or (reserved and k in range(*reserved_blocks.indices(blocks_n))):idx[k] = d[k][:, p[choice]].argmin(-1)
        else:idx[k]=((dither[k,:,None,:]-_RGB_PAL[p[choice]][None,:,:])**2).sum(-1).argmin(-1)
        gx = pr.x//2 + k % bw
        gy = pr.y//2 + k // bw
        attrs[(gy // 2) * 8 + gx // 2] |= int(choice) << ((gy % 2) * 4 + (gx % 2) * 2)
    idx = idx.reshape(bh,bw,16,16).transpose(0,2,1,3).reshape(h,w)
    tiles = idx.reshape(pr.rows,8,pr.cols,8).transpose(0,2,1,3).reshape(nt,8,8)
    enc = np.concatenate([
        np.packbits(tiles & 1, axis=2).reshape(nt,8),
        np.packbits((tiles >> 1) & 1, axis=2).reshape(nt,8),
    ], axis=1)
    uni, which, inv, cnt = np.unique(enc, axis=0, return_index=True, return_inverse=True, return_counts=True)
    u = len(uni)
    if u <= pr.tiles:
        selected = np.arange(u)
        tilemap = inv
    else:
        masks = np.stack([
            np.packbits((tiles == c).reshape(nt,64), axis=1).copy().view(np.uint64).ravel()
            for c in range(4)
        ])
        tp = assign.reshape(bh,bw).repeat(2, axis=0).repeat(2, axis=1).ravel()
        cdist = ((_RGB_PAL[p][:, :, None, :] - _RGB_PAL[p][:, None, :, :]) ** 2).sum(-1).astype(np.int32)
        costs = np.zeros((nt,u), dtype=np.int64)
        for c in range(4):
            for j in range(4):
                if c == j:
                    continue
                w = cdist[tp, c, j]
                overlap = _popcount_u64(masks[c, :, None] & masks[j, which][None, :])
                costs += overlap * w[:, None]
        # Preserve subtitle glyph tiles exactly even under the normal tile budget.
        forced=np.unique(inv[reserved_tiles]).tolist() if reserved else []
        selected=forced or [int(cnt.argmax())]
        if len(selected)>pr.tiles:raise ValueError("Subtitle tile budget exceeded.")
        best_c=costs[:,selected].min(1)
        for _ in range(pr.tiles-len(selected)):
            if quality=="enhanced":sel=int(np.minimum(best_c[:,None],costs).sum(0).argmin())
            else:
                pos = int(np.argmax(best_c * np.sqrt(cnt[inv])))
                sel = int(inv[pos])
            selected.append(sel)
            best_c = np.minimum(best_c, costs[:, sel])
        selected = np.array(selected)
        tilemap = costs[:, selected].argmin(1)
        if reserved:
            for pos in range(*reserved_tiles.indices(nt)):tilemap[pos]=int(np.where(selected==inv[pos])[0][0])
    pattern = uni[selected].tobytes().ljust(pr.tiles*16,b"\0")
    nam = tilemap.astype(np.uint8).tobytes()
    cut=(pr.stages-2)*240
    mapcut=pr.first_rows*pr.cols
    segments=[pattern[k*240:(k+1)*240] for k in range(pr.stages-2)]
    segments.extend([pattern[cut:]+nam[:mapcut],nam[mapcut:]+attrs.tobytes()+p.tobytes()])
    assert all(len(segment)<=240 for segment in segments)
    buf=b"".join(segment.ljust(256,b"\0") for segment in segments).ljust(2048,b"\0")
    return buf,u

def decode_frame(buf: bytes,profile=None):
    """Decode the exact tile, color and attribute data for a selected profile."""
    pr=profile or PROFILES["classic"]
    if len(buf)!=2048:raise ValueError("Encoded frame must be 2048 bytes")
    mid=(pr.stages-2)*256
    last=(pr.stages-1)*256
    mapcut=pr.first_rows*pr.cols
    remainder=(pr.rows-pr.first_rows)*pr.cols
    pattern=b"".join(buf[k*256:k*256+240] for k in range(pr.stages-2))+buf[mid:mid+pr.tail]
    tilemap=np.frombuffer(buf[mid+pr.tail:mid+pr.tail+mapcut]+buf[last:last+remainder],dtype=np.uint8).reshape(pr.rows,pr.cols)
    attrs=np.frombuffer(buf[last+remainder:last+remainder+64],dtype=np.uint8)
    palettes=np.frombuffer(buf[last+remainder+64:last+remainder+80],dtype=np.uint8).reshape(4,4)
    tiles=np.frombuffer(pattern,dtype=np.uint8).reshape(pr.tiles,16)
    lo=np.unpackbits(tiles[:,:8,None],axis=2);hi=np.unpackbits(tiles[:,8:,None],axis=2)
    pixels=lo|(hi<<1)
    ys,xs=np.indices((pr.rows,pr.cols))
    gx,gy=pr.x//2+xs//2,pr.y//2+ys//2
    choice=(attrs[(gy//2)*8+gx//2] >> ((gy%2)*4+(gx%2)*2))&3
    colors=palettes[choice[:,:,None,None],pixels[tilemap]]
    return _RGB_PAL[colors].transpose(0,2,1,3,4).reshape(pr.height,pr.width,3).astype(np.uint8)

# Map the file once per process rather than once per frame.
_WORKER_FRAMES=None
_WORKER_PROFILE=None
_WORKER_QUALITY="balanced"
_WORKER_OPTS=None
_WORKER_CACHE=OrderedDict()
_WORKER_CUES=[]

def _init_worker(path,profile,quality,opts=None):
    global _WORKER_FRAMES,_WORKER_PROFILE,_WORKER_QUALITY,_WORKER_OPTS,_WORKER_CUES
    _WORKER_PROFILE=profile;_WORKER_QUALITY=quality;_WORKER_OPTS=opts
    _WORKER_CACHE.clear()
    _WORKER_CUES=load_srt(opts.subtitle_file) if opts and opts.subtitle_file else []
    _WORKER_FRAMES=np.memmap(path,np.uint8,"r").reshape(-1,profile.height,profile.width,3)

def _cached_encode(a,profile,quality,cache,opts=None,subtitle=""):
    key=(a.tobytes(),subtitle)
    if key in cache:
        cache.move_to_end(key);return cache[key]
    result=_encode_rgb_frame(a,profile,quality,opts,subtitle)
    cache[key]=result
    if len(cache)>8:cache.popitem(last=False)
    return result

def _encode_index(i):
    return _cached_encode(_WORKER_FRAMES[i],_WORKER_PROFILE,_WORKER_QUALITY,_WORKER_CACHE,_WORKER_OPTS, cue_text(_WORKER_CUES,float(time_seconds(_WORKER_OPTS.trim_start))+i/_WORKER_PROFILE.fps) if _WORKER_CUES else "")

def encode_video(path, output, workers="auto", progress=None, check_cancel=None, opts=None,resume=False,checkpoint=None):
    import multiprocessing as mp
    from pathlib import Path
    from settings import choose_workers
    opts=opts or Options();pr=get_profile(opts);frame_bytes=pr.rgb_bytes
    progress=progress or (lambda *a:None)
    check_cancel=check_cancel or (lambda:None)
    size=Path(path).stat().st_size
    if not size or size%frame_bytes or size//frame_bytes>max_frames(opts):
        raise ValueError("Invalid frame count/size.")
    total=size//frame_bytes
    backend=resolve_backend(opts.backend)
    count=1 if backend=="gpu" else choose_workers(workers,total)
    # Python stdin/notebook cannot be re-imported by spawn; avoid a respawn loop.
    import sys,os
    main_file=getattr(sys.modules.get("__main__"),"__file__",None)
    if not getattr(sys,"frozen",False) and (not main_file or not Path(main_file).is_file()):count=1
    if os.name=="nt":count=min(count,61)
    opts=__import__("dataclasses").replace(opts,backend=backend)
    output=Path(output)
    start=min(total,output.stat().st_size//2048) if resume and output.is_file() else 0
    sum_unique=0
    cues=load_srt(opts.subtitle_file) if opts.subtitle_file else []
    offset=float(time_seconds(opts.trim_start))
    with open(output,"r+b" if start else "wb") as f:
        f.truncate(start*2048);f.seek(start*2048)
        if start:progress(start,total)
        def commit(i):
            if checkpoint and (i%16==0 or i==total):
                f.flush();__import__("os").fsync(f.fileno());checkpoint(i)
        try:
            if count==1:
                # Do not retain a mapping on Windows, where cleanup requires closing it.
                frames=np.memmap(str(path),np.uint8,"r").reshape(-1,pr.height,pr.width,3)
                cache=OrderedDict()
                try:
                    for i in range(start+1,total+1):
                        frame=frames[i-1]
                        check_cancel()
                        b,u=_cached_encode(frame,pr,opts.quality,cache,opts,cue_text(cues,offset+(i-1)/pr.fps))
                        f.write(b);sum_unique+=u;commit(i);progress(i,total)
                finally:
                    del frames
            else:
                from concurrent.futures import ProcessPoolExecutor, TimeoutError
                from collections import deque
                # Bounded in-flight results and explicit failure if a child exits.
                # Unlike Pool.imap, BrokenProcessPool is surfaced rather than waiting
                # indefinitely for a missing result from a crashed child.
                executor=ProcessPoolExecutor(max_workers=count,mp_context=mp.get_context("spawn"),initializer=_init_worker,initargs=(str(path),pr,opts.quality,opts))
                pending=deque();next_index=start
                try:
                    while next_index<total and len(pending)<2*count:
                        pending.append(executor.submit(_encode_index,next_index));next_index+=1
                    i=start
                    while pending:
                        check_cancel()
                        try:b,u=pending[0].result(timeout=.15)
                        except TimeoutError:
                            if pending[0].done():b,u=pending[0].result()
                            else:continue
                        pending.popleft()
                        f.write(b);sum_unique+=u;i+=1;commit(i);progress(i,total)
                        if next_index<total:
                            pending.append(executor.submit(_encode_index,next_index));next_index+=1
                finally:executor.shutdown(wait=True,cancel_futures=True)
        finally:
            if checkpoint:
                f.flush();__import__("os").fsync(f.fileno());checkpoint(f.tell()//2048)
    return {"frames":total,"workers":count,"avg_unique":sum_unique/max(1,total-start),"resumed_frames":start,"backend":backend}
