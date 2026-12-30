"""水裡的橋墩到底站在什麼上面（2026-12-30，頻道 B「Slicepedia」，20 秒循環格式）。
真實情境：河上的橋，貨車開過。河像水族箱一樣從中間切開，橋倒帶拆掉，再照真實順序蓋回來（Caltrans Foundation Manual 第 12 章）：
  1 鋼板樁圍一圈（圍堰）→ 2 抓斗挖掉裡面的泥 → 3 樁打穿泥層到岩盤 → 4 特密管在水下灌封底混凝土（管口埋在混凝土裡，由下往上把水頂開）
  → 5 抽乾 → 6 在乾的地方蓋基腳和橋墩 → 7 放水、拔掉鋼板樁、架橋面 → 貨車的重量沿橋墩、樁走到岩盤 → 合起來接回第 1 格。
顏色：橘色＝留下來承重的（橋面、橋墩、基腳、樁）；灰藍鋼＝臨時的圍堰；淺灰＝封底混凝土。
簡化：樁和鋼板加粗、數量減少、時間壓縮、尺寸是示意（不是某一座真的橋）；沒有岩盤的地方樁靠側面摩擦。
單位 m；橋沿 X、剖面是 y=0、觀眾在 -Y、水面 z=0。用法：Blender -b --factory-startup -noaudio -P world_how_bridge_pier.py -- params.json outdir
"""
import bpy, bmesh, math, json, sys, os, time, random
import numpy as np
from mathutils import Vector, Matrix, Quaternion

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = os.path.abspath(argv[1])
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
NF = 468
F0, F1 = P.get("frames", [1, NF])
sc.frame_start, sc.frame_end = 1, NF
STATS = {}
CLAY = P.get("clay", False)


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


C_MAIN = bpy.data.collections.new("pier"); sc.collection.children.link(C_MAIN)
C_ENV = bpy.data.collections.new("env"); sc.collection.children.link(C_ENV)


def ss(x, a=0.0, b=1.0):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def lerp(a, b, t): return a + (b - a) * t


def pchip(xs, ys, x):
    n = len(xs); h = [xs[i + 1] - xs[i] for i in range(n - 1)]; d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]; m = [0.0] * n
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    x = min(max(x, xs[0]), xs[-1]); i = min(n - 2, max(0, int(np.searchsorted(xs, x, "right")) - 1)); t = (x - xs[i]) / h[i]
    return (2 * t**3 - 3 * t * t + 1) * ys[i] + (t**3 - 2 * t * t + t) * h[i] * m[i] + (3 * t * t - 2 * t**3) * ys[i + 1] + (t**3 - t * t) * h[i] * m[i + 1]


def hx(h): h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def ramp(f, a, b): return float(ss(f, a, b))


# ---------------- 材質 ----------------
def nodes_of(m):
    nt = m.node_tree
    return nt, nt.nodes, nt.links, next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")


def new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    return m


def metal(name, col, rough=(0.18, 0.38), brush=40.0, scratch=0.04, metallic=1.0, grime=0.12, scale=1.0, emit=None):
    """金屬：拉長雜訊驅動粗糙度、高頻雜訊做細刮痕、低頻雜訊做髒污不均。"""
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Metallic"].default_value = metallic
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (brush * scale, 1.5 * scale, 1.5 * scale)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6.0; nz.inputs["Detail"].default_value = 10
    L.new(mp.outputs["Vector"], nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough[0]; mr.inputs["To Max"].default_value = rough[1]
    mr.inputs["From Min"].default_value = 0.3; mr.inputs["From Max"].default_value = 0.7
    L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 90.0; nz2.inputs["Detail"].default_value = 4
    L.new(mp.outputs["Vector"], nz2.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = scratch; bump.inputs["Distance"].default_value = 0.02
    L.new(nz2.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    mp3 = N.new("ShaderNodeMapping"); mp3.inputs["Scale"].default_value = (scale * 0.35,) * 3
    L.new(tc.outputs["Object"], mp3.inputs["Vector"])
    nz3 = N.new("ShaderNodeTexNoise"); nz3.inputs["Scale"].default_value = 1.2; nz3.inputs["Detail"].default_value = 5
    L.new(mp3.outputs["Vector"], nz3.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.32, (*[c * (1 - grime * 2) for c in col], 1)
    e[1].position, e[1].color = 0.72, (*col, 1)
    L.new(nz3.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 0.0
    return m


def cast_alu(name, col=(0.56, 0.56, 0.54)):
    """鑄鋁：砂模鑄造的顆粒凹凸、粗糙度高、低處積油污。"""
    m = metal(name, col, rough=(0.32, 0.5), brush=1.0, scratch=0.0, metallic=0.9, grime=0.12, scale=0.3)
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord")
    g = N.new("ShaderNodeTexNoise"); g.inputs["Scale"].default_value = 22.0; g.inputs["Detail"].default_value = 3
    L.new(tc.outputs["Object"], g.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05; bump.inputs["Distance"].default_value = 0.02
    L.new(g.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def cutface(name, col):
    """剖切面：銑削細環紋（亮、低粗糙度）。"""
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Metallic"].default_value = 0.65
    b.inputs["Base Color"].default_value = (*col, 1)
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (0, 3.0, -9.0)
    mp.inputs["Rotation"].default_value = (0, math.pi / 2, 0)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "RINGS"; wv.inputs["Scale"].default_value = 2.2
    wv.inputs["Distortion"].default_value = 0.4
    L.new(mp.outputs["Vector"], wv.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05; bump.inputs["Distance"].default_value = 0.01
    L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.3; mr.inputs["To Max"].default_value = 0.42
    L.new(wv.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    return m


def plastic(name, col, rough=0.45, coat=0.0):
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (*col, 1)
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 4.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough * 0.75; mr.inputs["To Max"].default_value = rough * 1.25
    L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    try:
        b.inputs["Coat Weight"].default_value = coat
    except Exception:
        pass
    return m

def glow(name, col, k=0.0):
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Emission Color"].default_value = (*col, 1)
    b.inputs["Emission Strength"].default_value = k
    b.inputs["Roughness"].default_value = 0.3
    return m


class Mt:
    """小幫手：原理化材質＋雜訊＋往 +Y 漸濃的霧。"""
    def __init__(s, name, col, rough=.45, sss=0.0, coat=0.0, fog=True, emit=0.0):
        s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.N, s.L = s.m.node_tree.nodes, s.m.node_tree.links
        s.b = next(n for n in s.N if n.type == "BSDF_PRINCIPLED"); s.out = next(n for n in s.N if n.type == "OUTPUT_MATERIAL"); b = s.b
        b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = .15
        if sss: b.inputs["Subsurface Weight"].default_value = sss; b.inputs["Subsurface Radius"].default_value = (1, .35, .2); b.inputs["Subsurface Scale"].default_value = .25
        if emit: b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
        s.tc = s.N.new("ShaderNodeTexCoord"); s.geo = s.N.new("ShaderNodeNewGeometry"); s.col = col
        if fog:
            sp = s.N.new("ShaderNodeSeparateXYZ"); s.L.new(s.geo.outputs["Position"], sp.inputs[0])
            fa = s.rng(sp.outputs["Y"], 0, .95, 2.2, 13.0); e = s.N.new("ShaderNodeEmission"); e.inputs[0].default_value = (*FOG, 1); e.inputs[1].default_value = .55
            s.mx = s.N.new("ShaderNodeMixShader"); s.L.new(fa, s.mx.inputs[0]); s.L.new(b.outputs[0], s.mx.inputs[1]); s.L.new(e.outputs[0], s.mx.inputs[2]); s.L.new(s.mx.outputs[0], s.out.inputs[0])
    def rng(s, v, lo, hi, a=.3, z=.7, smooth=False):
        r = s.N.new("ShaderNodeMapRange"); s.L.new(v, r.inputs["Value"])
        if smooth: r.interpolation_type = "SMOOTHSTEP"
        for k, q in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi)): r.inputs[k].default_value = q
        return r.outputs["Result"]
    def noise(s, scale, det=4, stretch=None, attr=None):
        n = s.N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = det
        v = s.attr(attr, "Vector") if attr else s.tc.outputs["Object"]
        if stretch: mp = s.N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch; s.L.new(v, mp.inputs["Vector"]); v = mp.outputs["Vector"]
        s.L.new(v, n.inputs["Vector"]); return n.outputs["Fac"]
    def attr(s, name, out="Color"):
        a = s.N.new("ShaderNodeAttribute"); a.attribute_name = name; return a.outputs[out]
    def mix(s, fac, A, B, mode="MIX"):
        x = s.N.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode
        s.L.new(fac, x.inputs["Factor"]) if hasattr(fac, "links") else setattr(x.inputs["Factor"], "default_value", fac)
        for q, v in zip([i for i in x.inputs if i.type == "RGBA"], (A, B)): s.L.new(v, q) if hasattr(v, "links") else setattr(q, "default_value", (*v, 1))
        return next(o for o in x.outputs if o.type == "RGBA")
    def math(s, op, a, b=0.0):
        n = s.N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b)): s.L.new(v, n.inputs[i]) if hasattr(v, "links") else setattr(n.inputs[i], "default_value", v)
        return n.outputs[0]
    def base(s, c): s.L.new(c, s.b.inputs["Base Color"]); return s
    def bump(s, h, k, dist=.05):
        bp = s.N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = k; bp.inputs["Distance"].default_value = dist; s.L.new(h, bp.inputs["Height"]); s.L.new(bp.outputs[0], s.b.inputs["Normal"]); s.bp = bp; return s
    def value(s, v=0.0): n = s.N.new("ShaderNodeValue"); n.outputs[0].default_value = v; return n.outputs[0]
    def facing(s):
        lw = s.N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = .5; return lw.outputs["Facing"]


# ---------------- 網格工具 ----------------
def mesh_ob(name, V, F, m, c=C_MAIN, smooth=True, attrs=None):
    me = bpy.data.meshes.new(name); V = np.asarray(V, np.float32); F = np.asarray(F, np.int32)
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel()); k = F.shape[1]
    me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.ravel()); me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, F.size, k, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(F), smooth)); me.update(calc_edges=True); me.materials.append(m.m if isinstance(m, Mt) else m)
    for n, (tp, a) in (attrs or {}).items():
        at = me.attributes.new(n, tp, "POINT"); at.data.foreach_set("vector" if tp == "FLOAT_VECTOR" else "color" if tp == "FLOAT_COLOR" else "value", np.asarray(a, np.float32).ravel())
    o = bpy.data.objects.new(name, me); c.objects.link(o); return o


def setco(o, V): o.data.vertices.foreach_set("co", np.asarray(V, np.float32).ravel()); o.data.update()


def uvs(nl, nu):
    """UV 球（極軸 Z）：方向、緯度 0..1、四邊面（極點用很小的一圈代替，全部是四邊形）。"""
    th = np.linspace(0, 1, nl) * math.pi; th[0], th[-1] = .004, math.pi - .004; ph = np.arange(nu) / nu * 2 * math.pi
    D = np.stack([np.outer(np.sin(th), np.cos(ph)), np.outer(np.sin(th), np.sin(ph)), np.outer(np.cos(th), np.ones(nu))], -1).reshape(-1, 3)
    i = np.arange(nl - 1)[:, None]; j = np.arange(nu)[None]; j2 = (j + 1) % nu
    F = np.stack([(i * nu + j), ((i + 1) * nu + j), ((i + 1) * nu + j2), (i * nu + j2)], -1).reshape(-1, 4)
    return D, np.repeat(th / math.pi, nu), F


def merge(parts):
    V, F, n = [], [], 0
    for v, f in parts: V.append(v); F.append(np.asarray(f) + n); n += len(v)
    return np.concatenate(V), np.concatenate(F)


def tube(pts, r, seg=8):
    pts = np.asarray(pts, float); r = np.broadcast_to(r, len(pts)); T = np.gradient(pts, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
    a = np.cross(T, [.13, .97, .2]); a /= np.linalg.norm(a, axis=1)[:, None]; b = np.cross(T, a); ph = np.arange(seg) / seg * 2 * math.pi
    V = pts[:, None] + r[:, None, None] * (a[:, None] * np.cos(ph)[None, :, None] + b[:, None] * np.sin(ph)[None, :, None])
    i = np.arange(len(pts) - 1)[:, None]; j = np.arange(seg)[None]; j2 = (j + 1) % seg
    return V.reshape(-1, 3), np.stack([i * seg + j, i * seg + j2, (i + 1) * seg + j2, (i + 1) * seg + j], -1).reshape(-1, 4)


def lathe(bm, prof, seg=32, axis="Z", c=(0, 0, 0), rot=None):
    """車削：prof=[(r, h)...]，r=0 的點收成一點。rot：額外旋轉矩陣（在平移前）。"""
    before = set(bm.verts)
    rings = []
    for r, h in prof:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, h))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), h))
                          for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            for k in range(seg):
                bm.faces.new((a[0], b[(k + 1) % seg], b[k]))
        elif len(b) == 1:
            for k in range(seg):
                bm.faces.new((a[k], a[(k + 1) % seg], b[0]))
        else:
            for k in range(seg):
                bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    if prof[0][0] > 1e-6:
        bm.faces.new(list(reversed(rings[0])))
    if prof[-1][0] > 1e-6:
        bm.faces.new(rings[-1])
    vs = [v for v in bm.verts if v not in before]
    if axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.pi / 2, 3, "X"), verts=vs)
    elif axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    if rot is not None:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=rot, verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def box(bm, lo, hi):
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    s = [h - l for l, h in zip(lo, hi)]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    bmesh.ops.translate(bm, vec=Vector([(l + h) / 2 for l, h in zip(lo, hi)]), verts=vs)
    return vs


def cylX(bm, x0, x1, r, c=(0, 0), seg=48):   # c=(y, z)
    return lathe(bm, [(0, x0), (r, x0), (r, x1), (0, x1)], seg, "X", (0, c[0], c[1]))


def cylZ(bm, z0, z1, r, c=(0, 0), seg=40):   # c=(x, y)
    return lathe(bm, [(0, z0), (r, z0), (r, z1), (0, z1)], seg, "Z", (c[0], c[1], 0))
