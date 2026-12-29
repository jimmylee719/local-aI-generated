"""小機器人學爬起來（「AI 學會一件事」第 2 集）：ai_walk_sim.py 的平面物理加上兩節手臂，從倒地開始，得分＝頭高＋站直站穩。
執行：~/.local/share/video-skills/venv/bin/python ai_getup_sim.py train [代數] [train.npz]；… export [train.npz]；… scan [train.npz]
被撞倒、身體碰地後馬達先斷電 LIMP 秒（才會自然癱下），再交給神經網路。負重＝背上的沙袋（練的時候沒有）。
q=[髖x,髖z,身體角, 然後每側 5 節：大腿,小腿,腳,上臂,前臂]，都是絕對角、逆時針為正，x 往前、z 往上（公尺）。"""
import os, sys, time, json
os.environ.setdefault("NUMBA_NUM_THREADS", "8")
import numpy as np, numba as nb
from ai_walk_sim import rot, add_link, contact, LT, LS, HEEL, TOE, SOLE
SH, LU, LF, HR = .29, .15, .165, .034        # 肩高、上臂、前臂（到手掌心）、手掌半徑
ND = 13; NJ = 5
DT, SUB, CTRL = 1/1000, 20, 50
KP = np.array([130., 130., 60., 55., 40.]); KD = np.array([7., 7., 2.5, 3., 2.2]); TMAX = np.array([60., 60., 32., 28., 20.])
LO = np.array([-.6, -2.35, -.7, -1.5, .0]); HI = np.array([2.10, -.05, .75, 2.0, 2.2])
MID = (LO+HI)/2; AMP = (HI-LO)/2*1.05
NI, NH, NO = 31, 32, 5
NP = NI*NH + NH + NH*NO + NO
LIMP = .5; LIFT_END = .55
def outline():
    P = []
    for cz, hx, hz, n, A in ((.560, .166, .160, 2.9, (-90, -60, -35, 0, 35, 60, 90, 120, 145, 180, 215, 240)), (.195, .142, .165, 2.7, (-60, -20, 25, 155))):
        for a in A:
            c, s = np.cos(np.radians(a)), np.sin(np.radians(a)); k = (abs(c)**n+abs(s)**n)**(-1/n); P.append((c*k*hx, cz+s*k*hz))
    return np.array(P[1:] + [(-.172, .13), (-.172, .29), (-.10, -.03), (.10, -.03)])
BODY = outline(); BAG = np.array([(-.345, .13), (-.345, .33), (-.26, .07), (-.26, .39)])

