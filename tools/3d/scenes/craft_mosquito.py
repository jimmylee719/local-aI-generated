"""飛行中的蚊子，微距（長片「能量」第 1 位）。單位＝公釐，+Y 是頭的方向，原點在胸部中心。
    import craft_mosquito as Q; a = Q.Mosquito(parent=None); a.update(t)
試片：blender -b --factory-startup -noaudio -P craft_mosquito.py -- Mosquito 輸出資料夾 [build|still|still02|motion] [寬]
做法（2026-12-30）：
- 複眼用真的小球六角排列（教學 Art Invader「Create Stunning Models Like Japparii」：眼睛是上萬顆小球，不是凹凸貼圖），微距用長焦。
- 體表是鱗片 `scales()`：每片一個小葉片，往後倒、互相蓋住，黑白花紋由鱗片顏色決定（埃及斑蚊：胸背的七弦琴紋、腳上白環）。
- 翅脈先畫在 (翼展 u, 弦 c) 座標再映到翅面，拍動時膜、脈、緣毛用同一個函數變形，永遠貼在一起。
- 拍翅照 Bomphrey 等 2017 Nature：振幅只有 39 度、兩端快速翻轉；畫面放慢約 200 倍。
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
import craft_people as P_  # noqa: E402
import craft_sea as S  # noqa: E402

TAU = C.TAU
BEAT = 3.0                                              # 畫面上一秒拍幾下（真實約 600，標示 SLOWED DOWN）
unit = lambda v: v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)  # noqa: E731


frames, tubev, quads, leaves, leaf_faces, scatter = C.frames, C.tubev, C.quads, C.leaves, C.leaf_faces, C.scatter


# ---------------------------------------------------------------- 材質
def chitin(name, col, deep, rough=.30, coat=.35, sss=.10, bump=.35, fine=26.):
    k = S.Nodes(name)
    p = k.rest()
    k.put(k.b.inputs["Base Color"], k.mix(k.ramp(k.noise(p, 3.1, 6, .6), .32, .68), col, deep))
    k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, 11, 4), .3, .7, rough - .08, rough + .16))
    k.b.inputs["Coat Weight"].default_value, k.b.inputs["Coat Roughness"].default_value = coat, .18
    k.b.inputs["Subsurface Weight"].default_value, k.b.inputs["Subsurface Scale"].default_value = sss, .2
    k.b.inputs["Subsurface Radius"].default_value = (1., .35, .12)
    k.put(k.b.inputs["Normal"], k.bump(k.noise(p, fine, 4, .6), bump, .02))
    return k.m


def scale_mat():
    """鱗片：顏色看屬性 pale（0 黑、1 白、.5 金褐）；黑鱗側看帶一點藍紫的光。"""
    k = S.Nodes("mq_scale")

    def at(n):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = n
        return a.outputs["Fac"]
    pale, tone = at("pale"), at("tone")
    lw = k.N.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = .35
    dark = k.mix(tone, (.012, .010, .011), (.050, .036, .026))
    dark = k.mix(k.math("MULTIPLY", lw.outputs["Facing"], .55), dark, (.050, .060, .125))
    gold = k.mix(tone, (.17, .095, .040), (.34, .21, .095))
    white = k.mix(tone, (.62, .62, .60), (.90, .89, .85))
    k.put(k.b.inputs["Base Color"], k.mix(k.ramp(pale, .55, .85), k.mix(k.ramp(pale, .15, .45), dark, gold), white))
    k.put(k.b.inputs["Roughness"], k.math("ADD", k.math("MULTIPLY", tone, .22), .30))
    k.b.inputs["Specular IOR Level"].default_value, k.b.inputs["Sheen Weight"].default_value = .7, .12
    return k.m


def eye_mat():
    k = S.Nodes("mq_eye")
    lw = k.N.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = .45
    p = k.rest()
    band = k.math("ADD", k.math("MULTIPLY", lw.outputs["Facing"], 1.2), k.math("MULTIPLY", k.noise(p, 2.2, 2), .5))
    c = k.mix(k.ramp(band, .25, .70), (.012, .030, .026), (.035, .16, .105))
    c = k.mix(k.ramp(band, .72, 1.15), c, (.17, .055, .11))
    a = k.N.new("ShaderNodeAttribute")
    a.attribute_name = "tone"
    c = k.mix(k.math("MULTIPLY", a.outputs["Fac"], .82), c, (.006, .016, .013))
    # 假瞳孔：小眼的軸正對鏡頭的那一塊會發黑，鏡頭怎麼走它都跟著
    ax, ge, vt, dt = k.N.new("ShaderNodeAttribute"), k.N.new("ShaderNodeNewGeometry"), k.N.new("ShaderNodeVectorTransform"), k.N.new("ShaderNodeVectorMath")
    ax.attribute_name, vt.vector_type, vt.convert_from, vt.convert_to, dt.operation = "axis", "NORMAL", "OBJECT", "WORLD", "DOT_PRODUCT"
    k.L.new(ax.outputs["Vector"], vt.inputs[0])
    k.L.new(vt.outputs[0], dt.inputs[0])
    k.L.new(ge.outputs["Incoming"], dt.inputs[1])
    c = k.mix(k.math("MULTIPLY", k.ramp(dt.outputs["Value"], .955, .992), .85), c, (.002, .004, .004))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value, k.b.inputs["Coat Weight"].default_value, k.b.inputs["Coat Roughness"].default_value = .34, .35, .16
    k.b.inputs["Metallic"].default_value = .25
    return k.m


def wing_mat():
    """翅膜：正看幾乎透明、斜看反光，薄膜干涉的彩色帶跟著角度和厚度走。"""
    k = S.Nodes("mq_wing")
    lw = k.N.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = .5
    p = k.rest()
    ph = k.math("ADD", k.math("MULTIPLY", lw.outputs["Facing"], 1.5), k.math("ADD", k.math("MULTIPLY", k.noise(p, .9, 3), 1.5), 0.))
    r = k.N.new("ShaderNodeValToRGB")
    e = r.color_ramp.elements
    e[0].position, e[0].color, e[1].position, e[1].color = 0., (.55, .50, .42, 1), 1., (.62, .55, .40, 1)
    for x, c in ((.25, (.75, .55, .30, 1)), (.42, (.72, .28, .50, 1)), (.58, (.25, .42, .85, 1)), (.75, (.25, .72, .55, 1))):
        q = e.new(x)
        q.color = c
    k.L.new(k.math("FRACT", ph), r.inputs["Fac"])
    k.put(k.b.inputs["Base Color"], r.outputs["Color"])
    k.put(k.b.inputs["Alpha"], k.ramp(lw.outputs["Facing"], .0, .95, .10, .62))
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .16, .9
    k.put(k.b.inputs["Normal"], k.bump(k.noise(p, 9, 3), .35, .02))
    k.m.surface_render_method = "BLENDED"
    k.m.use_transparency_overlap = False
    return k.m


class Mosquito:
    near, clip = .1, 400
    tstill, t0, dt = 2.07, 2.0, float(os.environ.get("MQ_DT", 1 / BEAT / 9))
    speed = 0

    def __init__(self, parent=None):
        self.rng = np.random.default_rng(4)
        r = self.root = P_.empty("mosquito", parent)
        self.body = P_.empty("mq_body", r)
        self.M = dict(shell=chitin("mq_shell", (.085, .040, .020), (.022, .012, .009)), soft=chitin("mq_soft", (.30, .155, .065), (.14, .062, .026), .42, .12, .30),
                      leg=chitin("mq_leg", (.10, .050, .024), (.030, .016, .010), .36, .2, 0.), scale=scale_mat(), eye=eye_mat(), wing=wing_mat(),
                      vein=chitin("mq_vein", (.115, .056, .024), (.050, .024, .012), .35, .2, 0.), hair=G.flat("mq_hair", (.045, .026, .015), .42),
                      cup=chitin("mq_cup", (.075, .034, .016), (.030, .014, .008), .5, .1, 0., .5), tan=chitin("mq_tan", (.42, .25, .12), (.24, .12, .05), .38, .25, .35))
        self._thorax()
        self._head()
        self._abdomen()
        self._legs()
        self._wings()
        self._halteres()

    # ------------------------------------------------ 共用
    def _put(self, name, V, F, mat, parent, **at):
        o = S.mesh(name, np.asarray(V).reshape(-1, 3), F, self.M[mat], parent)
        for n, v in at.items():
            P_.attr(o, n, v)
        return o

    def _coat(self, name, V, F, n, parent, pale, L=(.075, .10), W=(.012, .019), back=(0, -1, 0), lift=(.10, .32), sink=-.004, dens=None, keep=None):
        """在四邊形網格上長一層鱗。pale(點, 法線) → 每片的顏色；keep → 哪些地方不長。"""
        rng = self.rng
        F = np.array([f for f in F if len(f) == 4])
        p, nn, i, w = scatter(V, F, n, rng, dens)
        if keep is not None:
            q = keep(p, nn)
            p, nn = p[q], nn[q]
        m = len(p)
        d = np.tile(np.array(back, float), (m, 1)) + rng.normal(0, .16, (m, 3))
        X = leaves(p + nn * sink, d, nn, rng.uniform(*L, m), rng.uniform(*W, m), rng.uniform(*lift, m))
        return X, np.repeat(pale(p, nn), 7), np.repeat(rng.random(m), 7), p, nn

    def _bristles(self, name, p, d, L, r, parent, bend=.35):
        """粗剛毛：根粗尖細、微彎。"""
        V, F = [], []
        for a, b, l in zip(p, unit(d), L):
            q = np.linspace(0, 1, 6)[:, None]
            c = a + b * q * l + np.array([0, -1., -.25]) * bend * l * q ** 2
            F += quads(6, 4, len(V) * 24, False)
            V.append(tubev(c, r * (1 - .86 * q[:, 0]), 4).reshape(-1, 3))
        return self._put(name, np.concatenate(V), F, "hair", parent)

    # ------------------------------------------------ 胸
    TH = dict(y=[-.80, -.72, -.50, -.15, .20, .48, .64, .70], w=[.10, .28, .43, .50, .47, .34, .18, .06], up=[.06, .26, .50, .64, .60, .40, .19, .05], dn=[.08, .26, .50, .60, .52, .36, .20, .06])

    def _thorax(self):
        T = self.TH
        w, up, dn = (S.curve(T["y"], T[k]) for k in ("w", "up", "dn"))
        ny, seg = 90, 120
        y = -.05 - .75 * np.cos(np.linspace(0, math.pi, ny))
        a = np.linspace(0, TAU, seg, endpoint=False)
        Y, A = np.meshgrid(y, a, indexing="ij")
        X, Z = S.superellipse(A, w(Y), up(Y), dn(Y), 2.25)
        V = np.stack([X, Y, Z], -1)
        N = unit(np.cross(np.gradient(V, axis=0), np.roll(V, -1, 1) - np.roll(V, 1, 1)))
        N *= np.sign(np.sum(N * V, -1).mean())
        # 側板：一塊一塊的硬片，之間是淺溝；背板兩側一條橫溝；後緣是小盾片
        s, side = np.sin(A), np.abs(np.cos(A))
        g = lambda x, c, r: np.exp(-((x - c) / r) ** 2)  # noqa: E731
        rel = -.040 * g(s, .22 + .10 * np.sin(Y * 3), .055) * S.smooth(side, .3, .8)
        for y0, sl in ((-.42, .20), (-.10, -.12), (.20, .16)):
            rel -= .034 * g(Y, y0 + sl * s, .030) * S.smooth(-s, -.20, .05) * S.smooth(side, .15, .6)
        rel -= .030 * g(s, -.36, .05) * S.smooth(side, .4, .8)
        rel += .030 * (np.maximum(0, np.sin(Y * 9 + 1.2)) * S.smooth(-s, -.05, .3) * S.smooth(side, .3, .7))
        rel -= .055 * g(Y, -.545, .028) * S.smooth(s, .25, .6)
        rel -= .012 * (g(X, .0, .02) + g(np.abs(X), .20, .018)) * S.smooth(s, .5, .8) * S.smooth(Y, -.5, -.3)
        V = V + N * rel[..., None]
        F = [q[::-1] for q in quads(ny, seg)]                                              # y 遞增的放樣要反過來，法線才朝外（反了鱗片會長在肚子裡）
        self._put("thorax", V, F, "shell", self.body)
        V = V.reshape(-1, 3)

        def lyre(p, n):                                     # 七弦琴紋：兩條弧線加中間兩條細線
            x, y_ = np.abs(p[:, 0]), p[:, 1]
            top = n[:, 2] > .15
            arc = np.abs(x - (.30 + .07 * np.cos((y_ + .05) * 3.6) - .17 * S.smooth(y_, .22, .52))) < .040
            mid = (np.abs(x - .085) < .017) & (y_ > -.42)
            scut = (y_ < -.56) & top
            patch = (~top) & (np.sin(y_ * 8.5 + 1) * np.sin(p[:, 2] * 9 + .6) > .50)
            tan = .30 * (self.rng.random(len(p)) < .16)
            return np.where((top & (arc | mid)) | scut | patch, 1., tan)
        X, c, t, *_ = self._coat("th", V, F, 15000, self.body, lyre, (.060, .092), (.009, .016), keep=lambda p, n: (n[:, 2] > -.02) | (np.sin(p[:, 1] * 8.5 + 1) * np.sin(p[:, 2] * 9 + .6) > .42))
        self._put("th_scale", X, leaf_faces(len(X)), "scale", self.body, pale=c, tone=t)
        rng = self.rng
        p, n, *_ = scatter(V, np.array([f for f in F if len(f) == 4]), 420, rng)
        q = (n[:, 2] > .1) & ((np.abs(np.abs(p[:, 0]) - .20) < .05) | (np.abs(p[:, 0]) > .36) | (p[:, 1] < -.5))
        self._bristles("th_bristle", p[q], n[q] + [0, -.7, .25], rng.uniform(.16, .34, q.sum()), .0062, self.body)

    # ------------------------------------------------ 頭
    def _head(self):
        h = self.head = P_.empty("mq_head", self.body, (0, .84, .02))
        rng = self.rng
        a, b = np.linspace(.02, math.pi - .02, 60), np.linspace(0, TAU, 80, endpoint=False)
        U, W = np.meshgrid(a, b, indexing="ij")
        R = np.array([.36, .31, .35])
        V = np.stack([np.sin(U) * np.cos(W), -np.cos(U), np.sin(U) * np.sin(W)], -1) * R
        F = [q[::-1] for q in quads(60, 80)]
        self._put("skull", V, F, "shell", h)
        self._put("neck", tubev(np.array([[0, -.62, -.05], [0, -.42, -.03], [0, -.24, 0]]), [.12, .085, .12], 24), quads(3, 24), "soft", h)
        # 複眼：蓋住頭的兩側，前面和頭頂留一條縫；小眼真的一顆一顆
        n = 9400
        i = np.arange(n) + .5
        z = 1 - 2 * i / n
        ph = i * math.pi * (1 + 5 ** .5)
        D = np.stack([z, np.sqrt(1 - z * z) * np.cos(ph), np.sqrt(1 - z * z) * np.sin(ph)], -1)               # 以左右為極：眼睛中央排得最整齊
        gap = .15 + .20 * S.smooth(D[:, 2], .45, .95) + .10 * S.smooth(-D[:, 2], .3, .9)
        keep = (np.abs(D[:, 0]) > gap) & (D[:, 1] > -.52 + .22 * D[:, 2] ** 2)
        D = D[keep]
        ER = R * 1.075
        c, nn = D * ER, unit(D / ER)
        r = .0194
        prof = np.array([[1., -.35], [.97, .15], [.80, .58], [.48, .88], [0., 1.]])
        seg = 8
        e1 = unit(np.cross(nn, [0, .3, 1.]))
        e2 = np.cross(nn, e1)
        an = np.linspace(0, TAU, seg, endpoint=False)
        ring = c[:, None, None] - nn[:, None, None] * r * .55 + r * (prof[None, :4, 0, None, None] * (e1[:, None, None] * np.cos(an)[None, None, :, None] + e2[:, None, None] * np.sin(an)[None, None, :, None]) + nn[:, None, None] * prof[None, :4, 1, None, None])
        tip = c + nn * r * .45
        m = len(c)
        E = np.concatenate([ring.reshape(m, -1, 3), tip[:, None]], 1)
        f0 = quads(4, seg, 0, False) + [(3 * seg + k, 3 * seg + (k + 1) % seg, 4 * seg) for k in range(seg)]
        self.n_eye = m
        tone = np.clip(.5 + .22 * rng.normal(size=m) + .38 * np.sin(D[:, 2] * 7 + 1.5 * np.sin(D[:, 1] * 5)) * np.sin(D[:, 1] * 6 + 1), 0, 1)
        self._put("eyes", E, [tuple(q * (4 * seg + 1) + v for v in f) for q in range(m) for f in f0], "eye", h, tone=np.repeat(tone, 4 * seg + 1), en=0 * np.repeat(tone, 4 * seg + 1))
        self.eyes = bpy.context.scene.collection.objects[-1]
        P_.attr(self.eyes, "axis", np.repeat(nn, 4 * seg + 1, 0), "FLOAT_VECTOR")
        # 頭頂的白鱗和眼縫的一圈白邊
        VV = V.reshape(-1, 3)

        def crown(p, nm):
            return np.where((np.abs(p[:, 0]) < .055) | (np.abs(np.abs(p[:, 0]) - .19) < .03) | (nm[:, 2] < -.2), 1., .06)
        inside = lambda p, nm: ~((np.abs(p[:, 0] / R[0]) > .13 + .20 * S.smooth(p[:, 2] / R[2], .45, .95)) & (p[:, 1] / R[1] > -.50)) & (p[:, 1] < .20)  # noqa: E731
        X, cc, t, *_ = self._coat("hd", VV, F, 9000, h, crown, (.06, .09), (.011, .018), back=(0, -.9, .2), keep=inside)
        self._put("hd_scale", X, leaf_faces(len(X)), "scale", h, pale=cc, tone=t)
        # 唇基、口器（鱗片包著的長鞘、末端兩片唇瓣）、短觸鬚（白尖）
        q = np.linspace(0, 1, 14)
        self._put("clypeus", tubev(np.stack([0 * q, .24 + .22 * q, -.10 - .06 * q], -1), .105 * np.sqrt(np.clip(1 - (q * .98) ** 3, 0, 1)) + .002, 24), quads(14, 24), "shell", h)
        q = np.linspace(0, 1, 90)
        Pp = np.stack([0 * q, .36 + 1.92 * q, -.135 - .26 * q - .16 * q ** 2 - .10 * np.sin(math.pi * q)], -1)
        Rp = .032 - .011 * q + .007 * np.exp(-((q - .945) / .028) ** 2) - .017 * S.smooth(q, .965, 1.)
        TV = tubev(Pp, Rp, 16)
        self._put("probo", TV, quads(90, 16), "leg", h)
        X, cc, t, *_ = self._coat("pb", TV.reshape(-1, 3), quads(90, 16, 0, False), 3400, h, lambda p, n_: np.where(self.rng.random(len(p)) < .05, .35, 0.), (.038, .055), (.006, .009), back=(0, 1, -.25), lift=(.03, .10), keep=lambda p, n_: p[:, 1] < 2.12)
        sc = [(X, cc, t)]
        for s in (-1, 1):
            u = np.linspace(0, 1, 16)
            pl = np.stack([s * (.075 + .055 * u), .33 + .46 * u, -.06 - .10 * u + .05 * np.sin(u * 3)], -1)
            LV = tubev(pl, .030 + .010 * u - .030 * S.smooth(u, .90, 1.), 12)
            self._put("palp", LV, quads(16, 12), "leg", h)
            X, cc, t, *_ = self._coat("pp", LV.reshape(-1, 3), quads(16, 12, 0, False), 480, h, lambda p, n_: np.where(p[:, 1] > .60, 1., 0.), (.045, .06), (.010, .014), back=(0, 1, -.2), lift=(.08, .28))
            sc.append((X, cc, t))
            u = np.linspace(0, 1, 6)                                                       # 唇瓣
            self._put("labella", tubev(np.stack([s * (.006 + .012 * u), 2.24 + .15 * u, -.545 - .07 * u], -1), .0135 * np.sqrt(1 - (u * .99) ** 2) + .0006, 10), quads(6, 10), "leg", h)
        self._put("mouth_scale", np.concatenate([x[0] for x in sc]), leaf_faces(sum(len(x[0]) for x in sc)), "scale", h, pale=np.concatenate([x[1] for x in sc]), tone=np.concatenate([x[2] for x in sc]))
        n_ = 34
        ang = rng.uniform(-1, 1, n_)
        p = np.stack([.30 * np.sin(ang), .10 + .06 * rng.random(n_), .335 * np.cos(ang)], -1)
        self._bristles("hd_bristle", p, p * [1, .2, 1] + [0, .30, 0], rng.uniform(.12, .20, n_), .0036, h, -.2)
        self._antennae(h)

    def _antennae(self, h):
        """觸角：圓球狀的梗節＋13 節鞭節，每節基部一圈細長毛。整支每格彎。"""
        rng, self.ant = self.rng, []
        for s in (-1, 1):
            a = np.linspace(0, TAU, 28, endpoint=False)
            pr = np.array([[.02, -.07], [.075, -.065], [.108, -.02], [.110, .025], [.088, .066], [.066, .058], [.046, .022], [.030, .004]])
            ax = unit(np.array([s * .42, 1., .22]))
            e1 = unit(np.cross(ax, [0, 0, 1.]))
            e2 = np.cross(ax, e1)
            c0 = np.array([s * .098, .272, .060])
            V = c0 + pr[:, None, :1] * (e1 * np.cos(a)[:, None] + e2 * np.sin(a)[:, None]) + pr[:, None, 1:] * ax
            self._put("pedicel", V, quads(8, 28), "cup", h)
            n = 13 * 8 + 1
            q = np.linspace(0, 1, n)
            rad = .0190 - .0085 * q + .0055 * np.exp(-((((q * 13) % 1) - .08) / .10) ** 2)
            hs, hd, hl = [], [], []
            for k in range(13):
                m = 11
                an = np.linspace(0, TAU, m, endpoint=False) + rng.uniform(0, 1)
                hs += [(k + .10) / 13] * m
                hd += [(math.cos(x), math.sin(x)) for x in an]
                hl += list(rng.uniform(.24, .40, m) * (1 - .25 * k / 13))
                m = 8                                                                       # 每節中段再來短毛
                hs += list((k + rng.uniform(.25, .9, m)) / 13)
                an = rng.uniform(0, TAU, m)
                hd += [(math.cos(x), math.sin(x)) for x in an]
                hl += list(rng.uniform(.06, .11, m))
            A = dict(s=s, c0=c0 + ax * .03, ax=ax, q=q, rad=rad, hs=np.array(hs), hd=np.array(hd), hl=np.array(hl), phase=rng.uniform(0, 6))
            V, H = self._antv(A, 0.)
            A["o"] = self._put("flagellum", V, quads(n, 8), "leg", h)
            A["h"] = self._put("ant_hair", H, [f for i in range(len(hs)) for f in quads(5, 3, i * 15, False)], "hair", h)
            self.ant.append(A)

    def _antv(self, A, t):
        q, s, L = A["q"], A["s"], 1.62
        sw = .11 * np.sin(t * 2.9 + A["phase"] - 1.6 * q) + .085 * np.sin(TAU * BEAT * t - 2.6 * q + 1)
        az = s * (.34 + .16 * q + sw * q)
        el = .20 - .46 * q ** 1.3 + .8 * sw * q + .04 * np.sin(t * 1.7 + A["phase"])
        T = np.stack([np.sin(az) * np.cos(el), np.cos(az) * np.cos(el), np.sin(el)], -1)
        P = A["c0"] + np.concatenate([[[0, 0, 0]], np.cumsum((T[1:] + T[:-1]) * .5 * L / (len(q) - 1), 0)])
        V = tubev(P, A["rad"], 8)
        T, N, B = frames(P)
        i = A["hs"] * (len(q) - 1)
        j = np.minimum(i.astype(int), len(q) - 2)
        f = (i - j)[:, None]
        g = lambda X: X[j] * (1 - f) + X[j + 1] * f  # noqa: E731
        p, tt = g(P), unit(g(T))
        o = unit(g(N) * A["hd"][:, :1] + g(B) * A["hd"][:, 1:])
        u = np.linspace(0, 1, 5)[None, :, None]
        l = A["hl"][:, None, None]
        c = p[:, None] + o[:, None] * l * u * (1 - .15 * u) + tt[:, None] * l * (.42 * u + .30 * u ** 2)
        e = np.cross(o, tt)
        rr = .0036 * (1 - .8 * u)
        an = np.array([0, TAU / 3, 2 * TAU / 3])
        H = c[:, :, None] + rr[..., None] * (e[:, None, None] * np.cos(an)[None, None, :, None] + tt[:, None, None] * np.sin(an)[None, None, :, None])
        return V, H

    # ------------------------------------------------ 腹
    def _abdomen(self):
        """八節：每節背板前緣一條白鱗帶，節間是軟膜；側面看得到背板和腹板之間的軟膜。"""
        g = self.abd = P_.empty("mq_abd", self.body, (0, -.70, -.05))
        L, n, seg = 2.95, 260, 96
        q = np.linspace(0, 1, n)
        base = S.curve([0, .05, .16, .45, .75, .93, 1.], [.13, .22, .285, .305, .255, .150, .03])(q)
        k = q * 8
        fr = k % 1
        step = .012 * S.smooth(fr, .0, .10) * (1 - .75 * S.smooth(fr, .90, 1.)) - .006
        a = np.linspace(0, TAU, seg, endpoint=False)
        r = base + step * S.smooth(q, .02, .08) * S.smooth(1 - q, .01, .06)
        X, Z = r[:, None] * np.cos(a) * .98, r[:, None] * np.sin(a) * 1.03
        ple = np.exp(-((np.sin(a) + .12) / .17) ** 2) * (np.abs(np.cos(a)) > .5)            # 側膜往內縮
        X, Z = X * (1 - .10 * ple), Z
        V = np.stack([X, np.repeat(-L * q[:, None], seg, 1), Z], -1).reshape(-1, 3)
        F = quads(n, seg)
        self.ab_q, self.ab_L = np.repeat(q, seg), L
        self.ab = self._put("abdomen", V, F, "shell", g)
        self.ab_V = V

        def bands(p, nm):
            f = (-p[:, 1] / L * 8) % 1
            top = nm[:, 2] > -.10
            side = np.abs(nm[:, 2] + .05) < .30
            seg_ = np.floor(-p[:, 1] / L * 8)
            edge = .22 + .05 * np.sin(seg_ * 2.3 + 1) + .06 * np.sin(np.arctan2(p[:, 2], p[:, 0]) * 5 + seg_) + self.rng.normal(0, .045, len(p))
            return np.where(top & (f < edge), 1., np.where(side & (f < .50), 1., np.where(~top, .92 * (f < .62), .35 * (self.rng.random(len(p)) < .12))))
        X, c, t, p, nn = self._coat("ab", V, F, 26000, g, bands, (.072, .100), (.015, .023), lift=(.035, .11), sink=.005, keep=lambda p, nm: ~((np.abs(nm[:, 2] + .12) < .07) & (self.rng.random(len(p)) < .8)))
        self.ab_S, self.ab_sq = X.reshape(-1, 3), np.repeat(np.clip(-p[:, 1] / L, 0, 1), 7)
        self.abs = self._put("ab_scale", X, leaf_faces(len(X)), "scale", g, pale=c, tone=t)
        rng, m = self.rng, 330
        k = rng.integers(1, 9, m) / 8 - .012
        an = rng.uniform(0, TAU, m)
        rr = np.interp(k, q, r)
        p = np.stack([rr * np.cos(an), -L * k, rr * np.sin(an)], -1)
        o = self._bristles("ab_bristle", p, p * [1, 0, 1] / rr[:, None] + [0, -1.0, 0], rng.uniform(.10, .20, m), .0046, g, .1)
        self.abh, self.abh_V, self.abh_q = o, S_co(o), np.repeat(k, 24)
        for s in (-1, 1):                                                                 # 尾鬚
            u = np.linspace(0, 1, 8)
            o = self._put("cercus", tubev(np.stack([s * (.035 + .02 * u), -L + .05 - .17 * u, .01 - .03 * u], -1), .030 * np.sqrt(1 - (.97 * u) ** 2) + .002, 10), quads(8, 10), "leg", g)
            self.cer = getattr(self, "cer", []) + [(o, S_co(o))]

    def _bend(self, V, q, t):
        """腹部往下彎：前段自然下垂，後段跟著身體的上下慢半拍；同時一節一節地吸氣。"""
        k = -.34 + .085 * np.sin(TAU * BEAT * t - 1.2) + .09 * math.sin(t * 2.2)
        side = .05 * math.sin(t * 1.4 + 1)
        th = k * q * (1 - .35 * q)
        n = 60
        u = np.linspace(0, 1, n)
        T = k * u * (1 - .35 * u)
        Y = np.concatenate([[0], np.cumsum(np.cos((T[1:] + T[:-1]) / 2))]) / (n - 1) * -self.ab_L
        Z = np.concatenate([[0], np.cumsum(np.sin((T[1:] + T[:-1]) / 2))]) / (n - 1) * self.ab_L
        br = 1 + .018 * np.sin(t * 5.2 - 5 * q)
        dy = V[:, 1] + self.ab_L * q                                                       # 離所在斷面的前後距離
        x, z = V[:, 0] * br, V[:, 2] * br
        c, s = np.cos(th), np.sin(th)
        return np.stack([x + side * q ** 2 * 1.2, np.interp(q, u, Y) + dy * c + z * s, np.interp(q, u, Z) - dy * s + z * c], -1)

    # ------------------------------------------------ 腳
    #        基部 (x, y, z)       基節方向          腿節 (方位, 仰角) 脛節          跗節起、訖        長度（腿、脛、跗）
    LEG = {"F": ((.24, .36, -.40), (.45, .35, -.8), (.62, .34), (.30, -.62), (.12, -.95, .35, -.30), (1.70, 1.75, 1.95)),
           "M": ((.30, -.02, -.52), (.6, -.05, -.8), (1.62, .22), (2.02, -.92), (2.30, -1.10, 2.75, -.40), (2.00, 2.10, 2.35)),
           "H": ((.28, -.34, -.46), (.6, -.45, -.7), (2.12, .42), (2.62, -.18), (2.80, .02, 2.98, .95), (2.05, 2.35, 3.05))}

    def _legs(self):
        self.leg = []
        rng = self.rng
        for key, (b, cx, *_r, ln) in self.LEG.items():
            for s in (-1, 1):
                A = dict(k=key, s=s, ph=rng.uniform(0, 6))
                P, kn = self._legp(A, 0.)
                n = len(P)
                seg = 12
                A["n"], A["seg"] = n, seg
                i = np.arange(n)
                nc, nf, nt = kn
                rad = np.empty(n)
                u = i[:nc] / nc
                rad[:nc] = .095 - .035 * u
                u = np.linspace(0, 1, nf)
                rad[nc:nc + nf] = .034 + .030 * np.sin(np.pi * np.clip(u * .92 + .05, 0, 1)) ** .8 * (1 - .45 * u)
                u = np.linspace(0, 1, nt)
                rad[nc + nf:nc + nf + nt] = .034 - .008 * u + .010 * np.exp(-((u - .98) / .05) ** 2)
                rest = n - nc - nf - nt
                u = np.linspace(0, 1, rest)
                joints = np.array([0, .42, .64, .80, .91, 1.])
                rad[-rest:] = .024 - .010 * u + sum(.0065 * np.exp(-((u - j) / .012) ** 2) for j in joints[1:-1])
                rad[-1] = .004
                A["rad"] = rad
                V = tubev(P, rad, seg)
                A["o"] = self._put("leg" + key, V, quads(n, seg), "leg", self.body)
                # 鱗片：存「在第幾點、繞哪個角度」，每格照新的骨幹重放
                m = {"F": 2600, "M": 3000, "H": 3600}[key]
                w = np.concatenate([np.linalg.norm(np.diff(P, axis=0), axis=1), [0]]) * (rad + .006)
                w[:nc] *= .4
                at = rng.choice(n, m, p=w / w.sum()) + rng.random(m)
                A["at"], A["an"] = np.clip(at, 0, n - 1.001), rng.uniform(0, TAU, m)
                A["L"], A["W"], A["lift"] = rng.uniform(.055, .085, m), rng.uniform(.010, .016, m), rng.uniform(.05, .22, m)
                f = (A["at"] - nc) / nf
                tb = (A["at"] - nc - nf) / nt
                ts = np.clip((A["at"] - nc - nf - nt) / rest, 0, 1)
                pale = np.where((f > .94) & (f < 1.03), 1., 0.)                                # 膝蓋白點
                pale = np.where((f > 0) & (f < .55) & (np.sin(A["an"]) < -.1), .9, pale)
                on = A["at"] > nc + nf + nt
                for j0, j1 in zip(joints[:-1], joints[1:]):                                    # 跗節基部白環，後腳最寬
                    pale = np.where(on & (ts >= j0) & (ts < j0 + (j1 - j0) * {"F": .28, "M": .30, "H": .45}[key]), 1., pale)
                pale = np.where(A["at"] < nc, .8, pale)
                pale = np.where((pale == 0) & (rng.random(m) < .06), .33, pale)
                X = self._legs_scales(A, P)
                A["so"] = self._put("lsc" + key, X, leaf_faces(m), "scale", self.body, pale=np.repeat(pale, 7), tone=np.repeat(rng.random(m), 7))
                # 脛節的刺毛
                m = 64
                A["bat"], A["ban"], A["bL"] = nc + nf + rng.random(m) * (nt - 2), rng.uniform(0, TAU, m), rng.uniform(.07, .14, m)
                A["bo"] = self._put("lbr" + key, self._leg_br(A, P), [q for i in range(m) for q in quads(4, 3, i * 12, False)], "hair", self.body)
                A["claw"] = []
                self.leg.append(A)

    def _legp(self, A, t):
        """一條腳的骨幹：根部先動、越末端越慢、擺幅越大（風和翅膀的震動）。"""
        b, cx, fe, ti, (a0, e0, a1, e1), (Lf, Lt, Ls) = self.LEG[A["k"]]
        s, ph = A["s"], A["ph"]
        dr = lambda lag, amp: amp * (math.sin(1.9 * t + ph - lag) + .55 * math.sin(3.1 * t + 2 * ph - 1.6 * lag)) + .85 * amp * math.sin(TAU * BEAT * t - 2.0 * lag + .8 * math.sin(ph))  # noqa: E731
        d = lambda az, el: np.array([math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)])  # noqa: E731
        p0 = np.array(b)
        p1 = p0 + unit(np.array(cx, float)) * .34
        df = d(fe[0] + dr(0, .050), fe[1] + dr(0, .060))
        dt = d(ti[0] + dr(.5, .070), ti[1] + dr(.5, .105))
        p2 = p1 + df * Lf
        nc, nf, nt, ns = 10, 46, 46, 70
        u = np.linspace(0, 1, nc, endpoint=False)[:, None]
        c0 = p0 * (1 - u) + p1 * u
        u = np.linspace(0, 1, nf, endpoint=False)[:, None]
        up = np.array([0, 0, 1.])
        c1 = p1 * (1 - u) + p2 * u + up * .05 * Lf * np.sin(math.pi * u)
        p3 = p2 + dt * Lt
        u = np.linspace(0, 1, nt, endpoint=False)[:, None]
        c2 = p2 * (1 - u) + p3 * u - up * .035 * Lt * np.sin(math.pi * u)
        u = np.linspace(0, 1, ns)
        w = S.smooth(u, 0, 1) * .5 + u * .5
        az = a0 + (a1 - a0) * w + np.array([dr(1.0 + 1.3 * x, .11 * (.3 + x)) for x in u])
        el = e0 + (e1 - e0) * w + np.array([dr(1.0 + 1.3 * x, .19 * (.3 + x)) for x in u])
        T = np.stack([np.sin(az) * np.cos(el), np.cos(az) * np.cos(el), np.sin(el)], -1)
        c3 = p3 + np.concatenate([[[0, 0, 0]], np.cumsum((T[1:] + T[:-1]) / 2 * Ls / (ns - 1), 0)])
        P = np.concatenate([c0, c1, c2, c3])
        for _ in range(3):                                                                 # 關節稍微磨圓
            P[1:-1] = P[1:-1] * .5 + (P[:-2] + P[2:]) * .25
        P[:, 0] *= s
        return P, (nc, nf, nt)

    @staticmethod
    def _along(A, P, at, an):
        T, N, B = frames(P)
        j = at.astype(int)
        f = (at - j)[:, None]
        g = lambda X: X[j] * (1 - f) + X[np.minimum(j + 1, len(P) - 1)] * f  # noqa: E731
        o = unit(g(N) * np.cos(an)[:, None] + g(B) * np.sin(an)[:, None])
        return g(P) + o * g(A["rad"][:, None]) * .92, unit(g(T)), o

    def _legs_scales(self, A, P):
        p, t, o = self._along(A, P, A["at"], A["an"])
        return leaves(p, t, o, A["L"], A["W"], A["lift"])

    def _leg_br(self, A, P):
        p, t, o = self._along(A, P, A["bat"], A["ban"])
        u = np.linspace(0, 1, 4)[None, :, None]
        c = p[:, None] + unit(o * .8 + t * .75)[:, None] * u * A["bL"][:, None, None]
        an = np.array([0, TAU / 3, 2 * TAU / 3])
        e = np.cross(o, t)
        return c[:, :, None] + (.0055 * (1 - .85 * u))[..., None] * (e[:, None, None] * np.cos(an)[None, None, :, None] + o[:, None, None] * np.sin(an)[None, None, :, None])

    # ------------------------------------------------ 翅
    SPAN = 3.05
    VEINS = [  # (u, c) 控制點；c：0＝前緣、1＝後緣。寬度最後一個數
        ([(.0, .10), (.05, .02), (.4, .012), (.8, .012), (.93, .02), (.985, .15)], .0200), ([(.02, .16), (.15, .10), (.4, .075), (.62, .015)], .0115),
        ([(.02, .20), (.18, .16), (.5, .125), (.84, .015)], .0145), ([(.27, .15), (.36, .235), (.5, .235), (.66, .20)], .0115),
        ([(.66, .20), (.76, .135), (.86, .10), (.935, .035)], .0095), ([(.66, .20), (.76, .235), (.88, .245), (.968, .22)], .0095),
        ([(.36, .235), (.42, .33), (.6, .375), (.985, .44)], .0110), ([(.03, .30), (.2, .36), (.42, .455), (.64, .50)], .0125),
        ([(.64, .50), (.76, .515), (.88, .555), (.972, .64)], .0095), ([(.64, .50), (.74, .605), (.85, .74), (.925, .985)], .0095),
        ([(.03, .36), (.2, .47), (.40, .61)], .0120), ([(.40, .61), (.52, .665), (.68, .80), (.80, .985)], .0100), ([(.40, .61), (.47, .75), (.56, .90), (.615, .985)], .0095),
        ([(.05, .48), (.18, .68), (.32, .86), (.42, .985)], .0100), ([(.47, .345), (.48, .475)], .0085), ([(.455, .47), (.45, .635)], .0085), ([(.03, .12), (.035, .50)], .012)]

    def _plan(self, u, c):
        """翅面座標 → 靜止位置（x 沿翼展、y 往前、z 起伏）。"""
        u, c = np.asarray(u, float), np.asarray(c, float)
        le = S.curve([0, .06, .3, .7, .9, .97, 1.], [.045, .10, .16, .16, .08, -.03, -.17])(u)
        te = S.curve([0, .06, .18, .4, .65, .85, .95, 1.], [-.05, -.17, -.43, -.60, -.655, -.56, -.375, -.19])(u)
        z = .020 * np.sin(c * TAU * 3.1 + .4) * np.exp(-1.5 * c) * S.smooth(u, 0, .1) * (1 - .6 * u)
        return np.stack([.10 + self.SPAN * u, le + (te - le) * c, z], -1)

    def _wings(self):
        rng = self.rng
        nu, nc = 120, 44
        u = 1 - (1 - np.linspace(0, 1, nu)) ** 1.25
        U, K = np.meshgrid(u, np.linspace(0, 1, nc), indexing="ij")
        mem = self._plan(U, K).reshape(-1, 3)
        MF = [(i * nc + j, i * nc + j + 1, (i + 1) * nc + j + 1, (i + 1) * nc + j) for i in range(nu - 1) for j in range(nc - 1)]
        VV, VF, SX, SP = [], [], [], []
        o = 0
        curves = []
        for pts, w in self.VEINS:
            n = 48 if len(pts) > 2 else 8
            k = np.linspace(0, len(pts) - 1, n)
            uu, cc = (S.curve(np.arange(len(pts)), [p[i] for p in pts])(k) for i in (0, 1))
            q = self._plan(uu, cc)
            curves.append((q, w))
            VV.append(tubev(q, w * .62 * (1.15 - .45 * uu), 7).reshape(-1, 3))
            VF += quads(n, 7, o)
            o += n * 7
        tail = self._plan(u, np.full(nu, .997))                                             # 後緣的細邊
        VV.append(tubev(tail, np.full(nu, .0045), 5).reshape(-1, 3))
        VF += quads(nu, 5, o)
        for q, w in curves:                                                                 # 脈上的鱗：上下兩面、往翼尖倒
            L = np.linalg.norm(np.diff(q, axis=0), axis=1).sum()
            m = int(L * 150)
            at = rng.random(m) * (len(q) - 1.001)
            j = at.astype(int)
            f = (at - j)[:, None]
            T = unit(np.gradient(q, axis=0))
            up = np.where(rng.random(m) < .5, 1., -1.)[:, None] * np.array([0, 0, 1.])
            d = T[j] + np.cross(T[j], [0, 0, 1.]) * rng.normal(0, .22, (m, 1))
            SX.append(leaves(q[j] * (1 - f) + q[j + 1] * f + up * w * .45, d, up, rng.uniform(.040, .066, m), rng.uniform(.0038, .0066, m), rng.uniform(.0, .09, m)))
        for row, (m, L0, L1, W) in enumerate(((900, .11, .16, .0034), (760, .045, .065, .0050))):    # 後緣緣毛：一長一短兩排
            uu = np.linspace(.05, .995, m) + rng.normal(0, .0006, m)
            q = self._plan(uu, np.full(m, .995))
            T = unit(np.gradient(q, axis=0))
            out = np.cross(T, [0, 0, 1.])
            out *= np.sign(-out[:, 1:2] + 1e-9)
            out[uu > .93] = unit(q[uu > .93] - np.array([.10 + .90 * self.SPAN, -.18, 0]))
            SX.append(leaves(q, out + T * .35, np.tile([0, 0, 1.], (m, 1)), rng.uniform(L0, L1, m) * (.55 + .45 * S.smooth(uu, .05, .25)), np.full(m, W), rng.uniform(-.06, .06, m), .05))
        SX = np.concatenate(SX)
        ns = len(SX)
        pale, tone = np.repeat(np.where(rng.random(ns) < .10, .33, 0.), 7), np.repeat(rng.random(ns), 7)
        self.W0 = [mem, np.concatenate(VV), SX.reshape(-1, 3)]
        self.wing = []
        for s in (-1, 1):
            e = P_.empty("mq_hinge", self.body, (s * .36, .02, .36))
            self.wing.append((s, e, [self._put("membrane", self.W0[0], MF, "wing", e), self._put("veins", self.W0[1], VF, "vein", e), self._put("wing_scale", self.W0[2], leaf_faces(ns), "scale", e, pale=pale, tone=tone)]))
        for s in (-1, 1):                                                                    # 翅根的硬片
            q = np.linspace(0, 1, 12)
            self._put("tegula", tubev(np.stack([s * (.30 + .17 * q), .06 - .05 * q, .33 + .05 * np.sin(q * 3)], -1), .048 * np.sqrt(np.clip(1 - (2 * q - 1) ** 2, .02, 1)), 16), quads(12, 16), "shell", self.body)

    def _beat(self, V, s, t):
        """整片翅的變形：弦向扭轉（翼尖慢半拍）→ 展向彎 → 掃動。真實數據：掃動 39 度、兩端快速翻面。"""
        x = np.clip(V[:, 0] / self.SPAN, 0, 1.05)
        w = TAU * BEAT * t
        swing = np.radians(19.5) * np.sin(w)
        rot = np.tanh(2.6 * np.cos(w + .30 - .55 * x)) / np.tanh(2.6)                          # +1 往前掃、−1 往後掃
        th = math.pi / 2 - np.radians(47) * rot * (.55 + .45 * S.smooth(x, 0, .35))
        c, z = V[:, 1] - .06, V[:, 2]
        cs, sn = np.cos(th), np.sin(th)
        Y, Z = c * cs - z * sn + .06, c * sn + z * cs
        flex = -.085 * np.sin(w - .55) * x ** 2                                                # 慣性：翼尖落後
        a = swing + flex + .10
        d = .20 + .05 * np.sin(2 * w + .6)                                                     # 翼尖走扁 8 字，略微上舉
        X = V[:, 0]
        x1, z1 = X * math.cos(.0) , Z
        xx, zz = x1 * np.cos(d) - z1 * np.sin(d) * .25, z1 + x1 * np.sin(d)
        ca, sa = np.cos(a), np.sin(a)
        return np.stack([s * (xx * ca - Y * sa), Y * ca + xx * sa, zz], -1)

    def _halteres(self):
        self.hal = []
        for s in (-1, 1):
            e = P_.empty("mq_halt", self.body, (s * .33, -.50, .13))
            q = np.linspace(0, 1, 22)
            r = .018 + .062 * np.exp(-((q - .86) / .115) ** 2) - .015 * S.smooth(q, .95, 1)
            self._put("haltere", tubev(np.stack([s * .42 * q, -.10 * q, .06 * q], -1), r, 14), quads(22, 14), "tan", e)
            self.hal.append((s, e))

    # ------------------------------------------------ 每格
    def pose(self, t):
        w = TAU * BEAT * t
        p = Vector((.42 * math.sin(1.3 * t) + .16 * math.sin(2.9 * t + 1), .46 * math.sin(1.05 * t + 1) + .14 * math.sin(2.3 * t), .30 * math.sin(1.6 * t) + .12 * math.sin(3.3 * t + 2) + .075 * math.sin(w - 1.9)))
        return p, (.30 + .075 * math.sin(1.4 * t) + .040 * math.sin(w - 1.2), -.17 * math.cos(1.3 * t) + .05 * math.sin(2.9 * t), .15 * math.sin(.9 * t) + .05 * math.sin(2.1 * t))

    def update(self, t):
        p, e = self.pose(t)
        self.body.location, self.body.rotation_euler = p, e
        self.head.rotation_euler = (-.36 - .03 * math.sin(.8 * t - .5), .05 * math.sin(.75 * t + .1), .09 * math.sin(1.3 * t))
        for A in self.ant:
            V, H = self._antv(A, t)
            P_.setv(A["o"], V)
            P_.setv(A["h"], H)
        P_.setv(self.ab, self._bend(self.ab_V, self.ab_q, t))
        P_.setv(self.abs, self._bend(self.ab_S, self.ab_sq, t))
        P_.setv(self.abh, self._bend(self.abh_V, self.abh_q, t))
        for o, V in self.cer:
            P_.setv(o, self._bend(V, np.ones(len(V)), t))
        for A in self.leg:
            P, _ = self._legp(A, t)
            P_.setv(A["o"], tubev(P, A["rad"], A["seg"]))
            P_.setv(A["so"], self._legs_scales(A, P))
            P_.setv(A["bo"], self._leg_br(A, P))
        for s, e_, os_ in self.wing:
            for o, V in zip(os_, self.W0):
                P_.setv(o, self._beat(V, s, t))
        for s, e_ in self.hal:
            e_.rotation_euler = (0, -s * .55 * math.sin(TAU * BEAT * t + math.pi), 0)

    def check(self):
        """不渲染：查 NaN、最大跳動（取樣加倍時加速度不能跟著變大）。"""
        for nm, f in (("wing", lambda t: self._beat(self.W0[1], 1, t)), ("legH", lambda t: self._legp(self.leg[-1], t)[0]), ("abd", lambda t: self._bend(self.ab_V, self.ab_q, t)), ("ant", lambda t: self._antv(self.ant[0], t)[0].reshape(-1, 3))):
            R = []
            for hz in (240, 480):
                X = np.array([f(2 + i / hz) for i in range(hz // 2)])
                assert np.isfinite(X).all(), nm
                R.append(np.abs(np.diff(X, 2, axis=0)).max() * hz * hz)
            print(f"TRIS check {nm} 折點倍數 {R[1] / R[0]:.2f}")


def S_co(o):
    V = np.empty(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get("co", V)
    return V.reshape(-1, 3)


# ---------------------------------------------------------------- 場景：傍晚逆光的草叢
def backdrop(w=1920, h=1080, seed=5):
    """失焦的草叢：暖色夕光從右後方來、暗綠底、大小不一的散景圓。直接畫成圖，比靠景深算乾淨又快。"""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w]
    u, v = x / w, y / h                                                                   # v 往上
    I = np.zeros((h, w, 3))
    base = np.array([.010, .022, .016]) * (1 - v)[..., None] + np.array([.030, .050, .034]) * v[..., None]
    I += base
    for cx, cy, r, col in ((.76, .80, .34, (.95, .50, .16)), (.60, .62, .50, (.22, .17, .05)), (.12, .45, .40, (.012, .055, .050)), (.35, .05, .40, (.035, .060, .012))):
        I += np.exp(-(((u - cx) * 1.6) ** 2 + (v - cy) ** 2) / r ** 2)[..., None] * np.array(col)
    for _ in range(34):                                                                    # 失焦的草葉：寬而斜的軟條
        cx, tilt, wd, g = rng.uniform(-.1, 1.1), rng.normal(0, .35), rng.uniform(.015, .06), rng.uniform(-.5, 1.)
        d = (u - cx - tilt * (v - .1)) / wd
        I += (np.exp(-d ** 4) * np.clip(1.15 - v * rng.uniform(.9, 1.8), 0, 1))[..., None] * np.array([.030, .055, .012]) * g
    I = np.maximum(I * .62, .002)
    for _ in range(64):
        cx, cy = rng.normal(.66, .24), rng.normal(.62, .24)
        r = rng.uniform(.012, .052)
        d = np.sqrt(((u - cx) * 1.778) ** 2 + (v - cy) ** 2) / r
        k = np.clip((1.04 - d) / .10, 0, 1) * (.72 + .28 * np.clip(d, 0, 1) ** 6)
        I += k[..., None] * np.array(((.62, .36, .12), (.50, .44, .16), (.20, .34, .14))[rng.integers(0, 3)]) * rng.uniform(.10, .75)
    im = bpy.data.images.new("bokeh", w, h, float_buffer=True)
    im.colorspace_settings.name = "Linear Rec.709" if "Linear Rec.709" in [i.identifier for i in type(im.colorspace_settings).bl_rna.properties["name"].enum_items] else "Non-Color"
    im.pixels.foreach_set(np.concatenate([I, np.ones((h, w, 1))], -1).astype("f").ravel())
    im.update()
    return im


def drop_mat():
    """露珠：中間透亮、邊緣一圈暗綠再一圈亮（折射很小又失焦，用角度算比真的折射穩，不會整顆發黑）。"""
    k = S.Nodes("dew")
    lw = k.N.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = .5
    f = lw.outputs["Facing"]
    k.put(k.b.inputs["Base Color"], k.mix(k.ramp(f, .55, .95), (.20, .34, .12), (.80, .92, .74)))
    k.put(k.b.inputs["Alpha"], k.ramp(f, .25, 1., .22, .85))
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .03, 1.
    k.b.inputs["Coat Weight"].default_value = 1.
    k.m.surface_render_method = "BLENDED"
    return k.m


def scene():
    sc = bpy.context.scene
    im = backdrop()
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    tx, tc, mp = N.new("ShaderNodeTexImage"), N.new("ShaderNodeTexCoord"), N.new("ShaderNodeMapping")
    tx.image = im
    mp.inputs["Scale"].default_value = (1, 1, 1)
    L.new(tc.outputs["Generated"], mp.inputs["Vector"])
    L.new(mp.outputs["Vector"], tx.inputs["Vector"])
    L.new(tx.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = .9
    m = bpy.data.materials.new("bokeh")
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.clear()
    e, t, o, lp = N.new("ShaderNodeEmission"), N.new("ShaderNodeTexImage"), N.new("ShaderNodeOutputMaterial"), None
    t.image = im
    L.new(t.outputs["Color"], e.inputs["Color"])
    L.new(e.outputs[0], o.inputs["Surface"])
    bpy.ops.mesh.primitive_plane_add(size=1)
    bd = bpy.context.object
    bd.data.materials.append(m)
    bd.visible_shadow = False
    S.area((-9, -14, 11), (0, 0, 0), 5, 5200, (1., .66, .36), "DISK")                         # 夕陽：右後方逆光，勾出翅膀和毛
    S.area((12, -7, 5), (0, 0, 0), 4, 2600, (1., .74, .48), "DISK")
    S.area((-16, 3, -2), (0, 0, -.6), 3, 1450, (.62, .82, 1.), "DISK")                       # 冷色窄輪廓光：把腳和口器從暗底分出來
    S.area((9, 13, 7), (0, 0, 0), 9, 1300, (.62, .80, 1.), "DISK")                            # 天光：大而軟的冷光
    S.area((-10, 9, -4), (0, 0, 0), 8, 900, (.70, 1., .62), "DISK")                          # 草地反光
    # 草葉和露珠：露珠約一公釐，才知道牠多小
    gm = chitin("blade", (.030, .085, .020), (.012, .042, .010), .50, .12, 0., .5, 9.)      # 薄片不開次表面，會冒藍白點
    rng = np.random.default_rng(8)
    q = np.linspace(0, 1, 90)
    c = np.stack([5.5 - 15 * q, -10. + 11.5 * q, -6.3 + 3.4 * q - 2.6 * q ** 2], -1)
    s = np.linspace(-1, 1, 25)
    wd = 1.15 * np.sqrt(np.clip(1 - (q * .985) ** 3, 0, 1))
    T, Nn, B = frames(c)
    V = c[:, None] + np.array([.62, .74, -.28]) * (s[None] * wd[:, None])[..., None] + np.array([0, 0, 1.]) * (.30 * np.abs(s) ** 1.6 - .10 * np.exp(-(s / .07) ** 2) + .022 * np.cos(s * 42))[None, :, None]
    S.mesh("blade", V.reshape(-1, 3), [(i * 25 + j, i * 25 + j + 1, (i + 1) * 25 + j + 1, (i + 1) * 25 + j) for i in range(89) for j in range(24)], gm)
    dm = drop_mat()
    for i in range(34):
        a, b = rng.uniform(.10, .97), rng.uniform(-.8, .8)
        r = rng.choice([.09, .14, .22, .36, .52], p=[.36, .28, .20, .11, .05])
        j, k = int(a * 89), int((b + 1) / 2 * 24)
        U, W = np.meshgrid(np.linspace(0, math.pi, 28), np.linspace(0, TAU, 40, endpoint=False), indexing="ij")
        D = np.stack([np.sin(U) * np.cos(W), np.sin(U) * np.sin(W), np.cos(U) * np.where(np.cos(U) > 0, .86, .45)], -1) * r
        S.mesh("dew", (V[j, k] + [0, 0, r * .36] + D).reshape(-1, 3), quads(28, 40), dm)
    D = rng.uniform(-1, 1, (90, 3)) * [9, 9, 5.5]
    D = D[np.linalg.norm(D * [1, 1, 1.4], axis=1) > 3.5]
    mm = bpy.data.materials.new("mote")
    mm.use_nodes = True
    b = next(n for n in mm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value, b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (.9, .7, .4, 1), (1., .66, .30, 1), .5
    ico = np.array([[0, 0, 1.], [0, 0, -1.], [1., 0, 0], [-1., 0, 0], [0, 1., 0], [0, -1., 0]])
    rr = rng.uniform(.012, .034, len(D))
    mf = [(0, 2, 4), (0, 4, 3), (0, 3, 5), (0, 5, 2), (1, 4, 2), (1, 3, 4), (1, 5, 3), (1, 2, 5)]
    mo = S.mesh("motes", (D[:, None] + ico[None] * rr[:, None, None]).reshape(-1, 3), [tuple(i * 6 + k for k in f) for i in range(len(D)) for f in mf], mm)

    def step(t):
        cam = sc.camera
        d = cam.data.dof
        q_ = cam.rotation_euler.to_matrix()
        f = q_ @ Vector((0, 0, -1))
        W_ = 62 * 36 / cam.data.lens                                                       # 背景片永遠正對鏡頭、剛好蓋滿
        bd.location = cam.location + f * 62
        bd.rotation_euler = cam.rotation_euler
        bd.scale = (W_ * 1.12, W_ * 1.12 * 9 / 16, 1)
        ln = cam.get("lens0", cam.data.lens)                                                # 焦段連續變化時，光圈和對焦點也要連續，不能查表跳格
        d.use_dof, d.aperture_fstop = True, float(np.interp(ln, (86, 91, 101), (.15, .17, .22)))
        k_ = float(np.interp(ln, (91, 101), (0, 1)))
        d.focus_distance = (Vector((.12 * k_, .3 + .85 * k_, .1 + .18 * k_)) - cam.location).dot(f)
        X = D + np.stack([.35 * np.sin(.5 * t + D[:, 1]), .3 * np.cos(.4 * t + D[:, 2]), .25 * np.sin(.45 * t + D[:, 0])], -1) + [0, -.5 * (t - 2), 0]
        P_.setv(mo, X[:, None] + ico[None] * rr[:, None, None])
    return step


# 1 單位當 1 公尺算，光圈值要很小（.15–.22）才有微距的淺景深
G.SCENE["Mosquito"] = scene
G.VIEWS["Mosquito"] = [((19., 20., 6.0), (.1, -.9, -.55), 86), ((6.9, 7.2, 4.9), (0, 1.22, .12), 101), ((8.2, 4.6, 7.4), (.75, -.25, .30), 91), ((29., 3.5, 2.6), (0, -1.0, -.35), 81)]
G.MVIEW["Mosquito"] = G.VIEWS["Mosquito"][0]

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    G._demo("Mosquito", os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, Mosquito)
