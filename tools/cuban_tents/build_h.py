# SPDX-License-Identifier: GPL-3.0-or-later
"""build_h.py [abc]: puts the three tent houses in <work>/houses/pack, laid out as the game's folder: one building, whose anim file picks A, B or C with the game's own Variation logic."""
import sys; what=sys.argv[1] if len(sys.argv)>1 else 'abc'; sys.argv=['x']
from stage_h import *; import gr2out as G; from aoe3game import ddt,collision
from build11 import softer,HAM; from consteps import con_steps
PK=HOME+'/pack'; REL='War of the Triple Alliance\\Buildingsets\\Cuban\\'; N_='cuban_tent_house'; ART=REL+N_+'\\'; TV=(1-59.5/512,1-41.5/512); HX=5.1
HP=dict(a=5.7,b=7.4,c=5.9)
BOX=dict(a=[(-2.2,2.3,-2.3,2.5,0,2.1),(-1.1,1.2,-2.3,2.5,2.1,3.9)],b=[(-1.7,2.5,-1.6,2.7,0,2.0),(-.8,1.4,-.7,1.8,2.0,4.6),(-1.6,.2,-2.6,-1.0,0,2.6)],c=[(-2.6,2.4,-.5,2.8,0,2.3),(-2.6,2.4,.5,2.0,2.3,4.0),(-.8,2.5,-2.3,-.5,1.9,2.6)])
def put(rel,data): p=PK+'/'+rel.replace('\\','/'); os.makedirs(os.path.dirname(p),exist_ok=True); open(p,'wb').write(data); return len(data)
def small(parts):
    """The trim takes its own little picture, whose alpha is the player's colour."""
    o=[]
    for P,U,T,k in parts:
        if k.startswith('tents_h') and U[:,1].min()>=TV[0]-1e-3 and U[:,1].max()<=TV[1]+1e-3 and U[:,0].max()<.4985: U=np.c_[U[:,0]*512/252-2/252,(U[:,1]-TV[0])/(TV[1]-TV[0])]; k='trim'
        o.append((P,U,T,k))
    return o
class D(dict):
    def __missing__(self,k): assert k.startswith('buildings\\') and copy.art.exists(k),k; return (k[:-4],False)
