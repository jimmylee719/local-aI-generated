import bisect
"""一束光在六邊形鏡箱裡反彈，會不會填滿？（2027-01-02，頻道 A「Wrecktonic」，20 秒循環格式）。
真實情境：光學桌上三個一樣的正六邊形鏡箱（外接圓半徑 30 cm），各有一支雷射從下邊正中間射進去，只有發射角度不一樣：
  60°      → 3 次反彈就回到原路（三角形），之後一直重畫同一條
  46.1°    → 24 次反彈後回到原路（tan = 3√3/5，是六邊形格子的「有理方向」）
  45°      → 不會回到原路（tan = 1，對 √3 是無理數），越畫越滿
路徑由 _hex_sim.py 算（入射角＝反射角，理想鏡子不損耗、入口當成鏡面）；畫過的面積比例是把 1.5 cm 寬的光跡蓋在格子上數出來的。
三束光速度一樣、走的總長一樣（54 公尺）；第 250 格以後是縮時（越走越快）。光跡＝到目前為止走過的路，像長時間曝光。
最後三支雷射關掉、光跡淡掉，接回第 1 格。單位 1 = 10 cm，觀眾在 -Y 上方。
用法：Blender -b --factory-startup -noaudio -P world_phys_hex_light.py -- params.json outdir
"""

import bpy, bmesh, math, json, sys, os, time, random
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = os.path.abspath(argv[1])
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft, _hex_sim

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
NF = 468
_fr = list(P.get("frames", [1, NF]))
FR0, FR1 = _fr[0], _fr[-1]        # 構圖檢查只給一格
sc.frame_start, sc.frame_end = 1, NF
STATS = {}

# ---------------- 物理：三條路徑、時間表、覆蓋比例 ----------------
R = 3.0
HH = math.sqrt(3) * R / 2
W = 0.15                                   # 光跡寬 1.5 cm
ANG = [60.0, math.degrees(math.atan(3 * math.sqrt(3) / 5)), 45.0]
NAME = ["60°", "46°", "45°"]
COL = [(1.0, 0.13, 0.02), (0.05, 1.0, 0.14), (0.012, 0.17, 1.0)]
CY = [0.0, 6.9, 13.8]                      # 三個鏡箱的中心（往遠處排）
V0, F_FAST, F_STOP, F_FADE = 0.42, 250, 404, 446
S_TOT = 540.0
A2 = (S_TOT - V0 * (F_STOP - 1)) / (F_STOP - F_FAST) ** 2


def s_of(f):                               # 光走了多遠（三束一樣）
    f = max(1.0, min(float(F_STOP), f))
    return V0 * (f - 1) + (A2 * (f - F_FAST) ** 2 if f > F_FAST else 0.0) + .6


PATHS = []
for k in range(3):
    pts, acc = _hex_sim.trace(R, 0.0, ANG[k], S_TOT + 1.0)
    cov = _hex_sim.coverage(R, pts, acc, W, [s_of(f) for f in range(1, NF + 1)], n=P.get("grid", 240))
    per = _hex_sim.period(R, 0.0, ANG[k])
    PATHS.append(dict(pts=pts, acc=acc, cov=cov, per=per))
    STATS["angle_%d" % k] = round(ANG[k], 2)
    STATS["period_bounces_%d" % k] = per[0] if per else None
    STATS["cover_pct_%d" % k] = round(100 * cov[F_STOP - 1], 1)
    STATS["bounces_%d" % k] = len(pts) - 2
STATS["total_m"] = round(S_TOT / 10, 1)
STATS["hex_side_cm"] = R * 10
STATS["trail_cm"] = W * 10


def at(k, s):
    pts, acc = PATHS[k]["pts"], PATHS[k]["acc"]
    lo, hi = 0, len(acc) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if acc[m] <= s:
            lo = m
        else:
            hi = m
    t = (s - acc[lo]) / max(1e-9, acc[hi] - acc[lo])
    t = max(0.0, min(1.0, t))
    return (pts[lo][0] + (pts[hi][0] - pts[lo][0]) * t, pts[lo][1] + (pts[hi][1] - pts[lo][1]) * t)


