# SPDX-License-Identifier: GPL-3.0-or-later
"""compose.py: the Cuban stable and barracks, built from the pieces of the tents, stables and barracks the game already has."""
from parts import *
from PIL import Image
import math
TENT='canvas'; W3='buildings\\field_hospital\\west_shelter_age2'; EST='buildings\\stables\\east\\east_stables_2age'; BAR='buildings\\barracks\\barracks_generic'; FIRE='buildings\\native_settlement\\campfire'
_split={}
def piece(k,i,retex=None):
    if k not in _split:
        m,p=split(k); _split[k]=(m,p,[copy.texture_key(t,k+'.gr2') for t in m['textures']])
    m,p,tx=_split[k]; P,UV,T,x=p[i]; return [np.array(P,float),np.array(UV,float),T,retex or tx[x]]
def rot(P,deg):
    a=math.radians(deg); return P@np.array([[math.cos(a),math.sin(a),0],[-math.sin(a),math.cos(a),0],[0,0,1]])
class Model:
    def __init__(self): self.parts=[]
    def add(self,pc,at=(0,0,0),deg=0,scale=1.0,centre=True):
        P,UV,T,tx=pc; P=P.copy()
        if centre: c=(P.min(0)+P.max(0))/2; P-=[c[0],c[1],P[:,2].min()]
        P=rot(P*np.asarray(scale,float),deg)+np.asarray(at,float); self.parts.append((P,UV,T,tx)); return self
    def quad(self,pts,uv,tx=TENT,two=False):
        """Four corners in order, with the corners of a rectangle (u0,v0,u1,v1) of the picture, v from the top."""
        u0,v0,u1,v1=uv; P=np.array(pts,float); U=np.array([(u0,1-v1),(u1,1-v1),(u1,1-v0),(u0,1-v0)][:len(P)]); T=np.array([(0,1,2),(0,2,3)][:len(P)-2]); self.parts.append((P,U,T,tx))
        if two: self.parts.append((P.copy(),U,T[:,::-1],tx))
    def tri(self,pts,uvs,tx=TENT,two=False):
        P=np.array(pts,float); U=np.array([(u,1-v) for u,v in uvs]); self.parts.append((P,U,np.array([(0,1,2)]),tx))
        if two: self.parts.append((P.copy(),U,np.array([(0,2,1)]),tx))
    @property
    def tris(self): return sum(len(p[2]) for p in self.parts)
