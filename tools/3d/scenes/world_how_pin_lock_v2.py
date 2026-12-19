"""彈子鎖剖面原理片 v2（2026-12-19，頻道 B「How It Works 3D」第 2 輪 b1v2，套用熱門片研究）。
和 v1 的差別：
- 456 格（24 fps 時間軸 = 19 秒），第 1 格就在動：門上的鎖、錯的鑰匙正在插進去（鑰匙柄照真實大小，看得出尺度）。
- 1–2 秒鉤子：鏡頭從門外繞到側面，近側半邊（門、飾板、外殼、鎖芯）＋門框上半、牆、門框飾條變透明消失（不是抬走）。
- 剖切面一律亮橘（外殼深橘、鎖芯淺橘，兩者交界就是剪切線）；門框、面板、扣板在門栓中線水平剖開，看得到門栓插在框裡。
- 中段只講一件事：彈簧壓住 → 錯的鑰匙卡住（兩次試轉、紅色擋住）→ 對的鑰匙讓五道縫隙對齊剪切線 → 鎖芯轉、凸輪撥回門栓。
- 最後 48 格：鎖芯轉、門栓退出扣板，同時鏡頭拉回門外，最後一格＝第 1 格的鏡位（循環）。
- 鏡頭用單調三次插值（PCHIP）走關鍵點，中間不會每個點都停一下。動態模糊快門照輸出格率換算成 180°。
機構照真實結構：5 組彈子（下彈子＝key pin、上彈子＝driver pin、彈簧），鑰匙齒形就是下彈子底部高度的計算來源，
只有五道縫隙都在剪切線上鎖芯才轉；凸輪（cam）手指撥動門栓。
用法：Blender -b --factory-startup -noaudio -P world_how_pin_lock_v2.py -- params.json outdir
params: w h samples frames[f0,f1] anim out_fps blur preview_frames pct exposure fstop lens bloom raytrace clay save_blend shots
"""
import bpy, bmesh, math, json, sys, os, time
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = os.path.abspath(argv[1])
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
N = 456
F0, F1 = P.get("frames", [1, N])
sc.frame_start, sc.frame_end = 1, N
STATS = {}


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


# ---------------- 尺寸（鎖長約 6.6 單位） ----------------
PIN_Y = [1.0, 2.0, 3.0, 4.0, 5.0]
LK = [0.70, 1.10, 0.85, 1.20, 0.95]       # 下彈子長度（每根不同）
LD = 1.0                                   # 上彈子長度
SHEAR = 0.99                               # 剪切線（鎖芯半徑 0.98、外殼孔 1.00 之間）
B0 = -0.40                                 # 沒鑰匙時下彈子底部（垂進鑰匙槽）
SPRING_TOP, SPRING_L0 = 3.95, 2.7
R_PIN = 0.30
H_OK = [SHEAR - l for l in LK]             # 正確鑰匙每個齒的高度
H_BAD = [0.29, 0.10, -0.05, -0.21, -0.15]  # 錯的鑰匙：1、4 對，2 太高，3、5 太低
PLUG_R, BORE_R, HOUSE_L = 0.98, 1.00, 6.2
FINGER = 2.6                               # 凸輪手指長度（門栓行程 = FINGER·sin(角度)）
A_MAX = 55.0                               # 轉到 55° 時門栓完全退回門內
BY0, BY1 = 6.26, 6.86                      # 門栓（真實比例放大：高 8 mm、伸出門邊 2 單位）
BZ0, BZ1 = -3.2, -1.2
BX0, BX1 = -4.6, 0.9
DOOR_Y0, DOOR_Y1, DOOR_EDGE, DOOR_CUT = 0.04, 7.0, -2.6, 5.0
HINGE = (30.0, DOOR_Y0, 0.0)

C_MAIN = bpy.data.collections.new("lock"); sc.collection.children.link(C_MAIN)
CLAY = P.get("clay", False)


# ---------------- 材質（寫實：拉絲、刮痕、切削紋、木紋） ----------------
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


