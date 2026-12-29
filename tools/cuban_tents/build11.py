# SPDX-License-Identifier: GPL-3.0-or-later
"""build11.py: writes the files of the stable and the barracks in <work>/pack, laid out as the game's folder."""
import sys; what=sys.argv[1] if len(sys.argv)>1 else 'sb'; sys.argv=['x']
from stages11 import *; import gr2out as G; from aoe3game import ddt,collision; import decal7 as DC
PK=HERE+'/pack'; REL='War of the Triple Alliance\\Buildingsets\\Cuban\\'; NAME={'s':'cuban_tent_stable','b':'cuban_tent_barracks'}; ART=lambda b:REL+NAME[b]+'\\'
def put(rel,data): p=PK+'/'+rel.replace('\\','/'); os.makedirs(os.path.dirname(p),exist_ok=True); open(p,'wb').write(data); return len(data)
SMALL=('wood','iron','canvas','stone'); CELL={'wood':(0,0),'iron':(64,0),'canvas':(0,64),'stone':(64,64)}
def small(parts):
    """The four little pictures of the campfire share one of 128 x 128."""
    o=[]
    for P,U,T,k in parts:
        if k.startswith('tents1') and U[:,1].min()>=TV[k[8]][0]-1e-3 and U[:,1].max()<=TV[k[8]][1]+1e-3 and U[:,0].max()<.4962: v0,v1=TV[k[8]]; U=np.c_[U[:,0]*512/252-2/252,(U[:,1]-v0)/(v1-v0)]; k='trim'
        if k in SMALL:
            U=U-np.floor(U.min(0)+1e-6); U=U/np.maximum(1,U.max(0)); 
            if k=='canvas': U=(U-U.min(0))/np.maximum(np.ptp(U,axis=0),1e-6)
            x,y=CELL[k]; U=np.c_[(x+1.5+U[:,0]*61)/128,1-(y+1.5+(1-U[:,1])*61)/128]; k='fire'
        o.append((P,U,T,k))
    return o
TV={'s':(.15332031,.18457031),'b':(.72558594,.75683594)}; TROW={'s':417,'b':124}      # where the trim is in our two pictures
def trim_picture():
    """The trim in the player's colour, as on the game's tents: its folds in grey, alpha 0 (the picture's own cut-out edge is left out: one alpha cannot be both)."""
    a=np.asarray(Image.open('tents10_s.png'))[TROW['s']:TROW['s']+9,2:254,:3].astype(float).mean(2); a=np.asarray(Image.fromarray(a.astype('f4')).resize((256,32),Image.BICUBIC)); a=np.clip(128+(a-a.mean())*1.1,70,190); a[-4:]*=.86
    O=np.zeros((32,256,4),np.uint8); O[...,:3]=a[...,None]*[1.03,1,.96]; return O
def softer(a):
    """The straw of the yard: under the game's sun it burnt out to yellow."""
    c=a[...,:3].astype(float); g=c.mean(2,keepdims=True); k=np.clip((g-70)/90,0,1); c=g+(c-g)*(1-.30*k); c*=1-.30*k; o=a.copy(); o[...,:3]=np.clip(c,0,255); return o
def fire_picture():
    O=np.zeros((128,128,4),np.uint8); O[...,3]=255
    for k,(x,y) in CELL.items():
        a=np.asarray(DR.tex(k))
        if k=='canvas': h,w=a.shape[:2]; a=a[int((1-.80)*h):int((1-.58)*h),int(.96*w):int(.98*w)]
        O[y:y+64,x:x+64,:3]=np.asarray(Image.fromarray(a[...,:3].astype(np.uint8)).resize((64,64),Image.BICUBIC))
    return O
def tex(b):
    d={f'tents10_{b}':(ART(b)+NAME[b],True),f'tents11_{b}_dmg':(ART(b)+NAME[b]+'_damaged',True),'trim':(REL+NAME['s']+'\\cuban_tent_trim',True,'player'),'fire':(REL+NAME['b']+'\\cuban_campfire',False)}
    class D(dict):
        def __missing__(self,k): assert k.startswith('buildings\\') and copy.art.exists(k),k; return (k[:-4],False)
    return D(d)
