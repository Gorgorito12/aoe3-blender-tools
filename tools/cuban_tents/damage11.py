# SPDX-License-Identifier: GPL-3.0-or-later
"""damage11.py: the damaged tents, four holes a building (the team: at most 4 impact points and 4 or 5 pieces each). A damaged look of the two tents: what is left when the parts that break off are gone. `python damage10.py paint` writes tents10_<b>_dmg.png
(the same picture, burnt through and scorched: the holes are transparent); `inner` looks for the cloths whose other side a camera sees and writes damage10.json."""
import sys,json,os; import tents10 as T10, tents9 as T9, tents8 as T8; from tents10 import *
HOLES={'s':dict(TF=[(.24,.50,1.45,1.15,1)],TB=[(.36,.50,1.40,1.05,4)],LW=[(.40,.27,1.30,.62,6),(.965,.86,.95,.70,7)]),
 'b':dict(ML=[(.50,.46,1.45,1.25,21)],MB=[(.30,.45,1.45,1.15,24)],LO=[(.36,.48,1.10,.62,26)],RI=[(.44,.48,1.05,.62,28)])}
SIZE=lambda bd,k:{'Fr':(2.4,7.6),'Fl':(2.4,7.6)}.get(k) if bd=='s' and k[0]=='F' else PT.CLOTHS[bd][k][:2]
def burn(bd):
    O=np.asarray(Image.open(f'tents10_{bd}.png')).astype(float); q=6
    for k,(x0,y0,x1,y1) in PT.REG[bd].items():
        if k in tuple('PQTRI') or k[0]=='I' : continue
        w,h=(x1-x0)*q,(y1-y0)*q; yy,xx=PT.grid(h,w); rs=np.random.RandomState(sum(map(ord,k))+(bd=='b')*50); W,H=SIZE(bd,k); u,v=xx/w*W,yy/h*H; pm=w/W; D=np.full((h,w),9.0)
        rag=PT.fbm(rs,h,w,((pm*.62,.34),(pm*.26,.20),(pm*.10,.10),(pm*.045,.05)))
        for a,b,ru,rv,seed in HOLES[bd].get(k,[]):
            r=np.random.RandomState(seed); g=r.rand()*.8-.4; X,Y=u-a*W,v-b*H; X,Y=X*math.cos(g)+Y*math.sin(g),-X*math.sin(g)+Y*math.cos(g); d=np.hypot(X/ru,Y/rv); an=np.arctan2(Y/rv,X/ru); lobes=sum(.10*math.sqrt(3/n)*np.sin(an*n+r.rand()*6.3) for n in (2,3,5,7)); d=(d*(1+lobes)+rag*.62-1)*math.sqrt(ru*rv); D=np.minimum(D,d)           # metres out from the edge of the hole
        a=O[y0:y1,x0:x1,:3]; A=np.stack([np.asarray(Image.fromarray(a[...,c].astype(np.float32)).resize((w,h),Image.BICUBIC)) for c in range(3)],-1)
        A=PT.multiply(A,(.66,.60,.54),np.clip(.45+rag*1.1,0,1)*.30)                                                 # smoke over everything
        A=PT.multiply(A,(.62,.47,.30),PT.sm(.85,.10,D+rag*.3)*.85); A=PT.multiply(A,(.30,.22,.17),PT.sm(.40,.06,D+rag*.18)*.95); A=PT.mix(A,(20,17,15),PT.sm(.15,.03,D+rag*.05)*.96); A=PT.mix(A,(120,112,102),np.exp(-((D-.035)/.018)**2)*.35)
        for _ in range(int(W*H*.025)):                # sparks: small burnt spots
            x,y=rs.rand()*W,rs.rand()*H; r_=.03+.08*rs.rand(); d=np.hypot(u-x,v-y)*(1+rag*.6)-r_; A=PT.multiply(A,(.40,.30,.22),PT.sm(.16,.0,d))
        al=PT.sm(-.02,.02,D)*255; o=PT.fit(np.dstack([np.clip(A,0,255),al]),x1-x0,y1-y0); O[y0:y1,x0:x1]=o
    for k in 'PQ': x0,y0,x1,y1=PT.REG[bd][k]; t=np.linspace(0,1,y1-y0)[:,None,None]; O[y0:y1,x0:x1,:3]*=1-(.62 if k=='Q' else .25)*np.clip(1.15-t*1.6,0,1)
    x0,y0,x1,y1=PT.REG[bd]['T']; rs=np.random.RandomState(8); n=np.interp(np.arange(x1-x0),np.linspace(0,x1-x0,40),rs.rand(40)); O[y0:y1,x0:x1,:3]*=(.45+.5*n)[None,:,None]; O[y0:y1,x0:x1,3]*=(n>.13)[None,:]
    Image.fromarray(O.round().clip(0,255).astype(np.uint8)).save(f'tents11_{bd}_dmg.png')
