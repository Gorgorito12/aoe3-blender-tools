# SPDX-License-Identifier: GPL-3.0-or-later
"""compose2.py: the Cuban stable and barracks as canvas over ONE timber frame: each roof ends on a wall or on another roof, never through it."""
import compose as K
from compose import *
WST='buildings\\stables\\west\\age_2\\west_stables_age2'
OV=.4                                   # the roof passes the wall by this much
def quad(m,p,uv,tx,two=None):
    """p: 4 corners (low a, low b, high b, high a), uv: 4 (u, v from the top); two: the surface of its other side."""
    P=np.array(p,float); U=np.array([(u,1-v) for u,v in uv]); T=np.array([(0,1,2),(0,2,3)]); m.parts.append((P,U,T,tx))
    if two: m.parts.append((P.copy(),U,T[:,::-1],two))
def roof(m,ridge,low,bay=None):
    """One slope: `ridge` and `low` are lists of points in pairs, seen from outside with low on the right hand going a->b. u follows the length."""
    ridge,low=[np.array(q,float) for q in ridge],[np.array(q,float) for q in low]; n=len(low)-1
    d=(low[-1]-low[0]); d[2]=0; d/=np.linalg.norm(d)
    along=lambda p:float((p-low[0])@d); L0=min(along(q) for q in ridge+low); L1=max(along(q) for q in ridge+low); B=max(1,round((L1-L0)/(bay or 4.4)))
    for i in range(n):
        def u(p):
            t=(along(p)-L0)/(L1-L0)*B; k=min(int((along((low[i]+low[i+1])/2)-L0)/(L1-L0)*B),B-1); t=min(max(t-k,0),1); return .025+.58*t
        a,b,c,e=low[i],low[i+1],ridge[i+1],ridge[i]
        quad(m,(a,b,c,e),((u(a),.79),(u(b),.79),(u(c),.512),(u(e),.512)),'canvas','inside')
        w=np.array([0,0,-.42]); h=np.array([d[1],-d[0],0])*.02
        quad(m,(a+w+h,b+w+h,b+h,a+h),((0,1),(1,1),(1,0),(0,0)),'trim','trim')
def wall(m,a,b,h,inside=True,n=None):
    """A canvas wall from a to b (seen from the right of a->b), one cloth each `n`."""
    a,b=np.array(a,float),np.array(b,float); L=np.linalg.norm(b-a); n=n or max(1,round(L/4.4)); up=np.array([0,0,h])
    for i in range(n):
        p,q=a+(b-a)*i/n,a+(b-a)*(i+1)/n; quad(m,(p,q,q+up,p+up),((.0,.985),(.62,.985),(.62,.815),(.0,.815)),'canvas','inside' if inside else None)
def gable(m,c,d,w,eave,ridge,door=False):
    """The end of a tent: c the middle of its foot, d the way it looks (unit), w half its width."""
    c,d=np.array(c,float),np.array(d,float); s=np.array([-d[1],d[0],0]); up=np.array([0,0,1.0])
    L,R,EL,ER,T=c-s*w,c+s*w,c-s*w+up*eave,c+s*w+up*eave,c+up*(ridge-.04)
    def tri(p,uv,tx='canvas',two='inside'):
        P=np.array(p,float); U=np.array([(u,1-v) for u,v in uv]); m.parts.append((P,U,np.array([(0,1,2)]),tx)); m.parts.append((P.copy(),U,np.array([(0,2,1)]),two))
    fl,fr,er,t,el=GABLE
    if not door:
        for q in (((L,R,ER),(fl,fr,er)),((L,ER,EL),(fl,er,el)),((EL,ER,T),(el,er,t))): tri(*q)
        return
    k=.62; h=eave*1.0; o=d*.55                                  # two cloths tied back at the posts, a way in between them
    AL,AR=c-s*w*k*.5+up*.02,c+s*w*k*.5+up*.02
    tri((L,AL-s*w*.22+o,EL),(fl,(.2,.49),el)); tri((EL,AL-s*w*.22+o,T),(el,(.2,.49),t)); tri((AR+s*w*.22+o,R,ER),((.41,.49),fr,er)); tri((AR+s*w*.22+o,ER,T),((.41,.49),er,t))
