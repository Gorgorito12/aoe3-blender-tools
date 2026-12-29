# SPDX-License-Identifier: GPL-3.0-or-later
"""back10.py <s|b> <0|1|d>: from 24 sides, at the game's angle and 10 degrees to each side of it, how many points show the back of a face (the game would draw nothing there), and on which part."""
import sys; w,v,*sel=sys.argv[1:]; sys.argv=['x']; import tents9 as T9, tents10 as T10; from tents10 import *
if v=='d': import damage11 as D; m=(D.stable_d if w=='s' else D.barracks_d)()
else: m={'s0':T9.stable9,'s1':T10.stable10,'b0':T9.barracks9,'b1':T10.barracks10}[w+v]()
def idmap(m,az,el,W=560,H=560,sc=22,off=.6):
    """Which part, and front or back, is nearest at each point."""
    R=DR.basis(az,el); z=np.full((H,W),-1e9); q_=np.zeros((H,W),int)
    for n,(P,U,T,k) in enumerate(m.parts):
        P=np.asarray(P,float); cut=DR.has_holes(k)
        for i,front,sy,sx,a,b,c,ok,zz in DR.raster(P@R.T,np.asarray(T),sc,W/2,H*off,W,H):
            if cut: uv=a[...,None]*U[T[i][0]]+b[...,None]*U[T[i][1]]+c[...,None]*U[T[i][2]]; ok=ok&(DR.sample(DR.tex(k),uv[...,0],uv[...,1])[...,3]>110)
            q=ok&(zz>z[sy,sx]+(-1e-3 if front else 2e-2)); z[sy,sx][q]=zz[q]; q_[sy,sx][q]=0 if front else n+1
    return q_
ex={r[4] for r in m.ropes}|{r[5] for r in m.ropes}; tot={}
for el in ((47,) if not sel else map(int,sel)):
    o=[]
    for az in range(-180,180,15):
        q=idmap(m,az,el); ids,c=np.unique(q[q>0],return_counts=True); s=0
        for i,n in zip(ids-1,c):
            if i in ex: continue
            s+=n
            if n>5: tot.setdefault(int(i),[]).append((az,el,int(n)))
        o.append((az,int(s)))
    print(w,v,'el',el,'points on a back:',o)
for i,l in sorted(tot.items(),key=lambda q:-sum(x[2] for x in q[1]))[:14]: P=m.parts[i][0]; print('   part',i,m.parts[i][3][-14:],P.min(0).round(2),P.max(0).round(2),l[:8])
