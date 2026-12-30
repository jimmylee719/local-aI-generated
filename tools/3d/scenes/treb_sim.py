"""投石機的真實擺動（純 numpy，不用 Blender）：手臂角 a、鉸接配重、甩索上的石球，用約束力一起積分。
座標：x 往前（丟的方向）、z 往上，軸心在 (0, PZ)。時間 0＝扳機放開。sim() → 240 Hz 的表；at(表, t) 內插。
    ~/.local/share/video-skills/venv/bin/python treb_sim.py 圖.png     # 驗算＋畫軌跡"""
import math
import sys

import numpy as np

G = 9.81
PZ, LONG, SHORT = 6.7, 11.4, 2.35             # 軸高、長臂、短臂（立起來約 18 公尺：Warwick Castle 公布的高度）
HANG, SLING = 2.45, 7.7                       # 短臂銷到配重重心、甩索長
TROUGH, TIP0 = .62, 1.05                      # 滑槽裡石球中心的高、放開前臂尖的高
MB, IB = 18., 0.                              # 石球 18 kg
MC, IC, MA = 3180., 1950., 1050.              # 配重、配重自轉慣量、手臂（這三個是為了丟約 200 公尺反推的，不是公布值，旁白不要講）
A0 = math.pi + math.asin((PZ - TIP0) / LONG)
HZ, DT = 240, 1 / 2400


def sim(T=16., prong=math.radians(43), end=2.2):
    """狀態 q＝[a, cx, cz, bx, bz]。約束：配重離銷 HANG、石球離臂尖 SLING、石球在槽裡時高度固定。出手後甩索端換成輕的皮兜。"""
    ia = MA * (LONG ** 2 + SHORT ** 2 - LONG * SHORT) / 3 * .62      # 往尖端收細的臂
    com = (LONG - SHORT) / 2 * .62
    d = np.array([math.cos(A0), math.sin(A0)])
    q = np.array([A0, -SHORT * d[0], PZ - SHORT * d[1] - HANG, 0., TROUGH])
    q[3] = LONG * d[0] + math.sqrt(SLING ** 2 - (PZ + LONG * d[1] - TROUGH) ** 2)
    v = np.zeros(5)
    slot, flying, rel, out = True, False, None, []

    def acc(q, v, slot, mb):
        a = q[0]
        c, s = math.cos(a), math.sin(a)
        kI = IC / HANG ** 2 * .35
        W = 1 / np.array([ia, MC + kI, MC + kI, mb, mb])
        drag = .5 * 1.2 * .5 * (.044 if mb == MB else .12) * math.hypot(v[3], v[4])
        f = np.array([-MA * G * com * c - (900. if not flying else 5200.) * v[0], -160 * v[1], -MC * G - 60 * v[2], -drag * v[3], -mb * G - drag * v[4]])
        J, r = [], []
        ux, uz = q[1] + SHORT * c, q[2] - PZ + SHORT * s                        # 配重－銷
        du, dw = v[1] - SHORT * s * v[0], v[2] + SHORT * c * v[0]
        J.append([-ux * SHORT * s + uz * SHORT * c, ux, uz, 0, 0])
        r.append(-(du * du + dw * dw) - v[0] ** 2 * (-ux * SHORT * c - uz * SHORT * s) - 40 * (ux * du + uz * dw) - 200 * (ux * ux + uz * uz - HANG ** 2))
        ux, uz = q[3] - LONG * c, q[4] - PZ - LONG * s                          # 石球－臂尖
        du, dw = v[3] + LONG * s * v[0], v[4] - LONG * c * v[0]
        J.append([ux * LONG * s - uz * LONG * c, 0, 0, ux, uz])
        r.append(-(du * du + dw * dw) - v[0] ** 2 * (ux * LONG * c + uz * LONG * s) - 40 * (ux * du + uz * dw) - 200 * (ux * ux + uz * uz - SLING ** 2))
        if slot:
            J.append([0, 0, 0, 0, 1])
            r.append(-60 * v[4] - 900 * (q[4] - TROUGH))
        J, r = np.array(J), np.array(r)
        lam = np.linalg.solve(J * W @ J.T, r - J @ (W * f))
        return W * (f + J.T @ lam), lam
    mb = MB
    n = int(T / DT)
    for i in range(n):
        if i % int(1 / DT / HZ) == 0:
            out.append(np.concatenate([q, v]))
        k1, lam = acc(q, v, slot, mb)
        if slot and lam[2] < 0:
            slot = False
            lift = i * DT
        k2, _ = acc(q + v * DT / 2, v + k1 * DT / 2, slot, mb)
        k3, _ = acc(q + (v + k1 * DT / 2) * DT / 2, v + k2 * DT / 2, slot, mb)
        k4, _ = acc(q + (v + k2 * DT / 2) * DT, v + k3 * DT, slot, mb)
        q = q + DT * (v + DT * (k1 + k2 + k3) / 6)
        v = v + DT * (k1 + 2 * k2 + 2 * k3 + k4) / 6
        if not flying and not slot and v[3] > 0 and v[4] > 0 and math.atan2(v[4], v[3]) <= prong:
            rel = dict(t=(i + 1) * DT, p=q[3:].copy(), v=v[3:].copy(), a=q[0], w=v[0], cw=v[1:3].copy(), lift=lift)
            flying, mb = True, 6.                                              # 甩索和皮兜還有幾公斤，繼續甩完
    return dict(Q=np.array(out), rel=rel, E0=MC * G * (out[0][2]) )


