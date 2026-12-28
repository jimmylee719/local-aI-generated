"""小機器人學走路：平面（側面）七連桿物理＋神經網路，用演化策略（ES）從隨機開始學。
「AI 學會一件事」系列共用（world_ai_walk.py 起）：換任務＝改 rollout 的得分和開場姿勢，其他沿用。
執行：~/.local/share/video-skills/venv/bin/python ai_walk_sim.py train [代數] [train.npz]   # 500 代約 2 分鐘，種子固定
      … ai_walk_sim.py export [train.npz]   # 錄每一幕的姿勢到 data_ai_walk.npz（train.npz 不進 repo，重練會一樣）
身體碰地以後馬達 0.25 秒內斷電（limp），才會自然癱下，不會躺著還在踢腿。訓練時碰地就結束，所以不影響學習。
座標 x 往前、z 往上（公尺）。q=[髖x,髖z,身體角, 左大腿,左小腿,左腳, 右大腿,右小腿,右腳]，都是絕對角、逆時針為正。"""
import os, sys, time
os.environ.setdefault("NUMBA_NUM_THREADS", "8")
import numpy as np, numba as nb
LT, LS = 0.26, 0.26                       # 大腿、小腿長
HEEL, TOE, SOLE = -0.07, 0.15, -0.05      # 腳跟、腳尖、腳底（相對腳踝）
M_T, M_TH, M_SH, M_F = 7.0, 1.0, 0.7, 0.4
I_T, I_TH, I_SH, I_F = 0.22, 0.008, 0.006, 0.002
TC = 0.24                                 # 身體重心在髖上方
ARM = 0.02
DT, SUB, CTRL = 1/2000, 40, 50            # 控制 50Hz
KP = np.array([160., 160., 60.]); KD = np.array([5., 5., 2.]); TMAX = np.array([70., 70., 35.])
LO = np.array([-0.7, -2.0, -0.6]); HI = np.array([1.2, -0.05, 0.6])
MID = np.array([0.15, -0.45, 0.25]); AMP = np.array([0.8, 0.9, 0.6])
KN, CN, KT, MU = 2.5e4, 220., 350., 0.9
PERIOD = 0.72
NI, NH, NO = 21, 24, 3
NP = NI*NH + NH + NH*NO + NO
# 身體外形會碰地的點（相對髖）：下緣前後、上緣前後、頭頂前後
BODY = np.array([[-.15,.02],[.15,.02],[-.17,.38],[.17,.38],[-.16,.72],[.18,.72]])

@nb.njit(cache=True, fastmath=True)
def rot(a, x, z):
    c, s = np.cos(a), np.sin(a); return c*x - s*z, s*x + c*z

@nb.njit(cache=True, fastmath=True)
def add_link(M, b, m, I, idx, vx, vz, n, qd):
    # 重心 = 髖 + Σ 向量_k（已轉到世界），每個向量只跟著自己的絕對角 idx[k] 轉
    ax = az = 0.0
    M[0,0] += m; M[1,1] += m
    for k in range(n):
        i = idx[k]; jx, jz = -vz[k], vx[k]; w2 = qd[i]**2
        ax -= w2*vx[k]; az -= w2*vz[k]
        M[0,i] += m*jx; M[i,0] += m*jx; M[1,i] += m*jz; M[i,1] += m*jz
        for l in range(n):
            j = idx[l]; M[i,j] += m*(jx*-vz[l] + jz*vx[l])
    M[idx[n-1], idx[n-1]] += I
    fx, fz = -m*ax, -m*az - m*9.81
    b[0] += fx; b[1] += fz
    for k in range(n): b[idx[k]] += -vz[k]*fx + vx[k]*fz

@nb.njit(cache=True, fastmath=True)
def contact(b, q, qd, idx, vx, vz, n):
    px, pz, ux, uz = q[0], q[1], qd[0], qd[1]
    for k in range(n):
        px += vx[k]; pz += vz[k]; ux -= vz[k]*qd[idx[k]]; uz += vx[k]*qd[idx[k]]
    if pz >= 0: return 0.0
    fn = -KN*pz - CN*uz
    if fn <= 0: return 0.0
    ft = -KT*ux; lim = MU*fn
    ft = max(-lim, min(lim, ft))
    b[0] += ft; b[1] += fn
    for k in range(n): b[idx[k]] += -vz[k]*ft + vx[k]*fn
    return fn