@nb.njit(cache=True, fastmath=True)
def solve(M, b):
    n = ND
    for i in range(n):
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
def rollout(th, seed, secs, kind, push_t, push_j, bag, lift, rec):
    """kind 0 趴、1 躺、2 站著。回傳 (分數, 第一次站穩的時刻或 -1, 結束時站著嗎, 站穩後又倒幾次)。"""
    np.random.seed(seed); q = np.zeros(ND); qd = np.zeros(ND); N = int(secs*CTRL)
    if kind == 2:
        for s in (3, 8):
            q[s] = .22+np.random.normal(0,.02); q[s+1] = q[s]-.44; q[s+2] = 0.; q[s+3] = .05; q[s+4] = .35
        q[1] = LT*np.cos(.22)+LS*np.cos(.22)-SOLE+.003; limp = 1.; wait = 0.
    elif kind == 3:                          # 半蹲：只在訓練時出現的起始姿勢
        q[2] = np.random.uniform(-.9, .35); u = np.random.uniform(.3, 1.)
        for s in (3, 8):
            q[s] = np.random.uniform(.5, 1.25)*u+np.random.normal(0,.1); q[s+1] = q[s]-np.random.uniform(1.2, 2.1)*u; q[s+2] = 0.
            q[s+3] = q[2]+np.random.uniform(0.,1.2); q[s+4] = q[s+3]+np.random.uniform(.1,1.)
        q[1] = max(LT*np.cos(q[3])+LS*np.cos(q[4]), LT*np.cos(q[8])+LS*np.cos(q[9]))-SOLE+.003; limp = 1.; wait = 0.
    else:
        q[2] = (-1. if kind == 0 else 1.)*np.random.uniform(1.25, 1.75)
        for s in (3, 8):
            q[s] = q[2]+np.random.uniform(-.2,.9); q[s+1] = q[s]-np.random.uniform(.1,1.2); q[s+2] = q[s+1]+np.random.uniform(-.4,.4)
            q[s+3] = q[2]+np.random.uniform(-.6,1.8); q[s+4] = q[s+3]+np.random.uniform(.1,1.2)
        q[1] = .42; limp = 0.; wait = LIMP+.35
    M = np.zeros((ND,ND)); b = np.zeros(ND); con = np.zeros(4); idx = np.zeros(3, np.int64); vx = np.zeros(3); vz = np.zeros(3)
    tgt = np.zeros(10); last = np.zeros(10); o = np.zeros(NI); out = np.zeros(NO)
    for g in range(2):
        for k in range(NJ): tgt[g*5+k] = q[3+g*5+k]-(q[2] if k in (0,3) else q[2+g*5+k])
    score = 0.; air = 0.; kn = 0.; body = 0.; up = 0; tup = -1.; was = kind == 2; falls = 0
    for t in range(N):
        if t < len(rec):
            rec[t,:ND] = q; rec[t,13:17] = con; rec[t,17] = limp; rec[t,18] = float(up)/CTRL
        for g in range(2):
            o[0] = (q[1]-.35)*4; o[1] = np.sin(q[2])*1.5; o[2] = np.cos(q[2])*1.5; o[3] = qd[0]*.6; o[4] = qd[1]*.5; o[5] = qd[2]*.25
            for w in range(2):
                s = 3+5*(g if w == 0 else 1-g); c = 6+12*w; gg = g if w == 0 else 1-g
                for k in range(NJ):
                    p = 2 if k in (0,3) else s+k-1
                    o[c+k] = (q[s+k]-q[p]-MID[k])/AMP[k]*1.3; o[c+5+k] = (qd[s+k]-qd[p])*.1
                o[c+10] = con[gg] > 0; o[c+11] = con[2+gg] > 0
            o[30] = q[3+5*g+2]
            act(th, o, out)
            for k in range(NO):
                a = tgt[g*5+k]; tgt[g*5+k] = a+.3*(MID[k]+AMP[k]*out[k]-a)
        pw = 0.
        for _ in range(SUB):
            M[:] = 0; b[:] = 0; con[:] = 0; kn = 0.
            idx[0] = 2; vx[0], vz[0] = rot(q[2], 0., .24); add_link(M, b, 7., .22, idx, vx, vz, 1, qd)
            if bag > 0: vx[0], vz[0] = rot(q[2], -.26, .23); add_link(M, b, bag, bag*.008, idx, vx, vz, 1, qd)
            body = 0.
            for i in range(len(BODY)): vx[0], vz[0] = rot(q[2], BODY[i,0], BODY[i,1]); body += contact(b, q, qd, idx, vx, vz, 1)
            if bag > 0:
                for i in range(len(BAG)): vx[0], vz[0] = rot(q[2], BAG[i,0], BAG[i,1]); body += contact(b, q, qd, idx, vx, vz, 1)
            if body > 0 and was: was = False; wait = LIMP; falls += 1
            if wait > 0: wait -= DT; limp = max(0., limp-DT/.12)
            else: limp = min(1., limp+DT/.35)
            for g in range(2):
                s = 3+5*g; idx[0], idx[1], idx[2] = s, s+1, s+2
                vx[0], vz[0] = rot(q[s], 0., -LT/2); add_link(M, b, 1., .008, idx, vx, vz, 1, qd)
                vx[0], vz[0] = rot(q[s], .02, -LT-.03); kn += contact(b, q, qd, idx, vx, vz, 1)
                vx[0], vz[0] = rot(q[s], 0., -LT); vx[1], vz[1] = rot(q[s+1], 0., -LS/2); add_link(M, b, .7, .006, idx, vx, vz, 2, qd)
                vx[1] *= 2; vz[1] *= 2; vx[2], vz[2] = rot(q[s+2], .03, -.03); add_link(M, b, .4, .002, idx, vx, vz, 3, qd)
                for fx in (HEEL, TOE): vx[2], vz[2] = rot(q[s+2], fx, SOLE); con[g] += contact(b, q, qd, idx, vx, vz, 3)
                vx[2], vz[2] = rot(q[s+2], -.02, .045); contact(b, q, qd, idx, vx, vz, 3)
                idx[0], idx[1], idx[2] = 2, s+3, s+4
                vx[0], vz[0] = rot(q[2], 0., SH); vx[1], vz[1] = rot(q[s+3], 0., -LU/2); add_link(M, b, .5, .0015, idx, vx, vz, 2, qd)
                vx[1] *= 2; vz[1] *= 2; ex, ez = vx[1], vz[1]; vz[1] -= .027; contact(b, q, qd, idx, vx, vz, 2); vx[1], vz[1] = ex, ez
                vx[2], vz[2] = rot(q[s+4], 0., -LF*.6); add_link(M, b, .4, .0015, idx, vx, vz, 3, qd)
                vx[2], vz[2] = rot(q[s+4], 0., -LF); vz[2] -= HR; con[2+g] += contact(b, q, qd, idx, vx, vz, 3)
                for k in range(NJ):
                    c = s+k; p = 2 if k in (0,3) else c-1; a = q[c]-q[p]; w = qd[c]-qd[p]
                    tau = max(-TMAX[k], min(TMAX[k], KP[k]*(tgt[g*5+k]-a)-KD[k]*w))
                    tau = limp*tau-(1-limp)*.08*w; pw += abs(tau*w)
                    if a < LO[k]: tau += 300*(LO[k]-a)-2*w
                    elif a > HI[k]: tau += 300*(HI[k]-a)-2*w
                    b[c] += tau; b[p] -= tau; ar = .02 if k < 3 else .008
                    M[c,c] += ar; M[p,p] += ar; M[c,p] -= ar; M[p,c] -= ar
            for i in range(len(push_t)):
                if push_t[i] <= t/CTRL < push_t[i]+.0999:
                    f = push_j[i]/.1; vx[0], vz[0] = rot(q[2], 0., .35); b[0] += f; b[2] += -vz[0]*f
            if lift > 0 and limp > 0: f = lift*limp*145.*max(0., min(1., (.75-q[1])*4)); vx[0], vz[0] = rot(q[2], 0., .35); b[1] += f; b[2] += vx[0]*f   # 輔助吊繩：只在訓練前段有
            solve(M, b)
            for i in range(ND): qd[i] += DT*b[i]
            for i in range(ND): q[i] += DT*qd[i]
        if not np.isfinite(q[0]) or abs(qd[0]) > 40: return -50., -1., 0., 0.
        if con[0]+con[1]+con[2]+con[3]+kn+body <= 0: air += 1./CTRL
        jerk = 0.
        for i in range(10): jerk += (tgt[i]-last[i])**2; last[i] = tgt[i]
        hz = q[1]+.56*np.cos(q[2]); cu = np.cos(q[2])
        ok = q[1] > .47 and cu > .92 and con[2] == 0 and con[3] == 0
        up = up+1 if ok else 0
        if up >= 25: 
            was = True
            if tup < 0: tup = t/CTRL-.5
        if limp > 0:
            r = .7*max(0., hz)+1.6*max(0., cu)*min(1., max(0., q[1])/.57)
            fx = .5*(q[0]+np.sin(q[3])*LT+np.sin(q[4])*LS+q[0]+np.sin(q[8])*LT+np.sin(q[9])*LS)+.04
            fz = q[1]-.5*(np.cos(q[3])+np.cos(q[8]))*LT-.5*(np.cos(q[4])+np.cos(q[9]))*LS
            r += .8*max(0., cu)*np.exp(-3.5*abs(q[0]-.2*np.sin(q[2])-fx))*max(0., 1.-4*max(0., fz-.06))
            if ok: r += 1.5*np.exp(-1.5*qd[0]**2-.1*qd[2]**2)
            arms = 0.
            for g in range(2): arms += (q[6+5*g]-q[2]-.1)**2+(q[7+5*g]-q[6+5*g]-.35)**2
            if ok: r -= .15*min(arms, 4.)+.5*min((q[3]-q[8])**2, 1.)+.2*min(q[5]**2+q[10]**2, 1.)
            score += (r-.05*jerk-.0004*pw/SUB-.004*min(qd[2]**2, 100.)-.02*max(0., q[1]-.62)*50)/CTRL
    return score-1.5*air, tup, (1. if up >= 25 else 0.), 1.*falls

