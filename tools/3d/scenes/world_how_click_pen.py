"""按壓原子筆怎麼「記得」（2026-12-25，頻道 B「Slicepedia」，20 秒循環格式）。
真實情境：木製人偶手握著筆，拇指按兩下（伸出、縮回）。一次一件事：
  1 筆身切開：金色按鈕往下推、藍色套筒不動、綠色凸輪會轉
  2 按下去：綠色凸耳被推出直槽，斜齒把它轉半格；放手：沿藍色斜面再轉半格，停在台階上 → 筆尖留在外面
  3 往下看：彈簧一直往上頂，靠台階撐住
  4 再按一次：再轉一格，對到下一條直槽 → 彈簧把它頂回去
  5 零件從筆裡飛出來排成一列，再落回去，接回第 1 格
機構照專利 US3120837（六齒、三槽、三凸耳，一按轉 60 度）；凸輪位置不是手調：
彈簧永遠往上頂，凸輪高度＝兩排斜齒容許的最高點（z_fix、z_plg），能往前滑就滑（simulate()）。
簡化：筆畫得比較短胖、齒放大。單位 mm；筆軸 Z、筆尖朝下、觀眾在 -Y。
用法：Blender -b --factory-startup -noaudio -P world_how_click_pen.py -- params.json outdir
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
    wv.inputs["Scale"].default_value = 0.52; wv.inputs["Distortion"].default_value = 0.0
    L.new(hit.outputs[0], wv.inputs["Vector"])
    L.new(math_("MULTIPLY", math_("ADD", math_("MULTIPLY", wv.outputs["Fac"], 0.18), 0.90), k_emit), k.inputs["Emission Strength"])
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft

CLIP.clear(); CLIP.update({"B": [], "H": []})        # B＝筆身；H＝手指（和筆身同一個切面，但比較晚合起來）
ORANGE = (0.95, 0.17, 0.004)
C_GOLD, C_BLUE, C_GREEN = (1.0, 0.56, 0.10), (0.02, 0.13, 0.72), (0.015, 0.40, 0.045)
GOLD = plastic("gold", C_GOLD, 0.24)
nodes_of(GOLD)[3].inputs["Metallic"].default_value = 0.82
BLUE = plastic("sleeve", C_BLUE, 0.30, 0.35)
GREEN = plastic("cam", C_GREEN, 0.30, 0.35)
STEEL = mt("steel", (0.86, 0.87, 0.90), 0.20, 0.28, 1.0, 0.02)
CHROME = clipped(mt("chrome", (0.88, 0.88, 0.90), 0.13, 0.18, 1.0, 0.02), "B", ORANGE, 0.62)
ENAMEL = clipped(plastic("enamel", (0.80, 0.76, 0.68), 0.22, 0.6), "B", ORANGE, 0.62)
RUBBER = clipped(plastic("rubber", (0.022, 0.024, 0.030), 0.55), "B", ORANGE, 0.62)
BRASS = mt("brass", (0.95, 0.68, 0.30), 0.18, 0.26, 0.85, 0.02)
INK = plastic("ink", (0.012, 0.03, 0.20), 0.25, 0.5)
REFILL = plastic("refill", (0.62, 0.66, 0.70), 0.28, 0.4)
WHITE = plastic("white", (0.92, 0.92, 0.90), 0.4)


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


FINGER = clipped(wood("finger", (0.60, 0.36, 0.17), (0.44, 0.235, 0.10)), "H", (0.62, 0.36, 0.15), 0.55)
THUMBM = wood("thumbwood", (0.60, 0.36, 0.17), (0.44, 0.235, 0.10))

# ---------------- 機構尺寸 ----------------
K = 0.075                 # 斜齒每度升高多少 mm
W_LUG, W_SLOT = 12.0, 13.0   # 凸耳、直槽的半寬（度）
T_OUT = 5.0               # 筆尖伸出的行程
Z_EXT, Z_RET = 61 * K, 60 * K + T_OUT      # 凸耳頂面中心：停在台階、縮在直槽
Z0 = 63.0                 # 套筒下緣的世界高度（以下機構內的 z 都相對它）
EXTRA = 0.55              # 按過頭多少
R_SL = (3.95, 4.93); R_PL = (2.62, 3.86); R_LUG = (2.45, 4.86)
SL_TOP, SLOT_TOP = 17.0, 14.2


def f_low(t):
    """套筒下緣的形狀（t＝離直槽中心的度數，週期 120）。"""
    t = (t + W_SLOT) % 120 - W_SLOT
    if t <= W_SLOT:
        return SLOT_TOP
    return K * t if t <= 73 else K * (t - 60)


def z_fix(t):
    """凸耳中心在 t 時，套筒容許的最高位置。"""
    t = t % 120
    if t <= 1.0 or t >= 119.0:
        return Z_RET
    return K * t if t <= 61 else K * (t - 60)


def z_plg(t, B):
    return B + K * (((t - 29) % 60) - 12)


B_OFF = 19 * K - 0.12                                    # 按鈕停著時離凸耳 0.12（輕彈簧撐著）
B_RET, B_EXT = Z_RET - B_OFF, Z_EXT - 20 * K + 0.12
B_LOW = -19 * K - EXTRA

# 每一下：(開始按, 按到底, 開始放, 放完, 速度倍率)
CLICKS = [(0, 7, 10, 16, 6.0), (25, 31, 33, 39, 6.0), (106, 146, 164, 188, 1.0), (288, 314, 326, 340, 1.0)]
CLICKS = [tuple(k) for k in P.get("clicks", CLICKS)]


def btn_plan(f):
    """按鈕（金色斜齒的谷底）高度：手指的部分。縮回時由凸輪頂著上去（simulate）。"""
    z = B_RET
    for i, (a, b_, c, d, r_) in enumerate(CLICKS):
        z1 = B_EXT
        z = B_RET if i % 2 == 0 else B_EXT
        if f <= a:
            return z
        if f <= b_:
            return z + (B_LOW - z) * ss((f - a) / (b_ - a))
        if f <= c:
            return B_LOW
        if f <= d:
            t = (f - c) / (d - c)
            return B_LOW + (z1 - B_LOW) * ss(t)
        z = z1
    return z if len(CLICKS) % 2 else B_RET


SUB = 16


def simulate():
    """彈簧把凸輪往上頂：高度＝容許的最高點；往前（＋角度）滑不會變低就滑。"""
    n = NF * SUB + 1
    TH_, ZZ, BB = np.zeros(n), np.zeros(n), np.zeros(n)
    t, z, w, vz = 0.0, Z_RET, 0.0, 0.0
    for i in range(n):
        f = 1 + i / SUB
        B = btn_plan(f)
        push = any(a < f < c for a, b_, c, d, r_ in CLICKS)
        if not push and z_fix(t) >= Z_RET and t > 1.5:      # 已對到直槽、手指放開：按鈕不擋，跟著凸輪升
            B = B_RET
        rt = next((r_ for a, b_, c, d, r_ in CLICKS if a <= f <= d + 24 / r_ + 4), 1.0)
        lim = lambda q: min(z_fix(q), z_plg(q, B))
        # 滑：加速、最高速限制，一步一步試
        w = min(w + 0.30 * rt * rt / SUB, 4.2 * rt)
        step, moved = w / SUB, 0.0
        while step > 1e-6:
            h = min(0.02, step)
            if z >= lim(t) - 0.03 and lim(t + h) >= lim(t) - 1e-9 and lim(t + h) < Z_RET - 1e-6 or (z >= lim(t) - 0.03 and lim(t + h) >= lim(t) - 1e-9 and round(t / 120) * 120 > t):
                t += h; moved += h; step -= h
            else:
                break
        if moved == 0:
            w = 0.0
        vz = min(vz + 0.09 * rt * rt / SUB, 0.95 * rt)
        z1 = lim(t)
        if z1 <= z + vz / SUB:
            z, vz = z1, max(0.0, (z1 - z) * SUB)
        else:
            z += vz / SUB
        TH_[i], ZZ[i] = t, z
        BB[i] = B if push else min(B_RET, max(btn_plan(f) if B < B_RET else B_EXT, z - B_OFF - K * (((t + 60) % 120) - 60) if z_fix(t) >= Z_RET else -9))
    return TH_, ZZ, BB


SIM_T, SIM_Z, SIM_B = simulate()
_fx = 1 + np.arange(len(SIM_T)) / SUB


def btn(f):
    return float(np.interp(f, _fx, SIM_B))


def cam_state(f):
    return float(np.interp(f, _fx, SIM_T)), float(np.interp(f, _fx, SIM_Z))


STATS["cam_after_click"] = [[round(v, 2) for v in cam_state(q)] for q in (24, 60, 215, 380, 468)]
print("CAM", STATS["cam_after_click"])

# ---------------- 機構零件（ψ＝從正面量的角度，往右為正） ----------------
def pol(r, psi, z):
    a = math.radians(psi); return (r * math.sin(a), -r * math.cos(a), z)


def crown(bm, r0, r1, lo, hi, jumps=(), step=2.0, rng_=(0, 360)):
    """圓環零件：下緣、上緣高度是角度的函數；jumps＝高度突然跳的角度。"""
    a0, a1 = rng_; full = a1 - a0 >= 360
    th = set(np.round(np.arange(a0, a1 + (0 if full else 1e-6), step), 3)) | ({a1} if not full else set())
    for j in jumps:
        j = j % 360 if full else j
        th = {q for q in th if abs(q - j) > 0.4} | {round(j - 0.06, 3), round(j + 0.06, 3)}
    th = sorted(th)
    V = [[bm.verts.new(pol(r, t, z(t))) for r, z in ((r0, lo), (r1, lo), (r1, hi), (r0, hi))] for t in th]
    n = len(V)
    for i in range(n if full else n - 1):
        p_, q_ = V[i], V[(i + 1) % n]
        for j in range(4):
            bm.faces.new((p_[j], p_[(j + 1) % 4], q_[(j + 1) % 4], q_[j]))
    if not full:
        bm.faces.new(V[0]); bm.faces.new(V[-1][::-1])


def loft(bm, prof, seg=64):
    """封閉外形 [(r, z)...] 繞 Z 轉一圈（空心零件）。"""
    R = [[bm.verts.new(pol(r, 360 * k / seg, z)) for k in range(seg)] for r, z in prof]
    for i in range(len(R)):
        a, b_ = R[i], R[(i + 1) % len(R)]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b_[(k + 1) % seg], b_[k]))


def edge_bevel(ob, w, seg=2, ang=35):
    md = ob.modifiers.new("bv", "BEVEL"); md.width = w; md.segments = seg; md.limit_method = "ANGLE"; md.angle_limit = math.radians(ang)
    md.use_clamp_overlap = True
    wn = ob.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.keep_sharp = True
    return ob


IN = empty("inner", (0, 0, Z0))                       # 內部零件一起轉的根（零件自己再動）
SLV, PLG, CAM_, CAR = (empty(n_, (0, 0, 0), IN) for n_ in ("slv", "plg", "camroot", "car"))
SLOTS = (0, 120, 240)
jl = [s + q for s in SLOTS for q in (-W_SLOT, W_SLOT, 73)]
ob = plain("sleeve", lambda bm: crown(bm, *R_SL, f_low, lambda t: SL_TOP, jl), (BLUE,), SLV, 0.5); edge_bevel(ob, 0.19, 3)
# 台階：凸耳停住的那一段斜面，停住時發亮
LEDGE_M = {}
for s_ in (0, 240):                                             # 0＝第一次停的、240＝轉到正面後看到的那個
    LEDGE_M[s_] = glow(f"ledge{s_}", (0.80, 0.95, 1.0), 0.0); nodes_of(LEDGE_M[s_])[3].inputs["Base Color"].default_value = (*C_BLUE, 1)
    plain(f"ledge{s_}", lambda bm: crown(bm, R_SL[1] - 0.2, R_SL[1] + 0.035, lambda t: f_low(t) + 0.06, lambda t: f_low(t) + 1.5, (), 2.0, (s_ + 47, s_ + 72.4)), (LEDGE_M[s_],), SLV, 0.5)
# 金色按鈕：斜齒＋鑰匙條＋管身＋按帽
tooth = lambda t: K * ((t - 41) % 60)
jp = [41 + 60 * i for i in range(6)]
BTN_TOP = 97.0 - Z0 - B_RET
ob = plain("plunger", lambda bm: crown(bm, *R_PL, tooth, lambda t: 9.0, jp), (GOLD,), PLG, 0.5); edge_bevel(ob, 0.10)
ob = plain("keys", lambda bm: [crown(bm, 3.7, 4.80, lambda t: tooth(t % 360) + 0.02, lambda t: 4.4, (), 2.0, (s - 10, s + 10)) for s in SLOTS], (GOLD,), PLG, 0.5); edge_bevel(ob, 0.13)
ob = plain("button", lambda bm: (loft(bm, [(2.62, 8.9), (3.72, 8.9), (3.72, BTN_TOP - 1.2), (3.45, BTN_TOP - 0.45), (2.75, BTN_TOP - 0.08), (0.02, BTN_TOP), (0.02, BTN_TOP - 1.6), (2.62, BTN_TOP - 1.6)], 72),
                                 [loft(bm, [(3.70, BTN_TOP - 3.0 - 0.8 * i), (3.84, BTN_TOP - 3.2 - 0.8 * i), (3.70, BTN_TOP - 3.4 - 0.8 * i)], 72) for i in range(3)]), (GOLD,), PLG, 0.5)
# 綠色凸輪：三片凸耳（頂面是斜的）＋芯軸＋底座；每片凸耳一個白點，看得出在轉
lug = lambda s: (lambda t: K * (t - s) - 0.07)
LUG_H = 5.2
ob = plain("cam", lambda bm: ([crown(bm, R_LUG[0] - 0.3, R_LUG[1], lambda t: -LUG_H, lug(s), (), 2.0, (s - W_LUG + 0.7, s + W_LUG - 0.7)) for s in SLOTS],), (GREEN,), CAM_, 0.5); edge_bevel(ob, 0.16, 3)
ob = plain("cam_core", lambda bm: lathe(bm, [(0, -10.5), (2.1, -10.5), (2.3, -10.2), (2.3, -7.4), (3.5, -7.2), (3.75, -6.9), (3.75, -5.5), (3.5, -5.2), (2.42, -5.1), (2.42, 3.4), (1.9, 4.2), (0, 4.2)], 64), (GREEN,), CAM_, 0.5)
plain("cam_dots", lambda bm: [lathe(bm, [(0, 0), (0.42, 0), (0.38, 0.05), (0, 0.06)], 24, "Z", pol(R_LUG[1] + 0.0, s, -2.6), Matrix.Rotation(math.radians(s), 3, "Z") @ Matrix.Rotation(math.pi / 2, 3, "X")) for s in SLOTS], (WHITE,), CAM_, 0.5)
# 筆芯：頂在凸輪下面，不轉
CT = -10.5                                                      # 筆芯頂（相對凸輪）
TIPZ = 3.0 - Z0 - Z_RET                                         # 縮回時筆尖在 z=3
plain("refill", lambda bm: lathe(bm, [(0, CT), (1.7, CT), (1.95, CT - 0.3), (1.95, TIPZ + 25), (0, TIPZ + 25)], 40), (REFILL,), CAR, 0.5)
plain("inkcol", lambda bm: loft(bm, [(1.90, CT - 7), (1.99, CT - 7), (1.99, TIPZ + 25.4), (1.90, TIPZ + 25.4)], 40), (INK,), CAR, 0.5)
plain("refill_tip", lambda bm: lathe(bm, [(0, TIPZ), (0.35, TIPZ + 0.1), (0.5, TIPZ + 0.5), (0.95, TIPZ + 2.6), (1.0, TIPZ + 5.0), (1.25, TIPZ + 6.0), (1.25, TIPZ + 24), (2.65, TIPZ + 24.2), (2.85, TIPZ + 24.5), (2.85, TIPZ + 26.0), (2.6, TIPZ + 26.3), (0, TIPZ + 26.3)], 40), (BRASS,), CAR, 0.5)
SPR_LO, SPR_HI_REL = 8.4, TIPZ + 24.2                            # 彈簧：筆頭裡的座（世界）到筆芯肩
SPR_N, SPR_T, SPR_S = 9.0, 320, 10


def spring_co(z0, z1):
    t = np.linspace(0, 1, SPR_T); turns = SPR_N * t
    flat = lambda u: u - np.sin(2 * np.pi * u) / (2 * np.pi)      # 兩端磨平
    h = z0 + 0.3 + (z1 - z0 - 0.6) * (0.75 * t + 0.25 * flat(t))
    a = 2 * np.pi * turns; R_, r_ = 2.25, 0.33
    q = 2 * np.pi * np.arange(SPR_S) / SPR_S
    rad = R_ + r_ * np.cos(q)[None, :]
    return np.stack([rad * np.cos(a)[:, None], rad * np.sin(a)[:, None], h[:, None] + r_ * np.sin(q)[None, :]], -1).reshape(-1, 3)


_f = [(i * SPR_S + j, i * SPR_S + (j + 1) % SPR_S, (i + 1) * SPR_S + (j + 1) % SPR_S, (i + 1) * SPR_S + j) for i in range(SPR_T - 1) for j in range(SPR_S)]
_f += [tuple(range(SPR_S))[::-1], tuple((SPR_T - 1) * SPR_S + j for j in range(SPR_S))]
me = bpy.data.meshes.new("spring"); me.from_pydata([tuple(c) for c in spring_co(8.4, 17)], [], _f)
SPR = bpy.data.objects.new("spring", me); C_MAIN.objects.link(SPR); finish(SPR, (STEEL,), 1.2)

# ---------------- 筆身（切開的部分） ----------------
BODY = empty("body")
plain("nose", lambda bm: loft(bm, [(1.25, 0), (1.75, 0), (1.95, 0.25), (3.0, 5.2), (4.7, 11.2), (5.35, 13.0), (5.35, 14.2), (5.0, 14.3), (5.0, 19), (3.15, 19), (3.15, 8.4), (1.25, 7.8)], 72), (CHROME,), BODY, 0.5)
rib = []
for i in range(9):
    z_ = 15.6 + 2.6 * i
    rib += [(6.05, z_), (6.05, z_ + 1.35), (5.72, z_ + 1.6), (5.72, z_ + 2.35)]
plain("grip", lambda bm: loft(bm, [(5.05, 14.35), (5.6, 14.35), (5.9, 14.9)] + rib + [(6.05, 39.4), (6.05, 40.4), (5.05, 40.4)], 72), (RUBBER,), BODY, 0.5)
plain("ring", lambda bm: loft(bm, [(5.05, 40.45), (6.35, 40.45), (6.5, 40.7), (6.5, 42.2), (6.35, 42.45), (5.05, 42.45)], 72), (CHROME,), BODY, 0.5)
plain("barrel", lambda bm: loft(bm, [(4.98, 42.5), (6.4, 42.5), (6.5, 42.8), (6.5, 80.2), (6.35, 80.5), (4.98, 80.5)], 96), (ENAMEL,), BODY, 0.5)
plain("collar", lambda bm: loft(bm, [(4.1, 80.55), (6.35, 80.55), (6.55, 80.8), (6.55, 82.4), (6.2, 83.0), (5.2, 83.5), (4.1, 83.5)], 96), (CHROME,), BODY, 0.5)
CLIPR = empty("clipr", (0, 0, 0), BODY); CLIPR.rotation_euler = (0, 0, math.radians(-128))


def clip_fill(bm):
    pts = catmull([(0, -6.3, 81.6), (0, -8.6, 82.2), (0, -9.9, 80.4), (0, -9.7, 72), (0, -8.6, 62), (0, -7.35, 55.5), (0, -8.3, 52.5)], 8)
    n = len(pts); V = []
    for i, p in enumerate(pts):
        w = 1.75 - 0.55 * i / n; t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized(); nn = Vector((1, 0, 0)).cross(t)
        V.append([bm.verts.new(p + Vector((a * w, 0, 0)) + nn * b_ * 0.38) for a, b_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for p_, q_ in zip(V, V[1:]):
        for j in range(4):
            bm.faces.new((p_[j], p_[(j + 1) % 4], q_[(j + 1) % 4], q_[j]))
    bm.faces.new(V[0]); bm.faces.new(V[-1][::-1])


ob = plain("clip", clip_fill, (mt("clipsteel", (0.88, 0.88, 0.90), 0.13, 0.18, 1.0, 0.02),), CLIPR, 0.5); edge_bevel(ob, 0.18, 3)

LINEM = glow("levelline", (1.0, 1.0, 1.0), 0.9)
Z_LINE = Z0 + Z_RET - 2.6
LVL = plain("level", lambda bm: [box(bm, (x_, -5.45, -0.10), (x_ + 0.75, -5.30, 0.10)) for x_ in np.arange(-6.6, 6.0, 1.25)], (LINEM,), None, 0.5); LVL.location = (0, 0, Z_LINE)
DROP = plain("drop", lambda bm: (box(bm, (-0.09, -5.5, -T_OUT + 0.55), (0.09, -5.38, -0.55)), prism(bm, [(-0.42, -T_OUT + 0.95), (0, -T_OUT + 0.05), (0.42, -T_OUT + 0.95)], -5.5, -5.38, "Y"),
                                 prism(bm, [(-0.42, -0.95), (0, -0.05), (0.42, -0.95)], -5.5, -5.38, "Y")), (LINEM,), None, 0.5)
LOWT = plain("lowtick", lambda bm: [box(bm, (0.75 + 0.62 * i, -5.45, -0.07), (0.75 + 0.62 * i + 0.36, -5.35, 0.07)) for i in range(7)], (LINEM,), None, 0.5)
GHOSTM = glow("ghostm", (1.0, 1.0, 1.0), 0.9)
PRESSM = glow("press", (1.0, 0.72, 0.05), 0.8)
PRESS = plain("press", lambda bm: prism(bm, [(-0.45, 4.2), (0.45, 4.2), (0.45, 1.7), (1.25, 1.7), (0, 0), (-1.25, 1.7), (-0.45, 1.7)], -5.5, -5.3, "Y"), (PRESSM,), None, 0.5)
GHOST = plain("ghost", lambda bm: loft(bm, [(0.50, -0.05), (0.66, -0.05), (0.66, 0.05), (0.50, 0.05)], 32), (GHOSTM,), None, 0.5); GHOST.rotation_euler = (math.pi / 2, 0, 0)
for o_ in (LVL, DROP, LOWT, GHOST, PRESS):
    o_.visible_shadow = False
# ---------------- 木製人偶手 ----------------
HAND = empty("hand")


def seg_mesh(name, length, r0, r1, mat, parent, flat=0.92, cap=True):
    """一節手指：沿 +Z、兩端收圓、中間微鼓。"""
    pr = [(0, 0.0)]
    for i in range(1, 9):
        a = math.pi / 2 * i / 9; pr.append((r0 * 0.94 * math.sin(a), r0 * 0.75 * (1 - math.cos(a))))
    for i in range(0, 13):
        t = i / 12; pr.append(((r0 + (r1 - r0) * t) * (1 + 0.05 * math.sin(math.pi * t)), r0 * 0.75 + (length - r0 * 0.75 - r1 * 0.9) * t))
    for i in range(1, 10):
        a = math.pi / 2 * i / 9; pr.append((r1 * math.cos(a) if i < 9 else 0, length - r1 * 0.9 + r1 * 0.9 * math.sin(a)))
    ob_ = plain(name, lambda bm: lathe(bm, pr, 40), (mat,), parent, 1.2)
    ob_.scale = (1, flat, 1)
    return ob_


def aim(ob_, a, b_, up=Vector((0, 0, 1))):
    a, b_ = Vector(a), Vector(b_); d = (b_ - a).normalized()
    x = up.cross(d); x = x.normalized() if x.length > 1e-3 else Vector((1, 0, 0)); y = d.cross(x)
    m = Matrix((x, y, d)).transposed(); ob_.rotation_euler = m.to_euler(); ob_.location = a


def ball(name, c, r, mat, parent):
    return plain(name, lambda bm: [v.co.__iadd__(Vector(c)) for v in bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=20, radius=r)["verts"]], (mat,), parent, 3.0)


for i, (zc, r_, sh) in enumerate(((49.0, 5.3, 0.0), (37.6, 5.6, 0.8), (26.2, 5.4, 0.2), (15.6, 4.7, -1.6))):
    pts = [(23.5, 10, zc - 0.5), (17.2 + sh * 0.3, -9.6, zc), (-0.6 + sh, -14.0 - (r_ - 5.3), zc + 0.2), (-14.0 + sh, -6.0, zc + 0.3)]
    for j in range(3):
        a, b_ = Vector(pts[j]), Vector(pts[j + 1]); d = (b_ - a).normalized(); L_ = (b_ - a).length
        o_ = seg_mesh(f"f{i}{j}", L_ - (1.2 if j < 2 else -1.5), r_ * (1.0 - 0.05 * j), r_ * (0.95 - 0.07 * j), FINGER, HAND); aim(o_, a + d * 0.6, b_)
        if j:
            ball(f"k{i}{j}", a, r_ * 0.80, FINGER, HAND)
def palm(bm):
    rbox(bm, 27.5, 17.5, 11.5, 9.5, 7.5, 9.0, 55.0, "Z", 10)


ob = plain("palm", palm, (FINGER,), HAND, 0.8); edge_bevel(ob, 4.0, 6, 50)
ob = plain("wrist", lambda bm: lathe(bm, [(0, 0), (30, 0), (31, 1), (31, 6), (29.5, 7.5), (13, 8.2), (11.2, 10), (10.4, 16), (10.6, 40), (11.4, 48), (10.5, 50.5), (0, 51)], 64, "Z", (28, 18, -45.9)), (FINGER,), HAND, 0.8); ball("wball", (28, 18, 7.5), 9.6, FINGER, HAND)
# 拇指：兩節反向運動學，指腹永遠貼著按帽
T_J0, T_L1, T_L2 = Vector((25.0, 11.0, 56.0)), 40.0, 24.0
TH1 = seg_mesh("thumb1", T_L1 - 0.8, 7.0, 5.7, THUMBM, HAND); TH2 = seg_mesh("thumb2", T_L2 + 3.6, 5.6, 5.0, THUMBM, HAND, 0.86)
ball("tj0", T_J0, 6.6, THUMBM, HAND); TB = ball("tj1", (0, 0, 0), 4.9, THUMBM, HAND)


def thumb(zb, away):
    tip = Vector((-1.0, 0.3, zb + 4.55)).lerp(Vector((21, 6, 112)), away)
    d = tip - T_J0; L_ = min(d.length, T_L1 + T_L2 - 0.5); u = d.normalized()
    a = (T_L1 ** 2 - T_L2 ** 2 + L_ ** 2) / (2 * L_); h = math.sqrt(max(0.0, T_L1 ** 2 - a * a))
    out = Vector((0.75, 0.15, 0.65)); out = (out - u * out.dot(u)).normalized()
    kn = T_J0 + u * a + out * h
    aim(TH1, T_J0, kn, Vector((0, 1, 0))); aim(TH2, kn, kn + (tip - kn).normalized() * 5, Vector((0, 1, 0))); TB.location = kn


# ---------------- 桌面情境（背景，淺景深糊掉） ----------------
DZ = -46.0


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
        xs = [2 + 112 * i / 30 for i in range(31)]
        top = [(sd * x, DZ + 1.7 + 7.5 * math.exp(-((x - 16) / 34) ** 2) * min(1, x / 9)) for x in xs]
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

# ---------------- 有沒有互相穿過：凸輪對套筒、凸輪對按鈕，抽格實際量 ----------------
F_SPIN, F_EXP = (230, 262), (384, 410, 428, 452)


def explode(f):
    return ramp(f, F_EXP[0], F_EXP[1]) * (1 - ramp(f, F_EXP[2], F_EXP[3]))


def spin(f):
    return -30 + 60 * ramp(f, *F_SPIN) + 180 * ramp(f, F_EXP[0] + 4, F_EXP[3] - 4)


def pose(f):
    t, z = cam_state(f); B = btn(f); e = explode(f)
    IN.rotation_euler = (0, 0, math.radians(spin(f)))
    SLV.location = (0, 0, 75.0 * e); PLG.location = (0, 0, B + 89.0 * e)
    CAM_.location = (0, 0, z + 53.0 * e); CAM_.rotation_euler = (0, 0, math.radians(t))
    CAR.location = (0, 0, z + 41.0 * e)
    return t, z, B, e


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
el[0].position, el[0].color = 0.0, (0.20, 0.25, 0.34, 1); el[1].position, el[1].color = 1.0, (0.20, 0.25, 0.34, 1)
for p_, c_ in ((0.07, (0.25, 0.3, 0.4, 1)), (0.11, (3.4, 3.0, 2.5, 1)), (0.19, (3.4, 3.0, 2.5, 1)), (0.24, (0.12, 0.16, 0.24, 1)), (0.40, (0.30, 0.38, 0.52, 1)), (0.74, (0.12, 0.16, 0.24, 1)), (0.80, (1.5, 1.8, 2.3, 1)), (0.86, (1.5, 1.8, 2.3, 1)), (0.91, (0.2, 0.25, 0.34, 1))):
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

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 5000; cam.data.clip_start = 3.0
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
WIDE = ((-47, -196, 98), (7, 0, 58.5), 50)
SHOTS = [(1, *WIDE), (40, (-47.5, -190, 96), (7, 0, 57.5), 50), (84, (-8, -72, 84), (0, 0, 74), 50), (108, (-4, -62, 78), (0, 0, 72.5), 50),
         (150, (-3, -52, 71), (0, 0, 71), 50), (180, (0, -50, 69), (0, 0, 71.3), 50), (202, (2, -45, 68), (0, 0, 71.5), 50), (218, (3, -45, 68), (0, 0, 71.5), 50),
         (246, (9, -62, 22), (0, 0, 14), 50), (260, (6, -59, 20), (0, 0, 14), 50), (286, (-3, -46, 68), (0, 0, 71.5), 50),
         (318, (-3, -49, 68), (0, 0, 70.5), 50), (350, (-2, -46, 68), (0, 0, 71.5), 50), (374, (-2, -45, 68), (0, 0, 71.5), 50), (408, (-26, -170, 170), (3, 0, 151), 50), (430, (-20, -167, 168), (3, 0, 150), 50),
         (450, (-46, -192, 99), (6.6, 0, 61), 50), (NF + 1, *WIDE)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    ms_ = pchip_slopes(_SX, ys, end_zero=False)
    d0, d1 = (ys[1] - ys[0]) / (_SX[1] - _SX[0]), (ys[-1] - ys[-2]) / (_SX[-1] - _SX[-2])      # 循環：接點前後速度一樣
    ms_[0] = ms_[-1] = 2 * d0 * d1 / (d0 + d1) if d0 * d1 > 0 else 0.0
    CURVES.append((ys, ms_))
F_CUT, F_SHUT = (62, 82), (380, 396)
E_CAM = nodes_of(GREEN)[3]; E_CAM.inputs["Emission Color"].default_value = (0.10, 1.0, 0.14, 1)
E_LED = {k_: nodes_of(m_)[3] for k_, m_ in LEDGE_M.items()}
for q_ in E_LED.values():
    q_.inputs["Specular IOR Level"].default_value = 0.0; q_.inputs["Roughness"].default_value = 0.8


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    t, z, B, e = pose(f)
    zc = Z0 + z + 41.0 * e + SPR_HI_REL                           # 筆芯肩的世界高度
    lo = SPR_LO + 41.0 * e
    SPR.data.vertices.foreach_set("co", spring_co(lo, zc).astype(np.float32).ravel()); SPR.data.update()
    thumb(Z0 + B + BTN_TOP + 1.0, ramp(f, 330, 345) * (1 - ramp(f, F_EXP[3] - 4, NF - 4)))
    hk_ = ramp(f, 44, 86) * (1 - ramp(f, 350, 374))
    HAND.location = (85 * hk_, -85 * hk_, 6 * hk_)
    for g_, sh in (("B", F_SHUT),):
        k = ramp(f, *F_CUT) * (1 - ramp(f, *sh))
        for n in CLIP[g_]:
            n.outputs[0].default_value = -80.0 if k <= 0 else -21.0 + 20.96 * k
    dt = cam_state(min(NF, f + 0.5))[0] - cam_state(max(1, f - 0.5))[0]
    on = ramp(f, 84, 100) * (1 - ramp(f, 380, 392))
    E_CAM.inputs["Emission Strength"].default_value = on * (0.03 + 0.07 * min(1.0, abs(dt) / 2.0))
    for k_, lit in ((0, ramp(f, 199, 203) * (1 - ramp(f, 224, 232))), (240, ramp(f, 262, 272) * (1 - ramp(f, 296, 306)))):
        E_LED[k_].inputs["Emission Strength"].default_value = lit * (1.0 + 0.8 * ramp(f, 199, 203) * (1 - ramp(f, 204, 214)))
        E_LED[k_].inputs["Base Color"].default_value = (*[c * (1 - lit) for c in C_BLUE], 1)
    lv = ramp(f, 94, 102) * (1 - ramp(f, 218, 226)) + ramp(f, 276, 284) * (1 - ramp(f, 372, 380))
    LVL.hide_render = lv < 0.02; LVL.scale = (max(0.01, lv), 1, 1)
    dr = ramp(f, 203, 209) * (1 - ramp(f, 217, 223)) + ramp(f, 278, 284) * (1 - ramp(f, 289, 293))
    sg = 1 if f < 250 else -1; lx = R_LUG[1] * math.sin(math.radians(30)) * sg
    DROP.hide_render = LOWT.hide_render = dr < 0.55; DROP.location = (6.75 * sg, 0, Z_LINE); DROP.scale = (1, 1, max(0.01, dr))
    LOWT.location = (lx, 0, Z0 + Z_EXT - 2.6); LOWT.scale = (sg * max(0.01, dr), 1, 1)
    pk = ramp(f, 104, 110) * (1 - ramp(f, 144, 150)) + ramp(f, 286, 291) * (1 - ramp(f, 313, 319))
    PRESS.hide_render = pk < 0.4; PRESS.location = (7.6 if f < 250 else 6.95, 0, 74.6 + 0.35 * (B - B_LOW)); PRESS.scale = (max(0.01, pk),) * 3
    near = max(ramp(cam_state(f)[1], Z_RET - 0.8, Z_RET - 0.1), 0.0)         # 白點回到圈裡才變亮
    q_ = nodes_of(GHOSTM)[3]; q_.inputs["Emission Strength"].default_value = 0.16 + 1.0 * near; q_.inputs["Base Color"].default_value = (*[0.25 + 0.75 * near] * 3, 1)
    GHOST.hide_render = lv < 0.02; GHOST.location = (-lx, -5.4, Z_LINE); GHOST.scale = (max(0.01, lv),) * 3
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    d = la - tt
    hk = P.get("shake", 0.0012) * d.length * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20)
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    cam.location = la; tgt.location = tt - Vector((0, 4, 0)); cam.data.lens = v[6]
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.aperture_fstop = P.get("fstop", 0.045)
    LROOT.location = (0, 0, tt.z)


if P.get("check", True):
    rep = {}
    names_ = ("cam", "sleeve", "plunger", "keys")
    for f in list(range(100, 216, 3)) + list(range(286, 372, 3)):
        pose(f); bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
        tr = {}
        for n_ in names_:
            m_ = bpy.data.objects[n_]; M_ = m_.matrix_world
            tr[n_] = BVHTree.FromPolygons([M_ @ v.co for v in m_.data.vertices], [tuple(p.vertices) for p in m_.data.polygons])
        for a, b_ in (("cam", "sleeve"), ("cam", "plunger"), ("cam", "keys"), ("sleeve", "keys"), ("sleeve", "plunger")):
            h_ = len(tr[a].overlap(tr[b_]))
            if h_:
                rep.setdefault(a + "/" + b_, []).append((f, h_))
    STATS["overlap"] = rep
    print("OVERLAP", rep)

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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "click_pen.blend"))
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
