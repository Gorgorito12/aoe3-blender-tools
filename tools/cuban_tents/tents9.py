# SPDX-License-Identifier: GPL-3.0-or-later
"""tents9.py: the two Cuban tents, fourth round: tents8's, point by point, with their guy ropes. A rope is the two upper faces of a three-sided
bar (4 triangles): its third face looks at the ground and nobody sees it. Its peg is a spike of three sides with its head (4 triangles).
.ropes keeps [(name, from, to, thickness, index of its part, index of its peg, the stretch of picture)]."""
import tents8 as T8; from tents8 import *; import paint9 as P9
MAIN=.090; K=.62; KR=.48                          # thickness of a guy rope; how far out it goes for each unit down: from an eave, from a ridge
for _b in 'sb': DR.TEX['tents9_'+_b]=np.asarray(Image.open(f'{HERE}/tents9_{_b}.png'))
DR.SOFT=tuple(DR.SOFT)+('tents9_s','tents9_b')
OLDLINE=T8.line; T8.line=lambda m,a,b,slack=.10: RS.rand(2)        # the seven and five ropes of before go; the poles keep their own chance
def rope(m,a,e,name,w=MAIN):
    a,e=np.array(a,float),np.array(e,float); d=(e-a)/np.linalg.norm(e-a); s=np.cross(d,Z); s/=np.linalg.norm(s); t=np.cross(s,d); t=t if t[2]>0 else -t; s_=w*1.08; ap=t*s_*.577; l,r=-s*s_/2-t*s_*.289,s*s_/2-t*s_*.289
    q=e-d*.006/np.linalg.norm(d[:2]); P=np.array([a+l,a+ap,a+r,q+l,q+ap,q+r]); T=np.array([(0,1,4),(0,4,3),(1,2,5),(1,5,4)]); n=np.cross(P[1]-P[0],P[4]-P[0]); T=T if n@(t-s)>0 else T[:,::-1]; m.parts.append((P,np.zeros((6,2)),T,T8.TX)); i=len(m.parts)-1
    g=e-Z*e[2]; o=(e-a)*[1,1,0]; o/=np.linalg.norm(o); g=g-o*.12; peg(m,g,o); m.ropes.append([name,a,e,w,i,i+1,None])
def peg(m,g,o,h=.64,r=.105):
    """A wooden peg driven in on the slant, its head away from the tent."""
    x=np.array([-o[1],o[0],0]); top_=g+o*.205+Z*h; foot_=g-o*.42-Z*1.25; ax=(top_-foot_)/np.linalg.norm(top_-foot_); y=np.cross(ax,x); c=[top_+r*(math.cos(q)*x+math.sin(q)*y) for q in (-math.pi/2,math.pi/6,math.pi*5/6)]; k='P' if RP.rand()<.5 else 'Q'; v=RP.rand()*.5
    P=[];U=[];T=[]
    for i in range(3): P+=[c[i],c[(i+1)%3],foot_]; U+=[UV(k,.10,v),UV(k,.90,v),UV(k,.5,v+.42)]; n=np.cross(P[-2]-P[-3],P[-1]-P[-3]); out=(c[i]+c[(i+1)%3])/2-top_; T.append((3*i,3*i+1,3*i+2) if n@out>0 else (3*i,3*i+2,3*i+1))
    P+=c; U+=[UV(k,.42,v+.02),UV(k,.58,v+.02),UV(k,.5,v+.06)]; n=np.cross(c[1]-c[0],c[2]-c[0]); T.append((9,10,11) if n@ax>0 else (9,11,10)); m.parts.append((np.array(P),np.array(U)*[1,-1]+[0,1],np.array(T),T8.TX))
RP=np.random.RandomState(4)
def eave(m,name,p,o,k=K,z=.36):
    """From a pole at p, out in the direction o (its length does not count), down to a peg."""
    p=np.array(p,float); o=np.array([*o,0],float); o/=np.linalg.norm(o); rope(m,p,p+o*(p[2]-z)*k-Z*(p[2]-z),name)
