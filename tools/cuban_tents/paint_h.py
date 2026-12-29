# SPDX-License-Identifier: GPL-3.0-or-later
"""paint_h.py: the canvas of the three Cuban tent houses, one picture of 512 x 512 for the three. The brush, the wear, the lacings and the ropes are
those of the stable and the barracks (paint8, paint9): what is new is hip8, the three-cornered cloth of a pyramid tent, and the list of cloths.
No cloth is used twice or mirrored. Saves tents_h.png."""
import os,sys; import lib; HOME=lib.B+'/houses'
import paint9 as P9, paint8 as PT; from paint9 import *
from paint8 import B,OLD,NEW,GREY,C1,C2,C3,C4,U,N,GUT
# the cloths, in game units (width, height), how sharp. A: the plain tent. B: the pyramid. C: the tent with the awning
PT.CLOTHS['h']=dict(AL=(6.3,3.7,1),AR=(6.3,3.7,1),Al=(5.5,2.3,.85),Ar=(5.5,2.3,.85),Ag=(5.1,4.75,.90),Af=(2.4,4.3,.88),Ae=(2.4,4.3,.88),
 BF=(5.9,4.4,1),BL=(5.9,4.4,1),BR=(5.9,4.4,1),BB=(5.9,4.4,1),BQ=(2.3,2.5,1),BO=(2.3,2.5,1),Bl=(5.1,2.1,.80),Br=(5.1,2.1,.80),Bb=(5.1,2.1,.80),Bw=(4.6,2.1,.80),Bf=(1.15,3.8,.88),Be=(1.15,3.8,.88),
 CF=(2.5,3.35,1),CA=(4.3,5.2,1),CB=(6.7,3.35,1),Cw=(6.0,2.7,.80),Cb=(6.0,2.7,.80),Cg=(4.3,4.9,.90),Cf=(2.1,4.4,.88),Ce=(2.1,4.4,.88),HA=(4.0,1.5,.9),RLa=(1.9,.9,.8),RLb=(1.9,.9,.8),RLc=(1.9,.9,.8),
 Ia=(5.2,2.2,.42),Ib=(5.2,2.2,.42),Ic=(5.0,2.2,.42),Id=(5.0,2.2,.42),Ie=(5.0,2.2,.42),If=(5.0,2.2,.42),Ig=(5.9,2.5,.42),Ih=(5.9,2.5,.42),Ii=(4.2,2.5,.42),Ij=(4.0,2.7,.42),Iu=(2.4,2.5,.42),J=(3.9,.45,.6))
PT.BAYS['h']=dict(
 AL=[B(5,1.15,-.10,.10,(1.1,.5),(.5,1.2),1.15),B(3,.70,.12,.26,(.4,1.4),(1.2,.3),.9,diag=((1,3),),wr=6)],
 AR=[B(6,.75,.12,-.26,(1.4,.4),(.4,.9),.80,crease=((.46,.40,.9),)),B(3,1.30,-.06,.05,(.6,.9),(1.2,.6),1.4,.95)],
 BF=[B(3,1.0,.0,.0)],BL=[B(5,1.1,-.08,.1)],BR=[B(4,.8,.10,-.1)],BB=[B(6,1.2,.04,0)],BQ=[B(2,.9,.1,.1,(1.2,.5),(.5,1.0))],BO=[B(3,.7,-.1,-.2,(.5,1.2),(1.1,.4),.8)],
 CF=[B(4,.9,-.1,.15,(1.3,.5),(.5,1.1),1.0)],CA=[B(3,1.2,.12,.12,(.6,1.0),(1.1,.4),1.3),B(6,.75,-.10,-.26,(1.2,.4),(.4,1.0),.8,diag=((-1,3),))],
 CB=[B(6,.8,.10,.30,(.5,1.3),(1.1,.3),.8),B(3,1.3,-.10,0,(1,.7),(.5,1.2),1.3),B(2,.7,.08,-.15,(.6,1.3),(1.2,.4),1.0,crease=((.40,.52,.8),))])
def radial(a,w,h,q,s=.6,rs=None):
    """A seam that comes down from the peak to the eave at q (0 to 1)."""
    yy,xx=grid(h,w); x=w/2+(q-.5)*w*yy/h+np.interp(yy[:,0],np.linspace(0,h,9),rs.rand(9)*3-1.5)[:,None]; d=xx-x; v=np.interp(yy[:,0],np.linspace(0,h,12),.55+.45*rs.rand(12))[:,None]
    g=-.20*np.exp(-((d-.8)/1.3)**2)+.06*np.exp(-((d+2.4)/1.0)**2)-.13*np.exp(-((d+3)/.6)**2)*((yy.astype(int)%9)<4); return a*(1+g*s*v)[...,None]
