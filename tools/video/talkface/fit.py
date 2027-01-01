"""找出臉上的眼睛、瞳孔、嘴唇線、眉毛，存成 <圖>.face.json（同名已存在就沿用）。
用法：~/ai-studio/comfyui/.venv/bin/python fit.py 圖.png … [--check 總覽.jpg] [--redo]
先用 macOS 內建臉部偵測抓大概位置，再照像素修準。鬍子很多、側臉、低頭的臉可能偵測不到：看一眼圖，在 <圖>.hint.json 寫大概位置再跑：
{"eyes":[[左眼中心x,y,半寬],[右眼…]], "mouth":[左嘴角x,y,右嘴角x,y]}   不說話的臉可以不寫 mouth；側臉的 eyes 只寫看得見的那一隻，另外寫 "head":[中心x,y,半寬,半高]、"neck":[x,y]；嘴唇被鬍子蓋住時加 "lips":{"up":[[x,y]…],"lo":[[x,y]…]}；嘴離臉的輪廓太近、嘟嘴會拉到下巴時加 "wide":0.4"""
import json,os,re,subprocess,sys,numpy as np
from PIL import Image,ImageDraw
from scipy import ndimage as nd
from scipy.spatial import ConvexHull
H=os.path.dirname(os.path.abspath(__file__)); BIN=os.path.expanduser("~/.cache/ai-studio/talkface-landmarks")
def landmarks(paths):
    src=H+"/landmarks.swift"
    if not os.path.exists(BIN) or os.path.getmtime(BIN)<os.path.getmtime(src):
        os.makedirs(os.path.dirname(BIN),exist_ok=True); subprocess.run(["swiftc","-O",src,"-o",BIN],check=True)
    out={};cur=None
    for l in subprocess.run([BIN,*paths],capture_output=True,text=True).stdout.splitlines():
        m=re.match(r"  +(\w+) (\(.*)",l)
        if m and cur: cur.setdefault(m[1],[[int(a),int(b)] for a,b in re.findall(r"\((-?\d+),(-?\d+)\)",m[2])])
        elif l.startswith(" box"): 
            v=[int(x) for x in re.findall(r"-?\d+",l)[:4]]; cur={"box":v} if not out[name] else None
            if cur: out[name]=cur
        elif not l.startswith(" "): name=l.rsplit(" ",1)[0]; out[name]=None
    return out
def hsv(a):
    mx=a.max(-1); mn=a.min(-1); return (mx-mn)/np.maximum(mx,1),mx
