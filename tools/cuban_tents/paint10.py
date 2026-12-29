# SPDX-License-Identifier: GPL-3.0-or-later
"""paint10.py: the picture of the tents, fifth round. Only the stable's changes: the laced end 'GB' of its tall block gives its place to the two
cloths of an open way in ('Fl','Fr', drawn to their posts as those of the barracks, but painted with their own folds), and three free places
take the inner side of the walls ('Ia','Ib','Ic'). Saves tents10_s.png and tents10_b.png (the barracks' is the same picture as before)."""
import sys; import paint9 as P9, paint8 as PT; from paint9 import *
gx0,gy0,gx1,gy1=PT.REG['s']['GB']; mid=(gx0+gx1)//2
NEWREG={'Fl':(gx0,gy0,mid-2,gy1),'Fr':(mid+2,gy0,gx1,gy1),'Ia':(438,159,490,189),'Ib':(438,195,490,221),'Ic':(412,264,490,287)}
def new(O):
    U=PT.U; put=lambda k,a,n:_put(O,NEWREG[k],a,n)
    def _put(O,r,a,n):
        x0,y0,x1,y1=r; g=PT.GUT if n else 1; a=PT.fit(a,x1-x0,y1-y0); c=a[...,:3]; rs=np.random.RandomState(x0+y0); soft=box(c,1); q=rs.randn(*c.shape[:2]); q=q-box(q,1)*.5
        a[...,:3]=np.clip((c+(c-soft)*.75)*(1+q[...,None]*.028),0,255); O[y0-g:y1+g,x0-g:x1+g]=np.pad(a,((g,g),(g,g),(0,0)),mode='edge')
    w,h=int(2.5*U),int(7.0*U)
    put('Fl',PT.flap8(521,w,h,-1,n=(9,7),items=[('p',.62,.44,.40,.52,-7,PT.C3),('s',.40,.24,.40,.55,.32)]),1)
    put('Fr',PT.flap8(522,w,h,1,n=(12,4),items=[('s',.50,.50,.45,.7,.34),('t',.40,.30,.10,.50)]),1)
    dark=np.array([.44,.40,.35]); B=PT.B
    for k,seed,cols,sz in (('Ia',71,(0,.42,1),(5.2,3.0)),('Ib',72,(0,.60,1),(5.2,2.6)),('Ic',73,(0,.30,.66,1),(7.8,2.3))):
        w,h=int(sz[0]*U),int(sz[1]*U); put(k,PT.wall8(seed,w,h,cols,[('s',.3+.1*(seed%4),.5,.5,.5,.3)],dirty=1.2)*dark*1.06,1)
if __name__=='__main__':
    L=PT.LAY['s'][1]
    for k,(a,b,c,d) in NEWREG.items():
        if k[0]=='F': continue
        for q,(x0,y0,x1,y1) in {**L,**{f'rope{i}':r for i,r in enumerate(P9.BAND['s'])}}.items(): assert not (x0<c+2 and a-2<x1 and y0<d+2 and b-2<y1),(k,q)
    O=np.asarray(Image.open('tents9_s.png')).astype(float); old=O.copy(); new(O); ch=np.abs(O-old).max(-1)>0; x0,y0,x1,y1=L['GB']; ch[y0:y1,x0:x1]=False
    for a,b,c,d in NEWREG.values(): ch[b-2:d+2,a-2:c+2]=False
    print('points changed outside the new places:',ch.sum()); Image.fromarray(O.round().astype(np.uint8)).save('tents10_s.png'); Image.open('tents9_b.png').save('tents10_b.png')
    b=O; al=b[...,3:]/255; Image.fromarray((b[...,:3]*al+np.array([90,20,90])*(1-al)).astype(np.uint8)).crop((250,90,512,480)).resize((1048,1560),Image.LANCZOS).save('tents10_s_big.png')
