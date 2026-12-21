"""機械錶擒縱機構原理片（2026-12-21，頻道 B「How It Works 3D」，20 秒循環版，new-scene 自動補片庫）。
真實情境：皮革錶墊上一支背透（藍寶石錶背）機械錶，第 1 格擺輪已經以真實速度（每秒 8 拍）在擺。
1–2 秒鉤子：時間變慢，錶背、近側半邊錶殼（切面亮橘）、擺輪夾板、擒縱夾板變透明消失，鏡頭推進擒縱機構。
中段只講一件事：擺輪＋游絲來回擺 → 擺輪上的衝擊釘撥動擒縱叉 → 叉上的紅寶石放開擒縱輪一齒 →
輪齒推叉（衝擊）把擺輪再推一把 → 另一顆紅寶石擋住下一齒（這一下就是「滴答」）。
最後：速度回到真實的每秒 8 拍，錶背、錶殼回來，鏡頭拉回第 1 格的鏡位（循環）。
機構照真實結構與數字（維基百科 Lever escapement / Balance wheel）：
- 擒縱輪 15 齒（齒距 24°），每拍轉半個齒距 12°；兩顆擒縱叉寶石跨 2.5 齒（±30°）。
- 擺輪振幅約 ±270°，28,800 拍／小時＝每秒 8 拍＝4 Hz；衝擊釘只在擺輪中心附近 ±26°（升角 52°）卡進叉口。
- 擒縱叉角度直接由衝擊釘位置算（atan2），叉口外靠在限位（±φ0）；寶石跟著叉轉，鎖住／放開完全是幾何結果。
- 慢動作用「相位時間軸」：τ（擺輪擺了幾次）照每格速度積分，總共剛好 30 次 → 擒縱輪 720°、四輪 72°（5 輻）都回原位，循環無縫。
用法：Blender -b --factory-startup -noaudio -P world_how_watch_escapement.py -- params.json outdir
params: w h samples frames[f0,f1] anim out_fps blur preview_frames pct exposure fstop bloom raytrace clay save_blend shots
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
N = 468
F0, F1 = P.get("frames", [1, N])
sc.frame_start, sc.frame_end = 1, N
STATS = {}


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


C_MAIN = bpy.data.collections.new("watch"); sc.collection.children.link(C_MAIN)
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
        elif axis == "y":
            hb = tmp_obj(name + "_half", lambda bm: box(bm, (-80, cut_x, -80), (80, cut_x + 80, 80)))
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
            c_, n_ = {"x": (p.center.x, p.normal.x), "y": (p.center.y, p.normal.y)}.get(axis, (p.center.z, p.normal.z))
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


# ================= 機械錶：材質 =================
def ruby(name):
    m = new_mat(name)
    nt, N_, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (0.85, 0.03, 0.07, 1)
    for k_ in ("use_raytrace_refraction",):
        try:
            setattr(m, k_, True)
        except Exception:
            pass
    b.inputs["Roughness"].default_value = 0.06
    b.inputs["Metallic"].default_value = 0.0
    for k_, v_ in (("Transmission Weight", 1.0), ("IOR", 1.77), ("Coat Weight", 0.8), ("Coat Roughness", 0.02)):
        try:
            b.inputs[k_].default_value = v_
        except Exception:
            pass
    b.inputs["Emission Color"].default_value = (1.0, 0.35, 0.05, 1)
    b.inputs["Emission Strength"].default_value = 0.0
    return m


def geneva(name, col):
    """日內瓦波紋（Côtes de Genève）：沿 X 的寬條紋做粗糙度與凹凸。"""
    m = metal(name, col, rough=(0.10, 0.20), brush=6.0, scratch=0.015, grime=0.05)
    nt, N_, L, b = nodes_of(m)
    tc = N_.new("ShaderNodeTexCoord")
    wv = N_.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Y"
    wv.inputs["Scale"].default_value = 0.9; wv.inputs["Distortion"].default_value = 0.0
    L.new(tc.outputs["Generated" if False else "Object"], wv.inputs["Vector"])
    mr = N_.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.08; mr.inputs["To Max"].default_value = 0.30
    L.new(wv.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    return m


def glass(name):
    m = new_mat(name)
    nt, N_, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (0.9, 0.95, 1.0, 1)
    b.inputs["Roughness"].default_value = 0.02
    b.inputs["Alpha"].default_value = P.get("glass_alpha", 0.10)
    try:
        m.surface_render_method = "BLENDED"
    except Exception:
        pass
    return m


def leather(name, col, scale=18.0):
    m = paint(name, col, rough=0.55, bump_k=0.25, scale=scale)
    return m


def perlage(name, col):
    """珍珠紋（perlage）：Voronoi 距離做一圈圈重疊的小圓紋（粗糙度＋凹凸）。"""
    m = metal(name, col, rough=(0.22, 0.30), brush=1.0, scratch=0.0, grime=0.03)
    nt, N_, L, b = nodes_of(m)
    tc = N_.new("ShaderNodeTexCoord")
    vo = N_.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 6.0
    L.new(tc.outputs["Object"], vo.inputs["Vector"])
    mt = N_.new("ShaderNodeMath"); mt.operation = "MULTIPLY"; mt.inputs[1].default_value = 40.0
    L.new(vo.outputs["Distance"], mt.inputs[0])
    sn = N_.new("ShaderNodeMath"); sn.operation = "SINE"; L.new(mt.outputs[0], sn.inputs[0])
    mr = N_.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1.0
    mr.inputs["To Min"].default_value = 0.2; mr.inputs["To Max"].default_value = 0.29
    L.new(sn.outputs[0], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    bump = N_.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.02; bump.inputs["Distance"].default_value = 0.01
    L.new(sn.outputs[0], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


RHOD = geneva("rhodium_bridge", (0.80, 0.81, 0.83))
PLATE = perlage("main_plate", (0.62, 0.63, 0.65))
STEELP = metal("polished_steel", (0.78, 0.79, 0.81), rough=(0.05, 0.14), brush=60, scratch=0.01, grime=0.03)
CASE_M = metal("case_steel", (0.74, 0.75, 0.77), rough=(0.10, 0.22), brush=200, scratch=0.02, grime=0.04)
GILT = metal("gilt_wheel", (0.93, 0.70, 0.36), rough=(0.12, 0.24), brush=3.0, scratch=0.015, grime=0.06)
GLUCY = metal("glucydur", (0.96, 0.74, 0.44), rough=(0.05, 0.13), brush=50, scratch=0.006, grime=0.03)
BLUED = metal("blued_steel", (0.04, 0.10, 0.42), rough=(0.08, 0.16), brush=30, scratch=0.01, grime=0.02)
SPRING_M = metal("hairspring", (0.30, 0.36, 0.55), rough=(0.12, 0.2), brush=20, scratch=0.005, grime=0.02)
CUT_C = cutface("cut_case", (1.0, 0.36, 0.04))
RUBY = ruby("ruby")
STONE_IN, STONE_OUT, PIN_M = ruby("stone_entry"), ruby("stone_exit"), ruby("impulse_pin")
GLASS = glass("sapphire")
PAD = leather("leather_pad", (0.10, 0.05, 0.03), scale=14.0)
STRAP = leather("leather_strap", (0.16, 0.08, 0.035), scale=30.0)

# ================= 尺寸（約 1 單位 = 1 mm） =================
E = Vector((-4.2, 0.0, 0.0))          # 擒縱輪中心
PV = Vector((-1.0, 0.0, 0.0))         # 擒縱叉軸
BC = Vector((2.9, 0.0, 0.0))          # 擺輪中心
CW = Vector((-2.0, -5.0, 0.0))        # 機芯／錶殼中心
PIN_R = 0.9                            # 衝擊釘半徑
LIFT = 52.0                            # 升角（衝擊釘在叉口裡的角度範圍）
AMP = 270.0                            # 擺輪振幅（維基：約 ±270°）
TEETH, PITCH, STEP = 15, 24.0, 12.0    # 擒縱輪 15 齒、齒距 24°、每拍 12°
LOCK_A = 35.0                          # W=0 時被進瓦鎖住的齒的角度
PHI0 = math.degrees(math.atan2(PIN_R * math.sin(math.radians(LIFT / 2)), (BC.x - PV.x) - PIN_R * math.cos(math.radians(LIFT / 2))))
F4 = E + Vector((-0.53, -0.85, 0)).normalized() * 3.62     # 四輪（80 齒）咬擒縱小齒輪（8 齒）
BAR = Vector((-6.0, -10.6, 0.0))      # 發條盒
CUTY = -6.2                            # 剖面：y < CUTY 的近側（主夾板、錶殼、錶耳、發條盒）拿走
N_OSC = 30                             # 整支片擺輪來回的次數（擒縱輪 720°、四輪 72° → 循環無縫）


def lathe_loop(bm, prof, seg=64, c=(0, 0, 0)):
    """封閉輪廓繞 Z 車削（環、輪框），不加端蓋。"""
    rings = [[bm.verts.new((c[0] + r * math.cos(2 * math.pi * k / seg), c[1] + r * math.sin(2 * math.pi * k / seg), c[2] + h))
              for k in range(seg)] for r, h in prof]
    for a, b in zip(rings, rings[1:] + rings[:1]):
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))


def prism(bm, pts, z0, z1):
    clean = []
    for p in pts:
        if not clean or (abs(p[0] - clean[-1][0]) > 1e-5 or abs(p[1] - clean[-1][1]) > 1e-5):
            clean.append(p)
    if abs(clean[0][0] - clean[-1][0]) < 1e-5 and abs(clean[0][1] - clean[-1][1]) < 1e-5:
        clean.pop()
    vs = [bm.verts.new((x, y, z0)) for x, y in clean]
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    nv = [g for g in r["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=Vector((0, 0, z1 - z0)), verts=nv)


def polar(c, a_deg, r):
    a = math.radians(a_deg)
    return (c[0] + r * math.cos(a), c[1] + r * math.sin(a))


def bar_pts(p, q, w0, w1=None):
    w1 = w0 if w1 is None else w1
    p, q = Vector((p[0], p[1], 0)), Vector((q[0], q[1], 0))
    d = (q - p).normalized(); n = Vector((-d.y, d.x, 0))
    return [tuple(p + n * w0 / 2)[:2], tuple(q + n * w1 / 2)[:2], tuple(q - n * w1 / 2)[:2], tuple(p - n * w0 / 2)[:2]]


def disk(bm, c, r, z0, z1, seg=48):
    lathe(bm, [(0, z0), (r, z0), (r, z1), (0, z1)], seg, "Z", (c[0], c[1], 0))


def gear_pts(c, n, r_root, r_tip, phase=0.0):
    p = 360.0 / n
    pts = []
    for k in range(n):
        a = phase + k * p
        pts += [polar(c, a - 0.30 * p, r_root), polar(c, a - 0.17 * p, r_tip), polar(c, a + 0.17 * p, r_tip), polar(c, a + 0.30 * p, r_root)]
    return pts


def club_pts(c, r_root=1.3, r_tip=2.0):
    pts = []
    for k in range(TEETH):
        a = LOCK_A + k * PITCH
        pts += [polar(c, a - 6.5, r_root), polar(c, a - 1.7, r_tip), polar(c, a + 0.6, r_tip), polar(c, a + 3.4, r_tip - 0.12),   # 棒形齒（club tooth）
                polar(c, a + 4.2, r_tip - 0.34), polar(c, a + 6.0, r_root + 0.08)]
    return pts


def windows(bm, c, r0, r1, n, spoke_deg, z0, z1, phase=0.0):
    for k in range(n):
        a0 = phase + k * 360.0 / n + spoke_deg / 2
        a1 = phase + (k + 1) * 360.0 / n - spoke_deg / 2
        m = 10
        pts = [polar(c, a0 + (a1 - a0) * i / m, r1) for i in range(m + 1)] + [polar(c, a1 - (a1 - a0) * i / m, r0) for i in range(m + 1)]
        prism(bm, pts, z0, z1)


def cyl_dir(bm, p0, p1, r, seg=16):
    p0, p1 = Vector(p0), Vector(p1)
    L_ = (p1 - p0).length
    vs = lathe(bm, [(0, 0), (r, 0), (r, L_), (0, L_)], seg, "Z")
    q = (p1 - p0).normalized().to_track_quat("Z", "Y")
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=q.to_matrix(), verts=vs)
    bmesh.ops.translate(bm, vec=p0, verts=vs)


def at(v, *off):
    return (v.x + (off[0] if off else 0), v.y + (off[1] if len(off) > 1 else 0))


# ================= 機芯主夾板 =================
PLATE_FAR = solid("main_plate", lambda bm: disk(bm, CW, 12.5, -1.2, 0.0, 128), [], bevel=0.04, half="A", axis="y", cut_x=CUTY, mats=(PLATE, CUT_C))
PLATE_NEAR = solid("main_plate_near", lambda bm: disk(bm, CW, 12.5, -1.2, 0.0, 128), [], bevel=0.04, half="B", axis="y", cut_x=CUTY, mats=(PLATE, CUT_C))
for v_ in (E, PV):     # 夾板上的寶石軸承（下方）
    plain(f"plate_jewel{v_.x}", lambda bm, v_=v_: disk(bm, v_, 0.32, 0.0, 0.05, 24), (RUBY,))

# ================= 擒縱輪（15 齒）＋小齒輪 =================
ESC = empty("escape_wheel_pivot", (E.x, E.y, 0))
o = (0, 0)
EW = solid("escape_wheel", lambda bm: prism(bm, club_pts(o), 0.45, 0.6),
           [("DIFFERENCE", lambda bm: windows(bm, o, 0.42, 1.12, 4, 22, 0.3, 0.8))], bevel=0.01, mats=(STEELP,))
EW.parent = ESC
plain("escape_hub", lambda bm: disk(bm, o, 0.42, 0.4, 0.66, 32), (STEELP,), parent=ESC)
plain("escape_arbor", lambda bm: disk(bm, o, 0.09, 0.0, 1.32, 16), (STEELP,), parent=ESC)
plain("escape_pinion", lambda bm: prism(bm, gear_pts(o, 8, 0.36, 0.56), 0.05, 0.4), (STEELP,), parent=ESC)

# ================= 四輪（80 齒、5 輻） =================
F4G = empty("fourth_wheel_pivot", (F4.x, F4.y, 0))
W4 = solid("fourth_wheel", lambda bm: prism(bm, gear_pts(o, 80, 2.86, 3.0), 0.1, 0.25),
           [("DIFFERENCE", lambda bm: windows(bm, o, 0.65, 2.5, 5, 14, 0.0, 0.4))], bevel=0.008, mats=(GILT,))
W4.parent = F4G
plain("fourth_hub", lambda bm: disk(bm, o, 0.65, 0.05, 0.32, 32), (GILT,), parent=F4G)
plain("fourth_arbor", lambda bm: disk(bm, o, 0.1, 0.0, 1.35, 16), (STEELP,), parent=F4G)

# ================= 發條盒（靜止，背景） =================
BARREL = plain("barrel", lambda bm: prism(bm, gear_pts(at(BAR), 90, 3.85, 4.0), 0.1, 0.9), (GILT,))

# ================= 擒縱叉（含兩顆紅寶石） =================
FORK = empty("pallet_fork_pivot", (PV.x, PV.y, 0))
lp = lambda w: (w[0] - PV.x, w[1] - PV.y)     # 世界 → 叉的本地座標
U_IN, U_OUT = 30.0, -30.0
plain("fork_hub", lambda bm: disk(bm, (0, 0), 0.32, 0.5, 0.62, 32), (STEELP,), parent=FORK)
plain("fork_arbor", lambda bm: disk(bm, (0, 0), 0.08, 0.0, 1.32, 16), (STEELP,), parent=FORK)
solid("fork_lever", lambda bm: prism(bm, bar_pts((0.15, 0), (2.72, 0), 0.26, 0.17), 0.5, 0.62), [], bevel=0.025, mats=(STEELP,)).parent = FORK
plain("fork_end", lambda bm: (prism(bm, [(2.70, -0.23), (2.86, -0.23), (2.86, 0.23), (2.70, 0.23)], 0.5, 0.62),
                              prism(bm, [(2.86, 0.13), (3.05, 0.13), (3.05, 0.22), (2.86, 0.23)], 0.5, 0.62),
                              prism(bm, [(2.86, -0.23), (3.05, -0.22), (3.05, -0.13), (2.86, -0.13)], 0.5, 0.62)), (STEELP,), parent=FORK)
STONES = []
for nm, ang, mat in (("entry", U_IN, STONE_IN), ("exit", U_OUT, STONE_OUT)):
    seat0, seat1 = lp(polar(E, ang, 2.28)), lp(polar(E, ang, 2.9))
    solid(f"fork_arm_{nm}", lambda bm, s0=seat0, s1=seat1: (prism(bm, bar_pts((0, 0), s0, 0.34, 0.30), 0.5, 0.62),
                                                         prism(bm, bar_pts(s0, s1, 0.40), 0.5, 0.62)),
          [], bevel=0.025, mats=(STEELP,)).parent = FORK
    a = math.radians(ang); u = Vector((math.cos(a), math.sin(a), 0)); v = Vector((-math.sin(a), math.cos(a), 0))

    def stone(bm, u=u, v=v):
        pts = []
        for r_, t_ in ((2.02, 0.11), (2.78, 0.11), (2.78, -0.11), (2.16, -0.11)):
            w = E + u * r_ + v * t_
            pts.append(lp(w))
        prism(bm, pts, 0.43, 0.69)
    STONES.append(plain(f"pallet_stone_{nm}", stone, (mat,), parent=FORK))

# ================= 擺輪（輪框、3 輻、4 顆配重螺絲、雙圓盤＋衝擊釘） =================
BAL = empty("balance_pivot", (BC.x, BC.y, 0))
plain("balance_rim", lambda bm: lathe_loop(bm, [(3.4, 1.5), (4.0, 1.5), (4.0, 1.85), (3.4, 1.85)], 128), (GLUCY,), parent=BAL)
for k in range(3):
    a = 90 + k * 120
    plain(f"balance_arm{k}", lambda bm, a=a: prism(bm, bar_pts((0, 0), polar((0, 0), a, 3.55), 0.42, 0.34), 1.55, 1.68), (GLUCY,), parent=BAL)
for k in range(4):
    a = math.radians(45 + k * 90)
    plain(f"mass_screw{k}", lambda bm, a=a: (cyl_dir(bm, (3.95 * math.cos(a), 3.95 * math.sin(a), 1.675), (4.32 * math.cos(a), 4.32 * math.sin(a), 1.675), 0.2, 20)),
          (GILT,), parent=BAL)
plain("balance_hub", lambda bm: disk(bm, (0, 0), 0.5, 1.48, 1.75, 32), (GLUCY,), parent=BAL)
plain("balance_staff", lambda bm: disk(bm, (0, 0), 0.1, 0.35, 2.95, 16), (STEELP,), parent=BAL)
plain("impulse_roller", lambda bm: disk(bm, (0, 0), 0.98, 0.74, 0.82, 48), (STEELP,), parent=BAL)
plain("impulse_pin", lambda bm: disk(bm, (-PIN_R, 0), 0.11, 0.40, 0.82, 20), (PIN_M,), parent=BAL)
plain("collet", lambda bm: disk(bm, (0, 0), 0.42, 2.05, 2.32, 32), (STEELP,), parent=BAL)

# ================= 游絲（每格照擺輪角度重算形狀：內端跟著轉、外端固定在樁上） =================
HS_TURNS, HS_R0, HS_R1, HS_A_END = 12, 0.5, 2.45, 90.0
HS_PER, HS_W, HS_Z0, HS_Z1 = 96, 0.035, 2.12, 2.28
_n = HS_TURNS * HS_PER
HS_BASE = []      # (r, a, z, s)
for i in range(_n + 1):
    s = i / _n
    r_ = HS_R0 + (HS_R1 - HS_R0) * s
    a_ = math.radians(HS_A_END) - 2 * math.pi * HS_TURNS * (1 - s)
    for dr, z_ in ((-HS_W / 2, HS_Z0), (HS_W / 2, HS_Z0), (HS_W / 2, HS_Z1), (-HS_W / 2, HS_Z1)):
        HS_BASE.append((r_ + dr, a_, z_, s))


def hs_fill(bm):
    vs = [bm.verts.new((BC.x + r_ * math.cos(a_), BC.y + r_ * math.sin(a_), z_)) for r_, a_, z_, s in HS_BASE]
    for i in range(_n):
        a_, b_ = vs[4 * i:4 * i + 4], vs[4 * i + 4:4 * i + 8]
        for j in range(4):
            bm.faces.new((a_[j], a_[(j + 1) % 4], b_[(j + 1) % 4], b_[j]))
    bm.faces.new(vs[0:4]); bm.faces.new(list(reversed(vs[-4:])))


HAIR = plain("hairspring", hs_fill, (SPRING_M,), smooth_angle=3.0)
try:
    import numpy as np
    _HS = np.array(HS_BASE)
except Exception:
    np = None


def hairspring(theta_rad):
    me = HAIR.data
    if np is not None:
        a_ = _HS[:, 1] + theta_rad * (1 - _HS[:, 3])
        co = np.empty((len(_HS), 3))
        co[:, 0] = BC.x + _HS[:, 0] * np.cos(a_); co[:, 1] = BC.y + _HS[:, 0] * np.sin(a_); co[:, 2] = _HS[:, 2]
        me.vertices.foreach_set("co", co.ravel())
    else:
        for v_, (r_, a0, z_, s) in zip(me.vertices, HS_BASE):
            a_ = a0 + theta_rad * (1 - s)
            v_.co = (BC.x + r_ * math.cos(a_), BC.y + r_ * math.sin(a_), z_)
    me.update()


plain("hairspring_stud", lambda bm: box(bm, (BC.x - 0.22, BC.y + 2.35, 2.05), (BC.x + 0.22, BC.y + 2.75, 2.55)), (STEELP,))

# ================= 夾板（開場在，剖面時變透明）＋藍鋼螺絲 =================
COCK_FOOT = (7.8, 1.5)
GH = [PLATE_NEAR, BARREL]     # 第 1 組透明化：夾板、錶背、近側錶殼、近側主夾板
def bridge(name, base, ops, axis_val, keep_ge):
    """夾板剖開：keep 那一截留在主夾板上（切面亮橘），另一截放進透明組。"""
    keep = solid(name, base, ops, bevel=0.05, half="A" if keep_ge else "B", axis="x", cut_x=axis_val, mats=(RHOD, CUT_C))
    gone = solid(name + "_cut", base, ops, bevel=0.05, half="B" if keep_ge else "A", axis="x", cut_x=axis_val, mats=(RHOD, CUT_C))
    GH.append(gone)
    return keep


bridge("balance_cock", lambda bm: (disk(bm, at(BC), 1.6, 2.55, 2.95, 64),
                                   prism(bm, bar_pts(at(BC), COCK_FOOT, 1.9, 2.7), 2.55, 2.95)),
       [("UNION", lambda bm: box(bm, (COCK_FOOT[0] - 1.3, COCK_FOOT[1] - 1.3, 0.0), (COCK_FOOT[0] + 1.3, COCK_FOOT[1] + 1.3, 2.95)))], 6.6, True)
GH.append(plain("cock_jewel", lambda bm: disk(bm, at(BC), 0.38, 2.95, 3.02, 32), (RUBY,)))
bridge("escape_bridge", lambda bm: (prism(bm, bar_pts(at(E), at(PV), 1.1), 1.0, 1.35),
                                    prism(bm, bar_pts(at(E), (-10.4, 3.8), 1.5, 2.2), 1.0, 1.35),
                                    disk(bm, at(E), 0.55, 1.0, 1.35, 32), disk(bm, at(PV), 0.55, 1.0, 1.35, 32)),
       [("UNION", lambda bm: box(bm, (-11.3, 2.7, 0.0), (-9.3, 4.9, 1.35)))], -8.4, False)
bridge("train_bridge", lambda bm: (prism(bm, bar_pts(at(F4), (-12.6, -4.0), 1.4, 2.2), 1.0, 1.35),
                                   disk(bm, at(F4), 0.6, 1.0, 1.35, 32)),
       [("UNION", lambda bm: box(bm, (-13.6, -5.0, 0.0), (-11.6, -3.0, 1.35)))], -10.4, False)
GH.append(solid("barrel_bridge", lambda bm: (disk(bm, at(BAR), 4.4, 1.0, 1.4, 96),
                                             prism(bm, bar_pts(at(BAR), (-12.0, -12.0), 3.0, 3.6), 1.0, 1.4)),
                [("UNION", lambda bm: box(bm, (-13.2, -13.4, 0.0), (-11.0, -10.9, 1.4)))], bevel=0.05, mats=(RHOD,)))
GH.append(plain("ratchet_wheel", lambda bm: prism(bm, [p for k in range(36) for p in (polar(at(BAR), k * 10, 2.4), polar(at(BAR), k * 10 + 8.5, 2.75))],
                                                1.4, 1.72), (STEELP,)))
for v_ in (E, PV, F4):
    GH.append(plain(f"bridge_jewel{v_.x:.1f}", lambda bm, v_=v_: disk(bm, at(v_), 0.3, 1.35, 1.4, 24), (RUBY,)))
for nm, pxy, zt in (("s1", (-10.3, 3.8), 1.35), ("s2", (-12.6, -4.0), 1.35), ("s3", (-12.1, -12.1), 1.4), ("s4", COCK_FOOT, 2.95),
                    ("s5", at(BAR), 1.72)):
    GH.append(plain(f"screw_{nm}", lambda bm, pxy=pxy, zt=zt: lathe(bm, [(0, zt), (0.55, zt), (0.55, zt + 0.12), (0.4, zt + 0.22), (0, zt + 0.24)], 32, "Z",
                                                                      (pxy[0], pxy[1], 0)), (BLUED,)))

# ================= 錶殼（近側一半剖開、切面亮橘）、錶背、錶耳、錶冠、錶帶、皮墊 =================
def case_base(bm):
    lathe_loop(bm, [(13.0, -3.2), (15.4, -3.2), (16.4, -2.4), (16.6, 1.0), (16.2, 3.6), (13.0, 3.6)], 192, (CW.x, CW.y, 0))


def lug_fill(bm, sy):
    for sx in (-1, 1):
        x0, x1 = sorted((CW.x + sx * 8.0, CW.x + sx * 10.4))
        y0, y1 = sorted((CW.y + sy * 13.5, CW.y + sy * 20.5))
        box(bm, (x0, y0, -2.9), (x1, y1, 1.6))


def lugs(name, sy):
    return solid(name, lambda bm: lug_fill(bm, sy), [], bevel=0.45, mats=(CASE_M,))


def solid_y(name, fill, keep_far, mats):
    """沿 y = CW.y 剖開；keep_far=True 留遠側（y ≥ CW.y），切面用第 2 個材質。"""
    ob = tmp_obj(name + "_tmp", fill)
    hb = tmp_obj(name + "_half", lambda bm: box(bm, (-80, CUTY, -80), (80, CUTY + 80, 80))); hb.hide_render = True
    bool_mod(ob, "INTERSECT" if keep_far else "DIFFERENCE", hb)
    me = bake(ob)
    for o_ in (ob, hb):
        bpy.data.objects.remove(o_, do_unlink=True)
    sgn = -1 if keep_far else 1
    mi = [1 if (abs(p.center.y - CUTY) < 1e-3 and p.normal.y * sgn > 0.99) else 0 for p in me.polygons]
    me.name = name
    me.materials.clear()
    res = bpy.data.objects.new(name, me); C_MAIN.objects.link(res)
    finish(res, mats, 0.5)
    me.polygons.foreach_set("material_index", mi)
    return res


CASE_FAR = solid_y("case", case_base, True, (CASE_M, CUT_C))
CASE_NEAR = solid_y("case_near", case_base, False, (CASE_M, CUT_C))
GH.append(CASE_NEAR)
lugs("lugs_far", 1)
GH.append(lugs("lugs_near", -1))
GH.append(plain("caseback_ring", lambda bm: lathe_loop(bm, [(11.9, 3.6), (16.1, 3.6), (15.9, 4.25), (12.3, 4.55), (11.9, 4.55)], 192, (CW.x, CW.y, 0)),
                (CASE_M,)))
GH.append(plain("caseback_glass", lambda bm: disk(bm, at(CW), 12.0, 3.95, 4.42, 128), (GLASS,)))
plain("crown", lambda bm: (cyl_dir(bm, (CW.x - 16.0, CW.y, 0.2), (CW.x - 17.6, CW.y, 0.2), 0.9, 24),
                           lathe(bm, [(0, -19.8), (1.7, -19.8), (1.85, -19.5), (1.85, -17.9), (1.6, -17.6), (0, -17.6)], 40, "X",
                                 (0, CW.y, 0.2))), (CASE_M,))
for sy in (-1, 1):
    y0, y1 = sorted((CW.y + sy * 19.6, CW.y + sy * 60.0))
    plain(f"strap{sy}", lambda bm, y0=y0, y1=y1: box(bm, (CW.x - 8.2, y0, -3.2), (CW.x + 8.2, y1, -2.35)), (STRAP,))
    plain(f"strap_bar{sy}", lambda bm, sy=sy: cyl_dir(bm, (CW.x - 8.2, CW.y + sy * 19.0, -1.0), (CW.x + 8.2, CW.y + sy * 19.0, -1.0), 0.75, 20),
          (STRAP,))
plain("pad", lambda bm: box(bm, (-400, -400, -9.0), (400, 400, -3.2)), (PAD,))

if CLAY:
    clay = new_mat("clay"); cb = nodes_of(clay)[3]
    cb.inputs["Base Color"].default_value = (0.48, 0.48, 0.47, 1); cb.inputs["Roughness"].default_value = 0.7
    for o_ in C_MAIN.objects:
        if o_.type == "MESH":
            for i in range(len(o_.material_slots)):
                o_.material_slots[i].material = clay


def ghost_group(objs, tag):
    bsdf, copies = [], {}
    for o_ in objs:
        for slot in o_.material_slots:
            m0 = slot.material
            if m0 is None:
                print("NO MATERIAL", o_.name, [s_.material for s_ in o_.material_slots])
                continue
            if m0.name not in copies:
                mc = m0.copy(); mc.name = m0.name + "_" + tag
                for k_, v_ in (("surface_render_method", P.get("ghost_method", "BLENDED")), ("use_transparent_shadow", True)):
                    try:
                        setattr(mc, k_, v_)
                    except Exception as ex:
                        print("ghost mat", k_, ex)
                copies[m0.name] = mc
                b_ = nodes_of(mc)[3]
                bsdf.append((b_, b_.inputs["Alpha"].default_value))
            slot.material = copies[m0.name]
        stat("ghost_objects")
    return objs, bsdf


GHOSTS = [ghost_group(GH, "g1")]

# ================= 世界與燈：產品攝影（大柔光箱從上方、冷色輪廓、暖色補光） =================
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
bg.inputs["Strength"].default_value = P.get("world_k", 0.5)
bgc = wn.nodes.new("ShaderNodeBackground"); bgc.inputs["Color"].default_value = (0.05, 0.034, 0.024, 1)
lpn = wn.nodes.new("ShaderNodeLightPath"); mxw = wn.nodes.new("ShaderNodeMixShader")
wn.links.new(lpn.outputs["Is Camera Ray"], mxw.inputs[0]); wn.links.new(bg.outputs[0], mxw.inputs[1]); wn.links.new(bgc.outputs[0], mxw.inputs[2])
wn.links.new(mxw.outputs[0], wout.inputs["Surface"])


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    stat("lights")
    return ob


area("key_softbox", (-26, -20, 30), (0, -2, 0), 16, P.get("key_w", 4200), (1.0, 0.86, 0.68))
area("rim_cool", (24, 14, 16), (0, 0, 0), 10, P.get("rim_w", 4200), (0.72, 0.84, 1.0))
area("top_fill", (2, -4, 44), (0, -2, 0), 24, P.get("top_w", 450), (1.0, 0.97, 0.92))
area("low_card", (-4, -30, 6), (0, 0, 1), 12, P.get("card_w", 500), (1.0, 0.9, 0.78))
for i_, (bx, by, bz, br, bcol) in enumerate([(-30, 70, 14, 1.6, (1.0, 0.7, 0.4)), (12, 85, 22, 2.2, (1.0, 0.8, 0.55)),
                                              (40, 60, 9, 1.3, (0.9, 0.95, 1.0)), (-55, 95, 30, 2.6, (1.0, 0.65, 0.35)),
                                              (60, 110, 26, 2.0, (1.0, 0.85, 0.6)), (-10, 120, 12, 1.8, (0.8, 0.9, 1.0))]):
    plain(f"bokeh{i_}", lambda bm, bx=bx, by=by, bz=bz, br=br: lathe(bm, [(0, bz - br), (br, bz), (0, bz + br)], 16, "Z", (bx, by, 0)),
          (glow(f"bokeh_m{i_}", bcol, 6.0),))
area("back_kick", (-10, 30, 10), (0, 0, 1), 12, P.get("kick_w", 900), (0.8, 0.88, 1.0))

# ================= 相機 =================
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = 32
cam.data.clip_start = 0.2; cam.data.clip_end = 600
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.aperture_fstop = P.get("fstop", 2.8)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
BD = bpy.data.objects.new("backdrop", bpy.data.meshes.new("backdrop")); sc.collection.objects.link(BD)
bmb = bmesh.new(); box(bmb, (-200, -200, -0.01), (200, 200, 0.0)); bmb.to_mesh(BD.data); bmb.free()
BD.data.materials.append(backdrop_mat()); BD.parent = cam; BD.location = (0, 0, -500)
BD.visible_shadow = False
for a_ in ("visible_glossy", "visible_diffuse"):
    try:
        setattr(BD, a_, False)
    except Exception:
        pass

# 鏡頭關鍵點：(格, 相機位置, 對焦點, 焦距)。最後一格＝第 1 格（循環）。
EXT = ((2.5, -27.5, 29.0), (-2.0, -4.2, 0.8), 36)
SHOTS = [
    (1, *EXT),                                                   # 錶背：擺輪以真實速度在擺
    (30, (1.0, -21.0, 22.0), (-1.3, -2.4, 0.8), 36),             # 慢慢推近
    (66, (-14.0, -6.5, 15.5), (-0.8, -0.6, 0.9), 34),            # 時間變慢、近側切開，繞到側邊：擒縱輪在下、擺輪在上
    (130, (-15.0, 2.0, 13.5), (0.2, 0.0, 0.9), 35),              # 擺輪＋游絲來回擺（緩慢環繞）
    (178, (-13.5, -2.6, 10.4), (-1.9, 0.0, 0.6), 46),             # 特寫：擒縱輪、叉、兩顆寶石
    (250, (-12.6, -1.2, 9.6), (-1.6, 0.0, 0.6), 48),             # 慢推近（放開、衝擊、鎖住）
    (282, (-9.5, -3.4, 9.0), (0.3, 0.0, 0.8), 44),               # 3/4 俯視：叉被衝擊釘撥動、寶石放開又鎖住
    (334, (-10.5, -1.0, 9.6), (0.0, 0.0, 0.8), 42),
    (378, (-14.5, -5.0, 13.5), (-0.5, -0.6, 1.0), 33),           # 拉開：整個擒縱＋剖面
    (420, (-0.5, -20.0, 21.0), (-1.2, -2.2, 0.9), 35),           # 速度回到真實、錶背回來
    (N, *EXT),
]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    CURVES.append((ys, pchip_slopes(_SX, ys)))


def cam_at(f):
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    return Vector(v[0:3]), Vector(v[3:6]), v[6]


# ================= 時間軸（24 格） =================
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


REAL = 4.0 / 24.0          # 真實速度：4 Hz（每秒 8 拍）÷ 24 格 → 每格 1/6 次來回
SLOW = 1.0 / 48.0          # 慢動作基準
T = {"real_in": (1, 36), "slow_down": (36, 70), "ultra": (150, 330), "speed_up": (395, 440), "ghost": (38, 66), "ghost_back": (424, 456)}
ULTRA_K, ULTRA_SIG = 0.06, 0.04


def rate_f(f):
    return keyframes(f, [(1, REAL), (36, REAL), (70, SLOW), (395, SLOW), (440, REAL), (N, REAL)])


def ultra_u(f):
    return keyframes(f, [(150, 0.0), (172, 1.0), (308, 1.0), (330, 0.0)])


TAU0, H = 0.1, 0.02


def integrate(c):
    taus = [TAU0]
    tau, f = TAU0, 1.0
    steps = int(round((N - 1) / H))
    for _ in range(steps):
        def d(ff, tt):
            dd = tt - round(2 * tt) / 2
            g = 1 - ultra_u(ff) * (1 - ULTRA_K) * math.exp(-(dd / ULTRA_SIG) ** 2)
            return c * rate_f(ff) * g
        k1 = d(f, tau); k2 = d(f + H / 2, tau + H / 2 * k1)
        tau += H * k2; f += H
        taus.append(tau)
    return taus


lo, hi = 0.5, 3.0
for _ in range(40):
    mid = (lo + hi) / 2
    if integrate(mid)[-1] - TAU0 < N_OSC:
        lo = mid
    else:
        hi = mid
TAUS = integrate((lo + hi) / 2)
_fix = N_OSC / (TAUS[-1] - TAU0)
TAUS = [TAU0 + (t - TAU0) * _fix for t in TAUS]      # 誤差修到剛好 30 次（循環）
STATS["rate_scale"] = round((lo + hi) / 2, 4)


def tau_at(f):
    x = (max(1.0, min(float(N), f)) - 1.0) / H
    i = min(int(x), len(TAUS) - 2)
    return TAUS[i] + (TAUS[i + 1] - TAUS[i]) * (x - i)




def mech(f):
    """回傳 θ（擺輪角，度）、φ（叉角，度）、W（擒縱輪角，度）、j、p、q。全部由相位 τ 算。"""
    tau = tau_at(f)
    th = AMP * math.sin(2 * math.pi * tau)
    j = int(round(2 * tau))
    s = 1 if j % 2 == 0 else -1
    p = max(0.0, min(1.0, (s * th + LIFT / 2) / LIFT))
    if abs(tau - j / 2) > 0.2:      # 離交會點很遠：靠在限位上
        p = 0.0 if tau < j / 2 else 1.0
    if 0.0 < p < 1.0:
        tr = math.radians(th)
        phi = math.degrees(math.atan2(-PIN_R * math.sin(tr), (BC.x - PV.x) - PIN_R * math.cos(tr)))
    else:
        phi = s * PHI0 if p <= 0.0 else -s * PHI0
    q = ss((p - 0.48) / (0.97 - 0.48))
    W = -STEP * (j + q)
    return tau, th, phi, W, j, p, q


def emis(m, v, col=None):
    b_ = nodes_of(m)[3]
    b_.inputs["Emission Strength"].default_value = v
    if col is not None:
        b_.inputs["Emission Color"].default_value = (*col, 1)


ORANGE, CYAN = (1.0, 0.38, 0.05), (0.25, 0.8, 1.0)


def ghost_w(f):
    return min(1.0, 1 - ramp(f, *T["ghost"]) + ramp(f, *T["ghost_back"]))


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    gw = ghost_w(f)
    for objs, bsdf in GHOSTS:
        for b_, a0 in bsdf:
            b_.inputs["Alpha"].default_value = a0 * gw
        for o_ in objs:
            o_.hide_render = gw < 0.01
    tau, th, phi, W, j, p, q = mech(f)
    BAL.rotation_euler = (0, 0, math.radians(th))
    FORK.rotation_euler = (0, 0, math.radians(phi))
    ESC.rotation_euler = (0, 0, math.radians(W))
    F4G.rotation_euler = (0, 0, math.radians(-W * 8 / 80))
    hairspring(math.radians(th))
    # 發光（只在慢動作段）：衝擊時衝擊釘和被推的寶石亮橘，鎖住那一下另一顆寶石亮青
    u = ramp(f, 70, 110) * (1 - ramp(f, 380, 400))
    imp = u * 14.0 * (math.sin(math.pi * p) if 0 < p < 1 else 0.0)
    emis(PIN_M, imp, ORANGE)
    push, lock = (STONE_IN, STONE_OUT) if j % 2 == 0 else (STONE_OUT, STONE_IN)
    after = tau - (j / 2 + 0.0154)
    lk = u * 18.0 * math.exp(-max(0.0, after) / 0.03) if (p >= 1.0 and after > 0) else 0.0
    emis(push, u * 14.0 * math.sin(math.pi * q) if 0 < q < 1 else 0.0, ORANGE)
    emis(lock, lk, CYAN)
    la, ta, lens = cam_at(f)
    cam.location = la; tgt.location = ta
    cam.data.lens = lens
    d = la - ta
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = max(0.1, min(1.0, d.length * 0.02))


bpy.app.handlers.frame_change_pre.clear()
bpy.app.handlers.frame_change_pre.append(update)

# 統計：每一拍「鎖住」的時間（秒，給滴答音效對點）、慢動作段的拍數
ticks, prev = [], None
for k in range(1, (N - 1) * 10 + 1):
    f = 1 + k / 10
    _, th, phi, W, j, p, q = mech(f)
    key = (j, p >= 1.0)
    if prev is not None and key != prev and p >= 1.0:
        ticks.append(round((f - 1) / 24, 3))
    prev = key
STATS["ticks_s"] = ticks
STATS["beats_total"] = 2 * N_OSC
STATS["phi0_deg"] = round(PHI0, 3)
STATS["escape_wheel_turn_deg"] = 2 * N_OSC * STEP
# 鎖住時寶石尖端到擒縱輪中心的距離（要 < 齒尖 2.0 才鎖得住；放開時要 > 2.0）
for sgn, nm in ((1, "entry"), (-1, "exit")):
    a = math.radians(30 * sgn)
    tip = E + Vector((math.cos(a), math.sin(a), 0)) * 2.02 - PV
    for ph, tag in ((PHI0, "plus"), (-PHI0, "minus")):
        rr = Matrix.Rotation(math.radians(ph), 3, "Z") @ tip + PV
        STATS[f"{nm}_tip_r_phi_{tag}"] = round((rr - E).length, 3)

# ================= 渲染設定 =================
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("clamp_surface_indirect", 6.0), ("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
                  ("shadow_resolution_scale", 1.0), ("use_gtao", True)):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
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
_smooth.blur(sc, P.get("blur", False), shutter=P.get("shutter", 0.5 * 24 / OUT_FPS))
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "frames": N}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "watch_escapement.blend"))
r.image_settings.file_format = "PNG"
if P.get("anim"):
    for i, t in _smooth.out_times(F0, F1, 24, OUT_FPS):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        _smooth.goto(sc, t, lerp=False)
        update(sc)
        r.filepath = path
        bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [N]):
        sc.frame_set(int(fr), subframe=fr - int(fr))
        update(sc)
        t0 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:06.1f}{'_clay' if CLAY else ''}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")
