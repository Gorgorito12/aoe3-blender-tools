# SPDX-License-Identifier: GPL-3.0-or-later
"""paint8.py: the canvas of the Cuban tents, third round: every bay of every cloth has its own folds, wear and mend, and no piece of the
picture is used twice or mirrored. One picture for each building (tents8_s.png, tents8_b.png). The brush is paint7's; what is new is that a bay
has a character (BAY), the same one that tents8.py gives to its shape: how slack it hangs, where its lowest point is, from which pole it is pulled."""
import sys; import paint7 as P7; from paint7 import *
U=62; N=512; GUT=2                                # points painted for each game unit; side of the picture; gutter between two cloths
def B(rolls=4,slack=1.0,skew=0.0,tilt=0.0,gather=(1,1),ties=(1,1),wide=1.0,k=1.0,diag=(),crease=(),wr=4,mid=None):
    """One bay. rolls: how many folds hang; slack: how deep (the shape too); skew: where the lowest point is; tilt: + the right end of the folds is lower;
    gather, ties: how much is pulled from each pole and from each tie of the eave; diag: ((from which pole -1/1, how many),); crease: ((left, right, depth),)."""
    return dict(rolls=rolls,slack=slack,skew=skew,tilt=tilt,gather=gather,ties=ties,wide=wide,k=k,diag=diag,crease=crease,wr=wr,mid=mid)
def hang8(V,rs,xa,xb,h,b):
    L=xb-xa; j=lambda s:(rs.rand()-.5)*s; n=b['rolls']; W=b['wide']*np.clip(math.sqrt(L*h)/290,.62,1.35)*1.2; k=b['k']; c=.5+b['skew']; tl=max(0,-b['tilt']); tr=max(0,b['tilt'])
    for i in range(n):
        q=(i+.45+j(.45))/n; d=(.12+.92*q)*(.55+.45*b['slack']); s_=(.03+.40*q)*L*.5; l,r=h*(.02+.20*q+tl*q),h*(.02+.20*q+tr*q); low=min(h*d*1.75,h*1.95)
        stroke(V,(xa+s_*.25+j(.05)*L,l),(xa+L*(c+j(.12)),max(low,(l+r)/2+h*.06)),(xb-s_*.25+j(.05)*L,r),(7+14*q)*W*(.75+.5*rs.rand()),k*(.42-.20*q)*(.75+.5*rs.rand()),rs,ends=(.08+.10*rs.rand(),.08+.10*rs.rand()))
    for s,x,g,t in ((1,xa,b['gather'][0],b['ties'][0]),(-1,xb,b['gather'][1],b['ties'][1])):
        m=int(round(5*g))
        for i in range(m):
            q=(i+.35+j(.6))/m; X=x+s*L*(.03+(.30+.14*g)*q); Y=h*(1.02-.34*q*q+j(.06)); stroke(V,(x+s*3,2),(x+s*L*(.02+.12*q),h*(.52+.14*q)),(X,Y),(5.5+5.5*q)*W*(.7+.6*rs.rand()),k*min(1.25,.7+.3*g)*(.40-.17*q),rs,ends=(.05,.45+.2*rs.rand()))
        m=int(round(4*t))
        for i in range(m):
            q=(i+.4+j(.6))/m; l=h*(.20+.30*rs.rand())*(.7+.3*t); g_=math.radians(84-68*q); stroke(V,(x+s*2,h-2),(x+s*math.cos(g_)*l*.6,h-math.sin(g_)*l*.42),(x+s*math.cos(g_)*l,h-math.sin(g_)*l),(4.5+4.5*q)*W,k*.34,rs,ends=(.05,.6))
    for s,m in b['diag']:                         # the cloth is pulled from a pole to the tie on the other side
        x0,x1=(xa,xb) if s<0 else (xb,xa)
        for i in range(m): q=(i+.5+j(.4))/m; e=(q-.5)*.5; stroke(V,(x0+(x1-x0)*max(.01,e*.5),h*max(.01,-e*.3)),(x0+(x1-x0)*(.50-e*.55),h*(.50+e*.70)),(x0+(x1-x0)*(.99-max(0,e)*.55),h*(1.0-max(0,-e)*.75)),(7+4*rs.rand())*W,k*.36*(.8+.4*rs.rand()),rs,ends=(.10,.16))
    if b['mid'] is not None:                      # a tie between the poles
        x=xa+L*b['mid']
        for i in range(5): g_=math.radians(28+31*i+j(16)); l=h*(.28+.22*rs.rand()); stroke(V,(x,h-2),(x+math.cos(g_)*l*.5+j(8),h-math.sin(g_)*l*.55),(x+math.cos(g_)*l,h-math.sin(g_)*l),7*W,k*.32,rs,ends=(.05,.6))
    for a,e,g in b['crease']:                     # it was folded there when it was carried: a straight line that comes and goes
        X=np.linspace(xa+L*.03,xb-L*.03,5)
        for p,q in zip(X,X[1:]):
            y=lambda x:h*(a+(e-a)*(x-xa)/L)
            stroke(V,(p-6,y(p)+j(4)),((p+q)/2,y((p+q)/2)+j(5)),(q+6,y(q)+j(4)),3.6,.42*g*(.55+.6*rs.rand()),rs,ends=(.12,.12))
    for _ in range(b['wr']):
        x,y=xa+L*(.12+.76*rs.rand()),h*(.15+.7*rs.rand()); g_=rs.rand()*math.pi; l=16+34*rs.rand(); dx,dy=math.cos(g_)*l,math.sin(g_)*l*.6; stroke(V,(x-dx,y-dy),(x+j(20),y+j(20)),(x+dx,y+dy),4+3*rs.rand(),.17,rs,ends=(.3,.4))
