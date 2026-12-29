# SPDX-License-Identifier: GPL-3.0-or-later
"""tents10.py: the two Cuban tents, fifth round: tents9's, point by point, with
 - the front end of the stable's tall block open, its two cloths drawn to the corner poles and tied (it was laced);
 - what is kept inside, seen a little through the ways in: crates, bales, barrels of the game's own props picture;
 - the inner side of the walls a camera meets through the ways in, and the poles that hold the ridge from inside.
.store = numbers of the parts of the store; .inner = of the inner walls; .uprights = of the inner poles."""
import tents8 as T8, tents9 as T9; from tents9 import *; import paint10 as P10
PT.REG['s'].update(P10.NEWREG)
for _b in 'sb': DR.TEX['tents10_'+_b]=np.asarray(Image.open(f'{HERE}/tents10_{_b}.png'))
DR.SOFT=tuple(DR.SOFT)+('tents10_s','tents10_b')
_closed,_eave=T8.closed,T9.eave; OPEN=[False]
def closed10(m,c,d,w,R,reg='GA',*a,**k):
    if reg!='GB' or not OPEN[0]: return _closed(m,c,d,w,R,reg,*a,**k)
    n=len(m.parts); q=len(T8.CELLS); _closed(m,c,d,w,R,reg,*a,**k); del m.parts[n:]; del T8.CELLS[q:]           # the same chance is spent: everything after it stays where it was
    T8.drawn(m,c,d,1,w,R,'Fr'); T8.drawn(m,c,d,-1,w,R,'Fl')
T8.closed=closed10
def eave10(m,name,p,o,k=K,z=.36):
    if OPEN[0]:
        if name=='tall, left ridge end': return          # it stood in the middle of the way in: the four ropes of the two corner poles hold this end
        if name=='tall, left front corner, side': o=(-1,-.42)
        if name=='tall, left back corner, side': o=(-1,.42)
    _eave(m,name,p,o,k,z)
T9.eave=eave10
def inside(m,a,b,h,reg,u=(0,1)):
    """The inner side of a wall, from a to b as seen from inside with a on the left; a hand's breadth in from the cloth outside."""
    a,b=np.array([*a,0],float),np.array([*b,0],float); m.parts.append((np.array([a,b,b+Z*h,a+Z*h]),np.array([UV(reg,u[0],1),UV(reg,u[1],1),UV(reg,u[1],0),UV(reg,u[0],0)])*[1,-1]+[0,1],np.array([(0,1,2),(0,2,3)]),T8.TX))
import compose as KC; W3=KC.W3
# what is kept: (model, piece, x, y, z, turn, scale). A piece on another stands on its upper face
CRATE,CRATE2,CRATE3,SMALL,SMALL2,BALE,BALE2,BALE3,CASK,KEG=(W3,5),(W3,8),(W3,55),(W3,2),(W3,53),(W3,36),(W3,38),(W3,34),(W3,24),(W3,9)
STORE={'s':[(CRATE,-2.60,6.72,0,3,1),(SMALL,-2.80,6.62,.99,14,1),(CASK,-4.02,6.93,0,20,.95),(BALE,-.80,6.75,0,-4,1),(BALE3,-.85,6.80,.81,5,1),(CRATE2,-3.58,3.04,0,-6,1),(KEG,-1.75,3.0,0,30,1)],
       'b':[(CRATE,3.95,2.45,0,-4,1),(SMALL2,3.85,2.55,.99,16,1),(CRATE2,4.45,4.25,0,7,1),(CASK,5.35,2.10,0,10,1),(BALE,-3.75,2.45,0,5,1),(BALE3,-3.80,2.45,.81,-6,1),(KEG,-2.05,2.45,0,40,1)]}
def store(m,bd,items,dy=0):
    for (k,i),x,y,z,deg,s in items: m.add(piece(k,i),(x,y+dy,z),deg=deg,scale=s)
def stable10(st=None):
    OPEN[0]=True; m=T9.stable9(); OPEN[0]=False; k='tents9_s'; n=len(m.parts); T8.begin('s'); RS_=T8.RS.get_state(); T8.RS.seed(70); X0,X1,Y0,Y1,Y=-4.9,4.9,2.2,7.8,5.0; zw=4.82
    inside(m,(X0+.02,Y1-.05),(X1-.05,Y1-.05),zw-.2,'Ic'); inside(m,(X1-.05,Y1-.05),(X1-.05,Y0+.05),zw,'Ia'); inside(m,(X1-.05,Y0+.05),(X0+.02,Y0+.05),zw-.2,'Ib'); m.inner=range(n,len(m.parts)); n=len(m.parts); plain(m,(4.52,Y0-.01),(X1,Y0-.01),2.85,ub=(.02,.10),reg='WF'); m.strip=n; n=len(m.parts)      # beside the long block the front wall did not come down to the ground: a slit of .3
    for x in (-1.9,2.35): lean(m,x,Y,.12,dx=.04)
    m.uprights=range(n,len(m.parts)); n=len(m.parts); store(m,'s',st or STORE['s']); m.storei=range(n,len(m.parts)); T8.RS.set_state(RS_); m.parts=[(P,U,T,'tents10_s' if q in ('tents9_s','tents8_s') else q) for P,U,T,q in m.parts]; return m
def barracks10(st=None):
    m=T9.barracks9(); T8.begin('b'); RS_=T8.RS.get_state(); T8.RS.seed(71); n=len(m.parts); roofs=m.roofs                        # (.roofs keeps the places of before the move of .7)
    m.inner=range(n,n)
    for x in (-3.3,3.3): lean(m,x,4.3,.13,dx=.05)
    for i in range(n,len(m.parts)): P,U,T,k=m.parts[i]; m.parts[i]=(P+[0,-.7,0],U,T,k)
    m.uprights=range(n,len(m.parts)); n=len(m.parts); store(m,'b',st or STORE['b'],-.7); m.storei=range(n,len(m.parts)); T8.RS.set_state(RS_); m.parts=[(P,U,T,'tents10_b' if q in ('tents9_b','tents8_b') else q) for P,U,T,q in m.parts]; return m
if __name__=='__main__':
    for n,f,g in (('stable',stable10,T9.stable9),('barracks',barracks10,T9.barracks9)): m=f(); print(n,g().tris,'->',m.tris,'| store',sum(len(m.parts[i][2]) for i in m.storei),'inner walls',sum(len(m.parts[i][2]) for i in m.inner),'inner poles',sum(len(m.parts[i][2]) for i in m.uprights),'ropes',len(m.ropes))
