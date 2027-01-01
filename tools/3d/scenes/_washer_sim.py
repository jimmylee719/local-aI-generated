"""洗衣機裡放一塊磚頭（world_phys_washer_brick.py 用，2027-01-01）：十幾件剛體照力學算，不調關鍵格。
座標（公尺）：x 右、y 往後（正面 y=-0.3）、z 上；機器底部中心在原點。每件 body 的原點＝自己的重心。
- 內筒用軸承掛在外筒上、外筒用 4 根彈簧掛在機殼、底下兩支阻尼腳；馬達照轉速表出力（有力矩上限），反作用力在外筒。
- 每片外殼用幾顆螺絲（很硬的彈簧）鎖在骨架上，受力超過強度、或累積疲勞就斷那一顆；全斷了那片就自由飛。
- 彈簧被壓到鬆掉（掛鉤脫出）就永遠脫落。接觸：取樣點對方盒／圓筒內壁，彈簧阻尼加庫侖摩擦。
螺絲強度、彈簧、阻尼、重量是假設值（一般家用滾筒機的量級）。C 寫成，第一次用自動編譯。
run(**覆蓋參數) → dict(t, X[n,b,3], Q[n,b,4] (w,x,y,z), rpm, Fbrick, Ffloor, events)"""
import ctypes, hashlib, os, subprocess, tempfile, math
import numpy as np
AX = .46                                                    # 轉軸高度
R_D, R_T = .240, .262
SRC = r"""
#include <math.h>
#include <string.h>
#define MB 24
#define P_CAP 9000.
#define MP 64
typedef double D;
static inline void rotm(const D*q,D*R){D w=q[0],x=q[1],y=q[2],z=q[3];
 R[0]=1-2*(y*y+z*z);R[1]=2*(x*y-w*z);R[2]=2*(x*z+w*y);R[3]=2*(x*y+w*z);R[4]=1-2*(x*x+z*z);R[5]=2*(y*z-w*x);R[6]=2*(x*z-w*y);R[7]=2*(y*z+w*x);R[8]=1-2*(x*x+y*y);}
static inline void mv(const D*R,const D*a,D*o){for(int i=0;i<3;i++)o[i]=R[3*i]*a[0]+R[3*i+1]*a[1]+R[3*i+2]*a[2];}
static inline void mtv(const D*R,const D*a,D*o){for(int i=0;i<3;i++)o[i]=R[i]*a[0]+R[3+i]*a[1]+R[6+i]*a[2];}
static inline void crs(const D*a,const D*b,D*o){o[0]=a[1]*b[2]-a[2]*b[1];o[1]=a[2]*b[0]-a[0]*b[2];o[2]=a[0]*b[1]-a[1]*b[0];}
static D X[MB][3],Q[MB][4],V[MB][3],W[MB][3],R[MB][9],F[MB][3],T[MB][3],M[MB],I[MB][3];
static inline void add(int b,const D*p,const D*f,D s){D r[3]={p[0]-X[b][0],p[1]-X[b][1],p[2]-X[b][2]},g[3]={f[0]*s,f[1]*s,f[2]*s},t[3];crs(r,g,t);for(int i=0;i<3;i++){F[b][i]+=g[i];T[b][i]+=t[i];}}
static inline void vel(int b,const D*p,D*o){D r[3]={p[0]-X[b][0],p[1]-X[b][1],p[2]-X[b][2]};crs(W[b],r,o);for(int i=0;i<3;i++)o[i]+=V[b][i];}
static inline D contact(int a,int b,const D*p,const D*n,D dep,D mu,D wn){ /* n: 推 a 的方向；b<0 = 固定 */
 D va[3],vb[3]={0,0,0};vel(a,p,va);if(b>=0)vel(b,p,vb);D mr=b>=0?M[a]*M[b]/(M[a]+M[b]):M[a];D v[3],vn=0;for(int i=0;i<3;i++){v[i]=va[i]-vb[i];vn+=v[i]*n[i];}
 if(dep>.012)dep=.012;D k=mr*wn*wn,c=2*.30*wn*mr,N=k*dep-c*vn;if(N>P_CAP)N=P_CAP;if(N<=0)return 0;D vt[3],s=0;for(int i=0;i<3;i++){vt[i]=v[i]-vn*n[i];s+=vt[i]*vt[i];}s=sqrt(s)+1e-9;
 D ft=mu*N,fv=.25*wn*mr*s;if(fv<ft)ft=fv;D f[3];for(int i=0;i<3;i++)f[i]=N*n[i]-ft*vt[i]/s;add(a,p,f,1);if(b>=0)add(b,p,f,-1);return N;}
/* joints: a,b,pa[3],pb[3],k,c,fb,fat,alive  springs: a,b,pa,pb,k,c,L0,type(0 掛鉤彈簧 1 阻尼) */
int sim(int nb,const D*mass,const D*iner,const D*x0,const D*v0,const int*npt,const D*pts,int nbox,const int*bb,const D*box,const D*rad,const int*coll,
 int nj,const D*J,int ns,const D*S,const D*P,int nout,int sub,D dt,const D*rpm,D*out,D*aux,D*jt){
 static D jf[256];static int ja[256];static D jd[256];static D sj[32];
 const int BR=(int)P[0],DR=(int)P[1],TB=(int)P[2];D ax=P[3],Rd=P[4],yf=P[5],yb=P[6],tmax=P[7],mu=P[8],wn=P[9],Rt=P[10],ytf=P[11],ytb=P[12],walln=P[13],tin=P[14];
 int nbear=(int)P[15];
 for(int b=0;b<nb;b++){M[b]=mass[b];for(int i=0;i<3;i++){I[b][i]=iner[3*b+i];X[b][i]=x0[3*b+i];V[b][i]=v0[6*b+i];W[b][i]=v0[6*b+3+i];}Q[b][0]=1;Q[b][1]=Q[b][2]=Q[b][3]=0;}
 for(int j=0;j<nj;j++){ja[j]=1;jd[j]=0;jt[j]=-1;}for(int j=0;j<ns;j++){sj[j]=1;jt[nj+j]=-1;}
 static D wp[MB][MP][3];D t=0;int lat=0;int drive=1;jt[nj+ns]=-1;
 for(int o=0;o<nout;o++){D fbm=0,ffm=0,fbs=0;
  for(int b=0;b<nb;b++){D*z=out+(o*nb+b)*7;for(int i=0;i<3;i++)z[i]=X[b][i];for(int i=0;i<4;i++)z[3+i]=Q[b][i];}
  for(int s=0;s<sub;s++){
   for(int b=0;b<nb;b++){rotm(Q[b],R[b]);F[b][0]=F[b][1]=0;F[b][2]=-9.81*M[b];T[b][0]=T[b][1]=T[b][2]=0;for(int k=0;k<npt[b];k++){mv(R[b],pts+3*(b*MP+k),wp[b][k]);for(int i=0;i<3;i++)wp[b][k][i]+=X[b][i];}}
   /* 螺絲、軸承 */
   static char wl[MB][MB];memset(wl,0,sizeof wl);
   for(int j=0;j<nj;j++){if(!ja[j])continue;const D*q=J+12*j;int a=(int)q[0],b=(int)q[1];wl[a][b]=wl[b][a]=1;D p[3],r[3],va[3],vb[3],f[3],m=0;mv(R[a],q+2,p);mv(R[b],q+5,r);for(int i=0;i<3;i++){p[i]+=X[a][i];r[i]+=X[b][i];}
    vel(a,p,va);vel(b,r,vb);for(int i=0;i<3;i++){f[i]=-q[8]*(p[i]-r[i])-q[9]*(va[i]-vb[i]);m+=f[i]*f[i];}m=sqrt(m);add(a,p,f,1);add(b,r,f,-1);
    D z=m/q[10];if(t>.2){jd[j]+=dt*q[11]*z*z*z;if(z*(1+jd[j])>1){ja[j]=0;jt[j]=t;}}}
   int bear=ja[0]&&ja[1];
   /* 懸吊 */
   for(int j=0;j<ns;j++){if(sj[j]<=0)continue;const D*q=S+12*j;int a=(int)q[0],b=(int)q[1];D p[3],r[3],va[3],vb[3],d[3],L=0,vr=0;mv(R[a],q+2,p);mv(R[b],q+5,r);for(int i=0;i<3;i++){p[i]+=X[a][i];r[i]+=X[b][i];d[i]=p[i]-r[i];L+=d[i]*d[i];}L=sqrt(L);vel(a,p,va);vel(b,r,vb);for(int i=0;i<3;i++){d[i]/=L;vr+=(va[i]-vb[i])*d[i];}
    D f;if(q[11]<.5){f=-q[8]*(L-q[10])-q[9]*vr;if(L<q[10]-.002&&t>.5){sj[j]=0;jt[nj+j]=t;continue;}if(L>q[10]+.10){sj[j]=0;jt[nj+j]=t;continue;}}else{f=-q[9]*vr;if(L>q[10]+.09||L<q[10]-.09){sj[j]=0;jt[nj+j]=t;continue;}}
    add(a,p,d,f);add(b,r,d,-f);}
   /* 馬達 */
   D ay[3]={0,1,0},aw[3];mv(R[TB],ay,aw);D wr=0;for(int i=0;i<3;i++)wr+=(W[DR][i]-W[TB][i])*aw[i];
   if(drive&&(X[TB][0]*X[TB][0]+(X[TB][1])*(X[TB][1])>P[16]*P[16]||!bear)){drive=0;jt[nj+ns]=t;}
   D tq=drive?40.*(rpm[o]*.10471976-wr):-.02*wr;if(tq>tmax)tq=tmax;if(tq<-tmax)tq=-tmax;for(int i=0;i<3;i++){T[DR][i]+=tq*aw[i];T[TB][i]-=tq*aw[i];}
   /* 地面、後牆 */
   for(int b=0;b<nb;b++)for(int k=0;k<npt[b];k++){D*p=wp[b][k];if(p[2]<0){D n[3]={0,0,1};D N=contact(b,-1,p,n,-p[2],mu,wn*(M[b]>15?.8:1));ffm+=N*dt;}if(p[1]>walln){D n[3]={0,-1,0};contact(b,-1,p,n,p[1]-walln,mu,wn);}}
   /* 磚頭在內筒裡 */
   int inside=0;{D d[3],l[3];for(int i=0;i<3;i++)d[i]=X[BR][i]-X[DR][i];mtv(R[DR],d,l);if(!lat&&l[1]>yf+.05&&l[1]<yb+.03&&l[0]*l[0]+l[2]*l[2]<Rd*Rd)lat=1;if(lat&&(l[1]<yf-.16||l[1]>yb+.15||l[0]*l[0]+l[2]*l[2]>(Rd+.05)*(Rd+.05)))lat=0;inside=lat;}
   D fb[3]={0,0,0};
   if(inside)for(int k=0;k<npt[BR];k++){D*p=wp[BR][k],d[3],l[3];for(int i=0;i<3;i++)d[i]=p[i]-X[DR][i];mtv(R[DR],d,l);D r=sqrt(l[0]*l[0]+l[2]*l[2]);D f0[3]={F[BR][0],F[BR][1],F[BR][2]};
     if(r>Rd&&l[1]>yf-.02){D n[3]={-l[0]/r,0,-l[2]/r},w[3];mv(R[DR],n,w);contact(BR,DR,p,w,r-Rd,.55,wn);}
     if(l[1]>yb){D n[3]={0,-1,0},w[3];mv(R[DR],n,w);contact(BR,DR,p,w,l[1]-yb,.3,wn);}
     if(l[1]<yf-.055&&ja[(int)P[17]]+ja[(int)P[17]+1]+ja[(int)P[17]+2]>0){D n[3]={0,1,0},w[3];mv(R[DR],n,w);contact(BR,DR,p,w,yf-.055-l[1],.15,wn);}
     if(l[1]<yf&&l[1]>yf-.05&&r>.185){D n[3]={0,1,0},w[3];mv(R[DR],n,w);contact(BR,DR,p,w,yf-l[1],.3,wn);}
     for(int i=0;i<3;i++)fb[i]+=F[BR][i]-f0[i];}
   if(inside){D r=sqrt(fb[0]*fb[0]+fb[1]*fb[1]+fb[2]*fb[2]);fbs+=r;}
   /* 軸斷了：內筒在外筒裡亂撞 */
   if(!bear)for(int k=0;k<npt[DR];k++){D*p=wp[DR][k],d[3],l[3];for(int i=0;i<3;i++)d[i]=p[i]-X[TB][i];mtv(R[TB],d,l);D r=sqrt(l[0]*l[0]+l[2]*l[2]);if(r<Rt+.03&&l[1]<ytb+.05&&l[1]>ytf-.04){
     if(r>Rt-.006){D n[3]={-l[0]/r,0,-l[2]/r},w[3];mv(R[TB],n,w);contact(DR,TB,p,w,r-Rt+.006,.2,wn);}
     if(l[1]>ytb){D n[3]={0,-1,0},w[3];mv(R[TB],n,w);contact(DR,TB,p,w,l[1]-ytb,.2,wn);}
     if(l[1]<ytf){D n[3]={0,1,0},w[3];mv(R[TB],n,w);contact(DR,TB,p,w,ytf-l[1],.2,wn);}}}
   /* 點對盒 */
   for(int e=0;e<nbox;e++){int b=bb[e];const D*q=box+6*e;for(int a=0;a<nb;a++){if(a==b||!coll[a*nb+b]||wl[a][b])continue;
     if(a==BR&&(inside&&b!=DR))continue;if(b==BR&&inside)continue;if(a==BR&&b==DR&&!inside)continue;if((a==BR||b==BR)&&t<tin)continue;
     D g=0;for(int i=0;i<3;i++){D z=X[a][i]-X[b][i];g+=z*z;}if(g>(rad[a]+rad[b])*(rad[a]+rad[b]))continue;
     for(int k=0;k<npt[a];k++){D*p=wp[a][k],d[3],l[3];for(int i=0;i<3;i++)d[i]=p[i]-X[b][i];mtv(R[b],d,l);D best=1e9;int ai=0;D sg=1;int ok=1;for(int i=0;i<3;i++){D z=l[i]-q[i],u=q[3+i]-fabs(z);if(u<=0){ok=0;break;}if(u<best){best=u;ai=i;sg=z<0?-1:1;}}if(!ok)continue;
      D n[3]={0,0,0},w[3];
      if(ai<2&&q[3+ai]<.03){D c=X[a][0]-X[b][0],c1=X[a][1]-X[b][1],c2=X[a][2]-X[b][2],cc[3]={c,c1,c2},cl[3];mtv(R[b],cc,cl);D zz=cl[ai]-q[ai];D s2=zz<0?-1:1;if(fabs(zz)>q[3+ai]&&s2!=sg){sg=s2;best=q[3+ai]+fabs(l[ai]-q[ai]);}}  /* 薄板：往自己重心那側推 */
      n[ai]=sg;mv(R[b],n,w);contact(a,b,p,w,best,.35,wn*.8);}}}
   for(int b=0;b<nb;b++){for(int i=0;i<3;i++){V[b][i]+=F[b][i]/M[b]*dt;X[b][i]+=V[b][i]*dt;}
    D tl[3],wl_[3],g[3],Iw[3];mtv(R[b],T[b],tl);mtv(R[b],W[b],wl_);for(int i=0;i<3;i++)Iw[i]=I[b][i]*wl_[i];crs(wl_,Iw,g);for(int i=0;i<3;i++)wl_[i]+=(tl[i]-g[i])/I[b][i]*dt;mv(R[b],wl_,W[b]);
    D*q=Q[b],*w=W[b],h=.5*dt,dq[4]={-w[0]*q[1]-w[1]*q[2]-w[2]*q[3],w[0]*q[0]+w[1]*q[3]-w[2]*q[2],w[1]*q[0]+w[2]*q[1]-w[0]*q[3],w[2]*q[0]+w[0]*q[2]-w[1]*q[1]},n=0;for(int i=0;i<4;i++){q[i]+=h*dq[i];n+=q[i]*q[i];}n=1/sqrt(n);for(int i=0;i<4;i++)q[i]*=n;}
   t+=dt;}
  D ay[3]={0,1,0},aw[3];mv(R[TB],ay,aw);D wr=0;for(int i=0;i<3;i++)wr+=(W[DR][i]-W[TB][i])*aw[i];aux[4*o]=wr*9.5492966;aux[4*o+1]=fbs/sub;aux[4*o+2]=ffm/(sub*dt);aux[4*o+3]=inside_(0);
  if(!(fabs(X[0][0])<50))return o;}
 return nout;}
""".replace("inside_(0)", "drive")
# 名稱: (重心, 半長, 重量, 碰撞盒 [(中心, 半長)] 以機器座標, 強度…)
def parts():
    B = {}
    def add(n, c, h, m, boxes=None, pts=None, iner=None):
        c = np.array(c, float); h = np.array(h, float)
        bx = [(np.array(a, float) - c, np.array(b, float)) for a, b in (boxes if boxes is not None else [(c, h)])]
        if pts is None:
            pts = [(sx * h[0], sy * h[1], sz * h[2]) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
            big = [i for i in range(3) if h[i] > .12]
            for i in big:
                for s in (-.5, 0, .5):
                    for a in (-1, 1):
                        o = [0, 0, 0]; j, k = [q for q in range(3) if q != i]; w = j if h[j] > h[k] else k; o[i] = s * h[i]; o[w] = a * h[w]; pts.append(tuple(o))
        I = iner if iner is not None else [m / 3 * (h[1] ** 2 + h[2] ** 2), m / 3 * (h[0] ** 2 + h[2] ** 2), m / 3 * (h[0] ** 2 + h[1] ** 2)]
        if iner is None and min(h) < .02: I = [max(v, m * .0012) for v in I]
        B[n] = dict(c=c, h=h, m=m, boxes=bx, pts=np.array(pts, float), I=np.array(I, float))
    fb = [((0, 0, .045), (.29, .29, .018))] + [((sx * .28, sy * .28, .43), (.016, .016, .40)) for sx in (-1, 1) for sy in (-1, 1)] + [((0, .292, .44), (.28, .012, .40)), ((0, -.28, .825), (.28, .016, .014)), ((0, .28, .825), (.28, .016, .014))]
    c = np.array((0, .06, .34))
    add("frame", c, (.3, .3, .4), 21, fb, [np.array(p) - c for p in [(sx * .26, sy * .26, 0) for sx in (-1, 1) for sy in (-1, 1)] + [(sx * .296, sy * .296, z) for sx in (-1, 1) for sy in (-1, 1) for z in (.03, .3, .6, .84)]], [1.9, 1.9, 1.6])
    add("sideL", (-.298, 0, .44), (.007, .288, .395), 4.2); add("sideR", (.298, 0, .44), (.007, .288, .395), 4.2)
    fh = [((0, -.298, .17), (.288, .008, .10)), ((-.245, -.298, AX), (.043, .008, .19)), ((.245, -.298, AX), (.043, .008, .19)), ((0, -.298, .668), (.288, .008, .016))]
    add("front", (0, -.298, .375), (.288, .008, .31), 4.4, fh)
    add("door", (0, -.322, AX), (.185, .028, .185), 2.8, None, [(r * math.cos(a), y, r * math.sin(a)) for a in np.arange(12) * math.pi / 6 for r, y in ((.20, .01), (.16, -.03))])
    add("panel", (0, -.300, .765), (.290, .016, .072), 1.9)
    add("lid", (0, -.004, .857), (.302, .306, .014), 4.6)
    th = np.arange(16) * math.pi / 8
    tp = [(R_T * math.cos(a), y, R_T * math.sin(a)) for a in th for y in (-.20, 0., .20)]
    add("tub", (0, .01, AX), (.262, .20, .262), 13.5, [((0, .01, AX), (.185, .195, .185)), ((0, .01, AX), (.245, .195, .09)), ((0, .01, AX), (.09, .195, .245))], tp, [13.5 * (.262 ** 2 / 2 + .2 ** 2 / 3)] * 1 + [13.5 * .262 ** 2 * .8] + [13.5 * (.262 ** 2 / 2 + .2 ** 2 / 3)])
    dp = [(R_D * math.cos(a), y, R_D * math.sin(a)) for a in th[::1] for y in (-.16, .16)]
    add("drum", (0, .0, AX), (.24, .16, .24), 7.0, [((.212 * math.cos(a), 0, AX + .212 * math.sin(a)), (.022 if abs(math.cos(a)) > .7 else .018, .14, .022)) for a in (math.pi / 2, math.pi * 7 / 6, math.pi * 11 / 6)], dp, [7 * (.24 ** 2 / 2 + .16 ** 2 / 3), 7 * .24 ** 2 * .85, 7 * (.24 ** 2 / 2 + .16 ** 2 / 3)])
    add("concrete", (0, .01, .768), (.165, .11, .045), 11.)
    add("motor", (.05, .06, .135), (.055, .09, .050), 5.)
    add("brick", (0, 0, 0), (.1, .05, .0325), 2.5, None, [(sx * .1, sy * .05, sz * .0325) for sx in np.linspace(-1, 1, 7) for sy in (-1, 0, 1) for sz in (-1, 1)])
    add("duck", (-.13, -.06, .871 + .045), (.045, .038, .045), .08)
    add("bottle", (.15, .08, .871 + .125), (.062, .04, .125), 1.6)
    return B
DEF = dict(kv=4600., cv=14., cleg=170., fat=.25, torque=25., mu=.42, wn=650., T=13.5, wall=3.3, unplug=.95, out=480, dt=2.5e-5, brick_p=(.02, -1.02, .80), brick_v=(-.05, 2.25, .78), brick_w=(2.2, .5, 1.),
           ramp=((0, 0), (.9, 0), (1.3, 48), (2.3, 52), (2.9, 95), (3.8, 165), (5.0, 250), (6.6, 600), (9.0, 1200), (30, 1200)),
           f=dict(front=800., side=1500., lid=1400., panel=1800., door=2400., concrete=10000., motor=13000., bear=26000.))
_L = None
def _lib():
    global _L
    if _L is None:
        so = os.path.join(tempfile.gettempdir(), "washer_" + hashlib.md5(SRC.encode()).hexdigest()[:10] + ".so")
        if not os.path.exists(so):
            c = so[:-3] + ".c"; open(c, "w").write(SRC); subprocess.run(["clang", "-O3", "-ffast-math", "-mcpu=native", "-shared", "-o", so, c], check=True)
        _L = ctypes.CDLL(so)
    return _L
def run(**kw):
    p = {**DEF, **{k: v for k, v in kw.items() if k != "f"}}; f = {**DEF["f"], **kw.get("f", {})}; B = parts(); N = list(B); ix = {n: i for i, n in enumerate(N)}; nb = len(N)
    B["brick"]["c"] = np.array(p["brick_p"], float)
    mass = np.array([b["m"] for b in B.values()]); I = np.array([b["I"] for b in B.values()]); x0 = np.array([b["c"] for b in B.values()]); v0 = np.zeros((nb, 6)); v0[ix["brick"], :3] = p["brick_v"]; v0[ix["brick"], 3:] = p["brick_w"]
    npt = np.array([len(b["pts"]) for b in B.values()], np.int32); pts = np.zeros((nb, 64, 3))
    for i, b in enumerate(B.values()): pts[i, :npt[i]] = b["pts"]
    bb, bx = [], []
    for i, b in enumerate(B.values()):
        for c, h in b["boxes"]: bb.append(i); bx.append([*c, *h])
    rad = np.array([np.linalg.norm(b["pts"], axis=1).max() + .02 for b in B.values()])
    coll = np.ones((nb, nb), np.int32)
    for a, b in (("drum", "tub"), ("drum", "motor"), ("drum", "concrete"), ("tub", "concrete"), ("tub", "motor"), ("door", "tub"), ("door", "drum")): coll[ix[a], ix[b]] = coll[ix[b], ix[a]] = 0
    J, JN, JA = [], [], {}
    def weld(a, b, P_, fb, name, wn=950, z=.12, fat=None):
        mr = B[a]["m"] * B[b]["m"] / (B[a]["m"] + B[b]["m"])
        for k, q in enumerate(P_): q = np.array(q, float); J.append([ix[a], ix[b], *(q - B[a]["c"]), *(q - B[b]["c"]), mr * wn * wn / len(P_) * 1.6, 2 * z * wn * mr / len(P_) * 1.6, fb, p["fat"] if fat is None else fat]); JN.append(f"{name}{k}"); JA[f"{name}{k}"] = (b, (q - B[b]["c"]).tolist())
    weld("drum", "tub", [(0, .11, AX), (0, .24, AX)], f["bear"], "bear", 1300, .1, 0)
    for s, n in ((-1, "sideL"), (1, "sideR")): weld(n, "frame", [(s * .295, y, z) for y in (-.27, .27) for z in (.08, .80)], f["side"] * (1 if s < 0 else 1.25), n)
    weld("front", "frame", [(-.27, -.295, .08), (.27, -.295, .08), (-.27, -.295, .67), (.27, -.295, .67)], f["front"], "front")
    weld("door", "front", [(-.20, -.305, AX - .07), (-.20, -.305, AX + .07), (.20, -.305, AX)], f["door"], "door")
    weld("panel", "frame", [(-.27, -.29, .74), (.27, -.29, .74), (-.27, -.29, .82), (.27, -.29, .82)], f["panel"], "panel")
    weld("lid", "frame", [(sx * .27, sy * .27, .843) for sx in (-1, 1) for sy in (-1, 1)], f["lid"], "lid")
    weld("concrete", "tub", [(sx * .13, .01 + sy * .08, .72) for sx in (-1, 1) for sy in (-1, 1)], f["concrete"], "concrete", 1100, .1)
    weld("motor", "tub", [(.05 + sx * .045, .06 + sy * .07, .19) for sx in (-1, 1) for sy in (-1, 1)], f["motor"], "motor", 1100, .1)
    S, SN, SA = [], [], {}; sm = sum(B[n]["m"] for n in ("tub", "drum", "concrete", "motor")) + 1.2
    for sx in (-1, 1):
        for sy in (-1, 1):
            a, b = np.array((sx * .19, .01 + sy * .10, AX + .17)), np.array((sx * .215, .01 + sy * .11, .815)); L = np.linalg.norm(a - b); k = p["kv"]
            S.append([ix["tub"], ix["frame"], *(a - B["tub"]["c"]), *(b - B["frame"]["c"]), k, p["cv"], L - sm * 9.81 / 4 / k * L / (b[2] - a[2]), 0]); SN.append(f"spring{len(SN)}"); SA[SN[-1]] = ((a - B["tub"]["c"]).tolist(), (b - B["frame"]["c"]).tolist(), S[-1][10])
        a, b = np.array((sx * .15, .01, AX - .21)), np.array((sx * .22, .01, .065)); S.append([ix["tub"], ix["frame"], *(a - B["tub"]["c"]), *(b - B["frame"]["c"]), 0, p["cleg"], np.linalg.norm(a - b), 1]); SN.append(f"leg{len(SN)}"); SA[SN[-1]] = ((a - B["tub"]["c"]).tolist(), (b - B["frame"]["c"]).tolist(), S[-1][10])
    PR = [ix["brick"], ix["drum"], ix["tub"], AX, R_D - .003, -.155, .145, p["torque"], p["mu"], p["wn"], R_T, -.19, .19, p["wall"], .55, 2, p["unplug"], JN.index("door0")]
    n = int(p["T"] * p["out"]); sub = int(round(1 / p["out"] / p["dt"])); t = np.arange(n) / p["out"]; rp = np.interp(t, *zip(*p["ramp"]))
    out = np.zeros((n, nb, 7)); aux = np.zeros((n, 4)); jt = np.zeros(len(J) + len(S) + 1)
    g = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_double)); gi = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_int)); A = lambda v: np.ascontiguousarray(np.array(v, float)); d = ctypes.c_double
    bb = np.array(bb, np.int32); arr = [A(v) for v in (mass, I, x0, v0, pts, bx, rad, J, S, PR, rp)]
    k = _lib().sim(nb, g(arr[0]), g(arr[1]), g(arr[2]), g(arr[3]), gi(npt), g(arr[4]), len(bb), gi(bb), g(arr[5]), g(arr[6]), gi(coll), len(J), g(arr[7]), len(S), g(arr[8]), g(arr[9]), n, sub, d(1 / p["out"] / sub), g(arr[10]), g(out), g(aux), g(jt))
    ev = sorted([(round(float(a), 3), b) for a, b in zip(jt, JN + SN + ["unplug"]) if a >= 0])
    return dict(ok=k == n, n=k, t=t, names=N, X=out[..., :3], Q=out[..., 3:], rpm=aux[:, 0], Fb=aux[:, 1], Ff=aux[:, 2], ev=ev, parts=B, JA=JA, SA=SA)
if __name__ == "__main__":
    import time, json, sys
    a = time.time(); r = run(**(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})); print("sec", round(time.time() - a, 1), "ok", r["ok"], r["n"]); print(r["ev"]); N = r["names"]
    for s in np.arange(0, r["t"][-1], .5):
        i = int(s * 480); w = slice(i, i + 240); fz = r["X"][w, 0, 2] - .34; q = lambda n: " ".join(f"{v:5.2f}" for v in r["X"][i, N.index(n)])
        print(f"{s:4.1f} {r['rpm'][i]:5.0f} Fb{r['Fb'][w].mean():6.0f} hop{fz.max()*1000:4.0f} osc{np.ptp(r['X'][w,N.index('tub'),0])*1000:4.0f}|" + "|".join(q(n) for n in ("frame", "tub", "drum", "brick", "front", "lid", "duck", "concrete")))
