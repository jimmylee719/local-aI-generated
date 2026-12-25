"""把算好的格子疊上 HUD（名稱、速度、一圈時間、對數時間尺、字幕），接成影片。comp.py <輸出> [起秒 迄秒]；stills: comp.py x.png --at 秒"""
import re,json,os,sys,math,subprocess,glob
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from script import R,lap,C
FPS=60; TL=json.load(open("timeline.json")); S={x["id"]:x for x in TL}; REC={r[0]:r for r in R}; W,H=1920,1080
IMPACT="/System/Library/Fonts/Supplemental/Impact.ttf"; DIN="/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
F=lambda p,s:ImageFont.truetype(p,s); fN=F(IMPACT,62); fT=F(IMPACT,104); fS=F(DIN,40); fL=F(DIN,26); fK=F(DIN,24); fC=F(DIN,42)
KIND=dict(fogg="FICTION",nautilus="FICTION",shell="FICTION",nerve="INSIDE YOU",fiber="VIRTUAL"); COL=dict(FICTION=(255,190,70),REAL=(120,225,255)); COL["INSIDE YOU"]=(255,130,150); COL["VIRTUAL"]=(190,150,255)
ids=[r[0] for r in R if r[1]]; sec={i:C/REC[i][2]*3600 for i in ids}
parts=[]                       # (起始格, 資料夾清單, 片內起始格)
G=dict(road=["intro","sr71"],orbit=["iss","parker"],globe=["fiber","outro"]); st={k:int(round(S[v[0]]["start"]*FPS)) for k,v in G.items()}; END=int(round((TL[-1]["start"]+TL[-1]["dur"])*FPS)); TZ=int(4.6*FPS)
idx={}
for d in glob.glob("F_*"):
    k=d[2:].rstrip("012")
    for f in os.listdir(d): n=int(f[1:6]); idx[(0 if k=="teaser" else st[k])+n]=os.path.join(d,f)
CUTS=[(TZ,14),(st["orbit"],16),(st["globe"],16)]     # 白閃轉場
def ax(s): a,b=math.log10(6e9),math.log10(.08); return 130+(W-260)*(math.log10(s)-a)/(b-a)
def ez(x): x=max(0,min(1,x)); return 1-(1-x)**3
def shadow(d,xy,t,f,c,a="la"):
    if len(c)>3 and c[3]<6: return                  # 全透明的字會在底部漸層上挖洞，變成鬼影
    d.text((xy[0]+2,xy[1]+3),t,font=f,fill=(0,0,0,int(170*(c[3] if len(c)>3 else 255)/255)),anchor=a); d.text(xy,t,font=f,fill=c,anchor=a)
NUM=[("forty thousand kilometers","40,000 kilometers"),("sixteen racers","16 racers"),("ninety-five years","95 years"),("fifty meters","50 meters"),("eighteen seventy-two","1872"),("eighty days","80 days"),("forty-five kilometers","45 kilometers"),("thirty-seven days","37 days"),("fifty miles","50 miles"),("twenty-one days","21 days"),("one hundred and four.","104 km/h."),("sixteen days","16 days"),("three hundred and eighty-nine.","389 km/h."),("Four days and seven hours","4 days and 7 hours"),("a hundred and twenty meters","120 meters"),("six hundred and three.","603 km/h."),("nineteen ninety-seven","1997"),("thirty-three hours","33 hours"),("eleven hours","11 hours"),("eighteen sixty-five","1865"),("sixty minutes, fifty-two seconds","60 minutes, 52 seconds"),("sixty minutes, sixteen seconds","60 minutes, 16 seconds"),("thirty-six seconds","36 seconds"),("twenty twenty-four","2024")]
def digits(t):
    for a,b in NUM: t=t.replace(a,b)
    return t
def caps():
    out=[]
    for r in R:
        s=S[r[0]]; dur=s["dur"]-1.5; L=[]
        def cut(w):                                   # 太長的句子切兩半：優先切在逗號，再來切在最靠中間的介系詞前
            if len(w)<=11: return [" ".join(w)]
            m=len(w)/2; ok=range(3,len(w)-2)
            k=min(ok,key=lambda i:abs(i-m)-(3 if w[i-1][-1] in ",:" else 1.5 if w[i].lower() in("in","from","to","at","and","about","by","around","through","was") else 0))
            return cut(w[:k])+cut(w[k:])
        for q in re.split(r"(?<=[.?!])\s+",digits(r[4])): L+=cut(q.split())
        n=[len(x)+4+5*sum(c.isdigit() for c in x) for x in L]; t=s["start"]+LEAD
        for x,k in zip(L,n): e=t+dur*k/sum(n); out.append((t,e,x)); t=e
    return out
