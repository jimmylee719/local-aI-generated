"""Blender 假人姿勢導引：用膠囊假人擺出一連串姿勢，鏡頭固定，每個姿勢輸出
深度圖（近白遠黑，給 Z-Image ControlNet）＋ OpenPose 骨架圖，鏡頭遠近和角度每張都一致。
（2026-12-17 為動漫打鬥寫；解決「逐格動畫」關鍵格之間鏡頭距離、朝向亂跳的問題。）

用法：
  /Applications/Blender.app/Contents/MacOS/Blender -b -P pose_proxy.py -- poses.json 輸出資料夾
poses.json：
{"w": 1280, "h": 720, "lens": 16, "dutch": 12,
 "cam": [0, -1.7, 0.95], "target": [0, 0, 1.05], "near": 0.4, "far": 3.5, "ground": true,
 "poses": [{"name": "p01",
            "pelvis": [0, 0, 0.92], "yaw": 0, "lean": 5,        # 骨盆位置；上身左右轉（度，正＝右肩往前）、前傾（度）
            "r_up": [-0.2,-0.4,-0.85], "r_lo": [0.1,-0.5,0.85],  # 右上臂、右前臂方向（世界座標，會自動正規化）
            "l_up": [...], "l_lo": [...],
            "r_th": [...], "r_sh": [...], "l_th": [...], "l_sh": [...],  # 大腿、小腿方向
            "head": [0,0,1], "cam_push": 0.0}]}                  # 頭的方向；鏡頭往前推（公尺）
座標：角色面向 -Y（朝鏡頭），角色的右邊在 -X（畫面左邊），Z 朝上。
輸出：<name>_depth.png、<name>_pose.png、<name>_joints.json
"""
import bpy, json, math, os, sys
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
C = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
W, H = C.get("w", 1280), C.get("h", 720)

# 比例（約 1.6 公尺的動漫少女，拳頭稍微誇張）
L = dict(spine=0.50, neck=0.08, head=0.22, sho=0.17, hip=0.10, up=0.27, lo=0.25, th=0.42, sh=0.41)
R = dict(torso=0.12, pelvis=0.11, head=0.11, up=0.045, lo=0.04, fist=0.065, th=0.065, sh=0.05, foot=0.05)


def unit(v):
    v = Vector(v)
    return v.normalized() if v.length else Vector((0, 0, -1))


def joints(p):
    pel = Vector(p["pelvis"])
    rot = Matrix.Rotation(math.radians(-p.get("yaw", 0)), 4, "Z") @ Matrix.Rotation(math.radians(p.get("lean", 0)), 4, "X")
    # 前傾：繞 X 軸往 -Y（鏡頭）倒；yaw 正＝右肩（-X）往前（-Y）
    up = (rot @ Vector((0, 0, 1, 0))).xyz.normalized()
    side = (rot @ Vector((1, 0, 0, 0))).xyz.normalized()     # 指向角色左邊（+X）
    neck = pel + up * L["spine"]
    head_dir = unit(p.get("head", up))
    J = {"pelvis": pel, "neck": neck, "head": neck + up * L["neck"] + head_dir * L["head"] * 0.5,
         "r_sho": neck - side * L["sho"] - up * 0.03, "l_sho": neck + side * L["sho"] - up * 0.03,
         "r_hip": pel - side * L["hip"], "l_hip": pel + side * L["hip"]}
    for s in "rl":
        if p.get(s + "_aim"):   # 手臂直直瞄準鏡頭（0–1：1＝完全伸直對準鏡頭）
            cam = Vector(cam_obj.location)
            d = (cam - J[s + "_sho"]).normalized()
            k = p[s + "_aim"]
            p = dict(p)
            p[s + "_up"] = list(d * k + unit(p[s + "_up"]) * (1 - k))
            p[s + "_lo"] = list(d * k + unit(p[s + "_lo"]) * (1 - k))
        J[s + "_elb"] = J[s + "_sho"] + unit(p[s + "_up"]) * L["up"]
        J[s + "_wri"] = J[s + "_elb"] + unit(p[s + "_lo"]) * L["lo"]
        J[s + "_kne"] = J[s + "_hip"] + unit(p[s + "_th"]) * L["th"]
        J[s + "_ank"] = J[s + "_kne"] + unit(p[s + "_sh"]) * L["sh"]
    return J


