"""小機器人學上樓梯（「AI 學會一件事」第 3 集）：ai_walk_sim.py 的平面七連桿，地面換成階梯（方塊接觸：踏面往上推、立面往旁邊推）。
先在平地練 500 代（128,000 次，和第 1 集一樣），再從那個腦袋接著在樓梯上練；影片的「第 N 次」是樓梯上的次數。
神經網路多 4 個輸入：每隻腳「腳底下的地板」和「腳尖前 20 公分的地板」比腳底高多少（模擬的測距感測器）。
執行：~/.local/share/video-skills/venv/bin/python ai_stairs_sim.py train [平地代數] [樓梯代數] [train.npz]；… export [train.npz]
地形 ter=[x0, 階高, 階深, 階數, 頂層平台長, 有沒有下樓(0/1)]；階數 0＝平地。"""
import os, sys, time, json
os.environ.setdefault("NUMBA_NUM_THREADS", "8")
import numpy as np, numba as nb
from ai_walk_sim import (rot, add_link, solve, LT, LS, HEEL, TOE, SOLE, M_T, M_TH, M_SH, M_F, I_T, I_TH, I_SH, I_F, TC, ARM,
                         DT, SUB, CTRL, KP, KD, TMAX, LO, HI, MID, AMP, KN, CN, KT, MU, PERIOD)
NI, NH, NO = 25, 24, 3
NP = NI*NH + NH + NH*NO + NO
RISE, RUN, NSTEP = 0.10, 0.26, 6          # 真樓梯階高 17 公分 × 腿長比（0.52/0.90）≈ 10 公分；階深配合它的大腳
SOLEX = np.array([HEEL, 0.0, 0.075, TOE])
BODY = np.array([[-.15,.02],[0.,.0],[.15,.02],[-.17,.2],[.17,.2],[-.17,.38],[.17,.38],[-.17,.55],[.17,.55],[-.16,.72],[0.,.72],[.18,.72]])

@nb.njit(cache=True, fastmath=True)
def hgt(x, ter):
    n = int(ter[3])
    if n == 0 or x < ter[0]: return 0.0
    x1 = ter[0] + (n-1)*ter[2] + ter[4]
    if x < x1: return ter[1]*min(n, int((x-ter[0])/ter[2])+1)
    if ter[5] < .5: return ter[1]*n
    return ter[1]*max(0, n-1-int((x-x1)/ter[2]))

@nb.njit(cache=True, fastmath=True)
def contact(b, q, qd, idx, vx, vz, n, ter):
    px, pz, ux, uz = q[0], q[1], qd[0], qd[1]
    for k in range(n):
        px += vx[k]; pz += vz[k]; ux -= vz[k]*qd[idx[k]]; uz += vx[k]*qd[idx[k]]
    h = hgt(px, ter)
    if pz >= h: return 0.0
    dz = h - pz; side = 0; dx = 1e9; ns = int(ter[3])
    if ns > 0 and h > 0 and pz >= h - ter[1]:
        x1 = ter[0] + (ns-1)*ter[2] + ter[4]
        if px < x1:
            k = min(ns, int((px-ter[0])/ter[2])+1); dx = px - (ter[0]+(k-1)*ter[2]); side = -1     # 上樓的立面，朝 -x
            if ter[5] > .5 and k == ns and x1-px < dx: dx = x1-px; side = 1
        else:
            dx = x1 + (int((px-x1)/ter[2])+1)*ter[2] - px; side = 1                               # 下樓的立面，朝 +x
    if side != 0 and dx < dz:
        fn = KN*dx - CN*side*ux
        if fn <= 0: return 0.0
        ft = -KT*uz; lim = MU*fn; ft = max(-lim, min(lim, ft))
        b[0] += side*fn; b[1] += ft
        for k in range(n): b[idx[k]] += -vz[k]*side*fn + vx[k]*ft
        return fn
    fn = KN*dz - CN*uz
    if fn <= 0: return 0.0
    ft = -KT*ux; lim = MU*fn; ft = max(-lim, min(lim, ft))
    b[0] += ft; b[1] += fn
    for k in range(n): b[idx[k]] += -vz[k]*ft + vx[k]*fn
    return fn

@nb.njit(cache=True, fastmath=True)
def act(th, o, out):
    p = NI*NH; r = p + NH; s = r + NH*NO; h = np.zeros(NH)
    for j in range(NH):
        a = th[p+j]
        for i in range(NI): a += th[j*NI+i]*o[i]
        h[j] = np.tanh(a)
    for k in range(NO):
        a = th[s+k]
        for j in range(NH): a += th[r+k*NH+j]*h[j]
        out[k] = np.tanh(a)

