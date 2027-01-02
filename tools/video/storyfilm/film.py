"""故事短片（英文懸疑故事，3D 動畫電影風）：一份 story.py → 分鏡圖、配音、對嘴、小卡、字幕、成片。範例 example_story.py，做法見 README.md。
用法：~/ai-studio/comfyui/.venv/bin/python film.py <集資料夾> <指令>
  images          把畫好的圖收進 shots/，還沒畫的寫進 img.json（用 scripts/gen-batch.py 畫完再跑一次）
  fire            FIRE 裡的壁爐切圖寫進 fire.json（用 scripts/gen-wan-i2v.py 做完再跑一次，收進 fire/）
  voices          寫 vox.json（再用 voxcpm-env 跑 scripts/gen-voice-vox.py，AI_OUTPUT 設成集資料夾）
  times           片長、每張小卡的時間
  prep            對每個音的時間（phones.json）＋抓臉（faces.jpg 要看過）
  mix             混音、字幕（build/mix.wav、subs.zh-Hant.srt、subs.en.srt）
  sheet 圖 秒…    抽幾格拼一張
  all 成片.mp4    分 5 段同時算（用 tools/heavy.py 包起來排隊）
  meta 輸出.json  給 shorts-pilot 品管用的 cards、focus、narration
  heard 成片 輸出.json  從成片逐句聽寫，填進 narration 的 heard"""
import glob,importlib.util,json,math,os,shutil,subprocess,sys,time,wave,zlib
H0=os.path.dirname(os.path.abspath(__file__)); TF=os.path.join(os.path.dirname(H0),"talkface"); sys.path[:0]=[H0,TF]
U=os.path.expanduser; EP=os.path.abspath(U(sys.argv[1])); CMD=sys.argv[2] if len(sys.argv)>2 else "times"; W,H,FPS=1920,1080,30; SR=48000
sp=importlib.util.spec_from_file_location("story",EP+"/story.py"); S=importlib.util.module_from_spec(sp); sp.loader.exec_module(S)
SLOW=getattr(S,"SLOW",.9); J=lambda *a:os.path.join(EP,*a); g_=lambda n,d:getattr(S,n,d); SCREENS=g_("SCREENS",{}); os.makedirs(J("build"),exist_ok=True)
base=lambda s:SCREENS.get(s,{}).get("over",s)
def dur(p):
    with wave.open(p) as w: return w.getnframes()/w.getframerate()
def voice(w,en): return J("voice/lines",f"{w}_{zlib.crc32(en.encode()):08x}.wav")      # 用台詞命名：中間插一句不會配錯，改字就自動重錄
def timeline():
    """每句的開始結束。小卡至少停 4.6 秒；下一句換畫面就把停頓拉長。en 寫 "=台詞" ＝原速重播那一句、沒有字幕"""
    T=[];t=getattr(S,"LEAD_IN",.6);cards=[]
    for i,(s,w,en,zh,gap,c) in enumerate(S.L):
        re_=next(n for n,x in enumerate(S.L) if x[2]==en[1:]) if en.startswith("=") else None; src=S.L[re_] if re_ is not None else S.L[i]; k=re_ if re_ is not None else i; p=voice(w,src[2]); sl=1. if re_ is not None else SLOW*next((v for q,v in g_("PACE",{}).items() if src[2].startswith(q)),1)
        d=((dur(p) if os.path.exists(p) else .42*len(src[2].split())+.5)/sl) if w else 0; e=dict(i=i,k=k,shot=s,who=w,en=src[2],zh=src[3],t0=t,t1=t+d,end=t+d+gap,slow=sl,wav=p,replay=re_ is not None,card=c if isinstance(c,dict) else None,hi=(c.get("hi","") if isinstance(c,dict) else c or "").lower().split())
        if e["card"]:
            a=t+.35; b=a+min(8,max(4.6,(d+gap-.55)*1.15)); nx=S.L[i+1][0] if i+1<len(S.L) else None
            if cards and cards[-1]["end"]>a-.1: a=cards[-1]["end"]+.1; b=max(b,a+4.6)
            if nx!=s and b+.1>e["end"]: e["end"]=b+.1
            cards.append(dict(e["card"],start=a,end=b,i=i))
        T.append(e); t=e["end"]
    segs=[]
    for e in T:
        if segs and segs[-1]["shot"]==e["shot"]: segs[-1]["b"]=e["end"]
        else: segs.append(dict(shot=e["shot"],a=e["t0"],b=e["end"]))
    segs[0]["a"]=0; segs[-1]["b"]=t+.8
    for a,b in zip(segs,segs[1:]): a["b"]=b["a"]
    return T,segs,cards,t+.8
