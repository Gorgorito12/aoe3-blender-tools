# SPDX-License-Identifier: GPL-3.0-or-later
from lib import *
import numpy as np
from PIL import Image,ImageDraw
def split(k):
    """The loose pieces of a model: [(positions, uvs, triangles, texture index)], joined where corners share a place."""
    m=copy.model(k+'.gr2'); out=[]
    for q in m['meshes']:
        P,UV,T,F=q['positions'],q['uvs'],np.asarray(q['triangles']),np.asarray(q['face_textures'])
        _,w=np.unique(np.round(P,3),axis=0,return_inverse=True); w=w.ravel(); par=np.arange(w.max()+1)
        def f(a):
            while par[a]!=a: par[a]=par[par[a]]; a=par[a]
            return a
        for t in T: a,b,c=(f(w[i]) for i in t); par[b]=a; par[f(c)]=a
        g=np.array([f(w[t[0]]) for t in T])
        for r in np.unique(g):
            for x in np.unique(F[g==r]):
                s=T[(g==r)&(F==x)]; u,inv=np.unique(s,return_inverse=True); out.append((P[u],UV[u],inv.reshape(-1,3),int(x)))
    return m,out
def draw(P,UV,T,tex,size,az=35,el=28):
    """A small textured picture of one piece."""
    a,e=np.radians(az),np.radians(el); R=np.array([[np.cos(a),np.sin(a),0],[-np.sin(a)*np.sin(e),np.cos(a)*np.sin(e),np.cos(e)],[np.sin(a)*np.cos(e),-np.cos(a)*np.cos(e),np.sin(e)]])
    Q=P@R.T; lo,hi=Q.min(0),Q.max(0); s=(size-12)/max(hi[0]-lo[0],hi[1]-lo[1],1e-3); X=(Q[:,0]-lo[0])*s+6; Y=size-6-(Q[:,1]-lo[1])*s
    im=np.full((size,size,3),70,np.uint8); z=np.full((size,size),-1e9); h,w=tex.shape[:2]
    for t in T:
        x,y=X[t],Y[t]; d=(x[1]-x[0])*(y[2]-y[0])-(x[2]-x[0])*(y[1]-y[0])
        if abs(d)<1e-6: continue
        x0,x1=int(max(0,x.min())),int(min(size-1,x.max()+1)); y0,y1=int(max(0,y.min())),int(min(size-1,y.max()+1)); gx,gy=np.meshgrid(np.arange(x0,x1+1),np.arange(y0,y1+1))
        b=((gx-x[0])*(y[2]-y[0])-(x[2]-x[0])*(gy-y[0]))/d; c=((x[1]-x[0])*(gy-y[0])-(gx-x[0])*(y[1]-y[0]))/d; a0=1-b-c
        zz=a0*Q[t[0],2]+b*Q[t[1],2]+c*Q[t[2],2]; uv=a0[...,None]*UV[t[0]]+b[...,None]*UV[t[1]]+c[...,None]*UV[t[2]]
        px=tex[(((1-uv[...,1])%1)*h).astype(int)%h,((uv[...,0]%1)*w).astype(int)%w]; ok=(a0>=-.01)&(b>=-.01)&(c>=-.01)&(zz>z[y0:y1+1,x0:x1+1])
        im[y0:y1+1,x0:x1+1][ok]=px[...,:3][ok]; z[y0:y1+1,x0:x1+1][ok]=zz[ok]
    return Image.fromarray(im)
def textures(m,key):
    o=[]
    for t in m['textures']:
        k=copy.texture_key(t,key+'.gr2'); im=copy.image(k) if k else None; o.append(np.asarray((im if isinstance(im,Image.Image) else Image.fromarray(np.asarray(im))).convert('RGB')) if im is not None else np.full((4,4,3),128,np.uint8))
    return o
