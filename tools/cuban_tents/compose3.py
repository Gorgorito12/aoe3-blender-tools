# SPDX-License-Identifier: GPL-3.0-or-later
"""compose3.py: four Cuban barracks, all of them army tents: a tall main block at the back, two low L-shaped ones, a fire in the court."""
import compose as K, compose2 as K2
from compose2 import *
def wing(m,s,cx,cy,g,w,e,r,yb,n=2):
    """One ridge tent in an L: from the main block (yb) to the front, and from the corner to the gate (x = g), with its hip and its valley."""
    o=w+.35; lo=e-.28
    def M(L): L=[(s*x,y,z) for x,y,z in L]; return L if s>0 else L[::-1]
    ym=(cy+yb)/2
    roof(m,M([(cx,cy,r),(cx,ym,r-.12),(cx,yb,r)]),M([(cx+o,cy-o,lo),(cx+o,ym,lo-.05),(cx+o,yb,lo)]))
    roof(m,M([(cx,yb,r),(cx,ym,r-.12),(cx,cy,r)]),M([(cx-o,yb,lo),(cx-o,ym,lo-.05),(cx-o,cy+o,lo)]))
    roof(m,M([(g-.3,cy,r),(cx,cy,r)]),M([(g-.3,cy-o,lo),(cx+o,cy-o,lo)])); roof(m,M([(cx,cy,r),(g-.3,cy,r)]),M([(cx-o,cy+o,lo),(g-.3,cy+o,lo)]))
    def W(a,b,n=1): a,b=(s*a[0],a[1],0),(s*b[0],b[1],0); wall(m,*((a,b) if s>0 else (b,a)),e,n=n)
    W((cx+w,cy-w),(cx+w,yb),n); W((g,cy-w),(cx+w,cy-w)); W((cx-w,yb),(cx-w,cy+w)); W((cx-w,cy+w),(g,cy+w))
    gable(m,(s*g,cy,0),(-s,0,0),w,e,r,door=True)
    for x,y in ((cx+w,cy-w),(g,cy-w),(g,cy+w),(cx-w,cy+w)): post(m,s*(x+.04*(1 if x>cx else -1)),y,e-.1,.1)
    stay(m,(s*(cx+o),cy-o,lo),(s*(cx+o+.8),cy-o-.8,0))
def ridge(m,X0,X1,Y0,Y1,E,R,ends=(True,True),front=((0,1),),poles=True,bays=2):
    """A ridge tent along x. front: the parts of its front wall that are cloth, as fractions of its length."""
    Y=(Y0+Y1)/2; n=bays*2; a,b=(X0-.35 if ends[0] else X0),(X1+.35 if ends[1] else X1); xs=[a+(b-a)*i/n for i in range(n+1)]; sg=[-.15 if i%2 else -.03 for i in range(n+1)]; sg[0]=sg[-1]=0
    roof(m,[(x,Y,R+q) for x,q in zip(xs,sg)],[(x,Y0-OV,E-.35+q*.35) for x,q in zip(xs,sg)]); roof(m,[(x,Y,R+q) for x,q in zip(xs[::-1],sg)],[(x,Y1+OV,E-.35+q*.35) for x,q in zip(xs[::-1],sg)])
    for u,v in front: wall(m,(X0+(X1-X0)*u,Y0,0),(X0+(X1-X0)*v,Y0,0),E)
    wall(m,(X1,Y1,0),(X0,Y1,0),E)
    for k,x,d in ((0,X0,-1),(1,X1,1)):
        if not ends[k]: continue
        gable(m,(x,Y,0),(d,0,0),(Y1-Y0)/2,E,R)
        if poles: pole(m,(x-d*.1,Y,R-.42),(x+d*.85,Y,R-.42),.13)
        for y in (Y0-.05,Y1+.05): post(m,x+d*.05,y,E-.1)
def flaps(m,y,D,h):
    for s in (-1,1):
        P=np.array([(s*D,y-.05,0),(s*D*.5,y-.45,.05),(s*D*.18,y-.08,h),(s*D,y-.05,h)]); V=[(0,.49),(.16,.49),(.28,.05),(0,.29)]; w=(0,1,2,3) if s<0 else (1,0,3,2); quad(m,P[list(w)],[V[i] for i in w],'canvas','inside')
def porch(m,y0,g,w,e,r):
    """The way in: a little roof with its own ridge, that ends in the main wall under the eave, on two posts."""
    o=w+.38; roof(m,[(0,y0,r),(0,g-.25,r)],[(-o,y0,e-.25),(-o,g-.25,e-.25)]); roof(m,[(0,g-.25,r),(0,y0,r)],[(o,g-.25,e-.25),(o,y0,e-.25)])
    P=np.array([(-w,g,e),(w,g,e),(0,g,r-.05)]); U=np.array([(.0,.71),(.61,.71),(.30,1.)]); m.parts.append((P,U,np.array([(0,1,2)]),'canvas')); m.parts.append((P.copy(),U,np.array([(0,2,1)]),'inside'))
    for s in (-1,1): post(m,s*w,g,e-.12,.12)
def court(m,fx=.1,fy=-3.3,y=.45,bx=2.5):
    n0=len(m.parts); fire(m,fx,fy,.95); m.parts[n0:n0+7]=[(*p[:3],'stone') for p in m.parts[n0:n0+7]]
    for i,x in ((88,-bx),(89,-bx-.25),(44,bx),(45,bx+.25)): m.add(piece(BAR,i),(x,y,0),scale=.85)
