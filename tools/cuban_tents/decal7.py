# SPDX-License-Identifier: GPL-3.0-or-later
"""decal7.py: the ground under the two Cuban tents, in the format of the game's own (256 x 256, 16 steps of alpha): its earth, trodden,
with what each place leaves on it. Stable: straw, hoof marks, wet earth by the trough. Barracks: the ash of the fire and the paths to the
doors. Round the tents runs the shallow ditch that takes the rain away."""
from paint7 import *
N2,S2=256,4
STABLE=dict(hx=11.0,hy=12.5,cx=-.8,cy=-.7); BARRACKS=dict(hx=11.5,hy=11.5,cx=0,cy=-1.0)
def field(d):
    n=N2*S2; yy,xx=np.mgrid[:n,:n].astype(float); return d['cx']-d['hx']+(xx+.5)/n*2*d['hx'],d['cy']+d['hy']-(yy+.5)/n*2*d['hy']
def rect(X,Y,x0,y0,x1,y1):
    """How far outside a rectangle (negative inside)."""
    dx=np.maximum(x0-X,X-x1); dy=np.maximum(y0-Y,Y-y1); return np.where((dx>0)&(dy>0),np.hypot(np.maximum(dx,0),np.maximum(dy,0)),np.maximum(dx,dy))
def way(X,Y,P,w):
    """How far from a path of points."""
    d=np.full(X.shape,9e9)
    for (a,b),(c,e) in zip(P,P[1:]): t=np.clip(((X-a)*(c-a)+(Y-b)*(e-b))/((c-a)**2+(e-b)**2),0,1); d=np.minimum(d,np.hypot(X-a-t*(c-a),Y-b-t*(e-b)))
    return d-w
def earth(rs):
    """The game's earth, from three of its decals laid one over another by turns, so that none of them is seen again."""
    n=N2; src=[]
    for k,(x0,y0,x1,y1) in (('buildings\\spc\\signal_fire\\spc_signal_fire_ground.ddt',(56,50,200,190)),('buildings\\campsite\\campsite_ground.ddt',(28,20,170,165)),('buildings\\shelter\\shelter_ground.ddt',(0,100,150,250))): a=np.asarray(copy.image(k)).astype(float)[y0:y1,x0:x1,:3]; src.append((a-blur(a,14))*.85)
    out=np.zeros((n+96,n+96,3)); w=np.full((n+96,n+96,1),1e-3); q=np.clip(1-np.hypot(*np.meshgrid(np.linspace(-1,1,72),np.linspace(-1,1,72))),0,1)[...,None]**.35; q=np.where(q>.35,1.0,q/.35)
    for y in range(0,n+24,26):
        for x in range(0,n+24,26):                                  # laid like patches of turf: the last one covers, its rim is soft
            a=src[rs.randint(3)]; j,i=rs.randint(a.shape[0]-71),rs.randint(a.shape[1]-71); p=np.rot90(a[j:j+72,i:i+72],rs.randint(4)); y_,x_=y+rs.randint(10),x+rs.randint(10); s_=(slice(y_,y_+72),slice(x_,x_+72)); m=np.clip(q*1.6-.3*rs.rand(72,72,1),0,1); out[s_]=out[s_]*(1-m)+p*m
    out=out[36:36+n,36:36+n]; return np.clip(out+np.array([113,94,65.])*(1+.10*noise(rs,n,n,60)+.06*noise(rs,n,n,18))[...,None],0,255)
def straw(im,rs,where,count,col=((196,160,92),(222,190,120),(158,122,66)),L=(.25,.75)):
    """Loose straw, one stalk at a time. im: a picture four times as large, with alpha."""
    from PIL import ImageDraw
    d=ImageDraw.Draw(im); n=im.size[0]; ys,xs=np.where(where>rs.rand(*where.shape)); 
    if not len(ys): return
    for q in rs.randint(len(ys),size=count):
        x,y=xs[q],ys[q]; a=rs.rand()*math.pi; l=(L[0]+(L[1]-L[0])*rs.rand())*n/22; c=col[rs.randint(len(col))]; b=.8+.35*rs.rand(); e=(x+math.cos(a)*l,y+math.sin(a)*l); d.line((x+1,y+3,e[0]+1,e[1]+3),fill=(52,40,24,150),width=3); d.line((x,y,*e),fill=tuple(int(min(255,v*b)) for v in c)+(255,),width=3)
