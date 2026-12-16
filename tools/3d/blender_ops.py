"""AI 工作室控制台「🧊 Blender」分頁的指令：在 Blender 背景模式裡執行，每一步送到「📡 即時監看」。

控制台會自動這樣呼叫（不用自己打）：
  Blender -b --factory-startup --disable-autoexec -noaudio --python-exit-code 1 [檔案.blend] \
          -P blender_ops.py -- <指令> <spec.json>
指令：inspect turntable render_action export_glb verify_glb measure python
spec.json：{"target": 檔案, "out_dir": 成品資料夾, "stamp": 時間, "title": 標題, "params": {...}}
結果：最後印一行「@@RESULT@@ {json}」；進度：「@@PROGRESS@@ i/n 訊息」。
規則：從不存回原檔（.blend 只讀進記憶體）；成品一律新檔名，存在 out_dir；只用 Blender 內建功能，不連網路。
"""
import bpy, json, math, os, re, shutil, subprocess, sys, time, traceback, warnings
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from live_view import Live  # noqa: E402

warnings.filterwarnings("ignore", category=DeprecationWarning)   # Blender 6.0 才會拿掉的舊寫法，先不洗版
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

HELPER = "glTF_not_exported"   # glTF 匯入時多出來的骨頭顯示球放在這個集合，不算、不渲染
VIEWS = {"side": (1, 0, 0.1), "front": (0, -1, 0.15), "34": (-0.8, -0.75, 0.3), "back": (0, 1, 0.15), "top": (0.01, -0.05, 1)}


def say(*a):
    print(*a, flush=True)


def progress(i, n, msg):
    say(f"@@PROGRESS@@ {i}/{n} {msg}")


def result(obj):
    say("@@RESULT@@ " + json.dumps(obj, ensure_ascii=False))