def foot(rs,h,a,b): return min(.845,1-(a+b*rs.rand())*U/h)        # the mud reaches about as high on a tall cloth as on a low one
def humps(b,t):
    """How deep a bay hangs at t (0 to 1): 0 at its poles, 1 at its lowest point. The painter and the shape use the same curve."""
    t=np.clip(t,0,1); g=math.log(.5)/math.log(.5+b['skew']); q=t**g; return 4*q*(1-q)
def fields(seed,w,h):
    """The slow changes of colour of a whole cloth, laid flat: the two slopes of a roof take theirs from it, so nothing jumps at the ridge."""
    rs=np.random.RandomState(seed); return dict(tone=noise(rs,h,w,46,30)*.05+noise(rs,h,w,150)*.10,dirt=np.clip(fbm(rs,h,w,((95,.6),(34,.4),(11,.12)))-.12,0,1),grey=np.clip(noise(rs,h,w,84)*.8,0,1),green=np.clip(noise(rs,h,w,46)-.15,0,1),sun=noise(rs,h,w,50))
def cut(f,sl,turn=False,size=None):
    r={}
    for k,a in f.items():
        a=a[sl]; a=a[::-1,::-1] if turn else a
        if size and a.shape!=size: a=np.asarray(Image.fromarray(a.astype(np.float32)).resize((size[1],size[0]),Image.BICUBIC)).astype(float)
        r[k]=a
    return r
KINDS=('rect','tri','strip','darn','square','corner'); _turn=[0]
def patch8(a,rs,cx,cy,w,h,deg,col):
    """A mend. Each one has another shape than the one before: a piece laid square, a corner, a long strip, a darn of thread alone, a piece with a cut corner."""
    H,W=a.shape[:2]; kind=KINDS[_turn[0]%len(KINDS)]; _turn[0]+=1; r=math.radians(deg); j=lambda q:(rs.rand()-.5)*q
    if kind=='strip': w,h=(w*1.75,h*.50) if rs.rand()<.5 else (w*.50,h*1.7)
    if kind=='square': w=h=(w+h)*.40
    c={'tri':[(-w*.6,h*.5),(-w*.05,-h*.6),(w*.6,h*.42)],'corner':[(-w*.5,-h*.5),(w*.15,-h*.52),(w*.52,-h*.12),(w*.5,h*.5),(-w*.52,h*.46)]}.get(kind,[(-w*.5,-h*.5),(w*.1,-h*.5-2),(w*.5,-h*.5+2),(w*.5-1,h*.5),(0,h*.5+2),(-w*.5+2,h*.5-1)])
    P=[(cx+(x+j(4))*math.cos(r)-(y+j(4))*math.sin(r),cy+(x+j(4))*math.sin(r)+(y+j(4))*math.cos(r)) for x,y in c]; yy,xx=grid(H,W); X=(xx-cx)*math.cos(r)+(yy-cy)*math.sin(r); Y=-(xx-cx)*math.sin(r)+(yy-cy)*math.cos(r); th=np.array([92,74,54])
    if kind=='darn':                              # no piece of cloth: threads crossed over a worn place
        q=sm(1.05,.6,np.hypot(X/(w*.42),Y/(h*.38))+noise(rs,H,W,14)*.2); t=np.clip(np.sin(X*.85)*.5+np.sin(Y*.85)*.5+.15,0,1); a[:]=multiply(a,(.86,.80,.70),q*.5); a[:]=mix(a,(188,168,130),q*t*.45); return
    m=poly(H,W,P,1.0); sh=np.roll(np.roll(poly(H,W,P,3.0),4,0),3,1); a[:]=multiply(a,(.62,.56,.48),np.clip(sh-m,0,1)*.60); g=rs.rand()*math.pi; t=1+.03*np.sin((xx*math.cos(g)+yy*math.sin(g))*(.4+.3*rs.rand()))+.06*noise(rs,H,W,16)
    a[:]=a*(1-m[...,None])+(a*.55+CREAM*.45)*np.array(col)*t[...,None]*m[...,None]; e=np.clip(m-poly(H,W,P,3.2),0,1); a[:]=a*(1+.30*e[...,None]); step=7+rs.rand()*6; ln=2.6+1.6*rs.rand()
    for i in range(len(P)):
        p,q=np.array(P[i]),np.array(P[(i+1)%len(P)]); L=np.hypot(*(q-p)); n=max(1,int(L/step)); d=(q-p)/max(L,1e-6); nn=np.array([-d[1],d[0]])
        for k in range(n):
            if rs.rand()<.12: continue
            z=p+(q-p)*(k+.5)/n
            for f in np.linspace(-ln,ln,8):
                x,y=(z+nn*f+d*f*.3).round().astype(int)
                if 0<=x<W and 0<=y<H: a[y,x]=a[y,x]*.50+th*.50
def wear(a,rs,items):
    """items, by fractions of the cloth: ('s',x,y,rx,ry,k) stain, ('p',x,y,w,h,deg,colour) patch, ('t',x,y,dx,dy) tear, ('n',x0,x1,m) a strip of newer or older canvas between two seams. Sizes in units."""
    h,w=a.shape[:2]
    for i in items:
        if i[0]=='s': stain(a,rs,w*i[1],h*i[2],i[3]*U,i[4]*U,k=i[5])
        if i[0]=='p': patch8(a,rs,w*i[1],h*i[2],i[3]*U,i[4]*U,i[5],i[6])
        if i[0]=='t': tear(a,rs,w*i[1],h*i[2],i[3]*U,i[4]*U)