NOF = np.zeros(0)
@nb.njit(parallel=True, cache=True)
def evaluate(P, seeds, kinds, secs, pj, lift):
    n = len(P); R = np.zeros((n,4)); e = np.zeros((0,19))
    for i in nb.prange(n):
        a = rollout(P[i], seeds[i], secs, kinds[i], np.array([.8]), np.array([pj[i]]), 0., lift, e)
        for k in range(4): R[i,k] = a[k]
    return R

def train(gens, out="train.npz", seed=7, half=128, sig=.07, lr=.03, secs=5., th=None):
    rng = np.random.default_rng(seed); th = rng.normal(0, .15, NP) if th is None else th
    m = np.zeros(NP); v = np.zeros(NP); hist = [th.copy()]; log = []; t0 = time.time()
    tk = np.arange(24)%2; ts = np.arange(100, 124); z = np.zeros(24)
    for g in range(gens):
        eps = rng.normal(size=(half, NP)); P = np.concatenate([th+sig*eps, th-sig*eps])
        sd = np.tile(rng.integers(1, 2**31, half), 2); kd = np.tile(np.array([0,1,0,1,3,0,1,2,3,1])[np.arange(half)%10], 2)
        pj = np.where(kd == 2, np.tile(rng.choice([-1, 1], half)*rng.uniform(4, 24, half), 2), 0.)   # 站著的被撞一下
        f = evaluate(P, sd, kd, secs, pj, max(0., .75*(1-g/(LIFT_END*gens))))[:,0]
        d = f[:half]-f[half:]; rk = np.empty(2*half); rk[np.argsort(f)] = np.arange(2*half); rk = rk/(2*half-1)-.5
        gr = (rk[:half]-rk[half:]) @ eps/(half*sig)-.002*th
        m = .9*m+.1*gr; v = .99*v+.01*gr**2; th = th+lr*(1-.7*g/gens)*(m/(1-.9**(g+1)))/(np.sqrt(v/(1-.99**(g+1)))+1e-8)
        hist.append(th.copy())
        if g % 20 == 0 or g == gens-1:
            c = evaluate(np.tile(th, (24,1)), ts, tk, 5., z, 0.); ok = c[:,2] > 0
            log.append([(g+1)*2*half, c[:,0].mean(), ok[::2].sum(), ok[1::2].sum()])
            print(f"第{g+1:4d}代 試了{(g+1)*2*half:7d}次 分數{c[:,0].mean():6.2f} 5秒後站著 趴{ok[::2].sum():2d}/12 躺{ok[1::2].sum():2d}/12 起身{np.median(c[ok,1]) if ok.any() else -1:5.2f}s  {time.time()-t0:5.0f}s", flush=True)
            np.savez_compressed(out, hist=np.array(hist, np.float32), log=np.array(log))

