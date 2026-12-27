"""「巨人有多高」的選手（2026-12-27 開始）。長片直接 import：
    import craft_giants as G; a = G.Giraffe(parent=None); a.update(t)      # +Y 前進，腳底 z=0，單位公尺；地面以 a.speed 往 −Y 捲
試片：blender -b --factory-startup -noaudio -P craft_giants.py -- Giraffe 輸出資料夾 [build|check|still|still02|motion] [寬]

長頸鹿：最高的一隻 5.7 m（角尖）。步態＝側對步順序（左後→左前→右後→右前，同側先後約 0.2 週期），脖子每週期前後擺兩次、慢半拍。
肌肉用 _craft.muscles()，斑塊用 _craft.patches()（體表撒點）；Ryan King Art「Procedural Giraffe Fur Pattern Material」的縫線＋sheen 原理。
"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402

TAU = C.TAU
V3 = Vector


def ss(x, a=0., b=1.):
    u = min(1., max(0., (x - a) / (b - a)))
    return u * u * u * (u * (6 * u - 15) + 10)


def nss(x, a, b):
    u = np.clip((x - a) / (b - a), 0, 1)
    return u * u * (3 - 2 * u)


def flesh(P, w, h, seg=28, sub=6):
    """一段肉：中心線 P、左右半寬 w、上下半高 h（都用平滑曲線補），兩端收圓。"""
    P = np.array(P, float)
    n = len(P)
    T = np.linspace(0, n - 1, (n - 1) * sub + 1)

    def cr(A):
        A = np.asarray(A, float)
        o = []
        for t in T:
            i = min(int(t), n - 2)
            u = t - i
            m0 = (A[min(i + 1, n - 1)] - A[max(i - 1, 0)]) / 2
            m1 = (A[min(i + 2, n - 1)] - A[i]) / 2
            o.append((2 * u**3 - 3 * u * u + 1) * A[i] + (u**3 - 2 * u * u + u) * m0 + (3 * u * u - 2 * u**3) * A[i + 1] + (u**3 - u * u) * m1)
        return np.array(o)
    Q, W, H = cr(P), cr(w), cr(h)
    D = np.gradient(Q, axis=0)
    D /= np.linalg.norm(D, axis=1)[:, None]
    V, F = [], []
    cap = [(-.8, .6), (-.45, .89)]
    R = [(Q[0] + D[0] * k * min(W[0], H[0]), D[0], W[0] * r, H[0] * r) for k, r in cap] + list(zip(Q, D, W, H)) + [(Q[-1] - D[-1] * k * min(W[-1], H[-1]), D[-1], W[-1] * r, H[-1] * r) for k, r in cap[::-1]]
    a = np.arange(seg) * TAU / seg
    x = np.array([1., 0, 0])
    for q, d, ww, hh in R:
        s = x - d * d[0]
        s /= np.linalg.norm(s)
        u = np.cross(d, s)
        V += (q + np.outer(np.cos(a) * ww, s) + np.outer(np.sin(a) * hh, u)).tolist()
    for i in range(len(R) - 1):
        F += [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for k in range(seg)]
    F += [tuple(range(seg))[::-1], tuple(range((len(R) - 1) * seg, len(R) * seg))]
    return obj("part", V, F)


def obj(name, V, F, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], F)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    if mat:
        me.materials.append(mat)
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    return o


def ball(c, s, seg=24):
    V, F = [], []
    n = seg // 2
    for i in range(1, n):
        for k in range(seg):
            p, q = math.pi * i / n, TAU * k / seg
            V.append((c[0] + s[0] * math.sin(p) * math.cos(q), c[1] + s[1] * math.sin(p) * math.sin(q), c[2] + s[2] * math.cos(p)))
    V += [(c[0], c[1], c[2] + s[2]), (c[0], c[1], c[2] - s[2])]
    for i in range(n - 2):
        F += [(i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg, i * seg + (k + 1) % seg) for k in range(seg)]
    a, b = len(V) - 2, len(V) - 1
    F += [(a, k, (k + 1) % seg) for k in range(seg)] + [(b, (n - 2) * seg + (k + 1) % seg, (n - 2) * seg + k) for k in range(seg)]
    return obj("part", V, F)


def flat(name, col, rough=.6, sheen=0., coat=0., sss=0.):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for k, v in (("Base Color", (*col, 1)), ("Roughness", rough), ("Sheen Weight", sheen), ("Coat Weight", coat), ("Subsurface Weight", sss)):
        b.inputs[k].default_value = v
    return m


def ik2(a, c, l1, l2, bend):
    """兩段骨頭，不做軟夾（軟夾會讓著地的腳滑）；太遠時才夾在 0.9995。回傳 (中間關節, 末端, 伸展比例)。"""
    d = c - a
    L = d.length
    r = min(L, (l1 + l2) * .9995)
    u = d / L
    x = (l1 * l1 - l2 * l2 + r * r) / (2 * r)
    p = bend - u * bend.dot(u)
    return a + u * x + p.normalized() * math.sqrt(max(0, l1 * l1 - x * x)), a + u * r, L / (l1 + l2)


class Nodes:
    """少打字的材質節點工具。"""
    def __init__(self, name):
        self.m = bpy.data.materials.new(name)
        self.m.use_nodes = True
        self.N, self.L = self.m.node_tree.nodes, self.m.node_tree.links
        self.b = next(n for n in self.N if n.type == "BSDF_PRINCIPLED")

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.L.new(v, sock)
        elif isinstance(v, tuple) and sock.type == "RGBA":
            sock.default_value = (*v[:3], 1)
        else:
            sock.default_value = v

    def attr(self, name, out="Fac"):
        n = self.N.new("ShaderNodeAttribute")
        n.attribute_name = name
        return n.outputs[out]

    def math(self, op, a, b=0., clamp=False):
        n = self.N.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        return n.outputs[0]

    def rng(self, v, a, z, lo=0., hi=1.):
        n = self.N.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        for k, x in zip(("Value", "From Min", "From Max", "To Min", "To Max"), (v, a, z, lo, hi)):
            self.put(n.inputs[k], x)
        return n.outputs["Result"]

    def noise(self, vec, scale, detail=4, rough=.55, stretch=None):
        if stretch:
            mp = self.N.new("ShaderNodeMapping")
            mp.inputs["Scale"].default_value = stretch
            self.L.new(vec, mp.inputs[0])
            vec = mp.outputs[0]
        n = self.N.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = scale, detail, rough
        self.L.new(vec, n.inputs["Vector"])
        return n.outputs["Fac"]

    def mix(self, f, a, b, blend="MIX"):
        n = self.N.new("ShaderNodeMix")
        n.data_type, n.blend_type = "RGBA", blend
        S = [s for s in n.inputs if s.type == "RGBA"]
        self.put(n.inputs[0], f)
        self.put(S[0], a)
        self.put(S[1], b)
        return next(s for s in n.outputs if s.type == "RGBA")

    def bump(self, h, strength, dist, prev=None):
        n = self.N.new("ShaderNodeBump")
        n.inputs["Strength"].default_value, n.inputs["Distance"].default_value = strength, dist
        self.L.new(h, n.inputs["Height"])
        if prev:
            self.L.new(prev, n.inputs["Normal"])
        return n.outputs["Normal"]


def giraffe_coat():
    k = Nodes("giraffe_coat")
    rest = k.attr("rest", "Vector")
    n1, n2 = k.noise(rest, 26, 5), k.noise(rest, 5, 3)
    e = k.math("ADD", k.attr("edge"), k.math("MULTIPLY", k.math("SUBTRACT", n1, .5), .16))
    patch = k.math("MULTIPLY", k.rng(e, .15, .225), k.attr("spot"))
    core = k.rng(k.attr("core"), .10, .62, 1, 0)
    warm = k.mix(k.attr("tone"), (.185, .072, .026), (.33, .145, .052))
    warm = k.mix(k.math("MULTIPLY", core, .45), warm, (.105, .034, .012))                       # 斑塊中間較深
    cream = k.mix(n2, (.60, .42, .235), (.78, .61, .40))
    col = k.mix(patch, cream, warm)
    col = k.mix(k.attr("muzzle"), col, (.25, .165, .115))
    col = k.mix(k.attr("ink"), col, (.018, .012, .010))
    hair = k.noise(rest, 150, 3, .6, (1, 1, .16))                                                # 短毛順著身體往下
    col = k.mix(k.rng(hair, .3, .7, 0, .22), col, (.10, .05, .024))
    col = k.mix(k.math("MULTIPLY", k.attr("dirt"), k.rng(n1, .35, .7)), col, (.20, .13, .075))
    k.put(k.b.inputs["Base Color"], col)
    k.put(k.b.inputs["Roughness"], k.rng(hair, .3, .7, .52, .74))
    k.b.inputs["Sheen Weight"].default_value, k.b.inputs["Sheen Roughness"].default_value = .10, .5
    k.b.inputs["Sheen Tint"].default_value = (1, .78, .55, 1)
    k.b.inputs["Specular IOR Level"].default_value = .35
    k.put(k.b.inputs["Normal"], k.bump(hair, .30, .004, k.bump(n1, .12, .008)))
    return k.m


class Giraffe:
    speed, freq, duty = 1.25, .52, .60
    PH = {"HL": .0, "FL": .20, "HR": .5, "FR": .70}
    MF, MH = .72, -.80                                       # 前後腳著地範圍的中點（腳尖 y）
    LF, LH = (1.02, .86, .74), (.64, 1.00, .80)               # 前：肩→肘→腕→球節；後：髖→膝→跗→球節
    HOOF = (-.13, .26)                                       # 腳尖看球節的位置
    NECK = [(0, .66, 3.02), (0, .98, 3.62), (0, 1.28, 4.24), (0, 1.54, 4.80), (0, 1.72, 5.22)]
    HD = V3((0, .87, -.49)).normalized()
    t0, dt, tstill = 2.0, .24, 2.62

    def __init__(self, parent=None):
        self.up = V3((0, -self.HD.z, self.HD.y))
        self.stretch = 0.
        J = self.J0 = self.joints(None)
        hp = lambda t, u=0., x=0.: self.HB0 + self.HD * t + self.up * u + V3((x, 0, 0))
        self.hp = hp
        P = [flesh([(0, -1.16, 2.52), (0, -1.0, 2.53), (0, -.66, 2.59), (0, -.2, 2.57), (0, .2, 2.60), (0, .5, 2.66), (0, .82, 2.72)], [.15, .27, .335, .43, .43, .36, .22], [.18, .30, .39, .53, .59, .62, .42], 40),
             flesh([(0, .36, 2.95), (0, .66, 3.06), (0, .95, 3.56), (0, 1.27, 4.22), (0, 1.53, 4.78), (0, 1.69, 5.20)], [.27, .245, .185, .145, .125, .115], [.34, .40, .30, .215, .175, .155], 36),
             flesh([hp(t, u) for t, u in ((-.10, -.02), (.06, .0), (.18, .0), (.32, -.01), (.46, -.03), (.60, -.045), (.74, -.055), (.80, -.06))], [.085, .116, .122, .100, .074, .066, .078, .060], [.105, .135, .128, .106, .082, .070, .070, .050], 32),
             flesh([hp(t, u) for t, u in ((.08, -.10), (.26, -.138), (.46, -.132), (.62, -.128), (.74, -.128), (.80, -.122))], [.075, .066, .044, .040, .050, .040], [.06, .052, .036, .030, .036, .028], 22),
             flesh([J[f"T{k}"][0] for k in range(5)] + [J["T4"][1]], [.060, .042, .030, .024, .020, .018], [.06, .042, .030, .024, .020, .018], 14),
             ball((.17, .74, 2.74), (.13, .17, .34)), ball((-.17, .74, 2.74), (.13, .17, .34)),    # 肩和脖根之間的肉，不然有黑洞
             ball(hp(.27, .105), (.044, .060, .042))]                                             # 額頭中間的隆起
        for s, q in ((-1, "L"), (1, "R")):
            S, E, K, Fk, To = J["F0" + q][0], J["F0" + q][1], J["F1" + q][1], J["F2" + q][1], J["F3" + q][1]
            P += [flesh([S + V3((-s * .05, -.12, .22)), S.lerp(E, .45), E + V3((0, .02, .02))], [.12, .155, .115], [.20, .29, .17], 26),
                  flesh([E, E.lerp(K, .3), E.lerp(K, .72), K, K.lerp(Fk, .14), K.lerp(Fk, .5), K.lerp(Fk, .85), Fk, Fk.lerp(To, .45)], [.105, .090, .058, .084, .056, .041, .045, .068, .052], [.15, .125, .070, .084, .066, .054, .057, .078, .060], 24)]
            H, St, Hk, Fk, To = J["H1" + q][0], J["H1" + q][1], J["H2" + q][1], J["H3" + q][1], J["H4" + q][1]
            P += [flesh([H + V3((-s * .06, -.02, .16)), H.lerp(St, .5) + V3((0, -.06, 0)), St + V3((0, -.02, -.02))], [.13, .175, .11], [.26, .31, .15], 26),
                  flesh([H + V3((-s * .05, -.20, .02)), H.lerp(St, .7) + V3((0, -.32, -.05)), St.lerp(Hk, .45) + V3((0, -.05, 0))], [.10, .12, .065], [.12, .15, .08], 22),
                  flesh([St, St.lerp(Hk, .3), St.lerp(Hk, .68), Hk, Hk.lerp(Fk, .16), Hk.lerp(Fk, .5), Hk.lerp(Fk, .85), Fk, Fk.lerp(To, .45)], [.105, .086, .049, .062, .050, .039, .043, .066, .052], [.15, .125, .064, .090, .068, .052, .056, .076, .060], 24)]
            P.append(flesh([Hk + V3((0, -.050, .20)), Hk + V3((0, -.088, .08)), Hk + V3((0, -.075, -.05))], [.012, .022, .020], [.022, .030, .028], 14))      # 跟骨突起
            for T_ in (To, J["F3" + q][1]):
                for x in (.050, -.050):                                                          # 偶蹄：兩瓣，直徑約 25 公分
                    P.append(flesh([T_ + V3((x * .8, -.20, .120)), T_ + V3((x, -.13, .078)), T_ + V3((x * .92, -.012, .036))], [.038, .044, .030], [.055, .074, .034], 16))
            b = hp(.03, .09, s * .058)
            P += [flesh([b, b + V3((s * .012, -.03, .13)), b + V3((s * .020, -.055, .25))], [.044, .031, .034], [.050, .034, .036], 16),
                  ball(hp(.20, .055, s * .095), (.036, .065, .042))]                              # 眉骨
        self.body, self.arm = C.skin("giraffe", P, J, giraffe_coat(), .0130, 7, self.shape)
        self.arm.parent = parent
        self.coat()
        self.extras()
        self.flesh_keys()
        self.nod = [C.Follow(lambda t: math.cos(TAU * (2 * t * self.freq - .15)), hz=2.6 - .46 * k, damp=.5) for k in range(5)]
        self.sway = [C.Follow(lambda t: .55 * math.sin(TAU * t * self.freq) + .75 * math.sin(t * 1.23) ** 3, hz=1.5 - .14 * k, damp=.30) for k in range(5)]

    # ---- 形狀
    def shape(self, o):
        V, N = C.arrays(o)
        J = self.J0
        S, E, K, Fk1 = (np.array(v) for v in (J["F0R"][0], J["F0R"][1], J["F1R"][1], J["F2R"][1]))
        H, St, Hk, Fk = (np.array(v) for v in (J["H1R"][0], J["H1R"][1], J["H2R"][1], J["H3R"][1]))
        a = np.array
        h = lambda t, u, x: tuple(self.hp(t, u, x))
        L = [((.30, .30, 2.98), (.33, .50, 2.05), .135, .050, .5), ((.30, .66, 3.02), (.33, .74, 2.28), .085, .036, .5), ((.27, .52, 3.12), (.32, .64, 2.50), .034, .020, .4),   # 三頭、肩、肩胛脊
             (E + a((.05, .08, -.05)), E * .45 + K * .55 + a((.03, .03, 0)), .062, .022, .5), (E + a((.05, -.08, -.02)), E * .5 + K * .5 + a((.03, -.05, 0)), .055, .016, .5),
             ((.20, .86, 2.66), (.16, .78, 2.14), .11, .035, .4),                                                       # 胸肌
             ((.26, -.96, 2.80), (.35, -.62, 2.26), .15, .042, .5), ((.24, -1.14, 2.56), (.30, -.98, 1.86), .095, .036, .6), ((.33, -.52, 2.44), tuple(St + a((.06, .02, .06))), .10, .034, .5),  # 臀、膕旁、股四頭
             (tuple(St + a((.05, -.12, -.05))), tuple(St * .55 + Hk * .45 + a((.03, -.06, 0))), .068, .024, .5), ((.25, -.72, 2.93), (.29, -.66, 2.86), .055, .030, .3),     # 腓腸肌、髖骨突
             (tuple(St * .30 + Hk * .70 + a((.045, -.045, 0))), tuple(St * .1 + Hk * .9 + a((.045, -.04, 0))), .030, -.018, 0),                                             # 跟腱前的凹
             (tuple(K * .85 + Fk1 * .15 + a((.045, -.012, 0))), tuple(K * .15 + Fk1 * .85 + a((.045, -.012, 0))), .020, -.017, 0), (tuple(Hk * .82 + Fk * .18 + a((.042, -.010, 0))), tuple(Hk * .15 + Fk * .85 + a((.042, -.010, 0))), .020, -.017, 0),   # 骨和肌腱之間的溝
             (tuple(K + a((.07, .02, .05))), tuple(K + a((.07, .02, -.05))), .030, .009, .5), (tuple(K + a((0, .07, .06))), tuple(K + a((0, .07, -.06))), .055, .016, .4), (tuple(Hk + a((0, -.09, .05))), tuple(Hk + a((0, -.08, -.03))), .040, .020, .3),    # 腕、跟骨
             ((.20, .92, 3.16), (.115, 1.66, 4.96), .070, .020, .35), ((.15, .74, 3.62), (.085, 1.56, 5.06), .070, .017, .6), ((.05, 1.10, 3.30), (.04, 1.74, 4.86), .045, .016, .6),   # 脖子：胸乳突、頸背、氣管
             (h(.10, -.05, .125), h(.32, -.09, .10), .055, .024, .6), (h(.40, .0, .085), h(.64, -.06, .07), .026, .008, .4),                                                  # 咬肌、鼻梁側
             (h(.215, .010, .125), h(.225, .010, .125), .034, -.020, 0), (h(.715, -.004, .078), h(.775, -.030, .066), .014, -.013, 0), (h(.690, .018, .070), h(.765, .016, .060), .018, .015, 0), (h(.60, -.082, .078), h(.82, -.080, .055), .022, .015, .3),   # 鼻孔凹、鼻翼、上唇
             (h(.49, -.110, .07), h(.86, -.108, .045), .013, -.013, 0),                                               # 嘴裂
             (h(.27, -.040, .115), h(.52, -.050, .085), .024, .013, .7), (h(.07, -.150, .075), h(.20, -.165, .06), .040, .016, .5), (h(.32, .070, .05), h(.68, .010, .045), .020, .007, .5)]   # 眼窩、鼻孔、嘴縫
        V = C.muscles(V, N, L)
        y, z, x = V[:, 1], V[:, 2], np.abs(V[:, 0])
        rib = nss(y, -.62, -.40) * nss(y, .42, .20) * nss(z, 2.12, 2.35) * nss(z, 2.98, 2.75) * nss(x, .2, .34)
        V += N * (.0055 * rib * np.sin((y + .18 * (z - 2.5)) * TAU / .135))[:, None]                                  # 肋骨
        V[:, 2] += .028 * np.exp(-(x / .035) ** 2) * nss(N[:, 2], .3, .8) * nss(y, -1.0, -.7) * nss(y, .70, .45) * (z > 2.6)   # 背脊
        fold = nss(z, 3.0, 3.3) * nss(y, .55, .9) * nss(z, 4.1, 3.6)
        V += N * (.005 * fold * np.sin((z * .8 + y * .5) * TAU / .16 + 3 * np.sin(x * 9)))[:, None]                    # 脖根的皮褶
        o.data.vertices.foreach_set("co", V.ravel())
        o.data.update()

    def coat(self):
        V, N = C.arrays(self.body)
        y, z, x = V[:, 1], V[:, 2], np.abs(V[:, 0])
        d = np.array(self.HD)
        h = (V - np.array(self.HB0)) @ d                                                                               # 沿頭的距離
        head = np.maximum(nss(z, 4.95, 5.15) * nss(y, 1.62, 1.78), nss(y, 1.84, 1.96) * (z > 4.4))
        leg = nss(z, 2.05, 1.35)
        size = .335 - .085 * nss(z, 3.0, 4.6) - .165 * leg
        size = size * (1 - head) + .105 * head
        e, c, t = C.patches(V, N, size, seed=7, wobble=.045)
        fade = nss(z, .95, 1.22) * (1 - .55 * nss(z, 2.12, 2.0) * nss(np.abs(y + .15), .5, .3))                         # 小腿白襪、肚子淡
        fade *= 1 - head * nss(h, .30, .56)
        horn = nss(z, 5.40, 5.45) * (y > 1.5)
        inner = nss(N[:, 0] * np.sign(V[:, 0]), -.35, .05) * leg + (1 - leg)
        self.put("edge", e)
        self.put("core", c)
        self.put("tone", t)
        self.put("spot", np.clip(fade * inner * (1 - horn), 0, 1))
        self.put("muzzle", head * nss(h, .58, .76) * .75)
        self.put("ink", nss(z, 5.585, 5.625))
        self.put("dirt", nss(z, .55, .05) * .8 + nss(N[:, 2], -.3, -.9) * .25)

    def flesh_keys(self):
        """會動的肉：骨架只會轉骨頭，承重時肩胛往上頂、臀肌收緊、肚子和胸前的皮晚半拍晃，要靠形狀鍵。"""
        o = self.body
        V, N = C.arrays(o)
        o.shape_key_add(name="Basis")
        x, y, z = V.T
        self.keys = {}

        def key(name, W):
            k = o.shape_key_add(name=name)
            k.data.foreach_set("co", W.astype("f").ravel())
            k.slider_min, k.slider_max = -1.5, 1.5
            self.keys[name] = k
        H = self.J0["H1R"][0]
        for s, q in ((-1, "L"), (1, "R")):
            side = nss(x * s, .0, .10)[:, None]
            W = C.muscles(V, N, [((.24, .46, 3.20), (.32, .60, 2.62), .10, .050, .5), ((.31, .30, 2.85), (.33, .48, 2.15), .12, .034, .3)])
            lift = (nss(np.abs(y - .48), .42, .05) * nss(z, 2.75, 3.12))[:, None] * np.array([0, -.012, .050])
            key("scap" + q, V + (W - V + lift) * side)
            W = C.muscles(V, N, [((.25, -.92, 2.84), (.35, -.62, 2.28), .14, .038, .5), ((.24, -1.12, 2.5), (.29, -.98, 1.9), .09, .028, .5)])
            lift = (nss(np.abs(y + .80), .40, .05) * nss(z, 2.55, 2.88) * nss(np.abs(x), .02, .14))[:, None] * np.array([0, 0, .034])
            key("glut" + q, V + (W - V + lift) * side)
        belly = nss(z, 2.75, 2.10) * nss(y, -.75, -.35) * nss(y, .75, .35) * (z > 1.7)
        key("bellyx", V + belly[:, None] * np.array([.055, 0, 0]))
        key("bellyz", V + (belly * nss(np.abs(x), .42, .1))[:, None] * np.array([0, 0, -.040]))
        md = o.modifiers.new("cs", "CORRECTIVE_SMOOTH")                                                # 關節和接縫擠出的硬摺抹順，細節保留
        md.factor, md.iterations, md.rest_source = .5, 5, "ORCO"
        self.wob = C.Follow(lambda t: math.sin(TAU * (t * self.freq - .40)), hz=1.5, damp=.28)
        self.woz = C.Follow(lambda t: math.cos(TAU * (2 * t * self.freq - .02)), hz=2.2, damp=.28)

    def _keys(self, t):
        for q in "LR":
            f, h = (t * self.freq - self.PH["F" + q]) % 1, (t * self.freq - self.PH["H" + q]) % 1
            self.keys["scap" + q].value = 1.15 * math.cos(TAU * (f - .24)) - .10
            self.keys["glut" + q].value = 1.0 * math.cos(TAU * (h - .20))
        self.keys["bellyx"].value, self.keys["bellyz"].value = .9 * self.wob(t), .8 * self.woz(t)

    def put(self, name, val):
        at = self.body.data.attributes.new(name, "FLOAT", "POINT")
        at.data.foreach_set("value", np.asarray(val, "f"))

    # ---- 掛在頭上的零件、鬃毛、尾巴毛
    def extras(self):
        hd = self.arm.data.bones["head"].matrix_local
        L = self.arm.data.bones["head"].length

        def on_head(o, mat=None, pivot=None):
            if mat:
                o.data.materials.append(mat)
            pv = Matrix.Translation(pivot) if pivot else Matrix.Identity(4)
            o.data.transform(pv.inverted())
            o.parent, o.parent_type, o.parent_bone = self.arm, "BONE", "head"
            o.matrix_parent_inverse.identity()
            o["base"] = [c for r in (Matrix.Translation((0, -L, 0)) @ hd.inverted() @ pv) for c in r]
            o.matrix_basis = Matrix.Translation((0, -L, 0)) @ hd.inverted() @ pv
            return o
        black, eye = flat("g_black", (.014, .010, .008), .6, .05), flat("g_eye", (.016, .007, .004), .10, coat=.35)
        glint = flat("g_glint", (1, 1, 1), .2)
        next(n for n in glint.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Emission Color"].default_value = (.85, .92, 1, 1)
        next(n for n in glint.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Emission Strength"].default_value = 1.1
        rim = flat("g_rim", (.045, .028, .020), .75)
        lid, earm, inner = flat("g_lid", (.33, .19, .09), .7, .2), flat("g_ear", (.50, .33, .18), .85, .5), flat("g_earin", (.55, .37, .27), .9, .5)
        maneM, hoofM = flat("g_mane", (.27, .105, .042), .85, 0.), C.paint("g_hoof", (.085, .062, .046), .72, scale=14, micro=.4)
        self.ears, self.lids, self.earhair = [], [], flat("g_earhair", (.62, .47, .32), .85)
        rng = np.random.default_rng(5)
        for s in (-1, 1):
            c = self.hp(.215, .014, s * .097)
            on_head(ball(c, (.037, .049, .046), 32), eye)
            self.eye = c
            on_head(ball(c + V3((s * .0335, .012, .021)), (.0035, .0060, .0050), 12), glint)       # 眼裡的天光
            V, F = [], []
            for i in range(6):
                for k in range(21):
                    p, q = math.pi * k / 20, math.radians(-112 + 66 * i / 5 - 16 * math.cos(math.pi * k / 20))                  # 內眼角往前下方收
                    V.append(c + V3((s * math.sin(p) * math.cos(q) * .0400, math.cos(p) * .0520, math.sin(p) * math.sin(q) * .0490)))
            F = [(i * 21 + k, i * 21 + k + 1, (i + 1) * 21 + k + 1, (i + 1) * 21 + k) for i in range(5) for k in range(20)]
            u = on_head(obj("lidlow", V, F, rim))
            md = u.modifiers.new("s", "SOLIDIFY")
            md.thickness, md.offset = .004, 1
            # 上眼皮＋睫毛：同一個軸心轉
            V, F = [], []
            n, m = 20, 8
            for i in range(m + 1):
                for k in range(n + 1):
                    p, q = math.pi * k / n, math.radians(36 + 84 * i / m)
                    V.append(c + V3((s * math.sin(p) * math.cos(q) * .0405, math.cos(p) * .0535, math.sin(p) * math.sin(q) * .0500)))
            F = [(i * (n + 1) + k, i * (n + 1) + k + 1, (i + 1) * (n + 1) + k + 1, (i + 1) * (n + 1) + k) for i in range(m) for k in range(n)]
            u = on_head(obj("lid", V, F, lid), None, c)
            md = u.modifiers.new("s", "SOLIDIFY")
            md.thickness, md.offset = .006, 1
            V, F = [], []
            for k in range(26):
                p = math.pi * (.14 + .72 * k / 25)
                a = c + V3((s * math.sin(p) * .0415, math.cos(p) * .054, math.sin(p) * .030))
                t = V3((s * math.sin(p) * .85, math.cos(p) * .5, .12 + .1 * rng.uniform(-1, 1))) * (.036 + .010 * rng.uniform(-1, 1))
                w = V3((0, .0018, 0))
                V += [a - w, a + w, a + t * .55 + w * .8 + V3((0, 0, .001)), a + t * .55 - w * .8, a + t + V3((0, 0, .012))]
                j = len(V) - 5
                F += [(j, j + 1, j + 2, j + 3), (j + 3, j + 2, j + 4)]
            la = on_head(obj("lash", V, F, black, False), None, c)
            self.lids.append((s, u, la))
            # 耳朵：葉形、捲成杯狀
            b = self.hp(-.02, .035, s * .105)
            V, F = [], []
            n, m = 14, 10
            for i in range(n + 1):
                r = i / n
                wd = .078 * math.sin(math.pi * min(1, .055 + .945 * r ** .80)) ** .85 + .004
                for k in range(m + 1):
                    q = (k / m - .5) * 2
                    cup = .125 * (1 - r) ** .7 * min(1, .30 + r * 2.4) + .012
                    roll = wd * (1 - .25 * q * q * (1 - r))
                    V.append(b + V3((s * .27 * r, -.10 * r * r - .85 * cup * (1 - q * q), .075 * r + q * roll)))
            F = [(i * (m + 1) + k, i * (m + 1) + k + 1, (i + 1) * (m + 1) + k + 1, (i + 1) * (m + 1) + k) for i in range(n) for k in range(m)]
            er = on_head(obj("ear", V, F, earm), None, b)
            er.data.materials.append(inner)
            md = er.modifiers.new("s", "SOLIDIFY")
            md.thickness, md.offset, md.material_offset = .009, 0, 1
            md = er.modifiers.new("b", "SUBSURF")
            md.levels = md.render_levels = 1
            V, F = [], []                                                                         # 耳緣和耳內的白毛
            for k in range(3200):
                f, q = rng.uniform(.03, .95), (rng.choice([-1, 1]) * rng.uniform(.55, 1) if k % 3 else rng.uniform(-.5, .5))
                wd = .078 * math.sin(math.pi * min(1, .055 + .945 * f ** .80)) ** .85 + .004
                cup = .125 * (1 - f) ** .7 * min(1, .30 + f * 2.4) + .012
                p = b + V3((s * .27 * f, -.10 * f * f - .85 * cup * (1 - q * q) + .006, .075 * f + q * wd))
                d = V3((s, .16 + rng.normal(0, .05), .12 - q * .42 + rng.normal(0, .07))).normalized() * rng.uniform(.030, .062)
                w = V3((0, 0, .00065))
                V += [p - w, p + w, p + d]
                F.append((len(V) - 3, len(V) - 2, len(V) - 1))
            eh = on_head(obj("earhair", V, F, self.earhair, False), None, b)
            self.ears += [(s, er), (s, eh)]
            # 角尖的黑毛束
            tip = self.hp(.03, .09, s * .058) + V3((s * .020, -.055, .25))
            V, F = [], []
            for k in range(900):
                a, z = rng.uniform(0, TAU), rng.uniform(-.055, .034)
                rr = .037 * math.sqrt(max(.04, 1 - (max(0, z) / .036) ** 2))
                nrm = V3((math.cos(a), math.sin(a), .5 + max(0, z) * 40)).normalized()
                p = tip + V3((math.cos(a) * rr, math.sin(a) * rr, z))
                tn = nrm.cross(V3((0, 0, 1))).normalized() * .0022
                V += [p - tn, p + tn, p + nrm * rng.uniform(.010, .020) + V3((0, 0, .010))]
                F.append((len(V) - 3, len(V) - 2, len(V) - 1))
            on_head(obj("tuft", V, F, black, False))
            wet = self.wet = getattr(self, "wet", None) or flat("g_wet", (.050, .028, .022), .7)
            on = lambda t, u, x: self.body.closest_point_on_mesh(self.hp(t, u, x))[1:3]
            Q = []
            for i in range(9):                                                                    # 鼻孔：斜的裂縫
                q, n = on(.700 + .080 * i / 8, .004 - .040 * (i / 8) ** 1.5, s * .11)
                Q.append(q - n * .0025)
            on_head(flesh(Q, [.0015, .0035, .0055, .0065, .007, .0065, .0055, .0040, .0015], [.0015, .0035, .0055, .0065, .007, .0065, .0055, .0040, .0015], 10, 2), wet)
            Q = []
            for i in range(61):                                                                   # 嘴縫：從嘴角到下巴前
                f = i / 60
                q, n = on(.47 + .41 * f, -.104 - .012 * math.sin(f * 3.1) + .012 * f ** 4, s * (.13 - .13 * f ** 6))
                Q.append(q + n * .0006)
            Q = np.array([tuple(q) for q in Q])                                                   # 抹平投影的抖動，不然像一串珠子
            for _ in range(14):
                Q[1:-1] = (Q[:-2] + 2 * Q[1:-1] + Q[2:]) / 4
            lip = flesh(Q, [.0008] + [.0030] * 59 + [.0008], [.0008] + [.0030] * 59 + [.0008], 8, 2)
            lip.name = "lip"
            lip.data.materials.append(wet)
            V0 = C.arrays(self.body)[0]
            near = [np.linalg.norm(V0 - q, axis=1).argmin() for q in Q]                          # 同一圈抄同一點的權重
            L0 = C.arrays(lip)[0]
            self._bind(lip, [near[np.linalg.norm(Q - v, axis=1).argmin()] for v in L0])
        self._hair(maneM, black, rng)
        # 蹄：低處的面換成角質
        me = self.body.data
        me.materials.append(hoofM)
        V, _ = C.arrays(self.body)
        for p in me.polygons:
            if V[p.vertices[0], 2] < .112:
                p.material_index = 1

    def _hair(self, mane, black, rng):
        """鬃毛沿脖子後緣一根根長、尾毛一束；權重抄最近的皮膚，跟著彎。"""
        V0, N0 = C.arrays(self.body)
        x, y, z = V0.T
        cen = np.array(self.NECK)
        cy = np.interp(z, cen[:, 2], cen[:, 1])
        crest = np.where((np.abs(x) < .020) & (z > 3.22) & (z < 5.42) & (y < cy) & (N0[:, 1] < -.2) | ((np.abs(x) < .020) & (z > 3.2) & (N0[:, 2] > .3) & (y < .75) & (y > .30)))[0]
        crest = crest[(y[crest] < 1.72)]
        V, F, G = [], [], []
        for i in rng.choice(crest, 11000):
            p = V0[i] + np.array([rng.normal(0, .010), 0, rng.uniform(-.008, .008)])
            n = N0[i]
            L = .078 * (.88 + .16 * rng.random()) * min(1, (z[i] - 3.15) / .35 + .25)
            d = n + np.array([rng.normal(0, .10), 0, .42 + rng.normal(0, .05)])
            d /= np.linalg.norm(d)
            w = np.array([.0026, 0, .0014])
            V += [p - n * .008 - w, p - n * .008 + w, p + d * L * .6 + w * .8, p + d * L * .6 - w * .8, p + d * L + np.array([0, -.004, .008])]
            j = len(V) - 5
            F += [(j, j + 1, j + 2, j + 3), (j + 3, j + 2, j + 4)]
            G += [i] * 5
        m = obj("mane", V, F, mane, False)
        self._bind(m, G)
        a, b = self.J0["T4"]
        d = (b - a).normalized()
        near = np.linalg.norm(V0 - np.array(b), axis=1).argmin()
        V, F, G = [], [], []
        for k in range(1500):
            u = rng.uniform(-.55, 1)
            p = b + d * u * .10 + V3((rng.normal(0, .010), rng.normal(0, .010), 0))
            f = V3((rng.normal(0, .16), rng.normal(0, .16), 0)) + V3((0, -.10, -1))
            L = rng.uniform(.38, .72)
            w = V3((.0028, .001, 0)) if k % 2 else V3((0, .0028, 0))
            q = [p + f.normalized() * L * r + V3((0, 0, 0)) - V3((f.x, f.y, 0)) * L * r * r * .45 for r in (0, .35, .7, 1)]
            V += [q[0] - w, q[0] + w, q[1] - w, q[1] + w, q[2] - w * .8, q[2] + w * .8, q[3]]
            j = len(V) - 7
            F += [(j, j + 1, j + 3, j + 2), (j + 2, j + 3, j + 5, j + 4), (j + 4, j + 5, j + 6)]
        t = obj("tailtuft", V, F, black, False)
        g = t.vertex_groups.new(name="T4")
        g.add(range(len(V)), 1., "REPLACE")
        self._arm(t)

    def _arm(self, o):
        o.parent = self.arm
        md = o.modifiers.new("a", "ARMATURE")
        md.object = self.arm

    def _bind(self, o, src):
        names = [g.name for g in self.body.vertex_groups]
        gs = {}
        for v, i in enumerate(src):
            for g in self.body.data.vertices[int(i)].groups:
                gs.setdefault(g.group, {}).setdefault(round(g.weight, 2), []).append(v)
        for g, d in gs.items():
            vg = o.vertex_groups.new(name=names[g])
            for w, idx in d.items():
                if w > 0:
                    vg.add(idx, w, "REPLACE")
        self._arm(o)

    # ---- 動作
    def leg(self, s, q, fore, t):
        half = self.speed * self.duty / self.freq / 2
        mid = self.MF if fore else self.MH
        if t is None:
            y, z, a, u = mid, 0., 0., 0.
        else:
            p = (t * self.freq - self.PH[("F" if fore else "H") + q]) % 1
            y, z, on = C.foot(p, self.duty, self.speed, self.freq, .30 if fore else .23, mid)
            a = 1.42 * (ss(p, .42, .76) - ss(p, .74, .985))
            u = 0. if on else math.sin(math.pi * (p - self.duty) / (1 - self.duty)) ** 2
        f = math.tanh((y - mid) / half * 1.1) / math.tanh(1.1)
        toe = V3((s * (.235 if fore else .215), y, z + .0))
        hy, hz = self.HOOF
        fet = toe + V3((s * .012, hy * math.cos(a) + hz * math.sin(a), hz * math.cos(a) - hy * math.sin(a)))
        if fore:
            S = V3((s * .27, .62, 2.826 - .088 * f * f)) + self.chestd(t) * .40 + V3((0, 0, 0 if t is None else .022 * math.cos(TAU * (p - self.duty / 2)) - .022))
            th = math.asin(max(-.9, min(.9, (-.10 + .335 * f + .085 * f * f + .10 * u) / self.LF[0])))
            E = S + V3((s * .015, math.sin(th) * self.LF[0], -math.cos(th) * self.LF[0]))
            K, Fe, r = ik2(E, fet, self.LF[1], self.LF[2], V3((0, 1, .05)))
            self.stretch = max(self.stretch, r)
            return S, E, K, Fe, Fe + (toe - fet)
        H = V3((s * .235, -.82, 2.42)) + self.pelvd(t, s)
        an = .12 + .30 * f + .62 * u
        hock = fet + V3((s * .012, -math.sin(an), math.cos(an))) * self.LH[2]
        St, Hk, r = ik2(H, hock, self.LH[0], self.LH[1], V3((s * .12, 1, .15)))
        self.stretch = max(self.stretch, r)
        return H, St, Hk, Hk + (fet - hock), Hk + (toe - hock)

    def chestd(self, t):
        return V3((0, 0, 0)) if t is None else V3((.040 * math.sin(TAU * (t * self.freq - .52)), 0, .034 * math.cos(TAU * (2 * t * self.freq - .02))))

    def pelvd(self, t, s=0):
        return V3((0, 0, 0)) if t is None else V3((.045 * math.sin(TAU * (t * self.freq - .32)), 0, .026 * math.cos(TAU * (2 * t * self.freq - .60)) + s * .042 * math.sin(TAU * (t * self.freq - .05))))

    def joints(self, t):
        J = {}
        c, p = self.chestd(t), self.pelvd(t)
        J["pelvis"] = (V3((0, -1.05, 2.58)) + p, V3((0, -.60, 2.68)) + p)
        J["lumbar"] = (J["pelvis"][1], V3((0, -.02, 2.72)) + (p + c) * .5)
        J["chest"] = (J["lumbar"][1], V3((0, .62, 2.78)) + c)
        N = [V3(n) for n in self.NECK]
        q = N[0] + c
        ang = 0.
        for k in range(4):
            d = N[k + 1] - N[k]
            ang = 0. if t is None else .058 * self.nod[k](t) * (1.15 - .12 * k) + .012 * math.sin(t * .9 + k * .4)
            yaw = 0. if t is None else (.05 * math.sin(t * .61) + .012 * math.sin(TAU * t * self.freq)) * (k + 1) / 4
            d = Matrix.Rotation(-ang, 3, "X") @ d
            d = Matrix.Rotation(yaw, 3, "Z") @ d
            J[f"N{k}"] = (q, q + d)
            q = q + d
        self.HB0 = N[4] + V3((0, -.02, .09)) if t is None else self.HB0
        hb = q + V3((0, -.02, .09))
        pit = 0. if t is None else .085 * self.nod[3](t) + .02 * math.sin(t * 1.1)
        yaw = 0. if t is None else .10 * math.sin(t * .61 - .5)
        R = Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(pit, 3, "X")
        up = V3((0, -self.HD.z, self.HD.y))
        J["head"] = (hb, hb + R @ self.HD * .62)
        ch = 0. if t is None else self.chew(t)
        j0 = hb + R @ (self.HD * .10 - up * .09)
        J["jaw"] = (j0, j0 + R @ (self.HD * .62 - up * (.035 + .030 * max(0, ch[1])) + V3((.028 * ch[0], 0, 0)))) if t is not None else (j0, j0 + self.HD * .62 - up * .035)
        self.Rh = R
        for s, w in ((-1, "L"), (1, "R")):
            S, E, K, Fk, To = self.leg(s, w, True, t)
            J["F0" + w], J["F1" + w], J["F2" + w], J["F3" + w] = (S, E), (E, K), (K, Fk), (Fk, To)
            H, St, Hk, Fk, To = self.leg(s, w, False, t)
            J["H1" + w], J["H2" + w], J["H3" + w], J["H4" + w] = (H, St), (St, Hk), (Hk, Fk), (Fk, To)
        q = V3((0, -1.17, 2.66)) + p
        for k in range(5):
            sw = 0. if t is None else self.sway[k](t) * (.10 + .10 * k)
            tilt = (.75, .30, .10, .05, .03)[k]
            d = V3((math.sin(sw), -math.sin(tilt) * math.cos(sw), -math.cos(tilt) * math.cos(sw))) * .21
            J[f"T{k}"] = (q, q + d)
            q = q + d
        return J

    @staticmethod
    def chew(t):
        """反芻：下巴畫斜的橢圓。"""
        a = TAU * t * .95
        return math.sin(a), .5 + .5 * math.cos(a + .8)

    def update(self, t):
        C.pose(self.arm, self.joints(t))
        self._keys(t)
        blink = sum(math.exp(-((t - b) / .055) ** 2) for b in (2.95, 6.1, 6.45, 9.7))
        for s, u, la in self.lids:
            for o in (u, la):
                B = Matrix([o["base"][i * 4:i * 4 + 4] for i in range(4)])
                o.matrix_basis = B @ Matrix.Rotation(s * .95 * blink, 4, "Y")
        for s, er in self.ears:
            B = Matrix([er["base"][i * 4:i * 4 + 4] for i in range(4)])
            w = t + (.7 if s > 0 else 0)
            fl = math.exp(-((w % 2.6 - 1.2) / .16) ** 2) * math.sin((w % 2.6 - 1.2) * 26)
            er.matrix_basis = B @ Matrix.Rotation(s * (-.12 - .34 * fl), 4, "Z") @ Matrix.Rotation(s * (.10 + .14 * math.sin(t * .8 + s)), 4, "Y")

    def check(self):
        """滑步、伸展、折點倍數（取樣加倍時最大加速度不能跟著變大）。"""
        hz = 240
        n = int(hz / self.freq)
        self.stretch, slip, low = 0., 0., 9.
        ref = {}
        for i in range(2 * n):
            t = 2 + i / hz
            J = self.joints(t)
            for k, b in (("F", "F3"), ("H", "H4")):
                for q in "LR":
                    p = t * self.freq - self.PH[k + q]
                    low = min(low, J[b + q][1].z)
                    if p % 1 < self.duty:
                        v = J[b + q][1].y + self.speed * t
                        slip = max(slip, abs(v - ref.setdefault((k, q, math.floor(p)), v)))
        def peak(h):
            F = [self.joints(2 + i / h) for i in range(int(h / self.freq))]
            return {b: np.linalg.norm(np.diff([f[b][1][:] for f in F], 2, axis=0), axis=1).max() * h * h for b in F[0]}
        a, b = peak(240), peak(480)
        k = max(b, key=lambda x: b[x] / max(a[x], 4))
        print("TRIS CHECK 滑步 %.4f m｜腳尖最低 %.4f｜腿伸展 %.3f｜折點 %.2f %s" % (slip, low, self.stretch, b[k] / max(a[k], 4), k))


# ---------------------------------------------------------------- 試片場景：乾草原
def grass(n, box, seed=2, h=(.10, .34)):
    k = Nodes("grass")
    g = k.attr("g")
    k.put(k.b.inputs["Base Color"], k.mix(g, k.mix(k.attr("tone"), (.20, .13, .045), (.30, .21, .07)), k.mix(k.attr("tone"), (.55, .40, .16), (.70, .54, .27))))
    k.b.inputs["Roughness"].default_value = .75
    k.b.inputs["Specular IOR Level"].default_value = .2
    rng = np.random.default_rng(seed)
    cl = rng.uniform((box[0], box[2]), (box[1], box[3]), (n // 26, 2))
    c = cl[rng.integers(0, len(cl), n)] + rng.normal(0, .10, (n, 2))
    c[: n // 4] = rng.uniform((box[0], box[2]), (box[1], box[3]), (n // 4, 2))
    H = rng.uniform(*h, n) * np.where(np.arange(n) < n // 4, .5, 1.)
    a = rng.uniform(0, TAU, n)
    b = rng.normal(0, .35, (n, 2)) * H[:, None] + np.array([.05, .02])
    w = np.stack([np.cos(a), np.sin(a)], 1) * .0045 * max(1., h[1] / .5)
    P = np.zeros((n, 5, 3))
    P[:, 0, :2], P[:, 1, :2] = c - w, c + w
    P[:, 2, :2], P[:, 3, :2] = c + b * .35 + w * .8, c + b * .35 - w * .8
    P[:, 2:4, 2] = (H * .6)[:, None]
    P[:, 4, :2], P[:, 4, 2] = c + b, H
    i = np.arange(n) * 5
    F = np.concatenate([np.stack([i, i + 1, i + 2, i + 3], 1)]).tolist() + np.stack([i + 3, i + 2, i + 4], 1).tolist()
    o = obj("grass", P.reshape(-1, 3), F, k.m)
    at = o.data.attributes.new("g", "FLOAT", "POINT")
    at.data.foreach_set("value", np.tile([0, 0, .6, .6, 1], n).astype("f"))
    at = o.data.attributes.new("tone", "FLOAT", "POINT")
    at.data.foreach_set("value", np.repeat(rng.random(n), 5).astype("f"))
    return o


_TREE = {}


def acacia(p, s=1., seed=1):
    """平頂的金合歡：分叉的枝＋一層一層平的葉團。"""
    if seed in _TREE:                                        # 同一種樹只建一次，之後共用網格
        e = bpy.data.objects.new("acacia", None)
        bpy.context.scene.collection.objects.link(e)
        for c in _TREE[seed].children:
            d = c.copy()
            bpy.context.scene.collection.objects.link(d)
            d.parent = e
        e.location, e.scale, e.rotation_euler = p, (s,) * 3, (0, 0, p[1] * 1.7)
        return e
    rng = np.random.default_rng(seed)
    bark, leaf = C.paint("bark", (.16, .11, .075), .85, scale=5, micro=.9), Nodes("leaf")
    leaf.put(leaf.b.inputs["Base Color"], leaf.mix(leaf.attr("tone"), (.045, .070, .018), (.17, .20, .055)))
    leaf.b.inputs["Roughness"].default_value = .6
    O, tips = [], []

    def grow(a, d, L, r, k):
        b = a + d * L
        m = a.lerp(b, .5) + V3(rng.normal(0, .06, 3)) * L
        O.append(flesh([a, m, b], [r, r * .8, r * .62], [r, r * .8, r * .62], 10, 4))
        if k == 0:
            tips.append(b)
            return
        for j in range(3 if k > 1 else 2):
            q = rng.uniform(0, TAU)
            grow(b, (d * .7 + V3((math.cos(q), math.sin(q), .15)) * .85).normalized(), L * rng.uniform(.62, .85), r * .6, k - 1)
    grow(V3((0, 0, -.1)), V3((.12, .05, 1)).normalized(), 2.3, .17, 3)
    V, F, T = [], [], []
    for b in tips:
        for _ in range(520):
            q, r = rng.uniform(0, TAU), .95 * math.sqrt(rng.random())
            c = b + V3((math.cos(q) * r, math.sin(q) * r, .16 * rng.normal() + .12 * (1 - r)))
            u = V3(rng.normal(0, 1, 3)).normalized() * .050
            w = u.cross(V3(rng.normal(0, 1, 3))).normalized() * .018
            V += [c - u, c + w, c + u, c - w]
            F.append(tuple(range(len(V) - 4, len(V))))
            T += [rng.random()] * 4
    lv = obj("leaves", V, F, leaf.m, False)
    at = lv.data.attributes.new("tone", "FLOAT", "POINT")
    at.data.foreach_set("value", np.array(T, "f"))
    e = bpy.data.objects.new("acacia", None)
    bpy.context.scene.collection.objects.link(e)
    for o in O:
        o.data.materials.append(bark)
    for o in O + [lv]:
        o.parent = e
    e.location, e.scale, e.rotation_euler = p, (s,) * 3, (0, 0, seed * 1.7)
    _TREE[seed] = e
    return e


def savanna(sun=(.80, -.40, .40), col=(1, .80, .56), energy=7.6):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("sky")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    tc, sp, rp = N.new("ShaderNodeTexCoord"), N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeValToRGB")
    L.new(tc.outputs["Generated"], sp.inputs[0])
    L.new(sp.outputs[2], rp.inputs[0])
    cr = rp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0., (.95, .74, .50, 1)
    cr.elements[1].position, cr.elements[1].color = .55, (.13, .27, .52, 1)
    e = cr.elements.new(.10)
    e.color = (.70, .71, .70, 1)
    e = cr.elements.new(.24)
    e.color = (.33, .47, .66, 1)
    L.new(rp.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = .52
    d = bpy.data.lights.new("sun", "SUN")
    d.energy, d.color, d.angle = energy, col, .012
    o = bpy.data.objects.new("sun", d)
    sc.collection.objects.link(o)
    o.rotation_euler = V3(sun).to_track_quat("Z", "Y").to_euler()
    d = bpy.data.lights.new("rim", "SUN")                                                        # 從背後來的輪廓光，把背和脖子從天空分出來
    d.energy, d.color, d.angle = 2.2, (1, .90, .78), .05
    o = bpy.data.objects.new("rim", d)
    sc.collection.objects.link(o)
    o.rotation_euler = V3((-.75, -.10, .40)).to_track_quat("Z", "Y").to_euler()
    k = Nodes("soil")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b = k.noise(oc, .35, 6), k.noise(oc, 9, 6)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(a, .3, .7), k.mix(b, (.24, .145, .07), (.40, .26, .13)), k.mix(b, (.36, .27, .11), (.52, .40, .19))))
    k.b.inputs["Roughness"].default_value = .95
    k.put(k.b.inputs["Normal"], k.bump(b, .6, .05))
    V, F, n = [], [], 90
    for i in range(n + 1):
        for j in range(n + 1):
            x, y = (i / n - .5) * 2, (j / n - .5) * 2
            x, y = 420 * x * abs(x), 420 * y * abs(y)
            r = math.hypot(x, y)
            V.append((x, y, ss(r, 90, 400) * (2 + 5 * math.sin(x * .011 + 1) * math.cos(y * .013)) - .0))
    F = [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)]
    fg = k.N.new("ShaderNodeEmission")                                                           # 距離霧：遠處融進天邊
    fg.inputs[0].default_value = (.47, .385, .285, 1)
    cd = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
    mx = k.N.new("ShaderNodeMixShader")
    k.L.new(k.math("SUBTRACT", 1., k.math("POWER", 2.71828, k.math("MULTIPLY", cd, -.0052))), mx.inputs[0])
    k.L.new(k.b.outputs[0], mx.inputs[1])
    k.L.new(fg.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(n for n in k.N if n.type == "OUTPUT_MATERIAL").inputs[0])
    return obj("ground", V, F, k.m)


def giraffe_scene():
    savanna()
    roll = [(grass(70000, (-9, 8, -15, 15)), 3.), (grass(130000, (-70, -8, -55, 75), 4, (.25, .60)), 0.), (grass(90000, (8, 70, -20, 75), 6, (.25, .60)), 0.), (grass(130000, (-260, -65, -160, 260), 7, (.6, 1.3)), 0.), (grass(60000, (60, 220, -20, 220), 8, (.6, 1.3)), 0.)]
    rng = np.random.default_rng(3)
    for k in range(16):                                                                          # 遠處的樹：共用網格
        roll.append((acacia((-rng.uniform(38, 170), rng.uniform(-90, 140), 0), rng.uniform(1.0, 1.7), 1 + k % 3), 0.))
    for x, y, s, k in ((-19, 13, 1.2, 1), (-30, -13, 1.5, 2)):
        roll.append((acacia((x, y, 0), s, k), 0.))
    return roll


SCENE = {"Giraffe": giraffe_scene}
VIEWS = {"Giraffe": [((11.2, 6.4, 1.55), (0, .35, 2.95), 40), ((1.95, 3.55, 5.22), (0, 1.94, 5.22), 60), ((4.3, 1.9, 2.0), (0, .05, 2.45), 40), ((-4.0, -4.6, 1.2), (0, -.35, 1.75), 40)]}
MVIEW = {"Giraffe": ((11.6, 3.4, 1.5), (0, .5, 2.95), 40)}


def _demo(which, out, mode, w, cls=None):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T0 = time.time()
    a = (cls or globals()[which])()
    print("TRIS build %.1fs" % (time.time() - T0))
    modes = mode.split("+")                                  # 例如 check+still02+motion：只排一次隊、只建一次模型
    if "check" in modes:
        a.check()
    if "build" in modes:
        a.update(2.3)
    modes = [m for m in modes if m.startswith(("still", "motion"))]
    if not modes:
        return
    roll = SCENE[which]()
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.clip_start = getattr(a, "near", .1)
    cam.data.clip_end = getattr(a, "clip", 1500)
    sc.render.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    ev.taa_render_samples = 32
    ev.use_raytracing = True
    ev.shadow_ray_count, ev.shadow_step_count = 2, 8
    if which == "Tripod":                                    # 煙：小格子、限定範圍，才不會一塊一塊
        ev.volumetric_tile_size, ev.volumetric_samples, ev.use_volume_custom_range = "2", 160, True
        ev.volumetric_start, ev.volumetric_end, ev.volumetric_sample_distribution = 8., 75., .3
    sc.view_settings.view_transform = "AgX"
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            sc.view_settings.look = lk
            break
        except TypeError:
            pass
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)
    step = roll if callable(roll) else None                    # 場景可以回傳「每格更新」的函數（海面）
    base = [] if step else [(o, o.location.y, span) for o, span in roll]

    def shot(t, v, name):
        p, tgt, lens = v(t) if callable(v) else v                                       # 鏡頭先擺好：面向鏡頭的煙和雲片要讀它的方向
        cam.location, cam.data.lens = V3(p), lens
        cam.rotation_euler = (V3(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
        a.update(t)
        if step:
            step(t)
        for o, y, span in base:
            o.location.y = y - a.speed * (t - 2) % 3 if span else y - a.speed * (t - 2)
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
    for mode in modes:
        ev.taa_render_samples = 32 if mode[0] == "s" else 16
        sc.render.resolution_percentage = 100 if mode[0] == "s" else 50
        if mode[0] == "s":
            for i, v in enumerate(VIEWS[which]):
                if len(mode) == 5 or str(i) in mode[5:]:
                    shot(a.tstill, v, f"s{i}.png")
        else:
            for i in range(9):
                shot(a.t0 + i * a.dt, MVIEW[which], f"m{i}.png")
    print("TRIS done %.0fs" % (time.time() - T0))


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    _demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
