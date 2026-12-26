"""機械錶擒縱機構原理片 （2026-12-26，頻道 B「Slicepedia」，20 秒循環版；取代 12-21 評審 55 分的舊版）。
開場從正面看錶：錶盤 12 點方向開一個窗，看得到擺輪以真實速度（每秒 8 拍）在擺。窗口像光圈一樣打開（切面亮橘），露出機構。
從錶盤那一面看，由近到遠是：衝擊釘和擒縱叉 → 擒縱輪 → 擺輪 → 游絲，擺輪不會擋住叉口（舊版從背面看，剛好全擋住）。
顏色＝角色：綠＝一直想轉的擒縱輪（一顆白齒），藍＝擒縱叉，紅＝紅寶石，金＝擺輪和它的衝擊釘。
故事只講一次完整的「滴」：鎖住 → 衝擊釘撞叉 → 放開一齒、輪齒推紅寶石 → 另一顆紅寶石擋住下一齒。
- 輪角由接觸算（_esc_geom.py）：每個叉角下輪子轉到碰到紅寶石為止；每拍剛好 12°。
- 時間表 TK：影片格 → 擺輪擺了幾次；真實速度 4 Hz，關鍵那一下放慢約 400 倍；總共整數次，頭尾無縫。
世界座標：錶面朝 -Y（相機那邊）、單位約 1 mm。機構在 M 這個根底下，本地 x 右、y 上、z 朝相機。
"""
import bpy, bmesh, math, json, sys, os, time, random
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
rng = random.Random(7)


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n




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


C_MAIN = bpy.data.collections.new("jet"); sc.collection.children.link(C_MAIN)
C_ENV = bpy.data.collections.new("env"); sc.collection.children.link(C_ENV)
# ---------------- 幾何工具 ----------------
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
def tube(bm, pts, r, seg=28):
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