@nb.njit(cache=True, fastmath=True)
def rollout(th, seed, secs, ter, rec, stop, xs=0.0, bonus=0.0):
    """回傳 (分數, 往前幾公尺, 撐了幾秒, 髖最後在第幾階的高度上)。"""
    np.random.seed(seed)
    q = np.zeros(9); qd = np.zeros(9)
    q[2] = np.random.normal(0, .03)
    for s in (3, 6):
        q[s] = .15 + np.random.normal(0,.03); q[s+1] = q[s] - .3 + np.random.normal(0,.03); q[s+2] = 0.
    q[3] += .06; q[6] -= .06
    q[1] = LT*np.cos(.15) + LS*np.cos(.15) - SOLE + .005; q[0] = xs
    x0 = q[0]; score = 0.0; tgt = np.zeros(6); last = np.zeros(6); o = np.zeros(NI); out = np.zeros(3)
    M = np.zeros((9,9)); b = np.zeros(9); con = np.zeros(2); idx = np.zeros(3, np.int64); vx = np.zeros(3); vz = np.zeros(3)
    sen = np.zeros(4); N = int(secs*CTRL); fell = 0.0; tfall = -1.0; limp = 1.0; xmax = 0.0
    for t in range(N):
        if t < len(rec):
            rec[t,:9] = q; rec[t,9] = con[0]; rec[t,10] = con[1]; rec[t,11] = fell
        ph = 2*np.pi*(t/CTRL)/PERIOD; hg = hgt(q[0], ter)
        for leg in range(2):
            s = 3+3*leg
            ax, az = rot(q[s], 0., -LT); ex, ez = rot(q[s+1], 0., -LS); ax += q[0]+ex; az += q[1]+ez+SOLE
            sen[2*leg] = max(-3., min(3., (hgt(ax+.04, ter)-az)*10)); sen[2*leg+1] = max(-3., min(3., (hgt(ax+.20, ter)-az)*10))
        for leg in range(2):
            s = 3+3*leg; u = 3+3*(1-leg); pl = ph + np.pi*leg
            o[0] = (q[1]-hg-.55)*5; o[1] = q[2]*2; o[2] = qd[0]*.7; o[3] = qd[1]*.5; o[4] = qd[2]*.3
            for c, a0 in ((5, s), (12, u)):
                o[c] = q[a0]-q[2]; o[c+1] = q[a0+1]-q[a0]; o[c+2] = q[a0+2]
                o[c+3] = (qd[a0]-qd[2])*.12; o[c+4] = (qd[a0+1]-qd[a0])*.12; o[c+5] = qd[a0+2]*.12
            o[11] = con[leg] > 0; o[18] = con[1-leg] > 0
            o[19] = np.sin(pl); o[20] = np.cos(pl)
            o[21] = sen[2*leg]; o[22] = sen[2*leg+1]; o[23] = sen[2-2*leg]; o[24] = sen[3-2*leg]
            act(th, o, out)
            for k in range(3):
                a = tgt[leg*3+k]; tgt[leg*3+k] = a + .5*(MID[k] + AMP[k]*out[k] - a)
        pw = 0.0
        for _ in range(SUB):
            M[:] = 0; b[:] = 0; con[:] = 0
            idx[0] = 2; vx[0], vz[0] = rot(q[2], 0., TC); add_link(M, b, M_T, I_T, idx, vx, vz, 1, qd)
            body = 0.0
            for i in range(len(BODY)):
                bx, bz = (-.09, -.02) if i == 0 and limp < 1 else (BODY[i,0], BODY[i,1])
                vx[0], vz[0] = rot(q[2], bx, bz); body += contact(b, q, qd, idx, vx, vz, 1, ter)
            if body > 0: fell = 1.0
            if fell >= 1: limp = max(0., limp - DT/.25)
            for leg in range(2):
                s = 3+3*leg; idx[0], idx[1], idx[2] = s, s+1, s+2
                vx[0], vz[0] = rot(q[s], 0., -LT/2); add_link(M, b, M_TH, I_TH, idx, vx, vz, 1, qd)
                vx[0] *= 2; vz[0] *= 2
                kx, kz = rot(q[s], .035, -LT); sx, sz = vx[0], vz[0]; vx[0], vz[0] = kx, kz
                if contact(b, q, qd, idx, vx, vz, 1, ter) > 0: fell = max(fell, .5)
                vx[0], vz[0] = sx, sz
                vx[1], vz[1] = rot(q[s+1], 0., -LS/2); add_link(M, b, M_SH, I_SH, idx, vx, vz, 2, qd)
                px_, pz_ = rot(q[s+1], .04, -LS*.5); sx, sz = vx[1], vz[1]; vx[1], vz[1] = px_, pz_     # 小腿前緣中段：不讓階梯角穿過小腿
                contact(b, q, qd, idx, vx, vz, 2, ter); vx[1], vz[1] = sx*2, sz*2
                vx[2], vz[2] = rot(q[s+2], .03, -.03); add_link(M, b, M_F, I_F, idx, vx, vz, 3, qd)
                for i in range(4):
                    vx[2], vz[2] = rot(q[s+2], SOLEX[i], SOLE); con[leg] += contact(b, q, qd, idx, vx, vz, 3, ter)
                vx[2], vz[2] = rot(q[s+2], TOE, .0); contact(b, q, qd, idx, vx, vz, 3, ter)            # 鞋尖上緣
                for k in range(3):
                    c = s+k; p = 2 if k == 0 else c-1
                    a = q[c]-q[p]; w = qd[c]-qd[p]
                    tau = KP[k]*(tgt[leg*3+k]-a) - KD[k]*w
                    tau = limp*max(-TMAX[k], min(TMAX[k], tau)) - (1-limp)*.03*w; pw += abs(tau*w)
                    if a < LO[k]: tau += 400*(LO[k]-a) - 2*w
                    elif a > HI[k]: tau += 400*(HI[k]-a) - 2*w
                    b[c] += tau; b[p] -= tau
                    M[c,c] += ARM; M[p,p] += ARM; M[c,p] -= ARM; M[p,c] -= ARM
            solve(M, b)
            for i in range(9): qd[i] += DT*b[i]
            for i in range(9): q[i] += DT*qd[i]
        if not np.isfinite(q[0]) or abs(qd[0]) > 30: return -10.0, 0.0, t/CTRL, 0.0
        jerk = 0.0
        for i in range(6): jerk += (tgt[i]-last[i])**2; last[i] = tgt[i]
        v = qd[0]
        if fell > 0 and tfall < 0: tfall = t/CTRL
        if tfall < 0:
            if bonus > 0: score += bonus*(hgt(max(xmax, q[0]), ter)-hgt(xmax, ter))/max(ter[1], 1e-6)     # 第二輪的計分：髖每多上一階加分，站著不動的分數降到 0.1
            xmax = max(xmax, q[0])
            score += (1.6*min(v, 1.3) + (.5 if bonus == 0 else .1) - 1.2*q[2]**2 - .02*qd[2]**2 - .15*qd[1]**2 - .25*jerk - .0006*pw/SUB)/CTRL
        elif stop: return score, xmax-x0, tfall, hgt(xmax, ter)
    return score, xmax-x0, (tfall if tfall >= 0 else secs), hgt(xmax, ter)

