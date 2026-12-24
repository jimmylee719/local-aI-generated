"""海裡的動物（一張連續的皮、游動用脊椎波，不綁骨架）。長片直接 import：
    import craft_sea; w = craft_sea.SpermWhale(parent=None); w.update(t)      # 頭朝 +Y，單位公尺，身體中心在原點
試片：Blender -b --factory-startup -noaudio -P craft_sea.py -- SpermWhale 輸出資料夾 [still|motion] [寬]
做法（2026-12-24）：斷面放樣（每個站位自己的寬、高、方圓度）→ numpy 每格沿脊椎彎 → 皺紋、疤痕用靜止座標，不會游走。
動作原理：波往尾巴傳、振幅越往尾端越大、尾鰭比尾柄慢約 1/4 拍（Polyfjord「fish animation」的 burst and coast：踢一下、滑一段）。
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

TAU = 2 * math.pi


def smooth(x, a, b):
    u = np.clip((x - a) / (b - a), 0, 1)
    return u * u * (3 - 2 * u)


def curve(ys, vs):
    """通過控制點的平滑曲線（PCHIP：不會過頭，輪廓不會鼓包）。"""
    ys, vs = np.asarray(ys, float), np.asarray(vs, float)
    h, d = np.diff(ys), np.diff(vs) / np.diff(ys)
    m = np.zeros(len(ys))
    for i in range(1, len(ys) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0], m[-1] = d[0], d[-1]

    def f(y):
        y = np.clip(y, ys[0], ys[-1])
        i = np.clip(np.searchsorted(ys, y) - 1, 0, len(h) - 1)
        u = (y - ys[i]) / h[i]
        return ((2 * u**3 - 3 * u**2 + 1) * vs[i] + (u**3 - 2 * u**2 + u) * h[i] * m[i]
                + (-2 * u**3 + 3 * u**2) * vs[i + 1] + (u**3 - u**2) * h[i] * m[i + 1])
    return f


def mesh(name, V, F, mat, parent=None, rest=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], F)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if rest:
        me.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", np.asarray(V, "f").ravel())
    me.materials.append(mat)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    return o


def loft(name, y, sec, mat, parent=None, seg=160, relief=None):
    """斷面放樣：sec(y, a) → (x, z)，a 是整圈角度（0＝右、π/2＝上）。relief(V, N) → 沿法線推出去的公尺數。"""
    a = np.linspace(0, TAU, seg, endpoint=False)
    Y, A = np.meshgrid(y, a, indexing="ij")
    X, Z = sec(Y, A)
    V = np.stack([X, Y, Z], -1)
    if relief is not None:
        du = np.gradient(V, axis=0)
        dv = np.roll(V, -1, 1) - np.roll(V, 1, 1)
        N = np.cross(du, dv)                                   # 朝外：relief 正值＝鼓起、負值＝凹下
        N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
        V = V + N * relief(V, A)[..., None]
    n = len(y)
    F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(n - 1) for k in range(seg)]
    F += [tuple(reversed(range(seg))), tuple(range((n - 1) * seg, n * seg))]
    return mesh(name, V.reshape(-1, 3), F, mat, parent)


def superellipse(A, rx, rt, rb, e):
    """上下半可以不同高、方圓度 e（2＝橢圓、4＝方）。"""
    c, s = np.cos(A), np.sin(A)
    x = rx * np.sign(c) * np.abs(c) ** (2 / e)
    z = np.where(s >= 0, rt, rb) * np.sign(s) * np.abs(s) ** (2 / e)
    return x, z


def foil(name, stations, mat, parent=None, seg=48, sub=14):
    """鰭：stations＝[(前緣點, 後緣點, 厚度)]，翼型斷面（前圓後尖），站位之間用平滑曲線補。"""
    k = np.arange(len(stations), dtype=float)
    u = np.linspace(0, len(stations) - 1, (len(stations) - 1) * sub + 1)
    L = np.stack([curve(k, [s[0][i] for s in stations])(u) for i in range(3)], -1)
    T = np.stack([curve(k, [s[1][i] for s in stations])(u) for i in range(3)], -1)
    H = curve(k, [s[2] for s in stations])(u)
    th = np.linspace(0, TAU, seg, endpoint=False)
    x = (1 - np.cos(th)) / 2                                    # 0＝前緣、1＝後緣
    h = 2.6 * (.2969 * np.sqrt(x) - .126 * x - .3516 * x**2 + .2843 * x**3 - .1015 * x**4) * np.sign(np.sin(th) + 1e-12)
    span = np.gradient(L * .5 + T * .5, axis=0)
    ch = T - L
    N = np.cross(span, ch)
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
    V = L[:, None] + ch[:, None] * x[None, :, None] + N[:, None] * (h[None] * H[:, None])[..., None]
    n = len(u)
    F = [(i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j) for i in range(n - 1) for j in range(seg)]
    F += [tuple(reversed(range(seg))), tuple(range((n - 1) * seg, n * seg))]
    return mesh(name, V.reshape(-1, 3), F, mat, parent)


# ---------------------------------------------------------------- 皮膚
class Nodes:
    """少打字的節點工具。"""

    def __init__(self, name):
        self.m = bpy.data.materials.new(name)
        self.m.use_nodes = True
        self.N, self.L = self.m.node_tree.nodes, self.m.node_tree.links
        self.b = next(n for n in self.N if n.type == "BSDF_PRINCIPLED")

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.L.new(v, sock)
        elif isinstance(v, tuple):
            sock.default_value = (*v, 1) if len(v) == 3 and len(sock.default_value) == 4 else v
        else:
            sock.default_value = v

    def rest(self, scale=(1, 1, 1)):
        a = self.N.new("ShaderNodeAttribute")
        a.attribute_name = "rest"
        v = self.N.new("ShaderNodeVectorMath")
        v.operation = "MULTIPLY"
        v.inputs[1].default_value = scale
        self.L.new(a.outputs["Vector"], v.inputs[0])
        return v.outputs[0]

    def noise(self, vec, s, detail=5, r=.55, dist=0.):
        n = self.N.new("ShaderNodeTexNoise")
        for k, v in (("Scale", s), ("Detail", detail), ("Roughness", r), ("Distortion", dist)):
            n.inputs[k].default_value = v
        self.L.new(vec, n.inputs["Vector"])
        return n.outputs["Fac"]

    def math(self, op, a, b=0., clamp=False):
        n = self.N.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        return n.outputs[0]

    def ramp(self, v, a, z, lo=0., hi=1.):
        n = self.N.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        for k, x in zip(("Value", "From Min", "From Max", "To Min", "To Max"), (v, a, z, lo, hi)):
            self.put(n.inputs[k], x)
        return n.outputs["Result"]

    def mix(self, f, a, b):
        n = self.N.new("ShaderNodeMix")
        n.data_type = "RGBA"
        self.put(n.inputs[0], f)
        S = [s for s in n.inputs if s.type == "RGBA"]
        self.put(S[0], a)
        self.put(S[1], b)
        return next(s for s in n.outputs if s.type == "RGBA")

    def bump(self, h, strength, dist, prev=None):
        n = self.N.new("ShaderNodeBump")
        n.inputs["Strength"].default_value, n.inputs["Distance"].default_value = strength, dist
        self.L.new(h, n.inputs["Height"])
        if prev:
            self.L.new(prev, n.inputs["Normal"])
        return n.outputs["Normal"]


def whale_skin(name, dark, mid, pale, wrinkle=1., marks=None):
    """鯨皮：大塊色差、細皺紋（沿身體拉長）、灰白斑、濕亮的粗糙度。白嘴和疤痕讀頂點屬性 pale、scar。"""
    k = Nodes(name)
    p = k.rest()
    big, mott = k.noise(p, .55, 6, .62), k.noise(p, 3.1, 8, .68, .6)
    col = k.mix(k.ramp(big, .36, .66), dark, mid)
    col = k.mix(k.ramp(mott, .60, .74, 0, .38), col, pale)
    for nm, c, amt in (("pale", pale, .92), ("scar", (.50, .50, .48), .8), ("shade", (.012, .012, .014), .9)):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = nm
        col = k.mix(k.math("MULTIPLY", a.outputs["Fac"], amt), col, c)
    k.put(k.b.inputs["Base Color"], col)
    hm = None
    if marks:
        hm = mark_node(k, marks)
        col = k.mix(k.math("MULTIPLY", hm, .62), col, (.40, .40, .385))
        k.put(k.b.inputs["Base Color"], col)
    fine = k.noise(k.rest((1, .30, 1)), 15, 6, .55, .5)              # 縱向細皺
    pore = k.noise(p, 95, 4, .6)
    k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, 9, 6, .65), .3, .72, .46, .72))
    k.b.inputs["Specular IOR Level"].default_value = .42
    k.b.inputs["Coat Weight"].default_value, k.b.inputs["Coat Roughness"].default_value = .07, .35
    n = k.bump(fine, .34 * wrinkle, .05)
    if hm:
        n = k.bump(hm, .35, .012, n)
    k.put(k.b.inputs["Normal"], k.bump(pore, .22, .012, n))
    return k.m


def side_marks(name, length, y0, height, z0, draw, res=4096):
    """側面投影貼圖（左右半張各一側）：細線、圓印要比網格細，用頂點色會糊成粉筆畫。draw(Y, Z, side, rng) → 0–1。"""
    w, h = res, res // 4
    Y, Z = np.meshgrid(y0 + length * (np.arange(w) + .5) / w, z0 + height * (np.arange(h) + .5) / h)
    A = np.concatenate([draw(Y, Z, s) for s in (-1, 1)]).astype("f")
    im = bpy.data.images.new(name, w, h * 2, alpha=False, float_buffer=False)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.repeat(np.clip(A, 0, 1).ravel()[:, None], 4, 1).astype("f").ravel())
    im.update()
    im.pack()
    return im, (length, y0, height, z0)


def mark_node(k, img):
    im, (ln, y0, ht, z0) = img
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(k.rest(), sp.inputs[0])
    u = k.math("DIVIDE", k.math("SUBTRACT", sp.outputs[1], y0), ln)
    v = k.math("MULTIPLY", k.math("DIVIDE", k.math("SUBTRACT", sp.outputs[2], z0), ht, True), .498)
    v = k.math("ADD", v, k.math("MULTIPLY", k.math("GREATER_THAN", sp.outputs[0], 0.), .5))
    c, t = k.N.new("ShaderNodeCombineXYZ"), k.N.new("ShaderNodeTexImage")
    k.put(c.inputs[0], u)
    k.put(c.inputs[1], v)
    t.image, t.extension = im, "CLIP"
    k.L.new(c.outputs[0], t.inputs["Vector"])
    return k.math("MULTIPLY", t.outputs["Color"], k.ramp(k.math("ABSOLUTE", sp.outputs[0]), .25, .6))


def simple(name, col, rough, coat=0., sss=0.):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*col, 1), rough
    b.inputs["Coat Weight"].default_value, b.inputs["Subsurface Weight"].default_value = coat, sss
    return m


class Bender:
    """沿脊椎彎身體：每格把靜止點照脊椎曲線搬過去。平滑、連續，體積不會塌（轉的是整個斷面）。"""

    def __init__(self, objs, pivot, tail):
        self.pivot, self.tail, self.items = pivot, tail, []
        for o in objs:
            V = np.empty(len(o.data.vertices) * 3, "f")
            o.data.vertices.foreach_get("co", V)
            self.items.append((o, V.reshape(-1, 3).astype(float)))

    def apply(self, slope, extra=None, side=None):
        """slope(s)：脊椎每一點的俯仰角（弧度），s＝離轉折點往尾巴的公尺數（頭那邊是負的）。side 同理是左右彎。"""
        s = np.linspace(self.pivot - 14, self.pivot + 14, 1401)     # 沿 Y
        d = self.pivot - s
        pit = slope(d)
        yaw = side(d) if side else np.zeros_like(d)
        ds = np.gradient(s)
        cy, cz, cx = np.cumsum(ds * np.cos(pit) * np.cos(yaw)), np.cumsum(-ds * np.sin(pit)), np.cumsum(ds * np.sin(yaw))
        i0 = int(np.argmin(abs(d)))
        cy, cz, cx = cy - cy[i0] + self.pivot, cz - cz[i0], cx - cx[i0]
        for o, V in self.items:
            W = extra(o, V) if extra else V
            y = W[:, 1]
            p, w = np.interp(y, s, pit), np.interp(y, s, yaw)
            X = np.interp(y, s, cx) + W[:, 0] * np.cos(w)
            Y = np.interp(y, s, cy) + W[:, 2] * np.sin(p) - W[:, 0] * np.sin(w)
            Z = np.interp(y, s, cz) + W[:, 2] * np.cos(p)
            o.data.vertices.foreach_set("co", np.stack([X, Y, Z], -1).astype("f").ravel())
            o.data.update()


def on_skin(o, side, y, z):
    """皮膚表面在 (y, z) 的 x（起伏做完之後量的），眼睛照這個放才不會被皮蓋住或浮起來。"""
    V = SpermWhale._co(o)
    V = V[V[:, 0] * side > 0]
    d = np.hypot(V[:, 1] - y, V[:, 2] - z)
    k = np.argsort(d)[:6]
    return float(np.average(V[k, 0], weights=1 / (d[k] + 1e-4)))


def paint_attr(o, name, val):
    a = o.data.attributes.get(name) or o.data.attributes.new(name, "FLOAT", "POINT")
    a.data.foreach_set("value", np.clip(val, 0, 1).astype("f"))


def fbm(V, f, seed=0, oct=4):
    """numpy 的平滑雜訊（三角函數疊加，夠當皮膚起伏用）。"""
    r, out, amp = np.random.default_rng(seed), 0, 1.
    for _ in range(oct):
        for _ in range(3):
            d = r.normal(size=3)
            d *= f / np.linalg.norm(d)
            out = out + amp * np.sin(V @ d + r.uniform(0, TAU)) / 3
        f, amp = f * 2.07, amp * .5
    return out


def fillet(V, c, half, h, fall):
    """鰭根圓角：身體在鰭根附近往外鼓，和鰭接成凹弧。c＝(y, z) 根部中心、half＝弦長一半、h＝鼓多高、fall＝往外多遠收掉。"""
    dy, dz = V[..., 1] - c[0], V[..., 2] - c[1]
    d = np.sqrt(np.maximum(np.abs(dy) - half, 0) ** 2 + dz ** 2)
    return h * np.exp(-(d / fall) ** 1.6)


class SpermWhale:
    """抹香鯨，雄性約 15 公尺。大方頭占身長三分之一、噴氣孔偏左前、下顎細長、背上是低矮的峰和一串疙瘩。"""
    L, freq = 15., .22

    def __init__(self, parent=None, seed=5):
        self.root = bpy.data.objects.new("sperm_whale", None)
        bpy.context.scene.collection.objects.link(self.root)
        self.root.parent = parent
        rng = random.Random(seed)
        lines = [(rng.choice((-1, 1)), rng.uniform(2.2, 7.2), rng.uniform(-.35, 1.4), rng.gauss(.15, .55), rng.uniform(.25, 1.5), rng.uniform(-.12, .12), rng.uniform(.35, 1), rng.choice((1, 1, 2, 3))) for _ in range(90)]
        lines += [(rng.choice((-1, 1)), rng.uniform(-5, 2.2), rng.uniform(-.9, 1.1), rng.gauss(0, .5), rng.uniform(.3, 1.4), rng.uniform(-.1, .1), rng.uniform(.2, .55), 1) for _ in range(40)]
        rings = [(rng.choice((-1, 1)), 5.6 + rng.gauss(0, .8), .1 + rng.gauss(0, .35), rng.uniform(.018, .045), rng.uniform(.3, .9)) for _ in range(120)]

        def draw(Y, Z, side):
            """打鬥刮痕（細、有深有淺、斷斷續續）＋魷魚吸盤的小圓印（成群）。"""
            A = np.zeros_like(Y)
            wob = .020 * np.sin(Y * 2.7 + Z * 3) + .004 * np.sin(Y * 8.3 - Z * 11)
            brk = .5 + .5 * np.sin(Y * 23 + 3 * np.sin(Z * 17)) * np.sin(Z * 31 + Y * 9)
            for k, (s, a, b, th, ln, bend, amt, n) in enumerate(lines):
                if s != side:
                    continue
                wd, cut, amt = .0025 + .008 * (k * .618 % 1) ** 2, k * .37 % 1, amt ** 2.2        # 新疤亮而寬、舊疤淡而細
                for q in range(n):
                    dy, dz = Y - a - q * .07, Z - b - q * (.045 + .02 * (k % 3)) + wob
                    u, v = dy * math.cos(th) + dz * math.sin(th), -dy * math.sin(th) + dz * math.cos(th) + bend * dy ** 2
                    g = u / ln + .5
                    A = np.maximum(A, np.exp(-(v / (wd * (.45 + .9 * np.clip(g, 0, 1)))) ** 2) * smooth(g, 0, .25) * smooth(-g, -1, -.55) * amt * np.clip(brk * 1.5 + .45 - .75 * cut, 0, 1) * (1 - .3 * q))
            for k, (s, a, b, r0, amt) in enumerate(rings):
                if s == side:
                    dy, dz = (Y - a) * (1 + .35 * (k * .73 % 1)), Z - b
                    an = np.arctan2(dz, dy)
                    d = np.hypot(dy, dz) - r0 * (1 + .13 * np.sin(2 * an + k))
                    A = np.maximum(A, np.exp(-(d / .0052) ** 2) * amt ** 1.8 * np.clip(.72 + .55 * np.sin(an + k * 1.9), 0, 1))
            return A
        skin = whale_skin("sperm_skin", (.013, .014, .017), (.048, .047, .049), (.27, .27, .26), marks=side_marks("sperm_marks", 14.6, -7.05, 4., -2., draw))
        # 站位（頭 +7.5 → 尾 −7.0）：半寬、上高、下深、中心高、方圓度
        ys = [-7.0, -6.4, -5.4, -4.0, -2.4, -.6, 1.2, 2.6, 3.8, 5.2, 6.4, 7.05, 7.36, 7.5]
        rx = [.86, .36, .30, .62, 1.05, 1.36, 1.42, 1.30, 1.18, 1.14, 1.06, 1.02, 1.0, .99]
        rt = [.075, .165, .46, .82, 1.15, 1.34, 1.36, 1.34, 1.36, 1.42, 1.41, 1.39, 1.38, 1.37]
        rb = [.075, .175, .52, .86, 1.18, 1.44, 1.42, 1.18, .92, .78, .73, .71, .70, .70]
        cz = [.10, .10, .04, 0, 0, 0, 0, .02, .06, .12, .18, .20, .22, .24]
        ee = [.95, 1.35, 1.9, 2, 2, 2.05, 2.1, 2.25, 2.5, 2.75, 2.8, 2.6, 2.3, 2]
        fx, ft, fb, fc, fe = (curve(ys, v) for v in (rx, rt, rb, cz, ee))
        self.fx, self.ft, self.fc = fx, ft, fc
        hump = curve([-6.6, -5.6, -5.1, -4.7, -4.3, -3.9, -3.5, -3.05, -2.55, -1.9, -1.2], [0, .05, .11, .05, .15, .07, .20, .16, .46, .20, 0])

        def sec(Y, A):
            nose = (1 - np.clip((Y - 6.35) / 1.15, 0, .9999) ** 2.5) ** (1 / 2.5)      # 前端收成鈍圓，不留凹洞
            x, z = superellipse(A, fx(Y) * nose, ft(Y) * nose, fb(Y) * nose, fe(Y))
            up = np.clip(np.sin(A), 0, 1) ** 14
            z = z + up * hump(Y)
            low = np.clip(-np.sin(A), 0, 1)                         # 上顎底面往內收，留出下顎的位置
            z = z + low ** 3 * smooth(Y, 2.9, 4.0) * .16
            keel = np.clip(-np.sin(A), 0, 1) ** 20                  # 尾柄下緣的稜
            return x, z + fc(Y) - keel * .16 * smooth(-Y, 3.4, 4.6) * smooth(Y, -6.9, -6.0)

        def relief(V, A):
            y, side = V[..., 1], np.abs(np.cos(A))
            P = V.reshape(-1, 3)
            w = fbm(P * [1, .28, 1], 4.2, 1).reshape(y.shape)
            zone = smooth(-y, -2.5, -.8) * smooth(y, -6.2, -4.6)       # 「梅乾皮」：頭後面細密、大致縱向、斷斷續續的皺褶
            Pl = P * [1, .22, 1]
            w2, br = fbm(Pl, 7.5, 21).reshape(y.shape), fbm(P * [1, .5, 1], 2.2, 22).reshape(y.shape)
            arc = A * 1.25                                             # 沿著斷面量，皺紋才會平行身體
            fold = np.sin(19 * arc + 2.6 * w + 1.1 * np.sin(1.1 * y)) * .6 + np.sin(33 * arc + 3.4 * w2 + 2) * .4
            r = .030 * zone * (1 - np.abs(fold)) ** 1.6 * -1 * (.30 + .70 * smooth(br, -.45, .5))
            r += .010 * zone * fbm(P * [1, .35, 1], 8.5, 23, 3).reshape(y.shape)
            r += .020 * fbm(P, 1.1, 3).reshape(y.shape) * smooth(y, -6.5, -4)
            r += .007 * fbm(P, 9., 4, 3).reshape(y.shape)
            throat = np.sin(A) < -.55                                # 喉嚨幾道短溝
            g = np.cos(V[..., 0] * 15) ** 12 * throat * smooth(y, 1.4, 2.0) * smooth(-y, -3.4, -2.8)
            r -= .05 * g
            r += fillet(V, (1.22, -.80), .50, .15, .24) * side * smooth(np.abs(V[..., 0]), .3, .7)
            ex, ez = 2.72, -.52                                      # 眼窩與眼上的褶
            d = np.sqrt(((y - ex) / .42) ** 2 + ((V[..., 2] - ez) / .26) ** 2)
            r += (.040 * np.exp(-((d - 1) / .5) ** 2) - .062 * np.exp(-(d / .62) ** 2) + .007 * np.sin(d * 11 + 2.5 * fbm(P, 3., 41, 3).reshape(y.shape)) * np.exp(-((d - 1.5) / .5) ** 2)) * side
            j = np.sqrt(((y - 6.72)) ** 2 / .16 + (V[..., 0] + .42) ** 2 / .012 + (V[..., 2] - 1.38) ** 2 / .3)      # 噴氣孔：偏左的斜縫
            r *= smooth(-y, -7.46, -7.2)
            r += .05 * np.exp(-((j - 1.4) / .5) ** 2) - .12 * np.exp(-(j / .75) ** 2)
            return r
        y = np.concatenate([np.linspace(-7.0, 6.6, 420), 6.6 + .9 * np.sin(np.linspace(0, math.pi / 2, 61))[1:]])
        self.body = loft("sperm_body", y, sec, skin, self.root, 224, relief)
        V = self._co(self.body)
        # 嘴邊白、肚皮白斑、疤
        x, yy, z = V.T
        lip = np.exp(-((z + .50 - .05 * (yy - 4)) / .16) ** 2) * smooth(yy, 3.3, 4.2) * (.45 + .55 * smooth(fbm(V, 5, 11), -.5, .5))
        belly = smooth(-z, .95, 1.4) * smooth(fbm(V, 1.6, 12), .1, .75) * smooth(-yy, -1.5, 0) * .8
        paint_attr(self.body, "pale", np.maximum(lip, belly))
        paint_attr(self.body, "scar", np.zeros(len(V)))
        dd = np.sqrt(((yy - 2.72) / .20) ** 2 + ((z + .52) / .12) ** 2)
        blow = np.sqrt((yy - 6.72) ** 2 / .16 + (x + .42) ** 2 / .012)
        paint_attr(self.body, "shade", np.maximum(np.exp(-dd ** 2), np.exp(-(blow / .7) ** 2) * (z > .8)))
        # 下顎：細長的棒，前端微翹，內側淺色；上下牙
        gum, tooth = simple("gum", (.42, .30, .29), .42, .3, .1), simple("tooth", (.74, .68, .55), .3, .3)
        jy = [2.7, 3.4, 4.3, 5.4, 6.2, 6.55, 6.66]
        jx, jh, jz = curve(jy, [.66, .50, .29, .18, .15, .105, .02]), curve(jy, [.26, .25, .20, .155, .13, .09, .02]), curve(jy, [-.80, -.79, -.76, -.715, -.66, -.62, -.60])

        def jsec(Y, A):
            a, b = superellipse(A, jx(Y), jh(Y) * .75, jh(Y), 2.4)
            return a, b + jz(Y)
        self.jaw = loft("sperm_jaw", np.linspace(2.7, 6.66, 150), jsec, skin, self.root, 72, lambda V, A: .006 * fbm(V.reshape(-1, 3), 8, 5, 3).reshape(A.shape))
        jv = self._co(self.jaw)
        paint_attr(self.jaw, "pale", smooth(jv[:, 1], 3.2, 4.6) * (.55 + .45 * smooth(fbm(jv, 4, 2), -.6, .4)))
        for nm in ("scar", "shade"):
            paint_attr(self.jaw, nm, np.zeros(len(jv)))

        def gsec(Y, A):
            a, b = superellipse(A, jx(Y) * .72, jh(Y) * .30, jh(Y) * .3, 2.2)
            return a, b + jz(Y) + jh(Y) * .72
        self.gum = loft("sperm_gum", np.linspace(3.2, 6.55, 60), gsec, gum, self.root, 32)
        TV, TF = [], []
        for k in range(22):
            yk = 3.75 + 2.7 * k / 21
            for s in (-1, 1):
                bx, bz, h, r = s * float(jx(yk)) * .60, float(jz(yk) + jh(yk) * .82), .078 + .018 * math.sin(k * 1.7), .027
                i0 = len(TV)
                for q in range(6):
                    u = q / 5
                    rr = r * math.sqrt(max(0, 1 - u ** 2.4)) + .001
                    for m in range(10):
                        TV.append((bx + s * .02 * u + rr * math.cos(TAU * m / 10), yk - .035 * u * u + rr * math.sin(TAU * m / 10), bz + h * u))
                TF += [(i0 + q * 10 + m, i0 + q * 10 + (m + 1) % 10, i0 + (q + 1) * 10 + (m + 1) % 10, i0 + (q + 1) * 10 + m) for q in range(5) for m in range(10)]
        self.teeth = mesh("sperm_teeth", TV, TF, tooth, self.root)
        # 上顎內側（嘴巴打開看得到的淺色口腔）
        self.eyes = []
        eye, lid = simple("whale_eye", (.004, .004, .005), .10, .6), skin
        for s in (-1, 1):
            c = np.array([on_skin(self.body, s, 2.72, -.52) - s * .022, 2.72, -.52])
            u, v = np.meshgrid(np.linspace(0, math.pi, 17), np.linspace(0, TAU, 28, endpoint=False), indexing="ij")
            S = np.stack([np.sin(u) * np.cos(v), np.cos(u), np.sin(u) * np.sin(v)], -1).reshape(-1, 3)
            F = [(i * 28 + j, i * 28 + (j + 1) % 28, (i + 1) * 28 + (j + 1) % 28, (i + 1) * 28 + j) for i in range(16) for j in range(28)]
            self.eyes.append(mesh("eye", c + S * [.056, .066, .056], F, eye, self.root))
            for up in (-1, 1):                                       # 上下眼皮：兩道弧形的肉褶
                P = [(c[0] + s * .045 * math.sin(math.pi * q / 14), c[1] + .115 * math.cos(math.pi * q / 14), c[2] + up * .050 * math.sin(math.pi * q / 14)) for q in range(15)]
                r_ = [.003 + .0035 * math.sin(math.pi * q / 14) for q in range(15)]
                self.eyes.append(self._tube("lid", P, r_, lid))
        # 胸鰭：短而寬的槳
        self.fl = []
        for s in (-1, 1):
            o = foil("flipper", [((-s * .30, 1.05, .26), (-s * .30, -1.10, .26), 1.25), ((s * .02, .74, .08), (s * .02, -.80, .08), .98), ((s * .34, .47, -.10), (s * .30, -.60, -.10), .62), ((s * .85, .22, -.30), (s * .74, -.64, -.30), .38),
                                 ((s * 1.20, -.04, -.47), (s * 1.06, -.74, -.46), .22), ((s * 1.40, -.30, -.55), (s * 1.28, -.70, -.54), .10), ((s * 1.47, -.50, -.58), (s * 1.44, -.60, -.58), .02)], skin, self.root)
            self._plain(o)
            self.fl.append((s, o, self._co(o)))
        # 尾鰭：中間有缺口的三角，後緣微彎
        half = [(.0, .50, -.50, .50), (.20, .47, -.62, .52), (.50, .35, -.74, .48), (.95, .10, -.80, .40), (1.45, -.22, -.86, .27), (1.95, -.56, -.95, .15), (2.26, -.84, -1.03, .06), (2.38, -1.0, -1.07, .012)]
        st = [((q * x_, le - 6.72, .10), (q * x_, te - 6.72, .10), h) for q, H in ((-1, half[:0:-1]), (1, half)) for x_, le, te, h in H]
        o = foil("fluke", st, skin, self.root, 56, 16)              # 左右一整片，中段厚，尾柄攤平後埋進去
        self._plain(o, 14)
        self.fluke = [o]
        self.b = Bender([self.body, self.jaw, self.gum, self.teeth, *self.eyes, *self.fluke], 1.2, -7.)
        self.update(0)

    def _tube(self, name, P, rad, mat, seg=12):
        P = [Vector(p) for p in P]
        V, F = [], []
        for i, p in enumerate(P):
            q = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).to_track_quat("Z", "X").to_matrix()
            V += [tuple(p + q @ Vector((rad[i] * math.cos(TAU * k / seg), rad[i] * math.sin(TAU * k / seg), 0))) for k in range(seg)]
        F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(P) - 1) for k in range(seg)]
        o = mesh(name, V, F, mat, self.root)
        self._plain(o)
        return o

    @staticmethod
    def _co(o):
        V = np.empty(len(o.data.vertices) * 3, "f")
        o.data.vertices.foreach_get("co", V)
        return V.reshape(-1, 3).astype(float)

    def _plain(self, o, seed=0):
        V = self._co(o)
        for nm in ("pale", "scar", "shade"):
            paint_attr(o, nm, np.zeros(len(V)))

    def update(self, t):
        """尾巴上下擺：波往後傳、越往尾端越大；每兩拍出力一次、滑一段（出力大小平滑變化，不會突然停）。"""
        ph = t * self.freq
        effort = .72 + .28 * math.sin(TAU * ph / 4 + .6)
        amp = lambda d: .030 + .050 * smooth(d, -5., 3.) + .36 * smooth(d, .3, 8.) ** 1.2
        slope = lambda d: effort * amp(d) * np.sin(TAU * (ph - d / 17.))
        side = lambda d: .035 * math.sin(t * .31) * smooth(d, -3, 6)
        fluke_a = effort * .42 * math.sin(TAU * (ph - 8.2 / 17. - .22))       # 尾鰭自己的角度再慢約 1/4 拍

        def extra(o, V):
            if o in self.fluke:
                W = V.copy()
                y0 = -6.30
                dy, dz = V[:, 1] - y0, V[:, 2] - .10
                tip = (np.abs(V[:, 0]) / 2.36) ** 2
                a = fluke_a - .22 * effort * math.cos(TAU * (ph - 8.2 / 17. - .10)) * tip   # 尾尖被水壓得慢一點，會上下翹
                W[:, 1], W[:, 2] = y0 + dy * np.cos(a) + dz * np.sin(a), .10 - dy * np.sin(a) + dz * np.cos(a)
                W[:, 2] += .20 * tip * -effort * math.cos(TAU * (ph - 8.2 / 17. - .05))
                return W
            if o in (self.jaw, self.gum, self.teeth):                          # 下顎微張、慢慢呼吸般開合
                a = -(.035 + .022 * math.sin(t * .8))
                W = V.copy()
                dy, dz = V[:, 1] - 2.9, V[:, 2] + .8
                W[:, 1], W[:, 2] = 2.9 + dy * math.cos(a) - dz * math.sin(a), -.8 + dy * math.sin(a) + dz * math.cos(a)
                return W
            if o is self.body:
                k = smooth(-V[:, 1], 5.9, 6.9)
                a, W = fluke_a * k, V.copy()
                dy, dz = V[:, 1] + 6.30, V[:, 2] - .10
                m = V[:, 1] < -5.9
                W[m, 1], W[m, 2] = (-6.30 + dy * np.cos(a) + dz * np.sin(a))[m], (.10 - dy * np.sin(a) + dz * np.cos(a))[m]
                return W
            return V
        self.b.apply(slope, extra, side)
        for s, o, V in self.fl:                                                # 胸鰭：貼身、慢慢調角度
            a, tw = .32 + .17 * math.sin(TAU * ph + .35 * s - .6), .16 + .26 * math.sin(TAU * ph + .9 + .3 * s)
            x, y, z = V.T
            y, z = y * math.cos(tw) - z * math.sin(tw), y * math.sin(tw) + z * math.cos(tw)
            x, z = x * math.cos(a) + s * z * math.sin(a), -s * x * math.sin(a) + z * math.cos(a)
            o.data.vertices.foreach_set("co", np.stack([x + s * 1.06, y + 1.22, z - .74], -1).astype("f").ravel())
            o.data.update()


class BeakedWhale:
    """柯氏喙鯨，約 6 公尺：雪茄形身體、短喙、下彎的嘴角、背鰭在後三分之一、雄鯨頭頸灰白、滿身長刮痕和圓形咬痕、尾鰭中間沒有缺口。"""
    L, freq = 6., .34

    def __init__(self, parent=None, seed=9):
        self.root = bpy.data.objects.new("beaked_whale", None)
        bpy.context.scene.collection.objects.link(self.root)
        self.root.parent = parent
        rng = random.Random(seed)
        lines = [(rng.choice((-1, 1)), rng.uniform(-2.2, 2.3), rng.uniform(-.35, .6), rng.gauss(.1, .45), rng.uniform(.3, 1.5), rng.uniform(-.10, .10), rng.uniform(.45, 1), rng.choice((1, 2, 2))) for _ in range(75)]
        bites = [(rng.choice((-1, 1)), rng.uniform(-2.4, 1.6), rng.uniform(-.5, .35), rng.uniform(.018, .034), rng.uniform(.5, 1)) for _ in range(46)]

        def draw(Y, Z, side):
            A = np.zeros_like(Y)
            wob = .006 * np.sin(Y * 13 + Z * 7)
            brk = .5 + .5 * np.sin(Y * 27 + 3 * np.sin(Z * 21)) * np.sin(Z * 33 + Y * 11)
            for k, (sd, a, b, th, ln, bend, amt, n) in enumerate(lines):
                if sd == side:
                    wd = .0018 + .0045 * (k * .618 % 1) ** 2
                    for q in range(n):                              # 雄鯨兩顆牙，所以刮痕常是平行兩條
                        dy, dz = Y - a, Z - b - q * .032 + wob
                        u, v = dy * math.cos(th) + dz * math.sin(th), -dy * math.sin(th) + dz * math.cos(th) + bend * dy ** 2
                        g = u / ln + .5
                        A = np.maximum(A, np.exp(-(v / wd) ** 2) * smooth(g, 0, .2) * smooth(-g, -1, -.6) * amt ** 1.7 * np.clip(brk + .45, 0, 1))
            for k, (sd, a, b, r0, amt) in enumerate(bites):         # 雪茄鮫咬的橢圓疤：中間淡、邊緣糊
                if sd == side:
                    an = np.arctan2(Z - b, Y - a)
                    d = np.hypot((Y - a) * .75, Z - b) / (r0 * (1 + .1 * np.sin(3 * an + k)))
                    A = np.maximum(A, smooth(-d, -1.15, -.75) * amt * (.55 + .45 * smooth(d, .3, .9)))
            return A
        skin = whale_skin("beaked_skin", (.040, .034, .030), (.110, .092, .080), (.27, .245, .215), .8, marks=side_marks("beaked_marks", 6.2, -3.1, 1.7, -.8, draw))
        ys = [-2.75, -2.5, -2.05, -1.4, -.6, .2, 1.0, 1.55, 1.95, 2.25, 2.38, 2.50, 2.63, 2.80]
        rx = [.33, .145, .145, .29, .49, .58, .53, .43, .37, .32, .275, .23, .185, .155]
        rt = [.030, .088, .17, .32, .47, .53, .47, .40, .37, .345, .30, .235, .160, .105]
        rb = [.030, .094, .20, .37, .55, .62, .56, .46, .39, .325, .27, .215, .165, .13]
        cz = [.04, .04, .03, .01, 0, 0, 0, -.01, -.02, -.035, -.06, -.085, -.095, -.09]
        fx, ft, fb, fc = (curve(ys, v) for v in (rx, rt, rb, cz))

        def sec(Y, A):
            nose = (1 - np.clip((Y - 2.64) / .16, 0, .9999) ** 2.2) ** (1 / 2.2)
            x, z = superellipse(A, fx(Y) * nose, ft(Y) * nose, fb(Y) * nose, .95 + 1.1 * smooth(Y, -2.75, -2.15))
            return x, z + fc(Y)

        def relief(V, A):
            y, z, side = V[..., 1], V[..., 2], np.abs(np.cos(A))
            P = V.reshape(-1, 3)
            r = .008 * fbm(P, 2.3, 3).reshape(y.shape) * smooth(y, -2.6, -1.6) * smooth(-y, -2.4, -1.8)
            r += .0018 * fbm(P, 20., 4, 3).reshape(y.shape)
            ml = -.118 + .060 * smooth(-y, -2.72, -2.42) - .018 * smooth(-y, -2.36, -2.26)          # 嘴線：往後微微上彎再下垂
            lip = smooth(y, 2.28, 2.36) * smooth(-y, -2.79, -2.74)
            r -= .022 * np.exp(-((z - ml) / .010) ** 2) * lip
            r += .008 * np.exp(-((z - ml + .028) / .022) ** 2) * lip
            d = np.sqrt(((y - 1.93) / .11) ** 2 + ((z + .075) / .075) ** 2)                      # 眼窩
            r += (.016 * np.exp(-((d - 1) / .4) ** 2) - .028 * np.exp(-(d / .6) ** 2)) * side
            for s in (-1, 1):                                                                    # 喉部兩道 V 形溝
                r -= .022 * np.exp(-((V[..., 0] - s * (.055 + .16 * (2.42 - y))) / .012) ** 2) * .5 * smooth(-np.sin(A), .3, .7) * smooth(y, 1.72, 1.95) * smooth(-y, -2.42, -2.32)
            c = np.sqrt(((y - 2.02 + .5 * V[..., 0] ** 2 / .05) / .022) ** 2 + (V[..., 0] / .10) ** 2)      # 新月形噴氣孔
            r -= .012 * np.exp(-(c / .8) ** 2) * smooth(np.sin(A), .5, .8)
            r += fillet(V, (1.02, -.33), .17, .060, .11) * side * smooth(np.abs(V[..., 0]), .1, .25)
            r += .035 * np.exp(-(np.abs(V[..., 0]) / .055) ** 1.6) * smooth(y, -1.45, -1.05) * smooth(-y, .45, .85) * smooth(np.sin(A), .5, .9)
            return r
        y = np.concatenate([np.linspace(-2.75, 2.64, 420), 2.64 + .1599 * np.sin(np.linspace(0, math.pi / 2, 24))[1:]])
        self.body = loft("beaked_body", y, sec, skin, self.root, 200, relief)
        co = SpermWhale._co
        self._co = co
        V = co(self.body)
        x, yy, z = V.T
        head = smooth(yy + .55 * z + .10 * fbm(V, 4, 31), 1.35, 2.25)                            # 雄鯨灰白的頭和上背
        back = smooth(z + .07 * fbm(V, 3.2, 32), .22, .52) * smooth(yy, -.4, 1.6) * .75
        paint_attr(self.body, "pale", np.maximum(head * .92, back) * (.50 + .50 * smooth(fbm(V, 9, 33), -.5, .5)))
        paint_attr(self.body, "scar", smooth(fbm(V, 7, 34), .62, .9) * smooth(-z, .1, .4) * .35)
        eyd = np.sqrt(((yy - 1.93) / .085) ** 2 + ((z + .075) / .058) ** 2)
        paint_attr(self.body, "shade", np.exp(-eyd ** 2) * .85)
        eye, tooth = simple("beaked_eye", (.004, .004, .005), .10, .6), simple("beaked_tooth", (.70, .64, .50), .35, .3)
        self.bits = []
        for s in (-1, 1):
            c = np.array([on_skin(self.body, s, 1.93, -.075) - s * .009, 1.93, -.075])
            u, v = np.meshgrid(np.linspace(0, math.pi, 15), np.linspace(0, TAU, 24, endpoint=False), indexing="ij")
            S = np.stack([np.sin(u) * np.cos(v), np.cos(u), np.sin(u) * np.sin(v)], -1).reshape(-1, 3)
            F = [(i * 24 + j, i * 24 + (j + 1) % 24, (i + 1) * 24 + (j + 1) % 24, (i + 1) * 24 + j) for i in range(14) for j in range(24)]
            self.bits.append(mesh("eye", c + S * [.020, .027, .022], F, eye, self.root))
            for up in (-1, 1):
                P = [(c[0] + s * .014 * math.sin(math.pi * q / 14), c[1] + .050 * math.cos(math.pi * q / 14), c[2] + up * .0185 * math.sin(math.pi * q / 14)) for q in range(15)]
                self.bits.append(SpermWhale._tube(self, "lid", P, [.003 + .0035 * math.sin(math.pi * q / 14) for q in range(15)], skin))
            t0 = Vector((s * .040, 2.755, -.135))                                                # 下顎尖端兩顆外露的牙
            self.bits.append(SpermWhale._tube(self, "tusk", [t0 + Vector((s * .004 * q, .009 * q, .012 * q)) for q in range(6)], [.013, .0125, .011, .0088, .0055, .001], tooth))
        dors = [((0, -.40, .30), (0, -1.36, .20), .36), ((0, -.68, .43), (0, -1.20, .36), .20), ((0, -.86, .52), (0, -1.17, .46), .115), ((0, -1.01, .59), (0, -1.19, .55), .055), ((0, -1.12, .625), (0, -1.21, .605), .024), ((0, -1.20, .64), (0, -1.235, .633), .006)]
        self.dorsal = foil("dorsal", dors, skin, self.root, 48, 14)
        self._plain(self.dorsal)
        half = [(.0, .22, -.26, .20), (.10, .205, -.265, .21), (.26, .13, -.27, .185), (.48, -.01, -.28, .145), (.70, -.17, -.32, .085), (.88, -.31, -.38, .035), (.95, -.38, -.405, .006)]
        st = [((q * x_, le - 2.62, .04), (q * x_, te - 2.62, .04), h) for q, H in ((-1, half[:0:-1]), (1, half)) for x_, le, te, h in H]
        o = foil("fluke", st, skin, self.root, 52, 14)
        self._plain(o)
        self.fluke = [o]
        self.fl = []
        for s in (-1, 1):
            o = foil("flipper", [((-s * .12, .20, .09), (-s * .12, -.22, .09), .26), ((s * .02, .16, .02), (s * .02, -.18, .02), .21), ((s * .16, .09, -.05), (s * .15, -.17, -.05), .14), ((s * .36, -.04, -.15), (s * .32, -.24, -.14), .085),
                                 ((s * .50, -.20, -.22), (s * .47, -.30, -.21), .035), ((s * .555, -.29, -.245), (s * .545, -.32, -.243), .006)], skin, self.root)
            self._plain(o)
            self.fl.append((s, o, co(o)))
        self.b = Bender([self.body, self.dorsal, *self.bits, *self.fluke], .5, -2.7)
        self.update(0)

    def _plain(self, o, seed=0):
        for nm in ("pale", "scar", "shade"):
            paint_attr(o, nm, np.zeros(len(o.data.vertices)))

    def update(self, t):
        ph = t * self.freq
        effort = .74 + .26 * math.sin(TAU * ph / 4 + 1.1)
        W_ = 7.0                                                    # 波長（公尺）
        amp = lambda d: .028 + .055 * smooth(d, -2., 1.2) + .42 * smooth(d, .2, 3.3) ** 1.2
        slope = lambda d: effort * amp(d) * np.sin(TAU * (ph - d / W_))
        side = lambda d: .04 * math.sin(t * .43 + 1) * smooth(d, -1.2, 2.4)
        yf = -2.42
        fa = effort * .50 * math.sin(TAU * (ph - 3.1 / W_ - .22))

        def extra(o, V):
            if o in self.fluke or o is self.body:
                k = smooth(-V[:, 1], 2.24, 2.62) if o is self.body else 1.
                a, W = fa * k, V.copy()
                dy, dz = V[:, 1] - yf, V[:, 2] - .04
                m = V[:, 1] < -2.24 if o is self.body else np.ones(len(V), bool)
                W[m, 1], W[m, 2] = (yf + dy * np.cos(a) + dz * np.sin(a))[m], (.04 - dy * np.sin(a) + dz * np.cos(a))[m]
                if o is not self.body:
                    W[:, 2] -= .085 * (np.abs(V[:, 0]) / .95) ** 2 * effort * math.cos(TAU * (ph - 3.1 / W_ - .05))
                return W
            return V
        self.b.apply(slope, extra, side)
        for s, o, V in self.fl:
            a, tw = .42 + .16 * math.sin(TAU * ph + .35 * s - .6), .14 + .24 * math.sin(TAU * ph + .9 + .3 * s)
            x, y, z = V.T
            y, z = y * math.cos(tw) - z * math.sin(tw), y * math.sin(tw) + z * math.cos(tw)
            x, z = x * math.cos(a) + s * z * math.sin(a), -s * x * math.sin(a) + z * math.cos(a)
            o.data.vertices.foreach_set("co", np.stack([x + s * .37, y + 1.18, z - .33], -1).astype("f").ravel())
            o.data.update()


def jelly_skin(name, col, deep, organ):
    """半透明的深海皮膚：次表面散射＋透出來的內臟和血色（讀頂點屬性 organ）、濕亮薄膜。"""
    k = Nodes(name)
    p = k.rest()
    c = k.mix(k.ramp(k.noise(p, 2.2, 6, .6), .32, .70), col, deep)
    a = k.N.new("ShaderNodeAttribute")
    a.attribute_name = "organ"
    c = k.mix(k.math("MULTIPLY", a.outputs["Fac"], .8), c, organ)
    vein = k.noise(p, 7.5, 7, .7, 1.4)                              # 細血管：雜訊等高線
    c = k.mix(k.math("MULTIPLY", k.ramp(k.math("ABSOLUTE", k.math("SUBTRACT", vein, .5)), .0, .016, 1, 0), .30), c, (.52, .13, .13))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Subsurface Weight"].default_value, k.b.inputs["Subsurface Scale"].default_value = .55, .16
    k.b.inputs["Subsurface Radius"].default_value = (1., .42, .34)
    k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, 12, 5), .3, .7, .24, .46))
    k.b.inputs["Coat Weight"].default_value, k.b.inputs["Coat Roughness"].default_value = .35, .12
    k.put(k.b.inputs["Normal"], k.bump(k.noise(p, 30, 5, .6), .14, .02))
    return k.m


def fin_skin(name, col, ray):
    """薄膜鰭：讀頂點屬性 ray（鰭條）、edge（靠邊緣越透明）。"""
    k = Nodes(name)
    A = {}
    for n in ("ray", "edge"):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = n
        A[n] = a.outputs["Fac"]
    k.put(k.b.inputs["Base Color"], k.mix(A["ray"], col, ray))
    k.put(k.b.inputs["Alpha"], k.math("ADD", k.ramp(A["edge"], 0., 1., .50, .08), k.math("MULTIPLY", A["ray"], .34), True))
    k.b.inputs["Roughness"].default_value = .3
    k.b.inputs["Coat Weight"].default_value = .3
    k.b.inputs["Subsurface Weight"].default_value = .3
    k.put(k.b.inputs["Normal"], k.bump(A["ray"], .5, .02))
    k.m.surface_render_method = "BLENDED"
    k.m.use_transparency_overlap = False
    return k.m


class Snailfish:
    """超深海獅子魚（擬獅子魚屬），真實約 20–25 公分，這裡放大 10 倍做，scale 還原。
    蝌蚪形：大而軟的頭、小黑眼、沒有鱗、粉白半透明；背鰭和臀鰭是一整條繞到尾端的薄膜；胸鰭扇形，下半有幾根游離的長鰭條。"""
    L, freq = 2.5, 1.1

    def __init__(self, parent=None, scale=1.):
        self.root = bpy.data.objects.new("snailfish", None)
        bpy.context.scene.collection.objects.link(self.root)
        self.root.parent, self.root.scale = parent, (scale,) * 3
        skin = jelly_skin("snail_skin", (.62, .43, .40), (.52, .30, .28), (.34, .055, .045))
        fin = fin_skin("snail_fin", (.78, .58, .55), (.90, .78, .74))
        ys = [-1.25, -1.0, -.6, -.2, .15, .45, .72, .95, 1.10, 1.20]
        rx = [.012, .024, .052, .095, .16, .225, .265, .26, .23, .185]
        rt = [.018, .040, .080, .135, .185, .225, .240, .225, .185, .14]
        rb = [.018, .040, .085, .155, .240, .285, .265, .220, .175, .135]
        cz = [.02, .02, .02, .01, 0, -.01, 0, 0, -.01, -.02]
        fx, ft, fb, fc = (curve(ys, v) for v in (rx, rt, rb, cz))

        def sec(Y, A):
            nose = (1 - np.clip((Y - 1.0) / .22, 0, .9999) ** 2.3) ** (1 / 2.3)
            x, z = superellipse(A, fx(Y) * nose, ft(Y) * nose, fb(Y) * nose, 2.15)
            return x, z + fc(Y)

        def relief(V, A):
            y, z, side = V[..., 1], V[..., 2], np.abs(np.cos(A))
            P = V.reshape(-1, 3)
            r = .010 * fbm(P, 4.5, 51).reshape(y.shape) * smooth(y, -.8, .2) + .0022 * fbm(P, 26, 52, 3).reshape(y.shape)
            m = -.070 - .22 * np.maximum(1.12 - y, 0)                                                 # 寬嘴，往後往下
            lp = smooth(y, .93, .99)
            r += (-.022 * np.exp(-((z - m) / .008) ** 2) + .007 * np.exp(-((np.abs(z - m) - .022) / .014) ** 2)) * lp
            r += .012 * np.exp(-(((y - .88) / .075) ** 2 + ((z - .085) / .06) ** 2)) * side              # 眼上的軟包
            r -= .014 * np.exp(-((y - .47 - .10 * np.cos(z * 7)) / .018) ** 2) * side * smooth(-np.abs(z + .02), -.22, -.12)      # 鰓裂
            for s in (-1, 1):
                r += .020 * np.exp(-(((y - 1.10) / .022) ** 2 + ((V[..., 0] - s * .085) / .022) ** 2 + ((z - .10) / .035) ** 2))      # 管狀鼻孔
            for k in range(7):                                                                          # 頭側感覺孔
                yy, zz = .62 + .075 * k, -.13 - .02 * math.sin(k * .9)
                r -= .012 * np.exp(-(((y - yy) / .011) ** 2 + ((z - zz) / .011) ** 2)) * side
            return r
        y = np.concatenate([np.linspace(-1.25, 1.0, 330), 1.0 + .2199 * np.sin(np.linspace(0, math.pi / 2, 60))[1:]])
        self.body = loft("snail_body", y, sec, skin, self.root, 180, relief)
        V = self._co(self.body)
        x, yy, z = V.T
        gut = np.exp(-(((yy - .28) / .24) ** 2 + ((z + .16) / .15) ** 2) ** 1.5)                        # 透出來的肝和腸
        gill = np.exp(-(((yy - .54) / .055) ** 2 + ((z + .02) / .15) ** 2)) * .8
        spine = np.exp(-((z - .03) / .016) ** 2) * smooth(-yy, -.1, .3) * (.45 + .35 * np.cos(yy * 95)) * .5
        paint_attr(self.body, "organ", np.maximum(np.maximum(gut * (.75 + .25 * fbm(V, 9, 53)), gill), spine))
        eye, ring = simple("snail_eye", (.006, .006, .008), .04, 1.), simple("snail_ring", (.10, .075, .08), .25, .5)
        self.bits = []
        for s in (-1, 1):
            c = np.array([on_skin(self.body, s, .88, .085) - s * .010, .88, .085])
            for mat, rr, off in ((ring, .027, 0.), (eye, .0235, .0052)):
                u, v = np.meshgrid(np.linspace(0, math.pi, 17), np.linspace(0, TAU, 28, endpoint=False), indexing="ij")
                Sp = np.stack([np.sin(u) * np.cos(v), np.cos(u), np.sin(u) * np.sin(v)], -1).reshape(-1, 3)
                F = [(i * 28 + j, i * 28 + (j + 1) % 28, (i + 1) * 28 + (j + 1) % 28, (i + 1) * 28 + j) for i in range(16) for j in range(28)]
                self.bits.append(mesh("eye", c + [s * off, 0, 0] + Sp * rr, F, mat, self.root))
        # 背鰭＋臀鰭：從背上起，繞過尾端
        self.rib = []
        for up in (1, -1):
            n, m = 260, 14
            yb = np.linspace(.42 if up > 0 else .02, -1.27, n)
            u = np.linspace(0, 1, n)
            h = .135 * smooth(u, 0, .22) * (1 - .55 * smooth(u, .55, 1.)) + .008
            base = np.where(up > 0, ft(yb), -fb(yb)) + fc(yb) - up * .02
            G = np.zeros((n, m, 3))
            for j in range(m):
                q = j / (m - 1)
                G[:, j, 1] = yb - q * h * (.55 + .9 * smooth(u, .9, 1.))                             # 鰭條往後斜
                G[:, j, 2] = base + up * q * h * (1 + .035 * np.sin(u * 130))
            o = self._sheet("ribbon", G, fin, np.cos(u * 62 * TAU)[:, None].repeat(m, 1))
            self.rib.append((o, G.reshape(-1, 3), np.tile(np.linspace(0, 1, m), n), np.repeat(u, m)))
        # 胸鰭：上半圓扇、下半游離鰭條
        self.pec = []
        for s in (-1, 1):
            n, m = 120, 22
            a = np.linspace(math.radians(62), math.radians(-78), n)
            u = np.linspace(0, 1, n)
            lobe = .34 * (1 - .52 * np.exp(-((u - .66) / .12) ** 2)) * (.80 + .20 * np.sin(math.pi * u)) * (1 + .05 * np.cos(u * 21 * TAU))
            q = np.linspace(0, 1, m)
            G = np.stack([np.zeros((n, m)), -np.cos(a)[:, None] * lobe[:, None] * q, np.sin(a)[:, None] * (.10 + lobe[:, None] * q)], -1)
            o = self._sheet("pectoral", G, fin, np.cos(u * 21 * TAU)[:, None].repeat(m, 1))
            self.pec.append((s, o, G.reshape(-1, 3), np.tile(q, n), np.repeat(u, m)))
        self.b = Bender([self.body, *self.bits], .55, -1.25)
        self.update(0)

    _co = staticmethod(SpermWhale._co)

    def _sheet(self, name, G, mat, ray):
        n, m = G.shape[:2]
        o = mesh(name, G.reshape(-1, 3), [(i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j) for i in range(n - 1) for j in range(m - 1)], mat, self.root)
        q = np.tile(np.linspace(0, 1, m), n)
        paint_attr(o, "ray", smooth(ray.ravel(), .35, .95) * (1 - .4 * q))
        paint_attr(o, "edge", q)
        return o

    def update(self, t):
        ph = t * self.freq
        effort = .66 + .34 * math.sin(TAU * ph / 5)                                                     # 踢幾下、滑一段
        W_ = 2.3
        amp = lambda d: .05 + .10 * smooth(d, -.5, .4) + .62 * smooth(d, .1, 1.9) ** 1.1
        side = lambda d: effort * amp(d) * np.sin(TAU * (ph - d / W_))
        lift = lambda d: .035 * math.sin(t * .9) * smooth(d, -.6, 1.)
        self.b.items = self.b.items[:1 + len(self.bits)]
        for o, G, q, u in self.rib:                                                                     # 鰭邊比身體慢、會起波浪
            W = G.copy()
            W[:, 0] += .055 * q ** 1.5 * np.sin(TAU * (ph * 1.0 - u * 2.6) - 1.1) * smooth(u, 0, .1) - .05 * q * effort * np.sin(TAU * (ph - u * 1.5 / W_ - .16))
            self.b.items.append((o, W))
        for s, o, G, q, u in self.pec:                                                                  # 胸鰭：慢慢划，外緣慢半拍、鰭條各自飄
            f = .62 + .34 * np.sin(TAU * (ph * .5) - 1.5 * q - .8 * u + (0 if s > 0 else .5)) + .05 * np.sin(u * 40 + t * 2) * q
            r = np.hypot(G[:, 1], 0 * G[:, 1])
            W = G.copy()
            W[:, 0], W[:, 1] = s * (.215 + r * np.sin(f) + .05 * q * q), -r * np.cos(f) + .40
            W[:, 2] = G[:, 2] - .10
            self.b.items.append((o, W))
        self.b.apply(lift, None, side)


# ---------------------------------------------------------------- 水與試片
def ocean(depth_col=(.004, .022, .045), haze=46.):
    """水色：世界光＋每個材質乘上距離霧（和長片同一套，比真的體積霧快很多，近處仍保留對比）。"""
    sc = bpy.context.scene
    w = bpy.data.worlds.new("sea")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    tc, sp, mr, mx = N.new("ShaderNodeTexCoord"), N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeMapRange"), N.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    L.new(tc.outputs["Generated"], sp.inputs[0])
    L.new(sp.outputs[2], mr.inputs["Value"])
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -.5, .95
    mr.interpolation_type = "SMOOTHSTEP"
    S = [s for s in mx.inputs if s.type == "RGBA"]
    S[0].default_value, S[1].default_value = (*(c * .35 for c in depth_col), 1), (*(min(1, c * 5.5) for c in depth_col), 1)
    L.new(mr.outputs["Result"], mx.inputs[0])
    L.new(next(s for s in mx.outputs if s.type == "RGBA"), bg.inputs[0])
    bg.inputs[1].default_value = 1.
    for m in bpy.data.materials:
        if not m.use_nodes or m.get("sea"):
            continue
        m["sea"] = 1
        N, L = m.node_tree.nodes, m.node_tree.links
        out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
        if not out.inputs["Surface"].links:
            continue
        src = out.inputs["Surface"].links[0].from_socket
        cd, a, e, mix, em = N.new("ShaderNodeCameraData"), N.new("ShaderNodeMath"), N.new("ShaderNodeMath"), N.new("ShaderNodeMixShader"), N.new("ShaderNodeEmission")
        a.operation, e.operation = "DIVIDE", "EXPONENT"
        a.inputs[1].default_value = -haze
        L.new(cd.outputs["View Distance"], a.inputs[0])
        L.new(a.outputs[0], e.inputs[0])
        em.inputs[0].default_value = (*(c * 1.7 for c in depth_col), 1)
        L.new(e.outputs[0], mix.inputs[0])
        L.new(em.outputs[0], mix.inputs[1])
        L.new(src, mix.inputs[2])
        L.new(mix.outputs[0], out.inputs["Surface"])


def caustic_sun(energy=5., rot=(.35, .25, 0), col=(.75, .92, 1)):
    """頂光。"""
    d = bpy.data.lights.new("sun", "SUN")
    d.energy, d.color, d.angle = energy, col, .05
    o = bpy.data.objects.new("sun", d)
    bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = rot
    return o


def area(p, tgt, size, energy, col):
    d = bpy.data.lights.new("area", "AREA")
    d.energy, d.size, d.color = energy, size, col
    o = bpy.data.objects.new("area", d)
    bpy.context.scene.collection.objects.link(o)
    o.location = p
    o.rotation_euler = (Vector(tgt) - Vector(p)).to_track_quat("-Z", "Y").to_euler()
    return o


def snow(n, box, seed=3, r=.0055):
    """海雪：大小不一的碎屑，慢慢往上飄（鏡頭在下潛）。"""
    rng = np.random.default_rng(seed)
    P = rng.uniform(-1, 1, (n, 3)) * box
    R = r * rng.lognormal(0, .5, n)
    o4 = np.array([(1, 0, -.6), (-.6, .9, -.4), (-.5, -.8, -.5), (0, .1, 1)])
    V = (P[:, None] + o4[None] * R[:, None, None]).reshape(-1, 3)
    F = [tuple(i * 4 + k for k in f) for i in range(n) for f in ((0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3))]
    m = simple("snow", (.20, .25, .27), .95)
    next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED").inputs["Emission Strength"].default_value = .0
    return mesh("snow", V, F, m, rest=False)


def _demo(which, out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    a = globals()[which]()
    k = a.L
    snow(2600, np.array([.93, 1.07, .6]) * k, r=.00037 * k)
    ocean((.006, .034, .062), 4 * k)
    caustic_sun(1.5, (.30, .42, 0))
    area((k * .75, k * .75, k * .35), (0, k * .2, 0), k * .35, 34 * k * k, (.80, .93, 1))       # 主光：鏡頭側前上方
    area((-k * .5, -k * .3, k * .55), (0, 0, 0), k * .3, 15 * k * k, (.30, .62, 1))            # 藍色輪廓光
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 32 if mode == "still" else 16
    sc.eevee.use_raytracing = True
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def look(p, tgt, lens):
        cam.location, cam.data.lens = [c * k for c in p], lens
        cam.rotation_euler = (Vector([c * k for c in tgt]) - cam.location).to_track_quat("-Z", "Y").to_euler()

    def shot(name):
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
    if mode == "still":
        a.update(1.3)
        for i, v in enumerate((((1.15, .60, .08), (0, 0, 0), 38), ((.62, .80, -.04), (0, .32, 0), 42), ((.62, -.95, .30), (0, -.18, 0), 38), ((.34, .34, -.02), (.05, .23, -.035), 45))):
            look(*v)
            shot(f"s{i}.png")
    else:
        look((1.25, .22, .10), (0, -.02, 0), 37)
        for i in range(9):
            a.update(i / 8 / a.freq)
            shot(f"m{i}.png")
    print("TRIS", sum(len(o.data.polygons) * 2 for o in sc.objects if o.type == "MESH"))


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    _demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