@nb.njit(cache=True, fastmath=True)
def solve(M, b):
    n = 9
    for i in range(n):                     # Cholesky 就地解
        for j in range(i+1):
            s = M[i,j]
            for k in range(j): s -= M[i,k]*M[j,k]
            if i == j: M[i,i] = np.sqrt(max(s, 1e-9))
            else: M[i,j] = s/M[j,j]
    for i in range(n):
        for k in range(i): b[i] -= M[i,k]*b[k]
        b[i] /= M[i,i]
    for i in range(n-1, -1, -1):
        for k in range(i+1, n): b[i] -= M[k,i]*b[k]
        b[i] /= M[i,i]

@nb.njit(cache=True, fastmath=True)
def act(th, o, out):
    p = NI*NH; r = p + NH; s = r + NH*NO
    h = np.zeros(NH)
    for j in range(NH):
        a = th[p+j]
        for i in range(NI): a += th[j*NI+i]*o[i]
        h[j] = np.tanh(a)
    for k in range(NO):
        a = th[s+k]
        for j in range(NH): a += th[r+k*NH+j]*h[j]
        out[k] = np.tanh(a)

@nb.njit(cache=True, fastmath=True)
def rollout(th, seed, secs, push_t, push_j, rec, stop):
    """回傳 (分數, 走了幾公尺, 撐了幾秒)。rec 有空間就記每個控制步的姿勢。stop=跌倒就結束。"""
    np.random.seed(seed)
    q = np.zeros(9); qd = np.zeros(9)
    q[2] = np.random.normal(0, .03)
    for s in (3, 6):
        q[s] = .15 + np.random.normal(0,.03); q[s+1] = q[s] - .3 + np.random.normal(0,.03); q[s+2] = 0.
    q[3] += .06; q[6] -= .06
    q[1] = LT*np.cos(.15) + LS*np.cos(.15) - SOLE + .005
    x0 = q[0]; score = 0.0; tgt = np.zeros(6); last = np.zeros(6); o = np.zeros(NI); out = np.zeros(3)
    M = np.zeros((9,9)); b = np.zeros(9); con = np.zeros(2); idx = np.zeros(3, np.int64); vx = np.zeros(3); vz = np.zeros(3)
    N = int(secs*CTRL); fell = 0.0; tfall = -1.0; limp = 1.0
    for t in range(N):
        if t < len(rec):
            rec[t,:9] = q; rec[t,9] = con[0]; rec[t,10] = con[1]; rec[t,11] = fell
        ph = 2*np.pi*(t/CTRL)/PERIOD
        for leg in range(2):
            s = 3+3*leg; u = 3+3*(1-leg); pl = ph + np.pi*leg
            o[0] = (q[1]-.55)*5; o[1] = q[2]*2; o[2] = qd[0]*.7; o[3] = qd[1]*.5; o[4] = qd[2]*.3
            for c, a0 in ((5, s), (12, u)):
                o[c] = q[a0]-q[2]; o[c+1] = q[a0+1]-q[a0]; o[c+2] = q[a0+2]
                o[c+3] = (qd[a0]-qd[2])*.12; o[c+4] = (qd[a0+1]-qd[a0])*.12; o[c+5] = qd[a0+2]*.12
            o[11] = con[leg] > 0; o[18] = con[1-leg] > 0
            o[19] = np.sin(pl); o[20] = np.cos(pl)
            act(th, o, out)
            for k in range(3):
                a = tgt[leg*3+k]; tgt[leg*3+k] = a + .5*(MID[k] + AMP[k]*out[k] - a)   # 馬達目標平滑一點
        pw = 0.0
        for _ in range(SUB):
            M[:] = 0; b[:] = 0; con[:] = 0
            idx[0] = 2; vx[0], vz[0] = rot(q[2], 0., TC); add_link(M, b, M_T, I_T, idx, vx, vz, 1, qd)
            body = 0.0
            for i in range(len(BODY)):
                bx, bz = (-.09, -.02) if i == 0 and limp < 1 else (BODY[i,0], BODY[i,1])   # 倒地後背部下緣改用圓的，不然會卡在尖角上慢慢倒
                vx[0], vz[0] = rot(q[2], bx, bz); body += contact(b, q, qd, idx, vx, vz, 1)
            if body > 0: fell = 1.0
            if fell >= 1: limp = max(0., limp - DT/.25)
            for leg in range(2):
                s = 3+3*leg; idx[0], idx[1], idx[2] = s, s+1, s+2
                vx[0], vz[0] = rot(q[s], 0., -LT/2); add_link(M, b, M_TH, I_TH, idx, vx, vz, 1, qd)
                vx[0] *= 2; vz[0] *= 2
                kx, kz = rot(q[s], .035, -LT); sx, sz = vx[0], vz[0]; vx[0], vz[0] = kx, kz
                if contact(b, q, qd, idx, vx, vz, 1) > 0: fell = max(fell, .5)
                vx[0], vz[0] = sx, sz
                vx[1], vz[1] = rot(q[s+1], 0., -LS/2); add_link(M, b, M_SH, I_SH, idx, vx, vz, 2, qd)
                vx[1] *= 2; vz[1] *= 2
                vx[2], vz[2] = rot(q[s+2], .03, -.03); add_link(M, b, M_F, I_F, idx, vx, vz, 3, qd)
                for fx in (HEEL, TOE):
                    vx[2], vz[2] = rot(q[s+2], fx, SOLE); con[leg] += contact(b, q, qd, idx, vx, vz, 3)
                for k in range(3):
                    c = s+k; p = 2 if k == 0 else c-1
                    a = q[c]-q[p]; w = qd[c]-qd[p]
                    tau = KP[k]*(tgt[leg*3+k]-a) - KD[k]*w
                    tau = limp*max(-TMAX[k], min(TMAX[k], tau)) - (1-limp)*.03*w; pw += abs(tau*w)
                    if a < LO[k]: tau += 400*(LO[k]-a) - 2*w
                    elif a > HI[k]: tau += 400*(HI[k]-a) - 2*w
                    b[c] += tau; b[p] -= tau
                    M[c,c] += ARM; M[p,p] += ARM; M[c,p] -= ARM; M[p,c] -= ARM
            for i in range(len(push_t)):
                if push_t[i] <= t/CTRL < push_t[i] + .0999:   # 被球撞到：0.1 秒內給的衝量（N·s），打在身體上半
                    f = push_j[i]/.1; vx[0], vz[0] = rot(q[2], 0., .35)
                    b[0] += f; b[2] += -vz[0]*f
            solve(M, b)
            for i in range(9): qd[i] += DT*b[i]
            for i in range(9): q[i] += DT*qd[i]
        if not np.isfinite(q[0]) or abs(qd[0]) > 30: return -10.0, 0.0, t/CTRL
        jerk = 0.0
        for i in range(6): jerk += (tgt[i]-last[i])**2; last[i] = tgt[i]
        v = qd[0]
        if fell > 0 and tfall < 0: tfall = t/CTRL
        if tfall < 0:
            score += (1.6*min(v, 1.3) + .5 - 1.2*q[2]**2 - .02*qd[2]**2 - .15*qd[1]**2 - .25*jerk - .0006*pw/SUB)/CTRL
        elif stop: return score, q[0]-x0, tfall
    return score, q[0]-x0, (tfall if tfall >= 0 else secs)

