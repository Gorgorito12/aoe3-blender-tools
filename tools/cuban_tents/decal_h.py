# SPDX-License-Identifier: GPL-3.0-or-later
"""decal_h.py: the ground of each tent house: the earth of the stable's and the barracks' grounds, trodden, with the path to the door, the small ditch
round the cloth, and a mark at each peg. 128 x 128, as today's; saves ground_a.png, ground_b.png, ground_c.png."""
from tents_h import *; import decal7 as DC; from decal7 import *
DC.N2=128; N2=128; S2=DC.S2; D=dict(hx=5.1,hy=5.1,cx=0,cy=0)
def poly_far(X,Y,P):
    """How far outside a shape given by its corners (negative inside)."""
    P=np.array(P,float); d=np.full(X.shape,9e9); ins=np.zeros(X.shape,bool)
    for (a,b),(c,e) in zip(P,np.roll(P,-1,0)): t=np.clip(((X-a)*(c-a)+(Y-b)*(e-b))/((c-a)**2+(e-b)**2),0,1); d=np.minimum(d,np.hypot(X-a-t*(c-a),Y-b-t*(e-b))); q=((b>Y)!=(e>Y)); ins^=q&(X<(c-a)*(Y-b)/np.where(e==b,1,e-b)+a)
    return np.where(ins,-d,d)
def hull(P):
    P=sorted(map(tuple,np.round(P,3))); c=lambda o,a,b:(a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0]); H=[]
    for L in (P,P[::-1]):
        h=[]
        for p in L:
            while len(h)>1 and c(h[-2],h[-1],p)<=0: h.pop()
            h.append(p)
        H+=h[:-1]
    return H
def big(rs,c): n=N2*S2; return noise(rs,n,n,c)
def ground(k):
    m=HOUSES[k](); rs=np.random.RandomState(dict(a=5,b=16,c=27)[k]); X,Y=DC.field(D); n=N2*S2; a=DC.up(DC.earth(rs)); T=poly_far(X,Y,m.box); n1=big(rs,40)*.35; p=way(X,Y,m.way,.62)
    stuff=[m.parts[i][0] for i in m.storei if m.parts[i][0][:,2].min()<.3]; out=[q for q in stuff if min(poly_far(np.array([[q[:,0].mean()]]),np.array([[q[:,1].mean()]]),m.box).ravel())>0]; S=np.minimum.reduce([rect(X,Y,*(q[:,:2].min(0)),*(q[:,:2].max(0))) for q in out])
    a=DC.tread(a,sm(.55,-.25,p+n1*.8),rs); a=DC.tread(a,sm(.1,-1.0,T+n1)*.5,rs,(126,104,74)); a=multiply(a,(.50,.43,.35),sm(.05,-.80,T)*.95)
    for q in [q for q in stuff if not any(q is o for o in out)]: h=hull(q[:,:2]); a=multiply(a,(.40,.34,.28),sm(.42,-.05,poly_far(X,Y,h)))                       # what stands inside sits in its own shade
    dd=np.where(p<.15,9,T); a=DC.ditch(a,dd-.42+n1*.25,.8*sm(.2,.8,p),w=.11); a=multiply(a,(.62,.54,.44),sm(.35,-.1,S)*.55)
    im=Image.new('RGBA',(n,n),(0,0,0,0)); DC.straw(im,rs,sm(-1.0,-1.6,T+n1)*sm(.4,1.0,p)*.25+sm(.6,.0,S+n1)*.25,60,col=((168,138,84),(186,158,104),(134,106,62)),L=(.40,.85)); from PIL import ImageDraw; d=ImageDraw.Draw(im); px=lambda x,y:((x+D['hx'])/2/D['hx']*n,(D['hy']-y)/2/D['hy']*n)
    for off in (-.32,.30):                             # boots, one way and the other
        W_=[np.array(q) for q in m.way]
        for q0,q1 in zip(W_,W_[1:]):
            l=np.linalg.norm(q1-q0); u=(q1-q0)/l; s=np.array([-u[1],u[0]]); an=math.atan2(u[1],u[0]); c=max(2,int(l/.55))
            for i in range(c):
                if rs.rand()<.22: continue
                x,y=px(*(q0+(q1-q0)*(i+.5)/c+s*(off+(.14 if i%2 else -.14)))); L=n/2/D['hx']*.18; w=L*.45; co,si=math.cos(-an),math.sin(-an); Q=lambda e,v:(x+e*co-v*si,y+e*si+v*co); d.polygon([Q(-L,-w*.8),Q(L*.6,-w),Q(L,0),Q(L*.6,w),Q(-L,w*.8)],fill=(70,54,34,140))
    B_=np.minimum.reduce([T-1.15,S-.45,p-.25]); A=DC.finish2(a,B_,rs,im); tmp=f'{HOME}/ground_{k}.png'; Image.fromarray(A).save(tmp); import decal9 as D9; D9.N2=128
    pegs=[(*(r[2]-(r[2]-r[1])*[1,1,0]/np.linalg.norm((r[2]-r[1])[:2])*.12)[:2],r[0]) for r in m.ropes]; D9.marks(tmp,D,pegs,tmp,np.random.RandomState(9))
if __name__=='__main__':
    for k in (sys.argv[1] if len(sys.argv)>1 else 'abc'): ground(k)