def ss(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ramp(f, a, b):
    return ss((f - a) / max(1e-6, b - a))


def bump(f, a, b, c, d):
    return ramp(f, a, b) * (1 - ramp(f, c, d))


# ---------------- 材質 ----------------
def nodes_of(m):
    nt = m.node_tree
    return nt, nt.nodes, nt.links, next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")


def new_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    return m


def emis(name, col, k):
    m = new_mat(name); b = nodes_of(m)[3]
    b.inputs["Base Color"].default_value = (*[c * .2 for c in col], 1)
    b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = k
    b.inputs["Specular IOR Level"].default_value = 0.0; b.inputs["Roughness"].default_value = .4
    return m


def strength(m):
    return nodes_of(m)[3].inputs["Emission Strength"]


def simple(name, col, rough, metal=0.0, coat=0.0):
    m = new_mat(name); b = nodes_of(m)[3]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    try:
        b.inputs["Coat Weight"].default_value = coat
    except KeyError:
        pass
    return m


ANOD = _craft.paint("anod", (0.012, 0.013, 0.016), .42, .85, grime=.22, scale=3.0, micro=.03)      # 光學桌：黑色陽極鋁
FRAME = _craft.paint("frame", (0.46, 0.47, 0.50), .30, 1.0, grime=.22, scale=2.4, micro=.03)
PLATE = _craft.paint("plate", (0.030, 0.032, 0.038), .45, .6, grime=.2, scale=2.4, micro=.03)          # 讀數牌：深色，字才跳得出來        # 鏡箱外框
STEELM = _craft.paint("steelm", (0.55, 0.56, 0.58), .26, 1.0, grime=.15, scale=5.0, micro=.02)
MIRROR = simple("mirror", (0.93, 0.95, 0.97), .035, 1.0)
GLASS = simple("floor", (0.010, 0.011, 0.014), .30, 0.0, .4)                                        # 鏡箱底：深色霧面板
BODY = _craft.paint("laser_body", (0.045, 0.05, 0.06), .36, .6, grime=.2, scale=3.0, micro=.03)
RUB = simple("rubber", (0.012, 0.012, 0.014), .6)
BRASS = simple("brass", (0.80, 0.55, 0.20), .28, 1.0)
WHITE = emis("white", (0.92, 0.96, 1.0), 1.6)
TRAIL = [emis("trail%d" % k, COL[k], 0.0) for k in range(3)]
TRAILN = [emis("trailn%d" % k, COL[k], 0.0) for k in range(3)]
LREC = 26.0                               # 最近這段（2.6 公尺）比較亮，舊的暗下去，畫滿了還看得出線條
HEADM = [emis("head%d" % k, tuple(.5 + .5 * c for c in COL[k]), 0.0) for k in range(3)]
GAUGE = [emis("gauge%d" % k, COL[k], 2.2) for k in range(3)]
LABEL = emis("label", (0.75, 0.78, 0.82), 1.1)
LENS = [emis("lens%d" % k, COL[k], 1.0) for k in range(3)]

C_MAIN = bpy.data.collections.new("main"); sc.collection.children.link(C_MAIN)


# ---------------- 幾何工具 ----------------
def obj(name, fill, mat, bev=0.0, smooth=True):
    bm = bmesh.new(); fill(bm)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); C_MAIN.objects.link(ob)
    if bev:
        md = ob.modifiers.new("bev", "BEVEL"); md.width = bev; md.segments = 2; md.limit_method = "ANGLE"; md.angle_limit = math.radians(40)
    if smooth:
        for p_ in me.polygons:
            p_.use_smooth = True
        try:
            md = ob.modifiers.new("wn", "WEIGHTED_NORMAL"); md.keep_sharp = True
        except Exception:
            pass
    STATS["objects"] = STATS.get("objects", 0) + 1
    return ob


def box(bm, lo, hi):
    vs = [bm.verts.new((x, y, z)) for z in (lo[2], hi[2]) for y in (lo[1], hi[1]) for x in (lo[0], hi[0])]
    for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        bm.faces.new([vs[i] for i in q])


def prism(bm, poly, z0, z1):
    a = [bm.verts.new((x, y, z0)) for x, y in poly]; b = [bm.verts.new((x, y, z1)) for x, y in poly]
    n = len(poly)
    bm.faces.new(list(reversed(a))); bm.faces.new(b)
    for i in range(n):
        bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))