def hip8(seed,w,h,b,seams,items=(),fade=1.0,dirty=1.0,rain=1.0):
    """A three-cornered cloth: it hangs from the peak and from the two corners of the eave; its folds leave from there."""
    rs=np.random.RandomState(seed); yy,xx=grid(h,w); f=PT.fields(seed+7,w,h); u=xx/w; v=yy/h; V=np.zeros((h,w)); j=lambda s:(rs.rand()-.5)*s; X=lambda q,y:w/2+(q-.5)*w*y            # q across the cloth at the depth y
    n=6+b['rolls']; k=b['k']; W=b['wide']*1.25
    for i in range(n):                                # from the peak
        q=(i+.5+j(.55))/n; e=.40+.62*rs.rand(); c=q+j(.10); stroke(V,(X(q,.03),h*.02),(X(c,e*.5),h*e*.5),(X(q+j(.09),e),h*e),(5+5*rs.rand())*W,k*(.24+.20*rs.rand())*(.7+.4*b['slack']),rs,ends=(.05,.40))
    for i in range(b['rolls']+1):                     # hanging between the two edges, deeper towards the eave
        q=(i+.6+j(.4))/(b['rolls']+1); y=.34+.56*q; c=.5+b['skew']+j(.16); stroke(V,(X(.05,y-.06),h*(y-.05-max(0,-b['tilt'])*.3)),(X(c,y+.10),h*min(1.12,y+.16*b['slack'])),(X(.95,y-.06),h*(y-.05-max(0,b['tilt'])*.3)),(8+8*q)*W,k*(.34-.12*q)*(.7+.5*rs.rand()),rs,ends=(.14,.14))
    for s in (0,1):                                   # from the corners of the eave
        m=3+int(rs.rand()*3)
        for i in range(m): q=(i+.4+j(.5))/m; g=math.radians(8+44*q); l=w*(.20+.22*rs.rand()); x0=2 if s==0 else w-2; d=1 if s==0 else -1; stroke(V,(x0,h-3),(x0+d*math.cos(g)*l*.55,h-3-math.sin(g)*l*.45),(x0+d*math.cos(g)*l,h-3-math.sin(g)*l),(5+4*q)*W,k*.34,rs,ends=(.05,.55))
    for _ in range(b['wr']): x,y=.2+.6*rs.rand(),.35+.55*rs.rand(); g=rs.rand()*math.pi; l=16+34*rs.rand(); dx,dy=math.cos(g)*l,math.sin(g)*l*.6; stroke(V,(X(x,y)-dx,h*y-dy),(X(x,y)+j(20),h*y+j(20)),(X(x,y)+dx,h*y+dy),4+3*rs.rand(),.17,rs,ends=(.3,.4))
    a_=np.abs(xx-w/2)-w/2*v; V+=.16*np.exp(-(a_/9)**2)-.10*PT.humps(b,np.clip((xx-w/2)/np.maximum(w*v,1)+.5,0,1))*b['slack']*np.sin(np.clip(v*1.05,0,1)*math.pi)**1.5+.06*(1-v); a=tone(V+f['tone'],CREAM)
    for q in seams: a=radial(a,w,h,q,.8,rs)
    seam(a,rs,y=h-9,s=.8); a=mix(a,(222,213,189),np.exp(-(yy/(h*.24))**2)*.38*fade*(.7+.3*f['sun'])); a=multiply(a,(.80,.74,.62),sm(.78,1.02,v+f['tone']*1.2)*.55*dirty)
    runs(a,rs,int(w/30*dirty*rain),h*.3,h,k=.46); a=multiply(a,(.86,.80,.68),f['grey']*.55*dirty); a=multiply(a,(.80,.74,.62),f['dirt']*.62*dirty); a=multiply(a,(.84,.87,.72),f['green']*sm(.45,1,v)*.55*dirty)
    a=multiply(a,(.66,.58,.46),np.exp(-(yy/(h*.045))**2)*.7); PT.wear(a,rs,items); return finish(a,rs)
