"""潛水器（硬表面三層細節，用 _craft＋craft_station 的零件函數）。長片直接 import：
    import craft_subs; b = craft_subs.Bathysphere(parent=None); b.update(t)      # 原點＝球心，單位公尺
試片：Blender -b --factory-startup -noaudio -P craft_subs.py -- Bathysphere 輸出資料夾 [still|motion] [寬]
"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_sea as S  # noqa: E402
from craft_station import bar, block, drum  # noqa: E402

TAU = C.TAU


def empty(name, parent=None, loc=(0, 0, 0), aim=None):
    """空物件；aim＝讓它的 +Y 指向某方向（drum 的軸是 Y）。"""
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.parent, e.location = parent, loc
    if aim is not None:
        e.rotation_euler = Vector(aim).to_track_quat("Y", "Z").to_euler()
    return e


def hexbolts(name, spots, r, h, mat, parent):
    """六角螺栓：墊圈＋六角頭＋中間一截螺桿（一個網格）。spots＝[(位置, 法線, 轉角)]。"""
    V, F = [], []
    for p, n, tw in spots:
        q, p = Vector(n).normalized().to_track_quat("Z", "Y").to_matrix(), Vector(p)
        for prof, seg in (([(1.45, 0), (1.45, .22), (1.30, .30), (0, .30)], 20), ([(1, .28), (1, 1.0), (.86, 1.16), (0, 1.16)], 6), ([(.48, 1.1), (.48, 1.55), (.36, 1.68), (0, 1.68)], 12)):
            i0 = len(V)
            V += [tuple(p + q @ Vector((r * a * math.cos(TAU * k / seg + tw), r * a * math.sin(TAU * k / seg + tw), h * b))) for a, b in prof for k in range(seg)]
            F += [(i0 + j * seg + k, i0 + j * seg + (k + 1) % seg, i0 + (j + 1) * seg + (k + 1) % seg, i0 + (j + 1) * seg + k) for j in range(len(prof) - 1) for k in range(seg)]
    o = S.mesh(name, V, F, mat, parent, rest=False)
    for f in o.data.polygons:
        f.use_smooth = False
    return o


def rope(name, P, r, mat, parent, strands=6, lay=.16, seg=7):
    """真的絞在一起的鋼索：幾股繞著中心線轉。P＝中心線點，回傳物件和重算函數（每格可搖晃）。"""
    P = np.asarray(P, float)
    n = len(P)

    def verts(P):
        T = np.gradient(P, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        ref = np.array([1., 0, 0])
        U = np.cross(T, ref)
        U /= np.linalg.norm(U, axis=1, keepdims=True)
        W = np.cross(T, U)
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        out = []
        for s in range(strands):
            a = TAU * (s / strands + L / lay)
            c = P + (U * np.cos(a)[:, None] + W * np.sin(a)[:, None]) * r * .62
            for k in range(seg):
                b = TAU * k / seg
                out.append(c + (U * math.cos(b) + W * math.sin(b)) * r * .40)
        return np.stack(out, 1).reshape(-1, 3)              # n × (strands*seg)
    m = strands * seg
    F = [(i * m + s * seg + k, i * m + s * seg + (k + 1) % seg, (i + 1) * m + s * seg + (k + 1) % seg, (i + 1) * m + s * seg + k) for i in range(n - 1) for s in range(strands) for k in range(seg)]
    o = S.mesh(name, verts(P), F, mat, parent, rest=False)

    def move(P):
        o.data.vertices.foreach_set("co", verts(np.asarray(P, float)).astype("f").ravel())
        o.data.update()
    return o, move


def cast_steel(name, col, chip, rough=.5):
    """厚漆鑄鋼：橘皮般的漆面、往下流的鏽痕、碰掉漆的地方露出底漆和鋼。"""
    k = S.Nodes(name)
    tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    mp = k.N.new("ShaderNodeVectorMath")
    mp.operation = "MULTIPLY"
    mp.inputs[1].default_value = (1, 1, .10)
    k.L.new(tc, mp.inputs[0])
    big, run, small, grain = k.noise(tc, 1.6, 6, .6), k.noise(mp.outputs[0], 9, 7, .65), k.noise(tc, 13, 8, .72), k.noise(tc, 70, 3, .5)
    c = k.mix(k.ramp(big, .35, .68), col, tuple(x * .72 for x in col))
    c = k.mix(k.ramp(run, .53, .74, 0, .75), c, (.20, .085, .035))
    peel = k.ramp(small, .655, .672)
    c = k.mix(k.ramp(small, .635, .652), c, (.26, .10, .045))
    c = k.mix(peel, c, chip)
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Metallic"], k.math("MULTIPLY", peel, .9))
    k.put(k.b.inputs["Roughness"], k.ramp(run, .3, .7, rough - .1, rough + .2))
    n = k.bump(grain, .10, .004)
    n = k.bump(big, .25, .02, n)
    k.put(k.b.inputs["Normal"], k.bump(k.math("SUBTRACT", 1., k.ramp(small, .64, .66)), .5, .004, n))
    return k.m


def glow(name, col, e):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (*col, 1), e
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*(c * .3 for c in col), 1), .05
    b.inputs["Coat Weight"].default_value = 1
    return m


class Bathysphere:
    """1934 年 Beebe 與 Barton 的潛水球：外徑約 1.45 公尺的鑄鋼球、三個石英窗（一個用鋼塞封住）、
    艙門一圈大螺栓、頂上吊環接鋼纜、旁邊一條包著電話和電燈線的橡皮管、木頭滑橇。"""
    L, R = 2.4, .72

    def __init__(self, parent=None, cable=16.):
        rng = random.Random(7)
        self.root = empty("bathysphere", parent)
        R = self.R
        paint = cast_steel("bs_paint", (.56, .57, .54), (.40, .41, .42))
        steel = C.paint("bs_steel", (.34, .35, .36), .38, 1, scale=7, grime=.4)
        dark = C.paint("bs_dark", (.055, .055, .06), .5, .6, scale=6)
        brass = C.paint("bs_brass", (.60, .40, .15), .30, 1, scale=8, grime=.5)
        rubber = C.paint("bs_rubber", (.018, .018, .02), .62, scale=9)
        wood = self._wood()
        glass = glow("bs_glass", (1., .50, .16), .85)
        # 球殼：兩個半球之間一圈鑄造合模線、低起伏
        y = R * np.sin(np.linspace(-math.pi / 2 + .02, math.pi / 2 - .02, 120))

        def sec(Y, A):
            r = np.sqrt(np.maximum(R * R - Y * Y, 0))
            return r * np.cos(A), r * np.sin(A)

        def relief(V, A):
            P = V.reshape(-1, 3)
            r = .0035 * S.fbm(P, 5, 2, 4).reshape(A.shape)
            return r + .006 * np.exp(-(V[..., 0] / .009) ** 2)
        shell = S.loft("shell", y, sec, paint, self.root, 200, relief)
        # 正面（+Y）：三個窗筒，左右各一、中間一個；中間亮著、左邊鋼塞
        for a, el, kind in ((-.52, .10, "plug"), (0., .10, "lamp"), (.52, .10, "glass")):
            n = Vector((math.sin(a) * math.cos(el), math.cos(a) * math.cos(el), math.sin(el)))
            e = empty("port", self.root, n * R, n)
            C.finish(drum([(-.10, .175), (.045, .165)], 72, [paint], e, "boss") if kind == "plug" else self._ring(e, [(-.10, .175), (.045, .165), (.045, .079), (-.10, .079)], paint), .018 if kind == "plug" else .012, None, 4)
            C.finish(drum([(.03, .150), (.092, .150)], 72, [steel], e, "ring") if kind == "plug" else self._ring(e, [(.03, .150), (.092, .150), (.092, .079), (.03, .079)], steel), .008, None, 3)
            hexbolts("rb", [((.126 * math.cos(TAU * k / 8), .092, .126 * math.sin(TAU * k / 8)), (0, 1, 0), rng.random()) for k in range(8)], .0125, .018, dark, e)
            if kind == "plug":
                C.finish(drum([(.05, .098), (.108, .092)], 48, [dark], e, "plug"), .01, None, 3)
                C.rivets("pr", [((.06 * math.cos(TAU * k / 6), .108, .06 * math.sin(TAU * k / 6)), (0, 1, 0)) for k in range(6)], .008, steel, e)
            else:
                C.finish(self._ring(e, [(.05, .100), (.100, .098), (.105, .080), (.05, .078)], brass), .003, None, 2)
                self._window(e, kind == "lamp")
                if kind == "lamp":                                       # 窗後面的燈泡和反光碗
                    d = bpy.data.lights.new("lamp", "SPOT")
                    d.energy, d.color, d.spot_size, d.spot_blend, d.shadow_soft_size = 900, (1, .82, .55), .5, .6, .06
                    o = bpy.data.objects.new("lamp", d)
                    bpy.context.scene.collection.objects.link(o)
                    o.parent, o.location, o.rotation_euler = e, (0, .13, 0), (math.pi / 2, 0, 0)
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(shell.data)
        ax = [Vector((math.sin(a) * math.cos(.10), math.cos(a) * math.cos(.10), math.sin(.10))) for a in (0., .52)]
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if any(f.calc_center_median().normalized().dot(n) > math.cos(.135 / R) for n in ax)], context="FACES")
        bm.to_mesh(shell.data)
        bm.free()
        # 艙門（−Y 稍偏）：圓盤、十顆大螺栓、中間小翼形螺栓、吊耳
        n = Vector((.80, -.42, .0)).normalized()
        e = empty("hatch", self.root, n * R, n)
        C.finish(drum([(-.12, .335), (.022, .325)], 96, [paint], e, "seat"), .014, None, 4)
        C.finish(drum([(.018, .300), (.074, .296), (.082, .262)], 96, [paint], e, "door"), .010, None, 3)
        C.finish(drum([(.076, .215), (.100, .200)], 72, [paint], e, "dome"), .010, None, 3)
        hexbolts("hb", [((.262 * math.cos(TAU * k / 10), .078, .262 * math.sin(TAU * k / 10)), (0, 1, 0), rng.random()) for k in range(10)], .027, .036, steel, e)
        C.finish(drum([(.095, .064), (.150, .058)], 40, [brass], e, "wing"), .008, None, 3)
        for s in (-1, 1):
            block((s * .075, .135, 0), (.085, .022, .038), [brass], e, .009)
            bar((s * .13, .08, .175), (s * .13, .145, .175), .010, steel, e)
        bar((-.13, .145, .175), (.13, .145, .175), .011, steel, e)
        # 頂部吊座：底盤、兩片耳板、銷、卸扣、套環
        C.finish(drum([(0, .19), (.05, .165)], 64, [paint], empty("t0", self.root, (0, 0, R - .035), (0, 0, 1)), "pad"), .012, None, 4)
        hexbolts("tb", [((.135 * math.cos(TAU * k / 8), .135 * math.sin(TAU * k / 8), R + .012), (0, 0, 1), rng.random()) for k in range(8)], .013, .018, dark, self.root)
        for s in (-1, 1):
            C.finish(S.mesh("lug", *self._plate([(-.10, 0), (.10, 0), (.066, .13), (.040, .175), (0, .19), (-.040, .175), (-.066, .13)], s * .045, .026), steel, self.root, rest=False), .005)
        bar((-.09, 0, R + .135), (.09, 0, R + .135), .024, dark, self.root, 24)
        hexbolts("pn", [((s * .088, 0, R + .135), (s, 0, 0), .2) for s in (-1, 1)], .022, .016, steel, self.root)
        self._tube("shackle", [(0, .050 * math.sin(TAU * k / 40), R + .185 + .062 * math.cos(TAU * k / 40)) for k in range(41)], .017, steel)
        C.finish(drum([(0, .030), (.05, .040), (.20, .034), (.235, .024)], 40, [steel], empty("sk", self.root, (0, 0, R + .235), (0, 0, 1)), "socket"), .006, None, 3)
        for k in range(4):                                               # 鋼纜夾（U 形螺栓）
            z = R + .53 + .13 * k
            block((0, .012, z), (.062, .040, .034), [steel], self.root, .006)
            hexbolts("cl", [((s * .020, .034, z), (0, 1, 0), .3 * k) for s in (-1, 1)], .008, .013, dark, self.root)
            self._tube("ub", [(.020 * math.cos(math.pi * q / 10) if 0 < q < 10 else (.020 if q == 0 else -.020), -.012 - .014 * math.sin(math.pi * q / 10), z) for q in range(11)], .005, dark)
        # 鋼纜、電話電燈橡皮管（每幾公尺綁在一起）
        self.z = np.linspace(R + .44, R + .44 + cable, 420)
        cab = C.paint("bs_cable", (.30, .30, .30), .36, 1, scale=20)
        _, self.cable = rope("cable", np.stack([self.z * 0, self.z * 0, self.z], 1), .016, cab, self.root)
        self.hose_o = self._tube("hose", self._hose(0), .019, rubber, 14)
        self.ties = [self._tube("tie", [(.045 * math.cos(TAU * k / 24) + .028, .026 * math.sin(TAU * k / 24), 0) for k in range(25)], .006, C.paint("bs_tape", (.50, .44, .30), .85), 6) for _ in range(6)]
        gl = empty("gl", self.root, Vector((.30, .10, .64)).normalized() * R * 1.0, (.30, .10, .64))      # 填料函：管子穿進球的地方
        C.finish(drum([(-.03, .075), (.035, .068)], 48, [paint], gl, "gb"), .008, None, 3)
        C.finish(drum([(.03, .050), (.085, .046)], 6, [brass], gl, "gn"), .004, None, 2)
        C.finish(drum([(.08, .036), (.115, .028)], 32, [brass], gl, "gt"), .004, None, 2)
        # 木滑橇：兩根前端翹起的木梁、橫木、鐵箍、螺栓、鋼支腳
        for s in (-1, 1):
            P = [(-.80, 0), (.62, 0), (.80, .05), (.88, .115), (.88, .17), (.76, .125), (.60, .105), (-.80, .105)]
            V = [(s * .36 + dx, a, -R - .13 + b) for dx in (-.055, .055) for a, b in P]
            m = len(P)
            o = S.mesh("skid", V, [tuple(range(m)), tuple(reversed(range(m, 2 * m)))] + [(i, m + i, m + (i + 1) % m, (i + 1) % m) for i in range(m)], wood, self.root, rest=False)
            bm_fix(o)
            C.finish(o, .010, None, 3)
            for yy in (-.62, -.02, .56):
                block((s * .36, yy, -R - .078), (.122, .05, .118), [dark], self.root, .004)
                hexbolts("sb", [((s * (.36 + .061), yy, -R - .07), (s, 0, 0), .1)], .012, .014, steel, self.root)
            for yy in (-.36, .36):
                a = Vector((s * .36, yy, -R - .03))
                c = Vector((s * .33, yy * .92, 0))
                c.z = -math.sqrt(R * R - c.x ** 2 - c.y ** 2) + .015
                bar(a, c, .032, paint, self.root, 20)
                q = empty("ft", self.root, c, c)
                C.finish(drum([(-.02, .072), (.016, .066)], 40, [paint], q, "fp"), .006, None, 3)
                C.finish(drum([(-.012, .060), (.010, .056)], 40, [steel], empty("fb", self.root, a, (0, 0, 1)), "fq"), .004, None, 2)
        for yy in (-.55, .50):
            block((0, yy, -R - .055), (.62, .10, .05), [wood], self.root, .008)
        # 銘牌
        n = Vector((-.80, .58, -.06)).normalized()
        q = empty("plate", self.root, n * (R + .001), n)
        block((0, .004, 0), (.20, .010, .105), [brass], q, .004)
        for k in range(4):
            block((0, .0105, .030 - .019 * k), (.15 - .03 * (k % 2), .003, .007), [dark], q, .001)
        C.rivets("pl", [((i * .088, .009, j * .042), (0, 1, 0)) for i in (-1, 1) for j in (-1, 1)], .006, steel, q)
        self.swing = [C.Follow(lambda t: .075 * math.sin(t * .8) + .028 * math.sin(t * 1.5 + 1), hz=.5, damp=.25, warm=8, step=1 / 60),
                      C.Follow(lambda t: .058 * math.sin(t * .65 + 2) + .020 * math.sin(t * 1.4), hz=.5, damp=.25, warm=8, step=1 / 60)]
        self.update(0)

    @staticmethod
    def _ring(e, P, mat, seg=72):
        """中間是空的環（drum 會封兩端）。P＝斷面 [(y, 半徑)]，繞一圈接起來。"""
        n = len(P)
        V = [(r * math.cos(TAU * k / seg), y, r * math.sin(TAU * k / seg)) for y, r in P for k in range(seg)]
        o = S.mesh("ring", V, [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) % n * seg + (k + 1) % seg, (i + 1) % n * seg + k) for i in range(n) for k in range(seg)], mat, e, rest=False)
        bm_fix(o)
        return o

    def _window(self, e, lit):
        """厚石英窗：深筒（往內看得到筒壁）、筒底一盞燈、前面一片真的會反射的透明玻璃。"""
        y0, seg = .0975, 48
        wall = C.paint("bs_wall", (.05, .045, .04), .5, .4, scale=20)
        P = [(y0, .0775), (.0965, .066), (.0, .058), (-.03, .050), (-.031, .0)]
        V = [(r * math.cos(TAU * k / seg), y, r * math.sin(TAU * k / seg)) for y, r in P for k in range(seg)]
        F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(P) - 1) for k in range(seg)]
        o = S.mesh("tunnel", V, F, wall, e, rest=False)
        o.data.materials.append(glow("bs_in", (1., .46, .14), 2.6 if lit else .35))
        for f in o.data.polygons:
            if f.center.y < -.0302:
                f.material_index = 1
        if lit:
            C.finish(drum([(-.028, .016), (-.004, .012)], 24, [glow("bs_bulb", (1., .80, .5), 22)], e, "bulb"), .003, None, 2)
        g = bpy.data.materials.new("bs_quartz")
        g.use_nodes = True
        b = next(n for n in g.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        for k, v in (("Base Color", (.55, .75, .78, 1)), ("Roughness", .02), ("Alpha", .07), ("Coat Weight", .4), ("Specular IOR Level", 1.)):
            b.inputs[k].default_value = v
        g.surface_render_method = "BLENDED"
        V = [(r * math.cos(TAU * k / seg), y, r * math.sin(TAU * k / seg)) for y, r in ((.099, .0765), (.1015, .05), (.1025, .001)) for k in range(seg)]
        S.mesh("quartz", V, [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(2) for k in range(seg)], g, e, rest=False)

    @staticmethod
    def _wood():
        k = S.Nodes("bs_wood")
        tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
        mp = k.N.new("ShaderNodeVectorMath")
        mp.operation = "MULTIPLY"
        mp.inputs[1].default_value = (1, .07, 1)
        k.L.new(tc, mp.inputs[0])
        g = k.noise(mp.outputs[0], 42, 6, .6, 1.2)
        c = k.mix(k.ramp(g, .35, .65), (.085, .042, .018), (.27, .155, .075))
        k.put(k.b.inputs["Base Color"], k.mix(k.ramp(k.noise(tc, 6, 6, .65), .5, .75, 0, .6), c, (.05, .045, .035)))
        k.b.inputs["Roughness"].default_value = .72
        k.put(k.b.inputs["Normal"], k.bump(g, .4, .006))
        return k.m

    def _plate(self, P, x, th):
        z0, m = self.R - .03, len(P)
        V = [(x + dx, a, z0 + b) for dx in (-th / 2, th / 2) for a, b in P]
        return V, [tuple(reversed(range(m))), tuple(range(m, 2 * m))] + [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)]

    def _tube(self, name, P, r, mat, seg=12):
        o = S.mesh(name, self._tv(P, r, seg), [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(P) - 1) for k in range(seg)], mat, self.root, rest=False)
        return o

    @staticmethod
    def _tv(P, r, seg):
        P = np.asarray(P, float)
        T = np.gradient(P, axis=0)
        if np.allclose(P[0], P[-1]):
            T[0] = T[-1] = P[1] - P[-2]
        T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
        ref = np.array([1., .13, .07]) if abs(T[:, 0]).max() < .9 else np.array([.07, .13, 1.])
        U = np.cross(T, ref)
        U /= np.linalg.norm(U, axis=1, keepdims=True) + 1e-9
        W = np.cross(T, U)
        b = np.linspace(0, TAU, seg, endpoint=False)
        return (P[:, None] + (U[:, None] * np.cos(b)[None, :, None] + W[:, None] * np.sin(b)[None, :, None]) * r).reshape(-1, 3)

    def _hose(self, t):
        """從填料函出來 → 繞一個鬆的彎 → 跟著鋼纜往上，綁帶之間略鼓，會隨水慢慢擺。"""
        g = Vector((.30, .10, .64)).normalized()
        a, z1 = np.array(g * (self.R + .10)), self.R + 1.05
        P0, D0 = a, np.array(g) * .9
        P1, D1 = np.array([.046, 0, z1]), np.array([0, 0, .9])
        u = np.linspace(0, 1, 60)[:, None]
        A = (2 * u**3 - 3 * u**2 + 1) * P0 + (u**3 - 2 * u**2 + u) * D0 + (-2 * u**3 + 3 * u**2) * P1 + (u**3 - u**2) * D1
        A[:, 1] += (.05 * np.sin(math.pi * u) ** 2 * math.sin(t * .8 - .9) * 2.4)[:, 0]
        z = np.linspace(z1, self.z[-1], 260)[1:]
        k = np.sin(math.pi * (z - z1) / 1.7) ** 2
        B = np.stack([.046 + .10 * k * (1 + .35 * np.sin(t * 1.1 - z * .8)), .06 * k * np.sin(t * .9 - z * 1.1), z], 1)
        return np.concatenate([A, B])

    def update(self, t):
        a, b = self.swing[0](t), self.swing[1](t)
        self.root.rotation_euler = (a, b, .22 * math.sin(t * .31) + .06 * math.sin(t * .8))
        z = self.z - self.z[0]
        bend = np.stack([-b * z * smooth0(z, 5) + .012 * np.sin(z * 1.3 - t * 1.5) * smooth0(z, 2), a * z * smooth0(z, 5) + .010 * np.sin(z * 1.1 - t * 1.2) * smooth0(z, 2), self.z], 1)
        self.cable(bend)
        P = self._hose(t)
        w = np.maximum(P[:, 2] - self.z[0], 0)
        P[:, 0] += np.interp(P[:, 2], self.z, bend[:, 0]) * (w > 0)
        P[:, 1] += np.interp(P[:, 2], self.z, bend[:, 1]) * (w > 0)
        self.hose_o.data.vertices.foreach_set("co", self._tv(P, .019, 14).astype("f").ravel())
        self.hose_o.data.update()
        for i, o in enumerate(self.ties):
            zz = self.R + 1.05 + 1.7 * i
            o.location = (np.interp(zz, self.z, bend[:, 0]), np.interp(zz, self.z, bend[:, 1]), zz)


# ---------------------------------------------------------------- 潛艇共用零件
def tube(name, P, r, mat, parent, seg=12):
    """沿路徑的管子（管線、扶手、軟管）；r 可以是一個數或每點一個。"""
    n = len(P)
    r = np.broadcast_to(np.asarray(r, float), (n,))[:, None, None]
    V = np.asarray(P, float)[:, None] + (Bathysphere._tv(P, 1., seg).reshape(n, seg, 3) - np.asarray(P, float)[:, None]) * r
    F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(n - 1) for k in range(seg)]
    F += [tuple(reversed(range(seg))), tuple(range((n - 1) * seg, n * seg))]
    return S.mesh(name, V.reshape(-1, 3), F, mat, parent, rest=False)


def spline(P, n=40):
    """通過這些點的平滑曲線（管線走線用）。"""
    P = np.asarray(P, float)
    k = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    u = np.linspace(0, k[-1], n)
    m = np.gradient(P, k, axis=0)
    i = np.clip(np.searchsorted(k, u, side="right") - 1, 0, len(k) - 2)
    h = (k[i + 1] - k[i])[:, None]
    s = (u - k[i])[:, None] / h
    return (2 * s**3 - 3 * s**2 + 1) * P[i] + (s**3 - 2 * s**2 + s) * h * m[i] + (-2 * s**3 + 3 * s**2) * P[i + 1] + (s**3 - s**2) * h * m[i + 1]


def text(body, size, mat, parent, loc, rot, ext=.004):
    cu = bpy.data.curves.new("text", "FONT")
    cu.body, cu.size, cu.align_x, cu.align_y, cu.extrude = body, size, "CENTER", "CENTER", ext
    o = bpy.data.objects.new("text", cu)
    bpy.context.scene.collection.objects.link(o)
    me = bpy.data.meshes.new_from_object(o)
    bpy.data.objects.remove(o)
    me.materials.clear()
    me.materials.append(mat)
    o = bpy.data.objects.new("text", me)
    bpy.context.scene.collection.objects.link(o)
    o.parent, o.location, o.rotation_euler = parent, loc, rot
    return o


def led(parent, loc, aim, r, M, light=0.):
    """深海 LED 燈：散熱片外殼、壓圈螺絲、透鏡裡一排燈珠、U 形支架、尾端電纜頭。M＝材質表。"""
    e = empty("led", parent, loc, aim)
    C.finish(drum([(-.95 * r, .62 * r), (-.80 * r, .86 * r), (.62 * r, .92 * r)], 36, [M["dark"]], e, "can"), .06 * r, None, 2)
    for k in range(4):
        C.finish(drum([((-.62 + .24 * k) * r, 1.03 * r), ((-.54 + .24 * k) * r, 1.03 * r)], 36, [M["dark"]], e, "fin"), .015 * r, None, 1)
    C.finish(Bathysphere._ring(e, [(.45 * r, 1.08 * r), (.80 * r, 1.08 * r), (.84 * r, .80 * r), (.45 * r, .80 * r)], M["steel"], 40), .03 * r, None, 2)
    drum([(.60 * r, .79 * r), (.64 * r, .79 * r)], 36, [M["reflect"]], e, "refl")
    for k in range(7):
        a, q = TAU * k / 6, 0 if k == 6 else .48 * r
        drum([(.64 * r, .17 * r), (.70 * r, .13 * r)], 14, [M["bulb"]], e, "chip").location = (q * math.cos(a), 0, q * math.sin(a))
    hexbolts("lb", [((.94 * r * math.cos(TAU * k / 6 + .3), .81 * r, .94 * r * math.sin(TAU * k / 6 + .3)), (0, 1, 0), .2) for k in range(6)], .07 * r, .08 * r, M["dark"], e)
    drum([(-1.45 * r, .16 * r), (-.92 * r, .22 * r)], 16, [M["brass"]], e, "conn")
    if light:
        d = bpy.data.lights.new("led", "SPOT")
        d.energy, d.color, d.spot_size, d.spot_blend, d.shadow_soft_size = light, (.86, .95, 1), 1.0, .8, .05
        o = bpy.data.objects.new("led", d)
        bpy.context.scene.collection.objects.link(o)
        o.parent, o.location, o.rotation_euler = e, (0, r * 1.1, 0), (math.pi / 2, 0, 0)
    return e


def thruster(parent, loc, aim, r, M, blades=5):
    """導流管推進器：翼型斷面的導管、支撐片、整流罩、螺旋槳。回傳會轉的槳（繞自己的 Y 軸）。"""
    e = empty("thruster", parent, loc, aim)
    C.finish(Bathysphere._ring(e, [(-.42 * r, 1.03 * r), (-.10 * r, 1.13 * r), (.30 * r, 1.16 * r), (.44 * r, 1.09 * r), (.38 * r, 1.02 * r), (0, 1.0 * r)], M["orange"], 72), .02 * r, None, 2)
    C.finish(Bathysphere._ring(e, [(-.02 * r, 1.19 * r), (.07 * r, 1.19 * r), (.07 * r, 1.10 * r), (-.02 * r, 1.10 * r)], M["steel"], 72), .012 * r, None, 2)
    C.finish(drum([(-.62 * r, .10 * r), (-.55 * r, .20 * r), (-.10 * r, .24 * r)], 32, [M["dark"]], e, "pod"), .03 * r, None, 2)
    for k in range(3):
        a = TAU * k / 3 + .5
        S.foil("strut", [((.20 * r * math.cos(a), -.16 * r, .20 * r * math.sin(a)), (.20 * r * math.cos(a), -.44 * r, .20 * r * math.sin(a)), .05 * r), ((1.05 * r * math.cos(a), -.16 * r, 1.05 * r * math.sin(a)), (1.05 * r * math.cos(a), -.40 * r, 1.05 * r * math.sin(a)), .05 * r)], M["steel"], e, 20, 3)
    p = empty("prop", e, (0, .10 * r, 0))
    C.finish(drum([(-.18 * r, .22 * r), (.10 * r, .20 * r), (.26 * r, .05 * r)], 32, [M["brass"]], p, "hub"), .04 * r, None, 3)
    for k in range(blades):
        a = TAU * k / blades
        st = []
        for q, ch, pit in ((.16, .20, 1.05), (.45, .34, .72), (.75, .40, .52), (.93, .26, .44), (.965, .06, .42)):
            c, s = math.cos(a + .30 * q * q), math.sin(a + .30 * q * q)
            R, T = Vector((c, 0, s)), Vector((-s, 0, c))
            d = (T * math.cos(pit) + Vector((0, 1, 0)) * math.sin(pit)) * ch * r / 2
            st.append((tuple(R * q * r + d), tuple(R * q * r - d), .035 * r * (1.2 - q)))
        S.foil("blade", st, M["brass"], p, 22, 5)
    return p


def sub_mats(tag):
    P = C.paint
    M = {"steel": P(tag + "steel", (.42, .43, .45), .34, 1, scale=6, grime=.35), "dark": P(tag + "dark", (.035, .037, .042), .48, .35, scale=6),
         "brass": P(tag + "bronze", (.52, .33, .13), .30, 1, scale=8, grime=.45), "rubber": P(tag + "rubber", (.016, .016, .018), .62, scale=9),
         "orange": P(tag + "orange", (.80, .135, .022), .38, coat=.25, scale=2.2, grime=.22), "worn": P(tag + "worn", (.70, .70, .67), .45, worn=((.30, .31, .32), .45), scale=3),
         "gap": P(tag + "gap", (.030, .032, .036), .8), "white": P(tag + "white", (.74, .75, .73), .36, coat=.3, scale=.9, grime=.20, micro=.05),
         "ti": P(tag + "ti", (.47, .48, .49), .46, .25, scale=2.4, grime=.25), "yellow": P(tag + "yellow", (.78, .46, .03), .42, scale=5, grime=.3),
         "blue": P(tag + "blue", (.03, .12, .30), .45, scale=5), "clear": P(tag + "clear", (.62, .66, .66), .25, coat=.4, scale=5, grime=.12),
         "reflect": glow(tag + "reflect", (.80, .92, 1.), 2.2), "bulb": glow(tag + "bulb", (.90, .97, 1.), 26)}
    return M


class Alvin:
    """深潛器 Alvin（2022 年升級後，可到 6,500 公尺）：約 7 公尺長。白色流線外殼、平甲板、橘色帆罩、
    前下方露出鈦合金載人球（前面 3 個窗、兩側各 1 個）、甲板前緣一圈 LED、兩支機械手、採樣籃、7 具推進器（尾 3、垂直 2、側向 2）。頭朝 +Y。"""
    L, deep = 7.2, True

    mview, tstill, t0 = ((.80, 1.12, .07), (.02, .21, -.085), 58), 3.2, .7
    dt = .68

    def __init__(self, parent=None, seed=11):
        rng = random.Random(seed)
        self.root = empty("alvin", parent)
        M = self.M = sub_mats("al_")
        ys = [-3.35, -2.9, -2.2, -1.2, -.2, .6, 1.2, 1.7, 2.1, 2.45]
        fx, ft, fb, fe = (S.curve(ys, v) for v in ([.30, .50, .82, 1.10, 1.20, 1.22, 1.20, 1.14, 1.02, .80], [.24, .42, .60, .70, .73, .73, .72, .69, .62, .48],
                                                   [.24, .46, .78, .96, 1.00, .92, .58, .24, .10, .04], [2.1, 2.5, 3.2, 3.9, 4.2, 4.2, 4.0, 3.6, 3.0, 2.6]))

        def sec(Y, A):
            nose = (1 - np.clip((Y - 2.05) / .42, 0, .9999) ** 2.4) ** (1 / 2.4) * np.sqrt(np.clip((Y + 3.42) / .22, .02, 1))
            return S.superellipse(A, fx(Y) * nose, ft(Y) * nose, fb(Y) * nose, fe(Y))
        a_ = np.linspace(0, TAU, 220, endpoint=False)
        hull = S.loft("hull", np.concatenate([np.linspace(-3.42, 2.05, 190), 2.05 + .4199 * np.sin(np.linspace(0, math.pi / 2, 34))[1:]]), sec, M["white"], self.root, 220)
        hull.data.materials.append(M["gap"])
        yc, ac = [-2.75, -1.95, -1.05, -.15, .75, 1.55, 2.02], [22, 45, 72, 108, 135, 158, 202, 225, 270, 315, 338]

        def group(c, n):
            if not -3.2 < c.y < 2.32 or (c.z < -.02 and c.y > 1.0) or abs(n.y) > .75 or (c.y > 2.02 and abs(n.y) > .40):
                return None
            row = int(np.searchsorted(yc, c.y))
            r_ = (float(fx(c.y)), float(ft(c.y) if c.z > 0 else fb(c.y)), float(fe(c.y)))
            t = math.degrees(math.atan2(math.copysign(abs(c.z / r_[1]) ** (r_[2] / 2), c.z), math.copysign(abs(c.x / r_[0]) ** (r_[2] / 2), c.x))) % 360
            col = int(np.searchsorted(ac, t)) % len(ac)
            return row, (0 if row == 7 else col // 2 if row == 0 else col)
        C.panels(hull, group, .010, .012, 1, even=False)
        C.finish(hull, .004, M["worn"], 2, 28)

        def on(y, deg):
            """外殼上 (y, 角度) 的點和法線。"""
            f = lambda yy, dd: np.array([*(float(v) for v in sec(np.array(yy, float), np.array(math.radians(dd))))])
            p = f(y, deg)
            tx, ty = f(y, deg + .6) - f(y, deg - .6), (f(y + .02, deg) - f(y - .02, deg)) / .04
            n = Vector((tx[1], 0, -tx[0])).normalized()
            n.y = -(n.x * ty[0] + n.z * ty[1])
            n.normalize()
            return Vector((p[0], y, p[1])) + n * .011, n
        self.on = on
        spots = []
        for y in yc:
            for d in range(0, 360, 5):
                if y > 1.4 and 185 < d < 355:
                    continue
                spots += [on(y + s * .045, d + rng.uniform(-.3, .3)) for s in (-1, 1)]
        for d in ac:
            if 180 < d < 360:
                rngy = np.arange(-2.6, .7, .11)
            else:
                rngy = np.arange(-2.6, 2.05, .11)
            spots += [on(y, d + s * (1.4 if 60 < d % 180 < 120 else 1.0)) for y in rngy for s in (-1, 1)]
        hexbolts("screws", [(p, n, rng.random()) for p, n in spots], .0085, .006, M["steel"], self.root)
        # 側面：檢修蓋、百葉通氣口、標示、吊點、側碰墊
        for s in (-1, 1):
            for y, w, h in ((-1.5, .44, .34), (.25, .50, .40)):
                p, n = on(y, 8 if s > 0 else 172)
                q = empty("hatch", self.root, p, n)
                block((0, .006, 0), (w, .022, h), [M["white"]], q, .006, M["worn"])
                hexbolts("hb", [((i * (w / 2 - .03), .017, j * (h / 2 - .03)), (0, 1, 0), rng.random()) for i in (-1, 0, 1) for j in (-1, 1)], .010, .009, M["steel"], q)
                block((w * .34, .026, 0), (.05, .020, .11), [M["dark"]], q, .006)
                for j in (-1, 1):
                    drum([(-.05, .012), (.05, .012)], 12, [M["steel"]], empty("hg", q, (-w / 2, .02, j * h * .3), (0, 0, 1)), "hinge")
            for y in (-.62, 1.05):
                p, n = on(y, -14 if s > 0 else 194)
                q = empty("vent", self.root, p, n)
                block((0, .004, 0), (.46, .016, .26), [M["gap"]], q, .004)
                for j in range(7):
                    b = block((0, .016, -.10 + .033 * j), (.42, .030, .007), [M["white"]], q, .002)
                    b.rotation_euler = (.0, 0, 0)
            tube("bumper", [tuple(on(y, (-4 if s > 0 else 184))[0] + on(y, (-4 if s > 0 else 184))[1] * .035) for y in np.linspace(-2.2, 1.75, 46)], .035, M["rubber"], self.root, 14)
            for y in np.arange(-2.0, 1.7, .52):
                p, n = on(y, -4 if s > 0 else 184)
                block((0, .035, 0), (.05, .085, .10), [M["steel"]], empty("clip", self.root, p, n), .005)
        self._sail(M, rng)
        self._deck(M, rng)
        self._sphere(M, rng)
        self._frame(M, rng)
        self.props = [(thruster(self.root, p, a, r, M), sp) for p, a, r, sp in (
            ((-.78, -3.18, .06), (0, 1, 0), .30, 7.), ((.78, -3.18, .06), (0, 1, 0), .30, -7.), ((0, -3.62, .06), (0, 1, 0), .34, 6.),
            ((-1.36, -.62, .52), (0, 0, 1), .24, 9.), ((1.36, -.62, .52), (0, 0, 1), .24, -9.),
            ((-.98, -2.02, .86), (1, 0, 0), .21, 5.), ((.98, -2.02, .86), (1, 0, 0), .21, -5.))]
        for s in (-1, 1):
            bar((s * .46, -3.0, .06), (s * .52, -3.18, .06), .05, M["steel"], self.root, 16)
            bar((s * 1.10, -.62, .52), (s * 1.14, -.62, .52), .06, M["steel"], self.root, 16)
            bar((s * .74, -2.02, .56), (s * .90, -2.02, .66), .035, M["steel"], self.root, 16)
        bar((0, -3.40, .06), (0, -3.72, .06), .06, M["steel"], self.root, 16)
        self._arms(M)
        self.update(0)

    def _sail(self, M, rng):
        """橘色帆罩：入口塔、艙口蓋、窗格、扶手、天線、閃光燈。"""
        e = self.sail = empty("sail", self.root, (0, .15, .70))
        e.rotation_euler = (math.pi / 2, 0, 0)                                          # 內部：Y＝往上、Z＝往船尾
        fw, fl = S.curve([0, .25, .70, .95], [.50, .455, .40, .375]), S.curve([0, .25, .70, .95], [.74, .67, .60, .565])

        def sec(Y, A):
            r = (1 - np.clip((Y - .84) / .115, 0, .9999) ** 2.2) ** (1 / 2.2) * .12 + .88
            return S.superellipse(A, fw(Y) * r, fl(Y) * r, fl(Y) * r, 3.0)
        o = S.loft("sail", np.linspace(-.04, .95, 60), sec, M["orange"], e, 160)
        o.data.materials.append(M["gap"])
        C.panels(o, lambda c, n: None if c.y > .82 or c.y < .02 else (c.y > .42, int((math.atan2(c.z, c.x) % TAU) / TAU * 8 + .5) % 8), .007, .009, 1, even=False)
        C.finish(o, .004, None, 2, 28)
        sp = []
        for y in (.05, .385, .455, .79):
            for k in range(44):
                a = TAU * k / 44
                x, z = (float(v) for v in sec(np.array(y), np.array(a)))
                x2, z2 = (float(v) for v in sec(np.array(y), np.array(a + .01)))
                sp.append(((x, y, z), (z2 - z, .05, -(x2 - x)), rng.random()))
        hexbolts("ss", [(Vector(p) + Vector(n).normalized() * .008, n, t) for p, n, t in sp], .0095, .007, M["steel"], e)
        # 艙口：圍圈、蓋、手輪、鉸鏈
        C.finish(drum([(.93, .34), (1.02, .325)], 64, [M["orange"]], e, "coam"), .012, None, 3)
        C.finish(drum([(1.01, .295), (1.07, .285), (1.09, .22)], 64, [M["ti"]], e, "lid"), .010, None, 3)
        C.finish(Bathysphere._ring(e, [(1.13 + .013 * math.sin(TAU * k / 8), .15 + .013 * math.cos(TAU * k / 8)) for k in range(8)], M["yellow"], 48), .002, None, 1)
        for k in range(4):
            bar((0, 1.13, 0), (.15 * math.cos(TAU * k / 4), 1.13, .15 * math.sin(TAU * k / 4)), .009, M["yellow"], e)
        bar((0, 1.06, 0), (0, 1.14, 0), .024, M["steel"], e, 16)
        block((0, 1.05, .32), (.16, .05, .10), [M["steel"]], e, .008)
        for s in (-1, 1):
            n = Vector((s, .13, 0)).normalized()
            up = Vector((0, 1, 0)) - n * n.y
            up.normalize()
            text("ALVIN", .26, M["white"], e, Vector((float(fw(.24)) * s, .24, 0)) + n * .006, Matrix((up.cross(n), up, n)).transposed().to_euler(), .006)
            tube("rail", spline([(s * .40, .86, -.30), (s * .47, .93, -.26), (s * .47, .93, .26), (s * .40, .86, .30)], 40), .014, M["steel"], e)
            led(e, (s * .30, .70, -.66), (s * .25, -.15, -1), .062, M)
        # 前窗（通透的深色玻璃）、攝影機
        q = empty("sw", e, (0, .58, -.625), (0, .06, -1))
        block((0, .004, 0), (.34, .030, .20), [M["steel"]], q, .012)
        block((0, .016, 0), (.28, .016, .145), [C.paint("al_glass", (.010, .016, .022), .04, coat=1)], q, .010)
        hexbolts("wb", [((i * .15, .019, j * .083), (0, 1, 0), .2) for i in (-1, -.33, .33, 1) for j in (-1, 1)], .009, .009, M["dark"], q)
        for x, z, h, r in ((.20, .42, .62, .011), (-.22, .40, .42, .016), (.02, .50, .30, .028)):
            tube("mast", spline([(x, .92, z), (x, .92 + h * .5, z + .01), (x, .92 + h, z + .015)], 12), [r * (1 - .5 * q / 11) for q in range(12)], M["dark"], e)
            C.finish(drum([(.90, r * 2.4), (.98, r * 2.0)], 24, [M["steel"]], empty("mb", e, (x, 0, z)), "mbase"), .004, None, 2)
        C.finish(drum([(1.21, .036), (1.31, .030)], 24, [glow("al_strobe", (1., .25, .08), 5.)], empty("st", e, (.02, 0, .515)), "strobe"), .01, None, 3)

    def _deck(self, M, rng):
        """甲板：防滑墊、吊掛柱、扶手、蓋板、前緣燈架（一圈 LED＋兩支攝影機）。"""
        mat = C.paint("al_grip", (.10, .105, .11), .85, scale=26, micro=.6)
        for y0, y1 in ((.98, 1.62), (-1.75, -.72)):
            for s in (-1, 1):
                block((s * .52, (y0 + y1) / 2, .728 if y0 > 0 else .700), (.66, y1 - y0, .012), [mat], self.root, .004)
        for y, w, l in ((-1.22, .30, .30), (1.32, .26, .36)):
            block((0, y, .742 if y > 0 else .715), (w, l, .03), [M["white"]], self.root, .008, M["worn"])
            hexbolts("db", [((i * (w / 2 - .03), y + j * (l / 2 - .03), .757 if y > 0 else .73), (0, 0, 1), rng.random()) for i in (-1, 1) for j in (-1, 0, 1)], .011, .010, M["steel"], self.root)
        # 吊掛柱（帆罩後面的大 T 形）
        C.finish(drum([(.62, .13), (.80, .11)], 48, [M["ti"]], empty("bt", self.root, (0, -.92, 0), (0, 0, 1)), "bitt"), .012, None, 3)
        C.finish(drum([(.78, .065), (1.02, .062), (1.06, .10), (1.12, .10)], 40, [M["ti"]], empty("bt2", self.root, (0, -.92, 0), (0, 0, 1)), "bitt2"), .010, None, 3)
        for s in (-1, 1):
            P = [(s * .92, -2.0, .60), (s * .92, -1.96, .82), (s * 1.0, -1.2, .90), (s * 1.02, -.95, .90), (s * 1.02, -.90, .66)]
            tube("rail", spline(P, 60), .016, M["steel"], self.root)
            bar((s * .98, -1.45, .62), (s * .98, -1.45, .88), .013, M["steel"], self.root)
        # 前緣燈架
        ang = np.linspace(-1.18, 1.18, 60)
        R = lambda a, z: (1.24 * math.sin(a) * (1 if abs(a) < 9 else 1), 1.30 + 1.36 * math.cos(a) ** .8, z)
        tube("lightbar", [R(a, .60) for a in ang], .024, M["steel"], self.root, 14)
        tube("lightcable", [np.array(R(a, .60)) + [0, -.02, .040 + .016 * math.sin(a * 26)] for a in np.linspace(-1.15, 1.15, 160)], .010, M["rubber"], self.root, 8)
        for k, a in enumerate(np.linspace(-1.05, 1.05, 10)):
            p = Vector(R(a, .60))
            d = Vector((math.sin(a) * .9, math.cos(a) + .25, -.42 - .10 * (k % 2)))
            led(self.root, p + Vector((0, 0, -.10)) + d.normalized() * .10, d, .082, M, 90. if k in (1, 4, 5, 8) else 0)
            block(p + Vector((0, 0, -.05)), (.045, .045, .11), [M["dark"]], self.root, .006)
            bar(p + Vector((0, -.02, 0)), Vector((p.x * .84, p.y - .28, .50)), .014, M["steel"], self.root)
        self.cams = []
        for s in (-1, 1):                                                              # 雲台攝影機
            tube("boom", spline([(s * .95, 1.70, .50), (s * 1.22, 2.10, .66), (s * 1.30, 2.45, .70)], 24), .028, M["steel"], self.root)
            C.finish(drum([(-.06, .055), (.07, .055)], 28, [M["dark"]], empty("pan", self.root, (s * 1.30, 2.45, .76), (0, 0, 1)), "pan"), .008, None, 2)
            c = empty("cam", self.root, (s * 1.30, 2.45, .90))
            C.finish(drum([(-.20, .050), (-.17, .066), (.15, .066), (.17, .058)], 32, [M["ti"]], c, "cbody"), .006, None, 2)
            C.finish(Bathysphere._ring(c, [(.13, .076), (.20, .076), (.20, .050), (.13, .050)], M["dark"], 32), .004, None, 2)
            drum([(.150, .050), (.165, .030)], 32, [C.paint("al_lens", (.01, .012, .03), .03, coat=1)], c, "lens")
            self.cams.append((s, c))

    def _sphere(self, M, rng):
        """鈦合金載人球：赤道焊道、五個觀察窗、窗座螺栓。"""
        R, c0 = 1.02, Vector((0, 1.02, -.44))
        e = self.ball = empty("ball", self.root, c0)
        y = R * np.sin(np.linspace(-math.pi / 2 + .02, math.pi / 2 - .02, 110))

        def sec(Y, A):
            r = np.sqrt(np.maximum(R * R - Y * Y, 0))
            return r * np.cos(A), r * np.sin(A)
        o = S.loft("sphere", y, sec, M["ti"], e, 180, lambda V, A: .007 * np.exp(-(V[..., 2] / .014) ** 2) + .0015 * S.fbm(V.reshape(-1, 3), 6, 3, 3).reshape(A.shape))
        ax = [Vector((math.sin(a) * math.cos(el), math.cos(a) * math.cos(el), math.sin(el))) for a, el in ((0, -.16), (-.62, -.20), (.62, -.20), (-1.32, -.10), (1.32, -.10))]
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if any(f.calc_center_median().normalized().dot(n) > math.cos(.185 / R) for n in ax)], context="FACES")
        bm.to_mesh(o.data)
        bm.free()
        for i, n in enumerate(ax):
            q = empty("port", e, n * (R - .01), n)
            q.scale = (1.72 if i == 0 else 1.45,) * 3
            C.finish(Bathysphere._ring(q, [(-.10, .175), (.030, .160), (.036, .079), (-.10, .079)], M["ti"]), .010, None, 3)
            C.finish(Bathysphere._ring(q, [(.026, .142), (.066, .140), (.066, .079), (.026, .079)], M["steel"]), .006, None, 3)
            hexbolts("rb", [((.122 * math.cos(TAU * k / 12), .066, .122 * math.sin(TAU * k / 12)), (0, 1, 0), rng.random()) for k in range(12)], .0095, .014, M["dark"], q)
            C.finish(Bathysphere._ring(q, [(.04, .098), (.086, .096), (.102, .080), (.04, .078)], M["brass"]), .003, None, 2)
            Bathysphere._window(None, q, False)
        for k in range(9):                                                             # 穿艙接頭和電纜束
            a = -.95 + .24 * k
            n = Vector((math.sin(a) * .92, math.cos(a) * .92, .42)).normalized()
            q = empty("pen", e, n * R, n)
            C.finish(drum([(-.01, .040), (.03, .036)], 6, [M["steel"]], q, "pn"), .003, None, 2)
            p = n * (R + .03)
            tube("cable", spline([p, p + n * .12, p + n * .15 + Vector((0, -.10, .16)), Vector((p.x * 1.02, .30, .62))], 26), .014, M["rubber"] if k % 3 else M["blue"], e)

    def _frame(self, M, rng):
        """底架、滑橇、採樣籃（格柵、樣品箱、採泥管、保溫箱）。"""
        r = self.root
        for s in (-1, 1):
            tube("skid", spline([(s * .92, -1.9, -1.10), (s * .92, -1.7, -1.42), (s * .92, 1.9, -1.42), (s * .92, 2.25, -1.36)], 60), .055, M["steel"], r, 18)
            for y in (-1.5, -.5, .5):
                bar((s * .92, y, -1.40), (s * .84, y, -.78), .040, M["steel"], r, 14)
                C.finish(drum([(-.02, .085), (.02, .080)], 28, [M["steel"]], empty("cl", r, (s * .92, y, -1.40), (0, 1, 0)), "cl"), .004, None, 2)
            bar((s * .92, 1.6, -1.40), (s * 1.02, 1.0, -.55), .040, M["steel"], r, 14)
            bar((s * .92, .5, -1.40), (s * .90, 1.4, -.90), .030, M["steel"], r, 14)
            bar((s * .80, 1.9, .02), (s * .80, 2.35, -1.28), .034, M["steel"], r, 14)
        for y in (-1.5, -.5, .5, 1.6):
            bar((-.92, y, -1.42), (.92, y, -1.42), .034, M["steel"], r, 14)
        b = self.basket = empty("basket", r, (0, 2.75, -1.30))
        w, l = 1.72, 1.10
        for y in (-l / 2, l / 2):
            bar((-w / 2, y, 0), (w / 2, y, 0), .024, M["ti"], b, 12)
            bar((-w / 2, y, .17), (w / 2, y, .17), .018, M["ti"], b, 12)
        for s in (-1, 1):
            bar((s * w / 2, -l / 2, 0), (s * w / 2, l / 2, 0), .024, M["ti"], b, 12)
            bar((s * w / 2, -l / 2, .17), (s * w / 2, l / 2, .17), .018, M["ti"], b, 12)
            for y in np.linspace(-l / 2, l / 2, 5):
                bar((s * w / 2, y, 0), (s * w / 2, y, .17), .012, M["ti"], b)
        for x in np.linspace(-w / 2, w / 2, 23)[1:-1]:
            bar((x, -l / 2, 0), (x, l / 2, 0), .008, M["ti"], b, 8)
        for y in np.linspace(-l / 2, l / 2, 15)[1:-1]:
            bar((-w / 2, y, .006), (w / 2, y, .006), .008, M["ti"], b, 8)
        for x, y, sx, sy, sz, m in ((-.52, -.20, .46, .40, .30, "clear"), (.02, -.28, .38, .30, .24, "yellow"), (.55, -.26, .34, .36, .28, "blue")):
            block((x, y, .02 + sz / 2), (sx, sy, sz), [M[m]], b, .018, None)
            block((x, y, .045 + sz), (sx * 1.05, sy * 1.06, .04), [M["white" if m != "clear" else "dark"]], b, .012, M["worn"])
            tube("hd", spline([(x - .08, y, .06 + sz), (x - .06, y, .13 + sz), (x + .06, y, .13 + sz), (x + .08, y, .06 + sz)], 20), .010, M["yellow"], b)
            hexbolts("bx", [((x + i * sx * .44, y + sy / 2, .06 + j * sz * .62), (0, 1, 0), .3) for i in (-1, 1) for j in (0, 1)], .011, .010, M["steel"], b)
        for i in range(6):                                                             # 採泥管一排，T 形把手
            x = -.62 + .115 * i
            q = empty("core", b, (x, .30, .02), (0, .10, 1))
            if i == 5:
                self.core = (q, Vector((x, .30, .02)))                                 # 右手會夾起來的那一支
            C.finish(drum([(0, .038), (.36, .038)], 24, [M["clear"]], q, "tube"), .004, None, 2)
            C.finish(drum([(.34, .046), (.41, .044)], 24, [M["dark"]], q, "cap"), .005, None, 2)
            bar((0, .40, 0), (0, .50, 0), .009, M["steel"], q)
            bar((-.045, .50, 0), (.045, .50, 0), .012, M["orange"], q)
        block((-.33, .30, .16), (.78, .12, .02), [M["ti"]], b, .004)
        for i in range(2):                                                             # 抽吸採樣罐
            q = empty("jar", b, (.34 + .25 * i, .28, .02), (0, 0, 1))
            C.finish(drum([(0, .095), (.28, .095)], 32, [M["clear"]], q, "jar"), .008, None, 2)
            C.finish(drum([(.27, .105), (.33, .10)], 32, [M["dark"]], q, "jl"), .008, None, 2)
            tube("sh", spline([(.34 + .25 * i, .28, .34), (.36 + .22 * i, .20, .52), (.62, -.10, .50), (.80, -.52, .36)], 30), .020, M["rubber"], b)

    def _arms(self, M, shoulders=((-1, Vector((-.98, 1.92, -.52))), (1, Vector((.98, 1.92, -.52)))), mount=True):
        """兩支七軸機械手：肩座、上臂、肘、前臂、腕、夾爪；外側走油管。"""
        self.arm = []
        for s, sh in shoulders:
            C.finish(block(sh - Vector((0, .12, 0)), (.26, .26, .30), [M["dark"]], self.root, .02), .004)
            if mount:
                bar((s * .94, 1.30, -.45), (s * .98, 1.72, -.52), .07, M["steel"], self.root, 20)
            a = {k: empty(k, self.root) for k in ("up", "fore", "wrist")}
            for k, ln, r0 in (("up", .72, .070), ("fore", .62, .056)):
                e = a[k]
                C.finish(drum([(-.01, r0 * 1.25), (.09, r0 * 1.2), (.13, r0 * .85), (ln - .14, r0 * .80), (ln - .10, r0 * 1.05), (ln - .02, r0 * 1.0)], 36, [M["ti"]], e, "link"), .006, None, 2)
                C.finish(drum([(-r0 * 1.7, r0 * 1.35), (r0 * 1.7, r0 * 1.35)], 36, [M["dark"]], empty("j", e, (0, 0, 0), (1, 0, 0)), "joint"), .010, None, 3)
                hexbolts("jb", [((d * r0 * 1.7, r0 * .95 * math.cos(TAU * i / 6), r0 * .95 * math.sin(TAU * i / 6)), (d, 0, 0), .2) for i in range(6) for d in (-1, 1)], .010, .010, M["steel"], e)
                C.finish(drum([(.14, .024), (.40, .024)], 20, [M["steel"]], empty("cyl", e, (0, 0, r0 * 1.25)), "cyl"), .004, None, 2)
                bar((0, .40, r0 * 1.25), (0, ln - .10, r0 * 1.1), .012, M["clear"], e, 12)
                for d in (-1, 1):
                    tube("oil", spline([(d * r0 * 1.0, .02, r0 * .9), (d * r0 * 1.3, ln * .3, r0 * 1.0), (d * r0 * 1.2, ln * .65, r0 * .8), (d * r0 * .9, ln - .04, r0 * .9)], 24), .009, M["rubber"], e, 8)
                    block((d * r0 * 1.1, ln * .47, r0 * .85), (.022, .03, .05), [M["orange"]], e, .003)
            w = a["wrist"]
            C.finish(drum([(-.02, .058), (.12, .056), (.16, .040), (.22, .046)], 32, [M["ti"]], w, "wr"), .006, None, 2)
            C.finish(drum([(-.09, .064), (.09, .064)], 32, [M["dark"]], empty("j", w, (0, 0, 0), (1, 0, 0)), "joint"), .008, None, 3)
            C.finish(block((0, .235, 0), (.13, .05, .07), [M["steel"]], w, .010), .002)
            jaws = []
            for d in (-1, 1):
                j = empty("jaw", w, (d * .045, .25, 0))
                P = [(0, 0), (.022, .05), (.026, .12), (.004, .185), (-.018, .20), (-.020, .16), (-.002, .11), (-.006, .04), (-.02, 0)]
                m = len(P)
                o = S.mesh("jaw", [(d * x, y, z) for z in (-.022, .022) for x, y in P], [tuple(range(m)), tuple(reversed(range(m, 2 * m)))] + [(i, m + i, m + (i + 1) % m, (i + 1) % m) for i in range(m)], M["steel"], j, rest=False)
                bm_fix(o)
                C.finish(o, .004, None, 2)
                jaws.append((d, j))
            self.arm.append((s, sh, a, jaws))

    def update(self, t):
        r = self.root
        r.rotation_euler = (.030 * math.sin(t * .62) + .010 * math.sin(t * 1.3 + 1), .022 * math.sin(t * .47 + 2), .075 * math.sin(t * .34 - .4))
        r.location = (0, 0, .09 * math.sin(t * .55 + .4))
        for p, sp in self.props:                                                       # 轉速慢慢變：角度是轉速的積分，不會跳
            p.rotation_euler = (0, sp * (t + .55 * math.sin(t * .6 + sp) / .6 * .5), 0)
        for s, c in self.cams:
            c.rotation_euler = (-.32 + .16 * math.sin(t * .5 + s), 0, -s * .22 + .34 * math.sin(t * .37 + 1.3 * s))
        self._move_arms(t, lambda s, ph: Vector((s * (.62 + .12 * math.sin(ph * .8)), 2.86 + .08 * math.sin(ph * .7 + .7), -.42 + .07 * math.sin(ph * .9 + 1.5))), self._pick(t))

    def _pick(self, t):
        """右手夾起一支採泥管、舉起來、再插回去（6.5 秒一輪）。先決定管子在哪裡，再反推手腕，所以夾爪一定剛好夾在管柄上。"""
        g = lambda a, b: float(S.smooth(u, a, b))
        u = (t / 6.5) % 1
        lift, far, shut = g(.22, .42) - g(.60, .80), 1 - g(.0, .15) + g(.87, 1.), g(.13, .20) - g(.81, .87)
        q, p0 = self.core
        turn = .30 * lift * math.sin(TAU * (u - .22) / .58)                           # 舉在半空時慢慢轉給燈看
        q.location = p0 + Vector((.06 * lift ** 1.5, .10 * lift, .50 * lift))
        axis = Vector((.16 * lift + .5 * turn * lift, .10, 1)).normalized()
        q.rotation_euler = axis.to_track_quat("Y", "Z").to_euler()
        ang = Vector((-.55, .70, -.45 + .22 * lift)).normalized()
        grip = Vector((0, 2.75, -1.30)) + q.location + axis * .455
        return grip - ang * (.41 + .20 * far), ang, .05 + .42 * (1 - shut)

    def _move_arms(self, t, target, pick=None):
        """pick＝(手腕位置, 手腕方向, 夾爪張角)：右手照它做，左手照 target 慢慢擺。"""
        for s, sh, a, jaws in self.arm:
            ph = t * .55 + (0 if s > 0 else 2.1)
            tgt = target(s, ph)
            busy = pick is not None and s > 0
            if busy:
                tgt = pick[0]
            el, end = C.ik(sh, tgt, .72, .62, (s * .75, -.15, .75))
            ang = Vector((s * -.10 + .1 * math.sin(ph * .9), .62, -.75 + .18 * math.sin(ph - .6))).normalized() if not busy else pick[1]
            for k, p, d in (("up", sh, el - sh), ("fore", el, end - el), ("wrist", end, ang)):
                a[k].location, a[k].rotation_euler = p, d.to_track_quat("Y", "Z").to_euler()
            if not busy:
                a["wrist"].rotation_euler.rotate_axis("Y", .5 * math.sin(ph * .7))
            for d, j in jaws:
                j.rotation_euler = (0, 0, -d * (pick[2] if busy else .24 + .20 * math.sin(ph * 1.1)))


def float_paint(name, col, band, top, step=2., half=.17, z_top=1.18):
    """浮筒漆：底色＋每隔 step 公尺一圈環帶＋上半淺色；鏽痕往下流、水線髒、刮傷露底漆。讀靜止座標，花紋不會跑。"""
    k = S.Nodes(name)
    p = k.rest()
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(p, sp.inputs[0])
    d = k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FLOORED_MODULO", k.math("ADD", sp.outputs[1], 100. + step / 2), step), step / 2))
    big, run, small, grain = k.noise(p, .55, 7, .62), k.noise(k.rest((1, 1, .10)), 4.2, 8, .68), k.noise(p, 4.6, 9, .74), k.noise(p, 34, 3, .5)
    c = k.mix(k.ramp(big, .34, .68), col, tuple(x * .62 for x in col))
    light = k.math("MAXIMUM", k.ramp(k.math("ADD", d, k.math("MULTIPLY", k.math("SUBTRACT", small, .5), .02)), half, half + .012, 1, 0), k.ramp(sp.outputs[2], z_top, z_top + .015))
    c = k.mix(light, c, k.mix(k.ramp(big, .3, .7), band, tuple(x * .78 for x in band)))
    c = k.mix(k.math("MULTIPLY", k.ramp(run, .52, .76, 0, .62), k.ramp(sp.outputs[2], -1.7, .9, .35, 1.)), c, (.17, .070, .030))
    peel = k.ramp(small, .665, .680)
    c = k.mix(k.ramp(small, .648, .662), c, (.24, .10, .050))
    c = k.mix(peel, c, (.27, .27, .27))
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Metallic"], k.math("MULTIPLY", peel, .8))
    k.put(k.b.inputs["Roughness"], k.ramp(run, .3, .7, .36, .66))
    n = k.bump(grain, .10, .006)
    k.put(k.b.inputs["Normal"], k.bump(k.math("SUBTRACT", 1., k.ramp(small, .65, .67)), .45, .005, n))
    return k.m


def screw(parent, loc, aim, r, mat, blades=3):
    """開放式螺旋槳（沒有導流管）。回傳會轉的空物件。"""
    p = empty("prop", empty("pe", parent, loc, aim))
    C.finish(drum([(-.20 * r, .16 * r), (.12 * r, .15 * r), (.28 * r, .03 * r)], 28, [mat], p, "hub"), .03 * r, None, 2)
    for k in range(blades):
        a, st = TAU * k / blades, []
        for q, ch, pit in ((.12, .22, 1.05), (.42, .42, .75), (.74, .46, .52), (.94, .28, .42), (.995, .07, .40)):
            c, s = math.cos(a + .25 * q * q), math.sin(a + .25 * q * q)
            R, T = Vector((c, 0, s)), Vector((-s, 0, c))
            d = (T * math.cos(pit) + Vector((0, 1, 0)) * math.sin(pit)) * ch * r / 2
            st.append((tuple(R * q * r + d), tuple(R * q * r - d), .035 * r * (1.2 - q)))
        S.foil("blade", st, mat, p, 22, 5)
    return p


class Trieste:
    """深海潛水器 Trieste（1960）：18.1 公尺長的汽油浮筒，下面掛一顆直徑 2.16 公尺的鋼球。
    照美國海軍博物館展出的樣子：深紅艇身、白環帶、白上層、橘塔。前後兩個鐵丸艙，鐵丸往下放就會變輕上浮。頭朝 +Y。"""
    L, deep = 18.1, True

    def __init__(self, parent=None, seed=19):
        rng = random.Random(seed)
        self.root = r = empty("trieste", parent)
        M = self.M = sub_mats("tr_")
        paint = float_paint("tr_float", (.245, .030, .026), (.66, .65, .60), (.66, .65, .60))
        white = cast_steel("tr_white", (.62, .62, .58), (.36, .37, .38), .5)
        ys = [-9.05, -8.2, -7.2, -6.2, 0, 6.2, 7.2, 8.2, 9.05]
        fx, ft, fb = (S.curve(ys, v) for v in ([1.10, 1.45, 1.68, 1.75, 1.75, 1.75, 1.68, 1.42, 1.02], [1.38, 1.44, 1.48, 1.5, 1.5, 1.5, 1.48, 1.44, 1.38], [.15, .85, 1.45, 1.75, 1.75, 1.75, 1.45, .80, .05]))

        def sec(Y, A):
            e = np.sqrt(np.clip((9.06 - np.abs(Y)) / .14, .01, 1) * (2 - np.clip((9.06 - np.abs(Y)) / .14, .01, 1)))
            return S.superellipse(A, fx(Y) * e, ft(Y) * e, fb(Y) * e, 2.15)

        def relief(V, A):
            y = V[..., 1]
            d = np.abs((y + 101.) % 2. - 1.)
            band = .016 * (1 - S.smooth(d, .165, .19))                                       # 環帶是包上去的加強箍
            dent = -.010 * np.sin(math.pi * np.clip(((y + 101.) % 2 - 0) / 2, 0, 1)) ** 2 * (.6 + .4 * np.sin(A * 9 + np.floor((y + 100) / 2) * 2.4))      # 薄鋼板在肋骨之間微微凹
            seam = .006 * np.exp(-((((A * 180 / math.pi) + 7.5) % 45 - 22.5) / .28) ** 2)      # 縱向焊道
            return (band + dent + seam + .004 * S.fbm(V.reshape(-1, 3), 1.6, 81, 3).reshape(A.shape)) * S.smooth(-np.abs(y), -9.0, -8.85)
        hull = S.loft("float", np.concatenate([np.linspace(-9.055, -8.9, 9), np.linspace(-8.88, 8.88, 560), np.linspace(8.9, 9.055, 9)]), sec, paint, r, 200, relief)

        def on(y, deg):
            f = lambda yy, dd: np.array([float(v) for v in sec(np.array(yy, float), np.array(math.radians(dd)))])
            p, tx, ty = f(y, deg), f(y, deg + .6) - f(y, deg - .6), (f(y + .02, deg) - f(y - .02, deg)) / .04
            n = Vector((tx[1], 0, -tx[0])).normalized()
            n.y = -(n.x * ty[0] + n.z * ty[1])
            n.normalize()
            return Vector((p[0], y, p[1])), n
        spots = []
        for i in range(-4, 5):
            for d in range(0, 360, 5):
                for s in (-1, 1):
                    p, n = on(2. * i + s * .125, d + 1.)
                    spots.append((p + n * .015, n))
        C.rivets("rv", spots, .020, M["steel"], r, 8)
        # 舭龍骨、注油口、排氣閥、吊耳、排水孔
        for s in (-1, 1):
            for y in np.arange(-7, 7.1, 2):
                p, n = on(y + .62, 62 if s > 0 else 118)
                q = empty("fill", r, p, n)
                C.finish(drum([(-.02, .17), (.05, .16)], 40, [white], q, "fl"), .010, None, 2)
                hexbolts("fb", [((.125 * math.cos(TAU * k / 8), .05, .125 * math.sin(TAU * k / 8)), (0, 1, 0), rng.random()) for k in range(8)], .016, .016, M["steel"], q)
                C.finish(drum([(.05, .07), (.11, .06)], 6, [M["brass"]], q, "cap"), .006, None, 2)
            for y in (-5., -1., 3., 7.):
                p, n = on(y, -28 if s > 0 else 208)
                q = empty("lug", r, p, n)
                block((0, .06, 0), (.05, .16, .22), [M["steel"]], q, .012)
                C.finish(Bathysphere._ring(empty("lr", q, (0, .15, 0), (1, 0, 0)), [(-.02, .075), (.02, .075), (.02, .045), (-.02, .045)], M["steel"], 28), .006, None, 2)
            tube("bilge", [tuple(on(y, -40 if s > 0 else 220)[0] + on(y, -40 if s > 0 else 220)[1] * .05) for y in np.linspace(-6.4, 6.4, 90)], .06, C.paint("tr_red", (.215, .028, .024), .5, scale=1.4, grime=.4), r, 14)
        # 船首尾：方形水壓載艙口、尾鰭
        for s in (-1, 1):
            for x in (-.45, .45):
                q = empty("vent", r, (x, s * 9.055, .72), (0, s, 0))
                C.finish(Bathysphere._ring(q, [(-.02, .20), (.035, .19), (.035, .14), (-.02, .14)], M["steel"], 40), .008, None, 2)
                drum([(-.01, .14), (.004, .14)], 40, [M["gap"]], q, "vh")
                for k in range(3):
                    bar((-.14, .02, -.07 + .07 * k), (.14, .02, -.07 + .07 * k), .008, M["steel"], q)
        o = S.foil("rudder", [((0, -6.75, -1.35), (0, -8.9, -1.05), .11), ((0, -6.9, -2.1), (0, -8.95, -2.1), .10), ((0, -7.2, -2.95), (0, -8.95, -2.95), .08)], paint, r, 40, 10)
        self._top(M, white, rng)
        self._ball(M, white, rng, on)
        self.update(0)

    def _top(self, M, white, rng):
        """上層：走道箱體、甲板格柵、欄杆、塔、推進器、信號桿。"""
        r = self.root
        w = S.curve([-8.6, -7.6, 7.6, 8.6], [.45, .78, .78, .45])
        o = S.loft("casing", np.linspace(-8.7, 8.7, 200), lambda Y, A: (lambda x, z: (x, z + 1.62))(*S.superellipse(A, w(Y) * np.sqrt(np.clip((8.72 - abs(Y)) / .2, .02, 1)), .24 + 0 * Y, .30 + 0 * Y, 5.)), white, r, 72)
        o.data.materials.append(M["gap"])
        C.panels(o, lambda c, n: (int((c.y + 9) / 1.2), c.x > 0, abs(n.z) > .6) if abs(c.y) < 8 and c.z > 1.45 else None, .010, .010, 1, even=False)
        C.finish(o, .006, None, 2, 28)
        grip = C.paint("tr_grip", (.13, .13, .13), .85, scale=20, micro=.6)
        for y in np.arange(-7.4, 7.6, 1.2):
            if abs(y - .2) < 1.0:
                continue
            block((0, y, 1.878), (.86, 1.06, .014), [grip], r, .004)
            for s in (-1, 1):                                                          # 排水槽
                block((s * .765, y, 1.62), (.05, .52, .10), [M["gap"]], r, .02)
        for s in (-1, 1):                                                              # 欄杆：立柱＋兩道鏈
            P = [y for y in np.arange(-7.6, 7.7, 1.27) if abs(y - .2) > .9]
            for y in P:
                bar((s * .70, y, 1.84), (s * .72, y, 2.72), .020, M["steel"], r, 12)
                C.finish(drum([(1.84, .05), (1.88, .045)], 20, [M["steel"]], empty("pb", r, (s * .70, y, 0), (0, 0, 1)), "pb"), .004, None, 1)
            for a, b in zip(P, P[1:]):
                if b - a > 1.5:
                    continue
                for h, sag in ((2.70, .055), (2.30, .06)):
                    tube("life", [(s * .715, a + (b - a) * q, h - sag * 4 * q * (1 - q)) for q in np.linspace(0, 1, 14)], .009, M["steel"], r, 7)
        # 塔
        e = empty("sail", r, (0, .2, 1.84))
        e.rotation_euler = (math.pi / 2, 0, 0)

        def sec(Y, A):
            return S.superellipse(A, .60 - .05 * Y, .82 - .07 * Y, .82 - .07 * Y, 3.6)
        o = S.loft("tower", np.linspace(-.02, 1.72, 70), sec, M["orange"], e, 140)
        o.data.materials.append(M["gap"])
        C.panels(o, lambda c, n: None if c.y > 1.66 or c.y < .04 else (int(c.y / .58), int((math.atan2(c.z, c.x) % TAU) / TAU * 8 + .5) % 8), .010, .010, 1, even=False)
        C.finish(o, .010, None, 2, 28)
        sp = []
        for y in (.06, .53, .63, 1.11, 1.21, 1.64):
            for k in range(48):
                a = TAU * k / 48
                p, q = (np.array([float(v) for v in sec(np.array(y), np.array(a + d))]) for d in (0, .01))
                n = Vector((q[1] - p[1], .05, -(q[0] - p[0]))).normalized()
                sp.append((Vector((p[0], y, p[1])) + n * .008, n))
        C.rivets("tr", sp, .013, M["steel"], e, 8)
        C.finish(Bathysphere._ring(e, [(1.70, .52), (1.86, .52), (1.86, .47), (1.70, .47)], M["orange"], 64), .010, None, 2)
        for x, z, h, rr in ((.30, .45, 1.15, .020), (-.30, .45, .80, .028), (0, -.50, .62, .045)):
            tube("mast", [(x, 1.7 + h * q, z) for q in np.linspace(0, 1, 6)], rr, white if rr > .025 else M["steel"], e)
        C.finish(drum([(2.30, .085), (2.44, .080)], 28, [glow("tr_lamp", (1., .93, .75), 6.)], empty("ml", e, (0, 0, -.50)), "ml"), .02, None, 3)
        for s in (-1, 1):
            text("TRIESTE", .215, M["white"], e, Vector((s * (.60 - .05 * .86) + s * .012, .86, 0)), Matrix((Vector((0, 1, 0)).cross(Vector((s, 0, 0))), Vector((0, 1, 0)), Vector((s, 0, 0)))).transposed().to_euler(), .008)
            for k in range(6):                                                         # 塔側爬梯
                y = .18 + .25 * k
                tube("rung", spline([(s * .10 - .12, y, .80), (s * .10 - .12, y, .90), (s * .10 + .12, y, .90), (s * .10 + .12, y, .80)], 18), .014, M["steel"], e, 8)
        # 甲板上的推進器：前後各一對推進、一具轉向
        self.props = []
        for x, y, a, rr, sp_ in ((-.62, -4.6, (0, 1, 0), .36, 5.), (.62, -4.6, (0, 1, 0), .36, -5.), (-.62, 4.9, (0, 1, 0), .36, 4.4), (0, 6.6, (1, 0, 0), .34, 3.8)):
            z = 2.42
            C.finish(drum([(1.86, .10), (2.10, .075), (z - .10, .07)], 32, [white], empty("pd", r, (x, y, 0), (0, 0, 1)), "ped"), .010, None, 2)
            q = empty("mot", r, (x, y, z), a)
            C.finish(drum([(-.52, .07), (-.46, .15), (.20, .16), (.30, .09)], 40, [white], q, "motor"), .02, None, 3)
            for k in range(3):
                C.finish(drum([(-.36 + .16 * k, .172), (-.33 + .16 * k, .172)], 40, [M["steel"]], q, "clamp"), .004, None, 1)
            A = Vector(a)
            self.props.append((screw(r, Vector((x, y, z)) + A * .40, a, rr, M["brass"]), sp_))
            tube("cable", spline([Vector((x, y, z)) - A * .48, Vector((x, y, z - .10)) - A * .66, Vector((x, y, 2.02)) - A * .52, Vector((x, y, 1.87)) - A * .30], 24), .018, M["rubber"], r)

    def _ball(self, M, white, rng, on):
        """鋼球：兩圈接合帶、錐形窗、艙門井、吊帶、儀器；前後鐵丸艙；導索。"""
        r, R = self.root, 1.08
        c0 = Vector((0, .1, -2.72))
        e = self.ball = empty("ball", r, c0)
        steel = cast_steel("tr_ball", (.58, .58, .54), (.36, .37, .38), .48)
        y = R * np.sin(np.linspace(-math.pi / 2 + .02, math.pi / 2 - .02, 130))
        o = S.loft("sphere", y, lambda Y, A: (np.sqrt(np.maximum(R * R - Y * Y, 0)) * np.cos(A), np.sqrt(np.maximum(R * R - Y * Y, 0)) * np.sin(A)), steel, e, 200,
                   lambda V, A: .020 * (np.exp(-((V[..., 1] - .40) / .055) ** 6) + np.exp(-((V[..., 1] + .40) / .055) ** 6)) + .002 * S.fbm(V.reshape(-1, 3), 5, 5, 3).reshape(A.shape))
        nw = Vector((0, .93, -.36)).normalized()
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().normalized().dot(nw) > math.cos(.25 / R)], context="FACES")
        bm.to_mesh(o.data)
        bm.free()
        q = empty("port", e, nw * (R - .012), nw)
        q.scale = (1.9,) * 3
        C.finish(Bathysphere._ring(q, [(-.10, .190), (.050, .150), (.058, .079), (-.10, .079)], steel), .012, None, 3)
        C.finish(Bathysphere._ring(q, [(.050, .135), (.085, .132), (.085, .079), (.050, .079)], M["steel"]), .006, None, 3)
        hexbolts("wb", [((.112 * math.cos(TAU * k / 10), .085, .112 * math.sin(TAU * k / 10)), (0, 1, 0), rng.random()) for k in range(10)], .011, .015, M["dark"], q)
        Bathysphere._window(None, q, True)
        for yy in (.40, -.40):                                                         # 接合帶的夾塊
            rr = math.sqrt(R * R - yy * yy)
            for k in range(12):
                a = TAU * (k + .5) / 12
                n = Vector((math.cos(a) * rr, yy, math.sin(a) * rr)).normalized()
                g = empty("clamp", e, n * (R + .008), n)
                block((0, .03, 0), (.085, .075, .15), [M["steel"]], g, .012, M["worn"])
                hexbolts("cb", [((0, .067, z), (0, 1, 0), rng.random()) for z in (-.045, .045)], .018, .018, M["dark"], g)
        # 艙門井（從球後面往上穿過浮筒）
        C.finish(drum([(-1.0, .52), (1.35, .50)], 64, [white], empty("shaft", r, (0, -.92, -2.55), (0, .22, 1)), "shaft"), .015, None, 3)
        C.finish(drum([(-.10, .58), (.02, .58)], 64, [steel], empty("sf", r, (0, -.92, -2.20), (0, .22, 1)), "flange"), .010, None, 2)
        hexbolts("fb", [((.545 * math.cos(TAU * k / 20), -.92 + .545 * math.sin(TAU * k / 20), -2.17 - .22 * .545 * math.sin(TAU * k / 20)), (0, .22, 1), .2) for k in range(20)], .018, .02, M["dark"], r)
        for s in (-1, 1):                                                              # 吊帶：扁鋼兩側拉住球
            for yy in (.62, -.45):
                a, b = c0 + Vector((s * .92, yy * .62, .42)), Vector((s * .98, yy * 1.28, -1.18))
                bar(a, b, .045, M["steel"], r, 16)
                hp, hn = on(a.y + (b.y - a.y) * .777, math.degrees(math.atan2(-1.43, s * .95)))
                C.finish(drum([(-.05, .14), (.035, .125)], 32, [white], empty("pad", r, hp, hn), "pad"), .010, None, 2)
                for p in (a, b):
                    C.finish(drum([(-.05, .085), (.05, .085)], 28, [M["steel"]], empty("pin", r, p, (1, 0, 0)), "pin"), .008, None, 2)
            for k, (yy, ax) in enumerate(((1.15, (s * .15, .9, -.7)), (.75, (s * .4, .6, -.9)))):      # 探照燈
                p = Vector((s * 1.15, yy, -2.05))
                bar(Vector((s * .96, yy, -1.20)), p, .028, M["steel"], r, 12)
                hp, hn = on(yy, math.degrees(math.atan2(-1.50, s * .99)))
                C.finish(drum([(-.03, .095), (.03, .085)], 28, [white], empty("pad", r, hp, hn), "pad"), .008, None, 2)
                led(r, p + Vector((0, .02, -.10)), ax, .12, M, 260. if k == 0 else 0)
            tube("cond", spline([(s * .55, .35, -1.72), (s * .72, .30, -1.95), (s * .70, .32, -2.15), c0 + Vector((s * .60, .25, .86))], 30), .026, M["rubber"], r)
            tube("cond", spline([(s * .40, -.20, -1.74), (s * .50, -.10, -1.88), c0 + Vector((s * .42, -.05, 1.0))], 24), .018, M["blue"], r)
        # 鐵丸艙：圓筒＋漏斗＋電磁閥
        self.hop = []
        for y0 in (3.6, -3.6):
            h = empty("hopper", r, (0, y0, 0), (0, 0, -1))                              # 內部 +Y＝往下
            C.finish(drum([(1.55, .74), (2.10, .72), (2.62, .20), (2.78, .18)], 72, [white], h, "hop"), .018, None, 3)
            C.finish(drum([(2.06, .775), (2.14, .775)], 72, [M["steel"]], h, "hb"), .008, None, 2)
            hexbolts("hh", [((.75 * math.cos(TAU * k / 24), 2.14, .75 * math.sin(TAU * k / 24)), (0, 1, 0), rng.random()) for k in range(24)], .018, .02, M["dark"], h)
            C.finish(drum([(2.74, .25), (2.96, .25)], 48, [M["dark"]], h, "coil"), .012, None, 3)
            C.finish(drum([(2.95, .15), (3.06, .11)], 40, [M["brass"]], h, "nozzle"), .008, None, 2)
            for k in range(6):
                a = TAU * k / 6
                n = Vector((math.cos(a), 0, math.sin(a)))
                S.foil("gus", [((n.x * .24, 2.72, n.z * .24), (n.x * .18, 2.58, n.z * .18), .022), ((n.x * .73, 2.24, n.z * .73), (n.x * .66, 2.12, n.z * .66), .022)], M["steel"], h, 12, 3)
            self.hop.append(y0)
        # 落下的鐵丸：每顆有自己的出發時間，落得越久散得越開
        g = np.random.default_rng(3)
        self.sn = 900
        self.sp = g.uniform(0, 1, self.sn)
        self.sd = g.normal(size=(self.sn, 2))
        self.sy = np.where(np.arange(self.sn) % 2 == 0, 3.6, -3.6)
        ico = np.array([(0, 0, 1), (.94, 0, 0), (0, .94, 0), (-.94, 0, 0), (0, -.94, 0), (0, 0, -1)]) * .016
        self.ico = ico * 1.0
        F = [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 1), (5, 2, 1), (5, 3, 2), (5, 4, 3), (5, 1, 4)]
        self.shot = S.mesh("shot", self._shot(0.), [tuple(i * 6 + j for j in f) for i in range(self.sn) for f in F], C.paint("tr_shot", (.20, .20, .21), .4, 1, scale=9), r, rest=False)
        # 導索：從艇腹垂下的鏈，慢慢擺
        n = 60
        self.cn = n
        V, F = self._link()
        self.link = V
        self.chain = S.mesh("chain", self._chain(0.), [tuple(i * len(V) + j for j in f) for i in range(n) for f in F], M["steel"], r, rest=False)

    def _shot(self, t):
        age = (self.sp + t / 2.6) % 1 * 2.6
        z = -3.05 - .95 * age - .12 * age ** 2
        s = .035 + .055 * age ** 1.3
        P = np.stack([self.sd[:, 0] * s + .05 * np.sin(t * .7 + z), self.sy + self.sd[:, 1] * s, z], -1)
        return (P[:, None] + self.ico[None] * (1.0 - .9 * S.smooth(age, 2.1, 2.6))[:, None, None]).reshape(-1, 3)

    @staticmethod
    def _link():
        """一節鏈環（跑道形的圈）。"""
        a = np.linspace(0, TAU, 18, endpoint=False)
        c = np.stack([.038 * np.cos(a), 0 * a, .038 * np.sin(a) + .028 * np.sign(np.sin(a))], -1)
        T = np.roll(c, -1, 0) - np.roll(c, 1, 0)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        N = np.array([0., 1, 0])
        B = np.cross(T, N)
        b = np.linspace(0, TAU, 7, endpoint=False)
        V = (c[:, None] + .012 * (N * np.cos(b)[None, :, None] + B[:, None] * np.sin(b)[None, :, None])).reshape(-1, 3)
        return V, [(i * 7 + j, i * 7 + (j + 1) % 7, (i + 1) % 18 * 7 + (j + 1) % 7, (i + 1) % 18 * 7 + j) for i in range(18) for j in range(7)]

    def _chain(self, t):
        s = np.arange(self.cn) * .104
        a = .10 * np.sin(t * .6 - s * .35) * S.smooth(s, 0, 4)
        b = .08 * np.sin(t * .47 - s * .3 + 1) * S.smooth(s, 0, 4)
        P = np.stack([np.cumsum(np.sin(a)) * .104, -6.1 + np.cumsum(np.sin(b)) * .104, -1.72 - s], -1)
        out = []
        for i in range(self.cn):
            V = self.link if i % 2 else self.link[:, [1, 0, 2]] * [1, -1, 1]
            out.append(V + P[i] + V[:, 2:3] * np.array([[-math.sin(a[i]), -math.sin(b[i]), 0]]))
        return np.concatenate(out)

    def update(self, t):
        r = self.root
        r.rotation_euler = (.030 * math.sin(t * .42), .034 * math.sin(t * .35 + 1), .07 * math.sin(t * .22 - .5))
        r.location = (0, 0, .22 * math.sin(t * .4))
        for p, sp in self.props:
            p.rotation_euler = (0, sp * (t + .4 * math.sin(t * .5 + sp)), 0)
        for o, V in ((self.shot, self._shot(t)), (self.chain, self._chain(t))):
            o.data.vertices.foreach_set("co", V.astype("f").ravel())
            o.data.update()


def sphere_shell(name, R, mat, parent, holes=(), relief=None, seg=200, rings=130):
    """球殼（軸是 Y），holes＝[(方向, 開孔半徑)]：窗的地方挖洞，後面才放得下深窗筒。"""
    import bmesh
    y = R * np.sin(np.linspace(-math.pi / 2 + .02, math.pi / 2 - .02, rings))
    f = lambda Y: np.sqrt(np.maximum(R * R - Y * Y, 0))
    o = S.loft(name, y, lambda Y, A: (f(Y) * np.cos(A), f(Y) * np.sin(A)), mat, parent, seg, relief)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[q for q in bm.faces if any(q.calc_center_median().normalized().dot(Vector(n).normalized()) > math.cos(r / R) for n, r in holes)], context="FACES")
    bm.to_mesh(o.data)
    bm.free()
    return o


def seam_paint(name, col, lines, rings=(), w=.0065, rough=.34):
    """白色玻璃鋼外殼，板縫用材質畫（顏色變深＋凹下去）：曲面網格不照縫的方向時，用 panels() 會切成鋸齒，用這個永遠是直的。
    lines＝[(軸 0/1/2, 位置)]、rings＝[(y, z, 半徑)]（只畫在 x<0 那面）；座標是物件自己的靜止座標。"""
    k = S.Nodes(name)
    p = k.rest()
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(p, sp.inputs[0])
    ds = [k.math("ABSOLUTE", k.math("SUBTRACT", sp.outputs[a], v)) for a, v in lines]
    for y, z, rr in rings:
        d = k.math("SQRT", k.math("ADD", k.math("POWER", k.math("SUBTRACT", sp.outputs[1], y), 2.), k.math("POWER", k.math("SUBTRACT", sp.outputs[2], z), 2.)))
        ds.append(k.math("ADD", k.math("ABSOLUTE", k.math("SUBTRACT", d, rr)), k.math("GREATER_THAN", sp.outputs[0], 0.)))
    m = ds[0]
    for d in ds[1:]:
        m = k.math("MINIMUM", m, d)
    groove = k.ramp(m, w * .55, w, 1, 0)
    big, run, fine = k.noise(p, 1.1, 6, .6), k.noise(k.rest((1, 1, .12)), 5, 8, .68), k.noise(p, 22, 4, .55)
    c = k.mix(k.ramp(big, .35, .7), col, tuple(x * .88 for x in col))
    c = k.mix(k.math("MULTIPLY", k.ramp(run, .55, .78, 0, .5), 1.), c, (.38, .37, .33))
    c = k.mix(k.ramp(m, w, .05, .30, 0), c, (.30, .29, .26))                              # 縫旁邊積的髒
    k.put(k.b.inputs["Base Color"], k.mix(groove, c, (.018, .019, .022)))
    k.put(k.b.inputs["Roughness"], k.ramp(run, .3, .7, rough - .06, rough + .16))
    k.b.inputs["Coat Weight"].default_value = .25
    n = k.bump(k.math("SUBTRACT", 1., k.ramp(m, w * .5, w * 1.3, 1, 0)), 1., .006)
    k.put(k.b.inputs["Normal"], k.bump(fine, .05, .004, n))
    return k.m


class LimitingFactor:
    """Limiting Factor（Triton 36000/2，2020 年載人最深 10,934 公尺）：寬 4.6、厚 1.9、高 3.7 公尺，比長還寬。
    白色枕頭形外殼、中下方三個大窗（上二下一）、兩端各一組 5 具推進器、10 片 LED 燈板、右側一支機械手、頂上白色護欄。正面朝 +Y。"""
    L, deep = 6.6, True

    def __init__(self, parent=None, seed=23):
        import bmesh
        rng = random.Random(seed)
        self.root = r = empty("limiting", parent)
        M = self.M = sub_mats("lf_")
        black = dict(M, orange=M["dark"])
        W = 1.98                                                                       # 外殼半寬（推進器在外側）
        fd = S.curve([-W, -1.6, -.9, 0, .9, 1.6, W], [.70, .86, .93, .95, .93, .86, .70])      # 半厚
        ft = S.curve([-W, -1.6, 0, 1.6, W], [1.38, 1.56, 1.62, 1.56, 1.38])
        fb = S.curve([-W, -1.6, -1.05, 0, 1.05, 1.6, W], [.55, .95, 1.62, 1.82, 1.62, .95, .55])      # 下緣往兩端收
        e = empty("fair", r)
        e.rotation_euler = (0, 0, -math.pi / 2)                                        # 內部 Y＝左右寬、−X＝正面

        def sec(Y, A):
            n = np.sqrt(np.clip((W + .005 - np.abs(Y)) / .22, .004, 1) * (2 - np.clip((W + .005 - np.abs(Y)) / .22, .004, 1)))
            return S.superellipse(A, fd(Y) * n, ft(Y) * n, fb(Y) * n, 3.1)
        ys = np.concatenate([W * np.sin(np.linspace(-math.pi / 2, -1.2, 24)), np.linspace(-W * math.sin(1.2), W * math.sin(1.2), 200)[1:-1], W * np.sin(np.linspace(1.2, math.pi / 2, 24))])
        ports = [(-.56, -.52, .40), (.56, -.52, .40), (0, -1.18, .31)]                     # (左右, 高, 開孔半徑)

        def relief(V, A):
            h = 0
            for px, pz, pr in ports:                                                    # 窗的地方外殼往內凹成漏斗
                d = np.hypot(V[..., 1] - px, V[..., 2] - pz)
                h = h - .05 * np.exp(-(d / (pr * 1.18)) ** 4) * (V[..., 0] < 0)
            return h + .003 * S.fbm(V.reshape(-1, 3), 1.3, 91, 3).reshape(A.shape)
        o = S.loft("fairing", ys, sec, seam_paint("lf_shell", (.76, .77, .75), [(1, -1.12), (1, 1.12), (1, -1.72), (1, 1.72), (2, .22), (2, -1.02), (2, 1.36)]), e, 260, relief)

        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[q for q in bm.faces if q.calc_center_median().x < -.3 and any(math.hypot(q.calc_center_median().y - px, q.calc_center_median().z - pz) < pr * .97 for px, pz, pr in ports)], context="FACES")
        bm.to_mesh(o.data)
        bm.free()
        front = lambda x, z: float(fd(x)) * max(0., 1 - (abs(z) / float(ft(x) if z > 0 else fb(x))) ** 3.1) ** (1 / 3.1)
        # 三個壓克力大窗：漏斗唇、鈦座圈、螺栓、厚玻璃、裡面亮著儀表的艙
        glass = bpy.data.materials.new("lf_acryl")
        glass.use_nodes = True
        b = next(n for n in glass.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        for k_, v_ in (("Base Color", (.45, .70, .75, 1)), ("Roughness", .02), ("Alpha", .13), ("Coat Weight", .6), ("Specular IOR Level", 1.)):
            b.inputs[k_].default_value = v_
        glass.surface_render_method = "BLENDED"
        self.cabin(r, M, rng)
        for px, pz, pr in ports:
            y0 = front(px, pz) - .06
            dx, dz = ((front(px + a, pz + b) - front(px - a, pz - b)) / .2 for a, b in ((.1, 0), (0, .1)))
            q = empty("port", r, (px, y0, pz), (-dx, 1, -dz))                               # 照外殼那一點的法線擺，窗框才會貼合
            C.finish(Bathysphere._ring(q, [(-.15, pr * 1.24), (.050, pr * 1.24), (.090, pr * 1.15), (.092, pr * 1.04), (.050, pr * .92), (-.12, pr * .80), (-.15, pr * .98)], M["white"], 96), .010, None, 3)
            C.finish(Bathysphere._ring(q, [(-.13, pr * .86), (-.02, pr * .84), (-.02, pr * .66), (-.13, pr * .62)], M["ti"], 96), .006, None, 3)
            hexbolts("pb", [((pr * .75 * math.cos(TAU * k / 18), -.018, pr * .75 * math.sin(TAU * k / 18)), (0, 1, 0), rng.random()) for k in range(18)], .013, .013, M["steel"], q)
            C.finish(Bathysphere._ring(q, [(-.10, pr * .67), (-.008, pr * .665), (-.008, pr * .62), (-.10, pr * .60)], M["dark"], 96), .004, None, 2)
            P = [(-.012 + .05 * (1 - u * u), pr * .625 * u) for u in np.linspace(1, .004, 14)]
            S.mesh("acrylic", [(rr * math.cos(TAU * k / 64), yy, rr * math.sin(TAU * k / 64)) for yy, rr in P for k in range(64)],
                   [(i * 64 + k, i * 64 + (k + 1) % 64, (i + 1) * 64 + (k + 1) % 64, (i + 1) * 64 + k) for i in range(len(P) - 1) for k in range(64)], glass, q, rest=False)
        # 外殼小件：四分之一轉扣、嵌入把手、排水百葉、鏤空吊點、名字
        sp = []
        for z in (-1.02, .22):
            for x in np.arange(-1.62, 1.63, .18):
                if all(math.hypot(x - px, z - pz) > pr + .20 for px, pz, pr in ports):
                    sp += [((x, s * (front(x, z + d) + .010), z + d), (0, s, .0), rng.random()) for s in (-1, 1) for d in (-.045, .045) if front(x, z + d) > .55]
        for x in (-1.12, 1.12):
            for z in np.arange(-.85, 1.4, .17):
                sp += [((x + d, s * (front(x + d, z) + .004), z), (0, s, 0), rng.random()) for s in (-1, 1) for d in (-.045, .045) if front(x + d, z) > .55]
        hexbolts("dz", sp, .011, .005, M["steel"], r)
        for s in (-1, 1):
            for x, z, w, h in ((-1.42, .62, .22, .07), (1.42, .62, .22, .07), (-1.42, -.35, .22, .07), (1.42, -.35, .22, .07), (-.45, .50, .20, .06), (.45, .50, .20, .06)):
                q = empty("rec", r, (x, s * front(x, z), z), (0, s, .02))
                block((0, .004, 0), (w, .022, h), [M["gap"]], q, .010)
                tube("grab", spline([(-w * .42, .006, 0), (-w * .36, .030, 0), (w * .36, .030, 0), (w * .42, .006, 0)], 18), .010, M["steel"], q, 10)
            for x in (-1.45, 1.45):
                q = empty("vent", r, (x, s * front(x, .98), .98), (0, s, .06))
                for k in range(6):
                    block((0, .008, -.075 + .03 * k), (.34, .020, .011), [M["dark"]], q, .004)
            text("LIMITING FACTOR", .165, M["dark"], r, (0, s * (front(0, .86) + .013), .86), (math.pi / 2, 0, math.pi if s > 0 else 0), .003)
        # 10 片 LED 燈板：上緣一排、兩側、下面
        gl = glow("lf_panel", (.90, .97, 1.), 15.)
        for k, (x, z, d) in enumerate([(x, 1.30, (x * .05, 1, -.30)) for x in (-1.25, -.75, -.25, .25, .75, 1.25)] + [(s * 1.42, z, (s * .15, 1, -.10)) for s in (-1, 1) for z in (.10, -.72)]):
            q = empty("panel", r, (x, front(x, z) + .055, z), d)
            C.finish(block((0, 0, 0), (.30, .070, .125), [M["dark"]], q, .010), .003)
            block((0, .034, 0), (.262, .012, .090), [M["steel"]], q, .004)
            for i in range(8):
                for j in range(2):
                    block((-.112 + .032 * i, .041, -.020 + .040 * j), (.024, .006, .030), [gl], q, .002)
            hexbolts("ph", [((i * .138, .030, j * .050), (0, 1, 0), .2) for i in (-1, 1) for j in (-1, 1)], .008, .008, M["steel"], q)
            for i in (-1, 1):
                bar((i * .10, -.12, 0), (i * .10, -.03, 0), .012, M["steel"], q)
            if k in (0, 2, 3, 5):
                d_ = bpy.data.lights.new("panel", "SPOT")
                d_.energy, d_.color, d_.spot_size, d_.spot_blend, d_.shadow_soft_size = 110, (.90, .96, 1), 1.3, .9, .10
                o_ = bpy.data.objects.new("panel", d_)
                bpy.context.scene.collection.objects.link(o_)
                o_.parent, o_.location, o_.rotation_euler = q, (0, .09, 0), (math.pi / 2, 0, 0)
        # 推進器：兩端各 5 具，裝在黑色管架上
        self.props = []
        for s in (-1, 1):
            X = s * 2.02
            for z in (-.42, .02, .46):
                tube("frame", spline([(s * 1.62, -.50, z), (X + s * .12, -.46, z), (X + s * .16, 0, z), (X + s * .12, .46, z), (s * 1.62, .50, z)], 50), .028, M["dark"], r, 12)
            for y in (-.46, .46):
                bar((X + s * .12, y, -.46), (X + s * .12, y, .50), .026, M["dark"], r, 12)
            for p, a, rr, sp_ in (((X + s * .20, .30, .25), (0, 1, 0), .19, 9.), ((X + s * .20, -.30, .25), (0, 1, 0), .19, -9.), ((X + s * .24, .27, -.20), (0, 0, 1), .19, 11.), ((X + s * .24, -.27, -.20), (0, 0, 1), .19, -11.), ((X + s * .26, 0, .64), (1, 0, 0), .17, 7.)):
                self.props.append((thruster(r, p, a, rr, black), sp_ * s))
            for k in range(4):
                tube("cb", spline([(s * 1.60, -.3 + .2 * k, .30), (X + s * .05, -.34 + .2 * k, .52 + .05 * k), (X + s * .18, -.30 + .2 * k, .30)], 24), .012, M["rubber"] if k % 2 else M["blue"], r, 8)
        # 頂部：入口井、艙口蓋、護欄、吊點、天線、閃光燈
        self._top(M, rng)
        # 底部：配重、滑橇、下壓感測器
        for s in (-1, 1):
            tube("skid", spline([(s * .74, -.80, -1.62), (s * .74, -.74, -1.98), (s * .74, .74, -1.98), (s * .74, .80, -1.62)], 50), .040, M["steel"], r, 14)
            C.finish(drum([(-.42, .085), (.42, .085)], 32, [M["dark"]], empty("wt", r, (s * .40, 0, -1.90), (0, 1, 0)), "weight"), .012, None, 3)
            for y in (-.25, .25):
                bar((s * .40, y, -1.90), (s * .40, y, -1.70), .018, M["steel"], r)
                C.finish(drum([(-.02, .10), (.02, .10)], 32, [M["yellow"]], empty("wc", r, (s * .40, y, -1.90), (0, 1, 0)), "clamp"), .004, None, 1)
        q = empty("ctd", r, (-1.02, .90, -1.05), (0, 0, 1))
        C.finish(drum([(-.26, .050), (.22, .050), (.27, .030)], 28, [M["clear"]], q, "ctd"), .006, None, 2)
        for z in (-.18, .14):
            C.finish(drum([(z - .015, .058), (z + .015, .058)], 28, [M["steel"]], q, "cc"), .003, None, 1)
        Alvin._arms(self, M, ((1, Vector((1.12, .98, -.70))),), False)
        self.update(0)

    def cabin(self, r, M, rng):
        """窗裡看得到的：深色艙壁、兩張椅子的頭枕、儀表螢幕的光。"""
        C.finish(sphere_shell("inner", .80, C.paint("lf_in", (.05, .055, .065), .7, scale=5), r, [((0, 1, -.02), .74)]), .001)
        self_ = r.children[-1]
        self_.location = (0, .02, -.70)
        for x, z, w, c in ((-.42, -.66, .26, (.25, .65, 1.)), (.42, -.66, .26, (.25, .9, .7)), (0, -.62, .30, (1., .62, .25)), (-.16, -1.02, .16, (.3, .7, 1.)), (.18, -1.04, .14, (1., .5, .2))):
            block((x, .12, z), (w, .03, w * .62), [M["dark"]], r, .008)
            block((x, .137, z), (w * .88, .006, w * .50), [glow("lf_scr%d" % rng.randrange(9999), c, 2.6)], r, .002)
        for s in (-1, 1):
            C.finish(block((s * .34, -.28, -.40), (.26, .12, .20), [M["blue"]], r, .05), .01)
        d = bpy.data.lights.new("cabin", "POINT")
        d.energy, d.color, d.shadow_soft_size = 34, (1, .84, .62), .1
        o = bpy.data.objects.new("cabin", d)
        bpy.context.scene.collection.objects.link(o)
        o.parent, o.location = r, (0, .30, -.35)

    def _top(self, M, rng):
        r = self.root
        z0 = 1.56
        C.finish(drum([(-.12, .46), (.20, .44)], 72, [M["white"]], empty("tr", r, (0, 0, z0), (0, 0, 1)), "trunk"), .02, None, 3)
        C.finish(drum([(.19, .41), (.25, .40), (.30, .30), (.315, .10)], 72, [M["ti"]], empty("hc", r, (0, 0, z0), (0, 0, 1)), "hatch"), .012, None, 3)
        hexbolts("hb", [((.365 * math.cos(TAU * k / 14), .365 * math.sin(TAU * k / 14), z0 + .25), (0, 0, 1), rng.random()) for k in range(14)], .014, .014, M["steel"], r)
        C.finish(Bathysphere._ring(empty("hw", r, (0, 0, z0 + .36), (0, 0, 1)), [(.012 * math.sin(TAU * k / 8), .13 + .012 * math.cos(TAU * k / 8)) for k in range(8)], M["yellow"], 40), .002, None, 1)
        for k in range(3):
            a = TAU * k / 3
            bar((0, 0, z0 + .36), (.13 * math.cos(a), .13 * math.sin(a), z0 + .36), .008, M["yellow"], r)
        bar((0, 0, z0 + .28), (0, 0, z0 + .38), .02, M["steel"], r)
        for s in (-1, 1):                                                              # 護欄：兩道彎管＋立柱
            for h, x1 in ((.52, 1.50), (.28, 1.56)):
                tube("rail", spline([(-x1, s * .52, z0 - .10), (-x1 + .10, s * .56, z0 + h * .8), (-x1 + .45, s * .58, z0 + h), (0, s * .58, z0 + h), (x1 - .45, s * .58, z0 + h), (x1 - .10, s * .56, z0 + h * .8), (x1, s * .52, z0 - .10)], 90), .020, M["white"], r, 14)
            for x in (-.95, -.32, .32, .95):
                bar((x, s * .58, z0 - .05), (x, s * .58, z0 + .52), .016, M["white"], r, 12)
                C.finish(drum([(-.02, .045), (.02, .040)], 24, [M["steel"]], empty("ft", r, (x, s * .58, z0 + .005), (0, 0, 1)), "foot"), .004, None, 1)
            tube("bow", spline([(s * 1.22, -.58, z0 + .49), (s * 1.30, -.3, z0 + .50), (s * 1.30, .3, z0 + .50), (s * 1.22, .58, z0 + .49)], 30), .018, M["white"], r, 12)
        for x in (-.72, .72):                                                          # 吊點
            C.finish(drum([(-.06, .10), (.06, .085)], 32, [M["ti"]], empty("lp", r, (x, 0, z0 + .03), (0, 0, 1)), "pad"), .010, None, 3)
            tube("eye", [(x + .075 * math.cos(a), 0, z0 + .13 + .075 * math.sin(a)) for a in np.linspace(-.5, math.pi + .5, 26)], .022, M["ti"], r, 14)
        for x, y, h, rr in ((-1.12, .2, .80, .012), (1.12, -.2, .62, .020)):
            tube("ant", [(x, y, z0 - .05 + h * q) for q in np.linspace(0, 1, 6)], rr, M["dark"], r)
        self.strobe = glow("lf_strobe", (1., .28, .06), 6.)
        C.finish(drum([(0, .040), (.09, .034)], 24, [self.strobe], empty("st", r, (1.12, -.2, z0 + .57), (0, 0, 1)), "strobe"), .01, None, 3)

    def update(self, t):
        r = self.root
        r.rotation_euler = (.030 * math.sin(t * .55), .035 * math.sin(t * .43 + 1), .09 * math.sin(t * .30))
        r.location = (0, 0, .10 * math.sin(t * .5))
        for p, sp in self.props:
            p.rotation_euler = (0, sp * (t + .4 * math.sin(t * .6 + sp)), 0)
        Alvin._move_arms(self, t, lambda s, ph: Vector((.62 + .22 * math.sin(ph * 1.2), 1.86 + .20 * math.sin(ph + .7), -.86 + .28 * math.sin(ph * 1.4 + 1.5))))


class ElsteadSphere:
    """威爾斯〈In the Abyss〉（1896）的鋼球。照原文：外徑約九呎的鋼球；上下兩扇很厚的圓玻璃窗、窗框旋得開；
    下面吊著一串大鉛錘，最上面那塊裝著捲繩筒和發條，一根鐵桿穿過鉛錘、往下凸出六呎。船和人都沒畫。"""
    L, R, deep = 7.6, 1.37, True
    mview = ((.84, 1.34, .02), (0, 0, -.115), 34)

    def __init__(self, parent=None, seed=31):
        rng = random.Random(seed)
        self.root = r = empty("elstead", parent)
        self.ball = b = empty("ball", r, (0, 0, .95))
        R = self.R
        M = sub_mats("es_")
        iron = cast_steel("es_iron", (.060, .068, .078), (.28, .29, .30), .50)
        lead = C.paint("es_lead", (.115, .12, .13), .62, .55, scale=3.2, grime=.45, micro=.4)
        hempm = S.Nodes("es_hemp")
        hc = hempm.noise(hempm.N.new("ShaderNodeTexCoord").outputs["Object"], 30, 5, .6)
        hempm.put(hempm.b.inputs["Base Color"], hempm.mix(hempm.ramp(hc, .3, .7), (.17, .105, .050), (.36, .25, .13)))
        hempm.b.inputs["Roughness"].default_value = .9
        hemp = hempm.m
        ax = [Vector((0, math.cos(e), math.sin(e))) for e in (.36, -.40)]                  # 上下兩扇窗

        def relief(V, A):
            """八片弧形鋼板＋上下極板：搭接的鋼帶凸起、板面微凹。"""
            P = V.reshape(-1, 3) / R
            lon, lat = np.arctan2(P[:, 0], P[:, 1]), np.arcsin(np.clip(P[:, 2], -1, 1))
            d1 = np.abs((lon + TAU / 16) % (TAU / 8) - TAU / 16) * np.cos(lat) * R
            band = np.maximum((1 - S.smooth(d1, .062, .072)) * (np.abs(lat) < 1.06), np.maximum(1 - S.smooth(np.abs(np.abs(lat) - 1.06) * R, .066, .076), 1 - S.smooth(np.abs(lat) * R, .072, .082)))
            return (.017 * band + .003 * S.fbm(P, 4.5, 41, 4) - .006 * (1 - band) * np.cos(lat) ** 2 * np.cos(lon * 8) ** 2).reshape(A.shape)
        sphere_shell("shell", R, iron, b, [(n, .30) for n in ax], relief, 320, 230)
        sp = []
        keep = lambda n: all(n.dot(a) < math.cos(.46 / R) for a in ax)
        for k in range(8):
            for la in np.linspace(-1.0, 1.0, 40):
                for s in (-1, 1):
                    lo = TAU * k / 8 + s * .038 / R / math.cos(la)
                    n = Vector((math.sin(lo) * math.cos(la), math.cos(lo) * math.cos(la), math.sin(la)))
                    if abs(la) > .07 and keep(n):
                        sp.append((n * (R + .013), n))
        for la, m in ((1.06, 48), (-1.06, 48), (0, 104)):
            for k in range(m):
                for s in (-1, 1):
                    a, l2 = TAU * (k + .25 * s) / m, la + s * .036 / R
                    n = Vector((math.sin(a) * math.cos(l2), math.cos(a) * math.cos(l2), math.sin(l2)))
                    if keep(n):
                        sp.append((n * (R + .013), n))
        C.rivets("rv", sp, .0165, iron, b, 10)
        for i, n in enumerate(ax):                                                     # 旋入式窗框：厚鋼座、黃銅螺紋圈、扳手孔、深玻璃
            q = empty("win", b, n * (R - .01), n)
            C.finish(Bathysphere._ring(q, [(-.12, .40), (.045, .375), (.075, .33), (.075, .20), (-.12, .20)], iron, 96), .014, None, 3)
            hexbolts("wb", [((.352 * math.cos(TAU * k / 16), .055, .352 * math.sin(TAU * k / 16)), (0, .9, 0), rng.random()) for k in range(16)], .017, .020, M["steel"], q)
            g = empty("screwring", q)
            C.finish(Bathysphere._ring(g, [(.05, .315), (.120, .310), (.135, .295), (.135, .215), (.05, .200)], M["brass"], 96), .006, None, 3)
            for k in range(8):                                                         # 扳手耳
                a = TAU * k / 8
                block((.285 * math.cos(a), .148, .285 * math.sin(a)), (.045, .030, .045), [M["brass"]], g, .008)
            for k in range(3):
                C.finish(Bathysphere._ring(g, [(.137 + .001 * k, .272 - .018 * k), (.142, .268 - .018 * k), (.137, .264 - .018 * k)], M["brass"], 72), .001, None, 1)
            w = empty("wz", q, (0, -.10, 0))
            w.scale = (2.62,) * 3
            Bathysphere._window(None, w, True)
            d = bpy.data.lights.new("cabin", "SPOT")
            d.energy, d.color, d.spot_size, d.spot_blend, d.shadow_soft_size = 170, (1, .80, .50), .9, .8, .06
            o = bpy.data.objects.new("cabin", d)
            bpy.context.scene.collection.objects.link(o)
            o.parent, o.location, o.rotation_euler = q, (0, .20, 0), (math.pi / 2, 0, 0)
            d = bpy.data.lights.new("glow", "POINT")                                      # 窗筒裡的燈光：從側面也看得到窗是亮的
            d.energy, d.color, d.shadow_soft_size = 7, (1, .70, .36), .05
            o = bpy.data.objects.new("glow", d)
            bpy.context.scene.collection.objects.link(o)
            o.parent, o.location = q, (0, .06, 0)
        # 頂部吊環、底部吊座和導繩眼
        for s, z in ((1, R), (-1, -R)):
            C.finish(drum([(-.05, .30), (.055, .26)], 64, [iron], empty("pad", b, (0, 0, z - s * .02), (0, 0, s)), "pad"), .016, None, 3)
            hexbolts("pb", [((.215 * math.cos(TAU * k / 10), .215 * math.sin(TAU * k / 10), z + s * .030), (0, 0, s), rng.random()) for k in range(10)], .020, .024, M["steel"], b)
            tube("eye", [(.105 * math.cos(a), 0, z + s * (.13 + .105 * math.sin(a))) for a in np.linspace(-.75, math.pi + .75, 34)], .034, M["steel"], b, 18)
        for k in range(4):                                                             # 吊索用的耳（下水時才掛）
            a = TAU * (k + .5) / 4
            n = Vector((math.cos(a) * math.cos(.62), math.sin(a) * math.cos(.62), math.sin(.62)))
            q = empty("lug", b, n * R, n)
            C.finish(drum([(-.03, .10), (.04, .09)], 32, [iron], q, "lp"), .008, None, 2)
            tube("ring", [(.060 * math.cos(u), .085 + .060 * math.sin(u), 0) for u in np.linspace(0, TAU, 30)], .016, M["steel"], q, 12)
        # 鉛錘串：捲繩筒＋發條的那塊在最上面，鐵桿穿過去
        self.wt = w = empty("weights", r, (0, 0, -1.70))
        for z, rr, h in ((0, .52, .26), (-.36, .60, .30), (-.76, .66, .34)):
            C.finish(Bathysphere._ring(empty("lead", w, (0, 0, z), (0, 0, 1)), [(-h / 2, rr * .96), (h * .3, rr), (h / 2, rr * .93), (h / 2, .06), (-h / 2, .06)], lead, 72), .030, None, 4)
            for k in range(3):
                a = TAU * k / 3 + z
                q = empty("staple", w, (rr * .70 * math.cos(a), rr * .70 * math.sin(a), z + h / 2))
                tube("st", [(.055 * math.cos(u) * -math.sin(a), .055 * math.cos(u) * math.cos(a), .075 * math.sin(u)) for u in np.linspace(0, math.pi, 18)], .014, M["steel"], q, 10)
                block((0, 0, .004), (.17, .17, .012), [M["steel"]], q, .004)
        C.finish(drum([(-2.85, .030), (.62, .030)], 24, [M["steel"]], empty("rod", w, (0, 0, 0), (0, 0, 1)), "rod"), .004, None, 1)      # 往下凸出六呎
        C.finish(drum([(-2.95, .012), (-2.80, .060), (-2.74, .060)], 24, [iron], empty("shoe", w, (0, 0, 0), (0, 0, 1)), "shoe"), .006, None, 2)
        for s in (-1, 1):                                                              # 筒架
            C.finish(S.mesh("cheek", [(s * (.33 + dx), y, z) for dx in (0, .035) for y, z in ((-.20, .12), (.20, .12), (.13, .52), (0, .60), (-.13, .52))],
                            [tuple(range(5)), tuple(reversed(range(5, 10)))] + [(i, 5 + i, 5 + (i + 1) % 5, (i + 1) % 5) for i in range(5)], iron, w, rest=False), .006)
        self.reel = q = empty("reel", w, (0, 0, .42), (1, 0, 0))
        C.finish(drum([(-.30, .10), (.30, .10)], 40, [M["brass"]], q, "core"), .004, None, 1)
        for s in (-1, 1):
            C.finish(drum([(s * .285 - .014, .205), (s * .285 + .014, .205)], 64, [M["brass"]], q, "flange"), .005, None, 2)
            hexbolts("rb", [((.165 * math.cos(TAU * k / 8), s * .300, .165 * math.sin(TAU * k / 8)), (0, s, 0), .1) for k in range(8)], .010, .010, M["steel"], q)
        for layer, rr in enumerate((.115, .137, .159)):                                # 一圈圈繞好的繩
            u = np.linspace(0, TAU * 15, 700)
            tube("coil", np.stack([rr * np.cos(u), (-.262 + .524 * u / u[-1]) * (1 if layer % 2 else -1), rr * np.sin(u)], 1), .0165, hemp, q, 8)
        # 發條：銅箱、玻璃蓋、齒輪、彈簧刀、碰桿
        cx = empty("clock", w, (.50, 0, .40), (1, 0, 0))
        C.finish(drum([(-.12, .19), (.06, .19)], 56, [M["brass"]], cx, "case"), .008, None, 3)
        C.finish(Bathysphere._ring(cx, [(.05, .20), (.085, .20), (.085, .165), (.05, .165)], M["steel"], 56), .004, None, 2)
        self.gears = []
        for gx, gz, gr, n in ((-.045, .03, .095, 26), (.080, -.045, .052, 14), (.055, .080, .040, 11)):
            g = empty("gear", cx, (gx, .072, gz))
            P = [(gr * (1.10 if (i % 4) in (1, 2) else .93) * math.cos(TAU * i / (4 * n)), gr * (1.10 if (i % 4) in (1, 2) else .93) * math.sin(TAU * i / (4 * n))) for i in range(4 * n)]
            m = len(P)
            S.mesh("gear", [(x, y, z) for y in (-.008, .008) for x, z in P], [tuple(range(m)), tuple(reversed(range(m, 2 * m)))] + [(i, m + i, m + (i + 1) % m, (i + 1) % m) for i in range(m)], M["brass"] if gr > .05 else M["steel"], g, rest=False)
            drum([(-.014, gr * .2), (.016, gr * .2)], 16, [M["dark"]], g, "arbor")
            for k in range(5):
                drum([(.0085, gr * .17), (.0095, gr * .17)], 16, [M["gap"]], g, "hole").location = (gr * .56 * math.cos(TAU * k / 5), 0, gr * .56 * math.sin(TAU * k / 5))
            self.gears.append((g, .095 / gr * (1 if gr > .09 else -1)))
        bar((.30, .10, .55), (.10, .10, .74), .014, M["steel"], w)
        S.foil("knife", [((.12, .06, .72), (.12, .14, .72), .010), ((-.02, .07, .80), (-.02, .12, .80), .006)], M["steel"], w, 14, 3)
        # 繩：從捲筒到球底
        self.n = 90
        self.rope_o, self.rope = rope("cord", np.stack([np.zeros(self.n), np.zeros(self.n), np.linspace(-1.2, -.6, self.n)], 1), .024, hemp, r, strands=3, lay=.11)
        # 氣泡：從球的縫往上冒，越往上越大、左右晃
        g = np.random.default_rng(seed)
        self.bn, self.bp, self.ba, self.br = 170, g.uniform(0, 1, 170), g.uniform(0, TAU, 170), g.lognormal(-.35, .75, 170)
        u, v = np.meshgrid(np.linspace(0, math.pi, 9), np.linspace(0, TAU, 14, endpoint=False), indexing="ij")
        self.bs = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
        F = [(i * 14 + j, i * 14 + (j + 1) % 14, (i + 1) * 14 + (j + 1) % 14, (i + 1) * 14 + j) for i in range(8) for j in range(14)]
        bub = S.bubble_mat("es_bubble")
        self.bub = S.mesh("bubbles", self._bub(0.), [tuple(i * len(self.bs) + j for j in f) for i in range(self.bn) for f in F], bub, r, rest=False)
        self.sw = [C.Follow(lambda t: .105 * math.sin(t * .75) + .030 * math.sin(t * 1.6 + 1), hz=.45, damp=.25, warm=8, step=1 / 60),
                   C.Follow(lambda t: .090 * math.sin(t * .62 + 2) + .028 * math.sin(t * 1.5), hz=.45, damp=.25, warm=8, step=1 / 60)]
        self.update(0)

    def _bub(self, t):
        age = (self.bp + t / 2.4) % 1
        la = -.5 + 1.75 * S.smooth(age, 0, .62)                                         # 先貼著球面往上滑，到頂再離開
        x0 = (self.R + .03) * np.cos(la) * np.array([np.cos(self.ba), np.sin(self.ba)])
        z = .95 + (self.R + .03) * np.sin(la) + 1.9 * S.smooth(age, .45, 1.) * age
        w = .055 * age ** .5 * np.stack([np.sin(t * 6 + self.ba * 9 + z * 5), np.cos(t * 5 + self.ba * 7 + z * 4)])
        rr = .021 * self.br * (.55 + .8 * age) * S.smooth(age, 0, .06) * (1 - S.smooth(age, .86, 1.))
        sq = np.array([1.15, 1.15, .78])
        return (np.stack([*(x0 + w), z], -1)[:, None] + self.bs[None] * sq * rr[:, None, None]).reshape(-1, 3)

    def update(self, t):
        a, b = self.sw[0](t), self.sw[1](t)
        self.ball.rotation_euler = (a * 1.3, b * 1.3, .16 * math.sin(t * .28))
        self.ball.location = (b * .9, -a * .9, .95 + .05 * math.sin(t * .9))
        a2, b2 = self.sw[0](t - 1.1), self.sw[1](t - 1.1)                                # 鉛錘比球晚一拍
        self.wt.rotation_euler = (-a2 * .9, -b2 * .9, .20 * math.sin(t * .5 - .7))
        pay = .55 - .55 * math.cos(t * .85)                                            # 放繩、再收回：筒轉幾圈＝繩長 ÷ 半徑，齒輪跟著走
        self.wt.location = (b2 * -.55, a2 * .55, -1.62 - pay)
        self.reel.matrix_basis = Matrix.Translation((0, 0, .42)) @ Vector((1, 0, 0)).to_track_quat("Y", "Z").to_matrix().to_4x4() @ Matrix.Rotation(-pay / .165, 4, "Y")
        for g, k in self.gears:
            g.rotation_euler = (0, k * pay * 3.2, 0)
        E_ = lambda o, p: o.location + o.rotation_euler.to_matrix() @ Vector(p)
        p0, p1 = E_(self.wt, (0, -.165, .44)), E_(self.ball, (0, 0, -self.R - .22))
        u = np.linspace(0, 1, self.n)[:, None]
        P = np.array(p0) * (1 - u) + np.array(p1) * u
        P[:, 0] += (.020 * np.sin(math.pi * u[:, 0]) * math.sin(t * 2.1))
        P[:, 1] += (.016 * np.sin(math.pi * u[:, 0]) * math.sin(t * 1.7 + 1))
        self.rope(P)
        self.bub.data.vertices.foreach_set("co", self._bub(t).astype("f").ravel())
        self.bub.data.update()


def plate_metal(name, col, tint):
    """疊板鋼殼：每塊板自己的深淺（頂點屬性 tone）、板邊積垢（edge）、往下流的鏽、磨亮的邊。"""
    k = S.Nodes(name)
    p = k.rest()
    A = {}
    for n in ("tone", "edge"):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = n
        A[n] = a.outputs["Fac"]
    big, run, fine = k.noise(p, .16, 7, .62), k.noise(k.rest((1, 1, .14)), 1.1, 9, .7), k.noise(p, 2.8, 7, .68)
    c = k.mix(A["tone"], col, tint)
    c = k.mix(k.ramp(big, .36, .68, 0, .55), c, tuple(x * .45 for x in col))
    c = k.mix(k.math("MULTIPLY", k.ramp(run, .54, .78, 0, .7), k.ramp(A["edge"], 0, 1, .55, 1.)), c, (.150, .062, .026))
    c = k.mix(k.math("MULTIPLY", A["edge"], .72), c, (.012, .012, .013))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Metallic"].default_value = .72
    k.put(k.b.inputs["Roughness"], k.math("ADD", k.ramp(fine, .3, .7, .30, .56), k.math("MULTIPLY", A["edge"], .2)))
    k.put(k.b.inputs["Normal"], k.bump(fine, .16, .03, k.bump(run, .12, .05)))
    return k.m


class Nautilus:
    """鸚鵡螺號，照凡爾納 1870 年原著的規格：70 公尺長、最寬 8 公尺，兩端圓錐的長筒；疊板像大型爬蟲的鱗片；鋼撞角；
    平台前面的駕駛艙有透鏡形玻璃窗、後面是探照燈艙；中段兩側斜板控制升降；四葉螺旋槳直徑 6 公尺；兩側大廳有大玻璃窗。頭朝 +Y。"""
    L, deep = 70., True
    mview, dt = ((.52, -.72, .16), (0, -.10, 0), 42), 1.1

    def __init__(self, parent=None, seed=41):
        rng = np.random.default_rng(seed)
        self.root = r = empty("nautilus", parent)
        M = self.M = sub_mats("na_")
        skin = plate_metal("na_plate", (.135, .125, .108), (.265, .225, .165))
        iron = C.paint("na_iron", (.105, .098, .088), .42, .75, scale=1.1, grime=.45)
        brass = C.paint("na_brass", (.62, .40, .15), .28, 1, scale=.45, grime=.35)
        H = 33.
        rad = S.curve([-H, -30, -24, -15, -4, 8, 18, 25, 30, H], [.62, 1.35, 2.65, 3.65, 4.0, 4.0, 3.55, 2.55, 1.30, .42])
        row, nc = .92, 44                                                               # 疊板：每排 0.92 公尺、一圈 44 塊，隔排錯半塊

        def cells(y, a):
            u = (y + H) / row
            i = np.floor(u)
            v = a / TAU * nc + .5 * (i % 2)
            return i, u - i, np.floor(v), v - np.floor(v)
        ys = np.concatenate([np.linspace(i * row, (i + 1) * row - .02, 7) - H for i in range(int(2 * H / row))])
        win = [(s, 6.5 + 4.6 * k) for s in (0, math.pi) for k in (-1, 0, 1)]              # 大廳的窗（左右各 3 扇，長橢圓）
        dwin = lambda y, a: np.min([np.hypot((y - wy) / 1.62, (((a - wa + math.pi) % TAU) - math.pi) * 4. / 1.02) for wa, wy in win], 0)

        def relief(V, A):
            i, fu, j, fv = cells(V[..., 1], A)
            e = np.minimum(fv, 1 - fv)                                                    # 板面是平的，只有最靠邊一格壓下去；鼓起來會像磚牆（評審 12-25）
            w = .55 + .45 * S.smooth(e, .02, .11)
            h = .10 * np.clip(fu, 0, 1) * w * np.clip(rad(V[..., 1]) / 2.4, .25, 1)       # 往船頭漸高，邊緣一道薄階梯壓在下一片上
            d = dwin(V[..., 1], A)
            return h * S.smooth(d, 1.12, 1.35)
        hull = S.loft("hull", ys, lambda Y, A: (rad(Y) * np.cos(A), rad(Y) * np.sin(A)), skin, r, nc * 8, relief)
        hull.data.set_sharp_from_angle(angle=math.radians(24))                          # 階梯邊要利；全部平滑會糊成枕頭
        V = S.SpermWhale._co(hull)
        a0 = np.tile(np.linspace(0, TAU, nc * 8, endpoint=False), len(ys))
        y0 = np.repeat(ys, nc * 8)
        i, fu, j, fv = cells(y0, a0)
        hsh = np.abs(np.sin(i * 127.1 + (j % nc) * 311.7) * 43758.5453) % 1
        S.paint_attr(hull, "tone", hsh ** 1.6)
        S.paint_attr(hull, "edge", np.maximum(1 - S.smooth(fu, .0, .16), 1 - S.smooth(np.minimum(fv, 1 - fv), .0, .07)))
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(hull.data)
        dd = dwin(y0, a0)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(dd[v.index] < .93 for v in f.verts)], context="FACES")
        bm.to_mesh(hull.data)
        bm.free()
        # 縱向加強肋（四條）＋肋上的鉚釘、環箍
        sp = []
        for a in (math.radians(62), math.radians(118), math.radians(-52), math.radians(-128)):
            yy = np.linspace(-29.5, 29.5, 160)
            P = np.stack([(rad(yy) + .10) * math.cos(a), yy, (rad(yy) + .10) * math.sin(a)], 1)
            tube("rib", P, .17, iron, r, 12)
            n = Vector((math.cos(a), 0, math.sin(a)))
            for y in np.arange(-29, 29.1, .62):
                sp.append((Vector((0, y, 0)) + n * (float(rad(y)) + .255), n))
        for y in (-27.5, -19., 19.5, 26.5):
            q = float(rad(y)) + .06
            C.finish(Bathysphere._ring(r, [(y - .30, q + .02), (y - .26, q + .12), (y + .26, q + .12), (y + .30, q + .02), (y + .3, q - .2), (y - .3, q - .2)], iron, 128), .03, None, 2)
            for k in range(72):
                a = TAU * k / 72
                sp += [((math.cos(a) * (q + .115), y + s * .17, math.sin(a) * (q + .115)), (math.cos(a), 0, math.sin(a))) for s in (-1, 1)]
        C.rivets("rv", sp, .058, brass, r, 8)
        self._windows(win, rad, M, brass, iron)
        # 撞角：三稜鋼錐
        spur = S.loft("ram", np.linspace(31.2, 37., 90), lambda Y, A: (lambda q: (q * np.cos(A) * (1 + .16 * np.cos(3 * A + math.pi / 2)), q * np.sin(A) * (1 + .16 * np.cos(3 * A + math.pi / 2))))(.98 * (1 - np.clip((Y - 31.2) / 5.82, 0, 1)) ** .82 + .012), C.paint("na_steel", (.36, .355, .34), .34, 1, scale=.22, grime=.35, micro=.05), r, 96)
        C.finish(Bathysphere._ring(r, [(30.9, 1.18), (31.1, 1.28), (31.7, 1.10), (31.8, .80), (30.9, .80)], brass, 96), .04, None, 3)
        hexbolts("rb", [((1.17 * math.cos(TAU * k / 16), 31.42, 1.17 * math.sin(TAU * k / 16)), (math.cos(TAU * k / 16), .5, math.sin(TAU * k / 16)), .2) for k in range(16)], .075, .08, iron, r)
        self._top(M, brass, iron, rad)
        self._fins(M, brass, iron, skin, rad)
        # 尾流：四片葉尖各拖一條螺旋氣泡，往後散開、變淡
        g = np.random.default_rng(7)
        self.wn = 3200
        self.wa, self.wk, self.wd, self.wr = g.uniform(0, 1, self.wn) ** .8, np.arange(self.wn) % 4, g.normal(size=(self.wn, 3)), g.lognormal(0, .65, self.wn)
        u, v = np.meshgrid(np.linspace(0, math.pi, 6), np.linspace(0, TAU, 8, endpoint=False), indexing="ij")
        self.ws = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
        F = [(i * 8 + j, i * 8 + (j + 1) % 8, (i + 1) * 8 + (j + 1) % 8, (i + 1) * 8 + j) for i in range(5) for j in range(8)]
        wm = S.bubble_mat("na_wake", rim=.6)
        self.wake = S.mesh("wake", self._wake(0.), [tuple(i * 48 + j for j in f) for i in range(self.wn) for f in F], wm, r, rest=False)
        self.update(0)

    @staticmethod
    def spin(t):
        """螺旋槳角度：轉速慢慢變（角度是轉速的積分）。"""
        return 3.6 * (t + .8 * np.sin(t * .55))

    def _wake(self, t):
        T = 3.6
        fr = (self.wa + t / T) % 1                                                     # 每顆自己的年齡，循環不會跳
        age = fr * T
        an = TAU * self.wk / 4 + self.spin(t - age) * 1. + .10 + self.wd[:, 1] * .035 * age
        R = 2.95 * (1 - .22 * S.smooth(age, 0, .8) + .10 * age) + self.wd[:, 0] * (.03 + .10 * age ** 1.5)
        y = -34.4 - 5.2 * age - .25 * self.wd[:, 1] * age ** 1.2
        P = np.stack([R * np.cos(an), y, -R * np.sin(an) + .10 * age ** 1.5 + self.wd[:, 2] * .10 * age ** 1.5], -1)
        rr = .030 * self.wr * S.smooth(fr, 0, .03) * (1 - S.smooth(fr, .45, 1.)) * (.7 + .25 * age)
        return (P[:, None] + self.ws[None] * rr[:, None, None]).reshape(-1, 3)

    def _windows(self, win, rad, M, brass, iron):
        """大廳玻璃窗：橢圓銅框、十字窗櫺、窗裡暖光的書房（真的有深度：地板、書架、吊燈）。"""
        r = self.root
        g = bpy.data.materials.new("na_glass")
        g.use_nodes = True
        b = next(n for n in g.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        for k_, v_ in (("Base Color", (.62, .80, .78, 1)), ("Roughness", .03), ("Alpha", .05), ("Coat Weight", .6), ("Specular IOR Level", 1.)):
            b.inputs[k_].default_value = v_
        g.surface_render_method = "BLENDED"
        wood, red, gold = C.paint("na_wood", (.17, .070, .028), .42, coat=.3, scale=1.4), C.paint("na_red", (.150, .014, .016), .85, scale=2), glow("na_lamp", (1., .66, .30), 9.)
        for s in (-1, 1):                                                               # 房間：一側一間
            for c, d, m in (((s * 1.9, 6.5, -1.55), (3.0, 15.6, .10), red), ((s * .45, 6.5, .1), (.12, 15.6, 3.3), wood), ((s * 1.9, 6.5, 1.72), (3.0, 15.6, .10), wood)):
                block(c, d, [m], r, .02)
            rr = random.Random(5)
            for sh in range(4):                                                         # 書架和一排排的書
                block((s * .70, 6.5, -1.30 + .74 * sh), (.42, 15.2, .05), [wood], r, .01)
                y = -.9
                V, F, Mi = [], [], []
                while y < 13.9:
                    w, h, dp = rr.uniform(.07, .16), rr.uniform(.40, .62), rr.uniform(.22, .32)
                    i0 = len(V)
                    V += [(s * (.60 + dx * dp), y + dy * w, -1.27 + .74 * sh + dz * h) for dx in (0, 1) for dy in (0, 1) for dz in (0, 1)]
                    F += [tuple(i0 + q for q in f) for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))]
                    Mi += [rr.randrange(4)] * 6
                    y += w + .008
                o = S.mesh("books", V, F, C.paint("na_b0", (.20, .035, .030), .6), r, rest=False)
                for c in ((.035, .085, .060), (.045, .060, .130), (.230, .150, .060)):
                    o.data.materials.append(C.paint("na_b", c, .6))
                o.data.polygons.foreach_set("material_index", Mi)
                o.data.polygons.foreach_set("use_smooth", [False] * len(F))
            for y in (1.9, 6.5, 11.1):
                q = empty("lampe", r, (s * 1.9, y, 1.15), (0, 0, 1))
                C.finish(drum([(0, .05), (.5, .03)], 16, [brass], q, "rod"), .004, None, 1)
                C.finish(drum([(-.30, .10), (-.18, .26), (0, .20), (.04, .06)], 32, [gold], q, "globe"), .03, None, 3)
                d = bpy.data.lights.new("salon", "POINT")
                d.energy, d.color, d.shadow_soft_size = 330, (1, .60, .26), .3
                o = bpy.data.objects.new("salon", d)
                bpy.context.scene.collection.objects.link(o)
                o.parent, o.location = r, (s * 2.35, y, .55)
        for wa, wy in win:
            s = math.cos(wa)
            sf = lambda u, k, off=0.: ((lambda y, z: (s * (math.sqrt(max(.01, float(rad(y)) ** 2 - z * z)) + off), y, z))(wy + 1.62 * k * math.cos(u), 1.02 * k * math.sin(u)))
            U = np.linspace(0, TAU, 97)
            tube("frame", [sf(u, 1.03, .06) for u in U], .15, brass, r, 14)
            tube("frame2", [sf(u, .90, .00) for u in U], .070, iron, r, 10)
            tube("frame3", [sf(u, 1.20, .035) for u in U], .055, iron, r, 10)
            hexbolts("fb", [(sf(TAU * k / 26, 1.115, .085), (s, 0, .25 * math.sin(TAU * k / 26)), .3 * k) for k in range(26)], .062, .07, brass, r)
            for q in (-.5, 0, .5):                                                       # 窗櫺
                h = math.sqrt(1 - q * q)
                tube("mull", [(lambda y, z: (s * (math.sqrt(float(rad(y)) ** 2 - z * z) + .01), y, z))(wy + 1.46 * q, .92 * h * v) for v in np.linspace(-1, 1, 16)], .042, brass, r, 10)
            tube("mull", [(lambda y: (s * (float(rad(y)) + .01), y, 0))(wy + 1.46 * v) for v in np.linspace(-1, 1, 20)], .042, brass, r, 10)
            K = np.linspace(.02, .92, 8)
            Vg = [sf(u, k, -.03) for k in K for u in U[:-1]]
            S.mesh("pane", Vg, [(i * 96 + j, i * 96 + (j + 1) % 96, (i + 1) * 96 + (j + 1) % 96, (i + 1) * 96 + j) for i in range(7) for j in range(96)], g, r, rest=False)

    def _top(self, M, brass, iron, rad):
        """平台：木甲板、欄杆、艙口、小艇；前面駕駛艙（透鏡窗）、後面探照燈艙。"""
        r = self.root
        wood = Bathysphere._wood()
        z0 = 4.42
        w = S.curve([-9.6, -7., 9., 12.4], [.9, 1.75, 1.75, 1.0])
        o = S.loft("plinth", np.linspace(-9.8, 12.6, 160), lambda Y, A: (lambda x, z: (x, z + 3.85))(*S.superellipse(A, w(Y) * np.sqrt(np.clip((12.62 - Y) / .5, .02, 1) * np.clip((Y + 9.82) / .5, .02, 1)), .55 + 0 * Y, .9 + 0 * Y, 4.5)), iron, r, 96)
        for k in range(13):                                                             # 甲板條
            x = -1.32 + .22 * k
            block((x, 1.6, z0), (.195, 15.8, .05), [wood], r, .012)
        for s in (-1, 1):
            Y = np.arange(-6.2, 9.5, 1.3)
            for y in Y:
                bar((s * 1.55, y, z0 - .1), (s * 1.62, y, z0 + 1.02), .032, brass, r, 12)
                C.finish(drum([(1.00, .065), (1.10, .05)], 20, [brass], empty("kn", r, (s * 1.62, y, z0), (0, 0, 1)), "knob"), .02, None, 3)
            for h in (.98, .55):
                tube("rail", [(s * (1.55 + .068 * h), y, z0 + h) for y in np.linspace(Y[0], Y[-1], 60)], .026, brass, r, 10)
        C.finish(drum([(-.1, .62), (.22, .60), (.30, .50)], 56, [brass], empty("ht", r, (0, 2.4, z0), (0, 0, 1)), "hatch"), .03, None, 3)
        hexbolts("hb", [((.52 * math.cos(TAU * k / 12), 2.4 + .52 * math.sin(TAU * k / 12), z0 + .24), (0, 0, 1), .2) for k in range(12)], .035, .04, iron, r)
        # 小艇：半埋在平台後段
        S.loft("dinghy", np.linspace(-5.2, -.6, 70), lambda Y, A: (lambda q: (q * .78 * np.cos(A), q * .42 * np.sin(A) + z0 + .10))(np.sqrt(np.clip(1 - ((Y + 2.9) / 2.32) ** 2, .001, 1)) ** .8), wood, r, 64)
        for y in (-4.3, -2.9, -1.5):
            q = math.sqrt(1 - ((y + 2.9) / 2.32) ** 2) ** .8
            tube("strap", [(q * .80 * math.cos(a), y, q * .445 * math.sin(a) + z0 + .10) for a in np.linspace(-.1, math.pi + .1, 30)], .030, brass, r, 10)
        # 駕駛艙和探照燈艙：同一種做法，前者四扇透鏡窗、後者一盞大燈
        lens = C.paint("na_lens", (.020, .035, .038), .04, coat=1)
        for y, h, kind in ((14.4, 1.75, "pilot"), (-13.2, 1.35, "lamp")):
            zb = float(rad(y)) - .35
            o = S.loft(kind, np.linspace(-.4, h, 60), lambda Y, A: (lambda q: (1.25 * q * np.cos(A), 1.75 * q * np.sin(A)))((1 - np.clip(Y / (h + .02), 0, .9999) ** 2.6) ** (1 / 2.6)), iron, None, 96)
            o.parent, o.location, o.rotation_euler = r, (0, y, zb), (math.pi / 2, 0, 0)
            for k in range(6):
                a = math.pi / 2 + (k - 2.5) * .42
                tube("rib", [(1.27 * q_ * math.cos(a) * 1.0, y + 1.77 * q_ * math.sin(a) * (1 if kind == "pilot" else -1), zb + yy) for yy in np.linspace(-.1, h * .96, 30) for q_ in ((1 - (max(yy, 0) / (h + .02)) ** 2.6) ** (1 / 2.6),)], .045, brass, r, 8)
            d = 1 if kind == "pilot" else -1
            if kind == "pilot":
                for a in (-1.02, -.35, .35, 1.02):
                    p = Vector((1.24 * math.sin(a), y + 1.70 * math.cos(a), zb + h * .46))
                    q = empty("lens", r, p, (math.sin(a) * 1.4, math.cos(a), .12))
                    C.finish(Bathysphere._ring(q, [(-.10, .40), (.10, .39), (.14, .34), (.10, .27), (-.10, .27)], brass, 56), .012, None, 3)
                    drum([(.02, .28), (.10, .22), (.14, .12), (.155, .01)], 48, [lens], q, "bull").data.polygons.foreach_set("use_smooth", [True] * (48 * 3 + 2))
                    hexbolts("lb", [((.335 * math.cos(TAU * k / 10), .12, .335 * math.sin(TAU * k / 10)), (0, 1, 0), .2) for k in range(10)], .022, .025, iron, q)
            if kind == "lamp":                                                           # 原著：平台後面那個艙裡是照路的探照燈，朝前
                self.search = empty("sweep", r, (0, y + .95, zb + h + .42))
                self._lamp(self.search, (0, 0, 0), (0, 1, -.03), brass, 1.55, True)

    def _lamp(self, r, p, aim, brass, k, beam):
        q = empty("search", r, p, aim)
        C.finish(drum([(-.55 * k, .16 * k), (-.40 * k, .40 * k), (.25 * k, .50 * k)], 56, [brass], q, "can"), .03 * k, None, 3)
        C.finish(Bathysphere._ring(q, [(.18 * k, .56 * k), (.36 * k, .56 * k), (.36 * k, .45 * k), (.18 * k, .45 * k)], brass, 56), .02 * k, None, 2)
        drum([(.27 * k, .45 * k), (.30 * k, .42 * k), (.345 * k, .20 * k), (.355 * k, .01 * k)], 48, [glow("na_beam", (1., .90, .66), 14.)], q, "glass").data.polygons.foreach_set("use_smooth", [True] * (48 * 3 + 2))
        for s in (-1, 1):
            bar((0, .34 * k, s * .46 * k), (0, .34 * k, -s * .46 * k), .02 * k, brass, q)
            bar((s * .46 * k, .36 * k, 0), (-s * .46 * k, .36 * k, 0), .02 * k, brass, q)
        if beam:
            d = bpy.data.lights.new("search", "SPOT")
            d.energy, d.color, d.spot_size, d.spot_blend, d.shadow_soft_size = 26000, (1, .90, .70), .55, .7, .4
            o = bpy.data.objects.new("search", d)
            bpy.context.scene.collection.objects.link(o)
            o.parent, o.location, o.rotation_euler = q, (0, .5 * k, 0), (math.pi / 2, 0, 0)
            m = S.Nodes("na_shaft")                                                      # 看得見的光束：水裡的微粒被照亮，越遠越淡、邊緣柔
            y = m.N.new("ShaderNodeSeparateXYZ")
            m.L.new(m.rest(), y.inputs[0])
            f = m.N.new("ShaderNodeLayerWeight")
            f.inputs["Blend"].default_value = .5
            al = m.math("MULTIPLY", m.math("POWER", m.ramp(y.outputs[1], .5, 25., .42, 0.), 2.), m.math("POWER", m.math("SUBTRACT", 1., f.outputs["Facing"]), 2.2))
            m.put(m.b.inputs["Alpha"], al)
            m.put(m.b.inputs["Base Color"], (0., 0., 0.))
            m.put(m.b.inputs["Emission Color"], (1., .90, .66))
            m.b.inputs["Emission Strength"].default_value, m.b.inputs["Specular IOR Level"].default_value = 1.6, 0.
            tr, em, ad = m.N.new("ShaderNodeBsdfTransparent"), m.N.new("ShaderNodeEmission"), m.N.new("ShaderNodeAddShader")
            em.inputs[0].default_value = (1., .90, .66, 1)                               # 只加光、不遮後面的東西；也不吃距離霧，不然岩壁上會有一塊暗影
            m.put(em.inputs[1], m.math("MULTIPLY", al, 1.1))
            m.L.new(tr.outputs[0], ad.inputs[0])
            m.L.new(em.outputs[0], ad.inputs[1])
            m.L.new(ad.outputs[0], next(n for n in m.N if n.type == "OUTPUT_MATERIAL").inputs["Surface"])
            m.m["sea"] = 1
            m.m.surface_render_method = "BLENDED"
            yy, aa = np.linspace(.5, 26, 40), np.linspace(0, TAU, 64, endpoint=False)
            V = [(math.cos(a_) * (.40 * k + .20 * y_), y_, math.sin(a_) * (.40 * k + .20 * y_)) for y_ in yy for a_ in aa]
            c_ = S.mesh("shaft", V, [(i * 64 + j, i * 64 + (j + 1) % 64, (i + 1) * 64 + (j + 1) % 64, (i + 1) * 64 + j) for i in range(39) for j in range(64)], m.m, q)
            c_.visible_shadow = False

    def _fins(self, M, brass, iron, skin, rad):
        """斜板（中段升降翼）、十字尾翼、舵、四葉槳。"""
        r = self.root
        for nm in ("tone", "edge"):
            pass
        self.planes = []
        for s in (-1, 1):
            e = empty("plane", r, (s * 3.75, -2.6, -.9))
            S.foil("wing", [((0, 2.3, 0), (0, -2.3, 0), .42), ((s * 1.6, 2.1, 0), (s * 1.6, -2.4, 0), .34), ((s * 3.3, 1.3, 0), (s * 3.3, -2.5, 0), .22), ((s * 4.1, .2, 0), (s * 4.1, -2.3, 0), .08)], iron, e, 56, 10)
            for x in (.9, 1.9, 2.9):
                for f in (-1, 1):
                    C.rivets("wr", [((s * x, y, f * (.36 - .075 * x) * (1 - ((y + .2) / 2.6) ** 2) ** .5 * .55), (0, 0, f)) for y in np.arange(-1.7, 1.6, .36)], .05, brass, e, 8)
            C.finish(drum([(-.5, .62), (.35, .56), (.6, .36)], 48, [brass], empty("hub", e, (0, 0, 0), (s, 0, 0)), "hub"), .05, None, 3)
            hexbolts("hb", [((s * .36, .45 * math.cos(TAU * k / 10), .45 * math.sin(TAU * k / 10)), (s, 0, 0), .2) for k in range(10)], .055, .06, iron, e)
            self.planes.append((s, e))
        for a in (0, math.pi / 2, math.pi, -math.pi / 2):                              # 尾翼四片，外緣連一圈導槳環
            c, s_ = math.cos(a), math.sin(a)
            S.foil("tail", [((c * .9, -22.5, s_ * .9), (c * .9, -30.6, s_ * .9), .40), ((c * 2.6, -25.4, s_ * 2.6), (c * 2.6, -31.0, s_ * 2.6), .30), ((c * 3.6, -28.2, s_ * 3.6), (c * 3.6, -31.2, s_ * 3.6), .16)], iron, r, 48, 12)
        C.finish(Bathysphere._ring(r, [(-31.3, 3.62), (-29.9, 3.74), (-28.6, 3.70), (-28.4, 3.60), (-29.9, 3.56), (-31.2, 3.54)], brass, 144), .03, None, 2)
        self.rud = e = empty("rudder", r, (0, -31.3, 0))
        for f in (-1, 1):
            S.foil("rud", [((0, .1, f * .95), (0, -1.5, f * .95), .22), ((0, .1, f * 2.2), (0, -1.9, f * 2.2), .20), ((0, .1, f * 3.4), (0, -1.5, f * 3.4), .12)], iron, e, 40, 8)
        self.prop = p = empty("prop", r, (0, -34.1, 0))
        C.finish(drum([(-1.1, .06), (-.75, .42), (.55, .60), (.95, .60)], 56, [brass], p, "boss"), .06, None, 3)
        bar((0, -33.6, 0), (0, -31.8, 0), .42, iron, r, 32)
        for k in range(4):                                                              # 直徑 6 公尺、螺距 7.5 公尺：葉片角＝atan(螺距／圓周)
            a, st = TAU * k / 4, []
            for q, ch, th in ((.42, 1.00, .26), (.95, 1.75, .20), (1.7, 2.20, .15), (2.4, 2.05, .10), (2.85, 1.20, .06), (3.0, .30, .02)):
                pit, sk = math.atan(7.5 / (TAU * q)), .10 * q
                R, T = Vector((math.cos(a + sk), 0, math.sin(a + sk))), Vector((-math.sin(a + sk), 0, math.cos(a + sk)))
                d = (T * math.cos(pit) + Vector((0, 1, 0)) * math.sin(pit)) * ch / 2
                st.append((tuple(R * q + d), tuple(R * q - d), th))
            S.foil("blade", st, brass, p, 40, 9)

    def update(self, t):
        r = self.root
        w, tn = TAU / 11, .10 * math.sin(t * .33)                                       # 11 秒一次下潛再拉平：斜板先翻、船頭晚一點壓下去、深度最後才變
        r.rotation_euler = (-.06 + .17 * math.sin(w * t + .2), .10 * math.sin(t * .33 + .5), tn)
        r.location = (0, 0, -7. * .17 / w * math.cos(w * t + .2))                         # 深度＝速度 × 俯仰角的積分
        self.search.rotation_euler = (-.10 + .12 * math.sin(t * .7), 0, .75 * math.sin(t * .62 + .6))
        self.prop.rotation_euler = (0, float(self.spin(t)), 0)
        self.wake.data.vertices.foreach_set("co", self._wake(t).astype("f").ravel())
        self.wake.data.update()
        for s, e in self.planes:                                                        # 斜板先動、船身晚一點跟上
            e.rotation_euler = (-.10 + .58 * math.sin(w * t + 1.15), 0, 0)
        self.rud.rotation_euler = (0, 0, .32 * math.sin(t * .33 + 1.1))


def smooth0(z, d):
    return np.clip(z / d, 0, 1) ** 2 * (3 - 2 * np.clip(z / d, 0, 1))


def bm_fix(o):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()


VIEWS = {"Nautilus": [((.72, .82, .14), (0, .045, .0), 38), ((.155, .42, .085), (0, .17, .035), 36), ((.52, -.86, .17), (0, -.04, 0), 38), ((.155, .155, .03), (.03, .075, .005), 34)],
         "LimitingFactor": [((.55, 1.18, .12), (0, 0, .035), 38), ((.20, .72, -.10), (0, .1, -.13), 40), ((-.95, -.78, .42), (0, 0, .035), 38), ((.72, .40, .06), (.33, .02, .01), 46)],
         "ElsteadSphere": [((.70, 1.14, .08), (0, 0, -.06), 34), ((.14, .50, .12), (0, .1, .125), 40), ((.82, -.76, .26), (0, 0, -.03), 34), ((.19, .22, -.12), (.01, 0, -.185), 40)],
         "Trieste": [((.78, .86, .02), (0, .0, -.045), 38), ((.20, .30, -.17), (0, .03, -.125), 40), ((.62, -.80, .24), (0, -.03, -.01), 38), ((.17, .235, .155), (.0, .03, .105), 38)],
         "Alvin": [((.98, 1.00, .20), (0, .06, -.02), 40), ((.42, .92, .02), (0, .24, -.05), 40), ((.92, -1.0, .36), (0, -.02, 0), 40), ((.24, .56, -.06), (.02, .24, -.09), 40)],
         "Bathysphere": [((1.05, 1.35, .22), (0, 0, .03), 38), ((.38, .92, .16), (0, .1, .035), 42), ((1.30, -.62, .22), (0, 0, .02), 40), ((.50, .56, .66), (.02, 0, .36), 42)]}


def _demo(which, out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    a = globals()[which]()
    k = a.L
    if getattr(a, "deep", False):
        S.deep_light(k)
        S.area((k * .30, k * 1.05, -k * .22), (0, k * .15, -k * .08), k * .22, 9 * k * k, (.90, .96, 1), "DISK")      # 艇首下方的補光：窗和機械手不能是一片黑
    else:
        S.snow(1500, np.array([4, 4, 3]) * k / 2.4, r=.0007 * k)
        S.ocean((.005, .028, .052), 26 * k)
        S.caustic_sun(1.6, (.30, .42, 0))
        S.area((k * 1.0, k * 1.1, k * .8), (0, 0, 0), k * .8, 42 * k * k, (.85, .94, 1))
        S.area((-k * 1.1, -k * .3, k * .5), (0, 0, 0), k * .6, 30 * k * k, (.28, .60, 1))
        S.area((k * .9, -k * 1.1, k * .3), (0, 0, 0), k * .7, 16 * k * k, (.60, .82, 1))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.clip_start = .03
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 32 if mode == "still" else 16
    sc.eevee.use_raytracing = True
    for a_, v_ in (("shadow_ray_count", 3), ("shadow_step_count", 10)):      # 軟陰影的沙粒：多取幾條光線
        if hasattr(sc.eevee, a_):
            setattr(sc.eevee, a_, v_)
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def shot(v, name):
        p, tgt, lens = v
        cam.location, cam.data.lens = [c * k for c in p], lens
        cam.rotation_euler = (Vector([c * k for c in tgt]) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
    if mode == "still":
        a.update(getattr(a, "tstill", 1.3))
        for i, v in enumerate(VIEWS[which]):
            shot(v, f"s{i}.png")
    else:
        for i in range(9):
            a.update(getattr(a, "t0", 2.) + i * getattr(a, "dt", .45))
            shot(getattr(a, "mview", None) or VIEWS[which][0], f"m{i}.png")
    dg = bpy.context.evaluated_depsgraph_get()
    print("TRIS", sum(len(o.evaluated_get(dg).to_mesh().loop_triangles) for o in sc.objects if o.type == "MESH"))


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    _demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
