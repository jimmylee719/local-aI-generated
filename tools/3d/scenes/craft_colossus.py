"""「巨人有多高」：羅德島太陽神銅像，70 肘＝約 33 m（2026-12-28）。
    import craft_colossus as H; a = H.Colossus(); a.update(t)      # 臉朝 +Y、地面 z=0、公尺；a.quake＝地震開始的秒數
試片：blender -b --factory-startup -noaudio -P craft_colossus.py -- Colossus 輸出資料夾 [check|still|motion] [寬]

沒有人知道它真正的樣子。照史料能確定的做：站著的太陽神（光芒冠，羅德島錢幣上的頭像）、白大理石座、青銅皮包鐵架和石塊（拜占庭的菲隆）、
在膝蓋折斷倒在地上（斯特拉波）。不做「跨在港口上」——那是中世紀的想像。
動作：地震 → 膝蓋裂開冒塵 → 上半身照重力往側後方倒下（θ'' = 1.5 g/L sinθ）→ 落地彈一下、塵土。
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_liberty as S  # noqa: E402
import craft_micro as M  # noqa: E402
import craft_people as P  # noqa: E402

TAU, V3, ss, nss, flesh, obj, ball = C.TAU, Vector, G.ss, G.nss, G.flesh, G.obj, G.ball
H0 = 33.
S_ = H0 / 1.955 * 33 / 32.21                                                          # 1.955＝光芒冠尖端（人的座標）
BASE = 6.2


def bronze(seams=True):
    k = G.Nodes("m_bronze" if seams else "m_bronze_head")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    big, run, fine = k.noise(oc, 3.5, 6, .6), k.noise(oc, 13, 7, .66, (1, 1, .10)), k.noise(oc, 80, 5, .6)
    c = k.mix(k.rng(big, .3, .7), (.52, .270, .085), (.72, .420, .150))
    c = k.mix(k.rng(run, .52, .74, 0, .70), c, (.120, .062, .028))
    c = k.mix(k.math("MULTIPLY", k.attr("crease"), .8), c, (.055, .040, .024))
    c = k.mix(k.math("MULTIPLY", k.rng(run, .55, .70), k.rng(big, .45, .62, 0, .55)), c, (.110, .260, .200))
    sp, cb = k.N.new("ShaderNodeSeparateXYZ"), k.N.new("ShaderNodeCombineXYZ")                     # 菲隆說是一層一層往上鑄的：橫向的接縫，直縫錯開
    k.L.new(oc, sp.inputs[0])
    wob = k.math("MULTIPLY", k.noise(oc, 5, 3), .05)
    k.L.new(k.math("ADD", k.math("ADD", sp.outputs[0], k.math("MULTIPLY", sp.outputs[1], .6)), wob), cb.inputs[0])
    k.L.new(k.math("ADD", sp.outputs[2], wob), cb.inputs[1])
    vo = k.N.new("ShaderNodeTexBrick")
    for n_, v_ in (("Scale", 1.), ("Brick Width", .17), ("Row Height", .105), ("Mortar Size", .0016), ("Mortar Smooth", .4)):
        vo.inputs[n_].default_value = v_
    for n_, v_ in (("Color1", .2), ("Color2", .8), ("Mortar", 0.)):
        vo.inputs[n_].default_value = (v_, v_, v_, 1)
    k.L.new(cb.outputs[0], vo.inputs["Vector"])
    seam = k.math("MULTIPLY", vo.outputs["Fac"], 1. if seams else 0.)
    c = c if not seams else k.mix(k.rng(vo.outputs[0], .2, .8, 0, .20), c, (.40, .20, .065))
    k.put(k.b.inputs["Base Color"], k.mix(k.math("MULTIPLY", seam, .60), c, (.07, .038, .018)))
    k.b.inputs["Metallic"].default_value = .88
    k.put(k.b.inputs["Roughness"], k.math("ADD", k.rng(fine, .3, .7, .27, .40), k.rng(run, .5, .75, 0, .25)))
    k.put(k.b.inputs["Normal"], k.bump(k.math("SUBTRACT", fine, k.math("MULTIPLY", seam, 2.)), .16, .0022, k.bump(big, .2, .006)))
    return k.m


J = dict(hip=.925, knee=.500, ank=.085, chest=1.30, sh=1.455, neck=1.52)


class Colossus:
    speed, near, clip, t0, dt, tstill = 0., .3, 9000, 6.3, .92, 3.0
    quake = 4.6

    def __init__(self, parent=None):
        e = self.root = P.empty("colossus", parent)
        self.low, self.up = P.empty("low", e, (0, 0, BASE)), P.empty("up", e, (0, 0, BASE))
        for q in (self.low, self.up):
            q.scale = (S_,) * 3
        self.br = bronze()
        self.br2 = bronze(False)                                                                  # 頭和手不要接縫，板縫會切過鼻子
        self.bright = C.paint("m_bronze_gilt", (.95, .62, .20), .22, 1., scale=20, grime=.18, micro=.05)
        self.body()
        self.cloth()
        self.head()
        self.guts()
        self.base()
        self.solve()
        self.chunks()

    # ---------------- 身體：重心在右腿（對立平衡），左腿微彎
    def body(self):
        F = flesh
        hx, kx, ax = .092, .100, .108
        P_ = []
        for s in (-1, 1):
            f = .0 if s > 0 else 1.                                                                # 左腿往前跨、膝微彎
            hp, kn, an = V3((s * hx, 0, J["hip"])), V3((s * kx - .012 * f, .030 + .055 * f, J["knee"])), V3((s * ax - .030 * f, -.012 + .035 * f, J["ank"]))
            P_ += [F([hp + V3((0, -.01, .06)), hp, hp.lerp(kn, .35), hp.lerp(kn, .75), kn, kn.lerp(an, .12)], [.088, .092, .088, .064, .056, .052], [.100, .102, .092, .068, .062, .056], 40),
                   F([kn.lerp(an, -.05), kn.lerp(an, .12), kn.lerp(an, .32) + V3((0, -.012, 0)), kn.lerp(an, .62), kn.lerp(an, .88), an], [.052, .053, .060, .044, .031, .034], [.056, .058, .066, .048, .035, .040], 36),
                   F([an + V3((0, -.055, -.050)), an + V3((0, -.02, -.030)), an + V3((s * .006, .06, -.044)), an + V3((s * .012, .125, -.060)), an + V3((s * .012, .160, -.066))], [.028, .034, .044, .048, .030], [.034, .046, .034, .022, .016], 32)]
            for j in range(5):
                x = s * (-.034 + .0165 * j)
                b = an + V3((s * .012 + x, .158 - .0035 * j * j, -.069))
                P_.append(F([b, b + V3((0, .016, .002)), b + V3((0, .032 - .003 * j, -.003))], [.0112 - .0011 * j] * 3, [.0115 - .001 * j] * 3, 14, 3))
        P_ += [F([(0, -.005, .860), (.004, -.004, .940), (.006, .004, 1.03), (.004, .010, 1.12), (0, .008, 1.24), (-.002, -.004, 1.36), (-.004, -.012, 1.455), (0, -.018, 1.50)], [.128, .158, .142, .140, .168, .182, .148, .070], [.090, .108, .098, .096, .115, .118, .088, .060], 60),
               F([(0, -.018, 1.44), (0, -.020, 1.50), (0, -.012, 1.575)], [.085, .060, .055], [.068, .058, .056], 36)]
        self.hands = {}
        # 右手高舉擋光（望向海面）、左手提著披風
        AR = {1: ((.182, -.012, 1.435), (.392, .070, 1.545), (.205, .215, 1.690)), -1: ((-.182, -.012, 1.430), (-.262, -.030, 1.145), (-.300, .105, .930))}
        for s, (a, b, c) in AR.items():
            a, b, c = V3(a), V3(b), V3(c)
            P_ += [F([a + V3((-s * .06, 0, -.01)), a, a.lerp(b, .3), a.lerp(b, .7), b], [.060, .072, .060, .052, .043], [.066, .074, .062, .054, .044], 34),
                   F([b, b.lerp(c, .22), b.lerp(c, .55), b.lerp(c, .97)], [.043, .049, .040, .024], [.043, .047, .037, .023], 30)]
        self.AR = AR

        def shape(o):
            V, N = C.arrays(o)
            U = V.copy()
            m = C.muscles
            L = [((.045, .10, 1.36), (.135, .085, 1.40), .062, .0150, .45), ((.028, .105, 1.215), (.030, .100, 1.235), .030, .0065, .6), ((.028, .105, 1.155), (.030, .100, 1.172), .029, .0062, .6), ((.028, .100, 1.090), (.029, .097, 1.112), .029, .0056, .6),
                 ((.030, .098, .985), (.026, .098, 1.045), .030, .0045, .4), ((.115, .070, 1.02), (.125, .040, 1.10), .038, .0075, .5), ((.145, .060, 1.19), (.150, .030, 1.29), .020, .0050, .6), ((.160, .02, .985), (.100, .085, .930), .016, .0070, .4),
                 ((.0, .118, 1.02), (0, .118, 1.36), .0075, -.0060, 0), ((.140, -.075, 1.18), (.150, -.060, 1.34), .055, .0110, .3), ((.050, -.110, 1.38), (.110, -.095, 1.43), .045, .0080, .3), ((0, -.115, .98), (0, -.120, 1.40), .012, -.0085, 0), ((.032, -.105, 1.02), (.036, -.112, 1.25), .024, .0070, .3),
                 ((.070, -.100, .905), (.078, -.105, .945), .060, .0150, .3), ((.0, .096, 1.053), (.002, .096, 1.054), .0065, -.0070, 0)]
            V = m(U, N, L)
            for s in (-1, 1):                                                                      # 腿和手臂左右不對稱，分開推
                w = nss(U[:, 0] * s, -.002, .012)
                Q = U * np.array([s, 1, 1.])
                f = 0. if s > 0 else 1.
                hp, kn, an = V3((.092, 0, .925)), V3((.100 + .012 * f, .030 + .055 * f, .500)), V3((.108 + .030 * f, -.012 + .035 * f, .085))
                g = lambda t_, dx, dy, a=hp, b=kn: tuple(a.lerp(b, t_) + V3((dx, dy, 0)))
                h = lambda t_, dx, dy: g(t_, dx, dy, kn, an)
                L2 = [(g(.18, .005, .085), g(.80, .0, .060), .034, .0095, .4), (g(.25, .060, .040), g(.86, .040, .040), .030, .0085, .5), (g(.55, -.045, .045), g(.90, -.036, .044), .024, .0110, .6), (g(.20, .01, -.080), g(.85, .02, -.055), .036, .0080, .3), (g(.99, 0, .058), h(.035, 0, .056), .024, .0040, .6),
                      (h(.12, .030, -.045), h(.42, .028, -.045), .026, .0095, .4), (h(.12, -.026, -.045), h(.48, -.024, -.045), .027, .0110, .4), (h(.10, .012, .048), h(.82, -.002, .032), .010, .0050, .5), (h(.62, 0, -.036), h(.95, 0, -.036), .010, .0045, .4), (h(.985, .034, 0), h(.99, .035, .002), .010, .0060, .3), (h(.965, -.032, .004), h(.97, -.033, .006), .010, .0065, .3)]
                a, b, c = (V3((abs(p[0]), p[1], p[2])) for p in self.AR[s])
                u = (b - a).normalized()
                k_ = V3((0, 1, 0)) if s < 0 else V3((-.3, .1, 1)).normalized()
                L2 += [(tuple(a + u * .02 + V3((.035, 0, .02))), tuple(a.lerp(b, .45) + V3((.025, 0, .01))), .040, .0110, .5), (tuple(a.lerp(b, .35) + k_ * .045), tuple(a.lerp(b, .80) + k_ * .045), .027, .0100, .4), (tuple(a.lerp(b, .35) - k_ * .045), tuple(a.lerp(b, .85) - k_ * .040), .028, .0085, .4), (tuple(b.lerp(c, .05) + V3((.02, 0, .02))), tuple(b.lerp(c, .50) + V3((.012, 0, .015))), .022, .0065, .4)]
                D = m(Q, N * np.array([s, 1, 1.]), L2) * np.array([s, 1, 1.]) - U
                V = V + D * w[:, None]
            n = C.vnoise(U, 22, 3, seed=3) - .5
            V += N * (n * .0016)[:, None]
            P.setv(o, V)
            d = np.einsum("ij,ij->i", V - U, N)
            P.attr(o, "crease", np.clip(-d / .006, 0, 1) * .8)
        self.skin = P.fuse(P_, "colossus_skin", .0058, 5, self.br, self.up, shape)
        for s in (-1, 1):
            a, b, c = (V3(p) for p in AR[s])
            d = (c - b).normalized()
            h = P.hand(s, self.br2, self.up, (.06, .12, .10) if s > 0 else (.9, 1.0, .6), .9, .004)
            z = -d
            rf = V3((-.35, .75, .45)) if s > 0 else V3((.15, 1, .35))
            if s > 0:
                z = -(V3((-1.0, .10, .12)).normalized())                                          # 手掌平舉在眉上
            yh = (rf - z * rf.dot(z)).normalized()
            xh = yh.cross(z)
            h.matrix_basis = Matrix.Translation(c - z * .006) @ Matrix((xh, yh, z)).transposed().to_4x4() @ Matrix.Scale(1.17, 4)

    def cloth(self):
        # 腰布：腰間一圈捲、右髖打結，正面垂墜、斜褶
        F = [(1.02, .163, .112, .004), (.95, .176, .122, .0), (.86, .186, .134, .004), (.72, .190, .140, .012), (.60, .196, .146, .018), (.50, .200, .150, .02)]
        zt, w_, d_, c_ = (np.array(v) for v in zip(*F[::-1]))
        L = M.Loft("kilt", 170, 420, self.br, self.up, L=.6, W=1.3, thick=.006)
        a = (L.v - .5) * TAU
        top = 1.005 - .035 * np.cos(a - .9)
        hem = .625 + .065 * np.sin(a - .3) + .035 * (np.abs(((L.v * 15 + .5 * np.sin(a * 3)) % 1) - .5) - .25)
        z = top + (hem - top) * L.u
        w, d, c = (np.interp(z, zt, q) for q in (w_, d_, c_))
        f = C.drop_folds(L.v, L.u, 24, 5, late=.3)
        kx = (a - 1.25)
        sw = C.swag_folds(np.clip((a + 1.5) / 2.75, 0, 1), np.clip(L.u * 1.5, 0, 2), 4, 2) * nss(np.cos(a), -.1, .35) * nss(L.u, .85, .45)
        g = np.maximum(f * nss(L.u, .05, .4), sw)
        roll = np.exp(-((L.u - .02) / .035) ** 2)
        s, k = np.sin(a), np.cos(a)
        r = .006 + (.012 + .030 * L.u) * g + .022 * roll * (1 + .25 * np.sin(a * 26 + 5 * L.u))
        L.set(np.stack([np.sign(s) * np.abs(s) ** .9 * (w + r), np.sign(k) * np.abs(k) ** .9 * (d + r) + c, z], -1), (1 - g) * nss(L.u, .03, .15))
        kn = [flesh([(.165, .055, .975), (.190, .070, .990), (.196, .085, .965), (.176, .086, .950), (.165, .070, .965)], [.018] * 5, [.018] * 5, 16, 5)]
        for q in range(3):
            kn.append(flesh([(.180, .078, .965), (.196 + .008 * q, .090, .90), (.190 + .016 * q, .098, .82), (.198 + .014 * q, .100, .755 + .02 * q)], [.010, .016, .019, .016], [.010, .010, .011, .006], 12, 5))
        P.give(P.join(kn), self.br, self.up)
        # 披風：左肩 → 繞左前臂 → 一路垂到座上（實際上會是撐住雕像的第三個支點）
        n, m = 200, 120
        L = M.Loft("cloak", n, m, self.br, self.up, False, L=1.4, W=.5, thick=.007)
        v, u = L.v * 2 - 1, L.u
        T_ = np.linspace(0, 1, 7)
        cx = np.interp(u, T_, [-.140, -.215, -.285, -.318, -.322, -.318, -.310])
        cy = np.interp(u, T_, [-.075, -.112, -.070, .010, .000, -.010, -.015])
        cz = 1.485 - 1.465 * u - .050 * nss(u, .085, 0)
        hw = np.interp(u, T_, [.050, .100, .105, .100, .125, .150, .175])
        top = nss(u, 0, .085)                                                                      # 肩上收成一束、用圓扣別住；直接開口會像破掉的殼
        hw = hw * (.30 + .70 * top)
        for A_ in (cx, cy, hw):                                                                   # 折線磨圓
            for _ in range(60):
                A_[1:-1] = (A_[:-2] + 2 * A_[1:-1] + A_[2:]) / 4
        f = C.drop_folds(L.v, np.clip(u * 1.15, 0, 1.2), 8, 9, closed=False, width=1.1, late=.2)
        an = v * 1.55
        L.set(np.stack([cx - np.cos(an) * (.045 + .036 * f) * (.35 + .65 * top) - .02 * top, cy + v * hw + .012 * np.sin(u * 9 + v * 3), cz + .025 * np.sin(v * 8) * u ** 3 + .03 * (1 - v * v) * nss(u, .12, 0)], -1), 1 - f)
        for k_ in range(3):                                                                       # 從圓扣翻過肩頭的三道褶，蓋住披風的開口
            P.give(flesh([(-.146 - .010 * k_, .024 - .008 * k_, 1.464), (-.158 - .016 * k_, -.022, 1.496 - .004 * k_), (-.172 - .018 * k_, -.074, 1.486 - .006 * k_), (-.190 - .020 * k_, -.112, 1.420), (-.206 - .020 * k_, -.124, 1.330)], [.012, .020, .024, .024, .014], [.012, .015, .017, .016, .008], 14, 6), self.br, self.up)
        P.give(ball((-.146, .026, 1.466), (.032, .030, .024), 28), self.bright, self.up)
        P.give(ball((-.147, .040, 1.480), (.015, .014, .014), 20), self.br, self.up)
        # 斜背帶
        st = [(.118, .050, 1.455), (.105, .098, 1.40), (.020, .130, 1.27), (-.075, .122, 1.14), (-.140, .070, 1.03)]
        for dx in (-.013, .013):
            P.give(flesh([V3(p) + V3((dx, .004, dx * .7)) for p in st], [.0055] * 5, [.0045] * 5, 12, 10), self.bright, self.up)

    def head(self):
        e = self.hd = P.empty("col_head", self.up, (0, -.004, 1.552))
        e.scale, e.rotation_euler = (1.10,) * 3, (.05, 0, -.16)
        P.face("god", self.br2, e, True, .0024)
        rng = np.random.default_rng(6)
        H = []
        for i in range(250):                                                                      # 亞歷山大式的獅鬃：一撮撮彎的捲髮
            q, g = rng.uniform(-1, 1) * 2.55, rng.uniform(0, 1) ** .8
            p0 = V3((.080 * math.sin(q) * math.cos(g * 1.35), .088 * math.cos(q) * math.cos(g * 1.35) - .010, .126 + .078 * math.sin(g * 1.35)))
            if p0.y > .050 and p0.z < .170:
                continue
            out = (p0 - V3((0, -.010, .110))).normalized()
            t_ = V3((math.sin(q) * .7, math.cos(q) * .25 - .55, -.55)).normalized()
            sd = out.cross(t_).normalized() * rng.choice((-1, 1))
            l_, r = rng.uniform(.040, .070), rng.uniform(.0060, .0095)
            H.append(flesh([p0, p0 + out * .012 + t_ * l_ * .3, p0 + out * .016 + t_ * l_ * .62 + sd * l_ * .16, p0 + out * .010 + t_ * l_ * .90 + sd * l_ * .05, p0 + out * .012 + t_ * l_ * 1.0 - sd * l_ * .12], [r * .8, r, r, r * .75, r * .25], [r * .6, r * .8, r * .8, r * .6, r * .25], 8, 4))
        for s in (-1, 1):                                                                         # 鬢角：太陽穴到耳前補一排，臉側才不會禿一塊
            for j in range(15):
                y0, z0 = .052 - .0052 * (j % 8), .168 - .017 * (j // 8) - .0040 * (j % 8)
                p0 = V3((s * (.066 + .0016 * (j % 8)), y0, z0))
                o_ = V3((s * .9, .35, .1)).normalized()
                l_ = .040 + .006 * (j % 3)
                H.append(flesh([p0, p0 + o_ * .012 + V3((0, -.010, -.3 * l_)), p0 + o_ * .014 + V3((0, -.020, -.62 * l_)), p0 + o_ * .008 + V3((0, -.014, -.95 * l_))], [.0070, .0085, .0080, .0030], [.0055, .0070, .0065, .0030], 8, 4))
        for s in (-1, 1):                                                                         # 額前往上翻的兩撮
            for j in range(3):
                H.append(flesh([(s * (.006 + .012 * j), .074 - .004 * j, .176 - .002 * j), (s * (.010 + .015 * j), .090 - .004 * j, .192), (s * (.022 + .018 * j), .084 - .005 * j, .206 - .004 * j), (s * (.038 + .018 * j), .062, .200 - .006 * j)], [.0078, .0088, .0080, .0035], [.0068, .0078, .0070, .0035], 9, 4))
        P.give(P.join(H, "locks"), self.br, e)
        P.give(ball((0, -.014, .122), (.080, .090, .080), 32), self.br, e)
        A = np.linspace(0, TAU, 73)
        P.give(flesh([(.087 * math.sin(a), .094 * math.cos(a) - .010, .176 - .010 * (1 - math.cos(a))) for a in A], [.0042] * 73, [.0060] * 73, 10, 1), self.bright, e)
        for i in range(12):                                                                       # 光芒：繞頭一圈，前面的朝上
            a = TAU * (i + .5) / 12
            d = V3((math.sin(a) * .80, math.cos(a) * .55, .72)).normalized()
            c = V3((.087 * math.sin(a), .094 * math.cos(a) - .010, .178 - .010 * (1 - math.cos(a))))
            sd = d.cross(V3((math.sin(a), math.cos(a), 0))).normalized()
            up = sd.cross(d)
            V, l_, w = [], .175, .0135
            for u, k in ((0, .55), (.16, 1.), (1., .06)):
                V += [c + d * l_ * u + sd * w * k, c + d * l_ * u + up * w * .45 * k, c + d * l_ * u - sd * w * k, c + d * l_ * u - up * w * .45 * k]
            o = P.give(obj("ray", V, [(j * 4 + q, j * 4 + (q + 1) % 4, j * 4 + 4 + (q + 1) % 4, j * 4 + 4 + q) for j in range(2) for q in range(4)] + [(8, 9, 10, 11), (3, 2, 1, 0)], None, False), self.bright, e)
            C.finish(o, .0012)

    # ---------------- 斷裂：每個網格照不規則的裂線分成上下兩半
    def crack(self, p):
        return .500 + .030 * np.sin(p[..., 0] * 26 + 1) + .018 * np.sin(p[..., 1] * 41) + .040 * (C.vnoise(p, 24, 3, seed=8) - .5)

    def guts(self):
        inn = C.paint("m_inner", (.045, .034, .026), .85, .3, scale=20)
        for o in list(self.up.children):
            if o.type != "MESH":
                continue
            V, _ = C.arrays(o)
            if V[:, 2].min() > .56:
                continue
            me = o.data
            n = len(me.polygons)
            c = np.empty(n * 3)
            me.polygons.foreach_get("center", c)
            c = c.reshape(-1, 3)
            low = c[:, 2] < self.crack(c)
            d = o.copy()
            d.data = me.copy()
            bpy.context.scene.collection.objects.link(d)
            d.parent = self.low
            for q, kill in ((o, low), (d, ~low)):
                bm = bmesh.new()
                bm.from_mesh(q.data)
                bm.faces.ensure_lookup_table()
                bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.nonzero(kill)[0]], context="FACES")
                bm.to_mesh(q.data)
                bm.free()
                if not q.modifiers:
                    md = q.modifiers.new("s", "SOLIDIFY")
                    md.thickness, md.offset = .0042, -1
                    q.data.materials.append(inn)
                    md.material_offset, md.material_offset_rim = 1, 0
        # 裡面的鐵架和石塊
        iron, rock = C.paint("m_iron", (.085, .050, .035), .7, .7, scale=20), S.stone("m_fill", (.42, .38, .32), 12., .06).m
        rng = np.random.default_rng(2)
        for s, y in ((1, .030), (-1, .085)):
            x = s * .100 - (.012 if s < 0 else 0)
            for q, z0, z1 in ((self.low, .32, .50), (self.up, .52, .80)):
                for i in range(4):
                    a = TAU * i / 4 + .5
                    b = .035 * (1 if q is self.low else -1) * rng.uniform(.2, .8)
                    zz = (z0, z1 + b) if q is self.low else (z0 + b, z1)
                    P.give(flesh([(x + .020 * math.cos(a), y + .020 * math.sin(a), zz[0]), (x + .020 * math.cos(a) + rng.normal(0, .003), y + .020 * math.sin(a) + rng.normal(0, .004), zz[1])], [.0036] * 2, [.0036] * 2, 8, 2), iron, q)
            V = [(x + sx * .017 * f, y - .004 + sy * .018 * f, z) for z, f in ((.36, .8), (.462, 1.), (.478, .7)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            P.give(obj("fill", V, [(j * 4 + q, j * 4 + (q + 1) % 4, j * 4 + 4 + (q + 1) % 4, j * 4 + 4 + q) for j in range(2) for q in range(4)] + [(8, 9, 10, 11)], None, False), rock, self.low)

    def base(self):
        mar = S.stone("m_marble", (.74, .71, .65), .8, 1.25)
        B = S.Boxes()
        for z0, z1, w in ((0, .55, 9.0), (.55, 1.1, 8.4), (1.1, 1.65, 7.8), (1.65, 2.5, 7.0), (2.5, 5.2, 6.4), (5.2, 5.6, 6.8), (5.6, BASE, 7.1)):
            B.b(0, .6, z0, z1, w, w)
        for j in range(23):
            B.four((j - 11) * .56, 7.0 if False else 6.75, 4.85, 5.2, .16, .16)
        B.bevel("plinth", mar.m, self.root, .06)
        cu = bpy.data.curves.new("ins", "FONT")
        cu.body, cu.size, cu.extrude, cu.align_x = "ΗΛΙΩΙ\nΡΟΔΙΟΙ", 1.05, .04, "CENTER"
        t = bpy.data.objects.new("ins", cu)
        bpy.context.scene.collection.objects.link(t)
        t.parent, t.location, t.rotation_euler = self.root, (0, 7.02, 3.95), (math.pi / 2, 0, math.pi)
        t.data.materials.append(self.bright)

    def chunks(self):
        """膝蓋崩出來的銅片和石塊：拋物線＋自轉，落地停住。"""
        r = np.random.default_rng(9)
        self.ck = []
        rock = bpy.data.materials["m_fill"]
        for i in range(190):
            s = min(1.5, r.lognormal(-1.55, .62)) * (1. if i < 70 else 1.5)
            pts = r.normal(0, 1, (12, 3)) * (1, .8, r.uniform(.45, .85) if i % 2 else r.uniform(.22, .40))
            bm = bmesh.new()
            for p in pts:
                bm.verts.new(p)
            bmesh.ops.convex_hull(bm, input=bm.verts)
            me = bpy.data.meshes.new("chunk")
            bm.to_mesh(me)
            bm.free()
            o = bpy.data.objects.new("chunk", me)
            bpy.context.scene.collection.objects.link(o)
            P.give(o, rock if i % 2 else self.br, self.root)
            o.scale = (s,) * 3
            a = r.uniform(0, TAU)
            sd = r.choice((-1, 1))
            if i >= 70:                                                                           # 落地時砸飛的石板和銅片：沿著身體往兩側噴
                q_, sg = r.uniform(11, 36), r.choice((-1, 1))
                nn = V3((-self.DIR.y, self.DIR.x, 0)) * sg
                hd = i % 3 == 0
                self.ck.append((o, (self.hit if hd else self.hit + self.SL) - self.quake - .8 + r.uniform(0, .08), np.array(self.DIR * (22 + q_ * .3 if hd else q_) + nn * r.uniform(1, 4)) + np.array([0, 0, .8]), np.array(nn) * r.uniform(3, 11) + np.array(self.DIR) * r.uniform(-2, 5) + np.array([0, 0, r.uniform(4, 13)]), r.normal(0, 6, 3), s))
                continue
            self.ck.append((o, r.uniform(0, 1.5) + (.0 if i % 3 else .5), np.array([sd * 1.7 + r.normal(0, .5), .6 + r.normal(0, .5), BASE + .50 * S_ + r.normal(0, .4)]), np.array([math.cos(a), math.sin(a), 0]) * r.uniform(1.5, 6.5) + np.array([0, 0, r.uniform(0, 5)]), r.normal(0, 3.2, 3), s))

    # ---------------- 倒下
    PIV = V3((.09, .02, .500))                                                                    # 往右前方倒：支點在右膝外緣
    DIR = V3((.915, .403, 0)).normalized()

    def solve(self):
        """先把角度積分好（240 Hz）：L＝斷面以上約 24.6 m 的長桿；落地後小彈兩下。"""
        L, g, dt = (1.955 - .50) * S_, 9.81, 1 / 240
        self.end = math.radians(90 + 37.0 * 0) + math.asin(min(.99, (BASE + .50 * S_ - 2.4) / (L * .93)))
        th, w, T = math.radians(1.2), .05, []
        for i in range(240 * 16):
            w += 1.5 * g / L * math.sin(th) * dt
            th += w * dt
            if th > self.end:
                th = self.end
                w = -w * .16 if w > .10 else 0.
            T.append(th)
        self.TH = np.array(T)
        self.fall = self.quake + 1.7
        self.SL = 1.25
        self.hit = self.fall + float(np.argmax(self.TH >= self.end - 1e-6)) / 240

    def theta(self, t):
        if t < self.fall:
            return math.radians(1.2) * ss(t, self.quake + .6, self.fall) - .00
        q = (t - self.fall) * 240
        i = min(int(q), len(self.TH) - 2)
        return float(self.TH[i] + (self.TH[i + 1] - self.TH[i]) * (q - i)) if q < len(self.TH) - 2 else self.end

    def shake(self, t):
        k = ss(t, self.quake, self.quake + .5) * (1 - ss(t, self.hit - .6, self.hit + .3)) + .9 * ss(t, self.hit, self.hit + .03) * math.exp(-max(0, t - self.hit) * 2.6)
        return k * V3((.14 * math.sin(t * 31) + .09 * math.sin(t * 47 + 1), .11 * math.sin(t * 37 + 2), .045 * math.sin(t * 53)))

    def update(self, t):
        q = self.shake(t)
        self.root.location = q
        th = self.theta(t)
        dirn = self.DIR
        R = Matrix.Rotation(th, 4, V3((0, 0, 1)).cross(dirn).normalized())
        pv = self.PIV * S_ + V3((0, 0, BASE))
        slip = dirn * 1.1 * ss(th, .3, 1.5) + V3((0, 0, -1)) * 1.4 * ss(th, 1.2, 1.8)
        a = max(0., t - self.hit - .05)                                                           # 頭先著地 → 斷口滑下座子，整個人平躺在廣場上
        u = min(1., a / self.SL) ** 2
        if u > 0:
            b = max(0., a - self.SL)
            u -= .035 * math.exp(-5 * b) * math.sin(11 * b) if b > 0 else 0.
            g_ = dirn * 11.6 + V3((0, 0, 3.7)) - pv
            slip = slip * (1 - u) + g_ * u
            slip.z += .35 * math.sin(math.pi * min(1, u))
            R = Matrix.Rotation(th * (1 - u) + math.radians(90.5) * u, 4, V3((0, 0, 1)).cross(dirn).normalized())
        self.up.matrix_basis = Matrix.Translation(pv + slip) @ R @ Matrix.Translation(-pv) @ Matrix.Translation((0, 0, BASE)) @ Matrix.Scale(S_, 4)
        lean = Matrix.Rotation(.012 * math.sin(t * 19) * ss(t, self.quake, self.quake + 1) * (1 - ss(t, self.fall + 1, self.fall + 2)), 4, "Y")
        self.low.matrix_basis = Matrix.Translation((0, 0, BASE)) @ lean @ Matrix.Scale(S_, 4)
        for o, d, p, v, w, s in self.ck:
            a = t - self.quake - .8 - d
            if a <= 0:
                o.location = (0, 0, -60)
                continue
            gz = .25 * s
            h = lambda x: BASE if max(abs(x[0]), abs(x[1] - .6)) < 7.1 else 0.
            tl = (v[2] + math.sqrt(v[2] ** 2 + 2 * 9.81 * (p[2] - gz))) / 9.81
            g = min(a, tl)
            x = p + v * g
            x[2] = p[2] + v[2] * g - 4.905 * g * g
            fl = h(p + v * min(a, tl)) + gz
            if x[2] < fl:
                x[2] = fl
            o.location, o.rotation_euler = x, tuple(w * min(a, tl * .92))

    def hits(self, t):
        """塵土：裂開的膝蓋、落地的一長條。"""
        out = []
        for i in range(4):
            out.append((t - self.hit - .03 * i, tuple(self.DIR * (17 + 2.6 * i) + V3((0, 0, .2))), .50))
        for i in range(9):
            out.append((t - self.hit - self.SL - .02 * i, tuple(self.DIR * (11 + 2.9 * i) + V3((0, 0, .2))), .34))
        return [x for x in out if 0 < x[0] < 7]

    def cracks(self, t):
        """膝蓋裂開噴的灰：小、往下落。"""
        return [x for x in ((t - self.quake - .7 - .22 * i, ((-1.7, 1.7)[i % 2], .8, BASE + (.47 + .02 * (i % 3)) * S_), .9) for i in range(8)) if 0 < x[0] < 3]

    def check(self):
        self.update(self.tstill)
        bpy.context.view_layer.update()
        top = max((o.matrix_world @ v.co).z for o in self.hd.children for v in o.data.vertices)
        self.update(self.hit + 6)
        bpy.context.view_layer.update()
        L = [min((o.matrix_world @ v.co).z for v in o.data.vertices) for o in list(self.up.children) + list(self.hd.children) if o.type == "MESH"]
        a = np.diff([self.theta(i / 60) for i in range(int(60 * (self.hit - .1)))], 2)
        print("TRIS CHECK 高 %.2f m（要 33）｜倒下 %.2f–%.2f 秒｜落地後最低 %.2f（−1.5 以上）｜角加速度最大跳動 %.5f｜面數 %d" % (top - BASE, self.fall, self.hit, min(L), np.abs(np.diff(a)).max(), sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")))
        self.root.location = (0, 0, 0)


# ---------------------------------------------------------------- 場景：港邊、白牆紅瓦的城、柏樹、三列槳船
def rhodes(a):
    import craft_titan as T
    sc = bpy.context.scene
    HZ = (.80, .62, .46)
    P.sky([(0., HZ), (.07, (.72, .62, .56)), (.24, (.34, .46, .62)), (.75, (.075, .17, .38))], (.66, .62, .38), 6.0, (1., .78, .52), .58, ((-.7, -.5, .4), 1.8, (.70, .80, 1.)))
    fl = bpy.data.lights.new("fill", "SUN")                                                         # 正面補光：臉的下半不再一片黑
    fl.energy, fl.color, fl.use_shadow = 1.5, (1., .86, .68), False
    fo = bpy.data.objects.new("fill", fl)
    sc.collection.objects.link(fo)
    fo.rotation_euler = V3((-.5, .85, .05)).to_track_quat("Z", "Y").to_euler()
    r = np.random.default_rng(4)
    k = G.Nodes("m_sea")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    mv = k.N.new("ShaderNodeVectorMath")
    k.L.new(oc, mv.inputs[0])
    n1, n2, n3 = k.noise(mv.outputs[0], .05, 5, .55, (1, .5, 1)), k.noise(mv.outputs[0], .30, 5, .6, (1, .5, 1)), k.noise(oc, .012, 4)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(n3, .38, .62), (.008, .055, .085), (.020, .130, .150)))
    k.b.inputs["Roughness"].default_value = .12
    k.put(k.b.inputs["Normal"], k.bump(n2, .28, .25, k.bump(n1, .4, 1.2)))
    P.fogged(k, HZ, .00035)
    n, R = 70, 9000
    g = np.linspace(-1, 1, n + 1)
    g = np.sign(g) * np.abs(g) ** 2.2 * R
    obj("sea", [(x, y, -1.6) for x in g for y in g], [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)], k.m)
    # 岸：鋪石的廣場、碼頭邊、後面往上的山坡
    pv = S.stone("m_quay", (.56, .49, .39), .5, .9)
    B = S.Boxes()
    B.b(20, -40, -3, 0, 78, 72)
    for j in range(40):
        B.b(-56 + j * 3.9, 32.4, -.1, .55, .28, .28)
    B.bevel("quay", pv.m, None, .05)
    k = G.Nodes("m_plaza")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    br = k.N.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value, br.inputs["Mortar Size"].default_value, br.inputs["Row Height"].default_value, br.inputs["Brick Width"].default_value = .55, .018, .5, .9
    for n_, v in (("Color1", (.50, .43, .33)), ("Color2", (.62, .55, .44)), ("Mortar", (.24, .19, .14))):
        br.inputs[n_].default_value = (*v, 1)
    k.L.new(oc, br.inputs["Vector"])
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(k.noise(oc, .12, 6), .4, .7, 0, .5), br.outputs[0], (.30, .24, .17)))
    k.b.inputs["Roughness"].default_value = .85
    obj("plaza", [(-57, -111, .02), (97, -111, .02), (97, 31, .02), (-57, 31, .02)], [(0, 1, 2, 3)], k.m)
    k = G.Nodes("m_hill")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    q = k.noise(oc, .03, 7, .6)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(q, .4, .6), (.36, .28, .17), (.115, .125, .050)))
    k.b.inputs["Roughness"].default_value = .95
    k.put(k.b.inputs["Normal"], k.bump(k.noise(oc, .4, 6), .8, .8))
    P.fogged(k, HZ, .00085)
    X, Y = np.meshgrid(np.linspace(-900, 900, 150), np.linspace(-1300, -70, 100), indexing="ij")
    ht = lambda x, y: np.clip((-85 - y) / 340, 0, 3) ** 1.05 * (52 + 60 * C.vnoise(np.stack([np.asarray(x) * .004, np.asarray(y) * .004, 0 * np.asarray(x)], -1), 1., 5, seed=3))
    Z = ht(X, Y) - .3
    obj("hill", np.stack([X, Y, Z], -1).reshape(-1, 3), [(i * 100 + j, (i + 1) * 100 + j, (i + 1) * 100 + j + 1, i * 100 + j + 1) for i in range(149) for j in range(99)], k.m)
    # 房子
    wl, rf, dk = G.Nodes("m_wallw"), G.Nodes("m_roof"), C.paint("m_hole", (.05, .035, .028), .9, scale=1)
    oc = wl.N.new("ShaderNodeTexCoord").outputs["Object"]
    wl.put(wl.b.inputs["Base Color"], wl.mix(wl.rng(wl.noise(oc, .35, 6), .35, .7), wl.mix(wl.attr("tone"), (.72, .64, .52), (.62, .47, .32)), (.42, .33, .24)))
    wl.b.inputs["Roughness"].default_value = .9
    P.fogged(wl, HZ, .00085)
    oc = rf.N.new("ShaderNodeTexCoord").outputs["Object"]
    rf.put(rf.b.inputs["Base Color"], rf.mix(rf.noise(oc, 1.2, 5), (.36, .125, .060), (.56, .235, .115)))
    rf.b.inputs["Roughness"].default_value = .85
    P.fogged(rf, HZ, .00085)
    W, Rf, Hl, tn = S.Boxes(), S.Boxes(), S.Boxes(), []
    for i in range(330):
        x, y = r.uniform(-330, 330), -118 - 430 * r.random() ** 1.4
        w, l, h = r.uniform(3.2, 6.5), r.uniform(3.5, 8), r.uniform(4, 9.5)
        z = float(ht(np.array(x), np.array(y))) - 1.
        q0 = W.n
        W.b(x, y, z - 4, z + h, w, l)
        tn += [r.random()] * (W.n - q0)
        ty_ = r.random()
        if ty_ < .34:                                                                             # 平屋頂＋矮牆；有的加二樓小間或塔
            for sx, sy, a_, b_ in ((0, 1, w, .18), (0, -1, w, .18), (1, 0, .18, l), (-1, 0, .18, l)):
                q0 = W.n
                W.b(x + sx * w, y + sy * l, z + h, z + h + .8, a_, b_)
                tn += [.2] * (W.n - q0)
            if ty_ < .17:
                q0 = W.n
                W.b(x + w * .3, y - l * .3, z + h, z + h + r.uniform(2.5, 6), w * .45, l * .4)
                tn += [r.random()] * (W.n - q0)
            continue
        if ty_ > .86:                                                                             # 前面有院牆
            q0 = W.n
            W.b(x, y + l + 5, z - 3, z + 1.8, w * 1.3, .2)
            W.b(x - w * 1.3, y + l + 2.5, z - 3, z + 1.8, .2, 2.6)
            W.b(x + w * 1.3, y + l + 2.5, z - 3, z + 1.8, .2, 2.6)
            tn += [.8] * (W.n - q0)
        rh = w * r.uniform(.30, .55)
        V = [(x - w * 1.1, y - l * 1.06, z + h - .1), (x - w * 1.1, y + l * 1.06, z + h - .1), (x, y - l * 1.06, z + h + rh), (x, y + l * 1.06, z + h + rh), (x + w * 1.1, y - l * 1.06, z + h - .1), (x + w * 1.1, y + l * 1.06, z + h - .1)]
        Rf.add(V, [(0, 1, 3, 2), (2, 3, 5, 4), (1, 5, 3), (0, 2, 4)])
        for j in range(int(w)):
            for zz in ([1.2] if h < 6 else [1.2, 4.6]):
                Hl.b(x - w + 1.2 + 2 * j, y + l + .02, z + zz + 1, z + zz + 2.3, .38, .05)
    P.attr(W.make("houses", wl.m, None), "tone", tn)
    Rf.make("roofs", rf.m, None)
    Hl.make("holes", dk, None)
    # 神廟：左後方的山坡上
    mar = S.stone("m_temple", (.74, .69, .60), .5, 1.1)
    B = S.Boxes()
    tx, ty = -96, -175
    tz = float(ht(np.array(tx), np.array(ty))) + 2
    for i in range(3):
        B.b(tx, ty, tz - 6 + i * .7 if i == 0 else tz - .7 + i * .5, tz - .2 + i * .5, 13 - i * .6, 22 - i * .6)
    B.b(tx, ty, tz + .8, tz + 9, 8, 16)
    B.b(tx, ty, tz + 9.4, tz + 11.4, 12, 21)
    B.bevel("temple", mar.m, None, .08)
    cols = []
    for i in range(13):
        for s in (-1, 1):
            cols.append((tx + s * 11, ty - 19.8 + i * 3.3))
    for i in range(1, 6):
        for s in (-1, 1):
            cols.append((tx - 11 + i * 3.67, ty + s * 19.8))
    V, Fc = [], []
    for x, y in cols:
        b = len(V)
        for z, q in ((tz + .8, .95), (tz + 4, .92), (tz + 8.6, .74), (tz + 8.9, 1.05), (tz + 9.4, 1.1)):
            V += [(x + q * (1 - .06 * (j % 2)) * math.cos(TAU * j / 24), y + q * (1 - .06 * (j % 2)) * math.sin(TAU * j / 24), z) for j in range(24)]
        Fc += [(b + i * 24 + j, b + i * 24 + (j + 1) % 24, b + i * 24 + 24 + (j + 1) % 24, b + i * 24 + 24 + j) for i in range(4) for j in range(24)]
    obj("columns", V, Fc, mar.m, False)
    obj("pediment", [(tx - 12.3, ty + s * 21.4, tz + 11.4) for s in (-1, 1)] + [(tx, ty + s * 21.4, tz + 15.6) for s in (-1, 1)] + [(tx + 12.3, ty + s * 21.4, tz + 11.4) for s in (-1, 1)], [(0, 1, 3, 2), (2, 3, 5, 4), (1, 5, 3), (0, 2, 4)], rf.m, False)
    # 柏樹
    lf = G.Nodes("m_cyp")
    lf.put(lf.b.inputs["Base Color"], lf.mix(lf.attr("tone"), (.012, .028, .012), (.060, .095, .032)))
    lf.b.inputs["Roughness"].default_value = .7
    P.fogged(lf, HZ, .00085)
    V, Fc, To = [], [], []
    for i in range(230):
        if i < 14:
            x, y = (-48, 88)[i % 2] + r.uniform(-3, 3), -14 - 13 * (i // 2)
        else:
            x, y = r.uniform(-300, 300), r.uniform(-420, -115)
        h, z = r.uniform(9, 16) if i < 90 else r.uniform(3, 6), max(0., float(ht(np.array(x), np.array(y)))) - .3
        m = 1500 if i < 14 else 420
        u = r.random(m)
        rr = h * (.085 if i < 90 else .42) * np.sin(np.pi * np.clip(u * .93 + .07, 0, 1)) ** .7 * r.uniform(.75, 1.05, m)
        q = r.uniform(0, TAU, m)
        c = np.stack([x + rr * np.cos(q), y + rr * np.sin(q), z + .6 + u * h], 1)
        s = h * (.020 if i < 14 else .036)
        o1 = np.stack([np.cos(q) * .4, np.sin(q) * .4, np.ones(m)], 1) * s * 1.7
        o2 = np.stack([-np.sin(q), np.cos(q), 0 * q], 1) * s * .6
        b = sum(len(v_) for v_ in V)
        V.append(np.stack([c - o1 * .6, c + o2, c + o1, c - o2], 1).reshape(-1, 3))
        Fc += (np.arange(4 * m).reshape(-1, 4) + b).tolist()
        To += np.repeat(np.clip(.6 * r.random(m) + .4 * u, 0, 1), 4).tolist()
    P.attr(obj("cypress", np.concatenate(V), Fc, lf.m, False), "tone", To)
    # 人：廣場上，一半的人往外跑
    ppl = []
    mt = [G.flat(f"m_t{i}", c, .85) for i, c in enumerate(((.46, .41, .33), (.22, .075, .045), (.085, .105, .135), (.32, .225, .11)))]
    skn = G.flat("m_tskin", (.30, .16, .10), .6)
    for i in range(46):
        b = P.person(mt[i % 4], skn, 1, i)
        a_, d = r.uniform(1.25, 3.3), r.uniform(12, 30)                                           # 倒下那一側沒有人
        ppl.append((b, np.array([d * math.cos(a_), .6 + d * .9 * math.sin(a_)]), np.array([math.cos(a_ + .2), .7 * math.sin(a_)]), r.uniform(2.6, 4.4), r.uniform(0, 1.2), r.uniform(0, 6)))
    # 船
    hu, sl = C.paint("m_hull", (.20, .095, .045), .6, scale=.6, micro=.4), C.paint("m_sail", (.78, .70, .56), .85, scale=.3)
    ships = []
    for i, (x, y, rz, s) in enumerate(((-54, 62, .9, 1.), (70, 118, -1.0, 1.1), (-150, 190, .6, 1.2), (150, 260, 1.3, 1.2))):
        e = P.empty("ship", None, (x, y, -1.6))
        e.rotation_euler, e.scale = (0, 0, rz), (s,) * 3
        V = []
        ns = 26
        for iy in range(ns):
            f = iy / (ns - 1) * 2 - 1
            wd = 2.3 * (1 - abs(f) ** 3.2) + .06
            zz = 1.5 + 2.6 * abs(f) ** 5 + .5 * f
            for q in np.linspace(-1, 1, 11):
                V.append((wd * math.sin(q * 1.45), f * 15 * (1 + .05 * abs(f)), zz - (zz + .9) * math.cos(q * 1.45) ** .8))
        o = P.give(obj("hull", V, [(i_ * 11 + j, i_ * 11 + j + 1, i_ * 11 + 12 + j, i_ * 11 + 11 + j) for i_ in range(ns - 1) for j in range(10)]), hu, e)
        o.modifiers.new("s", "SOLIDIFY").thickness = .14
        P.give(obj("deck", [(-1.9, -11, 1.1), (1.9, -11, 1.1), (1.9, 11, 1.1), (-1.9, 11, 1.1)], [(0, 1, 2, 3)]), hu, e)
        P.give(flesh([(0, 1, 0), (0, 1, 12)], [.17, .10], [.17, .10], 10, 1), hu, e)
        P.give(flesh([(-5.6, 1.1, 11), (0, 1.1, 11.2), (5.6, 1.1, 11)], [.07, .12, .07], [.07, .12, .07], 8, 2), hu, e)
        U = np.meshgrid(np.linspace(-1, 1, 17), np.linspace(0, 1, 13), indexing="ij")
        P.give(obj("sail", np.stack([U[0] * (5.3 - .5 * U[1]), 1.2 + 1.5 * np.sin(np.pi * U[1] ** .8) * (1 - .4 * U[0] ** 2) + .12 * np.sin(U[0] * 14), 10.9 - 7.6 * U[1]], -1).reshape(-1, 3), [(i_ * 13 + j, i_ * 13 + j + 1, i_ * 13 + 14 + j, i_ * 13 + 13 + j) for i_ in range(16) for j in range(12)]), sl, e)
        ow = []
        for j in range(16):
            for sd in (-1, 1):
                ow.append(((sd * 2.1, -9 + j * 1.2, 1.25), sd))
        oo = P.give(P.join([flesh([p, (p[0] + s_ * 4.6, p[1] - .4, -.25)], [.05, .05], [.05, .11], 6, 1) for p, s_ in ow]), hu, e)
        ships.append((e, oo, i))
    dust = T.Dust(a.hits, n=170, ev=13, col=(.74, .60, .44), reach=3.4, life=4.6, seed=3, size=4.3, rise=1.1, tall=.75)
    grit = T.Dust(a.cracks, n=46, ev=8, col=(.70, .60, .48), reach=1.2, life=2.4, seed=5, size=.95, rise=-3.2)
    gull = P.Birds(14, lambda i, t: ((26 + 5 * i) * math.cos(.30 * t + i * 2.1) - 6, (22 + 4 * i) * math.sin(.30 * t + i * 2.1), 17 + 2.6 * i + 9 * ss(t, a.quake, a.quake + 3) + 2 * math.sin(.7 * t + i)), 1.3, (.70, .70, .68))

    def step(t):
        mv.inputs[1].default_value = (.8 * t, .6 * t, .3 * t)
        for b, p, d, v, dl, ph in ppl:
            g = max(0., t - a.quake - dl)
            run = v * (g - (1 - math.exp(-g * 2)) / 2)
            x = p + d * run
            b.location = (x[0], min(x[1], 30.5), .03 + (.10 * abs(math.sin(9 * t + ph)) if g > 0 else 0))
            b.rotation_euler = (-.22 * ss(g, 0, .5), .05 * math.sin(9 * t + ph) * ss(g, 0, .5), math.atan2(-d[0], d[1]) if g > 0 else ph)
        for e, oo, i in ships:
            e.rotation_euler[1], e.location[2] = .025 * math.sin(.9 * t + i), -1.6 + .12 * math.sin(.8 * t + i)
            oo.rotation_euler = (.05 * math.sin(2.2 * t + i), 0, .10 * math.cos(2.2 * t + i))
        gull.update(t)
        dust.update(t)
        grit.update(t)
    return step


def cam(t):
    a = Colossus
    q = ss(t, a.quake + 1.6, a.quake + 5.0)
    h = 11.53                                                                                      # 兩次撞擊：鏡頭震
    k = sum(a_ * math.exp(-(t - x) * 3.2) for x, a_ in ((h, .55), (h + 1.25, 1.)) if t >= x) + .22 * ss(t, 4.6, 5.2) * (1 - ss(t, 6.5, 8))
    j = V3((math.sin(t * 61), math.sin(t * 47 + 2), math.sin(t * 73 + 1))) * .42 * k
    return tuple(V3((-22 - 2 * q, 66 + 6 * q, 5.5 + 5 * q)) + j * .4), tuple(V3((1 + 12 * q, 3 * q, 20.5 - 9.5 * q)) + j), 29


G.VIEWS["Colossus"] = [((-20, 60, 4.5), (2, 0, 20.5), 27), ((-9.5, 15.5, 36.5), (.4, 0, 35.2), 46), ((-13, 25, 21), (0, 0, 24.5), 38), ((9, 21, 9), (0, 0, 11.5), 34)]
G.MVIEW["Colossus"] = cam

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    keep = {}

    def make():
        keep["a"] = Colossus()
        return keep["a"]
    G.SCENE["Colossus"] = lambda: rhodes(keep["a"])
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
