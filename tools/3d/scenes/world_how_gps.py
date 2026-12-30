"""手機怎麼知道你在哪：聽太空裡的時鐘（GPS；2026-12-30，頻道 B「Slicepedia」，虛擬題，20 秒循環格式）。
真實情境：傍晚開車，手機架上的地圖藍點。鏡頭抬頭往天上看，一次一件事：
  1 衛星上有很準的時鐘，一直廣播「現在幾點」；電波用光速往下擴散（球面，slow motion，兩邊時鐘照同一個物理時間走）
  2 手機聽到時已經晚了 0.07 秒 → 乘上光速＝2.1 萬公里
  3 球面碰到地面是一個圓：你在圓上某一點；第二顆剩兩點；第三顆剩一點
  4 手機自己的時鐘不準，四個圓都差一樣多、碰不到一起；第四顆讓手機把自己的時鐘調對 → 圓同時收到一點
  5 往下衝回手機地圖，同一個藍點 → 接回第 1 格
對應：橘色球殼＝同一刻發出的電波；圓＝球殼和地球的交線（著色器照距離算，不是畫上去的）；錶盤＝手機的時鐘誤差。
簡化：衛星畫近、畫大；時鐘誤差放大很多倍（真的差 1 微秒＝300 公尺）。
單位：太空段地球半徑＝10；車內段＝公分。觀眾在 -Y。
用法：Blender -b --factory-startup -noaudio -P world_how_gps.py -- params.json outdir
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft
import numpy as np
import craft_sea as S
import craft_space as X
import craft_subs as B
import craft_voyage as V
from craft_station import bar, block, drum

OR, CY, BLUE = (1.0, 0.20, 0.008), (0.02, 0.42, 1.0), (0.02, 0.20, 1.0)
def bump(f, a, b, c, d):
    return ramp(f, a, b) * (1 - ramp(f, c, d))


# ---------------- 材質 ----------------
def emis(name, col, k):
    m = glow(name, col, k); b = nodes_of(m)[3]
    b.inputs["Specular IOR Level"].default_value = 0.0; b.inputs["Base Color"].default_value = (*[c * .3 for c in col], 1)
    return m


def strength(m):
    return nodes_of(m)[3].inputs["Emission Strength"]


# ---------------- 文字 ----------------
FD = os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "fonts")
FONT = bpy.data.fonts.load(os.path.join(FD, "Inter.woff2"))
_T = {}


def text_me(s, size, mat, ext=.02, bold=.012, align="CENTER"):
    k = (s, size, mat.name, ext, align)
    if k not in _T:
        cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.font = FONT; cu.size = size; cu.extrude = ext
        cu.offset = bold * size; cu.align_x = align; cu.align_y = "CENTER"; cu.resolution_u = 4
        ob = bpy.data.objects.new("t", cu); sc.collection.objects.link(ob)
        bpy.context.view_layer.update()
        me = bake(ob); bpy.data.objects.remove(ob)
        # 直的面向 -Y；垂直置中改用 x 高度，不同字才會同一條基線
        me.transform(Matrix.Rotation(math.pi / 2, 4, "X"))
        me.materials.clear(); me.materials.append(mat)
        _T[k] = me
    return _T[k]


def text(s, size, mat, loc, parent=None, coll=None, **kw):
    ob = bpy.data.objects.new("txt_" + s, text_me(s, size, mat, **kw)); (coll or C_MAIN).objects.link(ob)
    ob.location = loc; ob.parent = parent
    return ob


def width(s, size):
    xs = [v.co.x for v in text_me(s, size, WHITE).vertices]
    return max(xs) - min(xs)


def solid(name, fill, mat, bev=.03, parent=None, coll=None, worn=True, loc=(0, 0, 0)):
    ob = plain(name, fill, [mat], parent, coll=coll)
    ob.location = loc
    if bev:
        _craft.finish(ob, bev, BARE if worn else None)
    return ob


def rslab(cx, cz, hw, hh, r_, y0, y1, n=8):
    return lambda bm: prism(bm, rrect_pts(cx, cz, hw, hh, r_, n), y0, y1, "Y")



def ring_fill(hw, hh, r_, th, y0, y1):
    def fill(bm):
        a, b = rrect_pts(0, 0, hw, hh, r_, 8), rrect_pts(0, 0, hw - th, hh - th, max(.02, r_ - th), 8)
        n = len(a)
        V = [[bm.verts.new((u, y, v)) for u, v in p] for p, y in ((a, y0), (b, y0), (b, y1), (a, y1))]
        for i in range(n):
            j = (i + 1) % n
            for q in range(4):
                bm.faces.new((V[q][i], V[q][j], V[(q + 1) % 4][j], V[(q + 1) % 4][i]))
    return fill


BARE = metal("bare", (0.50, 0.52, 0.56), rough=(0.24, 0.4), brush=1, scratch=0, grime=.06)
ALU = metal("alu", (0.30, 0.33, 0.40), rough=(.22, .32), brush=1, scratch=0, grime=.03)
GUN2 = _craft.paint("gun2", (0.085, 0.10, 0.13), .38, .75, grime=.25, scale=.8, micro=.03)
RUB = plastic("rubber", (0.012, 0.012, 0.014), .6)
WHITE = emis("white", (0.92, 0.96, 1.0), 1.6)
ORT = emis("or_t", (1.0, .30, .03), 2.4)
CYT = emis("cy_t", (.25, .62, 1.0), 1.5)
DIMT = emis("dim_t", (.45, .58, .78), .8)
S_BG = emis("s_bg", (0.010, 0.016, 0.034), 1.0)
S_BAR = emis("s_bar", (0.012, 0.085, 0.070), 1.0)
S_CARD = emis("s_card", (0.022, 0.032, 0.062), 1.0)
S_GLASS = plastic("s_glass", (0.004, 0.004, 0.006), .08, .5)
M_BLUE = emis("m_blue", (.01, .12, 1.0), 1.5)
M_WHITE = emis("m_white", (1, 1, 1), 1.3)

C_SPACE = bpy.data.collections.new("space"); C_MAIN.children.link(C_SPACE)
C_CAR = bpy.data.collections.new("car"); C_MAIN.children.link(C_CAR)


def grab(coll, fn, *a, **k):
    """craft_* 的零件都掛在場景根集合：做完搬進指定集合，才能整組開關。"""
    old = set(sc.collection.objects)
    out = fn(*a, **k)
    for o in [o for o in sc.collection.objects if o not in old]:
        sc.collection.objects.unlink(o); coll.objects.link(o)
    return out


# ---------------- 時間表（24 格） ----------------
CUT1, CUT2 = 60, 432                       # 車內 → 太空 → 車內
T_E, T_H = 92, 148                         # 第一顆：發出、手機聽到
PULSE = [(T_E, T_H), (243, 266), (277, 300), (366, 386)]
ERR = (318, 346); FIX = (390, 406)
LATE = .070                                # 秒：2.1 萬公里 ÷ 光速


def tau(f):                                # 物理時間（秒，0＝發出的那一刻）；整段是慢動作，一格 1.25 毫秒
    return min(LATE, (f - T_E) * LATE / (T_H - T_E))


def err(f):                                # 手機時鐘的誤差（1＝最大）；調回來時過頭一點點再停
    e = ramp(f, *ERR) * (1 - ramp(f, *FIX))
    return e + .17 * math.sin((f - ERR[1]) * .24) * ramp(f, ERR[1], ERR[1] + 8) * (1 - ramp(f, FIX[0] - 6, FIX[0]))


# ---------------- 幾何：衛星、圓、交點 ----------------
RE, RHO = 10.0, 17.0
PIN = Vector((0, 0, RE))


def sat_pos(az, th, rho=RHO):
    a, t = math.radians(az), math.radians(th)
    return Vector((math.sin(t) * math.cos(a), math.sin(t) * math.sin(a), math.cos(t))) * rho


SATP = [sat_pos(227, 24), sat_pos(-47, 24), sat_pos(75, 28), sat_pos(116, 33)]
SLANT = [(p - PIN).length for p in SATP]
_n = SATP[0].cross(SATP[1]).normalized()
MIRROR = PIN - 2 * PIN.dot(_n) * _n        # 前兩個圓的另一個交點
STATS["pin_err"] = [round((PIN - p).length - d, 6) for p, d in zip(SATP, SLANT)]
STATS["mirror"] = [round(x, 3) for x in MIRROR]
STATS["mirror_check"] = [round((MIRROR - SATP[i]).length - SLANT[i], 5) for i in (0, 1)]
STATS["mirror_miss_third"] = round((MIRROR - SATP[2]).length - SLANT[2], 3)

SUN = Vector(P.get("sun", (-.72, -.48, .50))).normalized()
X.studio_world(SUN)
world = sc.world


# 世界：車內是傍晚的漸層天空，太空是星空（DUSK 1→0）
def dusk_world():
    N, L = world.node_tree.nodes, world.node_tree.links
    out = next(n for n in N if n.type == "OUTPUT_WORLD"); space = out.inputs[0].links[0].from_socket
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = .0, (.030, .030, .045, 1); e[1].position, e[1].color = .95, (.0075, .026, .085, 1)
    for p, c in ((.02, (.62, .20, .055)), (.10, (.36, .13, .09)), (.24, (.075, .070, .13)), (.50, (.012, .032, .100))):
        e.new(p).color = (*c, 1)
    L.new(sp.outputs[2], cr.inputs[0])
    bgk = N.new("ShaderNodeBackground"); L.new(cr.outputs[0], bgk.inputs[0]); bgk.inputs[1].default_value = P.get("dusk", 1.0)
    vor = N.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 95; L.new(tc.outputs["Generated"], vor.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = .09, .02; L.new(vor.outputs["Distance"], mr.inputs[0])
    m2 = N.new("ShaderNodeMapRange"); m2.inputs["From Min"].default_value, m2.inputs["From Max"].default_value = .25, .6; L.new(sp.outputs[2], m2.inputs[0])
    mu = N.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; L.new(mr.outputs[0], mu.inputs[0]); L.new(m2.outputs[0], mu.inputs[1])
    st = N.new("ShaderNodeBackground"); st.inputs[0].default_value = (.8, .88, 1, 1); L.new(mu.outputs[0], st.inputs[1])
    ad = N.new("ShaderNodeAddShader"); L.new(bgk.outputs[0], ad.inputs[0]); L.new(st.outputs[0], ad.inputs[1])
    mx = N.new("ShaderNodeMixShader"); L.new(space, mx.inputs[1]); L.new(ad.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs[0])
    return mx.inputs[0], bgk.inputs[1]


def milky():                              # 淡淡的銀河：背景不要一整片死黑
    N, L = world.node_tree.nodes, world.node_tree.links; lp = next(n for n in N if n.type == "LIGHT_PATH"); mx = lp.outputs["Is Camera Ray"].links[0].to_node
    old = mx.inputs[2].links[0].from_socket; tc = N.new("ShaderNodeTexCoord").outputs["Generated"]
    dt = N.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; L.new(tc, dt.inputs[0]); dt.inputs[1].default_value = Vector((.50, .22, .84)).normalized()
    ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(dt.outputs["Value"], ab.inputs[0])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.4; nz.inputs["Detail"].default_value = 10; nz.inputs["Roughness"].default_value = .62; L.new(tc, nz.inputs["Vector"])
    band = N.new("ShaderNodeMapRange"); band.interpolation_type = "SMOOTHSTEP"; band.inputs["From Min"].default_value, band.inputs["From Max"].default_value = .62, .0; L.new(ab.outputs[0], band.inputs[0])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = .40, (.0016, .0030, .0095, 1); e[1].position, e[1].color = .80, (.010, .015, .036, 1); L.new(nz.outputs["Fac"], cr.inputs[0])
    st = N.new("ShaderNodeMath"); st.operation = "MULTIPLY_ADD"; L.new(band.outputs[0], st.inputs[0]); st.inputs[1].default_value = 1.0; st.inputs[2].default_value = .55
    bk = N.new("ShaderNodeBackground"); L.new(cr.outputs[0], bk.inputs[0]); L.new(st.outputs[0], bk.inputs[1])
    ad = N.new("ShaderNodeAddShader"); L.new(old, ad.inputs[0]); L.new(bk.outputs[0], ad.inputs[1]); L.new(ad.outputs[0], mx.inputs[2])


milky()
DUSK, DUSK_S = dusk_world()

# ---------------- 地球 ----------------
EB = grab(C_SPACE, V.EarthBall, (0, 0, 0), RE, SUN)
_lo, _la = math.radians(-98.0), math.radians(39.0)
_u = Vector((math.cos(_la) * math.cos(_lo), math.cos(_la) * math.sin(_lo), math.sin(_la)))
_e = Vector((-math.sin(_lo), math.cos(_lo), 0)); _nn = _u.cross(_e)
EB.e.rotation_euler = Matrix((_e, _nn, _u)).to_euler()          # 美國中部轉到 +Z，北方朝 +Y
for n in next(o for o in EB.e.children if o.name.startswith("air")).data.materials[0].node_tree.nodes:
    if n.type == "BSDF_PRINCIPLED":
        n.inputs["Emission Strength"].default_value = 1.3


for n in next(o for o in EB.e.children if o.name.startswith("earth")).data.materials[0].node_tree.nodes:
    if n.type == "BSDF_PRINCIPLED":        # 海面反光太亮會變成一團白
        for l_ in list(n.inputs["Specular IOR Level"].links):
            next(o for o in EB.e.children if o.name.startswith("earth")).data.materials[0].node_tree.links.remove(l_)
        n.inputs["Specular IOR Level"].default_value = .06


def rough_land():                          # 陸地近看要有起伏，不要一片平的土黃
    m = next(o for o in EB.e.children if o.name.startswith("earth")).data.materials[0]; k = S.Nodes.__new__(S.Nodes); k.m, k.N, k.L = m, m.node_tree.nodes, m.node_tree.links
    b = next(n for n in k.N if n.type == "BSDF_PRINCIPLED"); p = k.N.new("ShaderNodeTexCoord").outputs["Object"]; src = b.inputs["Base Color"].links[0].from_socket
    lum = k.N.new("ShaderNodeSeparateColor"); k.L.new(src, lum.inputs[0]); land = k.ramp(k.math("SUBTRACT", lum.outputs[0], lum.outputs[2]), .0, .05)
    n1, n2 = k.noise(p, 1.5, 12, .68, .5), k.noise(p, 6., 10, .7, .3)
    dark = k.mix(k.math("MULTIPLY", land, k.ramp(n1, .40, .66, 0, .62)), src, (.045, .070, .022)); k.put(b.inputs["Base Color"], k.mix(k.math("MULTIPLY", land, k.ramp(n2, .52, .74, 0, .45)), dark, (.10, .062, .034)))
    k.put(b.inputs["Normal"], k.bump(k.math("MULTIPLY", k.math("ADD", n2, n1), land), .55, .25))


rough_land()


def dist_to(k, p):
    g = k.N.new("ShaderNodeNewGeometry").outputs["Position"]
    v = k.N.new("ShaderNodeVectorMath"); v.operation = "DISTANCE"; k.L.new(g, v.inputs[0]); v.inputs[1].default_value = p
    return v.outputs["Value"]


def cloud_hole():                          # 手機四周不要有雲擋住圓和地圖
    m = EB.cl.data.materials[0]; k = S.Nodes.__new__(S.Nodes); k.m, k.N, k.L = m, m.node_tree.nodes, m.node_tree.links
    b = next(n for n in k.N if n.type == "BSDF_PRINCIPLED"); a = b.inputs["Alpha"].links[0].from_socket
    k.put(b.inputs["Alpha"], k.math("MULTIPLY", a, k.ramp(dist_to(k, PIN), 1.5, 9., .0, .75)))


cloud_hole()


def value(k, v=0.0):
    n = k.N.new("ShaderNodeValue"); n.outputs[0].default_value = v
    return n.outputs[0]


def cap(name, R, ang, m, coll, nr=40, na=96, parent=None):
    """球面的一片（以 +Z 為中心，半角 ang 度）。"""
    A = np.linspace(0, math.radians(ang), nr)
    Vv = [(0, 0, R)] + [(R * math.sin(a) * math.cos(t), R * math.sin(a) * math.sin(t), R * math.cos(a)) for a in A[1:] for t in np.linspace(0, math.tau, na, endpoint=False)]
    F = [(0, 1 + j, 1 + (j + 1) % na) for j in range(na)]
    F += [(1 + i * na + j, 1 + (i + 1) * na + j, 1 + (i + 1) * na + (j + 1) % na, 1 + i * na + (j + 1) % na) for i in range(nr - 2) for j in range(na)]
    o = grab(coll, S.mesh, name, Vv, F, m, parent, rest=False); o.visible_shadow = False
    return o


# 圓：地球外面貼一層透明殼，著色器量「到衛星的距離」，等於電波跑的距離就發光
def ring_shell():
    k = S.Nodes("rings"); b = k.b
    b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0
    H, tot_a, tot_c = [], 0.0, None
    for i, p in enumerate(SATP + [PIN]):
        r, a, w = value(k), value(k), value(k, .05)
        col = k.N.new("ShaderNodeRGB").outputs[0]
        d = k.math("ABSOLUTE", k.math("SUBTRACT", dist_to(k, p), r))
        core = k.ramp(k.math("DIVIDE", d, w), 1.0, .55)
        halo = k.math("MULTIPLY", k.math("POWER", k.ramp(k.math("DIVIDE", d, w), 6.5, .6), 2.2), .38)
        s = k.math("MULTIPLY", k.math("MAXIMUM", core, halo), a)
        v = k.N.new("ShaderNodeVectorMath"); v.operation = "SCALE"; k.L.new(col, v.inputs[0]); k.L.new(s, v.inputs["Scale"])
        if tot_c is None:
            tot_c, tot_a = v.outputs[0], s
        else:
            ad = k.N.new("ShaderNodeVectorMath"); ad.operation = "ADD"; k.L.new(tot_c, ad.inputs[0]); k.L.new(v.outputs[0], ad.inputs[1]); tot_c = ad.outputs[0]
            tot_a = k.math("MAXIMUM", tot_a, s)
        H.append((r, a, w, col))
    gate, H4_ON, inside_ = value(k), value(k), None          # 「每個圓都說你在裡面」的區域：時鐘準的時候只剩一個點，不準就是一塊
    for i in range(4):
        r = H[i][0]; q = k.ramp(k.math("SUBTRACT", r, dist_to(k, SATP[i])), -.01, .02)
        if i == 3:
            q = k.math("MAXIMUM", q, k.math("SUBTRACT", 1.0, H4_ON))
        inside_ = q if inside_ is None else k.math("MULTIPLY", inside_, q)
    fill = k.math("MULTIPLY", k.math("MULTIPLY", inside_, k.ramp(dist_to(k, PIN), 4.2, 3.6)), gate)
    v = k.N.new("ShaderNodeVectorMath"); v.operation = "SCALE"; v.inputs[0].default_value = (1.0, .10, .01); k.L.new(fill, v.inputs["Scale"])
    ad = k.N.new("ShaderNodeVectorMath"); ad.operation = "ADD"; k.L.new(tot_c, ad.inputs[0]); k.L.new(v.outputs[0], ad.inputs[1]); tot_c = ad.outputs[0]; tot_a = k.math("MAXIMUM", tot_a, fill)
    H += [(gate, H4_ON)]
    k.L.new(tot_c, b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 2.6
    k.put(b.inputs["Alpha"], k.math("MINIMUM", tot_a, 1.0)); k.m.surface_render_method = "BLENDED"
    o = cap("ringshell", RE * 1.0075, 80, k.m, C_SPACE, 120, 240)
    o.data.transform(Matrix.Translation((0, 0, -9))); o.location = (0, 0, 9)      # 透明物件照原點遠近排序：圓要疊在地圖上面
    return H


RINGS = ring_shell()


# 電波的球殼：從衛星往地球擴散的一片球面，邊緣亮、中間透
def wave_mat(i):
    k = S.Nodes("wave%d" % i); b = k.b
    b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0
    amp = value(k); at = k.N.new("ShaderNodeTexCoord").outputs["Object"]; sp = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(at, sp.inputs[0])
    edge = k.ramp(sp.outputs[2], math.cos(math.radians(33)), math.cos(math.radians(22)))
    lw = k.N.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
    fr = k.math("ADD", k.math("MULTIPLY", k.math("POWER", lw.outputs["Facing"], 2.6), .13), .025)
    b.inputs["Emission Color"].default_value = (1.0, .15, .004, 1); b.inputs["Emission Strength"].default_value = 3.2
    an = k.math("ARCCOSINE", sp.outputs[2]); rim = k.math("ABSOLUTE", k.math("SUBTRACT", an, math.radians(27.5)))      # 前緣一圈亮線＋裡面兩圈淡的：看得出是一個面在往下跑
    ln = k.math("ADD", k.ramp(rim, .030, .010, 0, .95), k.math("MULTIPLY", k.ramp(k.math("ABSOLUTE", k.math("SUBTRACT", an, math.radians(18))), .018, .006, 0, .16), 1.0))
    ln = k.math("ADD", ln, k.ramp(k.math("ABSOLUTE", k.math("SUBTRACT", an, math.radians(9))), .018, .006, 0, .10))
    edge = k.ramp(an, math.radians(28.5), math.radians(27.5))
    k.put(b.inputs["Alpha"], k.math("MULTIPLY", k.math("ADD", ln, k.math("MULTIPLY", fr, edge)), amp, True)); k.m.surface_render_method = "BLENDED"
    return k.m, amp


WAVES = []
for i, p in enumerate(SATP):
    fr = []
    for q in range(3):                     # 一道主波、兩道淡的跟在後面（衛星一直在廣播）
        m, amp = wave_mat(10 * i + q)
        o = cap("wave%d_%d" % (i, q), 1.0, 33, m, C_SPACE, 24, 72)
        o.location = p; o.rotation_euler = (-p).to_track_quat("Z", "Y").to_euler()
        fr.append((o, amp))
    WAVES.append(fr)

# ---------------- 衛星 ----------------
C_SAT = C_SPACE


def build_sat(root):
    """通用導航衛星（不像任何一家的型號）：隔熱毯方箱、對地面一叢螺旋天線、兩翼各兩片太陽能板、側面掛原子鐘讀數。單位：箱寬 1。"""
    PT = _craft.paint
    M = {"gold": X.foil_mat("g_gold", (.62, .28, .040), (.92, .56, .14), .15), "silver": X.foil_mat("g_silver", (.58, .58, .57), (.85, .85, .83), .18), "gap": PT("g_gap", (.010, .010, .012), .8),
         "ti": PT("g_ti", (.50, .51, .52), .30, 1, scale=5, grime=.10), "white": PT("g_white", (.74, .74, .72), .42, scale=6, grime=.12), "dark": PT("g_dark", (.030, .031, .035), .45, .3, scale=9),
         "cfrp": PT("g_cfrp", (.020, .021, .024), .38, .1, coat=.3, scale=12), "line": PT("g_line", (.10, .12, .17), .6, scale=9), "cu": PT("g_cu", (.80, .36, .14), .28, 1, scale=9, grime=.1)}
    a, b, h = .50, .46, .60; rng_ = random.Random(3)
    O = [(a - .05, b), (-a + .05, b), (-a, b - .05), (-a, -b + .05), (-a + .05, -b), (a - .05, -b), (a, -b + .05), (a, b - .05)]
    polys, big = [], []
    for i in range(8):
        p, q = O[i], O[(i + 1) % 8]; L_ = math.dist(p, q)
        for z0, z1 in ([(-h, h)] if L_ < .2 else [(-h, .05), (.05, h)]):
            poly = [(*p, z0), (*q, z0), (*q, z1), (*p, z1)]
            n = (Vector(poly[1]) - Vector(poly[0])).cross(Vector(poly[2]) - Vector(poly[1])).normalized()
            polys.append((poly, 1 if abs(n.y) > .9 and z0 > 0 else 0)); big.append((poly, n))
    top = [(*q, h) for q in O]
    polys.append((top, 0)); big.append((top, Vector((0, 0, 1))))
    X.blanket("g_mli", polys, [M["gold"], M["silver"]], root, step=.016, amp=.8, cell=.15, lift=.006, inset=.004, pillow=.016, seed=70, backing=M["gap"], calm=.75)
    X.tape("g_tape", big, .016, M["gold"], root, .009, 4)
    # 對地面：白色天線板＋12 支螺旋天線（內 4、外 8）
    block((0, 0, -h - .035), (1.16, 1.06, .07), [M["white"]], root, .014, BARE)
    _craft.rivets("g_riv", [((x, y, -h - .07), (0, 0, -1)) for x in np.linspace(-.52, .52, 9) for y in (-.48, .48)], .010, M["ti"], root, 8)
    for n, r_ in ((4, .155), (8, .385)):
        for q in range(n):
            t = math.tau * (q + .5) / n; e = B.empty("hx", root, (r_ * math.cos(t), r_ * math.sin(t), -h - .07), (0, 0, -1))
            _craft.finish(drum([(0, .070), (.018, .070), (.022, .034), (.36, .022), (.38, .012)], 24, [M["white"]], e), .003, None, 1)
            hx = [((.050 - .016 * u) * math.cos(math.tau * 5 * u + t), .03 + .33 * u, (.050 - .016 * u) * math.sin(math.tau * 5 * u + t)) for u in np.linspace(0, 1, 90)]
            B.tube("coil", hx, .0065, M["cu"], e, 6)
    # 頂面：介面環、小推進器、測控天線
    e = B.empty("ring", root, (0, 0, h), (0, 0, 1))
    _craft.finish(B.Bathysphere._ring(e, [(.012, .27), (.055, .27), (.055, .295), (.066, .295), (.066, .255), (.012, .255)], M["ti"], 72), .002, None, 2)
    for sx in (-1, 1):
        for sy in (-1, 1):
            g = B.empty("rcs", root, (sx * .40, sy * .36, h + .01), (sx * .3, sy * .3, 1)); _craft.finish(drum([(0, .018), (.03, .016), (.04, .011), (.10, .030)], 20, [M["ti"]], g), .002, None, 1)
    g = B.empty("ttc", root, (.30, -.05, h), (.15, -.2, 1)); drum([(0, .012), (.26, .012)], 12, [M["ti"]], g); _craft.finish(drum([(.26, .045), (.36, .030), (.37, .01)], 24, [M["white"]], g), .003, None, 1)
    # 兩翼
    wings = []
    for sx in (1, -1):
        sp = B.empty("spin", root, (sx * .50, 0, .05))
        if sx < 0:
            sp.rotation_euler = (0, 0, math.pi)
        w = B.empty("wing", sp); wings.append(w)
        _craft.finish(drum([(-.01, .080), (.05, .080), (.055, .055), (.12, .055)], 40, [M["ti"]], B.empty("sd", w, (0, 0, 0), (1, 0, 0))), .004, None, 2)
        for s in (-1, 1):
            bar((.10, s * .03, 0), (.40, s * .34, 0), .012, M["cfrp"], w, 12)
        x = .42
        for q in range(2):
            pw, ph = 1.02, .92
            block((x + pw / 2, 0, 0), (pw - .02, ph, .022), [M["cfrp"]], w, .003)
            X.cells("cells", 14, 12, pw - .07, ph - .06, B.empty("ce", w, (x + .035, 0, -.012), None), .0045, 11 + q + sx, M["line"])
            X.cells("cells", 14, 12, pw - .07, ph - .06, B.empty("cf", w, (x + .035, 0, .012), None), .0045, 21 + q + sx, M["line"])
            for y in (-.3, 0, .3):
                block((x + pw + .005, y, 0), (.05, .06, .034), [M["ti"]], w, .004)
            x += pw + .02
        for c in w.children:                # 對地球那面的電池要翻面
            if c.name.startswith("ce"):
                c.rotation_euler = (math.pi, 0, 0)
    # 原子鐘讀數：掛在正面的儀器盒
    ck = B.empty("clockbox", root, (0, -b - .14, .20)); ck.rotation_euler = (-.42, 0, 0)
    block((0, .02, 0), (1.02, .16, .34), [M["dark"]], ck, .018, BARE)
    block((0, -.065, 0), (.95, .02, .27), [S_GLASS], ck, .006)
    _craft.rivets("ckr", [((sx * .490, -.06, sz * .145), (0, -1, 0)) for sx in (-1, 1) for sz in (-1, 1)], .012, M["ti"], ck, 8)
    return wings, ck


def aim_sat(e, p, view=Vector((0, -1, .25)), scale=.62):
    """-Z 朝地心，-Y 儘量朝觀眾。"""
    z = p.normalized(); y = -(view - view.dot(z) * z).normalized(); x = y.cross(z)
    e.matrix_world = Matrix.Translation(p) @ Matrix((x, y, z)).transposed().to_4x4() @ Matrix.Scale(scale, 4)


SATS, WINGS = [], []
_root = grab(C_SPACE, B.empty, "sat0")
_w, CKBOX = grab(C_SPACE, build_sat, _root)


def clone(o, parent):
    c = o.copy(); C_SPACE.objects.link(c); c.parent = parent
    for ch in list(o.children):
        clone(ch, c)
    return c


SATS.append(_root); WINGS.append(_w)
for i in range(1, 4):
    c = clone(_root, None); SATS.append(c)
    WINGS.append([w for sp in c.children if sp.name.startswith("spin") for w in sp.children])
for e, p in zip(SATS, SATP):
    aim_sat(e, p, Vector((-.62 if p.x < 0 else .3, -1, .25)) if p.y < 0 else Vector((0, -1, .55)), .58 if p.y < 0 else .72)
STATS["sat_span"] = round(2 * (.5 + .42 + 2.06) * .62, 2)


# ---------------- 會跑的數字鐘：12 格，每格換網格 ----------------
SLOT = {":": .34, ".": .30}


def dig_clock(parent, loc, size, mat, coll):
    s0 = "12:00:00.000"; ws = [SLOT.get(c, .66) * size for c in s0]; x = -sum(ws) / 2; obs = []
    for c, w in zip(s0, ws):
        o = text(c, size, mat, (loc[0] + x + w / 2, loc[1], loc[2]), parent, coll, ext=.004 * size, bold=.014); obs.append(o); x += w
    dm = {c: text_me(c, size, mat, ext=.004 * size, bold=.014) for c in "0123456789"}

    def put(t):
        ms = round((12 * 3600 + t) * 1000); h_, r_ = divmod(ms, 3600000); m_, r_ = divmod(r_, 60000); s_, r_ = divmod(r_, 1000)
        for o, c in zip(obs, "%02d:%02d:%02d.%03d" % (h_, m_, s_, r_)):
            if c.isdigit():
                o.data = dm[c]
    return put, obs


SAT_CLK, _ = dig_clock(CKBOX, (0, -.082, 0), .125, WHITE, C_SPACE)


# ---------------- 地圖（自己畫的假城市，上下可以接） ----------------
def make_map(W=1024, H=2048):
    r = np.random.default_rng(5); y, x = np.mgrid[0:H, 0:W].astype("f"); cm = 10 / W                     # 10×20 公分
    x = (x / W - .5) * 10; y = y / H * 20
    im = np.zeros((H, W, 3), "f") + (.020, .030, .058)
    per = lambda d: np.abs((d + 10) % 20 - 10)

    def put(d, w, c):
        a = np.clip((w - d) / (1.6 * cm) + .5, 0, 1)[..., None]; im[:] = im * (1 - a) + np.array(c, "f") * a
    blk = np.floor((x + .35 * np.sin(y * math.tau / 20)) / 1.55) * 7 + np.floor(y / 1.6667)
    im *= (.82 + .5 * ((np.sin(blk * 12.9898) * 43758.5453) % 1))[..., None]
    put(np.maximum(np.abs(x - 3.0) - 1.35, per(y - 5.0) - 2.3), 0, (.018, .085, .050))
    put(np.maximum(np.abs(x + 3.4) - 1.0, per(y - 15.5) - 1.5), 0, (.018, .085, .050))
    riv = per(y - 11.2 - .55 * np.sin(x * .8) - .10 * x); put(riv, .62, (.012, .075, .190))
    st, av = (.055, .075, .125), (.115, .150, .235)
    for q in range(12):
        if q != 6:
            put(per(y - (q + .5) * 20 / 12), .055, st)
    for q in range(7):
        put(np.abs(x - (-4.65 + 1.55 * q) - .35 * np.sin(y * math.tau / 20) * (0 if q == 3 else 1)), .055, st)
    put(per(y - 3.0 - .32 * x), .12, av); put(per(y - 16.8 + .22 * x), .12, av)
    put(np.abs(x), .21, av); put(np.abs(x), .125, (.008, .120, .720))                                      # 正在走的路線
    px = np.ones((H, W, 4), "f"); px[..., :3] = im
    g = bpy.data.images.new("gps_map", W, H, float_buffer=True); g.colorspace_settings.name = "Non-Color"; g.pixels.foreach_set(px.ravel()); g.update()
    return g


MAPIMG = make_map()
SCROLL = []


def map_mat(name, plane, k_=1.0, fade=None, gain=1.0):
    """plane：物件座標的 (右, 上) 兩軸編號；k_＝每公分幾單位。fade＝(內, 外) 半徑：邊緣透明。"""
    k = S.Nodes(name); b = k.b; b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0
    sp = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Object"], sp.inputs[0])
    u, v = (k.math("DIVIDE", sp.outputs[q], k_) for q in plane); s = value(k); SCROLL.append(s)
    c = k.N.new("ShaderNodeCombineXYZ"); k.L.new(k.math("ADD", k.math("DIVIDE", u, 10.), .5), c.inputs[0]); k.L.new(k.math("ADD", k.math("DIVIDE", v, 20.), s), c.inputs[1])
    t = k.N.new("ShaderNodeTexImage"); t.image = MAPIMG; t.interpolation = "Cubic"; k.L.new(c.outputs[0], t.inputs[0])
    k.L.new(t.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = gain
    al = None
    if fade:
        al = value(k); rr = k.math("SQRT", k.math("ADD", k.math("MULTIPLY", u, u), k.math("MULTIPLY", v, v)))
        k.put(b.inputs["Alpha"], k.math("MULTIPLY", k.ramp(rr, fade[1], fade[0]), al)); k.m.surface_render_method = "BLENDED"
    return k.m, al


# ---------------- 手機（公分；螢幕朝 -Y） ----------------
def disc(name, r, y0, y1, m, parent, coll, loc=(0, 0, 0)):
    return solid(name, lambda bm: lathe(bm, [(0, y0), (r, y0), (r, y1), (0, y1)], 48, "Y"), m, 0, parent, coll, loc=loc)


def phone(tag, root, coll):
    solid(tag + "_body", rslab(0, 0, 3.72, 7.80, 1.02, .10, .92, 14), ALU, .10, root, coll, worn=False)
    solid(tag + "_btn", lambda bm: [box(bm, (3.70, .35, 2.2), (3.80, .65, 3.7))] + [box(bm, (-3.80, .35, z0), (-3.70, .65, z1)) for z0, z1 in ((3.0, 4.1), (1.6, 2.7), (4.8, 5.3))], ALU, .04, root, coll, worn=False)
    solid(tag + "_glass", rslab(0, 0, 3.62, 7.70, .94, 0, .12, 14), S_GLASS, 0, root, coll)
    disc(tag + "_cam", .19, -.08, -.05, S_GLASS, root, coll, (0, 0, 6.95))


# 手機釘在地球上：機身下面一根針，針尖＝圓要碰到的那一點
KP = .20                                   # 太空段：1 公分＝幾單位
PH = empty("phone_globe"); C_MAIN.objects.unlink(PH); C_SPACE.objects.link(PH)
PH.location = PIN + Vector((0, 0, .55))
TILT = math.radians(-24)
PB = empty("phone_globe_body", parent=PH); C_MAIN.objects.unlink(PB); C_SPACE.objects.link(PB)
PB.scale = (KP,) * 3; PB.rotation_euler = (TILT, 0, 0); PB.location = Vector((0, 0, 0)) + Matrix.Rotation(TILT, 3, "X") @ Vector((0, 0, 7.8 * KP))
phone("pg", PB, C_SPACE)
solid("pg_screen", rslab(0, 0, 3.40, 7.48, .76, -.04, -.005, 14), S_BG, 0, PB, C_SPACE)
PINM = _craft.paint("pinm", (.80, .13, .010), .30, .2, coat=.5, grime=.1, scale=2, micro=.02)
NEEDLE = solid("needle", lambda bm: lathe(bm, [(0, -.53), (.018, -.50), (.16, .02), (.17, .10), (.10, .16), (0, .16)], 40, "Z"), PINM, 0, PH, C_SPACE)

def halo_mat(name, col, gain=1.6):
    k = S.Nodes(name); b = k.b; b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0; a = value(k)
    b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = gain; k.L.new(a, b.inputs["Alpha"]); k.m.surface_render_method = "BLENDED"
    return k.m, a


HALO, HALO_A = halo_mat("halo", (.01, .16, 1.0), .9)


GR = {}


def group(name):
    e = empty(name, parent=PB); C_MAIN.objects.unlink(e); C_SPACE.objects.link(e); GR[name] = e
    return e


def scr(name, cx, cz, hw, hh, r_, m, g, y=-.09):
    return solid(name, rslab(cx, cz, hw, hh, r_, y, y + .03), m, 0, g, C_SPACE)


g = group("clk")
scr("c1", 0, 4.5, 3.1, 1.42, .45, S_CARD, g); scr("c2", 0, 1.35, 3.1, 1.42, .45, S_CARD, g)
text("SENT", .72, ORT, (-2.75, -.13, 5.22), g, C_SPACE, align="LEFT", ext=.006); HEARD_T = text("HEARD", .72, CYT, (-2.75, -.13, 2.07), g, C_SPACE, align="LEFT", ext=.006); NOW_T = text("NOW", .72, DIMT, (-2.75, -.13, 2.07), g, C_SPACE, align="LEFT", ext=.006)
SENT, SENT_O = dig_clock(g, (0, -.13, 4.02), .78, ORT, C_SPACE); HEARD, _ = dig_clock(g, (0, -.13, .87), .78, WHITE, C_SPACE)
LATE_T = [text("0.07 s", 1.72, WHITE, (0, -.13, -1.75), g, C_SPACE, ext=.006, bold=.02), text("late", .95, WHITE, (0, -.13, -3.25), g, C_SPACE, ext=.006)]
DIST_T = [text("21,000 km", 1.22, ORT, (0, -.13, -5.35), g, C_SPACE, ext=.006, bold=.02)]
g = group("ask")
ASKT = text("?", 9.0, ORT, (0, -.13, -.2), g, C_SPACE, ext=.006, bold=.012)
g = group("got"); disc("got_h", 2.6, -.08, -.06, HALO, g, C_SPACE); disc("got_w", 1.3, -.12, -.09, M_WHITE, g, C_SPACE); disc("got_b", .95, -.16, -.13, M_BLUE, g, C_SPACE)
g = group("dial")
text("MY CLOCK", .86, WHITE, (0, -.13, 5.2), g, C_SPACE, ext=.006)
disc("dface", 2.95, -.08, -.05, S_CARD, g, C_SPACE); solid("dring", lambda bm: [prism(bm, [(r_ * math.sin(t), r_ * math.cos(t)) for r_, t in ((3.05, a), (3.05, b_), (2.85, b_), (2.85, a))], -.12, -.06, "Y") for a, b_ in ((math.tau * q / 72, math.tau * (q + 1) / 72) for q in range(72))], DIMT, 0, g, C_SPACE)
solid("dtick", lambda bm: [prism(bm, [(r_ * math.sin(a + s * w / r_), r_ * math.cos(a + s * w / r_)) for r_, s in ((2.7, 1), (2.7, -1), (2.7 - l_, -1), (2.7 - l_, 1))], -.12, -.08, "Y") for a, w, l_ in ((math.tau * q / 12, .06 if q % 3 else .10, .30 if q % 3 else .5) for q in range(12))], WHITE, 0, g, C_SPACE)
WEDGE = []
for q in range(24):                        # 錯多少＝橘色扇形
    WEDGE.append(solid("wedge", lambda bm: prism(bm, [(0, 0), (2.3 * math.sin(math.radians(2.5 * q)), 2.3 * math.cos(math.radians(2.5 * q))), (2.3 * math.sin(math.radians(2.5 * q + 2.5)), 2.3 * math.cos(math.radians(2.5 * q + 2.5)))], -.125, -.115, "Y"), ORT, 0, g, C_SPACE))
solid("htrue", lambda bm: box(bm, (-.07, -.16, 0), (.07, -.13, 2.45)), CYT, 0, g, C_SPACE)
HAND = solid("hand", lambda bm: prism(bm, [(-.16, -.5), (.16, -.5), (.08, 2.45), (-.08, 2.45)], -.20, -.17, "Y"), WHITE, 0, g, C_SPACE); disc("hub", .26, -.24, -.17, WHITE, g, C_SPACE)
OFFT = text("clock off", 1.12, ORT, (0, -.13, -4.7), g, C_SPACE, ext=.006, bold=.02); OKT = text("fixed", 1.25, CYT, (0, -.13, -4.7), g, C_SPACE, ext=.006, bold=.02)


# 藍點（太空段和手機地圖共用同一個做法，比例 KP）
DOT_S = empty("dot_space"); C_MAIN.objects.unlink(DOT_S); C_SPACE.objects.link(DOT_S)
DOT_S.location = PIN * 1.0105; DOT_S.rotation_euler = (-math.pi / 2, 0, 0); DOT_S.scale = (KP,) * 3        # 面朝 +Z，上＝+Y
HS = disc("dot_h", 1.0, -.02, -.01, HALO, DOT_S, C_SPACE); disc("dot_w", .46, -.06, -.03, M_WHITE, DOT_S, C_SPACE); disc("dot_b", .33, -.10, -.07, M_BLUE, DOT_S, C_SPACE)
MAPM, MAP_A = map_mat("map_decal", (0, 1), KP, (4.0, 9.0))
DECAL = cap("mapdecal", RE * 1.0040, 11.5, MAPM, C_SPACE, 24, 72)

# 候選位置：在第一個圓上跑的橘點，和兩個交點的標記
CAND = grab(C_SPACE, S.mesh, "cand", *[(lambda b: ([v.co[:] for v in b.verts], [[v.index for v in f.verts] for f in b.faces]))(x) for x in [(lambda b: (bmesh.ops.create_icosphere(b, subdivisions=3, radius=.27), b)[1])(bmesh.new())]][0], ORT, None, rest=False)


def spot(name, p):
    e = empty(name); C_MAIN.objects.unlink(e); C_SPACE.objects.link(e)
    e.location = p * 1.012; e.rotation_euler = p.to_track_quat("Z", "Y").to_euler()
    o = solid(name + "_r", lambda bm: [prism(bm, [(r_ * math.cos(t), r_ * math.sin(t)) for r_, t in ((.42, a), (.42, b_), (.30, b_), (.30, a))], 0, .02, "Z") for a, b_ in ((math.tau * q / 48, math.tau * (q + 1) / 48) for q in range(48))], ORT, 0, e, C_SPACE)
    return e, o


SP0, SP1 = spot("spot0", PIN), spot("spot1", MIRROR)
QM = text("?", 1.5, ORT, (0, 0, 0), None, C_SPACE, ext=.03, bold=.02); QM.location = MIRROR + Vector((1.25, -.35, .15)); QM.rotation_euler = (math.radians(-22), 0, 0)
_ax = SATP[0].normalized(); _p0 = PIN.normalized() - PIN.normalized().dot(_ax) * _ax; _q0 = _ax.cross(_p0)


def on_ring(t):                            # 第一個圓上的點，t＝0 就是手機
    return (_ax * PIN.normalized().dot(_ax) + _p0 * math.cos(t) + _q0 * math.sin(t)) * RE * 1.012


NOX = solid("nox", lambda bm: [prism(bm, [(s * -.62 + a, -.62 + b_), (s * -.62 - a, -.62 - b_), (s * .62 - a, .62 - b_), (s * .62 + a, .62 + b_)], .03, .10, "Z") for s, a, b_ in ((1, .085, -.085), (-1, .085, .085))], emis("nox_m", (1.0, .03, .015), 2.2), 0, SP1[0], C_SPACE)
# 等長的線：衛星到圓上每一點都一樣遠，線的另一頭繞一圈就是那個圓
RODM = [halo_mat("rod%d" % i, (1.0, .24, .02) if i in (0, 4) else (.25, .62, 1.0), 2.2) for i in range(5)]
RODS = [solid("rodl%d" % i, lambda bm: lathe(bm, [(0, 0), (1, 0), (1, 1), (0, 1)], 10, "Z"), RODM[i][0], 0, None, C_SPACE) for i in range(5)]
for o in RODS:
    o.visible_shadow = False


def rod(i, a, b_, k, r_=.028):
    o = RODS[i]; o.hide_render = k < .01; RODM[i][1].default_value = k; d = b_ - a
    o.matrix_world = Matrix.Translation(a) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Diagonal((r_, r_, d.length, 1))


# ---------------- 車內（公分，搬到 x=3000） ----------------
CAR = empty("carroot"); C_MAIN.objects.unlink(CAR); C_CAR.objects.link(CAR); CO = Vector((3000, 0, 0)); CAR.location = CO
PC = empty("phone_car", parent=CAR); C_MAIN.objects.unlink(PC); C_CAR.objects.link(PC)
PC.rotation_euler = (math.radians(-7), 0, 0)
phone("pc", PC, C_CAR)
MAPP, _ = map_mat("map_phone", (0, 2))
solid("pc_screen", rslab(0, 0, 3.40, 7.48, .76, -.04, -.005, 14), MAPP, 0, PC, C_CAR)
UI = empty("ui_top", parent=PC); UIB = empty("ui_bot", parent=PC)
for e in (UI, UIB):
    C_MAIN.objects.unlink(e); C_CAR.objects.link(e)
solid("nav", rslab(0, 5.55, 3.12, 1.08, .55, -.10, -.06), S_BAR, 0, UI, C_CAR)
solid("navarrow", lambda bm: prism(bm, [(-2.30, 6.25), (-1.72, 5.55), (-2.10, 5.55), (-2.10, 4.85), (-2.50, 4.85), (-2.50, 5.55), (-2.88, 5.55)], -.14, -.11, "Y"), M_WHITE, 0, UI, C_CAR)
text("Go straight", .74, M_WHITE, (-1.35, -.13, 5.85), UI, C_CAR, align="LEFT", ext=.004); text("2 miles", .56, CYT, (-1.35, -.13, 5.05), UI, C_CAR, align="LEFT", ext=.004)
solid("eta", rslab(0, -6.25, 3.12, .80, .50, -.10, -.06), S_CARD, 0, UIB, C_CAR); text("12 min", .74, WHITE, (-2.70, -.13, -6.25), UIB, C_CAR, align="LEFT", ext=.004)
solid("endbtn", rslab(2.05, -6.25, .72, .44, .40, -.14, -.11), emis("redb", (.75, .03, .02), 1.0), 0, UIB, C_CAR); text("End", .50, M_WHITE, (2.05, -.17, -6.25), UIB, C_CAR, ext=.004)
DOT_C = empty("dot_car", (0, -.10, 0), PC); C_MAIN.objects.unlink(DOT_C); C_CAR.objects.link(DOT_C)
HALOC, HALOC_A = halo_mat("haloc", (.01, .16, 1.0), .9)
HC = disc("dot_h", 1.0, -.02, -.01, HALOC, DOT_C, C_CAR); disc("dot_w", .46, -.06, -.03, M_WHITE, DOT_C, C_CAR); disc("dot_b", .33, -.10, -.07, M_BLUE, DOT_C, C_CAR)
# 車架：夾臂、球頭、吸盤
DASH = _craft.paint("dash", (.040, .040, .046), .55, scale=.5, grime=.2, micro=.35)
STI = plastic("stitch", (.55, .20, .06), .6)
def car_parts():
    for sx in (-1, 1):
        block((sx * 3.98, .55, -1.2), (.36, 1.5, 2.6), [RUB], PC, .14); block((sx * 2.4, 1.45, -1.2), (3.4, .45, 1.1), [GUN2], PC, .12, BARE)
    for sx in (-1, 1):
        block((sx * 1.5, .45, -8.0), (.9, 1.6, .34), [RUB], PC, .12)
    block((0, 1.65, -2.4), (3.4, .9, 6.4), [GUN2], PC, .30, BARE)
    _craft.finish(drum([(1.9, 1.25), (2.4, 1.25), (2.6, 1.0), (3.0, 1.0)], 48, [RUB], PC), .06, None, 2)
    B.tube("arm", B.spline([(0, 3.0, -.3), (0, 6.5, -1.5), (0, 9.5, -5.5), (0, 10.5, -10.6)], 30), .62, GUN2, CAR, 24)
    _craft.finish(drum([(0, 3.6), (.5, 3.6), (1.0, 2.6), (1.8, 1.5), (2.2, 1.0)], 56, [RUB], B.empty("cup", CAR, (0, 10.6, -13.0), (0, 0, 1))), .08, None, 2)


grab(C_CAR, car_parts)


def dash_prof():                           # 儀表台：往前緩緩下降、靠駕駛這側圓弧收下去
    pts = [(-9.0, -40.0), (-7.0, -24.0), (-5.0, -18.0), (-2.0, -14.8), (2.5, -13.4), (12, -13.0), (30, -13.6), (52, -15.5), (70, -18.0), (74, -24.0), (74, -40.0)]
    return catmull([(0, a, b_) for a, b_ in pts], 6)


_dp = dash_prof(); _xs = np.linspace(-95, 95, 40)
grab(C_CAR, S.mesh, "dash", [(x, p.y, p.z - .0011 * x * x) for x in _xs for p in _dp], [(i * len(_dp) + j, i * len(_dp) + j + 1, (i + 1) * len(_dp) + j + 1, (i + 1) * len(_dp) + j) for i in range(39) for j in range(len(_dp) - 1)], DASH, CAR)
for y in (-1.2, -.5):                      # 縫線
    solid("stitch", lambda bm: [box(bm, (x, y - .07, -14.52 + (y + 1.2) * .35 - .0011 * x * x), (x + .62, y + .07, -14.38 + (y + 1.2) * .35 - .0011 * x * x)) for x in np.arange(-40, 40, .95)], STI, 0, CAR, C_CAR)
VENTM = _craft.paint("vent", (.03, .031, .035), .35, .3, coat=.2, scale=1.)
for cx in (-17, 17):                       # 兩側出風口
    solid("ventbox", ring_fill(6.2, 2.1, .8, .5, -7.6, -5.6), VENTM, .05, CAR, C_CAR, loc=(cx, 0, -20.6))

# 外面的城市：全部每 PER 公分重複一次，一圈剛好走整數個周期
GAP = 2400.0; PER = 5 * GAP; TRIP = 2 * PER
CITY = [empty("city%d" % q, parent=CAR) for q in range(3)]      # 三份：跑到周期尾端時遠處才不會突然冒出樓
for e in CITY:
    C_MAIN.objects.unlink(e); C_CAR.objects.link(e)


def build_city():
    k = S.Nodes("asphalt"); p = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    k.put(k.b.inputs["Base Color"], (.016, .017, .020)); k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, .004, 5, .6), .4, .62, .10, .42)); road = k.m
    k = S.Nodes("windows"); p = k.N.new("ShaderNodeTexCoord").outputs["Object"]; sp = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(p, sp.inputs[0])
    h_ = k.math("ADD", sp.outputs[0], sp.outputs[1])
    cu, cv = k.math("DIVIDE", h_, 210.), k.math("DIVIDE", sp.outputs[2], 330.)
    cc = k.N.new("ShaderNodeCombineXYZ"); k.L.new(k.math("FLOOR", cu), cc.inputs[0]); k.L.new(k.math("FLOOR", cv), cc.inputs[1])
    wn = k.N.new("ShaderNodeTexWhiteNoise"); k.L.new(cc.outputs[0], wn.inputs["Vector"])
    fu, fv = k.math("FRACT", cu), k.math("FRACT", cv)
    win = k.math("MULTIPLY", k.math("MULTIPLY", k.math("GREATER_THAN", fu, .22), k.math("LESS_THAN", fu, .80)), k.math("MULTIPLY", k.math("GREATER_THAN", fv, .28), k.math("LESS_THAN", fv, .80)))
    lit = k.math("MULTIPLY", win, k.math("GREATER_THAN", wn.outputs["Value"], .52))
    k.put(k.b.inputs["Base Color"], k.mix(win, (.045, .042, .050), (.01, .012, .018))); k.put(k.b.inputs["Roughness"], .5)
    k.put(k.b.inputs["Emission Color"], k.mix(k.ramp(wn.outputs["Color"], .2, .8), (1., .52, .20), (.80, .86, 1.))); k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", lit, 1.7)); bld = k.m
    lampm, pole = emis("lamp", (1.0, .58, .24), 26), plastic("pole", (.03, .03, .035), .5)
    shop = [emis("shop%d" % q, c, 5) for q, c in enumerate(((1., .25, .10), (.10, .65, 1.), (1., .62, .25), (.25, 1., .55), (1., .18, .45)))]
    paint_ = plastic("lane", (.62, .62, .58), .6); walk = plastic("walk", (.07, .07, .075), .8)
    r_ = random.Random(9); B_, lamps, poles, dash_, shops = [], [], [], [], [[] for _ in shop]
    for sx in (-1, 1):
        y = 0.0
        while y < PER - 300:
            w = min(PER - y, r_.choice((1300, 1700, 2100, 2600))); h = r_.choice((900, 1400, 2100, 3000)); x0 = 1080 + r_.choice((0, 0, 120))
            B_.append(((min(sx * x0, sx * (x0 + 1500)), y + 20, -120), (max(sx * x0, sx * (x0 + 1500)), y + w - 20, h)))
            for q in range(int(w // 650)):
                shops[r_.randrange(5)].append(((min(sx * (x0 - 14), sx * x0), y + 90 + 650 * q, 90), (max(sx * (x0 - 14), sx * x0), y + 90 + 650 * q + r_.uniform(260, 480), 90 + r_.uniform(60, 120))))
            y += w
        for q in range(5):
            y = GAP * (q + .5)
            poles += [((sx * 760 - 9, y - 9, -110), (sx * 760 + 9, y + 9, 640)), ((min(sx * 760, sx * 560), y - 6, 628), (max(sx * 760, sx * 560), y + 6, 640))]
            lamps.append(((sx * 590 - 46, y - 20, 608), (sx * 590 + 46, y + 20, 626)))
    for q in range(20):
        dash_ += [((x - 7, 600 * q, -109.4), (x + 7, 600 * q + 300, -109)) for x in (-180, 180)]
    obs = []
    for nm, fill, m in (("bld", B_, bld), ("lamp", lamps, lampm), ("pole", poles, pole), ("lane", dash_, paint_)) + tuple(("shop%d" % q, s_, m_) for q, (s_, m_) in enumerate(zip(shops, shop))):
        obs.append(solid(nm, lambda bm: [box(bm, lo, hi) for lo, hi in fill], m, 0, CITY[0], C_CAR))
    obs.append(solid("walk", lambda bm: [box(bm, (min(sx * 640, sx * 1200), 0, -112), (max(sx * 640, sx * 1200), PER, -92)) for sx in (-1, 1)], walk, 0, CITY[0], C_CAR))
    for o in obs:
        for e in CITY[1:]:
            c = o.copy(); C_CAR.objects.link(c); c.parent = e
    solid("road", lambda bm: box(bm, (-640, -400, -130), (640, 40000, -110)), road, 0, CAR, C_CAR)


build_city()


def make_car(name, col, back):
    e = empty(name, parent=CAR); C_MAIN.objects.unlink(e); C_CAR.objects.link(e); m = plastic(name + "_p", col, .22, .8); s = -1 if back else 1
    solid(name + "_b", lambda bm: [rbox(bm, 0, -62, 88, 34, 16, -210, 210, "Y"), rbox(bm, 0, -8, 68, 30, 20, -110, 100, "Y")], m, 4, e, C_CAR, worn=False)
    solid(name + "_g", lambda bm: [box(bm, (-56, -112, -24), (56, -110.5, 14)), box(bm, (-56, 100.5, -24), (56, 102, 14))], S_GLASS, 0, e, C_CAR)
    solid(name + "_t", lambda bm: [cylX(bm, sx * 86 - 11, sx * 86 + 11, 31, (y, -79), 32) for sx in (-1, 1) for y in (-130, 130)], RUB, 2, e, C_CAR, worn=False)
    solid(name + "_r", lambda bm: [rbox(bm, sx * 66, -52, 19, 7, 4, -213, -209, "Y") for sx in (-1, 1)], emis(name + "_l", (1., .025, .012) if back else (1., .92, .78), 9 if back else 30), 0, e, C_CAR)
    return e


LEAD = make_car("lead", (.16, .17, .19), True); ONC = [make_car("onc%d" % q, c, False) for q, c in enumerate(((.25, .03, .02), (.05, .09, .16), (.3, .3, .3)))]
# 天上那顆會變亮的星＝第一顆衛星
def star_mat():
    k = S.Nodes("star"); b = k.b; b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0; a = value(k)
    sp = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Object"], sp.inputs[0])
    x, z = k.math("ABSOLUTE", sp.outputs[0]), k.math("ABSOLUTE", sp.outputs[2]); r_ = k.math("SQRT", k.math("ADD", k.math("MULTIPLY", x, x), k.math("MULTIPLY", z, z)))
    core = k.ramp(r_, .075, .02); halo = k.math("MULTIPLY", k.math("POWER", k.ramp(r_, .60, 0), 3.0), .16)
    ray = lambda u, v: k.math("MULTIPLY", k.ramp(k.math("DIVIDE", u, k.math("MAXIMUM", k.math("SUBTRACT", 1.0, v), .02)), .045, .0), k.math("POWER", k.ramp(v, 1.0, .0), 2.0))
    k.put(b.inputs["Alpha"], k.math("MULTIPLY", k.math("MAXIMUM", k.math("MAXIMUM", core, halo), k.math("MAXIMUM", ray(x, z), ray(z, x))), a, True)); k.m.surface_render_method = "BLENDED"
    b.inputs["Emission Color"].default_value = (1.0, .80, .55, 1); b.inputs["Emission Strength"].default_value = 3.2
    return k.m, a


STAR, STAR_A = star_mat()
STARO = grab(C_CAR, S.mesh, "skystar", [(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1)], [(0, 1, 2, 3)], STAR, CAR, rest=False)
STAR2 = STARO.copy(); STAR2.parent = None; C_SPACE.objects.link(STAR2); STAR2.visible_shadow = STARO.visible_shadow = False      # 同一顆光點，剪接後縮進衛星裡


for m_ in bpy.data.materials:              # 電池片不要像鏡子
    if m_.name.startswith(("cells", "cf")):
        b_ = nodes_of(m_)[3]; b_.inputs["Coat Weight"].default_value = .06; b_.inputs["Coat Roughness"].default_value = .30; b_.inputs["Roughness"].default_value = .42; b_.inputs["Specular IOR Level"].default_value = .06
for o in C_SPACE.objects:                  # 箱子的影子會在太陽能板上切出一塊白三角
    if o.name.startswith(("g_mli", "g_tape")):
        o.visible_shadow = False

# ---------------- 光 ----------------
def sun_lamp(d, e, col, ang=.012):
    ld = bpy.data.lights.new("sun", "SUN"); ld.energy, ld.color, ld.angle = e, col, ang; o = bpy.data.objects.new("sun", ld); C_SPACE.objects.link(o)
    o.rotation_euler = Vector(d).to_track_quat("Z", "Y").to_euler()
    return o


sun_lamp(SUN, P.get("sun_e", 4.6), (1, .955, .89))
LP = []


def area(name, loc, aim, size, power, col, coll, root=None):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.color = col; ld.energy = P.get(name, power); ld.use_shadow_jitter = True
    ob = bpy.data.objects.new(name, ld); coll.objects.link(ob); ob.location = loc; ob.parent = root
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


area("ph_key", PIN + Vector((-3.2, -5.5, 5.0)), PIN + Vector((0, 0, 1.6)), 2.5, 130, (.90, .95, 1.0), C_SPACE)
area("ph_rim", PIN + Vector((4.0, 3.0, 4.0)), PIN + Vector((0, 0, 1.6)), 2.0, 420, (.62, .80, 1.0), C_SPACE)
area("sat_fill", SATP[0] + Vector((-.6, -4.5, -1.8)), SATP[0], 2.5, 70, (.62, .78, 1.0), C_SPACE).data.specular_factor = 0      # 不然太陽能板會照出燈的方塊
area("sat_key", SATP[0] + Vector((-2.4, -2.2, 4.2)), SATP[0], 3.5, 210, (1.0, .93, .82), C_SPACE)
area("car_key", (-34, -30, 34), (0, 2, -8), 22, 7000, (.50, .66, 1.0), C_CAR, CAR)
area("car_rim", (26, 26, 14), (0, 2, -6), 14, 6500, (1.0, .55, .24), C_CAR, CAR)
PASS = area("car_pass", (18, 0, 40), (0, 4, -8), 12, 1, (1.0, .60, .28), C_CAR, CAR)

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 60000; cam.data.clip_start = .05
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.use_dof = P.get("dof", True); cam.data.dof.focus_object = tgt; sc.camera = cam
V_ = Vector
S1, UP = SATP[0], Vector((0, 0, 1))
W0 = ((-4.4, -34.5, 4.6), (.2, 0, 1.0), 50)                     # 車內第 1 格
W1 = ((-3.7, -31.0, 3.2), (.2, 0, -.6), 50)
SEG_A = [(1, *W0), (26, (-3.5, -33.3, 4.4), (.15, 0, 1.2), 50), (38, (-1.2, -20, 9.5), (.1, 12, 18), 46), (48, (0, -2, 28), (0, 23, 135), 42), (61, (0, 6, 40), (0, 27, 166), 40)]
off = lambda p, d: tuple(p + Vector(d))
MID = S1.lerp(PIN, .52)
SEG_S = [(60, off(S1, (-9, -40, -9)), off(S1, (.7, 0, -.6)), 50), (74, off(S1, (-3.4, -10.5, 5.2)), off(S1, (.10, 0, -.25)), 50), (86, off(S1, (-.75, -3.7, 2.35)), off(S1, (-.13, -.2, -.02)), 50), (97, off(S1, (-.95, -4.0, 2.75)), off(S1, (-.10, -.1, -.15)), 50),
         (108, off(S1, (-.6, -10.6, 6.0)), off(S1, (1.9, 1.0, -1.7)), 50), (122, off(S1, (.4, -12.6, 6.9)), off(MID, (.1, 0, .1)), 50), (148, off(PIN, (.4, -9.0, 4.4)), off(PIN, (0, 0, 1.75)), 50), (188, off(PIN, (.2, -8.3, 4.0)), off(PIN, (0, 0, 1.72)), 50),
         (224, off(PIN, (-3.0, -30.0, 21.0)), (0, -1.0, 11.3), 50), (258, off(PIN, (-1.4, -30.0, 21.2)), (0, -1.5, 11.65), 50), (314, off(PIN, (1.4, -28.5, 20.6)), (0, -1.5, 11.9), 50),
         (338, off(PIN, (.8, -11.0, 9.6)), off(PIN, (0, -.2, 2.10)), 50), (350, off(PIN, (.4, -11.6, 9.9)), off(PIN, (0, -.2, 2.20)), 50), (366, off(PIN, (-1.6, -19.0, 12.6)), off(PIN, (-.75, -.2, 3.1)), 50), (390, off(PIN, (-1.4, -18.2, 12.3)), off(PIN, (-.75, -.2, 3.15)), 50), (408, off(PIN, (-1.2, -17.6, 12.0)), off(PIN, (-.70, -.2, 3.15)), 50), (416, off(PIN, (-1.0, -16.4, 11.8)), off(PIN, (-.55, -.2, 2.7)), 50),
         (425, off(PIN, (-.15, -4.4, 7.4)), off(PIN, (0, -.02, .15)), 50), (432, off(PIN, (0, -.18, 3.3)), off(PIN, (0, 0, .1)), 50)]
_r7 = Matrix.Rotation(math.radians(-7), 3, "X")
_ph = lambda d: tuple(_r7 @ Vector(d))
SEG_B = [(432, _ph((0, -16.5, .9)), (0, 0, 0), 50), (441, (-.6, -19.5, 1.2), (.02, 0, -.05), 50), (456, (-4.1, -32.6, 4.1), (.18, 0, .9), 50), (469, *W0)]


def curves(seg, a0=None, b1=None):
    xs = [s[0] for s in seg]; out = []
    for c in range(7):
        ys = [(list(s[1]) + list(s[2]) + [s[3]])[c] for s in seg]; m = pchip_slopes(xs, ys, end_zero=False)
        if a0 is not None:
            m[0] = a0[c]
        if b1 is not None:
            m[-1] = b1[c]
        out.append((ys, m))
    return xs, out


_v0 = [(b - a) / 26 for a, b in zip(list(W0[0]) + list(W0[1]) + [0], list(SEG_A[1][1]) + list(SEG_A[1][2]) + [0])]
CA, CS_, CB = curves(SEG_A, _v0), curves(SEG_S, [0] * 7), curves(SEG_B, None, _v0)


def pop(f, t, n=9):
    x = max(0.0, min(1.0, (f - t) / n))
    return 0.0 if x <= 0 else 1 + 1.9 * (x - 1) ** 3 + .9 * (x - 1) ** 2


COL_O, COL_C = (1.0, .24, .02), (.10, .50, 1.0)


def show(e, on):
    for c in [e] + list(e.children_recursive):
        c.hide_render = not on


def mix3(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


LIGHT = [False]                            # 正在渲染：動態模糊取子格時只動鏡頭和街景，不換網格、不開關物件（在渲染途中改這些，EEVEE 每一兩百格就閃退一次）


def place_cam(f, space):
    xs, cv = CS_ if space else CA if f < CUT1 else CB; base = Vector((0, 0, 0)) if space else CO
    v = [pchip_eval(xs, ys, ms, f) for ys, ms in cv]
    la, tt = Vector(v[0:3]) + base, Vector(v[3:6]) + base
    hk = P.get("shake", .0013) * (la - tt).length * (1 if f < 418 or f > CUT2 + 4 else 0 if f >= CUT2 - 4 else (428 - f) / 10)
    la = la + Vector((math.sin(math.tau * f / 117) + .5 * math.sin(math.tau * f / 52 + 1), 0, math.sin(math.tau * f / 78 + 4))) * hk
    cam.data.clip_start = .05 if space else (2.5 if f < 30 or f > CUT2 else .8); cam.data.clip_end = 2000 if space else 40000
    cam.location = la; tgt.location = tt; cam.data.lens = v[6]
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    if not space:
        cam.data.dof.focus_object = None; cam.data.dof.focus_distance = max(5.0, ((CO - la)).length) + (4000 * ramp(f, 36, 52) if f < CUT1 else 0)


def place_city(f):
    s = TRIP * (f - 1) / NF
    for q, c in enumerate(CITY):
        c.location = (0, (q * PER - s % PER), 0)
    LEAD.location = (0, 1500 + 60 * math.sin(math.tau * (f - 1) / NF), 0)
    for q, o in enumerate(ONC):
        sp_ = 34000.0; o.location = (-360, 9000 + 11300 * q - ((3 * sp_ * (f - 1) / NF + 2500) % sp_), 0); o.rotation_euler = (0, 0, 0)


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    if f >= NF + 1:
        f = NF + .999
    space = CUT1 <= f < CUT2
    if LIGHT[0]:
        if not space:
            place_city(f)
        return place_cam(f, space)
    C_SPACE.hide_render, C_CAR.hide_render = not space, space
    DUSK.default_value = 0.0 if space else 1.0; DUSK_S.default_value = 1 - .62 * ramp(f, 55.5, 60) if f < CUT1 else 1.0
    mp_ = ((f - 1) / NF) % 1.0
    for s in SCROLL:
        s.default_value = mp_ + .02
    puls = .5 + .5 * math.sin(math.tau * 12 * (f - 1) / NF)
    e = err(f)
    if space:
        EB.cl.rotation_euler.z = .0006 * f
        for i, ws in enumerate(WINGS):
            for w, s in zip(ws, (1, -1)):
                w.rotation_euler.x = s * (.55 + .10 * math.sin(f * .012 + i)) + (.0 if i < 2 else .25 * s)
        for i in (1, 2, 3):                # 其他三顆等到要用才從外面滑進來
            a_, b_ = ((0, 0), (220, 243), (254, 277), (338, 362))[i]; q = 1 - ramp(f, a_, b_); q = max(q, bump(f, 318, 332, 350, 364)) if i == 2 else q; SATS[i].location = SATP[i] * (1 + 1.1 * q); show(SATS[i], f > a_)
        for i in (0, 1):                   # 之後只看第三、第四顆，畫面邊緣不留半片太陽能板
            show(SATS[i], (i == 0 or f > 220) and f < 336)
        t = tau(f); SAT_CLK(t); HEARD(t); SENT(0)
        for i, (a, b) in enumerate(PULSE):
            u = (f - a) / (b - a); d = SLANT[i]
            for q, (o, amp) in enumerate(WAVES[i]):
                r_ = d * u - .85 * q
                k = (1.0, .28, .10)[q] * ramp(r_, .25, 1.2) * (1 - ramp(f, b - 5, b + 3)) * (.75 if i else 1) * (1 - ramp(f, 120, 131) if q and not i else 1)
                o.hide_render = k < .004 or r_ <= .05; o.scale = (max(.01, min(r_, d + 1.2)),) * 3; amp.default_value = k
            rr, aa, w, col = RINGS[i]
            rr.default_value = min(u, 1.0) * d + .85 * e * (1.0, .86, 1.0, .9)[i]
            on = ramp(min(u, 1.0) * d, 7.35, 8.4) if f > a else 0      # 球殼剛碰到地面時圓太小、線會糊成一團
            nxt = [PULSE[1][0], PULSE[2][0], ERR[0], FIX[0]][i]
            hot = 1 - ramp(f, nxt, nxt + 10)
            hot = max(hot, .0)
            snap = bump(f, FIX[1] - 3, FIX[1], FIX[1] + 3, FIX[1] + 12)
            col.default_value = (*mix3(mix3(COL_C, COL_O, hot), (.55, .80, 1.0), snap), 1)
            aa.default_value = on * (.80 + .45 * hot + .25 * snap) * (1 - ramp(f, 423, 431))
            close = ramp(f, 318, 342)
            w.default_value = (.085 - .035 * close) * (1.15 if hot > .5 else 1.0) * (1 - .30 * ramp(f, 414, 428))
        RINGS[5][0].default_value = (.50 + .14 * math.sin(f * .55)) * min(1, max(0, e) * 3) * ramp(f, ERR[0], ERR[0] + 8); RINGS[5][1].default_value = ramp(f, PULSE[3][1] - 2, PULSE[3][1] + 4)
        k = 1 - ramp(f, 61, 70); STAR2.hide_render = k < .01; STAR2.location = S1 + Vector((0, -.8, .1)); STAR2.scale = (2.7 * (.25 + .75 * k),) * 3; STAR2.rotation_euler = cam.rotation_euler; STAR2.rotation_euler.rotate_axis("X", -math.pi / 2); STAR_A.default_value = k
        rr, aa, w, col = RINGS[4]          # 對上的那一刻：藍色漣漪
        rr.default_value = 4.5 * ((f - FIX[1]) / 22) if f > FIX[1] else 0; aa.default_value = 1.2 * bump(f, FIX[1], FIX[1] + 2, FIX[1] + 4, FIX[1] + 20); w.default_value = .055; col.default_value = (.05, .30, 1.0, 1)
        # 手機螢幕
        show(GR["clk"], f < 204); show(GR["ask"], 204 <= f < 301); show(GR["got"], 301 <= f < 318); show(GR["dial"], f >= 318)
        for o in SENT_O:
            o.hide_render = not (f < 204 and f >= T_E)
        HEARD_T.hide_render = f >= 204 or f < T_H; NOW_T.hide_render = f >= T_H      # 還沒聽到之前只能寫「現在幾點」
        for o in LATE_T:
            s = pop(f, 154); o.scale = (max(.001, s),) * 3; o.hide_render = s < .01 or f >= 204
        for o in DIST_T:
            s = pop(f, 172); o.scale = (max(.001, s),) * 3; o.hide_render = s < .01 or f >= 204
        ASKT.scale = (1 + .06 * math.sin(f * .3),) * 3
        ang = 47 * e
        HAND.rotation_euler.y = math.radians(ang)
        for q, o in enumerate(WEDGE):
            o.hide_render = f < 318 or ang < 2.5 * (q + .6)
        OFFT.hide_render = f < ERR[0] + 6 or e < .12; OKT.hide_render = f < FIX[1] - 2
        s = 1 - ramp(f, 415, 424)
        s *= 1 + .42 * bump(f, 199, 214, 314, 334) + .30 * bump(f, 350, 364, 408, 420)
        PH.scale = (max(.001, s),) * 3; lift = 1.05 * bump(f, 318, 338, 408, 419); PH.location = PIN + Vector((0, 0, (.55 + lift) * s + .02)); NEEDLE.scale = (1, 1, (.55 + lift) / .53); show_ph = s > .02
        if not show_ph:
            show(PH, False)
        else:
            for o in PH.children_recursive:
                if o.name.startswith(("pg", "needle")):
                    o.hide_render = False
        s = pop(f, FIX[1] - 1); DOT_S.scale = (KP * max(.001, s),) * 3; show(DOT_S, s > .01); HS.scale = (1.75,) * 3
        HS.scale.y = 1; HALO_A.default_value = .30
        MAP_A.default_value = ramp(f, 419, 429); DECAL.hide_render = f < 418
        k = bump(f, 196, 204, 258, 266); CAND.hide_render = k < .01; CAND.scale = (max(.001, k),) * 3; CAND.location = on_ring(math.tau * ramp(f, 196, 270) * 1.0)
        rod(0, SATP[0] - SATP[0].normalized() * .45, CAND.location, .85 * k)
        for i in range(3):                 # 哪個圓是哪顆衛星的：淡淡一條線連到手機
            h_ = PULSE[i][1] if i else 264
            rod(i + 1, SATP[i] - SATP[i].normalized() * .45, PIN, .42 * bump(f, h_, h_ + 6, 308, 317), .020)
        rod(4, SATP[3] - SATP[3].normalized() * .45, PIN + Vector((0, 0, .1)), .9 * bump(f, PULSE[3][1] - 2, PULSE[3][1] + 3, 412, 418), .030)
        k0, k1 = bump(f, 264, 268, 318, 326), bump(f, 264, 268, 312, 320)
        for (e_, o), k in ((SP0, k0), (SP1, k1)):
            o.hide_render = k < .01; e_.scale = (max(.001, k * (1.15 + .25 * math.sin(f * .45))),) * 3
        s = pop(f, 299, 7) * (1 - ramp(f, 312, 320)); NOX.hide_render = s < .01; NOX.scale = (max(.001, s), max(.001, s), 1); SP1[0].rotation_euler.z = 0
        k = k1 * (1 - ramp(f, 298, 302)); QM.hide_render = k < .01; QM.scale = (max(.001, k),) * 3
        cam.data.dof.aperture_fstop = P.get("fstop_sp", .9)
        cam.data.dof.use_dof = False
    else:
        place_city(f); s = TRIP * (f - 1) / NF
        ph = (s % GAP) / GAP
        PASS.location = (24, 60 - 110 * ph, 40); PASS.data.energy = P.get("car_pass", 5200) * math.sin(math.pi * ph) ** 4
        h_ = 1.75 - .80 * ramp(f, 440, 464) if f >= CUT2 else .95 + .8 * ramp(f, 4, 44)      # 定位準了，藍圈縮小
        HC.scale = (h_, 1, h_); HALOC_A.default_value = .30
        u = (ramp(f, 437, 449) if f > 400 else 1.0)
        UI.location = (0, 0, 3.4 * (1 - u)); UIB.location = (0, 0, -2.4 * (1 - u))
        for e_ in (UI, UIB):
            show(e_, u > .55 and e_ is UI)          # 底欄會和字幕疊在一起，不顯示
            e_.scale = (1, 1, 1)
        k = ramp(f, 40, 50) * (1 + .75 * ramp(f, 50, 60)) if f < CUT1 else 0
        STARO.hide_render = k < .01; STARO.scale = (max(.001, k * (170 + 14 * math.sin(f * .9))),) * 3; STAR_A.default_value = min(1, k); STARO.location = (0, 760, 4500); STARO.rotation_euler = (math.radians(81), 0, 0)
        cam.data.dof.use_dof = P.get("dof", True); cam.data.dof.aperture_fstop = P.get("fstop_car", .16)
    place_cam(f, space)


def goto(f):
    sc.frame_set(int(f), subframe=f - int(f)); update(sc)


bpy.app.driver_namespace["goto"] = goto
bpy.app.handlers.frame_change_pre.clear()
bpy.app.handlers.frame_change_pre.append(update)

# ---------------- 渲染設定 ----------------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 24)), ("use_raytracing", P.get("raytrace", True)), ("shadow_resolution_scale", 1.0), ("use_gtao", True)):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
if P.get("mblur", P.get("blur", False)):
    r.use_motion_blur = True; r.motion_blur_shutter = P.get("shutter", 0.5 * 24 / P.get("out_fps", 24))
    try:
        sc.eevee.motion_blur_steps = P.get("mb_steps", 1)
    except Exception as ex:
        print("mb", ex)
r.resolution_x, r.resolution_y = P.get("w", 720), P.get("h", 1280)
r.resolution_percentage = P.get("pct", 100)
try:
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - Medium High Contrast")
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", 0.25)
if P.get("bloom", True):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); gl_ = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.5), ("Strength", 0.32), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0]); r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

STATS["slant_units"] = [round(x, 2) for x in SLANT]
STATS["km_from_late"] = round(LATE * 299792.458)
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "frames": NF, "cuts": [CUT1, CUT2]}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "gps.blend"))
r.image_settings.file_format = "PNG"
if P.get("anim"):   # 60 格輸出：handler 照小數格算，見 _smooth.py
    import _smooth
    for i, t in _smooth.out_times(F0, F1, 24, P.get("out_fps", 24)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        _smooth.goto(sc, t, lerp=False)
        update(sc)
        r.filepath = path; LIGHT[0] = True
        bpy.ops.render.render(write_still=True); LIGHT[0] = False
else:
    for fr in P.get("preview_frames", [NF - 20]):
        goto(fr)
        t0 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")
