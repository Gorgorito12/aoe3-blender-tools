# SPDX-License-Identifier: GPL-3.0-or-later
"""stage_h.py: the building stages of the three tent houses (con 1..3) and their collapse, out of their own parts, as stages11.py does for the stable and the barracks."""
from damage_h import *
_s=open(SRC_+'/stages11.py',encoding='utf-8').read(); exec(ours(lift(_s,'def both(p)','def frame(').replace("tx=f'tents10_{bd}'","tx='tents_h'"))); exec(lift(_s,'def axis(v,a)','if __name__'))
class D11: bar=staticmethod(bar)
WALLS=dict(a=('Al','Ar','Ag'),b=('Bl','Br','Bb','Bw'),c=('Cw','Cb','Cg'))
STAGE=dict(a=dict(s2=('Ag',),s3=('Al','Ar','Ag','AL'),R=('AL','AR')),b=dict(s2=('Bb',),s3=('Bl','Br','Bb','Bw','BL','BB'),R=('BF','BL','BR','BB','BQ','BO')),c=dict(s2=('Cb',),s3=('Cw','Cb','Cg','CB','CF'),R=('CF','CA','CB')))
INS={'Al':'Ic','Ar':'Ib','Ag':'Ia','Bl':'If','Br':'Ie','Bb':'Id','Bw':'Ii','Cw':'Ih','Cb':'Ig','Cg':'Ij'}
def tag(m,k):
    """(kind, region) of each part: cloth trim post stick rope peg prop inner hammock."""
    ro={r[4] for r in m.ropes}; pg={r[5] for r in m.ropes}; o=[]; ps=posts_of(m); roofs=[(where('h',U),P) for P,U,T,t in m.parts if t=='tents_h' and where('h',U) in STAGE[k]['R']]
    for i,(P,U,T,t) in enumerate(m.parts):
        ext=np.ptp(P,axis=0); w=where('h',U) if t=='tents_h' else ''
        if i in ro: o.append(('rope','')); continue
        if i in pg: o.append(('peg','')); continue
        if t!='tents_h' or i in m.storei: o.append(('prop','')); continue
        if w in('P','Q'):
            c=P[:,:2].mean(0); up=ext[2]>1.0 and max(ext[:2])<.8; cap=max(ext)<.45 and any(np.hypot(c[0]-q[0],c[1]-q[1])<.25 and abs(P[:,2].max()-q[3])<.15 for q in ps); o.append(('post' if up or cap else 'stick','')); continue
        if w=='T': c=P.mean(0); o.append(('trim',min(roofs,key=lambda q:min(np.linalg.norm(q[1]-c,axis=1).min(),np.linalg.norm(q[1][q[1][:,2]<np.percentile(q[1][:,2],50)]-c,axis=1).min()))[0])); continue
        o.append(('hammock' if w in('HA','J') else 'inner' if w[0]=='I' else 'cloth',w))
    return o