@nb.njit(parallel=True, cache=True)
def evaluate(P, seeds, secs, T, bonus=0.0):
    n = len(P); R = np.zeros((n,4)); e = np.zeros((0,12))
    for i in nb.prange(n):
        a = rollout(P[i], seeds[i], secs, T[i], e, True, 0.0, bonus)
        for k in range(4): R[i,k] = a[k]
    return R

FLAT = np.array([0., RISE, RUN, 0., 3., 0.])
def stairs(x0=1.5, rise=RISE, n=NSTEP, down=0., top=3.): return np.array([x0, rise, RUN, n, top, down])
TEST = np.array([stairs(1.2+.05*i) for i in range(8)])

def train(flat, st, out="train.npz", seed=7, half=128, sig=.08, lr=.03):
    rng = np.random.default_rng(seed); th = rng.normal(0, .15, NP)
    m = np.zeros(NP); v = np.zeros(NP); hist = [th.copy()]; log = []; t0 = time.time()
    for g in range(flat+st):
        if g == flat: m[:] = 0; v[:] = 0                       # 換任務：動量歸零，腦袋照舊
        eps = rng.normal(size=(half, NP)); P = np.concatenate([th+sig*eps, th-sig*eps])
        sd = np.tile(rng.integers(1, 2**31, half), 2)
        if g < flat: T = np.tile(FLAT, (2*half, 1))
        else: T = np.tile(np.array([stairs(rng.uniform(1.0, 2.0), rng.uniform(.085, .105)) if i % 8 else FLAT for i in range(half)]), (2, 1))
        f = evaluate(P, sd, 10., T)[:,0]
        rk = np.empty(len(f)); rk[np.argsort(f)] = np.arange(len(f)); rk = rk/(len(f)-1) - .5
        gr = (rk[:half]-rk[half:]) @ eps/(half*sig) - .003*th
        k = g if g < flat else g-flat
        m = .9*m + .1*gr; v = .99*v + .01*gr**2
        th = th + lr*(m/(1-.9**(k+1)))/(np.sqrt(v/(1-.99**(k+1)))+1e-8)
        hist.append(th.copy())
        if g % 20 == 0 or g in (flat-1, flat+st-1):
            c = evaluate(np.tile(th, (8,1)), np.arange(100, 108), 10., np.tile(FLAT, (8,1))); s = evaluate(np.tile(th, (8,1)), np.arange(100, 108), 10., TEST)
            log.append([g+1, c[:,1].mean(), c[:,2].mean(), s[:,3].mean()/RISE, (s[:,2] >= 10).sum()])
            print(f"第{g+1:4d}代 平地走{c[:,1].mean():5.2f}m 撐{c[:,2].mean():4.1f}s｜樓梯 平均到第{s[:,3].mean()/RISE:4.1f}階 沒倒{(s[:,2] >= 10).sum()}/8 走{s[:,1].mean():5.2f}m  {time.time()-t0:5.0f}s", flush=True)
            np.savez_compressed(out, hist=np.array(hist, np.float32), log=np.array(log), flat=flat)

