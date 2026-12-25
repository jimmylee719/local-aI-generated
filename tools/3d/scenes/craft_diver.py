"""自由潛水員＋滑橇（連續的皮，不綁骨架）。長片直接 import：
    import craft_diver; d = craft_diver.FreeDiver(parent=None); d.update(t)      # 直立，頭朝 +Z，單位公尺，腰在原點
試片：Blender -b --factory-startup -noaudio -P craft_diver.py -- FreeDiver 輸出資料夾 [still|motion] [寬]
做法（2026-12-25）：軀幹＋頭＋腿用重疊的放樣體素融合成一張皮；手臂每格沿「肩→肘→腕」的平滑曲線重新放樣（IK 給關節），
根部插進肩膀、用 blend_root 接光影，所以手可以真的離開把手去捏鼻子，不會像管子折斷。臉有頭套、面鏡，不做任何真人的長相。
史料：No Limit 是腳朝下站在加重滑橇上沿繩下潛，回程靠氣袋（British Freediving、History.com）。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_subs as K  # noqa: E402
from craft_station import bar, block, drum  # noqa: E402

TAU = C.TAU
VIEWS = {"FreeDiver": [((.50, 1.36, .10), (0, 0, .055), 38), ((.17, .44, .25), (0, .02, .185), 46), ((-.78, -.60, .26), (0, 0, .10), 40), ((.34, .50, -.18), (.0, .0, -.33), 40)]}


def sections(name, st, mat, parent, seg=48, sub=10):
    """斷面放樣（任意方向）：st＝[(中心, 半寬, 半厚, 方圓度)]，斷面垂直於中心線，寬的方向是世界 X。"""
    P = np.array([s[0] for s in st], float)
    k = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    u = np.linspace(0, k[-1], (len(st) - 1) * sub + 1)
    c = np.stack([S.curve(k, P[:, i])(u) for i in range(3)], -1)
    w, h, e = (S.curve(k, [s[i] for s in st])(u) for i in (1, 2, 3))
    T = np.gradient(c, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    X = np.array([1., 0, 0]) - T * T[:, :1]
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    Y = np.cross(T, X)
    a = np.linspace(0, TAU, seg, endpoint=False)
    ca, sa = np.cos(a)[None], np.sin(a)[None]
    x, y = w[:, None] * np.sign(ca) * np.abs(ca) ** (2 / e[:, None]), h[:, None] * np.sign(sa) * np.abs(sa) ** (2 / e[:, None])
    V = c[:, None] + X[:, None] * x[..., None] + Y[:, None] * y[..., None]
    n = len(u)
    F = [(i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j) for i in range(n - 1) for j in range(seg)]
    return S.mesh(name, V.reshape(-1, 3), F + [tuple(reversed(range(seg))), tuple(range((n - 1) * seg, n * seg))], mat, parent, rest=False)


def neoprene(name, col, panel, seams):
    """防寒衣：細緻的布面、縫線（seams＝[(軸, 位置)]，用靜止座標畫）、側邊色塊（頂點屬性 panel）、皺褶處變亮的反光。"""
    k = S.Nodes(name)
    p = k.rest()
    a = k.N.new("ShaderNodeAttribute")
    a.attribute_name = "panel"
    big, weave = k.noise(p, 5, 6, .6), k.noise(p, 420, 2, .5)
    c = k.mix(k.ramp(big, .35, .7), col, tuple(x * 1.7 for x in col))
    c = k.mix(k.ramp(a.outputs["Fac"], .45, .55), c, k.mix(k.ramp(big, .3, .7), panel, tuple(x * .7 for x in panel)))
    edge = k.ramp(k.math("ABSOLUTE", k.math("SUBTRACT", a.outputs["Fac"], .5)), .0, .10, 1, 0)      # 色塊邊緣的車縫線
    c = k.mix(k.math("MULTIPLY", edge, .7), c, (.30, .31, .32))
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, 26, 5), .3, .7, .44, .62))
    k.b.inputs["Sheen Weight"].default_value = .12
    n = k.bump(k.noise(k.rest((1, 1, 2.4)), 17, 5, .55, .5), .26, .008)
    n = k.bump(edge, .5, .002, n)
    k.put(k.b.inputs["Normal"], k.bump(weave, .10, .0006, n))
    return k.m


class FreeDiver:
    L, freq, soft = 3.3, .30, True
    tstill, t0 = 3., .6
    mview = ((.30, .84, .20), (0, 0, .165), 42)

    def __init__(self, parent=None, seed=6):
        self.root = r = K.empty("freediver", parent)
        self.man = m = K.empty("man", r)
        M = self.M = K.sub_mats("fd_")
        suit = neoprene("fd_suit", (.013, .014, .017), (.030, .13, .20), [])
        dummy = S.simple("tmp", (.1, .1, .1), .5)
        # ------------------------------------------------ 軀幹、頭、腿：疊起來再融合
        parts = [
            sections("torso", [((0, .000, -.10), .155, .110, 2.3), ((0, .000, .02), .158, .112, 2.3), ((0, .004, .13), .140, .102, 2.3), ((0, .010, .26), .158, .112, 2.4), ((0, .012, .38), .180, .124, 2.5), ((0, .004, .47), .176, .108, 2.4), ((0, -.006, .535), .120, .080, 2.1), ((0, -.004, .575), .070, .066, 2.0)], dummy, m),
            sections("neck", [((0, -.006, .52), .072, .070, 2), ((0, .004, .60), .062, .066, 2), ((0, .012, .68), .064, .074, 2)], dummy, m),
            sections("head", [((0, .022, .615), .030, .030, 2), ((0, .024, .640), .058, .076, 2.1), ((0, .018, .685), .072, .096, 2.1), ((0, .010, .740), .079, .102, 2.05), ((0, .002, .800), .078, .102, 2), ((0, -.006, .845), .062, .082, 2), ((0, -.010, .872), .030, .040, 2)], dummy, m),
        ]
        for s in (-1, 1):
            hip, knee, ank = (s * .088, .0, -.08), (s * .098, .062, -.50), (s * .088, .012, -.905)
            parts += [
                sections("thigh", [((s * .080, 0, -.02), .090, .105, 2.1), (hip, .092, .104, 2.1), ((s * .096, .024, -.24), .083, .092, 2.05), ((s * .098, .048, -.40), .064, .070, 2), (knee, .056, .063, 2.05), ((s * .098, .058, -.56), .052, .060, 2)], dummy, m),
                sections("calf", [((s * .098, .060, -.47), .052, .058, 2), ((s * .098, .040, -.58), .056, .064, 2), ((s * .096, .020, -.66), .059, .068, 2), ((s * .092, .012, -.78), .044, .050, 2), (ank, .036, .041, 2), ((s * .088, .012, -.95), .037, .044, 2)], dummy, m),
                sections("foot", [((s * .088, -.050, -.955), .030, .026, 2.2), ((s * .088, -.025, -.960), .037, .040, 2.3), ((s * .089, .030, -.962), .040, .040, 2.4), ((s * .092, .100, -.975), .046, .028, 2.5), ((s * .094, .165, -.982), .044, .020, 2.4), ((s * .092, .200, -.984), .026, .013, 2.2)], dummy, m),
                sections("deltoid", [((s * .110, .000, .498), .046, .052, 2), ((s * .162, .003, .470), .056, .062, 2), ((s * .196, .004, .425), .046, .053, 2)], dummy, m, 32),
                sections("trap", [((s * .022, -.016, .630), .034, .036, 2), ((s * .062, -.014, .572), .040, .038, 2), ((s * .110, -.008, .532), .038, .036, 2), ((s * .152, -.002, .500), .034, .038, 2)], dummy, m, 28),
                sections("pec", [((s * .030, .090, .375), .050, .022, 2), ((s * .085, .090, .380), .062, .024, 2), ((s * .140, .074, .400), .046, .030, 2)], dummy, m, 28),
                sections("glute", [((s * .075, -.055, -.010), .058, .050, 2), ((s * .080, -.068, -.070), .072, .060, 2), ((s * .080, -.045, -.135), .058, .050, 2)], dummy, m, 28),
            ]
        vl = bpy.context.view_layer
        bpy.ops.object.select_all(action="DESELECT")
        for o in parts:
            o.select_set(True)
        vl.objects.active = parts[0]
        bpy.ops.object.join()
        o = self.body = parts[0]
        for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=.0055)), ("SMOOTH", dict(factor=.5, iterations=24))):
            md = o.modifiers.new(kind, kind)
            for a_, v_ in kw.items():
                setattr(md, a_, v_)
            bpy.ops.object.modifier_apply(modifier=md.name)
        V = S.SpermWhale._co(o)
        N = np.empty(len(V) * 3, "f")
        o.data.vertices.foreach_get("normal", N)
        N = N.reshape(-1, 3).astype(float)
        x, y, z = V.T
        # 融合後再推起伏：衣服皺褶（膝後、腰、腳踝）、肌肉、臉
        fold = lambda c, w, n, amp, ph=0.: amp * np.sin((z - c) * n * .8 + 7.0 * S.fbm(V, 7, 9, 3) + ph) * np.exp(-((z - c) / w) ** 2)
        h = fold(-.50, .075, 190, .0022) * S.smooth(-y, -.10, -.02) + fold(.06, .10, 120, .0018) + fold(-.90, .045, 260, .0026) + fold(-.11, .055, 150, .0026)
        h += .0022 * S.fbm(V * [1, 1, .5], 16, 13, 3) * S.smooth(-z, -.56, -.50)
        h += -.006 * np.exp(-(x / .012) ** 2) * S.smooth(z, .10, .2) * S.smooth(-z, -.46, -.40) * (y > 0)
        h += -.007 * np.exp(-(x / .014) ** 2) * S.smooth(z, -.02, .1) * S.smooth(-z, -.46, -.36) * (y < 0)
        face = S.smooth(y, .060, .085) * S.smooth(z, .625, .640)
        q = lambda cx, cz, wx, wz: np.exp(-(((np.abs(x) - cx) / wx) ** 2 + ((z - cz) / wz) ** 2))
        h += face * (.0085 * q(0, .6905, .021, .0052) + .0100 * q(0, .6795, .018, .0058) - .0055 * q(0, .6852, .026, .0022) + .010 * q(0, .655, .020, .014) - .004 * q(0, .668, .022, .005)
                     + .005 * q(.040, .700, .016, .018) - .0025 * q(0, .702, .005, .008))
        V = V + N * h[:, None]
        o.data.vertices.foreach_set("co", V.astype("f").ravel())
        self.V0 = V
        at = o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT")
        at.data.foreach_set("vector", V.astype("f").ravel())
        o.data.materials.clear()
        o.data.materials.append(suit)
        o.data.materials.append(self._skin())
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
        x, y, z = V.T
        side = S.smooth(np.abs(x) - (.118 - .05 * S.smooth(-z, .05, .2) + .012 * np.sin(z * 7)), -.02, .02) * S.smooth(-z, -.44, -.36) * S.smooth(z, -.84, -.78)
        S.paint_attr(o, "panel", side)
        op = np.hypot(x / .053, (z - .706) / .066)                                         # 頭套的開口：橢圓
        C_ = np.empty(len(o.data.polygons) * 3, "f")
        o.data.polygons.foreach_get("center", C_)
        C_ = C_.reshape(-1, 3)
        o.data.polygons.foreach_set("material_index", ((np.hypot(C_[:, 0] / .053, (C_[:, 2] - .706) / .066) < 1) & (C_[:, 1] > .045)).astype("i"))
        o.data.update()
        surf = lambda a, b: self._front(a, b)
        # 頭套開口的滾邊
        U = np.linspace(0, TAU, 73)
        K.tube("hoodrim", [(.054 * math.cos(u), surf(.054 * math.cos(u), .706 + .067 * math.sin(u)) + .001, .706 + .067 * math.sin(u)) for u in U], .0042, M["rubber"], m, 10)
        self._mask(M, m, surf)
        self._gear(M, m, suit)
        self._sled(M, r)
        self._arms(M, suit, m)
        self._water(r, seed)
        self.b = S.Bender([self.body], 0., -1.)
        self.update(0)

    _co = staticmethod(S.SpermWhale._co)

    def _front(self, x, z):
        """臉的正面在 (x, z) 的 y。"""
        V = self.V0
        k = V[(V[:, 1] > .02) & (np.abs(V[:, 0] - x) < .012) & (np.abs(V[:, 2] - z) < .012)]
        d = np.hypot(k[:, 0] - x, k[:, 2] - z)
        w = np.exp(-(d / .004) ** 2) + 1e-6
        return float((k[:, 1] * w).sum() / w.sum())

    @staticmethod
    def _skin():
        k = S.Nodes("fd_skin")
        p = k.rest()
        c = k.mix(k.ramp(k.noise(p, 22, 6, .6), .35, .68), (.46, .26, .185), (.38, .185, .135))
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(p, sp.inputs[0])
        d = k.math("ADD", k.math("POWER", k.math("DIVIDE", sp.outputs[0], .023), 2.), k.math("POWER", k.math("DIVIDE", k.math("SUBTRACT", sp.outputs[2], .685), .0115), 2.))
        c = k.mix(k.ramp(d, .7, 1.15, .75, 0), c, (.30, .085, .080))                       # 嘴唇（冷水裡偏深）
        k.put(k.b.inputs["Base Color"], c)
        k.b.inputs["Subsurface Weight"].default_value, k.b.inputs["Subsurface Scale"].default_value = .25, .012
        k.b.inputs["Subsurface Radius"].default_value = (1., .35, .2)
        k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, 90, 3), .3, .7, .36, .52))
        k.put(k.b.inputs["Normal"], k.bump(k.noise(p, 420, 3, .6), .16, .0008))
        return k.m

    def _mask(self, M, m, surf):
        """低容積面鏡：矽膠裙、鏡框、兩片鏡片、鼻袋、扣具、頭帶。"""
        sil = C.paint("fd_sil", (.012, .012, .014), .42, coat=.2, scale=30, micro=.03)
        lens = C.paint("fd_lens", (.008, .013, .018), .03, coat=1, scale=30, micro=0)
        zc = .742
        out = lambda u: (.066 * np.sign(math.cos(u)) * abs(math.cos(u)) ** .72, zc + .030 * np.sign(math.sin(u)) * abs(math.sin(u)) ** .72 - .006 * math.cos(u) ** 2)
        U = np.linspace(0, TAU, 97)[:-1]
        yb = [surf(*(lambda a: (a[0] * .93, a[1]))(out(u))) for u in U]
        rings = [(1.05, 1.08, -.006, None), (1.03, 1.05, .010, None), (.97, .96, .024, None), (.90, .84, .031, None)]
        V = []
        for sx, sz, dy, _ in rings:
            for u, y0 in zip(U, yb):
                a, b = out(u)
                y = y0 + dy if dy < .012 else .108 + dy - .30 * (a * sx) ** 2 * 4
                V.append((a * sx, y, zc + (b - zc) * sz))
        n = len(U)
        S.mesh("skirt", V, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(3) for j in range(n)], sil, m, rest=False)
        fy = lambda a: .139 - 1.2 * a * a
        for s in (-1, 1):                                                                # 鏡片＋框
            f = lambda u, k: (s * (.0325 + .0265 * k * np.sign(math.cos(u)) * abs(math.cos(u)) ** .7), zc - .001 + .0215 * k * np.sign(math.sin(u)) * abs(math.sin(u)) ** .7 - .004 * k * max(0, math.cos(u)) ** 2)
            K.tube("rim", [(a, fy(a) + .0005, b) for a, b in (f(u, 1.03) for u in np.linspace(0, TAU, 65))], .0036, M["dark"], m, 10)
            Q = np.linspace(.02, 1, 7)
            Vv = [(a, fy(a) - .001 + .0012 * (1 - k * k), b) for k in Q for a, b in (f(u, k) for u in np.linspace(0, TAU, 65)[:-1])]
            S.mesh("lens", Vv, [(i * 64 + j, i * 64 + (j + 1) % 64, (i + 1) * 64 + (j + 1) % 64, (i + 1) * 64 + j) for i in range(6) for j in range(64)], lens, m, rest=False)
        sections("nose", [((0, .126, .748), .010, .012, 2), ((0, .137, .732), .013, .013, 2.2), ((0, .143, .717), .0165, .015, 2.3), ((0, .136, .706), .013, .010, 2.2)], sil, m, 32, 8)
        for dz in (-.0085, .0085):                                                       # 頭帶：兩條，繞到後腦
            P = []
            for u in np.linspace(-.28, math.pi + .28, 60):
                a = np.array([math.cos(u), -math.sin(u)])
                k = self.V0[np.abs(self.V0[:, 2] - (.748 + dz * 1.4)) < .010]
                d = k[:, :2] - [0, .006]
                P.append((*(np.array([0, .006]) + a * (np.max((d @ a)[(d @ a) > .96 * np.linalg.norm(d, axis=1)]) + .0025)), .748 + dz * (.6 + 1.1 * math.sin(max(0, min(math.pi, u))))))
            K.tube("strap", P, .0042, sil, m, 8)
        for s in (-1, 1):
            block((s * .0745, .076, .746), (.013, .024, .022), [M["dark"]], m, .003)
            C.rivets("bk", [((s * .0812, .076, .746), (s, 0, 0))], .0042, M["steel"], m, 14)

    def _gear(self, M, m, suit):
        """腰帶＋鉛塊、扣、右腕深度錶另掛在手臂上、小腿上的雷射反光條。"""
        V = self.V0
        P = []
        for u in np.linspace(0, TAU, 73):
            a = np.array([math.cos(u), math.sin(u)])
            k = V[np.abs(V[:, 2] - .015) < .010][:, :2]
            P.append((*(a * (np.max((k @ a)[(k @ a) > .985 * np.linalg.norm(k, axis=1)]) + .004)), .015))
        P = np.array(P)
        n = len(P) - 1
        Vv = [tuple(P[i] * [f, f, 1] + [0, 0, dz]) for f, dz in ((1.0, -.021), (1.035, -.021), (1.035, .021), (1.0, .021)) for i in range(n)]
        o = S.mesh("belt", Vv, [(a * n + i, a * n + (i + 1) % n, (a + 1) % 4 * n + (i + 1) % n, (a + 1) % 4 * n + i) for a in range(4) for i in range(n)], M["rubber"], m, rest=False)
        K.bm_fix(o)
        C.finish(o, .002, None, 2)
        lead = C.paint("fd_lead", (.16, .165, .175), .5, .6, scale=22)
        for u in (.35, .85, 2.3, 2.8, 3.7, 4.2, 5.2, 5.7):
            i = int(u / TAU * n)
            e = K.empty("lead", m, Vector(P[i]) * 1.045, (P[i][0], P[i][1], 0))
            C.finish(block((0, .006, 0), (.062, .024, .056), [lead], e, .007), .002)
        e = K.empty("buckle", m, Vector(P[n // 4]) * 1.05, (0, 1, 0))
        block((0, .005, 0), (.060, .012, .054), [M["steel"]], e, .003)
        block((.004, .013, 0), (.044, .006, .030), [M["dark"]], e, .002)

    def _sled(self, M, r):
        """滑橇：導繩穿過的主管、滾輪座、踏板、把手和煞車桿、流線配重、氣瓶、收在頂上的氣袋、深度電腦、燈。"""
        X = self.sl = K.empty("sled", r)
        Y = -.155                                                                        # 主管在人的背後
        al = M["steel"]
        bar((0, Y, -1.52), (0, Y, 1.12), .024, al, X, 28)
        C.finish(drum([(-.42, .012), (-.36, .062), (-.18, .105), (.06, .112), (.22, .080), (.30, .030)], 64, [M["orange"]], K.empty("nose", X, (0, Y, -1.52), (0, 0, 1)), "ballast"), .008, None, 3)
        for zz, rr in ((-.10, .113), (.03, .1145)):
            C.finish(K.Bathysphere._ring(K.empty("band", X, (0, Y, -1.52), (0, 0, 1)), [(zz - .012, rr - .004), (zz - .012, rr + .003), (zz + .012, rr + .003), (zz + .012, rr - .004)], al, 64), .002, None, 1)
        for k in range(3):                                                              # 尾翼
            a = TAU * k / 3 + math.pi / 2
            c, s = math.cos(a), math.sin(a)
            S.foil("fin", [((c * .03, Y + s * .03, -1.28), (c * .03, Y + s * .03, -1.06), .014), ((c * .125, Y + s * .125, -1.20), (c * .125, Y + s * .125, -1.05), .008)], M["dark"], X, 24, 6)
        for z in (-1.02, .86):                                                          # 滾輪座：前後兩輪夾住導繩
            block((0, Y - .045, z), (.052, .075, .110), [M["dark"]], X, .008)
            for dy in (-.085, -.005):
                C.finish(drum([(-.014, .021), (-.005, .016), (.005, .016), (.014, .021)], 32, [M["brass"]], K.empty("rl", X, (0, Y - .045 + dy * .5, z + dy * .4), (1, 0, 0)), "roller"), .002, None, 1)
            K.hexbolts("rb", [((s * .027, Y - .045 + dy, z + dz), (s, 0, 0), .3) for s in (-1, 1) for dy in (-.025, .025) for dz in (-.04, .04)], .0052, .005, al, X)
        plate = block((0, .035, -1.008), (.290, .330, .010), [M["dark"]], X, .003)
        for i in range(7):                                                              # 防滑條
            block((0, -.085 + .040 * i, -1.0005), (.250, .008, .005), [M["rubber"]], X, .001)
        for s in (-1, 1):
            K.tube("stay", K.spline([(s * .02, Y, -1.13), (s * .10, -.06, -1.06), (s * .125, .08, -1.02)], 20), .011, al, X)
            K.tube("strap", K.spline([(s * .145, .07, -1.0), (s * .150, .07, -.945), (s * .092, .078, -.925), (s * .036, .07, -.945), (s * .040, .07, -1.0)], 30), .0070, M["rubber"], X, 8)
        # 把手：從主管往前繞出來，兩邊握把
        self.hz = .30
        for s in (-1, 1):
            K.tube("handle", K.spline([(0, Y, .20), (s * .13, Y - .01, .20), (s * .262, -.03, .235), (s * .275, .16, .285), (s * .215, .268, self.hz), (s * .03, .292, self.hz)], 70), .0125, al, X, 16)
            K.tube("grip", K.spline([(s * .245, .235, self.hz - .003), (s * .200, .275, self.hz), (s * .120, .288, self.hz)], 40), [.0165 + .0010 * math.sin(i * 1.6) for i in range(40)], M["rubber"], X, 16)
        C.finish(drum([(-.055, .017), (.055, .017)], 28, [M["dark"]], K.empty("clamp", X, (0, .292, self.hz), (1, 0, 0)), "clamp"), .003, None, 2)
        K.tube("brake", K.spline([(.02, .295, self.hz - .012), (.09, .325, self.hz - .030), (.17, .318, self.hz - .040), (.215, .295, self.hz - .040)], 26), .0055, al, X, 10)      # 金屬色：橘色會和安全繩混成「斷掉的管子」
        K.tube("brakec", K.spline([(.01, .300, self.hz - .02), (-.02, .30, .12), (-.10, .10, .02), (-.05, Y + .01, -.10), (-.02, Y - .02, -.90)], 60), .0040, M["rubber"], X, 8)
        # 深度電腦：夾在把手中間，亮著
        q = K.empty("comp", X, (0, .305, self.hz + .045), (0, -.55, .83))
        C.finish(block((0, 0, 0), (.080, .024, .060), [M["dark"]], q, .007), .002)
        block((0, .0125, 0), (.062, .003, .042), [K.glow("fd_scr", (.20, .75, 1.), 1.6)], q, .001)
        # 氣瓶和軟管
        C.finish(drum([(-.24, .020), (-.215, .050), (.17, .052), (.215, .038), (.235, .018), (.275, .016)], 48, [M["yellow"]], K.empty("cyl", X, (0, Y - .115, .20), (0, 0, 1)), "tank"), .004, None, 3)
        for z in (.06, .32):
            C.finish(K.Bathysphere._ring(K.empty("tb", X, (0, Y - .115, z), (0, 0, 1)), [(-.012, .052), (-.012, .056), (.012, .056), (.012, .052)], al, 48), .001, None, 1)
            block((0, Y - .045, z), (.030, .060, .022), [al], X, .003)
        C.finish(drum([(-.03, .016), (.03, .016)], 20, [M["brass"]], K.empty("vk", X, (0, Y - .115, .485), (1, 0, 0)), "valve"), .003, None, 2)
        K.tube("hose", K.spline([(.03, Y - .115, .485), (.085, Y - .10, .56), (.060, Y - .03, .84), (.012, Y + .02, 1.10)], 50), .0085, M["rubber"], X, 10)
        for s in (-1, 1):
            K.led(X, (s * .145, .245, self.hz - .085), (s * .12, 1, -.45), .026, M, 26.)
            bar((s * .145, .262, self.hz - .010), (s * .145, .245, self.hz - .062), .005, al, X)
        # 導繩（標準的白繩，每一段有色標）
        n = 200
        cord = K.rope("line", np.stack([np.zeros(n), np.full(n, Y - .058), np.linspace(-7, 7, n)], 1), .0075, S.simple("fd_rope", (.62, .60, .52), .8), r, 3, .035)[0]
        for z in np.arange(-6, 6.1, 1.):
            C.finish(drum([(-.018, .0092), (.018, .0092)], 16, [M["orange"]], K.empty("tag", r, (0, Y - .058, z), (0, 0, 1)), "tag"), .001, None, 1)
        # 氣袋：還沒充氣，被水流往上拖，布會抖
        self.bag_mat = C.paint("fd_bag", (.72, .16, .02), .55, scale=8, grime=.25)
        self.bn, self.bm = 56, 72
        self.bag = S.mesh("bag", self._bagv(0.), [(i * self.bm + j, i * self.bm + (j + 1) % self.bm, (i + 1) * self.bm + (j + 1) % self.bm, (i + 1) * self.bm + j) for i in range(self.bn - 1) for j in range(self.bm)] + [tuple(range((self.bn - 1) * self.bm, self.bn * self.bm))], self.bag_mat, X, rest=False)
        self.webs = [K.tube("web", [(0, 0, q) for q in np.linspace(0, 1, 24)], .0045, M["dark"], X, 8) for _ in range(4)]
        # 腕繩：另一條會飄的東西
        self.lan = K.tube("lanyard", [(0, 0, q) for q in np.linspace(0, 1, 40)], .0042, M["orange"], X, 8)
        rail = np.asarray(K.spline([(0, Y, .20), (.13, Y - .01, .20), (.262, -.03, .235), (.275, .16, .285), (.215, .268, self.hz), (.03, .292, self.hz)], 70))
        i = int(np.argmin(np.abs(rail[:35, 1] - .02)))                                 # 握環側邊的扣環：繩子末端一定要接在東西上
        self.lan0 = rail[i]
        K.tube("clamp", rail[i - 2:i + 3], .0185, M["dark"], X, 16)

    def _bagv(self, t):
        u = np.linspace(0, 1, self.bn)[:, None]
        a = np.linspace(0, TAU, self.bm, endpoint=False)[None]
        R = .125 * np.sin(math.pi * np.clip(.16 + .80 * u, 0, 1)) ** .7 * (1 - .15 * u)
        fl = .030 * np.sin(a * 5 + 5 * u + 1.3 * np.sin(t * 3.1)) * (1 - .4 * u) + .012 * np.sin(a * 11 - t * 7 + u * 13)      # 沒充氣的布：深的直褶＋抖動
        R = R * (1 + 2.6 * fl) + .004
        flat = 1 - .30 * np.sin(t * .9 + u * 3) ** 2
        cx = .060 * u ** 1.4 * np.sin(t * 2.3 - 3.2 * u) + .02 * u
        cy = .050 * u ** 1.4 * np.sin(t * 1.9 - 2.8 * u + 1.2)
        z = 1.30 + .62 * u + .010 * np.sin(a * 5 + t * 2) * u
        return np.stack([cx + R * np.cos(a), -.155 + cy + R * flat * np.sin(a), z + 0 * a], -1).reshape(-1, 3)

    def _arms(self, M, suit, m):
        self.arms = []
        glove = C.paint("fd_glove", (.020, .021, .024), .62, scale=40, micro=.3)
        for s in (-1, 1):
            n, seg = 90, 40
            G = self._armv(s, 0.)[0]
            o = S.mesh("arm", G, [(i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j) for i in range(n - 1) for j in range(seg)] + [tuple(range((n - 1) * seg, n * seg))], suit, m)
            q = np.repeat(np.linspace(0, 1, n), seg)
            an = np.tile(np.linspace(0, TAU, seg, endpoint=False), n)
            at = o.data.attributes["rest"]                                             # 材質用「攤直的手臂」當座標，皺紋不會因為彎手而亂跑
            at.data.foreach_set("vector", np.stack([.05 * np.cos(an) + s * .4, .05 * np.sin(an), q * .6], -1).astype("f").ravel())
            S.paint_attr(o, "panel", S.smooth(np.cos(an - 1.2), .25, .55) * S.smooth(q, .335, .36) * S.smooth(-q, -.93, -.88))
            C.blend_root(o, self.body, np.maximum(1 - S.smooth(q, .08, .16), C.near_weight(o, self.body, .004, .030)) * (q < .34))
            h = K.empty("hand", m)
            self._hand(h, glove, s)
            if s > 0:                                                                  # 腕上的深度錶
                w = self.watch = K.empty("watch", m)
                C.finish(K.Bathysphere._ring(w, [(-.011, .037), (.011, .037), (.011, .0405), (-.011, .0405)], M["rubber"], 40), .001, None, 1)
                f = K.empty("wf", w, (0, 0, .041), (0, 0, 1))
                C.finish(drum([(-.004, .021), (.008, .020), (.011, .017)], 40, [M["steel"]], f, "case"), .001, None, 2)
                drum([(.0085, .0155), (.0115, .0150)], 40, [K.glow("fd_dial", (.35, .95, .75), 1.1)], f, "dial")
            self.arms.append((s, o, h))

    def _hand(self, h, mat, s):
        """握拳的手（局部：+Y＝手指根方向、手心朝 −Z、握住沿 X 的把手）。手掌＋四指各三節彎曲＋拇指，融合成一張皮。"""
        live = s > 0                                                                   # 右手的食指和拇指每格重畫：握把手 → 兩指捏鼻
        P = [sections("palm", [((0, -.020, .004), .027, .021, 2.2), ((0, .010, .006), .033, .020, 2.4), ((0, .045, .010), .041, .0185, 2.6), ((0, .078, .008), .041, .0165, 2.6), ((0, .094, .001), .036, .013, 2.4)], mat, h, 36, 8)]
        for i, (x, r_, ln) in enumerate(((.030, .0098, .98), (.010, .0104, 1.06), (-.010, .0100, 1.0), (-.029, .0088, .84))):
            c, R = np.array([x, .078, -.022]), .0265 * ln                               # 手指繞著把手彎：圓弧
            pts = [c + np.array([-.002 * i * q, R * math.cos(1.25 - 3.9 * q), R * math.sin(1.25 - 3.9 * q)]) for q in np.linspace(0, 1, 22)]
            rr = [r_ * (1 + .09 * math.cos(q * TAU * 2.6)) * (1 - .16 * q) * math.sqrt(max(.05, 1 - max(0, (q - .93) / .072) ** 2)) for q in np.linspace(0, 1, 22)]
            if live and i == 3:
                T1 = K.spline([(-.029, .070, .004), (-.026, .106, -.002), (-.014, .134, -.024), (-.002, .130, -.062), (-.002, .120, -.078)], 22)
                self.dig = [(K.tube("index", pts, rr, mat, h, 14), np.array(pts), np.array(T1), np.array(rr))]
                continue
            P.append(K.tube("finger", pts, rr, mat, h, 14))
        P += [K.tube("knuckle", [(x, y_, z_) for y_, z_ in ((.070, .012), (.082, .0175), (.094, .010))], [.0085, .0118, .0095], mat, h, 12) for x in (.030, .010, -.010, -.029)]      # 指節
        T = K.spline([(s * -.024, .012, -.004), (s * -.046, .036, -.016), (s * -.044, .064, -.036), (s * -.024, .084, -.050), (s * -.008, .092, -.052)], 24)
        rt = [(.0135 - .0038 * q) * math.sqrt(max(.05, 1 - max(0, (q - .92) / .083) ** 2)) for q in np.linspace(0, 1, 24)]
        th = K.tube("thumb", T, rt, mat, h, 14)
        if live:
            T1 = K.spline([(-.022, .012, -.004), (-.050, .036, -.022), (-.060, .070, -.046), (-.046, .104, -.068), (-.035, .116, -.077)], 24)
            self.dig.append((th, np.array(T), np.array(T1), np.array(rt)))
        else:
            P.append(th)
        bpy.ops.object.select_all(action="DESELECT")
        for o in P:
            o.select_set(True)
        bpy.context.view_layer.objects.active = P[0]
        bpy.ops.object.join()
        o = P[0]
        for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=.0022)), ("SMOOTH", dict(factor=.5, iterations=5))):
            md = o.modifiers.new(kind, kind)
            for a_, v_ in kw.items():
                setattr(md, a_, v_)
            bpy.ops.object.modifier_apply(modifier=md.name)
        o.data.materials.clear()
        o.data.materials.append(mat)
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))

    def pinch(self, t):
        """右手去捏鼻子平衡耳壓：0＝握把手、1＝在鼻子；6 秒一次，去得快、停一下、回來慢。"""
        u = (t / 6.) % 1
        return float(S.smooth(u, .16, .36) * (1 - S.smooth(u, .60, .86)))

    def _target(self, s, t):
        """手腕位置和手的姿勢（手指方向、手背方向）。"""
        g, gd, gb = Vector((s * .168, .206, self.hz + .020)), Vector((-s * .10, .93, -.02)), Vector((-s * .12, .10, 1.))
        if s < 0:
            return g, gd, gb
        k = self.pinch(t)
        nd, nb = Vector((-.30, -.34, .89)).normalized(), Vector((.52, .80, .30))         # 手從下面伸上來，鏡頭才看得到鼻子和兩指
        nx = nd.cross(nb).normalized()
        n = Vector((0, .155, .704)) - (nx * -.018 + nd * .118 + nx.cross(nd) * -.076)   # 指尖剛好夾在鼻袋兩側
        mid = math.sin(math.pi * k) * .055
        p = g.lerp(n, k) + Vector((.5 * mid, mid, 0))
        return p, gd.lerp(nd, k).normalized(), gb.lerp(nb, k).normalized()

    def _armv(self, s, t):
        n, seg = 90, 40
        sh = Vector((s * .172, .005, .456)) + (Vector((-.006, .014, .016)) * self.pinch(t) if s > 0 else Vector())      # 舉手時肩頭跟著往前上抬
        w, d, b = self._target(s, t)
        el, w = C.ik(sh, w, .285, .262, (s * .85, -.35, -.75))
        # 肩→肘→腕：關節附近用圓滑的彎，不是折角
        u = np.linspace(0, 1, n)
        A = np.array([sh - (el - sh) * .16, sh, el, w, w + (w - el) * .02])
        k = .285 / (.285 + .262)
        P = np.where(u[:, None] < k, np.array(sh) + (np.array(el - sh)) * (u / k)[:, None], np.array(el) + np.array(w - el) * ((u - k) / (1 - k))[:, None])
        bl = np.exp(-((u - k) / .075) ** 2)[:, None]
        ker = np.exp(-(np.arange(-9, 10) / 4.5) ** 2)
        ker /= ker.sum()
        Q = np.stack([np.convolve(np.pad(P[:, i], 9, "edge"), ker, "valid") for i in range(3)], -1)
        P = P * (1 - bl) + Q * bl
        T = np.gradient(P, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        up = np.array((el - sh).cross(w - el).normalized())
        U = up - T * (T @ up)[:, None]
        U /= np.linalg.norm(U, axis=1, keepdims=True)
        W = np.cross(T, U)
        R = S.curve([0, .05, .17, .30, .44, .52, .62, .74, .90, 1.0], [.022, .040, .0545, .051, .042, .040, .0425, .038, .029, .0275])(u)
        bend = 1 - max(-1., min(1., (el - sh).normalized().dot((w - el).normalized())))
        a = np.linspace(0, TAU, seg, endpoint=False)
        ins = np.cos(a)[None] * np.sign(float(np.dot(W[n // 2], np.array(sh + w) / 2 - np.array(el))))
        fold = .0028 * np.sin((u[:, None] - k) * 150 + 1.5 * np.sin(a * 2)[None]) * np.exp(-((u - k) / .075) ** 2)[:, None] * (.4 + bend * 1.3) * (.5 + .5 * ins)
        fold = fold + .0018 * np.sin(u[:, None] * 95 + 2 * np.sin(a * 3)[None]) * (.4 + .6 * np.exp(-((u - .95) / .05) ** 2)[:, None])
        RR = R[:, None] + fold + .006 * (.5 - .5 * ins) * np.exp(-((u - k) / .035) ** 2)[:, None]
        G = P[:, None] + (W[:, None] * np.cos(a)[None, :, None] + U[:, None] * np.sin(a)[None, :, None] * .94) * RR[..., None]
        return G.reshape(-1, 3), w, d, b, T[-1], P[int(n * .93)], U[-1]

    def _water(self, r, seed):
        """往下潛時水往上流：細氣泡從身體和滑橇邊往上飄過。"""
        g = np.random.default_rng(seed)
        self.n = 420
        self.p0, self.pa, self.pr, self.pd = g.uniform(0, 1, self.n), g.uniform(0, TAU, self.n), g.lognormal(-.2, .6, self.n), g.uniform(.16, .46, self.n)
        u, v = np.meshgrid(np.linspace(0, math.pi, 7), np.linspace(0, TAU, 10, endpoint=False), indexing="ij")
        self.bs = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
        self.bub = S.mesh("bubbles", self._bubv(0.), [(i * 70 + a * 10 + j, i * 70 + a * 10 + (j + 1) % 10, i * 70 + (a + 1) * 10 + (j + 1) % 10, i * 70 + (a + 1) * 10 + j) for i in range(self.n) for a in range(6) for j in range(10)], S.bubble_mat("fd_bubble"), r, rest=False)

    def _bubv(self, t):
        age = (self.p0 + t / 3.) % 1
        z = -1.2 + 3.6 * age
        R = self.pd * (.55 + .8 * age) + .02 * np.sin(t * 3 + self.pa * 5 + z * 4)
        rr = .0033 * np.minimum(self.pr, 2.) * S.smooth(age, 0, .08) * (1 - S.smooth(age, .82, 1.))
        P = np.stack([R * np.cos(self.pa + .5 * age), R * np.sin(self.pa + .5 * age) - .04, z], -1)
        return (P[:, None] + self.bs[None] * [1.1, 1.1, .85] * rr[:, None, None]).reshape(-1, 3)

    def update_body(self, t):
        V = self.V0
        x, y, z = V.T
        k = self.pinch(t)
        a = .045 * math.sin(t * .9) * S.smooth(z, .0, .5)                                # 上半身微微晃，頭低一點去捏鼻子
        nod = (.05 * math.sin(t * .7 + 1) - .10 * k) * S.smooth(z, .56, .66)
        kn = .012 * (1 + math.sin(t * 1.3)) * np.exp(-((z + .50) / .16) ** 2)             # 膝蓋吸震
        br = 1 + .010 * math.sin(t * .8) * np.exp(-((z - .34) / .12) ** 2)
        Y, Z = y * br - np.sin(nod) * (z - .60) * (z > .56) + kn, z + np.sin(nod) * (y - .0)
        X = x * br + a * np.maximum(z, 0) * .5
        g = k * np.exp(-((x - .172) / .062) ** 2 - ((z - .462) / .070) ** 2)               # 肩頭（和 _armv 的肩同一個位移）
        X, Y, Z = X - .006 * g, Y + .014 * g, Z + .016 * g
        X = X - .034 * k * np.exp(-((x - .205) / .035) ** 2 - ((z - .425) / .050) ** 2)       # 手抬起來時，三角肌下緣收進去，不然會翹出一片邊
        self.body.data.vertices.foreach_set("co", np.stack([X, Y, Z], -1).astype("f").ravel())
        self.body.data.update()
        return nod.max() if nod.max() > 0 else nod.min(), .045 * math.sin(t * .9)

    def update(self, t):
        nod, a = self.update_body(t)
        k = self.pinch(t)
        c = float(S.smooth(k, .35, .95))                                               # 手快到鼻子時兩指才張開捏上去
        for o, A, B, rr in self.dig:
            P = A * (1 - c) + B * c
            o.data.vertices.foreach_set("co", np.asarray(K.Bathysphere._tv(P, rr[:, None, None], 14), "f").ravel())
            o.data.update()
        for o in [c for c in self.man.children if c.name.split(".")[0] in ("hoodrim", "skirt", "rim", "lens", "nose", "strap", "block", "bk", "mask")]:
            if o.name.startswith("block") and o.data.vertices[0].co.z < .6:
                continue
            o.matrix_basis = Matrix.Translation((a * .5 * .74, 0, 0)) @ Matrix(((1, 0, 0, 0), (0, 1, -math.sin(nod), math.sin(nod) * .60), (0, math.sin(nod), 1, 0), (0, 0, 0, 1)))
        for s, o, h in self.arms:
            G, w, d, b, T, pw, U = self._armv(s, t)
            o.data.vertices.foreach_set("co", G.astype("f").ravel())
            o.data.update()
            x_ = d.cross(b).normalized()
            zz = x_.cross(d).normalized()
            h.matrix_basis = Matrix.Translation(w) @ Matrix((x_, d, zz)).transposed().to_4x4()
            if s > 0:
                tv = Vector(T)
                q = tv.to_track_quat("Y", "Z").to_matrix()
                self.watch.matrix_basis = Matrix.Translation(Vector(pw)) @ q.to_4x4()
        self.bag.data.vertices.foreach_set("co", self._bagv(t).astype("f").ravel())
        self.bag.data.update()
        B = self._bagv(t).reshape(self.bn, self.bm, 3)
        for i, o in enumerate(self.webs):
            P = K.spline([(0, -.155, 1.10), tuple((B[0, i * self.bm // 4] + np.array([0, -.155, 1.10])) / 2 + [.006 * math.sin(t * 5 + i), 0, 0]), tuple(B[0, i * self.bm // 4])], 24)
            o.data.vertices.foreach_set("co", K.Bathysphere._tv(P, .0045, 8).astype("f").ravel())
            o.data.update()
        q = np.linspace(0, 1, 40)
        w_ = np.sin(math.pi * q)                                                       # 兩頭都接著東西（腰帶、立柱），中間被水流帶著擺
        x0, y0, z0 = self.lan0
        P = np.stack([x0 * (1 - q) + .10 * w_ + .035 * w_ * np.sin(t * 3.4 - 6 * q), y0 * (1 - q) - .155 * q - .03 * w_ + .035 * w_ * np.sin(t * 2.9 - 5 * q + 1), z0 + (1.0 - z0) * q], -1)
        self.lan.data.vertices.foreach_set("co", K.Bathysphere._tv(P, .0042, 8).astype("f").ravel())
        self.lan.data.update()
        self.bub.data.vertices.foreach_set("co", self._bubv(t).astype("f").ravel())
        self.bub.data.update()
        for e in (self.man, self.sl):
            e.rotation_euler = (.018 * math.sin(t * .8), .022 * math.sin(t * .63 + 1), .10 * math.sin(t * .35))


if __name__ == "__main__" and "--" in sys.argv:
    K.VIEWS, K.FreeDiver = VIEWS, FreeDiver
    av = sys.argv[sys.argv.index("--") + 1:]
    K._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