T,SEG,CARDS,END=timeline()
def shot_png(n): p=sorted(glob.glob(J("shots",n+"_0*.png"))); return p[-1] if p else None
if CMD=="times":
    print(f"片長 {END:.1f} 秒（{END/60:.1f} 分）、{sum(len(e['en'].split()) for e in T if not e['replay'])} 字、小卡 {len(CARDS)} 張＝每分鐘 {len(CARDS)/END*60:.1f}"); [print(f"{c['start']:6.1f}–{c['end']:6.1f}",c["head"]) for c in CARDS]; miss=sorted({base(s["shot"]) for s in SEG if not shot_png(base(s["shot"]))}); print("還缺的圖：",miss or "沒有"); sys.exit()
if CMD=="images":
    O=os.path.join(os.environ.get("AI_OUTPUT",U("~/Desktop/AI素材")),"images/story",os.path.basename(EP)); os.makedirs(J("shots"),exist_ok=True)      # 生好的圖收進來
    for p in glob.glob(O+"/*.png"):
        if not os.path.exists(J("shots",os.path.basename(p))): shutil.copy2(p,J("shots"))
    need=[k for k in S.IMAGES if not shot_png(k)]; json.dump({"root":"images","cfg":1,"style":"","suffix":"","jobs":[{"folder":"story/"+os.path.basename(EP),"name":k,"text":S.style(k)+", "+S.IMAGES[k],"seed":g_("SEEDS",{}).get(k,2002),"w":1920,"h":1088} for k in need]},open(J("img.json"),"w"),ensure_ascii=False,indent=1); print(len(need),"張：",need); sys.exit()
FIRE_TEXT=("A wood fire burns in the fireplace. The flames rise, flicker, split and curl upward continuously in a natural lively way, small sparks float up, glowing embers pulse softly on the logs. "
           "Everything else is completely still: the stones, the logs, the objects and the furniture do not move. Static locked camera, colors and lighting remain stable.")
if CMD=="fire":          # 切出壁爐那一塊 → fire.json；gen-wan-i2v.py 做完再跑一次就收進 fire/
    from PIL import Image
    O=os.path.join(os.environ.get("AI_OUTPUT",U("~/Desktop/AI素材")),"videos/story",os.path.basename(EP),"fire"); os.makedirs(J("fire"),exist_ok=True); jobs=[]
    for n,q in g_("FIRE",{}).items():
        v=J("fire",n+".mp4"); got=sorted(glob.glob(os.path.join(O,n+"_0*.mp4")))
        if not os.path.exists(v) and got: shutil.copy2(got[-1],v)
        if os.path.exists(v): continue
        x,y,z=q["box"]; Image.open(shot_png(n)).convert("RGB").crop((x,y,x+z,y+z)).resize((512,512),3).save(J("fire",n+".png"))
        jobs.append(dict(image=J("fire",n+".png"),name=n,folder=f"story/{os.path.basename(EP)}/fire",w=512,h=512,frames=81,seed=1,text=FIRE_TEXT))
    json.dump({"jobs":jobs},open(J("fire.json"),"w"),ensure_ascii=False,indent=1); print(len(jobs),"段：",[j["name"] for j in jobs]); sys.exit()
if CMD=="voices":
    jobs=[]; first={}; seen=set()
    for e in T:          # 每個人的第一句當參考聲音，整集才會是同一個人
        if e["who"] and os.path.exists(e["wav"]): first.setdefault(e["who"],e["wav"])
    for e in T:
        if not e["who"] or e["replay"] or os.path.exists(e["wav"]) or e["wav"] in seen: continue
        v=S.VOICES[e["who"]]; seen.add(e["wav"]); j=dict(name=os.path.basename(e["wav"])[:-4],text=e["en"],seed=100+e["i"])
        if "ref" in v: j["ref"]=v["ref"]
        elif e["who"] in first: j["ref"]=first[e["who"]]
        else: j.update(v); first[e["who"]]=j["name"]
        jobs.append(j)
    json.dump({"folder":"lines","jobs":jobs},open(J("vox.json"),"w"),ensure_ascii=False,indent=1); print(len(jobs),"句"); sys.exit()
