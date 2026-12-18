"""程式建模的黑膠唱盤 3D 爆炸圖（2026-12-18）。全部零件用 Python 建，不下載模型、不用 AI 圖。
整段都在動：唱片和唱盤一直轉、馬達皮帶輪轉、皮帶上的標記沿皮帶跑、電路板訊號發光脈衝、鏡頭一直飛。
時間軸對齊既有旁白（7 句，起點秒數 START）。
用法：Blender -b -P world_turntable.py -- 設定.json 輸出資料夾
設定：w, h, pct, samples, frames（只渲這些格）或 anim true（全部）, save_blend
"""
import bpy, bmesh, json, math, os, sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = os.path.abspath(argv[1]); os.makedirs(OUT, exist_ok=True)
FPS = 30
START = [0.0, 7.29, 10.52, 22.79, 28.58, 37.81, 46.16]
TOTAL = 53.53
F = lambda t: int(round(t * FPS)) + 1
END = F(TOTAL)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = END


# ---------------- 材質 ----------------
def principled(m):
    return next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def mat(name, col, metal=0.0, rough=0.5, aniso=0.0, emit=None, ek=0.0, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = principled(m)
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if aniso:
        b.inputs["Anisotropic"].default_value = aniso
    if coat:
        b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = ek
    return m


ALU = mat("alu", (0.82, 0.83, 0.85), 1.0, 0.34, aniso=0.5)
ALU_DARK = mat("alu_dark", (0.62, 0.63, 0.65), 1.0, 0.38)
CHROME = mat("chrome", (0.9, 0.9, 0.92), 1.0, 0.06)
BLACK = mat("black", (0.02, 0.02, 0.022), 0.0, 0.45)
RUBBER = mat("rubber", (0.035, 0.035, 0.037), 0.0, 0.8)
WHITE = mat("white", (0.9, 0.9, 0.9), 0.0, 0.6)
BRASS = mat("brass", (0.85, 0.6, 0.3), 1.0, 0.25)
RED = mat("red", (0.55, 0.05, 0.05), 0.0, 0.5)
LABEL = mat("label", (0.62, 0.08, 0.07), 0.0, 0.55)
LABEL2 = mat("label2", (0.92, 0.85, 0.7), 0.0, 0.5)
PCB = mat("pcb", (0.03, 0.28, 0.12), 0.0, 0.35, coat=0.6)
CHIP = mat("chip", (0.03, 0.03, 0.035), 0.0, 0.35)
TRACE = mat("trace", (0.85, 0.6, 0.25), 1.0, 0.3, emit=(1.0, 0.65, 0.2), ek=0.0)
DIAMOND = mat("diamond", (1, 1, 1), 0.0, 0.0)
principled(DIAMOND).inputs["Transmission Weight"].default_value = 1.0
principled(DIAMOND).inputs["IOR"].default_value = 2.4
MARK = mat("mark", (1, 1, 1), 0.0, 0.4, emit=(1, 1, 1), ek=2.0)
CAP = mat("cap", (0.1, 0.15, 0.45), 0.0, 0.3)

# 唱片：同心圓溝紋（凹凸）＋曲目之間的平滑帶
REC = bpy.data.materials.new("record"); REC.use_nodes = True
nt = REC.node_tree; b = principled(REC)
b.inputs["Base Color"].default_value = (0.012, 0.012, 0.014, 1); b.inputs["Roughness"].default_value = 0.4
tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(tc.outputs["Object"], sep.inputs[0])
lx = nt.nodes.new("ShaderNodeMath"); lx.operation = "MULTIPLY"; nt.links.new(sep.outputs[0], lx.inputs[0]); nt.links.new(sep.outputs[0], lx.inputs[1])
ly = nt.nodes.new("ShaderNodeMath"); ly.operation = "MULTIPLY"; nt.links.new(sep.outputs[1], ly.inputs[0]); nt.links.new(sep.outputs[1], ly.inputs[1])
ad = nt.nodes.new("ShaderNodeMath"); ad.operation = "ADD"; nt.links.new(lx.outputs[0], ad.inputs[0]); nt.links.new(ly.outputs[0], ad.inputs[1])
rr = nt.nodes.new("ShaderNodeMath"); rr.operation = "SQRT"; nt.links.new(ad.outputs[0], rr.inputs[0])
fr = nt.nodes.new("ShaderNodeMath"); fr.operation = "MULTIPLY"; fr.inputs[1].default_value = 2 * math.pi * 700
nt.links.new(rr.outputs[0], fr.inputs[0])
sn = nt.nodes.new("ShaderNodeMath"); sn.operation = "SINE"; nt.links.new(fr.outputs[0], sn.inputs[0])
band = nt.nodes.new("ShaderNodeValToRGB")   # 曲目間平滑帶：半徑 → 0（平滑）或 1（有溝）
el = band.color_ramp.elements; el[0].position = 0.0; el[0].color = (0, 0, 0, 1); el[1].position = 1.0; el[1].color = (0, 0, 0, 1)
band.color_ramp.interpolation = "CONSTANT"
for p, v in ((0.36, 1), (0.47, 0), (0.48, 1), (0.60, 0), (0.61, 1), (0.74, 0), (0.75, 1), (0.88, 0), (0.885, 1), (0.985, 0)):
    e = band.color_ramp.elements.new(p); e.color = (v, v, v, 1)
nr = nt.nodes.new("ShaderNodeMath"); nr.operation = "DIVIDE"; nr.inputs[1].default_value = 0.15
nt.links.new(rr.outputs[0], nr.inputs[0]); nt.links.new(nr.outputs[0], band.inputs[0])
mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; nt.links.new(sn.outputs[0], mul.inputs[0]); nt.links.new(band.outputs[0], mul.inputs[1])
bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.35; bump.inputs["Distance"].default_value = 0.0008
nt.links.new(mul.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], b.inputs["Normal"])
anis = nt.nodes.new("ShaderNodeMapRange"); anis.inputs[3].default_value = 0.3; anis.inputs[4].default_value = 0.45
nt.links.new(band.outputs[0], anis.inputs[0]); nt.links.new(anis.outputs[0], b.inputs["Roughness"])