def slope8(seed,w,h,cols,bays,f,seams,items=(),fade=1.0,dirty=1.0,rain=1.0):
    rs=np.random.RandomState(seed); yy,xx=grid(h,w); u=xx/w; v=yy/h; V=np.zeros((h,w))
    for a,b,y in zip(cols,cols[1:],bays):
        hang8(V,rs,a*w,b*w,h,y); V-=humps(y,(u-a)/(b-a))*((u>=a)&(u<=b))*.20*y['slack']*np.sin(np.clip(v*1.1,0,1)*math.pi)**1.5
    for c in cols: V+=.12*np.exp(-((u-c)/.022)**2)*(1-.5*v)
    V+=.06*(1-v); a=tone(V+f['tone'],CREAM)
    for i in items:
        if i[0]=='n': m=sm(i[1]-.004,i[1]+.004,u)*sm(i[2]+.004,i[2]-.004,u); a=a*(1+(np.array(i[3])-1)*m[...,None])
    for x in seams: seam(a,rs,x=w*x,s=.62)
    seam(a,rs,y=h-9,s=.8); a=mix(a,(222,213,189),np.exp(-(yy/(h*.20))**2)*.38*fade*(.7+.3*f['sun'])); a=multiply(a,(.80,.74,.62),sm(.78,1.02,v+f['tone']*1.2)*.55*dirty)
    runs(a,rs,int(w/30*dirty*rain),h*.2,h,k=.46); a=multiply(a,(.86,.80,.68),f['grey']*.55*dirty); a=multiply(a,(.80,.74,.62),f['dirt']*.62*dirty); a=multiply(a,(.84,.87,.72),f['green']*sm(.45,1,v)*.55*dirty)
    a=multiply(a,(.72,.66,.56),np.exp(-(yy/5)**2)*.6); wear(a,rs,items); return finish(a,rs)
def wall8(seed,w,h,cols,items=(),amp=1.0,crease=(),dirty=1.0):
    """A wall: it hangs from its upper edge at `cols`, each drop with its own fall, and is muddy where it lies on the ground."""
    rs=np.random.RandomState(seed); yy,xx=grid(h,w); u,v=xx/w,yy/h; V=np.zeros((h,w)); j=lambda s:(rs.rand()-.5)*s
    for a,b in zip(cols,cols[1:]):
        x0,x1=a*w,b*w; L=x1-x0; g=amp*(.65+.7*rs.rand()); c=.5+j(.4); n=1+int(rs.rand()*4); e=(.5+rs.rand(),.5+rs.rand())
        for i in range(n): d=(.10+.62*(i+.5+j(.4))/n)*(.6+.7*rs.rand()); stroke(V,(x0+4,2+j(6)),(x0+L*c,h*d*1.7),(x1-4,2+h*.10*rs.rand()),7+9*d,g*.30*(1-d*.6),rs,ends=(.1,.1))
        for s,x,z in ((1,x0,e[0]),(-1,x1,e[1])):
            m=1+int(round(2.4*z))
            for i in range(m): q=(i+.4+j(.6))/m*.5; X=x+s*L*(q+j(.10)); stroke(V,(x+s*2,2),(x+s*L*q*.35,h*(.36+.14*rs.rand())),(X,h*(1.0+j(.10))),6+9*q,z*g*(.36-.25*q),rs,ends=(.04,.12))
        for _ in range(1+int(rs.rand()*3)): x=x0+L*(.1+.8*rs.rand()); stroke(V,(x,h*(.40+.3*rs.rand())),(x+j(18),h*.8),(x+j(40),h*1.02),6+5*rs.rand(),.22*g,rs,ends=(.4,.05))
    for a,e,g in crease:
        X=np.linspace(2,w-2,6)
        for p,q in zip(X,X[1:]): stroke(V,(p-5,h*(a+(e-a)*p/w)+j(4)),((p+q)/2,h*(a+(e-a)*(p+q)/2/w)+j(5)),(q+5,h*(a+(e-a)*q/w)+j(4)),3.4,.40*g*(.5+.6*rs.rand()),rs,ends=(.12,.12))
    V+=-.16-.06*np.exp(-((v-.93)/.09)**2)-.26*np.exp(-(v/.10)**2)+.10*np.sin(np.clip(v*1.3-.2,0,1)*math.pi); a=cloth(None,V,CREAM*.93,rs)
    for i in items:
        if i[0]=='n': m=sm(i[1]-.004,i[1]+.004,u)*sm(i[2]+.004,i[2]-.004,u); a=a*(1+(np.array(i[3])-1)*m[...,None])
    for x in cols[1:-1]: seam(a,rs,x=w*x+j(6),s=.62)
    a=multiply(a,(.80,.74,.62),np.clip(fbm(rs,h,w,((90,.6),(34,.4),(11,.12)))-.10,0,1)*.60*dirty); runs(a,rs,max(2,int(w/42)),0,h*.8,k=.35); wear(a,rs,items); a=mud(a,rs,v,foot(rs,h,.80,.35)); return grass(finish(a,rs),rs,max(8,int(w/8)))
