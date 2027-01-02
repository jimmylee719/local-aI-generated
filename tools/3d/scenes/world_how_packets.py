"""一張照片怎麼跨過海洋（2027-01-02，頻道 B「Slicepedia」，虛擬題，20 秒循環格式）。
真實情境：手機上一張小狗照片按下送出。一次一件事：
  1 照片切成 12 塊，每塊套上外框和編號牌（一塊＝一個封包，編號牌＝封包的序號）
  2 鑽進去：封包沿軌道往下，兩個路由器把它們分到三條不一樣長的路；中間那台滿了，第 5 塊被丟掉
  3 發射站把封包變成光，進海底電纜；剝開的那一段看得到一層一層的保護和中間的光纖，橘色的光帶著編號跑過去
  4 接收站把光變回封包，往上飛進另一支手機裡有編號的格子：到的順序是亂的，第 5 格一直空著亮橘色
  5 第 5 塊重送一次，補上；外框收掉，照片完整，鏡頭拉回桌面 → 接回第 1 格
對應：一塊照片＝一個封包、編號牌＝序號、軌道＝網路線路、有箭頭的盒子＝路由器、橘色的光＝光纖裡的訊號。
簡化：真的照片會切成幾百到上千個封包（一個最多約 1500 位元組）；同一筆資料的封包多半走同一條路，這裡為了看得出來讓它們分開走；
電纜的剖面是示意（層數、粗細照維基的岸端電纜圖簡化），光纖比頭髮還細；重送由寄的那一端發現沒收到確認後做。單位約 cm，觀眾在 -Y。
用法：Blender -b --factory-startup -noaudio -P world_how_packets.py -- params.json outdir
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
FR0, FR1 = P.get("frames", [1, NF])      # 不叫 F0/F1：F1 後面是第一台路由器的位置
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

HERE = os.path.dirname(os.path.abspath(__file__))
ZC = 9.0                                   # 手機中心高度
LX = 90.0                                  # 兩支手機相距（電纜長度）
OR, CY = (1.0, 0.20, 0.008), (0.02, 0.42, 1.0)
T, PZ = 2.1, -0.7                           # 照片一塊的邊長、照片中心相對手機中心的高度
NT = 12
DROPI = 4                                  # 第 5 塊在塞車的路由器被丟掉
F_OUT, F_BACK = 386, 461                  # 鏡頭貼著螢幕時換成桌面、再換回來（頭尾都只看得到照片）                      # 桌面換成板子、板子換回桌面（鏡頭貼著螢幕時換）

# ---------------- 時間表：全部由路線長度和出發時間算 ----------------
ROUTE = [i % 3 for i in range(NT)]         # 0 左（最長）、1 中、2 右
DUR = (82, 58, 70)
T0 = [44 + 4 * i for i in range(NT)]       # 離開手機
TA = [T0[i] + DUR[ROUTE[i]] for i in range(NT)]      # 到發射站（每 4 格一塊，不會撞）
TCAB, TUP = 108, 40
TB = [a + TCAB for a in TA]                # 從接收站出來
TC = [b + TUP for b in TB]                 # 落進格子
RB, RC = 334, 372                          # 重送的第 5 塊：出接收站、落進格子
ORDER = sorted((i for i in range(NT) if i != DROPI), key=lambda i: TC[i])
STATS["arrival_order"] = [i + 1 for i in ORDER]
STATS["land_frames"] = {str(i + 1): TC[i] for i in ORDER}
STATS["last_land"] = max(TC[i] for i in ORDER)


def bump(f, a, b, c, d):
    return ramp(f, a, b) * (1 - ramp(f, c, d))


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
RUB = plastic("rubber", (0.012, 0.012, 0.014), .6)
LED = emis("led", CY, 2.2)
LEDO = emis("led_o", OR, 2.5)
WHITE = emis("white", (0.92, 0.96, 1.0), 1.7)
DIMT = emis("dim_text", (0.30, 0.52, 0.85), .55)
ALU0 = ALU = metal("alu", (0.30, 0.33, 0.40), rough=(.22, .32), brush=1, scratch=0, grime=.03)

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
        me.transform(Matrix.Rotation(math.pi / 2, 4, "X"))      # 直的，面向 -Y
        me.materials.clear(); me.materials.append(mat)
        _T[k] = me
    return _T[k]


def text(s, size, mat, loc, parent=None, coll=None, **kw):
    ob = bpy.data.objects.new("txt_" + s, text_me(s, size, mat, **kw)); (coll or C_MAIN).objects.link(ob)
    ob.location = loc; ob.parent = parent
    return ob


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


def riv(name, spots, r, mat, parent, coll, seg=10):
    o = _craft.rivets(name, spots, r, mat, parent, seg)
    for c in list(o.users_collection):
        c.objects.unlink(o)
    coll.objects.link(o)
    return o


def empty_in(name, coll, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None); coll.objects.link(e); e.location = loc; e.parent = parent
    return e


C_OUT = bpy.data.collections.new("outside"); C_ENV.children.link(C_OUT)       # 桌面、擺設（鏡頭貼近螢幕時換掉）
C_PH = bpy.data.collections.new("phones"); C_MAIN.children.link(C_PH)          # 兩支手機：一直都在
C_IN = bpy.data.collections.new("inside"); C_MAIN.children.link(C_IN)          # 板子、路由器、海底
C_TILE = bpy.data.collections.new("tiles"); C_MAIN.children.link(C_TILE)

# ---------------- 照片（AI 工作室生成的一張圖，切成 3×4 塊；一塊＝一個封包） ----------------
IMG = bpy.data.images.load(P.get("photo", os.path.join(HERE, "assets", "packets_photo.jpg")))


def photo_mat(name, k):
    m = new_mat(name); nt, N, L, b = nodes_of(m)
    tex = N.new("ShaderNodeTexImage"); tex.image = IMG
    L.new(tex.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = k
    b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Roughness"].default_value = .3
    b.inputs["Specular IOR Level"].default_value = .25
    return m


PHOTO = photo_mat("photo", 1.0)
PHOTO_DIM = photo_mat("photo_dim", .16)
PHOTO5 = photo_mat("photo5", 1.0)


def quad_uv(name, hw, hh, u0, u1, v0, v1, mat, parent, coll, y=0.0):
    bm = bmesh.new(); uv = bm.loops.layers.uv.new("uv")
    vs = [bm.verts.new(p) for p in ((-hw, y, -hh), (hw, y, -hh), (hw, y, hh), (-hw, y, hh))]
    fc = bm.faces.new(vs)
    for lp, q in zip(fc.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
        lp[uv].uv = q
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob); ob.parent = parent
    stat("objects"); stat("faces")
    return ob


def home(i, side):                         # 第 i 塊在手機上的位置（side 0＝寄的、1＝收的）
    c, r = i % 3, i // 3
    return Vector((side * LX + (c - 1) * T, -.16, ZC + PZ + (1.5 - r) * T))


BADGE = _craft.paint("badge", (0.02, 0.07, 0.17), .35, .4, coat=.3, grime=.08, scale=1, micro=.02)
BADGE5 = _craft.paint("badge5", (0.02, 0.07, 0.17), .35, .4, coat=.3, grime=.08, scale=1, micro=.02)
nodes_of(BADGE5)[3].inputs["Emission Color"].default_value = (*OR, 1)
FRAME5 = _craft.paint("frame5", (0.085, 0.10, 0.13), .38, .75, grime=.25, scale=.8, micro=.03)
nodes_of(FRAME5)[3].inputs["Emission Color"].default_value = (*OR, 1)
HF = T / 2 + .17


def make_tile(i, name):
    c, r = i % 3, i // 3
    e = empty_in("tile_" + name, C_TILE)
    quad_uv("tp_" + name, T / 2, T / 2, c / 3, (c + 1) / 3, 1 - (r + 1) / 4, 1 - r / 4, PHOTO5 if name == "5" else PHOTO, e, C_TILE, -.045)
    solid("tb_" + name, lambda bm: rbox(bm, 0, 0, T / 2 - .004, T / 2 - .004, .07, -.04, .30, "Y"), BARE, .02, e, C_TILE, worn=False)
    car = empty_in("car_" + name, C_TILE, parent=e)
    five = i == DROPI
    solid("tf_" + name, ring_fill(HF, HF, .24, .19, -.13, .17), FRAME5 if five else GUN2, .03, car, C_TILE)
    solid("ts_" + name, lambda bm: box(bm, (-.34, .17, -.34), (.34, .78, .34)), GUN, .05, car, C_TILE)      # 夾在軌道上的滑塊
    riv("tr_" + name, [((sx * (HF - .10), -.13, sz * (HF - .10)), (0, -1, 0)) for sx in (-1, 1) for sz in (-1, 1)], .045, BARE, car, C_TILE)
    solid("tg_" + name, rslab(-T / 2 + .30, T / 2 - .16, .56, .43, .16, -.27, -.11), BADGE5 if five else BADGE, .025, car, C_TILE, worn=False)
    text(str(i + 1), .58, WHITE, (-T / 2 + .30, -.29, T / 2 - .17), car, C_TILE, bold=.02)
    return dict(e=e, car=car, i=i)


TILES = [make_tile(i, str(i + 1)) for i in range(NT)]
SPARE = make_tile(DROPI, "5b")             # 重送的那一塊

# ---------------- 手機、桌面（兩份一模一樣：最後一格接回第 1 格） ----------------
S_BG = emis("s_bg", (0.010, 0.016, 0.034), 1.0)
S_BAR = emis("s_bar", (0.022, 0.034, 0.066), 1.0)
S_IN = emis("s_in", (0.045, 0.065, 0.115), 1.0)
S_UI = emis("s_ui", (0.55, 0.65, 0.8), .9)
S_AV = emis("s_av", (0.85, 0.42, 0.12), 1.0)
S_GLASS = plastic("s_glass", (0.004, 0.004, 0.006), .08, .5)
S_SLOT = emis("s_slot", (0.016, 0.026, 0.055), 1.0)
S_SEND = [emis("s_send%d" % s, (0.03, 0.22, 0.85), 1.0) for s in range(2)]
SLOTM = [emis("slot%d" % i, CY, .5) for i in range(NT)]
MISSM = emis("slot_miss", (1.0, .16, .01), 0.0)
MISS = []

wood = new_mat("wood"); nt, N, L, b = nodes_of(wood)
tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (.05, .55, .55); L.new(tc.outputs["Object"], mp.inputs["Vector"])
nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.2; nz.inputs["Detail"].default_value = 9; nz.inputs["Distortion"].default_value = .6; L.new(mp.outputs["Vector"], nz.inputs["Vector"])
cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.elements[0].position = .34; cr.color_ramp.elements[0].color = (.30, .20, .11, 1); cr.color_ramp.elements[1].position = .68; cr.color_ramp.elements[1].color = (.62, .46, .28, 1)
L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .4
CER = plastic("ceramic", (0.80, 0.74, 0.62), .25, .6)
PAGE = plastic("page", (.55, .50, .40), .8)
LEAF = plastic("leaf", (.035, .16, .05), .42, .2)
ROOMW = plastic("roomw", (.62, .58, .50), .9)
BOKEH = [emis("bk_%d" % q, c_, k_) for q, (c_, k_) in enumerate((((1.0, .55, .20), 7), ((1.0, .70, .40), 5), ((.35, .60, 1.0), 6), ((1.0, .32, .12), 9)))]
SENDBTN = []


ALU_B = metal("alu_b", (0.78, 0.52, 0.40), rough=(.22, .32), brush=1, scratch=0, grime=.03)
S_AV2 = emis("s_av2", (0.25, 0.70, 0.45), 1.0)


def build_desk(side):
    ox = side * LX
    ALU = ALU_B if side else globals()["ALU0"]
    root = empty_in("desk_root%d" % side, C_OUT, (ox, 0, 0))
    PH_ = empty_in("phone_root%d" % side, C_PH, (ox, 0, ZC))
    tag = "AB"[side]
    solid("ph_body_" + tag, rslab(0, 0, 3.72, 7.80, 1.02, .10, .92, 14), ALU, .10, PH_, C_PH, worn=False)
    solid("ph_btn", lambda bm: [box(bm, (3.70, .35, 2.2), (3.80, .65, 3.7))] + [box(bm, (-3.80, .35, z0), (-3.70, .65, z1)) for z0, z1 in ((3.0, 4.1), (1.6, 2.7), (4.8, 5.3))], ALU, .04, PH_, C_PH, worn=False)
    solid("ph_glass", rslab(0, 0, 3.62, 7.70, .94, 0, .12, 14), S_GLASS, 0, PH_, C_PH)
    solid("ph_screen", rslab(0, 0, 3.40, 7.48, .76, -.04, -.005, 14), S_BG, 0, PH_, C_PH)

    def ui(name, cx, cz, hw, hh, r_, y0, y1, m):
        return solid(name, rslab(cx, cz, hw, hh, r_, y0, y1), m, 0, PH_, C_PH)
    ui("hdr", 0, 6.62, 3.28, .80, .70, -.09, -.05, S_BAR); ui("hdr2", 0, 6.2, 3.28, .38, .02, -.088, -.05, S_BAR)
    ui("inbar", 0, -6.55, 3.28, .88, .70, -.09, -.05, S_BAR); ui("inbar2", 0, -5.95, 3.28, .28, .02, -.088, -.05, S_BAR)
    ui("infield", -.45, -6.42, 2.45, .42, .40, -.12, -.09, S_IN)
    SENDBTN.append(ui("send", 0, 0, .42, .42, .41, -.12, -.09, S_SEND[side])); SENDBTN[-1].location = (2.65, 0, -6.42)
    ui("home", 0, -7.18, 1.0, .05, .045, -.12, -.09, S_UI)
    ui("avatar", -2.55, 6.32, .36, .36, .35, -.12, -.09, S_AV2 if side else S_AV)
    text("Message", .40, S_UI, (-2.55, -.13, -6.42), PH_, C_PH, align="LEFT", ext=.004)
    text("Sam" if side else "Mia", .56, S_UI, (-1.95, -.12, 6.32), PH_, C_PH, ext=.004, align="LEFT")
    text("9:41", .30, S_UI, (2.35, -.12, 6.98), PH_, C_PH, ext=.004)
    ui("cam_hole", 0, 7.02, .20, .20, .19, -.12, -.09, S_GLASS)
    solid("arrow", lambda bm: prism(bm, [(2.65, -6.18), (2.86, -6.40), (2.71, -6.40), (2.71, -6.64), (2.59, -6.64), (2.59, -6.40), (2.44, -6.40)], -.14, -.125, "Y"), S_UI, 0, PH_, C_PH)
    if side == 0:                          # 寄的這支：照片送出後留一份暗的（寄出去的是複本）
        quad_uv("ph_copy", 1.5 * T, 2 * T, 0, 1, 0, 1, PHOTO_DIM, PH_, C_PH, -.06).location = (0, 0, PZ)
    else:                                  # 收的這支：十二個有編號的空格
        ui("slot_bg", 0, PZ, 1.5 * T, 2 * T, .02, -.062, -.05, S_SLOT)
        for i in range(NT):
            h = home(i, 0) - Vector((0, 0, ZC))
            solid("slot_ring%d" % i, ring_fill(T / 2 - .05, T / 2 - .05, .12, .05, -.075, -.062), SLOTM[i], 0, PH_, C_PH, loc=(h.x, 0, h.z))
            text(str(i + 1), .95, SLOTM[i], (h.x, -.066, h.z), PH_, C_PH, ext=.003, bold=.014)
            if i == DROPI:
                MISS.append(solid("slot_miss", rslab(0, 0, T / 2 - .12, T / 2 - .12, .1, -.0628, -.0622), MISSM, 0, PH_, C_PH, worn=False, loc=(h.x, 0, h.z)))
    if side == 0:                          # 寄的這支只拍螢幕，不需要桌面
        return PH_
    solid("ph_case", rslab(0, 0, 4.08, 8.16, 1.3, .02, 1.12, 14), plastic("case", (0.85, 0.27, 0.16), .45, .2), .12, PH_, C_PH, worn=False)
    # 桌面與擺設（白天：海的另一邊）
    solid("desk", lambda bm: box(bm, (-30, -16, -.8), (30, 16, 0)), wood, .12, root, C_OUT, worn=False)
    solid("dock", lambda bm: rbox(bm, 0, 1.2, 3.0, 2.6, 1.0, 0, .55), ALU, .10, root, C_OUT, worn=False)
    solid("dock_lip", lambda bm: box(bm, (-2.4, -.75, .50), (2.4, -.45, 1.75)), ALU, .10, root, C_OUT, worn=False)
    solid("dock_back", lambda bm: rbox(bm, 0, 5.0, 1.7, 4.8, .8, 1.02, 1.5, "Y"), ALU, .10, root, C_OUT, worn=False)
    solid("mug", lambda bm: lathe(bm, [(0, 0), (1.7, 0), (2.0, .3), (2.1, 4.6), (1.98, 4.7), (1.86, 4.6), (1.8, .6), (0, .5)], 56, "Z", (8.2, 7.5, 0)), CER, 0, root, C_OUT)
    solid("mug_h", lambda bm: tube(bm, catmull([(10.1, 7.5, 3.9), (11.4, 7.5, 3.8), (11.6, 7.5, 2.4), (10.1, 7.5, 1.1)], 10), .30, 18), CER, 0, root, C_OUT)
    solid("coffee", lambda bm: cylZ(bm, 3.9, 4.0, 1.84, (8.2, 7.5)), plastic("coffee%d" % side, (.03, .012, .005), .1), 0, root, C_OUT)
    r2 = random.Random(11)
    for q, (col, w_) in enumerate((((.30, .05, .04), 4.6), ((.04, .16, .10), 4.2), ((.45, .30, .06), 3.8))):
        z0 = 1.15 * q; cx = -9.0 + .25 * q
        solid("book", lambda bm: [box(bm, (cx - w_, 5, z0), (cx + w_, 12, z0 + .12)), box(bm, (cx - w_, 5, z0 + 1.0), (cx + w_, 12, z0 + 1.12)), box(bm, (cx + w_ - .15, 5, z0), (cx + w_, 12, z0 + 1.12))], plastic("bk%d_%d" % (q, side), col, .5), .04, root, C_OUT, worn=False)
        solid("pages", lambda bm: box(bm, (cx - w_ + .2, 5.2, z0 + .13), (cx + w_ - .16, 11.8, z0 + .99)), PAGE, 0, root, C_OUT)
    solid("pot", lambda bm: lathe(bm, [(0, 0), (1.3, 0), (1.75, 2.5), (1.9, 2.5), (1.9, 2.9), (1.6, 2.9), (1.5, 2.4), (0, 2.4)], 48, "Z", (-9.2, 8.6, 3.46)), plastic("pot%d" % side, (.50, .47, .43), .6), 0, root, C_OUT)

    def leaves(bm):
        for q in range(17):
            a, ln, up = q * 2.4, 3.2 + 1.8 * r2.random(), .9 + 1.6 * r2.random()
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
    solid("leaves", leaves, LEAF, 0, root, C_OUT)
    solid("room", lambda bm: box(bm, (-44, 70, -20), (44, 71, 60)), ROOMW, 0, root, C_OUT)
    solid("window", lambda bm: [box(bm, (x0, 69.5, 6), (x0 + 15, 69.9, 44)) for x0 in (-34, -16, 2, 20)], emis("window", (.62, .80, 1.0), .62), 0, root, C_OUT)
    solid("window_bar", lambda bm: [box(bm, (-36, 69.2, z), (37, 69.6, z + .8)) for z in (5.4, 24, 44)], ROOMW, 0, root, C_OUT)
    return PH_


PHONES = [build_desk(0), build_desk(1)]

# ---------------- 路線（x, z）：一段一段接，分岔前共用同一段 ----------------
YT, YR = -.25, .5                         # 封包走的平面、軌道的平面


def seg(ctrl, n=10):
    return [Vector((p.x, p.z)) for p in catmull([(x, 0, z) for x, z in ctrl], n)]


TRUNK = seg([(0, -1.6), (0, -5), (0, -9)])
SEG_L = seg([(0, -9), (-3.5, -13), (-6.5, -18), (-6.5, -26), (-9, -31), (-9, -37), (-6, -42), (-6, -46), (-2.5, -49.5), (0, -51)])
SEG_S = seg([(0, -9), (3, -13), (4, -20)])
SEG_M = seg([(4, -20), (1.5, -26), (1, -33), (1, -44), (0, -51)])
SEG_R = seg([(4, -20), (7, -25), (7, -40), (4.5, -46), (0, -51)])
ROUTES = [TRUNK + SEG_L[1:], TRUNK + SEG_S[1:] + SEG_M[1:], TRUNK + SEG_S[1:] + SEG_R[1:]]
F1, F2, BUSY = Vector((0, -9)), Vector((4, -20)), Vector((1, -33))


def arc(pts):
    s = [0.0]
    for a, b in zip(pts, pts[1:]):
        s.append(s[-1] + (b - a).length)
    return s


ARCS = [arc(r) for r in ROUTES]
STATS["route_len"] = [round(a[-1], 1) for a in ARCS]


def along(k, p):
    pts, s = ROUTES[k], ARCS[k]
    d = max(0.0, min(1.0, p)) * s[-1]
    for j in range(len(s) - 1):
        if s[j + 1] >= d:
            t = (d - s[j]) / max(1e-9, s[j + 1] - s[j])
            return pts[j].lerp(pts[j + 1], t)
    return pts[-1]


def frac_at(k, pt):                        # 路線上最靠近某一點的進度
    j = min(range(len(ROUTES[k])), key=lambda q: (ROUTES[k][q] - pt).length)
    return ARCS[k][j] / ARCS[k][-1]


T_RIDE = 12                                # 離開手機到上軌道的格數


def pass_time(i, pt):
    return T0[i] + T_RIDE + frac_at(ROUTE[i], pt) * (DUR[ROUTE[i]] - T_RIDE)


F_STOP = pass_time(DROPI, BUSY + Vector((0, 3.25)))
F_DROP = F_STOP + 8
STATS["drop_frame"] = round(F_DROP, 1)

# ---------------- 板子：機櫃面板牆、軌道、路由器 ----------------
LEDR = emis("led_rail", CY, 1.6)
HAZ = plastic("haz", (.80, .50, .03), .5)


def build_wall(ox, seed, PANEL, CABM):
    rg = random.Random(seed)
    wp, wl_, wo, rv, fins, ports = [], [], [], [], [], []
    for a in range(8):
        for b_ in range(27):
            x0, z0 = ox - 13 + 3.25 * a, -62.5 + 3.05 * b_
            d = rg.choice((0, .18, .35, .5))
            wp.append(((x0, 1.75 + d, z0), (x0 + 3.1, 3.0, z0 + 2.9)))
            rv += [((x, 1.75 + d, z), (0, -1, 0)) for x in (x0 + .22, x0 + 2.88) for z in (z0 + .22, z0 + 2.68)]
            kind = rg.random()
            if abs(x0 + 1.55 - ox) > 2.2 and kind < .15:
                fins += [((x0 + .38 + .34 * j, 1.75 + d - .34, z0 + .4), (x0 + .52 + .34 * j, 1.76 + d, z0 + 2.5)) for j in range(7)]
                continue
            if abs(x0 + 1.55 - ox) > 2.2 and kind < .30:
                for a2 in range(4):
                    for b2 in range(2):
                        px, pz = x0 + .42 + .62 * a2, z0 + .65 + 1.1 * b2
                        ports.append(((px, 1.75 + d - .09, pz), (px + .44, 1.76 + d, pz + .5)))
                        (wl_ if rg.random() < .7 else wo).append(((px + .12, 1.75 + d - .11, pz + .6), (px + .32, 1.75 + d - .05, pz + .68)))
                continue
            for u in range(rg.randint(0, 4)):
                (wl_ if rg.random() < .85 else wo).append(((x0 + .5 + .45 * u, 1.69 + d, z0 + .45), (x0 + .75 + .45 * u, 1.76 + d, z0 + .55)))
    solid("wall_panels", lambda bm: [box(bm, lo, hi) for lo, hi in wp], PANEL, .06, None, C_IN)
    riv("wall_riv", rv, .055, BARE, None, C_IN, 8)
    solid("wall_led", lambda bm: [box(bm, lo, hi) for lo, hi in wl_], LED, 0, None, C_IN)
    solid("wall_ledo", lambda bm: [box(bm, lo, hi) for lo, hi in wo], LEDO, 0, None, C_IN)
    solid("wall_back", lambda bm: box(bm, (ox - 13.2, 2.9, -62.6), (ox + 13.2, 3.3, 20)), DARK, 0, None, C_IN)
    rg2 = random.Random(seed * 7 + 1); cabs = []
    for _ in range(300):
        if len(cabs) >= 9:
            break
        x0, z0 = ox - 13 + 3.25 * rg2.randint(1, 5), -62.5 + 3.05 * rg2.randint(0, 19)
        if not any(abs(z0 - c[1]) < 9 and abs(x0 - c[0]) < 7 for c in cabs):
            cabs.append((x0, z0))
    solid("wall_cab", lambda bm: [rbox(bm, x0 + 3.17, z0 + 2.97, 3.02, 2.82, .3, 1.1, 1.8, "Y") for x0, z0 in cabs], CABM, .05, None, C_IN)
    solid("wall_cab_slat", lambda bm: [box(bm, (x0 + .6, 1.04, z0 + .75 + .3 * j), (x0 + 2.8, 1.1, z0 + .88 + .3 * j)) for x0, z0 in cabs for j in range(9)], DARK, .01, None, C_IN, worn=False)
    solid("wall_cab_bar", lambda bm: [box(bm, (x0 + 3.4, 1.05, z0 + 4.9), (x0 + 5.7, 1.1, z0 + 5.04)) for x0, z0 in cabs], LED, 0, None, C_IN)
    solid("wall_cab_lab", lambda bm: [box(bm, (x0 + 3.4, 1.06, z0 + .75), (x0 + 4.7, 1.1, z0 + 1.5)) for x0, z0 in cabs], HAZ, .01, None, C_IN, worn=False)
    solid("wall_cab_hnd", lambda bm: [tube(bm, [(x0 + 5.5, 1.1, z0 + 2.0), (x0 + 5.5, .88, z0 + 2.15), (x0 + 5.5, .88, z0 + 3.6), (x0 + 5.5, 1.1, z0 + 3.75)], .07, 8) for x0, z0 in cabs], BARE, 0, None, C_IN)
    racks = [(ox + 8.0, -19.5), (ox - 8.9, -40.5), (ox + 7.6, -47.0), (ox - 9.2, -14.0)]
    solid("wall_rack", lambda bm: [rbox(bm, x0 + 1.4, z0 + 5.2, 1.4, 5.2, .25, .85, 1.8, "Y") for x0, z0 in racks], CABM, .05, None, C_IN)
    solid("wall_rack_u", lambda bm: [box(bm, (x0 + .25, .80, z0 + .5 + .72 * j), (x0 + 2.55, .85, z0 + 1.02 + .72 * j)) for x0, z0 in racks for j in range(14)], DARK, .015, None, C_IN, worn=False)
    solid("wall_rack_l", lambda bm: [box(bm, (x0 + .4 + .3 * u, .76, z0 + .72 + .72 * j), (x0 + .55 + .3 * u, .80, z0 + .80 + .72 * j)) for x0, z0 in racks for j in range(14) for u in range(6) if (u * 7 + j * 3 + seed) % 4], LED, 0, None, C_IN)
    solid("wall_rack_o", lambda bm: [box(bm, (x0 + 2.25, .76, z0 + .72 + .72 * j), (x0 + 2.4, .80, z0 + .80 + .72 * j)) for x0, z0 in racks for j in range(0, 14, 3)], LEDO, 0, None, C_IN)
    solid("wall_fins", lambda bm: [box(bm, lo, hi) for lo, hi in fins], CABM, .025, None, C_IN)
    solid("wall_ports", lambda bm: [box(bm, lo, hi) for lo, hi in ports], DARK, .02, None, C_IN, worn=False)
    cx = [ox - 11.6, ox - 10.9, ox + 11.3]
    solid("wall_pipes", lambda bm: [tube(bm, [(x, 1.38, -62), (x, 1.38, 20)], .27, 14) for x in cx], GUN, 0, None, C_IN)
    solid("wall_clamps", lambda bm: [box(bm, (x - .42, 1.05, z), (x + .42, 1.75, z + .34)) for x in cx for z in range(-58, 20, 7)], BARE, .03, None, C_IN, worn=False)
    for zt in (-24.6, -43.0, 5.5):
        solid("wall_tray", lambda bm: box(bm, (ox - 13, 1.42, zt), (ox + 13, 1.76, zt + .12)), GUN, .02, None, C_IN)
        solid("wall_cables", lambda bm: [tube(bm, [(ox - 13, 1.5, zt + .22 + .2 * j), (ox + 13, 1.5, zt + .22 + .2 * j)], .085, 8) for j in range(5)], RUB, 0, None, C_IN)
        solid("wall_cable_o", lambda bm: tube(bm, [(ox - 13, 1.42, zt + .32), (ox + 13, 1.42, zt + .32)], .07, 8), plastic("cab_o%d%d" % (seed, int(zt)), (.75, .22, .03), .4), 0, None, C_IN)


def rail(name, pts2, ox=0.0):
    pts = [(ox + p.x, YR, p.y) for p in pts2]
    solid(name, lambda bm: tube(bm, pts, .15, 12), BARE, 0, None, C_IN)
    solid(name + "_led", lambda bm: tube(bm, [(x, YR - .17, z) for x, y, z in pts], .045, 8), LEDR, 0, None, C_IN)
    st = []
    s = arc(pts2); nxt = 1.5
    for j, p in enumerate(pts2):
        if s[j] >= nxt:
            st.append(p); nxt = s[j] + 4.0
    solid(name + "_post", lambda bm: [cylY(bm, YR + .08, 1.8, .11, (ox + p.x, p.y)) for p in st], GUN, 0, None, C_IN)


def cylY(bm, y0, y1, r, c=(0, 0), seg_=14):   # c=(x, z)
    return lathe(bm, [(0, y0), (r, y0), (r, y1), (0, y1)], seg_, "Y", (c[0], 0, c[1]))


ARROWS = {}
BUSYMS = [emis("busy_led%d" % q, CY, .3) for q in range(4)]


def router(name, x, z, arrow=True, busy=False):
    e = empty_in("router_" + name, C_IN, (x, -1.55, z)); e.scale = (1.3, 1.3, 1.3)
    solid("rt_box_" + name, lambda bm: rbox(bm, 0, 0, 2.15, 1.5, .35, .5, 1.72, "Y"), GUN2, .06, e, C_IN)
    solid("rt_face_" + name, lambda bm: rbox(bm, 0, 0, 1.8, 1.15, .22, .40, .52, "Y"), DARK, .03, e, C_IN)
    riv("rt_riv_" + name, [((sx * 1.93, .5, sz * 1.28), (0, -1, 0)) for sx in (-1, 1) for sz in (-1, 1)], .06, BARE, e, C_IN)
    solid("rt_strip_" + name, lambda bm: box(bm, (-1.5, .44, 1.22), (1.5, .52, 1.30)), LED, 0, e, C_IN)
    solid("rt_port_" + name, lambda bm: [box(bm, (-1.62 + .42 * q, .42, -1.42), (-1.62 + .42 * q + .30, .52, -1.22)) for q in range(5)], DARK, .015, e, C_IN, worn=False)
    solid("rt_portf_" + name, lambda bm: box(bm, (-1.74, .46, -1.47), (.46, .50, -1.17)), BARE, .02, e, C_IN, worn=False)
    solid("rt_dot_" + name, lambda bm: [box(bm, (.72 + .30 * q, .44, -1.36), (.72 + .30 * q + .16, .52, -1.28)) for q in range(3)], LED, 0, e, C_IN)
    solid("rt_doto_" + name, lambda bm: box(bm, (1.62, .44, -1.36), (1.78, .52, -1.28)), LEDO, 0, e, C_IN)
    solid("rt_fin_" + name, lambda bm: [box(bm, (sx * 2.15 - .02, .62 + .17 * q, -1.0), (sx * 2.15 + .02 + sx * .2, .70 + .17 * q, 1.0)) for sx in (-1, 1) for q in range(6)], BARE, .01, e, C_IN, worn=False)
    solid("rt_bezel_" + name, ring_fill(1.86, 1.21, .24, .07, .36, .42), BARE, .015, e, C_IN, worn=False)
    solid("rt_lab_" + name, lambda bm: box(bm, (1.05, .46, -1.43), (1.5, .50, -1.40)), HAZ, 0, e, C_IN, worn=False)
    # 機架耳（兩顆螺絲、兩個長孔）、下方一排網路孔（每孔兩顆燈）、頂面散熱槽：一眼看得出是網路機器
    solid("rt_ear_" + name, lambda bm: [box(bm, (sx * 2.15 - .05, .50, -1.38), (sx * 2.15 + sx * .62 + .05 * sx, .60, 1.38)) for sx in (-1, 1)], GUN2, .03, e, C_IN)
    solid("rt_earh_" + name, lambda bm: [box(bm, (sx * 2.46 - .10, .485, sz * .78 - .20), (sx * 2.46 + .10, .52, sz * .78 + .20)) for sx in (-1, 1) for sz in (-1, 1)], DARK, .02, e, C_IN, worn=False)
    riv("rt_ears_" + name, [((sx * 2.46, .50, sz * 1.16), (0, -1, 0)) for sx in (-1, 1) for sz in (-1, 1)], .075, BARE, e, C_IN)
    solid("rt_deck_" + name, lambda bm: rbox(bm, 0, -1.95, 2.15, .50, .16, .56, 1.62, "Y"), GUN2, .05, e, C_IN)
    solid("rt_deckf_" + name, lambda bm: box(bm, (-2.0, .52, -2.33), (2.0, .57, -1.60)), DARK, .02, e, C_IN, worn=False)
    solid("rt_rj_" + name, lambda bm: [box(bm, (-1.88 + .48 * q, .47, -2.27), (-1.88 + .48 * q + .36, .53, -1.93)) for q in range(8)], BARE, .02, e, C_IN, worn=False)
    solid("rt_rjh_" + name, lambda bm: [box(bm, (-1.84 + .48 * q, .455, -2.23), (-1.84 + .48 * q + .28, .475, -1.99)) for q in range(8)], RUB, 0, e, C_IN, worn=False)
    solid("rt_rjl_" + name, lambda bm: [box(bm, (-1.86 + .48 * q, .46, -1.84), (-1.86 + .48 * q + .11, .53, -1.76)) for q in range(8)], LED, 0, e, C_IN)
    solid("rt_rjo_" + name, lambda bm: [box(bm, (-1.66 + .48 * q, .46, -1.84), (-1.66 + .48 * q + .11, .53, -1.76)) for q in range(8) if q % 3 != 1], LEDO, 0, e, C_IN)
    solid("rt_vent_" + name, lambda bm: [box(bm, (-1.7 + .31 * q, .72, 1.485), (-1.7 + .31 * q + .17, 1.55, 1.515)) for q in range(12)], DARK, 0, e, C_IN, worn=False)
    solid("rt_coll_" + name, lambda bm: [cylZ(bm, sz * 1.5 - .16, sz * 1.5 + .16, .40, (0, 1.58), 18) for sz in (-1, 1)], BARE, .03, e, C_IN, worn=False)
    for sx in (-1, 1):                     # 兩根天線
        solid("rt_ant_" + name, lambda bm: tube(bm, [(sx * 1.5, 1.2, 1.4), (sx * 1.5, 1.2, 1.75), (sx * 1.85, 1.2, 3.1)], .09, 10), RUB, 0, e, C_IN)
        solid("rt_antb_" + name, lambda bm: cylZ(bm, 1.45, 1.7, .16, (sx * 1.5, 1.2), 12), BARE, 0, e, C_IN)
    if arrow:
        m = emis("arrow_" + name, CY, 2.6)
        a = solid("rt_arrow_" + name, lambda bm: prism(bm, [(0, -.80), (.62, .22), (.2, .22), (.2, .75), (-.2, .75), (-.2, .22), (-.62, .22)], .30, .40, "Y"), m, 0, e, C_IN)
        ARROWS[name] = (a, m)
    if busy:                               # 排隊燈：四格全亮＝滿了，上面亮出 FULL
        text("FULL", .52, BUSYMS[3], (0, .36, .80), e, C_IN, bold=.03, ext=.01)
        for q in range(4):
            solid("rt_q_" + name, lambda bm: box(bm, (-1.35 + .72 * q, .30, -.72), (-1.35 + .72 * q + .54, .40, .30)), BUSYMS[q], 0, e, C_IN)
    return e


build_wall(0, 3, _craft.paint("gun2a", (0.13, 0.165, 0.23), .38, .75, grime=.25, scale=2.6, micro=.03), _craft.paint("guna", (0.085, 0.11, 0.16), .42, .7, grime=.3, scale=2.6, micro=.03)); build_wall(LX, 5, _craft.paint("gun2b", (0.30, 0.15, 0.075), .38, .75, grime=.25, scale=2.6, micro=.03), _craft.paint("gunb", (0.20, 0.10, 0.055), .42, .7, grime=.3, scale=2.6, micro=.03))
rail("rail_trunk", TRUNK); rail("rail_l", SEG_L); rail("rail_s", SEG_S); rail("rail_m", SEG_M); rail("rail_r", SEG_R)
router("f1", F1.x, F1.y); router("f2", F2.x, F2.y); router("busy", BUSY.x, BUSY.y, arrow=False, busy=True)
RISER = seg([(0, -51), (0, -30), (0, -1.6)])
rail("rail_up", RISER, LX)
rail("rail_top", seg([(0, -1.6), (0, 0), (0, 1.6)]), LX)
router("b1", LX, -36); router("b2", LX, -20)
for n_ in ("b1", "b2"):
    ARROWS[n_][0].rotation_euler = (0, math.pi, 0)


def ang(d):                                # 箭頭預設朝下，繞 Y 轉到方向 d=(dx, dz)
    return math.atan2(-d.x, -d.y)


FORKS = {"f1": [], "f2": []}
for i in range(NT):
    FORKS["f1"].append((pass_time(i, F1), ang(Vector((-3.5, -4)) if ROUTE[i] == 0 else Vector((3, -4)))))
    if ROUTE[i]:
        FORKS["f2"].append((pass_time(i, F2), ang(Vector((-2.5, -6)) if ROUTE[i] == 1 else Vector((3, -5)))))
for v in FORKS.values():
    v.sort()

# ---------------- 發射站、接收站：封包變成光、光變回封包 ----------------
TXM = [emis("lens%d" % s, OR, .3) for s in range(2)]


def station(side):
    ox, sx = side * LX, (1 if side == 0 else -1)
    e = empty_in("station%d" % side, C_IN, (ox, 0, 0))
    solid("st_box%d" % side, lambda bm: rbox(bm, 0, -55.2, 2.9, 2.7, .45, -1.5, 1.7, "Y"), GUN, .08, e, C_IN)
    solid("st_panel%d" % side, lambda bm: [rbox(bm, cx, -55.6, .78, 1.7, .15, -1.62, -1.48, "Y") for cx in (-1.8, 0, 1.8)], GUN2, .04, e, C_IN)
    riv("st_riv%d" % side, [((cx + dx, -1.62, -55.6 + dz), (0, -1, 0)) for cx in (-1.8, 0, 1.8) for dx in (-.6, .6) for dz in (-1.5, 1.5)], .05, BARE, e, C_IN)
    solid("st_vent%d" % side, lambda bm: [box(bm, (-.5, -1.68, -56.6 + .3 * q), (.5, -1.6, -56.48 + .3 * q)) for q in range(6)], TXM[side], 0, e, C_IN)
    solid("st_mouth%d" % side, lambda bm: box(bm, (-1.45, -.75, -52.62), (1.45, .35, -52.40)), DARK, 0, e, C_IN)
    solid("st_mouthg%d" % side, ring_fill(1.5, .6, .1, .09, 0, .1), TXM[side], 0, e, C_IN).matrix_local = Matrix.Translation((0, -.2, -52.42)) @ Matrix.Rotation(math.pi / 2, 4, "X")
    solid("st_gland%d" % side, lambda bm: lathe(bm, [(0, 2.85), (1.0, 2.85), (1.0, 3.25), (.8, 3.45), (.8, 3.8), (0, 3.8)], 28, "X", (0, 0, -55)), BARE, .03, e, C_IN, worn=False).scale = (sx, 1, 1)
    solid("st_lens%d" % side, lambda bm: lathe(bm, [(0, 2.9), (.55, 2.9), (.55, 3.05), (0, 3.05)], 24, "X", (0, -1.1, -54)), TXM[side], 0, e, C_IN).scale = (sx, 1, 1)
    solid("st_lensr%d" % side, lambda bm: lathe(bm, [(.55, 2.88), (.72, 2.88), (.72, 3.12), (.55, 3.12)], 24, "X", (0, -1.1, -54)), BARE, 0, e, C_IN).scale = (sx, 1, 1)
    solid("st_fins%d" % side, lambda bm: [box(bm, (-2.6 + .4 * q, -1.2, -52.5), (-2.45 + .4 * q, 1.4, -52.05)) for q in range(14) if abs(-2.52 + .4 * q) > 1.6], BARE, .02, e, C_IN, worn=False)
    solid("st_plate%d" % side, lambda bm: box(bm, (-2.5, -1.56, -53.55), (-1.1, -1.5, -53.15)), HAZ, .01, e, C_IN, worn=False)
    solid("st_leds%d" % side, lambda bm: [box(bm, (.9 + .34 * q, -1.56, -53.45), (1.1 + .34 * q, -1.5, -53.27)) for q in range(5)], LED, 0, e, C_IN)
    solid("st_band%d" % side, lambda bm: [box(bm, (-2.92, -1.53, z), (2.92, 1.72, z + .12)) for z in (-53.0, -57.6)], BARE, .03, e, C_IN, worn=False)
    solid("st_feet%d" % side, lambda bm: [box(bm, (s_ * 2.2 - .5, -1.3, -61.4), (s_ * 2.2 + .5, 1.5, -57.8)) for s_ in (-1, 1)], GUN2, .06, e, C_IN)


station(0); station(1)
# ---------------- 海底：沙、石頭、海雪、電纜 ----------------
WATER = (0.004, 0.028, 0.055)


def fogged(m, far=95.0, k=.9):
    """離鏡頭越遠越融進水色（不開體積霧）。"""
    nt, N, L, b = nodes_of(m)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    cd = N.new("ShaderNodeCameraData")
    mr = N.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
    for q, v in (("From Min", 26.0), ("From Max", far), ("To Min", 0.0), ("To Max", k)):
        mr.inputs[q].default_value = v
    L.new(cd.outputs["View Z Depth"], mr.inputs["Value"])
    e = N.new("ShaderNodeEmission"); e.inputs[0].default_value = (*WATER, 1); e.inputs[1].default_value = 1.0
    mx = N.new("ShaderNodeMixShader"); L.new(mr.outputs["Result"], mx.inputs[0]); L.new(b.outputs[0], mx.inputs[1]); L.new(e.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], out.inputs["Surface"])
    return m


SAND = new_mat("sand"); nt, N, L, b = nodes_of(SAND)
tc = N.new("ShaderNodeTexCoord")
nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = .35; nz.inputs["Detail"].default_value = 8; L.new(tc.outputs["Object"], nz.inputs["Vector"])
cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.elements[0].position = .35; cr.color_ramp.elements[0].color = (.16, .13, .085, 1); cr.color_ramp.elements[1].position = .7; cr.color_ramp.elements[1].color = (.42, .36, .25, 1)
L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .85
g2 = N.new("ShaderNodeTexNoise"); g2.inputs["Scale"].default_value = 26.0; g2.inputs["Detail"].default_value = 4; L.new(tc.outputs["Object"], g2.inputs["Vector"])
bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .35; bp.inputs["Distance"].default_value = .03; L.new(g2.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
# 水面的光紋：兩層往不同方向流的細胞紋路
CAUS = N.new("ShaderNodeValue")
vo = N.new("ShaderNodeTexVoronoi"); vo.voronoi_dimensions = "4D"; vo.feature = "DISTANCE_TO_EDGE"; vo.inputs["Scale"].default_value = .42
L.new(tc.outputs["Object"], vo.inputs["Vector"]); L.new(CAUS.outputs[0], vo.inputs["W"])
mr = N.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
for q, v in (("From Min", .0), ("From Max", .09), ("To Min", .13), ("To Max", 0.0)):
    mr.inputs[q].default_value = v
L.new(vo.outputs["Distance"], mr.inputs["Value"])
b.inputs["Emission Color"].default_value = (.35, .75, 1.0, 1); L.new(mr.outputs["Result"], b.inputs["Emission Strength"])
fogged(SAND)
ROCK = fogged(_craft.paint("rock", (0.10, 0.10, 0.095), .8, 0, grime=.5, scale=.5, micro=.3))
JACKET = fogged(_craft.paint("jacket", (0.012, 0.013, 0.015), .55, 0, grime=.35, scale=.4, micro=.08))
SNOW = emis("snow", (.55, .80, 1.0), .8)
ZS = -61.3                                 # 沙面


def sand_fill(bm):
    nx, ny = 300, 150
    x0, x1, y0, y1 = -22.0, LX + 22.0, -48.0, 40.0
    V = []
    for a in range(nx + 1):
        row = []
        for c in range(ny + 1):
            x, y = x0 + (x1 - x0) * a / nx, y0 + (y1 - y0) * c / ny
            h = .10 * math.sin(.9 * x + 1.3 * math.sin(.21 * y) + .4 * math.sin(.13 * x)) + .22 * math.sin(.11 * x + .07 * y + 1.0) + .16 * math.sin(.19 * y - .05 * x)
            dip = .16 * math.exp(-(y / 1.8) ** 2)                  # 電纜壓出的淺溝
            row.append(bm.verts.new((x, y, ZS + h - dip + (.5 if abs(y) < .01 else 0) * 0)))
        V.append(row)
    for a in range(nx):
        for c in range(ny):
            bm.faces.new((V[a][c], V[a + 1][c], V[a + 1][c + 1], V[a][c + 1]))


solid("sand", sand_fill, SAND, 0, None, C_IN)


def rocks_fill(bm):
    rg = random.Random(21)
    for _ in range(90):
        x, y = rg.uniform(-15, LX + 15), rg.choice((-1, 1)) * rg.uniform(2.6, 30)
        if y > 1.5 and (x < 14 or x > LX - 14):
            continue
        r_ = rg.uniform(.25, 1.5) * (1.8 if abs(y) > 12 else 1)
        vs = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r_)["verts"]
        for v in vs:
            n_ = v.co.normalized()
            v.co *= 1 + .22 * math.sin(5 * n_.x + 3 * n_.y + x) + .15 * math.sin(7 * n_.z + 2 * n_.x + y)
            v.co.z *= .62
        bmesh.ops.translate(bm, vec=Vector((x, y, ZS + r_ * .18)), verts=vs)


solid("rocks", rocks_fill, ROCK, 0, None, C_IN)


def snow_fill(bm):
    rg = random.Random(5)
    for _ in range(520):
        p = Vector((rg.uniform(8, LX - 8), rg.uniform(-26, 24), rg.uniform(ZS + .5, -38)))
        if -13 < p.y < -1.5 and p.z < -52:
            continue
        bmesh.ops.translate(bm, vec=p, verts=bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rg.uniform(.02, .055))["verts"])


SNOWO = solid("snow", snow_fill, SNOW, 0, None, C_IN)

PLINTH_AFTER = True
QB = []
QUAY = fogged(_craft.paint("quay", (0.05, 0.055, 0.06), .85, 0, grime=.55, scale=.35, micro=.25))
for side in range(2):
    sx, ox = (1, 0) if side == 0 else (-1, LX)
    xa, xb = sorted((ox + sx * 12.6, ox + sx * 14.4))
    solid("quay%d" % side, lambda bm: [box(bm, (xa, -3.5, -62.6), (xb, 40, 21)), box(bm, (xa - .25, -3.75, -62.6), (xb + .25, 40, -60.2))], QUAY, .12, None, C_IN)
    solid("plinth%d" % side, lambda bm: [box(bm, (ox - 13.2, -1.9, -62.6), (ox + 13.2, 1.8, -60.7)), box(bm, (ox - 13.2, -1.2, -60.7), (ox + 13.2, 1.8, -60.2))], QUAY, .08, None, C_IN)
    QB.append(solid("quay_band%d" % side, lambda bm: [box(bm, (xa - .08, -3.58, z), (xb + .08, 40, z + .22)) for z in range(-56, 21, 6)], QUAY, .04, None, C_IN))
    solid("quay_gland%d" % side, lambda bm: [lathe(bm, [(1.3, x - .3), (1.75, x - .3), (1.75, x + .3), (1.3, x + .3)], 28, "X", (0, 0, -59.93)) for x in (xa - .1, xb + .1)], BARE, .04, None, C_IN, worn=False)

ZK = -60.0                                 # 電纜中心
KA, KB = 33.0, 53.0                        # 剝開的那一段
COPPER = metal("copper", (0.72, 0.30, 0.12), rough=(.22, .38), brush=8, scratch=.02, grime=.08)
ALUB = metal("alub", (0.62, 0.64, 0.66), rough=(.16, .3), brush=30, scratch=.03, grime=.04)
STEEL = metal("steel", (0.34, 0.35, 0.37), rough=(.3, .46), brush=12, scratch=.03, grime=.12)
POLY = plastic("polycarb", (0.78, 0.78, 0.72), .42, .2)
JELLY = plastic("jelly", (0.55, 0.36, 0.10), .18, .6)
FIBM = emis("fiber", (0.45, 0.75, 1.0), .28)


def cable_pts(side):
    sx, ox = (1, 0) if side == 0 else (-1, LX)
    return [(ox + sx * x, 0, z) for x, z in ((3.3, -55), (4.6, -55.05), (6.2, -55.8), (8, -57.6), (10, -59.2), (12.5, -59.9), (15, ZK))]


for side, xe in ((0, KA), (1, KB)):
    pts = catmull(cable_pts(side), 8) + [Vector((xe, 0, ZK))]
    solid("cable_jacket%d" % side, lambda bm: tube(bm, pts, 1.25, 28), JACKET, 0, None, C_IN)
for a, b_ in ((KA - .3, KA + 2.4), (KB - 2.4, KB + .3)):      # 一層一層剝開
    solid("cab_steelcore", lambda bm: cylX(bm, a, b_, 1.0, (0, ZK), 40), STEEL, 0, None, C_IN)

    def strands(bm):
        for q in range(18):
            a0 = math.tau * q / 18
            tube(bm, [(x, 1.08 * math.cos(a0 + .35 * (x - a)), ZK + 1.08 * math.sin(a0 + .35 * (x - a))) for x in [a + (b_ - a) * j / 8 for j in range(9)]], .125, 8)
    solid("cab_strands", strands, STEEL, 0, None, C_IN)
for r_, m, d in ((.86, ALUB, 3.7), (.72, POLY, 4.9), (.54, COPPER, 6.0), (.38, JELLY, 7.0)):
    for a, b_ in ((KA + .5, KA + d), (KB - d, KB - .5)):
        solid("cab_layer", lambda bm: cylX(bm, a, b_, r_, (0, ZK), 40), m, .015 if r_ > .4 else 0, None, C_IN, worn=False)
FIB = [(.23 * math.cos(math.tau * q / 8 + .2), .23 * math.sin(math.tau * q / 8 + .2)) for q in range(8)]
solid("cab_fibers", lambda bm: [tube(bm, [(KA + 6.5, y, ZK + z), (KB - 6.5, y, ZK + z)], .055, 10) for y, z in FIB], FIBM, 0, None, C_IN)
for r_, d in ((.86, 3.7), (.72, 4.9), (.54, 6.0), (.38, 7.0)):
    for x in (KA + d - .06, KB - d + .06):
        solid("cab_lip", lambda bm: lathe(bm, [(r_ - .01, x - .06), (r_ + .035, x - .06), (r_ + .035, x + .06), (r_ - .01, x + .06)], 36, "X", (0, 0, ZK)), BARE, .01, None, C_IN, worn=False)
for a, b_ in ((KA + 4.95, KA + 5.9), (KB - 5.9, KB - 4.95)):
    solid("cab_seam", lambda bm: tube(bm, [(a, -.54 * .6, ZK + .54 * .8), (b_, -.54 * .6, ZK + .54 * .8)], .022, 8), DARK, 0, None, C_IN, worn=False)
for x0_ in (KA + 3.85, KB - 4.75):
    solid("cab_mark", lambda bm: [lathe(bm, [(.715, x0_ + .3 * q), (.726, x0_ + .3 * q), (.726, x0_ + .3 * q + .1), (.715, x0_ + .3 * q + .1)], 36, "X", (0, 0, ZK)) for q in range(3)], RUB, 0, None, C_IN, worn=False)
XW = (KA + 7.0, KB - 7.0)                  # 光纖露出來的範圍
# 固定電纜的卡箍（剝開段兩端）
for x in (KA - 1.2, KB + 1.2):
    solid("cab_clamp", lambda bm: lathe(bm, [(1.25, x - .35), (1.42, x - .35), (1.42, x + .35), (1.25, x + .35)], 32, "X", (0, 0, ZK)), BARE, .03, None, C_IN, worn=False)

# 光的脈衝：一個封包＝四條光纖裡一串橘色的光，上面飄著它的編號
PULM = emis("pulse", OR, 16.0)
TAGM = emis("ptag", (1.0, .42, .10), 2.6)
PULSES = {}
FLAGBG = emis("flag_bg", (0.02, 0.09, 0.26), 1.0)
for i in ORDER:
    e = empty_in("pulse%d" % (i + 1), C_IN)
    solid("pulse_m%d" % i, lambda bm: [tube(bm, [(-1.15 + .12 * (q % 3), FIB[q][0], FIB[q][1]), (1.0 + .12 * (q % 3), FIB[q][0], FIB[q][1])], .10, 10) for q in range(8)], PULM, 0, e, C_IN)
    ld = bpy.data.lights.new("pl%d" % i, "POINT"); ld.color = (1.0, .35, .08); ld.energy = 0; ld.shadow_soft_size = .3; ld.use_shadow = False
    lo = bpy.data.objects.new("pl%d" % i, ld); C_IN.objects.link(lo); lo.parent = e; lo.location = (0, -.5, .6)
    tg = empty_in("flag%d" % i, C_IN)
    solid("flag_p%d" % i, rslab(0, 0, .62, .48, .17, -.05, .05), FLAGBG, .025, tg, C_IN, worn=False)
    text(str(i + 1), .64, WHITE, (0, -.07, -.01), tg, C_IN, bold=.02)
    st_ = solid("flag_s%d" % i, lambda bm: cylZ(bm, 0, 1, .035, (0, 0), 8), BARE, 0, None, C_IN)
    rg_ = solid("pulse_ring%d" % i, lambda bm: lathe(bm, [(1.27, -.30), (1.33, -.12), (1.33, .12), (1.27, .30)], 28, "X"), PULM, 0, None, C_IN)
    PULSES[i] = (e, ld, tg, rg_, st_)
CAB = [Vector(p) for p in catmull(cable_pts(0), 8)] + [Vector(p) for p in reversed(catmull(cable_pts(1), 8))]
CAB_S = [0.0]
for a_, b_ in zip(CAB, CAB[1:]):
    CAB_S.append(CAB_S[-1] + (b_ - a_).length)


def cab_at(u):
    d = max(0.0, min(1.0, u)) * CAB_S[-1]
    for j in range(len(CAB_S) - 1):
        if CAB_S[j + 1] >= d:
            return CAB[j].lerp(CAB[j + 1], (d - CAB_S[j]) / max(1e-9, CAB_S[j + 1] - CAB_S[j]))
    return CAB[-1]


NACKM = emis("nack", OR, 5.0)
NACK = empty_in("nack", C_IN)
solid("nack_ring", ring_fill(.62, .62, .3, .10, -.04, .04), NACKM, 0, NACK, C_IN)
text("5?", .62, NACKM, (0, -.02, 0), NACK, C_IN, bold=.03, ext=.01)
NACK_S = 1.6

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.42, 0.55, 0.80, 1)
wn, wl = world.node_tree.nodes, world.node_tree.links     # 鏡頭直接看到的背景另外給色，環境光只拿來補光
bk = wn.new("ShaderNodeBackground"); bk.inputs[0].default_value = (.0015, .003, .007, 1)
wm = wn.new("ShaderNodeMixShader"); wl.new(wn.new("ShaderNodeLightPath").outputs["Is Camera Ray"], wm.inputs[0])
wl.new(bg.outputs[0], wm.inputs[1]); wl.new(bk.outputs[0], wm.inputs[2])
wl.new(wm.outputs[0], next(n for n in wn if n.type == "OUTPUT_WORLD").inputs[0])
L_IN, L_SEA = empty("lin"), empty("lsea")
L_OUT = [empty("lout0"), empty("lout1", (LX, 0, 0))]
LIGHTS = []
WARM = {"in_key": ((.92, .96, 1.0), (1.0, .80, .58)), "in_fill": ((.60, .78, 1.0), (1.0, .72, .50)), "in_low": ((.80, .90, 1.0), (1.0, .82, .62))}


def area(name, loc, aim, size, power, col, root, kind):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc; ob.parent = root
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    ld.use_shadow_jitter = True
    LIGHTS.append((ld, P.get(name, power), kind)); stat("lights")


area("in_key", (-14, -10, 13), (0, 0, 0), 6, 14000, (.92, .96, 1.0), L_IN, "in")
area("in_fill", (10, -18, -4), (0, 0, -1), 10, 1800, (.60, .78, 1.0), L_IN, "in")
area("in_low", (-7, -13, -13), (0, 0, -6), 7, 1500, (.80, .90, 1.0), L_IN, "in")
area("in_rim", (12, -4, -8), (0, 0, 0), 8, 8000, (1.0, .62, .32), L_IN, "in")
area("sea_top", (-4, -6, 26), (0, 0, 0), 22, 5200, (.30, .72, 1.0), L_SEA, "sea")
area("sea_side", (-14, -16, 6), (0, 0, 0), 10, 5200, (.55, .85, 1.0), L_SEA, "sea")
area("sea_warm", (9, 5, 4), (0, 0, 0), 5, 5200, (1.0, .70, .45), L_SEA, "sea")
for s in range(2):
    area("out_key", (-16, -12, 22), (0, 0, 8), 8, 7000, (1.0, .90, .76), L_OUT[s], "out%d" % s)
    area("out_fill", (16, -18, 12), (0, 0, 7), 12, 1500, (.50, .68, 1.0), L_OUT[s], "out%d" % s)
    area("out_rim", (12, 14, 20), (0, 0, 8), 6, 4200, (1.0, .60, .30), L_OUT[s], "out%d" % s)

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 500; cam.data.clip_start = 1.0
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
WIDE = ((0, -17.6, ZC - .5), (0, 0, ZC - .66))    # 第 1 格和最後一格：畫面裡只有照片
SHOTS = [(1, *WIDE), (24, (-.2, -18.0, ZC - .3), (0, 0, ZC + .1)), (40, (-.5, -17.8, ZC - .2), (0, 0, ZC + .05)), (60, (-3.0, -19.8, -1), (0, 0, -5)),
         (80, (-5.4, -22.3, -11), (.3, 0, -12.5)), (90, (-2.4, -22.3, -18.5), (3.3, 0, -20.5)), (100, (-5.0, -20.6, -29), (.6, 0, -32.5)), (120, (-4.8, -20.6, -31.5), (.7, 0, -34.5)),
         (136, (-2.2, -23.8, -47), (.8, 0, -51)), (152, (9, -21, -54), (6.5, 0, -56.5)), (168, (29.7, -4.8, -58.5), (38.3, 0, ZK + .7)), (212, (30.9, -4.7, -58.6), (39.5, 0, ZK + .7)),
         (224, (62, -9, -56.5), (72, 0, -59.6)), (234, (LX - 9, -21, -54), (LX - 4.5, 0, -56.5)), (244, (LX - 3, -24, -49.5), (LX, 0, -51.5)),
         (258, (LX - 6.2, -24.3, -24), (LX, 0, -20)), (276, (LX - 1, -21.5, ZC - 1.6), (LX, 0, ZC - .5)), (310, (LX + .5, -19.6, ZC - .2), (LX, 0, ZC - .1)),
         (336, (LX + .6, -26, 5.0), (LX, 0, 5.2)), (352, (LX + .6, -31, 3.4), (LX, 0, 3.0)), (384, (LX + .3, -17.2, ZC - .4), (LX, 0, ZC - .66)), (410, (LX - 4, -26, ZC + 1.8), (LX, 0, ZC - .2)),
         (430, (LX - 5, -27.5, ZC + 2.0), (LX, 0, ZC - .3)), (458, (LX - .2, -17.95, ZC - .45), (LX, 0, ZC - .64)), (NF + 1, (WIDE[0][0] + LX, WIDE[0][1], WIDE[0][2]), (LX, 0, ZC - .66))]
SHOTS = P.get("shots") and [tuple(s) for s in P["shots"]] or SHOTS
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(6):
    ys = [(list(s[1]) + list(s[2]))[comp] for s in SHOTS]
    ms_ = pchip_slopes(_SX, ys, end_zero=False)
    ms_[0] = ms_[-1] = .5 * ((ys[1] - ys[0]) / (_SX[1] - _SX[0]) + (ys[-1] - ys[-2]) / (_SX[-1] - _SX[-2]))      # 循環：頭尾同速
    CURVES.append((ys, ms_))


def mixc(a, b_, t):
    return [x + (y - x) * t for x, y in zip(a, b_)]


def snap(f, t, n=9):                       # 卡進去：過頭一點點再回來
    x = max(0.0, min(1.0, (f - t) / n))
    return 0.0 if x <= 0 else 1 + 1.9 * (x - 1) ** 3 + .9 * (x - 1) ** 2


LIFT = 1.1
FNOW = 0.0
SHUT0 = 0.0
TOP_B = Vector((LX, -.75, -1.6))


def tile_state(i, f, spare=False):
    """回傳 (位置, 縮放, 外框 0–1, 轉角, 看不看得到)。"""
    hA, hB = home(i, 0), home(i, 1)
    kc = ramp(f, 6 + i, 13 + i)
    rot = (0, 0, 0)
    if spare:
        b, c = RB, RC
    else:
        b, c = TB[i], TC[i]
        if f < T0[i]:                      # 還在手機上：往前浮起來、套上外框
            return hA + Vector((0, -LIFT * kc, 0)), 1 - .07 * kc, kc, rot, True
        a = TA[i]
        if f < T0[i] + T_RIDE:             # 離開手機，滑到軌道起點
            t = ss((f - T0[i]) / T_RIDE)
            p0 = hA + Vector((0, -LIFT, 0)); p1 = Vector((0, YT, ROUTES[0][0].y))
            p = p0.lerp(p1, t) + Vector((0, -3.0 * math.sin(math.pi * t), 0))
            return p, .93, 1, rot, True
        if f < a or i == DROPI:
            pr = (f - T0[i] - T_RIDE) / (DUR[ROUTE[i]] - T_RIDE)
            if i == DROPI and f > F_STOP:  # 路由器滿了：停在門口進不去，被推開、掉下去
                q = along(ROUTE[i], frac_at(ROUTE[i], BUSY + Vector((0, 3.25))))
                if f <= F_DROP:
                    return Vector((q.x + .06 * math.sin(f * 2.1), YT, q.y + .10 * abs(math.sin((f - F_STOP) * .8)))), .93, 1, rot, True
                u = f - F_DROP
                k = (1 - ramp(u, 14, 27)) * (1 - .42 * ss(u / 10))            # 正面朝鏡頭（只繞 Y 轉，編號一直看得到），從路由器前面掉下去
                return Vector((q.x - 4.05 * ss(u / 8), YT - 2.9 * ss(u / 7), q.y + .7 * math.sin(min(1, u / 8) * math.pi) - 7.6 * ss((u - 5) / 19) - .05 * max(0, u - 24))), .93 * max(.001, k), 1, (0, .4 * ss(u / 10), 0), k > .01
            q = along(ROUTE[i], pr)
            return Vector((q.x, YT, q.y)), .93, 1, rot, True
        if f < a + 9:                      # 沉進發射站（整塊沒入機殼裡）
            t = (f - a) / 9
            return Vector((0, YT, -51 - 3.8 * ss(t))), .93, 1, rot, True
        if f < b:
            return hB, 1, 0, rot, False    # 在電纜裡：是光
    if f < b:
        return hB, 1, 0, rot, False
    kz = 1 - ramp(f, c + 2, c + 8)        # 落定後外框收掉
    t = (f - b) / (c - b)
    sp = .55 if spare else .68              # 重送的那塊：飛進格子這段給足 1 秒以上
    if t < sp:                             # 從接收站升出來，沿著軌道往上
        ztop = 1.6 if spare else TOP_B.z
        z0_ = -22.0 if spare else -54.8
        z = z0_ + (ztop - z0_) * (t / sp)
        return Vector((LX, YT, z)), .93, 1, rot, True
    if f < c:                              # 離開軌道，飛向自己的格子
        u = ss((t - sp) / (1 - sp))
        p0 = Vector((LX, YT, 1.6 if spare else TOP_B.z)); p1 = hB + Vector((0, -LIFT, 0))
        return p0.lerp(p1, u) + Vector((0, -3.0 * math.sin(math.pi * u), 0)), .93, 1, rot, True
    return hB + Vector((0, -LIFT * kz, 0)), .93 + .07 * (1 - kz), kz, rot, True


def ndc(p):                                # 世界座標 → 畫面座標（0–1），直式：感光元件 36 對高
    q = CAMI @ Vector(p)
    k = cam.data.lens / 36.0 / max(1e-6, -q.z)
    return .5 + q.x * k * sc.render.resolution_y / sc.render.resolution_x, .5 + q.y * k


def edge_k(p, a=.03, b=.17):
    nx = ndc(p)[0]
    return ramp(min(nx, 1 - nx), a, b)


def apply_tile(tl, st):
    p, s, kc, rot, vis = st
    if not (tl["i"] == DROPI and tl is not SPARE and F_STOP < FNOW < F_DROP + 40):
        s = s * max(.001, edge_k(p))
    tl["e"].location = p; tl["e"].scale = (s, s, s); tl["e"].rotation_euler = rot
    tl["car"].scale = (.86 + .14 * kc,) * 3
    for o in tl["e"].children_recursive:
        if o.type == "MESH":
            o.hide_render = (not vis) or (kc < .05 and o.parent is tl["car"])


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    inside = not (F_OUT <= f < F_BACK)
    C_OUT.hide_render = inside
    C_IN.hide_render = not inside
    sea = ramp(f, 132, 158) * (1 - ramp(f, 224, 246))
    # 相機
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    hk = P.get("shake", .0016) * (la - tt).length
    la = la + Vector((math.sin(math.tau * f / 117) + .5 * math.sin(math.tau * f / 52 + 1), 0, math.sin(math.tau * f / 78 + 4))) * hk      # 週期整除 468
    cam.location = la; tgt.location = tt; cam.data.lens = P.get("lens", 50)
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    global CAMI, FNOW
    FNOW = f
    CAMI = (Matrix.Translation(la) @ cam.rotation_euler.to_matrix().to_4x4()).inverted()
    cam.data.dof.aperture_fstop = (P.get("fstop_in", .45) + 3.5 * ramp(f, 156, 168) * (1 - ramp(f, 212, 224))) if inside else P.get("fstop_out", .17)      # 海纜特寫靠很近：光圈收一點
    # 光
    L_IN.location = tt; L_SEA.location = tt
    near_b = True
    for ld, pw, kind in LIGHTS:
        k = {"in": (1 - .88 * sea) if inside else 0, "sea": sea if inside else 0,
             "out0": 0 if inside or near_b else 1, "out1": 0 if inside or not near_b else 1}[kind]
        ld.energy = pw * k
        if kind == "in" and ld.name in WARM:   # 接收端整段偏暖，和寄的那一端分得開
            ld.color = mixc(WARM[ld.name][0], WARM[ld.name][1], ramp(tt.x, LX * .4, LX * .6) * (1 - ramp(f, 400, 458)))
    bg.inputs["Strength"].default_value = (.10 + .10 * sea) if inside else .32
    bk.inputs[0].default_value = (*mixc((.0015, .003, .007), WATER, sea), 1) if inside else (.30, .34, .36, 1)
    CAUS.outputs[0].default_value = f * .012
    for o in QB:
        o.hide_render = 150 < f < 232
    if sc.render.use_motion_blur:
        sc.render.motion_blur_shutter = SHUT0 * (1 - .8 * max(bump(f, 244, 250, 270, 278), bump(f, 346, 350, 358, 364), bump(f, 212, 215, 222, 226)))
    SNOWO.location = (.004 * f, 0, .35 * math.sin(math.tau * f / 468))
    # 送出鍵
    for s, (bt, m) in enumerate(zip(SENDBTN, S_SEND)):
        k = bump(f, 1, 4, 6, 14) if s == 0 else 0
        bt.scale = (1 + .35 * k, 1, 1 + .35 * k); strength(m).default_value = 1.0 + 3.0 * k
    # 封包
    for tl in TILES:
        apply_tile(tl, tile_state(tl["i"], f))
    apply_tile(SPARE, tile_state(DROPI, f, True))
    kd = bump(f, F_DROP - 4, F_DROP + 1, F_DROP + 22, F_DROP + 30) + 1.6 * bump(f, RC - 1, RC + 1, RC + 3, RC + 10)
    nodes_of(PHOTO5)[3].inputs["Emission Strength"].default_value = 1.0 - .82 * ramp(f, F_DROP + 3, F_DROP + 12)
    for m in (FRAME5,):
        nodes_of(m)[3].inputs["Emission Strength"].default_value = 2.2 * kd
    for q, m in enumerate(BUSYMS):         # 別的流量把排隊的位子一格一格占滿，滿了之後才慢慢消化
        on = bump(f, F_DROP - 34 + 8 * q, F_DROP - 30 + 8 * q, F_DROP + 26 + 9 * q, F_DROP + 31 + 9 * q)
        nodes_of(m)[3].inputs["Emission Color"].default_value = (*mixc(CY, OR, on), 1); strength(m).default_value = .3 + (2.6 + 1.6 * kd) * on
    # 路由器箭頭：指向剛經過的封包要走的那一邊
    for name, ev in FORKS.items():
        a_, m = ARROWS[name]
        th = ev[0][1]; hot = 0.0
        for (t, an) in ev:
            th = th + (an - th) * ramp(f, t - 5, t - 1)
            hot = max(hot, bump(f, t - 4, t - 1, t + 1, t + 5))
        a_.rotation_euler = (0, th, 0)
        nodes_of(m)[3].inputs["Emission Color"].default_value = (*mixc(CY, OR, hot), 1); strength(m).default_value = 2.4 + 2.0 * hot
    # 發射站、接收站的鏡頭
    strength(TXM[0]).default_value = 1.4 + 9 * max(bump(f, TA[i] + 2, TA[i] + 6, TA[i] + 7, TA[i] + 11) for i in ORDER)
    strength(TXM[1]).default_value = 1.4 + 9 * max(max(bump(f, TB[i] - 6, TB[i] - 2, TB[i], TB[i] + 4) for i in ORDER), bump(f, RB - 6, RB - 2, RB, RB + 4))
    # 光的脈衝
    camq = cam.rotation_euler.to_matrix().to_4x4() @ Matrix.Rotation(-math.pi / 2, 4, "X")
    for i, (e, ld, tg, rg_, st_) in PULSES.items():
        u = (f - TA[i] - 9) / (TCAB - 9)
        q = cab_at(u); x = q.x
        live = 0 < u < 1
        on = XW[0] - 2.6 < x < XW[1] + 2.6
        e.location = (x, 0, ZK)
        for o in e.children:
            o.hide_render = not on
        kv = bump(x, XW[0] - 1.5, XW[0] + .5, XW[1] - .5, XW[1] + 1.5)
        ld.energy = 30 * kv
        bare = KA < x < KB           # 剝開的那一段：光在光纖裡，不畫外面那一圈
        dk = min(x - KA, KB - x)
        lr = 1.3 if not bare else next((r2 for d2, r2 in ((2.4, 1.24), (3.7, .90), (4.9, .76), (6.0, .58), (7.0, .42)) if dk < d2), 0)
        rg_.hide_render = (not live) or bare
        rg_.scale = (1 if lr > 1 else .55, lr / 1.3, lr / 1.3)
        tan = (cab_at(u + .004) - cab_at(u - .004)).normalized()
        rg_.location = q; rg_.rotation_euler = tan.to_track_quat("X", "Z").to_euler()
        top = 1.3 if not bare else (lr + .04 if lr else .36)
        fs_ = max(.5, min(1.0, (cam.location - q).length / 20))
        hz = top + .33 + .45 * fs_
        fs_ = fs_ * max(.001, edge_k(q, .01, .09)) * max(.001, 1 - ramp((cam.location - q).length, 21, 26) * sea)
        st_.hide_render = not live; st_.location = (q.x, 0, q.z + top); st_.scale = (min(1, fs_ * 2.5), min(1, fs_ * 2.5), max(.05, hz - .46 * fs_ - top))
        for o in tg.children:
            o.hide_render = not live
        tg.matrix_world = Matrix.Translation((q.x, 0, q.z + hz)) @ camq @ Matrix.Scale(fs_, 4)
    # 第 5 塊一直沒到：收的那支往回送「還在等 5」
    kn = bump(f, 313, 317, 341, 348)
    hq = home(DROPI, 1)
    NACK.location = (hq.x + 2.1 * (1 - ss((f - 317) / 14)) + (LX - hq.x) * ramp(f, 326, 336), -1.4, hq.z + (ZC - 7.5 - hq.z) * ss((f - 317) / 16) - 7.0 * ramp(f, 332, 348))
    NACK.scale = (max(.001, kn * NACK_S),) * 3
    for o in NACK.children:
        o.hide_render = kn < .02
    # 收的那支：空格的編號；第 5 格等不到，亮橘色
    for i, m in enumerate(SLOTM):
        miss = bump(f, STATS["last_land"] + 2, STATS["last_land"] + 10, RC, RC + 6) if i == DROPI else 0
        nodes_of(m)[3].inputs["Emission Color"].default_value = (*mixc(CY, OR, miss), 1)
        strength(m).default_value = .5 + miss * (7.0 + 3.0 * math.sin(f * .55))
        if i == DROPI:
            strength(MISSM).default_value = miss * (.55 + .30 * math.sin(f * .55))
            MISS[0].hide_render = miss < .01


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
    SHUT0 = r.motion_blur_shutter = P.get("shutter", 0.28 * 24 / P.get("out_fps", 24))
    try:
        sc.eevee.motion_blur_steps = P.get("mb_steps", 2)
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
r.image_settings.file_format = "PNG"
if P.get("anim"):   # 60 格輸出：handler 照小數格算，見 _smooth.py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _smooth
    for i, t in _smooth.out_times(FR0, FR1, 24, P.get("out_fps", 24)):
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