# ---------------- 建模工具 ----------------
LAYER = {}


def layer(name):
    if name not in LAYER:
        e = bpy.data.objects.new("L_" + name, None); sc.collection.objects.link(e); LAYER[name] = e
    return LAYER[name]


def finish(o, m, lay, bevel=0.0, smooth=True):
    o.data.materials.append(m)
    if bevel:
        md = o.modifiers.new("bev", "BEVEL"); md.width = bevel; md.segments = 3; md.limit_method = "ANGLE"
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = True
        md = o.modifiers.new("ws", "WEIGHTED_NORMAL"); md.keep_sharp = True
    if lay:
        o.parent = layer(lay)
    return o


def cyl(name, r, h, loc, m, lay, verts=96, bevel=0.0, z0=True):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h,
                                        location=(loc[0], loc[1], loc[2] + (h / 2 if z0 else 0)))
    o = bpy.context.object; o.name = name
    return finish(o, m, lay, bevel)


def box(name, size, loc, m, lay, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0], loc[1], loc[2] + size[2] / 2))
    o = bpy.context.object; o.name = name; o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)   # 預設三項都會套用，原點會跑到世界原點
    return finish(o, m, lay, bevel, smooth=bool(bevel))


def rod(name, a, b, r, m, lay, verts=32):
    a, b = Vector(a), Vector(b); d = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=d.length, location=(a + b) / 2)
    o = bpy.context.object; o.name = name
    o.rotation_mode = "QUATERNION"; o.rotation_quaternion = d.to_track_quat("Z", "Y")
    return finish(o, m, lay)


# ---------------- 唱盤本體（正面朝 -Y，展示台頂面 z=0） ----------------
W_, D_ = 0.44, 0.34
FOOT = 0.014
for sx in (-1, 1):
    for sy in (-1, 1):
        cyl("foot", 0.022, FOOT, (sx * 0.18, sy * 0.13, 0), BLACK, "base", bevel=0.003)
