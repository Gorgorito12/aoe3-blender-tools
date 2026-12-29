# SPDX-License-Identifier: GPL-3.0-or-later
"""stages11.py: the building stages of the two tents (con1..con3) and what falls when they die, out of tents10's own parts, so nothing jumps
when a stage gives way to the next. con(bd,n) -> model; death(bd) -> groups of parts with their bones, and the clip."""
import damage11 as D11; from damage11 import *
import tents8 as T8
LOW={'s':('LE','LW','WL','GL','I'),'b':('LO','LI','LF','LN','RO','RI','RF','RN','WL','WR','Wl','Wr','gl','gr')}
YT={'s':2.12,'b':.35}                                  # from here on it is the tall block
def tag(m,bd):
    """What each part is: (kind, block). kinds: cloth trim post stick rail rope peg prop."""
    ro={r[4]:r for r in m.ropes}; pg={r[5]:r for r in m.ropes}; o=[]
    for i,(P,U,T,k) in enumerate(m.parts):
        c=P.mean(0); ext=np.ptp(P,axis=0)
        if i in ro or i in pg: r=(ro.get(i) or pg.get(i)); o.append(('rope' if i in ro else 'peg','tall' if r[0].startswith('tall') else 'low')); continue
        if k!=f'tents10_{bd}': o.append(('mast' if ext[2]>6 else 'prop','tall' if c[1]>YT[bd] else 'low')); continue
        w=where(bd,U)
        if w in 'PQ' and len(w)==1:
            if ext[2]>1.0 and max(ext[:2])<.7: o.append(('post','tall' if c[1]>YT[bd]-.45 else 'low'))
            elif max(ext[:2])<.45 and ext[2]<.45: o.append(('post','tall' if c[1]>YT[bd]-.45 else 'low'))            # its cap
            else: o.append(('stick' if P[:,2].min()>2.6 else 'rail','tall' if c[1]>YT[bd] else 'low'))
        elif w=='T': o.append(('trim','low' if low_(P,bd) else 'tall'))
        else: o.append(('cloth','low' if w in LOW[bd] else 'tall'))
    return o
def both(p): P,U,T,k=p; return (P,U,np.r_[T,T[:,::-1]],k)
def roll(m,bd,a,b,r,reg,u=(0,1),seed=0):
    """A rolled canvas on the ground, from a to b, tied twice."""
    rs=np.random.RandomState(seed); a,b=(np.array([*q,r*.86],float) for q in (a,b)); d=(b-a)/np.linalg.norm(b-a); s=np.cross(d,Z); n=7; R=[]; V=[]; tx=f'tents10_{bd}'
    for j,t in enumerate((0,.24,.76,1)):
        q=.93 if j in(1,2) else 1.0; R.append([a+(b-a)*t+(math.cos(x)*s*1.12+math.sin(x)*Z*.90)*r*q*(1+.06*(rs.rand()-.5)) for x in np.linspace(-math.pi*.35,math.pi*1.35,n)]); V.append([UV(reg,u[0]+(u[1]-u[0])*t,.12+.76*i/(n-1)) for i in range(n)])
    T8.begin(bd); T8.TX=tx; net(m,R,V); P,U,T,k=m.parts[-1]; nn=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); ax=a+((P[T].mean(1)-a)@d)[:,None]*d; f=((P[T].mean(1)-ax)*nn).sum(1)<0; T=np.where(f[:,None],T[:,::-1],T); m.parts[-1]=(P,U,T,k)
    for e,rg,sg in ((a,R[0],-1),(b,R[-1],1)):                  # its ends: the turns of the cloth
        P=np.array([e+Z*r*.05]+rg); U=np.array([UV(reg,.45,.5)]+[UV(reg,.45+.05*math.cos(x),.5+.07*math.sin(x)) for x in np.linspace(0,6,n)])*[1,-1]+[0,1]; T=np.array([(0,i+1,i+2) for i in range(n-1)]+[(0,n,1)]); nn=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); T=np.where((nn@d*sg<0)[:,None],T[:,::-1],T); m.parts.append((P,U,T,tx))
    B_=P9.BAND[bd]; x0,y0,x1,y1=B_[0]
    for t in (.24,.76):
        c=a+(b-a)*t; q=[c+(math.cos(x)*s*1.12+math.sin(x)*Z*.90)*r*1.0 for x in np.linspace(-.15,math.pi+.15,6)]; P=[];U=[];T=[]
        for i,p in enumerate(q): P+=[p-d*.055,p+d*.055]; U+=[((x0+20+i*9)/512,1-(y0+.5)/512),((x0+20+i*9)/512,1-(y0+7.5)/512)]; T+=[(2*i-2,2*i,2*i-1),(2*i,2*i+1,2*i-1)] if i else []
        P,U,T=np.array(P),np.array(U),np.array(T); nn=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); f=((P[T].mean(1)-c)*nn).sum(1)<0; m.parts.append((P,U,np.where(f[:,None],T[:,::-1],T),tx))
