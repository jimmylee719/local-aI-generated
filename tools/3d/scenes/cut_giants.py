"""把每位選手單獨算成去背圖（正交鏡頭），給「站在一起」的真實比例對照圖用。
用法：~/ai-studio/tools/3d/blender -b --factory-startup -noaudio -P cut_giants.py -- 選手 輸出資料夾；出 <選手>.png 和 <選手>.json（top、ground：圖上最高點和地面的比例，h：高度（公尺））"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import craft_giants as G  # noqa: E402
import craft_people as P  # noqa: E402
import world_cmp_giants as W  # noqa: E402

# 選手：(圖要多寬, 多高, 高度方向起點) 模型座標；az＝鏡頭方位；u＝模型一單位幾公尺
F = dict(human=(1.4, 1.9, 0, 35, 1), giraffe=(6.4, 6.2, 0, 12, 1), titan=(40, 10, 0, 8, 1), girl=(9, 13.4, 0, 40, 1), tripod=(34, 32.5, 0, 35, 1), colossus=(26, 36, 6.2, 110, 1), whale=(14, 35, 0, 40, 1),
         liberty=(60, 96, 0, 62, 1), redwood=(34, 120, 0, 40, 1), burj=(190, 860, 0, -70, 1), everest=(20, 9.4, 0, 215, 1000), olympus=(1100, 60, -30, -90, 1000), micro=(1.3, 1.9, 0, 45, 21660))
who, out = sys.argv[sys.argv.index("--") + 1:][:2]
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
w, h, z0, az, u = F[who]
az = math.radians(az)
R = max(w, h) * 3
cam.data.type, cam.data.ortho_scale = "ORTHO", max(w, h)
cam.location = (R * math.cos(az), R * math.sin(az), z0 + h / 2)
cam.rotation_euler = (math.pi / 2, 0, az + math.pi / 2)
cam.data.clip_start, cam.data.clip_end = R * .01, R * 4
if who == "human":
    P.person(G.flat("c", (.10, .28, .62), .7), G.flat("s", (.62, .38, .26), .6), 0, 2)
else:
    c = W.ST[who]
    a = getattr(__import__(c["m"]), c["c"])()
    bpy.context.view_layer.update()
    a.update(getattr(a, "tstill", 2.6))
for o in bpy.data.objects:                                                                  # 模型自帶的霧和煙拿掉
    if o.name.startswith(("puff", "dust", "print", "range", "part_smoke")):
        o.hide_render = True
for m in bpy.data.materials:
    if m.use_nodes:
        for n in m.node_tree.nodes:
            if n.type == "CAMERA":                                                          # 正交鏡頭離很遠，距離霧會把主角洗白
                for l in list(n.outputs["View Distance"].links):
                    s = l.to_socket
                    m.node_tree.links.remove(l)
                    s.default_value = 0.
wd = bpy.data.worlds.new("w")
sc.world = wd
wd.use_nodes = True
b = next(n for n in wd.node_tree.nodes if n.type == "BACKGROUND")
b.inputs[0].default_value, b.inputs[1].default_value = (.55, .68, .90, 1), .75
for d, e, col in (((math.cos(az + .7), math.sin(az + .7), .75), 5.0, (1, .92, .80)), ((math.cos(az - 2.2), math.sin(az - 2.2), .5), 3.5, (.75, .86, 1.))):
    l = bpy.data.lights.new("s", "SUN")
    l.energy, l.color, l.angle = e, col, .02
    o = bpy.data.objects.new("s", l)
    sc.collection.objects.link(o)
    o.rotation_euler = Vector(d).to_track_quat("Z", "Y").to_euler()
r = sc.render
r.engine, r.film_transparent = "BLENDER_EEVEE", True
sc.eevee.taa_render_samples = 48
k = (7000 if who == "olympus" else 1500) / max(w, h)
r.resolution_x, r.resolution_y = int(w * k), int(h * k)
r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGBA"
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = next((i.identifier for i in type(sc.view_settings).bl_rna.properties["look"].enum_items if "Medium High" in i.identifier), sc.view_settings.look)
r.filepath = os.path.join(out, who + ".png")
os.makedirs(out, exist_ok=True)
bpy.ops.render.render(write_still=True)
json.dump(dict(m_per_px=u / k, z0=z0 * u), open(os.path.join(out, who + ".json"), "w"))
print("DONE cut", who)
