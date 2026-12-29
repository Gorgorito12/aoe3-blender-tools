# SPDX-License-Identifier: GPL-3.0-or-later
"""gr2out.py: writes a model of several meshes, with the materials, vertex layout (position, normal, tangent, picture) and axes of the game's own
west_shelter_age2, and the clip of a collapse."""
import sys,struct,math; import numpy as np
from draw7 import normals
from aoe3game import gr2,gr2_edit,gr2_write,precomp
from aoe3game.gr2_types import Spec,schema
W,Flat=gr2_write.W,gr2_write.Flat; UPM=gr2_write.STOCK_BASIS['units_per_meter']; IDT=gr2_write.IDENTITY_TRANSFORM
C=np.array([[-1.,0,0],[0,0,1],[0,-1,0]]); fp=lambda P:np.asarray(P,float)@C.T*UPM
REF=open('cache/gr2/x_west_shelter_age2.gr2','rb').read()
def weld(P,U,T,soft,skin=None):
    """Corners with the same place, normal and picture are one vertex."""
    N=normals(P,T,soft).reshape(-1,3); i=np.asarray(T).ravel(); key=np.c_[P[i].round(4),(N*200).round(),U[i].round(5)]
    if skin is not None: key=np.c_[key,skin[0][i],(skin[1][i]*255).round()]
    _,f,inv=np.unique(key,axis=0,return_index=True,return_inverse=True); return P[i][f],N[f],U[i][f],inv.reshape(-1,3),(None if skin is None else (skin[0][i][f],skin[1][i][f]))
def tangents(P,N,U,T):
    e1,e2=P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]; d1,d2=U[T[:,1]]-U[T[:,0]],U[T[:,2]]-U[T[:,0]]; det=d1[:,0]*d2[:,1]-d2[:,0]*d1[:,1]; t=(e1*d2[:,1:]-e2*d1[:,1:])*np.where(det<0,-1.,1.)[:,None]; o=np.zeros_like(P)
    for k in range(3): np.add.at(o,T[:,k],t)
    o-=N*(o*N).sum(1,keepdims=True); L=np.linalg.norm(o,axis=1); b=L<1e-9; o[b]=np.cross(np.where(np.abs(N[b][:,1:2])<.9,[[0,1.,0]],[[1.,0,0]]),N[b]); return o/np.maximum(np.linalg.norm(o,axis=1),1e-9)[:,None]
