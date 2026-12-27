"""威爾斯《世界大戰》（1898）的火星戰鬥機器，將近 100 呎（30.48 m）。照原著文字自己設計，不照任何電影或插畫：
「三腳架上的一大團機器」「架在高蹺上的鍋爐」、會轉來轉去像人頭的黃銅頭罩、垂下來叮噹甩動的分節鋼索觸手（有一條捲著一棵小松樹）、
一隻手臂提著金屬匣，匣上有漏斗（熱線）；肢體的關節噴出綠煙；大步走時整台會歪向一邊、兩隻腳同時離地。
    import craft_tripod as T; a = T.Tripod(parent=None); a.update(t)      # +Y 前進，腳底 z=0，公尺；地面以 a.speed 往 −Y 捲
試片：blender -b --factory-startup -noaudio -P craft_tripod.py -- Tripod 輸出資料夾 check+still+motion [寬]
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
import craft_subs as B  # noqa: E402
from craft_giants import Nodes, V3, flat, ik2, obj, ss  # noqa: E402

TAU = C.TAU
TOP = 30.48


def metal(name, col, dark, rough=.30, patina=None, scale=1., oily=.6):
    """老機器的亮金屬：每塊板深淺不同（tone）、縫邊積垢、往下流的油痕、摸亮的地方較亮。"""
    k = Nodes(name)
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    big, run, fine = k.noise(oc, .55 * scale, 6, .6), k.noise(oc, 2.2 * scale, 7, .66, (1, 1, .10)), k.noise(oc, 9 * scale, 6, .62)
    c = k.mix(k.attr("tone"), col, tuple(x * .70 for x in col))
    c = k.mix(k.rng(run, .50, .74, 0, oily), c, dark)
    c = k.mix(k.rng(big, .52, .72, 0, .45), c, tuple(x * .55 for x in col))
    if patina:
        c = k.mix(k.math("MULTIPLY", k.rng(fine, .54, .68), k.rng(big, .40, .62, 0, .8)), c, patina)
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Metallic"].default_value = .92
    k.put(k.b.inputs["Roughness"], k.math("ADD", k.rng(fine, .3, .7, rough - .08, rough + .12), k.rng(run, .5, .75, 0, .22)))
    k.put(k.b.inputs["Normal"], k.bump(fine, .10, .02, k.bump(big, .16, .10)))
    return k.m


def tone(o, seed=0):
    """每個相連的板塊給一個深淺（面板做完後呼叫）。"""
    rng = np.random.default_rng(seed)
    me = o.data
    at = me.attributes.new("tone", "FLOAT", "FACE")
    n = len(me.polygons)
    c = np.empty(n * 3)
    me.polygons.foreach_get("center", c)
    c = c.reshape(-1, 3)
    return rng, at, c


def lathe(name, prof, seg, mats, parent, rows=None, cols=0, gap=.03, lift=.03, seed=1, stag=True):
    """繞 Z 的旋轉體，prof＝[(半徑, z)]。rows＝面板橫向分界（prof 的序號），cols＝一圈幾塊；回傳物件。"""
    V = [(r * math.cos(TAU * k / seg), r * math.sin(TAU * k / seg), z) for r, z in prof for k in range(seg)]
    F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(prof) - 1) for k in range(seg)]
    F += [tuple(reversed(range(seg))), tuple(range((len(prof) - 1) * seg, len(prof) * seg))]
    o = obj(name, V, F, mats[0])
    for m in mats[1:]:
        o.data.materials.append(m)
    o.parent = parent
    rng = np.random.default_rng(seed)
    if rows:
        zs = [prof[i][1] for i in rows]

        def key(c, n):
            row = sum(1 for z in zs if c.z > z)
            if row == 0 or row >= len(zs):
                return None
            a = (math.atan2(c.y, c.x) / TAU % 1) * seg + (seg / cols / 2 if stag and row % 2 else 0)
            return row, int(a % seg // (seg / cols))
        T = {}
        C.panels(o, key, gap, lift, 1 if len(mats) > 1 else None)
        v = [T.setdefault(key(p.center, p.normal), rng.random()) for p in o.data.polygons]
    else:
        T = {}
        v = [T.setdefault(round(p.center.z, 1), rng.random() * .6) for p in o.data.polygons]
    at = o.data.attributes.new("tone", "FLOAT", "FACE")
    at.data.foreach_set("value", v)
    C.finish(o, gap * .45, None, 2, 28)
    return o


def ring_spots(prof, z, n, off=0., phase=0.):
    """在旋轉體的某個高度排一圈鉚釘：[(位置, 法線)]。"""
    P = np.array(prof)
    o = np.argsort(P[:, 1])
    r = np.interp(z, P[o, 1], P[o, 0]) + off
    dr = (np.interp(z + .05, P[o, 1], P[o, 0]) - np.interp(z - .05, P[o, 1], P[o, 0])) / .1
    return [((r * math.cos(a), r * math.sin(a), z), (math.cos(a), math.sin(a), -dr)) for a in (TAU * (k + phase) / n for k in range(n))]


def aim(o, a, b, ref, roll_len=None):
    """讓 o 的 −Z 從 a 指向 b、+Y 盡量朝 ref。roll_len 給靜止長度時沿軸縮放（液壓桿）。"""
    a, b = V3(a), V3(b)
    z = (a - b).normalized()
    x = V3(ref).cross(z).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = a
    if roll_len:
        m = m @ Matrix.Diagonal((1, 1, (a - b).length / roll_len, 1))
    o.matrix_basis = m


class Tripod:
    speed, freq, duty = 6.0, .34, .66
    PH = (.0, 1 / 3, 2 / 3)                                    # 前腳、左後、右後
    HIP_R, HIP_Z, L1, L2, ANK = 2.75, -1.15, 12.4, 13.6, 1.25
    FOOT = ((0, 6.8), (-7.0, -4.2), (7.0, -4.2))
    BZ = 23.72                                                 # 機身中心高度
    t0, dt, tstill = 3., .325, 3.32

    def __init__(self, parent=None):
        self.root = B.empty("tripod", parent)
        steel = self.steel = metal("tp_steel", (.46, .48, .50), (.045, .038, .030), .30)
        brass = self.brass = metal("tp_brass", (.78, .47, .15), (.075, .040, .014), .24, (.075, .17, .125), 1.4, .5)
        gap = flat("tp_gap", (.012, .012, .013), .8)
        iron = self.iron = metal("tp_iron", (.115, .120, .130), (.030, .024, .018), .42)
        cop = metal("tp_copper", (.62, .26, .13), (.06, .025, .015), .30, (.07, .19, .15), 2.)
        self.M = dict(steel=steel, brass=brass, gap=gap, iron=iron, cop=cop)
        self.body = B.empty("tp_body", self.root)
        self._hull()
        self._hood()
        self._legs()
        self._arm()
        self._ropes()
        self._smoke()
        self.look = C.Follow(self._look, hz=.55, damp=.75)

    # ---- 機身：架在高蹺上的鍋爐
    def _hull(self):
        M, b = self.M, self.body
        P = [(.6, -2.35), (1.35, -2.30), (2.0, -2.02), (2.62, -1.60), (3.10, -1.10), (3.42, -.55), (3.55, .0), (3.52, .5), (3.32, 1.0), (2.95, 1.40), (2.45, 1.70), (1.95, 1.86), (1.85, 2.15), (1.70, 2.25)]
        # 沿輪廓加密，圓弧才順
        A = np.array(P)
        u = np.linspace(0, len(P) - 1, 53)
        cr = B.spline(np.c_[A, np.zeros(len(A))], 53)
        P = [(float(max(.05, r)), float(z)) for r, z, _ in cr]
        P = [p for i, p in enumerate(P) if i == 0 or p[1] > P[i - 1][1] + .004]
        n = len(P)
        rows = [int(n * f) for f in (.08, .24, .40, .56, .70, .82, .92)]
        lathe("hull", P, 96, [M["steel"], M["gap"]], b, rows, 12, .035, .045)
        S_ = []
        for i in rows:
            z = P[i][1]
            for dz in (-.13, .13):
                S_ += ring_spots(P, z + dz, 84, .045)
        C.rivets("hull_rv", S_, .045, M["iron"], b)
        # 上下兩道黃銅腰箍＋大螺栓
        for z, w in ((-.02, .20), (-1.62, .15)):
            r = ring_spots(P, z, 1)[0][0][0]
            lathe("band", [(r - .05, z - w), (r + .11, z - w), (r + .15, z - w * .6), (r + .15, z + w * .6), (r + .11, z + w), (r - .05, z + w)], 96, [M["brass"]], b)
            B.hexbolts("band_b", [(V3((r + .15) * V3((math.cos(a), math.sin(a), 0))) + V3((0, 0, z)), (math.cos(a), math.sin(a), 0), a) for a in (TAU * (k + .5) / 24 for k in range(24))], .075, .09, M["iron"], b)
        # 髖座：三個從機身長出來的軸承箱
        for i in range(3):
            d, x = self.dirs(i)
            c = d * (self.HIP_R - .15) + V3((0, 0, self.HIP_Z))
            for s in (-1, 1):
                e = B.empty("cheek", b, c + x * s * .82)
                e.matrix_basis = Matrix.Translation(c + x * s * .82) @ x.to_track_quat("Z", "Y").to_matrix().to_4x4()
                lathe("cheek", [(.50, -.16), (.92, -.16), (.98, -.10), (.98, .10), (.92, .16), (.50, .16)], 48, [M["iron"]], e)
                B.hexbolts("cheek_b", [((.74 * math.cos(a), .74 * math.sin(a), s * .16), (0, 0, s), a) for a in (TAU * k / 10 for k in range(10))], .085, .10, M["brass"], e)
                lathe("pin", [(.30, -.05), (.40, .0), (.40, s * .30), (.33, s * .37), (.05, s * .37)], 32, [M["brass"]], e)
        rng = np.random.default_rng(4)
        # 圓窗（微亮）、檢修蓋、壓力表、管線、扶手梯
        glow = B.glow("tp_port", (1., .62, .22), 5.)
        for a in (.52, 1.02, 2.12, 2.62, 3.67, 4.19, 5.24, 5.76):
            for z, r in ((.52, .24),):
                p, nrm = ring_spots(P, z, 1, .05)[0]
                p, nrm = [V3((math.cos(a) * q[0], math.sin(a) * q[0], q[2])) for q in (p, nrm)]
                e = B.empty("port", b)
                e.matrix_basis = Matrix.Translation(p) @ nrm.to_track_quat("Z", "Y").to_matrix().to_4x4()
                lathe("prt", [(r * .8, -.08), (r * 1.4, -.02), (r * 1.4, .08), (r * 1.22, .13), (r, .13), (r * .96, .02)], 32, [M["brass"]], e)
                o = lathe("glass", [(r * .98, .0), (r * .98, .02)], 24, [glow], e)
                B.hexbolts("pb", [((r * 1.22 * math.cos(q), r * 1.22 * math.sin(q), .10), (0, 0, 1), q) for q in (TAU * k / 8 for k in range(8))], .035, .05, M["iron"], e)
        for a0, a1, z0, z1, r, m in ((.2, 1.9, .98, 1.14, .075, "cop"), (2.3, 4.1, .92, 1.10, .06, "cop"), (4.3, 6.0, 1.05, .95, .085, "iron"), (.4, 2.0, -1.0, -.86, .07, "iron"), (2.5, 3.9, -.92, -1.0, .055, "cop"), (4.5, 5.9, -.80, -1.04, .07, "cop")):
            Q = []
            for i in range(26):
                f = i / 25
                a, z = a0 + (a1 - a0) * f, z0 + (z1 - z0) * f + .06 * math.sin(f * 9)
                q = ring_spots(P, z, 1, .13)[0][0]
                Q.append((q[0] * math.cos(a), q[0] * math.sin(a), z))
            for end in (0, -1):                                             # 兩端彎進機身，不懸空
                q = V3(Q[end])
                Q[end] = tuple(V3((q.x * .93, q.y * .93, q.z)))
            B.tube("pipe", B.spline(Q, 80), r, M[m], b)
            for i in range(3, 24, 5):
                q = V3(Q[i])
                h = V3((q.x, q.y, 0)).normalized()
                e = B.empty("clip", b)
                e.matrix_basis = Matrix.Translation(q - h * .05) @ h.to_track_quat("Z", "Y").to_matrix().to_4x4()
                lathe("clip", [(r * 1.9, -.10), (r * 1.9, .04), (r * 1.5, r + .06), (.02, r + .07)], 12, [M["iron"]], e)
        # 頂上的三根排氣短管（冒綠煙）
        self.vents = []
        for a in (3.9, 4.71, 5.52):
            p = V3((math.cos(a) * 2.45, math.sin(a) * 2.45, 1.50))
            e = B.empty("vent", b, p)
            e.rotation_euler = (V3((math.cos(a), math.sin(a), 1.7))).to_track_quat("Z", "Y").to_euler()
            lathe("vent", [(.42, -.25), (.42, .10), (.33, .18), (.33, 1.05), (.46, 1.12), (.46, 1.30), (.36, 1.34), (.30, 1.22), (.28, .4)], 32, [M["cop"]], e)
            self.vents.append(e)

    def dirs(self, i):
        x, y = self.FOOT[i]
        d = V3((x, y, 0)).normalized()
        return d, V3((-d.y, d.x, 0))

    # ---- 頭罩：像戴兜帽的人頭，一片片疊起來的黃銅
    def _hood(self):
        M = self.M
        h = self.hood = B.empty("tp_hood", self.body)
        lathe("neck", [(1.45, -.35), (1.62, -.30), (1.62, .02), (1.50, .08), (1.50, .22), (1.66, .28), (1.66, .46), (1.3, .52)], 64, [M["iron"]], h)
        C.rivets("neck_rv", ring_spots([(1.62, -.3), (1.62, .02)], -.14, 40), .05, M["brass"], h)
        R = (2.35, 2.75, 2.62)
        self.HR = R
        c0 = V3((0, .12, .98))
        nu, nt, a0, a1 = 72, 150, math.radians(24), math.radians(212)
        lames = 9
        V, F, T = [], [], []
        for j in range(nt + 1):
            f = j / nt
            th = a0 + (a1 - a0) * f
            q = f * lames
            saw = .085 * (1 - (q % 1)) if f < 1 else 0
            flare = 1 + .13 * ss(f, .72, 1) + .07 * ss(f, .16, 0)
            for i in range(nu + 1):
                u = math.pi * (.035 + .93 * i / nu)
                r = math.sin(u) ** .62
                k = flare + saw / 2.5
                V.append(c0 + V3((-R[0] * math.cos(u) * k, R[1] * r * math.cos(th) * k, R[2] * r * math.sin(th) * k)))
        for j in range(nt):
            for i in range(nu):
                F.append((j * (nu + 1) + i, j * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i))
                T.append((int((j + .5) / nt * lames) * .377 + (i // 24) * .21) % 1)
        o = obj("cowl", V, F, M["brass"])
        o.parent = h
        at = o.data.attributes.new("tone", "FLOAT", "FACE")
        at.data.foreach_set("value", T)
        o.data.set_sharp_from_angle(angle=.5)
        md = o.modifiers.new("s", "SOLIDIFY")
        md.thickness, md.offset = .11, -1
        S_ = []
        for L_ in range(lames):                                              # 每片的前緣一排鉚釘
            f = (L_ + .12) / lames
            j = int(f * nt)
            for i in range(3, nu - 2, 3):
                a, b_, c = (V3(V[j * (nu + 1) + i]), V3(V[j * (nu + 1) + i + 1]), V3(V[(j + 2) * (nu + 1) + i]))
                n = (b_ - a).cross(c - a).normalized()
                n = n if n.dot(a - c0) > 0 else -n
                S_.append((a, n))
        C.rivets("cowl_rv", S_, .042, M["iron"], h)
        for j in (0, nt):                                                    # 前後緣捲邊
            B.tube("rim", [tuple(V3(V[j * (nu + 1) + i])) for i in range(nu + 1)], .085, M["steel"], h)
        for i in (0, nu):
            B.tube("rim", [tuple(V3(V[j * (nu + 1) + i])) for j in range(0, nt + 1, 2)], .07, M["steel"], h)
        for s in (-1, 1):                                                    # 兩側的轉軸大盤
            e = B.empty("ear", h)
            e.matrix_basis = Matrix.Translation(c0 + V3((s * R[0] * .985, 0, 0))) @ V3((s, 0, 0)).to_track_quat("Z", "Y").to_matrix().to_4x4()
            lathe("ear", [(.95, -.35), (.95, .10), (.86, .20), (.55, .22), (.50, .34), (.22, .38), (.05, .38)], 48, [M["steel"]], e)
            B.hexbolts("ear_b", [((.70 * math.cos(a), .70 * math.sin(a), .20), (0, 0, 1), a) for a in (TAU * k / 12 for k in range(12))], .07, .09, M["iron"], e)
        # 兜帽裡的臉：暗色板＋兩顆大眼＋一排小觀測窗
        V, F = [], []
        for j in range(33):
            for i in range(65):
                th, u = math.radians(-34 + 100 * j / 32), math.pi * i / 64
                r = math.sin(u) ** .62
                V.append(c0 + V3((-R[0] * .93 * math.cos(u), R[1] * .84 * r * math.cos(th), R[2] * .90 * r * math.sin(th))))
        F = [(j * 65 + i, j * 65 + i + 1, (j + 1) * 65 + i + 1, (j + 1) * 65 + i) for j in range(32) for i in range(64)]
        o = obj("face", V, F, M["iron"])
        o.parent = h
        at = o.data.attributes.new("tone", "FLOAT", "FACE")
        at.data.foreach_set("value", [.3 * (i // 8 % 2) for j in range(32) for i in range(64)])
        eye = self.eyeM = B.glow("tp_eye", (.42, 1., .30), 9.)
        for x, z, r in ((-.86, .18, .50), (.86, .18, .50), (0, -.42, .20), (-.52, -.58, .15), (.52, -.58, .15)):
            u, th = math.acos(max(-1, min(1, -x / (R[0] * .93)))), math.asin(z / (R[2] * .9))
            rr = math.sin(u) ** .62
            p = c0 + V3((x, R[1] * .84 * rr * math.cos(th), R[2] * .9 * rr * math.sin(th)))
            n = V3((x * .30, 1, z * .25)).normalized()
            e = B.empty("eye", h)
            e.matrix_basis = Matrix.Translation(p) @ n.to_track_quat("Z", "Y").to_matrix().to_4x4()
            lathe("sock", [(r * 1.0, -.30), (r * 1.32, -.22), (r * 1.32, .14), (r * 1.18, .24), (r * 1.02, .24), (r * .95, .06)], 48, [M["brass"]], e)
            lathe("lens", [(r * .97, -.02), (r * .93, .05), (r * .78, .11), (r * .5, .155), (r * .2, .175), (.01, .18)], 40, [eye], e)
            for q in range(3 if r > .3 else 0):                              # 鏡頭前的十字護欄
                a = TAU * q / 6 + .5
                w = V3((math.cos(a), math.sin(a), 0)) * r * 1.1
                B.tube("bar", [tuple(-w + V3((0, 0, .22))), (0, 0, .27), tuple(w + V3((0, 0, .22)))], .022, M["iron"], e)
            if r > .3:
                B.hexbolts("eb", [((r * 1.24 * math.cos(q), r * 1.24 * math.sin(q), .19), (0, 0, 1), q) for q in (TAU * k / 12 for k in range(12))], .045, .06, M["iron"], e)
        l = bpy.data.lights.new("eyes", "POINT")
        l.energy, l.color, l.shadow_soft_size = 260, (.5, 1, .35), .3
        self.eyeL = bpy.data.objects.new("eyes", l)
        bpy.context.scene.collection.objects.link(self.eyeL)
        self.eyeL.parent, self.eyeL.location = h, c0 + V3((0, R[1] * .98, .0))
        self.top = float(c0.z + R[2] * 1.07)

    # ---- 腿
    def _legs(self):
        M = self.M
        self.legs = []
        for i in range(3):
            L = {}
            for nm, ln, r0, r1 in (("thigh", self.L1, .62, .42), ("shin", self.L2, .44, .27)):
                e = L[nm] = B.empty(nm, self.root)
                q, P = 5, []
                for k in range(q):                                           # 一節一節套起來，每節收細
                    z0, z1 = -ln * (k + .10) / q, -ln * (k + 1.) / q
                    a = r0 + (r1 - r0) * k / (q - 1)
                    P += [(a * 1.0, z0), (a * .97, z1 + .26), (a * 1.20, z1 + .22), (a * 1.24, z1 + .12), (a * 1.24, z1 - .02), (a * 1.18, z1 - .08)]
                P = P[:-4]
                lathe(nm + "_t", P[::-1], 40, [M["steel"]], e, None, 0, .05)
                S_ = []
                for k in range(q):
                    a = r0 + (r1 - r0) * k / (q - 1)
                    z1 = -ln * (k + 1.) / q
                    if k < q - 1:
                        S_ += [((a * 1.24 * math.cos(w), a * 1.24 * math.sin(w), z1 + .05), (math.cos(w), math.sin(w), 0)) for w in (TAU * m / 18 for m in range(18))]
                    for w in (.0, math.pi):                                  # 縱向接縫的鉚釘
                        S_ += [((a * math.cos(w + .13 * s), a * math.sin(w + .13 * s), z1 + ln / q * (.15 + .7 * m / 11)), (math.cos(w), math.sin(w), 0)) for m in range(12) for s in (-1, 1)]
                C.rivets(nm + "_rv", S_, .038 if nm == "thigh" else .03, M["iron"], e)
                for s in (-1, 1):                                            # 兩側的骨架桿和斜撐
                    x = s * (r0 * 1.55)
                    B.tube("rod", [(x, .0, -.9), (s * r1 * 1.75, 0, -ln + 1.0)], .085, M["iron"], e)
                    for z, a, x1 in ((-.95, r0, x), (-ln + 1.05, r1, s * r1 * 1.75)):          # 骨架桿兩端的座，不懸空
                        B.tube("lug", [(s * a * .85, 0, z), (x1 + s * .10, 0, z)], .13, M["iron"], e)
                    for k in range(1, q):
                        z = -ln * k / q
                        a = r0 + (r1 - r0) * k / (q - 1)
                        B.tube("stay", [(s * a * .9, 0, z + .05), (s * (r0 * 1.55 + (r1 * 1.75 - r0 * 1.55) * k / q), 0, z + .05)], .07, M["brass"], e)
                Q = [(0, -r0 * 1.25, -.6), (0, -r0 * 1.5, -ln * .3), (.05, -r0 * 1.35, -ln * .6), (0, -r1 * 1.2, -ln + 1.3), (0, -r1 * .6, -ln + .85)]
                B.tube("hose", B.spline(Q, 50), .06, M["cop"], e)
                for k in range(1, 5):
                    z = -ln * k / 5 + .30
                    q_ = B.spline(Q, 50)
                    y = float(np.interp(-z, [-p[2] for p in q_], [p[1] for p in q_]))
                    B.tube("clip", [(0, 0, z), (0, y - .05, z)], .035, M["iron"], e)
            # 髖軸、膝：大圓盤關節
            for nm, r, w in (("hipj", .74, .62), ("knee", .78, .72)):
                e = L[nm] = B.empty(nm, self.root)
                g = B.empty("ax", e)
                g.matrix_basis = Matrix.Rotation(math.pi / 2, 4, "Y")
                lathe(nm, [(r * .45, -w), (r * .80, -w), (r * .86, -w * .9), (r * .86, -w * .55), (r, -w * .5), (r, w * .5), (r * .86, w * .55), (r * .86, w * .9), (r * .80, w), (r * .45, w)], 56, [M["iron"]], g)
                for s in (-1, 1):
                    B.hexbolts("jb", [((r * .62 * math.cos(a), r * .62 * math.sin(a), s * w), (0, 0, s), a) for a in (TAU * k / 8 for k in range(8))], .085, .10, M["brass"], g)
                    lathe("cap", [(r * .42, s * w * .98), (r * .42, s * (w + .10)), (r * .30, s * (w + .20)), (.03, s * (w + .22))][::s], 32, [M["brass"]], g)
            # 液壓缸：大腿 → 小腿
            c = L["cyl"] = B.empty("cyl", self.root)
            lathe("cyl", [(.10, -3.7), (.20, -3.72), (.24, -3.6), (.24, -3.35), (.20, -3.3), (.20, -.35), (.25, -.3), (.25, .0), (.12, .05)], 28, [M["brass"]], c)
            c = L["ram"] = B.empty("ram", self.root)
            lathe("ram", [(.10, -4.6), (.105, -4.6), (.105, -.1), (.16, 0), (.16, .12), (.05, .14)], 20, [flat("tp_chrome", (.75, .76, .78), .12)], c)
            c.children[0].active_material.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1. if "Principled BSDF" in c.children[0].active_material.node_tree.nodes else 1.
            # 腳：踝球、圓盤、三根爪趾
            f = L["foot"] = B.empty("foot", self.root)
            lathe("ank", [(.05, .42), (.30, .36), (.44, .18), (.47, 0), (.42, -.20), (.34, -.32), (.40, -.42), (.78, -.55), (.92, -.68), (.95, -.85), (.88, -.95), (.4, -1.0)][::-1], 48, [M["iron"]], f)
            B.hexbolts("ab", [((.70 * math.cos(a), .70 * math.sin(a), -.50), (.25 * math.cos(a), .25 * math.sin(a), 1), a) for a in (TAU * (k + .5) / 9 for k in range(9))], .075, .09, M["brass"], f)
            L["toes"] = []
            for k in range(3):
                a = TAU * k / 3 + math.pi / 2
                h = B.empty("toe", f, (.80 * math.cos(a), .80 * math.sin(a), -.72))
                h.rotation_euler = (0, 0, a - math.pi / 2)
                h["a"] = a - math.pi / 2
                V, F = [], []                                                # 楔形爪：上圓下平，尖端下彎
                n = 14
                for j in range(n + 1):
                    f_ = j / n
                    w, hh = .34 * (1 - f_ ** 2.2) + .035, .30 * (1 - f_ ** 1.6) + .05
                    y, z = 1.75 * f_, -.02 - .22 * f_ ** 2
                    for m in range(12):
                        q = TAU * m / 12
                        V.append((w * math.cos(q), y, z + hh * max(-.62, math.sin(q))))
                F = [(j * 12 + m, j * 12 + (m + 1) % 12, (j + 1) * 12 + (m + 1) % 12, (j + 1) * 12 + m) for j in range(n) for m in range(12)] + [tuple(range(12))[::-1], tuple(range(n * 12, n * 12 + 12))]
                o = obj("claw", V, F, M["steel"])
                o.parent = h
                C.finish(o, .02)
                B.tube("tpin", [(-.44, .05, .02), (.44, .05, .02)], .10, M["brass"], h)
                B.tube("tendon", B.spline([(0, -.25, .42), (0, .35, .40), (0, 1.0, .20)], 20), .045, M["cop"], h)
                L["toes"].append(h)
            self.legs.append(L)

    # ---- 熱線匣
    def _arm(self):
        M = self.M
        self.shoulder = V3((2.55, 2.35, -.35))
        A = self.arms = {}
        for nm, ln, r in (("up", 3.5, .24), ("fo", 3.3, .19)):
            e = A[nm] = B.empty("arm_" + nm, self.body)
            lathe("a", [(r * .8, -ln + .1), (r * 1.3, -ln + .15), (r * 1.3, -ln + .5), (r * .9, -ln + .6), (r, -ln * .5), (r * 1.25, -ln * .5 + .05), (r * 1.25, -ln * .5 + .25), (r, -ln * .5 + .3), (r * 1.1, -.5), (r * 1.5, -.42), (r * 1.5, -.05), (r, 0)], 28, [M["steel"]], e)
            B.tube("ah", B.spline([(0, r * 1.5, -.3), (0, r * 2.5, -ln * .5), (0, r * 1.5, -ln + .3)], 24), .05, M["cop"], e)
        for nm, r in (("sh", .52), ("el", .40), ("wr", .32)):
            e = A[nm] = B.empty(nm, self.body)
            o = G.ball((0, 0, 0), (r, r, r), 32)
            o.parent = e
            o.data.materials.append(M["brass"])
        lathe("sock", [(.50, -.12), (.72, -.10), (.72, .10), (.58, .16)], 32, [M["iron"]], A["sh"])
        c = A["case"] = B.empty("case", self.body)                            # 匣：箱體＋散熱片＋漏斗（朝 +Y）
        from craft_station import block
        for q in (((0, -.1, -.55), (1.15, 1.7, 1.0), "iron"), ((0, -.1, -.02), (.80, 1.2, .14), "brass"), ((0, -.1, -1.08), (.90, 1.3, .12), "brass")):
            o = block(q[0], q[1], [M[q[2]]], c, .05)
        for k in range(9):
            block((0, -.80 + .175 * k, -.55), (1.34, .045, .84), [M["cop"]], c, .012)
        for s in (-1, 1):
            B.hexbolts("cb", [((x, s * .72 - .1, z), (0, s, 0), 0) for x in (-.42, .42) for z in (-.17, -.93)] if s > 0 else [((x, -.96, z), (0, -1, 0), 0) for x in (-.42, .42) for z in (-.17, -.93)], .05, .06, M["brass"], c)
        f = B.empty("fun", c, (0, .72, -.55))
        f.rotation_euler = (-math.pi / 2, 0, 0)
        lathe("funnel", [(.30, -.05), (.26, .25), (.30, .55), (.46, .95), (.70, 1.25), (.80, 1.32), (.76, 1.36), (.62, 1.22), (.40, .92), (.24, .55), (.20, .3)], 48, [M["brass"]], f)
        self.rayM = B.glow("tp_ray", (.35, 1., .45), 14.)
        o = lathe("core", [(.19, .28), (.19, .34), (.10, .42), (.01, .44)], 24, [self.rayM], f)
        l = bpy.data.lights.new("ray", "POINT")
        l.energy, l.color, l.shadow_soft_size = 120, (.35, 1, .45), .2
        self.rayL = bpy.data.objects.new("ray", l)
        bpy.context.scene.collection.objects.link(self.rayL)
        self.rayL.parent, self.rayL.location = f, (0, 0, .9)

    # ---- 分節鋼索觸手
    def _ropes(self):
        M = self.M
        self.ropes = []
        rng = np.random.default_rng(9)
        for i in range(9):
            a = TAU * (i + .5) / 9 + .12
            ln = (12.5, 9.5, 11., 8.5, 13., 9., 10.5, 12., 8.)[i]
            n = int(ln / .20)
            sub = 4
            seg = 14
            f = np.arange(n * sub + 1) / (n * sub)
            k = np.arange(n * sub + 1) % sub
            r = (.150 * (1 - f) + .036) * np.array([1.10, 1.06, .98, .80])[k]      # 每節：前緣大、後面縮，像蝦殼
            V = np.zeros(((n * sub + 1) * seg, 3))
            F = [(j * seg + m, j * seg + (m + 1) % seg, (j + 1) * seg + (m + 1) % seg, (j + 1) * seg + m) for j in range(n * sub) for m in range(seg)] + [tuple(range(n * sub * seg, (n * sub + 1) * seg))]
            o = obj("rope", V, F, M["steel"])
            o.parent = self.root
            at = o.data.attributes.new("tone", "FLOAT", "FACE")
            tn = rng.random(n) * .8
            at.data.foreach_set("value", [tn[j // sub] for j in range(n * sub) for m in range(seg)] + [0.])
            e = B.empty("root", self.body, (1.55 * math.cos(a), 1.55 * math.sin(a), -2.15))
            lathe("rs", [(.20, -.42), (.27, -.38), (.27, -.12), (.36, -.05), (.36, .30), (.2, .35)], 28, [M["brass"]], e)
            self.ropes.append(dict(o=o, a=a, L=ln, f=f, r=r, ph=rng.uniform(0, 6), n=len(f), seg=seg))
        # 捲著的小松樹
        self.sprig = pine(4.6, 11, small=True)
        self.sprig.parent = self.root

    def _rope(self, R, t, base, vel):
        """觸手中心線：垂下去、往後拖、波往末端傳；末端越來越自由。第 0 條往前伸、捲起一棵小松樹。"""
        f, L = R["f"], R["L"]
        w = TAU * self.freq
        out = V3((math.cos(R["a"]), math.sin(R["a"]), 0))
        g = f ** 1.3
        lag = f * 1.9
        a = .30 * np.sin(w * t - lag + R["ph"]) * g * 1.5 + .16 * np.sin(2 * w * t - 2.1 * lag + R["ph"] * 2) * g
        b = .26 * np.sin(w * t * .5 - lag * .8 + R["ph"] * 1.7) * g * 1.5 + .30 * f - .16
        if R is self.ropes[2]:                                               # 捲松樹那條：前伸、末端打圈
            b = 1.15 * np.sin(np.pi * np.minimum(1, f * 1.35)) ** 1.2 * .9 + .10 * np.sin(w * t - lag)
            curl = np.where(f > .74, (f - .74) / .26, 0) ** 1.15 * 7.6
        else:
            curl = np.where(f > .80, (f - .80) / .20, 0) ** 1.6 * (1.5 + .8 * np.sin(w * t * .5 + R["ph"]))
        # 方向：主要往下，a 是左右、b 是往外
        side = out.cross(V3((0, 0, 1)))
        back = V3((0, -1, 0)) * .22
        th = b + curl
        D = np.outer(-np.cos(th), (0, 0, 1)) + np.outer(np.sin(th), out[:]) + np.outer(np.sin(a), side[:]) + np.outer(g * (1 - (curl > 0) * .8), back[:])
        D /= np.linalg.norm(D, axis=1)[:, None]
        P = np.array(base[:]) + np.vstack([np.zeros(3), np.cumsum((D[1:] + D[:-1]) / 2, axis=0) * L / (len(f) - 1)])
        return P, D

    def _put_rope(self, R, P, D):
        x = np.array([1., .13, .07])
        U = np.cross(D, x)
        U /= np.linalg.norm(U, axis=1)[:, None]
        W = np.cross(D, U)
        a = np.arange(R["seg"]) * TAU / R["seg"]
        V = P[:, None] + R["r"][:, None, None] * (np.cos(a)[None, :, None] * U[:, None] + np.sin(a)[None, :, None] * W[:, None])
        R["o"].data.vertices.foreach_set("co", V.astype("f").ravel())
        R["o"].data.update()

    # ---- 綠煙（關節和排氣管）、腳踩起的土
    def _smoke(self):
        self.puffs = []

        def mat(name, col, em, dens):
            m = bpy.data.materials.new(name)
            m.use_nodes = True
            N, L = m.node_tree.nodes, m.node_tree.links
            N.clear()
            k = Nodes.__new__(Nodes)
            k.m, k.N, k.L = m, N, L
            out, v = N.new("ShaderNodeOutputMaterial"), N.new("ShaderNodeVolumePrincipled")
            oc = N.new("ShaderNodeTexCoord").outputs["Object"]
            ln = N.new("ShaderNodeVectorMath")
            ln.operation = "LENGTH"
            L.new(oc, ln.inputs[0])
            oi = N.new("ShaderNodeObjectInfo")
            sh = N.new("ShaderNodeVectorMath")
            sh.operation = "ADD"
            L.new(oc, sh.inputs[0])
            L.new(oi.outputs["Random"], sh.inputs[1])
            nz = k.noise(sh.outputs[0], 1.35, 8, .68)
            body = k.math("ADD", k.math("SUBTRACT", .62, ln.outputs["Value"]), k.math("MULTIPLY", k.math("SUBTRACT", nz, .5), 2.7))
            d = k.math("MULTIPLY", k.math("MULTIPLY", k.rng(body, .10, .95), k.rng(ln.outputs["Value"], .98, .80)), k.math("MULTIPLY", oi.outputs["Alpha"], dens))
            L.new(d, v.inputs["Density"])
            v.inputs["Color"].default_value = (*col, 1)
            v.inputs["Emission Color"].default_value = (*col, 1)
            L.new(k.math("MULTIPLY", d, em), v.inputs["Emission Strength"])
            L.new(v.outputs[0], out.inputs["Volume"])
            return m
        self.green, self.dust = mat("puff_green", (.30, .80, .36), .16, 1.7), mat("puff_dust", (.46, .36, .25), .04, .8)
        for kind, n in (("vent", 9), ("joint", 9), ("dust", 9)):
            for j in range(n):
                o = G.ball((0, 0, 0), (1, 1, 1), 16)
                o.data.materials.append(self.dust if kind == "dust" else self.green)
                o.parent = self.root
                o.visible_shadow = False
                self.puffs.append((kind, j, o))

    def _puff(self, t, W):
        for kind, j, o in self.puffs:
            i, m = j % 3, j // 3
            if kind == "vent":                                               # 每 1.6 秒一團，三根管子錯開
                T, life = 1.1, 3.2
                q = (t + i * .53 + m * T) % (3 * T)
                born = t - q
                src = self.pose(born) @ (V3((math.cos((3.9, 4.71, 5.52)[i]) * 3.0, math.sin((3.9, 4.71, 5.52)[i]) * 3.0, 2.5)))
                v0, up, s0, s1 = V3((0, 0, 1.6)), .9, .45, 3.2
            elif kind == "joint":                                            # 每隻腳落地時膝蓋噴一口
                T, life = 1 / self.freq, 1.9
                q = (t * self.freq - self.PH[i] - .02 - m) % 3 / self.freq
                born = t - q
                src = self.solve(born)[1][i][1] + self.dirs(i)[0] * .8
                v0, up, s0, s1 = self.dirs(i)[0] * 2.2, .5, .30, 1.35
            else:
                T, life = 1 / self.freq, 2.0
                q = (t * self.freq - self.PH[i] - m) % 3 / self.freq
                born = t - q
                f = self.FOOT[i]
                y = C.foot(0, self.duty, self.speed, self.freq, 0, f[1])[0]
                src = V3((f[0], y, .55))
                v0, up, s0, s1 = V3((0, 0, .8)), .15, 1.7, 4.6
            u = q / life
            if u >= 1:
                o.hide_render = True
                continue
            o.hide_render = False
            p = src + v0 * (1 - math.exp(-1.4 * q)) / 1.4 + V3((0, 0, up * q)) - V3((0, self.speed * q, 0)) * (1. if kind == "dust" else .86)
            s = s0 + (s1 - s0) * (1 - math.exp(-2.6 * u)) / .926
            o.location, o.scale = p, (s, s, s * (.55 if kind == "dust" else .9))
            o.rotation_euler = (j + q * .3, j * 2 + q * .2, q * .4)
            o.color = (1, 1, 1, ss(u, 0, .06) * (1 - ss(u, .25, 1)) * (.95 if kind == "dust" else 1.))

    # ---- 動作
    def _look(self, t):
        """頭罩轉頭看：停一下、轉過去、再停。"""
        a = 0.
        for t0, v in ((1.2, .50), (4.0, -.95), (7.4, .75), (10.5, -.55), (13.6, .60)):
            a += v * ss(t % 16.8, t0, t0 + 1.1)
        return a - .35 * ss(t % 16.8, 15.6, 16.8)

    def pose(self, t):
        """機身：重心往踩著的腳倒、兩次小起伏、前後俯仰。回傳矩陣。"""
        w = TAU * self.freq
        s = [math.cos(w * t - TAU * (self.PH[i] + self.duty / 2)) for i in range(3)]
        x = sum(s[i] * self.FOOT[i][0] for i in range(3)) * .055
        z = self.BZ + (-.42) * math.cos(3 * w * t - .95)
        roll = -.055 * math.cos(w * t - TAU * (self.PH[2] + self.duty / 2) + .35) + .055 * math.cos(w * t - TAU * (self.PH[1] + self.duty / 2) + .35)
        pit = -.045 + .040 * math.sin(3 * w * t - .4) - .035 * s[0]
        return Matrix.Translation((x, .35 * math.sin(3 * w * t + .5) * .4, z)) @ Matrix.Rotation(roll, 4, "Y") @ Matrix.Rotation(pit, 4, "X")

    def solve(self, t):
        W = self.pose(t)
        out = []
        self.reach = getattr(self, "reach", 0.)
        for i in range(3):
            d, x = self.dirs(i)
            p = (t * self.freq - self.PH[i]) % 1
            y, z, on = C.foot(p, self.duty, self.speed, self.freq, 3.0, self.FOOT[i][1])
            u = 0. if on else (p - self.duty) / (1 - self.duty)
            A = V3((self.FOOT[i][0] * (1 - .10 * math.sin(math.pi * u) ** 2), y, z + self.ANK))
            H = W @ (d * self.HIP_R + V3((0, 0, self.HIP_Z)))
            K, E, r = ik2(H, A, self.L1, self.L2, d * 1.0 + V3((0, 0, .55)))
            self.reach = max(self.reach, r)
            out.append((H, K, E, u, on))
        return W, out

    def update(self, t):
        W, LG = self.solve(t)
        self.body.matrix_basis = W
        self.hood.matrix_basis = Matrix.Translation((0, 0, 2.28)) @ Matrix.Rotation(self.look(t), 4, "Z") @ Matrix.Rotation(-.10 + .05 * math.sin(t * .8), 4, "X")
        for i, (L, (H, K, E, u, on)) in enumerate(zip(self.legs, LG)):
            d, x = self.dirs(i)
            aim(L["thigh"], H, K, d)
            aim(L["shin"], K, E, d)
            aim(L["hipj"], H, K, d)
            aim(L["knee"], K, E, d)
            m1, m2 = L["thigh"].matrix_basis, L["shin"].matrix_basis
            a, b = m1 @ V3((0, -.80, -self.L1 + 5.2)), m2 @ V3((0, -.62, -2.6))
            aim(L["cyl"], a, b, d)
            aim(L["ram"], b, a, d)
            curl = math.sin(math.pi * u) ** 2 if not on else 0.
            L["foot"].matrix_basis = Matrix.Translation(E) @ Matrix.Rotation(-.55 * math.sin(TAU * u) * (0 if on else 1) * (1 - u) - .22 * curl, 4, "X")
            for h in L["toes"]:
                h.rotation_euler = (-.80 * curl, 0, h["a"])
        # 提著熱線匣的手臂：手先定位，再反推手肘
        w = TAU * self.freq
        hand = self.shoulder + V3((1.5 + .30 * math.sin(w * t - .8), 3.7 + .25 * math.sin(3 * w * t - 1.2), -1.7 + .40 * math.sin(w * t * .5 + 1)))
        A = self.arms
        E, H, _ = ik2(self.shoulder, hand, 3.5, 3.3, V3((1, -.2, -.6)))
        aim(A["up"], self.shoulder, E, V3((0, 0, 1)))
        aim(A["fo"], E, H, V3((0, 0, 1)))
        for n, p in (("sh", self.shoulder), ("el", E), ("wr", H)):
            A[n].location = p
        A["sh"].rotation_euler = (E - self.shoulder).to_track_quat("Z", "Y").to_euler()
        A["case"].matrix_basis = Matrix.Translation(H) @ Matrix.Rotation(self.look(t - .25) * .7, 4, "Z") @ Matrix.Rotation(-.22 + .10 * math.sin(w * t - 1.6), 4, "X")
        fl = .55 + .45 * math.sin(t * 31) * math.sin(t * 13.7) * math.sin(t * 5.1 + 1)
        for m in (self.rayM,):
            next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Emission Strength"].default_value = 10 + 14 * fl
        self.rayL.data.energy = 60 + 160 * fl
        for i, R in enumerate(self.ropes):
            P, D = self._rope(R, t, W @ V3((1.55 * math.cos(R["a"]), 1.55 * math.sin(R["a"]), -2.40)), None)
            self._put_rope(R, P, D)
            if i == 2:                                                       # 小松樹夾在圈裡：位置＝圈的中心
                n = len(P)
                c = P[int(n * .84):].mean(0)
                ax = V3(np.cross(D[int(n * .86)], D[int(n * .94)])).normalized()
                ax = ax if ax.z > 0 or abs(ax.z) < .2 and ax.x > 0 else -ax
                self.sprig.matrix_basis = Matrix.Translation(V3(c) - ax * 1.1) @ ax.to_track_quat("Z", "Y").to_matrix().to_4x4()
        self._puff(t, W)

    def check(self):
        self.reach = 0.
        hz, T = 240, 1 / self.freq
        slip, ref = 0., {}
        for i in range(int(hz * T * 1.5)):
            t = 3 + i / hz
            for k, (H, K, E, u, on) in enumerate(self.solve(t)[1]):
                if on:
                    v = E.y + self.speed * t
                    slip = max(slip, abs(v - ref.setdefault((k, math.floor(t * self.freq - self.PH[k])), v)), abs(E.z - self.ANK))

        def peak(h):
            A = np.array([[c for leg in self.solve(3 + i / h)[1] for p in leg[:3] for c in p] for i in range(int(h * T))]).reshape(int(h * T), -1, 3)
            return np.linalg.norm(np.diff(A, 2, axis=0), axis=2).max(0) * h * h
        a, b = peak(240), peak(480)
        self.update(3.)
        bpy.context.view_layer.update()
        z = max((o.matrix_world @ V3(c)).z for o in bpy.context.scene.objects if o.type == "MESH" and "puff" not in o.name and not o.name.startswith("part") for c in o.bound_box)
        print("TRIS CHECK 滑步 %.4f m｜腿伸展 %.3f｜折點 %.2f｜最高點 %.2f m（原著 %.2f）" % (slip, self.reach, (b / np.maximum(a, 8)).max(), z, TOP))


# ---------------------------------------------------------------- 場景：英格蘭的石南荒原、松林、磚屋
_PM = {}


def pine(h, seed, small=False):
    """歐洲赤松：直幹、一輪一輪往上翹的枝、成束的針葉。回傳空物件（原點在根部）。"""
    rng = np.random.default_rng(seed)
    if not _PM:
        k = Nodes("pine_leaf")
        k.put(k.b.inputs["Base Color"], k.mix(k.attr("tone"), (.018, .042, .018), (.075, .115, .040)))
        k.b.inputs["Roughness"].default_value = .55
        _PM["leaf"], _PM["bark"] = k.m, C.paint("pine_bark", (.20, .105, .055), .9, scale=4, micro=.9)
    e = bpy.data.objects.new("pine", None)
    bpy.context.scene.collection.objects.link(e)
    r = h * .017 + .02
    bend = rng.normal(0, .02, 2) * h
    at = lambda f: V3((bend[0] * f * f, bend[1] * f * f, h * f))
    tr = G.flesh([at(f) for f in (0, .3, .6, 1)], [r * 1.25, r, r * .7, r * .15], [r * 1.25, r, r * .7, r * .15], 12, 5)
    V, F, T = [], [], []
    BV, BF = [], []
    f = .22 if small else .34
    while f < .985:
        for q in rng.uniform(0, TAU) + TAU * np.arange(6 if not small else 5) / (6 if not small else 5):
            L = h * .235 * (1 - f) ** .72 * rng.uniform(.75, 1.15) + .06 * h * .2
            a = at(f)
            d = V3((math.cos(q), math.sin(q), .18 + .55 * f))
            n = 5
            for j in range(n):                                               # 枝
                p0, p1 = a + d * L * j / n + V3((0, 0, .10 * L * (j / n) ** 2)), a + d * L * (j + 1) / n + V3((0, 0, .10 * L * ((j + 1) / n) ** 2))
                w = V3((0, 0, r * .22 * (1 - j / n) + .006))
                s = d.cross(V3((0, 0, 1))).normalized() * w.z
                BV += [p0 - w, p0 + s, p0 + w, p1 - w * .8, p1 + s * .8, p1 + w * .8]
                k = len(BV) - 6
                BF += [(k, k + 1, k + 4, k + 3), (k + 1, k + 2, k + 5, k + 4)]
            m = int((26 if small else 46) * (.4 + L / (h * .2)))
            tn = rng.random()
            for _ in range(m):
                j = rng.uniform(.25, 1.05)
                c = a + d * L * j + V3((0, 0, .10 * L * j * j)) + V3(rng.normal(0, 1, 3)) * L * .10
                u = (d * .5 + V3(rng.normal(0, .7, 3)) + V3((0, 0, .4))).normalized() * h * (.040 if small else .030) * rng.uniform(.7, 1.3)
                w = u.cross(V3(rng.normal(0, 1, 3))).normalized() * u.length * .20
                V += [c - w * .4, c + w * .4, c + u + w, c + u * 1.12, c + u - w]
                F.append(tuple(range(len(V) - 5, len(V))))
                T += [.5 * tn + .5 * rng.random()] * 5
        f += (.062 if not small else .085) * (1.15 - .5 * f)
    lv = obj("needles", V, F, _PM["leaf"], False)
    lv.data.attributes.new("tone", "FLOAT", "POINT").data.foreach_set("value", np.array(T, "f"))
    bo = obj("limbs", BV, BF, _PM["bark"], False)
    tr.data.materials.append(_PM["bark"])
    for o in (tr, bo, lv):
        o.parent = e
    return e


def clone(e, p, s, rz):
    n = bpy.data.objects.new(e.name, None)
    bpy.context.scene.collection.objects.link(n)
    for c in e.children:
        d = c.copy()
        bpy.context.scene.collection.objects.link(d)
        d.parent = n
    n.location, n.scale, n.rotation_euler = p, (s,) * 3, (0, 0, rz)
    return n


def cottage(p, rz):
    """兩層磚屋（屋脊 7.6 m）：給人看得懂的尺。"""
    from craft_station import block
    e = B.empty("cottage", None, p)
    e.rotation_euler = (0, 0, rz)
    k = Nodes("brick")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    mp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(oc, mp.inputs[0])
    cb = k.N.new("ShaderNodeCombineXYZ")
    k.L.new(k.math("ADD", mp.outputs[0], mp.outputs[1]), cb.inputs[0])
    k.L.new(mp.outputs[2], cb.inputs[1])
    br = k.N.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = 4.2
    k.L.new(cb.outputs[0], br.inputs["Vector"])
    for n_, c in (("Color1", (.30, .105, .055)), ("Color2", (.19, .070, .042)), ("Mortar", (.30, .26, .21))):
        br.inputs[n_].default_value = (*c, 1)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(k.noise(oc, .8, 5), .4, .7, 0, .5), br.outputs[0], (.10, .055, .038)))
    k.b.inputs["Roughness"].default_value = .9
    white, slate, lamp = C.paint("wood_white", (.62, .60, .54), .6, scale=3), C.paint("slate", (.085, .085, .10), .62, scale=2, micro=.6), B.glow("lamp", (1., .56, .20), 4.)
    block((0, 0, 2.4), (8.4, 6., 4.8), [k.m], e, .02)
    V = [(-4.2, -3, 4.8), (-4.2, 3, 4.8), (-4.2, 0, 7.5), (4.2, -3, 4.8), (4.2, 3, 4.8), (4.2, 0, 7.5)]
    obj("gable", V, [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (1, 2, 5, 4)], k.m, False).parent = e
    for s in (-1, 1):                                                        # 石板瓦：一排排疊
        for j in range(17):
            f = j / 17
            y, z = s * 3.45 * (1 - f), 4.62 + 3.02 * f
            o = block((0, y - s * .06, z + .06), (9.0, .42, .035), [slate], e, .008)
            o.rotation_euler = (0, 0, 0)
            o.data.transform(Matrix.Translation((0, y, z)) @ Matrix.Rotation(-s * .72, 4, "X") @ Matrix.Translation((0, -y, -z)))
    block((0, 0, 7.66), (9.05, .30, .14), [slate], e, .04)
    for x, s in ((4.22, 1), (-4.22, -1)):                                    # 山牆的窗、藤蔓高度的飾帶
        for y, z in ((-1.5, 1.5), (1.5, 1.5), (-1.5, 3.75), (1.5, 3.75), (0, 5.9)):
            block((x, y, z), (.10, 1.0, 1.25 if z < 5 else .9), [white], e, .02)
            block((x + s * .04, y, z), (.06, .8, 1.05 if z < 5 else .7), [lamp], e, .005)
            block((x + s * .07, y, z), (.05, .06, 1.1 if z < 5 else .7), [white], e, .005)
        block((x, 0, 2.62), (.12, 6.1, .16), [white], e, .02)
    for x in (-3.2, 3.2):
        block((x, 0, 7.9), (.9, .9, 1.7), [k.m], e, .02)
        block((x, 0, 8.78), (1.1, 1.1, .16), [slate], e, .03)
    for y, s in ((3.02, 1), (-3.02, -1)):
        for x in (-2.7, 0, 2.7):
            for z in (1.45, 3.75):
                if x == 0 and z < 2:
                    block((0, y, 1.05), (1.05, .12, 2.1), [white], e, .02)
                    continue
                block((x, y, z), (1.15, .10, 1.35), [white], e, .02)
                block((x, y + s * .04, z), (.95, .06, 1.15), [lamp], e, .005)
                block((x, y + s * .07, z), (.06, .05, 1.2), [white], e, .005)
                block((x, y + s * .07, z), (1.0, .05, .06), [white], e, .005)
    return e


def heath():
    G.savanna(sun=(.80, .42, .34), col=(1, .74, .48), energy=5.2)
    sc = bpy.context.scene
    cr = next(n for n in sc.world.node_tree.nodes if n.type == "VALTORGB").color_ramp
    for e, c in zip(cr.elements, ((.80, .50, .30), (.56, .46, .44), (.24, .29, .40), (.075, .12, .22))):
        e.color = (*c, 1)
    k = next(m for m in bpy.data.materials if m.name.startswith("soil"))
    for n in k.node_tree.nodes:                                              # 荒原：暗綠和石南紫褐
        if n.type == "EMISSION":
            n.inputs[0].default_value = (.36, .25, .185, 1)
        if n.type == "MIX" and n.data_type == "RGBA":
            S_ = [s for s in n.inputs if s.type == "RGBA" and not s.is_linked]
            for s, c in zip(S_, ((.060, .070, .030), (.115, .105, .050))):
                s.default_value = (*c, 1)
    roll = []
    g = G.grass(90000, (-34, 34, -46, 46), 3, (.25, .75))
    g2 = G.grass(90000, (-120, 34, 46, 150), 5, (.4, 1.0))
    for m in {g.active_material, g2.active_material}:
        for n in m.node_tree.nodes:
            if n.type == "MIX":
                S_ = [s for s in n.inputs if s.type == "RGBA" and not s.is_linked]
                for s, c in zip(S_, ((.035, .045, .018), (.10, .115, .042)) if len(S_) == 2 else ()):
                    s.default_value = (*c, 1)
    roll += [(g, 0.), (g2, 0.)]
    src = [pine(h, s) for h, s in ((12.5, 1), (8., 2), (14., 3), (11., 5), (16., 7), (6., 9))]
    for s in src:
        s.location = (0, -500, 0)
    rng = np.random.default_rng(8)
    n = 0
    while n < 95:
        x, y = rng.uniform(-130, 40), rng.uniform(-60, 170)
        if abs(x) < 15 or x > 0 or math.hypot(x + 31, y - 20) < 12 or (-30 < x < 0 and y < 6):
            continue
        roll.append((clone(src[rng.integers(6)], (x, y, 0), rng.uniform(.55, 1.35), rng.uniform(0, 6)), 0.))
        n += 1
    roll.append((cottage((-31, 20, 0), .9), 0.))
    return roll


G.SCENE["Tripod"] = heath
G.VIEWS["Tripod"] = [((34, 31, 2.2), (-1, 1, 14.6), 30), ((8.5, 15.5, 25.5), (.5, .6, 26.2), 42), ((14.5, 12, 12.5), (1., .5, 21.5), 34), ((9., 12.5, 1.1), (0, 5.2, 4.2), 32)]
G.MVIEW["Tripod"] = ((40, 22, 3.0), (-1, 1, 14.4), 30)

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, Tripod)
