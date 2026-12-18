"""動漫一拳（Blender 背景執行）：VRoid／VRM 角色拉拳 → 2 格出拳衝向鏡頭 → 命中定格，卡通明暗＋描邊 → PNG 序列。
使用者 2026-12-18 驗收（一拳 v3）。後製：tools/3d/punch_retime.py 排格 → tools/video/anime_fx.py 特效。

用法：
  Blender -b --factory-startup -noaudio -P blender_punch.py -- 參數.json 輸出資料夾
參數（除了 model 都可省略）：
  "model": "角色.glb"         VRM 0.x 檔改副檔名成 .glb（Blender 內建 glTF 匯入，不用裝 VRM 外掛）
  "w","h": 1280,704   "frames": [1,34]   "only": [1,15,20]（只渲這幾格）   "samples": 16
  "hit_dist": 0.13    命中時拳頭離鏡頭（公尺，越小拳頭越大）   "fist_scale": 2.4（命中時手放大＝動漫透視）
  "cam","aim","lens","dutch"   鏡頭（預設 14mm 低角度仰拍、-10° 斜角）
  "pole_angle": -90 手臂 IK   "leg_pole_angle": 90 腳 IK（VRoid 骨架實測值）   "stretch": 0.6 出拳手臂可拉長比例
  "curl": 85 握拳角度   "thumb1","thumb23" 拇指方向   "yell": {...} 命中表情（Fcl 名稱→權重）
  "outline": 0.004 描邊厚度   "save_blend": true   "live": true（送畫面到控制台即時監看）
  "debug": "x.py"  建好場景後執行這支腳本就結束（量骨頭位置用）
座標：角色面向 -Y（朝鏡頭），角色右手在 -X（畫面左），Z 朝上。
"""
import bpy, json, math, os, sys, struct, random
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])) if argv and argv[0].endswith(".json") else {}
OUT = argv[1] if len(argv) > 1 else "/tmp/punch_vrm"
os.makedirs(OUT, exist_ok=True)
if "model" not in P:
    sys.exit("參數.json 要有 \"model\": VRM 角色（.vrm 改名 .glb）")
MODEL = os.path.expanduser(P["model"])

lv = None
if P.get("live", False):
    try:
        sys.path.insert(0, os.path.expanduser("~/ai-studio/tools/3d"))
        from live_view import Live
        lv = Live("Blender 一拳 v2", prompt=P.get("prompt", "VRoid CC0 角色，拉拳→出拳→命中"))
    except Exception as e:
        print("live_view off:", e)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------- 材質工具 ----------
def hexc(c):
    return tuple(c) + (1.0,) if len(c) == 3 else tuple(c)

def ramp_nodes(nt, cut, shade, hi):
    dif = nt.nodes.new("ShaderNodeBsdfDiffuse")
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "CONSTANT"
    cr.elements[0].position = 0.0
    cr.elements[0].color = (shade, shade, shade, 1)
    cr.elements[1].position = cut
    cr.elements[1].color = (1, 1, 1, 1)
    e = cr.elements.new(0.92)
    e.color = (hi, hi, hi, 1)
    nt.links.new(dif.outputs[0], s2r.inputs[0])
    nt.links.new(s2r.outputs[0], bw.inputs[0])
    nt.links.new(bw.outputs[0], ramp.inputs[0])
    return ramp

def toon(name, base, shade=0.55, hi=1.12, cut=P.get("cut", 0.42)):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    ramp = ramp_nodes(nt, cut, shade, hi)
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs[0].default_value = 1
    mul.inputs[6].default_value = hexc(base)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(ramp.outputs[0], mul.inputs[7])
    nt.links.new(mul.outputs[2], em.inputs[0])
    nt.links.new(em.outputs[0], out.inputs[0])
    return m

def flat(name, col):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = hexc(col)
    nt.links.new(em.outputs[0], out.inputs[0])
    return m

INK = flat("ink", (0.01, 0.01, 0.02))
INK.use_backface_culling = True