def ring(bm, r0, r1, z0, z1, cy, n=6, rot=0.0, cx=0.0):
    """正 n 邊形的環（內外兩圈）。"""
    def pt(r, k):
        a = rot + math.tau * k / n
        return (cx + r * math.cos(a), cy + r * math.sin(a))
    lv = []
    for r, z in ((r0, z0), (r1, z0), (r1, z1), (r0, z1)):
        lv.append([bm.verts.new((*pt(r, k), z)) for k in range(n)])
    for j in range(4):
        a, b = lv[j], lv[(j + 1) % 4]
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))


def cyl(bm, c, r, z0, z1, n=20):
    prism(bm, [(c[0] + r * math.cos(math.tau * k / n), c[1] + r * math.sin(math.tau * k / n)) for k in range(n)], z0, z1)


FD = os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "fonts")
FONT = bpy.data.fonts.load(os.path.join(FD, "Inter.woff2"))


def text(s, size, mat, loc, rot=(0, 0, 0), align="CENTER"):
    cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.font = FONT; cu.size = size; cu.extrude = .012
    cu.offset = .012 * size; cu.align_x = align; cu.align_y = "CENTER"
    ob = bpy.data.objects.new("txt_" + s, cu); C_MAIN.objects.link(ob)
    ob.location = loc; ob.rotation_euler = rot; cu.materials.append(mat)
    return ob


# ---------------- 光學桌 ----------------
TX0, TX1, TY0, TY1 = -9.0, 9.0, -9.0, 24.0
obj("bench", lambda bm: box(bm, (TX0, TY0, -1.2), (TX1, TY1, 0.0)), ANOD, .06)
obj("bench_edge", lambda bm: [box(bm, (TX0 - .12, TY0 - .12, -1.5), (TX1 + .12, TY0, -.05)), box(bm, (TX0 - .12, TY0, -1.5), (TX0, TY1, -.05)), box(bm, (TX1, TY0, -1.5), (TX1 + .12, TY1, -.05))], STEELM, .03)


def holes(bm):                             # 每 2.5 cm 一個螺絲孔（不鏽鋼牙套，略高於桌面）
    for i in range(int((TX1 - TX0) / .5) - 1):
        for j in range(int((TY1 - TY0) / .5) - 1):
            x, y = TX0 + .5 * (i + 1), TY0 + .5 * (j + 1)
            if any(abs(y - cy) < HH + .5 and abs(x) < R + .5 for cy in CY):
                continue
            ring(bm, .045, .085, 0.0, .012, y, 8, 0.0, x)


obj("holes", holes, STEELM, 0, smooth=False)
obj("hole_dark", lambda bm: [cyl(bm, (TX0 + .5 * (i + 1), TY0 + .5 * (j + 1)), .046, 0.0, .004, 8) for i in range(int((TX1 - TX0) / .5) - 1) for j in range(int((TY1 - TY0) / .5) - 1)
                            if not any(abs(TY0 + .5 * (j + 1) - cy) < HH + .5 and abs(TX0 + .5 * (i + 1)) < R + .5 for cy in CY)], simple("hole", (0.002, 0.002, 0.002), .9), 0, smooth=False)

