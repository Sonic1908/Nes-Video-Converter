"""Optional CuPy distance accelerator; CPU remains the portable baseline."""
import numpy as np
from functools import lru_cache

@lru_cache(maxsize=1)
def available_gpu():
    try:
        import cupy as cp
        if cp.cuda.runtime.getDeviceCount()<1:return False
        cp.asnumpy(cp.zeros(1,dtype=cp.int32))
        return True
    except Exception:return False

def resolve_backend(request):
    if request=="cpu":return "cpu"
    if available_gpu():return "gpu"
    if request=="gpu":raise RuntimeError("GPU requested but CuPy/CUDA is unavailable. Install a compatible CuPy package or choose CPU.")
    return "cpu"

def palette_distances(blocks,palette,backend="cpu"):
    if backend=="gpu":
        import cupy as cp
        a,b=cp.asarray(blocks),cp.asarray(palette)
        d=cp.zeros((*a.shape[:2],len(palette)),dtype=cp.int32)
        for i in range(3):
            delta=a[:,:,None,i]-b[None,None,:,i]
            d+=delta*delta
        return cp.asnumpy(d)
    # Squared Euclidean distance via integer dot products. Exact for 8-bit RGB;
    # one full output tensor instead of the previous delta and square tensors.
    a=np.asarray(blocks,dtype=np.int32);b=np.asarray(palette,dtype=np.int32)
    d=a@b.T;d*=-2
    d+=(a*a).sum(-1,dtype=np.int32)[:,:,None]
    d+=(b*b).sum(-1,dtype=np.int32)
    return d