def toonify(mat, shade=P.get("shade", 0.62), cut=P.get("cut", 0.42)):
    """glTF 匯入的材質 → 貼圖顏色 × 卡通明暗兩階；保留透明（頭髮、睫毛）。"""
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bsdf:
        return
    col_link = bsdf.inputs["Base Color"].links
    a_link = bsdf.inputs["Alpha"].links
    col_src = col_link[0].from_socket if col_link else None
    a_src = a_link[0].from_socket if a_link else None
    base = tuple(bsdf.inputs["Base Color"].default_value)
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    ramp = ramp_nodes(nt, cut, shade, 1.08)
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs[0].default_value = 1
    if col_src:
        nt.links.new(col_src, mul.inputs[6])
    else:
        mul.inputs[6].default_value = base
    nt.links.new(ramp.outputs[0], mul.inputs[7])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(mul.outputs[2], em.inputs[0])
    if a_src:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(a_src, mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
    else:
        nt.links.new(em.outputs[0], out.inputs[0])

OUTLINE = P.get("outline", 0.004)

def add_ink(o, thick):
    if thick <= 0:
        return
    o.data.materials.append(INK)
    s = o.modifiers.new("ink", "SOLIDIFY")
    s.thickness = thick
    s.offset = 1
    s.use_flip_normals = True
    s.material_offset = len(o.data.materials) - 1
    s.use_rim = False

# ---------- 匯入角色 ----------
bpy.ops.import_scene.gltf(filepath=MODEL)
for o in list(bpy.data.objects):
    if o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o, do_unlink=True)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
for m in {s.material for o in meshes for s in o.material_slots if s.material}:
    toonify(m)
for o in meshes:
    if o.name.startswith("Body") or o.name.startswith("Hair"):
        add_ink(o, OUTLINE)

# VRM 表情（blendShapeMaster）→ 形狀鍵 target_N
f = open(MODEL, "rb"); f.read(12); ln, _ = struct.unpack("<II", f.read(8)); GJ = json.loads(f.read(ln)); f.close()
EXPR = {}
for g in GJ["extensions"]["VRM"]["blendShapeMaster"]["blendShapeGroups"]:
    EXPR[(g.get("presetName") or g["name"]).lower()] = [(b["index"], b["weight"] / 100) for b in g["binds"]]
face = next(o for o in meshes if o.name.startswith("Face"))
KB = face.data.shape_keys.key_blocks

_fm = next(m for m in GJ["meshes"] if m["name"].startswith("Face"))
_tn = (_fm.get("extras") or {}).get("targetNames") or (_fm["primitives"][0].get("extras") or {}).get("targetNames") or []
FCL = {n.split("Fcl_", 1)[-1]: i for i, n in enumerate(_tn)}   # "BRW_Angry" → 形狀鍵編號

def expr(fr, **w):
    """expr(1, angry=1.0, BRW_Angry=1)：小寫＝VRM 預設表情，Fcl 名稱（BRW_/EYE_/MTH_/HA_）＝單一形狀鍵。"""
    for k in KB:
        if k.name != "Basis":
            k.value = 0
    for name, wt in w.items():
        binds = [(FCL[name], 1.0)] if name in FCL else EXPR.get(name, [])
        for idx, bw in binds:
            KB[f"target_{idx}"].value = max(KB[f"target_{idx}"].value, wt * bw)
    for k in KB:
        if k.name != "Basis":
            k.keyframe_insert("value", frame=fr)

# ---------- 修骨頭方向（匯入時尾端全朝上 → IK 會錯）----------
CHAIN = {"J_Bip_C_Hips": "J_Bip_C_Spine", "J_Bip_C_Spine": "J_Bip_C_Chest", "J_Bip_C_Chest": "J_Bip_C_UpperChest",
         "J_Bip_C_UpperChest": "J_Bip_C_Neck", "J_Bip_C_Neck": "J_Bip_C_Head"}
for s in "LR":
    CHAIN.update({f"J_Bip_{s}_Shoulder": f"J_Bip_{s}_UpperArm", f"J_Bip_{s}_UpperArm": f"J_Bip_{s}_LowerArm",
                  f"J_Bip_{s}_LowerArm": f"J_Bip_{s}_Hand", f"J_Bip_{s}_Hand": f"J_Bip_{s}_Middle1",
                  f"J_Bip_{s}_UpperLeg": f"J_Bip_{s}_LowerLeg", f"J_Bip_{s}_LowerLeg": f"J_Bip_{s}_Foot",
                  f"J_Bip_{s}_Foot": f"J_Bip_{s}_ToeBase"})
    for fn in ("Thumb", "Index", "Middle", "Ring", "Little"):
        CHAIN[f"J_Bip_{s}_{fn}1"] = f"J_Bip_{s}_{fn}2"
        CHAIN[f"J_Bip_{s}_{fn}2"] = f"J_Bip_{s}_{fn}3"
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = arm.data.edit_bones
for a, b in CHAIN.items():
    if a in eb and b in eb and (eb[b].head - eb[a].head).length > 1e-4:
        eb[a].tail = eb[b].head
