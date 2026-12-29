# SPDX-License-Identifier: GPL-3.0-or-later
"""tents_h.py: the three Cuban tent houses, with the cloths, poles, ropes and pegs of the stable and the barracks (tents8, tents9, tents10).
A the plain tent, as today's: its end open, its two cloths tied to the posts. B a pyramid on one pole, with a small porch before its door.
C a tent laid across, its front cloth going on over the wall as an awning, with a hammock under it.
.ropes, .storei, .inner, .flaps as in tents10."""
import paint_h as PH; from paint_h import HOME,PT,P9
import tents8 as T8, tents9 as T9, tents10 as T10; from tents10 import *
DR.TEX['tents_h']=np.asarray(Image.open(HOME+'/tents_h.png')); DR.SOFT=tuple(DR.SOFT)+('tents_h',)
HT='buildings\\spc\\tents\\largetent0'; T8.line=lambda *a,**k:None
def begin(seed): T8.begin('s'); T8.BD='h'; T8.TX='tents_h'; T8.RS.seed(seed); T9.RP.seed(seed); T10.OPEN[0]=False; m=Model(); m.roofs=[]; m.ropes=[]; return m
def lay(m,i,reg,o,du,W,dv,H):
    """The net number i takes its picture laid flat on the slope: o its upper left corner, du along the eave, dv down the slope. Nothing is stretched towards the peak."""
    P,U,T,k=m.parts[i]; u=((P-o)@du)/W; v=((P-o)@dv)/H; m.parts[i]=(P,np.array([UV(reg,min(max(a,0),1),min(max(b,0),1)) for a,b in zip(u,v)])*[1,-1]+[0,1],T,k)
def hip(m,reg,l,r,top_,W=None,rows=None,**kw):
    """A three-cornered slope from the eave l->r to the peak; rows: another shape in the same plane that takes its part of the same picture."""
    l,r,p=(np.array(q,float) for q in (l,r,top_)); du=(r-l)/np.linalg.norm(r-l); W=np.linalg.norm(r-l); c=(l+r)/2; dv=c-p; H=np.linalg.norm(dv); dv/=H; o=p-du*W/2; i=len(m.parts)
    slope(m,rows or [(tuple(l),tuple(r)),(tuple(p),tuple(p))],(0,1),reg=reg,ends=('s','s'),**kw); lay(m,i,reg,o,du,W,dv,H*1.02)
def table(m,x,y,deg=0,k=HT+'3',top_=4,legs=(0,1,2,3)):
    """Today's table, its board and its legs where they were one to the other."""
    P=[piece(k,i) for i in (top_,*legs)]; Q=np.concatenate([p[0] for p in P]); c=(Q.min(0)+Q.max(0))/2
    for p in P: m.add([p[0]-[c[0],c[1],Q[:,2].min()]]+p[1:],(x,y,0),deg=deg,centre=False)
def store_(m,items):
    n=len(m.parts)
    for (k,i),x,y,z,deg,s in items: m.add(piece(k,i),(x,y,z),deg=deg,scale=s)
    m.storei=getattr(m,'storei',[])+list(range(n,len(m.parts)))
def roll(m,a,b,r,RL):
    """A rolled blanket: five sides and its two ends."""
    a,b=np.array(a,float),np.array(b,float); d=(b-a)/np.linalg.norm(b-a); x=np.cross(d,Z); C=lambda p,i:p+r*(math.cos(i)*x+math.sin(i)*Z); A=[math.pi*(q/4) for q in range(5)]                  # it lies on the ground: its underside is not there
    P=[];U_=[];T=[]
    for i in range(4):
        n=len(P); q=[C(a,A[i]),C(b,A[i]),C(b,A[i+1]),C(a,A[i+1])]; P+=q; U_+=[UV(RL,u,v) for u,v in ((0,i/4),(1,i/4),(1,(i+1)/4),(0,(i+1)/4))]; T+=[(n,n+1,n+2),(n,n+2,n+3)] if np.cross(q[1]-q[0],q[2]-q[0])@(sum(q)/4-(a+b)/2)>0 else [(n,n+2,n+1),(n,n+3,n+2)]
    for p,s in ((a,-1),(b,1)):
        n=len(P); q=[C(p,w) for w in A]; P+=q; U_+=[UV(RL,.02+.1*(.5+.5*math.cos(w)),.9-.8*math.sin(w)) for w in A]
        for i in range(1,4): t=(n,n+i,n+i+1); T.append(t if np.cross(P[t[1]]-P[t[0]],P[t[2]]-P[t[0]])@d*s>0 else (t[0],t[2],t[1]))
    m.parts.append((np.array(P),np.array(U_)*[1,-1]+[0,1],np.array(T),T8.TX))
