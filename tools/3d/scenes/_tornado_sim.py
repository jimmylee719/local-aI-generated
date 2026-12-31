"""龍捲風掃過小街的力學（world_phys_tornado_street.py 用，純 numpy，約 20 秒）。公尺、公斤、秒。
街道沿 y，龍捲風從 +y 走向 -y、一路變強；兩旁的房子是一塊塊疊起來的，圓頂屋是一整塊混凝土。
- 風場：切線 V·2x/(1+x²)（x = r / 最大風速半徑），再加往內吸、往上抽、跟著走的平移；離地 2 公尺內變弱。
- 還黏著的零件：風速超過它的臨界值才開始累積損傷，累積滿了才鬆脫；上面還壓著東西的比較難鬆，所以從屋頂往下拆。
- 鬆脫後：阻力（隱式積分）＋重力＋著地摩擦＋滾動；會被圓頂和還站著的房子彈開。零件彼此不互撞（說明欄要寫是簡化模擬）。
"""
import math
import numpy as np

RHO, G = 1.2, 9.81
DT, REC = 1 / 120, 4                    # 每 4 步存一格 = 30 格／秒
T0, T1 = -5., 24.
RC = 11.
DOME = (13.2, 3., 4.9)                  # x, y, 半徑
KY = [(-60, 60), (-6, 84), (4, 92), (30, 83), (54, 68), (78, 55), (100, 40), (122, 32), (180, 26)]   # 走到 y 時的最大風速 m/s


def path(t):
    """中心位置。直走 9.3 m/s 到圓頂前面，再往左後方轉走，變細散掉。"""
    t = np.asarray(t, float)
    y = 122 - 9.3 * t
    tb = 13.1
    u = np.maximum(t - tb, 0)
    yb = 122 - 9.3 * tb
    R = 12.
    th = np.minimum(u * 9.3 / R, 2.9)
    e = np.maximum(u - 2.9 * R / 9.3, 0) * 9.3
    x2 = -R * (1 - np.cos(th)) - e * math.sin(2.9)
    y2 = yb - R * np.sin(th) - e * math.cos(2.9)
    yy = np.where(u > 0, y2, y)
    return np.where(u > 0, x2, 0) + 1.3 * np.sin(t * .8) + 5. * np.exp(-((122 - 9.3 * t - 3) / 13.) ** 2), yy   # 經過圓頂時往它偏 5 公尺：漏斗真的掃到它


def vmax(t):
    t = np.asarray(t, float)
    k = np.array(KY)
    v = np.interp(122 - 9.3 * t, k[:, 0], k[:, 1])
    return v * (1 - .55 * np.clip((t - 14.5) / 8., 0, 1))


def wind(p, t):
    cx, cy = path(t)
    dx, dy = p[:, 0] - cx, p[:, 1] - cy
    r = np.hypot(dx, dy) + 1e-3
    z = p[:, 2]
    rc = RC + .10 * np.maximum(z - 10, 0)
    x = r / rc
    V = float(vmax(t))
    vt = V * 2 * x / (1 + x * x)
    ex, ey = dx / r, dy / r
    vr = -vt * np.where(z < 9, .42, .26) * np.clip((x - .45) / .5, -.3, 1)
    wz = .60 * V * np.exp(-(x / 1.05) ** 4) * np.clip(z / 5 + .22, 0, 1) * np.clip((64 - z) / 22, -.15, 1)
    g = np.clip(.80 + .1 * z, 0, 1)
    c = 9.3 * np.exp(-(x / 3) ** 2)
    W = np.stack([(-ey * vt + ex * vr) * g, (ex * vt + ey * vr) * g - c, wz], 1)
    return W, np.hypot(vt, vr) * g