ON=lambda n:[e for e in T if e["who"] and base(e["shot"])==n]
def speaker(n): return next((w for w,pre in S.FACES.items() if n.startswith(pre)),None)          # FACES＝{"V":"nora"}：圖名開頭 → 誰的臉
DUO=g_("DUO",{}); DS=1024
def duo_png(n,w): return J("shots",f"{n}@{w}.png")
if CMD=="prep":
    import fit
    from PIL import Image
    for n,B in DUO.items():
        for w,(x,y,z) in B.items():
            if not os.path.exists(duo_png(n,w)): Image.open(shot_png(n)).convert("RGB").crop((x,y,x+z,y+z)).resize((DS,DS),Image.LANCZOS).save(duo_png(n,w))
    json.dump([dict(id=e["i"],wav=e["wav"],en=e["en"]) for e in T if e["who"] and not e["replay"]],open(J("build/lines.json"),"w")); subprocess.run([U("~/ai-studio/sfx-env/bin/python"),TF+"/phones.py",J("build/lines.json"),J("build/phones.json")],check=True,stdout=subprocess.DEVNULL)
    P=[shot_png(n) for n in sorted({base(s["shot"]) for s in SEG}) if speaker(n) and n not in g_("NOFACE",()) and shot_png(n)]+[duo_png(n,w) for n,B in DUO.items() for w in B]; subprocess.run([sys.executable,TF+"/fit.py",*P,"--check",J("build/faces.jpg")],check=True); sys.exit()