def metal(name, col, rough=(0.18, 0.38), brush=40.0, scratch=0.04, metallic=1.0, grime=0.12, emit=None):
    """拉絲金屬：拉長雜訊驅動粗糙度、高頻雜訊做細刮痕、低頻雜訊讓顏色有髒污不均。"""
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Metallic"].default_value = metallic
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (brush, 1.5, 1.5)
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
    nz3 = N.new("ShaderNodeTexNoise"); nz3.inputs["Scale"].default_value = 1.2; nz3.inputs["Detail"].default_value = 3
    L.new(tc.outputs["Object"], nz3.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.3, (*[c * (1 - grime * 2) for c in col], 1)
    e[1].position, e[1].color = 0.75, (*col, 1)
    L.new(nz3.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 0.0
    return m


def cutface(name, col):
    """剖切面：銑削的細環紋（亮、低粗糙度、環狀凹凸）。"""
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Metallic"].default_value = 0.0
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Emission Color"].default_value = (*col, 1)      # 一點自發光：切面在暗處也是亮橘
    b.inputs["Emission Strength"].default_value = P.get("cut_glow", 0.12)
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (0, -3.1, -6.0)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "RINGS"; wv.inputs["Scale"].default_value = 9.0
    wv.inputs["Distortion"].default_value = 0.6
    L.new(mp.outputs["Vector"], wv.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.06; bump.inputs["Distance"].default_value = 0.01
    L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.36; mr.inputs["To Max"].default_value = 0.5
    L.new(wv.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    return m


def paint(name, col, rough=0.5, bump_k=0.05, scale=25.0):
    """油漆牆／門框：細雜訊凹凸（滾筒紋）、粗糙度微變化。"""
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (*col, 1)
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = 8
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough - 0.08; mr.inputs["To Max"].default_value = rough + 0.08
    L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = bump_k
    L.new(nz.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def wood(name, col_a, col_b, end_grain=False):
    """木紋：沿 Z 拉長的雜訊做紋理（不是規則條紋），細雜訊做毛孔凹凸、清漆塗層。"""
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (2.5, 2.5, 0.08) if not end_grain else (0.8, 0.8, 0.8)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 9
    nz.inputs["Roughness"].default_value = 0.65
    L.new(mp.outputs["Vector"], nz.inputs["Vector"])
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "RINGS" if end_grain else "BANDS"
    wv.inputs["Scale"].default_value = 2.0; wv.inputs["Distortion"].default_value = 3.0; wv.inputs["Detail"].default_value = 3
    L.new(nz.outputs["Color"], wv.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.2, (*col_a, 1)
    e[1].position, e[1].color = 0.85, (*col_b, 1)
    L.new(wv.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.6 if end_grain else 0.42
    try:
        b.inputs["Coat Weight"].default_value = 0.0 if end_grain else 0.4
        b.inputs["Coat Roughness"].default_value = 0.15
    except Exception:
        pass
    pore = N.new("ShaderNodeTexNoise"); pore.inputs["Scale"].default_value = 60.0
    mp2 = N.new("ShaderNodeMapping"); mp2.inputs["Scale"].default_value = (1, 1, 0.1)
    L.new(tc.outputs["Object"], mp2.inputs["Vector"]); L.new(mp2.outputs["Vector"], pore.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.12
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


BRASS = metal("brass_housing", (0.80, 0.56, 0.24), rough=(0.22, 0.42), brush=45, grime=0.15)
BRASS_PLUG = metal("brass_plug", (0.88, 0.66, 0.30), rough=(0.14, 0.30), brush=60)
CUT_H = cutface("cut_housing", (1.0, 0.30, 0.03))      # 外殼切面：深亮橘
CUT_P = cutface("cut_plug", (1.0, 0.56, 0.10))         # 鎖芯切面：淺橘（交界＝剪切線）
CUT_O = cutface("cut_frame", (1.0, 0.38, 0.05))        # 門框、面板、扣板的切面
KEY_OK = metal("key_brass", (0.90, 0.68, 0.30), rough=(0.12, 0.26), brush=30)
KEY_BAD = metal("key_nickel", (0.62, 0.63, 0.65), rough=(0.18, 0.34), brush=30)
STEEL = metal("steel", (0.62, 0.63, 0.66), rough=(0.10, 0.22), brush=80, scratch=0.02)
SATIN = metal("satin_nickel", (0.55, 0.55, 0.56), rough=(0.25, 0.38), brush=120, scratch=0.03)
SPRING = metal("spring_steel", (0.42, 0.43, 0.46), rough=(0.28, 0.40), brush=20, scratch=0.02)
DARK = metal("dark_steel", (0.10, 0.10, 0.11), rough=(0.35, 0.5), brush=20)
WOOD = wood("door_wood", (0.10, 0.045, 0.02), (0.30, 0.15, 0.065))
WOOD_END = wood("door_end", (0.07, 0.035, 0.016), (0.20, 0.10, 0.045))
PAINT = paint("wall_paint", (0.62, 0.60, 0.56), rough=0.62, bump_k=0.06)
TRIM = paint("trim_paint", (0.78, 0.77, 0.74), rough=0.36, bump_k=0.025, scale=40.0)
FRAME_WOOD = wood("frame_wood", (0.16, 0.09, 0.05), (0.36, 0.22, 0.12))
SHEAR_M = glow("shear_glow", (0.25, 0.75, 1.0), 0.0)
RING_M = glow("ring_glow", (0.35, 0.85, 1.0), 0.0)
KEYPIN_M = [metal(f"keypin{i}", (0.62, 0.05, 0.04), rough=(0.20, 0.32), brush=10, scratch=0.015, grime=0.05,
                  emit=(1.0, 0.12, 0.05)) for i in range(5)]
DRIVER_M = [metal(f"driver{i}", (0.06, 0.18, 0.70), rough=(0.20, 0.32), brush=10, scratch=0.015, grime=0.05,
                  emit=(1.0, 0.12, 0.05)) for i in range(5)]


# ---------------- 幾何工具 ----------------
def lathe(bm, prof, seg=32, axis="Z", c=(0, 0, 0)):
    """車削：prof=[(r, h)...]，r=0 的點收成一點。"""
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
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def box(bm, lo, hi):
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    s = [h - l for l, h in zip(lo, hi)]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    bmesh.ops.translate(bm, vec=Vector([(l + h) / 2 for l, h in zip(lo, hi)]), verts=vs)
    return vs


def cylY(bm, y0, y1, r, c=(0, 0), seg=48):   # c=(x, z)
    return lathe(bm, [(0, y0), (r, y0), (r, y1), (0, y1)], seg, "Y", (c[0], 0, c[1]))


def cylZ(bm, z0, z1, r, c=(0, 0), seg=32):   # c=(x, y)
    return lathe(bm, [(0, z0), (r, z0), (r, z1), (0, z1)], seg, "Z", (c[0], c[1], 0))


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


def solid(name, base, ops=(), bevel=0.03, half=None, cut_x=0.0, mats=(), axis="x"):
    """base/ops 是 bmesh 填入函式；ops=[("UNION"|"DIFFERENCE", fill)]。half: None / "A"(x>=cut_x) / "B"(x<=cut_x)。
    分三階段：布林 → 切半 → 倒角（倒角後的網格再做布林會失敗）。切平面上的面用第 2 個材質（剖切面）。"""
    ob = tmp_obj(name + "_tmp", base)
    cutters = []
    for op, fill in ops:
        co = tmp_obj(name + "_cut", fill); co.hide_render = True; cutters.append(co)
        bool_mod(ob, op, co)
    if half:
        if axis == "x":
            hb = tmp_obj(name + "_half", lambda bm: box(bm, (cut_x, -80, -80), (cut_x + 80, 80, 80)))
        else:   # 水平剖開：A = z >= cut_x
            hb = tmp_obj(name + "_half", lambda bm: box(bm, (-80, -80, cut_x), (80, 80, cut_x + 80)))
        hb.hide_render = True
        me = bake(ob)
        for o in [ob] + cutters:
            bpy.data.objects.remove(o, do_unlink=True)
        ob = bpy.data.objects.new(name + "_tmp2", me); sc.collection.objects.link(ob)
        cutters = [hb]
        bool_mod(ob, "INTERSECT" if half == "A" else "DIFFERENCE", hb)
    me = bake(ob)
    for o in [ob] + cutters:
        bpy.data.objects.remove(o, do_unlink=True)
    if half:
        sgn = -1 if half == "A" else 1
        for p in me.polygons:
            c_, n_ = (p.center.x, p.normal.x) if axis == "x" else (p.center.z, p.normal.z)
            p.material_index = 1 if (abs(c_ - cut_x) < 1e-3 and n_ * sgn > 0.99) else 0
    if bevel:
        ob = bpy.data.objects.new(name + "_tmp3", me); sc.collection.objects.link(ob)
        bv = ob.modifiers.new("bv", "BEVEL"); bv.width = bevel; bv.segments = 2; bv.limit_method = "ANGLE"
        bv.angle_limit = math.radians(35)
        me2 = bake(ob)
        bpy.data.objects.remove(ob, do_unlink=True)
        me = me2
    me.name = name
    mi = [p.material_index for p in me.polygons]
    me.materials.clear()
    res = bpy.data.objects.new(name, me); C_MAIN.objects.link(res)
    out = finish(res, mats)
    if half:
        me.polygons.foreach_set("material_index", mi)
    return out


def plain(name, fill, mats, parent=None, smooth_angle=0.6):
    bm = bmesh.new(); fill(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); C_MAIN.objects.link(ob)
    ob.parent = parent
    return finish(ob, mats, smooth_angle)


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None); C_MAIN.objects.link(e); e.location = loc; e.parent = parent
    return e


# ---------------- 外殼與鎖芯（A=留下的一半、B=開場拿走的一半） ----------------
def housing_base(bm):
    cylY(bm, 0.0, HOUSE_L, 1.5, seg=64)


def housing_tower(bm):
    box(bm, (-0.72, 0.0, 0.0), (0.72, HOUSE_L, 4.30))


def housing_bores(bm):
    cylY(bm, -1.0, HOUSE_L + 1.0, BORE_R, seg=64)
    for y in PIN_Y:
        cylZ(bm, 0.5, SPRING_TOP, 0.33, c=(0, y))


def housing_screws(bm):
    for y in (0.45, HOUSE_L - 0.45):
        cylZ(bm, 3.0, 4.5, 0.12, c=(0, y), seg=20)


H_OPS = [("UNION", housing_tower), ("DIFFERENCE", housing_bores), ("DIFFERENCE", housing_screws)]


def plug_base(bm):
    lathe(bm, [(0, -0.22), (1.22, -0.22), (1.22, 0.0), (PLUG_R, 0.0), (PLUG_R, HOUSE_L), (0, HOUSE_L)], 64, "Y")


def plug_cuts(bm):
    box(bm, (-0.15, -1.0, -0.82), (0.15, HOUSE_L - 0.15, 0.48))          # 鑰匙槽
    box(bm, (-0.21, -1.0, -0.32), (0.21, HOUSE_L - 0.15, -0.20))         # 槽壁導溝（ward）
    for y in PIN_Y:
        cylZ(bm, -0.5, 1.2, 0.33, c=(0, y))


HA = solid("housing", housing_base, H_OPS, half="A", mats=(BRASS, CUT_H))
HB = solid("housing_B", housing_base, H_OPS, half="B", mats=(BRASS, CUT_H))
PIV = empty("plug_pivot")
PA = solid("plug", plug_base, [("DIFFERENCE", plug_cuts)], bevel=0.02, half="A", mats=(BRASS_PLUG, CUT_P))
PB = solid("plug_B", plug_base, [("DIFFERENCE", plug_cuts)], bevel=0.02, half="B", mats=(BRASS_PLUG, CUT_P))
PA.parent = PIV
B_GRP = empty("cut_away_half")
PIV_B = empty("plug_pivot_B", parent=B_GRP)      # 拿走的那半鎖芯也要跟著轉（結尾外殼回來時鑰匙孔是轉過的）
HB.parent = B_GRP
PB.parent = PIV_B

plain("cap_strip", lambda bm: box(bm, (-0.45, 0.25, 4.27), (0.45, HOUSE_L - 0.25, 4.36)), (STEEL,))
for y in (0.45, HOUSE_L - 0.45):
    plain(f"screw{y}", lambda bm, y=y: lathe(bm, [(0, 4.30), (0.2, 4.30), (0.2, 4.40), (0.14, 4.46), (0, 4.47)], 24, "Z", (0, y, 0)),
          (STEEL,))

# ---------------- 剪切線發光條與縫隙光環 ----------------
plain("shear_line", lambda bm: box(bm, (-0.045, 0.02, SHEAR - 0.016), (-0.025, HOUSE_L - 0.02, SHEAR + 0.016)), (SHEAR_M,))


def tube_ring(bm, R, r, c, seg=40, rs=8):
    rings = []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        nrm = Vector((math.cos(a), math.sin(a), 0))
        rings.append([bm.verts.new(Vector(c) + nrm * R + nrm * r * math.cos(2 * math.pi * j / rs) + Vector((0, 0, r * math.sin(2 * math.pi * j / rs))))
                      for j in range(rs)])
    for k in range(seg):
        a_, b_ = rings[k], rings[(k + 1) % seg]
        for j in range(rs):
            bm.faces.new((a_[j], b_[j], b_[(j + 1) % rs], a_[(j + 1) % rs]))


RINGS = [plain(f"gap_ring{i}", lambda bm, y=y: tube_ring(bm, R_PIN + 0.014, 0.014, (0, y, SHEAR)), (RING_M,))
         for i, y in enumerate(PIN_Y)]

# ---------------- 彈子與彈簧 ----------------
KEYPINS, DRIVERS, SPRINGS = [], [], []


def spring_fill(bm):
    turns, per, rs, R, r = 10, 22, 8, 0.22, 0.042
    n = turns * per
    rings = []
    for k in range(n + 1):
        t = k / n
        a = 2 * math.pi * turns * t
        cen = Vector((R * math.cos(a), R * math.sin(a), -SPRING_L0 * t))
        tang = Vector((-math.sin(a), math.cos(a), -SPRING_L0 / (2 * math.pi * turns * R))).normalized()
        nrm = Vector((math.cos(a), math.sin(a), 0)); bn = tang.cross(nrm).normalized()
        rings.append([bm.verts.new(cen + nrm * r * math.cos(2 * math.pi * j / rs) + bn * r * math.sin(2 * math.pi * j / rs))
                      for j in range(rs)])
    for a_, b_ in zip(rings, rings[1:]):
        for j in range(rs):
            bm.faces.new((a_[j], b_[j], b_[(j + 1) % rs], a_[(j + 1) % rs]))
    bm.faces.new(rings[0]); bm.faces.new(list(reversed(rings[-1])))


for i, y in enumerate(PIN_Y):
    lk = LK[i]
    kp = plain(f"key_pin{i}", lambda bm, lk=lk: lathe(bm, [(0, 0), (0.10, 0.015), (0.22, 0.09), (0.29, 0.20), (0.30, 0.24),
                                                         (0.30, lk - 0.04), (0.27, lk), (0, lk)], 40),
               (KEYPIN_M[i],), parent=PIV)
    kp.location = (0, y, B0)
    KEYPINS.append(kp)
    dp = plain(f"driver_pin{i}", lambda bm: lathe(bm, [(0, 0), (0.26, 0), (0.30, 0.04), (0.30, LD - 0.04), (0.26, LD), (0, LD)], 40),
               (DRIVER_M[i],))
    dp.location = (0, y, B0 + lk)
    DRIVERS.append(dp)
    sp = plain(f"spring{i}", spring_fill, (SPRING,), smooth_angle=3.0)
    sp.location = (0, y, SPRING_TOP)
    SPRINGS.append(sp)


# ---------------- 鑰匙（齒形 = 彈子高度的計算依據） ----------------
def key_profile(h):
    pts = [(-0.22, 0.40), (0.55, 0.40)]
    for i, y in enumerate(PIN_Y):
        pts += [(y - 0.12, h[i]), (y + 0.12, h[i])]
        if i < 4:
            pts.append((y + 0.5, min(0.42, max(h[i], h[i + 1]) + 0.22)))
    pts += [(5.42, 0.26), (5.85, -0.30)]
    return pts


def prof_at(pts, u):
    if u < pts[0][0] or u > pts[-1][0]:
        return None
    for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
        if y0 <= u <= y1:
            return z0 + (z1 - z0) * (u - y0) / max(1e-6, y1 - y0)
    return None


def make_key(name, h, mat):
    pts = key_profile(h)

    def blade(bm):
        outline = [(-0.22, -0.72), (5.55, -0.72), (5.85, -0.45)] + list(reversed(pts))
        clean = []
        for p in outline:
            if not clean or (abs(p[0] - clean[-1][0]) > 1e-6 or abs(p[1] - clean[-1][1]) > 1e-6):
                clean.append(p)
        vs0 = [bm.verts.new((-0.12, y, z)) for y, z in clean]
        f = bm.faces.new(vs0)
        r = bmesh.ops.extrude_face_region(bm, geom=[f])
        nv = [g for g in r["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, vec=Vector((0.24, 0, 0)), verts=nv)
        lathe(bm, [(0, -0.17), (2.6, -0.17), (2.6, 0.17), (0, 0.17)], 72, "X", (0, -3.3, -0.1))   # 鑰匙柄（約 21 mm，真實比例）
        box(bm, (-0.17, -0.9, -0.95), (0.17, -0.22, 0.75))                                       # 肩

    def ridges(bm):   # 刃身兩側的銑槽稜線
        for s in (-1, 1):
            for z in (-0.48, -0.28):
                x0, x1 = sorted((s * 0.08, s * 0.145))
                box(bm, (x0, 0.2, z - 0.035), (x1, 5.2, z + 0.035))

    def hole(bm):
        lathe(bm, [(0, -1), (0.6, -1), (0.6, 1), (0, 1)], 32, "X", (0, -4.95, -0.1))       # 鑰匙圈孔
        for s_ in (-1, 1):                                                               # 柄兩面的淺凹面（留一圈凸邊）
            lo, hi = sorted((s_ * 0.115, s_ * 0.5))
            lathe(bm, [(0, lo), (2.15, lo), (2.15, hi), (0, hi)], 64, "X", (0, -3.35, -0.1))
    return solid(name, blade, [("UNION", ridges), ("DIFFERENCE", hole)], bevel=0.025, mats=(mat,)), pts


KEY_GOOD, PTS_GOOD = make_key("key_correct", H_OK, KEY_OK)
KEY_WRONG, PTS_BAD = make_key("key_wrong", H_BAD, KEY_BAD)
for k in (KEY_GOOD, KEY_WRONG):
    k.parent = PIV

# ---------------- 凸輪、門栓、面板、導套 ----------------
plain("cam", lambda bm: (lathe(bm, [(0, HOUSE_L), (0.85, HOUSE_L), (0.85, HOUSE_L + 0.14), (0.4, HOUSE_L + 0.14),
                                    (0.4, HOUSE_L + 0.18), (0, HOUSE_L + 0.18)], 48, "Y"),
                              box(bm, (-0.18, HOUSE_L + 0.14, -FINGER), (0.18, HOUSE_L + 0.34, 0.0)),
                              cylY(bm, HOUSE_L + 0.14, HOUSE_L + 0.34, 0.18, c=(0, -FINGER), seg=24)),
      (STEEL,), parent=PIV)
BOLT = solid("bolt", lambda bm: box(bm, (BX0, BY0, BZ0), (BX1, BY1, BZ1)),
             [("DIFFERENCE", lambda bm: box(bm, (-0.3, BY0 - 1, -2.85), (0.3, BY1 + 1, -0.5))),          # 凸輪手指卡進的缺口
              ("DIFFERENCE", lambda bm: box(bm, (BX0 - 0.5, BY0 - 1, BZ0 - 1), (BX0 + 0.25, BY1 + 1, BZ0 + 0.25)))],   # 前端下緣斜角
             bevel=0.05, mats=(STEEL,))
BOLT_GRP = empty("bolt_slide"); BOLT.parent = BOLT_GRP


def plate(bm):     # 門邊的鎖面板（門栓從這裡伸出），比門邊凸出 0.06
    box(bm, (-2.66, 4.4, -3.9), (-2.52, DOOR_Y1 - 0.05, -0.5))


def plate_hole(bm):
    box(bm, (-3.0, BY0 - 0.04, BZ0 - 0.05), (-2.4, BY1 + 0.04, BZ1 + 0.05))
    for z in (-3.6, -0.8):
        lathe(bm, [(0, -3), (0.08, -3), (0.08, -2), (0, -2)], 16, "X", (0, 5.0, z))


BOLT_Z = (BZ0 + BZ1) / 2          # 門栓中線：門框、面板、扣板在這裡水平剖開
FACE_LO = solid("faceplate", plate, [("DIFFERENCE", plate_hole)], bevel=0.03, mats=(SATIN, CUT_O), half="B", axis="z", cut_x=BOLT_Z)
FACE_HI = solid("faceplate_hi", plate, [("DIFFERENCE", plate_hole)], bevel=0.03, mats=(SATIN, CUT_O), half="A", axis="z", cut_x=BOLT_Z)
for x in (-1.6, 1.5):
    solid(f"sleeve{x}", lambda bm, x=x: box(bm, (x - 0.22, BY0 - 0.08, BZ0 - 0.12), (x + 0.22, BY1 + 0.08, BZ1 + 0.12)),
          [("DIFFERENCE", lambda bm, x=x: box(bm, (x - 1, BY0 - 0.03, BZ0 - 0.03), (x + 1, BY1 + 0.03, BZ1 + 0.03)))], bevel=0.02, mats=(DARK,))
    plain(f"bracket{x}", lambda bm, x=x: box(bm, (x - 0.12, HOUSE_L - 0.3, -1.3), (x + 0.12, HOUSE_L - 0.02, -0.95)), (DARK,))
plain("bracket_bar", lambda bm: box(bm, (-1.72, HOUSE_L - 0.3, -1.3), (1.62, HOUSE_L - 0.02, -1.1)), (DARK,))
plain("bracket_hanger", lambda bm: box(bm, (-0.15, HOUSE_L - 0.3, -1.45), (0.15, HOUSE_L - 0.02, -1.1)), (DARK,))


# ---------------- 真實情境：木門（近側半邊會變透明）、門外飾板、門框、門框飾條、牆 ----------------
def door_base(bm):
    box(bm, (DOOR_EDGE, DOOR_Y0, -40), (40, DOOR_Y1, 40))


def door_holes(bm):
    cylY(bm, -1, DOOR_Y1 + 1, 1.53, seg=64)
    box(bm, (-0.75, -1, 0), (0.75, DOOR_Y1 + 1, 4.39))
    box(bm, (-2.7, HOUSE_L - 0.4, -3.5), (3.5, DOOR_Y1 + 1, -0.7))   # 門栓、凸輪的榫槽
    box(bm, (-2.9, 4.35, -3.95), (-2.58, DOOR_Y1 + 1, -0.45))       # 面板凹槽


DOOR_A = solid("door", door_base, [("DIFFERENCE", door_holes)], bevel=0.0, half="A", cut_x=DOOR_CUT, mats=(WOOD, WOOD_END))
DOOR_B = solid("door_B", door_base, [("DIFFERENCE", door_holes)], bevel=0.0, half="B", cut_x=DOOR_CUT, mats=(WOOD, WOOD_END))
DOOR_B.parent = B_GRP


def escutcheon(bm):    # 門外的圓形鎖座（真實約 44 mm 直徑、略帶弧面），螺絲從門內鎖，外面看不到
    lathe(bm, [(0, DOOR_Y0 + 0.001), (5.5, DOOR_Y0 + 0.001), (5.5, -0.18), (5.1, -0.5), (3.6, -0.78), (2.0, -0.86), (0, -0.86)], 96, "Y")


def esc_hole(bm):
    cylY(bm, -2, 1, 1.27, seg=64)
    lathe(bm, [(0, -0.98), (1.55, -0.98), (1.27, -0.6), (0, -0.6)], 64, "Y")    # 孔口倒角


ESC = solid("escutcheon", escutcheon, [("DIFFERENCE", esc_hole)], bevel=0.04, mats=(SATIN,))
ESC.parent = B_GRP

JAMB_X = -2.95         # 門框內側面（門邊在 -2.6，留 0.35 門縫）


def jamb(bm):
    box(bm, (-5.6, -0.2, -40), (JAMB_X, DOOR_Y1 + 0.4, 40))


def jamb_hole(bm):
    box(bm, (BX0 - 0.3, BY0 - 0.08, BZ0 - 0.1), (-2.6, BY1 + 0.08, BZ1 + 0.1))      # 門栓插進去的孔
    box(bm, (-3.05, 4.55, -4.05), (-2.9, DOOR_Y1 + 0.05, 0.45))                      # 扣板凹槽


def strike(bm):
    box(bm, (-3.01, 4.6, -4.0), (-2.89, DOOR_Y1, 0.4))


def strike_hole(bm):
    box(bm, (-3.2, BY0 - 0.06, BZ0 - 0.08), (-2.6, BY1 + 0.06, BZ1 + 0.08))


JAMB_LO = solid("door_frame", jamb, [("DIFFERENCE", jamb_hole)], bevel=0.03, mats=(TRIM, CUT_O), half="B", axis="z", cut_x=BOLT_Z)
JAMB_HI = solid("door_frame_hi", jamb, [("DIFFERENCE", jamb_hole)], bevel=0.03, mats=(TRIM, CUT_O), half="A", axis="z", cut_x=BOLT_Z)
STRIKE_LO = solid("strike_plate", strike, [("DIFFERENCE", strike_hole)], bevel=0.015, mats=(SATIN, CUT_O), half="B", axis="z", cut_x=BOLT_Z)
STRIKE_HI = solid("strike_plate_hi", strike, [("DIFFERENCE", strike_hole)], bevel=0.015, mats=(SATIN, CUT_O), half="A", axis="z", cut_x=BOLT_Z)
CASING = solid("casing", lambda bm: box(bm, (-8.6, -0.75, -40), (-4.9, -0.2, 40)),
               [("DIFFERENCE", lambda bm: box(bm, (-8.8, -0.95, -40.5), (-8.2, -0.6, 40.5)))], bevel=0.06, mats=(TRIM,))
WALL = plain("wall", lambda bm: box(bm, (-60, -0.2, -60), (-8.4, 0.6, 60)), (PAINT,))

# 灰模模式（灰模 vs 成品對比用）：要在「透明化」複製材質之前換
if CLAY:
    clay = new_mat("clay"); cb = nodes_of(clay)[3]
    cb.inputs["Base Color"].default_value = (0.48, 0.48, 0.47, 1); cb.inputs["Roughness"].default_value = 0.7
    for o in C_MAIN.objects:
        if o.type == "MESH":
            for i in range(len(o.material_slots)):
                o.material_slots[i].material = clay

# ---------------- 鉤子用的「變透明」：這些物件各自複製材質，Alpha 由時間軸控制 ----------------
def ghost_group(objs, tag):
    bsdf, copies = [], {}
    for o in objs:
        for slot in o.material_slots:
            m0 = slot.material
            if m0.name not in copies:
                mc = m0.copy(); mc.name = m0.name + "_" + tag
                for k_, v_ in (("surface_render_method", P.get("ghost_method", "BLENDED")), ("use_transparent_shadow", True)):
                    try:
                        setattr(mc, k_, v_)
                    except Exception as ex:
                        print("ghost mat", k_, ex)
                copies[m0.name] = mc
                bsdf.append(nodes_of(mc)[3])
            slot.material = copies[m0.name]
        stat("ghost_objects")
    return objs, bsdf


GHOSTS = [ghost_group([o for o in B_GRP.children_recursive if o.type == "MESH"] + [FACE_HI, JAMB_HI, STRIKE_HI, CASING, WALL], "g1"),
          ghost_group([JAMB_LO, STRIKE_LO], "g2")]      # 門框下半：中段拿掉（擋鏡頭），開鎖前回來（看門栓退出扣板）


# ---------------- 背景幕（跟著相機，極淡霧斑，景深化開） ----------------
def backdrop_mat():
    m = new_mat("backdrop")
    nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        if n.type != "OUTPUT_MATERIAL":
            N.remove(n)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (0, -8, 0)
    mp.inputs["Scale"].default_value = (1 / 70, 1 / 55, 1)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    gr = N.new("ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"
    L.new(mp.outputs["Vector"], gr.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.010, 0.011, 0.013, 1)
    e[1].position, e[1].color = 0.9, (0.085, 0.09, 0.098, 1)
    L.new(gr.outputs["Color"], cr.inputs["Fac"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.05
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 0.3
    L.new(cr.outputs["Color"], mx.inputs["A"]); L.new(nz.outputs["Color"], mx.inputs["B"])
    em = N.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0
    L.new(mx.outputs["Result"], em.inputs["Color"]); L.new(em.outputs[0], out.inputs["Surface"])
    return m


# ---------------- 世界（反射用的柔光棚）與燈：產品攝影三點光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn = world.node_tree
bg = next(n for n in wn.nodes if n.type == "BACKGROUND")
wout = next(n for n in wn.nodes if n.type == "OUTPUT_WORLD")
tcw = wn.nodes.new("ShaderNodeTexCoord"); sep = wn.nodes.new("ShaderNodeSeparateXYZ")
wn.links.new(tcw.outputs["Generated"], sep.inputs[0])
mrw = wn.nodes.new("ShaderNodeMapRange"); mrw.inputs["From Min"].default_value = -1.0
crw = wn.nodes.new("ShaderNodeValToRGB"); e = crw.color_ramp.elements
e[0].position, e[0].color = 0.25, (0.03, 0.031, 0.035, 1)
e[1].position, e[1].color = 0.85, (0.6, 0.61, 0.65, 1)
wn.links.new(sep.outputs["Z"], mrw.inputs["Value"]); wn.links.new(mrw.outputs["Result"], crw.inputs["Fac"]); wn.links.new(crw.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world_k", 1.0)
bgc = wn.nodes.new("ShaderNodeBackground"); bgc.inputs["Color"].default_value = (0.02, 0.021, 0.024, 1)
lp = wn.nodes.new("ShaderNodeLightPath"); mxw = wn.nodes.new("ShaderNodeMixShader")
wn.links.new(lp.outputs["Is Camera Ray"], mxw.inputs[0]); wn.links.new(bg.outputs[0], mxw.inputs[1]); wn.links.new(bgc.outputs[0], mxw.inputs[2])
wn.links.new(mxw.outputs[0], wout.inputs["Surface"])


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    stat("lights")
    return ob


area("key_softbox", (-16, -8, 15), (0, 3, 1), 12, P.get("key_w", 2000), (1.0, 0.95, 0.88))
area("rim_cool", (6, -10, 9), (0, 3, 1), 6, P.get("rim_w", 700), (0.72, 0.84, 1.0))
area("rim_back", (-4, 22, 10), (0, 4, 0), 8, P.get("rim2_w", 1200), (0.8, 0.88, 1.0))
area("fill_low", (-16, 6, -9), (0, 4, 0), 10, P.get("fill_w", 300), (1.0, 0.88, 0.75))
area("cut_card", (-22, 2, 7), (0, 3, 0.8), 10, P.get("card_w", 900), (1.0, 0.97, 0.92))
EXT_W = P.get("ext_w", 900)
EXT_FILL = area("ext_window", (-20, -34, 6), (-1, 0, 0), 20, EXT_W, (1.0, 0.93, 0.84))   # 門外：大窗光（只在門外鏡頭亮）

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 55)
cam.data.clip_start = 0.5; cam.data.clip_end = 400
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.aperture_fstop = P.get("fstop", 0.3)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
BD = bpy.data.objects.new("backdrop", bpy.data.meshes.new("backdrop")); sc.collection.objects.link(BD)
bmb = bmesh.new(); box(bmb, (-120, -120, -0.01), (120, 120, 0.0)); bmb.to_mesh(BD.data); bmb.free()
BD.data.materials.append(backdrop_mat()); BD.parent = cam; BD.location = (0, 0, -300)
BD.visible_shadow = False
for a in ("visible_glossy", "visible_diffuse"):
    try:
        setattr(BD, a, False)
    except Exception:
        pass

# 鏡頭關鍵點：(格, 相機位置, 對焦點, 焦距)。最後一格＝第 1 格（循環）。
EXT = ((-10.0, -30.0, 8.0), (-1.2, -1.5, 0.3), 45)
SHOTS = [
    (1, *EXT),                                                   # 門外 3/4：錯的鑰匙正在插進去
    (24, (-12.5, -25.0, 7.2), (-1.0, -0.6, 0.2), 47),            # 慢慢推近
    (56, (-24.0, 1.2, 3.4), (0.0, 2.6, -0.2), 55),               # 繞到側面：外殼已透明
    (100, (-21.0, 2.6, 2.8), (0.0, 3.0, 0.1), 56),               # 鑰匙插到底
    (184, (-18.5, 3.0, 2.3), (0.0, 3.0, 0.4), 58),               # 錯的鑰匙試轉兩次（慢推近）
    (212, (-21.0, 2.0, 3.0), (0.0, 2.8, 0.0), 56),               # 拔出
    (290, (-18.0, 8.5, 6.0), (0.0, 3.2, 0.3), 55),               # 對的鑰匙插入，鏡頭移到後上方 3/4
    (340, (-12.0, 8.0, 3.4), (0.0, 3.0, 0.85), 55),              # 特寫剪切線：五道縫隙對齊
    (384, (-10.8, 15.8, 9.6), (-1.7, 4.9, -1.3), 44),            # 拉開：從門內上方看凸輪、門栓插在扣板裡
    (428, (-9.6, 14.2, 8.6), (-2.0, 5.2, -1.7), 44),             # 鎖芯轉、門栓退出扣板（慢推近）
    (444, (-16.0, -8.0, 10.0), (-1.2, 0.5, 0.0), 44),            # 拉回門外：往外繞一圈（不擦過鎖）
    (N, *EXT),                                                   # 拉回門外（＝第 1 格）
]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]


def pchip_slopes(xs, ys, end_zero=True):
    """Fritsch–Carlson 單調三次：經過關鍵點時速度連續、不會衝過頭。end_zero：最後一點速度 0（停在循環鏡位）。"""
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


# ---------------- 時間軸（24 格） ----------------
def ss(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ramp(f, a, b):
    return ss((f - a) / max(1e-6, b - a))


def keyframes(f, pairs):
    if f <= pairs[0][0]:
        return pairs[0][1]
    for (f0, v0), (f1, v1) in zip(pairs, pairs[1:]):
        if f0 <= f <= f1:
            return v0 + (v1 - v0) * ss((f - f0) / max(1e-6, f1 - f0))
    return pairs[-1][1]


T = {"ext": (1, 24), "xray": (24, 56), "wrong_in": (1, 100), "wrong_try": (100, 184), "wrong_out": (184, 208),
     "good_in": (208, 290), "aligned": (290, 384), "turn": (408, 444), "pull_back": (428, N), "ghost_back": (442, 455), "frame_back": (350, 380)}
FAR = 9.5
D_START = 4.6          # 第 1 格鑰匙已經插進一部分


def key_D(f, which):
    if which == "wrong":
        if f <= 100:
            u = max(0.0, (f - 1) / 99.0)
            return D_START * (1 - u) ** 2          # 第 1 格就在動，慢慢停到底
        return keyframes(f, [(184, 0.0), (208, FAR)])
    return keyframes(f, [(208, FAR), (290, 0.0)])


def plug_angle(f):
    a = 0.0
    for w0, k in ((110, -3.0), (146, -3.4)):       # 錯的鑰匙：試轉兩次，被上彈子卡住
        if w0 <= f <= w0 + 22:
            a += keyframes(f, [(w0, 0), (w0 + 8, k), (w0 + 14, k * 0.85), (w0 + 22, 0.0)])
    a += keyframes(f, [(T["turn"][0], 0.0), (T["turn"][1], -90.0)])
    return a


def pulse(f, a, b, k=1.0, speed=0.35):
    if f < a or f > b:
        return 0.0
    env = ramp(f, a, a + 8) * (1 - ramp(f, b - 8, b))
    return k * env * (0.55 + 0.45 * math.sin((f - a) * speed))


def state(f):
    which = "wrong" if f < 208 else "good"
    pts = PTS_BAD if which == "wrong" else PTS_GOOD
    D = key_D(f, which)
    bottoms = []
    for y in PIN_Y:
        z = B0
        h = prof_at(pts, y + D)
        if h is not None:
            z = max(B0, h)
        bottoms.append(z)
    return which, D, bottoms


def emis(m, v):
    m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = v


def ghost_w(f):
    """1 = 外殼、門、門框都在（門外鏡頭）；0 = 全透明（剖面）。第 2 組＝門框下半，開鎖前就回來。"""
    return (min(1.0, 1 - ramp(f, 26, 48) + ramp(f, *T["ghost_back"])),
            min(1.0, 1 - ramp(f, 30, 50) + ramp(f, *T["frame_back"])))


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe     # 小數格：60 格輸出才會順
    gws = ghost_w(f)
    for (objs, bsdf), w in zip(GHOSTS, gws):
        for b_ in bsdf:
            b_.inputs["Alpha"].default_value = w
        for o in objs:
            o.hide_render = w < 0.01
    gw = gws[0]
    B_GRP.location = (-1.6 * (1 - gw), -0.5 * (1 - gw), 0.0)          # 變透明時往外飄一點，看得出是「拿掉的那半」
    EXT_FILL.data.energy = EXT_W * gw
    which, D, bottoms = state(f)
    KEY_GOOD.hide_render = which != "good"
    KEY_WRONG.hide_render = which != "wrong"
    for k in (KEY_GOOD, KEY_WRONG):
        k.location = (0, -D, 0)
    ang = plug_angle(f)
    PIV.rotation_euler = (0.0, math.radians(ang), 0.0)
    PIV_B.rotation_euler = PIV.rotation_euler
    turned = abs(ang) > 1.5 and which == "good"
    for i in range(5):
        KEYPINS[i].location.z = bottoms[i]
        top = SHEAR if turned else bottoms[i] + LK[i]
        DRIVERS[i].location.z = top
        SPRINGS[i].scale.z = max(0.2, (SPRING_TOP - (top + LD)) / SPRING_L0)
    a = min(abs(ang), A_MAX) if which == "good" else 0.0
    BOLT_GRP.location.x = FINGER * math.sin(math.radians(a))
    # 發光：剪切線（青）、對齊光環（青）、擋住的彈子（紅）
    off = 1 - ramp(f, 444, 454)
    sh = pulse(f, 104, 184, 3.0) + 6.0 * ramp(f, 290, 304) * (1 - 0.5 * ramp(f, 330, 380)) * off
    emis(SHEAR_M, sh)
    aligned = which == "good" and D < 0.02
    rg = (10.0 * ramp(f, 292, 306) * (1 - 0.5 * ramp(f, 330, 380)) + 4.0 * ramp(f, 404, 416)) * off if aligned else 0.0
    emis(RING_M, rg)
    for o in RINGS:
        o.hide_render = rg < 0.01
    for i in range(5):
        red_d = red_k = 0.0
        if which == "wrong":
            if bottoms[i] + LK[i] < SHEAR - 0.02:          # 上彈子跨過剪切線 → 擋住
                red_d = pulse(f, 104, 184, 6.0)
            elif bottoms[i] + LK[i] > SHEAR + 0.02:        # 下彈子推過頭 → 擋住
                red_k = pulse(f, 104, 184, 6.0)
        emis(DRIVER_M[i], red_d); emis(KEYPIN_M[i], red_k)
    # 相機
    la, ta, lens = cam_at(f)
    cam.location = la; tgt.location = ta
    cam.data.lens = lens
    d = la - ta
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = max(0.2, min(1.0, d.length * 0.02))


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
                  ("shadow_resolution_scale", 1.0), ("use_gtao", True)):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
r.resolution_x, r.resolution_y = P.get("w", 720), P.get("h", 1280)
r.resolution_percentage = P.get("pct", 100)
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = P.get("look", "AgX - Base Contrast")
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", 0.0)
if P.get("bloom", True):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); gl_ = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.2), ("Strength", 0.5), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _smooth
OUT_FPS = P.get("out_fps", 24)
_smooth.blur(sc, P.get("blur", False), shutter=P.get("shutter", 0.5 * 24 / OUT_FPS))   # 180°（以輸出格率算）
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "frames": N}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "pin_lock.blend"))
r.image_settings.file_format = "PNG"
if P.get("anim"):   # 60 格輸出：handler 照小數格算，見 _smooth.py
    for i, t in _smooth.out_times(F0, F1, 24, OUT_FPS):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        _smooth.goto(sc, t, lerp=False)
        r.filepath = path
        bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [N]):
        sc.frame_set(fr)
        t0 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}{'_clay' if CLAY else ''}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")