def gable8(seed,w,h,ev,lap=.47,side=1,n=(6,4,4),k=(1.0,1.0),laces=7,items=(),seams=(.33,.66)):
    """The end of a tent. ev: how far under the peak its corners are (0 to 1); side: which of the two cloths lies outside (1 the right one); k: how much each cloth is pulled."""
    rs=np.random.RandomState(seed); yy,xx=grid(h,w); u,v=xx/w,yy/h; L=(lap if side>0 else 1-lap)*w; V=np.zeros((h,w)); j=lambda s:(rs.rand()-.5)*s; ev=h*ev; o=h-ev
    for (s_,e),g in zip(((-1,0),(1,w)),k):
        K=abs(e-L); U_=np.zeros((h,w)); m=n[0]+int(rs.rand()*3)-1; r=np.clip(h/520,.62,1.1)
        for i in range(m): q=(i+.3+j(.5))/m; stroke(U_,(L+s_*3,h*(.02+.03*i)),(L+s_*K*(.14+.14*q+j(.06)),ev*(.92+.40*q+j(.16))),(e-s_*K*.02,ev+o*(.02+.62*q*q)),(8+7*q)*r*(.75+.5*rs.rand()),g*(.46-.10*q),rs,ends=(.05,.10))
        m=n[1]+int(rs.rand()*3)-1
        for i in range(m): q=(i+.5+j(.5))/m; stroke(U_,(e-s_*3,ev+o*.03),(e-s_*K*(.18+.28*q),ev+o*(.28+.62*q)),(L+s_*K*.05,ev+o*(.04+.74*q+j(.10))),(8+5*q)*r,g*(.38-.08*q),rs,ends=(.06,.25))
        m=max(1,n[2]+int(rs.rand()*3)-1)
        for i in range(m): q=(i+.5+j(.7))/m; x=L+s_*K*(.08+.84*q); stroke(U_,(x-s_*K*(.10+j(.2)),h*(.58+.20*rs.rand())),(x,h*.84),(x+s_*K*j(.24),h*1.01),(6+6*rs.rand())*r,.26*g,rs,ends=(.4,.05))
        V+=U_*((xx<L) if s_<0 else (xx>=L))
    V+=-.12-.08*v; a=cloth(None,V,CREAM*.95,rs)
    for i in items:
        if i[0]=='n': m=sm(i[1]-.004,i[1]+.004,u)*sm(i[2]+.004,i[2]-.004,u); a=a*(1+(np.array(i[3])-1)*m[...,None])
    for f in seams: seam(a,rs,x=L*f+rs.rand()*8-4,s=.55); seam(a,rs,x=L+(w-L)*f+rs.rand()*8-4,s=.55)
    e=L+np.interp(yy[:,0],np.linspace(0,h,9),rs.rand(9)*6-3)[:,None]; d=(xx-e)*side; a=multiply(a,(.58,.52,.44),np.where(d<0,np.exp(d/9),0)*.72); a=mix(a,(222,212,187),np.where(d>=0,np.exp(-((d-3)/2.6)**2),0)*.55); a=multiply(a,(.80,.74,.64),np.where(d>=0,np.exp(-((d-11)/2.0)**2),0)*.35)
    runs(a,rs,max(3,int(w/28)),h*.15,h*.95,k=.44); a=multiply(a,(.80,.74,.62),np.clip(fbm(rs,h,w,((90,.6),(34,.4),(11,.12)))-.10,0,1)*.60); wear(a,rs,items); a=mud(a,rs,v,foot(rs,h,.95,.4)); a=finish(a,rs); a=lace8(a,rs,L,h,laces); return grass(a,rs,max(10,int(w/8)))
def lace8(a,rs,L,h,n):
    H,W=a.shape[:2]; c=np.zeros((H,W)); yy,xx=grid(H,W)
    def ln(p,q,r=1.5): t=np.clip(((xx-p[0])*(q[0]-p[0])+(yy-p[1])*(q[1]-p[1]))/(((q[0]-p[0])**2+(q[1]-p[1])**2)+1e-6),0,1); return np.clip(r+.7-np.hypot(xx-p[0]-t*(q[0]-p[0]),yy-p[1]-t*(q[1]-p[1])),0,1)
    y=[h*(.15+.74*i/(n-1))+(rs.rand()-.5)*h*.035 for i in range(n)]; k=1 if rs.rand()<.5 else -1
    for p,q in zip(y,y[1:]): o=8+rs.rand()*4; c=np.maximum(c,ln((L-o*k,p),(L+o*k,q))); k=-k
    for p in y: c=np.maximum(c,ln((L-9-rs.rand()*2,p),(L+9+rs.rand()*3,p+rs.rand()*3-1),1.7))
    c=np.maximum(c,ln((L,y[-1]),(L-5-rs.rand()*5,y[-1]+14+rs.rand()*10))); c=np.maximum(c,ln((L,y[-1]),(L+5+rs.rand()*6,y[-1]+12+rs.rand()*10))); s=np.roll(np.roll(c,3,0),2,1); a=multiply(a,(.50,.43,.35),blur(s,1.2)*.75); g=.9+.2*np.sin(yy*1.3+xx*1.1); return a*(1-c[...,None])+np.array([172,146,102])*g[...,None]*c[...,None]
def flap8(seed,w,h,side,tie=.70,n=(11,6),items=()):
    """A cloth of the way in, drawn to its post and tied there. side -1: the post is on the left."""
    rs=np.random.RandomState(seed); yy,xx=grid(h,w); X_=lambda x:x if side<0 else w-x; u=(xx if side<0 else w-xx)/w; v=yy/h; V=np.zeros((h,w)); j=lambda s:(rs.rand()-.5)*s; T=(X_(5),h*tie)
    for i in range(n[0]): q=(i+.3+j(.6))/n[0]; X,Y=(w*1.02,h*(1-q*1.9)*.62) if q<.5 else (w*(1.02-(q-.5)*1.9),-2); stroke(V,T,(X_(X*(.42+j(.14))),Y+(h*tie-Y)*(.66+j(.14))),(X_(X),Y),8+6*rs.rand(),(.42-.12*q)*(.75+.5*rs.rand()),rs,ends=(.05,.30))
    for i in range(n[1]): q=(i+.4+j(.5))/n[1]; stroke(V,T,(X_(w*q*.35),h*(tie+.12)),(X_(w*q*1.05),h*1.02),7+5*q,.38,rs,ends=(.06,.15))
    V+=-.18-.30*np.exp(-(np.hypot(u*1.6,(v-tie)*2)/.20)**2); a=cloth(None,V,CREAM*.94,rs); seam(a,rs,x=X_(w*(.45+.2*rs.rand())),s=.5); runs(a,rs,6,0,h*.7,k=.3); wear(a,rs,items); a=mud(a,rs,v,foot(rs,h,.9,.2))
    a=mix(a,(150,120,76),np.exp(-((yy-h*tie-np.sin(u*6)*3)/5)**2)*sm(.62,.40,u)*.95); a=mix(a,(222,212,187),np.exp(-((u-.985)/.012)**2)*.5); return finish(a,rs)