def stick(m,bd,a,b,r,k='P'): m.parts.append(D11.bar(bd,a,b,r,k))
def frame(m,bd,block):
    """The poles the cloth will hang from: they stay hidden under it afterwards."""
    if bd=='s':
        if block=='tall':
            X0,X1,Y0,Y1,Y=-4.96,4.96,2.14,7.86,5.0; stick(m,bd,(X0-.75,Y,8.0),(X1+.70,Y,7.98),.11)
            for y in (Y0,Y1): stick(m,bd,(X0-.15,y,4.62),(X1+.15,y,4.60),.09,'Q')
            for x in (X0,X1): stick(m,bd,(x,Y0-.1,4.50),(x,Y1+.1,4.52),.09)
        else:
            stick(m,bd,(2.3,-9.2,4.18),(2.3,2.1,4.05),.09); stick(m,bd,(4.62,-9.2,3.02),(4.62,2.1,3.02),.08,'Q'); stick(m,bd,(-.02,-9.2,3.34),(-.02,2.1,3.34),.08,'Q'); stick(m,bd,(-1.63,-9.2,2.98),(-1.63,1.9,2.98),.08)
            for y in (-8.95,-1.75): stick(m,bd,(2.3,y,-.02),(2.3,y,4.1),.10)
    else:
        if block=='tall':
            X,Y0,Y1,Y=6.26,.54,6.66,3.6; stick(m,bd,(-X-.6,Y,9.26),(X+.45,Y,9.24),.12); stick(m,bd,(0,-1.7,9.10),(0,Y,9.18),.11,'Q')
            for y in (Y0,Y1): stick(m,bd,(-X-.15,y,4.22),(X+.15,y,4.24),.09,'Q')
            for x in (-X,X): stick(m,bd,(x,Y0-.1,4.10),(x,Y1+.1,4.12),.09)
        else: wing_frame(m,bd,-1); wing_frame(m,bd,1)
def wing_frame(m,bd,s):
    cy=-5.75; stick(m,bd,(s*4.9,cy,3.92),(s*4.9,.5,3.62),.09); stick(m,bd,(s*2.75,cy,3.92),(s*4.9,cy,3.92),.08,'Q'); stick(m,bd,(s*6.33,-7.2,2.16),(s*6.33,.4,2.16),.08); stick(m,bd,(s*2.7,-7.18,2.14),(s*6.35,-7.18,2.14),.08,'Q')
    for y in (cy,.35): stick(m,bd,(s*4.9,y,-.02),(s*4.9,y,3.85),.10,'Q')
    stick(m,bd,(s*2.75,cy,-.02),(s*2.75,cy,3.85),.09)
