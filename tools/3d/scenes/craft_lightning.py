"""閃電＋一台小貨車（長片「能量」第 5 位，A LIGHTNING BOLT）。公尺、地面 z=0、往 +Y 看；雲底 1,250 公尺、落點約 1.5 公里外。
    import craft_lightning as Z; a = Z.Lightning(); a.update(t)      # t＝影片秒
試片：blender -b --factory-startup -noaudio -P craft_lightning.py -- Lightning 輸出資料夾 [check|still|still02|motion|long] [寬]
分枝來自 lightning_sim.py（介電崩潰模型）。先後照真的閃電：梯級先導一步一步往下（尖端亮、後面暗）→ 接地 → 回擊由下往上衝、枝條跟著亮再先熄
→ 箭形先導＋第二、三次回擊（只走主通道）→ 變成一顆一顆的餘光。時間放慢約百倍時雨滴停在半空，打完才恢復。
貨車裡 40 箱 × 25 條＝1,000 條巧克力＝同樣的能量（旁白的對照物）。全畫面閃光一秒內最多 2 次（光敏感安全）。"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_people as P  # noqa: E402
import craft_subs as B  # noqa: E402
import lightning_sim as X  # noqa: E402
from craft_station import block  # noqa: E402

TAU, V3, ss, nss = C.TAU, Vector, G.ss, G.nss
HIT = np.array([170., 1500., 0.])                               # 落點
TL, TD, T0 = 1.15, 2.75, 3.95                                   # 先導開始、花多久、回擊的時刻（影片秒）
STROKES = ((0., 1.), (.60, .55), (1.25, .75))                   # 回擊：(晚幾秒, 強度)
FOG = (.050, .066, .088)


def clock(t, k=.988, a=.95, b=5.75, w=.10):
    """影片秒 → 真實秒：a 到 b 之間慢到約百分之一（雨停在半空），兩端平滑。"""
    sp = lambda x: w * math.log1p(math.exp(min(60., x / w))) if x / w < 60 else x
    return t - k * (sp(t - a) - sp(t - b)) + k * (sp(-a) - sp(-b))


def pulse(x, rise=.025, fall=.16):
    return 0. if x < 0 else (1 - math.exp(-x / rise)) * math.exp(-x / fall)


def flash(t):
    """回擊照亮場景的強度（平滑），0–1。"""
    s = sum(a * (1.25 * pulse(t - T0 - d, .03, .20) + .22 * pulse(t - T0 - d, .05, .75)) for d, a in STROKES)
    return s + .035 * nss(t, TL + .2, T0) * (t < T0 + .02)


THUNDER = 6.05


def boom(t):
    """震動：接地後 .35 秒一道衝擊（畫面上看得到因果），雷聲到了再震一次。車門、電線、草、車身、鏡頭都吃這條。"""
    g = lambda x, a: 0. if x < 0 else a * (1 - math.exp(-x / .05)) * math.exp(-x / .5)
    return g(t - T0 - .35, .8) + g(t - THUNDER, 1.)


def sheet(t):
    """遠處雲裡的悶光：開場和收尾都有一下。"""
    return .30 * pulse(t - .28, .07, .22) + .22 * pulse(t - 6.35, .08, .30)


# ---------------------------------------------------------------- 閃電本體
def add_mat(name, col, hot, power=1., soft=3.2):
    """加法發光的軟帶：u −1…1 橫向、i 強度。"""
    k = G.Nodes(name)
    u, i = k.attr("u"), k.attr("i")
    g = k.math("POWER", 2.71828, k.math("MULTIPLY", k.math("MULTIPLY", u, u), -soft))
    g = k.math("MULTIPLY", k.math("SUBTRACT", g, math.exp(-soft)), 1 / (1 - math.exp(-soft)), True)
    em, tr, ad = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeAddShader")
    k.put(em.inputs[0], k.mix(k.rng(k.math("MULTIPLY", i, g), .0, .6), col, hot))
    k.put(em.inputs[1], k.math("MULTIPLY", k.math("MULTIPLY", g, i), power))
    k.L.new(em.outputs[0], ad.inputs[0])
    k.L.new(tr.outputs[0], ad.inputs[1])
    k.L.new(ad.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    return k.m


def puddle(k, oc):
    """水窪的範圍（路面和倒影共用同一個函數）。"""
    wet, fine = k.noise(oc, .55, 5, .55, (2.6, .30, 1)), k.noise(oc, 40, 4, .6)
    return wet, k.rng(k.math("ADD", wet, k.math("MULTIPLY", k.math("SUBTRACT", fine, .5), .05)), .55, .66)


def mirror_mat():
    m = add_mat("bolt_mirror", (.45, .52, 1.), (.93, .95, 1.), 1., 2.4)
    k = G.Nodes.__new__(G.Nodes)
    k.m, k.N, k.L = m, m.node_tree.nodes, m.node_tree.links
    em = next(n for n in k.N if n.type == "EMISSION")
    old = em.inputs[1].links[0].from_socket
    ge = k.N.new("ShaderNodeNewGeometry").outputs["Position"]
    x = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(ge, x.inputs[0])
    on = k.math("MULTIPLY", k.rng(x.outputs[0], -1.4, -1.2), k.rng(x.outputs[0], 5.8, 5.6))
    grain = k.rng(k.noise(ge, 55, 3, .7), .35, .7, .25, 1.)
    _, pud = puddle(k, ge)
    k.L.new(k.math("MULTIPLY", k.math("MULTIPLY", old, on), k.math("ADD", k.math("MULTIPLY", grain, .55), k.math("MULTIPLY", pud, 1.5))), em.inputs[1])
    return m


class Ribbon:
    """很多條折線 → 永遠正對鏡頭的軟帶，全部放一個網格。每格只改點和強度。"""
    def __init__(self, name, paths, mat, parent=None):
        self.L = [len(p) for p in paths]
        self.P = np.concatenate(paths)
        self.org = self.P.mean(0) * [1, 0, 0] + [0, self.P[:, 1].min() - 20, 0]                                   # 透明物件照原點遠近排序：原點要放在自己的位置
        n = len(self.P)
        self.st = np.r_[0, np.cumsum(self.L)[:-1]]
        ok = np.ones(n - 1, bool)
        ok[self.st[1:] - 1] = False
        i = np.nonzero(ok)[0]
        q = lambda a: np.stack([i * 5 + a, i * 5 + a + 1, i * 5 + a + 6, i * 5 + a + 5], 1)
        self.o = G.obj(name, np.zeros((n * 5, 3)), np.concatenate([q(a) for a in range(4)]).tolist(), mat, False)
        self.o.parent, self.o.location = parent, V3(self.org)
        P.attr(self.o, "u", np.tile([-1, -.45, 0, .45, 1], n))
        self.o.data.attributes.new("i", "FLOAT", "POINT")
        self.o.visible_shadow = False
        T = np.zeros_like(self.P)
        for a, m in zip(self.st, self.L):
            p = self.P[a:a + m]
            d = np.gradient(p, axis=0) if m > 1 else p * 0
            if m > 4:
                d[1:-1] = (d[:-2] + 2 * d[1:-1] + d[2:]) / 4
            T[a:a + m] = d
        self.T = T

    def update(self, cam, w, i):
        v = self.P - cam
        s = np.cross(self.T, v)
        s /= np.linalg.norm(s, axis=1, keepdims=True) + 1e-9
        V = self.P[:, None] + s[:, None] * (np.array([-1, -.45, 0, .45, 1])[None] * np.asarray(w)[:, None])[..., None]
        P.setv(self.o, V - self.org)
        self.o.data.attributes["i"].data.foreach_set("value", np.repeat(np.asarray(i, "f"), 5))


class Bolt:
    def __init__(self, seed=11, at=HIT, parent=None):
        B_ = X.build(seed)["paths"]
        main = next(b for b in B_ if b["main"])
        off = np.asarray(at) - main["P"][-1]
        self.main = main["P"] + off
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(self.main[::-1], axis=0), axis=1))]
        self.len = s[-1]
        ps, tt, dd, rr, mm, ex = [], [], [], [], [], []
        for b in B_:
            Q = b["P"] + off
            if b["main"]:
                d, e = s[::-1], np.zeros(len(Q))
                w = np.ones(len(Q))
            else:                                                               # 枝：離主通道的路徑距離、粗細都從母枝的分岔點接下去，亮度才不會斷
                L_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
                k_, j = min(((np.linalg.norm(p - Q[0], axis=1).min(), i) for i, p in enumerate(ps)))[1], 0
                j = np.linalg.norm(ps[k_] - Q[0], axis=1).argmin()
                e, d = ex[k_][j] + L_, dd[k_][j] + L_
                w = min(max(.16, min(.62, b["r"])), rr[k_][j] * .9) * (1 - .88 * np.linspace(0, 1, len(Q)) ** 1.6)
            ps.append(Q); tt.append(b["t"]); dd.append(d); ex.append(e); rr.append(w)
            mm.append(np.full(len(Q), b["main"]))
        r = np.random.default_rng(5)                                            # 迎面先導：從地上往上長的三小條，最後 0.3 秒才出現
        self.nup = 3
        for k, x in enumerate((0., -85., 62.)):                                 # 接地前半拍就往上迎
            q = np.array(at) + [x, 20. * k, 4.]
            Q = [q]
            for _ in range(9 if k else 15):
                Q.append(Q[-1] + [r.normal(0, 7), r.normal(0, 5), r.uniform(7, 15)])
            Q = X.rough(np.array(Q), r, .2, 2)
            ps.append(Q); tt.append(np.linspace(.86, 1.0, len(Q))); dd.append(np.full(len(Q), 1e9)); ex.append(np.zeros(len(Q))); rr.append(np.linspace(.55, .15, len(Q))); mm.append(np.zeros(len(Q), bool))
        self.t, self.d, self.r, self.m, self.e = (np.concatenate(q) for q in (tt, dd, rr, mm, ex))
        self.fade = 1 - .93 * nss(np.concatenate(ps)[:, 2] + 26 * np.sin(np.arange(len(self.t)) * .05), 950, 1130)
        self.core = Ribbon("bolt_core", ps, add_mat("bolt_core", (.55, .60, 1.), (1., .98, 1.), 34., 2.6), parent)
        th = [np.r_[np.arange(0, len(p) - 1, 6), len(p) - 1] for p in ps]
        self.ix = np.concatenate([a + i for a, i in zip(self.core.st, th)])
        sm = []
        for p, i in zip(ps, th):
            q = p[i]
            for _ in range(2):
                if len(q) > 2:
                    q = np.r_[q[:1], (q[:-2] + 2 * q[1:-1] + q[2:]) / 4, q[-1:]]
            sm.append(q)
        self.halo = Ribbon("bolt_halo", sm, add_mat("bolt_halo", (.26, .30, 1.), (.62, .66, 1.), .85, 4.), parent)
        q = self.main[:: max(1, len(self.main) // 40)].copy()
        for _ in range(60):
            q[1:-1] = (q[:-2] + 2 * q[1:-1] + q[2:]) / 4
        self.wide = Ribbon("bolt_wide", [q], add_mat("bolt_wide", (.30, .34, .95), (.55, .6, 1.), .16, 3.6), parent)
        self.mir = Ribbon("bolt_mirror", [self.main[::2]], mirror_mat(), parent)
        self.mir.o.location, self.mir.org = (0, 0, 0), np.zeros(3)
        self.bead = .5 + .5 * np.sin(np.cumsum(np.r_[0, np.linalg.norm(np.diff(self.core.P, axis=0), axis=1)]) / 9. + 3 * np.sin(np.arange(len(self.t)) * .021))

    def power(self, t):
        """每個點此刻的亮度。"""
        n = 46.                                                                 # 先導分 46 步：每步往前跳、尖端亮一下
        u = (t - TL) / TD
        x = u * n
        st = (math.floor(x) + float(nss(x % 1, 0, .35))) / n
        age = st - self.t
        lead = np.where(age >= 0, .030 + .55 * np.exp(-np.maximum(age, 0) * 42) * (1 - .45 * float(nss(x % 1, .3, 1.))), 0.) * (.45 + .55 * self.r) * (1.15 - .4 * (self.m == 0))
        v = self.len / .14                                                      # 回擊由下往上：0.14 影片秒走完
        x = t - T0 - self.d / v
        front = np.where(x >= 0, np.exp(-np.maximum(x, 0) / .035) * 1.0, 0)
        on = nss(x, 0, .012)
        out = np.where(self.d > 1e8, lead * (1 - float(nss(t, T0 + .05, T0 + .3))), lead * (1 - on))              # 先導的微光留到回擊前鋒真的經過才換掉，上段才不會閃一下不見
        body = np.exp(-np.maximum(x, 0) / .30)
        br = np.exp(-np.maximum(x, 0) / .24) * np.exp(-self.e / 1900.)
        out = out + on * np.where(self.m, body * .95 + front * .8, (br * .80 + front * .35) * (.50 + .50 * self.r))
        for d, a in STROKES[1:]:                                                # 後續回擊：箭形先導由上而下（快），再由下往上；只走主通道
            y = t - T0 - d
            q = (self.len - self.d) / self.len
            tip = (y + .10) / .10
            dart = np.where((q <= tip) & (y < .01), .10 + .5 * np.exp(-np.maximum(tip - q, 0) * 14), 0)
            z = y - self.d / v
            out = out + self.m * (dart + a * nss(z, 0, .012) * (np.exp(-np.maximum(z, 0) / .26) + .5 * np.exp(-np.maximum(z, 0) / .035)))
        late = float(nss(t, T0 + 1.55, T0 + 1.95))                               # 收尾：冷卻不均，剩一節一節的珠子
        glow = self.m * .10 * float(nss(t, T0 + 1.25, T0 + 1.5)) * (1 - float(nss(t, T0 + 1.9, T0 + 2.6)))
        return self.fade * np.where(self.t > 9, 0, out * (1 - late * .9 * (1 - self.bead)) + glow * (1 - late + late * 1.6 * self.bead ** 2))

    def mirror(self, cam, i):
        """鏡頭看到的倒影落在路面哪裡：鏡像點和鏡頭的連線穿過 z=.05 的地方。"""
        Q = self.main[::2] * [1, 1, -1]
        u = (cam[2] - .06) / (cam[2] - Q[:, 2] + 1e-6)
        G_ = cam + (Q - cam) * u[:, None]
        G_[:, 2] = .062
        R = self.mir
        D = np.linalg.norm(G_ - cam, axis=1)
        g = G_.copy()
        for _ in range(6):
            g[1:-1] = (g[:-2] + 2 * g[1:-1] + g[2:]) / 4
        R.P, R.T = g, np.gradient(g, axis=0)
        s = np.stack([R.T[:, 1], -R.T[:, 0], 0 * D], 1)
        s = np.stack([np.full(len(D), 1.), 0 * D, 0 * D], 1)                      # 路面上往左右攤開
        w = .06 + .026 * D
        V = g[:, None] + s[:, None] * (np.array([-1, -.45, 0, .45, 1])[None] * w[:, None])[..., None]
        P.setv(R.o, V)
        R.o.data.attributes["i"].data.foreach_set("value", np.repeat(i[self.m][::2] * (D < 900), 5).astype("f"))

    def update(self, t, cam):
        i = self.power(t)
        self.mirror(cam, i)
        k = np.clip(i, 0, 1.4)
        self.core.update(cam, (.9 + 5.4 * self.r ** 1.1) * (.60 + .55 * k ** .5), i)
        h = i[self.ix]
        self.halo.update(cam, (16 + 44 * self.r[self.ix]) * (.55 + .6 * np.clip(h, 0, 1.4) ** .5), h * (.35 + .65 * self.r[self.ix]))
        m = np.interp(np.linspace(0, 1, len(self.wide.P)), np.linspace(0, 1, int(self.m.sum())), i[self.m])
        self.wide.update(cam, np.full(len(self.wide.P), 330.), np.clip(m, 0, 1.6) * float(nss(t, T0, T0 + .08)))


# ---------------------------------------------------------------- 貨車
def wetpaint(name, col, rough=.24, coat=.7, drops=1., metal=0., grime=.35):
    """淋雨的烤漆：髒污往下流的直紋、大小兩層水珠（凸起而且更亮滑）。"""
    k = G.Nodes(name)
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, s = k.noise(oc, 2.2, 6, .6), k.noise(oc, 7, 5, .6, (3.2, 3.2, .22))
    dirt = k.math("MULTIPLY", k.rng(s, .46, .72), grime)
    k.put(k.b.inputs["Base Color"], k.mix(dirt, k.mix(k.rng(a, .3, .7), col, tuple(c * .86 for c in col)), (.075, .066, .056)))
    h = None
    for sc, th in ((95, .30), (38, .20)):
        v = k.N.new("ShaderNodeTexVoronoi")
        v.inputs["Scale"].default_value = sc
        k.L.new(oc, v.inputs["Vector"])
        d = k.rng(v.outputs["Distance"], 0, th, 1, 0)
        sp = k.N.new("ShaderNodeSeparateColor")
        k.L.new(v.outputs["Color"], sp.inputs[0])
        d = k.math("MULTIPLY", d, k.rng(sp.outputs[0], .45, .5))
        h = d if h is None else k.math("MAXIMUM", h, d)
    k.put(k.b.inputs["Roughness"], k.math("SUBTRACT", k.math("ADD", rough, k.math("MULTIPLY", dirt, .4)), k.math("MULTIPLY", h, .15), True))
    k.b.inputs["Metallic"].default_value, k.b.inputs["Coat Weight"].default_value, k.b.inputs["Coat Roughness"].default_value = metal, coat, .06
    k.put(k.b.inputs["Normal"], k.bump(h, .55 * drops, .003))
    return k.m


def glow_mat(name, col, e):
    m = G.flat(name, tuple(c * .6 for c in col), .25, coat=.6)
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (*col, 1), e
    return m, b.inputs["Emission Strength"]


def card_mat():
    k = G.Nodes("carton")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, f = k.noise(oc, 3, 5), k.noise(oc, 60, 4, .6, (1, 1, 14))
    c = k.mix(k.rng(a, .3, .7), (.40, .255, .130), (.315, .195, .098))
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(f, .45, .7, 0, .35), c, (.22, .135, .068)))
    k.b.inputs["Roughness"].default_value = .82
    k.put(k.b.inputs["Normal"], k.bump(f, .22, .002))
    return k.m


def contour(hw, z0, z1, r, crown=.03, nz=24):
    """開口朝下的截面 (x, z)：右下 → 頂 → 左下。hw 可以是函數(z)。"""
    f = hw if callable(hw) else (lambda z: hw)
    q = [(f(z), z) for z in np.linspace(z0, z1 - r, nz)]
    w = f(z1 - r)
    q += [(w - r + r * math.cos(a), z1 - r + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, 8)[1:]]
    top = [(x, z1 + crown * (1 - (x / (w - r)) ** 2)) for x in np.linspace(w - r, 0, 8)[1:]]
    q += top
    return np.array(q + [(-x, z) for x, z in q[-2::-1]])


def skin_rings(name, R, mat, parent, flip=False):
    """一圈圈斷面（同點數、不封口）接成面。"""
    n = len(R[0])
    V = np.concatenate(R)
    F = [(i * n + k, i * n + k + 1, (i + 1) * n + k + 1, (i + 1) * n + k) for i in range(len(R) - 1) for k in range(n - 1)]
    o = G.obj(name, V, [f[::-1] for f in F] if flip else F, mat)
    o.parent = parent
    o.data.set_sharp_from_angle(angle=math.radians(36))
    return o


class Van:
    """小貨車：車尾 y=0、車頭 +Y 5.7。後門打開 118 度，裡面 40 箱巧克力。"""
    def __init__(self, parent=None):
        g = self.g = P.empty("van", parent, (0, 0, 0))
        self.paint = wetpaint("vn_paint", (.66, .63, .56))
        brown = wetpaint("vn_brown", (.120, .046, .022), .28)
        blk, rub = wetpaint("vn_plastic", (.030, .031, .033), .5, 0., .6), C.paint("vn_rubber", (.020, .020, .021), .78, scale=9, micro=.5)
        steel, zinc = C.paint("vn_steel", (.42, .43, .45), .32, 1., scale=5), C.paint("vn_zinc", (.50, .51, .52), .46, .55, scale=3, grime=.16)
        liner = C.paint("vn_liner", (.42, .40, .37), .6, scale=3, grime=.4, micro=.25)
        ply = C.paint("vn_ply", (.30, .19, .095), .55, scale=2.2, grime=.45, micro=.5)
        glass = G.flat("vn_glass", (.030, .042, .050), .08, coat=1.)
        ink = G.flat("vn_ink", (.085, .032, .015), .5)
        cream = G.flat("vn_cream", (.80, .72, .56), .5)
        self.red, self.eR = glow_mat("vn_red", (1., .020, .012), 1.6)
        self.amb, self.eA = glow_mat("vn_amber", (1., .30, .015), 1.)
        white, _ = glow_mat("vn_white", (1., .93, .80), .15)
        led, self.eL = glow_mat("vn_led", (1., .80, .52), 14.)
        # ---------------- 車身
        seg = ((.40, 1.80), (1.98, 3.42))

        def width(y):
            t = float(nss(y, 4.6, 5.7))

            def f(z):
                w = 1.0 - .055 * float(nss(z, 1.5, 2.6)) ** 1.3 - .030 * float(nss(z, .75, .40)) - .12 * t
                w -= .014 * float(nss(z, 1.15, 1.18) * nss(z, 1.27, 1.24))                                            # 腰線的凹槽
                for a, b in seg:                                                                                      # 沖壓的凹板
                    w -= .017 * float(nss(z, 1.40, 1.45) * nss(z, 2.24, 2.19) * nss(y, a, a + .05) * nss(y, b, b - .05))
                return w
            return f

        def ztop(y):
            return 2.56 - 1.18 * float(nss(y, 4.15, 5.35)) - .40 * float(nss(y, 5.2, 5.75)) - .035 * float(nss(y, .22, 0))
        ys = np.unique(np.r_[0, .012, .03, .06, .11, .18, .26, np.arange(.36, 3.6, .06), .40, .45, 1.75, 1.80, 1.98, 2.03, 3.37, 3.42, np.linspace(3.7, 5.74, 26)])
        R = []
        for y in ys:
            q = contour(width(y), .40, ztop(y), .20)
            k = 1 - .028 * float(nss(y, .10, 0)) ** 2
            rib = .010 * (np.cos(q[:, 0] * 24) > .2) * (q[:, 1] > ztop(y) - .02) * float(nss(y, .3, .5) * nss(y, 3.9, 3.6))
            R.append(np.stack([q[:, 0] * k, np.full(len(q), y), q[:, 1] + rib], 1))
        self.body = skin_rings("vn_body", R, self.paint, g)
        ap = contour(.845, .665, 2.36, .07, .0)
        edge = R[0]
        lip = lambda y, s: np.stack([ap[:, 0] * s, np.full(len(ap), y), .665 + (ap[:, 1] - .665) * s], 1)
        skin_rings("vn_frame", [edge, edge * [.992, 1, .998] + [0, -.012, 0], edge * [.955, 0, .985] + [0, -.016, .010], lip(-.016, 1.03), lip(-.004, 1.0), lip(.05, .995), lip(.052, .97)], self.paint, g, True)
        q = lip(-.018, 1.012)                                                                                          # 門框膠條
        B.tube("vn_seal", [tuple(p) for p in q], .013, rub, g, 8)
        inn = contour(.90, .66, 2.42, .10, .0)
        skin_rings("vn_liner", [np.stack([inn[:, 0], np.full(len(inn), y), inn[:, 1]], 1) for y in np.linspace(.052, 2.7, 12)], liner, g, True)
        block((0, 2.72, 1.55), (1.86, .03, 1.86), [liner], g, .006)
        block((0, 1.36, .645), (1.80, 2.70, .036), [ply], g, .004)
        for i in range(9):                                                                                             # 車廂立柱、貨物固定軌
            y = .30 + i * .29
            for sx in (-1, 1):
                block((sx * .885, y, 1.50), (.030, .05, 1.62), [zinc], g, .008)
        for sx in (-1, 1):
            for z in (1.15, 1.85):
                block((sx * .862, 1.35, z), (.018, 2.5, .055), [steel], g, .004)
        self.lamp = block((0, .42, 2.385), (.62, .085, .022), [led], g, .006)
        # ---------------- 箱子：4 寬 × 5 高 × 2 深 ＝ 40 箱，每箱 25 條
        gold = C.paint("vn_gold", (.78, .52, .17), .26, 1., scale=20, grime=.15)
        card, tape = card_mat(), G.flat("vn_tape", (.52, .37, .20), .28, coat=.4)
        rg = np.random.default_rng(8)
        w, d, h = .395, .30, .250
        for j in range(2):
            for k in range(5):
                for i in range(4):
                    c = V3(((i - 1.5) * (w + .012) + rg.normal(0, .005), .30 + j * (d + .02) + rg.normal(0, .012), .665 + k * (h + .004) + h / 2))
                    a = rg.normal(0, .018)
                    e = P.empty("bx", g, tuple(c))
                    e.rotation_euler = (0, 0, a)
                    block((0, 0, 0), (w, d, h), [card], e, .006)
                    block((0, 0, h / 2 + .0008), (.055, d + .003, .0012), [tape], e, .0004)
                    block((0, -d / 2 - .0008, h / 2 - .035), (.055, .0014, .075), [tape], e, .0004)
                    block((0, 0, h / 2 + .0004), (w - .012, .0035, .001), [ink], e, .0003)
                    if (i, j, k) == (1, 0, 3):                                                                          # 打開的一箱：25 條包好的巧克力，端面朝外
                        block((0, -d / 2 - .0006, 0), (w - .030, .0016, h - .030), [rub], e, .0004)
                        for u in range(5):
                            for v in range(5):
                                p_ = (-.146 + u * .073, -d / 2 - .010, -.088 + v * .044)
                                block(p_, (.066, .030, .034), [brown], e, .006)
                                block((p_[0], p_[1] - .0155, p_[2]), (.044, .002, .015), [gold], e, .0008)
                                block((p_[0], p_[1] - .010, p_[2] + .0175), (.066, .008, .002), [gold], e, .0008)
                        continue
                    if j == 0:
                        rt = (math.pi / 2, 0, 0)
                        B.text("CHOCOLATE", .044, ink, e, (0, -d / 2 - .0012, .012), rt, .0006)
                        B.text("25 BARS", .058, ink, e, (0, -d / 2 - .0012, -.058), rt, .0006)
                        for sx in (-1, 1):
                            block((sx * .158, -d / 2 - .0010, .072), (.026, .0012, .036), [ink], e, .0004)
        # ---------------- 後門：每扇有內板、凹槽、窗、鉸鏈、鎖桿
        self.doors = []
        for sx in (-1, 1):
            e = P.empty("door", g, (sx * .935, -.028, 0))
            W, H0, H1 = .925, .70, 2.375
            o = block((-sx * W / 2, .0, (H0 + H1) / 2), (W, .048, H1 - H0), [self.paint], e, .018)
            block((-sx * W / 2, .027, (H0 + H1) / 2), (W - .07, .012, H1 - H0 - .07), [liner], e, .006)
            block((-sx * W / 2, .034, 1.97), (W - .26, .016, .50), [rub], e, .05)
            block((-sx * W / 2, .040, 1.97), (W - .31, .012, .45), [glass], e, .04)
            block((-sx * W / 2, -.027, 1.97), (W - .26, .010, .50), [rub], e, .05)
            block((-sx * W / 2, -.031, 1.97), (W - .31, .010, .45), [glass], e, .04)
            for z, hh in ((1.36, .42), (.94, .30)):                                                                   # 內板的沖壓凹板＋加強筋
                block((-sx * W / 2, .036, z), (W - .20, .010, hh), [liner], e, .03)
                block((-sx * W / 2, .043, z), (W - .30, .010, hh - .10), [zinc], e, .025)
            for z in (.86, 1.55, 2.26):                                                                              # 鉸鏈
                B.tube("hinge", [(0, .0, z - .055), (0, .0, z + .055)], .017, steel, e, 12)
                block((-sx * .075, -.026, z), (.13, .012, .062), [self.paint], e, .005)
            xl = -sx * (W - .065)
            B.tube("rod", [(xl, .052, .76), (xl, .052, 2.32)], .0085, steel, e, 8)
            block((xl, .056, 1.42), (.085, .035, .20), [blk], e, .010)
            block((xl, .080, 1.45), (.030, .030, .11), [steel], e, .008)
            for z in (.79, 2.29):
                block((xl, .052, z), (.050, .034, .060), [steel], e, .007)
            C.rivets("dr", [((-sx * x_, .036, z_), (0, 1, 0)) for x_ in np.linspace(.055, W - .055, 9) for z_ in (.755, 1.625, 2.325)], .007, zinc, e, 8)
            self.doors.append((e, sx))
        # ---------------- 車尾外側：燈、保險桿、車牌、反光片、排氣管、擋泥板
        for sx in (-1, 1):
            for z, m, hh in ((1.50, self.red, .20), (1.275, self.amb, .16), (1.08, white, .12)):
                block((sx * .925, -.026, z), (.082, .034, hh), [m], g, .012)
                for q in range(int(hh / .02)):
                    block((sx * .925, -.0445, z - hh / 2 + .014 + q * .02), (.070, .003, .004), [m], g, .001)
            block((sx * .925, -.020, 1.31), (.104, .026, .62), [blk], g, .014)
            block((sx * .70, -.150, .455), (.16, .012, .045), [self.red], g, .005)
            block((sx * .80, .62, .24), (.24, .018, .36), [rub], g, .006)                                             # 擋泥板（在後輪後面）
            m_ = P.empty("mir", g, (sx * 1.20, 4.35, 1.62))
            block((0, 0, 0), (.20, .11, .36), [blk], m_, .035)
            block((0, -.056, .03), (.165, .008, .24), [glass], m_, .02)
            B.tube("arm", [(-sx * .05, .02, -.10), (-sx * .24, .10, -.14)], .022, blk, m_, 8)
        block((0, -.075, .475), (1.90, .20, .17), [blk], g, .035)
        block((0, -.105, .565), (1.30, .16, .012), [steel], g, .004)
        C.rivets("tread", [((x_, y_, .571), (0, 0, 1)) for x_ in np.linspace(-.60, .60, 31) for y_ in (-.165, -.135, -.105, -.075, -.045)], .007, steel, g, 6)
        block((0, -.180, .470), (.53, .010, .115), [cream], g, .008)
        B.text("1000 BARS", .078, ink, g, (0, -.1865, .468), (math.pi / 2, 0, 0), .001)
        for sx in (-1, 1):
            block((sx * .33, -.176, .515), (.055, .022, .022), [white], g, .006)
        B.tube("exh", B.spline([(-.52, .9, .30), (-.56, .3, .28), (-.60, -.06, .26)], 12), .032, steel, g, 14)
        B.tube("hook", B.spline([(.52, .02, .36), (.52, -.13, .34), (.52, -.17, .30), (.52, -.12, .27)], 14), .014, steel, g, 8)
        block((0, 2.6, .42), (1.70, 4.9, .10), [rub], g, .02)
        B.tube("axle", [(-.80, 1.12, .34), (.80, 1.12, .34)], .055, blk, g, 12)
        block((0, -.016, 2.475), (.46, .026, .040), [self.red], g, .010)
        for x_ in (-.62, .62):
            block((x_, -.010, 2.478), (.075, .024, .026), [self.amb], g, .008)
        # 車側：棕色腰帶、防擦條、字、滑門軌、門把
        for sx in (-1, 1):
            block((sx * 1.000, 2.10, .80), (.016, 3.9, .22), [brown], g, .006)
            block((sx * 1.006, 2.10, 1.03), (.026, 3.9, .055), [blk], g, .010)
            block((sx * .992, 2.2, 1.33), (.022, 2.6, .022), [blk], g, .006)
            for y in (1.89, 3.52):
                block((sx * .985, y, 1.55), (.006, .009, 1.75), [rub], g, .002)
            block((sx * 1.004, 2.12, 1.52), (.030, .17, .034), [blk], g, .010)
        B.text("COCOA EXPRESS", .150, ink, g, (.972, 2.70, 1.80), (math.pi / 2, 0, math.pi / 2), .004)
        # 輪胎：胎塊、鋼圈
        for sx in (-1, 1):
            for y in (1.12, 4.62):
                e = P.empty("wh", g, (sx * .86, y, .335))
                pr = np.array([(-.105, .20), (-.118, .25), (-.112, .305), (-.085, .328), (0, .333), (.085, .328), (.112, .305), (.118, .25), (.105, .20)])
                a = np.arange(72) * TAU / 72
                V = np.stack([np.repeat(pr[:, 0], 72), np.outer(pr[:, 1], np.cos(a)).ravel(), np.outer(pr[:, 1], np.sin(a)).ravel()], 1)
                t_ = G.obj("ty", V, [(i * 72 + k, i * 72 + (k + 1) % 72, (i + 1) * 72 + (k + 1) % 72, (i + 1) * 72 + k) for i in range(8) for k in range(72)], rub)
                t_.parent = e
                V, F = [], []
                for q in range(44):
                    for b, x_ in enumerate((-.078, -.028, .028, .078)):
                        t = TAU * (q + .5 * (b % 2)) / 44
                        i0 = len(V)
                        for r_, s_ in ((.326, 1.), (.343, .86)):
                            for du, dv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                                aa = t + dv * .050 * s_ + du * .012
                                V.append((x_ + du * .021 * s_, r_ * math.cos(aa), r_ * math.sin(aa)))
                        F += [(i0 + 4, i0 + 5, i0 + 6, i0 + 7)] + [(i0 + m, i0 + (m + 1) % 4, i0 + 4 + (m + 1) % 4, i0 + 4 + m) for m in range(4)]
                o = G.obj("tr", V, F, rub, False)
                o.parent = e
                B.tube("rim", [(sx * .02, 0, 0), (sx * .10, 0, 0), (sx * .112, 0, 0)], [.215, .215, .20], zinc, e, 40)
                B.tube("hub", [(sx * .10, 0, 0), (sx * .135, 0, 0)], [.075, .055], blk, e, 20)
        # 燈光
        self.L, self.cargo = [], []
        for loc, sz, en, col, tg in (((0, .62, 2.36), .55, 26., (1., .76, .46), (0, .1, 1.0)), ((0, .10, 2.30), .5, 16., (1., .76, .46), (0, .35, .9))):
            l_ = bpy.data.lights.new("cargo", "AREA")
            l_.size, l_.energy, l_.color = sz, en, col
            l_.specular_factor = .15
            self.cargo.append((l_, en))
            o = bpy.data.objects.new("cargo", l_)
            bpy.context.scene.collection.objects.link(o)
            o.parent, o.location = g, loc
            o.rotation_euler = (V3(tg) - V3(loc)).to_track_quat("-Z", "Y").to_euler()
        for sx in (-1, 1):
            for col, z, en, nm in (((1., .30, .03), 1.27, 4.5, "A"), ((1., .03, .015), 1.50, 1.1, "R")):
                l_ = bpy.data.lights.new("tail" + nm, "POINT")
                l_.shadow_soft_size, l_.energy, l_.color = .06, en, col
                o = bpy.data.objects.new("tail" + nm, l_)
                bpy.context.scene.collection.objects.link(o)
                o.parent, o.location = g, (sx * .95, -.16, z)
                self.L.append((l_, nm, en))
            l_ = bpy.data.lights.new("head", "SPOT")
            l_.spot_size, l_.spot_blend, l_.energy, l_.color, l_.shadow_soft_size = math.radians(46), .7, 2600., (1., .90, .74), .06
            o = bpy.data.objects.new("head", l_)
            bpy.context.scene.collection.objects.link(o)
            o.parent, o.location = g, (sx * .72, 5.85, .85)
            o.rotation_euler = V3((.05, 1, -.075)).to_track_quat("-Z", "Y").to_euler()
        gust = lambda s: .05 * math.sin(s * 1.9) + .035 * math.sin(s * 4.3 + 1) + .02 * math.sin(s * 7.7)
        self.sway = [C.Follow(gust, 1.3, .22), C.Follow(lambda s: gust(s + 1.7), 1.1, .22)]

    def update(self, t):
        s = clock(t)
        for (e, sx), f in zip(self.doors, self.sway):
            e.rotation_euler = (0, 0, sx * (math.radians(116 if sx < 0 else 150) + f(s) + .16 * boom(t) * math.sin((t - THUNDER) * 12 + sx)))
        b = float(nss((s * 1.35 + .78) % 1, 0, .08) * nss((s * 1.35 + .78) % 1, .56, .46))                                     # 雙黃燈
        self.eA.default_value = .15 + 11 * b
        for l_, nm, en in self.L:
            l_.energy = en * (.8 * b if nm == "A" else 1)
        k = .0025 * math.sin(s * 5.1) + .002 * math.sin(s * 8.3 + 1)                                                          # 陣風推車身
        self.g.rotation_euler = (.004 * boom(t) * math.sin((t - THUNDER) * 24), k + .008 * boom(t) * math.sin((t - THUNDER) * 17), 0)


class Lightning:
    t0, dt, tstill, near, clip = 1.5, .40, 4.02, .1, 14000

    def __init__(self, parent=None):
        self.bolt = Bolt(11, HIT, parent)
        self.van = Van(parent)
        self.van.g.location = (-2.85, 0, .02)
        self.van.g.rotation_euler = (0, 0, 0)

    def update(self, t):
        c = bpy.context.scene.camera
        self.bolt.update(t, np.array(c.location if c else (0, -8, 1.6)))
        self.van.update(t)

    def check(self):
        last, worst = None, 0
        for i in range(0, 480):
            t = i / 60
            p = self.bolt.power(t)
            assert np.isfinite(p).all(), t
            f = flash(t)
            worst = max(worst, abs(f - last) if last is not None else 0)
            last = f
        n = [flash(i / 60) for i in range(480)]
        pk = [i / 60 for i in range(1, 479) if n[i] > n[i - 1] and n[i] >= n[i + 1] and n[i] > .1]
        print("TRIS CHECK 亮度正常；閃光峰", [round(x, 2) for x in pk], "｜單格最大變化 %.2f" % worst, "｜慢動作時雨滴每秒掉 %.1f 公分" % (100 * 8.5 * (clock(3.1) - clock(3.0)) / .1), "｜三角形", sum(len(o.data.loop_triangles) or sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))


# ---------------------------------------------------------------- 場景：雨夜的鄉間公路
class Rain:
    """近處的雨：每滴一片面向鏡頭的細長片。長度＝這一格真的掉多遠，所以時間放慢就縮成懸在半空的水滴。"""
    BOX = (np.array([-9., -7., 0.]), np.array([9., 24., 8.5]))

    def __init__(self, n=3400, seed=3):
        r = np.random.default_rng(seed)
        self.p, self.v = r.uniform(*self.BOX, (n, 3)), np.stack([np.full(n, 1.5), np.full(n, -.7), -r.uniform(7.2, 9.4, n)], 1)
        self.s = r.uniform(.0028, .0052, n)
        i = np.arange(n) * 4
        self.o = G.obj("rain", np.zeros((n * 4, 3)), np.stack([i, i + 1, i + 2, i + 3], 1).tolist(), None, False)
        P.attr(self.o, "duv", np.tile([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]], (n, 1)), "FLOAT_VECTOR")
        self.o.data.attributes.new("a", "FLOAT", "POINT")
        k = G.Nodes("rain")
        ln = k.N.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        k.L.new(k.attr("duv", "Vector"), ln.inputs[0])
        g = k.math("MULTIPLY", k.rng(ln.outputs["Value"], 1., .25), k.attr("a"))
        em, tr, ad = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeAddShader")
        em.inputs[0].default_value = (.70, .80, 1., 1)
        k.L.new(g, em.inputs[1])
        k.L.new(em.outputs[0], ad.inputs[0])
        k.L.new(tr.outputs[0], ad.inputs[1])
        k.L.new(ad.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
        k.m.surface_render_method = "BLENDED"
        self.o.data.materials.append(k.m)
        self.o.visible_shadow = False

    def update(self, t, cam, van):
        s, rate = clock(t), (clock(t + .004) - clock(t - .004)) / .008
        lo, hi = self.BOX
        q = lo + (self.p + self.v * s - lo) % (hi - lo)
        L = np.maximum(np.linalg.norm(self.v, axis=1) * rate / 110., self.s * 3.4)                      # 快門約 1/110 秒
        u = self.v / np.linalg.norm(self.v, axis=1, keepdims=True)
        d = q - cam
        D = np.linalg.norm(d, axis=1)
        w = np.cross(u, d)
        w /= np.linalg.norm(w, axis=1, keepdims=True) + 1e-9
        wid = np.maximum(self.s * (.55 + .45 * (1 - rate)), D * .00042)
        V = np.stack([q + a * w * wid[:, None] + b * u * L[:, None] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1)
        inside = (np.abs(q[:, 0] - van[0]) < 1.0) & (q[:, 1] > van[1] - .02) & (q[:, 1] < van[1] + 5.7) & (q[:, 2] < 2.6)
        a = (.055 + .10 * (1 - rate) + .85 * flash(t) + .12 * sheet(t)) * nss(D, .9, 2.2) * (1 - nss(D, 8, 17)) * ~inside
        P.setv(self.o, V)
        self.o.data.attributes["a"].data.foreach_set("value", np.repeat(a, 4).astype("f"))


class Splash:
    """落在柏油上的水花：一圈往外擴的水冠（短錐面），照真實時間走，慢動作時停在半空。"""
    def __init__(self, n=420, seed=6):
        r = np.random.default_rng(seed)
        self.p = np.stack([r.uniform(-1.0, 5.6, n), r.uniform(-6.6, 14, n) ** 1., np.full(n, .012)], 1)
        self.ph, self.k, self.n = r.random(n), r.uniform(.7, 1.3, n), n
        m = 14
        a = np.arange(m) * TAU / m
        self.c = np.stack([np.cos(a), np.sin(a)], 1)
        self.jag = r.uniform(.45, 1.3, (n, m))
        self.m = m
        F = [(i * 2 * m + k, i * 2 * m + (k + 1) % m, i * 2 * m + m + (k + 1) % m, i * 2 * m + m + k) for i in range(n) for k in range(m)]
        self.o = G.obj("splash", np.zeros((n * 2 * m, 3)), F, None)
        self.o.data.attributes.new("i", "FLOAT", "POINT")
        P.attr(self.o, "u", np.zeros(n * 2 * m))
        self.o.data.materials.append(add_mat("splash", (.55, .68, .9), (.8, .9, 1.), 1., 1.))
        self.o.visible_shadow = False

    def update(self, t):
        s = clock(t)
        x = (s / (.26 * self.k) + self.ph * 7) % 7                                                                     # 每處隔一陣子才落一滴
        cyc = np.floor(s / (.26 * self.k) + self.ph * 7) // 7
        u = np.clip(x, 0, 1)
        on = (x < 1)
        off = np.stack([np.sin(cyc * 12.9 + self.ph * 50), np.sin(cyc * 7.3 + self.ph * 91), 0 * u], 1) * [.5, .5, 0]
        c = self.p + off
        r0 = .010 + .040 * u ** .6 * self.k
        h = .055 * self.k * 4 * u * (1 - u) * 1.0
        V = np.zeros((self.n, 2 * self.m, 3))
        V[:, :self.m, :2] = c[:, None, :2] + self.c[None] * r0[:, None, None]
        V[:, self.m:, :2] = c[:, None, :2] + self.c[None] * (r0 * 1.55)[:, None, None]
        V[:, :self.m, 2] = .012
        V[:, self.m:, 2] = .012 + h[:, None] * self.jag
        P.setv(self.o, V)
        b = np.zeros((self.n, 2 * self.m))
        lum = (.05 + .9 * flash(t) + .06 * sheet(t)) * on * (1 - u) ** .5
        b[:, :self.m], b[:, self.m:] = lum[:, None], .35 * lum[:, None]
        self.o.data.attributes["i"].data.foreach_set("value", b.ravel().astype("f"))


def storm():
    """雷雨雲底：40 層薄片，越低越稀（只剩垂下來的團塊）；光從通道的位置在雲裡散開。回傳要每格改的插孔。"""
    lay, m = 40, 60
    g = np.linspace(-1, 1, m)
    gx, gy = np.sign(g) * np.abs(g) ** 1.4 * 7500, 1800 + np.sign(g) * np.abs(g) ** 1.3 * 6500
    XX, YY = np.meshgrid(gx, gy, indexing="ij")
    V, F, H = [], [], []
    for i in range(lay):
        q = i / (lay - 1)
        V.append(np.stack([XX, YY - 9000, 0 * XX + 1010 + 520 * q], -1).reshape(-1, 3))
        a, b = np.meshgrid(np.arange(m - 1), np.arange(m - 1), indexing="ij")
        a, b = a.ravel() * m + b.ravel() + i * m * m, None
        F.append(np.stack([a, a + m, a + m + 1, a + 1], 1))
        H.append(np.full(m * m, q))
    k = G.Nodes("storm")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    mv = k.N.new("ShaderNodeVectorMath")
    k.L.new(oc, mv.inputs[0])
    q = k.attr("h")
    c1, c2, c3 = k.noise(mv.outputs[0], .00085, 3, .5), k.noise(mv.outputs[0], .0021, 5, .56), k.noise(mv.outputs[0], .016, 5, .6)
    of = k.N.new("ShaderNodeVectorMath")
    k.L.new(mv.outputs[0], of.inputs[0])
    of.inputs[1].default_value = (35., 95., -90.)
    rel = k.math("ADD", k.math("MULTIPLY", k.math("SUBTRACT", c2, k.noise(of.outputs[0], .0021, 5, .56)), 4.2), k.math("MULTIPLY", k.math("SUBTRACT", c3, .5), .5))
    den = k.math("ADD", k.math("ADD", k.math("MULTIPLY", k.math("SUBTRACT", c1, .5), 2.2), k.math("MULTIPLY", k.math("SUBTRACT", c2, .5), 1.9)), k.math("MULTIPLY", k.math("SUBTRACT", c3, .5), .62))
    lev = k.math("ADD", den, k.math("SUBTRACT", k.math("MULTIPLY", q, 1.25), .52))
    al = k.math("MULTIPLY", k.rng(lev, 0, .16), .36)
    ge = k.N.new("ShaderNodeNewGeometry").outputs["Position"]
    F_ = []

    def ball(pos, rad):
        dn = k.N.new("ShaderNodeVectorMath")
        dn.operation = "DISTANCE"
        k.L.new(ge, dn.inputs[0])
        dn.inputs[1].default_value = pos
        x = k.math("DIVIDE", dn.outputs["Value"], rad)
        v = k.N.new("ShaderNodeValue")
        F_.append(v.outputs[0])
        return k.math("MULTIPLY", k.math("POWER", 2.71828, k.math("MULTIPLY", k.math("MULTIPLY", x, x), -1.)), v.outputs[0])
    top = HIT + X_TOP
    lit = k.math("ADD", k.math("ADD", ball(tuple(top + [0, 0, 180]), 480.), ball(tuple(top + [0, 200, 260]), 1350.)), ball((-1500., 3300., 1500.), 1100.))
    fl = k.N.new("ShaderNodeValue")                                                                                 # 整片雲底被閃電主體照到
    F_.append(fl.outputs[0])
    dist = k.N.new("ShaderNodeCameraData").outputs["View Distance"]
    tone = k.rng(k.math("SUBTRACT", k.math("MULTIPLY", q, .8), k.math("MULTIPLY", rel, .9)), -.25, .75)
    base = k.mix(tone, (.100, .120, .150), (.007, .010, .016))                                                       # 垂下來的團塊接到地面反光較亮，縫裡深
    glow = k.mix(k.rng(k.math("ADD", rel, k.math("MULTIPLY", q, .5)), -.42, .85), (.018, .022, .060), (.92, .93, 1.))
    em, tr, mx, em2, ad = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader"), k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeAddShader")
    k.put(em.inputs[0], k.mix(k.rng(dist, 2600, 8200, 0, .96), base, FOG))
    k.put(em2.inputs[0], glow)
    k.put(em2.inputs[1], k.math("ADD", lit, k.math("MULTIPLY", fl.outputs[0], k.rng(dist, 1500, 7000, .20, .03))))
    k.L.new(em.outputs[0], ad.inputs[0])
    k.L.new(em2.outputs[0], ad.inputs[1])
    k.L.new(al, mx.inputs[0])
    k.L.new(tr.outputs[0], mx.inputs[1])
    k.L.new(ad.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    o = G.obj("storm", np.concatenate(V), np.concatenate(F).tolist(), k.m, False)
    P.attr(o, "h", np.concatenate(H))
    o.location = (0, 9000, 0)                                                                                        # 雲最先畫，閃電疊在前面
    o.visible_shadow = False
    return mv.inputs[1], F_


X_TOP = np.array([0., 0., 1250.])                               # 建好 Bolt 後改成真的雲端位置


def land(x, y):
    """地形高度：路面平、兩旁緩緩起伏。"""
    r = nss(np.abs(np.asarray(x) - 2.2), 7, 60) * nss(np.asarray(y), 30, 200)
    return r * (5.5 * np.sin(np.asarray(x) * .011 + .8) * np.cos(np.asarray(y) * .0075) + 3.) - .10 * nss(np.abs(np.asarray(x) - 2.2), 4.3, 6.5)


def scene():
    import craft_trebuchet as T_
    import craft_titan as T2
    sc = bpy.context.scene
    a = KEEP["a"]
    w = bpy.data.worlds.new("dusk")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    sp, rp = N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeValToRGB")
    L.new(N.new("ShaderNodeTexCoord").outputs["Generated"], sp.inputs[0])
    L.new(sp.outputs[2], rp.inputs[0])
    L.new(rp.outputs[0], bg.inputs[0])
    cr = rp.color_ramp
    cols = [(0., (.095, .110, .118)), (.045, (.150, .150, .130)), (.13, (.060, .078, .100)), (.4, (.030, .040, .058)), (1., (.020, .027, .040))]
    cr.elements[0].position, cr.elements[0].color = 0., (*cols[0][1], 1)
    cr.elements[1].position, cr.elements[1].color = 1., (*cols[-1][1], 1)
    for q, c in cols[1:-1]:
        cr.elements.new(q).color = (*c, 1)
    bg.inputs[1].default_value = 1.
    # 光：閃電（方向光，從通道中段照過來）、雲底反光（無影）、天光
    def sun(d, col, e, ang, sh):
        l_ = bpy.data.lights.new("sun", "SUN")
        l_.energy, l_.color, l_.angle, l_.use_shadow = e, col, ang, sh
        o = bpy.data.objects.new("sun", l_)
        sc.collection.objects.link(o)
        o.rotation_euler = V3(d).to_track_quat("Z", "Y").to_euler()
        return l_
    key, top = sun((HIT[0], HIT[1], 560), (.80, .85, 1.), 0., .05, True), sun((.1, .25, 1), (.70, .78, 1.), .10, .6, False)
    back = sun((.35, -.8, .5), (.62, .72, .95), .20, .5, False)
    key.specular_factor = .05
    side_ = sun((.80, .55, .42), (.74, .81, 1.), 0., .10, True)                                                    # 雲底被照亮後，從右前上方掃過車側和車頂邊
    side_.specular_factor = .15
    # 地
    k = G.Nodes("lt_field")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    n1, n2, n3 = k.noise(oc, .02, 5), k.noise(oc, .9, 7, .65), k.noise(oc, 14, 5, .7)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(n2, .3, .7), k.mix(k.rng(n1, .4, .6), (.050, .066, .026), (.085, .078, .034)), (.036, .040, .020)))
    k.b.inputs["Roughness"].default_value = .8
    k.put(k.b.inputs["Normal"], k.bump(n3, .6, .03, k.bump(n2, .7, .10)))
    P.fogged(k, FOG, .00055)
    n = 200
    g = np.linspace(-1, 1, n + 1)
    gx, gy = 2.2 + np.sign(g) * (np.abs(g) * 22 + np.abs(g) ** 4 * 4500), -20 + 7000 * ((g + 1) / 2) ** 3.2
    XX, YY = np.meshgrid(gx, gy, indexing="ij")
    G.obj("field", np.stack([XX, YY, land(XX, YY) - .03], -1).reshape(-1, 3), [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)], k.m)
    # 路：濕柏油，骨料、裂縫、水窪、白線
    k = G.Nodes("lt_road")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    xy = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(oc, xy.inputs[0])
    vo = k.N.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 75
    k.L.new(oc, vo.inputs["Vector"])
    near = k.rng(k.N.new("ShaderNodeCameraData").outputs["View Distance"], 7, 26, 1, .08)
    wet, pud = puddle(k, oc)
    asp = k.mix(k.rng(vo.outputs["Distance"], .1, .6), (.026, .026, .028), (.008, .009, .010))
    dash = k.math("MULTIPLY", k.math("LESS_THAN", k.math("ABSOLUTE", k.math("SUBTRACT", xy.outputs[0], 2.2)), .06), k.math("LESS_THAN", k.math("FRACT", k.math("DIVIDE", xy.outputs[1], 6.)), .5))
    side = k.math("LESS_THAN", k.math("ABSOLUTE", k.math("SUBTRACT", k.math("ABSOLUTE", k.math("SUBTRACT", xy.outputs[0], 2.2)), 3.15)), .055)
    line = k.math("MULTIPLY", k.math("MAXIMUM", dash, side), k.rng(k.noise(oc, 9, 6, .7), .36, .52, .25, 1))
    k.put(k.b.inputs["Base Color"], k.mix(line, k.mix(pud, asp, (.010, .011, .013)), (.50, .50, .47)))
    k.put(k.b.inputs["Roughness"], k.math("SUBTRACT", .50, k.math("MULTIPLY", pud, .44)))
    k.b.inputs["Specular IOR Level"].default_value = .6
    wetsky = k.N.new("ShaderNodeValue")                                                                             # 透明的雲不會進反射：水面自己補上天空的亮度
    lwn = k.N.new("ShaderNodeFresnel")
    lwn.inputs[0].default_value = 1.33
    k.b.inputs["Emission Color"].default_value = (.62, .70, .92, 1)
    k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", k.math("MULTIPLY", wetsky.outputs[0], lwn.outputs[0]), k.math("ADD", k.math("MULTIPLY", pud, .55), .16)))
    dry = k.math("SUBTRACT", 1., k.math("MULTIPLY", pud, .94))
    k.put(k.b.inputs["Normal"], k.bump(k.math("MULTIPLY", k.math("MULTIPLY", vo.outputs["Distance"], dry), near), .75, .012, k.bump(k.math("MULTIPLY", wet, dry), .3, .03)))
    P.fogged(k, FOG, .00055)
    ry = np.r_[np.linspace(-14, 40, 60), np.geomspace(42, 2600, 50)]
    rx = np.linspace(-1.35, 5.75, 15)
    XX, YY = np.meshgrid(rx, ry, indexing="ij")
    G.obj("road", np.stack([XX, YY, .012 + .035 * (1 - ((XX - 2.2) / 3.55) ** 2)], -1).reshape(-1, 3), [(i * len(ry) + j, (i + 1) * len(ry) + j, (i + 1) * len(ry) + j + 1, i * len(ry) + j + 1) for i in range(14) for j in range(len(ry) - 1)], k.m)
    # 碎石路肩
    kv = C.paint("gravel", (.105, .098, .088), .55, scale=4, grime=.5, micro=.6)
    r = np.random.default_rng(12)
    Vg, Fg = [], []
    base = np.array([(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0), (0, 0, .8), (0, 0, -.5)])
    fc = np.array([(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (1, 0, 5), (2, 1, 5), (3, 2, 5), (0, 3, 5)])
    n = 15000
    c = np.stack([np.where(r.random(n) < .82, r.normal(-2.5, .95, n), r.normal(6.1, .35, n)), r.uniform(-9, 24, n), np.full(n, -.005)], 1)
    s = r.lognormal(-4.1, .42, n)
    Vg = (c[:, None] + base[None] * r.uniform(.6, 1.3, (n, 6, 1)) * s[:, None, None]).reshape(-1, 3)
    G.obj("gravel", Vg, (fc[None] + np.arange(n)[:, None, None] * 6).reshape(-1, 3).tolist(), kv, False)
    # 草
    gm = G.Nodes("lt_grass")
    q = gm.attr("g")
    gm.put(gm.b.inputs["Base Color"], gm.mix(q, gm.mix(gm.attr("tone"), (.030, .045, .012), (.055, .070, .020)), gm.mix(gm.attr("tone"), (.085, .125, .034), (.21, .195, .080))))
    gm.b.inputs["Roughness"].default_value, gm.b.inputs["Specular IOR Level"].default_value = .38, .4
    P.fogged(gm, FOG, .00055)
    G_ = []
    for cnt, bx, sd, h in ((90000, (-16, -3.7, -8, 34), 2, (.12, .50)), (60000, (6.4, 22, -8, 34), 4, (.12, .50)), (90000, (-60, -3.9, 30, 130), 6, (.35, .9)), (90000, (6.6, 70, 30, 130), 7, (.35, .9))):
        gg = G.grass(cnt, bx, sd, h)
        gg.data.materials.clear()
        gg.data.materials.append(gm.m)
        V, _ = C.arrays(gg)
        V = V.reshape(-1, 5, 3)
        V[:, :, 2] += land(V[:, 0, 0], V[:, 0, 1])[:, None] - .03
        P.setv(gg, V)
        G_.append((gg, V.copy()) if h[1] < .6 else None)
    G_ = [x for x in G_ if x]
    # 樹線
    T_.HAZE = FOG
    kinds = [T_.tree_mesh(1, (.050, .070, .022)), T_.tree_mesh(2, (.065, .070, .026)), T_.tree_mesh(3, (.038, .055, .020))]
    r = np.random.default_rng(21)
    for lv, _ in kinds:                                                                                            # 樹冠挖洞：整團拿掉三成、剩下再稀疏一半，光才透得過
        V, _n = C.arrays(lv)
        V = V.reshape(-1, 1150, 4, 3)
        kill = (r.random((len(V), 1)) < .28) | (r.random((len(V), 1150)) < .45)
        V[kill] = (0, 0, 3)
        V[..., 2] += .5 * np.sin(np.arange(len(V)))[:, None, None]
        P.setv(lv, V)
    spots = [(x, y) for x, y in zip(r.uniform(-420, 520, 150), r.uniform(150, 900, 150)) if abs(x - 2.2 - .02 * y) > 14 + .02 * y and not (20 < x < 75 and y < 260)] + [(-17, 46), (-24, 62), (31, 60), (-15, 88), (39, 120), (-21, 128)] + [(x + r.normal(0, 4), 1180 + r.normal(0, 40)) for x in range(-900, 1200, 17)]
    for i, (x, y) in enumerate(spots):
        s, an = r.uniform(.75, 1.35), r.uniform(0, TAU)
        for src in kinds[i % 3]:
            d = src.copy()
            sc.collection.objects.link(d)
            d.location, d.scale, d.rotation_euler = (x, y, float(land(x, y)) - .1), (s, s, s * r.uniform(.85, 1.15)), (0, 0, an)
    for kd in kinds:
        for o in kd:
            o.location = (0, -600, -60)
    # 電線桿：桿、橫擔、礙子、下垂的線
    wood, por, wire = C.paint("pole", (.085, .066, .050), .7, scale=3, grime=.4, micro=.7), G.flat("ins", (.42, .44, .45), .2, coat=.5), G.flat("wire", (.012, .012, .013), .5)
    px, wires = 8.6, []
    ys = [16 + 42 * i for i in range(14)]
    for i, y in enumerate(ys):
        z0 = float(land(px, y))
        B.tube("pole", [(px, y, z0 - .3), (px + .02 * (i % 3), y, z0 + 8.6)], [.15, .10], wood, None, 14)
        for z, l_ in ((8.15, 2.3), (7.35, 1.7)):
            block((px, y - .13, z0 + z), (l_, .10, .12), [wood], None, .01)
            for sx in (-.46, -.16, .46) if z > 8 else (-.44, .44):
                B.tube("ins", [(px + sx * l_, y - .13, z0 + z + .05), (px + sx * l_, y - .13, z0 + z + .12), (px + sx * l_, y - .13, z0 + z + .17), (px + sx * l_, y - .13, z0 + z + .24)], [.022, .055, .035, .045], por, None, 12)
        if i in (0, 3):
            B.tube("trafo", [(px + .36, y, z0 + 6.0), (px + .36, y, z0 + 6.05), (px + .36, y, z0 + 6.85), (px + .36, y, z0 + 6.9)], [.20, .24, .24, .16], por, None, 24)
        if i:
            z1 = float(land(px, ys[i - 1]))
            for z, l_ in ((8.15, 2.3), (7.35, 1.7)):
                for sx in (-.46, -.16, .46) if z > 8 else (-.44, .44):
                    o_ = B.tube("wire", [(px + sx * l_, ys[i - 1] + 42 * u - .13, z1 + (z0 - z1) * u + z + .25 - 3.2 * u * (1 - u)) for u in np.linspace(0, 1, 15)], .012 + .0002 * y, wire, None, 5)
                    o_ = o_ or sc.collection.objects[-1]
                    V, _n = C.arrays(o_)
                    wires.append((o_, (V, np.sin(np.pi * np.clip((V[:, 1] - ys[i - 1]) / 42, 0, 1)))))
    # 農舍：亮著的窗
    e = P.empty("farm", None, (46, 205, float(land(46, 205)) - .1))
    e.rotation_euler = (0, 0, .5)
    wall, roof = C.paint("farm_w", (.22, .20, .18), .7, scale=.8), C.paint("farm_r", (.050, .042, .042), .6, scale=1.2)
    winm, _ = glow_mat("farm_win", (1., .62, .24), 5.)
    block((0, 0, 2.7), (13, 7.6, 5.4), [wall], e, .05)
    o = G.obj("roof", [(-7, -4.4, 5.2), (7, -4.4, 5.2), (7, 4.4, 5.2), (-7, 4.4, 5.2), (-7, 0, 9.), (7, 0, 9.)], [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)], roof, False)
    o.parent = e
    block((4.6, .6, 9.2), (1.0, .8, 2.2), [wall], e, .03)
    for x in (-4.8, -1.8, 1.8, 4.8):
        for z in (1.8, 4.1):
            if (x, z) not in ((-1.8, 4.1), (4.8, 1.8)):
                block((x, -3.83, z), (1.0, .06, 1.35), [winm], e, .01)
                block((x, -3.88, z), (.06, .05, 1.35), [wall], e, .005)
                block((x, -3.88, z), (1.0, .05, .06), [wall], e, .005)
    # 遠處的雨幕
    k = G.Nodes("shaft")
    uv = k.attr("duv", "Vector")
    s_ = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(uv, s_.inputs[0])
    nz = k.noise(uv, 1., 5, .6, (11., .012, 1))
    ed = k.math("MULTIPLY", k.rng(k.math("ABSOLUTE", s_.outputs[0]), 1., .35), k.math("MULTIPLY", k.rng(s_.outputs[1], 1., .72), k.rng(s_.outputs[1], 0., .22, .35, 1.)))
    em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    em.inputs[0].default_value = (.060, .076, .098, 1)
    k.L.new(k.math("MULTIPLY", k.math("MULTIPLY", ed, k.rng(nz, .22, .78, .74, 1)), .50), mx.inputs[0])
    k.L.new(tr.outputs[0], mx.inputs[1])
    k.L.new(em.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"
    shaft = em.inputs
    for i, (x, y, wd) in enumerate(((-1500, 2600, 620), (-560, 3300, 520), (1500, 2500, 800), (620, 3600, 520), (-2700, 3000, 700), (2700, 3300, 700))):
        o = G.obj("shaft", [(x - wd, 0, -20), (x + wd, 0, -20), (x + wd + 260, 0, 1230), (x - wd + 260, 0, 1230)], [(0, 1, 2, 3)], k.m, False)
        P.attr(o, "duv", [(-1, 0, i * 3.), (1, 0, i * 3.), (1, 1, i * 3.), (-1, 1, i * 3.)], "FLOAT_VECTOR")
        o.location = (0, y, 0)
        o.visible_shadow = False
    off, lit = storm()
    rain, spl = Rain(), Splash()
    # 落點的光球、雲口的光
    disc = []
    import craft_saturn as V_
    rs = np.random.default_rng(8)
    ns = 620
    sb, sv, sx, sz, sy, sg = T0 + 1.0 * rs.random(ns) ** 2.2, rs.uniform(.05, 1, ns), np.where(rs.random(ns) < .5, -1., 1.), rs.random(ns), rs.normal(0, 1, ns), np.clip(rs.lognormal(0, .45, ns), .4, 2.4)
    steam = V_.Billow(ns, (-.10, .15, 1.), 8, ((.05, .06, .09), (.78, .84, 1.)), planes=(HIT[1] - 60., HIT[1] - 62.))

    def mist(t):
        """落點炸開的水霧：貼地往兩旁衝、上緣被雨斜著拉走，離落點越遠越暗。"""
        g = np.maximum(t - sb, 0.)
        e = 1 - np.exp(-g / .38)
        R = (14 + 170 * sv) * e + 5 * g
        s_ = sg * (7 + 24 * e * (1.1 - .6 * sv) + 3 * g)
        z = s_ * .4 + sz ** 1.6 * (75 * (1 - sv) + 10) * e * (1 + .25 * g)
        p = np.stack([HIT[0] + sx * R + .28 * z, HIT[1] - 70 + 14 * sy, z], 1)
        a_ = .9 * nss(g, 0, .12) * (1 - nss(g, 1.0, 3.6)) * (1 - .55 * sv) * (t > sb)
        dd = 1 - np.exp(-np.hypot(R, z * 1.2) / 110.)
        return dict(p=p, s=s_, a=a_, h=0 * g, d=dd)
    for pos, rad, p_ in ((HIT + [0, -60, 14], 230., 1.9), (a.bolt.main[0] + [0, -30, -20], 420., .55)):
        m = 40
        an = np.arange(m) * TAU / m
        V = [(0, 0, 0)] + [(math.cos(x) * q, math.sin(x) * q, 0) for q in (.2, .45, .7, 1.) for x in an]
        F = [(0, 1 + i, 1 + (i + 1) % m) for i in range(m)] + [(1 + j * m + i, 1 + j * m + (i + 1) % m, 1 + (j + 1) * m + (i + 1) % m, 1 + (j + 1) * m + i) for j in range(3) for i in range(m)]
        o = G.obj("flare", V, F, add_mat("flare", (.36, .42, 1.), (.85, .88, 1.), p_, 5.))
        P.attr(o, "u", [0.] + [q for q in (.2, .45, .7, 1.) for _ in an])
        o.data.attributes.new("i", "FLOAT", "POINT")
        o.location, o.scale, o.visible_shadow = V3(pos), (rad,) * 3, False
        disc.append(o)

    def step(t):
        cam = np.array(sc.camera.location)
        f, s, h = flash(t), clock(t), sheet(t)
        key.energy, top.energy, back.energy = 11. * f, .10 + .42 * f + .25 * h, .20 + .20 * f
        side_.energy = 6.0 * f
        for o_, e_ in a.van.cargo:
            o_.energy = e_ * (1 - .6 * min(1., f))
        wetsky.outputs[0].default_value = .020 + .19 * f + .08 * h
        off.default_value = (-6. * s, -9. * s, 0)
        lead = float(nss(t, TL - .5, TL + .3)) * (t < T0 + .1) * .22
        lit[0].default_value, lit[1].default_value, lit[2].default_value, lit[3].default_value = 2.7 * f + lead, .62 * f + .02, 1.5 * h, .10 * f
        shaft[1].default_value = 1 + 2.3 * f + .4 * h
        steam.gain.default_value = .24 + 9. * f
        steam.update(t, mist(t), 1e9)
        for i, (o, V0) in enumerate(wires):                                                                        # 電線：風裡慢晃，雷聲到了抖一陣
            u_ = V0[1]
            V = V0[0].copy()
            V[:, 0] += u_ * (.10 * math.sin(s * 1.7 + i * .6) + .42 * boom(t) * math.sin(t * 15 + i))
            V[:, 2] += u_ * .55 * boom(t) * math.sin(t * 13 + i * 1.3)
            P.setv(o, V)
        rain.update(t, cam, np.array(a.van.g.location))
        spl.update(t)
        for o, v in zip(disc, (1.2 * f, .8 * f + .5 * lead)):
            o.rotation_euler = sc.camera.rotation_euler
            o.data.attributes["i"].data.foreach_set("value", np.full(len(o.data.vertices), v, "f"))
            o.data.update()
        for i, (gg, V0) in enumerate(G_):                                                                         # 草被陣風壓過去
            b = .10 + .16 * np.sin(V0[:, 0, 1] * .45 - s * 3.1 + V0[:, 0, 0] * .3) + .07 * np.sin(V0[:, 0, 1] * 1.7 + s * 6.3) + 1.5 * boom(t)
            V = V0.copy()
            V[:, 2:4, 0] += (.35 * b * .4)[:, None]
            V[:, 4, 0] += .4 * b
            P.setv(gg, V)
    return step


KEEP = {}


def make():
    a = KEEP["a"] = Lightning()
    X_TOP[:] = a.bolt.main[0] - HIT
    return a


def wide(t):
    """先看全景，時間慢下來時仰起去看先導；打完推近車尾，讀得出箱子上的字。"""
    u, d = ss(t, .4, 2.2), ss(t, 5.1, 7.7)
    p = (1.35 - .15 * u - 2.95 * d, -8.6 - .5 * u + 5.5 * d, 1.55 + .05 * u + .10 * d)
    k = .010 * math.exp(-max(0., t - T0) * 5) * (t > T0) * math.sin((t - T0) * 34) + .022 * boom(t) * math.sin((t - THUNDER) * 29)
    g = (p[0] - .02 - 1.2 * d, p[1] + 10, p[2] + 2.05 + .95 * u - 3.35 * d + 10 * k)
    return p, g, 22 + 5 * d


VIEW = [(T0 + .17, ((1.2, -9.1, 1.6), (1.1, .9, 4.6), 22)), (3.2, ((1.2, -9.1, 1.6), (1.1, .9, 4.6), 22)), (T0 + .20, ((-1.7, -3.5, 1.65), (-2.8, .3, 1.38), 32)), (T0 + .07, ((1.2, -9.1, 1.6), (330, 1300, 560), 34))]


def demo(out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T = time.time()
    a = make()
    print("TRIS build %.1fs" % (time.time() - T))
    if "check" in mode:
        a.check()
    if not any(m in mode for m in ("still", "motion", "long")):
        return
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera, cam.data.clip_start, cam.data.clip_end = cam, .1, a.clip
    step = scene()
    print("TRIS scene %.1fs" % (time.time() - T))
    sc.render.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    try:
        ev.shadow_pool_size = '1024'
    except TypeError as e_:
        print('no pool', e_)
    ev.use_raytracing, ev.shadow_ray_count, ev.shadow_step_count = True, 2, 8
    sc.view_settings.view_transform = "AgX"
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            sc.view_settings.look = lk
            break
        except TypeError:
            pass
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def shot(t, v, name, pc, sa):
        p, tg, lens = v
        cam.location, cam.data.lens = V3(p), lens
        cam.rotation_euler = (V3(tg) - cam.location).to_track_quat("-Z", "Y").to_euler()
        a.update(t)
        step(t)
        sc.render.resolution_percentage, ev.taa_render_samples = pc, sa
        sc.render.filepath = os.path.join(out, name)
        q = time.time()
        bpy.ops.render.render(write_still=True)
        print("TRIS %s %.1fs" % (name, time.time() - q))
    for m in mode.split("+"):
        if m.startswith("still"):
            for i, (t, v) in enumerate(VIEW):
                if len(m) == 5 or str(i) in m[5:]:
                    shot(t, v, f"s{i}.png", 100, 32)
        if m == "motion":                                           # 先導到第二次回擊：九格
            for i, t in enumerate((1.7, 2.4, 3.1, 3.75, T0 + .05, T0 + .12, T0 + .40, T0 + .64, T0 + 1.0)):
                shot(t, wide(t), f"m{i}.png", 50, 16)
        if m == "long":                                             # 全段 8 秒：九格
            for i in range(9):
                shot(.35 + i * .87, wide(.35 + i * .87), f"l{i}.png", 50, 16)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    demo(os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
