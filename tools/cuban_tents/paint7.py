# SPDX-License-Identifier: GPL-3.0-or-later
"""paint7.py: the canvas of the Cuban tents (512 x 512, one picture for the two buildings) painted over the game's own tent picture.
The cloth is a height field: folds that leave the points it hangs from, swags between them, creases. Its light and its shade are the
paint; the wear (patches, stains, faded crown, mud at the foot, a mended tear) goes under a last pass that leaves brush marks."""
from lib import *
import numpy as np, math
from PIL import Image
S=2; N=512
# the regions, in pixels of the final picture: x0, y0, x1, y1
REG={'A':(0,0,336,150),'B':(0,150,336,300),'C':(0,300,336,404),'W':(0,404,336,512),'G':(336,0,512,226),'I':(336,226,512,300),'F':(336,300,448,460),'P':(448,300,480,460),'Q':(480,300,512,460),'T':(336,464,512,488),'R':(336,492,512,500)}
def box(a,r):
    r=int(r)
    if r<1: return a
    for ax in (0,1):
        p=np.pad(a,[(r+1,r) if i==ax else (0,0) for i in range(a.ndim)],mode='edge'); c=np.cumsum(p,axis=ax); n=a.shape[ax]
        a=(np.take(c,np.arange(2*r+1,2*r+1+n),axis=ax)-np.take(c,np.arange(0,n),axis=ax))/(2*r+1)
    return a
def blur(a,s): r=max(1,round(s*.6)); return box(box(box(np.asarray(a,float),r),r),r)
def noise(rs,h,w,cell,cellx=None):
    cx=cellx or cell; g=rs.rand(max(2,int(h/cell)+2),max(2,int(w/cx)+2)); return np.asarray(Image.fromarray(g.astype(np.float32)).resize((w,h),Image.BICUBIC)).astype(float)*2-1
def fbm(rs,h,w,cells): return sum(noise(rs,h,w,c)*a for c,a in cells)
def grid(h,w): return np.mgrid[:h,:w].astype(float)
def sm(a,b,x): t=np.clip((x-a)/((b-a) or 1e-9),0,1); return t*t*(3-2*t)
def game(k,x0,y0,x1,y1,w,h):
    """A piece of a picture of the game, by fractions, at the size asked."""
    a=np.asarray(copy.image(k)).astype(float)[...,:3]; H,W=a.shape[:2]; im=Image.fromarray(a.astype(np.uint8)).crop((round(x0*W),round(y0*H),round(x1*W),round(y1*H))); return np.asarray(im.resize((w,h),Image.BICUBIC)).astype(float)
TENT='buildings\\shelter\\tent.ddt'
def stroke(V,p,c,q,w,amp,rs,dark=1.0,ends=(.12,.25)):
    """One fold as the game paints it: a lit crest and a soft shade under it along a curve that hangs from p to q; thin at its ends."""
    H,W=V.shape; p,c,q=(np.array(z,float) for z in (p,c,q)); n=26; t=np.linspace(0,1,n)[:,None]; C=(1-t)**2*p+2*t*(1-t)*c+t*t*q; m=w*4+4
    x0,x1=int(max(0,C[:,0].min()-m)),int(min(W,C[:,0].max()+m)); y0,y1=int(max(0,C[:,1].min()-m)),int(min(H,C[:,1].max()+m))
    if x1-x0<2 or y1-y0<2: return
    yy,xx=np.mgrid[y0:y1,x0:x1].astype(float); best=np.full(yy.shape,1e9); sd=np.zeros(yy.shape); li=np.zeros(yy.shape); tt=np.zeros(yy.shape)
    for i in range(n-1):
        A,B=C[i],C[i+1]; d=B-A; L=d@d+1e-9; k=np.clip(((xx-A[0])*d[0]+(yy-A[1])*d[1])/L,0,1); ex,ey=xx-A[0]-k*d[0],yy-A[1]-k*d[1]; r=np.hypot(ex,ey); z=r<best; best=np.where(z,r,best); N_=np.array([d[1],-d[0]])/math.sqrt(L); sd=np.where(z,ex*N_[0]+ey*N_[1],sd); tt=np.where(z,(i+k)/(n-1),tt); li=np.where(z,N_@np.array([-.62,-.78]),li)
    f=sm(0,ends[0],tt)*sm(0,ends[1],1-tt); f=f*(.75+.25*np.sin(tt*9+rs.rand()*6)); wi=w*(.45+.75*np.sin(np.clip(tt*.9+.08,0,1)*math.pi)); far=np.clip((m-best)/6,0,1)
    V[y0:y1,x0:x1]+=amp*f*far*(blur(li,3)*(np.exp(-((sd-wi*.55)/(wi*.62))**2)*.95-dark*1.1*np.exp(-((sd+wi*.60)/(wi*.74))**2))+.34*np.exp(-(sd/(wi*.45))**2)-.20*np.exp(-((np.abs(sd)-wi*1.2)/(wi*.6))**2))
