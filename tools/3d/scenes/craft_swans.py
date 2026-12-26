"""野天鵝拉的飛行機（Francis Godwin《The Man in the Moone》，1638 年小說，公版）。長片直接 import：
    import craft_swans as W; a = W.SwanEngine(parent=None); a.update(t)      # +Y 是前進方向，人坐在原點，單位公尺
試片：blender -b --factory-startup -noaudio -P craft_swans.py -- SwanEngine 輸出資料夾 [build|still|still02|motion] [寬]

照原文：每隻鳥一個軟木滑輪，繩子一頭是鳥、一頭是小配重；一腳是鷹爪、一腳是天鵝的蹼；離開地球後「偶爾才拍翅，多半張著不動」。
座椅和架子的樣子原文沒寫，是我們設計的（畫面標 FICTION）。
翅膀（2026-12-26）：骨架三節（上臂、前臂、手），每根羽毛的方向從肩到翼尖連續內插；拍、收、扭三個訊號共用一個相位、各差幾格
（教學「Animate Wings The Easy Way」：一個控制器帶全部羽毛，再把收翅和拍翅錯開）。所有鳥的所有羽毛是同一個網格，numpy 一次算完。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_diver as D  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_subs as B  # noqa: E402
import craft_voyage as V_  # noqa: E402
from craft_station import bar, block, drum  # noqa: E402
from craft_walker import coords, fuse, normals, puff, setco  # noqa: E402

TAU = C.TAU
ring = B.Bathysphere._ring
unit = lambda v: v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)  # noqa: E731


def rest_of(o, V=None):
    a = o.data.attributes.get("rest") or o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", (coords(o) if V is None else V).astype("f").ravel())


def cloth(name, col, rough=.8, weave=600., sheen=.08, trim=None, stripe=None):
    """17 世紀的衣料：織紋、絨光、皺褶谷底較深（屬性 crease）、鑲邊（屬性 trim）、直條（stripe＝顏色、每公尺條數）。"""
    k = S.Nodes(name)
    p = k.rest()

    def at(nm):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = nm
        return a.outputs["Fac"]
    c = k.mix(k.ramp(k.noise(p, 7, 6, .6), .3, .7), col, tuple(x * .66 for x in col))
    if stripe:
        c = k.mix(k.math("MULTIPLY", at("stripe"), .85), c, stripe)
    c = k.mix(at("crease"), c, tuple(x * .30 for x in col))
    if trim:
        c = k.mix(at("trim"), c, trim)
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value = rough
    k.b.inputs["Sheen Weight"].default_value, k.b.inputs["Specular IOR Level"].default_value = sheen, .3
    n = k.bump(k.noise(p, 60, 5, .6), .25, .003)
    k.put(k.b.inputs["Normal"], k.bump(k.noise(p, weave, 2, .5), .25, .0008, n))
    return k.m


def down_mat():
    """天鵝身體的短羽：白、靠翅根和尾巴略暖、細小的鱗狀羽片凹凸。"""
    k = S.Nodes("sw_down")
    p = k.rest()
    c = k.mix(k.ramp(k.noise(p, 6, 6, .6), .3, .7), (.80, .79, .75), (.69, .68, .635))
    a = k.N.new("ShaderNodeAttribute")
    a.attribute_name = "tint"
    c = k.mix(k.math("MULTIPLY", a.outputs["Fac"], .55), c, (.55, .42, .25))                          # 野天鵝頸部常染上水裡的鐵鏽色
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .70, .25
    vo = k.N.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 52
    k.L.new(k.rest((1, .42, 1)), vo.inputs["Vector"])
    n = k.bump(vo.outputs["Distance"], .55, .007)
    k.put(k.b.inputs["Normal"], k.bump(k.noise(k.rest((1, .16, 1)), 110, 4, .6), .30, .0025, n))
    return k.m


def feather_mat():
    """飛羽：羽軸、斜斜的羽枝細紋、邊緣幾道裂口、根部較暗（重疊處的陰影）。屬性 fu＝沿羽軸 0–1、fv＝橫向 −1–1。"""
    k = S.Nodes("sw_feather")

    def at(nm):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = nm
        return a.outputs["Fac"]
    u, v, idn = at("fu"), at("fv"), at("fid")
    av = k.math("ABSOLUTE", v)
    c = k.mix(k.ramp(idn, 0, 1), (.80, .80, .785), (.60, .61, .62))
    c = k.mix(k.ramp(u, .0, .55, .60, 0), c, (.42, .41, .39))
    barb = k.math("SINE", k.math("MULTIPLY", k.math("ADD", u, k.math("MULTIPLY", av, -.13)), 420.))
    c = k.mix(k.math("MULTIPLY", k.ramp(barb, .3, 1), .13), c, (.45, .44, .42))
    shaft = k.ramp(av, .035, .075, 1, 0)
    c = k.mix(k.math("MULTIPLY", shaft, .65), c, (.60, .50, .34))
    c = k.mix(k.math("MULTIPLY", k.ramp(av, .80, 1.), .30), c, (.40, .39, .37))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .62, .25          # 薄片不要開次表面和絨光：EEVEE 會冒一顆顆白點
    n = k.bump(barb, .10, .001)
    k.put(k.b.inputs["Normal"], k.bump(shaft, .7, .003, n))
    return k.m


class Flock:
    """一群天鵝。POS＝編隊位置；每隻自己的相位、力氣、拍一陣停一陣。身體共用一個網格（每格各自彎頸子），羽毛全部一個網格。"""
    POS = np.array([(0, 5.6, 1.70), (-1.80, 4.35, 2.20), (1.85, 4.45, 2.35), (0, 3.45, 3.15), (-3.45, 3.05, 2.85), (3.50, 3.15, 2.95), (-1.80, 2.00, 3.95), (1.80, 2.15, 4.10)], float)      # 8 隻：間距比翼展大，翅膀不相碰
    hz = 1.75

    def __init__(self, parent, seed=3):
        self.root = r = B.empty("flock", parent)
        rng = np.random.default_rng(seed)
        n = self.n = len(self.POS)
        self.ph, self.sp, self.pw = rng.random(n), rng.uniform(.94, 1.06, n), rng.uniform(.9, 1.08, n)
        self.gl, self.ja = rng.random(n), rng.uniform(0, TAU, (n, 3))
        self.ph[0], self.gl[0] = 0., .1
        self._bodies(r)
        self._feathers(r, rng)

    # ------------------------------------------------ 身體
    def _bodies(self, r):
        y = np.concatenate([np.linspace(-.52, .30, 60), np.linspace(.305, 1.20, 110)])
        cz = S.curve([-.52, -.30, .0, .25, .36, .50, .75, .98, 1.07, 1.20], [.030, .012, 0, .010, .025, .035, .030, .036, .034, .018])
        rx = S.curve([-.52, -.44, -.30, -.10, .10, .24, .34, .45, .70, .92, .985, 1.03, 1.075, 1.12, 1.17, 1.20], [.012, .040, .088, .124, .128, .098, .062, .040, .031, .030, .037, .036, .026, .021, .020, .006])
        rt = S.curve([-.52, -.44, -.30, -.10, .10, .24, .34, .45, .70, .92, .985, 1.03, 1.075, 1.12, 1.17, 1.20], [.010, .030, .066, .098, .098, .078, .056, .040, .032, .032, .042, .040, .024, .014, .009, .004])
        rb = S.curve([-.52, -.44, -.30, -.10, .10, .24, .34, .45, .70, .92, .985, 1.03, 1.075, 1.12, 1.17, 1.20], [.010, .034, .082, .126, .130, .096, .062, .042, .032, .032, .036, .034, .022, .015, .011, .004])

        def sec(Y, A):
            x, z = S.superellipse(A, rx(Y), rt(Y), rb(Y), 2.05)
            return x, z + cz(Y)

        def relief(V, A):
            y, z = V[..., 1], V[..., 2]
            h = .0035 * S.fbm(V * [1, .5, 1], 16, 4, 3) * S.smooth(-y, -.60, -.30)
            h -= .006 * np.exp(-(((y - 1.012) / .017) ** 2 + ((z - .046) / .012) ** 2))                         # 眼窩
            h -= .004 * np.exp(-((y - 1.068) / .008) ** 2)                                                       # 喙的接縫
            return h
        self.mats = m = [down_mat(), C.paint("sw_bill", (.030, .028, .026), .32, coat=.4, scale=30), C.paint("sw_yel", (.62, .36, .025), .36, coat=.3, scale=30, grime=.2)]
        o = S.loft("swan", y, sec, m[0], r, 56, relief)
        for q in m[1:]:
            o.data.materials.append(q)
        V = coords(o)
        ctr = V[np.array([p.vertices[0] for p in o.data.polygons])]
        yb = 1.066 + .018 * np.sign(ctr[:, 2] - .03) * 0
        idx = np.where(ctr[:, 1] > yb, 1, 0)
        idx = np.where((ctr[:, 1] > yb - .012) & (ctr[:, 1] < 1.128 - .9 * np.abs(ctr[:, 2] - .026)), 2, idx)
        o.data.polygons.foreach_set("material_index", idx.astype("i"))
        S.paint_attr(o, "tint", S.smooth(V[:, 1], .50, 1.0) * (.55 + .45 * S.fbm(V, 14, 2, 3)))
        # 眼睛
        eyes = []
        me = o.data
        for s in (-1, 1):
            x = S.on_skin(o, s, 1.012, .046)
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=.0068, location=(x - s * .0015, 1.012, .046))
            e = bpy.context.object
            e.data.materials.append(m[1])
            eyes.append(e)
        # 尾羽
        tail = []
        fm = self.fm = feather_mat()
        U, W = np.meshgrid(np.linspace(0, 1, 9), np.linspace(-1, 1, 5), indexing="ij")
        for i in range(11):
            a = (i - 5) * .115
            L = .24 - .012 * abs(i - 5)
            w = .030 * np.sqrt(np.clip(1 - ((U - .55) / .56) ** 2, .02, 1)) * W
            d, sd = np.array([math.sin(a), -math.cos(a), -.05]), np.array([math.cos(a), math.sin(a), 0])
            P = np.array([.010 * (i - 5), -.41, .032 + .0022 * (5 - abs(i - 5))]) + d * (U * L)[..., None] + sd * w[..., None] + np.array([0, 0, 1]) * (-.012 * W ** 2 - .02 * U ** 2 + .0016 * (i % 2))[..., None]
            q = S.mesh("tf", P.reshape(-1, 3), [(a_ * 5 + b, a_ * 5 + b + 1, a_ * 5 + b + 6, a_ * 5 + b + 5) for a_ in range(8) for b in range(4)], fm, r, rest=False)
            for nm, v in (("fu", U), ("fv", W), ("fid", np.full(U.shape, i % 3 / 3))):
                q.data.attributes.new(nm, "FLOAT", "POINT").data.foreach_set("value", v.astype("f").ravel())
            tail.append(q)
        # 腳：左腳是鷹爪、右腳是蹼（原文），往後收在尾巴底下
        feet = []
        leg = C.paint("sw_leg", (.045, .043, .040), .5, scale=40, micro=.3)
        claw = C.paint("sw_claw", (.55, .32, .05), .42, scale=40, micro=.3)
        for s, mt in ((-1, claw), (1, leg)):
            P = B.spline([(s * .055, -.16, -.095), (s * .055, -.25, -.118), (s * .052, -.40, -.098), (s * .050, -.47, -.092)], 20)
            feet.append(B.tube("leg", P, [.016 - .007 * q for q in np.linspace(0, 1, 20)], mt, r, 10))
            tips = []
            for j, a in enumerate((-.42, 0., .42) if s < 0 else (-.62, 0., .62)):
                c = np.array([s * .050, -.465, -.092])
                P = [c + np.array([math.sin(a) * q * .115, -math.cos(a) * q * .115, -.030 * math.sin(q * 2.6) if s < 0 else -.010 * q]) for q in np.linspace(0, 1, 12)]
                feet.append(B.tube("toe", P, [.0078 * (1 - .45 * q) for q in np.linspace(0, 1, 12)], mt, r, 8))
                tips.append(P)
                if s < 0:                                                                                      # 彎的爪尖
                    e_ = P[-1]
                    feet.append(B.tube("talon", [e_ + np.array([0, -.026 * math.sin(q), -.026 * (1 - math.cos(q))]) for q in np.linspace(0, 1.7, 9)], [.0056 * (1 - .9 * q) for q in np.linspace(0, 1, 9)], m[1], r, 8))
            if s > 0:
                G = np.array([[tips[a][i] * (1 - w) + tips[a + 1][i] * w - np.array([0, -.022 * math.sin(math.pi * w) * i / 11, 0]) for w in np.linspace(0, 1, 7)] for a in (0, 1) for i in range(12)])
                feet.append(S.mesh("web", G.reshape(-1, 3), [(b * 84 + i * 7 + j, b * 84 + i * 7 + j + 1, b * 84 + (i + 1) * 7 + j + 1, b * 84 + (i + 1) * 7 + j) for b in (0, 1) for i in range(11) for j in range(6)], mt, r, rest=False))
        # 胸帶：皮帶一圈繞胸、一圈繞背，下面有鐵環接繩子
        lea = C.paint("sw_lea", (.16, .070, .028), .5, coat=.15, scale=18, micro=.3)
        iron = C.paint("sw_iron", (.30, .30, .31), .38, 1, scale=14)
        hs = []
        for y0, tilt in ((.255, .30), (-.030, 0.)):
            P = []
            for a in np.linspace(0, TAU, 61):
                yy = y0 + tilt * .10 * math.sin(a)
                x, z = S.superellipse(np.array(a), rx(yy) + .006, rt(yy) + .006, rb(yy) + .006, 2.05)
                P.append((float(x), yy, float(z + cz(yy))))
            for q in (-.007, 0, .007):
                hs.append(B.tube("hs", [(a, b + q, c) for a, b, c in P], .0046, lea, r, 6))
        P = [(0, q, float(cz(q) - rb(q) - .006)) for q in np.linspace(-.03, .225, 14)]
        hs.append(B.tube("hs", P, .009, lea, r, 6))
        self.tie = np.array([0, .10, float(cz(.10) - rb(.10)) - .030])
        hs.append(B.tube("ringk", [(self.tie[0] + .015 * math.cos(a), self.tie[1], self.tie[2] + .010 + .015 * math.sin(a)) for a in np.linspace(0, TAU, 25)], .0036, iron, r, 8))
        bpy.ops.object.select_all(action="DESELECT")
        for q in [o] + eyes + tail + feet + hs:
            q.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.join()
        self.B0 = coords(o)
        N = normals(o)
        self.birds = [o]
        for i in range(1, self.n):
            c = bpy.data.objects.new("swan", o.data.copy())
            bpy.context.scene.collection.objects.link(c)
            c.parent = r
            self.birds.append(c)

    # ------------------------------------------------ 翅膀
    def _feathers(self, r, rng):
        """每根羽毛一列：沿翼展的位置 s（0 肩→1 腕→1.6 指尖）、長、寬、離後緣方向的角度、離骨頭多高（上面正、下面負）、往前後挪多少。"""
        F = []

        def row(ss, L, W, al, lift, back, kind):
            for i, s in enumerate(ss):
                u = i / max(1, len(ss) - 1)
                F.append((s, L(u) * rng.uniform(.93, 1.05), W(u) * rng.uniform(.90, 1.08), al(u), lift + .0009 * i * (1 if lift > 0 else -1), back, kind, rng.uniform(-1, 1)))
        ln = np.linspace
        row(ln(1.02, 1.60, 11), lambda u: .315 + .125 * math.sin(math.pi * min(1, .28 + u * .62)), lambda u: .036 - .008 * u, lambda u: .28 + 1.16 * u ** 1.05, .002, 0., 0)             # 初級飛羽
        row(ln(.10, .99, 18), lambda u: .250 + .055 * u, lambda u: .043, lambda u: -.10 + .36 * u, .003, 0., 1)                                                                   # 次級飛羽
        row(ln(.02, 1.02, 24), lambda u: .150 + .02 * u, lambda u: .031, lambda u: -.08 + .36 * u, .013, .004, 1)                                                                  # 大覆羽
        row(ln(1.02, 1.52, 11), lambda u: .165 - .04 * u, lambda u: .020, lambda u: .30 + 1.05 * u, .010, 0., 0)
        row(ln(.0, 1.10, 30), lambda u: .100, lambda u: .019, lambda u: -.06 + .40 * u, .020, .018, 1)                                                                                # 中覆羽
        row(ln(.0, 1.20, 36), lambda u: .072, lambda u: .016, lambda u: -.05 + .45 * u, .025, .036, 1)                                                                                # 小覆羽
        row(ln(.02, 1.28, 36), lambda u: .058, lambda u: .014, lambda u: .0 + .55 * u, .024, .054, 1)
        row(ln(.02, 1.02, 22), lambda u: .150, lambda u: .024, lambda u: -.08 + .36 * u, -.010, .004, 1)                                                                              # 翼下覆羽
        row(ln(1.02, 1.50, 10), lambda u: .160 - .04 * u, lambda u: .020, lambda u: .30 + 1.05 * u, -.008, 0., 0)
        row(ln(.02, 1.20, 28), lambda u: .085, lambda u: .018, lambda u: -.02 + .45 * u, -.016, .024, 1)
        row(ln(.02, 1.25, 30), lambda u: .064, lambda u: .015, lambda u: .0 + .5 * u, -.017, .044, 1)
        self.F = np.array(F)
        nf = len(F)
        nu, nv = 8, 5
        self.nu, self.nv = nu, nv
        u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(-1, 1, nv), indexing="ij")
        self.gu, self.gv = u, v
        self.wu = np.sqrt(np.clip(1 - ((u - .52) / .55) ** 2, .015, 1)) * (.86 + .14 * S.smooth(u, 0, .5))
        N = self.n * 2 * nf
        base = np.array([(a * nv + b, a * nv + b + 1, (a + 1) * nv + b + 1, (a + 1) * nv + b) for a in range(nu - 1) for b in range(nv - 1)])
        faces = (base[None] + (np.arange(N) * nu * nv)[:, None, None]).reshape(-1, 4)
        # 骨頭：一條壓扁的管子，藏在覆羽裡，前緣露出圓邊
        self.ns, self.nk = 40, 12
        me = bpy.data.meshes.new("wings")
        nV = N * nu * nv
        A = (self.n * 2, self.ns, self.nk)
        nb = A[0] * A[1] * A[2]
        tf = np.array([(i * self.nk + k, i * self.nk + (k + 1) % self.nk, (i + 1) * self.nk + (k + 1) % self.nk, (i + 1) * self.nk + k) for i in range(self.ns - 1) for k in range(self.nk)])
        tf = (tf[None] + (np.arange(A[0]) * self.ns * self.nk)[:, None, None]).reshape(-1, 4) + nV
        AF = np.concatenate([faces, tf])
        me.vertices.add(nV + nb)
        me.loops.add(len(AF) * 4)
        me.polygons.add(len(AF))
        me.loops.foreach_set("vertex_index", AF.ravel().astype("i"))
        me.polygons.foreach_set("loop_start", np.arange(0, len(AF) * 4, 4).astype("i"))
        me.polygons.foreach_set("use_smooth", [True] * len(AF))
        me.materials.append(self.fm)
        me.materials.append(self.mats[0])
        me.polygons.foreach_set("material_index", np.r_[np.zeros(len(faces)), np.ones(len(tf))].astype("i"))
        for nm, g in (("fu", np.tile(u.ravel(), N)), ("fv", np.tile(v.ravel(), N)), ("fid", np.repeat(rng.random(N), nu * nv))):
            me.attributes.new(nm, "FLOAT", "POINT").data.foreach_set("value", np.r_[g, np.zeros(nb)].astype("f"))
        o = self.wings = bpy.data.objects.new("wings", me)
        bpy.context.scene.collection.objects.link(o)
        o.parent = r
        V = self.verts(0.)
        rs = np.zeros((nV + nb, 3))
        rs[nV:] = np.tile(np.stack(np.meshgrid(np.linspace(0, .9, self.ns), np.linspace(0, .2, self.nk), [0.], indexing="ij"), -1).reshape(-1, 3), (A[0], 1))
        me.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", rs.astype("f").ravel())
        me.vertices.foreach_set("co", V.astype("f").ravel())
        me.update()
        me.validate()

    def drive(self, t):
        """每隻鳥的 (相位, 力氣)。力氣：拍一陣、張著滑一陣，用平滑的波，不硬切。"""
        p = t * self.hz * self.sp + self.ph
        q = .5 + .5 * np.sin(TAU * (t / 5.2 + self.gl))
        E = self.pw * (.24 + .76 * S.smooth(q, .10, .55))
        return p, E

    def place(self, t):
        """鳥身的位置和傾斜：下拍時身體被抬起、晚一點；整隊慢慢起伏。"""
        p, E = self.drive(t)
        bob = .080 * E * np.sin(TAU * (p - .08))
        P = self.POS + np.stack([.07 * np.sin(t * .55 + self.ja[:, 0]), .10 * np.sin(t * .43 + self.ja[:, 1]) + .085 * E * np.sin(TAU * (p - .16)), .08 * np.sin(t * .62 + self.ja[:, 2]) + bob], -1)
        roll = .06 * np.cos(t * .55 + self.ja[:, 0])
        return P, roll, bob

    def verts(self, t):
        p, E = self.drive(t)
        P, roll, _ = self.place(t)
        F, nf = self.F, len(self.F)
        cyc = lambda lag: TAU * (p - lag + .045 * np.sin(TAU * (p - lag)))  # noqa: E731                  # 下拍慢、上拍快，連續不折
        dihed = .13
        e1 = dihed + .56 * E * np.cos(cyc(0.))
        e2 = dihed - .03 + .66 * E * np.cos(cyc(.055))
        e3 = dihed - .05 + .84 * E * np.cos(cyc(.125))
        up = E * (.5 + .5 * np.cos(cyc(.73))) ** 1.6                                                     # 上拍時收一點
        a1, a2, a3 = -.10 - .42 * up, .20 + .52 * up, -.12 - .85 * up
        tw = E * np.sin(cyc(.06))                                                                         # 下拍前緣朝下
        vel = E * np.sin(cyc(.14))
        # 沿翼展取樣：s 0→.5 上臂、.5→1 前臂、1→1.6 手。角度在關節附近平滑過渡
        sg = np.linspace(0, 1.62, 82)
        k1, k2 = S.smooth(sg, .40, .62)[None], S.smooth(sg, .92, 1.10)[None]
        mixa = lambda a, b, c: (a[:, None] * (1 - k1) + b[:, None] * k1) * (1 - k2) + c[:, None] * k2  # noqa: E731
        el, sw = mixa(e1, e2, e3), mixa(a1, a2, a3)
        tau = .05 + tw[:, None] * (.10 + .30 * (sg / 1.6) ** 1.3)[None]
        d = np.stack([np.cos(el) * np.cos(sw), np.cos(el) * np.sin(sw), np.sin(el)], -1)
        ds = sg[1] - sg[0]
        seg = np.interp(sg, [0, .5, .52, 1, 1.02, 1.62], [.60, .60, .66, .66, .46, .46])                    # 每單位 s 幾公尺：.30／.33／.28
        pos = np.cumsum(np.concatenate([np.zeros((self.n, 1, 3)), .5 * (d[:, 1:] * seg[1:, None] + d[:, :-1] * seg[:-1, None]) * ds], 1), 1) + np.array([.080, .115, .048])
        g = np.stack([np.zeros_like(tau), np.cos(tau), -np.sin(tau)], -1)
        nn = unit(np.cross(d, g))
        bk = -unit(np.cross(nn, d))
        s = F[:, 0]
        f = np.clip(s / ds, 0, 80.999)
        i0, w = f.astype(int), (f % 1)[None, :, None]
        at = lambda G: G[:, i0] * (1 - w) + G[:, i0 + 1] * w  # noqa: E731
        p0, D_, N_, K_ = at(pos), unit(at(d)), unit(at(nn)), unit(at(bk))
        prim = F[:, 6] == 0
        al = F[:, 3][None] * np.where(prim[None], 1 - .40 * up[:, None], 1.) + F[:, 7][None] * .045
        fd = K_ * np.cos(al)[..., None] + D_ * np.sin(al)[..., None]
        W_ = unit(np.cross(N_, fd))
        p0 = p0 + N_ * F[:, 4][None, :, None] - K_ * F[:, 5][None, :, None]
        gu, gv = self.gu, self.gv
        L, wd = F[:, 1], F[:, 2]
        bend = (vel[:, None] * np.where(prim, .30 + .28 * (s - 1), .10 + .05 * s)[None])[..., None, None] * (gu ** 2)[None, None] * L[None, :, None, None]
        camb = -(.10 * L[:, None, None] * (gu ** 2)[None] * np.where(F[:, 4] > 0, 1, .35)[:, None, None])[None] * .8
        cup = -(.22 * wd[:, None, None] * (gv ** 2)[None])[None] * np.sign(F[:, 4])[None, :, None, None]
        tilt = (.13 * wd[:, None, None] * gv[None])[None]                                                   # 每片斜一點，才疊得起來
        G = p0[:, :, None, None] + fd[:, :, None, None] * (L[:, None, None] * gu[None])[None, ..., None] + W_[:, :, None, None] * (wd[:, None, None] * (self.wu * gv)[None])[None, ..., None] \
            + N_[:, :, None, None] * (bend + camb + cup + tilt)[..., None]
        # 骨頭管
        q = np.linspace(0, 81, self.ns).astype(int)
        a = np.linspace(0, TAU, self.nk, endpoint=False)
        th = np.interp(sg[q], [0, .15, .5, 1., 1.3, 1.62], [.046, .036, .026, .019, .011, .003])
        ch = np.interp(sg[q], [0, .15, .5, 1., 1.3, 1.62], [.105, .085, .064, .046, .028, .006])
        T = pos[:, q, None] - bk[:, q, None] * ((np.cos(a)[None] * ch[:, None] + .3 * ch[:, None])[None, ..., None]) + nn[:, q, None] * ((np.sin(a)[None] * th[:, None] * (1 - .25 * np.cos(a)[None]) + .003)[None, ..., None])
        c, sn = np.cos(roll), np.sin(roll)
        out = []
        for A in (G.reshape(self.n, -1, 3), T.reshape(self.n, -1, 3)):
            both = np.stack([A * [-1, 1, 1], A], 1)                                                      # 左、右
            x, z = both[..., 0], both[..., 2]
            both = np.stack([x * c[:, None, None] + z * sn[:, None, None], both[..., 1], -x * sn[:, None, None] + z * c[:, None, None]], -1) + P[:, None, None]
            out.append(both.reshape(-1, 3))
        return np.concatenate(out)

    def update(self, t):
        P, roll, bob = self.place(t)
        p, E = self.drive(t)
        y, z = self.B0[:, 1], self.B0[:, 2]
        nk, tl = S.smooth(y, .28, .95), S.smooth(-y, .30, .50)
        for i, o in enumerate(self.birds):
            b = .055 * E[i] * math.sin(TAU * (p[i] - .20))
            dz = -(bob[i] * .92) * nk + .018 * E[i] * math.sin(TAU * (p[i] - .30)) * np.sin(np.clip((y - .28) / .7, 0, 1) * math.pi) - b * tl * (np.abs(y) - .3)            # 頭穩、頸子吸震、尾巴慢半拍
            lk = .05 * math.sin(t * .7 + self.ja[i, 1]) * nk ** 2
            setco(o, np.stack([self.B0[:, 0] + lk, y, z + dz], -1))
            o.location, o.rotation_euler = P[i], (0, roll[i], 0)
        setco(self.wings, self.verts(t))

    def ties(self, t):
        P, roll, _ = self.place(t)
        c, s = np.cos(roll), np.sin(roll)
        k = self.tie
        return P + np.stack([k[2] * s, np.full(self.n, k[1]), k[2] * c], -1)


class SwanEngine:
    tstill, t0, dt = 1.52, 1.30, .125

    def __init__(self, parent=None):
        self.root = r = B.empty("engine_root", parent)
        P = C.paint
        self.M = M = dict(wood=B.Bathysphere._wood(), iron=P("se_iron", (.20, .20, .21), .42, .9, scale=14), brass=P("se_brass", (.62, .40, .14), .28, 1, scale=14), lead=P("se_lead", (.16, .165, .175), .55, .7, scale=20),
                          cork=P("se_cork", (.46, .27, .13), .86, scale=42, grime=.5, micro=.8), lea=P("se_lea", (.17, .075, .030), .48, coat=.15, scale=18, micro=.3), dark=P("se_dark", (.030, .026, .024), .5, scale=14),
                          hemp=S.simple("se_hemp", (.42, .33, .20), .85), linen=cloth("se_linen", (.72, .70, .64), .8), red=cloth("se_red", (.30, .022, .020), .68, trim=(.60, .40, .13), stripe=(.52, .30, .07)),
                          hose=cloth("se_hose", (.55, .50, .40), .8), navy=cloth("se_navy", (.020, .050, .15), .72, sheen=.12, trim=(.60, .40, .13)), felt=cloth("se_felt", (.035, .028, .025), .85, sheen=.10),
                          hair=P("se_hair", (.115, .052, .022), .52, scale=60, micro=.5), glow=B.glow("se_flame", (1., .52, .16), 22.), glass=P("se_glass", (.10, .22, .12), .08, coat=1, scale=20))
        self.flock = Flock(r)
        self.eng = e = B.empty("engine", r)
        self._frame(M, e)
        self._man(M, e)
        self._lines(M, r)
        self._drift(r)
        self.update(0)

    # ------------------------------------------------ 木架、滑輪、座位
    def _frame(self, M, e):
        Y0, Z0, W = .30, 1.62, 1.72                                                                                  # 主樑
        self.yoke = (Y0, Z0, W)
        def beam(a, b, r0, r1, seg=8, name="beam"):
            a, b = Vector(a), Vector(b)
            L = (b - a).length
            q = B.empty(name, e, a, b - a)
            C.finish(drum([(0, r0 * .92), (.012, r0), (L * .5, (r0 + r1) * .53), (L - .012, r1), (L, r1 * .92)], seg, [M["wood"]], q), .006, None, 2)
            return q, L
        def band(q, y, r0):
            C.finish(ring(q, [(y - .018, r0 - .004), (y - .018, r0 + .005), (y + .018, r0 + .005), (y + .018, r0 - .004)], M["iron"], 48), .0015, None, 1)
            C.rivets("nl", [((( r0 + .004) * math.cos(a), y, (r0 + .004) * math.sin(a)), (math.cos(a), 0, math.sin(a))) for a in np.linspace(0, TAU, 7)[:-1]], .0055, M["iron"], q)
        q, L = beam((-W, Y0, Z0), (W, Y0, Z0), .050, .050, 24, "yoke")
        for y in (.03, .42, L / 2 - .30, L / 2 + .30, L - .42, L - .03):
            band(q, y, .0525)
        for s in (-1, 1):                                                                                           # A 字側架：從主樑到座板前後
            q1, l1 = beam((s * .42, Y0, Z0), (s * .36, -.30, -.045), .030, .026, 20)
            q2, l2 = beam((s * .42, Y0, Z0), (s * .36, .52, -.415), .030, .026, 20)
            for q_, l_ in ((q1, l1), (q2, l2)):
                band(q_, .06, .031), band(q_, l_ - .06, .027)
            beam((s * .36, -.34, -.045), (s * .36, .40, -.045), .024, .024, 20)
            S_ = [(s * (.42 + .028 * math.cos(a)), Y0 + .10 * (i / 80 - .5), Z0 + .056 * math.sin(a)) for i, a in enumerate(np.linspace(0, TAU * 5, 81))]
            B.tube("lash", [(s * .42 + .052 * (i / 80 - .5) * 2, Y0 + .058 * math.cos(a), Z0 + .058 * math.sin(a)) for i, a in enumerate(np.linspace(0, TAU * 7, 141))], .0065, M["hemp"], e, 8)      # 繩子綁的接頭
            K = np.array(Vector((s * .42, Y0, Z0)).lerp(Vector((s * .36, .52, -.415)), .795))
            B.tube("lash", [(K[0] + .036 * math.cos(a), K[1] + .036 * math.sin(a), K[2] - .03 + .06 * i / 100) for i, a in enumerate(np.linspace(0, TAU * 6, 101))], .0055, M["hemp"], e, 8)
        beam((-.42, .52, -.415), (.42, .52, -.415), .026, .026, 20, "footbar")
        beam((-.42, -.32, -.045), (.42, -.32, -.045), .024, .024, 20)
        for i in range(5):                                                                                          # 座板：五塊木板
            y = -.235 + i * .108
            C.finish(block((0, y, -.014), (.80, .100, .026), [M["wood"]], e, .006), .006, None, 2)
            C.rivets("nl", [((s * .36, y + d, -.001), (0, 0, 1)) for s in (-1, 1) for d in (-.028, .028)], .0055, M["iron"], e)
        cu = fuse([D.sections("cush", [((-.235, -.02, .028), .150, .012, 4), ((-.215, -.02, .032), .180, .026, 4), ((0, -.02, .034), .188, .032, 4), ((.215, -.02, .032), .180, .026, 4), ((.235, -.02, .028), .150, .012, 4)], M["red"], e, 40, 8)], "cushion", .0065, 5, M["red"]) if False else None
        C.finish(block((0, -.02, .022), (.46, .38, .050), [M["navy"]], e, .022), .022, None, 5)
        rest_of([c for c in e.children if c.name.startswith("block")][-1])
        for x in (-.225, .225):
            for y in (-.205, .165):
                for j in range(5):                                                                                 # 墊子的流蘇
                    a = TAU * j / 5
                    B.tube("tas", [(x, y, .02), (x + .016 * math.cos(a) + .02 * np.sign(x), y + .016 * math.sin(a) + .02 * np.sign(y), -.035 - .006 * (j % 2))], .0032, M["brass"], e, 6)
        # 軟木滑輪：一隻鳥一個
        T0 = self.flock.POS
        self.order = np.argsort(np.argsort(T0[:, 0] + .02 * T0[:, 1]))
        self.wh = []
        n = self.flock.n
        for i in range(n):
            x = -W * .95 + 2 * W * .95 * self.order[i] / (n - 1)
            if abs(abs(x) - .42) < .10:
                x += .11 * np.sign(abs(x) - .42 + 1e-6) * np.sign(x)
            y, z = Y0 + .005, Z0 + .118
            for s in (-1, 1):
                C.finish(block((x + s * .026, y, z - .012), (.010, .052, .150), [M["wood"]], e, .005), .005, None, 2)
            q = B.empty("pul", e, (x, y, z), (1, 0, 0))
            q.rotation_mode = "QUATERNION"
            self.wh.append((q, q.rotation_euler.to_quaternion() if False else Vector((1, 0, 0)).to_track_quat("Y", "Z"), x, y, z))
            C.finish(drum([(-.019, .056), (-.013, .058), (-.005, .044), (.005, .044), (.013, .058), (.019, .056)], 48, [M["cork"]], q), .002, None, 2)
            for a in np.linspace(0, TAU, 6)[:-1]:
                drum([(-.0195, .008), (.0195, .008)], 14, [M["dark"]], B.empty("ho", q, (.027 * math.cos(a), 0, .027 * math.sin(a))))
            C.finish(drum([(-.040, .0085), (.040, .0085)], 16, [M["iron"]], q), .001, None, 1)
        # 提燈、酒瓶、小箱子
        self.lan = l = B.empty("lantern", e, (.72, Y0, Z0 - .055))
        B.tube("lh", [(0, 0, 0), (0, 0, -.10)], .004, M["iron"], l, 8)
        B.tube("lr", [(.034 * math.cos(a), 0, -.13 + .034 * math.sin(a)) for a in np.linspace(0, TAU, 33)], .0036, M["brass"], l, 8)
        q = B.empty("lb", l, (0, 0, -.30), (0, 0, 1))
        C.finish(drum([(.075, .060), (.085, .066), (.095, .060), (.135, .022), (.142, .012)], 6, [M["brass"]], q), .002, None, 2)
        C.finish(drum([(-.082, .058), (-.075, .066), (-.062, .066), (-.056, .058)], 6, [M["brass"]], q), .002, None, 2)
        for a in np.linspace(0, TAU, 7)[:-1]:
            bar((.060 * math.cos(a), -.060 * math.sin(a), -.36), (.060 * math.cos(a), -.060 * math.sin(a), -.22), .0042, M["brass"], l, 8)
        drum([(-.056, .017), (-.010, .017), (-.008, .012)], 24, [M["linen"]], q)
        self.fl = drum([(-.004, .004), (.004, .0095), (.018, .0085), (.038, .001)], 16, [M["glow"]], q)
        li = bpy.data.lights.new("lan", "POINT")
        li.energy, li.color, li.shadow_soft_size, li.specular_factor = 9, (1., .62, .28), .04, .3
        lo = bpy.data.objects.new("lan", li)
        bpy.context.scene.collection.objects.link(lo)
        lo.parent, lo.location, self.li = l, (0, 0, -.27), li
        c = B.empty("chest", e, (-.285, -.13, .055))                                                                 # 小首飾箱
        c.rotation_euler.z = .25
        C.finish(block((0, 0, 0), (.17, .12, .095), [M["wood"]], c, .005), .005, None, 2)
        lid = drum([(-.085, .060), (.085, .060)], 40, [M["wood"]], B.empty("lid", c, (0, 0, .044), (1, 0, 0)))
        C.finish(lid, .003, None, 2)
        for x in (-.062, 0, .062):
            C.finish(ring(B.empty("cb", c, (x, 0, .044), (1, 0, 0)), [(-.008, .060), (-.008, .0635), (.008, .0635), (.008, .060)], M["brass"], 48), .001, None, 1)
            C.finish(block((x, .061, -.002), (.016, .004, .092), [M["brass"]], c, .001), .001, None, 1)
        C.finish(block((0, .066, .036), (.030, .008, .036), [M["iron"]], c, .003), .003, None, 2)
        q = B.empty("bot", e, (.305, -.16, .0), (0, 0, 1))
        C.finish(drum([(0, .040), (.006, .046), (.115, .046), (.150, .030), (.170, .0165), (.215, .0155), (.222, .019), (.232, .019)], 40, [M["glass"]], q), .002, None, 2)
        drum([(.225, .0135), (.252, .0145)], 20, [M["cork"]], q)
        for y in (.03, .10):
            C.finish(ring(q, [(y - .008, .046), (y - .008, .050), (y + .008, .050), (y + .008, .046)], M["lea"], 40), .001, None, 1)

    # ------------------------------------------------ 人（17 世紀旅人；臉是泛用造型，不像任何真人）
    def _man(self, M, e):
        T, d = D.sections, S.simple("tmp", (.1, .1, .1), .5)
        m = self.man = B.empty("man", e, (0, -.02, .055))
        # 上衣：軀幹＋兩袖一張皮；下襬有垂片
        parts = [T("t", [((0, -.01, .02), .150, .120, 2.3), ((0, -.01, .12), .152, .124, 2.4), ((0, .000, .24), .150, .116, 2.4), ((0, .006, .38), .176, .128, 2.5), ((0, .000, .49), .172, .112, 2.4), ((0, -.004, .555), .095, .085, 2.1), ((0, -.004, .59), .070, .072, 2)], d, m)]
        self.wr = {}
        for s in (-1, 1):
            sh, el, wr = np.array([s * .175, -.004, .475]), np.array([s * .300, .060, .255]), np.array([s * .205, .320, .335])
            self.wr[s] = (wr, wr - el)
            self.grip = getattr(self, "grip", {})
            P = B.spline([sh * [.5, 1, 1], sh, sh * .45 + el * .55, el, el * .5 + wr * .5, wr], 40)
            R = S.curve([0, .18, .32, .50, .62, .80, 1.], [.060, .078, .082, .064, .058, .050, .040])(np.linspace(0, 1, 40))
            parts.append(B.tube("arm", P, list(R), d, m, 28))
        o = fuse(parts, "doublet", .0060, 9, M["red"])
        V, N = coords(o), normals(o)
        x, y, z = V.T
        w = S.fbm(V, 11, 5, 3)
        arm = S.smooth(np.abs(x), .165, .200)
        h = .0105 * puff(z * 60 + np.abs(x) * 34 + y * 24 + 2.6 * w) * arm + .0050 * puff(z * 70 + 1.8 * w) * np.exp(-((z - .17) / .05) ** 2) * (1 - arm) + .0028 * puff(np.abs(x) * 60 - z * 18 + 2 * w) * (1 - arm)
        S.paint_attr(o, "crease", .85 * S.smooth(-h, .0006, .0034))
        S.paint_attr(o, "stripe", (1 - arm) * S.smooth(np.sin(np.arctan2(x, y) * 15), .72, .90) * S.smooth(z, .03, .06))
        S.paint_attr(o, "trim", np.maximum(np.exp(-(x / .007) ** 2) * (y > 0) * (1 - arm), 0))
        setco(o, V + N * h[:, None])
        rest_of(o, V)
        C.rivets("btn", [((0, float(np.max(V[(np.abs(x) < .012) & (np.abs(z - q) < .008)][:, 1])) + .001, q), (0, 1, .1)) for q in np.arange(.09, .52, .036)], .0088, M["brass"], m, 16)
        for j in range(12):                                                                                         # 下襬垂片
            a = TAU * (j + .5) / 12
            q = B.empty("tab", m, (.158 * math.sin(a), -.01 + .130 * math.cos(a), .045), (math.sin(a), math.cos(a), .35))
            C.finish(block((0, .004, 0), (.074, .008, .074), [M["red"]], q, .006), .006, None, 2)
        B.tube("belt", [(.157 * math.sin(a), -.010 + .131 * math.cos(a), .098) for a in np.linspace(0, TAU, 61)], .0115, M["lea"], m, 10)
        C.finish(block((0, .128, .098), (.044, .012, .038), [M["brass"]], m, .004), .004, None, 2)
        # 燈籠褲＋長襪＋鞋
        parts = [T("p", [((0, -.02, -.012), .150, .118, 2.6), ((0, -.02, .05), .160, .128, 2.5), ((0, -.01, .10), .140, .112, 2.3)], d, m)]
        self.shin = []
        for s in (-1, 1):
            kn = np.array([s * .135, .395, .070])
            P = B.spline([(s * .085, .02, .045), (s * .110, .17, .062), (s * .130, .32, .072), kn, kn + [0, .035, -.045]], 36)
            R = S.curve([0, .25, .55, .78, .92, 1.], [.092, .108, .112, .090, .066, .056])(np.linspace(0, 1, 36))
            parts.append(B.tube("th", P, list(R), d, m, 32))
        o = fuse(parts, "breeches", .0065, 8, M["navy"])
        V, N = coords(o), normals(o)
        x, y, z = V.T
        ang = np.arctan2(z - .068, np.abs(x) - .120)
        h = .0085 * puff(ang * 5.5 + 2.0 * S.fbm(V, 9, 8, 3) + 1) * S.smooth(y, .08, .16) + .0045 * puff(y * 60 + 2 * S.fbm(V, 9, 3, 3)) * S.smooth(-y, -.16, -.06)
        S.paint_attr(o, "crease", .8 * S.smooth(-h, .001, .005))
        setco(o, V + N * h[:, None])
        rest_of(o, V)
        for s in (-1, 1):
            q = B.empty("shin", m, (s * .135, .408, .050))
            P = B.spline([(0, .012, .015), (0, .026, -.055), (0, .016, -.150), (0, .002, -.260), (0, .000, -.345), (0, .004, -.390)], 40)
            R = S.curve([0, .15, .36, .62, .84, 1.], [.046, .049, .056, .044, .033, .036])(np.linspace(0, 1, 40))
            o = B.tube("stock", P, list(R + .0010 * np.sin(np.arange(40) * 1.9)), M["hose"], q, 28)
            rest_of(o)
            B.tube("garter", [(.053 * math.cos(a), .020 + .053 * math.sin(a), -.018) for a in np.linspace(0, TAU, 41)], .0085, M["brass"], q, 10)
            for g in (-1, 1):                                                                                        # 吊襪帶的蝴蝶結
                B.tube("bow", [(s * .055 + .004, .020 + g * (.030 * math.sin(a)), -.018 + .016 * math.sin(2 * a)) for a in np.linspace(0, math.pi, 25)], .0055, M["brass"], q, 8)
            sh_ = fuse([T("shoe", [((0, -.052, -.418), .026, .026, 2.4), ((0, -.030, -.414), .036, .036, 2.5), ((0, .030, -.418), .040, .034, 2.6), ((0, .100, -.428), .045, .025, 2.7), ((0, .160, -.432), .042, .020, 2.8), ((0, .190, -.434), .028, .014, 2.4)], d, q, 40, 8),
                        T("shoe2", [((0, -.004, -.420), .038, .044, 2.2), ((0, -.002, -.380), .040, .046, 2.1), ((0, .000, -.352), .039, .043, 2)], d, q, 36, 8)], "shoe", .0045, 6, M["lea"])
            C.finish(block((0, .068, -.4555), (.082, .250, .010), [M["dark"]], q, .004), .004, None, 2)
            C.finish(block((0, -.030, -.471), (.062, .058, .030), [M["dark"]], q, .005), .005, None, 2)
            C.finish(block((0, .074, -.392), (.050, .034, .008), [M["brass"]], q, .003), .003, None, 2)
            block((0, .074, -.387), (.030, .017, .006), [M["dark"]], q, .001)
            self.shin.append((q, s))
        # 頭（在襞襟上面轉）
        hd = self.hd = B.empty("head", m, (0, .000, .600))
        off = np.array([0, -.004, -.600 - .02])
        mv = lambda st: [((a[0], a[1], a[2] - .620), *b) for a, *b in st]  # noqa: E731
        parts = [T("neck", mv([((0, -.006, .55), .056, .058, 2), ((0, .004, .60), .056, .060, 2), ((0, .012, .68), .058, .070, 2)]), d, hd),
                 T("head", mv([((0, .022, .615), .030, .030, 2), ((0, .024, .640), .054, .074, 2.1), ((0, .018, .685), .069, .094, 2.1), ((0, .010, .740), .076, .100, 2.05), ((0, .002, .800), .077, .101, 2), ((0, -.006, .845), .062, .082, 2), ((0, -.010, .872), .030, .040, 2)]), d, hd),
                 T("nose", mv([((0, .100, .758), .009, .012, 2), ((0, .113, .738), .0115, .015, 2), ((0, .122, .718), .0155, .017, 2.1), ((0, .112, .705), .014, .012, 2)]), d, hd, 28, 8)]
        for s in (-1, 1):
            parts.append(T("ear", mv([((s * .073, .002, .765), .008, .012, 2), ((s * .080, .000, .745), .009, .017, 2), ((s * .076, .006, .715), .007, .010, 2)]), d, hd, 20, 6))
        o = fuse(parts, "face", .0036, 6, D.FreeDiver._skin())
        V, N = coords(o), normals(o)
        x, y, z = V[:, 0], V[:, 1], V[:, 2] + .620
        g = lambda cx, cz, wx, wz: np.exp(-(((np.abs(x) - cx) / wx) ** 2 + ((z - cz) / wz) ** 2))  # noqa: E731
        f = S.smooth(y, .045, .075)
        h = f * (.0075 * g(.028, .770, .020, .0065) - .0105 * g(.031, .752, .0145, .0085) + .0060 * g(.045, .722, .017, .013) - .0035 * g(.026, .706, .006, .012) + .0060 * g(0, .6890, .021, .0050) + .0070 * g(0, .6785, .018, .0055) - .0045 * g(0, .6840, .024, .0020) - .0025 * g(0, .800, .030, .004) + .0030 * g(.0125, .714, .006, .006))
        h += .0006 * S.fbm(V, 60, 3, 3)
        setco(o, V + N * h[:, None])
        rest_of(o, np.c_[V[:, 0], V[:, 1], z])
        S.paint_attr(o, "panel", np.zeros(len(V)))
        ew, iris = C.paint("se_eye", (.62, .60, .56), .10, coat=1, scale=60, grime=.1, micro=0), C.paint("se_iris", (.035, .022, .014), .06, coat=1, scale=60, micro=0)
        skin = o.data.materials[0]
        VF = coords(o)

        def fy(a, b):                                                                                                  # 臉的表面：眼睛、眉毛照量到的放，不用猜
            k = VF[(VF[:, 1] > .03) & (np.abs(VF[:, 0] - a) < .010) & (np.abs(VF[:, 2] - b) < .010)]
            w = np.exp(-(np.hypot(k[:, 0] - a, k[:, 2] - b) / .003) ** 2) + 1e-9
            return float((k[:, 1] * w).sum() / w.sum())
        for s in (-1, 1):
            c = Vector((s * .031, fy(s * .031, .131) - .0058, .131))
            for r_, dy, mt in ((.0130, 0, ew), (.0066, .0076, iris)):
                bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=r_, location=(0, 0, 0))
                q = bpy.context.object
                q.parent, q.location = hd, c + Vector((0, dy, -.0004))
                q.data.materials.append(mt)
                q.data.polygons.foreach_set("use_smooth", [True] * len(q.data.polygons))
            for up_, a0 in ((1, .34), (-1, .52)):                                                                        # 上下眼皮
                P = [(c.x + .0142 * math.cos(a), c.y + .0142 * math.sin(a) * math.cos(a0) * .98, c.z + up_ * .0142 * math.sin(a) * math.sin(a0) + .0008) for a in np.linspace(.10, math.pi - .10, 22)]
                B.tube("lidm", P, [.0026 * math.sin(math.pi * (.08 + .84 * i / 21)) ** .5 for i in range(22)], skin, hd, 10)
            for j in range(26):                                                                                          # 眉毛：一根根
                u = j / 25
                bx, bz = s * (.012 + .038 * u), .1535 + .0055 * math.sin(math.pi * u * .8)
                p = Vector((bx, fy(bx, bz) + .0008, bz))
                B.tube("brow", [p, p + Vector((s * .0060, .0004, .0040 - .005 * u)), p + Vector((s * .0125, -.0032, .0035 - .008 * u))], [.0019, .0017, .0006], M["hair"], hd, 5)
        self._hair(M, hd)
        # 襞襟：一圈 8 字形的褶
        n, k = 26, 560
        G = []
        A = np.linspace(0, TAU, k, endpoint=False)
        for r_, am in ((.066, .012), (.070, .020), (.120, .025), (.152, .026), (.156, .024)):
            G.append(np.stack([(r_ + .004 * np.cos(A * n * 2)) * np.sin(A), .004 + (r_ * 1.02 + .004 * np.cos(A * n * 2)) * np.cos(A), .612 + am * np.sin(A * n) - .10 * (r_ - .07) + .02 * (r_ - .07) / .08 * -np.cos(A)], -1))
        o = S.mesh("ruff", np.concatenate(G), [(i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j) for i in range(4) for j in range(k)], M["linen"], m)
        q = o.modifiers.new("t", "SOLIDIFY")
        q.thickness, q.offset = .0022, 0
        # 手：握著韁繩
        gl = D.FreeDiver._skin()
        for s in (-1, 1):
            wr, dr = self.wr[s]
            q = B.empty("hand", m)
            fwd = Vector((-s * .30, .95, .05)).normalized()
            bk = Vector((s * .10, .0, 1.))
            x_ = fwd.cross(bk).normalized()
            q.matrix_basis = Matrix.Translation(Vector(wr) + fwd * .012) @ Matrix((x_, fwd, x_.cross(fwd))).transposed().to_4x4() @ (Matrix.Identity(4) if s < 0 else Matrix.Scale(-1, 4, (1, 0, 0)))
            D.FreeDiver._hand(self, q, gl, -1)
            G_ = q.matrix_basis
            self.grip[s] = (G_ @ Vector((0, .080, -.024)), (Vector((1, 0, 0)) * (1 if (G_.to_3x3() @ Vector((1, 0, 0))).x * s > 0 else -1)).copy(), G_.to_3x3())
            ax = Vector(dr).normalized()
            cu = B.empty("cuff", m, Vector(wr) - ax * .020, ax)
            K = []
            A = np.linspace(0, TAU, 140, endpoint=False)
            for yy, r_ in ((-.055, .064), (-.050, .068), (.012, .049), (.022, .046)):
                K.append(np.stack([(r_ + .0035 * np.sin(A * 14) * (r_ > .05)) * np.cos(A), np.full(140, yy) + .004 * np.sin(A * 14 + 1) * (yy < 0), (r_ + .0035 * np.sin(A * 14) * (r_ > .05)) * np.sin(A)], -1))
            o = S.mesh("cuff", np.concatenate(K), [(i * 140 + j, i * 140 + (j + 1) % 140, (i + 1) * 140 + (j + 1) % 140, (i + 1) * 140 + j) for i in range(3) for j in range(140)], M["linen"], cu)
            k_ = o.modifiers.new("t", "SOLIDIFY")
            k_.thickness, k_.offset = .003, 0
        # 披風：每格重算
        self.cn, self.cm = 46, 40
        self.cloak = S.mesh("cloak", self._cloakv(0.), [(i * self.cm + j, i * self.cm + j + 1, (i + 1) * self.cm + j + 1, (i + 1) * self.cm + j) for i in range(self.cn - 1) for j in range(self.cm - 1)], M["navy"], m)
        U, W_ = np.meshgrid(np.linspace(0, 1, self.cn), np.linspace(-1, 1, self.cm), indexing="ij")
        rest_of(self.cloak, np.stack([W_.ravel() * .6, U.ravel() * 1.1, 0 * U.ravel()], -1))
        S.paint_attr(self.cloak, "trim", np.maximum(S.smooth(U, .945, .955) * (1 - S.smooth(U, .975, .985)), S.smooth(np.abs(W_), .93, .94) * (1 - S.smooth(np.abs(W_), .97, .98))).ravel())
        q = self.cloak.modifiers.new("t", "SOLIDIFY")
        q.thickness, q.offset = .005, 0
        for s in (-1, 1):
            C.finish(drum([(0, .018), (.006, .018), (.011, .012), (.014, .006)], 28, [M["brass"]], B.empty("clasp", m, (s * .100, .100, .520), (s * .35, 1, .5))), .001, None, 2)
        B.tube("chain", B.spline([(-.100, .108, .520), (-.05, .135, .490), (0, .143, .480), (.05, .135, .490), (.100, .108, .520)], 30), [.0040 + .0016 * (i % 2) for i in range(30)], M["brass"], m, 8)

    def _hair(self, M, hd):
        """頭髮到領口、八字鬍、山羊鬍：一束一束的髮絲管子。帽子：高頂寬邊、帽帶、扣、羽毛。"""
        rng = np.random.default_rng(4)
        V, F, n0 = [], [], 0

        def lock(P, r0, seg=6):
            nonlocal n0
            P = B.spline(P, 10)
            R = r0 * np.sqrt(np.clip(1 - np.linspace(0, 1, 10) ** 2.4, .02, 1))
            v = P[:, None] + (B.Bathysphere._tv(P, 1., seg).reshape(10, seg, 3) - P[:, None]) * R[:, None, None]
            V.append(v.reshape(-1, 3))
            F.extend((n0 + i * seg + k, n0 + i * seg + (k + 1) % seg, n0 + (i + 1) * seg + (k + 1) % seg, n0 + (i + 1) * seg + k) for i in range(9) for k in range(seg))
            n0 += 10 * seg
        for i in range(420):                                                                                         # 兩側和後腦
            a = rng.uniform(1.25, TAU - 1.25)
            z0, L = rng.uniform(.125, .195), rng.uniform(.11, .17)
            k = rng.uniform(1.0, 1.10)
            p = np.array([.080 * math.sin(a) * k, .100 * math.cos(a) * k + .002, z0])
            o = np.array([math.sin(a), math.cos(a), 0])
            lock([p - o * .008, p + o * .010 + [0, 0, -L * .35], p + o * (.016 + .010 * rng.random()) + [.012 * math.sin(i), 0, -L * .75], p + o * (.006 + .022 * rng.random()) + [.010 * math.sin(i * 2), 0, -L]], rng.uniform(.0030, .0058))
        for s in (-1, 1):
            for i in range(46):                                                                                      # 八字鬍，尾端往上翹
                u, w = rng.random(), rng.uniform(-1, 1)
                p = np.array([s * (.002 + .012 * u), .1165 - .004 * u, .0795 + .0045 * w])
                lock([p, p + [s * .014, .004, -.004 + .002 * w], p + [s * .030, -.004, -.006 + .003 * w], p + [s * .046, -.014, .003 + .005 * w]], rng.uniform(.0012, .0021), 5)
        for i in range(170):                                                                                         # 山羊鬍
            x = rng.normal(0, .0115)
            z = .045 - rng.uniform(0, .026)
            p = np.array([x, .1105 - 9 * x * x - .22 * (.045 - z), z])
            L = rng.uniform(.030, .050)
            lock([p - [0, .004, 0], p + [x * .1, .010, -L * .35], p + [-x * .25, .012, -L * .75], p + [-x * .7, .008 + rng.uniform(-.003, .003), -L]], rng.uniform(.0013, .0024), 5)
        S.mesh("hair", np.concatenate(V), F, M["hair"], hd, rest=False)
        h = self.hat = B.empty("hat", hd, (0, -.006, .182))
        h.rotation_euler = (.10, .05, 0)
        nu, nv = 26, 120
        prof = [(.080, -.012), (.083, .000), (.110, .000), (.150, .003), (.188, .010), (.194, .013), (.188, .016), (.150, .009), (.110, .008), (.094, .012), (.090, .030), (.086, .070), (.081, .110), (.077, .138), (.070, .150), (.040, .154), (.001, .153)]
        A = np.linspace(0, TAU, nv, endpoint=False)
        G = []
        for r_, z in prof:
            b = np.clip((r_ - .095) / .10, 0, 1)
            G.append(np.stack([r_ * np.sin(A) * .98, r_ * np.cos(A) * 1.12, z + b * (.050 * np.abs(np.sin(A)) ** 1.6 - .020 * np.cos(A) + .006 * np.sin(3 * A + 1)) - .012 * (z > .14) * np.cos(A)], -1))
        o = S.mesh("hat", np.concatenate(G), [(i * nv + j, i * nv + (j + 1) % nv, (i + 1) * nv + (j + 1) % nv, (i + 1) * nv + j) for i in range(len(prof) - 1) for j in range(nv)], M["felt"], h)
        o.modifiers.new("s", "SUBSURF").render_levels = 1
        B.tube("hband", [(.0935 * math.sin(a) * .98, .0935 * math.cos(a) * 1.12, .027) for a in A] + [(0, .0935 * 1.12, .027)], .0085, M["red"], h, 10)
        rest_of([c for c in h.children if c.name.startswith("hband")][0])
        C.finish(block((0, .108, .028), (.036, .008, .030), [M["brass"]], h, .003), .003, None, 2)
        # 帽羽：一支大的彎羽，羽枝分開
        self.pl0 = np.array([.080, -.010, .030])
        self.plume = S.mesh("plume", self._plumev(0.), self.plF, self.flock.fm, h, rest=False)
        nb = len(self.plF)
        self.plume.data.attributes.new("fu", "FLOAT", "POINT").data.foreach_set("value", np.tile([.5, .5, .9, .9], nb).astype("f"))
        self.plume.data.attributes.new("fv", "FLOAT", "POINT").data.foreach_set("value", np.full(nb * 4, .4, "f"))
        self.plume.data.attributes.new("fid", "FLOAT", "POINT").data.foreach_set("value", np.zeros(nb * 4, "f"))

    def _plumev(self, t):
        n = 130
        u = np.linspace(0, 1, n)
        a = 1.05 - 2.3 * u + .12 * np.sin(t * 6.1 - 3 * u) * u + .07 * np.sin(t * 9.7 - 5 * u) * u                      # 弧線：往上再往後垂
        step = .34 / n
        P = self.pl0 + np.cumsum(np.stack([.18 * np.ones(n), -np.cos(a) * 1., np.sin(a)], -1) * step, 0)
        T = unit(np.gradient(P, axis=0))
        X = unit(np.cross(T, [1., 0, .2]))
        Q = []
        for s in (-1, 1):
            L = .052 * np.sin(math.pi * np.clip(.10 + .88 * u, 0, 1)) ** .7 * (1 + .12 * np.sin(np.arange(n) * 2.4))
            d = unit(X * s + T * .75 + np.array([.10, 0, -.35]) * u[:, None])
            tip = P + d * L[:, None] + np.array([0, -.012, -.010]) * u[:, None] * np.sin(t * 8 - 4 * u + s)[:, None] * .5
            Q.append(np.stack([P - T * .0017, P + T * .0017, tip + T * .0004, tip - T * .0004], 1))
        G = np.concatenate(Q).reshape(-1, 3)
        self.plF = [(i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 3) for i in range(len(G) // 4)]
        return G

    _hz_dummy = 0.

    def _cloakv(self, t):
        U, W = np.meshgrid(np.linspace(0, 1, self.cn), np.linspace(-1, 1, self.cm), indexing="ij")
        a = W * 1.75                                                                                                  # 上緣沿肩膀一圈
        x0, y0, z0 = .205 * np.sin(a), -.010 - .118 * np.cos(a), .535 - .045 * np.abs(np.sin(a)) ** 2
        L = 1.02 * U
        fall = 1.15 - .55 * U + .16 * np.sin(t * 2.1 - 2.2 * U)                                                      # 往後飄：離肩越遠越平
        out = .055 + .30 * U
        x = x0 + W * out * U * .9 + .035 * U * np.sin(t * 2.7 - 4 * U + W * 2)
        ph = W * 11.5 + .9 * np.sin(W * 3 + 1) + 1.3 * U
        fold = (.012 + .058 * U) * np.sin(ph - t * 1.3 * 0 + .55 * np.sin(t * 2.4 - 3.4 * U)) + .030 * U ** 1.3 * np.sin(t * 5.2 - 7.5 * U + W * 2.2)
        y = y0 - L * (.30 + .62 * S.smooth(U, 0, .8)) - fold * np.cos(fall) * .4
        z = z0 - L * np.cos(np.clip(1.2 - fall, -1, 1.5)) * .62 * (1 - .42 * U) + fold * .9 - .03 * U
        z = np.where(U < .12, z + 0, z)
        return np.stack([x, y, z], -1).reshape(-1, 3)

    # ------------------------------------------------ 繩子
    def _lines(self, M, r):
        n = self.flock.n
        Z = np.stack([np.zeros(50), np.zeros(50), np.linspace(0, 1, 50)], -1)
        self.ln = [B.rope("line", Z, .0062, M["hemp"], r, 3, .045, 5)[1] for _ in range(n)]
        self.dn = [B.rope("dn", Z, .0052, M["hemp"], r, 3, .045, 5)[1] for _ in range(n)]
        self.wt = []
        for i in range(n):
            q = B.empty("wt", r)
            q.rotation_mode = "QUATERNION"
            C.finish(drum([(-.052, .024), (-.046, .029), (.020, .027), (.040, .014), (.052, .010)], 32, [M["lead"]], B.empty("wa", q, (0, 0, -.052), (0, 0, 1))), .003, None, 2)
            B.tube("we", [(.010 * math.cos(a), 0, .006 + .010 * math.sin(a)) for a in np.linspace(0, TAU, 25)], .0030, M["iron"], q, 8)
            self.wt.append(q)
        self.rein = [B.tube("rein", Z[:40], .0062, M["lea"], r, 8) for _ in range(2)]

    def _drift(self, r):
        """掉下來的羽毛：往後飄、翻轉；掠過去才看得出在前進。"""
        rng = np.random.default_rng(15)
        self.dq = rng.random((26, 6))
        U, W = np.meshgrid(np.linspace(0, 1, 9), np.linspace(-1, 1, 5), indexing="ij")
        P = np.stack([.020 * np.sqrt(np.clip(1 - ((U - .55) / .56) ** 2, .02, 1)) * W, .15 * (U - .5), .022 * (2 * U - 1) ** 2 - .004 * W ** 2], -1)
        me = S.mesh("fl", P.reshape(-1, 3), [(a * 5 + b, a * 5 + b + 1, a * 5 + b + 6, a * 5 + b + 5) for a in range(8) for b in range(4)], self.flock.fm, r, rest=False)
        for nm, v in (("fu", U), ("fv", W), ("fid", 0 * U)):
            me.data.attributes.new(nm, "FLOAT", "POINT").data.foreach_set("value", v.astype("f").ravel())
        self.fl_ = [me]
        for _ in range(25):
            o = bpy.data.objects.new("fl", me.data)
            bpy.context.scene.collection.objects.link(o)
            o.parent = r
            self.fl_.append(o)

    # ------------------------------------------------ 每格
    def engine_mat(self, t):
        return Matrix.Translation((.07 * math.sin(t * 1.1), .09 * math.sin(t * 1.7 + 1), .085 * math.sin(t * 2.1))) @ Matrix.Translation((0, .3, 1.6)) @ Matrix.Rotation(.055 * math.sin(t * 1.5 + .6), 4, "Y") @ Matrix.Rotation(.095 * math.sin(t * 1.7) - .03, 4, "X") @ Matrix.Translation((0, -.3, -1.6))

    def update(self, t):
        fk = self.flock
        fk.update(t)
        E = self.engine_mat(t)
        self.eng.matrix_basis = E
        tie = fk.ties(t)
        p, en = fk.drive(t)
        tie0 = fk.ties(0.)
        q = np.linspace(0, 1, 50)
        from mathutils import Quaternion
        for i in range(fk.n):
            wh, q0, x, y, z = self.wh[i]
            a = E @ Vector((x, y + .012, z + .046))
            b = Vector(tie[i])
            L = (b - a).length
            pay = L - 0.                                                                                             # 鳥往前拉 → 繩子走過滑輪 → 配重上升
            L0 = (Vector(tie0[i]) - Vector((x, y + .012, z + .046))).length
            wh.rotation_quaternion = q0 @ Quaternion((0, 1, 0), (pay - L0) / .046)
            sag = .030 * (1.15 - en[i])
            u = np.stack([.010 * en[i] * np.sin(TAU * q) * math.sin(t * 23 + i) * (np.sin(math.pi * q)), 0 * q, -sag * np.sin(math.pi * q)], -1)
            P = np.array(a)[None] * (1 - q)[:, None] + np.array(b)[None] * q[:, None] + u
            self.ln[i](P)
            c = E @ Vector((x, y - .046, z))
            ld = .62 + .10 * (i % 3) - (pay - L0)
            th, ps = .13 * math.sin(t * 1.9 + i * 1.7) + .05, .10 * math.sin(t * 1.6 + i)
            dv = Vector((math.sin(ps), -math.sin(th), -math.cos(th))).normalized()
            q_ = q[:, None]
            P = np.array(c)[None] + np.array(dv)[None] * q_ * ld + np.stack([0 * q, .020 * np.sin(math.pi * q) * math.sin(t * 1.9 + i * 1.7 + 1), 0 * q], -1)
            self.dn[i](P)
            self.wt[i].location = P[-1]
            self.wt[i].rotation_quaternion = (-dv).to_track_quat("Z", "Y")
        self.man.rotation_euler = (-.04 + .055 * math.sin(t * 1.7 - .7), .035 * math.sin(t * 1.5), 0)                      # 先轉人再算韁繩，不然會用到上一格的角度，繩子從拳頭下面經過
        Em = E @ Matrix.Translation(self.man.location)
        for k, s in enumerate((-1, 1)):
            c, ox, G3 = self.grip[s]                                                                                 # 韁繩：木樑 → 外側進拳頭 → 沿握把方向穿過 → 內側露出一截垂下
            o = (G3 @ ox).normalized()
            m = Em @ self.man.rotation_euler.to_matrix().to_4x4()
            h = [m @ (c + o * q) for q in (.085, .040, 0., -.045)]
            b = E @ Vector((s * .60, self.yoke[0] + .05, self.yoke[1] - .02))
            sw = .015 * math.sin(t * 3 + s)
            tail = [h[3] + Vector((-s * .030, .010, -.045)), h[3] + Vector((-s * .035 + sw, .015, -.13)), h[3] + Vector((-s * .030 + sw * 2, .010, -.20))]
            q = np.linspace(0, 1, 25)[:-1, None]                                                                     # 上段拉直（微微下垂、會抖），下段穿過拳頭；點距差太多的曲線會繞出大圈，所以分兩段
            P = np.concatenate([np.array(b) * (1 - q) + np.array(h[0]) * q + np.array([.02 * s, .02, -.045 + sw]) * np.sin(math.pi * q), B.spline(h + tail, 16)])
            for _ in range(5):                                                                                       # 進拳頭的折角磨圓
                P[1:-1] = P[1:-1] * .5 + (P[:-2] + P[2:]) * .25
            setco(self.rein[k], B.Bathysphere._tv(P, .0062, 8))
        self.hd.rotation_euler = (.10 + .05 * math.sin(t * .9), .03 * math.sin(t * .8), -.16 + .30 * math.sin(t * .75 + .5))
        for o, s in self.shin:
            o.rotation_euler = (.06 * math.sin(t * 1.7 + (1.2 if s > 0 else 0)) + .05, .03 * math.sin(t * 1.3 + s), 0)
        setco(self.cloak, self._cloakv(t))
        setco(self.plume, self._plumev(t))
        self.lan.rotation_euler = (.30 * math.sin(t * 2.3 - .9) - .06, .20 * math.sin(t * 2.0), 0)
        fk_ = 1 + .10 * math.sin(t * 17) + .08 * math.sin(t * 27 + 1)
        self.fl.scale = (1, fk_, 1)
        self.li.energy = 9 * (.9 + .1 * fk_)
        R = self.dq
        for i, o in enumerate(self.fl_):
            yy = 6.5 - ((R[i, 0] + t / (3.2 + 1.8 * R[i, 1])) % 1) * 13.5
            o.location = ((R[i, 2] - .5) * 8.5 + .25 * math.sin(t * 1.4 + i), yy, -1.6 + 5.6 * R[i, 3] + .18 * math.sin(t * 1.9 + i * 2))
            o.rotation_euler = (t * (1.2 + 1.5 * R[i, 4]) + i, .8 * math.sin(t * 1.3 + i), i + .6 * math.sin(t * .9 + i))


VIEWS = {"SwanEngine": [((9.4, 6.6, 2.6), (0, 2.1, 2.05), 31), ((.42, 1.95, .98), (.0, .03, .66), 46), ((3.1, 5.2, 2.65), (.35, 3.3, 2.45), 40), ((4.6, -4.3, 1.5), (-.1, 1.5, 1.75), 27)]}
MVIEW = {"SwanEngine": ((9.6, 6.2, 2.4), (0, 2.1, 2.05), 30)}

if __name__ == "__main__" and "--" in sys.argv:
    V_.VIEWS.update(VIEWS)
    V_.MVIEW.update(MVIEW)
    V_.SUN["SwanEngine"], V_.SUNE["SwanEngine"], V_.FILL["SwanEngine"], V_.STRIP["SwanEngine"] = (.86, .22, .46), 3.6, 800, 160
    V_.DRIFT["SwanEngine"] = (0, 0, 0)
    V_.EARTH["SwanEngine"] = ((-70, -64, -52), 40)
    V_.MOON["SwanEngine"] = ((-34, 60, 22), 8)
    V_.SwanEngine = SwanEngine
    av = sys.argv[sys.argv.index("--") + 1:]
    V_._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