tex=D({'tents_h':(ART+N_,True),'tents_h_dmg':(ART+N_+'_damaged',True),'trim':(REL+'cuban_tent_stable\\cuban_tent_trim',True,'player')})
def one(b):
    n=f'{N_}_{b}'; A='art/'+ART; hp=('bone_hitpointbar',(0,-.3,HP[b])); R=[]; ref='cache/gr2/west_shelter_age2'
    m=HOUSES[b](); d,st=G.model(n,[(n,(0,0,0)),hp],[(n,n,small(m.parts))],tex); R.append(('finished',put(A+n+'.gr2',d),st)); put(A+n+'.gr2.precomp',G.tags(ref+'_damaged.gr2.precomp',{'HITPOINTBAR':[hp[1]]}))
    for i in (3,):
        q=con(b,i); H={k:[(-x*.80/G.UPM,-y*.80/G.UPM,0) for x,y in L] for k,L in HAM.items()}; bn=[(f'bone_{k.lower()}_{j+1:02d}',p) for k,L in H.items() for j,p in enumerate(L)]
        d,st=G.model(f'{n}_con',[(f'{n}_con',(0,0,0)),hp]+bn,[(f'{n}_con',f'{n}_con',small(q.parts))],tex); R.append(('con',put(A+f'{n}_con.gr2',d),st)); put(A+f'{n}_con.gr2.precomp',G.tags(ref+'_con1.gr2.precomp',{'HITPOINTBAR':[hp[1]],**H}))
    q=house_d(b,True); imp=[(f'boneimpact{i+1:02d}',p) for i,p in enumerate(q.impact)]; dc={k:(p[0].min(0)+p[0].max(0))/2 for k,p in q.debris.items()}
    d,st=G.model(n+'_damaged',[(n,(0,0,0)),hp]+imp+[(f'bone_debris_{k}',c) for k,c in dc.items()],[(n,n,small(q.parts))]+[(f'debris_{k}',f'bone_debris_{k}',[p]) for k,p in q.debris.items()],tex); R.append(('damaged',put(A+n+'_damaged.gr2',d),(st[n],sum(v[1] for k,v in st.items() if k!=n)))); put(A+n+'_damaged.gr2.precomp',G.tags(ref+'_damaged.gr2.precomp',{'HITPOINTBAR':[hp[1]],'IMPACT':[p for _,p in imp]}))
    x=['<damagetemplate>',f'\t<model name="\\{ART}{n}_damaged">']
    for i,(bn,_) in enumerate(imp):
        x.append(f'\t\t<impactpoint name="{bn}" bone="{bn}" impacttype="wood" mode="linked" motionstopfadetime="2.0" motionstopfadedelay="8.0" splasheffect="watersplash_med">')
        x+=[f'\t\t\t<part mesh="debris_{k}" bone="bone_debris_{k}" halfextents="0.25, 0.4, 0.7" effect="effects\\{"splinter_streamer" if len(p[2])<12 else "streamer"}.xml"/>' for k,p in q.debris.items() if k[0]==str(i+1)]+['\t\t</impactpoint>']
    put(A+n+'.dmg','\r\n'.join(x+['\t</model>','</damagetemplate>','']).encode())
    o,B_,tr,times,DUR,_=death(b); q_=[]
    for mn,L in o:                                     # no mesh with more bones than the game's own units have
        L=sorted(L,key=lambda p:int(p[1].max())) if mn=='poles' else L; part=[]; seen=set()
        for p in L:
            e=set(np.unique(p[1][p[2]>0]))
            if len(seen|e)>20: q_.append((mn,part)); part=[]; seen=set()
            part.append(p); seen|=e
        q_.append((mn,part))
    c_={}; o=[]
    for mn,L in q_: c_[mn]=c_.get(mn,0)+1; o.append((mn if c_[mn]==1 else f'{mn}{c_[mn]}',L))
    d,st=G.model(n+'_deathmodel',B_+[hp],[(mn,None,[(small([p])[0],bi,w) for p,bi,w in L]) for mn,L in o],tex); R.append(('death',put(A+n+'_deathmodel.gr2',d),st)); put(A+n+'_deathanim.gr2',G.clip(n+'_deathanim',B_+[hp],tr,times,DUR)); put(A+n+'_deathanim.gr2.precomp',G.tags(ref+'_deathanim.gr2.precomp',{'HITPOINTBAR':[hp[1]]},DUR,len(times)))
    R.append(('ground',put(A+n+'_ground.ddt',ddt.write_dxt(softer(np.asarray(Image.open(f'{HOME}/ground_{b}.png').convert('RGBA'))),ddt.DXT3,refine=True)))); put(f'data/physics/{n}.shp',collision.shape_xml(BOX[b],G.UPM).encode())
    for r in R: print(b,*r)
    return q