def eye(a,cx,cy,hw):
    """眼白（亮、低飽和）＋瞳孔（最暗的圓）往外量到眼白＝虹膜 → 兩者的凸包就是眼睛開口；量完重新置中再量一次"""
    for turn in(0,1,2):
        R=1.75 if not turn else 1.6; x0,y0=max(0,int(cx-hw*R)),max(0,int(cy-hw*R*.9)); x1,y1=int(cx+hw*R),int(cy+hw*R*.9); c=a[y0:y1,x0:x1]; s,v=hsv(c); yy,xx=np.mgrid[y0:y1,x0:x1]; rr=np.hypot(xx-cx,yy-cy)/hw
        
        if not turn: far=(rr>1.1)&(s>np.percentile(s[rr>1.1],35)); sk=np.median(c[far&(v>np.percentile(v[far],40))],0); sm,ss=sk.max(),(sk.max()-sk.min())/max(sk.max(),1)
        gr=c[...,1]/np.maximum(c[...,0],1); sr=sk[1]/max(sk[0],1); w=nd.binary_opening(((s<max(.16,ss*.68))|((gr>sr+(1-sr)*.3)&(v>sm*.62)))&(v>max(60,sm*.55)),iterations=1)   # 暖光下眼白偏黃，所以也看綠紅比
        best=None
        for th in(.34,.46,.58):       # 隔著鏡片的瞳孔會偏灰，找不到就放寬
            pu=nd.binary_opening((v<sm*th)&(rr<1.25),iterations=max(2,int(hw*.1))); lb,n=nd.label(pu)
            for i in range(1,n+1):    # 瞳孔：夠圓、旁邊有眼白
                k=lb==i; p=np.argwhere(k); h_,w_=np.ptp(p[:,0])+1,np.ptp(p[:,1])+1; fill=len(p)/(h_*w_); ring=nd.binary_dilation(k,iterations=int(hw*.3))&~k; sc=fill*min(h_,w_)/max(h_,w_)*(ring&w).sum()/max(ring.sum(),1)*min(1,len(p)/(hw*hw*.16))/(1+2.5*rr[k].mean()**2)
                if best is None or sc>best[0]: best=(sc,float(p[:,1].mean()+x0),float((p[:,0].min()+p[:,0].max())/2+y0),max(h_,w_)/2)
            if best and best[0]>.03: break
        if not best or best[0]<=0: return None
        _,ix,iy,pr=best; D=[]
        for t in np.linspace(0,2*np.pi,48,endpoint=False):
            for q in np.arange(pr*.9,hw*.85,1.):
                X,Y=int(ix+q*np.cos(t)-x0),int(iy+q*np.sin(t)-y0)
                if not(0<=X<c.shape[1] and 0<=Y<c.shape[0]): break
                if w[Y,X]: D.append(q); break
        ir=float(np.clip(np.median(D) if len(D)>5 else pr*1.5,pr*1.05,pr*2.4)); disc=np.hypot(xx-ix,yy-iy)<ir; iris=disc&(np.abs(c-sk).sum(-1)>sm*.42)
        lb,n=nd.label(w); touch=np.bincount(lb[nd.binary_dilation(disc,iterations=3)],minlength=n+1); sz=np.bincount(lb.ravel(),minlength=n+1); k=np.isin(lb,[i for i in range(1,n+1) if touch[i]>3 and sz[i]>hw*hw*.03])
        p=np.argwhere((k|iris)&(np.hypot(xx-ix,yy-iy)<hw*2.1)); h=p[ConvexHull(p).vertices]; im=Image.new("L",(c.shape[1],c.shape[0])); ImageDraw.Draw(im).polygon([(int(q[1]),int(q[0])) for q in h],fill=1,outline=1); op=np.asarray(im)>0
        cols=np.where(op.any(0))[0]; top=op.argmax(0)+y0; bot=op.shape[0]-1-op[::-1].argmax(0)+y0; cx=(cols[0]+cols[-1])/2+x0; cy=(top[cols].min()+bot[cols].max())/2; hw=max(8,(cols[-1]-cols[0])/2)
    q=np.linspace(cols[0],cols[-1],9).round().astype(int); return dict(up=[[int(i+x0),int(top[i])] for i in q],lo=[[int(i+x0),int(bot[i])+1] for i in q],iris=[round(ix,1),round(iy,1),round(ir,1)])
def mouth(a,x0,y0,x1,y1):
    """兩個嘴角之間：閉著＝最暗的那條線；開著＝暗處與牙齒的上下緣"""
    hw=(x1-x0)/2; q=np.linspace(x0+2,x1-2,25); L=a.mean(-1); S,_=hsv(a); up=[];lo=[]
    for x in q:
        u=(x-x0)/(x1-x0); ym=y0+(y1-y0)*u; r=np.arange(int(ym-hw*.34),int(ym+hw*.45)); col=L[r,int(x)-1:int(x)+2].mean(1); ref=np.percentile(col,75); k=int(np.argmin(col+np.abs(r-ym)*ref*.25/hw)); dk=(col<ref*.56)
        i=j=k
        while dk[k] and i>0 and (dk[i-1] or (S[r[i-1],int(x)]<.3 and col[i-1]>ref*.8)): i-=1
        while dk[k] and j<len(r)-1 and (dk[j+1] or (S[r[j+1],int(x)]<.3 and col[j+1]>ref*.8)): j+=1
        up.append(r[i]); lo.append(r[j]+(1 if j>i else 0))
    up,lo=(nd.median_filter(np.array(v,float),5) for v in(up,lo)); t=(q-q.mean())/hw
    if np.median(lo-up)<max(3,hw*.06): c=np.polyval(np.polyfit(t,(up+lo)/2,3),t); up=lo=c
    f=lambda v:[[round(float(q[i]),1),round(float(v[i]),1)] for i in range(0,25,3)]
    return dict(up=[[x0,y0]]+f(up)+[[x1,y1]],lo=[[x0,y0]]+f(lo)+[[x1,y1]])