def turn(m,deg,at=(0,0)):
    m.deg,m.at=deg,at
    R=lambda P:rot(np.asarray(P,float),deg)+[*at,0]; m.parts=[(R(P),U,T,k) for P,U,T,k in m.parts]; m.roofs=[(R(P),T) for P,T in m.roofs]; m.box0,m.way0=m.box,m.way; m.box=[R(np.array([[*q,0]]))[0][:2] for q in m.box]; m.way=[tuple(R(np.array([[*q,0]]))[0][:2]) for q in m.way]
    for r in m.ropes: r[1]=R(r[1][None])[0]; r[2]=R(r[2][None])[0]
    stretch(m,'h'); return m
def dark_side(i): x0,y0,x1,y1=PT.REG['h']['Iu']; c=(x0+x1)//2; PT.REG['h']['I']=(x0,y0,c,y1) if i==0 else (c,y0,x1,y1)          # the underside of an edge takes its own half
TR=.32                                            # the blue trim: a little narrower than the barracks'
def house_a(w=2.2,Y0=-2.45,Y1=2.5,E=2.42,R=4.5):
    m=begin(211); lo=E-.28; a=w+OV; y0,y1=Y0-.40,Y1+.35; kw=dict(n=2,sag=(.13,.24),belly=.15,trim=TR,back=1); m.box=[(-w,Y0),(w,Y0),(w,Y1),(-w,Y1)]
    slope(m,[((-a,y1,lo),(-a,y0,lo)),((0,y1,R),(0,y0,R))],reg='AL',**kw); slope(m,[((a,y0,lo),(a,y1,lo)),((0,y0,R),(0,y1,R))],reg='AR',**kw); h=lo+.10
    curtain(m,(-w,Y1),(-w,Y0),h,bays=2,reg='Al',bulge=.14,foot=.12); curtain(m,(w,Y0),(w,Y1),h,bays=2,reg='Ar',bulge=.14,foot=.12); closed(m,(0,Y1),(0,1),w,R,'Ag',.47,1,k=.75); n=len(m.parts)
    drawn(m,(0,Y0),(0,-1),-1,w,R,'Af',tie=1.45); drawn(m,(0,Y0),(0,-1),1,w,R,'Ae',tie=1.45); m.flaps=range(n,len(m.parts)); n=len(m.parts)
    inside(m,(-w+.06,Y1-.07),(w-.06,Y1-.07),h,'Ia'); inside(m,(w-.06,Y1-.07),(w-.06,Y0+.02),h-.08,'Ib'); inside(m,(-w+.06,Y0+.02),(-w+.06,Y1-.07),h-.08,'Ic'); m.inner=range(n,len(m.parts))
    for x in (-w-.05,w+.05):
        for y in (Y0-.06,Y1+.05): lean(m,x,y,.105)
    post_(m,(0,Y0+.5,R-.36),(0,Y0-.85,R-.33),.095,cap=True); post_(m,(0,Y1-.05,R-.36),(0,Y1+.78,R-.34),.115,cap=True); lean(m,.05,.35,.10)
    for s,q in ((-1,'left'),(1,'right')):
        eave(m,f'{q} front corner, side',(s*(w+.05),Y0-.06,1.98),(s,.10)); eave(m,f'{q} front corner, front',(s*(w+.05),Y0-.06,1.84),(s*.75,-1)); eave(m,f'{q} back corner, side',(s*(w+.05),Y1+.05,1.98),(s,0)); eave(m,f'{q} back corner, back',(s*(w+.05),Y1+.05,1.84),(s*.12,1))
    eave(m,'back ridge end',(0,Y1+.62,R-.345),(.04,1),.42)
    store_(m,[((HT+'1',2),1.20,1.40,0,4,1),((HT+'1',11),-1.40,.85,0,20,.95)]); roll(m,(.25,-.30,.0),(1.75,-.68,.0),.33,'RLa'); m.storei+=[len(m.parts)-1]
    store_(m,[((HT+'1',5),-3.65,.45,0,6,1),((HT+'1',4),-3.63,.52,.985,-12,.94),((HT+'1',0),-3.75,-1.0,0,24,1),((HT+'3',6),3.45,-.85,0,0,1)]); n=len(m.parts); table(m,3.40,-3.75,14); m.storei+=list(range(n,len(m.parts)))
    m.way=[(-.3,-5.5),(0,-3.2),(-.1,-1.5)]; return turn(m,-9,(.05,.10))
