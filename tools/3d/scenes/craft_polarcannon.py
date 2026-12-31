"""凡爾納的極地大砲（長片「能量」第 8 位，THE POLAR CANNON，Sans dessus dessous，1889 公版小說）。1 單位＝1 公尺。
    import craft_polarcannon as Q; a = Q.PolarCannon(); a.update(t)      # t＝影片秒；FIRE 那一刻開砲
試片：blender -b --factory-startup -noaudio -P craft_polarcannon.py -- PolarCannon 輸出資料夾 [check|still|motion] [寬]
照原文：在吉力馬札羅山腰水平鑿一條直徑 27 公尺、深 600 公尺的砲膛，砲彈 18 萬噸、每秒 2,800 公里（所以看不到砲彈，只看到一道光）。
砲口朝 −Y。本地座標「管」：+Z＝往山裡、−Z＝砲口外。小人和蒸汽吊車是大小的尺。鏡頭開砲後完全不動：地球也沒有動。"""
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
import craft_nightearth as N  # noqa: E402
import craft_peaks as K  # noqa: E402
import craft_people as P  # noqa: E402
import craft_saturn as S  # noqa: E402

TAU, V3, ss, nss = C.TAU, Vector, G.ss, G.nss
FIRE, RB, ZC = 4.0, 13.5, 17.                                     # 開砲時刻、砲膛半徑、砲膛中心高度
KEY = C._unit(np.array((-.78, -.42, .30)))                        # 西邊的餘暉
FOG = (.170, .125, .150)


def stone(name, c1, c2, scale=.5):
    k = G.Nodes(name)
    p = k.attr("rest", "Vector")
    a, b = k.noise(p, scale, 10, .66), k.noise(p, scale * 8, 8, .7)
    k.put(k.b.inputs["Base Color"], k.mix(k.math("MULTIPLY", k.rng(b, .5, .68), .6), k.mix(k.rng(a, .32, .68), c1, c2), tuple(x * .35 for x in c1)))
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .92, .2
    k.put(k.b.inputs["Normal"], k.bump(b, .8, .12, k.bump(a, .6, .5)))
    P.fogged(k, FOG, .00022)
    return k.m


def lamp(at, e, col=(1., .58, .26), r=.4):
    l_ = bpy.data.lights.new("lamp", "POINT")
    l_.energy, l_.color, l_.shadow_soft_size, l_.use_shadow = e, col, r, False
    o = bpy.data.objects.new("lamp", l_)
    o.location = at
    bpy.context.scene.collection.objects.link(o)
    return o


class BigJet(S.Jet):
    """口徑 27 公尺的火舌：外形起伏小而長（照火箭那支的比例會像揉爛的紙），碎的部分交給材質。"""
    def update(self, t, L, pw):
        z = self.s * L
        c, q = np.cos(self.a), np.sin(self.a)
        rag = C.vnoise(np.stack([c[None] * 1.5 + 0 * z[:, None], q[None] * 1.5 + 0 * z[:, None], (z[:, None] * .022 - t * 2.6) + 0 * self.a[None]], -1), 1.5, 4, .5, self.seed) - .5
        r = self.r(z)[:, None] * (1 + .62 * rag * np.clip(z[:, None] / 60, 0, 1))
        x, y = r * c, r * q
        P.setv(self.o, np.stack([x + self.at[0], y + self.at[1], np.repeat(-z[:, None], self.seg, 1) + self.at[2]], -1))
        P.attr(self.o, "fp", np.stack([x, y, np.repeat(-z[:, None], self.seg, 1)], -1).reshape(-1, 3), "FLOAT_VECTOR")
        self.off.default_value = (self.seed * 7.3, 0, 260. * t)
        self.pw.default_value = pw


