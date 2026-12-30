"""粉筆黏滑跳動（world_phys_chalk_dots.py 用，2026-12-30）：粉筆尖兩個自由度，夾頭＝軸向彈簧＋轉動彈簧，照力學算，不調關鍵格。
座標：x＝板面前進方向（板子往 +x 走、夾頭不動），z＝離開板面。lean=+1 粉筆尖朝前推（夾頭在 +x 側，板子把尖端往夾頭下面塞，越黏越壓緊）；lean=-1 拖著走。
接觸：法向彈簧阻尼；切向彈簧＋庫侖上限，動摩擦比靜摩擦小（隨滑動速度下降）。摩擦係數、彈簧、質量都是假設值，寫在 DEF。
simulate(...) → dict(t, x, z, N)，每 1/OUT 秒一筆。C 寫成、第一次用自動編譯到暫存。"""
import ctypes, os, subprocess, tempfile, hashlib
import numpy as np
SRC = r"""
#include <math.h>
typedef unsigned int u32; static u32 s_; static double rn(){ s_=s_*1664525u+1013904223u; return s_/4294967296.0; }
/* q: ka kb m ca cb mus muk vs N0 L0 rough */
int sim(const double*q,int n,int sub,double dt,const double*vel,const double*beta,double*out,int seed){
 double ka=q[0],kb=q[1],m=q[2],ca=q[3],cb=q[4],mus=q[5],muk=q[6],vs=q[7],N0=q[8],L0=q[9],rg=q[10];
 double kn=q[11],cn=q[12],kt=q[13],ct=q[14]; s_=seed; double x=0,z=q[15],vx=0,vz=0,xi=0,trav=0; double r0=rn(),r1=rn(); double cell=.004;int ci=0;
 for(int i=0;i<n;i++){ double Nm=0,b=beta[i],v=vel[i];
  double ux=cos(b),uz=sin(b),Px=L0*ux,Pz=L0*uz;   /* 夾頭樞軸，放鬆時尖端剛好在原點 */
  double pre=N0/ (ka*uz*uz+kb*ux*ux);             /* 往下壓多少 */
  Pz-=pre;
  for(int k=0;k<sub;k++){
   double dx=Px-x,dz=Pz-z,L=sqrt(dx*dx+dz*dz),ex=dx/L,ez=dz/L; double va=vx*ex+vz*ez, vt=-vx*ez+vz*ex;
   double th=atan2(ez,ex)-b; double Fa=-ka*(L0-L)-ca*va, Ft=kb*L0*th-cb*vt; /* 沿軸推離樞軸；側向回正 */
   double fx=Fa*ex-Ft*ez, fz=Fa*ez+Ft*ex; double N=0,T=0;
   trav+=v*dt; while(trav>cell){trav-=cell;r0=r1;r1=rn();} double mu_s=1+rg*((r0+(r1-r0)*trav/cell)*2-1);
   if(z<0){ N=-kn*z-cn*vz; if(N<0)N=0; double rel=v-vx; xi+=rel*dt; double mu=(muk+(mus-muk)*exp(-fabs(rel)/vs))*mu_s; T=kt*xi+ct*rel; double lim=mu*N; if(T>lim){T=lim;xi=lim/kt;} if(T<-lim){T=-lim;xi=-lim/kt;} } else xi=0;
   fx+=T;fz+=N; vx+=fx/m*dt;vz+=fz/m*dt;x+=vx*dt;z+=vz*dt; Nm+=N; }
  out[4*i]=x;out[4*i+1]=z;out[4*i+2]=Nm/sub;out[4*i+3]=vx; if(!(fabs(x)<1))return i; }
 return n; }
"""
DEF = dict(ka=1500., kb=160., m=.012, ca=1.6, cb=.9, mus=.62, muk=.30, vs=.06, N0=1.6, L0=.085, rough=.10, kn=4e5, cn=12., kt=2e5, ct=6., z0=0.)
KEYS = "ka kb m ca cb mus muk vs N0 L0 rough kn cn kt ct z0".split()
OUT = 4000
_L = None
def _lib():
    global _L
    if _L is None:
        so = os.path.join(tempfile.gettempdir(), "chalk_" + hashlib.md5(SRC.encode()).hexdigest()[:10] + ".so")
        if not os.path.exists(so):
            c = so[:-3] + ".c"; open(c, "w").write(SRC); subprocess.run(["clang", "-O2", "-shared", "-o", so, c], check=True)
        _L = ctypes.CDLL(so)
    return _L
def simulate(T, v, beta_deg, lean=1, seed=5, sub=100, **kw):
    """v、beta_deg 可以是數字或每筆一個值的陣列；beta_deg 是粉筆和板面的夾角，>90 或 lean=-1 就是拖著走。"""
    q = {**DEF, **kw}; n = int(T * OUT); P = lambda a: np.ascontiguousarray(np.broadcast_to(np.asarray(a, float), (n,))).copy()
    b = np.radians(P(beta_deg)); b = np.pi - b if lean < 0 else b; vv = P(v); out = np.zeros((n, 4)); d = ctypes.POINTER(ctypes.c_double); g = lambda a: a.ctypes.data_as(d)
    k = _lib().sim(g(np.array([q[x] for x in KEYS], float)), n, sub, ctypes.c_double(1. / OUT / sub), g(vv), g(b), g(out), seed)
    if k < n: raise RuntimeError(f"發散 {k}/{n}")
    return dict(t=np.arange(n) / OUT, x=out[:, 0], z=out[:, 1], N=out[:, 2], vx=out[:, 3])
def dashes(r, v, skip=.5, gap=.0008):
    """量虛線：板上每一段的起點間距、線段長、空白長（公尺）、每秒幾下。"""
    i0 = int(skip * OUT); s = np.cumsum(np.broadcast_to(v, r["t"].shape)) / OUT - r["x"]; on = (r["N"] > .05)[i0:]; s = s[i0:]
    e = np.flatnonzero(np.diff(on.astype(int))); st = [j + 1 for j in e if not on[j]]; en = [j for j in e if on[j]]
    runs = []
    for a in st:
        z = next((b for b in en if b > a), None)
        if z: runs.append([s[a], s[z]])
    m = []
    for a, b in runs:
        if m and a - m[-1][1] < gap: m[-1][1] = max(b, m[-1][1])
        else: m.append([a, b])
    m = np.array(m)
    if len(m) < 4: return dict(n=len(m), pitch=None, ink=float(on.mean()))
    return dict(n=len(m), pitch=round(float(np.median(np.diff(m[:, 0]))) * 1e3, 2), dash=round(float(np.median(m[:, 1] - m[:, 0])) * 1e3, 2), blank=round(float(np.median(m[1:, 0] - m[:-1, 1])) * 1e3, 2), hz=round(len(m) / (len(on) / OUT), 1), hop=round(float(r["z"][i0:].max()) * 1e3, 2), ink=round(float(on.mean()), 2))