CREAM=np.array([199,184,152.]); SHADE=np.array([92,80,64.]); LIT=np.array([230,220,193.])
def tone(v,base=CREAM):
    """v = 0: the colour of the cloth; -1 its shade; +1 its light."""
    v=np.clip(v,-1.4,1.2)[...,None]; return np.where(v<0,base+(base-SHADE)*v*.78,base+(LIT-base)*v)
def multiply(a,col,m): m=np.clip(m,0,1)[...,None]; return a*(1-m)+a*np.asarray(col,float)*m
def mix(a,col,m): m=np.clip(m,0,1)[...,None]; return a*(1-m)+np.asarray(col,float)*m
def grain(rs,h,w):
    """Dabs of the brush and the weave of the canvas."""
    d=noise(rs,h,w,9,26)*.5+noise(rs,h,w,22,8)*.35+noise(rs,h,w,70)*.7; f=rs.randn(h,w); f=blur(f,1.2)*2.2; t=np.sin(np.arange(w)[None]*1.55)*.5+np.sin(np.arange(h)[:,None]*1.55)*.5; return d*.055+f*.055+t*.012*(1+noise(rs,h,w,40))
def seam(a,rs,x=None,y=None,s=1.0,lo=0,hi=None):
    """A sewn seam: a lap of cloth with its soft shade and its stitches, never a black line."""
    h,w=a.shape[:2]; n=h if x is not None else w; t=np.arange(n); wob=np.interp(t,np.linspace(0,n,9),rs.rand(9)*3-1.5); v=np.interp(t,np.linspace(0,n,14),.55+.45*rs.rand(14)); hi=hi or n
    for i in range(int(lo),int(min(hi,n))):
        c=int(round((x if x is not None else y)+wob[i])); 
        for o,g in ((-3,.03),(-2,.06),(-1,.05),(0,-.13),(1,-.20),(2,-.12),(3,-.05),(4,-.02)):
            j=c+o
            if 0<=j<(w if x is not None else h):
                q=1+g*s*v[i]; 
                if x is not None: a[i,j]*=q
                else: a[j,i]*=q
        if i%9<4:
            j=c-3
            if 0<=j<(w if x is not None else h):
                if x is not None: a[i,j]*=1-.13*s
                else: a[j,i]*=1-.13*s
def poly(h,w,P,soft=1.2):
    from PIL import ImageDraw
    im=Image.new('L',(w,h),0); ImageDraw.Draw(im).polygon([tuple(p) for p in P],fill=255); return blur(np.asarray(im).astype(float)/255,soft)
