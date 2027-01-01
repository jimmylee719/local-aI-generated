"""故事短片的環境動態：飄雪、火焰、熱氣、窗外雪、火光。位置都寫在每一集 story.py（原圖座標 1920×1088）。"""
import math,numpy as np,torch
P=np.random.default_rng(5).random((420,5)); yy,xx=np.mgrid[0:1080,0:1920].astype(np.float32)
def proj(x,y,c): z,cx,cy=c; return ((x/960-1-cx)*z+1)*960,((y/544-1-cy)*z+1)*540
def splat(fr,x,y,r,a,col=(255,255,255)):
    R=int(r*2.5)+2; x0,x1,y0,y1=int(x)-R,int(x)+R+1,int(y)-R,int(y)+R+1
    if x0<0 or y0<0 or x1>=1920 or y1>=1080: return
    g=np.exp(-((xx[y0:y1,x0:x1]-x)**2+(yy[y0:y1,x0:x1]-y)**2)/(2*(r*.7)**2))[...,None]*a; s=fr[y0:y1,x0:x1]; s[:]=s*(1-g)+np.array(col,np.float32)*g
def flame(e,X,Y,tt,dx,dy):
    """火焰往上飄：(中心x,y,半寬,半高)，底部不動"""
    x,y,rx,ry=e; u=(X-x)/rx; v=(Y-y)/ry; m=torch.clamp(1.15-(u*u+v*v),0,1); up=torch.clamp((.9-v)/1.8,0,1); k=rx/110; ph=Y/(ry*.16)
    dx+=m*up*k*(11*torch.sin(ph*.55+tt*7.1+X/(rx*.5))+7*torch.sin(ph*1.1+tt*11.3+1.3)); dy+=m*up*k*(15*torch.sin(X/(rx*.28)+tt*5.3)+9*math.sin(tt*8.7)+7*torch.sin(X/(rx*.13)-tt*9.1))
def sway(e,n,X,Y,tt,dx,dy):
    """遠景小人物的呼吸與晃動：(頭x,y,頭半徑,胸x,y,胸半徑)"""
    hx,hy,hr,bx,by,br=e; p=n*1.9; s=hr/300; a=torch.exp(-(((X-hx)/hr)**2+((Y-hy)/hr)**2)**2*.7); b=torch.exp(-(((X-bx)/br)**2+((Y-by)/br)**2)**2*.7); q=s*4.5*math.sin(tt*1.45+p)
    dx-=s*(5*math.sin(tt*.8+p)+1.2*math.sin(tt*1.7+p))*a+(X-bx)/br*q*.6*b*(1-a); dy+=q*b*(1-a)-s*2.2*math.sin(tt*1.45+p)*a
def after(fr,c,tt,glow=(),steam=(),window=None,snow=False):
    """鏡頭之後疊上去。glow [(x,y,半徑px,強度)]、steam [(x,y,大小)]、window (x0,y0,x1,y1)＝窗外飄雪"""
    for x,y,r,a in glow:
        px,py=proj(x,y,c); fl=.5*math.sin(tt*7.3)+.3*math.sin(tt*12.1+1)+.2*math.sin(tt*19.7); fr*=1+(a*fl)*np.exp(-((xx-px)**2+(yy-py)**2)/(2*(r*c[0])**2))[...,None]
    for x,y,sz in steam:
        for j in range(9): q=(tt*.22+j/9)%1; px,py=proj(x,y,c); splat(fr,px+math.sin(q*5+j*1.7)*26*sz*q*2,py-q*260*sz,(14+60*q)*sz,.20*math.sin(math.pi*q),(235,232,225))
    if window:
        x0,y0,x1,y1=window; lay=np.zeros_like(fr)
        for a,b,d,e,g in P[:150]: px,py=proj(x0+((a+.03*math.sin(tt*1.1+g*9))%1)*(x1-x0),y0+((b+tt*(.06+.1*d))%1)*(y1-y0),c); splat(lay,px,py,1.3+2.2*d,.5+.4*d,(225,235,255))
        k=np.clip((fr[...,2]-fr[...,0]*1.08)/18,0,1)[...,None]*(lay.max(2,keepdims=True)/255); fr=fr*(1-k)+np.array([225,235,255],np.float32)*k      # 只落在偏藍的窗景上
    if snow:
        for a,b,d,e,g in P: splat(fr,((a+tt*.02*(1+d)+.01*math.sin(tt*1.3+g*9))%1)*1920,((b+tt*(.05+.13*d))%1)*1080,1.2+3.2*d*d+(5 if e>.97 else 0),.35+.45*d,(232,240,255))
    return fr