@nb.njit(parallel=True, cache=True)
def evaluate(P, seeds, secs):
    n = len(P); R = np.zeros((n,3)); e = np.zeros((0,12))
    for i in nb.prange(n):
        a, d, s = rollout(P[i], seeds[i], secs, np.zeros(0), np.zeros(0), e, True); R[i,0] = a; R[i,1] = d; R[i,2] = s
    return R

def train(gens, out="train.npz", seed=7, half=128, sig=.08, lr=.03):
    rng = np.random.default_rng(seed); th = rng.normal(0, .15, NP)
    m = np.zeros(NP); v = np.zeros(NP); hist = [th.copy()]; log = []; t0 = time.time()
    for g in range(gens):
        eps = rng.normal(size=(half, NP)); P = np.concatenate([th+sig*eps, th-sig*eps])
        sd = np.tile(rng.integers(1, 2**31, half), 2)
        R = evaluate(P, sd, 10.); f = R[:,0]
        rk = np.empty(len(f)); rk[np.argsort(f)] = np.arange(len(f)); rk = rk/(len(f)-1) - .5
        gr = (rk[:half]-rk[half:]) @ eps/(half*sig) - .003*th
        m = .9*m + .1*gr; v = .99*v + .01*gr**2
        th = th + lr*(m/(1-.9**(g+1)))/(np.sqrt(v/(1-.99**(g+1)))+1e-8)
        c = evaluate(np.tile(th, (8,1)), np.arange(100, 108), 10.)
        hist.append(th.copy()); log.append([(g+1)*2*half, c[:,0].mean(), c[:,1].mean(), c[:,2].mean()])
        if g % 20 == 0 or g == gens-1:
            print(f"第{g+1:4d}代 試了{(g+1)*2*half:7d}次 分數{c[:,0].mean():6.2f} 走{c[:,1].mean():6.2f}m 撐{c[:,2].mean():5.1f}s  {time.time()-t0:5.0f}s", flush=True)
            np.savez_compressed(out, hist=np.array(hist, np.float32), log=np.array(log))