def btube(bm, pts, r, seg=28):
    """沿折線掃掠圓管（兩端封口，可當布林刀具）。"""
    pts = [Vector(p) for p in pts]
    rings = []
    n0 = None
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if n0 is None:
            n0 = t.cross(Vector((1, 0, 0)))
            if n0.length < 1e-3:
                n0 = t.cross(Vector((0, 1, 0)))
        n0 = (n0 - t * n0.dot(t)).normalized()
        b0 = t.cross(n0)
        rings.append([bm.verts.new(p + (n0 * math.cos(2 * math.pi * k / seg) + b0 * math.sin(2 * math.pi * k / seg)) * r)
                      for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])


def catmull(ctrl, n=10):
    c = [Vector(p) for p in ctrl]
    c = [c[0] * 2 - c[1]] + c + [c[-1] * 2 - c[-2]]
    out = []
    for i in range(1, len(c) - 2):
        p0, p1, p2, p3 = c[i - 1], c[i], c[i + 1], c[i + 2]
        for j in range(n):
            t = j / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(c[-2])
    return out


def finish(ob, mats, smooth_angle=0.6):
    me = ob.data
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=smooth_angle)
    except Exception as ex:
        print("sharp", ex)
    stat("objects"); stat("faces", len(me.polygons))
    return ob


def plain(name, fill, mats, parent=None, smooth_angle=0.6, coll=None):
    bm = bmesh.new(); fill(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); (coll or C_MAIN).objects.link(ob)
    ob.parent = parent
    return finish(ob, mats, smooth_angle)


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None); C_MAIN.objects.link(e); e.location = loc; e.parent = parent
    return e


# ---------------- 圓角幾何工具（真實鑄件沒有銳利方角） ----------------
def rrect_pts(cu, cv, hu, hv, r, n=6):
    r = min(r, hu - 1e-3, hv - 1e-3)
    pts = []
    for (sx, sy, a0) in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        ox, oy = cu + sx * (hu - r), cv + sy * (hv - r)
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return pts


def prism(bm, pts, a0, a1, axis="Z"):
    """2D 外形沿某軸擠出成封閉實體。Z: (u,v)=(x,y)；X: (u,v)=(y,z)；Y: (u,v)=(x,z)。"""
    def m(u, v, a):
        return (u, v, a) if axis == "Z" else (a, u, v) if axis == "X" else (u, a, v)
    v0 = [bm.verts.new(m(u, v, a0)) for u, v in pts]
    v1 = [bm.verts.new(m(u, v, a1)) for u, v in pts]
    n = len(pts)
    bm.faces.new(list(reversed(v0))); bm.faces.new(v1)
    for i in range(n):
        bm.faces.new((v0[i], v0[(i + 1) % n], v1[(i + 1) % n], v1[i]))


def rbox(bm, cu, cv, hu, hv, r, a0, a1, axis="Z", n=6):
    prism(bm, rrect_pts(cu, cv, hu, hv, r, n), a0, a1, axis)


# ---------------- 剖切（著色器）：切掉 y<vy 的前半邊 ----------------
PULSE = []                             # 重量光波現在的高度 z
CLIP = {"A": [], "B": [], "C": []}     # A＝外殼、鍋蓋、底座；B＝內鍋、飯、加熱盤、感溫磁鐵（晚一點才切）


def pulse_node(N, L, math_, zsock):
    v = N.new("ShaderNodeValue"); v.outputs[0].default_value = 999.0; PULSE.append(v)
    d = math_("DIVIDE", math_("SUBTRACT", zsock, v.outputs[0]), 2.6)
    return math_("EXPONENT", math_("MULTIPLY", math_("MULTIPLY", d, d), -1.0), None)


def clipped(m, group="A", cap=(0.95, 0.17, 0.004), k_emit=0.55, zheat=None, pulse=False):
    nt, N, L, b = nodes_of(m)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")

    def math_(op, a, b_):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b_)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            elif v is not None:
                L.new(v, n.inputs[i])
        return n.outputs[0]
    g = N.new("ShaderNodeNewGeometry")
    sp = N.new("ShaderNodeSeparateXYZ"); L.new(g.outputs["Position"], sp.inputs[0])
    si = N.new("ShaderNodeSeparateXYZ"); L.new(g.outputs["Incoming"], si.inputs[0])
    vy = N.new("ShaderNodeValue"); vy.outputs[0].default_value = -80.0; CLIP[group].append(vy)
    c = math_("LESS_THAN", sp.outputs["Y"], vy.outputs[0])
    ts = math_("DIVIDE", math_("SUBTRACT", vy.outputs[0], sp.outputs["Y"]), math_("MINIMUM", si.outputs["Y"], -0.02))
    sc_ = N.new("ShaderNodeVectorMath"); sc_.operation = "SCALE"; L.new(g.outputs["Incoming"], sc_.inputs[0]); L.new(ts, sc_.inputs["Scale"])
    hit = N.new("ShaderNodeVectorMath"); hit.operation = "ADD"; L.new(g.outputs["Position"], hit.inputs[0]); L.new(sc_.outputs[0], hit.inputs[1])
    k = N.new("ShaderNodeBsdfPrincipled")
    k.inputs["Base Color"].default_value = (*[q * 0.45 for q in cap], 1); k.inputs["Roughness"].default_value = 0.42
    k.inputs["Specular IOR Level"].default_value = 0.25
    k.inputs["Emission Color"].default_value = (*cap, 1)
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "DIAGONAL"
    wv.inputs["Scale"].default_value = 0.9; wv.inputs["Distortion"].default_value = 0.6
    L.new(hit.outputs[0], wv.inputs["Vector"])
    L.new(math_("MULTIPLY", math_("ADD", math_("MULTIPLY", wv.outputs["Fac"], 0.04), 0.97), k_emit), k.inputs["Emission Strength"])
    if pulse:
        kp = pulse_node(N, L, math_, sp.outputs["Z"]); src_ = k.inputs["Emission Strength"].links[0].from_socket
        L.new(math_("ADD", src_, math_("MULTIPLY", kp, .8)), k.inputs["Emission Strength"])
        b.inputs["Emission Color"].default_value = (1.0, .42, .05, 1); L.new(math_("MULTIPLY", kp, 1.3), b.inputs["Emission Strength"])
    nn = N.new("ShaderNodeCombineXYZ"); nn.inputs[1].default_value = -1.0
    L.new(nn.outputs[0], k.inputs["Normal"])
    m1 = N.new("ShaderNodeMixShader"); L.new(g.outputs["Backfacing"], m1.inputs[0])
    L.new(b.outputs[0], m1.inputs[1]); L.new(k.outputs[0], m1.inputs[2])
    tr = N.new("ShaderNodeBsdfTransparent")
    m2 = N.new("ShaderNodeMixShader"); L.new(c, m2.inputs[0]); L.new(m1.outputs[0], m2.inputs[1]); L.new(tr.outputs[0], m2.inputs[2])
    L.new(m2.outputs[0], out.inputs["Surface"])
    m["cap"] = k.name
    if zheat:                                     # 切面底部的加熱顏色（z 越低越紅）
        sh = N.new("ShaderNodeSeparateXYZ"); L.new(hit.outputs[0], sh.inputs[0])
        mz = N.new("ShaderNodeMapRange"); mz.inputs["From Min"].default_value, mz.inputs["From Max"].default_value = zheat[1], zheat[0]
        L.new(sh.outputs["Z"], mz.inputs["Value"])
        hv = N.new("ShaderNodeValue"); hv.name = "heat"; hv.outputs[0].default_value = 0.0
        mc = N.new("ShaderNodeMix"); mc.data_type = "RGBA"; L.new(math_("MULTIPLY", mz.outputs[0], hv.outputs[0]), mc.inputs["Factor"])
        ca = [s for s in mc.inputs if s.type == "RGBA"]; ca[0].default_value = (*cap, 1); ca[1].default_value = (1.0, 0.10, 0.012, 1)
        co = next(s for s in mc.outputs if s.type == "RGBA"); L.new(co, k.inputs["Emission Color"]); L.new(co, k.inputs["Base Color"])
    for a, v in (("surface_render_method", "DITHERED"), ("use_transparent_shadow", True)):
        try:
            setattr(m, a, v)
        except Exception as ex:
            print("clip", a, ex)
    return m


def mt(name, col, r0, r1, met=1.0, grime=0.06):
    return metal(name, col, rough=(r0, r1), brush=1.0, scratch=0.0, metallic=met, grime=grime)



sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import craft_people, _craft
ORANGE = (0.95, 0.17, 0.004)
# ---------------- 尺寸 ----------------
ZB, EX, SEAL, FT, ZR, ZBOT = -7.5, -12.0, -9.6, -7.55, -21.0, -34.0    # 河床、挖到、封底頂、基腳頂、岩盤頂、畫面底
W, D = 5.1, 4.4                                                         # 圍堰半寬（x）、半深（y）
WTOP, WTIP = 2.0, -17.0                                                 # 鋼板樁頂、尖
FX, FY, CX, CY = 3.55, 3.4, 1.3, 2.2                                    # 基腳、墩身半寬
CAPB, CAPT, DB, DT = 3.4, 4.9, 4.95, 6.6                                # 墩帽、橋面
PX = (-2.95, -1.0, 1.0, 2.95); PR, PTOP, PTIP = .40, -9.0, -21.9        # 樁
# ---------------- 時間（格） ----------------
F_CUT, F_BACK = (24, 78), (443, 466)                                    # 剖面掃進來、掃回去
F_UN = (46, 80); F_SHEET = (80, 118); F_DIG = (116, 146); F_PILE = (146, 197)
F_POUR = (204, 244); F_PUMP = (256, 294); F_FOOT = (304, 322); F_COL = (320, 346); F_FLOOD = (344, 358); F_PULL = (351, 374); F_DECK = (364, 388)


def cutplane(f):
    """剖面現在的 y：開場在攝影機後面，掃到 0，結尾再掃回去。"""
    return float(lerp(-95.0, 0.0, 1 - (1 - np.clip((f - F_CUT[0]) / (F_CUT[1] - F_CUT[0]), 0, 1)) ** 2.4) if f < 250 else lerp(0.0, -95.0, np.clip((f - F_BACK[0]) / (F_BACK[1] - F_BACK[0]), 0, 1) ** 2.4))


def rock_top(x): return ZR + .55 * np.sin(x * .31 + 1) + .22 * np.sin(x * 1.13) + .10 * np.sin(x * 2.9 + 2)
def bed(x, y=0.0): return ZB + (.16 * np.sin(x * .55 + y * .2) + .09 * np.sin(x * 1.7 + 1 + y * .6)) * ss(np.maximum(np.abs(x) - W, np.abs(y) - D), .2, 2.5)


BITES = (-3.1, 0.0, 3.1)
def bite_r(f, k): t = F_DIG[0] + 10 * k; return float(ss(f, t + 4.0, t + 7.0))
def floor(x, y, f):
    """圍堰裡的泥面：三鏟挖下去，最後挖平。"""
    x = np.asarray(x, float); y = np.asarray(y, float); g = [np.exp(-((x - b) / 1.9) ** 2) for b in BITES]; s = sum(g); d = sum(w * bite_r(f, k) for k, (w) in enumerate(g)) / s
    rough = .16 * np.sin(x * 2.3 + y) * np.sin(y * 1.9 + 1) + .07 * np.sin(x * 6.1 + y * 3); return bed(x, y) + (EX - ZB) * d + rough * ramp(f, F_DIG[0] + 4, F_DIG[0] + 9)
def seal_top(x, f):
    """水下混凝土：先在管口堆成一堆，再往兩邊鋪平。"""
    r_ = float(np.clip((f - F_POUR[0] - 4) / (F_POUR[1] - F_POUR[0] - 4), 0, 1)); H = SEAL - EX
    return EX - .25 + (H + .25) * np.minimum(1, r_ * ((1 - r_) * 2.1 * np.exp(-(np.asarray(x) / (1.0 + 3.2 * r_)) ** 2) + r_ * (2 - r_)))
def inner_level(f): return float(lerp(lerp(0, SEAL - .3, ss(f, *F_PUMP)), 0, ss(f, *F_FLOOD)))
def col_top(f):
    a = 1 - ss(f, F_UN[0] + 8, F_UN[1]) if f < 200 else ss(f, *F_COL)
    return float(lerp(FT, CAPB + .05, a))
def foot_top(f): return FT if (f < F_UN[1] or f > F_FOOT[1]) else float(lerp(SEAL, FT, ss(f, *F_FOOT)))
def deck_open(f): return float(ss(f, F_UN[0], F_UN[0] + 22) if f < 200 else 1 - ss(f, *F_DECK))


