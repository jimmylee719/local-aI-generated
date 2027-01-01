"""臉部控制：一張靜態圖 → 依每個音張嘴、眨眼、眼神、抬眉、點頭。只移動原圖的像素，不重新生圖，所以長相、光線、畫風都不變。
其他程式這樣用：
  from rig import Talker
  k=Talker("圖.png", 台詞=[(開始秒, phones.json 裡的一筆, 語速倍率)], others=[別人講完話的秒數], seed=1)
  影格 = k.frame(t)            # numpy HxWx3；已含頭部動作
  或 k.still(t) 只改臉、k.offset(X,Y,t) 取頭部位移（自己有鏡頭程式時用）"""
import json,math,os,random,numpy as np
from PIL import Image
f32=np.float32
def sm(x): x=np.clip(x,0,1); return x*x*(3-2*x)
def I(p): a=np.asarray(p,float); return a[:,0],a[:,1]
def curve(pts,x):
    """沒有折角的眼皮弧線"""
    a,b=I(pts); c=(a[0]+a[-1])/2; h=(a[-1]-a[0])/2; w=np.ones(len(a)); w[[0,-1]]=3; return np.polyval(np.polyfit((a-c)/h,b,min(4,len(a)-2),w=w),np.clip((x-c)/h,-1.04,1.04))
def samp(a,X,Y):
    h,w=a.shape[:2]; X=np.clip(X,0,w-1.01).astype(f32); Y=np.clip(Y,0,h-1.01).astype(f32); i=X.astype(np.int32); j=Y.astype(np.int32); f=(X-i)[...,None]; g=(Y-j)[...,None]; k=j*w+i; b=a.reshape(-1,3)
    return (b[k]*(1-f)+b[k+1]*f)*(1-g)+(b[k+w]*(1-f)+b[k+w+1]*f)*g
# 每個音 → (張開 0-1, 寬度倍率, 上排牙 0-1, 舌頭 0-1)
VIS=[("mbp",(0,.98,0,0)),("fv",(.13,.95,1,0)),("θð",(.24,1,1,1)),("uʊw",(.26,.72,0,0)),("ɔo",(.60,.76,.2,.2)),("ɹr",(.26,.80,.3,.3)),("ʃʒ",(.26,.78,1,0)),("aɑæ",(.92,1.0,.6,.4)),("ɒ",(.78,.84,.4,.3)),("ʌɐə",(.48,.98,.6,.3)),("ɛeɜ",(.55,1.08,.8,.3)),("iɪj",(.30,1.13,1,.2)),("lntdszkɡgŋhxɫɾʔ",(.24,1.03,.9,.6))]
REST=np.array([0,1,0,0.])
def vis(p):
    p=p.replace("ˈ","").replace("ˌ","").replace("ː","")
    if not p: return None
    if p[:2] in("aʊ","əʊ","oʊ"): return [(.85 if p[0]=="a" else .55,.9,.4,.3),(.28,.74,0,0)]
    if p[:2] in("aɪ","eɪ","ɔɪ"): return [(.9 if p[0]=="a" else .58,.85 if p[0]=="ɔ" else 1.04,.6,.3),(.32,1.1,1,.2)]
    if p in("tʃ","dʒ"): return [(.26,.78,1,0)]
    return next(([v] for s,v in VIS if p[0] in s),[(.3,1,.6,.3)])
