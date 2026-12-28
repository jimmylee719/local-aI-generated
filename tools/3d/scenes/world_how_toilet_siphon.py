"""馬桶沒有幫浦，怎麼沖水（2026-12-28，頻道 B「Slicepedia」，20 秒循環格式）。
真實情境：浴室裡的馬桶，手指按下把手。一次一件事：
  1 把手 → 鏈子 → 紅色橡皮塞浮起來 → 水箱的水掉下去
  2 水從馬桶緣的孔和前面的噴口進馬桶 → 水位上升 → 翻過彎管的駝峰
  3 駝峰後面的管子整條裝滿 → 往下掉的水把後面的水一起拉走（虹吸）→ 馬桶被吸空
  4 水位低到管口 → 空氣進去 → 水柱斷掉 → 重新裝水；留在彎管裡的水擋住下水道的臭氣
水位、流量用一個小的物理模擬（水箱孔口出流、駝峰溢流、滿管虹吸，體積守恆）先算好，畫面只是把算好的狀態畫出來。
瓷器、流道全用距離場（SDF）做成一張網格，所以轉角都是圓的；剖面的水是一張平面網格，每個頂點每格算「在水裡多深」。
簡化：沖水口、噴口、管徑放大；補水過程壓縮時間；水流用紋路和氣泡表示。
單位 cm；馬桶前面朝 -X、水箱在 +X、剖面是 y=0、觀眾在 -Y。用法：Blender -b --factory-startup -noaudio -P world_how_toilet_siphon.py -- params.json outdir
"""
import bpy, bmesh, math, json, sys, os, time, random
import numpy as np
import openvdb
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


C_MAIN = bpy.data.collections.new("toilet"); sc.collection.children.link(C_MAIN)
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
CLIP = {"A": [], "B": [], "C": []}     # A＝外殼、鍋蓋、底座；B＝內鍋、飯、加熱盤、感溫磁鐵（晚一點才切）


def clipped(m, group="A", cap=(0.95, 0.17, 0.004), k_emit=0.55, zheat=None):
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



ORANGE = (0.95, 0.17, 0.004)
CLIP["C"] = []


def porcelain(name, col=(0.86, 0.86, 0.84)):
    m = plastic(name, col, 0.09, 0.8); b = nodes_of(m)[3]
    b.inputs["Coat Roughness"].default_value = 0.10
    return m


CHINA = clipped(porcelain("china"), "A", ORANGE, 0.62)
TANKM = clipped(porcelain("china_tank", (0.85, 0.85, 0.83)), "A", ORANGE, 0.62)
SEATM = clipped(plastic("seat", hx("#a8672f"), 0.25, 0.5), "A", hx("#d99a55"), 0.5)
GASK = clipped(plastic("gasket", (0.02, 0.02, 0.022), 0.6), "A", (0.03, 0.03, 0.035), 0.5)
VALVE = clipped(plastic("valve", (0.75, 0.76, 0.74), 0.4), "A", (0.55, 0.57, 0.60), 0.5)
PVC = clipped(plastic("pvc", (0.42, 0.44, 0.46), 0.4), "A", (0.34, 0.37, 0.41), 0.6)
RED = plastic("rubber_red", (0.72, 0.022, 0.018), 0.38, 0.25)
YEL = plastic("float_yellow", (0.92, 0.56, 0.02), 0.35, 0.3)
CHROME = metal("chrome", (0.80, 0.81, 0.83), (0.24, 0.32), 1.0, 0.0, 1.0, 0.03)
CHROMEC = clipped(metal("chromec", (0.80, 0.81, 0.83), (0.24, 0.32), 1.0, 0.0, 1.0, 0.03), "A", (.5, .52, .55), .5)
CAPM = clipped(plastic("boltcap", (0.80, 0.81, 0.80), 0.3, .4), "A", ORANGE, .5)
STEEL = metal("steel", (0.70, 0.71, 0.74), (0.2, 0.32), 1.0, 0.0, 1.0, 0.05)
GREY = plastic("grey", (0.30, 0.32, 0.35), 0.45)
WHITEP = plastic("whitep", (0.80, 0.81, 0.80), 0.4)

# ---------------- 流道的尺寸（剖面、立體網格、水三邊共用） ----------------
ZT_ = (7.6, 8.6, 11.0, 15.0, 20.0, 26.0, 30.0, 33.2, 34.4, 35.4, 40.2, 44.0)      # 內壁：高度 → 中心 x、半長 a、半寬 b
CX_ = (-1.8, -1.9, -2.2, -3.2, -4.9, -6.9, -7.7, -8.0, -8.0, -8.0, -8.0, -8.0)
AI_ = (1.2, 2.6, 4.2, 6.6, 9.8, 14.0, 17.0, 19.0, 18.9, 17.3, 17.2, 17.2)
BI_ = (1.0, 2.4, 3.9, 6.0, 8.8, 12.0, 14.3, 15.9, 15.8, 14.4, 14.3, 14.3)
ZO_ = (-2.0, 0.0, 2.5, 6.0, 12.0, 20.0, 28.0, 34.0, 40.0)                          # 外形
CO_ = (3.0, 3.0, 2.8, 2.2, 0.6, -2.4, -6.2, -7.8, -8.0)
AO_ = (22.5, 22.3, 21.0, 19.4, 18.0, 18.2, 20.2, 22.6, 23.2)
BO_ = (12.4, 12.2, 11.0, 10.2, 10.4, 12.6, 16.2, 19.0, 19.6)


def dense(Z_, cols, sig, st_=.2):
    """折線表 → 平滑的密表（不然外殼會有一圈圈的稜）。"""
    z = np.arange(Z_[0], Z_[-1] + st_ / 2, st_); k = np.arange(-int(4 * sig / st_), int(4 * sig / st_) + 1) * st_; g = np.exp(-.5 * (k / sig) ** 2); g /= g.sum(); n = len(k) // 2; out = []
    for c in cols:
        y = np.interp(z, Z_, c); y = np.r_[2 * y[0] - y[n:0:-1], y, 2 * y[-1] - y[-2:-n - 2:-1]]; out.append(np.convolve(y, g, "valid"))
    return [z] + out


ZT_, CX_, AI_, BI_ = dense(ZT_, (CX_, AI_, BI_), .55)
ZO_, CO_, AO_, BO_ = dense(ZO_, (CO_, AO_, BO_), 2.2)
TR = 2.75
TRAP_C = [(-4.2, 12.6), (-0.4, 10.3), (3.6, 11.6), (7.2, 16.6), (9.9, 22.8), (13.2, 28.0), (17.2, 28.2), (19.6, 23.4), (19.6, 16.0), (18.7, 8.0), (18.6, 0.0), (18.6, -9.0), (18.6, -34.0)]
JET_C = [(-28.9, 37.0), (-28.6, 32.5), (-26.2, 26.0), (-21.3, 17.6), (-15.0, 10.3), (-9.6, 7.9), (-4.6, 9.4)]
JR = 1.15
LIP = 14.6                                                                          # 水位低到這裡，空氣就進彎管


def poly2(c, n):
    p = np.array([[v.x, v.z] for v in catmull([(a, 0, b) for a, b in c], n)]); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return p, s


TP, TS = poly2(TRAP_C, 14)
JP, JS = poly2(JET_C, 12)
SC = float(TS[np.argmax(TP[:, 1])])                                                 # 駝峰頂的弧長
ZWEIR = float(TP[:, 1].max()) - TR
SEND = float(TS[-1])


def proj(px, pz, C, S):
    """點到折線：最近距離、弧長、帶號橫向（行進方向左邊為正）。"""
    best = np.full(px.shape, 1e9, np.float32); bs = np.zeros_like(best); bu = np.zeros_like(best)
    for i in range(len(C) - 1):
        a, d = C[i], C[i + 1] - C[i]; L_ = np.linalg.norm(d); e = d / L_
        rx, rz = px - a[0], pz - a[1]; t = np.clip(rx * e[0] + rz * e[1], 0, L_)
        q = np.hypot(rx - t * e[0], rz - t * e[1]); m = q < best
        best[m] = q[m]; bs[m] = (S[i] + t)[m]; bu[m] = (-rx * e[1] + rz * e[0])[m]
    return best, bs, bu


def oval(x, y, z, Z_, C_, A_, B_):
    c, a, b = (np.interp(z, Z_, q) for q in (C_, A_, B_))
    ux, uy = (x - c) / a, y / b; k = np.sqrt(ux * ux + uy * uy) + 1e-6
    g = np.sqrt((ux / a) ** 2 + (uy / b) ** 2) / k + 1e-6
    return (k - 1) / g                                                              # 一階近似的真距離


def rbox3(x, y, z, lo, hi, r):
    q = [np.abs(v - (l + h) / 2) - (h - l) / 2 + r for v, l, h in zip((x, y, z), lo, hi)]
    return np.sqrt(sum(np.maximum(v, 0) ** 2 for v in q)) + np.minimum(np.maximum(np.maximum(q[0], q[1]), q[2]), 0) - r


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def smax(a, b, k): return -smin(-a, -b, k)


HX, HR = 28.6, 3.15                                                                 # 沖水口
TKI = ((23.2, -17.2, 43.3), (37.8, 17.2, 90.0))                                     # 水箱內部
PLEN = ((13.0, -6.5, 36.0), (32.6, 6.5, 39.6))                                      # 水箱下面的分水道


def f_bowl(x, y, z): return smax(oval(x, y, z, ZT_, CX_, AI_, BI_), 7.9 - z, 1.5)
def f_rim(x, y, z):                                                                 # 馬桶緣裡的水道
    d = oval(x, y, z, (0, 50), (-8, -8), (20.3, 20.3), (16.9, 16.9)); return np.hypot(np.maximum(np.abs(d) - .75, 0), np.maximum(np.abs(z - 37.6) - .85, 0)) - .5
def f_plen(x, y, z): return np.minimum(rbox3(x, y, z, *PLEN, 1.2), np.maximum(np.hypot(x - HX, y) - HR, np.abs(z - 41.0) - 3.2))
def f_holes(x, y, z):
    a = np.arctan2(y / 16.6, (x + 8) / 20.0); n = 26; q = np.abs((a / (2 * math.pi) * n) % 1 - .5) * 2 * math.pi / n * 17
    q = np.abs(((a / (2 * math.pi) * n + .5) % 1) - .5) * 2 * math.pi / n * 17
    d = oval(x, y, z, (0, 50), (-8, -8), (18.9, 18.9), (15.6, 15.6)); return np.maximum(np.hypot(q, d - .35) - .62, np.abs(z - 35.4) - 1.9)


