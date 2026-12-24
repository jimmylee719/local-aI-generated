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
from mathutils import Vector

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


def smooth0(z, d):
    return np.clip(z / d, 0, 1) ** 2 * (3 - 2 * np.clip(z / d, 0, 1))


def bm_fix(o):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()


VIEWS = {"Bathysphere": [((1.05, 1.35, .22), (0, 0, .03), 38), ((.38, .92, .16), (0, .1, .035), 42), ((1.30, -.62, .22), (0, 0, .02), 40), ((.50, .56, .66), (.02, 0, .36), 42)]}


def _demo(which, out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    a = globals()[which]()
    k = a.L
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
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def shot(v, name):
        p, tgt, lens = v
        cam.location, cam.data.lens = [c * k for c in p], lens
        cam.rotation_euler = (Vector([c * k for c in tgt]) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
    if mode == "still":
        a.update(1.3)
        for i, v in enumerate(VIEWS[which]):
            shot(v, f"s{i}.png")
    else:
        for i in range(9):
            a.update(2 + i * .45)
            shot(VIEWS[which][0], f"m{i}.png")
    dg = bpy.context.evaluated_depsgraph_get()
    print("TRIS", sum(len(o.evaluated_get(dg).to_mesh().loop_triangles) for o in sc.objects if o.type == "MESH"))


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    _demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
