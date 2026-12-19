import numpy as np, sys
from pathlib import Path
from multiprocessing import Pool
W,H=128,96
src=sys.argv[1];dst=sys.argv[2]
rgb=np.array([int(c,16) for c in """
626262 001fb2 2404c8 5200b2 730076 800024 730b00 522800 244400 005700 005c00 005324 003c76 000000 000000 000000
ababab 0d57ff 4b30ff 8a13ff bc08d6 d21269 c72e00 9d5400 607b00 209800 00a300 009942 007db4 000000 000000 000000
ffffff 53aeff 9085ff d365ff ff57ff ff5dcf ff7757 fa9e00 bdc700 7ae700 43f611 26ef7e 2cd5f6 4e4e4e 000000 000000
ffffff b6e1ff ced1ff e9c3ff ffc0ff ffc4e5 ffcece ffe1b6 e6f09b ccf99b b8f9b8 a9f9d3 a9edf6 b8b8b8 000000 000000
""".split()],dtype=np.uint32)
rgb=np.stack([(rgb>>16)&255,(rgb>>8)&255,rgb&255],axis=-1).astype(np.int32)
valid=np.array([i for i in range(64) if i%16<=12 or i in (15,45,61)])
base=[(15,0,16,32),(15,1,17,33),(15,6,23,54),(15,7,39,55),(15,5,21,54),(15,9,25,41),(15,12,28,44),(15,2,18,35),(15,6,7,55),(15,16,39,55),(15,21,37,32),(15,17,44,32),(15,9,42,32),(15,0,16,55),(15,1,6,55),(15,6,17,32)]
frames=np.memmap(src,np.uint8,'r').reshape(-1,H,W,3)
def encode(i):
 a=frames[i].astype(np.int32)
 blocks=a.reshape(6,16,8,16,3).transpose(0,2,1,3,4).reshape(48,256,3)
 d=((blocks[:,:,None,:]-rgb[None,None,:,:])**2).sum(-1)
 near=valid[d[:,:,valid].argmin(-1)]
 cands=set(base)
 for r in near:
  cnt=np.bincount(r,minlength=64); top=[int(x) for x in np.argsort(cnt)[::-1] if x!=15 and cnt[x]>0][:3]
  while len(top)<3:top.append(next(x for x in (0,16,32,33) if x not in top))
  cands.add((15,*top))
 pal=np.array(sorted(cands),dtype=np.uint8)
 err=np.stack([d[:,:,p].min(-1).sum(-1) for p in pal],axis=1)
 best=np.full(48,1e30);choices=[]
 for _ in range(4):
  k=int(np.argmin(np.minimum(best[:,None],err).sum(0)));choices.append(k);best=np.minimum(best,err[:,k])
 p=pal[choices]; assign=err[:,choices].argmin(1)
 idx=np.empty((48,256),np.uint8);attrs=np.zeros(64,np.uint8)
 for k,choice in enumerate(assign):
  idx[k]=d[k][:,p[choice]].argmin(-1)
  gx=4+k%8;gy=4+k//8
  attrs[(gy//2)*8+gx//2]|=int(choice)<<((gy%2)*4+(gx%2)*2)
 idx=idx.reshape(6,8,16,16).transpose(0,2,1,3).reshape(H,W)
 tiles=idx.reshape(12,8,16,8).transpose(0,2,1,3).reshape(192,8,8)
 enc=np.concatenate([np.packbits(tiles&1,axis=2).reshape(192,8),np.packbits((tiles>>1)&1,axis=2).reshape(192,8)],axis=1)
 uni,which,inv,cnt=np.unique(enc,axis=0,return_index=True,return_inverse=True,return_counts=True)
 U=len(uni)
 if U<=56:
  selected=np.arange(U);tilemap=inv
 else:
  # Match each 8x8 tile against all candidate patterns, weighted by the actual palette's RGB errors.
  masks=np.stack([np.packbits((tiles==c).reshape(192,64),axis=1).copy().view(np.uint64).ravel() for c in range(4)])
  tp=assign.reshape(6,8).repeat(2,axis=0).repeat(2,axis=1).ravel()
  cdist=((rgb[p][:,:,None,:]-rgb[p][:,None,:,:])**2).sum(-1).astype(np.int32)
  costs=np.zeros((192,U),dtype=np.int64)
  for c in range(4):
   for j in range(4):
    if c==j:continue
    w=cdist[tp,c,j]
    overlap=np.bitwise_count(masks[c,:,None]&masks[j,which][None,:])
    costs+=overlap*w[:,None]
  selected=[int(cnt.argmax())]
  best=costs[:,selected[0]].copy()
  for _ in range(55):
   # farthest weighted by duplicate occurrences, then refine by greedy batch gain occasionally
   pos=int(np.argmax(best*np.sqrt(cnt[inv])))
   sel=int(inv[pos]);selected.append(sel);best=np.minimum(best,costs[:,sel])
  selected=np.array(selected)
  tilemap=costs[:,selected].argmin(1)
 pattern=uni[selected].tobytes().ljust(896,b'\0')
 nam=tilemap.astype(np.uint8).tobytes()
 buf=b''.join(pattern[k*240:(k+1)*240]+bytes(16) for k in range(3))
 buf+=pattern[720:]+nam[:64]+bytes(16)
 buf+=nam[64:]+attrs.tobytes()+p.tobytes()+bytes(48)
 buf+=bytes(768)
 assert len(buf)==2048
 return buf,U
if __name__=='__main__':
 total=0
 with Pool(8) as pool,open(dst,'wb') as out:
  for i,(b,u) in enumerate(pool.imap(encode,range(len(frames)),chunksize=12),1):
   out.write(b);total+=u
   if i%600==0: print(i,'/',len(frames),'unique avg',round(total/i),flush=True)
 print('done',len(frames),'avg unique',total/len(frames),flush=True)
