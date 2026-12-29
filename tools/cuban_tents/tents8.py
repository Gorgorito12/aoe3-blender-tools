# SPDX-License-Identifier: GPL-3.0-or-later
"""tents8.py: the Cuban stable and barracks, third round: as tents7.py, but no cloth is used twice. Each bay takes its own piece of paint8's
picture and hangs as that piece is painted (paint8.BAYS: how slack, where its lowest point is).
Each piece of cloth is a small net of points held at its poles: the ridge and the eave hang between them, the slopes sink, the walls belly
and lie on the ground. Heights as before: 8.3 the stable, 9.6 the barracks."""
import compose as K, compose2 as K2, compose4 as K4
from compose6 import *
import paint8 as PT, draw7 as DR
import lib; HERE=lib.B; BD='s'; TX='tents8_s'; CELLS=[]
for _b in 'sb': DR.TEX['tents8_'+_b]=np.asarray(Image.open(f'{HERE}/tents8_{_b}.png'))
def UV(k,x,y): return PT.uv(BD,k,x,y)
def begin(b):
    global BD,TX; BD=b; TX='tents8_'+b; CELLS.clear()
RS=np.random.RandomState(7); TRIMH=.40
def net(m,G,V):
    """A net of cloth: G[i][j] the points (i along, from the left seen from outside; j up), V the same for the picture."""
    G=np.asarray(G,float); n,k=G.shape[:2]; P=G.reshape(-1,3); U=np.array([(u,1-v) for r in V for u,v in r],float); T=[]
    for i in range(n-1):
        for j in range(k-1):
            a,b,c,d=i*k+j,(i+1)*k+j,(i+1)*k+j+1,i*k+j+1
            T+=[(a,b,c),(a,c,d)] if np.linalg.norm(P[a]-P[c])<=np.linalg.norm(P[b]-P[d]) else [(a,b,d),(b,c,d)]
    T=[t for t in T if np.linalg.norm(np.cross(P[t[1]]-P[t[0]],P[t[2]]-P[t[0]]))>1e-5]; m.parts.append((P,U,np.array(T),TX))