def anim(D_):
    f=2*G.UPM*HX; I=lambda t,s:'\n'.join('\t'*t+l for l in s.split('\n'))+'\n'
    dec=lambda n:f'<decal>\n\t<effecttype>default</effecttype>\n\t<texture>{ART}{n}_ground</texture>\n\t<selectedtexture>{ART}{N_}_selection</selectedtexture>\n\t<width>{f:.2f}</width>\n\t<height>{f:.2f}</height>\n</decal>'
    x='<?xml version="1.0" encoding="utf-8"?>\n\n<animfile>\n'+''.join(f'\t<definebone>bone_debris_{k}</definebone>\n' for k in sorted({k for q in D_.values() for k in q.debris}))
    SM=(('base smoke','smoke base','collapsesmoke01'),('collapse_smoke','collapse_smoke','collapse_smoke_a'))
    x+=con_steps('2x2',{b+'_':f'{ART}{N_}_{b}_con' for b in 'abc'},lambda p:f'{ART}{N_}_{p}ground',(f,f),f'{ART}{N_}_selection')
    for b in 'abc':
        n=f'{N_}_{b}'
        s=f'<submodel>\n\ttent_{b}\n'
        for a,c,p in SM: s+=I(1,f'<attachment>\n\t{a}\n\t<component>\n\t\t{c}\n\t\t<assetreference type="ParticleSystem">\n\t\t\t<file>effects\\smoke\\{p}.particle</file>\n\t\t</assetreference>\n\t</component>\n\t<anim>\n\t\tIdle\n\t\t<component>{c}</component>\n\t</anim>\n</attachment>')
        rf=lambda e:f'<assetreference type="GrannyModel" shape="{n}">\n\t<file>{ART}{n}{e}</file>\n</assetreference>'
        s+=I(1,'<component>\n\ttent\n\t<logic type="Destruction">\n\t\t<p1>\n'+I(3,rf('_damaged'))+'\t\t</p1>\n\t\t<p99>\n'+I(3,rf(''))+'\t\t</p99>\n\t</logic>\n'+I(1,dec(n))+'</component>')
        s+=I(1,f'<component>\n\tdeath\n\t<assetreference type="GrannyModel">\n\t\t<file>{ART}{n}_deathmodel</file>\n\t</assetreference>\n'+I(1,dec(n))+'</component>')
        sim=I(1,f'<simskeleton>\n\t<model>{ART}{n}_damaged</model>\n\t<damagetemplate>{ART}{n}.dmg</damagetemplate>\n</simskeleton>')
        s+=I(1,'<anim>\n\tIdle\n\t<component>tent</component>\n'+sim+'</anim>'); s+=I(1,'<anim>\n\tHeal\n\t<assetreference type="GrannyAnim">\n\t\t<file>animation_library\\shared\\human_pickup_a</file>\n\t</assetreference>\n\t<component>tent</component>\n'+sim+'</anim>')
        s+=I(1,f'<anim>\n\tDeath\n\t<assetreference type="GrannyAnim">\n\t\t<file>{ART}{n}_deathanim</file>\n\t</assetreference>\n\t<component>death</component>\n'+''.join(f'\t<attach a="{a}" frombone="ATTACHPOINT" tobone="ATTACHPOINT" syncanims="0"/>\n' for a,_,_ in SM)+'</anim>')
        x+=I(1,s+'</submodel>')
    var=lambda t,g:'<logic type="Variation">\n'+''.join(f'\t<data>\n\t\t<submodelref ref="{g(b)}"/>\n\t</data>\n' for b in 'abc')+'</logic>'
    x+=I(1,'<component>\n\thouse\n\t<logic type="BuildingCompletion">\n'+''.join(f'\t\t<p{p}>\n'+I(3,g if isinstance(g,str) else var(0,g))+f'\t\t</p{p}>\n' for p,g in ((0,'<submodelref ref="stage1"/>'),(33,'<submodelref ref="stage2"/>'),(66,lambda b:b+'_con'),(100,lambda b:'tent_'+b)))+'\t</logic>\n</component>')
    x+='</animfile>\n'; return '\n'.join(l for l in x.split('\n') if l.strip() or l=='').replace('\n\n\n','\n')
if __name__=='__main__':
    D_={b:one(b) for b in what}
    for s,nm in (('tents_h.png',N_),('tents_h_dmg.png',N_+'_damaged')): print(nm,put('art/'+ART+nm+'.ddt',ddt.write_dxt(np.asarray(Image.open(HOME+'/'+s).convert('RGBA')),ddt.DXT3,refine=True)))
    import xml.etree.ElementTree as ET; t=anim(D_); ET.fromstring(t.split('?>',1)[1]); put('art/'+REL+N_+'.xml',t.replace('\n','\r\n').encode())