def roofs_h(out,size):
    full=lambda n:tuple(i/n for i in range(n+1)); Y=PT.BAYS['h']
    def pair(a,b,seed,sa,sb,ia,ib,da=1.0,db=1.0,fa=1.0,fb=1.0):
        w,h=size(a); w2,h2=size(b); f=PT.fields(seed,w,h+h2); out[a]=PT.slope8(seed+1,w,h,full(len(Y[a])),Y[a],PT.cut(f,np.s_[h2:,:]),sa,ia,fa,da); out[b]=PT.slope8(seed+2,w2,h2,full(len(Y[b])),Y[b],PT.cut(f,np.s_[:h2,:],True,(h2,w2)),sb,ib,fb,db)
    pair('AL','AR',500,(.16,.34,.5,.68,.85),(.20,.38,.56,.74,.90),[('n',.68,.85,NEW),('s',.30,.72,.70,.36,.36),('p',.60,.62,.62,.52,-9,C1),('t',.20,.34,.12,.60)],[('n',.38,.56,OLD),('s',.76,.60,.7,.5,.38),('p',.27,.66,.54,.66,6,C2)],1.05,1.15,1.05,.85)
    out['BF']=hip8(520,*size('BF'),Y['BF'][0],(.18,.38,.62,.82),[('s',.20,.86,.6,.3,.34),('p',.74,.80,.50,.44,-8,C3)],1.05,1.0)
    out['BL']=hip8(531,*size('BL'),Y['BL'][0],(.22,.44,.66,.84),[('s',.62,.72,.75,.45,.38),('p',.36,.74,.62,.54,7,C1),('t',.57,.44,.10,.55)],1.1,1.1)
    out['BR']=hip8(542,*size('BR'),Y['BR'][0],(.16,.36,.55,.78),[('s',.34,.80,.6,.4,.36),('p',.62,.58,.46,.60,-11,C2)],.9,1.15)
    out['BB']=hip8(553,*size('BB'),Y['BB'][0],(.20,.40,.60,.82),[('s',.55,.80,.8,.4,.36),('p',.30,.82,.56,.42,5,C4),('t',.66,.66,.44,.12)],.9,1.2)
    pair('BQ','BO',560,(.30,.66),(.42,.74),[('s',.55,.7,.45,.4,.34)],[('p',.52,.50,.46,.54,9,C3)],1.0,1.1)
    pair('CB','CF',570,(.15,.31,.5,.66,.83),(.36,.70),[('n',.31,.5,OLD),('s',.70,.64,.8,.4,.36),('p',.24,.56,.60,.52,-7,C2),('t',.86,.40,.12,.6)],[('s',.40,.66,.5,.5,.34),('p',.72,.46,.46,.50,8,C3)],1.1,1.0,.9,1.05)
    w,h=size('CA'); a=PT.slope8(580,w,h,full(2),Y['CA'],PT.fields(579,w,h),(.18,.36,.5,.72,.87),[('n',.36,.5,NEW),('s',.62,.50,.75,.55,.36),('s',.20,.86,.6,.3,.34),('p',.77,.30,.56,.50,6,C1),('p',.30,.70,.50,.44,-10,C4),('t',.52,.72,.12,.52)],1.0,1.05); k=h*3.30/5.2                  # where the awning starts: the cloth is sewn to the next one and bends over the wall
    seam(a,np.random.RandomState(3),y=k,s=.9); yy,_=grid(h,w); out['CA']=multiply(a,(.76,.70,.60),np.exp(-((yy-k-7)/9)**2)*.45)
def blanket(w,h,col,sd):
    rs=np.random.RandomState(sd); yy,xx=grid(h,w); v=yy/h; a=tone(.5*np.sin(np.clip(v,0,1)*math.pi)-.35+noise(rs,h,w,30,12)*.14,np.array(col)); q0=.18+.08*rs.rand(); q1=.72+.10*rs.rand()
    for q in (q0,q1): a=multiply(a,(.42,.34,.26),np.exp(-((xx-w*q-np.sin(yy*.05+sd)*3)/4)**2)*.9)
    return finish(a,rs)