# regions of the tents' picture (128 x 128), from the top left
ROOF=(.02,.505,.61,.80); SKIRT=(.0,.815,.62,.985); DARK=(.52,.02,.92,.17); GREY=(.63,.38,.93,.49); POLE=(.945,.19,.995,.43)
GABLE=((.0,.49),(.61,.49),(.61,.29),(.30,.0),(.0,.29))      # the front with the opening: foot l, foot r, eave r, top, eave l
SIDE=((.655,.985),(.99,.985),(.99,.44),(.655,.74))
TRIM=[True]
def tent(m,x,y,deg,length,width,eave,ridge,bays=1,front=True,back=True,open_front=False,sag=.28,slope=.45,skirt=True):
    """A ridge tent: the ridge along its own x, `bays` cloths long, each a little hollow between its poles."""
    M=Model(); L=length/2; w=width/2; o=.45                              # o: the roof goes past the wall
    n=bays*2
    xs=[-L+length*i/n for i in range(n+1)]; dz=[0 if i%2==0 else -sag for i in range(n+1)]
    for s in (1,-1):
        for i in range(n):
            a,b=xs[i],xs[i+1]; u0,u1=(ROOF[0],(ROOF[0]+ROOF[2])/2) if i%2==0 else ((ROOF[0]+ROOF[2])/2,ROOF[2])
            q=[(a,-s*(w+o),eave-slope+dz[i]*.4),(b,-s*(w+o),eave-slope+dz[i+1]*.4),(b,0,ridge+dz[i+1]),(a,0,ridge+dz[i])]
            M.quad(q if s>0 else [q[1],q[0],q[3],q[2]],(u0,ROOF[1],u1,ROOF[3]) if s>0 else (u1,ROOF[1],u0,ROOF[3]))
        if TRIM[0]:
            for i in range(n):
                a,b=xs[i],xs[i+1]; q=[(a,-s*(w+o+.02),eave-slope+dz[i]*.4-.42),(b,-s*(w+o+.02),eave-slope+dz[i+1]*.4-.42),(b,-s*(w+o),eave-slope+dz[i+1]*.4+.05),(a,-s*(w+o),eave-slope+dz[i]*.4+.05)]
                M.quad(q if s>0 else [q[1],q[0],q[3],q[2]],(0,0,1,1),tx='trim',two=True)
        if skirt:
            for i in range(bays):
                a,b=-L+length*i/bays,-L+length*(i+1)/bays; q=[(a,-s*(w+.12),0),(b,-s*(w+.12),0),(b,-s*w,eave),(a,-s*w,eave)]
                if (s,i) in (skirt if isinstance(skirt,(set,list)) else ()): continue
                M.quad(q if s>0 else [q[1],q[0],q[3],q[2]],SKIRT)
    for e,on in ((-1,back),(1,front)):
        if not on: continue
        X=e*(L-.05); ring=[(X,-e*-w,0),(X,-e*w,0)]
        foot_l,foot_r=(X,-w*e,0),(X,w*e,0); eave_r,top,eave_l=(X,w*e,eave),(X,0,ridge-.05),(X,-w*e,eave); mid=(X,0,0)
        P=[foot_l,foot_r,eave_r,top,eave_l]
        if open_front and e==1:                                         # the two cloths tied back: a dark way in
            k=.42
            for sg,(A,B,C) in ((-1,(foot_l,eave_l,(.30,.0))),(1,(foot_r,eave_r,(.30,.0)))):
                inner=(X+.35,sg*e*w*k,0); 
                if sg<0: M.tri([A,inner,B],[(.0,.49),(.24,.49),(.0,.29)]); M.tri([B,inner,top],[(.0,.29),(.24,.49),(.30,.0)])
                else: M.tri([inner,A,B],[(.36,.49),(.61,.49),(.61,.29)]); M.tri([inner,B,top],[(.36,.49),(.61,.29),(.30,.0)])
            M.quad([(X-.9,-w*e*.6,0),(X-.9,w*e*.6,0),(X-.4,w*e*.25,ridge*.8),(X-.4,-w*e*.25,ridge*.8)],(.52,.40,.60,.48),tx='dark')
        else:
            for t in ((0,1,2),(0,2,4),(4,2,3)): M.tri([P[i] for i in t],[GABLE[i] for i in t])
    for P,UV,T,tx in M.parts: m.parts.append((rot(P,deg)+[x,y,0],UV,T,tx))
def pole(m,a,b,r=.09):
    a,b=np.array(a,float),np.array(b,float); d=b-a; s=np.cross(d,[0,0,1.0]); s=s/np.linalg.norm(s) if np.linalg.norm(s)>1e-6 else np.array([1.0,0,0]); t=np.cross(d,s); t/=np.linalg.norm(t)
    c=[s,(-s+1.7*t)/2,(-s-1.7*t)/2]
    for i in range(3): p,q=c[i]*r,c[(i+1)%3]*r; m.quad([a+p,a+q,b+q,b+p],POLE)
def rope(m,a,b): 
    a,b=np.array(a,float),np.array(b,float); w=np.array([.035,.035,0]); m.quad([a-w,a+w,b+w,b-w],(.96,.2,.975,.42),two=True)