# 影片每一幕用第幾代、哪種起始姿勢、哪個亂數種子；時間長度（影片秒）
SCENES = dict(a=(0, 2, 100, 2.4), b=(100, None, 1000, 2.4), c=(340, 0, 100, 2.2), d=(340, 1, 112, 2.6), e=(-1, 1, 100, 2.2), f=(-1, None, 1000, 2.5), g=(-1, 2, 138, 5.0), k=(-1, 0, 145, 2.7))          # k：60 種趴倒裡，會撐到站直再被沙袋拖垮、離地時間最短的一段
BAG_KG, BALL_NS, NC = 6.5, 20., 54
def export(train="train.npz", out=None):
    """每一幕錄成 50 Hz 姿勢＋量到的數字（字卡、說明只能寫這裡有的）。"""
    H = np.load(train)["hist"].astype(float); D = {}; info = {}; T = 0.; shots = []
    def rec(th, seed, secs, kind, pt=(), pj=(), bag=0.):
        pt = list(pt)+[99.]*(2-len(pt)); pj = list(pj)+[0.]*(2-len(pj))      # 長度固定：不然浮點順序不同，同一個種子會走出不同結果
        r = np.zeros((int(secs*50), 19)); return r, rollout(th, seed, secs, kind, np.array(pt, float), np.array(pj, float), bag, 0., r)
    for n, (g, kind, seed, L) in SCENES.items():
        g = g % len(H); th = H[g]; hits = []; t0 = LIMP+.35-.05
        if n in "bf":                                              # 同一個腦袋、54 種倒法（一半趴、一半躺）
            R = [rec(th, seed+i, 7., i%2) for i in range(NC)]; D[n] = np.array([r for r, _ in R])
            k = int((t0+L)*50)-1; up = [r[k,18] > 0 for r, _ in R]; fin = [s[2] > 0 for _, s in R]
            info[n] = dict(standing_at_cut=int(sum(up)), standing_at_7=int(sum(fin)), n=NC, order=[int(i) for i in np.argsort([-(u*2+f) for u, f in zip(up, fin)], kind="stable")])
        elif n in "ag":
            pt, pj = [.30], [-BALL_NS]
            if n == "g":
                r, s = rec(th, seed, 9., 2, pt, pj); st = np.where((r[:,18] > .4) & (np.arange(len(r)) > 45))[0]; pt = [.30, float(st[0]/50) if len(st) else 3.]; pj = [-BALL_NS, BALL_NS]
            D[n], s = rec(th, seed, 9., 2, pt, pj); hits = [[t, 1 if j < 0 else -1] for t, j in zip(pt, pj)]; t0 = pt[0]-.28; info[n] = dict(falls=int(s[3]), standing_at_9=bool(s[2]))
        else:
            D[n], s = rec(th, seed, 9., kind, bag=BAG_KG if n == "k" else 0.); info[n] = dict(up_at=round(s[1]-LIMP-.35, 2) if s[1] > 0 else None, standing_at_9=bool(s[2])); t0 = 1.15 if n == "k" else t0      # 沙袋那段從快撐起來時開始演
        info[n].update(gen=int(g), tries=int(g*256), t0=round(t0, 3), hits=hits); shots.append([n, round(T, 3), round(T+L, 3)]); T += L
    info["bag_test"] = [int(sum(rec(H[-1], 100+i, 7., k, bag=BAG_KG)[1][2] > 0 for i in range(60))) for k in (0, 1)]   # 60 種趴＋60 種躺，背著沙袋幾次站起來
    info["robot_kg"] = 13.0; shots.append(["z", round(T, 3), round(T+.5, 3)]); info["shots"] = shots; info["bag_kg"] = BAG_KG; info["ball_Ns"] = BALL_NS
    np.savez_compressed(out or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data_ai_get_up.npz"), info=np.array(json.dumps(info)), **{k: v.astype(np.float32) for k, v in D.items()})
    print(json.dumps(info))

if __name__ == "__main__" and sys.argv[1] == "train":
    train(int(sys.argv[2]), sys.argv[3], *( [int(sys.argv[4])] if len(sys.argv) > 4 else []))

if __name__ == "__main__" and sys.argv[1] == "export":
    export(*sys.argv[2:4])