def ffmpeg():
    return shutil.which("ffmpeg") or next((p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg") if os.path.exists(p)), None)


def unique(path):
    """已經有同名檔就加 _2、_3…，絕不覆蓋。"""
    base, ext = os.path.splitext(path)
    n, p = 2, path
    while os.path.exists(p):
        p = f"{base}_{n}{ext}"
        n += 1
    return p


def safe(s, n=40):
    return re.sub(r"[^\w\-]+", "_", s or "")[:n].strip("_") or "x"


# ---------- 場景小工具 ----------
def is_helper(o):
    return any(c.name == HELPER for c in o.users_collection)


def hide_helpers():
    for o in bpy.context.scene.objects:
        if is_helper(o):
            o.hide_render = True
            o.hide_viewport = True


def meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and not is_helper(o) and not o.hide_render
            and o.visible_get() and o.name not in ("live_floor", "bc_floor")]


def armatures():
    return [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]


def tris(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def action_range(a):
    f0, f1 = a.frame_range
    return int(round(f0)), int(round(f1))


def fcurve_count(a):
    try:
        return len(a.fcurves)
    except Exception:
        pass
    n = 0
    try:   # Blender 5：分層動作（layers → strips → channelbags）
        for lay in a.layers:
            for st in lay.strips:
                for cb in st.channelbags:
                    n += len(cb.fcurves)
    except Exception:
        pass
    return n


def owner_armature(a):
    arms = armatures()
    for o in arms:
        ad = o.animation_data
        if ad and (ad.action == a or any(s.action == a for t in ad.nla_tracks for s in t.strips)):
            return o
    return arms[0] if arms else None


def use_action(obj, a):
    """把動作套到物件上（先把 NLA 軌道靜音，Blender 5 也要選對 slot）。"""
    ad = obj.animation_data or obj.animation_data_create()
    for t in ad.nla_tracks:
        t.mute = True
    ad.action = a
    if hasattr(ad, "action_slot") and getattr(a, "slots", None):
        slot = next((s for s in a.slots if getattr(s, "target_id_type", "OBJECT") == "OBJECT"), a.slots[0])
        try:
            ad.action_slot = slot
        except Exception:
            pass


def find_action(name):
    a = bpy.data.actions.get(name or "")
    if not a:
        raise SystemExit(f"找不到動作「{name}」。這個檔案有：{', '.join(x.name for x in bpy.data.actions) or '（沒有動作）'}")
    return a


def bbox(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        e = o.evaluated_get(dg)
        pts += [e.matrix_world @ Vector(c) for c in e.bound_box]
    if not pts:
        return Vector((-0.5, -0.5, 0)), Vector((0.5, 0.5, 1))
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def set_engine(name):
    sc = bpy.context.scene
    tries = ("BLENDER_WORKBENCH",) if name == "workbench" else ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH")
    for eng in tries:
        try:
            sc.render.engine = eng
            break
        except TypeError:
            continue
    if sc.render.engine == "BLENDER_WORKBENCH":
        sh = sc.display.shading
        sh.light, sh.color_type, sh.show_cavity, sh.show_shadows = "STUDIO", "TEXTURE", True, True


class Stage:
    """固定的攝影棚：灰背景、兩盞太陽光、接陰影的地板、一台相機。只加進記憶體，不存檔。"""

    def __init__(self, engine="eevee", res=(960, 640), lo=None, hi=None):
        sc = self.sc = bpy.context.scene
        set_engine(engine)
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.resolution_percentage = 100
        sc.render.film_transparent = False
        try:
            sc.view_settings.exposure = -0.6
        except Exception:
            pass
        im = sc.render.image_settings
        if hasattr(im, "media_type"):
            im.media_type = "IMAGE"   # 5.0+：要先設 media_type 才能設 file_format
        im.file_format = "PNG"
        w = bpy.data.worlds.new("bc_world")
        sc.world = w
        try:
            w.use_nodes = True
        except Exception:
            pass
        bg = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
        if bg:
            bg.inputs[0].default_value = (0.42, 0.44, 0.48, 1)
        for rot, e in (((math.radians(50), 0, math.radians(30)), 3.0), ((math.radians(65), 0, math.radians(210)), 1.0)):
            L = bpy.data.lights.new("bc_sun", "SUN")
            L.energy = e
            L.angle = math.radians(6)
            lo_ = bpy.data.objects.new("bc_sun", L)
            lo_.rotation_euler = rot
            sc.collection.objects.link(lo_)
        if lo is None:
            lo, hi = bbox(meshes())
        self.lo, self.hi = lo, hi
        self.center, self.size = (lo + hi) / 2, max((hi - lo).length, 1e-3)
        me = bpy.data.meshes.new("bc_floor")
        s = self.size * 6
        me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
        fl = bpy.data.objects.new("bc_floor", me)
        fl.location.z = lo.z
        mat = bpy.data.materials.new("bc_floor")
        try:
            mat.use_nodes = True
        except Exception:
            pass
        b = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if b:
            b.inputs["Base Color"].default_value = (0.42, 0.44, 0.48, 1)
        me.materials.append(mat)
        sc.collection.objects.link(fl)
        cam = bpy.data.objects.new("bc_cam", bpy.data.cameras.new("bc_cam"))
        cam.data.lens = 50
        sc.collection.objects.link(cam)
        sc.camera = self.cam = cam

    def aim(self, direction, dist=1.7):
        d = Vector(direction).normalized()
        self.cam.location = self.center + d * self.size * dist
        self.cam.rotation_euler = (self.center - self.cam.location).to_track_quat("-Z", "Y").to_euler()

    def shoot(self, path):
        self.sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        return path


def push(lv, path, msg, keep=True):
    """把已經渲染好的圖直接送到即時監看（不用再拍一次）。"""
    if keep:
        lv.n += 1
        lv.history.append({"image": path, "msg": msg, "step": lv.n})
    lv._write(state="running", msg=msg, image=path, frames=[])


def make_mp4(pattern, fps, out, start=0):
    ff = ffmpeg()
    if not ff:
        say("找不到 ffmpeg，略過 MP4")
        return None
    r = subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", str(fps), "-start_number", str(start), "-i", pattern, "-vf",
                        "pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p", "-c:v", "libx264", "-crf", "18",
                        "-movflags", "+faststart", out], capture_output=True, text=True)
    if r.returncode:
        say("ffmpeg 失敗：", r.stderr[-400:])
        return None
    return out


def make_strip(images, out, cols=None, tile_w=480):
    """幾張圖排成一條（或幾排）的分格圖。"""
    ff = ffmpeg()
    if not ff or not images:
        return None
    cols = cols or len(images)
    rows = -(-len(images) // cols)
    lst = out + ".txt"
    with open(lst, "w") as f:
        for p in images:
            f.write(f"file '{p}'\n")
    r = subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-vf",
                        f"scale={tile_w}:-2,tile={cols}x{rows}:padding=4:color=0x202228", "-frames:v", "1", out],
                       capture_output=True, text=True)
    try:
        os.remove(lst)   # 只刪自己剛寫的暫存清單
    except OSError:
        pass
    return out if r.returncode == 0 and os.path.isfile(out) else None


