"""兩顆鉛彈正面對撞：軸對稱 MPM（物質點法），給 world_phys_bullet_clash.py 用（2026-12-27）。
正面對撞左右對稱，所以只算一顆撞上對稱面（不黏、不摩擦、可以彈開）；單位 mm、µs、mg → 壓力 GPa（用 g 會差 1000 倍，彈頭硬到不變形）。
- 鉛：密度 11.34、體積模數 46 GPa、剪力模數 8.6 GPa；強度用 Steinberg–Guinan：Y = 8 MPa·(1+110·ε)^0.52，最高 100 MPa，照塑性功升溫軟化（327 °C 歸零）。
- 拉力超過 0.5 GPa 就裂開（之後不再受拉）。沒算空氣、旋轉、氧化皮。
用法：~/.local/share/video-skills/venv/bin/python _bullet_sim.py data_bullet_clash.npz（要 numba；場景只讀算好的檔，不用重跑）
"""
import sys
import numpy as np
from numba import njit

R0, L0, NOSE = 7.0, 26.0, 11.0                       # 口徑 14 mm、長 26 mm、圓鼻長 11 mm
RHO, K, G0 = 11.34, 46.0, 8.6                        # mg/mm³、GPa（mg/(mm·µs²) = GPa）
Y0, BETA, N_, YMAX, PCUT = .008, 110., .52, .100, .5
CP, T0, TM = 129e-6, 20., 327.                       # mm²/µs²/K


def radius(z):
    """彈身輪廓：z=0 是彈尖，往 +z 是彈尾；尾端小倒角。"""
    u = np.clip(1 - z / NOSE, 0, 1)
    r = R0 * np.sqrt(np.clip(1 - u ** 2.1, 0, 1))
    return np.where(z > L0 - .8, r - (z - L0 + .8), r)


