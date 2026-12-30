# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheets of make_hc_vehicles.py, put together from pieces of the original game's own textures at the game's size.

Nothing is drawn that the game has: boards, ribbed roofs, gold leaves, wheels, curtains and doors are cut from its train car, its
stagecoaches and its covered wagon, and only their colour changes. `<name>.png` is the picture and `<name>_sheen.png` how much each
point shines, which goes in the red channel of the bump map (docs/game-formats.md): brass over varnish, varnish over boards,
cloth not at all. The game's files are read from the copy given and nothing of them is kept here."""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import make_hc_vehicles as V

SOURCES = {"royal": r"homecity\homecity_units\stagecoach_royal\stagecoach_royal_map.ddt", "stage": r"units\trade\stagecoach.ddt", "car": r"units\trade\xp_car\xp_car.ddt",
           "win": r"units\trade\xp_car\xp_car_window.ddt", "eng": r"units\trains\train_engine.ddt", "sta": r"buildings\spc\train_station\train_stationa.ddt",
           "stb": r"buildings\spc\train_station\train_stationb.ddt", "wag": r"units\villagers\covered_wagon\covered_wagon.ddt"}
S = {}
SHINE = {"brass": 160, "glass": 140, "cloth": 3, "varnish": 95, "iron": 60, "boards": 30, "canvas": 16}     # of 255; a varnished wall needs more than the domes of a roof to be seen
SHINE_OF = {"iron": "iron", "wheel": "iron", "truck": "iron", "tyre": "canvas", "guard": "iron", "bumper": "iron", "step": "iron", "stair": "iron", "tread": "boards", "floor": "boards",
            "deck": "boards", "bench": "boards", "roof": "canvas", "roof_end": "canvas", "clear_top": "canvas", "under": "canvas", "board": "boards", "dash_leather": "varnish", "seat": "varnish",
            "lamp": "brass", "rail": "boards", "rail_end": "boards"}