def patch(a,rs,cx,cy,w,h,deg,col=(.94,.89,.80)):
    """A piece of another cloth sewn on: its own colour, a frayed side and stitches round it."""
    H,W=a.shape[:2]; r=math.radians(deg); c=[(-w/2,-h/2),(w*.1,-h/2-2),(w/2,-h/2+2),(w/2-1,h/2),(0,h/2+2),(-w/2+2,h/2-1)]; P=[(cx+x*math.cos(r)-y*math.sin(r),cy+x*math.sin(r)+y*math.cos(r)) for x,y in c]
    m=poly(H,W,P,1.0); sh=np.roll(np.roll(poly(H,W,P,3.0),4,0),3,1); a[:]=multiply(a,(.62,.56,.48),np.clip(sh-m,0,1)*.75)
    yy,xx=grid(H,W); t=1+.05*np.sin((xx*math.cos(r)+yy*math.sin(r))*.55)+.05*noise(rs,H,W,12); a[:]=a*(1-m[...,None])+(a*np.array(col)*t[...,None])*m[...,None]
    e=np.clip(m-poly(H,W,P,3.2),0,1); a[:]=a*(1+.35*e[...,None])
    for i in range(len(P)):
        p,q=np.array(P[i]),np.array(P[(i+1)%len(P)]); L=np.hypot(*(q-p)); n=max(1,int(L/8)); d=(q-p)/L; nn=np.array([-d[1],d[0]])
        for k in range(n):
            z=p+(q-p)*(k+.5)/n
            for s in np.linspace(-3.4,3.4,8):
                x,y=z+nn*s+d*s*.25; x,y=int(round(x)),int(round(y))
                if 0<=x<W and 0<=y<H: a[y,x]=a[y,x]*.45+np.array([84,66,48])*.55
def tear(a,rs,x,y,dx,dy):
    """A tear, closed again with thread."""
    H,W=a.shape[:2]; n=int(np.hypot(dx,dy)); w=np.interp(np.arange(n),np.linspace(0,n,7),rs.rand(7)*7-3.5); L=np.hypot(dx,dy); d=np.array([dx,dy])/L; nn=np.array([-d[1],d[0]]); m=np.zeros((H,W)); t=np.zeros((H,W))
    for i in range(n):
        p=np.array([x,y])+d*i+nn*w[i]; q=math.sin(math.pi*i/n)
        for s in np.linspace(-1.6*q,1.6*q,5):
            X,Y=(p+nn*s).round().astype(int); 
            if 0<=X<W and 0<=Y<H: m[Y,X]=1
        if i%11==5:
            for s in np.linspace(-7,7,18):
                X,Y=(p+nn*s+d*s*.35).round().astype(int)
                if 0<=X<W and 0<=Y<H: t[Y,X]=1
    b=blur(m,5)*4; a[:]=multiply(a,(.82,.77,.68),np.clip(b,0,.7)); a[:]=mix(a,(112,94,74),blur(m,.8)*.95); a[:]=mix(a,(206,188,150),blur(t,.7)*1.3)
def stain(a,rs,cx,cy,rx,ry,col=(.86,.76,.58),k=.6,ring=.5):
    """Water that dried: a pale brown inside and a darker line where it stopped."""
    H,W=a.shape[:2]; yy,xx=grid(H,W); d=np.hypot((xx-cx)/rx,(yy-cy)/ry)+noise(rs,H,W,30)*.42+noise(rs,H,W,11)*.14; a[:]=multiply(a,col,sm(1.0,.75,d)*k); a[:]=multiply(a,(.80,.68,.50),np.exp(-((d-.95)/.07)**2)*k*ring)
def runs(a,rs,n,y0,y1,col=(.84,.76,.62),k=.5):
    """Dirt that the rain draws down the cloth."""
    H,W=a.shape[:2]; m=np.zeros((H,W)); yy,xx=grid(H,W)
    for i in range(n):
        x=rs.rand()*W; a0=y0+rs.rand()*(y1-y0)*.4; L=(y1-a0)*(.4+.6*rs.rand()); w=2+rs.rand()*7; c=x+np.sin(yy*.03+i)*3; m+=np.exp(-((xx-c)/w)**2)*sm(a0-6,a0+12,yy)*sm(a0+L,a0+L*.4,yy)*(.4+.6*rs.rand())
    a[:]=multiply(a,col,np.clip(m,0,1)*k)