def fire(m,x,y,s=1.0):
    '''Stones round crossed logs and a pot on three poles.'''
    for i in range(7):
        a=i*2*math.pi/7; m.add(piece(BAR,1),(x+1.0*s*math.cos(a),y+1.0*s*math.sin(a),0),scale=(.42,.8,.8),deg=math.degrees(a)+90)
    for d in (0,60,120): m.add(piece(BAR,24),(x,y,.12+d/400),scale=(.8,.28,.8),deg=d)
    top=(x,y,2.5*s)
    for d in (30,150,270): a=math.radians(d); pole(m,(x+1.15*s*math.cos(a),y+1.15*s*math.sin(a),0),top,.06)
    m.add(piece(W3,9),(x,y,.75),scale=(.75,.75,.5))
_img={}
OFF=[.68]
def tex(k):
    if k not in _img:
        if k=='canvas':
            im=copy.image('buildings\\shelter\\tent.ddt'); im=(im if isinstance(im,Image.Image) else Image.fromarray(np.asarray(im))).convert('RGB').resize((512,512),Image.LANCZOS); a=np.asarray(im).astype(float)
            g=a.mean(2,keepdims=True); a=(g-g.mean())*1.25+g.mean(); a=a*np.array([.90,.84,.71]); rs=np.random.RandomState(4)
            no=sum(np.asarray(Image.fromarray((rs.rand(q,q)*255).astype(np.uint8)).resize((512,512),Image.BICUBIC)).astype(float)/255*w for q,w in ((8,.5),(24,.3),(96,.2))); a*=(.93+.14*no)[...,None]
            for y0,y1 in ((0,252),(418,506)):
                f=np.clip((np.arange(512)-(y1-46))/46,0,1)*((np.arange(512)>=y0)&(np.arange(512)<y1+6)); a*=(1-.38*f)[:,None,None]
            _img[k]=np.dstack([np.clip(a,0,255),np.full((512,512),255)]).astype(np.uint8)
        elif k=='trim':
            a=np.zeros((32,64,4),np.uint8); a[...,:3]=(38,70,176); a[:4,:,:3]=(28,48,120); a[...,3]=255; x=np.arange(64); a[np.arange(32)[:,None]>20+9*np.abs(np.sin(x*math.pi/16))[None],3]=0; _img[k]=a
        elif k=='flag':
            a=np.zeros((100,160,4),np.uint8); a[...,3]=255; a[...,:3]=245
            for i in (0,2,4): a[i*20:(i+1)*20,:,:3]=(0,42,143)
            yy,xx=np.mgrid[:100,:160]; t=xx<86.6*(1-np.abs(yy-50)/50); a[t,:3]=(203,21,21)
            im=Image.fromarray(a); from PIL import ImageDraw as D; pts=[(29+(15 if q%2==0 else 5.8)*math.sin(q*math.pi/5),50-(15 if q%2==0 else 5.8)*math.cos(q*math.pi/5)) for q in range(10)]; D.Draw(im).polygon(pts,fill=(250,250,250,255)); _img[k]=np.asarray(im)
        elif k=='ground':
            im=copy.image('buildings\\shelter\\shelter_ground.ddt'); im=np.asarray(im if isinstance(im,Image.Image) else Image.fromarray(np.asarray(im)).convert('RGBA')).copy(); _img[k]=im
        elif k=='dark': _img[k]=np.dstack([np.full((4,4),34),np.full((4,4),29),np.full((4,4),24),np.full((4,4),255)]).astype(np.uint8)
        else: im=copy.image(k); _img[k]=np.asarray((im if isinstance(im,Image.Image) else Image.fromarray(np.asarray(im))).convert('RGBA'))
    return _img[k]
CUT=('fence','props','horse','east_stable')
CUTS=('stables\\east','props','trim')
def whole(k):
    m=Model(); split_=split(k); tx=[copy.texture_key(t,k+'.gr2') for t in split_[0]['textures']]
    for P,UV,T,x in split_[1]: m.parts.append((np.array(P,float),np.array(UV,float),T,tx[x]))
    return m