def sample_frames(f0, f1, k):
    if f1 <= f0 or k <= 1:
        return [f0]
    return sorted({f0 + round(i * (f1 - f0) / (k - 1)) for i in range(k)})


def action_bbox(arm, a, objs, k=16):
    use_action(arm, a)
    f0, f1 = action_range(a)
    lo = hi = None
    for f in sample_frames(f0, f1, k):
        bpy.context.scene.frame_set(f)
        l, h = bbox(objs)
        lo = l if lo is None else Vector([min(lo[i], l[i]) for i in range(3)])
        hi = h if hi is None else Vector([max(hi[i], h[i]) for i in range(3)])
    return lo, hi


# ---------- 指令 ----------
def op_inspect(spec):
    sc = bpy.context.scene
    tgt = spec["target"]
    objs = []
    tot_t = tot_v = 0
    for o in list(bpy.data.objects)[:400]:
        e = {"name": o.name, "type": o.type, "parent": o.parent.name if o.parent else "",
             "helper": is_helper(o), "hidden": bool(o.hide_render or o.hide_get())}
        if o.type == "MESH":
            e.update(verts=len(o.data.vertices), tris=tris(o.data), materials=[m.name for m in o.data.materials if m],
                     modifiers=[m.type for m in o.modifiers])
            if not e["helper"]:
                tot_t += e["tris"]
                tot_v += e["verts"]
        objs.append(e)
    arms = []
    for o in armatures():
        ad = o.animation_data
        arms.append({"name": o.name, "bones": len(o.data.bones), "action": ad.action.name if ad and ad.action else "",
                     "nla": [s.action.name for t in (ad.nla_tracks if ad else []) for s in t.strips if s.action]})
    acts = []
    for a in bpy.data.actions:
        f0, f1 = action_range(a)
        acts.append({"name": a.name, "start": f0, "end": f1, "frames": f1 - f0 + 1, "fcurves": fcurve_count(a),
                     "users": a.users, "fake_user": a.use_fake_user})
    mats = [{"name": m.name, "users": m.users,
             "images": sorted({n.image.name for n in (m.node_tree.nodes if m.node_tree else [])
                               if n.type == "TEX_IMAGE" and n.image})} for m in bpy.data.materials if m.users]
    imgs = [{"name": i.name, "size": list(i.size), "file": os.path.basename(i.filepath)} for i in bpy.data.images][:80]
    eval_t = None
    if tot_t < 2_000_000:   # 含細分等修改器之後的實際三角面數
        dg = bpy.context.evaluated_depsgraph_get()
        eval_t = 0
        for o in meshes():
            e = o.evaluated_get(dg)
            try:
                m = e.to_mesh()
                m.calc_loop_triangles()
                eval_t += len(m.loop_triangles)
                e.to_mesh_clear()
            except Exception:
                pass
    result({"file": tgt, "kind": os.path.splitext(tgt)[1].lower(), "bytes": os.path.getsize(tgt),
            "eval_tris": eval_t,
            "blender": bpy.app.version_string,
            "scene": {"name": sc.name, "start": sc.frame_start, "end": sc.frame_end, "fps": sc.render.fps,
                      "engine": sc.render.engine, "camera": sc.camera.name if sc.camera else ""},
            "objects": objs, "armatures": arms, "actions": acts, "materials": mats, "images": imgs,
            "total_tris": tot_t, "total_verts": tot_v,
            "counts": {t: sum(1 for o in bpy.data.objects if o.type == t) for t in {o.type for o in bpy.data.objects}}})