# ---------------- 小物理：水箱 → 馬桶 → 彎管（公分、秒、cm³） ----------------
def simulate():
    zz = np.linspace(8, 40, 641); vol = np.r_[0, np.cumsum(math.pi * np.interp(zz, ZT_, AI_)[:-1] * np.interp(zz, ZT_, BI_)[:-1] * np.diff(zz))]
    ATK = (TKI[1][0] - TKI[0][0]) * (TKI[1][1] - TKI[0][1]); G = 981.0; AP = math.pi * TR ** 2
    LT0, LT, V = 63.5, 63.5, float(np.interp(ZWEIR, zz, vol)); dt = .002; t = 0.0; rows = []; ph = "rest"; pr = 0.0; ev = {}; cd = 17.5; opened = .10; tb = None; out = 0.0; flushed = 0.0
    while t < 40:
        L_ = float(np.interp(V, vol, zz)); o = ss(t, opened, opened + .22) if ph != "refill" and "close" not in ev else 0.0
        if LT < LT0 - 6000 / ATK and "close" not in ev: ev["close"] = t
        qt = cd * o * math.sqrt(2 * G * max(0, LT - 36)) if "close" not in ev else 0.0
        h = max(0, L_ - ZWEIR); qw = 1.7 * 5.0 * (h / 100) ** 1.5 * 1e4 * 100 / 100 if h > 0 else 0.0            # 寬頂堰（寬 5 cm）
        qw = 1.7 * .05 * (h / 100) ** 1.5 * 1e6
        if h > .15 and "spill" not in ev: ev["spill"] = t
        if ph == "rest" and h > .42 * 2 * TR: ph = "prime"; ev["prime"] = t
        if ph == "prime":
            pr = min(1, pr + dt / .30)
            if pr >= 1: ph = "siphon"; ev["siphon"] = t
        if ph == "siphon":
            qw = AP * math.sqrt(2 * G * max(0, L_ + 9.0) / 3.1)                                                     # 滿管：落差＝馬桶水位到管子出口，損失係數 3.1
            if L_ <= LIP: ph = "broken"; ev["break"] = t; flushed = out
        if ph == "prime": qw = lerp(qw, AP * math.sqrt(2 * G * (L_ + 9.0) / 3.1), pr)
        if ph == "broken": qw = 0.0
        fill = 100.0 if LT < LT0 else 0.0                                                                             # 補水 0.1 L/s
        rf = 0.0
        if ph == "broken": rf = 45.0 if L_ < ZWEIR else 0.0
        LT = min(LT0, LT + (-qt + fill) * dt / ATK); V += ((rows[-250][3] if len(rows) > 250 else 0.0) + rf - qw) * dt; out += qw * dt
        rows.append((t, L_, LT, qt, qw, pr, h)); t += dt
        if ph == "broken" and LT >= LT0 and L_ >= ZWEIR - .02 and "full" not in ev: ev["full"] = t
    STATS.update({"flush_litres_from_tank": 6.0, "litres_out_before_break": round(flushed / 1000, 2), "bowl_litres_standing": round(float(np.interp(ZWEIR, zz, vol)) / 1000, 2), "max_level_above_hump_cm": round(max(r_[6] for r_ in rows), 2), "siphon_peak_l_s": round(max(r_[4] for r_ in rows) / 1000, 2), "tank_peak_l_s": round(max(r_[3] for r_ in rows) / 1000, 2), "events_s": {k: round(v, 2) for k, v in ev.items()}})
    return np.array(rows), ev


SIM, EV = simulate()
print("EV", EV, STATS)
# 影格 → 物理時間（慢動作；補水壓縮）
F_CUT, F_UNCUT = (40, 60), (406, 424)
F_SPILL, F_PRIME, F_SIPH, F_BREAK = 132, 164, 194, 280
KT = [(1, 0.02), (14, .20), (26, .31), (72, EV["spill"] * .82), (F_SPILL, EV["spill"]), (F_PRIME, EV["prime"]), (F_SIPH, EV["siphon"]), (F_BREAK, EV["break"]), (308, EV["break"] + .62), (352, EV.get("full", 39) * .97), (404, EV.get("full", 39) * 1.0), (424, 39.5), (NF, 39.9)]
KT = [(a, float(b)) for a, b in KT]; print("KT", KT)
_kx, _ky = [k[0] for k in KT], [k[1] for k in KT]
assert all(b > a for a, b in zip(_ky, _ky[1:])), "時間表要遞增"


def t_of(f): return float(pchip(_kx, _ky, f))
def st(f):
    t = t_of(f); return [float(np.interp(t, SIM[:, 0], SIM[:, k])) for k in range(7)]


# 畫面上的流速（公分／格）累積成紋路位移，內插用
_ff = np.arange(0, NF + 2, .25)
def vis_v(f):
    t, L_, LT, qt, qw, pr, h = st(f)
    tr = 0.0 if f > F_BREAK + 26 else (.10 * ramp(f, F_SPILL, F_PRIME) + .55 * pr * (qw > 0) + .55 * ramp(f, F_SIPH - 6, F_SIPH + 14) * (1 - ramp(f, F_BREAK - 4, F_BREAK + 10)))
    return qt / 3600.0 * .85, tr
_vv = np.array([vis_v(q) for q in _ff]); _dd = np.cumsum(_vv, axis=0) * .25
def flowd(f, k): return float(np.interp(f, _ff, _dd[:, k]))
def vel(f, k): return float(np.interp(f, _ff, _vv[:, k]))


# ---------------- 瓷器：距離場 → 一張網格 ----------------
def sdf_mesh(name, fn, lo, hi, vox, mats):
    ax = [np.arange(l, h + vox, vox, dtype=np.float32) for l, h in zip(lo, hi)]; D = np.empty([len(a) for a in ax], np.float32)
    for i in range(0, len(ax[0]), 24):
        X, Y, Z = np.meshgrid(ax[0][i:i + 24], ax[1], ax[2], indexing="ij"); D[i:i + 24] = fn(X, Y, Z)
    g = openvdb.FloatGrid(3 * vox); g.gridClass = openvdb.GridClass.LEVEL_SET; g.transform = openvdb.createLinearTransform(voxelSize=vox); g.copyFromArray(np.clip(D, -3 * vox, 3 * vox))
    V, Q = g.convertToQuads(isovalue=0.0); V = np.asarray(V, float) + np.array(lo)
    Q = np.asarray(Q)
    n = np.cross(V[Q[:, 2]] - V[Q[:, 0]], V[Q[:, 3]] - V[Q[:, 1]]); c = V[Q].mean(1); e = .3 * vox; nl = np.linalg.norm(n, axis=1)[:, None] + 1e-9; n = n / nl
    k = slice(0, len(c), max(1, len(c) // 3000)); p, q = c[k] + n[k] * e, c[k] - n[k] * e
    if np.mean(fn(*p.T) - fn(*q.T)) < 0: Q = Q[:, ::-1]
    o = mesh_ob(name, V, Q, mats[0]); stat("faces", len(Q)); stat("objects"); return o


def passages(x, y, z):
    near = np.hypot(np.maximum(np.abs(y) - 8, 0), 0) < 1e-6
    tr = np.full(x.shape, 50.0, np.float32); d, s_, u_ = proj(x[near], z[near], TP, TS); tr[near] = np.hypot(d, y[near]) - TR
    je = np.full(x.shape, 50.0, np.float32); d, s_, u_ = proj(x[near], z[near], JP, JS); je[near] = np.hypot(d, y[near]) - JR
    return f_bowl(x, y, z), tr, je, f_rim(x, y, z), f_plen(x, y, z)


def china(x, y, z):
    b, tr, je, ri, pl = passages(x, y, z)
    W = 1.25
    out = oval(x, y, z, ZO_, CO_, AO_, BO_); out = smax(out, z - 40.2, 1.6)
    out = smin(out, tr - W - .1, 3.5)                                                # 側面看得到彎管鼓起來
    out = smin(out, je - W - .05, 2.5)
    out = smax(out, z - 40.2, 1.2)
    out = smin(out, rbox3(x, y, z, (8, -13.5, 33.2), (39.2, 13.5, 41.2), 2.2), 4.0)    # 放水箱的平台
    out = smin(out, rbox3(x, y, z, (6, -8.5, -2), (25.0, 8.5, 34), 3.0), 5.0)
    out = smin(out, rbox3(x, y, z, (21.2, -15.5, 38), (39.2, 15.5, 41.96), 1.2), 1.5)
    pas = np.minimum(np.minimum(np.minimum(b, tr), je), np.minimum(ri, pl))
    hollow = np.maximum(out + W, -(smin(smin(smin(smin(b, tr, 1.5), je, 1.2), ri, 1.2), pl, 1.2) - W))
    solid = smax(out, -hollow, .5)
    solid = smax(solid, -np.minimum(smin(b, tr, 1.2), smin(je, np.minimum(ri, pl), .5)), .35)
    solid = np.maximum(solid, -f_holes(x, y, z))
    return np.maximum(solid, .02 - z)


def tank(x, y, z):
    tp = (z - 42) / 34 * .8
    o = rbox3(x, y / (1 + tp * .03), z, (21.6, -19.0, 42.0), (39.2, 19.0, 75.6), 2.6)
    i = rbox3(x, y, z, *TKI, 2.0)
    s_ = smax(o, -i, .5); s_ = np.maximum(s_, -(np.hypot(x - HX, y) - 4.1)) if True else s_
    return np.maximum(s_, z - 74.6)


VOX = P.get("vox", .32)
CH = sdf_mesh("china", china, (-33, -21.5, -.8), (41.5, 21.5, 43.6), VOX, (CHINA,))
TK = sdf_mesh("tank", tank, (20.5, -23, 41), (40.5, 23, 76), VOX, (TANKM,))


def lidf(x, y, z):
    o = rbox3(x, y, z, (20.4, -20.3, 74.7), (40.2, 20.3, 78.6), 1.4)
    return np.maximum(smin(o, rbox3(x, y, z, (22.4, -18.3, 77), (38.2, 18.3, 79.4), 1.2), .8), -rbox3(x, y, z, (22.9, -17.8, 70), (37.8, 17.8, 76.6), 1.0))


LIDO = sdf_mesh("tank_lid", lidf, (19.5, -23.5, 74), (41, 23.5, 80), VOX, (TANKM,))


# 座圈、緩衝墊、鉸鏈
def ovring(bm, prof, seg=160):
    """prof=[(離 a,b 的外推量, z)]：沿馬桶緣的橢圓環。"""
    rows = [[bm.verts.new((-8 + (17.0 + d) * math.cos(2 * math.pi * k / seg), (14.2 + d) * math.sin(2 * math.pi * k / seg), z)) for k in range(seg)] for d, z in prof]
    for i in range(len(rows)):
        a, b = rows[i], rows[(i + 1) % len(rows)]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))


