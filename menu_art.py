"""Convert an optional original image to 32 extra NES CHR tiles and a nametable."""
import numpy as np
from pathlib import Path
THEMES={"classic":(15,32,0,16),"blue":(15,33,1,17),"amber":(15,55,7,39),"green":(15,42,9,25)}
def make_background(path):
    from PIL import Image
    with Image.open(Path(path)) as im:
        img=im.convert("L").resize((256,240),Image.Resampling.LANCZOS)
        # 0=black, 2=dark, 3=mid, 1=light/text color.
        lum=np.asarray(img,dtype=np.int16)
    codes=np.array([0,2,3,1],np.uint8)[np.minimum(lum//64,3)]
    tiles=codes.reshape(30,8,32,8).transpose(0,2,1,3).reshape(960,64)
    unique,inv,counts=np.unique(tiles,axis=0,return_inverse=True,return_counts=True)
    selected=np.argsort(-counts,kind="stable")[:32]
    # Match in luminance space, not arbitrary palette indices.
    lookup=np.array([0,3,1,2],np.int16);target=lookup[tiles];candidates=lookup[unique[selected]]
    near=((target[:,None,:]-candidates[None,:,:])**2).sum(-1).argmin(1)
    pattern=unique[selected].reshape(-1,8,8)
    chrdata=np.concatenate((np.packbits(pattern&1,axis=2).reshape(-1,8),np.packbits(pattern>>1,axis=2).reshape(-1,8)),axis=1).tobytes().ljust(512,b"\0")
    nam=(near+96).astype(np.uint8).tobytes()+bytes(64)
    return nam+chrdata