def post(m,x,y,h,r=.11,z=0): pole(m,(x,y,z),(x+.001,y,h),r)
def stay(m,a,b): 
    rope(m,a,b); b=np.array(b,float); pole(m,b+[0,0,-.05],b+[.08,.05,.45],.07)
def rail(m,a,b,h=1.45,n=2):
    a,b=np.array(a,float),np.array(b,float)
    for i in range(n): z=np.array([0,0,h*(i+1)/n-.12]); pole(m,a+z,b+z,.09)
def mast(m,x,y,h): m.add(piece(BAR,95),(x,y,0),scale=(1.3,1.3,h/12.8)); m.flag=(x,y,h-2.4)

LOG=(.006,.006,.244,.244)
def logs(m,a,b,h,z=0):
    """A low wall of logs, as the generic barracks has them, from a to b (seen from the right of a->b)."""
    a,b=np.array([*a,z],float),np.array([*b,z],float); n=max(1,round(np.linalg.norm(b-a)/3.2)); up=np.array([0,0,h]); u0,v0,u1,v1=LOG; v1=v0+(v1-v0)*min(1,h/2.2)
    for i in range(n): p,q=a+(b-a)*i/n,a+(b-a)*(i+1)/n; quad(m,(p,q,q+up,p+up),((u0,v1),(u1,v1),(u1,v0),(u0,v0)),'buildings\\barracks\\barracks_generic.ddt','inside')
GROUND=['buildings\\stables\\west_stable_2age_ground.ddt']
_t=K.tex
def tex(k):
    if k=='inside' and k not in K._img: a=_t('canvas').astype(float); a[...,:3]*=(.40,.37,.34); K._img[k]=a.astype(np.uint8)
    if k=='wood' and k not in K._img:
        a=_t('canvas')[int(.20*512):int(.42*512),int(.95*512):int(.99*512),:3].astype(float).mean(2); a=(a-a.mean())/(a.std()+1e-6); rs=np.random.RandomState(2); g=np.repeat(rs.rand(1,a.shape[1]),a.shape[0],0)*.5+a*.13+.62
        K._img[k]=np.dstack([np.clip(g*c,0,255) for c in (118,88,58)]+[np.full(a.shape,255)]).astype(np.uint8)
    if k=='ground' and k not in K._img: K._img[k]=np.asarray(_t(GROUND[0])).copy()
    if k=='iron' and k not in K._img: K._img[k]=np.full((8,8,4),(46,44,42,255),np.uint8)
    if k=='stone' and k not in K._img:
        rs=np.random.RandomState(5); g=np.asarray(Image.fromarray((rs.rand(12,12)*255).astype(np.uint8)).resize((64,64),Image.BICUBIC)).astype(float)/255*70+88; K._img[k]=np.dstack([g,g*.96,g*.88,np.full(g.shape,255)]).astype(np.uint8)
    return _t(k)
def _pole(m,a,b,r=.09,_p=K.pole):
    n=len(m.parts); _p(m,a,b,r)
    for i in range(n,len(m.parts)): P,U,T,_=m.parts[i]; m.parts[i]=(P,(U-U.min(0))/np.maximum(np.ptp(U,axis=0),1e-6)*[1,.999],T,'wood')
def _rope(m,a,b,_p=K.rope):
    n=len(m.parts); _p(m,a,b)
    for i in range(n,len(m.parts)): P,U,T,_=m.parts[i]; m.parts[i]=(P,U,T,'canvas'); 
pole=K.pole=_pole; rope=K.rope=_rope
K.OFF[0]=.73; K.tex=tex; K.CUTS=('barracks_generic','stables\\east','props','trim','west_','med_')