plain("seat", lambda bm: ovring(bm, [(-1.6, 41.5), (-1.7, 41.9), (-1.2, 42.5), (0.4, 43.1), (2.4, 43.35), (4.6, 43.1), (6.0, 42.5), (6.4, 41.9), (6.1, 41.4), (5.4, 41.15), (-1.0, 41.15)]), (SEATM,), smooth_angle=1.2)
plain("seat_bumpers", lambda bm: [cylZ(bm, 40.15, 41.2, .8, (-8 + 19.4 * math.cos(a), 16.6 * math.sin(a)), 20) for a in (.9, 2.2, -.9, -2.2)], (GASK,), smooth_angle=.5)
plain("hinges", lambda bm: [(cylZ(bm, 41.1, 42.3, 1.5, (15.6, y), 32), lathe(bm, [(0, -2.0), (.95, -2.0), (1.1, -1.8), (1.1, 1.8), (.95, 2.0), (0, 2.0)], 32, "Y", (14.8, y, 42.8))) for y in (-7.5, 7.5)], (CHROMEC,), smooth_angle=.6)
plain("bolt_caps", lambda bm: [lathe(bm, [(0, 0), (1.5, 0), (1.5, .5), (1.2, 1.3), (.6, 1.75), (0, 1.9)], 32, "Z", (15.0, y, 1.7)) for y in (-10.4, 10.4)], (CAPM,), smooth_angle=.9)

# ---------------- 水箱裡的零件 ----------------
def zring(bm, prof, c, seg=72):
    rows = [[bm.verts.new((c[0] + r * math.cos(2 * math.pi * k / seg), c[1] + r * math.sin(2 * math.pi * k / seg), z)) for k in range(seg)] for r, z in prof]
    for i in range(len(rows)):
        a, b = rows[i], rows[(i + 1) % len(rows)]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))


plain("tank_gasket", lambda bm: zring(bm, [(4.0, 41.25), (6.3, 41.25), (6.3, 41.95), (4.0, 41.95)], (HX, 0)), (GASK,), smooth_angle=.5)
plain("valve_seat", lambda bm: zring(bm, [(3.2, 40.2), (4.05, 40.2), (4.05, 43.35), (4.9, 43.35), (4.9, 43.9), (4.3, 44.0), (3.9, 44.55), (3.55, 44.55), (3.2, 44.0)], (HX, 0)), (VALVE,), smooth_angle=.6)
FH = (33.4, 44.7)                                                                   # 橡皮塞的鉸鏈
FLAP = empty("flapper_piv", (FH[0], 0, FH[1]))
plain("flapper", lambda bm: (lathe(bm, [(0, -2.6), (1.0, -2.5), (1.9, -1.9), (2.35, -1.0), (2.45, -.1), (4.0, -.1), (4.25, .05), (4.25, .3), (4.0, .5), (2.7, .65), (2.3, 1.25), (1.3, 1.6), (0, 1.7)], 64, "Z", (HX - FH[0], 0, 0)),
                             *[btube(bm, [(HX - FH[0] + 2.6, s * 1.6, .35), (-1.2, s * 2.1, .35), (0, s * 2.1, .1)], .42, 14) for s in (-1, 1)],
                             lathe(bm, [(0, -2.6), (.5, -2.6), (.5, 2.6), (0, 2.6)], 20, "Y", (0, 0, 0)), btube(bm, [(HX - FH[0] - 1.5, .0, 1.4 + .6 * math.sin(q) - .1) if 0 else (HX - FH[0] - .9 + .62 * math.cos(q), 0, 1.95 + .62 * math.sin(q)) for q in np.linspace(0, 2 * math.pi, 25)], .16, 10)), (RED,), FLAP, .7)
OV = (35.4, 0.0)
plain("overflow", lambda bm: zring(bm, [(1.15, 43.3), (1.5, 43.3), (1.5, 68.5), (1.75, 68.6), (1.75, 69.2), (1.15, 69.2)], (OV[0], 3.4), 40), (WHITEP,), smooth_angle=.6)
plain("flap_mount", lambda bm: (cylZ(bm, 43.3, 46.0, 1.95, (OV[0], 3.4), 40), rbox(bm, 34.0, 2.4, 1.1, .5, .3, 44.1, 45.3, "Z"), rbox(bm, 34.0, -2.4, 1.1, .5, .3, 44.1, 45.3, "Z"), rbox(bm, 35.2, 0, .45, 2.9, .3, 44.1, 45.3, "Z")), (WHITEP,), smooth_angle=.5)
FV = (30.0, 11.5)
plain("fill_valve", lambda bm: (cylZ(bm, 43.2, 70.5, 1.25, FV, 40), cylZ(bm, 43.25, 45.2, 2.3, FV, 6), lathe(bm, [(0, 70.4), (2.5, 70.4), (2.7, 70.7), (2.7, 72.6), (2.3, 73.2), (0, 73.3)], 48, "Z", (*FV, 0)), cylZ(bm, 46.5, 48.0, 1.7, FV, 40)), (GREY,), smooth_angle=.5)
FLOAT = plain("float_cup", lambda bm: zring(bm, [(1.45, -2.4), (3.5, -2.4), (3.8, -2.0), (3.8, 2.0), (3.4, 2.7), (2.0, 2.9), (1.45, 2.6)], (0, 0), 56), (YEL,), smooth_angle=.6)
plain("refill_hose", lambda bm: btube(bm, catmull([(30.4, 9.4, 71.6), (32.0, 8.0, 72.6), (34.2, 5.4, 72.6), (35.3, 3.6, 71.2), (OV[0], 3.4, 68.0)], 12), .42, 14), (plastic("hose", (.05, .05, .055), .4),), smooth_angle=2.)
# 把手：外面的桿往 +Y、裡面的臂往 y=0，同一根軸
PIV = (21.4, 10.2, 69.0)
HND = empty("handle_piv", PIV)
plain("handle", lambda bm: (lathe(bm, [(0, -3.2), (1.0, -3.2), (1.7, -2.9), (1.9, -2.2), (1.7, -1.4), (1.0, -1.2), (1.0, .4), (0, .4)], 40, "X", (0, 0, 0)),
                            loft_bar(bm)), (CHROME,), HND, .9) if 0 else None


def handle_fill(bm):
    lathe(bm, [(0, -3.3), (1.1, -3.3), (1.75, -3.0), (1.95, -2.3), (1.75, -1.5), (1.05, -1.2), (1.05, 2.6), (0, 2.6)], 40, "X", (0, 0, 0))
    n = 26; rows = []
    for i in range(n + 1):
        u = i / n; y = .3 + 8.6 * u; w = lerp(.95, 1.25, u) * (1 if u < .86 else math.sqrt(max(0.02, 1 - ((u - .86) / .14) ** 2))); h = w * .62
        rows.append([bm.verts.new((-2.35 - .55 * math.sin(u * 2.4) + h * math.cos(q), y, -.25 * u * u + w * math.sin(q))) for q in np.linspace(0, 2 * math.pi, 25)[:-1]])
    for a, b in zip(rows, rows[1:]):
        for k in range(24): bm.faces.new((a[k], a[(k + 1) % 24], b[(k + 1) % 24], b[k]))
    bm.faces.new(rows[0]); bm.faces.new(rows[-1])


plain("handle", handle_fill, (CHROME,), HND, .9)
plain("handle_nut", lambda bm: lathe(bm, [(0, 1.85), (1.7, 1.85), (1.7, 2.8), (0, 2.8)], 6, "X", (0, 0, 0)), (STEEL,), HND, .4)
ARMX = HX - .9 - PIV[0]                                                              # 臂端在鏈子正上方
plain("arm", lambda bm: btube(bm, catmull([(2.4, 0, 0), (4.2, -.4, 0), (ARMX, -3.0, .1), (ARMX, -7.5, .2), (ARMX, -10.3, .2)], 8), .42, 14), (STEEL,), HND, 1.5)
plain("handle_plate", lambda bm: lathe(bm, [(0, -.55), (2.5, -.55), (2.7, -.3), (2.7, .3), (0, .3)], 48, "X", (21.4, PIV[1], PIV[2])), (CHROME,), smooth_angle=.6)
NB = 44
_D, _, _F = uvs(7, 10)
CHV, CHF = merge([(_D * .24, _F)] * NB)
CHAIN = mesh_ob("chain", CHV, CHF, STEEL)

# ---------------- 地板剖面、排水管 ----------------
CONC = plastic("concrete", (.17, .16, .15), .9)
CONC = clipped(CONC, "A", (.105, .094, .085), .55)
def slab_fill(bm, z0, z1):
    """中間留方孔的板：只留外表面，接縫處沒有重疊的內部面（不然切面會閃）。"""
    xs, ys = (-150, 14.0, 23.2, 41.6), (-190, -4.6, 4.6, 39); vm = {}; solid = lambda a, b: 0 <= a < 3 and 0 <= b < 3 and (a, b) != (1, 1)
    def v(a, b, z): return vm.setdefault((a, b, z), None) or vm.__setitem__((a, b, z), bm.verts.new((xs[a], ys[b], z))) or vm[(a, b, z)]
    for a in range(3):
        for b in range(3):
            if not solid(a, b): continue
            c = [(a, b), (a + 1, b), (a + 1, b + 1), (a, b + 1)]
            bm.faces.new([v(*q, z1) for q in c]); bm.faces.new([v(*q, z0) for q in c[::-1]])
            for k, (da, db) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
                if not solid(a + da, b + db): p, q = c[k], c[(k + 1) % 4]; bm.faces.new([v(*p, z0), v(*q, z0), v(*q, z1), v(*p, z1)])
plain("slab", lambda bm: slab_fill(bm, -13.0, -.65), (CONC,), coll=C_ENV)
SOIL = clipped(plastic("soil", (.05, .04, .035), .95), "A", (.030, .026, .026), .6)
plain("soil", lambda bm: slab_fill(bm, -90, -13.1), (SOIL,), coll=C_ENV)
plain("drain", lambda bm: zring(bm, [(3.0, -80), (3.75, -80), (3.75, -1.4), (6.0, -1.2), (6.0, -.45), (3.0, -.45)], (18.6, 0), 64), (PVC,), smooth_angle=.6)
plain("wax_ring", lambda bm: zring(bm, [(3.0, -.42), (5.4, -.42), (5.0, .5), (4.2, .6), (3.0, .5)], (18.6, 0), 64), (clipped(plastic("wax", (.65, .42, .10), .5), "A", (.75, .46, .08), .6),), smooth_angle=.6)


