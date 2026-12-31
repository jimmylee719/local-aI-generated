"""太陽（長片「能量」第 10 位，THE SUN, ONE SECOND）。半徑 100 單位（1 單位＝6,957 公里），球心在原點。
    import craft_sun as S; a = S.Sun(); a.update(t)      # t＝影片秒；ERUPT 開始一次爆發
試片：blender -b --factory-startup -noaudio -P craft_sun.py -- Sun 輸出資料夾 [check|still|motion] [寬]
表面：4D 雜訊（第四維＝時間）一直翻滾，大小三層對流胞；黑子有本影和半影，旁邊是亮的譜斑；邊緣變暗。
邊緣：上萬根針狀體（真的幾何）。磁力線圈：每個活動區一把弧線，電漿沿線流；爆發時整把往外長、斷開飛走。
地球照真的比例放在旁邊（半徑 .916），大小看得出來。"""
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
import craft_people as P  # noqa: E402

TAU, V3, ss, nss = C.TAU, Vector, G.ss, G.nss
R, ERUPT = 100., 2.6
# 活動區：經度, 緯度, 大小, 走向；經度 -90＝正對鏡頭
SPOTS = [(-62, 17, 11., .25), (-118, -14, 8.5, -.3), (-88, 24, 6., .1), (-30, -19, 9., .35), (-152, 12, 9., -.2), (-100, -27, 5., .2), (-8, 14, 9., .3), (-172, -20, 8., 0.)]


def n4(k, vec, w, scale, detail=6, rough=.6, dist=0.):
    n = k.N.new("ShaderNodeTexNoise")
    n.noise_dimensions = "4D"
    for a, b in (("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", dist)):
        n.inputs[a].default_value = b
    k.L.new(vec, n.inputs["Vector"]); k.put(n.inputs["W"], w)
    return n


