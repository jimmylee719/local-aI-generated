"""電梯斷纜怎麼停：限速器＋安全鉗剖面原理片（2026-12-23，頻道 B「How It Works 3D」，20 秒循環格式）。
真實情境：載人電梯停在 12 樓，四條主鋼索一條條斷掉。一次一件事：
  1 車廂自由落體（乘客和行李飄起來）
  2 金色細鋼索帶著樓頂的限速輪越轉越快，藍色飛錘被甩開
  3 超過額定速度 115%，飛錘鉤住棘齒，夾爪夾住金色鋼索
  4 鋼索停、車廂還在掉 → 拉桿被往上拉 → 藍色楔塊滑進斜面、咬住導軌
  5 火花煞停；把車廂往上抬，楔塊就鬆開（整段倒帶接回第 1 格）
所有零件的位置都是「物理時間 t」的函數（自由落體、鋼索位移差、斜面幾何直接算，沒有手調關鍵格），所以可以慢動作，也可以倒帶。
顏色＝角色：金色＝傳遞訊號的鋼索與拉桿，藍色＝會咬住東西的零件，橘色＝剖切面。
簡化：導軌轉了 90 度讓楔塊正對觀眾、配重不畫、零件比例放大。
單位 1 = 10 cm。用法：Blender -b --factory-startup -noaudio -P world_how_elevator_brake.py -- params.json outdir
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


C_MAIN = bpy.data.collections.new("lift"); sc.collection.children.link(C_MAIN)
C_ENV = bpy.data.collections.new("env"); sc.collection.children.link(C_ENV)

# ---------------- 尺寸（1 單位 = 10 cm；車廂地板 z=0、正面＝-Y、剖切面朝觀眾） ----------------
G_ = 98.1                                   # 重力（單位/s²）
RX, BLD = 9.3, 0.25                          # 導軌中心 x、軌刃半厚
ZB, ZT, TAN = -4.6, -1.0, math.tan(math.radians(10))   # 安全鉗下緣、上緣、斜面
CLR = 0.30                                   # 楔塊和導軌的間隙
LMAX = CLR / TAN                             # 楔塊要被抬高多少才咬住
PVX, PVZ, RPX = 6.6, -5.6, 11.9              # 拉桿支點、限速器鋼索 x
YR = -4.9                                    # 限速器鋼索平面
D_ROPE = LMAX * (RPX - PVX) / (RX - PVX)     # 鋼索停住後，車廂再掉多少楔塊就咬住
RS = 2.2                                     # 限速輪半徑
GC = Vector((RPX + RS, YR, 74.6))            # 限速器中心
SLAB = 64.0
V_RATED = 40.0; V_TRIP = 1.15 * V_RATED      # 額定 4 m/s，115% 觸發
CATCH = math.radians(14)                     # 棘輪環被帶著轉的角度

# ---------------- 物理時間（秒；0 = 最後一條鋼索斷掉） ----------------
TBRK = [-0.64, -0.43, -0.21, 0.0]
T_TRIP = V_TRIP / G_
S_TRIP = 0.5 * G_ * T_TRIP ** 2
S_GRIP = CATCH * RS
T_GRIP = T_TRIP + 2 * S_GRIP / V_TRIP
T_BITE = T_TRIP
while 0.5 * G_ * T_BITE ** 2 - (S_TRIP + S_GRIP) < D_ROPE:
    T_BITE += 1e-5
A_BR = P.get("brake_g", 0.7) * G_            # 煞車淨減速 0.7 g
V_BITE = G_ * T_BITE; Z_BITE = 0.5 * G_ * T_BITE ** 2
T_STOP = T_BITE + V_BITE / A_BR
Z_STOP = Z_BITE + V_BITE ** 2 / (2 * A_BR)
STATS.update(trip_s=round(T_TRIP, 3), trip_drop_m=round(S_TRIP / 10, 2), bite_s=round(T_BITE, 3), bite_speed=round(V_BITE / 10, 2),
             bite_drop_m=round(Z_BITE / 10, 2), stop_s=round(T_STOP, 2), stop_drop_m=round(Z_STOP / 10, 2), brake_m=round((Z_STOP - Z_BITE) / 10, 2))


def sag(t):
    z = 0.0
    for tb in TBRK[:3]:
        a = t - tb
        if a > 0:
            z += 0.10 * (1 - math.exp(-a / 0.05) * math.cos(a * 75))
    return z


def fall(t):
    if t <= 0:
        return 0.0
    if t < T_BITE:
        return 0.5 * G_ * t * t
    a = min(t, T_STOP) - T_BITE
    return Z_BITE + V_BITE * a - 0.5 * A_BR * a * a


def speed(t):
    return 0.0 if t <= 0 or t >= T_STOP else G_ * t if t < T_BITE else V_BITE - A_BR * (t - T_BITE)


def rope_s(t):                               # 限速器鋼索走了多少（車廂帶著它走；被夾住就停；楔塊咬住後在夾爪裡打滑）
    if t < T_TRIP:
        return fall(t)
    a = min(1.0, (t - T_TRIP) / (T_GRIP - T_TRIP))
    s = S_TRIP + S_GRIP * (2 * a - a * a)
    return s + max(0.0, fall(t) - Z_BITE)


def lift(t):                                 # 楔塊抬升量：由「車廂掉多少－鋼索走多少」直接算
    return max(0.0, min(LMAX, (fall(t) - rope_s(t)) * (RX - PVX) / (RPX - PVX)))


# ---------------- 材質 ----------------
def mt(name, col, r0, r1, met=1.0, grime=0.06):
    return metal(name, col, rough=(r0, r1), brush=1.0, scratch=0.0, metallic=met, grime=grime * 0.6, scale=0.16)


def cut(name, col, k=0.30):
    """剖切面：亮橘、帶斜向剖面線、少量自發光。"""
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    b.inputs["Roughness"].default_value = 0.5
    g = N.new("ShaderNodeNewGeometry"); wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "DIAGONAL"
    wv.inputs["Scale"].default_value = 0.9; wv.inputs["Distortion"].default_value = 0.0; L.new(g.outputs["Position"], wv.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.35, (*[c * 0.80 for c in col], 1); e[1].position, e[1].color = 0.65, (*col, 1)
    L.new(wv.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"]); L.new(cr.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = k
    return m


def concrete(name, col, sc_=0.12):
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    b.inputs["Roughness"].default_value = 0.85
    g = N.new("ShaderNodeNewGeometry")
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = sc_; n1.inputs["Detail"].default_value = 6; L.new(g.outputs["Position"], n1.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.32, (*[c * 0.62 for c in col], 1); e[1].position, e[1].color = 0.70, (*col, 1)
    L.new(n1.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 1.6; n2.inputs["Detail"].default_value = 4; L.new(g.outputs["Position"], n2.inputs["Vector"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.18; bp.inputs["Distance"].default_value = 0.1
    L.new(n2.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def wood(name, a, b_):
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.2, 1.2, 0.10); L.new(tc.outputs["Object"], mp.inputs["Vector"])
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 1.5; n1.inputs["Detail"].default_value = 6; n1.inputs["Distortion"].default_value = 0.6; L.new(mp.outputs["Vector"], n1.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.36, (*a, 1); e[1].position, e[1].color = 0.66, (*b_, 1)
    L.new(n1.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.38
    return m


ORANGE = cut("cut_orange", (0.95, 0.20, 0.012), 0.35)
ORANGE_B = cut("cut_building", (0.36, 0.085, 0.016), 0.10)
CONC = concrete("shaft_concrete", (0.125, 0.15, 0.19))
STEEL = mt("rail_steel", (0.93, 0.94, 0.96), 0.24, 0.34, 0.75, 0.02)
FRAME = mt("sling_steel", (0.17, 0.19, 0.23), 0.34, 0.50, 0.8)
BODY = mt("housing_steel", (0.33, 0.35, 0.39), 0.30, 0.44, 0.85)
DARKS = mt("dark_steel", (0.09, 0.10, 0.12), 0.36, 0.5, 0.8)
GOLD = mt("gold", (1.0, 0.60, 0.10), 0.20, 0.32, 1.0, 0.03)
BLUE = mt("blue", (0.03, 0.24, 0.95), 0.24, 0.36, 0.55, 0.04)
CAB = wood("cab_wood", (0.26, 0.11, 0.04), (0.50, 0.25, 0.10))
CABF = plastic("cab_floor", (0.10, 0.09, 0.09), 0.3)
INOX = mt("inox", (0.56, 0.57, 0.59), 0.31, 0.36, 1.0, 0.02)
PAD = mt("pad_bronze", (0.80, 0.42, 0.16), 0.3, 0.42)
nodes_of(PAD)[3].inputs["Emission Color"].default_value = (1.0, 0.22, 0.02, 1)
WHITE = plastic("white_paint", (0.85, 0.85, 0.82), 0.45)
RED = plastic("spring_red", (0.80, 0.05, 0.03), 0.35)
LEDP = glow("led_panel", (1.0, 0.82, 0.58), 1.7)
LAMP = glow("wall_lamp", (0.60, 0.80, 1.0), 5.0)

CAR = empty("CAR")


def slabbox(name, lo, hi, m, parent=None, face=None, bev=0.0, coll=None):
    """方塊；face 給材質時，朝觀眾（-Y）那一面換成剖切面。"""
    def fill(bm):
        box(bm, lo, hi)
        if bev:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bev, segments=2, affect="EDGES", profile=0.5)
    o = plain(name, fill, (m, face) if face else (m,), parent, coll=coll)
    if face:
        for p in o.data.polygons:
            if p.normal.y < -0.99:
                p.material_index = 1
    return o


def poly(name, pts, y0, y1, m, parent=None, face=None, coll=None):
    o = plain(name, lambda bm: prism(bm, pts, y0, y1, "Y"), (m, face) if face else (m,), parent, 0.5, coll)
    if face:
        for p in o.data.polygons:
            if p.normal.y < -0.99:
                p.material_index = 1
    return o


def rodY(bm, x, z, r, y0, y1, seg=28):
    lathe(bm, [(0, y0), (r, y0), (r, y1), (0, y1)], seg, "Y", (x, 0, z))


# ---------------- 井道與大樓剖面 ----------------
XL, XR, YB, YF = -12.4, 18.6, 10.0, -9.0
ZLOW, FLR = -112.0, 35.0
plain("back_wall", lambda bm: box(bm, (XL - 2, YB, ZLOW), (XR + 2, YB + 2, SLAB)), (CONC,), coll=C_ENV)
slabbox("wall_L", (XL - 1.8, YF, ZLOW), (XL, YB + 1, SLAB), CONC, face=ORANGE_B, coll=C_ENV)
slabbox("wall_R", (XR, YF, ZLOW), (XR + 1.8, YB + 1, SLAB), CONC, face=ORANGE_B, coll=C_ENV)
PNL = plastic("form_line", (0.06, 0.07, 0.09), 0.9)
plain("form_lines", lambda bm: [box(bm, (XL + 0.02, YB - 0.06, ZLOW + 8.75 * i - 0.09), (XR - 0.02, YB + 0.3, ZLOW + 8.75 * i + 0.09)) for i in range(1, 20)], (PNL,), coll=C_ENV)
plain("tie_holes", lambda bm: [rodY(bm, x, ZLOW + 4.4 + 8.75 * i, 0.28, YB - 0.05, YB + 0.3, 14) for i in range(20) for x in (-11, -8, 8, 11, 14, 17)], (PNL,), coll=C_ENV)
WALLS = [plastic(f"room{i}", c, 0.7) for i, c in enumerate(((0.55, 0.36, 0.22), (0.16, 0.33, 0.36), (0.50, 0.42, 0.30), (0.24, 0.26, 0.42), (0.42, 0.20, 0.16)))]
CARPET = plastic("carpet", (0.17, 0.15, 0.15), 0.9)
SOFA = [plastic(f"sofa{i}", c, 0.8) for i, c in enumerate(((0.65, 0.22, 0.10), (0.10, 0.25, 0.42), (0.28, 0.33, 0.16)))]
POT = plastic("pot", (0.72, 0.70, 0.64), 0.4); LEAF = plastic("leaf", (0.05, 0.22, 0.06), 0.5); WARM = glow("warm_lamp", (1.0, 0.62, 0.28), 5.0)
FLOORS = [(-105, "9"), (-70, "10"), (-35, "11"), (0, "12"), (35, "14")]
for k, (z, num) in enumerate(FLOORS):
    for sd, x0, x1 in (("L", -52, XL - 1.8), ("R", XR + 1.8, 58)):
        slabbox(f"slab{k}{sd}", (x0, YF, z - 2.6), (x1, YB + 1, z), CARPET, face=ORANGE_B, coll=C_ENV)
        plain(f"room{k}{sd}", lambda bm: box(bm, (x0, YB, z - 0.3), (x1, YB + 1.5, z + FLR - 2.3)), (WALLS[(k * 2 + (sd == "R")) % 5],), coll=C_ENV)
        s = -1 if sd == "L" else 1; e0 = XL - 1.8 if sd == "L" else XR + 1.8
        cx = e0 + s * 21
        plain(f"sofa{k}{sd}", lambda bm: [bmesh.ops.bevel(bm, geom=list({e for v in box(bm, lo, hi) for e in v.link_edges}), offset=0.7, segments=3, affect="EDGES", profile=0.5) for lo, hi in
              (((cx - 7, 1.5, z + 1.0), (cx + 7, 9, z + 4.4)), ((cx - 7, 6.6, z + 3), (cx + 7, 9.2, z + 8.6)), ((cx - 8.2, 1.3, z + 0.8), (cx - 6.4, 9, z + 6)), ((cx + 6.4, 1.3, z + 0.8), (cx + 8.2, 9, z + 6)))], (SOFA[k % 3],), coll=C_ENV)
        px = e0 + s * 7
        plain(f"pot{k}{sd}", lambda bm: lathe(bm, [(0, z), (1.1, z), (1.6, z + 3.2), (1.35, z + 3.2), (0, z + 2.8)], 28, "Z", (px, 4, 0)), (POT,), coll=C_ENV)

        def leaves(bm):
            for i in range(16):
                a = i * 2.4; el = 0.5 + 0.85 * rng.random(); ln = 3.4 + 2.0 * rng.random()
                pr = None
                for j in range(7):
                    t = j / 6; r_ = ln * (t * math.cos(el) + 0.25 * t * t); h = z + 3 + ln * (t * math.sin(el) * 1.25 - 0.55 * t * t); w = 0.75 * math.sin(math.pi * min(1, 0.08 + t * 0.92)) + 0.02
                    c, sn = math.cos(a), math.sin(a)
                    row = [bm.verts.new((px + r_ * c - w * sn, 4 + r_ * sn + w * c, h + 0.25 * w)), bm.verts.new((px + r_ * c, 4 + r_ * sn, h)), bm.verts.new((px + r_ * c + w * sn, 4 + r_ * sn - w * c, h + 0.25 * w))]
                    if pr:
                        bm.faces.new((pr[0], pr[1], row[1], row[0])); bm.faces.new((pr[1], pr[2], row[2], row[1]))
                    pr = row
        plain(f"leaf{k}{sd}", leaves, (LEAF,), coll=C_ENV)
        plain(f"pend{k}{sd}", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.7, matrix=Matrix.Translation((cx, 1, z + 22))), (WARM,), coll=C_ENV)
        plain(f"cord{k}{sd}", lambda bm: cylZ(bm, z + 23.5, z + FLR - 2.7, 0.10, (cx, 1), 8), (DARKS,), coll=C_ENV)
        plain(f"art{k}{sd}", lambda bm: box(bm, (cx - 4.2, YB - 0.35, z + 12), (cx + 4.2, YB + 0.1, z + 18.5)), (SOFA[(k + 1) % 3],), coll=C_ENV)
    # 樓層門（井道內側看到的不鏽鋼層門）與樓層號碼
    slabbox(f"sill{k}", (-7.6, YB - 1.5, z - 1.0), (7.6, YB + 0.2, z), DARKS, coll=C_ENV)
    plain(f"jamb{k}", lambda bm: [box(bm, lo, hi) for lo, hi in (((-6.6, YB - 0.7, z), (-5.6, YB + 0.2, z + 22.4)), ((5.6, YB - 0.7, z), (6.6, YB + 0.2, z + 22.4)), ((-6.6, YB - 0.75, z + 21.4), (6.6, YB + 0.2, z + 22.6)))], (BODY,), coll=C_ENV)
    plain(f"door{k}", lambda bm: [box(bm, (-5.6, YB - 0.4, z), (-0.06, YB + 0.2, z + 21.4)), box(bm, (0.06, YB - 0.4, z), (5.6, YB + 0.2, z + 21.4))], (INOX,), coll=C_ENV)
    cu = bpy.data.curves.new(f"num{k}", "FONT"); cu.body = num; cu.size = 5.2; cu.extrude = 0.08; cu.align_x = "CENTER"; cu.materials.append(WHITE)
    to = bpy.data.objects.new(f"num{k}", cu); C_ENV.objects.link(to); to.location = (14.1, YB - 0.2, z + 9); to.rotation_euler = (math.pi / 2, 0, 0)
    slabbox(f"lampb{k}", (-11.2, YB - 1.0, z + 16), (-8.8, YB + 0.1, z + 17.2), DARKS, coll=C_ENV)
    slabbox(f"lamp{k}", (-11.0, YB - 1.25, z + 14.6), (-9.0, YB - 0.2, z + 15.9), LAMP, bev=0.2, coll=C_ENV)
# 坑底緩衝器
plain("pit", lambda bm: box(bm, (XL - 2, YF, ZLOW - 3), (XR + 2, YB + 2, ZLOW)), (CONC,), coll=C_ENV)

# ---------------- 導軌（T 形，軌刃朝觀眾）＋支架 ----------------
for s in (-1, 1):
    plain(f"rail{s}", lambda bm: (box(bm, (s * RX - BLD, -4.06, ZLOW), (s * RX + BLD, -2.3, SLAB)), box(bm, (s * RX - 0.62, -2.35, ZLOW), (s * RX + 0.62, -1.95, SLAB))), (STEEL,))
    plain(f"brk{s}", lambda bm: [box(bm, (s * RX - 0.55, -1.96, -98.5 + 17.5 * i), (s * RX + 0.55, YB + 0.1, -97.6 + 17.5 * i)) for i in range(10)]
          + [box(bm, (s * RX - 1.3, YB - 0.4, -99.6 + 17.5 * i), (s * RX + 1.3, YB + 0.1, -96.5 + 17.5 * i)) for i in range(10)], (FRAME,), coll=C_ENV)

# ---------------- 車廂（正面切開） ----------------
slabbox("car_floor", (-8, -7.5, -1.2), (8, 7.5, 0), FRAME, CAR, ORANGE)
slabbox("car_carpet", (-7.6, -7.45, 0), (7.6, 7.1, 0.10), CABF, CAR)
slabbox("car_roof", (-8, -7.5, 24), (8, 7.5, 25), FRAME, CAR, ORANGE)
for s in (-1, 1):
    slabbox(f"car_side{s}", (min(s * 8, s * 7.6), -7.5, 0), (max(s * 8, s * 7.6), 7.5, 24), CAB, CAR, ORANGE)
    plain(f"side_joint{s}", lambda bm: [box(bm, (min(s * 7.62, s * 7.54), -7.2, h - 0.07), (max(s * 7.62, s * 7.54), 7.0, h + 0.07)) for h in (8, 16)], (INOX,), CAR)
    plain(f"handrail{s}", lambda bm: (tube(bm, [(s * 7.0, -5.0, 9.2), (s * 7.0, 6.4, 9.2)], 0.22, 16), tube(bm, [(s * 7.6, -4, 9.2), (s * 7.0, -4, 9.2)], 0.14, 10), tube(bm, [(s * 7.6, 4, 9.2), (s * 7.0, 4, 9.2)], 0.14, 10)), (INOX,), CAR)
plain("car_back", lambda bm: [box(bm, (-7.6, 7.0, 0), (-5.6, 7.5, 24)), box(bm, (5.6, 7.0, 0), (7.6, 7.5, 24)), box(bm, (-5.6, 7.0, 21.4), (5.6, 7.5, 24))], (CAB,), CAR)
plain("car_door", lambda bm: [box(bm, (-5.6, 7.12, 0), (-0.05, 7.4, 21.4)), box(bm, (0.05, 7.12, 0), (5.6, 7.4, 21.4))], (INOX,), CAR)
slabbox("led", (-5.6, -5.6, 23.55), (5.6, 5.4, 23.9), LEDP, CAR)
slabbox("cop", (6.0, 6.75, 7.5), (7.2, 7.02, 16.5), DARKS, CAR)
plain("btns", lambda bm: [rodY(bm, 6.35 + 0.5 * (i % 2), 8.6 + 0.75 * (i // 2), 0.18, 6.66, 6.8, 14) for i in range(14)], (LEDP,), CAR)
for s in (-1, 1):                          # 吊框立柱、上下樑
    slabbox(f"stile{s}", (min(s * 8.02, s * 8.46), -3.4, -2.6), (max(s * 8.02, s * 8.46), -1.0, 29.0), FRAME, CAR)
    slabbox(f"shoe{s}", (min(s * 8.46, s * 10.2), -2.0 + 0.15, 27.0), (max(s * 8.46, s * 10.2), -1.0, 28.6), FRAME, CAR)
slabbox("crosshead", (-8.46, -3.3, 27.2), (8.46, -1.1, 29.2), FRAME, CAR, bev=0.12)
slabbox("plank", (-7.1, -3.6, -2.7), (7.1, -1.1, -1.22), FRAME, CAR, bev=0.12)
HX = (-2.55, -0.85, 0.85, 2.55); HY = -2.2
plain("hitch", lambda bm: [cylZ(bm, 29.2, 30.6, 0.52, (x, HY), 24) for x in HX] + [box(bm, (-3.6, -3.2, 29.2), (3.6, -1.2, 29.6))], (INOX,), CAR)

# ---------------- 安全鉗：外殼（剖面）、楔塊、抬桿 ----------------
WG = {}
for s in (-1, 1):
    for q in (-1, 1):                      # 導軌左右各一個
        cx = s * RX
        xi = lambda z: BLD + 1.30 - (z - ZB) * TAN
        poly(f"cheek{s}{q}", [(cx + q * xi(ZB), ZB), (cx + q * 2.15, ZB), (cx + q * 2.15, ZT), (cx + q * xi(ZT), ZT)][:: q], -3.98, -1.75, BODY, CAR, ORANGE)
        zb = ZB + 0.15; ob_ = xi(zb) - 0.012; ib = ob_ - (1.30 - 0.15 * TAN - CLR) + 0.012; H_ = 1.8
        wo = empty(f"wedge_e{s}{q}", (0, 0, 0), CAR); WG[s, q] = wo
        poly(f"wedge{s}{q}", [(cx + q * (ib + 0.15), zb), (cx + q * ob_, zb), (cx + q * (ob_ - H_ * TAN), zb + H_), (cx + q * (ib + 0.15), zb + H_)][:: q], -3.94, -2.55, BLUE, wo)
        poly(f"pad{s}{q}", [(cx + q * ib, zb + 0.08), (cx + q * (ib + 0.15), zb + 0.08), (cx + q * (ib + 0.15), zb + H_ - 0.08), (cx + q * ib, zb + H_ - 0.08)][:: q], -3.96, -2.55, PAD, wo)
    slabbox(f"sg_back{s}", (s * RX - 2.15, -1.75, ZB), (s * RX + 2.15, -1.45, ZT), BODY, CAR)
    plain(f"sg_bolts{s}", lambda bm: [lathe(bm, [(0, -4.13), (0.20, -4.13), (0.20, -3.98), (0, -3.98)], 6, "Y", (s * RX + q * 1.85, 0, z)) for q in (-1, 1) for z in (ZB + 0.45, ZT - 0.45)], (DARKS,), CAR)
LIFT = {}
for s in (-1, 1):
    LIFT[s] = empty(f"lift{s}", (0, 0, 0), CAR)
    slabbox(f"liftbar{s}", (s * RX - 1.12, -4.62, ZB - 0.12), (s * RX + 1.12, -4.12, ZB + 0.20), GOLD, LIFT[s], bev=0.05)
    slabbox(f"liftrod{s}", (s * RX - 0.13, -4.62, PVZ), (s * RX + 0.13, -4.36, ZB), GOLD, LIFT[s], bev=0.03)
    slabbox(f"pvbr{s}", (s * PVX - 0.42, -4.6, PVZ - 0.5), (s * PVX + 0.42, -3.2, -1.3), FRAME, CAR, bev=0.1)
LEV = {}
for s in (-1, 1):
    e_ = empty(f"lever_e{s}", (s * PVX, 0, PVZ), CAR); LEV[s] = e_
    ln = 6.5 if s > 0 else 3.6
    def fill(bm):
        prism(bm, [(0, -0.30), (s * ln, -0.17), (s * ln, 0.17), (0, 0.30)][:: s], -5.0, -4.66, "Y"); rodY(bm, 0, 0, 0.48, -5.08, -4.6)
        prism(bm, [(-0.2, 0), (0.2, 0), (0.15, -s * 1.5), (-0.15, -s * 1.5)][:: -s], -5.0, -4.66, "Y"); rodY(bm, 0, -s * 1.45, 0.24, -5.3, -4.66, 18)
    plain(f"lever{s}", fill, (GOLD,), e_)
TIE = plain("tie_rod", lambda bm: tube(bm, [(-0.5, 0, 0), (0.5, 0, 0)], 0.13, 14), (GOLD,), CAR)
CLAMP = slabbox("rope_clamp", (-0.42, -0.42, -0.5), (0.42, 0.42, 0.5), GOLD, None, bev=0.1)

# ---------------- 限速器鋼索（一整圈）：UV 的 u＝沿長度，花紋位移就是走了多少 ----------------
ZBOT = -106.0
path = [Vector((RPX, YR, ZBOT + (GC.z - ZBOT) * i / 60)) for i in range(61)]
path += [Vector((GC.x - RS * math.cos(a), YR, GC.z + RS * math.sin(a))) for a in [math.pi * i / 40 for i in range(1, 40)]]
path += [Vector((RPX + 2 * RS, YR, GC.z - (GC.z - ZBOT) * i / 60)) for i in range(61)]
bm = bmesh.new(); uvl = bm.loops.layers.uv.new("u"); rows, us, u = [], [], 0.0
for i, p in enumerate(path):
    if i:
        u += (p - path[i - 1]).length
    us.append(u); t = (path[min(i + 1, len(path) - 1)] - path[max(0, i - 1)]).normalized(); n = t.cross(Vector((0, 1, 0)))
    rows.append([bm.verts.new(p + 0.19 * (math.cos(2 * math.pi * k / 14) * n + math.sin(2 * math.pi * k / 14) * Vector((0, 1, 0)))) for k in range(14)])
for i in range(len(rows) - 1):
    for k in range(14):
        f = bm.faces.new((rows[i][k], rows[i][(k + 1) % 14], rows[i + 1][(k + 1) % 14], rows[i + 1][k]))
        for lp, uv in zip(f.loops, ((us[i], k), (us[i], k + 1), (us[i + 1], k + 1), (us[i + 1], k))):
            lp[uvl].uv = (uv[0], uv[1] / 14)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new("gov_rope"); bm.to_mesh(me); bm.free()
GR = bpy.data.objects.new("gov_rope", me); C_MAIN.objects.link(GR)
GRM = mt("gold_rope", (1.0, 0.60, 0.10), 0.26, 0.38, 0.85, 0.0); nt, N, L, b = nodes_of(GRM)
uvn = N.new("ShaderNodeUVMap"); uvn.uv_map = "u"; sx = N.new("ShaderNodeSeparateXYZ"); L.new(uvn.outputs[0], sx.inputs[0])
ROPE_V = N.new("ShaderNodeValue")
def M2(op, a, b_):
    n = N.new("ShaderNodeMath"); n.operation = op
    for i, v in enumerate((a, b_)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            L.new(v, n.inputs[i])
    return n.outputs[0]
uo = M2("ADD", sx.outputs[0], ROPE_V.outputs[0])
tw = M2("LESS_THAN", M2("FRACT", M2("ADD", M2("DIVIDE", uo, 1.1), M2("MULTIPLY", sx.outputs[1], 2.0)), 0), 0.30)
bd = M2("LESS_THAN", M2("FRACT", M2("DIVIDE", uo, 5.5), 0), 0.11)
m1 = N.new("ShaderNodeMix"); m1.data_type = "RGBA"; L.new(tw, m1.inputs["Factor"]); m1.inputs["A"].default_value = (1.0, 0.58, 0.09, 1); m1.inputs["B"].default_value = (0.42, 0.18, 0.015, 1)
m2 = N.new("ShaderNodeMix"); m2.data_type = "RGBA"; L.new(bd, m2.inputs["Factor"]); L.new(m1.outputs["Result"], m2.inputs["A"]); m2.inputs["B"].default_value = (0.92, 0.92, 0.88, 1)
L.new(m2.outputs["Result"], b.inputs["Base Color"])
finish(GR, (GRM,))

# ---------------- 機房與限速器 ----------------
slabbox("mr_slab_a", (-52, YF, SLAB), (RPX - 0.7, YB + 1, SLAB + 2.4), CONC, face=ORANGE_B, coll=C_ENV)
slabbox("mr_slab_b", (RPX + 0.7, YF, SLAB), (RPX + 2 * RS - 0.7, YB + 1, SLAB + 2.4), CONC, face=ORANGE_B, coll=C_ENV)
slabbox("mr_slab_c", (RPX + 2 * RS + 0.7, YF, SLAB), (58, YB + 1, SLAB + 2.4), CONC, face=ORANGE_B, coll=C_ENV)
plain("mr_wall", lambda bm: box(bm, (-52, YB, SLAB), (58, YB + 1.5, SLAB + 34)), (plastic("mr_paint", (0.045, 0.075, 0.105), 0.7),), coll=C_ENV)
plain("mr_stripe", lambda bm: box(bm, (-52, YB - 0.12, SLAB + 2.4), (58, YB + 0.3, SLAB + 8.0)), (plastic("mr_paint2", (0.07, 0.10, 0.13), 0.6),), coll=C_ENV)
slabbox("mr_cab", (20.5, 5.5, SLAB + 2.4), (28, YB - 0.2, SLAB + 21), plastic("cabinet", (0.13, 0.15, 0.17), 0.45), bev=0.2, coll=C_ENV)
plain("mr_leds", lambda bm: [bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.22, matrix=Matrix.Translation((21.6 + 0.9 * i, 5.45, SLAB + 18.5))) for i in range(4)], (glow("led_g", (0.1, 1.0, 0.3), 5),), coll=C_ENV)
plain("mr_pipe", lambda bm: [tube(bm, catmull([(-30, 9, SLAB + 27 + i), (4, 9, SLAB + 27 + i), (9 + i, 9, SLAB + 24), (9 + i, 9, SLAB + 8)], 8), 0.32, 12) for i in range(3)], (BODY,), coll=C_ENV)
ZS = SLAB + 2.4
plain("machine", lambda bm: (lathe(bm, [(0, -9), (3.6, -9), (4.0, -8.2), (4.0, -1), (3.6, -0.4), (0, -0.4)], 48, "Y", (0, 9, ZS + 6)), box(bm, (-6, -6, ZS), (6, 6, ZS + 1.8))), (plastic("machine_green", (0.05, 0.22, 0.20), 0.4, 0.3),), coll=C_ENV)
plain("tsheave", lambda bm: lathe(bm, [(0, -3.6), (4.8, -3.6), (4.8, -3.2), (4.4, -3.0), (4.4, -1.4), (4.8, -1.2), (4.8, -0.8), (0, -0.8)], 64, "Y", (0, 0, ZS + 6)), (INOX,), coll=C_ENV)

GOV = empty("GOV", GC)
ZF = ZS - GC.z                              # 樓板面（相對限速器中心）
def rim(bm):
    o, i = rrect_pts(0, 0, 4.3, 4.1, 1.1, 8), rrect_pts(0, 0, 3.75, 3.55, 0.7, 8); n = len(o)
    V = [[bm.verts.new((x, y, z)) for x, z in pts] for pts in (o, i) for y in (-1.6, 1.4)]
    for a, b_ in ((V[0], V[1]), (V[1], V[3]), (V[3], V[2]), (V[2], V[0])):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b_[(k + 1) % n], b_[k]))
o = plain("gov_rim", rim, (BODY, ORANGE), GOV)
for p in o.data.polygons:
    if p.normal.y < -0.99:
        p.material_index = 1
poly("gov_back", rrect_pts(0, 0, 4.2, 4.0, 1.0, 8), 1.4, 1.7, DARKS, GOV)
plain("gov_slots", lambda bm: [box(bm, (x - 0.42, -1.62, -4.2), (x + 0.42, 0.45, -3.45)) for x in (-RS, RS)] + [box(bm, (-3.62, -1.62, -4.2), (-3.18, -0.5, -3.45))], (DARKS,), GOV)
plain("gov_legs", lambda bm: [box(bm, (x - 0.35, y - 0.3, ZF), (x + 0.35, y + 0.3, -4.0)) for x in (-3.9, 3.9) for y in (0.9,)] + [box(bm, (-4.6, -1.7, ZF), (4.6, -0.6, ZF + 0.35)), box(bm, (-4.6, 0.5, ZF), (4.6, 1.6, ZF + 0.35))], (FRAME,), GOV)
SHV = empty("SHV", (0, 0, 0), GOV)


def sheave(bm):
    lathe(bm, [(0, -0.42), (2.42, -0.42), (2.42, -0.28), (2.06, -0.10), (2.06, 0.10), (2.42, 0.28), (2.42, 0.42), (0, 0.42)], 96, "Y")
plain("gov_sheave", sheave, (GOLD,), SHV)
plain("gov_holes", lambda bm: [rodY(bm, 1.72 * math.cos(a), 1.72 * math.sin(a), 0.17, -0.45, -0.40, 18) for a in [math.pi / 6 * i + 0.26 for i in range(12)]], (DARKS,), SHV)
plain("gov_axle", lambda bm: rodY(bm, 0, 0, 0.42, -1.25, 1.5), (INOX,), SHV)
PV = 1.25; TIPA = math.radians(100); TIPR = 1.98
def tipr(phi, rho=TIPR, th=TIPA):
    x, z = rho * math.cos(th) - PV, rho * math.sin(th)
    c, s_ = math.cos(-phi), math.sin(-phi)
    X, Z = PV + x * c - z * s_, x * s_ + z * c
    return math.hypot(X, Z), math.atan2(Z, X)
PHM = 0.0
while tipr(PHM)[0] < 2.74:
    PHM += 0.001
WT, SPR = [], []


def arm(bm):                                # 飛錘：彎月形，尾端厚重、前端帶鉤
    out, inn = [], []
    for i in range(25):
        t = i / 24; a = math.radians(-26 + 126 * t)
        out.append(((1.96 if t < 0.93 else TIPR) * math.cos(a), (1.96 if t < 0.93 else TIPR) * math.sin(a)))
        w = 1.02 - 0.45 * t if t > 0.12 else 0.75 + 0.27 * (t / 0.12)
        inn.append(((1.96 - w) * math.cos(a), (1.96 - w) * math.sin(a)))
    prism(bm, [(x - PV, z) for x, z in out + inn[::-1]], -1.0, -0.50, "Y")
for k in range(2):
    h = empty(f"wt_h{k}", (0, 0, 0), SHV); h.rotation_euler = (0, -math.pi * k, 0)
    w = empty(f"wt{k}", (PV, 0, 0), h); WT.append(w)
    plain(f"weight{k}", arm, (BLUE,), w, 0.7)
    plain(f"wpin{k}", lambda bm: rodY(bm, PV, 0, 0.24, -1.14, -0.4, 24), (INOX,), h)

    def coil(bm):
        tube(bm, [(0.17 * math.cos(2 * math.pi * 7 * i / 112), 0.17 * math.sin(2 * math.pi * 7 * i / 112), i / 112) for i in range(113)], 0.045, 8)
    c_ = plain(f"spring{k}", coil, (RED,), h); SPR.append(c_)
    plain(f"spin_{k}", lambda bm: rodY(bm, -0.42, 0.62, 0.13, -1.28, -0.4, 16), (INOX,), h)
# 棘輪環（內齒），被鉤住會帶著轉一點點，順便拉下夾爪
NT = 12
RNG = empty("RNG", (0, 0, 0), GOV)


def ring(bm):
    inn = []
    for k in range(NT):
        a = 2 * math.pi * k / NT
        for j in range(9):
            t = j / 8; inn.append((a + 2 * math.pi / NT * t * 0.999, 2.56 + 0.32 * min(1, t * 1.6)))
    n = len(inn)
    I = [[bm.verts.new((r * math.cos(a), y, r * math.sin(a))) for a, r in inn] for y in (-1.15, -0.5)]
    O = [[bm.verts.new((3.22 * math.cos(a), y, 3.22 * math.sin(a))) for a, r in inn] for y in (-1.15, -0.5)]
    for k in range(n):
        q = (k + 1) % n
        for a, b_ in ((I[0], I[1]), (O[1], O[0]), (I[1], O[1]), (O[0], I[0])):
            bm.faces.new((a[k], a[q], b_[q], b_[k]))
plain("ratchet", ring, (INOX,), RNG, 0.5)
plain("ring_lug", lambda bm: (prism(bm, [(-3.75, -0.3), (-3.1, -0.45), (-3.1, 0.45), (-3.75, 0.3)], -1.2, -0.75, "Y"), rodY(bm, -3.42, 0, 0.2, -1.45, -0.7, 16)), (INOX,), RNG)
# 夾爪：斜面夾塊往下滑就往鋼索靠
JZ = -5.75; JDX, JDZ = 0.42, None
JDZ = 3.42 * math.sin(CATCH)
JAW = empty("JAW", (0, 0, 0), GOV); JT = JDX / JDZ
jx = -RS - 0.19 - JDX                       # 夾爪右面（還沒夾）
def jo(z):                                  # 夾爪左側斜面 x（z 越低越往右）
    return jx - 0.62 - (z - JZ) * JT
poly("jaw", [(jx, JZ - 0.6), (jx, JZ + 0.6), (jo(JZ + 0.6), JZ + 0.6), (jo(JZ - 0.6), JZ - 0.6)], -0.9, 0.5, BLUE, JAW)
poly("jaw_guide", [(jo(JZ + 0.62) - 0.02, JZ + 0.62), (jo(JZ + 0.62) - 0.9, JZ + 0.62), (jo(JZ + 0.62) - 0.9, ZF), (jo(ZF) - 0.02, ZF)], -1.0, 0.8, BODY, GOV, ORANGE)
poly("jaw_fixed", [(-RS + 0.20, ZF), (-RS + 1.25, ZF), (-RS + 1.25, JZ + 0.62), (-RS + 0.20, JZ + 0.62)], -1.0, 0.8, BODY, GOV, ORANGE)
JROD = plain("jaw_rod", lambda bm: tube(bm, [(0, 0, 0), (0, 0, 1)], 0.11, 12), (INOX,), GOV)
CATCH_A = -(S_TRIP / RS)                    # 這些軸都是繞 Y 轉：畫面上逆時針＝負的 rotation_y
_ta = S_TRIP / RS + tipr(PHM)[1] + 0.03
RNG0 = _ta % (2 * math.pi / NT)
STATS["weight_deg"] = round(math.degrees(PHM), 1)

# ---------------- 主鋼索（4 條，會斷） ----------------
HR = mt("hoist_rope", (0.42, 0.44, 0.48), 0.34, 0.46, 0.9, 0.1); nt, N, L, b = nodes_of(HR)
g = N.new("ShaderNodeNewGeometry"); wv = N.new("ShaderNodeTexWave"); wv.bands_direction = "DIAGONAL"; wv.inputs["Scale"].default_value = 1.1; L.new(g.outputs["Position"], wv.inputs["Vector"])
bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.9; bp.inputs["Distance"].default_value = 0.12; L.new(wv.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
HB = (36.5, 33.6, 38.4, 35.0)
NP = 26


def rope_obj(name):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.27; cu.bevel_resolution = 4; cu.materials.append(HR); cu.use_fill_caps = True
    sp = cu.splines.new("POLY"); sp.points.add(NP - 1)
    for _ in range(7):
        q = cu.splines.new("POLY"); q.points.add(5)
        for i, p_ in enumerate(q.points):
            p_.radius = 0.30 - 0.03 * i
    ob = bpy.data.objects.new(name, cu); C_MAIN.objects.link(ob)
    return ob
RUP = [rope_obj(f"rope_up{i}") for i in range(4)]; RDN = [rope_obj(f"rope_dn{i}") for i in range(4)]


def set_rope(ob, pts, fray, seed):
    cu = ob.data
    for p_, v in zip(cu.splines[0].points, pts):
        p_.co = (*v, 1)
    e = pts[-1]; d = (pts[-1] - pts[-2]).normalized(); n = d.orthogonal().normalized(); b_ = d.cross(n)
    for k, sp in enumerate(list(cu.splines)[1:]):
        a = 2 * math.pi * k / 7 + seed; o_ = n * math.cos(a) + b_ * math.sin(a); ln = (1.3 + 0.7 * ((k * 37 + seed * 13) % 10) / 10) * max(0.05, fray)
        for i, p_ in enumerate(sp.points):
            t = i / 5
            p_.co = (*(e - d * 0.3 + d * ln * t * (1 - 0.25 * t) + o_ * (0.16 + ln * 0.62 * t * t * fray)), 1)


def ropes(t, cz):
    for i in range(4):
        a = t - TBRK[i]; x = HX[i]; q = ss((a + 0.10) / 0.10)
        h = HB[i]; zt = ZS + 6
        up, dn = [], []
        A = 0.0 if a <= 0 else (1 - math.exp(-a / 0.05)) * math.exp(-a / 0.9)
        ze = h + (0 if a <= 0 else 7.5 * (1 - math.exp(-a / 0.13)))
        for k in range(NP):
            u = k / (NP - 1); w = A * 2.0 * u ** 2.2
            up.append(Vector((x + w * math.sin(5.2 * u - 9 * a + i * 1.7), HY + 0.8 * w * math.cos(4.1 * u - 7 * a + i), zt + (ze - zt) * u)))
        z0 = 30.4 + cz; ln = h - 30.4
        B = 0 if a <= 0 else (2.5 + 0.35 * i) * (1 - math.exp(-a / 0.16)) * (1 + 0.10 * math.sin(a * 16))
        sd = (-1, -1, 1, 1)[i] * 1.0; yaw = (0.55, 1.0, 0.95, 0.45)[i]
        p_ = Vector((x, HY, z0)); ds = ln / (NP - 1)
        for k in range(NP):
            dn.append(p_.copy()); th = B * (k / (NP - 1)) ** 1.2
            p_ = p_ + Vector((sd * math.sin(th) * math.cos(yaw), -math.sin(th) * math.sin(yaw), math.cos(th))) * ds
        set_rope(RUP[i], up, q, i); set_rope(RDN[i], dn, q, i + 3)


# ---------------- 乘客（碰撞測試假人）與會飄起來的行李 ----------------
DY, DK, DV = plastic("dm_y", (0.86, 0.54, 0.02), 0.45), plastic("dm_k", (0.02, 0.02, 0.022), 0.5), plastic("dm_vest", (0.035, 0.038, 0.045), 0.6)


def dummy(bm):
    def cap(a, b_, r0, r1, mi=0):
        a, b_ = Vector(a), Vector(b_); d = b_ - a; q = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        for g in (bmesh.ops.create_cone(bm, segments=20, radius1=r0, radius2=r1, depth=d.length, matrix=Matrix.Translation((a + b_) / 2) @ q)["verts"],
                  bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=r0, matrix=Matrix.Translation(a))["verts"],
                  bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=r1, matrix=Matrix.Translation(b_))["verts"]):
            for f in {f for v in g for f in v.link_faces}:
                f.material_index = mi

    def rb(lo, hi, r, mi):
        vs = box(bm, lo, hi); fs0 = set(bm.faces) - {f for v in vs for f in v.link_faces}
        bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=r, segments=4, affect="EDGES", profile=0.5)
        for f in set(bm.faces) - fs0:
            f.material_index = mi
    for s in (-1, 1):
        cap((0, s * .10, .88), (0, s * .115, .49), .085, .062); cap((0, s * .115, .47), (-.01, s * .12, .10), .062, .045)
        rb((-.07, s * .12 - .05, 0), (.19, s * .12 + .05, .09), .03, 1)
        for c_, r_ in (((.012, s * .115, .485), .070), ((0, s * .10, .87), .088)):
            cap(c_, (c_[0] + .004, c_[1], c_[2]), r_, r_, 1)
    rb((-.10, -.17, .86), (.10, .17, 1.02), .045, 1); rb((-.115, -.19, 1.03), (.115, .19, 1.47), .07, 2)
    cap((0, 0, 1.45), (0, 0, 1.55), .05, .05, 1)
    h = bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=14, radius=.115, matrix=Matrix.Translation((.01, 0, 1.64)) @ Matrix.Diagonal((1.05, .92, 1.12, 1)))["verts"]
    bmesh.ops.scale(bm, vec=(10, 10, 10), verts=list(bm.verts))
def dummy_arm(s):
    def fill(bm):
        def cap(a, b_, r0, r1, mi=0):
            a, b_ = Vector(a), Vector(b_); d = b_ - a; q = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
            for g in (bmesh.ops.create_cone(bm, segments=20, radius1=r0, radius2=r1, depth=d.length, matrix=Matrix.Translation((a + b_) / 2) @ q)["verts"],
                      bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=r0, matrix=Matrix.Translation(a))["verts"],
                      bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=r1, matrix=Matrix.Translation(b_))["verts"]):
                for f in {f for v in g for f in v.link_faces}:
                    f.material_index = mi
        cap((0, 0, 0), (.004, 0, 0), .068, .068, 1); cap((0, s * .01, -.03), (.02, s * .07, -.26), .052, .046)
        cap((.02, s * .072, -.27), (.024, s * .072, -.27), .054, .054, 1); cap((.03, s * .075, -.29), (.16, s * .09, -.46), .045, .036)
        cap((.17, s * .092, -.48), (.20, s * .095, -.53), .044, .040, 1)
        bmesh.ops.scale(bm, vec=(10, 10, 10), verts=list(bm.verts))
    return fill
MANE = empty("MANE", (-2.6, -1.2, 0.1), CAR)
MAN = plain("dummy", dummy, (DY, DK, DV), MANE, 0.7); MAN.rotation_euler = (0, 0, math.radians(-78))
ARMS = {}
for s in (-1, 1):
    ARMS[s] = plain(f"arm{s}", dummy_arm(s), (DY, DK), MAN, 0.7); ARMS[s].location = (0, s * 2.35, 14.0)
for k in range(4):                         # 胸口與額頭的碰撞測試標記
    for nm, c0, r_ in (("em", (1.17, 0, 12.9), 0.62), ("eh", (1.27, 0, 16.9), 0.33)):
        plain(f"{nm}{k}", lambda bm: prism(bm, [(c0[1], c0[2])] + [(c0[1] + r_ * math.cos(a), c0[2] + r_ * math.sin(a)) for a in [math.pi / 2 * (k + j / 8) for j in range(9)]], c0[0] - 0.12, c0[0] + 0.05, "X"), (DY if k % 2 else DK,), MAN)
BAG = empty("BAG", (3.6, -1.6, 0.1), CAR)
plain("bag", lambda bm: rbox(bm, 0, 3.4, 1.9, 2.7, 0.5, -1.0, 1.0, "Y"), (plastic("suitcase", (0.62, 0.06, 0.05), 0.35, 0.3),), BAG)
plain("bag_ribs", lambda bm: [rbox(bm, x, 3.4, 0.13, 2.5, 0.12, -1.08, 1.08, "Y") for x in (-1.1, -0.37, 0.37, 1.1)], (plastic("suitcase2", (0.40, 0.03, 0.03), 0.4),), BAG)
plain("bag_trim", lambda bm: (tube(bm, [(-0.8, 0.5, 6.0), (-0.8, 0.5, 9.0), (0.8, 0.5, 9.0), (0.8, 0.5, 6.0)], 0.12, 10), rodY(bm, -1.3, 0.38, 0.38, -0.8, 0.8, 18), rodY(bm, 1.3, 0.38, 0.38, -0.8, 0.8, 18)), (DARKS,), BAG)

# ---------------- 火花（時間 → 位置，倒帶也對） ----------------
SPM = new_mat("spark"); nt = SPM.node_tree; b = nodes_of(SPM)[3]; out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"); nt.nodes.remove(b)
oi = nt.nodes.new("ShaderNodeObjectInfo"); em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = P.get("spark", 7.0)
nt.links.new(oi.outputs["Color"], em.inputs["Color"]); nt.links.new(em.outputs[0], out.inputs["Surface"])
_bm = bmesh.new(); lathe(_bm, [(0, -0.5), (0.22, -0.1), (0.5, 0.36), (0.36, 0.47), (0, 0.5)], 6, "Y"); SPME = bpy.data.meshes.new("spark"); _bm.to_mesh(SPME); _bm.free(); SPME.materials.append(SPM)
SPK = []
for i in range(P.get("sparks", 1300)):
    o = bpy.data.objects.new(f"spark{i}", SPME); C_MAIN.objects.link(o); o.visible_shadow = False
    s, q = rng.choice((-1, 1)), rng.choice((-1, 1)); q0 = rng.random() ** 1.15
    t0 = T_BITE + (T_STOP - 0.05 - T_BITE) * q0
    a = rng.gauss(0, 0.55); vz = rng.uniform(4, 46)
    v = Vector((q * rng.uniform(3, 26) * math.cos(a), -rng.uniform(6, 26), vz - 0.35 * speed(t0)))
    p0 = Vector((s * RX + q * (BLD + 0.05), -4.1, ZB + rng.uniform(1.2, 3.2) - fall(t0)))
    SPK.append((o, t0, rng.uniform(0.12, 0.45), p0, v, 0.022 + 0.085 * rng.random() ** 2.5))


def sparks(t):
    for o, t0, life, p0, v, w in SPK:
        a = t - t0
        if a < 0 or a > life:
            o.hide_render = True
            continue
        o.hide_render = False
        vel = v + Vector((0, 0, -G_ * a)); k = a / life
        o.location = p0 + v * a + Vector((0, 0, -0.5 * G_ * a * a))
        o.rotation_mode = "QUATERNION"; o.rotation_quaternion = vel.to_track_quat("Y", "Z")
        o.scale = (w * (1 - 0.6 * k), min(3.4, vel.length * 0.042) + 0.1, w * (1 - 0.6 * k))
        o.color = (1.0, 0.56 - 0.42 * k, 0.13 * (1 - k) ** 2 + 0.005, 1)


# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.20, 0.27, 0.40, 1); bg.inputs["Strength"].default_value = P.get("world_k", 0.42)


def area(name, loc, aim, size, power, col, parent=None):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); ob.parent = parent
    try:
        ld.use_shadow_jitter = True
    except Exception:
        pass
    stat("lights")
    return ob
LR = empty("LR")                             # 主光跟著鏡頭目標走
KEY = area("key", (-26, -44, 34), (2, 0, 0), 16, P.get("key", 3.0e4), (1.0, 0.80, 0.58), LR)
area("fill", (34, -40, -6), (4, 0, 0), 26, P.get("fill", 9000), (0.56, 0.74, 1.0), LR)
area("cabin", (0, -1, 23.3), (0, -1, 0), 10, P.get("cabin", 4200), (1.0, 0.80, 0.56), CAR)
area("rim_top", (3, 5, 50), (0, 0, 26), 8, P.get("rimw", 3600), (0.55, 0.75, 1.0), CAR)
for k, (z, _) in enumerate(FLOORS):
    for x, col, p_ in ((-10, (0.55, 0.78, 1.0), 900), (-28, (1.0, 0.66, 0.36), 5200), (34, (1.0, 0.66, 0.36), 5200)):
        ld = bpy.data.lights.new("pt", "POINT"); ld.color = col; ld.energy = p_; ld.shadow_soft_size = 1.5; ld.use_shadow = abs(x) > 20
        ob = bpy.data.objects.new("pt", ld); sc.collection.objects.link(ob); ob.location = (x, 5 if x == -10 else 0, z + (13.5 if x == -10 else 19))
area("mr_light", (4, -16, SLAB + 30), (13, -3, SLAB + 6), 12, P.get("mr", 3500), (1.0, 0.86, 0.68))
area("mr_rim", (30, 2, SLAB + 26), (14, -4, SLAB + 10), 6, 7000, (0.45, 0.70, 1.0))
SL = []
for s in (-1, 1):
    ld = bpy.data.lights.new("sparkl", "POINT"); ld.color = (1.0, 0.48, 0.12); ld.shadow_soft_size = 0.8; ld.use_shadow = False
    ob = bpy.data.objects.new("sparkl", ld); sc.collection.objects.link(ob); ob.parent = CAR; ob.location = (s * RX, -6.2, -2.4); SL.append(ld)

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 2000; cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt; sc.camera = cam
# (格, 鏡位, 目標, 焦距, 跟著車廂走的比例)
EXT = ((-15, -58, 20), (1.6, 0, 15.5), 40, 1.0)
GV = lambda x, y, z: (GC.x + x, GC.y + y, GC.z + z)
SHOTS = [(1, *EXT), (30, (-13, -55, 17), (1.6, 0, 15), 40, 0.85), (60, (-8, -50, 18), (2.5, 0, 16), 40, 0.8),
         (92, GV(-6, -31, 5), GV(0.2, 0, -1.4), 50, 0.0), (120, GV(-4, -27.5, 3), GV(0.1, 0, -1.0), 52, 0.0), (146, GV(-3, -26, 1.5), GV(0.0, 0, -1.2), 52, 0.0),
         (166, GV(-4, -27, 0), GV(-0.2, 0, -2.6), 52, 0.0), (194, GV(-4.4, -24, -3), GV(-0.6, 0, -3.6), 52, 0.0),
         (226, (9.6, -25.5, -17.4), (9.6, -3, -17.2), 52, 0.0), (274, (9.4, -25.0, -17.6), (9.6, -3, -17.4), 52, 0.0), (300, (2, -32, -5), (6.6, -2, -1), 46, 1.0),
         (344, (-17, -56, 2), (1.2, 0, 10.5), 38, 1.0), (404, (-16, -80, 14), (2.4, 0, 9.5), 38, 1.0), (NF, *EXT)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(8):
    ys = [(list(s[1]) + list(s[2]) + [s[3], s[4]])[comp] for s in SHOTS]
    CURVES.append((ys, pchip_slopes(_SX, ys)))

# ---------------- 播放時間 → 物理時間（慢動作、最後整段倒帶） ----------------
T0 = -0.70
F_REW = 406
TM = [(1, T0), (18, 0.0), (58, 0.30), (92, 0.36), (146, T_TRIP), (162, T_GRIP), (222, T_GRIP + 0.0015), (268, T_BITE), (284, T_BITE + 0.02), (372, T_STOP), (F_REW, T_STOP + 0.45)]
_tx, _ty = [a for a, _ in TM], [b_ for _, b_ in TM]; _tm = pchip_slopes(_tx, _ty)


def tau(f):
    if f <= F_REW:
        return pchip_eval(_tx, _ty, _tm, f)
    u = (f - F_REW) / (NF - F_REW)
    return _ty[-1] + (T0 - _ty[-1]) * (u * u * (3 - 2 * u))


STATS["frame_events"] = {"snap": 18, "trip": 146, "grip": 162, "bite": 268, "stop": 372, "rewind": F_REW}


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    t = tau(f)
    z = -(fall(t) + sag(t)); v = speed(t)
    brk = T_BITE < t < T_STOP
    jit = 0.05 * math.sin(t * 700) * (v / V_BITE) if brk else 0.0
    CAR.location = (jit, 0, z)
    sr = rope_s(t); ROPE_V.outputs[0].default_value = sr + sag(t)
    L_ = lift(t)
    for (s, q), o in WG.items():
        o.location = (-q * L_ * TAN, 0, L_)
    th = math.atan2(L_, RX - PVX)
    for s in (-1, 1):
        LIFT[s].location = (0, 0, L_); LEV[s].rotation_euler = (0, -s * th, 0)
    a_ = Vector((PVX + 1.45 * math.sin(th), 0, PVZ - 1.45 * math.cos(th))); b_ = Vector((-PVX + 1.45 * math.sin(th), 0, PVZ + 1.45 * math.cos(th)))
    d = a_ - b_; TIE.location = (a_ + b_) / 2 + Vector((0, -5.15, 0)); TIE.rotation_euler = (0, -math.atan2(d.z, d.x), 0); TIE.scale = (d.length, 1, 1)
    CLAMP.location = (RPX + jit, YR, PVZ + z + (RPX - PVX) * math.tan(th))
    # 限速器
    s_sh = min(sr, S_TRIP + S_GRIP)
    SHV.rotation_euler = (0, -s_sh / RS, 0)
    ph = PHM * ss((v / V_TRIP - 0.42) / 0.58) if t < T_TRIP else PHM
    for w in WT:
        w.rotation_euler = (0, ph, 0)
    for c_ in SPR:                           # 彈簧：固定銷 → 飛錘上的一點
        x, y_ = 1.42 * math.cos(1.25) - PV, 1.42 * math.sin(1.25)
        e = Vector((PV + x * math.cos(ph) + y_ * math.sin(ph), -1.18, -x * math.sin(ph) + y_ * math.cos(ph))); s0 = Vector((-0.42, -1.18, 0.62)); dv = e - s0
        c_.location = s0; c_.rotation_mode = "QUATERNION"; c_.rotation_quaternion = dv.to_track_quat("Z", "Y"); c_.scale = (1, 1, dv.length)
    ra = max(0.0, (s_sh - S_TRIP) / RS)
    RNG.rotation_euler = (0, -(RNG0 + ra) + _lug, 0)
    jd = 3.42 * math.sin(ra); JAW.location = (jd * JT, 0, -jd)
    top = Vector((-3.42 * math.cos(ra), -1.35, -3.42 * math.sin(ra))); bot = Vector((jo(JZ + 0.5) + 0.35 + jd * JT, -0.98, JZ + 0.4 - jd)); dv = top - bot
    JROD.location = bot; JROD.rotation_mode = "QUATERNION"; JROD.rotation_quaternion = dv.to_track_quat("Z", "Y"); JROD.scale = (1, 1, dv.length)
    ropes(t, z)
    # 乘客：失重時稍微飄起，煞車時蹲一下
    fl = 1.1 * ss(t / 0.45) * (1 - ss((t - T_BITE) / 0.09)); cr = ss((t - T_BITE - 0.07) / 0.10) * (1 - ss((t - T_STOP + 0.05) / 0.12))
    MANE.location = (-2.6, -1.2, 0.1 + fl); MANE.scale = (1 + 0.03 * cr, 1 + 0.03 * cr, 1 - 0.13 * cr); MANE.rotation_euler = (0.05 * fl, 0.06 * fl, 0)
    for s, o in ARMS.items():
        o.rotation_euler = (s * (0.80 * fl + 0.08 * fl * math.sin(t * 22 + s) + 0.35 * cr), -0.45 * fl - 0.5 * cr, 0)
    BAG.location = (3.6, -1.6, 0.1 + 2.3 * fl); BAG.rotation_euler = (0.10 * fl, 0.22 * fl, 0.15 * fl)
    sparks(t)
    e_ = (v / V_BITE) if brk else 0.0
    fk = 1 + 0.25 * math.sin(t * 410) + 0.15 * math.sin(t * 733 + 1)
    for ld in SL:
        ld.energy = P.get("spark_w", 260) * e_ * fk
    heat = ss((t - T_BITE) / 0.10) * (1 - 0.55 * ss((t - T_STOP) / 0.3)) if t > T_BITE else 0.0
    nodes_of(PAD)[3].inputs["Emission Strength"].default_value = 2.2 * heat
    c = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    k = c[7]; off = Vector((0, 0, z * k))
    la, tt = Vector(c[0:3]) + off, Vector(c[3:6]) + off
    dl = (la - tt).length
    hk = 0.0014 * dl * ramp(f, 1, 16) * (1 - ramp(f, 444, NF))
    la += Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    imp = sum(math.exp(-max(0, t - tb) / 0.06) * (1 if t > tb else 0) for tb in TBRK) if f < 60 else 0
    imp = 0.35 * imp + (0.5 * e_ if f < F_REW else 0.0)
    sh = Vector((math.sin(f * 5.1), 0, math.sin(f * 6.3 + 1))) * imp * 0.0035 * dl
    cam.location = la + sh * 0.5; tgt.location = tt; cam.data.lens = c[6]
    cam.rotation_euler = ((tt + sh - la).to_track_quat("-Z", "Y")).to_euler()
    cam.data.clip_start = max(0.5, dl * 0.05); cam.data.dof.aperture_fstop = P.get("fstop", 0.22)
    LR.location = (0, 0, tt.z)
    KEY.data.energy = P.get("key", 3.0e4) * (1 - 0.45 * ramp(f, 70, 96) * (1 - ramp(f, 192, 222)))


_lug = 0.0
# 齒環轉到對齒的角度，拉耳要留在左邊：把拉耳反轉回去
bpy.data.objects["ring_lug"].rotation_euler = (0, RNG0, 0)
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.5), ("Strength", P.get("bloom_k", 0.18)), ("Size", 0.5)):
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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "elevator_brake.blend"))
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