def tmp_obj(name, fill):
    bm = bmesh.new(); fill(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    return ob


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


def bool_mod(ob, op, cutter):
    md = ob.modifiers.new("b", "BOOLEAN"); md.operation = op; md.object = cutter
    for k, v in (("solver", "EXACT"), ("use_self", True), ("use_hole_tolerant", True)):
        try:
            setattr(md, k, v)
        except Exception:
            pass


def bake(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(ob.evaluated_get(dg))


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


def pchip_slopes(xs, ys, end_zero=True):
    """Fritsch–Carlson 單調三次：經過關鍵點時速度連續、不會衝過頭。"""
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0] = d[0] if n > 1 else 0.0
    if n > 2 and m[0] * d[0] <= 0:
        m[0] = 0.0
    m[-1] = 0.0 if end_zero else d[-1]
    return m


def pchip_eval(xs, ys, ms, x):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            hh = xs[i + 1] - xs[i]; t = (x - xs[i]) / hh
            h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
            return h00 * ys[i] + h10 * hh * ms[i] + h01 * ys[i + 1] + h11 * hh * ms[i + 1]
def ss(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ramp(f, a, b):
    return ss((f - a) / max(1e-6, b - a))
def keyf(f, pairs):
    if f <= pairs[0][0]:
        return pairs[0][1]
    for (f0, v0), (f1, v1) in zip(pairs, pairs[1:]):
        if f0 <= f <= f1:
            return v0 + (v1 - v0) * ss((f - f0) / max(1e-6, f1 - f0))
    return pairs[-1][1]


def mt(name, col, r0, r1, met=1.0, grime=0.06):
    return metal(name, col, rough=(r0, r1), brush=1.0, scratch=0.0, metallic=met, grime=grime)


import random
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft
import _esc_geom as G

def wood(name, c1, c2, scale=0.10, axis=2, rough=0.42):
    """木頭：沿長軸拉長的年輪雜訊（物件座標）。"""
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping")
    s = [scale] * 3; s[axis] = scale * 0.10; mp.inputs["Scale"].default_value = s
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 7; nz.inputs["Distortion"].default_value = 0.8
    L.new(mp.outputs[0], nz.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.36, (*c2, 1); e[1].position, e[1].color = 0.64, (*c1, 1)
    L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs[0], b.inputs["Base Color"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough * 0.8; mr.inputs["To Max"].default_value = rough * 1.25
    L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs[0], b.inputs["Roughness"])
    try:
        b.inputs["Coat Weight"].default_value = 0.15
    except Exception:
        pass
    return m

def pol(r, a, z):
    a = math.radians(a); return (r * math.cos(a), r * math.sin(a), z)


def loft(bm, prof, seg=64, c=(0, 0)):
    """封閉外形 [(r, z)...] 繞 Z 轉一圈（空心零件）。"""
    Q = [[bm.verts.new((c[0] + r * math.cos(2 * math.pi * k / seg), c[1] + r * math.sin(2 * math.pi * k / seg), z)) for k in range(seg)] for r, z in prof]
    for i in range(len(Q)):
        a, b_ = Q[i], Q[(i + 1) % len(Q)]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b_[(k + 1) % seg], b_[k]))


def edge_bevel(ob, w, seg=2, ang=35):
    md = ob.modifiers.new("bv", "BEVEL"); md.width = w; md.segments = seg; md.limit_method = "ANGLE"; md.angle_limit = math.radians(ang)
    md.use_clamp_overlap = True
    wn = ob.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.keep_sharp = True
    return ob


def ring_poly(bm, outer, holes, z0, z1):
    """外框＋洞（2D 點列）→ 有厚度的板（三角化，不用布林）。"""
    from mathutils.geometry import tessellate_polygon
    loops = [[Vector((x, y, 0)) for x, y in lp] for lp in [outer] + holes]
    flat = [p for lp in loops for p in lp]
    lo, hi = [bm.verts.new((p.x, p.y, z0)) for p in flat], [bm.verts.new((p.x, p.y, z1)) for p in flat]
    for a, b_, c in tessellate_polygon(loops):
        bm.faces.new((hi[a], hi[b_], hi[c])); bm.faces.new((lo[c], lo[b_], lo[a]))
    i0 = 0
    for lp in loops:
        n = len(lp)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((lo[i0 + i], lo[i0 + j], hi[i0 + j], hi[i0 + i]))
        i0 += n


def ring_cham(bm, outer, holes, z0, z1, c):
    """ring_poly 的倒角版：自己把輪廓往材料內縮 c 做斜邊（材質 1）。三角化的細長面不能用 Bevel 修改器，會冒出黑色細線。"""
    from mathutils.geometry import tessellate_polygon
    ar = lambda lp: sum(a[0] * b_[1] - b_[0] * a[1] for a, b_ in zip(lp, lp[1:] + lp[:1]))
    loops = [lp if (ar(lp) > 0) == (i == 0) else list(reversed(lp)) for i, lp in enumerate([list(outer)] + [list(h) for h in holes])]
    ins = []
    for lp in loops:
        q = []
        for i in range(len(lp)):
            p0, p1, p2 = (Vector(lp[(i + k_) % len(lp)][:2]) for k_ in (-1, 0, 1))
            d0, d1 = (p1 - p0).normalized(), (p2 - p1).normalized(); n0, n1 = Vector((-d0.y, d0.x)), Vector((-d1.y, d1.x))
            m = n0 + n1; q.append(p1 + m * (c / max(0.35, m.dot(n0))))
        ins.append(q)
    V = [[[bm.verts.new((p[0], p[1], z)) for p in lp] for lp in L_] for L_, z in ((ins, z0), (loops, z0 + c), (loops, z1 - c), (ins, z1))]
    for a, b_, k in tessellate_polygon([[Vector((p.x, p.y, 0)) for p in lp] for lp in ins]):
        for L_, o in ((V[3], 1), (V[0], -1)):
            fl = [v for lp in L_ for v in lp]; bm.faces.new([fl[t] for t in (a, b_, k)][::o])
    for h in range(3):
        for A, B in zip(V[h], V[h + 1]):
            for i in range(len(A)):
                j = (i + 1) % len(A); f = bm.faces.new((A[i], A[j], B[j], B[i])); f.material_index = 0 if h == 1 else 1


def circ(r, n=48, c=(0, 0)):
    return [(c[0] + r * math.cos(2 * math.pi * i / n), c[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def spokes(r0, r1, n, w0, w1, ph=0.0, m=14):
    """輪輻之間的洞：輻寬在內端 w0、外端 w1（實際長度）。"""
    out = []
    for k in range(n):
        a0, a1 = ph + 360 * k / n, ph + 360 * (k + 1) / n
        d0, d1 = math.degrees(w0 / 2 / r0), math.degrees(w1 / 2 / r1)
        s = [(a0 + d1 + (a1 - a0 - 2 * d1) * i / m, r1) for i in range(m + 1)] + [(a1 - d0 - (a1 - a0 - 2 * d0) * i / m, r0) for i in range(m + 1)]
        out.append([pol(r, a, 0)[:2] for a, r in s])
    return out


# ================= 材質 =================
ORANGE = (0.95, 0.17, 0.004)
C_GOLD, C_BLUE, C_GREEN = (0.90, 0.60, 0.15), (0.02, 0.13, 0.72), (0.015, 0.40, 0.045)


def tint(name, col, r_, met):
    m = plastic(name, col, r_); nodes_of(m)[3].inputs["Metallic"].default_value = met
    for q in m.node_tree.nodes:
        if q.type == "TEX_NOISE":
            q.inputs["Scale"].default_value = 0.35            # 大片、緩慢的粗糙度變化；細雜訊會讓金屬像斑點
    return m


GOLD = tint("gold", C_GOLD, 0.24, 0.86)
ROLL = tint("roller", (0.80, 0.52, 0.13), 0.30, 0.92)
GOLDPIN = tint("goldpin", (1.0, 0.60, 0.10), 0.22, 0.6)
BRASS = tint("brass_dim", (0.42, 0.27, 0.10), 0.34, 0.9)
BLUE = tint("fork", (0.018, 0.115, 0.70), 0.30, 0.62)
GREEN = tint("esc", (0.015, 0.40, 0.05), 0.30, 0.55)
WHITE = plastic("white", (0.92, 0.92, 0.90), 0.35)
WTOOTH = plastic("white_tooth", (0.92, 0.92, 0.90), 0.35); nodes_of(WTOOTH)[3].inputs["Emission Color"].default_value = (1.0, 0.97, 0.85, 1)
STEEL = mt("steel", (0.86, 0.87, 0.90), 0.16, 0.26, 1.0, 0.02)
ARB = mt("arbor", (0.62, 0.63, 0.66), 0.36, 0.44, 1.0, 0.0)
CASE = mt("case", (0.80, 0.80, 0.82), 0.12, 0.20, 1.0, 0.02)
BRUSH = metal("case_brushed", (0.74, 0.74, 0.76), rough=(0.24, 0.36), brush=30, scratch=0.02, grime=0.03, scale=0.4)
SPRM = mt("hairspring", (0.70, 0.80, 0.95), 0.18, 0.26, 0.9, 0.02)
DARKP = mt("plate_dark", (0.115, 0.135, 0.165), 0.50, 0.60, 0.6, 0.0)
HOLE = plastic("holes", (0.02, 0.022, 0.028), 0.6)
CUT = glow("cut", ORANGE, 0.62); nodes_of(CUT)[3].inputs["Base Color"].default_value = (*[c * 0.25 for c in ORANGE], 1); nodes_of(CUT)[3].inputs["Specular IOR Level"].default_value = 0.0
INK = plastic("ink", (0.012, 0.03, 0.20), 0.25, 0.5)
HANDM = tint("hands", (0.010, 0.035, 0.20), 0.16, 0.75)


def stripes(name, col):
    """日內瓦紋：寬條的粗糙度和細微凹凸，暗色不搶主角。"""
    m = mt(name, col, 0.26, 0.36, 0.8, 0.03); nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, math.radians(38)); L.new(tc.outputs["Object"], mp.inputs[0])
    w = N.new("ShaderNodeTexWave"); w.wave_type = "BANDS"; w.bands_direction = "X"; w.wave_profile = "SAW"; w.inputs["Scale"].default_value = 0.17; w.inputs["Distortion"].default_value = 0.0
    L.new(mp.outputs[0], w.inputs["Vector"])
    q = N.new("ShaderNodeMapRange"); q.inputs["To Min"].default_value = 0.31; q.inputs["To Max"].default_value = 0.42; L.new(w.outputs["Fac"], q.inputs["Value"]); L.new(q.outputs[0], b.inputs["Roughness"])
    return m


STRIPE = stripes("bridge_stripe", (0.15, 0.175, 0.215))


def ruby(name):
    m = plastic(name, (0.42, 0.002, 0.018), 0.06, 1.0); b = nodes_of(m)[3]
    b.inputs["Emission Color"].default_value = (0.85, 0.0, 0.012, 1); b.inputs["Emission Strength"].default_value = 0.05
    b.inputs["IOR"].default_value = 1.76
    nt, N, L, _ = nodes_of(m)                     # 寶石感：正面深、側緣透亮
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.45
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.05, (0.30, 0.001, 0.012, 1); e[1].position, e[1].color = 0.75, (1.0, 0.06, 0.09, 1)
    L.new(lw.outputs["Facing"], cr.inputs["Fac"]); L.new(cr.outputs[0], b.inputs["Base Color"])
    return m


def grain(m, lin=False, r0=0.27, r1=0.38, var=0.008):
    """拉絲：轉動零件繞著軸心一圈一圈（車床紋），槓桿沿長邊。粗糙度＋很淺的凹凸＋一點明暗，近景才像金屬。"""
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])

    def M_(op, a, c=None):
        n = N.new("ShaderNodeMath"); n.operation = op; L.new(a, n.inputs[0])
        if c is not None:
            L.new(c, n.inputs[1]) if hasattr(c, "links") else setattr(n.inputs[1], "default_value", c)
        return n.outputs[0]
    u = M_("MULTIPLY", sp.outputs[0], 55.0) if lin else M_("MULTIPLY", M_("SQRT", M_("ADD", M_("MULTIPLY", sp.outputs[0], sp.outputs[0]), M_("MULTIPLY", sp.outputs[1], sp.outputs[1]))), 55.0)
    v = M_("MULTIPLY", sp.outputs[1], 0.35) if lin else M_("MULTIPLY", M_("ARCTAN2", sp.outputs[1], sp.outputs[0]), 0.8)
    cb = N.new("ShaderNodeCombineXYZ"); L.new(u, cb.inputs[0]); L.new(v, cb.inputs[1])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 3; L.new(cb.outputs[0], nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.3; mr.inputs["From Max"].default_value = 0.7; mr.inputs["To Min"].default_value = r0; mr.inputs["To Max"].default_value = r1
    L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs[0], b.inputs["Roughness"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.05; bp.inputs["Distance"].default_value = 0.03; L.new(nz.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    col = tuple(b.inputs["Base Color"].default_value)[:3]
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.3, (*[c * (1 - 2 * var) for c in col], 1); e[1].position, e[1].color = 0.7, (*[min(1, c * (1 + var)) for c in col], 1)
    L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs[0], b.inputs["Base Color"])


for m_, l_ in ((GOLD, False), (ROLL, False), (BRASS, False), (GREEN, False), (BLUE, True)):
    grain(m_, l_)
EDGE = {GREEN.name: tint("edge_green", (0.22, 0.80, 0.22), 0.20, 0.75), BLUE.name: tint("edge_blue", (0.16, 0.40, 1.0), 0.20, 0.75), GOLD.name: tint("edge_gold", (1.0, 0.76, 0.34), 0.16, 0.95), ROLL.name: tint("edge_roll", (1.0, 0.76, 0.34), 0.16, 0.95)}
RUBY, RUBY_IN, RUBY_OUT = ruby("ruby"), ruby("ruby_in"), ruby("ruby_out")
for q_ in (RUBY_IN, RUBY_OUT):
    EDGE[q_.name] = tint("edge_" + q_.name, (1.0, 0.22, 0.26), 0.12, 0.1)
DIALM = plastic("dial", (0.80, 0.74, 0.62), 0.42, 0.15)
STRAPM = plastic("strap", (0.33, 0.125, 0.040), 0.55); STRAPM.name = "strap"
nt, N, L, b = nodes_of(STRAPM)
tc = N.new("ShaderNodeTexCoord"); vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 1.7; L.new(tc.outputs["Object"], vo.inputs["Vector"])
bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.28; bp.inputs["Distance"].default_value = 0.12; L.new(vo.outputs["Distance"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
THREAD = plastic("thread", (0.78, 0.68, 0.50), 0.8)
CUSH = plastic("cushion", (0.045, 0.060, 0.070), 0.9)

# ================= 機構（M 底下；本地 z 朝相機） =================
M = empty("movement"); M.rotation_euler = (math.pi / 2, 0, 0)
EY = -9.6                                       # 擒縱輪中心（錶心＝原點）
PVY, BY = EY + G.EP, EY + G.EP + G.D
R_CASE = 20.4
BACK = -9.2


def part(name, fill, mats, parent=M, bev=0.0, sa=0.6):
    o = plain(name, fill, mats, parent, sa)
    if bev:
        edge_bevel(o, bev)
        if mats[0].name in EDGE:                  # 倒角面換成亮邊（磨亮的邊），零件輪廓在暗底上才立得起來
            o.data.materials.append(EDGE[mats[0].name]); o.modifiers["bv"].material = len(o.data.materials) - 1
    return o


# 底板：環形車紋、螺絲、寶石軸承
part("back_plate", lambda bm: cylZ(bm, BACK - 1.2, BACK, R_CASE, seg=128), (DARKP,), bev=0.1)
part("sleeve", lambda bm: loft(bm, [(R_CASE - 0.25, BACK), (R_CASE - 0.02, BACK), (R_CASE - 0.02, 3.5), (R_CASE - 0.25, 3.5)], 128), (DARKP,))
part("back_rings", lambda bm: [loft(bm, [(r_, BACK + 0.02), (r_ + 0.35, BACK + 0.02), (r_ + 0.35, BACK + 0.14), (r_, BACK + 0.14)], 128) for r_ in (19.4, 18.6, 17.8)], (DARKP,))


def bridge(name, pts, z0, z1, mat=STRIPE, w=0.22):
    return part(name, lambda bm: prism(bm, pts, z0, z1), (mat,), bev=w)


def arc_pts(r, a0, a1, n=24, c=(0, 0)):
    return [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


# 三塊夾板（擺輪、齒輪列、發條），中間留縫，邊緣倒角亮
bridge("bridge_top", arc_pts(17.2, 8, 172, 48), BACK, BACK + 1.2)
bridge("bridge_l", arc_pts(17.2, 176, 262, 30) + [(-2.4, 1.2)], BACK, BACK + 1.0)
bridge("bridge_r", arc_pts(17.2, 278, 364, 30) + [(2.4, 1.2)], BACK, BACK + 1.0)


def screw(name, x, y, z, r_=0.95, ang=30):
    part(name, lambda bm: lathe(bm, [(0, z), (r_, z), (r_, z + 0.42), (r_ - 0.14, z + 0.56), (0, z + 0.58)], 40, "Z", (x, y, 0)), (STEEL,))
    o = part(name + "_slot", lambda bm: box(bm, (-r_ * 0.86, -0.12, z + 0.50), (r_ * 0.86, 0.12, z + 0.605)), (HOLE,)); o.location = (x, y, 0); o.rotation_euler = (0, 0, math.radians(ang))
    part(name + "_sink", lambda bm: loft(bm, [(r_ + 0.05, z - 0.02), (r_ + 0.34, z - 0.02), (r_ + 0.34, z + 0.05), (r_ + 0.05, z + 0.05)], 40, (x, y)), (HOLE,))


for i, (x, y, z) in enumerate(((13.6, 5.6, -8.0), (-13.6, 5.6, -8.0), (-15.0, -4.0, -8.2), (-6.5, -14.6, -8.2), (6.5, -14.6, -8.2), (15.0, -4.0, -8.2), (9.6, -10.2, -8.2))):
    screw(f"screw{i}", x, y, z, ang=20 + 47 * i)


def jewel(name, x, y, z, r_=0.75):
    part(name + "_chaton", lambda bm: loft(bm, [(r_, z - 0.05), (r_ + 0.36, z - 0.05), (r_ + 0.36, z + 0.12), (r_ + 0.2, z + 0.2), (r_, z + 0.12)], 40, (x, y)), (BRASS,))
    part(name, lambda bm: lathe(bm, [(0, z - 0.05), (r_, z - 0.05), (r_, z + 0.08), (r_ * 0.45, z + 0.02), (0, z + 0.02)], 40, "Z", (x, y, 0)), (RUBY,))


# 擒縱輪（綠，15 齒，一顆白齒）
def wheel_loop(white):
    pts = []
    for k in range(G.TEETH):
        t = G.tooth(k); pts += [tuple(p) for p in ((t[0], t[-1]) if k == white else t)]
    return pts


Z_W = (-0.35, 0.35)
ESC = empty("esc_pivot", (0, EY, 0), M)
EW = None


def make_wheel(white):
    global EW
    EW = part("escape_wheel", lambda bm: ring_cham(bm, wheel_loop(white), [list(reversed(h)) for h in spokes(1.25, 2.85, 4, 0.62, 0.5, 45)], *Z_W, 0.055), (GREEN, EDGE[GREEN.name]), ESC, 0, 0.5)
    t = [tuple(p) for p in G.tooth(white)]
    c = np.mean(t, 0)
    part("white_tooth", lambda bm: prism(bm, [tuple(c + (np.array(p) - c) * 1.002) for p in t], Z_W[0] - 0.03, Z_W[1] + 0.03), (WTOOTH,), ESC, 0.05, 0.5)
    part("esc_hub", lambda bm: lathe(bm, [(0, -0.6), (1.0, -0.6), (1.0, 0.55), (0.85, 0.7), (0, 0.7)], 48), (GREEN,), ESC)
    part("esc_arbor", lambda bm: lathe(bm, [(0, -8.0), (0.34, -8.0), (0.34, 1.0), (0.2, 1.3), (0.16, 1.9), (0, 1.95)], 28), (ARB,), ESC)


# 四輪（暗黃銅，把發條的力傳過來）：96 齒咬擒縱輪後面的 6 齒小齒輪 → 每拍 0.75 度，60 秒一圈
MOD = 0.145
F4A = math.radians(152); F4D = MOD * 51
F4 = empty("fourth_pivot", (F4D * math.cos(F4A), EY + F4D * math.sin(F4A), 0), M)


def gear_loop(n, m_, ph=0.0):
    p_, r_ = 360 / n, m_ * n / 2
    return [pol(rr, ph + k * p_ + a * p_, 0)[:2] for k in range(n) for a, rr in ((-0.32, r_ - 1.15 * m_), (-0.24, r_), (-0.10, r_ + 0.95 * m_), (0.10, r_ + 0.95 * m_), (0.24, r_), (0.32, r_ - 1.15 * m_))]


part("fourth_wheel", lambda bm: ring_poly(bm, gear_loop(96, MOD, 2.0), [list(reversed(h)) for h in spokes(1.1, 5.7, 5, 0.7, 0.55, 10)], -2.6, -2.1), (BRASS,), F4, 0, 0.5)
part("fourth_hub", lambda bm: cylZ(bm, -8.0, -1.8, 0.45), (ARB,), F4)
PIN6 = part("esc_pinion", lambda bm: prism(bm, gear_loop(6, MOD, math.degrees(F4A) + 30), -3.2, -1.2), (STEEL,), ESC)

# 擒縱叉（藍）＋兩顆紅寶石
FORK = empty("fork_pivot", (0, PVY, 0), M)
Z_F = (-0.32, 0.38)
H_TOP, H_BOT, SLOT = 8.33, 7.66, 0.475
rel = lambda p: (p[0], p[1] - G.EP)


def arm_pts(side):
    q = [np.array(rel(p)) for p in G.stone(side)]
    mid0 = (q[0] + q[1]) / 2; ax = (q[3] - q[0]); ln = np.linalg.norm(ax); ax = ax / ln; n_ = np.array((-ax[1], ax[0]))
    w = np.linalg.norm((q[1] - q[0]) - ax * np.dot(q[1] - q[0], ax)) / 2
    s0 = mid0 + ax * 1.05
    s1 = mid0 + ax * 2.95
    return s0, s1, ax, n_, w


def fork_outline():
    """叉身外形：兩臂＋長桿＋叉口，一條輪廓（對稱收腰，角都是弧）。"""
    L_ = [(-0.30, 0.7), (-0.36, 4.2), (-0.50, 6.1), (-1.05, 7.0), (-1.42, 7.75), (-1.36, H_TOP + 0.02), (-SLOT - 0.18, H_TOP), (-SLOT, H_TOP - 0.16), (-SLOT, H_BOT + 0.2), (-SLOT + 0.2, H_BOT)]
    return L_, [(-x, y) for x, y in reversed(L_)]


def fork_fill(bm):
    a, b_ = fork_outline()
    prism(bm, list(reversed(a + b_)), *Z_F)


FL = part("fork_lever", fork_fill, (BLUE,), FORK, 0.09, 0.5)
for sd, nm in ((-1, "in"), (1, "out")):
    s0, s1, ax, n_, w = arm_pts(sd)
    hw = w + 0.44; wi = w + 0.015; mid = lambda t, o: tuple(np.array(((G.stone(sd)[0] + G.stone(sd)[1]) / 2 - (0, G.EP))) + ax * t + n_ * o)
    # 寶石座：真的 U 形槽，寶石卡在裡面，正面齊平、略凸
    seat = [mid(1.10, -hw), mid(3.05, -hw), mid(3.05, hw), mid(1.10, hw), mid(1.10, wi), mid(2.62, wi), mid(2.62, -wi), mid(1.10, -wi)]
    part(f"fork_seat_{nm}", lambda bm: prism(bm, seat, *Z_F), (BLUE,), FORK, 0.08, 0.5)
    m_ = np.array(mid(2.1, 0)); sg_ = 1 if np.dot(np.array(mid(2.1, 1)), np.array(mid(2.1, 1))) < np.dot(m_, m_) else -1
    m_ = np.array(mid(2.1, sg_ * (wi + 0.22))); d_ = -m_ / np.linalg.norm(m_); nn = np.array((-d_[1], d_[0]))
    part(f"fork_arm_{nm}", lambda bm: prism(bm, [tuple(p) for p in (m_ - nn * 0.62, m_ + nn * 0.62, nn * 0.80, -nn * 0.80)], Z_F[0] + 0.03, Z_F[1] - 0.03), (BLUE,), FORK, 0.10, 0.5)
    part(f"stone_{nm}", lambda bm: prism(bm, [rel(p) for p in G.stone(sd)], -0.42, 0.50), (RUBY_IN if sd < 0 else RUBY_OUT,), FORK, 0.05, 0.4)
part("fork_boss", lambda bm: lathe(bm, [(0, -0.6), (1.12, -0.6), (1.12, 0.45), (0.95, 0.62), (0, 0.62)], 48), (BLUE,), FORK)
part("fork_ring", lambda bm: loft(bm, [(0.45, 0.6), (0.72, 0.6), (0.72, 0.72), (0.45, 0.72)], 40), (STEEL,), FORK)
part("fork_arbor", lambda bm: lathe(bm, [(0, -8.0), (0.3, -8.0), (0.3, 0.9), (0.16, 1.2), (0.13, 1.8), (0, 1.85)], 24), (ARB,), FORK)
for sx in (-1, 1):          # 限位柱：叉擺到底靠著它
    xb = (0.44 + 0.38) * math.cos(math.radians(G.PHI0)) + 4.4 * math.sin(math.radians(G.PHI0)) + 0.02
    part(f"bank{sx}", lambda bm: lathe(bm, [(0, -8.2), (0.36, -8.2), (0.36, 0.75), (0.26, 0.88), (0, 0.9)], 32, "Z", (sx * xb, PVY + 4.4, 0)), (DARKP,))

# 擺輪（金）：近側是圓盤和衝擊釘，後面輪輻、輪框、配重螺絲
BAL = empty("bal_pivot", (0, BY, 0), M)
Z_B = (-3.6, -2.7)
R_B = 8.0
part("bal_rim", lambda bm: loft(bm, [(R_B - 0.95, Z_B[0]), (R_B - 0.12, Z_B[0]), (R_B, Z_B[0] + 0.12), (R_B, Z_B[1] - 0.12), (R_B - 0.12, Z_B[1]), (R_B - 0.42, Z_B[1]), (R_B - 0.47, Z_B[1] - 0.06), (R_B - 0.56, Z_B[1] - 0.06), (R_B - 0.61, Z_B[1]), (R_B - 0.95, Z_B[1])], 160), (GOLD,), BAL, 0, 0.5)
part("bal_arms", lambda bm: [prism(bm, [pol(1.1, a - 28, 0)[:2], pol(R_B - 0.8, a - 2.6, 0)[:2], pol(R_B - 0.8, a + 2.6, 0)[:2], pol(1.1, a + 28, 0)[:2]], Z_B[0] + 0.22, Z_B[1] - 0.2) for a in (30, 150, 270)], (GOLD,), BAL, 0.06, 0.5)
part("bal_screws", lambda bm: [tube(bm, [pol(R_B - 0.05, a, -3.15), pol(R_B + 0.62, a, -3.15)], 0.36, 20) for a in range(0, 360, 30) if a % 120 != 90], (STEEL,), BAL)
part("bal_hub", lambda bm: lathe(bm, [(0, -3.9), (1.5, -3.9), (1.5, -2.6), (1.3, -2.4), (0, -2.4)], 48), (GOLD,), BAL)
part("roller", lambda bm: ring_cham(bm, circ(G.PIN_R + 0.72, 72), [list(reversed(circ(0.6, 28, pol(1.75, a, 0)[:2]))) for a in (30, 90, 150)], -1.35, -0.72, 0.06), (ROLL, EDGE[ROLL.name]), BAL, 0, 0.5)
part("roller_neck", lambda bm: cylZ(bm, -2.5, -0.6, 0.85), (GOLD,), BAL)
part("bal_staff", lambda bm: lathe(bm, [(0, -8.0), (0.34, -8.0), (0.34, 0.2), (0.18, 0.6), (0.14, 1.6), (0, 1.65)], 28), (ARB,), BAL)
PINO = part("impulse_pin", lambda bm: lathe(bm, [(0, -1.0), (G.PIN, -1.0), (G.PIN, 0.62), (G.PIN - 0.1, 0.72), (0, 0.72)], 40, "Z", (0, -G.PIN_R, 0)), (GOLDPIN,), BAL)
part("pin_dot", lambda bm: cylZ(bm, 0.70, 0.76, 0.21, (0, -G.PIN_R), 28), (WHITE,), BAL)
part("rim_mark", lambda bm: prism(bm, arc_pts(R_B - 0.14, -94.5, -85.5, 8) + arc_pts(R_B - 0.85, -85.5, -94.5, 8), Z_B[1] - 0.02, Z_B[1] + 0.05), (WHITE,), BAL)

# 游絲（每格照擺輪角重算：內端跟著轉、外端固定）
HT, HR0, HR1, HPER, HW = 9, 1.35, 6.5, 80, 0.13
_n = HT * HPER; _s = np.arange(_n + 1) / _n
_r = HR0 + (HR1 - HR0) * _s; _a = math.radians(60) - 2 * math.pi * HT * (1 - _s)


def spring_co(th):
    a = _a + th * (1 - _s)
    k = 1.0 + 0.012 * th * np.sin(np.pi * _s)             # 收緊、放鬆時整圈會「呼吸」
    out = np.empty((_n + 1, 4, 3))
    for j, (dr, z_) in enumerate(((-HW / 2, -5.6), (HW / 2, -5.6), (HW / 2, -5.0), (-HW / 2, -5.0))):
        rr = _r * k + dr
        out[:, j, 0] = rr * np.cos(a); out[:, j, 1] = BY + rr * np.sin(a); out[:, j, 2] = z_
    return out.reshape(-1, 3)


me = bpy.data.meshes.new("hairspring")
_f = [(4 * i + j, 4 * i + (j + 1) % 4, 4 * i + 4 + (j + 1) % 4, 4 * i + 4 + j) for i in range(_n) for j in range(4)]
me.from_pydata([tuple(p) for p in spring_co(0.0)], [], _f); me.validate()
HAIR = bpy.data.objects.new("hairspring", me); C_MAIN.objects.link(HAIR); HAIR.parent = M; finish(HAIR, (SPRM,), 0.9)
part("collet", lambda bm: cylZ(bm, -5.8, -4.6, 1.38), (STEEL,), BAL)
part("stud", lambda bm: box(bm, (HR1 * math.cos(math.radians(60)) - 0.35, BY + HR1 * math.sin(math.radians(60)) - 0.35, -8.0), (HR1 * math.cos(math.radians(60)) + 0.35, BY + HR1 * math.sin(math.radians(60)) + 0.35, -4.7)), (STEEL,), bev=0.08)
for nm, x, y in (("je", 0, EY), ("jp", 0, PVY), ("jb", 0, BY), ("j4", F4.location.x, F4.location.y), ("jx", 9.8, -5.4)):
    jewel(nm, x, y, -8.0 if nm == "jb" else -8.15)

# ================= 錶盤（光圈）、刻度、指針、錶殼 =================
Z_D = (3.6, 5.0)
W0, R0 = (0.0, 8.3), 6.4                            # 開場的窗：露出擺輪
W1, R1 = (0.0, 0.0), 16.6
DSEG = 192
me = bpy.data.meshes.new("dial")


def dial_co(k):
    """k 0→1：窗口由小變大。五圈頂點：外背、外前、內前（倒角外緣）、內前下（斜切面）、內背。"""
    cx, cy = W0[0] + (W1[0] - W0[0]) * k, W0[1] + (W1[1] - W0[1]) * k
    r_ = R0 + (R1 - R0) * k
    a = np.arange(DSEG) * 2 * math.pi / DSEG; ca, sa = np.cos(a), np.sin(a)
    out = []
    for rr, z_, inner in ((R_CASE, Z_D[0], 0), (R_CASE, Z_D[1], 0), (r_ + 0.80, Z_D[1], 1), (r_ + 0.80, Z_D[1], 1), (r_, Z_D[0] + 0.35, 1), (r_, Z_D[0], 1)):
        out.append(np.stack(((cx if inner else 0) + rr * ca, (cy if inner else 0) + rr * sa, np.full(DSEG, z_)), 1))
    return np.concatenate(out)


_f, _mi = [], []
for i in range(6):
    if i == 2:
        continue
    for k in range(DSEG):
        j = (i + 1) % 6; k2 = (k + 1) % DSEG
        _f.append((i * DSEG + k, i * DSEG + k2, j * DSEG + k2, j * DSEG + k)); _mi.append(1 if i in (3, 4) else 0)
me.from_pydata([tuple(p) for p in dial_co(0.0)], [], _f)
DIAL = bpy.data.objects.new("dial", me); C_MAIN.objects.link(DIAL); DIAL.parent = M; finish(DIAL, (DIALM, CUT), 0.4); me.polygons.foreach_set("material_index", _mi)
part("minute_track", lambda bm: [prism(bm, [pol(19.55 if i % 5 else 19.2, a - w_, 0)[:2], pol(19.95, a - w_, 0)[:2], pol(19.95, a + w_, 0)[:2], pol(19.55 if i % 5 else 19.2, a + w_, 0)[:2]], Z_D[1] + 0.02, Z_D[1] + 0.05) for i in range(60) for a, w_ in ((i * 6, 0.22 if i % 5 else 0.45),)], (HOLE,))
part("indices", lambda bm: [prism(bm, [tuple(np.array(pol(r_, a, 0)[:2]) + np.array(pol(1, a + 90, 0)[:2]) * s_) for r_, s_ in ((18.35, -0.34), (18.95, -0.42), (18.95, 0.42), (18.35, 0.34))], Z_D[1], Z_D[1] + 0.45) for a in range(0, 360, 30)], (GOLD,), bev=0.08)
# 內圈刻度（會被光圈吃掉的那些）：光圈掃到就縮小消失
IDX = []
for a in range(0, 360, 30):
    if a in (60, 90, 120):
        continue
    o = part(f"baton{a}", lambda bm: rbox(bm, 0, 0, 1.75 if a % 90 else 2.1, 0.36, 0.12, 0, 0.55, "Z", 3), (GOLD,), bev=0.08)
    o.location = (*pol(15.4, a, 0)[:2], Z_D[1]); o.rotation_euler = (0, 0, math.radians(a)); IDX.append((o, Vector(pol(15.4, a, 0))))
WIN = part("window_ring", lambda bm: loft(bm, [(R0 + 0.55, 0), (R0 + 1.0, 0), (R0 + 1.0, 0.34), (R0 + 0.85, 0.48), (R0 + 0.68, 0.48), (R0 + 0.55, 0.30)], 96), (GOLD,)); WIN.location = (*W0, Z_D[1])
# 指針（光圈打開前原地淡出）
CANM = tint("cannon", (0.8, 0.8, 0.83), 0.2, 0.9); SECM = tint("sec", (0.85, 0.09, 0.02), 0.3, 0.2)
for m_ in (CANM, SECM, HANDM):
    m_.surface_render_method = "BLENDED"
HANDS = empty("hands", (0, 0, 0), M)


def hand(name, ln, w, z_, mat, tail=2.2):
    o = empty(name + "_r", (0, 0, z_), HANDS)
    part(name, lambda bm: prism(bm, [(-w * 0.55, -tail), (w * 0.55, -tail), (w, ln * 0.62), (0, ln), (-w, ln * 0.62)], 0, 0.28), (mat,), o, 0.07)
    part(name + "_hub", lambda bm: lathe(bm, [(0, 0), (w * 1.7, 0), (w * 1.7, 0.3), (0, 0.32)], 40), (mat,), o)
    return o


H_H, H_M, H_S = hand("hour", 8.6, 0.80, 6.1, HANDM), hand("minute", 13.6, 0.60, 6.7, HANDM), hand("second", 15.2, 0.16, 7.3, SECM, 4.6)
part("cannon", lambda bm: lathe(bm, [(0, 5.0), (0.55, 5.0), (0.55, 7.7), (0.4, 7.9), (0, 7.9)], 32), (CANM,), HANDS)
H_ALL = (H_H, H_M, H_S)
H_H.rotation_euler = (0, 0, math.radians(110)); H_M.rotation_euler = (0, 0, math.radians(-120))
# 錶殼：車出來的輪廓（內壁、斜面、拋光錶圈、側面拉絲）
part("case", lambda bm: loft(bm, [(R_CASE + 0.02, BACK - 1.6), (R_CASE + 0.02, Z_D[1] + 0.1), (R_CASE + 0.5, 7.6), (R_CASE + 0.95, 8.2), (R_CASE + 1.8, 8.3), (R_CASE + 2.9, 7.2), (R_CASE + 3.1, 6.6), (R_CASE + 3.1, 6.2), (R_CASE + 2.85, 6.0), (R_CASE + 3.2, 5.7), (R_CASE + 3.4, 3.0), (R_CASE + 3.3, -8.0), (R_CASE + 2.0, -10.8)], 192), (CASE,), bev=0.12, sa=0.4)
for sx in (-1, 1):
    for sy in (-1, 1):
        o = part(f"lug{sx}{sy}", lambda bm: prism(bm, [(16.5, 5.4), (24.5, 4.2), (28.0, 1.0), (30.6, -5.0), (30.2, -11.5), (28.2, -11.5), (25.5, -7.5), (16.5, -7.5)], -1.7, 1.7, "X"), (BRUSH,), bev=0.35)
        o.location = (sx * 13.2, 0, 0); o.scale = (1, sy, 1)
CR = part("crown", lambda bm: (prism(bm, [pol(3.3 if i % 2 else 3.0, i * 6, 0)[:2] for i in range(60)], 25.2, 29.0), lathe(bm, [(0, 23), (1.8, 23), (1.8, 25.3), (0, 25.3)], 32), lathe(bm, [(0, 28.9), (2.9, 28.9), (2.7, 29.5), (0, 29.7)], 48)), (CASE,), bev=0.08); CR.rotation_euler = (0, math.pi / 2, 0)


# 錶帶＋靠枕（世界座標：y 往後）
CY = 29.0
def strap_path():
    p = rrect_pts(0, 0, 17.0, 31.5, 13.0, 14)          # (y, z)
    return [(y + CY, z) for y, z in p]


def strap_fill(bm, hw=10.6, t=1.5, off=0.0):
    p = strap_path(); n = len(p); rows = []
    for i in range(n):
        a, b_ = Vector((*p[i - 1], 0)), Vector((*p[(i + 1) % n], 0)); d = (b_ - a).normalized(); nr = Vector((d.y, -d.x, 0))
        y, z = p[i]
        rows.append([bm.verts.new(q) for q in ((-hw, y + nr.x * off, z + nr.y * off), (hw, y + nr.x * off, z + nr.y * off), (hw, y + nr.x * (off + t), z + nr.y * (off + t)), (hw - 1.4, y + nr.x * (off + t + 0.35), z + nr.y * (off + t + 0.35)), (-hw + 1.4, y + nr.x * (off + t + 0.35), z + nr.y * (off + t + 0.35)), (-hw, y + nr.x * (off + t), z + nr.y * (off + t)))])
    for i in range(n):
        a, b_ = rows[i], rows[(i + 1) % n]
        for j in range(6):
            bm.faces.new((a[j], a[(j + 1) % 6], b_[(j + 1) % 6], b_[j]))


part("strap", strap_fill, (STRAPM,), None, 0.2, 0.7)


def stitch(bm):
    pts = catmull([(0, y, z) for y, z in strap_path()], 4); acc = 0.0
    c = Vector((0, CY, 0))
    for a, b_ in zip(pts, pts[1:]):
        acc += (b_ - a).length
        if acc > 2.2:
            acc = 0.0; d = (b_ - a).normalized(); nr = Vector((0, d.z, -d.y)); nr = nr if nr.dot(a - c) > 0 else -nr
            for sx in (-1, 1):
                q = a + nr * 1.9 + Vector((sx * 9.0, 0, 0))
                tube(bm, [q - d * 0.7, q + d * 0.7], 0.2, 8)


part("stitches", stitch, (THREAD,), None)
o = part("cushion", lambda bm: rbox(bm, CY, 0, 16.6, 31.2, 12.5, -17, 17, "X", 14), (CUSH,), None, 2.5, 0.8)

# ================= 時間：影片格 → 擺輪擺了幾次 τ =================
REAL = 4.0 / 24.0                                  # 4 Hz：每秒 8 拍
T0 = 0.30
TK = [(1, T0), (40, T0 + 39 * REAL), (58, 9.05), (74, 9.88), (84, 10.0), (96, 10.03), (148, 10.25), (204, 10.4846), (251, 10.5033), (257, 10.5145), (270, 10.5158), (298, 10.78), (311, 10.984), (327, 11.016), (345, 11.45), (372, T0 + 30 - 97 * REAL), (NF + 1, T0 + 30)]
TK = [tuple(t) for t in P.get("tk", TK)]
_tx, _ty = [t[0] for t in TK], [t[1] for t in TK]
_tm = pchip_slopes(_tx, _ty, end_zero=False); _tm[0] = _tm[1] = _tm[-1] = _tm[-2] = REAL


def tau_at(f):
    return pchip_eval(_tx, _ty, _tm, f)


# 一拍的輪角表（接觸算出來的，再限制放開後的最高轉速，看得到它「衝」過去）
DT, VMAX = 1e-4, 2000.0
BEAT = {}
for sg in (-1, 1):
    ps, Wt, _ = G.beat_table(sg)
    d_ = np.arange(-0.0156, 0.06, DT); th_ = G.AMP * np.sin(2 * np.pi * d_)
    raw = np.interp(np.clip((th_ / G.LIFT + 1) / 2, 0, 1), ps, Wt) - 0.05; lim = raw.copy()
    for i in range(1, len(lim)):
        lim[i] = min(raw[i], lim[i - 1] + VMAX * DT)
    BEAT[sg] = (d_, lim)


def mech(f):
    """θ（擺輪，逆時針度）、φ（叉）、W（擒縱輪順時針度）、n（最近的一拍）、d（離那一拍多遠）。全部由 τ 和接觸表決定。"""
    tau = tau_at(f); th = G.AMP * math.sin(2 * math.pi * tau); n = int(round(2 * tau)); d = tau - n / 2; sg = 1 if n % 2 == 0 else -1
    if abs(d) < 0.1 and abs(th) < G.LIFT:
        phi = G.fork_angle(th)
    else:
        phi = sg * G.PHI0 if d < 0 else -sg * G.PHI0
    d_, lim = BEAT[sg]
    return th, phi, float(np.interp(d, d_, lim)) + 12 * (n - (0 if sg > 0 else 1)), n, d


KB = 21                                                                      # 主拍（τ＝10.5）：放開右邊那顆紅寶石
make_wheel(int(round(((G.U_OUT - (BEAT[-1][1][0] + 12 * (KB - 1))) % 360) / 24)) % 15)

# ================= 提示：推力弧形箭頭、碰撞圈 =================
ARROWM = glow("arrow", (1.0, 0.97, 0.90), 1.0)
ARW = empty("arrow_r", (0, EY, 1.35), M)


def arrow_fill(bm):
    a0, a1, r_ = 205, 100, 2.25
    prism(bm, arc_pts(r_ + 0.27, a0, a1 + 14, 20) + [pol(r_ + 0.72, a1 + 14, 0)[:2], pol(r_, a1 - 12, 0)[:2], pol(r_ - 0.72, a1 + 14, 0)[:2]] + arc_pts(r_ - 0.27, a1 + 14, a0, 20), 0, 0.14)


OUTL = plastic("outline", (0.004, 0.005, 0.008), 0.9)


def arrow(name, fill, parent=None):
    """白箭頭＋深色描邊（同一個外形放大一圈墊在後面），放在哪都看得清楚。"""
    a = part(name, fill, (ARROWM,), parent)
    e = part(name + "_edge", fill, (OUTL,), parent)
    me_ = e.data; bm = bmesh.new(); bm.from_mesh(me_); bm.normal_update()
    mv = {}
    for v in bm.verts:
        n = Vector((0, 0, 0))
        for f in v.link_faces:
            if abs(f.normal.z) < 0.5:
                n += f.normal
        mv[v.index] = n / max(0.35, n.length_squared / 2) if n.length > 1e-6 else n
    for v in bm.verts:
        q = mv[v.index]; v.co += q * 0.10; v.co.z -= 0.10
    bm.to_mesh(me_); bm.free()
    return a, e


arrow("arrow", arrow_fill, ARW)
AR4 = empty("arrow4_r", (F4.location.x, F4.location.y, -1.7), M)


def arrow4_fill(bm):
    a0, a1, r_ = 118, 208, 3.6
    prism(bm, [pol(r_ - 0.3, a0, 0)[:2]] + arc_pts(r_ - 0.3, a0, a1 - 11, 20)[1:] + [pol(r_ - 0.8, a1 - 11, 0)[:2], pol(r_, a1 + 9, 0)[:2], pol(r_ + 0.8, a1 - 11, 0)[:2]] + arc_pts(r_ + 0.3, a1 - 11, a0, 20), 0, 0.14)


arrow("arrow4", arrow4_fill, AR4)
PSI = empty("push_bal_r", (0, 0, 0), M)
_ar = lambda bm: prism(bm, [(-0.24, -1.2), (0.24, -1.2), (0.24, 0.2), (0.72, 0.2), (0, 1.25), (-0.72, 0.2), (-0.24, 0.2)], 0, 0.12)
arrow("push_bal", _ar, PSI)
# 推力沿著藍叉往上傳：一串亮的小 V，從紅寶石座經過軸心到叉口
CHEV = [part(f"chev{i}", lambda bm: prism(bm, [(-0.30, -0.24), (0, 0.06), (0.30, -0.24), (0.30, 0.02), (0, 0.32), (-0.30, 0.02)], 0, 0.06), (ARROWM,), FORK) for i in range(4)]
_cp = [Vector((*rel(G.P(30, 6.9)), 0.44)), Vector((1.35, 0.05, 0.44)), Vector((0.0, 1.35, 0.44)), Vector((0.0, H_BOT - 0.35, 0.44))]
_cl = np.cumsum([0] + [(b_ - a).length for a, b_ in zip(_cp, _cp[1:])])


def chev_at(s):
    s = max(0.0, min(0.9999, s)) * _cl[-1]; i = int(np.searchsorted(_cl, s, side="right") - 1); i = min(i, len(_cp) - 2)
    d_ = _cp[i + 1] - _cp[i]; return _cp[i] + d_ * ((s - _cl[i]) / (_cl[i + 1] - _cl[i])), math.atan2(d_.y, d_.x) - math.pi / 2


# 被擋住的那一齒：蓋一層會亮的同形齒
CATCHM = tint("catch", (0.01, 0.50, 0.02), 0.3, 0.2); nodes_of(CATCHM)[3].inputs["Emission Color"].default_value = (0.02, 0.9, 0.03, 1)
_kc = int(round(((G.U_IN - (BEAT[-1][1][-1] + 12 * (KB - 1))) % 360) / 24)) % 15
_tc = [np.array(p) for p in G.tooth(_kc)]
part("catch_tooth", lambda bm: prism(bm, [tuple(p) for p in _tc], Z_W[0] - 0.02, Z_W[1] + 0.03), (CATCHM,), ESC, 0.05, 0.5)
HITM = glow("hit", (1.0, 0.93, 0.75), 2.6)
HIT = part("hit", lambda bm: loft(bm, [(0.94, 0), (1.0, 0), (1.0, 0.05), (0.94, 0.05)], 64), (HITM,))
RAYS = part("rays", lambda bm: [prism(bm, [pol(1.18, a - 3, 0)[:2], pol(1.75, a, 0)[:2], pol(1.18, a + 3, 0)[:2]], 0, 0.05) for a in range(0, 360, 45)], (HITM,))


def ramp(f, a, b):
    return ss((f - a) / max(1e-6, b - a))


def frame_of(tau):
    lo, hi = 1.0, float(NF + 1)
    for _ in range(40):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if tau_at(m) < tau else (lo, m)
    return lo


HITS = []                                         # 慢動作的三次「滴」：鎖住那一刻的影片格與位置（寶石鎖角，叉轉到底後）
for n in (KB - 1, KB, KB + 1):
    sg = 1 if n % 2 == 0 else -1; d_, lim = BEAT[sg]
    dl = float(d_[int(np.argmax(lim >= lim[-1] - 0.45))])
    sd = 1 if sg > 0 else -1                       # 放開左邊→鎖右邊；放開右邊→鎖左邊
    q = G.rot(G.stone(sd), G.PHI0 * (-1 if sd > 0 else 1), (0, G.EP))[0]
    HITS.append((frame_of(n / 2 + dl), (float(q[0]), float(q[1]) + EY)))
F_KICK = frame_of(KB / 2 - 0.0154)
STATS["hits_s"] = [round((h[0] - 1) / 24, 3) for h in HITS]; STATS["kick_s"] = round((F_KICK - 1) / 24, 3)
STATS["tick_frames"] = [round((frame_of(n / 2) - 1) / 24, 3) for n in range(1, 61)]

# ---------------- 桌面情境（背景，淺景深糊掉） ----------------
DZ = -33.0


def env(name, fill, mats, sa=0.6):
    return plain(name, fill, mats, None, sa, C_ENV)


DESK = wood("desk", (0.23, 0.115, 0.050), (0.13, 0.060, 0.026), 0.020, 0, 0.42)
env("desk", lambda bm: box(bm, (-900, -300, DZ - 20), (900, 420, DZ)), (DESK,))
wall = plastic("wall", (0.085, 0.120, 0.135), 0.85)
env("wall", lambda bm: box(bm, (-1500, 640, DZ - 400), (1500, 660, 1200)), (wall,))
# 筆記本：紙頁有橫線和手寫字
PAPER = new_mat("paper"); nt, N, L, b = nodes_of(PAPER); b.inputs["Roughness"].default_value = 0.8
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
md = N.new("ShaderNodeMath"); md.operation = "PINGPONG"; md.inputs[1].default_value = 4.0; L.new(sp.outputs["Y"], md.inputs[0])
lt = N.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = 0.22; L.new(md.outputs[0], lt.inputs[0])
mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(lt.outputs[0], mx.inputs["Factor"])
ca = [s for s in mx.inputs if s.type == "RGBA"]; ca[0].default_value = (0.70, 0.66, 0.56, 1); ca[1].default_value = (0.30, 0.42, 0.58, 1)
L.new(next(s for s in mx.outputs if s.type == "RGBA"), b.inputs["Base Color"])
COVER = plastic("cover", (0.30, 0.035, 0.025), 0.5)
env("nb_cover", lambda bm: rbox(bm, 0, 35, 118, 84, 5, DZ, DZ + 1.6, "Z"), (COVER,))
for sd in (-1, 1):
    def page(bm, sd=sd):
        xs = [2 + 112 * i / 90 for i in range(91)]
        top = [(sd * x, DZ + 1.7 + 7.5 * math.exp(-((x - 16) / 34) ** 2) * (1 - math.exp(-(x / 7) ** 2))) for x in xs]
        prism(bm, top + [(sd * 114, DZ + 1.65), (sd * 2, DZ + 1.65)], -46, 116, "Y")
    env(f"page{sd}", page, (PAPER,), 0.9)


def scribble(bm):
    r2 = random.Random(3)
    for ln in range(11):
        x, y = -104, 96 - 8 * ln * 1.0
        while x < -20 - r2.random() * 20:
            w_ = r2.uniform(7, 17); n = int(w_ / 0.8)
            pts = [(x + w_ * i / n, y + 1.7 * math.sin(i * 1.9 + ln) * r2.uniform(0.5, 1.1), DZ + 2.1 + 7.5 * math.exp(-((-(x + w_ * i / n) - 16) / 34) ** 2)) for i in range(n + 1)]
            tube(bm, catmull(pts, 3), 0.28, 6); x += w_ + 4


env("scribble", scribble, (INK,), 3.0)
# 馬克杯、筆筒、書、檯燈、盆栽
MUG = plastic("mug", (0.52, 0.17, 0.055), 0.28, 0.5)
env("mug", lambda bm: (loft(bm, [(33, DZ), (36, DZ + 2), (37, DZ + 80), (36, DZ + 82), (34.5, DZ + 81), (33.5, DZ + 6), (1, DZ + 5), (1, DZ)], 64), [tube(bm, catmull([(36, 0, DZ + 66), (54, 0, DZ + 66), (60, 0, DZ + 44), (52, 0, DZ + 22), (35, 0, DZ + 18)], 8), 4.4, 16)]), (MUG,)).location = (-118, 205, 0)
env("coffee", lambda bm: lathe(bm, [(0, DZ + 70), (34, DZ + 70), (34, DZ + 71), (0, DZ + 71)], 48), (plastic("coffee", (0.03, 0.012, 0.005), 0.1),)).location = (-118, 205, 0)
for i, (c_, h_) in enumerate((((0.05, 0.13, 0.20), 22), ((0.42, 0.29, 0.10), 16), ((0.28, 0.05, 0.05), 26), ((0.10, 0.20, 0.13), 19))):
    zz = DZ + sum((22, 16, 26, 19)[:i]); 
    o_ = env(f"book{i}", lambda bm: (rbox(bm, 0, 0, 95, 62, 2, zz, zz + 2.2, "Z"), rbox(bm, 0, 0, 95, 62, 2, zz + h_ - 2.4, zz + h_ - 0.2, "Z"), box(bm, (-94, 58, zz), (94, 62, zz + h_ - 0.2))), (plastic(f"bk{i}", c_, 0.55),)); o_.location = (150, 285, 0); o_.rotation_euler = (0, 0, math.radians((-8, 5, -3, 9)[i]))
    o_ = env(f"bookp{i}", lambda bm: box(bm, (-91, -58, zz + 2.3), (91, 57, zz + h_ - 2.5)), (plastic(f"bp{i}", (0.55, 0.50, 0.40), 0.9),)); o_.location = (150, 285, 0); o_.rotation_euler = (0, 0, math.radians((-8, 5, -3, 9)[i]))
LAMP = plastic("lamp", (0.03, 0.17, 0.15), 0.3, 0.5)
LR = empty("lampr", (-58, 400, 0))
plain("lamp_base", lambda bm: (lathe(bm, [(0, DZ), (52, DZ), (52, DZ + 6), (44, DZ + 11), (0, DZ + 12)], 48), tube(bm, [(0, 0, DZ + 8), (-46, 10, 130)], 3.4, 16), tube(bm, [(-46, 10, 130), (52, -30, 268)], 3.4, 16), tube(bm, [(-46, 2, 130), (-46, 18, 130)], 8, 24)), (LAMP,), LR, 0.6, C_ENV)
plain("lamp_shade", lambda bm: loft(bm, [(9, 40), (14, 38), (42, -26), (43, -28), (41, -28), (12.5, 35), (9, 37)], 56), (LAMP,), LR, 0.6, C_ENV).location = (62, -34, 262)
bpy.data.objects["lamp_shade"].rotation_euler = (math.radians(12), math.radians(-14), 0)
o_ = plain("bulb", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=17), (glow("bulb", (1.0, 0.62, 0.28), 9.0),), LR, 3.0, C_ENV); o_.location = (58, -36, 246)
POT = plastic("pot", (0.55, 0.27, 0.15), 0.8); LEAF = plastic("leaf", (0.045, 0.16, 0.045), 0.42, 0.2)
env("pot", lambda bm: loft(bm, [(1, DZ), (32, DZ), (42, DZ + 62), (45, DZ + 63), (45, DZ + 74), (41, DZ + 74), (38, DZ + 60), (1, DZ + 58)], 48), (POT,)).location = (75, 420, 0)


def leaves(bm):
    r2 = random.Random(5)
    for i in range(34):
        az, tilt, ln = i * 2.399, r2.uniform(0.25, 1.15), r2.uniform(80, 135)
        prev = None
        for j in range(11):
            t = j / 10; w_ = 15 * math.sin(math.pi * min(0.999, t * 0.93 + 0.04)) ** 0.8; bend = tilt + 0.9 * t * t
            rr, zz = ln * t * math.sin(bend * 0.75), ln * t * math.cos(bend * 0.75)
            cx, cy = math.cos(az), math.sin(az)
            row = [bm.verts.new((cx * rr - cy * q * w_, cy * rr + cx * q * w_, DZ + 60 + zz + abs(q) * w_ * 0.25)) for q in (-1, 0, 1)]
            if prev:
                for q in range(2):
                    bm.faces.new((prev[q], prev[q + 1], row[q + 1], row[q]))
            prev = row


env("leaves", leaves, (LEAF,), 1.0).location = (75, 420, 0)

# 光
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.55, 0.66, 0.85, 1); bg.inputs["Strength"].default_value = P.get("world_k", 0.28)
nt, N, L = world.node_tree, world.node_tree.nodes, world.node_tree.links
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
at = N.new("ShaderNodeMath"); at.operation = "ARCTAN2"; L.new(sp.outputs["X"], at.inputs[0]); L.new(sp.outputs["Y"], at.inputs[1])
mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -math.pi; mr.inputs["From Max"].default_value = math.pi; L.new(at.outputs[0], mr.inputs["Value"])
cr = N.new("ShaderNodeValToRGB"); el = cr.color_ramp.elements                # 0＝正後方（相機那邊）、0.25＝左、0.5＝正前、0.75＝右
el[0].position, el[0].color = 0.0, (0.72, 0.67, 0.60, 1); el[1].position, el[1].color = 1.0, (0.72, 0.67, 0.60, 1)
for p_, c_ in ((0.05, (0.45, 0.46, 0.50, 1)), (0.11, (3.4, 3.0, 2.5, 1)), (0.19, (3.4, 3.0, 2.5, 1)), (0.24, (0.12, 0.16, 0.24, 1)), (0.40, (0.30, 0.38, 0.52, 1)), (0.74, (0.12, 0.16, 0.24, 1)), (0.80, (1.5, 1.8, 2.3, 1)), (0.86, (1.5, 1.8, 2.3, 1)), (0.93, (0.35, 0.38, 0.45, 1))):
    e_ = el.new(p_); e_.color = c_
L.new(mr.outputs[0], cr.inputs["Fac"]); L.new(cr.outputs[0], bg.inputs["Color"])
LROOT = empty("lights")


def area(name, loc, aim_, size, power, col, parent=None):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc; ob.parent = parent
    ob.rotation_euler = (Vector(aim_) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    try:
        ld.use_shadow_jitter = True
    except Exception:
        pass
    stat("lights")
    return ob


area("key", (-120, -130, 100), (0, 0, 0), 50, P.get("key_w", 4.2e5), (1.0, 0.88, 0.72), LROOT)
area("fill", (130, -140, 0), (0, 0, 0), 100, P.get("fill_w", 1.2e5), (0.76, 0.87, 1.0), LROOT)
area("rim", (80, 90, 110), (0, 0, 0), 40, P.get("rim_w", 3.0e5), (1.0, 0.74, 0.46), LROOT)
area("room", (-60, 160, 330), (0, 260, DZ), 160, P.get("room_w", 1.5e6), (1.0, 0.78, 0.52))

area("inside", (-26, -70, 34), (0, 0, 0), 26, P.get("inside_w", 1.7e4), (1.0, 0.93, 0.82), LROOT)

# ================= 相機 =================
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 5000; cam.data.clip_start = 2.0
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
WIDE = ((-40, -126, 30), (0.6, 0, 2.6), 50)
LOCK = ((3.0, -31, 1.2), (0.2, 0, -1.7), 50)            # 主拍固定機位：衝擊釘在畫面高 22%、齒和寶石的接觸點在 66%
SHOTS = [(1, *WIDE), (22, (-34, -119, 28), (0.5, 0, 2.6), 50), (72, (-12, -68, 15), (0, 0, 2.2), 50), (106, (-7, -55, 8), (-0.4, 0, 0.4), 50),
         (152, (2.4, -33.5, 2.0), (0.1, 0, -1.55), 50), (198, *LOCK), (276, *LOCK),
         (314, (-5, -42, 6), (0, 0, 0.4), 50), (348, (-9, -58, 10), (0, 0, 1.2), 50), (396, (-13, -62, 14), (0, 0, 2.0), 50), (446, (-36, -121, 29), (0.5, 0, 2.6), 50), (NF + 1, *WIDE)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    ms_ = pchip_slopes(_SX, ys, end_zero=False)
    d0, d1 = (ys[1] - ys[0]) / (_SX[1] - _SX[0]), (ys[-1] - ys[-2]) / (_SX[-1] - _SX[-2])      # 循環：接點前後速度一樣
    ms_[0] = ms_[-1] = 2 * d0 * d1 / (d0 + d1) if d0 * d1 > 0 else 0.0
    CURVES.append((ys, ms_))
F_OPEN, F_CLOSE = (11, 60), (406, 452)
E_PIN, E_IN, E_OUT, E_AR = (nodes_of(m_)[3] for m_ in (GOLDPIN, RUBY_IN, RUBY_OUT, ARROWM))
E_BR, E_CA = nodes_of(BRASS)[3], nodes_of(CATCHM)[3]; E_BR.inputs["Emission Color"].default_value = (1.0, 0.55, 0.12, 1)
E_PIN.inputs["Emission Color"].default_value = (1.0, 0.55, 0.06, 1)
W_A, W_Z = mech(1)[2], mech(NF + 1)[2]


def pose(f):
    th, phi, W, n, d = mech(f)
    BAL.rotation_euler = (0, 0, math.radians(th)); FORK.rotation_euler = (0, 0, math.radians(phi)); ESC.rotation_euler = (0, 0, -math.radians(W)); F4.rotation_euler = (0, 0, math.radians(W / 16))
    return th, phi, W, n, d


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    th, phi, W, n, d = pose(f)
    HAIR.data.vertices.foreach_set("co", spring_co(math.radians(th)).astype(np.float32).ravel()); HAIR.data.update()
    k = ramp(f, *F_OPEN) * (1 - ramp(f, *F_CLOSE))
    DIAL.data.vertices.foreach_set("co", dial_co(k).astype(np.float32).ravel()); DIAL.data.update()
    r_ = R0 + (R1 - R0) * k; c_ = Vector((W0[0] + (W1[0] - W0[0]) * k, W0[1] + (W1[1] - W0[1]) * k, 0))
    for o_, p_ in IDX:
        s_ = ss(((p_ - c_).length - r_ - 1.6) / 1.6); o_.scale = (max(0.001, s_),) * 3; o_.hide_render = s_ < 0.02
    WIN.scale = (1, 1, 1 - ramp(k, 0.0, 0.03)) if k < 0.03 else (1, 1, 0.001); WIN.hide_render = k > 0.02
    h = ramp(f, 10, 16) * (1 - ramp(f, 448, 455))
    for m_ in (CANM, SECM, HANDM):
        nodes_of(m_)[3].inputs["Alpha"].default_value = 1 - h
    for o_ in HANDS.children_recursive:
        o_.hide_render = h > 0.98
    H_S.rotation_euler = (0, 0, math.radians(150) - math.radians((W - W_A) / 16 if f < 200 else (W - W_Z) / 16))
    slow = ramp(f, 80, 92) * (1 - ramp(f, 340, 356))
    ap = ramp(f, 88, 97) * (1 - ramp(f, 203, 211))
    ARW.rotation_euler = (0, 0, -math.radians(7 * math.sin(f * 0.26) + 3)); ARW.scale = (max(0.01, ap),) * 3
    for o_ in ARW.children:
        o_.hide_render = ap < 0.05
    E_AR.inputs["Emission Strength"].default_value = 0.75 + 0.25 * math.sin(f * 0.26)
    a4 = ramp(f, 82, 90) * (1 - ramp(f, 113, 120)); AR4.scale = (max(0.01, a4),) * 3; AR4.rotation_euler = (0, 0, math.radians(7 * math.sin(f * 0.26) + 3))
    wob = 0.10 * math.sin(f * 0.5)
    fl = math.exp(-((f - 221) / 5) ** 2)                                                            # 白齒開始推寶石：接觸的兩邊一起閃一下
    nodes_of(WTOOTH)[3].inputs["Emission Strength"].default_value = 0.9 * fl
    for i, o_ in enumerate(CHEV):                                                                   # 力沿藍叉往上走，只走一趟；經過軸心時藏起來
        s_ = (f - 224) / 22.0 - i * 0.075
        p_, a_ = chev_at(s_); o_.location = p_; o_.rotation_euler = (0, 0, a_)
        o_.hide_render = not (0.10 < s_ < 0.97) or (p_.x ** 2 + p_.y ** 2) < 1.45 ** 2
    pb = ramp(f, 238, 241) * (1 - ramp(f, 251, 254)); t_ = math.radians(th)                        # 叉口推衝擊釘
    PSI.location = (G.PIN_R * math.sin(t_) - 1.65 - wob, BY - G.PIN_R * math.cos(t_) + 0.05, 1.0); PSI.rotation_euler = (0, 0, math.radians(90)); PSI.scale = (max(0.01, 0.80 * pb),) * 3
    for r_e, v_ in ((AR4, a4), (PSI, pb)):
        for o_ in r_e.children:
            o_.hide_render = v_ < 0.05
    E_BR.inputs["Emission Strength"].default_value = 0.16 * ramp(f, 82, 96) * (1 - ramp(f, 134, 150))
    after = f - HITS[1][0]; caught = math.exp(-after / 18) * (1 - ramp(f, 285, 300)) if after >= 0 else 0.0
    E_CA.inputs["Emission Strength"].default_value = 0.55 * caught; bpy.data.objects["catch_tooth"].hide_render = caught < 0.03
    best = None
    for hf, pos in HITS:
        u = (f - hf) / 9.0
        if 0 <= u < 1:
            best = (u, pos)
    HIT.hide_render = RAYS.hide_render = best is None
    if best:
        u, pos = best; e_ = 1 - (1 - u) ** 3
        for o_, a, b_ in ((HIT, 0.75, 1.55), (RAYS, 0.62, 1.15)):
            o_.location = (*pos, 1.25); o_.scale = (a + (b_ - a) * e_,) * 2 + (1,)
        nodes_of(HITM)[3].inputs["Emission Strength"].default_value = 3.0 * (1 - u) ** 1.5
    kick = math.exp(-((f - F_KICK - 3) / 12) ** 2) if f > F_KICK else math.exp(-((f - F_KICK - 3) / 5) ** 2)
    E_PIN.inputs["Emission Strength"].default_value = 0.10 + 0.55 * kick * slow
    hold = ramp(f, 118, 136) * (1 - ramp(f, 226, 262)); E_OUT.inputs["Emission Strength"].default_value = 0.05 + 0.22 * hold + 0.5 * math.exp(-((f - 221) / 5) ** 2)
    E_IN.inputs["Emission Strength"].default_value = 0.05 + 0.5 * slow * max([math.exp(-max(0.0, f - HITS[1][0]) / 14) if f >= HITS[1][0] else 0.0])
    rl = 0.35 * ramp(f, 318, 345) * (1 - ramp(f, 398, 415))           # 回到真實速度：左右紅寶石輪流亮一下，跟著滴答
    if rl > 0.01:
        lit = math.exp(-max(0.0, d) / 0.07) if d > 0 else 0.0
        (E_OUT if n % 2 == 0 else E_IN).inputs["Emission Strength"].default_value += rl * lit
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    d_ = la - tt
    hk = P.get("shake", 0.0010) * d_.length * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20) * (1 - 0.85 * ramp(f, 185, 200) * (1 - ramp(f, 276, 292)))
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    if best:
        la = la + Vector((0.6, 0, 1.0)) * 0.0035 * d_.length * math.exp(-best[0] * 5) * math.sin(best[0] * 9 * 2.2)      # 撞擊的極小震動
    cam.location = la; tgt.location = tt; cam.data.lens = v[6]
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.aperture_fstop = P.get("fstop", 0.040) * (150 / d_.length) ** 1.15 * (1 - 0.62 * slow)
    LROOT.location = (0, 0, tt.z)


if P.get("check", True):          # 有沒有互相穿過：一拍的每個相位都量
    rep = {}
    names_ = ("escape_wheel", "stone_in", "stone_out", "fork_lever", "fork_seat_in", "fork_seat_out", "impulse_pin", "bank-1", "bank1", "bal_rim")
    pairs = (("escape_wheel", "stone_in"), ("escape_wheel", "stone_out"), ("escape_wheel", "fork_seat_in"), ("escape_wheel", "fork_seat_out"), ("escape_wheel", "fork_lever"), ("impulse_pin", "fork_lever"), ("fork_lever", "bank-1"), ("fork_lever", "bank1"))
    for f in list(np.arange(196, 292, 1.0)) + list(np.arange(300, 336, 1.0)):
        pose(f); bpy.context.view_layer.update()
        tr = {}
        for n_ in names_:
            m_ = bpy.data.objects[n_]; M_ = m_.matrix_world
            tr[n_] = BVHTree.FromPolygons([M_ @ v.co for v in m_.data.vertices], [tuple(p.vertices) for p in m_.data.polygons])
        for a, b_ in pairs:
            h_ = len(tr[a].overlap(tr[b_]))
            if h_:
                rep.setdefault(a + "/" + b_, []).append((float(f), h_))
    STATS["overlap"] = rep
    print("OVERLAP", {k_: (len(v_), v_[:3], v_[-1]) for k_, v_ in rep.items()})

if CLAY:
    clay = new_mat("clay"); nodes_of(clay)[3].inputs["Base Color"].default_value = (0.48, 0.48, 0.47, 1)
    for o in list(C_MAIN.objects) + list(C_ENV.objects):
        for sl_ in getattr(o, "material_slots", []):
            sl_.material = clay
bpy.app.handlers.frame_change_pre.clear()
bpy.app.handlers.frame_change_pre.append(update)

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
    r.motion_blur_shutter = P.get("shutter", 0.32 * 24 / P.get("out_fps", 24))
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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "watch_v2.blend"))
r.image_settings.file_format = "PNG"
if P.get("anim"):   # 60 格輸出：handler 照小數格算，見 _smooth.py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _smooth
    for i, t in _smooth.out_times(F0, F1, 24, P.get("out_fps", 24)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        _smooth.goto(sc, t, lerp=False)
        update(sc)                 # frame_set 到目前這格時不會觸發 handler（第 1 格會停在建場景時的狀態）
        r.filepath = path
        bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [NF - 20]):
        sc.frame_set(fr)
        update(sc)
        t0 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}{'_clay' if CLAY else ''}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")