HAM={'CONSTRUCTION_HAMMER':[(-3.97,1.03),(3.94,.59),(1.38,3.91),(3.95,-3.19)],'CONSTRUCTION_LIFTING':[(-3.51,4.02)],'CONSTRUCTION_SAW':[(-3.98,-1.41)],'CONSTRUCTION_STAKING':[(-.93,-3.95),(-.37,3.99)]}; SC={'s':(.98,1.40),'b':(1.14,1.18)}      # where the builders stand, as the shelter has them, moved out to our walls
BOX={'s':[(-4.9,4.9,2.2,7.8,0,5.0),(-4.9,4.9,3.5,6.5,5.0,7.6),(-1.6,4.6,-9.0,2.2,0,3.2),(.8,3.8,-9.0,2.2,3.2,4.2),(-5.5,-1.6,-9.0,-5.9,0,1.4),(-5.2,-2.0,-6.2,-4.6,0,1.0)],'b':[(-6.2,6.2,.6,6.6,0,5.0),(-6.2,6.2,2.0,5.2,5.0,8.6),(-2.6,2.6,-1.0,.6,3.2,6.4),(-6.3,-3.5,-7.15,.6,0,2.8),(3.5,6.3,-7.15,.6,0,2.8),(-3.5,-2.7,-7.15,-4.35,0,2.8),(2.7,3.5,-7.15,-4.35,0,2.8),(-5.6,-4.2,-7.0,.6,2.8,3.8),(4.2,5.6,-7.0,.6,2.8,3.8)]}
TOP={'s':11.2,'b':12.6}                       # the health bar, in our units
def one(b):
    n=NAME[b]; A='art/'+ART(b); t=tex(b); S=b=='s'; hp=('bone_hitpointbar',(0,-.5,TOP[b])); R=[]
    m=(T10.stable10 if S else T10.barracks10)(); fl=('bone_flag_civ',m.flag)
    d,st=G.model(n,[(n,(0,0,0)),hp,fl],[(n,n,small(m.parts))],t); R.append((n,put(A+n+'.gr2',d),st)); put(A+n+'.gr2.precomp',G.tags('cache/gr2/west_shelter_age2_damaged.gr2.precomp',{'HITPOINTBAR':[hp[1]],'FLAG_CIV':[m.flag]}))
    for i in (3,):
        q=con(b,i); sx,sy=SC[b]; H={k:[(-x*sx/G.UPM,-y*sy/G.UPM+(-.5 if S else -.4),0) for x,y in L] for k,L in HAM.items()}; bn=[(f'bone_{k.lower()}_{j+1:02d}',p) for k,L in H.items() for j,p in enumerate(L)]
        d,st=G.model(f'{n}_con',[(f'{n}_con',(0,0,0)),hp]+bn,[(f'{n}_con',f'{n}_con',small(q.parts))],t); R.append(('con',put(A+f'{n}_con.gr2',d),st)); put(A+f'{n}_con.gr2.precomp',G.tags('cache/gr2/west_shelter_age2_con1.gr2.precomp',{'HITPOINTBAR':[hp[1]],**H}))
    q=(D11.stable_d if S else D11.barracks_d)(True); imp=[(f'boneimpact{i+1:02d}',p) for i,p in enumerate(q.impact)]; dc={k:(p[0].min(0)+p[0].max(0))/2 for k,p in q.debris.items()}
    d,st=G.model(n+'_damaged',[(n,(0,0,0)),hp,fl]+imp+[(f'bone_debris_{k}',c) for k,c in dc.items()],[(n,n,small(q.parts))]+[(f'debris_{k}',f'bone_debris_{k}',[p]) for k,p in q.debris.items()],t); R.append(('damaged',put(A+n+'_damaged.gr2',d),(st[n],sum(v[1] for k,v in st.items() if k!=n)))); put(A+n+'_damaged.gr2.precomp',G.tags('cache/gr2/west_shelter_age2_damaged.gr2.precomp',{'HITPOINTBAR':[hp[1]],'FLAG_CIV':[m.flag],'IMPACT':[p for _,p in imp]}))
    x=['<damagetemplate>',f'\t<model name="\\{ART(b)}{n}_damaged">']
    for i,(bn,_) in enumerate(imp):
        x.append(f'\t\t<impactpoint name="{bn}" bone="{bn}" impacttype="wood" mode="linked" motionstopfadetime="2.0" motionstopfadedelay="8.0" splasheffect="watersplash_med">')
        for k,p in q.debris.items():
            if k[0]==str(i+1): x.append(f'\t\t\t<part mesh="debris_{k}" bone="bone_debris_{k}" halfextents="0.25, 0.5, 1.0" effect="effects\\{"splinter_streamer" if len(p[2])<12 else "streamer"}.xml"/>')
        x.append('\t\t</impactpoint>')
    put(A+n+'.dmg','\r\n'.join(x+['\t</model>','</damagetemplate>','']).encode())
    o,B_,tr,times,D,m2=death(b); s={'tents10_'+b:t[f'tents10_{b}']}
    q_=[]                                             # no mesh with more bones than the game's own units have (30)
    for mn,L in o:
        L=sorted(L,key=lambda p:int(p[1].max())) if mn=='poles' else L; part=[]; seen=set()
        for p in L:
            e=set(np.unique(p[1][p[2]>0]))
            if len(seen|e)>20: q_.append((mn,part)); part=[]; seen=set()
            part.append(p); seen|=e
        q_.append((mn,part))
    c_={}; o=[]
    for mn,L in q_: c_[mn]=c_.get(mn,0)+1; o.append((mn if c_[mn]==1 else f'{mn}{c_[mn]}',L))
    MS=[(mn,None,[((*small([p])[0],),bi,w) for p,bi,w in L]) for mn,L in o]; d,st=G.model(n+'_deathmodel',B_+[hp],MS,t); R.append(('death',put(A+n+'_deathmodel.gr2',d),st)); put(A+n+'_deathanim.gr2',G.clip(n+'_deathanim',B_+[hp],tr,times,D)); ff=np.array([np.array(m2.flag)+d for d,_ in tr['bone_flag_civ']])
    put(A+n+'_deathanim.gr2.precomp',G.tags('cache/gr2/west_shelter_age2_deathanim.gr2.precomp',{'HITPOINTBAR':[hp[1]],'FLAG_CIV':[ff]},D,len(times)))
    for src,nm in ((f'tents10_{b}.png',n),(f'tents11_{b}_dmg.png',n+'_damaged'),('stable_ground10.png' if S else 'barracks_ground9.png',n+'_ground')): R.append((nm+'.ddt',put(A+nm+'.ddt',ddt.write_dxt(softer(np.asarray(Image.open(src).convert('RGBA'))) if src.startswith('stable_ground') else np.asarray(Image.open(src).convert('RGBA')),ddt.DXT3,refine=True))))
    if S: R.append(('trim',put('art/'+REL+n+'\\cuban_tent_trim.ddt',ddt.write_dxt(trim_picture(),ddt.DXT3,refine=True))))
    if not S: R.append(('campfire',put('art/'+REL+n+'\\cuban_campfire.ddt',ddt.write_dxt(fire_picture(),ddt.DXT3,refine=True))))
    put(f'data/physics/{n}.shp',collision.shape_xml(BOX[b],G.UPM).encode()); put('art/'+REL+n+'.xml',anim(b,q).replace('\n','\r\n').encode())
    for r in R: print(b,*r)