for _b in 'sb':
    if os.path.exists(f'tents11_{_b}_dmg.png'): DR.TEX[f'tents11_{_b}_dmg']=np.asarray(Image.open(f'tents11_{_b}_dmg.png'))
DR.SOFT=tuple(DR.SOFT)+('tents11_s_dmg','tents11_b_dmg')
def where(bd,U):
    """The place of the picture a part is cut from."""
    c=np.array([U[:,0].mean()*PT.N,(1-U[:,1].mean())*PT.N])
    for k,(x0,y0,x1,y1) in PT.REG[bd].items():
        if x0-1<=c[0]<=x1+1 and y0-1<=c[1]<=y1+1: return k
    return 'rope'
def finer(P,U,T,n=1):
    for _ in range(n):
        E={}; P,U=list(P),list(U); N_=[]
        def mid(a,b):
            k=(min(a,b),max(a,b))
            if k not in E: E[k]=len(P); P.append((P[a]+P[b])/2); U.append((U[a]+U[b])/2)
            return E[k]
        for a,b,c in T: x,y,z=mid(a,b),mid(b,c),mid(c,a); N_+=[(a,x,z),(x,b,y),(z,y,c),(x,y,z)]
        P,U,T=np.array(P),np.array(U),np.array(N_)
    return P,U,T
def low_(P,bd):
    """A trim or a lining of the low roofs."""
    return P[:,2].max()<(4.0 if bd=='s' else 3.0)