# ---------------------------------------------------------------- what each cloth is
OLD,NEW,GREY=(.965,.945,.905),(1.035,1.035,1.03),(.97,.972,.965); C1,C2,C3,C4=(.93,.87,.76),(.90,.90,.87),(1.05,1.04,1.01),(.85,.80,.71)
BAYS={'s':dict(
 TF=[B(5,1.25,-.10,0,(1.1,.5),(.5,1.2),1.15),B(2,.55,.12,.30,(.4,1.5),(1.3,.3),.9,diag=((1,4),),wr=6)],
 TB=[B(6,.80,.14,-.28,(1.5,.4),(.4,.9),.80,crease=((.46,.40,.9),)),B(3,1.45,-.06,.05,(.6,.9),(1.2,.6),1.5,.95)],
 LE=[B(6,.75,.10,.34,(.5,1.3),(1.1,.3),.8),B(3,1.40,-.12,-.05,(1,.7),(.4,1.2),1.45),B(2,.50,0,0,(1.3,.4),(.4,1.3),.9,diag=((-1,4),),crease=((.36,.52,.8),))],
 LW=[B(3,1.05,.16,0,(.5,1.1),(1,.4),1.35),B(1,.55,0,0,(.6,.6),(1.5,1.5),1.0,mid=.55,wr=7),B(7,.90,-.14,-.36,(1.4,.4),(.3,.9),.75)]),
 'b':dict(
 MB=[B(3,1.40,.10,-.06,(.6,1.0),(1.2,.5),1.45),B(6,.75,-.12,.30,(.4,1.5),(.9,.4),.85,crease=((.40,.50,.9),))],
 ML=[B(5,1.10,-.12,-.22,(1.4,.6),(.5,1.0),1.0)],MR=[B(2,.60,.10,.10,(.5,1.4),(1.3,.4),.95,diag=((-1,4),),wr=6)],
 CL=[B(3,1.10,.10,.12,(1.4,.4),(.4,1.1),1.2)],CR=[B(6,.70,-.12,-.30,(.4,1.3),(1.2,.3),.75,crease=((.62,.55,.8),))],
 RO=[B(2,.60,0,.10,(1.4,.5),(.5,1.3),.95,diag=((-1,3),)),B(4,1.35,.12,0,(.6,1.0),(1.1,.4),1.35)],RI=[B(6,.80,-.10,.32,(.5,1.2),(1.0,.4),.75),B(1,.70,.06,-.2,(1.3,.3),(.5,1.4),1.0,mid=.40,crease=((.30,.44,.9),),wr=7)],
 RF=[B(3,1.25,-.12,.10,(.5,1.4),(1.2,.6),1.25)],RN=[B(4,.70,0,-.2,(1.3,.4),(.5,1.0),.8)],
 LO=[B(6,.85,.14,-.30,(1.2,.4),(.4,1.1),.80,crease=((.50,.44,.8),)),B(3,1.30,-.08,.16,(.6,1.3),(1.2,.5),1.3)],LI=[B(3,1.30,.12,0,(1.0,.5),(.5,1.2),1.4),B(1,.60,-.05,.2,(.5,1.3),(1.4,.5),.9,diag=((1,3),),wr=6)],
 LF=[B(5,.75,.10,-.24,(1.4,.5),(.4,1.2),.85,mid=.42)],LN=[B(2,1.15,-.1,.15,(.5,1.2),(1.1,.4),1.3)])}