for s in "LR":  # 指尖：沿第二節方向延長
    for fn in ("Thumb", "Index", "Middle", "Ring", "Little"):
        b2, b3 = eb.get(f"J_Bip_{s}_{fn}2"), eb.get(f"J_Bip_{s}_{fn}3")
        if b2 and b3:
            b3.tail = b3.head + (b2.tail - b2.head)
if "J_Bip_C_Head" in eb:
    h = eb["J_Bip_C_Head"]; h.tail = h.head + Vector((0, 0, 0.15))
FWD = Vector((0, 1, 0))  # 匯入時角色面向 +Y
for b in eb:
    if b.name.startswith("J_Bip"):
        d = (b.tail - b.head).normalized()
        if abs(d.dot(FWD)) < 0.9:
            b.align_roll(FWD)
bpy.ops.object.mode_set(mode="OBJECT")

# 角色轉 180° 面向鏡頭，掛在 BODY（整體位移、前傾用）
BODY = bpy.data.objects.new("BODY", None)
sc.collection.objects.link(BODY)
arm.rotation_mode = "XYZ"
arm.rotation_euler = (0, 0, math.pi)
arm.parent = BODY

def bone_world(n, tail=False):
    b = arm.data.bones[n]
    M = Matrix.Rotation(math.pi, 4, "Z")
    return M @ (b.tail_local if tail else b.head_local)

# ---------- IK ----------
def empty(n, loc):
    e = bpy.data.objects.new(n, None)
    e.location = loc
    sc.collection.objects.link(e)
    return e

T = {k: empty(k, (0, 0, 0)) for k in ("wristR", "wristL", "footR", "footL", "poleR", "poleL", "kneeR", "kneeL")}
HROT = {s: empty(f"hand{s}", (0, 0, 0)) for s in "RL"}   # 手掌方向（世界座標）
pb = arm.pose.bones
PA = math.radians(P.get("pole_angle", -90))
PL = math.radians(P.get("leg_pole_angle", 90))
for s in "RL":
    c = pb[f"J_Bip_{s}_LowerArm"].constraints.new("IK")
    c.target, c.chain_count, c.use_stretch = T[f"wrist{s}"], 2, True
    c.pole_target, c.pole_angle = T[f"pole{s}"], PA
    c = pb[f"J_Bip_{s}_Hand"].constraints.new("COPY_ROTATION")
    c.target = HROT[s]
    c = pb[f"J_Bip_{s}_LowerLeg"].constraints.new("IK")
    c.target, c.chain_count = T[f"foot{s}"], 2
    c.pole_target, c.pole_angle = T[f"knee{s}"], PL
for n in ("J_Bip_R_UpperArm", "J_Bip_R_LowerArm"):
    pb[n].ik_stretch = P.get("stretch", 0.6)
for b in pb:
    b.rotation_mode = "XYZ"
db = arm.data.bones
HAND_LEN = (db["J_Bip_R_Middle3"].tail_local - db["J_Bip_R_Hand"].head_local).length * 0.75

# 握拳：每節手指繞「手指方向 × 掌心法線」彎向掌心（掌心在 T 姿勢朝下）
from mathutils import Quaternion
CURL = math.radians(P.get("curl", 85))
PALM_N = Vector((0, 0, -1))
for s in "RL":
    for fn, k in (("Index", 1.0), ("Middle", 1.0), ("Ring", 1.0), ("Little", 1.0)):
        for i in (1, 2, 3):
            n = f"J_Bip_{s}_{fn}{i}"
            if n not in pb:
                continue
            bone = db[n]
            d = (bone.tail_local - bone.head_local).normalized()
            ax = d.cross(PALM_N)
            if ax.length < 1e-4:
                continue
            loc_ax = (bone.matrix_local.to_3x3().inverted() @ ax.normalized()).normalized()
            pb[n].rotation_mode = "QUATERNION"
            pb[n].rotation_quaternion = Quaternion(loc_ax, CURL * k * (0.8 if i == 1 else 1.0))

