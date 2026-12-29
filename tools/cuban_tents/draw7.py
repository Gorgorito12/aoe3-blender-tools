# SPDX-License-Identifier: GPL-3.0-or-later
"""draw7.py: draws a model from the game's camera: the picture is read between its points, as the game reads it, the cloth has the
soft normals it will be exported with, and the sun throws shadows. back=True gives instead where the camera meets the back of a face (a hole in the game)."""
import numpy as np, math
from PIL import Image
import compose as K, compose2 as K2
SUN=np.array([-.50,-.42,.80]); SUN/=np.linalg.norm(SUN); SOFT=('tents7','tents8_s','tents8_b'); BG=(104,112,70); TEX={}
def tex(k):
    if k in TEX: return TEX[k]
    return np.asarray(K2.tex(k)) if hasattr(K2,'tex') else np.asarray(K._img[k])
def basis(az,el):
    r,e=math.radians(az),math.radians(el); return np.array([[math.cos(r),math.sin(r),0],[-math.sin(r)*math.sin(e),math.cos(r)*math.sin(e),math.cos(e)],[math.sin(r)*math.cos(e),-math.cos(r)*math.cos(e),math.sin(e)]])
def normals(P,T,soft):
    """One normal for each corner of each face; soft: averaged with its neighbours up to 50 degrees."""
    F=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); L=np.linalg.norm(F,axis=1,keepdims=True)+1e-12; U=F/L; N=np.repeat(U[:,None],3,1)
    if not soft: return N
    _,w=np.unique(np.round(P,3),axis=0,return_inverse=True); w=w.ravel()[T]
    for g in np.unique(w):
        f,c=np.where(w==g)
        if len(f)<2: continue
        G=U[f]@U[f].T>.64; S=G@F[f]; N[f,c]=S/(np.linalg.norm(S,axis=1,keepdims=True)+1e-12)
    return N
def raster(P,T,sc,ox,oy,w,h):
    """Faces turned to the viewer, one after another: rows, columns, weights, depth."""
    X=P[:,0]*sc+ox; Y=oy-P[:,1]*sc
    for i,t in enumerate(T):
        x,y=X[t],Y[t]; d=(x[1]-x[0])*(y[2]-y[0])-(x[2]-x[0])*(y[1]-y[0])
        if abs(d)<1e-6: continue
        x0,x1=int(max(0,x.min())),int(min(w-1,x.max()+1)); y0,y1=int(max(0,y.min())),int(min(h-1,y.max()+1))
        if x1<x0 or y1<y0: continue
        gx,gy=np.meshgrid(np.arange(x0,x1+1),np.arange(y0,y1+1)); b=((gx-x[0])*(y[2]-y[0])-(x[2]-x[0])*(gy-y[0]))/d; c=((x[1]-x[0])*(gy-y[0])-(gx-x[0])*(y[1]-y[0]))/d; a=1-b-c
        yield i,d<0,slice(y0,y1+1),slice(x0,x1+1),a,b,c,(a>=-.002)&(b>=-.002)&(c>=-.002),a*P[t[0],2]+b*P[t[1],2]+c*P[t[2],2]
def sample(t,u,v):
    """The colour between four points of the picture (v from the bottom)."""
    h,w=t.shape[:2]; x=(u%1)*w-.5; y=((1-v)%1)*h-.5; x0=np.floor(x).astype(int); y0=np.floor(y).astype(int); fx=(x-x0)[...,None]; fy=(y-y0)[...,None]; q=lambda j,i:t[j%h,i%w]
    return (q(y0,x0)*(1-fx)+q(y0,x0+1)*fx)*(1-fy)+(q(y0+1,x0)*(1-fx)+q(y0+1,x0+1)*fx)*fy
_small={}
x2=lambda p,q: abs(p[0]*q[1]-p[1]*q[0])
def pick(k,texels):
    """The picture, halved while more than about 1.5 of its points fall in one of the drawing: what the game does with its mip levels."""
    n=max(0,int(round(math.log2(max(texels,1e-3))-.35))); key=(k,min(n,4))
    if key not in _small:
        a=tex(k).astype(np.float32)
        for _ in range(key[1]):
            h,w=a.shape[0]//2*2,a.shape[1]//2*2; a=a[:h,:w].reshape(h//2,2,w//2,2,-1).mean((1,3))
            if min(a.shape[:2])<4: break
        _small[key]=a
    return _small[key]
def shadow(parts,res=1100,span=30):
    R=np.array([np.cross([0,0,1.],SUN),[0,0,0],SUN]); R[0]/=np.linalg.norm(R[0]); R[1]=np.cross(SUN,R[0]); z=np.full((res,res),-1e9); sc=res/span
    for P,U,T,k in parts:
        if k=='flag': continue
        cut=has_holes(k)
        for i,f,sy,sx,a,b,c,ok,zz in raster(P@R.T,T,sc,res/2,res/2,res,res):
            if cut: uv=a[...,None]*U[T[i][0]]+b[...,None]*U[T[i][1]]+c[...,None]*U[T[i][2]]; ok=ok&(sample(tex(k),uv[...,0],uv[...,1])[...,3]>110)
            q=ok&(zz>z[sy,sx]); z[sy,sx][q]=zz[q]
    return R,z,sc