def hoof(im,rs,x,y,ang,r):
    """A hoof mark: the horseshoe pressed in the earth, its far side lit."""
    from PIL import ImageDraw
    d=ImageDraw.Draw(im); a=math.degrees(ang); b=(x-r,y-r*1.1,x+r,y+r*1.1); d.ellipse((x-r*.8,y-r*.9,x+r*.8,y+r*.9),fill=(92,72,46,90)); d.arc((b[0]+2,b[1]+3,b[2]+2,b[3]+3),a+40,a+320,fill=(168,142,102,170),width=3); d.arc(b,a+40,a+320,fill=(40,29,18,235),width=6)
def ditch(a,D,k=1.0,w=.13):
    """The small ditch round a tent: dark at the bottom, with the lip of earth outside."""
    a=multiply(a,(.50,.44,.36),np.exp(-(D/w)**2)*.80*k); return a*(1+.30*k*np.exp(-((D-w*2.3)/(w*1.1))**2))[...,None]
def finish2(rgb,D,rs,over,mask=None):
    """D: how far outside the trodden ground. over: what is painted on it, four times as large."""
    n=N2*S2; half=lambda a: a.reshape(N2,S2,N2,S2,*a.shape[2:]).mean((1,3)); a=half(rgb); o=np.asarray(over).astype(float); al=o[...,3:]/255; w=half(al); c=half(o[...,:3]*al)/np.maximum(w,1e-4); a=a*(1-w)+c*w
    rs2=np.random.RandomState(77); d=half(D)+noise(rs2,N2,N2,30)*.75+noise(rs2,N2,N2,11)*.40; sp=noise(rs2,N2,N2,2.2)*.55+rs2.randn(N2,N2)*.22; A=np.clip((.25-d-sp*np.clip((d+1.4)/1.4,0,1.2))*2.6,0,1)
    A*=sm(0,5,np.minimum(np.minimum(np.arange(N2),N2-1-np.arange(N2))[None],np.minimum(np.arange(N2),N2-1-np.arange(N2))[:,None]).astype(float)-1.5); a=multiply(a,(.80,.80,.66),sm(-1.3,.2,d)*.6)
    return np.dstack([np.clip(a,0,255),np.round(A*15)*17]).astype(np.uint8)
up=lambda a: np.repeat(np.repeat(a,S2,0),S2,1)
def big(rs,c): n=N2*S2; return noise(rs,n,n,c)
def tread(a,m,rs,col=(150,128,92)):
    """Where feet go every day the earth is flat, pale and without stones."""
    soft=blur(a,2.2*S2); m=np.clip(m,0,1)[...,None]; return a*(1-m*.72)+(soft*.45+np.array(col,float)*.55)*(m*.72)