# ---------------- 材質 ----------------
def rough_mat(name, stops, scale=1.0, pebble=0.0, crack=0.0, emit=.05, group=None, rough=.9, bumpk=.35, layers=0.0):
    """泥、岩、混凝土：用世界座標上色（切面掃動時花紋不跟著跑）。stops＝[(z, 顏色)]。"""
    s = Mt(name, stops[0][1], rough, fog=False); g = s.geo.outputs["Position"]
    def nz(sc_, det=5, st_=(1, 1, 1)):
        m_ = s.N.new("ShaderNodeMapping"); m_.inputs["Scale"].default_value = st_; s.L.new(g, m_.inputs["Vector"]); n = s.N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = sc_; n.inputs["Detail"].default_value = det; s.L.new(m_.outputs[0], n.inputs["Vector"]); return n.outputs["Fac"]
    sp = s.N.new("ShaderNodeSeparateXYZ"); s.L.new(g, sp.inputs[0]); z = s.math("ADD", sp.outputs["Z"], s.math("MULTIPLY", s.math("SUBTRACT", nz(.35 * scale, 3, (.5, .5, 1)), .5), 2.2)); c = stops[0][1]
    for (z1, c1), (z0, _) in zip(stops[1:], stops[:-1]): c = s.mix(s.rng(z, 1, 0, z1 - .25, z1 + .25), c, c1)
    n1 = nz(1.4 * scale, 7, (.6, .6, 1.6)); c = s.mix(s.rng(n1, .34, 0, .32, .55), c, (.01, .008, .006)); h = n1
    n2 = nz(9.0 * scale, 6, (.8, .8, 1.2)); c = s.mix(s.rng(n2, .30, 0, .36, .56), c, (.02, .015, .01)); h = s.math("ADD", h, s.math("MULTIPLY", n2, .7))
    if layers: ln = nz(1.0, 4, (.10, .10, 3.2)); c = s.mix(s.rng(ln, layers, 0, .38, .50), c, (.015, .010, .007)); h = s.math("ADD", h, ln)
    if pebble:
        v = s.N.new("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = 1.7 * scale; s.L.new(g, v.inputs["Vector"]); sep = s.N.new("ShaderNodeSeparateColor"); s.L.new(v.outputs["Color"], sep.inputs[0]); on = s.rng(s.math("SUBTRACT", v.outputs["Distance"], s.math("MULTIPLY", s.math("MULTIPLY", sep.outputs[0], sep.outputs[0]), .30)), 1, 0, .0, .03); on = s.math("MULTIPLY", on, s.rng(sep.outputs[1], 0, 1, .45, .46)); c = s.mix(s.math("MULTIPLY", on, pebble), c, s.mix(sep.outputs[2], (.13, .10, .075), (.30, .26, .21))); h = s.math("ADD", h, on)
    if crack:
        v = s.N.new("ShaderNodeTexVoronoi"); v.feature = "DISTANCE_TO_EDGE"; v.inputs["Scale"].default_value = .42 * scale; m_ = s.N.new("ShaderNodeMapping"); m_.inputs["Scale"].default_value = (.7, .7, 1.5); w = s.N.new("ShaderNodeVectorMath"); w.operation = "ADD"; s.L.new(g, w.inputs[0]); nn = s.N.new("ShaderNodeTexNoise"); nn.inputs["Scale"].default_value = .8; s.L.new(g, nn.inputs["Vector"]); s.L.new(nn.outputs["Color"], w.inputs[1]); s.L.new(w.outputs[0], m_.inputs["Vector"]); s.L.new(m_.outputs[0], v.inputs["Vector"])
        c = s.mix(s.rng(v.outputs["Distance"], crack, 0, .0, .055), c, (.012, .013, .016)); h = s.math("ADD", h, s.rng(v.outputs["Distance"], 0, 1.4, 0, .10))
    s.base(c); s.bump(h, bumpk, .25); s.L.new(c, s.b.inputs["Emission Color"]); s.b.inputs["Emission Strength"].default_value = emit; s.b.inputs["Specular IOR Level"].default_value = .2
    return s


MUDM = rough_mat("mud", [(0, hx("#6d5138")), (-10.5, hx("#8a6540")), (-15.2, hx("#5d4a3c")), (-18.8, hx("#a07b4c"))], pebble=.75, layers=.34)
ROCK = rough_mat("rock", [(0, hx("#7d838c")), (-24.5, hx("#686d78")), (-28.0, hx("#585c68"))], crack=.85, layers=.15, bumpk=1.3)
SEALM = rough_mat("sealc", [(0, hx("#6b665c"))], 1.6, pebble=.6, emit=.05, bumpk=.15); WETC = rough_mat("wetc", [(0, hx("#a8a69e"))], 2.2, emit=.05, rough=.35, bumpk=.25)
# 岩盤：樁尖附近被壓亮
_tip = None
for x_ in PX:
    v_ = ROCK.N.new("ShaderNodeVectorMath"); v_.operation = "DISTANCE"; v_.inputs[1].default_value = (x_, 0, PTIP - .1); ROCK.L.new(ROCK.geo.outputs["Position"], v_.inputs[0]); q_ = ROCK.rng(v_.outputs["Value"], 1, 0, .2, 2.3, True); _tip = q_ if _tip is None else ROCK.math("MAXIMUM", _tip, q_)
TIPK = ROCK.value(0.0); _e = ROCK.b.inputs["Emission Color"].links[0].from_socket; _g = ROCK.math("MULTIPLY", _tip, TIPK)
ROCK.L.new(ROCK.mix(_g, _e, (1.0, .40, .05)), ROCK.b.inputs["Emission Color"]); ROCK.L.new(ROCK.math("ADD", .10, ROCK.math("MULTIPLY", _g, 2.2)), ROCK.b.inputs["Emission Strength"])


def conc(name, col, rough=.75):
    m = plastic(name, col, rough); nt, N, L, b = nodes_of(m); tc = N.new("ShaderNodeTexCoord"); n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1.1; n.inputs["Detail"].default_value = 8; mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, 1, .35); L.new(tc.outputs["Object"], mp.inputs[0]); L.new(mp.outputs[0], n.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.elements[0].position, cr.color_ramp.elements[0].color = .3, (*[c * .72 for c in col], 1); cr.color_ramp.elements[1].position, cr.color_ramp.elements[1].color = .7, (*col, 1); L.new(n.outputs["Fac"], cr.inputs[0]); L.new(cr.outputs[0], b.inputs["Base Color"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .18; bp.inputs["Distance"].default_value = .05; L.new(n.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"]); return m


PIERM = clipped(conc("pierc", hx("#b9b2a4")), "A", ORANGE, .60, pulse=True)
DECKM = clipped(conc("deckc", hx("#aaa79f")), "A", ORANGE, .60, pulse=True)
ASPH = clipped(plastic("asphalt", (.045, .047, .052), .85), "A", (.05, .05, .055), .4)
RAILM = clipped(conc("rail", hx("#cfcabd")), "A", ORANGE, .5)
WHITE = clipped(plastic("paintw", (.8, .8, .77), .6), "A", (.6, .6, .6), .4)
def steel(name, col, rust=.5):
    m = metal(name, col, (.38, .58), 1.0, 0.0, .55, .16, .5); nt, N, L, b = nodes_of(m); tc = N.new("ShaderNodeNewGeometry"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.3, 1.3, .22); L.new(tc.outputs["Position"], mp.inputs[0]); n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1.6; n.inputs["Detail"].default_value = 7; L.new(mp.outputs[0], n.inputs["Vector"])
    r_ = N.new("ShaderNodeMapRange"); r_.inputs["From Min"].default_value, r_.inputs["From Max"].default_value, r_.inputs["To Max"].default_value = .52, .70, rust; L.new(n.outputs["Fac"], r_.inputs["Value"]); x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; L.new(r_.outputs[0], x.inputs["Factor"]); A_, B_ = [i for i in x.inputs if i.type == "RGBA"]; L.new(b.inputs["Base Color"].links[0].from_socket, A_); B_.default_value = (*hx("#7a4327"), 1); L.new(next(o for o in x.outputs if o.type == "RGBA"), b.inputs["Base Color"]); return m
GREYS_C = clipped(steel("greysteel_c", hx("#8d949a"), .2), "A", hx("#8d949a"), .4)
SHEET = steel("sheet", hx("#7f93a3"), .55); BARM = glow("sheetcut", hx("#8fb4cc"), .42)
WALE = clipped(steel("wale", hx("#d2a53a"), .35), "A", hx("#d2a53a"), .4)
PILEM = _craft.paint("pile", hx("#cf4310"), .52, coat=.05, grime=.55, scale=.9, micro=.5)
def add_pulse(m, k0=.05, k1=1.0, col=(1., .30, .02)):
    nt, N, L, b = nodes_of(m)
    def mm(op, a, c):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, c)): L.new(v, n.inputs[i]) if hasattr(v, "links") else (v is not None and setattr(n.inputs[i], "default_value", v))
        return n.outputs[0]
    g = N.new("ShaderNodeNewGeometry"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(g.outputs["Position"], sp.inputs[0]); b.inputs["Emission Color"].default_value = (*col, 1); L.new(mm("ADD", k0, mm("MULTIPLY", pulse_node(N, L, mm, sp.outputs["Z"]), k1)), b.inputs["Emission Strength"])
add_pulse(PILEM)
YELS = steel("yelsteel", hx("#e0a21c"), .2); DARK = plastic("dark", (.03, .032, .036), .5); GREYS = steel("greysteel", hx("#8d949a"), .25); CABLE = plastic("cable", (.05, .05, .055), .5)
REDP = plastic("redp", hx("#b8241c"), .3, .6); WHP = plastic("whp", hx("#d9dcda"), .45, .2); GLASS = plastic("glass", (.03, .05, .07), .08, .8); TYRE = plastic("tyre", (.02, .02, .022), .85); LAMP = glow("lamp", (1., .85, .55), 2.); TAIL = glow("tail", (1., .05, .02), 1.5)
HULL = steel("hull", hx("#36506a"), .4); WOODD = plastic("deckwood", hx("#7a6246"), .8); REBAR = steel("rebar", hx("#a2532c"), .5)
VEST = plastic("vest", hx("#ff6a12"), .7); nodes_of(VEST)[3].inputs["Emission Color"].default_value = (1, .25, .02, 1); nodes_of(VEST)[3].inputs["Emission Strength"].default_value = .25; SKIN = plastic("skin", hx("#c98f6c"), .6); HELM = plastic("helm", hx("#f4d21f"), .3, .5)


# ---------------- 地面、岩盤、水的切面：每個 x 上下兩點的長條 ----------------
def strip(name, xs, mat, attrs=False):
    n = len(xs); V = np.zeros((2 * n, 3)); V[:, 0] = np.r_[xs, xs]; i = np.arange(n - 1); o = mesh_ob(name, V, np.stack([i, i + 1, i + 1 + n, i + n], -1), mat, smooth=False, attrs={"a": ("FLOAT", np.ones(2 * n))} if attrs else None); o["n"] = n; return o
def setstrip(o, bot, top, y):
    n = o["n"]; xs = XS[o.name]; V = np.empty((2 * n, 3)); V[:, 0] = np.r_[xs, xs]; V[:, 1] = y; V[:n, 2] = bot; V[n:, 2] = np.maximum(top, bot); setco(o, V)
far = lambda a, b: np.r_[np.arange(a, 24, .25), np.linspace(24, b, 60)]
XS = {}
for nm, xs, mt_ in (("mudL", -far(W, 130)[::-1], MUDM), ("mudM", np.linspace(-W, W, 110), MUDM), ("mudR", far(W, 130), MUDM), ("fillL", np.linspace(-W, -FX, 16), MUDM), ("fillR", np.linspace(FX, W, 16), MUDM), ("rock", np.r_[-far(0, 130)[::-1][:-1], far(0, 130)], ROCK), ("sealf", np.linspace(-W, W, 110), SEALM)): XS[nm] = xs; strip(nm, xs, mt_)

WATM = Mt("waterface", hx("#1b7fb0"), fog=False)
def build_waterface():
    s = WATM; sp = s.N.new("ShaderNodeSeparateXYZ"); s.L.new(s.geo.outputs["Position"], sp.inputs[0]); z = sp.outputs["Z"]; lv = s.value(0.0)
    c = s.mix(s.rng(z, 0, 1, -8.8, .3), hx("#052d4c"), hx("#1f97c4")); m_ = s.N.new("ShaderNodeMapping"); m_.inputs["Scale"].default_value = (.55, 0, .07); m_.inputs["Rotation"].default_value = (0, .22, 0); s.L.new(s.geo.outputs["Position"], m_.inputs[0]); n = s.N.new("ShaderNodeTexNoise"); n.noise_dimensions = "4D"; n.inputs["Scale"].default_value = 1.0; n.inputs["Detail"].default_value = 3; s.L.new(m_.outputs[0], n.inputs["Vector"])
    ray = s.math("MULTIPLY", s.rng(n.outputs["Fac"], 0, 1, .48, .72, True), s.rng(z, 0, 1, -8.5, 0)); c = s.mix(s.math("MULTIPLY", ray, .55), c, hx("#7fd6ee"))
    line = s.attr("a", "Fac"); c = s.mix(s.rng(line, 0, 1, .972, .992), c, hx("#c9f2fb")); em = s.N.new("ShaderNodeEmission"); s.L.new(c, em.inputs[0]); em.inputs[1].default_value = .85
    al = s.value(.8); tr = s.N.new("ShaderNodeBsdfTransparent"); mx = s.N.new("ShaderNodeMixShader"); s.L.new(s.math("MINIMUM", 1.0, s.math("ADD", al, s.rng(line, 0, .4, .972, .992))), mx.inputs[0]); s.L.new(tr.outputs[0], mx.inputs[1]); s.L.new(em.outputs[0], mx.inputs[2]); s.L.new(mx.outputs[0], s.out.inputs[0]); s.m.surface_render_method = "BLENDED"; return al, n.inputs["W"]
W_AL, W_T = build_waterface()
WATI = Mt.__new__(Mt); WATI.m = WATM.m.copy(); WATI.m.name = "waterface_in"; _vs = [n for n in WATI.m.node_tree.nodes if n.type == "VALUE"]; WI_AL = min(_vs, key=lambda n: abs(n.outputs[0].default_value - .8)).outputs[0]; WI_T = next(n for n in WATI.m.node_tree.nodes if n.type == "TEX_NOISE" and n.noise_dimensions == "4D").inputs["W"]
for nm, xs, mt_ in (("watL", -far(W, 130)[::-1], WATM), ("watM", np.linspace(-W, W, 80), WATI), ("watR", far(W, 130), WATM)):
    XS[nm] = xs; n_ = len(xs); o_ = strip(nm, xs, mt_, True); o_.data.attributes["a"].data.foreach_set("value", np.r_[np.zeros(n_), np.ones(n_)].astype(np.float32)); o_.visible_shadow = False


# ---------------- 水面、河床、岸 ----------------
SURF = Mt("surf", hx("#1d6d86"), .09, fog=False); SURF.b.inputs["Specular IOR Level"].default_value = .5
def surf_nodes():
    s = SURF; g = s.geo.outputs["Position"]; T_ = []; h = None
    for sc_, st_, k in ((.55, (1, .55, 1), 1.0), (1.9, (1, .7, 1), .38), (6.0, (1, .8, 1), .10)):
        m_ = s.N.new("ShaderNodeMapping"); m_.inputs["Scale"].default_value = st_; s.L.new(g, m_.inputs[0]); n = s.N.new("ShaderNodeTexNoise"); n.noise_dimensions = "4D"; n.inputs["Scale"].default_value = sc_; n.inputs["Detail"].default_value = 3; s.L.new(m_.outputs[0], n.inputs["Vector"]); T_.append(n.inputs["W"]); q = s.math("MULTIPLY", n.outputs["Fac"], k); h = q if h is None else s.math("ADD", h, q)
    s.bump(h, .55, .32); s.base(s.mix(s.rng(h, 0, 1, .50, 1.05), hx("#0f3d4b"), hx("#22616d"))); return T_
S_T = surf_nodes(); clipped(SURF.m, "B", hx("#0d4c66"), .5)
def grid(name, x0, x1, y0, y1, nx, ny, zf, mat, coll=C_ENV):
    X, Y = np.meshgrid(np.linspace(x0, x1, nx), np.linspace(y0, y1, ny), indexing="ij"); Z = zf(X, Y) if callable(zf) else np.full_like(X, zf); i = np.arange(nx - 1)[:, None] * ny + np.arange(ny - 1)[None]; return mesh_ob(name, np.stack([X, Y, Z], -1).reshape(-1, 3), np.stack([i, i + ny, i + ny + 1, i + 1], -1).reshape(-1, 4), mat, coll)
for k, (a, b, c_, d_) in enumerate(((-130, 130, D, 140), (-130, 130, -130, -D), (-130, -W, -D, D), (W, 130, -D, D))): grid(f"surf{k}", a, b, c_, d_, 2, 2, 0.0, SURF)
SIN = grid("surf_in", -W, W, -D, D, 2, 2, 0.0, SURF)
SIN2 = grid("surf_in2", -W, W, -.03, D, 2, 2, 0.0, SURF)
for _o in [SIN, SIN2] + [bpy.data.objects[f"surf{k}"] for k in range(4)]: _o.visible_shadow = False      # 260 m 的水面投影子會讓每格從 0.1 秒變 6 秒
plain("pitback", lambda bm: (box(bm, (-W - 1.2, D + .55, -14), (W + 1.2, D + .9, ZB - .06)), box(bm, (-W - 1.2, .06, -14), (-W - .75, D + .9, ZB - .06)), box(bm, (W + .75, .06, -14), (W + 1.2, D + .9, ZB - .06))), (MUDM.m,), coll=C_ENV)
BEDM = rough_mat("bedtop", [(0, hx("#7a5c3f"))], pebble=.6, emit=.06); clipped(BEDM.m, "A", hx("#6d5138"), .4)
for k, (a, b, c_, d_, nx, ny) in enumerate(((-60, 60, -96, 0, 160, 90), (-60, 60, D, 60, 160, 60), (-60, -W, 0, D, 70, 14), (W, 60, 0, D, 70, 14))): grid(f"bed{k}", a, b, c_, d_, nx, ny, bed, BEDM)
FLOORO = grid("floor_in", -W, W, 0, D, 90, 36, 0.0, BEDM, C_MAIN); _q = np.empty(90 * 36 * 3); FLOORO.data.vertices.foreach_get("co", _q); FLXY = _q.reshape(-1, 3)[:, :2].copy()
SEALO = grid("seal_top", -W, W, 0, D, 90, 24, 0.0, WETC, C_MAIN); _q = np.empty(90 * 24 * 3); SEALO.data.vertices.foreach_get("co", _q); SLXY = _q.reshape(-1, 3)[:, :2].copy()
DEEP = glow("deepback", hx("#0b4a70"), .55); plain("deepback", lambda bm: box(bm, (-60, 40, -9), (60, 40.5, -.3)), (DEEP,), coll=C_ENV)
GRASS = rough_mat("grass", [(40, hx("#7c9163")), (3.2, hx("#84935f")), (.7, hx("#a08c62"))], .5, emit=.04)
def bank(X, Y): return -1.2 + 5.5 * ss(Y, 112, 130) + 20 * ss(Y + 14 * np.sin(X * .03 + 1), 135, 230) * (.65 + .35 * np.sin(X * .045 + 2)) + .5 * np.sin(X * .3) * np.sin(Y * .25) + 9 * ss(Y, 190, 260) * (1 + np.sin(X * .021))
grid("bank", -220, 220, 108, 270, 200, 90, bank, GRASS)
def trees():
    g = np.random.default_rng(8); D_, _, F_ = uvs(13, 18); P1, P2, PT = [], [], []
    for k in range(760):
        x, y = g.uniform(-125, 125), 120 + 105 * g.uniform() ** 1.3; h = g.uniform(3.6, 7.6); z = float(bank(np.array(x), np.array(y))) - .3; fir = g.uniform() < .38
        if fir:                                                     # 針葉樹：一層一層的裙
            t_ = np.linspace(0, 1, 40); a_ = np.arange(14) / 14 * 2 * math.pi; saw = (1 - t_) * (.62 + .38 * (1 - (t_ * 7) % 1)); R_ = h * .30 * saw[:, None] * (1 + .22 * np.sin(a_ * 5 + k)[None] * np.cos(t_ * 40)[:, None])
            q = np.stack([x + R_ * np.cos(a_), y + R_ * np.sin(a_), np.repeat((z + h * (.10 + 1.25 * t_))[:, None], 14, 1) - .10 * R_], -1).reshape(-1, 3); i = np.arange(39)[:, None]; j = np.arange(14)[None]; PT.append((q, np.stack([i * 14 + j, i * 14 + (j + 1) % 14, (i + 1) * 14 + (j + 1) % 14, (i + 1) * 14 + j], -1).reshape(-1, 4))); continue
        for j in range(3):
            off = g.normal(0, .17, 3) * h; n_ = _craft.vnoise(D_ * 2.6 + k * 3.1 + j, 1., 3, .6)[:, None]; q = D_ * (.62 + .80 * n_) * h * g.uniform(.27, .40) * [1, 1, .85] + [x + off[0], y + off[1], z + h * (.45 + .17 * j)]; (P1 if (k + j // 2) % 3 else P2).append((q, F_))
    mesh_ob("trees1", *merge(P1), LEAF1, C_ENV); mesh_ob("trees2", *merge(P2), LEAF2, C_ENV); mesh_ob("firs", *merge(PT), LEAF3, C_ENV)
LEAF1 = rough_mat("leaf1", [(0, hx("#50694a"))], 2.6, emit=.03, bumpk=.8); LEAF2 = rough_mat("leaf2", [(0, hx("#67774f"))], 2.6, emit=.03, bumpk=.8); LEAF3 = rough_mat("leaf3", [(0, hx("#3d5a4a"))], 2.6, emit=.03, bumpk=.8); trees()

# ---------------- 橋：兩半橋面、墩帽、墩身、基腳 ----------------
def deck(bm_side):
    s = bm_side; root = empty(f"deck{s}"); x0, x1 = (-64, 0) if s < 0 else (0, 64)
    slab = [(-5.2, DB + .95), (-4.4, DB + .72), (4.4, DB + .72), (5.2, DB + .95), (5.2, DT - .28), (-5.2, DT - .28)]
    plain(f"slab{s}", lambda bm: prism(bm, slab, x0, x1, "X"), (DECKM,), root)
    for j, y in enumerate((-3.6, 0, 3.6)): plain(f"girder{s}{j}", lambda bm: prism(bm, [(y - .42, DB), (y + .42, DB), (y + .42, DB + .16), (y + .13, DB + .30), (y + .13, DB + .56), (y + .34, DB + .74), (y - .34, DB + .74), (y - .13, DB + .56), (y - .13, DB + .30), (y - .42, DB + .16)], x0, x1, "X"), (DECKM,), root)
    plain(f"road{s}", lambda bm: box(bm, (x0, -4.75, DT - .285), (x1, 4.75, DT - .16)), (ASPH,), root)
    plain(f"marks{s}", lambda bm: [box(bm, (x0 + 4 * i + .6, -.09, DT - .15), (x0 + 4 * i + 2.6, .09, DT - .125)) for i in range(16)] + [box(bm, (x0, y - .06, DT - .15), (x1, y + .06, DT - .125)) for y in (-4.4, 4.4)], (WHITE,), root)
    for sg in (-1, 1):
        y = sg * 5.0; plain(f"parapet{s}{sg}", lambda bm: prism(bm, [(y - .22, DT - .29), (y + .22, DT - .29), (y + .16, DT + .35), (y + .10, DT + .62), (y - .10, DT + .62), (y - .16, DT + .35)], x0, x1, "X"), (RAILM,), root)
        plain(f"handrail{s}{sg}", lambda bm: [cylX(bm, x0, x1, .05, (y, DT + 1.0), 12)] + [box(bm, (x0 + 2 * i + .96, y - .035, DT + .6), (x0 + 2 * i + 1.04, y + .035, DT + 1.0)) for i in range(32)], (GREYS_C,), root)
    plain(f"joints{s}", lambda bm: [box(bm, (x, sg * 5.225 - .02, DT - .27), (x + .05, sg * 5.225 + .02, DT + .30)) for x in np.arange(x0 + 2, x1 - 1, 4) for sg in (-1, 1)] + [cylZ(bm, DB - .45, DT - .4, .09, (x, sg * 5.32), 12) for x in np.arange(x0 + 4, x1 - 1, 8) for sg in (-1, 1)], (GREYS_C,), root)
    return root
DECKL, DECKR = deck(-1), deck(1)
ENDS = []
for _r in (DECKL, DECKR):
    for _o in list(_r.children):
        me = _o.data; fs = [p for p in me.polygons if all(abs(me.vertices[v].co.x) < 1e-4 for v in p.vertices)]
        if not fs or _o.name.startswith("marks"): continue
        me2 = bpy.data.meshes.new(_o.name + "end"); me2.from_pydata([tuple(v.co) for v in me.vertices], [], [tuple(p.vertices) for p in fs]); me2.materials.append(me.materials[0]); e_ = bpy.data.objects.new(_o.name + "end", me2); C_MAIN.objects.link(e_); e_.parent = _r; ENDS.append(e_)
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.faces[p.index] for p in fs], context="FACES_ONLY"); bm.to_mesh(me); bm.free()
def stadium(hx_, hy, n=20):
    p = rrect_pts(0, 0, hx_, hy, .42, max(2, n // 4)); return p
def stadium_old(hx_, hy, n=20): return [(hx_ * math.cos(a), (hy - hx_) * (1 if math.sin(a) >= 0 else -1) + hx_ * math.sin(a)) for a in [2 * math.pi * (k + .5) / (2 * n) for k in range(2 * n)]]
COL = plain("column", lambda bm: prism(bm, stadium(CX, CY), 0, 1), (PIERM,), smooth_angle=.5)
PCAP = plain("piercap", lambda bm: prism(bm, [(-2.6, 0), (2.6, 0), (4.5, .75), (4.5, 1.5), (-4.5, 1.5), (-4.5, .75)], -1.65, 1.65, "X"), (PIERM,))
FOOT = plain("footing", lambda bm: rbox(bm, 0, 0, FX, FY, .12, 0, 1), (PIERM,))
CUT_ = rough_mat("cuto", [(0, hx("#c4611a"))], 1.5, pebble=.0, emit=.20, rough=.8, bumpk=.30); CUTO = CUT_.m


def cut_nodes():
    """切面：骨料一顆一顆、保護層裡的鋼筋、外圈亮橘描邊；重量光波經過時整段亮。"""
    q = CUT_; sp = q.N.new("ShaderNodeSeparateXYZ"); g = q.geo.outputs["Position"]; q.L.new(g, sp.inputs[0]); x, z = q.math("ABSOLUTE", sp.outputs["X"]), sp.outputs["Z"]; mm = q.math
    c = q.b.inputs["Base Color"].links[0].from_socket; hs = []
    for sc_, lo in ((2.6, .30), (5.5, .27)):
        v = q.N.new("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = sc_; q.L.new(g, v.inputs["Vector"]); se = q.N.new("ShaderNodeSeparateColor"); q.L.new(v.outputs["Color"], se.inputs[0]); on = mm("MULTIPLY", q.rng(v.outputs["Distance"], 1, 0, lo, lo + .05), q.rng(se.outputs[1], 0, 1, .40, .42)); c = q.mix(mm("MULTIPLY", on, .85), c, q.mix(se.outputs[2], hx("#94440f"), hx("#e59a55"))); hs.append(on)
    near = lambda v, at, w: mm("LESS_THAN", mm("ABSOLUTE", mm("SUBTRACT", v, at)), w)
    up = mm("GREATER_THAN", z, FT + .02); low = mm("SUBTRACT", 1.0, up); top = mm("GREATER_THAN", z, CAPB + .02); mid = mm("MULTIPLY", up, mm("SUBTRACT", 1.0, top))
    tie = mm("MULTIPLY", mm("LESS_THAN", mm("PINGPONG", mm("SUBTRACT", z, FT), .42), .035), mm("LESS_THAN", x, 1.0)); col_ = mm("MULTIPLY", mid, mm("MAXIMUM", mm("MAXIMUM", near(x, 1.0, .045), near(x, .34, .035)), tie))
    ft_ = mm("MULTIPLY", low, mm("MAXIMUM", mm("MULTIPLY", mm("MAXIMUM", near(z, SEAL + .36, .045), near(z, FT - .32, .045)), mm("LESS_THAN", x, FX - .24)), mm("MULTIPLY", mm("LESS_THAN", mm("PINGPONG", mm("ADD", sp.outputs["X"], 20.0), .33), .032), mm("LESS_THAN", mm("ABSOLUTE", mm("SUBTRACT", z, (SEAL + FT) / 2 + .02)), .70))))
    c = q.mix(mm("MAXIMUM", col_, ft_), c, (.16, .035, .012))
    edge = mm("MAXIMUM", mm("MULTIPLY", mid, mm("GREATER_THAN", x, CX - .11)), mm("MULTIPLY", low, mm("MAXIMUM", mm("GREATER_THAN", x, FX - .11), mm("MAXIMUM", mm("LESS_THAN", z, SEAL + .12), mm("GREATER_THAN", z, FT - .11))))); edge = mm("MAXIMUM", edge, mm("MULTIPLY", top, mm("MAXIMUM", mm("GREATER_THAN", x, 1.54), mm("MAXIMUM", mm("LESS_THAN", z, CAPB + .12), mm("GREATER_THAN", z, CAPT - .11)))))
    c = q.mix(edge, c, ORANGE); q.base(c); kp = pulse_node(q.N, q.L, lambda o_, a_, b_: mm(o_, a_, 0.0 if b_ is None else b_), z); q.L.new(q.mix(mm("MULTIPLY", kp, .7), c, (1., .50, .12)), q.b.inputs["Emission Color"]); q.L.new(mm("ADD", mm("ADD", .10, mm("MULTIPLY", edge, .10)), mm("MULTIPLY", kp, .75)), q.b.inputs["Emission Strength"])
cut_nodes()
PFACE = plain("capface", lambda bm: box(bm, (-1.65, -.60, 0), (1.65, 0, 1)), (CUTO,))
FFACE = plain("footface", lambda bm: rbox(bm, 0, -.29, FX, .28, .05, 0, 1), (CUTO,))      # 基腳的切面往前一點，把樁頭包住
CFACE = plain("colface", lambda bm: box(bm, (-CX, -.64, 0), (CX, 0, 1)), (CUTO,))        # 墩身的切面和水的切面同一個平面
FORM = plain("climbform", lambda bm: [prism(bm, stadium(CX + .16 + .10 * (k % 2), CY + .16 + .10 * (k % 2)), -1.5 + .37 * k, -1.5 + .37 * k + (.12 if k % 2 else .25)) for k in range(4)], (WALE,), smooth_angle=.5)
STARTB = plain("startbars", lambda bm: [cylZ(bm, -1.4, 1.3 + .25 * (i % 2), .05, (x * .84, y * .88), 8) for i, (x, y) in enumerate([(CX * u, CY * w) for u in np.linspace(-.95, .95, 7) for w in (.15, .95)])], (REBAR,))
def cage(bm):
    for z in (SEAL + .75, FT - .28):
        for i in range(12): x = -FX + .3 + i * (2 * FX - .6) / 11; box(bm, (x - .04, .1, z - .04), (x + .04, FY - .2, z + .04))
        for j in range(7): y = .16 + j * (FY - .4) / 6; box(bm, (-FX + .2, y - .04, z + .04), (FX - .2, y + .04, z + .12))
    for i in range(12): x = -FX + .3 + i * (2 * FX - .6) / 11; box(bm, (x - .035, .12, SEAL + .5), (x + .035, .19, FT - .2)); box(bm, (x - .035, FY - .3, SEAL + .5), (x + .035, FY - .23, FT - .2))
CAGE = plain("rebarcage", cage, (REBAR,))

# ---------------- 圍堰：鋼板樁一片一片、圍令和支撐 ----------------
SHEETS = []
def one_sheet(k, a, b, fixed, axis, sgn):
    """一片鋼板樁：U 形波浪的一節，a→b 沿牆、fixed＝牆的位置。"""
    n = [(0, 0), (.14, 0), (.30, 1), (.70, 1), (.86, 0), (1, 0)]; am, th = .42, .10; up = [(a + (b - a) * u, fixed + sgn * (am * v - am / 2)) for u, v in n]; lo = [(p, q + sgn * th) for p, q in up][::-1]; pts = up + lo
    if axis == "x": pts = [(q, p) for p, q in pts]
    o = plain(f"sheet{k}", lambda bm: (prism(bm, pts, WTIP, WTOP), cylZ(bm, WTIP, WTOP, .10, pts[0] if axis == "y" else pts[0], 10)), (SHEET,), smooth_angle=.4); SHEETS.append(o); return o
_n = 8; _sq = []
for i in range(_n): _sq.append((-W + 2 * W * i / _n, -W + 2 * W * (i + 1) / _n, D, "y", 1))
_m = 4; _ys = np.linspace(D, .06, _m + 1)                                    # 停在 0.06：端面和泥的切面共面會閃
_sl = [(_ys[i], _ys[i + 1], -W, "x", -1) for i in range(_m)]; _sr = [(_ys[i], _ys[i + 1], W, "x", 1) for i in range(_m)]
_ord = []
for i in range(4): _ord += [_sq[3 - i], _sq[4 + i]]
for i in range(4): _ord += [_sl[i], _sr[i]]
for k, (a, b, fx, ax, sg) in enumerate(_ord): one_sheet(k, a, b, fx, ax, sg)
CUTB = [plain(f"cutbar{k}", lambda bm, x=x: box(bm, (x - .15, -.09, WTIP), (x + .15, .02, WTOP)), (BARM,)) for k, x in enumerate((-W, W))]
def sheet_dz(k, f):
    """這一片現在離定位還差多高：先掉到河床，再一下一下打進去；最後整片拔起來。"""
    t = f - (F_SHEET[0] + 1.35 * k); q = max(0, 24 - 14.5 * float(ss(t, 0, 7))) if t < 7 else 9.5 * (1 - float(np.clip((t - 7) / 10, 0, 1))) + .10 * math.sin((t - 7) * 2.6) * float(ss(t, 7, 8) * (1 - ss(t, 16, 17)))
    return q + 26 * float(ss(f, F_PULL[0] + .5 * k, F_PULL[0] + .5 * k + 14)) ** 1.4
BR = []
def brace(k, z):
    def fill(bm):
        for y in (D - .55,): prism(bm, [(-W + .3, z - .22), (W - .3, z - .22), (W - .3, z + .22), (-W + .3, z + .22)], y - .2, y + .2, "Y")
        for sx in (-1, 1): box(bm, (sx * (W - .55) - .2, -D, z - .22), (sx * (W - .55) + .2, D - .4, z + .22))
        cylX(bm, -W + .7, W - .7, .20, (D - 1.35, z), 20)
        for sx in (-1, 1): btube(bm, [(sx * (W - .7), D - 2.6, z), (sx * (W - 2.6), D - .7, z)], .14, 14)
    BR.append(plain(f"brace{k}", fill, (WALE,), smooth_angle=.5))
brace(0, .9); brace(1, -3.6)

# ---------------- 樁、打樁錘、抓斗、特密管、抽水機、吊籃 ----------------
PILES = []
for k, (x, y) in enumerate([(x, -.10) for x in PX] + [(x, 2.6) for x in PX]):
    L_ = PTOP - PTIP; PILES.append(plain(f"pile{k}", lambda bm, x=x, y=y: (lathe(bm, [(0, PTIP), (.10, PTIP), (PR, PTIP + .9), (PR, PTOP - .34), (PR + .05, PTOP - .33), (PR + .05, PTOP - .04), (PR, PTOP), (0, PTOP)], 32, "Z", (x, y, 0)), *[lathe(bm, [(PR - .01, PTIP + z - .05), (PR + .025, PTIP + z), (PR - .01, PTIP + z + .05)], 32, "Z", (x, y, 0)) for z in (4.3, 8.6)]), (PILEM,), smooth_angle=.5))
PW = [(146, 154, 165), (162, 168, 176), (173, 179, 187), (184, 190, 197)]      # 每根：吊進來、開始打、到底
def blows(k): return 5 if k % 4 == 0 else 3
def pile_dz(k, f):
    a, h, b = PW[k % 4]; n = blows(k)
    if f < h: return lerp(24.0, 8.9, float(ss(f, a, a + 6)))
    u = float(np.clip((f - h) / (b - h), 0, 1)) * n; i = min(int(u), n - 1); return 8.9 * (1 - (i + float(ss(u - i, .30, .62))) / n)
def ham_up(k, f):
    """錘頭離樁帽多高：慢慢舉起、重重落下。"""
    a, h, b = PW[k]; n = blows(k); u = (f - h) / (b - h) * n
    if not 0 < u < n: return .0
    v = u - int(u); return .8 * float(ss(v, .0, .10) * (1 - ss(v, .20, .31)) if v < .5 else ss(v, .55, 1.0) if u < n - .5 else 0)
def ham_at(f):
    """整支錘的（x、樁頂高度、第幾根）：兩根之間升起、平移、放下。"""
    k = max([i for i, w in enumerate(PW) if f >= w[1]] + [0]); a, h, b = PW[k]; z = PTOP + pile_dz(k, f)
    if k == 0 and f < h: return PX[0], z + 10 * (1 - float(ss(f, 146, 153))), 0
    if f > b and k < 3: q = float(ss(f, b, PW[k + 1][1])); return lerp(PX[k], PX[k + 1], float(ss(f, b + 1, PW[k + 1][1] - 1))), lerp(z, PTOP + 8.9, q) + 1.0 * math.sin(math.pi * q), k
    return PX[k], z, k
HAM = empty("hammer"); plain("hamframe", lambda bm: [box(bm, (sx * .62 - .09, -.55 * 0 - .30, 0), (sx * .62 + .09, .30, 4.0)) for sx in (-1, 1)] + [box(bm, (-.75, -.36, 3.9), (.75, .36, 4.25)), lathe(bm, [(0, -.35), (.62, -.35), (.66, -.3), (.66, .25), (.5, .32), (0, .32)], 32)], (YELS,), HAM, .5)
RAM = plain("ram", lambda bm: rbox(bm, 0, 0, .46, .40, .1, .36, 2.5), (DARK,), HAM)
def shell(sg):
    def fill(bm):
        pts = [(0, 0)] + [(sg * 1.55 * math.sin(a), -1.55 * math.cos(a) * .95) for a in np.linspace(0, math.pi / 2, 12)]; prism(bm, pts, -1.25, 1.25, "Y"); [prism(bm, [(sg * .06 , -1.38), (sg * .30, -1.36), (sg * .12, -1.75)], y - .09, y + .09, "Y") for y in np.linspace(-1.05, 1.05, 6)]
    return fill
BUCK = empty("bucket"); SHL = [plain(f"shell{s}", shell(s), (YELS,), BUCK, .5) for s in (-1, 1)]; plain("buckhead", lambda bm: (rbox(bm, 0, 1.0, .5, .34, .08, -.5, .5, "Y"), box(bm, (-.10, -.9, -.05), (.10, .9, .75)), *[btube(bm, [(sx * .3, y, .95), (sx * 1.2, y, .02)], .07, 10) for sx in (-1, 1) for y in (-.7, .7)]), (GREYS,), BUCK)
BMUD = plain("buckmud", lambda bm: lathe(bm, [(0, .0), (1.25, 0), (1.1, .22), (.6, .42), (0, .5)], 24, "Z"), (MUDM.m,), BUCK); BMUD.scale = (1, .8, 1)
D7, _, F7 = uvs(7, 10); NDR = 46; _rg = np.random.default_rng(3); DRP = _rg.uniform(0, 1, (NDR, 4)); DROPS = mesh_ob("muddrops", *merge([(D7 * .001, F7)] * NDR), MUDM)
def tremie():
    e = empty("tremie"); n = 24; a = np.linspace(0, math.pi, n); R_, T_ = .46, .11
    plain("tpipe", lambda bm: prism(bm, [(R_ * math.cos(q), R_ * math.sin(q)) for q in a] + [((R_ - T_) * math.cos(q), (R_ - T_) * math.sin(q)) for q in a[::-1]], 0, 15.4), (GREYS,), e, .5); plain("tbars", lambda bm: [box(bm, (sx * (R_ - T_ / 2) - T_ / 2, -.14, 0), (sx * (R_ - T_ / 2) + T_ / 2, .01, 15.4)) for sx in (-1, 1)], (YBAR,), e)
    plain("tflange", lambda bm: [prism(bm, [((R_ + .12) * math.cos(q), (R_ + .12) * math.sin(q)) for q in a] + [((R_ + .0) * math.cos(q), (R_ + .0) * math.sin(q)) for q in a[::-1]], z, z + .14) for z in (4.0, 8.0, 12.0)], (YELS,), e, .5)
    plain("hopper", lambda bm: (prism(bm, [(-1.3, 16.9), (-1.22, 16.9), (-.36, 15.3), (-.44, 15.3)], -.14, 1.1, "Y"), prism(bm, [(1.3, 16.9), (1.22, 16.9), (.36, 15.3), (.44, 15.3)], -.14, 1.1, "Y"), prism(bm, [(-1.3, 16.9), (1.3, 16.9), (.44, 15.3), (-.44, 15.3)], 1.0, 1.1, "Y")), (YELS,), e); return e
YBAR = glow("ybar", hx("#f0b323"), .5)
TREM = tremie()
FLOWM = rough_mat("flowc", [(0, hx("#a3a29c"))], 1.6, pebble=.0, emit=.10, bumpk=.1); _fw = FLOWM.attr("fl", "Vector"); _fn = FLOWM.N.new("ShaderNodeTexNoise"); _fn.inputs["Scale"].default_value = 3.5; _fn.inputs["Detail"].default_value = 5; FLOWM.L.new(_fw, _fn.inputs["Vector"]); _fc = FLOWM.mix(FLOWM.rng(_fn.outputs["Fac"], 0, 1, .38, .60), hx("#6d6c66"), hx("#8f8d86")); FLOWM.base(_fc); FLOWM.L.new(_fc, FLOWM.b.inputs["Emission Color"])
_fz = np.linspace(0, 16.4, 70); _fv = np.stack([np.r_[-np.ones(70), np.ones(70)] * np.r_[(.33 + .8 * np.clip((_fz - 15.4) / 1.5, 0, 1)), (.33 + .8 * np.clip((_fz - 15.4) / 1.5, 0, 1))], np.full(140, -.06), np.r_[_fz, _fz]], -1); _i = np.arange(69)
FLOW = mesh_ob("pipeflow", _fv, np.stack([_i, _i + 70, _i + 71, _i + 1], -1), FLOWM, attrs={"fl": ("FLOAT_VECTOR", _fv)}); FLOW.parent = TREM
PUMPX = 4.32
PUMP = empty("pump"); plain("pumpbody", lambda bm: (lathe(bm, [(0, 0), (.30, 0), (.34, .06), (.34, .30), (.27, .36), (.27, .95), (.18, 1.05), (0, 1.05)], 28), *[box(bm, (.26 * math.cos(a) - .02, .26 * math.sin(a) - .02, .4), (.30 * math.cos(a) + .02, .30 * math.sin(a) + .02, .92)) for a in np.linspace(0, 6.28, 13)[:-1]]), (YELS,), PUMP, .5)
HOSEP = catmull([(PUMPX, 0, 1.0), (PUMPX - .05, .02, 3.5), (PUMPX, 0, 8), (PUMPX, 0, 11.4), (PUMPX + .22, 0, 12.30), (PUMPX + .62, 0, 12.62), (PUMPX + 1.02, 0, 12.50), (PUMPX + 1.24, 0, 12.30)], 10); plain("hose", lambda bm: btube(bm, [(p.x - PUMPX, p.y, p.z) for p in HOSEP], .17, 16), (plastic("hose", hx("#e8c21e"), .5, .2),), PUMP, 1.)
JETM = Mt("jet", hx("#d6f3fb"), .2, fog=False, emit=.45); _jn = JETM.noise(1.0, 4, (2.2, 5, 1), "fl"); JETM.L.new(JETM.rng(_jn, .55, 1, .35, .6), JETM.b.inputs["Alpha"]); JETM.m.surface_render_method = "BLENDED"
_jt = np.linspace(0, .645, 26); JP_ = np.stack([PUMPX + 1.24 + 1.0 * _jt, 0 * _jt + .3, SEAL + 12.32 - .9 * _jt - 4.9 * _jt**2], -1); _jv, _jf = tube(JP_, .16 + .16 * _jt, 12); JET = mesh_ob("jet", _jv, _jf, JETM, attrs={"fl": ("FLOAT_VECTOR", _jv)}); JET.visible_shadow = False; JFL = np.stack([np.repeat(_jt * 4, 12), np.tile(np.arange(12) / 12 * 2, 26), 0 * _jv[:, 0]], -1)
NSI = 64; SIL = _rg.uniform(0, 1, (NSI, 4)); SILT = mesh_ob("silt", *merge([(D7 * .001, F7)] * NSI), glow("siltm", hx("#c9b48c"), .25)); SILT.visible_shadow = False
NSP = 60; SPR = _rg.uniform(0, 1, (NSP, 4)); SPL = mesh_ob("splash", *merge([(D7 * .001, F7)] * NSP), JETM); SPL.visible_shadow = False
BASK = empty("basket"); BX = -4.30
plain("basketf", lambda bm: (box(bm, (-.5, -.5, 0), (.5, .5, .08)), *[box(bm, (sx * .48 - .03, sy * .48 - .03, 0), (sx * .48 + .03, sy * .48 + .03, 1.15)) for sx in (-1, 1) for sy in (-1, 1)], *[box(bm, (-.5, sy * .48 - .025, z), (.5, sy * .48 + .025, z + .05)) for sy in (-1, 1) for z in (.55, 1.1)], *[btube(bm, [(sx * .46, sy * .46, 1.15), (0, 0, 2.9)], .025, 8) for sx in (-1, 1) for sy in (-1, 1)]), (YELS,), BASK)
MEN = []
def workwear():
    s = Mt("workwear", hx("#ff6a12"), .7, fog=False, emit=.12); sp = s.N.new("ShaderNodeSeparateXYZ"); s.L.new(s.tc.outputs["Object"], sp.inputs[0]); z = sp.outputs["Z"]; band = s.math("MULTIPLY", s.rng(z, 0, 1, 1.06, 1.07), s.rng(z, 1, 0, 1.13, 1.14)); c = s.mix(s.rng(z, 0, 1, .92, .93), hx("#22324a"), s.mix(band, hx("#ff6a12"), hx("#f3f0c8"))); s.base(c); s.L.new(c, s.b.inputs["Emission Color"]); return s.m
WORK = workwear()
def man(par, x, y, rz, seed):
    b = craft_people.person(WORK, SKIN, 0, seed); b.parent = par; b.location = (x, y, .08); b.rotation_euler = (0, 0, rz); h = plain(f"helmet{seed}", lambda bm: lathe(bm, [(.16, 1.63), (.125, 1.65), (.12, 1.72), (.07, 1.785), (0, 1.80)], 20, "Z", (0, .01, 0)), (HELM,), b, 1.); MEN.append(b); return b
man(BASK, -.2, -.12, 2.6, 1); man(BASK, .24, .1, 3.6, 2)

# ---------------- 起重機駁船 ----------------
def cylY_(bm, x, z): lathe(bm, [(0, 10.2), (.38, 10.2), (.38, 20.0), (0, 20.0)], 24, "Y", (x, 0, z))
BARGE = empty("barge")
plain("bhull", lambda bm: rbox(bm, 12, 15, 16, 6.2, .8, -.9, .95), (HULL,), BARGE, .5); plain("bdeck", lambda bm: rbox(bm, 12, 15, 15.7, 5.9, .7, .95, 1.03), (WOODD,), BARGE)
plain("bfender", lambda bm: [lathe(bm, [(.28, -.15), (.5, -.15), (.5, .15), (.28, .15), (.28, -.15)], 20, "Y", (-2 + 3 * i, 8.6, .25)) for i in range(10)], (TYRE,), BARGE, .5)
plain("bstuff", lambda bm: (rbox(bm, 19, 13.5, 2.4, 1.3, .1, 1.03, 3.4), *[cylX(bm, 13, 23, .4, (11 + .85 * i, 1.45), 20) for i in range(2)]), (steel("cont", hx("#b5452e"), .3),), BARGE)
plain("bcargo", lambda bm: ([rbox(bm, .4 + .8 * i, 1.12 + .34 * j, .34, .14, .05, 10.2, 13.6, "Y", 3) for i in range(4) for j in range(3 - i % 2)], rbox(bm, -1.6, 12.6, 1.1, 1.0, .08, 1.03, 2.3), rbox(bm, -1.6, 15.4, 1.1, 1.0, .08, 1.03, 1.9)), (SHEET,), BARGE)
plain("bpiles", lambda bm: [cylY_(bm, 4.6 + .84 * i + .42 * (j % 2), 1.45 + .72 * j) for j in range(2) for i in range(3 - j)], (PILEM,), BARGE, .5)
plain("brail", lambda bm: [box(bm, (-3.4 + 1.6 * i, 9.2, 1.03), (-3.34 + 1.6 * i, 9.26, 2.1)) for i in range(18)] + [box(bm, (-3.4, 9.2, z), (23.9, 9.26, z + .05)) for z in (1.55, 2.06)], (YELS,), BARGE)
CRB = empty("cranebody", (7.5, 14.0, 1.03), BARGE)
plain("ctracks", lambda bm: [rbox(bm, 0, .55, 2.5, .52, .5, sy * 1.6 - .4, sy * 1.6 + .4, "Y") for sy in (-1, 1)], (DARK,), CRB); plain("cbody", lambda bm: (rbox(bm, -1.2, 0, 2.6, 1.6, .2, 1.15, 3.1), cylZ(bm, .9, 1.2, 1.0)), (REDP,), CRB, .5); plain("ccab", lambda bm: rbox(bm, 1.0, -1.35, .9, .6, .15, 1.2, 3.3), (GLASS,), CRB)
BOOM = empty("boom"); BL = 28.0
def lattice(bm):
    for sx in (-1, 1):
        for sy in (-1, 1): btube(bm, [(sx * .3, sy * .3, 0), (sx * .55, sy * .55, 3), (sx * .55, sy * .55, BL - 4), (sx * .2, sy * .2, BL)], .07, 8)
    for i in range(22):
        z = 3 + i; q = .55; s_ = 1 if i % 2 else -1
        for a, b in (((-q, -q), (q, -q)), ((q, -q), (q, q)), ((q, q), (-q, q)), ((-q, q), (-q, -q))): btube(bm, [(a[0], a[1], z) if s_ > 0 else (b[0], b[1], z), (b[0], b[1], z + 1) if s_ > 0 else (a[0], a[1], z + 1)], .035, 6)
plain("boomlat", lattice, (REDP,), BOOM, .6)
CAB = plain("cable", lambda bm: [cylZ(bm, 0, 1, .045, (sx * .09, 0), 8) for sx in (-1, 1)], (CABLE,)); HOOK = plain("hookblock", lambda bm: (rbox(bm, 0, .55, .30, .42, .1, -.16, .16, "Y"), btube(bm, [(0, 0, .2), (0, 0, -.1), (.12, 0, -.25), (0, 0, -.36), (-.12, 0, -.25)], .05, 8)), (YELS,))

# ---------------- 車、魚、拋石、箭頭 ----------------
def wheel(bm, x, y, r=.5, w=.32): lathe(bm, [(0, -w / 2), (r * .55, -w / 2), (r * .6, -w * .42), (r * .92, -w / 2), (r, -w * .32), (r, w * .32), (r * .92, w / 2), (r * .6, w * .42), (r * .55, w / 2), (0, w / 2)], 28, "Y", (x, y, r))
def truck(name, body, box_):
    e = empty(name); wh = [(-5.6), (-4.5), (-3.4), (2.2), (4.9)]
    plain(name + "box", lambda bm: (rbox(bm, -2.1, 0, 4.9, 1.25, .06, 1.15, 3.85), *[box(bm, (-6.7 + .7 * i, sy * 1.27 - .03, 1.25), (-6.55 + .7 * i, sy * 1.27 + .03, 3.75)) for i in range(14) for sy in (-1, 1)]), (box_,), e); plain(name + "frame", lambda bm: (box(bm, (-6.9, -.5, .75), (5.4, .5, 1.12)), *[wheel(bm, x, sy * 1.02) for x in wh for sy in (-1, 1)], *[box(bm, (-2.4, sy * 1.15 - .04, .45), (1.0, sy * 1.15 + .04, 1.0)) for sy in (-1, 1)]), (TYRE,), e, .5)
    plain(name + "cab", lambda bm: prism(bm, [(3.3, .7), (5.75, .7), (5.82, 1.6), (5.60, 1.75), (5.30, 2.85), (4.9, 3.15), (3.3, 3.45)], -1.2, 1.2, "Y"), (body,), e, .4); plain(name + "win", lambda bm: (prism(bm, [(5.63, 1.80), (5.66, 1.82), (5.38, 2.80), (5.34, 2.78)], -1.05, 1.05, "Y"), *[prism(bm, [(4.1, 1.85), (5.35, 1.85), (5.10, 2.72), (4.1, 2.72)], sy * 1.215 - .01, sy * 1.215 + .01, "Y") for sy in (-1, 1)]), (GLASS,), e); plain(name + "trim", lambda bm: ([box(bm, (x, sy * 1.205 - .012, .95), (x + .035, sy * 1.205 + .012, 2.95)) for x in (4.02, 5.32) for sy in (-1, 1)] + [box(bm, (4.02, sy * 1.205 - .012, z), (5.35, sy * 1.205 + .012, z + .035)) for z in (.95, 1.72) for sy in (-1, 1)] + [box(bm, (4.15, sy * 1.23 - .03, 1.5), (4.45, sy * 1.23 + .03, 1.56)) for sy in (-1, 1)] + [rbox(bm, 5.62, 2.35, .07, .30, .05, sy * 1.42 - .10, sy * 1.42 + .10, "Y", 3) for sy in (-1, 1)] + [box(bm, (5.45, min(sy * 1.2, sy * 1.42), 2.62), (5.62, max(sy * 1.2, sy * 1.42), 2.66)) for sy in (-1, 1)] + [box(bm, (5.79, -.8, .98 + .14 * i), (5.84, .8, 1.05 + .14 * i)) for i in range(4)] + [lathe(bm, [(0, 0)] + [(.62, 0), (.62, .05), (.52, .05), (.52, 0)][:0] + [(.01, .01), (0, .01)], 6, "Y", (4.9, 0, .5))] + [prism(bm, [(x + .66 * math.cos(q), .5 + .66 * math.sin(q)) for q in np.linspace(0, math.pi, 13)] + [(x + .56 * math.cos(q), .5 + .56 * math.sin(q)) for q in np.linspace(math.pi, 0, 13)], sy * 1.12 - .14, sy * 1.12 + .14, "Y") for x in (4.9, -3.4, -4.5, -5.6) for sy in (-1, 1)]), (DARK,), e); plain(name + "bright", lambda bm: [lathe(bm, [(0, -.02), (.26, -.02), (.28, 0), (.24, .02), (0, .03)], 16, "Y", (x, sy * 1.19, .5)) for x in wh for sy in (-1, 1)] + [box(bm, (-7.0, sy * 1.262 - .02, 1.12), (2.8, sy * 1.262 + .02, 1.24)) for sy in (-1, 1)] + [prism(bm, [(3.35, 3.44), (4.75, 3.2), (4.6, 3.34), (3.35, 3.86)], -1.05, 1.05, "Y"), cylZ(bm, .62, 1.05, .30, (2.75, -.95), 16)], (GREYS,), e, .5); plain(name + "marker", lambda bm: [box(bm, (-6.4 + 1.7 * i, sy * 1.285 - .015, 1.28), (-6.28 + 1.7 * i, sy * 1.285 + .015, 1.36)) for i in range(6) for sy in (-1, 1)], (LAMP,), e); plain(name + "lamps", lambda bm: [box(bm, (5.76, sy * .9 - .16, .95), (5.86, sy * .9 + .16, 1.2)) for sy in (-1, 1)], (LAMP,), e); return e
def car(name, body):
    e = empty(name); plain(name + "b", lambda bm: rbox(bm, 0, .72, 2.15, .36, .22, -.86, .86, "Y"), (body,), e, .5); plain(name + "c", lambda bm: prism(bm, [(-1.75, 1.0), (1.15, 1.0), (.45, 1.52), (-1.15, 1.55)], -.74, .74, "Y"), (GLASS,), e, .5); plain(name + "w", lambda bm: [wheel(bm, x, sy * .78, .34, .24) for x in (-1.35, 1.35) for sy in (-1, 1)], (TYRE,), e, .5); plain(name + "l", lambda bm: [box(bm, (2.10, sy * .6 - .14, .74), (2.17, sy * .6 + .14, .88)) for sy in (-1, 1)], (LAMP,), e); return e
CARS = [(truck("truckA", REDP, WHP), 5, .46), (car("carA", plastic("cpA", hx("#e3b120"), .3, .8)), 27, .46), (truck("truckB", plastic("cpB", hx("#1f5fae"), .3, .6), steel("contB", hx("#c9622d"), .15)), 408, .46), (car("carB", plastic("cpC", hx("#dfe3e6"), .25, .8)), 442, .46)]     # （車, 開到橋墩正上方那一格, 每格幾公尺）
def carx(f, f0, v):
    d = f - f0; d = (d + NF / 2) % NF - NF / 2; return v * d
FISHM = Mt("fish", hx("#d7a24a"), .4, fog=False, emit=.16); _fs = FISHM.N.new("ShaderNodeSeparateXYZ"); FISHM.L.new(FISHM.tc.outputs["Object"], _fs.inputs[0]); FISHM.base(FISHM.mix(FISHM.rng(_fs.outputs["Z"], 0, 1, -.08, .12), hx("#e8a94a"), hx("#8a4a22")))
def fishmesh():
    u = np.linspace(0, 1, 30); h = .19 * np.sin(np.pi * u ** .72) ** .8 + .012; h = np.where(u > .8, .035 + .75 * (u - .8), h); w = .085 * np.sin(np.pi * np.clip(u / .86, 0, 1) ** .7) + .006; a = np.arange(14) / 14 * 2 * math.pi; V = np.stack([np.repeat(.5 - u, 14), (w[:, None] * np.cos(a)).ravel(), (h[:, None] * np.sin(a)).ravel()], -1); i = np.arange(29)[:, None]; j = np.arange(14)[None]; return V, np.stack([i * 14 + j, i * 14 + (j + 1) % 14, (i + 1) * 14 + (j + 1) % 14, (i + 1) * 14 + j], -1).reshape(-1, 4)
FV, FF_ = fishmesh(); FV = FV * 1.15
def fishmat(k, belly, back):
    q = Mt(f"fish{k}", back, .35, fog=False, emit=.05); z = q.N.new("ShaderNodeSeparateXYZ"); q.L.new(q.tc.outputs["Object"], z.inputs[0]); st = q.N.new("ShaderNodeTexWave"); st.inputs["Scale"].default_value = 3.2; q.L.new(q.tc.outputs["Object"], st.inputs["Vector"]); c = q.mix(q.rng(z.outputs["Z"], 0, 1, -.08, .10), belly, back); c = q.mix(q.math("MULTIPLY", st.outputs["Fac"], (.0, .5, .25)[k]), c, (.03, .035, .03)); q.base(c); q.L.new(c, q.b.inputs["Emission Color"]); return q
FMS = [fishmat(0, hx("#f0e2c0"), hx("#c8642a")), fishmat(1, hx("#e6e3b8"), hx("#5d7038")), fishmat(2, hx("#e8eef0"), hx("#7d929c"))]
FISH = [(mesh_ob(f"fish{k}", FV * [1 + .15 * (k % 3), 1, (1, 1.35, .8)[k % 3]], FF_, FMS[k % 3]), x, z, d, s) for k, (x, z, d, s) in enumerate(((7.0, -2.6, 1, 1.0), (8.3, -4.6, -1, .8), (-7.2, -3.4, -1, 1.05), (-8.6, -5.4, 1, .75), (-6.9, -5.9, 1, .7), (9.4, -3.3, 1, .7)))]
STONEM = rough_mat("riprap", [(0, hx("#8b8983"))], 2.0, emit=.08)
def stones():
    g = np.random.default_rng(11); L_ = []
    for k in range(70):
        sx = 1 if k % 2 else -1; r_ = g.uniform(.22, .42); x = sx * g.uniform(FX + .2, W + .5); y = g.uniform(-.1, D); q = D9 * (1 + .22 * np.sign(np.sin(D9 @ g.normal(size=3) * 3)) * .6 + .1 * np.sin(D9 @ g.normal(size=3) * 5)[:, None] * 0)[:, None][:, 0, None] if False else D9 * (1 + .25 * np.sin(D9 @ (g.normal(size=3) * 2.4) + g.uniform(0, 6)))[:, None]; L_.append((q * r_ * [1.15, 1, .8] + [x, y, ZB - .15 + g.uniform(0, .25)], F9))
    return merge(L_)
def boulders():
    """嵌在剖面裡、凸出來一點的真石頭：越深越大越多。"""
    g = np.random.default_rng(21); L_ = []; pts = []
    while len(pts) < 150:
        x, z = g.uniform(-19, 19), g.uniform(-20.6, ZB - .5); r_ = g.uniform(.10, .22) + .34 * g.uniform() ** 3 * ss(-z, 9, 20); 
        if abs(x) < W + .5 and z > EX - .7: continue
        if min(abs(x - p) for p in PX) < PR + r_ + .12 or min(abs(x - W), abs(x + W)) < r_ + .3 and z > WTIP - .5: continue
        if any(math.hypot(x - a, z - b) < r_ + c + .05 for a, b, c in pts): continue
        pts.append((x, z, r_)); L_.append((D9 * (1 + .20 * np.sin(D9 @ (g.normal(size=3) * 2.6) + g.uniform(0, 6)))[:, None] * r_ * [1.3, .75, .85] + [x, -.02, z], F9))
    return merge(L_)
D9, _, F9 = uvs(12, 16); BOULD = mesh_ob("boulders", *boulders(), rough_mat("bould", [(0, hx("#8d7a63")), (-15.5, hx("#77695a"))], 2.2, emit=.03, bumpk=.5))
STONES = mesh_ob("riprap", *stones(), STONEM)
GHM = Mt("ghost", hx("#ff7a1e"), fog=False); _e = GHM.N.new("ShaderNodeEmission"); _e.inputs[0].default_value = (1., .27, .03, 1); _e.inputs[1].default_value = .9; _t = GHM.N.new("ShaderNodeBsdfTransparent"); _m = GHM.N.new("ShaderNodeMixShader"); GH_K = _m.inputs[0]; GHM.L.new(_t.outputs[0], _m.inputs[1]); GHM.L.new(_e.outputs[0], _m.inputs[2]); GHM.L.new(_m.outputs[0], GHM.out.inputs[0]); GHM.m.surface_render_method = "BLENDED"
def ghost_mesh(bm):                         # 泥土蓋回來時，樁和基腳的半透明殘影（一張平面剪影，不重疊）
    q = lambda a, b, c, d: bm.faces.new([bm.verts.new((x, 0, z)) for x, z in ((a, c), (b, c), (b, d), (a, d))])
    q(-FX, FX, SEAL, FT)
    for x in PX: q(x - PR, x + PR, PTIP + .9, SEAL - .02); bm.faces.new([bm.verts.new(p) for p in ((x - PR, 0, PTIP + .88), (x, 0, PTIP), (x + PR, 0, PTIP + .88))])
GHOST = plain("ghost", ghost_mesh, (GHM.m,)); GHOST.visible_shadow = False
ARM_ = glow("arrow", (1., .93, .70), 2.2)
def chev(bm): prism(bm, [(-.62, .36), (0, -.34), (.62, .36), (.62, .80), (0, .10), (-.62, .80)], -.05, .05, "Y")
def clods():
    g = np.random.default_rng(5); L_ = []
    for sx in (-1, 1):
        for k in range(26): z = SEAL + .1 - (SEAL - EX + .3) * (k + g.uniform(0, 1)) / 26; r_ = .10 + .42 * g.uniform() ** 2.5; L_.append((D9 * (1 + .25 * np.sin(D9 @ (g.normal(size=3) * 2.6) + g.uniform(0, 6)))[:, None] * r_ * [1.1, .45, .9] + [sx * (W + g.uniform(-.34, .06)), .06, z], F9))
        for k in range(18): L_.append((D9 * (1 + .25 * np.sin(D9 @ (g.normal(size=3) * 2.6)))[:, None] * g.uniform(.10, .24) * [1.2, .45, .8] + [sx * g.uniform(FX + .1, W), -.02, EX - .2 + g.uniform(-.12, .06)], F9))
    return merge(L_)
CLODS = mesh_ob("clods", *clods(), MUDM); ARR = [plain(f"arrow{k}", chev, (ARM_,), smooth_angle=.4) for k in range(3 + 4 * 3)]
for o in ARR: o.visible_shadow = False

# ---------------- 光 ----------------
craft_people.sky([(0, hx("#f8e9cc")), (.035, hx("#dfe8e6")), (.13, hx("#8fc3e8")), (.45, hx("#4a93d2")), (1, hx("#3a7fc0"))], (-.78, -.50, .52), P.get("sun", 5.0), (1.0, .84, .62), P.get("world_k", .60), rim=((.5, .7, .45), .8, (.8, .9, 1.)), angle=.045)
def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col; ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc; ld.specular_factor = .1;  ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return ob
def clouds():
    nt = sc.world.node_tree; N, L = nt.nodes, nt.links; bg = next(n for n in N if n.type == "BACKGROUND"); src = bg.inputs[0].links[0].from_socket; tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (2.2, 2.2, 9.0); L.new(tc.outputs["Generated"], mp.inputs[0]); n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1.7; n.inputs["Detail"].default_value = 8; n.inputs["Roughness"].default_value = .55; L.new(mp.outputs[0], n.inputs["Vector"])
    a = N.new("ShaderNodeMapRange"); a.interpolation_type = "SMOOTHSTEP"; a.inputs["From Min"].default_value, a.inputs["From Max"].default_value, a.inputs["To Max"].default_value = .50, .68, .85; L.new(n.outputs["Fac"], a.inputs["Value"]); x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; L.new(a.outputs[0], x.inputs["Factor"]); A_, B_ = [i for i in x.inputs if i.type == "RGBA"]; L.new(src, A_); B_.default_value = (1., .95, .88, 1); L.new(next(o for o in x.outputs if o.type == "RGBA"), bg.inputs[0])
clouds()
for _o in sc.objects:
    if _o.type == "LIGHT" and _o.name == "rim": _o.data.specular_factor = 0.0; _o.data.use_shadow = False
for _o in sc.objects:
    if _o.type == "LIGHT" and _o.name == "sun": _o.data.specular_factor = .25
INNER = area("inner", (0, -9, -3), (0, 2, -8), 7, 1.0, (1., .95, .86))

# ---------------- 相機：（格, 目標 x,y,z, 看得到的高度, 方位角, 仰角） ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); cam.data.clip_end = 900; cam.data.clip_start = 1.0; cam.data.lens = 50; sc.camera = cam
SHOTS = [(1, 0, 0, 3.0, 27, 62, 8), (24, 0, 0, 2.2, 28, 68, 7.5), (60, 0, 0, -1.5, 34, 84, 6), (84, 0, 0, -4.5, 37, 92, 7), (118, 0, 0, -4.6, 35, 95, 9), (146, 0, 0, -7.6, 36, 94, 11), (170, 0, 0, -11.0, 32, 96, 13), (196, 0, 0, -11.4, 30, 96, 13), (209, 0, 0, -5.6, 28, 96, 12), (226, 0, 0, -8.6, 19, 95, 12), (244, 0, 0, -8.4, 18, 96, 13),
         (258, 0, 0, -4.8, 26, 95, 14), (290, .2, 0, -5.6, 27, 97, 27), (308, .2, 0, -6.2, 25, 97, 27), (328, 0, 0, -4.5, 28, 94, 18), (350, 0, 0, -2.5, 34, 90, 8), (384, 0, 0, -4.2, 43, 83, 12), (400, 0, 0, -6.4, 42, 80, 14), (420, .2, 0, -14.5, 25, 77, 15), (429, .2, 0, -14.8, 25, 76, 15), (445, 0, 0, -4.0, 36, 70, 12), (456, 0, 0, 1.6, 31, 65, 9), (NF + 1, 0, 0, 3.0, 27, 62, 8)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]; _SX = [s[0] for s in SHOTS]
def set_cam(f):
    v = [pchip(_SX, [s[k] for s in SHOTS], f) for k in range(1, 7)]; d = v[3] * 50 / 36; az, el = math.radians(v[4]), math.radians(v[5]); t = Vector(v[:3]); cam.location = t + d * Vector((-math.cos(az) * math.cos(el), -math.sin(az) * math.cos(el), math.sin(el))); cam.rotation_mode = "QUATERNION"; cam.rotation_quaternion = (t - cam.location).to_track_quat("-Z", "Y")


def hide(o, h):
    o.hide_render = bool(h)
    for c in o.children: hide(c, h)
def balls(P_, r_): return (P_[:, None, :] + D7[None] * np.asarray(r_)[:, None, None]).reshape(-1, 3)


def goto(f):
    f = float(f); cp = cutplane(f); inside = cp > -.4; set_cam(f)
    for v in CLIP["A"]: v.outputs[0].default_value = cp
    for v in CLIP["B"]: v.outputs[0].default_value = cp - .6            # 水面切在水的切面那裡，中間才不會露一條縫
    work = F_SHEET[0] - 14 < f < F_PULL[1]; lv = inner_level(f)
    # 切面
    mid = inside and F_DIG[0] < f < F_BACK[0] - 2
    for nm in ("mudL", "mudR"): x = XS[nm]; setstrip(bpy.data.objects[nm], rock_top(x), bed(x, cp), cp)
    x = XS["mudM"]; setstrip(bpy.data.objects["mudM"], rock_top(x), floor(x, 0 * x, f) if mid else bed(x, cp), cp); x = XS["rock"]; setstrip(bpy.data.objects["rock"], 0 * x + ZBOT, rock_top(x), cp)
    so = bpy.data.objects["sealf"]; x = XS["sealf"]; hide(so, not (F_POUR[0] < f and inside and f < F_BACK[0] + 9)); st_ = seal_top(x, f); setstrip(so, 0 * x + EX - .2, st_, -.03)
    bf = ramp(f, 361, 379)
    for nm in ("fillL", "fillR"): x = XS[nm]; q = bpy.data.objects[nm]; hide(q, bf < .01 or not inside); setstrip(q, 0 * x + SEAL, SEAL + (ZB - SEAL) * bf + .10 * np.sin(x * 5) * bf, -.02)
    wav = lambda x: .09 + .05 * np.sin(x * .9 + f * .13) + .03 * np.sin(x * 2.1 - f * .19)
    for nm in ("watL", "watR"): x = XS[nm]; setstrip(bpy.data.objects[nm], bed(x, cp), wav(x), cp - .6)
    x = XS["watM"]; wm = bpy.data.objects["watM"]; low = (np.maximum(floor(x, 0 * x, f), seal_top(x, f) if f > F_POUR[0] else -99) if mid and f < F_FOOT[0] else np.where(np.abs(x) < FX, foot_top(f), SEAL) if mid and f < F_FLOOD[1] + 2 else bed(x, cp)); iso_ = F_SHEET[1] - 4 < f < F_PULL[0] + 3; setstrip(wm, low, np.maximum(low, lv + wav(x)), -.03 if iso_ else cp - .6); hide(wm, lv < SEAL + .02 and f > F_PUMP[0])
    iso = ramp(f, 92, 112) * (1 - ramp(f, F_PULL[0], F_PULL[1])) ; W_AL.default_value = lerp(.62, .86, ramp(f, 60, 84) * (1 - ramp(f, 436, 456))); WI_AL.default_value = lerp(W_AL.default_value, .34, iso) if f < 300 or f > 340 else .34
    if f > 340: WI_AL.default_value = lerp(.34, W_AL.default_value, ramp(f, F_PULL[0], F_PULL[1])) 
    _tw = 2 * math.pi * f / NF
    for q in (W_T, WI_T): q.default_value = 3 + 1.3 * math.sin(_tw * 2)
    for k, q in enumerate(S_T): q.default_value = 5 + (1.6 + k) * math.sin(_tw * 2 + k)
    # 裡面的地面
    fl = np.column_stack([FLXY, floor(FLXY[:, 0], FLXY[:, 1], f) if mid and f < F_FLOOD[1] else np.full(len(FLXY), ZB)]); setco(FLOORO, fl); hide(FLOORO, f > F_POUR[1] and f < F_PULL[0])
    sl = np.column_stack([SLXY, seal_top(SLXY[:, 0], f) + .012 * np.sin(SLXY[:, 0] * 3) * np.sin(SLXY[:, 1] * 4)]); setco(SEALO, sl); BOULD.location.y = cp; hide(BOULD, cp < cam.location.y + 6); gk = .62 * ramp(f, F_BACK[0] - 1, F_BACK[0]) * (1 - ramp(f, F_BACK[0] + 1, F_BACK[0] + 7)); GH_K.default_value = gk; hide(GHOST, gk < .01 or f < 400 or cp < cam.location.y + 4)
    if gk > 0: k_ = (cp - .55 - cam.location.y) / (0 - cam.location.y); GHOST.scale = (k_,) * 3; GHOST.location = Vector(cam.location) * (1 - k_)          # 以攝影機為中心縮放：畫面上的位置不變
    hide(SEALO, not (F_POUR[0] < f < F_BACK[0]))
    SIN.location.z = SIN2.location.z = lv; hide(SIN, iso_); hide(SIN2, not iso_ or lv < SEAL + .05)
    # 橋
    op = deck_open(f); DECKL.location.x, DECKR.location.x = -34 * op, 34 * op; hide(DECKL, op > .985); hide(DECKR, op > .985)
    for q in ENDS: q.hide_render = op < .004 or op > .985
    ct = col_top(f); ft = foot_top(f); gone = F_UN[1] - 1 < f
    COL.location.z = FT - .05; COL.scale = (1, 1, max(.01, ct - FT + .05)); hide(COL, gone and f < F_COL[0] + 1); ch = max(.01, ct - FT - (1.52 if f < F_COL[1] + 1 else 0)); CFACE.location.z = FT; CFACE.scale = (1, 1, ch); hide(CFACE, f < F_COL[0] + 1 or ch < .05 or cp < -.02); FOOT.location.z = SEAL + .01; FOOT.scale = (1, 1, max(.01, ft - SEAL - .01)); hide(FOOT, f < F_FOOT[0] + 1); FFACE.location.z = SEAL + .01; FFACE.scale = FOOT.scale; hide(FFACE, f < F_FOOT[0] + 1 or cp < -.02)
    pc = (1 - ss(f, F_UN[0] + 4, F_UN[0] + 11)) if f < 200 else ss(f, 366, 377); PCAP.location.z = CAPB; PCAP.scale = (1, 1, max(.01, float(pc) * (CAPT - CAPB) / 1.5)); hide(PCAP, pc < .02); PFACE.location.z = CAPB; PFACE.scale = (1, 1, max(.01, float(pc) * (CAPT - CAPB))); hide(PFACE, pc < .02 or cp < -.02)
    FORM.location.z = STARTB.location.z = ct; fm = F_COL[0] - 3 < f < F_COL[1] + 1; hide(FORM, not fm); hide(STARTB, not (F_FOOT[0] < f < F_COL[1] + 1)); STARTB.location.z = max(ct, ft)
    CAGE.location.z = 22 * (1 - float(ss(f, F_PUMP[1] - 2, F_FOOT[0] + 2))); hide(CAGE, not (F_PUMP[1] - 2 < f < F_FOOT[1])) 
    # 圍堰
    for k, o in enumerate(SHEETS): dz = sheet_dz(k, f); o.location.z = dz; hide(o, not (F_SHEET[0] - 1 < f < F_PULL[1] + 10) or dz > 23.8)
    for k, o in enumerate(CUTB): o.location.z = SHEETS[14 + k].location.z; hide(o, SHEETS[14 + k].hide_render or not inside)
    for k, o in enumerate(BR): o.location.z = 20 * (1 - float(ss(f, 112 + 5 * k, 124 + 5 * k))) + 24 * float(ss(f, F_PULL[0] - 6 + 3 * k, F_PULL[0] + 8 + 3 * k)); hide(o, not (112 < f < F_PULL[0] + 12) or o.location.z > 19.9)
    sk = ramp(f, 122, 128) * (1 - ramp(f, F_PUMP[0] + 6, F_PUMP[1] - 6)); hide(SILT, sk < .02)
    if sk >= .02: zz_ = EX + .4 + (SIL[:, 1] * 11 + f * .012 * (SIL[:, 3] - .35)) % 11; setco(SILT, balls(np.column_stack([(SIL[:, 0] - .5) * 2 * (W - .5) + .3 * np.sin(f * .05 + SIL[:, 2] * 6), .3 + 3.0 * SIL[:, 2], zz_]), (.010 + .050 * SIL[:, 3] ** 4) * sk * (zz_ < lv - .15)))
    # 樁
    for k, o in enumerate(PILES): dz = pile_dz(k, f) if f < 200 else 0.; o.location.z = dz; hide(o, f < PW[k % 4][0] - 2 or dz > 23.5 or not inside)
    # 吊具：現在吊著誰
    hx_, hz, rig = 0.0, 24.0, None
    kd = min(2, max(0, int((f - F_DIG[0]) // 10))); td = f - F_DIG[0] - 10 * kd; inb = F_DIG[0] <= f < F_DIG[1]; hide(BUCK, not inb)
    if inb:
        zf_ = EX + 1.9 if td > 4 else ZB + 1.0; zz = lerp(6, zf_, float(ss(td, 0, 5))) if td < 5 else lerp(EX + 1.9, 6, float(ss(td, 6.5, 10))); hx_, rig = BITES[kd], BUCK; BUCK.location = (hx_, 1.0, zz); op_ = 1 - float(ss(td, 4.5, 6.5)); SHL[0].rotation_euler.y, SHL[1].rotation_euler.y = .62 * op_, -.62 * op_; hz = zz + 1.35; hide(BMUD, td < 6)
    hide(DROPS, not (inb and td > 6.3))
    if inb and td > 6.3:
        ag = (td - 6.3) / 3.7 * 1.2 * DRP[:, 0]; setco(DROPS, balls(np.column_stack([hx_ + 2.2 * (DRP[:, 1] - .5), 1.45 + 1.6 * (DRP[:, 2] - .5), BUCK.location.z - 1.2 - 7 * ag ** 2 - 1.5 * DRP[:, 3] * ag]), .05 + .10 * DRP[:, 3] ** 2))
    inp = F_PILE[0] <= f < F_PILE[1] + 6; hide(HAM, not inp)
    if inp: xh, zh, kp = ham_at(f); zh += float(ss(f, F_PILE[1], F_PILE[1] + 7)) * 26; HAM.location = (xh, -.10, zh + .06); RAM.location.z = ham_up(kp, f); hx_, hz, rig = xh, zh + 4.5, HAM
    intr = F_PILE[1] + 6 <= f < F_POUR[1] + 12; hide(TREM, not intr)
    if intr:
        zt = max(EX + .12, float(seal_top(np.array([0.]), f)[0]) - .85) + 20 * (1 - float(ss(f, F_PILE[1] + 5, F_POUR[0] + 3))) + 24 * float(ss(f, F_POUR[1] + 1, F_POUR[1] + 12)); TREM.location = (0, .0, zt); q = _fv.copy(); q[:, 2] += f * .55; FLOW.data.attributes["fl"].data.foreach_set("vector", q.astype(np.float32).ravel()); FLOW.data.update(); hx_, hz, rig = 0, zt + 17.3, TREM
    PUMP.location = (PUMPX, .3, SEAL + .05 + 22 * (1 - float(ss(f, F_POUR[1] + 2, F_PUMP[0] - 1))) + 24 * float(ss(f, F_FLOOD[0] - 6, F_FLOOD[0] + 8))); hide(PUMP, not (F_POUR[1] + 2 < f < F_FLOOD[0] + 8)); jk = ramp(f, F_PUMP[0], F_PUMP[0] + 4) * (1 - ramp(f, F_PUMP[1] + 4, F_PUMP[1] + 10)); hide(JET, jk < .05); hide(SPL, jk < .3)
    if jk >= .05:
        fr = float(ss(f, F_PUMP[0], F_PUMP[0] + 5)); setco(JET, tube(JP_[:1] + (JP_ - JP_[:1]) * max(fr, .02), (.16 + .16 * _jt) * jk, 12)[0]); JET.data.attributes["fl"].data.foreach_set("vector", (JFL - [f * .33, 0, 0]).astype(np.float32).ravel()); JET.data.update()
        ph = (SPR[:, 0] + f / 14) % 1; a = SPR[:, 1] * 6.28; v = .4 + 1.1 * SPR[:, 2]; e_ = JP_[-1]; setco(SPL, balls(np.column_stack([e_[0] + v * ph * np.cos(a), e_[1] + v * ph * np.sin(a), .05 + 2.6 * v * ph * (1 - ph)]), (.05 + .07 * SPR[:, 3]) * np.sin(np.pi * ph) * jk))
    bz = SEAL + .02 + 18 * (1 - float(ss(f, F_PUMP[1] - 14, F_PUMP[1] + 2))) + 22 * float(ss(f, F_FLOOD[0] - 14, F_FLOOD[0] + 4)); inm = F_PUMP[1] - 14 < f < F_FLOOD[0] + 4; BASK.location = (BX, .75, bz); hide(BASK, not inm)
    for k, m_ in enumerate(MEN): m_.rotation_euler.z = (2.6, 3.6)[k] + .25 * math.sin(f * .16 + 2 * k)
    if inm: hx_, hz, rig = BX, bz + 2.9, BASK
    # 起重機
    bo = 1 - float(ss(f, 64, 84)) + float(ss(f, 366, 392)); BARGE.location.x = 60 * bo; hide(BARGE, bo > .99); hide(BOOM, bo > .99); hide(CAB, rig is None or not work); hide(HOOK, rig is None or not work)
    base = Vector((BARGE.location.x + 8.7, 14, 3.6)); tip = Vector((hx_ + BARGE.location.x, .4, 25.0)) if rig else Vector((BARGE.location.x, 2, 25)); dv = tip - base; BOOM.location = base; BOOM.rotation_mode = "QUATERNION"; BOOM.rotation_quaternion = dv.to_track_quat("Z", "Y"); BOOM.scale = (1, 1, dv.length / BL)
    if rig: yy = rig.location.y; CAB.location = (hx_, yy, hz + .5); CAB.scale = (1, 1, max(.1, 25 - hz)); HOOK.location = (hx_, yy, hz)
    # 車、魚、石頭
    for e, f0, v in CARS: xx = carx(f, f0, v); e.location = (xx, 2.5, DT - .15); hide(e, abs(xx) > 60 or (F_UN[0] < f < F_DECK[1] - 2))
    for k, (o, x0, z0, d, s_) in enumerate(FISH): sw = math.sin(_tw * (3 + k % 2) + k * 1.9); vx = math.cos(_tw * (3 + k % 2) + k * 1.9); o.location = (x0 + .9 * sw, -.95, z0 + .25 * math.sin(_tw * 5 + k)); o.scale = (s_ * (1 if vx > 0 else -1) * max(.12, min(1, abs(vx) * 3)), s_, s_); o.rotation_euler = (0, 0, .20 * math.sin(f * .55 + k)); hide(o, not inside or f < 86)
    STONES.location.z = 9 * (1 - float(ss(f, F_PULL[1] - 8, F_PULL[1] + 6))); hide(STONES, not (F_PULL[1] - 8 < f < F_BACK[0] + 12))
    hide(CLODS, not (F_PULL[1] - 3 < f and cp > -.3))
    # 重量：光波從橋面走到岩盤，走兩趟；箭頭跟著
    u = (f - 392) / 22.0; on = 392 < f < 436; zp = lerp(DT + 3, PTIP - 1.5, (u % 1)) if on else 999.0
    for v in PULSE: v.outputs[0].default_value = zp
    TIPK.default_value = float(ss(f, 409, 416)) * (.85 + .15 * math.cos((u % 1) * 6.28)) * (1 - ramp(f, 432, 437)) if on else 0.0
    ak = ramp(f, 392, 398) * (1 - ramp(f, 429, 436))
    for k, o in enumerate(ARR):
        x_, za, zb, n_, j = (0, 3.0, FT + .5, 3, k) if k < 3 else (PX[(k - 3) // 3], SEAL - .4, PTIP + 1.4, 3, (k - 3) % 3); w_ = ((f - 390) / 16 + j / n_) % 1; kk = ak * math.sin(math.pi * w_) ** .5 * (1.25 if k < 3 else .62); o.location = (x_, -.85, lerp(za, zb, w_)); o.scale = (max(kk, .001),) * 3; hide(o, kk < .03 or not on)
    INNER.data.energy = P.get("inner_w", 1500) * ramp(f, F_SHEET[1], F_DIG[1]) * (1 - ramp(f, 420, 436)); INNER.location.z = lerp(-3, -5, ramp(f, *F_PUMP))


bpy.app.driver_namespace["goto"] = goto
if CLAY:
    clay = new_mat("clay")
# ---------------- 渲染設定 ----------------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
                  ("shadow_resolution_scale", 1.0), ("use_gtao", True), ("volumetric_end", 400.0), ("volumetric_start", 2.0),
                  ("use_volumetric_shadows", True), ("volumetric_tile_size", P.get("vtile", "8"))):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
if P.get("mblur", P.get("blur", False)):   # scenes.json 用 blur（和其他 20 秒片型一樣）；快門照輸出格率換算成 180°
    r.use_motion_blur = True
    r.motion_blur_shutter = P.get("shutter", 0.5 * 24 / P.get("out_fps", 24))
    try:
        sc.eevee.motion_blur_steps = P.get("mb_steps", 1)
    except Exception as ex:
        print("mb", ex)
r.resolution_x, r.resolution_y = P.get("w", 720), P.get("h", 1280)
r.resolution_percentage = P.get("pct", 100)
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = P.get("look", "AgX - Medium High Contrast")
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", 0.15)
if P.get("bloom", True):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); gl_ = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.6), ("Strength", 0.30), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "frames": NF, "shots": [s[0] for s in SHOTS]}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "pier.blend"))
r.image_settings.file_format = "PNG"
if P.get("anim"):   # 60 格輸出：handler 照小數格算，見 _smooth.py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _smooth
    for i, t in _smooth.out_times(F0, F1, 24, P.get("out_fps", 24)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        sc.frame_set(int(t), subframe=t - int(t))
        goto(t)                 # frame_set 到目前這格時不會觸發 handler（第 1 格會停在建場景時的狀態）
        r.filepath = path
        bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [NF - 20]):
        sc.frame_set(int(fr))
        goto(fr)
        t0 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{int(fr):04d}{'_clay' if CLAY else ''}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")