def house_b(w=2.28,C=.70,h=1.12,lo=2.0,R=6.0,zr=3.95):
    m=begin(223); a=w+OV; o=h+.36; e=C-a; yf=C-w-1.05; v=yf-.38; ym=e+a*(zr-lo)/(R-lo); pk=(0,C,R); m.box=[(-w,C-w),(-h,C-w),(-h,yf),(h,yf),(h,C-w),(w,C-w),(w,C+w),(-w,C+w)]; kw=dict(sag=(.13,0),belly=.17,trim=TR)
    hip(m,'BL',(-a,C+a,lo),(-a,e,lo),pk,n=4,**kw); hip(m,'BR',(a,e,lo),(a,C+a,lo),pk,n=4,**kw); hip(m,'BB',(a,C+a,lo),(-a,C+a,lo),pk,n=4,**kw); kf=dict(sag=(.04,0),belly=.12,trim=TR,n=2)
    hip(m,'BF',(-a,e,lo),(a,e,lo),pk,rows=[((-a,e,lo),(-o,e,lo)),(pk,(0,ym,zr))],**kf); hip(m,'BF',(-a,e,lo),(a,e,lo),pk,rows=[((o,e,lo),(a,e,lo)),((0,ym,zr),pk)],**kf); kq=dict(sag=(.03,.10),belly=.10,trim=TR,n=2,back=1,under=1)
    dark_side(0); slope(m,[((-o,e,lo),(-o,v,lo)),((0,ym,zr),(0,v,zr))],(0,1),reg='BQ',ends=('s','v'),**kq); dark_side(1); slope(m,[((o,v,lo),(o,e,lo)),((0,v,zr),(0,ym,zr))],(0,1),reg='BO',ends=('v','s'),**kq); z=lo+.06; kc=dict(bulge=.13,foot=.11)
    curtain(m,(w,C+w),(-w,C+w),z,bays=2,reg='Bb',**kc); curtain(m,(-w,C+w),(-w,C-w),z,bays=2,reg='Bl',**kc); curtain(m,(w,C-w),(w,C+w),z,bays=2,reg='Br',**kc)
    plain(m,(-w,C-w),(-h,C-w),z,(0,.28),'Bw'); plain(m,(h,C-w),(w,C-w),z,(.72,1),'Bw'); plain(m,(-h,C-w),(-h,yf),z,(.28,.50),'Bw'); plain(m,(h,yf),(h,C-w),z,(.50,.72),'Bw'); n=len(m.parts)
    drawn(m,(0,yf),(0,-1),-1,h,zr,'Bf',tie=1.35); drawn(m,(0,yf),(0,-1),1,h,zr,'Be',tie=1.35); m.flaps=range(n,len(m.parts)); n=len(m.parts); q=w-.06
    inside(m,(-q,C+q),(q,C+q),z,'Id'); inside(m,(q,C+q),(q,C-q),z,'Ie'); inside(m,(-q,C-q),(-q,C+q),z,'If')
    inside(m,(h-.04,C-q),(h-.04,yf+.02),z-.05,'Ii',(.0,.3)); inside(m,(-h+.04,yf+.02),(-h+.04,C-q),z-.05,'Ii',(.7,1)); inside(m,(q,C-q),(h,C-q),z,'Ii',(.3,.5)); inside(m,(-h,C-q),(-q,C-q),z,'Ii',(.5,.7)); m.inner=range(n,len(m.parts))
    for x in (-w-.05,w+.05):
        for y in (C-w-.05,C+w+.05): lean(m,x,y,.12)
    for s in (-1,1): lean(m,s*(h+.02),yf-.05,.115)
    post_(m,(.04,C,-.02),(0,C,R+.52),.115,cap=True); post_(m,(0,yf+.35,zr-.33),(0,yf-.70,zr-.28),.085,cap=True)
    for s,q_ in ((-1,'left'),(1,'right')):
        eave(m,f"{q_} back corner, side",(s*(w+.05),C+w+.05,1.84),(s,.06)); eave(m,f'{q_} back corner, back',(s*(w+.05),C+w+.05,1.70),(s*.08,1)); eave(m,f'{q_} front corner, side',(s*(w+.05),C-w-.05,1.84),(s,.0)); eave(m,f'{q_} front corner, front',(s*(w+.05),C-w-.05,1.70),(s*.35,-1)); eave(m,f'{q_} porch post',(s*(h+.02),yf-.05,1.78),(s,-.55))
    store_(m,[((HT+'2',4),1.02,-.66,0,-7,.92),((HT+'2',0),1.04,-.62,.922,12,.85)]); roll(m,(-1.75,.4,0),(-1.35,1.95,0),.33,'RLb'); m.storei+=[len(m.parts)-1]
    store_(m,[((HT+'2',1),-3.95,.9,0,8,1),((HT+'2',3),-3.9,.95,.81,-10,1),((HT+'2',2),-4.05,2.60,0,-14,1),((HT+'2',7),-3.0,-3.15,0,30,1),((HT+'1',11),3.55,-.6,0,0,1)]); m.way=[(-.1,-5.6),(0,-3.2),(.0,-1.6),(-.4,-.3)]; return turn(m,-34,(.05,-.15))