@njit(cache=True, fastmath=True)
def run(x, v, C, S, J, ep, T, m, V0, h, nr, nz, dt, steps, off, tr_):
    n = len(x)
    gm = np.zeros((nr, nz)); gv = np.zeros((nr, nz, 2)); w = np.zeros((3, 2)); dw = np.zeros((3, 2))
    for _ in range(steps):
        gm[:] = 0; gv[:] = 0
        for p in range(n):
            ir = int(x[p, 0] / h + off - .5); iz = int(x[p, 1] / h + off - .5)
            if ir < 0 or iz < 0 or ir + 2 >= nr or iz + 2 >= nz: continue
            for d, b in ((0, ir), (1, iz)):
                f = x[p, d] / h + off - b
                w[0, d] = .5 * (1.5 - f) ** 2; w[1, d] = .75 - (f - 1) ** 2; w[2, d] = .5 * (f - .5) ** 2
                dw[0, d] = (f - 1.5) / h; dw[1, d] = -2 * (f - 1) / h; dw[2, d] = (f - .5) / h
            vol = V0[p] * J[p]; r = max(x[p, 0], .02 * h)
            for a in range(3):
                for b in range(3):
                    N = w[a, 0] * w[b, 1]; Nr = dw[a, 0] * w[b, 1]; Nz = w[a, 0] * dw[b, 1]
                    dr = (ir + a - off) * h - x[p, 0]; dz = (iz + b - off) * h - x[p, 1]
                    i, j = ir + a, iz + b
                    gm[i, j] += N * m[p]
                    gv[i, j, 0] += N * m[p] * (v[p, 0] + C[p, 0] * dr + C[p, 1] * dz) - dt * vol * (S[p, 0] * Nr + S[p, 2] * Nz + S[p, 3] * N / r)
                    gv[i, j, 1] += N * m[p] * (v[p, 1] + C[p, 2] * dr + C[p, 3] * dz) - dt * vol * (S[p, 2] * Nr + S[p, 1] * Nz)
        for i in range(nr):
            for j in range(nz):
                if gm[i, j] > 1e-12:
                    gv[i, j, 0] /= gm[i, j]; gv[i, j, 1] /= gm[i, j]
                    if i <= off: gv[i, j, 0] = 0
                    if j <= off and gv[i, j, 1] < 0: gv[i, j, 1] = 0
        for p in range(n):
            ir = int(x[p, 0] / h + off - .5); iz = int(x[p, 1] / h + off - .5)
            if ir < 0 or iz < 0 or ir + 2 >= nr or iz + 2 >= nz: x[p, 0] += dt * v[p, 0]; x[p, 1] += dt * v[p, 1]; continue
            for d, b in ((0, ir), (1, iz)):
                f = x[p, d] / h + off - b
                w[0, d] = .5 * (1.5 - f) ** 2; w[1, d] = .75 - (f - 1) ** 2; w[2, d] = .5 * (f - .5) ** 2
            vr = vz = c0 = c1 = c2 = c3 = 0.
            for a in range(3):
                for b in range(3):
                    N = w[a, 0] * w[b, 1]; gr, gz = gv[ir + a, iz + b, 0], gv[ir + a, iz + b, 1]
                    dr = (ir + a - off) * h - x[p, 0]; dz = (iz + b - off) * h - x[p, 1]
                    vr += N * gr; vz += N * gz; q = 4 / (h * h) * N
                    c0 += q * gr * dr; c1 += q * gr * dz; c2 += q * gz * dr; c3 += q * gz * dz
            v[p, 0] = vr; v[p, 1] = vz; C[p, 0] = c0; C[p, 1] = c1; C[p, 2] = c2; C[p, 3] = c3
            r = max(x[p, 0], .02 * h); x[p, 0] = max(x[p, 0] + dt * vr, 1e-4); x[p, 1] += dt * vz
            hoop = vr / r; tr = c0 + c3 + hoop; J[p] *= 1 + dt * tr
            P = K * (1 / J[p] - 1)
            if P < -PCUT: ep[p, 1] = 1.
            if ep[p, 1] > 0 and P < 0: P = 0.; J[p] = 1.
            om = .5 * (c1 - c2); soft = max(0., 1 - (T[p] - T0) / (TM - T0)); G = G0 * max(.02, soft)
            p0 = (S[p, 0] + S[p, 1] + S[p, 3]) / 3; a, b, c, d = S[p, 0] - p0, S[p, 1] - p0, S[p, 2], S[p, 3] - p0
            a, b, c = a + dt * (2 * om * c), b - dt * (2 * om * c), c + dt * om * (b - a)
            a += 2 * G * dt * (c0 - tr / 3); b += 2 * G * dt * (c3 - tr / 3); d += 2 * G * dt * (hoop - tr / 3); c += G * dt * (c1 + c2)
            sm = np.sqrt(1.5 * (a * a + b * b + d * d + 2 * c * c)); Y = min(YMAX, Y0 * (1 + BETA * ep[p, 0]) ** N_) * soft
            if sm > Y:
                de = (sm - Y) / (3 * G); k = Y / sm; a *= k; b *= k; c *= k; d *= k; ep[p, 0] += de; T[p] += .9 * Y * de / (RHO * CP)
            S[p, 0] = a - P; S[p, 1] = b - P; S[p, 2] = c; S[p, 3] = d - P
        for p in range(len(tr_)):                         # 追蹤點：只跟著走，不出力；旁邊沒材料的格點不算進平均
            ir = int(tr_[p, 0] / h + off - .5); iz = int(tr_[p, 1] / h + off - .5)
            if ir < 0 or iz < 0 or ir + 2 >= nr or iz + 2 >= nz: continue
            for d, b in ((0, ir), (1, iz)):
                f = tr_[p, d] / h + off - b
                w[0, d] = .5 * (1.5 - f) ** 2; w[1, d] = .75 - (f - 1) ** 2; w[2, d] = .5 * (f - .5) ** 2
            vr = vz = sw = 0.
            for a in range(3):
                for b in range(3):
                    if gm[ir + a, iz + b] > 1e-9:
                        N = w[a, 0] * w[b, 1]; sw += N; vr += N * gv[ir + a, iz + b, 0]; vz += N * gv[ir + a, iz + b, 1]
            if sw > 1e-9:
                if tr_[p, 0] > 1e-3: tr_[p, 0] = max(1e-3, tr_[p, 0] + dt * vr / sw)
                tr_[p, 1] += dt * vz / sw


NI, NJ, NO = 13, 56, 460                             # 剖面格子（半徑向 × 軸向）、外皮點數


def tracers():
    """剖面格子（NI×NJ）＋外皮一條線（彈尖軸心 → 側面 → 彈尾軸心）；彈尖被拉得最長，點排最密。"""
    zj = .06 + (L0 - .12) * np.linspace(0, 1, NJ) ** 1.25; g = np.stack([np.linspace(0, .985, NI)[:, None] * radius(zj)[None], np.broadcast_to(zj, (NI, NJ))], -1).reshape(-1, 2)
    zz = np.concatenate([np.linspace(0, .02, 60)[:-1], np.geomspace(.02, L0, 1400)]); p = np.concatenate([np.stack([radius(zz) * .99, zz], 1), np.stack([np.linspace(R0 - .8, 0, 60)[1:], np.full(59, L0 - .04)], 1)])
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))]); q = d[-1] * np.linspace(0, 1, NO) ** 1.9; o = np.stack([np.interp(q, d, p[:, 0]), np.interp(q, d, p[:, 1])], 1)
    return np.maximum(np.concatenate([g, o]), [0, .03])


