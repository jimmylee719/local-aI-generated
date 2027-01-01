"""學英文的小卡（透明底圖層）：單字、片語、文法、時態、發音、常見錯誤六種，顏色固定代表一種學習重點。
用法：card("tense","is → *was*","Finished, or gone.",None,[("was",.2,True),("now",.62,False)]) → numpy RGBA。*字* 會上色。每分鐘最多 3 張，停留至少 4.6 秒。"""
import numpy as np; from PIL import Image,ImageDraw,ImageFont
B="/System/Library/Fonts/Avenir Next.ttc"; f=lambda s,i=0:ImageFont.truetype(B,s,index=i)
K={"word":("Word",(176,84,20)),"phrase":("Phrase",(20,112,104)),"grammar":("Grammar",(38,82,160)),"tense":("Tense",(112,58,150)),"sound":("Sound",(178,44,84)),"fix":("Common mistake",(176,40,40))}
INK=(36,40,56); W=660
def wrap(d,t,fo,mw):
    o=[];c=""
    for w in t.split():
        n=(c+" "+w).strip()
        if d.textlength(n.replace("*",""),font=fo)>mw and c: o.append(c);c=w
        else: c=n
    return o+[c]
def rich(d,x,y,t,fo,hi,base=INK):
    for w in t.split(" "):
        h=w.startswith("*"); w=w.replace("*",""); 
        if w=="→":      # 字型沒有箭頭，自己畫
            z=fo.size; m=y+z*.72; d.line([x,m,x+z*.62,m],fill=base,width=max(3,z//12)); d.polygon([(x+z*.85,m),(x+z*.55,m-z*.2),(x+z*.55,m+z*.2)],fill=base); x+=z*1.1; continue
        d.text((x,y),w,font=fo,fill=hi if h else base); x+=d.textlength(w+" ",font=fo)
def card(k,head,note,ex=None,line=None):
    """line＝時態時間線：(標籤,位置0-1,實心?) 的清單與現在的位置"""
    nm,c=K[k]; im=Image.new("RGBA",(W,520),(0,0,0,0)); d=ImageDraw.Draw(im); nl=wrap(d,note,f(34,7),W-76); el=wrap(d,ex,f(34,2),W-76) if ex else []
    h=78+74+46*len(nl)+(132 if line else 0)+(18+46*len(el) if ex else 0)+24
    d.rounded_rectangle([0,0,W-1,h],22,fill=(252,247,234,246)); d.rounded_rectangle([0,0,W-1,58],22,fill=c+(255,)); d.rectangle([0,34,W-1,58],fill=c+(255,)); d.text((38,8),nm,font=f(32,2),fill=(255,252,244))
    y=72; rich(d,38,y,head,f(54,0),c); y+=76
    for l in nl: rich(d,38,y,l,f(34,7),c); y+=46
    if line:
        y+=46; x0,x1=60,W-60; d.line([x0,y,x1,y],fill=(150,150,160),width=6); d.polygon([(x1+14,y),(x1-8,y-13),(x1-8,y+13)],fill=(150,150,160))
        for t,p,sol in line:
            x=x0+(x1-x0)*p; r=15; d.ellipse([x-r,y-r,x+r,y+r],fill=c if sol else (252,247,234),outline=c,width=6); d.text((x,y+40),t,font=f(30,2),fill=c if sol else (110,110,122),anchor="mm")
        y+=86
    if ex:
        y+=12
        for l in el: rich(d,38,y,l,f(34,2),c); y+=46
    return np.asarray(im.crop((0,0,W,h+1))).astype(np.float32)