# 底盒（開口朝上的托盤）
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, FOOT + 0.024))
tray = bpy.context.object; tray.name = "tray"; tray.scale = (W_, D_, 0.048); bpy.ops.object.transform_apply(scale=True)
bm = bmesh.new(); bm.from_mesh(tray.data); top = [f for f in bm.faces if f.normal.z > 0.9]; bmesh.ops.delete(bm, geom=top, context="FACES"); bm.to_mesh(tray.data); bm.free()
sol = tray.modifiers.new("sol", "SOLIDIFY"); sol.thickness = 0.006
finish(tray, ALU_DARK, "base", bevel=0.002, smooth=False)
DECK_Z = FOOT + 0.048
# 頂板
box("deck", (W_ + 0.004, D_ + 0.004, 0.012), (0, 0, DECK_Z), ALU, "deck", bevel=0.004)
TOP = DECK_Z + 0.012
box("knob_plate", (0.07, 0.03, 0.002), (-0.16, -0.135, TOP), ALU_DARK, "deck")
for i, x in enumerate((-0.18, -0.14)):
    cyl("knob", 0.009, 0.012, (x, -0.135, TOP), CHROME, "deck", bevel=0.001)
cyl("led", 0.003, 0.002, (-0.11, -0.135, TOP), mat("led", (0.2, 1, 0.3), emit=(0.2, 1, 0.3), ek=6), "deck")

# 電路板（在底盒裡）
PCB_Z = FOOT + 0.008
box("pcb", (0.13, 0.095, 0.002), (0.085, -0.075, PCB_Z), PCB, "pcb")
CHIPS = [((0.06, -0.06), (0.022, 0.016)), ((0.11, -0.05), (0.016, 0.012)), ((0.1, -0.1), (0.028, 0.012)),
         ((0.055, -0.1), (0.012, 0.012)), ((0.135, -0.095), (0.01, 0.018))]
for (x, y), (sx, sy) in CHIPS:
    box("chip", (sx, sy, 0.003), (x, y, PCB_Z + 0.002), CHIP, "pcb", bevel=0.0006)
for x, y in ((0.035, -0.045), (0.042, -0.045), (0.14, -0.045)):
    cyl("cap", 0.0035, 0.012, (x, y, PCB_Z + 0.002), CAP, "pcb", verts=24, bevel=0.0008)
# 銅線（會在前級那句發光）
for i in range(9):
    y = -0.04 - i * 0.008
    box("trace", (0.10, 0.0012, 0.0004), (0.085, y, PCB_Z + 0.002), TRACE, "pcb")
for i in range(5):
    x = 0.04 + i * 0.02
    box("trace", (0.0012, 0.07, 0.0004), (x, -0.075, PCB_Z + 0.002), TRACE, "pcb")
box("conn", (0.02, 0.008, 0.008), (0.085, -0.03, PCB_Z + 0.002), mat("conn_w", (0.85, 0.85, 0.82)), "pcb", bevel=0.0008)

# 驅動層：馬達＋皮帶輪＋皮帶＋副盤＋軸心
MX, MY = -0.145, 0.095
cyl("motor", 0.02, 0.034, (MX, MY, FOOT + 0.01), CHROME, "drive", bevel=0.0015)
cyl("motor_cap", 0.021, 0.004, (MX, MY, FOOT + 0.044), BLACK, "drive", bevel=0.001)
PUL_Z = TOP + 0.004
pulley = cyl("pulley", 0.009, 0.012, (MX, MY, PUL_Z), BRASS, "drive", verts=12, bevel=0.0008)
cyl("shaft", 0.0025, 0.03, (MX, MY, FOOT + 0.044), CHROME, "drive", verts=16)
SUB_R = 0.055
sub = cyl("subplatter", SUB_R, 0.016, (0, 0, TOP + 0.002), ALU_DARK, "drive", bevel=0.001)
cyl("spindle", 0.0036, 0.05, (0, 0, TOP + 0.002), CHROME, "drive", verts=24, bevel=0.0012)
BELT_Z = PUL_Z + 0.006