def train2(src, st, out, seed=8, half=128, sig=.08, lr=.03, bonus=2.0):
    """第二輪：從同一個平地腦袋重新開始，計分改成每上一階加分，階高從 3 成慢慢加到全高（前半段）。"""
    Z = np.load(src); th = Z["hist"][int(Z["flat"])].astype(float); rng = np.random.default_rng(seed)
    m = np.zeros(NP); v = np.zeros(NP); hist = [th.copy()]; log = []; t0 = time.time()
    for g in range(st):
        cur = min(1., .3+.7*g/(.5*st)); eps = rng.normal(size=(half, NP)); P = np.concatenate([th+sig*eps, th-sig*eps])
        sd = np.tile(rng.integers(1, 2**31, half), 2)
        T = np.tile(np.array([stairs(rng.uniform(1.0, 2.0), cur*rng.uniform(.085, .105)) if i % 8 else FLAT for i in range(half)]), (2, 1))
        f = evaluate(P, sd, 10., T, bonus)[:,0]
        rk = np.empty(len(f)); rk[np.argsort(f)] = np.arange(len(f)); rk = rk/(len(f)-1) - .5
        gr = (rk[:half]-rk[half:]) @ eps/(half*sig) - .003*th
        m = .9*m + .1*gr; v = .99*v + .01*gr**2
        th = th + lr*(m/(1-.9**(g+1)))/(np.sqrt(v/(1-.99**(g+1)))+1e-8)
        hist.append(th.copy())
        if g % 20 == 0 or g == st-1:
            s = evaluate(np.tile(th, (8,1)), np.arange(100, 108), 10., TEST)
            log.append([g+1, cur, s[:,3].mean()/RISE, (s[:,2] >= 10).sum()])
            print(f"第{g+1:4d}代 階高{cur*100:3.0f}% 全高樓梯：平均到第{s[:,3].mean()/RISE:4.1f}階 沒倒{(s[:,2] >= 10).sum()}/8 走{s[:,1].mean():5.2f}m  {time.time()-t0:5.0f}s", flush=True)
            np.savez_compressed(out, hist=np.array(hist, np.float32), log=np.array(log), flat=0)

SHOW = stairs(1.5, RISE, NSTEP, 1., 1.6)      # 影片裡那一座：上 6 階、平台 1.6 公尺、另一邊下 6 階（下樓沒練過）
def feet(r, ter=SHOW):
    """每個時刻兩隻腳踝的位置；回傳 (還沒倒之前踩到過最高第幾階, 第一次踩上每一階的時刻)。"""
    best = 0; first = {}
    for i in range(len(r)):
        if r[i,11] > 0: break
        for leg in range(2):
            s = 3+3*leg; ax = r[i,0]+np.sin(r[i,s])*LT+np.sin(r[i,s+1])*LS
            if r[i,9+leg] > 0:
                k = int(round(hgt(ax+.04, ter)/RISE)); best = max(best, k)
                if k not in first: first[k] = i/50
    return best, first
def rec(th, seed, secs, ter=SHOW, xs=0.):
    r = np.zeros((int(secs*50), 12)); return r, rollout(th, seed, secs, ter, r, False, xs)
def explore(train):
    Z = np.load(train); H = Z["hist"].astype(float); flat = int(Z["flat"])
    for g in list(range(flat, flat+60, 4))+list(range(flat+60, len(H), 20))+[len(H)-1]:
        out = []
        for seed in (100, 101, 102, 103):
            r, s = rec(H[g], seed, 12.); b, f = feet(r); fell = s[2] < 12
            out.append(f"{b}{'x' if fell else 'o'}{s[2]:4.1f}s x{r[-1,0]:5.2f}")
        print(g-flat, (g-flat)*256, " | ".join(out), flush=True)