def con(bd,n):
    m0=(T10.stable10 if bd=='s' else T10.barracks10)(); K_=tag(m0,bd); m=T8.Model(); keep=[]; I=lambda *a:[i for i,q in enumerate(K_) if q in a]; reg=lambda i:where(bd,m0.parts[i][1])
    keep+=I(('post','tall')); keep=[i for i in keep if i not in range(*(lambda r:(r.start,r.stop))(m0.storei))]
    if n>=2: keep+=I(('post','low'),('mast','low'),('mast','tall'))
    if n==2:
        back=('TB','WB') if bd=='s' else ('MB','WB'); keep+=[i for i in I(('cloth','tall')) if reg(i) in back]; keep+=[r[q] for r in m0.ropes if 'back' in r[0] and r[0].startswith('tall') for q in (4,5)]+[r[q] for r in m0.ropes if r[0].startswith('tall') and 'ridge' in r[0] for q in (4,5)]
        ty=m0.parts; keep+=[i for i in I(('trim','tall')) if ty[i][0][:,1].min()>(7.5 if bd=='s' else 6.4)]
    if n==3:
        keep+=I(('cloth','tall'),('trim','tall'),('rope','tall'),('peg','tall'),('stick','tall'),('peg','low'))
        if bd=='s': keep+=I(('rail','low'),('rail','tall'))      # the low block is still bare poles: the game's scaffold stands where its cloth will be
    for i in sorted(set(keep)):
        p=m0.parts[i]; k,b=K_[i]; closed_=n==3 and b=='tall'; m.parts.append(both(p) if k in('cloth','trim') and not closed_ else p)
    if n==2: frame(m,bd,'tall'); frame(m,bd,'low')
    if n==3: frame(m,bd,'low')
    S=bd=='s'
    if n==1:
        for j,(a,b) in enumerate((((-3.4,-3.2),(2.6,-3.5)),((-3.0,-3.75),(3.2,-4.05)),((-3.6,-4.3),(1.8,-4.55)),((-2.2,-3.45),(3.0,-3.85))) if S else (((-3.2,-2.2),(3.4,-2.5)),((-3.6,-2.75),(2.4,-3.0)),((-2.8,-3.3),(3.0,-3.4)),((-2.4,-2.5),(3.3,-2.85)))): z=.12+(.22 if j==3 else 0); stick(m,bd,(*a,z),(*b,z),.12-.01*j,'PQPQ'[j])
        roll(m,bd,(-2.9,3.3) if S else (-3.6,1.9),(1.6,3.6) if S else (.6,2.2),.52,'WB',seed=1); roll(m,bd,(-1.2,6.5) if S else (-2.2,4.3),(3.0,6.25) if S else (2.4,4.0),.50,'WL' if S else 'WR',seed=2); roll(m,bd,(.6,-6.3) if S else (3.6,-5.6),(4.2,-6.6) if S else (5.2,-2.9),.44,'WF' if S else 'WL',seed=3)
        keep=I(('peg','tall')); m.parts+=[m0.parts[i] for i in keep]
    if n==2: roll(m,bd,(.7,-6.3) if S else (3.6,-5.6),(4.0,-6.6) if S else (5.2,-2.9),.44,'WF' if S else 'WL',seed=3); roll(m,bd,(-4.1,-5.1) if S else (-4.9,-5.0),(-2.9,-2.1) if S else (-4.6,-1.6),.46,'WL' if S else 'WR',seed=2)
    if n==3: roll(m,bd,(.7,-6.3) if S else (4.2,-5.0),(3.6,-6.6) if S else (5.3,-2.2),.44,'WF' if S else 'WB',seed=3)
    T10.store(m,bd,[(T10.CRATE,-4.4,-1.2,0,8,1),(T10.SMALL2,-4.3,-1.3,.99,-10,1),(T10.CRATE2,-3.0,-6.9,0,14,1)] if S else [(T10.CRATE,-1.2,-5.2,0,8,1),(T10.SMALL2,-1.1,-5.3,.99,-10,1),(T10.CRATE2,1.0,-6.2,0,14,1)]) if n<3 else T10.store(m,bd,T10.STORE[bd],0 if S else -.7)
    m.parts=[(P,U,T,f'tents10_{bd}' if k in(f'tents8_{bd}',f'tents9_{bd}') else k) for P,U,T,k in m.parts]; return m