def kuwahara(a,r):
    """The marks of the brush: each point takes the calmest of the four corners round it."""
    g=a.mean(2); best=None; out=np.empty_like(a); H,W=g.shape; m1=box(a,r//2); g1=box(g,r//2); g2=box(g*g,r//2); v=g2-g1*g1; o=max(1,r//2)
    for dy in (-o,o):
        for dx in (-o,o):
            yi=np.clip(np.arange(H)+dy,0,H-1); xi=np.clip(np.arange(W)+dx,0,W-1); vv=v[yi][:,xi]; mm=m1[yi][:,xi]
            if best is None: best=vv.copy(); out[:]=mm
            else: q=vv<best; best[q]=vv[q]; out[q]=mm[q]
    return out
def finish(a,rs,k=.6,r=3): 
    p=kuwahara(a,r); a=a*(1-k)+p*k; return np.clip(a*(1+grain(rs,*a.shape[:2])[...,None]*.80),0,255)
def cloth(a,V,col,rs,k=1.0): return tone(V+noise(rs,*V.shape,46,30)*.05+noise(rs,*V.shape,130)*.07,col)
def hang(V,rs,xa,xb,h,k=1.0,y0=0,wide=1.0):
    """The cloth of one bay, from pole to pole: it falls between them in rolls, and runs down from each pole to its tie at the eave."""
    L=xb-xa; j=lambda s:(rs.rand()-.5)*s
    for i,d in enumerate((.16,.34,.56,.80,1.02)):
        a0=j(.05)*L; b0=j(.05)*L; s_=(.05+.13*i)*L*.55; e=1 if i%2 else -1; dr=h*(d*1.75+j(.10))
        stroke(V,(xa+s_*.25+a0,y0+h*(.02+.05*i)),(xa+L*(.5+j(.16)),y0+dr),(xb-s_*.25+b0,y0+h*(.02+.05*i)),(7+3.2*i)*wide*(.8+.4*rs.rand()),k*(.40-.045*i)*(.8+.4*rs.rand()),rs,ends=(.10,.12))
    for s,x in ((1,xa),(-1,xb)):
        for i in range(5):
            q=(i+.35+j(.5))/5; X=x+s*L*(.03+.42*q); Y=y0+h*(1.02-.30*q*q); stroke(V,(x+s*3,y0+2),(x+s*L*(.02+.10*q),y0+h*(.55+.1*q)),(X,Y),(6+5*q)*wide*(.7+.6*rs.rand()),k*(.40-.16*q),rs,ends=(.05,.55))
        for i in range(4):
            q=(i+.4+j(.5))/4; l=h*(.24+.26*rs.rand()); g=math.radians(82-66*q); stroke(V,(x+s*2,y0+h-2),(x+s*math.cos(g)*l*.6,y0+h-math.sin(g)*l*.45),(x+s*math.cos(g)*l,y0+h-math.sin(g)*l),(5+4*q)*wide,k*.34,rs,ends=(.05,.6))
def roof(seed,w,h,cols,fade=1.0,dirty=1.0):
    """One slope: it hangs from the ridge at `cols` (fractions) and is tied at the eave at the same places."""
    rs=np.random.RandomState(seed); yy,xx=grid(h,w); u=xx/w; v=yy/h; V=np.zeros((h,w))
    for a,b in zip(cols,cols[1:]):
        hang(V,rs,a*w,b*w,h,k=1.0,wide=1.25 if len(cols)<4 else 1.0); t=np.clip((u-a)/(b-a),0,1); f=4*t*(1-t)*((u>=a)&(u<=b)); V-=f*.20*np.sin(np.clip(v*1.1,0,1)*math.pi)**1.5                      # the hollow between two poles
    for c in cols: V+=.12*np.exp(-((u-c)/.022)**2)*(1-.5*v)                                                                          # and the pole that holds it up
    V+=.06*(1-v); a=cloth(None,V,CREAM,rs)
    for i in range(1,6): seam(a,rs,x=w*i/6,s=.62)
    seam(a,rs,y=h-9,s=.8); a=mix(a,(222,213,189),np.exp(-(yy/(h*.20))**2)*.38*fade*(.7+.3*noise(rs,h,w,50)))                     # the sun has faded the crown
    a=multiply(a,(.80,.74,.62),sm(.78,1.02,v+noise(rs,h,w,30)*.12)*.55*dirty); runs(a,rs,int(22*dirty),h*.22,h,k=.46); a=multiply(a,(.86,.80,.68),np.clip(noise(rs,h,w,80)*.8,0,1)*.55*dirty); a=multiply(a,(.80,.74,.62),np.clip(fbm(rs,h,w,((90,.6),(34,.4),(11,.12)))-.12,0,1)*.62*dirty)
    a=multiply(a,(.84,.87,.72),np.clip(noise(rs,h,w,46)-.15,0,1)*sm(.45,1,v)*.55*dirty)                                          # a little green where it stays wet
    return multiply(a,(.72,.66,.56),np.exp(-(yy/5)**2)*.6),rs                                                                     # rubbed by the pole of the ridge
def paint():
    O=np.zeros((N*S,N*S,4)); O[...,3]=255
    put=lambda k,a: O.__setitem__((slice(REG[k][1]*S,REG[k][3]*S),slice(REG[k][0]*S,REG[k][2]*S),slice(0,3)),a)
    size=lambda k:((REG[k][2]-REG[k][0])*S,(REG[k][3]-REG[k][1])*S)
    # A and B: the slopes of the tall tents
    w,h=size('A'); a,rs=roof(11,w,h,(0,.5,1)); stain(a,rs,w*.30,h*.76,60,26,k=.36); stain(a,rs,w*.86,h*.40,34,22,k=.26); patch(a,rs,w*.665,h*.62,46,38,-7); tear(a,rs,w*.165,h*.34,9,50); put('A',finish(a,rs))
    w,h=size('B'); a,rs=roof(23,w,h,(0,.5,1),dirty=1.25); stain(a,rs,w*.62,h*.80,70,26,k=.40); stain(a,rs,w*.12,h*.48,36,30,k=.30); patch(a,rs,w*.31,h*.42,40,48,5,(.90,.87,.80)); patch(a,rs,w*.845,h*.64,34,30,-11,(.97,.91,.80)); put('B',finish(a,rs))
    # C: the low roofs
    w,h=size('C'); a,rs=roof(37,w,h,(0,1/3,2/3,1),dirty=1.1); stain(a,rs,w*.50,h*.70,46,20,k=.34); patch(a,rs,w*.80,h*.55,36,30,8); tear(a,rs,w*.23,h*.42,38,12); put('C',finish(a,rs))
    # W: the walls. They hang from their upper edge, fall in long folds, lie on the ground and are muddy there
    w,h=size('W'); rs=np.random.RandomState(51); yy,xx=grid(h,w); u,v=xx/w,yy/h; V=np.zeros((h,w)); L=w/6; j=lambda s:(rs.rand()-.5)*s
    for i in range(6):
        for d in (.16,.34,.55): stroke(V,(L*i+4,2),(L*(i+.5+j(.2)),h*d*1.7),(L*(i+1)-4,2),7+8*d,.30*(1-d*.6),rs,ends=(.1,.1))
        for s,x in ((1,L*i),(-1,L*(i+1))):
            for q in (.08,.24,.42): e=x+s*L*(q+j(.08)); stroke(V,(x+s*2,2),(x+s*L*q*.35,h*.42),(e,h*(1.0+j(.06))),6+9*q,.36-.25*q,rs,ends=(.04,.12))
        for q in range(2): x=L*(i+.2+.6*rs.rand()); stroke(V,(x,h*(.45+.2*rs.rand())),(x+j(14),h*.8),(x+j(26),h*1.02),8,.22,rs,ends=(.4,.05))
    V+=-.16-.06*np.exp(-((v-.93)/.09)**2)-.26*np.exp(-(v/.10)**2)+.10*np.sin(np.clip(v*1.3-.2,0,1)*math.pi); a=cloth(None,V,CREAM*np.array([.93,.93,.93]),rs)
    for i in range(1,6): seam(a,rs,x=w*i/6+rs.rand()*6-3,s=.62)
    a=multiply(a,(.80,.74,.62),np.clip(fbm(rs,h,w,((90,.6),(34,.4),(11,.12)))-.10,0,1)*.60)
    runs(a,rs,16,0,h*.8,k=.35); stain(a,rs,w*.42,h*.42,30,34,k=.34); patch(a,rs,w*.735,h*.50,36,38,4,(.91,.86,.77)); patch(a,rs,w*.10,h*.56,30,32,-8,(.95,.89,.78)); a=mud(a,rs,v,.72); put('W',grass(finish(a,rs),rs))
    # G: the end of a tent, closed: its two cloths overlap in the middle and are laced
    w,h=size('G'); put('G',gable(w,h))
    # F: a cloth of the way in, drawn to its post and tied there. The post is on the left
    w,h=size('F'); rs=np.random.RandomState(83); yy,xx=grid(h,w); u,v=xx/w,yy/h; tie=.70; T=(5,h*tie); V=np.zeros((h,w)); j=lambda s:(rs.rand()-.5)*s
    for i in range(11):
        q=(i+.3+j(.5))/11; X,Y=(w*1.02,h*(1-q*1.9)*.62) if q<.5 else (w*(1.02-(q-.5)*1.9),-2); stroke(V,T,(X*.42,Y+(h*tie-Y)*.66),(X,Y),9+4*rs.rand(),.42-.12*q,rs,ends=(.05,.30))
    for i in range(6): q=(i+.4+j(.4))/6; stroke(V,T,(w*q*.35,h*(tie+.12)),(w*q*1.05,h*1.02),7+5*q,.38,rs,ends=(.06,.15))
    V+=-.18-.30*np.exp(-(np.hypot(u*1.6,(v-tie)*2)/.20)**2); a=cloth(None,V,CREAM*np.array([.94,.94,.94]),rs); runs(a,rs,6,0,h*.7,k=.3); a=mud(a,rs,v,.86)
    a=mix(a,(150,120,76),np.exp(-((yy-h*tie-np.sin(u*6)*3)/5)**2)*sm(.62,.40,u)*.95); a=mix(a,(222,212,187),np.exp(-((u-.985)/.012)**2)*.5); put('F',finish(a,rs))
    # I: the same cloth seen from inside, in its own shade
    w,h=size('I'); a,rs=roof(61,w,h,(0,.5,1),fade=0); put('I',finish(np.clip(a*np.array([.44,.40,.35]),0,255),rs))
    # P, Q: two poles of the camp, one straighter than the other. T: the blue trim. R: rope
    for k,s in (('P',5),('Q',9)):
        w,h=size(k); rs=np.random.RandomState(s); yy,xx=grid(h,w); u=xx/w; b=np.array([128,99,66.]) if k=='P' else np.array([112,87,60.]); g=.70+.40*np.sin(np.clip(u,0,1)*math.pi)+noise(rs,h,w,70,5)*.16+noise(rs,h,w,20,3)*.08; a=b*g[...,None]
        for _ in range(4): y,x=rs.rand()*h,(.2+.6*rs.rand())*w; d=np.hypot((xx-x)/7,(yy-y)/12); a=multiply(a,(.45,.38,.32),np.exp(-d**2)); a=multiply(a,(1.25,1.2,1.1),np.exp(-((d-1.5)/.35)**2)*.6)
        a=multiply(a,(.55,.48,.38),sm(.86,1,yy/h)); put(k,finish(a,rs,.5))
    w,h=size('T'); rs=np.random.RandomState(3); yy,xx=grid(h,w); a=np.zeros((h,w,3)); a[:]=(46,74,150); per=w/7; fr=np.repeat(rs.rand(w//2+1),2)[:w]*3.5; ed=h*.56+h*.34*np.abs(np.sin(xx*math.pi/per))+noise(rs,h,w,30)*1.5+fr; V=noise(rs,h,w,60,14)*.12+.12*np.sin(xx*math.pi*2/per)-.20*np.exp(-(yy/6)**2)
    a=a*(1+V[...,None]); a=mix(a,(104,124,176),np.clip(noise(rs,h,w,40,60),0,1)*.5); a=multiply(a,(.62,.62,.66),sm(6,0,ed-yy)*.55); a=mix(a,(128,112,84),np.clip(noise(rs,h,w,24)-.3,0,1)*.5)                           # faded, a little dirty, frayed
    y0,x0=REG['T'][1]*S,REG['T'][0]*S; O[y0:y0+h,x0:x0+w,:3]=np.clip(a*(1+grain(rs,h,w)[...,None]),0,255); O[y0:y0+h,x0:x0+w,3]=np.where(yy<ed,255,0)
    w,h=size('R'); yy,xx=grid(h,w); g=.8+.25*np.sin((xx+yy*2)*.55); put('R',np.clip(np.array([150,128,92.])*g[...,None],0,255))
    return down(O)
def mud(a,rs,v,lo):
    """The earth that the rain throws up at the foot of the cloth."""
    h,w=a.shape[:2]; m=v+noise(rs,h,w,60)*.05+noise(rs,h,w,22)*.045+noise(rs,h,w,7)*.03; a=mix(a,(128,106,74),sm(lo,1.04,m)**1.2*.80); a=mix(a,(88,71,50),sm(lo+.17,1.03,m)*.70)
    sp=blur((rs.rand(h,w)>.992).astype(float),1.0)*7; return mix(a,(106,86,60),np.clip(sp,0,1)*sm(lo-.25,lo+.15,v)*.6)
def grass(a,rs,n=90):
    """The tufts the game paints at the foot of its tents."""
    h,w=a.shape[:2]
    for _ in range(n):
        x=rs.rand()*w; H=(5+rs.rand()*13)*(1 if rs.rand()<.8 else 1.5); c=np.array([92,98,52]) if rs.rand()<.6 else np.array([132,122,74]); c=c*(.7+.5*rs.rand())
        for _ in range(4):
            d=(rs.rand()-.5)*.7; q=H*(.6+.4*rs.rand())
            for t in np.linspace(0,1,int(q)+2): X,Y=int(x+d*q*t*t*1.5),int(h-1-q*t); 
            for t in np.linspace(0,1,int(q)+2):
                X,Y=int(x+d*q*t*t*1.5),int(h-1-q*t)
                if 0<=X<w-1 and 0<=Y<h: a[Y,X]=a[Y,X]*.25+c*.75; a[Y,X+1]=a[Y,X+1]*.5+c*.5
    return a
LAP=.47                                       # where the edge of the outer cloth falls, as a fraction of the width
def gable(w,h):
    rs=np.random.RandomState(71); yy,xx=grid(h,w); u,v=xx/w,yy/h; L=LAP*w
    V=np.zeros((h,w)); j=lambda s:(rs.rand()-.5)*s; ev=h*.40
    for s_,e in ((-1,0),(1,w)):                      # each cloth: from the peak it curves out to its corner post, and from the post it falls back to the lacing
        K=abs(e-L); left=xx<L; U=np.zeros((h,w))
        for i in range(6): q=(i+.3+j(.4))/6; stroke(U,(L+s_*3,h*.03+h*.03*i),(L+s_*K*(.16+.10*q),h*(.40+.26*q)),(e-s_*K*.02,ev+h*(.02+.40*q*q)),(8+7*q)*(.8+.4*rs.rand()),.46-.10*q,rs,ends=(.05,.10))
        for i in range(4): q=(i+.5+j(.4))/4; stroke(U,(e-s_*3,ev+h*.02),(e-s_*K*(.22+.2*q),h*(.58+.42*q)),(L+s_*K*.05,h*(.44+.40*q)),(8+5*q),.38-.08*q,rs,ends=(.06,.25))
        for i in range(4): q=(i+.5+j(.4))/4; x=L+s_*K*(.10+.80*q); stroke(U,(x-s_*K*.10,h*(.60+.12*rs.rand())),(x,h*.84),(x+s_*K*.05,h*1.01),9,.26,rs,ends=(.4,.05))
        V+=U*(left if s_<0 else ~left)
    V+=-.12-.08*v; a=cloth(None,V,CREAM*np.array([.95,.95,.95]),rs)
    # the overlap: the outer cloth's hem takes the light, and lays a soft shade on the other
    e=L+np.interp(yy[:,0],np.linspace(0,h,9),rs.rand(9)*5-2.5)[:,None]; d=xx-e; a=multiply(a,(.58,.52,.44),np.where(d<0,np.exp(d/9),0)*.72); a=mix(a,(222,212,187),np.where(d>=0,np.exp(-((d-3)/2.6)**2),0)*.55); a=multiply(a,(.80,.74,.64),np.where(d>=0,np.exp(-((d-11)/2.0)**2),0)*.35)
    for i in (1,2): seam(a,rs,x=L*i/3,s=.55); seam(a,rs,x=L+(w-L)*i/3,s=.55)
    runs(a,rs,12,h*.2,h*.95,k=.44); a=multiply(a,(.80,.74,.62),np.clip(fbm(rs,h,w,((90,.6),(34,.4),(11,.12)))-.10,0,1)*.60); stain(a,rs,w*.80,h*.72,30,40,k=.32); patch(a,rs,w*.19,h*.68,36,42,-6,(.94,.89,.79)); tear(a,rs,w*.72,h*.50,12,40)
    a=mud(a,rs,v,.86); a=finish(a,rs); a=lace(a,rs,L,h); return grass(a,rs,46)
def lace(a,rs,L,h):
    """Rope through the two cloths: five crossings and the knot at the foot."""
    H,W=a.shape[:2]; c=np.zeros((H,W)); s=np.zeros((H,W))
    def line(p,q,r=1.5):
        n=int(np.hypot(q[0]-p[0],q[1]-p[1])*2)
        yy,xx=grid(H,W)
        t=((xx-p[0])*(q[0]-p[0])+(yy-p[1])*(q[1]-p[1]))/(((q[0]-p[0])**2+(q[1]-p[1])**2)+1e-6); t=np.clip(t,0,1); d=np.hypot(xx-p[0]-t*(q[0]-p[0]),yy-p[1]-t*(q[1]-p[1])); return np.clip(r+.7-d,0,1)
    y=[h*f for f in (.17,.29,.41,.53,.65,.77,.88)]
    for i,(p,q) in enumerate(zip(y,y[1:])):
        o=9+rs.rand()*2; k=1 if i%2 else -1; c=np.maximum(c,line((L-o*k,p),(L+o*k,q)))
    for p in y: c=np.maximum(c,line((L-9,p),(L+10,p+1.5),1.7))
    c=np.maximum(c,line((L,y[-1]),(L-7,y[-1]+20))); c=np.maximum(c,line((L,y[-1]),(L+8,y[-1]+17))); s=np.roll(np.roll(c,3,0),2,1); a=multiply(a,(.50,.43,.35),blur(s,1.2)*.75); g=.9+.2*np.sin(grid(H,W)[0]*1.3+grid(H,W)[1]*1.1); return a*(1-c[...,None])+np.array([172,146,102])*g[...,None]*c[...,None]
def down(O):
    a=O.reshape(N,S,N,S,4); al=a[...,3:]/255; w=al.sum((1,3)); rgb=(a[...,:3]*np.maximum(al,1e-3)).sum((1,3))/np.maximum(al,1e-3).sum((1,3)); return np.clip(np.dstack([rgb,w/(S*S)*255]),0,255).astype(np.uint8)
def uv(k,x,y,pad=1.0):
    """The place (0..1, 0..1 from the top) of a region, in the picture."""
    x0,y0,x1,y1=REG[k]; return ((x0+pad+(x1-x0-2*pad)*x)/N,(y0+pad+(y1-y0-2*pad)*y)/N)
if __name__=='__main__':
    im=Image.fromarray(paint()); im.save('tents7.png'); b=np.asarray(im).astype(float); al=b[...,3:]/255; Image.fromarray((b[...,:3]*al+np.array([90,20,90])*(1-al)).astype(np.uint8)).resize((1536,1536),Image.LANCZOS).save('tents7_big.png')