ROLLS=dict(a=[((-1.5,1.2),(.9,1.5),.36,'Al'),((-.6,-.7),(1.6,-1.1),.34,'Ar')],b=[((-1.0,1.3),(1.3,1.6),.36,'Bb'),((-1.2,-.6),(.9,-1.0),.34,'Bl')],c=[((-1.9,1.9),(.7,2.2),.36,'Cb'),((-1.2,-.3),(1.5,-.5),.34,'Cw')])
def con(k,n):
    KEY[0]=k; m0=HOUSES[k](); K_=tag(m0,k); m=T8.Model(); keep=[]; I=lambda *a:[i for i,q in enumerate(K_) if q[0] in a]; ps=posts_of(m0); S=STAGE[k]; cl=lambda L:[i for i,q in enumerate(K_) if q[0]=='cloth' and q[1] in L]
    centre=np.mean(m0.box,0); back=lambda P:P[:,:2].mean(0)@np.array([math.cos(math.radians(50)),math.sin(math.radians(50))])      # how far from the camera it stands
    if n==1: keep=[i for i in I('post') if back(m0.parts[i][0])>.4]+I('peg')
    if n>=2: keep=I('post','peg')
    if n==2: keep+=cl(S['s2'])+[r[4] for r in m0.ropes if 'back' in r[0]]
    if n==3: keep+=cl(S['s3'])+I('rope')+[i for i,q in enumerate(K_) if q[0]=='trim' and q[1] in S['s3']]+[i for i,q in enumerate(K_) if q[0]=='inner' and q[1] in [INS[w] for w in S['s3'] if w in INS]]
    keep+=[i for i in I('prop') if i not in m0.storei] if n<3 else I('prop')
    out=[i for i in m0.storei if np.abs(m0.parts[i][0][:,:2].mean(0)).max()>2.2]; keep=keep+out if n<3 else [i for i in keep if i not in out]      # the game's scaffold stands where the goods outside will be
    for i in sorted(set(keep)):
        p=m0.parts[i]; m.parts.append(both(p) if K_[i][0] in('cloth','trim') else p)
    cs=[min(ps,key=lambda q:np.hypot(q[0]-c[0],q[1]-c[1])) for c in m0.box]
    if n>=2:                                           # rails from pole to pole, where the cloth will hang
        for q,(a,b) in enumerate(zip(cs,cs[1:]+cs[:1])):
            if np.hypot(a[0]-b[0],a[1]-b[1])<.8 or (n==3): continue
            L=[np.array(x) for x in m0.way]; mid=np.array([(a[0]+b[0])/2,(a[1]+b[1])/2])
            if min(np.hypot(*(mid-(x*(1-t)+y*t))) for x,y in zip(L,L[1:]) for t in np.linspace(0,1,20))<.45: continue             # not across the door
            z=min(a[3],b[3])-.12; stick(m,'h',(a[0],a[1],z),(b[0],b[1],z),.07,'PQ'[q%2])
        if k!='b':                                     # the ridge pole, from end to end, and the rafters that hold it over the end walls
            V=np.concatenate([m0.parts[i][0] for i in I('stick')]); V=V[V[:,2]>V[:,2].max()-.6]; d=V[:,:2]-V[:,:2].mean(0); u=np.linalg.svd(d,full_matrices=False)[2][0]; t=d@u; o_=V[:,:2].mean(0); z=V[:,2].mean(); e0,e1=o_+u*t.min(),o_+u*t.max(); stick(m,'h',(*e0,z),(*e1,z),.09)
            for q,a in enumerate(cs):
                if n==3: break
                w=(np.array(a[:2])-o_)@u; stick(m,'h',(a[0],a[1],a[3]-.10),(*(o_+u*w),z-.05),.065,'PQ'[q%2])
        if k=='b' and n==2:
            top_=max(ps,key=lambda q:q[3]); 
            for q,a in enumerate(sorted(cs,key=lambda a:-np.hypot(a[0]-top_[0],a[1]-top_[1]))[:4]): stick(m,'h',(a[0],a[1],a[3]-.10),(top_[0]*.97+a[0]*.03,top_[1]*.97+a[1]*.03,top_[3]-.95),.065,'PQ'[q%2])
    R=ROLLS[k]
    if n==1:
        for j,(a,b) in enumerate((((-1.6,-1.5),(1.5,-1.9)),((-1.8,-1.85),(1.2,-2.2)),((-1.3,-1.65),(1.6,-2.15)))): z=.10+(.17 if j==2 else 0); stick(m,'h',(*a,z),(*b,z),.095-.01*j,'PQP'[j])
        for q,(a,b,r,w) in enumerate(R): roll(m,'h',a,b,r,w,seed=q+1)
    if n==2: roll(m,'h',*R[1][:3],R[1][3],seed=2)
    if n==3: roll(m,'h',(R[1][0][0],R[1][0][1]),(R[1][1][0]*.7,R[1][1][1]),R[1][2]*.85,R[1][3],seed=2)
    return m