class Town:
    """零件清單。kind 對應世界腳本裡的模板；half＝半長寬高（未轉的盒子）。"""
    def __init__(self, seed=11):
        self.r = np.random.default_rng(seed)
        self.d = {k: [] for k in "kind pos yaw tilt half mass cd vc house col row colr vl".split()}
        self.boxes = []

    def add(self, kind, pos, half, mass, vc=0., yaw=0., tilt=0., house=-1, col=-1, row=0, colr=0, cd=1.2, vl=1e3):
        for k, v in zip(self.d, (kind, pos, yaw, tilt, half, mass, cd, vc, house, col, row, colr, vl)):
            self.d[k].append(v)

    def house(self, cx, cy, sx, sy, h, brick, vw, vr, colr, roofc):
        """四面牆一塊塊疊（交錯縫），窗門留洞；屋脊沿 y；屋頂板釘在椽子上。vw、vr＝牆、屋頂的臨界風速。"""
        H = len(self.boxes)
        self.boxes.append((cx, cy, sx / 2, sy / 2, h))
        L, T, Z = (.6, .24, .3) if brick else (1.0, .10, .3)
        m = 34. if brick else 9.
        nz = int(round(h / Z))
        cid = 0
        side = 1 if cx < 0 else -1                                    # 朝街的方向
        for w, (n0, ax) in enumerate(((sx, 0), (sx, 0), (sy, 1), (sy, 1))):
            s = -1 if w % 2 == 0 else 1
            ln = n0 if ax == 0 else n0 - 2 * T
            n = int(round(ln / L)); LL = ln / n
            for j in range(nz):
                cuts = [0] + [(i + (.5 if j % 2 else 0)) * LL for i in range(1 - j % 2, n + 1 - j % 2)] + [ln]
                cuts = sorted(set(round(c, 4) for c in cuts))
                for a, b in zip(cuts[:-1], cuts[1:]):
                    if b - a < .04:
                        continue
                    u, zc = (a + b) / 2 - ln / 2, (j + .5) * Z
                    win = .9 <= zc <= 2.1 and min(abs(u - ln * .26), abs(u + ln * .26)) < .62
                    door = ax == 1 and s == side and abs(u) < .55 and zc < 2.1
                    if win or door:
                        continue
                    p = (cx + u, cy + s * (sy / 2 - T / 2), zc) if ax == 0 else (cx + s * (sx / 2 - T / 2), cy + u, zc)
                    self.add("block" if brick else "board", p, ((b - a) / 2 - .008, T / 2, Z / 2 - .006), m * (b - a) / L,
                             vw * self.r.uniform(.95, 1.05), yaw=0 if ax == 0 else math.pi / 2, house=H, col=cid + int((u + ln / 2) / L), row=j, colr=colr)
            cid += 40
            for q in (-1, 1):                                           # 窗：框加玻璃一片
                p = (cx + q * ln * .26, cy + s * (sy / 2 - T / 2), 1.5) if ax == 0 else (cx + s * (sx / 2 - T / 2), cy + q * ln * .26, 1.5)
                self.add("window", p, (.60, .06, .60), 22, vr * .97, yaw=0 if ax == 0 else math.pi / 2, house=H, row=0)
        self.add("door", (cx + side * (sx / 2 - T / 2), cy, 1.05), (.50, .05, 1.05), 30, vw * .97, yaw=math.pi / 2, house=H, colr=roofc)
        pit = math.radians(33)                                          # 山牆＋椽子＋屋頂板
        rise = sx / 2 * math.tan(pit)
        for s in (-1, 1):
            for j in range(int(rise / Z)):
                w = sx - 2 * (j + 1) * Z / math.tan(pit)
                n = max(1, int(round(w / L)))
                for i in range(n):
                    if w < .3:
                        continue
                    self.add("block" if brick else "board", (cx - w / 2 + (i + .5) * w / n, cy + s * (sy / 2 - T / 2), h + (j + .5) * Z), (w / n / 2 - .008, T / 2, Z / 2 - .006),
                             m * w / n / L, vw * .97 * self.r.uniform(.95, 1.05), house=H, col=400 + 40 * s + int((w / n * (i + .5) - w / 2 + sx / 2) / L), row=nz + j, colr=colr)
        sl = sx / 2 / math.cos(pit) + .42
        for sd in (-1, 1):
            for i in range(8):
                y = cy + (-.5 + (i + .5) / 8) * (sy - .6)
                q = sl / 2 - .2
                self.add("rafter", (cx + sd * q * math.cos(pit), y, h + rise - q * math.sin(pit) - .02), (q, .045, .08), 14, vr * 1.05, tilt=sd * pit, house=H, row=80)
            nu, nv = 5, int(round((sy + .8) / 1.0))
            for i in range(nu):
                for j in range(nv):
                    q = (i + .5) * sl / nu
                    edge = 1 - .05 * (i == 0) - .06 * (i == nu - 1) - .05 * (j in (0, nv - 1))
                    self.add("roof", (cx + sd * (q * math.cos(pit) + .07 * math.sin(pit)), cy + (-.5 + (j + .5) / nv) * (sy + .8), h + rise - q * math.sin(pit) + .14),
                             (sl / nu / 2 - .006, (sy + .8) / nv / 2 - .006, .045), 15, vr * edge * self.r.uniform(.96, 1.04), tilt=sd * pit, house=H, row=90, colr=roofc)
        for k, ox, oy in (("sofa", -.9, -1.5), ("bed", 1.6, 1.2), ("fridge", -2.6, 1.9), ("tub", 2.3, -1.9)):
            hf = {"sofa": (.95, .42, .40), "bed": (.95, .7, .30), "fridge": (.36, .36, .88), "tub": (.80, .38, .28)}[k]
            if cx + ox > 0 or True:
                self.add(k, (cx + ox, cy + oy, hf[2] + .16), hf, {"sofa": 45, "bed": 50, "fridge": 75, "tub": 120}[k], vw * 1.02, house=H, colr=roofc)
        return H

    def shed(self, cx, cy, colr):
        H = len(self.boxes)
        self.boxes.append((cx, cy, 1.5, 1.3, 2.1))
        for ax, n0 in ((0, 3.0), (1, 2.6)):
            for s in (-1, 1):
                for i in range(6):
                    u = (-.5 + (i + .5) / 6) * n0
                    p = (cx + u, cy + s * 1.3, 1.05) if ax == 0 else (cx + s * 1.5, cy + u, 1.05)
                    self.add("plank", p, (n0 / 12 - .006, .025, 1.05), 7, 34 * self.r.uniform(.92, 1.08), yaw=0 if ax == 0 else math.pi / 2, house=H, colr=colr)
        for sd in (-1, 1):
            for j in range(3):
                self.add("tin", (cx + sd * .82, cy + (j - 1) * .98, 2.42), (.92, .485, .012), 8, 32 * self.r.uniform(.94, 1.06), tilt=sd * .32, house=H, row=9)

    def tree(self, cx, cy, h, n):
        for _ in range(n):
            q = self.r.normal(0, 1, 3); q /= np.linalg.norm(q)
            q = q * self.r.uniform(.55, 1) * np.array((1.75, 1.75, 1.6))
            self.add("leaf", (cx + q[0], cy + q[1], h + q[2]), (.42, .42, .30), .9, self.r.uniform(27, 46), yaw=self.r.uniform(0, 6), cd=1.3, colr=self.r.integers(0, 3))

    def fence(self, x, y0, y1):
        n = int((y1 - y0) / .32)
        for i in range(n):
            self.add("picket", (x, y0 + (i + .5) * (y1 - y0) / n, .5), (.055, .018, .5), 1.6, 36 * self.r.uniform(.9, 1.1), yaw=math.pi / 2)

    def arrays(self):
        a = {k: (np.array(v) if k != "kind" else np.array(v, object)) for k, v in self.d.items()}
        for k in ("pos", "half"):
            a[k] = a[k].astype(float)
        return a


