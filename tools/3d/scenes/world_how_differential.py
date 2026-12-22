"""汽車差速器剖面原理片（2026-12-22，頻道 B「How It Works 3D」，20 秒循環格式）。
真實情境：一台裸底盤在試車場全鎖死繞圈（後軸迴轉半徑 3.6 m、輪距 1.5 m → 外側輪比內側多跑 435/285 = 1.53 倍）。
剖開後軸殼（切面亮橘），一次一件事：
  1 小齒輪 11 齒帶動盤齒輪 41 齒（3.73:1）→ 籠子跟著轉
  2 直走：行星小齒輪不自轉，兩根半軸同速（軸上的白漆線對齊）
  3 轉彎：小齒輪邊公轉邊自轉，一邊加快、一邊等量變慢（ωL + ωR = 2ω籠）
  4 卡住一輪：另一輪剛好 2 倍
齒形：直齒／螺旋傘齒輪用 Tredgold 背錐近似的漸開線，節錐共頂點；行星 10 齒、半軸 16 齒。所有轉角都由 ω籠 與 α（半軸相對籠子的轉角）算出。
單位 1 = 1 cm；原點在差速器中心，X = 車軸（右為正）、Y = 車頭方向、Z = 上。
用法：Blender -b --factory-startup -noaudio -P world_how_differential.py -- params.json outdir
"""
import bpy, bmesh, math, json, sys, os, time, random
from mathutils import Vector, Matrix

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