def simulate(V, h=.25, tau=3.0, every=.02):
    """回傳 每張快照的粒子 (r, z, 半徑速度, 軸向速度)、原位置、溫度、等效塑性應變、時間 µs。"""
    s = h / 2; rr, zz = np.meshgrid(np.arange(s / 2, R0, s), np.arange(s / 2, L0, s), indexing="ij"); ok = rr < radius(zz)
    x = np.stack([rr[ok], zz[ok] + 1.5 * h], 1); x0 = np.stack([rr[ok], zz[ok]], 1); n = len(x); Vp = 2 * np.pi * x[:, 0] * s * s; m = Vp * RHO
    v = np.zeros((n, 2)); v[:, 1] = -V / 1000; C = np.zeros((n, 4)); S = np.zeros((n, 4)); J = np.ones(n); ep = np.zeros((n, 2)); T = np.full(n, T0)
    off = 3; nr, nz = int((R0 + 1.3 * tau * L0) / h) + 8, int(L0 * 1.15 / h) + 12
    dt = .28 * h / (np.sqrt((K + 4 / 3 * G0) / RHO) * 1 + V / 1000); tstep = every * L0 / (V / 1000); k = int(np.ceil(tstep / dt)); dt = tstep / k; out = []; tr0 = tracers(); tr_ = tr0 + [0, 1.5 * h]; TR, MQ = [], []; QS = np.array([.5, .8, .9, .95, .98, .995])
    for f in range(int(round(tau / every)) + 1):
        out.append((x.astype(np.float32).copy(), v.astype(np.float32).copy(), T.astype(np.float32).copy(), ep[:, 0].astype(np.float32).copy()))
        o_ = np.argsort(x[:, 0]); cm = np.cumsum(m[o_]) / m.sum(); TR.append(tr_.copy()); MQ.append(x[o_, 0][np.searchsorted(cm, QS)])
        run(x, v, C, S, J, ep, T, m, Vp, h, nr, nz, dt, k, off, tr_)
    return dict(x=np.array([o[0] for o in out]), v=np.array([o[1] for o in out]), T=np.array([o[2] for o in out]), ep=np.array([o[3] for o in out]),
                x0=x0.astype(np.float32), m=m, t=np.arange(len(out)) * tstep, V=V, h=h, tr=np.array(TR), tr0=tr0, rq=np.array(MQ))


if __name__ == "__main__":
    # python _bullet_sim.py <輸出.npz>            三種速度各算一次（同時跑，約 30 秒），存成場景用的小檔
    # python _bullet_sim.py <輸出.npz> 0.4        換格子大小，看結果會不會變
    from multiprocessing import Pool
    h = float(sys.argv[2]) if len(sys.argv) > 2 else .2
    CASE = [(50., h, 2.0, .025), (150., h, 3.0, .025), (450., h, 3.2, .025)]
    with Pool(3) as pool: res = pool.starmap(simulate, CASE)
    out = {"tr0": res[0]["tr0"].astype(np.float32), "dims": np.array([NI, NJ, NO]), "V": np.array([c[0] for c in CASE])}
    for i, d in enumerate(res):
        x, m = d["x"][-1], d["m"]; vz = float((d["v"][-1][:, 1] * m).sum() / m.sum() * 1000)
        out.update({f"tr{i + 1}": np.clip(np.round(d["tr"] * 100), -32000, 32000).astype(np.int16), f"t{i + 1}": d["t"].astype(np.float32), f"rq{i + 1}": np.round(d["rq"], 2).astype(np.float32), f"vz{i + 1}": vz})
        print(int(d["V"]), "m/s  重", round(m.sum() / 1e3, 1), "g  最後半徑（質量 50/80/90/95/98/99.5%）", d["rq"][-1].round(1), "長", round(float(np.ptp(x[x[:, 0] < 2][:, 1])), 1), "彈開 m/s", round(vz, 1), "平均升溫", round(float((d["T"][-1] * m).sum() / m.sum()) - T0), "°C")
    np.savez_compressed(sys.argv[1], **out)      # tr 存成 0.01 mm 的整數
