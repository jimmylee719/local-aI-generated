#!/usr/bin/env python3
"""Blender 鏡頭腳本：一個 JSON 描述「主體、攝影機運動、燈光風格」，背景渲染成 MP4（全部本機、不開 Blender 視窗）。

需要：Blender 4.2 以上（實測 5.3.1，從 blender.org 安裝；不在預設位置就設環境變數 BLENDER_APP）、ffmpeg。
用法（系統 python3 就能跑，不需要其他套件）：
  python3 -I ~/ai-studio/tools/3d/blender_shot.py shot.json            # 正式渲染
  python3 -I ~/ai-studio/tools/3d/blender_shot.py shot.json --still 1  # 只渲染第 1 格看構圖（存 PNG）

shot.json 範例：
{
  "out": "videos/blender/perfume_turntable.mp4",   # 相對路徑＝放在 AI_OUTPUT（預設 ~/Desktop/AI素材）底下
  "seconds": 6, "fps": 24, "w": 1920, "h": 1080,
  "engine": "cycles",            # cycles＝寫實（慢）；eevee＝快
  "samples": 96,                 # cycles 取樣數（有降噪，64–128 就夠）
  "subject": {"builtin": "perfume"},          # 或 {"model": "/路徑/物件.glb"}（.glb/.gltf/.obj/.fbx）
                                 # 有骨架動作的模型可加 "action": "walk"（循環播放）、"action_speed": 1.0；
                                 # 模型背對鏡頭加 "yaw": 180（度，先轉好再開始運鏡）
                                 # 不知道有哪些動作：blender_shot.py --actions 物件.glb
  "move": "turntable",           # turntable 物件自轉｜orbit 攝影機繞｜push 慢慢推近｜crane 由低升高
  "degrees": 360,                # turntable/orbit 轉幾度（360＝可無縫循環）
  "light": "studio",             # studio 白棚｜warm 暖色｜night 冷色暗調｜sunset 夕陽
  "backdrop": [0.82, 0.80, 0.78],# 無接縫背景牆顏色（RGB 0–1）；"none" 則只有地板陰影
  "lens": 70, "elev": 12,        # 鏡頭焦段 mm、攝影機仰角（度）
  "fit": 1.0,                    # 直式（h > w）取景鬆緊：大於 1 拉遠、小於 1 拉近
  "live": {"title": "標題", "prompt": "這一段要做什麼、用了哪些參數"}   # 選用：送到控制台「即時監看」（會自動錄影）
}
直式 9:16（例如 "w": 1080, "h": 1920）會依「寬度是窄邊」重新算攝影機距離，整個主體都在畫面裡。

流程：系統 python3 讀 JSON → 呼叫 Blender -b 執行本檔（在 Blender 裡建場景、渲染 PNG 序列）→ ffmpeg x264 medium crf18 合成 MP4。
先渲成 PNG 再合成，中途當掉也不會整支壞掉；重跑時已存在的格子會跳過。
"""
import json
import math
import os
import subprocess
import sys

BLENDER = os.environ.get("BLENDER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender"))   # 排隊用的替身：全機一次只跑一個

try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False