def at(S, t):
    """t 秒的 (a, 配重xz, 索端xz)。三次內插，不會有折點；t<0 停在起點。"""
    Q = S["Q"]
    x = min(max(t, 0.) * HZ, len(Q) - 2.001)
    i = int(x)
    u = x - i
    p0, p1, m0, m1 = Q[i, :5], Q[i + 1, :5], Q[i, 5:] / HZ, Q[i + 1, 5:] / HZ
    return (2 * u**3 - 3 * u * u + 1) * p0 + (u**3 - 2 * u * u + u) * m0 + (3 * u * u - 2 * u**3) * p1 + (u**3 - u * u) * m1


def ball(S, t):
    """石球位置：出手前在索端，出手後是拋物線（畫面內空氣阻力看不出來）。"""
    r = S["rel"]
    if t <= r["t"]:
        return at(S, t)[3:]
    u = t - r["t"]
    return r["p"] + r["v"] * u + np.array([0, -G / 2]) * u * u


if __name__ == "__main__":
    S = sim()
    r = S["rel"]
    if r is None:
        sys.exit("沒有出手")
    v = np.hypot(*r["v"])
    tf = (r["v"][1] + math.sqrt(r["v"][1] ** 2 + 2 * G * r["p"][1])) / G
    print(f"離槽 {r['lift']:.2f}s 出手 {r['t']:.2f}s 速度 {v:.1f} m/s 角度 {math.degrees(math.atan2(r['v'][1], r['v'][0])):.0f} 臂角 {math.degrees(r['a']):.0f} 臂角速 {r['w']:.2f} 配重速 {np.hypot(*r['cw']):.2f} 射程 {r['p'][0] + r['v'][0] * tf:.0f} m 動能 {.5 * MB * v * v:.0f} J")
    Q = S["Q"]
    c, s = np.cos(Q[:, 0]), np.sin(Q[:, 0])
    print("約束誤差", np.abs(np.hypot(Q[:, 1] + SHORT * c, Q[:, 2] - PZ + SHORT * s) - HANG).max(), np.abs(np.hypot(Q[:, 3] - LONG * c, Q[:, 4] - PZ - LONG * s) - SLING).max())
    print("索端最低", Q[:, 4].min(), "配重重心最低", Q[:, 2].min(), "臂角範圍", np.degrees(Q[:, 0].min()), np.degrees(Q[:, 0].max()), "16 秒時角速", Q[-1, 5])
    n = int(r["t"] * HZ)
    print("石球離絞盤軸(-4.7,2.35)最近", np.hypot(Q[:n, 3] + 4.7, Q[:n, 4] - 2.35).min(), " 全程", np.hypot(Q[:, 3] + 4.7, Q[:, 4] - 2.35).min())
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f, ax = plt.subplots(1, 2, figsize=(16, 8))
    for k in range(0, n + 60, 14):
        a, cx, cz, bx, bz = at(S, k / HZ)
        T = np.array([LONG * math.cos(a), PZ + LONG * math.sin(a)])
        K = np.array([-SHORT * math.cos(a), PZ - SHORT * math.sin(a)])
        ax[0].plot([K[0], T[0]], [K[1], T[1]], "k-", lw=.6)
        ax[0].plot([T[0], bx], [T[1], bz], "b-", lw=.4)
        ax[0].plot([K[0], cx], [K[1], cz], "r-", lw=.6)
        ax[0].plot(*ball(S, k / HZ), "go", ms=4)
    ax[0].set_aspect("equal"); ax[0].set_xlim(-22, 26); ax[0].set_ylim(-3, 28)
    tt = np.arange(len(Q)) / HZ
    ax[1].plot(tt, np.degrees(Q[:, 0])); ax[1].plot(tt, 10 * Q[:, 1]); ax[1].plot(tt, 10 * Q[:, 4])
    plt.savefig(sys.argv[1], dpi=60)