def house_c(X0=-2.7,X1=2.7,Y0=-.60,Y1=3.05,lo=2.5,R=4.65,P0=-2.72,hp=2.36,xs=-1.0):
    m=begin(237); Y=(Y0+Y1)/2; w=(Y1-Y0)/2; a,b=X0-.38,X1+.36; e0,e1=Y0-OV,Y1+OV; m.box=[(X0,Y0),(X1,Y0),(X1,Y1),(X0,Y1)]; q=R; f=(b-xs)/(b-a)          # the pole inside stands where the two front cloths meet
    slope(m,[((a,e0,lo),(xs,e0,lo)),((a,Y,R),(xs,Y,q))],(0,1),reg='CF',ends=('v','s'),n=2,sag=(.06,.13),belly=.13,trim=TR,back=1)
    slope(m,[((xs,P0,hp),(b,P0,hp)),((xs,e0,lo),(b,e0,lo)),((xs,Y,q),(b,Y,R))],(0,.5,1),reg='CA',ends=('s','v'),n=2,sag=(.12,.05,.13),belly=.11,trim=TR,back=1)
    slope(m,[((b,e1,lo),(a,e1,lo)),((b,Y,R),(a,Y,R))],(0,f/2,f,1),reg='CB',n=2,sag=(.13,.13),belly=.14,trim=TR,back=1); z=lo+.14
    curtain(m,(X0,Y0),(X1,Y0),z,bays=2,reg='Cw',bulge=.12,foot=.11); curtain(m,(X1,Y1),(X0,Y1),z,bays=2,reg='Cb',bulge=.14,foot=.12); closed(m,(X1,Y),(1,0),w,R,'Cg',.45,-1,k=.75); n=len(m.parts)
    drawn(m,(X0,Y),(-1,0),1,w,R,'Ce',tie=1.5); drawn(m,(X0,Y),(-1,0),-1,w,R,'Cf',tie=1.5); m.flaps=range(n,len(m.parts)); n=len(m.parts)
    inside(m,(X0+.02,Y1-.06),(X1-.06,Y1-.06),z-.05,'Ig'); inside(m,(X1-.06,Y1-.06),(X1-.06,Y0+.06),z-.05,'Ij'); inside(m,(X1-.06,Y0+.06),(X0+.02,Y0+.06),z-.05,'Ih'); m.inner=range(n,len(m.parts))
    for x in (X0-.06,X1+.05):
        for y in (Y0-.05,Y1+.05): lean(m,x,y,.105)
    A,B_=(xs+.18,P0+.10),(X1+.16,P0+.10)
    for x,y in (A,B_): lean(m,x,y,.095,dx=0,dy=0)
    post_(m,(X0+.4,Y,R-.36),(X0-.80,Y,R-.33),.095,cap=True); post_(m,(X1-.05,Y,R-.36),(X1+.74,Y,R-.35),.115,cap=True); lean(m,xs,Y,.10)
    eave(m,'awning, left post, front',(*A,2.06),(-.45,-1)); eave(m,'awning, right post, front',(*B_,2.06),(.2,-1)); eave(m,'awning, right post, side',(*B_,2.20),(1,-.1))
    eave(m,'front left corner',(X0-.06,Y0-.05,2.22),(-.30,-1)); eave(m,'back left corner, back',(X0-.06,Y1+.05,2.22),(-.25,1)); eave(m,'back right corner, back',(X1+.05,Y1+.05,2.22),(.10,1)); eave(m,'back right corner, side',(X1+.05,Y1+.05,2.08),(1,.1)); eave(m,'front right corner, side',(X1+.05,Y0-.05,2.22),(1,.0)); eave(m,'right ridge end',(X1+.58,Y,R-.352),(1,.03),.42)
    hammock(m,A,B_); store_(m,[((HT+'3',7),-.75,2.25,0,7,1),((HT+'3',5),.36,2.36,0,0,.95),((HT+'2',4),1.80,.45,0,3,1)]); roll(m,(-1.75,.12,0),(-.15,.05,0),.33,'RLc'); m.storei+=[len(m.parts)-1]
    store_(m,[((HT+'3',8),-1.65,-1.50,0,0,1),((HT+'2',6),-1.95,-2.70,0,18,1),((HT+'1',11),3.95,1.5,0,12,1)]); m.way=[(-5.6,Y-.3),(-3.4,Y),(-2.0,Y)]; return turn(m,5,(-.05,.05))