def has_holes(k): return any(q in k for q in ('fence','props','horse','east_stable','west_','trim','tents')) or 'med_' in k
def lit(sh,W):
    """How much sun reaches these points: 0 to 1, soft at the edge."""
    R,z,sc=sh; n=z.shape[0]; Q=W@R.T; x=Q[...,0]*sc+n/2; y=n/2-Q[...,1]*sc; s=0
    for dx,dy in ((-1.2,-.6),(.6,-1.2),(1.2,.6),(-.6,1.2),(0,0),(2.2,0),(-2.2,0),(0,2.2),(0,-2.2)): i=np.clip((x+dx).astype(int),0,n-1); j=np.clip((y+dy).astype(int),0,n-1); s=s+(z[j,i]<Q[...,2]+.16)
    return s/9.
def draw(m,az=-40,el=47,size=(900,880),scale=36,off=.635,ss=3,ground=None,back=False,shadows=True,centre=(0,0,0),bg=BG,only=None):
    """ground: (picture, half width, half length, centre x, centre y)."""
    w,h=size[0]*ss,size[1]*ss; R=basis(az,el); sc=scale*ss; im=np.empty((h,w,3)); im[:]=bg; z=np.full((h,w),-1e9); bk=np.zeros((h,w),np.uint8); parts=[(np.asarray(P,float),np.asarray(U,float),np.asarray(T),k) for P,U,T,k in m.parts]; C=np.array(centre,float)
    sh=shadow(parts) if shadows and not back else None; todo=[]
    if ground is not None:
        k,hx,hy,cx,cy=ground; todo.append((np.array([(cx-hx,cy-hy,-.02),(cx+hx,cy-hy,-.02),(cx+hx,cy+hy,-.02),(cx-hx,cy+hy,-.02)],float),np.array([(0,0),(1,0),(1,1),(0,1)],float),np.array([(0,1,2),(0,2,3)]),k,True))
    elif not back: todo.append((np.array([(-40,-40,-.02),(40,-40,-.02),(40,40,-.02),(-40,40,-.02)],float),np.zeros((4,2)),np.array([(0,1,2),(0,2,3)]),None,True))
    if ground is not None and not back: todo.insert(0,(np.array([(-40,-40,-.03),(40,-40,-.03),(40,40,-.03),(-40,40,-.03)],float),np.zeros((4,2)),np.array([(0,1,2),(0,2,3)]),None,True))
    for P,U,T,k in parts: todo.append((P,U,T,k,False))
    for P,U,T,k,flat in todo:
        N=normals(P,T,k in SOFT); cut=k is not None and has_holes(k); A=None
        for i,front,sy,sx,a,b,c,ok,zz in raster((P-C)@R.T,T,sc,w/2,h*off,w,h):
            if back:
                if flat: continue
                if cut: uv=a[...,None]*U[T[i][0]]+b[...,None]*U[T[i][1]]+c[...,None]*U[T[i][2]]; ok=ok&(sample(tex(k),uv[...,0],uv[...,1])[...,3]>110)
                q=ok&(zz>z[sy,sx]+(0 if front else 1e-3)); z[sy,sx][q]=zz[q]; bk[sy,sx][q]=0 if front else (2 if k in SOFT else 1); continue
            if not front: continue
            ok=ok&(zz>z[sy,sx])
            if not ok.any(): continue
            W=a[...,None]*P[T[i][0]]+b[...,None]*P[T[i][1]]+c[...,None]*P[T[i][2]]
            if k is not None:
                uv=a[...,None]*U[T[i][0]]+b[...,None]*U[T[i][1]]+c[...,None]*U[T[i][2]]; t0=tex(k); ar=x2(U[T[i][1]]-U[T[i][0]],U[T[i][2]]-U[T[i][0]])*t0.shape[0]*t0.shape[1]; pr=((P-C)@R.T)[T[i]][:,:2]*sc; ap=x2(pr[1]-pr[0],pr[2]-pr[0])+1e-6; px=sample(pick(k,math.sqrt(ar/ap)*ss*.8),uv[...,0],uv[...,1])
            else: px=np.empty((*ok.shape,4)); px[...,:3]=bg; px[...,3]=255
            if cut: ok=ok&(px[...,3]>110)
            n=a[...,None]*N[i,0]+b[...,None]*N[i,1]+c[...,None]*N[i,2]; n/=np.linalg.norm(n,axis=-1,keepdims=True)+1e-9; s=lit(sh,W) if sh else np.ones(ok.shape)
            if flat:
                L=(.74+.26*s)[...,None]; q=im[sy,sx]
                if k is None: q[ok]=(px[...,:3]*L)[ok]
                else: al=px[...,3:]/255; q[ok]=(q*(1-al)+px[...,:3]*al*L)[ok]
                if k is not None: z[sy,sx][ok]=zz[ok]-1e-3
                continue
            d=np.clip(n@SUN,0,1); L=.60+.13*n[...,2]+.50*d*s; im[sy,sx][ok]=np.clip(px[...,:3]*L[...,None]*1.05,0,255)[ok]; z[sy,sx][ok]=zz[ok]
    if back: return bk
    return Image.fromarray(im.astype(np.uint8)).resize(size,Image.LANCZOS)