# 拇指：第一節往下（掌心側），第二、三節橫跨在食指、中指第二節外面（指向小指側）
def aim_chain(names, targets):
    acc = Quaternion()                       # 上一節累積的世界旋轉
    for n, tgt in zip(names, targets):
        if n not in pb:
            continue
        bone = db[n]
        M = bone.matrix_local.to_3x3()
        d = acc @ (bone.tail_local - bone.head_local).normalized()
        qw = d.rotation_difference(Vector(tgt).normalized())
        loc = (M.inverted() @ (acc.inverted() @ qw @ acc).to_matrix() @ M).to_quaternion()
        pb[n].rotation_mode = "QUATERNION"
        pb[n].rotation_quaternion = loc
        acc = qw @ acc
T1 = P.get("thumb1", (0.55, 0.45, -1.0))
T23 = P.get("thumb23", (0.15, -1.0, -0.35))
for s_, mx in (("R", 1), ("L", -1)):
    aim_chain([f"J_Bip_{s_}_Thumb{i}" for i in (1, 2, 3)],
              [(T1[0] * mx, T1[1], T1[2]), (T23[0] * mx, T23[1], T23[2]), (T23[0] * mx, T23[1], T23[2])])

# ---------- 場景（同 v1）----------
SAND = toon("sand", (0.95, 0.60, 0.30), shade=0.72)
ROCK = toon("rock", (0.62, 0.45, 0.35), shade=0.6)
CLOUD = toon("cloud", (1.0, 1.0, 1.0), shade=0.82)

def ellip(a, b, r, mat, r2=None, name="part", line=True, seg=24):
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=1)
    o = bpy.context.object
    o.name = name
    d = b - a
    o.scale = (r, r2 or r, max(d.length / 2, 0.001))
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    o.location = (a + b) / 2
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    o.data.materials.append(mat)
    if line:
        add_ink(o, 0.012)
    return o

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 10, 0))
bpy.context.object.data.materials.append(SAND)
random.seed(3)
for i in range(14):
    x, y = random.uniform(-9, 9), random.uniform(2, 25)
    r = random.uniform(0.3, 1.2)
    ellip((x, y, 0), (x, y, r * 0.9), r, ROCK, r2=r * 0.8, name="rock", seg=10)
for i in range(7):
    x, z = random.uniform(-30, 30), random.uniform(7, 16)
    w = random.uniform(3, 7)
    ellip((x - w, 60, z), (x + w, 60, z), 1.6, CLOUD, r2=1.0, name="cloud", line=False)

w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
nt = w.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
rp = nt.nodes.new("ShaderNodeValToRGB")
rp.color_ramp.elements[0].color = (0.62, 0.80, 0.98, 1)
rp.color_ramp.elements[1].position = 0.45
rp.color_ramp.elements[1].color = (0.05, 0.25, 0.80, 1)
bg = nt.nodes.new("ShaderNodeBackground")
wo = nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs[2], rp.inputs[0])
nt.links.new(rp.outputs[0], bg.inputs[0])
nt.links.new(bg.outputs[0], wo.inputs[0])

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = P.get("sun", 4.0)
sun.rotation_euler = Euler((math.radians(50), 0, math.radians(-35)))
sc.collection.objects.link(sun)

# ---------- 攝影機（同 v1）----------
CAM = Vector(P.get("cam", (-0.05, -1.75, 0.95)))
AIM = Vector(P.get("aim", (0.10, 0, 1.42)))
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.lens = P.get("lens", 14)
cam.data.clip_start = 0.02
sc.collection.objects.link(cam)
sc.camera = cam
q = (AIM - CAM).to_track_quat("-Z", "Y")
cam.matrix_world = Matrix.Translation(CAM) @ q.to_matrix().to_4x4() @ Matrix.Rotation(math.radians(P.get("dutch", -10)), 4, "Z")
cam.location = CAM

# 頭看鏡頭：脖子＋頭用 Damped Track 對準鏡頭（臉朝骨頭 Z 軸），影響度逐格打關鍵格
LOOK = {}
for n, k in (("J_Bip_C_Neck", 0.5), ("J_Bip_C_Head", 1.0)):
    c = pb[n].constraints.new("DAMPED_TRACK")
    c.target, c.track_axis = cam, "TRACK_Z"
    LOOK[n] = (c, k)