from consteps import con_steps
def anim(b,q):
    n=NAME[b]; A=ART(b); g=DC.STABLE if b=='s' else DC.BARRACKS; f=2*G.UPM
    dec=lambda t:''.join(f'{t}{l}\n' for l in ('<decal>','\t<effecttype>default</effecttype>',f'\t<texture>{A}{n}_ground</texture>','\t<selectedtexture>shadows_selections\\selection_square_128x128</selectedtexture>',f'\t<width>{g["hx"]*f:.2f}</width>',f'\t<height>{g["hy"]*f:.2f}</height>',f'\t<xoffset>{-g["cx"]*G.UPM:.2f}</xoffset>',f'\t<zoffset>{-g["cy"]*G.UPM:.2f}</zoffset>','</decal>'))
    x='<?xml version="1.0" encoding="utf-8"?>\n\n<animfile>\n'+''.join(f'\t<definebone>{k}</definebone>\n' for k in ['bone_flag_civ']+[f'bone_debris_{k}' for k in q.debris])
    x+=con_steps('3x5' if b=='s' else '4x4',{'':f'{A}{n}_con'},lambda p:f'{A}{n}_ground',(g['hx']*f,g['hy']*f,-g['cx']*G.UPM,-g['cy']*G.UPM),'shadows_selections\\selection_square_128x128')
    x+='\t<submodel>\n\t\tfinished\n'; SM=(('base smoke','smoke base','collapsesmoke01'),('base smoke2','smoke wave','collapse_smoke_wave'),('base smoke3','smoke wave center','collapse_smoke_wave02'),('collapse_smoke','collapse_smoke','collapse_smoke_a'))
    for a,c,p in SM: x+=f'\t\t<attachment>\n\t\t\t{a}\n\t\t\t<component>\n\t\t\t\t{c}\n\t\t\t\t<assetreference type="ParticleSystem">\n\t\t\t\t\t<file>effects\\smoke\\{p}.particle</file>\n\t\t\t\t</assetreference>\n\t\t\t</component>\n\t\t\t<anim>\n\t\t\t\tIdle\n\t\t\t\t<component>{c}</component>\n\t\t\t</anim>\n\t\t</attachment>\n'
    ref=lambda t,s:f'{t}<assetreference type="GrannyModel" shape="{n}">\n{t}\t<file>{A}{n}{s}</file>\n{t}</assetreference>\n'
    x+='\t\t<component>\n\t\t\ttent\n\t\t\t<logic type="Destruction">\n\t\t\t\t<p1>\n'+ref('\t'*5,'_damaged')+'\t\t\t\t</p1>\n\t\t\t\t<p99>\n'+ref('\t'*5,'')+'\t\t\t\t</p99>\n\t\t\t</logic>\n'+dec('\t\t\t')+'\t\t</component>\n'
    x+=f'\t\t<component>\n\t\t\tdeath\n\t\t\t<assetreference type="GrannyModel">\n\t\t\t\t<file>{A}{n}_deathmodel</file>\n\t\t\t</assetreference>\n{dec(chr(9)*3)}\t\t</component>\n'
    sim=f'\t\t\t<simskeleton>\n\t\t\t\t<model>{A}{n}_damaged</model>\n\t\t\t\t<damagetemplate>{A}{n}.dmg</damagetemplate>\n\t\t\t</simskeleton>\n'
    x+=f'\t\t<anim>\n\t\t\tIdle\n\t\t\t<component>tent</component>\n{sim}\t\t</anim>\n\t\t<anim>\n\t\t\tHeal\n\t\t\t<assetreference type="GrannyAnim">\n\t\t\t\t<file>animation_library\\shared\\human_pickup_a</file>\n\t\t\t</assetreference>\n\t\t\t<component>tent</component>\n{sim}\t\t</anim>\n'
    x+=f'\t\t<anim>\n\t\t\tDeath\n\t\t\t<assetreference type="GrannyAnim">\n\t\t\t\t<file>{A}{n}_deathanim</file>\n\t\t\t</assetreference>\n\t\t\t<component>death</component>\n'+''.join(f'\t\t\t<attach a="{a}" frombone="ATTACHPOINT" tobone="ATTACHPOINT" syncanims="0"/>\n' for a,_,_ in SM)+'\t\t</anim>\n\t</submodel>\n'
    x+='\t<component>\n\t\tbuilding\n\t\t<logic type="BuildingCompletion">\n'+''.join(f'\t\t\t<p{p}>\n\t\t\t\t<submodelref ref="{r}"/>\n\t\t\t</p{p}>\n' for p,r in ((0,'stage1'),(33,'stage2'),(66,'con'),(100,'finished')))+'\t\t</logic>\n\t</component>\n</animfile>\n'; return x
if __name__=='__main__':
    for b in what: one(b)