NC = 20
def export(t1, t2, out=None):
    """每一幕錄成 50 Hz 姿勢＋量到的數字（字卡、說明只能寫這裡有的）。t1＝第一輪（原本的計分）、t2＝第二輪（每上一階加分）。"""
    Z = np.load(t1); H1 = Z["hist"].astype(float); F = int(Z["flat"]); H2 = np.load(t2)["hist"].astype(float); D = {}; info = {}; T = 0.; shots = []
    XE = SHOW[0]+(NSTEP-1)*RUN+SHOW[4]
    def one(n, th, seed, t0, L, tries, xs=0., secs=9.):
        nonlocal T
        r, s = rec(th, seed, secs, SHOW, xs); b, f = feet(r); D[n] = r
        info[n] = dict(tries=tries, seed=seed, t0=t0, best_step=b, fell_at=(round(s[2], 2) if s[2] < secs else None), x_end=round(float(r[-1,0]), 2),
                       first=[round(f[k], 2) for k in sorted(f) if k > 0]); shots.append([n, round(T, 3), round(T+L, 3)]); T += L
    def crowd(n, th, t0, L, tries):
        nonlocal T
        rng = np.random.default_rng(5); R = [rec(th+.08*rng.normal(size=NP), 1000+i, 8.) for i in range(NC)]; D[n] = np.array([r for r, _ in R]); k = int((t0+L)*50)-1   # 同一代真的會試的變化（σ=0.08，和訓練時一樣）
        top = [bool(r[k,11] < .4 and r[k,0] > SHOW[0]+(NSTEP-1)*RUN+.05) for r, _ in R]; best = [feet(r)[0] for r, _ in R]
        info[n] = dict(tries=tries, t0=t0, n=NC, on_top_at_cut=int(sum(top)), reached_top=int(sum(b >= NSTEP for b in best)), fallen_at_cut=int(sum(r[k,11] > .4 for r, _ in R)), best=best)
        shots.append([n, round(T, 3), round(T+L, 3)]); T += L
    one("a", H1[F], 101, .30, 2.3, 1)                                   # 只會走平地的腦袋第一次碰到樓梯
    one("s", H1[F+40], 100, .20, 2.2, 40*256, xs=.75)                   # 第一輪 10,240 次：學會站在樓梯前不動
    one("c", H2[80], 103, .80, 2.7, 80*256)                             # 第二輪（新計分）20,480 次
    crowd("b", H2[280], .55, 2.5, 280*256)
    one("e", H2[-1], 100, .85, 2.6, (len(H2)-1)*256)
    crowd("f", H2[-1], .55, 2.6, (len(H2)-1)*256)
    one("g", H2[-1], 101, 1.55, 4.6, (len(H2)-1)*256)                   # 出題：下樓（沒練過）
    shots.append(["h", round(T, 3), round(T+.5, 3)])
    R = [rec(H2[-1], sd, 12.) for sd in range(100, 160)]; B = [feet(r)[0] for r, _ in R]
    info["test60"] = dict(reached_top=int(sum(b >= NSTEP for b in B)), whole_course=int(sum(s[2] >= 12 for _, s in R)), n=60)
    info["taller"] = {f"{int(round(h*100))}cm": int(sum(rec(H2[-1], sd, 8., stairs(1.5, h, NSTEP, 0., 3.))[1][2] >= 8 for sd in range(100, 140))) for h in (.12, .15)}
    info["stage1_total_tries"] = (len(H1)-1-F)*256; info["flat_tries"] = F*256; info["ter"] = [float(v) for v in SHOW]; info["nc"] = NC; info["shots"] = shots; info["robot_kg"] = 11.2
    info["stage1_x_after_8s"] = round(float(rec(H1[-1], 100, 8.)[0][-1,0]), 2)
    np.savez_compressed(out or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data_ai_stairs.npz"), info=np.array(json.dumps(info)), **{k: v.astype(np.float32) for k, v in D.items()})
    print(json.dumps(info))

if __name__ == "__main__" and sys.argv[1] == "export":
    export(*sys.argv[2:5])

if __name__ == "__main__" and sys.argv[1] == "explore":
    explore(sys.argv[2])

if __name__ == "__main__" and sys.argv[1] == "train2":
    train2(sys.argv[2], int(sys.argv[3]), sys.argv[4])

if __name__ == "__main__" and sys.argv[1] == "train":
    train(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
