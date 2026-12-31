"""縫紉機怎麼鎖住一針（2026-12-31，頻道 B「Slicepedia」，20 秒循環格式）。
真實情境：自由臂縫紉機正在縫丹寧布。疑問：針從同一個洞退回去，線為什麼不會掉出來？
  1 自由臂、針板、布從中間切開（切面亮橘）：下面還有第二條線（紅，繞在梭子上）
  2 針到最低再回升一點，黃線在針後面鼓成一個圈
  3 旋轉鉤的尖端穿進線圈，拉著它繞過整顆梭子（一股走前面、一股走後面）
  4 線圈滑脫，上面的挑線桿把它抽回去，紅線被勾進布的中間鎖住
  5 加速、切面合上，接回第 1 格
整支只有一個量 u(f)＝第幾針；零件、兩條線、挑線桿全部由 _sew_geom.py 算（線總長不變、不穿過梭殼和鉤刃）。
簡化：線、針、針距放大；擋住梭殼不讓它跟著轉的零件沒畫。單位 mm；觀眾在 -Y。
用法：Blender -b --factory-startup -noaudio -P world_how_sewing.py -- params.json outdir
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

# ---------------- 剖切（著色器）：切掉 y<vy 的前半邊 ----------------
CLIP = {"S": [], "T": []}     # S＝拉頭（先切掉前板）；T＝齒（特寫才從中間切開）


def clipped(m, group="S", cap=(0.95, 0.17, 0.004), k_emit=0.55, zheat=None, tex=0.0):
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
    k.inputs["Base Color"].default_value = (*[q * 0.0 for q in cap], 1); k.inputs["Roughness"].default_value = 0.42
    k.inputs["Specular IOR Level"].default_value = 0.0      # 切面不受光：受光會照後面零件的遠近變成深淺兩截
    k.inputs["Emission Color"].default_value = (*cap, 1)
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "DIAGONAL"
    wv.inputs["Scale"].default_value = 0.9; wv.inputs["Distortion"].default_value = 0.6
    L.new(hit.outputs[0], wv.inputs["Vector"])
    L.new(math_("MULTIPLY", math_("ADD", math_("MULTIPLY", wv.outputs["Fac"], tex), 1.0 - tex * .6), k_emit), k.inputs["Emission Strength"])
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
    return metal(name, col, rough=(r0, r1), brush=1.0, scratch=0.0, metallic=met, grime=grime, scale=0.03)



import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _sew_geom as G

ORANGE = (0.95, 0.17, 0.004)
YN = G.YN
CLIP["S"], CLIP["F"] = [], []
ENAMEL = plastic("enamel", (0.74, 0.66, 0.50), 0.28, 0.5)
SHELL = clipped(plastic("shell", (0.74, 0.66, 0.50), 0.28, 0.5), "S", ORANGE, 0.80)
PLATE = clipped(mt("plate", (0.62, 0.62, 0.62), 0.22, 0.36), "F", ORANGE, 0.80)
FOOT = clipped(mt("foot", (0.60, 0.60, 0.61), 0.34, 0.40, grime=.02), "F", (1.0, 0.36, 0.05), 0.80)
DOG = clipped(mt("dog", (0.36, 0.36, 0.38), 0.3, 0.45), "F", (0.8, 0.12, 0.004), 0.7)
STEEL = mt("steel", (0.66, 0.66, 0.67), 0.14, 0.26)
NEEDLE = mt("needle", (0.80, 0.80, 0.82), 0.10, 0.18)
CASE = mt("case", (0.56, 0.56, 0.58), 0.46, 0.50, .9, grime=.01)
SATIN = mt("satin2", (0.60, 0.60, 0.61), 0.34, 0.40, grime=.02)
DARK = mt("dark", (0.12, 0.12, 0.13), 0.35, 0.5, 0.8)
INSIDE = plastic("inside", (0.085, 0.09, 0.10), 0.6)
BLADE = metal("blade", (0.0, 0.50, 0.40), rough=(0.18, 0.28), brush=1.0, scratch=0.0, metallic=0.75, grime=0.03, emit=(0.0, 0.50, 0.38))
nodes_of(BLADE)[3].inputs["Emission Strength"].default_value = 0.18
TIPM = glow('tip', (0.10, 0.95, 0.72), 0.55)
BLACK = plastic("black", (0.02, 0.02, 0.022), 0.4, 0.2)


def thread_mat(name, col, dark, k=0.12):
    """三股捻線：attribute tw＝(沿線弧長, 繞線角度)，斜條紋做凹凸和明暗。"""
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "tw"
    sp = N.new("ShaderNodeSeparateXYZ"); L.new(at.outputs["Vector"], sp.inputs[0])
    a = N.new("ShaderNodeMath"); a.operation = "MULTIPLY_ADD"; L.new(sp.outputs[0], a.inputs[0]); a.inputs[1].default_value = 2 * math.pi / 0.75; L.new(sp.outputs[1], a.inputs[2])
    s = N.new("ShaderNodeMath"); s.operation = "SINE"; L.new(a.outputs[0], s.inputs[0])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1; L.new(s.outputs[0], mr.inputs["Value"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(mr.outputs[0], mx.inputs["Factor"])
    c = [q for q in mx.inputs if q.type == "RGBA"]; c[0].default_value = (*dark, 1); c[1].default_value = (*col, 1)
    o = next(q for q in mx.outputs if q.type == "RGBA"); L.new(o, b.inputs["Base Color"]); L.new(o, b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = k; b.inputs["Roughness"].default_value = 0.6; b.inputs["Specular IOR Level"].default_value = 0.25
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.5; bp.inputs["Distance"].default_value = 0.12; L.new(mr.outputs[0], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    return m


YEL = thread_mat("yellow_thread", (0.86, 0.50, 0.0), (0.58, 0.24, 0.0), 0.0)
RED = thread_mat("red_thread", (0.66, 0.004, 0.006), (0.33, 0.0, 0.002), 0.0)
REDW = plastic("red_wound", (0.62, 0.006, 0.010), 0.55)

# ---------------- 縫紉機外殼 ----------------
def round_poly(P_, rs, n=10):
    out = []
    for i, p in enumerate(P_):
        a, b_, c = Vector(P_[i - 1]), Vector(p), Vector(P_[(i + 1) % len(P_)])
        d1, d2 = (a - b_).normalized(), (c - b_).normalized()
        half = d1.angle(d2) / 2; r_ = rs[i]; t = r_ / math.tan(half)
        o = b_ + (d1 + d2).normalized() * (r_ / math.sin(half))
        s, e = b_ + d1 * t - o, b_ + d2 * t - o
        ang = s.angle_signed(e)
        out += [o + Matrix.Rotation(-ang * k / n, 2) @ s for k in range(n + 1)]
    return out


def inset(pts, d):
    n = len(pts); A = sum(pts[i].x * pts[(i + 1) % n].y - pts[(i + 1) % n].x * pts[i].y for i in range(n)); sg = 1 if A > 0 else -1
    out = []
    for i, p in enumerate(pts):
        t = (pts[(i + 1) % n] - pts[i - 1]).normalized(); out.append(p + Vector((-t.y, t.x)) * d * sg)
    return out


def loft(bm, loops):
    R_ = [[bm.verts.new(q) for q in l] for l in loops]
    n = len(R_[0]); bm.faces.new(R_[0]); bm.faces.new(R_[-1][::-1])
    for a, b_ in zip(R_, R_[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b_[(i + 1) % n], b_[i]))


BODY2 = round_poly([(-30, 97), (-30, 234), (266, 226), (266, -62), (14, -62), (14, -48), (186, -48), (186, 122), (64, 122), (50, 97)],
                   [9, 26, 34, 6.9, 6.9, 6.9, 16, 22, 12, 9])


def soft_extrude(bm, pts, w, R, axis="X", n=7):
    loops = []
    for sgn in (-1, 1):
        ks = range(n + 1) if sgn < 0 else range(n, -1, -1)
        for k in ks:
            a = math.pi / 2 * k / n
            q = inset(pts, R * (1 - math.sin(a))); x = sgn * (w - R * (1 - math.cos(a)))
            loops.append([(x, p.x, p.y) if axis == "X" else (p.x, x, p.y) for p in q])
    loft(bm, loops)


plain("body", lambda bm: soft_extrude(bm, BODY2, 33, 6.5), (ENAMEL,), None, 0.7)
plain("body_trim", lambda bm: [rbox(bm, 0, 0, 33.4, 1.1, 1.0, 60, 262, "Y")], (STEEL,), None, 0.6).location = (0, 0, 176)
def cut_mesh(name, base, cutters, mats, ang=0.5):
    b_ = tmp_obj(name, base)
    c_ = tmp_obj("c", cutters); bool_mod(b_, "DIFFERENCE", c_); me = bake(b_)
    for q in (b_, c_):
        bpy.data.objects.remove(q)
    o = bpy.data.objects.new(name, me); C_MAIN.objects.link(o); me.materials.clear()
    return finish(o, mats, ang)


# 自由臂：空心殼＋前蓋
def arm_loop(d, y):
    return [(x, y, z) for x, z in rrect_pts(0, -3.0, 30 - d, 23.4 - d, max(1.5, 8 - d), 8)]


def shell_fill(bm):
    rings = [arm_loop(5.5, -28.0), arm_loop(2.6, -27.6), arm_loop(0.8, -26.2), arm_loop(0, -24.0), arm_loop(0, 190), arm_loop(3, 190), arm_loop(3, -23.6), arm_loop(5.5, -24.9)]
    R_ = [[bm.verts.new(q) for q in l] for l in rings]; n = len(R_[0])
    bm.faces.new(R_[0]); bm.faces.new(R_[-1][::-1])
    for a, b_ in zip(R_, R_[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b_[(i + 1) % n], b_[i]))


# 上壁在針板下面開一個口（真的機器也是），旋轉鉤的上緣才不會插進外殼
cut_mesh("arm_shell", shell_fill, lambda bm: rbox(bm, 0, 9, 23.5, 32, 3, 12, 24, "Z"), (SHELL,), 0.7)
plain("door_grip", lambda bm: [rbox(bm, 0, -17 - 2.4 * i, 8, 0.6, 0.55, -28.9, -27.5, "Y") for i in range(3)], (clipped(plastic("grip", (0.60, 0.52, 0.38), 0.35), "S", ORANGE, .8),))
plain("bulkhead", lambda bm: rbox(bm, 0, -3, 26.8, 20.2, 5, 24, 27, "Y"), (INSIDE,))
plain("bulk_bolts", lambda bm: [lathe(bm, [(0, -0.2), (2.0, -0.2), (2.0, 1.4), (1.5, 1.9), (0, 1.9)], 6, "Y", (x, 22.4, z)) for x in (-21, 21) for z in (-17, 11)], (DARK,))
plain("bearing", lambda bm: (lathe(bm, [(5.2, 18), (9.5, 18), (10.5, 19), (10.5, 24), (5.2, 24)], 48, "Y")), (DARK,))

# 針板、送布齒、壓布腳
FD_Y = [(-9.6, -7.2), (3.4, 5.8)]
cut_mesh("needle_plate", lambda bm: rbox(bm, 0, 6, 29, 28.5, 5, 20.9, G.Z_PLATE, "Z"),
         lambda bm: [box(bm, (-9, a - .4, 19), (10, b_ + .4, 24)) for a, b_ in FD_Y] + [rbox(bm, .4, YN + .6, 8.8, 2.6, 1.8, 19, 24, "Z")], (PLATE,))


def dog_fill(bm):
    for a, b_ in FD_Y:
        pts = [(-6.0, 19.6), (6.0, 19.6), (6.0, 21.7)]
        for i in range(8):
            x = 6.0 - 1.5 * i; pts += [(x - 1.35, 22.4), (x - 1.5, 21.7)]
        prism(bm, pts, a, b_, "Y")


DOGS = plain("feed_dogs", dog_fill, (DOG,), None, 0.4)
FZ = G.Z_F1 + 0.12


def foot_fill(bm):
    pts = [(-15, FZ), *[(11 + 8.6 * t, FZ + 5.2 * t ** 2.2) for t in np.linspace(0, 1, 18)], *[(18.6 - 8.2 * t, FZ + 2.0 + 3.9 * (1 - t) ** 2.2) for t in np.linspace(0, 1, 18)], (-14, FZ + 2.0), (-15, FZ + 1.4)]
    prism(bm, pts, -11.5, 8.5, "Y")


cut_mesh("presser_foot", foot_fill, lambda bm: [box(bm, (-30, YN - 2.6, 20), (9.5, YN + 2.6, 50))], (FOOT,), 0.6)
plain("foot_shank", lambda bm: (prism(bm, [(-5, FZ + 1.8), (5, FZ + 1.8), (4, FZ + 12), (4, FZ + 30), (-4, FZ + 30), (-4, FZ + 12)], 3.4, 8.2, "Y"), cylZ(bm, FZ + 27, 150, 3.0, (0, 9.5), 32)), (SATIN,), None, 0.5)
plain("foot_screw", lambda bm: lathe(bm, [(0, 0), (3.4, 0), (3.6, .5), (3.6, 4), (3.2, 4.6), (0, 4.6)], 24, "X", (4, 5.8, FZ + 22)), (STEEL,), None, 0.5)

# ---------------- 針（一起上下） ----------------
NB = empty("needle_root")                              # 原點＝針眼高度


def needle_base(bm):
    lathe(bm, [(0, -G.TIP_BELOW), (.22, -1.75), (.62, -1.1), (.95, 0.2), (1.05, 1.4), (1.05, 21), (1.7, 23), (1.7, 32), (0, 32)], 40, "Z", (0, YN, 0))


def needle_cut(bm):
    vs = lathe(bm, [(0, -3), (.42, -3), (.42, 3), (0, 3)], 20, "Y", (0, YN, 0))
    for v in vs:
        v.co.z *= 1.9
    vs = lathe(bm, [(0, -9), (.36, -9), (.36, 9), (0, 9)], 16, "Z", (0, YN - 1.12, 11))       # 正面的線溝
    vs = lathe(bm, [(0, -3), (1.6, -3), (1.6, 3), (0, 3)], 32, "X", (0, 0, 0))                  # 背面的缺口（鉤尖從這裡過）
    for v in vs:
        v.co = Vector((v.co.x, YN + .55 + 1.6 * .5 + v.co.y * .5, 3.0 + v.co.z * 1.3))


o = cut_mesh("needle", needle_base, needle_cut, (NEEDLE,), 0.6); o.parent = NB
plain("needle_clamp", lambda bm: (lathe(bm, [(0, 24.5), (3.6, 24.5), (4.3, 25.2), (4.3, 33.5), (3.8, 34.2), (0, 34.2)], 36, "Z", (0, YN, 0)),
                                  lathe(bm, [(0, 4), (2.6, 4), (2.6, 9), (2.2, 9.5), (0, 9.5)], 20, "X", (0, YN, 29.5)), cylZ(bm, 34, 170, 3.3, (0, YN), 32)), (STEEL,), NB, 0.5)
plain("clamp_guide", lambda bm: tube(bm, catmull([(-3.4, YN - 2.6, 29), (-2.0, YN - 6.0, 29), (0, YN - 7.0, 29), (2.0, YN - 6.0, 29), (3.4, YN - 2.6, 29)], 8), 0.45, 12), (STEEL,), NB, 1.0)

# ---------------- 旋轉鉤 ----------------
HK = empty("hook_root")


def blade_fill(bm):
    """鉤刃：沿角度掃一個倒角長方形斷面；a＝落後鉤尖幾度（順時針轉，所以落後＝逆時針）。"""
    secs = []
    for a in list(np.linspace(0.6, 30, 40)) + list(np.linspace(32, 298, 132)) + list(np.linspace(299, 309, 11)) + list(np.linspace(311, 332, 12)):
        k = float(G.ss(a / 16)) ** .75
        r0, r1 = 18.3 - (0.06 + .86 * k), 18.3 + (0.06 + .94 * k)
        r0 -= 1.75 * float(G.ramp(a, 10.5, 12.5) * (1 - G.ramp(a, 15, 26)))            # 擋線的小肩膀
        y0, y1 = [float(q) for q in G.blade_y(a)]
        if a < 12:
            c_ = (y0 + y1) / 2; h_ = (y1 - y0) / 2 * max(.25, a / 12); y0, y1 = c_ - h_, c_ + h_
        y1 += (7.3 - y1) * float(G.ramp(a, 302.5, 307))
        c = min(.22, (r1 - r0) * .25, (y1 - y0) * .25)
        th = math.radians(-a)
        sec = [(r0 + c, y0), (r1 - c, y0), (r1, y0 + c), (r1, y1 - c), (r1 - c, y1), (r0 + c, y1), (r0, y1 - c), (r0, y0 + c)]
        secs.append([(r * math.sin(th), y, r * math.cos(th)) for r, y in sec])
    loft(bm, secs)


plain("hook_blade", blade_fill, (BLADE, DARK, TIPM), HK, 0.75)
for p_ in sc.objects["hook_blade"].data.polygons:       # 和圓盤相連的那段用深色，才不會被當成鉤尖
    a_ = (-math.degrees(math.atan2(p_.center.x, p_.center.z))) % 360
    p_.material_index = 1 if 296 < a_ < 340 else 2 if a_ < 14 else 0
cut_mesh("hook_disc", lambda bm: lathe(bm, [(0, 6.9), (18.6, 6.9), (19.2, 7.4), (19.2, 9.2), (18.6, 9.8), (0, 9.8)], 96, "Y"),
         lambda bm: [cylZ(bm, -1, 1, .1)] + [lathe(bm, [(0, 5), (3.1, 5), (3.1, 12), (0, 12)], 28, "Y", (14.2 * math.sin(math.radians(t)), 0, 14.2 * math.cos(math.radians(t)))) for t in (20, 80, 140, 200, 260)], (mt("disc", (0.30, 0.32, 0.34), .24, .36),), 0.5).parent = HK
plain("hook_shaft", lambda bm: lathe(bm, [(0, 9.6), (7.4, 9.6), (7.4, 14), (5.0, 14.6), (5.0, 40), (0, 40)], 40, "Y"), (STEEL,), HK, 0.5)

# ---------------- 梭殼（不轉）和梭子（被線拉著慢慢轉） ----------------
def ring_y(bm, r0, r1, y0, y1, c=.25, seg=80):
    vs = []
    prof = [(r0 + c, y0), (r1 - c, y0), (r1, y0 + c), (r1, y1 - c), (r1 - c, y1), (r0 + c, y1), (r0, y1 - c), (r0, y0 + c)]
    R_ = [[bm.verts.new((r * math.sin(2 * math.pi * k / seg), y, r * math.cos(2 * math.pi * k / seg))) for r, y in prof] for k in range(seg)]
    for i in range(seg):
        a, b_ = R_[i], R_[(i + 1) % seg]
        for j in range(8):
            bm.faces.new((a[j], a[(j + 1) % 8], b_[(j + 1) % 8], b_[j]))


plain("bobbin_case", lambda bm: (ring_y(bm, 11.1, G.R_CASE, G.CASE_Y0, G.CASE_Y1), [ring_y(bm, 11.5, 12.16, y, y + .7, .12) for y in (-5.6, -4.3, 2.4)], lathe(bm, [(0, 2.9), (11.3, 2.9), (11.3, 3.85), (0, 3.85)], 64, "Y"),
                                 lathe(bm, [(0, -6.4), (1.9, -6.4), (2.2, -6.0), (2.2, 3), (0, 3)], 32, "Y")), (CASE,), None, 0.5)
BOB = empty("bobbin_root")


def flange(bm, y0, y1):
    ring_y(bm, 9.5, 10.8, y0, y1, .15); ring_y(bm, 2.45, 4.3, y0, y1, .15, 48)
    for k in range(3):
        n0 = set(bm.verts); box(bm, (-.75, y0 + .04, 4.0), (.75, y1 - .04, 9.8)); vs = [v for v in bm.verts if v not in n0]
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(120 * k), 3, "Y"), verts=vs)


plain("bobbin", lambda bm: (flange(bm, -6.3, -5.7), lathe(bm, [(0, 1.9), (10.8, 1.9), (10.8, 2.5), (0, 2.5)], 64, "Y")), (STEEL,), BOB, 0.5)


def wound_fill(bm):
    prof = [(2.6, -5.2)]
    for i in range(12):                                    # 正面：一圈圈的線
        r = 3.0 + i * .52
        prof += [(r - .2, -5.45), (r, -5.62), (r + .2, -5.45), (r + .26, -5.25)]
    y = -5.0
    while y < 1.6:
        prof += [(9.2, y), (9.4, y + .26), (9.2, y + .52)]; y += .56
    prof += [(2.6, 1.7)]
    lathe(bm, prof, 72, "Y")


plain("wound", wound_fill, (REDW,), BOB, 0.9)
LEAFP = plain("tension_leaf", lambda bm: (prism(bm, [(-9.4, 6.2), (-1.8, 6.0), (-1.5, 6.6), (-1.7, 8.0), (-2.4, 8.5), (-7.6, 9.2)], -7.0, -6.45, "Y"),), (CASE,), None, 0.4)
plain("leaf_screw", lambda bm: lathe(bm, [(0, -7.55), (1.0, -7.55), (1.25, -7.3), (1.25, -6.9), (0, -6.9)], 20, "Y", (-7.4, 0, 7.6)), (DARK,), None, 0.5)

# ---------------- 機頭：面板、挑線桿、線導、張力盤、手輪 ----------------
LX, LY = G.LEV_XY
cut_mesh("face_plate", lambda bm: rbox(bm, 0, 165, 25, 57, 7, -31.6, -29, "Y"), lambda bm: rbox(bm, LX, 186, 2.6, 34, 2.4, -40, -20, "Y"), (mt('satin', (0.46, 0.46, 0.45), 0.42, 0.52),), 0.5)
plain("lever_slot", lambda bm: box(bm, (LX - 3, -30.4, 150), (LX + 3, -29.9, 222)), (BLACK,))
plain("face_screws", lambda bm: [lathe(bm, [(0, -32.6), (1.6, -32.6), (2.2, -32.1), (2.2, -31.4), (0, -31.4)], 20, "Y", (x, 0, z)) for x in (-19, 19) for z in (116, 214)], (DARK,), None, 0.5)
LEV = empty("lever_root")
plain("takeup_lever", lambda bm: (rbox(bm, 0, -5.0, 2.0, 5.2, 1.8, -39.5, -26, "Y"), tube(bm, [(3.9 * math.cos(t), -41.0, 3.9 * math.sin(t) + .6) for t in np.linspace(-1.9, 4.4, 30)], 1.35, 16)), (BLADE,), LEV, 0.6).location = (LX, 0, 0)
gx, gy, gz = G.GUIDE
plain("face_guide", lambda bm: tube(bm, catmull([(-5, -29, gz + 4), (-4, gy, gz + 3), (-1.6, gy - 1, gz - .9), (1.2, gy - 1, gz - 1.0), (3, gy, gz + 1.5)], 8), 0.6, 12), (STEEL,), None, 1.0)
tx, ty, tz = G.T_DISC
plain("tension", lambda bm: (lathe(bm, [(0, -34.6), (5.0, -34.4), (5.6, -33.6), (2, -33.0), (0, -33)], 40, "Y", (tx, 0, tz)), lathe(bm, [(0, -37.2), (2, -37.2), (5.6, -36.6), (5.0, -35.9), (0, -35.6)], 40, "Y", (tx, 0, tz)),
                           lathe(bm, [(0, -44), (2.8, -44), (3.4, -43.4), (3.4, -38), (0, -37)], 24, "Y", (tx, 0, tz))), (STEEL,), None, 0.5)
WHL = empty("wheel_root", (0, 266, 190))
plain("handwheel", lambda bm: (lathe(bm, [(0, 0), (10, 0), (12, 3), (24, 4), (27, 1), (33, 1), (35, 4), (35, 12), (32, 15), (26, 15), (23, 10), (0, 10)], 64, "Y"),), (STEEL,), WHL, 0.5)
for k_, (y_, z_, r_) in enumerate(((96, 150, 15), (136, 150, 15), (225, 150, 17))):
    plain(f"dial{k_}", lambda bm: lathe(bm, [(0, 32.6), (r_, 32.6), (r_, 33.6), (r_ * .72, 34.2), (r_ * .66, 40), (r_ * .58, 41), (0, 41)], 48, "X", (0, y_, z_)), (BLACK if k_ < 2 else STEEL,), None, 0.5)
    plain(f"dial_mark{k_}", lambda bm: box(bm, (40.6, y_ - .8, z_ + r_ * .1), (41.3, y_ + .8, z_ + r_ * .5)), (plastic(f"mk{k_}", (0.9, 0.85, 0.7), .5),))
SPL = empty("spool_root", (6, 50, 234))


def spool_fill(bm):
    prof = [(3, 6), (15, 6)]; z = 6.5
    while z < 56:
        r = 15 - (z - 6) * .09; prof += [(r, z), (r + .35, z + .4), (r, z + .8)]; z += .9
    prof += [(8, 58), (3, 58)]; lathe(bm, prof, 48, "Z")


plain("spool_yellow", spool_fill, (plastic("yel_wound", (0.95, 0.55, 0.03), .55),), SPL, 1.0)
plain("spool_core", lambda bm: (lathe(bm, [(0, 0), (17, 0), (17, 4), (14, 6), (0, 6)], 40, "Z"), cylZ(bm, 5, 72, 2.4)), (STEEL,), SPL, 0.5)

# ---------------- 布：兩層丹寧，中間平放、兩側垂下 ----------------
def drape(s, y, h):
    """(沿布 s, y, 離布底 h) → 世界座標。|s|<32 平放，外側彎下去、下擺外張帶波浪。"""
    s, y, h = np.broadcast_arrays(np.asarray(s, float), np.asarray(y, float), np.asarray(h, float))
    sg, a = np.sign(s), np.abs(s)
    R = 7.0; arc = R * math.radians(82); e = np.clip(a - 32, 0, arc); th = e / R; d = np.clip(a - 32 - arc, 0, None)
    T = math.radians(82)
    x = np.minimum(a, 32) + R * np.sin(th) + d * math.cos(T) + h * np.sin(th)
    z = G.Z_F0 - R * (1 - np.cos(th)) - d * math.sin(T) + h * np.cos(th)
    w = np.clip(d / 40, 0, 1.4)
    x = x + w * (3.0 * np.sin(y * .13 + sg * 1.2) + 1.6 * np.sin(y * .29 + 2))
    return np.stack([sg * x, y, z], -1)


SHIFT = []


def denim(name, col, col2, cap):
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "mw"
    sp = N.new("ShaderNodeSeparateXYZ"); L.new(at.outputs["Vector"], sp.inputs[0])
    sh = N.new("ShaderNodeValue"); SHIFT.append(sh)
    def M(op, a, b_=0.0, c=0.0):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b_, c)):
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: L.new(v, n.inputs[i])
        return n.outputs[0]
    x = M("SUBTRACT", sp.outputs[0], sh.outputs[0])
    tw = M("SINE", M("MULTIPLY_ADD", x, 2 * math.pi * 5 / G.PITCH, M("MULTIPLY", sp.outputs[1], 2 * math.pi * .95)))       # 斜紋；週期整除針距，循環不跳
    wf = M("SINE", M("MULTIPLY_ADD", x, 2 * math.pi * 9 / G.PITCH, M("MULTIPLY", sp.outputs[1], -2 * math.pi * .55)))
    h = M("MULTIPLY_ADD", wf, .3, tw)
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = .12; nz.inputs["Detail"].default_value = 5; L.new(at.outputs["Vector"], nz.inputs["Vector"])
    f = M("MULTIPLY_ADD", h, .22, M("MULTIPLY_ADD", nz.outputs["Fac"], .5, .25))
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = .2, (*col2, 1); e[1].position, e[1].color = .85, (*col, 1)
    L.new(f, cr.inputs["Fac"]); L.new(cr.outputs[0], b.inputs["Base Color"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .4; bp.inputs["Distance"].default_value = .15; L.new(h, bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = .85; b.inputs["Sheen Weight"].default_value = .3
    return clipped(m, "F", cap, 0.75, tex=.2)


DEN1 = denim("denim_top", (0.075, 0.13, 0.27), (0.022, 0.042, 0.11), (0.075, 0.18, 0.42))
DEN2 = denim("denim_bottom", (0.10, 0.17, 0.30), (0.04, 0.07, 0.15), (0.035, 0.09, 0.24))
HT = G.Z_F1 - G.Z_F0
for nm, h0, h1, mat in (("fabric_bottom", 0.0, HT / 2 - .012, DEN2), ("fabric_top", HT / 2 + .012, HT, DEN1)):
    S_ = np.concatenate([np.linspace(-112, -44, 24), np.linspace(-42, -31, 14), np.linspace(-29, 29, 30), np.linspace(31, 42, 14), np.linspace(44, 112, 24)])
    Y_ = np.linspace(-19.5, 46, 46); rnd = .5
    prof = [(Y_[0] + rnd * .3, h0 + .3)] + [(y, h0) for y in Y_[1:-1]] + [(Y_[-1], h0 + .3), (Y_[-1], h1 - .3)] + [(y, h1) for y in Y_[1:-1][::-1]] + [(Y_[0] + rnd * .3, h1 - .3)]
    n = len(prof); co = np.array([(s, y, h) for s in S_ for y, h in prof])
    fs = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(S_) - 1) for j in range(n)]
    fs += [tuple(range(n)), tuple(range((len(S_) - 1) * n, len(S_) * n))[::-1]]
    me = bpy.data.meshes.new(nm); me.from_pydata([tuple(q) for q in drape(co[:, 0], co[:, 1], co[:, 2])], [], fs)
    a = me.attributes.new("mw", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", np.stack([co[:, 0], co[:, 1], co[:, 2]], 1).astype(np.float32).ravel())
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(nm, me); C_MAIN.objects.link(ob); finish(ob, (mat,), 0.9)
# 旁邊兩道舊車線（跟著布走，看得出布在動）
bm = bmesh.new()
for y_ in (20.0, 25.0):
    for i in range(-15, 16):
        for v in bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=8, radius=1.0)["verts"]:
            v.co = Vector((i * G.PITCH + v.co.x * 2.4, y_ + v.co.y * .55, HT + .42 + v.co.z * .4))
me = bpy.data.meshes.new("old_seams"); bm.to_mesh(me); bm.free()
OLD0 = np.array([v.co[:] for v in me.vertices]); OLD = bpy.data.objects.new("old_seams", me); C_MAIN.objects.link(OLD); finish(OLD, (plastic("oldthread", (0.80, 0.42, 0.06), .6),), 3.0)

# ---------------- 兩條線（每格重算的管子） ----------------
MS = 12


class Thread:
    """管子一圈有 MS+1 個頂點（頭尾重疊）：捻紋的角度座標才能從 0 一路走到 2π，不會在接縫倒著內插成人字紋。"""

    def __init__(self, name, n, mat, r):
        self.n, self.r, W = n, r, MS + 1
        fs = [(i * W + j, i * W + j + 1, (i + 1) * W + j + 1, (i + 1) * W + j) for i in range(n - 1) for j in range(MS)]
        fs += [tuple(range(MS))[::-1], tuple(range((n - 1) * W, (n - 1) * W + MS))]
        me = bpy.data.meshes.new(name); me.from_pydata([(0, j * .001, i * .01) for i in range(n) for j in range(W)], [], fs)
        me.attributes.new("tw", "FLOAT_VECTOR", "POINT")
        self.ob = bpy.data.objects.new(name, me); C_MAIN.objects.link(self.ob); me.materials.append(mat)
        for p in me.polygons:
            p.use_smooth = True
        self.a = np.linspace(0, 2 * math.pi, W)

    def set(self, p, hide=None, s0=0.0):
        """hide：哪些點縮成零粗細（切面還沒到線之前，布裡面的線會從切面透出來變成虛線，先不畫）。s0：捻紋的起點。"""
        rad = np.full(len(p), self.r) if hide is None else np.where(hide, 0.0, self.r)
        t = np.gradient(p, axis=0); t /= np.maximum(np.linalg.norm(t, axis=1), 1e-9)[:, None]
        nn = np.zeros_like(p); v = np.array([.05, 1.0, .1]); v -= t[0] * v.dot(t[0]); v /= np.linalg.norm(v)
        for i in range(len(p)):
            v = v - t[i] * (v[0] * t[i, 0] + v[1] * t[i, 1] + v[2] * t[i, 2]); v = v / max(1e-9, math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)); nn[i] = v
        b_ = np.cross(t, nn)
        co = p[:, None] + rad[:, None, None] * (np.cos(self.a)[None, :, None] * nn[:, None] + np.sin(self.a)[None, :, None] * b_[:, None])
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]) + s0
        me = self.ob.data; me.vertices.foreach_set("co", co.astype(np.float32).ravel())
        tw = np.zeros((self.n, MS + 1, 3), np.float32); tw[:, :, 0] = s[:, None]; tw[:, :, 1] = self.a[None]
        me.attributes["tw"].data.foreach_set("vector", tw.ravel()); me.update()


N_SEAM, N_LOW, N_UP = 640, 260, 150
T_LOW, T_UP = Thread("top_loop", N_SEAM + N_LOW - 1, YEL, G.RT), Thread("top_upper", N_UP, YEL, G.RT)
T_BOB = Thread("bobbin_thread", 760, RED, G.RT)
# 線軸 → 張力盤（不動的一段）
q_ = Thread("spool_thread", 90, YEL, G.RT)
q_.set(G.smooth_poly([[6 + 15, 45, 262], [14, 4, 246], [18, -26, 238], [20, -33, 226], [20, -33.4, 150], [tx + 3, ty, tz + 3], [tx, ty, tz]], 90, 4))


def buried(p, on):
    h = p[:, 2] - G.Z_F0
    return (h > -2.0) & (h < HT + .05) if on else None


def set_threads(u, closed=False):
    seam, low, up, _, phi = G.top_thread(u)
    fx = G.feed_x(phi)
    n_it = int(22 + 120 * float(G.ramp(phi, 188, 204) * (1 - G.ramp(phi, 214, 262))))      # 小線圈磨圓一點：鬆的線是圓的，不是方框
    q = G.smooth_poly(seam, N_SEAM, 2); p = np.concatenate([q[:-1], G.smooth_poly(low, N_LOW, n_it)])       # 舊針腳和正在縫的這一針是同一條管子，沒有接頭
    for _ in range(4):
        w_ = p[N_SEAM - 8:N_SEAM + 8].copy(); p[N_SEAM - 7:N_SEAM + 7] = .25 * w_[:-2] + .5 * w_[1:-1] + .25 * w_[2:]
    hid = buried(p, closed); far = p[:, 0] < -31
    p[far] = drape(p[far, 0], p[far, 1], p[far, 2] - G.Z_F0)
    T_LOW.set(p, hid, -G.length(q))
    lz = G.lever_z(u)
    T_UP.set(G.smooth_poly(np.concatenate([low[-1:] if low[-1][1] > YN + .5 and abs(low[-1][2] - G.eye_z(phi)) < .01 else up[:1], up, [[LX, LY, lz]], [G.T_DISC]]), N_UP, 1))
    raw = G.bobbin_thread(u); p = G.smooth_poly(raw, 760, 3); q = p.copy()
    for _ in range(260):
        q[1:-1] = .25 * q[:-2] + .5 * q[1:-1] + .25 * q[2:]
    s_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]); w_ = 1 - G.ramp(s_, 10, 14)       # 只有梭殼到布底這段要磨圓
    p = p * (1 - w_[:, None]) + q * w_[:, None]
    hid = (p[:, 2] > G.Z_F0 - 1.2) if closed else None; far = p[:, 0] < -31
    p[far] = drape(p[far, 0], p[far, 1], p[far, 2] - G.Z_F0); T_BOB.set(p, hid)
    return phi, fx, lz


# ---------------- 環境：木桌、牆、線架 ----------------
def wood(name, a, b_, sc_=1.0, up=False):
    m = new_mat(name); nt, N, L, b = nodes_of(m); tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (.05 * sc_, .05 * sc_, .004 * sc_) if up else (.004 * sc_, .05 * sc_, .05 * sc_); L.new(tc.outputs["Object"], mp.inputs[0])
    n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 3; n.inputs["Detail"].default_value = 8; n.inputs["Distortion"].default_value = .8; L.new(mp.outputs[0], n.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = .35, (*a, 1); e[1].position, e[1].color = .68, (*b_, 1); L.new(n.outputs["Fac"], cr.inputs[0]); L.new(cr.outputs[0], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .45
    return m


WD = wood("table", (0.13, 0.055, 0.022), (0.32, 0.155, 0.065)); WD2 = wood("rack", (0.20, 0.10, 0.045), (0.42, 0.23, 0.11), 1.6); WD3 = wood("rack_up", (0.20, 0.10, 0.045), (0.42, 0.23, 0.11), 1.6, True); WD4 = wood("spoolwood", (0.50, 0.32, 0.17), (0.66, 0.46, 0.27), 2.0, True)
plain("table", lambda bm: box(bm, (-900, -400, -70), (700, 640, -62.2)), (WD,), coll=C_ENV)
plain("wall", lambda bm: box(bm, (-1200, 640, -70), (900, 650, 1100)), (plastic("wallm", (0.20, 0.30, 0.31), .8),), coll=C_ENV)
cols = [(0.75, .10, .08), (.85, .45, .05), (.88, .72, .25), (.20, .42, .22), (.06, .30, .42), (.10, .12, .40), (.42, .10, .36), (.80, .45, .42), (.75, .72, .65)]
SPM = [plastic(f"sp{i}", c, .6) for i, c in enumerate(cols)]
def shelf(bm):
    for z in range(6):
        box(bm, (-560, 560, -20 + z * 84), (260, 636, -14 + z * 84))
plain("rack", shelf, (WD2,), coll=C_ENV)
plain("rack_up", lambda bm: [box(bm, (x, 559, -62), (x + 7, 637, 480)) for x in (-566, -290, -14, 260)], (WD3,), coll=C_ENV)
FL = []
for ci in range(len(cols)):
    def fill(bm, ci=ci):
        for z in range(5):
            for i in range(19):
                if rng.random() < .06 or (i * 5 + z * 7 + (i // 3)) % len(cols) != ci: continue
                h_ = 50 + 10 * ((i * z) % 3)
                FL.append((-540 + i * 42, -14 + z * 84, h_)); lathe(bm, [(0, 5)] + [(12.2 + 1.3 * math.sin(math.pi * q / 24) + .5 * (q % 2), 5 + q * (h_ - 9) / 24) for q in range(25)] + [(0, h_ - 4)], 20, "Z", (-540 + i * 42, 596, -14 + z * 84))
    plain(f"spools{ci}", fill, (SPM[ci],), coll=C_ENV)
plain("spool_ends", lambda bm: [lathe(bm, [(0, a), (15, a), (16, a + .8), (16, a + 3.2), (15, a + 4), (0, a + 4)], 20, "Z", (x, 596, z)) for x, z, h_ in FL for a in (1.5, h_ - 5)], (WD4,), coll=C_ENV)
plain("scrap", lambda bm: [rbox(bm, -150 + 3 * (i % 2), 150 + 4 * (i % 3), 55, 70, 6, -62 + i * 7, -56 + i * 7, "Z") for i in range(5)], (SPM[4],), coll=C_ENV)
plain("scrap2", lambda bm: [rbox(bm, -152, 152, 54, 69, 6, -27 + i * 7, -21 + i * 7, "Z") for i in range(3)], (SPM[1],), coll=C_ENV)

# ---------------- 時間軸：u(f) ----------------
FAST = P.get("fast", 0.19)
UK = [(1, 0.0), (22, 21 * FAST), (38, 21 * FAST + 2.6), (58, 8.75), (74, 9.08), (104, 9.235), (134, 9.50), (150, 9.535), (168, 9.576), (178, 9.586), (194, 9.615), (212, 9.72), (246, 9.848), (268, 9.930),
      (281, 9.940), (303, 9.995), (320, 10.01), (344, 10.18), (358, 10.24), (371, 10.36), (383, 11.0), (398, 13.4), (420, None), (NF + 1, None)]
N_TOT = 26
UK[-1] = (NF + 1, float(N_TOT)); UK[-2] = (424, N_TOT - 45 * FAST); UK = [tuple(k) for k in P.get("uk", UK)]
_ux, _uy = [k[0] for k in UK], [k[1] for k in UK]
_um = pchip_slopes(_ux, _uy, end_zero=False); _um[0] = _um[-1] = FAST


def u_of(f):
    return pchip_eval(_ux, _uy, _um, f)


F_CUT, F_SHUT = (3, 27), (440, 465)
STATS.update(stitches=N_TOT, lever_travel_mm=round(max(G.lever_z(i / 360) for i in range(360)) - min(G.lever_z(i / 360) for i in range(360)), 1))

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn, wl = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in wn if n.type == "BACKGROUND")
tc = wn.new("ShaderNodeTexCoord"); sx = wn.new("ShaderNodeSeparateXYZ"); wl.new(tc.outputs["Generated"], sx.inputs[0])      # 左右柔光帶：金屬才有東西可以反射
cr = wn.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
e[0].position, e[0].color = 0.0, (.9, .72, .5, 1); e[1].position, e[1].color = 1.0, (.55, .72, 1.0, 1)
for p_, c_ in ((.22, (.10, .10, .11, 1)), (.45, (.30, .30, .32, 1)), (.60, (.08, .09, .10, 1)), (.82, (.12, .13, .16, 1))):
    q = e.new(p_); q.color = c_
mr = wn.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1; wl.new(sx.outputs[0], mr.inputs["Value"]); wl.new(mr.outputs[0], cr.inputs[0]); wl.new(cr.outputs[0], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world_k", 0.8)
LROOT = empty("lights")


def area(name, loc, aim, size, power, col, parent=None):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc; ob.parent = parent
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    try:
        ld.use_shadow_jitter = True
    except Exception:
        pass
    stat("lights"); return ob


area("key", (-190, -260, 300), (0, 0, 60), 110, P.get("key_w", 2.6e6), (1.0, 0.86, 0.68))
area("fill", (300, -260, 120), (0, 0, 40), 200, P.get("fill_w", 0.9e6), (0.78, 0.87, 1.0))
area("rim", (120, 330, 420), (0, 60, 100), 120, P.get("rim_w", 1.6e6), (1.0, 0.78, 0.52))
area("back", (-150, 300, 420), (-150, 640, 150), 200, P.get("back_w", 3.0e6), (1.0, 0.76, 0.50))
PIT = area('pit', (25, 1, 13), (2, 9, -4), 7, 1.0, (0.75, 0.88, 1.0))
CUTL = area("cutlight", (38, -95, 40), (0, 0, 5), 40, 1.0, (1.0, 0.93, 0.84))

sc.objects['key'].data.specular_factor = .35; CUTL.data.specular_factor = .15

# ---------------- 相機：以目標為中心的方位、仰角、距離 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 5000; cam.data.clip_start = 5.0; cam.data.lens = 50
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt); cam.data.dof.focus_object = tgt; sc.camera = cam
# (格, 目標xyz, 方位°, 仰角°, 距離)
WIDE = ((2, 0, 30), 36, 12, 225)
SHOTS = [(1, *WIDE), (30, (0, 0, 15), 31, 11, 170), (74, (0, 0, 13), 31, 11, 150), (104, (0, 0, 13), 32, 10, 146), (134, (1.0, 0, 19.0), 60, 2, 70), (174, (1.4, 0, 20.6), 60, 0, 50), (192, (1.8, 0, 19.6), 57, 1, 54),
         (204, (0, 0, 5), 46, 9, 132), (246, (0, 0, 5), 34, 9, 134), (267, (0, 0, 9), 31, 9, 118), (283, (2, -8, 121), 29, 6, 398), (300, (2, -8, 121), 27, 6, 396), (312, (-1, -3, 38), 27, 5, 120), (322, (-4.5, -2, 27), 30, 6, 48), (366, (-6, -2, 26.6), 26, 6, 43),
         (394, (0, 0, 14), 30, 9, 150), (436, (0, 0, 16), 33, 10.5, 176), (NF + 1, *WIDE)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(6):
    ys = [(list(s[1]) + [s[2], s[3], math.log(s[4])])[comp] for s in SHOTS]
    ms_ = pchip_slopes(_SX, ys, end_zero=False); ms_[0] = ms_[-1] = 0.0
    CURVES.append((ys, ms_))


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    u = u_of(f)
    lin = lambda a, b_: min(1.0, max(0.0, (f - a) / (b_ - a)))
    op = f < 230
    k = lin(*F_CUT) if op else lin(F_SHUT[1], F_SHUT[0])
    kf = lin(F_CUT[1] - 1, F_CUT[1] + .6) if op else lin(F_SHUT[0] + 1, F_SHUT[0] - .6)       # 布那組：整片一次掃過，不停在「切開了卻沒有針腳」的半路
    vf = -80.0 if kf <= 0 else -22.0 + 20.8 * kf
    v = -80.0 if k <= 0 else -30.0 + 28.8 * k
    for n in CLIP["S"]:
        n.outputs[0].default_value = v
    for n in CLIP["F"]:
        n.outputs[0].default_value = vf
    phi, fx, lz = set_threads(u, vf < YN - .5)
    NB.location = (0, 0, G.eye_z(phi))
    HK.rotation_euler = (0, math.radians(G.hook_deg(u) % 360), 0)
    BOB.rotation_euler = (0, math.radians(-120 * round(N_TOT * 11 / 58 / (1 / 3)) / N_TOT * u), 0)
    LEV.location = (0, 0, lz)
    WHL.rotation_euler = (0, 2 * math.pi * u, 0)
    t = (phi - 330) / 114                                  # 送布齒：頂住布往後送，再從下面回來
    if t >= 0:
        DOGS.location = (3 + fx, 0, -.9 + 1.34 * float(G.ramp(phi, 318, 345) * (1 - G.ramp(phi, 430, 444))))
    else:
        DOGS.location = (-3 + 6 * float(G.ramp(phi, 90, 300)), 0, -.9 + 1.34 * float(G.ramp(phi, 318, 345)))
    for n in SHIFT:
        n.outputs[0].default_value = fx % G.PITCH
    q = drape(OLD0[:, 0] + fx, OLD0[:, 1], OLD0[:, 2]); OLD.data.vertices.foreach_set("co", q.astype(np.float32).ravel()); OLD.data.update()
    for n in CLIP["S"]:
        n.outputs[0].default_value = v
    PIT.data.energy = max(.1, P.get('pit_w', 4e3) * k)
    CUTL.data.energy = max(1.0, P.get("cut_w", 1.3e5) * k * (1 - .6 * ramp(math.exp(pchip_eval(_SX, *CURVES[5], f)), 170, 290)))
    c = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    tt = Vector(c[0:3]); az, el, d = math.radians(c[3]), math.radians(c[4]), math.exp(c[5])
    la = tt + d * Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    la += Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * P.get("shake", 0.001) * d * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20)
    cam.location = la; tgt.location = tt + (la - tt).normalized() * 3; cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.aperture_fstop = P.get("fstop", 0.055)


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
                  ("shadow_resolution_scale", 1.0), ("clamp_surface_indirect", 1.5), ("clamp_surface_direct", 6.0), ("volumetric_end", 400.0), ("volumetric_start", 2.0),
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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "sewing.blend"))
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