def hammock(m,A,B_,z=1.44,s=.86,w=.46):
    """A hammock between the two posts of the awning, low enough to be seen under its edge: two cords at each end from the post to the corners of the cloth, a hollow in the middle, both its sides drawn."""
    A,B_=np.array([*A,z]),np.array([*B_,z]); d=B_-A; L=np.linalg.norm(d); d/=L; t=np.array([-d[1],d[0],0]); c=[.175,.30,.5,.70,.825]; G=[];V=[]
    P=lambda q:A+(B_-A)*q-Z*s*(1-(2*q-1)**2)
    for i,q in enumerate(c): e=(.50,.88,1,.88,.50)[i]*w; k=(.05,.20,.26,.20,.05)[i]; p=P(q); G.append([p-t*e+Z*k*.8,p-Z*k*.5,p+t*e+Z*k]); V.append([UV('HA',i/4,.98),UV('HA',i/4,.5),UV('HA',i/4,.02)])
    n=len(m.parts); net(m,G,V); P_,U,T,k=m.parts[-1]; m.parts.append((P_-Z*.012,U,T[:,::-1],k)); m.ham=[n,n+1]; w0=.066
    for a,g,u in ((A,G[0],(0,.45)),(B_,G[-1],(.55,1))):
        for e in (g[0],g[2]):
            f=(e-a)/np.linalg.norm(e-a); e_=e; x=np.cross(f,Z); x/=np.linalg.norm(x); y=np.cross(x,f); y=y if y[2]>0 else -y; r=w0*1.08; q=[-x*r/2-y*r*.289,y*r*.577,x*r/2-y*r*.289]; Q=np.array([a+v for v in q]+[e_+v for v in q]); T=np.array([(0,1,4),(0,4,3),(1,2,5),(1,5,4)]); T=T if np.cross(Q[1]-Q[0],Q[4]-Q[0])@(y-x)>0 else T[:,::-1]
            m.parts.append((Q,np.array([UV('J',u[j],v) for j in (0,1) for v in (.05,.5,.95)])*[1,-1]+[0,1],T,T8.TX)); m.cords=getattr(m,'cords',[])+[(len(m.parts)-1,a,e)]