def stable_ground():
    rs=np.random.RandomState(12); X,Y=field(STABLE); n=N2*S2; a=up(earth(rs)); T=rect(X,Y,-4.9,2.2,4.9,7.8); L=rect(X,Y,0,-9,4.6,2.2); C=rect(X,Y,-5.5,-8.95,0,2.2); G=way(X,Y,[(-4.6,-4.1),(-7.0,-3.9),(-8.8,-3.4)],1.45)
    n1=big(rs,60)*.35; path=np.minimum(way(X,Y,[(-9.6,-3.1),(-5.2,-4.1),(-3.0,-3.7),(-2.2,-5.6)],.55),way(X,Y,[(-5.0,-4.1),(-3.6,-1.2),(-2.5,-.6)],.5)); a=tread(a,sm(.7,-.3,path+n1)*.9,rs); a=tread(a,sm(.2,-1.2,C+n1)*.45,rs,(128,106,74))
    a=multiply(a,(.62,.54,.44),sm(.1,-.5,np.minimum(T,L))*.75); a=multiply(a,(.60,.52,.42),sm(1.5,.2,rect(X,Y,-3.8,-7.0,-2.8,-3.8)+n1)*.70)                                     # shade of the tents; the wet earth round the trough
    gate=np.hypot((X+6.0)/1.3,(Y+4.1)/1.6)+n1*.7; a=multiply(a,(.70,.60,.48),sm(1.0,.2,gate)*.6)                                                                    # the mud of the way in
    D=np.maximum(np.minimum(T,L),-9); D=np.where((X<.1)&(Y<2.1),9,D); a=ditch(a,D-.62+n1*.35,.85)
    im=Image.new('RGBA',(n,n),(0,0,0,0)); st=sm(.25,-.3,rect(X,Y,-1.7,-8.8,.0,1.9)+n1*.9)*.9; m=blur(st,10); a=mix(a,(176,140,78),m*.62*(.8+.4*big(rs,16)))
    straw(im,rs,st,1100); straw(im,rs,sm(1.5,.1,np.minimum(np.hypot(X+3.2,(Y-1.0)*1.1),np.hypot(X+4.0,Y+.4)+.5)+n1)*.9,420); straw(im,rs,sm(.2,-1.5,C)*.35,130); straw(im,rs,sm(.8,.0,way(X,Y,[(-1.7,-8.6),(-1.7,1.6)],.3))*.6,150)
    px=lambda x,y:((x-STABLE['cx']+STABLE['hx'])/2/STABLE['hx']*n,(STABLE['cy']+STABLE['hy']-y)/2/STABLE['hy']*n)
    for P in ([(-10.0,-2.9),(-7.0,-3.7),(-5.0,-4.2),(-4.2,-6.0),(-3.6,-7.9)],[(-8.8,-3.7),(-6.4,-4.5),(-4.6,-3.4),(-3.0,-3.0),(-2.2,-3.3)],[(-5.6,-3.5),(-4.5,-2.0),(-4.6,-.4)],[(-4.9,-7.9),(-3.4,-8.1),(-2.3,-7.4)]):
        for (x0,y0),(x1,y1) in zip(P,P[1:]):
            l=math.hypot(x1-x0,y1-y0); an=math.atan2(y1-y0,x1-x0); k=max(2,int(l/.70))
            for i in range(k): t=(i+.5)/k; sd=(.20 if i%2 else -.20)+(rs.rand()-.5)*.16; x,y=px(x0+(x1-x0)*t-math.sin(an)*sd,y0+(y1-y0)*t+math.cos(an)*sd); hoof(im,rs,x,y,-an+math.pi+(rs.rand()-.5)*.5,n/2/STABLE['hx']*.20)
    B_=np.minimum.reduce([T-2.0,L-1.95,C-1.35,G]); return finish2(a,B_,rs,im)
