"""太空船（硬表面＋真的有皺褶的隔熱毯）。長片直接 import：
    import craft_space as X; a = X.LunarModule(parent=None); a.update(t)      # 原點＝腳墊底、單位公尺、+Y 是正面（梯子）
試片：blender -b --factory-startup -noaudio -P craft_space.py -- LunarModule 輸出資料夾 [still|motion] [寬]

隔熱毯做法（2026-12-26）：Ryan King「Procedural Foil Material」（皺褶分大小兩層）、Interactiv「Realistic Gold Foil」（鋁箔像鏡子，漸層燈比貼圖重要）
兩支教學都只用凹凸貼圖，近景輪廓是平的；這裡把大皺褶做成真的折面（blanket），細皺褶才用凹凸，環境用 studio_world 的漸層燈片給它反射。
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_subs as B  # noqa: E402
from craft_station import bar, block, drum  # noqa: E402

TAU = C.TAU


# ---------------------------------------------------------------- 皺褶
def crumple(P, cell=.22, seed=0, slope=1.):
    """揉過的鋁箔：好幾個方向的三角波相加 → 每一塊都是真正的平面、折線銳利（山折谷折都有）。
    波長和相位用很低頻的雜訊慢慢變，折線就不會平行又等距。P＝(n, 2) 公尺，回傳高度（約 ±cell×.12）。
    第一版用「取最高的拋物面」，每塊都是圓的，看起來像熔化的金屬（2026-12-26）。"""
    P = np.asarray(P, float)
    rng = np.random.default_rng(seed)
    h = np.zeros(len(P))
    Z = np.zeros(len(P))
    for k, (lam, a) in enumerate(((2.3, .42), (1.45, .34), (1.0, .25), (.66, .16), (.43, .10), (.27, .055))):
        for m in range(3):
            t = rng.uniform(0, math.pi)
            d = np.array([math.cos(t), math.sin(t)])
            Q = np.c_[P / cell * (.30 / lam), Z + rng.uniform(0, 99)]
            w = S.fbm(Q, 1., int(rng.integers(1e6)), 2)
            g = S.fbm(Q + 31., .8, int(rng.integers(1e6)), 1)                     # 這個方向的折痕在這裡強不強
            x = (P @ d) / (cell * lam) + w * .55 + rng.uniform(0, 1)
            tri = 1 - 4 * np.abs(x - np.floor(x) - .5)
            h += a * tri * np.clip(.55 + 1.1 * g, .08, 1.25)
    return h * cell * .165 * slope


def _patch(poly, step, amp, cell, seed, lift, inset, pillow, calm=0.):
    """一片平面多邊形 → 有皺褶的細網格。邊緣釘住，中間鼓起一點。"""
    P = [Vector(p) for p in poly]
    c = sum(P, Vector()) / len(P)
    n = Vector()
    for a, b in zip(P, P[1:] + P[:1]):
        n += (a - c).cross(b - c)
    n.normalize()
    u = (P[1] - P[0]).normalized()
    v = n.cross(u)
    uv = np.array([((p - c).dot(u), (p - c).dot(v)) for p in P])
    m = len(uv)
    E = np.roll(uv, -1, 0) - uv
    L = np.linalg.norm(E, axis=1)
    N2 = np.stack([-E[:, 1], E[:, 0]], 1) / L[:, None]                    # 往內
    if inset:                                                             # 每條邊往內縮，留出黑縫
        off = [(uv[i] + N2[i] * inset, E[i]) for i in range(m)]
        new = []
        for i in range(m):
            (p, d), (q, e) = off[i - 1], off[i]
            den = d[0] * e[1] - d[1] * e[0]
            s = ((q - p)[0] * e[1] - (q - p)[1] * e[0]) / den if abs(den) > 1e-9 else 0
            new.append(p + d * s)
        uv = np.array(new)
        E = np.roll(uv, -1, 0) - uv
        L = np.linalg.norm(E, axis=1)
    rim = []
    for i in range(m):
        k = max(1, int(round(L[i] / step)))
        rim += [uv[i] + E[i] * j / k for j in range(k)]
    lo, hi = uv.min(0), uv.max(0)
    rng = np.random.default_rng(seed)
    gx, gy = np.meshgrid(np.arange(lo[0], hi[0], step), np.arange(lo[1], hi[1], step * .866))
    gx[1::2] += step / 2
    G = np.stack([gx.ravel(), gy.ravel()], 1) + rng.uniform(-.18, .18, (gx.size, 2)) * step

    def edge(Q):
        return np.min(np.stack([(Q - uv[i]) @ N2[i] for i in range(m)]), 0)
    G = G[edge(G) > step * .55]
    A = np.concatenate([np.array(rim), G])
    r = len(rim)
    vo, _, fo, *_ = delaunay_2d_cdt([Vector(p) for p in A], [], [list(range(r))], 1, 1e-6)
    A = np.array([tuple(p) for p in vo])
    d = edge(A)
    pin = S.smooth(d, 0, .055)
    big = S.smooth(d, 0, .35 * min(L.min(), .8))
    mid = 1 - calm * S.smooth(d, .03, cell * 1.3)                          # calm：皺褶集中在邊緣和固定點，中間平順（評審：整片碎皺像豹紋）
    q0 = rng.uniform(-50, 50, 2)
    h = lift + pin * (crumple(A + q0, cell, seed) * amp * mid + calm * .45 * amp * crumple(A + q0, cell * 3.2, seed + 3)) + pillow * big
    h = np.maximum(h, lift * .3)
    V = np.array(c)[None] + A[:, :1] * np.array(u)[None] + A[:, 1:] * np.array(v)[None] + h[:, None] * np.array(n)[None]
    return V, [tuple(f) for f in fo], n


def blanket(name, polys, mats, parent, step=.022, amp=1., cell=.22, lift=.012, inset=.006, pillow=.012, seed=1, backing=None, calm=0.):
    """一批隔熱毯。polys＝[(多邊形頂點（從外面看逆時針）, 材質編號)]，全部做成一個網格。backing＝縫底下的黑底材質。"""
    V, F, M, n0 = [], [], [], 0
    for i, (poly, mi) in enumerate(polys):
        v, f, _ = _patch(poly, step, amp, cell, seed + i, lift, inset, pillow, calm)
        V.append(v)
        F += [tuple(k + n0 for k in t) for t in f]
        M += [mi] * len(f)
        n0 += len(v)
    o = S.mesh(name, np.concatenate(V), F, mats[0], parent, rest=False)
    for m in mats[1:]:
        o.data.materials.append(m)
    o.data.polygons.foreach_set("material_index", M)
    o.data.set_sharp_from_angle(angle=math.radians(11))
    if backing:
        W, G = [], []
        for poly, _ in polys:                                             # 黑底往內退：多邊形不完全平時才不會戳出來
            P = [Vector(p) for p in poly]
            c = sum(P, Vector()) / len(P)
            m = sum(((a - c).cross(b - c) for a, b in zip(P, P[1:] + P[:1])), Vector()).normalized()
            G.append(tuple(range(len(W), len(W) + len(P))))
            W += [tuple(p - m * .030) for p in P]
        S.mesh(name + "_back", W, G, backing, parent, rest=False)
    return o


def hull(points):
    """凸多面體的外皮：回傳 [(頂點清單（外面看逆時針）, 法線)]，同一平面的三角形合成一片。"""
    bm = bmesh.new()
    for p in points:
        bm.verts.new(p)
    r = bmesh.ops.convex_hull(bm, input=list(bm.verts))
    bmesh.ops.delete(bm, geom=list({v for v in r["geom_interior"] + r["geom_unused"] if isinstance(v, bmesh.types.BMVert)}), context="VERTS")
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(4), verts=list(bm.verts), edges=list(bm.edges))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    out = [([tuple(v.co) for v in f.verts], f.normal.copy()) for f in bm.faces]
    bm.free()
    return out


def split(poly, n, size, rng):
    """把太大的板切成幾片（沿板子自己的長短軸，每刀位置有一點不規則）。"""
    P = [Vector(p) for p in poly]
    k = max(range(len(P)), key=lambda i: (P[(i + 1) % len(P)] - P[i]).length)
    u = (P[(k + 1) % len(P)] - P[k]).normalized()
    for ax in (u, n.cross(u)):
        d = [p.dot(ax) for p in P]
        if max(d) - min(d) > size:
            c = min(d) + (max(d) - min(d)) * rng.uniform(.40, .60)
            A, B_ = [], []
            for i, p in enumerate(P):
                q = P[(i + 1) % len(P)]
                a, b = p.dot(ax) - c, q.dot(ax) - c
                (A if a <= 0 else B_).append(p)
                if a * b < 0:
                    m = p + (q - p) * (a / (a - b))
                    A.append(m)
                    B_.append(m)
            if min(len(A), len(B_)) >= 3:
                return split(A, n, size, rng) + split(B_, n, size, rng)
    return [[tuple(p) for p in P]]


def tape(name, polys, w, mat, parent, lift=.016, seed=3):
    """沿著每片邊緣貼的膠帶：細長、微皺，蓋在縫上。"""
    out, seen = [], set()
    rng = random.Random(seed)
    for poly, n in polys:
        P = [Vector(p) for p in poly]
        for a, b in zip(P, P[1:] + P[:1]):
            key = tuple(sorted((tuple(round(x, 2) for x in a), tuple(round(x, 2) for x in b))))
            if key in seen or (b - a).length < .18:
                continue
            seen.add(key)
            d = (b - a).normalized()
            s = n.cross(d) * w
            e = n * lift
            g = d * rng.uniform(.0, .03)
            out.append(([a + e + g, b + e - g, b + e - g + s, a + e + g + s], 0))
    return blanket(name, out, [mat], parent, step=.02, amp=.18, cell=.06, lift=.002, inset=0, pillow=.001, seed=seed)


def wrap(name, L, r, mat, parent, seed=0, seg=26, amp=1.):
    """包著鋁箔的支柱：沿 +Z 長 L，半徑隨皺褶起伏，每隔一段用帶子紮緊。"""
    n = max(8, int(L / .010))
    z = np.linspace(0, L, n)
    a = np.linspace(0, TAU, seg, endpoint=False)
    Z, A = np.meshgrid(z, a, indexing="ij")
    p = np.c_[(A * r * 1.0).ravel(), Z.ravel()]
    # 圓周方向接得起來：兩份交叉淡入
    f = A.ravel() / TAU
    h = crumple(p, .060, seed) * (1 - S.smooth(f, .8, 1)) + crumple(p - np.array([TAU * r, 0]), .060, seed) * S.smooth(f, .8, 1)
    tie = np.zeros(n)
    c, rg = .10, random.Random(seed)
    while c < L:                                                          # 束帶間距不規則，才不像串珠
        tie = np.maximum(tie, rg.uniform(.3, 1) * np.exp(-((z - c) / .014) ** 2))
        c += rg.uniform(.16, .46)
    R = r * (1.08 + np.clip(h * .85 * amp / r, -.055, .085).reshape(Z.shape)) * (1 - .05 * tie[:, None])
    V = np.stack([R * np.cos(A), R * np.sin(A), Z], -1).reshape(-1, 3)
    F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(n - 1) for k in range(seg)]
    F += [tuple(reversed(range(seg))), tuple(range((n - 1) * seg, n * seg))]
    o = S.mesh(name, V, F, mat, parent, rest=False)
    o.data.set_sharp_from_angle(angle=math.radians(16))
    return o


def link(o, a, b, L):
    """把沿 +Z、長 L 的零件擺到 a→b（伸縮支柱：每格重擺）。"""
    a, b = Vector(a), Vector(b)
    d = b - a
    o.matrix_local = Matrix.Translation(a) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Diagonal((1, 1, d.length / L, 1))


# ---------------------------------------------------------------- 材質
def foil_mat(name, a, b, rough=.17, fine=1., metal=1., dirt=.45, span=1.):
    """鋁箔：兩種深淺的底色、細皺褶兩層凹凸、粗糙度不均。a＝深、b＝淺。"""
    k = S.Nodes(name)
    tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    c = k.mix(k.ramp(k.noise(tc, 2.3, 4, .6, .4), .36, .66), a, b)
    k.put(k.b.inputs["Base Color"], k.mix(k.ramp(k.noise(tc, 11, 5, .65), .55, .78, 0, dirt), c, tuple(x * .45 for x in a)))
    k.b.inputs["Metallic"].default_value = metal
    k.put(k.b.inputs["Roughness"], k.ramp(k.noise(tc, 7, 5, .6), .3, .7, max(.05, rough - .07 * span), rough + .13 * span))
    n = k.bump(k.noise(tc, 34, 3, .55, .5), .08 * fine, .010)
    k.put(k.b.inputs["Normal"], k.bump(k.noise(tc, 95, 3, .5, .3), .05 * fine, .004, n))
    return k.m


def studio_world(sun, ground=(.21, .205, .20), star=1.):
    """太空的世界：鏡頭看到黑色星空；反射看到的是漸層燈片＋灰色月面（鋁箔像鏡子，四周全黑就只會是黑的）。"""
    sc = bpy.context.scene
    w = bpy.data.worlds.new("space")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    N.clear()
    out = N.new("ShaderNodeOutputWorld")
    tc = N.new("ShaderNodeTexCoord").outputs["Generated"]

    def mth(op, a, b=0.):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for s, v in zip(n.inputs, (a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                L.new(v, s)
            else:
                s.default_value = v
        return n.outputs[0]

    def ramp(v, a, z, lo, hi):
        n = N.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        L.new(v, n.inputs["Value"])
        for k, x in zip(("From Min", "From Max", "To Min", "To Max"), (a, z, lo, hi)):
            n.inputs[k].default_value = x
        return n.outputs["Result"]

    def dot(d):
        n = N.new("ShaderNodeVectorMath")
        n.operation = "DOT_PRODUCT"
        L.new(tc, n.inputs[0])
        n.inputs[1].default_value = Vector(d).normalized()
        return n.outputs["Value"]

    def bg(col, st):
        n = N.new("ShaderNodeBackground")
        n.inputs[0].default_value = (*col, 1)
        if isinstance(st, bpy.types.NodeSocket):
            L.new(st, n.inputs[1])
        else:
            n.inputs[1].default_value = st
        return n.outputs[0]

    def add(a, b):
        n = N.new("ShaderNodeAddShader")
        L.new(a, n.inputs[0])
        L.new(b, n.inputs[1])
        return n.outputs[0]
    s = Vector(sun).normalized()
    side = s.cross(Vector((0, 0, 1))).normalized()
    ref = bg(ground, ramp(dot((0, 0, -1)), -.02, .55, 0, .8))
    ref = add(ref, bg((1, .96, .90), ramp(dot(s), .74, .97, 0, 2.0)))
    ref = add(ref, bg((.55, .72, 1), ramp(dot(side + Vector((0, 0, .25))), .80, .97, 0, .45)))
    ref = add(ref, bg((.85, .90, 1), ramp(dot(-side * .8 - s * .5 + Vector((0, 0, .5))), .86, .98, 0, .55)))
    vor = N.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 170
    L.new(tc, vor.inputs["Vector"])
    wn = N.new("ShaderNodeSeparateColor")
    L.new(vor.outputs["Color"], wn.inputs[0])
    st = mth("MULTIPLY", ramp(vor.outputs["Distance"], .035, .10, 1, 0), mth("POWER", wn.outputs[0], 9.))
    cam = bg((.9, .94, 1), mth("MULTIPLY", st, 1.6 * star))
    lp = N.new("ShaderNodeLightPath")
    mx = N.new("ShaderNodeMixShader")
    L.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
    L.new(ref, mx.inputs[1])
    L.new(cam, mx.inputs[2])
    L.new(mx.outputs[0], out.inputs[0])


def sunlight(d, energy=6.2, col=(1, .965, .91)):
    l = bpy.data.lights.new("sun", "SUN")
    l.energy, l.angle, l.color = energy, .009, col
    o = bpy.data.objects.new("sun", l)
    bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = (-Vector(d)).to_track_quat("-Z", "Y").to_euler()
    return o


# ---------------------------------------------------------------- 月面
class MoonGround:
    """月面：靠近中心細、遠處粗的極座標網格；隕石坑大小照冪次分布；石頭有稜角、半埋、成群（第 2 支被扣分的地方）。"""

    def __init__(self, parent=None, far=900., clear=5.2, seed=4, rocks=900):
        rng = np.random.default_rng(seed)
        nr, na = 420, 620
        r = np.concatenate([[0], np.geomspace(.12, far, nr)])
        a = np.linspace(0, TAU, na, endpoint=False)
        R, A = np.meshgrid(r, a, indexing="ij")
        self.cr = []
        for _ in range(2600):
            rad = .20 * (1 - rng.random()) ** (-1 / 1.7)
            q = rng.uniform(0, 1) ** .5 * min(far * .5, 11 + rad * 34)
            t = rng.uniform(0, TAU)
            if rad < 34 and q > clear + rad * 1.5:
                self.cr.append((q * math.cos(t), q * math.sin(t), rad, rng.uniform(.45, 1.)))
        X, Y = (R * np.cos(A)).ravel(), (R * np.sin(A)).ravel()
        self.h0 = 0.
        Z = self.height(X, Y)
        # 極座標網格粗的地方（遠處）看不到細節，用凹凸補
        V = np.stack([X, Y, Z], 1)
        F = [(i * na + k, (i + 1) * na + k, (i + 1) * na + (k + 1) % na, i * na + (k + 1) % na) for i in range(1, nr) for k in range(na)]
        F += [(0, na + k, na + (k + 1) % na) for k in range(na)]
        k = S.Nodes("regolith")
        tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
        c = k.mix(k.ramp(k.noise(tc, .35, 6, .6), .35, .68), (.070, .067, .063), (.112, .107, .101))
        c = k.mix(k.ramp(k.noise(tc, 9, 6, .7), .5, .8, 0, .5), c, (.048, .046, .043))
        k.put(k.b.inputs["Base Color"], c)
        k.b.inputs["Roughness"].default_value = 1.
        k.b.inputs["Specular IOR Level"].default_value = .08
        n = k.bump(k.noise(tc, 2.2, 8, .62), .7, .10)
        n = k.bump(k.noise(tc, 17, 6, .66), .55, .020, n)
        k.put(k.b.inputs["Normal"], k.bump(k.noise(tc, 85, 3, .6), .45, .004, n))
        self.o = S.mesh("moon_ground", V, F, k.m, parent, rest=False)
        self._rocks(rng, rocks, clear, k.m, parent)

    def height(self, X, Y):
        X, Y = np.asarray(X, float), np.asarray(Y, float)
        D = np.hypot(X, Y)
        P = np.stack([X, Y, np.zeros_like(X)], -1)
        z = 3.2 * S.fbm(P, .012, 1, 4) * S.smooth(D, 14, 160) + .16 * S.fbm(P, .16, 2, 4) * S.smooth(D, 3, 12) + .028 * S.fbm(P, 1.1, 5, 4) + .010 * S.fbm(P, 5., 6, 3)
        for x, y, rad, fr in self.cr:
            m = (np.abs(X - x) < rad * 2.4) & (np.abs(Y - y) < rad * 2.4)
            q = np.hypot(X[m] - x, Y[m] - y) / rad
            bowl = np.where(q < 1, -(1 - q * q) * .42, 0) + .085 * np.exp(-((q - 1.04) / .22) ** 2)
            z[m] += bowl * rad * fr * .62
        return z

    def _rocks(self, rng, n, clear, mat, parent):
        V, F, i0 = [], [], 0
        nest = [(rng.uniform(clear + 1, 34) * np.array([math.cos(t), math.sin(t)])) for t in rng.uniform(0, TAU, 22)]
        for i in range(n):
            s = .075 * (1 - rng.random()) ** (-1 / 1.75)
            s = min(s, 1.5)
            c = nest[rng.integers(len(nest))] + rng.normal(0, 1.7, 2) if rng.random() < .68 else rng.uniform(-38, 38, 2)
            if np.hypot(*c) < clear + s * 2:
                continue
            p = rng.normal(0, 1, (15, 3))
            p /= np.linalg.norm(p, axis=1, keepdims=True)
            p *= rng.uniform(.75, 1.1, (15, 1)) * np.array([1.15, rng.uniform(.7, 1), rng.uniform(.5, .85)])
            bm = bmesh.new()
            for q in p:
                bm.verts.new(q)
            r = bmesh.ops.convex_hull(bm, input=list(bm.verts))
            bmesh.ops.delete(bm, geom=list({v for v in r["geom_interior"] + r["geom_unused"] if isinstance(v, bmesh.types.BMVert)}), context="VERTS")
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=.07, segments=2, affect="EDGES", profile=.6)
            pts = np.array([tuple(v.co) for v in bm.verts])                                     # 倒角會留下翻出去的薄片和長刺：用倒角後的點重新包一次凸殼
            pts *= np.minimum(1, 1.15 / (np.linalg.norm(pts, axis=1, keepdims=True) + 1e-9))
            bm.free()
            bm = bmesh.new()
            for q in pts:
                bm.verts.new(q)
            r = bmesh.ops.convex_hull(bm, input=list(bm.verts))
            bmesh.ops.delete(bm, geom=list({v for v in r["geom_interior"] + r["geom_unused"] if isinstance(v, bmesh.types.BMVert)}), context="VERTS")
            bmesh.ops.triangulate(bm, faces=list(bm.faces))
            if s > .12:
                bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=2, use_grid_fill=True)
            bm.verts.index_update()
            q = np.array([tuple(v.co) for v in bm.verts])
            q = q * (1 + .11 * S.fbm(q + i * 3.7, 2.1, i % 9, 4)[:, None])
            q *= np.minimum(1, 1.12 * np.percentile(np.linalg.norm(q, axis=1), 85) / (np.linalg.norm(q, axis=1, keepdims=True) + 1e-9))                 # 倒角偶爾會射出長刺（評審：像天線），超出的點拉回來
            z = self.height(np.array([c[0]]), np.array([c[1]]))[0]
            V.append(q * s + np.array([c[0], c[1], z + s * rng.uniform(-.12, .28)]))
            F += [tuple(v.index + i0 for v in f.verts) for f in bm.faces]
            i0 += len(q)
            bm.free()
        o = S.mesh("moon_rocks", np.concatenate(V), F, mat, parent, rest=False)
        o.data.set_sharp_from_angle(angle=math.radians(38))


# ---------------------------------------------------------------- 登月小艇
class LunarModule:
    """Apollo 登月小艇（照 AS11-40-5927、AS11-44-6581 兩張 NASA 照片）：全高 7.04、腳展 9.4、下降段對邊 4.22 公尺。
    update(t)：垂直下降 → 接觸桿碰地 → 關引擎 → 腳架壓縮。T0＝碰地的時間。真空裡的塵是貼地往外射的薄片，引擎一關就沒了，不會滾成雲。"""
    T0 = 8.2
    tstill, t0, dt = 6.9, 6.05, .36

    def __init__(self, parent=None, ground=True):
        self.site = B.empty("lm_site", parent)
        self.root = B.empty("lm", self.site)
        P = C.paint
        self.M = M = {
            "amber": foil_mat("lm_amber", (.50, .105, .014), (.80, .27, .045), .13),
            "gold": foil_mat("lm_gold", (.70, .34, .055), (.93, .58, .16), .14),
            "silver": foil_mat("lm_silver", (.62, .61, .58), (.86, .85, .82), .20),
            "black": foil_mat("lm_black", (.018, .019, .022), (.050, .050, .055), .36, .8, .35),
            "grey": foil_mat("lm_grey", (.300, .297, .285), (.312, .308, .296), .36, .35, .70, .0, .30),
            "pale": foil_mat("lm_pale", (.505, .490, .445), (.520, .505, .458), .38, .35, .50, .0, .30),
            "gap": P("lm_gap", (.012, .012, .014), .8), "ti": P("lm_ti", (.46, .47, .48), .34, 1, scale=5),
            "dark": P("lm_dark", (.045, .046, .05), .45, .5, scale=6), "white": P("lm_white", (.70, .70, .68), .45, scale=5, grime=.15),
            "nozzle": P("lm_nozzle", (.24, .225, .215), .42, .85, scale=3, grime=.45), "inner": P("lm_inner", (.05, .045, .042), .75, .1, scale=6),
            "red": P("lm_red", (.52, .025, .03), .5, scale=6), "blue": P("lm_blue", (.02, .045, .20), .5, scale=6),
            "glass": self._glass(), "lamp": B.glow("lm_lamp", (1., .62, .25), .5), "bezel": P("lm_bezel", (.20, .20, .205), .4, .8, scale=8)}
        self._descent(M)
        self._ascent(M)
        self._legs(M)
        self._engine(M)
        if ground:
            self.ground = MoonGround(self.site)
        rg = np.random.default_rng(3)
        self.berm = []
        for i in range(4):
            q, a = np.linspace(.40, .86, 14), np.linspace(0, TAU, 96, endpoint=False)
            Q, A = np.meshgrid(q, a, indexing="ij")
            Pn = np.stack([np.cos(A) * 2, np.sin(A) * 2, Q * 9 + i], -1)
            Z = .085 * np.exp(-((Q - .52) / (.10 + .05 * np.sin(3 * A + i))) ** 2) * (1 + .45 * S.fbm(Pn, 1.6, i, 4)) - .012
            F = [(r * 96 + k, (r + 1) * 96 + k, (r + 1) * 96 + (k + 1) % 96, r * 96 + (k + 1) % 96) for r in range(13) for k in range(96)]
            self.berm.append(S.mesh("berm", np.stack([Q * np.cos(A), Q * np.sin(A), Z], -1).reshape(-1, 3), F, self.ground.o.data.materials[0] if ground else M["dark"], self.site, rest=False))
        self._dust()
        self.update(self.tstill)

    @staticmethod
    def _glass():
        k = S.Nodes("lm_glass")
        k.put(k.b.inputs["Base Color"], (.012, .016, .020))
        k.b.inputs["Roughness"].default_value = .05
        k.b.inputs["Specular IOR Level"].default_value = .07
        gz = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Generated"], gz.inputs[0])
        k.put(k.b.inputs["Emission Color"], k.mix(gz.outputs[2], (.42, .20, .07), (.05, .09, .16)))
        lw = k.N.new("ShaderNodeLayerWeight")
        k.put(k.b.inputs["Emission Strength"], k.ramp(lw.outputs["Facing"], .0, .9, .10, .03))
        return k.m

    # -------------------------------------------------- 下降段
    def _descent(self, M):
        w, r, lo, hi = .84, 2.11, 1.62, 3.16
        O = [(w, r), (-w, r), (-r, w), (-r, -w), (-w, -r), (w, -r), (r, -w), (r, w)]          # 從上面看逆時針
        A, G, K, SV = 0, 1, 2, 3
        mats = [M["amber"], M["gold"], M["black"], M["silver"]]
        polys = []
        cut = {0: [(.0, .62, G), (.62, 1., K)], 2: [(0, .55, A), (.55, 1, K)], 4: [(0, .7, A), (.7, 1, K)], 6: [(0, .5, G), (.5, 1, K)],
               1: [(0, .34, A), (.34, 1, A)], 3: [(0, .5, A), (.5, 1, K)], 5: [(0, .42, K), (.42, 1, A)], 7: [(0, .30, A), (.30, 1, A)]}
        for i in range(8):
            a, b = O[i], O[(i + 1) % 8]
            for z0, z1, m in cut[i]:
                z0, z1 = lo + (hi - lo) * z0, lo + (hi - lo) * z1
                parts = 2 if i % 2 else 1                                                       # 斜面寬，左右分兩片
                for k in range(parts):
                    p = [a[j] + (b[j] - a[j]) * k / parts for j in (0, 1)]
                    q = [a[j] + (b[j] - a[j]) * (k + 1) / parts for j in (0, 1)]
                    polys.append(([(*p, z0), (*q, z0), (*q, z1), (*p, z1)], m))
        s = .42
        for i in range(8):                                                                     # 上甲板、底板
            a, b = O[i], O[(i + 1) % 8]
            polys.append(([(*a, hi), (*b, hi), (b[0] * s, b[1] * s, hi), (a[0] * s, a[1] * s, hi)], K if i % 3 else SV))
            polys.append(([(*b, lo), (*a, lo), (a[0] * s, a[1] * s, lo), (b[0] * s, b[1] * s, lo)], A if i % 2 else SV))
        blanket("lm_descent", polys, mats, self.root, step=.021, amp=1.25, cell=.25, pillow=.030, seed=11, backing=M["gap"])
        faces = [(p, (Vector(p[1]) - Vector(p[0])).cross(Vector(p[2]) - Vector(p[1])).normalized()) for p, m in polys[:len(polys) - 16]]
        tape("lm_tape", faces, .034, M["gold"], self.root, .020, 5)
        sp = []
        for p, n in faces:                                                                     # 固定鈕
            P = [Vector(x) for x in p]
            c = sum(P, Vector()) / 4
            for a, b in zip(P, P[1:] + P[:1]):
                k = max(2, int((b - a).length / .21))
                sp += [((a + (b - a) * (j + .5) / k) + (c - a - (b - a) * (j + .5) / k).normalized() * .035 + n * .026, n) for j in range(k)]
        C.rivets("lm_buttons", sp, .0105, M["ti"], self.root)
        # 標示：國旗與字在右前斜面
        a, b = Vector((*O[7], 0)), Vector((*O[0], 0))
        n = (b - a).cross(Vector((0, 0, 1))).normalized()
        n = n if n.dot(a) > 0 else -n
        c = (a + b) / 2 + Vector((0, 0, 2.62)) + n * .135
        e = B.empty("lm_flag", self.root, c, None)
        e.rotation_euler = n.to_track_quat("Y", "Z").to_euler()
        self._plate(e, (-.50, .50), (-.33, .34), M["pale"])
        C.rivets("lm_fb", [((x, .010, z), (0, 1, 0)) for x in np.linspace(-.47, .47, 9) for z in (-.30, .31)] + [((x, .010, z), (0, 1, 0)) for x in (-.47, .47) for z in np.linspace(-.2, .2, 4)], .008, M["ti"], e, 8)
        fw, fh, x0, z0 = .62, .33, -.31, -.05
        for k in range(13):
            self._quad(e, (x0, x0 + fw), (z0 + fh * k / 13, z0 + fh * (k + 1) / 13), .012, M["red"] if k % 2 == 0 else M["white"])
        self._quad(e, (x0 + fw * .6, x0 + fw), (z0 + fh * 6 / 13, z0 + fh), .0135, M["blue"])
        C.rivets("lm_stars", [((x0 + fw * (.63 + .061 * i), .0135, z0 + fh * (.51 + .087 * j)), (0, 1, 0)) for i in range(6) for j in range(6)], .006, M["white"], e, 6)
        B.text("UNITED STATES", .125, M["dark"], e, (0, .012, -.20), (math.pi / 2, 0, math.pi), .002)
        # 上甲板小件：排氣管、線束、設備箱
        rng = random.Random(4)
        for sx in (-1, 1):
            block((sx * 1.35, -.95, hi + .10), (.52, .40, .18), [M["black"]], self.root, .015)
            block((sx * 1.05, 1.32, hi + .08), (.40, .26, .14), [M["silver"]], self.root, .012)
            for k in range(4):
                p = [(sx * (.95 + .05 * k), -1.5 + .03 * k, hi + .04), (sx * (1.25 + .05 * k), -.3, hi + .05 + rng.uniform(0, .03)), (sx * (1.15 + .05 * k), .9, hi + .05), (sx * .9, 1.45, hi + .03)]
                B.tube("harness", B.spline(p, 40), .011, M["white" if k % 2 else "dark"], self.root, 8)

    def _plate(self, e, x, z, mat):
        o = block(((x[0] + x[1]) / 2, 0, (z[0] + z[1]) / 2), (x[1] - x[0], .018, z[1] - z[0]), [mat], e, .004)
        return o

    def _quad(self, e, x, z, y, mat):
        return S.mesh("q", [(x[1], y, z[0]), (x[0], y, z[0]), (x[0], y, z[1]), (x[1], y, z[1])], [(0, 1, 2, 3)], mat, e, rest=False)

    # -------------------------------------------------- 上升段
    def _ascent(self, M):
        mats = [M["grey"], M["pale"], M["black"], M["silver"], M["amber"]]
        polys, seams, cutr = [], [], random.Random(12)

        def solid(pts, pick):
            for poly, n in hull(pts):
                m = pick(sum((Vector(p) for p in poly), Vector()) / len(poly), n)
                win = len(poly) == 3 and .15 < n.z < .30 and n.y > .6                    # 裝窗的三角面不切
                for q in ([poly] if win else split(poly, n, .78, cutr)):
                    polys.append((q, {0: 1, 1: 0}.get(m, m) if cutr.random() < .16 else m))
                    seams.append((q, n))
        z0 = 3.42
        # 駕駛艙：中間一條直立正面，兩側往後斜、上半裝三角窗
        cab = [(sx * x, y, z) for sx in (-1, 1) for x, y, z in ((.44, 1.62, z0 + .02), (.44, 1.62, 4.62), (.44, 1.40, 5.36), (1.19, 1.02, 3.95), (1.19, .98, 4.95), (.74, 1.14, z0 + .02), (.72, 1.05, 5.52), (.72, .25, 5.66), (1.19, .25, 5.02), (1.19, .25, 3.92), (.74, .25, z0))]
        solid(cab, lambda c, n: 1 if n.y > .9 else 2 if c.z < 3.75 or n.z < -.3 else 0 if n.y > .3 else 1 if n.z > .6 else 0)
        # 中段
        mid = [(sx * x, y, z) for sx in (-1, 1) for y in (-.98, .26) for x, z in ((.92, z0 - .04), (1.32, 3.86), (1.32, 5.10), (.86, 5.82))]
        solid(mid, lambda c, n: 1 if n.z > .5 else 2 if n.z < -.2 else 0)
        # 後方設備艙（AS11-40-5927 右邊那個淺色大盒子）
        aft = [(sx * x, y, z) for sx in (-1, 1) for x, y, z in ((1.06, -1.0, 3.72), (1.06, -1.0, 5.52), (1.06, -1.78, 5.52), (1.06, -1.98, 5.20), (1.06, -1.98, 4.02), (1.06, -1.74, 3.72))]
        solid(aft, lambda c, n: 1 if abs(n.y) > .8 or n.z > .2 else 0 if abs(n.x) > .5 else 2)
        # 兩側推進劑槽：多面的鼓包，左右不一樣大（真的就不對稱）
        for cx, rr, yy in ((-1.62, .80, -.30), (1.55, .66, -.32)):
            pts = []
            for q, h in ((.52, 1.), (1., .45), (1., -.45), (.55, -1.)):
                pts += [(cx + rr * q * math.cos(TAU * (k + .5) / 8) * .92, yy + rr * q * math.sin(TAU * (k + .5) / 8), 4.12 + rr * h) for k in range(8)]
            solid(pts, lambda c, n, cx=cx: (2 if (n.z > .2 or n.y > .55) else 0) if abs(n.x) > .25 else 2 if n.y > 0 else 0)
        blanket("lm_ascent", polys, mats, self.root, step=.026, amp=.34, cell=.34, pillow=.006, seed=41, backing=M["gap"])
        tape("lm_atape", seams, .022, M["pale"], self.root, .015, 9)
        sp = []
        for p, n in seams:
            P = [Vector(x) for x in p]
            c = sum(P, Vector()) / len(P)
            for a, b in zip(P, P[1:] + P[:1]):
                k = max(1, int((b - a).length / .13))
                for j in range(k):
                    q = a + (b - a) * (j + .5) / k
                    sp.append((q + (c - q).normalized() * .038 + n * .016, n))
        C.rivets("lm_rivets", sp, .0072, M["ti"], self.root, 8)
        for k in range(5):                                                                     # 後方電子架：直立散熱板＋接頭
            x = -.80 + .40 * k
            block((x, -2.03, 4.62), (.30, .07, .92), [M["grey" if k % 2 else "dark"]], self.root, .012)
            for j in range(7):
                block((x, -2.075, 4.27 + .115 * j), (.24, .025, .022), [M["ti"]], self.root, .004)
        for sx in (-1, 1):
            e = B.empty("he", self.root, (sx * .62, -1.92, 3.82), (sx, 0, 0))
            C.finish(drum([(.29 * -math.cos(a), max(.004, .29 * math.sin(a))) for a in np.linspace(.02, math.pi - .02, 28)], 48, [M["gold"]], e), .002, None, 1)
            C.finish(B.Bathysphere._ring(e, [(-.02, .30), (.02, .30), (.02, .285), (-.02, .285)], M["ti"], 56), .003, None, 1)
            B.tube("hel", B.spline([(sx * .62, -2.10, 4.02), (sx * .55, -2.14, 4.14), (sx * .30, -2.12, 4.10), (sx * .08, -2.06, 3.95)], 30), .014, M["ti"], self.root, 10)
            B.tube("hel2", B.spline([(sx * .98, -2.02, 5.05), (sx * 1.09, -1.94, 4.7), (sx * 1.10, -1.6, 4.2), (sx * 1.12, -1.1, 3.95)], 40), .016, M["silver"], self.root, 10)
        # 三角窗：沿駕駛艙斜面放，深框＋反光玻璃＋刻度線
        for sx in (-1, 1):
            n, pl = next((n, p) for p, n in hull(cab) if len(p) == 3 and .15 < n.z < .30 and n.y > .6 and n.x * sx > 0)
            tri = [Vector(p) for p in pl]
            tri = [sum(tri, Vector()) / 3 + (p - sum(tri, Vector()) / 3) * .70 for p in tri]
            c = sum(tri, Vector()) / 3
            if (tri[1] - tri[0]).cross(tri[2] - tri[0]).dot(n) < 0:
                tri = [tri[0], tri[2], tri[1]]

            def ring(s, h):
                return [c + (p - c) * s + n * (h + .034) for p in tri]              # 墊高：板面有起伏，太低會戳穿玻璃
            V = ring(1.22, .012) + ring(1.20, .050) + ring(1.02, .050) + ring(1.0, .018)
            F = [(i * 3 + j, i * 3 + (j + 1) % 3, (i + 1) * 3 + (j + 1) % 3, (i + 1) * 3 + j) for i in range(3) for j in range(3)]
            C.finish(S.mesh("win_frame", V, F, M["bezel"], self.root, rest=False), .008, None, 2)
            S.mesh("win", ring(1.01, .024), [(0, 1, 2)], M["glass"], self.root, rest=False)
            up = (Vector((0, 0, 1)) - n * n.z).normalized()                                     # 窗後的儀表燈和窗上的瞄準刻度
            rt = up.cross(n)
            rg = random.Random(6)
            for q in range(9):
                o_ = c + rt * rg.uniform(-.13, .10) + up * rg.uniform(-.14, .02) + n * .061
                a_, b_ = rt * rg.uniform(.006, .020), up * .006
                S.mesh("gauge", [o_ - a_ - b_, o_ + a_ - b_, o_ + a_ + b_, o_ - a_ + b_], [(0, 1, 2, 3)], M["lamp"], self.root, rest=False)
            for q in range(6):
                o_ = c + up * (-.10 + .035 * q) + rt * .03 + n * .062
                S.mesh("lpd", [o_ - rt * .016, o_ + rt * .016, o_ + rt * .016 + up * .0022, o_ - rt * .016 + up * .0022], [(0, 1, 2, 3)], M["white"], self.root, rest=False)
            C.rivets("winb", [((a + (b - a) * (j + .5) / 7) + n * .002, n) for a, b in zip(ring(1.11, .05), ring(1.11, .05)[1:] + ring(1.11, .05)[:1]) for j in range(7)], .008, M["ti"], self.root, 8)
        # 前艙門、門把、鉸鏈、門廊與欄杆
        y = 1.64
        C.finish(S.mesh("hatch", [(-.40, y, 3.50), (.40, y, 3.50), (.40, y, 4.28), (-.40, y, 4.28), (-.38, y + .035, 3.52), (.38, y + .035, 3.52), (.38, y + .035, 4.26), (-.38, y + .035, 4.26)], [(7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)], M["pale"], self.root, rest=False), .02, None, 3)
        B.bm_fix(bpy.data.objects["hatch"])
        for z in (3.68, 4.10):
            bar((-.43, y + .04, z - .07), (-.43, y + .04, z + .07), .020, M["ti"], self.root)
        bar((.22, y + .075, 3.80), (.22, y + .075, 4.00), .014, M["ti"], self.root)
        for z in (3.80, 4.00):
            bar((.22, y + .02, z), (.22, y + .075, z), .010, M["ti"], self.root)
        for k in range(11):
            bar((-.42, 1.70 + .098 * k, 3.30), (.42, 1.70 + .098 * k, 3.30), .013, M["ti"], self.root, 8)
        for sx in (-1, 1):
            bar((sx * .42, 1.66, 3.30), (sx * .42, 2.72, 3.30), .020, M["ti"], self.root)
            B.tube("rail", B.spline([(sx * .43, 1.68, 3.31), (sx * .45, 1.72, 3.72), (sx * .45, 2.05, 3.80), (sx * .44, 2.45, 3.74), (sx * .43, 2.70, 3.31)], 40), .015, M["ti"], self.root)
            bar((sx * .42, 2.68, 3.30), (sx * .30, 2.13, 2.72), .014, M["ti"], self.root)
        # 上升段和下降段之間的支架
        for sx in (-1, 1):
            for a, b in (((.95, 1.0, 3.50), (1.25, 1.35, 3.17)), ((1.1, -.8, 3.6), (1.55, -1.1, 3.17)), ((.85, .9, 3.48), (.60, 1.75, 3.17)), ((1.15, -.6, 3.7), (1.75, .2, 3.17)), ((.9, -1.5, 3.74), (.8, -1.7, 3.17))):
                o = wrap("post", 1., .030, M["amber" if a[1] > 0 else "silver"], self.root, 3, 16, .7)
                link(o, (sx * a[0], a[1], a[2]), (sx * b[0], b[1], b[2]), 1.)
        # 頂上：對接口、窗、天線
        e = B.empty("dock", self.root, (0, -.25, 5.80), (0, 0, 1))
        C.finish(drum([(0, .50), (.12, .50), (.14, .44), (.26, .43), (.28, .40)], 64, [M["grey"]], e), .008, None, 2)
        C.finish(drum([(.275, .36), (.285, .36)], 48, [M["dark"]], e), .003, None, 1)
        B.hexbolts("dockb", [((.47 * math.cos(TAU * k / 16), .125, .47 * math.sin(TAU * k / 16)), (0, 1, 0), 0) for k in range(16)], .011, .012, M["ti"], e)
        self.radar = self._dish((0, 1.10, 5.62), (0, 1.32, 6.02), .31, M, (0, .75, .65), True)
        self.sband = self._dish((-.95, .15, 5.55), (-1.32, .32, 6.32), .34, M, (-.35, .5, .8), False)
        for p, h in (((.62, -.75, 5.80), .95), ((-.55, -1.3, 5.52), .62)):
            bar(p, (p[0], p[1], p[2] + h), .009, M["ti"], self.root)
            for k in range(4):
                a = TAU * k / 4 + .4
                bar((p[0], p[1], p[2] + h * .97), (p[0] + .16 * math.cos(a), p[1] + .16 * math.sin(a), p[2] + h * .90), .005, M["ti"], self.root, 6)
        # 姿態噴嘴四組
        self.rcs = []
        for sx in (-1, 1):
            for sy in (-1, 1):
                c = Vector((sx * 1.62, .92 if sy > 0 else -1.62, 4.86))
                e = B.empty("quad", self.root, c)
                block((0, 0, 0), (.17, .17, .22), [M["silver"]], e, .018)
                for off in (-.05, .06):
                    link(wrap("arm", 1., .026, M["silver"], self.root, 8, 14, .6), (sx * 1.12, c.y * (.72 if sy > 0 else .85), c.z + off * 3), c + Vector((-sx * .06, -sy * .06, off)), 1.)
                for d in ((0, 0, 1), (0, 0, -1), (sx, 0, 0), (0, sy, 0)):
                    q = B.empty("jet", e, Vector(d) * .10, d)
                    C.finish(drum([(-.02, .030), (.03, .026), (.06, .022), (.075, .030), (.12, .052), (.19, .073), (.20, .074)], 32, [M["nozzle"]], q), .003, None, 1)
                    drum([(.196, .066), (.2005, .066)], 24, [M["inner"]], q)
                    pl = self._plume(q, .20, .050, .46, (.62, .74, 1.), .55)
                    self.rcs.append((pl, c, Vector(d)))

    def _dish(self, a, b, r, M, aim, feed):
        a, b = Vector(a), Vector(b)
        bar(a, b, .028, M["ti"], self.root)
        bar(a + Vector((.16, 0, 0)), b, .014, M["ti"], self.root)
        bar(a - Vector((.16, 0, 0)), b, .014, M["ti"], self.root)
        g = B.empty("gimbal", self.root, b)
        C.finish(drum([(-.09, .055), (.09, .055)], 24, [M["dark"]], g), .01, None, 2)
        e = B.empty("dish", g, (0, 0, 0), aim)
        pr = [(.05 + .34 * r * (q / r) ** 2, q) for q in np.linspace(.03, r, 14)]
        o = drum(pr + [(y + .012, q - .004) for y, q in reversed(pr)], 56, [M["pale"]], e)
        B.bm_fix(o)
        C.finish(o, .003, None, 1)
        for k in range(8):                                                                       # 背肋
            t = TAU * k / 8
            B.tube("rib", [(q * math.cos(t), y - .008, q * math.sin(t)) for y, q in pr], .007, M["ti"], e, 6)
        f = .05 + .34 * r + r * .42
        for k in range(3):
            t = TAU * k / 3 + .3
            bar((r * .93 * math.cos(t), .05 + .3 * r, r * .93 * math.sin(t)), (0, f, 0), .006, M["ti"], e, 6)
        C.finish(drum([(f - .03, .03), (f + .035, .036)], 20, [M["dark"]], e), .006, None, 2)
        return e

    # -------------------------------------------------- 腳架
    def _legs(self, M):
        self.legs = []
        for i, (ux, uy) in enumerate(((0, 1), (-1, 0), (0, -1), (1, 0))):
            u, s = Vector((ux, uy, 0)), Vector((-uy, ux, 0))
            top, foot = u * 2.72 + Vector((0, 0, 3.10)), u * 4.28 + Vector((0, 0, .28))
            for sg in (-1, 1):                                                                 # 上方外伸架
                for a, b, m in ((u * 2.08 + s * sg * .74 + Vector((0, 0, 3.10)), top, "black"), (u * 2.08 + s * sg * .70 + Vector((0, 0, 1.78)), top - Vector((0, 0, .06)), "amber")):
                    link(wrap("trig", 1., .050, M[m], self.root, 20 + i, 20), a, b, 1.)
            link(wrap("deck", 1., .062, M["black"], self.root, 31 + i, 20), u * 2.05 + Vector((0, 0, 3.12)), top + u * .05, 1.)
            up = wrap("upper", 1.62, .088, M["silver" if i % 2 else "gold"], self.root, 50 + i, 30, .8)
            low = wrap("lower", 1.75, .062, M["gold"], self.root, 60 + i, 26, .8)
            sec = [wrap("sec", 1.9, .042, M["silver" if sg > 0 else "gold"], self.root, 70 + i + sg, 18, .7) for sg in (-1, 1)]
            col = drum([(-.06, .115), (.06, .115)], 36, [M["ti"]], self.root, "collar")
            C.finish(col, .012, None, 2)
            pad = B.empty("pad", self.root)
            e = B.empty("pd", pad, (0, 0, 0), (0, 0, 1))
            o = drum([(-.245, .10), (-.262, .26), (-.235, .40), (-.150, .468), (-.128, .472), (-.120, .455), (-.150, .38), (-.165, .12), (-.10, .10), (0, .085)], 72, [M["gold"]], e, "footpad")
            B.bm_fix(o)
            C.finish(o, .006, None, 2)
            for k in range(24):
                a = TAU * k / 24
                bar((.12 * math.cos(a), -.158, .12 * math.sin(a)), (.44 * math.cos(a), -.133, .44 * math.sin(a)), .006, M["ti"], e, 6)
            pr = None
            if i:                                                                              # 三支接觸桿（梯子那腳沒有）
                pr = B.tube("probe", [(0, 0, -.20 - 1.66 * k / 24) for k in range(25)], .014, M["ti"], pad, 8)
                tip = pr.data
                pr = (pr, np.array([tuple(v.co) for v in tip.vertices]), u.copy())
            lad = None
            if i == 0:
                lad = B.empty("ladder", self.root)
                for sg in (-1, 1):
                    bar((sg * .24, 0, .10), (sg * .24, 0, 2.42), .020, M["ti"], lad)
                    for z in (.25, .95, 1.65, 2.3):
                        bar((sg * .24, 0, z), (sg * .05, -.15, z), .012, M["ti"], lad, 8)
                for k in range(10):
                    C.finish(drum([(-.24, .017), (.24, .017)], 14, [M["ti"]], B.empty("rg", lad, (0, 0, .16 + k * .228), (1, 0, 0)), "rung"), .003, None, 1)
            self.legs.append(dict(u=u, s=s, top=top, foot=foot, up=up, low=low, sec=sec, col=col, pad=pad, probe=pr, lad=lad))

    # -------------------------------------------------- 引擎
    def _plume(self, parent, y0, r, L, col, st):
        """真空裡的噴流：幾乎透明、一離開噴嘴就張開。兩層錐面，邊緣淡掉。"""
        k = S.Nodes("plume")
        k.m.surface_render_method = "BLENDED"
        at = k.rest()
        sep = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(at, sep.inputs[0])
        lw = k.N.new("ShaderNodeLayerWeight")
        fade = k.math("POWER", k.math("SUBTRACT", 1., sep.outputs[1], True), 2.4)
        face = k.math("POWER", k.math("SUBTRACT", 1., lw.outputs["Facing"], True), 3.2)
        amp = k.N.new("ShaderNodeValue")
        em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeAddShader")
        em.inputs[0].default_value = (*col, 1)
        k.put(em.inputs[1], k.math("MULTIPLY", k.math("MULTIPLY", fade, face), k.math("MULTIPLY", amp.outputs[0], st)))
        k.L.new(em.outputs[0], mx.inputs[0])
        k.L.new(tr.outputs[0], mx.inputs[1])
        k.L.new(mx.outputs[0], next(n for n in k.N if n.type == "OUTPUT_MATERIAL").inputs[0])
        seg, n = 40, 20
        V, F, R = [], [], []
        for lay, sp in ((0, .42), (1, .85)):
            i0 = len(V)
            for i in range(n):
                q = i / (n - 1)
                rr = r * (.85 if lay == 0 else .95) + L * sp * q ** .8
                V += [(rr * math.cos(TAU * j / seg), y0 + L * q, rr * math.sin(TAU * j / seg)) for j in range(seg)]
                R += [(0, q, 0)] * seg
            F += [(i0 + i * seg + j, i0 + i * seg + (j + 1) % seg, i0 + (i + 1) * seg + (j + 1) % seg, i0 + (i + 1) * seg + j) for i in range(n - 1) for j in range(seg)]
        o = S.mesh("plume", V, F, k.m, parent)
        o.data.attributes["rest"].data.foreach_set("vector", np.array(R, "f").ravel())
        o.visible_shadow = False
        return o, amp.outputs[0]

    def _engine(self, M):
        e = B.empty("dps", self.root, (0, 0, 1.70), (0, 0, -1))
        self.bell = e
        pr = [(y, r) for y, r in zip(np.linspace(0, 1.12, 26), S.curve([0, .12, .4, .8, 1.12], [.20, .27, .48, .67, .76])(np.linspace(0, 1.12, 26)))]
        o = drum(pr + [(y, r - .014) for y, r in reversed(pr)], 96, [M["nozzle"]], e, "bell")
        B.bm_fix(o)
        C.finish(o, .003, None, 1)
        S.mesh("bell_in", [(r * .975 * math.cos(TAU * k / 64), y + .002, r * .975 * math.sin(TAU * k / 64)) for y, r in pr for k in range(64)],
               [(i * 64 + k, (i + 1) * 64 + k, (i + 1) * 64 + (k + 1) % 64, i * 64 + (k + 1) % 64) for i in range(25) for k in range(64)], M["inner"], e, rest=False)
        for y, r in ((.42, .505), (.80, .690), (1.10, .772)):
            C.finish(B.Bathysphere._ring(e, [(y - .015, r + .012), (y + .015, r + .014), (y + .015, r - .02), (y - .015, r - .02)], M["ti"], 80), .004, None, 1)
        self.plume = self._plume(e, 1.10, .70, 2.6, (1., .86, .72), .10)
        d = bpy.data.lights.new("dps", "POINT")
        d.color, d.shadow_soft_size, d.energy = (1, .80, .58), .45, 0
        self.glow = bpy.data.objects.new("dps", d)
        bpy.context.scene.collection.objects.link(self.glow)
        self.glow.parent, self.glow.location = e, (0, 1.35, 0)

    # -------------------------------------------------- 塵
    def _dust(self):
        k = S.Nodes("lm_dust")
        k.m.surface_render_method = "BLENDED"
        self.dT, self.dA, self.dI = (k.N.new("ShaderNodeValue").outputs[0] for _ in range(3))
        sep = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.rest(), sep.inputs[0])                                                       # rest＝(cos, sin, r)
        r = sep.outputs[2]

        def field(ka, kr, v, sd):
            cb = k.N.new("ShaderNodeCombineXYZ")
            k.put(cb.inputs[0], k.math("MULTIPLY", sep.outputs[0], ka))
            k.put(cb.inputs[1], k.math("MULTIPLY", sep.outputs[1], ka))
            k.put(cb.inputs[2], k.math("ADD", k.math("SUBTRACT", k.math("MULTIPLY", r, kr), k.math("MULTIPLY", self.dT, v * kr)), sd))
            return cb.outputs[0]
        a = k.ramp(k.noise(field(3.2, .42, 13., 0.), 1., 6, .62), .42, .66)
        b = k.ramp(k.noise(field(26., .34, 19., 7.), 1., 4, .6), .44, .72)
        al = k.math("ADD", k.math("MULTIPLY", a, .85), k.math("MULTIPLY", b, .13))
        al = k.math("MULTIPLY", al, k.math("MULTIPLY", k.ramp(r, self.dI, k.math("ADD", self.dI, 2.6)), k.ramp(r, 3.5, 12.5, 1., 0.)))
        k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", al, self.dA, True))
        k.put(k.b.inputs["Base Color"], (.36, .345, .32))
        k.b.inputs["Roughness"].default_value = 1.
        k.b.inputs["Specular IOR Level"].default_value = 0.
        nr, na = 90, 320
        V, F, Q = [], [], []
        for sl, z0 in ((.006, .05), (.014, .07), (.024, .09), (.036, .11), (.050, .12)):
            i0 = len(V)
            for i in range(nr):
                q = 1. + 13 * (i / (nr - 1)) ** 1.6
                V += [(q * math.cos(TAU * j / na), q * math.sin(TAU * j / na), z0 + sl * (q - 1) * (1 + .15 * math.sin(5 * TAU * j / na + i0))) for j in range(na)]
                Q += [(math.cos(TAU * j / na + i0), math.sin(TAU * j / na + i0), q) for j in range(na)]
            F += [(i0 + i * na + j, i0 + (i + 1) * na + j, i0 + (i + 1) * na + (j + 1) % na, i0 + i * na + (j + 1) % na) for i in range(nr - 1) for j in range(na)]
        V = np.array(V)
        if getattr(self, "ground", None):                                                      # 塵層貼著地形起伏，才不會被地面切出像水漬的硬邊
            V[:, 2] += self.ground.height(V[:, 0], V[:, 1])
        self.dust = S.mesh("lm_dust", V, F, k.m, self.site)
        self.dust.data.attributes["rest"].data.foreach_set("vector", np.array(Q, "f").ravel())
        self.dust.visible_shadow = False
        # 跟著飛的小石粒：低角度的彈道
        rng = np.random.default_rng(9)
        n = 900
        self.g = (rng.uniform(0, TAU, n), rng.uniform(4, 15, n), rng.uniform(.03, .16, n), rng.uniform(0, 1, n), rng.uniform(.006, .017, n) * rng.lognormal(0, .3, n))
        o6 = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float)
        self.g6 = o6[None] * rng.uniform(.6, 1.2, (n, 6, 1))
        F = [tuple(i * 6 + q for q in f) for i in range(n) for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))]
        self.grit = S.mesh("lm_grit", self.g6.reshape(-1, 3) * .01, F, C.paint("lm_gritm", (.26, .25, .235), .95), self.site, rest=False)

    # -------------------------------------------------- 動作
    def height(self, t):
        """腳墊離地高度：等速約 .75 m/s 下降、快到時收到 .45；碰地後壓縮。"""
        u = self.T0 - t
        return u * .45 + .30 * (u - 1.6 * math.tanh(u / 1.6)) if u > 0 else 0.

    def tilt(self, t):
        """姿態：操縱往前壓、再拉平，越接近地面越小；回傳 (俯仰, 側滾)。"""
        k = 1 - 1 / (1 + math.exp((self.T0 - .4 - t) * -2.2))
        k = 1 / (1 + math.exp((t - self.T0 + .5) * 2.6))
        return k * (.060 * math.sin(t * .93 + .4) + .022 * math.sin(t * 2.1)), k * (.045 * math.sin(t * .71 + 2.) + .016 * math.sin(t * 1.7 + 1))

    def update(self, t):
        h, (px, ry) = self.height(t), self.tilt(t)
        u = max(0., t - self.T0)
        stroke = .24 * (1 - math.exp(-u * 4.2) * (math.cos(u * 8) + .52 * math.sin(u * 8)))        # 碰地後機身下沉再回穩
        cut = 1 / (1 + math.exp((t - self.T0 - .12) * 16))                                      # 引擎關掉
        drift = Vector((.55, -.9, 0)) * (h / 4.) ** 1.15 if h > 0 else Vector()
        piv = Matrix.Translation((0, 0, 3.2))
        rot = piv @ Matrix.Rotation(px, 4, "X") @ Matrix.Rotation(ry, 4, "Y") @ piv.inverted()
        self.root.matrix_local = Matrix.Translation(drift + Vector((0, 0, h - stroke))) @ rot
        for i, g in enumerate(self.legs):
            ft = g["foot"] + Vector((0, 0, stroke)) + g["u"] * stroke * .30
            ax = (ft - g["top"]).normalized()
            L = (ft - g["top"]).length
            link(g["up"], g["top"], g["top"] + ax * 1.62, 1.62)
            link(g["low"], ft - ax * 1.75, ft, 1.75)
            j = g["top"] + ax * 1.60
            g["col"].matrix_local = Matrix.Translation(j) @ ax.to_track_quat("Y", "Z").to_matrix().to_4x4()
            for o, sg in zip(g["sec"], (-1, 1)):
                link(o, g["u"] * 2.10 + g["s"] * sg * .78 + Vector((0, 0, 1.70)), j, 1.9)
            # 腳墊用球接頭保持水平
            g["pad"].matrix_local = Matrix.Translation(ft) @ (rot.to_3x3().inverted().to_4x4())
            if g["probe"]:
                o, V, d = g["probe"]
                gap = h + .02                                                                   # 桿長 1.6：碰到地就往外彎
                n = V.copy()
                reach = .26 + gap
                s = -V[:, 2]
                over = np.clip(s - max(reach - .12, .30), 0, None)
                b = np.tanh(over / .25) * 1.42
                n[:, 2] = -(s - over) - over * np.cos(b) * .12
                out = over * np.sin(b)
                n[:, 0] += d.x * out + .012 * np.sin(t * 6 + i) * (s / 1.8) ** 2
                n[:, 1] += d.y * out
                n[:, 2] = np.maximum(n[:, 2], -(reach + .0) + V[:, 0] * 0)
                o.data.vertices.foreach_set("co", n.astype("f").ravel())
                o.data.update()
            if g["lad"]:
                q = ax.to_track_quat("Z", "Y").to_matrix().to_4x4()
                zz = -ax
                yy = (g["u"] - zz * g["u"].dot(zz)).normalized()
                xx = yy.cross(zz)
                Mx = Matrix((xx, yy, zz)).transposed().to_4x4()
                g["lad"].matrix_local = Matrix.Translation(g["top"] + ax * 2.62 + yy * .17) @ Mx
        v = float(S.smooth(np.array(u), 0, .30))                                                # 腳墊推開一圈土
        for b, g in zip(self.berm, self.legs):
            b.scale = (.7 + .3 * v, .7 + .3 * v, max(.001, v))
            b.location = g["foot"].xy.to_3d()
        # 噴嘴：角加速度需要哪邊推就亮哪邊
        e = .05
        A = [(self.tilt(t + e)[i] - 2 * self.tilt(t)[i] + self.tilt(t - e)[i]) / e / e for i in (0, 1)]
        for (o, amp), c, d in self.rcs:
            tq = (c - Vector((0, 0, 3.2))).cross(-d)
            want = tq.x * A[0] + tq.y * A[1]
            on = S.smooth(want, .060, .085) * S.smooth(math.sin(t * 7.3 + c.x * 2 + c.y), .15, .45) * (.75 + .25 * math.sin(t * 61 + c.x * 5)) * cut if abs(d.z) > .5 else 0.
            amp.default_value = float(on)
            o.hide_render = bool(on < .01)
        o, amp = self.plume
        amp.default_value = cut * (1 + .10 * math.sin(t * 47) + .07 * math.sin(t * 83 + 1))
        o.hide_render = cut < .01
        self.glow.data.energy = 230 * cut * (1 + .05 * math.sin(t * 47))
        g0 = math.exp(-(max(h, 0) / 3.4) ** 2) * math.exp(-max(0., u - .12) * 1.6)
        self.dI.default_value = 1.1 + 13. * max(0., u - .12)                                  # 沒有新的塵補進來，內圈先空
        self.dT.default_value, self.dA.default_value = t, .80 * g0
        self.dust.hide_render = g0 < .01
        a, v, el, ph, rr = self.g
        T = 1.7
        s = ((t / T + ph) % 1) * T
        born = np.array([math.exp(-(max(self.height(x), 0) / 3.2) ** 2) if x < self.T0 + .1 else 0. for x in t - s])
        R = 1.2 + v * s
        Z = np.maximum(v * el * s - .81 * s * s, -.05)
        keep = (rng_keep(ph) < born) & (Z > -.04)
        P = np.stack([R * np.cos(a), R * np.sin(a), Z + .04], 1)
        V = P[:, None] + self.g6 * (rr * keep)[:, None, None]
        self.grit.data.vertices.foreach_set("co", V.astype("f").ravel())
        self.grit.data.update()
        # 雷達碟慢慢轉頭
        for d, k in ((self.radar, .5), (self.sband, .33)):
            d.parent.rotation_euler = (.16 * math.sin(t * k), 0, .22 * math.sin(t * k * .8 + 1))

# ---------------------------------------------------------------- SMART-1
def cells(name, nx, ny, w, h, parent, z=.004, seed=2, bus=None):
    """太陽能電池：一片一片切角的電池，各有一點點傾斜和色差，光掃過去才會一格一格閃（整面貼圖做不到）。"""
    k = S.Nodes(name)
    k.put(k.b.inputs["Base Color"], k.mix(k.rest_x(), (.0085, .017, .070), (.0100, .020, .078)))
    k.b.inputs["Roughness"].default_value, k.b.inputs["Coat Weight"].default_value, k.b.inputs["Coat Roughness"].default_value = .28, 1., .04
    rng = np.random.default_rng(seed)
    V, F, R = [], [], []
    dx, dy = w / nx, h / ny
    for i in range(nx):
        for j in range(ny):
            cx, cy, a, b, c = (i + .5) * dx, (j + .5) * dy - h / 2, dx * .475, dy * .475, min(dx, dy) * .12
            tx, ty, q, i0 = *rng.normal(0, .012, 2), rng.random(), len(V)
            for x, y in ((a - c, -b), (a, -b + c), (a, b - c), (a - c, b), (-a + c, b), (-a, b - c), (-a, -b + c), (-a + c, -b)):
                V.append((cx + x, cy + y, z + x * tx + y * ty))
                R.append((q, 0, 0))
            F.append(tuple(range(i0, i0 + 8)))
    if bus:
        W = [(x, y, z + .0022) for i in range(nx) for y0 in (-.22, .22) for x0, x1, y_, t in [((i + .02) * dx, (i + .98) * dx, y0 * dy, .0009)] for j in range(ny)
             for x, y in ((x0, (j + .5) * dy - h / 2 + y_ - t), (x1, (j + .5) * dy - h / 2 + y_ - t), (x1, (j + .5) * dy - h / 2 + y_ + t), (x0, (j + .5) * dy - h / 2 + y_ + t))]
        S.mesh("bus", W, [tuple(range(i, i + 4)) for i in range(0, len(W), 4)], bus, parent, rest=False)
        S.mesh("sub", [(0, -h / 2, z - .0015), (w, -h / 2, z - .0015), (w, h / 2, z - .0015), (0, h / 2, z - .0015)], [(0, 1, 2, 3)], C.paint(name + "_sub", (.055, .060, .075), .5, scale=9), parent, rest=False)
    o = S.mesh(name, V, F, k.m, parent)
    o.data.attributes["rest"].data.foreach_set("vector", np.array(R, "f").ravel())
    return o


def _rest_x(k):
    n = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(k.rest(), n.inputs[0])
    return n.outputs[0]


S.Nodes.rest_x = _rest_x


class Smart1:
    """ESA SMART-1：約 1 公尺的方箱、展開 14 公尺的兩翼（各三片）、底部一具霍爾離子引擎（推力 0.07 牛頓）。
    update(t)：兩翼像手風琴一節一節展開（外側慢半拍、到位後微微彈）→ 引擎點火（陽極環先亮、藍色羽流後起）→ 太陽翼追日。"""
    T1, T2 = 1.2, 3.6
    tstill, t0, dt = 12.0, 1.4, .95
    PW, PH, YK = 1.92, 1.22, .62

    def __init__(self, parent=None):
        P = C.paint
        self.root = B.empty("smart1", parent)
        self.M = M = {"gold": foil_mat("s1_gold", (.62, .28, .040), (.90, .54, .13), .15), "black": foil_mat("s1_black", (.014, .015, .018), (.040, .040, .045), .32, .8, .4),
                      "silver": foil_mat("s1_silver", (.60, .60, .58), (.85, .85, .83), .18), "gap": P("s1_gap", (.010, .010, .012), .8),
                      "ti": P("s1_ti", (.50, .51, .52), .30, 1, scale=5, grime=.10), "dark": P("s1_dark", (.030, .031, .035), .45, .3, scale=9), "white": P("s1_white", (.72, .72, .70), .45, scale=6, grime=.12),
                      "cfrp": P("s1_cfrp", (.020, .021, .024), .38, .1, coat=.3, scale=12), "boron": P("s1_boron", (.60, .59, .55), .7, scale=14), "lens": self._lens(),
                      "blue": P("s1_blue", (.02, .06, .26), .45, scale=8), "yellow": P("s1_yel", (.80, .55, .04), .45, scale=8)}
        self._bus(M)
        self._wings(M)
        self._thruster(M)
        self.update(self.tstill)

    @staticmethod
    def _lens():
        k = S.Nodes("s1_lens")
        k.put(k.b.inputs["Base Color"], (.010, .012, .030))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Coat Weight"].default_value = .04, 1.
        return k.m

    def _bus(self, M):
        a, b, h = .54, .50, .52
        c = .055                                                                                # 切角
        O = [(a - c, b), (-a + c, b), (-a, b - c), (-a, -b + c), (-a + c, -b), (a - c, -b), (a, -b + c), (a, b - c)]
        polys, big = [], []
        rng = random.Random(3)
        for i in range(8):
            p, q = O[i], O[(i + 1) % 8]
            L = math.dist(p, q)
            rows = [(-h, h)] if L < .2 else [(-h, -.10), (-.10, h)]
            for z0, z1 in rows:
                poly = [(*p, z0), (*q, z0), (*q, z1), (*p, z1)]
                n = (Vector(poly[1]) - Vector(poly[0])).cross(Vector(poly[2]) - Vector(poly[1])).normalized()
                for w in (split(poly, n, .62, rng) if L > .2 else [poly]):
                    polys.append((w, 1 if abs(n.x) > .9 and rng.random() < .5 else 0))
                    big.append((w, n))
        for z, o in ((h, O), (-h, O[::-1])):
            poly = [(*q, z) for q in o]
            for w in split(poly, Vector((0, 0, 1 if z > 0 else -1)), .62, rng):
                polys.append((w, 1 if z < 0 else 0))
                big.append((w, Vector((0, 0, 1 if z > 0 else -1))))
        blanket("s1_mli", polys, [M["gold"], M["black"]], self.root, step=.0095, amp=.85, cell=.13, lift=.006, inset=.003, pillow=.016, seed=70, backing=M["gap"], calm=.72)
        tape("s1_tape", big, .013, M["gold"], self.root, .009, 4)
        sp = []
        for w, n in big:
            P_ = [Vector(x) for x in w]
            m = sum(P_, Vector()) / len(P_)
            for p, q in zip(P_, P_[1:] + P_[:1]):
                k = max(1, int((q - p).length / .10))
                sp += [((p + (q - p) * (j + .5) / k) + (m - p - (q - p) * (j + .5) / k).normalized() * .020 + n * .012, n) for j in range(k)]
        C.rivets("s1_btn", sp, .0048, M["ti"], self.root, 8)
        # ±Y 兩面的散熱鏡片（一格一格的小鏡子）
        for sy in (-1, 1):
            e = B.empty("osr", self.root, (-.10, sy * (b + .056), -.30), None)
            e.rotation_euler = (math.radians(90 if sy < 0 else -90), 0, 0)
            block((0, 0, -.006), (.62, .30, .014), [M["dark"]], e, .003)
            mir = cells("osr", 12, 6, .58, .27, B.empty("oe", e, (-.29, 0, 0)), .004, 5 + sy)
            mir.data.materials.clear()
            mir.data.materials.append(M["silver"])
        # 頂面：發射介面環、測控天線、星象儀、相機、電纜
        e = B.empty("ring", self.root, (0, 0, h), (0, 0, 1))
        C.finish(B.Bathysphere._ring(e, [(.012, .300), (.060, .300), (.060, .325), (.072, .325), (.072, .285), (.012, .285)], M["ti"], 96), .002, None, 2)
        B.hexbolts("rb", [((.312 * math.cos(TAU * k / 32), .072, .312 * math.sin(TAU * k / 32)), (0, 1, 0), 0) for k in range(32)], .006, .006, M["dark"], e)
        for x, y, tilt in ((.36, .32, .5), (-.36, -.34, -.5)):                                  # 星象儀：黑色喇叭形遮光罩
            g = B.empty("st", self.root, (x, y, h + .03), (tilt, .25, 1))
            C.finish(drum([(0, .045), (.05, .045), (.055, .036), (.16, .062), (.162, .058), (.06, .030)], 40, [M["dark"]], g), .002, None, 1)
            block((0, -.01, 0), (.13, .05, .13), [M["white"]], g, .006)
        g = B.empty("cam", self.root, (.05, b + .045, .24), (0, 1, 0))                             # AMIE 小相機
        block((0, 0, 0), (.15, .10, .13), [M["dark"]], g, .008)
        C.finish(drum([(.05, .040), (.13, .044), (.134, .038), (.07, .030)], 40, [M["dark"]], g), .002, None, 1)
        drum([(.075, .031), (.082, .012)], 32, [M["lens"]], g)
        for sx in (-1, 1):                                                                       # 中增益天線＋兩支等離子探測桿
            g = B.empty("mga", self.root, (sx * .22, -b - .03, .28), (0, -1, .15))
            C.finish(drum([(0, .03), (.05, .03), (.06, .085), (.075, .085)], 36, [M["white"]], g), .003, None, 2)
            q = [(sx * .30, sx * .42, h + .01), (sx * .42, sx * .52, h + .10), (sx * .58, sx * .84, h + .30)]
            B.tube("boom", B.spline(q, 24), .007, M["ti"], self.root, 10)
            C.finish(drum([(-.05, .014), (.05, .014)], 18, [M["yellow"]], B.empty("tip", self.root, q[-1], Vector(q[-1]) - Vector(q[1]))), .003, None, 2)
        for k in range(5):
            y = -.30 + .035 * k
            B.tube("har", B.spline([(-.30 + .02 * k, y, h + .016), (-.05, y + .04 * math.sin(k), h + .030), (.22, y + .03, h + .022), (.42, y - .03 * k + .05, h + .016)], 30), .006, M["white" if k % 2 else "blue"], self.root, 8)
        block((.12, -.33, h + .04), (.20, .14, .07), [M["silver"]], self.root, .006)
        for sx in (-1, 1):                                                                       # 四具小推進器
            for sy in (-1, 1):
                g = B.empty("rcs", self.root, (sx * .42, sy * .38, -h - .01), (sx * .4, sy * .4, -1))
                C.finish(drum([(0, .016), (.03, .014), (.04, .010), (.09, .026)], 24, [M["ti"]], g), .002, None, 1)

    def _wings(self, M):
        self.wing = []
        W, H, YK = self.PW, self.PH, self.YK
        for sx in (1, -1):
            sada = B.empty("sada", self.root, (sx * .555, 0, .05))
            if sx < 0:
                sada.rotation_euler = (0, 0, math.pi)
            spin = B.empty("spin", sada)
            C.finish(drum([(-.02, .085), (.05, .085), (.055, .060), (.11, .060)], 48, [M["ti"]], B.empty("sd", spin, (0, 0, 0), (1, 0, 0))), .004, None, 2)
            hinge = B.empty("h0", spin, (.12, 0, 0))
            for s in (-1, 1):                                                                    # 三角形支架
                bar((0, s * .04, 0), (YK, s * H * .36, 0), .014, M["cfrp"], hinge, 14)
            bar((YK * .55, -H * .215, 0), (YK * .55, H * .215, 0), .010, M["cfrp"], hinge, 12)
            bar((YK, -H * .42, 0), (YK, H * .42, 0), .014, M["cfrp"], hinge, 14)
            J, par, x = [hinge], hinge, YK
            for k in range(3):
                h = B.empty("h%d" % (k + 1), par, (x, 0, 0))
                block((W / 2 + .02, 0, 0), (W - .01, H, .022), [M["cfrp"]], h, .003)
                cells("cells", 24, 14, W - .07, H - .06, B.empty("ce", h, (.055, 0, .012)), .0025, 11 + k + sx, M["ti"])
                for y in (-H * .36, -H * .12, H * .12, H * .36):                                   # 鉸鏈
                    C.finish(drum([(-.035, .015), (.035, .015)], 18, [M["ti"]], B.empty("hg", h, (.0, y, 0), (0, 1, 0))), .003, None, 2)
                    block((.045, y, .0), (.07, .05, .030), [M["ti"]], h, .004)
                for y in (-H * .25, 0, H * .25):                                                   # 背面電纜與壓點
                    B.tube("pc", [(.06, y, -.016), (W * .5, y + .02, -.017), (W - .05, y, -.016)], .005, M["yellow" if y else "blue"], h, 8)
                for x_ in (.45, W - .45):
                    for y in (-H * .3, H * .3):
                        C.finish(drum([(-.018, .030), (.018, .030)], 24, [M["ti"]], B.empty("hd", h, (x_, y, 0), (0, 0, 1))), .003, None, 2)
                J.append(h)
                par, x = h, W + .02
            self.wing.append((spin, J, sx))

    def _thruster(self, M):
        g = self.gim = B.empty("gimbal", self.root, (0, 0, -.60), (0, 0, -1))
        for a in range(3):
            q = TAU * a / 3
            bar((.17 * math.cos(q), -.06, .17 * math.sin(q)), (.085 * math.cos(q + .5), .03, .085 * math.sin(q + .5)), .008, M["ti"], g, 10)
        C.finish(drum([(-.02, .105), (.075, .105), (.085, .098)], 72, [M["dark"]], g), .004, None, 2)
        for q in range(4):                                                                       # 外磁線圈
            t = TAU * q / 4 + TAU / 8
            C.finish(drum([(.00, .026), (.075, .026)], 28, [M["ti"]], B.empty("coil", g, (.125 * math.cos(t), 0, .125 * math.sin(t)))), .003, None, 2)
        C.finish(B.Bathysphere._ring(g, [(.060, .086), (.100, .086), (.100, .074), (.060, .074)], M["boron"], 72), .002, None, 2)
        C.finish(B.Bathysphere._ring(g, [(.060, .046), (.100, .046), (.100, .034), (.060, .034)], M["boron"], 72), .002, None, 2)
        C.finish(drum([(.06, .032), (.096, .032), (.100, .028)], 48, [M["ti"]], g), .002, None, 2)
        k = S.Nodes("s1_anode")
        self.an = k.N.new("ShaderNodeValue").outputs[0]
        k.put(k.b.inputs["Emission Color"], (.25, .52, 1.))
        k.put(k.b.inputs["Base Color"], (.05, .05, .06))
        k.L.new(self.an, k.b.inputs["Emission Strength"])
        n = 72
        S.mesh("anode", [(r * math.cos(TAU * j / n), .088, r * math.sin(TAU * j / n)) for r in (.045, .075) for j in range(n)], [(j, (j + 1) % n, n + (j + 1) % n, n + j) for j in range(n)], k.m, g, rest=False)
        c = B.empty("cath", g, (.155, .06, 0), (-.35, 1, 0))                                      # 中和陰極
        C.finish(drum([(-.05, .014), (.05, .014), (.055, .008)], 20, [M["ti"]], c), .002, None, 2)
        self.pl = [LunarModule._plume(self, g, .095, .060, 1.5, (.20, .42, 1.), .34), LunarModule._plume(self, g, .095, .030, .42, (.30, .58, 1.), 1.8)]
        d = bpy.data.lights.new("xe", "POINT")
        d.color, d.shadow_soft_size, d.energy = (.35, .58, 1.), .06, 0
        self.lamp = bpy.data.objects.new("xe", d)
        bpy.context.scene.collection.objects.link(self.lamp)
        self.lamp.parent, self.lamp.location = g, (0, .22, 0)

    def fold(self, t, k):
        """第 k 個鉸鏈還剩多少沒展開（1 → 0）：外側晚一點開始，到位後小幅阻尼擺動。"""
        u = (t - self.T1 - .42 * k) / 4.4
        q = 1 - float(S.smooth(np.array(u), 0, 1))
        v = max(0., t - self.T1 - .42 * k - 4.0)
        return q + .016 * math.exp(-v * 1.1) * math.sin(v * 5.2) * float(S.smooth(np.array(v), 0, .5))

    def update(self, t):
        for spin, J, sx in self.wing:
            f = [self.fold(t, k) for k in range(4)]
            for h, a in zip(J, (90 * f[0], -178 * f[1], 178 * f[2], -178 * f[3])):
                h.rotation_euler = (0, -math.radians(a), 0)
            on = float(S.smooth(np.array(t), self.T1 + 5.6, self.T1 + 9.))
            spin.rotation_euler = (-sx * on * (.62 + .05 * math.sin(t * .35)), 0, 0)
        g = float(S.smooth(np.array(t), self.T2, self.T2 + .35))
        p = float(S.smooth(np.array(t), self.T2 + .25, self.T2 + 1.3))
        fl = 1 + .035 * math.sin(t * 41) + .03 * math.sin(t * 67 + 1)
        self.an.default_value = (1.5 + 3. * math.exp(-max(0., t - self.T2) * 4)) * g * fl
        for (o, amp), s in zip(self.pl, (1, 1)):
            amp.default_value = p * fl
            o.hide_render = p < .01
        self.lamp.data.energy = 2.2 * p * fl
        gx, gy = .05 * math.sin(t * .9), .05 * math.sin(t * .7 + 1)
        self.gim.rotation_euler = (Matrix.Rotation(gx, 3, "X") @ Matrix.Rotation(gy, 3, "Y") @ Vector((0, 0, -1)).to_track_quat("Y", "Z").to_matrix()).to_euler()
        self.root.rotation_euler = (.10 + .03 * math.sin(t * .31), .16 + .04 * math.sin(t * .23 + 1), -.62 + .016 * t)

# ---------------------------------------------------------------- Luna 2
def polished(name, col, rough=.13, seams=()):
    """拋光鋁鎂合金球殼：細拉絲＋指紋般的霧面、淺刮痕。"""
    k = S.Nodes(name)
    tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    k.put(k.b.inputs["Base Color"], k.mix(k.ramp(k.noise(tc, 3.2, 6, .62), .38, .70), col, tuple(c * .93 for c in col)))
    k.b.inputs["Metallic"].default_value = 1.
    k.put(k.b.inputs["Roughness"], k.math("ADD", k.ramp(k.noise(tc, 5.5, 7, .66), .35, .72, rough - .02, rough + .03), k.ramp(k.noise(tc, 60, 4, .6), .4, .7, 0, .03)))
    n = k.bump(k.noise(tc, 9, 4, .5), .06, .006)
    k.put(k.b.inputs["Normal"], k.bump(k.noise(tc, 150, 2, .5), .05, .0015, n))
    return k.m


class Luna2:
    """Luna 2（1959，照 NASA NSSDCA 圖與博物館複製品）：直徑約 0.9 公尺的鋁鎂合金加壓球，兩個半球用法蘭鎖起來，
    上半球一根磁強計桿、四支鞭狀天線，下半球有離子阱和儀器口。update(t)：自旋（真的沒有姿態控制）、天線因自旋微彎甩動，最後鈉雲的橘光掃過。"""
    tstill, t0, dt = 2.0, .4, .42
    R = .45

    def __init__(self, parent=None):
        P = C.paint
        self.root = B.empty("luna2", parent)
        self.body = b = B.empty("body", self.root)
        M = self.M = {"shell": polished("l2_shell", (.80, .80, .79), .11), "ring": P("l2_ring", (.50, .51, .52), .28, 1, scale=5, grime=.12), "dark": P("l2_dark", (.030, .031, .035), .42, .4, scale=8),
                      "steel": P("l2_steel", (.62, .62, .61), .22, 1, scale=6, grime=.10), "brass": P("l2_brass", (.66, .44, .17), .28, 1, scale=8, grime=.2),
                      "white": P("l2_white", (.74, .74, .71), .5, scale=6, grime=.12), "gap": P("l2_gap", (.012, .012, .014), .8), "red": P("l2_red", (.50, .035, .025), .45, scale=6)}
        R = self.R
        # 球殼：每個半球八片瓜瓣板，焊縫微微凸起、縫旁一圈熱變色
        a = np.linspace(-math.pi / 2 + .02, math.pi / 2 - .02, 200)

        def sec(Y, A):
            r = np.sqrt(np.maximum(R * R - Y * Y, 0))
            return r * np.cos(A), r * np.sin(A)

        def relief(V, A):
            lat = np.arcsin(np.clip(V[..., 1] / R, -1, 1))
            m = np.abs((A / TAU * 8 + (lat > 0) * .5) % 1 - .5) * TAU / 8 * np.cos(lat) * R
            cap = np.abs(np.abs(lat) - 1.02) * R
            weld = np.exp(-(np.minimum(np.where(np.abs(lat) < 1.02, m, 9.), cap) / .0035) ** 2)
            rip = 1 + .35 * np.sin(np.where(m < cap, lat, A) * 260)
            return .0008 * weld + .0009 * S.fbm(V.reshape(-1, 3), 7, 3, 3).reshape(A.shape)
        e = self.e = B.empty("ax", b, (0, 0, 0), (0, 0, 1))
        S.loft("l2_shell", R * np.sin(a), sec, M["shell"], e, 384, relief)
        # 赤道法蘭：兩片環、墊圈、48 根螺栓
        C.finish(B.Bathysphere._ring(e, [(-.020, R + .034), (-.003, R + .034), (-.003, R - .01), (-.020, R - .01)], M["ring"], 160), .003, None, 2)
        C.finish(B.Bathysphere._ring(e, [(.003, R + .034), (.020, R + .034), (.020, R - .01), (.003, R - .01)], M["ring"], 160), .003, None, 2)
        B.Bathysphere._ring(e, [(-.004, R + .028), (.004, R + .028), (.004, R), (-.004, R)], M["dark"], 160)
        for sg in (-1, 1):
            B.hexbolts("l2b", [(((R + .019) * math.cos(TAU * k / 48), sg * .020, (R + .019) * math.sin(TAU * k / 48)), (0, sg, 0), k) for k in range(48)], .0062, .0066, M["steel"], e)
        self.wh = []

        def at(lat, lon, h=0.):
            q = (R + h) * math.cos(lat)
            return Vector((q * math.cos(lon), (R + h) * math.sin(lat), q * math.sin(lon)))
        # 頂端：磁強計桿、底座、斜撐
        c = B.empty("top", e, (0, R - .012, 0))
        C.finish(drum([(0, .115), (.018, .115), (.024, .085), (.050, .080), (.056, .045)], 64, [M["ring"]], c), .003, None, 2)
        B.hexbolts("tb", [((.099 * math.cos(TAU * k / 16), .018, .099 * math.sin(TAU * k / 16)), (0, 1, 0), 0) for k in range(16)], .005, .005, M["steel"], c)
        C.finish(drum([(.05, .017), (.44, .012)], 28, [M["steel"]], c), .002, None, 1)
        for y in (.16, .29):
            C.finish(drum([(y, .021), (y + .018, .021)], 28, [M["brass"]], c), .002, None, 2)
        C.finish(drum([(.44, .030), (.445, .036), (.60, .036), (.615, .024), (.62, .010)], 44, [M["white"]], c), .003, None, 2)
        for y in (.465, .575):
            C.finish(drum([(y, .0372), (y + .008, .0372)], 44, [M["red"]], c), .001, None, 1)
        for k in range(3):
            t = TAU * k / 3
            bar((.068 * math.cos(t), .05, .068 * math.sin(t)), (.013 * math.cos(t), .21, .013 * math.sin(t)), .005, M["steel"], c, 10)
        # 四支鞭狀天線（根部絕緣座＋彈簧）
        for k in range(4):
            lon = TAU * k / 4 + .4
            p, n = at(.92, lon), at(.92, lon).normalized()
            q = B.empty("wb", e, p, n + Vector((0, .35, 0)))
            C.finish(drum([(-.02, .032), (.012, .032), (.018, .022), (.05, .018), (.056, .012)], 32, [M["dark"]], q), .002, None, 2)
            P_ = [(.013 * math.cos(j * .62), .052 + .0011 * j, .013 * math.sin(j * .62)) for j in range(60)]
            B.tube("spr", P_, .0024, M["steel"], q, 6)
            y = np.linspace(.05, 1.12, 40)
            V0 = np.stack([y * 0, y, y * 0], 1)
            o = B.tube("whip", V0, np.linspace(.0050, .0022, 40), M["steel"], q, 10)
            tip = C.finish(drum([(1.118, .003), (1.122, .007), (1.134, .007), (1.138, .003)], 14, [M["brass"]], q, "tip"), .001, None, 1)
            self.wh.append((o, np.array([tuple(v.co) for v in o.data.vertices]), tip, k))
        # 儀器口：離子阱（圓盤網罩）、閃爍計數器筒、加壓閥、接頭、標牌
        for lat, lon, kind in ((-.42, .9, "trap"), (-.42, 2.47, "trap"), (-.42, 4.04, "trap"), (-.42, 5.61, "trap"), (.34, 1.6, "port"), (.40, 4.6, "port"), (.30, 3.1, "tube"), (-.95, 0.2, "tube"), (.36, .15, "plug")):
            n = at(lat, lon).normalized()
            q = B.empty(kind, e, at(lat, lon, -.006), n)
            if kind == "trap":
                C.finish(B.Bathysphere._ring(q, [(0, .056), (.026, .056), (.026, .046), (0, .046)], M["ring"], 56), .002, None, 2)
                drum([(.006, .046), (.010, .046)], 40, [M["gap"]], q)
                for g in np.linspace(-.036, .036, 9):
                    L = math.sqrt(.045 ** 2 - g * g)
                    bar((g, .020, -L), (g, .020, L), .0011, M["brass"], q, 6)
                    bar((-L, .021, g), (L, .021, g), .0011, M["brass"], q, 6)
                B.hexbolts("tr", [((.051 * math.cos(TAU * j / 8), .026, .051 * math.sin(TAU * j / 8)), (0, 1, 0), 0) for j in range(8)], .0032, .003, M["steel"], q)
            elif kind == "port":
                C.finish(drum([(0, .075), (.012, .075), (.016, .066), (.026, .060)], 56, [M["ring"]], q), .002, None, 2)
                B.hexbolts("po", [((.068 * math.cos(TAU * j / 12), .014, .068 * math.sin(TAU * j / 12)), (0, 1, 0), 0) for j in range(12)], .0042, .004, M["steel"], q)
                bar((-.03, .036, 0), (.03, .036, 0), .005, M["steel"], q)
            elif kind == "tube":
                C.finish(drum([(0, .040), (.010, .040), (.012, .026), (.085, .026), (.090, .020), (.094, .020)], 40, [M["white"]], q), .002, None, 2)
                C.finish(drum([(.05, .0275), (.06, .0275)], 40, [M["red"]], q), .001, None, 1)
            else:
                C.finish(drum([(0, .030), (.02, .030), (.026, .022)], 36, [M["dark"]], q), .002, None, 2)
                g = [at(lat, lon, .012), at(lat - .15, lon + .10, .022), at(.10, lon + .16, .030), at(.05, lon + .17, .036)]
                B.tube("cab", B.spline(g, 36), .0055, M["dark"], e, 10)
        self.update(self.tstill)

    def update(self, t):
        w = 2.1
        self.root.rotation_euler = (.38 + .15 * math.sin(t * 1.15), .22 + .15 * math.cos(t * 1.15), 0)      # 自旋軸畫小圓錐（進動）
        self.root.location = (.30 - .16 * t + .02 * t * t, .60 - .30 * t, .10 * math.sin(t * .5))            # 由近掠過、漸遠
        self.body.rotation_euler = (0, 0, w * t)
        for o, V, tip, k in self.wh:
            y = np.clip((V[:, 1] - .05) / 1.07, 0, 1)
            a = .035 * math.sin(t * 6.1 + k * 1.57) + .02 * math.sin(t * 9.7 + k)
            b = .050 + .020 * math.sin(t * 5.3 + k * 2.1)
            n = V.copy()
            n[:, 0] += a * y ** 2
            n[:, 2] += b * y ** 2
            o.data.vertices.foreach_set("co", n.astype("f").ravel())
            o.data.update()
            tip.location = (a, 0, b)


# ---------------------------------------------------------------- New Horizons
class NewHorizons:
    """New Horizons（照 NASA／JHUAPL 圖）：三角形扁箱包金箔、上面 2.1 公尺碟形天線、一角伸出黑色核電池 RTG，儀器在側面。
    update(t)：小推進器一噴、整艘慢慢轉到對準方向，碟面掃過陽光。"""
    tstill, t0, dt = 4.2, 1., .75

    def __init__(self, parent=None):
        P = C.paint
        self.root = B.empty("nh", parent)
        M = self.M = {"gold": foil_mat("nh_gold", (.60, .27, .040), (.90, .54, .13), .14), "copper": foil_mat("nh_cop", (.48, .13, .025), (.78, .32, .07), .15), "gap": P("nh_gap", (.010, .010, .012), .8),
                      "black": P("nh_black", (.022, .022, .025), .55, .2, scale=7), "white": P("nh_white", (.78, .78, .755), .42, scale=2.2, grime=.08, micro=.03), "ti": P("nh_ti", (.52, .53, .54), .28, 1, scale=5, grime=.10),
                      "silver": foil_mat("nh_silver", (.60, .60, .58), (.85, .85, .83), .18), "dark": P("nh_dark", (.035, .036, .04), .4, .4, scale=8), "lens": Smart1._lens(), "cfrp": P("nh_cfrp", (.024, .025, .028), .36, .1, coat=.3, scale=10)}
        # 三角箱：三個長邊、三個切角
        T = [(-1.02, .30), (-1.02, -.30), (-.20, -1.02), (.30, -1.02), (1.12, -.24), (1.12, .24), (.30, 1.02), (-.20, 1.02)]
        T = T if sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(T, T[1:] + T[:1])) > 0 else T[::-1]
        h, rng = .34, random.Random(5)
        polys, seams = [], []

        def add(poly, n, m, size=.62):
            for w in split(poly, n, size, rng):
                polys.append((w, m if rng.random() > .12 else 1 - m))
                seams.append((w, n))
        for a, b in zip(T, T[1:] + T[:1]):
            n = Vector((b[1] - a[1], a[0] - b[0], 0)).normalized()
            add([(*a, -h), (*b, -h), (*b, h), (*a, h)], n, 0)
        add([(*p, h) for p in T], Vector((0, 0, 1)), 0)
        add([(*p, -h) for p in T[::-1]], Vector((0, 0, -1)), 1)
        blanket("nh_mli", polys, [M["gold"], M["copper"]], self.root, step=.0125, amp=.95, cell=.17, lift=.007, inset=.003, pillow=.024, seed=120, backing=M["gap"], calm=.78)
        tape("nh_tape", seams, .016, M["gold"], self.root, .010, 6)
        sp = []
        for w, n in seams:
            Q = [Vector(x) for x in w]
            m = sum(Q, Vector()) / len(Q)
            for p, q in zip(Q, Q[1:] + Q[:1]):
                k = max(1, int((q - p).length / .30))
                sp += [((p + (q - p) * (j + .5) / k) + (m - p - (q - p) * (j + .5) / k).normalized() * .024 + n * .015, n) for j in range(k)]
        C.rivets("nh_btn", sp, .0055, M["ti"], self.root, 8)
        self._dish(M)
        self._rtg(M)
        self._instruments(M)
        self.update(self.tstill)

    def _dish(self, M):
        e = B.empty("hga", self.root, (0, 0, .34), (0, 0, 1))
        for k in range(6):                                                                       # 支撐架
            a, b = TAU * k / 6, TAU * (k + (.5 if k % 2 else -.5)) / 6
            bar((.62 * math.cos(a), .01, .62 * math.sin(a)), (.50 * math.cos(b), .30, .50 * math.sin(b)), .014, M["cfrp"], e, 14)
            C.finish(drum([(0, .034), (.016, .034)], 24, [M["ti"]], B.empty("ft", e, (.62 * math.cos(a), 0, .62 * math.sin(a)), (0, 1, 0))), .002, None, 2)
        R, f = 1.05, .74
        q = np.linspace(.06, R, 40)
        y0 = .24
        prof = [(y0 + r * r / (4 * f), r) for r in q]
        o = drum(prof + [(y - .016, r) for y, r in reversed(prof)], 160, [M["white"]], e, "refl")
        B.bm_fix(o)
        C.finish(o, .003, None, 2)
        C.finish(B.Bathysphere._ring(e, [(prof[-1][0] - .030, R + .010), (prof[-1][0] + .004, R + .010), (prof[-1][0] + .004, R - .012), (prof[-1][0] - .030, R - .012)], M["ti"], 160), .003, None, 2)
        for k in range(12):                                                                      # 背肋、背環
            t = TAU * k / 12
            B.tube("rib", [(r * math.cos(t), y - .026, r * math.sin(t)) for y, r in prof[4:]], .011, M["cfrp"], e, 8)
        for r in (.42, .78):
            y = y0 + r * r / (4 * f) - .034
            B.tube("rr", [(r * math.cos(TAU * j / 96), y, r * math.sin(TAU * j / 96)) for j in range(97)], .010, M["cfrp"], e, 8)
        for r in np.linspace(.30, .96, 4):                                                       # 正面細接縫
            y = y0 + r * r / (4 * f) + .0012
            B.tube("sm", [(r * math.cos(TAU * j / 128), y, r * math.sin(TAU * j / 128)) for j in range(129)], .0018, M["dark"], e, 5)
        # 副反射面＋中增益天線：三腳架
        for k in range(3):
            t = TAU * k / 3 + .3
            r = .70
            bar((r * math.cos(t), y0 + r * r / (4 * f), r * math.sin(t)), (.13 * math.cos(t), 1.03, .13 * math.sin(t)), .011, M["white"], e, 14)
        C.finish(drum([(.985, .06), (1.00, .15), (1.04, .165), (1.055, .165), (1.06, .10), (1.16, .10)], 64, [M["white"]], e), .003, None, 2)
        C.finish(drum([(1.16, .06), (1.17, .15), (1.185, .15)], 56, [M["white"]], e), .003, None, 2)
        for k in range(3):
            t = TAU * k / 3
            bar((.07 * math.cos(t), 1.18, .07 * math.sin(t)), (.018 * math.cos(t), 1.36, .018 * math.sin(t)), .006, M["ti"], e, 10)
        C.finish(drum([(1.35, .030), (1.42, .030), (1.44, .012)], 28, [M["dark"]], e), .003, None, 2)
        C.finish(drum([(.23, .11), (.29, .11), (.30, .075), (.42, .055), (.43, .045)], 48, [M["ti"]], e), .003, None, 2)

    def _rtg(self, M):
        g = B.empty("rtg", self.root, (1.14, 0, -.02), (1, 0, -.10))
        C.finish(drum([(0, .24), (.03, .24), (.05, .15), (.16, .13)], 56, [M["ti"]], g), .004, None, 2)
        B.hexbolts("rg", [((.21 * math.cos(TAU * k / 16), .03, .21 * math.sin(TAU * k / 16)), (0, 1, 0), 0) for k in range(16)], .010, .010, M["dark"], g)
        C.finish(drum([(.15, .13), (.17, .16), (1.18, .16), (1.20, .13), (1.23, .10)], 64, [M["black"]], g), .006, None, 2)
        for k in range(8):                                                                       # 八片散熱鰭
            t = TAU * k / 8 + TAU / 16
            c, n = Vector((math.cos(t), 0, math.sin(t))), Vector((-math.sin(t), 0, math.cos(t))) * .006
            pts = [c * .15 + Vector((0, .20, 0)), c * .36 + Vector((0, .26, 0)), c * .36 + Vector((0, 1.10, 0)), c * .15 + Vector((0, 1.16, 0))]
            o = S.mesh("fin", [p - n for p in pts] + [p + n for p in pts], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], M["black"], g, rest=False)
            B.bm_fix(o)
            C.finish(o, .003, None, 2)
            B.tube("cool", [tuple(c * .362 + Vector((0, y, 0))) for y in np.linspace(.25, 1.11, 12)], .009, M["ti"], g, 8)
        for y in (.30, .68, 1.06):
            C.finish(drum([(y - .012, .168), (y + .012, .168)], 64, [M["ti"]], g), .003, None, 2)
            B.hexbolts("rh", [((.166 * math.cos(TAU * k / 16), y, .166 * math.sin(TAU * k / 16)), (math.cos(TAU * k / 16), 0, math.sin(TAU * k / 16)), 0) for k in range(16)], .006, .006, M["dark"], g)

    def _instruments(self, M):
        r = self.root
        g = B.empty("lorri", r, (.30, 1.03, -.02), (-.05, 1, 0))                                  # LORRI 望遠鏡：深筒＋門
        block((0, .02, 0), (.42, .06, .42), [M["silver"]], g, .012)
        C.finish(B.Bathysphere._ring(g, [(.05, .165), (.20, .165), (.20, .150), (.05, .150)], M["black"], 72), .003, None, 2)
        drum([(.055, .150), (.060, .150)], 56, [M["dark"]], g)
        drum([(.066, .135), (.075, .02)], 56, [M["lens"]], g)
        C.finish(drum([(.09, .045), (.12, .045)], 32, [M["ti"]], g), .003, None, 2)
        for k in range(3):
            t = TAU * k / 3
            bar((.045 * math.cos(t), .11, .045 * math.sin(t)), (.150 * math.cos(t), .11, .150 * math.sin(t)), .004, M["ti"], g, 8)
        d = B.empty("door", g, (0, .19, -.18), (0, .25, -1))
        C.finish(drum([(0, .172), (.014, .172)], 64, [M["silver"]], B.empty("dd", d, (0, .19, .02), (0, 0, 1))), .004, None, 2)
        for x in (-.10, .10):                                                                    # 鏡筒門的鉸鏈支臂
            bar((x, .02, -.20), (x, .19, -.205), .011, M["ti"], g, 12)
        bar((-.13, .19, -.205), (.13, .19, -.205), .014, M["ti"], g, 14)
        for x, z, s in ((-.34, .10, .15), (-.34, -.14, .11), (-.62, .02, .13)):                    # Ralph／Alice 等小儀器
            g = B.empty("ins", r, (x, .80 if x < -.5 else .98, z), (-.6 if x < -.5 else -.1, 1, 0))
            block((0, .05, 0), (s * 1.4, .13, s * 1.2), [M["black"]], g, .008)
            C.finish(drum([(.10, s * .40), (.17, s * .46), (.172, s * .40), (.11, s * .30)], 40, [M["ti"]], g), .002, None, 1)
            drum([(.115, s * .30), (.120, s * .1)], 32, [M["lens"]], g)
        for sy in (-1, 1):                                                                       # 星象儀、推進器組
            g = B.empty("st", r, (-1.03, sy * .16, .14), (-1, sy * .2, .3))
            C.finish(drum([(0, .055), (.05, .055), (.055, .045), (.20, .075), (.202, .069), (.07, .035)], 44, [M["black"]], g), .002, None, 1)
        self.jets = []
        for x, y, z, dx, dy in ((-.24, 1.0, .30, -.2, 1), (-.24, -1.0, .30, -.2, -1), (.92, .48, -.30, .8, .9), (.92, -.48, -.30, .8, -.9)):
            block((x, y, z), (.12, .09, .10), [M["silver"]], r, .010)
            for dz in (-.5, .5):
                j = B.empty("jet", r, (x + dx * .05, y + dy * .05, z), (dx, dy, dz))
                C.finish(drum([(.0, .020), (.03, .017), (.045, .011), (.10, .030), (.104, .030)], 28, [M["ti"]], j), .002, None, 1)
                self.jets.append((LunarModule._plume(self, j, .104, .016, .30, (.70, .80, 1.), .55), y > 0, dz > 0))
        for k in range(4):                                                                       # 電纜束
            y = -.62 + .03 * k
            B.tube("har", B.spline([(-.75, y * .4, .385), (-.60, y * .6, .425), (-.40, y * .85, .432), (.0, y, .432), (.55, y * .9 + .02, .432), (.85, y * .5, .425), (.98, y * .3, .385)], 70), .008, M["white" if k % 2 else "dark"], r, 8)
        for x, y in ((-.40, -.49), (.0, -.575), (.50, -.50)):                                    # 固定夾：把整束架高在箔面上方（箔會鼓起，貼著走會一截一截沉進去）
            block((x, y, .395), (.030, .17, .075), [M["ti"]], r, .004)
        for x, y in ((-.75, -.23), (.98, -.17)):                                                 # 電纜兩端的接頭盒
            block((x, y, .372), (.11, .20, .06), [M["silver"]], r, .008)
            B.hexbolts("cb", [((x + a * .04, y + b * .08, .402), (0, 0, 1), 0) for a in (-1, 1) for b in (-1, 1)], .006, .006, M["ti"], r)

    def update(self, t):
        q = float(S.smooth(np.array(t), 1.0, 7.5))
        self.root.rotation_euler = (-.62 + .30 * q, .18 - .30 * q, .25 + .85 * q)
        on1 = float(S.smooth(np.array(t), 1.0, 1.1) * (1 - S.smooth(np.array(t), 2.3, 2.4)))
        on2 = float(S.smooth(np.array(t), 6.1, 6.2) * (1 - S.smooth(np.array(t), 7.4, 7.5)))
        for (o, amp), a, b in self.jets:
            v = (on1 if a == b else on2) * float(S.smooth(np.array(math.sin(t * 15.7)), -.35, -.15))      # 短脈衝
            amp.default_value = v
            o.hide_render = v < .01


def rng_keep(ph):
    return (ph * 7.31) % 1


VIEWS = {"Luna2": [((1.9, 2.6, .85), (0, 0, .28), 32), ((.62, .95, .30), (0, 0, .02), 40), ((-1.9, 1.5, -.6), (0, 0, .10), 34), ((.50, .62, .85), (0, .05, .42), 40)],
         "NewHorizons": [((4.1, 4.3, 1.9), (.45, .15, .12), 34), ((.9, 2.2, .55), (.1, .5, .05), 38), ((3.6, -2.4, -.9), (.3, 0, .1), 34), ((1.5, 1.6, 2.0), (.1, .1, .5), 38)],
         "Smart1": [((5.4, 6.2, 2.0), (0, 0, -.15), 27), ((1.25, 1.55, .75), (0, 0, .02), 38), ((-3.6, -3.4, -2.1), (0, 0, -.2), 30), ((.75, .95, -1.25), (0, 0, -.58), 42)],
         "LunarModule": [((9.8, 10.9, 2.3), (0, 0, 3.3), 36), ((3.6, 5.6, 3.1), (.35, .8, 3.25), 40), ((-9.0, -8.2, 3.4), (0, 0, 3.5), 36), ((3.1, 4.4, 5.2), (0, .6, 4.75), 40)]}
MVIEW = {"Luna2": ((1.9, 2.6, .85), (0, 0, .26), 32), "NewHorizons": ((4.3, 4.5, 2.0), (.45, .15, .12), 34), "Smart1": ((6.3, 7.1, 2.1), (0, 0, -.1), 24), "LunarModule": ((9.8, 11.0, 2.0), (0, 0, 3.5), 34)}
SUN = {"Luna2": (.95, .45, .50), "NewHorizons": (.55, .95, .70), "Smart1": (.85, .75, .55), "LunarModule": (.93, -.10, .40)}


def _demo(which, out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    a = globals()[which]()
    s = Vector(SUN[which]).normalized()
    lm = which == "LunarModule"
    studio_world(s, *([] if lm else [(.17, .19, .24)]))
    sunlight(s)
    if lm:
        S.area(Vector((-9, 6, 5)), (0, 0, 3.4), 7, 45, (.70, .80, 1), "DISK")
    else:
        S.area(Vector((-15, 9, -9)), (0, 0, 0), 12, 1500, (.45, .68, 1), "DISK")                  # 地球反光                     # 影子側的冷色補光
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.clip_start, cam.data.clip_end = .05, 3000
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 32 if mode == "still" else 16
    sc.eevee.use_raytracing = True
    o_ = sc.eevee.ray_tracing_options                                                       # 反射用全解析度，鋁箔的折線才不會糊
    o_.resolution_scale, o_.trace_max_roughness = "1", .30
    for k, v in (("shadow_ray_count", 2), ("shadow_step_count", 8)):
        if hasattr(sc.eevee, k):
            setattr(sc.eevee, k, v)
    sc.view_settings.view_transform = "AgX"
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def shot(v, name, lift=0.):
        p, tgt, lens = v
        cam.location, cam.data.lens = Vector(p), lens
        cam.rotation_euler = (Vector(tgt) + Vector((0, 0, lift)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
    if mode == "still":
        a.update(a.tstill)
        h = a.height(a.tstill) if lm else 0.
        for i, v in enumerate(VIEWS[which]):
            shot((Vector(v[0]) + Vector((0, 0, h if i in (1, 3) else 0)), v[1], v[2]), f"s{i}.png", h)
    else:
        for i in range(9):
            t = a.t0 + i * a.dt
            a.update(t)
            shot(MVIEW[which], f"m{i}.png", .45 * a.height(t) if lm else 0.)
    dg = bpy.context.evaluated_depsgraph_get()
    print("TRIS", sum(len(o.evaluated_get(dg).to_mesh().loop_triangles) for o in sc.objects if o.type == "MESH"))


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    _demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