def capsule(a, b, r, name):
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=max(d.length, 1e-3), location=(a + b) / 2, vertices=24)
    o = bpy.context.object
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    o.name = name
    for c in (a, b):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=c, segments=24, ring_count=12)
    return o


def sphere(c, r):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=c, segments=32, ring_count=16)


# 場景
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 4
sc.cycles.use_denoising = False
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "BW"
sc.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)

# 深度材質：自發光＝離鏡頭越近越白
mat = bpy.data.materials.new("depth")
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
cam_data = nt.nodes.new("ShaderNodeCameraData")
mr = nt.nodes.new("ShaderNodeMapRange")
mr.inputs["From Min"].default_value = C.get("near", 0.4)
mr.inputs["From Max"].default_value = C.get("far", 3.5)
mr.inputs["To Min"].default_value = 1.0
mr.inputs["To Max"].default_value = 0.05
em = nt.nodes.new("ShaderNodeEmission")
out = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(cam_data.outputs["View Distance"], mr.inputs["Value"])
nt.links.new(mr.outputs["Result"], em.inputs["Color"])
nt.links.new(em.outputs[0], out.inputs["Surface"])

cam_obj = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam_obj)
sc.camera = cam_obj
cam_obj.data.lens = C.get("lens", 16)
cam_obj.data.clip_start = 0.05


def place_camera(push):
    pos = Vector(C.get("cam", [0, -1.7, 0.95]))
    tgt = Vector(C.get("target", [0, 0, 1.05]))
    fwd = (tgt - pos).normalized()
    pos = pos + fwd * push
    cam_obj.location = pos
    q = fwd.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = (q.to_matrix().to_4x4() @ Matrix.Rotation(math.radians(C.get("dutch", 0)), 4, "Z")).to_euler()


def bone_lines(J):
    # OpenPose COCO-18 順序
    order = ["head", "neck", "r_sho", "r_elb", "r_wri", "l_sho", "l_elb", "l_wri",
             "r_hip", "r_kne", "r_ank", "l_hip", "l_kne", "l_ank"]
    from bpy_extras.object_utils import world_to_camera_view
    pts = {}
    for k in order:
        v = world_to_camera_view(sc, cam_obj, J[k])
        pts[k] = [v.x * W, (1 - v.y) * H, v.z]
    return pts


for p in C["poses"]:
    for o in list(sc.objects):
        if o.type == "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    place_camera(p.get("cam_push", 0.0))
    J = joints(p)
    capsule(J["pelvis"], J["neck"], R["torso"], "torso")
    sphere(J["pelvis"], R["pelvis"])
    sphere(J["head"], R["head"])
    capsule(J["neck"], J["head"], 0.04, "neck")
    for s in "rl":
        capsule(J[s + "_sho"], J[s + "_elb"], R["up"], s + "up")
        capsule(J[s + "_elb"], J[s + "_wri"], R["lo"], s + "lo")
        sphere(J[s + "_wri"], R["fist"])
        capsule(J[s + "_hip"], J[s + "_kne"], R["th"], s + "th")
        capsule(J[s + "_kne"], J[s + "_ank"], R["sh"], s + "sh")
        sphere(J[s + "_ank"] + Vector((0, -0.06, -0.02)), R["foot"])
    if C.get("ground", True):
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 8, 0))
    for o in sc.objects:
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(mat)
    sc.render.filepath = os.path.join(OUT, p["name"] + "_depth.png")
    bpy.ops.render.render(write_still=True)
    json.dump(bone_lines(J), open(os.path.join(OUT, p["name"] + "_joints.json"), "w"))
    print("pose", p["name"], "done")
