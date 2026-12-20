"""四行程引擎剖面原理片 v2（2026-12-20，頻道 B「How It Works 3D」，套用使用者認可的 20 秒循環格式）。
零件、材質、氣門正時、正時鏈條、缸內氣體全部沿用 v1（world_how_4stroke.py，模型的說明看那支）；這支只重排時間軸與鏡頭：
- 468 格（24 fps = 19.5 秒），第 1 格就在動：工作台上的引擎以怠速 800 轉在跑（排氣頭管微紅、機身在震）。
- 1–2.5 秒：近側半邊抬走、進剖面，轉速同時降到每格 3°，四個行程看得清楚。
- 中段一次只講一件事：進氣（藍色）→ 壓縮（變亮變密）→ 火星塞點火、做功（火焰推活塞）→ 排氣（灰）。每個行程 60 格＝2.5 秒。
- 最後 3.5 秒：加速回怠速 800 轉、火光連閃，近側半邊合回去，鏡頭回到第 1 格的鏡位（循環）。
- 鏡頭用單調三次插值（PCHIP）走關鍵點，中間不會每個點停一下；沒有 v1 的爆炸圖。
用法：Blender -b --factory-startup -noaudio -P world_how_4stroke_v2.py -- params.json outdir
params: 同 v1（w h samples frames anim out_fps preview_frames pct exposure fstop lens bloom raytrace clay mblur save_blend shots）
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


# ---------------- 尺寸（1 單位 = 1 cm；缸徑 86、行程 86、連桿 140 mm） ----------------
R_CR = 4.3          # 曲柄半徑（行程 8.6）
L_ROD = 14.0
BORE = 4.3
DECK = 22.0
ROOF_H = 1.6        # 屋脊型燃燒室高度
PIN_TOP = 3.4       # 活塞銷到活塞頂
SKIRT = 2.4         # 活塞銷到裙部底
TILT = math.radians(20)
SEAT_Y = 2.3
CAM_D = 12.8        # 氣門座到凸輪中心（沿氣門軸）
BASE_R, LIFT = 1.6, 0.9
HALF_DUR = 115.0    # 氣門開啟半持續角（曲軸度）
TH_C = {"I": 105.0, "E": 615.0}   # 最大升程的曲軸角（進氣 0–180、壓縮、做功 360–540、排氣 540–720）
SPARK_TH = 350.0


def roof_z(y):
    return DECK + ROOF_H * (1 - min(1.0, abs(y) / BORE))


AX = {"I": Vector((0, -math.sin(TILT), math.cos(TILT))), "E": Vector((0, math.sin(TILT), math.cos(TILT)))}
SEAT = {"I": Vector((0, -SEAT_Y, roof_z(SEAT_Y))), "E": Vector((0, SEAT_Y, roof_z(SEAT_Y)))}
CAMC = {k: SEAT[k] + AX[k] * CAM_D for k in "IE"}
VR = {"I": 1.5, "E": 1.25}
PLUG_TIP = Vector((0, 0, DECK + ROOF_H - 0.45))
CHAIN_X = 8.6
SPR_R = {"C": 1.8, "I": 3.6, "E": 3.6}

C_MAIN = bpy.data.collections.new("engine"); sc.collection.children.link(C_MAIN)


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


ALU = cast_alu("cast_alu", (0.66, 0.66, 0.64))
ALU_DARK = cast_alu("cast_alu_dark", (0.5, 0.5, 0.49))
CUT = cutface("cut_alu", (0.44, 0.44, 0.43))
PISTON_M = metal("piston", (0.80, 0.80, 0.78), rough=(0.18, 0.32), brush=2, scratch=0.02, grime=0.25, scale=0.5)
CUT_P = cutface("cut_piston", (0.80, 0.66, 0.42))
RING_M = metal("ring", (0.25, 0.25, 0.27), rough=(0.2, 0.35), brush=60)
STEEL = metal("steel", (0.62, 0.63, 0.66), rough=(0.12, 0.26), brush=60, scratch=0.02)
FORGED = metal("forged", (0.36, 0.36, 0.38), rough=(0.32, 0.5), brush=3, grime=0.25)
CAM_M = metal("cam_steel", (0.58, 0.58, 0.6), rough=(0.2, 0.32), brush=8, scratch=0.01)
VALVE_M = metal("valve", (0.55, 0.55, 0.56), rough=(0.15, 0.3), brush=40)
SPRING_M = metal("spring", (0.30, 0.31, 0.34), rough=(0.25, 0.4), brush=20)
BUCKET_M = metal("bucket", (0.62, 0.62, 0.64), rough=(0.18, 0.3), brush=6)
CHAIN_M = metal("chain", (0.35, 0.35, 0.37), rough=(0.2, 0.35), brush=20, grime=0.2)
SPROCKET_M = metal("sprocket", (0.5, 0.5, 0.52), rough=(0.18, 0.32), brush=30)
NICKEL = metal("nickel", (0.75, 0.75, 0.76), rough=(0.12, 0.25), brush=30)
CERAMIC = plastic("ceramic", (0.85, 0.84, 0.80), rough=0.18, coat=0.6)
EXH_M = metal("exhaust_pipe", (0.30, 0.22, 0.17), rough=(0.3, 0.55), brush=3, grime=0.3, scale=0.4, emit=(1.0, 0.28, 0.05))
IRON = metal("liner_iron", (0.22, 0.22, 0.23), rough=(0.3, 0.45), brush=2, grime=0.1)
IRON_CUT = cutface("cut_iron", (0.2, 0.2, 0.22))
GASKET_M = metal("gasket", (0.55, 0.30, 0.16), rough=(0.25, 0.4), brush=10, metallic=0.9)
BRASS = metal("brass", (0.72, 0.55, 0.25), rough=(0.15, 0.3), brush=20)
COIL_M = plastic("coil", (0.02, 0.02, 0.025), rough=0.3, coat=0.5)
COIL_RED = plastic("coil_red", (0.5, 0.04, 0.02), rough=0.35, coat=0.4)
FILTER_M = plastic("filter", (0.55, 0.06, 0.04), rough=0.8)
FOAM_M = plastic("filter_foam", (0.35, 0.05, 0.03), rough=0.95)
OIL_M = new_mat("oil"); _b = nodes_of(OIL_M)[3]
_b.inputs["Base Color"].default_value = (0.30, 0.13, 0.02, 1); _b.inputs["Roughness"].default_value = 0.06
try:
    _b.inputs["Transmission Weight"].default_value = 0.0
except Exception:
    pass
RUBBER = plastic("rubber", (0.03, 0.03, 0.03), rough=0.7)
BENCH = wood("bench_wood", (0.22, 0.12, 0.055), (0.42, 0.25, 0.12))
SPARK_M = glow("spark", (0.55, 0.75, 1.0), 0.0)
GAS_PART_I = glow("air_in", (0.25, 0.55, 1.0), 14.0)
GAS_PART_E = glow("gas_out", (0.5, 0.48, 0.46), 1.5)


def gas_volume_mat():
    """缸內氣體：Principled Volume。火焰從火星塞往外擴（位置距離 < 火焰半徑），加 4D 雜訊做紊流。"""
    m = new_mat("gas")
    nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        if n.type != "OUTPUT_MATERIAL":
            N.remove(n)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    pv = N.new("ShaderNodeVolumePrincipled"); pv.name = "pv"
    geo = N.new("ShaderNodeNewGeometry")
    nz = N.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"; nz.name = "nz"
    nz.inputs["Scale"].default_value = 0.35; nz.inputs["Detail"].default_value = 4
    L.new(geo.outputs["Position"], nz.inputs["Vector"])
    dist = N.new("ShaderNodeVectorMath"); dist.operation = "DISTANCE"
    dist.inputs[1].default_value = tuple(PLUG_TIP)
    L.new(geo.outputs["Position"], dist.inputs[0])
    off = N.new("ShaderNodeMath"); off.operation = "MULTIPLY_ADD"
    off.inputs[1].default_value = 2.2; off.inputs[2].default_value = -1.1
    L.new(nz.outputs["Fac"], off.inputs[0])
    dd = N.new("ShaderNodeMath"); dd.operation = "ADD"
    L.new(dist.outputs["Value"], dd.inputs[0]); L.new(off.outputs[0], dd.inputs[1])
    fr = N.new("ShaderNodeValue"); fr.name = "flame_r"
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 1.0; mr.inputs["To Max"].default_value = 0.0
    L.new(dd.outputs[0], mr.inputs["Value"])
    lo = N.new("ShaderNodeMath"); lo.operation = "ADD"; lo.inputs[1].default_value = -0.6
    hi = N.new("ShaderNodeMath"); hi.operation = "ADD"; hi.inputs[1].default_value = 0.6
    L.new(fr.outputs[0], lo.inputs[0]); L.new(fr.outputs[0], hi.inputs[0])
    L.new(lo.outputs[0], mr.inputs["From Min"]); L.new(hi.outputs[0], mr.inputs["From Max"])
    base_c = N.new("ShaderNodeRGB"); base_c.name = "base_c"
    flame_c = N.new("ShaderNodeRGB"); flame_c.name = "flame_c"
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
    L.new(mr.outputs["Result"], mix.inputs["Factor"]); L.new(base_c.outputs[0], mix.inputs["A"]); L.new(flame_c.outputs[0], mix.inputs["B"])
    L.new(mix.outputs["Result"], pv.inputs["Emission Color"])
    bk = N.new("ShaderNodeValue"); bk.name = "base_k"
    fk = N.new("ShaderNodeValue"); fk.name = "flame_k"
    fm = N.new("ShaderNodeMath"); fm.operation = "MULTIPLY"
    L.new(mr.outputs["Result"], fm.inputs[0]); L.new(fk.outputs[0], fm.inputs[1])
    ek = N.new("ShaderNodeMath"); ek.operation = "ADD"
    L.new(bk.outputs[0], ek.inputs[0]); L.new(fm.outputs[0], ek.inputs[1])
    nzk = N.new("ShaderNodeMapRange"); nzk.inputs["To Min"].default_value = 0.55; nzk.inputs["To Max"].default_value = 1.3
    L.new(nz.outputs["Fac"], nzk.inputs["Value"])
    ek2 = N.new("ShaderNodeMath"); ek2.operation = "MULTIPLY"
    L.new(ek.outputs[0], ek2.inputs[0]); L.new(nzk.outputs["Result"], ek2.inputs[1])
    L.new(ek2.outputs[0], pv.inputs["Emission Strength"])
    dn = N.new("ShaderNodeValue"); dn.name = "dens"
    dm = N.new("ShaderNodeMath"); dm.operation = "MULTIPLY"; dm.use_clamp = True
    L.new(dn.outputs[0], dm.inputs[0]); L.new(nzk.outputs["Result"], dm.inputs[1])
    # 剖面上的氣體用「發光＋半透明」表面：剖切平面就是觀眾看的那一面，顏色清楚、不吃體積霧解析度
    em = N.new("ShaderNodeEmission"); tr = N.new("ShaderNodeBsdfTransparent"); ms = N.new("ShaderNodeMixShader")
    L.new(mix.outputs["Result"], em.inputs["Color"]); L.new(ek2.outputs[0], em.inputs["Strength"])
    L.new(dm.outputs[0], ms.inputs[0]); L.new(tr.outputs[0], ms.inputs[1]); L.new(em.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], out.inputs["Surface"])
    N.remove(pv)
    try:
        m.surface_render_method = "BLENDED"
    except Exception as ex:
        print("blend", ex)
    return m


GAS_M = gas_volume_mat()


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


def axis_rot(k):     # 讓 +Z 對齊氣門軸
    return Matrix.Rotation(TILT if k == "I" else -TILT, 3, "X")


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


def solid(name, base, ops=(), bevel=0.03, half=None, mats=(), seg=2):
    """布林 → 切半（A: x>=0 留下；B: x<=0 拿走的那半）→ 倒角。切平面上的面用第 2 個材質。"""
    ob = tmp_obj(name + "_tmp", base)
    cutters = []
    for op, fill in ops:
        co = tmp_obj(name + "_cut", fill); co.hide_render = True; cutters.append(co)
        bool_mod(ob, op, co)
    if half:
        hb = tmp_obj(name + "_half", lambda bm: box(bm, (0.0, -200, -200), (200, 200, 200)))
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
            p.material_index = 1 if (abs(p.center.x) < 1e-3 and p.normal.x * sgn > 0.99) else 0
    if bevel:
        ob = bpy.data.objects.new(name + "_tmp3", me); sc.collection.objects.link(ob)
        bv = ob.modifiers.new("bv", "BEVEL"); bv.width = bevel; bv.segments = seg; bv.limit_method = "ANGLE"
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


def hexbolt(bm, pos, axis="Z", sgn=1, r=0.42, h=0.36, washer=True):
    """六角螺栓頭＋墊圈，從 pos 往 axis*sgn 方向凸出。"""
    rot = None if sgn > 0 else Matrix.Rotation(math.pi, 3, "X" if axis != "X" else "Z")
    if washer:
        lathe(bm, [(0, 0.0), (r * 1.3, 0.0), (r * 1.3, 0.09), (0, 0.09)], 20, axis, pos, rot)
    lathe(bm, [(0, 0.08), (r, 0.08), (r, 0.08 + h), (r * 0.8, 0.12 + h), (0, 0.12 + h)], 6, axis, pos, rot)


# ---------------- 汽缸體（左右對開曲軸箱＋鑄鐵缸套＋氣冷散熱片缸筒） ----------------
BLOCK_TOP = DECK - 0.08
HEAD_BOT = DECK + 0.08
CRANK_C = -1.1


def block_base(bm):
    rbox(bm, 0, -2.75, 9.4, 7.75, 3.2, -6.6, 6.6, "X", 8)        # 曲軸箱下半（圓角）
    cylX(bm, -6.6, 6.6, 9.4, c=(0, CRANK_C), seg=72)             # 包住飛輪式曲軸的圓弧
    cylX(bm, 6.0, 7.3, 7.9, c=(0, CRANK_C), seg=72)              # 右側蓋凸台
    rbox(bm, 0, 0, 5.9, 5.9, 2.2, 3.0, BLOCK_TOP)                # 缸筒
    for k in range(14):                                          # 氣冷散熱片（圓角方形、中間最寬）
        z = 6.2 + k * 1.12
        w = 8.9 - 0.45 * (abs(k - 6.5) / 6.5) ** 1.5
        rbox(bm, 0, 0, w - 0.9, w, 2.8, z, z + 0.42, n=5)
    for s in (-1, 1):
        rbox(bm, s * 6.0, -3.6, 0.36, 6.9, 0.3, -6.9, 6.9, "X", 3)   # 曲軸箱加強肋
        rbox(bm, s * 10.4, -7.2, 1.5, 1.5, 0.7, -2.6, 2.6, "X", 5)   # 引擎吊架耳
        rbox(bm, s * 9.8, 3.8, 1.6, 1.6, 0.6, -2.2, 2.2, "X", 5)


def block_cuts(bm):
    cylX(bm, -5.2, 5.2, 7.3, c=(0, CRANK_C), seg=72)             # 曲軸室
    rbox(bm, 0, -4.7, 6.3, 4.7, 0.6, -5.2, 5.2, "X", 4)          # 油底殼（濕式油槽）
    cylZ(bm, 2.0, DECK + 1, 4.75, seg=72)                        # 缸套座
    cylX(bm, -20, 20, 1.45, seg=32)                              # 主軸承孔
    for s in (-1, 1):
        cylX(bm, -4, 4, 0.55, c=(s * 10.4, -7.2), seg=20)
        cylX(bm, -4, 4, 0.5, c=(s * 10.3, 3.8), seg=20)
        for xx in (-4.6, 4.6):
            cylZ(bm, 8.0, DECK + 1, 0.32, c=(xx, s * 6.2), seg=16)


HEAD_TOP = 35.0


def port_path(k, outer=False):
    s, ax, seat = (-1 if k == "I" else 1), AX[k], SEAT[k]
    pts = [seat - ax * 0.6, seat + ax * 0.9, seat + ax * 2.0 + Vector((0, s * 0.4, 0.15)),
           Vector((0, s * 5.2, 24.9)), Vector((0, s * 8.0, 25.0)), Vector((0, s * 10.8, 25.0))]
    return catmull(pts, 8)


def head_base(bm):
    rbox(bm, 0, 0, 6.6, 8.2, 2.0, HEAD_BOT, 29.6)
    rbox(bm, 0, 0, 6.9, 9.9, 2.6, 29.6, HEAD_TOP)                 # 凸輪座（DOHC 頭上半較寬）
    for k in range(6):
        z = DECK + 1.1 + k * 1.15
        rbox(bm, 0, 0, 7.6, 9.6, 2.8, z, z + 0.42, n=5)
    for s in (-1, 1):                                             # 進排氣口短管
        rbox(bm, 0, 25.0, 2.3, 2.3, 0.8, s * 8.0, s * 9.8, "Y", 5)


def chamber(bm):
    """屋脊型燃燒室＋缸徑上緣（剖面看得到的空間）。"""
    ys = [-BORE + 0.001 + (2 * BORE - 0.002) * i / 40 for i in range(41)]
    secs = []
    for y in ys:
        w = math.sqrt(max(1e-6, BORE ** 2 - y * y))
        z0, z1 = DECK - 1.0, roof_z(y)
        secs.append([bm.verts.new((-w, y, z0)), bm.verts.new((w, y, z0)), bm.verts.new((w, y, z1)), bm.verts.new((-w, y, z1))])
    for a, b in zip(secs, secs[1:]):
        for j in range(4):
            bm.faces.new((a[j], a[(j + 1) % 4], b[(j + 1) % 4], b[j]))
    bm.faces.new(list(reversed(secs[0]))); bm.faces.new(secs[-1])


def head_cuts(bm):
    chamber(bm)
    for k in "IE":
        tube(bm, port_path(k), 1.25)
        lathe(bm, [(0, -0.5), (0.34, -0.5), (0.34, 5.0), (0, 5.0)], 20, "Z", tuple(SEAT[k]), axis_rot(k))     # 氣門導管
        lathe(bm, [(0, 4.6), (1.5, 4.6), (1.5, 16.0), (0, 16.0)], 40, "Z", tuple(SEAT[k]), axis_rot(k))      # 彈簧／挺桿孔
        lathe(bm, [(0, -0.2), (VR[k] + 0.05, -0.2), (VR[k] + 0.05, 0.25), (0, 0.25)], 40, "Z", tuple(SEAT[k]), axis_rot(k))  # 氣門座
        cylX(bm, -5.6, 5.6, 2.75, c=(CAMC[k].y, CAMC[k].z), seg=48)       # 凸輪室
        cylX(bm, -20, 20, 1.0, c=(CAMC[k].y, CAMC[k].z), seg=24)
    cylZ(bm, DECK, 25.6, 0.72, seg=24)                          # 火星塞螺孔
    cylZ(bm, 25.4, 50, 1.3, seg=32)                             # 火星塞井
    rbox(bm, 0, 0, 5.6, 9.3, 1.2, 33.2, 40)                     # 凸輪室上方開口


COVER_TOP = 39.8


def cover_base(bm):
    rbox(bm, 0, 0, 6.9, 9.9, 2.6, HEAD_TOP, HEAD_TOP + 0.8)     # 法蘭
    rbox(bm, 0, 0, 6.2, 9.5, 2.4, HEAD_TOP + 0.8, COVER_TOP - 0.6)
    rbox(bm, 0, 0, 5.6, 8.6, 2.0, COVER_TOP - 0.6, COVER_TOP)
    for s in (-1, 1):                                            # 頂上的加強筋
        rbox(bm, 0, s * 4.2, 4.2, 0.22, 0.2, COVER_TOP - 0.1, COVER_TOP + 0.35)
    cylZ(bm, COVER_TOP - 0.2, COVER_TOP + 0.6, 1.9, seg=40)      # 線圈座


def cover_cuts(bm):
    rbox(bm, 0, 0, 5.5, 9.2, 1.8, HEAD_TOP - 1, COVER_TOP - 0.9)
    cylZ(bm, 30, 45, 1.3, seg=32)


BA = solid("block", block_base, [("DIFFERENCE", block_cuts)], bevel=0.12, half="A", mats=(ALU, CUT))
BB = solid("block_B", block_base, [("DIFFERENCE", block_cuts)], bevel=0.12, half="B", mats=(ALU, CUT))
HA = solid("head", head_base, [("DIFFERENCE", head_cuts)], bevel=0.1, half="A", mats=(ALU, CUT))
HB = solid("head_B", head_base, [("DIFFERENCE", head_cuts)], bevel=0.1, half="B", mats=(ALU, CUT))
CA = solid("cam_cover", cover_base, [("DIFFERENCE", cover_cuts)], bevel=0.25, half="A", mats=(ALU_DARK, CUT), seg=3)
CB = solid("cam_cover_B", cover_base, [("DIFFERENCE", cover_cuts)], bevel=0.25, half="B", mats=(ALU_DARK, CUT), seg=3)
# 鑄鐵缸套（剖面上一圈深灰）、缸頭墊片（銅色薄層）
LINER = solid("liner", lambda bm: cylZ(bm, 5.4, BLOCK_TOP, 4.75, seg=72), [("DIFFERENCE", lambda bm: cylZ(bm, 0, 40, BORE, seg=72))], bevel=0.0,
              half="A", mats=(IRON, IRON_CUT))
_gk = lambda bm: rbox(bm, 0, 0, 6.05, 6.05, 2.3, BLOCK_TOP, HEAD_BOT)
_gc = lambda bm: cylZ(bm, DECK - 1, DECK + 1, BORE + 0.08, seg=72)
GKA = solid("head_gasket", _gk, [("DIFFERENCE", _gc)], bevel=0.0, half="A", mats=(GASKET_M, GASKET_M))
GKB = solid("head_gasket_B", _gk, [("DIFFERENCE", _gc)], bevel=0.0, half="B", mats=(GASKET_M, GASKET_M))
# 機油（油底殼裡，琥珀色）
OIL = solid("oil", lambda bm: rbox(bm, 0, -8.65, 6.25, 0.72, 0.55, 0.0, 5.15, "X"), bevel=0.0, half="A", mats=(OIL_M, OIL_M))
plain("drain_plug", lambda bm: hexbolt(bm, (2.6, -3.0, -10.5), "Z", -1, 0.55, 0.45), (STEEL,))

# 凸輪軸承蓋（每個兩顆螺栓）
CAPS = []
for k in "IE":
    cy, cz = CAMC[k].y, CAMC[k].z
    cap = solid(f"cam_cap_{k}", lambda bm, cy=cy: rbox(bm, 3.4, cy, 0.62, 2.05, 0.3, 33.2, 36.9),
                [("DIFFERENCE", lambda bm, cy=cy, cz=cz: cylX(bm, -9, 9, 1.37, c=(cy, cz), seg=40))], bevel=0.06, mats=(ALU,))
    bl = plain(f"cap_bolts_{k}", lambda bm, cy=cy: [hexbolt(bm, (3.4, cy + s * 1.45, 36.9), "Z", 1, 0.3, 0.3, False) for s in (-1, 1)], (STEEL,))
    bl.parent = cap
    CAPS.append(cap)

# 凸輪蓋螺栓（x>0 留在剖面半邊、x<0 跟著抬走）
_cbp = [(x, y) for x in (-6.55, 6.55) for y in (-6.9, -2.3, 2.3, 6.9)]
CBOLT_A = plain("cover_bolts", lambda bm: [hexbolt(bm, (x, y, HEAD_TOP + 0.8), "Z", 1, 0.3, 0.3) for x, y in _cbp if x > 0], (STEEL,))
CBOLT_B = plain("cover_bolts_B", lambda bm: [hexbolt(bm, (x, y, HEAD_TOP + 0.8), "Z", 1, 0.3, 0.3) for x, y in _cbp if x < 0], (STEEL,))
CBOLT_A.parent = CA
# 左側發電機蓋（圓頂鋁蓋＋一圈螺栓），只在完整外觀時看得到
MAG = plain("magneto_cover", lambda bm: lathe(bm, [(0, -6.5), (7.7, -6.5), (7.7, -7.25), (7.35, -7.6), (6.2, -8.15), (3.5, -8.45), (0, -8.5)],
                                              72, "X", (0, 0, CRANK_C)), (ALU,), smooth_angle=1.2)
MAGB = plain("magneto_bolts", lambda bm: [hexbolt(bm, (-7.25, 7.05 * math.cos(a), CRANK_C + 7.05 * math.sin(a)), "X", -1, 0.33, 0.3)
                                         for a in [2 * math.pi * i / 10 + 0.3 for i in range(10)]], (STEEL,))
SIDEB = plain("side_cover_bolts", lambda bm: [hexbolt(bm, (7.3, 7.3 * math.cos(a), CRANK_C + 7.3 * math.sin(a)), "X", 1, 0.3, 0.28)
                                             for a in [2 * math.pi * i / 9 + 0.5 for i in range(9)]], (STEEL,))

# ---------------- 進氣：橡膠接管 → 節流閥體（蝶閥）→ 空氣濾芯；排氣：頭管＋法蘭 ----------------
IN_Z = 25.0


def boot_fill(bm):
    lathe(bm, [(1.62, 0), (1.75, 0), (1.75, 0.3), (1.9, 0.35), (1.9, 0.75), (1.75, 0.8), (1.7, 1.3), (1.82, 1.4), (1.82, 1.8),
               (1.7, 1.9), (1.75, 1.95), (1.62, 1.95)], 48, "Y", (0, -11.8, IN_Z))


def tb_fill(bm):
    lathe(bm, [(1.3, 0), (2.0, 0), (2.0, 0.25), (1.85, 0.35), (1.85, 1.9), (2.0, 2.0), (2.0, 2.3), (1.3, 2.3)], 48, "Y", (0, -14.1, IN_Z))
    cylX(bm, 1.6, 2.6, 0.9, c=(-12.95, IN_Z), seg=32)            # 節流閥軸座


def filt_fill(bm):
    n = 120
    pts = [((3.0 + 0.16 * math.cos(n / 2 * 2 * math.pi * i / n)) * math.cos(2 * math.pi * i / n),
            IN_Z + (3.0 + 0.16 * math.cos(n / 2 * 2 * math.pi * i / n)) * math.sin(2 * math.pi * i / n)) for i in range(n)]
    prism(bm, pts, -14.55, -17.5, "Y")


def filt_cap(bm):
    lathe(bm, [(1.3, 0), (3.3, 0), (3.35, 0.35), (1.3, 0.35)], 48, "Y", (0, -14.5, IN_Z))
    lathe(bm, [(0, 0), (3.3, 0), (3.35, 0.4), (2.6, 0.55), (0, 0.6)], 48, "Y", (0, -18.12, IN_Z))


_in_bore = lambda bm: (tube(bm, [Vector((0, -6.0, IN_Z)), Vector((0, -14.6, IN_Z))], 1.25),
                       lathe(bm, [(0, 0), (2.45, 0), (2.45, 3.1), (0, 3.1)], 40, "Y", (0, -17.6, IN_Z)))
BOOT_A = solid("intake_boot", boot_fill, [("DIFFERENCE", _in_bore)], bevel=0.0, half="A", mats=(RUBBER, RUBBER))
BOOT_B = solid("intake_boot_B", boot_fill, [("DIFFERENCE", _in_bore)], bevel=0.0, half="B", mats=(RUBBER, RUBBER))
TB_A = solid("throttle_body", tb_fill, [("DIFFERENCE", _in_bore)], bevel=0.04, half="A", mats=(ALU_DARK, CUT))
TB_B = solid("throttle_body_B", tb_fill, [("DIFFERENCE", _in_bore)], bevel=0.04, half="B", mats=(ALU_DARK, CUT))
FI_A = solid("air_filter", filt_fill, [("DIFFERENCE", _in_bore)], bevel=0.0, half="A", mats=(FILTER_M, FOAM_M))
FI_B = solid("air_filter_B", filt_fill, [("DIFFERENCE", _in_bore)], bevel=0.0, half="B", mats=(FILTER_M, FOAM_M))
FC_A = solid("filter_caps", filt_cap, [("DIFFERENCE", _in_bore)], bevel=0.03, half="A", mats=(COIL_M, CUT))
FC_B = solid("filter_caps_B", filt_cap, [("DIFFERENCE", _in_bore)], bevel=0.03, half="B", mats=(COIL_M, CUT))
PULLEY = plain("throttle_pulley", lambda bm: (lathe(bm, [(0.3, 0), (1.35, 0), (1.35, 0.12), (1.2, 0.2), (1.2, 0.42), (1.35, 0.5),
                                                        (1.35, 0.6), (0.3, 0.6)], 40, "X", (2.6, -12.95, IN_Z)),
                                                  box(bm, (2.7, -13.15, IN_Z + 1.2), (3.1, -12.75, IN_Z + 2.0))), (STEEL,))
BUTTERFLY = plain("butterfly", lambda bm: (lathe(bm, [(0, -0.04), (1.22, -0.04), (1.22, 0.04), (0, 0.04)], 40, "Y"),
                                           cylX(bm, 0.0, 2.6, 0.16, seg=12)), (BRASS,))
BUTTERFLY.location = (0, -12.95, IN_Z)
INTAKE_A = [BOOT_A, TB_A, FI_A, FC_A, PULLEY, BUTTERFLY]

EX_CTRL = [(0, 9.85, 25.0), (0, 11.0, 25.0), (0, 12.9, 24.0), (0, 14.1, 21.0), (0, 14.5, 15.0), (0, 14.5, 4.0)]
EX_PIPE = catmull(EX_CTRL, 8)


def ex_pipe(bm):
    tube(bm, EX_PIPE, 1.55)
    rbox(bm, 0, 25.0, 2.9, 2.0, 0.7, 9.85, 10.45, "Y", 5)           # 排氣法蘭


def ex_bore(bm):
    pts = [Vector((0, 6.0, 25.0))] + EX_PIPE[1:] + [Vector((0, 14.5, -2.0))]
    tube(bm, pts, 1.2)
    for s in (-1, 1):
        cylY(bm, 9.5, 11.0, 0.3, c=(s * 2.2, 25.0))


def cylY(bm, y0, y1, r, c=(0, 0), seg=16):
    return lathe(bm, [(0, y0), (r, y0), (r, y1), (0, y1)], seg, "Y", (c[0], 0, c[1]))


EPA = solid("exhaust_pipe", ex_pipe, [("DIFFERENCE", ex_bore)], bevel=0.05, half="A", mats=(EXH_M, CUT))
EPB = solid("exhaust_pipe_B", ex_pipe, [("DIFFERENCE", ex_bore)], bevel=0.05, half="B", mats=(EXH_M, CUT))
EX_NUT = plain("exhaust_nut", lambda bm: hexbolt(bm, (2.2, 10.45, 25.0), "Y", 1, 0.45, 0.4), (STEEL,))
EX_NUT.parent = EPA
EX_NUTB = plain("exhaust_nut_B", lambda bm: hexbolt(bm, (-2.2, 10.45, 25.0), "Y", 1, 0.45, 0.4), (STEEL,))
EX_NUTB.parent = EPB

B_GRP = empty("cut_away_half")
for o in (BB, HB, CB, BOOT_B, TB_B, FI_B, FC_B, EPB, GKB, MAG, MAGB, CBOLT_B):
    o.parent = B_GRP

# ---------------- 活塞（剖半）、活塞環、活塞銷 ----------------
PIV_P = empty("piston_pivot")


def piston_base(bm):
    t = PIN_TOP
    prof = [(0, t + 0.05), (3.2, t + 0.05), (4.0, t - 0.05), (4.22, t - 0.2), (4.22, t - 0.5),
            (4.05, t - 0.5), (4.05, t - 0.75), (4.22, t - 0.75), (4.22, t - 1.05), (4.05, t - 1.05), (4.05, t - 1.3),
            (4.22, t - 1.3), (4.22, t - 1.6), (4.0, t - 1.6), (4.0, t - 2.0), (4.2, t - 2.0), (4.2, -SKIRT), (0, -SKIRT)]
    lathe(bm, prof, 64)


def piston_cuts(bm):
    lathe(bm, [(0, -SKIRT - 1), (3.55, -SKIRT - 1), (3.55, 0.9), (2.6, 2.1), (0, 2.25)], 64)
    cylX(bm, -6, 6, 0.66, seg=32)
    for s in (-1, 1):
        box(bm, (s * 3.0 - 0.6, -2.8, -SKIRT - 1), (s * 3.0 + 0.6, 2.8, -0.2))   # 銷座兩側減重


def piston_boss(bm):
    for s in (-1, 1):
        cylX(bm, s * 1.15, s * 3.7, 1.15, seg=32)


PISTON = solid("piston", piston_base, [("DIFFERENCE", piston_cuts), ("UNION", piston_boss), ("DIFFERENCE", lambda bm: cylX(bm, -6, 6, 0.66, seg=32))],
               bevel=0.04, half="A", mats=(PISTON_M, CUT_P))
PISTON.parent = PIV_P
for i, (z0, z1) in enumerate(((PIN_TOP - 0.74, PIN_TOP - 0.51), (PIN_TOP - 1.29, PIN_TOP - 1.06), (PIN_TOP - 1.95, PIN_TOP - 1.85),
                              (PIN_TOP - 1.75, PIN_TOP - 1.65))):
    rg = solid(f"ring{i}", lambda bm, z0=z0, z1=z1: cylZ(bm, z0, z1, 4.27, seg=64), [("DIFFERENCE", lambda bm: cylZ(bm, -9, 9, 4.0, seg=64))], bevel=0.0,
               half="A", mats=(RING_M, RING_M))
    rg.parent = PIV_P
plain("wrist_pin", lambda bm: lathe(bm, [(0.35, -3.6), (0.64, -3.6), (0.64, 3.6), (0.35, 3.6)], 32, "X"), (STEEL,), parent=PIV_P)

# ---------------- 連桿（工字樑）、曲軸（配重） ----------------
PIV_R = empty("rod_pivot")


def rod_fill(bm):
    lathe(bm, [(1.32, -1.0), (2.15, -1.0), (2.15, 1.0), (1.32, 1.0)], 48, "X")
    lathe(bm, [(0.66, -0.95), (1.2, -0.95), (1.2, 0.95), (0.66, 0.95)], 36, "X", (0, 0, L_ROD))
    sh = [(-0.62, -0.95, 1.8), (0.62, 0.95, L_ROD - 1.0)]
    for k in range(10):                                       # 漸縮的工字樑（上窄下寬）
        z0 = 1.9 + k * (L_ROD - 2.9) / 10; z1 = z0 + (L_ROD - 2.9) / 10 + 0.01
        w = 0.95 - 0.33 * (k / 9)
        box(bm, (-0.55, -w, z0), (0.55, w, z1))
        box(bm, (-0.2 - 0.003 * k, -w - 0.22, z0), (0.2 + 0.003 * k, w + 0.22, z1))
    for s in (-1, 1):                                         # 連桿蓋螺栓
        lathe(bm, [(0, -2.3), (0.3, -2.3), (0.3, 1.2), (0.42, 1.2), (0.42, 1.6), (0, 1.6)], 16, "Z", (0, s * 1.75, 0))


ROD = plain("con_rod", rod_fill, (FORGED,), parent=PIV_R)
PIV_C = empty("crank_pivot")


def web_outline(n=96):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n                 # 從 +z（曲柄銷方向）量
        dy, dz = math.sin(a), math.cos(a)
        best = 2.5
        # 曲柄銷外圈：圓心 (0, R_CR) 半徑 2.15
        b = R_CR * dz; c = R_CR ** 2 - 2.15 ** 2
        disc = b * b - c
        if disc > 0:
            best = max(best, b + math.sqrt(disc))
        da = abs((math.degrees(a) - 180 + 180) % 360 - 180)
        if da < 68:
            rr = 6.0 - 0.9 * max(0, (da - 50) / 18) ** 2
            best = max(best, rr)
        pts.append((-dy * best, dz * best))
    return pts


def web_fill(bm, x0, x1):
    o = web_outline()
    v0 = [bm.verts.new((x0, y, z)) for y, z in o]
    v1 = [bm.verts.new((x1, y, z)) for y, z in o]
    bm.faces.new(list(reversed(v0))); bm.faces.new(v1)
    n = len(o)
    for i in range(n):
        bm.faces.new((v0[i], v0[(i + 1) % n], v1[(i + 1) % n], v1[i]))


def crank_fill(bm):
    cylX(bm, -6.4, 9.6, 1.38, seg=40)
    lathe(bm, [(0, -1.1), (1.3, -1.1), (1.3, 1.1), (0, 1.1)], 40, "X", (0, 0, R_CR))
    for s_ in (-1, 1):                     # 單缸車的整圓飛輪（兩片），外緣倒角
        x0, x1 = (1.08, 2.15) if s_ > 0 else (-2.15, -1.08)
        lathe(bm, [(0, x0), (5.75, x0), (5.95, x0 + 0.2), (5.95, x1 - 0.2), (5.75, x1), (0, x1)], 96, "X")
        lathe(bm, [(0, 0), (1.9, 0), (1.9, 0.5), (0, 0.5)], 40, "X", (s_ * 2.1 if s_ > 0 else -2.6, 0, 0))   # 軸肩


def crank_holes(bm):                       # 曲柄銷這側鑽平衡孔（等於另一側是配重）
    for a in (-42, 42, -75, 75):
        r_ = 4.55 if abs(a) < 60 else 4.1
        cylX(bm, -3, 3, 0.62 if abs(a) < 60 else 0.5, c=(-math.sin(math.radians(a)) * r_, math.cos(math.radians(a)) * r_), seg=24)


CRANK = solid("crankshaft", crank_fill, [("DIFFERENCE", crank_holes)], bevel=0.06, mats=(FORGED,))
CRANK.parent = PIV_C

# ---------------- 氣門、彈簧、挺桿、凸輪 ----------------
VALVES, SPRINGS, BUCKETS, RETAINERS, CAMS, SPRINGS_IN, VPIV = {}, {}, {}, {}, {}, {}, {}
SP0, SP1 = 4.62, 9.1


def valve_fill(bm, k):
    r = VR[k]
    lathe(bm, [(0, -0.12), (r - 0.1, -0.12), (r, -0.05), (r, 0.08), (r - 0.35, 0.3), (0.6, 0.75), (0.3, 1.6),
               (0.28, 10.0), (0.2, 10.1), (0, 10.1)], 40)
    for z in (9.55, 9.75):            # 氣門鎖片溝
        lathe(bm, [(0.24, z), (0.33, z), (0.33, z + 0.1), (0.24, z + 0.1)], 16)


def spring_fill(bm, R=1.12, r=0.13, turns=6.5, hand=1):
    per, rs = 24, 8
    n = int(turns * per)
    L0 = SP1 - SP0
    rings = []
    for k in range(n + 1):
        t = k / n
        a = 2 * math.pi * turns * t
        a *= hand
        cen = Vector((R * math.cos(a), R * math.sin(a), L0 * t))
        tang = Vector((-math.sin(a) * hand, math.cos(a) * hand, L0 / (2 * math.pi * turns * R))).normalized()
        nrm = Vector((math.cos(a), math.sin(a), 0)); bn = tang.cross(nrm).normalized()
        rings.append([bm.verts.new(cen + nrm * r * math.cos(2 * math.pi * j / rs) + bn * r * math.sin(2 * math.pi * j / rs))
                      for j in range(rs)])
    for a_, b_ in zip(rings, rings[1:]):
        for j in range(rs):
            bm.faces.new((a_[j], b_[j], b_[(j + 1) % rs], a_[(j + 1) % rs]))
    bm.faces.new(rings[0]); bm.faces.new(list(reversed(rings[-1])))


def lift_profile(u):
    if abs(u) >= 1:
        return 0.0
    return 0.5 * (1 + math.cos(math.pi * u))


def cam_fill(bm):
    n = 128
    prof = []
    for i in range(n):
        b = 360.0 * i / n
        bb = (b + 180) % 360 - 180
        rr = BASE_R + LIFT * lift_profile(2 * bb / HALF_DUR)
        prof.append((rr * math.cos(math.radians(b)), rr * math.sin(math.radians(b))))
    for x0, x1 in ((-0.9, 0.9),):
        v0 = [bm.verts.new((x0, y, z)) for y, z in prof]
        v1 = [bm.verts.new((x1, y, z)) for y, z in prof]
        bm.faces.new(list(reversed(v0))); bm.faces.new(v1)
        for i in range(n):
            bm.faces.new((v0[i], v0[(i + 1) % n], v1[(i + 1) % n], v1[i]))
    cylX(bm, -5.5, 9.6, 0.95, seg=32)
    for x in (-3.4, 3.4):
        cylX(bm, x - 0.7, x + 0.7, 1.35, seg=40)       # 軸頸


A0 = {}
for k in "IE":
    d = math.atan2(-AX[k].z, -AX[k].y)
    A0[k] = d - math.radians(TH_C[k]) / 2
    piv = empty(f"valve_pivot_{k}", tuple(SEAT[k]))
    piv.rotation_euler = (TILT if k == "I" else -TILT, 0, 0)
    VALVES[k] = plain(f"valve_{k}", lambda bm, k=k: valve_fill(bm, k), (VALVE_M,), parent=piv)
    SPRINGS[k] = plain(f"spring_{k}", spring_fill, (SPRING_M,), parent=piv, smooth_angle=3.0)
    SPRINGS[k].location = (0, 0, SP0)
    SPRINGS_IN[k] = plain(f"spring_in_{k}", lambda bm: spring_fill(bm, 0.74, 0.085, 8.5, -1), (SPRING_M,), parent=piv, smooth_angle=3.0)
    SPRINGS_IN[k].location = (0, 0, SP0)
    VPIV[k] = piv
    plain(f"spring_seat_{k}", lambda bm: lathe(bm, [(0.4, SP0 - 0.14), (1.4, SP0 - 0.14), (1.4, SP0 - 0.02), (0.4, SP0 - 0.02)], 32),
          (STEEL,), parent=piv)
    RETAINERS[k] = plain(f"retainer_{k}", lambda bm: lathe(bm, [(0.3, -0.25), (1.3, -0.05), (1.3, 0.1), (0.75, 0.2), (0.3, 0.2)], 32),
                         (STEEL,), parent=piv)
    BUCKETS[k] = plain(f"bucket_{k}", lambda bm: lathe(bm, [(1.18, 9.7), (1.4, 9.7), (1.42, 11.15), (1.3, 11.2), (0, 11.2), (0, 10.0),
                                                            (1.18, 10.0)], 40), (BUCKET_M,), parent=piv)
    cp = empty(f"cam_pivot_{k}", tuple(CAMC[k]))
    CAMS[k] = cp
    plain(f"camshaft_{k}", cam_fill, (CAM_M,), parent=cp)

# ---------------- 火星塞 ----------------


def plug_fill(bm):
    z = PLUG_TIP.z
    lathe(bm, [(0, z - 0.05), (0.09, z - 0.05), (0.09, z + 0.55), (0.3, z + 0.55), (0.3, z + 0.75), (0, z + 0.75)], 16)  # 中心電極＋絕緣尖
    lathe(bm, [(0.45, z + 0.7), (0.7, z + 0.7), (0.7, 25.3), (0.45, 25.3)], 32)                                    # 螺紋段
    for k in range(7):
        zz = z + 0.85 + k * 0.24
        lathe(bm, [(0.68, zz), (0.76, zz + 0.06), (0.68, zz + 0.12)], 32)
    lathe(bm, [(0, 25.3), (1.0, 25.3), (1.05, 25.4), (1.05, 26.3), (0.95, 26.45), (0, 26.45)], 6)                   # 六角
    prof = [(0, 26.4), (0.62, 26.4)]
    for k in range(5):
        zz = 27.0 + k * 0.7
        prof += [(0.62, zz), (0.5, zz + 0.25), (0.62, zz + 0.45)]
    prof += [(0.5, 31.0), (0.3, 31.6), (0.3, 32.6), (0, 32.6)]
    lathe(bm, prof, 32)
    box(bm, (-0.12, -0.08, z - 0.42), (0.12, 0.08, z + 0.72))   # 側電極（L 形）
    box(bm, (-0.12, -0.08, z - 0.42), (0.12, 0.62, z - 0.25))


PLUG = plain("spark_plug_metal", plug_fill, (NICKEL,))
PLUG_C = plain("spark_plug_ceramic", lambda bm: lathe(bm, [(0, 26.45), (0.6, 26.45)] + [p for k in range(5) for p in
                                                  ((0.6, 27.0 + k * 0.7), (0.5, 27.25 + k * 0.7), (0.6, 27.45 + k * 0.7))] +
                                              [(0.5, 31.0), (0, 31.0)], 32), (CERAMIC,))
SPARK = plain("spark", lambda bm: bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.28), (SPARK_M,))
SPARK.location = PLUG_TIP + Vector((0, 0, -0.33))
COIL = plain("pencil_coil", lambda bm: (lathe(bm, [(0, 32.3), (0.65, 32.3), (0.9, 33.3), (0.95, 40.3), (1.6, 40.45), (1.6, 42.4),
                                                  (1.45, 42.6), (0, 42.6)], 40),
                                           box(bm, (-0.7, -1.2, 41.6), (0.7, -3.0, 42.9))), (COIL_M,))
COIL_TAB = plain("coil_connector", lambda bm: box(bm, (-0.55, -3.0, 41.75), (0.55, -3.9, 42.75)), (COIL_RED,), parent=COIL)
COIL_BOLT = plain("coil_bolt", lambda bm: hexbolt(bm, (0, 2.0, 41.1), "Z", 1, 0.3, 0.3), (STEEL,), parent=COIL)
COIL_EAR = plain("coil_ear", lambda bm: rbox(bm, 0, 1.75, 0.6, 0.75, 0.5, 40.5, 41.1), (COIL_M,), parent=COIL)

# ---------------- 正時鏈條與鏈輪（引擎背面 x = 8.6） ----------------
CIRC = [(Vector((0, 0)), SPR_R["C"]), (Vector((CAMC["E"].y, CAMC["E"].z)), SPR_R["E"]), (Vector((CAMC["I"].y, CAMC["I"].z)), SPR_R["I"])]
SEGS = []   # (type, data, length)
_tp = []
for i in range(3):
    (A, ra), (B, rb) = CIRC[i], CIRC[(i + 1) % 3]
    v = B - A; dn = v.length; vh = v / dn
    c = (ra - rb) / dn
    nrm = vh * c + Vector((vh.y, -vh.x)) * math.sqrt(1 - c * c)
    _tp.append((A + nrm * ra, B + nrm * rb, nrm))
for i in range(3):
    ta, tb, nrm = _tp[i]
    SEGS.append(("L", (ta, tb), (tb - ta).length))
    cen, r = CIRC[(i + 1) % 3]
    n_in = nrm; n_out = _tp[(i + 1) % 3][2]
    a0 = math.atan2(n_in.y, n_in.x); a1 = math.atan2(n_out.y, n_out.x)
    while a1 < a0:
        a1 += 2 * math.pi
    SEGS.append(("A", (cen, r, a0, a1), r * (a1 - a0)))
LOOP = sum(s[2] for s in SEGS)
PITCH0 = 2 * math.pi * SPR_R["C"] / 12
N_LINK = int(round(LOOP / PITCH0))
PITCH = LOOP / N_LINK


def chain_at(s):
    s %= LOOP
    for t, d, ln in SEGS:
        if s <= ln:
            if t == "L":
                p = d[0].lerp(d[1], s / ln); tg = (d[1] - d[0]).normalized()
            else:
                cen, r, a0, a1 = d
                a = a0 + s / r
                p = cen + Vector((math.cos(a), math.sin(a))) * r; tg = Vector((-math.sin(a), math.cos(a)))
            return p, math.atan2(tg.y, tg.x)
        s -= ln
    return chain_at(0)


def link_fill(bm):
    for s in (-1, 1):
        box(bm, (s * 0.33 - 0.07, -0.62, -0.24), (s * 0.33 + 0.07, 0.62, 0.24))
    cylX(bm, -0.27, 0.27, 0.17, c=(-0.47, 0), seg=12)
    cylX(bm, -0.27, 0.27, 0.17, c=(0.47, 0), seg=12)


_lm = bpy.data.meshes.new("link"); _bm = bmesh.new(); link_fill(_bm); _bm.to_mesh(_lm); _bm.free()
_lm.materials.append(CHAIN_M)
for p in _lm.polygons:
    p.use_smooth = True
LINKS = []
for i in range(N_LINK):
    o = bpy.data.objects.new(f"link{i:03d}", _lm); C_MAIN.objects.link(o); LINKS.append(o)
stat("objects", N_LINK); stat("faces", len(_lm.polygons) * N_LINK)


def sprocket_fill(bm, r, teeth):
    n = teeth * 4
    prof = []
    for i in range(n):
        a = 2 * math.pi * i / n
        ph = i % 4
        rr = r + (0.36 if ph in (1, 2) else -0.22)
        prof.append((rr * math.cos(a + (0.06 if ph == 1 else -0.06 if ph == 2 else 0)), rr * math.sin(a)))
    for x0, x1 in ((-0.3, 0.3),):
        v0 = [bm.verts.new((x0, y, z)) for y, z in prof]
        v1 = [bm.verts.new((x1, y, z)) for y, z in prof]
        bm.faces.new(list(reversed(v0))); bm.faces.new(v1)
        for i in range(n):
            bm.faces.new((v0[i], v0[(i + 1) % n], v1[(i + 1) % n], v1[i]))
    cylX(bm, -0.7, 0.7, min(1.4, r * 0.5), seg=24)


SPROCKETS = {}
SPROCKETS["C"] = plain("sprocket_crank", lambda bm: sprocket_fill(bm, SPR_R["C"], 12), (SPROCKET_M,), parent=PIV_C, smooth_angle=0.3)
SPROCKETS["C"].location = (CHAIN_X, 0, 0)
for k in "IE":
    s_ = solid(f"sprocket_{k}", lambda bm: sprocket_fill(bm, SPR_R[k], 24),
               [("DIFFERENCE", lambda bm: [cylX(bm, -2, 2, 0.75, c=(math.cos(a) * 2.2, math.sin(a) * 2.2), seg=20)
                                           for a in (0, 2.094, 4.189)])], bevel=0.0, mats=(SPROCKET_M,))
    s_.parent = CAMS[k]; s_.location = (CHAIN_X, 0, 0)
plain("tensioner", lambda bm: (box(bm, (CHAIN_X - 0.35, -3.6, 9.0), (CHAIN_X + 0.35, -2.85, 26.0))), (plastic("guide", (0.12, 0.10, 0.08), 0.5),))
plain("tensioner_body", lambda bm: (lathe(bm, [(0, 0), (0.55, 0), (0.55, 2.6), (0, 2.6)], 24, "Y", (CHAIN_X, -6.5, 17.0)),
                                     hexbolt(bm, (CHAIN_X, -6.6, 17.0), "Y", -1, 0.62, 0.5, True),
                                     lathe(bm, [(0, 0), (0.28, 0), (0.28, 0.4), (0, 0.4)], 16, "Y", (CHAIN_X, -3.95, 17.0))), (STEEL,))
plain("chain_guide", lambda bm: (box(bm, (CHAIN_X - 0.35, 3.0, 9.0), (CHAIN_X + 0.35, 3.75, 26.0))), (plastic("guide2", (0.12, 0.10, 0.08), 0.5),))

# ---------------- 氣體（缸內體積、燃燒室頂、進排氣粒子） ----------------
C_FX = bpy.data.collections.new("fx"); sc.collection.children.link(C_FX)


def gas_col(bm):
    n = 40
    vs0, vs1 = [], []
    for i in range(n + 1):
        a = -math.pi / 2 + math.pi * i / n
        x, y = (BORE - 0.06) * math.cos(a), (BORE - 0.06) * math.sin(a)
        x = max(0.04, x)
        vs0.append(bm.verts.new((x, y, 0.0))); vs1.append(bm.verts.new((x, y, 1.0)))
    bm.faces.new(list(reversed(vs0))); bm.faces.new(vs1)
    for i in range(n):
        bm.faces.new((vs0[i], vs0[i + 1], vs1[i + 1], vs1[i]))
    bm.faces.new((vs0[n], vs0[0], vs1[0], vs1[n]))


def gas_dome(bm):
    ys = [-(BORE - 0.07) + 2 * (BORE - 0.07) * i / 40 for i in range(41)]
    secs = []
    for y in ys:
        w = max(0.06, math.sqrt(max(0, (BORE - 0.06) ** 2 - y * y)))
        z1 = roof_z(y) - 0.05
        secs.append([bm.verts.new((0.04, y, DECK - 0.02)), bm.verts.new((w, y, DECK - 0.02)), bm.verts.new((w, y, z1)), bm.verts.new((0.04, y, z1))])
    for a, b in zip(secs, secs[1:]):
        for j in range(4):
            bm.faces.new((a[j], a[(j + 1) % 4], b[(j + 1) % 4], b[j]))
    bm.faces.new(list(reversed(secs[0]))); bm.faces.new(secs[-1])


GAS = plain("gas_column", gas_col, (GAS_M,), coll=C_FX)
GAS_TOP = plain("gas_dome", gas_dome, (GAS_M,), coll=C_FX)

_pm = bpy.data.meshes.new("puff"); _bm = bmesh.new(); bmesh.ops.create_icosphere(_bm, subdivisions=1, radius=0.28); _bm.to_mesh(_pm); _bm.free()
for p in _pm.polygons:
    p.use_smooth = True
FLOW = {}
N_FLOW = 30
for k in "IE":
    s = -1 if k == "I" else 1
    if k == "I":
        ctrl = [Vector((0, -17.0, 25.0)), Vector((0, -13.0, 25.0)), Vector((0, -8.0, 25.0))] + list(reversed(port_path("I")))[3:] + \
               [SEAT["I"] - AX["I"] * 1.4 + Vector((0, 0.6, 0)), SEAT["I"] - AX["I"] * 3.0 + Vector((0, 1.6, 0))]
    else:
        ctrl = [SEAT["E"] - AX["E"] * 3.0 + Vector((0, -1.6, 0)), SEAT["E"] - AX["E"] * 1.4 + Vector((0, -0.6, 0))] + \
               list(port_path("E"))[3:-8] + EX_PIPE[2:] + [Vector((0, 14.5, -4.0))]
    path = catmull([tuple(p) for p in ctrl[::2]] + [tuple(ctrl[-1])], 6)
    cum = [0.0]
    for a, b in zip(path, path[1:]):
        cum.append(cum[-1] + (b - a).length)
    mat = GAS_PART_I if k == "I" else GAS_PART_E
    me = _pm.copy(); me.materials.append(mat)
    objs = []
    for i in range(N_FLOW):
        o = bpy.data.objects.new(f"flow_{k}{i}", me); C_FX.objects.link(o)
        jit = Vector((rng.uniform(0.15, 0.85), rng.uniform(-0.75, 0.75), rng.uniform(-0.75, 0.75)))
        objs.append((o, jit, rng.uniform(0.6, 1.3)))
    FLOW[k] = (path, cum, objs)


def path_at(path, cum, u):
    s = u * cum[-1]
    for i in range(len(cum) - 1):
        if cum[i] <= s <= cum[i + 1]:
            t = (s - cum[i]) / max(1e-6, cum[i + 1] - cum[i])
            return path[i].lerp(path[i + 1], t)
    return path[-1]


# ---------------- 真實情境：車庫工作台、洞洞板牆、工具 ----------------
C_ENV = bpy.data.collections.new("garage"); sc.collection.children.link(C_ENV)
BENCH_Z = -10.52
plain("bench_top", lambda bm: box(bm, (-80, -160, BENCH_Z - 4.5), (85, 160, BENCH_Z)), (BENCH,), coll=C_ENV)
plain("bench_edge", lambda bm: box(bm, (-81, -160, BENCH_Z - 9), (-79.5, 160, BENCH_Z - 0.3)), (metal("bench_steel", (0.25, 0.27, 0.3), (0.3, 0.5), 30),), coll=C_ENV)


def pegboard_mat():
    m = new_mat("pegboard")
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord")
    vor = N.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 0.4
    try:
        vor.inputs["Randomness"].default_value = 0.0
    except Exception:
        pass
    L.new(tc.outputs["Object"], vor.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.01, 0.008, 0.006, 1)
    e[1].position, e[1].color = 0.17, (0.30, 0.20, 0.12, 1)
    L.new(vor.outputs["Distance"], cr.inputs["Fac"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.05
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 0.5
    L.new(cr.outputs["Color"], mx.inputs["A"]); L.new(nz.outputs["Color"], mx.inputs["B"])
    L.new(mx.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.75
    return m


plain("wall", lambda bm: box(bm, (86, -300, -120), (90, 300, 260)), (plastic("wall_paint", (0.16, 0.17, 0.18), 0.85),), coll=C_ENV)
plain("pegboard", lambda bm: box(bm, (84.5, -110, 5), (86.0, 110, 120)), (pegboard_mat(),), coll=C_ENV)
TOOL_M = [metal("tool_chrome", (0.7, 0.7, 0.72), (0.1, 0.25), 40), plastic("tool_red", (0.45, 0.03, 0.02), 0.35, 0.3),
          plastic("tool_yellow", (0.6, 0.38, 0.02), 0.4), plastic("tool_blue", (0.03, 0.12, 0.45), 0.35)]
for i in range(26):          # 掛在洞洞板上的工具（景深化開）
    y = -100 + i * 8.0 + rng.uniform(-2, 2)
    z = rng.choice([30, 55, 82]) + rng.uniform(-4, 4)
    kind = rng.random()
    m = rng.choice(TOOL_M)
    if kind < 0.5:
        plain(f"tool{i}", lambda bm, y=y, z=z: (box(bm, (82.5, y - 0.6, z - 14), (84.4, y + 0.6, z)),
                                              cylX(bm, 82.3, 84.4, 1.6, c=(y, z + 1.0))), (m,), coll=C_ENV)
    else:
        plain(f"tool{i}", lambda bm, y=y, z=z: (box(bm, (82.0, y - 1.3, z - 9), (84.4, y + 1.3, z)),
                                              cylX(bm, 83.0, 84.2, 0.35, c=(y, z - 18), seg=12),
                                              box(bm, (83.0, y - 0.3, z - 18), (84.2, y + 0.3, z - 9))), (m,), coll=C_ENV)
plain("shelf", lambda bm: box(bm, (70, -140, 100), (85, 140, 102)), (BENCH,), coll=C_ENV)
for i in range(14):          # 架上的罐子、盒子
    y = -130 + i * 19 + rng.uniform(-4, 4)
    h = rng.uniform(8, 20)
    if rng.random() < 0.5:
        plain(f"can{i}", lambda bm, y=y, h=h: cylZ(bm, 102.02, 102 + h, rng.uniform(3, 5), c=(77, y)), (rng.choice(TOOL_M),), coll=C_ENV)
    else:
        plain(f"box{i}", lambda bm, y=y, h=h: box(bm, (72, y - 5, 102.02), (83, y + 5, 102 + h)),
              (plastic(f"carton{i}", (0.35, 0.25, 0.14), 0.8),), coll=C_ENV)
# 工作台上的套筒、扳手（比例尺）
for i, (x, y, r, h) in enumerate(((-22, 20, 1.3, 4.0), (-17, 24, 1.1, 3.6), (-25, 26, 0.95, 3.2), (-14, 19, 1.5, 4.6))):
    plain(f"socket{i}", lambda bm, x=x, y=y, r=r, h=h: lathe(bm, [(r * 0.6, BENCH_Z + 0.02), (r, BENCH_Z + 0.02), (r, BENCH_Z + h),
                                                              (r * 0.6, BENCH_Z + h), (r * 0.6, BENCH_Z + h - 0.5), (0, BENCH_Z + h - 0.5),
                                                              (0, BENCH_Z + 0.3), (r * 0.6, BENCH_Z + 0.3)], 24, "Z", (x, y, 0)),
          (TOOL_M[0],), coll=C_ENV)
WR = plain("wrench", lambda bm: (box(bm, (-1.0, -9.0, 0), (1.0, 9.0, 0.6)),
                                 lathe(bm, [(1.0, 0), (1.8, 0), (1.8, 0.7), (1.0, 0.7)], 24, "Z", (0, 9.8, 0)),
                                 box(bm, (-1.7, -12.0, 0), (1.7, -9.2, 0.7))), (TOOL_M[0],), coll=C_ENV)
WR.location = (-28, -22, BENCH_Z + 0.03); WR.rotation_euler = (0, 0, math.radians(35))

# 引擎底下的橡膠腳墊
for s in (-1, 1):
    for xx in (-4.8, 4.8):
        plain(f"foot{s}{xx}", lambda bm, s=s, xx=xx: cylZ(bm, BENCH_Z + 0.005, -10.5 + 0.004, 1.0, c=(xx, s * 7.5), seg=20), (RUBBER,))

# ---------------- 灰模模式 ----------------
if CLAY:
    clay = new_mat("clay"); cb = nodes_of(clay)[3]
    cb.inputs["Base Color"].default_value = (0.48, 0.48, 0.47, 1); cb.inputs["Roughness"].default_value = 0.7
    for coll_ in (C_MAIN, C_ENV):
        for o in coll_.objects:
            if o.type == "MESH":
                for i in range(len(o.material_slots)):
                    o.material_slots[i].material = clay
    _lm.materials[0] = clay
    C_FX.hide_render = True

# ---------------- 世界與燈：車庫窗光＋柔光 ----------------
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
e[0].position, e[0].color = 0.3, (0.02, 0.02, 0.022, 1)
e[1].position, e[1].color = 0.9, (0.42, 0.43, 0.46, 1)
wn.links.new(sep.outputs["Z"], mrw.inputs["Value"]); wn.links.new(mrw.outputs["Result"], crw.inputs["Fac"]); wn.links.new(crw.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world_k", 0.35)
if P.get("haze", 0.0005) > 0:
    vs_ = wn.nodes.new("ShaderNodeVolumeScatter"); vs_.inputs["Density"].default_value = P.get("haze", 0.0015)
    vs_.inputs["Anisotropy"].default_value = 0.4
    wn.links.new(vs_.outputs[0], wout.inputs["Volume"])


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    stat("lights")
    return ob


sun = bpy.data.lights.new("window_sun", "SUN"); sun.energy = P.get("sun", 3.2); sun.angle = math.radians(4); sun.color = (1.0, 0.9, 0.78)
so = bpy.data.objects.new("window_sun", sun); sc.collection.objects.link(so)
so.rotation_euler = (Vector((0, 0, 10)) - Vector((-60, -70, 75))).to_track_quat("-Z", "Y").to_euler()
area("softbox", (-90, 30, 60), (0, 0, 14), 60, P.get("soft_w", 8e4), (0.92, 0.96, 1.0))
area("rim", (40, -70, 50), (0, 0, 18), 30, P.get("rim_w", 6e4), (0.75, 0.85, 1.0))
area("key_front", (-75, -95, 55), (0, 0, 12), 45, P.get("key_w", 5e4), (1.0, 0.95, 0.88))
area("cut_card", (-70, -5, 15), (0, 0, 15), 40, P.get("card_w", 1.2e4), (1.0, 0.96, 0.9))
area("back_kick", (60, 40, 40), (6, 0, 18), 25, P.get("kick_w", 5e4), (1.0, 0.85, 0.7))
fl = bpy.data.lights.new("flame_light", "POINT"); fl.energy = 0.0; fl.color = (1.0, 0.5, 0.15); fl.shadow_soft_size = 1.5; fl.use_shadow = False
FLAME_L = bpy.data.objects.new("flame_light", fl); sc.collection.objects.link(FLAME_L); FLAME_L.location = (1.5, 0, DECK + 0.5)
sl = bpy.data.lights.new("spark_light", "POINT"); sl.energy = 0.0; sl.color = (0.6, 0.75, 1.0); sl.shadow_soft_size = 0.2; sl.use_shadow = False
SPARK_L = bpy.data.objects.new("spark_light", sl); sc.collection.objects.link(SPARK_L); SPARK_L.location = PLUG_TIP + Vector((1.2, 0, -0.4))

# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 50)
cam.data.clip_start = 0.5; cam.data.clip_end = 2000
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.aperture_fstop = P.get("fstop", 0.5)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam

EXT = ((-58, -78, 0), (0, 0, 13), 50)
SHOTS = [
    (1, *EXT),                                         # 工作台低角度：引擎在怠速
    (30, (-72, -66, 10), (0, 0, 15), 50),              # 推近、近側半邊開始抬走
    (66, (-104, -12, 14), (0, 0, 12), 50),             # 剖面全景，轉速降下來
    (100, (-70, -6, 22), (0, 0, 19), 50),              # 進氣：進氣門開、藍色混合氣進來
    (160, (-62, -4, 24), (0, 0, 21), 52),              # 壓縮：活塞往上、氣體變亮
    (200, (-52, -4, 27), (0, 0, 23), 54),              # 點火特寫
    (240, (-84, -10, 16), (0, 0, 14), 50),             # 做功：火焰把活塞推下去，看到曲軸轉
    (292, (-70, -6, 22), (0, 0, 19), 50),              # 排氣：排氣門開、灰色廢氣出去
    (336, (-98, -10, 14), (0, 0, 12), 50),             # 拉開，開始加速
    (384, (-70, -26, 2), (0, 0, 14), 50),              # 低角度英雄鏡頭：全速、火光連閃
    (430, (-64, -56, 2), (0, 0, 13.5), 50),            # 近側半邊合回去
    (NF, *EXT),                                        # ＝第 1 格
]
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


T_STROKE = 80                     # 進氣行程開始的格（之後每 60 格一個行程：80 進氣、140 壓縮、200 做功、260 排氣）
IDLE = 200.0                      # 怠速 800 rpm = 200 度／格 @24fps


def omega(f):                     # 曲軸度／格：怠速 → 每格 3° 看四個行程 → 加速回怠速（頭尾一樣才接得上）
    if f < 72:
        return 3.0 + (IDLE - 3.0) * (1 - ramp(f, 8, 70))
    if f < 322:
        return 3.0
    return 3.0 + (IDLE - 3.0) * ramp(f, 322, 384)


TH = [0.0] * (NF + 2)
for f in range(1, NF + 2):
    TH[f] = TH[f - 1] + omega(f - 0.5) if f > 1 else 0.0
_off = TH[T_STROKE]
TH = [t - _off for t in TH]


def theta(fl):
    f0 = int(math.floor(fl)); fr = fl - f0
    f0 = max(1, min(NF, f0)); f1 = min(NF + 1, f0 + 1)
    return TH[f0] + (TH[f1] - TH[f0]) * fr


def wrap(d):
    d = (d + 360) % 720 - 360
    return d


def vlift(k, th):
    return LIFT * lift_profile(wrap(th - TH_C[k]) / HALF_DUR)


def piston_pin(th):
    t = math.radians(th)
    return R_CR * math.cos(t) + math.sqrt(L_ROD ** 2 - (R_CR * math.sin(t)) ** 2)


PIN_BDC, PIN_TDC = piston_pin(180), piston_pin(0)
# 進排氣流動相位（逐格累加，速度跟氣門升程與轉速成正比；高速時封頂避免亂跳）
PH = {"I": [0.0] * (NF + 2), "E": [0.0] * (NF + 2)}
for f in range(2, NF + 2):
    th = TH[f]
    w = min(6.0, omega(f))
    for k in "IE":
        PH[k][f] = PH[k][f - 1] + 0.0042 * w * (vlift(k, th) / LIFT)


def keyframes(f, pairs):
    if f <= pairs[0][0]:
        return pairs[0][1]
    for (f0, v0), (f1, v1) in zip(pairs, pairs[1:]):
        if f0 <= f <= f1:
            return v0 + (v1 - v0) * ss((f - f0) / max(1e-6, f1 - f0))
    return pairs[-1][1]


GN = GAS_M.node_tree.nodes


def setv(name, v):
    GN[name].outputs[0].default_value = v


def gas_state(th, f):
    """依曲軸角回傳 (底色, 底亮度, 密度, 火焰半徑, 火焰亮度)。"""
    c = th % 720
    h = DECK - (piston_pin(th) + PIN_TOP) + ROOF_H * 0.5           # 燃燒室高度（約）
    comp = (DECK - (PIN_BDC + PIN_TOP) + ROOF_H * 0.5) / max(0.3, h)  # 壓縮比例
    blue = (0.12, 0.42, 1.0)
    fast = omega(f) > 20
    if omega(f) > 60:                    # 高轉速：眼睛看到的是每秒 7 次爆炸疊在一起 → 持續的橘色火光（想像加強）
        pw = 1.0 if SPARK_TH - 10 <= c < 560 else 0.55
        return (0.75, 0.2, 0.04), 1.4 + 1.6 * pw, 0.85, 7.5, 7.0 * pw
    if c < 180 or c >= 715:              # 進氣
        return blue, 1.6, 0.45, 0.0, 0.0
    if c < SPARK_TH + 2:                 # 壓縮：越壓越亮、越密
        k = min(1.0, (comp - 1) / 9)
        col = tuple(b + (w - b) * 0.55 * k for b, w in zip(blue, (0.75, 0.9, 1.0)))
        return col, 1.6 + 5.0 * k, min(0.92, 0.45 * comp ** 0.32), 0.0, 0.0
    if c < 540:                          # 燃燒：火焰從火星塞擴散，之後冷卻變暗紅
        fr = 7.5 * ss((c - SPARK_TH) / 34)
        cool = ss((c - 385) / 150)
        fk = (7.0 * (1 - 0.7 * cool)) * ss((c - SPARK_TH) / 6)
        if fast:
            fr, fk = 7.5, 7.0
        return (0.6, 0.12, 0.03), 0.6 + (2.0 if fast else 0.0), 0.85 - 0.2 * cool, fr, fk
    # 排氣：灰色廢氣
    return (0.5, 0.48, 0.46), 0.45, 0.78, 0.0, 0.0


EX_BASE = {o.name: tuple(o.location) for o in [PLUG, PLUG_C, SPARK] + INTAKE_A}


FLAME_COL = {"hot": (1.0, 0.36, 0.05), "cool": (0.85, 0.12, 0.02)}


def update(scene, depsgraph=None):
    fl = scene.frame_current + scene.frame_subframe
    f = fl
    # 近側半邊抬走（46–104），同時其餘零件炸開成爆炸圖再合回去（52–122）
    t = ramp(f, 26, 62) * (1 - ramp(f, 412, 456))   # 近側半邊：抬走、最後合回去
    t2 = ramp(f, 34, 62) * (1 - ramp(f, 412, 446))
    B_GRP.location = (-5.0 * min(1, t * 1.6), -2.0 * min(1, t * 1.6), 120.0 * t2 ** 2)
    B_GRP.rotation_euler = (0.0, 0.0, math.radians(-8 * t))
    for o in B_GRP.children_recursive:
        o.hide_render = t2 > 0.995
    e = 0.0                        # v2 不做爆炸圖
    Z = lambda dz: Vector((0, 0, dz))
    HA.location = Z(6 * e); GKA.location = Z(3 * e); LINER.location = Z(1.5 * e)
    CA.location = Z(20 * e)
    for cp_ in CAPS:
        cp_.location = Z(13 * e)
    for o in (PLUG, PLUG_C, SPARK):
        o.location = Vector(EX_BASE[o.name]) + Z(9 * e)
    COIL.location = Z(26 * e)
    for o in INTAKE_A:
        o.location = Vector(EX_BASE[o.name]) + Vector((0, -5 * e, 6 * e))
    EPA.location = Vector((0, 5 * e, 6 * e))
    for o in LINKS:
        o.hide_render = e > 0.01
    th = theta(fl)
    tr = math.radians(th)
    PIV_C.rotation_euler = (tr, 0, 0)
    ycp, zcp = -R_CR * math.sin(tr), R_CR * math.cos(tr)
    zp = piston_pin(th)
    PIV_P.location = (0, 0, zp + 3 * e)
    PIV_R.location = (0, ycp, zcp)
    PIV_R.rotation_euler = (math.atan2(ycp, zp - zcp), 0, 0)
    for k in "IE":
        lf = vlift(k, th)
        VALVES[k].location = (0, 0, -lf)
        RETAINERS[k].location = (0, 0, SP1 - lf)
        BUCKETS[k].location = (0, 0, -lf)
        SPRINGS[k].scale = (1, 1, (SP1 - lf - SP0) / (SP1 - SP0))
        SPRINGS_IN[k].scale = SPRINGS[k].scale
        CAMS[k].rotation_euler = (A0[k] + tr / 2, 0, 0)
        CAMS[k].location = CAMC[k] + Z(13 * e)
        VPIV[k].location = SEAT[k] + Z(10 * e)
    # 節流閥：加速時打開、回怠速關上；排氣頭管高轉時燒紅（想像加強）
    BUTTERFLY.rotation_euler = (math.radians(12 + 62 * (ramp(f, 322, 346) - ramp(f, 384, 410))), 0, 0)
    glow_k = (1 - ramp(f, 40, 90)) + ramp(f, 350, 400)
    nodes_of(EXH_M)[3].inputs["Emission Strength"].default_value = 0.0 if CLAY else 1.1 * glow_k
    # 鏈條
    s0 = tr * SPR_R["C"]
    for i, o in enumerate(LINKS):
        p, a = chain_at(s0 + i * PITCH)
        o.location = (CHAIN_X, p.x, p.y)
        o.rotation_euler = (a, 0, 0)
    # 氣體
    crown = zp + PIN_TOP
    GAS.location = (0, 0, crown + 0.04)
    GAS.scale = (1, 1, max(0.02, DECK - 0.02 - crown - 0.04))
    vis = ramp(f, 40, 62) * (1 - ramp(f, 430, 452))
    col, bk, dens, frr, fk = gas_state(th, f)
    GN["base_c"].outputs[0].default_value = (*col, 1)
    c = th % 720
    hot = 1 - ss((c - 390) / 120) if omega(f) <= 20 else 1.0
    fc = tuple(h_ * hot + c_ * (1 - hot) for h_, c_ in zip(FLAME_COL["hot"], FLAME_COL["cool"]))
    GN["flame_c"].outputs[0].default_value = (*fc, 1)
    setv("base_k", bk * vis); setv("dens", dens * vis); setv("flame_r", frr); setv("flame_k", fk * vis)
    GN["nz"].inputs["W"].default_value = th / 90.0
    for o in (GAS, GAS_TOP):
        o.hide_render = vis < 0.01
    # 火星塞火花＋燃燒光
    sp = 1.0 if (SPARK_TH - 3 <= c <= SPARK_TH + 3) else 0.0
    if omega(f) > 20:
        sp = 1.0 if (SPARK_TH - 3 <= c <= SPARK_TH + 40) else 0.0
    sp *= vis
    SPARK_M.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 60.0 * sp
    SPARK.hide_render = sp < 0.01
    SPARK_L.data.energy = 4000.0 * sp
    FLAME_L.data.energy = (fk / 7.0) * 30000.0 * vis
    FLAME_L.data.color = fc
    # 氣流粒子
    for k in "IE":
        path, cum, objs = FLOW[k]
        lf = vlift(k, th) / LIFT
        ph = PH[k][int(min(NF + 1, max(1, round(f))))]
        for i, (o, jit, sz) in enumerate(objs):
            uu = (i / len(objs) + ph * sz ** 0.3) % 1.0
            p = path_at(path, cum, uu)
            o.location = p + jit * (0.6 if uu < 0.9 else 1.6)
            inside = (uu > 0.86) if k == "I" else (uu < 0.14)
            win = math.sin(math.pi * uu) ** 0.35
            g = win * (min(1.0, lf * 3) if inside else 1.0) * vis * sz
            o.scale = (g,) * 3
            o.hide_render = g < 0.05
    # 相機（PCHIP 走關鍵點＋輕微手持晃動）
    la, ta, lens = cam_at(f)
    cam.data.lens = lens
    hk = P.get("shake", 0.12)
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2) + 0.4 * math.sin(f * 0.17),
                      math.sin(f * 0.061 + 4) + 0.5 * math.sin(f * 0.121))) * hk
    if omega(f) > 150:   # 怠速時引擎震動
        la = la + Vector((0, math.sin(f * 2.7) * 0.05, math.sin(f * 3.3) * 0.05))
    cam.location = la; tgt.location = ta
    d = la - ta
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = max(0.2, min(1.0, d.length * 0.01))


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
    sc.view_settings.look = P.get("look", "AgX - Base Contrast")
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", -0.8)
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

STATS["chain_links"] = N_LINK
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "frames": NF, "theta_end": TH[NF], "spark_frame": T_STROKE + SPARK_TH / 3.0, "omega_end": omega(NF)}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "four_stroke_v2.blend"))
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
