"""「巨人有多高」的兩座山（2026-12-28）：聖母峰 8,848.86 m、火星奧林帕斯山 21.9 km。單位 1＝1 公里，+Y 北、+X 東，z＝高程。
    import craft_peaks as P; a = P.Everest(); a.update(t)      # 或 P.Olympus()
試片：blender -b --factory-startup -noaudio -P craft_peaks.py -- Everest 輸出資料夾 [check|still|motion] [寬]

做法：真實山頭和鞍部的經緯度、高度 → 山脊折線 → 每點取「山脊高 − 坡度×距離」的最大值 → 水流侵蝕（整批水滴一起走，numpy）→ 雪只留在夠緩的坡。
侵蝕結果存在 _cache，第二次不用重算。動作：峰頂旗雲（被西風扯出去的雪煙）、雲海從谷裡漫上來、陽光掃過山面。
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
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_cache")


def bil(H, x, y):
    n, m = H.shape
    x, y = np.clip(x, 0, n - 1.001), np.clip(y, 0, m - 1.001)
    i, j = x.astype(int), y.astype(int)
    u, v = x - i, y - j
    return (H[i, j] * (1 - u) + H[i + 1, j] * u) * (1 - v) + (H[i, j + 1] * (1 - u) + H[i + 1, j + 1] * u) * v


def vnoise(X, Y, f, seed, octv=5, gain=.5, ridged=False):
    """格點亂數的平滑雜訊（數層）。"""
    r = np.random.default_rng(seed)
    out, amp = np.zeros_like(X), 1.
    for o in range(octv):
        T = r.uniform(-1, 1, (256, 256))
        x, y = X * f + 17.3 * o, Y * f - 9.1 * o
        i, j = np.floor(x).astype(int), np.floor(y).astype(int)
        u, v = x - i, y - j
        u, v = u * u * u * (u * (6 * u - 15) + 10), v * v * v * (v * (6 * v - 15) + 10)
        g = lambda a, b: T[(i + a) % 256, (j + b) % 256]
        n = (g(0, 0) * (1 - u) + g(1, 0) * u) * (1 - v) + (g(0, 1) * (1 - u) + g(1, 1) * u) * v
        out += amp * ((1 - 2 * np.abs(n)) if ridged else n)
        amp *= gain
        f *= 2.03
    return out


def erode(H, cell, drops=260000, steps=70, seed=1, cap=3.2, take=.32, drop=.22):
    """水流侵蝕：一批一批水滴沿坡往下，流得快就挖、慢就放。H、cell 同單位。"""
    H = H.copy()
    n, m = H.shape
    r = np.random.default_rng(seed)
    per = 13000
    for b in range(drops // per):
        x, y = r.uniform(2, n - 3, per), r.uniform(2, m - 3, per)
        dx, dy, v, w, s = np.zeros(per), np.zeros(per), np.ones(per), np.ones(per), np.zeros(per)
        for _ in range(steps):
            h = bil(H, x, y)
            gx, gy = bil(H, x + .5, y) - bil(H, x - .5, y), bil(H, x, y + .5) - bil(H, x, y - .5)
            dx, dy = dx * .35 - gx * .65, dy * .35 - gy * .65
            l_ = np.hypot(dx, dy) + 1e-9
            dx, dy = dx / l_, dy / l_
            X, Y = np.clip(x + dx, 1, n - 3), np.clip(y + dy, 1, m - 3)
            dh = bil(H, X, Y) - h
            c = np.maximum(-dh / cell, .015) * v * w * cap * cell * .12
            q = np.where((s > c) | (dh > 0), np.where(dh > 0, -np.minimum(dh, s), -(s - c) * drop), np.minimum((c - s) * take, np.maximum(-dh, 0) * .5))
            i, j = x.astype(int), y.astype(int)
            u, k = x - i, y - j
            for a_, b_, wt in ((0, 0, (1 - u) * (1 - k)), (1, 0, u * (1 - k)), (0, 1, (1 - u) * k), (1, 1, u * k)):
                np.add.at(H, (i + a_, j + b_), -q * wt)
            s = s + q
            v = np.sqrt(np.maximum(.05, v * v - dh / cell * .5))
            v = np.minimum(v, 3.)
            w *= .985
            x, y = X, Y
    return H


def relax(H, cell, slope, it):
    """崩塌：比 slope 陡的地方往下填。"""
    for _ in range(it):
        for ax in (0, 1):
            for sg in (1, -1):
                d = H - np.roll(H, sg, ax)
                e = np.maximum(0, d - slope * cell) * .22
                H = H - e + np.roll(e, -sg, ax)
    return H


def grid(name, x, y, H, mat, parent=None):
    n, m = H.shape
    X, Y = np.meshgrid(x, y, indexing="ij")
    V = np.stack([X, Y, H], -1).reshape(-1, 3).astype("f")
    i = np.arange((n - 1) * m).reshape(n - 1, m)[:, :-1].ravel()
    F = np.stack([i, i + m, i + m + 1, i + 1], 1)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.ravel())
    me.loops.add(F.size)
    me.loops.foreach_set("vertex_index", F.ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(len(F)) * 4)
    me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
    me.update(calc_edges=True)
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    return o


def put(o, name, val):
    o.data.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", np.asarray(val, "f").ravel())


def haze(k, col, dens, top=.95):
    fg, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeMixShader")
    fg.inputs[0].default_value = (*col, 1)
    cd = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
    k.L.new(k.math("MULTIPLY", k.math("SUBTRACT", 1., k.math("POWER", 2.71828, k.math("MULTIPLY", cd, -dens))), top), mx.inputs[0])
    k.L.new(k.b.outputs[0], mx.inputs[1])
    k.L.new(fg.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(n for n in k.N if n.type == "OUTPUT_MATERIAL").inputs[0])


def sky(cols, strength, dip=0.):
    """cols＝[(仰角 sin, 顏色)]。"""
    w = bpy.data.worlds.new("sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    sp, rp = N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeValToRGB")
    L.new(N.new("ShaderNodeTexCoord").outputs["Generated"], sp.inputs[0])
    ad = N.new("ShaderNodeMath")                                                              # 站得高，地平線會往下掉（星球是彎的）
    ad.inputs[1].default_value = dip
    L.new(sp.outputs[2], ad.inputs[0])
    L.new(ad.outputs[0], rp.inputs[0])
    L.new(rp.outputs[0], bg.inputs[0])
    cr = rp.color_ramp
    cr.elements[0].position, cr.elements[0].color = cols[0][0], (*cols[0][1], 1)
    cr.elements[1].position, cr.elements[1].color = cols[-1][0], (*cols[-1][1], 1)
    for q, c in cols[1:-1]:
        cr.elements.new(q).color = (*c, 1)
    bg.inputs[1].default_value = strength
    return ad.inputs[1]


def sunlamp(d, col, e, ang=.006, shadow=True):
    l_ = bpy.data.lights.new("sun", "SUN")
    l_.energy, l_.color, l_.angle, l_.use_shadow = e, col, ang, shadow
    o = bpy.data.objects.new("sun", l_)
    bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = V3(d).to_track_quat("Z", "Y").to_euler()
    return o


# ---------------------------------------------------------------- 聖母峰
class Everest:
    speed, near, clip = 0., .02, 400
    t0, dt, tstill = .4, .75, 2.6
    PK = dict(ev=(0, 0, 8.849), ss=(.10, -.22, 8.749), se=(.42, -1.00, 8.35), sc=(.50, -1.68, 7.906), lo=(.82, -2.94, 8.516), lw=(-.55, -2.86, 7.95), nu=(-3.44, -2.45, 7.861), nw=(-5.2, -3.1, 6.6), ls=(2.0, -3.1, 8.383), le=(4.6, -3.7, 7.2),
              ne=(1.75, .95, 8.383), n2=(3.4, 1.7, 7.3), n3=(5.6, 2.6, 6.5), no=(-.35, 1.75, 7.02), ch=(-1.06, 4.07, 7.543), cn=(-1.5, 6.6, 6.6), n1=(.15, .75, 8.2), w1=(-1.0, .15, 7.95), ws=(-2.35, .42, 7.268), wk=(-4.0, 1.1, 6.6), lh=(-5.6, 1.9, 6.0),
              pu=(-9.5, 3.0, 7.161), pl=(-10.5, .4, 6.3), ps=(-7.6, 5.6, 6.6), ma=(16.1, -10.9, 8.485), mw=(12.6, -7.6, 7.3), me=(19, -13, 6.9), am=(-6.3, -14.1, 6.812), as_=(-6.6, -11.5, 6.0), ta=(-15.5, -8.3, 6.501), ch2=(-20, 9.5, 8.188), gy=(-25, 6, 7.95))
    RG = ["ev ss se sc lo", "lo lw nu nw", "lo ls le", "ev n1 ne n2 n3", "n1 no ch cn", "ev w1 ws wk lh", "pl pu ps", "mw ma me", "as_ am", "ta ta", "ch2 gy"]

    def __init__(self, parent=None):
        f = os.path.join(CACHE, "everest_v4.npz")
        n = 1150
        s = np.linspace(-1, 1, n)
        self.x = self.y = s * 11.5
        if os.path.exists(f):
            self.H = np.load(f)["H"].astype(float)
        else:
            X, Y = np.meshgrid(self.x, self.y, indexing="ij")
            H = self.raw(X, Y)
            c = self.x[1] - self.x[0]
            H = erode(H, c, 360000, 80, 1, 3.6, .30, .07)
            H = relax(H, c, 1.9, 6)
            R_ = np.hypot(X, Y)
            m_ = H.shape[0] // 2
            H += (8.849 - H[m_ - 3:m_ + 4, m_ - 3:m_ + 4].max()) * np.exp(-(R_ / .30) ** 2)            # 侵蝕掉的一點點補回峰頂（同一個形狀往上抬，不加圓錐）
            cap = 8.843 - .22 * R_
            H = np.where((H > cap) & (R_ > .05) & (R_ < 2.2), cap - .3 * np.log1p((H - cap) / .3) * .2, H)
            os.makedirs(CACHE, exist_ok=True)
            np.savez_compressed(f, H=H.astype("f"))
            self.H = H
        far = np.linspace(-1, 1, 420) * 62
        FX, FY = np.meshgrid(far, far, indexing="ij")
        FH = self.raw(FX, FY)
        ins = np.minimum(nss(np.abs(FX), 11.3, 10.6), nss(np.abs(FY), 11.3, 10.6))
        FH -= 3. * ins                                                                            # 近景的範圍讓開
        m = self.rock()
        self.o = grid("everest", self.x, self.y, self.H, m, parent)
        self.f = grid("range", far, far, FH, m, parent)
        for o, H, d in ((self.o, self.H, self.x[1] - self.x[0]), (self.f, FH, far[1] - far[0])):
            gx, gy = np.gradient(H, d)
            sm = H.copy()
            for _ in range(14 if o is self.o else 2):
                sm = (sm + np.roll(sm, 1, 0) + np.roll(sm, -1, 0) + np.roll(sm, 1, 1) + np.roll(sm, -1, 1)) / 5
            put(o, "steep", np.hypot(gx, gy))
            put(o, "hollow", (sm - H) / d)

    def raw(self, X, Y):
        wf = .30 * nss(np.hypot(X, Y), .15, 2.)                                                   # 扭曲座標在主峰收到 0，不然峰頂會被推走
        wx, wy = X + wf * vnoise(X, Y, .55, 3, 4), Y + wf * vnoise(X, Y, .55, 4, 4)
        base = 5.15 + .10 * np.hypot(X, Y) * 0 + .42 * vnoise(X, Y, .16, 9, 5, .5, True) + .55 * nss(np.hypot(X + 1.7, Y + 1.0), 3.4, .8)
        H = base.copy()
        for r in self.RG:
            P = [np.array(self.PK[q]) for q in r.split()]
            for a, b in zip(P, P[1:]):
                ab = b[:2] - a[:2]
                L = ab @ ab + 1e-9
                u = np.clip(((wx - a[0]) * ab[0] + (wy - a[1]) * ab[1]) / L, 0, 1)
                d = np.hypot(wx - a[0] - u * ab[0], wy - a[1] - u * ab[1])
                h = a[2] + (b[2] - a[2]) * u + .035 * vnoise(X * 3, Y * 3, 1., 5, 3) * np.clip(u * (1 - u) * 4, 0, 1)
                q = h - 1.42 * d ** .92 + .10 * d * d                                              # 上陡下緩的坡
                q = np.where(d > 5.5, -9, q)
                k = .10
                H = np.logaddexp(H / k, q / k) * k
        up = nss(H, 5.3, 6.4)
        H += up * (.16 * vnoise(X, Y, 1.5, 7, 6, .52, True) - .10) * nss(np.hypot(X, Y), .05, .9)
        return H

    def rock(self, hz=.0125, zmap=None):
        k = G.Nodes("ev_rock")
        oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
        p = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(oc, p.inputs[0])
        z = p.outputs[2] if zmap is None else k.math("ADD", k.math("MULTIPLY", p.outputs[2], zmap[0]), zmap[1])      # 對照用：整座都當成雪線以上來上色
        a, b, c = k.noise(oc, 1.3, 8), k.noise(oc, 9, 8, .65), k.noise(oc, 60, 6, .65)
        dip = k.math("ADD", k.math("ADD", z, k.math("MULTIPLY", p.outputs[1], .16)), k.math("MULTIPLY", k.math("SUBTRACT", a, .5), .35))      # 岩層往北緩傾
        st = k.N.new("ShaderNodeTexNoise")
        st.noise_dimensions = "1D"
        st.inputs["Scale"].default_value, st.inputs["Detail"].default_value = 16., 10
        k.L.new(dip, st.inputs["W"])
        rock = k.mix(k.rng(st.outputs["Fac"], .35, .65), (.078, .068, .062), (.150, .130, .116))
        yb = k.math("MULTIPLY", k.rng(dip, 8.22, 8.28), k.rng(dip, 8.36, 8.44, 1, 0))               # 黃帶（Yellow Band）：約 8,200–8,500 m 的淺色石灰岩
        rock = k.mix(k.math("MULTIPLY", yb, k.rng(b, .3, .7, .35, .8)), rock, (.30, .225, .145))
        rock = k.mix(k.math("MULTIPLY", k.rng(c, .4, .7), .4), rock, (.030, .028, .028))
        n = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.N.new("ShaderNodeNewGeometry").outputs["Normal"], n.inputs[0])
        s = k.math("ADD", k.attr("steep"), k.math("MULTIPLY", k.math("SUBTRACT", b, .5), 1.3 if zmap is None else .8))
        s = k.math("ADD", s, k.math("MULTIPLY", k.math("SUBTRACT", c, .5), 1.5 if zmap is None else .15))                    # 細的一層：雪緣碎成粉，不是一塊貼片
        s = k.math("ADD", s, k.math("MULTIPLY", k.math("SUBTRACT", k.noise(oc, 15, 5, .6, (1, 1, .10)), .5), 1.7 if zmap is None else .7))      # 順坡的雪溝
        s = k.math("SUBTRACT", s, k.math("MULTIPLY", k.attr("hollow"), .9))                        # 凹溝積雪、突出的地方露岩
        s = k.math("ADD", s, k.math("MULTIPLY", k.math("ADD", n.outputs[1], n.outputs[0]), -.22))   # 迎西風和向陽面雪少
        snow = k.math("MULTIPLY", k.rng(s, 1.55, 2.25, 1, 0), k.rng(k.math("ADD", z, k.math("MULTIPLY", b, .6)), 5.55, 6.0))
        ice = k.math("MULTIPLY", k.rng(k.attr("steep"), .0, .30, 1, 0), k.rng(z, 5.2, 6.3, .55, 0))
        debris = k.mix(b, (.17, .155, .14), (.34, .32, .30))
        rock = k.mix(k.rng(z, 5.35, 5.8, 1, 0), rock, debris)
        col = k.mix(snow, rock, k.mix(k.rng(a, .3, .7), (.80, .84, .90), (.90, .91, .93)))
        k.put(k.b.inputs["Base Color"], col)
        k.put(k.b.inputs["Roughness"], k.rng(snow, 0, 1, .92, .55))
        k.b.inputs["Specular IOR Level"].default_value = .3
        rough = k.math("SUBTRACT", 1., k.math("MULTIPLY", snow, .82))
        fl = k.noise(oc, 26, 5, .6, (1, 1, .12))                                                     # 冰雪面上順坡的溝（flutings）
        nn = k.bump(k.math("MULTIPLY", c, rough), .8, .030, k.bump(k.math("MULTIPLY", b, rough), .9, .11, k.bump(k.math("MULTIPLY", fl, snow), .35, .035)))
        k.put(k.b.inputs["Normal"], nn)
        haze(k, (.36, .50, .72), hz)
        return k.m

    def update(self, t):
        pass

    def check(self):
        i = np.unravel_index(self.H.argmax(), self.H.shape)
        h = lambda q: float(bil(self.H, np.array([(self.PK[q][0] / 23 + .5) * (len(self.x) - 1)]), np.array([(self.PK[q][1] / 23 + .5) * (len(self.x) - 1)]))[0])
        print("TRIS CHECK 最高 %.3f km 在 (%.2f, %.2f)｜洛子 %.2f（8.516）努子 %.2f（7.861）章子 %.2f（7.543）南坳 %.2f（7.906）｜點數 %d" % (self.H.max(), self.x[i[0]], self.y[i[1]], h("lo"), h("nu"), h("ch"), h("sc"), self.H.size))


def himal(a):
    import craft_titan as T
    sc = bpy.context.scene
    skyo = sky(((0., (.62, .74, .88)), (.05, (.40, .58, .84)), (.18, (.11, .26, .58)), (.5, (.018, .055, .20)), (1., (.008, .020, .080))), .75)
    sun = sunlamp((-.62, -.55, .42), (1, .88, .72), 5.4)
    sunlamp((.6, .3, .5), (.6, .75, 1), .5, .3, False)
    # 雲海：谷裡的殼層
    V, F, H = [], [], []
    lay, m = 44, 70
    g = np.linspace(-1, 1, m) * 60
    X, Y = np.meshgrid(g, g, indexing="ij")
    for i in range(lay):
        q = i / (lay - 1)
        V.append(np.stack([X, Y, 0 * X + 5.15 + 1.35 * q], -1).reshape(-1, 3))
        F += [(i * m * m + a_ * m + b, i * m * m + (a_ + 1) * m + b, i * m * m + (a_ + 1) * m + b + 1, i * m * m + a_ * m + b + 1) for a_ in range(m - 1) for b in range(m - 1)]
        H += [q] * (m * m)
    k = G.Nodes("ev_cloud")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    mv = k.N.new("ShaderNodeVectorMath")
    k.L.new(oc, mv.inputs[0])
    q = k.attr("h")
    c1, c2, c3 = k.noise(mv.outputs[0], .16, 4), k.noise(mv.outputs[0], .75, 6, .6), k.noise(mv.outputs[0], 4., 6, .62)
    den = k.math("ADD", k.math("ADD", c1, k.math("MULTIPLY", k.math("SUBTRACT", c2, .5), .40)), k.math("MULTIPLY", k.math("SUBTRACT", c3, .5), .16))
    al = k.rng(k.math("SUBTRACT", den, k.math("ADD", .44, k.math("MULTIPLY", q, .26))), 0, .035)
    em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    cv = k.mix(k.rng(k.math("ADD", q, k.math("MULTIPLY", k.math("SUBTRACT", c3, .5), .9)), .05, .7), (.26, .36, .54), (1., .93, .84))
    cd = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
    k.put(em.inputs[0], k.mix(k.rng(cd, 10, 70, 0, .85), cv, (.42, .55, .76)))
    em.inputs[1].default_value = .88
    k.L.new(k.math("MULTIPLY", al, .40), mx.inputs[0])
    k.L.new(tr.outputs[0], mx.inputs[1])
    k.L.new(em.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    cl = obj("clouds", np.concatenate(V), F, k.m, False)
    put(cl, "h", H)
    cl.visible_shadow = False
    # 旗雲：從峰頂往東被扯出去
    fl = T.Dust(lambda t: [], n=420, ev=1, col=(.97, .96, .97), seed=4)
    r = np.random.default_rng(3)
    ph, ly, lz, sz = r.random(420), r.normal(0, 1, 420), r.normal(0, 1, 420), r.uniform(.7, 1.3, 420)

    ramp = next(n for n in sc.world.node_tree.nodes if n.type == "VALTORGB").color_ramp
    DAY = [tuple(e_.color[:3]) for e_ in ramp.elements]
    DUSK = [(1.0, .50, .24), (.80, .40, .34), (.22, .20, .40), (.035, .05, .15), (.010, .016, .055)]
    fogs = [n.inputs[0] for n in a.o.data.materials[0].node_tree.nodes if n.type == "EMISSION"]
    far_c = [q_ for q_ in em.inputs[0].links[0].from_node.inputs if q_.type == "RGBA"][1]
    cc = [q_ for q_ in cv.node.inputs if q_.type == "RGBA"]
    fc = [q_ for q_ in fl.em.inputs[0].links[0].from_node.inputs if q_.type == "RGBA"]

    def step(t):
        mv.inputs[1].default_value = (-.95 * t, -.28 * t, -.05 * t)
        d = ss(t, .0, 7.0)                                                                       # 日落：影子從谷底往上爬，最後只剩峰頂那一塊發光
        el, az = math.radians(27 - 25.6 * d), math.radians(-68 - 16 * d)
        sun.rotation_euler = V3((math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))).to_track_quat("Z", "Y").to_euler()
        g_ = ss(d, .25, 1.)
        sun.data.color, sun.data.energy = (1, .86 - .42 * g_, .70 - .52 * g_), 5.6 + 1.2 * g_
        for e_, c0, c1 in zip(ramp.elements, DAY, DUSK):
            e_.color = (*[a_ * (1 - g_) + b_ * g_ for a_, b_ in zip(c0, c1)], 1)
        for f_ in fogs:
            f_.default_value = (*[a_ * (1 - g_) + b_ * g_ for a_, b_ in zip((.36, .50, .72), (.30, .24, .36))], 1)
        cc[0].default_value = (*[a_ * (1 - g_) + b_ * g_ for a_, b_ in zip((.26, .36, .54), (.15, .15, .27))], 1)
        cc[1].default_value = (*[a_ * (1 - g_) + b_ * g_ for a_, b_ in zip((1., .93, .84), (.62, .36, .34))], 1)
        far_c.default_value = (*[a_ * (1 - g_) + b_ * g_ for a_, b_ in zip((.42, .55, .76), (.66, .38, .34))], 1)
        for q_, k_ in zip(fc, (.7, 1.)):
            q_.default_value = (*[k_ * (a_ * (1 - g_) + b_ * g_) for a_, b_ in zip((.97, .96, .97), (1., .52, .30))], 1)
        M = sc.camera.rotation_euler.to_matrix()
        rx, up = np.array(M.col[0]), np.array(M.col[1])
        u = (ph + t * .11) % 1
        s = u * 3.4
        c = np.stack([s, .28 * s + .10 * ly * s ** .8 + .10 * np.sin(s * 3 - t * 1.4), 8.84 + .10 * s ** .7 + .085 * lz * s ** .75 + .06 * np.sin(s * 4.2 - t * 2.1)], 1)
        w = sz * (.030 + .20 * u ** .8)
        P = np.stack([c + w[:, None] * (rx * a_ + up * b) for a_, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1)
        fl.o.data.vertices.foreach_set("co", P.astype("f").ravel())
        fl.o.data.attributes["da"].data.foreach_set("value", np.repeat(.34 * nss(u, 0, .05) * (1 - nss(u, .25, 1.)), 4).astype("f"))
        fl.o.data.update()
    return step


# ---------------------------------------------------------------- 奧林帕斯山
class Olympus:
    speed, near, clip = 0., 1., 6000
    t0, dt, tstill = 0., .9, 3.2
    R = 3390.
    PIT = [(0, 4, 31, 1.15), (-17, -9, 17, 1.75), (13, -17, 15, 2.05), (20, 12, 12, 2.45), (-9, 22, 11, 2.7), (2, -5, 13, 1.95)]      # 相疊的火口（km）

    def shape(self, X, Y):
        """任一點的高度（km）和順坡溝紋；整座和懸崖近景用同一個函數，接得起來。"""
        r0 = np.hypot(X, Y)
        an = np.arctan2(Y, X)
        lob = 1 + .055 * np.sin(2 * an + .8) + .045 * np.sin(3 * an + 2) + .03 * np.sin(7 * an) + .025 * vnoise(np.cos(an) * 5, np.sin(an) * 5, 1., 2, 5)
        r = r0 / lob
        E = 300.
        prof = np.interp(r, [0, 30, 60, 110, 170, 230, 285, 300], [21.9, 21.8, 20.6, 16.8, 12.9, 9.6, 7.6, 7.2])
        prof = prof + .55 * np.sin(np.clip(r / 300, 0, 1) * math.pi * 7) * .18
        cliff = 1 - nss(r, E - 5 + 4 * vnoise(X, Y, .03, 6, 4), E + 16)
        plain = .15 + .25 * vnoise(X, Y, .012, 8, 6)
        H = prof * cliff + plain * (1 - cliff)
        au = nss(r, 315, 345) * nss(r, 560, 420) * nss(np.sin(an + .7), -.75, .2)                  # 外圍的皺褶地（aureole）
        H += au * (.95 * np.abs(vnoise(X + 30 * np.sin(Y / 60), Y, .022, 11, 5, .55, True)))
        flow = vnoise(an * 40 + .8 * np.sin(r / 22), r / 90, 1., 12, 5, .55)                         # 放射狀熔岩流
        H += .13 * flow * nss(r, 45, 90) * cliff
        for sd, fa, fr_, hh in ((41, 9, 52, .16), (43, 15, 34, .11), (47, 24, 22, .08)):               # 舌狀熔岩流：一層疊一層，前緣有陡坎，不是平行的木紋
            wa = an * fa + .55 * vnoise(X, Y, .020, sd + 1, 4)
            q = vnoise(wa, r / fr_ + .8 * vnoise(X, Y, .012, sd + 2, 3), 1., sd, 3, .45)
            H += hh * nss(q, .02, .14) * nss(r, 40, 70) * cliff
        H += .30 * np.maximum(0, vnoise(X, Y, .035, 51, 4)) * nss(r, E + 5, E + 20) * nss(r, E + 70, E + 25)      # 懸崖腳下的崩塌堆
        slump = vnoise(an * 26, r / 60, 1., 21, 4, .55, True)
        H += .30 * vnoise(an * 60, r / 30, 1., 31, 5, .6) * nss(r, E - 12, E) * (1 - nss(r, E + 16, E + 30)) + .45 * slump * nss(r, E - 26, E - 4) * (1 - nss(r, E + 4, E + 22))
        for cx, cy, rad, dep in self.PIT:
            th = np.arctan2(Y - cy, X - cx)
            q = np.hypot(X - cx, Y - cy) / (rad * (1 + .030 * np.sin(3 * th + cx) + .055 * vnoise(X, Y, .11, 61 + int(rad), 4)))
            fl = 21.6 - dep + .10 * vnoise(X, Y, .05, 71, 4) + .10 * nss(vnoise(X, Y, .10, 73, 3, .5, True), .80, .97) - .16 * (1 - q)      # 底面起伏＋皺脊
            st = .52 * (1 - nss(q, .90, 1.0)) + .30 * (1 - nss(q, .80, .86)) + .18 * (1 - nss(q, .70, .77))          # 崩塌的台階：三階
            w = np.clip(st, 0, 1)
            H = np.minimum(H, H * (1 - w) + np.minimum(H, fl) * w)
        return H, vnoise(an * 34, r / 9, 1., 31, 6, .6) + .45 * vnoise(an * 120, r / 5, 1., 33, 4, .6)

    def __init__(self, parent=None):
        n = 1100
        s = np.linspace(-1, 1, n)
        self.x = self.y = np.sign(s) * np.abs(s) ** 1.35 * 640
        X, Y = np.meshgrid(self.x, self.y, indexing="ij")
        H, gul = self.shape(X, Y)
        rng = np.random.default_rng(5)
        for _ in range(420):
            cr = rng.uniform(.7, 1) ** -1. * 1.2 * rng.pareto(1.9) + .9
            cr = min(cr, 11)
            x, y = rng.uniform(-620, 620, 2)
            if math.hypot(x, y) < 300 and cr > 3.2:
                continue
            i0, i1 = np.searchsorted(self.x, [x - 2.4 * cr, x + 2.4 * cr])
            j0, j1 = np.searchsorted(self.y, [y - 2.4 * cr, y + 2.4 * cr])
            if i1 - i0 < 3 or j1 - j0 < 3:
                continue
            q = np.hypot(X[i0:i1, j0:j1] - x, Y[i0:i1, j0:j1] - y) / cr
            H[i0:i1, j0:j1] += cr * (.16 * np.exp(-((q - 1.05) / .22) ** 2) - .26 * (1 - nss(q, .35, 1.02)))
        self.H = H
        curve = (X ** 2 + Y ** 2) / (2 * self.R)
        k = self.dust()
        cx, cy, hw = self.PATCH
        ins = nss(np.abs(X - cx), hw - 5, hw - 9) * nss(np.abs(Y - cy), hw - 5, hw - 9)                # 懸崖近景的範圍讓開
        rr, aa = np.hypot(X, Y), (np.degrees(np.arctan2(Y, X)) + 90 + 180) % 360 - 180                     # 整圈懸崖的細網格蓋住的地方也讓開
        ins = np.maximum(ins, nss(rr, 251, 256) * nss(rr, 351, 345) * nss(np.abs(aa), 116.5, 114))
        self.o = grid("olympus", self.x, self.y, H - curve - 2.5 * ins, k, parent)
        self.scarp(k, parent)
        self.ring(k, parent)
        gx = np.hypot(np.gradient(H, axis=0) / np.gradient(self.x)[:, None], np.gradient(H, axis=1) / np.gradient(self.y)[None])
        put(self.o, "steep", gx)
        put(self.o, "elev", H)
        put(self.o, "gully", gul)
        # 球的其他部分
        q = np.concatenate([np.linspace(600, 2600, 60)])
        P = [(a_ * math.cos(b), a_ * math.sin(b), -a_ * a_ / (2 * self.R) - .2) for a_ in q for b in np.arange(180) * TAU / 180]
        far = obj("mars", P, [(i * 180 + j, i * 180 + (j + 1) % 180, (i + 1) * 180 + (j + 1) % 180, (i + 1) * 180 + j) for i in range(59) for j in range(180)], k)
        put(far, "steep", np.zeros(len(P)))
        put(far, "elev", np.zeros(len(P)))
        put(far, "gully", np.zeros(len(P)))

    def ring(self, mat, parent):
        """整圈懸崖（朝鏡頭的 240 度）：沿著圓周鋪一條細網格，在（角度, 半徑）上跑侵蝕，遠看每一段都有沖溝。"""
        f = os.path.join(CACHE, "olympus_ring_v1.npz")
        th, r = np.radians(np.linspace(-210, 30, 3000)), np.linspace(246, 356, 270)
        T, Q = np.meshgrid(th, r, indexing="ij")
        X, Y = Q * np.cos(T), Q * np.sin(T)
        c = r[1] - r[0]
        if os.path.exists(f):
            q = np.load(f)
            H, gul = q["H"].astype(float), q["g"].astype(float)
        else:
            H0, gul = self.shape(X, Y)
            st = np.clip(np.hypot(*np.gradient(H0, c)) / .3, 0, 1)
            for _ in range(12):
                st = (st + np.roll(st, 2, 0) + np.roll(st, -2, 0) + np.roll(st, 2, 1) + np.roll(st, -2, 1)) / 5
            H = erode(H0 + st * (.75 * vnoise(X, Y, .11, 81, 6, .55, True) - .35), c, 300000, 45, 5, 3.4, .32, .10)
            e = nss(Q, 246, 254) * nss(Q, 356, 346) * nss(T, th[0], th[0] + .05) * nss(T, th[-1], th[-1] - .05)
            H = H0 * (1 - e) + H * e - .02
            np.savez_compressed(f, H=H.astype("f"), g=gul.astype("f"))
        a, b, hw = self.PATCH
        ins = nss(np.abs(X - a), hw - 5, hw - 9) * nss(np.abs(Y - b), hw - 5, hw - 9)
        n, m = H.shape
        V = np.stack([X, Y, H - Q ** 2 / (2 * self.R) - 2.5 * ins], -1)
        o = grid("ring", np.arange(n), np.arange(m), H, mat, parent)
        o.data.vertices.foreach_set("co", V[::-1].reshape(-1, 3).astype("f").ravel())                 # 反過來排，法線才朝上
        o.data.update()
        sm = H.copy()
        for _ in range(8):
            sm = (sm + np.roll(sm, 1, 0) + np.roll(sm, -1, 0) + np.roll(sm, 1, 1) + np.roll(sm, -1, 1)) / 5
        put(o, "steep", (np.hypot(*np.gradient(H, c)) * .62)[::-1])
        put(o, "elev", H[::-1])
        put(o, "gully", (gul + np.clip((sm - H) / c, -1, 1) * 1.8)[::-1])

    PATCH = (0., -318., 62.)                                                                    # 南邊懸崖的近景格：中心和半寬（km）

    def ground(self, x, y):
        i, j = np.searchsorted(self.sx, x), np.searchsorted(self.sy, y)
        return float(self.SH[i, j])

    def scarp(self, mat, parent):
        """懸崖近景：0.11 公里一格，跑過侵蝕，才有沖溝、岩柱和崩塌堆。旁邊放一座同比例的聖母峰。"""
        cx, cy, hw = self.PATCH
        n = 1130
        x, y = cx + np.linspace(-hw, hw, n), cy + np.linspace(-hw, hw, n)
        f = os.path.join(CACHE, "olympus_scarp_v3.npz")
        X, Y = np.meshgrid(x, y, indexing="ij")
        c = x[1] - x[0]
        if os.path.exists(f):
            q = np.load(f)
            H, gul = q["H"].astype(float), q["g"].astype(float)
        else:
            H0, gul = self.shape(X, Y)
            steep = np.clip(np.hypot(*np.gradient(H0, c)) / .35, 0, 1)
            for _ in range(30):
                steep = (steep + np.roll(steep, 2, 0) + np.roll(steep, -2, 0) + np.roll(steep, 2, 1) + np.roll(steep, -2, 1)) / 5
            H = H0 + steep * (.55 * vnoise(X, Y, .16, 81, 6, .55, True) - .25) + .05 * vnoise(X, Y, .5, 82, 5) + .035 * np.abs(vnoise(X, Y, .22, 83, 5))
            H = erode(H, c, 340000, 80, 3, 3.0, .30, .10)
            H = relax(H, c, 1.5, 4)
            edge = nss(np.abs(X - cx), hw - 2, hw - 14) * nss(np.abs(Y - cy), hw - 2, hw - 14)
            r = np.random.default_rng(12)
            for _ in range(150):                                                              # 平原上的小隕石坑
                cr, a, b = min(3.4, .35 + .35 * r.pareto(1.8)), *r.uniform(-hw + 14, hw - 14, 2)
                q = np.hypot(X - cx - a, Y - cy - b) / cr
                if H0[np.unravel_index(q.argmin(), q.shape)] < 1.2:
                    H += cr * (.17 * np.exp(-((q - 1.05) / .20) ** 2) - .24 * (1 - nss(q, .30, 1.0)))
            H = H0 * (1 - edge) + H * edge
            np.savez_compressed(f, H=H.astype("f"), g=gul.astype("f"))
        self.sx, self.sy, self.SH = x, y, H
        o = grid("scarp", x, y, H - (X ** 2 + Y ** 2) / (2 * self.R), mat, parent)
        sm = H.copy()
        for _ in range(14):
            sm = (sm + np.roll(sm, 1, 0) + np.roll(sm, -1, 0) + np.roll(sm, 1, 1) + np.roll(sm, -1, 1)) / 5
        put(o, "steep", np.hypot(*np.gradient(H, c)) * .55)
        put(o, "elev", H)
        put(o, "gully", gul + np.clip((sm - H) / c, -1, 1) * 1.6)
        # 同比例的聖母峰：海平面放在火星的零高度
        E = np.load(os.path.join(CACHE, "everest_v4.npz"))["H"].astype(float)[::2, ::2]
        g = np.linspace(-1, 1, 1150)[::2] * 11.5
        ex, ey = self.EV
        GX, GY = np.meshgrid(g, g, indexing="ij")
        f = os.path.join(CACHE, "everest_mars_v2.npz")
        if os.path.exists(f):
            Z = np.load(f)["H"].astype(float)
        else:                                                                                    # 山頂用真的地形，往下接一座凹坡、帶主稜和支稜的山腳，再一起侵蝕（只減一個圓錐會像融化的蠟）
            an, r0 = np.arctan2(GY + .3, GX), np.hypot(GX, GY + .3)
            wob = an + .22 * vnoise(GX, GY, .30, 93, 3) * nss(r0, .4, 3)
            rid = .60 * np.abs(np.cos(1.5 * wob + .5)) ** 1.5 + .40 * np.abs(np.cos(4 * wob + 1.1)) ** 1.3
            rr = r0 * (1.32 - .50 * rid * nss(r0, .2, 2.))
            Z0 = np.interp(rr, [0, .5, 1.5, 3.2, 5.4, 7.6, 9.4], [8.85, 8.0, 6.5, 4.4, 2.2, .6, -.7]) + .30 * nss(r0, .6, 2.) * vnoise(GX, GY, .7, 94, 5, .55, True) * nss(r0, 8.6, 6.)
            w = nss(r0, 2.6, .7)
            Z = np.maximum(E, Z0 - .4) * w + Z0 * (1 - w)
            Z = erode(Z, g[1] - g[0], 260000, 60, 4, 2.6, .30, .12)
            Z = relax(Z, g[1] - g[0], 1.9, 3)
            Z += 8.85 - Z.max()
            Z = np.where(r0 > 9.6, -1.5, Z)
            np.savez_compressed(f, H=Z.astype("f"))
        e = self.ev = grid("ev_compare", g, g, Z, Everest.rock(None, .0004, (.30, 6.05)), parent)
        st, sm = np.hypot(*np.gradient(Z, g[1] - g[0])), Z.copy()
        for k_ in range(7):
            if k_ < 2:
                st = (st + np.roll(st, 1, 0) + np.roll(st, -1, 0) + np.roll(st, 1, 1) + np.roll(st, -1, 1)) / 5
            sm = (sm + np.roll(sm, 1, 0) + np.roll(sm, -1, 0) + np.roll(sm, 1, 1) + np.roll(sm, -1, 1)) / 5
        put(e, "steep", st * 1.12 + 2.2 * nss(Z + .8 * vnoise(GX, GY, .8, 95, 4), 4.3, 2.7))              # 雪線高高低低，下面全是岩石
        put(e, "hollow", (sm - Z) / (g[1] - g[0]))
        e.location = (ex, ey, -(ex ** 2 + ey ** 2) / (2 * self.R))
        cu = bpy.data.curves.new("ev_label", "FONT")                                              # 立體字：跟著聖母峰，一直面向鏡頭
        cu.body, cu.align_x, cu.size = "EVEREST, SAME SCALE", "CENTER", 1.05
        self.lab = bpy.data.objects.new("ev_label", cu)
        bpy.context.scene.collection.objects.link(self.lab)
        cu.materials.append(G.flat("ev_white", (1, 1, 1), .5))
        b = next(q for q in cu.materials[0].node_tree.nodes if q.type == "BSDF_PRINCIPLED")
        b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (1, 1, 1, 1), 1.2
        self.lab.location, self.lab.visible_shadow = (ex, ey, 9.9 - (ex ** 2 + ey ** 2) / (2 * self.R)), False
    EV = (14., -326.)

    def dust(self):
        k = G.Nodes("ol_dust")
        oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
        a, b, c = k.noise(oc, .008, 8, .6), k.noise(oc, .06, 9, .62), k.noise(oc, .45, 7, .62)
        col = k.mix(k.rng(a, .35, .65), (.25, .105, .048), (.52, .290, .155))
        col = k.mix(k.math("MULTIPLY", k.rng(b, .42, .68), .75), col, (.215, .095, .050))
        col = k.mix(k.rng(k.attr("elev"), 12, 21, 0, .35), col, (.60, .38, .22))
        col = k.mix(k.rng(k.math("ADD", k.attr("steep"), k.math("MULTIPLY", c, .1)), .16, .42), col, k.mix(k.rng(k.attr("gully"), -.9, .9), (.140, .070, .046), (.235, .122, .074)))
        k.put(k.b.inputs["Base Color"], col)
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .95, .1
        k.put(k.b.inputs["Normal"], k.bump(c, .20, .25, k.bump(b, .55, 1.6)))
        haze(k, (.72, .47, .31), .00042, .62)
        return k.m

    def update(self, t):
        pass

    def check(self):
        i = np.unravel_index(self.H.argmax(), self.H.shape)
        print("TRIS CHECK 最高 %.2f km 在 (%.0f, %.0f)｜火口底 %.2f｜懸崖內外高差 %.1f km｜點數 %d" % (self.H.max(), self.x[i[0]], self.y[i[1]], self.H[np.hypot(*np.meshgrid(self.x, self.y, indexing="ij")) < 10].min(), np.interp(275, self.x, self.H[:, 550]) - np.interp(345, self.x, self.H[:, 550]), self.H.size))


def mars(a):
    sc = bpy.context.scene
    dip = sky(((0., (1.0, .72, .55)), (.05, (.86, .60, .45)), (.16, (.42, .30, .27)), (.42, (.050, .042, .055)), (1., (.001, .001, .003))), .60)
    sun = sunlamp((-.8, -.35, .30), (1, .90, .78), 5.2, .004)
    # 山腰的水冰雲：薄殼，繞著坡
    V, F, H = [], [], []
    lay, m = 18, 80
    g = np.linspace(-1, 1, m) * 620
    X, Y = np.meshgrid(g, g, indexing="ij")
    for i in range(lay):
        q = i / (lay - 1)
        V.append(np.stack([X, Y, 9.5 + 5.5 * q - (X * X + Y * Y) / (2 * a.R)], -1).reshape(-1, 3))
        F += [(i * m * m + a_ * m + b, i * m * m + (a_ + 1) * m + b, i * m * m + (a_ + 1) * m + b + 1, i * m * m + a_ * m + b + 1) for a_ in range(m - 1) for b in range(m - 1)]
        H += [q] * (m * m)
    k = G.Nodes("ol_cloud")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    mv = k.N.new("ShaderNodeVectorMath")
    k.L.new(oc, mv.inputs[0])
    q = k.attr("h")
    c1, c2, c3 = k.noise(mv.outputs[0], .006, 4), k.noise(mv.outputs[0], .030, 7, .62), k.noise(mv.outputs[0], .16, 6, .62)
    den = k.math("ADD", k.math("ADD", c1, k.math("MULTIPLY", k.math("SUBTRACT", c2, .5), .45)), k.math("MULTIPLY", k.math("SUBTRACT", c3, .5), .15))
    al = k.rng(k.math("SUBTRACT", den, k.math("ADD", .56, k.math("MULTIPLY", q, .16))), 0, .08)
    em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    k.put(em.inputs[0], k.mix(q, (.40, .34, .34), (.86, .80, .76)))
    em.inputs[1].default_value = .75
    k.L.new(k.math("MULTIPLY", al, .20), mx.inputs[0])
    k.L.new(tr.outputs[0], mx.inputs[1])
    k.L.new(em.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    cl = obj("ice_clouds", np.concatenate(V), F, k.m, False)
    put(cl, "h", H)
    cl.visible_shadow = False

    def step(t):
        mv.inputs[1].default_value = (-9. * t, -3. * t, -.5 * t)
        d_ = sc.camera.location - a.lab.location
        a.lab.rotation_euler = d_.to_track_quat("Z", "Y").to_euler()
        q = max(.5, d_.length / 62)                                                              # 標籤在畫面上一直一樣大
        a.lab.scale = (q,) * 3
        a.lab.location.z = 9.1 + .55 * q - (a.EV[0] ** 2 + a.EV[1] ** 2) / (2 * a.R)
        z = max(.1, sc.camera.location.z)
        next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND").inputs[1].default_value = .62 - .38 * float(ss(math.log(max(z, 1)), math.log(20), math.log(240)))      # 越高天越黑
        dip.default_value = math.sqrt(2 * z / a.R) / (1 + z / a.R) + .02
        d = t / 7.2
        el, az = math.radians(16 - 2 * ss(d, 0, 1.05)), math.radians(-112 - 22 * d)                             # 日出掃過去：火口壁和懸崖的影子越來越短
        sun.rotation_euler = V3((math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))).to_track_quat("Z", "Y").to_euler()
    return step


def fly(t):
    """慢慢繞著南壁飛，前景的努子峰脊會比主峰走得快，才看得出體積。"""
    q = math.radians(-139 + 5.5 * t)
    return (.2 + 8.2 * math.sin(q) * 1.0, -.6 + 8.2 * math.cos(q), 9.0 - .06 * t), (.15, -.45, 7.9), 40


G.VIEWS["Everest"] = [fly, ((-2.3, -2.9, 8.75), (.1, 0, 8.45), 38), ((-6.6, 8.2, 6.7), (0, .4, 7.5), 40), ((-5.6, -1.25, 6.45), (0, -.6, 7.75), 28)]
G.MVIEW["Everest"] = fly
G.VIEWS["Olympus"] = [((-180, -860, 250), (0, -20, -8), 42), ((-20, -120, 62), (2, 4, 18), 40), ((-330, -300, 24), (-190, -205, 5), 38), ((0, -40, 620), (0, 0, 0), 38)]
G.MVIEW["Olympus"] = ((-180, -860, 250), (0, -20, -8), 42)

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    keep = {}

    def make():
        keep["a"] = {"Everest": Everest, "Olympus": Olympus}[av[0]]()
        return keep["a"]
    G.SCENE["Everest"], G.SCENE["Olympus"] = (lambda: himal(keep["a"])), (lambda: mars(keep["a"]))
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