def layout():
    T = Town()
    R = T.r
    for x, c in ((-11.5, 0), (11., 1)):
        T.shed(x, 101 + c * 2.5, c)
    T.house(-13, 79, 7, 6.4, 2.7, False, 48, 43, 0, 0)
    T.house(13, 76, 7, 6.4, 2.7, False, 49, 44, 1, 1)
    T.house(13, 52, 7, 6.4, 2.7, False, 56, 50, 2, 2)
    T.house(-13, 30, 7, 6.4, 3.0, True, 69, 58, 3, 3)
    T.house(13, 28, 7, 6.4, 3.0, True, 70, 59, 4, 4)
    T.house(-13, 4, 7, 6.4, 3.0, True, 76, 63, 5, 5)
    for x, y, h in ((-7.6, 91, 4.4), (8.2, 88, 4.0), (-8, 66, 4.7), (19.5, 64, 4.3), (-20, 42, 4.6), (7.9, 40, 4.4), (-20.5, 17, 4.6), (20.8, 16, 4.2)):
        T.tree(x, y, h, 95)
    for s in (-1, 1):
        for y0 in ((70, 85), (46, 58), (22, 36)):
            T.fence(s * 6.6, *y0) if not (s < 0 and y0[0] == 46) else None
    T.fence(-6.6, -3, 11)
    for i in range(16):                                                 # 垃圾桶、塑膠椅、信箱
        s = -1 if i % 2 else 1
        y = 108 - i * 6.6 + R.uniform(-1.5, 1.5)
        T.add("bin", (s * 5.0, y, .54), (.29, .33, .54), 14, colr=i % 3, yaw=R.uniform(-.3, .3) + (math.pi / 2), vl=36)
        if i % 3 == 0:
            T.add("chair", (s * 8.0, y + 2.5, .42), (.29, .29, .42), 3.5, yaw=R.uniform(0, 6), colr=i // 3 % 3, vl=27)
    T.add("van", (-9.5, 53, 1.32), (1.02, 2.85, 1.30), 1900, cd=1.45, yaw=0., vl=58)
    for _ in range(1300):                                               # 碎屑：紙、樹葉、木片
        T.add("scrap", (R.uniform(-24, 24), R.uniform(-14, 122), .02), (R.uniform(.05, .16), R.uniform(.04, .10), .008), .03, yaw=R.uniform(0, 6), colr=R.integers(0, 4), vl=R.uniform(22, 42), cd=1.)
    return T


def qmul(a, b):
    w1, x1, y1, z1 = a.T; w2, x2, y2, z2 = b.T
    return np.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], 1)


