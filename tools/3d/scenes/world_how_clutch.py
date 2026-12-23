"""離合器怎麼運作：踩下踏板發生什麼事（2026-12-23，頻道 B「How It Works 3D」，20 秒循環格式）。
真實情境：裸底盤的手排車在街上開，前面紅燈。輪子要停、引擎不能停。一次一件事：
  1 金色（跟著引擎轉）和藍色（一路連到後輪）平常被彈簧夾在一起，一起轉
  2 踩踏板 → 紅色撥叉推釋放軸承 → 銀色膜片彈簧像翹翹板 → 金色壓盤退開
  3 藍色圓盤兩面都有縫：藍色停、金色繼續轉（後面的街景跟著停下來）
  4 慢慢放踏板：先打滑發熱，再咬緊同速，車子起步，接回第 1 格
彈簧、壓盤、軸承、撥叉的位置都由踏板量 p 照槓桿比算（膜片彈簧支點 r=11.8，外緣 14.8、指尖 3.9）。
剖切用著色器活切（clipped，範本 world_how_jet_engine.py）：切掉「左邊而且上面」那四分之一，直切面和平切面深淺不同。
簡化：間隙放大、變速箱畫成直接傳動（輸入軸直通）、轉速放慢、飛輪和離合器放大約 1.4 倍。
單位 cm；車頭 +Y、左邊 -X、後軸在 y=0。用法：Blender -b --factory-startup -noaudio -P world_how_clutch.py -- params.json outdir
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

# ---------------- 剖切（著色器）：切掉 x<vx 且 z>VZ 的四分之一 ----------------
VZG = {"A": -12.0, "B": -3.0, "D": -3.0}   # 殼切低一點：露出金色外緣和上面的白漆，看得出誰在轉
CLIP = {"A": [], "B": [], "D": []}     # A＝不轉的殼、B＝金色（引擎側）、D＝藍色圓盤（最後才切）


def clipped(m, group="A", cap=(0.62, 0.10, 0.004), k_emit=0.5):
    VZ = VZG[group]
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
    vx = N.new("ShaderNodeValue"); vx.outputs[0].default_value = -60.0; CLIP[group].append(vx)
    c = math_("MULTIPLY", math_("LESS_THAN", sp.outputs["X"], vx.outputs[0]), math_("GREATER_THAN", sp.outputs["Z"], VZ))
    # 看到的是實心零件的背面：沿視線往回推，先碰到哪一個切面（兩個條件都成立的那一刻）
    tx = math_("DIVIDE", math_("SUBTRACT", vx.outputs[0], sp.outputs["X"]), si.outputs["X"])
    tz = math_("DIVIDE", math_("SUBTRACT", VZ, sp.outputs["Z"]), math_("MAXIMUM", si.outputs["Z"], 0.02))
    side = math_("GREATER_THAN", tx, tz)                 # 1＝直切面（朝觀眾）、0＝平切面（朝上）
    ts = math_("MAXIMUM", tx, tz)
    sc_ = N.new("ShaderNodeVectorMath"); sc_.operation = "SCALE"; L.new(g.outputs["Incoming"], sc_.inputs[0]); L.new(ts, sc_.inputs["Scale"])
    hit = N.new("ShaderNodeVectorMath"); hit.operation = "ADD"; L.new(g.outputs["Position"], hit.inputs[0]); L.new(sc_.outputs[0], hit.inputs[1])
    k = N.new("ShaderNodeBsdfPrincipled")
    k.inputs["Base Color"].default_value = (*[q * 0.45 for q in cap], 1); k.inputs["Roughness"].default_value = 0.42
    k.inputs["Specular IOR Level"].default_value = 0.25
    k.inputs["Emission Color"].default_value = (*cap, 1)
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "DIAGONAL"
    wv.inputs["Scale"].default_value = 0.55; wv.inputs["Distortion"].default_value = 0.6
    L.new(hit.outputs[0], wv.inputs["Vector"])
    e_ = math_("MULTIPLY", math_("ADD", math_("MULTIPLY", wv.outputs["Fac"], 0.12), 0.94), k_emit)
    L.new(math_("MULTIPLY", e_, math_("ADD", math_("MULTIPLY", side, 0.35), 0.65)), k.inputs["Emission Strength"])
    nn = N.new("ShaderNodeCombineXYZ")
    L.new(math_("MULTIPLY", side, -1.0), nn.inputs[0]); L.new(math_("SUBTRACT", 1.0, side), nn.inputs[2])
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


# ---------------- 材質（這支用的） ----------------
def mt(name, col, r0, r1, met=1.0, grime=0.06):
    return metal(name, col, rough=(r0, r1), brush=1.0, scratch=0.0, metallic=met, grime=grime)


C_GOLD, C_BLUE, C_RED = (0.95, 0.56, 0.10), (0.015, 0.17, 0.80), (0.75, 0.025, 0.02)
GOLD = clipped(mt("gold", C_GOLD, 0.24, 0.36, 1.0, 0.04), "B", (1.0, 0.60, 0.07), 0.62)
GOLD2 = clipped(mt("gold_cover", (0.72, 0.36, 0.06), 0.30, 0.42, 1.0, 0.05), "B", (0.62, 0.28, 0.02), 0.6)
SPRING = clipped(mt("spring_steel", (0.74, 0.76, 0.80), 0.20, 0.30, 1.0, 0.03), "B", (0.80, 0.84, 0.90), 0.75)
BLUE = clipped(plastic("blue", C_BLUE, 0.30, 0.4), "D", (0.02, 0.24, 1.0), 0.75)
LINING = clipped(plastic("lining", (0.05, 0.13, 0.36), 0.75), "D", (0.16, 0.50, 1.0), 0.8)
BLUE_S = plastic("blue_shaft", C_BLUE, 0.28, 0.4)
RED = plastic("red", C_RED, 0.32, 0.4)
WHITE = plastic("paint_white", (0.88, 0.88, 0.85), 0.5)
WHITE_B = clipped(plastic("paint_white_b", (0.88, 0.88, 0.85), 0.5), "B", (0.8, 0.8, 0.8), 0.5)
WHITE_D = clipped(plastic("paint_white_d", (0.88, 0.88, 0.85), 0.5), "D", (0.8, 0.8, 0.8), 0.5)
BELL = clipped(cast_alu("bell_alu", (0.50, 0.51, 0.53)), "A", (0.95, 0.15, 0.004), 0.55)
STEEL = mt("steel", (0.62, 0.63, 0.66), 0.2, 0.32)
DARK = mt("dark_steel", (0.20, 0.21, 0.23), 0.34, 0.48)
IRON = metal("iron", (0.17, 0.18, 0.20), rough=(0.42, 0.6), brush=1.0, scratch=0.0, metallic=0.55, grime=0.15)
RUBBER = plastic("rubber", (0.022, 0.022, 0.024), 0.75)
ALLOY = mt("alloy", (0.72, 0.73, 0.76), 0.24, 0.36, 1.0, 0.04)
FRAME = plastic("frame_paint", (0.10, 0.11, 0.13), 0.38, 0.3)
ENGINE = cast_alu("engine_alu", (0.42, 0.43, 0.45))
ROCKER = plastic("rocker", (0.05, 0.055, 0.065), 0.4, 0.3)
SEAT_M = plastic("seat", (0.24, 0.12, 0.06), 0.6)
DY, DK = plastic("dummy_y", (0.90, 0.52, 0.03), 0.45), plastic("dummy_k", (0.03, 0.03, 0.034), 0.5)
SHOE = plastic("shoe", (0.85, 0.85, 0.84), 0.5)


def ring_lathe(bm, prof, seg=64):
    """封閉環（X 軸）：prof 是 (r, x) 的封閉多邊形，全部 r>0。"""
    rows = [[bm.verts.new((x, r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg))) for k in range(seg)] for r, x in prof]
    n = len(rows)
    for i in range(n):
        a, b = rows[i], rows[(i + 1) % n]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))




def ringY(bm, prof, seg=96):
    """封閉多邊形 (r, y) 繞 Y 軸轉一圈的實心環。"""
    rows = [[bm.verts.new((r * math.sin(2 * math.pi * k / seg), y, r * math.cos(2 * math.pi * k / seg))) for k in range(seg)] for r, y in prof]
    n = len(rows)
    for i in range(n):
        a, b = rows[i], rows[(i + 1) % n]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))


def solidY(bm, prof, seg=96):
    lathe(bm, prof, seg, "Y")


def cylY(bm, y0, y1, r, c=(0, 0), seg=40):
    return lathe(bm, [(0, y0), (r, y0), (r, y1), (0, y1)], seg, "Y", (c[0], 0, c[1]))


def arcY(bm, r0, r1, y0, y1, a0, a1, n=8):
    """繞 Y 軸的扇形塊（封閉）。"""
    pr = [[bm.verts.new((r * math.sin(a0 + (a1 - a0) * i / n), y, r * math.cos(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
          for r, y in ((r0, y0), (r1, y0), (r1, y1), (r0, y1))]
    for j in range(4):
        for i in range(n):
            bm.faces.new((pr[j][i], pr[j][i + 1], pr[(j + 1) % 4][i + 1], pr[(j + 1) % 4][i]))
    bm.faces.new([pr[j][0] for j in range(4)]); bm.faces.new([pr[j][n] for j in range(3, -1, -1)])


def spurY(bm, N, r0, r1, y0, y1, ph=0.0):
    pts = []
    for i in range(N):
        for t, r in ((-0.30, r0), (-0.17, r1), (0.17, r1), (0.30, r0)):
            a = 2 * math.pi * (i + t) / N + ph
            pts.append((r * math.sin(a), r * math.cos(a)))
    prism(bm, pts, y0, y1, "Y")


def cap(bm, a, b_, r0, r1, mi=0):
    a, b_ = Vector(a), Vector(b_); d = b_ - a; q = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    for g in (bmesh.ops.create_cone(bm, segments=24, radius1=r0, radius2=r1, depth=d.length, matrix=Matrix.Translation((a + b_) / 2) @ q)["verts"],
              bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=r0, matrix=Matrix.Translation(a))["verts"],
              bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=r1, matrix=Matrix.Translation(b_))["verts"]):
        for f in {f for v in g for f in v.link_faces}:
            f.material_index = mi


# ---------------- 離合器（軸 = Y） ----------------
R_PIV, R_OUT, R_TIP = 11.8, 14.8, 3.9          # 膜片彈簧：支點、外緣、指尖半徑
LIFT = P.get("lift", 1.8)                       # 踏板到底時壓盤退開（放大）
Y_PIV, SL0 = 206.17, (207.6 - 202.4) / (R_OUT - R_TIP)
SL1 = SL0 - LIFT / (R_OUT - R_PIV)              # 外緣退 LIFT 時的斜率
TRAVEL = (SL0 - SL1) * (R_PIV - R_TIP)          # 指尖（釋放軸承）前進的距離
STATS.update({"plate_lift_cm_exaggerated": LIFT, "bearing_travel_cm": round(TRAVEL, 2), "lever_ratio": round((R_PIV - R_TIP) / (R_OUT - R_PIV), 2)})

GRP = empty("gold_spin"); PLATE = empty("plate", parent=GRP)
BGRP = empty("blue_spin"); DISC = empty("disc", parent=BGRP)
plain("flywheel", lambda bm: ringY(bm, [(3.0, 217.2), (9.2, 217.2), (9.2, 214.0), (17.3, 214.0), (17.3, 219.4), (3.0, 219.4)]), (GOLD,), GRP, 0.5)
def ring_teeth(bm, N=72, r0=17.32, r1=18.0, r2=18.9, y0=215.9, y1=218.4):
    o_ = [(r * math.sin(2 * math.pi * (i + t) / N), r * math.cos(2 * math.pi * (i + t) / N)) for i in range(N) for t, r in ((-0.30, r1), (-0.17, r2), (0.17, r2), (0.30, r1))]
    i_ = [(r0 * math.sin(math.atan2(u, v)), r0 * math.cos(math.atan2(u, v))) for u, v in o_]
    R = [[bm.verts.new((u, y, v)) for u, v in q] for q, y in ((o_, y0), (o_, y1), (i_, y1), (i_, y0))]
    n = len(o_)
    for a, b in zip(R, R[1:] + R[:1]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))


plain("ring_gear", ring_teeth, (SPRING,), GRP, 0.3)
plain("crank", lambda bm: solidY(bm, [(0, 217.6), (6.2, 217.6), (6.2, 223), (0, 223)], 64), (GOLD2,), GRP)
for i in range(6):
    a = 2 * math.pi * (i + 0.5) / 6
    plain(f"fw_bolt{i}", lambda bm, a=a: cylY(bm, 216.3, 217.3, 0.8, (4.6 * math.sin(a), 4.6 * math.cos(a)), 6), (SPRING,), GRP)
# 上蓋：背板＋六根柱（中間開窗看得到夾縫）＋法蘭
plain("cover_back", lambda bm: ringY(bm, [(10.7, 204.1), (16.2, 204.1), (17.3, 205.2), (17.3, 207.2), (16.7, 207.2), (16.7, 205.6), (15.9, 204.9), (10.7, 204.9)]), (GOLD2,), GRP, 0.5)
plain("cover_flange", lambda bm: ringY(bm, [(16.7, 212.9), (18.6, 212.9), (18.6, 213.9), (16.7, 213.9)]), (GOLD2,), GRP, 0.5)
for i in range(6):
    a = 2 * math.pi * i / 6
    plain(f"cover_post{i}", lambda bm, a=a: arcY(bm, 16.72, 17.28, 207.1, 213.0, a - 0.17, a + 0.17), (GOLD2,), GRP, 0.5)
    plain(f"cov_bolt{i}", lambda bm, a=a: cylY(bm, 212.0, 212.95, 0.62, (18.0 * math.sin(a), 18.0 * math.cos(a)), 6), (SPRING,), GRP)
    plain(f"rivet{i}", lambda bm, a=a: cylY(bm, 203.5, 206.9, 0.42, (R_PIV * math.sin(a + 0.52), R_PIV * math.cos(a + 0.52)), 16), (SPRING,), GRP)
for q, yy in enumerate((Y_PIV - 0.62, Y_PIV + 0.62)):       # 支點環
    plain(f"piv_ring{q}", lambda bm, yy=yy: ringY(bm, [(R_PIV + 0.34 * math.cos(t), yy + 0.34 * math.sin(t)) for t in [2 * math.pi * j / 12 for j in range(12)]]), (GOLD2,), GRP, 1.2)
# 壓盤（跟引擎轉，會前後動）
plain("pressure_plate", lambda bm: ringY(bm, [(9.9, 211.6), (16.2, 211.6), (16.2, 208.7), (15.3, 208.5), (15.1, 207.9), (14.5, 207.9), (14.2, 208.6), (9.9, 208.6)]), (GOLD,), PLATE, 0.5)


def spring_y(r, sl):
    return Y_PIV + sl * (r - R_PIV)


def spring_fill(bm, sl=SL0, NF_=18, th=0.26):
    for i in range(NF_):
        a = 2 * math.pi * i / NF_; w = math.pi / NF_
        sec = [(R_TIP, 0.60), (6.0, 0.72), (8.5, 0.80), (9.6, 0.80), (10.0, 0.985), (12.0, 0.985), (R_OUT, 0.985)]
        rows = []
        for r, k in sec:
            y = spring_y(r, sl)
            rows.append([bm.verts.new((r * math.sin(a + s * w * k), y + d, r * math.cos(a + s * w * k))) for s, d in ((-1, -th), (0, -th), (1, -th), (1, th), (0, th), (-1, th))])
        for p, q in zip(rows, rows[1:]):
            for j in range(6):
                bm.faces.new((p[j], p[(j + 1) % 6], q[(j + 1) % 6], q[j]))
        bm.faces.new(rows[0][::-1]); bm.faces.new(rows[-1])


SPR = plain("diaphragm", spring_fill, (SPRING,), GRP, 0.5)
SPR.shape_key_add(name="rest"); _k = SPR.shape_key_add(name="pressed")
for v in SPR.data.vertices:
    r_ = math.hypot(v.co.x, v.co.z)
    _k.data[v.index].co = (v.co.x, v.co.y + (SL1 - SL0) * (r_ - R_PIV), v.co.z)
# 白漆記號：金色在飛輪外緣、上蓋背面；藍色在圓盤、軸
for i in range(3):
    a = 2 * math.pi * (i + 0.5) / 3
    plain(f"gmark{i}", lambda bm, a=a: (arcY(bm, 17.25, 17.45, 214.1, 215.85, a - 0.11, a + 0.11), arcY(bm, 17.2, 17.42, 205.3, 207.1, a - 0.11, a + 0.11), arcY(bm, 11.0, 16.0, 203.95, 204.15, a - 0.08, a + 0.08)), (WHITE_B,), GRP)

HEAT = []
_nt, _N, _L, _b = nodes_of(LINING)               # 打滑時磨擦片燒成橘紅（表面和切面一起變）
_v = _N.new("ShaderNodeValue"); _v.outputs[0].default_value = 0.0; HEAT.append(_v)
_b.inputs["Emission Color"].default_value = (1.0, 0.10, 0.002, 1)
_mu = _N.new("ShaderNodeMath"); _mu.operation = "MULTIPLY"; _mu.inputs[1].default_value = 1.1; _L.new(_v.outputs[0], _mu.inputs[0]); _L.new(_mu.outputs[0], _b.inputs["Emission Strength"])
_kk = [n for n in _N if n.type == "BSDF_PRINCIPLED" and n != _b][0]
_mx = _N.new("ShaderNodeMix"); _mx.data_type = "RGBA"; _L.new(_v.outputs[0], _mx.inputs["Factor"])
_mx.inputs["A"].default_value = tuple(_kk.inputs["Emission Color"].default_value); _mx.inputs["B"].default_value = (1.5, 0.13, 0.0, 1)
_L.new(_mx.outputs["Result"], _kk.inputs["Emission Color"])
for _q in (_b, _kk):                             # 底色也要一起變暗，不然藍色反光加橘光會變粉紅
    _m2 = _N.new("ShaderNodeMix"); _m2.data_type = "RGBA"; _L.new(_v.outputs[0], _m2.inputs["Factor"])
    _m2.inputs["A"].default_value = tuple(_q.inputs["Base Color"].default_value); _m2.inputs["B"].default_value = (0.03, 0.006, 0.001, 1)
    _L.new(_m2.outputs["Result"], _q.inputs["Base Color"])
# 藍色圓盤
plain("disc_core", lambda bm: ringY(bm, [(3.2, 212.35), (16.45, 212.35), (16.45, 213.25), (3.2, 213.25)]), (BLUE,), DISC, 0.5)
plain("disc_hub", lambda bm: ringY(bm, [(1.7, 210.3), (3.5, 210.3), (3.5, 211.6), (5.0, 211.7), (5.0, 213.9), (3.5, 214.0), (3.5, 216.3), (1.7, 216.3)], 64), (BLUE,), DISC, 0.5)
for i in range(24):
    a = 2 * math.pi * i / 24
    plain(f"pad{i}", lambda bm, a=a: (arcY(bm, 10.0, 16.1, 211.65, 212.33, a - 0.118, a + 0.118, 4), arcY(bm, 10.0, 16.1, 213.27, 213.95, a - 0.118, a + 0.118, 4)), (LINING,), DISC, 0.4)
    if i % 2 == 0:
        plain(f"padriv{i}", lambda bm, a=a: [cylY(bm, 211.62, 211.8, 0.36, (r * math.sin(a), r * math.cos(a)), 14) for r in (11.5, 14.4)], (WHITE_D,), DISC)
for i in range(6):                             # 減震彈簧
    a = 2 * math.pi * (i + 0.5) / 6
    def coil(bm, a=a):
        n = 90; pts = []
        for j in range(n + 1):
            t = j / n; u = (t - 0.5) * 4.4; ph = t * 2 * math.pi * 6
            rr, y = 7.4 + 0.95 * math.cos(ph), 212.8 + 0.95 * math.sin(ph)
            pts.append((rr * math.sin(a) + u * math.cos(a), y, rr * math.cos(a) - u * math.sin(a)))
        tube(bm, pts, 0.24, 8)
    plain(f"damper{i}", coil, (STEEL,), DISC, 1.0)
for i in range(3):
    a = 2 * math.pi * i / 3
    plain(f"dmark{i}", lambda bm, a=a: (arcY(bm, 9.4, 16.3, 211.62, 211.8, a - 0.06, a + 0.06), arcY(bm, 16.4, 16.62, 212.4, 213.2, a - 0.11, a + 0.11)), (WHITE_D,), DISC)

# 打滑發熱：兩個接觸面的亮環
HOT = []


def hot_mat():
    m = new_mat("hot"); nt, N, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (0.1, 0.02, 0.0, 1); b.inputs["Emission Color"].default_value = (1.0, 0.27, 0.02, 1)
    clipped(m, "B", (1.0, 0.27, 0.02), 1.0)
    v = N.new("ShaderNodeValue"); v.outputs[0].default_value = 0; HOT.append(v)
    L.new(v.outputs[0], b.inputs["Emission Strength"])
    k = [n for n in N if n.type == "BSDF_PRINCIPLED" and n != b][0]
    L.new(v.outputs[0], k.inputs["Emission Strength"])
    return m


HOTM = hot_mat()
HOTO = [plain(f"hot{q}", lambda bm, y=y: ringY(bm, [(10.05, y - 0.14), (16.3 + 1.05 * (1 - q), y - 0.14), (16.3 + 1.05 * (1 - q), y + 0.14), (10.05, y + 0.14)]), (HOTM,), DISC if q else GRP) for q, y in enumerate((214.16, 211.80))]
for o in HOTO:
    o.visible_shadow = False
_hl = bpy.data.lights.new("hot_l", "POINT"); _hl.color = (1.0, 0.20, 0.02); _hl.shadow_soft_size = 3.0; _hl.use_shadow = False
HOTL = bpy.data.objects.new("hot_l", _hl); sc.collection.objects.link(HOTL); HOTL.location = (-19, 212.8, 13)

# 藍色軸：圓盤 → 變速箱（直接傳動）→ 傳動軸 → 後輪
plain("input_shaft", lambda bm: solidY(bm, [(0, 164), (1.9, 164), (1.9, 216.8), (0, 216.8)], 40), (BLUE_S,), BGRP)
for i, (y0, y1, n, r) in enumerate(((186.0, 189.6, 26, 6.2), (180.2, 183.2, 20, 5.0), (174.0, 177.6, 30, 7.2))):
    plain(f"gear_b{i}", lambda bm, y0=y0, y1=y1, n=n, r=r: spurY(bm, n, r - 0.75, r, y0, y1), (BLUE_S,), BGRP, 0.3)
plain("sync", lambda bm: [cylY(bm, y0, y0 + 1.6, 3.6) for y0 in (184.0, 178.0)], (STEEL,), BGRP)
plain("prop", lambda bm: solidY(bm, [(0, 34), (3.6, 34), (3.6, 150), (4.6, 152), (4.6, 156), (3.0, 158), (3.0, 165), (0, 165)], 48), (BLUE_S,), BGRP)
plain("prop_rear", lambda bm: (cylY(bm, 27, 35, 4.4), box(bm, (-3.4, 24, -1.1), (3.4, 30, 1.1))), (DARK,), BGRP)
for q in (1, -1):
    plain(f"prop_line{q}", lambda bm, q=q: box(bm, (-0.75, 38, min(q * 3.5, q * 3.85)), (0.75, 149, max(q * 3.5, q * 3.85))), (WHITE,), BGRP)
    plain(f"shaft_line{q}", lambda bm, q=q: box(bm, (-0.4, 166, min(q * 1.8, q * 2.06)), (0.4, 173.6, max(q * 1.8, q * 2.06))), (WHITE,), BGRP)

# ---------------- 不轉的殼：鐘形殼、變速箱（切開） ----------------
def spl(pts, n=5):
    return [(v.x, v.y) for v in catmull([(r, y, 0) for r, y in pts], n)]


BELL_P = [(22.8, 222.4), (22.8, 220.4), (21.6, 220.0)] + spl([(21.5, 219.6), (21.4, 214), (21.1, 208), (20.3, 202), (19.2, 196.4), (18.4, 193.0)]) + \
         [(4.0, 193.0), (4.0, 194.7), (16.9, 194.7)] + spl([(17.7, 196.6), (18.9, 202.4), (19.7, 208.2), (20.0, 214), (20.2, 219)]) + [(20.2, 222.4)]
plain("bell", lambda bm: ringY(bm, BELL_P), (BELL,), smooth_angle=0.6)
for i in range(10):
    a = 2 * math.pi * (i + 0.5) / 10
    plain(f"bell_bolt{i}", lambda bm, a=a: cylY(bm, 219.4, 220.4, 0.75, (22.0 * math.sin(a), 22.0 * math.cos(a)), 6), (BELL,))


def gearbox_ring(bm):
    """方管狀變速箱（外殼 − 內腔，封閉實體）。"""
    o_, i_ = rrect_pts(0, -4.5, 12.6, 15.0, 4, 6), rrect_pts(0, -4.5, 11.0, 13.4, 3, 6)
    y0, y1 = 167.0, 193.0
    R = [[bm.verts.new((u, y, v)) for u, v in p] for p, y in ((o_, y0), (o_, y1), (i_, y1), (i_, y0))]
    n = len(o_)
    for a, b in zip(R, R[1:] + R[:1]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))


plain("gearbox", gearbox_ring, (BELL,))
plain("gearbox_rear", lambda bm: ringY(bm, [(2.4, 164.0), (7.5, 164.0), (9.6, 166.95), (2.4, 166.95)], 48), (BELL,))
plain("gb_wall", lambda bm: ringY(bm, [(2.2, 191.2), (10.8, 191.2), (10.8, 192.9), (2.2, 192.9)], 48), (BELL,))
CNT = empty("counter", (0, 0, -11.6))
for i, (y0, y1, n, r) in enumerate(((186.0, 189.6, 24, 5.9), (180.2, 183.2, 30, 7.1), (174.0, 177.6, 20, 4.9))):
    plain(f"gear_c{i}", lambda bm, y0=y0, y1=y1, n=n, r=r: spurY(bm, n, r - 0.75, r, y0, y1), (STEEL,), CNT, 0.3)
plain("counter_shaft", lambda bm: cylY(bm, 168, 192, 1.7), (STEEL,), CNT)
plain("guide_tube", lambda bm: ringY(bm, [(2.05, 194.6), (2.55, 194.6), (2.55, 206.0), (2.05, 206.0)], 48), (STEEL,))

# ---------------- 踏板側（紅）：踏板 → 油管 → 分泵 → 撥叉 → 釋放軸承 ----------------
BRG = empty("bearing")
plain("brg_body", lambda bm: ringY(bm, [(2.7, 198.2), (4.6, 198.2), (4.6, 199.4), (5.9, 199.6), (5.9, 201.4), (5.0, 201.6), (4.3, 202.12), (3.6, 202.12), (3.2, 201.6), (2.7, 201.4)], 64), (RED,), BRG, 0.5)
F_PZ, F_TOP = -14.5, 27.5                       # 撥叉支點、頂端高度
FORK = empty("fork", (0, 197.55, F_PZ))


def fork_fill(bm):
    z = lambda q: q - F_PZ
    rbox(bm, 0, (z(-15.6) + z(-6.0)) / 2, 2.0, 4.8, 0.8, -0.6, 0.6, "Y")
    for s in (-1, 1):
        rbox(bm, s * 4.0, z(0), 1.1, 7.2, 0.7, -0.6, 0.6, "Y")
    rbox(bm, 0, z(-6.4), 5.1, 1.4, 0.7, -0.58, 0.58, "Y"); rbox(bm, 0, z(6.6), 5.1, 1.5, 0.7, -0.58, 0.58, "Y")
    rbox(bm, -1.75, (z(6.0) + z(F_TOP)) / 2, 1.6, (F_TOP - 6.0) / 2, 0.8, -2.75, -1.55, "Y")   # 上臂往後彎，踩下去才不會擋住膜片彈簧
    rbox(bm, -1.75, z(7.2), 1.6, 1.6, 0.6, -2.75, 0.55, "Y")


plain("fork_arm", fork_fill, (RED,), FORK, 0.5)
plain("fork_ball", lambda bm: (cap(bm, (0, 194.6, F_PZ), (0, 196.6, F_PZ), 1.1, 1.3)), (STEEL,))
plain("slave", lambda bm: (cylY(bm, 176.5, 189.5, 2.7, (-1.75, F_TOP - 2.0)), cylY(bm, 189.4, 190.6, 3.1, (-1.75, F_TOP - 2.0)), cylY(bm, 175.2, 176.6, 1.7, (-1.75, F_TOP - 2.0), 6)), (DARK,), smooth_angle=0.5)
plain("slave_mt", lambda bm: (box(bm, (-3.4, 179, 10.2), (0.4, 187, F_TOP - 4.0)),), (DARK,))
ROD = plain("slave_rod", lambda bm: (cylY(bm, 177.5, 194.5, 0.95, (-1.75, F_TOP - 2.0), 20), cylY(bm, 193.25, 194.8, 1.5, (-1.75, F_TOP - 2.0), 20),), (RED,), smooth_angle=0.5)

PX, PPY, PPZ, PL = -20.0, 186.0, 71.0, 42.0       # 踏板支點、臂長
PED = empty("pedal", (PX, PPY, PPZ))
PED_A0, PED_A1 = math.radians(-9), math.radians(10)      # 放開、踩到底（底端往車頭 +Y）


def pedal_fill(bm):
    prism(bm, [(-1.7, 2.0), (1.7, 2.0), (1.4, -PL + 2), (-1.4, -PL + 2)], -0.8, 0.8, "X")
    cylX(bm, -2.6, 2.6, 2.0, (0, 0), 24)


plain("pedal_arm", pedal_fill, (RED,), PED, 0.5)
plain("pedal_pad", lambda bm: rbox(bm, 0, -PL, 4.6, 4.2, 1.0, -2.4, -0.9, "Y"), (RUBBER,), PED)
plain("pedal_ribs", lambda bm: [box(bm, (-3.8, -2.75, -PL + q - 0.3), (3.8, -2.35, -PL + q + 0.3)) for q in (-2.4, -0.8, 0.8, 2.4)], (DARK,), PED)
for x in (-4.0, 9.0):                           # 煞車、油門踏板
    plain(f"pedal{x}", lambda bm, x=x: (cylX(bm, x - 1.5, x + 1.5, 1.8, (PPY, PPZ), 20), prism(bm, [(PPY - 1.5, PPZ), (PPY + 1.5, PPZ), (PPY - 5, PPZ - PL + 3), (PPY - 8, PPZ - PL + 3)], x - 0.7, x + 0.7, "X"),
                                       rbox(bm, x, PPZ - PL + 1, 4.2, 4.0, 1.0, PPY - 9.6, PPY - 7.4, "Y")), (DARK,), smooth_angle=0.4)
plain("pedal_bar", lambda bm: (cylX(bm, -24, 38, 1.5, (PPY, PPZ), 20), box(bm, (36.4, PPY - 2, -18), (39.6, PPY + 2, PPZ + 2)),
                              cylX(bm, -25, -23, 2.4, (PPY, PPZ), 20)), (FRAME,))
MC = (PX, 198.0, 58.0)
plain("master", lambda bm: (cylY(bm, 195, 209, 2.2, (PX, MC[2])), cylY(bm, 194, 195.1, 3.0, (PX, MC[2])), rbox(bm, PX, 202, 2.6, 4.0, 1.2, MC[2] + 1.8, MC[2] + 7, "Z")), (DARK,), smooth_angle=0.5)
MROD = plain("master_rod", lambda bm: cylY(bm, 184.5, 195, 0.8, (PX, MC[2]), 16), (RED,), smooth_angle=0.5)
plain("hose", lambda bm: tube(bm, catmull([(PX, 209, MC[2]), (PX + 1, 214, MC[2] - 2), (PX + 7, 213, 49), (-7, 204, 41), (-2, 190, 36), (0, 177, 33), (-1.5, 170.5, 30), (-1.75, 172, 26), (-1.75, 175.4, F_TOP - 2.0)], 8), 0.95, 12), (RED,), smooth_angle=1.2)

# ---------------- 駕駛（碰撞測試假人）：左腳用反向運動學踩踏板 ----------------
HIP = Vector((PX - 1, 113, 30))
TH, SH = 45.0, 43.0


def body_fill(bm):
    cap(bm, (PX - 8, 111, 30), (PX + 8, 111, 30), 9.5, 9.5, 1)
    rbox(bm, PX, 110, 17, 11, 8, 36, 76, "Z", 6)
    cap(bm, (PX, 108, 74), (PX, 109, 84), 5, 5, 1)
    vs = bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=11.0, matrix=Matrix.Translation((PX, 111, 95)) @ Matrix.Diagonal((0.92, 1.05, 1.12, 1)))["verts"]
    # 右腿放在煞車上
    k = Vector((PX + 12, 150, 47)); an = Vector((-5, 162, 14))
    cap(bm, HIP + Vector((14, 0, 0)), k, 8, 6); cap(bm, k, k + Vector((0.1, 0, 0)), 6.6, 6.6, 1); cap(bm, k, an, 5.8, 4.4)
    for s, x in ((-1, -13), (1, 13)):           # 手臂握方向盤
        el = Vector((PX + s * 21, 126, 48)); ha = Vector((PX + s * 13.5, 151, 62))
        cap(bm, (PX + s * 19, 109, 71), (PX + s * 19.1, 109, 71), 6.6, 6.6, 1); cap(bm, (PX + s * 19, 109, 70), el, 5.2, 4.6)
        cap(bm, el, el + Vector((0.1, 0, 0)), 5.2, 5.2, 1); cap(bm, el, ha, 4.4, 3.6); cap(bm, ha, ha + Vector((0, 2, 1)), 4.4, 4.0, 1)


plain("driver", body_fill, (DY, DK), smooth_angle=0.8)
for k in range(4):                              # 頭側的測試標記
    plain(f"hm{k}", lambda bm, k=k: prism(bm, [(111, 95)] + [(111 + 4.2 * math.cos(a), 95 + 4.2 * math.sin(a)) for a in [math.pi / 2 * (k + j / 8) for j in range(9)]], PX - 10.6, PX - 9.4, "X"), (DK if k % 2 else WHITE,))


def shoe_fill(bm):
    """腳踝在原點，鞋尖朝 +Y。"""
    prism(bm, [(-7, -9.5), (19, -9.5), (20.5, -7.8), (-7.6, -7.0)], -4.4, 4.4, "X")
    for f in bm.faces:
        f.material_index = 1
    n0 = set(bm.faces)
    cap(bm, (0, -3, -4), (0, 0, 2), 5.0, 4.9); cap(bm, (0, 2, -4.5), (0, 15.5, -5.4), 4.6, 3.6)


SHOE_L = plain("shoe_L", shoe_fill, (DK, SHOE), smooth_angle=0.7)
SHOE_R = plain("shoe_R", shoe_fill, (DK, SHOE), smooth_angle=0.7); SHOE_R.location = (-5, 162, 14); SHOE_R.rotation_euler = (math.radians(38), 0, 0)
THIGH = plain("thigh_L", lambda bm: (cap(bm, (0, 0, 0), (0, 0, TH), 8, 6), cap(bm, (0, 0, TH), (0.1, 0, TH), 6.6, 6.6, 1)), (DY, DK), smooth_angle=0.8)
SHIN = plain("shin_L", lambda bm: cap(bm, (0, 0, 0), (0, 0, SH), 5.8, 4.4), (DY, DK), smooth_angle=0.8)
for o in (THIGH, SHIN):
    o.rotation_mode = "QUATERNION"

# ---------------- 後軸、車輪 ----------------
GZ = -32.0
R_TYRE = 32.0
HALF = 75.0


def tyre_fill(bm):
    lathe(bm, [(21.5, -9), (27, -10.6), (30.5, -10), (31.6, -8.2), (31.7, 8.2), (30.5, 10), (27, 10.6), (21.5, 9)], 96, "X")


def tread_fill(bm):
    for i in range(60):
        a = 2 * math.pi * i / 60
        for x0, x1, off in ((-8.6, -4.6, 0.0), (-3.9, -0.4, 0.5), (0.4, 3.9, 0.0), (4.6, 8.6, 0.5)):
            vs = box(bm, (x0, -1.2, 31.2), (x1, 1.2, 32.0))
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(a + off * math.pi / 30, 3, "X"), verts=vs)


def rim_fill(bm, s):
    ring_lathe(bm, [(21.6, -9.2), (22.2, -9.2), (22.2, 9.2), (21.6, 9.2), (19.8, 6.5), (19.4, 0), (19.8, -6.5)], 72)
    for i in range(10):
        vs = rbox_v(bm, s)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(2 * math.pi * i / 10, 3, "X"), verts=vs)
    lathe(bm, [(0, min(s * 3, s * 7.6)), (5.6, min(s * 3, s * 7.6)), (5.6, max(s * 3, s * 7.6)), (0, max(s * 3, s * 7.6))], 40, "X")


def rbox_v(bm, s):
    n0 = set(bm.verts)
    a, b = sorted((s * 4.0, s * 7.0))
    prism(bm, [(-1.7, 4.5), (1.7, 4.5), (1.15, 20.6), (-1.15, 20.6)], a, b, "X")
    return [v for v in bm.verts if v not in n0]


def make_wheel(name, parent, x, s, col=None):
    e = empty(name, (x, 0, 0), parent)
    plain(name + "_tyre", lambda bm: ring_lathe(bm, [(21.9, -9), (27, -10.6), (30.4, -10), (31.4, -8.4), (31.4, 8.4), (30.4, 10), (27, 10.6), (21.9, 9)], 96), (RUBBER,), e, 0.5)
    plain(name + "_tread", tread_fill, (RUBBER,), e)
    plain(name + "_rim", lambda bm: rim_fill(bm, s), (ALLOY,), e, 0.5)
    a, b = sorted((-s * 11.5, -s * 9.8))
    plain(name + "_disc", lambda bm: lathe(bm, [(0, a), (15, a), (15, b), (0, b)], 64, "X"), (STEEL,), e)
    a, b = sorted((-s * 9.85, -s * 2.0))
    plain(name + "_drum", lambda bm: lathe(bm, [(0, a), (16.2, a), (16.2, b), (0, b)], 64, "X"), (DARK,), e)
    a, b = sorted((-s * 9.9, s * 4.2))
    plain(name + "_hub", lambda bm: lathe(bm, [(0, a), (7.5, a), (7.5, b), (0, b)], 40, "X"), (DARK,), e)
    if col:               # 胎面與胎側的漆線（兩條，看得出誰轉得快）
        for q in (0, 1):
            def mark(bm, q=q):
                v = box(bm, (-9.4, -2.6, 31.9), (9.4, 2.6, 32.25))
                v += box(bm, (10.3, -2.6, 23.2), (10.9, 2.6, 31.2)) + box(bm, (-10.9, -2.6, 23.2), (-10.3, 2.6, 31.2))
                bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * q, 3, "X"), verts=v)
            plain(name + f"_mk{q}", mark, (col,), e)
    return e




RW = {-1: empty("rw_L"), 1: empty("rw_R")}
FWH = {}
for s in (-1, 1):
    make_wheel(f"wheel_{'L' if s < 0 else 'R'}", RW[s], s * HALF, s, BLUE_S)
    k = empty(f"knuckle{s}", (s * HALF, 270, 0)); FWH[s] = make_wheel(f"front{s}", k, 0, s)
OUT_P = [(0, -61), (3.7, -61), (3.7, -13.5)] + spl([(4.9, -11.5), (7.4, -9.6), (11.4, -7.8), (13.4, -5.2), (14.0, -1), (14.0, 3.2), (13.4, 7.2), (11.4, 9.6), (7.4, 11.2), (4.9, 12.6)]) + [(3.7, 14.4), (3.7, 61), (0, 61)]
plain("axle_house", lambda bm: lathe(bm, OUT_P, 96, "X"), (IRON,))
plain("axle_nose", lambda bm: lathe(bm, [(0, 9), (7.6, 9), (7.2, 13), (5.6, 16.5), (5.2, 20), (5.0, 25.5), (0, 25.5)], 72, "Y"), (IRON,))

# ---------------- 裸底盤 ----------------
RAIL = [(-62, 17), (-24, 19), (24, 19), (62, 2), (92, -19), (232, -19), (252, 6), (268, 12), (312, 12)]
for s in (-1, 1):
    def rail(bm, s=s):
        prev = None
        for y, z in RAIL:
            v = [bm.verts.new(p) for p in ((s * 39, y, z - 4.5), (s * 45, y, z - 4.5), (s * 45, y, z + 4.5), (s * 39, y, z + 4.5))]
            if prev:
                for i in range(4):
                    bm.faces.new((prev[i], prev[(i + 1) % 4], v[(i + 1) % 4], v[i]))
            else:
                bm.faces.new(list(reversed(v)))
            prev = v
        bm.faces.new(prev)
    plain(f"rail{s}", rail, (FRAME,), smooth_angle=0.3)
    for j in range(4):
        L_ = 52 - j * 11
        def leaf(bm, s=s, j=j, L_=L_):
            n = 14; up = []; dn = []
            for i in range(n + 1):
                y = -L_ + 2 * L_ * i / n; z = 5.2 - j * 0.95 + 6.0 * (y / 52) ** 2
                up.append((y, z)); dn.append((y, z - 0.8))
            prism(bm, up + dn[::-1], s * 50 - 3, s * 50 + 3, "X")
        plain(f"leaf{s}{j}", leaf, (DARK,))
    plain(f"shock{s}", lambda bm, s=s: tube(bm, [(s * 33, -7, -2), (s * 36, -22, 17)], 1.6), (STEEL,))
for y0, z0 in ((-60, 17), (52, 7), (100, -19), (160, -19), (300, 12)):
    plain(f"xmember{y0}", lambda bm, y0=y0, z0=z0: box(bm, (-39.02, y0 - 2.6, z0 - 3), (39.02, y0 + 2.6, z0 + 3)), (FRAME,))
plain("floor", lambda bm: (box(bm, (-38, 84, 2.0), (-7, 172, 3.4)), box(bm, (10, 84, 2.0), (38, 172, 3.4)), *[box(bm, (x - 1.5, y - 1.5, -15), (x + 1.5, y + 1.5, 2.1)) for x in (-36, 36) for y in (88, 128, 168)]), (ALLOY,))
for x in (PX, 21):
    plain(f"seat{x}", lambda bm, x=x: (rbox(bm, x, 116, 16, 19, 6, 11, 21, "Z"), rbox(bm, x, 46, 15, 29, 7, 88, 97, "Y"), rbox(bm, x, 83, 8, 7, 3, 89, 96, "Y"), box(bm, (x - 12, 100, 3.3), (x + 12, 132, 11.2))), (SEAT_M,))
wh_ = plain("steer_wheel", lambda bm: (ring_lathe(bm, [(15.0 + 1.1 * math.cos(t), 1.1 * math.sin(t)) for t in [2 * math.pi * j / 10 for j in range(10)]], 48), box(bm, (-0.6, -15, -1.2), (0.6, 15, 1.2)), box(bm, (-0.6, -1.2, -15), (0.6, 1.2, 0)), cylX(bm, -2.0, 1.2, 3.4)), (DK,))
wh_.rotation_euler = (0, math.radians(28), math.radians(90)); wh_.location = (PX, 154, 63)
plain("column", lambda bm: tube(bm, [(PX, 154, 62.5), (PX, 178, 78), (PX, 185, 72)], 1.6, 16), (DARK,))

# 引擎
plain("engine", lambda bm: (rbox(bm, 0, 4, 19, 21, 3, 222.5, 290, "Y"), rbox(bm, 0, -19, 15, 7, 3, 226, 286, "Y"), rbox(bm, 0, 30, 15, 6.5, 2, 224, 289, "Y")), (ENGINE,))
plain("rocker", lambda bm: rbox(bm, 0, 39.4, 11, 3.6, 2.4, 226, 287, "Y"), (ROCKER,))
for i in range(4):
    y = 235 + i * 14.5
    plain(f"coil{i}", lambda bm, y=y: (cylZ(bm, 42.8, 45.5, 2.2, (0, y), 20), rbox(bm, 0, y, 2.8, 2.0, 0.8, 45.4, 47.4, "Z")), (DK,))
    plain(f"intake{i}", lambda bm, y=y: tube(bm, catmull([(-15, y, 29), (-23, y, 31), (-29, y, 38), (-28, y, 46), (-20, y, 50)], 6), 2.7, 18), (ALLOY,), smooth_angle=1.0)
    plain(f"rib{i}", lambda bm, y=y: rbox(bm, y, 3, 1.0, 16, 0.6, -20.2, -18.9, "X"), (ENGINE,))
    plain(f"exh{i}", lambda bm, y=y, i=i: tube(bm, catmull([(15, y, 28), (25, y, 24), (30, 226 + i * 6, 8), (30, 212, -6)], 6), 2.1, 16), (DARK,), smooth_angle=1.0)
for i in range(7):                              # 引擎後緣一圈螺栓、側面機油濾芯與油底殼螺栓
    plain(f"eb{i}", lambda bm, i=i: cylX(bm, -20.6, -18.9, 1.0, (226.5, -12 + 5.6 * i), 6), (STEEL,), smooth_angle=0.4)
    plain(f"pb{i}", lambda bm, i=i: cylX(bm, -19.7, -14.9, 0.8, (229 + 9 * i, -14.2), 6), (STEEL,), smooth_angle=0.4)
plain("oil_filter", lambda bm: (cylX(bm, -31, -20, 5.2, (240, -6), 32), cylX(bm, -31.6, -30.9, 4.4, (240, -6), 12)), (plastic("filter_white", (0.75, 0.74, 0.70), 0.35, 0.4),), smooth_angle=0.5)
plain("starter", lambda bm: (cylY(bm, 224, 236, 4.6, (-24, 9)), cylY(bm, 226, 234, 2.4, (-24, 15))), (DARK,), smooth_angle=0.5)
plain("plenum", lambda bm: rbox(bm, -17, 50, 5.5, 5, 4, 228, 284, "Y"), (ALLOY,))
plain("exh_pipe", lambda bm: tube(bm, catmull([(30, 214, -6), (30, 120, -9), (28, 60, -6)], 8), 2.8, 20), (DARK,))
plain("muffler", lambda bm: rbox(bm, 28, -5, 6, 5, 3, 24, 60, "Y"), (DARK,))
plain("alternator", lambda bm: (cylY(bm, 276, 289, 6.0, (-22, 10)), *[cylY(bm, 278 + 2.2 * j, 279 + 2.2 * j, 6.3, (-22, 10)) for j in range(4)]), (ALLOY,), smooth_angle=0.5)
PUL = empty("pulley", (0, 0, -8)); PUL2 = empty("pulley2", (-22, 0, 10))
for p_, r_ in ((PUL, 9.5), (PUL2, 4.2)):
    plain(f"pul{r_}", lambda bm, r_=r_: (cylY(bm, 290.5, 294, r_), *[box(bm, (-0.6, 293.8, min(0, s * r_ * .85)), (0.6, 294.4, max(0, s * r_ * .85))) for s in (1, -1)]), (mt("pg", C_GOLD, .25, .35),), p_, 0.5)
plain("belt", lambda bm: [tube(bm, [(0 - 9.4 * .55, 292.2, -8 + 9.4 * .83 * q + (0)), (-22 - 4.2 * .55, 292.2, 10 + 4.2 * .83 * q)], 0.7, 8) for q in (1, -1)], (RUBBER,))
plain("radiator", lambda bm: (rbox(bm, 0, 22, 30, 22, 2, 304, 310, "Y"),), (DK,))
plain("rad_fins", lambda bm: [box(bm, (-27, 310.02, 3 + 2.6 * j), (27, 310.6, 4 + 2.6 * j)) for j in range(15)], (DARK,))
plain("front_axle", lambda bm: cylX(bm, -62, 62, 3.0, (270, -4)), (DARK,))
for s in (-1, 1):
    plain(f"lamp{s}", lambda bm, s=s: cap(bm, (s * 38, 304, 26), (s * 38, 312, 26), 7, 8), (ALLOY,))

# ---------------- 時間軸 ----------------
F_OPEN_A, F_OPEN_B, F_OPEN_D = (56, 84), (92, 116), (146, 166)
F_PRESS, F_REL, F_GRIP, F_SHUT = (188, 214), (296, 322), (322, 360), (392, 418)
SP = {"wide": 17.0, "mid": 8.0, "idle": 8.0}


def pedal(f):
    a = ramp(f, *F_PRESS)
    if f < F_REL[0]:
        return a
    return 1 - 0.93 * ramp(f, *F_REL) - 0.07 * ramp(f, *F_GRIP)


def rates(f):
    """金色、藍色每格轉幾度。"""
    g = keyf(f, [(1, SP["wide"]), (36, SP["wide"]), (84, SP["mid"]), (196, SP["mid"]), (222, SP["idle"]), (330, SP["idle"]), (362, SP["mid"]), (396, SP["mid"]), (440, SP["wide"]), (NF, SP["wide"])])
    if f <= 202:
        return g, g
    b = SP["mid"] * (1 - ss((f - 204) / 48)) if f < 300 else g * ss((f - F_GRIP[0]) / (F_GRIP[1] - F_GRIP[0]))
    return g, min(b, g) if f >= 300 else b


def integrate():
    A, B = [0.0] * (NF + 2), [0.0] * (NF + 2)
    for f in range(2, NF + 2):
        g, b = rates(f - 0.5); A[f], B[f] = A[f - 1] + g, B[f - 1] + b
    return A, B


A, B = integrate()
_tb, _ta = round((B[NF] - B[1]) / 360) * 360, round((A[NF] - A[1]) / 360) * 360
for _ in range(400):                              # 藍色、金色都湊成整圈，才接得回第 1 格
    SP["mid"] *= 1 + 0.4 * (_tb - (B[NF] - B[1])) / 1500; SP["idle"] *= 1 + 0.4 * (_ta - (A[NF] - A[1])) / 1000; A, B = integrate()
B0 = B[256]; B = [x - B0 + P.get("stop_deg", 20) for x in B]
PER = math.radians(B[NF] - B[1]) * R_TYRE         # 一輪開過的距離＝街景的週期
S_STOP = math.radians(B[270]) * R_TYRE
STATS.update({"deg_per_frame": {k: round(v, 2) for k, v in SP.items()}, "blue_turns": (B[NF] - B[1]) / 360, "gold_turns": (A[NF] - A[1]) / 360, "period_cm": round(PER, 1),
              "stopped": rates(275)[1], "synced": [round(v, 2) for v in rates(380)]})


def at(T, fl):
    f0 = int(math.floor(fl)); fr = fl - f0
    f0 = max(1, min(NF, f0))
    return T[f0] + (T[f0 + 1] - T[f0]) * fr


# ---------------- 街景（整個往車尾移動；每 PER 重複一次） ----------------
GROUND = empty("ground", (0, 0, GZ))


def cylmap(m, scale_nodes, per=None):
    """沿 Y 無縫重複的座標：(x, R·cos, R·sin)，R = PER/2π。"""
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); s = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], s.inputs[0])
    R_ = PER / (2 * math.pi)
    d = N.new("ShaderNodeMath"); d.operation = "DIVIDE"; d.inputs[1].default_value = R_; L.new(s.outputs["Y"], d.inputs[0])
    c = N.new("ShaderNodeCombineXYZ"); L.new(s.outputs["X"], c.inputs[0])
    for i, op in ((1, "COSINE"), (2, "SINE")):
        q = N.new("ShaderNodeMath"); q.operation = op; L.new(d.outputs[0], q.inputs[0])
        k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = R_; L.new(q.outputs[0], k.inputs[0]); L.new(k.outputs[0], c.inputs[i])
    for n in scale_nodes:
        L.new(c.outputs[0], n.inputs["Vector"])


def rough_ground(name, c0, c1, s1, s2, rough=0.8, bump=0.12):
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = s1; n1.inputs["Detail"].default_value = 4
    n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = s2; n2.inputs["Detail"].default_value = 4
    cylmap(m, (n1, n2))
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.34, (*c0, 1); e[1].position, e[1].color = 0.68, (*c1, 1)
    mx = N.new("ShaderNodeMix"); mx.data_type = "FLOAT"; mx.inputs["Factor"].default_value = 0.5
    L.new(n1.outputs["Fac"], mx.inputs["A"]); L.new(n2.outputs["Fac"], mx.inputs["B"])
    L.new(mx.outputs["Result"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.3
    L.new(n1.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


ROAD = rough_ground("asphalt", (0.030, 0.032, 0.036), (0.085, 0.088, 0.095), 1.1, 0.014, 0.72)
WALK = rough_ground("sidewalk", (0.20, 0.19, 0.18), (0.34, 0.32, 0.30), 0.8, 0.02, 0.85)
YEL = plastic("yellow_line", (0.80, 0.48, 0.03), 0.6)
Y0, Y1 = -4 * PER, 5 * PER
plain("road", lambda bm: box(bm, (-1400, Y0, -6), (205, Y1, 0)), (ROAD,), GROUND, coll=C_ENV)
plain("walk", lambda bm: box(bm, (215, Y0, -6), (700, Y1, 14)), (WALK,), GROUND, coll=C_ENV)
plain("kerb", lambda bm: box(bm, (203, Y0, -6), (216, Y1, 14.6)), (plastic("kerb", (0.45, 0.44, 0.42), 0.7),), GROUND, coll=C_ENV)
plain("centre", lambda bm: [box(bm, (x - 5, Y0, -1), (x + 5, Y1, 0.7)) for x in (-190, -170)], (YEL,), GROUND, coll=C_ENV)
KS = range(-2, 4)
SIG_Y = S_STOP + P.get("sig_y", 345)              # 停下來時，號誌剛好在鏡頭後面


def rep(name, fill, mats, y, **kw):
    """同一個東西每 PER 放一個。"""
    o = plain(name, fill, mats, GROUND, coll=C_ENV, **kw)
    out = [o]; o.location.y = y
    for k in KS:
        if k:
            c = bpy.data.objects.new(f"{name}_{k}", o.data); C_ENV.objects.link(c); c.parent = GROUND; c.location = o.location; c.location.y = y + k * PER; out.append(c)
    return out


rep("dash", lambda bm: [box(bm, (170, i * PER / 6 - 70, -1), (180, i * PER / 6 + 70, 0.7)) for i in range(6)], (WHITE,), SIG_Y + 420)
rep("stopline", lambda bm: box(bm, (-155, 0, -1), (165, 34, 0.75)), (WHITE,), SIG_Y + 75)
rep("zebra", lambda bm: [box(bm, (x, 60, -1), (x + 38, 260, 0.75)) for x in range(-150, 170, 76)], (WHITE,), SIG_Y + 75)
rep("slabs", lambda bm: [box(bm, (217, i * PER / 14 - 1.2, 13), (699, i * PER / 14 + 1.2, 14.25)) for i in range(14)], (plastic("joint", (0.10, 0.10, 0.10), 0.9),), SIG_Y)
rep("manhole", lambda bm: cylZ(bm, -1, 0.8, 30, (95, 0), 40), (IRON,), SIG_Y - 60)
# 號誌（柱上低位燈箱）
SIGL = {}


def lamp_mat(name, col):
    m = new_mat("sig_" + name); nt, N, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (*[c * 0.12 for c in col], 1); b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = 0.3
    SIGL[name] = b.inputs["Emission Strength"]; return m


SX = 236
rep("sig_pole", lambda bm: (cylZ(bm, 13, 330, 5.5, (SX, 0), 24), cylZ(bm, 13, 26, 10, (SX, 0), 24)), (FRAME,), SIG_Y)
rep("sig_box", lambda bm: (rbox(bm, SX - 16, 0, 9, 12, 4, 60, 128, "Z"), rbox(bm, SX - 13, 0, 1.5, 18, 1.0, 54, 134, "Z")), (plastic("sigbox", (0.025, 0.028, 0.03), 0.5),), SIG_Y)
for nm, col, z in (("red", (1.0, 0.035, 0.015), 116), ("amber", (1.0, 0.42, 0.02), 94), ("green", (0.03, 1.0, 0.32), 72)):
    rep("sig_" + nm, lambda bm, z=z: lathe(bm, [(0, -28.6), (5, -27.6), (9.5, -24.6), (0, -24.5)], 32, "X", (SX, 0, z)), (lamp_mat(nm, col),), SIG_Y, smooth_angle=1.0)
# 街燈、樹、建築
rep("lamp_post", lambda bm: (cylZ(bm, 13, 520, 6, (250, 0), 20), tube(bm, [(250, 0, 515), (200, 0, 545), (130, 0, 548)], 4, 12), rbox(bm, 118, 0, 26, 9, 4, 540, 550, "Z")), (FRAME,), SIG_Y + PER * 0.42)
rep("lamp_head", lambda bm: rbox(bm, 118, 0, 22, 6.5, 3, 536.5, 540.2, "Z"), (glow("lamp_glow", (1.0, 0.72, 0.40), 6.0),), SIG_Y + PER * 0.42)
TR_L = [plastic(f"leaf{v}", c, 0.9) for v, c in enumerate(((0.09, 0.15, 0.03), (0.20, 0.13, 0.02)))]


def crown(bm, v):
    rg = random.Random(40 + v)
    for _k in range(420):
        a, z = rg.uniform(0, 2 * math.pi), rg.uniform(0.05, 1.0)
        rr = 105 * math.sin(math.pi * min(1, z * 0.84 + 0.1)) * rg.uniform(0.4, 1)
        vs = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rg.uniform(6, 14))["verts"]
        for q in vs:
            q.co *= rg.uniform(0.75, 1.2)
        bmesh.ops.translate(bm, vec=(300 + rr * math.cos(a), rr * math.sin(a), 230 + z * 260), verts=vs)


for v, t in ((0, 0.20), (1, 0.62), (0, 0.84)):
    n_ = f"tree{t}"
    rep(n_, lambda bm, v=v: crown(bm, v), (TR_L[v],), SIG_Y + PER * t, smooth_angle=3.1)
    rep(n_ + "t", lambda bm: (lathe(bm, [(0, 13), (9, 13), (6, 120), (4.5, 300), (0, 300)], 14, "Z", (300, 0, 0)), box(bm, (268, -32, 13.5), (332, 32, 15.2))), (plastic("bark" + n_, (0.07, 0.045, 0.03), 0.9),), SIG_Y + PER * t)
WARM = [glow(f"win{i}", c, k) for i, (c, k) in enumerate((((1.0, 0.50, 0.16), 0.42), ((1.0, 0.60, 0.26), 0.25), ((0.95, 0.42, 0.12), 0.5)))]
for m_ in WARM:
    q_ = nodes_of(m_)[3]; q_.inputs["Base Color"].default_value = (0.10, 0.07, 0.05, 1); q_.inputs["Roughness"].default_value = 0.15
GLASS = plastic("glass_dark", (0.04, 0.06, 0.09), 0.12)
FAC = [plastic(f"fac{i}", c, 0.8) for i, c in enumerate(((0.36, 0.13, 0.08), (0.44, 0.36, 0.27), (0.16, 0.22, 0.28), (0.40, 0.24, 0.13)))]
TRIM = plastic("trim", (0.55, 0.50, 0.43), 0.7)
AWN = [plastic(f"awn{i}", c, 0.7) for i, c in enumerate(((0.05, 0.25, 0.22), (0.55, 0.05, 0.04), (0.08, 0.12, 0.30), (0.60, 0.33, 0.04)))]
NB = 4
WB = PER / NB
for i in range(NB):
    yb = SIG_Y + WB * (i + 0.12); X = 560
    hgt = (1250, 980, 1400, 1100)[i]
    rep(f"bld{i}", lambda bm: box(bm, (X, 4, 5), (X + 500, WB - 4, hgt)), (FAC[i],), yb)
    rep(f"shop{i}", lambda bm: [box(bm, (X - 6, WB * a, 60), (X + 2, WB * b, 250)) for a, b in ((0.08, 0.38), (0.62, 0.92))], (WARM[i % 3],), yb)
    rep(f"shopf{i}", lambda bm: ([box(bm, (X - 12, WB * a - 6, 50), (X + 1, WB * a + 4, 262)) for a in (0.07, 0.23, 0.39, 0.61, 0.77, 0.93)], box(bm, (X - 14, 10, 262), (X + 1, WB - 10, 300)),
                                 box(bm, (X - 12, 10, 14), (X + 1, WB - 10, 52)), box(bm, (X - 22, 6, hgt - 10), (X + 1, WB - 6, hgt + 24))), (TRIM,), yb)
    rep(f"door{i}", lambda bm: box(bm, (X - 5, WB * 0.43, 14), (X + 2, WB * 0.57, 240)), (GLASS,), yb)
    rep(f"awn{i}", lambda bm: [prism(bm, [(X - 2, 300), (X - 95, 235), (X - 95, 215), (X - 2, 285)], WB * a, WB * b, "Y") for a, b in ((0.06, 0.40), (0.60, 0.94))], (AWN[i],), yb)
    rg = random.Random(5 + i); lit, dk = [], []
    for fl_ in range(4 if hgt > 1150 else 3):
        for c_ in range(5):
            (lit if rg.random() < 0.42 else dk).append((WB * (0.09 + 0.17 * c_), 350 + fl_ * 225))
    for nm, lst, mm in (("lit", lit, WARM[(i + 1) % 3]), ("dk", dk, GLASS)):
        rep(f"win_{nm}{i}", lambda bm: [box(bm, (X - 5, y, z), (X + 2, y + WB * 0.10, z + 140)) for y, z in lst], (mm,), yb)
    rep(f"wtrim{i}", lambda bm: [box(bm, (X - 16, y - 7, z - 12), (X + 1, y + WB * 0.10 + 7, z - 1)) for y, z in lit + dk], (TRIM,), yb)

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn = world.node_tree
bg = next(n for n in wn.nodes if n.type == "BACKGROUND")
tcw = wn.nodes.new("ShaderNodeTexCoord"); sep = wn.nodes.new("ShaderNodeSeparateXYZ")
wn.links.new(tcw.outputs["Generated"], sep.inputs[0])
mrw = wn.nodes.new("ShaderNodeMapRange"); mrw.inputs["From Min"].default_value = -1.0
crw = wn.nodes.new("ShaderNodeValToRGB"); e = crw.color_ramp.elements
e[0].position, e[0].color = 0.48, (0.07, 0.07, 0.09, 1)
e[1].position, e[1].color = 0.95, (0.20, 0.26, 0.42, 1)
for p_, c_ in ((0.505, (0.95, 0.62, 0.40, 1)), (0.62, (0.52, 0.50, 0.58, 1))):
    x_ = crw.color_ramp.elements.new(p_); x_.color = c_
wn.links.new(sep.outputs["Z"], mrw.inputs["Value"]); wn.links.new(mrw.outputs["Result"], crw.inputs["Fac"]); wn.links.new(crw.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world_k", 0.7)


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    stat("lights")
    return ob



sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 4.2); sun.angle = math.radians(3); sun.color = (1.0, 0.70, 0.44)
for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 3.0)):
    try:
        setattr(sun, k_, v_)
    except Exception as ex:
        print("sun", k_, ex)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
so.rotation_euler = (Vector((0, 0, 0)) - Vector(P.get("sun_from", (-70, -58, 52)))).to_track_quat("-Z", "Y").to_euler()
DLIGHTS = [area("key_soft", (-85, 165, 95), (0, 205, 0), 60, 1.0, (1.0, 0.93, 0.84)), area("rim", (70, 235, 75), (0, 205, 5), 40, 1.0, (0.62, 0.78, 1.0)), area("front", (-95, 235, 12), (0, 205, 2), 40, 1.0, (1.0, 0.86, 0.70))]
DL_W = [P.get("key_w", 5.5e4), P.get("rim_w", 9e4), P.get("front_w", 5e4)]
SIGR = area("sig_glow", (110, 262, 120), (0, 210, 5), 40, 1.0, (1.0, 0.04, 0.02))

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 20000
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
EXT = ((-338, -240, 92), (-2, 126, 26), 32.5)
SHOTS = [(1, *EXT), (18, (-326, -220, 91), (-2, 130, 26), 33), (80, (-116, 146, 62), (-2, 204, 4), 41), (122, (-92, 154, 46), (0, 207, 1), 44),
         (146, (-92, 164, 45), (0, 208, 1), 46), (176, (-114, 192, 50), (-4, 204, 13), 44), (212, (-108, 195, 46), (-3, 206, 11), 46), (234, (-84, 201, 32), (0, 211, 4), 60),
         (250, (-84, 201, 30), (0, 211, 4), 61), (272, (-106, 158, 24), (0, 208, 12), 44), (298, (-104, 160, 24), (0, 208, 12), 44), (324, (-86, 196, 36), (0, 209, 2), 50), (364, (-86, 192, 40), (0, 208, 1), 50),
         (396, (-138, 134, 70), (-2, 192, 8), 39), (446, (-326, -220, 91), (-2, 130, 26), 33), (NF, *EXT)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    CURVES.append((ys, pchip_slopes(_SX, ys)))


def two_bone(h, a, l1, l2, up):
    d = a - h; D_ = min(d.length, l1 + l2 - 0.05); n = d.normalized()
    x = (l1 * l1 - l2 * l2 + D_ * D_) / (2 * D_); hh = math.sqrt(max(0.0, l1 * l1 - x * x))
    u = (up - n * up.dot(n)).normalized()
    return h + n * x + u * hh


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    ga, ba, p = math.radians(at(A, f)), math.radians(at(B, f)), pedal(f)
    lift = LIFT * p
    GRP.rotation_euler = (0, ga, 0); BGRP.rotation_euler = (0, ba, 0)
    PLATE.location = (0, -lift, 0); DISC.location = (0, -lift / 2, 0)
    SPR.data.shape_keys.key_blocks["pressed"].value = p
    CNT.rotation_euler = (0, -ba * 26 / 24 + math.radians(7.5), 0)
    tr = TRAVEL * p
    BRG.location = (0, tr, 0)
    th = math.atan(tr / -F_PZ)
    FORK.rotation_euler = (-th, 0, 0)
    ROD.location = (0, math.tan(th) * (F_TOP - 2.0 - F_PZ), 0)
    pa = PED_A0 + (PED_A1 - PED_A0) * p
    PED.rotation_euler = (pa, 0, 0)               # 繞 +X 轉正角：下端往 +Y
    MROD.location = (0, (PPZ - MC[2]) * (math.sin(pa) - math.sin(PED_A0)), 0)
    pad = Vector((PX, PPY + PL * math.sin(pa) - 2.4 * math.cos(pa), PPZ - PL * math.cos(pa) - 2.4 * math.sin(pa)))
    fa = math.radians(52 - 14 * p)                # 鞋底貼踏板：前掌在踏板上
    fwd, upv = Vector((0, math.cos(fa), math.sin(fa))), Vector((0, -math.sin(fa), math.cos(fa)))
    ank = pad - fwd * 12.5 + upv * 9.6
    SHOE_L.location = ank; SHOE_L.rotation_euler = (fa, 0, 0)
    kn = two_bone(HIP, ank, TH, SH, Vector((-0.12, 0, 1)))
    THIGH.location = HIP; THIGH.rotation_quaternion = (kn - HIP).to_track_quat("Z", "Y")
    SHIN.location = kn; SHIN.rotation_quaternion = (ank - kn).to_track_quat("Z", "Y")
    for s in (-1, 1):
        RW[s].rotation_euler = (-ba, 0, 0); FWH[s].rotation_euler = (-ba, 0, 0)
    PUL.rotation_euler = (0, ga, 0); PUL2.rotation_euler = (0, ga * 2, 0)
    GROUND.location = (0, -math.radians(at(B, f)) * R_TYRE, GZ)
    # 剖切：先開殼、再切金色、最後切藍盤；結尾一起合起來
    shut = 1 - ramp(f, *F_SHUT)
    for g, (a_, b_) in (("A", F_OPEN_A), ("B", F_OPEN_B), ("D", F_OPEN_D)):
        v = -26.0 + 26.0 * ramp(f, a_, b_) * shut
        if g == "A":
            v = 0.0                       # 展示車：殼一直是切開的，第 1 格就看得到金色在轉
        if g == "D":
            v = -26.0 + (v + 26.0) * (1 - ramp(f, 250, 266) * (1 - ramp(f, 303, 312)))
        for n in CLIP[g]:
            n.outputs[0].default_value = v if v > -25.9 else -80.0
    g_, b_ = rates(f)
    slip = max(0.0, 1 - b_ / g_) * ramp(f, F_GRIP[0] - 3, F_GRIP[0] + 10) if 300 < f < F_GRIP[1] + 40 else 0.0
    heat = max(slip, 0) * ramp(f, F_GRIP[0], F_GRIP[0] + 12) + 0.35 * ramp(f, F_GRIP[0] + 14, F_GRIP[1]) * (1 - ramp(f, F_GRIP[1] - 6, F_GRIP[1] + 22))
    HOT[0].outputs[0].default_value = P.get("hot_k", 5.0) * heat
    HEAT[0].outputs[0].default_value = min(1.0, heat * 5)
    for o in HOTO:
        o.hide_render = heat < 0.004
    HOTL.data.energy = P.get("hot_w", 9e3) * heat
    red = ramp(f, 128, 134) * (1 - ramp(f, 298, 302))
    amber = ramp(f, 96, 102) * (1 - ramp(f, 128, 134))
    grn = 1 - ramp(f, 96, 102) + ramp(f, 298, 302)
    for nm, v, k in (("red", red, 14), ("amber", amber, 9), ("green", grn, 7)):
        SIGL[nm].default_value = k * v
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    cam.data.lens = v[6]
    d = la - tt
    hk = P.get("shake", 0.0014) * d.length * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20)
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    cam.location = la; tgt.location = tt
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = max(1.0, d.length * 0.05)
    close = 1 - ss((d.length - 140) / 160)
    cam.data.dof.aperture_fstop = P.get("fstop", 0.09) + 0.03 * (1 - close)
    for o, w in zip(DLIGHTS, DL_W):
        o.data.energy = w * close * (1 - 0.55 * min(1.0, heat * 1.5))
    SIGR.data.energy = P.get("sig_w", 6e4) * red * ramp(f, 210, 246) * close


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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.5), ("Strength", 0.45), ("Size", 0.6)):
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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "clutch.blend"))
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
