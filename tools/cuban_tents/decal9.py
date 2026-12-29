# SPDX-License-Identifier: GPL-3.0-or-later
"""decal9.py: the grounds of the third round with a small mark of turned earth at each peg that falls well inside the picture."""
from decal7 import *; import tents9 as T9
def marks(src,d,pegs,out,rs):
    A=np.asarray(Image.open(src)).astype(float); n=N2; yy,xx=np.mgrid[:n,:n].astype(float); X=d['cx']-d['hx']+(xx+.5)/n*2*d['hx']; Y=d['cy']+d['hy']-(yy+.5)/n*2*d['hy']; al=A[...,3]/255; rgb=A[...,:3]; E=np.median(rgb[al>.9],axis=0); put=0; left=[]
    for x,y,name in pegs:
        fit=min(x-(d['cx']-d['hx']),d['cx']+d['hx']-x,y-(d['cy']-d['hy']),d['cy']+d['hy']-y)
        if fit<.75: left.append(name); continue
        put+=1; w=noise(rs,n,n,3.2)*.16+rs.randn(n,n)*.05; r=np.hypot((X-x)*(.9+.2*rs.rand()),(Y-y)*(.9+.2*rs.rand())); m=np.clip((.46+w-r)/.20,0,1)*.93; hole=np.exp(-(r/.15)**2)*.55; rim=np.exp(-((r-.30)/.09)**2)*.22
        c=E*(.84+w*1.1+rim-hole)[...,None]; k=m*(1-al*.35); t=np.maximum(al,k); rgb=np.where((t>0)[...,None],(rgb*(al*(1-k))[...,None]+c*k[...,None])/np.maximum(al*(1-k)+k,1e-4)[...,None],rgb); al=t
    o=np.dstack([np.clip(rgb,0,255),np.round(al*15)*17]).round().astype(np.uint8); e=np.concatenate([o[0,:,3],o[-1,:,3],o[:,0,3],o[:,-1,3]]); print(out,'marks',put,'| pegs too near the edge:',left,'| alpha at the edge',e.max(),'| points changed %.1f%%'%(100*(np.abs(o.astype(float)-A).max(-1)>0).mean())); Image.fromarray(o).save(out)
if __name__=='__main__':
    for f,s,d,o,k in ((T9.stable9,'stable_ground7.png',STABLE,'stable_ground9.png',3),(T9.barracks9,'barracks_ground7.png',BARRACKS,'barracks_ground9.png',8)): m=f(); marks(s,d,[(*(r[2]-(r[2]-r[1])*[1,1,0]/np.linalg.norm((r[2]-r[1])[:2])*.12)[:2],r[0]) for r in m.ropes if r[2][2]<1],o,np.random.RandomState(k))
