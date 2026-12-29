# SPDX-License-Identifier: GPL-3.0-or-later
"""damage_h.py: the three tent houses damaged, with damage11.py's own cloth burner, torn pieces and rafters: three impact points a house (as the game's houses), 4 or 5 pieces each.
`paint` writes tents_h_dmg.png (the one picture of the three, burnt through); `inner <a|b|c>` finds the cloths whose other side a camera sees; `tris`."""
import sys,json,os; A_=sys.argv[1:]; sys.argv=['x','-']; import tents_h as H_; from tents_h import *; sys.argv=['x']+A_
def begin_h(): T8.begin('s'); T8.BD='h'; T8.TX='tents_h'
SRC=open(SRC_+'/damage11.py',encoding='utf-8').read()
def lift(src,a,b): i=src.index(a); return src[i:src.index(b,i)]
def ours(t): return t.replace("f'tents11_{bd}_dmg'","'tents_h_dmg'").replace("f'tents10_{bd}'","'tents_h'").replace("f'tents10_{bd}.png'","HOME+'/tents_h.png'").replace("f'tents11_{bd}_dmg.png'","HOME+'/tents_h_dmg.png'").replace('T8.begin(bd)','begin_h()').replace("T8.TX='tents_h'; T8.RS","T8.RS")
TOPH=[4.5]; KEY=['a']
body=ours(lift(SRC,'def burn(bd)',"for _b in 'sb'"))+ours(lift(SRC,'def where(bd,U)','def stable_d('))
i=body.index("low=(P[:,1].mean()"); j=body.index('hold=np.clip'); body=body[:i]+'top_=TOPH[0]; '+body[j:]
body=body.replace("w in ('P','Q','rope','R')","w in ('P','Q','rope','R','HA','J','RLa','RLb','RLc')").replace("f'damage11_{bd}.json'","f'{HOME}/damage_h_{KEY[0]}.json'").replace("assert len(m.impact)==4","assert len(m.impact)==3").replace("k in tuple('PQTRI')","k in ('P','Q','T')").replace("wd=w if w not in 'TI' else ('LO' if low_(P,bd) else 'WB')","wd='WB'")
# cloth of the picture: (along, down, half width, half height, seed); down is from the ridge
HOLES={'h':dict(AL=[(.52,.44,1.25,.92,3)],AR=[(.46,.44,1.20,.90,14)],Ag=[(.27,.42,.72,.85,5)],BL=[(.50,.62,.98,.80,12)],BR=[(.52,.63,.98,.80,8)],BB=[(.49,.62,.92,.76,2)],CA=[(.52,.30,1.15,1.00,21)],CB=[(.40,.46,1.20,.88,4)],Cg=[(.27,.44,.66,.85,17)])}
# on so small a roof a loose piece showed as a raised patch in a burnt ring (seen in the game): it covers the ring too, and lies closer to the cloth
body=body.replace('more=.30','more=.62').replace('lift=.05','lift=.03'); assert 'more=.62' in body and 'lift=.03' in body
SIZE=lambda bd,k:PT.CLOTHS['h'][k][:2]
exec(body)
if os.path.exists(HOME+'/tents_h_dmg.png'): DR.TEX['tents_h_dmg']=np.asarray(Image.open(HOME+'/tents_h_dmg.png'))
DR.SOFT=tuple(DR.SOFT)+('tents_h_dmg',); _h=DR.has_holes; DR.has_holes=lambda k:k=='tents_h_dmg' or _h(k)
def posts_of(m):
    """The upright poles: [(x, y, radius, top)]."""
    o=[]; RP={r[4] for r in m.ropes}|{r[5] for r in m.ropes}|set(m.storei)
    for i,(P,U,T,k) in enumerate(m.parts):
        if i in RP or k!='tents_h' or where('h',U) not in ('P','Q') or np.ptp(P[:,2])<1.2 or np.ptp(P[:,:2],axis=0).max()>.8: continue
        c=P[P[:,2]<P[:,2].min()+.1][:,:2].mean(0)
        if not any(np.hypot(*(c-q[:2]))<.3 for q in o): o.append((*c,.10,P[:,2].max()))
    return o
