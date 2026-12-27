"""怪獸卡車跳巴士的物理（world_phys_moon_jump.py 用；不需要 Blender，可單獨跑）。
- 起跳前：前後輪心沿「平地→圓弧→30 度斜坡」的等距線等速走，三個世界完全一樣。t=0＝後輪離開坡口。
- 空中：整台車是拋體；空氣阻力不算（60 km/h 時約車重的 2%）。離坡時前輪先懸空，重力會讓車頭往下轉，
  轉速正比於重力、飛行時間反比於重力，所以三個世界落地時的角度一樣（落地角度假設司機用油門修到 PITCH1）。
- 落地：平面剛體＋前後懸吊＋輪胎彈簧，車頂是會永久壓扁的材料（FMVSS 220：校車車頂要撐住 1.5 倍車重）。
用法：python3 _jump_sim.py  → 印出三個世界的結果
"""
import math

import numpy as np

G = {"moon": 1.62, "earth": 9.81, "jupiter": 23.1}
V0, ANG = 60 / 3.6, math.radians(30)
RT, WB, HCG = .84, 3.7, .62            # 輪半徑（66 吋胎）、軸距、質心比輪心高（懸吊在靜止長度時）
ZR = 3.10                              # 車頂高＝坡口高
RC = 8.4                               # 坡道圓弧半徑
BUSW, PITCH, X1 = 2.44, 2.92, .30      # 巴士寬、間距、第一台左側離坡口
PITCH1 = math.radians(-9)
MS, MU, IY = 3700., 850., 3700. * 1.75 ** 2
KS, CS, KT, CT = 62e3, 8.5e3, 420e3, 5e3
FY0, FYH = 95e3, 120e3                 # 車頂每軸的降伏力與硬化
DROOP = .30
CA, SA = math.cos(ANG), math.sin(ANG)
LS = (ZR - RC * (1 - CA)) / SA         # 斜坡直線段長


def path(s):
    """輪心（等距線）位置：s＝沿輪心路徑到坡口的距離（負＝還沒到）。回傳 x, z, 斜率角。"""
    lip = np.array([-RT * SA, ZR + RT * CA])
    if s > -LS:
        return lip[0] + s * CA, lip[1] + s * SA, ANG
    rc = RC - RT
    q = (-LS - s) / rc
    p = lip - LS * np.array([CA, SA])
    c = p + rc * np.array([-SA, CA])
    if q < ANG:
        a = ANG - q
        return c[0] + rc * math.sin(a), c[1] - rc * math.cos(a), a
    return c[0] - (q - ANG) * rc, c[1] - rc, 0.


def on_ramp(t):
    """後輪心在 s=V0*t，前輪心在同一條線上相距 WB。"""
    s = V0 * t
    xr, zr, _ = path(s)
    lo, hi = s + WB * .9, s + WB * 1.1
    for _ in range(40):
        m = (lo + hi) / 2
        xf, zf, _ = path(m)
        if math.hypot(xf - xr, zf - zr) < WB:
            lo = m
        else:
            hi = m
    return (xr, zr), (xf, zf), math.atan2(zf - zr, xf - xr)