class PolarCannon:
    near, clip, speed = .3, 40000., 0.
    t0, dt, tstill = 0., 1., 5.4

    def __init__(self):
        r = np.random.default_rng(5)
        self.iron = S.metal("pc_iron", (.085, .082, .082), (.155, .140, .125), .46, .85, .5)
        self.steel = S.metal("pc_steel", (.30, .30, .31), (.42, .41, .40), .30, 1., .6)
        self.wood = C.oak("pc_wood", (.24, .135, .062), (.15, .115, .085))
        self.glow = N.G.Nodes("pc_glow")
        self.glow.put(self.glow.b.inputs["Base Color"], (.1, .05, .02)); self.glow.put(self.glow.b.inputs["Emission Color"], (1., .60, .26)); self.glow.b.inputs["Emission Strength"].default_value = 14.
        self.tube = P.empty("tube", None, (0, 0, ZC))
        self.tube.rotation_euler = (-math.pi / 2, 0, 0)
        self._land(r); self._portal(r); self._bore(r); self._works(r); self._crowd(r); self._blast(r)
        self.lamp = lamp((0, -46, 26), 0, (1., .62, .30), 10.)
        self.flash = K.sunlamp((.76, .64, .02), (1., .55, .25), 0., .02)                               # 火光照到觀眾和草：從砲口方向來的一道斜光
        self.inner = lamp((0, 26, ZC), 0, (1., .55, .22), 5.)
        f = C._unit(np.array((10, -30, 24.)) - self.CAM)
        self.rim = lamp(tuple(self.CAM + f * 46 + np.array((6., 0, 9.))), 0, (1., .50, .20), 6.)          # 火光從小丘後面掃過來：草尖和人的輪廓鑲一道橘邊

    # ------------------------------------------------------------ 地形
    def height(self, X, Y):
        X, Y = np.asarray(X, float), np.asarray(Y, float)
        n1 = K.vnoise(X, Y, .0065, 3, 6, .52, True)
        n2 = K.vnoise(X, Y, .030, 8, 5, .52)
        up = np.clip((Y - 2) / 260, 0, 9)
        up = 1.05 * np.tanh(up / 1.05)                                                                # 山腰就好，不要一路長到天上：後面要看得到雪頂
        hill = 118 * up ** .72 * (1 - .80 * nss(X, 50, 420)) + 11 * n1 * nss(Y, 6, 160) * nss(Y, 900, 260) + 7 * n2 * nss(Y, 3, 60)
        cut = 47 + .52 * np.maximum(Y - 2, 0) + 3 * n2
        w = nss(np.abs(X), 74, 38) * (Y > 2)                                                          # 砲口上方削成一片山壁
        h = np.where(Y > 2, np.maximum(hill, 0) * (1 - w) + np.maximum(cut, hill) * w, 0)
        side = nss(np.abs(X), 60, 210) * nss(Y, -260, 10)
        h += side * (24 + 9 * n1 + 5 * n2) * (1 - .75 * nss(X, 40, 260))
        h += 1.0 * n2 * nss(np.hypot(X, Y + 40), 60, 160) * (Y <= 2) - 90 * nss(Y, -330, -1500) ** 1.
        return h

    def _land(self, r):
        y = np.unique(np.concatenate([np.linspace(-2600, -340, 60), np.linspace(-340, 0, 170), np.linspace(1.4, 3.2, 3), np.linspace(4, 420, 210), np.linspace(420, 1500, 60)]))
        x = np.unique(np.concatenate([np.linspace(-1700, -330, 60), np.linspace(-330, 330, 330), np.linspace(330, 1700, 60)]))
        X, Y = np.meshgrid(x, y, indexing="ij")
        Z = self.height(X, Y)
        self.gx, self.gy, self.gz = x, y, Z
        k = G.Nodes("pc_land")
        p = k.N.new("ShaderNodeNewGeometry").outputs["Position"]
        a, b, c = k.noise(p, .012, 8, .6), k.noise(p, .10, 10, .68), k.noise(p, 1.3, 8, .7)
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.N.new("ShaderNodeNewGeometry").outputs["Normal"], sp.inputs[0])
        flat = k.rng(k.math("ADD", sp.outputs[2], k.math("MULTIPLY", k.math("SUBTRACT", b, .5), .35)), .74, .90)
        rock = k.mix(k.rng(b, .34, .66), (.085, .062, .052), (.215, .160, .125))
        soil = k.mix(k.rng(a, .35, .65), (.150, .105, .055), (.090, .098, .040))
        soil = k.mix(k.math("MULTIPLY", k.rng(c, .5, .66), .55), soil, (.045, .050, .022))
        k.put(k.b.inputs["Base Color"], k.mix(flat, rock, soil))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .95, .1
        k.put(k.b.inputs["Normal"], k.bump(c, .7, .35, k.bump(b, .8, 2.2)))
        P.fogged(k, FOG, .00030)
        o = K.grid("land", x, y, Z, k.m)
        import bmesh
        bm = bmesh.new(); bm.from_mesh(o.data)                                                         # 砲口那片陡面挖掉，不然會擋住砲膛
        bad = [f for f in bm.faces if abs(f.calc_center_median().x) < 21 and f.calc_center_median().y < 4.2 and max(v.co.z for v in f.verts) - min(v.co.z for v in f.verts) > 9]
        bmesh.ops.delete(bm, geom=bad, context="FACES"); bm.to_mesh(o.data); bm.free()
        # 山坡上的岩塊和矮灌木：遠景才有小東西可以對照，不會是一片糊的貼圖
        rb, B_ = np.random.default_rng(41), []
        for _ in range(420):
            bx, by = rb.uniform(-300, -48), rb.uniform(-150, 210)
            bs = min(5.2, .7 * float(rb.lognormal(0, .65)) + .4)
            B_.append(((bx, by, float(self.height(np.array([[bx]]), np.array([[by]]))[0, 0]) + .15 * bs), bs))
        V_, F_ = C.boulders(B_, 9, 12, .34)[:2]
        ob = G.obj("scree", V_, F_, stone("pc_scree", (.115, .084, .068), (.215, .165, .130), .8), False)
        P.attr(ob, "rest", np.array(V_, float), "FLOAT_VECTOR")
        sh_ = G.grass(15000, (-300, -44, -160, 210), 12, (1.1, 3.4))
        v_ = np.empty(len(sh_.data.vertices) * 3, "f"); sh_.data.vertices.foreach_get("co", v_); v_ = v_.reshape(-1, 3)
        v_[:, 2] += self.height(v_[:, :1], v_[:, 1:2])[:, 0] - .1
        P.setv(sh_, v_)
        # 遠方的吉力馬札羅：寬頂、雪冠、一條條溝
        g = np.linspace(-15000, 15000, 420)
        X, Y = np.meshgrid(g, g, indexing="ij")
        q = np.hypot(X, Y) * (1 + .10 * K.vnoise(X, Y, .00016, 4, 4))
        H = 4300 * np.exp(-(np.maximum(q - 900, 0) / 4300) ** 1.12) + 260 * K.vnoise(X, Y, .0011, 9, 6, .55, True) * nss(q, 200, 3000) - 900
        k = G.Nodes("pc_kili")
        p = k.N.new("ShaderNodeNewGeometry").outputs["Position"]
        sp = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(p, sp.inputs[0])
        a, b = k.noise(p, .0012, 10, .66), k.noise(p, .007, 8, .7)
        sn = k.rng(k.math("ADD", sp.outputs[2], k.math("MULTIPLY", k.math("SUBTRACT", a, .5), 2300.)), 2420., 2700.)
        k.put(k.b.inputs["Base Color"], k.mix(sn, k.mix(k.rng(b, .35, .65), (.075, .055, .055), (.150, .115, .100)), (.86, .87, .92)))
        k.b.inputs["Roughness"].default_value = .9
        k.put(k.b.inputs["Normal"], k.bump(b, .9, 70., k.bump(a, .6, 200.)))
        P.fogged(k, (.250, .185, .235), .000034)
        self.kili = K.grid("kili", g + 13200, g + 7600, H, k.m)

    # ------------------------------------------------------------ 砲口：石牆、拱石、鑄鐵箍
    def _portal(self, r):
        wall = stone("pc_wall", (.20, .165, .135), (.33, .28, .23), .6)
        B = []
        def block(x0, x1, z0, z1, y=0., d=1.6):
            g = .05
            B.append(((x0 + x1) / 2, y, (z0 + z1) / 2, (x1 - x0) / 2 - g, d / 2, (z1 - z0) / 2 - g))
        z = 0.
        for row in range(24):                                                                         # 一皮一皮的石塊，避開圓洞
            h = r.uniform(1.75, 2.15)
            x = -47 + r.uniform(-2, 0)
            half = 47 - .06 * z
            while x < half:
                w = r.uniform(2.4, 4.6)
                cx, cz = x + w / 2, z + h / 2
                if abs(cx) < half and math.hypot(cx, cz - ZC) > 20.6:
                    block(x, x + w, z, z + h, r.uniform(-.14, .14))
                x += w
            for sx in (-1, 1):                                                                       # 兩端的扶壁：石牆才像嵌進山裡，不是立著一片板子
                block(sx * 47.5 - 4.2, sx * 47.5 + 4.2, z, z + h, -1.4 - .045 * (47 - z) + r.uniform(-.1, .1), 7.5)
            z += h
        V, F, R_ = [], [], []
        q = np.array([(a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)], float)
        fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        for i, (x, y, z_, a, b, c) in enumerate(B):
            v = q * (a, b, c) * (1 + r.normal(0, .012, (8, 3))) + (x, y, z_)
            F += [tuple(j + 8 * i for j in f) for f in fs]
            V.append(v); R_.append(v + i * 1.7)
        n = 44
        for i in range(n):                                                                            # 拱石：放射狀，隔一塊凸一點
            a0, a1 = TAU * i / n + .006, TAU * (i + 1) / n - .006
            ro, yo = (21.2, -1.7) if i % 2 else (20.5, -1.35)
            v = np.array([(rr * math.cos(a), y, ZC + rr * math.sin(a)) for a in (a0, a1) for y in (yo, 1.2) for rr in (17.2, ro)])
            k0 = sum(len(w) for w in V)
            F += [tuple(j + k0 for j in f) for f in fs]
            V.append(v); R_.append(v * .7 + i * 2.3)
        o = G.obj("portal", np.concatenate(V), F, wall, False)
        P.attr(o, "rest", np.concatenate(R_), "FLOAT_VECTOR")
        C.finish(o, .10, None, 2)
        cap = G.obj("coping", np.array([(sx * w, y, zz) for sx, w in ((-1, 44.6), (1, 44.6)) for y in (-1.9, 1.6) for zz in (z, z + 1.3)]), [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], wall, False)
        P.attr(cap, "rest", np.array([v.co for v in cap.data.vertices]), "FLOAT_VECTOR"); C.finish(cap, .12, None, 2)
        # 鑄鐵砲口（往外凸 9 公尺，一圈一圈的箍）
        pr = [(1.0, 17.3), (-1.6, 17.3), (-1.9, 17.0), (-3.4, 16.8), (-3.5, 17.7), (-5.3, 17.7), (-5.4, 16.6), (-7.4, 16.4), (-7.6, 17.3), (-8.4, 17.9), (-9.5, 17.9), (-10.1, 17.3), (-10.2, 15.0), (-9.4, 14.2), (-8., RB)]
        o, _, _ = S.revolve("muzzle", pr, self.iron, self.tube, 192)
        C.finish(o, .08, self.steel, 2)
        sp = []
        for z_, rr, m in ((-4.4, 17.7, 72), (-8.95, 17.9, 72), (-2.6, 16.95, 48), (-6.4, 16.5, 48)):
            sp += [((rr * math.cos(TAU * i / m), rr * math.sin(TAU * i / m), z_), (math.cos(TAU * i / m), math.sin(TAU * i / m), 0)) for i in range(m)]
        sp += [((16.2 * math.cos(TAU * i / 60), 16.2 * math.sin(TAU * i / 60), -10.2), (0, 0, -1)) for i in range(60)]
        C.rivets("mz_bolts", sp, .24, self.steel, self.tube, 6)
        for i in range(16):                                                                            # 加強肋
            a = TAU * (i + .5) / 16
            c, s = math.cos(a), math.sin(a)
            V = [((rr) * c - w * s, (rr) * s + w * c, zz) for w in (-.28, .28) for zz, rr in ((-1.9, 16.8), (-1.9, 20.4), (-7.2, 16.4))]
            b = G.obj("rib", V, [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)], self.iron, False)
            b.parent = self.tube

    def _bore(self, r):
        pr = []
        for i in range(34):                                                                            # 一節一節的內襯
            z0 = -8. + i * 5.2
            pr += [(z0, RB), (z0 + 4.7, RB), (z0 + 4.75, RB - .32), (z0 + 5.15, RB - .32)]
        o, _, _ = S.revolve("bore", pr[::-1], self.iron, self.tube, 128)
        sp = [((RB - .34) * math.cos(TAU * j / 40), (RB - .34) * math.sin(TAU * j / 40), -8 + i * 5.2 + 4.95) for i in range(14) for j in range(40)]
        C.rivets("bore_b", [(p, (-p[0] / RB, -p[1] / RB, 0)) for p in sp], .13, self.steel, self.tube, 6)
        # 砲彈的頭：塞滿整條砲膛
        u = np.linspace(0, 1, 60)
        o, _, _ = S.revolve("shot", [(46 - 17 * (1 - q ** 1.9) + 0, max(.02, 13.0 * q ** .62)) for q in u] + [(70, 13.0)], self.steel, self.tube, 128)
        self.shot = o
        for i in range(12):
            q = G.ball((0, 0, 0), (.32, .32, .42), 12)
            q.data.materials.append(self.glow.m)
            q.location = (0, 2 + i * 4.6, ZC + RB - 1.1)
            if i < 5:
                lamp(tuple(q.location), 900., r=.3)

    # ------------------------------------------------------------ 工地：鷹架、軌道、蒸汽吊車、電線桿、箱桶
    def _works(self, r):
        a, b, w, grp = [], [], [], []

        def add(p, q, th):
            a.append(p); b.append(q); w.append(th)
        for sx in (-1, 1):                                                                             # 兩座鷹架
            for i in range(5):
                for j in range(2):
                    x, y = sx * (22.5 + 4 * i), -3.2 - 3.4 * j
                    for k in range(8 if i < 4 else 5):
                        z = 4.4 * k
                        add((x, y, z), (x, y, z + 4.5), .30)
                        if i < 4 and (k < 5 or i < 3):
                            add((x - .3 * sx, y, z + 4.3), (x + 4.3 * sx, y, z + 4.3), .22)
                            add((x, y - .02, z + (.2 if (i + k) % 2 else 4.2)), (x + 4 * sx, y - .02, z + (4.2 if (i + k) % 2 else .2)), .14)
                        if j == 0:
                            add((x, y + .4, z + 4.25), (x, y - 3.9, z + 4.25), .20)
            for i in range(4):                                                                         # 走道板
                for k in range(1, 7 if i < 3 else 5):
                    for m in range(6):
                        add((sx * (22.4 + 4 * i), -3.5 - .52 * m, 4.4 * k + .05), (sx * (26.6 + 4 * i) + r.uniform(-.3, .3), -3.5 - .52 * m, 4.4 * k + .05), .24 if m % 2 else .28)
        n0 = len(a)
        self.sc = np.array(a), np.array(b), np.array(w)
        B = S.Bars(); B.a, B.b, B.w = a, b, w
        k = G.Nodes("pc_timber")
        p = k.N.new("ShaderNodeTexCoord").outputs["Object"]
        t = k.noise(p, 1.6, 8, .66, (1, 1, .3))
        k.put(k.b.inputs["Base Color"], k.mix(k.rng(t, .3, .7), (.135, .085, .045), (.33, .22, .125)))
        k.b.inputs["Roughness"].default_value = .85
        k.put(k.b.inputs["Normal"], k.bump(t, .6, .04))
        self.timber = k.m
        self.scaf = B.make("scaffold", k.m)
        v = np.empty(n0 * 24, "f"); self.scaf.data.vertices.foreach_get("co", v)
        self.sv = v.reshape(n0, 8, 3).astype(float)
        self.scn = self.sv.mean(1)
        self.sax = C._unit(r.normal(size=(n0, 3)))
        self.spd = r.uniform(.6, 1.4, n0)
        B = S.Bars()                                                                                   # 不會飛走的：軌道、枕木、吊車臂、電線桿
        R_ = S.Bars()
        for x in (-2.2, 2.2, 30., 33.4):
            R_.add((x, -14, .42), (x, -240, .42), .16)
        for i in range(210):
            y = -14.5 - i * 1.07
            B.add((-3.4, y, .18), (3.4, y, .18), .30); B.add((29, y, .18), (34.4, y, .18), .28)
        for i, y in enumerate((-60, -96, -132, -168, -204)):
            x = -44 - 16 * i
            z = float(K.bil(self.gz, np.interp([x], self.gx, np.arange(len(self.gx))), np.interp([y], self.gy, np.arange(len(self.gy))))[0])
            B.add((x, y, z - .5), (x, y, z + 11), .34); B.add((x - 1.5, y, z + 10.2), (x + 1.5, y, z + 10.2), .20); B.add((x - 1.1, y, z + 9.1), (x + 1.1, y, z + 9.1), .18)
        B.make("sleepers", self.timber); R_.make("rails", self.steel)
        # 點火電線：從砲口一根桿一根桿拉到觀眾那邊
        Pp = [(-19, -5, 30)] + [(-44 - 16 * i, y, 10.2 + float(K.bil(self.gz, np.interp([-44 - 16 * i], self.gx, np.arange(len(self.gx))), np.interp([y], self.gy, np.arange(len(self.gy))))[0])) for i, y in enumerate((-60, -96, -132, -168, -204))]
        for off in (-1.2, 1.2):
            pts = []
            for p0, p1 in zip(Pp, Pp[1:]):
                for q in np.linspace(0, 1, 12, endpoint=False):
                    pts.append((p0[0] + (p1[0] - p0[0]) * q + off, p0[1] + (p1[1] - p0[1]) * q, p0[2] + (p1[2] - p0[2]) * q - 1.9 * math.sin(math.pi * q)))
            A_ = np.array(pts)
            o = G.obj("wire", C.tubev(A_, np.full(len(A_), .05), 6).reshape(-1, 3), C.quads(len(A_), 6), self.iron)
        # 蒸汽吊車
        self.crane = e = P.empty("crane", None, (31.7, -52, .5))
        L = S.Bars()
        tip = np.array((-15., 6., 27.))
        for s in (-1, 1):
            for m in (-1, 1):
                L.add((s * 1.0, 1.2, 3.4 + m * .7), tuple(tip + (s * .25, 0, m * .2)), .20)
        for i in range(15):
            q0, q1 = i / 15, (i + 1) / 15
            f = lambda q, s, m: tuple(np.array((s * 1.0, 1.2, 3.4 + m * .7)) * (1 - q) + (tip + (s * .25, 0, m * .2)) * q)
            for s in (-1, 1):
                L.add(f(q0, s, -1), f(q1, s, 1), .09)
            L.add(f(q0, -1, 1), f(q0, 1, 1), .09)
        L.add((0, 4, 9.), tuple(tip), .10); L.add((0, 4, 9.), (0, 4.6, 2.6), .12)
        for x in (-1.7, 1.7):
            L.add((x, -3.6, 1.2), (x, 4.6, 1.2), .36)
        L.make("jib", self.iron, e)
        def drum(c, ax, r0, L_, mat, m=40):
            u = np.linspace(0, TAU, m, endpoint=False)
            ax = np.array(ax, float); s = C._unit(np.cross(ax, (.3, .5, .81))); q = np.cross(ax, s)
            V = np.concatenate([np.array(c) + ax * h + rr * (np.cos(u)[:, None] * s + np.sin(u)[:, None] * q) for h, rr in ((-L_ / 2, .01), (-L_ / 2, r0), (L_ / 2, r0), (L_ / 2, .01))])
            o = G.obj("drum", V, C.quads(4, m, 0, False), mat); o.parent = e
            o.data.set_sharp_from_angle(angle=.6)
            C.finish(o, .04, None, 2)
            return o
        drum((0, 2.6, 4.2), (0, 0, 1), 1.25, 4.4, self.iron); drum((0, 2.6, 7.3), (0, 0, 1), .34, 2.6, self.iron); drum((0, 2.6, 8.7), (0, 0, 1), .48, .35, self.steel)
        self.winch = drum((0, -1.2, 2.6), (1, 0, 0), .8, 2.3, self.steel)
        for y in (-2.6, 0, 3.4):
            for x in (-1.75, 1.75):
                drum((x, y, .75), (1, 0, 0), .72, .22, self.iron)
        self.stone = G.obj("load", *C.boulders([((0, 0, 0), 1.9)], 3, 24, .3)[:2], stone("pc_load", (.16, .13, .11), (.28, .23, .19)), False)
        P.attr(self.stone, "rest", np.array([v.co for v in self.stone.data.vertices]), "FLOAT_VECTOR")
        self.stone.parent = e
        self.rope = G.obj("rope", np.zeros((12, 3)), C.quads(2, 6, 0, False), self.iron); self.rope.parent = e
        self.tip = tip
        # 箱子、火藥桶、帳篷、燈
        for i in range(46):
            x, y = r.choice([-1, 1]) * r.uniform(9, 26), -r.uniform(16, 90)
            s = r.uniform(.5, 1.0)
            if i % 2:
                u = np.linspace(0, TAU, 24, endpoint=False)
                V = np.concatenate([np.stack([x + rr * s * np.cos(u), y + rr * s * np.sin(u), 0 * u + h * s], 1) for h, rr in ((0, .02), (0, .52), (.7, .66), (1.5, .52), (1.5, .02))])
                G.obj("keg", V, C.quads(5, 24, 0, False), self.timber)
            else:
                c, q = math.cos(i), math.sin(i)
                V = [(x + (a_ * c - b_ * q) * s, y + (a_ * q + b_ * c) * s, h * s) for h in (0, 1.4) for a_, b_ in ((-.8, -.7), (.8, -.7), (.8, .7), (-.8, .7))]
                C.finish(G.obj("crate", V, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], self.timber, False), .05)
        for x, y, h in ((-12, -13, 5), (12, -13, 5), (-20, -44, 5), (20, -44, 5), (-24, -84, 5), (22, -84, 5)):
            B = S.Bars(); B.add((x, y, 0), (x, y, h), .16); B.make("post", self.timber)
            q = G.ball((x, y, h + .3), (.34, .34, .42), 14); q.data.materials.append(self.glow.m)
            lamp((x, y, h + .3), 9000.)
        canvas = G.flat("pc_canvas", (.52, .45, .33), .9)
        for i in range(7):
            x, y, s = 118 + 9 * (i % 4), 22 - 13 * (i // 4) - 2 * (i % 3), 3.2                       # 不能放在砲口前方，火會從它後面穿過去
            V = [(x - s, y - 3.4, 0), (x, y - 3.4, 3.4), (x + s, y - 3.4, 0), (x - s, y + 3.4, 0), (x, y + 3.4, 3.4), (x + s, y + 3.4, 0)]
            zg = self.height(np.array([[v[0]] for v in V], float), np.array([[v[1]] for v in V], float))[:, 0]
            V = [(vx, vy, vz + (g - .5 if vz == 0 else zg.mean())) for (vx, vy, vz), g in zip(V, zg)]      # 四個角各自貼到坡面，不會有一邊浮起來
            G.obj("tent", V, [(0, 1, 4, 3), (1, 2, 5, 4), (0, 2, 1), (3, 4, 5)], canvas, False)
            w_ = G.obj("tentdoor", [(x - .9, y - 3.46, V[0][2] + .4), (x + .9, y - 3.46, V[0][2] + .4), (x, y - 3.46, V[1][2] - .9)], [(0, 1, 2)], self.iron, False)
        self.trees = []
        for i, (x, y, s) in enumerate(((-150, -120, 1.5), (-120, -78, 1.25), (104, -6, 1.5), (168, 34, 1.7), (-96, -168, 1.3), (190, -8, 1.3), (-176, -176, 1.6))):
            z = float(self.height(np.array([[float(x)]]), np.array([[float(y)]]))[0, 0])
            self.trees.append((G.acacia((x, y, z - .1), s * 1.35, 1 + i % 2), math.hypot(x, y), math.atan2(y, x)))

    # ------------------------------------------------------------ 觀眾：站在鏡頭前的小丘上，背對我們
    CAM = np.array((-176., -186., 60.))

    def _crowd(self, r):
        coat = [G.flat("coat%d" % i, c, .85, sheen=.2) for i, c in enumerate(((.022, .020, .024), (.060, .042, .030), (.035, .042, .055)))]
        skin, hat = G.flat("pskin", (.30, .19, .13), .6), G.flat("phat", (.012, .011, .012), .35, coat=.2)
        f = C._unit(np.array((10, -30, 24.)) - self.CAM)
        s = C._unit(np.cross(f, (0, 0, 1)))
        self.men = []
        for i, (d, x) in enumerate(((21, -5.6), (22.5, -4.2), (20, -7.6), (24, 6.6), (22, 8.0), (26, -9.8))):
            p = self.CAM + f * d + s * x
            e = P.empty("man", None)
            b = P.person(coat[i % 3], skin, 0, 20 + i)
            b.parent = e
            u = np.linspace(0, TAU, 28, endpoint=False)                                                # 長大衣下襬＋高禮帽
            fold = lambda k_: 1 + .06 * np.sin(u * 7 + i) * k_
            V = np.concatenate([np.stack([rx * fold(k_) * np.cos(u), ry * fold(k_) * np.sin(u), 0 * u + z], 1) for z, rx, ry, k_ in ((.52, .27, .22, 1.), (.75, .24, .19, .7), (1.02, .185, .145, .2), (1.3, .20, .14, 0), (1.44, .12, .10, 0))])
            P.give(G.obj("coat", V, C.quads(5, 28, 0, False), None), coat[i % 3], e)
            hold = i % 3                                                                              # 袖子接在肩上；三種姿勢：垂手、手遮眼、按住帽子
            for sd in (-1, 1):
                pts = [(sd * .15, 0, 1.41), (sd * .285, .02, 1.16), (sd * .235, .15, .97)]
                if sd > 0 and hold == 1:
                    pts = [(.15, 0, 1.42), (.37, .15, 1.36), (.10, .19, 1.63)]
                if sd > 0 and hold == 2:
                    pts = [(.15, 0, 1.42), (.38, .03, 1.60), (.13, .02, 1.86)]
                P.give(G.flesh(pts, [.095, .072, .052], [.095, .072, .055], 14, 5), coat[i % 3], e)
                P.give(G.ball(pts[2], (.045, .045, .055), 10), skin, e)
            h = P.empty("hat", e, (0, 0, 1.68))
            V = np.concatenate([np.stack([rr * np.cos(u), rr * 1.12 * np.sin(u), 0 * u + z], 1) for z, rr in ((0, .02), (0, .165), (.015, .165), (.02, .095), (.21, .105), (.215, .02))])
            P.give(G.obj("hat", V, C.quads(6, 28, 0, False), None), hat, h)
            e.location = (p[0], p[1], p[2] - 2.95 - .12 * (i % 3))
            e.rotation_euler.z = math.atan2(-p[1] - 20, -p[0]) - math.pi / 2 + r.normal(0, .15)
            h["fly"] = hold != 2                                                                      # 按住帽子的那兩個人帽子沒飛
            self.men.append((e, h, r.random()))
        # 他們站的小丘
        n = 60
        q = np.linspace(-1, 1, n)
        X, Y = np.meshgrid(q * 46, q * 34, indexing="ij")
        c = self.CAM + f * 23
        Z = -.35 * K.vnoise(X, Y, .12, 5, 5) - 26 * nss(np.hypot(X / 46, Y / 34), .12, .92) - 2.95 - .10
        k = bpy.data.materials["pc_land"]
        o = K.grid("knoll", q * 46, q * 34, Z, k)
        o.location = tuple(c)
        for e, _, _ in self.men:                                                                       # 腳踩在小丘表面，不是浮在同一個高度
            q_ = np.array(e.location) - c
            e.location.z = c[2] + float(K.bil(Z, np.array([(q_[0] / 46 + 1) / 2 * (n - 1)]), np.array([(q_[1] / 34 + 1) / 2 * (n - 1)]))[0]) - .04
        g = G.grass(26000, (-20, 20, -13, 13), 5, (.18, .55))
        v = np.empty(len(g.data.vertices) * 3, "f"); g.data.vertices.foreach_get("co", v); v = v.reshape(-1, 3)
        zz = K.bil(Z, (v[:, 0] / 46 + 1) / 2 * (n - 1), (v[:, 1] / 34 + 1) / 2 * (n - 1))
        v[:, 2] += zz; self.gv = v.astype(float); P.setv(g, v)
        g.location = tuple(c)
        self.grass = g
        self.gh = np.tile([0, 0, .6, .6, 1.], len(v) // 5)

    # ------------------------------------------------------------ 開砲：光道、火舌、煙
    M = (1700, 1300, 500)

    def _blast(self, r):
        cols = ((.85, .10, .010), (1., .36, .045), (1., .82, .50))
        self.jets = [BigJet("jet%d" % j, (0, 0, -8.), f, S.fire_mat("pc_fire%d" % j, cols, pw, (.35, 1.02), scale=.13 * q, stretch=(1, 1, .14)), self.tube, 90, 72, j)
                     for j, (f, pw, q) in enumerate(((lambda z: 12.5 + 38 * np.clip(z / 190, 0, 1) ** .8 * (1 - .55 * np.clip(z / 190, 0, 1) ** 3), 3.0, 1.), (lambda z: 8.5 + 12 * np.clip(z / 120, 0, 1) * (1 - .8 * np.clip(z / 120, 0, 1) ** 2), 5.5, 1.6)))]
        o = G.obj("beam", np.array([(x, 0, z) for x in (-1, 1) for z in (0, 1)], float), [(0, 1, 3, 2)], None, False)
        P.attr(o, "bx", np.array([-1., -1, 1, 1]))
        k = G.Nodes("pc_beam")
        self.bp = k.N.new("ShaderNodeValue")
        x = k.math("ABSOLUTE", k.attr("bx"))
        N.emit(k, (1., .93, .80), 9., k.math("MULTIPLY", k.math("POWER", k.math("SUBTRACT", 1., x), 1.6), self.bp.outputs[0], True))
        o.data.materials.append(k.m); o.visible_shadow = False
        self.beam = o
        k = self.k = np.repeat(np.arange(3), self.M)
        n = len(k)
        u = np.concatenate([(np.arange(c) + r.random(c)) / c for c in self.M])
        self.b = np.choose(k, [.42 + 1.9 * u ** 1.3, .05 + 1.6 * u, .3 + 3.4 * u])
        self.q, self.y, self.z, self.v = r.uniform(0, TAU, n), r.normal(0, 1, n), r.random(n), r.random(n)
        self.s = np.clip(r.lognormal(0, .42, n), .4, 2.3)
        self.B = S.Billow(n, KEY, 11, col=((.030, .026, .036), (.74, .50, .40)), fire=((.72, .070, .004), (1., .36, .042)), planes=(-10., -160.), soot=.92)

    def flow(self, t):
        k, n = self.k, len(self.k)
        age = np.maximum(t - FIRE - self.b, 0.)
        e = 1 - np.exp(-age / 1.25)
        # 0：從砲口往外噴，離開越遠越慢越胖，再往上浮
        L0 = (150 * self.v ** .7) * np.clip(1.25 - .55 * self.b, .12, 1)                              # 煙從火舌的尾端和邊緣長出來（早的在遠處、晚的才靠近砲口），砲口不會冒出一顆火球
        L = L0 + (20 + 75 * self.v) * e
        rad = (5 + .17 * L + 9 * e) * np.sqrt(.25 + .75 * self.z)
        s0 = self.s * (2.4 + 11.5 * e + 1.7 * age)
        x0, y0, z0 = rad * np.cos(self.q), -11 - L, ZC + rad * np.sin(self.q) + (1.5 + 3.4 * self.z) * age
        # 1：震波掃過地面揚起的塵，一圈往外跑
        e1 = 1 - np.exp(-age / 1.6)
        a = -math.pi / 2 + (self.q - math.pi) * .78
        R1 = 16 + (46 + 150 * self.v) * e1
        s1 = self.s * (1.6 + 5.8 * e1)
        x1, y1 = R1 * np.cos(a), -16 + R1 * np.sin(a) * .95
        z1 = s1 * 1.0 + self.z * 9 * e1
        # 2：砲口慢慢往上冒的煙
        s2 = self.s * (3.5 + 3.6 * age ** .8)
        x2, y2, z2 = 7 * self.y + 1.4 * age, -14 - 9 * self.z - 2 * age, ZC + 6 + 9.5 * age ** .85 + 4 * self.v
        p = np.stack([np.choose(k, q) for q in ((x0, x1, x2), (y0, y1, y2), (z0, z1, z2))], -1)
        s = np.choose(k, [s0, s1, s2])
        p[:, 2] = np.maximum(p[:, 2], np.where(p[:, 1] < 1, s * 1.0, 0))
        gi = np.interp(p[:, 0], self.gx, np.arange(len(self.gx))), np.interp(p[:, 1], self.gy, np.arange(len(self.gy)))
        p[:, 2] = np.maximum(p[:, 2], np.where(p[:, 1] < 1, K.bil(self.gz, *gi) + .85 * s, -1e3))        # 塵貼著真的坡面走，不然軟片插進地裡會被切出直邊
        life = np.choose(k, [6.2, 4.6, 8.])
        al = np.choose(k, [.90, .55, .72]) * nss(age, 0, np.choose(k, [.55, .12, .2])) * (1 - nss(age, life * .5, life)) * (t - FIRE > self.b)
        h = np.choose(k, [1.05 * np.exp(-age / .62), .30 * np.exp(-age / .40), .22 * np.exp(-age / .6)]) * (.45 + .7 * self.v)
        d = np.zeros(n)
        if (al > .01).sum() > 20:
            d = self.B.shade(p, s, al, 9., 7, .55)
        h = np.clip(h * (1 - .45 * d), 0, 1)
        d = np.maximum(d, np.clip(3.4 * h, 0, 1))                                                       # 有餘溫的煙先變黑，不然灰白加紅光會變粉紅
        return dict(p=p, s=s * 1.42, a=al, h=h, d=d)

    def update(self, t):
        u = t - FIRE
        hit = u >= 0
        fl = (math.exp(-u / .10) + .55 * math.exp(-u / .75) + .10 * math.exp(-u / 2.4)) if hit else 0.
        pre = float(ss(t, FIRE - .55, FIRE)) ** 3 * (0 if hit else 1)                                    # 點火到出膛：砲膛深處先亮
        fk = 1 + .16 * math.sin(41 * t) * math.sin(17 * t + 1)
        self.lamp.data.energy = 2.7e6 * fl * fk
        self.flash.data.energy = 7.5 * fl * fk
        self.inner.data.energy = 2.2e6 * pre + 1.2e6 * fl
        self.rim.data.energy = 5.5e4 * fl * fk + 1.2e4 * pre
        self.shot.scale = (.001,) * 3 if hit else (1, 1, 1)
        Lj = 190 * (1 - math.exp(-max(u, 0) / .16)) * (1 - .55 * float(ss(u, .35, 1.6)))
        pw = float(ss(u, 0, .04) * (1 - ss(u, .7, 1.7))) if hit else 0.
        self.jets[0].update(t, max(Lj, .1), pw); self.jets[1].update(t + 3, max(Lj * .62, .1), pw)
        cam = bpy.context.scene.camera
        eye = np.array(cam.location) if cam else self.CAM
        A_, B_ = np.array((0, -6., ZC)), np.array((0, -9000., ZC + 60.))                                # 砲彈太快：只剩一道光
        w = 1.0 + 5.5 * math.exp(-max(u, 0) / .06)
        d = B_ - A_
        s0, s1 = C._unit(np.cross(d, eye - A_)) * w, C._unit(np.cross(d, eye - B_)) * w * 14
        P.setv(self.beam, np.stack([A_ - s0, B_ - s1, A_ + s0, B_ + s1]))
        self.bp.outputs[0].default_value = math.exp(-u / .16) if hit else 0.
        self.B.gain.default_value = .62 + .55 * fl
        self.B.update(t, self.flow(t), -70.)
        # 鷹架被震波吹散
        a = np.maximum(u - np.linalg.norm(self.scn - (0, -9, ZC), axis=1) / 150. - .04, 0) if hit else np.zeros(len(self.scn))
        out = C._unit(self.scn - (0, 14, ZC - 9))
        mv = out * (30 * self.spd * (1 - np.exp(-a / 1.1)))[:, None] * 1.5
        z = self.scn[:, 2] + mv[:, 2] - 4.9 * a ** 2
        ok = z > .4
        mv[:, 2] = np.where(ok, mv[:, 2] - 4.9 * a ** 2, .3 - self.scn[:, 2])
        th = self.spd * 5.2 * np.minimum(a, 2.6 / self.spd * .8)
        rel = self.sv - self.scn[:, None]
        ax = self.sax[:, None]
        c, s = np.cos(th)[:, None, None], np.sin(th)[:, None, None]
        rel = rel * c + np.cross(np.broadcast_to(ax, rel.shape), rel) * s + ax * (rel * ax).sum(-1, keepdims=True) * (1 - c)
        P.setv(self.scaf, (rel + self.scn[:, None] + mv[:, None]).reshape(-1, 3))
        # 吊車：開砲前還在吊石頭，之後被推得直晃
        sw = .055 * math.sin(1.7 * t) + (.55 * math.exp(-u / 1.8) * math.sin(3.0 * u) if hit else 0)
        L = 12.5 - 1.1 * t if not hit else 12.5 - 1.1 * FIRE
        tp = self.tip
        q = tp + np.array((L * math.sin(sw) * .8, -L * abs(math.sin(sw)) * .5 * (1 if hit else .2), -L * math.cos(sw)))
        self.stone.location, self.stone.rotation_euler.z = tuple(q), .3 * math.sin(.5 * t)
        an = np.arange(6) * TAU / 6
        P.setv(self.rope, np.concatenate([e_ + np.stack([.07 * np.cos(an), .07 * np.sin(an), 0 * an], 1) for e_ in (tp, q + (0, 0, 1.6))]))
        self.crane.rotation_euler = (.018 * math.exp(-max(u, 0) / .9) * math.sin(9 * u) * hit, 0, .10 + .035 * t * (not hit) + .035 * FIRE * hit)
        for e, d_, an in self.trees:
            a_ = u - d_ / 170.
            k_ = (.42 * math.exp(-a_ / 1.5) * math.cos(4.2 * a_) * float(ss(a_, 0, .18))) if a_ > 0 else .012 * math.sin(1.3 * t + d_)
            e.rotation_euler.x, e.rotation_euler.y = -k_ * math.sin(an), k_ * math.cos(an)
        a_ = u - 262 / 170.                                                                                # 震波到觀眾：帽子飛、草倒、人往後仰
        for e, h, p_ in self.men:
            q = max(a_ - .05 * p_, 0)
            hitk = float(ss(q, 0, .16))
            lean = .78 * hitk * math.exp(-q / .55) - .34 * float(ss(q, .35, 1.0)) * (1 - float(ss(q, 2.6, 4.2)))    # 先被推得往後仰，再彎腰頂住風，最後站直
            duck = float(ss(q, .12, .65)) * (1 - float(ss(q, 2.6, 4.2)))
            if "z0" not in e:
                e["z0"], e["x0"], e["y0"] = e.location.z, e.location.x, e.location.y
            back = (.75 + .35 * p_) * float(ss(q, 0, .7))                                                    # 退一步
            e.location = (e["x0"] - .69 * back, e["y0"] - .72 * back, e["z0"] - .02 * back)
            e.scale = (1 + .06 * duck, 1 + .10 * duck, 1 - .17 * duck)                                      # 膝蓋彎下去（長大衣蓋住腿，縮短看起來就是蹲）
            e.rotation_euler.x = -lean + .012 * math.sin(1.1 * t + 9 * p_)
            f = q if h.get("fly") else 0.
            h.location = (2.4 * f * (p_ - .3), -1.6 * f, 1.68 + 2.6 * f - 1.7 * f * f)
            h.rotation_euler = (3.6 * f, 1.3 * f, 0)
        w_ = (.95 * math.exp(-max(a_, 0) / 1.3) * float(ss(a_, 0, .15))) if a_ > 0 else 0.
        gv = self.gv.copy()
        x = self.gh ** 1.6 * (w_ * .42 * (1 + .3 * np.sin(gv[:, 0] * 3 + 26 * t)) + .035 * np.sin(1.6 * t + gv[:, 0] * .8 + gv[:, 1] * .5))
        gv[:, 0] -= x * .69; gv[:, 1] -= x * .62; gv[:, 2] -= x * .25
        P.setv(self.grass, gv)

    def check(self):
        for t in (3.9, 4.05, 4.6, 6., 8.5):
            f = self.flow(t)
            on = f["a"] > .02
            print("TRIS CHECK t=%.2f 煙 %d 片 最高 %.0f m；鷹架 %d 根" % (t, on.sum(), f["p"][on][:, 2].max() if on.any() else 0, len(self.scn)))


def scene():
    K.sky([(0., (.085, .060, .070)), (.495, (.30, .150, .110)), (.505, (.86, .36, .15)), (.545, (.56, .26, .20)), (.62, (.20, .150, .235)), (.80, (.040, .050, .115)), (1., (.014, .019, .050))], .62) if False else None
    w = bpy.data.worlds.new("dusk")
    bpy.context.scene.world, w.use_nodes = w, True
    k = G.Nodes.__new__(G.Nodes)
    k.N, k.L, k.m = w.node_tree.nodes, w.node_tree.links, w
    bg = next(n for n in k.N if n.type == "BACKGROUND")
    tc = k.N.new("ShaderNodeTexCoord").outputs["Generated"]
    sp = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(tc, sp.inputs[0])
    z = sp.outputs[2]
    d = k.N.new("ShaderNodeVectorMath"); d.operation = "DOT_PRODUCT"
    k.L.new(tc, d.inputs[0]); d.inputs[1].default_value = tuple(C._unit(np.array((-.85, .50, .02))))
    west = k.rng(d.outputs["Value"], -.6, 1.)
    lo = k.mix(west, (.215, .150, .205), (.98, .40, .150))
    mid = k.mix(west, (.115, .105, .200), (.42, .215, .235))
    c = k.mix(k.rng(z, .0, .17), lo, mid)
    c = k.mix(k.rng(z, .10, .60), c, (.018, .030, .085))
    cl = k.noise(tc, 3.2, 9, .60, (1., 1., 6.5))                                                       # 晚霞的長條雲
    c = k.mix(k.math("MULTIPLY", k.math("MULTIPLY", k.rng(cl, .50, .68), k.rng(z, .02, .10)), k.rng(z, .55, .25, 0., .75)), c, k.mix(west, (.17, .125, .185), (.95, .36, .19)))
    vo = k.N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 130; k.L.new(tc, vo.inputs["Vector"])
    st = k.math("MULTIPLY", k.rng(vo.outputs["Distance"], .06, .015), k.rng(z, .16, .45, 0, .9))
    k.L.new(k.mix(st, c, (.9, .93, 1.)), bg.inputs[0])
    bg.inputs[1].default_value = .95
    K.sunlamp(tuple(KEY), (1., .50, .28), 3.4, .03).data.shadow_maximum_resolution = .15
    K.sunlamp((.55, -.35, .75), (.36, .46, .95), .60, .5, False)


def view(t):
    """慢慢往前靠；開砲前一秒停住，之後一動也不動（地球也沒動）。"""
    c = PolarCannon.CAM
    u = ss(t, -2., FIRE - .9)
    p = c + np.array((-7., -8., 2.2)) * (1 - u)
    a_ = t - FIRE - 262 / 170.                                                                         # 震波掃過鏡頭：抖一下就停
    k_ = 1.1 * math.exp(-a_ / .35) * float(ss(a_, 0, .05)) if a_ > 0 else 0.
    return tuple(p), (34. + k_ * math.sin(43 * a_), -34., 43. + k_ * math.sin(57 * a_ + 1)), 32


VIEW = [(2.2, view), (3.3, ((-31, -58, 9.5), (0, 0, 17.5), 27)), (4.45, view), (6.6, view)]


def demo(out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T = time.time()
    a = PolarCannon()
    print("TRIS build %.1fs" % (time.time() - T))
    if "check" in mode:
        a.check()
    if not any(m in mode for m in ("still", "motion")):
        a.update(5.)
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
                shot((.4, 2.4, 3.8, 4.03, 4.2, 4.7, 5.7, 6.5, 8.6)[i], view, f"m{i}.png", 50, 16)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    demo(os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