def barracks_ground():
    rs=np.random.RandomState(31); X,Y=field(BARRACKS); Y=Y+.7; n=N2*S2; a=up(earth(rs)); T=np.minimum(rect(X,Y,-6.2,1.3,6.2,7.3),rect(X,Y,-3,-.3,3,1.4)); W=np.minimum.reduce([rect(X,Y,s*4.9-1.4,-6.45,s*4.9+1.4,1.3) for s in(-1,1)]+[rect(X,Y,min(s*2.7,s*6.3),-6.45,max(s*2.7,s*6.3),-3.65) for s in(-1,1)]); fx,fy=.1,-3.6; r=np.hypot(X-fx,(Y-fy)*1.05); n1=big(rs,60)*.35
    p=np.minimum.reduce([way(X,Y,[(0,-10.2),(0,-7.0),(.1,-5.5)],.75),way(X,Y,[(-.6,-5.6),(-1.9,-3.7),(-1.2,-1.6),(0,.4)],.45),way(X,Y,[(.7,-5.6),(2.0,-3.6),(1.3,-1.5),(0,.6)],.45),way(X,Y,[(-2.7,-5.1),(-1.0,-5.4),(1.0,-5.4),(2.7,-5.1)],.42),way(X,Y,[(0,.3),(0,5.5)],.9)]); a=tread(a,sm(.6,-.25,p+n1*.8),rs); a=tread(a,sm(.2,-1.0,rect(X,Y,-2.7,-5.6,2.7,0)+n1)*.42,rs,(130,108,76))
    in_=np.minimum(T,W); a=multiply(a,(.62,.55,.46),sm(.1,-.6,in_)*.62*(1-.35*sm(.6,-.2,p))); D=np.where((np.abs(X)<2.75)&(Y<-.2)&(np.abs(X)<2.4),9,in_); a=ditch(a,D-.60+n1*.35,.85*sm(.3,.9,p))
    a=mix(a,(150,145,134),sm(2.15,.95,r+n1*1.1)*.72*(.82+.3*big(rs,14))); a=mix(a,(182,177,166),sm(.35,0,np.abs(r-1.35+n1*.5))*.45*np.clip(.6+big(rs,20),0,1)); m=sm(1.22,.80,r+n1*.7+big(rs,18)*.12); c=np.asarray(Image.fromarray(np.asarray(copy.image('buildings\\campsite\\campsite_ground.ddt'))[182:224,102:146,:3]).resize((int(n*2.5/(2*BARRACKS['hx'])),)*2,Image.LANCZOS)).astype(float); C_=np.zeros((n,n,3)); u_=int((fx+BARRACKS['hx']-1.25)/(2*BARRACKS['hx'])*n); v_=int((BARRACKS['cy']+BARRACKS['hy']-(fy-.7)-1.25)/(2*BARRACKS['hx'])*n); C_[v_:v_+c.shape[0],u_:u_+c.shape[1]]=c; m=m*sm(1.24,1.10,np.maximum(np.abs(X-fx),np.abs(Y-fy))); a=a*(1-m[...,None])+C_*m[...,None]                          # ash, and the black of the fire
    im=Image.new('RGBA',(n,n),(0,0,0,0)); from PIL import ImageDraw; d=ImageDraw.Draw(im); px=lambda x,y:((x-BARRACKS['cx']+BARRACKS['hx'])/2/BARRACKS['hx']*n,(BARRACKS['cy']+BARRACKS['hy']-(y-.7))/2/BARRACKS['hy']*n)
    for _ in range(150):
        t=rs.rand()*6.28; q=.45+abs(rs.randn())*.75; x,y=px(fx+q*math.cos(t),fy+q*math.sin(t)); s=2+rs.rand()*4; c=(30,26,24,230) if rs.rand()<.7 else (196,190,178,220); d.ellipse((x-s,y-s*.7,x+s,y+s*.7),fill=c)
    for P in ([(-.35,-10.2),(-.3,-6.6),(-1.5,-4.4),(-1.2,-1.8),(-.3,.2)],[(.4,-9.9),(.5,-6.4),(1.7,-4.2),(1.3,-1.6),(.3,.4)],[(-.6,-5.3),(-2.5,-5.0)],[(.7,-5.4),(2.5,-5.1)]):              # boots, one before the other
        for (x0,y0),(x1,y1) in zip(P,P[1:]):
            l=math.hypot(x1-x0,y1-y0); an=math.atan2(y1-y0,x1-x0); k=max(2,int(l/.55))
            for i in range(k):
                if rs.rand()<.25: continue
                t=(i+.5)/k; sd=.15 if i%2 else -.15; x,y=px(x0+(x1-x0)*t-math.sin(an)*sd,y0+(y1-y0)*t+math.cos(an)*sd); L=n/2/BARRACKS['hx']*.18; w=L*.45; c,s=math.cos(-an),math.sin(-an); Q=lambda u,v:(x+u*c-v*s,y+u*s+v*c); d.polygon([Q(-L,-w*.8),Q(L*.6,-w),Q(L,0),Q(L*.6,w),Q(-L,w*.8)],fill=(70,54,34,150))
    straw(im,rs,sm(.3,-.6,W)*.25+sm(.2,-1,T)*.12,260); B_=np.minimum.reduce([T-2.1,W-2.0,rect(X,Y,-3.3,-6.5,3.3,0)-.7,way(X,Y,[(0,-6),(.2,-9.2)],1.7)]); return finish2(a,B_,rs,im)
if __name__=='__main__':
    s,b=stable_ground(),barracks_ground(); Image.fromarray(s).save('stable_ground7.png'); Image.fromarray(b).save('barracks_ground7.png')
    bg=np.array([104,112,70.]); W=Image.new('RGB',(2020,1000)); 
    for i,a in enumerate((s,b)): a=a.astype(float); al=a[...,3:]/255; W.paste(Image.fromarray((a[...,:3]*al+bg*(1-al)).astype(np.uint8)).resize((1000,1000),Image.LANCZOS),(i*1020,0))
    W.save('t_dec7.png')