class Jump:
    def __init__(self, world, dt=1 / 4000, after=1.6):
        self.g = g = G[world]
        (xr, zr), (xf, zf), th = on_ramp(0)
        self.c0 = np.array([(xr + xf) / 2 - HCG * SA, (zr + zf) / 2 + HCG * CA])
        self.v0 = V0 * np.array([CA, SA])
        T = 2 * self.v0[1] / g
        self.w = -(ANG - PITCH1) / T
        # 第一次碰到車頂
        t = T * .7
        while self.low(t) > 0:
            t += dt
        self.tl = t
        self.sim(dt, after)
        self.hit = self.contact_x
        # 完全沒被碰到的巴士數（後輪壓到的也不算過）
        first = self.x0 + self.cell * int(np.argmax(self.Ds[-1] > .01))
        self.first = first
        self.cleared = int(math.floor((first - X1 - BUSW) / PITCH)) + 1
        self.vl = float(np.hypot(self.v0[0], self.v0[1] - g * self.tl)) * 3.6

    def pitch(self, t):
        e = .12 * (1 - math.exp(-max(t, 0) / .12)) if t < 2 else .12
        return ANG + self.w * (t - e)

    def air(self, t):
        return self.c0 + self.v0 * t - np.array([0, .5 * self.g * t * t])

    def droop(self, t):
        """離地後懸吊伸長（輪子往下掉）。"""
        return DROOP * (1 - math.exp(-t / .11) * math.cos(t * 9))

    @staticmethod
    def wheels(c, th, sf, sr):
        """sf、sr＝懸吊壓縮（正＝往車身縮）。"""
        ux, n = np.array([math.cos(th), math.sin(th)]), np.array([-math.sin(th), math.cos(th)])
        return c + ux * WB / 2 + n * (sf - HCG), c - ux * WB / 2 + n * (sr - HCG)

    def low(self, t):
        a, b = self.wheels(self.air(t), self.pitch(t), -self.droop(t), -self.droop(t))
        return min(a[1], b[1]) - RT - ZR

    def sim(self, dt, after):
        g, t = self.g, self.tl
        c, th = self.air(t), self.pitch(t)
        v, w = self.v0 - np.array([0, g * t]), self.w
        s = [-self.droop(t)] * 2
        vs = [0., 0.]
        a, b = self.wheels(c, th, *s)
        self.contact_x = float(a[0] if a[1] < b[1] else b[0])
        cell = .1
        self.cell = cell
        self.x0 = self.contact_x - 6
        n = int(60 / cell)
        D = np.zeros(n)
        rows, Ds = [], []
        for i in range(int(after / dt)):
            if i % 16 == 0:
                rows.append((t, c[0], c[1], th, s[0], s[1]))
                Ds.append(D.copy())
            nrm, ux = np.array([-math.sin(th), math.cos(th)]), np.array([math.cos(th), math.sin(th)])
            wh = self.wheels(c, th, *s)
            F, T = np.array([0, -MS * g]), 0.
            for k in (0, 1):
                p = wh[k]
                arm = (WB / 2 if k == 0 else -WB / 2)
                vax = v + w * np.array([-(p - c)[1], (p - c)[0]]) + nrm * vs[k]
                j = int((p[0] - self.x0) / cell)
                q = slice(max(j - 5, 0), j + 6)
                dx = (np.arange(q.start, q.stop) + .5) * cell + self.x0 - p[0]
                bot = p[1] - np.sqrt(np.maximum(RT * RT - dx * dx, 0))
                pen = ZR - D[q] - bot
                pm = float(pen.max())
                N = 0.
                if pm > 0:
                    d0 = float(D[q].max())
                    fy = FY0 + FYH * d0
                    N = KT * pm - CT * min(vax[1], 0)
                    if N > fy:
                        D[q] = np.maximum(D[q], np.minimum(ZR - bot - fy / KT, D[q] + 12 * dt))
                        N = fy
                    N = max(N, 0)
                fs = max(-60e3, KS * (s[k] + DROOP) + 9e3 * 0 + CS * (vs[k] if vs[k] > 0 else 1.6 * vs[k]))
                if s[k] > .42:
                    fs += 9e5 * (s[k] - .42)
                if s[k] < -DROOP - .02:
                    fs += 4e5 * (s[k] + DROOP + .02)
                fric = -.55 * N * (1 if vax[0] > 0 else 0)
                # 輪軸：沿車身法線滑動
                an = (N * nrm[1] - fs) / MU - g * nrm[1]
                bn = float(F @ nrm) / MS
                vs[k] += (an - (-g * nrm[1]) * 0) * dt
                s[k] += vs[k] * dt
                F = F + nrm * fs + ux * (N * ux[1]) + np.array([fric, 0]) + np.array([0, -MU * g * ux[1]]) * ux[1]
                T += arm * fs - HCG * fric
            v = v + F / (MS + MU) * dt
            w += T / IY * dt
            c = c + v * dt
            th += w * dt
            t += dt
        self.R, self.Ds = np.array(rows), np.array(Ds)

    def state(self, t):
        """(質心 xz, 車身角, 前壓縮, 後壓縮)"""
        if t < 0:
            r, f, th = on_ramp(t)
            k = -.10 * math.exp(-((t + .30) / .16) ** 2)       # 圓弧段壓下去
            s = -k + .0
            c = np.array([(r[0] + f[0]) / 2, (r[1] + f[1]) / 2]) + np.array([-math.sin(th), math.cos(th)]) * (HCG - s)
            return c, th, s, s
        if t <= self.tl:
            d = -self.droop(t)
            return self.air(t), self.pitch(t), d, d
        q = [np.interp(t, self.R[:, 0], self.R[:, i]) for i in range(1, 6)]
        return np.array(q[:2]), q[2], q[3], q[4]

    def crush(self, t):
        """各 x 的車頂壓下量：回傳 (x0, cell, 陣列)。"""
        i = 0 if t <= self.tl else int(min(np.searchsorted(self.R[:, 0], t), len(self.Ds) - 1))
        return self.x0, self.cell, self.Ds[i]

    def dist(self, t):
        """輪子滾過的距離（空中轉速不變）。"""
        return V0 * t if t <= self.tl else V0 * self.tl + (self.state(t)[0][0] - self.air(self.tl)[0])


if __name__ == "__main__":
    for k in G:
        J = Jump(k)
        print(k, 'first', round(J.first,2), round((J.first-X1)%PITCH,2), "飛", round(J.tl, 2), "秒 碰", round(J.hit, 1), "m 過", J.cleared, "台；最高", round(float(J.v0[1] ** 2 / 2 / J.g), 1), "m；落地", round(J.vl, 1), "km/h；壓", round(float(J.Ds[-1].max()), 2),
              "落點在巴士內", round((J.hit - X1) % PITCH, 2))
        for r in J.R[::60]:
            print("   ", np.round(r - np.array([J.tl, J.hit, ZR, 0, 0, 0]), 2), round(float(J.crush(r[0])[2].max()), 2))
