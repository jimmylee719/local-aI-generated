"""「巨人有多高」：Patagotitan（2026-12-28）。長 37 m、頭高 8.5 m（Field Museum 的 Maximo）。
    import craft_titan as T; a = T.Titan(); a.update(t)      # +Y 前進，腳底 z=0，公尺；地面以 a.speed 往 −Y 捲
試片：blender -b --factory-startup -noaudio -P craft_titan.py -- Titan 輸出資料夾 [build|check|still|motion] [寬]

泰坦巨龍的特徵：前腳是沒有指頭的圓柱，後腳三隻往外撇的爪，左右腳距寬（wide-gauge），肩比髖高。
皮膚：Voronoi「到邊緣的距離」做鱗片縫（教學 Make Dinosaur Skin Material，Voronoi＋雜訊用 Darken 疊、反相給粗糙度），遠了就淡掉，才不會閃。
步態：象的四拍（左後→左前→右後→右前），著地 70%，永遠至少兩隻腳撐著。踩下去有塵土 Dust()。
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


def scales(k, vec, scale, seed=0.):
    """鱗片：回傳 (縫 0→鱗面 1, 每片亂數)。"""
    out = []
    for f in ("DISTANCE_TO_EDGE", "F1"):
        n = k.N.new("ShaderNodeTexVoronoi")
        n.feature = f
        n.inputs["Scale"].default_value = scale
        k.L.new(vec, n.inputs["Vector"])
        out.append(n.outputs["Distance"] if f[0] == "D" else n.outputs["Color"])
    sp = k.N.new("ShaderNodeSeparateColor")
    k.L.new(out[1], sp.inputs[0])
    return k.rng(out[0], .0, .16), sp.outputs[0]


def hide():
    k = G.Nodes("titan_hide")
    rest = k.attr("rest", "Vector")
    cd = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
    wob = k.N.new("ShaderNodeVectorMath")
    wob.operation = "ADD"
    nz = k.N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.
    k.L.new(rest, nz.inputs["Vector"])
    sc = k.N.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    sc.inputs["Scale"].default_value = .10
    k.L.new(nz.outputs["Color"], sc.inputs[0])
    k.L.new(rest, wob.inputs[0])
    k.L.new(sc.outputs[0], wob.inputs[1])
    hm = k.attr("headm")
    a1, b1 = scales(k, wob.outputs[0], 19.)                   # 身體 5 公分的鱗；太大會像石牆（第 1 版 11 公分）
    a2, b2 = scales(k, wob.outputs[0], 46.)                   # 頭 2 公分
    pick = lambda u, v: k.math("ADD", k.math("MULTIPLY", u, k.math("SUBTRACT", 1., hm)), k.math("MULTIPLY", v, hm))
    e1, t1 = pick(a1, a2), pick(b1, b2)
    e2, t2 = scales(k, wob.outputs[0], 95.)
    big, mid = k.noise(rest, .55, 5), k.noise(rest, 2.6, 6, .62)
    leg = k.attr("leg")
    w1 = k.noise(rest, 3.4, 5, .6, (.35, .35, 2.6))            # 腿：橫紋
    w2 = k.noise(rest, 3.4, 5, .6, (.5, 2.4, .5))              # 頸、身體、尾：繞著身體的紋
    wr = k.math("ADD", k.math("MULTIPLY", w1, leg), k.math("MULTIPLY", w2, k.math("SUBTRACT", 1., leg)))
    crease = k.rng(k.math("ABSOLUTE", k.math("SUBTRACT", wr, .5)), .0, .026)      # 細長的皺紋谷
    crease = k.math("ADD", crease, k.rng(k.noise(rest, .8, 3), .42, .60, .85, 0), True)      # 皺紋一區一區，不要整身一樣密
    crease = k.math("ADD", crease, k.math("MULTIPLY", hm, .72), True)
    top = k.mix(mid, (.058, .046, .038), (.125, .094, .068))
    low = k.mix(mid, (.27, .200, .128), (.40, .31, .205))
    col = k.mix(k.attr("back"), low, top)
    col = k.mix(k.math("MULTIPLY", k.attr("band"), k.rng(mid, .25, .6, .55, 1)), col, (.022, .017, .016))
    col = k.mix(k.math("MULTIPLY", k.attr("flush"), .60), col, (.34, .095, .045))
    col = k.mix(k.math("MULTIPLY", k.rng(t1, .2, .9), .13), col, (.42, .33, .23))   # 每片鱗深淺不同
    col = k.mix(k.math("MULTIPLY", k.math("SUBTRACT", 1., k.math("MULTIPLY", k.rng(e1, 0, 1, .55, 1), crease)), .50), col, (.030, .023, .019))
    col = k.mix(k.math("MULTIPLY", k.attr("mud"), k.rng(big, .36, .56)), col, (.27, .185, .115))
    col = k.mix(k.math("MULTIPLY", k.attr("ink"), .92), col, (.020, .012, .010))
    k.put(k.b.inputs["Base Color"], col)
    k.put(k.b.inputs["Roughness"], k.rng(k.math("MULTIPLY", e1, t2), 0, .8, .82, .50))
    k.b.inputs["Specular IOR Level"].default_value = .38
    near, far = k.rng(cd, 7, 24, 1, 0), k.rng(cd, 22, 80, 1, .15)
    n0 = k.N.new("ShaderNodeBump")
    n0.inputs["Distance"].default_value = .035
    k.L.new(crease, n0.inputs["Height"])
    k.L.new(k.math("MULTIPLY", far, .75), n0.inputs["Strength"])
    n1 = k.N.new("ShaderNodeBump")
    n1.inputs["Distance"].default_value = .010
    k.L.new(e1, n1.inputs["Height"])
    k.L.new(k.math("MULTIPLY", far, .60), n1.inputs["Strength"])
    k.L.new(n0.outputs[0], n1.inputs["Normal"])
    n2 = k.N.new("ShaderNodeBump")
    n2.inputs["Distance"].default_value = .004
    k.L.new(e2, n2.inputs["Height"])
    k.L.new(k.math("MULTIPLY", near, .5), n2.inputs["Strength"])
    k.L.new(n1.outputs[0], n2.inputs["Normal"])
    k.L.new(n2.outputs[0], k.b.inputs["Normal"])
    return k.m


class Dust:
    """踩下去的塵土：一批面向鏡頭的軟片，貼地往外滾、變大、變淡。hits(t) → [(年齡秒, 位置, 強度)]。
    比體積煙快、不會一格一格；每片用自己的亂數座標取雜訊，看不出是同一張。"""
    def __init__(self, hits, n=46, ev=8, col=(.47, .36, .25), reach=1.7, life=2.6, parent=None, seed=1, size=1., rise=0., tall=0.):
        self.size, self.rise = size, rise                                                         # size：整體縮放（別的比例尺）；rise：往上噴多高再落下（水花）
        self.hits, self.n, self.ev, self.reach, self.life = hits, n, ev, reach, life
        r = np.random.default_rng(seed)
        m = n * ev
        self.tall = np.minimum(2., r.lognormal(0, tall, m)) if tall else np.ones(m)                                       # tall：每片高度差多大（0＝齊頭，塵的上緣會像方盒）
        self.a, self.v, self.h, self.s, self.q = r.uniform(0, TAU, m), r.uniform(.25, 1, m) ** .7, r.uniform(0, 1, m) ** 1.6, r.uniform(.55, 1.25, m), r.uniform(-1, 1, m)
        i = np.arange(m) * 4
        self.o = obj("dust", np.zeros((m * 4, 3)), np.stack([i, i + 1, i + 2, i + 3], 1).tolist(), None, False)
        me = self.o.data
        uv = np.tile([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]], (m, 1)).astype("f")
        me.attributes.new("duv", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", uv.ravel())
        off = np.repeat(r.uniform(0, 60, (m, 3)), 4, 0).astype("f")
        me.attributes.new("doff", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", off.ravel())
        me.attributes.new("da", "FLOAT", "POINT")
        k = G.Nodes("dust")
        duv, doff = k.attr("duv", "Vector"), k.attr("doff", "Vector")
        ad = k.N.new("ShaderNodeVectorMath")
        k.L.new(duv, ad.inputs[0])
        k.L.new(doff, ad.inputs[1])
        ln = k.N.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        k.L.new(duv, ln.inputs[0])
        nz = k.noise(ad.outputs[0], 1.5, 5, .62)
        body = k.rng(k.math("ADD", ln.outputs["Value"], k.math("MULTIPLY", k.math("SUBTRACT", nz, .5), 1.1)), .95, .12, 0, 1)
        al = k.math("MULTIPLY", body, k.attr("da"), True)
        em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
        k.put(em.inputs[0], k.mix(k.rng(nz, .3, .7), tuple(c * .62 for c in col), col))
        k.L.new(al, mx.inputs[0])
        k.L.new(tr.outputs[0], mx.inputs[1])
        k.L.new(em.outputs[0], mx.inputs[2])
        k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
        k.m.surface_render_method = "BLENDED"
        me.materials.append(k.m)
        self.o.visible_shadow = False
        self.o.parent = parent
        self.em = em

    def update(self, t):
        cam = bpy.context.scene.camera
        R = cam.rotation_euler.to_matrix() if cam else Matrix.Rotation(math.pi / 2, 3, "X")
        r, u = np.array(R.col[0]), np.array(R.col[1])
        P, A = np.zeros((self.n * self.ev, 4, 3)), np.zeros((self.n * self.ev, 4), "f")
        P[:, :, 2] = -50
        for e, (age, p, k) in enumerate(self.hits(t)[: self.ev]):
            j = slice(e * self.n, (e + 1) * self.n)
            g = 1 - math.exp(-age / .55)
            rad = .30 + self.reach * self.v[j] * g
            c = np.stack([np.cos(self.a[j]) * rad, np.sin(self.a[j]) * rad, .10 + self.h[j] * self.tall[j] * (.22 + .75 * g) + .10 * age + self.rise * self.h[j] * max(0., 4 * (age / 1.3) * (1 - age / 1.3))], 1) * self.size + np.array(p)
            s = self.s[j] * (.20 + .52 * g + .10 * age) * self.size
            c[:, 2] = np.maximum(c[:, 2], s * .42)
            w = self.q[j] * (.6 + age * .5)
            a, b = np.outer(np.cos(w), r) + np.outer(np.sin(w), u), np.outer(-np.sin(w), r) + np.outer(np.cos(w), u)
            for m, (x, y) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
                P[j, m] = c + s[:, None] * (a * x + b * y)
            A[j] = (k * .30 * ss(age, 0, .10) * (1 - ss(age, .5, self.life)))
        self.o.data.vertices.foreach_set("co", P.astype("f").ravel())
        self.o.data.attributes["da"].data.foreach_set("value", A.ravel())
        self.o.data.update()


class Titan(G.Giraffe):
    speed, freq, duty = 1.50, .40, .70
    PH = {"HL": .0, "FL": .22, "HR": .5, "FR": .72}
    MF, MH = 2.05, -2.05
    LF, LH = (1.76, 1.36, .62), (2.36, 1.52, .54)
    NECK = [(0, 2.75, 4.62), (0, 4.45, 5.42), (0, 6.15, 6.22), (0, 7.85, 6.95), (0, 9.45, 7.68), (0, 10.90, 8.20)]
    TAIL = [(0, -2.95, 4.40), (0, -4.9, 4.16), (0, -6.9, 3.86), (0, -8.9, 3.52), (0, -10.9, 3.20), (0, -12.9, 2.94), (0, -14.9, 2.76), (0, -16.9, 2.68), (0, -18.9, 2.70), (0, -21.0, 2.80), (0, -23.4, 2.98)]
    HD = V3((0, .955, -.297)).normalized()
    t0, dt, tstill = 2.0, .30, 2.55

    def __init__(self, parent=None):
        self.up = V3((0, -self.HD.z, self.HD.y))
        self.stretch = 0.
        J = self.J0 = self.joints(None)
        self.hp = hp = lambda t, u=0., x=0.: self.HB0 + self.HD * t + self.up * u + V3((x, 0, 0))
        N, T = [V3(p) for p in self.NECK], [V3(p) for p in self.TAIL]
        P = [flesh([(0, -3.5, 4.20), (0, -2.7, 4.10), (0, -1.6, 3.86), (0, -.4, 3.72), (0, .8, 3.82), (0, 1.9, 4.06), (0, 2.8, 4.40), (0, 3.4, 4.72)],
                   [.74, 1.02, 1.30, 1.48, 1.46, 1.24, .92, .66], [.84, 1.14, 1.36, 1.46, 1.50, 1.44, 1.16, .88], 56),
             flesh([(0, 2.1, 4.35)] + N[:1] + N[1:] + [N[5] + V3((0, .25, .04))], [.86, .82, .60, .46, .37, .30, .235, .20], [1.10, 1.02, .76, .58, .46, .375, .30, .25], 40),
             flesh([(0, -2.3, 4.25)] + T, [.95, .86, .66, .50, .375, .275, .195, .135, .092, .062, .042, .028], [1.02, .92, .72, .55, .415, .305, .215, .148, .10, .068, .046, .030], 36),
             flesh([hp(t, u) for t, u in ((-.14, -.03), (.04, .0), (.22, .03), (.40, .02), (.58, -.035), (.76, -.065), (.92, -.085), (1.0, -.10))], [.17, .215, .235, .205, .165, .165, .190, .165], [.21, .25, .255, .215, .155, .115, .100, .075], 36),
             flesh([hp(t, u) for t, u in ((.10, -.15), (.32, -.195), (.56, -.195), (.78, -.195), (.96, -.185))], [.17, .165, .145, .165, .140], [.12, .095, .075, .072, .058], 28)]
        for s, q in ((-1, "L"), (1, "R")):
            S, E, K, To = J["F0" + q][0], J["F0" + q][1], J["F1" + q][1], J["F2" + q][1]
            P += [flesh([S + V3((-s * .22, -.45, 1.25)), S + V3((-s * .10, -.10, .45)), S.lerp(E, .35), S.lerp(E, .8), E + V3((0, 0, -.1))], [.22, .42, .46, .40, .34], [.42, .74, .66, .50, .42], 30),
                  flesh([E + V3((0, 0, .15)), E, E.lerp(K, .35), E.lerp(K, .8), K, K.lerp(To, .5), To + V3((0, .0, .20)), To + V3((0, .02, .02))], [.36, .35, .31, .265, .285, .275, .315, .335], [.45, .42, .37, .30, .315, .30, .345, .37], 30)]
            H, St, Hk, To = J["H1" + q][0], J["H1" + q][1], J["H2" + q][1], J["H3" + q][1]
            P += [flesh([H + V3((-s * .30, .05, .42)), H + V3((0, .02, .0)), H.lerp(St, .4), H.lerp(St, .85), St + V3((0, 0, -.12))], [.42, .56, .58, .44, .36], [.80, 1.0, .92, .62, .46], 32),
                  flesh([St + V3((0, 0, .2)), St, St.lerp(Hk, .3), St.lerp(Hk, .75), Hk, Hk.lerp(To, .5) + V3((0, .03, 0)), To + V3((s * .03, .05, .18)), To + V3((s * .04, .07, .02))], [.40, .38, .36, .275, .29, .32, .39, .42], [.50, .47, .45, .325, .345, .40, .50, .53], 30)]
        self.body, self.arm = C.skin("titan", P, J, hide(), .034, 6, self.shape)
        self.arm.parent = parent
        self.coat()
        self.extras()
        self.flesh_keys()
        f = self.freq
        self.nod = [C.Follow(lambda t: math.cos(TAU * (2 * t * f - .12)), hz=1.7 - .22 * k, damp=.5) for k in range(6)]
        self.sway = [C.Follow(lambda t: .8 * math.sin(TAU * t * f) + .7 * math.sin(t * .83) ** 3, hz=1.25 - .085 * k, damp=.34, warm=3., step=1 / 120) for k in range(10)]
        self.dust = Dust(self.hits, parent=parent)
        self.prints = [self.print_(q, parent, i) for i, q in enumerate(("HL", "FL", "HR", "FR") * 7)]

    # ---- 形狀
    def refine(self, o):
        """頭和腳切細，才放得下嘴角、眼眶、爪根的細節。"""
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(o.data)
        a = self.hp(-.25)
        for _ in range(2):
            E = [e for e in bm.edges if all((v.co - a).dot(self.HD) > 0 and v.co.y > 10 for v in e.verts)]
            bmesh.ops.subdivide_edges(bm, edges=E, cuts=1, use_grid_fill=True, smooth=0)
            vs = [v for v in bm.verts if (v.co - a).dot(self.HD) > .02 and v.co.y > 10]
            for _ in range(2):
                bmesh.ops.smooth_vert(bm, verts=vs, factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        bm.to_mesh(o.data)
        bm.free()
        for p in o.data.polygons:
            p.use_smooth = True

    def shape(self, o):
        self.refine(o)
        V, N = C.arrays(o)
        J = self.J0
        a = np.array
        S, E, K = (a(v) for v in (J["F0R"][0], J["F0R"][1], J["F1R"][1]))
        H, St, Hk = (a(v) for v in (J["H1R"][0], J["H1R"][1], J["H2R"][1]))
        h = lambda t, u, x: tuple(self.hp(t, u, x))
        L = [((1.00, .95, 5.05), (1.28, 2.15, 3.95), .24, .085, .6), ((1.28, 1.20, 4.35), tuple(E + a((.28, -.22, .1))), .34, .105, .6), ((1.26, 2.30, 4.15), tuple(E + a((.26, .24, .25))), .27, .080, .6),   # 肩胛脊、三頭、三角
             ((.80, 3.0, 4.10), (.95, 2.35, 3.05), .34, .07, .5), (tuple(E + a((.25, .15, -.1))), tuple(E * .4 + K * .6 + a((.22, .1, 0))), .19, .045, .6), (tuple(E + a((.22, -.25, -.05))), tuple(E * .4 + K * .6 + a((.2, -.18, 0))), .18, .045, .6),
             ((1.02, -2.95, 4.40), tuple(St + a((.30, -.22, .35))), .42, .095, .6), ((1.12, -1.95, 4.55), tuple(St + a((.30, .30, .25))), .36, .085, .6), ((1.30, -2.45, 4.1), tuple(St + a((.38, .02, .2))), .24, .06, .5),      # 大腿三條
             ((.62, -3.0, 4.05), (.30, -6.6, 3.72), .34, .085, .5), ((.50, -3.0, 4.95), (.22, -7.4, 4.02), .22, .055, .5),                                                                                                # 尾股肌、尾上緣
             (tuple(St + a((.26, -.25, -.1))), tuple(St * .4 + Hk * .6 + a((.2, -.18, 0))), .25, .085, .6), (tuple(St + a((.12, .42, .14))), tuple(St + a((.12, .42, -.17))), .22, .13, .5), (tuple(E + a((.10, -.40, .12))), tuple(E + a((.10, -.40, -.10))), .18, .10, .5), (tuple(Hk + a((.0, -.32, .10))), tuple(Hk + a((.0, -.30, -.10))), .16, .07, .4),                               # 小腿肚、膝蓋
             ((.60, 3.2, 5.35), (.22, 9.8, 7.82), .20, .040, .6), ((.62, 3.5, 4.72), (.22, 9.8, 7.52), .22, .045, .6), ((.16, 3.6, 4.10), (.08, 9.9, 7.35), .20, .040, .5),                                               # 頸：上肌束、頸肋、氣管
             (h(.22, .115, .17), h(.47, .090, .16), .045, .045, .5), (h(.10, .06, .19), h(.22, -.15, .15), .095, .048, .6), (h(.40, -.05, .16), h(.60, -.03, .13), .060, -.022, 0), (h(.30, -.03, .20), h(.34, -.03, .20), .075, -.030, 0),                                            # 眉脊、顎肌、眼窩下
             (h(.50, .10, .07), h(.60, .055, .075), .045, .030, .3), (h(.555, .075, .085), h(.60, .055, .09), .022, -.030, 0), (h(.66, -.02, .13), h(.96, -.07, .10), .055, .016, .4)]                                         # 鼻隆起、鼻孔、上唇
        V = C.muscles(V, N, L)
        x, y, z = np.abs(V[:, 0]), V[:, 1], V[:, 2]
        n3 = lambda f, p: np.sin(V[:, 0] * f * 1.1 + p) * np.sin(y * f * .9 + 2 * p) + np.sin(z * f * 1.3 + 3 * p) * np.sin((y - z) * f * .7 + p)
        warp = .5 * n3(2.1, 1.) + .25 * n3(5.3, 2.)
        puff = lambda s: np.abs(np.sin(s)) - .62                                                  # 鼓的地方圓、谷底尖
        N_ = a(self.NECK)
        cz = np.interp(y, N_[:, 1], N_[:, 2])
        neck = nss(y, 2.7, 3.6) * nss(y, 10.9, 10.4)
        leg = self.leg_mask(V)
        d = np.zeros(len(V))
        d += neck * .022 * puff((y * .87 + z * .5) * math.pi / .36 + warp) * nss(cz - z, -.5, .25)      # 喉頸的橫摺
        d += neck * .020 * np.sin((y * .9 + z * .4) * TAU / .74) * np.exp(-((z - cz) / .28) ** 2)       # 一節節頸椎
        rib = nss(y, -1.5, -1.0) * nss(y, 1.5, .9) * nss(z, 2.7, 3.2) * nss(z, 5.0, 4.5) * nss(x, .8, 1.2)
        d += .018 * rib * np.sin((y + .20 * (z - 3.8)) * TAU / .46)
        belly = nss(z, 3.0, 2.5) * nss(y, -1.7, -1.1) * nss(y, 1.7, 1.1) * (1 - leg)
        d += .018 * belly * puff(y * math.pi / .30 + warp)
        for j, amp, sp in ((E, .015, .42), (K, .011, .30), (St, .017, .44), (Hk, .013, .32)):                # 關節的皮摺
            m = leg * np.exp(-((z - j[2]) / sp) ** 2) * (np.abs(y - j[1]) < 1.2)
            d += m * amp * puff(z * math.pi / .23 + 2.4 * warp + .25 * np.sin(np.arctan2(V[:, 0], y - j[1]) * 2))
        arm = np.exp(-(((y - 2.75) / .30) ** 2 + ((z - 3.5) / .8) ** 2)) + np.exp(-(((y + 1.15) / .32) ** 2 + ((z - 3.5) / .8) ** 2))      # 腋下和鼠蹊的斜摺
        d += .030 * np.clip(arm, 0, 1) * puff((y + .35 * z) * math.pi / .24 + warp)
        tail = nss(y, -3.4, -4.4)
        d += tail * .016 * np.sin(y * TAU / .62) * nss(y, -19, -12)
        V += N * d[:, None]
        V[:, 2] += .055 * np.exp(-(V[:, 0] / .10) ** 2) * nss(N[:, 2], .3, .8) * nss(y, 10.4, 9.6) * nss(y, -19, -15) * (.65 + .35 * np.sin(y * TAU / .5))      # 背脊的神經棘
        q = V - a(self.HB0)
        t_, u_ = q @ a(self.HD), q @ a(self.up)
        hd = nss(t_, -.1, .1) * (y > 10)
        N1 = N
        m = nss(t_, .40, .48) * hd
        du = u_ - self.mouth(t_)
        V += N1 * (m * (.013 * np.exp(-((du - .034) / .022) ** 2) + .010 * np.exp(-((du + .034) / .022) ** 2) - .030 * np.exp(-(du / .0105) ** 2)))[:, None]      # 嘴唇兩條＋中間的溝，繞過吻端
        nl = np.exp(-(((t_ - .60 - .4 * (u_ - .08)) / .030) ** 2 + ((u_ - .080) / .015) ** 2) ** 1.5) * hd * nss(x, .03, .06)
        nr_ = np.exp(-(((t_ - .60) / .062) ** 2 + ((u_ - .080) / .040) ** 2)) * hd * nss(x, .03, .06)
        V += N1 * (.020 * nr_ - .050 * nl)[:, None]
        self.ink = np.clip(m * np.exp(-(du / .009) ** 2) + nl, 0, 1)
        rng = np.random.default_rng(4)                                                           # 皮內骨板：背側散生的橢圓凸起（泰坦巨龍類的特徵）
        idx = np.where((N[:, 2] > .15) & (y > -9) & (y < 5.5) & (x > .25) & (leg < .1))[0]
        for i in rng.choice(idx, 150):
            r = rng.uniform(.07, .15)
            near = np.abs(y - V[i, 1]) < .4
            q = (V[near] - V[i]) * a([1, .7, 1])
            V[near] += N[near] * (r * .30 * np.exp(-(np.linalg.norm(q, axis=1) / r) ** 4))[:, None]
        V[:, 2] = np.where(V[:, 2] < .10, .02 + .012 * n3(9., 3.), V[:, 2])        # 腳底壓平
        o.data.vertices.foreach_set("co", V.ravel())
        o.data.update()

    @staticmethod
    def mouth(t):
        """嘴縫的高度：嘴角微微往下，往前幾乎是直的。"""
        return -.128 + .020 * np.sin((np.asarray(t) - .42) * 5.0) - .012 * np.clip(np.asarray(t) - .8, 0, 1)

    def leg_mask(self, V):
        y, z, x = V[:, 1], V[:, 2], np.abs(V[:, 0])
        return nss(z, 3.5, 2.7) * nss(x, .35, .55) * np.clip(nss(np.abs(y - 1.85), 1.15, .75) + nss(np.abs(y + 2.0), 1.25, .85), 0, 1) * (np.abs(y) < 3.4)

    def coat(self):
        V, N = C.arrays(self.body)
        x, y, z = np.abs(V[:, 0]), V[:, 1], V[:, 2]
        leg = self.leg_mask(V)
        self.put("leg", leg)
        ce = np.interp(y, [p[1] for p in self.TAIL[::-1]] + [0, 2.0] + [p[1] for p in self.NECK] + [12.2], [p[2] for p in self.TAIL[::-1]] + [3.75, 4.1] + [p[2] for p in self.NECK] + [7.8])
        ha = np.interp(y, [-22, -12, -7, -3, 0, 2.5, 5, 9, 11], [.06, .28, .55, .95, 1.4, 1.2, .7, .36, .26])
        rel = (z - ce) / ha
        wav = .22 * np.sin(y * 1.9 + 1) + .14 * np.sin(y * 4.7) + .1 * np.sin(x * 5 + y)
        self.put("back", np.clip(nss(rel + wav, -.55, .35) * (1 - leg) + leg * .72, 0, 1))
        e, c, t = C.patches(V, N, np.where(y > 10.6, .16, np.interp(z, [0, 3], [.45, .62])), seed=5, wobble=.12)
        s = y * .95 + .30 * z + .30 * np.sin(z * 2.2 + y * .6) + .18 * np.sin(z * 5 + 1)
        band = nss(np.sin(s * TAU / 1.75), .15, .55) * nss(rel, -.35, .35) * (1 - leg) * np.where(y > 10.7, .35, 1)      # 頸、背、尾的深色橫帶，往下斷開
        self.put("band", np.clip(band * nss(e, .02, .12) * (.65 + .35 * t) + (y > 10.6) * self.mask(V), 0, 1) * .92)
        d = (V - np.array(self.HB0)) @ np.array(self.HD)
        self.put("flush", nss(y, 8.4, 10.4) * nss(rel, .15, -.55) * nss(d, .5, .15))
        self.put("ink", self.ink)
        self.put("headm", nss(d, -.35, .05) * (y > 10))
        self.put("mud", np.clip(nss(z, 1.7, .15) + .30 * nss(rel, -.6, -1.) * (1 - leg), 0, 1))

    def mask(self, V):
        """臉的深色花紋：眼睛往前後一條、吻端上緣一塊。"""
        q = V - np.array(self.HB0)
        d, u = q @ np.array(self.HD), q @ np.array(self.up)
        eye = nss(np.abs(u - .045 + .10 * (d - .33) + .012 * np.sin(d * 30)), .085, .035) * nss(d, -.25, .0) * nss(d, .66, .50)
        return .85 * np.maximum(eye, nss(u, .02, .09) * nss(d, .62, .80) * .7)

    def hang(self, o, bone, mat=None, pivot=None):
        """掛到骨頭上（座標用靜止姿勢寫）。"""
        if mat:
            o.data.materials.append(mat)
        b = self.arm.data.bones[bone]
        pv = Matrix.Translation(pivot) if pivot else Matrix.Identity(4)
        o.data.transform(pv.inverted())
        o.parent, o.parent_type, o.parent_bone = self.arm, "BONE", bone
        o.matrix_parent_inverse.identity()
        B = Matrix.Translation((0, -b.length, 0)) @ b.matrix_local.inverted() @ pv
        o["base"] = [c for r in B for c in r]
        o.matrix_basis = B
        return o

    def extras(self):
        eye, rim, lid = G.flat("t_eye", (.135, .060, .016), .05, coat=.8), G.flat("t_rim", (.030, .022, .018), .6), G.flat("t_lid", (.050, .038, .030), .8)
        pup, wet, claw = G.flat("t_pup", (.004, .003, .003), .05, coat=.6), G.flat("t_wet", (.040, .022, .018), .55), C.paint("t_claw", (.115, .085, .062), .46, scale=5, micro=.5)
        glint = G.flat("t_glint", (1, 1, 1), .2)
        b = next(n for n in glint.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (.85, .92, 1, 1), 1.1
        self.lids, self.ears = [], []
        on = lambda t, u, x: self.body.closest_point_on_mesh(self.hp(t, u, x))[1:3]
        for s in (-1, 1):
            q, n = on(.335, .045, s * .30)
            c = q - n * .024
            self.eye = c
            self.hang(ball(c, (.040, .043, .043), 32), "head", eye)
            self.hang(ball(c + V3((s * .0275, .004, .0)), (.0145, .021, .025), 20), "head", pup)
            self.hang(ball(c + V3((s * .0385, .012, .017)), (.0035, .0052, .0045), 12), "head", glint)
            for lo, hi, m, up in ((-125, -22, lid, False), (20, 125, lid, True)):
                W, F = [], []
                for i in range(9):
                    for k in range(23):
                        p, g = math.pi * k / 22, math.radians(lo + (hi - lo) * i / 8)
                        W.append(c + V3((s * math.sin(p) * math.cos(g) * .0445, math.cos(p) * .060, math.sin(p) * math.sin(g) * .0490)))
                F = [(i * 23 + k, i * 23 + k + 1, (i + 1) * 23 + k + 1, (i + 1) * 23 + k) for i in range(8) for k in range(22)]
                u = self.hang(obj("lid", W, F, m), "head", None, c)
                md = u.modifiers.new("s", "SOLIDIFY")
                md.thickness, md.offset = .013, 1
                if up:
                    self.lids.append((s, u, u))
            To = self.J0["H3" + ("L" if s < 0 else "R")][1]                                        # 後腳三隻往外撇的爪，由內往外變小
            for j, (px, py, an, l) in enumerate(((-.16, .52, .12, .50), (.12, .52, .42, .45), (.34, .38, .80, .36))):
                r0 = V3((s * math.sin(an), math.cos(an), 0))
                p0 = To + V3((s * px, py, .15)) - r0 * .10
                pts = [p0 + r0 * l * f + V3((0, 0, .055 * math.sin(f * 2.6) - .135 * f * f)) for f in (0, .3, .55, .8, 1)]
                self.hang(flesh(pts, [.092, .088, .068, .042, .012], [.125, .118, .090, .054, .014], 18), "H3" + ("L" if s < 0 else "R"), claw)

    def flesh_keys(self):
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
        for s, q in ((-1, "L"), (1, "R")):
            side = nss(x * s, .05, .5)[:, None]
            W = C.muscles(V, N, [((.95, 1.0, 5.1), (1.25, 2.1, 4.0), .34, .14, .4), ((1.28, 1.2, 4.3), (1.25, 1.6, 2.7), .36, .08, .4)])
            lift = (nss(np.abs(y - 1.6), 1.2, .15) * nss(z, 4.3, 5.2))[:, None] * np.array([0, -.03, .13])
            key("scap" + q, V + (W - V + lift) * side)
            W = C.muscles(V, N, [((1.0, -2.9, 4.8), (1.3, -2.1, 2.9), .44, .11, .4), ((.6, -3.1, 4.1), (.3, -6.4, 3.75), .36, .09, .4)])
            lift = (nss(np.abs(y + 2.3), 1.2, .15) * nss(z, 4.2, 5.0))[:, None] * np.array([0, 0, .05])
            key("glut" + q, V + (W - V + lift) * side)
        belly = nss(z, 4.2, 2.7) * nss(y, -2.0, -.9) * nss(y, 1.9, .9) * (1 - self.leg_mask(V))
        key("bellyx", V + belly[:, None] * np.array([.17, 0, 0]))
        key("bellyz", V + (belly * nss(x, 1.4, .3))[:, None] * np.array([0, 0, -.12]))
        N_ = np.array(self.NECK)
        thr = nss(np.interp(y, N_[:, 1], N_[:, 2]) - z, .05, .35) * nss(y, 9.9, 9.4) * nss(y, 3.0, 4.2)      # 吞嚥：喉嚨一個鼓包往下走
        for i in range(6):
            key(f"gulp{i}", V + N * (thr * .075 * np.exp(-((y - (9.3 - i * .95)) / .55) ** 2))[:, None])
        md = o.modifiers.new("cs", "CORRECTIVE_SMOOTH")
        md.factor, md.iterations, md.rest_source = .5, 6, "ORCO"
        self.wob = C.Follow(lambda t: math.sin(TAU * (t * self.freq - .40)), hz=.95, damp=.25, warm=3.)
        self.woz = C.Follow(lambda t: math.cos(TAU * (2 * t * self.freq - .02)), hz=1.5, damp=.25, warm=3.)

    def _keys(self, t):
        for q in "LR":
            f, h = (t * self.freq - self.PH["F" + q]) % 1, (t * self.freq - self.PH["H" + q]) % 1
            self.keys["scap" + q].value = 1.1 * math.cos(TAU * (f - .28))
            self.keys["glut" + q].value = 1.0 * math.cos(TAU * (h - .24))
        self.keys["bellyx"].value, self.keys["bellyz"].value = .9 * self.wob(t), .8 * self.woz(t)
        u = (t % 6.) * 2.1 - 1.                                                                  # 每 6 秒吞一次
        for i in range(6):
            self.keys[f"gulp{i}"].value = 1.3 * math.exp(-((u - i) / .85) ** 2)

    # ---- 動作
    def leg(self, s, q, fore, t):
        half = self.speed * self.duty / self.freq / 2
        mid = self.MF if fore else self.MH
        if t is None:
            y, z, a, u, p = mid, 0., 0., 0., 0.
        else:
            p = (t * self.freq - self.PH[("F" if fore else "H") + q]) % 1
            y, z, on = C.foot(p, self.duty, self.speed, self.freq, .42 if fore else .36, mid)
            a = (.95 if fore else .75) * (ss(p, .60, .84) - ss(p, .82, .99))                        # 離地前後腳跟先起、腳掌往後翻
            u = 0. if on else math.sin(math.pi * (p - self.duty) / (1 - self.duty)) ** 2
        f = math.tanh((y - mid) / half * 1.1) / math.tanh(1.1)
        toe = V3((s * (.98 if fore else .92), y, z + .06))
        fr = .34 if fore else .50                                                               # 腳掌繞前緣翻起，不是繞中心（繞中心會把腳尖插進土裡）
        toe += V3((0, fr * (1 - math.cos(a)), fr * math.sin(a)))
        a += -.12 * f
        L = (self.LF if fore else self.LH)
        dy = -.02 if fore else -.12
        ank = toe + V3((0, dy * math.cos(a) + L[2] * math.sin(a), L[2] * math.cos(a) - dy * math.sin(a)))
        if fore:
            S = V3((s * .98, 1.88 + .30 * f, 3.66 - .13 * f * f)) + self.chestd(t)
            E, K, r = G.ik2(S, ank, L[0], L[1], V3((s * .10, -1, 0)))
        else:
            S = V3((s * .92, -2.12 + .10 * f, 4.24 - .16 * f * f)) + self.pelvd(t, s)
            E, K, r = G.ik2(S, ank, L[0], L[1], V3((s * .10, 1, 0)))
        self.stretch = max(self.stretch, r)
        return S, E, K, K + (toe - ank)

    def chestd(self, t):
        if t is None:
            return V3((0, 0, 0))
        return V3((.19 * math.sin(TAU * (t * self.freq - .47 - .10)), 0, .075 * math.cos(TAU * (2 * t * self.freq - .20))))

    def pelvd(self, t, s=0):
        if t is None:
            return V3((0, 0, 0))
        return V3((.19 * math.sin(TAU * (t * self.freq - .25 - .10)), 0, .070 * math.cos(TAU * (2 * t * self.freq - .72)) + s * .080 * math.sin(TAU * (t * self.freq - .05))))

    def joints(self, t):
        J = {}
        c, p = self.chestd(t), self.pelvd(t)
        J["pelvis"] = (V3((0, -2.9, 4.35)) + p, V3((0, -1.5, 4.25)) + p)
        J["lumbar"] = (J["pelvis"][1], V3((0, .5, 4.2)) + (p + c) * .5)
        J["chest"] = (J["lumbar"][1], V3(self.NECK[0]) + c)
        N = [V3(n) for n in self.NECK]
        q = N[0] + c
        sl = 0. if t is None else math.sin(t * .47)                                            # 脖子慢慢轉去看旁邊，一節帶一節
        for k in range(5):
            d = N[k + 1] - N[k]
            if t is not None:
                ang = .040 * self.nod[k](t) * (1 + .10 * k) + .045 * math.sin(t * .80 - k * .55)
                yaw = .040 * (k + 1) * math.sin(t * .62 - k * .35) + .022 * math.sin(TAU * (t * self.freq - .06 * k))
                d = Matrix.Rotation(yaw, 3, "Z") @ (Matrix.Rotation(-ang, 3, "X") @ d)
            J[f"N{k}"] = (q, q + d)
            q = q + d
        off = V3((0, .10, .03))
        self.HB0 = N[5] + off if t is None else self.HB0
        hb = q + off
        R = Matrix.Identity(3) if t is None else Matrix.Rotation(.26 * math.sin(t * .62 - 2.0), 3, "Z") @ Matrix.Rotation(-.085 * self.nod[4](t) - .09 * math.sin(t * .80 - 2.6), 3, "X")
        J["head"] = (hb, hb + R @ self.HD * .85)
        j0 = hb + R @ (self.HD * .12 - self.up * .12)
        op = 0. if t is None else .055 * math.exp(-(((t % 6.) - .1) / .30) ** 2) + .055 * math.exp(-(((t % 6.) - 5.7) / .22) ** 2)
        J["jaw"] = (j0, j0 + R @ (self.HD * .80 - self.up * (.07 + op)))
        for s, w in ((-1, "L"), (1, "R")):
            S, E, K, To = self.leg(s, w, True, t)
            J["F0" + w], J["F1" + w], J["F2" + w] = (S, E), (E, K), (K, To)
            S, E, K, To = self.leg(s, w, False, t)
            J["H1" + w], J["H2" + w], J["H3" + w] = (S, E), (E, K), (K, To)
        T = [V3(n) for n in self.TAIL]
        q = T[0] + p
        for k in range(10):
            d = T[k + 1] - T[k]
            if t is not None:
                sw = self.sway[k](t) * (.055 + .036 * k)
                bob = .014 * (k + 1) * math.sin(TAU * (2 * t * self.freq - .10 * k))
                d = Matrix.Rotation(sw, 3, "Z") @ (Matrix.Rotation(bob, 3, "X") @ d)
            J[f"T{k}"] = (q, q + d)
            q = q + d
        return J

    def hits(self, t):
        out = []
        half = self.speed * self.duty / self.freq / 2
        for q in ("HL", "FL", "HR", "FR"):
            n = math.floor(t * self.freq - self.PH[q])
            for j in (0, 1):
                age = t - (n - j + self.PH[q]) / self.freq
                if age < 2.8:
                    x = (-1 if q[1] == "L" else 1) * (.98 if q[0] == "F" else .92)
                    out.append((age, (x, (self.MF if q[0] == "F" else self.MH) + half - self.speed * age, 0), 1. if q[0] == "H" else .85))
        return out

    def print_(self, q, parent, i):
        """腳印：中間壓平變深、外圈擠出不規則的土堆；後腳前緣三個爪痕。"""
        rng = np.random.default_rng(i)
        rx, ry = (.40, .43) if q[0] == "F" else (.50, .62)
        V, F, W = [], [], []
        R, Z = (0, .5, .86, .97, 1.10, 1.24, 1.45, 1.75), (.012, .010, .014, .055, .125, .095, .030, -.03)
        for j, (rr, z) in enumerate(zip(R, Z)):
            for k in range(56):
                u = k * TAU / 56
                b = 1 + .05 * math.sin(3 * u + i) + .03 * math.sin(7 * u + 2 * i)
                claw = 1 + (.16 * max(0, math.cos((u - 1.45) * 6)) ** 3 * (.7 < u < 2.3) if q[0] == "H" else 0)
                lump = (.55 + .5 * math.sin(5 * u + i * 2) * math.sin(3 * u + i) + rng.uniform(-.12, .30)) if 3 <= j <= 6 else 1
                V.append((rr * rx * b * claw * math.cos(u), rr * ry * b * claw * math.sin(u) + .07, z * max(.25, lump)))
                W.append((.9, .9, .9, .55, .25, .15, .05, 0)[j])
        n = 56
        F = [(j * n + k, j * n + (k + 1) % n, (j + 1) * n + (k + 1) % n, (j + 1) * n + k) for j in range(len(R) - 1) for k in range(n)]
        m = bpy.data.materials.get("t_print")
        if not m:
            k = G.Nodes("t_print")
            oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
            b = k.noise(oc, 2.2, 7, .62)
            k.put(k.b.inputs["Base Color"], k.mix(k.attr("wet"), k.mix(b, (.19, .125, .080), (.345, .245, .165)), (.085, .056, .038)))
            k.b.inputs["Roughness"].default_value = .85
            k.put(k.b.inputs["Normal"], k.bump(k.noise(oc, 13, 5), .6, .02))
            m = k.m
        o = obj("print", V, F, m)
        o.data.attributes.new("wet", "FLOAT", "POINT").data.foreach_set("value", np.array(W, "f"))
        o.parent = parent
        return o

    def put_prints(self, t):
        half = self.speed * self.duty / self.freq / 2
        for i, o in enumerate(self.prints):
            q, j = ("HL", "FL", "HR", "FR")[i % 4], i // 4
            n = math.floor(t * self.freq - self.PH[q]) - j
            age = t - (n + self.PH[q]) / self.freq
            s = -1 if q[1] == "L" else 1
            o.location = (s * (.98 if q[0] == "F" else .92), (self.MF if q[0] == "F" else self.MH) + half - self.speed * age, 0)
            o.scale = (1, 1, ss(age, -.02, .16))

    def update(self, t):
        self.put_prints(t)
        super().update(t)
        self.dust.update(t)

    def check(self):
        hz, n = 240, int(240 / self.freq)
        self.stretch, slip, low, ref = 0., 0., 9., {}
        for i in range(2 * n):
            t = 2 + i / hz
            J = self.joints(t)
            for k, b in (("F", "F2"), ("H", "H3")):
                for q in "LR":
                    p, e = t * self.freq - self.PH[k + q], J[b + q][1]
                    low = min(low, e.z)
                    if p % 1 < self.duty:
                        v = e.y + self.speed * t
                        slip = max(slip, abs(v - ref.setdefault((k, q, math.floor(p)), v)))

        def peak(h):
            F = [self.joints(2 + i / h) for i in range(int(h / self.freq))]
            return {b: np.linalg.norm(np.diff([f[b][1][:] for f in F], 2, axis=0), axis=1).max() * h * h for b in F[0]}
        a, b = peak(240), peak(480)
        k = max(b, key=lambda x: b[x] / max(a[x], 4))
        z = max(v.co.z for v in self.body.data.vertices)
        y = [v.co.y for v in self.body.data.vertices]
        print("TRIS CHECK 滑步 %.4f m｜腳最低 %.3f｜腿伸展 %.3f｜折點 %.2f %s｜頭高 %.2f 前後長 %.1f 點數 %d" % (slip, low, self.stretch, b[k] / max(a[k], 4), k, z, max(y) - min(y), len(y)))


# ---------------------------------------------------------------- 場景：白堊紀的氾濫平原（沒有草，有蕨和南洋杉）
def ferns(n, box, seed=1, size=(.5, 1.1), clear=None):
    """一叢一叢的蕨：每叢 8–11 片羽狀葉往外彎。全部放同一個網格。"""
    rng = np.random.default_rng(seed)
    cl = rng.uniform((box[0], box[2]), (box[1], box[3]), (max(1, n // 7), 2))
    V, F, T, H = [], [], [], []
    j = 0
    for i in range(n):
        c = cl[rng.integers(len(cl))] + rng.normal(0, 1.5, 2)
        if clear and abs(c[0]) < clear:
            continue
        s, tn = rng.uniform(*size), rng.random()
        m = rng.integers(8, 12)
        for q in np.arange(m) * TAU / m + rng.uniform(0, TAU):
            q += rng.normal(0, .18)
            d, w = np.array([math.cos(q), math.sin(q), 0]), np.array([-math.sin(q), math.cos(q), 0])
            L, up = s * rng.uniform(.8, 1.15), rng.uniform(.75, 1.15)
            for k in range(12):
                f = (k + .6) / 12.6
                p = np.array([c[0], c[1], 0]) + d * L * f * (.55 + .45 * f) + np.array([0, 0, L * up * (1.5 * f - 1.35 * f * f)])
                l = L * .30 * math.sin(math.pi * min(1, .16 + .84 * f)) ** .8 * (1.05 - .35 * f)
                for z in (-1, 1):
                    e = p + w * z * l + d * l * .45 + np.array([0, 0, -.28 * l])
                    b = d * L * .030
                    V += [p - b, p + b, e + b * .25, e - b * .25]
                    F.append((j, j + 1, j + 2, j + 3))
                    T += [tn] * 4
                    H += [f] * 4
                    j += 4
    k = G.Nodes("fern")
    t, h = k.attr("tone"), k.attr("g")
    k.put(k.b.inputs["Base Color"], k.mix(h, k.mix(t, (.030, .050, .014), (.055, .075, .020)), k.mix(t, (.075, .125, .030), (.185, .200, .055))))
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .7, .12
    o = obj("ferns", V, F, k.m, False)
    o.data.attributes.new("tone", "FLOAT", "POINT").data.foreach_set("value", np.array(T, "f"))
    o.data.attributes.new("g", "FLOAT", "POINT").data.foreach_set("value", np.array(H, "f"))
    return o


def araucaria(seed, h=26.):
    """南洋杉：直樹幹、傘形樹冠、枝條往上翹，葉子成束。回傳 [樹幹枝, 葉]。"""
    rng = np.random.default_rng(seed)
    bark = bpy.data.materials.get("t_bark") or C.paint("t_bark", (.150, .110, .085), .9, scale=2.5, micro=1.)
    P = [V3((0, 0, -.3))]
    lean = V3((rng.normal(0, .02), rng.normal(0, .02), 1))
    pts = [lean * h * f + V3((math.sin(f * 5 + seed) * .12, math.cos(f * 4) * .12, 0)) for f in (0, .12, .35, .6, .8, 1)]
    r0 = h * .021
    O = [flesh(pts, [r0 * k for k in (1.5, 1.05, .9, .75, .5, .15)], [r0 * k for k in (1.5, 1.05, .9, .75, .5, .15)], 14, 5)]
    V, F, T = [], [], []
    for lv in range(13):
        f = .56 + .44 * (lv + rng.uniform(-.2, .2)) / 12.5
        n = rng.integers(5, 8)
        R = h * .27 * (1.10 - .78 * (max(0., f - .56) / .44) ** 1.8) * rng.uniform(.85, 1.1)
        for q in np.arange(n) * TAU / n + rng.uniform(0, TAU):
            q += rng.normal(0, .14)
            b = lean * h * min(f, .985)
            d = V3((math.cos(q), math.sin(q), 0))
            L = R * rng.uniform(.75, 1.1)
            br = [b, b + d * L * .4 + V3((0, 0, -.06 * L)), b + d * L * .78 + V3((0, 0, .02 * L)), b + d * L + V3((0, 0, .20 * L))]
            O.append(flesh(br, [.10, .07, .05, .03], [.10, .07, .05, .03], 7, 3))
            for m in range(20):
                g = .36 + .64 * rng.random() ** .7
                c = br[0].lerp(br[3], g) + V3((0, 0, -.13 * L * math.sin(g * 3.1))) + V3(rng.normal(0, .14, 3)) * (1 + g)
                for _ in range(26):
                    u = (V3(rng.normal(0, 1, 3)) + V3((0, 0, .5)) + d * .4).normalized() * rng.uniform(.28, .52)
                    w = u.cross(V3(rng.normal(0, 1, 3))).normalized() * .040
                    a = c + V3(rng.normal(0, .20, 3))
                    V += [a - w, a + w, a + u * .7 + w * .7, a + u]
                    F.append(tuple(range(len(V) - 4, len(V))))
                    T += [rng.random() * .6 + .4 * max(0, min(1, u.z + .3))] * 4
    lf = bpy.data.materials.get("t_leaf")
    if not lf:
        k = G.Nodes("t_leaf")
        k.put(k.b.inputs["Base Color"], k.mix(k.attr("tone"), (.018, .034, .014), (.085, .125, .042)))
        k.b.inputs["Roughness"].default_value = .55
        lf = k.m
    for o in O:
        o.data.materials.append(bark)
    bpy.ops.object.select_all(action="DESELECT")
    for o in O:
        o.select_set(True)
    bpy.context.view_layer.objects.active = O[0]
    bpy.ops.object.join()
    lv = obj("needles", V, F, lf, False)
    lv.data.attributes.new("tone", "FLOAT", "POINT").data.foreach_set("value", np.array(T, "f"))
    return [O[0], lv]


def floodplain():
    sc = bpy.context.scene
    ground = G.savanna(sun=(.72, .42, .36), col=(1, .80, .56), energy=7.2)
    cr = next(n for n in sc.world.node_tree.nodes if n.type == "VALTORGB").color_ramp
    for e, c in zip(cr.elements, ((.90, .82, .68), (.66, .74, .76), (.36, .52, .66), (.14, .30, .50))):
        e.color = (*c, 1)
    k = G.Nodes("mudflat")                                                                       # 紅褐泥地＋淺水灘
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b, c = k.noise(oc, .16, 6), k.noise(oc, 2.2, 7, .62), k.noise(oc, 14, 5)
    sx = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(oc, sx.inputs[0])
    wet = k.math("MULTIPLY", k.rng(a, .56, .64), k.rng(k.math("ABSOLUTE", sx.outputs[0]), 3.2, 5.5))      # 走的那條是乾的，才會揚塵
    vo = k.N.new("ShaderNodeTexVoronoi")
    vo.feature = "DISTANCE_TO_EDGE"
    vo.inputs["Scale"].default_value = 1.7
    k.L.new(oc, vo.inputs["Vector"])
    crack = k.math("ADD", k.rng(k.math("ADD", vo.outputs["Distance"], k.math("MULTIPLY", c0 := k.noise(oc, 6, 4), .06)), .03, .07), k.rng(a, .40, .47, 1, 0), True)      # 半乾的地方龜裂
    col = k.mix(b, (.155, .098, .062), (.335, .235, .155))
    col = k.mix(k.rng(c, .4, .7, 0, .5), col, (.42, .32, .225))
    col = k.mix(wet, col, (.060, .042, .030))
    col = k.mix(k.math("MULTIPLY", k.math("SUBTRACT", 1., crack), .7), col, (.060, .038, .025))
    k.put(k.b.inputs["Base Color"], col)
    k.put(k.b.inputs["Roughness"], k.rng(wet, 0, 1, .92, .12))
    bp = k.bump(k.math("MULTIPLY", b, k.math("SUBTRACT", 1., wet)), .9, .14, k.bump(k.math("MULTIPLY", c, k.math("SUBTRACT", 1., wet)), .7, .03))
    k.L.new(bp, k.b.inputs["Normal"])
    k.b.inputs["Specular IOR Level"].default_value = .35
    fg, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeMixShader")
    fg.inputs[0].default_value = (.50, .50, .44, 1)
    cd = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
    k.L.new(k.math("SUBTRACT", 1., k.math("POWER", 2.71828, k.math("MULTIPLY", cd, -.0062))), mx.inputs[0])
    k.L.new(k.b.outputs[0], mx.inputs[1])
    k.L.new(fg.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(n for n in k.N if n.type == "OUTPUT_MATERIAL").inputs[0])
    ground.data.materials[0] = k.m
    roll = [(ground, 0.), (ferns(2600, (-26, 26, -45, 50), 3, (.22, .52), 2.4), 0.), (ferns(1500, (-110, -20, -90, 110), 4, (.8, 1.5)), 0.), (ferns(900, (20, 90, -60, 110), 6, (.8, 1.5)), 0.)]
    T = [araucaria(s, h) for s, h in ((1, 25.), (2, 29.), (3, 21.))]
    rng = np.random.default_rng(9)
    spots = [(-17, 24, 0), (-24, -12, 1), (-31, 7, 2), (-20, -33, 2)] + [(-rng.uniform(38, 190), rng.uniform(-150, 190), i % 3) for i in range(46)] + [(rng.uniform(45, 170), rng.uniform(20, 200), i % 3) for i in range(18)]
    for i, (x, y, s) in enumerate(spots):
        for o in T[s]:
            c = o.copy()
            sc.collection.objects.link(c)
            c.location, c.rotation_euler, c.scale = (x, y, 0), (0, 0, i * 2.4), (rng.uniform(.85, 1.15),) * 3
            roll.append((c, 0.))
    for t in T:
        for o in t:
            bpy.data.objects.remove(o)
    return roll


G.SCENE["Titan"] = floodplain
G.VIEWS["Titan"] = [((17.5, 23.5, 1.9), (0, 1.6, 4.35), 34), ((2.35, 13.6, 8.0), (0, 11.15, 7.98), 50), ((9.6, 4.6, 2.2), (0, .5, 3.65), 34), ((8.6, -8.6, 1.3), (0, -2.6, 2.7), 34)]
G.MVIEW["Titan"] = ((27., 12.5, 2.0), (0, -.5, 4.5), 34)

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, Titan)
