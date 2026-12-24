"""超車呼嘯＋低頻重擊＋數字落定提示音，全部程式合成，對齊 timeline。"""
import numpy as np, json, wave
SR=48000; TL=json.load(open("timeline.json")); T=TL[-1]["start"]+TL[-1]["dur"]; N=int(T*SR); L=np.zeros(N); R=np.zeros(N); rng=np.random.default_rng(3)
def put(x,t,pan=0,g=1):
    a=int(t*SR); 
    if a<0: x=x[-a:]; a=0
    x=x[:N-a]; p=pan if np.ndim(pan) else np.full(len(x),pan); p=p[:len(x)]; L[a:a+len(x)]+=x*g*np.sqrt((1-p)/2); R[a:a+len(x)]+=x*g*np.sqrt((1+p)/2)
def band(x,f0,f1):      # 隨時間掃頻的帶通（狀態變數濾波）
    lo=bd=0.; o=np.empty_like(x); f=np.geomspace(f0,f1,len(x)); k=2*np.sin(np.pi*np.minimum(f,SR/7)/SR)
    for i in range(len(x)): lo+=k[i]*bd; h=x[i]-lo-.55*bd; bd+=k[i]*h; o[i]=bd
    return o
def whoosh(d,peak,f0,f1):
    n=int(d*SR); t=np.arange(n)/n; e=np.where(t<peak,(t/peak)**3,((1-t)/(1-peak))**2); return band(rng.normal(size=n),f0,f1)*e
def boom(d=1.6,f=70):
    t=np.arange(int(d*SR))/SR; return np.sin(2*np.pi*(f*.45*t+f*.55*.09*(1-np.exp(-t/.09))))*np.exp(-t/.45)
def tick(f): t=np.arange(int(.5*SR))/SR; return (np.sin(2*np.pi*f*t)+.4*np.sin(2*np.pi*2.01*f*t))*np.exp(-t/.12)
for k,s in enumerate(TL[1:-1]):
    q=k/16; d=1.9-.7*q; w=whoosh(d,.5,250+300*q,1500+3500*q); w/=abs(w).max(); put(w,s["start"]+.35-d*.5,np.linspace(.8,-.8,len(w)),.34 if s["id"]!="snail" else .12); put(boom(),s["start"]+.35,0,.32); put(tick(880),s["start"]+1.9,.3,.10)
w=whoosh(1.6,.7,200,3000); put(w/abs(w).max(),3.4,0,.4); put(boom(2.2,60),4.6,0,.5)
for i in ("iss","fiber"): s=[x for x in TL if x["id"]==i][0]["start"]; w=whoosh(3.2,.92,120,4000); put(w/abs(w).max(),s-2.9,0,.35); put(boom(2.6,55),s,0,.55)
put(boom(3,50),TL[-1]["start"]+.6,0,.6)
x=np.stack([L,R],1); x/=max(1,abs(x).max()/.9)
with wave.open("sfx.wav","wb") as f: f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR); f.writeframes((x*32767).astype("<i2").tobytes())
print("sfx",T)