# ---- the fall
def death(bd):
    """groups: [(name, [(part, bones N x 2, weights N x 2)])]; bones: [(name, place at rest)]; tracks: {bone: (times, places, turns as 3 x 3)}. The burnt picture, so it goes on from the damaged look."""
    S=bd=='s'; m=(T10.stable10 if S else T10.barracks10)(); K_=tag(m,bd); tx=f'tents10_{bd}'; dm=f'tents11_{bd}_dmg'; rs=np.random.RandomState(5); DUR=2.0; times=np.linspace(0,DUR,41); bones=[]; tr={}; I=np.eye(3)
    def bone(n,p,f=None): bones.append((n,np.array(p,float))); tr[n]=None if f is None else [f(t) for t in times]; return len(bones)-1
    start=np.array([-5,2.2] if S else [-6.4,-7.2])                  # it begins to fall where its pole broke
    horses=[i for i,(P,U,T,k) in enumerate(m.parts) if 'horse' in k]; still=[]; ground=[]
    root=bone('bone_props',(0,0,0)); hb=bone('bone_horses',(0,0,0),lambda t:(np.array([0,0,-3.6*np.clip((t-.12)/.75,0,1)**1.5]),I))
    sb=bone('bone_store',(0,0,0),lambda t:(np.array([0,0,-2.3*np.clip((t-.30)/.95,0,1)**1.4]),I))                 # what is kept inside goes down under the cloth, as the pieces of the game's buildings do
    for i,(k,b) in enumerate(K_):
        if k in ('prop','peg','rail'): still.append((i,hb if i in horses else sb if i in m.storei else root))
        if k=='prop' and i not in horses and i not in m.storei: ground.append(m.parts[i][0])
    G=np.concatenate(ground); base=lambda p:max([0]+[q for q in G[np.hypot(G[:,0]-p[0],G[:,1]-p[1])<.55][:,2]])
    out=[('props',[(m.parts[i],np.full((len(m.parts[i][0]),2),(b,b)),np.tile([1.,0.],(len(m.parts[i][0]),1))) for i,b in still])]
    ctrl={}
    for b in ('tall','low'):
        L=[i for i,q in enumerate(K_) if q[0] in('cloth','trim') and q[1]==b]; V=np.unique(np.concatenate([m.parts[i][0] for i in L]).round(2),axis=0); n=(16 if b=='tall' else 14) if S else (16 if b=='tall' else 20); C=[V[np.argmax(V[:,2])]]
        while len(C)<n: d=np.min([np.linalg.norm((V-c)*[1,1,1.15],axis=1) for c in C],0); C.append(V[np.argmax(d)])
        C=np.array(C); ids=[]; mid=V[:,:2].mean(0)
        for j,c in enumerate(C):
            far=np.linalg.norm(c[:2]-start); t0=.10+far*.030; h=c[2]; fall=.38+.27*math.sqrt(max(h,.3)/2); lay=min(h,.10+.05*h+rs.rand()*.28)+(base(c)*.95 if h>1 else 0); lay=min(lay,h); o=(c[:2]-mid); o=o/(np.linalg.norm(o)+1e-6); sh=np.array([*(o*(.25 if h<1 else .55)*(.6+.8*rs.rand())+rs.randn(2)*.18),0]); turn=rs.randn(3)*(.28 if h>1 else .08)
            def f(t,c=c,t0=t0,fall=fall,lay=lay,h=h,sh=sh,turn=turn):
                s=np.clip((t-t0)/fall,0,1); z=h-(h-lay)*(s**2.1); q=c+sh*s**1.3; an=np.linalg.norm(turn)*s**1.5; return np.array([q[0],q[1],z])-c,axis(turn,an)
            ids.append(bone(f'bone_{"cloth" if b=="tall" else "low"}_{j:02d}',c,f))
        ctrl[b]=(C,ids); cl=[]
        for i in L:
            P,U,T,k=both(m.parts[i]); d=np.linalg.norm((P[:,None]-C[None])*[1,1,1.0],axis=2)+1e-3; o=np.argsort(d,axis=1)[:,:2]; w=1/np.take_along_axis(d,o,1)**2; w/=w.sum(1,keepdims=True); cl.append(((P,U,T,dm),np.array(ids)[o],w))
        out.append((f'tent_{b}',cl))
    near=lambda b,p:ctrl[b][1][int(np.argmin(np.linalg.norm(ctrl[b][0]-p,axis=1)))]
    poles=[]; feet={}
    for i,(k,b) in enumerate(K_):
        P,U,T,_=m.parts[i]
        if k=='rope': B_=np.array([near(b,P[j]) if j<3 else root for j in range(6)]); poles.append(((P,U,T,dm),np.c_[B_,B_],np.tile([1.,0.],(6,1))))
        elif k=='stick': q=near(b,P.mean(0)); poles.append(((P,U,T,dm),np.full((len(P),2),q),np.tile([1.,0.],(len(P),1))))
        elif k in ('post','mast'):
            c=P[:,:2].mean(0); q=next((f for f in feet if np.hypot(*(np.array(f)-c))<.40),None)
            if q is None:
                q=tuple(c); foot=np.array([*c,0]); L=9.5 if k=='mast' or (S and np.hypot(c[0]-2.3,c[1]+9.55)<.6) or (not S and abs(c[0]-6.98)<.3) else 0
                if L: d=np.array([-1.,-.03]) if S else np.array([.02,-1.]); t0,T_=.35,1.45
                else: d=c-np.array([0,5.0] if S and b=='tall' else [1.4,-3.5] if S else [0,3.6] if b=='tall' else [np.sign(c[0])*4.9,-3.0]); d=-d/(np.linalg.norm(d)+1e-6)+rs.randn(2)*.25; d/=np.linalg.norm(d); t0=.12+np.linalg.norm(c-start)*.030; T_=.95
                ax=np.array([-d[1],d[0],0]); an=math.radians(86)
                feet[q]=bone('bone_pole' if L else f'bone_post_{len(feet):02d}',foot,lambda t,ax=ax,an=an,t0=t0,T_=T_:(np.array([0,0,.10*np.clip((t-t0)/T_,0,1)]),axis(ax,an*np.clip((t-t0)/T_,0,1)**2.0)))
                if L: m.fall=(ax,an,t0,T_,foot)
            poles.append(((P,U,T,dm if _==tx else _),np.full((len(P),2),feet[q]),np.tile([1.,0.],(len(P),1))))
    out.append(('poles',poles)); ax,an,t0,T_,foot=m.fall; fl=np.array(m.flag,float)
    def flag(t): R=axis(ax,an*np.clip((t-t0)/T_,0,1)**2.0); return foot+R@(fl-foot)-fl,R
    bone('bone_flag_civ',fl,flag); return out,bones,tr,times,DUR,m