def wood(name, col_a, col_b):
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.03, 0.4, 0.4)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 9
    nz.inputs["Roughness"].default_value = 0.65
    L.new(mp.outputs["Vector"], nz.inputs["Vector"])
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"
    wv.inputs["Scale"].default_value = 2.0; wv.inputs["Distortion"].default_value = 3.0; wv.inputs["Detail"].default_value = 3
    L.new(nz.outputs["Color"], wv.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.2, (*col_a, 1)
    e[1].position, e[1].color = 0.85, (*col_b, 1)
    L.new(wv.outputs["Fac"], cr.inputs["Fac"])
    stain = N.new("ShaderNodeTexNoise"); stain.inputs["Scale"].default_value = 0.08; stain.inputs["Detail"].default_value = 6
    L.new(tc.outputs["Object"], stain.inputs["Vector"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 0.25
    L.new(cr.outputs["Color"], mx.inputs["A"]); L.new(stain.outputs["Color"], mx.inputs["B"])
    L.new(mx.outputs["Result"], b.inputs["Base Color"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.35; mr.inputs["To Max"].default_value = 0.75
    L.new(stain.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    pore = N.new("ShaderNodeTexNoise"); pore.inputs["Scale"].default_value = 2.0
    L.new(mp.outputs["Vector"], pore.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.15
    L.new(pore.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def glow(name, col, k=0.0):
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Emission Color"].default_value = (*col, 1)
    b.inputs["Emission Strength"].default_value = k
    b.inputs["Roughness"].default_value = 0.3
    return m


C_MAIN = bpy.data.collections.new("diff"); sc.collection.children.link(C_MAIN)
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



# ---------------- 材質（這支用的） ----------------
STEEL = metal("steel", (0.62, 0.63, 0.66), rough=(0.2, 0.32), brush=2, scratch=0.0, grime=0.06)
RING_STEEL = metal("ring_steel", (0.50, 0.51, 0.54), rough=(0.24, 0.36), brush=2, scratch=0.0, grime=0.08)
DARK = metal("dark_steel", (0.20, 0.21, 0.23), rough=(0.34, 0.48), brush=2, scratch=0.0, grime=0.1)
CAGE_M = metal("cage", (0.33, 0.36, 0.42), rough=(0.32, 0.45), brush=1.0, scratch=0.0, grime=0.1)
GOLD = metal("spider_gold", (0.95, 0.60, 0.12), rough=(0.2, 0.32), brush=1.0, scratch=0.0, grime=0.04)
BLUE = plastic("side_blue", (0.015, 0.16, 0.75), 0.32, 0.4)
RED = plastic("side_red", (0.72, 0.03, 0.03), 0.32, 0.4)
WHITE = plastic("paint_white", (0.88, 0.88, 0.85), 0.5)
HOUSE = plastic("housing_paint", (0.075, 0.085, 0.10), 0.42, 0.25)
CUT = cutface("cut_orange", (0.56, 0.085, 0.0))
_n = CUT.node_tree.nodes; _pb = nodes_of(CUT)[3]
_pb.inputs["Metallic"].default_value = 0.0; _pb.inputs["Specular IOR Level"].default_value = 0.2
_pb.inputs["Emission Color"].default_value = (1.0, 0.14, 0.0, 1); _pb.inputs["Emission Strength"].default_value = 0.03
for n_ in _n:
    if n_.type == "TEX_WAVE":
        n_.wave_type = "BANDS"; n_.inputs["Scale"].default_value = 0.6; n_.inputs["Distortion"].default_value = 0.6
    if n_.type == "BUMP":
        n_.inputs["Strength"].default_value = 0.07
    if n_.type == "MAPPING":
        n_.inputs["Rotation"].default_value = (0, 0, math.radians(35))
HOUSE = metal("housing_iron", (0.17, 0.18, 0.20), rough=(0.42, 0.6), brush=1.0, scratch=0.0, metallic=0.55, grime=0.15)
RUBBER = plastic("rubber", (0.022, 0.022, 0.024), 0.75)
ALLOY = metal("alloy", (0.72, 0.73, 0.76), rough=(0.24, 0.36), brush=1.0, scratch=0.0, grime=0.04)
FRAME = plastic("frame_paint", (0.16, 0.17, 0.19), 0.38, 0.3)
ENGINE = metal("engine_alu", (0.45, 0.46, 0.48), rough=(0.4, 0.55), brush=1.0, scratch=0.0)
CONE_M = plastic("cone_orange", (0.95, 0.20, 0.02), 0.5)
MARK_B = plastic("road_blue", (0.02, 0.22, 0.85), 0.6)
MARK_R = plastic("road_red", (0.80, 0.045, 0.03), 0.6)
LEAF = plastic("leaf", (0.05, 0.13, 0.035), 0.9)

# ---------------- 尺寸與齒輪 ----------------
R_TURN, HALF = 360.0, 75.0             # 後軸中心迴轉半徑、半輪距
KT = HALF / R_TURN                     # 全鎖死轉彎時 α 速率 ÷ 籠子速率
R_TYRE = 32.0
GZ = -R_TYRE
N_S, N_P, N_R, N_D = 16, 10, 41, 11    # 半軸齒、行星齒、盤齒、小齒輪
RS, RR = 4.0, 10.5
DS, DR = math.atan2(N_S, N_P), math.atan2(N_R, N_D)
A_S, A_R = RS / math.sin(DS), RR / math.sin(DR)


def gear_solid(bm, N, delta, A, face, front, back, add=0.9, ded=1.12, thick=0.95, spiral=0.0, nr=1, rot=0.0):
    """傘齒輪（頂點在原點、軸 +Z、φ=rot 是齒頂中心）。front/back：[(r, z)…] 從齒的小端／大端接到軸心或軸孔的車削外形。
    spiral：節面上的側移（cm／cm 節錐距）；咬合的兩輪同一個 spiral、不同方向（sign 由呼叫端給）。"""
    m = 2 * A * math.sin(delta) / N
    Rv, Nv, al = A * math.tan(delta), N / math.cos(delta), math.radians(20)
    Rb = Rv * math.cos(al)
    inv = lambda a: math.tan(a) - a

    def half(h):
        R = max(Rv + h, Rb)
        return (math.pi / (2 * Nv) * thick + inv(al) - inv(math.acos(min(1, Rb / R)))) / math.cos(delta)
    hs = [-ded * m, -0.5 * ded * m, 0.0, 0.5 * add * m, add * m]
    prof = [(-half(h), h) for h in hs] + [(0.0, add * m)] + [(half(h), h) for h in reversed(hs)] + [(math.pi / N, -ded * m)]
    K = len(prof)
    rings = []
    for j in range(nr + 1):
        rho = A - face + face * j / nr
        k = rho / A
        sh = rot + spiral * (rho - A + face / 2) / (rho * math.sin(delta))
        ring = []
        for i in range(N):
            for ph, h in prof:
                a = 2 * math.pi * i / N + ph + sh
                r = rho * math.sin(delta) + h * k * math.cos(delta)
                z = rho * math.cos(delta) - h * k * math.sin(delta)
                ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
        rings.append(ring)
    M = N * K

    def bridge(a, b):
        for i in range(M):
            bm.faces.new((a[i], a[(i + 1) % M], b[(i + 1) % M], b[i]))

    def circ(r, z, like):
        out = []
        for v in like:
            a = math.atan2(v.co.y, v.co.x)
            out.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
        return out
    for a, b in zip(rings, rings[1:]):
        bridge(a, b)
    ends = []
    for start, path in ((rings[0], front), (rings[-1], back)):
        cur = start
        for r, z in path:
            if r <= 1e-6:
                c = bm.verts.new((0, 0, z))
                for i in range(M):
                    bm.faces.new((cur[i], cur[(i + 1) % M], c))
                cur = None
                break
            nx = circ(r, z, cur); bridge(cur, nx); cur = nx
        ends.append(cur)
    if ends[0] and ends[1]:
        bridge(ends[0], ends[1])


def frame_mat(zdir, xdir):
    z, x = Vector(zdir).normalized(), Vector(xdir).normalized()
    y = z.cross(x)
    return Matrix((x, y, z)).transposed()


def place(ob, zdir, xdir):
    ob.data.transform(frame_mat(zdir, xdir).to_4x4())
    ob.data.update()


# ---------------- 轉動的群組（都繞 X 軸） ----------------
CAGE = empty("cage")
SIDE = {-1: empty("side_L"), 1: empty("side_R")}      # -1 左＝內側（藍）、+1 右＝外側（紅）
ROLL = empty("rollers")
SCOL = {-1: BLUE, 1: RED}

# 盤齒輪（齒朝 -X）＋籠子
ring = plain("ring_gear", lambda bm: gear_solid(bm, N_R, DR, A_R, 2.9, [(6.9, 2.7)], [(10.9, 3.4), (10.7, 4.3), (6.9, 4.3)],
                                               spiral=0.55, nr=8), (RING_STEEL,), CAGE, 0.5)
place(ring, (1, 0, 0), (0, 1, 0))


def cage_fill(bm):
    lathe(bm, [(1.75, 4.36), (10.2, 4.36), (10.2, 5.2), (4.6, 5.3), (3.2, 5.6), (3.2, 9.0), (1.75, 9.0), (1.75, 4.36 + 1e-3)][:-1], 64, "X")
    lathe(bm, [(1.75, -8.4), (3.2, -8.4), (3.2, -5.6), (5.2, -5.2), (6.3, -4.8), (6.3, -3.9), (1.75, -3.9)], 64, "X")


def ring_lathe(bm, prof, seg=64):
    """封閉環（X 軸）：prof 是 (r, x) 的封閉多邊形，全部 r>0。"""
    rows = [[bm.verts.new((x, r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg))) for k in range(seg)] for r, x in prof]
    n = len(rows)
    for i in range(n):
        a, b = rows[i], rows[(i + 1) % n]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))


plain("cage_R", lambda bm: ring_lathe(bm, [(1.75, 4.36), (10.2, 4.36), (10.2, 5.2), (4.6, 5.3), (3.2, 5.6), (3.2, 9.0), (1.75, 9.0)]), (CAGE_M,), CAGE)
plain("cage_L", lambda bm: ring_lathe(bm, [(1.75, -8.4), (3.2, -8.4), (3.2, -5.6), (5.2, -5.25), (6.35, -4.9), (6.35, -3.9), (1.75, -3.9)]), (CAGE_M,), CAGE)
for s in (1, -1):         # 兩支臂（固定十字銷），開口讓齒輪露出來
    plain(f"arm{s}", lambda bm, s=s: rbox(bm, 0.2, s * 5.75, 4.3, 0.5, 0.25, -0.72, 0.72, "Y"), (CAGE_M,), CAGE)
    plain(f"boss{s}", lambda bm, s=s: cylZ(bm, min(s * 6.35, s * 6.62), max(s * 6.35, s * 6.62), 0.72), (CAGE_M,), CAGE)
plain("cross_pin", lambda bm: cylZ(bm, -6.8, 6.8, 0.62), (STEEL,), CAGE)
for i in range(10):       # 盤齒輪螺栓
    a = 2 * math.pi * (i + 0.5) / 10
    plain(f"bolt{i}", lambda bm, a=a: cylX(bm, 5.18, 5.95, 0.62, (8.6 * math.cos(a), 8.6 * math.sin(a)), 6), (DARK,), CAGE)

# 行星小齒輪（跟籠子公轉，自己繞十字銷自轉）
SPIDER = {}
for s in (1, -1):
    piv = empty(f"spider{s}", parent=CAGE)
    g = plain(f"spider_g{s}", lambda bm: gear_solid(bm, N_P, math.pi / 2 - DS, A_S, 1.6, [(0.82, 2.5)], [(1.75, 4.75), (0.82, 4.75)],
                                                   rot=math.pi / N_P), (GOLD,), piv, 0.5)
    place(g, (0, 0, s), (1, 0, 0))
    mk = plain(f"spider_mk{s}", lambda bm, s=s: box(bm, (-0.22, 0.95, min(s * 4.6, s * 4.86)), (0.22, 1.7, max(s * 4.6, s * 4.86))), (WHITE,), piv)
    def tooth_paint(bm, s=s):   # 一顆齒塗白：看得出有沒有自轉（貼著齒頂外 0.05）
        dl = math.pi / 2 - DS; m_ = 2 * A_S * math.sin(dl) / N_P; vs = []
        for rho, w in ((A_S - 1.62, 0.24), (A_S + 0.03, 0.42)):
            k = rho / A_S; h = 0.9 * m_ * k + 0.05
            for q in (-w, w):
                for dh in (-0.35, 0.07):
                    r_ = rho * math.sin(dl) + (h + dh) * math.cos(dl); z_ = rho * math.cos(dl) - (h + dh) * math.sin(dl)
                    vs.append(bm.verts.new((r_ * math.cos(math.pi / N_P) - q * math.sin(math.pi / N_P), r_ * math.sin(math.pi / N_P) + q * math.cos(math.pi / N_P), z_)))
        bmesh.ops.convex_hull(bm, input=vs)
    tp = plain(f"spider_tp{s}", tooth_paint, (WHITE,), piv)
    place(tp, (0, 0, s), (1, 0, 0))
    SPIDER[s] = piv

# 半軸齒輪＋半軸＋白漆線
for s in (-1, 1):
    g = plain(f"side_g{s}", lambda bm: gear_solid(bm, N_S, DS, A_S, 1.6, [(1.0, 1.55), (0.0, 1.55)], [(3.0, 3.55), (1.6, 3.7), (1.6, 3.8), (0.0, 3.8)]),
              (SCOL[s],), SIDE[s], 0.5)
    place(g, (s, 0, 0), (0, 0, 1))
    plain(f"shaft{s}", lambda bm, s=s: lathe(bm, [(0, 3.7), (1.55, 3.7), (1.55, 9.4), (1.75, 9.8), (1.75, 60), (5.5, 60.5), (5.5, 62), (0, 62)] if s > 0 else
                                             [(0, -62), (5.5, -62), (5.5, -60.5), (1.75, -60), (1.75, -9.8), (1.55, -9.4), (1.55, -3.7), (0, -3.7)], 40, "X"),
          (SCOL[s],), SIDE[s])
    for q in (0, 1):      # 漆線兩條（相隔 180°）
        z0 = 1.6
        plain(f"stripe{s}{q}", lambda bm, s=s, q=q: box(bm, (min(s * 9.9, s * 58), -0.6, min((1 - 2 * q) * z0, (1 - 2 * q) * 1.92)),
                                                      (max(s * 9.9, s * 58), 0.6, max((1 - 2 * q) * z0, (1 - 2 * q) * 1.92))), (WHITE,), SIDE[s])

# 圓錐滾子軸承
for s in (-1, 1):
    x0, x1 = (5.75, 8.35)
    for i in range(18):
        a = 2 * math.pi * i / 18
        plain(f"roller{s}{i}", lambda bm, a=a, s=s: cylX(bm, min(s * x0, s * x1), max(s * x0, s * x1), 0.56, (3.8 * math.cos(a), 3.8 * math.sin(a)), 16), (STEEL,), ROLL)

    for xa, xb in ((x0 - 0.42, x0 + 0.02), (x1 - 0.02, x1 + 0.42)):
        a_, b_ = sorted((s * xa, s * xb))
        plain(f"race{s}{xa}", lambda bm, a_=a_, b_=b_: ring_lathe(bm, [(3.22, a_), (4.42, a_), (4.42, b_), (3.22, b_)], 64), (DARK,), ROLL)

# 小齒輪（引擎來的動力）
PINION = empty("pinion")
pg = plain("pinion_g", lambda bm: gear_solid(bm, N_D, math.pi / 2 - DR, A_R, 2.9, [(0.0, 7.55)], [(2.2, 11.2), (1.6, 11.4), (1.6, 27.5), (0.0, 27.5)],
                                            spiral=-0.55, nr=8, rot=math.pi / N_D), (STEEL,), PINION, 0.5)
place(pg, (0, 1, 0), (1, 0, 0))


def cylY(bm, y0, y1, r, c=(0, 0), seg=40):
    return lathe(bm, [(0, y0), (r, y0), (r, y1), (0, y1)], seg, "Y", (c[0], 0, c[1]))


plain("pin_flange", lambda bm: cylY(bm, 27.6, 29.0, 4.6), (DARK,), PINION)
for i in range(4):
    a = math.pi / 4 + math.pi / 2 * i
    plain(f"pf_bolt{i}", lambda bm, a=a: cylY(bm, 26.9, 27.6, 0.55, (3.5 * math.cos(a), 3.5 * math.sin(a)), 6), (STEEL,), PINION)
plain("ujoint", lambda bm: (box(bm, (-3.4, 29.0, -1.1), (-2.2, 34, 1.1)), box(bm, (2.2, 29.0, -1.1), (3.4, 34, 1.1)),
                            cylX(bm, -3.7, 3.7, 0.8, (33, 0), 20), cylZ(bm, -3.4, 3.4, 0.8, (0, 33), 20),
                            box(bm, (-1.1, 32, -3.3), (1.1, 37, -2.2)), box(bm, (-1.1, 32, 2.2), (1.1, 37, 3.3))), (DARK,), PINION)
plain("yoke_seat", lambda bm: (lathe(bm, [(0, 36.2), (3.5, 36.2), (3.9, 38.4), (3.9, 41.5), (0, 41.5)], 40, "Y"), lathe(bm, [(0, 41.4), (4.05, 41.4), (4.05, 42.3), (0, 42.3)], 40, "Y")), (DARK,), PINION)
plain("drive_shaft", lambda bm: cylY(bm, 37, 168, 3.6), (FRAME,), PINION)
for q in (1, -1):
    plain(f"ds_stripe{q}", lambda bm, q=q: box(bm, (-0.7, 44, min(q * 3.5, q * 3.8)), (0.7, 165, max(q * 3.5, q * 3.8))), (WHITE,), PINION)
PROLL = empty("pin_rollers")
for y0 in (12.7, 20.1):
    for i in range(12):
        a = 2 * math.pi * i / 12
        plain(f"pr{y0}{i}", lambda bm, a=a, y0=y0: cylY(bm, y0, y0 + 2.0, 0.5, (2.15 * math.cos(a), 2.15 * math.sin(a)), 14), (STEEL,), PROLL)
    for ya in (y0 - 0.38, y0 + 1.98):
        rg = plain(f"prace{y0}{ya}", lambda bm, ya=ya: ring_lathe(bm, [(1.62, ya), (2.72, ya), (2.72, ya + 0.4), (1.62, ya + 0.4)], 48), (DARK,), PROLL)
        rg.data.transform(Matrix.Rotation(math.pi / 2, 4, "Z")); rg.data.update()

# ---------------- 後軸殼：剖成下半（留下、切面亮橘）與上半（掀走） ----------------
OUT_P = [(0, -61), (3.7, -61), (3.7, -13.5), (4.9, -11.5), (7.4, -9.6), (11.4, -7.8), (13.4, -5.2), (14.0, -1), (14.0, 3.2), (13.4, 7.2),
         (11.4, 9.6), (7.4, 11.2), (4.9, 12.6), (3.7, 14.4), (3.7, 61), (0, 61)]
IN_P = [(0, -70), (2.35, -70), (2.35, -8.7), (4.6, -8.7), (4.6, -5.9), (8.0, -5.7), (11.4, -4.6), (12.5, -2.2), (12.5, 3.6), (11.7, 5.9),
        (8.0, 6.5), (4.6, 6.6), (4.6, 9.3), (2.35, 9.3), (2.35, 70), (0, 70)]


def smooth_prof(pr, i0, i1, n=5):
    """外形中段改成平滑曲線（鑄件沒有稜線）。"""
    mid = [(v.x, v.y) for v in catmull([(r, x, 0) for r, x in pr[i0:i1]], n)]
    return pr[:i0] + mid + pr[i1:]


OUT_P = smooth_prof(OUT_P, 2, len(OUT_P) - 2)
IN_P = smooth_prof(IN_P, 4, 11)


def house_base(bm):
    lathe(bm, OUT_P, 96, "X")


def nose(bm):
    lathe(bm, [(0, 9), (7.6, 9), (7.2, 13), (5.6, 16.5), (5.2, 20), (5.0, 24.6), (0, 24.6)], 72, "Y")


def flange_ring(bm):      # 後蓋法蘭
    lathe(bm, [(0, -13.4), (11.0, -13.4), (11.0, -11.6), (0, -11.6)], 72, "Y")


def nose_in(bm):
    lathe(bm, [(0, 5), (3.75, 5), (3.75, 11.6), (2.9, 11.9), (2.9, 12.5), (2.95, 12.5), (2.95, 22.3), (2.0, 22.4), (2.0, 30), (0, 30)], 48, "Y")


def house_cav(bm):
    lathe(bm, IN_P, 96, "X")


def split_z(name, base, ops, bevel=0.06):
    ob = tmp_obj(name, base)
    cutters = []
    for op, fill in ops:
        co = tmp_obj(name + "_c", fill); co.hide_render = True; cutters.append(co); bool_mod(ob, op, co)
    me = bake(ob)
    for o in [ob] + cutters:
        bpy.data.objects.remove(o, do_unlink=True)
    res = {}
    for half in "AB":
        o2 = bpy.data.objects.new(name + half + "_t", me.copy()); sc.collection.objects.link(o2)
        hb = tmp_obj(name + "_h", lambda bm: box(bm, (-300, -300, -300), (300, 300, 0.0))); hb.hide_render = True
        bool_mod(o2, "INTERSECT" if half == "A" else "DIFFERENCE", hb)
        m2 = bake(o2)
        bpy.data.objects.remove(o2, do_unlink=True); bpy.data.objects.remove(hb, do_unlink=True)
        sg = 1 if half == "A" else -1
        mi = [1 if abs(p.center.z) < 1e-3 and p.normal.z * sg > 0.99 else 0 for p in m2.polygons]
        m2.materials.clear()
        o3 = bpy.data.objects.new(name + half, m2); C_MAIN.objects.link(o3)
        finish(o3, (HOUSE, CUT), 0.5)
        m2.polygons.foreach_set("material_index", mi)
        STATS[f"cutfaces_{name}{half}"] = sum(mi)
        res[half] = o3
    return res


HS = split_z("housing", house_base, [("UNION", nose), ("UNION", flange_ring), ("DIFFERENCE", house_cav), ("DIFFERENCE", nose_in)])
LID = empty("lid")
HS["B"].parent = LID
for i in range(12):       # 後蓋螺栓
    a = 2 * math.pi * (i + 0.5) / 12
    x, z = 10.2 * math.cos(a), 10.2 * math.sin(a)
    plain(f"cov_bolt{i}", lambda bm, x=x, z=z: cylY(bm, -14.0, -13.3, 0.62, (x, z), 6), (DARK,), LID if z > 0 else None)

# ---------------- 車輪 ----------------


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


make_wheel("wheel_L", SIDE[-1], -HALF, -1, BLUE)
make_wheel("wheel_R", SIDE[1], HALF, 1, RED)

# ---------------- 裸底盤 ----------------
C_CH = C_MAIN
for s in (-1, 1):
    pts = [(-62, 17), (-30, 19), (22, 19), (60, 12), (225, 12), (300, 12)]
    def rail(bm, s=s):
        for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
            n0 = set(bm.verts)
            v0 = [bm.verts.new(p) for p in ((s * 40, y0, z0 - 4.5), (s * 46, y0, z0 - 4.5), (s * 46, y0, z0 + 4.5), (s * 40, y0, z0 + 4.5))]
            v1 = [bm.verts.new(p) for p in ((s * 40, y1, z1 - 4.5), (s * 46, y1, z1 - 4.5), (s * 46, y1, z1 + 4.5), (s * 40, y1, z1 + 4.5))]
            for i in range(4):
                bm.faces.new((v0[i], v0[(i + 1) % 4], v1[(i + 1) % 4], v1[i]))
            if y0 == pts[0][0]:
                bm.faces.new(list(reversed(v0)))
            if y1 == pts[-1][0]:
                bm.faces.new(v1)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    plain(f"rail{s}", rail, (FRAME,), smooth_angle=0.3)
    for j in range(4):    # 葉片彈簧
        L_ = 52 - j * 11
        def leaf(bm, s=s, j=j, L_=L_):
            n = 14; up = []; dn = []
            for i in range(n + 1):
                y = -L_ + 2 * L_ * i / n
                z = 5.2 - j * 0.95 + 6.0 * (y / 52) ** 2
                up.append((y, z)); dn.append((y, z - 0.8))
            prism(bm, up + dn[::-1], s * 43 - 3, s * 43 + 3, "X")
        plain(f"leaf{s}{j}", leaf, (DARK,))
    plain(f"ubolt{s}", lambda bm, s=s: (box(bm, (s * 43 - 3.6, -4.6, 1), (s * 43 + 3.6, -3.4, 7.2)), box(bm, (s * 43 - 3.6, 3.4, 1), (s * 43 + 3.6, 4.6, 7.2)),
                                        box(bm, (s * 43 - 3.8, -5, -5), (s * 43 + 3.8, 5, -3.9))), (STEEL,))
    plain(f"shock{s}", lambda bm, s=s: tube(bm, [(s * 33, -7, -2), (s * 36, -22, 17)], 1.6), (GOLD,))
    plain(f"shock_mt{s}", lambda bm, s=s: (box(bm, (min(s * 34, s * 40.05), -25, 14.5), (max(s * 34, s * 40.05), -19, 19.5)), box(bm, (min(s * 31, s * 35), -9.5, -4.6), (max(s * 31, s * 35), -4.5, 0.5))), (DARK,))
    plain(f"backing{s}", lambda bm, s=s: ring_lathe(bm, [(3.9, s * 58.5), (13, s * 58.5), (13, s * 59.6), (3.9, s * 59.6)], 48), (DARK,))
for y0, z0 in ((-60, 17), (52, 13), (160, 12), (296, 12)):
    plain(f"xmember{y0}", lambda bm, y0=y0, z0=z0: box(bm, (-40.02, y0 - 2.6, z0 - 3), (40.02, y0 + 2.6, z0 + 3)), (FRAME,))
plain("gearbox", lambda bm: (rbox(bm, 0, 1, 11, 11, 3, 168, 205, "Y"), rbox(bm, 0, 2, 16, 14, 4, 205, 216, "Y")), (ENGINE,))
plain("engine", lambda bm: (rbox(bm, 0, 10, 20, 22, 3, 216, 282, "Y"), rbox(bm, 0, 36, 13, 5, 2, 220, 278, "Y")), (ENGINE,))
plain("rocker", lambda bm: rbox(bm, 0, 43.5, 9, 2.4, 1.5, 223, 275, "Y"), (RED,))
for i in range(4):
    plain(f"exh{i}", lambda bm, i=i: tube(bm, catmull([(19, 226 + i * 15, 26), (28, 226 + i * 13, 22), (31, 218 + i * 6, 6), (31, 200, -2)], 6), 2.0, 16), (DARK,))
plain("exh_pipe", lambda bm: tube(bm, catmull([(31, 202, -2), (31, 120, -4), (29, 60, -4)], 8), 2.8, 20), (DARK,))
plain("muffler", lambda bm: rbox(bm, 29, -4, 7, 5, 3, 22, 60, "Y"), (DARK,))
SEAT_M = plastic("seat", (0.32, 0.035, 0.03), 0.6)
for x in (-20, 20):       # 座椅、方向盤、水箱：看得出是一台車
    plain(f"seat{x}", lambda bm, x=x: (rbox(bm, x, 118, 16, 19, 6, 15.2, 25, "Z"), rbox(bm, x, 47, 15, 25, 7, 93, 101, "Y"), rbox(bm, x, 76, 8, 6, 3, 94, 101, "Y")), (SEAT_M,))
for x in (-20, 20):
    for dx in (-7, 0, 7):
        plain(f"stitch{x}{dx}", lambda bm, x=x, dx=dx: box(bm, (x + dx - 0.35, 92.5, 27), (x + dx + 0.35, 93.6, 62)), (WHITE,))
wh_ = plain("steer_wheel", lambda bm: (ring_lathe(bm, [(14, -0.9), (15.8, -0.9), (15.8, 0.9), (14, 0.9)], 40), box(bm, (-0.6, -14.2, -1.1), (0.6, 14.2, 1.1)), cylX(bm, 0.65, 40, 1.2)), (DARK,))
wh_.location = (-20, 160, 48); wh_.rotation_euler = (0, math.radians(14), math.radians(90)); wh_.rotation_mode = "XYZ"
plain("floor", lambda bm: box(bm, (-39.9, 84, 15.1), (39.9, 168, 16.0)), (ALLOY,))
plain("radiator", lambda bm: rbox(bm, 0, 24, 27, 20, 2, 304, 311, "Y"), (DARK,))
plain("front_axle", lambda bm: cylX(bm, -62, 62, 3.0, (270, -2)), (DARK,))
STEER = {-1: math.atan2(270, R_TURN - HALF), 1: math.atan2(270, R_TURN + HALF)}
FRONT = {}
for s in (-1, 1):         # 前輪：照艾克曼角打滿左轉
    k = empty(f"knuckle{s}", (s * HALF, 270, 0)); k.rotation_euler = (0, 0, STEER[s])
    FRONT[s] = make_wheel(f"front{s}", k, 0, s)

# ---------------- 試車場（整個繞轉彎中心轉，車子不動） ----------------
GROUND = empty("ground", (-R_TURN, 0, GZ))


def asphalt():
    m = new_mat("asphalt"); nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord")
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 1.1; n1.inputs["Detail"].default_value = 4
    n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 0.012; n2.inputs["Detail"].default_value = 4
    for n in (n1, n2):
        L.new(tc.outputs["Object"], n.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.32, (0.045, 0.047, 0.051, 1); e[1].position, e[1].color = 0.7, (0.112, 0.115, 0.122, 1)
    mx = N.new("ShaderNodeMix"); mx.data_type = "FLOAT"; mx.inputs["Factor"].default_value = 0.45
    L.new(n1.outputs["Fac"], mx.inputs["A"]); L.new(n2.outputs["Fac"], mx.inputs["B"])
    L.new(mx.outputs["Result"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.8
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.12; bp.inputs["Distance"].default_value = 0.3
    L.new(n1.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


plain("asphalt", lambda bm: lathe(bm, [(0, 0), (9000, 0), (9000, -5), (0, -5)][::-1], 128), (asphalt(),), GROUND, coll=C_ENV)


def arc_band(bm, r0, r1, a0, a1, z0, z1, n=6):
    pr = [[bm.verts.new((r * math.cos(a0 + (a1 - a0) * i / n), r * math.sin(a0 + (a1 - a0) * i / n), z)) for i in range(n + 1)]
          for r, z in ((r0, z0), (r1, z0), (r1, z1), (r0, z1))]
    for j in range(4):
        for i in range(n):
            bm.faces.new((pr[j][i], pr[j][i + 1], pr[(j + 1) % 4][i + 1], pr[(j + 1) % 4][i]))
    bm.faces.new([pr[j][0] for j in range(4)]); bm.faces.new([pr[j][n] for j in range(3, -1, -1)])


STEP = math.radians(20)
def lane(bm, r, w):
    for i in range(36):
        arc_band(bm, r - w, r + w, i * STEP / 2, i * STEP / 2 + STEP / 2 * 0.72, -1.0, 0.6)
plain("lane_in", lambda bm: lane(bm, R_TURN - HALF, 5), (MARK_B,), GROUND, coll=C_ENV)
plain("lane_out", lambda bm: lane(bm, R_TURN + HALF, 5), (MARK_R,), GROUND, coll=C_ENV)


SKID = plastic("skid", (0.055, 0.055, 0.058), 0.8)
def skid(bm):
    for r, w in ((R_TURN + HALF + 52, 4.0), (R_TURN + HALF + 66, 3.0)):
        arc_band(bm, r - w, r + w, 0, math.pi, -1, 0.35, 90); arc_band(bm, r - w, r + w, math.pi, 2 * math.pi, -1, 0.35, 90)
plain("skids", skid, (SKID,), GROUND, coll=C_ENV)
GRASS = plastic("grass", (0.10, 0.17, 0.035), 0.95)
plain("grass", lambda bm: (arc_band(bm, 1180, 8000, 0, math.pi, -1, 1.5, 60), arc_band(bm, 1180, 8000, math.pi, 2 * math.pi, -1, 1.5, 60)), (GRASS,), GROUND, coll=C_ENV)
for i in range(72):
    a = i * STEP / 4
    plain(f"kerb{i}", lambda bm, a=a: arc_band(bm, 1130, 1184, a, a + STEP / 4, -1, 5, 4), (WHITE if i % 2 else MARK_R,), GROUND, coll=C_ENV)


def cone_fill(bm, c):
    lathe(bm, [(0, 2), (10, 2), (2.2, 44), (0, 44)], 24, "Z", (*c, 0))
    box(bm, (c[0] - 13, c[1] - 13, 0.5), (c[0] + 13, c[1] + 13, 2.4))


def cone_band(bm, c):
    lathe(bm, [(7.15, 20), (4.95, 32), (4.6, 32), (6.8, 20)], 24, "Z", (*c, 0))


for r in (195, 560):
    for i in range(18):
        a = (i + 0.35) * STEP
        c = (r * math.cos(a), r * math.sin(a))
        plain(f"cone{r}{i}", lambda bm, c=c: cone_fill(bm, c), (CONE_M,), GROUND, coll=C_ENV)
        plain(f"coneb{r}{i}", lambda bm, c=c: cone_band(bm, c), (WHITE,), GROUND, coll=C_ENV)
for i in range(72):       # 外圈紅白護欄
    a = i * STEP / 4
    plain(f"barrier{i}", lambda bm, a=a: arc_band(bm, 1500, 1540, a + 0.004, a + STEP / 4 - 0.004, 0.5, 80, 3), (WHITE if i % 2 else MARK_R,), GROUND, coll=C_ENV)
TREES = []
for v in range(3):        # 樹：一叢叢葉團（程式散佈小球＋雜訊），三種輪流
    def crown(bm, v=v):
        rg = random.Random(40 + v)
        for _k in range(70):
            a, z = rg.uniform(0, 2 * math.pi), rg.uniform(0.12, 1.0)
            rr = 210 * math.sin(math.pi * min(1, z * 0.86 + 0.1)) * rg.uniform(0.35, 1)
            vs = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=rg.uniform(38, 84))["verts"]
            for q in vs:
                q.co *= rg.uniform(0.84, 1.14)
            bmesh.ops.translate(bm, vec=(rr * math.cos(a), rr * math.sin(a), 90 + z * (460 + 90 * v)), verts=vs)
    TREES.append(plain(f"tree_src{v}", crown, (plastic(f"leaf{v}", ((0.055, 0.14, 0.03), (0.09, 0.16, 0.03), (0.04, 0.11, 0.035))[v], 0.9),), smooth_angle=0.7, coll=C_ENV))
for i in range(54):
    a = i * STEP / 3
    r = (2350, 2700, 2500)[i % 3]
    o = TREES[i % 3] if i < 3 else bpy.data.objects.new(f"tree{i}", TREES[i % 3].data)
    if i >= 3:
        C_ENV.objects.link(o)
    o.parent = GROUND; o.location = (r * math.cos(a), r * math.sin(a), -75); o.rotation_euler = (0, 0, a)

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
e[0].position, e[0].color = 0.48, (0.10, 0.10, 0.11, 1)
e[1].position, e[1].color = 0.95, (0.24, 0.29, 0.40, 1)
for p_, c_ in ((0.505, (0.95, 0.72, 0.50, 1)), (0.62, (0.60, 0.60, 0.62, 1))):
    x_ = crw.color_ramp.elements.new(p_); x_.color = c_
wn.links.new(sep.outputs["Z"], mrw.inputs["Value"]); wn.links.new(mrw.outputs["Result"], crw.inputs["Fac"]); wn.links.new(crw.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world_k", 0.85)


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    stat("lights")
    return ob


sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 5.2); sun.angle = math.radians(4); sun.color = (1.0, 0.74, 0.48)
for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 3.0)):
    try:
        setattr(sun, k_, v_)
    except Exception as ex:
        print("sun", k_, ex)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
so.rotation_euler = (Vector((0, 0, 0)) - Vector((-85, 48, 52))).to_track_quat("-Z", "Y").to_euler()
DLIGHTS = [area("top_soft", (10, -10, 95), (0, 0, 0), 70, 1.0, (1.0, 0.98, 0.95)), area("rim", (60, 50, 60), (0, 0, 0), 30, 1.0, (0.75, 0.86, 1.0)), area("strip", (-55, -25, 40), (0, 0, 0), 16, 1.0, (1.0, 0.82, 0.6))]
_pl = bpy.data.lights.new("cage_glow", "POINT"); _pl.color = (1.0, 0.80, 0.55); _pl.shadow_soft_size = 3.0; _pl.use_shadow = False
_po = bpy.data.objects.new("cage_glow", _pl); sc.collection.objects.link(_po); _po.location = (-5, -14, 17); DLIGHTS.append(_po)
DL_W = [P.get("top_w", 3.2e4), P.get("rim_w", 5e4), P.get("strip_w", 7e4), P.get("glow_w", 9e3)]

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 20000
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
EXT = ((-24, -306, 136), (6, 50, -2), 35)
SHOTS = [(1, *EXT), (22, (-22, -274, 134), (5, 42, -1), 35), (66, (-16, -64, 84), (0, 2, 0), 48), (96, (-8, -30, 78), (0, 5, 0), 54),
         (134, (-6, -22, 74), (0.5, 4, 0), 56), (170, (-12, -34, 74), (0, 1, 0), 57), (212, (-16, -36, 66), (0, 0.6, 0), 58),
         (262, (-11, -34, 62), (0.3, 0.4, 0), 60), (306, (-10, -36, 66), (0, 0.6, 0), 58), (352, (-17, -34, 60), (0.3, 0.6, 0), 58),
         (396, (-16, -56, 80), (0, 2, 0), 46), (440, (-22, -270, 133), (5, 41, -1), 35), (NF, *EXT)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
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


_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):   # cam xyz, target xyz, lens
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    CURVES.append((ys, pchip_slopes(_SX, ys)))


def cam_at(f):
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    return Vector(v[0:3]), Vector(v[3:6]), v[6]


# ---------------- 時間軸：曲軸角度（逐格積分，固定可重算） ----------------
def ss(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ramp(f, a, b):
    return ss((f - a) / max(1e-6, b - a))


# ---------------- 時間軸：籠子轉速 wc（度／格）、半軸相對籠子 wa（度／格） ----------------
W0 = 9.0                               # 繞圈時籠子每格 9°（24 格／秒＝36 rpm，慢慢繞）
DRIVE, STRAIGHT, TURN, STUCK, OUTRO = (92, 146), (146, 208), (208, 292), (292, 376), (376, NF)
SP = {"mid": 2.6, "turn": 4.0, "stuck": 3.0}


def rates(f):
    w = keyf(f, [(1, W0), (30, W0), (88, SP["mid"]), (204, SP["mid"]), (226, SP["turn"]), (286, SP["turn"]), (306, SP["stuck"]), (368, SP["stuck"]), (412, W0), (NF, W0)])
    k = keyf(f, [(1, KT), (60, KT), (92, 0.0), (208, 0.0), (228, KT), (288, KT), (308, 1.0), (366, 1.0), (386, KT), (NF, KT)])
    return w, k * w


def keyf(f, pairs):
    if f <= pairs[0][0]:
        return pairs[0][1]
    for (f0, v0), (f1, v1) in zip(pairs, pairs[1:]):
        if f0 <= f <= f1:
            return v0 + (v1 - v0) * ss((f - f0) / max(1e-6, f1 - f0))
    return pairs[-1][1]


def integrate():
    C, A = [0.0] * (NF + 2), [0.0] * (NF + 2)
    for f in range(2, NF + 2):
        w, a = rates(f - 0.5)
        C[f], A[f] = C[f - 1] + w, A[f - 1] + a
    return C, A


# 頭尾接得上：α 總量與籠子總量都要是 180° 的倍數（漆線、輪輻都是 180° 對稱）
C, A = integrate()
_ta, _tc = round((A[NF] - A[1]) / 180) * 180, round((C[NF] - C[1]) / 180) * 180
for _ in range(80):
    SP["stuck"] *= 1 + 0.5 * (_ta - (A[NF] - A[1])) / 260
    SP["mid"] *= 1 + 0.5 * (_tc - (C[NF] - C[1])) / 400
    C, A = integrate()
_a0 = A[150]; A = [x - _a0 for x in A]            # 直走段：兩條漆線對齊
_c0 = C[P.get("open_frame", 176)]; C = [x - _c0 + P.get("open_deg", 90) for x in C]
GR_TOT = math.degrees(math.radians(C[NF] - C[1]) * R_TYRE / R_TURN)
GR_K = round(GR_TOT / 20) * 20 / GR_TOT           # 地面總轉角湊成 20° 的倍數；差額全部放在特寫段（看不到地面）
STATS.update({"stuck_deg_per_frame": SP["stuck"], "mid_deg_per_frame": SP["mid"], "alpha_total": A[NF] - A[1], "cage_total": C[NF] - C[1],
              "outer_over_inner": (R_TURN + HALF) / (R_TURN - HALF), "ring_ratio": N_R / N_D, "ground_k": GR_K,
              "check_turn": [rates(260)[0] + rates(260)[1], rates(260)[0] - rates(260)[1]], "check_stuck": [rates(340)[0] + rates(340)[1], rates(340)[0] - rates(340)[1]]})
G = [0.0] * (NF + 2)
for f in range(2, NF + 2):
    G[f] = G[f - 1] + (C[f] - C[f - 1]) * R_TYRE / R_TURN
_miss = round(GR_TOT / 20) * 20 - GR_TOT
G = [g + _miss * ramp(f, 110, 370) for f, g in enumerate(G)]


def at(T, fl):
    f0 = int(math.floor(fl)); fr = fl - f0
    f0 = max(1, min(NF, f0))
    return T[f0] + (T[f0 + 1] - T[f0]) * fr


_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    CURVES.append((ys, pchip_slopes(_SX, ys)))


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    c, a = math.radians(at(C, f)), math.radians(at(A, f))
    CAGE.rotation_euler = (-c, 0, 0)               # 前進：輪頂往 +Y，繞 -X
    SIDE[1].rotation_euler = (-(c + a), 0, 0)      # 外側（右、紅）較快
    SIDE[-1].rotation_euler = (-(c - a), 0, 0)
    ROLL.rotation_euler = (-c * 0.43, 0, 0)
    # 右半軸相對籠子繞 +X 轉 -α → 行星繞「朝外的軸」轉 +α·16/10；s=-1 的軸朝 -Z
    for s in (1, -1):
        SPIDER[s].rotation_euler = (0, 0, s * a * N_S / N_P)
    pn = c * N_R / N_D                             # 盤齒輪繞 +X 轉 -c → 小齒輪繞 +Y 轉 +c·41/11
    PINION.rotation_euler = (0, pn, 0)
    PROLL.rotation_euler = (0, pn * 0.4, 0)
    for s in (-1, 1):
        FRONT[s].rotation_euler = (-c * math.hypot(270, R_TURN + s * HALF) / R_TURN, 0, 0)
    GROUND.rotation_euler = (0, 0, -math.radians(at(G, f)))
    # 上半殼掀走／蓋回
    t = ramp(f, 40, 76) * (1 - ramp(f, 378, 406))
    LID.location = (-46 * t ** 1.6, -6 * t, 170 * t ** 1.5)
    LID.rotation_euler = (math.radians(-14 * t), 0, 0)
    for o in LID.children_recursive:
        o.hide_render = t > 0.985
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    cam.data.lens = v[6]
    d = la - tt
    hk = P.get("shake", 0.0016) * d.length * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20)
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    cam.location = la; tgt.location = tt
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = max(1.0, d.length * 0.05)
    close = 1 - ss((d.length - 90) / 160)
    cam.data.dof.aperture_fstop = P.get("fstop", 0.07) + P.get("fstop_wide", -0.02) * (1 - close)
    for o, w in zip(DLIGHTS, DL_W):
        o.data.energy = w * close
    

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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "differential.blend"))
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