def model(name,bones,meshes,tex,main='bone_main'):
    """bones: [(name, place)] under the root. meshes: [(mesh, bone or None, [part or (part, bones, weights)])]; with None each part brings its own bones (numbers in `bones`).
    tex: {picture of ours: (path under art without ending, soft)}."""
    S=schema(); doc=gr2.load(REF); cp=gr2_edit._Copier(doc); src=doc.root(); find=lambda n:next(m for m in src.get('Materials') if m.get('Name')==n); mats={}; texs={}
    def put(o,path):                                    # a copy of its settings, with our picture's name where it stands
        w=gr2_edit._Copier(doc).obj(o)
        if w is not None and 'File Name' in w.values: w.values['File Name']=path
        return w
    def mat(k):
        if k in mats: return mats[k]
        path='C:\\age3w\\art\\'+tex[k][0]+'.ddt'; t=texs[k]=W(S['Texture'],FromFileName=path,TextureType=0,Width=0,Height=0,Encoding=1,SubFormat=0,Layout=W(S['PixelLayout'],BytesPerPixel=4,ShiftForComponent=(0,8,16,24),BitsForComponent=(8,8,8,8)),Images=[]); n=len(mats)*2; maps=[]; proto=find('pixelxform1' if len(tex[k])>2 else 'alphatest props')          # a third value: the picture's alpha is the player's colour, not a hole
        for j,mp in enumerate(proto.get('Maps')): q=mp.get('Map'); maps.append(W(S['MaterialMap'],Usage=mp.get('Usage'),Map=W(S['Material'],Name=f'Map #{n+j+1}',Maps=[],Texture=t,ExtendedData=put(q.get('ExtendedData'),path))))
        mats[k]=W(S['Material'],Name='pixelxform1' if len(tex[k])>2 else 'alphatest '+tex[k][0].split('\\')[-1],Maps=maps,ExtendedData=put(proto.get('ExtendedData'),path)); return mats[k]
    up=W(S['UserProperties'],UserDefinedProperties=''); bl=[W(S['Bone'],Name=main,ParentIndex=-1,Transform=IDT,InverseWorldTransform=tuple(np.eye(4).ravel()),ExtendedData=up)]; at={}
    for n,p in bones: q=fp(p); at[n]=q; M=np.eye(4); M[3,:3]=-q; bl.append(W(S['Bone'],Name=n,ParentIndex=0,Transform=(1,*map(float,q))+IDT[4:],InverseWorldTransform=tuple(M.ravel()),ExtendedData=up))
    R=gr2; rig=Spec('V',[(R.REAL32,'Position',None,3),(R.REAL32,'Normal',None,3),(R.REAL32,'Tangent',None,3),(R.REAL32,'TextureCoordinates0',None,2)])
    skn=Spec('VS',[(R.REAL32,'Position',None,3),(R.NORMAL_UINT8,'BoneWeights',None,4),(R.UINT8,'BoneIndices',None,4),(R.REAL32,'Normal',None,3),(R.REAL32,'Tangent',None,3),(R.REAL32,'TextureCoordinates0',None,2)])
    MM=[];VV=[];TT=[]; st={}
    for mn,bn,parts in meshes:
        by={}
        for p in parts: part,sk=(p,None) if bn else (p[0],p[1:]); by.setdefault(part[3],[]).append((part,sk))
        P=[];N=[];U=[];G=[];I=[];B=[];w_=[]; nv=0; nt=0
        for j,(k,L) in enumerate(by.items()):
            a=0
            for (p,u,t,_),sk in L:
                p,n,u,t,sk=weld(np.asarray(p,float),np.asarray(u,float),np.asarray(t),tex[k][1],sk); P.append(p);N.append(n);U.append(u);I.append(t[:,::-1]+nv); nv+=len(p); a+=len(t)
                if sk is not None: B.append(sk[0]); w_.append(sk[1])
            G.append((j,nt,a)); nt+=a
        P=fp(np.concatenate(P)); N=np.concatenate(N)@C.T; U=np.concatenate(U)*[1,-1]+[0,1]; I=np.concatenate(I); X=tangents(P,N,U,I); assert nv<65536
        if bn: names=[bn]; row=np.c_[P,N,X,U].astype('<f4').tobytes(); spec=rig; own=np.zeros((nv,1),int)
        else:
            B=np.concatenate(B).astype(int); w_=np.concatenate(w_); used=np.unique(B[w_>0]); names=[bones[i][0] for i in used]; loc=np.searchsorted(used,np.where(w_>0,B,used[0])); a=np.rint(w_[:,0]*255).astype(int); wb=np.c_[a,255-a,a*0,a*0].astype('u1'); ib=np.c_[loc,a*0,a*0].astype('u1'); assert len(used)<=48,len(used)
            q=np.zeros(nv,[('p','<f4',3),('w','u1',4),('i','u1',4),('n','<f4',3),('t','<f4',3),('u','<f4',2)]); q['p'],q['w'],q['i'],q['n'],q['t'],q['u']=P,wb,ib,N,X,U; row=q.tobytes(); spec=skn; own=loc*(w_>0)+-1*(w_<=0)
        vd=W(S['VertexData'],Vertices=Flat(spec,row,nv),VertexAnnotationSets=[]); fl=I.ravel(); tp=W(S['TriTopology'],Groups=Flat(S['TriMaterialGroup'],b''.join(struct.pack('<3i',*g) for g in G),len(G)),Indices=[],Indices16=Flat(S['Int16'],fl.astype('<u2').tobytes(),len(fl))); bb=[]
        for j,n in enumerate(names): s=(own==j).any(1); q=P[s]-at[n]; bb.append(W(S['BoneBinding'],BoneName=n,OBBMin=tuple(map(float,q.min(0))),OBBMax=tuple(map(float,q.max(0))),TriangleIndices=[]))
        MM.append(W(S['Mesh'],Name=mn,PrimaryVertexData=vd,MorphTargets=[],PrimaryTopology=tp,MaterialBindings=[W(S['MaterialBinding'],Material=mat(k)) for k in by],BoneBindings=bb,ExtendedData=up)); VV.append(vd); TT.append(tp); st[mn]=(nv,nt)
    sk=W(S['Skeleton'],Name=main,Bones=bl); md=W(S['Model'],Name=main,Skeleton=sk,InitialPlacement=IDT,MeshBindings=[W(S['ModelMeshBinding'],Mesh=m) for m in MM])
    root=W(S['FileInfo'],ArtToolInfo=cp.obj(src.get('ArtToolInfo')),ExporterInfo=cp.obj(src.get('ExporterInfo')),FromFileName=name,Textures=list(texs.values()),Materials=[mp.values['Map'] for m in mats.values() for mp in m.values['Maps']]+list(mats.values()),Skeletons=[sk],VertexDatas=VV,TriTopologies=TT,Meshes=MM,Models=[md],TrackGroups=[],Animations=[])
    return gr2_write.serialize(root,type_tag=doc.c.type_tag),st
def quat(R):
    from aoe3game.gr2_anim import matrix_quat
    return matrix_quat(R)
def clip(name,bones,tr,times,dur):
    from aoe3game import gr2_anim; T=[('bone_main',[0.],np.zeros((1,3)),np.array([[0,0,0,1.]]))]
    for n,p in bones:
        q=fp(p); mv=tr.get(n)
        if mv is None: T.append((n,[0.],q[None],np.array([[0,0,0,1.]])))
        else: T.append((n,times,np.array([fp(np.asarray(p)+d) for d,_ in mv]),np.array([quat(C@R@C.T) for _,R in mv])))
    return gr2_anim.animation_file(name,dur,'bone_main',T,timestep=1/60)
ONE=struct.pack('<4f',0,0,0,1)
def tags(like,names,dur=0.,keys=1):
    """names: {tag: [track]}, a track one place (ours) or a list of places. `like`: a tag file of the game, for the fields nobody has named."""
    p=precomp.load(open(like,'rb').read()); p.names=list(names); p.rotations=[]; p.positions=[]; p.mapping=[]; p.duration=dur
    for i,(n,L) in enumerate(names.items()):
        t=[]
        for q in L: q=np.atleast_2d(np.asarray(q,float)); q=np.repeat(q,keys,0) if len(q)==1 else q; assert len(q)==keys; t.append(len(p.positions)); p.positions.append([tuple(map(float,fp(x))) for x in q]); p.rotations.append([ONE]*keys)
        p.mapping.append((i,t))
    d=p.encode(); precomp.load(d); return d
