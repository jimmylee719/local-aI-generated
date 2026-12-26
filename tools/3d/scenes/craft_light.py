"""光：從地球射到月面的一道脈衝，打在阿波羅 11 號留下的雷射反射鏡上再彈回去。長片直接 import：
    import craft_light as L; a = L.LightPulse(parent=None); a.update(t)      # 原點＝反射鏡中央正下方的月面，單位公尺，鏡面朝 EARTH
試片：blender -b --factory-startup -noaudio -P craft_light.py -- LightPulse 輸出資料夾 [build|still|still02|motion] [寬]

史實（NASA LRRR）：10×10 個直徑 3.8 公分的熔融石英角錐稜鏡，裝在 46 公分見方的鋁框裡，斜斜架在月面，至今還在用。
角錐稜鏡：三個互相垂直的面，光彈三次後照原方向回去。這裡每個稜鏡都是真的三面角＋前面一片玻璃，不是貼圖。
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
import craft_space as X  # noqa: E402
import craft_subs as B  # noqa: E402
import craft_voyage as V_  # noqa: E402
from craft_station import bar, block, drum  # noqa: E402
from craft_walker import setco  # noqa: E402

TAU = C.TAU
AIM = Vector((-.42, .62, .66)).normalized()                                # 從鏡面看地球的方向


def beam_mat(name, col, power, soft=2.2):
    """光束：中間亮、邊緣淡（看的角度越斜越透），沿長度的亮度由屬性 lum 給。加法混合，不會擋住後面。"""
    k = S.Nodes(name)
    N, L = k.N, k.L
    a = N.new("ShaderNodeAttribute")
    a.attribute_name = "lum"
    lw = N.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = .5
    f = k.math("POWER", k.math("SUBTRACT", 1., lw.outputs["Facing"]), soft)
    e = N.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*col, 1)
    v = N.new("ShaderNodeValue")
    v.outputs[0].default_value = 1.
    L.new(k.math("MULTIPLY", k.math("MULTIPLY", k.math("MULTIPLY", f, a.outputs["Fac"]), power), v.outputs[0]), e.inputs["Strength"])
    t = N.new("ShaderNodeBsdfTransparent")
    s = N.new("ShaderNodeAddShader")
    L.new(e.outputs[0], s.inputs[0])
    L.new(t.outputs[0], s.inputs[1])
    L.new(s.outputs[0], next(n for n in N if n.type == "OUTPUT_MATERIAL").inputs["Surface"])
    k.m.surface_render_method = "BLENDED"
    return k.m, v


class LightPulse:
    """period 秒一輪：脈衝從天上落下 → 100 顆稜鏡由中間往外亮起 → 光照原路彈回去。畫面速度放慢（真的光一格就過去了）。"""
    period, hit, v = 2.4, .95, 25.                                       # v：畫面上脈衝每秒幾公尺
    tstill, t0, dt = 1.07, .60, .085

    def __init__(self, parent=None, ground=True):
        self.root = r = B.empty("light", parent)
        P = C.paint
        self.M = M = dict(alu=P("ll_alu", (.70, .71, .73), .30, 1, scale=9, grime=.25), frame=P("ll_frame", (.60, .61, .62), .42, .85, scale=6, grime=.35), dark=P("ll_dark", (.030, .031, .035), .5, scale=12),
                          white=P("ll_white", (.64, .64, .62), .42, scale=8, grime=.2), gold=X.foil_mat("ll_gold", (.80, .44, .10), (1., .68, .26)), steel=P("ll_steel", (.42, .43, .45), .28, 1, scale=14), red=P("ll_red", (.52, .035, .02), .4, scale=14))
        if ground:
            self.g = X.MoonGround(r, clear=1.7, seed=9, rocks=1100)
            z = float(self.g.height(np.array([0.]), np.array([0.]))[0])
        else:
            z = 0.
        self.b = b = B.empty("lrrr", r, (0, 0, z))
        self._base(M, b)
        self._array(M, b)
        self._beam(r)
        self._dustmotes(r)
        self.update(0)

    def _base(self, M, b):
        """底座：壓實的托盤、可調的支腳、水平儀、日規、提把；整個落在一圈踩過的腳印中間。"""
        yaw = math.atan2(-AIM.x, AIM.y)
        b.rotation_euler.z = yaw
        C.finish(block((0, .02, .040), (.66, .60, .030), [M["frame"]], b, .006), .006, None, 3)
        for x in np.linspace(-.26, .26, 7):                                                                       # 托盤加強肋
            C.finish(block((x, .02, .062), (.016, .54, .018), [M["alu"]], b, .003), .003, None, 2)
        for x in (-.30, .30):
            for y in (-.24, .28):
                e = B.empty("foot", b, (x, y, .0), (0, 0, 1))
                C.finish(drum([(-.02, .052), (.004, .055), (.012, .040), (.018, .016), (.085, .014)], 40, [M["alu"]], e), .002, None, 2)
                C.finish(drum([(.060, .026), (.074, .026)], 6, [M["steel"]], e), .002, None, 1)
        B.hexbolts("bb", [((x, y, .055), (0, 0, 1), x * 9) for x in (-.31, .31) for y in np.linspace(-.18, .22, 6)], .0075, .006, M["steel"], b)
        e = B.empty("lvl", b, (.245, .235, .056), (0, 0, 1))                                                       # 氣泡水平儀
        C.finish(drum([(0, .032), (.014, .032), (.017, .027), (.012, .025)], 48, [M["alu"]], e), .0014, None, 2)
        drum([(.010, .0248), (.013, .0246)], 40, [B.glow("ll_lvl", (.35, .9, .25), .35)], e)
        e = B.empty("sun", b, (-.235, .235, .056), (0, 0, 1))                                                      # 日規：對準方位用
        C.finish(drum([(0, .040), (.004, .040)], 64, [M["white"]], e), .001, None, 1)
        for i in range(24):
            a = TAU * i / 24
            block((-.235 + .033 * math.cos(a), .235 + .033 * math.sin(a), .0604), (.0016 + .0016 * (i % 6 == 0), .0016 + .0016 * (i % 6 == 0), .0006), [M["dark"]], b, .0001)
        bar((-.235, .235, .058), (-.235, .235, .098), .0022, M["red"], b, 8)
        B.tube("handle", B.spline([(-.335, -.14, .055), (-.40, -.13, .075), (-.415, .02, .082), (-.40, .17, .075), (-.335, .18, .055)], 40), .0095, M["steel"], b, 12)

    def _array(self, M, b):
        el = math.asin(AIM.z)
        self.pan = p = B.empty("panel", b, (0, .0, .40))
        p.rotation_euler.x = math.pi / 2 - (math.pi / 2 - el) - math.pi / 2 + 0.                                      # 面板法線＝局部 +Z，抬到 el
        p.rotation_euler.x = -(math.pi / 2 - el)
        W, T = .46, .060
        # 鋁框本體：正面真的有 100 個圓孔（每格一片帶圓洞的面）
        n, cell, R, seg = 10, .0440, .0190, 40
        V, F = [], []
        for i in range(n):
            for j in range(n):
                cx, cy = (i - 4.5) * cell, (j - 4.5) * cell
                k0 = len(V)
                a = np.linspace(0, TAU, seg, endpoint=False) + TAU / seg / 2
                sq = np.stack([np.cos(a), np.sin(a)], 1)
                sq = sq / np.max(np.abs(sq), axis=1, keepdims=True) * cell / 2
                for ring_, z in ((sq, 0.), (np.stack([np.cos(a), np.sin(a)], 1) * (R + .0016), 0.), (np.stack([np.cos(a), np.sin(a)], 1) * R, -.0016), (np.stack([np.cos(a), np.sin(a)], 1) * R, -.020)):
                    V += [(cx + q[0], cy + q[1], z) for q in ring_]
                F += [(k0 + g * seg + q, k0 + g * seg + (q + 1) % seg, k0 + (g + 1) * seg + (q + 1) % seg, k0 + (g + 1) * seg + q) for g in range(3) for q in range(seg)]
        o = S.mesh("plate", V, F, M["alu"], p, rest=False)
        o.data.set_sharp_from_angle(angle=.6)
        h = 5 * cell
        for a, b_, c, d in ((h + .012, 0, .024, 2 * h + .048), (-h - .012, 0, .024, 2 * h + .048), (0, h + .012, 2 * h, .024), (0, -h - .012, 2 * h, .024)):
            C.finish(block((a, b_, -T / 2 + .003), (c, d, T), [M["alu"]], p, .004), .004, None, 3)
        block((0, 0, -T + .004), (2 * h, 2 * h, .006), [M["dark"]], p, .001)
        for q in np.linspace(-.20, .20, 9):                                                                       # 背面、側面散熱肋
            for sx in (-1, 1):
                C.finish(block((sx * (h + .027), q, -T / 2), (.008, .010, T * .8), [M["frame"]], p, .002), .002, None, 1)
                C.finish(block((q, sx * (h + .027), -T / 2), (.010, .008, T * .8), [M["frame"]], p, .002), .002, None, 1)
        B.hexbolts("pb", [((x, y, .003), (0, 0, 1), x * 40 + y) for x in (-h - .012, h + .012) for y in np.linspace(-h, h, 7)] + [((x, y, .003), (0, 0, 1), x * 30) for y in (-h - .012, h + .012) for x in np.linspace(-h * .66, h * .66, 5)], .0048, .0034, M["steel"], p)
        # 角錐稜鏡：三面角（鏡面，每面色調略不同）＋前面的玻璃
        k = S.Nodes("ll_cube")
        at = k.N.new("ShaderNodeAttribute")
        at.attribute_name = "face"
        k.put(k.b.inputs["Base Color"], k.mix(at.outputs["Fac"], (.42, .56, .74), (.93, .95, .98)))
        k.b.inputs["Metallic"].default_value, k.b.inputs["Roughness"].default_value = 1., .045
        lum = k.N.new("ShaderNodeAttribute")
        lum.attribute_name = "lum"
        k.put(k.b.inputs["Emission Color"], (.20, 1., .42))
        k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", k.math("MULTIPLY", lum.outputs["Fac"], k.math("ADD", .16, k.math("MULTIPLY", k.math("POWER", at.outputs["Fac"], 1.4), .84))), 6.5))
        V, F, fc = [], [], []
        self.cc, self.a0 = [], []
        rng = np.random.default_rng(1)
        for i in range(n):
            for j in range(n):
                cx, cy = (i - 4.5) * cell, (j - 4.5) * cell
                self.cc.append((cx, cy))
                a0 = rng.integers(0, 2) * TAU / 6 + math.pi / 6
                self.a0.append(a0)
                for q in range(3):
                    k0 = len(V)
                    A = np.linspace(a0 + q * TAU / 3, a0 + (q + 1) * TAU / 3, 13)
                    V.append((cx, cy, -.0215 - .0135))
                    mid = a0 + (q + .5) * TAU / 3
                    for a in A:                                                                                   # 平面和圓柱的交線：深度照三面角的面算
                        V.append((cx + R * .985 * math.cos(a), cy + R * .985 * math.sin(a), -.0350 + R * .985 * math.cos(a - mid) * math.sqrt(2) * .5 * 1.0))
                    F += [(k0, k0 + 1 + g, k0 + 2 + g) for g in range(12)]
                    fc += [q / 2] * 14
        self.cube = S.mesh("cubes", V, F, k.m, p, rest=False)
        self.cube.data.polygons.foreach_set("use_smooth", [False] * len(F))
        S.paint_attr(self.cube, "face", np.array(fc))
        S.paint_attr(self.cube, "lum", np.zeros(len(V)))
        self.nvc = len(V) // 100
        V2, F2 = [], []                                                                                            # 三個面交會的三條稜線：正面看到一個 Y 字，才認得出是角錐
        for a0, (cx, cy) in zip(self.a0, self.cc):
            for q in range(3):
                a = a0 + q * TAU / 3
                n_ = np.array([-math.sin(a), math.cos(a)]) * .00085
                e_ = np.array([math.cos(a), math.sin(a)]) * R * .97
                z1 = -.0350 + R * .97 * .5 * math.sqrt(2) * .5 + .0011
                k0 = len(V2)
                V2 += [(cx + n_[0], cy + n_[1], -.0337), (cx - n_[0], cy - n_[1], -.0337), (cx + e_[0] - n_[0], cy + e_[1] - n_[1], z1), (cx + e_[0] + n_[0], cy + e_[1] + n_[1], z1)]
                F2.append((k0, k0 + 1, k0 + 2, k0 + 3))
        S.mesh("edges", V2, F2, M["dark"], p, rest=False)
        g = S.Nodes("ll_glass")
        lw = g.N.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = .35
        g.put(g.b.inputs["Base Color"], (.55, .75, .95))
        g.b.inputs["Roughness"].default_value, g.b.inputs["Specular IOR Level"].default_value = .02, 1.
        g.put(g.b.inputs["Alpha"], g.ramp(lw.outputs["Facing"], 0, 1, .04, .38))
        g.m.surface_render_method = "BLENDED"
        V, F = [], []
        for cx, cy in self.cc:
            k0 = len(V)
            for rr, z in ((R * .99, -.0032), (R * .92, -.0022), (.0005, -.0018)):
                V += [(cx + rr * math.cos(TAU * q / 32), cy + rr * math.sin(TAU * q / 32), z) for q in range(32)]
            F += [(k0 + a * 32 + q, k0 + a * 32 + (q + 1) % 32, k0 + (a + 1) * 32 + (q + 1) % 32, k0 + (a + 1) * 32 + q) for a in (0, 1) for q in range(32)]
        S.mesh("glass", V, F, g.m, p, rest=False).visible_shadow = False
        V = []                                                                                                    # 每顆外圈的扣環
        for cx, cy in self.cc:
            V.append([(cx + (R + .0004) * math.cos(a), cy + (R + .0004) * math.sin(a), .0004) for a in np.linspace(0, TAU, 33)])
        for q in V:
            pass
        rgs = [B.tube("rg", q, .0011, M["steel"], p, 6) for q in V]
        bpy.ops.object.select_all(action="DESELECT")
        for q in rgs:
            q.select_set(True)
        bpy.context.view_layer.objects.active = rgs[0]
        bpy.ops.object.join()
        # 支架：左右兩個鎖附的耳軸、前後可調拉桿、箔包的背面、展開用的拉環
        for s in (-1, 1):
            up = Vector((s * .285, .0, .40))
            for y in (-.20, .20):
                bar((s * .285, y, .055), tuple(up + Vector((0, y * .12, -.01))), .0105, M["steel"], b, 16)
                C.finish(block((s * .285, y, .068), (.030, .046, .034), [M["alu"]], b, .004), .004, None, 2)
            e = B.empty("trun", b, up, (s, 0, 0))
            C.finish(drum([(-.050, .014), (-.010, .014), (-.008, .034), (.012, .034), (.016, .026), (.030, .024), (.034, .018)], 40, [M["alu"]], e), .002, None, 2)
            for i in range(6):
                block((s * .285 + s * .033, .017 * math.cos(TAU * i / 6), .40 + .017 * math.sin(TAU * i / 6)), (.004, .005, .005), [M["dark"]], b, .001)
            e = B.empty("arc", b, up)                                                                             # 角度刻度盤
            Q = [(s * .012, rr * math.cos(a), rr * math.sin(a)) for rr in (.052, .074) for a in np.linspace(-.3, 1.9, 40)]
            o = S.mesh("arc", Q, [(i, i + 1, 41 + i, 40 + i) for i in range(39)], M["white"], e, rest=False)
            o.modifiers.new("t", "SOLIDIFY").thickness = .003
            for i in range(23):
                a = -.3 + 2.2 * i / 22
                L = .010 if i % 5 == 0 else .006
                bar((s * .0145, (.073 - L) * math.cos(a), (.073 - L) * math.sin(a)), (s * .0145, .073 * math.cos(a), .073 * math.sin(a)), .0007, M["dark"], e, 6)
        X.blanket("back", [([(-h, -h, -T - .004), (-h, h, -T - .004), (h, h, -T - .004), (h, -h, -T - .004)], 0)], [M["gold"]], p, step=.0065, amp=1.25, cell=.085, lift=.004, inset=.002, pillow=.006, seed=4)
        B.tube("lan", B.spline([(.24, -.235, -.03), (.28, -.29, -.09), (.25, -.27, -.17), (.20, -.33, -.21)], 40), .0032, M["red"], p, 8)
        B.tube("lr", [(.20 + .020 * math.cos(a), -.345 + .020 * math.sin(a), -.215) for a in np.linspace(0, TAU, 33)], .0030, M["steel"], p, 8)

    # ------------------------------------------------ 光
    def _beam(self, r):
        """外層柔光＋裡面的亮芯，沿長度切很多圈，每圈的亮度由 update 給。"""
        self.nz, self.na = 420, 28
        self.Lb = 90.
        s = np.linspace(0, 1, self.nz) ** 2.0 * self.Lb
        self.sb = s
        self.c0 = self.b.matrix_world.translation + Vector((0, 0, 0))
        q = AIM.to_track_quat("Z", "Y").to_matrix()
        self.bm = []
        for nm, col, pw, rad, sf in (("core_dn", (.45, 1., .60), 14., .020, 2.4), ("glow_dn", (.10, 1., .30), .95, .15, 5.0), ("halo_dn", (.05, .75, .25), .16, .42, 6.5),
                                     ("core_up", (.45, .92, 1.), 4.2, .020, 2.4), ("glow_up", (.10, .72, 1.), .70, .21, 5.0), ("halo_up", (.05, .45, .80), .12, .52, 6.5)):
            m, v = beam_mat("ll_" + nm, col, pw, sf)
            a = np.linspace(0, TAU, self.na, endpoint=False)
            V = np.stack([np.tile(rad * np.cos(a), self.nz), np.tile(rad * np.sin(a), self.nz), np.repeat(s, self.na)], -1)
            o = S.mesh("beam_" + nm, V @ np.array(q).T, [(i * self.na + j, i * self.na + (j + 1) % self.na, (i + 1) * self.na + (j + 1) % self.na, (i + 1) * self.na + j) for i in range(self.nz - 1) for j in range(self.na)], m, r, rest=False)
            o.visible_shadow = False
            o.location = (0, 0, self.b.location.z + .40)
            S.paint_attr(o, "lum", np.zeros(len(V)))
            self.bm.append(o)
        m, _ = beam_mat("ll_flash", (.30, 1., .50), .38, 7.)                                                       # 命中的閃光：一顆邊緣淡掉的光球，只亮一兩格
        u, v = np.meshgrid(np.linspace(0, math.pi, 40), np.linspace(0, TAU, 64, endpoint=False), indexing="ij")
        V = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
        self.flash = S.mesh("flash", V, [(i * 64 + j, i * 64 + (j + 1) % 64, (i + 1) * 64 + (j + 1) % 64, (i + 1) * 64 + j) for i in range(39) for j in range(64)], m, r, rest=False)
        self.flash.visible_shadow = False
        self.flash.location = (0, 0, self.b.location.z + .40) + np.array(AIM) * .10
        S.paint_attr(self.flash, "lum", np.zeros(len(V)))
        self.lights = []
        for d, e_ in ((.55, 0), (6., 1)):                                                                             # 脈衝照亮四周的地面
            li = bpy.data.lights.new("pl", "POINT")
            li.color, li.shadow_soft_size, li.specular_factor = (.25, 1., .45), .10, .25
            o = bpy.data.objects.new("pl", li)
            bpy.context.scene.collection.objects.link(o)
            o.parent = r
            self.lights.append((li, o))

    def _dustmotes(self, r):
        """光束裡被照亮的月塵：很小、很稀，只有脈衝經過時才亮。"""
        rng = np.random.default_rng(3)
        n = self.nm = 420
        self.mo = np.c_[rng.uniform(.4, 14, n), rng.normal(0, .085, (n, 2)), rng.uniform(.0008, .0026, n), rng.uniform(0, TAU, n)]
        m = S.Nodes("ll_mote")
        a = m.N.new("ShaderNodeAttribute")
        a.attribute_name = "lum"
        m.put(m.b.inputs["Base Color"], (.2, .2, .2))
        m.put(m.b.inputs["Emission Color"], (.5, 1., .62))
        m.put(m.b.inputs["Emission Strength"], m.math("MULTIPLY", a.outputs["Fac"], 30.))
        self.oc = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float)
        f = [(4, 0, 2), (4, 2, 1), (4, 1, 3), (4, 3, 0), (5, 2, 0), (5, 1, 2), (5, 3, 1), (5, 0, 3)]
        self.mt = S.mesh("motes", np.random.default_rng(1).normal(size=(n * 6, 3)), [tuple(i * 6 + q for q in g) for i in range(n) for g in f], m.m, r, rest=False)
        S.paint_attr(self.mt, "lum", np.zeros(n * 6))

    # ------------------------------------------------ 每格
    def phase(self, t):
        """回傳 (下行脈衝前緣離鏡面的距離, 上行脈衝離鏡面的距離, 鏡面亮度)。畫面上每秒 25 公尺（真的光快 1,200 萬倍）。"""
        u = (t % self.period) - self.hit
        v = self.v
        return -u * v, u * v, u

    def lum(self, s, t, way=None):
        """沿光路每一點的亮度。way 0＝去程（綠）、1＝回程（青、較寬較暗）、None＝兩個合起來。"""
        dn, up, u = self.phase(t)
        L = 1.9                                                                                                     # 脈衝長度
        a = S.smooth(s, dn - .25, dn + .10) * np.exp(-np.maximum(s - dn, 0) / L) if dn > -30 else 0 * s
        b = (1 - S.smooth(s, up - .4, up + .6)) * np.exp(-np.maximum(up - s, 0) / 1.3) * .95 if up > 0 else 0 * s
        k = 0. if way == 1 else .0012 * (1 - S.smooth(s, 40, 88))                                                                          # 一直有一條很淡的線，看得出路
        if way is not None:
            a, b = (a, 0 * s) if way == 0 else (0 * s, b)
        return np.clip(np.maximum(a, b) * (1 - S.smooth(s, 62, 90)) + k, 0, 1)

    def update(self, t):
        ld, lu = self.lum(self.sb, t, 0), self.lum(self.sb, t, 1)
        for o in self.bm:
            l_ = ld if "_dn" in o.name else lu
            st = S.smooth(self.sb, .0, .07 if "core" in o.name else 2.6 if "halo" in o.name else 1.1)          # 柔光在鏡面前淡入，才不會看到圓筒的切口
            o.data.attributes["lum"].data.foreach_set("value", np.repeat(l_ * st, self.na).astype("f"))
            o.data.update()
        _, _, u = self.phase(t)
        d = np.hypot(*np.array(self.cc).T)
        w = u - d * .55                                                                                             # 由中間往外亮
        gl = np.where(w > 0, np.exp(-np.maximum(w, 0) / .16), np.exp(np.minimum(w, 0) / .012))
        gl = np.clip(gl, 0, 1) + .012
        self.cube.data.attributes["lum"].data.foreach_set("value", np.repeat(np.clip(gl, 0, 1), self.nvc).astype("f"))
        self.cube.data.update()
        pk = float(math.exp(-max(u, 0) / .20) if u > 0 else math.exp(u / .05))
        c = Vector((0, 0, self.b.location.z + .40))
        fl = float(math.exp(-u / .055) if u > 0 else math.exp(u / .012))
        self.flash.data.attributes["lum"].data.foreach_set("value", np.full(40 * 64, fl, "f"))
        self.flash.data.update()
        self.flash.scale = (.42 + .30 * (1 - fl),) * 3
        self.lights[0][0].energy, self.lights[0][1].location = 6 * pk + 16 * fl + .02, c + AIM * .45
        dn, up, _ = self.phase(t)
        p = dn if dn > 0 else up
        self.lights[1][0].energy, self.lights[1][1].location = 60 * math.exp(-max(0, p - 1) / 5.), c + AIM * (max(.6, p) + 1.2)
        M = self.mo
        q = np.array(AIM.to_track_quat("Z", "Y").to_matrix())
        P = np.stack([M[:, 1] + .02 * np.sin(t * .6 + M[:, 4]), M[:, 2] + .02 * np.cos(t * .5 + M[:, 4]), M[:, 0]], -1) @ q.T + np.array(c)
        setco(self.mt, (P[:, None] + self.oc[None] * M[:, 3][:, None, None]).reshape(-1, 3))
        self.mt.data.attributes["lum"].data.foreach_set("value", np.repeat(self.lum(M[:, 0], t), 6).astype("f"))


VIEWS = {"LightPulse": [((-2.35, 2.05, 1.05), (-.10, .10, .42), 36), ((-.95, 1.10, .92), (-.02, .03, .40), 46), ((2.05, -2.25, .98), (-4.4, 6.0, 3.75), 16), ((1.25, -1.55, .95), (0, 0, .34), 40)]}
MVIEW = {"LightPulse": ((2.05, -2.25, .98), (-4.4, 6.0, 3.75), 16)}

if __name__ == "__main__" and "--" in sys.argv:
    V_.VIEWS.update(VIEWS)
    V_.MVIEW.update(MVIEW)
    V_.SUN["LightPulse"], V_.SUNE["LightPulse"], V_.FILL["LightPulse"], V_.STRIP["LightPulse"] = (.80, .42, .40), 5.4, 170, 70
    V_.DRIFT["LightPulse"] = (0, 0, 0)
    e = AIM * 900
    V_.EARTH["LightPulse"] = (tuple(e), 74)
    V_.LightPulse = LightPulse
    av = sys.argv[sys.argv.index("--") + 1:]
    V_._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