# the team, 2026-12-28: 0.5 to 0.65 of a normal house's obstruction. Ours is 1.5 x 1.5 (4.9 units a side; a normal one 2 x 2, 6.5): the cloth shrinks more in
# plan than in height, so the doors still suit a soldier; crates, pegs and the thickness of the ropes keep their size.
DX=[.035,0]; FIT=dict(a=(.90,.95),b=(.86,.95),c=(.88,.95)); NUDGE={('b',0):(.02,.22),('b',2):(-.22,.10),('c',0):(-.22,-.14),('c',2):(-.26,.20)}
def fit(m,k):
    for r in m.ropes:                                  # the posts are thinner now: this one's rope starts nearer the middle of its post
        if k=='c' and r[0]=='front left corner': d=np.array([DX[0],DX[1],0]); P,U,T,t=m.parts[r[4]]; m.parts[r[4]]=(np.concatenate([P[:3]+d,P[3:]]),U,T,t); r[1]=r[1]+d
    s,z=FIT[k]; S=np.array([s,s,z]); RP={r[4] for r in m.ropes}; PG={r[5]:r for r in m.ropes}; PR=[i for i,p in enumerate(m.parts) if p[3]!=T8.TX]; bb={i:(m.parts[i][0].min(0),m.parts[i][0].max(0)) for i in PR}; grp={i:i for i in PR}
    def root(i):
        while grp[i]!=i: i=grp[i]
        return i
    for i in PR:                                       # what stands on or against another moves with it
        for j in PR:
            if i<j and (bb[i][0][:2]<bb[j][1][:2]).all() and (bb[j][0][:2]<bb[i][1][:2]).all() and (abs(bb[i][0][2]-bb[j][1][2])<.12 or abs(bb[j][0][2]-bb[i][1][2])<.12 or m.parts[i][0][:,2].max()>bb[j][0][2]>bb[i][0][2]+.3): grp[root(j)]=root(i)
    C={}
    for i in PR: C.setdefault(root(i),[]).append(m.parts[i][0])
    C={i:(np.concatenate(L).min(0)+np.concatenate(L).max(0))/2 for i,L in C.items()}; m.groups=C; out=[]
    for i,(P,U,T,t) in enumerate(m.parts):
        if i in grp: c=C[root(i)]*[1,1,0]; P=P+c*(s-1)+np.array([*NUDGE.get((k,sorted(C).index(root(i))),(0,0)),0])
        elif i in PG: e=PG[i][2]*[1,1,0]; P=P+e*(s-1)
        elif i in RP: r=next(r for r in m.ropes if r[4]==i); d=(r[2]-r[1])*S; P=np.concatenate([P[:3]+r[1]*(S-1)-d/np.linalg.norm(d)*.05,P[3:]+r[2]*(np.array([s,s,1])-1)])
        else: P=P*S
        out.append((P,U,T,t))
    m.parts=out; m.roofs=[(P*S,T) for P,T in m.roofs]; m.box=[np.asarray(q)*s for q in m.box]; m.way=[tuple(np.asarray(q)*s) for q in m.way]
    for r in m.ropes: r[1]=r[1]*S; r[2]=r[2]*[s,s,1]
    return m
FULL=dict(a=house_a,b=house_b,c=house_c); HOUSES={k:(lambda k=k:fit(FULL[k](),k)) for k in FULL}
if __name__=='__main__':
    from collections import Counter
    for n,f in HOUSES.items():
        m=f(); c=Counter()
        for P,U,T,x in m.parts: c[x[-22:]]+=len(T)
        Q=np.concatenate([p[0] for p in m.parts]); print(n,m.tris,dict(c),Q.min(0).round(2),Q.max(0).round(2),'ropes',len(m.ropes))
        if len(sys.argv)<2 or n in sys.argv[1]:
            for az in (map(int,sys.argv[2:]) if len(sys.argv)>2 else (-40,)): DR.draw(m,az=az,size=(1100,950),scale=88,off=.62,ss=2,ground=None).save(f'{HOME}/z_{n}_{az}.png')
