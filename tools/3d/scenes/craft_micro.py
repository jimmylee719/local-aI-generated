"""「巨人有多高」主角：Micromegas（伏爾泰 1752，120,000 法尺＝39 km）。2026-12-28。
    import craft_micro as M; a = M.Micro(); a.update(t)      # +Y 前進，海面 z=0；1 單位＝21.66 km（他身高 1.80 單位），地球半徑 294 單位
試片：blender -b --factory-startup -noaudio -P craft_micro.py -- Micro 輸出資料夾 [build|check|still|motion] [寬]

原文（Gutenberg 30123）：年輕人、120,000 尺、鼻子佔臉的三分之一、鑽石項鍊、一步 30,000 尺、過海只沾濕腳跟。衣服原文沒寫，用 1750 年代法國的長外套＋背心＋馬褲＋三角帽。
布料全部每格重算（Loft）：外套下襬被大腿頂開、往後甩慢半拍；袖子和褲管的皺褶跟著彎曲的角度變深。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402

TAU, V3, ss, nss, flesh, obj, ball = C.TAU, Vector, G.ss, G.nss, G.flesh, G.obj, G.ball
KM = 1 / 21.66
RE = 6371 * KM


def puff(q):
    return np.abs(np.sin(q)) ** .7 - .66


class Loft:
    """拓撲固定、每格重算位置的布料面：n 圈 × m 點。closed＝繞一圈接起來。屬性 uv＝(沿長度, 繞圈 0–1, 0)，花紋不會游走。"""
    def __init__(self, name, n, m, mat, parent, closed=True, L=1., W=1., thick=0.):
        self.n, self.m = n, m
        F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n - 1) for j in range(m if closed else m - 1)]
        self.o = obj(name, np.zeros((n * m, 3)), F, mat)
        self.o.parent = parent
        u, v = np.meshgrid(np.linspace(0, 1, n), np.arange(m) / (m if closed else m - 1), indexing="ij")
        self.u, self.v = u, v
        uv = np.stack([u * L, v * W, 0 * u], -1).reshape(-1, 3).astype("f")
        self.o.data.attributes.new("cloth", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", uv.ravel())
        self.o.data.attributes.new("crease", "FLOAT", "POINT")
        self.o.data.attributes.new("edge", "FLOAT", "POINT")
        if thick:
            md = self.o.modifiers.new("s", "SOLIDIFY")
            md.thickness, md.offset = thick, -1

    def set(self, P, crease=None):
        self.o.data.vertices.foreach_set("co", np.asarray(P, "f").ravel())
        if crease is not None:
            self.o.data.attributes["crease"].data.foreach_set("value", np.clip(crease, 0, 1).astype("f").ravel())
        self.o.data.update()

    def edge(self, e):
        self.o.data.attributes["edge"].data.foreach_set("value", np.asarray(e, "f").ravel())


def path(A, B, D, n, round_=.16):
    """肩→肘→腕：兩段直線、關節用二次曲線轉過去。回傳 (點, 切線)。"""
    A, B, D = (np.array(v, float) for v in (A, B, D))
    l1, l2 = np.linalg.norm(B - A), np.linalg.norm(D - B)
    p0, p1 = B + (A - B) / l1 * round_ * l1 * 1.6, B + (D - B) / l2 * round_ * l2 * 1.6
    s = np.linspace(0, l1 + l2, n)
    a, b = l1 * (1 - round_ * 1.6), l1 + l2 * round_ * 1.6
    P = np.empty((n, 3))
    for i, q in enumerate(s):
        if q < a:
            P[i] = A + (B - A) * q / l1
        elif q > b:
            P[i] = B + (D - B) * (q - l1) / l2
        else:
            f = (q - a) / (b - a)
            P[i] = (1 - f) ** 2 * p0 + 2 * f * (1 - f) * B + f * f * p1
    T = np.gradient(P, axis=0)
    return P, T / np.linalg.norm(T, axis=1)[:, None], s


def cloth(name, col, col2=None, gold=None, rough=.6, sheen=.35, motif=0., weave=900., dark=.45):
    """織錦：布紋、谷底變深、邊緣金線刺繡（屬性 edge 1＝最邊）、整片小星花。"""
    k = G.Nodes(name)
    uv = k.attr("cloth", "Vector")
    n = k.noise(uv, 7, 5)
    c = k.mix(k.rng(n, .3, .7), col, col2 or tuple(x * 1.35 for x in col))
    c = k.mix(k.math("MULTIPLY", k.attr("crease"), dark), c, tuple(x * .22 for x in col))
    met = None
    h = k.noise(uv, weave, 2, .5)
    if gold:
        e = k.attr("edge")
        vo = k.N.new("ShaderNodeTexVoronoi")
        vo.inputs["Scale"].default_value = 46
        k.L.new(uv, vo.inputs["Vector"])
        vine = k.rng(k.math("ABSOLUTE", k.math("SUBTRACT", k.noise(uv, 38, 2, .4), .5)), .012, .035, 1, 0)
        leaf = k.rng(vo.outputs["Distance"], .22, .30, 1, 0)
        em = k.math("MULTIPLY", k.math("MAXIMUM", vine, leaf), k.rng(e, .36, .48))
        em = k.math("MAXIMUM", em, k.math("MAXIMUM", k.rng(e, .88, .91), k.math("MULTIPLY", k.rng(e, .32, .335), k.rng(e, .365, .38, 1, 0))))
        if motif:
            v2 = k.N.new("ShaderNodeTexVoronoi")
            v2.inputs["Scale"].default_value, v2.inputs["Randomness"].default_value = 24, .25
            k.L.new(uv, v2.inputs["Vector"])
            em = k.math("MAXIMUM", em, k.math("MULTIPLY", k.rng(v2.outputs["Distance"], .10, .15, 1, 0), motif))
        c = k.mix(em, c, k.mix(h, gold, tuple(x * .55 for x in gold)))
        k.put(k.b.inputs["Metallic"], k.math("MULTIPLY", em, .85))
        met = em
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Roughness"], k.math("SUBTRACT", rough, k.math("MULTIPLY", met, .28)) if met else rough)
    k.b.inputs["Sheen Weight"].default_value, k.b.inputs["Sheen Roughness"].default_value = sheen, .4
    b = k.bump(k.noise(uv, 30, 5), .22, .006)
    if met:
        b = k.bump(met, .6, .003, b)
    k.put(k.b.inputs["Normal"], k.bump(h, .25, .0009, b))
    return k.m


def face_skin():
    k = G.Nodes("m_skin")
    p = k.attr("rest", "Vector")
    a, b = k.noise(p, 18, 5), k.noise(p, 260, 3)
    c = k.mix(k.rng(a, .1, .9), (.42, .220, .140), (.48, .262, .174))
    c = k.mix(k.attr("blush"), c, (.46, .125, .080))
    c = k.mix(k.attr("lip"), c, (.30, .085, .068))
    c = k.mix(k.attr("brow"), c, (.075, .045, .030))
    c = k.mix(k.math("MULTIPLY", k.attr("beard"), .22), c, (.20, .16, .15))
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Roughness"], k.rng(b, .3, .7, .50, .66))
    k.b.inputs["Subsurface Weight"].default_value = .22
    k.b.inputs["Subsurface Radius"].default_value = (.010, .004, .002)
    k.put(k.b.inputs["Normal"], k.bump(b, .30, .0012, k.bump(a, .15, .003)))
    return k.m


class Micro:
    speed, freq, duty = .375, .31, .61
    near, clip = .02, 400
    HIP, L1, L2 = .950, .455, .455
    SH, A1, A2 = (.180, -.010, 1.440), .292, .262
    ANK, HEEL, BALL = V3((0, 0, .105)), V3((0, -.070, 0)), V3((0, .135, 0))
    PH = {-1: 0., 1: .5}
    t0, dt, tstill = 2.0, .36, 3.05

    def __init__(self, parent=None):
        e = self.root = bpy.data.objects.new("micro", None)
        bpy.context.scene.collection.objects.link(e)
        e.parent = parent
        self.stretch = 0.
        gold = (.86, .56, .20)
        self.M = dict(coat=cloth("m_coat", (.012, .022, .100), (.022, .040, .160), gold, .62, .10), vest=cloth("m_vest", (.62, .50, .32), (.72, .61, .42), (.80, .50, .16), .50, .10, 1.),
                      breech=cloth("m_breech", (.026, .022, .030), (.036, .030, .040), None, .85, .20), hose=cloth("m_hose", (.55, .52, .47), None, None, .5, .25, dark=.3), linen=cloth("m_linen", (.60, .58, .54), None, None, .7, .3, dark=.5),
                      gold=C.paint("m_gold", (.85, .56, .20), .26, 1., scale=30, grime=.25, micro=.05), silver=C.paint("m_silver", (.80, .80, .78), .18, 1., scale=30, grime=.2, micro=.04),
                      shoe=C.paint("m_shoe", (.022, .017, .015), .30, coat=.5, scale=18, micro=.10), red=C.paint("m_heel", (.42, .025, .018), .35, coat=.3, scale=18), hat=C.paint("m_hat", (.020, .019, .024), .82, scale=22, micro=.4),
                      hair=C.paint("m_hair", (.155, .085, .045), .42, scale=40, micro=.3), skin=face_skin())
        self.sleeve, self.leg_, self.hands, self.shoes, self.cuffs, self.lace = {}, {}, {}, {}, {}, {}
        for s in (-1, 1):
            self.sleeve[s] = Loft("sleeve", 78, 44, self.M["coat"], e, L=.56, W=.38)
            self.cuffs[s] = Loft("cuff", 14, 48, self.M["coat"], e, L=.12, W=.44, thick=.006)
            self.cuffs[s].edge(np.clip(self.cuffs[s].u * .75 + .25, 0, 1))
            self.lace[s] = Loft("lace", 9, 90, self.M["linen"], e, L=.07, W=.4)
            self.leg_[s] = Loft("breech", 74, 44, self.M["breech"], e, L=.6, W=.5)
            self.hands[s] = self.hand(s)
            self.shoes[s] = self.shoe(s)
        self.calf = {s: Loft("hose", 50, 40, self.M["hose"], e, L=.5, W=.35) for s in (-1, 1)}
        self.garter = {s: Loft("garter", 5, 40, self.M["gold"], e, L=.02, W=.35) for s in (-1, 1)}
        self.vest = Loft("vest", 64, 96, self.M["vest"], e, L=.75, W=1.0)
        fr = np.abs((self.vest.v + .5) % 1 - .5)                                                 # v=0 是正前方
        self.vest.edge(np.maximum(nss(self.vest.u, .90, 1.) * .95, .34 * (np.abs(fr - .030) < .004) + 0))
        self.coat = Loft("coat", 96, 190, self.M["coat"], e, False, L=.98, W=1.7, thick=.008)
        w = np.minimum(self.coat.v, 1 - self.coat.v)
        self.coat.edge(np.clip(np.maximum(1 - w / .050, 1 - (1 - self.coat.u) / .055), 0, 1))
        self.head = bpy.data.objects.new("m_head", None)
        bpy.context.scene.collection.objects.link(self.head)
        self.head.parent = e
        self.face()
        self.hair()
        self.tricorne()
        self.neckwear()
        self.btn = [self.button() for _ in range(26)]
        self.lag = C.Follow(lambda t: math.sin(TAU * (t * self.freq - .06)), hz=1.3, damp=.30, warm=3.)
        self.thigh = {}
        self.queue_f = C.Follow(lambda t: math.sin(TAU * (t * self.freq - .02)), hz=1.0, damp=.22, warm=3.)

    # ---------------- 零件
    def attach(self, o, parent, mat=None):
        if mat:
            o.data.materials.clear()
            o.data.materials.append(mat)
        o.parent = parent
        return o

    def fuse(self, parts, name, voxel, smooth, mat, parent, shape=None):
        bpy.ops.object.select_all(action="DESELECT")
        for p in parts:
            p.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.join()
        o = parts[0]
        o.name = name
        for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=voxel)), ("SMOOTH", dict(factor=.5, iterations=smooth))):
            md = o.modifiers.new(kind, kind)
            for a, v in kw.items():
                setattr(md, a, v)
            bpy.ops.object.modifier_apply(modifier=md.name)
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
        if shape:
            shape(o)
        o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", [c for v in o.data.vertices for c in v.co])
        return self.attach(o, parent, mat)

    def hand(self, s):
        """手腕在原點、手指往 −Z；拇指朝前。五指各自彎、指節有粗細。"""
        e = bpy.data.objects.new("hand", None)
        bpy.context.scene.collection.objects.link(e)
        e.parent = self.root
        P = [flesh([(0, 0, .035), (0, .0, 0), (s * .002, .004, -.045), (s * .003, .004, -.088)], [.021, .021, .018, .014], [.028, .029, .041, .040], 20)]
        for j, (y, l, cu) in enumerate(((.031, .074, .30), (.011, .083, .42), (-.010, .078, .52), (-.029, .062, .62))):
            p, a, Q, R = V3((s * .003, y, -.080)), .10 + cu * .3, [], []
            for f, r in ((0, .0105), (.42, .0092), (.46, .0098), (.74, .0082), (.78, .0086), (1., .0062)):
                Q.append(p.copy())
                R.append(r)
                d = V3((-s * math.sin(a), y * .7, -math.cos(a))).normalized()
                st = {0: .42, .42: .04, .46: .28, .74: .04, .78: .22, 1.: 0}[f]
                p = p + d * l * st
                a += cu * (.55 if st < .1 else .12)
            P.append(flesh(Q, R, R, 14, 4))
        P.append(flesh([(0, .022, -.018), (-s * .006, .046, -.044), (-s * .012, .055, -.070), (-s * .015, .058, -.094)], [.013, .0125, .0105, .0075], [.014, .013, .011, .008], 14))
        self.fuse(P, "hand_skin", .0024, 4, self.M["skin"], e)
        return e

    def shoe(self, s):
        """1750 年代的扣帶鞋：方頭微翹、紅跟、大銀扣、鞋舌。踝關節在原點上方 .105。"""
        e = bpy.data.objects.new("shoe", None)
        bpy.context.scene.collection.objects.link(e)
        e.parent = self.root
        up = flesh([(0, -.060, .066), (0, -.040, .070), (0, .0, .070), (0, .055, .052), (0, .110, .037), (0, .165, .028), (0, .200, .026)], [.022, .032, .037, .041, .047, .042, .022], [.022, .034, .038, .034, .026, .018, .011], 32)
        col = flesh([(0, -.018, .06), (0, -.016, .100), (0, -.016, .122)], [.038, .036, .038], [.050, .047, .049], 28)

        def cut(o):
            V, N = C.arrays(o)
            fl = .030 * nss(V[:, 1], .02, -.05) + .003                                          # 鞋底：跟高、前掌貼地
            V[:, 2] = np.maximum(V[:, 2], fl + .004)
            o.data.vertices.foreach_set("co", V.ravel())
            o.data.update()
        self.fuse([up, col], "upper", .0035, 4, self.M["shoe"], e, cut)
        n = 40
        def outline(k):
            y = -.075 + .285 * k
            return y, np.interp(k, [0, .06, .25, .5, .72, .92, 1], [.012, .030, .038, .040, .050, .040, .012])
        V = []
        for z in (0, 1):
            for sd in (-1, 1):
                for k in range(n):
                    y, w = outline(k / (n - 1))
                    fl = .030 * float(nss(np.array(y), .02, -.05))
                    V.append((sd * w * 1.05, y, fl + (.0135 if z else .002)))
        F = []
        for z in (0, 1):
            F += [(z * 2 * n + k, z * 2 * n + k + 1, z * 2 * n + n + k + 1, z * 2 * n + n + k) for k in range(n - 1)]
        for sd in (0, 1):
            F += [(sd * n + k, sd * n + k + 1, 2 * n + sd * n + k + 1, 2 * n + sd * n + k) for k in range(n - 1)]
        self.attach(obj("sole", V, F, None), e, self.M["shoe"])
        he = self.attach(flesh([(0, -.048, .036), (0, -.050, .018), (0, -.052, .001)], [.034, .027, .032], [.032, .025, .031], 24), e, self.M["red"])
        V_ = C.arrays(he)[0]
        V_[:, 2] = np.clip(V_[:, 2], .0015, .036)                                                 # 跟底和跟頂切平，不要圓球
        he.data.vertices.foreach_set("co", V_.ravel())
        B = []
        for x, y, w, h in ((0, 0, .034, .025),):
            for (a, b) in (((-w, -h), (w, -h)), ((w, -h), (w, h)), ((w, h), (-w, h)), ((-w, h), (-w, -h)), ((-w, 0), (w, 0))):
                B.append(flesh([(a[0], a[1], -.10 * a[0] ** 2 * 60), (.5 * (a[0] + b[0]), .5 * (a[1] + b[1]), 0), (b[0], b[1], -.10 * b[0] ** 2 * 60)], [.0042] * 3, [.0042] * 3, 10, 3))
        for q in B:
            q.matrix_world = Matrix.Translation((0, .072, .098)) @ Matrix.Rotation(-.48, 4, "X")
            bpy.context.view_layer.update()
            q.data.transform(q.matrix_world)
            q.matrix_world = Matrix.Identity(4)
            self.attach(q, e, self.M["silver"])
        T = [((x * .026) * (1 - .2 * abs(z)), .050 - .012 * z - .006 * x * x, .112 + .045 * z) for z in np.linspace(-.6, .35, 8) for x in np.linspace(-1, 1, 9)]
        t = self.attach(obj("tongue", T, [(i * 9 + j, i * 9 + j + 1, i * 9 + 10 + j, i * 9 + 9 + j) for i in range(7) for j in range(8)]), e, self.M["shoe"])
        md = t.modifiers.new("s", "SOLIDIFY")
        md.thickness = .004
        return e

    def button(self):
        return self.attach(ball((0, 0, 0), (.0105, .0105, .0055), 18), self.root, self.M["gold"])

    def face(self):
        """頭部，原點在寰椎，+Y 朝前；身高 1/7 是臉，鼻子佔臉三分之一（原文比例）。"""
        F = flesh
        P = [ball((0, -.012, .118), (.073, .092, .080), 40),
             F([(0, .046, .168), (0, .060, .130), (0, .058, .092), (0, .052, .058), (0, .048, .022), (0, .050, -.006)], [.050, .062, .060, .052, .042, .026], [.030, .034, .036, .036, .034, .022], 32),
             F([(.050, -.010, .052), (.046, .022, .022), (.026, .055, .002), (0, .066, -.004)], [.018, .018, .016, .017], [.024, .021, .017, .016], 18), F([(-.050, -.010, .052), (-.046, .022, .022), (-.026, .055, .002), (0, .066, -.004)], [.018, .018, .016, .017], [.024, .021, .017, .016], 18),
             ball((.040, .052, .082), (.024, .021, .024)), ball((-.040, .052, .082), (.024, .021, .024)), flesh([(.056, -.004, .078), (.050, .022, .056), (.034, .048, .036), (.016, .064, .022)], [.017, .018, .020, .018], [.030, .032, .028, .022], 20), flesh([(-.056, -.004, .078), (-.050, .022, .056), (-.034, .048, .036), (-.016, .064, .022)], [.017, .018, .020, .018], [.030, .032, .028, .022], 20),
             F([(0, .076, .138), (0, .092, .116), (0, .103, .092), (0, .1135, .071), (0, .104, .058)], [.0110, .0100, .0110, .0135, .010], [.012, .013, .013, .012, .009], 18), ball((.0145, .101, .059), (.0085, .0115, .0085)), ball((-.0145, .101, .059), (.0085, .0115, .0085)),
             F([(-.046, .070, .126), (0, .086, .130), (.046, .070, .126)], [.010, .010, .010], [.011, .012, .011], 14),
             ball((0, .083, .035), (.027, .016, .0125)), ball((0, .083, .0205), (.024, .017, .0125)), flesh([(.060, .022, .140), (.060, .036, .112), (.052, .044, .086)], [.016, .017, .018], [.030, .026, .024], 18), flesh([(-.060, .022, .140), (-.060, .036, .112), (-.052, .044, .086)], [.016, .017, .018], [.030, .026, .024], 18), ball((0, .082, -.004), (.018, .014, .014)),
             F([(0, -.016, .06), (0, -.018, .0), (0, -.026, -.06), (0, -.034, -.12)], [.052, .050, .052, .060], [.056, .053, .054, .060], 30)]
        for s in (-1, 1):
            P.append(F([(s * .073, -.012, .108), (s * .083, -.020, .112), (s * .082, -.022, .090), (s * .074, -.012, .066)], [.007, .008, .008, .007], [.012, .015, .012, .009], 14))

        def sculpt(o):
            from craft_people import calm
            V, N = C.arrays(o)
            V = calm(o, V, lambda x, y, z: 1 - np.maximum.reduce([                                 # 額、頰、下顎先抹平，眼鼻口留著，再刻五官
                nss(y, .072, .086) * np.exp(-((x / .022) ** 4 + ((z - .084) / .040) ** 4)), np.exp(-(((x - .0315) / .021) ** 4 + ((z - .1105) / .016) ** 4)) * nss(y, .035, .055),
                np.exp(-((x / .032) ** 4 + ((z - .028) / .015) ** 4)) * nss(y, .055, .070), nss(x, .066, .074) * nss(y, .010, -.004), nss(z, -.01, -.03)]), 70)
            o.data.vertices.foreach_set("co", V.ravel())
            o.data.update()
            V, N = C.arrays(o)
            L = [((.030, .084, .1065), (.034, .080, .1065), .0165, -.0135, .15), ((.016, .092, .110), (.050, .070, .110), .008, -.004, 0),           # 眼窩
                 ((.021, .097, .056), (.034, .076, .026), .006, -.0014, 0), ((.0, .104, .046), (0, .098, .040), .0045, -.0028, 0),                      # 法令紋、人中
                 ((.0135, .112, .057), (.0145, .107, .056), .0045, -.006, 0), ((.0205, .101, .067), (.0195, .096, .056), .004, -.003, 0),              # 鼻孔、鼻翼溝
                 ((0, .096, .010), (.012, .092, .010), .010, -.0045, 0), ((.055, .045, .060), (.052, .050, .040), .018, -.0015, 0),                      # 頦唇溝、臉頰凹
                 ((.082, -.016, .104), (.080, -.018, .084), .0055, -.0060, .3)]
            V = C.muscles(V, N, L)
            x, y, z = np.abs(V[:, 0]), V[:, 1], V[:, 2]
            fr = nss(y, .055, .078)
            lz = .0280 - .0022 * np.cos(np.clip(x / .026, 0, 1) * math.pi * 1.5)
            V += N * (-.0055 * np.exp(-((z - lz) / .0016) ** 2) * nss(x, .031, .024) * fr)[:, None]
            self.lipA = np.exp(-(((z - lz) / (.0072 * np.sqrt(np.clip(1 - (x / .029) ** 2, .02, 1)))) ** 2) ** 2) * nss(x, .030, .025) * nss(y, .080, .088)
            self.blushA = .55 * np.exp(-(((x - .045) / .018) ** 2 + ((z - .068) / .017) ** 2)) * fr + .55 * np.exp(-((x / .018) ** 2 + ((z - .062) / .014) ** 2)) * nss(y, .095, .11)
            self.beardA = nss(z, .055, .035) * nss(y, .0, .03) * nss(z, -.03, -.01)
            bz = .1300 + .0035 * np.sin(np.clip((x - .012) / .042, 0, 1) * math.pi) - .0045 * np.clip((x - .036) / .02, 0, 1)
            self.browA = np.exp(-((z - bz) / (.0042 - .0018 * np.clip((x - .02) / .035, 0, 1))) ** 4) * nss(x, .010, .015) * nss(x, .057, .050) * nss(y, .05, .065)
            V += N * (self.browA * .0016 + self.lipA * .0012)[:, None]
            o.data.vertices.foreach_set("co", V.ravel())
            o.data.update()
        o = self.fuse(P, "face", .0026, 15, self.M["skin"], self.head, sculpt)
        for n in ("lip", "blush", "beard", "brow"):
            o.data.attributes.new(n, "FLOAT", "POINT").data.foreach_set("value", getattr(self, n + "A").astype("f"))
        self.face_o = o
        white, iris, pup = G.flat("m_eye", (.74, .70, .66), .12, coat=.7), G.flat("m_iris", (.10, .17, .20), .10, coat=.8), G.flat("m_pup", (.004, .004, .005), .06, coat=.8)
        gl = G.flat("m_glint", (1, 1, 1), .2)
        b = next(n for n in gl.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (.9, .95, 1, 1), 1.2
        self.eyes, self.lids = [], []
        for s in (-1, 1):
            c = V3((s * .0315, .0735, .1065))
            e = bpy.data.objects.new("eye", None)
            bpy.context.scene.collection.objects.link(e)
            e.parent, e.location = self.head, c
            self.attach(ball((0, 0, 0), (.0132, .0132, .0132), 32), e, white)
            for rr, dd, m in ((.0062, .0122, iris), (.0028, .01305, pup)):
                self.attach(ball((0, dd - .0012, 0), (rr, .0021, rr), 28), e, m)
            self.attach(ball((s * .002, .0140, .0026), (.0010, .0006, .0011), 10), e, gl)
            self.eyes.append(e)
            for a0, a1, up in ((-105, -30, False), (9, 118, True)):
                W = [(.0142 * math.cos(p) * 1.12, .0142 * math.sin(p) * math.cos(g), .0142 * math.sin(p) * math.sin(g)) for g in np.radians(np.linspace(a0, a1, 9)) for p in np.linspace(.02, math.pi - .02, 22)]
                o = self.attach(obj("lid", W, [(i * 22 + j, i * 22 + j + 1, i * 22 + 23 + j, i * 22 + 22 + j) for i in range(8) for j in range(21)]), self.head, self.M["skin"])
                o.location = c
                md = o.modifiers.new("s", "SOLIDIFY")
                md.thickness, md.offset = .0022, 1
                if up:
                    self.lids.append(o)

    def hair(self):
        """往後梳的頭髮＋耳上一對捲＋腦後束起的髮辮和黑緞帶。"""
        S = []
        rng = np.random.default_rng(3)
        for i in range(460):
            f = rng.uniform(-1, 1)
            a = f * 1.95
            x0, z0 = .078 * math.sin(a) * 1.02, .118 + .088 * math.cos(a)
            y0 = .070 - .075 * abs(f) ** 2.2 + rng.normal(0, .003)
            r = rng.uniform(.0028, .0050)
            P = [(x0 * .90, y0, z0 * 1.0 - .004), (x0 * 1.05, y0 - .035, z0 + .009), (x0 * 1.04, -.060, z0 + .002), (x0 * .72, -.105, .118 + (z0 - .118) * .62), (x0 * .22, -.118, .072 + (z0 - .118) * .10)]
            S.append(flesh(P, [r * .3, r, r * 1.05, r, r * .7], [r * .3, r * .7, r * .7, r * .7, r * .6], 7, 5))
        for s in (-1, 1):
            for j, z in enumerate((.104, .078)):
                Q = [(s * (.080 + .011 * math.cos(q)), -.012 - .030 + .060 * q / (TAU * 2.6), z + .0135 * math.sin(q)) for q in np.linspace(0, TAU * 2.6, 24)]
                S.append(flesh(Q, [.005] + [.0095] * 22 + [.005], [.004] + [.0060] * 22 + [.004], 8, 2))
        bpy.ops.object.select_all(action="DESELECT")
        for o in S:
            o.select_set(True)
        bpy.context.view_layer.objects.active = S[0]
        bpy.ops.object.join()
        self.attach(S[0], self.head, self.M["hair"])
        self.queue = Loft("queue", 26, 18, self.M["hair"], self.root, L=.3, W=.1)
        black = G.flat("m_ribbon", (.010, .010, .013), .35, .3)
        self.bow = bpy.data.objects.new("bow", None)
        bpy.context.scene.collection.objects.link(self.bow)
        self.bow.parent = self.head
        self.bow.location = (0, -.122, .066)
        for s in (-1, 1):
            Q = [(0, 0, 0), (s * .024, -.006, .016), (s * .048, -.008, .012), (s * .046, -.006, -.010), (s * .022, -.004, -.006), (0, 0, 0)]
            self.attach(flesh(Q, [.004, .010, .012, .011, .008, .004], [.002] * 6, 10, 4), self.bow, black)
            self.attach(flesh([(0, 0, 0), (s * .012, -.008, -.035), (s * .020, -.006, -.075)], [.005, .009, .011], [.0016] * 3, 10, 4), self.bow, black)

    def tricorne(self):
        n, m = 14, 120
        V = []
        for i in range(n):
            f = i / (n - 1)
            for j in range(m):
                a = j * TAU / m + math.pi / 2                                                    # 尖角朝前
                corner = (.5 + .5 * math.cos(3 * (a - math.pi / 2))) ** 1.3
                r = .083 + (.078 + .046 * corner) * f
                up = (1 - corner) ** 1.1
                th = 1.32 * up * nss(np.array(f), .10, .55)
                rr = .083 + (r - .083) * math.cos(th * .95) * (1 - .10 * up)
                V.append((rr * math.cos(a) * .98, rr * math.sin(a) * 1.10 - .008, .176 + (r - .083) * math.sin(th) + .010 * math.sin(3 * a) * f))
        F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n - 1) for j in range(m)]
        o = self.attach(obj("brim", V, F), self.head, self.M["hat"])
        md = o.modifiers.new("s", "SOLIDIFY")
        md.thickness, md.offset = .004, 0
        E = [V[(n - 1) * m + j] for j in range(m)] + [V[(n - 1) * m]]
        self.attach(flesh(E, [.0040] * len(E), [.0040] * len(E), 8, 2), self.head, self.M["gold"])
        self.attach(flesh([(0, -.008, .168), (0, -.008, .200), (0, -.010, .236), (0, -.010, .250)], [.083, .083, .074, .040], [.091, .091, .082, .046], 40), self.head, self.M["hat"])
        for r in (.014, .009):
            self.attach(ball((.082, .036, .222), (.004, r, r), 16), self.head, self.M["silver" if r < .01 else "red"])

    def neckwear(self):
        """領巾、胸前蕾絲（跟著胸口）、鑽石項鍊（原文：用它的鑽石當顯微鏡）。"""
        e = self.bust = bpy.data.objects.new("bust", None)
        bpy.context.scene.collection.objects.link(e)
        e.parent = self.root
        st = Loft("stock", 12, 60, self.M["linen"], e, L=.08, W=.4)
        a = st.v * TAU
        z = -.012 + .070 * st.u
        r = .073 - .010 * st.u + .0030 * np.sin(z * 420 + 2 * np.sin(a * 2))
        st.set(np.stack([r * np.sin(a), r * np.cos(a) * 1.02 - .014 - .10 * (z - .02) * 0, z], -1))
        self.jab = []
        for j in range(3):
            lo = Loft("jabot", 22, 110, self.M["linen"], e, False, L=.06, W=.3)
            u, v = lo.u, lo.v * 2 - 1
            w = (.018 + .036 * u ** .7) * (1 - .14 * j)
            fold = np.sin(v * 10.5 + 1.7 * j + .9 * np.sin(v * 3)) * (.002 + .0085 * u) + .0016 * u ** 4 * np.sin(v * 70)
            lo.set(np.stack([v * w + .004 * np.sin(u * 3 + j), .094 + .007 * (2 - j) + .010 * (1 - v * v) + fold + .012 * np.sin(u * 2.2), .004 - .022 * j - (.050 + .010 * j) * u - .006 * v * v * u + .0022 * np.sin(v * 21) * u ** 3], -1), .35 - fold * 40)
            self.jab.append(lo)
        k = G.Nodes("m_dia")
        for n, v in (("Base Color", (.86, .93, 1, 1)), ("Roughness", .02), ("Metallic", 1.), ("Coat Weight", 1.), ("Specular IOR Level", 1.)):
            k.b.inputs[n].default_value = v
        k.b.inputs["Emission Color"].default_value, k.b.inputs["Emission Strength"].default_value = (.7, .85, 1, 1), .10
        rng = np.random.default_rng(1)
        self.gems = []
        for i in range(19):
            f = i / 18 * 2 - 1
            r_ = .0088 + .0085 * (1 - abs(f)) ** 1.1 * rng.uniform(.85, 1.1)
            V = [(0, 0, -1.)] + [(math.cos(q), math.sin(q), -.12) for q in np.arange(10) * TAU / 10] + [(.62 * math.cos(q + .3), .62 * math.sin(q + .3), .38) for q in np.arange(10) * TAU / 10]
            Fc = [(0, 1 + (j + 1) % 10, 1 + j) for j in range(10)] + [(1 + j, 1 + (j + 1) % 10, 11 + j) for j in range(10)] + [(11 + j, 1 + (j + 1) % 10, 11 + (j + 1) % 10) for j in range(10)] + [tuple(range(11, 21))]
            g = bpy.data.objects.new("gem", None)
            bpy.context.scene.collection.objects.link(g)
            g.parent = self.root
            self.attach(obj("dia", V, Fc, None, False), g, k.m)
            self.attach(flesh([(1.02 * math.cos(q), 1.02 * math.sin(q), -.10) for q in np.linspace(0, TAU, 17)], [.13] * 17, [.13] * 17, 8, 1), g, self.M["gold"])
            self.gems.append((g, f, r_))

    def drape(self):
        """項鍊躺在背心表面上：兩端鑽進外套領子底下，中間垂到胸口。"""
        P = self.vestP
        n, m, _ = P.shape
        for g, f, r_ in self.gems:
            v = (f * .118) % 1 * m
            z = .075 + .100 * (1 - abs(f) ** 1.7)
            i, j = z * (n - 1), int(v)
            a, w = int(i), v - int(v)
            q = lambda y, x: P[min(n - 1, y), x % m]
            p = (q(a, j) * (1 - w) + q(a, j + 1) * w) * (1 - (i - a)) + (q(a + 1, j) * (1 - w) + q(a + 1, j + 1) * w) * (i - a)
            nn = np.cross(q(a + 2, j) - q(a - 1, j), q(a, j + 3) - q(a, j - 3))
            nn /= np.linalg.norm(nn)
            nn = nn if nn[1] > 0 else -nn
            g.matrix_basis = Matrix.Translation(p + nn * r_ * .62) @ V3(nn).to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Scale(r_, 4)

    # ---------------- 動作
    def foot(self, s, t):
        """腳：著地繞腳跟轉、放平、再繞前掌翻起；支點釘在地面。回傳 (踝, 俯仰)。"""
        p = (t * self.freq - self.PH[s]) % 1
        y, z, on = C.foot(p, self.duty, self.speed, self.freq, .060, .035)
        q = p - 1 if p > .8 else p
        a = .34 * (1 - ss(q, -.03, .10)) * ss(q, -.20, -.04) - .98 * ss(p, .36, .625) * (1 - ss(p, .625, .84))
        b = nss(np.array(a), -.02, .02)
        R = Matrix.Rotation(a, 3, "X")
        o = V3((s * .078, y, z))
        heel, ballp = o + self.HEEL + R @ (self.ANK - self.HEEL), o + self.BALL + R @ (self.ANK - self.BALL)
        return ballp.lerp(heel, float(b)), a

    def bodypose(self, t):
        w = TAU * self.freq * t
        D = dict(pel=V3((.034 * math.sin(w - TAU * .02), 0, self.HIP + .023 * math.cos(2 * w - TAU * .60) - .018)), pyaw=.21 * math.cos(w - .25), proll=.090 * math.sin(w - .1),
                 cyaw=-.23 * math.cos(w - .55), croll=-.03 * math.sin(w - .4), lean=-.060 + .022 * math.cos(2 * w - .8))
        look = math.sin(t * .55)
        D["hyaw"], D["hpit"] = .30 * look + .05 * math.sin(w), -.20 - .12 * math.sin(t * .55 + 1.1) + .02 * math.cos(2 * w - 1.6)
        return D

    def rig(self, t):
        D = self.bodypose(t)
        J = {}
        Rp = Matrix.Rotation(D["pyaw"], 3, "Z") @ Matrix.Rotation(D["proll"], 3, "Y")
        Rc = Matrix.Rotation(D["cyaw"], 3, "Z") @ Matrix.Rotation(D["croll"], 3, "Y") @ Matrix.Rotation(D["lean"], 3, "X")
        J["Rp"], J["Rc"], J["pel"] = Rp, Rc, D["pel"]
        base = D["pel"] + V3((0, 0, .10))
        up = lambda v: base + Rc @ (V3(v) - V3((0, 0, self.HIP + .10)))
        J["up"] = up
        for s in (-1, 1):
            H = D["pel"] + Rp @ V3((s * .088, 0, 0))
            A, a = self.foot(s, t)
            K, A2, r = G.ik2(H, A, self.L1, self.L2, V3((s * .10, 1, 0)))
            self.stretch = max(self.stretch, r)
            J["leg", s] = (H, K, A, a)
            S = up((s * self.SH[0], self.SH[1], self.SH[2]))
            w = TAU * (self.freq * t - self.PH[s])
            sw, el = -.42 * math.cos(w - .18) - .02, .42 + .20 * (.5 - .5 * math.cos(w - .75))
            d1 = Rc @ V3((s * .17, math.sin(sw), -math.cos(sw))).normalized()
            d2 = Rc @ V3((s * .04, math.sin(sw + el), -math.cos(sw + el))).normalized()
            E = S + d1 * self.A1
            J["arm", s] = (S, E, E + d2 * self.A2, d2)
        n0 = up((0, -.012, 1.535))
        J["neck"] = n0
        J["head"] = (n0 + Rc @ V3((0, .010, .055)), Matrix.Rotation(D["hyaw"], 3, "Z") @ Matrix.Rotation(D["hpit"], 3, "X"))
        return J

    def limb(self, L, P, T, s, r, side, folds, squash=None):
        """把一圈圈斷面放到路徑上；folds(s, 角度) 給位移。"""
        X = np.array(side, float) - T * (T @ np.array(side, float))[:, None]
        X /= np.linalg.norm(X, axis=1)[:, None]
        Y = np.cross(T, X)
        a = L.v * TAU
        d = folds(s[:, None], a)
        rx, ry = (r[:, None] + d), (r[:, None] * (squash[:, None] if squash is not None else 1.) + d)
        L.set(P[:, None] + X[:, None] * (np.cos(a) * rx)[..., None] + Y[:, None] * (np.sin(a) * ry)[..., None], .5 - d / .012)
        return X, Y

    def update(self, t):
        J = self.rig(t)
        for s in (-1, 1):
            H, K, A, a = J["leg", s]
            P, T, q = path(H + V3((0, 0, .05)), K, A, 124, .12)
            bend = math.acos(max(-1, min(1, (K - H).normalized().dot((A - K).normalized()))))
            i = 74
            kn = np.linalg.norm(np.array(K) - np.array(H)) + .05
            r = np.interp(q[:i], [0, .10, .25, kn - .08, kn, kn + .05, kn + .10], [.098, .098, .088, .066, .061, .058, .050])
            f = lambda S, an: .0022 * puff(S * 44 + 2.6 * np.sin(an * 2 + s) + S * 34 * np.cos(an + 1)) * (1 + 1.6 * bend * np.exp(-((S - kn) / .07) ** 2)) + .004 * np.sin(an * 5 + S * 9) * np.exp(-((S - .1) / .15) ** 2)
            self.limb(self.leg_[s], P[:i], T[:i], q[:i], r, (1, 0, 0), f)
            self.thigh[s] = (P[:i], T[:i], r)
            j = 124 - 50
            j0 = max(0, i - 3)
            Pc, Tc, qc = P[-50:], T[-50:], q[-50:] - kn
            L2 = q[-1] - kn
            rc = np.interp(qc / L2, [-.1, .05, .16, .32, .5, .72, .9, 1.0], [.046, .046, .049, .053, .046, .032, .0275, .031])
            ca = lambda S, an: .017 * np.maximum(0, np.sin(an) * -1) ** 2 * np.exp(-((S / L2 - .30) / .17) ** 2) + .0012 * puff(S * 150 + np.sin(an * 2)) * np.exp(-((S / L2 - .93) / .10) ** 2) * 2.2 + .0008 * np.cos(an * 40)
            self.limb(self.calf[s], Pc, Tc, qc, rc, (1, 0, 0), ca)
            k = [int(np.abs(q - (kn + z)).argmin()) for z in (.078, .084, .090, .096, .102)]
            self.limb(self.garter[s], P[k], T[k], q[k], np.array([.050, .0605, .0615, .0605, .049]), (1, 0, 0), lambda S, an: 0 * an + S * 0)
            sh = self.shoes[s]
            R = Matrix.Rotation(a, 3, "X") @ Matrix.Rotation(-s * .10, 3, "Z")
            sh.matrix_basis = Matrix.Translation(A - R @ self.ANK) @ R.to_4x4()
            # 手臂
            S, E, W, d2 = J["arm", s]
            P, T, q = path(S + (S - E).normalized() * .035 + J["Rc"] @ V3((-s * .012, 0, 0)), E, W - d2 * .03, 78, .20)
            be = math.acos(max(-1, min(1, (E - S).normalized().dot(d2))))
            el = self.A1 + .035
            r = np.interp(q, [0, .006, .016, .032, .060, .10, .20, el, el + .10, q[-1]], [.004, .026, .042, .055, .062, .063, .057, .051, .047, .049])
            inn = J["Rc"] @ V3((0, 1, 0))
            f = lambda S_, an: .0052 * puff(S_ * 52 + 1.3 * np.sin(an + s) + .8 * np.sin(2 * an)) * (.55 + 1.9 * be * np.exp(-((S_ - el) / .075) ** 2) + .7 * np.exp(-((S_ - .10) / .05) ** 2)) * nss(S_, .02, .07)
            side = np.array(J["Rc"] @ V3((1, 0, 0)))
            self.limb(self.sleeve[s], P, T, q, r, side, f)
            dn = np.array(d2)
            wr = np.array(W)
            for L, z0, z1, r0, r1, fo in ((self.cuffs[s], -.125, -.012, .057, .078, lambda S_, an: .0016 * np.sin(an * 4 + 1)), (self.lace[s], -.018, .040, .036, .056, None)):
                zz = np.linspace(z0, z1, L.n)
                if fo is None:
                    fo = lambda S_, an: .0085 * np.sin(an * 11 + 3 * np.sin(an)) * np.clip((S_ + .018) / .058, 0, 1)
                self.limb(L, wr + dn * zz[:, None], np.repeat(dn[None], L.n, 0), zz, np.linspace(r0, r1, L.n), side, fo, np.full(L.n, 1.12))
            h = self.hands[s]
            Z = -d2
            Yh = (J["Rc"] @ V3((0, 1, .25)))
            Yh = (Yh - Z * Yh.dot(Z)).normalized()
            Xh = Yh.cross(Z)
            h.matrix_basis = Matrix.Translation(W) @ Matrix((Xh, Yh, Z)).transposed().to_4x4()
        self.torso(t, J)
        n, R = J["head"]
        self.head.matrix_basis = Matrix.Translation(n) @ R.to_4x4()
        self.bust.matrix_basis = Matrix.Translation(J["neck"]) @ J["Rc"].to_4x4()
        g = .16 * math.sin(t * .55 + .5)
        bl = sum(math.exp(-((t % 4.3 - b) / .06) ** 2) for b in (1.1, 3.4, 3.66))
        for e in self.eyes:
            e.rotation_euler = (-.10, 0, g)
        for l_ in self.lids:
            l_.rotation_euler = (-.95 * bl, 0, 0)
        # 髮辮：掛在頭後，慢半拍
        q0 = n + R @ V3((0, -.120, .064))
        u = self.queue.u[:, 0]
        sw = self.queue_f(t)
        bk = np.array(J["Rc"] @ V3((0, -1, 0)))
        P = np.array(q0) + np.outer(u, [0, 0, -.245]) + np.outer(.030 * np.sin(u * 2.6) + .016 * u, bk) + np.outer(.030 * sw * u ** 1.6, np.array(J["Rc"] @ V3((1, 0, 0))))
        T = np.gradient(P, axis=0)
        T /= np.linalg.norm(T, axis=1)[:, None]
        self.limb(self.queue, P, T, u, .0165 * (1 - .45 * u ** 2) * (1 - .6 * nss(u, .93, 1.)), (1, 0, 0), lambda S_, an: .0028 * np.sin(an * 6 + S_ * 26))
        self.ground_fx(t)

    TOR = [(1.545, .060, .062, -.014), (1.520, .098, .072, -.012), (1.492, .150, .086, -.008), (1.455, .186, .098, 0), (1.36, .186, .118, .006), (1.24, .166, .118, .008), (1.12, .150, .112, .010), (1.02, .160, .120, .008), (.93, .178, .132, .004), (.84, .188, .140, .004), (.76, .196, .146, .004)]

    def torso(self, t, J):
        up, base, Rp, Rc = J["up"], J["pel"], J["Rp"], J["Rc"]
        z_, w_, d_, c_ = (np.array(v) for v in zip(*self.TOR[::-1]))
        Rpn, Rcn, b0 = np.array(Rp), np.array(Rc), np.array(base)
        co = b0 + np.array([0, 0, .10])

        def place(x, y, z):
            """胸腔跟著上半身轉、下襬跟著骨盆轉，腰間平滑過渡。"""
            k = nss(z, 1.00, 1.24)[..., None]
            P = np.stack([x, y, z - self.HIP], -1)
            hi = np.stack([x, y, z - self.HIP - .10], -1) @ Rcn.T + co
            return (P @ Rpn.T + b0) * (1 - k) + hi * k
        # 背心
        L = self.vest
        z = 1.545 - .765 * L.u
        a = L.v * TAU
        w, d, c = (np.interp(z, z_, q) for q in (w_, d_, c_))
        fr = np.cos(a)
        belly = .012 * np.maximum(0, fr) ** 2 * np.exp(-((z - 1.10) / .12) ** 2)
        f = .0030 * puff(z * 70 + 2.2 * np.sin(a)) * np.exp(-((z - 1.08) / .10) ** 2) + .010 * np.sin(a * 7) * nss(z, .98, .80)
        ex = 2.5
        sx, sy = np.sign(np.sin(a)) * np.abs(np.sin(a)) ** (2 / ex), np.sign(fr) * np.abs(fr) ** (2 / ex)
        P = place((w - .010 + f) * sx, (d - .008 + belly + f) * sy + c, z)
        P = self.drape_over(P, a, Rpn, .014, nss(z, 1.10, 1.02), True)
        L.set(P, .5 - f / .010)
        self.vestP = P
        self.drape()
        # 外套
        L = self.coat
        u, v = L.u, L.v * 2 - 1                                                                   # v −1…1：從右前襟繞過背到左前襟
        z = 1.530 - .985 * u
        op = np.interp(z, [.545, .80, 1.05, 1.25, 1.42, 1.53], [.78, .62, .50, .58, .62, .50])    # 前襟張開的角度
        a = math.pi + v * (math.pi - op)                                                         # 0＝前、π＝背
        w, d, c = (np.interp(z, z_, q) for q in (w_, d_, c_))
        sk = np.clip((1.02 - z) / .475, 0, 1)
        flare = .150 * sk ** 1.15
        side = np.exp(-((np.abs(np.abs(v) - .47)) / .13) ** 2)
        pleat = sk ** .8 * (.024 * side * np.sin(v * 118) + .013 * np.sin(v * 25 + 1.2 * np.sin(v * 6) + .6) + .006 * np.sin(v * 61 + 3 * u))
        f = .0042 * puff(z * 46 + 3.0 * np.sin(a * 1.5) + 1.2 * v) * np.exp(-((z - 1.10) / .13) ** 2) + .0030 * puff(z * 38 + 6 * v) * nss(z, 1.2, 1.35)
        ex = 2.5 - .5 * sk
        s_, k_ = np.sin(a), np.cos(a)
        sx, sy = np.sign(s_) * np.abs(s_) ** (2 / ex), np.sign(k_) * np.abs(k_) ** (2 / ex)
        g = .012 + flare + pleat + f
        lapel = .010 * nss(np.abs(v), .90, 1.) * nss(z, .9, 1.1)
        x, y = (w + g) * sx, (d + g * .9 + lapel) * sy + c - .030 * sk ** 1.5
        P = place(x, y, z)
        # 下襬：被大腿頂開（晚一點的姿勢）、整片往後和左右甩
        J2 = self.rig(t - .14)
        m = nss(z, 1.0, .80)
        P = self.push(P, J2, .122, m)
        lg = self.lag(t)
        wv = sk ** 1.6
        P[..., 1] += -.030 * wv + .046 * wv * np.sin(TAU * (2 * self.freq * t) - 2.4 * sk + v * 2.2)
        P[..., 0] += .105 * wv * lg + .016 * wv * np.sin(TAU * self.freq * t * 2 + v * 7 - 2 * sk)
        P = self.drape_over(P, a, Rpn, .026, nss(z, 1.12, 1.02), False)                              # 甩完再檢查一次，最後的位置才不會插進腿裡
        vis = pleat + f
        L.set(P, .5 - vis / .030)
        # 扣子：背心前中一排、外套左襟一排
        i = 0
        for q in np.linspace(.13, .80, 13):
            r = int(q * (self.vest.n - 1))
            p, p2 = self.vestP[r, 0], self.vestP[min(r + 2, self.vest.n - 1), 0]
            self._btn(i, p, np.array(Rc @ V3((0, 1, .1))), .72)
            i += 1
        for q in np.linspace(.14, .74, 13):
            r = int(q * (L.n - 1))
            c0, c1 = P[r, -7], P[r, -11]
            n = np.cross(P[r + 1, -7] - P[r - 1, -7], c1 - c0)
            n /= np.linalg.norm(n) + 1e-9
            n = n if n[1] > 0 else -n
            self._btn(i, c0 + n * .004, n, 1.25)
            i += 1

    def _btn(self, i, p, n, s):
        o = self.btn[i]
        o.matrix_basis = Matrix.Translation(p) @ V3(n).to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Scale(s, 4)

    def push(self, P, J, r, mask):
        """布料不能穿進大腿：離大腿中心線不到 r 的點往外推（平滑），兩腿都做。"""
        for s in (-1, 1):
            H, K = np.array(J["leg", s][0]), np.array(J["leg", s][1])
            A = np.array(J["leg", s][2])
            for a, b, rr in ((H, K, r), (K, K + (A - K) * .5, r * .86)):
                ab = b - a
                u = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
                q = P - a - u[..., None] * ab
                d = np.linalg.norm(q, axis=-1)
                need = np.log1p(np.exp((rr - d) / .012)) * .012
                P = P + q / (d[..., None] + 1e-6) * (need * mask)[..., None]
        return P

    def drape_over(self, P, a, Rpn, gap, mask, wrap):
        """布蓋在大腿外面：每一點沿「身體往外」的方向移到腿的表面外 gap。往最近的方向推會推到腿的背面（布被咬掉一塊），所以方向固定往外；
        再把推出去的量往旁邊攤開，布才像被膝蓋撐起的帳篷，不是一個洞。"""
        D = np.stack([np.sin(a), np.cos(a), 0 * a], -1) @ Rpn.T
        out = np.zeros(P.shape[:2])
        for A_, T_, r_ in self.thigh.values():
            for i in range(0, len(A_), 2):                                                           # 腿＝一串薄圓盤，照實際的斷面半徑
                if i + 2 >= len(A_):
                    break
                q = P - A_[i]
                h = q @ T_[i]
                near = np.exp(-(h / .016) ** 2)
                q = q - h[..., None] * T_[i]
                d = D - (D @ T_[i])[..., None] * T_[i]
                n = np.linalg.norm(d, axis=-1) + 1e-6
                b = np.einsum("...k,...k->...", q, d) / n
                R = r_[i] + gap
                disc = R * R - (np.einsum("...k,...k->...", q, q) - b * b)
                s = np.where(disc > 0, -b + np.sqrt(np.maximum(disc, 0)), 0) / np.maximum(n, .45)
                out = np.maximum(out, np.clip(s, 0, .30) * nss(near, .25, .60))
        out = out * mask
        K = out.copy()
        for _ in range(26):                                                                         # 攤開：鄰居的平均，但不低於需要的量
            up_, dn_ = np.vstack([K[:1], K[:-1]]), np.vstack([K[1:], K[-1:]])
            if wrap:
                lf, rt = np.roll(K, 1, 1), np.roll(K, -1, 1)
            else:
                lf, rt = np.hstack([K[:, :1], K[:, :-1]]), np.hstack([K[:, 1:], K[:, -1:]])
            K = np.maximum(out, (up_ + dn_ + lf + rt) / 4)
        return P + D * K[..., None]

    def bite(self, gap=0.):
        """檢查：背心和外套（腰以下）有幾個點在大腿裡面、最深多少。"""
        res = {}
        for nm, L in (("vest", self.vest), ("coat", self.coat)):
            V = C.arrays(L.o)[0]
            deep = np.zeros(len(V))
            for A_, T_, r_ in self.thigh.values():
                d = np.linalg.norm(V[:, None] - A_[None], axis=-1)
                j = d.argmin(1)
                ok = (j > 2) & (j < len(A_) - 3)
                deep = np.maximum(deep, np.where(ok, r_[j] + gap - d.min(1), 0))
            res[nm] = (int((deep > .002).sum()), round(float(deep.max()), 4))
        return res

    def ground_fx(self, t):
        pass

    def steps(self, t):
        """最近幾步：(年齡, x, 現在的 y)。"""
        out = []
        half = self.speed * self.duty / self.freq / 2
        for s in (-1, 1):
            n = math.floor(t * self.freq - self.PH[s])
            for j in range(3):
                age = t - (n - j + self.PH[s]) / self.freq
                out.append((age, s * .078, .035 + half - self.speed * age))
        return sorted(out)

    def check(self):
        def peak(h):
            F = [self.rig(2 + i / h) for i in range(int(h / self.freq))]
            key = lambda f: {("k", s): f["leg", s][1] for s in (-1, 1)} | {("a", s): f["leg", s][2] for s in (-1, 1)} | {("w", s): f["arm", s][2] for s in (-1, 1)} | {"h": f["head"][0]}
            K = [key(f) for f in F]
            return {b: np.linalg.norm(np.diff([k[b][:] for k in K], 2, axis=0), axis=1).max() * h * h for b in K[0]}
        a, b = peak(240), peak(480)
        k = max(b, key=lambda x: b[x] / max(a[x], .5))
        slip, ref = 0., {}
        for i in range(1100):
            t = 2 + i / 240
            for s in (-1, 1):
                p = t * self.freq - self.PH[s]
                q = p % 1
                if .12 < q < .34:
                    A, _ = self.foot(s, t)
                    v = A.y + self.speed * t
                    slip = max(slip, abs(v - ref.setdefault((s, math.floor(p)), v)))
        print("TRIS CHECK 滑步 %.5f｜腿伸展 %.3f｜折點 %.2f %s｜頂 %.3f" % (slip, self.stretch, b[k] / max(a[k], .5), k, (self.rig(2.4)["head"][0].z + .25)))


# ---------------------------------------------------------------- 場景：彎曲的地球表面
def earth(a):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("space")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    k = G.Nodes.__new__(G.Nodes)
    k.N, k.L, k.m = N, L, w
    tc = N.new("ShaderNodeTexCoord").outputs["Generated"]
    sp = N.new("ShaderNodeSeparateXYZ")
    L.new(tc, sp.inputs[0])
    rp = N.new("ShaderNodeValToRGB")
    L.new(k.math("ADD", sp.outputs[2], .072), rp.inputs[0])                                       # 地平線因為地球彎曲，低於水平約 4.5 度
    cr = rp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0., (.60, .80, 1.0, 1)
    cr.elements[1].position, cr.elements[1].color = .62, (.002, .004, .012, 1)
    for q, c in ((.018, (.40, .66, 1.)), (.052, (.090, .27, .72)), (.13, (.012, .050, .20)), (.27, (.003, .008, .030))):
        cr.elements.new(q).color = (*c, 1)
    vo = N.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 130
    L.new(tc, vo.inputs["Vector"])
    st = k.math("MULTIPLY", k.rng(vo.outputs["Distance"], .035, .09, 1, 0), k.rng(sp.outputs[2], .16, .5))
    L.new(k.mix(st, rp.outputs[0], (1, 1, 1)), bg.inputs[0])
    bg.inputs[1].default_value = .85
    for nm, d, col, en, ang in (("sun", (.62, .52, .50), (1, .92, .82), 4.6, .008), ("rim", (-.70, -.62, .30), (.60, .78, 1), 1.9, .06)):
        l_ = bpy.data.lights.new(nm, "SUN")
        l_.energy, l_.color, l_.angle = en, col, ang
        o = bpy.data.objects.new(nm, l_)
        sc.collection.objects.link(o)
        o.rotation_euler = V3(d).to_track_quat("Z", "Y").to_euler()
        if nm == "sun":
            l_.specular_factor = .03                                                             # 海面的太陽倒影不要變成一根白柱
        if nm == "rim":
            l_.use_shadow = False
            l_.specular_factor = .0                                                             # 不然海面在腳下映出一大片白
    piv = bpy.data.objects.new("earth_pivot", None)
    sc.collection.objects.link(piv)
    piv.location = (0, 0, -RE - .006)
    # 球面帽：中間密
    n = 150
    g = np.linspace(-1, 1, n)
    g = np.sign(g) * np.abs(g) ** 1.9 * 60
    X, Y = np.meshgrid(g, g * 1.3, indexing="ij")
    ax, ay = X / RE, Y / RE
    P = np.stack([np.sin(ax), np.sin(ay) * np.cos(ax), np.cos(ay) * np.cos(ax)], -1)
    F = [(i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1) for i in range(n - 1) for j in range(n - 1)]
    k = G.Nodes("m_earth")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    big, md, fine = k.noise(oc, .16, 12, .60), k.noise(oc, 1.1, 10, .62), k.noise(oc, 9, 8, .65)
    h = k.math("ADD", big, k.math("MULTIPLY", k.math("SUBTRACT", md, .5), .10))
    land = k.rng(h, .535, .541)
    shelf = k.rng(h, .490, .540)
    sea = k.mix(shelf, (.006, .030, .085), (.022, .150, .185))
    ridge = k.math("ABSOLUTE", k.math("SUBTRACT", k.noise(oc, 1.9, 9, .58), .5))
    mount = k.math("MULTIPLY", k.rng(ridge, .0, .10, 1, 0), k.rng(h, .56, .63))
    ground = k.mix(k.rng(md, .35, .62), (.055, .095, .030), (.250, .185, .095))
    ground = k.mix(k.math("MULTIPLY", k.rng(fine, .35, .7), .5), ground, (.045, .055, .026))
    ground = k.mix(k.rng(k.math("ADD", mount, k.math("MULTIPLY", fine, .35)), .62, .85), ground, (.82, .84, .88))
    k.put(k.b.inputs["Base Color"], k.mix(land, sea, ground))
    k.put(k.b.inputs["Roughness"], k.rng(land, 0, 1, .24, .92))
    k.put(k.b.inputs["Specular IOR Level"], k.rng(land, 0, 1, .5, .1))
    hb = k.bump(k.math("MULTIPLY", k.math("ADD", mount, k.math("MULTIPLY", fine, .3)), land), .9, .10, k.bump(k.noise(oc, 60, 4), .05, .01))
    k.put(k.b.inputs["Normal"], hb)
    fg, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeMixShader")                       # 空氣：越靠地平線越藍白
    fg.inputs[0].default_value = (.40, .60, .88, 1)
    cd = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
    k.L.new(k.math("MULTIPLY", k.math("SUBTRACT", 1., k.math("POWER", 2.71828, k.math("MULTIPLY", cd, -.055))), .92), mx.inputs[0])
    k.L.new(k.b.outputs[0], mx.inputs[1])
    k.L.new(fg.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(q for q in k.N if q.type == "OUTPUT_MATERIAL").inputs[0])
    e = obj("earth", (P * RE).reshape(-1, 3), F, k.m)
    e.parent = piv
    # 雲：一層一層的殼，門檻隨高度收緊 → 有厚度的積雲
    V, Fc, H = [], [], []
    lay, m = 80, 40
    g = np.linspace(-1, 1, m)
    g = np.sign(g) * np.abs(g) ** 1.6 * 46
    X, Y = np.meshgrid(g, g * 1.4, indexing="ij")
    ax, ay = X / RE, Y / RE
    D = np.stack([np.sin(ax), np.sin(ay) * np.cos(ax), np.cos(ay) * np.cos(ax)], -1).reshape(-1, 3)
    for i in range(lay):
        q = i / (lay - 1)
        V.append(D * (RE + (1.5 + 6.5 * q) * KM))
        Fc += [(i * m * m + a_ * m + b, i * m * m + (a_ + 1) * m + b, i * m * m + (a_ + 1) * m + b + 1, i * m * m + a_ * m + b + 1) for a_ in range(m - 1) for b in range(m - 1)]
        H += [q] * (m * m)
    k = G.Nodes("m_cloud")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    q = k.attr("h")
    c1, c2, c3 = k.noise(oc, .62, 4, .55), k.noise(oc, 3.0, 6, .60), k.noise(oc, 15, 5, .62)
    den = k.math("ADD", k.math("ADD", c1, k.math("MULTIPLY", k.math("SUBTRACT", c2, .5), .34)), k.math("MULTIPLY", k.math("SUBTRACT", c3, .5), .15))
    thr = k.math("ADD", .545, k.math("MULTIPLY", k.math("POWER", q, .8), .19))
    ge = k.N.new("ShaderNodeNewGeometry").outputs["Position"]
    legs = [k.N.new("ShaderNodeCombineXYZ") for _ in range(2)]                                   # 腳邊的雲被推開
    hole = None
    for c in legs:
        dn = k.N.new("ShaderNodeVectorMath")
        dn.operation = "DISTANCE"
        k.L.new(ge, dn.inputs[0])
        k.L.new(c.outputs[0], dn.inputs[1])
        x = k.rng(dn.outputs["Value"], .14, .52, .30, 0)
        hole = x if hole is None else k.math("ADD", hole, x)
    al = k.rng(k.math("SUBTRACT", k.math("SUBTRACT", den, thr), hole), .0, .030)
    dif, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    k.put(dif.inputs[0], k.mix(k.rng(k.math("ADD", q, k.math("MULTIPLY", k.math("SUBTRACT", c3, .5), .7)), .0, .55), (.27, .36, .52), (1., .97, .92)))
    dif.inputs[1].default_value = .92
    k.L.new(k.math("MULTIPLY", al, k.rng(k.N.new("ShaderNodeCameraData").outputs["View Distance"], 6, 42, .31, .05)), mx.inputs[0])
    k.L.new(tr.outputs[0], mx.inputs[1])
    k.L.new(dif.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    cl = obj("clouds", np.concatenate(V), Fc, k.m, False)
    cl.data.attributes.new("h", "FLOAT", "POINT").data.foreach_set("value", np.array(H, "f"))
    cl.parent = piv
    cl.visible_shadow = False
    # 每一步推開的浪：一圈隆起＋白沫，往外擴、變低
    k = G.Nodes("m_wave")
    r, oc = k.attr("r"), k.N.new("ShaderNodeTexCoord").outputs["Object"]
    fa = k.N.new("ShaderNodeObjectInfo").outputs["Alpha"]
    k.put(k.b.inputs["Base Color"], k.mix(k.math("MULTIPLY", k.rng(r, .30, .60), k.rng(k.noise(oc, 26, 6, .7), .38, .56)), (.030, .160, .200), (.93, .96, .98)))
    k.b.inputs["Roughness"].default_value = .4
    k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", k.math("MULTIPLY", k.math("MULTIPLY", k.rng(r, .0, .35), k.rng(r, .80, 1., 1, 0)), k.rng(k.noise(oc, 9, 6, .7), .40, .62, .0, .85)), fa))
    k.m.surface_render_method = "BLENDED"
    waves = []
    for i in range(6):
        nr, na = 14, 150
        rng = np.random.default_rng(i)
        aj = np.arange(na) * TAU / na
        jag = 1 + .035 * np.sin(aj * 3 + i) + .030 * np.sin(aj * 5 + 2 * i + 1) + .018 * np.sin(aj * 11 + 3 * i) + .012 * np.sin(aj * 23 + i)
        Vw = [((.55 + .45 * q) * j_ * math.cos(b), (.55 + .45 * q) * j_ * math.sin(b) * 1.35, math.sin(math.pi * q ** 1.6) ** 2) for q in np.linspace(0, 1, nr) for b, j_ in zip(np.arange(na) * TAU / na, jag)]
        o = obj("wave", Vw, [(x * na + b, x * na + (b + 1) % na, (x + 1) * na + (b + 1) % na, (x + 1) * na + b) for x in range(nr - 1) for b in range(na)], k.m)
        o.data.attributes.new("r", "FLOAT", "POINT").data.foreach_set("value", np.repeat(np.linspace(0, 1, nr), na).astype("f"))
        waves.append(o)

    import craft_titan as T
    spray = T.Dust(lambda t: [(g_, (x, y + .03, -.004), .55) for g_, x, y in a.steps(t) if g_ < 2.4], n=130, ev=4, col=(.96, .98, 1.), reach=2.6, life=2.4, seed=9, size=.105, rise=1.5)

    def step(t):
        spray.update(t)
        piv.rotation_euler = (a.speed * t / RE + .02, 0, .0)
        J = a.rig(t)
        for c, s in zip(legs, (-1, 1)):
            p = (J["leg", s][1] + J["leg", s][2]) / 2
            for i in range(3):
                c.inputs[i].default_value = p[i]
        for o, (age, x, y) in zip(waves, a.steps(t)):
            r = .19 + .34 * (1 - math.exp(-age / .9)) + .10 * age
            o.location = (x, y + .06, -.004 - (y * y) / (2 * RE))
            o.scale = (r, r, .075 * math.exp(-age / .9) + .001)
            o.color = (1, 1, 1, ss(age, 0, .10) * (1 - ss(age, 1.4, 4.2)))
    return step


G.VIEWS["Micro"] = [((2.5, 4.1, .95), (0, .05, .90), 40), ((.42, .92, 1.50), (0, .03, 1.565), 46), ((1.15, 1.75, .52), (0, .02, .72), 34), ((-1.15, 1.35, .40), (0, .06, .22), 36)]
G.MVIEW["Micro"] = ((3.6, 2.9, .85), (0, .05, .90), 42)

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    keep = {}

    def make():
        keep["a"] = Micro()
        return keep["a"]
    G.SCENE["Micro"] = lambda: earth(keep["a"])
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