def fit(path,lm):
    a=np.asarray(Image.open(path).convert("RGB")).astype(np.float32); hp=os.path.splitext(path)[0]+".hint.json"; h=json.load(open(hp)) if os.path.exists(hp) else {}
    if lm and "leftEye" in lm:
        if "eyes" not in h:      # hint 有寫就照 hint（側臉只寫看得見的那一隻）
            P=[np.array(lm[k]) for k in("leftEye","rightEye")]; h["eyes"]=[[float(p[:,0].mean()),float(p[:,1].mean()),float(np.ptp(p[:,0])/2)] for p in P]
        if "mouth" not in h and "outerLips" in lm: p=sorted(lm["outerLips"]); h["mouth"]=[*p[0],*p[-1]]
    if not h.get("eyes"): return None
    E=[e for e in(eye(a,*e) for e in h["eyes"]) if e]
    if not E: return None
    xs=[p[0] for e in E for p in e["up"]]; ey=np.mean([e["iris"][1] for e in E]); ew=np.mean([e["up"][-1][0]-e["up"][0][0] for e in E]); ex=(min(xs)+max(xs))/2; span=max(xs)-min(xs)
    o=dict(image=os.path.basename(path),eyes=E,lid=dict(hb=h.get("lid",round(ew*.34)),k=round(ew*.14)),gaze=h.get("gaze",round(ew*.05,1)),brow=[[float(np.mean([p[0] for p in e["up"]])),float(min(p[1] for p in e["up"])-ew*.42),float(ew*.8),float(ew*.27)] for e in E])
    if h.get("mouth") and not h.get("silent"):
        x0,y0,x1,y1=h["mouth"]; m=mouth(a,x0,y0,x1,y1) if "lips" not in h else h["lips"]; hw=(x1-x0)/2; my=(y0+y1)/2; d=my-ey; o["mouth"]=dict(m,cx=(x0+x1)/2,hw=hw,nose=h.get("nose",d*.2),lip=hw*.37,chin=h.get("chin",d*.42),amp=h.get("amp",min(hw*.55,d*.2)))
        if "wide" in h: o["mouth"]["wide"]=h["wide"]
    else: d=span*.95; my=ey+d
    o["head"]=h.get("head",[round(float(ex)),round(float(ey+d*.18)),round(float(span*.64)),round(float(d*1.35))]); o["neck"]=h.get("neck",[o["head"][0],round(float(my+d*.65))]); return o
def face_path(p): return os.path.splitext(p)[0]+".face.json"
def run(paths,redo=False):
    todo=[p for p in paths if redo or not os.path.exists(face_path(p))]; L=landmarks(todo) if todo else {}; bad=[]
    for p in todo:
        f=fit(p,L.get(os.path.basename(p)))
        if f: json.dump(f,open(face_path(p),"w"),ensure_ascii=False)
        else: bad.append(p)
    return bad
if __name__=="__main__":
    av=sys.argv[1:]; chk=av.pop(av.index("--check")+1) if "--check" in av else None; P=[x for x in av if not x.startswith("--")]; bad=run(P,"--redo" in av)
    for b in bad: print("找不到臉，請寫 hint：",b)
    if chk:
        T=[]
        for p in P:
            if p in bad: continue
            f=json.load(open(face_path(p))); im=Image.open(p).convert("RGB"); x,y,rx,ry=f["head"]; b=[int(x-rx*1.1),int(y-rx*1.1),int(x+rx*1.1),int(y+rx*1.4)]; k=600/(b[2]-b[0]); c=im.crop(b).resize((600,int((b[3]-b[1])*k))); d=ImageDraw.Draw(c); g=lambda q:[((u-b[0])*k,(v-b[1])*k) for u,v in q]
            for e in f["eyes"]: d.line(g(e["up"]),fill="lime",width=2); d.line(g(e["lo"]),fill="cyan",width=2); i=e["iris"]; d.ellipse([*g([(i[0]-i[2],i[1]-i[2])])[0],*g([(i[0]+i[2],i[1]+i[2])])[0]],outline="magenta",width=2)
            if "mouth" in f: d.line(g(f["mouth"]["up"]),fill="lime",width=2); d.line(g(f["mouth"]["lo"]),fill="cyan",width=2)
            d.text((6,6),os.path.basename(p),fill="white"); T.append(c)
        if T:
            hh=max(t.height for t in T); o=Image.new("RGB",(600*min(5,len(T)),hh*-(-len(T)//5)))
            for i,t in enumerate(T): o.paste(t,(i%5*600,i//5*hh))
            o.save(chk,quality=88); print("總覽",chk)