# ───────────────────────── 系統 python3 這一側 ─────────────────────────
def launcher():
    import argparse
    import shutil
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--still", type=int, help="只渲染這一格，存成 PNG 看構圖")
    ap.add_argument("--actions", action="store_true", help="spec 改給模型檔，列出裡面的動作名稱與長度（JSON）")
    a = ap.parse_args()
    if a.actions:
        r = subprocess.run([BLENDER, "-b", "--factory-startup", "-noaudio", "-P", os.path.abspath(__file__), "--",
                            "--actions", os.path.abspath(os.path.expanduser(a.spec))], capture_output=True, text=True)
        line = next((x for x in r.stdout.splitlines() if x.startswith("ACTIONS ")), None)
        if not line:
            sys.exit("讀不到動作：" + (r.stderr or r.stdout)[-500:])
        print(line[len("ACTIONS "):])
        return
    spec = json.load(open(a.spec))
    root = os.path.expanduser(os.environ.get("AI_OUTPUT", "~/Desktop/AI素材"))
    out = os.path.expanduser(spec.get("out", "videos/blender/shot.mp4"))
    if not os.path.isabs(out):  # 相對路徑放在成品根目錄（AI_OUTPUT，預設 ~/Desktop/AI素材）底下
        out = os.path.join(root, out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    frames_dir = os.path.splitext(out)[0] + "_frames"
    os.makedirs(frames_dir, exist_ok=True)
    spec["_frames_dir"] = frames_dir
    spec["_still"] = a.still
    spec["_still_out"] = os.path.splitext(out)[0] + f"_still{a.still or 0:04d}.png"
    tmp = os.path.join(frames_dir, "_spec.json")
    json.dump(spec, open(tmp, "w"), ensure_ascii=False)
    t0 = time.time()
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "-noaudio", "-P", os.path.abspath(__file__), "--", tmp])
    if r.returncode != 0:
        sys.exit(f"Blender 失敗（rc={r.returncode}）")
    if a.still:
        print(f"構圖圖：{spec['_still_out']}（{time.time() - t0:.0f} 秒）")
        return
    fps = int(spec.get("fps", 24))
    ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(frames_dir, "f_%04d.png"),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out],
                   check=True)
    print(f"完成：{out}（共 {time.time() - t0:.0f} 秒；PNG 序列留在 {frames_dir}）")