LEAD=.55; CAP=caps()
top=Image.new("RGBA",(W,H),(0,0,0,0)); px=top.load()
g=Image.new("L",(1,H)); 
for y in range(H): g.putpixel((0,y),int(max(0,150*(1-y/210),165*max(0,(y-700)/380))))
GRAD=Image.merge("RGBA",[Image.new("L",(W,H),0)]*3+[g.resize((W,H))])
LATE=lambda i:0 if i in("snail","iss","fiber","light") else .7   # 鏡頭約 1.1 秒後才到下一位，名牌等它到位才出現
def hud(n):
    t=n/FPS; o=GRAD.copy(); d=ImageDraw.Draw(o); cur=[i for i in ids if S[i]["start"]<=t]; c=cur[-1] if cur else None
    y=92; d.line((130,y,W-130,y),fill=(255,255,255,120),width=3)
    for s,l in((3.156e9,"100 YEARS"),(3.156e7,"1 YEAR"),(2.592e6,"1 MONTH"),(86400,"1 DAY"),(3600,"1 HOUR"),(60,"1 MIN"),(1,"1 SEC")): x=ax(s); d.line((x,y-9,x,y+9),fill=(255,255,255,150),width=2); d.text((x,y+18),l,font=fK,fill=(255,255,255,190),anchor="ma")
    for i in cur:
        k=COL[KIND.get(i,"REAL")]; x=ax(sec[i]); a=ez((t-S[i]["start"]-.3-LATE(i))/.5); r=(13 if i==c else 7)*a
        if i==c and len(cur)>1: x=ax(sec[cur[-2]])+(x-ax(sec[cur[-2]]))*ez((t-S[i]["start"]-LATE(i))/1.1); d.line((130,y,x,y),fill=(*k,230),width=6)
        d.ellipse((x-r,y-r,x+r,y+r),fill=(*k,255),outline=(255,255,255,255),width=3 if i==c else 1)
    d.text((130,34),"TIME FOR ONE LAP OF EARTH  (40,075 KM)",font=fK,fill=(255,255,255,235))
    if c and not(t>=S["outro"]["start"]+.2):
        a=ez((t-S[c]["start"]-.35-LATE(c))/.5); dx=int(-70*(1-a)); kd=KIND.get(c,"REAL"); k=COL[kd]; A=int(255*a); y0=838
        b=d.textbbox((0,0),kd,font=fL); A>5 and d.rounded_rectangle((90+dx,y0-52,90+dx+b[2]+28,y0-14),6,fill=(*k,A)); A>5 and d.text((104+dx,y0-33),kd,font=fL,fill=(10,12,18,A),anchor="lm")
        shadow(d,(90+dx,y0-6),REC[c][1],fN,(255,255,255,A)); shadow(d,(90+dx,y0+72),REC[c][3],fS,(*k,A))
        q=ez((t-S[c]["start"]-.5-LATE(c))/1.1); p=sec[cur[-2]] if len(cur)>1 else 3.6e9; v=math.exp(math.log(p)*(1-q)+math.log(sec[c])*q) if q<1 else sec[c]
        shadow(d,(W-90-dx,y0-30),"ONE LAP",fL,(*k,A),"ra"); shadow(d,(W-90-dx,y0+4),lap(C/v*3600).upper().replace(" S"," SEC"),fT,(255,255,255,A),"ra")
        if c in("fiber","light"): shadow(d,(W/2,160),"SHOWN AT REAL SPEED",fL,(255,255,255,230),"ma")
    for a,b,x in CAP:
        if a<=t<b: 
            d.text((W/2,1018),x,font=fC,fill=(255,255,255,255),anchor="mm",stroke_width=4,stroke_fill=(0,0,0,235))
    if t>=S["outro"]["start"]+.2:
        a=int(255*ez((t-S["outro"]["start"]-.4)/.8)); shadow(d,(W/2,815),"95 YEARS  >  0.134 SEC",F(IMPACT,110),(255,255,255,a),"ma")
    return o
def frame(n):
    im=Image.open(idx[n]).convert("RGB"); 
    for c,w in CUTS:
        if abs(n-c)<=w: im=Image.blend(im,Image.new("RGB",im.size,(255,246,232)),(1-abs(n-c)/w)**1.6)
    if im.size!=(W,H): im=im.resize((W,H))
    im.paste(o:=hud(n),(0,0),o); return im
if __name__=="__main__":
    if "--at" in sys.argv: n=int(float(sys.argv[-1])*FPS); n=n if n in idx else min(idx,key=lambda k:abs(k-n)); frame(n).save(sys.argv[1]); sys.exit()
    a,b=(int(x) for x in sys.argv[2:4]); p=subprocess.Popen(["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-c:v","h264_videotoolbox","-b:v","22M","-pix_fmt","yuv420p","-color_primaries","bt709","-color_trc","bt709","-colorspace","bt709",sys.argv[1]],stdin=subprocess.PIPE)
    for n in range(a,min(b,END)): p.stdin.write(frame(n).tobytes())
    p.stdin.close(); sys.exit(p.wait())
