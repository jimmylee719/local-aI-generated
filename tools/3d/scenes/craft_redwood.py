"""「巨人有多高」：Hyperion，加州海岸紅杉，116.07 m（2026-12-28）。
    import craft_redwood as W; a = W.Redwood(); a.update(t)      # 樹心在原點、地面 z=0、公尺
試片：blender -b --factory-startup -noaudio -P craft_redwood.py -- Redwood 輸出資料夾 [check|still|motion] [寬]

三層細節：樹幹板根和火燒洞 → 樹皮是真的溝（vnoise 扭曲的直向脊，離鏡頭近的下段網格最密）→ 纖維、苔蘚、枯枝、蕨。
樹皮原理：Ryan King Art「Procedural Tree Bark」——方塊狀的格子拉長、用雜訊扭、要真的位移，不能只有凹凸貼圖。
動作：樹冠隨風晃（越高晃越多、枝條各自慢半拍）、光束和霧飄、烏鴉、落下的針葉、鏡頭從樹腳一路升到樹頂。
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
import craft_people as P  # noqa: E402

TAU, V3, ss, nss, flesh, obj, ball = C.TAU, Vector, G.ss, G.nss, G.flesh, G.obj, G.ball
TOP = 116.07
FOG, DENS = (.300, .375, .370), .0021


def bark():
    k = G.Nodes("m_redbark")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b, c_ = k.noise(oc, .30, 6), k.noise(oc, 5.5, 7, .65, (1, 1, .08)), k.noise(oc, 26, 5, .6, (1, 1, .10))
    c = k.mix(k.rng(a, .35, .65), (.205, .088, .046), (.330, .165, .095))
    c = k.mix(k.rng(b, .35, .68, .55, 0), c, (.085, .038, .022))
    c = k.mix(k.rng(c_, .55, .75, 0, .5), c, (.42, .27, .185))
    c = k.mix(k.math("MULTIPLY", k.attr("crease"), .88), c, (.022, .012, .008))
    c = k.mix(k.math("MULTIPLY", k.attr("moss"), k.rng(k.noise(oc, 2.6, 6, .65), .42, .60)), c, (.060, .105, .022))
    c = k.mix(k.attr("char"), c, k.mix(b, (.004, .004, .004), (.030, .026, .024)))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value = .92
    k.b.inputs["Specular IOR Level"].default_value = .2
    k.put(k.b.inputs["Normal"], k.bump(c_, .55, .03, k.bump(b, .9, .13)))
    P.fogged(k, FOG, DENS, (58, 4.2), (24, 85))
    return k.m


def needles():
    k = G.Nodes("m_needles")
    g = k.attr("tone")
    k.put(k.b.inputs["Base Color"], k.mix(g, (.016, .038, .014), (.105, .165, .048)))
    k.b.inputs["Roughness"].default_value = .55
    k.b.inputs["Specular IOR Level"].default_value = .3
    tr, mx = k.N.new("ShaderNodeBsdfTranslucent"), k.N.new("ShaderNodeMixShader")
    k.put(tr.inputs[0], k.mix(g, (.05, .10, .02), (.24, .34, .06)))
    mx.inputs[0].default_value = .35
    k.L.new(k.b.outputs[0], mx.inputs[1])
    k.L.new(tr.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(n for n in k.N if n.type == "OUTPUT_MATERIAL").inputs[0])
    P.fogged(k, FOG, DENS, (58, 4.2), (24, 85))
    return k.m


def radius(z, h):
    """樹幹半徑：胸高直徑約 4.8 m，板根往外張，頂端細。"""
    f = np.clip(z / h, 0, 1)
    return (h / TOP) * (1.98 * (1 - f) ** .72 * (1 - .18 * np.sin(np.pi * f)) + 1.15 * np.exp(-np.maximum(z, 0) / 1.6)) + .035


def frond(n, K=6):
    """一片羽狀小枝的樣板：中軸＋兩側鋸齒，尖端下垂。回傳點 (u, v, w) 和面。"""
    V, F = [], []
    for i in range(K):
        u = i / (K - 1)
        V.append((u, 0, -.22 * u * u))
    for s in (-1, 1):
        for i in range(K - 1):
            u = (i + .5) / (K - 1)
            V.append((u + .16, s * .30 * math.sin(math.pi * (.16 + .80 * u)), -.22 * u * u - .05))
    for q, s in enumerate((-1, 1)):
        for i in range(K - 1):
            a, b, t = i, i + 1, K + q * (K - 1) + i
            F.append((a, b, t) if s > 0 else (b, a, t))
    return np.array(V), np.array(F)


class Tree:
    """一棵紅杉。hero＝主角（樹皮真幾何、枝多）；其他是背景。"""
    def __init__(self, name, h, seed, mb, ml, parent=None, hero=False):
        self.h, r = h, np.random.default_rng(seed)
        e = self.root = P.empty(name, parent)
        n, m = (1000, 420) if hero else (130, 60)
        u = np.linspace(0, 1, n)
        z = (-1.2 + (h + 1.2) * (u ** 1.55 if hero else u ** 1.2))
        a = np.arange(m) * TAU / m
        Z, A = np.meshgrid(z, a, indexing="ij")
        R = radius(Z, h)
        lob = .10 * np.sin(A * 5 + 1.3 * seed) + .07 * np.sin(A * 8 + 2.1) + .05 * np.sin(A * 3 + .4)
        R = R * (1 + lob * (np.exp(-np.maximum(Z, 0) / 3.2) * 1.6 + .22))
        cx, sx = np.cos(A), np.sin(A)
        Q = np.stack([cx * 2.2, sx * 2.2, Z * .16], -1)
        w = C.vnoise(Q, .8, 3, seed=seed) - .5
        crease = moss = char = None
        if hero:
            w2 = C.vnoise(np.stack([cx * 3, sx * 3, Z * .55], -1), 1.4, 4, seed=seed + 3) - .5
            K = 44
            ph = A / TAU * K + 5.2 * w + 1.5 * w2 + Z * .035
            rid = np.abs(np.sin(ph * math.pi)) ** .62                                              # 直向的脊，溝底是尖的
            ph2 = A / TAU * K * 2.6 + 9 * w + 3.4 * w2
            rid2 = np.abs(np.sin(ph2 * math.pi)) ** .8
            cross = nss(np.abs(((Z * .42 + 6 * w2 + np.floor(ph) * .37) % 1) - .5), .0, .05)        # 脊每隔幾尺斷一下
            dep = .155 * np.clip(R / 2.4, .15, 1.15)
            hgt = rid * (.68 + .32 * rid2) * (.84 + .16 * cross) + .35 * w2
            R = R + dep * (hgt - .5)
            crease = np.clip(1.05 - hgt * 1.35, 0, 1)
            moss = nss(Z, 7, .3) * nss(np.cos(A - 2.4), -.5, .7) * np.clip(hgt * 1.3, 0, 1)
            d = (A - math.radians(38) + math.pi) % TAU - math.pi                                    # 火燒洞：朝鏡頭側邊的三角形黑洞
            wd = .40 * np.clip(1 - Z / 6.2, 0, 1) ** .8 + .05 * w2
            hole = nss(np.abs(d), wd, wd * .45) * nss(Z, 6.2, 5.0)
            R = R - 1.35 * hole * (1 - .5 * hole * nss(np.abs(d), 0, .2))
            char = np.clip(hole * 1.5 + .75 * nss(np.abs(d), wd + .22, wd) * nss(Z, 8.5, 5.0) * (.4 + C.vnoise(Q * 3, 1.5, 3, seed=9)), 0, 1)
        bend = lambda q: np.stack([.9 * np.sin(q * .021 + seed), .8 * np.sin(q * .017 + 2 * seed)], -1) * np.clip(q / h, 0, 1)[..., None] * (h / TOP)
        self.bend = lambda q: bend(np.asarray(q, float)) - 0 * bend(np.asarray(0.))
        B = self.bend(Z)
        V = np.stack([cx * R + B[..., 0], sx * R + B[..., 1], Z], -1)
        i, j = np.meshgrid(np.arange(n - 1), np.arange(m), indexing="ij")
        F = np.stack([i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j], -1).reshape(-1, 4)
        self.trunk = P.give(obj("trunk", V.reshape(-1, 3), F.tolist()), mb, e)
        if hero:
            for nm, v in (("crease", crease), ("moss", moss), ("char", char)):
                P.attr(self.trunk, nm, v)
        # 枝：老紅杉下半截光禿，樹冠窄、枝往下垂再翹
        nl, per = (560, 120) if hero else (112, 40)
        lo = .34 if hero else .30
        f = np.sort(lo + (1 - lo) * r.uniform(0, 1, nl) ** .92)
        if hero:
            f[:26] = r.uniform(.10, .34, 26)                                                       # 樹幹上零星冒出來的小枝
        q = r.uniform(0, TAU, nl)
        L = (h / TOP) * ((8.0 if hero else 9.5) * (1 - f) ** .50 * r.uniform(.50, 1.12, nl) + 1.0)
        if hero:
            L[:26] *= .30
        gap = C.vnoise(np.stack([np.cos(q) * 1.1, np.sin(q) * 1.1, f * 13], -1), 1., 2, seed=seed + 5)       # 樹冠疏密不均：有的地方缺一大塊、有的伸很長
        L = L * np.clip(.35 + 2.6 * (gap - .30), .28, 1.55)
        dead = r.random(nl) < .06
        S = 7
        t = np.linspace(0, 1, S)
        z0 = f * h
        o0 = np.concatenate([self.bend(z0), z0[:, None]], 1)
        D = np.stack([np.cos(q), np.sin(q)], 1)
        dr = r.uniform(.22, .55, nl) * (1.15 - f)
        up = r.uniform(.02, .22, nl) + .55 * np.clip(f - .8, 0, 1) * 4
        side = r.uniform(-.22, .22, nl)
        def at(k_, x):
            """第 k_ 枝在比例 x 的位置。"""
            l_ = L[k_]
            c = np.empty((len(k_), 3))
            hor = l_ * x
            c[:, :2] = o0[k_, :2] + D[k_] * hor[:, None] + np.stack([-D[k_, 1], D[k_, 0]], 1) * (side[k_] * l_ * x * x)[:, None]
            c[:, 2] = o0[k_, 2] + l_ * (up[k_] * x - dr[k_] * 1.5 * x * x + dr[k_] * .75 * x ** 3)
            return c
        kk = np.arange(nl)
        C_ = np.stack([at(kk, np.full(nl, x)) for x in t], 1)
        rb = (L * .020 + .012)[:, None] * (1 - .86 * t)[None]
        ns = 6 if hero else 4
        an = np.arange(ns) * TAU / ns
        sd = np.stack([-D[:, 1], D[:, 0], 0 * q], 1)
        BV = C_[:, :, None] + rb[..., None, None] * (np.cos(an)[None, None, :, None] * sd[:, None, None] + np.sin(an)[None, None, :, None] * np.array([0, 0, 1.]))
        base = np.arange(nl)[:, None, None] * S * ns
        i, j = np.meshgrid(np.arange(S - 1), np.arange(ns), indexing="ij")
        BF = (np.stack([i * ns + j, i * ns + (j + 1) % ns, (i + 1) * ns + (j + 1) % ns, (i + 1) * ns + j], -1).reshape(1, -1, 4) + base).reshape(-1, 4)
        self.limb = P.give(obj("limbs", BV.reshape(-1, 3), BF.tolist()), mb, e)
        # 針葉：一片片羽狀小枝掛在枝上，往外往下
        T_, TF = frond(6 if hero else 4, 6 if hero else 4)
        ids = np.repeat(kk[~dead], per)
        N = len(ids)
        x = r.uniform(.16, 1.03, N) ** .85
        c = at(ids, x) + r.normal(0, .035, (N, 3)) * L[ids][:, None]
        si = r.choice((-1, 1), N)
        sv = np.stack([-D[ids, 1], D[ids, 0]], 1) * si[:, None]
        d = np.concatenate([D[ids] * r.uniform(.25, 1.1, N)[:, None] + sv * r.uniform(.25, 1.1, N)[:, None], (-.28 + r.normal(0, .22, N))[:, None]], 1)
        d /= np.linalg.norm(d, axis=1)[:, None]
        upv = np.array([0, 0, 1.]) + r.normal(0, .35, (N, 3))
        s_ = np.cross(d, upv)
        s_ /= np.linalg.norm(s_, axis=1)[:, None]
        n_ = np.cross(s_, d)
        ln = (h / TOP) ** .5 * r.uniform(.55, 1.25, N) * (.70 if hero else 1.45) * (.75 + .25 * np.clip(L[ids] / 5, 0, 1))
        FV = c[:, None] + ln[:, None, None] * (T_[None, :, :1] * d[:, None] + T_[None, :, 1:2] * s_[:, None] * 1.15 + T_[None, :, 2:] * n_[:, None])
        FF = (TF[None] + (np.arange(N) * len(T_))[:, None, None]).reshape(-1, 3)
        self.leaf = P.give(obj("foliage", FV.reshape(-1, 3), FF.tolist(), None, False), ml, e)
        P.attr(self.leaf, "tone", np.repeat(np.clip(.50 * r.random(N) + .34 * x + .22 * (f[ids] - .5), 0, 1), len(T_)))
        self.N, self.phase = N, r.uniform(0, TAU, nl)
        if hero:
            self.keys(ids, x, L, len(T_), S, ns, t)

    def keys(self, ids, x, L, nt, S, ns, t):
        """風：sway＝整棵彎（隨高度 2.4 次方）；c、s＝每枝自己的相位上下點頭（兩個形狀鍵合成任何相位）。"""
        for o, idx, xx in ((self.trunk, None, None), (self.limb, np.repeat(np.arange(len(L)), S * ns), np.tile(np.repeat(t, ns), len(L))), (self.leaf, np.repeat(ids, nt), np.repeat(x, nt))):
            V, _ = C.arrays(o)
            o.shape_key_add(name="b")
            K = [("sway", np.stack([np.clip(V[:, 2] / self.h, 0, 1) ** 2.4, .35 * np.clip(V[:, 2] / self.h, 0, 1) ** 2.4, 0 * V[:, 2]], 1))]
            if idx is not None:
                a = .085 * L[idx] * np.clip(xx, 0, 1.1) ** 1.8
                ph = self.phase[idx]
                for nm, q in (("c", np.cos(ph)), ("s", np.sin(ph))):
                    K.append((nm, np.stack([.35 * a * q, .2 * a * q, a * q], 1)))
            for nm, d in K:
                kb = o.shape_key_add(name=nm)
                kb.data.foreach_set("co", (V + d).astype("f").ravel())
                kb.slider_min = -5
                kb.slider_max = 5

    def wind(self, t):
        g = .6 + .4 * math.sin(.33 * t + 1)
        sw = 1.9 * math.sin(.80 * t) * g + .35
        v = dict(sway=sw, c=math.cos(1.55 * t) * g, s=math.sin(1.55 * t) * g)
        for o in (self.trunk, self.limb, self.leaf):
            for kb in o.data.shape_keys.key_blocks[1:]:
                kb.value = v[kb.name]


class Redwood:
    speed, near, clip, t0, dt, tstill = 0., .3, 2500, 2., .75, 3.

    def __init__(self, parent=None):
        self.root = P.empty("redwood", parent)
        self.mb, self.ml = bark(), needles()
        self.tree = Tree("hyperion", TOP, 2, self.mb, self.ml, self.root, True)
        V, _ = C.arrays(self.tree.leaf)
        self.leaf_top = V[:, 2].max()

    def update(self, t):
        self.tree.wind(t)

    def check(self):
        V, _ = C.arrays(self.tree.trunk)
        b = np.abs(V[:, 2] - 1.37) < .12
        dia = 2 * np.linalg.norm(V[b, :2] - self.tree.bend(1.37), axis=1).mean()
        print("TRIS CHECK 樹幹頂 %.2f m、針葉頂 %.2f（要 116.07）｜胸高直徑 %.2f m（約 4.8）｜小枝 %d｜面數 %d" % (V[:, 2].max(), self.leaf_top, dia, self.tree.N, sum(len(o.data.polygons) for o in self.root.children_recursive if o.type == "MESH")))


# ---------------------------------------------------------------- 場景：晨霧裡的紅杉谷
def ground_h(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    r = np.hypot(x, y)
    n = C.vnoise(np.stack([x * .035, y * .035, 0 * x], -1), 1., 5, seed=4) - .5
    side = np.clip((-x * .55 - y * .85 - 8) / 90, 0, 3)                                           # 後方是山坡
    return n * 3.2 * nss(r, 3, 14) + side ** 1.35 * 26 + .15 * np.exp(-((r - 3.4) / 1.) ** 2)


def valley(a):
    import craft_titan as T
    import craft_tripod as TR
    sc = bpy.context.scene
    P.sky([(0., (.51, .69, .71)), (.16, (.52, .70, .76)), (.45, (.34, .56, .80)), (1., (.14, .32, .62))], (-.50, .42, .62), 9.5, (1., .76, .46), .50, ((.6, -.7, .35), 2.4, (.70, .85, 1.)), .012)
    try:
        sc.eevee.shadow_pool_size = "1024"
    except (TypeError, AttributeError):
        pass
    r = np.random.default_rng(5)
    # 地面：針葉落葉層
    k = G.Nodes("m_duff")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    n1, n2, n3 = k.noise(oc, .18, 6), k.noise(oc, 7, 6, .7), k.noise(oc, .9, 5)
    c = k.mix(n2, (.040, .021, .012), (.150, .080, .042))
    c = k.mix(k.math("MULTIPLY", k.rng(n1, .42, .56), k.rng(n3, .36, .55)), c, (.034, .066, .014))
    far = k.rng(k.N.new("ShaderNodeCameraData").outputs["View Distance"], 55, 120)                   # 遠處當成長滿蕨的地面
    c = k.mix(k.math("MULTIPLY", far, .9), c, k.mix(k.noise(oc, .8, 6, .7), (.010, .024, .008), (.060, .098, .026)))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value = .95
    k.put(k.b.inputs["Normal"], k.bump(n2, .8, .06, k.bump(n3, .5, .2)))
    P.fogged(k, FOG, DENS, (58, 4.2), (24, 85))
    n = 220
    g = np.linspace(-1, 1, n)
    g = np.sign(g) * np.abs(g) ** 1.8 * 330
    X, Y = np.meshgrid(g, g, indexing="ij")
    obj("ground", np.stack([X, Y, ground_h(X, Y)], -1).reshape(-1, 3), [(i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1) for i in range(n - 1) for j in range(n - 1)], k.m)
    # 其他紅杉
    src = [Tree(f"rw{i}", h, 11 + i, a.mb, a.ml).root for i, h in enumerate((92., 78., 98., 64.))]
    for s in src:
        s.location = (0, 0, -900)
    c, P_ = 0, []
    while c < 165:
        x, y = r.uniform(-230, 150), r.uniform(-250, 120)
        d = math.hypot(x, y)
        an = math.degrees(math.atan2(y, x))
        if d < 13 or (6 < an < 104 and d < 175) or (y > -6 and x > -6) or any(math.hypot(x - p, y - q) < 7.5 for p, q in P_):
            continue
        P_.append((x, y))
        TR.clone(src[r.integers(4)], (x, y, float(ground_h(x, y)) - .3), r.uniform(.80, 1.06), r.uniform(0, 6))
        c += 1
    # 蕨、倒木、小樹苗
    fr = T.ferns(1300, (-24, 24, -24, 24), 3, (.60, 1.35))
    V0, _ = C.arrays(fr)
    V0 = V0.copy()
    for i, (dx, dy) in enumerate(((-46, 0), (46, 0), (0, -46), (-46, -46), (46, -46), (0, 44), (-46, 44), (-92, -20), (-20, -92))):   # 往外鋪滿：同一批蕨搬過去，照地形放高低
        d = fr.copy()
        d.data = fr.data.copy()
        sc.collection.objects.link(d)
        W_ = V0 * ((-1) ** i, (-1) ** (i // 2), 1) + (dx, dy, 0)
        W_[:, 2] += ground_h(W_[:, 0], W_[:, 1])
        P.setv(d, W_)
    V = V0
    V[:, 2] += ground_h(V[:, 0], V[:, 1]) - 60 * (np.repeat(np.hypot(V[::4, 0], V[::4, 1]) < 4.4, 4))      # 樹幹裡的藏到地下
    P.setv(fr, V)
    lg = Tree("log", 46., 31, a.mb, a.ml)
    for o in (lg.limb, lg.leaf):
        o.hide_render = True
    lg.root.location, lg.root.rotation_euler, lg.root.scale = (-7, 13, 1.0), (math.radians(-88), 0, math.radians(74)), (1.1, 1.1, 1.)
    # 人：樹腳下抬頭看的健行者
    hk = P.empty("hiker", None, (3.6, 6.2, float(ground_h(3.6, 6.2))))
    hk.rotation_euler = (0, 0, math.radians(148))
    jk, pt, sk, pk = G.flat("m_jacket", (.50, .060, .025), .8, .2), G.flat("m_pants", (.055, .060, .075), .85), G.flat("m_hskin", (.45, .25, .17), .55), G.flat("m_pack", (.030, .090, .130), .7)
    for s in (-1, 1):
        P.give(flesh([(s * .095, 0, .90), (s * .105, .01, .50), (s * .11, -.01, .10)], [.085, .062, .052], [.09, .066, .055], 16), pt, hk)
        P.give(flesh([(s * .11, -.05, .06), (s * .115, .06, .05), (s * .12, .16, .04)], [.045, .052, .040], [.055, .050, .034], 14), pk, hk)
        P.give(flesh([(s * .19, -.01, 1.42), (s * .26, -.03, 1.17), (s * .22, .13, 1.02)], [.052, .044, .034], [.054, .044, .034], 14), jk, hk)
        P.give(ball((s * .215, .16, 1.00), (.036, .045, .040), 14), sk, hk)
    P.give(flesh([(0, 0, .86), (0, .005, 1.08), (0, 0, 1.32), (0, -.015, 1.47)], [.160, .155, .195, .10], [.115, .11, .125, .085], 28), jk, hk)
    P.give(flesh([(0, -.17, 1.02), (0, -.20, 1.22), (0, -.17, 1.46)], [.14, .155, .12], [.085, .11, .08], 20), pk, hk)
    hh = P.empty("hh", hk, (0, -.02, 1.53))
    hh.rotation_euler = (.55, 0, 0)
    P.give(ball((0, .01, .12), (.078, .098, .115), 22), sk, hh)
    P.give(ball((0, -.012, .150), (.086, .104, .098), 22), jk, hh)
    P.give(flesh([(0, 0, .165), (0, 0, .172)], [.150, .148], [.165, .163], 28, 1), jk, hh)                # 帽沿
    for s in (-1, 1):
        P.give(flesh([(s * .10, -.12, 1.46), (s * .115, .0, 1.50), (s * .11, .115, 1.38), (s * .10, .10, 1.12)], [.022] * 4, [.010] * 4, 10), pk, hk)
        P.give(flesh([(s * .13, -.23, 1.08), (s * .13, -.24, 1.28)], [.030, .030], [.035, .035], 12), pt, hk)
    # 光束：從樹冠縫斜射下來的柔邊長片
    k = G.Nodes("m_shaft")
    fd = k.N.new("ShaderNodeValue")
    uv = k.attr("sh", "Vector")
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(uv, sp.inputs[0])
    dr = k.N.new("ShaderNodeVectorMath")
    k.L.new(k.N.new("ShaderNodeNewGeometry").outputs["Position"], dr.inputs[0])
    al = k.math("MULTIPLY", k.math("POWER", k.rng(k.math("ABSOLUTE", sp.outputs[0]), 1., 0., 0, 1), 2.3), k.math("MULTIPLY", k.rng(sp.outputs[1], 0, .30), k.rng(sp.outputs[1], .72, 1., 1, 0)))
    al = k.math("MULTIPLY", al, k.rng(k.noise(dr.outputs[0], .09, 4), .35, .65, .35, 1.))
    em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    em.inputs[0].default_value, em.inputs[1].default_value = (1., .90, .66, 1), 1.0
    k.L.new(k.math("MULTIPLY", k.math("MULTIPLY", al, k.attr("st")), fd.outputs[0]), mx.inputs[0])
    k.L.new(tr.outputs[0], mx.inputs[1])
    k.L.new(em.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(q for q in k.N if q.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    m = 34
    base, wd, stg = np.stack([r.uniform(-60, 34, m), r.uniform(-70, 26, m), 0 * r.random(m)], 1), r.uniform(.9, 3.6, m), r.uniform(.10, .26, m)
    shf = obj("shafts", np.zeros((m * 4, 3)), np.arange(m * 4).reshape(-1, 4).tolist(), k.m, False)
    P.attr(shf, "sh", np.tile([(-1, 0, 0), (1, 0, 0), (1, 1, 0), (-1, 1, 0)], (m, 1)), "FLOAT_VECTOR")
    P.attr(shf, "st", np.repeat(stg, 4))
    hd = np.array([-.50, .42]) / math.hypot(.50, .42)                                            # 光束不能切過主角樹幹
    off = base[:, 0] * hd[1] - base[:, 1] * hd[0]
    base[:, :2] += (np.where(np.abs(off) < 9, np.where(off >= 0, 1, -1) * (9.5 - np.abs(off)) + 0, 0))[:, None] * np.array([hd[1], -hd[0]])
    shf.visible_shadow = False
    sdir = np.array(V3((-.50, .42, .62)).normalized())
    mist = T.Dust(lambda t: [], n=60, ev=7, col=(.62, .68, .66), seed=8)
    MC = np.stack([r.uniform(-120, 60, 7), r.uniform(-130, -14, 7), r.uniform(6, 40, 7)], 1)
    OF, SZ = r.normal(0, 1, (7, 60, 3)) * (26, 14, 3.4), r.uniform(6, 17, (7, 60))
    crow = P.Birds(7, lambda i, t: ((17 + 4 * i) * math.cos(.33 * t + i * 1.3), (17 + 4 * i) * math.sin(.33 * t + i * 1.3), 84 + 5 * i + 3 * math.sin(.6 * t + i)), 1.9, (.018, .018, .022), (.010, .010, .012), 3)
    # 飄落的針葉
    m2 = 420
    p0, sp_, w0 = np.stack([r.uniform(-14, 16, m2), r.uniform(-8, 24, m2), r.uniform(0, 60, m2)], 1), r.uniform(.7, 1.5, m2), r.uniform(0, 6, m2)
    fl = obj("fall", np.zeros((m2 * 4, 3)), np.arange(m2 * 4).reshape(-1, 4).tolist(), G.flat("m_fall", (.30, .20, .07), .7), False)

    def step(t):
        dr.inputs[1].default_value = (1.2 * t, .5 * t, .3 * t)
        cm = np.array(sc.camera.location)
        fd.outputs[0].default_value = 1.5 * (1 - ss(cm[2], 22, 56))                               # 升過樹冠後光束消失
        for_ = base + sdir * 0
        s_ = np.cross(sdir, cm - (for_ + sdir * 40))
        s_ /= np.linalg.norm(s_, axis=1)[:, None]
        w = wd * (1 + .15 * np.sin(.5 * t + np.arange(m)))
        a0, a1 = for_ - s_ * w[:, None] * 1.5, for_ + s_ * w[:, None] * 1.5
        b0, b1 = for_ + sdir * 92 - s_ * w[:, None], for_ + sdir * 92 + s_ * w[:, None]
        P.setv(shf, np.stack([a0, a1, b1, b0], 1).reshape(-1, 3))
        crow.update(t)
        Mx = sc.camera.rotation_euler.to_matrix()
        rx, up = np.array(Mx.col[0]), np.array(Mx.col[1])
        c_ = (MC[:, None] + OF + np.array([4.5 * t, 1.6 * t, 0])).reshape(-1, 3)
        q = SZ.reshape(-1, 1)
        mist.o.data.vertices.foreach_set("co", np.stack([c_ + q * (rx * i + up * j * .55) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1).astype("f").ravel())
        mist.o.data.attributes["da"].data.foreach_set("value", np.full(len(c_) * 4, .085, "f"))
        mist.o.data.update()
        z = (p0[:, 2] - sp_ * t) % 60
        c_ = np.stack([p0[:, 0] + .5 * np.sin(1.1 * t + w0) + .1 * (60 - z), p0[:, 1] + .4 * np.cos(.9 * t + w0), z], 1)
        d1 = np.stack([np.cos(3 * t + w0), np.sin(3 * t + w0), .5 * np.sin(4 * t + w0)], 1) * .055
        d2 = np.stack([-np.sin(3 * t + w0), np.cos(3 * t + w0), 0 * w0], 1) * .012
        P.setv(fl, np.stack([c_ - d1, c_ + d2, c_ + d1, c_ - d2], 1).reshape(-1, 3))
        hh.rotation_euler = (.42 + .22 * math.sin(.5 * t), 0, .25 * math.sin(.37 * t))
    return step


def crane(t):
    """從樹腳一路升到樹頂，邊升邊繞。"""
    q = ss((t - 2) / 6.0)
    a = math.radians(66 - 26 * q)
    R = 15 + 40 * math.sin(math.pi * min(1, q * .62)) ** 1.2
    z = 2.4 + 99 * q
    return (R * math.cos(a), R * math.sin(a), z), (0, 0, z + 10 - 5.5 * q), 27


G.VIEWS["Redwood"] = [((84, 122, 26), (0, 0, 57), 27), ((8.2, 13.5, 1.7), (.4, .5, 5.4), 26), ((22, 31, 84), (0, 0, 92), 34), ((4.8, 7.4, 2.6), (.6, .4, 3.5), 30)]
G.MVIEW["Redwood"] = crane

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    keep = {}

    def make():
        keep["a"] = Redwood()
        return keep["a"]
    G.SCENE["Redwood"] = lambda: valley(keep["a"])
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