def look(fr, amt):
    for n, (c, k) in LOOK.items():
        c.influence = amt * k
        c.keyframe_insert("influence", frame=fr)

# ---------- 動作（v1 的關鍵姿勢，高度依這個角色縮放）----------
SH_Z = bone_world("J_Bip_R_UpperArm").z           # 肩高（v1 假人 1.49）
HZ = SH_Z / 1.49
ANK = {s: bone_world(f"J_Bip_{s}_Foot") for s in "RL"}
FIST_END = CAM + (Vector(P.get("hit_dir", (-0.24, 1.0, 0.07))).normalized() * P.get("hit_dist", 0.34))
SHO = {"R": "J_Bip_R_UpperArm", "L": "J_Bip_L_UpperArm"}

def body_matrix(loc, tilt):
    return Matrix.Translation(loc) @ Matrix.Rotation(math.radians(tilt), 4, "X")

def sv(v):  # v1 座標 → 這個角色（高度縮放）
    return Vector((v[0], v[1], v[2] * HZ))

def key(f, body=(0, 0, 0), tilt=0, chest=0, head=None, fistR=None, fistL=None, fistR_world=None,
        footL=(0.15, -0.28, 0.0), footR=(-0.16, 0.30, 0.0), fist_scale=1.0, fore_stretch=1.0, spine=0):
    sc.frame_set(f)
    BODY.location = body
    BODY.rotation_euler = (math.radians(tilt), 0, 0)
    BODY.keyframe_insert("location", frame=f)
    BODY.keyframe_insert("rotation_euler", frame=f)
    cs = P.get("chest_sign", 1)
    pb["J_Bip_C_Chest"].rotation_euler = (0, math.radians(chest * cs * 0.6), 0)
    pb["J_Bip_C_UpperChest"].rotation_euler = (0, math.radians(chest * cs * 0.4), 0)
    pb["J_Bip_C_Spine"].rotation_euler = (math.radians(spine), math.radians(chest * cs * 0.3), 0)
    pb["J_Bip_C_Head"].rotation_euler = (0, math.radians((-chest * 0.35 if head is None else head) * cs), 0)
    pb["J_Bip_R_Hand"].scale = (fist_scale,) * 3
    pb["J_Bip_R_LowerArm"].scale = (1, fore_stretch, 1)
    for b, pr in (("J_Bip_C_Chest", "rotation_euler"), ("J_Bip_C_UpperChest", "rotation_euler"),
                  ("J_Bip_C_Spine", "rotation_euler"), ("J_Bip_C_Head", "rotation_euler"),
                  ("J_Bip_R_Hand", "scale"), ("J_Bip_R_LowerArm", "scale")):
        pb[b].keyframe_insert(pr, frame=f)
    M = body_matrix(Vector(body), tilt)
    fist = {"R": fistR_world if fistR_world is not None else M @ sv(fistR), "L": M @ sv(fistL)}
    for s_ in "RL":
        sho = M @ sv(((-0.19 if s_ == "R" else 0.19), 0.0, 1.49))
        d = (fist[s_] - sho).normalized()
        T[f"wrist{s_}"].location = fist[s_] - d * HAND_LEN * (fist_scale if s_ == "R" else 1.0)
        up = Vector((0, 0, 1)) if s_ == "R" else Vector((0, 0, -1))
        xb = (up - d * up.dot(d)).normalized()
        zb = xb.cross(d)
        R = Matrix((xb, d, zb)).transposed()
        HROT[s_].rotation_euler = R.to_euler()
        HROT[s_].keyframe_insert("rotation_euler", frame=f)
    T["poleR"].location = M @ sv((-0.8, 0.5, 0.9))
    T["poleL"].location = M @ sv((0.8, 0.3, 0.9))
    for s, ft in (("R", footR), ("L", footL)):
        T[f"foot{s}"].location = Vector((ft[0], ft[1], ANK[s].z))
        T[f"knee{s}"].location = Vector(ft) + Vector(((-0.2 if s == "R" else 0.2), -1.0, 0.5))
    for k in T:
        T[k].keyframe_insert("location", frame=f)