hx=lambda c: np.array([int(c[i:i+2],16) for i in(0,2,4)],np.float32)
lum=lambda a: a@np.array([.3,.59,.11],np.float32)
def cut(k,x0,y0,x1,y1): return S[k][y0:y1,x0:x1].copy()
def size(a,w,h): return np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8)).resize((max(1,round(w)),max(1,round(h))),Image.LANCZOS if w*h<a.shape[0]*a.shape[1] else Image.BICUBIC),np.float32)
def tile(a,w,h):
    a=np.concatenate([a,a[:,::-1]],1); a=np.concatenate([a,a[::-1]],0); return np.tile(a,(h//a.shape[0]+1,w//a.shape[1]+1,1))[:h,:w].copy()
def tileu(a,w,h): return np.tile(a,(h//a.shape[0]+1,w//a.shape[1]+1,1))[:h,:w].copy()
def tint(a,c,mask=None,ref=None):
    """Its light and shade kept, its colour changed (only where mask)."""
    l=lum(a); ref=ref or np.median(l if mask is None else l[mask>.5]); new=hx(c)*(l/ref)[...,None]
    return new if mask is None else a*(1-mask[...,None])+new*mask[...,None]
def sat(a,lo=.18,hi=.4):
    m=(a.max(2)-a.min(2))/np.maximum(a.max(2),1); return np.clip((m-lo)/(hi-lo),0,1)
def lacquer(c,w,h,seed=0,rough=1.):
    """The royal coach's cloth-like lacquer in another colour."""
    t=tile(cut('royal',44,56,78,98),w,h); l=lum(t); d=(l-l.mean())/max(l.std(),1); rng=np.random.default_rng(seed)
    n=np.asarray(Image.fromarray((rng.random((h//14+3,w//5+3))*255).astype(np.uint8)).resize((w,h),Image.BICUBIC),np.float32)/255-.5
    yy=np.linspace(0,1,h)[:,None]; k=1+rough*(.13*d+.42*n)+.16*(.45-yy); return hx(c)*np.clip(k,.3,2)[...,None]
def nine(a,l,t,r,b,w,h,fill=None):
    """A framed piece at another size: its corners as they are, its edges stretched, a new middle."""
    H,W=a.shape[:2]; o=size(a[t:H-b,l:W-r],w,h) if fill is None else fill.copy()
    o[:t,l:w-r]=size(a[:t,l:W-r][:, :max(1,W-l-r)],w-l-r,t); o[h-b:,l:w-r]=size(a[H-b:,l:W-r],w-l-r,b); o[t:h-b,:l]=size(a[t:H-b,:l],l,h-t-b); o[t:h-b,w-r:]=size(a[t:H-b,W-r:],r,h-t-b)
    o[:t,:l]=a[:t,:l]; o[:t,w-r:]=a[:t,W-r:]; o[h-b:,:l]=a[H-b:,:l]; o[h-b:,w-r:]=a[H-b:,W-r:]; return o
class Sheet:
    def __init__(s,v): s.v=v; W,H=v.atlas; s.a=np.zeros((H,W,4),np.float32); s.a[...,:3]=(48,44,40); s.a[...,3]=255; s.box=(0,0,W,H); s.g=np.full((H,W),-1,np.float32)
    def at(s,n): s.box=s.v.regions[n]; s.w,s.h=s.box[2:]; return s
    def put(s,a,x=0,y=0,m=None):
        x,y=int(round(x)),int(round(y)); a=a[:max(0,s.h-y),:max(0,s.w-x)]; h,w=a.shape[:2]; X,Y=s.box[0]+x,s.box[1]+y; d=s.a[Y:Y+h,X:X+w]
        m=np.ones((h,w,1),np.float32) if m is None else m[:h,:w].reshape(h,w,1); d[...,:3]=d[...,:3]*(1-m)+a*m; return s
    def line(s,c,x0,y0,x1,y1,k=1.):
        x0,y0,x1,y1=map(lambda q:int(round(q)),(x0,y0,x1,y1)); h,w=max(1,y1-y0),max(1,x1-x0); return s.put(np.ones((h,w,3),np.float32)*hx(c),x0,y0,np.full((h,w),k,np.float32))
    def shade(s,x0,y0,x1,y1,k): X,Y=s.box[:2]; s.a[Y+int(y0):Y+int(y1),X+int(x0):X+int(x1),:3]*=k; return s
    def grad(s,x0,y0,x1,y1,a,b,p=1.):
        n=int(y1)-int(y0); X,Y=s.box[:2]; s.a[Y+int(y0):Y+int(y1),X+int(x0):X+int(x1),:3]*=(a+(b-a)*np.linspace(0,1,n)**p)[:,None,None]; return s
    def edge(s,x0,y0,x1,y1,up=1.45,dn=.5):
        return s.shade(x0,y0,x1,y0+1,up).shade(x0,y0+1,x0+1,y1,(up+1)/2).shade(x0,y1-1,x1,y1,dn).shade(x1-1,y0+1,x1,y1-1,(dn+1)/2)
    def text(s,c,t,x,y,w,h,font='timesbd.ttf',back='1a0a05'):
        k=8; f=ImageFont.truetype(font,int(h*k*1.25)); b=f.getbbox(t); W,H=b[2]-b[0],b[3]-b[1]; m=Image.new('L',(W+8,H+8)); ImageDraw.Draw(m).text((4-b[0],4-b[1]),t,font=f,fill=255)
        ww=min(w,W*h/H); m=np.asarray(m.resize((round(ww),round(h)),Image.LANCZOS),np.float32)/255; m=np.clip(m*1.25,0,1); x+=(w-ww)/2
        s.put(np.ones(m.shape+(3,),np.float32)*hx(back),x+1,y+1,m*.8); return s.put(np.ones(m.shape+(3,),np.float32)*hx(c)*(np.linspace(1.12,.8,m.shape[0])[:,None,None]),x,y,m)
    def alpha(s,m): x,y,w,h=s.box; s.a[y:y+h,x:x+w,3]=np.asarray(m,np.float32)*255; return s
    def shine(s,x0,y0,x1,y1,what): X,Y=s.box[:2]; s.g[Y+int(y0):Y+int(y1),X+int(x0):X+int(x1)]=SHINE[what]; return s
    def png(s): return Image.fromarray(np.clip(s.a,0,255).round().astype(np.uint8),'RGBA')
# ---- pieces
def load(game):
    """Reads the copy's textures and cuts the pieces used in more than one place."""
    import tempfile

    import hc_scene
    global BOARDS, PLAIN, ROOF, WOOD, PANEL, SCROLL, BROWN, GOLDX, CURT, STAIN, OLD
    with tempfile.TemporaryDirectory(prefix="hcv_") as cache:
        copy = hc_scene.Copy(game, cache)
        for k, name in SOURCES.items():
            a = np.asarray(copy.image(name))[..., :3]
            S[k] = (a if a.dtype == np.uint8 else (a * 255).round()).astype(np.float32)
    BOARDS = np.transpose(S["car"][74:117, 187:256], (1, 0, 2))       # a car's wall, the shade of its eave at the top
    PLAIN, ROOF, WOOD = BOARDS[50:68], cut("car", 0, 84, 154, 132), cut("stage", 192, 82, 246, 116)
    PANEL, SCROLL = cut("stage", 82, 119, 130, 157), cut("stage", 84, 162, 127, 187)          # gold corners; gold leaves
    BROWN = np.median(cut("stage", 62, 212, 158, 217).reshape(-1, 3), 0)
    GOLDX, CURT = cut("royal", 106, 113, 196, 116), cut("royal", 122, 139, 188, 186)
    STAIN, OLD = lum(cut("wag", 4, 4, 112, 150)), lum(cut("stage", 134, 2, 222, 50))
    STAIN, OLD = STAIN / STAIN.mean() - 1, OLD / OLD.mean() - 1


def boards(c,w,h,shade=14):
    a=tileu(tile(PLAIN[:,:43],43,h) if h>18 else PLAIN[:h],w,h); a=tint(a,c); 
    if shade: g=np.linspace(0,1,min(shade,h))**.8; a[:len(g)]*=(.42+.58*g)[:,None,None]
    return a
def ribs(c,w,h,rib='c9bfa4'):
    a=tileu(ROOF[:,12:132],w,48); m=sat(a,.25,.5); a=tint(a,c,m); a=a*m[...,None]+tint(a,rib,1-m)*(1-m[...,None]) if 0 else a*(.62+.38*m[...,None]); return size(a,w,h) if h!=48 else a
def wood(w,h,c=None,k=1.):
    a=tile(np.transpose(WOOD,(1,0,2)) if h>w else WOOD,w,h)*k; return tint(a,c) if c else a
def panel(w,h,c=None):
    """A red brown board with its gold line, and the gold leaves of the original in its corners where they fit."""
    base=BROWN if c is None else hx(c); a=np.ones((h,w,3),np.float32)*base*(1+.22*(lum(tile(WOOD,w,h))/lum(WOOD).mean()-1))[...,None]
    gl=np.ones((1,1,3),np.float32)*hx('c8901f'); dk=.45
    a[:1]*=1.5; a[-1:]*=dk; a[:,:1]*=1.25; a[:,-1:]*=dk; n=3
    for q in(0,1):                                                # the line, and its shade under it
        o=1-q; k=gl*np.array([1,.35][o],np.float32); a[n+o,n:w-n]=k[0,0]; a[h-1-n+o,n:w-n]=k[0,0]; a[n:h-n,n+o]=k[0,0]; a[n:h-n,w-1-n+o]=k[0,0]
    if min(w,h)>=40:
        for fx in(0,1):
            for fy in(0,1):
                q=PANEL[5:17,4:17]; q=q[:, ::-1] if fx else q; q=q[::-1] if fy else q; g=np.clip((lum(PANEL[5:17,4:17])-60)/40,0,1); g=g[:, ::-1] if fx else g; g=g[::-1] if fy else g
                y=h-12-6 if fy else 6; x=w-13-6 if fx else 6; a[y:y+12,x:x+13]=a[y:y+12,x:x+13]*(1-g[...,None])+q*g[...,None]
    return a
def leaves(w,h,c=None):
    a=size(SCROLL,w,h); 
    if c: g=np.clip((lum(a)-50)/45,0,1); a=tint(a,c,1-g,ref=float(np.median(lum(a))))
    return a
def strip(w,h,c=None):                                            # the beam with its gold line
    a=np.concatenate([size(cut('stage',60,211,160,218),w,h-2),size(cut('stage',60,219,160,221),w,2)],0); return a
def gold(w,h=2): return size(GOLDX,w,h)*1.25
def curtain(c,w,h,side):
    a=size(CURT,w*2.6,h)[:, :w]; a=a if side<0 else a[:,::-1]; a=tint(a,c) if c else a; return a
def pane(w,h):
    """Old glass: nearly black, the sky at the top and one soft slanting reflection, as the game's windows have."""
    y,x=np.mgrid[0:h,0:w]; t=(y+.5)/h; u=(x+.5)/w; k=np.clip(1-t*1.7,0,1)**1.3*.75
    a=hx('12141b')*(1-k[...,None])+hx('566273')*k[...,None]; d=u*w+t*h*.55; b=np.exp(-((d-w*.52)/(w*.17+1))**2)*.38+np.exp(-((d-w*.98)/(w*.08+1))**2)*.22
    return (a+(hx('8b97a0')-a)*(b*(1-.55*t))[...,None]).astype(np.float32)
OPEN=((.30,.14),(.10,.42),(.24,.24),(.47,.47),(.12,.12),(.38,.10),(.17,.33),(.08,.22))      # how much of a window each of its two curtains covers
def window(s,x0,y0,x1,y1,frame=None,cloth=None,way=0,k=1.):
    """A window in its wooden frame. cloth: the curtains' colour ('' the original's red); way: which pair of OPEN."""
    x0,y0,x1,y1=map(round,(x0,y0,x1,y1)); w,h=x1-x0,y1-y0; s.put(wood(w,h,frame,k),x0,y0); s.edge(x0,y0,x1,y1); glazing(s,x0+2,y0+2,x1-2,y1-2,cloth,way)
def glazing(s,x0,y0,x1,y1,cloth=None,way=0):
    """The glass inside a frame, and behind it the two curtains and their pelmet."""
    x0,y0,x1,y1=map(round,(x0,y0,x1,y1)); W,H=x1-x0,y1-y0; p=pane(W,H); s.put(p,x0,y0).shine(x0,y0,x1,y1,'glass')
    if cloth is not None:
        for side,part in zip((-1,1),OPEN[way%len(OPEN)]):
            cw=max(3,round(W*part)); ch=round(H*(.93 if part>.2 else .86)); c=curtain(cloth or None,cw,ch,side)*1.5; folds=max(2,round(cw/4.5))
            u=(np.arange(cw)+.5)/cw*folds; c=c*(.78+.34*np.sin(u*2*np.pi+.6))[None,:,None]; c[-2:]*=.6; at=x0 if side<0 else x1-cw
            c=c*.9+p[:ch,:cw]*.2                                                                         # seen through the glass
            s.put(c,at,y0); s.shade(at+cw if side<0 else at-1,y0,at+cw+1 if side<0 else at,y0+ch,.45); s.shine(at,y0,at+cw,y0+ch,'cloth')
        d=min(5,H//5); q=size(CURT[:10],W,d)*1.3; s.put(tint(q,cloth) if cloth else q,x0,y0); s.shine(x0,y0,x1,y0+d,'cloth')
    s.shade(x0,y0,x1,y0+2,.5).shade(x0,y0,x0+1,y1,.6).shade(x0,y1-1,x1,y1,1.3)
def iron(w,h,k=.8): return tile(cut('eng',4,120,160,250),w,h)*k
def bars(s,x0,y0,x1,y1,n,t=1):
    """Black iron bars, two rails, in the region's alpha too."""
    X,Y=s.box[:2]; x0,y0,x1,y1=map(round,(x0,y0,x1,y1)); m=np.zeros((y1-y0,x1-x0),bool); W,H=x1-x0,y1-y0
    m[:2]=1; m[int(H*.42)]=1; m[-1]=1
    for i in range(n+1): c=min(W-t,round(i*(W-1)/n)); m[:,c:c+t]=1; m[int(H*.42)-1:int(H*.42)+2,max(0,c-1):c+t+1]=1
    a=iron(W,H,.62); a[:1]*=1.7; s.put(a,x0,y0); s.a[Y+y0:Y+y1,X+x0:X+x1,3]=np.where(m,255,0); return s
def wheel(s,src,c=None,rim=None):
    s.at('wheel'); n=s.w
    if src=='royal': a=cut('royal',2,200,114,256); a=np.concatenate([a,a[::-1]],0)
    else: a=cut('eng',169,181,241,253)
    a=size(a,n,n); yy,xx=np.mgrid[0:n,0:n]+.5; r=np.hypot(xx-n/2,yy-n/2)/(n/2); return a,r
NOAGE=('lamp','iron','glass','seat')
def aged(s,k=1.,mud=('side_low','dash','front_low','end','ves_low'),seed=2):
    rng=np.random.default_rng(seed); H,W=s.a.shape[:2]
    big=lambda a,b:np.asarray(Image.fromarray((rng.random((a,b))*255).astype(np.uint8)).resize((W,H),Image.BICUBIC),np.float32)/255-.5
    st=np.tile(np.concatenate([STAIN,STAIN[:,::-1]],1),(H//146+1,W//216+1))[:H,:W]; ol=np.tile(np.concatenate([OLD,OLD[::-1]],0),(H//96+1,W//88+1))[:H,:W]; cl=big(H//28,W//28); rn=big(H//40,W//3)
    m=1+k*(.34*np.clip(st,-.6,.35)+.13*np.clip(ol,-1,.8)+.42*cl+.20*rn); L=lum(s.a[...,:3]); pale=np.clip((L-90)/80,0,1); m=1+(m-1)*(.75+.7*pale)
    soil=np.zeros((H,W),np.float32)
    for n,(x,y,w,h) in s.v.regions.items():
        q=np.s_[y:y+h,x:x+w]; yy,xx=np.mgrid[0:h,0:w]+.5; e=np.minimum(np.minimum(xx,w-xx),np.minimum(yy,h-yy))
        if n in NOAGE or n in('wheel','gear','rail','rail_end','stair','guard'): m[q]=1+(m[q]-1)*.25
        else: m[q]*=1-.34*np.exp(-e/1.3)
        if n in mud: soil[q]=np.clip((yy/h-.62)/.38,0,1)**1.4*(.55+.9*(cl[q]+.5))*.85
    s.a[...,:3]*=np.clip(m,.35,1.35)[...,None]; s.a[...,:3]=s.a[...,:3]*(1-soil[...,None])+hx('4a3a28')*(.8+.6*(cl+.5))[...,None]*soil[...,None]
    L=lum(s.a[...,:3])[...,None]; s.a[...,:3]=L+(s.a[...,:3]-L)*.90; return s
def tram_horse(v,sign):
    s=Sheet(v); RED='6a241b'; CR='bfb08a'
    r=s.at('side_low'); r.put(boards(CR,256,72,0)); r.put(boards(RED,256,32,0),0,0); r.put(strip(256,5),0,31); r.put(strip(256,5)[::-1],0,67)
    r.put(panel(144,27),56,2); r.text('dca42a',sign,62,8,132,15); r.put(leaves(46,25),5,3); r.put(leaves(46,25)[:, ::-1],205,3); r.shade(0,0,256,1,.4).grad(0,36,256,67,1.02,.74)
    r=s.at('side_high'); r.put(wood(256,88,'5e3820')); r.put(boards(RED,256,17,9)); r.put(strip(256,4),0,14)
    for i in range(8): window(r,2+i*32,19,30+i*32,83,'5f3a21','',i); r.shade(31+i*32,18,32+i*32,84,.5)
    r.put(strip(256,5),0,83); r.grad(0,0,256,26,.45,1.,.8)
    r=s.at('end'); r.put(boards(RED,96,160,0)); r.put(strip(96,8),0,0); 
    for x in(4,66): window(r,x,14,x+26,90,'5f3a21','',2 if x==4 else 5); r.put(panel(26,56),x,97)
    r.put(wood(32,146,'5e3820'),32,14); r.edge(32,14,64,160); window(r,36,20,60,92,'4a2b18'); r.put(panel(24,54),36,99); r.line('d9a83a',58,94,60,97); r.grad(0,0,96,24,.5,1.,.8).grad(0,120,96,160,1.,.7)
    r=s.at('dash'); r.put(panel(128,64)); r.put(leaves(34,20),18,22); r.put(leaves(34,20)[:, ::-1],76,22); r.text('e0b040','7',52,16,24,32); r.shade(0,0,128,2,1.6).grad(0,30,128,64,1.,.75)
    s.at('floor').put(size(cut('sta',0,0,170,102),64,64)); s.at('deck').put(size(np.transpose(cut('sta',0,106,150,256),(1,0,2)),64,64)*.8)
    s.at('edge').put(strip(256,14))
    for k,n in(('rail',20),('rail_end',8)):
        r=s.at(k); h=33; r.put(boards(CR,r.w,58-h,0),0,h); r.put(strip(r.w,5),0,h); r.put(strip(r.w,5)[::-1],0,53); bars(r,0,0,r.w,h,n)
    r=s.at('stair'); r.put(wood(128,14,'4c2c19'),0,46); r.put(gold(128),0,46); bars(r,0,0,128,46,14)
    r=s.at('tread'); r.put(size(cut('sta',0,106,170,146),128,24)*.62)
    for i in range(10): r.shade(i*12.8+10,0,i*12.8+12.8,24,.3).shade(i*12.8,0,i*12.8+1,24,1.4)
    r=s.at('bench'); r.put(tint(size(cut('stb',0,190,256,254),128,24),'6e4a2a'))
    for y in(5,11,17): r.shade(0,y,128,y+1,.35)
    s.at('truck').put(size(cut('car',0,142,154,164),58,20)*1.1,0,0).put(size(cut('car',92,172,157,200),58,20)*1.1,0,18)
    a,q=wheel(s,'eng'); s.put(a*.8).alpha(q<.99); s.at('iron').put(iron(20,20)); return aged(s)
def tram_electric(v,sign):
    s=Sheet(v); BODY='a87a2e'; CR='c4b58c'; WD='5f3a21'
    r=s.at('side_low'); r.put(boards(CR,256,60,0)); r.put(boards(BODY,256,32,0)); r.put(strip(256,5),0,31); r.put(strip(256,5)[::-1],0,55); r.put(panel(216,26),20,3); r.text('dca42a',sign,30,7,196,17); r.shade(0,0,256,2,.5).grad(0,36,256,55,1.,.74)
    r=s.at('side_high'); r.put(wood(256,76,'5e3820')); r.put(boards(BODY,256,11,9)); r.put(strip(256,3),0,9)
    for i in range(7): window(r,3+i*36,13,34+i*36,73,WD,'5d6138',(i*3+1)%8)
    r.grad(0,0,256,24,.42,1.,.8)
    r=s.at('ves_low'); r.put(boards(BODY,64,60,0)); r.put(size(cut('car',219,142,253,203),42,60)*1.15,11,2); r.shade(9,0,11,60,.5).shade(53,0,55,60,.5)
    r=s.at('ves_high'); r.put(wood(64,76,'5e3820')); r.put(boards(BODY,64,11,9)); r.put(strip(64,3),0,9); r.put(pane(40,63)*.5,12,13).shine(12,13,44,76,'glass'); r.edge(11,12,53,76,.6,1.3); r.put(np.transpose(gold(56,2),(1,0,2))*1.1,46,18); r.grad(0,0,64,24,.42,1.,.8)
    r=s.at('front_low'); r.put(boards(BODY,128,60,0)); r.put(strip(128,5)[::-1],0,55); r.put(panel(50,48),39,4); r.text('e0b040','12',50,26,28,19)
    r.put(panel(30,48),5,4); r.put(panel(30,48),93,4)
    r.grad(0,30,128,55,1.,.76)
    r=s.at('front_high'); r.put(wood(128,76,'5e3820')); r.put(boards(BODY,128,11,9)); r.put(strip(128,3),0,9); window(r,3,13,35,73,WD); window(r,38,13,90,73,WD); window(r,93,13,125,73,WD); r.grad(0,0,128,24,.42,1.,.8)
    s.at('roof').put(ribs('6a614c',256,40)); s.at('roof_end').put(ribs('6a614c',64,40)); s.at('clear_top').put(ribs('6a614c',256,26))
    r=s.at('clear_side'); r.put(boards(CR,256,22,12))
    for i in range(14): r.put(size(cut('win',2,1,30,31),13,15),3+i*18.2,5)
    r=s.at('gable'); r.put(boards(CR,64,32,14)); r.put(size(cut('win',2,1,30,31),15,15),17,12).put(size(cut('win',2,1,30,31),15,15),33,12)
    r=s.at('truck'); m=np.zeros((32,192),bool); u=size(cut('car',0,142,154,161),192,16)*1.25; r.put(u,0,0); m[:9]=1; r.put(u[4:16],62,9); m[9:21,62:130]=1
    for x in(12,126): b=size(cut('car',92,172,157,200),54,24)*1.3; r.put(b,x,4); m[4:28,x+5:x+49]=1; m[8:22,x:x+54]=1
    r.alpha(m); a,q=wheel(s,'eng'); s.put(a*.8).alpha(q<.99); s.at('iron').put(iron(32,32)); s.at('bumper').put(iron(64,16)).edge(0,0,64,16); s.at('step').put(size(cut('sta',0,106,150,180),64,32)*.75)
    r=s.at('lamp'); n=32; yy,xx=np.mgrid[0:n,0:n]+.5; q=np.hypot(xx-16,yy-16)/16; r.put(iron(32,32,.6)); L=np.ones((32,32,3),np.float32); g=np.clip(1-np.hypot(xx-13,yy-12)/16,0,1)[...,None]; r.put(L*hx('8a6428')*(1.3-.6*(yy/32)[...,None]),0,0,(q<.98)); r.put(hx('d8a840')*(1-g)+hx('fff2bc')*g,0,0,(q<.78))
    bars(s.at('guard'),0,0,128,28,16,2); s=aged(s,seed=5); s.a[...,3][s.g==SHINE['glass']]=0; return s      # open windows: the people inside show
def carriage(v,c,gear,low=None,hansom=False,cloth=''):
    """c: the body's colour; low: the lower panels' (the same)."""
    s=Sheet(v); low=low or c; top='161312' if not hansom and c!='WOOD' else c
    F=cut('royal',101,2,206,116); F[7:106,32:74]=(9,9,11); F[42:106,9:96]=(9,9,11)
    LA=lacquer
    def lacquer_(col,w,h,seed=0,rough=1.):
        if col!='WOOD': return LA(col,w,h,seed,rough)
        t=tile(size(cut('stage',193,84,245,114),104,46),w,h); return tint(t,'6e4122')*np.linspace(1.1,.85,h)[:,None,None]
    
    def framed(w,h,col,fancy=True):
        f=nine(F,28,40,28,8,w,h,lacquer_(col,w,h,w)) if fancy and w>58 and h>52 else nine(size(F,62,66),17,24,17,5,w,h,lacquer_(col,w,h,w)) if fancy and w>36 and h>32 else nine(F[:, :],5,4,5,4,w,h,lacquer_(col,w,h,w))
        g=np.clip((lum(f)-38)/26,0,1)*(sat(f,.15,.35)); return np.where(g[...,None]>.05,f*g[...,None]*1.15+lacquer_(col,w,h,w)*(1-g[...,None]),lacquer_(col,w,h,w))
    D=cut('royal',0,7,39,129); D=np.concatenate([D[:,::-1],D],1)                   # the royal coach's door, whole
    def door(w,h,arms=False):
        d=D.copy(); H,W=d.shape[:2]; 
        if not arms: d[66:112,8:70]=lacquer_('0c0a0b',62,46)
        d=size(d,w,h); g=np.clip((lum(d)-24)/22,0,1); lo=lacquer_(low,w,h,5); hh=int(h*.45); L=np.concatenate([lacquer_(top,w,h,5)[:hh],lo[hh:]],0); win=np.zeros((h,w),np.float32); win[int(h*.07):int(h*.43),int(w*.13):int(w*.87)]=1; g=np.maximum(g,win)[...,None]; return d*g*(1.12)+L*(1-g)
    r=s.at('side'); 
    if not hansom:
        X=lambda y:(y+.75)/3.*150; Y=lambda z:(4.5-z)/3.2*160
        r.put(lacquer_(low,150,160,1)); r.put(lacquer_(top,150,round(Y(2.76)),2)); r.put(framed(48,round(Y(2.84)-Y(4.24)),top),X(1.0),Y(4.24)); r.put(framed(46,round(Y(1.95)-Y(2.62)),low,False),X(.97),Y(2.62))
        r.put(gold(150,3),0,Y(2.80)); r.shade(0,Y(2.80)+3,150,Y(2.80)+5,.55); r.put(door(round(X(.92)-X(-.38)),round(Y(1.46)-Y(4.28))),X(-.38),Y(4.28)); glazing(r,X(-.38)+7,Y(4.28)+11,X(-.38)+58,Y(4.28)+61,cloth,1); r.put(gold(150,2),0,Y(4.36)); r.grad(0,0,150,20,.55,1.,.8).grad(0,118,150,160,1.,.6)
    else:
        X=lambda y:(y+2.2)/3.8*150; Y=lambda z:(4.5-z)/3.55*160
        r.put(lacquer_(c,150,160,1)); r.put(framed(54,round(Y(2.74)-Y(4.3)),c),X(-2.12),Y(4.3)); d=door(78,150)[:72]; r.put(d,X(-.6),Y(4.26)); glazing(r,X(-.6)+9,Y(4.26)+11,X(-.6)+69,Y(4.26)+66,cloth,5); r.put(gold(78,2),X(-.6),Y(2.72))
        gp=framed(92,48,low,False); P=[(X(-1.15),Y(2.52)),(X(1.12),Y(2.52)),(X(.62),Y(1.45)),(X(-1.22),Y(1.45))]; q=Image.new('L',(1200,1280)); ImageDraw.Draw(q).polygon([(a*8,b*8) for a,b in P],fill=255); m=np.asarray(q.resize((150,160),Image.BOX),np.float32)/255
        e=np.clip(m*2-1,0,1); q2=np.asarray(Image.fromarray((m*255).astype(np.uint8)).resize((150,160)),np.float32)/255; inn=np.asarray(Image.fromarray((m*255).astype(np.uint8)).filter(ImageFilter.MinFilter(5)),np.float32)/255; r.put(size(GOLDX,150,160)*1.1,0,0,m); r.put(lacquer_(low,150,160,3),0,0,inn)
        lv=leaves(38,21,low); g=np.clip((lum(lv)-55)/40,0,1); r.put(lv,X(-.05)-19,Y(1.98)-10,g); r.grad(0,0,150,20,.55,1.,.8).grad(0,118,150,160,1.,.6)
    r=s.at('boot'); r.put(lacquer_(low if not hansom else c,106,72,6)); r.put(gold(86,2),20,8); r.put(np.transpose(gold(40,2),(1,0,2)),98,8); r.grad(0,20,106,72,1.05,.55)
    s.at('roof').put(size(cut('stage',190,122,250,164),53,60)*.8).edge(0,0,53,60)
    r=s.at('back'); w=cut('royal',0,8,39,64); w=np.concatenate([w[:,::-1],w],1); t=37 if not hansom else 34          # the belt runs on from the sides
    r.put(lacquer_(low,53,60,8,.6)); r.put(lacquer_(top,53,t,8,.6))
    def line(x0,y0,x1,y1):
        for a,b,c_,d in((x0,y0,x1,y0+1),(x0,y1-1,x1,y1),(x0,y0,x0+1,y1),(x1-1,y0,x1,y1)): r.line('a5823f',a,b,c_,d,.85)
        r.shade(x0+1,y0+1,x1-1,y0+2,.55)
    line(3,3,50,t-3); line(3,t+4,50,57); r.put(gold(53,2),0,t); r.shade(0,t+2,53,t+3,.5)
    if not hansom: r.put(size(w[1:-1],26,23),13.5,7); glazing(r,17,10,36,27,cloth,2)
    r=s.at('front'); r.put(lacquer_(top,53,60,9)); w[8:54,10:68]=pane(58,46)*.9; r.put(size(w,49,54),2,3).shine(8,9,45,51,'glass')
    s.at('under').put(size(cut('royal',168,210,248,250),53,30)*.8); s.at('iron').put(iron(20,20)); s.at('tyre').put(iron(33,10)*.7)
    s.at('seat').put(size(cut('stage',134,58,184,108),33,20)); 
    if hansom: s.at('glass').put(size(cut('stage',134,58,184,84),42,30)*.62).grad(0,0,42,30,.35,1.)
    p=s.at('panel'); p.put(lacquer_(low,54,32,11,.45))
    for y0,y1 in(((1,8),(10,31)) if hansom else ((2,30),)):                # the hansom's: the lid, and the box under it
        for a,b,c_,d in((3,y0,51,y0+1),(3,y1-1,51,y1),(3,y0,4,y1),(50,y0,51,y1)): p.line('8d6f38',a,b,c_,d,.8)
        p.shade(4,y0+1,50,y0+2,.55)
    if hansom: p.shade(0,8,54,9,1.4).shade(0,9,54,10,.45)
    s.at('shaft').put(tint(size(cut('stage',10,238,132,252),118,12),gear)*.8).edge(0,0,118,12); s.at('board').put(size(cut('stage',10,238,132,252),118,12)*.8); s.at('lamp').put(size(cut('royal',228,76,252,114),20,34)); s.at('dash').put(size(cut('stage',4,190,44,232),22,34)*.9)
    a,q=wheel(s,'royal'); red=np.clip((a[...,0]-a[...,1]-14)/30,0,1); n=s.w; yy,xx=np.mgrid[0:n,0:n]+.5; an=np.arctan2(yy-n/2,xx-n/2)
    base=hx(gear)*np.clip(lum(a)/np.percentile(lum(a)[red>.6],50),.35,1.7)[...,None]; sp=np.abs((an/(2*np.pi)*12+.5)%1-.5)*2*np.pi/12*q*n/2      # twelve spokes, two and a half pixels wide
    K=6; N=n*K; yy,xx=(np.mgrid[0:N,0:N]+.5)/K; dx,dy=xx-n/2,yy-n/2; q=np.hypot(dx,dy)/(n/2); an=np.arctan2(dy,dx); sp=((an/(2*np.pi)*12+.5)%1-.5)*2*np.pi/12*q*n/2; col=hx(gear)
    lit=1.12-.38*dy/(n/2); w=np.ones((N,N,3),np.float32)*col*.35; A=np.zeros((N,N),bool); wd=1.75-.55*q
    def on(m,c): w[m]=(np.ones((N,N,3),np.float32)*c*lit[...,None])[m]; A[m]=1
    on((abs(sp)<wd)&(q<.88),col*.55); on((abs(sp+.25)<wd*.62)&(q<.88),col*1.05); on((abs(sp+.45)<wd*.2)&(q<.86)&(q>.2),col*1.5)
    on((q>=.83)&(q<.93),col*.55); on((q>=.85)&(q<.91),col*1.05); on((q>=.885)&(q<.90),col*1.45); on((q>=.925)&(q<.99),hx('2c2926')); on((q>=.955)&(q<.975),hx('6d6860'))
    on(q<.17,col*.5); on(q<.15,col*1.0); on(q<.10,hx('3a332a')); on(q<.075,hx('8f7d58')); on(q<.03,hx('2a241c'))
    im=lambda z:np.asarray(Image.fromarray(z).resize((n,n),Image.BOX),np.float32); al=im((A*255).astype(np.uint8))/255; w=im(np.clip(w,0,255).astype(np.uint8)); s.put(w*(1+.05*np.random.default_rng(4).normal(0,1,(n,n,1)))).alpha(al)
    gear_card(s,gear); return aged(s,.8,('side','boot','back'),9)
def gear_card(s,gear):
    """The springs of both axles and the perch between them, in the wood of the original's shafts."""
    s.at('gear'); K=8; w,h=s.w,s.h; m=Image.new('L',(w*K,h*K)); lit=Image.new('L',m.size,90); a,b=ImageDraw.Draw(m),ImageDraw.Draw(lit); at=lambda p,o=0:[(x*K,(y+o)*K) for x,y in p]
    ways=[([(cx+u*q,15-e*up) for u,e in((-1,0),(-.5,6.5),(0,8.5),(.5,6.5),(1,0))],3.2) for cx,q in((16,15),(101,16)) for up in(1,-1)]+[([(16,30),(40,34),(76,34),(101,27)],3.4)]+[([(cx,4),(cx,35)],4) for cx in(16,101)]
    for p,t in ways: a.line(at(p),fill=255,width=int(t*K),joint='curve'); b.line(at(p),fill=150,width=int(t*.6*K),joint='curve'); b.line(at(p,-.6),fill=255,width=int(.8*K),joint='curve')
    q=lambda z:np.asarray(z.resize((w,h),Image.BOX),np.float32)/255
    s.put(tint(tile(cut('stage',10,238,132,252),w,h),gear)*(.25+1.1*q(lit))[...,None]).alpha(q(m))
def sheen(s):
    """How much each point shines, 0 to 255."""
    H,W=s.a.shape[:2]; o=np.zeros((H,W),np.float32); rgb=s.a[...,:3]; l=lum(rgb)
    for n,(x,y,w,h) in s.v.regions.items():
        q=np.s_[y:y+h,x:x+w]; o[q]=SHINE[SHINE_OF.get(n,'varnish')]; v=rgb[q]; pale=np.clip((lum(v)-95)/40,0,1)*np.clip(1-(sat(v,.3,.5)),0,1)
        o[q]=o[q]*(1-pale)+np.minimum(o[q],SHINE['boards'])*pale                                       # cream paint on boards, dull with age
    gold_=np.clip((l-85)/45,0,1)*sat(rgb,.42,.6)*np.clip((rgb[...,0]-rgb[...,2]-60)/40,0,1); wide=np.asarray(Image.fromarray((gold_*255).astype(np.uint8)).filter(ImageFilter.BoxBlur(5)),np.float32)/255; gold_*=np.clip((.85-wide)/.3,0,1)       # a whole wall of ochre is paint, not brass
    o=o*(1-gold_)+SHINE['brass']*gold_
    med=np.asarray(Image.fromarray(np.clip(l,0,255).astype(np.uint8)).filter(ImageFilter.BoxBlur(6)),np.float32); o*=np.clip(.62+.5*l/np.maximum(med,1),.45,1.35)      # worn and dirty places are dull
    return np.clip(np.where(s.g>=0,s.g,o),0,255).round().astype(np.uint8)
C={'red':('5c1a14','6b1f17'),'black':('1a1716','2a2624'),'green':('1f3a27','28482f'),'wood':('WOOD','5a361c')}
CLOTH={'red':'8f7c50','black':'','green':'8f7c50','wood':'5d6138'}      # the curtains of each
def paint(game,out,sign):
    """Every sheet, as <name>.png and <name>_sheen.png."""
    load(game); os.makedirs(out,exist_ok=True); v=V.VEHICLES
    made={'tram_horse':tram_horse(v['tram_horse'](),sign),'tram_electric':tram_electric(v['tram_electric'](),sign),'hansom':carriage(v['hansom'](),'1a1716','80602a','1c4029',True,'8f7c50')}
    for k,(b,g) in C.items(): made['brougham_'+k]=carriage(v['brougham'](),b,g,cloth=CLOTH[k])
    for k,s in made.items(): s.png().save(os.path.join(out,k+'.png')); Image.fromarray(sheen(s)).save(os.path.join(out,k+'_sheen.png'))
    return list(made)