D_=[None]
def hurt(m,bd,falls,sinks,gone_poles,loose,lying,extra,dy=0,cut=None):
    """falls: (x, y, how much of its height is lost, reach): a corner whose pole fell. sinks: (x, y, metres, reach): the cloth sinks round a hole."""
    tx=f'tents10_{bd}'; R={r[0]:r for r in m.ropes}; drop=set(); out=[]; INN=json.load(open(f'damage11_{bd}.json')).get(bd,[]) if os.path.exists(f'damage11_{bd}.json') and 'inner' not in sys.argv else []; m.kinds=[]
    for n in loose: drop.add(R[n][4])
    if bd=='s': drop|=set(m.inner)
    def D(P,w='pole'):
        P=P.copy(); D_[0]=D; z0=P[:,2].copy(); low=(P[:,1].mean()<1.95 if bd=='s' else P[:,1].mean()<.3 and abs(P[:,0].mean())>2.2) if w=='pole' else (w[0]=='L' or w in ('WL','GL')) if bd=='s' else w in ('LO','LI','LF','LN','RO','RI','RF','RN','WL','WR','Wl','Wr','gl','gr'); top_=((4.45 if low else 8.3) if bd=='s' else (4.15 if low else 9.6)); hold=np.clip((top_-.50-z0)/(top_*.22),0,1)       # the ridge keeps its line: its own poles still stand
        for x,y,a,r in falls: g=np.exp(-(np.hypot(P[:,0]-x,P[:,1]-y)/r)**2); P[:,2]*=1-a*g*hold; P[:,:2]+=((np.array([x,y])-P[:,:2])*0+np.array([np.sign(x)*.0,0]))*g[:,None]
        for x,y,a,r in sinks: g=np.exp(-(np.hypot(P[:,0]-x,P[:,1]-y)/r)**2); P[:,2]-=np.minimum(a*g*hold*np.clip(z0/3,0,1),P[:,2]*.5)
        return P
    anchors=[(x,y,r) for x,y,_,r in falls]+[(x,y,r) for x,y,_,r in sinks]
    for i,(P,U,T,k) in enumerate(m.parts):
        if i in drop: continue
        if k!=tx: out.append((i,P,U,T,k,'prop')); continue
        w=where(bd,U)
        if w in ('P','Q','rope','R'):
            if w in 'PQ' and len(T)<3 and any(np.hypot(*(P[:,:2].mean(0)-c))<.32 and np.ptp(P[:,:2],axis=0).max()<.5 and P[:,2].max()>1.7 for c in gone_poles): continue
            q=w in 'PQ' and P[:,2].max()>1.75 and np.ptp(P[:,:2],axis=0).max()<.6; out.append((i,D(P) if q else P,U,T,f'tents11_{bd}_dmg','pole')); continue
        if w=='T' and cut and (P[:,:2].min(0)<cut[1]).all() and P[:,1].min()<cut[1][1]:      # the trim goes where its cloth burnt away
            P,U,T=finer(P,U,T,2); T=T[[not cut[0](P[t].mean(0)) for t in T]]
        near=min((np.hypot(P[:,0]-x,P[:,1]-y)/r).min() for x,y,r in anchors)
        if near<1.0 and w!='T': P,U,T=finer(P,U,T)
        wd=w if w not in 'TI' else ('LO' if low_(P,bd) else 'WB'); out.append((i,D(P,wd),U,T,f'tents11_{bd}_dmg','cloth' if w!='T' else 'trim'))
    m.parts=[]; m.src=[]
    for i,P,U,T,k,kd in out:
        m.parts.append((P,U,T,k)); m.src.append((i,kd))
        if kd in ('cloth','trim') and i in INN: m.parts.append((P,U,T[:,::-1],k)); m.src.append((i,'inner'))
    n0=len(m.parts); T8.begin(bd); T8.RS.seed(90)
    for a,b,r in lying: post_(m,a,b,r,'Q',cap=True)
    for n in loose:                               # its pole fell: the rope lies slack on the ground, still tied to its peg
        nm,a,e,w,i,j,s=R[n]; P,U,T,k=[x for x in out if x[0]==j][0][1:5]; d=(a-e)*[1,1,0]; L=np.linalg.norm(d); d/=L; o=np.array([-d[1],d[0],0]); x0,y0,x1,y1=P9.BAND[bd][0]; N_=7; g=[e]+[e*[1,1,0]+d*(.40+L*.50*q/(N_-1))+o*(.30*math.sin(q*1.15+i%3))*min(1,q/2)+Z*.045 for q in range(N_)]; g=np.array(g); V=[]; UU=[]; TT=[]; run=0
        for q,p in enumerate(g):                  # one rope, bent: each bend belongs to the two stretches that meet in it
            t=g[min(q+1,N_)]-g[max(q-1,0)]; s_=np.cross(t*[1,1,0],Z); s_/=np.linalg.norm(s_); V+=[p-s_*.052-Z*.03,p+Z*.055,p+s_*.052-Z*.03]; run+=0 if q==0 else np.linalg.norm(p-g[q-1])*20; UU+=[((x0+30+run)/512,(y0+b*8)/512) for b in (.02,.5,.98)]
            if q: b_=3*q-3; TT+=[(b_,b_+4,b_+1),(b_,b_+3,b_+4),(b_+1,b_+5,b_+2),(b_+1,b_+4,b_+5)]
        V=np.array(V); TT=np.array(TT); nn=np.cross(V[TT[:,1]]-V[TT[:,0]],V[TT[:,2]]-V[TT[:,0]]); TT=np.where((nn[:,2]<0)[:,None],TT[:,::-1],TT); m.parts.append((V,np.array(UU)*[1,-1]+[0,1],TT,f'tents11_{bd}_dmg'))
    for i in range(n0,len(m.parts)): P,U,T,k=m.parts[i]; m.parts[i]=(P+[0,0,0],U,T,f'tents11_{bd}_dmg'); m.src.append((-1,'fallen'))
    n1=len(m.parts); T10.store(m,bd,extra,dy); m.src+=[(-1,'store')]*(len(m.parts)-n1); return m