# the corner whose pole breaks: number of the corner in m.box, its ropes
PLAN=dict(a=(('AL','AR','Ag'),0,('left front corner, side','left front corner, front')),b=(('BL','BR','BB'),7,('left back corner, side','left back corner, back')),c=(('CA','CB','Cg'),None,('awning, left post, front',)))
def house_d(k,pieces=False):
    KEY[0]=k; m0=HOUSES[k](); m=HOUSES[k](); m.inner=[]; TOPH[0]=np.concatenate([P for P,_ in m0.roofs])[:,2].max(); regs,cor,loose=PLAN[k]; ps=posts_of(m0); R={r[0]:r for r in m0.ropes}
    c=np.asarray(m0.box[cor]) if cor is not None else R[loose[0]][1][:2]; x,y,_,top_=min(ps,key=lambda q:np.hypot(q[0]-c[0],q[1]-c[1])); at=lambda q:surface(m0,'h',q)
    S=[]
    for q in regs: f,W,H=at(q); u,v=HOLES['h'][q][0][:2]; p,_,_=f(np.array([u*W,v*H])); S.append((p[0],p[1],.26,.95))
    d=np.array([x,y])/max(np.hypot(x,y),1e-6); e=np.array([x,y])-d*.0
    hurt(m,'h',falls=[(x,y,.26,1.25)],sinks=S,gone_poles=[(x,y)],loose=list(loose),lying=[((x,y,-.02),(x+.03,y-.03,top_*.42),.095)],extra=[])
    if not pieces: return m
    L=[]
    for n,q in enumerate(regs):
        g=HOLES['h'][q][0]; L.append(patch(m0,m,'h',q,*g[:2],pieces=3,turn=n)+[rafter(m0,'h',q,*g[:2],*((1.0,.075,.14,.22) if q[1]=='g' else (1.7,.075,.12,.12)))])
    i=0 if k!='b' else int(np.argmin([np.hypot(s[0]-x,s[1]-y) for s in S])); L[i].append(bar('h',(x+.03,y-.03,top_*.45),(x+.02,y-.02,top_*.74),.095,'Q')); return finish(m,m0,'h',L)
exec(lift(SRC+chr(10)+'@@','def whole(m)','if __name__'))
if __name__=='__main__':
    if A_[0]=='paint': burn('h'); a=np.asarray(Image.open(HOME+'/tents_h_dmg.png')).astype(float); al=a[...,3:]/255; Image.fromarray((a[...,:3]*al+np.array([90,20,90])*(1-al)).astype(np.uint8)).resize((1024,1024),Image.LANCZOS).save(HOME+'/z_dmg_big.png')
    if A_[0]=='inner':
        b=A_[1]; f=f'{HOME}/damage_h_{b}.json'
        if os.path.exists(f): os.remove(f)
        m=house_d(b); see={}; src=open(SRC_+'/back10.py',encoding='utf-8').read(); exec(lift(src,'def idmap','ex={r[4]'))
        for az in range(-180,180,20):
            q=idmap(m,az,47); ids,c=np.unique(q[q>0],return_counts=True)
            for n,k in zip(ids-1,c):
                if m.src[n][1] in ('cloth','trim'): see[m.src[n][0]]=max(see.get(m.src[n][0],0),int(k))
        J=[i for i,k in see.items() if k>(25 if next(kd for q,kd in m.src if q==i)=='cloth' else 70)]; json.dump({'h':J},open(f,'w')); print(b,'cloths that need their other side:',len(J))
    if A_[0]=='tris':
        for k in 'abc': m=house_d(k,True); print(k,'body',m.tris,'pieces',{q:len(p[2]) for q,p in m.debris.items()},'impact',[p.round(1).tolist() for p in m.impact])