def op_turntable(spec, lv):
    p = spec["params"]
    n = max(8, min(120, int(p.get("frames") or 36)))
    out = spec["out_dir"]
    lv.snap("載入：" + os.path.basename(spec["target"]))
    d = os.path.join(lv.dir, f"turn_{lv.n:03d}")
    os.makedirs(d, exist_ok=True)
    frames = []
    for i in range(n):
        a = 2 * math.pi * i / n - math.pi / 2
        frames.append(lv._render(os.path.join(d, f"{i:03d}.png"), Vector((math.cos(a), math.sin(a), 0.3))))
        lv._write(state="running", msg=f"轉一圈：{i + 1}/{n}", image=frames[-1], frames=[])
        progress(i + 1, n, "轉台")
    lv._write(state="running", msg="轉一圈（可拖著轉）", image=frames[0], frames=frames)
    mp4 = make_mp4(os.path.join(d, "%03d.png"), 12, unique(os.path.join(out, f"{safe(spec['stem'])}_turntable_{spec['stamp']}.mp4")))
    lv.done("轉台預覽完成（可拖著轉）", frames=frames)
    result({"video": mp4, "frames": n, "live_dir": d, "outputs": [x for x in (mp4,) if x]})


def op_render_action(spec, lv):
    p = spec["params"]
    a = find_action(p.get("action"))
    arm = owner_armature(a)
    if not arm:
        raise SystemExit("這個檔案沒有骨架，無法套用動作")
    hide_helpers()
    view = p.get("view") if p.get("view") in VIEWS else "side"
    res = tuple(int(x) for x in (p.get("res") or "960x640").split("x"))
    objs = meshes()
    lo, hi = action_bbox(arm, a, objs)
    st = Stage(p.get("engine") or "eevee", res, lo, hi)
    st.aim(VIEWS[view], 1.6)
    f0, f1 = action_range(a)
    frames = list(range(f0, f1 + 1))[:300]
    d = os.path.join(spec["out_dir"], f"{safe(spec['stem'])}_{safe(a.name)}_{view}_{spec['stamp']}")
    os.makedirs(d, exist_ok=True)
    imgs = []
    every = max(1, len(frames) // 8)
    for i, f in enumerate(frames):
        bpy.context.scene.frame_set(f)
        imgs.append(st.shoot(os.path.join(d, f"f_{i:04d}.png")))   # 依序編號（第 i 張＝第 f 格）
        push(lv, imgs[-1], f"{a.name} 第 {f} 格（{i + 1}/{len(frames)}）", keep=(i % every == 0))
        progress(i + 1, len(frames), f"渲染 {a.name}")
    pick = [imgs[round(i * (len(imgs) - 1) / 7)] for i in range(8)] if len(imgs) >= 8 else imgs
    strip = make_strip(pick, unique(d + "_strip.png"), cols=min(8, len(pick)), tile_w=max(240, min(480, res[0] // 2)))
    fps = bpy.context.scene.render.fps or 24
    mp4 = make_mp4(os.path.join(d, "f_%04d.png"), fps, unique(d + ".mp4"))
    if strip:
        push(lv, strip, f"{a.name} 分格圖")
    lv.done(f"渲染完成：{a.name} {len(frames)} 格")
    result({"action": a.name, "frames": len(frames), "range": [f0, f1], "view": view, "folder": d,
            "strip": strip, "video": mp4, "outputs": [x for x in (strip, mp4) if x]})


def op_export_glb(spec, lv):
    p = spec["params"]
    want = [x for x in (p.get("actions") or []) if x]
    keep = [bpy.data.actions[x] for x in want if x in bpy.data.actions] if want else list(bpy.data.actions)
    missing = [x for x in want if x not in bpy.data.actions]
    if missing:
        raise SystemExit("找不到動作：" + "、".join(missing))
    for a in list(bpy.data.actions):   # 只在記憶體裡拿掉不要的動作；原檔不會存回
        if a not in keep:
            bpy.data.actions.remove(a)
    for a in keep:
        a.use_fake_user = True
    hide_helpers()
    lv.snap("準備匯出：" + os.path.basename(spec["target"]))
    sel = [o for o in bpy.context.scene.objects if o.type in ("MESH", "ARMATURE") and not is_helper(o)
           and not o.hide_render and o.visible_get()]
    if not sel:
        raise SystemExit("沒有可以匯出的網格或骨架")
    if bpy.context.view_layer.objects.active is None or bpy.context.view_layer.objects.active not in sel:
        bpy.context.view_layer.objects.active = sel[0]
    try:
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass
    bpy.ops.object.select_all(action="DESELECT")
    for o in sel:
        o.select_set(True)
    out = unique(os.path.join(spec["out_dir"], f"{safe(spec['stem'], 60)}_{spec['stamp']}.glb"))
    want_kw = {"filepath": out, "export_format": "GLB", "use_selection": True, "export_apply": True, "export_yup": True,
               "export_animations": bool(keep), "export_animation_mode": "ACTIONS", "export_force_sampling": True,
               "export_def_bones": bool(p.get("deform_only", True))}
    props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    kw = {k: v for k, v in want_kw.items() if k in props}
    say("匯出設定：", kw)
    bpy.ops.export_scene.gltf(**kw)
    if not os.path.isfile(out):
        raise SystemExit("匯出失敗，沒有產生檔案")
    lv.done(f"已匯出 {os.path.basename(out)}（{os.path.getsize(out) / 1e6:.2f} MB）")
    result({"glb": out, "bytes": os.path.getsize(out), "actions": [a.name for a in keep],
            "objects": [o.name for o in sel], "outputs": [out]})


def op_verify_glb(spec, lv):
    p = spec["params"]
    k = max(2, min(12, int(p.get("frames") or 6)))
    hide_helpers()
    ms = meshes()
    arms = armatures()
    bones = sum(len(a.data.bones) for a in arms)
    acts = [(a.name,) + action_range(a) for a in bpy.data.actions]
    for o in arms:
        if o.animation_data:
            o.animation_data.action = None
            for t in o.animation_data.nla_tracks:
                t.mute = True
    bpy.context.scene.frame_set(0)
    lo, hi = bbox(ms)
    say("MESHES", [(o.name, tris(o.data)) for o in ms], "BONES", bones, "ACTIONS", acts)
    st = Stage("eevee", (800, 560), lo, hi)
    d = os.path.join(spec["out_dir"], f"{safe(spec['stem'])}_verify_{spec['stamp']}")
    os.makedirs(d, exist_ok=True)
    total = 3 + k * len(acts)
    done = 0
    rest = []
    for name in ("34", "side", "front"):
        st.aim(VIEWS[name])
        rest.append(st.shoot(os.path.join(d, f"rest_{name}.png")))
        done += 1
        progress(done, total, "靜止姿勢")
    push(lv, rest[0], "匯入 .glb：靜止姿勢")
    outs = [make_strip(rest, os.path.join(d, "rest_strip.png"), cols=3, tile_w=400)]
    act_info = []
    for name, f0, f1 in acts:
        a = bpy.data.actions[name]
        arm = owner_armature(a)
        if not arm:
            continue
        use_action(arm, a)
        imgs = []
        for f in sample_frames(f0, f1, k):
            bpy.context.scene.frame_set(f)
            st.aim(VIEWS["side"])
            imgs.append(st.shoot(os.path.join(d, f"{safe(name)}_{f:04d}.png")))
            done += 1
            progress(done, total, f"動作 {name}")
        l2, h2 = action_bbox(arm, a, ms, 8)
        sheet = make_strip(imgs, os.path.join(d, f"{safe(name)}_strip.png"), cols=min(6, len(imgs)), tile_w=320)
        outs.append(sheet)
        push(lv, sheet or imgs[-1], f"動作 {name}（{f1 - f0 + 1} 格）")
        act_info.append({"name": name, "start": f0, "end": f1, "frames": f1 - f0 + 1,
                         "size": [round(v, 3) for v in (h2 - l2)], "strip": sheet})
    lv.done("驗收完成")
    result({"file": spec["target"], "bytes": os.path.getsize(spec["target"]),
            "meshes": [{"name": o.name, "tris": tris(o.data), "verts": len(o.data.vertices)} for o in ms],
            "bones": bones, "armatures": [o.name for o in arms], "actions": act_info,
            "rest_size": [round(v, 3) for v in (hi - lo)], "folder": d, "outputs": [x for x in outs if x]})


def op_measure(spec, lv):
    p = spec["params"]
    a = find_action(p.get("action"))
    arm = owner_armature(a)
    if not arm:
        raise SystemExit("這個檔案沒有骨架")
    hide_helpers()
    use_action(arm, a)
    names = [b.strip() for b in (p.get("bones") or "").split(",") if b.strip()]
    pb = arm.pose.bones
    if names:
        bad = [b for b in names if b not in pb]
        if bad:
            raise SystemExit("找不到骨頭：" + "、".join(bad) + "。骨頭有：" + "、".join(b.name for b in list(pb)[:80]))
    else:   # 自動挑：腳（foot/paw/toe）最多 4 根＋髖、頭
        cand = sorted([b for b in pb if re.search(r"foot|paw|toe", b.name, re.I)],   # 先挑名字最短的 foot／paw（主骨頭）
                      key=lambda b: (not re.search(r"foot|paw", b.name, re.I), bool(re.search(r"\d$", b.name)), len(b.name), b.name))
        feet = [b.name for b in cand if arm.data.bones[b.name].use_deform and not re.search(r"ik|target|pole", b.name, re.I)][:4] \
            or [b.name for b in cand][:4]
        core = [next((b.name for b in pb if re.search(k, b.name, re.I)), None) for k in (r"hip|pelvis|root", r"^head|head$")]
        names = [x for x in core if x] + feet
    ms = meshes()
    f0, f1 = action_range(a)
    cols = ["frame", "寬 X", "深 Y", "高 Z", "最低點 Z", "中心 X", "中心 Y", "中心 Z"] + [f"{b} 高度" for b in names]
    rows = []
    for f in range(f0, f1 + 1):
        bpy.context.scene.frame_set(f)
        lo, hi = bbox(ms)
        c = (lo + hi) / 2
        r = [f] + [round(v, 4) for v in (hi.x - lo.x, hi.y - lo.y, hi.z - lo.z, lo.z, c.x, c.y, c.z)]
        r += [round((arm.matrix_world @ pb[b].tail).z if re.search(r"foot|paw|toe", b, re.I) else (arm.matrix_world @ pb[b].head).z, 4)
              for b in names]
        rows.append(r)
        progress(f - f0 + 1, f1 - f0 + 1, "量測")
    stats = []
    for i, cname in enumerate(cols[1:], 1):
        vals = [r[i] for r in rows]
        stats.append({"col": cname, "min": min(vals), "max": max(vals), "range": round(max(vals) - min(vals), 4)})
    csv = unique(os.path.join(spec["out_dir"], f"{safe(spec['stem'])}_{safe(a.name)}_measure_{spec['stamp']}.csv"))
    with open(csv, "w", encoding="utf-8") as fh:
        fh.write(",".join(cols) + "\n")
        for r in rows:
            fh.write(",".join(str(x) for x in r) + "\n")
    bpy.context.scene.frame_set((f0 + f1) // 2)
    lv.snap(f"量測 {a.name}：{len(rows)} 格（中間格）", direction=VIEWS["side"])
    lv.done(f"量測完成：{a.name}")
    result({"action": a.name, "columns": cols, "rows": rows, "stats": stats, "bones": names, "csv": csv,
            "unit": "公尺（Blender 世界座標）", "outputs": [csv]})


def op_python(spec, lv):
    p = spec["params"]
    save_as = os.path.join(spec["out_dir"], f"{safe(spec['stem'])}_py_{spec['stamp']}.blend")
    ns = {"bpy": bpy, "OUT_DIR": spec["out_dir"], "SAVE_AS": save_as, "TARGET": spec["target"], "Live": Live,
          "__name__": "__console__"}
    lv._write(state="running", msg="Python 指令執行中…", image=None, frames=[])
    say("── 指令開始 ──")
    t0 = time.time()
    try:
        exec(compile(p.get("code") or "", "<指令>", "exec"), ns)
    except SystemExit as e:
        if e.code not in (None, 0):
            lv.done("Python 指令失敗")
            raise
    except BaseException:
        traceback.print_exc()
        lv.done("Python 指令失敗")
        say("── 指令失敗 ──")
        raise SystemExit(1)
    say(f"── 指令結束（{time.time() - t0:.1f} 秒）──")
    saved = save_as if os.path.isfile(save_as) else None
    new = []   # 這次指令在成品資料夾新寫的檔案
    for d, _, files in os.walk(spec["out_dir"]):
        for f in files:
            fp = os.path.join(d, f)
            if not f.startswith(".") and os.path.getmtime(fp) >= t0 - 0.5:
                new.append(fp)
    lv.done("Python 指令完成" + ("，已另存新檔" if saved else ""))
    result({"saved": saved, "outputs": sorted(new)[:200]})


OPS = {"inspect": op_inspect, "turntable": op_turntable, "render_action": op_render_action, "export_glb": op_export_glb,
       "verify_glb": op_verify_glb, "measure": op_measure, "python": op_python}


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    op, spec = args[0], json.load(open(args[1], encoding="utf-8"))
    tgt = spec["target"]
    spec["stem"] = os.path.splitext(os.path.basename(tgt))[0]
    if spec.get("out_dir"):
        os.makedirs(spec["out_dir"], exist_ok=True)
    if tgt.lower().endswith((".glb", ".gltf")):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=tgt)
        say("已匯入", tgt)
    say(f"Blender {bpy.app.version_string} · 指令 {op} · 檔案 {os.path.basename(tgt)}")
    if op == "inspect":
        return op_inspect(spec)
    pr = {k: v for k, v in (spec.get("params") or {}).items() if k != "code"}
    prompt = f"指令：{op}\n檔案：{tgt}" + (f"\n參數：{json.dumps(pr, ensure_ascii=False)}" if pr else "")
    if (spec.get("params") or {}).get("code"):
        prompt += "\n\nPython：\n" + spec["params"]["code"][:8000]
    lv = Live(spec.get("title") or op, prompt=prompt)
    try:
        OPS[op](spec, lv)
    except SystemExit as e:
        if e.code not in (None, 0):
            if isinstance(e.code, str):
                say("錯誤：" + e.code)
            lv.done("失敗：" + (e.code if isinstance(e.code, str) else "看紀錄"))
            sys.exit(1)
    except BaseException:
        traceback.print_exc()
        lv.done("失敗：看紀錄")
        sys.exit(1)


main()