class Sun:
    near, clip, speed = .3, 6000., 0.
    t0, dt, tstill = 0., 1., 4.2

    def __init__(self):
        self.clock = []
        r = np.random.default_rng(6)
        self.sp = [(N.geo(np.array(float(a)), np.array(float(b))), s / R, q) for a, b, s, q in SPOTS]
        self._surface(); self._spicules(r); self._loops(r); self._corona(); self._earth()

    def _t(self, k, rate=1.):
        v = k.N.new("ShaderNodeValue")
        self.clock.append((v.outputs[0], rate))
        return v.outputs[0]

    @staticmethod
    def _facing(k):
        lw = k.N.new("ShaderNodeLayerWeight")
        lw.inputs[0].default_value = .5
        return k.math("SUBTRACT", 1., lw.outputs["Facing"])

    # ------------------------------------------------------------ 表面
    def _surface(self):
        self.o = o = N.ball("sun", R, 420)
        k = G.Nodes("s_surface")
        p = k.attr("geo", "Vector")
        w1, w2, w3 = self._t(k, .10), self._t(k, .30), self._t(k, .75)
        flow = n4(k, p, w1, 7., 3, .6)
        m = k.N.new("ShaderNodeVectorMath")
        m.operation = "MULTIPLY_ADD"
        k.L.new(flow.outputs["Color"], m.inputs[0]); m.inputs[1].default_value = (.055,) * 3; k.L.new(p, m.inputs[2])
        q = m.outputs[0]
        big, mid = n4(k, q, w1, 9., 5, .62, .5).outputs["Fac"], n4(k, q, w2, 42., 5, .66, .8).outputs["Fac"]

        def cells(scale, w):
            v = k.N.new("ShaderNodeTexVoronoi")
            v.voronoi_dimensions, v.feature = "4D", "F1"                                        # SMOOTH_F1 的 4D 要查 625 格（F1 只要 81），近景一格 17 → 幾秒，看不出差別
            v.inputs["Scale"].default_value = scale
            k.L.new(q, v.inputs["Vector"]); k.put(v.inputs["W"], w)
            return v.outputs["Distance"]
        gr, gf = cells(105., w2), cells(290., w3)
        heat = k.math("ADD", k.math("ADD", k.math("MULTIPLY", k.rng(gr, .62, .12), .38), k.math("MULTIPLY", k.rng(gf, .62, .14), .20)), k.math("ADD", k.math("MULTIPLY", big, .62), k.math("MULTIPLY", mid, .42)))
        umb = pen = act = None                                                                       # 黑子
        for d, s, ro in self.sp:
            for f, sg in ((1., 1), (.72, -1)):
                e = C._unit(np.cross([0, 0, 1.], d))
                c = C._unit(d + sg * s * 1.05 * (e * math.cos(ro) + np.cross(d, e) * math.sin(ro)))
                x = k.N.new("ShaderNodeVectorMath")
                x.operation = "DISTANCE"
                k.L.new(p, x.inputs[0]); x.inputs[1].default_value = c
                g = k.math("ADD", k.math("DIVIDE", x.outputs["Value"], s * f), k.math("MULTIPLY", k.math("SUBTRACT", mid, .5), .85))
                a, b, z = k.rng(g, .30, .22), k.rng(g, .60, .46), k.rng(g, 3.2, .7)
                umb = a if umb is None else k.math("MAXIMUM", umb, a)
                pen = b if pen is None else k.math("MAXIMUM", pen, b)
                act = z if act is None else k.math("MAXIMUM", act, z)
        fac = k.math("MULTIPLY", act, k.rng(k.math("ADD", big, k.math("MULTIPLY", mid, .6)), .74, 1.02))
        heat = k.math("ADD", heat, k.math("MULTIPLY", fac, .75))
        heat = k.math("SUBTRACT", k.math("SUBTRACT", heat, k.math("MULTIPLY", pen, .38)), k.math("MULTIPLY", umb, .50))
        rp = k.N.new("ShaderNodeValToRGB")
        el = rp.color_ramp.elements
        el[0].position, el[0].color = .08, (.030, .0035, .0006, 1)
        el[1].position, el[1].color = 1., (1., .86, .52, 1)
        for x, c in ((.34, (.36, .042, .004)), (.52, (.86, .165, .012)), (.72, (1., .40, .045)), (.88, (1., .64, .17))):
            el.new(x).color = (*c, 1)
        k.L.new(k.math("MULTIPLY", heat, .84), rp.inputs[0])
        cs = self._facing(k)
        limb = k.math("ADD", .34, k.math("MULTIPLY", k.math("POWER", cs, .62), .72))
        rimhot = k.math("MULTIPLY", k.math("POWER", k.math("SUBTRACT", 1., cs), 7.), .75)
        em = k.N.new("ShaderNodeEmission")
        k.put(em.inputs[0], k.mix(k.rng(cs, .42, .0), rp.outputs[0], k.mix(.5, rp.outputs[0], (1., .20, .015))))
        k.put(em.inputs[1], k.math("MULTIPLY", k.math("ADD", limb, rimhot), k.math("ADD", 1.25, k.math("MULTIPLY", fac, 1.7))))
        k.L.new(em.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
        o.data.materials.append(k.m)

    # ------------------------------------------------------------ 針狀體：太陽邊緣一圈會長會縮的細火舌
    def _spicules(self, r, n=60000):
        z = r.uniform(-1, 1, n)
        a = r.uniform(0, TAU, n)
        D = np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], -1)
        self.sd, self.sl = D, np.clip(r.lognormal(0, .45, n), .3, 3.2) * 1.35
        self.sq, self.sf, self.stl = r.uniform(0, TAU, n), r.uniform(.8, 1.9, n), C._unit(D + r.normal(0, .22, (n, 3)))
        self.sw = r.uniform(.07, .17, n)
        i = np.arange(n) * 3
        self.spo = o = H.Hurricane._mesh("spicules", n * 4, (np.arange(n * 4).reshape(n, 4)))
        P.attr(o, "u", np.tile([0., 0., 1., 1.], n))
        k = G.Nodes("s_spic")
        u = k.attr("u")
        N.emit(k, k.mix(u, (1., .36, .04), (1., .10, .008)), 1.5, k.math("MULTIPLY", k.math("POWER", k.math("SUBTRACT", 1., u), 1.3), .55))
        o.data.materials.append(k.m)

    # ------------------------------------------------------------ 磁力線圈
    def _loops(self, r):
        self.lp, m, seg = [], 44, 0
        A, B_, HT, TW, W, PH, V_, G_ = [], [], [], [], [], [], [], []
        for gi, (d, s, ro) in enumerate(self.sp):
            e = C._unit(np.cross([0, 0, 1.], d))
            n_ = np.cross(d, e)
            ax, sd = e * math.cos(ro) + n_ * math.sin(ro), -e * math.sin(ro) + n_ * math.cos(ro)
            for j in range(300):
                f = r.random() ** .75
                off = r.uniform(-1.25, 1.25) * s                                             # 沿中線一把一把排開（拱廊），不是一團毛線
                wide = s * (.38 + 1.25 * f * (1 - .45 * (off / s / 1.25) ** 2))
                A.append(C._unit(d + ax * wide + sd * (off + r.normal(0, .05 * s)))); B_.append(C._unit(d - ax * wide * r.uniform(.92, 1.06) + sd * (off * 1.15 + r.normal(0, .05 * s))))
                HT.append(wide * R * r.uniform(.60, 1.15)); TW.append(sd * (off / s * .42 + r.normal(0, .07)) * s * R + ax * r.normal(0, .06) * s * R)
                W.append(r.uniform(.014, .040)); PH.append(r.random()); V_.append(r.uniform(.12, .34)); G_.append(gi)
        self.L = [np.array(x) for x in (A, B_, HT, TW, W, PH, V_, G_)]
        n = len(A)
        self.lm = m
        q = (np.arange(n)[:, None] * m * 2 + np.arange(m - 1)[None] * 2).ravel()
        self.lo = o = H.Hurricane._mesh("loops", n * m * 2, np.stack([q, q + 1, q + 3, q + 2], -1))
        P.attr(o, "edge", np.tile([-1., 1.], n * m))
        k = G.Nodes("s_loop")
        g, e = k.attr("glow"), k.attr("edge")
        soft = k.math("SUBTRACT", 1., k.math("MULTIPLY", e, e))
        N.emit(k, k.mix(k.rng(g, .1, 1.1), (1., .20, .015), (1., .66, .20)), k.math("ADD", .8, k.math("MULTIPLY", g, 1.7)), k.math("MULTIPLY", soft, k.math("MULTIPLY", k.math("ADD", .02, k.math("MULTIPLY", g, .50)), k.attr("thin")), True))
        o.data.materials.append(k.m)
        # 爆發的日珥：三百股絲繞著同一條拱形軸擰成一條繩，整條往外脹
        n, m = self.fn, self.fm = 340, 90
        self.fr, self.fp, self.fs = np.sqrt(r.random(n)), r.uniform(0, TAU, n), r.uniform(.6, 1.5, n)
        self.fc, self.fl = r.uniform(-.05, 1.05, n), r.uniform(.07, .30, n)                               # 爆發前每股只有一小段：一叢叢懸著的絲，不是一條皮帶
        q = (np.arange(n)[:, None] * m * 2 + np.arange(m - 1)[None] * 2).ravel()
        self.fi = o = H.Hurricane._mesh("filament", n * m * 2, np.stack([q, q + 1, q + 3, q + 2], -1))
        P.attr(o, "edge", np.tile([-1., 1.], n * m))
        k = G.Nodes("s_fil")
        g, e = k.attr("glow"), k.attr("edge")
        N.emit(k, k.mix(k.rng(g, .15, 1.), (.34, .022, .002), (1., .33, .045)), k.math("ADD", .55, k.math("MULTIPLY", g, 1.5)), k.math("MULTIPLY", k.math("SUBTRACT", 1., k.math("MULTIPLY", e, e)), k.attr("op"), True))
        o.data.materials.append(k.m)

    def _filament(self, t, M, eye):
        d, s, ro = self.sp[0]
        e_ = C._unit(np.cross([0, 0, 1.], d))
        ax, sd = e_ * math.cos(ro) + np.cross(d, e_) * math.sin(ro), -e_ * math.sin(ro) + np.cross(d, e_) * math.cos(ro)
        u = float(ss(t, ERUPT, ERUPT + 7.5))
        x = np.linspace(0, 1, self.fm)
        up = np.sin(math.pi * x)
        h = R * (.050 + .006 * math.sin(1.7 * t) + 0.80 * u ** 1.5)
        lean = R * .30 * u ** 1.5
        A = d * R * .992 + (ax * R * s * 1.25)[None] * (np.cos(math.pi * x) * (1 + 1.9 * u * up ** 1.4))[:, None] + d[None] * (h * up ** .72)[:, None] + sd[None] * (lean * up ** 1.5)[:, None]
        T = C._unit(np.gradient(A, axis=0))
        N1 = C._unit(np.cross(T, C._unit(np.cross(T, sd)))); N2 = np.cross(T, N1)
        rad = R * (.002 + (.0065 + .013 * (1 - u) ** 3 + .125 * u) * up ** .8 * (1 + .45 * (1 - u) * np.sin(19 * x + .3 * t) * np.sin(8.3 * x + 1.1)))
        ph = self.fp[:, None] + TAU * (1.7 - .5 * u) * x[None] + .5 * t * self.fs[:, None] * .4
        wob = 1 + .28 * np.sin(9 * x[None] + 3 * self.fp[:, None] + .8 * t)
        q = self.fr[:, None] * rad[None] * wob
        X = A[None] + (q * np.cos(ph))[..., None] * N1[None] + (q * np.sin(ph))[..., None] * N2[None]
        X = X @ M.T
        tn = np.gradient(X, axis=1)
        w = (.10 + .42 * u * up[None]) * self.fs[:, None]
        z = C._unit(np.cross(tn, eye - X)) * w[..., None]
        P.setv(self.fi, np.stack([X - z, X + z], 2).reshape(-1, 3))
        kn = .5 + .5 * np.sin(23 * x[None] * self.fs[:, None] + 5 * self.fp[:, None] - 1.6 * t) * np.sin(7 * x[None] + 2 * self.fp[:, None] + .7 * t)
        seg_ = np.exp(-((x[None] - self.fc[:, None] - .02 * np.sin(.6 * t + self.fp[:, None])) / self.fl[:, None]) ** 4)
        P.attr(self.fi, "glow", np.repeat(np.clip(kn * (.40 + .42 * float(ss(u, 0, .10)) * (1 - .25 * float(ss(u, .2, .9)))) + .16 * math.exp(-((t - ERUPT - .8) / .9) ** 2), 0, 1.2), 2, 1).ravel())
        P.attr(self.fi, "op", np.repeat(np.clip((.20 + .50 * kn) * (1 - .40 * u) * (seg_ + (1 - seg_) * float(ss(u, 0, .16)) * .9), 0, 1), 2, 1).ravel())
        self.fi.data.update()

    # ------------------------------------------------------------ 日冕：太陽後面一大片面向鏡頭的放射光
    def _corona(self):
        g = np.linspace(-1, 1, 60)
        X, Y = np.meshgrid(g, g, indexing="ij")
        q = np.arange(3600).reshape(60, 60)[:-1, :-1]
        self.co = o = H.Hurricane._mesh("corona", 3600, (F_ := np.stack([q, q + 60, q + 61, q + 1], -1).reshape(-1, 4))[np.hypot(X, Y).ravel()[F_].max(1) * 4.2 > .93])    # 太陽擋住的中間那塊不要：看不到卻佔每格八成時間
        P.setv(o, np.stack([X, Y, 0 * X], -1).reshape(-1, 3) * 420)
        P.attr(o, "xy", np.stack([X, Y, 0 * X], -1).reshape(-1, 3) * 4.2, "FLOAT_VECTOR")
        k = G.Nodes("s_corona")
        p = k.attr("xy", "Vector")
        ln, nm = k.N.new("ShaderNodeVectorMath"), k.N.new("ShaderNodeVectorMath")
        ln.operation, nm.operation = "LENGTH", "NORMALIZE"
        k.L.new(p, ln.inputs[0]); k.L.new(p, nm.inputs[0])
        r = ln.outputs["Value"]
        cb = k.N.new("ShaderNodeVectorMath")                                                       # 方向＋一點半徑 → 往外拉長的絲
        cb.operation = "MULTIPLY_ADD"
        k.L.new(p, cb.inputs[0]); cb.inputs[1].default_value = (.10,) * 3; k.L.new(nm.outputs[0], cb.inputs[2])
        t = self._t(k, .10)
        big, fil = n4(k, cb.outputs[0], t, 1.5, 3, .5, .3).outputs["Fac"], n4(k, cb.outputs[0], t, 9., 8, .68, .5).outputs["Fac"]
        x = k.math("MAXIMUM", k.math("SUBTRACT", r, .985), 0.)
        fall = k.math("ADD", k.math("MULTIPLY", k.math("POWER", 2.71828, k.math("MULTIPLY", x, -11.)), .62), k.math("MULTIPLY", k.math("POWER", 2.71828, k.math("MULTIPLY", x, -1.9)), k.math("MULTIPLY", k.rng(big, .34, .72), k.math("ADD", .08, k.math("MULTIPLY", k.rng(fil, .32, .72), .42)))))
        al = k.math("MULTIPLY", fall, k.rng(r, 4.1, 2.2), True)
        N.emit(k, k.mix(k.rng(x, 0., .55), (1., .30, .035), (1., .62, .36)), 1.15, al)
        o.data.materials.append(k.m)

    def _earth(self):
        self.ea = N.ball("earth_dot", .916, 48)
        k = G.Nodes("s_earth")
        p = k.attr("geo", "Vector")
        l_, c = k.rng(k.noise(p, 1.7, 10, .6), .50, .54), k.rng(k.noise(p, 3.2, 10, .66, (1, 1, 1.8)), .50, .64)
        k.put(k.b.inputs["Base Color"], k.mix(c, k.mix(l_, (.008, .045, .17), (.10, .13, .05)), (.9, .92, .95)))
        self.ea.data.materials.append(k.m)

    def update(self, t):
        for s, r in self.clock:
            s.default_value = 4 + r * t
        rot = .012 * (t - self.tstill)
        M = np.array([[math.cos(rot), -math.sin(rot), 0], [math.sin(rot), math.cos(rot), 0], [0, 0, 1]])
        self.o.rotation_euler.z = rot
        cam = bpy.context.scene.camera
        eye = np.array(cam.location) if cam else np.array((0, -400., 60))
        # 針狀體
        u = .5 + .5 * np.sin(self.sf * t + self.sq)
        L = self.sl * (.35 + .65 * u) * .55
        B = self.sd @ M.T * R * .9985
        T = B + (self.stl @ M.T) * L[:, None]
        s = C._unit(np.cross(self.stl @ M.T, eye - B)) * self.sw[:, None]
        P.setv(self.spo, np.stack([B - s, B + s, T + s * .25, T - s * .25], 1).reshape(-1, 3))
        # 磁力線圈：半橢圓；電漿沿線流；第 0 個活動區在 ERUPT 之後往外長、上端斷開
        A, B_, HT, TW, W, PH, V_, GI = self.L
        x = np.linspace(0, 1, self.lm)
        er = np.where(GI == 0, float(ss(t, ERUPT, ERUPT + 6.5)), 0.) * np.clip((HT / HT[GI == 0].max() - .30) / .5, 0, 1)
        h = HT * (1 + 1.5 * er ** 1.5) * (1 + .035 * np.sin(1.3 * t + PH * TAU))
        c = np.cos(math.pi * x)
        up = np.sin(math.pi * x) ** .85
        mid = C._unit(A + B_)
        ch = (A - B_) * .5 * R
        base = (A + B_) * .5 * R
        sway = TW * (1 + .25 * np.sin(.9 * t + 7 * PH))[:, None]
        X = base[:, None] + ch[:, None] * c[None, :, None] * (1 + 1.4 * er[:, None, None] * up[None, :, None] ** 2) + mid[:, None] * (h[:, None] * up[None])[..., None] + sway[:, None] * (up ** 2)[None, :, None]
        X = X + (mid * (R - np.linalg.norm(base, axis=1))[:, None])[:, None] * .98
        X = X @ M.T
        tn = np.gradient(X, axis=1)
        sd = C._unit(np.cross(tn, eye - X))
        wd = (W[:, None] * (1 + .8 * up[None]) * (1 + 1. * er[:, None] * up[None]))[..., None]
        P.setv(self.lo, np.stack([X - sd * wd, X + sd * wd], 2).reshape(-1, 3))
        f = (x[None] * 1.7 - V_[:, None] * t + PH[:, None] * 5) % 1
        gl = .24 + .80 * np.exp(-((f - .5) / .17) ** 2) * (.4 + .6 * PH[:, None]) + .35 * (1 - up[None]) ** 2
        gl = gl * (1 - .72 * er[:, None]) + .40 * (er > 0)[:, None] * math.exp(-((t - ERUPT - .9) / 1.) ** 2) * (1 - up[None] * .5)
        P.attr(self.lo, "glow", np.repeat(gl, 2, 1).ravel())
        P.attr(self.lo, "thin", np.repeat((1 - .22 * up[None] ** 2) * (.30 + .60 * PH[:, None]), 2, 1).ravel())    # 根部密而亮、頂端淡掉，邊緣才不會像刷子
        self.lo.data.update()
        self._filament(t, M, eye)
        d = C._unit(-eye)
        self.co.location = tuple(d * 30)
        self.co.rotation_euler = V3((-d).tolist()).to_track_quat("Z", "Y").to_euler()
        # 地球擺在鏡頭右前方（真的大小，位置是示意）
        self.ea.location = (30 + .8 * t, -150, -18)
        self.ea.scale = (float(np.linalg.norm(np.array(self.ea.location) - eye) / np.linalg.norm(eye)),) * 3        # 離鏡頭比太陽近，照距離縮小：畫面上的比例才真的是 1:109
        self.ea.rotation_euler = (.4, 0, .3 * t)

    def check(self):
        self.update(1.)
        a = np.empty(len(self.lo.data.vertices) * 3, "f"); self.lo.data.vertices.foreach_get("co", a)
        r = np.linalg.norm(a.reshape(-1, 3), axis=1)
        print("TRIS CHECK 線圈離太陽中心 %.1f–%.1f" % (r.min(), r.max()))