def belt_path(n=240):
    """兩個圓的外切線＋圓弧＝皮帶路徑（逆時針）。"""
    c1, r1, c2, r2 = Vector((0, 0)), SUB_R + 0.0015, Vector((MX, MY)), 0.0105
    d = c2 - c1; L = d.length; ang = math.atan2(d.y, d.x); a = math.acos((r1 - r2) / L)
    pts = []
    for i in range(n // 2):   # 大圓弧
        t = ang + a + (2 * math.pi - 2 * a) * i / (n // 2)
        pts.append(c1 + Vector((math.cos(t), math.sin(t))) * r1)
    for i in range(n // 2):   # 小圓弧
        t = ang - a + 2 * a * i / (n // 2)
        pts.append(c2 + Vector((math.cos(t), math.sin(t))) * r2)
    return pts


cu = bpy.data.curves.new("belt", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.0016; cu.bevel_resolution = 3
sp = cu.splines.new("POLY"); pts = belt_path(); sp.points.add(len(pts) - 1)
for p, v in zip(sp.points, pts):
    p.co = (v.x, v.y, BELT_Z, 1)
sp.use_cyclic_u = True
belt = bpy.data.objects.new("belt", cu); sc.collection.objects.link(belt); finish(belt, RUBBER, "drive", smooth=False)
# 皮帶上的白色標記：沿皮帶跑，讓人看得到皮帶在動
BELT_PTS = pts
BELT_LEN = sum((BELT_PTS[i] - BELT_PTS[i - 1]).length for i in range(len(BELT_PTS)))
MARKS = []
# 皮帶表面的條紋：繞副盤中心的角度 × 條數 − 相位；相位打關鍵格，條紋就會沿皮帶跑
BM = bpy.data.materials.new("belt_stripes"); BM.use_nodes = True; bn = BM.node_tree; bb = principled(BM)
bb.inputs["Roughness"].default_value = 0.7
btc = bn.nodes.new("ShaderNodeTexCoord"); bsp = bn.nodes.new("ShaderNodeSeparateXYZ"); bn.links.new(btc.outputs["Object"], bsp.inputs[0])
bat = bn.nodes.new("ShaderNodeMath"); bat.operation = "ARCTAN2"; bn.links.new(bsp.outputs[1], bat.inputs[0]); bn.links.new(bsp.outputs[0], bat.inputs[1])
bml = bn.nodes.new("ShaderNodeMath"); bml.operation = "MULTIPLY"; bml.inputs[1].default_value = 18; bn.links.new(bat.outputs[0], bml.inputs[0])
BPH = bn.nodes.new("ShaderNodeValue"); BPH.outputs[0].default_value = 0
bsub = bn.nodes.new("ShaderNodeMath"); bsub.operation = "SUBTRACT"; bn.links.new(bml.outputs[0], bsub.inputs[0]); bn.links.new(BPH.outputs[0], bsub.inputs[1])
bsin = bn.nodes.new("ShaderNodeMath"); bsin.operation = "SINE"; bn.links.new(bsub.outputs[0], bsin.inputs[0])
bgt = bn.nodes.new("ShaderNodeMath"); bgt.operation = "GREATER_THAN"; bgt.inputs[1].default_value = 0.92; bn.links.new(bsin.outputs[0], bgt.inputs[0])
bmix = bn.nodes.new("ShaderNodeMix"); bmix.data_type = "RGBA"; bmix.inputs["A"].default_value = (0.03, 0.03, 0.032, 1); bmix.inputs["B"].default_value = (0.85, 0.85, 0.85, 1)
bn.links.new(bgt.outputs[0], bmix.inputs["Factor"]); bn.links.new(bmix.outputs["Result"], bb.inputs["Base Color"])
belt.data.materials[0] = BM

# 唱盤（鋁盤＋邊緣頻閃點）
PLAT_Z = TOP + 0.014
platter = cyl("platter", 0.15, 0.022, (0, 0, PLAT_Z), ALU, "platter", verts=192, bevel=0.002)
dots = []
for i in range(72):
    t = 2 * math.pi * i / 72
    bpy.ops.mesh.primitive_cube_add(size=1, location=(math.cos(t) * 0.1505, math.sin(t) * 0.1505, PLAT_Z + 0.011))
    o = bpy.context.object; o.scale = (0.0015, 0.0045, 0.008); o.rotation_euler = (0, 0, t); dots.append(o)
bpy.ops.object.select_all(action="DESELECT")
for o in dots:
    o.select_set(True)
bpy.context.view_layer.objects.active = dots[0]; bpy.ops.object.join(); strobe = bpy.context.object; strobe.name = "strobe"
finish(strobe, ALU_DARK, "platter", smooth=False); strobe.parent = None; strobe.parent = layer("platter")
MAT_Z = PLAT_Z + 0.022
cyl("mat", 0.147, 0.003, (0, 0, MAT_Z), RUBBER, "mat", verts=192)
REC_Z = MAT_Z + 0.003
record = cyl("record", 0.15, 0.0018, (0, 0, REC_Z), REC, "record", verts=256, bevel=0.0006)
cyl("label", 0.05, 0.0004, (0, 0, REC_Z + 0.0018), LABEL, "record", verts=128)
box("label_bar", (0.05, 0.006, 0.0002), (0, 0.022, REC_Z + 0.0022), LABEL2, "record")
box("label_bar2", (0.03, 0.004, 0.0002), (0, -0.024, REC_Z + 0.0022), LABEL2, "record")
REC_TOP = REC_Z + 0.0018

# 唱臂（整組一層）
PV = Vector((0.165, 0.105))
ARM_H = REC_TOP + 0.026
cyl("arm_base", 0.024, 0.008, (PV.x, PV.y, TOP), ALU_DARK, "arm", bevel=0.002)
cyl("arm_post", 0.009, ARM_H - TOP, (PV.x, PV.y, TOP), CHROME, "arm", verts=32)
cyl("gimbal", 0.013, 0.014, (PV.x, PV.y, ARM_H - 0.007), BLACK, "arm", bevel=0.002)
HEAD = Vector((-0.035, -0.09))
dvec = (HEAD - PV).normalized()
rod("arm_tube", (PV.x, PV.y, ARM_H), (HEAD.x - dvec.x * 0.02, HEAD.y - dvec.y * 0.02, ARM_H), 0.0045, CHROME, "arm")
CW = PV - dvec * 0.055
rod("cw_stub", (PV.x, PV.y, ARM_H), (CW.x, CW.y, ARM_H), 0.003, CHROME, "arm")
cw = rod("counterweight", (CW.x + dvec.x * 0.012, CW.y + dvec.y * 0.012, ARM_H), (CW.x - dvec.x * 0.018, CW.y - dvec.y * 0.018, ARM_H), 0.014, BLACK, "arm", verts=48)
# 唱頭殼＋唱頭＋懸臂＋鑽石針
ang = math.atan2(dvec.y, dvec.x)
hs = box("headshell", (0.03, 0.016, 0.003), (HEAD.x, HEAD.y, ARM_H - 0.0015), ALU, "arm", bevel=0.0008)
hs.rotation_euler = (0, 0, ang)
CART_TOP = ARM_H - 0.0015
cart = box("cartridge", (0.018, 0.012, CART_TOP - (REC_TOP + 0.0055)), (HEAD.x, HEAD.y, REC_TOP + 0.0055), BLACK, "arm", bevel=0.0012)
cart.rotation_euler = (0, 0, ang)
cbody = box("cart_body", (0.012, 0.0125, 0.006), (HEAD.x - dvec.x * 0.001, HEAD.y - dvec.y * 0.001, CART_TOP - 0.008), RED, "arm", bevel=0.0008)
cbody.rotation_euler = (0, 0, ang)
tip_front = Vector((HEAD.x, HEAD.y)) + dvec * 0.009
CANT_A = (tip_front.x - dvec.x * 0.004, tip_front.y - dvec.y * 0.004, REC_TOP + 0.0055)
TIP = (tip_front.x, tip_front.y, REC_TOP + 0.0009)
rod("cantilever", CANT_A, TIP, 0.00045, mat("cant", (0.85, 0.8, 0.7), 1.0, 0.2), "arm", verts=16)
bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.0009, depth=0.0016, location=(TIP[0], TIP[1], TIP[2]))
tip = bpy.context.object; tip.name = "stylus_tip"; tip.rotation_euler = (math.pi, 0, 0); finish(tip, DIAMOND, "arm")
rod("finger_lift", (HEAD.x, HEAD.y, ARM_H), (HEAD.x + math.cos(ang - 1.3) * 0.02, HEAD.y + math.sin(ang - 1.3) * 0.02, ARM_H + 0.006), 0.0012, CHROME, "arm", verts=12)
# 唱臂座的固定架
cyl("arm_rest", 0.003, ARM_H - TOP - 0.004, (PV.x - 0.035, PV.y - 0.06, TOP), CHROME, "arm", verts=16)

# 展示台＋白棚
box("pedestal", (0.62, 0.62, 0.62), (0, 0, -0.62), WHITE, None, bevel=0.004)
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -0.62)); fl = bpy.context.object; fl.data.materials.append(WHITE)
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (0.93, 0.94, 0.96, 1); bg.inputs[1].default_value = 0.9
# 鏡頭看到的背景是白棚，但反射用暗很多的環境：黑膠、黑零件才不會被白棚反射成白色
wn = world.node_tree; bg2 = wn.nodes.new("ShaderNodeBackground"); bg2.inputs[0].default_value = (0.5, 0.52, 0.56, 1); bg2.inputs[1].default_value = 0.4
lp = wn.nodes.new("ShaderNodeLightPath"); mx = wn.nodes.new("ShaderNodeMixShader")
outn = next(n for n in wn.nodes if n.type == "OUTPUT_WORLD")
wn.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); wn.links.new(bg2.outputs[0], mx.inputs[1]); wn.links.new(bg.outputs[0], mx.inputs[2])
wn.links.new(mx.outputs[0], outn.inputs[0])


def light(name, kind, loc, energy, size, rot=None, col=(1, 1, 1)):
    ld = bpy.data.lights.new(name, kind); ld.energy = energy; ld.color = col
    if kind == "AREA":
        ld.size = size
    o = bpy.data.objects.new(name, ld); sc.collection.objects.link(o); o.location = loc
    tgt = bpy.data.objects.new(name + "_t", None); sc.collection.objects.link(tgt); tgt.location = (0, 0, 0.3)
    c = o.constraints.new("TRACK_TO"); c.target = tgt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    return o


light("key", "AREA", (-1.4, -1.6, 2.2), 200, 1.2)
light("fill", "AREA", (1.8, -1.2, 1.0), 50, 2.0, col=(0.95, 0.97, 1.0))
light("rim", "AREA", (0.6, 1.8, 1.6), 200, 1.2)
light("top", "AREA", (0, 0, 2.6), 25, 1.0)

# ---------------- 動畫 ----------------
# 爆開後每層的位移（z 往上，唱臂往右上方滑出）
EXPL = {"pcb": (0, 0, 0.085), "deck": (0, 0, 0.165), "drive": (0, 0, 0.255), "platter": (0, 0, 0.35),
        "mat": (0, 0, 0.425), "record": (0, 0, 0.505), "arm": (0.30, -0.02, 0.47)}
ORDER_UP = ["record", "arm", "mat", "platter", "drive", "deck", "pcb"]   # 上面的先動
T_EXPLODE, T_ASSEMBLE = 1.4, 47.4
for i, k in enumerate(ORDER_UP):
    e = layer(k); dx, dy, dz = EXPL[k]
    t0 = T_EXPLODE + i * 0.16
    for f, v in ((1, (0, 0, 0)), (F(t0), (0, 0, 0)), (F(t0 + 1.15), (dx, dy, dz))):
        e.location = v; e.keyframe_insert("location", frame=f)
    t1 = T_ASSEMBLE + (len(ORDER_UP) - 1 - i) * 0.16   # 組回去：下面的先回
    for f, v in ((F(t1), (dx, dy, dz)), (F(t1 + 1.2), (0, 0, 0))):
        e.location = v; e.keyframe_insert("location", frame=f)


def fcurves(obj):
    a = obj.animation_data.action
    try:
        return list(a.fcurves)
    except AttributeError:
        return [fc for ly in a.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]


for k in ORDER_UP:
    for fc in fcurves(layer(k)):
        kps = fc.keyframe_points
        for j, kp in enumerate(kps):
            kp.interpolation = "BEZIER"
        # 爆開那一段用 BACK 緩出（一點回彈），組回用三次方
        kps[1].interpolation = "BACK"; kps[1].easing = "EASE_OUT"
        kps[3].interpolation = "CUBIC"; kps[3].easing = "EASE_IN_OUT"

# 一直在轉：唱片＋唱盤＋副盤 33⅓ rpm，皮帶輪依直徑比更快
RPM = 33.333
bpy.context.view_layer.update()
for child, par in (("label", record), ("label_bar", record), ("label_bar2", record), ("strobe", platter)):   # 標籤、頻閃點跟著主體一起轉
    o = sc.objects[child]; mw = o.matrix_world.copy(); o.parent = par; o.matrix_world = mw
spin_objs = [record, platter, sub, sc.objects["mat"]]
for o in spin_objs:
    o.rotation_euler = (0, 0, 0); o.keyframe_insert("rotation_euler", index=2, frame=1)
    o.rotation_euler = (0, 0, -2 * math.pi * RPM / 60 * (END - 1) / FPS); o.keyframe_insert("rotation_euler", index=2, frame=END)
    for fc in fcurves(o):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
for kname in ("label", "label_bar", "label_bar2"):   # 標籤繞唱片中心轉：子物件掛到唱片底下
    pass
ratio = (SUB_R / 0.009)
pulley.rotation_euler = (0, 0, 0); pulley.keyframe_insert("rotation_euler", index=2, frame=1)
pulley.rotation_euler = (0, 0, -2 * math.pi * RPM / 60 * ratio * (END - 1) / FPS); pulley.keyframe_insert("rotation_euler", index=2, frame=END)
for fc in fcurves(pulley):
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"

# 皮帶標記沿路徑跑（皮帶線速度＝副盤邊緣速度）
cum = [0.0]
for i in range(1, len(BELT_PTS)):
    cum.append(cum[-1] + (BELT_PTS[i] - BELT_PTS[i - 1]).length)
v_belt = 2 * math.pi * SUB_R * RPM / 60


def at(s):
    s %= BELT_LEN
    for i in range(1, len(cum)):
        if cum[i] >= s:
            a, b = BELT_PTS[i - 1], BELT_PTS[i]; u = (s - cum[i - 1]) / max(1e-9, cum[i] - cum[i - 1])
            return a.lerp(b, u), math.atan2(b.y - a.y, b.x - a.x)
    return BELT_PTS[0], 0.0


# 相位：條紋線速度＝副盤邊緣速度（角速度 × 18 條）
BPH.outputs[0].default_value = 0; BPH.outputs[0].keyframe_insert("default_value", frame=1)
BPH.outputs[0].default_value = -18 * 2 * math.pi * RPM / 60 * (END - 1) / FPS; BPH.outputs[0].keyframe_insert("default_value", frame=END)
for fc in BM.node_tree.animation_data.action.fcurves if hasattr(BM.node_tree.animation_data.action, "fcurves") else [fc for ly in BM.node_tree.animation_data.action.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]:
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"

# 前級那句：電路板銅線發光脈衝
es = principled(TRACE).inputs["Emission Strength"]
for t, v in ((0, 0), (START[5] - 0.2, 0)):
    es.default_value = v; es.keyframe_insert("default_value", frame=F(t))
t = START[5]
while t < START[6]:
    for dt, v in ((0, 0.4), (0.35, 6.0), (0.9, 0.4)):
        es.default_value = v; es.keyframe_insert("default_value", frame=F(t + dt))
    t += 1.1
es.default_value = 0; es.keyframe_insert("default_value", frame=F(START[6] + 0.6))

# 唱針那句：懸臂輕微振動（沿著溝紋左右擺）
for o in (sc.objects["cantilever"], tip):
    base = o.location.copy()
    for f in range(F(START[4]), F(START[5]), 2):
        k = math.sin(f * 1.7) * 0.00025 + math.sin(f * 0.53) * 0.00015
        o.location = base + Vector((-dvec.y * k, dvec.x * k, 0)); o.keyframe_insert("location", frame=f)
    o.location = base; o.keyframe_insert("location", frame=F(START[5]) + 1)

# ---------------- 鏡頭 ----------------
cam_d = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
tgt = bpy.data.objects.new("cam_t", None); sc.collection.objects.link(tgt)
c = cam.constraints.new("TRACK_TO"); c.target = tgt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
cam_d.dof.use_dof = True; cam_d.dof.focus_object = tgt; cam_d.sensor_width = 36; cam_d.clip_start = 0.005; cam_d.clip_end = 60
ex = lambda k: Vector(EXPL[k])
PULLEY_X = Vector((MX, MY, PUL_Z + 0.006)) + ex("drive")
REC_X = Vector((0.07, -0.085, REC_TOP)) + ex("record")
TIP_X = Vector(TIP) + ex("arm")
PCB_X = Vector((0.085, -0.075, PCB_Z + 0.003)) + ex("pcb")
SHOTS = [  # (秒, 攝影機位置, 看的點, 焦距, 光圈)
    (0.0, (0.62, -0.95, 0.52), (0, 0, 0.07), 50, 8),
    (1.3, (0.66, -0.92, 0.56), (0, 0, 0.09), 50, 8),
    (4.8, (1.05, -1.62, 0.86), (0, 0, 0.32), 45, 16),
    (7.3, (0.35, -1.90, 0.80), (0, 0, 0.32), 45, 16),
    (10.5, (-1.05, -1.58, 0.88), (0, 0, 0.32), 45, 16),
    (12.0, tuple(PULLEY_X + Vector((-0.17, -0.26, 0.10))), tuple(PULLEY_X), 50, 24),
    (17.0, tuple(PULLEY_X + Vector((-0.05, -0.30, 0.09))), tuple(PULLEY_X + Vector((0.06, -0.03, 0))), 50, 24),
    (22.0, tuple(Vector((0, 0, PUL_Z)) + ex("drive") + Vector((0.18, -0.30, 0.10))), tuple(Vector((0, 0, PUL_Z)) + ex("drive")), 50, 24),
    (23.8, tuple(REC_X + Vector((0.10, -0.16, 0.05))), tuple(REC_X), 60, 40),
    (28.2, tuple(REC_X + Vector((0.13, -0.12, 0.035))), tuple(REC_X + Vector((0.02, 0.02, 0))), 60, 40),
    (29.8, tuple(TIP_X + Vector((0.05, -0.105, 0.03))), tuple(TIP_X + Vector((0, 0, 0.004))), 85, 90),
    (37.3, tuple(TIP_X + Vector((0.03, -0.08, 0.022))), tuple(TIP_X + Vector((0, 0, 0.003))), 85, 90),
    (39.0, tuple(PCB_X + Vector((0.12, -0.20, 0.10))), tuple(PCB_X), 50, 24),
    (45.6, tuple(PCB_X + Vector((0.06, -0.16, 0.07))), tuple(PCB_X + Vector((0.01, 0.01, 0))), 50, 24),
    (47.4, (1.05, -1.62, 0.86), (0, 0, 0.32), 45, 16),
    (50.2, (0.70, -1.05, 0.55), (0, 0, 0.08), 50, 8),
    (TOTAL, (0.45, -1.00, 0.46), (0, 0, 0.08), 50, 8),
]
for t, loc, look, lens, fs in SHOTS:
    f = F(t)
    cam.location = loc; cam.keyframe_insert("location", frame=f)
    tgt.location = look; tgt.keyframe_insert("location", frame=f)
    cam_d.lens = lens; cam_d.keyframe_insert("lens", frame=f)
    cam_d.dof.aperture_fstop = fs; cam_d.dof.keyframe_insert("aperture_fstop", frame=f)
for o in (cam, tgt):
    for fc in fcurves(o):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"; kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"

# ---------------- 渲染 ----------------
r = sc.render
try:
    r.engine = "BLENDER_EEVEE"
except TypeError:
    r.engine = "BLENDER_EEVEE_NEXT"
r.resolution_x, r.resolution_y = P.get("w", 1080), P.get("h", 1920); r.resolution_percentage = P.get("pct", 100)
sc.eevee.taa_render_samples = P.get("samples", 24)
try:
    sc.eevee.use_raytracing = True
except Exception:
    pass
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = P.get("exposure", -0.3)
r.image_settings.file_format = "PNG"
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "turntable.blend"))
for nm in P.get("hide", []):
    for o in sc.objects:
        if o.name.startswith(nm):
            o.hide_render = True
frames = list(range(1, END + 1, P.get("step", 1))) if P.get("anim") else P.get("frames", [])
for f in frames:
    path = os.path.join(OUT, f"f{f:04d}.png")
    if os.path.exists(path) and P.get("anim"):
        continue
    sc.frame_set(f); r.filepath = path; bpy.ops.render.render(write_still=True)
print("DONE", len(frames), "frames, end", END)
if P.get("debug"):
    for f in P["debug"]:
        sc.frame_set(f)
        print("DBG", f, 
              "tip", tuple(round(v, 3) for v in tip.matrix_world.translation), "cam", tuple(round(v, 3) for v in cam.matrix_world.translation),
              "rec", tuple(round(v, 3) for v in record.matrix_world.translation), "mat", round(sc.objects["mat"].matrix_world.translation.z, 3))
if P.get("debug2"):
    sc.frame_set(P["debug2"])
    for nm in ("cartridge", "cart_body", "headshell", "cantilever", "stylus_tip", "arm_tube", "arm_post"):
        o = sc.objects[nm]
        print("DBG2", nm, tuple(round(v, 4) for v in o.matrix_world.translation), "par", o.parent.name if o.parent else None, "dims", tuple(round(v, 4) for v in o.dimensions), o.hide_render)