GR = (-0.13, -0.30, 1.32)
GL = (0.12, -0.40, 1.38)
key(1, fistR=GR, fistL=GL)
key(5, body=(0, 0, -0.025), fistR=GR, fistL=GL)
key(9, fistR=GR, fistL=GL)
key(15, body=(0.03, 0.16, -0.12), tilt=-10, chest=-55, fistR=(-0.24, 0.16, 1.05), fistL=(0.10, -0.55, 1.40))
key(18, body=(0.03, 0.19, -0.13), tilt=-11, chest=-60, fistR=(-0.25, 0.19, 1.03), fistL=(0.10, -0.56, 1.41))
key(19, body=(-0.02, -0.30, -0.12), tilt=6, chest=5,
    fistR_world=body_matrix(Vector((-0.02, -0.30, -0.12)), 6) @ sv((-0.20, -0.45, 1.30)) * 0.4 + FIST_END * 0.6,
    fistL=(0.13, -0.20, 1.30), footL=(0.15, -0.55, 0), fore_stretch=1.25, fist_scale=1.15)
FS = P.get("fist_scale", 1.7)
key(20, body=(-0.03, -0.50, -0.15), tilt=12, chest=42, fistR_world=FIST_END, fistL=(0.13, -0.08, 1.26),
    footL=(0.15, -0.62, 0), footR=(-0.16, 0.10, 0), fist_scale=FS)
key(22, body=(-0.03, -0.53, -0.16), tilt=13, chest=45, fistR_world=FIST_END + Vector((0, 0.02, 0)),
    fistL=(0.13, -0.08, 1.26), footL=(0.15, -0.62, 0), footR=(-0.16, 0.10, 0), fist_scale=FS)
key(34, body=(-0.03, -0.48, -0.15), tilt=11, chest=40, fistR_world=FIST_END + Vector((0, 0.08, -0.02)),
    fistL=(0.13, -0.10, 1.27), footL=(0.15, -0.62, 0), footR=(-0.16, 0.10, 0), fist_scale=FS * 0.97)
# 表情：架勢瞪眼 → 蓄力咬牙 → 出拳吼
look(1, 0.8); look(9, 0.8); look(15, 0.5); look(18, 0.6); look(19, 1.0); look(34, 1.0)
# 兇：怒眉壓低＋怒眼；蓄力咬牙露齒；出拳大吼（嘴張大＋怒眉怒眼，不用 ALL_Angry 免得嘴型打架）
expr(1, BRW_Angry=1, EYE_Angry=0.8, EYE_Close=0.15, MTH_Angry=0.7)
expr(9, BRW_Angry=1, EYE_Angry=0.8, EYE_Close=0.15, MTH_Angry=0.7)
expr(15, BRW_Angry=1, EYE_Angry=1, EYE_Close=0.2, MTH_Angry=1, MTH_E=0.6)
expr(18, BRW_Angry=1, EYE_Angry=1, EYE_Close=0.25, MTH_Angry=1, MTH_E=0.7)
YELL = P.get("yell", {"BRW_Angry": 1, "EYE_Angry": 1, "EYE_Close": 0.3, "MTH_Angry": 1, "MTH_A": 0.45, "HA_Fung1": 0.6})
expr(19, **YELL)
expr(34, **YELL)
for o in [BODY] + list(T.values()) + list(HROT.values()):
    ad = o.animation_data
    if ad and ad.action:
        for fc in getattr(ad.action, "fcurves", []):
            for kp in fc.keyframe_points:
                if kp.co[0] in (19, 20):
                    kp.interpolation = "LINEAR"

# ---------- 渲染 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng
        break
    except TypeError:
        pass
try:
    sc.eevee.taa_render_samples = P.get("samples", 8)
except Exception:
    pass
r.resolution_x, r.resolution_y = P.get("w", 640), P.get("h", 352)
r.resolution_percentage = 100
try:
    sc.view_settings.view_transform = "Standard"
except TypeError:
    pass
r.image_settings.file_format = "PNG"
f0, f1 = P.get("frames", [1, 34])
sc.frame_start, sc.frame_end = f0, f1
if P.get("debug"):
    exec(open(P["debug"]).read())
    raise SystemExit
for fr in P.get("only", range(f0, f1 + 1)):
    sc.frame_set(fr)
    r.filepath = os.path.join(OUT, f"f{fr:03d}.png")
    bpy.ops.render.render(write_still=True)
    print("frame", fr, flush=True)
if lv:
    lv.done("渲染完成")
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "punch_vrm.blend"))