def walls_h(out,size):
    c=lambda *q:(0,*q,1); W=lambda k,seed,cols,items=(),**kw: out.__setitem__(k,PT.wall8(seed,*size(k),cols,items,**kw)); G=lambda key,seed,ev,**kw: out.__setitem__(key,PT.gable8(seed,*size(key),ev,**kw))
    W('Al',601,c(.17,.34,.52,.70,.86),[('n',.34,.52,OLD),('s',.24,.46,.45,.45,.34),('p',.77,.50,.50,.46,5,C1)]); W('Ar',602,c(.20,.42,.60,.80),[('s',.70,.44,.5,.5,.34),('p',.30,.54,.46,.52,-6,C4),('t',.52,.42,.10,.5)],amp=1.1)
    W('Bl',611,c(.24,.50,.76),[('s',.36,.46,.5,.4,.32)],amp=.9); W('Br',612,c(.18,.44,.70,.88),[('p',.56,.50,.48,.46,8,C2)],amp=1.1); W('Bb',613,c(.22,.46,.64,.82),[('n',.46,.64,NEW),('s',.74,.5,.4,.4,.34),('p',.14,.5,.42,.46,-5,C3)]); W('Bw',614,c(.26,.5,.74),[('p',.14,.52,.40,.46,6,C1)],amp=1.0)
    W('Cw',621,c(.14,.30,.46,.62,.80),[('n',.62,.80,OLD),('s',.38,.44,.5,.5,.34),('p',.71,.46,.50,.56,-7,C2)],amp=1.1); W('Cb',622,c(.18,.36,.56,.74,.90),[('n',.18,.36,NEW),('s',.62,.42,.5,.5,.34),('p',.27,.54,.52,.50,6,C4),('t',.82,.40,.10,.5)])
    G('Ag',631,.50,lap=.47,side=1,n=(5,4,3),k=(1.0,.8),laces=6,items=[('s',.78,.70,.45,.5,.34),('p',.22,.70,.50,.56,-6,C2)],seams=(.5,)); G('Cg',632,.47,lap=.45,side=-1,n=(4,5,2),k=(.7,1.15),laces=6,items=[('s',.26,.60,.45,.5,.34),('p',.76,.62,.46,.62,8,C1)],seams=(.55,))
    f=PT.flap8; out['Af']=f(641,*size('Af'),-1,tie=.66,n=(10,6),items=[('s',.55,.3,.35,.5,.3)]); out['Ae']=f(642,*size('Ae'),1,tie=.66,n=(8,5),items=[('p',.45,.30,.40,.50,8,C3)]); out['Bf']=f(643,*size('Bf'),-1,tie=.64,n=(7,4)); out['Be']=f(644,*size('Be'),1,tie=.64,n=(6,5),items=[('s',.5,.4,.3,.5,.3)])
    out['Cf']=f(645,*size('Cf'),-1,tie=.68,n=(9,4),items=[('p',.50,.34,.36,.44,-8,C4)]); out['Ce']=f(646,*size('Ce'),1,tie=.68,n=(11,5),items=[('s',.45,.45,.35,.6,.32)])
    dark=np.array([.44,.40,.35])*1.06
    for i,(k,cols) in enumerate((('Ia',(0,.42,1)),('Ib',(0,.60,1)),('Ic',(0,.30,.66,1)),('Id',(0,.36,.7,1)),('Ie',(0,.5,1)),('If',(0,.28,.58,1)),('Ig',(0,.22,.5,.76,1)),('Ih',(0,.34,.62,1)),('Ii',(0,.46,1)),('Ij',(0,.38,.7,1)),('Iu',(0,.5,1)))): out[k]=PT.wall8(700+i,*size(k),cols,[('s',.3+.1*(i%4),.5,.5,.5,.3)],dirty=1.2)*dark
    # the hammock: a net of a cloth that sinks in the middle, its two ends gathered; and a rolled blanket
    w,h=size('HA'); rs=np.random.RandomState(81); yy,xx=grid(h,w); u,v=xx/w,yy/h; V=np.zeros((h,w))
    for i in range(7): q=(i+.5+(rs.rand()-.5)*.5)/7; stroke(V,(2,h*(.20+.60*q)),(w*.5,h*(-.02+1.04*q)+rs.rand()*8),(w-2,h*(.20+.60*q)),6+5*rs.rand(),.24,rs,ends=(.08,.08))
    a=tone(V-.02,np.array([204,184,144.])); vv=v+.012*np.sin(u*9)
    for q,b_,col in ((.13,.052,(136,62,46)),(.31,.040,(74,86,116)),(.50,.060,(136,62,46)),(.69,.040,(74,86,116)),(.87,.052,(136,62,46))): a=mix(a,col,.80*sm(b_+.018,b_-.018,np.abs(vv-q)))
    a=multiply(a,(.52,.44,.36),np.exp(-((v-.50)/.20)**2)*np.exp(-((u-.5)/.42)**2)*.55); a=multiply(a,(.60,.50,.40),sm(.07,.0,np.minimum(u,1-u))*.6); out['HA']=finish(multiply(a,(.7,.62,.5),np.clip(fbm(rs,h,w,((60,.6),(20,.4)))-.15,0,1)*.35),rs)
    for key,col,sd in (('RLa',(150,132,108.),83),('RLb',(128,74,58.),85),('RLc',(104,108,112.),86)): out[key]=blanket(*size(key),col,sd)
    w,h=size('J'); rs=np.random.RandomState(84); yy,xx=grid(h,w); a=np.zeros((h,w,3)); a[:]=(214,190,142); a*=(.80+.3*np.sin(xx*.32+yy*.5)*.5+noise(rs,h,w,30)*.1)[...,None]; out['J']=finish(a,rs)
