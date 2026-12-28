"""「巨人有多高」：哈里發塔，828 m（2026-12-28）。
    import craft_burj as K; a = K.Burj(); a.update(t)      # 塔心在原點、地面 z=0、單位公尺
試片：blender -b --factory-startup -noaudio -P craft_burj.py -- Burj 輸出資料夾 [build|check|still|motion] [寬]

外形（CTBUH、SOM 公開說明）：Y 形三翼、六角核心、27 次退縮照螺旋一翼一翼往上收，混凝土到約 601 m，上面是鋼尖塔。
三層細節：每階一圈樓板線（材質）→ 直立不鏽鋼鰭（真幾何，約 1.6 m 一片）→ 機械層百葉、露台欄杆、洗窗機、尖塔環。
動作：縮時的一天——太陽繞過去、影子掃過地面、入夜一層一層亮燈、噴泉、雲從腰間飄過。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402

TAU, V3, ss, nss, obj = C.TAU, Vector, G.ss, G.nss, G.obj
TOP = 585.
SET = [112 + (TOP - 112) * (k / 26) ** .97 for k in range(27)]           # 27 次退縮的高度
LEN = [61, 55.5, 50, 44.5, 39, 33.5, 28, 22.5, 17]                       # 每翼 9 階：外面的先停
HW = [6.6, 8.4, 9.8, 10.4, 10.4, 10.0, 9.4, 8.6, 7.6]
MECH = [(73, 80), (150, 157), (232, 239), (314, 321), (396, 403), (476, 483), (556, 562)]


def plan(L, w, rot):
    """一翼的平面：直邊＋圓鼻，鼻子兩旁各有一個小凹（實際平面是三個圓弧）。回傳點和外法線。"""
    P = [(0., -w)]
    n = max(2, int((L - w) / 1.6))
    P += [((L - w) * i / n, -w) for i in range(1, n + 1)]
    P += [(L - w + w * math.sin(a) * (1 + .05 * math.cos(6 * a)), -w * math.cos(a) * (1 + .05 * math.cos(6 * a))) for a in np.linspace(0, math.pi, max(12, int(math.pi * w / 1.6)))[1:-1]]
    P += [((L - w) * i / n, w) for i in range(n, -1, -1)]
    P = np.array(P)
    c, s = math.cos(rot), math.sin(rot)
    P = P @ np.array([[c, s], [-s, c]])
    T = np.gradient(P, axis=0)
    N = np.stack([T[:, 1], -T[:, 0]], 1)
    return P, N / np.linalg.norm(N, axis=1, keepdims=True)


class Shell:
    """收集頂點和面，最後一次做成網格，附材質參數（沿周長 u、亂數）。"""
    def __init__(self):
        self.V, self.F, self.U, self.n = [], [], [], 0

    def add(self, V, F, U=None):
        self.V.append(np.asarray(V, float))
        self.F += [tuple(int(i) + self.n for i in f) for f in F]
        self.U.append(np.zeros(len(V)) if U is None else np.asarray(U, float))
        self.n += len(V)

    def wall(self, P, z0, z1, u0=0.):
        m = len(P)
        V = np.concatenate([np.c_[P, np.full(m, z0)], np.c_[P, np.full(m, z1)]])
        u = u0 + np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        self.add(V, [(i, i + 1, m + i + 1, m + i) for i in range(m - 1)], np.r_[u, u])

    def cap(self, P, z):
        self.add(np.c_[P, np.full(len(P), z)], [tuple(range(len(P)))])

    def box(self, c, d, n, w, l, z0, z1):
        """直立薄片：沿牆方向 d 寬 w、往外 n 長 l。"""
        a = [c - d * w, c + d * w, c + d * w + n * l, c - d * w + n * l]
        self.add([(*p, z) for z in (z0, z1) for p in a], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)])

    def make(self, name, mat, parent):
        o = obj(name, np.concatenate(self.V), self.F, mat, False)
        o.data.attributes.new("u", "FLOAT", "POINT").data.foreach_set("value", np.concatenate(self.U).astype("f"))
        o.parent = parent
        return o


def glass():
    """玻璃帷幕：每層一條樓板帶、每 1.6 m 一格，每格反射角度和深淺都不同；夜裡一格一格亮。"""
    k = G.Nodes("b_glass")
    p = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Object"], p.inputs[0])
    z, u = p.outputs[2], k.attr("u")
    fz, fu = k.math("DIVIDE", z, 3.7), k.math("DIVIDE", u, 1.6)
    cell = k.N.new("ShaderNodeCombineXYZ")
    k.L.new(k.math("FLOOR", fz), cell.inputs[0])
    k.L.new(k.math("FLOOR", k.math("DIVIDE", fu, 2.)), cell.inputs[1])
    wn = k.N.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    k.L.new(cell.outputs[0], wn.inputs["Vector"])
    r = wn.outputs["Value"]
    sp = k.N.new("ShaderNodeSeparateColor")
    k.L.new(wn.outputs["Color"], sp.inputs[0])
    slab = k.rng(k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", fz), .5)), .36, .42)
    mech = None
    for a, b in MECH:
        q = k.math("MULTIPLY", k.rng(z, a - .1, a + .1), k.rng(z, b - .1, b + .1, 1, 0))
        mech = q if mech is None else k.math("ADD", mech, q)
    louv = k.rng(k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", k.math("DIVIDE", z, .55)), .5)), .1, .4)
    col = k.mix(r, (.060, .100, .140), (.150, .215, .270))
    col = k.mix(slab, col, (.44, .46, .48))
    col = k.mix(mech, col, k.mix(louv, (.030, .033, .038), (.21, .22, .235)))
    k.put(k.b.inputs["Base Color"], col)
    solid = k.math("MAXIMUM", slab, mech)
    k.put(k.b.inputs["Metallic"], k.rng(solid, 0, 1, .72, .55))
    k.put(k.b.inputs["Roughness"], k.math("ADD", k.math("MULTIPLY", solid, .30), k.rng(r, 0, 1, .07, .17)))
    k.put(k.b.inputs["Normal"], k.bump(k.noise(cell.outputs[0], .8, 2), .05, .5))
    self_on = k.N.new("ShaderNodeValue")
    self_on.name = self_on.label = "night"
    on = k.rng(k.math("SUBTRACT", self_on.outputs[0], sp.outputs[1]), .0, .04)
    lit = k.math("MULTIPLY", k.math("MULTIPLY", on, k.math("SUBTRACT", 1., solid)), k.rng(sp.outputs[2], .30, 1., 0, 1))
    k.put(k.b.inputs["Emission Color"], k.mix(sp.outputs[0], (1., .56, .22), (1., .82, .55)))
    k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", lit, 2.4))
    return k.m, self_on


class Burj:
    speed, clip, near = 0., 40000, 5.
    t0, dt, tstill = 0., .75, 1.6

    def __init__(self, parent=None):
        e = self.root = bpy.data.objects.new("burj", None)
        bpy.context.scene.collection.objects.link(e)
        e.parent = parent
        gm, self.night = glass()
        self.led = []
        steel, spm = [self.lit(C.paint(n_, (.66, .68, .70), .24, 1., scale=.05, grime=.12, micro=.02), e_) for n_, e_ in (("b_steel", .55), ("b_spire", 1.3))]
        dark = C.paint("b_dark", (.08, .085, .09), .5, .3, scale=.1)
        conc = C.paint("b_terrace", (.50, .47, .42), .8, scale=.2)
        A, B, D, T = Shell(), Shell(), Shell(), Shell()
        self.tiers = []
        for w in range(3):
            rot = math.pi / 2 + w * TAU / 3
            prev = 0.
            for j in range(9):
                top = SET[3 * j + w]
                self.tiers.append((w, j, top))
                P, N = plan(LEN[j], HW[j], rot)
                z0 = 0. if j == 0 else max(0., SET[3 * (j - 1) + w] - 40 if HW[j] <= HW[j - 1] else 0.)
                A.wall(P, z0, top, w * 100)
                T.cap(P * .998, top)
                d = np.stack([-N[:, 1], N[:, 0]], 1)
                for i in range(1, len(P) - 1):                                                    # 直立鰭，過頂 1.2 m 當欄杆柱
                    B.box(P[i], d[i], N[i], .085, .62 if i % 2 else .42, z0, top + 1.2)
                B.wall(P + N * .30, top + .95, top + 1.10)
                for q in np.arange(z0 + 3.7 - z0 % 3.7, top, 3.7 * 3):                               # 每三層一圈凸緣
                    a, b = P + N * .05, P + N * .34
                    m = len(P)
                    B.add([(*x, q) for x in a] + [(*x, q) for x in b] + [(*x, q + .22) for x in b], [(i, i + 1, m + i + 1, m + i) for i in range(m - 1)] + [(m + i, m + i + 1, 2 * m + i + 1, 2 * m + i) for i in range(m - 1)])
                if j < 8:                                                                            # 露台上的洗窗機和設備
                    c = np.array([math.cos(rot), math.sin(rot)])
                    s = np.array([-c[1], c[0]])
                    q = c * (LEN[j] - 3.2)
                    D.box(q, s, c, 1.3, 1.9, top, top + 1.7)
                    D.box(q + s * 2.4, s, c, .35, 2.8, top + 1.2, top + 1.6)
        hexa = lambda r, n=6: np.array([(r * math.cos(TAU * i / n + math.pi / 6), r * math.sin(TAU * i / n + math.pi / 6)) for i in range(n + 1)])
        z = 0.
        for r, z1 in ((13.5, 598), (10.2, 622), (8.0, 646)):
            H = hexa(r, 36)
            A.wall(H, z, z1, 400)
            T.cap(H[:-1], z1)
            for i in range(36):
                n = H[i] / r
                B.box(H[i], np.array([-n[1], n[0]]), n, .09, .5, max(560, z), z1 + 1.1)
            z = z1
        S = [(646, 5.6), (668, 5.4), (668.1, 4.4), (694, 4.2), (694.1, 3.3), (722, 3.0), (722.1, 2.25), (752, 2.0), (752.1, 1.35), (786, 1.05), (786.1, .55), (827, .22), (828, .05)]
        a = np.arange(33) * TAU / 32
        X = Shell()
        for (z0, r0), (z1, r1) in zip(S, S[1:]):
            V = [(r * math.cos(q), r * math.sin(q), z) for z, r in ((z0, r0), (z1, r1)) for q in a]
            X.add(V, [(i, i + 1, 34 + i, 33 + i) for i in range(32)])
        for q in np.arange(650, 786, 4.):                                                          # 尖塔的環和直肋
            r = np.interp(q, [s[0] for s in S], [s[1] for s in S])
            X.wall(np.c_[np.cos(a), np.sin(a)] * (r + .22), q, q + .35)
        for q in range(12):
            n = np.array([math.cos(q * TAU / 12), math.sin(q * TAU / 12)])
            for (z0, r0), (z1, r1) in list(zip(S, S[1:]))[:9:2]:
                X.box(n * (r1 - .05), np.array([-n[1], n[0]]), n, .10, .45, z0, z1)
        for sh, nm, m in ((A, "glass", gm), (B, "fins", steel), (D, "bmu", dark), (T, "terrace", conc), (X, "spire", spm)):
            sh.make(nm, m, e)
        b = G.flat("b_beacon", (1, .1, .05), .4)
        n = next(x for x in b.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
        n.inputs["Emission Color"].default_value = (1, .06, .03, 1)
        self.beacon = n.inputs["Emission Strength"]
        for z, r in ((828, .7), (752, 1.6), (646, 5.8)):
            o = G.ball((0, 0, z), (r, r, .8), 12)
            o.parent = e
            o.data.materials.append(b)

    def lit(self, m, e):
        n = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
        n.inputs["Emission Color"].default_value = (.72, .84, 1., 1)
        self.led.append((n.inputs["Emission Strength"], e))
        return m

    def day(self, t):
        """縮時：t 0→6 秒＝下午到入夜。回傳 0–1。"""
        return ss(t, .0, 6.4)

    def update(self, t):
        d = self.day(t)
        self.night.outputs[0].default_value = .46 * ss(d, .50, .98)
        for k_, e_ in self.led:
            k_.default_value = e_ * ss(d, .62, .92)
        self.beacon.default_value = (2 + 10 * ss(math.sin(t * TAU / 1.4), .2, .8)) * ss(d, .5, .7)

    def check(self):
        V = np.array([v.co.z for o in self.root.children for v in o.data.vertices])
        t = sorted(x[2] for x in self.tiers)
        print("TRIS CHECK 頂 %.1f m｜退縮 %d 次 %.0f–%.0f｜螺旋 %s｜面數 %d" % (V.max(), len(t), t[0], t[-1], [x[0] for x in sorted(self.tiers, key=lambda x: x[2])][:6], sum(len(o.data.polygons) for o in self.root.children)))


# ---------------------------------------------------------------- 場景：市區、水池、噴泉、海、霧
def city(a):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("sky")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    tc, sp, rp = N.new("ShaderNodeTexCoord"), N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeValToRGB")
    L.new(tc.outputs["Generated"], sp.inputs[0])
    L.new(sp.outputs[2], rp.inputs[0])
    L.new(rp.outputs[0], bg.inputs[0])
    cr = rp.color_ramp
    cr.elements[0].position, cr.elements[1].position = 0., .8
    cr.elements.new(.08)
    cr.elements.new(.30)
    SKY = [[(.86, .72, .56), (.70, .70, .68), (.34, .48, .66), (.10, .22, .44)], [(1.0, .42, .16), (.72, .38, .30), (.24, .24, .40), (.05, .09, .22)], [(.15, .10, .11), (.055, .060, .11), (.016, .024, .062), (.006, .010, .030)]]
    sd = bpy.data.lights.new("sun", "SUN")
    sd.angle = .010
    sun = bpy.data.objects.new("sun", sd)
    sc.collection.objects.link(sun)
    fogs = []

    def fogged(k, dens=.00016):
        fg, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeMixShader")
        cd = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
        k.L.new(k.math("SUBTRACT", 1., k.math("POWER", 2.71828, k.math("MULTIPLY", cd, -dens))), mx.inputs[0])
        k.L.new(k.b.outputs[0], mx.inputs[1])
        k.L.new(fg.outputs[0], mx.inputs[2])
        k.L.new(mx.outputs[0], next(n for n in k.N if n.type == "OUTPUT_MATERIAL").inputs[0])
        fogs.append(fg)
    rng = np.random.default_rng(12)
    # 鄰近大樓
    k = G.Nodes("block")
    ge = k.N.new("ShaderNodeNewGeometry")
    p, n = k.N.new("ShaderNodeSeparateXYZ"), k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(ge.outputs["Position"], p.inputs[0])
    k.L.new(ge.outputs["Normal"], n.inputs[0])
    hz = k.math("ADD", k.math("MULTIPLY", p.outputs[0], k.math("ABSOLUTE", n.outputs[1])), k.math("MULTIPLY", p.outputs[1], k.math("ABSOLUTE", n.outputs[0])))
    tn = k.attr("tone")
    r2 = k.math("FRACT", k.math("MULTIPLY", tn, 7.31))
    fz, fu = k.math("DIVIDE", p.outputs[2], k.rng(r2, 0, 1, 3.4, 5.2)), k.math("DIVIDE", hz, k.rng(k.math("FRACT", k.math("MULTIPLY", tn, 13.7)), 0, 1, 2.4, 7.5))
    isg = k.math("GREATER_THAN", tn, .55)                                                     # 近一半是整片玻璃帷幕
    cb = k.N.new("ShaderNodeCombineXYZ")
    for i, s in enumerate((k.math("FLOOR", fz), k.math("FLOOR", k.math("DIVIDE", fu, 5.)), tn)):
        k.L.new(s, cb.inputs[i])
    wn = k.N.new("ShaderNodeTexWhiteNoise")
    k.L.new(cb.outputs[0], wn.inputs["Vector"])
    side = k.rng(k.math("ABSOLUTE", n.outputs[2]), .5, .6, 1, 0)
    win = k.math("MULTIPLY", k.math("MULTIPLY", k.rng(k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", fz), .5)), k.rng(isg, 0, 1, .26, .40), k.rng(isg, 0, 1, .33, .45), 1, 0), k.rng(k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", fu), .5)), k.rng(isg, 0, 1, .28, .455), k.rng(isg, 0, 1, .34, .49), 1, 0)), side)
    wall = k.mix(isg, k.mix(k.math("GREATER_THAN", r2, .62), (.40, .335, .26), k.mix(k.math("GREATER_THAN", r2, .82), (.62, .60, .57), (.13, .10, .080))), (.24, .26, .28))
    k.put(k.b.inputs["Base Color"], k.mix(win, wall, k.mix(isg, (.050, .070, .085), k.mix(r2, (.060, .130, .185), (.030, .055, .060)))))
    k.put(k.b.inputs["Roughness"], k.rng(win, 0, 1, .8, .12))
    k.put(k.b.inputs["Metallic"], k.math("MULTIPLY", k.math("MULTIPLY", win, isg), .65))
    nv = k.N.new("ShaderNodeValue")
    sc3 = k.N.new("ShaderNodeSeparateColor")
    k.L.new(wn.outputs["Color"], sc3.inputs[0])
    k.put(k.b.inputs["Emission Color"], k.mix(sc3.outputs[1], (1., .52, .20), (.80, .88, 1.)))
    k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", win, k.math("MULTIPLY", k.rng(k.math("SUBTRACT", nv.outputs[0], wn.outputs["Value"]), .0, .03), k.rng(sc3.outputs[2], 0, 1, .25, 1.5))))
    fogged(k)
    S, tone = Shell(), []

    def block(x, y, wx, wy, h, tn):
        q0 = S.n
        kd = int(tn * 997) % 6 if h > 55 else 0
        lv = {0: ((1, 1, 0, h), (.5, .4, h, h + 4)), 1: ((1, 1, 0, h * .55), (.80, .80, h * .55, h * .82), (.58, .58, h * .82, h), (.10, .05, h, h * 1.14)), 2: ((1, .72, 0, h),), 3: ((1.25, 1.25, 0, 16), (.8, .8, 16, h), (.62, .62, h, h * 1.04)),
              4: ((1, .94, 0, h * .5), (.94, .80, h * .5, h * .8), (.80, .45, h * .8, h), (.06, .02, h, h * 1.18)), 5: ((.9, .9, 0, h), (.96, .96, h, h + 3))}[kd]
        ns = 20 if kd in (4, 5) else 4
        for s0, s1, z0, z1 in lv:
            V = []
            for sx, z in ((s0, z0), (s1, z1)):
                for q_ in range(ns):
                    a_ = TAU * (q_ + .5) / ns
                    if ns == 4:
                        V.append((x + wx * sx * (1 if math.cos(a_) > 0 else -1), y + wy * sx * (1 if math.sin(a_) > 0 else -1), z * (1 if z == z0 or kd != 2 or math.cos(a_) > 0 else .86)))
                    else:
                        V.append((x + wx * sx * math.cos(a_), y + wy * sx * math.sin(a_), z))
            S.add(V, [(q_, (q_ + 1) % ns, ns + (q_ + 1) % ns, ns + q_) for q_ in range(ns)] + [tuple(range(ns, 2 * ns))])
        tone.extend([tn] * (S.n - q0))
    for i in range(2600):
        r, q = 260 + 6200 * rng.random() ** 1.5, rng.uniform(0, TAU)
        x, y = r * math.cos(q), r * math.sin(q)
        x, y = round(x / 74) * 74 + rng.uniform(-8, 8), round(y / 74) * 74 + rng.uniform(-8, 8)
        if math.hypot(x, y) < 230 or (-330 < x < 330 and -620 < y < -90) or y > 4200:
            continue
        hi = rng.random() ** 5 * (300 if r < 2200 else 180)
        if y < 150 and r < 2400 or r < 520:                                                      # 鏡頭這一側只留矮房子，塔才看得到腳
            hi = 0
            if y < -90 and abs(x - 560 * y / -1330) < 260:
                continue
        block(x, y, rng.uniform(13, 26), rng.uniform(13, 26), rng.uniform(10, 34) + hi, rng.random())
    bl = S.make("blocks", k.m, None)
    bl.data.attributes.new("tone", "FLOAT", "POINT").data.foreach_set("value", np.array(tone, "f"))
    # 地面、道路、海
    k = G.Nodes("sand")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    p = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(oc, p.inputs[0])
    road = None
    for i in (0, 1):
        q = k.rng(k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", k.math("ADD", k.math("DIVIDE", p.outputs[i], 148.), 0.)), .5)), .43, .44)
        road = q if road is None else k.math("MAXIMUM", road, q)
    g1, g2 = k.noise(oc, .004, 6), k.noise(oc, .05, 6)
    col = k.mix(g2, (.36, .285, .200), (.50, .41, .295))
    col = k.mix(k.rng(g1, .5, .6), col, (.085, .115, .050))
    col = k.mix(road, col, (.075, .075, .080))
    sea = k.rng(k.math("ADD", p.outputs[1], k.math("MULTIPLY", g1, 900.)), 4600, 4640)
    k.put(k.b.inputs["Base Color"], k.mix(sea, col, (.02, .10, .13)))
    k.put(k.b.inputs["Roughness"], k.rng(sea, 0, 1, .9, .15))
    nr = k.N.new("ShaderNodeValue")
    mv = k.N.new("ShaderNodeVectorMath")
    k.L.new(oc, mv.inputs[0])
    k.put(k.b.inputs["Emission Color"], (1., .50, .16))
    k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", k.math("MULTIPLY", road, k.rng(k.noise(mv.outputs[0], .12, 2), .50, .62)), nr.outputs[0]))
    fogged(k)
    n, R = 60, 30000
    obj("ground", [((i / n - .5) * R, (j / n - .5) * R, 0) for i in range(n + 1) for j in range(n + 1)], [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)], k.m)
    # 池邊廣場、水池
    pave = C.paint("pave", (.50, .44, .36), .75, scale=.08, micro=.05)
    q = np.linspace(0, TAU, 97)[:-1]
    edge = lambda f: [((250 + 34 * math.sin(3 * u + 1)) * math.cos(u) * f, -300 + (145 + 26 * math.sin(2 * u)) * math.sin(u) * f) for u in q]
    obj("plaza", [(*c, .3) for c in edge(1.16)], [tuple(range(96))], pave)
    k = G.Nodes("lake")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    k.put(k.b.inputs["Base Color"], (.012, .085, .105))
    k.b.inputs["Roughness"].default_value = .05
    k.put(k.b.inputs["Normal"], k.bump(k.noise(oc, .30, 4), .10, .5))
    obj("lake", [(*c, .6) for c in edge(1.)], [tuple(range(96))], k.m)
    H = [((118 + 34 * math.cos(3 * (u + math.pi / 2)) + 9 * math.cos(9 * u)) * math.cos(u), -12 + (118 + 34 * math.cos(3 * (u + math.pi / 2)) + 9 * math.cos(9 * u)) * math.sin(u)) for u in q]      # 裙樓：跟著三翼的花瓣形，不是一塊圓餅
    obj("podium", [(*c, z) for z in (0, 6) for c in H] + [(c[0] * .72, c[1] * .72, 11) for c in H], [(i, (i + 1) % 96, 96 + (i + 1) % 96, 96 + i) for i in range(96)] + [(96 + i, 96 + (i + 1) % 96, 192 + (i + 1) % 96, 192 + i) for i in range(96)] + [tuple(range(192, 288))], C.paint("podium", (.40, .37, .32), .6, scale=.06))
    # 噴泉：一排弧線上的水柱，高度跟著音樂走
    jets = []
    wm = G.Nodes("jet")
    wm.put(wm.b.inputs["Base Color"], (.85, .92, .97))
    wm.b.inputs["Emission Color"].default_value, wm.b.inputs["Emission Strength"].default_value = (.8, .9, 1, 1), .28
    g = wm.attr("u")
    wm.put(wm.b.inputs["Alpha"], wm.math("MULTIPLY", wm.rng(g, 0, 1, .55, .0), wm.rng(wm.noise(wm.N.new("ShaderNodeTexCoord").outputs["Object"], 2.4, 5), .40, .62, .08, 1)))
    wm.m.surface_render_method = "BLENDED"
    for i in range(54):
        f = i / 53
        x, y = -215 + 330 * f, -330 + 70 * math.sin(f * TAU)
        V = [((.22 + 1.15 * h ** 2.2) * math.cos(c), (.22 + 1.15 * h ** 2.2) * math.sin(c), h) for h in np.linspace(0, 1, 9) for c in np.arange(10) * TAU / 10]
        o = obj("jet", V, [(r * 10 + c, r * 10 + (c + 1) % 10, r * 10 + 10 + (c + 1) % 10, r * 10 + 10 + c) for r in range(8) for c in range(10)], wm.m)
        o.data.attributes.new("u", "FLOAT", "POINT").data.foreach_set("value", np.repeat(np.linspace(0, 1, 9), 10).astype("f"))
        o.location = (x, y, .6)
        o.visible_shadow = False
        jets.append((o, f))
    # 低雲：腰間的薄片雲
    import craft_titan
    clouds = craft_titan.Dust(lambda t: [], n=70, ev=5, col=(.95, .93, .90), seed=6)
    r = np.random.default_rng(8)
    CL = r.uniform((-1300, 120, 250), (700, 1500, 460), (5, 3))
    OF, SZ = r.normal(0, 1, (5, 70, 3)) * (170, 90, 16), r.uniform(45, 110, (5, 70))

    mixn = clouds.em.inputs[0].links[0].from_node
    cloud_ramp = [q for q in mixn.inputs if q.type == "RGBA"]
    fl = bpy.data.lights.new("flood", "SPOT")                                                    # 入夜打在塔身和尖塔上的投光燈
    fl.color, fl.spot_size, fl.spot_blend, fl.shadow_soft_size = (1, .80, .58), math.radians(62), .6, 8
    fo = bpy.data.objects.new("flood", fl)
    sc.collection.objects.link(fo)
    fo.location = (330, -140, 60)
    fo.rotation_euler = (V3((0, 0, 600)) - fo.location).to_track_quat("-Z", "Y").to_euler()

    def put_clouds(t):
        M = sc.camera.rotation_euler.to_matrix()
        rx, up = np.array(M.col[0]), np.array(M.col[1])
        c = (CL[:, None] + OF + np.array([95. * t, 0, 0])).reshape(-1, 3)
        s = SZ.reshape(-1, 1)
        P = np.stack([c + s * (rx * a + up * b * .5) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1)
        clouds.o.data.vertices.foreach_set("co", P.astype("f").ravel())
        clouds.o.data.attributes["da"].data.foreach_set("value", np.full(len(P) * 4, .16, "f"))
        clouds.o.data.update()

    def step(t):
        d = a.day(t)
        u = d * 2
        i = min(1, int(u))
        f = u - i
        S_ = [[(1 - f) * x + f * y for x, y in zip(p, q)] for p, q in zip(SKY[i], SKY[i + 1])]
        for e, c in zip(cr.elements, S_):
            e.color = (*c, 1)
        bg.inputs[1].default_value = .62 - .10 * d
        for fg in fogs:
            fg.inputs[0].default_value = (*[c * (.60 - .08 * d) for c in S_[0]], 1)
        el, az = math.radians(34 - 40 * d), math.radians(-128 - 62 * d)                          # 太陽往西落
        sun.rotation_euler = V3((math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))).to_track_quat("Z", "Y").to_euler()
        sd.energy = 5.2 * ss(math.degrees(el), -1.5, 14) + .10
        sd.color = (1, .50 + .38 * ss(math.degrees(el), 0, 26), .24 + .52 * ss(math.degrees(el), 0, 26))
        nv.outputs[0].default_value = .30 * ss(d, .40, 1.)
        nr.outputs[0].default_value = 3.2 * ss(d, .55, .9)
        mv.inputs[1].default_value = (55 * t, 55 * t, 0)
        for o, q in jets:
            o.scale = (1.4, 1.4, 8 + 48 * (.5 + .5 * math.sin(t * 1.7 - q * 9)) ** 2)
        put_clouds(t)
        lit = ss(math.degrees(el), -3, 16)                                                       # 雲跟著天光變暗、傍晚染橘
        for m_ in (0, 1):
            c = [(.030, .032, .048)[q] * (1 - lit) + ((.95, .93, .90)[q] * (1 - g_) + (1., .45, .22)[q] * g_) * lit for q in range(3) for g_ in (1 - ss(math.degrees(el), 4, 22),)]
            cloud_ramp[m_].default_value = (*[x * (.70, 1.)[m_] for x in c], 1)
        fl.energy = 4.5e7 * ss(d, .55, .85)
    return step


G.VIEWS["Burj"] = [((420, -1080, 40), (0, 0, 405), 29), ((190, -300, 520), (0, 0, 655), 34), ((62, -150, 300), (0, -8, 318), 40), ((-330, -520, 26), (0, 0, 190), 26)]
G.MVIEW["Burj"] = ((420, -1080, 40), (0, 0, 405), 29)

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    keep = {}

    def make():
        keep["a"] = Burj()
        return keep["a"]
    G.SCENE["Burj"] = lambda: city(keep["a"])
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