def export(train="train.npz", out=None):
    """每一幕錄成 50 Hz 姿勢＋量到的數字（字卡、說明只能寫這裡有的）。"""
    import json
    H = np.load(train)["hist"].astype(float); D = {}; info = {}; no = np.zeros(0)
    def rec(th, seed, secs, pt=no, pj=no):
        r = np.zeros((int(secs*50), 12)); return r, rollout(th, seed, secs, np.array(pt, float), np.array(pj, float), r, False)
    for n, g, secs in (("a",0,4.), ("c",10,8.), ("d",30,8.), ("e",500,8.)):
        D[n], s = rec(H[g], 100, secs); info[n] = dict(gen=g, tries=g*256, dist=round(s[1],2), upright=round(s[2],2), v=round((D[n][-1,0]-D[n][-150,0])/3,2))
    rng = np.random.default_rng(5); N = 54          # 群體：同一代真的會試的變化（σ=0.08，和訓練時一樣）
    for n, g in (("b",3), ("f",500)):
        R = [rec(H[g]+.08*rng.normal(size=NP), 1000+i, 6.) for i in range(N)]; up = [s[2] for _, s in R]; D[n] = np.array([r for r, _ in R])
        info[n] = dict(gen=g, tries=g*256, standing_at_2p5=sum(u > 2.5 for u in up), standing_at_6=sum(u >= 6 for u in up), n=N)
    best = []                                         # 砸球：三顆足球撐住，最後一顆 3 公斤藥球（20 N·s）
    for t0 in np.arange(2.4, 3.2, .04):
        for gap in np.arange(.56, .9, .04):
            r, s = rec(H[500], 100, 9., [t0+k*gap for k in range(3)], [-9.]*3)
            if s[2] >= 9: i = int(t0*50); best.append((np.abs(r[i:i+150,2]).max(), t0, gap))
    wob, t0, gap = max(best); ts = [t0+k*gap for k in range(3)]
    for tb in np.arange(ts[-1]+1., ts[-1]+1.8, .06):
        r, s = rec(H[500], 100, tb+3, ts+[tb], [-9.]*3+[-20.])
        if s[2]-tb < .75: break
    D["g"] = r; info["g"] = dict(tries=128000, soccer_t=ts, soccer_Ns=9., big_t=float(tb), big_Ns=20, fell_after=round(s[2]-tb,2), max_lean_deg=round(float(np.degrees(wob)),1))
    np.savez_compressed(out or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data_ai_walk.npz"),
                        info=np.array(json.dumps(info, default=float)), **{k: v.astype(np.float32) for k, v in D.items()})
    print(json.dumps(info, default=float))

if __name__ == "__main__" and sys.argv[1] == "train":
    train(int(sys.argv[2]) if len(sys.argv) > 2 else 60, sys.argv[3] if len(sys.argv) > 3 else "train.npz")

if __name__ == "__main__" and sys.argv[1] == "export":
    export(*sys.argv[2:3])