# ───────────────────────── Blender 裡這一側 ─────────────────────────
def blender_main():
    import bpy
    from mathutils import Vector

    argv = sys.argv[sys.argv.index("--") + 1:]
    if argv[0] == "--actions":  # 只列動作
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.context.scene.render.fps = 24
        bpy.ops.import_scene.gltf(filepath=argv[1])
        print("ACTIONS " + json.dumps({a.name: {"frames_24fps": round(a.frame_range[1] - a.frame_range[0])} for a in bpy.data.actions},
                                      ensure_ascii=False))
        return
    spec = json.load(open(argv[0]))
    sc = bpy.context.scene
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)

    fps = int(spec.get("fps", 24))
    n = max(1, round(float(spec.get("seconds", 6)) * fps))
    sc.render.fps = fps
    sc.frame_start, sc.frame_end = 1, n
    sc.render.resolution_x, sc.render.resolution_y = int(spec.get("w", 1920)), int(spec.get("h", 1080))
    sc.render.resolution_percentage = 100

    # ---- 材質小工具（節點用 type 找，不用名字）----
    def principled(name, color, rough=0.5, metal=0.0, trans=0.0, ior=1.45, coat=0.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = next(nd for nd in m.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
        vals = {"Base Color": (*color, 1), "Roughness": rough, "Metallic": metal, "IOR": ior,
                "Transmission Weight": trans, "Coat Weight": coat}
        for k, v in vals.items():
            if k in b.inputs:
                b.inputs[k].default_value = v
        return m

    def smooth(ob):
        for p in ob.data.polygons:
            p.use_smooth = True

    def bevel(ob, w, seg=6):
        md = ob.modifiers.new("bevel", "BEVEL")
        md.width, md.segments = w, seg
        md.limit_method = "ANGLE"

    root = bpy.data.objects.new("subject_root", None)
    sc.collection.objects.link(root)

    # ---- 主體 ----
    sub = spec.get("subject", {"builtin": "perfume"})
    if "model" in sub:
        path = os.path.expanduser(sub["model"])
        ext = os.path.splitext(path)[1].lower()
        before = set(bpy.data.objects)
        if ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        elif ext == ".obj":
            bpy.ops.wm.obj_import(filepath=path)
        elif ext == ".fbx":
            bpy.ops.import_scene.fbx(filepath=path)
        else:
            raise SystemExit(f"不支援的模型格式：{ext}")
        new = [o for o in bpy.data.objects if o not in before]
        meshes = [o for o in new if o.type == "MESH" and not any(c.name == "glTF_not_exported" for c in o.users_collection)]  # glTF 匯入會多帶骨頭顯示球（放在 glTF_not_exported），不算尺寸
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        size = max(hi - lo) or 1.0
        s = float(sub.get("height", 1.0)) / size
        holder = bpy.data.objects.new("model_holder", None)
        sc.collection.objects.link(holder)
        for o in new:
            if o.parent is None:
                o.parent = holder
        holder.scale = (s, s, s)
        holder.location = (-(lo.x + hi.x) / 2 * s, -(lo.y + hi.y) / 2 * s, -lo.z * s)
        turner = bpy.data.objects.new("model_yaw", None)   # 模型背對鏡頭時轉正；和自轉動畫分開
        sc.collection.objects.link(turner)
        holder.parent = turner
        turner.rotation_euler = (0, 0, math.radians(float(sub.get("yaw", 0))))
        turner.parent = root
        top = (hi.z - lo.z) * s
        width = max(hi.x - lo.x, hi.y - lo.y) * s
        act = sub.get("action")
        if act:  # 指定動作：清掉匯入時帶的動作軌，用 NLA 循環播放到影片結束
            A = bpy.data.actions.get(act)
            if not A:
                raise SystemExit(f"模型裡沒有動作「{act}」；有：{', '.join(a.name for a in bpy.data.actions)}")
            speed = max(0.1, float(sub.get("action_speed", 1.0)))
            ln = max(1.0, A.frame_range[1] - A.frame_range[0])
            arms = [o for o in new if o.animation_data]
            if not arms:
                raise SystemExit("這個模型沒有骨架動作，不能指定 action")
            for o in arms:
                ad = o.animation_data
                for t in list(ad.nla_tracks):
                    ad.nla_tracks.remove(t)
                ad.action = None
                strip = ad.nla_tracks.new().strips.new(act, 1, A)
                try:
                    if getattr(A, "slots", None) and len(A.slots):
                        strip.action_slot = A.slots[0]
                except (AttributeError, TypeError):
                    pass
                strip.scale = 1.0 / speed
                strip.repeat = n / (ln / speed) + 1
    else:
        kind = sub.get("builtin", "perfume")
        if kind == "perfume":
            glass = principled("glass", (0.97, 0.98, 1.0), rough=0.02, trans=1.0, ior=1.47)
            liquid = principled("liquid", tuple(sub.get("liquid", (0.9, 0.42, 0.08))), rough=0.0, trans=1.0, ior=1.36)
            gold = principled("gold", (1.0, 0.77, 0.42), rough=0.18, metal=1.0)
            bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.36))
            body = bpy.context.object
            body.scale = (0.62, 0.30, 0.72)
            bevel(body, 0.09, 8)
            body.data.materials.append(glass)
            bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.31))
            liq = bpy.context.object
            liq.scale = (0.54, 0.22, 0.55)
            bevel(liq, 0.06, 6)
            liq.data.materials.append(liquid)
            bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.07, depth=0.10, location=(0, 0, 0.77))
            neck = bpy.context.object
            neck.data.materials.append(glass)
            bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.16, depth=0.24, location=(0, 0, 0.93))
            cap = bpy.context.object
            bevel(cap, 0.025, 5)
            cap.data.materials.append(gold)
            parts = [body, liq, neck, cap]
            top, width = 1.05, 0.62
        elif kind == "mug":
            ceramic = principled("ceramic", tuple(sub.get("color", (0.85, 0.35, 0.25))), rough=0.25, coat=0.6)
            bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.32, depth=0.75, location=(0, 0, 0.375))
            cup = bpy.context.object
            import bmesh
            bmc = bmesh.new()
            bmc.from_mesh(cup.data)
            bmesh.ops.delete(bmc, geom=[f for f in bmc.faces if f.normal.z > 0.9], context="FACES")  # 挖開杯口
            bmc.to_mesh(cup.data)
            bmc.free()
            md = cup.modifiers.new("solid", "SOLIDIFY")
            md.thickness = 0.03
            bevel(cup, 0.02, 4)
            cup.data.materials.append(ceramic)
            bpy.ops.mesh.primitive_torus_add(major_radius=0.17, minor_radius=0.04, location=(0.34, 0, 0.40), rotation=(math.pi / 2, 0, 0))
            handle = bpy.context.object
            handle.data.materials.append(ceramic)
            parts = [cup, handle]
            top, width = 0.75, 0.85
        else:  # monkey
            bpy.ops.mesh.primitive_monkey_add(location=(0, 0, 0.5))
            mk = bpy.context.object
            mk.modifiers.new("sub", "SUBSURF").levels = 2
            mk.data.materials.append(principled("orange", (0.9, 0.4, 0.1), rough=0.35))
            parts = [mk]
            top, width = 1.0, 1.0
        for p in parts:
            smooth(p)
            p.parent = root

    # ---- 展示台 ----
    if spec.get("pedestal", True):
        bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=max(0.55, width * 0.85), depth=0.08, location=(0, 0, -0.04))
        ped = bpy.context.object
        bevel(ped, 0.015, 4)
        smooth(ped)
        ped.data.materials.append(principled("pedestal", tuple(spec.get("pedestal_color", (0.92, 0.91, 0.89))), rough=0.35))
        ped.parent = root

    # ---- 無接縫背景（地板接一段圓弧再接牆）----
    stage = bpy.data.objects.new("stage", None)  # 背景牆掛在這裡；攝影機繞圈時跟著轉，永遠在主體後面
    sc.collection.objects.link(stage)
    bd = spec.get("backdrop", [0.82, 0.80, 0.78])
    if bd != "none":
        import bmesh
        me = bpy.data.meshes.new("cyc")
        bm = bmesh.new()
        prof = [(y, -0.08) for y in (-8.0, 0.0, 2.0)]
        r = 2.5
        for i in range(1, 17):
            a = i / 16 * math.pi / 2
            prof.append((2.0 + math.sin(a) * r, -0.08 + r - math.cos(a) * r))
        prof.append((2.0 + r, 8.0))
        rows = [[bm.verts.new((x, y, z)) for (y, z) in prof] for x in (-12.0, 12.0)]
        for i in range(len(prof) - 1):
            bm.faces.new((rows[0][i], rows[1][i], rows[1][i + 1], rows[0][i + 1]))
        bm.to_mesh(me)
        bm.free()
        cyc = bpy.data.objects.new("backdrop", me)
        sc.collection.objects.link(cyc)
        smooth(cyc)
        cyc.data.materials.append(principled("backdrop", tuple(bd), rough=0.8))
        cyc.parent = stage
    else:
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.08))
        fl = bpy.context.object
        fl.is_shadow_catcher = True

    # ---- 燈光風格 ----
    styles = {
        "studio": dict(world=(0.6, 0.6, 0.62), strength=0.15, key=(1.0, 0.98, 0.95), rim=(0.9, 0.95, 1.0), kp=900, rp=700, fp=250),
        "warm": dict(world=(0.6, 0.45, 0.3), strength=0.3, key=(1.0, 0.82, 0.6), rim=(1.0, 0.7, 0.45), kp=850, rp=600, fp=180),
        "night": dict(world=(0.05, 0.07, 0.12), strength=0.4, key=(0.7, 0.8, 1.0), rim=(0.4, 0.6, 1.0), kp=500, rp=900, fp=60),
        "sunset": dict(world=(0.9, 0.55, 0.35), strength=0.25, key=(1.0, 0.6, 0.35), rim=(1.0, 0.45, 0.6), kp=800, rp=800, fp=120),
    }
    L = styles.get(spec.get("light", "studio"), styles["studio"])
    w = bpy.data.worlds.new("world")
    w.use_nodes = True
    bgn = next(nd for nd in w.node_tree.nodes if nd.type == "BACKGROUND")
    bgn.inputs["Color"].default_value = (*L["world"], 1)
    bgn.inputs["Strength"].default_value = L["strength"]
    sc.world = w

    def area(name, loc, color, power, size, sx=None):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy, ld.color = power, color
        if sx:
            ld.shape, ld.size, ld.size_y = "RECTANGLE", sx, size
        else:
            ld.size = size
        ob = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(ob)
        ob.location = loc
        d = Vector((0, 0, top * 0.45)) - ob.location
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        return ob

    area("key", (-2.2, -2.0, 2.6), L["key"], L["kp"], 2.2)             # 主光：左前上方大柔光箱
    area("rim", (1.8, 1.6, 1.8), L["rim"], L["rp"], 2.4, 0.5)            # 輪廓光：右後方長條燈（玻璃邊緣亮線）
    area("fill", (2.6, -1.8, 0.9), (1, 1, 1), L["fp"], 3.0)             # 補光：右前低處

    # ---- 攝影機與運動 ----
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = float(spec.get("lens", 70))
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    aim = bpy.data.objects.new("aim", None)
    sc.collection.objects.link(aim)
    aim.location = (0, 0, top * 0.45)
    tr = cam.constraints.new("TRACK_TO")
    tr.target, tr.track_axis, tr.up_axis = aim, "TRACK_NEGATIVE_Z", "UP_Y"
    rx, ry = sc.render.resolution_x, sc.render.resolution_y
    if rx >= ry:  # 橫式：sensor_width 套在寬度上
        fov_v = 2 * math.atan(cam_d.sensor_width * ry / rx / 2 / cam_d.lens)
        dist = (max(top, width * 0.9) * 1.55) / (2 * math.tan(fov_v / 2))
    else:  # 直式：sensor_width 套在高度上，寬度才是窄邊；兩邊都要放得下
        fov_v = 2 * math.atan(cam_d.sensor_width / 2 / cam_d.lens)
        fov_h = 2 * math.atan(cam_d.sensor_width * rx / ry / 2 / cam_d.lens)
        dist = max(top * 1.35 / (2 * math.tan(fov_v / 2)), width * 1.15 / (2 * math.tan(fov_h / 2)))
        dist *= float(spec.get("fit", 1.0))
    dist = float(spec.get("distance", 0)) or dist
    elev = math.radians(float(spec.get("elev", 12)))
    move = spec.get("move", "turntable")
    deg = float(spec.get("degrees", 360))

    def cam_at(az, d, el):
        return Vector((math.sin(az) * d * math.cos(el), -math.cos(az) * d * math.cos(el), top * 0.45 + d * math.sin(el)))

    cam.location = cam_at(0, dist, elev)
    if move == "turntable":
        root.rotation_euler = (0, 0, 0)
        root.keyframe_insert("rotation_euler", index=2, frame=1)
        root.rotation_euler = (0, 0, math.radians(deg))
        root.keyframe_insert("rotation_euler", index=2, frame=n + 1)  # 第 n+1 格回到原點 → 360 度可無縫循環
    else:
        steps = 24
        for i in range(steps + 1):
            t = i / steps
            f = 1 + t * (n - 1)
            if move == "orbit":
                cam.location = cam_at(math.radians(deg) * t, dist, elev)
                stage.rotation_euler = (0, 0, math.radians(deg) * t)
                stage.keyframe_insert("rotation_euler", index=2, frame=f)
            elif move == "push":
                cam.location = cam_at(0, dist * (1.35 - 0.45 * t), elev)
            elif move == "crane":
                cam.location = cam_at(math.radians(-25 + 50 * t), dist, math.radians(-2 + 30 * t))
                stage.rotation_euler = (0, 0, math.radians(-25 + 50 * t))
                stage.keyframe_insert("rotation_euler", index=2, frame=f)
            cam.keyframe_insert("location", frame=f)
    for ob in (root, cam, stage):  # 等速（轉台）或緩入緩出（攝影機）
        ad = ob.animation_data
        if ad and ad.action:
            ip = "LINEAR" if (move in ("turntable", "orbit") and deg % 360 == 0) else "BEZIER"
            try:
                fcs = ad.action.fcurves
            except AttributeError:  # 5.x layered action
                fcs = [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]
            for fc in fcs:
                for kp in fc.keyframe_points:
                    kp.interpolation = ip

    # ---- 渲染設定 ----
    want = "CYCLES" if spec.get("engine", "cycles") == "cycles" else "BLENDER_EEVEE"
    try:
        sc.render.engine = want
    except TypeError as e:
        print("引擎設定失敗，改用 EEVEE：", e)
        sc.render.engine = "BLENDER_EEVEE"
    if sc.render.engine == "CYCLES":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "METAL"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == "METAL"
            sc.cycles.device = "GPU"
        except Exception as e:
            print("GPU 設定失敗，用 CPU：", e)
        sc.cycles.samples = int(spec.get("samples", 96))
        sc.cycles.use_adaptive_sampling = True
        sc.cycles.adaptive_threshold = 0.02
        sc.cycles.use_denoising = True
        sc.cycles.max_bounces = 12
        sc.cycles.glossy_bounces = 6
        sc.cycles.transmission_bounces = 12
        sc.cycles.sample_clamp_indirect = 8
        sc.render.use_persistent_data = True
    else:
        try:
            sc.eevee.taa_render_samples = int(spec.get("samples", 64))
            sc.eevee.use_raytracing = True
        except Exception:
            pass
    for vt in ("AgX",):
        try:
            sc.view_settings.view_transform = vt
            sc.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            pass
    sc.view_settings.exposure = float(spec.get("exposure", 0.0))
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False

    fd = spec["_frames_dir"]
    if spec.get("_still"):
        sc.frame_set(int(spec["_still"]))
        sc.render.filepath = spec["_still_out"]
        bpy.ops.render.render(write_still=True)
        return
    sc.render.filepath = os.path.join(fd, "f_####")
    sc.render.use_overwrite = False  # 重跑時跳過已渲染的格子
    sc.render.use_placeholder = False
    lv = _live(spec, root, sc, n)
    bpy.ops.render.render(animation=True)
    if lv:
        lv.done(f"渲染完成：{n} 格")


def _live(spec, root, sc, n):
    """spec 有 live 時：先拍一張主體快照，渲染中每寫完一格就更新控制台「即時監看」（控制台會自動錄下來）。"""
    cfg = spec.get("live")
    if not cfg:
        return None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from live_view import Live
    except Exception as e:  # 監看失敗不影響出片
        print("即時監看無法啟動：", e)
        return None
    import bpy
    lv = Live(cfg.get("title", "Blender 鏡頭"), prompt=cfg.get("prompt", ""))
    objs, todo = [], list(root.children)
    while todo:
        o = todo.pop()
        todo += list(o.children)
        if o.type == "MESH" and not any(c.name == "glTF_not_exported" for c in o.users_collection):
            objs.append(o)
    try:
        lv.snap("場景搭好：主體、燈光、攝影機", objs=objs or None)
    except Exception as e:
        print("即時監看快照失敗：", e)

    def on_write(scene, *_):
        path = scene.render.frame_path(frame=scene.frame_current)
        lv._write(state="running", msg=f"渲染中 {scene.frame_current}/{n} 格", image=path, frames=[])
    bpy.app.handlers.render_write.append(on_write)
    return lv


if __name__ == "__main__":
    if IN_BLENDER:
        blender_main()
    else:
        launcher()
