"""轉輪密碼鎖原理片：密碼錯一碼，保險箱為什麼打不開 （2026-12-28，頻道 B「Slicepedia」，20 秒循環版；how_pin_lock_v2 的續作）。
開場保險箱門關上、刻度盤開始轉；門板往上打開一個窗（切面亮橘），露出刻度盤後面的凸輪（金）和三片輪子（紅、綠、藍，沿軸拉開畫）。
顏色＝角色：刻度盤上的藍、綠、紅三角＝三個正確號碼，對應同色的輪子；白＝擋桿（fence）和槓桿；鋼＝鎖栓；深藍＝門栓架。
- 輪子不是關鍵格：刻度盤轉角是唯一輸入，每片輪子由前一片的凸塊「推到才動」算出來（simulate()），所以往左、往右、再往左的順序是真的。
- 擋桿高度由接觸算（lever_at()）：鼻子靠在凸輪邊緣，擋桿靠在輪緣，兩者容許的最低位置；三個缺口對齊才掉得下去，凸輪再把槓桿和鎖栓拉走。
- 來源：Matt Blaze, Safecracking for the Computer Scientist, 第 2 節（正常運作）；凸輪在輪組前面是該文提到的 Mosler 排法。
世界座標：門朝 -Y（相機那邊），1 單位約 1 cm。機構在 M 底下，本地 x 右、y 上、z 朝相機。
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
NF = 480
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


C_MAIN = bpy.data.collections.new("safe"); sc.collection.children.link(C_MAIN)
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


def tint(name, col, r_, met):
    m = plastic(name, col, r_); nodes_of(m)[3].inputs["Metallic"].default_value = met
    for q in m.node_tree.nodes:
        if q.type == "TEX_NOISE":
            q.inputs["Scale"].default_value = 0.35            # 大片、緩慢的粗糙度變化；細雜訊會讓金屬像斑點
    return m


FREQ = 24.0


def grain(m, lin=False, r0=0.27, r1=0.38, var=0.008):
    """拉絲：轉動零件繞著軸心一圈一圈（車床紋），槓桿沿長邊。粗糙度＋很淺的凹凸＋一點明暗，近景才像金屬。"""
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])

    def M_(op, a, c=None):
        n = N.new("ShaderNodeMath"); n.operation = op; L.new(a, n.inputs[0])
        if c is not None:
            L.new(c, n.inputs[1]) if hasattr(c, "links") else setattr(n.inputs[1], "default_value", c)
        return n.outputs[0]
    u = M_("MULTIPLY", sp.outputs[0], FREQ) if lin else M_("MULTIPLY", M_("SQRT", M_("ADD", M_("MULTIPLY", sp.outputs[0], sp.outputs[0]), M_("MULTIPLY", sp.outputs[1], sp.outputs[1]))), FREQ)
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


# ================= 材質 =================
ORANGE = (0.95, 0.17, 0.004)
C_RED, C_GREEN, C_BLUE = (0.62, 0.012, 0.012), (0.012, 0.34, 0.045), (0.014, 0.10, 0.66)
GOLD = tint("gold", (0.88, 0.56, 0.13), 0.26, 0.9)
BRASS = tint("brass", (0.70, 0.45, 0.14), 0.30, 0.9)
RED, GREEN, BLUE = tint("w_red", C_RED, 0.32, 0.45), tint("w_green", C_GREEN, 0.32, 0.45), tint("w_blue", C_BLUE, 0.32, 0.45)
STEEL = mt("steel", (0.80, 0.81, 0.84), 0.20, 0.32, 1.0, 0.03)
ARB = mt("arbor", (0.60, 0.61, 0.64), 0.30, 0.40, 1.0, 0.0)
WHITE = plastic("white", (0.90, 0.90, 0.87), 0.35)
BAR = tint("bar", (0.88, 0.88, 0.86), 0.28, 0.35)
EDGEP = mt("edge_plate", (0.30, 0.32, 0.36), 0.34, 0.46, 1.0, 0.05)
NAVY = tint("carrier", (0.045, 0.085, 0.16), 0.34, 0.7)
DARKP = mt("plate_dark", (0.10, 0.115, 0.14), 0.45, 0.58, 0.6, 0.0)
GATES = [plastic(f"gate_edge{i}", (1.0, 0.62, 0.02), 0.35) for i in range(4)]            # 3＝鎖栓尖端
for m_ in GATES:
    nodes_of(m_)[3].inputs["Emission Color"].default_value = (1.0, 0.55, 0.02, 1); nodes_of(m_)[3].inputs["Emission Strength"].default_value = 0.35
HOLE = plastic("holes", (0.02, 0.022, 0.028), 0.6)
DIALB = plastic("dial_black", (0.012, 0.013, 0.016), 0.30, 0.4)
CUT = glow("cut", ORANGE, 0.62); nodes_of(CUT)[3].inputs["Base Color"].default_value = (*[c * 0.25 for c in ORANGE], 1); nodes_of(CUT)[3].inputs["Specular IOR Level"].default_value = 0.0
INDEX = glow("index", (1.0, 0.95, 0.85), 0.9)
for m_ in (GOLD, BRASS, RED, GREEN, BLUE):
    grain(m_)
for m_ in (BAR, NAVY):
    grain(m_, True)
EDGE = {GOLD.name: tint("e_gold", (1.0, 0.76, 0.34), 0.16, 0.95), BRASS.name: tint("e_brass", (1.0, 0.76, 0.40), 0.2, 0.95),
        RED.name: tint("e_red", (1.0, 0.20, 0.16), 0.2, 0.6), GREEN.name: tint("e_green", (0.20, 0.80, 0.24), 0.2, 0.6), BLUE.name: tint("e_blue", (0.20, 0.42, 1.0), 0.2, 0.6),
        BAR.name: tint("e_bar", (1.0, 1.0, 0.98), 0.15, 0.5), NAVY.name: tint("e_navy", (0.25, 0.36, 0.55), 0.2, 0.8), STEEL.name: tint("e_steel", (0.95, 0.96, 1.0), 0.14, 1.0)}
for m_, c_ in ((RED, C_RED), (GREEN, C_GREEN), (BLUE, C_BLUE)):
    nodes_of(m_)[3].inputs["Emission Color"].default_value = (*c_, 1)


def hammered(name, col):
    """錘紋漆：保險箱外殼的細小鼓包，近看有光點、遠看是一整片深色。"""
    m = plastic(name, col, 0.44, 0.2); nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); vo = N.new("ShaderNodeTexVoronoi"); vo.feature = "SMOOTH_F1"; vo.inputs["Scale"].default_value = 2.6
    L.new(tc.outputs["Object"], vo.inputs["Vector"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.16; bp.inputs["Distance"].default_value = 0.10
    L.new(vo.outputs["Distance"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    return m


PAINT = hammered("safe_paint", (0.020, 0.085, 0.070))
E_PAINT = tint("e_paint", (0.10, 0.26, 0.22), 0.25, 0.3)
EDGE[PAINT.name] = E_PAINT
VELVET = plastic("velvet", (0.050, 0.006, 0.009), 0.95)

# ================= 階層：鉸鏈 → 門 → 機構（本地 z 朝相機） =================
HX, HY = 13.8, -0.5
HINGE = empty("hinge", (HX, HY, 0)); DOOR = empty("door", (-HX, -HY, 0), HINGE)
M = empty("mech", (0, 0, 0), DOOR); M.rotation_euler = (math.pi / 2, 0, 0)


def part(name, fill, mats, parent=M, bev=0.0, sa=0.6, coll=None):
    o = plain(name, fill, mats, parent, sa, coll)
    if bev:
        edge_bevel(o, bev)
        if mats[0].name in EDGE:
            o.data.materials.append(EDGE[mats[0].name]); o.modifiers["bv"].material = len(o.data.materials) - 1
    return o


def arc_pts(r, a0, a1, n=24, c=(0, 0)):
    return [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def cwp(r, a, z=0.0):
    """從正上方順時針 a 度的點（刻度盤的讀法）。"""
    return (r * math.sin(math.radians(a)), r * math.cos(math.radians(a)), z)


def screw(name, x, y, z, r_=0.42, ang=30, parent=M):
    part(name, lambda bm: lathe(bm, [(0, z - 0.1), (r_, z - 0.1), (r_, z + 0.16), (r_ - 0.08, z + 0.24), (0, z + 0.25)], 32, "Z", (x, y, 0)), (STEEL,), parent)
    o = part(name + "_slot", lambda bm: box(bm, (-r_ * 0.84, -0.06, z + 0.2), (r_ * 0.84, 0.06, z + 0.262)), (HOLE,), parent); o.location = (x, y, 0); o.rotation_euler = (0, 0, math.radians(ang))


# ================= 尺寸 =================
ZC, ZW = -4.5, (-5.95, -7.55, -9.15)                    # 凸輪、紅、綠、藍（紅最靠凸輪＝第三個號碼）
RC, RW = 2.3, 3.0
RN, RNOSE, VB = 1.50, 0.28, math.radians(38)         # 鼻子坐進 V 槽時的半徑、鼻尖圓角、V 半角
RROD, SLOT, SDEP = 0.22, 0.34, 1.32
PV = np.array((-4.2, 3.55)); NOSE = np.array((4.2, -0.955)); ROD = np.array((4.20, 0.24))
GATE_RHO = 405.0                                     # 凸輪槽轉到鼻子底下時的讀數（405 → 刻度 5）


def cam_loop():
    ap = RN - RNOSE / math.sin(VB); t = math.tan(VB)
    # 槽壁和輪緣的交點：x = (y - ap) t、x²+y² = RC²
    A, B, C = 1 + t * t, -2 * ap * t * t, ap * ap * t * t - RC * RC
    y = (-B + math.sqrt(B * B - 4 * A * C)) / (2 * A); x = (y - ap) * t; a = math.degrees(math.atan2(x, y))
    rim = [cwp(RC, a + (360 - 2 * a) * i / 150)[:2] for i in range(151)]
    return rim + [(-0.10 , ap + 0.10 / t), (0.10, ap + 0.10 / t)]


def wheel_loop():
    a = math.degrees(math.asin(SLOT / RW)); yb = RW - SDEP + SLOT
    return [cwp(RW, a + (360 - 2 * a) * i / 160)[:2] for i in range(161)] + [(-SLOT * math.cos(math.radians(q)), yb - SLOT * math.sin(math.radians(q))) for q in range(0, 181, 15)]


# ================= 時間：刻度盤讀數 ρ（往左轉＝增加），唯一的輸入 =================
N1, N2, N3, BAD = 531.0, 317.0, 468.0, 462.0         # 31（藍）→ 17（綠）→ 68（紅）；錯的是 62
R_END = 395.6
RK = [(1, 95.6), (24, 95.6), (49, 228.5), (92, 228.5), (160, N1), (166, N1), (211, N2), (217, N2), (250, BAD), (255, BAD), (274, GATE_RHO), (302, GATE_RHO), (320, N3), (325, N3), (340, 412.5), (348, 408.6), (358, 408.6), (375, R_END), (NF + 1, R_END)]
RK = [tuple(k) for k in P.get("rk", RK)]
_rx, _ry = [k[0] for k in RK], [k[1] for k in RK]; _rm = pchip_slopes(_rx, _ry)


def rho(f):
    return pchip_eval(_rx, _ry, _rm, f)


# 轉輪：每片只被前一片的凸塊推著走（角度都是順時針度數）
R_P = (1.70, 2.62, 2.62); PINR = 0.19
C_ = [math.degrees(2 * math.asin(PINR / r_)) + 1.2 for r_ in R_P]
DT = 0.1
TG = np.arange(60, NF + 1.01, DT)
CAMA = np.array([-3.6 * rho(f) for f in TG])
PIN_CAM = 3.6 * GATE_RHO + 180                        # 凸輪背面的凸塊（凸輪自己的座標），在槽的對面
PICK = P.get("pick", (26, 41, 31))                    # 開場時每片還要空轉幾格才被推到（起始位置本來就是亂的）


def simulate():
    drv = CAMA + PIN_CAM; tabs = []; offs = []
    for i in range(3):
        T = np.empty_like(drv); T[0] = drv[0] + 360 - C_[i] - 3.6 * PICK[i]
        for j in range(1, len(drv)):
            T[j] = min(max(T[j - 1], drv[j] + C_[i]), drv[j] + 360 - C_[i])
        tabs.append(T); q = (215, 205, 150)[i]
        j_ok = int((326 - TG[0]) / DT)               # 三個號碼都撥對的那一刻：缺口在正上方
        off = q - (T[j_ok] % 360); offs.append(off); drv = T + off
    return tabs, offs, j_ok


TABS, OFFS, J_OK = simulate()
WANG = [T - T[J_OK] for T in TABS]                    # 輪子轉角（0＝缺口在擋桿正下方）
WPARK = [0, 0, 0]


# ---- 槓桿：由接觸算 ----
def dense(lp, st=0.03):
    out = []
    for a, b_ in zip(lp, lp[1:] + lp[:1]):
        a, b_ = np.array(a), np.array(b_); n = max(1, int(np.linalg.norm(b_ - a) / st)); out += [a + (b_ - a) * i / n for i in range(n)]
    return np.array(out)


D_CAM, D_WH = dense(cam_loop()), dense(wheel_loop())
YB_ = RW - SDEP + SLOT


def rotcw(p, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a)); return np.array((p[0] * c + p[1] * s, -p[0] * s + p[1] * c))


def in_cam(p):
    ap = RN - RNOSE / math.sin(VB); return math.hypot(*p) < RC and not (p[1] > ap and abs(p[0]) < (p[1] - ap) * math.tan(VB))


def in_wheel(p):
    return math.hypot(*p) < RW and not (abs(p[0]) < SLOT and p[1] > YB_)


def lev(rel, al, dx=0.0):
    """槓桿往下轉 al（弧度）後，鼻尖或擋桿的位置。"""
    c, s = math.cos(al), math.sin(al); return np.array((PV[0] + dx + rel[0] * c + rel[1] * s, PV[1] - rel[0] * s + rel[1] * c))


def bad(al, cam_a, ws):
    p = rotcw(lev(NOSE, al), -cam_a)
    if in_cam(p) or np.min(np.hypot(*(D_CAM - p).T)) < RNOSE + 0.008:
        return True
    q = lev(ROD, al)
    for w in ws:
        p = rotcw(q, -w)
        if math.hypot(*p) < RW + RROD + 0.08 and (in_wheel(p) or np.min(np.hypot(*(D_WH - p).T)) < RROD + 0.015):
            return True
    return False


def seat(psi):
    """鼻子坐在 V 槽底、槽在順時針 psi 度：回傳 (al, dx)。"""
    x, y = (RN + 0.015) * math.sin(math.radians(psi)), (RN + 0.015) * math.cos(math.radians(psi)); lo, hi = 0.0, 0.5
    for _ in range(40):
        m = (lo + hi) / 2; lo, hi = (m, hi) if lev(NOSE, m)[1] > y else (lo, m)
    return lo, x - lev(NOSE, lo)[0]


ALP, DXS = np.zeros(len(TG)), np.zeros(len(TG))
_eng = False
for j, f in enumerate(TG):
    if f < 90 or f > 376:
        if f > 376:
            ALP[j], DXS[j] = ALP[j - 1], DXS[j - 1]
            for k in range(3):
                WANG[k][j] = WANG[k][j - 1]
        continue
    psi = CAMA[j] + 3.6 * GATE_RHO
    if f > 330 and psi > -20:
        a_, dx_ = seat(psi)
        if dx_ >= 0:
            ALP[j], DXS[j] = a_, dx_
            q = lev(ROD, a_, dx_); ra = math.degrees(math.atan2(q[0], q[1])); sl = math.degrees((SLOT - 0.05 - RROD) / math.hypot(*q))
            for k in range(3):                         # 擋桿在缺口裡往旁邊走，把三片輪子一起帶著轉一點
                WANG[k][j] = max(WANG[k][j], ra - sl)
            _eng = True
            continue
    ws = [WANG[k][j] for k in range(3)]; lo, hi = 0.0, 0.36
    if bad(0.0, CAMA[j] + 3.6 * GATE_RHO, ws):
        continue
    for _ in range(11):
        m = (lo + hi) / 2; lo, hi = (lo, m) if bad(m, CAMA[j] + 3.6 * GATE_RHO, ws) else (m, hi)
    ALP[j] = lo
for j in range(1, len(TG)):                            # 掉下去有速度上限（彈簧推，不是瞬移）；被頂起來立刻跟上
    ALP[j] = min(ALP[j], ALP[j - 1] + 0.035 * DT * 1.6)


def at(arr, f):
    return float(np.interp(f, TG, arr))


F_STUCK = next(f for f, a in zip(TG, ALP) if f > 256 and a > 0.05)
F_DROP = next(f for f, a in zip(TG, ALP) if f > 330 and a > 0.10)
F_PULL = next(f for f, a in zip(TG, DXS) if a > 0.12)
F_PICKS = [float(next(f for f, a, b_ in zip(TG[1:], W_[1:], W_[:-1]) if abs(a - b_) > 0.2)) for W_ in WANG]
STATS.update({"alpha_stuck": round(at(ALP, 295), 4), "alpha_open": round(float(ALP.max()), 4), "bolt_travel": round(float(DXS.max()), 3),
              "gate_off_wrong_deg": [round(at(W_, 295), 2) for W_ in WANG], "gate_off_right_deg": [round(at(W_, 330), 2) for W_ in WANG],
              "t_stuck": round((F_STUCK - 1) / 24, 2), "t_drop": round((F_DROP - 1) / 24, 2), "t_pull": round((F_PULL - 1) / 24, 2), "t_pick": [round((f - 1) / 24, 2) for f in F_PICKS]})
BT = STATS["bolt_travel"]

# ================= 刻度盤 =================
DSC = empty("dial_scale", (0, 0, 0.1), M); DSC.scale = (0.78,) * 3
DIAL = empty("dial_r", (0, 0, 0), DSC)
part("dial", lambda bm: lathe(bm, [(0, 0.9), (3.30, 0.9), (3.45, 1.05), (3.45, 1.62), (3.32, 1.78), (1.75, 1.90), (1.70, 1.9), (0, 1.9)], 160), (DIALB,), DIAL, 0, 0.35)
part("knob", lambda bm: prism(bm, [cwp(1.42 + 0.07 * math.cos(math.radians(a * 30)), a)[:2] for a in range(0, 360, 2)], 1.85, 3.3), (BRASS,), DIAL, 0.09, 0.9)
part("knob_cap", lambda bm: lathe(bm, [(0, 3.25), (1.22, 3.25), (1.22, 3.42), (1.08, 3.56), (0.9, 3.50), (0, 3.44)], 96), (GOLD,), DIAL, 0, 0.4)
part("knob_skirt", lambda bm: lathe(bm, [(0, 1.88), (1.72, 1.88), (1.70, 2.02), (1.55, 2.12), (0, 2.12)], 96), (BRASS,), DIAL, 0, 0.4)
_fz = lambda r_: 1.90 - 0.12 * (r_ - 1.75) / 1.57      # 盤面是很淺的圓錐


def tick(bm, n):
    r0 = 2.62 if n % 10 == 0 else 2.76 if n % 5 == 0 else 2.86; w = 0.040 if n % 10 == 0 else 0.026
    a = math.radians(n * 3.6); u, t = Vector((math.sin(a), math.cos(a), 0)), Vector((math.cos(a), -math.sin(a), 0))
    q = [bm.verts.new(u * r_ + t * s * w + Vector((0, 0, _fz(r_) + 0.022))) for r_, s in ((r0, -1), (r0, 1), (3.04, 1), (3.04, -1))]
    bm.faces.new(q)


part("ticks", lambda bm: [tick(bm, n) for n in range(100)], (WHITE,), DIAL)
for n in range(0, 100, 10):
    cu = bpy.data.curves.new(f"num{n}", "FONT"); cu.body = str(n); cu.size = 0.56; cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.offset = 0.012
    t_ = bpy.data.objects.new(f"num{n}_c", cu); sc.collection.objects.link(t_); me = bake(t_); bpy.data.objects.remove(t_)
    o = bpy.data.objects.new(f"num{n}", me); C_MAIN.objects.link(o); o.parent = DIAL; o.data.materials.clear(); o.data.materials.append(WHITE)
    o.location = cwp(2.20, n * 3.6, _fz(2.2) + 0.03); o.rotation_euler = (0, 0, -math.radians(n * 3.6))
MARKM = {}
for nm, n, col in (("red", 68, (1.0, 0.03, 0.02)), ("green", 17, (0.03, 0.85, 0.08)), ("blue", 31, (0.05, 0.25, 1.0))):
    MARKM[nm] = glow("mark_" + nm, col, 0.55)
    o = part("mark_" + nm, lambda bm: prism(bm, [(-0.21, 0), (0.21, 0), (0, 0.33)], 0, 0.05), (MARKM[nm],), DIAL)
    o.location = cwp(3.06, n * 3.6, _fz(3.2) + 0.02); o.rotation_euler = (0, 0, -math.radians(n * 3.6))
part("dial_ring", lambda bm: loft(bm, [(3.52, -0.1), (3.52, 1.55), (3.62, 1.68), (4.05, 1.62), (4.28, 1.25), (4.34, 0.0), (4.34, -0.1)], 160), (BRASS,), DSC, 0, 0.4)
part("index", lambda bm: prism(bm, [(-0.24, 4.14), (0, 3.60), (0.24, 4.14)], 1.60, 1.76), (INDEX,), DSC)

# ================= 凸輪與三片輪子 =================
CAM = empty("cam_r", (0, 0, 0), M)
part("spindle", lambda bm: lathe(bm, [(0, -11.9), (0.36, -11.9), (0.36, 1.0), (0, 1.0)], 48), (ARB,), CAM)
CO = part("cam", lambda bm: ring_cham(bm, cam_loop(), [circ(0.30, 28, cwp(1.25, a)[:2]) for a in (90, 180, 270)], ZC - 0.24, ZC + 0.24, 0.05), (GOLD, EDGE[GOLD.name]), CAM, 0, 0.5)
part("cam_hub", lambda bm: lathe(bm, [(0, ZC - 0.4), (0.78, ZC - 0.4), (0.78, ZC + 0.36), (0.66, ZC + 0.5), (0, ZC + 0.5)], 48), (GOLD,), CAM)
part("cam_key", lambda bm: box(bm, (-0.10, 0.2, ZC + 0.4), (0.10, 0.62, ZC + 0.56)), (STEEL,), CAM, 0.02)
PINM = mt("pins", (0.26, 0.27, 0.30), 0.30, 0.40, 1.0, 0.0)


def peg(name, r_, a, z0, z1, parent):
    return part(name, lambda bm: lathe(bm, [(0, z0), (PINR, z0), (PINR, z1), (0, z1)], 24, "Z", cwp(r_, a)), (PINM,), parent, 0.03)


peg("cam_pin", R_P[0], 180, ZC - 0.80, ZC - 0.2, CAM)
WH, WM = [], (RED, GREEN, BLUE)
for i, (nm, z_) in enumerate(zip(("red", "green", "blue"), ZW)):
    R_ = empty(f"wheel_{nm}_r", (0, 0, 0), M); WH.append(R_)
    holes = [list(reversed(circ(0.44, 32, cwp(1.42, a)[:2]))) for a in (60, 120, 180, 240, 300)]
    part(f"wheel_{nm}", lambda bm: ring_cham(bm, wheel_loop(), holes, z_ - 0.18, z_ + 0.18, 0.045), (WM[i], EDGE[WM[i].name]), R_, 0, 0.5)
    part(f"wheel_{nm}_hub", lambda bm: loft(bm, [(0.40, z_ - 0.42), (0.80, z_ - 0.42), (0.80, z_ + 0.36), (0.72, z_ + 0.42), (0.40, z_ + 0.42)], 48), (BRASS,), R_, 0, 0.5)
    part(f"wheel_{nm}_band", lambda bm: loft(bm, [(2.20, z_ + 0.17), (2.27, z_ + 0.17), (2.27, z_ + 0.20), (2.20, z_ + 0.20)], 96), (EDGE[WM[i].name],), R_, 0, 0.5)

    def liner(bm, z_=z_):                              # 缺口的白邊：一眼找得到「這片的缺口在哪」
        w = 0.15; si = SLOT - 0.035; inn = [(si * math.cos(math.radians(q)), YB_ - si * math.sin(math.radians(q))) for q in range(0, 181, 15)]
        out_ = [((SLOT + w) * math.cos(math.radians(q)), YB_ - (SLOT + w) * math.sin(math.radians(q))) for q in range(180, -1, -15)]
        yt = lambda x: math.sqrt(RW * RW - x * x) + 0.004
        prism(bm, [(si, yt(si))] + inn + [(-si, yt(si)), (-SLOT - w, yt(SLOT + w))] + out_ + [(SLOT + w, yt(SLOT + w))], z_ - 0.215, z_ + 0.215)
    part(f"gate_{nm}", liner, (GATES[i],), R_, 0, 0.5)
    ta = TABS[i][J_OK] % 360
    peg(f"tab_{nm}", R_P[i], ta, z_ + 0.15, z_ + (0.80 if i == 0 else 0.90), R_)
    if i < 2:
        peg(f"pin_{nm}", R_P[i + 1], ta + OFFS[i], z_ - 0.90, z_ - 0.15, R_)

# ================= 槓桿、擋桿、鎖栓、門栓架 =================
BOLT = empty("bolt_r", (0, 0, 0), M)
part("lock_bolt", lambda bm: rbox(bm, -5.95, 3.55, 2.38, 0.62, 0.10, -5.45, -4.80), (STEEL,), BOLT, 0.07)
part("bolt_tip", lambda bm: rbox(bm, -7.55, 3.55, 0.70, 0.655, 0.12, -5.47, -4.765), (GATES[3],), BOLT, 0.05)
LEV = empty("lever_r", (PV[0], PV[1], 0), BOLT)


def lever_loop():
    L_ = arc_pts(0.64, 90, 270, 18) + [(1.5, -0.40), (2.6, -0.22), (3.6, -0.13), (3.93, -0.46)]
    L_ += arc_pts(RNOSE, 190, 350, 14, tuple(NOSE)) + [(4.47, -0.50), (4.52, -0.32)] + arc_pts(0.50, -42, 95, 14, (4.22, 0.20)) + [(3.2, 0.50), (1.6, 0.45)]
    return L_


part("lever", lambda bm: prism(bm, lever_loop(), ZC - 0.21, ZC + 0.21), (BAR,), LEV, 0.055, 0.5)
part("fence", lambda bm: lathe(bm, [(0, ZW[2] - 0.55), (RROD - 0.05, ZW[2] - 0.55), (RROD, ZW[2] - 0.50), (RROD, ZC), (0, ZC)], 32, "Z", (ROD[0], ROD[1], 0)), (BAR,), LEV)
part("fence_nut", lambda bm: prism(bm, circ(0.30, 6, tuple(ROD)), ZC + 0.2, ZC + 0.36), (STEEL,), LEV, 0.03)
part("pivot_screw", lambda bm: lathe(bm, [(0, -5.0), (0.30, -5.0), (0.30, ZC + 0.24), (0.42, ZC + 0.24), (0.42, ZC + 0.42), (0.34, ZC + 0.50), (0, ZC + 0.51)], 40, "Z", (PV[0], PV[1], 0)), (STEEL,), BOLT)
part("pivot_slot", lambda bm: box(bm, (PV[0] - 0.33, PV[1] - 0.045, ZC + 0.47), (PV[0] + 0.33, PV[1] + 0.045, ZC + 0.522)), (HOLE,), BOLT)
part("spring", lambda bm: tube(bm, [(PV[0] - 1.35, PV[1] + 0.50, ZC + 0.30), (PV[0], PV[1] + 0.50, ZC + 0.30)] + [(PV[0] + 0.50 * math.sin(math.radians(q)), PV[1] + 0.50 * math.cos(math.radians(q)), ZC + 0.30 + 0.13 * q / 360) for q in range(12, 721, 12)] + [(PV[0] + 2.1, PV[1] + 0.50, ZC + 0.56), (PV[0] + 2.2, PV[1] + 0.50, ZC + 0.05)], 0.055, 10), (GOLD,), BOLT, 0, 1.2)
part("spring_post", lambda bm: cylZ(bm, -5.0, ZC + 0.42, 0.14, (PV[0] - 1.35, PV[1] + 0.36), 20), (STEEL,), BOLT)
part("guide", lambda bm: rbox(bm, -6.5, 3.55, 1.3, 0.95, 0.25, -12.0, -5.52), (DARKP,), M, 0.10)      # 鎖栓的底座和上下導軌
part("guide_rails", lambda bm: (box(bm, (-7.9, 4.22, -5.7), (-5.1, 4.62, -4.72)), box(bm, (-7.9, 2.48, -5.7), (-5.1, 2.88, -4.72))), (NAVY,), M, 0.06)
for i, (x_, y_) in enumerate(((-7.5, 4.42), (-5.5, 4.42), (-7.5, 2.68), (-5.5, 2.68))):
    screw(f"gscrew{i}", x_, y_, -4.72, 0.15, 30 + 50 * i)
CARR = empty("carrier_r", (0, 0, 0), M)
XC1 = -8.40                                           # 門栓架右緣：頂著鎖栓的尖端，所以把手轉不動
part("carrier", lambda bm: rbox(bm, XC1 - 0.75, 0, 0.75, 12.4, 0.2, -5.75, -4.55), (NAVY,), CARR, 0.09)
part("carrier_bolts", lambda bm: [cylX(bm, -14.9, XC1 - 0.9, 0.56, (y_, -5.15), 40) for y_ in (-9.6, 1.2, 9.6)], (STEEL,), CARR, 0.10)
part("carrier_rivets", lambda bm: [lathe(bm, [(0, -4.56), (0.24, -4.56), (0.22, -4.46), (0.12, -4.40), (0, -4.38)], 24, "Z", (XC1 - 0.75, y_, 0)) for y_ in (-9.6, -4, 1.2, 6.4, 9.6)], (GOLD,), CARR)

# ================= 門：會打開的面板、門箱 =================
XL, XR, ZTOP, DW, DH, TH = -11.3, 11.3, 12.7, 13.5, 15.0, 0.9
NCOL = 180
_xs = np.linspace(XL, XR, NCOL + 1)
_zb = np.sqrt(np.maximum(0, 3.62 ** 2 - _xs ** 2)); _zb = np.maximum(_zb, -0.6)
_e = np.minimum(_xs - XL, XR - _xs); _rc = 2.2
_zt = ZTOP - _rc + np.sqrt(np.maximum(0, _rc ** 2 - np.maximum(0, _rc - _e) ** 2))


def panel_co(k):
    zt = np.maximum(_zb, np.minimum(_zt, -0.6 + (ZTOP + 0.6) * k)); bv = 0.26 * min(1.0, k * 12)
    rows = ((np.full_like(_xs, DH), 0), (np.minimum(zt + bv, DH), 0), (zt, -bv), (zt, -TH), (_zb, -TH), (_zb, -bv), (_zb - bv, 0), (np.full_like(_xs, -DH), 0))
    return np.concatenate([np.stack((_xs, y_, np.full_like(_xs, z_)), 1) for y_, z_ in rows])


me = bpy.data.meshes.new("panel"); _n = NCOL + 1; _f, _mi = [], []
for r_, mi in ((0, 0), (1, 1), (2, 1), (4, 1), (5, 1), (6, 0)):
    for i in range(NCOL):
        _f.append((r_ * _n + i, (r_ + 1) * _n + i, (r_ + 1) * _n + i + 1, r_ * _n + i + 1)); _mi.append(mi)
for i, fl in ((0, 1), (NCOL, -1)):
    _f.append(tuple([q * _n + i for q in (2, 3, 4, 5)][::fl])); _mi.append(1)
me.from_pydata([tuple(p) for p in panel_co(1.0)], [], _f)
PANEL = bpy.data.objects.new("panel", me); C_MAIN.objects.link(PANEL); PANEL.parent = M; me.materials.append(PAINT); me.materials.append(CUT); me.polygons.foreach_set("material_index", _mi)
part("panel_l", lambda bm: box(bm, (-DW, -DH, -TH), (XL, DH, 0)), (PAINT,))
part("panel_r", lambda bm: box(bm, (XR, -DH, -TH), (DW, DH, 0)), (PAINT,))
part("panel_edge", lambda bm: (box(bm, (XL, DH - 0.12, -TH), (XR, DH - 0.004, -0.02)), box(bm, (XL, -DH + 0.004, -TH), (XR, -DH + 0.12, -0.02))), (E_PAINT,))


def frame_strip(bm, hw, hh, w, z0, z1, r_=0.8):
    ring_cham(bm, rrect_pts(0, 0, hw, hh, r_, 8), [rrect_pts(0, 0, hw - w, hh - w, r_ - w * 0.6, 8)], z0, z1, 0.05)


part("trim", lambda bm: frame_strip(bm, 13.15, 14.65, 0.34, 0.0, 0.16), (BRASS, EDGE[BRASS.name]), M, 0, 0.5)
part("rivets_door", lambda bm: [lathe(bm, [(0, -0.05), (0.26, -0.05), (0.25, 0.09), (0.15, 0.19), (0, 0.22)], 20, "Z", (x_, y_, 0)) for x_, y_ in [(s * 12.2, y_) for s in (-1, 1) for y_ in np.linspace(-13.6, 13.6, 10)] + [(x_, s * 13.6) for s in (-1, 1) for x_ in np.linspace(-9.5, 9.5, 8)]], (BRASS,))
ZB = -12.3
part("box_back", lambda bm: box(bm, (-12.0, -13.6, ZB), (12.0, 13.6, ZB + 0.4)), (DARKP,), M, 0.1)
part("box_walls", lambda bm: (box(bm, (-12.0, -13.6, ZB + 0.4), (-11.6, 13.6, -TH)), box(bm, (11.6, -13.6, ZB + 0.4), (12.0, 13.6, -TH)), box(bm, (-11.6, 13.2, ZB + 0.4), (11.6, 13.6, -TH)), box(bm, (-11.6, -13.6, ZB + 0.4), (11.6, -13.2, -TH))), (DARKP,), M)
part("bearing", lambda bm: loft(bm, [(0.42, ZB + 0.38), (2.0, ZB + 0.38), (2.0, ZB + 0.7), (1.8, ZB + 0.9), (1.0, ZB + 1.0), (0.9, ZB + 1.5), (0.42, ZB + 1.5)], 64), (BRASS,), M, 0, 0.4)
part("back_rings", lambda bm: [loft(bm, [(r_, ZB + 0.39), (r_ + 0.10, ZB + 0.39), (r_ + 0.10, ZB + 0.46), (r_, ZB + 0.46)], 96) for r_ in (3.6, 4.2, 4.8)], (NAVY,), M)
for i, (x, y) in enumerate(((3.0, 3.0), (-3.0, 3.0), (6.5, 6.5), (-3.2, 8.6), (3.4, 10.4), (-9.6, 11.6), (10.0, 1.5))):
    screw(f"bscrew{i}", x, y, ZB + 0.45, 0.42, 20 + 47 * i)
# 把手：三根輻、圓球
HND = empty("handle_r", (0, -8.9, 0), M)
part("handle_plate", lambda bm: lathe(bm, [(0, 0), (1.9, 0), (1.9, 0.3), (1.7, 0.5), (0, 0.5)], 72, "Z", (0, -8.9, 0)), (BRASS,), M, 0, 0.4)
part("handle_hub", lambda bm: lathe(bm, [(0, 0.4), (0.95, 0.4), (0.95, 1.7), (1.15, 1.9), (1.15, 2.5), (0.9, 2.8), (0, 2.95)], 64), (STEEL,), HND, 0, 0.5)
part("handle_spokes", lambda bm: [lathe(bm, [(0, 0.8), (0.34, 0.8), (0.26, 2.2), (0.30, 3.3), (0, 3.35)], 28, "X", (0, 0, 0), Matrix.Rotation(math.radians(a), 3, "Z")) for a in (90, 210, 330)], (STEEL,), HND, 0, 0.6).location = (0, 0, 2.2)
part("handle_balls", lambda bm: [bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=20, radius=0.62, matrix=Matrix.Translation(Vector((3.7 * math.cos(math.radians(a)), 3.7 * math.sin(math.radians(a)), 2.2)))) for a in (90, 210, 330)], (BRASS,), HND, 0, 3.0)

# ---- 提示：碰撞圈 ----
HITM = glow("hit", (1.0, 0.95, 0.88), 2.6)
HIT = part("hit", lambda bm: loft(bm, [(0.84, 0), (1.0, 0), (1.0, 0.05), (0.84, 0.05)], 64), (HITM,))
RAYS = part("rays", lambda bm: [prism(bm, [cwp(1.18, a - 6)[:2], cwp(1.60, a)[:2], cwp(1.18, a + 6)[:2]], 0, 0.05) for a in range(0, 360, 45)], (HITM,))

ARM_ = glow("arrow", (1.0, 0.97, 0.90), 1.2)
ARROW = part("pull_arrow", lambda bm: prism(bm, [(-1.5, -0.26), (0.3, -0.26), (0.3, -0.72), (1.5, 0), (0.3, 0.72), (0.3, 0.26), (-1.5, 0.26)], 0, 0.12), (ARM_,), M, 0.03)

# ================= 箱體（世界座標） =================
BW, BH, BD, WT = 16.6, 18.0, 28.0, 2.5


def env(name, fill, mats, bev=0.0, sa=0.6, parent=None):
    return part(name, fill, mats, parent, bev, sa, C_ENV)


env("body_l", lambda bm: box(bm, (-BW, 0, -BH), (-BW + WT, BD, BH)), (PAINT,), 0.35)
env("body_r", lambda bm: box(bm, (BW - WT, 0, -BH), (BW, BD, BH)), (PAINT,), 0.35)
env("body_t", lambda bm: box(bm, (-BW + WT - 0.3, 0.02, BH - WT), (BW - WT + 0.3, BD, BH - 0.02)), (PAINT,), 0.0)
env("body_b", lambda bm: box(bm, (-BW + WT - 0.3, 0.02, -BH + 0.02), (BW - WT + 0.3, BD, -BH + WT)), (PAINT,), 0.0)
env("body_back", lambda bm: box(bm, (-BW + WT - 0.3, BD - 1.2, -BH + WT - 0.3), (BW - WT + 0.3, BD - 0.1, BH - WT + 0.3)), (VELVET,), 0.0)
env("lining", lambda bm: (box(bm, (-BW + WT, 1, -BH + WT), (-BW + WT + 0.2, BD - 1.2, BH - WT)), box(bm, (BW - WT - 0.2, 1, -BH + WT), (BW - WT, BD - 1.2, BH - WT)), box(bm, (-14, 1, -BH + WT), (14, BD - 1.2, -BH + WT + 0.2))), (VELVET,))
env("shelf", lambda bm: box(bm, (-14.0, 13.4, 0.2), (14.0, BD - 1.2, 1.0)), (STEEL,), 0.08)
env("feet", lambda bm: [lathe(bm, [(0, -BH - 1.6), (1.6, -BH - 1.6), (1.9, -BH - 1.2), (1.6, -BH + 0.05), (0, -BH + 0.05)], 40, "Z", (sx * 14, y_, 0)) for sx in (-1, 1) for y_ in (3, 25)], (BRASS,))
env("hinges", lambda bm: [lathe(bm, [(0, z_ - 2.2), (0.55, z_ - 2.2), (0.72, z_ - 2.0), (0.72, z_ + 2.0), (0.55, z_ + 2.2), (0.3, z_ + 2.35), (0, z_ + 2.5)], 32, "Z", (HX + 0.75, HY - 0.35, 0)) for z_ in (-10, 10)], (BRASS,))
for sx in (-1, 1):
    for sz in (-1, 1):
        env(f"corner{sx}{sz}", lambda bm: (box(bm, (min(sx * 13.9, sx * 16.8), -0.18, min(sz * 16.0, sz * 18.2)), (max(sx * 13.9, sx * 16.8), 2.0, max(sz * 16.0, sz * 18.2)))), (BRASS,), 0.12)
GOLDBAR = tint("goldbar", (1.0, 0.58, 0.10), 0.22, 1.0)
nodes_of(GOLDBAR)[3].inputs["Emission Color"].default_value = (1.0, 0.45, 0.06, 1); nodes_of(GOLDBAR)[3].inputs["Emission Strength"].default_value = 0.05


def bar_(bm, x, y, z, ang=0.0, l=3.4, w=1.45, h=1.15):
    lo = [(-l, -w), (l, -w), (l, w), (-l, w)]; hi = [(p[0] * 0.90, p[1] * 0.74) for p in lo]; c, s = math.cos(ang), math.sin(ang)
    V = [[bm.verts.new((x + p[0] * c - p[1] * s, y + p[0] * s + p[1] * c, z + dz)) for p in q] for q, dz in ((lo, 0), (hi, h))]
    bm.faces.new(V[0][::-1]); bm.faces.new(V[1])
    for i in range(4):
        bm.faces.new((V[0][i], V[0][(i + 1) % 4], V[1][(i + 1) % 4], V[1][i]))


def pile(bm):
    for z0, rows in ((1.0, ((-7.2, 0.0, 7.2), (-7.2, 0.0, 7.2), (-3.6, 3.6), (0.0,))), (-BH + WT + 0.2, ((-7.2, 0.0, 7.2), (-7.2, 0.0, 7.2), (-7.2, 0.0, 7.2), (-3.6, 3.6)))):
        for r_, xs in enumerate(rows):
            for x in xs:
                for y_ in (17.0, 20.4, 23.6):
                    bar_(bm, x, y_, z0 + r_ * 1.17, rng.uniform(-0.03, 0.03))


env("goldbars", pile, (GOLDBAR,), 0.12, 0.5)
CASH = plastic("cash", (0.20, 0.30, 0.17), 0.8); BAND = plastic("band", (0.75, 0.62, 0.30), 0.7)
env("cash", lambda bm: [box(bm, (x_ - 1.5, 15.0, z_ + 0.02), (x_ + 1.5, 21.5, z_ + 0.9)) for x_ in (11.6,) for z_ in np.arange(1.0, 6.0, 0.95)] + [box(bm, (x_ - 1.5, 15.0, z_ + 0.02), (x_ + 1.5, 21.5, z_ + 0.9)) for x_ in (-11.9,) for z_ in np.arange(-15.3, -8.0, 0.95)], (CASH,), 0.05)

# ---------------- 房間（背景，淺景深糊掉） ----------------
DZ = -BH - 1.6
DESK = wood("desk", (0.27, 0.135, 0.058), (0.15, 0.070, 0.030), 0.10, 0, 0.42)
env("desk", lambda bm: box(bm, (-140, -34, DZ - 3.2), (140, 62, DZ)), (DESK,), 0.5)
env("cab_front", lambda bm: box(bm, (-140, -30, DZ - 60), (140, 62, DZ - 3.3)), (DESK,))
env("drawers", lambda bm: [rbox(bm, x_, DZ - 17, 22.5, 11.5, 1.0, -31.2, -29.9, "Y") for x_ in (-72, -24, 24, 72)], (DESK,), 0.4)
env("pulls", lambda bm: [lathe(bm, [(0, 0), (0.8, 0), (0.7, 1.4), (1.5, 2.2), (1.5, 2.8), (0, 3.2)], 32, "Y", (x_, 0, 0), None) for x_ in (0,)], (BRASS,)).hide_render = True
WALLM = plastic("wall", (0.045, 0.070, 0.080), 0.85)
env("wall", lambda bm: box(bm, (-260, 64, -120), (260, 66, 260)), (WALLM,))
env("moulding", lambda bm: [ring_poly(bm, rrect_pts(x_, 22, 27, 34, 0.5, 2), [list(reversed(rrect_pts(x_, 22, 25.4, 32.4, 0.4, 2)))], 0, 1.2) for x_ in (-66, 0, 66)], (WALLM,), 0.0).matrix_world = Matrix.Translation((0, 64, 0)) @ Matrix.Rotation(math.pi / 2, 4, "X")
PROP = empty("props", (0, 0, DZ))
LAMP = plastic("lamp", (0.62, 0.40, 0.12), 0.3, 0.5); nodes_of(LAMP)[3].inputs["Metallic"].default_value = 0.8
SHADE = glow("shade", (1.0, 0.62, 0.30), 1.5)
env("lamp_base", lambda bm: lathe(bm, [(0, DZ), (5.2, DZ), (5.2, DZ + 0.8), (2.0, DZ + 1.8), (1.0, DZ + 4), (2.6, DZ + 9), (1.0, DZ + 15), (0.6, DZ + 24), (0, DZ + 24)], 48, "Z", (33, 50, 0)), (LAMP,))
env("lamp_shade", lambda bm: loft(bm, [(5.0, DZ + 36), (9.5, DZ + 21), (9.2, DZ + 21), (4.7, DZ + 36)], 64, (33, 50)), (SHADE,))
for i, (c_, h_, t_) in enumerate((((0.35, 0.05, 0.05), 24, 3.4), ((0.05, 0.13, 0.22), 21, 2.6), ((0.46, 0.32, 0.10), 26, 4.0), ((0.09, 0.21, 0.13), 22, 3.0), ((0.30, 0.16, 0.08), 25, 3.2))):
    x0 = 25.5 + sum((3.4, 2.6, 4.0, 3.0, 3.2)[:i]) + i * 0.15
    env(f"book{i}", lambda bm: (box(bm, (x0, 24, DZ), (x0 + 0.35, 42, DZ + h_)), box(bm, (x0 + t_ - 0.35, 24, DZ), (x0 + t_, 42, DZ + h_)), box(bm, (x0, 24, DZ), (x0 + t_, 24.4, DZ + h_))), (plastic(f"bk{i}", c_, 0.5),), 0.12)
    env(f"bookp{i}", lambda bm: box(bm, (x0 + 0.36, 24.5, DZ + 0.4), (x0 + t_ - 0.36, 41.5, DZ + h_ - 0.4)), (plastic(f"bp{i}", (0.60, 0.54, 0.42), 0.9),))
    env(f"bookb{i}", lambda bm: [box(bm, (x0 - 0.02, 23.93, DZ + h_ * q), (x0 + t_ + 0.02, 24.05, DZ + h_ * q + 0.5)) for q in (0.15, 0.80)], (BRASS,))

# 光
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs["Strength"].default_value = P.get("world_k", 0.24)
nt, N, L = world.node_tree, world.node_tree.nodes, world.node_tree.links
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
an = N.new("ShaderNodeMath"); an.operation = "ARCTAN2"; L.new(sp.outputs["X"], an.inputs[0]); L.new(sp.outputs["Y"], an.inputs[1])
mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -math.pi; mr.inputs["From Max"].default_value = math.pi; L.new(an.outputs[0], mr.inputs["Value"])
cr = N.new("ShaderNodeValToRGB"); el = cr.color_ramp.elements                # 0＝正後方（相機那邊）、0.25＝左、0.5＝正前、0.75＝右
el[0].position, el[0].color = 0.0, (0.72, 0.67, 0.60, 1); el[1].position, el[1].color = 1.0, (0.72, 0.67, 0.60, 1)
for p_, c_ in ((0.05, (0.45, 0.46, 0.50, 1)), (0.11, (3.4, 3.0, 2.5, 1)), (0.19, (3.4, 3.0, 2.5, 1)), (0.24, (0.12, 0.16, 0.24, 1)), (0.40, (0.30, 0.38, 0.52, 1)), (0.74, (0.12, 0.16, 0.24, 1)), (0.80, (1.5, 1.8, 2.3, 1)), (0.86, (1.5, 1.8, 2.3, 1)), (0.93, (0.35, 0.38, 0.45, 1))):
    e_ = el.new(p_); e_.color = c_
L.new(mr.outputs[0], cr.inputs["Fac"]); L.new(cr.outputs[0], bg.inputs["Color"])


def area(name, loc, aim_, size, power, col, parent=None):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc; ob.parent = parent
    ob.rotation_euler = (Vector(aim_) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    try:
        ld.use_shadow_jitter = True
    except Exception:
        pass
    stat("lights"); return ob


area("key", (-60, -78, 70), (0, 2, 0), 34, P.get("key_w", 1.05e5), (1.0, 0.89, 0.75))
area("fill", (72, -80, 14), (0, 0, 0), 60, P.get("fill_w", 3.6e4), (0.76, 0.87, 1.0))
area("rim", (46, 40, 62), (0, 4, 4), 24, P.get("rim_w", 5.0e4), (1.0, 0.74, 0.46))
area("room", (-40, 20, 90), (0, 62, 0), 60, P.get("room_w", 9.0e4), (1.0, 0.78, 0.52))
FRM = env("picture", lambda bm: ring_cham(bm, rrect_pts(9, 38, 13, 10, 0.3, 2), [rrect_pts(9, 38, 11.4, 8.4, 0.2, 2)], 0, 1.4, 0.3), (BRASS, EDGE[BRASS.name])); FRM.matrix_world = Matrix.Translation((0, 63.8, 0)) @ Matrix.Rotation(math.pi / 2, 4, "X")
FR2 = env("canvas", lambda bm: rbox(bm, 9, 38, 11.5, 8.5, 0.1, 0.1, 0.3), (plastic("canvas", (0.16, 0.12, 0.07), 0.8),)); FR2.matrix_world = FRM.matrix_world.copy()
for q_, (c_, pts_) in enumerate((((0.62, 0.40, 0.20), [(-2.4, 29.6), (20.4, 29.6), (20.4, 46.4), (-2.4, 46.4)]),
                                ((0.16, 0.22, 0.24), [(-2.4, 29.6), (20.4, 29.6), (20.4, 38), (16, 41), (12.5, 38.5), (7, 43), (2, 38), (-2.4, 40)]),
                                ((0.07, 0.13, 0.08), [(-2.4, 29.6), (20.4, 29.6), (20.4, 35), (13, 36.5), (6, 33.5), (-2.4, 35.5)]))):
    o = env(f"paint{q_}", lambda bm: prism(bm, pts_, 0.31 + 0.1 * q_, 0.36 + 0.1 * q_), (plastic(f"paint{q_}", c_, 0.8),)); o.matrix_world = FRM.matrix_world.copy()
area("lampglow", (33, 47, DZ + 24), (33, 40, DZ), 8, P.get("lamp_w", 1.2e4), (1.0, 0.62, 0.30))
# 門側面：鋼護板、門栓出口的黃銅圈、螺絲
part("edge_plate", lambda bm: rbox(bm, 0, -5.6, 12.6, 3.6, 0.5, -12.16, -11.99, "X"), (EDGEP,), M, 0.05)
part("edge_rings", lambda bm: [loft(bm, [(0.80, 0), (1.25, 0), (1.18, 0.16), (0.80, 0.16)], 48, (0, 0)) for _ in (0,)], (BRASS,), M).hide_render = True
for y_ in (-9.6, 1.2, 9.6):
    o = part(f"edge_ring{y_}", lambda bm: loft(bm, [(0.62, 0), (1.10, 0), (1.02, 0.18), (0.62, 0.18)], 48), (BRASS,), M); o.location = (-12.15, y_, -5.15); o.rotation_euler = (0, -math.pi / 2, 0)
for y_, z_ in [(s * 11.6, z_) for s in (-1, 1) for z_ in (-2.8, -8.4)] + [(-4.2, -8.4), (5.4, -8.4), (-4.2, -2.8), (5.4, -2.8)]:
    o = part(f"edge_scr{y_}{z_}", lambda bm: lathe(bm, [(0, -0.05), (0.34, -0.05), (0.34, 0.08), (0.24, 0.15), (0, 0.16)], 28), (BRASS,), M); o.location = (-12.15, y_, z_); o.rotation_euler = (0, -math.pi / 2, 0)
L_IN = area("inside", (9, -13, 21), (0, 6, 1), 9, P.get("inside_w", 5.5e3), (1.0, 0.95, 0.86))
L_CAV = area("cavity", (6.5, 5.0, 11.5), (0, 7, 1), 5, P.get("cav_w", 1.6e3), (0.80, 0.90, 1.0))
L_VLT = area("vault", (-4, 14.2, 13.5), (0, 21, -4), 9, P.get("vault_w", 1.3e4), (1.0, 0.72, 0.36))
L_VL2 = area("vault2", (-5, 14.0, -0.8), (0, 21, -14), 8, P.get("vault_w", 1.3e4) * 0.7, (1.0, 0.72, 0.36))

# ================= 相機（方位、仰角、距離、目標） =================
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 900; cam.data.clip_start = 1.0; cam.data.lens = 70
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt); cam.data.dof.focus_object = tgt
sc.camera = cam
W_ = (-20, 9, 158, -0.6, 0, 0.6)
CL = (43, 36, 44, -1.3, 5.0, 1.6)
SHOTS = [(1, *W_), (44, -15, 9, 144, 0, 0, -1.0), (64, -4, 13, 118, -0.2, 0.6, 0.0), (100, 34, 35, 54, -0.8, 4.0, 1.2), (150, 39, 35.5, 48, -0.4, 4.4, 1.3), (200, 42, 36, 44, -0.8, 4.9, 1.6),
         (240, *CL), (374, *CL), (392, 18, 31, 62, -3.2, 4.0, 1.6), (412, -10, 14, 146, -0.4, 0, 0.0), (450, -24, 10, 152, -0.4, 0, 0.6), (NF + 1, *W_)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]; CURVES = []
for comp in range(6):
    ys = [s[1 + comp] for s in SHOTS]; ms_ = pchip_slopes(_SX, ys, end_zero=False)
    d0, d1 = (ys[1] - ys[0]) / (_SX[1] - _SX[0]), (ys[-1] - ys[-2]) / (_SX[-1] - _SX[-2])
    ms_[0] = ms_[-1] = 2 * d0 * d1 / (d0 + d1) if d0 * d1 > 0 else 0.0
    CURVES.append((ys, ms_))
F_OPEN, F_CLOSE = (60, 96), (392, 414)
DK = [(1, 17.0), (19, 0.0), (408, 0.0), (446, 74.0), (454, 72.0), (NF + 1, 17.0)]     # 門的開角
_dx, _dy = [k[0] for k in DK], [k[1] for k in DK]; _dm = pchip_slopes(_dx, _dy, end_zero=False); _dm[0] = _dm[-1] = -1.45; _dm[1] = _dm[2] = 0.0
EM = {k_: nodes_of(m_)[3].inputs["Emission Strength"] for k_, m_ in (("red", RED), ("green", GREEN), ("blue", BLUE), ("m_red", MARKM["red"]), ("m_green", MARKM["green"]), ("m_blue", MARKM["blue"]), ("hit", HITM))}


def bump_(f, a, b_, c=8):
    return ramp(f, a, a + c) * (1 - ramp(f, b_, b_ + c))


def pose(f):
    a = -3.6 * rho(f); DIAL.rotation_euler = (0, 0, -math.radians(a)); CAM.rotation_euler = (0, 0, -math.radians(a + 3.6 * GATE_RHO))      # 凸輪的槽在讀數 GATE_RHO 時朝上
    for i in range(3):
        WH[i].rotation_euler = (0, 0, -math.radians(at(WANG[i], f)))
    dx = at(DXS, f) if f >= 60 else BT * (1 - ramp(f, 24, 32))
    BOLT.location = (dx, 0, 0); g_ = f - F_STUCK - 2                              # 撞到紅輪邊緣：小彈兩下才停
    al = at(ALP, f) - (0.045 * math.exp(-g_ / 4.0) * abs(math.sin(g_ * 0.62)) if 0 <= g_ < 22 else 0.0); LEV.rotation_euler = (0, 0, -max(0.0, al))
    c = (1 - ramp(f, 19, 27)) if f < 60 else ramp(f, 380, 396)
    jig = 0.045 * (math.exp(-((f - 53) / 1.6) ** 2) + math.exp(-((f - 59) / 1.6) ** 2)) if f < 80 else 0.0
    CARR.location = ((c + jig) * (BT - 0.05), 0, 0); HND.rotation_euler = (0, 0, -math.radians(75 * c + 130 * jig))
    HINGE.rotation_euler = (0, 0, math.radians(max(0.0, pchip_eval(_dx, _dy, _dm, f))))
    return dx


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    pose(f)
    k = ramp(f, *F_OPEN) * (1 - ramp(f, *F_CLOSE))
    PANEL.data.vertices.foreach_set("co", panel_co(k).astype(np.float32).ravel()); PANEL.data.update()
    L_IN.data.energy = P.get("inside_w", 5.5e3) * k; L_CAV.data.energy = P.get("cav_w", 1.6e3) * k
    v = max(ramp(f, 400, 425), 1 - ramp(f, 8, 24)); L_VLT.data.energy = P.get("vault_w", 1.3e4) * v; L_VL2.data.energy = P.get("vault_w", 1.3e4) * 0.7 * v
    # 停在號碼上的那一片亮一下，刻度盤上同色的三角也亮
    for nm, i, a, b_ in (("blue", 2, 157, 176), ("green", 1, 208, 226), ("red", 0, 318, 334)):
        g = bump_(f, a, b_); EM[nm].default_value = 0.02 + 0.9 * g; EM["m_" + nm].default_value = 0.55 + 1.6 * g
    for i, a in enumerate((94, 100, 106)):                 # 三個缺口依序亮一下：先告訴觀眾看哪裡
        nodes_of(GATES[i])[3].inputs["Emission Strength"].default_value = 0.35 + 2.2 * bump_(f, a, a + 7, 5)
    nodes_of(GATES[3])[3].inputs["Emission Strength"].default_value = 0.35 + 1.3 * bump_(f, 356, 384, 6)
    q = bump_(f, 355, 377, 5); ARROW.hide_render = q < 0.03; ARROW.location = (-7.4 + 1.5 * ramp(f, 356, 380), 5.55, -4.6); ARROW.scale = (max(0.01, q),) * 3
    s_ = bump_(f, F_STUCK, 300, 4)
    nodes_of(GATES[0])[3].inputs["Emission Strength"].default_value += 2.0 * s_ * (0.5 + 0.5 * math.sin((f - F_STUCK) * 0.7)); EM["red"].default_value += 0.25 * s_ * (0.65 + 0.35 * math.sin((f - F_STUCK) * 0.7))
    u = (f - F_STUCK - 1.5) / 15.0
    HIT.hide_render = RAYS.hide_render = not (0 <= u < 1)
    if 0 <= u < 1:
        e_ = 1 - (1 - u) ** 3; q = lev(ROD, at(ALP, f))
        for o_, a, b_ in ((HIT, 0.38, 0.66), (RAYS, 0.36, 0.58)):
            o_.location = (q[0], q[1] - RROD, ZW[0] + 0.32); o_.scale = (a + (b_ - a) * e_,) * 2 + (1,)
        EM["hit"].default_value = 3.0 * (1 - u) ** 1.5
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    az, elv, D_ = math.radians(v[0]), math.radians(v[1]), v[2]; tt = Vector(v[3:6])
    la = tt + D_ * Vector((math.sin(az) * math.cos(elv), -math.cos(az) * math.cos(elv), math.sin(elv)))
    hk = P.get("shake", 0.0010) * D_ * ramp(f, 1, 20) * (1 - ramp(f, 440, NF)) * (1 - 0.8 * bump_(f, 225, 345, 14))
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    for f0, amp in ((19, 0.004), (F_STUCK, 0.0022), (F_DROP + 2, 0.0028)):
        if 0 <= f - f0 < 14:
            la = la + Vector((0.4, 0, 1.0)) * amp * D_ * math.exp(-(f - f0) / 3.0) * math.sin((f - f0) * 2.1)
    cam.location = la; tgt.location = tt; cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.aperture_fstop = P.get("fstop", 0.075) * (126 / D_) ** 1.25


def goto(f):
    sc.frame_set(int(f)); update(sc); bpy.context.view_layer.update()


bpy.app.driver_namespace["goto"] = goto

if P.get("check", True):          # 有沒有互相穿過
    rep = {}
    pairs = [("lever", "cam"), ("fence", "wheel_red"), ("fence", "wheel_green"), ("fence", "wheel_blue"), ("fence", "gate_red"), ("fence", "gate_green"), ("fence", "gate_blue"), ("lever", "wheel_red"), ("cam_pin", "tab_red"), ("fence", "tab_green"), ("fence", "tab_blue"), ("fence", "pin_red"), ("fence", "pin_green"), ("lever", "tab_red"), ("lever", "cam_pin"), ("pin_red", "tab_green"), ("pin_green", "tab_blue"), ("lock_bolt", "carrier"), ("lock_bolt", "wheel_red"), ("lever", "guide_rails"), ("lock_bolt", "guide_rails"), ("lock_bolt", "guide")]
    names_ = sorted({n_ for p_ in pairs for n_ in p_})
    for f in list(np.arange(95, 400, 1.0)):
        pose(f); bpy.context.view_layer.update(); tr = {}
        for n_ in names_:
            o_ = bpy.data.objects[n_]; M_ = o_.matrix_world
            tr[n_] = BVHTree.FromPolygons([M_ @ v.co for v in o_.data.vertices], [tuple(p.vertices) for p in o_.data.polygons])
        for a, b_ in pairs:
            h_ = len(tr[a].overlap(tr[b_]))
            if h_:
                rep.setdefault(a + "/" + b_, []).append((float(f), h_))
    STATS["overlap"] = {k_: [len(v_), v_[0], v_[-1]] for k_, v_ in rep.items()}
    print("OVERLAP", STATS["overlap"])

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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "safe.blend"))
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