# ---------------- 三個鏡箱 ----------------
WH = 0.62                                  # 鏡牆高
ZT = 0.16                                  # 光跡高度
TRAILSN, APL = [], []
TRAILS, HEADS, PCT, GBAR, EMIT, CNT, PPL, CPL = [], [], [], [], [], [], [], []
for k, cy in enumerate(CY):
    obj("floor%d" % k, lambda bm: prism(bm, [(R * 1.001 * math.cos(math.tau * q / 6), cy + R * 1.001 * math.sin(math.tau * q / 6)) for q in range(6)], 0.0, .05), GLASS, 0)
    obj("mirror%d" % k, lambda bm: ring(bm, R, R + .03, .05, WH, cy), MIRROR, 0, smooth=False)
    obj("frame%d" % k, lambda bm: ring(bm, R + .03, R + .24, 0.0, WH + .03, cy), FRAME, .025, smooth=False)
    obj("cap%d" % k, lambda bm: ring(bm, R - .0, R + .27, WH + .03, WH + .07, cy), STEELM, .012, smooth=False)
    obj("base%d" % k, lambda bm: ring(bm, R + .24, R + .42, 0.0, .10, cy), STEELM, .02, smooth=False)
    obj("post%d" % k, lambda bm: [cyl(bm, ((R + .16) * math.cos(math.tau * q / 6), cy + (R + .16) * math.sin(math.tau * q / 6)), .17, 0.0, WH + .12, 18) for q in range(6)], FRAME, .02)
    obj("bolt%d" % k, lambda bm: [cyl(bm, ((R + .16) * math.cos(math.tau * q / 6), cy + (R + .16) * math.sin(math.tau * q / 6)), .075, WH + .12, WH + .17, 6) for q in range(6)]
        + [cyl(bm, ((R + .33) * math.cos(math.tau * (q + .5) / 6 + d_), cy + (R + .33) * math.sin(math.tau * (q + .5) / 6 + d_)), .05, .10, .135, 6) for q in range(6) for d_ in (-.28, 0, .28)], STEELM, .008)
    # 雷射模組：在下邊外面，對著發射方向；光從牆上一個小孔進去
    a = math.radians(ANG[k]); d = Vector((math.cos(a), math.sin(a), 0)); nrm = Vector((-d.y, d.x, 0))
    p0 = Vector((0, cy - HH, ZT))
    e = bpy.data.objects.new("emit%d" % k, None); C_MAIN.objects.link(e)
    e.location = p0 - d * .42; e.rotation_euler = (0, 0, a); e.scale = (.70, .70, .70)
    parts = [obj("las_body%d" % k, lambda bm: box(bm, (-1.55, -.20, -.12), (-.35, .20, .22)), BODY, .03),
             obj("las_fin%d" % k, lambda bm: [box(bm, (-1.45 + .16 * q, -.23, .22), (-1.37 + .16 * q, .23, .30)) for q in range(7)], STEELM, .008, smooth=False),
             obj("las_nose%d" % k, lambda bm: [box(bm, (-.35, -.11, -.06), (-.05, .11, .12))], STEELM, .02),
             obj("las_lens%d" % k, lambda bm: box(bm, (-.055, -.06, -.01), (-.04, .06, .07)), LENS[k], 0, smooth=False),
             obj("las_ring%d" % k, lambda bm: [box(bm, (-.62, -.215, -.125), (-.52, .215, .225))], BRASS, .01),
             obj("las_foot%d" % k, lambda bm: [box(bm, (-1.35, -.34, -.16), (-.55, .34, -.10))], STEELM, .015),
             obj("las_screw%d" % k, lambda bm: [cyl(bm, (x_, y_), .05, -.10, -.06, 6) for x_ in (-1.2, -.7) for y_ in (-.28, .28)], STEELM, .006)]
    for o in parts:
        o.parent = e
    cab = bpy.data.curves.new("cab%d" % k, "CURVE"); cab.dimensions = "3D"; cab.bevel_depth = .045; cab.bevel_resolution = 3
    sp = cab.splines.new("BEZIER"); sp.bezier_points.add(2)
    side = -1 if k != 1 else 1
    for bp, co in zip(sp.bezier_points, (e.location - d * 1.05 + Vector((0, 0, -.08)), e.location - d * 1.75 + nrm * side * .5 + Vector((0, 0, -.1)), Vector((side * 6.2, cy - HH - 1.2 + .5 * k, -.11)))):
        bp.co = co; bp.handle_left_type = bp.handle_right_type = "AUTO"
    cab.materials.append(RUB)
    C_MAIN.objects.link(bpy.data.objects.new("cab%d" % k, cab))
    EMIT.append(e)
    # 光跡：一條連續的曲線，畫到哪裡由 bevel_factor_end 決定
    cu = bpy.data.curves.new("trail%d" % k, "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = W / 2; cu.bevel_resolution = 2; cu.fill_mode = "FULL"
    cu.bevel_factor_mapping_start = cu.bevel_factor_mapping_end = "SPLINE"
    sp = cu.splines.new("POLY"); pts = PATHS[k]["pts"]; sp.points.add(len(pts) - 1)
    for pt_, (x, y) in zip(sp.points, pts):
        pt_.co = (x, cy + y, ZT, 1)
    cu.materials.append(TRAIL[k]); cu.bevel_factor_end = 0.0
    to = bpy.data.objects.new("trail%d" % k, cu); C_MAIN.objects.link(to)
    TRAILS.append((to, cu))
    cn = cu.copy(); cn.materials.clear(); cn.materials.append(TRAILN[k]); cn.bevel_depth = W / 2 * .98
    tn = bpy.data.objects.new("trailn%d" % k, cn); C_MAIN.objects.link(tn); tn.location = (0, 0, .012)
    TRAILSN.append((tn, cn))
    hd = obj("head%d" % k, lambda bm: bmesh.ops.create_icosphere(bm, subdivisions=2, radius=.13), HEADM[k], 0)
    ld = bpy.data.lights.new("hl%d" % k, "POINT"); ld.color = COL[k]; ld.energy = 0; ld.shadow_soft_size = .2
    lo = bpy.data.objects.new("hl%d" % k, ld); C_MAIN.objects.link(lo); lo.parent = hd; lo.location = (0, 0, .25)
    HEADS.append((hd, ld))
    # 角度牌（左下角）和「畫滿幾成」的讀數（右上角）：平放在桌面上
    PX = R + .20                               # 牌子中心離箱心多遠：要在角柱外面，鏡頭斜看才不會被框擋住
    ap = obj("ang_plate%d" % k, lambda bm: box(bm, (-.85, -.45, 0.0), (.85, .45, .06)), PLATE, .02)
    ap.location = (-PX, cy - HH + .40, 0)
    t_ = text(NAME[k], .66, emis("angt%d" % k, COL[k], 2.4), (0, 0, .075)); t_.parent = ap
    APL.append(ap)
    # 右上：蓋住的面積百分比。牌子原點在自己中心，全景時整塊放大（update 裡改 scale）
    pp = obj("pct_plate%d" % k, lambda bm: box(bm, (-.90, -.56, 0.0), (.90, .56, .06)), PLATE, .02)
    pp.location = (PX, cy + HH - .58, 0)
    t_ = text("0%", .60, emis("pctt%d" % k, COL[k], 2.6), (0, -.14, .075)); t_.parent = pp
    t2 = text("AREA LIT", .27, LABEL, (0, .34, .075)); t2.parent = pp
    PCT.append(t_); PPL.append(pp)
    # 左上：反彈次數；路線接回起點後改成 LOOP
    cp = obj("cnt_plate%d" % k, lambda bm: box(bm, (-.90, -.56, 0.0), (.90, .56, .06)), PLATE, .02)
    cp.location = (-PX, cy + HH - .58, 0)
    t_ = text("0", .56, emis("cntt%d" % k, COL[k], 2.6), (0, -.14, .075)); t_.parent = cp
    CNT.append(t_); CPL.append(cp)
    t_ = text("BOUNCES", .27, LABEL, (0, .34, .075)); t_.parent = cp
    # 右側直條：蓋住的面積比例
    obj("gauge_back%d" % k, lambda bm: box(bm, (R + .62, cy - HH + .45, 0.0), (R + 1.06, cy + HH - 1.45, .07)), PLATE, .02)
    gb = obj("gauge%d" % k, lambda bm: box(bm, (-.15, 0.0, .07), (.15, 1.0, .10)), GAUGE[k], 0, smooth=False)
    gb.location = (R + .84, cy - HH + .52, 0)
    GBAR.append(gb)
GLEN = 2 * HH - 2.04

# 桌邊的光學零件（沒用到的鏡座、支柱、電源盒），桌面才不會空
random.seed(7)
for q, (px, py) in enumerate([(-6.0, -1.8), (6.1, 4.8), (-6.1, 5.2), (-5.9, 11.8), (6.0, 11.6), (-5.6, 18.6), (5.4, 18.4), (6.0, -2.6), (2.3, 19.6), (-3.9, 20.4)]):
    rz = random.uniform(-.6, .6)
    base = obj("prop_base%d" % q, lambda bm: box(bm, (-.55, -.32, 0.0), (.55, .32, .12)), PLATE, .02)
    post = obj("prop_post%d" % q, lambda bm: [cyl(bm, (0, 0), .13, .12, 1.3, 20), cyl(bm, (0, 0), .19, .12, .30, 20)], STEELM, .01)
    if q % 2 == 0:
        head = obj("prop_mount%d" % q, lambda bm: [box(bm, (-.42, -.08, 1.1), (.42, .08, 1.95))], PLATE, .03)
        extra = obj("prop_glass%d" % q, lambda bm: [cyl(bm, (0, -.085), .30, 1.42, 1.44, 24)], MIRROR, 0)
        knob = obj("prop_knob%d" % q, lambda bm: [cyl(bm, (sx * .33, .10), .07, 1.2 + .55 * t_, 1.32 + .55 * t_, 10) for sx in (-1, 1) for t_ in (0, 1)], BRASS, .008)
        grp = [base, post, head, extra, knob]
    else:
        head = obj("prop_clamp%d" % q, lambda bm: [box(bm, (-.22, -.22, 1.05), (.22, .22, 1.35)), cyl(bm, (.30, 0), .06, 1.14, 1.26, 10)], PLATE, .03)
        grp = [base, post, head]
    for o in grp:
        o.location = (px, py, 0); o.rotation_euler = (0, 0, rz); o.scale = (1.3, 1.3, 1.3)
obj("psu", lambda bm: [box(bm, (-2.6, 18.9, 0.0), (.4, 20.5, .8))], PLATE, .05)
obj("psu_knobs", lambda bm: [cyl(bm, (-2.1 + .6 * q, 19.7), .16, .8, .93, 16) for q in range(4)], STEELM, .01)
obj("psu_led", lambda bm: [box(bm, (-.1, 19.3, .8), (.2, 19.45, .82))], GAUGE[1], 0, smooth=False)

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.05, 0.07, 0.11, 1); bg.inputs["Strength"].default_value = P.get("world", .95)
LIGHTS = []


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.color = col; ld.energy = P.get(name, power)
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    LIGHTS.append((ld, ld.energy))