def slope(m,rows,posts=(0,.5,1),cols=None,n=3,reg='TF',sag=(.22,.34,.34),belly=.26,ends=('v','v'),trim=TRIMH,rough=.035,back=0,under=0):
    """One slope. rows: [(left point, right point)] from the eave to the ridge. posts: where it is held, cols: the same places in the picture; n nets a bay.
    sag: how much each row hangs between two posts. ends: 'v' a free edge that curves in, 's' a seam with the next slope (straight)."""
    rows=[(np.array(a,float),np.array(b,float)) for a,b in rows]; s=[]; bays=PT.BAYS[BD][reg]; cols=cols or [i/len(bays) for i in range(len(bays)+1)]
    for i,b in enumerate(bays): CELLS.append((reg,cols[i],cols[i+1],0,1))
    for a,b in zip(posts,posts[1:]): s+=[a+(b-a)*i/n for i in range(n)]
    s.append(1.0); k=len(rows); full=[]                         # between two rows given there is one more, that sinks
    for j in range(k-1): full+=[(rows[j],1,j,0),((tuple((x+y)/2 for x,y in zip(rows[j],rows[j+1]))),.5,j,1)]
    full.append((rows[-1],1,k-1,0)); L=[np.linalg.norm((full[0][0][0]+full[0][0][1])/2-(q[0][0]+q[0][1])/2) for q in full]; nn=np.cross(rows[0][1]-rows[0][0],rows[-1][0]-rows[0][0]); nn/=np.linalg.norm(nn); G=[]; V=[]
    for x in s:
        i=max(q for q in range(len(posts)-1) if posts[q]<=x+1e-9); t=(x-posts[i])/(posts[i+1]-posts[i]); y=bays[i]; f=float(PT.humps(y,t)); w=.55+.45*y['slack']; e=min(1,min(x if ends[0]=='s' else 9,1-x if ends[1]=='s' else 9)*4) ; g=[]; r=[]
        for (r_,_,j,mid),l in zip(full,L):
            p=r_[0]*(1-x)+r_[1]*x; q=sag[j] if not mid else (sag[j]+sag[j+1])/2; p=p-Z*q*(4*t*(1-t) if j==len(rows)-1 and not mid else f*w)      # the ridge is one line for its two slopes
            if mid: p=p-nn*belly*(.38+.62*f*w)*e
            if 0<x<1 and 0<l<L[-1]-1e-6: p=p+nn*(RS.rand()-.5)*2*rough
            if l==0 and f>0: p=p-Z*(RS.rand()-.4)*rough*1.6
            g.append(p); u=cols[i]+(cols[i+1]-cols[i])*t; r.append(UV(reg,u,1-l/L[-1]))
        G.append(g); V.append(r)
    net(m,G,V); m.roofs.append((m.parts[-1][0],m.parts[-1][2]))
    for i,q in ([(0,1)] if ends[0]=='v' else [])+([(len(G)-1,len(G)-2)] if ends[1]=='v' else []) if under else []:        # steeper than the camera: under the end that sticks out one sees the other side of the cloth
        W=np.linalg.norm(G[i][0]-G[q][0]); f=.42/W; e=[p-nn*.060 for p in G[i]]; g=[(p+(r-p)*f)-nn*.060 for p,r in zip(G[i],G[q])]; uv_=[[UV('I',x,1-j/(k*2-2)) for j in range(len(e))] for x in (.02,.12)]; net(m,[g,e] if i==0 else [e,g],uv_)
    if trim:
        o=np.array([nn[0],nn[1],0]); o=o/np.linalg.norm(o)*.025; E=[g[0] for g in G]; h=Z*trim; hh=.25; o4=int(RS.rand()*4)
        for i in range(len(E)-1): u=((i+o4)%4)*.25; a,b=E[i],E[i+1]; net(m,[[a+o*2-h,a+o],[b+o*2-h,b+o]],[[UV('T',u,1),UV('T',u,0)],[UV('T',u+hh,1),UV('T',u+hh,0)]])
        for q in ([0] if ends[0]=='v' else [])+([len(E)-2] if ends[1]=='v' else [])+([1] if back>1 and ends[0]=='v' else [])+([len(E)-3] if back>1 and ends[1]=='v' else []) if back else []:      # its other side, seen under the end of the roof
            u=((q+o4)%4)*.25; a,b=E[q],E[q+1]; net(m,[[b+o-h,b-o],[a+o-h,a-o]],[[UV('T',u+hh,1),UV('T',u+hh,0)],[UV('T',u,1),UV('T',u,0)]])
