"""封面右半：把影片裡的地球補乾淨、加一道繞地球的光束。make_beam.py <地球格> <輸出>"""
import math, sys, numpy as np
from PIL import Image,ImageDraw,ImageFilter,ImageChops,ImageEnhance
g=Image.open(sys.argv[1]).convert("RGB").resize((2688,1512),Image.LANCZOS)
a=np.asarray(g).astype(int); m=(a[...,0]>a[...,2]+8); m[:940]=False
m=Image.fromarray((m*255).astype("uint8")).filter(ImageFilter.MaxFilter(21)).filter(ImageFilter.GaussianBlur(6))
g=ImageEnhance.Brightness(Image.composite(ImageChops.offset(g,0,75),g,m)).enhance(1.3)
c=Image.new("RGB",(2560,1440)); c.paste(g,(690,-10)); cx,cy,r=690+1344,-10+756,795
def pt(t):
    A=math.radians(196+t*98); x,y=1.09*r*math.cos(A),.42*r*math.sin(A); T=math.radians(24)
    return cx+x*math.cos(T)-y*math.sin(T), cy+x*math.sin(T)+y*math.cos(T)
def beam(w0,w1,col,blur):
    q=Image.new("RGB",c.size); d=ImageDraw.Draw(q)
    for i in range(900):
        t=i/899; x,y=pt(t); s=(w0+(w1-w0)*t**1.5)/2; d.ellipse((x-s,y-s,x+s,y+s),fill=tuple(int(v*(.3+.7*t)) for v in col))
    return q.filter(ImageFilter.GaussianBlur(blur))
for k in ((70,210,(20,110,190),46),(26,100,(60,190,255),16),(10,50,(230,252,255),2)): c=ImageChops.screen(c,beam(*k))
x,y=pt(1); h=Image.new("RGB",c.size); ImageDraw.Draw(h).ellipse((x-130,y-130,x+130,y+130),fill=(110,220,255)); c=ImageChops.screen(c,h.filter(ImageFilter.GaussianBlur(45)))
ImageDraw.Draw(c).ellipse((x-44,y-44,x+44,y+44),fill=(255,255,255)); c.resize((1920,1080),Image.LANCZOS).save(sys.argv[2],quality=95); print(x/2,y/2)