def close(t):
    """從活動區上方低空滑過去，爆發時往後拉。"""
    u, v = ss(t, 0, 4.2), ss(t, 3.0, 9.6)
    a = math.radians(-52 - 12 * u - 6 * v)
    d = 172 - 18 * u + 240 * v
    return (d * math.cos(a), d * math.sin(a), 22 + 8 * u + 30 * v), (44 - 20 * v, -52 + 26 * v, 24 + 6 * v), 34


VIEW = [(4.2, ((40, -385, 70), (18, 0, 4), 42)), (2.4, close), (5.6, ((118, -118, 46), (62, -48, 34), 34)), (8.2, close)]


def demo(out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T = time.time()
    a = Sun()
    print("TRIS build %.1fs" % (time.time() - T))
    if "check" in mode:
        a.check()
    if not any(m in mode for m in ("still", "motion")):
        return
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera, cam.data.clip_start, cam.data.clip_end = cam, a.near, a.clip
    N.scene((-.5, .8, .25))
    sc.render.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    ev.use_raytracing = False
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
        a.update(t)
        q = time.time()
        sc.render.resolution_percentage, ev.taa_render_samples = pc, sa
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
        print("TRIS %s 算圖 %.1fs" % (name, time.time() - q))
    for m in mode.split("+"):
        if m.startswith("still"):
            for i, (t, v) in enumerate(VIEW):
                if len(m) == 5 or str(i) in m[5:]:
                    shot(t, v, f"s{i}.png", 100, 32)
        if m == "motion":
            for i in range(9):
                shot(.3 + i * 1.1, close, f"m{i}.png", 50, 16)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    demo(os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
