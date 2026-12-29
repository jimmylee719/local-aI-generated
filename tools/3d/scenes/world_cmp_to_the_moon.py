"""3D 比較長片「去月球要多久」（第三頻道，16:9）。12 位選手一站一位，全部往畫面右邊（+Y）前進；站和站之間鏡頭往右甩過去接起來。
一次只載入一位選手，記憶體小。地球在前面的站很大、越後面越小，月球反過來：不用看數字也知道走到哪了。
用法：~/ai-studio/tools/3d/blender -b --factory-startup -noaudio -P world_cmp_to_the_moon.py -- params.json 輸出資料夾
params：who（站名，road＝片頭片尾的地球到月球）、timeline（[{id,start,dur}] 秒）、marks（{touch, arrive}：登月、光抵達的整片秒數）、cuts（片頭片尾的快切）、fps、res、samples、stills [格…] 或 step
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_light as L_  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_ship as G_  # noqa: E402
import craft_space as X  # noqa: E402
import craft_subs as B  # noqa: E402
import craft_swans as W_  # noqa: E402
import craft_voyage as V  # noqa: E402
import craft_walker as K  # noqa: E402

TAU = 2 * math.pi
sm = lambda x, a, b: float(S.smooth(np.array(float(x)), a, b))  # noqa: E731

# 站：類別、太陽方向和強度、補光（kit）、地球 (中心, 半徑)、月球 (中心, 半徑)、滑進滑出距離 sl（公尺）、鏡頭 [(時間比例, 位置, 看哪裡, 焦段)]
ST = {
    "walker": dict(c=K.Walker, sun=(.93, .12, .46), sune=4.6, fill=150, strip=90, earth=((-60, -88, 12), 30), sl=3.2,
                   sy=-.055,
                   cam=[(0, (4.2, 1.7, 1.0), (0, .06, .95), 33), (.45, (2.55, 3.1, 1.5), (0, .02, 1.12), 34), (1, (2.9, 4.5, 1.25), (0, .0, .92), 34)]),
    "smart1": dict(c=X.Smart1, kit="space", sun=(.85, .75, .55), earth=((-64, -82, -34), 34), sl=9,
                   cam=[(0, (6.6, 7.4, 2.4), (0, 0, .0), 23), (.36, (5.2, 6.0, .6), (0, 0, -.1), 25), (.64, (2.35, 3.0, -.85), (0, 0, -.14), 31), (1, (4.4, 5.6, -.2), (0, 0, -.05), 27)]),
    "elevator": dict(c=V.Elevator, sun=(.80, .35, .48), earth=((-52, -95, -66), 52), moon=((-88, -58, 9), 9), sl=8,
                     cam=[(0, (5.2, 7.8, 2.8), (-.55, -.3, 1.45), 26), (.45, (2.35, 3.9, 1.75), (0, -.1, 1.35), 31), (1, (4.6, 6.6, 3.9), (-.35, -.3, 1.9), 27)]),
    "loco": dict(c=V.SteamTrain, sun=(.86, .02, .50), earth=((-330, -250, 62), 92), vol=1, sl=15,
                 sx=.045,
                 cam=[(0, (13.0, 14.8, 2.7), (.1, 3.0, 1.9), 28), (.40, (5.2, 6.0, 1.35), (.7, 1.5, 1.35), 27), (.62, (7.4, 12.4, 1.7), (.3, 3.0, 1.7), 28), (1, (10.2, 17.5, 2.4), (.0, 3.1, 1.9), 32)]),
    "geese": dict(c=W_.SwanEngine, sun=(.86, .22, .46), sune=3.6, fill=800, strip=160, earth=((-70, -64, -52), 40), moon=((-34, 60, 22), 8), sl=9,
                  cam=[(0, (9.8, 7.2, 2.7), (0, 2.7, 2.0), 27), (.45, (6.0, 7.6, 2.5), (.0, 2.9, 1.85), 25), (1, (9.8, 6.2, 1.6), (0, 2.7, 1.9), 27)]),
    "ship": dict(c=G_.GreekShip, sun=(.80, .30, .50), sune=4.4, fill=2600, strip=700, earth=((-150, -150, -95), 92), moon=((-120, 100, 52), 20), sl=22,
                 cam=[(0, (21.5, 19.0, 3.4), (0, .6, 1.5), 27), (.5, (11.6, 17.6, 3.6), (.3, 4.2, 1.7), 30), (1, (21.0, 15.5, 5.2), (0, .6, 1.6), 27)]),
    "concorde": dict(c=V.Concorde, sun=(.62, -.40, .66), sune=6.8, fill=700, earth=((-470, -300, -330), 215), sl=48,
                     cam=[(0, (12.0, 46.0, 3.4), (0, 22.0, -.3), 29), (.36, (17.0, 47.0, 6.5), (0, 18.0, -.3), 29), (.70, (38, 50, 27), (-.5, 6.0, -.8), 31), (1, (50, 40, 21), (-.5, 5.0, -.8), 33)]),
    "apollo": dict(c=X.LunarModule, kit="lm", sun=(.93, -.10, .40), earth=((-690, -440, 250), 40), sl=9, tz=.55, sy=-.08,
                   cam=[(0, (11.4, 12.8, 2.7), (0, .6, 3.9), 27), (.50, (9.4, 10.6, 1.35), (0, .6, 3.0), 26), (1, (9.0, 11.2, 2.2), (.1, .7, 3.0), 30)]),
    "verne": dict(c=V.VerneShell, sun=(.30, -.62, .72), sune=2.6, strip=180, earth=((-46, -34, -13), 13), moon=((-56, 14, -12), 7), sl=7,
                  cam=[(0, (7.4, 1.8, 3.6), (.35, 1.0, .20), 29), (.42, (6.0, 2.2, 3.3), (.50, .95, .25), 30), (1, (8.0, 3.7, 2.8), (.3, 1.1, .20), 30)]),
    "luna2": dict(c=X.Luna2, kit="space", sun=(1., -.22, .42), moon=((-30, -50, -15), 25), sl=3.4,
                  cam=[(0, (1.45, 2.15, .75), (0, .08, .14), 33), (.4, (1.9, 2.6, .95), (0, .06, .22), 31), (1, (1.6, 2.7, .75), (0, .05, .10), 31)]),
    "horizons": dict(c=X.NewHorizons, kit="space", sun=(.55, .95, .70), earth=((-60, -44, -30), 5.2), moon=((-40, 20, -6), 11), sl=5.5,
                     cam=[(0, (4.9, 5.0, 2.1), (.45, .30, .10), 31), (.45, (3.7, 4.4, 1.9), (.30, .40, .15), 31), (1, (4.8, 4.4, 1.3), (.45, .35, .1), 31)]),
    "light": dict(c=L_.LightPulse, ev=.55, sun=(.80, .42, .40), sune=4.2, fill=120, strip=60, earth=(tuple(L_.AIM * 900), 92), sl=1.6,
                  cam=[(0, (-2.35, 2.05, 1.05), (-.08, .08, .42), 36), (1, (-1.35, 1.45, .95), (-.03, .04, .40), 40)],
                  cam2=[(0, (1.02, -1.50, .36), (-4.2, 6.2, 6.5), 25), (1, (1.00, -1.44, .37), (-4.2, 6.2, 6.8), 28)],
                  cam3=[(0, (-1.75, 1.75, .98), (-.06, .06, .43), 36), (.3, (-1.45, 1.62, .95), (-.04, .05, .43), 37), (1, (-2.25, 1.35, .82), (-.08, .10, .47), 34)]),
    "road": dict(c=None, sun=(.80, .30, .40), sl=0, sx=0.,
                 cam=[(0, (19., -7.5, 5.6), (0, 6.0, 1.2), 30), (.5, (38., 12., 8.0), (0, 20.5, .6), 28), (1, (47., 24., 10.0), (0, 21.8, .4), 27)],
                 cam2=[(0, (172., 32., 32.), (0, 26.2, -.6), 82), (1, (168., 27., 30.), (0, 25.8, -.6), 82)]),
}


class Road:
    """片頭片尾：地球在左、月球在右，中間一條發光的路，光點一直往月球跑。大小和距離不照比例（畫面上寫明）。"""
    E, M = Vector((0, 0, 0)), Vector((0, 44, 2.2))

    def __init__(self, sun):
        self.eb = V.EarthBall(self.E, 7.4, sun, turn=(.35, 0, 2.2))
        self.mb = V.MoonBall(self.M, 3.7, nu=620, face=(.85, -.45, .12))
        a, b = self.E + Vector((0, 7.55, .6)), self.M - Vector((0, 3.75, .15))
        q = np.linspace(0, 1, 260)
        self.P = np.stack([np.sin(math.pi * q) * 1.0, a.y + (b.y - a.y) * q, a.z + (b.z - a.z) * q + np.sin(math.pi * q) * 1.5], 1)
        line = B.glow("rd_line", (.30, .66, 1.), 1.3)
        S.mesh("rd_line", B.Bathysphere._tv(self.P, .018, 10), [(i * 10 + j, i * 10 + (j + 1) % 10, (i + 1) * 10 + (j + 1) % 10, (i + 1) * 10 + j) for i in range(259) for j in range(10)], line, rest=False)
        tick, dot = B.glow("rd_tick", (.75, .90, 1.), 2.6), B.glow("rd_dot", (1., .80, .42), 9.)
        self.dots = []
        for i in range(1, 12):                                                             # 刻度小環：路有多長看得出來
            p, d = self.at(i / 12)
            e = B.empty("rd_ring", None, p)
            e.rotation_mode = "QUATERNION"
            e.rotation_quaternion = d.to_track_quat("Y", "Z")
            B.Bathysphere._ring(e, [(-.025, .13), (-.025, .17), (.025, .17), (.025, .13)], tick, 40)
        d = (self.M - self.E).normalized()                                                 # 光走直線：頭是一顆亮球，後面拖一道漸淡的尾巴
        self.A, self.B = self.E + d * 7.45, self.M - d * 3.72
        self.pulse = [puffball("rd_pulse", (.35, 1., .55), 7.), puffball("rd_core", (.8, 1., .85), 16., 1.6)]
        n = 160
        q = np.linspace(0, 1, n)
        ln = np.stack([np.array(self.A) * (1 - u) + np.array(self.B) * u for u in q])
        self.tail = S.mesh("rd_tail", B.Bathysphere._tv(ln, .075, 12), [(i * 12 + j, i * 12 + (j + 1) % 12, (i + 1) * 12 + (j + 1) % 12, (i + 1) * 12 + j) for i in range(n - 1) for j in range(12)], L_.beam_mat("rd_tail", (.35, 1., .55), 6.)[0], rest=False)
        S.paint_attr(self.tail, "lum", np.zeros(n * 12))
        self.tail.visible_shadow = False
        self.lt = bpy.data.lights.new("rd_l", "POINT")
        self.lt.color, self.lt.shadow_soft_size = (.45, 1., .62), .3
        self.lo = bpy.data.objects.new("rd_l", self.lt)
        bpy.context.scene.collection.objects.link(self.lo)
        self.road = [o for o in bpy.data.objects if o.name.startswith(("rd_line", "rd_ring", "ring"))]
        for i in range(9):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=.065, segments=20, ring_count=12)
            o = bpy.context.object
            o.data.materials.append(dot)
            o.visible_shadow = False
            self.dots.append(o)

    def at(self, q):
        x = min(max(q, 0), .9999) * (len(self.P) - 1)
        i = int(x)
        d = Vector(self.P[i + 1] - self.P[i])
        return Vector(self.P[i]) + d * (x - i), d.normalized()

    def shoot(self, u):
        """u＝離抵達還有幾秒（負的）。None＝平常的路。"""
        for o in self.road + self.dots:
            o.hide_render = u is not None
        on = u is not None and -1.28 <= u <= .02
        for o in [*self.pulse, self.tail, self.lo]:
            o.hide_render = not on
        self.lt.energy = 0.
        if u is None:
            return
        f = math.exp(-((u + 1.28) / .10) ** 2)                                             # 出發那一下閃光
        q = min(1., max(0., (u + 1.28) / 1.28))
        p = self.A.lerp(self.B, q)
        for o, r_ in zip(self.pulse, (.62, .20)):
            o.location, o.scale = p, (r_ * (1 + 1.6 * f),) * 3
        x = np.linspace(0, 1, 160)
        S.paint_attr(self.tail, "lum", np.repeat((x <= q) * (.10 + .9 * np.exp(-(q - x) / .16)) if on else 0 * x, 12))
        self.lo.location, self.lt.energy = p, 900. * on

    def update(self, t):
        self.eb.e.rotation_euler.z = 2.2 + .020 * t
        self.eb.update(t)
        for i, o in enumerate(self.dots):
            q = (t * .055 + i / 9) % 1
            o.location = self.at(q)[0]
            o.scale = (sm(q, 0, .04) * (1 - sm(q, .96, 1)),) * 3


# ---------------------------------------------------------------- 每站自己的時間和額外動作
def puffball(name, col, power, soft=2.6):
    """柔邊的光球：中間亮、邊緣淡到沒有，不是硬邊圓片。"""
    m, _ = L_.beam_mat(name, col, power, soft)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=48, ring_count=24)
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    o.data.materials.append(m)
    S.paint_attr(o, "lum", np.ones(len(o.data.vertices)))
    o.visible_shadow = False
    return o


class Extra:
    def __init__(self, who, cfg, a, bodies, seg, P):
        self.who, self.a, self.b, self.P = who, a, bodies, P
        self.main = next(((s, s + d) for s, d in [(x["start"], x["dur"]) for x in P["timeline"] if x["id"] == who]), (0., 12.))
        self.mk = P.get("marks", {})
        if who == "luna2":
            self._impact()
        if who == "apollo":                                                                # 傾斜另外用一層父物件：讀 a.root.matrix_local 會拿到舊值，小艇會浮在半空
            self.wob = B.empty("wobble", a.site)
            a.root.parent = self.wob
        if who == "concorde":                                                              # 整架飛機慢慢滾轉、起伏；尾焰拉長
            self.wob = B.empty("wobble")
            a.root.parent = self.wob
            self.fl = [o for o in a.root.children_recursive if o.name.startswith("flame")]
            print("flames", len(self.fl))
        if who == "light":
            self.hit = self.mk.get("arrive", self.main[0] + 7.) - self.main[0]
            a.period, a.hit, a.v = 1e4, self.hit, 640.
            self.again = 2.56                                                              # 之後每 2.56 秒（一趟來回）再來一道
            c = Vector(ST[who]["earth"][0])
            m = B.glow("ll_src", (.45, 1., .62), 30.)
            self.src = puffball("ll_srcglow", (.35, 1., .55), 1.7)
            self.src.location = c - L_.AIM * 93
            bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=24, ring_count=12)
            self.run = bpy.context.object                                                  # 從地球跑過來的那一段光
            self.run.data.materials.append(m)
            self.run.rotation_mode = "QUATERNION"
            self.run.rotation_quaternion = L_.AIM.to_track_quat("Z", "Y")
            for o in (self.src, self.run):
                o.visible_shadow = False

    def fall(self, t):
        T = self.main[1] - self.main[0] - 2.6
        q = min(1., max(0., (t - (T - 2.9)) / 2.9))
        return q * q * (3 * q ** .5 - 2 * q ** 1.5) if q < 1 else 1.

    def _impact(self):
        """撞擊點：月面上一小點閃光，加一圈往外擴的噴出物。"""
        c, R = Vector(ST["luna2"]["moon"][0]), ST["luna2"]["moon"][1]
        n = (Vector((1.6, 2.7, .75)) - c).normalized()
        n = (n + Vector((.10, -.16, .20))).normalized()
        self.hitp, self.hn = c + n * R * 1.002, n
        self.fo = puffball("l2_flash", (1., .82, .58), 14.)
        rng = np.random.default_rng(4)
        N = 2600
        az, el, v = rng.uniform(0, TAU, N), rng.uniform(.5, 1.05, N), rng.lognormal(0, .45, N)
        q = np.array(n.to_track_quat("Z", "Y").to_matrix())
        self.ej = (np.stack([np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)], 1) * v[:, None]) @ q.T
        o = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float)
        self.oc = o[None] * (.012 * rng.lognormal(0, .6, N))[:, None, None]
        F = [tuple(i * 6 + k for k in f) for i in range(N) for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))]
        self.eo = S.mesh("ejecta", np.zeros((N * 6, 3)), F, B.glow("l2_ej", (.95, .84, .70), 1.8), rest=False)
        for x in (self.fo, self.eo):
            x.visible_shadow = False
        rr, aa = np.linspace(0, 1, 40), np.linspace(0, TAU, 96, endpoint=False)             # 撞出來的新坑：碗＋隆起的邊＋一圈亮的新土
        Rg, Ag = np.meshgrid(rr, aa, indexing="ij")
        w = 1 + .035 * np.sin(3 * Ag + 1) + .020 * np.sin(7 * Ag)
        z = np.where(Rg < .5, -.10 + .19 * (Rg / .5) ** 2, .09 * np.exp(-((Rg - .5) / .16) ** 2)) - .11 * S.smooth(Rg, .6, 1.)
        Vc = np.stack([Rg * w * np.cos(Ag), Rg * w * np.sin(Ag), z * (1 + .07 * S.fbm(np.stack([Rg * np.cos(Ag) * 6, Rg * np.sin(Ag) * 6, Rg * 0], -1).reshape(-1, 3), 1., 3, 4).reshape(Rg.shape)) + .05], -1).reshape(-1, 3)
        self.cr = S.mesh("newcrater", Vc @ q.T, [(i * 96 + j, (i + 1) * 96 + j, (i + 1) * 96 + (j + 1) % 96, i * 96 + (j + 1) % 96) for i in range(39) for j in range(96)], C.paint("l2_soil", (.165, .160, .150), .95, scale=6, grime=.35, micro=.6), rest=False)
        self.cr.location = self.hitp
        self.cr.visible_shadow = False
        l = bpy.data.lights.new("impact", "POINT")
        l.shadow_soft_size, l.color = .4, (1., .80, .55)
        self.il = bpy.data.objects.new("impact", l)
        bpy.context.scene.collection.objects.link(self.il)
        self.il.location = self.hitp + n * 1.3

    def update(self, t):
        """t＝這一站開始後幾秒（片頭片尾的快切自己給）。"""
        a, who = self.a, self.who
        if who == "road":
            s_ = self.P["timeline"][-1]["start"] if not self.P.get("light_cut") else self.P["light_cut"]
            a.shoot(self.now - self.mk["arrive"] if s_[0] - .01 <= self.now < s_[1] + .01 else None)
        if who == "apollo":
            u = t - (self.mk.get("touch", self.main[0] + 9.) - self.main[0])
            a.update(max(0., u + a.T0))
            k = .026 * sm(u, -2.4, -.4) * (1 - sm(u, 0., .50)) - .010 * math.exp(-max(0., u - .1) * 3.2) * math.sin(max(0., u - .1) * 9)      # 一腳先著地，機身再擺正、晃一下
            self.wob.matrix_basis = Matrix.Translation((0, 0, abs(k) * 4.4)) @ Matrix.Rotation(k, 4, Vector((.55, .83, 0)).normalized())
        elif who == "light":
            n = max(0, math.floor((t - self.hit + 1.28) / self.again))
            t -= n * self.again
            a.update(t)
            u = t - self.hit
            f = math.exp(-((u + 1.28) / .10) ** 2) + .55 * sm(u, -1.28, -1.2) * (1 - sm(u, -.9, -.3))
            self.src.scale = (max(.001, 46 * f),) * 3
            q = (u + 1.28) / 1.28                                                          # 1.28 秒走完全程，等速
            on = 0 < q < .93
            self.run.scale = (1.1, 1.1, 34) if on else (.001,) * 3
            self.run.location = L_.AIM * (807 * (1 - q))
        elif who == "luna2":
            a.update(min(t, 40.))
            T = self.main[1] - self.main[0] - 2.6                                          # 結束前 2.6 秒撞上
            q = self.fall(t)
            for o in a.root.children_recursive:
                o.visible_shadow = False                                                       # 影子落在遠處的月面上會比探測器還大，看起來像另一個飛行物
            base = Vector((.05 * math.sin(t * .6), .05 * math.sin(t * .45 + 1), .05 * math.sin(t * .5)))
            a.root.location = base.lerp(self.hitp, q)
            for o in [a.root, *a.root.children_recursive]:
                o.hide_render = t >= T
            u = t - T
            f = math.exp(-max(u, 0) / .22) if u > 0 else 0.
            self.fo.location, self.fo.scale = self.hitp, (max(.001, .95 * f),) * 3
            self.il.data.energy = 1500 * (f + .12 * math.exp(-max(u, 0) / .9) * (u > 0))
            r = 1 - math.exp(-max(u, 0) / .9)
            Pj = np.array(self.hitp) + self.ej * 3.4 * r * (u > 0)
            self.eo.hide_render = self.cr.hide_render = u <= 0
            self.cr.scale = (.95 * (.35 + .65 * (1 - math.exp(-max(u, 0) / .12))),) * 3
            K.setco(self.eo, (Pj[:, None] + self.oc * (u > 0) * (.22 + .55 * math.exp(-max(u, 0) / .5))).reshape(-1, 3))
        elif who == "concorde":
            a.update(t)
            self.wob.matrix_basis = Matrix.Translation((0, 0, .8 * math.sin(t * .62))) @ Matrix.Rotation(.13 * math.sin(t * .75 - .6), 4, "Y") @ Matrix.Rotation(.045 * math.sin(t * .55 + .4), 4, "X")
            for o in self.fl:
                o.scale = (1.25, o.scale[1] * 2.3, 1.25)
        else:
            a.update(t + (1. if who not in ("smart1", "concorde", "verne", "horizons", "road") else 0.))
        eb, mb = self.b.get("earth"), self.b.get("moon")
        if eb and who != "road":
            eb.update(t)
        if who == "elevator" and eb:                                                       # 越升越高：地球往下沉、變小
            eb.e.scale = (math.exp(-.022 * t),) * 3
            eb.e.location.z = ST[who]["earth"][0][2] - 1.0 * t
        if who == "horizons" and mb:                                                       # 路過月球：月球從右前方往左後方掠過
            T = self.main[1] - self.main[0]
            q = t / T
            mb.o.location = Vector((-40 - 8 * abs(q - .5), 4 - 60 * q, -5 - 3 * q))


def main():
    av = sys.argv[sys.argv.index("--") + 1:]
    P, OUT = json.load(open(av[0])), os.path.abspath(av[1])
    os.makedirs(OUT, exist_ok=True)
    who, FPS, tl = P["who"], P.get("fps", 60), P["timeline"]
    cfg = ST[who]
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    s = Vector(cfg["sun"]).normalized()
    a = cfg["c"]() if cfg["c"] else Road(s)
    kit = cfg.get("kit", "voy")
    X.studio_world(s, *{"lm": [], "space": [(.17, .19, .24)], "voy": [(.17, .18, .20)]}[kit])
    X.sunlight(s, cfg.get("sune", 6.2 if kit != "voy" else 5.2))
    if kit == "lm":
        S.area(Vector((-9, 6, 5)), (0, 0, 3.4), 7, 45, (.70, .80, 1), "DISK")
    elif kit == "space":
        S.area(Vector((-15, 9, -9)), (0, 0, 0), 12, 1500, (.45, .68, 1), "DISK")
    elif who != "road":
        S.area(Vector((-15, 9, 6)), (0, 0, 1.5), 14, cfg.get("fill", 900), (.50, .68, 1), "DISK")
        for x, z, en in ((7.5, 9.5, cfg.get("strip", 700)), (-6, 8, cfg["strip"] * .5 if "strip" in cfg and who != "verne" else 350)):
            l = S.area(Vector((x, 0, z)), (0, 0, 2.6), 30, en, (.92, .95, 1), "RECTANGLE") or sc.collection.objects[-1]
            l.data.size, l.data.size_y = 30, 1.1
    bodies = {}
    if "earth" in cfg:
        bodies["earth"] = V.EarthBall(*cfg["earth"], s)
    if "moon" in cfg:
        c0 = cfg["cam"][len(cfg["cam"]) // 2][1]
        c, R = cfg["moon"]
        bodies["moon"] = V.MoonBall(c, R, nu=820 if who in ("luna2", "horizons") else 300, face=Vector(c0) - Vector(c))
    # 這一站在整片裡出現的每一段：(起秒, 迄秒, 鏡頭起, 鏡頭迄, 主段？, 站內時間起點, 用哪組鏡頭)
    SG = []
    sp = P.get("light_cut")                                                                # 光：先看反射鏡 → 地球和月球同框、光走過去 → 光到的那一刻切回鏡面；時間連續，1.28 秒是真的
    for x in tl:
        if x["id"] == who:
            if who == "light" and sp:
                e = [x["start"], *sp, x["start"] + x["dur"]]                               # 中間那一段是 road 站的地月同框，光真的走 1.28 秒
                SG += [(e[i], e[i + 1], 0., 1., ("in", "", "out")[i], e[i] - e[0], ("cam", "", "cam3")[i]) for i in (0, 2)]
            else:
                SG.append((x["start"], x["start"] + x["dur"], 0., 1., "both", 0., "cam"))
    for c in P.get("cuts", []):
        if c["who"] == who:
            SG.append((c["start"], c["start"] + c["dur"], c["a"], c["b"], "", c.get("t0", 3.), c.get("cam", "cam")))
    SG.sort()
    ex = Extra(who, cfg, a, bodies, SG, P)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.clip_start, cam.data.clip_end = .05, 5000

    def route(rows_):
        U, rows = [c[0] for c in rows_], []
        for _, p, tg, lens in rows_:
            d = Vector(p) - Vector(tg)
            rows.append((math.atan2(d.y, d.x), math.asin(d.z / d.length), math.log(d.length), *tg, lens))
        R = np.array(rows)
        R[:, 0] = np.unwrap(R[:, 0])
        if len(U) == 2:
            U, R = [0, .5, 1], np.array([R[0], (R[0] + R[1]) / 2, R[1]])
        return [S.curve(U, R[:, i]) for i in range(7)]
    paths = {k: route(cfg[k]) for k in ("cam", "cam2", "cam3") if k in cfg}
    last = next((x["start"] for x in tl if x["id"] == "outro"), 1e9)
    IN, OUTS = 1.05, .40

    def scene_at(t, sg):
        s0, s1, a0, a1, mode, _, ck = sg
        u = min(1, max(0, (t - s0) / (s1 - s0)))
        q = a0 + (a1 - a0) * (.22 * u + .78 * (u * u * (3 - 2 * u)))
        az, el, ld, x, y, z, lens = (float(f(q)) for f in paths[ck])
        d = math.exp(ld)
        tg = Vector((x, y, z))
        if cfg.get("tz"):                                                                  # 小艇還在空中：看的點跟著抬高一點
            h = a.height(max(0., t - s0 + sg[5] + a.T0 - (ex.mk.get("touch", ex.main[0] + 9.) - ex.main[0])))
            tg.z += cfg["tz"] * h
        off = yaw = 0.
        if who == "luna2" and mode:                                                        # 跟著探測器往下：撞擊時離月面約 8 公尺，看得到坑
            tg = tg.lerp(ex.hitp, ex.fall(t - s0) * .985)
            d *= 1 + 1.35 * ex.fall(t - s0)
        if mode in ("both", "in"):                                                         # 進場：從左邊滑進來、煞住，鏡頭同時往右甩正
            e = min(1, (t - s0) / IN)                                                      # 不夾在 0：第一格的前一格也要在動，不然那一格沒有動態模糊、會閃一下
            off -= cfg["sl"] * (1 - e) ** 3
            yaw += .95 * (1 - e) ** 3.4
        if mode in ("both", "out") and s1 < last + .01:
            e = max(0, (t - (s1 - OUTS)) / OUTS)
            off += cfg["sl"] * .8 * e ** 2.6
            yaw -= .95 * e ** 2.8
        n = Vector((noise.noise((t * .35, 0, 0)), noise.noise((0, t * .31, 5)), noise.noise((3, 0, t * .33)))) * .007 * d
        o = Vector((0, off, 0))
        p = tg + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * d + n + o
        r = (tg + o - p).to_track_quat("-Z", "Y")
        if yaw:
            r = Matrix.Rotation(yaw, 3, "Z").to_quaternion() @ r
        return p, r, lens

    r = sc.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y = P.get("res", [1920, 1080])
    r.fps = FPS
    r.image_settings.file_format, r.image_settings.quality = "JPEG", 95
    ee = sc.eevee
    ee.taa_render_samples, ee.use_raytracing = P.get("samples", 16), P.get("rt", True)
    if hasattr(ee, "shadow_pool_size"):
        ee.shadow_pool_size = "1024"                                                         # 石頭多的月面，預設 512 會爆、影子閃
    ee.ray_tracing_options.resolution_scale, ee.ray_tracing_options.trace_max_roughness = P.get("rtscale", "1"), .30
    for k, v in (("shadow_ray_count", 2), ("shadow_step_count", 8)):
        if hasattr(ee, k):
            setattr(ee, k, v)
    if cfg.get("vol"):
        for k, v in (("volumetric_tile_size", "2"), ("volumetric_samples", 96), ("use_volumetric_shadows", True), ("volumetric_shadow_samples", 24), ("volumetric_start", 1.), ("volumetric_end", 60.), ("use_volume_custom_range", True)):
            if hasattr(ee, k):
                setattr(ee, k, v)
    r.use_motion_blur, r.motion_blur_shutter = P.get("blur", True), .45
    sc.view_settings.view_transform = "AgX"
    look = "Medium High"
    sc.view_settings.look = next((i.identifier for i in type(sc.view_settings).bl_rna.properties["look"].enum_items if look in i.identifier), sc.view_settings.look)
    sc.view_settings.exposure = cfg.get("ev", 0.)
    cam.data.shift_x, cam.data.shift_y = P.get("shift") or (cfg.get("sx", .055), cfg.get("sy", -.045))           # 右邊讓給時間尺、下面讓給名牌和字幕
    cam.rotation_mode = "QUATERNION"

    def frame(f, sg):
        t = f / FPS
        ex.now = t
        ex.update(t - sg[0] + sg[5])
        sc.frame_set(f)
        cam.animation_data_clear()
        old = None
        for df in (-1, 0, 1):
            p, q, lens = scene_at((f + df) / FPS, sg)
            if old:
                q.make_compatible(old)
            old = q
            cam.location, cam.rotation_quaternion = p, q
            cam.keyframe_insert("location", frame=f + df)
            cam.keyframe_insert("rotation_quaternion", frame=f + df)
        cam.data.lens = scene_at(t, sg)[2] * P.get("zoom", 1.)                          # 直式預告（res 1080×1920）用 shift、zoom 重新構圖
        qa, qb = scene_at(t - .5 / FPS, sg)[1], scene_at(t + .5 / FPS, sg)[1]
        fast = qa.rotation_difference(qb).angle > .02
        for own in (r, ee):
            if hasattr(own, "motion_blur_steps"):
                own.motion_blur_steps = 8 if fast else 1
        sc.frame_set(f)
        r.filepath = os.path.join(OUT, f"f{f:05d}.jpg")
        bpy.ops.render.render(write_still=True)

    t0, n = time.time(), 0
    want = set(P["stills"]) if P.get("stills") else None
    for sg in SG:
        for f in range(int(round(sg[0] * FPS)), int(round(sg[1] * FPS))):
            if (f in want) if want is not None else (f % P.get("step", 1) == 0):
                if os.path.exists(os.path.join(OUT, f"f{f:05d}.jpg")) and not P.get("force"):
                    continue
                frame(f, sg)
                n += 1
    print(f"DONE {who} {n} 格 {time.time() - t0:.1f} 秒")


if __name__ == "__main__" and "--" in sys.argv:
    main()