def track(L):
    """一句 → 每秒 60 格的嘴型；m b p 對到附近最小聲處並保持閉住，沒聲音就閉嘴"""
    db=np.array(L["db"]); n=int(L["dur"]*60)+1; K=[(-.05,REST)]; cl=[]; dbs=np.convolve(db,np.ones(3)/3,"same")
    for a,b,p in L["ph"]:
        v=vis(p); c=(a+b)/2
        if v is None: K.append((a+.05,REST))
        elif p[0] in "mbp":
            s,e=int(max(0,(c-.05)*100)),int(min(len(dbs),(c+.05)*100)+1)
            if p[0]!="m" and e>s: c=(s+int(np.argmin(dbs[s:e])))/100
            cl.append(c); K.append((c,np.array(v[0],float)))
        elif len(v)==2: K+=[(a+(b-a)*.3,np.array(v[0],float)),(a+(b-a)*.8,np.array(v[1],float))]
        else: K.append((c,np.array(v[0],float)))
    K.append((L["dur"]+.05,REST)); K.sort(key=lambda q:q[0]); t=np.arange(n)/60+.035        # 嘴比聲音早一點點
    kt=np.array([k[0] for k in K])+np.arange(len(K))*1e-5; kv=np.array([k[1] for k in K]); V=np.stack([np.interp(t,kt,kv[:,c]) for c in range(4)],1)
    lv=np.interp(t,np.arange(len(dbs))/100,dbs); V[:,0]*=np.clip((lv+36)/9,0,1)*np.clip(.9+(lv+14)/50,.75,1.1)
    g=np.exp(-.5*(np.arange(-5,6)/1.25)**2); g/=g.sum(); V=np.stack([np.convolve(np.pad(V[:,c],5,"edge"),g,"valid") for c in range(4)],1); V[:,0]=(1-np.exp(-2.5*V[:,0]))*1.1
    for c in cl: V[:,0]*=np.clip((np.abs(t-c)-.018)/.05,0,1)
    return V,[a for a,b,p in L["ph"] if "ˈ" in p]