def tiles(name, pts, th, axis, mats, gap):
    for v, m in enumerate(mats):
        plain(f"{name}{v}", lambda bm, v=v: [rbox(bm, cu, cv, hu - gap, hv - gap, .22, th[0], th[1], axis, 2) for i, (cu, cv, hu, hv) in enumerate(pts) if (i * 7 + i // 5) % len(mats) == v], (m,), coll=C_ENV, smooth_angle=.5)


FT = [clipped(plastic(f"ftile{i}", c, .28, .25), "A", (.16, .17, .18), .5) for i, c in enumerate((hx("#5b6468"), hx("#525b60"), hx("#646c6e")))]
tiles("ftile", [(-141 + 15 * i + 7.5, -186 + 15 * j + 7.5, 7.5, 7.5) for i in range(12) for j in range(15)], (-.6, .0), "Z", FT, .12)
WT = [plastic(f"wtile{i}", c, .16, .5) for i, c in enumerate((hx("#1f5a5c"), hx("#1a4f53"), hx("#256466"), hx("#1d5558")))]
row = lambda n0, n1, w, off: [(n0 + w * i + (w / 2 if j % 2 else 0), 5.2 * j + 2.6, w / 2, 2.6) for j in range(17) for i in range(int((n1 - n0) / w))]
tiles("wtile", row(-157.5, 60, 15.0, 0), (38.0, 39.0), "Y", WT, .10)
tiles("btile", row(-197.5, 60, 15.0, 0), (41.2, 42.2), "X", WT, .10)
GRT = plastic("grout", hx("#8f9a96"), .9)
plain("grouty", lambda bm: box(bm, (-150, 38.7, -1), (42, 40, 88.5)), (GRT,), coll=C_ENV); plain("groutx", lambda bm: box(bm, (41.8, -190, -1), (43.5, 40, 88.5)), (GRT,), coll=C_ENV)
PLAS = plastic("plaster", hx("#c9b79c"), .85)
plain("plastery", lambda bm: box(bm, (-150, 38.9, 90), (42, 41, 220)), (PLAS,), coll=C_ENV); plain("plasterx", lambda bm: box(bm, (42.0, -190, 90), (44, 41, 220)), (PLAS,), coll=C_ENV)
plain("trim", lambda bm: (rbox(bm, 37.9, 89.3, .9, 1.0, .5, -150, 42, "X"), rbox(bm, 41.6, 89.3, .9, 1.0, .5, -190, 38, "Y")), (plastic("trimw", hx("#e8e0d0"), .3, .4),), coll=C_ENV, smooth_angle=.6)
# 牆上的架子、毛巾、捲筒、植物、水管
WOOD = plastic("oak", hx("#8a5a30"), .4, .2)
plain("shelf", lambda bm: (rbox(bm, -28, 31.0, 26, 6.6, .5, 101, 103.2, "Z"), *[rbox(bm, x, 37, .6, .9, .2, 94, 101, "Z") for x in (-48, -8)]), (WOOD,), coll=C_ENV, smooth_angle=.5)
for i, (x, r_, h_, c_) in enumerate(((-46, 3.6, 13, "#c8733a"), (-37.5, 3.0, 9, "#e9dfcb"), (-14, 4.0, 7, "#31474f"))):
    plain(f"jar{i}", lambda bm, x=x, r_=r_, h_=h_: lathe(bm, [(0, 103.3), (r_ * .9, 103.3), (r_, 104), (r_, 103.3 + h_ * .75), (r_ * .55, 103.3 + h_ * .92), (r_ * .5, 103.3 + h_), (0, 103.3 + h_)], 40, "Z", (x, 31, 0)), (plastic(f"jar{i}", hx(c_), .25, .4),), coll=C_ENV, smooth_angle=.7)
plain("towels", lambda bm: [rbox(bm, 31, 105.2 + 3.6 * k, 5.2, 1.7, 1.6, -31.5, -19, "X", 5) for k in range(3)], (plastic("towel", hx("#d8a94a"), .95),), coll=C_ENV, smooth_angle=1.)
ROLLP = plastic("paperroll", hx("#efece4"), .95)
plain("roll", lambda bm: zringX(bm) if 0 else lathe(bm, [(0, -5), (5.4, -5), (5.6, -4.7), (5.6, 4.7), (5.4, 5), (0, 5)], 56, "X", (-41, 31.3, 58)), (ROLLP,), coll=C_ENV, smooth_angle=.6)
plain("rollsheet", lambda bm: rbox(bm, -41, 25.75, 4.9, .06, .05, 44, 58, "Z", 2), (ROLLP,), coll=C_ENV)
plain("rollbar", lambda bm: (cylX(bm, -47.5, -34.5, .7, (31.3, 58), 24), btube(bm, [(-47, 31.3, 58), (-47, 35, 58), (-47, 38.2, 60)], .6, 14), lathe(bm, [(0, 37.2), (2.2, 37.2), (2.2, 38.1), (0, 38.1)], 32, "Y", (-47, 0, 60))), (CHROME,), coll=C_ENV, smooth_angle=.6)
plain("supply", lambda bm: (btube(bm, catmull([(30, 12.5, 42.2), (30, 14.5, 34), (33, 20, 24), (38, 23, 17.2), (41, 23, 17)], 12), .55, 16), lathe(bm, [(0, 35.8), (1.3, 35.8), (1.5, 36.2), (1.5, 39.4), (0, 39.4)], 6, "X", (0, 23, 17)), lathe(bm, [(0, 40.4), (2.8, 40.4), (3.0, 40.7), (3.0, 41.3), (0, 41.3)], 40, "X", (0, 23, 17)), cylZ(bm, 40.6, 42.1, 1.5, (30, 12.5), 6)), (STEEL,), coll=C_ENV, smooth_angle=.6)
plain("pot", lambda bm: lathe(bm, [(0, 0.05), (7.0, .05), (7.4, .6), (9.4, 15.6), (9.9, 16), (9.9, 17.6), (9.2, 17.8), (8.7, 16.4), (0, 16)], 56, "Z", (-84, 24, 0)), (plastic("terracotta", hx("#b5603a"), .7),), coll=C_ENV, smooth_angle=.6)
def leaves(bm):
    g = random.Random(4)
    for k in range(34):
        a = k * 2.4; lean = .15 + .5 * g.random(); L_ = 26 + 24 * g.random(); w = 2.0 + 1.3 * g.random(); base = Vector((-84 + 2.5 * math.cos(a), 24 + 2.5 * math.sin(a), 16)); sd = Vector((-math.sin(a), math.cos(a), 0)); prev = None
        for i in range(11):
            u = i / 10; p = base + Vector((math.cos(a), math.sin(a), 0)) * (L_ * lean * u ** 1.7) + Vector((0, 0, L_ * (u - .28 * lean * u ** 3))); ww = w * math.sin(math.pi * min(1, .12 + .88 * u)) ** .8 + .02
            p.y = min(p.y, 37.0); r_ = [bm.verts.new(p - sd * ww), bm.verts.new(p + Vector((0, 0, -.35 * ww))), bm.verts.new(p + sd * ww)]
            for q in r_: q.co.y = min(q.co.y, 37.4)
            if prev: bm.faces.new((prev[0], prev[1], r_[1], r_[0])); bm.faces.new((prev[1], prev[2], r_[2], r_[1]))
            prev = r_
plain("plant", leaves, (plastic("leaf", hx("#3f7a35"), .4, .2),), coll=C_ENV, smooth_angle=2.)
def mat_rug(bm):
    rbox(bm, -62, -4, 24, 33, 5, .0, 1.3, "Z", 6)
plain("rug", mat_rug, (clipped(plastic("rug", hx("#c7a064"), .95), "A", hx("#8a6a3a"), .5),), coll=C_ENV, smooth_angle=.6)

# ---------------- 水：剖面是一張平面網格，屬性 w＝在水裡多深 ----------------
gx, gz = np.arange(-31.5, 39.0, P.get("wgrid", .22)), np.arange(-33.0, 68.5, P.get("wgrid", .22)); GX, GZ = np.meshgrid(gx, gz, indexing="ij"); gX, gZ = GX.ravel(), GZ.ravel(); g0 = np.zeros_like(gX)
_dt, _ts, _tu = proj(gX, gZ, TP, TS); _dj, _js, _ju = proj(gX, gZ, JP, JS)
D_B = f_bowl(gX, g0, gZ); D_T = _dt - TR; D_J = _dj - JR; D_R = f_rim(gX, g0, gZ); D_P = f_plen(gX, g0, gZ); D_K = rbox3(gX, g0, gZ, (TKI[0][0], -16.6, 43.4), TKI[1], .8)
D_H = np.maximum(np.hypot(gX - HX, 0) - HR, np.abs(gZ - 42.0) - 2.6)
D_O = f_holes(gX, g0, gZ)
D_BT = smin(D_B, D_T, 1.2) - .03; D_J = D_J - .06; D_P = D_P - .06; D_R = D_R - .06
DCAV = np.min([D_BT, D_O, D_B, D_T, D_J, D_R, D_P, D_K, D_H], 0); keep = DCAV < .45
ni, nj = GX.shape; ii = np.arange(ni - 1)[:, None] * nj + np.arange(nj - 1)[None]; Q_ = np.stack([ii, ii + nj, ii + nj + 1, ii + 1], -1).reshape(-1, 4); Q_ = Q_[keep[Q_].all(1)]
used = np.unique(Q_); rm = np.full(len(gX), -1); rm[used] = np.arange(len(used)); Q_ = rm[Q_]
gX, gZ, D_B, D_T, D_J, D_R, D_P, D_K, D_H, D_O, D_BT, T_s, T_u, J_s, J_u = (np.asarray(q)[used] for q in (gX, gZ, D_B, D_T, D_J, D_R, D_P, D_K, D_H, D_O, D_BT, _ts, _tu, _js, _ju))
YS = .04
IN_T = (D_T < np.minimum(D_B, D_J) - .0) | ((D_T < .4) & (D_B > .3))
FCX = np.interp(gZ, ZT_, CX_)
# 紋路座標：管內＝沿管、橫向；馬桶內＝往管口收的方向
AT_T = np.stack([T_s, T_u * 1.0, 0 * T_s], -1); AT_J = np.stack([J_s + 40, J_u, 0 * J_s], -1); _rx, _rz = gX - 1.5, gZ - 11.5; _rr = np.hypot(_rx, _rz); AT_D = np.stack([90 - _rr, np.arctan2(_rx, _rz + 2) * 9 - .10 * _rr, 0 * gX], -1); AT_D = np.where((gZ > 34.5)[:, None], np.stack([-gZ + 90, gX * .7, 0 * gX], -1), AT_D)
CO_FL = np.where(IN_T[:, None], AT_T, np.where((D_J < D_B)[:, None] & (D_J < .4)[:, None], AT_J, AT_D)).astype(np.float32)
KIND = np.where(IN_T, 1, np.where((D_J < D_B) & (D_J < .4), 0, np.where(gZ > 35, 0, 2)))

WATM = bpy.data.materials.new("water_sheet"); WATM.use_nodes = True
def build_water():
    s = Mt.__new__(Mt); s.m = WATM; s.N, s.L = WATM.node_tree.nodes, WATM.node_tree.links; s.b = next(n for n in s.N if n.type == "BSDF_PRINCIPLED"); s.out = next(n for n in s.N if n.type == "OUTPUT_MATERIAL")
    s.tc = s.N.new("ShaderNodeTexCoord"); w = s.attr("w", "Fac"); fl = s.attr("flow", "Vector"); sp = s.attr("spd", "Fac"); fo = s.attr("foam", "Fac"); topl = s.attr("top", "Fac")
    n1 = s.noise(1.0, 4, (.16, 1.5, 1), "flow"); n2 = s.noise(1.0, 3, (.42, 2.8, 1), "flow")
    streak = s.math("ADD", s.math("MULTIPLY", s.rng(n1, 0, 1, .42, .66, True), .75), s.math("MULTIPLY", s.rng(n2, 0, 1, .5, .72, True), .55)); streak = s.math("MULTIPLY", streak, sp)
    deep, mid, lite = hx("#0474b0"), hx("#16a6de"), hx("#c9efff")
    c = s.mix(s.rng(w, 0, 1, 0, 2.6, True), mid, deep); c = s.mix(s.math("MULTIPLY", streak, .75), c, hx("#7fd0f5"))
    line = s.math("MULTIPLY", s.rng(topl, 1, 0, .06, .34, True), 1.0); c = s.mix(s.math("MULTIPLY", line, .85), c, lite); n3 = s.noise(1.0, 4, (.30, 1.7, 1), "flow"); fo = s.math("MINIMUM", s.math("MULTIPLY", fo, s.rng(n3, .05, .62, .38, .74, True)), 1.0); c = s.mix(fo, c, hx("#eefaff"))
    em = s.N.new("ShaderNodeEmission"); s.L.new(c, em.inputs[0]); em.inputs[1].default_value = .92
    al = s.math("ADD", s.math("ADD", .86, s.math("MULTIPLY", line, .25)), s.math("ADD", s.math("MULTIPLY", streak, .16), s.math("MULTIPLY", fo, .25))); al = s.math("MINIMUM", al, .97)
    vis = s.value(1.0); al = s.math("MULTIPLY", s.math("MULTIPLY", al, s.rng(w, 0, 1, -.03, .05)), vis)
    tr = s.N.new("ShaderNodeBsdfTransparent"); mx = s.N.new("ShaderNodeMixShader"); s.L.new(al, mx.inputs[0]); s.L.new(tr.outputs[0], mx.inputs[1]); s.L.new(em.outputs[0], mx.inputs[2]); s.L.new(mx.outputs[0], s.out.inputs["Surface"])
    WATM.surface_render_method = "BLENDED"; return vis
W_VIS = build_water()
nv = len(gX)
WS = mesh_ob("water_sheet", np.stack([gX, np.full(nv, YS), gZ], -1), Q_, WATM, attrs={"w": ("FLOAT", np.zeros(nv)), "top": ("FLOAT", np.ones(nv)), "spd": ("FLOAT", np.zeros(nv)), "foam": ("FLOAT", np.zeros(nv)), "flow": ("FLOAT_VECTOR", CO_FL)}); WS.visible_shadow = False
def setat(n, a, k="value"): WS.data.attributes[n].data.foreach_set(k, np.asarray(a, np.float32).ravel())


_ALL0 = None
def at_plane(vy):
    """剖面掃過去的途中：流道在 y=vy 那一刀的輪廓（不然水會超出瓷器，或像一片紙懸空）。"""
    global _ALL0, D_B, D_T, D_J, D_R, D_P, D_H, D_O, D_BT
    if _ALL0 is None: _ALL0 = (D_B, D_T, D_J, D_R, D_P, D_H, D_O, D_BT)
    D_B, D_T, D_J, D_R, D_P, D_H, D_O, D_BT = _ALL0
    if vy > -.02: return
    y = np.full(nv, max(vy, -19.0)); D_B = f_bowl(gX, y, gZ); D_T = np.hypot(D_T + TR, y) - TR; D_J = np.hypot(D_J + .06 + JR, y) - JR - .06; D_R = f_rim(gX, y, gZ) - .06; D_P = f_plen(gX, y, gZ) - .06
    D_H = np.maximum(np.hypot(gX - HX, y) - HR, np.abs(gZ - 42.0) - 2.6); D_O = f_holes(gX, y, gZ); D_BT = smin(D_B, D_T, 1.2) - .03


def water_state(f):
    """這一格每個點的水深 w、離自由水面多遠 top。"""
    t, L_, LT, qt, qw, pr, h = st(f); q = qt / 3600.0
    wav = .10 * math.sin(f * .31) * np.sin(gX * .55 + f * .22) * min(1, q + .15 * (qw > 0)) + .05 * np.sin(gX * 1.3 - f * .4) * min(1, q)
    # 彎管
    if f < F_BREAK:
        front = SC + (SEND - SC) * ss(f, F_SPILL + 2, F_SPILL + 24) ** 1.2 * 1.02
        film = np.clip(h * .62, 0, 2 * TR) * (T_s < front) * (f >= F_SPILL) * (1 - .45 * ss(T_s, SC, SC + 14))
        fillh = lerp(film, 2 * TR + .4, ss(ramp(f, F_PRIME - 6, F_SIPH) * 1.7 - (T_s - SC) / (SEND - SC) * .7, 0, 1)) if f > F_PRIME - 6 else film
        rip = .16 * np.sin(T_s * 1.1 - flowd(f, 1) * 1.5) * (fillh > .02) * (fillh < 2 * TR)
        fr = fillh + rip - (T_u + TR)
        pull = ramp(f, F_SIPH - 4, F_SIPH)
        fr = np.where(T_s < SC, np.maximum(np.maximum(L_ + wav - gZ, lerp(-5, 9, ramp(f, F_PRIME, F_SIPH)) - (T_u + TR) * 0), np.where(T_s > SC - 6, fr, -9)), fr)
    else:
        u = f - F_BREAK; tail = lerp(SC - 7, SEND + 4, ss(u, 3, 25) ** 1.2); back = lerp(ZWEIR + 6.4, L_, ss(u, 0, 22))
        rt = (T_s - tail) - (T_u + TR) * 2.4 * np.exp(-u / 9) * ss(u, 0, 8) + .8 * np.sin(T_u * 2 + f * .7) * np.exp(-u / 12); lf = back + .5 * np.exp(-u / 9) * np.sin(T_u * 1.5 + f * .8) - gZ
        fr = np.where(T_s < SC, np.minimum(lf, lerp(9.0, rt, ss(T_s, SC - 7, SC))), np.minimum(rt, lf + (T_s - SC) * 1.6))
    wT = np.where(D_T < 1.2, np.minimum(np.minimum(-D_BT, -D_T + 1.0 * ss(D_B, -.3, .6)), fr), -9)
    # 馬桶（管壁附近有沖下來的水膜）
    ho = lambda: 0
    swl = (.22 * np.abs(gX - FCX) - 1.2) * .5 * ramp(f, 14, 60) * q                                 # 旋轉的水中間凹
    bl = L_ + wav + np.clip(swl, -.6, .9) - gZ
    film = (.42 + .12 * np.sin(gZ * 1.2 + flowd(f, 0) * 1.6)) * min(1, q * 1.4) - (-D_B); film = np.where(gZ < 34.8, film, -9)
    wB = np.where(D_B < 1.0, np.minimum(-D_BT, np.maximum(bl, film)), -9)
    # 噴口水道、馬桶緣、分水道：打開後依序灌滿，關掉後流光
    on = ramp(f, 13, 56); off = 0.0 if "close" not in EV else float(ss(t, EV["close"], EV["close"] + .5)); lv = lerp(34.5, 41.6, on * (1 - off))
    wP = np.minimum(-D_P, np.where(gX > HX - HR, lv + .2, lv - .4 * (HX - gX) / 15) + wav - gZ); wR = np.minimum(-D_R, lv - .3 - gZ)
    jf = JS[-1] * ss(f, 34, 62); jt = JS[-1] * off * 1.1; wJ = np.minimum(-D_J, np.maximum(L_ - gZ, np.minimum(jf - J_s, J_s - jt)))
    # 水箱與沖水口
    dip = .9 * q * np.exp(-((gX - HX) / 3.0) ** 2) if LT < 58 else 0
    tk = LT + .5 * wav - dip - gZ; shut = flap_open(f) < .04
    wK = np.minimum(-D_K, tk); wH = np.minimum(-D_H, np.where(shut, 0, 1) * 9 - (gZ < 36) * 9 - (0 if not shut else 9))
    wO = np.minimum(-D_O, lv - 36.6 - .0 * gZ); w = np.max([wO, wT, wB, wP, wR, wJ, wK, wH], 0)
    top = np.where(gZ > 43.4, np.abs(tk), np.where(IN_T, np.abs(fr) + (np.abs(fr) > 1.2), np.where(KIND == 2, np.where(film > bl, 1, np.abs(bl)), 1.0)))
    return w, top, L_, LT, q


# ---------------- 自由水面（剖面後面那一半看得到的面） ----------------
SURF = Mt("surf", hx("#2f93cf"), .30, fog=False); SURF.b.inputs["Specular IOR Level"].default_value = .25; SURF.b.inputs["Alpha"].default_value = .80; SURF.b.inputs["Emission Color"].default_value = (*hx("#2a8fd0"), 1); SURF.b.inputs["Emission Strength"].default_value = .28; SURF.b.inputs["IOR"].default_value = 1.33
SURF.m.surface_render_method = "BLENDED"
_n = SURF.N.new("ShaderNodeTexNoise"); _n.inputs["Scale"].default_value = 1.0; _n.inputs["Detail"].default_value = 4
SURF.L.new(SURF.attr("sw", "Vector"), _n.inputs["Vector"]); SURF.L.new(SURF.rng(_n.outputs["Fac"], 0, 1, .56, .72, True), (_mx := SURF.N.new("ShaderNodeMath")).inputs[0]); _mx.operation = "MULTIPLY"; FOAMK = SURF.value(0); SURF.L.new(FOAMK, _mx.inputs[1])
SURF.base(SURF.mix(_mx.outputs[0], hx("#2f93cf"), hx("#e8f8ff"))); SURF.bump(_n.outputs["Fac"], .25, .3)
nr_, na_ = 40, 144; RR, AA = np.meshgrid(np.linspace(.004, 1, nr_), np.arange(na_) / na_ * 2 * math.pi, indexing="ij")
_i = np.arange(nr_ - 1)[:, None] * na_; _j = np.arange(na_)[None]; SF = np.stack([_i + _j, _i + na_ + _j, _i + na_ + (_j + 1) % na_, _i + (_j + 1) % na_], -1).reshape(-1, 4)
BSURF = mesh_ob("bowl_surface", np.zeros((nr_ * na_, 3)), SF, SURF, attrs={"sw": ("FLOAT_VECTOR", np.zeros((nr_ * na_, 3)))}); BSURF.visible_shadow = False
_tx, _ty = np.meshgrid(np.linspace(23.4, 37.6, 40), np.linspace(-16.9, 16.9, 60), indexing="ij"); _k = np.arange(39)[:, None] * 60 + np.arange(59)[None]
TSURF = mesh_ob("water_top_tank", np.stack([_tx.ravel(), _ty.ravel(), 0 * _tx.ravel()], -1), np.stack([_k, _k + 60, _k + 61, _k + 1], -1).reshape(-1, 4), SURF, attrs={"sw": ("FLOAT_VECTOR", np.zeros((2400, 3)))}); TSURF.visible_shadow = False

# 沖水時沿內壁流下來、帶旋轉的水膜
FILM = Mt("film", hx("#8fd4f2"), .05, fog=False); FILM.b.inputs["Emission Color"].default_value = (*hx("#5fb8e6"), 1); FILM.b.inputs["Emission Strength"].default_value = .35
_f1 = FILM.noise(1.0, 4, (1.6, .16, 1), "fl"); FA = FILM.value(0.0); FILM.L.new(FILM.math("MULTIPLY", FILM.math("ADD", .25, FILM.math("MULTIPLY", FILM.rng(_f1, 0, 1, .40, .66, True), .72)), FA), FILM.b.inputs["Alpha"]); FILM.m.surface_render_method = "BLENDED"
FNZ, FNA = 46, 160; _fz, _fa = np.meshgrid(np.linspace(0, 1, FNZ), np.arange(FNA + 1) / FNA * 2 * math.pi, indexing="ij"); _fi = np.arange(FNZ - 1)[:, None] * (FNA + 1) + np.arange(FNA)[None]
FILMO = mesh_ob("rim_film", np.zeros((_fz.size, 3)), np.stack([_fi, _fi + FNA + 1, _fi + FNA + 2, _fi + 1], -1).reshape(-1, 4), FILM, attrs={"fl": ("FLOAT_VECTOR", np.zeros((_fz.size, 3)))}); FILMO.visible_shadow = False

# 氣泡：沿管流動；斷掉時往上竄
BUBM = Mt("bub", hx("#e4f7ff"), .15, fog=False, emit=.55); BUBM.L.new(BUBM.rng(BUBM.facing(), .16, .95, .25, .85, True), BUBM.b.inputs["Alpha"]); BUBM.m.surface_render_method = "BLENDED"
D7, _, F7 = uvs(9, 12); rg = np.random.default_rng(5); NBU = 230
BS0, BU0, BR0 = rg.uniform(0, 1, NBU), rg.uniform(-.82, .82, NBU), .09 + .42 * rg.uniform(0, 1, NBU) ** 2.6; BK = rg.uniform(.8, 1.15, NBU)
BV, BF = merge([(D7, F7)] * NBU); BUB = mesh_ob("bubbles", BV * 0, BF, BUBM); BUB.visible_shadow = False
def path_at(s, u):
    x, z = np.interp(s, TS, TP[:, 0]), np.interp(s, TS, TP[:, 1]); e = .3; tx, tz = np.interp(s + e, TS, TP[:, 0]) - np.interp(s - e, TS, TP[:, 0]), np.interp(s + e, TS, TP[:, 1]) - np.interp(s - e, TS, TP[:, 1]); l_ = np.hypot(tx, tz) + 1e-6
    return x - tz / l_ * u, z + tx / l_ * u, tx / l_, tz / l_


# 衛生紙團：看得見「被拉走」
PAPM = Mt("paper", hx("#f7f1e6"), .95, fog=False); PAPM.bump(PAPM.noise(1.8, 5), .8, .3); PAPM.b.inputs["Emission Color"].default_value = (*hx("#f7f1e6"), 1); PAPM.b.inputs["Emission Strength"].default_value = .18
def paper(r, seed):
    D, _, F = uvs(40, 56); g = np.random.default_rng(seed); q = np.zeros(len(D))
    for k in range(26): n = g.normal(size=3); n /= np.linalg.norm(n); q += np.abs(((D @ n) * g.uniform(.5, 1.7) + g.uniform(0, 9)) % 1 - .5) * g.uniform(.08, .3)
    return D * (r * (.78 + .34 * (q - q.min()) / (np.ptp(q) + 1e-6)))[:, None] * [1.15, .95, .85], F
PAPS = []
for k, (r_, de, a0, ro) in enumerate(((1.75, 0, 2.6, .55), (1.15, 9, 4.6, .62), (1.0, 17, .8, .50))):
    o = mesh_ob(f"paper{k}", *paper(r_, 20 + k), PAPM); o.rotation_mode = "XYZ"; PAPS.append((o, de, a0, ro, r_))

# 流向箭頭（只在「拉」的那一幕亮）
ARM_ = glow("arrow", hx("#ffb21f"), 2.6)
def chev(bm):
    prism(bm, [(-1.55, .8), (0, -.85), (1.55, .8), (1.55, 1.9), (0, .25), (-1.55, 1.9)], -.2, .2, "Y")
ARR = [plain(f"arrow{k}", chev, (ARM_,), smooth_angle=.4) for k in range(5)]
for o in ARR: o.visible_shadow = False
# 下水道的臭氣：管子裡的綠色煙，被彎管的水擋住（平面網格，只畫在管內、水面以上）
GASM = Mt("gas", hx("#8fc531"), fog=False); _w1 = GASM.noise(1.0, 3, (.26, .50, 1), "flow"); GASM.N[_w1.node.name].inputs["Distortion"].default_value = 1.6; _w2 = GASM.noise(1.0, 3, (.12, .35, 1), "flow")
_ga = GASM.math("MULTIPLY", GASM.math("MULTIPLY", GASM.rng(_w1, .34, 1, .34, .66, True), GASM.rng(_w2, .55, 1, .35, .6, True)), GASM.attr("g", "Fac")); _ge = GASM.N.new("ShaderNodeEmission"); GASM.L.new(GASM.mix(GASM.rng(_w1, 0, 1, .4, .7), hx("#5f8f1c"), hx("#c3ec5a")), _ge.inputs[0]); _ge.inputs[1].default_value = .85
_gt = GASM.N.new("ShaderNodeBsdfTransparent"); _gm = GASM.N.new("ShaderNodeMixShader"); GASM.L.new(GASM.math("MULTIPLY", _ga, .92), _gm.inputs[0]); GASM.L.new(_gt.outputs[0], _gm.inputs[1]); GASM.L.new(_ge.outputs[0], _gm.inputs[2]); GASM.L.new(_gm.outputs[0], GASM.out.inputs[0]); GASM.m.surface_render_method = "BLENDED"
_gk = (D_T < .4) & (T_s > SC - 9); _gq = Q_[_gk[Q_].all(1)]; _gu = np.unique(_gq); _grm = np.full(nv, -1); _grm[_gu] = np.arange(len(_gu)); G_S, G_U, G_Z, G_D = T_s[_gu], T_u[_gu], gZ[_gu], D_T[_gu]
GASO = mesh_ob("sewer_gas", np.stack([gX[_gu], np.full(len(_gu), YS - .02), gZ[_gu]], -1), _grm[_gq], GASM, attrs={"g": ("FLOAT", np.zeros(len(_gu))), "flow": ("FLOAT_VECTOR", np.zeros((len(_gu), 3)))}); GASO.visible_shadow = False


def set_gas(f, L_):
    k = ramp(f, 336, 344) * (1 - ramp(f, 394, 404)); GASO.hide_render = bool(k < .01)
    if k < .01: return
    head = lerp(SEND, SC - 12, ss(f, 336, 366) ** .8) + .9 * np.sin(G_U * 1.6 + f * .23)                     # 煙往上爬到水面就停住
    g = k * ss(G_S - head, 0, 5.5) * ss(-G_D, .05, 1.3) * np.where(G_S < SC + 1, ss(G_Z - L_, .05, .9), 1.0)
    GASO.data.attributes["g"].data.foreach_set("value", g.astype(np.float32)); mv = (f - 336) * .42; near = 1 - ss(G_S, SC - 2, SC + 12)      # 越靠近水面越只在原地打轉
    GASO.data.attributes["flow"].data.foreach_set("vector", np.stack([G_S + mv * (1 - .75 * near), G_U + 1.3 * near * np.sin(f * .10 + G_S * .5), 0 * G_S + f * .018], -1).astype(np.float32).ravel()); GASO.data.update()


# ---------------- 手指 ----------------
C_M = C_MAIN
def finger():
    nz, na = 260, 128; z = np.linspace(0, 1, nz) ** 1.25 * 16; ph = np.arange(na) / na * 2 * math.pi; tab = lambda xs, ys: np.array([pchip(xs, ys, q) for q in z])
    cap = np.sqrt(np.clip(1 - np.clip(1 - z / .95, 0, 1) ** 2.3, 0, 1)); W = tab([0, 1, 2, 2.7, 3.6, 4.9, 6, 8, 10.5], [.80, .83, .80, .83, .80, .93, .88, .95, 1.05]) * cap
    fr = tab([0, 1.1, 1.9, 2.62, 3.7, 4.95, 6.3, 8, 10.5], [.74, .82, .76, .64, .80, .70, .88, .92, 1.0]) * cap; bk = tab([0, .9, 1.6, 2.6, 3.6, 4.9, 6, 8, 10.5], [.50, .55, .60, .69, .62, .80, .74, .80, .9]) * np.sqrt(np.clip(1 - np.clip(1 - z / .7, 0, 1) ** 2.6, 0, 1))
    cs, sn = np.cos(ph), np.sin(ph); X = W[:, None] * np.sign(cs) * np.abs(cs) ** .93; Y = np.where(sn < 0, fr[:, None] * -np.abs(sn) ** .93, bk[:, None] * np.abs(sn) ** .93); Zc = np.repeat(z[:, None], na, 1)
    pad = np.clip(-sn, 0, 1)[None]; bck = np.clip(sn, 0, 1)[None]; dn = np.zeros((nz, na))
    for c, a, w in ((2.55, .075, .055), (2.75, .035, .04), (4.85, .085, .06), (5.08, .05, .045)): dn -= a * pad**.6 * np.exp(-((Zc + .06 * np.cos(ph * 2)[None] - c) / w) ** 2)
    for c, a, w in ((2.35, .02, .035), (2.5, .03, .035), (2.66, .032, .035), (2.82, .022, .035), (4.5, .03, .05), (4.72, .045, .05), (4.95, .05, .05), (5.2, .035, .05)): dn -= a * bck**1.5 * np.exp(-((Zc + .05 * np.sin(ph * 7 + c * 9)[None] + .25 * (cs**2)[None] * (1 if c > 2.6 and c < 4 or c > 4.9 else -1) - c) / w) ** 2)
    nx, nz_ = X / .60, (Zc - .84) / .74; sd = (np.abs(nx) ** 3.2 + np.abs(nz_) ** 3.2) ** (1 / 3.2) - 1; on = (sn > 0)[None]; dn += on * (.045 * np.exp(-((sd - .13) / .10) ** 2) * (Zc > .5) - .05 * ss(-sd, -.06, .05))
    nrm = np.stack([X, Y, 0 * X], -1); nrm /= np.linalg.norm(nrm, axis=-1)[..., None] + 1e-9; V = np.stack([X, Y, Zc], -1) + nrm * dn[..., None]
    rest = V.copy(); i = np.arange(nz - 1)[:, None]; j = np.arange(na)[None]; j2 = (j + 1) % na; F = np.stack([i * na + j, i * na + j2, (i + 1) * na + j2, (i + 1) * na + j], -1).reshape(-1, 4)
    def bend(Q):                           # 遠位、近位指節各彎一點：上半截往指腹那側彎
        Q = Q.reshape(-1, 3).copy(); s = np.linspace(0, 17, 500); a = math.radians(12) * ss(s, 2.1, 3.2) + math.radians(20) * ss(s, 4.2, 5.8); cy, cz = np.r_[0, np.cumsum(-np.sin(a[:-1]) * np.diff(s))], np.r_[0, np.cumsum(np.cos(a[:-1]) * np.diff(s))]; q = np.interp(Q[:, 2], s, a); y0 = Q[:, 1]
        Q[:, 1], Q[:, 2] = np.interp(Q[:, 2], s, cy) + y0 * np.cos(q), np.interp(Q[:, 2], s, cz) + y0 * np.sin(q); return Q
    return rest, bend, F, W, bk, z


rest, bend, FF, FW, FBK, FZ = finger(); R3 = rest.reshape(-1, 3)
PU = R3[np.argmin(np.abs(R3[:, 0]) * 2 + np.abs(R3[:, 2] - .58) - (R3[:, 1] < 0) * 5)]                    # 刺到的點（指腹下半）
dP = np.linalg.norm(R3 - PU, axis=1)
mS = Mt("fskin", hx("#d99a78"), .42, .35, .12, fog=False)
rst = mS.attr("rest", "Vector"); sp = mS.N.new("ShaderNodeSeparateXYZ"); mS.L.new(rst, sp.inputs[0]); n1, n2 = mS.noise(1.1, 5, attr="rest"), mS.noise(7, 4, attr="rest"); c = mS.mix(mS.rng(n1, 0, 1), hx("#c98465"), hx("#e3ab8a")); c = mS.mix(mS.rng(n2, 0, .35, .5, .75), c, hx("#c4715a"))
tipr = mS.rng(sp.outputs["Z"], .55, 0, .3, 2.0); c = mS.mix(tipr, c, hx("#d57c68")); vd = mS.N.new("ShaderNodeVectorMath"); vd.operation = "DISTANCE"; mS.L.new(rst, vd.inputs[0]); vd.inputs[1].default_value = PU; dist = vd.outputs["Value"]; RED = mS.value(0); HOLE = mS.value(0)
c = mS.mix(mS.math("MULTIPLY", mS.rng(dist, .78, 0, .10, .92, True), RED), c, hx("#c92a3a")); c = mS.mix(mS.math("MULTIPLY", mS.rng(dist, 1, 0, .015, .085, True), HOLE), c, hx("#7a0a14")); mS.base(c)
def ridges(mt_):                           # 指紋：繞著指腹中心的同心弧，往上變成橫紋；只有指腹有
    w = mt_.N.new("ShaderNodeCombineXYZ"); a = mt_.math("MULTIPLY", sp.outputs["X"], 1.0); mt_.L.new(a, w.inputs[0]); mt_.L.new(mt_.math("MULTIPLY", mt_.math("SUBTRACT", sp.outputs["Z"], 1.15), .72), w.inputs[1]); ln = mt_.N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; mt_.L.new(w.outputs[0], ln.inputs[0])
    ph_ = mt_.math("ADD", mt_.math("MULTIPLY", ln.outputs["Value"], 105.0), mt_.math("MULTIPLY", mt_.noise(1.6, 2, attr="rest"), 26.0)); return mt_.math("MULTIPLY", mt_.math("SINE", ph_), mt_.rng(sp.outputs["Y"], 1, 0, -.62, -.30))
mS.L.new(mS.math('SUBTRACT', .42, mS.math('MULTIPLY', mS.rng(dist, .10, 0, .2, .6), RED)), mS.b.inputs['Roughness']); mS.bump(mS.math("ADD", mS.math('MULTIPLY', ridges(mS), mS.math('SUBTRACT', 1.0, mS.math('MULTIPLY', mS.rng(dist, .8, 0, .25, .75), RED))), mS.math("MULTIPLY", mS.noise(26, 3, attr="rest"), 1.4)), .33, .012)
FIN = mesh_ob("finger", bend(R3), FF, mS, C_MAIN, attrs={"rest": ("FLOAT_VECTOR", R3)})
FIN.shape_key_add(name="b"); nr = R3 * [1, 1, 0] + [0, 0, -.5]; nr /= np.linalg.norm(nr, axis=1)[:, None]
for nm, dv in (("swell", nr * (.33 * np.exp(-(dP / .43) ** 2.6))[:, None]), ("dent", -nr * (.17 * np.exp(-(dP / .26) ** 2))[:, None])): k = FIN.shape_key_add(name=nm, from_mix=False); k.data.foreach_set("co", bend(R3 + dv).astype(np.float32).ravel())
KEYS = FIN.data.shape_keys.key_blocks


def nail():
    nu, nv = 40, 60; u, v = np.linspace(-1, 1, nu), np.linspace(0, 1, nv); U, VV = np.meshgrid(u, v, indexing="ij"); z = .15 + 1.38 * VV; hw = .59 * (1 - np.abs(2 * VV - 1) ** 5 * .35); z = np.where(VV < .5, z + .16 * U**2 * (1 - 2 * VV), z - .10 * U**2 * (2 * VV - 1)); x = hw * U
    W = np.interp(z, FZ, FW) + .03; b = np.interp(np.maximum(z, .5), FZ, FBK); y = b * np.clip(1 - np.abs(x / W) ** 2.1, 0, 1) ** .465 + .012 - .05 * ss(VV, .9, 1) - .02 * np.abs(U) ** 6; V = np.stack([x, y, z], -1); i = np.arange(nu - 1)[:, None]; j = np.arange(nv - 1)[None]; F = np.stack([i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1], -1).reshape(-1, 4)
    m = Mt("nail", hx("#e8b5a0"), .2, .15, .5, fog=False); s_ = m.N.new("ShaderNodeSeparateXYZ"); m.L.new(m.attr("uvn", "Vector"), s_.inputs[0]); c = m.mix(m.rng(s_.outputs["Y"], 1, 0, .07, .12), hx("#e2a08c"), hx("#f2e4d2")); c = m.mix(m.rng(s_.outputs["Y"], 0, .45, .80, .88), c, hx("#f3d3c6")); m.base(c); m.bump(m.noise(14, 2, (6, 1, .3), "uvn"), .12, .01)
    o = mesh_ob("nail", bend(V), F, m, C_MAIN, attrs={"uvn": ("FLOAT_VECTOR", np.stack([U, VV, 0 * U], -1))}); md = o.modifiers.new("t", "SOLIDIFY"); md.thickness = .035; md.offset = -1; o.parent = FIN; return o
nail()
_puB = Vector(bend(PU[None] * 1.0)[0])
def basis(padw, up):                        # 手指局部：+Z＝往手掌、-Y＝指腹方向
    z = Vector(up).normalized(); y = -Vector(padw); y = (y - z * y.dot(z)).normalized(); x = y.cross(z); return Matrix((x, y, z)).transposed().to_quaternion()
Q_PRESS = basis((.10, -.30, -.95), (-.22, .90, .30))
_puB = Vector(bend(PU[None] * 1.0)[0]); FIN.rotation_mode = "QUATERNION"; FIN.rotation_quaternion = Q_PRESS; FIN.scale = (1.6,) * 3


# ---------------- 動作量 ----------------
def handle_a(f):
    """把手壓下的角度（度）。第 469 格＝第 1 格。"""
    return pchip([-6, 1, 12, 17, 27, 38, 46, 455, NF + 1], [0, 1.0, 21.5, 23, 23, 3, 0, 0, 1.0], f)
def flap_open(f):
    """橡皮塞打開（0–1）：先被鏈子拉，之後自己浮著；水箱水位降到它就蓋回去。"""
    a = handle_a(f) / 23; fc = F_CLOSE; up = ramp(f, 3, 15); fl = 1 - ss(f, fc - 14, fc)
    return float(max(up * (.62 + .38 * ramp(f, 12, 44)) * fl, 0.0)) * (1.0 if f < 420 else 0.0) + 0.0 * a
_fg = np.arange(1, NF, .5); _tg = np.array([t_of(q) for q in _fg]); F_CLOSE = float(np.interp(EV["close"], _tg, _fg)); print("F_CLOSE", F_CLOSE); STATS["flapper_close_frame"] = round(F_CLOSE, 1)

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs["Color"].default_value = (.62, .70, .80, 1); bg.inputs["Strength"].default_value = P.get("world_k", .20)
def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col; ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc; ld.specular_factor = {'inner': .05, 'top': .12, 'rimlight': .3, 'fill': .25}.get(name, 1.0)
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); ld.use_shadow_jitter = True; stat("lights"); return ob
WIN = area("window", (-120, -95, 150), (0, 0, 35), 70, P.get("win_w", 4.0e5), (1.0, .90, .76))
area("fill", (70, -170, 70), (0, 0, 35), 100, P.get("fill_w", .6e5), (.80, .89, 1.0))
area("top", (-10, -10, 190), (0, 0, 30), 60, P.get("top_w", 1.3e5), (1.0, .93, .84))
area("rimlight", (-70, 32, 150), (0, 0, 40), 30, P.get("rim_w", 3.2e5), (.72, .86, 1.0))
INNER = area("inner", (-10, -95, 25), (6, 0, 22), 40, 1.0, (.9, .96, 1.0))

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); cam.data.clip_end = 2000; cam.data.lens = 50
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt); cam.data.dof.use_dof = P.get("dof", True); cam.data.dof.focus_object = tgt; sc.camera = cam
# （格, 目標 x,y,z, 看得到的高度, 方位角（0＝正前方 -X、90＝側面 -Y）, 仰角）
SHOTS = [(1, 4, -.5, 56, 87, 14, 30), (20, 4, -.5, 55, 89, 17, 30), (42, 7, 0, 48, 118, 46, 21), (64, 20, 0, 54, 88, 85, 10), (96, 21, 0, 54, 76, 88, 9), (122, 13, 0, 41, 98, 89, 9), (148, 10, 0, 34, 88, 90, 8), (172, 7, 0, 26, 68, 90, 8), (196, 7.5, 0, 24, 65, 90, 8), (232, 5, 0, 23, 69, 89, 9), (282, 6, 0, 20, 60, 90, 8), (308, 6, 0, 22, 66, 90, 8),
         (334, 5.5, 0, 44, 128, 88, 9), (362, 10, 0, 20, 70, 89, 8), (394, 10, 0, 20.5, 71, 88, 8), (424, 5, 0, 48, 116, 42, 22), (454, 4, -.5, 55, 90, 16, 30), (NF + 1, 4, -.5, 56, 87, 14, 30)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]; _SX = [s[0] for s in SHOTS]