def roofs(bd,out,size):
    """The slopes, two by two over their ridge."""
    Y=BAYS[bd]; full=lambda n:tuple(i/n for i in range(n+1))
    def pair(a,b,seed,sa,sb,ia,ib,da=1.0,db=1.0,fa=1.0,fb=1.0,ra=1.0,rb=1.0):
        w,h=size(a); w2,h2=size(b); f=fields(seed,w,h+h2); out[a]=slope8(seed+1,w,h,full(len(Y[a])),Y[a],cut(f,np.s_[h2:,:]),sa,ia,fa,da,ra); out[b]=slope8(seed+2,w2,h2,full(len(Y[b])),Y[b],cut(f,np.s_[:h2,:],True,(h2,w2)),sb,ib,fb,db,rb)
    if bd=='s':
        pair('TF','TB',100,(.14,.31,.5,.69,.84),(.19,.36,.55,.73,.88),
             [('n',.69,.84,NEW),('s',.33,.74,.95,.42,.36),('s',.93,.30,.5,.3,.24),('p',.585,.66,.74,.60,-9,C1),('t',.21,.30,.14,.80)],
             [('n',.36,.55,OLD),('s',.74,.62,.85,.62,.40),('s',.08,.80,.6,.4,.32),('p',.255,.70,.62,.86,6,C2),('t',.62,.36,.62,.16)],1.0,1.2,1.1,.8,.8,1.2)
        pair('LE','LW',130,(.10,.27,.42,.58,.76,.90),(.16,.30,.50,.66,.83),
             [('n',.42,.58,GREY),('s',.50,.70,.75,.34,.36),('s',.14,.55,.42,.5,.28),('p',.71,.44,.66,.50,11,C3),('t',.90,.40,.12,.62)],
             [('n',.66,.83,OLD),('n',.0,.16,NEW),('s',.28,.40,.62,.55,.34),('s',.83,.80,.8,.4,.36),('p',.115,.68,.58,.52,-6,C1),('t',.47,.66,.64,-.14)],1.15,.95,1.0,1.15,1.3,.8)
    else:
        w,h=size('MB'); hw,hf=size('ML'); f=fields(200,w,h+hf); out['MB']=slope8(201,w,h,(0,.5,1),Y['MB'],cut(f,np.s_[:h,:],True),(.12,.26,.41,.57,.74,.90),[('n',.41,.57,OLD),('s',.24,.72,1.0,.55,.40),('s',.90,.42,.6,.7,.30),('p',.345,.38,.80,.62,-5,C2),('t',.62,.30,.16,.9)],.85,1.2)
        out['ML']=slope8(202,hw,hf,(0,1),Y['ML'],cut(f,np.s_[h:,:w//2],False,(hf,hw)),(.30,.64),[('n',.64,1,NEW),('s',.62,.76,.75,.5,.36),('p',.24,.34,.5,.62,7,C4),('t',.46,.40,.16,.74)],1.05,1.0,.9)
        w2,h2=size('MR'); out['MR']=slope8(203,w2,h2,(0,1),Y['MR'],cut(f,np.s_[h:,w//2:],False,(h2,w2)),(.22,.50,.80),[('s',.30,.52,.55,.8,.32),('s',.84,.84,.6,.4,.36),('p',.66,.62,.76,.56,-12,C1)],1.1,.95)
        pair('CL','CR',210,(.36,.70),(.28,.60),[('n',.36,.70,GREY),('s',.70,.40,.5,.7,.32),('p',.40,.70,.50,.84,4,C3)],[('s',.30,.72,.6,.5,.38),('p',.70,.36,.62,.46,-10,C2),('t',.40,.40,.10,.66)],.95,1.15,1.1,.9)
        pair('RO','RI',220,(.13,.30,.47,.66,.85),(.20,.42,.62,.80),[('n',.47,.66,NEW),('s',.62,.66,.7,.36,.36),('p',.17,.52,.56,.48,-8,C1),('t',.80,.34,.50,.12)],[('s',.26,.60,.55,.42,.36),('p',.72,.46,.48,.60,9,C4)],1.1,1.0)
        pair('RF','RN',230,(.22,.52,.80),(.5,),[('s',.36,.56,.55,.45,.34),('p',.70,.60,.62,.44,7,C2)],[('t',.52,.40,.08,.5)],1.0,1.1)
        pair('LO','LI',240,(.18,.37,.55,.71,.88),(.14,.33,.55,.76),[('n',.18,.37,OLD),('s',.22,.70,.6,.4,.32),('p',.63,.40,.5,.66,12,C3)],[('n',.55,.76,GREY),('s',.80,.62,.65,.4,.38),('t',.34,.44,.44,-.16)],.95,1.15)
        pair('LF','LN',250,(.30,.62,.86),(.46,),[('n',.30,.62,NEW),('s',.80,.64,.5,.4,.36),('t',.24,.36,.12,.56)],[('s',.5,.6,.35,.4,.32),('p',.42,.40,.42,.46,-9,C4)],1.1,.95)
def walls(bd,out,size):
    c=lambda *q:(0,*q,1); W=lambda k,seed,cols,items=(),**kw: out.__setitem__(k,wall8(seed,*size(k),cols,items,**kw)); G=lambda key,seed,ev,**kw: out.__setitem__(key,gable8(seed,*size(key),ev,**kw))
    if bd=='s':
        W('WB',301,c(.15,.34,.50,.63,.83),[('n',.34,.50,OLD),('s',.24,.40,.5,.6,.32),('p',.71,.56,.60,.68,5,C1)]); W('WF',302,c(.30,.66),[('s',.76,.46,.45,.55,.34),('p',.40,.62,.5,.6,-9,C2)],amp=1.15); W('W2',303,c(.24,.52,.80),amp=.8)
        W('WL',304,c(.12,.25,.36,.50,.64,.75,.88),[('n',.64,.75,NEW),('s',.43,.44,.45,.5,.34),('p',.18,.52,.55,.5,8,C4),('p',.80,.44,.48,.58,-3,C1),('t',.60,.40,.10,.55)],crease=((.34,.30,.7),))
        G('GA',311,.41,lap=.47,side=1,k=(1.0,.7),laces=7,items=[('s',.80,.72,.5,.65,.32),('p',.20,.70,.60,.70,-6,C1),('t',.70,.52,.2,.62)]); G('GB',312,.41,lap=.44,side=-1,n=(4,5,3),k=(.6,1.15),laces=6,items=[('n',0,.2,OLD),('s',.24,.60,.55,.5,.34),('p',.76,.66,.52,.80,8,C3)],seams=(.40,.72))
        G('GL',313,.28,lap=.45,side=1,n=(5,3,5),k=(1.1,.8),laces=5,items=[('s',.24,.52,.42,.45,.34),('p',.76,.58,.46,.54,10,C4)],seams=(.5,))
    else:
        W('WB',401,c(.11,.27,.38,.50,.66,.78,.90),[('n',.66,.78,NEW),('s',.32,.46,.6,.5,.34),('p',.58,.48,.62,.66,-6,C3),('p',.19,.62,.48,.52,9,C1),('t',.84,.36,.12,.66)],amp=1.1)
        W('WR',402,c(.15,.30,.47,.62,.80),[('s',.22,.50,.4,.42,.34),('p',.54,.52,.44,.5,6,C2)]); W('WL',403,c(.20,.36,.52,.70,.86),[('n',.36,.52,OLD),('s',.78,.46,.45,.4,.34),('p',.10,.48,.46,.42,-5,C4),('t',.61,.40,.36,.10)],amp=.9,crease=((.40,.46,.7),))
        W('Wr',404,c(.28,.58,.84),[('s',.44,.5,.4,.36,.32)],amp=.8); W('Wl',405,c(.20,.46,.70),[('p',.34,.52,.42,.48,7,C3)],amp=1.15); W('Pr',406,c(.34,.66),[('s',.3,.4,.4,.5,.3)]); W('Pl',407,c(.26,.60,.82),[('p',.44,.5,.5,.6,-7,C2)])
        G('GR',411,.54,lap=.47,side=1,k=(.8,1.1),laces=8,items=[('n',.80,1,OLD),('s',.24,.66,.6,.6,.34),('p',.74,.74,.62,.72,7,C2),('t',.30,.80,.44,.2)]); G('GL',412,.54,lap=.45,side=-1,n=(5,5,3),k=(1.15,.65),laces=7,items=[('s',.70,.62,.55,.7,.34),('p',.22,.68,.56,.84,-5,C1)],seams=(.38,.70))
        G('gr',417,.44,lap=.46,side=-1,n=(3,5,2),k=(.55,1.3),laces=5,items=[('p',.26,.70,.40,.42,-8,C3)],seams=(.5,)); G('gl',414,.44,lap=.46,side=1,n=(5,3,2),k=(.8,1.2),laces=4,items=[('s',.74,.66,.3,.36,.34)],seams=(.55,))
        out['Fl']=flap8(421,*size('Fl'),-1,items=[('s',.6,.3,.4,.6,.3)]); out['Fr']=flap8(422,*size('Fr'),1,n=(8,5),items=[('p',.42,.28,.44,.6,9,C2)])
    w,h=size('I'); rs=np.random.RandomState(61); f=fields(60,w,h); out['I']=np.clip(slope8(61,w,h,(0,.5,1),[B(4,1.1,.1,.1),B(3,.7,-.1,-.2)],f,(.2,.45,.7),fade=0)*np.array([.44,.40,.35]),0,255)
# the cloths and their size in game units (width, height), how sharp (1 = the roofs)
CLOTHS={'s':dict(TF=(10.5,4.7,1),TB=(10.5,4.7,1),LE=(11.5,2.95,1),LW=(11.5,4.25,1),WB=(9.8,4.8,.84),WF=(4.9,4.8,.84),W2=(4.9,2.0,.6),WL=(11.2,3.2,.84),GA=(5.6,8.3,.92),GB=(5.6,8.3,.92),GL=(4.6,4.45,.92),I=(6,2.4,.55)),
 'b':dict(MB=(13.1,5.9,1),ML=(4.9,5.9,1),MR=(4.9,5.9,1),CL=(3.6,6.1,1),CR=(3.6,6.1,1),RO=(8,2.5,1),RI=(5.6,2.5,1),RF=(4.2,2.5,1),RN=(1.7,2.5,1),LO=(8,2.5,1),LI=(5.6,2.5,1),LF=(4.2,2.5,1),LN=(1.7,2.5,1),
          WB=(12.4,4.4,.80),WR=(11.2,2.3,.86),WL=(11.2,2.3,.86),Wr=(5.6,2.3,.70),Wl=(5.6,2.3,.70),Pr=(4.8,4.4,.60),Pl=(4.8,4.4,.60),GR=(6,9.6,.86),GL=(6,9.6,.86),gr=(2.8,4.15,.92),gl=(2.8,4.15,.92),Fl=(2.7,7.6,.80),Fr=(2.7,7.6,.80),I=(6,2.4,.55))}
FIX=dict(P=(22,120),Q=(22,120),T=(252,17),R=(126,6))
def pack(rects,n):
    """Each rectangle in the best free place (shortest side left); None when they do not fit."""
    free=[(0,0,n,n)]; out={}
    for k,(w,h) in sorted(rects.items(),key=lambda q:-max(q[1])*1000-min(q[1])):
        c=[(min(fw-w,fh-h),max(fw-w,fh-h),x,y) for x,y,fw,fh in free if fw>=w and fh>=h]
        if not c: return None
        _,_,x,y=min(c); out[k]=(x,y,x+w,y+h); new=[]
        for X,Y,W,H in free:
            if x>=X+W or x+w<=X or y>=Y+H or y+h<=Y: new.append((X,Y,W,H)); continue
            if x>X: new.append((X,Y,x-X,H))
            if x+w<X+W: new.append((x+w,Y,X+W-x-w,H))
            if y>Y: new.append((X,Y,W,y-Y))
            if y+h<Y+H: new.append((X,y+h,W,Y+H-y-h))
        free=[a for i,a in enumerate(new) if not any(i!=j and a[0]>=b[0] and a[1]>=b[1] and a[0]+a[2]<=b[0]+b[2] and a[1]+a[3]<=b[1]+b[3] and (a!=b or i>j) for j,b in enumerate(new))]
    return out
def layout(bd,n=N):
    best=None
    for d in np.arange(12,34,.1):
        r={k:(int(w*d*q)+2*GUT,int(h*d*q)+2*GUT) for k,(w,h,q) in CLOTHS[bd].items()}; r.update({k:(w+2*GUT,h+2*GUT) for k,(w,h) in FIX.items()}); o=pack(r,n)
        if o: best=(d,o)
    return best
LAY={b:layout(b) for b in 'sb'}; REG={b:{k:(x0+GUT,y0+GUT,x1-GUT,y1-GUT) for k,(x0,y0,x1,y1) in LAY[b][1].items()} for b in 'sb'}
def uv(bd,k,x,y,pad=.5):
    x0,y0,x1,y1=REG[bd][k]; return ((x0+pad+(x1-x0-2*pad)*x)/N,(y0+pad+(y1-y0-2*pad)*y)/N)
def small(bd,out):
    """Poles, trim and rope: as before, the trim with fourteen scallops so that each stretch takes its own."""
    for k,s in (('P',5),('Q',9)):
        w,h=(64,320); rs=np.random.RandomState(s+(bd=='b')*40); yy,xx=grid(h,w); u=xx/w; b=np.array([128,99,66.]) if k=='P' else np.array([112,87,60.]); g=.70+.40*np.sin(np.clip(u,0,1)*math.pi)+noise(rs,h,w,70,5)*.16+noise(rs,h,w,20,3)*.08; a=b*g[...,None]
        for _ in range(4): y,x=rs.rand()*h,(.2+.6*rs.rand())*w; d=np.hypot((xx-x)/7,(yy-y)/12); a=multiply(a,(.45,.38,.32),np.exp(-d**2)); a=multiply(a,(1.25,1.2,1.1),np.exp(-((d-1.5)/.35)**2)*.6)
        out[k]=finish(multiply(a,(.55,.48,.38),sm(.86,1,yy/h)),rs,.5)
    w,h=704,48; rs=np.random.RandomState(3+(bd=='b')); yy,xx=grid(h,w); a=np.zeros((h,w,3)); a[:]=(46,74,150); per=w/14; fr=np.repeat(rs.rand(w//2+1),2)[:w]*3.5; ed=h*.56+h*.34*np.abs(np.sin(xx*math.pi/per))*(.86+.14*np.interp(xx[0],np.linspace(0,w,29),rs.rand(29)))+noise(rs,h,w,30)*1.5+fr; V=noise(rs,h,w,60,14)*.12+.12*np.sin(xx*math.pi*2/per)-.20*np.exp(-(yy/6)**2)
    a=a*(1+V[...,None]); a=mix(a,(104,124,176),np.clip(noise(rs,h,w,40,60),0,1)*.5); a=multiply(a,(.62,.62,.66),sm(6,0,ed-yy)*.55); a=mix(a,(128,112,84),np.clip(noise(rs,h,w,24)-.3,0,1)*.5); out['T']=np.dstack([np.clip(a*(1+grain(rs,h,w)[...,None]),0,255),np.where(yy<ed,255,0)])
    w,h=352,16; yy,xx=grid(h,w); g=.8+.25*np.sin((xx+yy*2)*.55); out['R']=np.clip(np.array([150,128,92.])*g[...,None],0,255)
def fit(a,w,h):
    """To its size in the picture; what is transparent does not tint its neighbours."""
    a=np.asarray(a,float); al=a[...,3:]/255 if a.shape[2]==4 else np.ones((*a.shape[:2],1)); f=lambda q:np.dstack([np.asarray(Image.fromarray(q[...,i].astype(np.float32)).resize((w,h),Image.BOX if q.shape[0]>1.9*h else Image.LANCZOS)) for i in range(q.shape[2])]); w_=f(np.maximum(al,1e-3)); return np.clip(np.dstack([f(a[...,:3]*np.maximum(al,1e-3))/np.maximum(w_,1e-3),np.clip(f(al),0,1)*255]),0,255)
# where two cloths meet: (cloth, side, from, to), the same of the other one, and whether the second runs the other way. t the ridge, l and r the sides
MEET={'s':[(('TF','t',0,1),('TB','t',0,1),1),(('LE','t',0,1),('LW','t',0,1),1)],
 'b':[(('ML','t',0,1),('MB','t',.5,1),1),(('MR','t',0,1),('MB','t',0,.5),1),(('CL','t',0,1),('CR','t',0,1),1),(('RO','t',0,1),('RI','t',0,1),1),(('RF','t',0,1),('RN','t',0,1),1),(('LO','t',0,1),('LI','t',0,1),1),(('LF','t',0,1),('LN','t',0,1),1),
      (('ML','r',0,1),('CL','l',0,1),0),(('CR','r',0,1),('MR','l',0,1),0),(('RO','l',0,1),('RF','r',0,1),0),(('RI','r',0,1),('RN','l',0,1),0),(('LO','r',0,1),('LF','l',0,1),0),(('LI','l',0,1),('LN','r',0,1),0)]}
def meet(bd,out):
    """The colour of both cloths comes together over the last half unit before their common edge."""
    def view(k,s,a,b):
        A=out[k]; A={'t':A,'l':A.transpose(1,0,2),'r':A[:,::-1].transpose(1,0,2)}[s]; n=A.shape[1]; return A[:,int(a*n):int(b*n)]                      # rows: away from the edge
    def line_(V): e=V[1:7].mean(0); return np.stack([blur(np.repeat(e[None,:,c],3,0),3)[1] for c in range(3)],1)
    to=lambda e,n:np.stack([np.interp(np.linspace(0,1,n),np.linspace(0,1,len(e)),e[:,c]) for c in range(3)],1)
    for p,q,turn in MEET[bd]:
        X,Y=view(*p),view(*q); x,y=line_(X),line_(Y); y=y[::-1] if turn else y; n=max(len(x),len(y)); m=(to(x,n)+to(y,n))/2
        for V,e,g in ((X,x,m),(Y,line_(Y),m[::-1] if turn else m)):
            r=np.clip(to(g,len(e))/np.maximum(e,1),.6,1.6); d=np.arange(V.shape[0])/(.55*U); V*=1+(r-1)[None]*(np.clip(1-d,0,1)**1.5)[:,None,None]
def paint(bd):
    out={}; _turn[0]=0 if bd=='s' else 2; size=lambda k:(int(CLOTHS[bd][k][0]*U),int(CLOTHS[bd][k][1]*U)); roofs(bd,out,size); meet(bd,out); walls(bd,out,size); small(bd,out); O=np.zeros((N,N,4)); O[...,:3]=CREAM*.8; O[...,3]=255
    rs=np.random.RandomState(900)
    for k,(x0,y0,x1,y1) in REG[bd].items():
        a=fit(out[k],x1-x0,y1-y0); c=a[...,:3]; h,w=c.shape[:2]; soft=box(c,1); g=rs.randn(h,w); g=g-box(g,1)*.5+blur(rs.randn(h,w),1.5)*.8
        a[...,:3]=np.clip((c+(c-soft)*(.75 if k not in 'TR' else .3))*(1+g[...,None]*(.028 if k not in 'TRI' else .015)),0,255); O[y0-GUT:y1+GUT,x0-GUT:x1+GUT]=np.pad(a,((GUT,GUT),(GUT,GUT),(0,0)),mode='edge')
    return O.round().astype(np.uint8)
if __name__=='__main__':
    for bd in sys.argv[1] if len(sys.argv)>1 else 'sb':
        print(bd,'%.1f points a unit'%LAY[bd][0],'used %.0f%%'%(100*sum((r[2]-r[0])*(r[3]-r[1]) for r in REG[bd].values())/N/N),flush=True); im=Image.fromarray(paint(bd)); im.save(f'tents8_{bd}.png'); b=np.asarray(im).astype(float); al=b[...,3:]/255; Image.fromarray((b[...,:3]*al+np.array([90,20,90])*(1-al)).astype(np.uint8)).resize((1536,1536),Image.LANCZOS).save(f'tents8_{bd}_big.png')