def ts(t): t=round(t*1000); return f"{t//3600000:02d}:{t//60000%60:02d}:{t//1000%60:02d},{t%1000:03d}"
if CMD=="mix":
    import numpy as np
    N=int(END*SR)+SR; v=np.zeros(N,np.float32); m=np.zeros(N,np.float32); act=np.zeros(N,np.float32)
    def load(p,af): return np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",p,"-af",af,"-f","f32le","-ac","1","-ar",str(SR),"-"],capture_output=True,check=True).stdout,np.float32).copy()
    for e in T:
        if not e["who"]: continue
        k=next((v for q,v in g_("PITCH",{}).items() if e["en"].startswith(q)),0); y=load(e["wav"],f"atempo={e['slow']},highpass=f=70"+(f",rubberband=pitch={2**(k/12):.4f}:formant=preserved" if k else "")); l=np.abs(y)>.01; y*=10**(-19/20)/(np.sqrt(np.mean(y[l]**2)) if l.any() else 1); i=int(e["t0"]*SR); y=y[:N-i]; v[i:i+len(y)]+=y; act[int(max(0,e["t0"]-.3)*SR):int((e["t1"]+.4)*SR)]=1
    for f,a,b in S.MUSIC:       # (檔, 從哪個畫面開始, 到哪個畫面開始)；None＝頭或尾。不夠長就自己接一次（交叉淡化 3 秒）
        t0=0 if a is None else next(s["a"] for s in SEG if s["shot"]==a)-1; t1=END if b is None else next(s["a"] for s in SEG if s["shot"]==b)+1; y=load(U(f) if os.path.isabs(U(f)) else J(f),"anull"); n=int((t1-t0)*SR); x=3*SR; r=np.linspace(0,1,x,dtype=np.float32)
        while len(y)<n: y=np.concatenate([y[:-x],y[-x:]*(1-r)+y[:x]*r,y[x:]])
        y=y[:n].copy(); y[:SR]*=np.linspace(0,1,SR); y[-x:]*=1-r; i=int(t0*SR); m[i:i+n]+=y[:N-i]
    k=int(.35*SR); c=np.cumsum(np.insert(act,0,0)); act=np.concatenate([np.zeros(k//2),(c[k:]-c[:-k])/k,np.zeros(N)])[:N]; o=v+m*10**((-5-9*act)/20); o/=max(1,np.abs(o).max()/.98)          # 說話時配樂多壓 9 dB
    with wave.open(J("build/raw.wav"),"wb") as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR);w.writeframes((o*32767).astype(np.int16).tobytes())
    r=subprocess.run(["ffmpeg","-hide_banner","-i",J("build/raw.wav"),"-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"],capture_output=True,text=True).stderr; I=float(json.loads(r[r.rindex("{"):r.rindex("}")+1])["input_i"])
    subprocess.run(["ffmpeg","-v","error","-y","-i",J("build/raw.wav"),"-af",f"volume={-12.9-I:.2f}dB,aresample=192000,alimiter=limit=0.82:level=disabled,aresample=48000","-ac","2",J("build/mix.wav")],check=True)
    for k,f in(("zh","zh-Hant"),("en","en")): open(J(f"subs.{f}.srt"),"w").write("".join(f"{n}\n{ts(e['t0'])} --> {ts(min(e['end'],e['t1']+1))}\n{e[k]}\n\n" for n,e in enumerate([e for e in T if e["who"] and not e["replay"]],1)))
    print(f"混音好了，{END:.1f} 秒"); sys.exit()
if CMD=="meta":
    json.dump(dict(format="story",level=g_("LEVEL",""),theme=g_("THEME",""),focus=dict(form=S.FOCUS,reveal=next((c["start"] for c in CARDS if c.get("focus")),0)),cards=[dict(head=c["head"].replace("*",""),start=round(c["start"],2),end=round(c["end"],2),focus=bool(c.get("focus")),kind=c["k"],gse=c.get("gse")) for c in CARDS],narration=[dict(start=round(e["t0"],2),end=round(e["t1"],2),text=e["en"],heard="") for e in T if e["who"]]),open(U(sys.argv[3]),"w"),ensure_ascii=False,indent=1); print("寫好",sys.argv[3]); sys.exit()
if CMD=="heard":
    import tempfile
    film,out=U(sys.argv[3]),U(sys.argv[4]); m=json.load(open(out)); d=tempfile.mkdtemp(); fs=[]
    subprocess.run(["ffmpeg","-v","error","-i",film,"-vn","-ac","1","-ar","16000",d+"/a.wav"],check=True); a=wave.open(d+"/a.wav"); raw=a.readframes(a.getnframes()); z=bytes(16000)
    for n,r in enumerate(m["narration"]):
        fs.append(f"{d}/{n:03d}.wav")
        with wave.open(fs[-1],"wb") as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(z+raw[int(max(0,r["start"]-.15)*16000)*2:int((r["end"]+.2)*16000)*2]+z)
    subprocess.run(["whisper-cli","-m",U("~/ai-studio/models-ears/ggml-large-v3-turbo-q8_0.bin"),"-l","en","-nt","-np","-otxt",*fs],check=True,capture_output=True)
    for r,p in zip(m["narration"],fs): r["heard"]=" ".join(open(p+".txt").read().split())
    json.dump(m,open(out,"w"),ensure_ascii=False,indent=1); shutil.rmtree(d); print(len(fs),"句聽寫好"); sys.exit()
if CMD=="all":
    out=U(sys.argv[3]); n=5; t=time.time(); q=[round(END*FPS*i/n)/FPS for i in range(n+1)]; ps=[subprocess.Popen([sys.executable,__file__,EP,"part",str(q[i]),str(q[i+1]),J(f"build/p{i}.mp4")]) for i in range(n)]
    if any([p.wait() for p in ps]): sys.exit("有一段沒算完")
    open(J("build/l.txt"),"w").write("".join(f"file 'p{i}.mp4'\n" for i in range(n))); subprocess.run(["ffmpeg","-v","error","-n","-f","concat","-i",J("build/l.txt"),"-i",J("build/mix.wav"),"-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","192k","-t",str(END),"-movflags","+faststart",out],check=True); print(f"{END:.0f} 秒影片，算 {time.time()-t:.0f} 秒"); sys.exit()
# ---------- 畫面 ----------
import numpy as np,torch,torch.nn.functional as F
from PIL import Image,ImageDraw,ImageFont
import fx,rig,cards
torch.set_num_threads(2); PH={int(k):v for k,v in json.load(open(J("build/phones.json"))).items()} if os.path.exists(J("build/phones.json")) else {}
AV="/System/Library/Fonts/Avenir Next.ttc"; f=lambda s,i=0:ImageFont.truetype(AV,s,index=i); serif=lambda s:ImageFont.truetype("/System/Library/Fonts/Supplemental/Iowan Old Style.ttc",s); AMB=(255,196,92); INK=(30,34,50); PAP=(252,246,230,245)
ease=lambda x:(lambda x:x*x*(3-2*x))(min(max(x,0),1))
def blend(fr,lay,x,y,a=1.): h,w=lay.shape[:2]; al=lay[...,3:4]/255*a; r=fr[y:y+h,x:x+w]; r[:]=r*(1-al)+lay[...,:3]*al
_s={}
def sub(e):
    if e["i"] in _s: return _s[e["i"]]
    im=Image.new("RGBA",(W,250)); d=ImageDraw.Draw(im); fo=f(54,2); ws=e["en"].split(); ln=lambda x:d.textlength(" ".join(x),font=fo); ls=[ws]
    if ln(ws)>1500: b=min(range(1,len(ws)),key=lambda n:abs(ln(ws[:n])-ln(ws[n:]))); ls=[ws[:b],ws[b:]]
    y=235-66*len(ls); mw=max(map(ln,ls)); sh=Image.new("L",im.size,0); ImageDraw.Draw(sh).rounded_rectangle([W/2-mw/2-40,y-14,W/2+mw/2+40,y+66*len(ls)+8],18,fill=165); im.paste((8,12,24,255),(0,0),sh); im.putalpha(sh); d=ImageDraw.Draw(im)
    for l in ls:
        x=W/2-ln(l)/2
        for w in l: d.text((x,y),w,font=fo,fill=AMB if w.lower().strip(".,?!'\"") in e["hi"] else (250,248,242)); x+=d.textlength(w+" ",font=fo)
        y+=66
    _s[e["i"]]=np.asarray(im).astype(np.float32); return _s[e["i"]]
_i={};K={}
def src(n):
    if n not in _i:
        p=shot_png(n); a=np.asarray(Image.open(p).convert("RGB")) if p else np.full((1088,1920,3),60,np.uint8); _i[n]=torch.from_numpy(a.astype(np.float32)).permute(2,0,1)[None]
        if len(_i)>5: _i.pop(next(iter(_i)))
    return _i[n]
def talker(n):
    if n not in K:
        w=speaker(n); K[n]=None
        if w and n not in g_("NOFACE",()) and shot_png(n): E=ON(n); K[n]=rig.Talker(shot_png(n),[(e["t0"],PH[e["k"]],e["slow"]) for e in E if e["who"]==w and e["k"] in PH],[e["t1"] for e in E if e["who"]!=w],seed=sum(map(ord,n)),end=END+5)
    return K[n]
def duo(n):
    if "2:"+n not in K: E=ON(n); K["2:"+n]=[(b,rig.Talker(duo_png(n,w),[(e["t0"],PH[e["k"]],e["slow"]) for e in E if e["who"]==w and e["k"] in PH],[e["t1"] for e in E if e["who"]!=w],seed=sum(map(ord,n+w)),end=END+5)) for w,b in DUO[n].items()]
    return K["2:"+n]
_fire={}
def fire(im,n,tt):
    """火焰短片貼回原圖：FIRE={"finch":{"box":(x,y,邊長),"at":(中心x,y,半寬,半高)}}，短片放 fire/<圖名>.mp4，頭尾交叉淡化成循環"""
    q=S.FIRE[n]; x,y,z=q["box"]
    if n not in _fire:
        raw=subprocess.run(["ffmpeg","-v","error","-i",J("fire",n+".mp4"),"-vf",f"scale={z}:{z}:flags=lanczos","-f","rawvideo","-pix_fmt","rgb24","-"],capture_output=True,check=True).stdout; c=np.frombuffer(raw,np.uint8).reshape(-1,z,z,3).astype(np.float32)[4:]; X=14; L=len(c)-X
        w=np.linspace(0,1,X,dtype=np.float32)[:,None,None,None]; c=np.concatenate([c[L:]*(1-w)+c[:X]*w,c[X:L]]); Y_,X_=np.mgrid[y:y+z,x:x+z].astype(np.float32); cx,cy,rx,ry=q["at"]; d=np.sqrt(((X_-cx)/rx)**2+((Y_-cy)/ry)**2); m=np.clip((1.12-d)/.3,0,1); ed=np.minimum.reduce([X_-x if x>0 else X_*0+99,x+z-1-X_ if x+z<1920 else X_*0+99,Y_-y if y>0 else X_*0+99,y+z-1-Y_ if y+z<1088 else X_*0+99]); m*=np.clip(ed/12,0,1)
        for a,b,ca,cb in q.get("keep",()): m*=1-np.exp(-(((X_-a)/ca)**2+((Y_-b)/cb)**2)**6)      # 擋在火前面、不能動的東西
        base=src(n)[0,:,y:y+z,x:x+z].permute(1,2,0).numpy(); k=m>.5; a_=c[:,k]; mu,sd=a_.mean((0,1)),a_.std((0,1)); mb,sb=base[k].mean(0),base[k].std(0); _fire[n]=(np.clip((c-mu)*np.clip(sb/sd,.6,1.15)+mb,0,255).astype(np.float32),m[...,None])      # 顏色對回原圖，不然 AI 影片會太濃
    c,m=_fire[n]; p=(tt*24)%len(c); i=int(p); u=p-i; k=c[i]*(1-u)+c[(i+1)%len(c)]*u; im=im.clone(); b=im[0,:,y:y+z,x:x+z].permute(1,2,0).numpy(); im[0,:,y:y+z,x:x+z]=torch.from_numpy(b*(1-m)+k*m).permute(2,0,1); return im
gy,gx=torch.meshgrid(torch.linspace(-1,1,H),torch.linspace(-1,1,W),indexing="ij")
def shot(k,tt):
    s=SEG[k]; n=base(s["shot"]); u=(tt-s["a"])/max(s["b"]-s["a"],.1); C=g_("CAM",{}); m=C.get(s["shot"]) or C.get(n) or ((1.02,1.10,0,0,0,-.02) if k%2 else (1.10,1.02,0,-.02,0,0)); z=m[0]+(m[1]-m[0])*u; lim=1-1/z; cx,cy=(max(-lim,min(lim,m[2+q]+(m[4+q]-m[2+q])*u)) for q in(0,1))
    X=(gx/z+cx+1)*959.5; Y=(gy/z*(1080/1088)+cy+1)*543.5; dx=torch.zeros_like(X); dy=torch.zeros_like(X); t=talker(n); E=S.FX.get(n,{}) if hasattr(S,"FX") else {}
    for q,b in enumerate(E.get("body",())): fx.sway(b,q,X,Y,tt,dx,dy)
    if not os.path.exists(J("fire",n+".mp4")):
        for b in E.get("flame",()): fx.flame(b,X,Y,tt,dx,dy)
    im=src(n)
    if t: a,b=t.offset(X,Y,tt); dx-=a; dy-=b; im=torch.from_numpy(t.still(tt)).permute(2,0,1)[None]
    if n in g_("FIRE",{}) and os.path.exists(J("fire",n+".mp4")): im=fire(im,n,tt)
    if n in DUO:
        im=im.clone()
        for (x,y,z),k in duo(n):
            f_=torch.from_numpy(k.still(tt)).permute(2,0,1)[None]; f_=F.interpolate(f_,(z,z),mode="area" if z<DS else "bilinear")[0]; o_=F.interpolate(torch.from_numpy(k.face.a).permute(2,0,1)[None],(z,z),mode="area" if z<DS else "bilinear")[0]; im[0,:,y:y+z,x:x+z]+=f_-o_        # 只加上有變的地方，接縫看不到
            q=DS/z; in_=((X>x)&(X<x+z)&(Y>y)&(Y<y+z)).float(); a,b=k.offset((X-x)*q,(Y-y)*q,tt); dx-=a/q; dy-=b/q
    fr=F.grid_sample(im,torch.stack([(X+dx)/959.5-1,(Y+dy)/543.5-1],-1)[None],mode="bilinear",align_corners=True,padding_mode="border")[0].permute(1,2,0).numpy().copy()
    return fx.after(fr,(z,cx,cy),tt,[(x,y,rx*4,.09) for x,y,rx,ry in E.get("flame",())]+list(E.get("glow",())),E.get("steam",()),E.get("window"),E.get("snow",False))
def rich(d,x,y,t,fo):
    for w in t.split(): h=w.startswith("*"); w=w.replace("*",""); d.text((x,y),w,font=fo,fill=(200,80,20) if h else INK); x+=d.textlength(w+" ",font=fo)
def screen(k,tt,fr):
    s=SEG[k]; q=SCREENS.get(s["shot"],{}); kind=q.get("kind"); lt=tt-s["a"]
    if not kind: return
    im=Image.new("RGBA",(W,H)); d=ImageDraw.Draw(im); cl=lambda t:t.replace("*","")
    if kind=="title": a=int(255*ease(lt/.5)); x,y=q.get("at",(1180,190)); d.text((x,y),q["main"],font=serif(150),fill=(255,244,220,a),anchor="mm"); d.text((x,y+125),q["sub"],font=f(50,7),fill=(255,206,120,a),anchor="mm")
    if kind=="quiz":
        d.rectangle([955,0,965,H],fill=PAP)
        for x,(t,nm) in zip((480,1440),q["sides"]):
            z=62
            while d.textlength(cl(t),font=f(z,2))>740: z-=2
            d.rounded_rectangle([x-400,60,x+400,250],26,fill=PAP); rich(d,x-d.textlength(cl(t),font=f(z,2))/2,84,t,f(z,2)); d.text((x,206),nm,font=f(40,7),fill=(90,90,105),anchor="mm")
        n=q.get("seconds",5); r=tt-[e for e in T if e["shot"]==s["shot"]][-1]["t1"]
        if 0<=r<n: d.ellipse([W/2-105,H/2-45,W/2+105,H/2+165],fill=(8,12,24,235)); d.arc([W/2-95,H/2-35,W/2+95,H/2+155],-90,-90+360*(1-r%1),fill=AMB,width=12); d.text((W/2,H/2+58),str(n-int(r)),font=f(120,0),fill=(255,248,235),anchor="mm")
    if kind=="recap": d.rounded_rectangle([110,70,1120,350],28,fill=PAP); rich(d,160,100,q["line"],f(92 if d.textlength(cl(q["line"]),font=f(92,2))<900 else 68,2)); d.text((162,240),q["note"],font=f(52,7),fill=(90,90,105))
    if kind=="say" and tt>[e for e in T if e["shot"]==s["shot"]][-1]["t1"]+.15: d.rounded_rectangle([W/2-210,90,W/2+210,200],55,fill=(200,80,20,245)); d.text((W/2,145),"Your turn",font=f(58,0),fill=(255,250,240),anchor="mm")
    if kind=="replay": d.rounded_rectangle([60,60,660,150],45,fill=(20,112,104,240)); d.text((360,105),"Natural speed: just listen",font=f(40,2),fill=(255,252,244),anchor="mm")
    blend(fr,np.asarray(im).astype(np.float32),0,0)
VERT=g_("VERTICAL",False); VW,VH,PH_=1080,1920,1400; HK=g_("HOOK",()); _v={}          # 直式：上面 1400 是畫面（從橫的裁 833 寬），下面放字幕，最底 380 留給 Shorts 的按鈕
def vtext(key,lines,size,w=940,box=None,fill=(255,250,240)):
    """置中的幾行大字（自動縮到放得下），*字* 會上色；回傳圖層"""
    if key in _v: return _v[key]
    d0=ImageDraw.Draw(Image.new("L",(8,8))); z=size
    while max(d0.textlength(l.replace("*",""),font=f(z,0)) for l in lines)>w: z-=2
    fo=f(z,0); lh=int(z*1.22); im=Image.new("RGBA",(VW,lh*len(lines)+50)); d=ImageDraw.Draw(im); mw=max(d.textlength(l.replace("*",""),font=fo) for l in lines)
    if box: d.rounded_rectangle([VW/2-mw/2-36,0,VW/2+mw/2+36,lh*len(lines)+36],26,fill=box)
    for i,l in enumerate(lines):
        x=VW/2-d.textlength(l.replace("*",""),font=fo)/2
        for t in l.split(): h=t.startswith("*"); t=t.replace("*",""); d.text((x,12+i*lh),t,font=fo,fill=AMB if h else fill); x+=d.textlength(t+" ",font=fo)
    _v[key]=np.asarray(im).astype(np.float32); return _v[key]
def vlines(t,hi,size,w=960):
    """一句字幕折成最多三行"""
    fo=f(size,0); d=ImageDraw.Draw(Image.new("L",(8,8))); o=[]; c=""
    for q in t.split():
        if d.textlength((c+" "+q).strip().replace("*",""),font=fo)>w: o.append(c); c=""
        c=(c+" "+("*"+q if q.lower().strip(".,?!'\"") in hi else q)).strip()
    return o+[c]
def vstack(names,u):
    """兩個人的特寫上下並排（STACK={"圖名":(臉中心x,y,取景寬)}），慢慢推近；回傳 1080×1400"""
    o=np.zeros((PH_,VW,3),np.float32); h=PH_//2
    for i,n in enumerate(names):
        cx,cy,w=g_("STACK",{})[n]; w*=1-.05*u; hh=w*h/VW; x=max(0,min(W-w,cx-w/2)); y=max(0,min(1088-hh,cy-hh/2)); im=Image.open(shot_png(n)).convert("RGB")
        o[i*h:(i+1)*h]=np.asarray(im.resize((VW,h),Image.LANCZOS,box=(x,y,x+w,y+hh)),np.float32)
    o[h-4:h+4]=(246,240,226); return o
def vframe(tt):
    k=next((i for i,s in enumerate(SEG) if s["a"]<=tt<s["b"]),len(SEG)-1); s=SEG[k]; n=base(s["shot"]); q=SCREENS.get(s["shot"],{}); fr=shot(k,tt); cw=round(H*VW/PH_); cx=g_("CROP",{}).get(s["shot"],g_("CROP",{}).get(n,.5))*W; x0=int(max(0,min(W-cw,cx-cw/2)))
    im=vstack(q["stack"],min(1,(tt-s["a"])/max(.1,s["b"]-s["a"]))) if q.get("stack") else np.asarray(Image.fromarray(np.clip(fr[:,x0:x0+cw],0,255).astype(np.uint8)).resize((VW,PH_),Image.LANCZOS)).astype(np.float32); o=np.empty((VH,VW,3),np.float32); o[:]=np.asarray(Image.fromarray(np.clip(im[PH_//2:],0,255).astype(np.uint8)).resize((12,16),Image.BOX).resize((VW,VH),Image.BICUBIC),np.float32)*.28+np.array((8,11,20)); g=np.clip((PH_-np.arange(PH_))/130,0,1)[:,None,None]; o[:PH_]=im*g+o[:PH_]*(1-g)
    if HK and tt<g_("HOOK_SEC",4.2): blend(o,vtext("hook",HK,92,box=(12,18,36,235)),0,g_("HOOK_Y",150),min(1,(g_("HOOK_SEC",4.2)-tt)/.25))
    if q.get("big"): blend(o,vtext("b"+s["shot"],q["big"],q.get("size",92),box=(12,18,36,235)),0,q.get("y",150),ease((tt-s["a"])/.25))
    for z,(ls,y) in enumerate(q.get("quotes",())): blend(o,vtext(f"q{z}"+s["shot"],ls,q.get("size",84),box=(12,18,36,235)),0,y,ease((tt-s["a"])/.25))          # 每人一句，放在自己那一格下緣
    cnt=False
    if q.get("count"):
        r=tt-[e for e in T if e["shot"]==s["shot"]][-1]["t1"]; c=q["count"]
        if 0<=r<c: cnt=q.get("cy",620)>1200; L_=vtext(f"n{int(r)}",[str(c-int(r))],210,box=(12,18,36,220)); blend(o,L_,0,q.get("cy",620))
    for e in T:
        if not cnt and e["who"] and not e["replay"] and e["t0"]-.05<=tt<min(e["end"],e["t1"]+.5): L_=vtext(f"s{e['i']}",vlines(e["en"],e["hi"],58),58,w=990); blend(o,L_,0,1330)
    for c in CARDS:
        if c["start"]<=tt<c["end"]:
            if c["i"] not in CL: a=Image.fromarray(np.clip(cards.card(c["k"],c["head"],c["note"],c.get("ex"),c.get("line")),0,255).astype(np.uint8)); CL[c["i"]]=np.asarray(a.resize((int(a.width*1.3),int(a.height*1.3)),Image.LANCZOS)).astype(np.float32)
            z=ease((tt-c["start"])/.3); blend(o,CL[c["i"]],(VW-CL[c["i"]].shape[1])//2,g_("CARD_Y",130)+int(20*(1-z)),z*min(1,(c["end"]-tt)/.2))
    return np.clip(o,0,255).astype(np.uint8)
CL={}
def frame(tt):
    if VERT: return vframe(tt)
    k=next((i for i,s in enumerate(SEG) if s["a"]<=tt<s["b"]),len(SEG)-1); fr=shot(k,tt); t=tt-SEG[k]["a"]
    if k and t<.35 and base(SEG[k]["shot"])!=base(SEG[k-1]["shot"]): u=ease(t/.35); fr=shot(k-1,tt)*(1-u)+fr*u
    screen(k,tt,fr)
    for e in T:
        if e["who"] and not e["replay"] and e["t0"]-.1<=tt<min(e["end"],e["t1"]+1.2)-.05: blend(fr,sub(e),0,H-290,min(1,(tt-e["t0"]+.1)/.15))
    for c in CARDS:
        if c["start"]<=tt<c["end"]:
            if c["i"] not in CL: CL[c["i"]]=cards.card(c["k"],c["head"],c["note"],c.get("ex"),c.get("line"))
            s=ease((tt-c["start"])/.3); blend(fr,CL[c["i"]],56 if c.get("left") else W-cards.W-56,56+int(20*(1-s)),s*min(1,(c["end"]-tt)/.2))
    return np.clip(fr*max(0,min(1,tt/.5,(END-tt)/.9)),0,255).astype(np.uint8)
if CMD=="sheet":
    c,w_,h_=(6,324,576) if VERT else (3,640,360); A=[Image.fromarray(frame(float(x))).resize((w_,h_),3) for x in sys.argv[4:]]; o=Image.new("RGB",(c*w_,h_*-(-len(A)//c))); [o.paste(w,(i%c*w_,i//c*h_)) for i,w in enumerate(A)]; o.save(U(sys.argv[3]),quality=90)
if CMD=="part":
    a,b,out=float(sys.argv[3]),float(sys.argv[4]),sys.argv[5]; p=subprocess.Popen(["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{VW}x{VH}" if VERT else f"{W}x{H}","-r",str(FPS),"-i","-","-c:v","libx264","-preset","medium","-crf","18","-pix_fmt","yuv420p",out],stdin=subprocess.PIPE)
    for k in range(round(a*FPS),round(b*FPS)): p.stdin.write(frame(k/FPS).tobytes())
    p.stdin.close(); sys.exit(p.wait())