class Face:
    def __init__(s,a,F):
        s.a=a=a.astype(f32); s.F=F; hx,hy,rx,ry=F["head"]; h,w=a.shape[:2]; E=F["eyes"]; M=F.get("mouth"); hb,k=F["lid"]["hb"],F["lid"]["k"]
        s.ew=np.mean([e["up"][-1][0]-e["up"][0][0] for e in E]); xs=[p[0] for e in E for p in e["up"]]; ys=[p[1] for e in E for p in e["up"]]
        # 只處理眼睛一塊、嘴巴一塊，其餘照抄
        s.eb=[max(0,int(min(xs)-s.ew*.45)),max(0,int(min(ys)-s.ew*1.0)),min(w,int(max(xs)+s.ew*.45)),min(h,int(max(p[1] for e in E for p in e["lo"])+s.ew*.3))]; x0,y0,x1,y1=s.eb; Y,X=np.mgrid[y0:y1,x0:x1].astype(f32); s.EX,s.EY=X,Y; s.brow=np.zeros_like(X)
        for bx,by,bw,bh in F["brow"]: s.brow+=np.exp(-(((X-bx)/bw)**2+((Y-by)/(bh*1.15))**2)**2)*sm((by+bh*1.3-Y)/(bh*.8))
        s.eed=s._edge(X,Y,s.eb,10)[...,None]; s.E=[]
        for e in E:
            ex,eU=I(e["up"]); el,eL=I(e["lo"]); ix,iy,ir=e["iris"]; pad=int(k+6); b=[max(x0,int(ex[0]-pad)),max(y0,int(eU.min()-hb-4)),min(x1,int(ex[-1]+pad)),min(y1,int(eL.max()+k+8))]; sl=(slice(b[1]-y0,b[3]-y0),slice(b[0]-x0,b[2]-x0)); x,y=X[sl],Y[sl]
            U=curve(e["up"],x); L=np.maximum(curve(e["lo"],x),U+.5); ins=(x>ex[0])&(x<ex[-1]); op=ins&(y>U)&(y<L); wg=sm(1-(np.hypot(x-ix,y-iy)-ir*1.08)/(ir*.5))*sm(np.minimum(y-U,L-y)/5)*sm(np.minimum(x-ex[0],ex[-1]-x)/7)*op
            c0=(ex[0]+ex[-1])/2; q=np.clip((x-c0)/((ex[-1]-ex[0])/2+5),-1,1); tp=U-hb*.8; cs=np.arange(b[0],b[2]).astype(float); kk=np.ones(15)/15
            def sk(v): 
                m=np.stack([samp(a,cs,np.clip(v+d,0,h-2)) for d in(-2,0,2)]); m=np.median(m,0); b_=m.sum(1); md=np.median(m,0); bad=b_<.8*np.median(b_); m=np.where(bad[:,None],md,m); return np.stack([np.convolve(np.pad(m[:,c],7,"edge"),kk,"valid") for c in range(3)],1)
            T,B=sk(curve(e["up"],cs)-hb*.8),sk(np.maximum(curve(e["lo"],cs),0)+k*.9+4); v=np.clip((y-tp)/np.maximum(L+3-tp,1),0,1)[...,None]; col=(T[None]*(1-v)+B[None]*v)*(1.05-.20*np.abs(q[...,None])**2-.10*np.clip((v-.55)/.45,0,1)); col*=(1-np.exp(-((y-(U-k*.25))/2.2)**2)*.09*(1-np.abs(q))**.4)[...,None]
            lit=a[int(iy-2):int(iy+3),int(ix-2):int(ix+3)].max()>150          # 原圖瞳孔已經有反光就不再加
            s.E.append(dict(sl=sl,x=x,y=y,U=U,L=L,ins=ins,w=wg.astype(f32),q=q,col=col.astype(f32),m=(sm((y-tp)/(hb*.3))*sm((1-np.abs(q))/.07)).astype(f32),tk=k*.22*(1-np.abs(q)**3)+.6,lq=sm((1-np.abs(q))/.05),iris=(ix,iy,ir),lit=lit))
        s.M=None
        if M:
            cx,hw=M["cx"],M["hw"]; cy=(M["up"][0][1]+M["up"][-1][1])/2; b=s.mb=[max(0,int(cx-hw*2.9)),max(0,int(cy-max(M["nose"],hw*1.5)-4)),min(w,int(cx+hw*2.9)),min(h,int(cy+M["lip"]+M["chin"]+80))]; Y,X=np.mgrid[b[1]:b[3],b[0]:b[2]].astype(f32); lt=a[int(cy+M["lip"]+hw*.18),int(cx-hw*.5):int(cx+hw*.5)].mean(0)/np.array([225,165,140])
            if "tone" in M: lt=np.array(M["tone"])
            s.M=dict(M,cy=cy,X=X,Y=Y,G=sm(1-(np.hypot((X-cx)/hw,(Y-cy)/(hw*.9))-.75)/.85),near=sm(1-(np.abs(X-cx)-hw*2.1)/(hw*.6)),jaw=np.exp(-np.abs((X-cx)/(hw*1.75))**4),lit=np.clip(lt,.35,1.1).astype(f32),ed=s._edge(X,Y,b,10)[...,None],U=I(M["up"]),Lo=I(M["lo"]))
    @staticmethod
    def _edge(X,Y,b,n): return sm(np.minimum.reduce([X-b[0],b[2]-1-X,Y-b[1],b[3]-1-Y])/n).astype(f32)
    def draw(s,o=REST,lid=0,gz=(0,0),br=0):
        """o=(張開,寬,牙,舌)、lid 0–1、gz 眼神 -1..1、br 抬眉 0–1"""
        out=s.a.copy(); gp=s.F["gaze"]; dx=np.zeros_like(s.EX); dy=s.brow*(br*s.ew*.055)
        for e in s.E: dx[e["sl"]]-=gz[0]*gp*e["w"]; dy[e["sl"]]-=gz[1]*gp*e["w"]
        R=samp(s.a,s.EX+dx,s.EY+dy); mv=(np.abs(dx)+np.abs(dy)>.02)[...,None]; x0,y0,x1,y1=s.eb; R=np.where(mv,R,s.a[y0:y1,x0:x1])
        for e in s.E:
            r=R[e["sl"]]; x,y=e["x"],e["y"]; ys=e["U"]; ix,iy,ir=e["iris"]; ix+=gz[0]*gp; iy+=gz[1]*gp
            if lid>.02:
                yy=e["U"]-4+lid*(e["L"]+7-e["U"]); m=(e["m"]*sm((yy-y)/1.6+.5)*min(1,lid*5))[...,None]; r=r*(1-m)+e["col"]*m; l=(np.exp(-((y-yy)/e["tk"])**2)*e["lq"]*min(1,lid*4)*.88)[...,None]; r=r*(1-l)+np.array([30,16,14],f32)*l; ys=np.maximum(ys,yy)
            if not e["lit"]:
                for ox,oy,rr,al in((-.36,-.38,.2,.9),(.34,.36,.1,.4)):
                    d=np.hypot(x-ix-ox*ir,y-iy-oy*ir)/(rr*ir); m=(np.clip((1.25-d)/.5,0,1)*al*np.clip((y-ys-1)/2,0,1)*np.clip((e["L"]-y)/2,0,1)*e["ins"])[...,None]; r=r*(1-m)+np.array([255,244,228],f32)*m
            R[e["sl"]]=r
        out[y0:y1,x0:x1]=R*s.eed+out[y0:y1,x0:x1]*(1-s.eed)
        M=s.M
        if M is None: return out
        X,Y,cx,hw=M["X"],M["Y"],M["cx"],M["hw"]; amp=M["amp"]*o[0]; SX=cx+(X-cx)/(1+(o[1]-1)*M.get("wide",1)*M["G"]); u=np.clip((SX-cx)/hw,-1,1); au=np.abs(u); p=np.sqrt(1-u*u)**1.15; r0=SX[0] if False else SX
        yu0=np.interp(r0,*M["U"]); yl0=np.interp(r0,*M["Lo"]); mid=yu0*.55+yl0*.45; yu=mid-amp*.2*p; yl=mid+amp*.8*p; tL=Y-yl; bb=sm(tL/(M["lip"]*1.6))*sm(1-(tL-M["chin"])/70)
        SY=np.where(Y<(yu+yl)/2,-(yu-yu0)*sm(1-(yu-Y)/M["nose"]),-(yl-yl0)*sm(1-(tL-M["lip"]*.5)/(M["lip"]*1.5))-.4*amp*M["jaw"]*bb)*M["near"]; b=s.mb; base=out[b[1]:b[3],b[0]:b[2]].copy(); R=samp(s.a,SX,Y+SY)
        gap=yl-yu; al=(np.clip(Y-yu+.5,0,1)*np.clip(yl-Y+.5,0,1)*np.clip(gap/2.2,0,1)*(au<.995)); j=np.where(al.max(1)>0)[0]
        if len(j):
            z=slice(j[0],j[-1]+1); Yz,yz,gz_,uz,A=Y[z],yu[z],gap[z],au[z],al[z][...,None]; v=np.clip((Yz-yz)/np.maximum(gz_,1),0,1); c=np.array([44,13,15],f32)*(.55+.6*v[...,None]); tg=(sm((v-(.58-.25*o[3]))/.18)*sm((.78-uz)/.2))[...,None]; c=c*(1-tg)+np.array([168,72,68],f32)*(.55+.45*v[...,None])*tg
            ta=(sm((yz+hw*.165-Yz)/2.2+.5)*sm((.80-uz)/.12)*min(1,o[2]*1.3))[...,None]; c=c*(1-ta)+np.array([250,242,226],f32)*(1-.35*uz[...,None]**2)*(.72+.28*np.clip((Yz-yz)/5,0,1))[...,None]*ta; R[z]=R[z]*(1-A)+c*M["lit"]*A
        ln=np.exp(-((Y-(yu+yl)/2)/1.1)**2)*(au<.99)*np.clip(1-gap/3,0,1)*.5*M.get("line",1); R*=(1-ln)[...,None]
        out[b[1]:b[3],b[0]:b[2]]=R*M["ed"]+base*(1-M["ed"]); return out
