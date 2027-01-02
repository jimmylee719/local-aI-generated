"""千斤頂怎麼用一隻手舉起一台車（2027-01-02，頻道 B「Slicepedia」，20 秒循環格式）。
真實情境：傍晚路邊，戴手套的手搖著剪式千斤頂，車子一點一點升起來。一次一件事：
  1 千斤頂沿中線切開（切面亮橘）：螺桿轉一圈，金色螺帽沿螺紋靠近 4 公釐
  2 兩邊被拉近，菱形變窄就變高（白框＝原本的形狀）
  3 放手：車重想把菱形壓扁、把螺帽往外推，但螺紋太斜度太小，滑不回去
  4 一直搖：約 21 圈升 12 公分，前輪離地
  5 倒帶放下，接回第 1 格
機構照真實算：唯一的輸入是「轉了幾圈」N；兩個耳軸的距離＝起點−導程×N，臂長固定，高度用畢氏定理算；
螺桿是真的螺旋，螺帽的內螺紋和它同一條（轉角＝位置÷導程），下臂、上臂兩端的扇形齒互相咬合（錯半齒）。
簡化：導程 4 公釐、搖把半徑 13 公分、車子只是示意的掀背車；車身繞對側輪胎微微傾斜。單位公分；車頭朝 -X、觀眾在 -Y。
用法：Blender -b --factory-startup -noaudio -P world_how_car_jack.py -- params.json outdir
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


import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ORANGE = (0.95, 0.17, 0.004)
CLIPV = []


def clipx(m, cap=ORANGE, k_emit=0.62):
    """剖切（著色器）：切掉 x>vx 的近側半邊，切面亮橘。相機在 +X 那一側時才打開。"""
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
    vx = N.new("ShaderNodeValue"); vx.outputs[0].default_value = 900.0; CLIPV.append(vx)
    c = math_("GREATER_THAN", sp.outputs["X"], vx.outputs[0])
    ts = math_("DIVIDE", math_("SUBTRACT", vx.outputs[0], sp.outputs["X"]), math_("MAXIMUM", si.outputs["X"], 0.02))
    sc_ = N.new("ShaderNodeVectorMath"); sc_.operation = "SCALE"; L.new(g.outputs["Incoming"], sc_.inputs[0]); L.new(ts, sc_.inputs["Scale"])
    hit = N.new("ShaderNodeVectorMath"); hit.operation = "ADD"; L.new(g.outputs["Position"], hit.inputs[0]); L.new(sc_.outputs[0], hit.inputs[1])
    k = N.new("ShaderNodeBsdfPrincipled")
    k.inputs["Base Color"].default_value = (0, 0, 0, 1); k.inputs["Roughness"].default_value = 0.42
    k.inputs["Specular IOR Level"].default_value = 0.0
    k.inputs["Emission Color"].default_value = (*cap, 1)
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "DIAGONAL"
    wv.inputs["Scale"].default_value = 1.6; wv.inputs["Distortion"].default_value = 0.0
    L.new(hit.outputs[0], wv.inputs["Vector"])
    L.new(math_("MULTIPLY", math_("ADD", math_("MULTIPLY", wv.outputs["Fac"], 0.18), 0.90), k_emit), k.inputs["Emission Strength"])
    nn = N.new("ShaderNodeCombineXYZ"); nn.inputs[0].default_value = 1.0
    L.new(nn.outputs[0], k.inputs["Normal"])
    m1 = N.new("ShaderNodeMixShader"); L.new(g.outputs["Backfacing"], m1.inputs[0])
    L.new(b.outputs[0], m1.inputs[1]); L.new(k.outputs[0], m1.inputs[2])
    tr = N.new("ShaderNodeBsdfTransparent")
    m2 = N.new("ShaderNodeMixShader"); L.new(c, m2.inputs[0]); L.new(m1.outputs[0], m2.inputs[1]); L.new(tr.outputs[0], m2.inputs[2])
    L.new(m2.outputs[0], out.inputs["Surface"])
    for a, v in (("surface_render_method", "DITHERED"), ("use_transparent_shadow", True)):
        try:
            setattr(m, a, v)
        except Exception as ex:
            print("clip", a, ex)
    return m


def mt(name, col, r0, r1, met=1.0, grime=0.06, sc_=0.6):
    return metal(name, col, rough=(r0, r1), brush=1.0, scratch=0.02, metallic=met, grime=grime, scale=sc_)


def enamel(name, col, rough=0.30, coat=0.5, met=0.25, wear=0.35):
    """烤漆鐵件：粗糙度不均、低頻髒污、邊角掉漆露鐵（Bevel 節點當遮罩）。"""
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.9; nz.inputs["Detail"].default_value = 6
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.30, (*[c * 0.55 for c in col], 1); e[1].position, e[1].color = 0.68, (*col, 1)
    L.new(nz.outputs["Fac"], cr.inputs["Fac"])
    nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 5.0; nz2.inputs["Detail"].default_value = 8
    L.new(tc.outputs["Object"], nz2.inputs["Vector"])
    ch = N.new("ShaderNodeMapRange"); ch.inputs["From Min"].default_value = 0.76 - 0.06 * wear; ch.inputs["From Max"].default_value = 0.80
    L.new(nz2.outputs["Fac"], ch.inputs["Value"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(ch.outputs[0], mx.inputs["Factor"])
    ca = [s for s in mx.inputs if s.type == "RGBA"]; L.new(cr.outputs[0], ca[0]); ca[1].default_value = (0.42, 0.40, 0.38, 1)
    L.new(next(s for s in mx.outputs if s.type == "RGBA"), b.inputs["Base Color"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough * 0.7; mr.inputs["To Max"].default_value = rough * 1.5
    L.new(nz2.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs[0], b.inputs["Roughness"])
    mm = N.new("ShaderNodeMath"); mm.operation = "MAXIMUM"; mm.inputs[1].default_value = met; L.new(ch.outputs[0], mm.inputs[0]); L.new(mm.outputs[0], b.inputs["Metallic"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.06; bp.inputs["Distance"].default_value = 0.05
    L.new(nz2.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    try:
        b.inputs["Coat Weight"].default_value = coat
    except Exception:
        pass
    return m


def edge_bevel(ob, w, seg=2, ang=35):
    md = ob.modifiers.new("bv", "BEVEL"); md.width = w; md.segments = seg; md.limit_method = "ANGLE"; md.angle_limit = math.radians(ang)
    md.use_clamp_overlap = True
    wn = ob.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.keep_sharp = True
    return ob


def raw(name, V, F, mats, parent=None, sa=0.6, coll=None, mat_idx=None):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(map(float, v)) for v in V], [], [tuple(int(i) for i in f) for f in F])
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); (coll or C_MAIN).objects.link(ob); ob.parent = parent
    finish(ob, mats, sa)
    if mat_idx is not None:
        me.polygons.foreach_set("material_index", list(mat_idx))
    return ob


# ---------------- 材質 ----------------
JBLUE = clipx(enamel("jack_blue", (0.015, 0.16, 0.55), 0.30, 0.5))
JDARK = clipx(enamel("jack_dark", (0.045, 0.048, 0.055), 0.42, 0.2, 0.4, 0.6))
JBASE = enamel("jack_base", (0.045, 0.048, 0.055), 0.42, 0.2, 0.4, 0.6)
PINB = mt("pin_base", (0.80, 0.81, 0.84), 0.18, 0.30, 1.0, 0.04)
NUTM = clipx(mt("nut_gold", (1.0, 0.60, 0.12), 0.20, 0.32, 0.9, 0.03))
PINM = clipx(mt("pin_steel", (0.80, 0.81, 0.84), 0.18, 0.30, 1.0, 0.04))
ZINC = mt("zinc", (0.78, 0.80, 0.84), 0.16, 0.30, 1.0, 0.05)
WHITE = plastic("white", (0.92, 0.92, 0.88), 0.45)
BLACKP = plastic("black_plastic", (0.02, 0.021, 0.024), 0.55)
RUBBER = plastic("rubber", (0.018, 0.018, 0.020), 0.72)

# ---------------- 千斤頂尺寸（公分）與運動：唯一的輸入是「轉了幾圈」N ----------------
LEAD = 0.4                 # 螺桿導程：轉一圈，兩個耳軸靠近 4 公釐
L_ARM = 17.0               # 四支臂一樣長
B0 = 2.5                   # 底座、頂座上兩個樞軸各離中線多遠
ZB = 3.4                   # 底座樞軸高度
SADH = 2.3                 # 頂座樞軸到頂面
TOP0, TOP1 = 18.9, 30.9    # 頂面高度：剛碰到車、舉到最高
S0 = 3.0                   # 螺桿頭端到軸承耳軸中心
RC = 13.0                  # 搖把半徑
R_ROOT, R_DEPTH = 0.62, 0.18


def w_of_top(top):
    h = (top - SADH - ZB) / 2
    return B0 + math.sqrt(L_ARM ** 2 - h * h)


W0, W1 = w_of_top(TOP0), w_of_top(TOP1)
N_MAX = 2 * (W0 - W1) / LEAD
NKEY = [(1, 0.0), (56, 2.0), (100, 3.0), (170, 4.6), (250, 9.5), (258, 9.6), (312, 9.6), (332, 10.0), (425, N_MAX), (437, N_MAX), (463, 0.0), (NF + 1, 0.0)]
NKEY = [tuple(k) for k in P.get("nkey", NKEY)]
_NX, _NY = [k[0] for k in NKEY], [k[1] for k in NKEY]
_NM = pchip_slopes(_NX, _NY, end_zero=True)


def turns(f):
    return pchip_eval(_NX, _NY, _NM, f)


def state(f):
    n = turns(f)
    w = W0 - LEAD * n / 2
    h = math.sqrt(L_ARM ** 2 - (w - B0) ** 2)
    a = math.atan2(h, w - B0)
    top = ZB + 2 * h + SADH
    return n, w, h, a, top


STATS["turns_total"] = round(N_MAX, 2)
STATS["lift_cm"] = round(TOP1 - TOP0, 1)
STATS["hand_path_per_turn_cm"] = round(2 * math.pi * RC, 1)
STATS["lift_per_turn_mm_first_last"] = [round(10 * LEAD * (state(f)[1] - B0) / state(f)[2], 1) for f in (1, 425)]
print("JACK", STATS)

JACK = empty("jack")
LA = {}


def tooth(psi, psi0):
    t = ((psi - psi0) / 36.0 + 0.5) % 1.0
    return max(0.0, min(1.0, (0.21 - abs(t - 0.5)) / 0.09))


def plate_pts(gear_end, lo, hi, psi0, r_e=1.45):
    pts = []
    for end, (p0, p1) in enumerate(((90, 270), (-90, 90))):
        for psi in np.arange(p0, p1 + 0.01, 2.0):
            r = r_e
            if end == gear_end and lo <= psi <= hi:
                edge = min(1.0, (psi - lo) / 6.0, (hi - psi) / 6.0)
                r = r_e + ((2.10 - r_e) + 0.73 * tooth(psi, psi0)) * max(0.0, edge) ** 0.5
            q = math.radians(psi)
            pts.append(((L_ARM if end else 0.0) + r * math.cos(q), r * math.sin(q)))
    return pts


def arm(name, xo, gear, web_sign):
    pts = plate_pts(*gear)

    def fill(bm):
        for s in (-1, 1):
            prism(bm, pts, s * xo - 0.16, s * xo + 0.16, "X")
        v0, v1 = (1.13, 1.45) if web_sign > 0 else (-1.45, -1.13)
        box(bm, (-xo, 3.6, v0), (xo, L_ARM - 3.6, v1))
    ob = plain(name, fill, (JBLUE,), JACK, 0.5); edge_bevel(ob, 0.07, 2)
    return ob


LA["lo+"] = arm("arm_lo_r", 3.10, (0, 100, 200, 0.0), -1)
LA["lo-"] = arm("arm_lo_l", 3.10, (0, 160, 260, 18.0), +1)
LA["up+"] = arm("arm_up_r", 2.60, (1, -10, 80, 0.0), -1)
LA["up-"] = arm("arm_up_l", 2.60, (1, -80, 10, 18.0), +1)


def thread_r(y, th):
    t = (y / LEAD - th / (2 * math.pi)) % 1.0
    return R_ROOT + R_DEPTH * np.clip((1 - np.abs(2 * t - 1)) * 1.6 - 0.3, 0, 1)


# 螺桿：真的螺旋（轉一圈前進一個導程），一條白漆線看得出在轉
SCR = empty("screw_root", (0, 0, 0), JACK)
SLEN, SEG, PER = 44.0, 40, 16
ys = np.concatenate([np.linspace(0.2, 6.0, 8), np.arange(6.0 + LEAD / PER, SLEN, LEAD / PER)])
th = 2 * np.pi * np.arange(SEG) / SEG
YY, TT = np.meshgrid(ys, th, indexing="ij")
RR = np.where(YY < 6.0, 0.80, thread_r(YY, TT))
V = np.stack([RR * np.cos(TT), YY, RR * np.sin(TT)], -1).reshape(-1, 3)
F, MI = [], []
for i in range(len(ys) - 1):
    for j in range(SEG):
        F.append((i * SEG + j, i * SEG + (j + 1) % SEG, (i + 1) * SEG + (j + 1) % SEG, (i + 1) * SEG + j)); MI.append(1 if j < 3 else 0)
F += [tuple(range(SEG)), tuple((len(ys) - 1) * SEG + j for j in range(SEG))]; MI += [0, 0]
raw("screw", V, F, (ZINC, WHITE), SCR, 1.2, mat_idx=MI)
plain("screw_head", lambda bm: (lathe(bm, [(0, -0.6), (1.05, -0.6), (1.2, -0.45), (1.2, 0.2), (1.45, 0.25), (1.45, 0.78), (0.8, 0.8), (0, 0.8)], 6, "Y"),
                                lathe(bm, [(0, SLEN - 0.02), (0.62, SLEN - 0.02), (0.5, SLEN + 0.35), (0, SLEN + 0.35)], 24, "Y")), (ZINC,), SCR, 0.5)


def torus_fill(bm, c, R, r, n=40, m=14):
    rings = [[bm.verts.new((c[0] + 0.0 + r * math.sin(2 * math.pi * j / m) * 1.0, c[1] + (R + r * math.cos(2 * math.pi * j / m)) * math.cos(2 * math.pi * i / n),
                            c[2] + (R + r * math.cos(2 * math.pi * j / m)) * math.sin(2 * math.pi * i / n))) for j in range(m)] for i in range(n)]
    for i in range(n):
        a, b_ = rings[i], rings[(i + 1) % n]
        for j in range(m):
            bm.faces.new((a[j], a[(j + 1) % m], b_[(j + 1) % m], b_[j]))


plain("screw_eye", lambda bm: torus_fill(bm, (0, -1.75, 0), 1.45, 0.36), (ZINC,), SCR, 1.2)
CRANKM = mt("crank_steel", (0.30, 0.31, 0.33), 0.28, 0.45, 1.0, 0.10)
plain("crank", lambda bm: (tube(bm, catmull([(1.3, -1.75, 0), (0.2, -1.75, 0), (-0.75, -1.9, 0), (-1.2, -2.9, 0), (-0.85, -4.4, 0), (0, -6.2, 0), (0, -9, 0)], 6), 0.33, 14),
                           tube(bm, [(0, -8.8, 0), (0, -34.0, 0), (0, -35.2, 0), (RC * 0.5, -37.0, 0), (RC, -38.8, 0), (RC, -40.0, 0), (RC, -53.5, 0)], 0.58, 16)), (CRANKM,), SCR, 1.0)
plain("grip", lambda bm: lathe(bm, [(0, -53.0), (1.35, -53.0), (1.55, -52.6), (1.55, -41.4), (1.35, -41.0), (0, -41.0)], 28, "Y", (RC, 0, 0)), (BLACKP,), SCR, 0.6)
plain("grip_cap", lambda bm: lathe(bm, [(0, -54.3), (0.9, -54.3), (1.1, -54.0), (1.1, -53.0), (0, -53.0)], 20, "Y", (RC, 0, 0)), (ZINC,), SCR, 0.6)
GRIP_L = Vector((RC, -47.0, 0))


def trunnion(name, threaded, mat, parent):
    """耳軸塊：外面是圓角方塊、裡面一個孔（螺帽那顆是真的內螺紋，和螺桿同一條螺旋）。"""
    ny, sg = 177, 48
    yy = np.linspace(-2.2, 2.2, ny); tt = 2 * np.pi * np.arange(sg) / sg
    Y2, T2 = np.meshgrid(yy, tt, indexing="ij")
    rin = thread_r(Y2, T2) + 0.035 if threaded else np.full_like(Y2, 0.86)
    rout = (np.abs(np.cos(T2) / 2.1) ** 6 + np.abs(np.sin(T2) / 1.7) ** 6) ** (-1 / 6)
    edge = np.clip((2.2 - np.abs(Y2)) / 0.18, 0, 1) ** 0.5
    rout = rout - 0.16 * (1 - edge)
    Vi = np.stack([rin * np.cos(T2), Y2, rin * np.sin(T2)], -1).reshape(-1, 3)
    Vo = np.stack([rout * np.cos(T2), Y2, rout * np.sin(T2)], -1).reshape(-1, 3)
    n = ny * sg; F = []
    for i in range(ny - 1):
        for j in range(sg):
            a, b_, c, d = i * sg + j, i * sg + (j + 1) % sg, (i + 1) * sg + (j + 1) % sg, (i + 1) * sg + j
            F.append((a, b_, c, d)); F.append((n + a, n + d, n + c, n + b_))
    for i in (0, ny - 1):
        for j in range(sg):
            a, b_ = i * sg + j, i * sg + (j + 1) % sg
            F.append((a, b_, n + b_, n + a))
    ob = raw(name, np.concatenate([Vi, Vo]), F, (mat,), parent, 0.7)
    return ob


TR_N = empty("tr_nut", (0, 0, 0), JACK); TR_B = empty("tr_bear", (0, 0, 0), JACK)
trunnion("nut", True, NUTM, TR_N)
trunnion("bearing", False, JBLUE, TR_B)
for nm_, par in (("nut", TR_N), ("bear", TR_B)):
    plain(f"{nm_}_pins", lambda bm: [(lathe(bm, [(0, s * 1.95), (0.72, s * 1.95), (0.72, s * 3.42), (0, s * 3.42)][::s], 24, "X"),
                                       lathe(bm, [(0, s * 3.30), (1.02, s * 3.30), (1.02, s * 3.50), (0.8, s * 3.62), (0, s * 3.62)][::s], 6, "X")) for s in (-1, 1)], (PINM,), par, 0.5)


def ring_y(bm, prof, seg=32):
    """封閉外形 [(r, y)...] 繞 Y 轉一圈（空心零件）。"""
    R = [[bm.verts.new((r * math.cos(2 * math.pi * k / seg), y, r * math.sin(2 * math.pi * k / seg))) for k in range(seg)] for r, y in prof]
    for i in range(len(R)):
        a, b_ = R[i], R[(i + 1) % len(R)]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b_[(k + 1) % seg], b_[k]))



# 底座：底板＋兩片耳板＋樞軸銷；頂座：有溝槽的鞍座（卡住車底的焊邊）
BASE = empty("base", (0, 0, 0), JACK)
ob = plain("base_plate", lambda bm: (rbox(bm, 0, 0, 6.2, 11.5, 1.6, 0.0, 0.42, "Z"),
                                     [box(bm, (s * 3.42, -5.6, 0.40), (s * 3.42 + s * 0.3, 5.6, 5.2)) for s in (-1, 1)],
                                     [box(bm, (-5.2, y_ - 0.25, 0.40), (5.2, y_ + 0.25, 0.75)) for y_ in (-8.5, 8.5)]), (JBASE,), BASE, 0.5); edge_bevel(ob, 0.10, 2)
plain("base_pins", lambda bm: [(lathe(bm, [(0, -3.95), (0.62, -3.95), (0.62, 3.95), (0, 3.95)], 20, "X", (0, y_, ZB)),
                                [lathe(bm, [(0, s * 3.74), (0.95, s * 3.74), (0.95, s * 3.92), (0.7, s * 4.05), (0, s * 4.05)][::s], 6, "X", (0, y_, ZB)) for s in (-1, 1)]) for y_ in (-B0, B0)], (PINB,), BASE, 0.5)
SAD = empty("saddle_root", (0, 0, 0), JACK)
ob = plain("saddle", lambda bm: (box(bm, (-2.28, -4.4, -1.15), (2.28, 4.4, SADH - 0.9)),
                                 [box(bm, (-2.28, s * 0.42, SADH - 0.9), (2.28, s * 4.4, SADH)) for s in (-1, 1)],
                                 [box(bm, (-2.28, s * 4.4, SADH - 0.4), (2.28, s * 5.3, SADH)) for s in (-1, 1)]), (JDARK,), SAD, 0.5); edge_bevel(ob, 0.10, 2)
plain("saddle_pins", lambda bm: [(lathe(bm, [(0, -3.05), (0.6, -3.05), (0.6, 3.05), (0, 3.05)], 20, "X", (0, y_, 0)),
                                  [lathe(bm, [(0, s * 2.80), (0.92, s * 2.80), (0.92, s * 2.98), (0.7, s * 3.10), (0, s * 3.10)][::s], 6, "X", (0, y_, 0)) for s in (-1, 1)]) for y_ in (-B0, B0)], (PINM,), SAD, 0.5)


def pose_jack(f):
    n, w, h, a, top = state(f)
    zt = ZB + h
    LA["lo+"].location = (0, B0, ZB); LA["lo+"].rotation_euler = (a, 0, 0)
    LA["lo-"].location = (0, -B0, ZB); LA["lo-"].rotation_euler = (math.pi - a, 0, 0)
    LA["up+"].location = (0, w, zt); LA["up+"].rotation_euler = (math.pi - a, 0, 0)
    LA["up-"].location = (0, -w, zt); LA["up-"].rotation_euler = (a, 0, 0)
    TR_N.location = (0, w, zt); TR_B.location = (0, -w, zt)
    ysc = -w - S0
    phi = 2 * math.pi * (2 * w + S0) / LEAD
    SCR.location = (0, ysc, zt); SCR.rotation_euler = (0, phi, 0)
    SAD.location = (0, 0, ZB + 2 * h)
    return n, w, h, a, top, zt, ysc, phi


# ---------------- 手套和袖子（操作的人在鏡頭外） ----------------
GLOVE_M = plastic("glove", (0.36, 0.20, 0.07), 0.7)
SLEEVE_M = plastic("sleeve", (0.03, 0.05, 0.11), 0.8)
CUFF_M = plastic("cuff", (0.55, 0.52, 0.45), 0.7)
GLOVE = empty("glove_root")


def arc_tube(bm, y, a0, a1, R, r, n=14):
    tube(bm, [(R * math.sin(math.radians(a0 + (a1 - a0) * i / n)), y + 0.5 * i / n, R * math.cos(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)], r, 12)


def glove_fill(bm):
    for y_ in (-4.1, -1.55, 1.0, 3.55):
        arc_tube(bm, y_, 35, 325, 2.45, 1.05)
    arc_tube(bm, 5.4, -110, 75, 2.5, 1.25)
    rbox(bm, 0, 0.4, 3.7, 6.0, 2.3, 1.7, 5.6, "Z", 8)
    for y_ in (-4.1, -1.55, 1.0, 3.55):
        v = bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=1.35)["verts"]
        bmesh.ops.translate(bm, vec=Vector((1.6, y_ + 0.2, 4.5)), verts=v)


ob = plain("glove", glove_fill, (GLOVE_M,), GLOVE, 1.2)
FORE = plain("forearm", lambda bm: lathe(bm, [(0, 0), (4.0, 0), (4.3, 0.03), (5.0, 0.5), (5.7, 1.0), (0, 1.0)], 32), (SLEEVE_M,), None, 0.9)
CUFF = plain("cuff", lambda bm: lathe(bm, [(0, 0), (4.1, 0), (4.5, 0.25), (4.5, 0.75), (4.1, 1.0), (0, 1.0)], 28), (CUFF_M,), None, 0.9)
ELBOW0 = Vector((-44, -92, 19))


def aim(ob_, a, b_, up=Vector((0, 0, 1))):
    a, b_ = Vector(a), Vector(b_); d = (b_ - a).normalized()
    x = up.cross(d); x = x.normalized() if x.length > 1e-3 else Vector((1, 0, 0)); y = d.cross(x)
    m = Matrix((x, y, d)).transposed(); ob_.rotation_euler = m.to_euler(); ob_.location = a


def pose_hand(zt, ysc, phi):
    g = Vector((0, ysc, zt)) + Matrix.Rotation(phi, 3, "Y") @ GRIP_L
    el = ELBOW0 + Vector((g.x * 0.25, 0, (g.z - 12) * 0.3))
    e = el - g; p = Vector((e.x, 0, e.z)).normalized()
    yv = Vector((0, 1, 0)); xv = yv.cross(p)
    M = Matrix((xv, yv, p)).transposed().to_4x4(); M.translation = g
    GLOVE.matrix_world = M
    wr = g + p * 4.6
    aim(CUFF, wr, el); CUFF.scale = (1, 1, 5.0)
    aim(FORE, wr + (el - wr).normalized() * 3.5, el); FORE.scale = (1, 1, (el - wr).length + 6)


# ---------------- 車子（簡化的掀背車；車頭朝 -X，觀眾在 -Y） ----------------
CARB = empty("car_body")
PAINT = new_mat("car_paint"); nt, N, L, b = nodes_of(PAINT)
b.inputs["Base Color"].default_value = (0.50, 0.53, 0.57, 1); b.inputs["Metallic"].default_value = 0.65; b.inputs["Roughness"].default_value = 0.28
try:
    b.inputs["Coat Weight"].default_value = 1.0; b.inputs["Coat Roughness"].default_value = 0.06
except Exception:
    pass
tc = N.new("ShaderNodeTexCoord"); nzp = N.new("ShaderNodeTexNoise"); nzp.inputs["Scale"].default_value = 0.05; nzp.inputs["Detail"].default_value = 6
L.new(tc.outputs["Object"], nzp.inputs["Vector"]); mrp = N.new("ShaderNodeMapRange"); mrp.inputs["To Min"].default_value = 0.22; mrp.inputs["To Max"].default_value = 0.40
L.new(nzp.outputs["Fac"], mrp.inputs["Value"]); L.new(mrp.outputs[0], b.inputs["Roughness"])
GLASS = plastic("glass", (0.012, 0.016, 0.022), 0.06, 1.0)
ARCHM = plastic("arch_liner", (0.012, 0.012, 0.014), 0.85)
UNDER = plastic("underbody", (0.10, 0.10, 0.11), 0.7)
XF, XR, YR_, RT = -75.0, 185.0, 150.0, 31.0
YS = -6.0                                              # 車身左側外皮
LOW = [(-140, 19), (-156, 26), (-160, 48), (-154, 66), (-100, 78), (-40, 88), (238, 92), (258, 80), (262, 55), (258, 26), (246, 19)]
CAB = [(-40, 87.5), (22, 138), (60, 143), (170, 142), (212, 136), (240, 91.5)]
body = plain("car_lower", lambda bm: prism(bm, LOW, YS, YS + 162, "Y"), (PAINT, ARCHM), CARB, 0.5)
for i_, (xc, y0, y1) in enumerate(((XF, YS - 12, YS + 34), (XR, YS - 12, YS + 34), (XF, YS + 128, YS + 174), (XR, YS + 128, YS + 174))):
    cut = tmp_obj("cut", lambda bm: lathe(bm, [(0, y0), (37.5, y0), (37.5, y1), (0, y1)], 56, "Y", (xc, 0, 33)))
    cut.data.materials.append(PAINT); cut.data.materials.append(ARCHM)
    for p_ in cut.data.polygons:
        p_.material_index = 1
    bool_mod(body, "DIFFERENCE", cut)
    me_ = bake(body); body.modifiers.clear(); body.data = me_
    bpy.data.objects.remove(cut)
for p_ in body.data.polygons:
    p_.use_smooth = True
try:
    body.data.set_sharp_from_angle(angle=0.5)
except Exception:
    pass
edge_bevel(body, 4.0, 4, 40)
cab = plain("car_cabin", lambda bm: prism(bm, CAB, YS + 7, YS + 155, "Y"), (PAINT,), CARB, 0.5); edge_bevel(cab, 4.0, 4, 40)
plain("car_glass", lambda bm: (prism(bm, [(-20, 93), (25, 131), (68, 135), (68, 93)], YS + 6.6, YS + 7.2, "Y"), prism(bm, [(75, 93), (75, 135), (162, 134), (197, 93)], YS + 6.6, YS + 7.2, "Y"),
                               prism(bm, [(-34.5, 94), (17, 136.5), (18.4, 135.4), (-33, 92.8)], YS + 16, YS + 146, "Y"),
                               prism(bm, [(215.5, 133), (238.5, 95), (237, 94), (214, 132)], YS + 16, YS + 146, "Y")), (GLASS,), CARB, 0.5)
plain("car_trim", lambda bm: ([box(bm, (x_ - 0.25, YS - 0.10, 27), (x_ + 0.25, YS + 0.2, 90)) for x_ in (-31, 72, 161)],
                              box(bm, (-36, YS - 0.7, 19.0), (148, YS + 1.5, 25.5)),
                              [rbox(bm, x_, 80, 6, 1.5, 1.2, YS - 1.3, YS + 0.2, "Y") for x_ in (52, 141)],
                              box(bm, (-27, YS - 3, 93), (-23, YS + 1, 96))), (BLACKP,), CARB, 0.5)
ob = plain("car_mirror", lambda bm: rbox(bm, YS - 9.5, 97.5, 5.5, 4.2, 2.6, -28.5, -22.5, "X", 8), (PAINT,), CARB, 0.6); edge_bevel(ob, 1.2, 3, 40)
plain("car_under", lambda bm: (box(bm, (-38, -0.28, 18.28), (150, 0.28, 19.6)), box(bm, (-120, YS + 14, 17.0), (235, YS + 148, 19.3))), (UNDER,), CARB, 0.5)
LAMPM = glow("headlamp", (1.0, 0.86, 0.62), 2.5)
plain("car_lamps", lambda bm: (box(bm, (-158.6, YS + 8, 56), (-154.5, YS + 40, 66)), box(bm, (-158.6, YS + 122, 56), (-154.5, YS + 154, 66))), (LAMPM,), CARB, 0.5)
HAZM = glow("hazard", (1.0, 0.30, 0.02), 0.0)
plain("car_hazard", lambda bm: (box(bm, (-157.5, YS - 0.3, 50), (-148, YS + 6, 56)), box(bm, (255, YS - 0.3, 62), (262.6, YS + 10, 70))), (HAZM,), CARB, 0.5)

ALLOY = mt("alloy", (0.72, 0.73, 0.75), 0.22, 0.36, 1.0, 0.08, 0.1)
DISC = mt("disc", (0.45, 0.44, 0.43), 0.30, 0.45, 1.0, 0.10, 0.1)
RED = plastic("caliper", (0.55, 0.03, 0.02), 0.4, 0.4)


def wheel(name, x, ycen, flip=1):
    root = empty(name, (x, ycen, RT))
    hw = 10.0
    prof = [(20.5, -hw + 1.0), (24.5, -hw), (28.6, -hw + 0.3), (30.2, -hw + 1.8), (31.0, -hw + 4.0)]
    for yg in (-4.5, 0.0, 4.5):
        prof += [(31.0, yg - 0.6), (30.3, yg - 0.45), (30.3, yg + 0.45), (31.0, yg + 0.6)]
    prof += [(31.0, hw - 4.0), (30.2, hw - 1.8), (28.6, hw - 0.3), (24.5, hw), (20.5, hw - 1.0)]
    ty = plain(name + "_tyre", lambda bm: ring_y(bm, prof, 72), (RUBBER,), root, 0.7)

    def blocks(bm):                                                    # 胎肩橫溝：看得出輪胎有沒有在轉
        for k in range(36):
            a = 2 * math.pi * k / 36
            for s in (-1, 1):
                v = box(bm, (-0.55, s * (hw - 4.2) - 1.6, 30.4), (0.55, s * (hw - 4.2) + 1.6, 31.12))
                bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(a + (0.09 if s > 0 else 0), 3, "Y"), verts=v)
    plain(name + "_tread", blocks, (RUBBER,), root, 0.5)
    s = flip

    def rim(bm):
        ring_y(bm, [(20.6, -hw + 1.0), (21.6, -hw + 0.6), (21.6, -hw + 2.2), (20.2, -hw + 3.0), (19.6, hw - 1.5), (20.6, hw - 1.0), (19.0, hw - 1.0), (18.6, -hw + 3.4)], 64)
        lathe(bm, [(0, s * (hw - 3.2)), (4.6, s * (hw - 3.2)), (5.6, s * (hw - 3.6)), (6.2, s * (hw - 5.0)), (6.2, s * (hw - 7.0)), (0, s * (hw - 7.0))][::s], 40, "Y")
        for k in range(5):
            a = 2 * math.pi * k / 5
            v = []
            for dz in (-1, 1):
                pts = [(dz * 1.3 - 0.9, 5.5), (dz * 1.3 + 0.9, 5.5), (dz * 2.6 + 0.75, 19.6), (dz * 2.6 - 0.75, 19.6)]
                n0 = len(bm.verts); prism(bm, pts, s * (hw - 3.4), s * (hw - 5.4), "Y") if s > 0 else prism(bm, pts, s * (hw - 5.4), s * (hw - 3.4), "Y")
                bm.verts.ensure_lookup_table(); v += bm.verts[n0:]
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(a, 3, "Y"), verts=v)
    ob_ = plain(name + "_rim", rim, (ALLOY,), root, 0.6); edge_bevel(ob_, 0.25, 2, 40)
    plain(name + "_nuts", lambda bm: [lathe(bm, [(0, s * (hw - 3.1)), (0.75, s * (hw - 3.1)), (0.75, s * (hw - 2.2)), (0.5, s * (hw - 1.9)), (0, s * (hw - 1.9))][::s], 6, "Y",
                                            (3.6 * math.cos(2 * math.pi * k / 5 + 0.3), 0, 3.6 * math.sin(2 * math.pi * k / 5 + 0.3))) for k in range(5)], (ZINC,), root, 0.5)
    plain(name + "_disc", lambda bm: lathe(bm, [(0, s * 1.0), (16.5, s * 1.0), (16.5, s * 2.4), (0, s * 2.4)][::s], 56, "Y"), (DISC,), root, 0.6)
    plain(name + "_caliper", lambda bm: rbox(bm, -12.5, 6.0, 4.6, 6.5, 2.0, s * 0.2, s * 4.6, "Y") if s > 0 else rbox(bm, -12.5, 6.0, 4.6, 6.5, 2.0, s * 4.6, s * 0.2, "Y"), (RED,), root, 0.6)
    return root


W_FL = wheel("wheel_fl", XF, YS + 11.0, -1)
W_RL = wheel("wheel_rl", XR, YS + 11.0, -1)
W_FR = wheel("wheel_fr", XF, YS + 151.0, 1)
W_RR = wheel("wheel_rr", XR, YS + 151.0, 1)
DROOP = 7.0


def soft(u, k=1.2):
    return 0.5 * (u + math.sqrt(u * u + k * k)) - 0.5 * (-DROOP + math.sqrt(DROOP * DROOP + k * k))


def pose_car(top):
    d = top - TOP0
    CARB.rotation_euler = (-d / YR_, 0.55 * d / XR, 0)
    CARB.location = (0, -19 * d / YR_, d)
    lf = soft(d * (1 + 0.55 * 75 / XR) - DROOP)
    lr = soft(d * 0.45 - DROOP)
    W_FL.location = (XF, YS + 11.0, RT + lf); W_RL.location = (XR, YS + 11.0, RT + lr)
    W_FL.rotation_euler = (-d / YR_ * 0.6, 0, 0)
    return d, lf


STATS["wheel_lift_cm_end"] = round(soft((TOP1 - TOP0) * (1 + 0.55 * 75 / XR) - DROOP), 1)

# ---------------- 路邊（傍晚）：柏油、白線、護欄、草、樹影、三角警示牌 ----------------
def env(name, fill, mats, sa=0.6):
    return plain(name, fill, mats, None, sa, C_ENV)


ASPH = new_mat("asphalt"); nt, N, L, b = nodes_of(ASPH)
tc = N.new("ShaderNodeTexCoord"); n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 0.9; n1.inputs["Detail"].default_value = 8
n2 = N.new("ShaderNodeTexVoronoi"); n2.inputs["Scale"].default_value = 1.8
L.new(tc.outputs["Object"], n1.inputs["Vector"]); L.new(tc.outputs["Object"], n2.inputs["Vector"])
cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0.3, (0.018, 0.018, 0.020, 1); e[1].position, e[1].color = 0.75, (0.060, 0.058, 0.056, 1)
L.new(n1.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs[0], b.inputs["Base Color"])
mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.55; mr.inputs["To Max"].default_value = 0.9; L.new(n2.outputs["Distance"], mr.inputs["Value"]); L.new(mr.outputs[0], b.inputs["Roughness"])
bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.55; bp.inputs["Distance"].default_value = 0.25; L.new(n2.outputs["Distance"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
env("road", lambda bm: box(bm, (-4000, -900, -30), (4000, 235, 0)), (ASPH,))
LINEP = plastic("road_paint", (0.62, 0.60, 0.54), 0.7)
env("edge_line", lambda bm: (box(bm, (-4000, 196, 0.0), (4000, 210, 0.12)), [box(bm, (x_, -330, 0.0), (x_ + 300, -316, 0.12)) for x_ in range(-3600, 3600, 900)]), (LINEP,))
GRASS = plastic("grass", (0.030, 0.060, 0.016), 0.9)
env("verge", lambda bm: box(bm, (-4000, 235, -30), (4000, 3000, 1.5)), (GRASS,))


def tufts(bm):
    r2 = random.Random(11)
    for i in range(900):
        x, y = r2.uniform(-900, 900), 238 + r2.expovariate(1 / 90.0)
        h_, w_ = r2.uniform(6, 22), r2.uniform(1.2, 3.0); a = r2.uniform(0, math.pi); lean = r2.uniform(-5, 5)
        bm.faces.new([bm.verts.new(p) for p in ((x - w_ * math.cos(a), y - w_ * math.sin(a), 1.4), (x + w_ * math.cos(a), y + w_ * math.sin(a), 1.4), (x + lean, y + lean * 0.5, 1.4 + h_))])


env("grass_tufts", tufts, (plastic("tuft", (0.05, 0.11, 0.025), 0.8),), 0.1)
GALV = mt("galv", (0.55, 0.57, 0.58), 0.35, 0.55, 0.9, 0.12, 0.05)


def rail(bm):
    prof = [(-0.4, 44), (3.5, 47), (3.5, 53), (-0.4, 56), (-0.4, 58), (3.5, 61), (3.5, 67), (-0.4, 70), (-0.8, 70), (-0.8, 44)]
    v0 = [bm.verts.new((-3500, 258 - u, v)) for u, v in prof]; v1 = [bm.verts.new((3500, 258 - u, v)) for u, v in prof]
    n = len(prof)
    for i in range(n):
        bm.faces.new((v0[i], v0[(i + 1) % n], v1[(i + 1) % n], v1[i]))
    for x_ in range(-3400, 3500, 200):
        box(bm, (x_ - 4, 259, 0), (x_ + 4, 267, 72))


env("guardrail", rail, (GALV,), 0.4)
TREE = plastic("tree", (0.012, 0.028, 0.012), 0.95)


def trees(bm):
    r2 = random.Random(4)
    for i in range(70):
        x, y = -3400 + i * 100 + r2.uniform(-40, 40), r2.uniform(560, 1100); h_ = r2.uniform(450, 900); rr = h_ * r2.uniform(0.28, 0.42)
        v = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)["verts"]
        for q in v:
            q.co = Vector((x + q.co.x * rr * (1 + 0.25 * math.sin(7 * q.co.z + i)), y + q.co.y * rr, h_ * 0.62 + q.co.z * h_ * 0.42))
        box(bm, (x - 12, y - 12, 0), (x + 12, y + 12, h_ * 0.4))


env("trees", trees, (TREE,), 1.0)
REFL = glow("tri_red", (0.9, 0.04, 0.02), 0.6)
tri = env("warning_triangle", lambda bm: ([tube(bm, [(0, a[0], a[1]), (0, b_[0], b_[1])], 2.2, 10) for a, b_ in (((-22, 4), (22, 4)), ((22, 4), (0, 42)), ((0, 42), (-22, 4)))],
                                          box(bm, (-14, -20, 0), (14, 20, 1.2)), box(bm, (-1, -1.5, 0), (1, 1.5, 6))), (REFL,))
tri.location = (470, -70, 0); tri.rotation_euler = (0, 0, math.radians(8))
TOOLM = mt("tool", (0.20, 0.20, 0.22), 0.3, 0.5, 1.0, 0.1)
o_ = env("lug_wrench", lambda bm: (tube(bm, [(-24, 0, 1.4), (24, 0, 1.4)], 1.1, 12), tube(bm, [(0, -24, 1.4), (0, 24, 1.4)], 1.1, 12),
                                   [lathe(bm, [(0, 0), (1.9, 0), (1.9, 4.5), (0, 4.5)], 6, "X", (s * 22, 0, 1.4)) for s in (-1.2, 1)]), (TOOLM,))
o_.location = (62, -118, 0); o_.rotation_euler = (0, 0, math.radians(32))
o_ = env("gravel", lambda bm: [bmesh.ops.translate(bm, vec=Vector((rng.uniform(-260, 330), rng.uniform(-200, 180), 0.1)), verts=bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rng.uniform(0.35, 1.0))["verts"]) for _ in range(420)], (plastic("gravel", (0.10, 0.095, 0.09), 0.85),), 0.9)

# ---------------- 標記：原本的形狀（白框）、箭頭、離地的高度 ----------------
LINEM = glow("ghost_line", (1.0, 1.0, 1.0), 0.0)
ARRM = glow("arrow_white", (1.0, 0.95, 0.75), 0.0)
LOADM = glow("arrow_red", (1.0, 0.10, 0.03), 0.0)
GAPM = glow("gap", (0.55, 0.95, 1.0), 0.0)
_h0 = math.sqrt(L_ARM ** 2 - (W0 - B0) ** 2)
GX = 4.6
GHOST = plain("ghost", lambda bm: [tube(bm, [(GX, a[0], a[1]), (GX, b_[0], b_[1])], 0.28, 8) for a, b_ in
                                   (((B0, ZB), (W0, ZB + _h0)), ((W0, ZB + _h0), (B0, ZB + 2 * _h0)), ((-B0, ZB), (-W0, ZB + _h0)), ((-W0, ZB + _h0), (-B0, ZB + 2 * _h0)), ((-B0, ZB + 2 * _h0), (B0, ZB + 2 * _h0)))], (LINEM,), None, 1.0)
APTS = [(0, -0.42), (2.9, -0.42), (2.9, -1.15), (4.6, 0), (2.9, 1.15), (2.9, 0.42), (0, 0.42)]
ARR = [plain(f"arrow{i}", lambda bm: prism(bm, APTS, -0.12, 0.12, "X"), (ARRM,), None, 0.5) for i in range(3)]
LOAD = [plain(f"load{i}", lambda bm: prism(bm, APTS, -0.12, 0.12, "X"), (LOADM,), None, 0.5) for i in range(3)]
GAP = plain("gap_bar", lambda bm: box(bm, (-1.6, -1.6, 0.0), (1.6, 1.6, 1.0)), (GAPM,), None, 0.5)
GAPL = plain("gap_line", lambda bm: box(bm, (-24, -3.0, 0.02), (24, 3.0, 0.14)), (GAPM,), None, 0.5)
for o_ in [GHOST, GAP, GAPL] + ARR + LOAD:
    o_.visible_shadow = False

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Strength"].default_value = P.get("world_k", 0.55)
nt, N, L = world.node_tree, world.node_tree.nodes, world.node_tree.links
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
cr = N.new("ShaderNodeValToRGB"); el = cr.color_ramp.elements
el[0].position, el[0].color = 0.47, (0.05, 0.045, 0.045, 1); el[1].position, el[1].color = 1.0, (0.06, 0.12, 0.30, 1)
for p_, c2 in ((0.505, (1.25, 0.62, 0.30, 1)), (0.56, (0.62, 0.42, 0.40, 1)), (0.68, (0.16, 0.24, 0.46, 1))):
    e_ = el.new(p_); e_.color = c2
mrw = N.new("ShaderNodeMapRange"); mrw.inputs["From Min"].default_value = -1; mrw.inputs["From Max"].default_value = 1; L.new(sp.outputs["Z"], mrw.inputs["Value"])
L.new(mrw.outputs[0], cr.inputs["Fac"]); L.new(cr.outputs[0], bg.inputs["Color"])
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun_w", 3.2); sun.color = (1.0, 0.70, 0.45); sun.angle = math.radians(3)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
so.rotation_euler = (Vector((0.45, 0.80, -0.32))).to_track_quat("-Z", "Y").to_euler()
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


KEY_A = area("key", (70, -90, 26), (0, 0, 0), 110, P.get("key_w", 2.6e5), (1.0, 0.86, 0.68), LROOT)
FILL_A = area("fill", (-80, -70, 6), (0, 0, 0), 60, P.get("fill_w", 0.9e5), (0.70, 0.84, 1.0), LROOT)
RIM_A = area("rim", (40, 70, -2), (0, 0, 0), 30, P.get("rim_w", 1.1e5), (1.0, 0.78, 0.55), LROOT)
UP_A = area("under", (0, 6, -9), (0, 10, 12), 50, P.get("under_w", 0.3e5), (0.72, 0.82, 1.0), LROOT)
BACK_A = area("back", (-60, 30, 3), (-200, 30, 6), 60, P.get("back_w", 2.5e5), (0.55, 0.70, 1.0), LROOT)

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 30000; cam.data.clip_start = 2.0
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
OS = ((130, -100, 40), (-12, -32, 21), 32)
SHOTS = [(1, *OS), (50, (127, -96, 38), (-10, -30, 20), 33),
         (84, (120, -72, 25), (0, -2, 13), 56), (112, (30, 5, 12.8), (0, 15.6, 10.9), 58), (166, (30, 5, 13.0), (0, 15.4, 11.3), 58),
         (192, (136, -42, 21), (0, -1, 14.5), 62), (250, (128, -50, 25), (0, -1, 17), 62), (268, (126, -52, 26), (0, -1, 18), 60),
         (288, (30, 4, 16.4), (0, 14.6, 13.6), 58), (312, (30, 4, 16.6), (0, 14.6, 13.6), 58),
         (332, (30, -120, 40), (-20, -6, 20), 42), (356, (90, -70, 10), (-25, 0, 12), 36), (428, (84, -74, 11), (-25, 0, 14), 38),
         (452, (112, -92, 30), (-12, -26, 18), 34), (NF + 1, *OS)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys_ = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    ms_ = pchip_slopes(_SX, ys_, end_zero=False)
    d0, d1 = (ys_[1] - ys_[0]) / (_SX[1] - _SX[0]), (ys_[-1] - ys_[-2]) / (_SX[-1] - _SX[-2])
    ms_[0] = ms_[-1] = 2 * d0 * d1 / (d0 + d1) if d0 * d1 > 0 else 0.0
    CURVES.append((ys_, ms_))
F_CUT, F_SHUT = (80, 98), (316, 332)


def em(m, k):
    nodes_of(m)[3].inputs["Emission Strength"].default_value = k


def place(o_, loc, rx, k):
    o_.hide_render = k < 0.03
    o_.location = loc; o_.rotation_euler = (rx, 0, 0); o_.scale = (1, max(0.01, k), max(0.01, k))


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    n, w, h, a, top, zt, ysc, phi = pose_jack(f)
    d, lf = pose_car(top)
    pose_hand(zt, ysc, phi)
    k = ramp(f, *F_CUT) * (1 - ramp(f, *F_SHUT))
    for nd in CLIPV:
        nd.outputs[0].default_value = 900.0 if k <= 0 else 7.0 - 7.0 * k
    # 白框＝一開始的形狀；白箭頭＝螺桿把兩邊往中間拉、頂座往上
    g1 = ramp(f, 178, 190) * (1 - ramp(f, 246, 256))
    GHOST.hide_render = g1 < 0.03; em(LINEM, 1.6 * g1)
    a1 = ramp(f, 196, 204) * (1 - ramp(f, 242, 250)); em(ARRM, 2.2 * a1)
    place(ARR[0], (GX, -w - 12.5, zt), 0.0, a1 * 1.7); place(ARR[1], (GX, w + 12.5, zt), math.pi, a1 * 1.7); place(ARR[2], (GX, 9.5, top - 8.5), math.pi / 2, a1 * 1.7)
    # 放手以後：車重（紅箭頭）想把菱形壓扁、把螺帽往外推
    l1 = ramp(f, 250, 257) * (1 - ramp(f, 306, 314)); pulse = 1.0 + 0.25 * math.sin(f * 0.6)
    em(LOADM, 2.4 * l1 * pulse)
    place(LOAD[0], (6.0, -9.5, top + 14.0 - 0.8 * pulse), -math.pi / 2, l1 * 2.4); place(LOAD[1], (2.6, w - 2.2 + 0.35 * pulse, zt + 3.3), 0.0, l1 * 0.75); place(LOAD[2], (2.6, -w + 2.2 - 0.35 * pulse, zt + 3.3), math.pi, l1 * 0.75)
    # 輪胎離地：地上的藍線和一根量高度的藍柱
    g2 = ramp(lf, 0.25, 1.2) * ramp(f, 340, 352) * (1 - ramp(f, 436, 446))
    em(GAPM, 1.3 * g2); GAP.hide_render = GAPL.hide_render = g2 < 0.03
    GAP.location = (XF + 40, YS - 4.0, 0); GAP.scale = (1, 1, max(0.02, lf)); GAPL.location = (XF, YS + 11.0, 0)
    hz = 0.5 + 0.5 * math.sin(2 * math.pi * f / 26.0)
    em(HAZM, 6.0 * ss(hz))
    v = [pchip_eval(_SX, ys_, ms, f) for ys_, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    dd = la - tt
    hk = P.get("shake", 0.0010) * dd.length * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20)
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    cam.location = la; tgt.location = tt; cam.data.lens = v[6]
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.aperture_fstop = P.get("fstop", 0.05)
    LROOT.location = tt
    # 補光永遠在相機這一側
    sx = max(-1.0, min(1.0, la.x / 40.0))
    KEY_A.location = (70 * sx + (0 if abs(sx) > 0.5 else -30), -90, 26)
    KEY_A.rotation_euler = (-KEY_A.location).to_track_quat("-Z", "Y").to_euler()


bpy.app.driver_namespace["goto"] = lambda f: update(sc)

if P.get("check", True):
    rep = {}
    for f in range(1, NF + 1, 13):
        sc.frame_set(f); update(sc); bpy.context.view_layer.update()
        tr = {}
        for n_ in ("arm_lo_r", "arm_lo_l", "arm_up_r", "arm_up_l", "base_plate", "saddle", "nut", "bearing", "screw", "car_under"):
            m_ = bpy.data.objects[n_]; M_ = m_.matrix_world
            dg = bpy.context.evaluated_depsgraph_get(); me_ = m_.evaluated_get(dg).to_mesh()
            tr[n_] = BVHTree.FromPolygons([M_ @ v_.co for v_ in me_.vertices], [tuple(p.vertices) for p in me_.polygons])
        for a_, b_ in (("arm_lo_r", "arm_lo_l"), ("arm_up_r", "arm_up_l"), ("arm_lo_r", "base_plate"), ("arm_lo_l", "base_plate"), ("arm_up_r", "saddle"), ("arm_up_l", "saddle"),
                       ("screw", "nut"), ("screw", "bearing"), ("saddle", "car_under"), ("arm_lo_r", "arm_up_r"), ("screw", "arm_lo_r"), ("screw", "arm_up_r")):
            h_ = len(tr[a_].overlap(tr[b_]))
            if h_:
                rep.setdefault(a_ + "/" + b_, []).append((f, h_))
    STATS["overlap"] = rep
    print("OVERLAP", rep)
sc.frame_set(1)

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
                  ("shadow_resolution_scale", 1.0), ("use_gtao", True), ("volumetric_end", 4000.0), ("volumetric_start", 2.0),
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
sc.view_settings.exposure = P.get("exposure", 0.0)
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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "car_jack.blend"))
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

