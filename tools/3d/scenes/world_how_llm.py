"""AI 怎麼一次接一個字寫出答案（2026-12-24，頻道 B「How It Works 3D」，虛擬題，20 秒循環格式）。
真實情境：手機聊天畫面，問題剛送出，答案一塊一塊跳出來，停在空格。一次一件事：
  1 鑽進螢幕：每一塊字（token）裝進機架的一列，右邊的數字滾筒轉出一串數字（embedding 向量）
  2 橘色光管：前面的字把資訊送進最後一個字（attention；粗細＝權重），那一列的數字跟著改
  3 機架穿過一層一層的框，每過一層數字再改一次（layers）
  4 整面字牆＝所有可能的下一塊；五個候選字各得一個分數（softmax 機率），橘色框抽中一個
  5 抽中的字飛進空格，倒退回手機，答案多一塊；同樣的問題再問一次 → 接回第 1 格
對應：一塊牌子＝一個 token、一列滾筒＝它的向量、光管＝attention、框＝一層、長條＝機率。
簡化：真的向量有幾百到幾千個數字；模型也會讀問題那一句；數字和長條都是示意。單位約 cm，觀眾在 -Y。
用法：Blender -b --factory-startup -noaudio -P world_how_llm.py -- params.json outdir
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

ZC = 9.0                                   # 手機與隧道的中心高度
OR, CY = (1.0, 0.20, 0.008), (0.02, 0.42, 1.0)
WORDS = ["Cats", "love", "to", "chase", "mice"]
CAND = [("mice", 46), ("birds", 22), ("string", 12), ("lasers", 7), ("cars", 3)]     # 示意分數（%），長條照比例
R0, R1 = 12.0, 112.0                       # 機架起點、終點（y）
F_GO, F_BACK = (238, 304), (391, 414)
F_DIS, F_UNDIS = (61, 75), (414, 424)      # 螢幕像素化消失／回來
F_SCROLL = (453, 467)
F_FLIP = (428, 435)                       # 手機裡最後一塊翻成另一個候選字
GATES = [24 + 13 * k for k in range(5)]


def R(f):
    return R0 + (R1 - R0) * (ramp(f, *F_GO) - ramp(f, *F_BACK))


def cross(y):                              # 去程機架穿過某一層的格數
    a, b = F_GO
    for _ in range(30):
        m = (a + b) / 2
        a, b = (m, b) if R(m) < y else (a, m)
    return a


T_GATE = [cross(y) for y in GATES]
T_BACK = [min(range(F_BACK[0] * 10, F_BACK[1] * 10), key=lambda q: abs(R(q / 10) - y)) / 10 for y in GATES]
STATS["gate_frames"] = [round(t, 1) for t in T_GATE]


def bump(f, a, b, c, d):
    return ramp(f, a, b) * (1 - ramp(f, c, d))


# ---------------- 材質 ----------------
def emis(name, col, k):
    m = glow(name, col, k); b = nodes_of(m)[3]
    b.inputs["Specular IOR Level"].default_value = 0.0; b.inputs["Base Color"].default_value = (*[c * .3 for c in col], 1)
    return m


def strength(m):
    return nodes_of(m)[3].inputs["Emission Strength"]


BARE = metal("bare", (0.50, 0.52, 0.56), rough=(0.24, 0.4), brush=1, scratch=0, grime=.06)
GUN = _craft.paint("gun", (0.045, 0.055, 0.075), .42, .7, grime=.3, scale=.6, micro=.03)
GUN2 = _craft.paint("gun2", (0.085, 0.10, 0.13), .38, .75, grime=.25, scale=.8, micro=.03)
DARK = _craft.paint("dark", (0.012, 0.014, 0.02), .6, .2, grime=.2, scale=1, micro=.02)
DRUM = _craft.paint("drum", (0.030, 0.038, 0.055), .30, .5, coat=.3, grime=.08, scale=1.2, micro=.02)
RUB = plastic("rubber", (0.012, 0.012, 0.014), .6)
LED = emis("led", CY, 2.2)
LEDR = emis("led_rack", CY, 2.0)
LEDO = emis("led_o", OR, 2.5)
WHITE = emis("white", (0.92, 0.96, 1.0), 1.7)
DIMT = emis("dim_text", (0.35, 0.55, 0.8), .30)

DIS, FTIME = [], []


def dissolve(m, clip=False):
    """手機畫面的東西：一格一格像素消失（0/1，不用半透明）；clip＝捲動內容只留在標題列和輸入列之間。"""
    nt, N, L, b = nodes_of(m)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")

    def M(op, a, b_=None):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b_)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            elif v is not None:
                L.new(v, n.inputs[i])
        return n.outputs[0]
    g = N.new("ShaderNodeNewGeometry"); s = N.new("ShaderNodeSeparateXYZ"); L.new(g.outputs["Position"], s.inputs[0])
    c = N.new("ShaderNodeCombineXYZ")
    L.new(M("FLOOR", M("DIVIDE", s.outputs["X"], .36)), c.inputs[0]); L.new(M("FLOOR", M("DIVIDE", s.outputs["Z"], .36)), c.inputs[1])
    w = N.new("ShaderNodeTexWhiteNoise"); w.noise_dimensions = "3D"; L.new(c.outputs[0], w.inputs["Vector"])
    v = N.new("ShaderNodeValue"); v.outputs[0].default_value = -1.0; DIS.append(v)
    gone = M("LESS_THAN", w.outputs["Value"], v.outputs[0])
    edge = M("LESS_THAN", w.outputs["Value"], M("ADD", v.outputs[0], .10))
    if clip:
        gone = M("MAXIMUM", gone, M("MAXIMUM", M("GREATER_THAN", s.outputs["Z"], ZC + 5.95), M("LESS_THAN", s.outputs["Z"], ZC - 5.75)))
    e = N.new("ShaderNodeEmission"); e.inputs[0].default_value = (*CY, 1); e.inputs[1].default_value = 1.6
    m1 = N.new("ShaderNodeMixShader"); L.new(edge, m1.inputs[0]); L.new(b.outputs[0], m1.inputs[1]); L.new(e.outputs[0], m1.inputs[2])
    t = N.new("ShaderNodeBsdfTransparent")
    m2 = N.new("ShaderNodeMixShader"); L.new(gone, m2.inputs[0]); L.new(m1.outputs[0], m2.inputs[1]); L.new(t.outputs[0], m2.inputs[2])
    L.new(m2.outputs[0], out.inputs["Surface"])
    m.surface_render_method = "DITHERED"
    return m


S_BG = dissolve(emis("s_bg", (0.010, 0.016, 0.034), 1.0))
S_BAR = dissolve(emis("s_bar", (0.022, 0.034, 0.066), 1.0))
S_IN = dissolve(emis("s_in", (0.045, 0.065, 0.115), 1.0))
S_BLUE = dissolve(emis("s_blue", (0.03, 0.22, 0.85), 1.0), True)
S_SEND = dissolve(emis("s_send", (0.03, 0.22, 0.85), 1.0))
S_ANS = dissolve(emis("s_ans", (0.040, 0.058, 0.105), 1.0), True)
S_TXT = dissolve(emis("s_txt", (0.92, 0.96, 1.0), 1.5), True)
S_UI = dissolve(emis("s_ui", (0.55, 0.65, 0.8), .9))
S_BLANK = dissolve(emis("s_blank", OR, 1.8), True)
S_GLASS = dissolve(plastic("s_glass", (0.004, 0.004, 0.006), .08, .5))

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


# ---------------- 字牌（一塊＝一個 token）：手機裡是小籌碼，機架裡是金屬牌 ----------------
PW, PH = 2.74, 1.36


def make_plate(word, w=PW, h=PH, size=.80):
    e = empty("plate_" + word)
    pm = metal("pm_" + word, (0.035, 0.11, 0.23), rough=(.30, .38), brush=1, scratch=0, metallic=.45, grime=.03, scale=.5)
    nt, N, L, b = nodes_of(pm)
    src = b.inputs["Base Color"].links[0].from_socket
    hot = N.new("ShaderNodeMix"); hot.data_type = "RGBA"; hot.inputs[0].default_value = 0
    ca = [q for q in hot.inputs if q.type == "RGBA"]; L.new(src, ca[0]); ca[1].default_value = (*{"love": (.40, .062, .004), "to": (.19, .034, .005)}.get(word, (.75, .11, .004)), 1)
    L.new(next(q for q in hot.outputs if q.type == "RGBA"), b.inputs["Base Color"])
    b.inputs["Emission Color"].default_value = (1.0, .13, 0, 1); b.inputs["Emission Strength"].default_value = 0
    base = solid("plate_base_" + word, rslab(0, 0, w / 2, h / 2, .20, -.14, .14), GUN2, .035, e)
    face = solid("plate_face_" + word, rslab(0, 0, w / 2 - .10, h / 2 - .10, .14, -.21, -.10), pm, .025, e)
    bolts = _craft.rivets("bolt_" + word, [((sx * (w / 2 - .22), -.205, sz * (h / 2 - .22)), (0, -1, 0)) for sx in (-1, 1) for sz in (-1, 1)], .055, BARE, e)
    tm = emis("tm_" + word, (0.92, 0.96, 1.0), 1.7)
    t = text(word, size, tm, (0, -.24, 0), e, bold=.018)
    return dict(e=e, base=base, face=face, bolts=bolts, t=t, glow=b.inputs["Emission Strength"], hot=hot.inputs[0], word=word)


W = [make_plate(w) for w in WORDS]
ALT = text("birds", .80, bpy.data.materials["tm_mice"], (0, -.24, 0), W[4]["e"], bold=.018)

# ---------------- 機架（local：前面是 -Y，五列） ----------------
RACK = empty("rack")
C_RACK = bpy.data.collections.new("rack"); C_MAIN.children.link(C_RACK)
ZR = [3.4 - 1.7 * i for i in range(5)]
XP = -2.62
XD = [-.42 + .93 * j for j in range(5)]
solid("rk_back", lambda bm: box(bm, (-4.3, .95, -4.45), (4.3, 1.15, 4.45)), DARK, .03, RACK, C_RACK)
for sx in (-1, 1):
    solid("rk_side", lambda bm: box(bm, (sx * 4.44 - .20, -.75, -4.75), (sx * 4.44 + .20, 1.2, 4.75)), GUN2, .06, RACK, C_RACK)
    solid("rk_strip", lambda bm: box(bm, (sx * 4.44 - .035, -.80, -4.3), (sx * 4.44 + .035, -.72, 4.3)), LEDR, 0, RACK, C_RACK)
    _craft.rivets("rk_riv", [((sx * 4.44 + d, -.75, z)
                              , (0, -1, 0)) for z in [ZR[0] + .85 - 1.7 * k for k in range(6)] for d in (-.12, .12)], .05, BARE, RACK)
    for z in (4.1, -4.1):                  # 側輪：夾著隧道的導軌走
        solid("rk_arm", lambda bm: box(bm, (min(sx * 4.6, sx * 5.0), -.15, z - .28), (max(sx * 4.6, sx * 5.0), .35, z + .28)), GUN, .05, RACK, C_RACK)
        solid("rk_wheel", lambda bm: cylZ(bm, z - .16, z + .16, .30, (sx * 5.02, -.35)), BARE, .04, RACK, C_RACK, worn=False)
for k in range(6):
    z = ZR[0] + .85 - 1.7 * k
    solid("rk_bar", lambda bm: box(bm, (-4.25, -.58, z - .105), (4.25, 1.0, z + .105)), GUN2, .035, RACK, C_RACK)
    _craft.rivets("rk_barriv", [((x, -.58, z), (0, -1, 0)) for x in (-4.0, -2.62, -1.02, .05, .98, 1.91, 2.84, 3.9)], .035, BARE, RACK)
solid("rk_post", lambda bm: box(bm, (-1.12, -.50, -4.2), (-.96, .95, 4.2)), GUN2, .03, RACK, C_RACK)
for sx in (-1, 1):                         # 頂蓋、把手、後面的線
    solid("rk_foot", lambda bm: box(bm, (sx * 3.2 - .5, -.5, -5.0), (sx * 3.2 + .5, .9, -4.6)), GUN, .06, RACK, C_RACK)
    solid("rk_handle", lambda bm: tube(bm, catmull([(sx * 2.6 - .8, 0, 4.7), (sx * 2.6 - .75, -.05, 5.15), (sx * 2.6, -.05, 5.3), (sx * 2.6 + .75, -.05, 5.15), (sx * 2.6 + .8, 0, 4.7)], 8), .09, 14), BARE, 0, RACK, C_RACK)
solid("rk_cap", lambda bm: box(bm, (-4.3, -.6, 4.42), (4.3, 1.1, 4.74)), GUN, .06, RACK, C_RACK)
for q, (x, c) in enumerate(((-1.0, RUB), (-.6, RUB), (.7, RUB), (1.15, RUB))):
    solid("rk_cable", lambda bm: tube(bm, catmull([(x, .8, 4.6), (x * 1.1, 1.0, 5.3 + .15 * q), (x * 1.6, 1.8, 5.5 + .1 * q), (x * 2.2, 2.4, 4.4), (x * 2.4, 2.2, 1)], 10), .085, 10), c, 0, RACK, C_RACK)
for i, z in enumerate(ZR):                 # 空的字牌座：一圈發光框
    solid("bay_%d" % i, lambda bm: box(bm, (XP - PW / 2 + .02, .30, z - .66), (XP + PW / 2 - .02, .5, z + .66)), DARK, .03, RACK, C_RACK, worn=False)
BLANKM = emis("blank", OR, 0.0)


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


BLANK = solid("blank_ring", ring_fill(PW / 2 - .06, .62, .18, .07, -.05, .05), BLANKM, 0, RACK, C_RACK, loc=(XP, -.45, ZR[4]))

# 數字滾筒：六角柱，每面一個數字
DIGM = [emis("dig%d" % i, (0.75, 0.90, 1.0), 1.25) for i in range(5)]
DIGK = []
for m in DIGM:
    nt, N, L, b = nodes_of(m)
    g = N.new("ShaderNodeNewGeometry"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(g.outputs["Normal"], sp.inputs[0])
    mr = N.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
    for q, v in (("From Min", -.74), ("From Max", -.97), ("To Min", .0), ("To Max", 1.0)):
        mr.inputs[q].default_value = v
    L.new(sp.outputs["Y"], mr.inputs["Value"])
    mu = N.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; L.new(mr.outputs["Result"], mu.inputs[0]); L.new(mu.outputs[0], b.inputs["Emission Strength"])
    DIGK.append(mu.inputs[1])
DRUMS = []
for i in range(5):
    for j in range(5):
        ap = .60                                             # 中心到面的距離
        rr = ap / math.cos(math.pi / 6)

        def fill(bm):
            pts = [(rr * math.cos(math.radians(60 * k + 30)), rr * math.sin(math.radians(60 * k + 30))) for k in range(6)]   # 面法線在 60k，正面朝 -Y
            prism(bm, pts, -.40, .40, "X")
        d = solid("drum_%d_%d" % (i, j), fill, DRUM, .03, RACK, C_RACK)
        caps = plain("drumcap", lambda bm: [cylX(bm, a, b, .50, (0, 0), 28) for a, b in ((-.445, -.40), (.40, .445))], [BARE], d, coll=C_RACK)
        for k in range(6):
            v = rng.choice((-1, 1, 1)) * rng.randint(1, 29) / 10
            t = text("%.1f" % v if v > 0 else "\u2212%.1f" % -v, .45, DIGM[i], (0, 0, 0), d, C_RACK, bold=.012, ext=.008)
            a = math.radians(60 * k)
            t.matrix_local = Matrix.Rotation(a, 4, "X") @ Matrix.Translation((0, -(ap + .012), 0))
        DRUMS.append((d, i, j))


# 滾動事件：(格, 哪幾列, 幾面)
EV = [(90 + 7 * i, (i,), 5) for i in range(4)] + [(184, (3,), 3), (207, (3,), 3)] + [(t - 2, (0, 1, 2, 3), 2) for t in T_GATE] \
    + [(383, (4,), 4)] + [(t, (0, 1, 2, 3, 4), 2) for t in (394, 401, 408)]
DUR = {5: 26, 4: 18, 3: 17, 2: 9}


def roll(f, i, j):
    return sum(n * ramp(f, t + 1.6 * j, t + 1.6 * j + DUR[n]) for t, rows, n in EV if i in rows)


def drum_in(f, i):
    t = 88 + 7 * i if i < 4 else 381
    return ramp(f, t, t + 14)


# ---------------- attention 光管：前面的字 → 最後一個字 ----------------
BV = {}


def beam_mat(name):
    m = emis(name, OR, 1.0)
    nt, N, L, b = nodes_of(m); out = next(n for n in N if n.type == "OUTPUT_MATERIAL")

    def M(op, a, b_=0.0):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b_)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "u"
    g, tm = N.new("ShaderNodeValue"), N.new("ShaderNodeValue")
    fr = M("FRACT", M("SUBTRACT", M("MULTIPLY", at.outputs["Fac"], 2.0), tm.outputs[0]))
    pulse = M("POWER", M("SUBTRACT", 1.0, M("MULTIPLY", M("ABSOLUTE", M("SUBTRACT", fr, .5)), 2.0)), 4.0)
    L.new(M("ADD", .9, M("MULTIPLY", pulse, 3.2)), b.inputs["Emission Strength"])
    t = N.new("ShaderNodeBsdfTransparent"); mx = N.new("ShaderNodeMixShader")
    L.new(M("GREATER_THAN", at.outputs["Fac"], g.outputs[0]), mx.inputs[0]); L.new(b.outputs[0], mx.inputs[1]); L.new(t.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], out.inputs["Surface"]); m.surface_render_method = "DITHERED"
    BV[name] = (g.outputs[0], tm.outputs[0])
    return m


BEAMS = []
for i, (bul, rad, wgt) in enumerate(((1.55, .150, 1.0), (1.02, .085, .5), (.58, .045, .22))):
    x0, z0, z1 = XP - PW / 2 + .17, ZR[i], ZR[3] + .36 - .36 * i
    ctrl = [(x0, -.9, z0), (x0 - .35, -1.25, z0), (x0 - bul, -1.55, z0 - .55), (x0 - bul - .1, -1.6, (z0 + z1) / 2), (x0 - bul, -1.55, z1 + .5), (x0 - .35, -1.25, z1), (x0, -.9, z1)]
    pts = catmull(ctrl, 14); seg = 16
    ob = plain("beam_%d" % i, lambda bm: tube(bm, pts, rad, seg), [beam_mat("beam%d" % i)], RACK, coll=C_RACK)
    at = ob.data.attributes.new("u", "FLOAT", "POINT")
    P3 = [p for p in pts]
    for v in ob.data.vertices:
        at.data[v.index].value = min(range(len(P3)), key=lambda q: (P3[q] - v.co).length_squared) / (len(P3) - 1)
    for z in (z0, z1):                     # 插座
        solid("sock", lambda bm: lathe(bm, [(0, -.95), (rad + .05, -.95), (rad + .09, -.88), (rad + .09, -.78), (0, -.78)], 24, "Y", (x0, 0, z)), GUN2, 0, RACK, C_RACK, worn=False)
    BEAMS.append((ob, i, wgt))

# ---------------- 隧道：一個框＝一層 ----------------
C_HALL = bpy.data.collections.new("hall"); C_MAIN.children.link(C_HALL)
GI = (5.75, 9.1)
GLED, GNUM = [], []
for n, gy in enumerate(GATES):
    e = empty("gate%d" % n, (0, gy, ZC))
    hx, hz, bw = GI[0], GI[1], 2.6
    solid("g_core", lambda bm: [box(bm, (sx * (hx + bw / 2) - bw / 2, -.7, -hz - bw), (sx * (hx + bw / 2) + bw / 2, .7, hz + bw)) for sx in (-1, 1)]
          + [box(bm, (-hx, -.7, sz * (hz + bw / 2) - bw / 2), (hx, .7, sz * (hz + bw / 2) + bw / 2)) for sz in (-1, 1)], DARK, .08, e, C_HALL)
    pan, riv = [], []
    for sx in (-1, 1):
        for q in range(7):
            z0 = -hz - .2 + q * (2 * hz + .4) / 7; z1 = z0 + (2 * hz + .4) / 7 - .14
            pan.append(((sx * (hx + 1.3) - .95, -.86, z0), (sx * (hx + 1.3) + .95, -.66, z1)))
    for sz in (-1, 1):
        for q in range(5):
            x0 = -hx + .1 + q * (2 * hx - .2) / 5; x1 = x0 + (2 * hx - .2) / 5 - .14
            if not (sz == 1 and q == 2):
                pan.append(((x0, -.86, sz * (hz + 1.3) - .95), (x1, -.66, sz * (hz + 1.3) + .95)))
    for lo, hi in pan:
        riv += [((x, -.86, z), (0, -1, 0)) for x in (lo[0] + .16, hi[0] - .16) for z in (lo[2] + .16, hi[2] - .16)]
    solid("g_panels", lambda bm: [box(bm, lo, hi) for lo, hi in pan], GUN2, .04, e, C_HALL)
    _craft.rivets("g_riv", riv, .06, BARE, e, 8)
    lm = emis("gled%d" % n, CY, 2.2); GLED.append(lm)
    solid("g_led", lambda bm: [box(bm, (sx * (hx + .13) - .05, -.80, -hz + .4), (sx * (hx + .13) + .05, -.66, hz - .4)) for sx in (-1, 1)]
          + [box(bm, (-hx + .4, -.80, sz * (hz + .13) - .05), (hx - .4, -.66, sz * (hz + .13) + .05)) for sz in (-1, 1)], lm, 0, e, C_HALL)
    solid("g_label", lambda bm: box(bm, (-1.05, -.95, hz + .35), (1.05, -.66, hz + 2.25)), GUN, .05, e, C_HALL)
    GNUM.append((text(str(n + 1), 1.5, lm, (0, -.98, hz + 1.3), e, C_HALL), text(str(5 - n), 1.5, lm, (0, -.98, hz + 1.3), e, C_HALL)))
    solid("g_duct", lambda bm: [tube(bm, [(sx * (hx + 2.2), .4, sz * (hz + 2.1)), (sx * (hx + 2.2), 12.4, sz * (hz + 2.1))], .38, 18) for sx in (-1, 1) for sz in (-1, 1)], GUN, 0, e, C_HALL)
    solid("g_brk", lambda bm: [box(bm, (min(sx * 5.3, sx * 5.8), -.3, z - .2), (max(sx * 5.3, sx * 5.8), .3, z + .2)) for sx in (-1, 1) for z in (4.1, -4.1)], BARE, .04, e, C_HALL)
for sx in (-1, 1):
    for z in (4.1, -4.1):
        solid("rail", lambda bm: box(bm, (sx * 5.42 - .09, 6, ZC + z - .11), (sx * 5.42 + .09, 100, ZC + z + .11)), BARE, .02, None, C_HALL, worn=False)

# 隧道側壁、天花板、地板：一格一格的機櫃面板，有小燈
wp, wl_, wo = [], [], []
for q in range(6):
    y0 = 11.6 + 13 * q
    for sx in (-1, 1):
        for h in range(6):
            z0 = ZC - 9.0 + 3.05 * h; d = rng.choice((0, .18, .35))
            wp.append(((min(sx * (8.2 - d), sx * 9.2), y0, z0), (max(sx * (8.2 - d), sx * 9.2), y0 + 11.0, z0 + 2.85)))
            for u in range(rng.randint(1, 5)):
                x = sx * (8.2 - d)
                (wl_ if rng.random() < .8 else wo).append(((min(x, x - sx * .05), y0 + .8 + .5 * u, z0 + .5), (max(x, x - sx * .05), y0 + 1.1 + .5 * u, z0 + .62)))
    for sz in (-1, 1):
        for h in range(5):
            x0 = -7.6 + 3.05 * h; d = rng.choice((0, .2, .4))
            wp.append(((x0, y0, min(ZC + sz * (11.0 - d), ZC + sz * 12)), (x0 + 2.85, y0 + 11.0, max(ZC + sz * (11.0 - d), ZC + sz * 12))))
solid("tn_panels", lambda bm: [box(bm, lo, hi) for lo, hi in wp], GUN2, .06, None, C_HALL)
solid("tn_led", lambda bm: [box(bm, lo, hi) for lo, hi in wl_], LED, 0, None, C_HALL)
solid("tn_ledo", lambda bm: [box(bm, lo, hi) for lo, hi in wo], LEDO, 0, None, C_HALL)
HL = []
for y in (18, 31, 44, 57, 70, 83):         # 每一節頂上一盞工作燈
    ld = bpy.data.lights.new("bayl", "AREA"); ld.shape = "RECTANGLE"; ld.size, ld.size_y = 9, 1.2; ld.color = (.55, .75, 1.0); ld.energy = 420; ld.use_shadow_jitter = True
    ob = bpy.data.objects.new("bayl", ld); C_HALL.objects.link(ob); ob.location = (0, y, ZC + 10.2)

# ---------------- 字牆（所有可能的下一塊）與候選板 ----------------
VOC = "the of a and in is it cat dog run sky red sun map box sea ten far low sit go we you he she tree fish bird moon rock blue cold fast jump tail milk paw nap yarn ball leaf wind rain door lamp road ship song salt gold frog bee ant owl fox pen cup hat key".split()
C_WALL = bpy.data.collections.new("wall"); C_MAIN.children.link(C_WALL)
tiles, dots = [], []
for a in range(12):
    for b in range(44):
        x, z, y = -10.6 + 1.93 * a, ZC - 20 + .74 * b, 118 + rng.choice((0, 0, .12, .25, .4))
        tiles.append(((x - .90, y - .15, z - .31), (x + .90, y + .6, z + .31)))
        text(rng.choice(VOC), .42, DIMT, (x - .1, y - .18, z), None, C_WALL, ext=.004)
        dots.append(((x + .74, y - .20, z - .2), (x + .80, y - .13, z - .2 + .4 * rng.random() ** 3 + .03)))
solid("wall_tiles", lambda bm: [box(bm, lo, hi) for lo, hi in tiles], GUN, .03, None, C_WALL)
solid("wall_dots", lambda bm: [box(bm, lo, hi) for lo, hi in dots], LED, 0, None, C_WALL)

BOARD = empty("board", (0, R1, ZC))
ZB = [-6.55 - 1.42 * k for k in range(5)]
solid("bd_back", lambda bm: box(bm, (-4.5, .3, ZB[4] - 1.0), (4.5, .6, ZB[0] + 1.0)), DARK, .05, BOARD, C_WALL)
for sx in (-1, 1):
    solid("bd_side", lambda bm: box(bm, (sx * 4.55 - .16, -.75, ZB[4] - 1.1), (sx * 4.55 + .16, .7, ZB[0] + 1.1)), GUN2, .05, BOARD, C_WALL)
XB, LB = -1.15, 5.2 * .0165
BARS, CP = [], []
for k, (w, v) in enumerate(CAND):
    z = ZB[k]
    if k:
        p = make_plate(w, 2.7, 1.16, .74); p["e"].parent = BOARD; p["e"].location = (-2.85, -.35, z); CP.append(p)
    solid("bd_groove", lambda bm: box(bm, (XB, -.1, z - .5), (4.3, .32, z + .5)), GUN, .04, BOARD, C_WALL)
    solid("bd_tick", lambda bm: [box(bm, (XB + .52 * q - .015, -.16, z - .47), (XB + .52 * q + .015, -.09, z - (.36 if q % 5 else .28))) for q in range(1, 11)], BARE, 0, BOARD, C_WALL)
    bmtl = emis("bar%d" % k, CY, 1.4)
    b = solid("bar_%d" % k, lambda bm: rbox(bm, -.42, 0, .20, .27, .10, 0, 1, "X"), bmtl, 0, BOARD, C_WALL, loc=(XB, 0, z))
    cp = solid("barcap_%d" % k, lambda bm: rbox(bm, -.42, 0, .27, .35, .10, 0, .14, "X"), BARE, .03, BOARD, C_WALL, worn=False)
    pct = text("%d%%" % v, .46, WHITE, (0, 0, 0), BOARD, C_WALL, bold=.014)
    BARS.append((b, cp, v, z, bmtl, pct))
PICK = empty("picker", (0, 0, 0), BOARD)
PKM = _craft.paint("pick", (0.85, 0.16, 0.01), .32, .2, coat=.4, grime=.15, scale=1, micro=.02)
nodes_of(PKM)[3].inputs["Emission Color"].default_value = (*OR, 1)
solid("pk_ring", ring_fill(4.38, .71, .16, .11, -1.02, -.80), PKM, .025, PICK, C_WALL)
solid("pk_led", ring_fill(4.24, .57, .08, .03, -1.0, -.90), LEDO, 0, PICK, C_WALL)
for sx in (-1, 1):
    solid("pk_block", lambda bm: box(bm, (sx * 4.55 - .28, -1.05, -.36), (sx * 4.55 + .28, -.78, .36)), PKM, .05, PICK, C_WALL)
    _craft.rivets("pk_riv", [((sx * 4.55 + d, -1.05, z), (0, -1, 0)) for d in (-.15, .15) for z in (-.22, .22)], .05, BARE, PICK)

# ---------------- 手機與桌面 ----------------
C_PH = bpy.data.collections.new("phone"); C_ENV.children.link(C_PH)       # 螢幕前面（會像素消失）
C_DESK = bpy.data.collections.new("desk"); C_ENV.children.link(C_DESK)    # 機身與桌面（鑽進去就藏）
ALU = metal("alu", (0.30, 0.33, 0.40), rough=(.22, .32), brush=1, scratch=0, grime=.03)
PH_ = empty("phone_root", (0, 0, ZC))
solid("ph_body", rslab(0, 0, 3.72, 7.80, 1.02, .10, .92, 14), ALU, .10, PH_, C_DESK, worn=False)
solid("ph_btn", lambda bm: [box(bm, (3.70, .35, z0), (3.80, .65, z1)) for z0, z1 in ((2.2, 3.7),)] + [box(bm, (-3.80, .35, z0), (-3.70, .65, z1)) for z0, z1 in ((3.0, 4.1), (1.6, 2.7), (4.8, 5.3))], ALU, .04, PH_, C_DESK, worn=False)
solid("ph_glass", rslab(0, 0, 3.62, 7.70, .94, 0, .12, 14), S_GLASS, 0, PH_, C_PH)
solid("ph_screen", rslab(0, 0, 3.40, 7.48, .76, -.04, -.005, 14), S_BG, 0, PH_, C_PH)


def ui(name, cx, cz, hw, hh, r_, y0, y1, m, parent=PH_):
    return solid(name, rslab(cx, cz, hw, hh, r_, y0, y1), m, 0, parent, C_PH)


ui("hdr", 0, 6.62, 3.28, .80, .70, -.37, -.05, S_BAR)
ui("hdr2", 0, 6.2, 3.28, .38, .02, -.365, -.05, S_BAR)
ui("inbar", 0, -6.55, 3.28, .88, .70, -.42, -.05, S_BAR); ui("inbar2", 0, -5.95, 3.28, .28, .02, -.415, -.05, S_BAR)
ui("infield", -.45, -6.42, 2.45, .42, .40, -.50, -.44, S_IN); ui("send", 2.65, -6.42, .42, .42, .41, -.50, -.44, S_SEND)
ui("home", 0, -7.18, 1.0, .05, .045, -.50, -.44, S_UI)
text("Ask anything", .40, S_UI, (-2.55, -.53, -6.42), PH_, C_PH, align="LEFT", ext=.004)
text("Chat", .56, S_UI, (0, -.46, 6.35), PH_, C_PH, ext=.004)
text("9:41", .34, S_UI, (-2.35, -.46, 6.98), PH_, C_PH, ext=.004)
ui("batt", 2.45, 6.98, .28, .12, .05, -.47, -.44, S_UI); ui("cam_hole", 0, 7.02, .20, .20, .19, -.50, -.44, S_GLASS)
solid("arrow", lambda bm: prism(bm, [(2.65, -6.18), (2.86, -6.40), (2.71, -6.40), (2.71, -6.64), (2.59, -6.64), (2.59, -6.40), (2.44, -6.40)], -.55, -.52, "Y"), S_UI, 0, PH_, C_PH)

Q_TXT = "What do cats chase?"
qw = width(Q_TXT, .56) / 2 + .42
CHATS = []
for c in range(2):                          # 兩份對話：捲上去的舊的、捲進來的新的
    e = empty("chat%d" % c, (0, 0, 0), PH_)
    ui("q_bub", 3.05 - qw, 2.75, qw, .62, .42, -.12, -.06, S_BLUE, e)
    text(Q_TXT, .56, S_TXT, (3.05 - qw, -.15, 2.75), e, C_PH, ext=.004)
    ui("a_bub", -.30, -.45, 2.78, 1.78, .42, -.12, -.06, S_ANS, e)
    CHATS.append(e)
DOTS = [solid("dot", lambda bm: lathe(bm, [(0, -.17), (.13, -.17), (.13, -.14), (0, -.14)], 20, "Y"), S_TXT, 0, PH_, C_PH) for _ in range(3)]
CH, CS = 1.14, .84                          # 籌碼高度、字的縮放
CW = [width(w, .80) * CS + .46 for w in WORDS]
CX = [-2.86 + CW[0] / 2, -2.86 + CW[0] + .14 + CW[1] / 2, -2.86 + CW[0] + CW[1] + .28 + CW[2] / 2, -2.86 + CW[3] / 2, -2.86 + CW[3] + .14 + CW[4] / 2]
CZ = [.32, .32, .32, -1.16, -1.16]
STATS["chip_right"] = round(CX[2] + CW[2] / 2, 2)
PB = solid("ph_blank", ring_fill(CW[4] / 2, CH / 2, .2, .07, -.03, .03), S_BLANK, 0, PH_, C_PH)

wood = new_mat("wood"); nt, N, L, b = nodes_of(wood)
tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (.05, .55, .55); L.new(tc.outputs["Object"], mp.inputs["Vector"])
nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.2; nz.inputs["Detail"].default_value = 9; nz.inputs["Distortion"].default_value = .6; L.new(mp.outputs["Vector"], nz.inputs["Vector"])
cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.elements[0].position = .34; cr.color_ramp.elements[0].color = (.055, .022, .010, 1); cr.color_ramp.elements[1].position = .68; cr.color_ramp.elements[1].color = (.21, .095, .042, 1)
L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .36
solid("desk", lambda bm: box(bm, (-30, -16, -.8), (30, 16, 0)), wood, .12, None, C_DESK, worn=False)
solid("dock", lambda bm: rbox(bm, 0, 1.2, 3.0, 2.6, 1.0, 0, .55), ALU, .10, None, C_DESK, worn=False)
solid("dock_lip", lambda bm: box(bm, (-2.4, -.75, .50), (2.4, -.45, 1.75)), ALU, .10, None, C_DESK, worn=False)
solid("dock_back", lambda bm: rbox(bm, 0, 5.0, 1.7, 4.8, .8, 1.02, 1.5, "Y"), ALU, .10, None, C_DESK, worn=False)
CER = plastic("ceramic", (0.62, 0.17, 0.07), .25, .6)
solid("mug", lambda bm: lathe(bm, [(0, 0), (1.7, 0), (2.0, .3), (2.1, 4.6), (1.98, 4.7), (1.86, 4.6), (1.8, .6), (0, .5)], 56, "Z", (8.2, 7.5, 0)), CER, 0, None, C_DESK)
solid("mug_h", lambda bm: tube(bm, catmull([(10.1, 7.5, 3.9), (11.4, 7.5, 3.8), (11.6, 7.5, 2.4), (10.1, 7.5, 1.1)], 10), .30, 18), CER, 0, None, C_DESK)
solid("coffee", lambda bm: cylZ(bm, 3.9, 4.0, 1.84, (8.2, 7.5)), plastic("coffee", (.03, .012, .005), .1), 0, None, C_DESK)
PAGE = plastic("page", (.55, .50, .40), .8)
for q, (col, w_) in enumerate((((.02, .10, .16), 4.6), ((.42, .06, .04), 4.2), ((.45, .30, .06), 3.8))):
    z0 = 1.15 * q; cx = -9.0 + .25 * q
    solid("book", lambda bm: [box(bm, (cx - w_, 5, z0), (cx + w_, 12, z0 + .12)), box(bm, (cx - w_, 5, z0 + 1.0), (cx + w_, 12, z0 + 1.12)), box(bm, (cx + w_ - .15, 5, z0), (cx + w_, 12, z0 + 1.12))], plastic("bk%d" % q, col, .5), .04, None, C_DESK, worn=False)
    solid("pages", lambda bm: box(bm, (cx - w_ + .2, 5.2, z0 + .13), (cx + w_ - .16, 11.8, z0 + .99)), PAGE, 0, None, C_DESK)
solid("pot", lambda bm: lathe(bm, [(0, 0), (1.3, 0), (1.75, 2.5), (1.9, 2.5), (1.9, 2.9), (1.6, 2.9), (1.5, 2.4), (0, 2.4)], 48, "Z", (-9.2, 8.6, 3.46)), plastic("pot", (.50, .47, .43), .6), 0, None, C_DESK)
LEAF = plastic("leaf", (.035, .16, .05), .42, .2)


def leaves(bm):
    for q in range(17):
        a, ln, up = q * 2.4, 3.2 + 1.8 * rng.random(), .9 + 1.6 * rng.random()
        d = Vector((math.cos(a), math.sin(a), 0)); s = Vector((-d.y, d.x, 0)); prev = None
        for k in range(9):
            t = k / 8
            c = Vector((-9.2, 8.6, 5.9)) + d * ln * t * (.5 + .4 * t) + Vector((0, 0, 1)) * (up * 2.2 * t - 1.9 * t * t * up)
            wd = .62 * math.sin(math.pi * min(1, .08 + t * .95)) ** .8 + .02
            row = [bm.verts.new(c - s * wd + Vector((0, 0, .12))), bm.verts.new(c), bm.verts.new(c + s * wd + Vector((0, 0, .12)))]
            if prev:
                for z in (0, 1):
                    bm.faces.new((prev[z], prev[z + 1], row[z + 1], row[z]))
            prev = row


solid("leaves", leaves, LEAF, 0, None, C_DESK)
solid("room", lambda bm: box(bm, (-60, 70, -20), (60, 71, 60)), plastic("roomw", (.05, .07, .11), .9), 0, None, C_DESK)
for q in range(46):
    c_ = rng.choice(((1.0, .55, .20), (1.0, .70, .40), (.35, .60, 1.0), (1.0, .32, .12)))
    solid("bokeh", lambda bm: bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rng.uniform(.25, .5)), emis("bk_%d" % q, c_, rng.uniform(4, 11)), 0, None, C_DESK, loc=(rng.uniform(-22, 22), rng.uniform(48, 66), rng.uniform(4, 34)))

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.42, 0.55, 0.80, 1)
wn, wl = world.node_tree.nodes, world.node_tree.links     # 鏡頭直接看到的背景＝近黑，只拿環境光來補光
bk = wn.new("ShaderNodeBackground"); bk.inputs[0].default_value = (.0015, .003, .007, 1)
wm = wn.new("ShaderNodeMixShader"); wl.new(wn.new("ShaderNodeLightPath").outputs["Is Camera Ray"], wm.inputs[0])
wl.new(bg.outputs[0], wm.inputs[1]); wl.new(bk.outputs[0], wm.inputs[2])
wl.new(wm.outputs[0], next(n for n in wn if n.type == "OUTPUT_WORLD").inputs[0])
L_IN, L_OUT = empty("lin"), empty("lout")
LIGHTS = []


def area(name, loc, aim, size, power, col, root):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc; ob.parent = root
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    ld.use_shadow_jitter = True
    LIGHTS.append((ob, P.get(name, power), root is L_IN)); stat("lights")


area("in_key", (-9, -15, 9), (0, 0, 0), 5, 3000, (.92, .96, 1.0), L_IN)
area("in_fill", (9, -17, -3), (0, 0, -1), 9, 1700, (.60, .78, 1.0), L_IN)
area("in_rim", (6, 7, 8), (0, 0, 0), 9, 1700, (1.0, .62, .32), L_IN)
area("in_low", (-7, -13, -13), (0, 0, -9), 6, 1500, (.80, .90, 1.0), L_IN)
area("out_key", (-16, -12, 22), (0, 0, 8), 6, 5200, (1.0, .74, .46), L_OUT)
area("out_fill", (16, -18, 12), (0, 0, 7), 12, 1500, (.50, .68, 1.0), L_OUT)
area("out_rim", (12, 14, 20), (0, 0, 8), 6, 4200, (1.0, .60, .30), L_OUT)

for nm, loc, en in (("bd_l1", (-6, R1 - 11, ZC - 3), 750), ("bd_l2", (7, R1 - 12, ZC - 12), 450)):     # 候選板自己的燈：遠遠過來就看得到
    ld = bpy.data.lights.new(nm, "AREA"); ld.size = 6; ld.color = (.85, .93, 1.0); ld.energy = en; ld.use_shadow_jitter = True
    ob = bpy.data.objects.new(nm, ld); C_WALL.objects.link(ob); ob.location = loc
    ob.rotation_euler = (Vector((0, R1, ZC - 9)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

# ---------------- 相機：y 相對機架 R(f)；手機螢幕在 -12 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 400; cam.data.clip_start = 1.0
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
WIDE = ((-7.0, -39.5, 2.2), (0, -12, -.2), 50)
SHOTS = [(1, *WIDE), (38, (-4.6, -35.5, 1.2), (-.1, -12, -.35), 50), (63, (-.9, -23.9, -.2), (-.75, -11, -.3), 50), (84, (.6, -24.6, .5), (0, 0, .1), 50),
         (122, (6.0, -21.8, 2.6), (.35, 0, .35), 50), (150, (1.5, -23.0, 1.6), (-.3, 0, .3), 50), (186, (-7.6, -24.0, 1.4), (-.72, 0, .35), 50), (226, (-9.4, -22.8, .2), (-.72, 0, .3), 50), (252, (-4.0, -27.2, .4), (-.78, 0, 0), 50), (280, (-2.2, -27.0, .2), (-.70, 0, -.1), 50),
         (300, (1.0, -24.4, -.6), (0, 0, -.6), 50), (326, (2.8, -24.0, -6.7), (0, 0, -7.05), 50), (350, (-1.8, -23.6, -7.6), (0, 0, -7.2), 50),
         (372, (-3.4, -23.6, -7.0), (-.1, 0, -6.9), 50), (392, (-1.0, -24.4, -.6), (0, 0, -.5), 50), (420, (-.5, -23.8, 0), (-.7, -9.0, -.3), 50), (431, (1.6, -29.5, .7), (-.35, -12, -.25), 50),
         (446, (5.6, -37.5, 1.6), (0, -12, -.2), 50), (NF + 1, *WIDE)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    ms_ = pchip_slopes(_SX, ys, end_zero=False)
    ms_[0] = ms_[-1] = .5 * ((ys[1] - ys[0]) / (_SX[1] - _SX[0]) + (ys[-1] - ys[-2]) / (_SX[-1] - _SX[-2]))      # 循環：頭尾同速
    CURVES.append((ys, ms_))


def mixc(a, b_, t):
    return [x + (y - x) * t for x, y in zip(a, b_)]


def pop(f, t):                             # 跳出來：過頭一點點再回來
    x = max(0.0, min(1.0, (f - t) / 9))
    return 0.0 if x <= 0 else 1 + 1.9 * (x - 1) ** 3 + .9 * (x - 1) ** 2


T_CHIP = [7, 14, 21, 28]
F_IN = (67, 86)
F_OUT = (409, 420)
ATT = lambda f: bump(f, 158, 172, 226, 236)


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    y = R(f)
    inside = 62 <= f <= 423
    C_DESK.hide_render = inside
    C_RACK.hide_render = C_HALL.hide_render = C_WALL.hide_render = not (60 <= f <= 425)
    k = ramp(f, *F_DIS) * (1 - ramp(f, *F_UNDIS))
    C_PH.hide_render = k >= .999
    for v in DIS:
        v.outputs[0].default_value = -1.0 if k <= 0 else -.1 + 1.12 * k
    for ob, pw, isin in LIGHTS:
        ob.data.energy = pw * (1 if isin == inside else 0)
    bg.inputs["Strength"].default_value = .10 if inside else .20
    L_IN.location = (0, y, ZC); RACK.location = (0, y, ZC)
    # 對話捲動
    s = 11.6 * ramp(f, *F_SCROLL)
    CHATS[0].location.z = s; CHATS[1].location.z = s - 11.6
    CHATS[1].hide_render = s <= 0
    dk = max(1 - ramp(f, 4, 9), ramp(f, 461, 466))
    for q, d in enumerate(DOTS):
        d.location = (-2.35 + .48 * q, 0, .32 + .13 * math.sin(math.tau * (f / 18 - q * .16)) + (min(0, s - 11.6) if f > 400 else 0)); d.scale = (max(.001, dk), 1, max(.001, dk)); d.hide_render = dk < .01
    pk = bump(f, 33, 39, 72, 76)
    PB.location = (CX[4], -.18, CZ[4]); PB.hide_render = pk < .01 or f > 100; PB.scale = (max(.01, pk),) * 3
    # 字牌：手機籌碼 ↔ 機架／候選板
    for i, p in enumerate(W):
        d = i * 1.5
        a = ramp(f, F_IN[0] + d, F_IN[1] + d) * (1 - ramp(f, F_OUT[0] + .5 * i, F_OUT[1] + .5 * i))
        ph = Vector((CX[i], -.24, ZC + CZ[i] + s)); hall = Vector((XP, y - .72, ZC + ZR[i])); hs = 1.0
        g = 0.0
        if i == 4:
            t = ramp(f, 371, 389)
            b0 = Vector((-2.85, R1 - .35, ZC + ZB[0]))
            hall = b0.lerp(hall, t) + Vector((0, -3.2 * math.sin(math.pi * t), 0)); hs = .985
            if f < 400:
                a = 1.0
            g = .55 * bump(f, 366, 371, 392, 404)
        pop_ = pop(f, T_CHIP[i]) if i < 4 else (1.0 if f > 290 else 0.0)
        lift = .5 * math.sin(math.pi * a) if i < 4 else 0
        p["e"].location = ph.lerp(hall, a) + Vector((0, -lift, 0))
        sx = CW[i] / PW + (hs - CW[i] / PW) * a; sz = CH / PH + (hs - CH / PH) * a; sy = .42 + .58 * a; st = CS + (hs - CS) * a
        gone = pop_ < .01 or (a < .5 and s > 0 and CZ[i] + s > 6.4)
        for o in (p["base"], p["face"], p["bolts"], p["t"]):
            o.hide_render = gone
        pp = max(.001, pop_)
        p["base"].scale = p["face"].scale = (sx * pp, sy, sz * pp); p["bolts"].scale = (sx * pp, sy, sz * pp); p["bolts"].hide_render = gone or a < .3
        p["t"].scale = (st * pp, 1, st * pp); p["t"].location.y = -.24 * sy - .01
        att = ATT(f); fl = max(bump(f, t - 3, t, t + 1, t + 6) for t in T_GATE)
        if i < 3:
            g = (.34, .15, .06)[i] * max(att, .7 * fl)
        elif i == 3:
            g = .42 * max(ramp(f, 180, 192) * att, fl)
        if i == 4:
            fx = (f - F_FLIP[0]) / (F_FLIP[1] - F_FLIP[0]); fx = ss(fx)
            fl_ = max(.02, abs(math.cos(math.pi * fx))); alt = fx > .5
            for o in (p["base"], p["face"], p["t"]):
                o.scale.z *= fl_
            ALT.scale = p["t"].scale; ALT.location = p["t"].location
            ALT.hide_render = gone or not alt; p["t"].hide_render = gone or alt
            g = max(g, .42 * bump(f, 427, 431, 450, 458))
        p["glow"].default_value = .5 * g; p["hot"].default_value = min(1, g * (5 if i > 2 or i == 0 else 13 if i == 1 else 32))
    # 數字滾筒
    for d, i, j in DRUMS:
        q = drum_in(f, i); d.hide_render = q < .01
        for c in d.children:
            c.hide_render = q < .01
        d.location = (XD[j], 1.55 - 1.45 * q + .12, ZR[i]); d.rotation_euler = (math.radians(-60 * roll(f, i, j)), 0, 0)
    for i, m in enumerate(DIGM):
        att = ramp(f, 184, 196) * (1 - ramp(f, 246, 256)) if i == 3 else 0
        fl = max(bump(f, t - 3, t, t + 2, t + 8) for t in T_GATE)
        h = max(att, .75 * fl, .9 * bump(f, 384, 392, 400, 410) if i == 4 else 0)
        nodes_of(m)[3].inputs["Emission Color"].default_value = (*mixc((.75, .90, 1.0), (1.0, .42, .08), h), 1)
        DIGK[i].default_value = (1.35 + .9 * h) * ramp(f, (88 + 7 * i if i < 4 else 381) + 6, (88 + 7 * i if i < 4 else 381) + 15)
    strength(BLANKM).default_value = (.9 + .6 * math.sin(f * .30)) * (1 - ramp(f, 384, 389)) + .02; BLANK.hide_render = f > 389
    # 光管
    for ob, i, w in BEAMS:
        g_, tm = BV["beam%d" % i]
        a = max(ramp(f, 160 + 5 * i, 182 + 5 * i) * (1 - ramp(f, 230, 236)), max(1.0 if t - 4 < f < t + 5 else 0.0 for t in T_GATE))
        g_.default_value = a * 1.01 - .005; tm.default_value = f * .045; ob.hide_render = a < .01
    for q, (a_, b_) in enumerate(GNUM):    # 第二次跑：只亮剛經過的那一層（後面的門若也亮，看起來像倒數）
        a_.hide_render = f > 390
        b_.hide_render = not (T_BACK[q] - 3 <= f < (T_BACK[q - 1] - 3 if q else 999))
    for m, t, t2 in zip(GLED, T_GATE, T_BACK):
        h = max(bump(f, t - 6, t - 1, t + 4, t + 10), bump(f, t2 - 3, t2, t2 + 2, t2 + 6))
        nodes_of(m)[3].inputs["Emission Color"].default_value = (*(CY if h < .5 else OR), 1); strength(m).default_value = 2.0 * (1 - 2 * h) if h < .5 else 4.2 * (2 * h - 1)     # 藍直接混橘會變粉紅，先暗下來再換色
    # 分數長條與抽選框
    for q, (b_, cp, v, z, m, pc) in enumerate(BARS):
        g = ramp(f, 312 + 3 * q, 338 + 3 * q)
        ln = max(.02, LB * v * g)
        b_.scale = (ln, 1, 1); cp.location = (XB + ln, 0, z); pc.location = (XB + ln + .78, -.45, z); pc.hide_render = g < .05
        if q == 0:                         # 抽中之前每一條都一樣是藍色
            for ch, c1 in (("Emission Color", (1.0, .13, 0.0)), ("Base Color", (.80, .12, .004))):
                nodes_of(m)[3].inputs[ch].default_value = (*mixc(CY, c1, ramp(f, 366, 371)), 1)
        strength(m).default_value = 1.3 - (.85 * ramp(f, 366, 371) if q == 0 else 0)
    zp = keyf(f, [(338, ZB[0] + 1.6), (345, ZB[0]), (347, ZB[0]), (356, ZB[4]), (357, ZB[4]), (367, ZB[0]), (400, ZB[0])])
    PICK.location = (0, 0, zp); ph_ = f < 337
    for c in PICK.children:
        c.hide_render = ph_
    # 相機
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    o = Vector((0, y, ZC))
    la, tt = Vector(v[0:3]) + o, Vector(v[3:6]) + o
    hk = P.get("shake", .0016) * (la - tt).length
    la = la + Vector((math.sin(math.tau * f / 117) + .5 * math.sin(math.tau * f / 52 + 1), 0, math.sin(math.tau * f / 78 + 4))) * hk      # 週期整除 468
    cam.location = la; tgt.location = tt; cam.data.lens = v[6]
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.aperture_fstop = P.get("fstop_in", .30) if inside else P.get("fstop_out", .09)


bpy.app.handlers.frame_change_pre.clear()
bpy.app.handlers.frame_change_pre.append(update)
if P.get("zoom"):                          # 除錯：只看相機
    cam.data.lens = P["zoom"]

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

# 光管有沒有穿過導軌、側輪、門：各取幾個位置實際量
if P.get("check", True):
    from mathutils.bvhtree import BVHTree
    def tree(o):
        return BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices], [tuple(q.vertices) for q in o.data.polygons])
    hits = {}
    for fr in (200, *[round(t) for t in T_GATE]):
        sc.frame_set(fr); update(sc); bpy.context.view_layer.update()
        oth = [o for o in list(C_HALL.objects) + list(C_RACK.objects) if o.type == "MESH" and o.name.startswith(("rail", "rk_", "g_", "tn_"))]
        bt = [tree(b[0]) for b in BEAMS]
        for o in oth:
            n = sum(len(tree(o).overlap(b)) for b in bt)
            if n:
                hits[o.name] = hits.get(o.name, 0) + n
    STATS["beam_hits"] = hits
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "frames": NF, "shots": [s[0] for s in SHOTS]}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "llm.blend"))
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
