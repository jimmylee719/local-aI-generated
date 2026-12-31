"""恐龍那顆小行星（長片「能量」第 9 位，THE DINOSAUR ASTEROID）。1 單位＝1 公里；撞擊點在 (0,0,0)，地球中心在 (0,0,-6371)。
    import craft_asteroid as A; a = A.Asteroid(); a.update(t)      # t＝影片秒；HIT 那一刻碰到海面
試片：blender -b --factory-startup -noaudio -P craft_asteroid.py -- Asteroid 輸出資料夾 [check|still|motion] [寬]
依據：直徑約 12 公里、約每秒 20 公里、入射角約 60 度（Collins 等 2020 Nature Communications）、落在淺海碳酸鹽台地；
第一道海浪約 1.5 公里高（Range 等 2022）。過程壓縮：真實幾分鐘的挖坑和拋射放進幾秒，比例照拋物線算。
順序：頭部發光 → 碰海（一次閃光）→ 蒸氣火球 → 坑壁往外翻、拋射幕成倒錐形 → 震波把雲推開 → 海浪一圈 → 熔滴落回來。
震波的畫法看過 Bad Normals「EASY way to make a Shockwave in Blender」：根部亮而平順、越往上越碎。"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_hurricane as H  # noqa: E402
import craft_nightearth as N  # noqa: E402
import craft_peaks as K  # noqa: E402
import craft_people as P  # noqa: E402
import craft_saturn as S  # noqa: E402

TAU, V3, ss, nss = C.TAU, Vector, G.ss, G.nss
RE, HIT, R0 = 6371., 4.2, 6.
DIR = C._unit(np.array((-.46, .20, -.866)))                      # 飛行方向：和海面夾 60 度
SUN = C._unit(np.array((-.62, -.50, .42)))
GV = 7.5                                                         # 影片裡的重力（公里／影片秒²），時間壓縮後的值


def travel(t):
    """離撞擊點還有幾公里。"""
    x = HIT - t
    return 27. * x + 1.9 * x * x


def crater(t):
    """坑的半徑：先快後慢（τ^0.4），到 48 公里停。"""
    return 48. * min(1., max(t - HIT, 0.) / 3.2) ** .42


def shockr(t):
    u = max(t - HIT, 0.)
    return 95. * u ** .82


class Asteroid:
    near, clip, speed = .2, 30000., 0.
    t0, dt, tstill = 0., 1.1, 6.4

    def __init__(self):
        self.vals = {}
        r = np.random.default_rng(3)
        self._ground(); self._rock(r); self._plasma(); self._streaks(r); self._smoke(r); self._dome()
        l_ = bpy.data.lights.new("blast", "POINT")
        l_.color, l_.shadow_soft_size, l_.use_shadow, l_.specular_factor = (1., .62, .30), 12., False, .15
        self.lamp = bpy.data.objects.new("blast", l_)
        bpy.context.scene.collection.objects.link(self.lamp)

    def _val(self, k, name, v=0.):
        n = k.N.new("ShaderNodeValue")
        n.outputs[0].default_value = v
        self.vals.setdefault(name, []).append(n.outputs[0])
        return n.outputs[0]

    def put(self, name, v):
        for s in self.vals[name]:
            s.default_value = float(v)

    # ------------------------------------------------------------ 海、陸、雲
    def _ground(self):
        r = np.concatenate([np.linspace(.3, 70, 210, endpoint=False), np.linspace(70, 330, 300, endpoint=False), np.geomspace(330, 4200, 90)])
        nt = 900
        R, T = np.meshgrid(r, np.arange(nt) * TAU / nt, indexing="ij")
        self.R, self.T = R, T
        i = np.arange((len(r) - 1) * nt).reshape(-1, nt)
        F = np.stack([i, i + nt, np.roll(i, -1, 1) + nt, np.roll(i, -1, 1)], -1).reshape(-1, 4)
        self.X, self.Y = R * np.cos(T), R * np.sin(T)
        q = np.stack([self.X, self.Y, 0 * R], -1)
        self.jag = C.vnoise(np.stack([np.cos(T) * 5, np.sin(T) * 5, R * .05], -1), 1., 5, .6, 4) - .5
        self.g = o = H.Hurricane._mesh("sea", R.size, F)
        P.attr(o, "kp", q.reshape(-1, 3) * .01, "FLOAT_VECTOR")
        k = G.Nodes("as_ground")
        p = k.attr("kp", "Vector")
        coast = k.math("ADD", k.math("MULTIPLY", k.noise(p, .22, 14, .60), 1.), k.math("MULTIPLY", k.noise(p, 1.6, 8, .62), .16))
        land = k.rng(coast, .655, .668)
        shal = k.rng(coast, .46, .655)
        sea = k.mix(shal, (.004, .022, .060), (.018, .150, .165))
        sea = k.mix(k.math("MULTIPLY", k.rng(k.noise(p, 2.6, 10, .66), .50, .66), k.rng(shal, .3, .9)), sea, (.10, .27, .23))   # 淺灘、礁
        gr = k.mix(k.rng(k.noise(p, 5., 12, .68), .36, .64), (.018, .050, .014), (.085, .095, .035))
        gr = k.mix(k.rng(coast, .69, .665), gr, (.40, .34, .22))                                 # 沙岸
        burn, hot = k.math("MAXIMUM", k.attr("burn"), k.math("MULTIPLY", k.attr("sco"), land)), k.attr("hot")
        fine = k.noise(p, 26., 12, .70)
        c = k.mix(land, sea, gr)
        c = k.mix(burn, c, k.mix(k.rng(fine, .35, .65), (.055, .040, .032), (.20, .155, .12)))
        fo = k.math("MULTIPLY", k.attr("foam"), k.rng(k.noise(p, 9., 9, .7), .34, .60, .12, 1.))         # 浪牆有破口、厚薄不一
        k.put(k.b.inputs["Base Color"], k.mix(fo, c, (.86, .90, .92)))
        k.put(k.b.inputs["Roughness"], k.math("MAXIMUM", k.math("MAXIMUM", k.rng(land, 0, 1, .30, .95), k.rng(burn, 0, .3, 0, .95)), k.attr("foam")))
        k.put(k.b.inputs["Specular IOR Level"], k.math("MULTIPLY", k.rng(land, 0, 1, .42, .03), k.math("SUBTRACT", 1., burn)))
        k.put(k.b.inputs["Normal"], k.bump(k.math("ADD", k.math("MULTIPLY", fine, k.math("ADD", land, burn)), k.math("MULTIPLY", k.noise(p, 60, 4, .6), .15)), .8, 1.4))
        crack = k.rng(k.noise(p, 7., 10, .72), .40, .62)
        k.put(k.b.inputs["Emission Color"], k.mix(k.rng(hot, .3, 1.2), (1., .13, .012), (1., .62, .22)))
        k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", hot, k.math("ADD", .25, k.math("MULTIPLY", crack, 3.6))))
        o.data.materials.append(k.m)
        # 雲：震波經過就被推開，前緣先擠成一圈白
        self.c = c_ = H.Hurricane._mesh("clouds", R.size, F)
        P.setv(c_, H.globe(R, T, 7. + 0 * R))
        P.attr(c_, "kp", q.reshape(-1, 3) * .01, "FLOAT_VECTOR")
        c_.data.attributes.new("clr", "FLOAT", "POINT"); c_.data.attributes.new("ring", "FLOAT", "POINT")
        k = G.Nodes("as_cloud")
        p = k.attr("kp", "Vector")
        wv = k.N.new("ShaderNodeTexNoise")
        wv.inputs["Scale"].default_value, wv.inputs["Detail"].default_value = .5, 4
        k.L.new(p, wv.inputs["Vector"])
        m = k.N.new("ShaderNodeVectorMath")
        m.operation = "MULTIPLY_ADD"
        k.L.new(wv.outputs["Color"], m.inputs[0]); m.inputs[1].default_value = (1.4, 1.4, 0); k.L.new(p, m.inputs[2])
        q_ = m.outputs[0]
        f1, f2 = k.noise(q_, 2.4, 12, .66), k.noise(q_, 15., 10, .68)
        d = k.math("ADD", k.math("ADD", k.math("MULTIPLY", k.noise(q_, .55, 5, .55), .62), k.math("MULTIPLY", f1, .34)), k.math("MULTIPLY", f2, .20))
        k.put(k.b.inputs["Base Color"], k.mix(k.rng(f2, .3, .64), (.56, .63, .74), (.97, .96, .95)))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = 1., 0.
        k.put(k.b.inputs["Normal"], k.bump(d, .9, 9.))
        al = k.math("MULTIPLY", k.rng(d, .585, .72), k.attr("clr"))
        k.put(k.b.inputs["Alpha"], k.math("MAXIMUM", k.math("MULTIPLY", al, .95), k.math("MULTIPLY", k.attr("ring"), k.rng(f2, .30, .60))))
        k.m.surface_render_method = "BLENDED"
        c_.data.materials.append(k.m)
        c_.visible_shadow = False

    # ------------------------------------------------------------ 岩石
    def _rock(self, r):
        o = N.ball("rock", 1., 300)
        D = np.empty(len(o.data.vertices) * 3, "f"); o.data.vertices.foreach_get("co", D)
        D = D.reshape(-1, 3).astype(float)
        q = 1 + .34 * (C.vnoise(D, 1.15, 3, .5, 2) - .5) * 2
        for _ in range(11):                                                                        # 削出幾個大面
            n = C._unit(r.normal(size=3))
            e = r.uniform(.80, .98) / np.maximum(D @ n, .05)
            q = -np.log(np.exp(-q * 26) + np.exp(-e * 26)) / 26
        rid = 1 - np.abs(C.vnoise(D, 3.6, 4, .55, 5) - .5) * 2
        q += .085 * (rid - .6) + .030 * (C.vnoise(D, 11., 4, .6, 7) - .5) * 2 + .010 * (C.vnoise(D, 38., 3, .6, 9) - .5) * 2
        cav = np.zeros(len(D))
        for i in range(150):                                                                       # 撞擊坑：大的少、小的多
            c, s = C._unit(r.normal(size=3)), min(.42, .040 * (1 + r.pareto(1.5)))
            x = np.linalg.norm(D - c, axis=1) / s
            bowl = np.where(x < 1, -(1 - x ** 2) * .30, 0) + .085 * np.exp(-((x - 1.04) / .16) ** 2)
            q += s * bowl
            cav += np.where(x < 1, 1 - x ** 2, 0) * .6
        V = D * q[:, None] * R0 * np.array((1.12, .96, .90))
        P.setv(o, V)
        P.attr(o, "rest", V, "FLOAT_VECTOR")
        P.attr(o, "cav", np.clip(cav + (.62 - rid) * 1.2, 0, 1))
        k = G.Nodes("as_rock")
        p = k.attr("rest", "Vector")
        a, b = k.noise(p, .55, 10, .66), k.noise(p, 3.4, 10, .70)
        col = k.mix(k.rng(a, .35, .65), (.070, .062, .056), (.185, .165, .145))
        col = k.mix(k.math("MULTIPLY", k.rng(b, .52, .68), .7), col, (.30, .275, .245))
        k.put(k.b.inputs["Base Color"], k.mix(k.math("MULTIPLY", k.attr("cav"), .65), col, (.030, .026, .024)))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .92, .15
        k.put(k.b.inputs["Normal"], k.bump(b, .9, .12, k.bump(k.noise(p, 14, 8, .7), .7, .03)))
        fr = N.sunward(k, tuple(DIR))                                                              # 迎風面燒紅，凹處先亮
        hz = k.math("MULTIPLY", k.rng(k.math("ADD", fr, k.math("MULTIPLY", k.math("SUBTRACT", b, .5), .9)), .05, .95), self._val(k, "heat"))
        k.put(k.b.inputs["Emission Color"], k.mix(k.rng(hz, .2, .9), (1., .10, .008), (1., .60, .20)))
        k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", hz, 3.4))
        o.data.materials.append(k.m)
        # 表面的大石塊
        cs = []
        for i in r.choice(len(V), 260, replace=False):
            cs.append((V[i] * .995, R0 * .012 * (1 + min(5, r.pareto(1.6)))))
        W, F, _ = C.boulders(cs, 4, 12, .30)
        b_ = G.obj("rockbits", W, F, k.m, False)
        P.attr(b_, "rest", W, "FLOAT_VECTOR"); P.attr(b_, "cav", np.zeros(len(W)))
        b_.parent = o
        self.rock = o

    # ------------------------------------------------------------ 弓形震波＋尾焰
    def _plasma(self):
        self.pl = []
        ax = V3((-DIR).tolist()).to_track_quat("Z", "Y").to_euler()                                # 本地 +Z 朝後
        for j, (r1, L, gain) in enumerate(((7.7, 62., .85), (6.9, 40., 1.))):
            n, m = 120, 96
            u = np.linspace(0, 1, n) ** 1.8
            z = -R0 * 1.14 + u * L                                                                 # 弓形震波緊貼岩石，離太遠會像玻璃膠囊
            rad = r1 * np.sqrt(1 - np.exp(-(z + R0 * 1.14) / 4.2)) * (1 - .80 * nss(u, .25, 1.)) + .01
            A, U = np.meshgrid(np.arange(m) * TAU / m, np.arange(n))
            V = np.stack([rad[U] * np.cos(A), rad[U] * np.sin(A), z[U]], -1).reshape(-1, 3)
            i = np.arange((n - 1) * m).reshape(-1, m)
            o = H.Hurricane._mesh(f"plasma{j}", n * m, np.stack([i, np.roll(i, -1, 1), np.roll(i, -1, 1) + m, i + m], -1).reshape(-1, 4))
            P.setv(o, V)
            P.attr(o, "pp", np.stack([np.cos(A), np.sin(A), z[U] / 9.], -1).reshape(-1, 3), "FLOAT_VECTOR")
            P.attr(o, "pu", u[U].ravel())
            k = G.Nodes(f"as_plasma{j}")
            mp = k.N.new("ShaderNodeVectorMath")
            cz = k.N.new("ShaderNodeCombineXYZ")
            k.put(cz.inputs[2], self._val(k, "flow"))
            k.L.new(k.attr("pp", "Vector"), mp.inputs[0]); k.L.new(cz.outputs[0], mp.inputs[1])
            n1, n2 = k.noise(mp.outputs[0], 1.7, 7, .66, (1, 1, .30)), k.noise(mp.outputs[0], 5.5, 6, .7, (1, 1, .16))
            lw = k.N.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
            rim = k.math("POWER", lw.outputs["Facing"], 1.5)
            soft = k.rng(lw.outputs["Facing"], 1., .86)                                             # 切邊淡掉
            pu = k.attr("pu")
            shred = k.rng(k.math("SUBTRACT", k.math("ADD", k.math("MULTIPLY", n1, .7), k.math("MULTIPLY", n2, .5)), k.math("MULTIPLY", pu, .56)), .26, .54)
            al = k.math("MULTIPLY", k.math("MULTIPLY", k.math("ADD", k.rng(pu, .16, .0, .16, .62), k.math("MULTIPLY", rim, k.math("ADD", .10, k.math("MULTIPLY", k.rng(pu, .10, .015), .85)))), k.math("MULTIPLY", shred, soft)), k.math("MULTIPLY", k.math("POWER", k.math("SUBTRACT", 1., pu), 1.4), self._val(k, "heat")), True)
            c = k.mix(k.rng(pu, 0., .14), (1., .50, .12), (1., .22, .022))
            c = k.mix(k.rng(pu, .15, .75), c, (.80, .10, .055))
            N.emit(k, c, 3.4 * gain, al)
            k.m.use_backface_culling = True
            o.data.materials.append(k.m)
            o.rotation_euler, o.visible_shadow = ax, False
            self.pl.append(o)

    # ------------------------------------------------------------ 熔滴：拋物線，拖一條亮尾巴
    def _streaks(self, r, n=900):
        self.sn, self.sm = n, 9
        self.sb = r.uniform(.02, 1.5, n) ** 1.2
        self.sa = r.uniform(0, TAU, n)
        el = np.radians(r.uniform(38, 74, n))
        v = 30 + 44 * r.random(n) ** 1.5
        self.sv = np.stack([np.cos(el) * np.cos(self.sa), np.cos(el) * np.sin(self.sa), np.sin(el)], -1) * v[:, None]
        self.sw = r.uniform(.16, .60, n) * (1 + (r.random(n) < .07) * 1.6)
        m = self.sm
        q = (np.arange(n)[:, None] * m * 2 + np.arange(m - 1)[None] * 2).ravel()
        self.st = o = H.Hurricane._mesh("streaks", n * m * 2, np.stack([q, q + 1, q + 3, q + 2], -1))
        P.attr(o, "hd", np.tile(np.repeat(np.linspace(0, 1, m), 2), n))
        o.data.attributes.new("gl", "FLOAT", "POINT")
        k = G.Nodes("as_streak")
        N.emit(k, k.mix(k.math("MULTIPLY", k.attr("hd"), k.attr("gl")), (1., .16, .02), (1., .74, .38)), 4.2, k.math("MULTIPLY", k.math("POWER", k.attr("hd"), 1.8), k.attr("gl"), True))
        o.data.materials.append(k.m)
        o.visible_shadow = False

    def _streak_pos(self, t):
        a = np.maximum(t - HIT - self.sb, 0)[..., None]
        p = self.sv * a * np.exp(-.05 * a)
        p[..., 2] -= .5 * GV * a[..., 0] ** 2
        r0 = np.array([crater(HIT + b) for b in self.sb]) * .7
        p[..., 0] += r0 * np.cos(self.sa); p[..., 1] += r0 * np.sin(self.sa)
        return p, a[..., 0]

    # ------------------------------------------------------------ 煙：0 拋射幕 1 蒸氣火球 2 坑口塵裙 3 入射時留下的尾跡
    M = (4300, 1500, 800, 700)

    def _smoke(self, r):
        k = self.k = np.repeat(np.arange(4), self.M)
        n = len(k)
        u = np.concatenate([(np.arange(c) + r.random(c)) / c for c in self.M])
        self.b = np.choose(k, [.04 + 3.0 * u ** 1.35, .0 + 1.5 * u ** 1.5, .25 + 3.6 * u, 1.0 + 3.2 * u - HIT])
        self.a, self.q, self.z, self.v = r.uniform(0, TAU, n), r.normal(0, 1, n), r.random(n), r.random(n)
        # 拋射幕不是均勻的：一條一條的輻射股
        ray = .5 + .5 * np.sin(self.a * 13 + 2 * np.sin(self.a * 3)) * np.sin(self.a * 5 + 1.)
        self.ray = np.where(k == 0, .86 + .26 * ray, 1.)
        self.s = np.clip(r.lognormal(0, .40, n), .45, 2.3)
        self.B = S.Billow(n, SUN, 8, col=((.034, .026, .026), (.66, .52, .40)), fire=((.70, .085, .006), (1., .58, .15)), planes=(60., -60.), soot=.92)

    def flow(self, t):
        k, n = self.k, len(self.k)
        age = np.maximum(t - HIT - self.b, 0.)
        rc = 48. * np.clip(np.maximum(self.b, 0) / 3.2, 0, 1) ** .42
        ca, sa = np.cos(self.a), np.sin(self.a)
        # 0：從坑緣以 50 度左右拋出去，越晚拋的越慢 → 自然長成倒錐形的幕
        v = np.minimum(47., 27 * (np.maximum(rc, 6) / 48) ** -1.05) * self.ray * (1 + .05 * self.q)
        el = np.radians(50 + 3 * self.q)
        r0 = rc + v * np.cos(el) * age * np.exp(-.03 * age)
        z0 = v * np.sin(el) * age - .5 * GV * age ** 2
        s0 = self.s ** 1.5 * (1.1 + 2.0 * age ** .8)
        # 1：蒸氣火球：往上往外脹，頂部翻捲
        e = 1 - np.exp(-age / 1.2)
        th = np.arccos(np.clip(self.z, 0, 1)) * .80
        lob = 1 + .20 * np.sin(3 * self.a + 5.0 * th + 1.) * np.sin(th * 2.2 + .6) + .13 * np.sin(7 * self.a - 9 * th)      # 一團一團的瓣，外形不要是切齊的平頂
        rr = (18 + 62 * e * (.5 + .5 * self.v)) * lob
        r1 = rr * np.sin(th) * (.70 + .5 * e) * (1 + .16 * nss(rr * np.cos(th), 20, 60) * e)
        z1 = rr * np.cos(th) * (.80 + 1.05 * e) + (6 + 11 * np.cos(th) ** 2) * age                                      # 正中間升得最快：圓頂
        s1 = self.s ** 1.5 * (3.4 + 6.6 * e)
        # 2：貼地往外滾的塵裙（密度流）
        e2 = 1 - np.exp(-age / 1.9)
        r2 = rc * 1.0 + (22 + 62 * self.v) * e2
        s2 = self.s ** 1.7 * (1.3 + 4.0 * e2)
        z2 = s2 * 1.02 + self.z * 7 * e2                                                          # 片子不能插進海面，會被切成一條直邊
        # 3：入射時留下的尾跡
        d3 = np.array([travel(HIT + b) if q == 3 else 0 for b, q in zip(self.b, k)])
        p3 = -DIR[None] * d3[:, None] + np.stack([self.q, self.z * 2 - 1, self.v * 2 - 1], -1) * (1.6 + 1.2 * age)[:, None]
        s3 = self.s * (1.7 + 1.5 * age)
        r_, z_, s_ = np.choose(k, [r0, r1, r2, 0 * r0]), np.choose(k, [z0, z1, z2, 0 * z0]), np.choose(k, [s0, s1, s2, s3])
        z_ = np.where((k == 0) | (k == 1), np.maximum(z_, np.where(z_ > -s_ * .3, s_ * .98, z_)), z_)
        p = np.stack([r_ * ca, r_ * sa, z_ - r_ ** 2 / (2 * RE)], -1)
        p[k == 3] = p3[k == 3]
        on = (t - HIT > self.b) & (p[:, 2] > -6)
        life = np.choose(k, [9., 8., 9., 5.])
        a = np.choose(k, [.86, .92, .80, .42]) * nss(age, 0, .12) * (1 - nss(age, life * .5, life)) * on * np.where(k == 0, nss(p[:, 2], -5, 3), 1.)
        h = np.choose(k, [1.0 * np.exp(-age / .55) + .85 * (self.v > .80) * np.exp(-age / 2.2) + .65 * np.exp(-(z_ / 15) ** 2) * np.exp(-age / 2.4), 1.30 * np.exp(-age / 1.5) + .55 * (self.v > .84) * np.exp(-age / 4.), .75 * np.exp(-age / .9), .9 * np.exp(-age / .35)])
        d = np.zeros(n)
        if (a > .01).sum() > 20:
            d = self.B.shade(p, s_, a, 9., 8, .62)
        h = h * (.30 + 1.0 * self.v) * (1 - .55 * d)                                               # 每團冷熱不同、背光面先暗，火球才有立體
        d = np.clip(d + np.where(k == 0, .16 + .30 * (1 - self.ray / 1.24), np.where(k == 2, .34, 0.)) , 0, 1)
        d = np.maximum(d, np.clip(2.6 * h, 0, 1))                                                   # 還有餘溫的煙要先變黑：灰白的煙加紅光會變成粉紅棉花
        return dict(p=p, s=s_ * 1.42, a=a, h=np.clip(h, 0, 1), d=d)

    # ------------------------------------------------------------ 震波圓頂：根部亮而平順，越往上越碎越淡
    def _dome(self):
        n, m = 60, 240
        E, A = np.meshgrid(np.linspace(0, math.pi / 2, n), np.arange(m) * TAU / m, indexing="ij")
        D = np.stack([np.cos(E) * np.cos(A), np.cos(E) * np.sin(A), np.sin(E)], -1).reshape(-1, 3)
        i = np.arange((n - 1) * m).reshape(-1, m)
        self.dm = o = H.Hurricane._mesh("dome", n * m, np.stack([i, np.roll(i, -1, 1), np.roll(i, -1, 1) + m, i + m], -1).reshape(-1, 4))
        P.setv(o, D)
        P.attr(o, "geo", D, "FLOAT_VECTOR"); P.attr(o, "el", np.sin(E).ravel())
        k = G.Nodes("as_dome")
        lw = k.N.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
        f, el = lw.outputs["Facing"], k.attr("el")
        nz = k.noise(k.attr("geo", "Vector"), 5., 8, .66)
        rim = k.math("MULTIPLY", k.math("POWER", f, 5.), k.rng(f, 1., .965))
        cut = k.rng(k.math("SUBTRACT", nz, k.math("MULTIPLY", el, .42)), .10, .42)
        N.emit(k, k.mix(k.rng(el, 0, .5), (1., .93, .84), (.55, .72, 1.)), 1.2, k.math("MULTIPLY", k.math("MULTIPLY", rim, cut), self._val(k, "dome"), True))
        o.data.materials.append(k.m)
        o.visible_shadow = False

    def update(self, t):
        u = t - HIT
        s = travel(t)
        hit = u >= 0
        pos = V3((-DIR * max(s, 0)).tolist())
        heat = float(ss(150 - s, 40, 108))
        self.rock.location, self.rock.rotation_euler = pos, (.5 + .22 * t, .3 + .10 * t, .16 * t)
        self.rock.scale = (.001,) * 3 if u > .10 else (1, 1, 1)
        self.put("heat", heat * (1. + .10 * math.sin(23 * t) * math.sin(9.1 * t)) * (0 if u > .10 else 1)); self.put("flow", -5.2 * t)
        for o in self.pl:
            o.location, o.scale = pos, (.001,) * 3 if u > .10 else (1, 1, 1)
        # 地面：坑、翻起的坑緣、外圍一圈浪
        R, rc = self.R, max(crater(t), .01)
        x = R / rc * (1 + .13 * self.jag)
        dep = .36 * rc
        h = np.where(x < 1, -dep * (1 - x ** 2) ** .8 if False else -dep * np.clip(1 - x ** 2, 0, 1) ** .8, 0) + .13 * rc * np.exp(-((x - 1.08) / .17) ** 2) * (1 + 1.1 * self.jag)
        if not hit:
            h = 0 * R
        wr = 34. * max(u, 0.) + 12
        wave = 4.6 * math.exp(-max(u, 0) / 4.) * float(ss(u, .3, 1.)) * np.exp(-((R - wr - 14 * self.jag) / 8.) ** 2) * (1 + 1.2 * self.jag) * (R > rc)
        P.setv(self.g, H.globe(R, self.T, h + wave))
        burn = nss(x, 1.62, 1.12) * hit
        sco = .85 * nss(R + 26 * self.jag, 70 + 62 * max(u, 0) ** .8, 30 + 50 * max(u, 0) ** .8) * hit      # 熱輻射把附近的陸地燒焦
        hot = (np.clip(1.15 - x, 0, 1) ** .6 * 1.5 * math.exp(-max(u, 0) / 3.6) + 2.2 * math.exp(-max(u, 0) / .22) * np.exp(-(R / 26) ** 2)) * hit
        for nm, v in (("burn", burn), ("sco", sco), ("hot", hot), ("foam", np.clip(wave / 3., 0, 1) * (.5 + 1.0 * self.jag + .3))):
            P.attr(self.g, nm, np.asarray(v, "f").ravel())
        self.g.data.update()
        sr = shockr(t)
        w = R + 22 * self.jag
        P.attr(self.c, "clr", (nss(w, sr - 26, sr - 2) if hit else np.ones_like(R)).ravel())
        P.attr(self.c, "ring", ((.95 * np.exp(-((w - sr) / (5 + .045 * sr)) ** 2) * math.exp(-u / 2.4)) if hit else 0 * R).ravel())
        self.c.data.update()
        q = max(sr * .92, .01)
        self.dm.scale = (q, q, q * .72)
        self.put("dome", .20 * math.exp(-max(u, 0) / 1.3) * hit)
        # 熔滴
        n, m = self.sn, self.sm
        cam = bpy.context.scene.camera
        eye = np.array(cam.location) if cam else np.array((0, -300., 100))
        X, A = zip(*[self._streak_pos(t - .62 * (1 - i / (m - 1))) for i in range(m)])
        X, A = np.stack(X, 1), np.stack(A, 1)
        tn = C._unit(np.gradient(X, axis=1) + 1e-6)
        sd = C._unit(np.cross(tn, eye - X) + 1e-9) * (self.sw[:, None] * np.linspace(.25, 1, m)[None])[..., None]
        P.setv(self.st, np.stack([X - sd, X + sd], 2).reshape(-1, 3))
        al = A[:, -1]
        gl = nss(al, 0, .1) * np.exp(-al / 3.4) * (X[:, -1, 2] > 0)
        P.attr(self.st, "gl", np.repeat(gl, m * 2))
        self.st.data.update()
        self.B.gain.default_value = 1. + 1.5 * math.exp(-max(u, 0) / .45) * hit
        self.B.update(t, self.flow(t), 0.)
        self.lamp.location = pos + V3((0, 0, 0)) if not hit else (0, -6, 16 + 14 * min(u, 3))
        self.lamp.data.energy = (3e4 * heat) if not hit else 8e6 * (math.exp(-u / .16) + .34 * math.exp(-u / 1.7))

    def check(self):
        for t in (0., 2., 4.1, 4.6, 6.5, 9.):
            f = self.flow(t)
            on = f["a"] > .02
            print("TRIS CHECK t=%.1f 高度 %.0f km 坑 %.0f km 震波 %.0f km 煙 %d 片%s" % (t, max(travel(t), 0) * -DIR[2], crater(t), shockr(t), on.sum(), "，最高 %.0f 最遠 %.0f" % (f["p"][on][:, 2].max(), np.hypot(*f["p"][on][:, :2].T).max()) if on.any() else ""))


def scene():
    N.scene(tuple(SUN), (-.09, .02))                                                                            # 星空＋太陽（關影子的那盞換掉）
    for o in list(bpy.data.objects):
        if o.type == "LIGHT" and o.name.startswith("sun"):
            bpy.data.objects.remove(o)
    K.sunlamp(tuple(SUN), (1., .93, .84), 4.8, .009).data.shadow_maximum_resolution = .25
    K.sunlamp((.5, -.5, .7), (.42, .62, 1.), .45, .5, False)
    nr, nt = 300, 480                                                                              # 大氣殼：越靠地平線越厚
    A, T = np.meshgrid(np.linspace(.0004, 1, nr) ** 1.5 * .75, np.arange(nt) * TAU / nt, indexing="ij")
    D = np.stack([np.sin(A) * np.cos(T), np.sin(A) * np.sin(T), np.cos(A)], -1).reshape(-1, 3)
    i = np.arange((nr - 1) * nt).reshape(-1, nt)
    H_ = 62.                                                                                   # 比鏡頭低：鏡頭鑽進殼裡天色會跳
    s = H.Hurricane._mesh("air", len(D), np.stack([i, i + nt, np.roll(i, -1, 1) + nt, np.roll(i, -1, 1)], -1).reshape(-1, 4))
    P.setv(s, D * (RE + H_) - (0, 0, RE))
    k = G.Nodes("as_air")
    lw = k.N.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
    cs = k.math("SUBTRACT", 1., lw.outputs["Facing"])
    edge = math.sqrt(1 - (RE / (RE + H_)) ** 2)
    al = k.math("MULTIPLY", k.math("MULTIPLY", k.math("MULTIPLY", k.math("POWER", 2.71828, k.math("MULTIPLY", cs, -7.5)), 1.25), k.math("POWER", k.rng(cs, 0., edge * 1.02), 1.7)), .95, True)
    N.emit(k, k.mix(k.rng(cs, edge * .35, edge * 1.5), (.045, .16, .62), (.34, .60, 1.)), 1.05, al)
    s.data.materials.append(k.m)
    s.visible_shadow = False


def follow(t):
    """先貼著岩石飛，再停住讓它自己掉下去（升空那招反過來用），爆開之後慢慢後退。"""
    p = -DIR * max(travel(t), 0)
    a, b = ss(t, .5, 3.7), ss(t, HIT + .1, 9.6)
    near = p + np.array((-10., -23., 5.5))
    wide = np.array((-62. - 40 * b, -330. - 330 * b, 112. + 88 * b))
    pos = near + (wide - near) * a
    tg = p * (1 - ss(t, 2.0, 4.1)) + np.array((0, 0, 18. + 30 * b)) * ss(t, 2.0, 4.1)
    return tuple(pos), tuple(tg), 34


VIEW = [(.5, follow), (3.2, follow), (5.0, follow), (7.6, follow)]


def demo(out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T = time.time()
    a = Asteroid()
    print("TRIS build %.1fs" % (time.time() - T))
    if "check" in mode:
        a.check()
    if not any(m in mode for m in ("still", "motion")):
        return
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera, cam.data.clip_start, cam.data.clip_end = cam, a.near, a.clip
    scene()
    sc.render.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    ev.use_raytracing, ev.shadow_ray_count, ev.shadow_step_count, ev.shadow_resolution_scale = False, 1, 6, .5
    sc.view_settings.view_transform = "AgX"
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            sc.view_settings.look = lk
            break
        except TypeError:
            pass
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def shot(t, v, name, pc, sa):
        p, tg, lens = v(t) if callable(v) else v
        cam.location, cam.data.lens = V3(p), lens
        cam.rotation_euler = (V3(tg) - cam.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.view_layer.update()
        q = time.time()
        a.update(t)
        q1 = time.time()
        sc.render.resolution_percentage, ev.taa_render_samples = pc, sa
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
        print("TRIS %s 更新 %.1fs 算圖 %.1fs" % (name, q1 - q, time.time() - q1))
    for m in mode.split("+"):
        if m.startswith("still"):
            for i, (t, v) in enumerate(VIEW):
                if len(m) == 5 or str(i) in m[5:]:
                    shot(t, v, f"s{i}.png", 100, 32)
        if m == "motion":
            for i in range(9):
                shot((.2, 1.6, 2.8, 3.8, 4.3, 4.9, 5.9, 7.2, 9.2)[i], follow, f"m{i}.png", 50, 16)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    demo(os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