# ---- the pieces that fill the holes
def surface(m,bd,k):
    """The cloth of the region k: where a place of its picture (metres along, metres down) is in the world."""
    x0,y0,x1,y1=PT.REG[bd][k]; W,H=SIZE(bd,k); L=[]
    for P,U,T,t in m.parts:
        if t[-4:]=='_dmg' or t==f'tents10_{bd}':
            if where(bd,U)!=k: continue
            uv=np.c_[(U[:,0]*PT.N-x0)/(x1-x0)*W,((1-U[:,1])*PT.N-y0)/(y1-y0)*H]
            for q in T: L.append((uv[q],P[q],U[q]))
    uv,P,U=(np.array([l[i] for l in L]) for i in range(3)); a,b,c=uv[:,0],uv[:,1],uv[:,2]; d=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(b[:,1]-a[:,1]); d=np.where(np.abs(d)<1e-9,1e-9,d)
    n=np.cross(P[:,1]-P[:,0],P[:,2]-P[:,0]); n/=np.linalg.norm(n,axis=1,keepdims=True)+1e-12
    def at(p):
        s=((p[0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(p[1]-a[:,1]))/d; t=((b[:,0]-a[:,0])*(p[1]-a[:,1])-(p[0]-a[:,0])*(b[:,1]-a[:,1]))/d; i=int(np.argmax(np.minimum(np.minimum(s,t),1-s-t))); s,t=np.clip(s[i],0,1),np.clip(t[i],0,1); w=np.array([1-s-t,s,t])
        return w@P[i],n[i],w@U[i]
    return at,W,H
def outline(bd,k,u,v,n=12,more=.30):
    """The edge of a hole, read from the picture: n places round it, a little outside."""
    from collections import deque
    x0,y0,x1,y1=PT.REG[bd][k]; W,H=SIZE(bd,k); al=DR.TEX[f'tents11_{bd}_dmg'][y0:y1,x0:x1,3]<150; h,w=al.shape; ys,xs=np.where(al); i=np.argmin(np.hypot((xs/w-u)*W,(ys/h-v)*H)); q=[(int(ys[i]),int(xs[i]))]; S=set(q)
    while q:
        y,x=q.pop()
        for b,a in ((y+1,x),(y-1,x),(y,x+1),(y,x-1)):
            if 0<=b<h and 0<=a<w and al[b,a] and (b,a) not in S: S.add((b,a)); q.append((b,a))
    assert len(S)/w/h*W*H>.5,(bd,k,'a hole of',len(S)/w/h*W*H); Q=np.array([((x+.5)/w*W,(y+.5)/h*H) for y,x in S]); c=Q.mean(0); d=Q-c; an=np.arctan2(d[:,1],d[:,0]); r=np.hypot(*d.T); o=[]
    for i in range(n):
        t=2*math.pi*i/n; g=np.abs((an-t+math.pi)%(2*math.pi)-math.pi)<math.pi/n*1.25; R=(r[g]*np.cos((an-t)[g])).max()/math.cos(math.pi/n)*.98+more if g.any() else more; o.append((R*math.cos(t),R*math.sin(t)))
    return c,np.array(o)
def two(P,U,T): T=np.asarray(T); return np.asarray(P,float),np.asarray(U,float),np.r_[T,T[:,::-1]]
def patch(m0,m,bd,k,u,v,pieces=3,turn=0,lift=.05):
    """The cloth that was in a hole, torn in pieces: [part]. Its edge lies on the cloth that is left, its middle where the whole tent has it."""
    n=12; a0,W,H=surface(m0,bd,k); a1,_,_=surface(m,bd,k); c,o=outline(bd,k,u,v,n); rs=np.random.RandomState(int(u*1000)+len(k)); C=c+rs.randn(2)*.10; lim=lambda p:np.clip(p,[.0,.0],[W,H]); out=[]
    def pt(p,ring):
        A,nn,U=a0(lim(p)); B,_,_=a1(lim(p)); f=0 if ring else 1; q=A*f+B*(1-f) if ring else A; return q+nn*lift,U
    mid=pt(C,0); R1=[pt(C+(c+o[i]-C)*(.52+.16*rs.rand()),0) for i in range(n)]; R2=[pt(c+o[i],1) for i in range(n)]
    for j in range(pieces):
        I=[(turn+j*n//pieces+i)%n for i in range(n//pieces+1)]; P=[mid[0]]+[R1[i][0] for i in I]+[R2[i][0] for i in I]; U=[mid[1]]+[R1[i][1] for i in I]+[R2[i][1] for i in I]; K_=len(I); T=[]
        for i in range(K_-1): T+=[(0,1+i,2+i),(1+i,1+K_+i,2+K_+i),(1+i,2+K_+i,2+i)]
        P=np.array(P); T=np.array(T); nn=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); s=np.sign((nn@mid_n(a0,lim(C))).sum()); T=T if s>0 else T[:,::-1]; A=np.linalg.norm(nn,axis=1); T=T[A>1e-3]; out.append((*two(P,U,T),f'tents10_{bd}'))
    return out
def mid_n(at,p): return at(p)[1]
def bar(bd,a,b,r,q='P'):
    """A loose stick, from a to b."""
    t=T8.Model(); t.parts=[]; T8.begin(bd); T8.TX=f'tents10_{bd}'; T8.RS.seed(int(abs(a[0])*100)); post_(t,a,b,r,q,cap=True); P=[];U=[];T=[]
    for p in t.parts: T+=(np.asarray(p[2])+sum(map(len,P))).tolist(); P.append(p[0]); U.append(p[1])
    P,U,T=np.concatenate(P),np.concatenate(U),np.array(T); c=P.mean(0); e=T[np.linalg.norm(P[T].mean(1)-np.array(a),axis=1)<r*1.5]; E=np.argsort(np.linalg.norm(P-np.array(a),axis=1))[:6]; Q=np.unique(P[E].round(4),axis=0)          # its other end, closed too
    if len(Q)>=3: n=len(P); d=np.array(b,float)-np.array(a); Q=Q[:3]; nn=np.cross(Q[1]-Q[0],Q[2]-Q[0]); P=np.r_[P,Q]; U=np.r_[U,np.array([UV('P',.3,.3),UV('P',.6,.3),UV('P',.45,.34)])*[1,-1]+[0,1]]; T=np.r_[T,[(n,n+1,n+2) if nn@d<0 else (n,n+2,n+1)]]
    return P,U,T,f'tents10_{bd}'
def rafter(m0,bd,k,u,v,L,r=.09,off=.14,side=.25):
    """A stick of the frame, under the cloth of a hole, along the fall of the roof."""
    at,W,H=surface(m0,bd,k); c=np.array([u*W+side,v*H]); a,n,_=at((c[0],min(H-.05,c[1]+L/2))); b,n2,_=at((c[0]-.1,max(.05,c[1]-L/2))); return bar(bd,a-n*off,b-n2*off,r)
def ribbon(m0,m,bd,cut):
    """The trim that burnt away with its cloth."""
    P_=[];U_=[];T_=[]
    for P,U,T,t in m0.parts:
        if t!=f'tents10_{bd}' or where(bd,U)!='T': continue
        if not ((P[:,:2].min(0)<cut[1]).all() and P[:,1].min()<cut[1][1]): continue
        P,U,T=finer(P,U,T,1); T=T[[cut[0](P[q].mean(0)) for q in T]]
        if len(T): q,i=np.unique(T,return_inverse=True); T_+=(i.reshape(-1,3)+sum(map(len,P_))).tolist(); P_.append(D_[0](P[q],'LO')); U_.append(U[q])
    return (*two(np.concatenate(P_),np.concatenate(U_),T_),f'tents10_{bd}')
PLACE={}
def finish(m,m0,bd,pts):
    """m.debris: {'1a': part}; m.impact: [place]."""
    m.debris={}; m.impact=[]
    for i,L in enumerate(pts): 
        assert 4<=len(L)<=5; m.impact.append(np.mean([p[0].mean(0) for p in L],0))
        for j,p in enumerate(L): m.debris[f'{i+1}{"abcde"[j]}']=p
    assert len(m.impact)==4; return m
def stable_d(pieces=False):
    m0=T10.stable10(); m=T10.stable10(); X0,X1,Y0,Y1,Y=-4.9,4.9,2.2,7.8,5.0; S0=-9.0; cut=(lambda p:p[1]<-8.05+.10*math.sin(p[2]*9),(-1.6,-7.3))
    hurt(m,'s',falls=[(X0-.2,Y0-.2,.21,2.0),(-1.95,S0-.4,.20,1.3)],sinks=[(-2.7,3.4,.40,1.5),(1.3,-2.4,.32,1.3),(1.2,6.6,.40,1.4)],gone_poles=[(X0-.06,Y0-.06),(-1.63,S0+.05)],
      loose=['tall, left front corner, side','tall, left front corner, front','long, left front corner, side','long, left front corner, front'],
      lying=[((-1.63,S0+.05,-.02),(-1.60,S0+.03,1.72),.10),((X0-.06,Y0-.06,-.02),(X0-.12,Y0-.10,2.35),.13)],
      extra=[(CRATE3,1.3,6.65,0,-5,1),(CRATE,1.2,6.7,.99,8,.92),(CASK,2.75,6.95,0,0,1),(BALE2,3.95,6.6,0,3,1),(CRATE,1.05,-2.4,0,6,1),(SMALL,1.15,-2.3,.99,-9,1),(BALE,2.9,-2.7,0,-3,1),(KEG,.75,-.9,0,20,1),(CRATE2,3.2,-6.6,0,4,1)],cut=cut)
    if not pieces: return m
    H=HOLES['s']; f=lambda k,i,n,t,l=2.4,**kw:patch(m0,m,'s',k,*H[k][i][:2],pieces=n,turn=t)+[rafter(m0,'s',k,*H[k][i][:2],l,**kw)]
    return finish(m,m0,'s',[f('TF',0,3,1)+[bar('s',(X0-.12,Y0-.10,2.42),(X0-.08,Y0-.07,3.62),.13,'Q')],f('TB',0,3,2),f('LW',0,3,0,1.7,r=.08),
        patch(m0,m,'s','LW',*H['LW'][1][:2],pieces=2,turn=2)+[ribbon(m0,m,'s',cut),bar('s',(-1.60,S0+.03,1.78),(-1.61,S0+.04,2.50),.10,'Q')]])
def barracks_d(pieces=False):
    m0=T10.barracks10(); m=T10.barracks10(); X,Y0,Y1=6.2,.6,6.6; Y=3.6
    hurt(m,'b',falls=[(-6.55,-7.45,.24,2.1)],sinks=[(-3.6,2.0,.45,1.6),(-5.5,-3.4,.28,1.1),(4.2,-3.0,.26,1.0),(2.6,5.0,.42,1.4)],gone_poles=[(-6.35,-7.2)],
      loose=['left wing, outer corner, side','left wing, outer corner, front'],lying=[((-6.35,-7.2,-.02),(-6.40,-7.24,1.05),.10)],
      extra=[(CRATE3,-5.05,4.35,0,-5,1),(CRATE,-4.6,6.45,0,4,1),(SMALL,-4.5,6.4,.99,10,1),(CASK,-2.9,6.6,0,0,1),(CRATE,2.0,4.9,0,12,1),(CRATE,3.7,6.4,0,3,1),(SMALL2,3.6,6.45,.99,-12,1),(BALE,-4.95,-2.4,0,5,1),(KEG,-5.0,-3.9,0,0,1),(CRATE2,4.95,-1.6,0,-4,1),(BALE3,4.9,-3.2,0,6,1)],dy=-.7)
    if not pieces: return m
    H=HOLES['b']; f=lambda k,n,t,l=2.4,**kw:patch(m0,m,'b',k,*H[k][0][:2],pieces=n,turn=t)+[rafter(m0,'b',k,*H[k][0][:2],l,**kw)]
    return finish(m,m0,'b',[f('ML',3,1),f('MB',3,2),f('LO',3,0,1.5,r=.08)+[bar('b',(-6.40,-7.24,1.10),(-6.38,-7.22,1.62),.10,'Q')],f('RI',3,1,1.5,r=.08)])
def whole(m):
    """The damaged model with all its pieces still on."""
    class M: pass
    w=M(); w.__dict__.update(m.__dict__); w.parts=list(m.parts)+list(m.debris.values()); return w

if __name__=='__main__':
    if sys.argv[1]=='paint':
        for b in sys.argv[2]: burn(b); a=np.asarray(Image.open(f'tents11_{b}_dmg.png')).astype(float); al=a[...,3:]/255; Image.fromarray((a[...,:3]*al+np.array([90,20,90])*(1-al)).astype(np.uint8)).resize((1024,1024),Image.LANCZOS).save(f'tents11_{b}_dmg_big.png')
    if sys.argv[1]=='inner':
        b=sys.argv[2]; J={}; m=(stable_d if b=='s' else barracks_d)(); see={}; src=open(SRC_+'/back10.py',encoding='utf-8').read(); i=src.index('def idmap'); exec(src[i:src.index('ex={r[4]')])
        for az in range(-180,180,20):
            q=idmap(m,az,47); ids,c=np.unique(q[q>0],return_counts=True)
            for n,k in zip(ids-1,c):
                if m.src[n][1] in ('cloth','trim'): see[m.src[n][0]]=max(see.get(m.src[n][0],0),int(k))
        J[b]=[i for i,k in see.items() if k>(12 if next(kd for q,kd in m.src if q==i)=='cloth' else 70)]; json.dump(J,open(f'damage11_{b}.json','w')); print(b,'cloths that need their other side:',len(J[b]))
    if sys.argv[1]=='tris':
        for n,f in (('stable',stable_d),('barracks',barracks_d)):
            m=f(); c={}
            for (P,U,T,k),(i,kd) in zip(m.parts,m.src): c[kd]=c.get(kd,0)+len(T)
            print(n,m.tris,c)
