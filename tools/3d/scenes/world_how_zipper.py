"""拉鍊怎麼咬合（2026-12-24，頻道 B「How It Works 3D」，20 秒循環格式）。
真實情境：外套前襟的金屬拉鍊正在往上拉。一次一件事：
  1 切掉拉頭前板：裡面是 Y 形通道，兩排齒從上面兩條岔路進來，被橘色側壁擠到一起
  2 齒從中間切開：每顆齒上面有凸點、下面有凹槽，凸點卡進上一顆的凹槽
  3 往兩邊扯：凸點頂住凹槽壁，拉不開
  4 拉頭往下：紅色楔子從中間把兩排撬開 → 整條拉開 → 再往上拉，接回第 1 格
所有齒、布、車線都由一個量 p(f)（拉頭位置）算：齒固定在布帶上，布帶照「直線→圓弧→斜線」的弧長曲線走，
彎的地方齒頭像扇子張開才進得去（bvh 量過兩排不互相穿過，見 stats.json）。
簡化：齒畫得大、數量少，凸點和間隙放大；側拉的位移放大；沒畫手。單位 mm；拉鍊沿 Z、觀眾在 -Y。
用法：Blender -b --factory-startup -noaudio -P world_how_zipper.py -- params.json outdir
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


def clipped(m, group="S", cap=(0.95, 0.17, 0.004), k_emit=0.55, zheat=None):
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
    L.new(math_("MULTIPLY", math_("ADD", math_("MULTIPLY", wv.outputs["Fac"], 0.0), 1.0), k_emit), k.inputs["Emission Strength"])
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



import numpy as np
from mathutils.bvhtree import BVHTree

ORANGE = (0.95, 0.17, 0.004)
C_GOLD, C_BLUE, C_RED = (0.92, 0.50, 0.10), (0.05, 0.25, 0.85), (0.80, 0.03, 0.02)
SLM = clipped(mt("slider", (0.50, 0.51, 0.54), 0.20, 0.34), "S", ORANGE, 0.85)
WEDGE = clipped(plastic("wedge", C_RED, 0.3, 0.3), "S", (1.0, 0.03, 0.015), 0.85)
PULLM = clipped(mt("puller", (0.50, 0.51, 0.54), 0.2, 0.34), "S", ORANGE, 0.85)
CORDM = clipped(plastic("cord", (0.75, 0.16, 0.02), 0.7), "S", (0.6, 0.12, 0.01), 0.5)
TG = clipped(mt("tooth_gold", (1.0, 0.60, 0.14), 0.24, 0.36, 0.72, 0.03), "T", (1.0, 0.44, 0.015), 0.80)
TB = clipped(mt("tooth_blue", C_BLUE, 0.22, 0.34, 0.75, 0.04), "T", (0.015, 0.17, 1.0), 0.95)
NG = clipped(mt("nib_gold", (1.0, 0.60, 0.14), 0.24, 0.36, 0.72, 0.03), "T", (1.0, 0.80, 0.36), 0.95)
NB = clipped(mt("nib_blue", C_BLUE, 0.22, 0.34, 0.75, 0.04), "T", (0.36, 0.66, 1.0), 0.95)

# ---------------- 尺寸（mm，加粗的示範拉鍊） ----------------
PITCH, TH = 3.6, 1.5                  # 同一排的齒距、齒厚；兩排錯開半個齒距
D0 = 2.6                              # 咬合時布帶邊到中線的距離
TIP = 4.0                             # 齒頭伸出布帶邊多少（超過中線 1.4）
NIB_H, NIB_R, HOL_D, HOL_R = 0.72, 0.60, 0.84, 0.88
R_BEND, TH_MAX = 9.0, math.radians(26)
S_IN = R_BEND * TH_MAX                # 圓弧長度（在拉頭裡）
SL_LO, SL_HI = -8.0, 16.0             # 拉頭本體沿布帶方向的範圍

# ---------------- 布帶曲線：θ(s)、C(s)，s＝離咬合點的弧長 ----------------
_s = np.linspace(-320, 320, 64001)
_th = np.where(_s < 0, 0, np.where(_s < S_IN, _s / R_BEND, TH_MAX))
_u = np.clip((_s - 20) / 90, 0, 1); _th = _th - math.radians(11) * (_u * _u * (3 - 2 * _u))
_ds = _s[1] - _s[0]
_cx = np.concatenate(([0], np.cumsum(np.sin((_th[1:] + _th[:-1]) / 2)) * _ds))
_cz = np.concatenate(([0], np.cumsum(np.cos((_th[1:] + _th[:-1]) / 2)) * _ds))
_i0 = int(np.searchsorted(_s, 0)); _cx -= _cx[_i0]; _cz -= _cz[_i0]


_ths = np.convolve(np.pad(_th, 1200, mode="edge"), np.hanning(2401) / np.hanning(2401).sum(), "valid")      # 布比較硬：折彎比布帶邊緩


def curve(s):
    return np.interp(s, _s, _cx), np.interp(s, _s, _cz), np.interp(s, _s, _th)


# ---------------- 齒 ----------------
def make_tooth(name, mats, mirror):
    body = tmp_obj(name + "_b", lambda bm: (rbox(bm, (TIP - 1.6) / 2, 0, (TIP + 1.6) / 2, 2.0, 0.95, -TH / 2, TH / 2, "Z", 8),
                   bmesh.ops.bevel(bm, geom=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-5], offset=0.16, segments=3, affect="EDGES", profile=0.6)))
    slot = tmp_obj("slot", lambda bm: box(bm, (-3, -0.52, -3), (0.45, 0.52, 3)))

    def oval(bm, prof):
        vs = lathe(bm, prof, 40, "Z", (D0, 0, 0))
        for v in vs:
            v.co.y *= 1.75
    z = TH / 2
    hol = tmp_obj("hol", lambda bm: oval(bm, [(0, -z - 1), (HOL_R, -z - 1), (HOL_R, -z), (HOL_R - 0.10, -z + HOL_D - 0.22), (HOL_R - 0.30, -z + HOL_D), (0, -z + HOL_D)]))
    nib = tmp_obj("nib", lambda bm: oval(bm, [(0, z - 0.2), (NIB_R, z - 0.2), (NIB_R, z), (NIB_R - 0.06, z + NIB_H - 0.24), (NIB_R - 0.26, z + NIB_H), (0, z + NIB_H)]))
    dummy = [bpy.data.materials.new(f"d{i}") for i in range(2)]
    body.data.materials.append(dummy[0]); slot.data.materials.append(dummy[0]); hol.data.materials.append(dummy[0]); nib.data.materials.append(dummy[1])
    for op, c in (("DIFFERENCE", slot), ("DIFFERENCE", hol), ("UNION", nib)):
        bool_mod(body, op, c)
        body.modifiers[-1].material_mode = "TRANSFER" if hasattr(body.modifiers[-1], "material_mode") else "INDEX"
    me = bake(body)
    for o in (body, slot, hol, nib):
        bpy.data.objects.remove(o)
    names = [m.name if m else "" for m in me.materials]
    nibs = [names[p.material_index].startswith("d1") if names else False for p in me.polygons]
    bm = bmesh.new(); bm.from_mesh(me)
    if mirror:
        for v in bm.verts:
            v.co.x = -v.co.x
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    out = bpy.data.meshes.new(name); bm.to_mesh(out); bm.free()
    out.materials.clear()
    for m in mats:
        out.materials.append(m)
    for p, n in zip(out.polygons, nibs):
        p.use_smooth = True; p.material_index = 1 if (n and p.center.z > z - 0.02) else 0
    out.set_sharp_from_angle(angle=0.7)
    return out


ME_L, ME_R = make_tooth("tooth_L", (TG, NG), False), make_tooth("tooth_R", (TB, NB), True)
TEETH = []
M_LO, M_HI = -150, 170
for side, me in ((-1, ME_L), (1, ME_R)):
    n = int((M_HI - M_LO) / PITCH)
    for i in range(n):
        o = bpy.data.objects.new(f"t{'L' if side < 0 else 'R'}{i:03d}", me); C_MAIN.objects.link(o)
        TEETH.append((o, side, M_LO + PITCH * (i + (0.5 if side > 0 else 0))))
T_M = np.array([t[2] for t in TEETH])
stat("teeth", len(TEETH))


def tooth_mats(p, tug=0.0, only=None):
    x, z, th = curve(T_M - p)
    out = []
    for k, (o, side, m) in enumerate(TEETH):
        if only and not (only[0] < m - p < only[1]):
            continue
        c, s = math.cos(th[k]), math.sin(th[k])
        X = side * (D0 + x[k] + 0.13 * tug * math.exp(-((m - TUG_Z) / 26) ** 2)); Z = p + z[k]
        # 左排：+x 朝中線；右排網格已鏡射（-x 朝中線）
        R = Matrix(((c, 0, side * s, X), (0, 1, 0, 0), (-side * s, 0, c, Z), (0, 0, 0, 1)))
        out.append((k, R))
    return out


# ---------------- 拉頭（跟著 p 走） ----------------
SL = empty("slider_root")


def offs(s, w):
    """右半邊：布帶邊往外 w 的點（x, z）。w<0＝往中線。"""
    x, z, th = (float(q) for q in curve(s))
    return (D0 + x + w * math.cos(th), z - w * math.sin(th))


SS = [SL_LO + (SL_HI - SL_LO) * i / 40 for i in range(41)]
WI, WO = 1.95, 3.35


def flange(bm, sg, y0, y1):
    inn, out = [offs(s, WI) for s in SS], [offs(s, WO) for s in SS]
    pts = [(sg * x, z) for x, z in inn + out[::-1]]
    prism(bm, pts, y0, y1, "Y")


def plate_pts(g=0.0):
    out = [offs(s, WO + g) for s in SS]
    x1, z1 = out[-1]; x0, z0 = out[0]
    top = [(x1 * math.cos(a), z1 + 3.2 * math.sin(a) ** 0.8) for a in [math.pi / 2 * i / 12 for i in range(1, 13)]]
    bot = [(x0 * math.cos(a), z0 - 1.6 * math.sin(a)) for a in [math.pi / 2 * i / 8 for i in range(8, 0, -1)]]
    half = bot + out + top
    return half + [(-x, z) for x, z in half[-2:0:-1]]


def bev(bm, w, seg=3):
    es = [e for e in bm.edges if abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-5 and len(e.link_faces) == 2 and any(len(f.verts) > 4 for f in e.link_faces)]
    bmesh.ops.bevel(bm, geom=es, offset=w, segments=seg, affect="EDGES", profile=0.55)


YP = 2.65                                          # 前後板內側
plain("sl_front", lambda bm: (prism(bm, plate_pts(), -YP - 1.35, -YP, "Y"), bev(bm, 0.45)), (SLM,), SL, 0.5)
plain("sl_back", lambda bm: (prism(bm, plate_pts(), YP, YP + 1.35, "Y"), bev(bm, 0.45)), (SLM,), SL, 0.5)
plain("sl_walls", lambda bm: [flange(bm, sg, a, b) for sg in (-1, 1) for a, b in ((-YP + 0.05, -0.75), (0.95, YP + 0.1))], (SLM,), SL, 0.5)
# 楔子：夾在兩排齒頭中間，照齒頭走過的包絡線往內留 0.35
W_IN = -(TIP + 0.35)
_wp = [offs(s, W_IN) for s in np.linspace(0, 19, 90)]
_wp = [(x, z) for x, z in _wp if x > 0.32]
Z_TIP = _wp[0][1] - 0.9
_wp = [q for q in _wp if q[1] < curve(SL_HI)[1] + 1.2]
wpts = [(0.0, Z_TIP)] + _wp + [(-x, z) for x, z in _wp[::-1]]
plain("wedge", lambda bm: prism(bm, wpts, -YP + 0.05, YP - 0.06, "Y"), (WEDGE,), SL, 0.5)
STATS["wedge_tip_mm"] = round(Z_TIP, 2)
# 拉環座＋拉片＋繩
BZ = 5.5
plain("bail", lambda bm: tube(bm, catmull([(0, -YP - 1.0, BZ - 5), (0, -YP - 3.2, BZ - 4.2), (0, -YP - 4.3, BZ), (0, -YP - 3.2, BZ + 4.2), (0, -YP - 1.0, BZ + 5)], 8), 0.75, 20), (SLM,), SL, 1.0)
PUL = empty("pull_pivot", (0, -YP - 3.0, BZ), SL)


def pull_fill(bm):
    prism(bm, rrect_pts(0, -13.5, 3.6, 14.5, 2.6, 8), -0.7, 0.7, "Y"); bev(bm, 0.3)


_pb = tmp_obj("pb", pull_fill); _pc = tmp_obj("pc", lambda bm: (rbox(bm, 0, -1.6, 1.9, 1.9, 1.4, -3, 3, "Y", 8), rbox(bm, 0, -24.3, 1.9, 1.5, 1.2, -3, 3, "Y", 8)))
bool_mod(_pb, "DIFFERENCE", _pc); _pm = bake(_pb); bpy.data.objects.remove(_pb); bpy.data.objects.remove(_pc)
_po = bpy.data.objects.new("puller", _pm); C_MAIN.objects.link(_po); _po.parent = PUL; _pm.materials.clear(); finish(_po, (PULLM,), 0.5)
plain("pull_grip", lambda bm: [rbox(bm, 0, -8 - 1.7 * i, 2.7, 0.45, 0.4, y, y + 0.5, "Y", 4) for i in range(8) for y in (-1.05, 0.55)], (PULLM,), PUL, 0.5)
plain("cord", lambda bm: [tube(bm, catmull([(sg * 0.8, 0, -24.0), (sg * 1.9, 0, -28), (sg * 1.5, 0.2, -36), (sg * 1.3, 0, -46), (sg * 1.2, 0, -52)], 8), 1.05, 16) for sg in (-1, 1)], (CORDM,), PUL, 1.0)
plain("cordtoggle", lambda bm: lathe(bm, [(0, -60), (2.4, -60), (3.2, -58.8), (3.3, -52), (2.6, -50.4), (0, -50.4)], 32, "Z"), (clipped(plastic("toggle", (0.03, 0.03, 0.033), 0.45, 0.2), "S", (0.05, 0.05, 0.05), 0.4),), PUL, 0.6)

# ---------------- 布：所有布件都寫成 (m, w, y) 座標，再一起彎 ----------------
WARP = []          # (物件, side, m, w, y)
LAM = 5.0
TUG_Z = 30.0


def warp(side, m, w, y, p, tug):
    x, z, th = curve(m - p)
    k_ = np.clip((w - 4) / 6, 0, 1); th = th * (1 - k_) + np.interp(m - p, _s, _ths) * k_
    e1, e2 = 1 - np.exp(-np.maximum(w, 0) / LAM), 1 - np.exp(-2 * np.maximum(w, 0) / LAM)
    neg = np.minimum(w, 0)
    dx = np.maximum(w, 0) - (1 - np.cos(th)) * (LAM / 2) * e2 + neg * np.cos(th)
    dz = -np.sin(th) * LAM * e1 - neg * np.sin(th)
    s = m - p
    X = D0 + x + dx
    pull = tug * np.exp(-((m - TUG_Z) / 26) ** 2)
    X = X + pull * (0.13 + np.clip(w, 0, 40) * 0.11)
    Z = p + z + dz
    out = np.clip((w - 6) / 20, 0, 1)
    Y = y + w * w / 420.0
    Y = Y - 2.6 * np.exp(-((s - 5) / 11) ** 2) * np.exp(-((w - 15) / 8) ** 2)                 # 彎折處的布往外鼓
    q = m + 37 * (side > 0)
    fold = 1.1 * np.sin(q * 0.085 + w * 0.10) + 0.9 * np.sin(q * 0.17 - w * 0.13 + 1.3) + 0.5 * np.sin(q * 0.33 + w * 0.05 + 2)
    Y = Y + out * fold * (1 - 0.6 * np.minimum(pull, 1)) + out * pull * 0.7 * np.sin(m * 0.62 + side) * np.exp(-((w - 20) / 12) ** 2)
    return np.stack([side * X, Y, Z], 1)


def add_warp(name, side, co, faces, mats, uv=True, smooth=True, coll=None):
    co = np.asarray(co, float)
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(c) for c in co], [], faces)
    if side < 0:
        me.flip_normals()
    if uv:
        a = me.attributes.new("mw", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", np.stack([co[:, 1], co[:, 0], co[:, 2]], 1).astype(np.float32).ravel())
    ob = bpy.data.objects.new(name, me); C_MAIN.objects.link(ob)
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = smooth
    stat("objects"); stat("faces", len(faces))
    WARP.append((ob, side, co[:, 0], co[:, 1], co[:, 2]))
    return ob


def sheet(m0, m1, dm, prof):
    """沿 m 掃一個 (w, y) 封閉外形（有厚度的布）。"""
    ms = np.arange(m0, m1 + dm / 2, dm); n = len(prof)
    co = [(m, w, y) for m in ms for w, y in prof]
    fs = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(ms) - 1) for j in range(n)]
    return co, fs


def cloth(name, col, col2, per, bump=0.35, rough=0.85, sheen=0.3):
    """斜紋布：用 (w, m) 座標畫經緯，跟著布一起彎。"""
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "mw"
    def wave(rot, sc_):
        mp = N.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, rot); L.new(at.outputs["Vector"], mp.inputs["Vector"])
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "X"; wv.inputs["Scale"].default_value = 0.314 / sc_ ; wv.inputs["Distortion"].default_value = 0.6; wv.inputs["Detail Scale"].default_value = 3
        L.new(mp.outputs[0], wv.inputs["Vector"]); return wv.outputs["Fac"]
    a, c = wave(math.radians(58), per), wave(math.radians(-32), per * 1.6)
    mu = N.new("ShaderNodeMath"); mu.operation = "MULTIPLY_ADD"; L.new(c, mu.inputs[0]); mu.inputs[1].default_value = 0.35; L.new(a, mu.inputs[2])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.09; nz.inputs["Detail"].default_value = 6; L.new(at.outputs["Vector"], nz.inputs["Vector"])
    mx = N.new("ShaderNodeMath"); mx.operation = "MULTIPLY_ADD"; L.new(mu.outputs[0], mx.inputs[0]); mx.inputs[1].default_value = 0.42; ns = N.new("ShaderNodeMath"); ns.operation = "MULTIPLY_ADD"; L.new(nz.outputs["Fac"], ns.inputs[0]); ns.inputs[1].default_value = 0.45; ns.inputs[2].default_value = 0.28; L.new(ns.outputs[0], mx.inputs[2])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0.35, (*col2, 1); e[1].position, e[1].color = 1.0, (*col, 1)
    L.new(mx.outputs[0], cr.inputs["Fac"]); L.new(cr.outputs[0], b.inputs["Base Color"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.15; L.new(mu.outputs[0], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Sheen Weight"].default_value = sheen; b.inputs["Sheen Roughness"].default_value = 0.5
    return m


JACKET = cloth("jacket", (0.150, 0.175, 0.085), (0.085, 0.100, 0.046), 0.75, 0.4)
TAPE = cloth("tape", (0.036, 0.038, 0.046), (0.026, 0.027, 0.033), 0.40, 0.14)
THREAD = plastic("thread", (0.72, 0.52, 0.24), 0.65)
SNAPM = mt("snap", (0.55, 0.42, 0.24), 0.22, 0.36)
JW = [6.6, 6.9, 7.6, 8.4, 9.5, 11, 13, 15, 17, 19, 22, 25, 29, 33, 38, 43, 49, 55, 62, 70, 80, 92, 106, 120]
jprof = [(6.9, 0.15), (6.55, -0.35), (6.55, -1.1), (6.9, -1.65), (7.6, -1.85)] + [(w, -1.9) for w in JW[3:]] + [(w, 0.3) for w in JW[::-1][:-3]]
for sd in (-1, 1):
    n_ = "L" if sd < 0 else "R"
    tw = [-0.3, 0.2, 1, 2, 3, 4, 5, 6, 7.5, 9.5, 12]
    co, fs = sheet(M_LO - 5, M_HI + 5, 0.8, [(w, -0.25 if w > 0 else -0.1) for w in tw] + [(w, 0.42 if w > 0 else 0.25) for w in tw[::-1]])
    ob_t = add_warp("tape" + n_, sd, co, fs, (TAPE,))
    co, fs = sheet(M_LO - 5, M_HI + 5, 1.6, jprof)
    add_warp("jacket" + n_, sd, co, fs, (JACKET,))
    # 車線：一針一顆小膠囊
    bm = bmesh.new()
    for w0 in (9.6, 13.2):
        m_ = M_LO
        while m_ < M_HI:
            vs = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=8, radius=1.0)["verts"]
            for v in vs:
                v.co = Vector((m_ + v.co.x * 1.35, w0 + v.co.y * 0.32 + 0.10 * v.co.x, -2.0 + v.co.z * 0.26))
            m_ += 3.4
    me = bpy.data.meshes.new("x"); bm.to_mesh(me); bm.free()
    add_warp("stitch" + n_, sd, [v.co[:] for v in me.vertices], [tuple(p.vertices) for p in me.polygons], (THREAD,))
    # 胸前口袋：貼袋＋袋蓋＋車線＋按扣
    def patch(m0, m1, w0, w1, y0, y1, r_=3, dm=1.6):
        ms = np.arange(m0, m1 + 0.01, (m1 - m0) / max(2, round((m1 - m0) / dm))); ws = np.arange(w0, w1 + 0.01, (w1 - w0) / max(2, round((w1 - w0) / dm)))
        nm, nw = len(ms), len(ws)
        def edge(m, w):
            d = min(m - m0, m1 - m, w - w0, w1 - w); return min(1.0, d / 1.0)
        co = [(m, w, y1 + (y0 - y1) * (1 - edge(m, w)) ** 2 * 0.9) for m in ms for w in ws]
        fs = [(i * nw + j, i * nw + j + 1, (i + 1) * nw + j + 1, (i + 1) * nw + j) for i in range(nm - 1) for j in range(nw - 1)]
        return co, fs
    for k_, base in enumerate((30, -95)):
        co, fs = patch(base - 48, base, 26, 72, -1.9, -3.1); add_warp(f"pocket{n_}{k_}", sd, co, fs, (JACKET,))
        co, fs = patch(base - 14, base + 5, 24.5, 73.5, -2.8, -4.4); add_warp(f"flap{n_}{k_}", sd, co, fs, (JACKET,))
        bm = bmesh.new()
        def st(m, w, along):
            vs = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=8, radius=1.0)["verts"]
            for v in vs:
                a_, b_ = (1.35, 0.32) if along else (0.32, 1.35)
                v.co = Vector((m + v.co.x * a_, w + v.co.y * b_, (-3.25 if m < base - 14 else -4.5) + v.co.z * 0.26))
        for i in range(14):
            st(base - 11.5, 27 + 3.4 * i, False); st(base + 2.5, 27 + 3.4 * i, False)
        for i in range(10):
            st(base - 45 + 3.4 * i, 28, True); st(base - 45 + 3.4 * i, 70, True)
        for v in lathe(bm, [(0, 0), (3.4, 0), (3.6, 0.5), (3.0, 1.2), (1.4, 0.8), (0, 0.7)], 28, "Z"):
            v.co = Vector((base - 7 + v.co.x, 49 + v.co.y, -4.5 - v.co.z))
        me = bpy.data.meshes.new("x"); bm.to_mesh(me); bm.free()
        ob_ = add_warp(f"pstitch{n_}{k_}", sd, [v.co[:] for v in me.vertices], [tuple(p.vertices) for p in me.polygons], (THREAD, SNAPM))
        for p_ in ob_.data.polygons:
            if len(p_.vertices) and min(p_.vertices) >= 48 * 72:
                p_.material_index = 1

# 裡面的毛衣（麻花羅紋：用真的凹凸網格，不靠貼圖）
KN = new_mat("knit"); nt, N, L, b = nodes_of(KN)
b.inputs["Base Color"].default_value = (0.70, 0.58, 0.42, 1); b.inputs["Roughness"].default_value = 0.92; b.inputs["Sheen Weight"].default_value = 0.4
_tc = N.new("ShaderNodeTexCoord"); _n = N.new("ShaderNodeTexNoise"); _n.inputs["Scale"].default_value = 2.5; _n.inputs["Detail"].default_value = 5; L.new(_tc.outputs["Object"], _n.inputs["Vector"])
_b = N.new("ShaderNodeBump"); _b.inputs["Strength"].default_value = 0.35; _b.inputs["Distance"].default_value = 0.3; L.new(_n.outputs["Fac"], _b.inputs["Height"]); L.new(_b.outputs[0], b.inputs["Normal"])


def knit(bm):
    """平針：每一欄都是一串 V 形線圈，直接做成網格起伏。"""
    xs = np.arange(-75, 75.1, 0.42); zs = np.arange(-160, 190.1, 0.42)
    X, Z = np.meshgrid(xs, zs)
    W_, H_ = 5.6, 4.2
    u = (X / W_) % 1.0; a = np.abs(u - 0.5) * 2                       # a：0＝V 底、1＝兩欄之間
    v = ((Z - a * 4.6) / H_) % 1.0
    h = 2.1 * np.sqrt(np.clip(1 - ((a - 0.5) / 0.52) ** 2, 0, 1)) * np.sqrt(np.clip(1 - ((v - 0.5) / 0.52) ** 2, 0, 1))
    Y = 14.0 + X * X / 420.0 - h
    vs = [bm.verts.new(q) for q in zip(X.ravel(), Y.ravel(), Z.ravel())]; n = len(xs)
    for i in range(len(zs) - 1):
        for j in range(n - 1):
            bm.faces.new((vs[i * n + j], vs[i * n + j + 1], vs[(i + 1) * n + j + 1], vs[(i + 1) * n + j]))


plain("knit", knit, (KN,), coll=C_ENV, smooth_angle=3.1)

# 側拉的箭頭
ARR = []
AM = glow("arrow", (1.0, 0.86, 0.10), 0.7)
for sd in (-1, 1):
    pts = [(0, -1.0), (5.2, -1.0), (5.2, -2.6), (9.2, 0), (5.2, 2.6), (5.2, 1.0), (0, 1.0)]
    a_ = plain(f"arrow{'L' if sd < 0 else 'R'}", lambda bm, sd=sd: (prism(bm, [(sd * x, z) for x, z in pts], -0.5, 0.5, "Y"), bev(bm, 0.2, 2)), (AM,), None, 0.5)
    ARR.append((a_, sd))

UPD = plain("arrow_dir", lambda bm: (prism(bm, [(-0.9, -3.2), (0.9, -3.2), (0.9, 0.4), (2.3, 0.4), (0, 3.4), (-2.3, 0.4), (-0.9, 0.4)], -0.5, 0.5, "Y"), bev(bm, 0.2, 2)), (AM,), None, 0.5)
E_NG, E_NB = [m.node_tree.nodes[m["cap"]] for m in (NG, NB)]
for q_, c_ in ((E_NG, (1.0, 0.80, 0.36)), (E_NB, (0.36, 0.66, 1.0))):
    for l_ in list(q_.inputs["Emission Strength"].links):
        q_.id_data.links.remove(l_)
    q_["c0"] = c_

# ---------------- 時間軸 ----------------
PK = [(1, -14.0, 1.35), (40, 24.0, 0.5), (66, 31.0, 0.20), (190, 54.0, 0.16), (236, 60.6, 0.12), (250, 61.4, 0.0), (318, 61.4, 0.0), (336, 59.4, -0.19), (386, 47.0, -0.30), (428, -46.0, 0.0), (NF + 1, -14.0, 1.35)]
PK = [tuple(k) for k in P.get("pk", PK)]
F_CUT, F_SHUT = (64, 82), (384, 394)
F_TCUT, F_TSHUT = (182, 204), (306, 326)
F_TUG = (258, 304)


def pos(f):
    for (f0, a, va), (f1, b__, vb) in zip(PK, PK[1:]):
        if f0 <= f <= f1:
            h_ = f1 - f0; t = (f - f0) / h_
            return (2 * t ** 3 - 3 * t ** 2 + 1) * a + (t ** 3 - 2 * t ** 2 + t) * h_ * va + (3 * t ** 2 - 2 * t ** 3) * b__ + (t ** 3 - t ** 2) * h_ * vb
    return PK[-1][1]


def tug_amt(f):
    if not F_TUG[0] < f < F_TUG[1]:
        return 0.0
    k = 0.5 - 0.5 * math.cos((f - F_TUG[0]) / (F_TUG[1] - F_TUG[0]) * 4 * math.pi)     # 扯兩下
    env = ramp(f, F_TUG[0], F_TUG[0] + 7) * (1 - ramp(f, F_TUG[1] - 7, F_TUG[1]))
    return env * (0.45 + 0.55 * k ** 0.7)


# 兩排齒有沒有互相穿過：抽幾個相位實際量
if P.get("check", True):
    bvh = {}
    for sd, me in ((-1, ME_L), (1, ME_R)):
        bvh[sd] = ([v.co.copy() for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    worst = 0
    rep = []
    for ph in range(8):
        ms_ = tooth_mats(31 + PITCH * ph / 8, 0, (-9, 22))
        tr = {k: BVHTree.FromPolygons([M_ @ v for v in bvh[TEETH[k][1]][0]], bvh[TEETH[k][1]][1]) for k, M_ in ms_}
        hits = [(round(TEETH[a][2] - 31 - PITCH * ph / 8, 1), round(TEETH[b_][2] - 31 - PITCH * ph / 8, 1), len(tr[a].overlap(tr[b_]))) for a in tr for b_ in tr if TEETH[a][1] < 0 < TEETH[b_][1] and tr[a].overlap(tr[b_])]
        worst = max(worst, len(hits)); rep.append(hits[:4])
    STATS["tooth_overlap_pairs_worst"] = worst
    print("OVERLAP", worst, rep)

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.60, 0.66, 0.78, 1); bg.inputs["Strength"].default_value = P.get("world_k", 0.32)
LROOT = empty("lights")


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc; ob.parent = LROOT
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    try:
        ld.use_shadow_jitter = True
    except Exception:
        pass
    stat("lights")
    return ob


area("key", (-110, -110, 95), (0, 0, 0), 45, P.get("key_w", 4.2e5), (1.0, 0.86, 0.68))
area("fill", (110, -130, 10), (0, 0, 0), 90, P.get("fill_w", 1.1e5), (0.78, 0.87, 1.0))
area("rim", (90, -30, 100), (0, 0, 0), 30, P.get("rim_w", 1.6e5), (1.0, 0.76, 0.48))

SIDE = area("side", (55, -28, 8), (0, 0, 0), 14, 1.0, (1.0, 0.80, 0.55))

# ---------------- 相機（跟著拉頭：z 都是相對 fol×p） ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 2000; cam.data.clip_start = 5.0
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
# (格, 相機, 目標, 焦段, 跟隨)
WIDE = ((70, -232, -14), (1, 0, 8), 50, 0.55)
SHOTS = [(1, *WIDE), (22, (52, -160, -14), (1, 0, 8), 51, 0.62), (62, (20, -92, 12), (0, 0, 4.5), 50, 1.0), (96, (5, -80, 9), (0, 0, 4.2), 50, 1.0),
         (172, (-6, -76, 7), (0, 0, 2.5), 50, 1.0), (206, (-7, -40, 5), (0, 0, 0.5), 50, 1.0), (240, (-9, -36, 1), (0, 0, -3.5), 50, 1.0),
         (262, (-5, -50, -7), (0, 0, -11.5), 50, 1.0), (304, (3, -50, -6), (0, 0, -11), 50, 1.0), (340, (8, -52, 12), (0.3, 0, 5.0), 50, 1.0), (376, (11, -53, 14), (0.3, 0, 5.6), 50, 1.0),
         (424, (58, -222, 6), (1, 0, 26), 50, 0.6), (446, (68, -232, -8), (1, 0, 15), 50, 0.55), (NF + 1, *WIDE)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(8):
    ys = [(list(s[1]) + list(s[2]) + [s[3], s[4]])[comp] for s in SHOTS]
    ms_ = pchip_slopes(_SX, ys, end_zero=False)
    if abs(ys[0] - ys[-1]) < 1e-9:              # 循環：頭尾速度一樣
        ms_[0] = ms_[-1] = 0.0
    CURVES.append((ys, ms_))


def lerp3(a, b__, t):
    return [x + (y - x) * t for x, y in zip(a, b__)]


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    p, tug = pos(f), tug_amt(f)
    for k, M_ in tooth_mats(p, tug):
        TEETH[k][0].matrix_world = M_
    for ob, side, m, w, y in WARP:
        ob.data.vertices.foreach_set("co", warp(side, m, w, y, p, tug).astype(np.float32).ravel()); ob.data.update()
    SL.location = (0, 0, p)
    k = ramp(f, *F_CUT) if f < 200 else 1 - ramp(f, *F_SHUT)
    v = -80.0 if k <= 0 else -72.0 + 67.9 * min(1, k / 0.22) if k < 0.22 else -4.1 + 1.75 * ((k - 0.22) / 0.78) ** 0.45     # 拉片很快消失，前板慢慢變薄
    v += 1.5 * ramp(f, *F_TCUT) * (1 - ramp(f, *F_TSHUT)) if v > -3 else 0          # 齒切開時拉頭也切深一點，楔子才不會擋住齒
    for n in CLIP["S"]:
        n.outputs[0].default_value = v
    vt = -4.0 + 3.4 * ramp(f, *F_TCUT) * (1 - ramp(f, *F_TSHUT))      # 停在 y=-0.6：避開夾布帶的槽，齒根才會留著、看得出貼著側壁
    for n in CLIP["T"]:
        n.outputs[0].default_value = vt if vt > -3.99 else -80.0
    # 拉片：往上拉時朝上、往下時朝下
    up = 1 - ramp(f, 322, 340) + ramp(f, 424, 440)
    PUL.rotation_euler = (math.radians(-(38 + 98 * up)), 0, 0)
    for a_, sd in ARR:
        a_.hide_render = tug < 0.01
        a_.location = (sd * (4.9 + 0.7 * tug), -3.4, p - 14); a_.scale = (0.38 * max(0.01, ramp(f, F_TUG[0], F_TUG[0] + 7) * (1 - ramp(f, F_TUG[1] - 7, F_TUG[1]))),) * 3
    # 頂住的凸點發亮；擠／撬兩段的方向箭頭
    g = ramp(f, F_TUG[0] - 4, F_TUG[0] + 6) * (1 - ramp(f, F_TUG[1] - 6, F_TUG[1] + 2)) * (0.35 + 0.65 * tug)
    for q_ in (E_NG, E_NB):
        q_.inputs["Emission Strength"].default_value = 1.0 + 1.2 * g
        q_.inputs["Emission Color"].default_value = (*lerp3(q_["c0"], (1.0, 0.86, 0.05), g), 1)
    a1 = ramp(f, 96, 104) * (1 - ramp(f, 166, 174)); a2 = ramp(f, 326, 334) * (1 - ramp(f, 378, 384)); ak = a1 + a2
    UPD.hide_render = ak < 0.02
    UPD.location = (7.65, -3.0, p - 3 + (1 if f < 250 else -1) * 1.3 * math.sin(f * 0.26)); UPD.rotation_euler = (0, 0 if f < 250 else math.pi, 0); UPD.scale = (max(0.01, ak) * 0.62,) * 3
    SIDE.data.energy = P.get("side_w", 2.6e4) * ramp(f, *F_TCUT) * (1 - ramp(f, *F_TSHUT))
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    zb = Vector((0, 0, v[7] * p))
    la, tt = Vector(v[0:3]) + zb, Vector(v[3:6]) + zb
    d = la - tt
    hk = P.get("shake", 0.0012) * d.length * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20)
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    cam.location = la; tgt.location = tt - Vector((0, 2, 0)); cam.data.lens = v[6]
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.aperture_fstop = P.get("fstop", 0.05)
    LROOT.location = (0, 0, tt.z)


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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "zipper.blend"))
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