def set_cam(f):
    v = [pchip(_SX, [s[k] for s in SHOTS], f) for k in range(1, 7)]; d = v[3] * 50 / 36; az, el = math.radians(v[4]), math.radians(v[5]); t = Vector(v[:3])
    p = t + d * Vector((-math.cos(az) * math.cos(el), -math.sin(az) * math.cos(el), math.sin(el))); hk = .0009 * d * ramp(f, 1, 24) * (1 - ramp(f, 440, NF))
    cam.location = p + hk * Vector((math.sin(f * .051), math.sin(f * .043 + 2), math.sin(f * .061 + 4))); tgt.location = t; cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler(); cam.data.clip_start = 5; cam.data.dof.aperture_fstop = P.get("fstop", .11)


def goto(f):
    vy = lerp(-60.0, 0.0, ramp(f, *F_CUT) * (1 - ramp(f, *F_UNCUT))); cut = vy > -59.5
    for g in ("A", "B", "C"):
        for n in CLIP[g]: n.outputs[0].default_value = vy if cut else -400.0
    set_cam(f); a = math.radians(handle_a(f)); HND.rotation_euler = (-a, 0, 0)
    o = flap_open(f); FLAP.rotation_euler = (0, math.radians(62 * o + 1.5 * math.sin(f * .33) * (o > .5)), 0)
    # 鏈子：臂端到橡皮塞扣環；放手後鬆垂
    tip = Vector((PIV[0] + ARMX, PIV[1] - 10.3 * math.cos(a), PIV[2] + 10.3 * math.sin(a) + .2)); fa = FLAP.rotation_euler.y; lx, lz = HX - FH[0] - .9, 2.5; bot = Vector((FH[0] + lx * math.cos(fa) + lz * math.sin(fa), 0, FH[1] - lx * math.sin(fa) + lz * math.cos(fa)))
    full = 21.6; dd = (tip - bot).length; slack = max(0.0, full - dd); k = np.linspace(0, 1, NB)[:, None]; pts = np.array(tip)[None] * (1 - k) + np.array(bot)[None] * k; pts[:, 0] -= (np.sin(k[:, 0] * math.pi) * math.sqrt(max(0, slack) * 2.2)) * .55; pts[:, 2] -= np.sin(k[:, 0] * math.pi) ** 2 * slack * .22
    setco(CHAIN, (np.tile(_D * .24, (NB, 1)) + np.repeat(pts, len(_D), 0)))
    # 水
    at_plane(vy); w, top, L_, LT, q = water_state(f); setat("w", w); setat("top", top)
    v0, v1 = vel(f, 0), vel(f, 1); d0, d1 = flowd(f, 0), flowd(f, 1); sp = np.where(KIND == 1, min(1, v1 / .6), np.where(KIND == 0, min(1, v0 / .5), np.where(gZ < 34, min(1, max(v0, v1) * .9), 0))) * np.where(gZ > 43.4, 0.0, 1.0)
    fl = CO_FL.copy(); fl[:, 0] -= np.where(KIND == 1, d1, np.where(KIND == 0, d0 * 1.3, d1 * .6 + d0 * .4)); setat("spd", sp); setat("flow", fl, "vector")
    pf = ramp(f, F_PRIME - 8, F_PRIME + 6) * (1 - ramp(f, F_SIPH - 4, F_SIPH + 16)); gulp = ramp(f, F_BREAK - 8, F_BREAK + 4) * (1 - ramp(f, F_BREAK + 24, F_BREAK + 44)); nz = 1.0
    foam = np.where(IN_T, (pf * (T_s > SC - 2) + gulp * .8) * nz * .75, 0) + np.where((KIND == 2) & (gZ > L_ - 3), .45 * min(1, q) * nz * np.exp(-(L_ - gZ) / 1.2).clip(0, 1), 0); setat("foam", foam); WS.data.update()
    WS.hide_render = bool(vy < -17.15); W_VIS.default_value = 1.0; WS.location.y = vy
    # 水面
    c, ai, bi = (float(np.interp(L_, ZT_, q_)) for q_ in (CX_, AI_, BI_)); X = c + (ai - .30) * RR * np.cos(AA); Y = (bi - .30) * RR * np.sin(AA); sw = ramp(f, 12, 40) * min(1, q * 1.2) + .25 * min(1, v1)
    Z = L_ + (np.clip(.22 * RR * ai - 1.2, -.6 * 2, 1.8) * .5 * ramp(f, 14, 60) * q) + .10 * sw * np.sin(5 * AA + 6 * RR - f * .35) * RR + .06 * sw * np.sin(9 * AA - 9 * RR - f * .5) * RR
    ang = AA + flowd(f, 0) * .06 * (1.7 - RR); setco(BSURF, np.stack([X, np.maximum(Y, vy + .03), Z], -1)); BSURF.data.attributes["sw"].data.foreach_set("vector", np.stack([RR * 5 * np.cos(ang), RR * 5 * np.sin(ang), RR * 1.5 + 0 * AA], -1).astype(np.float32).ravel()); FOAMK.default_value = .85 * min(1, sw)
    V = np.stack([_tx, np.maximum(_ty, vy + .03), LT + .05 * np.sin(_tx * .7 + f * .3) * np.sin(_ty * .5 - f * .2) * (.3 + q)], -1); setco(TSURF, V); TSURF.data.attributes["sw"].data.foreach_set("vector", (np.stack([_tx * .3, _ty * .3, 0 * _tx + f * .02], -1)).astype(np.float32).ravel())
    zt, zb = 34.6, max(8.6, L_ - .4); z = zt + (zb - zt) * _fz; c, ai, bi = (np.interp(z, ZT_, q_) for q_ in (CX_, AI_, BI_)); phi = np.arcsin(np.clip(-vy / bi, 0, 1)); th = -phi + _fa / (2 * math.pi) * (math.pi + 2 * phi); setco(FILMO, np.stack([c + (ai - .16) * np.cos(th), (bi - .16) * np.sin(th) + .06, z], -1)); aa = th / (2 * math.pi) * 60
    FILMO.data.attributes["fl"].data.foreach_set("vector", np.stack([aa + (zt - z) * .8, (zt - z) - flowd(f, 0) * 1.9, 0 * z], -1).astype(np.float32).ravel()); FA.default_value = .85 * min(1, q * 1.5) * ramp(f, 10, 26); FILMO.hide_render = bool(q < .02)
    # 氣泡
    s = (BS0 * SEND + d1 * BK * 1.0) % SEND; amt = min(1, v1 / .5) * (.35 + .65 * pf) + gulp; u = BU0 * TR
    if f >= F_BREAK - 6: s = np.where(s > SC, s, SC * (1 - (1 - (BS0 + (f - F_BREAK) * .020 * BK) % 1) ** 1.15))
    bx, bz, _, _ = path_at(s, u); r_ = BR0 * np.clip(amt * 1.6 - BS0 * .6, 0, 1); iw = lambda px, pz: w[np.argmin((gX[None] - px[:, None]) ** 2 + (gZ[None] - pz[:, None]) ** 2, 1)] if vy > -1 and amt > .01 else np.full(len(px), -1.0)
    r_ = r_ * (iw(bx, bz) > r_ * .7); setco(BUB, (D7[None] * r_[:, None, None] + np.stack([bx, np.full(NBU, YS - .03 + vy), bz], -1)[:, None]).reshape(-1, 3)); BUB.hide_render = bool(amt < .01 or vy < -1)
    # 紙團：先繞圈，再被拉進彎管
    for o_, de, a0, ro, rr in PAPS:
        g0_, g1 = F_SIPH - 14 + de * 1.3, 0; sp_ = np.interp(f, _ff, _dd[:, 1]) - np.interp(g0_, _ff, _dd[:, 1]); ca, aa_, bb = (float(np.interp(L_, ZT_, q_)) for q_ in (CX_, AI_, BI_)); an = a0 + flowd(f, 0) * .052; rad = ro * (1 - .85 * ramp(f, F_PRIME - 30, g0_ + 12)); p0 = Vector((ca + rad * aa_ * math.cos(an), max(abs(rad * bb * math.sin(an)) if vy > -59 else rad * bb * math.sin(an), .0), L_ + rr * .15))
        if vy > -59: p0.y = lerp(rad * bb * math.sin(an), abs(rad * bb * math.sin(an)), ramp(f, *F_CUT)) + .6 * ramp(f, *F_CUT)
        s_ = -9.5 + max(0, sp_) * 1.25
        if f < g0_: p = p0
        else:
            pin = Vector((float(np.interp(max(s_, 0), TS, TP[:, 0])), .2, float(np.interp(max(s_, 0), TS, TP[:, 1])))); p = p0.lerp(pin, float(ss(s_, -9.5, 1.5)))
        o_.location = p; o_.rotation_euler = (.6 + flowd(f, 1) * .05 * (f > g0_), .3 + flowd(f, 1) * .07 * (f > g0_), an); st_ = ramp(s_, 0, 5) if f >= g0_ else 0.0; o_.scale = (1 - .12 * st_,) * 3; o_.hide_render = bool(f >= g0_ and s_ > SEND - 1 or f > F_BREAK)
        if f > 400: o_.hide_render = True
    # 箭頭：沿往下掉的那一段走
    ak = ramp(f, F_SIPH - 6, F_SIPH + 4) * (1 - ramp(f, F_SIPH + 34, F_SIPH + 46))
    for k, o_ in enumerate(ARR):
        u_ = ((f * .42 / 3.6) + k) % 5 / 5; s_ = SC + 4 + u_ * 22; x, z, tx, tz = path_at(np.array([s_]), np.array([0.0])); o_.location = (float(x[0]), -.7, float(z[0])); o_.rotation_euler = (0, -math.atan2(float(tx[0]), -float(tz[0])), 0); kk = ak * math.sin(math.pi * u_) ** .5; o_.scale = (max(1e-3, kk),) * 3; o_.hide_render = bool(kk < .02)
    set_gas(f, L_)
    # 浮球
    FLOAT.location = (*FV, min(63.7, LT + .4))
    # 手指跟著把手
    c_ = Vector((PIV[0] - 2.9, PIV[1] + 7.0 * math.cos(a) - .3, PIV[2] - 7.0 * math.sin(a) + 1.05)); aw = pchip([1, 25, 38, 436, 456, NF + 1], [0, 0, 1, 1, .05, 0], f) if f > 0 else 0; sq = -.10 * ramp(f, 1, 8) * (1 - ramp(f, 22, 26))
    FIN.location = c_ - Q_PRESS @ (_puB * 1.6) + Vector((-3 * aw, 34 * aw, 10 * aw + sq)); FIN.hide_render = bool(aw > .985)
    for c__ in FIN.children: c__.hide_render = FIN.hide_render
    WIN.data.specular_factor = 1 - .97 * ramp(f, 50, 84) * (1 - ramp(f, 396, 420))
    INNER.data.energy = P.get("inner_w", 5.5e4) * ramp(f, *F_CUT) * (1 - ramp(f, *F_UNCUT))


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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "toilet.blend"))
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