def rot(q):
    w, x, y, z = q.T
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
                     np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
                     np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)], 1)


def dome_loads():
    """圓頂屋：外徑 9.8 公尺、厚 0.15 公尺的鋼筋混凝土殼加底板；EF5 的風掀不掀得動。"""
    r, th = DOME[2], .15
    shell = 2 * math.pi * r * r * th * 2400
    floor = math.pi * r * r * .20 * 2400
    m = shell + floor
    v = 92.
    q = .5 * RHO * v * v
    up, side = q * 1.0 * math.pi * r * r, q * .5 * math.pi * r * r / 2
    need = math.sqrt(2 * .6 * m * G / (RHO * (.5 * math.pi * r * r / 2 + .6 * math.pi * r * r)))
    return dict(mass_t=round(m / 1000, 1), lift_t=round(up / G / 1000, 1), push_t=round(side / G / 1000, 1), wind_to_slide_kmh=round(need * 3.6))


def run(log=print):
    T = layout()
    a = T.arrays()
    n = len(a["kind"])
    r = np.random.default_rng(3)
    p = a["pos"].copy(); v = np.zeros((n, 3)); w = np.zeros((n, 3))
    hf, m = a["half"], a["mass"].astype(float)
    q = qmul(np.stack([np.cos(a["yaw"] / 2), 0 * m, 0 * m, np.sin(a["yaw"] / 2)], 1), np.stack([np.cos(a["tilt"] / 2), 0 * m, np.sin(a["tilt"] / 2), 0 * m], 1))
    A = (hf[:, 0] * hf[:, 1] + hf[:, 0] * hf[:, 2] + hf[:, 1] * hf[:, 2]) * 4 / 3
    c = RHO * a["cd"] * A / (2 * m)
    c = np.minimum(c, .5)
    vc = a["vc"].astype(float)
    glued = vc > 0
    dmg = np.zeros(n); trel = np.full(n, np.nan); vrel = np.zeros(n)
    trel[~glued] = T0
    hs, col, row = a["house"], a["col"], a["row"]
    key = np.where(col >= 0, hs * 10000 + col, -1)
    # 每塊牆磚：同一欄的上一塊
    above = [np.where((key == key[i]) & (row == row[i] + 1))[0] if key[i] >= 0 else np.empty(0, int) for i in range(n)]
    ab = np.full((n, 3), -1)
    for i, x in enumerate(above):
        ab[i, :min(3, len(x))] = x[:3]
    nh = len(T.boxes)
    nw0 = np.array([max(1, ((hs == h) & (row < 80)).sum()) for h in range(nh)])
    turb = r.normal(0, 1, (n, 3))
    P_, Q_ = [], []
    steps = int(round((T1 - T0) / DT))
    for s in range(steps + 1):
        t = T0 + s * DT
        if s % REC == 0:
            P_.append(p.astype("f")); Q_.append(q.astype("f"))
        W, sp = wind(p, t)
        turb = turb * (1 - 2.2 * DT) + r.normal(0, 1, (n, 3)) * math.sqrt(2 * 2.2 * DT)
        W = W + turb * sp[:, None] * np.array((.14, .14, .10))
        # ---- 黏著的
        hold = (ab >= 0) & glued[ab]
        eff = vc * np.where(hold.any(1), 1.14, 1.)
        roof = np.array([(glued & (hs == h) & (row == 90)).mean() * n / 70 for h in range(nh)]) if s % 6 == 0 else roof
        hh = np.maximum(hs, 0)
        eff = eff * np.where((hs >= 0) & (row < 80), 1 + .10 * np.clip(roof[hh], 0, 1), 1.)
        dmg = np.where(glued, dmg + np.clip((sp / np.maximum(eff, 1)) ** 2 - 1, 0, 1.5) * DT * 30, dmg)
        go = glued & (dmg > 1)
        if go.any():
            glued[go] = False; trel[go] = t; vrel[go] = sp[go]
            v[go] = W[go] * .06 + [0, 0, 1.2]
            w[go] = r.normal(0, 1, (go.sum(), 3)) * (2.2 / (.4 + hf[go].max(1)))[:, None]
        f = ~glued
        # ---- 自由的
        R = rot(q)
        hz = np.abs(R[:, 2, :] * hf).sum(1)
        g0 = p[:, 2] <= hz + .012
        rel = W - v
        sr = np.linalg.norm(rel, axis=1)
        near = np.clip(1.4 - p[:, 2] / 6, 0, 1)
        lift = G * np.minimum(sp / a["vl"], 2.) ** 2 * near
        fresh = np.clip(1 - (t - np.nan_to_num(trel, nan=1e9)) / .5, 0, 1)
        k = c * sr * DT * np.where(g0 & (a["vl"] > 900), np.clip(hf[:, 2] / .5, .30, 1), 1)
        acc = np.zeros((n, 3)); acc[:, 2] = -G + lift + fresh * 14
        nv = (v + acc * DT + k[:, None] * W) / (1 + k[:, None])
        # 著地：靜摩擦、動摩擦
        N = np.maximum(G - lift, 0) * .65 * DT
        gx = g0 & (nv[:, 2] <= .3)
        hsn = np.linalg.norm(nv[:, :2], axis=1)
        nv[gx, :2] *= np.maximum(0, 1 - N[gx] / np.maximum(hsn[gx], 1e-6))[:, None]
        p = np.where(f[:, None], p + nv * DT, p)
        v = np.where(f[:, None], nv, 0)
        # 轉動
        w = np.where(f[:, None], w * (1 - .5 * DT) + turb * (sr / 40 * DT * 14 / (.4 + hf.max(1)))[:, None], 0)
        lo = f & (p[:, 2] < hz)
        if lo.any():
            imp = -v[lo, 2]
            p[lo, 2] = hz[lo]
            v[lo, 2] = np.where(imp > 1.2, imp * .26, 0)
            roll = np.stack([-v[lo, 1], v[lo, 0], 0 * imp], 1) / np.maximum(hz[lo], .12)[:, None]
            spd = np.hypot(v[lo, 0], v[lo, 1])
            rk = np.clip(spd / 3, 0, 1)[:, None] * (hf[lo].min(1) / hf[lo].max(1) > .12)[:, None]
            w[lo] = w[lo] * .80 + roll * .20 * rk * .8
        # 慢下來就倒平：最接近朝下的那個面
        sl = f & g0 & (np.linalg.norm(v, axis=1) < 2.0) & (np.linalg.norm(w, axis=1) > -1)
        if sl.any():
            i = np.where(sl)[0]
            Ri = R[i]
            pref = np.abs(Ri[:, 2, :]) / hf[i]                         # 薄的那軸優先朝上
            ax = pref.argmax(1)
            u = Ri[np.arange(len(i)), :, ax]
            u = u * np.where(u[:, 2:] < 0, -1, 1)
            axis = np.cross(u, [0, 0, 1.])
            w[i] = w[i] * .75 + axis * 9 * .25
            w[i, 2] *= .9
        an = np.linalg.norm(w, axis=1)
        w *= np.minimum(1, 16 / np.maximum(an, 1e-6))[:, None]
        an = np.minimum(an, 16)
        dq = np.concatenate([np.cos(an * DT / 2)[:, None], w / np.maximum(np.linalg.norm(w, axis=1), 1e-9)[:, None] * np.sin(an * DT / 2)[:, None]], 1)
        q = np.where((f & (an > 1e-3))[:, None], qmul(dq, q), q)
        q /= np.linalg.norm(q, axis=1)[:, None]
        # 圓頂：推出去、彈開
        d = p - np.array((DOME[0], DOME[1], 0)); dl = np.linalg.norm(d, axis=1); R_ = DOME[2] + .12 + hf.mean(1) * .9
        i = f & (dl < R_)
        if i.any():
            nn = d[i] / dl[i][:, None]
            p[i] = np.array((DOME[0], DOME[1], 0)) + nn * R_[i][:, None]
            vn = (v[i] * nn).sum(1)
            v[i] -= nn * np.where(vn < 0, 1.35 * vn, 0)[:, None]
            w[i] += r.normal(0, 3, (i.sum(), 3)) * (np.abs(vn) > 6)[:, None]
        # 還站著的房子
        if s % 3 == 0:
            st = np.array([(glued & (hs == h) & (row < 80)).sum() for h in range(nh)]) / nw0
        for h, (bx, by, ex, ey, ez) in enumerate(T.boxes):
            if st[h] < .55:
                continue
            i = f & (hs != h) & (np.abs(p[:, 0] - bx) < ex + .25) & (np.abs(p[:, 1] - by) < ey + .25) & (p[:, 2] < ez + .3)
            if i.any():
                px, py = ex + .26 - np.abs(p[i, 0] - bx), ey + .26 - np.abs(p[i, 1] - by)
                sx, sy = np.sign(p[i, 0] - bx), np.sign(p[i, 1] - by)
                xx = px < py
                p[i, 0] += np.where(xx, px * sx, 0); p[i, 1] += np.where(xx, 0, py * sy)
                v[i, 0] = np.where(xx, np.abs(v[i, 0]) * .3 * sx, v[i, 0]); v[i, 1] = np.where(xx, v[i, 1], np.abs(v[i, 1]) * .3 * sy)
    out = dict(P=np.array(P_), Q=np.array(Q_), trel=trel, vrel=vrel)
    st = {}
    for h in range(nh):
        for nm, mk in (("roof", row == 90), ("wall", (row < 80) & (col >= 0))):
            i = (hs == h) & mk
            if i.any():
                g = i & ~np.isnan(trel)
                st[f"house{h}_{nm}"] = dict(gone=round(float(g.sum() / i.sum()), 3), first_s=round(float(np.nanmin(trel[i])), 2) if g.any() else None,
                                            last_s=round(float(np.nanmax(trel[i])), 2) if g.any() else None, wind_kmh=round(float(np.median(vrel[g])) * 3.6) if g.any() else None)
    iv = int(np.where(a["kind"] == "van")[0][0])
    pv = out["P"][:, iv]
    mv = np.where(np.linalg.norm(pv - pv[0], axis=1) > .3)[0]
    st["van"] = dict(first_move_s=round(T0 + mv[0] / 30, 2) if len(mv) else None, top_m=round(float(pv[:, 2].max()), 1), top_s=round(T0 + pv[:, 2].argmax() / 30, 2), end=[round(float(x), 1) for x in pv[-1]])
    st["dome"] = dome_loads()
    st["pieces"] = int(n); st["blocks"] = int(np.isin(a["kind"], ["block", "board", "roof", "plank", "tin", "rafter", "window", "door"]).sum())
    st["max_kmh"] = round(float(vmax(np.linspace(0, 20, 400)).max()) * 3.6)
    return T, a, out, st


if __name__ == "__main__":
    import json, time
    t = time.time()
    T, a, o, st = run()
    print(json.dumps(st, indent=0), round(time.time() - t, 1), "s", o["P"].nbytes // 10 ** 6, "MB", "NaN", np.isnan(o["P"]).any())
    z = o["P"][:, :, 2]
    for k in ("block", "board", "roof", "leaf", "scrap", "van"):
        i = a["kind"] == k
        print(k, i.sum(), "max z by 2s:", [round(float(z[j, i].max()), 1) for j in range(150, len(z), 60)], "far", round(float(np.abs(o["P"][-1, i]).max())))