class Talker:
    def __init__(s,image,lines=(),others=(),seed=0,end=600,face=None):
        import fit
        if isinstance(image,str):
            if face is None:
                if fit.run([image]): raise SystemExit(f"找不到臉：{image}（照 fit.py 開頭寫 .hint.json）")
                face=json.load(open(fit.face_path(image)))
            image=np.asarray(Image.open(image).convert("RGB"))
        s.face=Face(image,face); s.F=face; s.L=[(t,*track(p),sp,p["dur"]) for t,p,sp in lines]; s.seed=seed; r=random.Random(f"b{seed}"); B=[t+d/sp+.1+.15*r.random() for t,V,st,sp,d in s.L]+[o+.15+.25*r.random() for o in others]; t=1.
        while t<end:
            if all(abs(t-b)>1.6 for b in B): B.append(t)
            t+=2.5+2.5*r.random()
        s.B=[]
        for b in sorted(B):
            if not s.B or b-s.B[-1]>1.5: s.B.append(b)
        s.N=[]
        for i,(t,V,st,sp,d) in enumerate(s.L):
            last=-9
            for k,a in enumerate(st):
                a=t+a/sp
                if a-last>.55: last=a; s.N.append((a,.6+.4*random.Random(i*31+k).random()))
        r=random.Random(f"g{seed}"); t=0; s.G=[(-9,0,0)]
        while t<end: s.G.append((t,r.uniform(-1,1)*(r.random()<.65),r.uniform(-.5,.5)*(r.random()<.5))); t+=.7+1.3*r.random()
    def mouth(s,t):
        for a,V,st,sp,d in s.L:
            if a-.1<=t<a+d/sp+.1: q=(t-a)*sp*60; k=int(max(0,min(len(V)-2,q))); f=min(1,max(0,q-k)); return V[k]*(1-f)+V[k+1]*f
        return REST
    def stress(s,t): return min(1,sum(math.sin((t-a+.22)/.71*math.pi)**2*w for a,w in s.N if -.22<t-a<.49))
    def lid(s,t):
        for b in s.B:
            d=t-b
            if 0<=d<.27: return min(1,d/.07) if d<.1 else float(1-sm((d-.1)/.17))
        return 0
    def gaze(s,t):
        i=max(k for k,g in enumerate(s.G) if g[0]<=t) if t>=0 else 0; a=s.G[max(0,i-1)]; b=s.G[i]; k=min(1,(t-b[0])/.045); return a[1]+(b[1]-a[1])*k,a[2]+(b[2]-a[2])*k
    def still(s,t): return s.face.draw(s.mouth(t),s.lid(t),s.gaze(t),s.stress(t))
    def offset(s,X,Y,t):
        """頭以脖子為支點點頭、側傾，鼻子比耳朵動得多＝像在轉頭；胸口呼吸。回傳 (dx,dy)：該處畫面往哪移。X,Y 用 numpy 或 torch 都可以"""
        m=__import__("torch") if type(X).__module__=="torch" else np; hx,hy,rx,ry=s.F["head"]; nx,ny=s.F["neck"]; q=s.stress(t); p0=s.seed*1.7; n=lambda f,p:math.sin(t*f+p+p0)*.6+math.sin(t*f*1.73+p*2.1+p0)*.4
        roll=math.radians(1.1*n(.9,1)+.5*q); yaw=.055*n(.62,2.2); pit=.035*n(.8,.4)+.045*q; e=(((X-hx)/(rx*1.45))**2+((Y-hy)/(ry*1.35))**2); a=m.exp(-e**2*1.1); z=m.sqrt(m.clip(1-((X-hx)/rx)**2-((Y-hy)/ry)**2,0,1)); u=rx/190
        dx=-(Y-ny)*roll*a+yaw*rx*(z+.25)*a; dy=(X-nx)*roll*a+pit*ry*(z*.8+.25)*a+2.2*u*math.sin(t*1.5)*a; b=m.exp(-(((X-nx)/(rx*2.2))**2+((Y-ny-rx*1.35)/(rx*1.6))**2)**2)*(1-a); return dx,dy-3.2*u*math.sin(t*1.5)*b
    def frame(s,t):
        a=s.still(t); h,w=a.shape[:2]
        if not hasattr(s,"_g"): s._g=np.meshgrid(np.arange(w,dtype=f32),np.arange(h,dtype=f32))
        X,Y=s._g; dx,dy=s.offset(X,Y,t)
        try: import torch
        except ImportError: torch=None
        if torch:
            g=torch.from_numpy(np.stack([(X-dx)*2/(w-1)-1,(Y-dy)*2/(h-1)-1],-1).astype(f32))[None]; return torch.nn.functional.grid_sample(torch.from_numpy(a.astype(f32)).permute(2,0,1)[None],g,mode="bilinear",padding_mode="border",align_corners=True)[0].permute(1,2,0).numpy().clip(0,255)
        return np.clip(samp(a,X-dx,Y-dy),0,255)
