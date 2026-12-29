# SPDX-License-Identifier: GPL-3.0-or-later
"""compose4.py: ten Cuban barracks of canvas. Each one: a tall main block at the back, two low L-shaped ones, a fire in the court.
What joins what: a low roof ends on the wall of a higher block, under its eave, or meets its neighbour in a valley or a hip."""
import compose as K, compose2 as K2, compose3 as K3
from compose3 import *
Z=np.array([0,0,1.0])
def valance(m,a,b):
    a,b=np.array(a,float),np.array(b,float); d=b-a; d[2]=0; d/=np.linalg.norm(d); h=np.array([d[1],-d[0],0])*.02; quad(m,(a-.42*Z+h,b-.42*Z+h,b+h,a+h),((0,1),(1,1),(1,0),(0,0)),'trim','trim')
def tri(m,a,b,c,u=(.025,.605)):
    """One facet of a roof: a, b its low corners (outside on the right of a->b), c its top."""
    P=np.array([a,b,c],float); U=np.array([(u[0],1-.79),(u[1],1-.79),(sum(u)/2,1-.512)]); m.parts.append((P,U,np.array([(0,1,2)]),'canvas')); m.parts.append((P.copy(),U,np.array([(0,2,1)]),'inside')); valance(m,a,b)
def door(m,c,d,D,h,H):
    """A way in through a wall at c that looks to d: its two cloths tied back and the cloth above it."""
    c,d=np.array([*c,0],float),np.array([*d,0],float); s=np.array([-d[1],d[0],0])
    quad(m,(c-s*D+Z*h,c+s*D+Z*h,c+s*D+Z*H,c-s*D+Z*H),((.2,.87),(.42,.87),(.42,.815),(.2,.815)),'canvas','inside')
    for q in (-1,1):
        P=[c+s*q*D+d*.05,c+s*q*D*.5+d*.45+Z*.05,c+s*q*D*.18+d*.08+Z*h,c+s*q*D+d*.05+Z*h]; V=[(0,.49),(.16,.49),(.28,.05),(0,.29)]; o=(0,1,2,3) if q<0 else (1,0,3,2); quad(m,[P[i] for i in o],[V[i] for i in o],'canvas','inside')
def kitchen(m,x=.1,y=-3.2):
    """The camp's fire as in a photograph of 1898: two forked posts, a bar and the pots over it."""
    for i in range(6): a=i*math.pi/3; n0=len(m.parts); m.add(piece(BAR,1),(x+1.05*math.cos(a),y+.8*math.sin(a),0),scale=(.42,.8,.8),deg=math.degrees(a)+90); m.parts[n0]=(*m.parts[n0][:3],'stone')
    for d in (15,75,135): m.add(piece(BAR,24),(x,y,.1+d/500),scale=(.8,.26,.8),deg=d)
    for s in (-1,1): post(m,x+s*1.5,y,1.75,.08)
    pole(m,(x-1.75,y,1.68),(x+1.75,y,1.68),.07)
    for s in (-.55,.55): m.add([*piece(WST,36)[:3],'iron'],(x+s,y,.75),scale=.72); rope(m,(x+s,y,1.3),(x+s+.01,y,1.68))
def yard(m,y=.45,bx=2.45,fy=-3.2):
    kitchen(m,.1,fy)
    for i,x in ((88,-bx),(89,-bx-.25),(44,bx),(45,bx+.25)): m.add(piece(BAR,i),(x,y,0),scale=.82)
def two(m,s_): 
    for s in (-1,1): s_(s)