area("key", (-9, -8, 14), (0, 6, 0), 9, 7000, (.80, .88, 1.0))
area("rim", (10, 22, 7), (0, 8, 0), 7, 7500, (1.0, .72, .48))
area("fill", (8, -10, 6), (0, 3, 0), 12, 1500, (.60, .75, 1.0))

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 50); cam.data.clip_start = .5; cam.data.clip_end = 300
cam.data.dof.use_dof = P.get("dof", True); cam.data.dof.aperture_fstop = P.get("fstop", 2.8)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
WIDE = ((0, -3.2, 33.6), (0, 8.5, 0))
SHOTS = [(1, *WIDE), (44, (0, -3.1, 33.4), (0, 8.5, 0)),
         (62, (-.3, -4.3, 22.7), (.1, .6, 0)), (112, (.5, -4.1, 22.3), (.1, .6, 0)),
         (130, (.5, 2.1, 22.7), (.1, 7.0, 0)), (192, (-.2, 2.3, 22.3), (.1, 7.0, 0)),
         (210, (-.2, 9.0, 22.7), (.1, 13.9, 0)), (330, (.4, 9.3, 21.7), (.1, 13.9, 0)), (394, (.5, 9.1, 22.5), (.1, 13.9, 0)),
         (422, (0, -3.1, 33.4), (0, 8.5, 0)), (NF + 1, *WIDE)]
