"""電鍋怎麼知道飯煮好了（2026-12-24，頻道 B「How It Works 3D」，20 秒循環格式）。
真實情境：廚房檯面上一個機械式電鍋，假人的手指按下開關。沒有電腦、沒有計時器。一次一件事：
  1 切開外殼、再切內鍋：線圈加熱，水滾了就停在 100 度（溫度錶指針不動）
  2 下層：金色磁鐵吸住藍色感溫磁鐵，把紅色開關桿撐在「加熱」，銀色彈簧被拉長
  3 飯把水吸乾 → 鍋底超過 100 度 → 感溫磁鐵變紅、失去磁性（磁力線消失）
  4 彈簧把桿子拉下來 → 接點斷開、線圈變暗、開關彈起 → 開蓋一鍋白飯 → 手指再按下，接回第 1 格
桿子、磁鐵、彈簧、接點、開關、手指都由一個量 stuck(f) 照槓桿算；溫度 temp(f) 驅動指針、變色、磁力線。
剖切用著色器活切（clipped，前半邊 y<vy），外殼和內鍋分兩群先後切。
簡化：磁鐵行程、線圈、米粒放大；下層拉高；溫度錶是示範加上去的；時間壓縮（真的約半小時）。
單位 cm；鍋軸 Z、開關在 +X、觀眾在 -Y。用法：Blender -b --factory-startup -noaudio -P world_how_rice_cooker.py -- params.json outdir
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
    L.new(math_("MULTIPLY", math_("ADD", math_("MULTIPLY", wv.outputs["Fac"], 0.12), 0.94), k_emit), k.inputs["Emission Strength"])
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
C_BLUE, C_GOLD, C_RED = (0.015, 0.17, 0.80), (0.95, 0.56, 0.10), (0.75, 0.025, 0.02)
SHELL = clipped(plastic("enamel", (0.20, 0.50, 0.42), 0.22, 0.6), "A", ORANGE, 0.55)
LINER = clipped(mt("liner", (0.50, 0.51, 0.53), 0.36, 0.5, 0.9), "A", ORANGE, 0.55)
LID_M = clipped(mt("lid_steel", (0.80, 0.80, 0.81), 0.10, 0.20), "A", ORANGE, 0.55)
KNOB = clipped(plastic("knob", (0.035, 0.032, 0.03), 0.35, 0.4), "A", (0.10, 0.09, 0.08), 0.5)
POT = clipped(mt("pot_alu", (0.76, 0.76, 0.77), 0.15, 0.26), "B", (0.66, 0.71, 0.80), 0.5, (13.0, 17.5))
PLATE_M = clipped(mt("plate_alu", (0.30, 0.31, 0.33), 0.36, 0.5, 0.9), "B", (0.20, 0.21, 0.235), 0.6)
COIL_M = clipped(plastic("coil", (0.10, 0.05, 0.04), 0.5), "B", (0.12, 0.05, 0.03), 0.5)
FERR = clipped(plastic("ferrite", C_BLUE, 0.35, 0.3), "B", (0.01, 0.16, 1.0), 0.75)
MAG = clipped(mt("magnet", C_GOLD, 0.24, 0.36, 1.0, 0.04), "B", (1.0, 0.42, 0.012), 0.60)
_r = plastic("rice", (0.96, 0.91, 0.80), 0.34); nodes_of(_r)[3].inputs["Emission Color"].default_value = (1.0, 0.90, 0.72, 1); nodes_of(_r)[3].inputs["Emission Strength"].default_value = 0.16
RICE = clipped(_r, "C", (0.95, 0.90, 0.78), 0.70)
CORE = clipped(plastic("rice_core", (0.80, 0.76, 0.66), 0.8), "C", (0.80, 0.70, 0.54), 0.62)
RED = plastic("red", C_RED, 0.32, 0.4)
PIVM = plastic("pivot_paint", (0.62, 0.64, 0.66), 0.4, 0.2)
STEEL = mt("steel", (0.66, 0.67, 0.70), 0.2, 0.32)
DARK = mt("dark_steel", (0.20, 0.21, 0.23), 0.34, 0.48)
COPPER = mt("copper", (0.85, 0.36, 0.17), 0.22, 0.34)
BLACK = plastic("black", (0.025, 0.025, 0.028), 0.45, 0.2)
CREAM = plastic("cream", (0.80, 0.77, 0.70), 0.4)
WHITE = plastic("white", (0.86, 0.86, 0.83), 0.45)


# 加熱發光：線圈、鍋底、感溫磁鐵（只動這幾個值）
def hook_emit(m, col):
    q = nodes_of(m)[3]; q.inputs["Emission Color"].default_value = (*col, 1); q.inputs["Emission Strength"].default_value = 0.0
    return q.inputs["Emission Strength"]


def cap_node(m):
    return m.node_tree.nodes[m["cap"]]


E_COIL = hook_emit(COIL_M, (1.0, 0.16, 0.02))


def ring(bm, prof, seg=128):
    """封閉多邊形 (r, z) 繞 Z 軸轉一圈的實心環。"""
    rows = [[bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), z)) for k in range(seg)] for r, z in prof]
    n = len(rows)
    for i in range(n):
        a, b = rows[i], rows[(i + 1) % n]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))


def torus(bm, R_, rr, z, seg=128, n=16):
    ring(bm, [(R_ + rr * math.cos(2 * math.pi * j / n), z + rr * math.sin(2 * math.pi * j / n)) for j in range(n)], seg)


def cap(bm, a, b_, r0, r1, mi=0):
    a, b_ = Vector(a), Vector(b_); d = b_ - a; q = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    for g in (bmesh.ops.create_cone(bm, segments=24, radius1=r0, radius2=r1, depth=d.length, matrix=Matrix.Translation((a + b_) / 2) @ q)["verts"],
              bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=r0, matrix=Matrix.Translation(a))["verts"],
              bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=r1, matrix=Matrix.Translation(b_))["verts"]):
        for f in {f for v in g for f in v.link_faces}:
            f.material_index = mi


def cylY(bm, y0, y1, r, c=(0, 0), seg=40):
    return lathe(bm, [(0, y0), (r, y0), (r, y1), (0, y1)], seg, "Y", (c[0], 0, c[1]))


# ---------------- 電鍋本體（軸 = Z） ----------------
Z_POT = 12.4                                      # 內鍋底的下緣
plain("body", lambda bm: ring(bm, [(13.1, 1.7), (14.0, 2.7), (14.0, 19.8), (13.75, 20.9), (13.1, 21.7), (12.2, 22.0), (11.4, 22.0), (11.4, 21.2), (12.1, 21.1), (12.8, 20.6), (13.15, 19.6), (13.15, 3.0), (12.7, 2.45), (12.4, 1.7)]), (SHELL,), smooth_angle=0.7)
plain("band", lambda bm: ring(bm, [(14.05, 18.2), (14.22, 18.3), (14.22, 18.9), (14.05, 19.0)]), (LID_M,), smooth_angle=0.5)
plain("base", lambda bm: lathe(bm, [(0, 0.85), (12.9, 0.85), (13.3, 1.2), (13.3, 1.65), (0, 1.65)], 128), (LINER,), smooth_angle=0.5)
plain("feet", lambda bm: [cylZ(bm, 0.0, 0.84, 1.2, (10.5 * math.cos(a), 10.5 * math.sin(a)), 24) for a in (0.5, 2.6, 3.7, 5.7)], (KNOB,), smooth_angle=0.5)
plain("pot", lambda bm: lathe(bm, [(0, Z_POT), (9.9, Z_POT), (10.7, Z_POT + 0.35), (11.0, Z_POT + 1.1), (11.0, 22.06), (12.3, 22.06), (12.5, 22.2), (12.3, 22.4), (10.8, 22.4), (10.6, 22.2), (10.6, Z_POT + 1.25), (10.4, Z_POT + 0.7), (9.8, Z_POT + 0.42), (0, Z_POT + 0.42)], 128), (POT,), smooth_angle=0.6)
COILS = (4.9, 6.9, 8.9)
_g = []
for r_ in reversed(COILS):
    _g += [(r_ + 0.62, 10.35), (r_ + 0.62, 11.6), (r_ - 0.62, 11.6), (r_ - 0.62, 10.35)]
plain("heater_plate", lambda bm: ring(bm, [(2.75, 12.34), (10.3, 12.34), (10.5, 12.1), (10.5, 10.6), (10.3, 10.35)] + _g + [(2.75, 10.35)]), (PLATE_M,), smooth_angle=0.5)
for i, r_ in enumerate(COILS):
    plain(f"coil{i}", lambda bm, r_=r_: torus(bm, r_, 0.46, 10.95), (COIL_M,), smooth_angle=2.0)
plain("plate_legs", lambda bm: [cylZ(bm, 1.66, 10.3, 0.4, (9.9 * math.cos(a), 9.9 * math.sin(a)), 20) for a in (0.75, 1.57, 2.4)], (STEEL,), smooth_angle=0.5)

# 鍋蓋
LID = empty("lid")
plain("lid_dome", lambda bm: lathe(bm, [(0, 25.3), (3.5, 25.15), (7.5, 24.5), (10.6, 23.5), (11.9, 22.75), (12.2, 22.47), (12.6, 22.5), (12.6, 22.75), (12.1, 23.1), (10.8, 23.85), (7.6, 24.95), (3.6, 25.65), (0, 25.8)], 128), (LID_M,), LID, 0.9)
plain("lid_knob", lambda bm: lathe(bm, [(0, 25.82), (1.3, 25.82), (1.15, 26.5)] + [(2.1 * math.cos(q), 27.6 + 1.15 * math.sin(q)) for q in [-0.95 + 2.5 * j / 14 for j in range(15)]] + [(0, 28.75)], 48), (KNOB,), LID, 0.7)
VENT = (6.0, 1.5)
plain("lid_vent", lambda bm: ring(bm, [(0.35, 25.05), (0.75, 25.05), (0.75, 25.75), (0.35, 25.75)], 32), (BLACK,), LID, 0.5)
bpy.data.objects["lid_vent"].location = (VENT[0], VENT[1], -0.15)

# 感溫磁鐵（藍）、永久磁鐵（金）、開關桿（紅）、彈簧（銀）
plain("ferrite", lambda bm: lathe(bm, [(0, 9.7), (3.3, 9.7), (3.3, 10.25), (2.45, 10.25), (2.45, 12.3), (0, 12.3)], 72), (FERR,), smooth_angle=0.5)
XP, ZP, DZ = 5.6, 5.9, P.get("travel", 2.0)       # 支點、磁鐵行程（放大）
A1 = math.asin(DZ / 2 / XP)
MG = empty("mag"); LEV = empty("lever", (XP, 0, ZP))
plain("magnet", lambda bm: lathe(bm, [(0, 8.3), (2.9, 8.3), (3.1, 8.5), (3.1, 9.4), (2.9, 9.6), (0, 9.6)], 72), (MAG,), MG, 0.6)
plain("mag_rod", lambda bm: (cylZ(bm, 6.6, 8.28, 0.42, (0, -0.5), 24), cylY(bm, -0.95, -0.1, 0.75, (0, 6.9), 24)), (STEEL,), MG, 0.6)
XS = -3.6                                         # 彈簧掛點（桿子最左邊）
XE = 10.2                                         # 開關按片到支點的距離
plain("lever_bar", lambda bm: rbox(bm, (XE - 9.6) / 2, 0, (XE + 9.6) / 2, 0.42, 0.3, -1.65, -1.0, "Y"), (RED,), LEV, 0.5)
plain("spring_pin", lambda bm: cylY(bm, -2.4, -0.9, 0.3, (XS - XP + 0.25, 0), 16), (STEEL,), LEV, 0.6)
plain("paddle", lambda bm: rbox(bm, XE + 0.6, 0, 1.5, 0.55, 0.4, -2.4, 1.2, "Y"), (RED,), LEV, 0.6)
plain("pivot", lambda bm: (cylY(bm, -1.9, 0.6, 0.38, (XP, ZP), 24), prism(bm, [(XP - 1.5, 1.66), (XP + 1.5, 1.66), (XP + 0.7, ZP + 0.6), (XP - 0.7, ZP + 0.6)], -0.6, -0.1, "Y")), (PIVM,), smooth_angle=0.5)
plain("pivot_nut", lambda bm: cylY(bm, -2.15, -1.7, 0.62, (XP, ZP), 6), (STEEL,), smooth_angle=0.4)
SPR_L = 4.0                                       # 建模長度，更新時只拉長


def coil_fill(bm, n=5, R_=0.95, w=0.17):
    """平滑收進中心的拉伸彈簧，兩端是掛鉤圈；整支在 0..SPR_L 之間。"""
    pts = []
    for i in range(301):
        u = i / 300; r_ = R_ * min(1.0, ss(u / 0.07) + 0.18, ss((1 - u) / 0.07) + 0.18)
        pts.append((r_ * math.cos(2 * math.pi * n * u), r_ * math.sin(2 * math.pi * n * u), SPR_L * (0.17 + 0.66 * u)))
    tube(bm, pts, w, 12)
    for zc_ in (0.10 * SPR_L, 0.90 * SPR_L):      # 兩端掛鉤：看得出是被「拉」著
        torus_pts = [(0.52 * math.sin(q), -0.1, zc_ + 0.34 * math.cos(q)) for q in [2 * math.pi * k / 28 for k in range(29)]]
        tube(bm, torus_pts, w * 0.8, 10)


SPRM = plastic("spring_lime", (0.36, 0.72, 0.02), 0.3, 0.4)
SPR = plain("spring", coil_fill, (SPRM,), None, 2.0); SPR.location = (XS, -1.45, 1.75)
plain("spring_post", lambda bm: (cylZ(bm, 1.66, 1.95, 1.1, (XS, -1.3), 32), cylY(bm, -2.0, -0.6, 0.24, (XS, 2.3), 16)), (DARK,), smooth_angle=0.5)

# 接點：桿子右半邊壓下去才通電
HOTW = mt("wire", (0.85, 0.36, 0.17), 0.3, 0.4); E_WIRE = hook_emit(HOTW, (1.0, 0.30, 0.03))
plain("contact_lo", lambda bm: (cylZ(bm, 1.66, 3.9, 0.5, (9.2, -1.3), 24), cylZ(bm, 3.9, 4.25, 0.7, (9.2, -1.3), 24)), (COPPER,), smooth_angle=0.5)
LEAF = empty("leaf", (12.0, -1.3, 4.8))
plain("leaf_bar", lambda bm: (rbox(bm, -1.6, 0, 1.9, 0.5, 0.2, -0.12, 0.12, "Z"), cylZ(bm, -0.42, -0.1, 0.6, (-2.8, 0), 24)), (COPPER,), LEAF, 0.5)
plain("leaf_post", lambda bm: rbox(bm, 12.2, -1.3, 0.45, 0.8, 0.2, 1.66, 4.85, "Z"), (BLACK,), smooth_angle=0.5)
plain("wire_a", lambda bm: tube(bm, catmull([(9.2, -0.7, 2.2), (9.6, 0.6, 2.4), (11.6, 1.2, 4.6), (11.7, 1.2, 8.2), (9.6, 0.9, 9.6), (8.9, 0.5, 10.5)], 10), 0.24, 12), (HOTW,), smooth_angle=2.0)
SPARK = plain("spark", lambda bm: bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.42), (glow("spark", (1.0, 0.75, 0.35), 14.0),)); SPARK.location = (9.2, -1.7, 4.5)

# 開關面板（殼外）
plain("bezel", lambda bm: rbox(bm, 0, 5.6, 3.6, 3.9, 0.8, 13.7, 14.55, "X"), (KNOB,), smooth_angle=0.5)
bpy.data.objects["bezel"].location = (0, 0, 0)
LAMPS = {}
for nm, col, y in (("cook", (1.0, 0.13, 0.02), -2.2), ("warm", (1.0, 0.62, 0.10), 2.2)):
    m_ = glow("lamp_" + nm, col, 0.0); nodes_of(m_)[3].inputs["Base Color"].default_value = (*[c * 0.3 for c in col], 1)
    plain("lamp_" + nm, lambda bm, y=y: lathe(bm, [(0, 13.6), (0.8, 13.6), (0.8, 14.5), (0.55, 14.8), (0, 14.9)], 32, "X", (0, y, 11.2)), (m_,), smooth_angle=1.0)
    LAMPS[nm] = nodes_of(m_)[3].inputs["Emission Strength"]
plain("lamp_rings", lambda bm: [cylX(bm, 13.6, 14.35, 1.15, (y, 11.2), 32) for y in (-2.2, 2.2)], (KNOB,), smooth_angle=0.5)

# 溫度錶（示範用，加在下層左邊）
DX, DZ0, DR = -8.95, 5.55, 3.2
plain("dial_case", lambda bm: cylY(bm, -1.6, -0.3, DR + 0.35, (DX, DZ0), 64), (STEEL,), smooth_angle=0.5)
plain("dial_face", lambda bm: cylY(bm, -1.68, -1.5, DR, (DX, DZ0), 64), (WHITE,), smooth_angle=0.5)


def dial_ang(T):                                  # 0–130 度 → 左下 220° 掃到右下
    return math.radians(215 - 125 * T / 100 if T <= 100 else 90 - 100 * (T - 100) / 20)


plain("dial_ticks", lambda bm: [prism(bm, [(DX + r * math.cos(a) + w * s * math.sin(a), DZ0 + r * math.sin(a) - w * s * math.cos(a)) for r, s in ((2.2, -1), (2.75, -1), (2.75, 1), (2.2, 1))], -1.74, -1.66, "Y") for t_ in range(0, 101, 20) for a, w in ((dial_ang(t_), 0.07 if t_ < 100 else 0.18),)], (BLACK,), smooth_angle=0.3)


def dial_zone(bm):
    n = 12; a0, a1 = dial_ang(101), dial_ang(124)
    rim = [(DX + r * math.cos(a0 + (a1 - a0) * i / n), DZ0 + r * math.sin(a0 + (a1 - a0) * i / n)) for r, rg in ((2.2, range(n + 1)), (2.8, range(n, -1, -1))) for i in rg]
    prism(bm, rim, -1.74, -1.66, "Y")


ZONE = plastic("zone", C_RED, 0.4); E_ZONE = hook_emit(ZONE, (1.0, 0.06, 0.02))
plain("dial_zone", dial_zone, (ZONE,), smooth_angle=0.3)
NEED = empty("needle", (DX, 0, DZ0))
plain("needle_bar", lambda bm: prism(bm, [(-0.7, -0.17), (2.35, -0.05), (2.35, 0.05), (-0.7, 0.17)], -1.95, -1.82, "Y"), (BLACK,), NEED, 0.3)
plain("needle_hub", lambda bm: cylY(bm, -2.05, -1.6, 0.38, (0, 0), 24), (BLACK,), NEED, 0.5)
tx = bpy.data.curves.new("t100", "FONT"); tx.body = "100\u00b0C"; tx.size = 1.35; tx.align_x = "CENTER"; tx.align_y = "CENTER"; tx.extrude = 0.03
to_ = bpy.data.objects.new("t100", tx); C_MAIN.objects.link(to_); to_.location = (DX, -2.36, DZ0 + DR + 1.1); to_.rotation_euler = (math.pi / 2, 0, 0); tx.materials.append(BLACK)
plain("dial_tag", lambda bm: (rbox(bm, DX, DZ0 + DR + 1.1, 2.1, 0.85, 0.3, -2.3, -2.0, "Y"), prism(bm, [(DX - 0.5, DZ0 + DR + 0.3), (DX, DZ0 + DR - 0.35), (DX + 0.5, DZ0 + DR + 0.3)], -2.3, -2.0, "Y")), (WHITE,), smooth_angle=0.4)
plain("probe", lambda bm: tube(bm, catmull([(DX + 2.6, -0.9, DZ0 + 2.0), (-5.4, -1.1, 8.6), (-4.6, -1.2, 9.7), (-3.7, -1.0, 10.6), (-3.7, -0.7, 12.2)], 10), 0.17, 12), (BLACK,), smooth_angle=2.0)
plain("probe_tip", lambda bm: cap(bm, (-3.7, -0.6, 11.7), (-3.7, -0.5, 12.25), 0.34, 0.34), (STEEL,), smooth_angle=2.0)

# 磁力線（藍白光，只在還有磁性時亮）
FIELD = glow("field", (0.25, 0.65, 1.0), 0.0)
nodes_of(FIELD)[3].inputs["Base Color"].default_value = (0, 0, 0, 1)
FIELD_E, FIELD_A = nodes_of(FIELD)[3].inputs["Emission Strength"], nodes_of(FIELD)[3].inputs["Alpha"]
FIELD.surface_render_method = "BLENDED"
FO = []
for s in (-1, 1):
    for j, (a_, b_) in enumerate(((0.65, 1.6), (1.15, 1.9), (1.7, 2.2))):
        FO.append(plain(f"field{s}{j}", lambda bm, s=s, a_=a_, b_=b_: tube(bm, [(s * (0.35 + 0.22 * j) + s * a_ * (1 - math.cos(t)), -3.5, 9.7 + b_ * math.sin(t)) for t in [2 * math.pi * i / 60 for i in range(61)]], 0.06, 8), (FIELD,), smooth_angle=3.0))

# ---------------- 飯和水 ----------------
ZB, H_C, H_D = Z_POT + 0.5, 7.9, 3.4              # 鍋內底、煮好的高度、生米高度
RI = 10.45


def mound(x, y):
    return 1.0 + 0.07 * math.cos(math.pi * min(1, math.hypot(x, y) / RI)) + 0.018 * math.sin(x * 1.1 + 1) * math.sin(y * 0.9)


def grain_mesh():
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * 0.66 * (1 - 0.12 * v.co.z), v.co.y * 0.23, v.co.z * 0.25 + 0.05 * v.co.x ** 2))
    vs = [v.co.copy() for v in bm.verts]; fs = [[v.index for v in f.verts] for f in bm.faces]; bm.free()
    return vs, fs


def build_grains():
    rg = random.Random(11); gv, gf = grain_mesh(); V, VD, Fc = [], [], []
    pts = []
    for _ in range(P.get("n_slab", 3200)):          # 切面附近一層
        x = rg.uniform(-RI, RI); pts.append((x, rg.uniform(0.34, 1.25), rg.uniform(0.02, 0.985)))
    for _ in range(P.get("n_top", 4200)):           # 表面一層
        r_, a = RI * math.sqrt(rg.random()), rg.uniform(0, 2 * math.pi); pts.append((r_ * math.cos(a), r_ * math.sin(a), rg.uniform(0.93, 1.0)))
    for x, y, u in pts:
        if math.hypot(x, y) > RI - 0.3:
            k = (RI - 0.3) / math.hypot(x, y); x, y = x * k, y * k
        edge = max(0.0, math.hypot(x, y) - 9.3)
        z = max(u * H_C * mound(x, y), 0.25 + edge * 0.5); zd = max(u * H_D, 0.2 + edge * 0.5)
        q = Quaternion((rg.gauss(0, 1), rg.gauss(0, 1), rg.gauss(0, 1), rg.gauss(0, 1))).normalized()
        e = q.to_euler(); q = Matrix.Rotation(e.z if y > 1.3 or y < 0.3 else rg.uniform(-0.6, 0.6), 3, "Z") @ Matrix.Rotation(rg.uniform(-0.9, 0.9), 3, "Y") @ Matrix.Rotation(rg.uniform(0, 6.28), 3, "X")
        s = rg.uniform(0.9, 1.12); o = len(V)
        for v in gv:
            w = q @ (v * s); V.append((x + w.x, y + w.y, ZB + z + w.z))
            VD.append((x + w.x * 0.78, y + w.y * 0.62, ZB + zd + w.z * 0.62))
        Fc += [[i + o for i in f] for f in gf]
    me = bpy.data.meshes.new("rice"); me.from_pydata(V, [], Fc); ob = bpy.data.objects.new("rice", me); C_MAIN.objects.link(ob)
    finish(ob, (RICE,), 3.1); ob.shape_key_add(name="cooked"); k = ob.shape_key_add(name="dry")
    k.data.foreach_set("co", [c for v in VD for c in v])
    stat("grains", len(pts)); return ob


GRAIN = build_grains()
CORE_O = plain("rice_core", lambda bm: lathe(bm, [(0, 0.0), (9.7, 0.0), (RI - 0.05, 0.9), (RI - 0.05, 0.93 * H_C), (0, 0.97 * H_C)], 96), (CORE,), smooth_angle=0.7); CORE_O.location.z = ZB
WATER = new_mat("water"); _w = nodes_of(WATER)[3]
for k_, v_ in (("Base Color", (0.03, 0.22, 0.50, 1)), ("Roughness", 0.08), ("Alpha", 0.42), ("Emission Color", (0.03, 0.30, 0.75, 1)), ("Emission Strength", 0.30)):
    _w.inputs[k_].default_value = v_
WATER.surface_render_method = "BLENDED"


def water_fill(bm, n=64):
    """後半圓柱（y>=0）＋起伏水面；高度 1，更新時縮放。"""
    ar = [(RI + 0.1) * Vector((math.cos(math.pi * i / n), math.sin(math.pi * i / n))) for i in range(n + 1)]
    prism(bm, [(v.x, v.y - 0.03) for v in ar], 0.0, 1.0, "Z")


WAT = plain("water", water_fill, (WATER,), smooth_angle=0.4); WAT.location.z = ZB - 0.03
WL0 = 6.6                                         # 一開始水面高度
SURF = new_mat("surf"); _s = nodes_of(SURF)[3]
for k_, v_ in (("Base Color", (0.45, 0.70, 0.85, 1)), ("Roughness", 0.06), ("Alpha", 0.8), ("Emission Color", (0.35, 0.70, 1.0, 1)), ("Emission Strength", 0.35)):
    _s.inputs[k_].default_value = v_
SURF.surface_render_method = "BLENDED"
WSURF = plain("water_line", lambda bm: tube(bm, [(-RI + 21 * i / 90 - 0.02, -0.08, 0) for i in range(90)], 0.10, 8), (SURF,), smooth_angle=3.0)
WS0 = [v.co.copy() for v in WSURF.data.vertices]
BUB = new_mat("bubble"); _b = nodes_of(BUB)[3]
for k_, v_ in (("Base Color", (0.80, 0.93, 1.0, 1)), ("Roughness", 0.08), ("Alpha", 0.62), ("Emission Color", (0.6, 0.85, 1.0, 1)), ("Emission Strength", 0.25)):
    _b.inputs[k_].default_value = v_
BUB.surface_render_method = "BLENDED"
_bm = bmesh.new(); bmesh.ops.create_uvsphere(_bm, u_segments=20, v_segments=12, radius=1.0); BME = bpy.data.meshes.new("bub"); _bm.to_mesh(BME); _bm.free()
BME.materials.append(BUB)
for p_ in BME.polygons:
    p_.use_smooth = True
BUBS = []
for i in range(80):
    o = bpy.data.objects.new(f"bub{i}", BME); C_MAIN.objects.link(o); o.visible_shadow = False
    BUBS.append((o, rng.choice((-7.9, -5.9, -3.9, 0, 3.9, 5.9, 7.9)) + rng.uniform(-1.6, 1.6), rng.random(), rng.uniform(0.12, 0.36), rng.uniform(26, 40), rng.uniform(0, 6.28)))

# ---------------- 蒸氣（面向鏡頭的柔邊薄片；不用體積，免得動態模糊閃退） ----------------
STM = new_mat("steam"); nt_, N_, L_, b_ = nodes_of(STM)
_o = next(n for n in N_ if n.type == "OUTPUT_MATERIAL"); oi = N_.new("ShaderNodeObjectInfo"); tc_ = N_.new("ShaderNodeTexCoord")
gr = N_.new("ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"; L_.new(tc_.outputs["Object"], gr.inputs["Vector"])
va = N_.new("ShaderNodeVectorMath"); va.operation = "ADD"; L_.new(tc_.outputs["Object"], va.inputs[0])
cx = N_.new("ShaderNodeCombineXYZ"); mm_ = N_.new("ShaderNodeMath"); mm_.operation = "MULTIPLY"; mm_.inputs[1].default_value = 37.0
L_.new(oi.outputs["Random"], mm_.inputs[0]); L_.new(mm_.outputs[0], cx.inputs[2]); L_.new(cx.outputs[0], va.inputs[1])
ns = N_.new("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 1.5; ns.inputs["Detail"].default_value = 3; ns.inputs["Distortion"].default_value = 0.8; L_.new(va.outputs[0], ns.inputs["Vector"])
mr_ = N_.new("ShaderNodeMapRange"); mr_.inputs["From Min"].default_value = 0.36; mr_.inputs["From Max"].default_value = 0.75; L_.new(ns.outputs["Fac"], mr_.inputs["Value"])


def _mul(a, b__):
    q = N_.new("ShaderNodeMath"); q.operation = "MULTIPLY"; L_.new(a, q.inputs[0]); L_.new(b__, q.inputs[1]); return q.outputs[0]


al = _mul(_mul(gr.outputs["Fac"], mr_.outputs["Result"]), oi.outputs["Alpha"])
em = N_.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.90, 0.78, 1); em.inputs["Strength"].default_value = 0.85
tr_ = N_.new("ShaderNodeBsdfTransparent"); mx_ = N_.new("ShaderNodeMixShader"); L_.new(al, mx_.inputs[0]); L_.new(tr_.outputs[0], mx_.inputs[1]); L_.new(em.outputs[0], mx_.inputs[2]); L_.new(mx_.outputs[0], _o.inputs["Surface"])
STM.surface_render_method = "BLENDED"
SME = bpy.data.meshes.new("card"); SME.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)]); SME.materials.append(STM)
STEAM = []
for i in range(34):
    o = bpy.data.objects.new(f"steam{i}", SME); C_MAIN.objects.link(o); o.visible_shadow = False
    STEAM.append((o, "vent" if i < 12 else "hero", rng.random(), rng.uniform(-7.5, 7.5), rng.uniform(-6, 6), rng.uniform(0, 6.28)))

# ---------------- 碰撞測試假人的手指：按下開關 ----------------
HAND = empty("hand")
DY, DK = plastic("dummy_y", (0.90, 0.52, 0.03), 0.45), plastic("dummy_k", (0.03, 0.03, 0.034), 0.5)


def hand_fill(bm):
    """原點＝食指尖，手從右上後方伸下來。"""
    k1, k2, k3 = Vector((0.3, 0.1, 2.6)), Vector((1.4, 0.3, 5.4)), Vector((4.6, 0.8, 8.6))
    for a, b__, r0, r1 in (((0, 0, 0.8), k1, 0.80, 0.86), (k1, k2, 0.88, 0.95), (k2, k3, 0.98, 1.1)):
        cap(bm, a, b__, r0, r1)
    for j in range(1, 4):                         # 其他手指彎起來
        o_ = Vector((0.9 * j * 0.25, 2.05 * j, 0.1 * j))
        cap(bm, k3 + o_, k3 + o_ + Vector((-3.1, 0, -1.6)), 1.08, 1.0); cap(bm, k3 + o_ + Vector((-3.1, 0, -1.6)), k3 + o_ + Vector((-1.4, 0, -3.7)), 0.98, 0.9)
    cap(bm, k3 + Vector((3.2, -0.6, -0.4)), k3 + Vector((-0.5, -1.4, -3.2)), 1.2, 0.95)      # 拇指
    cap(bm, k3 + Vector((0.3, 0.4, 0.2)), k3 + Vector((5.6, 1.4, 3.0)), 1.7, 2.3); cap(bm, k3 + Vector((0.3, 5.4, 0.3)), k3 + Vector((5.6, 4.4, 3.0)), 1.7, 2.3)
    cap(bm, k3 + Vector((0.3, 2.9, 0.4)), k3 + Vector((5.6, 2.9, 3.2)), 1.8, 2.4)
    cap(bm, k3 + Vector((7.8, 2.9, 4.4)), k3 + Vector((34, 5, 19)), 2.7, 3.8)
    for a, r in ((k1, 0.99), (k2, 1.08), (k3 + Vector((6.8, 2.9, 3.9)), 3.0)):
        vs = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=r, matrix=Matrix.Translation(a))["verts"]
        for f in {f for v in vs for f in v.link_faces}:
            f.material_index = 1


plain("hand_m", hand_fill, (DY, DK), HAND, 1.2)

# ---------------- 時間軸 ----------------
F_PRESS, F_AWAY = (1, 13), (17, 36)
F_CUT_A, F_CUT_B, F_SHUT = (46, 72), (84, 101), (334, 356)
F_DRY, F_CLIMB, F_SNAP = (150, 246), (246, 288), 288
F_LID, F_LIDC, F_HAND = (352, 382), (426, 447), (440, NF)


def stuck(f):
    """1＝磁鐵吸住（開關壓下、加熱）；0＝彈開。放開時由彈簧加速，撞到底微微回彈（慢動作）。"""
    if f <= F_PRESS[1]:
        return ramp(f, *F_PRESS)
    if f <= F_SNAP:
        return 1.0
    u = (f - F_SNAP) / 13.0
    if u < 1:
        return 1 - u * u
    return 0.10 * math.exp(-1.5 * (u - 1)) * abs(math.sin(math.pi * (u - 1) / 0.8))


def temp(f):
    if f < 100:
        return 25 + 75 * ss((f - 6) / 88)
    if f <= F_CLIMB[0]:
        return 100.0
    if f <= F_SNAP + 6:
        return 100 + 20 * ((f - F_CLIMB[0]) / (F_SNAP + 6 - F_CLIMB[0])) ** 1.2
    return 120 - 50 * ss((f - 356) / 60) - 45 * ss((f - 420) / 46)


STATS.update({"magnet_travel_cm_exaggerated": DZ, "lever_deg": round(math.degrees(A1) * 2, 1), "boil_plateau_c": 100})

# ---------------- 廚房 ----------------
def wood(name, c0, c1):
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.05, 0.42, 0.42); L.new(tc.outputs["Object"], mp.inputs["Vector"])
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 5; n1.inputs["Detail"].default_value = 6; n1.inputs["Distortion"].default_value = 0.7; L.new(mp.outputs[0], n1.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0.35, (*c0, 1); e[1].position, e[1].color = 0.65, (*c1, 1)
    L.new(n1.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs[0], b.inputs["Base Color"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.28; mr.inputs["To Max"].default_value = 0.46; L.new(n1.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs[0], b.inputs["Roughness"])
    return m


COUNTER = wood("counter", (0.19, 0.085, 0.035), (0.29, 0.14, 0.06))
SHELFW = wood("shelfw", (0.10, 0.045, 0.02), (0.20, 0.10, 0.045))
for i in range(9):
    plain(f"plank{i}", lambda bm, i=i: rbox(bm, 0, -72 + i * 14.0, 130, 6.93, 0.25, -5, -0.02, "Z", 2), (COUNTER,), coll=C_ENV, smooth_angle=0.5)
    bpy.data.objects[f"plank{i}"].location.x = 0
TILE = [plastic(f"tile{i}", c, 0.22, 0.4) for i, c in enumerate(((0.17, 0.23, 0.24), (0.14, 0.19, 0.20), (0.20, 0.26, 0.27)))]
for v in range(3):
    plain(f"tiles{v}", lambda bm, v=v: [rbox(bm, -100 + 8 * i, 4 + 8 * j, 3.8, 3.8, 0.4, 52.0, 53.0, "Y", 2) for i in range(26) for j in range(12) if (i * 7 + j * 5 + i * j) % 3 == v], (TILE[v],), coll=C_ENV, smooth_angle=0.5)
plain("grout", lambda bm: box(bm, (-140, 52.7, -4), (140, 56, 140)), (plastic("grout", (0.20, 0.18, 0.15), 0.9),), coll=C_ENV)
plain("shelf", lambda bm: (rbox(bm, 0, 42, 95, 8.5, 0.4, 47, 49.2, "Z", 2), *[box(bm, (x - 1, 38, 39), (x + 1, 51.5, 47)) for x in (-52, 0, 52)]), (SHELFW,), coll=C_ENV, smooth_angle=0.5)
JG = [plastic(f"jar{i}", c, 0.3, 0.4) for i, c in enumerate(((0.42, 0.13, 0.04), (0.50, 0.36, 0.16), (0.07, 0.12, 0.16), (0.45, 0.40, 0.32), (0.10, 0.15, 0.06)))]
for i, x in enumerate(range(-66, 72, 11)):
    h_, r_ = (13, 9, 16, 11, 8)[i % 5], (4.2, 4.8, 3.5, 4.4, 4.9)[i % 5]
    plain(f"jar_{i}", lambda bm, x=x: lathe(bm, [(0, 49.3), (r_ * .92, 49.3), (r_, 50), (r_, 49.3 + h_ * .8), (r_ * .75, 49.3 + h_ * .93), (r_ * .75, 49.3 + h_), (0, 49.3 + h_)], 40, "Z", (x, 42, 0)), (JG[(i * 3) % 5],), coll=C_ENV, smooth_angle=0.6)
    plain(f"jlid_{i}", lambda bm, x=x: cylZ(bm, 49.35 + h_, 51 + h_, r_ * .85, (x, 42), 32), (SHELFW,), coll=C_ENV, smooth_angle=0.5)
# 檯面小物
def paddle_fill(bm):
    pts = [(-3.1 * math.sin(q) * (1 if math.cos(q) > 0 else 1), 5.2 * math.cos(q)) for q in [2 * math.pi * j / 40 for j in range(40)]]
    prism(bm, pts, 0.25, 0.75, "Z"); rbox(bm, 0, -11.5, 0.95, 7.5, 0.8, 0.2, 0.95, "Z")
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(62), 3, "Z"), verts=bm.verts); bmesh.ops.translate(bm, vec=(-19, -21, 0), verts=bm.verts)


plain("ricepaddle", paddle_fill, (plastic("paddle_w", (0.62, 0.40, 0.20), 0.5),), coll=C_ENV, smooth_angle=0.6)


def spill(bm):
    rg = random.Random(3)
    for _k in range(46):
        vs = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)["verts"]; m_ = Matrix.Translation((-8 + rg.gauss(0, 7), -23 + rg.gauss(0, 4), 0.2)) @ Matrix.Rotation(rg.uniform(0, 6.3), 4, "Z") @ Matrix.Diagonal((0.5, 0.18, 0.18, 1))
        for v in vs:
            v.co = m_ @ v.co


plain("spill", spill, (CREAM,), coll=C_ENV, smooth_angle=3)
BW = plastic("bowl", (0.09, 0.15, 0.30), 0.2, 0.6)
bowl = lambda bm, c, k: lathe(bm, [(0, 0.0), (3.0 * k, 0.0), (3.2 * k, 0.9 * k), (6.0 * k, 4.6 * k), (6.6 * k, 6.6 * k), (6.3 * k, 6.7 * k), (5.6 * k, 4.8 * k), (2.6 * k, 1.5 * k), (0, 1.4 * k)], 64, "Z", (c[0], c[1], 0))
plain("bowl1", lambda bm: bowl(bm, (-25, 12), 1.0), (BW,), coll=C_ENV, smooth_angle=0.8)
plain("bowl2", lambda bm: bowl(bm, (33, 30), 1.05), (plastic("bowl_r", (0.45, 0.07, 0.04), 0.2, 0.6),), coll=C_ENV, smooth_angle=0.8)
plain("sticks", lambda bm: [tube(bm, [(-33, 9 + 1.4 * j, 7.1), (-15, 13 + 1.0 * j, 7.1)], 0.3, 10) for j in range(2)], (SHELFW,), coll=C_ENV)
plain("board", lambda bm: rbox(bm, -36, 17, 13, 17, 2.5, 47.6, 49.6, "Y"), (wood("board", (0.30, 0.15, 0.06), (0.46, 0.26, 0.11)),), coll=C_ENV, smooth_angle=0.5)
plain("bottle", lambda bm: lathe(bm, [(0, 0), (3.4, 0), (3.6, 0.6), (3.6, 13), (1.5, 18), (1.3, 22), (0, 22)], 40, "Z", (25, 38, 0)), (plastic("soy", (0.10, 0.025, 0.012), 0.12, 0.6),), coll=C_ENV, smooth_angle=0.6)
plain("bcap", lambda bm: cylZ(bm, 22, 24.5, 1.7, (25, 38), 24), (RED,), coll=C_ENV, smooth_angle=0.5)
plain("ricebag", lambda bm: rbox(bm, -17, 38, 8.5, 5.0, 3.5, 0, 24, "Z", 6), (plastic("sack", (0.55, 0.46, 0.33), 0.85),), coll=C_ENV, smooth_angle=0.6)
plain("bagband", lambda bm: rbox(bm, -17, 38, 8.6, 5.1, 3.55, 9, 16, "Z", 6), (plastic("sackb", (0.50, 0.10, 0.05), 0.8),), coll=C_ENV, smooth_angle=0.6)
plain("potplant", lambda bm: lathe(bm, [(0, 0), (4.5, 0), (6, 9), (5.2, 9), (0, 8)], 40, "Z", (47, 40, 0)), (plastic("terra", (0.42, 0.16, 0.07), 0.7),), coll=C_ENV, smooth_angle=0.5)


def leaves(bm):
    rg = random.Random(5)
    for _k in range(70):
        a, t = rg.uniform(0, 6.28), rg.uniform(0.3, 1.2); L0 = rg.uniform(8, 17)
        b0 = Vector((47, 40, 8)); d = Vector((math.cos(a) * math.sin(t), math.sin(a) * math.sin(t), math.cos(t))); s_ = d.cross(Vector((0, 0, 1))).normalized() * 1.0
        p1, p2 = b0 + d * L0 * .55, b0 + d * L0 + Vector((0, 0, -2.0)); v = [bm.verts.new(q) for q in (b0, p1 + s_, p2, p1 - s_)]
        bm.faces.new((v[0], v[1], v[3])); bm.faces.new((v[1], v[2], v[3]))


plain("leaves", leaves, (plastic("leaf", (0.09, 0.22, 0.05), 0.5),), coll=C_ENV, smooth_angle=3.0)
plain("undershelf", lambda bm: box(bm, (-60, 40, 46.2), (60, 41.2, 46.9)), (glow("ledstrip", (1.0, 0.62, 0.30), 2.2),), coll=C_ENV)

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.55, 0.60, 0.72, 1); bg.inputs["Strength"].default_value = P.get("world_k", 0.24)


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    try:
        ld.use_shadow_jitter = True
    except Exception:
        pass
    stat("lights")
    return ob


area("window", (-85, -45, 70), (0, 0, 12), 45, P.get("win_w", 2.1e5), (1.0, 0.84, 0.64))
area("fill", (60, -95, 45), (0, 0, 12), 60, P.get("fill_w", 3.2e4), (0.80, 0.88, 1.0))
area("rim", (45, 45, 60), (0, 0, 18), 25, P.get("rim_w", 1.0e5), (1.0, 0.72, 0.42))
area("led", (0, 40, 45), (0, 44, 0), 60, P.get("led_w", 7e3), (1.0, 0.66, 0.36))
INNER = area("inner", (-26, -34, 20), (0, 0, 7), 10, 1.0, (1.0, 0.92, 0.82))
HEATL = bpy.data.lights.new("heat", "POINT"); HEATL.color = (1.0, 0.25, 0.05); HEATL.shadow_soft_size = 2.0
_h = bpy.data.objects.new("heat", HEATL); sc.collection.objects.link(_h); _h.location = (0, -1.5, 8.2)

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 2000
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
EXT = ((62, -92, 36), (3.5, 0, 13.0), 52)
SHOTS = [(1, *EXT), (16, (60, -92, 35), (3.5, 0, 13.0), 53), (76, (12, -92, 25), (0.8, 0, 13.4), 51), (108, (3, -84, 23), (1.8, 0, 15.2), 46), (142, (-2, -78, 22), (2.0, 0, 15.2), 43.5),
         (168, (5, -72, 13), (2.6, 0, 11.6), 44.5), (206, (8, -70, 12), (2.6, 0, 11.2), 45), (232, (0, -78, 19), (2.0, 0, 13.4), 45), (258, (-3, -76, 17), (2.0, 0, 13.0), 44),
         (280, (5, -68, 12), (2.5, 0, 11.2), 41.8), (304, (8, -69, 12), (2.6, 0, 10.8), 42.3), (332, (44, -82, 20), (4.0, 0, 11.0), 53), (376, (34, -66, 62), (0.5, 0, 18.5), 47),
         (412, (22, -68, 64), (0.2, 0, 19), 49), (446, (54, -90, 40), (3.2, 0, 13.6), 52), (NF, *EXT)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    CURVES.append((ys, pchip_slopes(_SX, ys)))
RELEASED_COL, BLUE_COL = Vector((0.55, 0.10, 0.03)), Vector(C_BLUE)
FB, FCAP = nodes_of(FERR)[3], cap_node(FERR)


def lerp3(a, b__, t):
    return [x + (y - x) * t for x, y in zip(a, b__)]


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    s, T = stuck(f), temp(f)
    a = A1 * (2 * s - 1)                          # 桿子角度：左端往上為正
    LEV.rotation_euler = (0, a, 0)
    z0 = ZP + XP * math.sin(a)                    # 磁鐵那一端的高度
    MG.location = (0, 0, z0 - (ZP + DZ / 2))
    zs = ZP + (XP - XS) * math.sin(a)
    SPR.scale = (1, 1, (zs + 0.35 - 1.75) / SPR_L)
    zc = ZP - 3.6 * math.sin(a) - 0.45     # 桿子在接點上方的下緣
    LEAF.rotation_euler = (0, -math.atan2(min(5.7, max(4.69, zc)) - 4.8, 2.8) * -1, 0)
    on = ss((s - 0.86) / 0.12)
    warm = ss((f - 30) / 40) if f < 200 else 1.0
    glow_k = on * warm if f <= F_SNAP else (1 - ss((f - F_SNAP - 4) / 11))
    E_COIL.default_value = 5.0 * glow_k
    cn = cap_node(COIL_M); cn.inputs["Emission Color"].default_value = (*lerp3((0.12, 0.05, 0.03), (1.0, 0.16, 0.012), glow_k), 1); cn.inputs["Emission Strength"].default_value = 0.5 + 4.5 * glow_k
    E_WIRE.default_value = 1.6 * on
    HEATL.energy = P.get("heat_w", 2200) * glow_k * ramp(f, F_CUT_A[0], F_CUT_B[1])
    SPARK.scale = (1.0,) * 3 if F_SNAP + 2.5 < f < F_SNAP + 6 else (0.0001,) * 3
    LAMPS["cook"].default_value = 3.0 * on; LAMPS["warm"].default_value = 2.0 * (1 - on)
    # 剖切
    for g, (a_, b__) in (("A", F_CUT_A), ("B", F_CUT_B)):
        v = -15.0 + 15.0 * ramp(f, a_, b__) * (1 - ramp(f, *F_SHUT))
        for n in CLIP[g]:
            n.outputs[0].default_value = v if v > -14.9 else -80.0
    # 飯在內鍋切開前就先切好（還被內鍋擋著），不然切到一半會看到米浮在水上
    for n in CLIP["C"]:
        n.outputs[0].default_value = 0.0 if F_CUT_B[0] - 2 <= f < F_SHUT[1] - 5 else -80.0
    # 溫度：錶、感溫磁鐵變色、鍋底變紅
    NEED.rotation_euler = (0, -dial_ang(T + (0.25 * math.sin(f * 0.9) if 100 <= f <= F_CLIMB[0] else 0)), 0)
    h = ss((T - 101) / 17)
    FB.inputs["Base Color"].default_value = (*lerp3(C_BLUE, (0.85, 0.12, 0.02), h), 1)
    FCAP.inputs["Emission Color"].default_value = (*lerp3((0.01, 0.16, 1.0), (1.0, 0.09, 0.012), h), 1); FCAP.inputs["Base Color"].default_value = (*lerp3((0.01, 0.11, 0.45), (0.45, 0.07, 0.01), h), 1)
    POT.node_tree.nodes["heat"].outputs[0].default_value = h
    for n_ in ("t100", "dial_tag"):
        bpy.data.objects[n_].hide_render = f < 97 or f > 338      # 內鍋還沒切開前會擋到牌子
    E_ZONE.default_value = 0.45 * h
    fk = (1 - ss((T - 104) / 13)) * s * ramp(f, 148, 166) * (1 - ramp(f, 212, 226) * (1 - ramp(f, 256, 270)))
    FIELD_E.default_value = 3.2 * fk * (0.8 + 0.2 * math.sin(f * 0.5)); FIELD_A.default_value = min(1.0, fk * 1.2)
    for o in FO:
        o.hide_render = fk < 0.01
    # 水和飯
    reset = f > 447
    dry = 0.0 if reset else ss((f - F_DRY[0]) / (F_DRY[1] - F_DRY[0]))
    swell = 0.0 if reset else ss((f - 100) / 146)
    GRAIN.data.shape_keys.key_blocks["dry"].value = 1 - swell
    ch = (H_D + (H_C - H_D) * swell)
    CORE_O.scale = (1, 1, ch / H_C * 0.97)
    wl = WL0 * (1 - dry)
    boil = ss((T - 85) / 15) * (1 - dry) if f < F_CLIMB[0] else 0.0
    vis = wl > 0.12
    WAT.hide_render = WSURF.hide_render = not vis
    WAT.scale = (1, 1, max(0.02, wl))
    for v, c in zip(WSURF.data.vertices, WS0):
        w = 0.17 * boil * (math.sin(c.x * 1.7 + f * 0.42) + 0.7 * math.sin(c.x * 2.9 - f * 0.55 + 1))
        v.co = (c.x, c.y, c.z + w)
    WSURF.data.update(); WSURF.location.z = ZB + wl
    for o, x, ph, r_, per, wob in BUBS:
        u = (f / per + ph) % 1.0
        z = ZB + 0.3 + u * max(0.0, wl - 0.45)
        k = r_ * (0.5 + 0.6 * u) * boil * min(1.0, u * 8, (1 - u) * 14)
        o.hide_render = k < 0.02 or not vis
        o.scale = (k + 1e-4,) * 3; o.location = (max(-9.9, min(9.9, x + 0.25 * math.sin(u * 9 + wob))), -0.35, z)
    # 鍋蓋：先往上再往左後方讓開
    lo = ramp(f, *F_LID) * (1 - ramp(f, *F_LIDC))
    LID.location = (-27 * ss((lo - 0.25) / 0.75), 9 * ss((lo - 0.25) / 0.75), 13 * ss(lo / 0.7) if lo < 0.7 else 13.0)
    LID.rotation_euler = (0, -0.75 * ss((lo - 0.2) / 0.8), 0)
    # 手指
    zt = ZP - (XE + 0.6) * math.sin(a) + 0.55
    away = ramp(f, *F_AWAY) * (1 - ramp(f, *F_HAND))
    HAND.location = (XP + (XE + 0.6) * math.cos(a) + 26 * away, -0.6 - 6 * away, zt + 22 * away)
    # 鏡頭
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    cam.data.lens = v[6]
    d = la - tt
    hk = P.get("shake", 0.0012) * d.length * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20)
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    cam.location = la; tgt.location = tt
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = 2.0
    cam.data.dof.aperture_fstop = P.get("fstop", 0.10)
    INNER.data.energy = P.get("inner_w", 7e3) * ramp(f, *F_CUT_A) * (1 - ramp(f, *F_SHUT))
    q_ = cam.rotation_euler.copy()
    for o, kind, ph, x, y, wob in STEAM:
        if kind == "vent":
            u = (f / 46 + ph) % 1.0; k = ramp(f, 22, 60) * (1 - ramp(f, 240, 290)); al_ = 0.55
            loc = (VENT[0] + 1.6 * u * math.sin(wob + u * 3) + 2 * u, VENT[1], 25.8 + 17 * u); sz = 1.3 + 5.5 * u
            k *= 1 - 0.6 * ramp(f, 46, 72)
        else:
            u = (f / 62 + ph) % 1.0; k = ramp(f, 362, 384) * (1 - ramp(f, 428, 446)); al_ = 0.62
            loc = (x + 2.2 * math.sin(wob + u * 3.4), y, 19.5 + 22 * u); sz = 3.2 + 6.0 * u
        al2 = al_ * k * min(1.0, u * 5) * (1 - u) ** 1.2
        o.hide_render = al2 < 0.004
        o.location = loc; o.scale = (sz * 0.8, sz * 1.25, 1); o.rotation_euler = q_; o.color = (1, 1, 1, al2)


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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "rice_cooker.blend"))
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