def top(m,x,y):
    """The height of the lowest roof over a place: what stands under it goes up to there."""
    best=None
    for P,T in m.roofs:
        for t in T:
            a,b,c=P[t]; d=(b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
            if d<1e-5: continue
            u=((x-a[0])*(c[1]-a[1])-(c[0]-a[0])*(y-a[1]))/d; w=((b[0]-a[0])*(y-a[1])-(x-a[0])*(b[1]-a[1]))/d
            if u>=-1e-6 and w>=-1e-6 and u+w<=1+1e-6: z=a[2]+u*(b[2]-a[2])+w*(c[2]-a[2]); best=z if best is None or z<best else best
    return best
def curtain(m,a,b,h,bays=None,ub=(0,1),reg='WB',bulge=.17,foot=.15,ends=(0,0),v=(1,0),under=True):
    """A wall of cloth from a to b (seen from the right hand of a->b): it hangs from its upper edge, bellies low down and lies on the ground."""
    a,b=np.array([*a[:2],0],float),np.array([*b[:2],0],float); d=b-a; L=np.linalg.norm(d); d/=L; o=np.array([d[1],-d[0],0]); bays=bays or max(1,round(L/3.4)); n=bays*2; G=[]; V=[]; CELLS.extend((reg,ub[0]+(ub[1]-ub[0])*i/bays,ub[0]+(ub[1]-ub[0])*(i+1)/bays,0,1) for i in range(bays))
    for i in range(n+1):
        s=i/n; p=a+(b-a)*s; end=i in(0,n); q=1.0 if i%2 else .30; k=0 if end else 1; r=RS.rand(); zt=top(m,p[0],p[1]); zt=h if zt is None else min(h,zt-.10); row=[]
        for t,off in ((0,(foot*(.7+.7*r)+.02)*k),(.30,(bulge*q+.03*r)*k),(1,0)): z=zt*t; row.append(p+o*off+Z*z)
        G.append(row); V.append([UV(reg,ub[0]+(ub[1]-ub[0])*s,v[0]+(v[1]-v[0])*t) for t in (0,.30,1)])
    net(m,G,V)
def plain(m,a,b,h,ub=(0,1),reg='WB',z0=0):
    """A stretch of wall that a lower roof covers, or too short to belly."""
    a,b=(np.array([*q[:2],0],float) for q in (a,b)); CELLS.append((reg,ub[0],ub[1],0,1)); net(m,[[a+Z*z0,a+Z*h],[b+Z*z0,b+Z*h]],[[UV(reg,ub[0],1),UV(reg,ub[0],0)],[UV(reg,ub[1],1),UV(reg,ub[1],0)]])
def closed(m,c,d,w,R,reg='GA',lap_=.47,side=1,k=1.0):
    """The end of a tent, closed: two cloths, the outer one laid a hand's breadth over the other and laced to it. c the middle of its foot, d the way it looks."""
    c,d=np.array([*c[:2],0],float),np.array([*d[:2],0],float); s=np.array([-d[1],d[0],0]); H=lambda q:top(m,*(c+s*w*q)[:2])-.05; lap=2*lap_-1; CELLS.append((reg,0,1,0,1))
    k_=.5+.2/w                                       # where the slope bends
    for Q,outer in ((((-1,-k_,.07),0),((lap,k_,1),1)) if side>0 else (((-.07,k_,1),0),((-1,-k_,-lap),1))):
        G=[]; V=[]
        for i,q in enumerate(Q):
            corner=abs(q)==1; edge=abs(q)<.3; zt=H(0 if edge else q); row=[]; r=[]; e=(.09 if outer else -.02) if edge else 0
            for t,off in ((0,0 if corner else .17*k+.04*RS.rand()+e),(.36,0 if corner else (.13*k if not edge else .05)+e),(1,e*.6)):
                z=zt*t; q_=0 if edge and t==1 else q; row.append(c+s*w*q_+d*off+Z*z); r.append(UV(reg,(q_+1)/2,1-z/R))
            G.append(row); V.append(r)
        net(m,G,V)
def drawn(m,c,d,s_,w,R,reg,tie=2.2):
    CELLS.append((reg,0,1,0,1))
    """One cloth of an open end, drawn to its post and tied there. s_: -1 the left post, 1 the right one."""
    c,d=np.array([*c[:2],0],float),np.array([*d[:2],0],float); s=np.array([-d[1],d[0],0]); H=lambda q:top(m,*(c+s*w*q*s_)[:2])-.05; k_=.5+.2/w; N=4; G=[]; V=[]
    for i in range(N):
        f=i/(N-1); wv=.13*(i%2); q0=(1,k_,k_*.5,.03)[i]; z0=H(q0); r=[]
        pts=[(1-.36*f-.03,0,.10+wv+.05*f,1.0),(1-.20*f,tie,.05+wv*.8,.70),(1-(.20+.42*f**1.5)*f,tie+(z0-tie)*.46,.06+wv*.7,.36),(q0,z0,.0,.0)]
        G.append([c+s*w*q*s_+d*o+Z*z for q,z,o,_ in pts]); V.append([UV(reg,f if s_<0 else 1-f,v) for *_,v in pts])
    net(m,G if s_<0 else G[::-1],V if s_<0 else V[::-1])
def lean(m,x,y,r=.12,z=None,dx=None,dy=None):
    """A post under the cloth, not quite upright."""
    z=z or min(top(m,x+q*r,y+w*r) or 99 for q in(-1,0,1) for w in (-1,0,1))-.05; dx=(RS.rand()-.5)*.10 if dx is None else dx; dy=(RS.rand()-.5)*.10 if dy is None else dy; post_(m,(x+dx,y+dy,-.02),(x,y,z),r)
def rail_(m,a,b,r):
    """A rail: its two upper faces; from above nobody sees the third."""
    d=b-a; s=np.cross(d,Z); s/=np.linalg.norm(s); k='P' if RS.rand()<.5 else 'Q'; o=RS.rand()*.4
    for p,q in ((s*r-Z*r*.8,Z*r),(Z*r,-s*r-Z*r*.8)): net(m,[[a+p,a+q],[b+p,b+q]] if 0 else [[a+q,a+p],[b+q,b+p]][::-1],[[UV(k,.1,.95),UV(k,.9,.95)],[UV(k,.1,.05),UV(k,.9,.05)]])
def post_(m,a,b,r,k=None,cap=False):
    """A pole of three sides with its own piece of the picture."""
    n=len(m.parts); pole(m,a,b,r); k=k or ('P' if RS.rand()<.5 else 'Q'); o=RS.rand()*.3
    for i in range(n,len(m.parts)):
        P,U,T,_=m.parts[i]; v=(P-np.array(a))@(np.array(b,float)-np.array(a)); v=(v-v.min())/(np.ptp(v)+1e-9); u=np.zeros(len(P)); u[[1,2]]=1; m.parts[i]=(P,np.array([UV(k,.08+.84*x,1-y*(.98-1.6*o)) for x,y in zip(u,v)])*[1,-1]+[0,1],T,TX)
    if cap: C=np.array([m.parts[i][0][3] for i in range(n,n+3)]); m.parts.append((C,np.array([UV('P',.3,.3),UV('P',.6,.3),UV('P',.45,.34)])*[1,-1]+[0,1],np.array([(0,1,2)]),TX)); P=C; nn=np.cross(P[1]-P[0],P[2]-P[0]); m.parts[-1]=(P,m.parts[-1][1],np.array([(0,1,2) if nn@(np.array(b,float)-np.array(a))>0 else (0,2,1)]),TX)
def line(m,a,b,slack=.10):
    """A rope from the cloth to its stake: it hangs a little."""
    a,b=np.array(a,float)-Z*.07,np.array(b,float); a=a+(b-a)*np.array([1,1,0])/np.linalg.norm((b-a)[:2])*.05; c=(a+b)/2-Z*slack; w=np.cross(b-a,Z); w=w/np.linalg.norm(w)*.034; w2=np.array([0,0,.034])
    x=(w+w2)*.8; net(m,[[a-x,a+x],[b-x,b+x]],[[UV('R',0,0),UV('R',0,1)],[UV('R',1,0),UV('R',1,1)]]); P,U,T,k=m.parts[-1]; m.parts.append((P.copy(),U,T[:,::-1],k))
    t=(a-b)/np.linalg.norm(a-b); post_(m,b+[-t[0]*.02,-t[1]*.02,-.06],b+[-t[0]*.16,-t[1]*.16,.42],.065)
def beam(m,a,b,h=1.35,n=2):
    """The rails of a fence, each one a little off the level."""
    a,b=np.array([*a[:2],0],float),np.array([*b[:2],0],float)
    for i in range(n): z=h*(i+1)/n-.12; rail_(m,a+Z*(z+(RS.rand()-.5)*.09),b+Z*(z+(RS.rand()-.5)*.09),.095)
def stable8(E=5.2,R=8.3,e=3.5,r=4.45,hp=3.27,ea=3.62,H=10.2):
    begin('s'); RS.seed(7); m=Model(); m.roofs=[]; X0,X1,Y0,Y1=-4.9,4.9,2.2,7.8; Y=(Y0+Y1)/2; lo=E-.35; a,b=X0-.35,X1+.35
    # the roofs first: what stands under them is measured to them
    slope(m,[((a,Y0-OV,lo),(b,Y0-OV,lo)),((a,Y,R),(b,Y,R))],reg='TF',sag=(.10,.36),n=3,back=1)
    slope(m,[((b,Y1+OV,lo),(a,Y1+OV,lo)),((b,Y,R),(a,Y,R))],reg='TB',sag=(.24,.36),n=3,back=1)
    A,B_,S0=.0,4.6,-9.0; X=(A+B_)/2; P0=-1.75; y0,y1=S0-.35,Y0-.02; st=[S0+.05,-5.35,-1.75,1.85]; ps=[0,(st[1]-y0)/(y1-y0),(st[2]-y0)/(y1-y0),1]
    slope(m,[((B_+OV,y0,e-.3),(B_+OV,y1,e-.3)),((X,y0,r),(X,y1,r-.22))],ps,n=2,reg='LE',sag=(.17,.20),belly=.16)
    slope(m,[((P0,y1,hp-.05),(P0,y0,hp)),((A,y1,ea-.06),(A,y0,ea)),((X,y1,r-.22),(X,y0,r))],[1-q for q in ps[::-1]],n=2,reg='LW',sag=(.11,.10,.20),belly=.09,trim=.33)
    # the tall block: its two long walls and its two ends, closed
    zw=lo-.03; curtain(m,(X0,Y0),(A-.02,Y0),zw,bays=1,reg='WF'); plain(m,(A-.02,Y0),(X1,Y0),zw,reg='W2',z0=zw-2.0); curtain(m,(X1,Y1),(X0,Y1),zw,bays=2,reg='WB')
    closed(m,(X1,Y),(1,0),2.8,R,'GA',.47,1); closed(m,(X0,Y),(-1,0),2.8,R,'GB',.44,-1)
    post_(m,(X0+.05,Y,R-.34),(X0-.85,Y,R-.30),.11,cap=True); post_(m,(X1-.05,Y,R-.31),(X1+.76,Y,R-.36),.11,cap=True)
    for x in (X0-.06,X1+.06):
        for y in (Y0-.06,Y1+.06): lean(m,x,y,.13)
    lean(m,0,Y1+.27,.10)
    # the long block: the cloth behind the horses, the wall at the back, the end by the flag, closed
    curtain(m,(B_,S0),(B_,Y0),e-.33,bays=3,reg='WL'); closed(m,(X,S0),(0,-1),2.3,r,'GL',.45,1,k=.8)
    quad(m,((A,Y0,0),(A,S0,0),(A,S0,e-.36),(A,Y0,e-.42)),((0,0),)*4,TX); P,U,T,k=m.parts[-1]; m.parts[-1]=(P,np.array([UV('I',0,1),UV('I',1,1),UV('I',1,0),UV('I',0,0)])*[1,-1]+[0,1],T,k)
    lean(m,B_+.06,S0-.06,.11)
    for i,y in enumerate(st):
        lean(m,A-.02,y,.12,dx=0); lean(m,P0+.12,y,.10,dx=0)
        if i<3: beam(m,(P0+.12,y),(A,y),n=2 if i==0 else 1)
        if i<2: beam(m,(P0+.12,y),(P0+.12,st[i+1]))
    for i,y in ((36,-7.2),(35,-3.55)): horse(m,i,P0+.42,y)
    m.add(piece(EST,1),(-.85,.7,0),scale=.9,deg=4); m.add(piece(EST,2),(-.85,.75,.8),scale=.9,deg=-7)
    tr=piece(WST,34); an=min(range(180),key=lambda q:np.ptp(rot(tr[0],q)[:,0])); m.add([rot(tr[0],an)]+tr[1:],(-3.3,-5.4,0)); m.add(piece(WST,36),(-3.0,-2.0,0))
    F=[(P0+.12,S0+.05),(-5.5,S0+.05),(-5.5,-6.0)]; G=[(-5.5,-2.2),(-5.5,1.9),(-4.98,2.0)]
    for L in (F,G):
        for p,q in zip(L,L[1:]): beam(m,p,q)
    for p in (F[1],F[2],G[0],G[1]): t=1.52+.16*RS.rand(); post_(m,(*p,0),(p[0]+(RS.rand()-.5)*.14,p[1]+(RS.rand()-.5)*.14,t),.12,cap=True)
    m.add(piece(WST,20),(-4.35,1.2,0)); m.add(piece(WST,60),(-3.1,1.15,0),deg=8); m.add(piece(EST,2),(-3.1,1.15,.9),deg=-6)
    mast(m,X,S0-.55,H)
    for p,q in (((b-.05,Y1+OV,lo),(X1+1.45,Y1+1.6,0)),((a+.05,Y1+OV,lo),(X0-1.4,Y1+1.5,0)),((0,Y1+OV,lo),(.15,Y1+1.75,0)),((B_+OV,S0-.3,e-.3),(B_+1.45,S0-.95,0)),((B_+OV,st[1],e-.3),(B_+1.65,st[1]+.1,0)),((B_+OV,st[2],e-.3),(B_+1.6,st[2]-.1,0)),((b-.05,Y0-OV,lo),(X1+1.55,Y0-1.3,0))): line(m,p,q)
    return m
def horse(m,i,x,y):
    pc=piece(EST,i); keep=pc[0][:,2]<3.6; T=np.array([t for t in pc[2] if keep[t].all()]); P,U,_,tx=pc; u,inv=np.unique(T,return_inverse=True); P=P[u]; m.add([P,U[u],inv.reshape(-1,3),tx],(x+(np.ptp(P[:,0])*.84/2)-.95,y,0),scale=.8)
def wing8(m,s,cx=4.90,cy=-5.05,g=2.7,w=1.4,e=2.6,r=4.15,rb=3.80,yb=1.27):
    """A low ridge tent in an L, against the wall of the tall one; its end looks to the gate and is closed."""
    o=w+.35; lo=e-.28; gx=g-.3; M=lambda *R:[(p,q) if s>0 else (q,p) for p,q in [((s*a[0],*a[1:]),(s*b[0],*b[1:])) for a,b in R]]; F=lambda x:x if s>0 else x[::-1]; kw=dict(belly=.12,n=2); g_=lambda a,b:a if s>0 else b
    out=[0,.5,1]
    slope(m,M(((cx+o,cy-o,lo),(cx+o,yb,lo)),((cx,cy,r),(cx,yb,rb))),out,ends=F(('s','v')),sag=(.13,.13),reg=g_('RO','LO'),**kw); slope(m,M(((cx-o,yb,lo),(cx-o,cy+o,lo)),((cx,yb,rb),(cx,cy,r))),out,ends=F(('v','s')),sag=(.10,.13),reg=g_('RI','LI'),**kw)
    slope(m,M(((gx,cy-o,lo),(cx+o,cy-o,lo)),((gx,cy,r),(cx,cy,r))),(0,1),ends=F(('v','s')),sag=(.14,.14),reg=g_('RF','LF'),**kw); slope(m,M(((cx-o,cy+o,lo),(gx,cy+o,lo)),((cx,cy,r),(gx,cy,r))),(0,1),ends=F(('s','v')),sag=(.04,.14),reg=g_('RN','LN'),**kw)
    def W(a,b,f=curtain,**k): f(m,*(((s*a[0],a[1]),(s*b[0],b[1])) if s>0 else ((s*b[0],b[1]),(s*a[0],a[1]))),lo-.03,**k)
    W((cx+w,cy-w),(cx+w,yb),bays=2,ub=(.32,1) if s>0 else (0,.68),reg=g_('WR','WL'),bulge=.13,foot=.12); W((g,cy-w),(cx+w,cy-w),bays=1,ub=(0,.32) if s>0 else (.68,1),reg=g_('WR','WL'),bulge=.13,foot=.12); W((cx-w,yb),(cx-w,cy+w),bays=1,ub=(0,.86) if s>0 else (.14,1),reg=g_('Wr','Wl'),bulge=.10,foot=.10); W((cx-w,cy+w),(g,cy+w),plain,ub=(.86,1) if s>0 else (0,.14),reg=g_('Wr','Wl'))
    closed(m,(s*g,cy),(-s,0),w,r,g_('gr','gl'),.46,g_(-1,1),k=.7)
    for x,y in ((cx+w+.05,cy-w-.05),(g-.04,cy-w-.05),): lean(m,s*x,y,.10)
    line(m,(s*(cx+o),cy-o,lo),(s*(cx+o+.85),cy-o-.75,0))
def stones(m,x,y):
    """The ring of the fire: five stones of our own in place of the cut pieces of wall."""
    m.parts=[p for p in m.parts if p[3]!='stone']
    for i in range(5):
        a=i*2*math.pi/5+.3+RS.rand()*.35; q=1.12+RS.rand()*.12; c=np.array([x+q*math.cos(a),y+q*.92*math.sin(a),0]); r=.24+.12*RS.rand(); b=[c+np.array([r*(.8+.4*RS.rand())*math.cos(a+k*2*math.pi/5),r*(.7+.4*RS.rand())*math.sin(a+k*2*math.pi/5),0]) for k in range(5)]; P=np.array(b+[c+np.array([(RS.rand()-.5)*.12,(RS.rand()-.5)*.12,r*(.95+.4*RS.rand())])]); o=RS.rand(2); m.parts.append((P,(P[:,:2]-c[:2])*.8+o+P[:,2:]*.6,np.array([(k,(k+1)%5,5) for k in range(5)]),'stone'))
def barracks8(E=4.8,R=9.6,H=11.4):
    begin('b'); RS.seed(19); m=Model(); m.roofs=[]; X,Y0,Y1=6.2,1.3,7.3; Y=(Y0+Y1)/2; h=3.0; o=h+OV; lo=E-.35; yf=-.3; a=X+.35; v=yf-.4; SR=.44
    slope(m,[((a,Y1+OV,lo),(-a,Y1+OV,lo)),((a,Y,R),(-a,Y,R))],reg='MB',sag=(.26,SR),belly=.34,n=3,back=1,under=1)
    slope(m,[((-a,Y0-OV,lo),(-o,Y0-OV,lo)),((-a,Y,R),(0,Y,R))],(0,1),reg='ML',sag=(.08,SR),belly=.30,ends=('v','s'),back=1,under=1)
    slope(m,[((o,Y0-OV,lo),(a,Y0-OV,lo)),((0,Y,R),(a,Y,R))],(0,1),reg='MR',sag=(.08,SR),belly=.30,ends=('s','v'),back=1,under=1)
    slope(m,[((-o,Y0-OV,lo),(-o,v,lo)),((0,Y,R),(0,v,R))],(0,1),reg='CL',sag=(.03,.26),belly=.26,ends=('s','v'),back=2,under=1); slope(m,[((o,v,lo),(o,Y0-OV,lo)),((0,v,R),(0,Y,R))],(0,1),reg='CR',sag=(.03,.26),belly=.26,ends=('v','s'),back=2,under=1)
    zw=lo-.03; curtain(m,(X,Y1),(-X,Y1),zw,bays=2,reg='WB')
    for s in (-1,1):
        wing8(m,s); a_,b_=((-X,Y0),(-h,Y0)) if s<0 else ((h,Y0),(X,Y0)); plain(m,a_,b_,zw,(0,.66) if s<0 else (.34,1),'Pl' if s<0 else 'Pr'); a_,b_=((-h,Y0),(-h,yf)) if s<0 else ((h,yf),(h,Y0)); plain(m,a_,b_,zw,(.66,1) if s<0 else (0,.34),'Pl' if s<0 else 'Pr')
        closed(m,(s*X,Y),(s,0),3.0,R,'GR' if s>0 else 'GL',.47 if s>0 else .45,s); [lean(m,s*(X+.06),y,.13) for y in (Y0-.06,Y1+.06)]; lean(m,s*h,yf-.06,.14); post_(m,(s*(X-.05),Y,R-.34),(s*(X+(.85 if s<0 else .55)),Y,R-.32),.12,cap=s<0)
        drawn(m,(0,yf),(0,-1),s,h,R,'Fl' if s<0 else 'Fr')
        line(m,(s*(a-.05),Y1+OV,lo),(s*(X+1.3),Y1+1.45,0))
    # inside, what the way in shows: the cloth of the back wall and of the sides
    for p,q,u0,u1 in (((-X,Y1-.02),(X,Y1-.02),0,.64),((-h+.02,yf),(-h+.02,Y0),.64,.80),((h-.02,Y0),(h-.02,yf),.80,.96)): quad(m,((*p,0),(*q,0),(*q,zw),(*p,zw)),((0,0),)*4,TX); P,U,T,k=m.parts[-1]; m.parts[-1]=(P,np.array([UV('I',u0,1),UV('I',u1,1),UV('I',u1,0),UV('I',u0,0)])*[1,-1]+[0,1],T,k)
    lean(m,0,Y1+.27,.10); line(m,(0,Y1+OV,lo),(-.1,Y1+1.6,0)); post_(m,(0,yf+.4,R-.42),(0,yf-.95,R-.33),.12,cap=True); yard(m,y=-.95,bx=2.62,fy=-3.6); stones(m,.1,-3.6); mast(m,X+.78,Y,H)
    m.parts=[(P+[0,-.7,0],U,T_,x) for P,U,T_,x in m.parts]; m.flag=(m.flag[0],m.flag[1]-.7,m.flag[2]); return m
_rs=np.random.RandomState(5); _g=PT.noise(_rs,64,64,16)*.22+PT.noise(_rs,64,64,5)*.16+_rs.randn(64,64)*.05+.86
DR.TEX['stone']=np.dstack([np.clip(_g*c,0,255) for c in (150,141,124)]+[np.full((64,64),255)]).astype(np.uint8)
_g=(PT.noise(_rs,64,64,12)*.18+_rs.randn(64,64)*.04+.95)*(1.25-.6*np.mgrid[:64,:64][0]/64); DR.TEX['iron']=np.dstack([np.clip(_g*c,0,255) for c in (74,70,66)]+[np.full((64,64),255)]).astype(np.uint8)
if __name__=='__main__':
    import sys; from collections import Counter
    for n,f in (('s',stable8),('b',barracks8)):
        m=f(); c=Counter(); Q=np.concatenate([p[0] for p in m.parts if p[3]==TX])
        for P,U,T,x in m.parts: c[x[-22:]]+=len(T)
        print(n,m.tris,dict(c),Q.min(0).round(2),Q.max(0).round(2))
        if n in sys.argv[1]:
            for az in map(int,sys.argv[2:]): DR.draw(m,az=az,size=(1500,1400),scale=62,off=.62,ss=2,ground=None).save(f'z8_{n}_{az}.png')