SHOTS = P.get("shots") and [tuple(s) for s in P["shots"]] or SHOTS


def pchip_slopes(xs, ys):
    n = len(xs); h = [xs[i + 1] - xs[i] for i in range(n - 1)]; dl = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    for i in range(1, n - 1):
        if dl[i - 1] * dl[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / dl[i - 1] + w2 / dl[i])
    return m


def pchip_eval(xs, ys, ms, x):
    x = max(xs[0], min(xs[-1], x))
    i = max(0, min(len(xs) - 2, next((j for j in range(len(xs) - 1) if xs[j + 1] >= x), len(xs) - 2)))
    h = xs[i + 1] - xs[i]; t = (x - xs[i]) / h
    return ((2 * t ** 3 - 3 * t ** 2 + 1) * ys[i] + (t ** 3 - 2 * t ** 2 + t) * h * ms[i] + (-2 * t ** 3 + 3 * t ** 2) * ys[i + 1] + (t ** 3 - t ** 2) * h * ms[i + 1])


_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(6):
    ys = [(list(s[1]) + list(s[2]))[comp] for s in SHOTS]
    CURVES.append((ys, pchip_slopes(_SX, ys)))
SHUT0 = 0.0


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    cam.location = la; tgt.location = tt
    cam.rotation_euler = (tt - la).to_track_quat("-Z", "Y").to_euler()
    s = s_of(f)
    wide = max(0.0, min(1.0, 1 - ramp(f, 46, 60) + ramp(f, 396, 420)))
    fade = 1 - ramp(f, F_FADE, NF - 2)      # 雷射關掉、光跡淡掉 → 接回第 1 格
    on = ramp(f, 0, 3) * fade
    fi = max(0, min(NF - 1, int(f) - 1)); ft = f - int(f)
    for k in range(3):
        to, cu = TRAILS[k]
        cu.bevel_factor_end = min(1.0, s / PATHS[k]["acc"][-1])
        cu.bevel_factor_start = 0.0
        to.hide_render = fade < .004
        strength(TRAIL[k]).default_value = P.get("trail_old", .62) * fade
        tn, cn = TRAILSN[k]; Lk = PATHS[k]["acc"][-1]
        cn.bevel_factor_end = min(1.0, s / Lk); cn.bevel_factor_start = max(0.0, (s - LREC) / Lk)
        tn.hide_render = fade < .004
        strength(TRAILN[k]).default_value = P.get("trail", 1.9) * fade
        x, y = at(k, s)
        hd, ld = HEADS[k]
        hd.location = (x, CY[k] + y, ZT)
        live = f < F_STOP
        hd.hide_render = (not live) or fade < .01
        strength(HEADM[k]).default_value = 14.0 * on
        ld.energy = 45.0 * on * (1 if live else .25)
        strength(LENS[k]).default_value = 1.0 + 9.0 * on * (1 if live else 0)
        c0 = PATHS[k]["cov"][fi]; c1 = PATHS[k]["cov"][min(NF - 1, fi + 1)]
        cov = (c0 + (c1 - c0) * ft) * (fade if f >= F_FADE else 1)
        PCT[k].data.body = "%d%%" % round(100 * PATHS[k]["cov"][max(0, min(NF - 1, int(f + .5) - 1))] * (fade if f >= F_FADE else 1))      # 讀數只看整格：動態模糊的子格不換字，不然兩個數字會疊在一起
        GBAR[k].scale = (1, max(.004, cov * GLEN), 1)
        zs = 1 + .7 * wide                    # 全景時讀數牌放大、往外移，手機上才讀得到
        PPL[k].scale = (zs, zs, 1); PPL[k].location.x = PX + .80 * (zs - 1); PPL[k].location.y = CY[k] + HH - .58 + .55 * (zs - 1)
        APL[k].scale = (zs, zs, 1); APL[k].location.x = -PX - .80 * (zs - 1); APL[k].location.y = CY[k] - HH + .40 + .50 * (zs - 1)
        CPL[k].scale = (zs, zs, 1); CPL[k].location.x = -PX - .80 * (zs - 1); CPL[k].location.y = CY[k] + HH - .58 + .30 * (zs - 1)
        per = PATHS[k]["per"]; sv = s_of(int(f + .5)) if fade > .5 else 0.0     # 快門橫跨整數格的前後，取最近的整格
        CNT[k].data.body = "LOOP" if (per and sv >= per[1]) else str(max(0, min(len(PATHS[k]["acc"]) - 2, bisect.bisect_right(PATHS[k]["acc"], sv) - 1)))
    if scene.render.use_motion_blur and SHUT0:
        scene.render.motion_blur_shutter = SHUT0 * (1 - .8 * max(bump(f, 44, 48, 58, 62), bump(f, 112, 116, 126, 130), bump(f, 192, 196, 206, 210), bump(f, 394, 400, 416, 422)))


bpy.app.handlers.frame_change_pre.clear()
bpy.app.handlers.frame_change_pre.append(update)

# ---------------- 渲染設定 ----------------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 24)), ("use_raytracing", P.get("raytrace", True)), ("shadow_resolution_scale", 1.0)):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
if P.get("mblur", P.get("blur", False)):
    r.use_motion_blur = True
    SHUT0 = r.motion_blur_shutter = P.get("shutter", 0.3 * 24 / P.get("out_fps", 24))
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
sc.view_settings.exposure = P.get("exposure", 0.0)
if P.get("bloom", True):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); gl_ = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.8), ("Strength", 0.22), ("Size", 0.5)):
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
if P.get("anim"):
    import _smooth
    for i, t in _smooth.out_times(FR0, FR1, 24, P.get("out_fps", 24)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        _smooth.goto(sc, t, lerp=False)
        update(sc)
        r.filepath = path
        bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [NF - 20]):
        sc.frame_set(fr)
        update(sc)
        t0 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")