def death(k):
    """groups: [(name, [(part, bones, weights)])]; bones; tracks. As stages11.death, for one block without flag."""
    KEY[0]=k; m=HOUSES[k](); K_=tag(m,k); dm='tents_h_dmg'; rs=np.random.RandomState(5+ord(k)); DUR=2.0; times=np.linspace(0,DUR,41); bones=[]; tr={}; I=np.eye(3); mid=np.mean(m.box,0)
    def bone(n,p,f=None): bones.append((n,np.array(p,float))); tr[n]=None if f is None else [f(t) for t in times]; return len(bones)-1
    ps=posts_of(m); cor=PLAN[k][1]; start=np.asarray(m.box[cor]) if cor is not None else {r[0]:r for r in m.ropes}[PLAN[k][2][0]][1][:2]
    root=bone('bone_props',(0,0,0)); sb=bone('bone_store',(0,0,0),lambda t:(np.array([0,0,-1.75*np.clip((t-.25)/.85,0,1)**1.4]),I)); inn=lambda P:np.abs(P[:,:2].mean(0)-mid).max()<1.75 and P[:,2].min()<1.6
    still=[(i,sb if q[0]=='prop' and inn(m.parts[i][0]) else root) for i,q in enumerate(K_) if q[0] in('prop','peg')]
    out=[('props',[(m.parts[i],np.full((len(m.parts[i][0]),2),b),np.tile([1.,0.],(len(m.parts[i][0]),1))) for i,b in still])]; G=np.concatenate([m.parts[i][0] for i,b in still if b==root and K_[i][0]=='prop']); base=lambda p:max([0]+[q for q in G[np.hypot(G[:,0]-p[0],G[:,1]-p[1])<.45][:,2]])
    L=[i for i,q in enumerate(K_) if q[0] in('cloth','trim','hammock')]; V=np.unique(np.concatenate([m.parts[i][0] for i in L]).round(2),axis=0); C=[V[np.argmax(V[:,2])]]
    while len(C)<17: d=np.min([np.linalg.norm((V-c)*[1,1,1.15],axis=1) for c in C],0); C.append(V[np.argmax(d)])
    C=np.array(C); ids=[]
    for j,c in enumerate(C):
        far=np.linalg.norm(c[:2]-start); t0=.10+far*.045; h=c[2]; fall=.36+.27*math.sqrt(max(h,.3)/2); lay=min(h,.08+.045*h+rs.rand()*.22+(base(c)*.95 if h>1 else 0)); o=(c[:2]-mid); o=o/(np.linalg.norm(o)+1e-6); sh=np.array([*(o*(.18 if h<1 else .36)*(.6+.8*rs.rand())+rs.randn(2)*.12),0]); turn=rs.randn(3)*(.26 if h>1 else .08)
        def f(t,c=c,t0=t0,fall=fall,lay=lay,h=h,sh=sh,turn=turn): s=np.clip((t-t0)/fall,0,1); z=h-(h-lay)*(s**2.1); q=c+sh*s**1.3; return np.array([q[0],q[1],z])-c,axis(turn,np.linalg.norm(turn)*s**1.5)
        ids.append(bone(f'bone_cloth_{j:02d}',c,f))
    cl=[]
    for i in L:
        P,U,T,_=both(m.parts[i]) if K_[i][0]!='hammock' else m.parts[i]; d=np.linalg.norm(P[:,None]-C[None],axis=2)+1e-3; o=np.argsort(d,axis=1)[:,:2]; w=1/np.take_along_axis(d,o,1)**2; w/=w.sum(1,keepdims=True); cl.append(((P,U,T,dm),np.array(ids)[o],w))
    out.append(('tent_tall',cl)); near=lambda p:ids[int(np.argmin(np.linalg.norm(C-p,axis=1)))]; poles=[]; feet={}
    for i,(q_,_) in enumerate(K_):
        P,U,T,_=m.parts[i]
        if q_=='rope': B_=np.array([near(P[j]) if j<3 else root for j in range(6)]); poles.append(((P,U,T,dm),np.c_[B_,B_],np.tile([1.,0.],(6,1))))
        elif q_=='stick': poles.append(((P,U,T,dm),np.full((len(P),2),near(P.mean(0))),np.tile([1.,0.],(len(P),1))))
        elif q_=='post':
            c=P[P[:,2]<P[:,2].min()+.1][:,:2].mean(0) if np.ptp(P[:,2])>1 else P[:,:2].mean(0); q=next((f for f in feet if np.hypot(*(np.array(f)-c))<.36),None)
            if q is None:
                q=tuple(c); foot=np.array([*c,0]); d=mid-c if np.hypot(*(c-mid))>.7 else np.array([-.5,-.8]); d=d/(np.linalg.norm(d)+1e-6)+rs.randn(2)*.30; d/=np.linalg.norm(d); t0=.12+np.linalg.norm(c-start)*.045; ax=np.array([-d[1],d[0],0])
                feet[q]=bone(f'bone_post_{len(feet):02d}',foot,lambda t,ax=ax,t0=t0:(np.array([0,0,.09*np.clip((t-t0)/.95,0,1)]),axis(ax,math.radians(86)*np.clip((t-t0)/.95,0,1)**2.0)))
            poles.append(((P,U,T,dm),np.full((len(P),2),feet[q]),np.tile([1.,0.],(len(P),1))))
    out.append(('poles',poles)); return out,bones,tr,times,DUR,m
def posed(o,B_,tr,q):
    w=T8.Model()
    for n,L in o:
        for (P,U,T,k),bi,wt in L:
            Q=np.zeros_like(P)
            for c in (0,1):
                for u in np.unique(bi[:,c]): s=bi[:,c]==u; nm,rest=B_[u]; mv=tr[nm]; d,R=mv[q] if mv else (np.zeros(3),np.eye(3)); Q[s]+=wt[s,c:c+1]*((P[s]-rest)@R.T+rest+d)
            w.parts.append((Q,U,T,k))
    return w
if __name__=='__main__':
    L=[]
    for k in 'abc':
        for n in (1,2,3): m=con(k,n); print(k,'con',n,m.tris); L.append(DR.draw(m,az=-40,size=(560,540),scale=54,off=.62,ss=2,ground=None).convert('RGB'))
        o,B_,tr,t,D,m=death(k); print(k,'death',{n:sum(len(p[0][2]) for p in L_) for n,L_ in o},len(B_),'bones')
        for q in (10,20,40): L.append(DR.draw(posed(o,B_,tr,q),az=-40,size=(560,540),scale=54,off=.62,ss=2,ground=None).convert('RGB'))
    O=Image.new('RGB',(560*6,540*3))
    for i,a in enumerate(L): O.paste(a,(i%6*560,i//6*540))
    O.save(HOME+'/z_stage.png')