DENS=20                                           # points of picture for each unit of rope
def stretch(m,bd):
    """Each rope takes its own stretch of the four bands; two ropes less than eight units apart never share one."""
    B_=P9.BAND[bd]; used=[]; order=sorted(range(len(m.ropes)),key=lambda i:-np.linalg.norm(m.ropes[i][1]-m.ropes[i][2]))
    for i in order:
        n,a,e,w,ip,_,_ = m.ropes[i]; L=np.linalg.norm(e-a); best=None
        for b,(x0,y0,x1,y1) in enumerate(B_):
            S=max(x1-x0,y1-y0); need=min(L*DENS,S)
            for off in np.arange(0,S-need+.01,6):
                near=9e9; again=0
                for b2,o2,n2,c2,r2 in used:
                    ov=min(off+need,o2+n2)-max(off,o2)
                    if b2==b and ov>1: near=min(near,min(np.linalg.norm((a+e)/2-(c2[0]+c2[1])/2),np.linalg.norm(e-c2[1]),np.linalg.norm(a-c2[0]))); again+=ov/need
                q=(-min(near,12),again,need<L*DENS*.8,off)
                if best is None or q<best[0]: best=(q,b,off,need)
        q,b,off,need=best; rev=len(used)%2; used.append((b,off,need,(a,e),i)); m.ropes[i][6]=(b,off,need,rev,-q[0]); x0,y0,x1,y1=B_[b]; H=x1-x0>y1-y0; U=[]
        for at in (0,1):
            f=(1-at if rev else at)*(need-1)+off+.5
            for v in (.02,.5,.98): U.append(((x0+f)/P9.N,(y0+v*8)/P9.N) if H else ((x0+v*8)/P9.N,(y1-f)/P9.N))
        P,_,T,k=m.parts[ip]; m.parts[ip]=(P,np.array(U)*[1,-1]+[0,1],T,k)
def finish9(m,bd):
    """The parts of before take the new picture (same places, thicker lacings)."""
    m.parts=[(P,U,T,'tents9_'+bd if k=='tents8_'+bd else k) for P,U,T,k in m.parts]; stretch(m,bd); return m
def stable9():
    m=T8.stable8(); m.ropes=[]; m.old=len(m.parts); RP.seed(4); X0,X1,Y0,Y1,Y=-4.9,4.9,2.2,7.8,5.0
    for s,n in ((-1,'left'),(1,'right')):
        eave(m,f'tall, {n} back corner, back',(s*4.96,Y1+.06,4.70),(0,1)); eave(m,f'tall, {n} back corner, side',(s*4.96,Y1+.06,4.52),(s,0)); c=(-4.96,Y0-.06) if s<0 else (4.80,Y0+.10); eave(m,f'tall, {n} front corner, side',(*c,4.52),(s,0)); eave(m,f'tall, {n} front corner, front',(*c,4.70),(s*1.04,-2.69))      # on the right its pole ends lower, under the long roof: there the corner of the walls holds them
    eave(m,'tall, back, middle pole',(0,Y1+.27,4.48),(0,1)); eave(m,'tall, left ridge end',(X0-.73,Y,8.0),(-1,0),KR); eave(m,'tall, right ridge end',(X1+.64,Y,7.95),(1,0),KR)
    S0=-9.0; eave(m,'long, right wall, middle',(4.50,-5.35,3.04),(1,0)); eave(m,'long, right wall, back',(4.50,-1.75,3.04),(1,0))
    eave(m,'long, right front corner, side',(4.66,S0-.06,3.10),(1.6,-.45)); eave(m,'long, right front corner, front',(4.66,S0-.06,2.92),(0,-1)); eave(m,'long, left front corner, side',(-1.63,S0+.05,2.95),(-1.6,-.45)); eave(m,'long, left front corner, front',(-1.63,S0+.05,2.77),(0,-1))
    for s,n in ((-1,'left'),(1,'right')): eave(m,f'long, ridge end at the mast, {n}',(2.3,S0-.55,4.50+s*.06),(s*1.5,-2.6),.72)
    return finish9(m,'s')
def barracks9():
    m=T8.barracks8(); m.parts=[(P-[0,-.7,0],U,T,k) for P,U,T,k in m.parts]; m.ropes=[]; m.old=len(m.parts); RP.seed(9); X,Y0,Y1=6.2,1.3,7.3; Y=4.3; R=9.6
    for s,n in ((-1,'left'),(1,'right')):
        eave(m,f'tall, {n} back corner, back',(s*(X+.06),Y1+.06,4.32),(0,1)); eave(m,f'tall, {n} back corner, side',(s*(X+.06),Y1+.06,4.14),(s,0)); eave(m,f'tall, {n} front corner, side',(s*(X-.10),Y0+.10,4.14),(s,0))
        for q,k in ((-1,'front'),(1,'back')): x=X+.72+.06*q if s<0 else X+.78; z=9.28 if s<0 else 8.90+.06*q; e=np.array([s*10.70,Y+q*1.10,.36]); rope(m,(s*x,Y,z),e,f'tall, {n} ridge end, {k}')
        eave(m,f'{n} wing, outer corner, side',(s*6.35,-6.50,2.24),(s,0)); eave(m,f'{n} wing, outer corner, front',(s*6.35,-6.50,2.08),(0,-1)); eave(m,f'{n} wing, outer wall, middle',(s*6.18,-2.60,2.20),(s,0)); eave(m,f'{n} wing, inner corner, front',(s*2.66,-6.50,2.08),(0,-1))
    eave(m,'tall, back, middle pole',(0,Y1+.27,4.10),(0,1)); m.parts=[(P+[0,-.7,0],U,T,k) for P,U,T,k in m.parts]
    for r in m.ropes: r[1]=r[1]+[0,-.7,0]; r[2]=r[2]+[0,-.7,0]
    return finish9(m,'b')