def axis(v,a):
    v=np.asarray(v,float); n=np.linalg.norm(v)
    if n<1e-9 or a==0: return np.eye(3)
    x,y,z=v/n; K_=np.array([[0,-z,y],[z,0,-x],[-y,x,0]]); return np.eye(3)+math.sin(a)*K_+(1-math.cos(a))*K_@K_
if __name__=='__main__':
    for b in 'sb':
        for n in (1,2,3): m=con(b,n); print(b,'con',n,m.tris); g=D7_(b) if 0 else None; DR.draw(m,az=-40,size=(900,846),scale=34,off=.62,ss=2).save(f's11_{b}_{n}.png')
        o,B_,tr,t,D,m=death(b); print(b,'death',{n:sum(len(p[0][2]) for p in L) for n,L in o},len(B_),'bones')
        for q in (12,18,24,40):
            w=T8.Model()
            for n,L in o:
                for (P,U,T,k),bi,wt in L:
                    Q=np.zeros_like(P)
                    for c in (0,1):
                        for u in np.unique(bi[:,c]): s=bi[:,c]==u; nm,rest=B_[u]; mv=tr[nm]; d,R=mv[q] if mv else (np.zeros(3),np.eye(3)); Q[s]+=wt[s,c:c+1]*((P[s]-rest)@R.T+rest+d)
                    w.parts.append((Q,U,T,k))
            DR.draw(w,az=-40,size=(900,846),scale=34,off=.62,ss=2).save(f's11_{b}_d{q}.png')