# the free places for rope: filled in after the cloths have their place
def place():
    PT.FIX.pop('R0',None); fx=dict(PT.FIX); PT.FIX.update(dict(R=(300,16))); PT.FIX.update(R1=(260,16)); PT.LAY['h']=PT.layout('h'); PT.FIX.clear(); PT.FIX.update(fx)
    PT.REG['h']={k:(x0+GUT,y0+GUT,x1-GUT,y1-GUT) for k,(x0,y0,x1,y1) in PT.LAY['h'][1].items()}
    P9.BAND['h']=[]
    for k in ('R','R1'):
        x0,y0,x1,y1=PT.REG['h'].pop(k); P9.BAND['h']+=[(x0,y0,x1,y0+8),(x0,y0+8,x1,y0+16)]
_f=HOME+'/layout.json'; import json
if __name__!='__main__' and os.path.exists(_f):
    d=json.load(open(_f)); PT.LAY['h']=(d['d'],{}); PT.REG['h']={k:tuple(v) for k,v in d['reg'].items()}; P9.BAND['h']=[tuple(v) for v in d['band']]
def paint_h():
    bd='h'; out={}; PT._turn[0]=1; size=lambda k:(int(PT.CLOTHS[bd][k][0]*U),int(PT.CLOTHS[bd][k][1]*U)); roofs_h(out,size); walls_h(out,size); PT.small('b' if 0 else 'h',out); O=np.zeros((N,N,4)); O[...,:3]=CREAM*.8; O[...,3]=255; rs=np.random.RandomState(900)
    for k,(x0,y0,x1,y1) in PT.REG[bd].items():
        a=PT.fit(out[k],x1-x0,y1-y0); c=a[...,:3]; h,w=c.shape[:2]; soft=box(c,1); g=rs.randn(h,w); g=g-box(g,1)*.5+blur(rs.randn(h,w),1.5)*.8; i=k[0]=='I'
        a[...,:3]=np.clip((c+(c-soft)*(.75 if k!='T' else .3))*(1+g[...,None]*(.028 if k!='T' and not i else .015)),0,255); O[y0-GUT:y1+GUT,x0-GUT:x1+GUT]=np.pad(a,((GUT,GUT),(GUT,GUT),(0,0)),mode='edge')
    rs=np.random.RandomState(79)
    for i in range(0,4,2):                          # four bands of rope, two by two in one place
        for x0,y0,x1,y1 in P9.BAND[bd][i:i+2]: O[y0:y1,x0:x1,:3]=P9.hemp(rs,x1-x0); O[y0:y1,x0:x1,3]=255
        x0,y0,x1,y1=P9.BAND[bd][i]; y1=P9.BAND[bd][i+1][3]; O[y0-GUT:y1+GUT,x0-GUT:x1+GUT]=np.pad(O[y0:y1,x0:x1],((GUT,GUT),(GUT,GUT),(0,0)),mode='edge')
    return O.round().astype(np.uint8)
if __name__=='__main__':
    place(); r=PT.REG['h']; print('%.1f points a unit'%PT.LAY['h'][0],'used %.0f%%'%(100*sum((q[2]-q[0])*(q[3]-q[1]) for q in r.values())/N/N),flush=True)
    json.dump(dict(d=float(PT.LAY['h'][0]),reg={k:[int(x) for x in v] for k,v in r.items()},band=[[int(x) for x in v] for v in P9.BAND['h']]),open(_f,'w')); im=Image.fromarray(paint_h()); im.save(HOME+'/tents_h.png')
    b=np.asarray(im).astype(float); al=b[...,3:]/255; Image.fromarray((b[...,:3]*al+np.array([90,20,90])*(1-al)).astype(np.uint8)).resize((1536,1536),Image.LANCZOS).save(HOME+'/tents_h_big.png')
