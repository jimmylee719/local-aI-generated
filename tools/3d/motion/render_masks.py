"""把動作渲成側面剪影（正交相機、頭朝右、透明背景），N 個相位平均取在一個循環內。
用法：Blender -b ... file.blend -P render_masks.py -- 動作名 相位數 輸出資料夾 [起始格 結束格]
結束格 = 循環的最後一格（若最後一格等於第一格，給倒數第二格+1 的意思：循環長度 = end-start）"""
import bpy, sys, os, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
ACT, N, OUT = a[0], int(a[1]), a[2]; os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene; arm = bpy.data.objects["Armature"]
act = bpy.data.actions[ACT]; arm.animation_data.action = act; arm.animation_data.action_slot = act.slots[0]
s, e = (int(a[3]), int(a[4])) if len(a) > 4 else (int(act.frame_range[0]), int(act.frame_range[1]))
for o in bpy.data.objects:
    if o.name.startswith("FurShell_"): o.hide_render = True
for eng in ("BLENDER_WORKBENCH",):
    sc.render.engine = eng
sc.display.shading.light = "FLAT"; sc.display.shading.color_type = "SINGLE"; sc.display.shading.single_color = (1, 1, 1)
sc.render.film_transparent = True
im = sc.render.image_settings
if hasattr(im, "media_type"): im.media_type = "IMAGE"
im.file_format = "PNG"; im.color_mode = "RGBA"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 800, 600, 100
cam = bpy.data.objects.new("mcam", bpy.data.cameras.new("mcam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = 0.9
EL = math.radians(float(os.environ.get("ELEV", "0")))      # 相機俯角：參考影片是從略高處拍的，遠側腳在畫面上較高
cam.location = (-3 * math.cos(EL), -0.05, 0.08 + 3 * math.sin(EL)); cam.rotation_euler = (math.radians(90) - EL, 0, math.radians(-90))   # 從 -X 看向 +X：頭（-Y）在畫面右邊
L = e - s
for i in range(N):
    f = s + L * i / N
    sc.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
    sc.render.filepath = os.path.join(OUT, f"p{i:02d}.png"); bpy.ops.render.render(write_still=True)
print("MASKS", ACT, s, e, N, OUT)
