# SPDX-License-Identifier: GPL-3.0-or-later
"""paint9.py: the picture of the tents, fourth round: exactly paint8's, with the lacings and the ties of the doors thicker, and four bands of hemp
rope in the places that were free (no cloth moves). Saves tents9_s.png, tents9_b.png."""
import sys,inspect; import paint8 as PT; from paint8 import *
LACE=.070                                         # how wide a lacing is, in game units (the ships' ropes: .12)
_src=inspect.getsource(PT.lace8).replace('def lace8','def lace9').replace('r=1.5)','r=LACE*U/2-.2)').replace(',1.7))',',LACE*U/2-.1))'); assert _src.count('LACE')==2; exec(_src)
_f=inspect.getsource(PT.flap8).replace('def flap8','def flap9').replace("a=mix(a,(150,120,76),np.exp(-((yy-h*tie-np.sin(u*6)*3)/5)**2)*sm(.62,.40,u)*.95)","a=tie9(a,yy-h*tie-np.sin(u*6)*3,xx,sm(.62,.40,u))"); assert 'tie9' in _f
def tie9(a,d,xx,m):
    """The rope that holds a door cloth to its post: two turns, one over the other, with their shadow."""
    r=LACE*U/2; a=multiply(a,(.45,.38,.30),np.exp(-((d-r*1.4)/(r*1.7))**2)*m*.8)
    for o in (-r*1.02,r*1.02): e=np.clip((r-np.abs(d-o))/1.0,0,1); s=(.70+.45*np.sqrt(np.clip(1-((d-o)/r)**2,0,1)))*(.90+.22*np.sin(xx*1.05+(d-o)*.9)); a=a*(1-(e*m)[...,None])+np.array([172,142,96])*(s*e*m)[...,None]
    return a
exec(_f); PT.lace8=lace9; PT.flap8=flap9
# the free places of each picture: (x0, y0, x1, y1), 8 points across; on their side where they stand
BAND={'s':[(232,496,492,504),(232,504,492,512),(496,160,504,492),(504,160,512,492)],'b':[(72,504,508,512),(108,276,300,284),(500,2,508,158),(372,492,508,500)]}
PERIOD=4.6                                        # points from one strand to the next
def hemp(rs,L,q=8):
    """A band of rope, L by 8 points: three strands turned to the right, their edges dark as on the ships; worn, greyer here, wet there, with loose hairs."""
    w,h=L*q,8*q; yy,xx=grid(h,w); v=yy/h; wob=noise(rs,h,w,60,60)*2.2; ph=(xx+wob)/(PERIOD*q)+(v-.5)*1.15*8/PERIOD; t=ph%1; st=np.sin(np.clip(t,0,1)*math.pi)**.75; k=np.floor(ph).astype(int); one=np.random.RandomState(7).rand(4096)[k%4096]
    a=np.zeros((h,w,3)); a[:]=(218,187,136); a=a*(.50+.58*st)[...,None]*(1+.16*(one-.5))[...,None]
    fib=np.sin((xx*.9-yy*1.9)*.8+noise(rs,h,w,14)*3)*.05; a=a*(1+fib)[...,None]; n1=lambda c:(lambda q:np.clip((q-q.mean())/(q.std()+1e-6),-2,2)[None,:]*np.ones((h,1)))(np.interp(np.arange(w),np.arange(0,w+c*q,c*q),rs.randn(len(np.arange(0,w+c*q,c*q))))); slow,mid=n1(34),n1(11)
    g_=np.clip(slow*.55,0,.80)[...,None]; a=a*(1-g_)+a.mean(-1,keepdims=True)*np.array([1.13,1.07,.93])*g_; a=multiply(a,(.66,.57,.44),np.clip(-slow*.60,0,.85)); a=multiply(a,(.70,.62,.50),np.clip(mid*.6-.45,0,.8)); a=multiply(a,(1.14,1.13,1.10),np.clip(-mid*.6-.4,0,.8))
    e=np.abs(v-.5)*2; a=a*(1.10-.10*e-.34*sm(.74,1.0,e))[...,None]                                   # round: lit along the top, dark where it turns under
    for _ in range(L//9):                         # loose hairs
        x,y=rs.rand()*w,h*(.15+.7*rs.rand()); g=math.radians(rs.rand()*70-35); l=q*(1+2.2*rs.rand()); n=int(l*2)
        for i in range(n): X,Y=int(x+math.cos(g)*l*i/n),int(y+math.sin(g)*l*i/n); a[max(0,min(h-2,Y)):max(0,min(h-2,Y))+2,max(0,min(w-2,X)):max(0,min(w-2,X))+2]*=1.22
    for _ in range(max(1,L//150)):                # a splice: whipped with thin twine
        x=rs.rand()*(w-q*12); s=(xx>x)&(xx<x+q*(5+3*rs.rand())); a[s]=(a*.35+np.array([206,184,146])*(.74+.26*np.sin(xx*2*math.pi/(q*2.1)))[...,None]*.66*(1.1-.5*e**3)[...,None])[s]
    return np.clip(np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8)).resize((L,8),Image.BOX)).astype(float),0,255)
def ropes(bd,O):
    rs=np.random.RandomState(77+(bd=='b'))
    for x0,y0,x1,y1 in BAND[bd]:
        L=max(x1-x0,y1-y0); a=hemp(rs,L); a=a if x1-x0>y1-y0 else a.transpose(1,0,2)[::-1]; O[y0:y1,x0:x1,:3]=a; O[y0:y1,x0:x1,3]=255
        for s,d in ((np.s_[max(0,y0-2):y0,x0:x1],np.s_[y0:y0+1,x0:x1]),(np.s_[y1:min(N,y1+2),x0:x1],np.s_[y1-1:y1,x0:x1]),(np.s_[y0:y1,max(0,x0-2):x0],np.s_[y0:y1,x0:x0+1]),(np.s_[y0:y1,x1:min(N,x1+2)],np.s_[y0:y1,x1-1:x1])):
            if O[s].size and free(bd)[s].all(): O[s]=O[d]
def free(bd):
    F=np.ones((N,N),bool)
    for x0,y0,x1,y1 in LAY[bd][1].values(): F[y0:y1,x0:x1]=False
    for x0,y0,x1,y1 in BAND[bd]: F[y0:y1,x0:x1]=False
    return F
if __name__=='__main__':
    for bd in sys.argv[1]:
        for x0,y0,x1,y1 in BAND[bd]:
            for k,(a,b,c,d) in LAY[bd][1].items(): assert not (x0<c and a<x1 and y0<d and b<y1),(k,'under a band')
        O=PT.paint(bd).astype(float); old=np.asarray(Image.open(f'tents8_{bd}.png')).astype(float); ch=(np.abs(O-old).max(-1)>0); lace=('GA','GB','GL','GR','gr','gl','Fl','Fr'); per={k:int(ch[y0:y1,x0:x1].sum()) for k,(x0,y0,x1,y1) in LAY[bd][1].items() if ch[y0:y1,x0:x1].any()}
        print(bd,'cloths that change, with how many points:',per); assert set(per)<=set(lace),per
        ropes(bd,O); im=Image.fromarray(O.round().astype(np.uint8)); im.save(f'tents9_{bd}.png'); b=np.asarray(im).astype(float); al=b[...,3:]/255; Image.fromarray((b[...,:3]*al+np.array([90,20,90])*(1-al)).astype(np.uint8)).resize((1536,1536),Image.LANCZOS).save(f'tents9_{bd}_big.png')
