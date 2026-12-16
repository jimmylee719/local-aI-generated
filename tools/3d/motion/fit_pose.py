"""逐關節姿勢擬合：在 Blender 裡直接改控制器的整圈軌跡，每改一次就渲剪影、問常駐評分，有進步才留下。
每個控制器的修正量 = 平滑的週期曲線 c0 + a1·cos + b1·sin (+ a2·cos2 + b2·sin2)，所以循環接縫永遠無縫、不會抖。
控制器：四隻腳 IK（前後、上下）、四個膝蓋方向目標（前後）、頭、脖子、背兩段、臀、前肩組。腳不准穿過原本的地面高度。
用法：Blender -b ... base.blend -P fit_pose.py -- 動作 起 迄 walk|run 輸出.blend 參考資料夾 [訓練圈]
環境變數：ELEV（相機俯角）、MAXMIN（最多跑幾分鐘，預設 45）
"""
import bpy, sys, os, json, time, math, subprocess, tempfile, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
ACT, S, E, KIND, OUT, REF = a[0], int(a[1]), int(a[2]), a[3], a[4], a[5]
TRAIN = a[6] if len(a) > 6 else None
MAXMIN = float(os.environ.get("MAXMIN", "45")); EL = math.radians(float(os.environ.get("ELEV", "0")))
D = os.path.dirname(os.path.abspath(__file__)); L = E - S
PY = os.path.expanduser("~/ai-studio/comfyui/.venv/bin/python")
LOG = OUT.replace(".blend", "_log.txt")
sc = bpy.context.scene; arm = bpy.data.objects["Armature"]; act = bpy.data.actions[ACT]
arm.animation_data.action = act; arm.animation_data.action_slot = act.slots[0]
bag = act.layers[0].strips[0].channelbag(act.slots[0])
# --- 1) 取樣原動作（每格），烤成每格一個關鍵格 ---
roots = [b.name for b in arm.data.bones if b.parent is None]
base = {}
for f in range(S, E):
    sc.frame_set(f)
    for n in roots:
        pb = arm.pose.bones[n]; base.setdefault(n, {"loc": [], "rot": []})
        base[n]["loc"].append(np.array(pb.location)); base[n]["rot"].append(np.array(pb.rotation_quaternion))
for n in base: base[n]["loc"] = np.array(base[n]["loc"]); base[n]["rot"] = np.array(base[n]["rot"])
R = {n: np.array(arm.data.bones[n].matrix_local.to_3x3()) for n in roots}; Ri = {n: np.linalg.inv(R[n]) for n in roots}
for n in roots:
    for fc in [fc for fc in bag.fcurves if fc.data_path in (f'pose.bones["{n}"].location', f'pose.bones["{n}"].rotation_quaternion')]:
        bag.fcurves.remove(fc)
    pb = arm.pose.bones[n]
    for i in range(L + 1):
        pb.location = base[n]["loc"][i % L]; pb.rotation_quaternion = base[n]["rot"][i % L]
        pb.keyframe_insert("location", frame=S + i, group=n); pb.keyframe_insert("rotation_quaternion", frame=S + i, group=n)
FC = {}
for fc in bag.fcurves:
    for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
    if fc.data_path.endswith(".location"): FC[(fc.data_path.split('"')[1], fc.array_index)] = fc
BASEP = {n: base[n]["loc"] @ R[n].T for n in roots}          # 骨架空間位置（每格）
# --- 2) 參數：控制器 × 軸 × 週期係數 ---
CH = []   # (名稱, 骨頭們, 軸 1=Y 2=Z, 諧波數, 步長)
for side in ("L", "R"):
    for fb in ("front", "Back"):
        CH.append((f"foot_{fb}_{side}_Y", [f"Foot_{fb}_IK_{side}"], 1, 2, 0.008))
        CH.append((f"foot_{fb}_{side}_Z", [f"Foot_{fb}_IK_{side}"], 2, 2, 0.005))
        kb = "front" if fb == "front" else "back"
        CH.append((f"knee_{kb}_{side}_Y", [f"Knee_{kb}_IK_{side}"], 1, 1, 0.02))
CH += [("head_Y", ["Head_controller"], 1, 1, 0.01), ("head_Z", ["Head_controller"], 2, 1, 0.008), ("neck_Z", ["Neck"], 2, 1, 0.006),
       ("spine1_Z", ["Spine_controller_1"], 2, 1, 0.005), ("spine2_Z", ["Spine_controller_2"], 2, 1, 0.005), ("hip_Z", ["Hip", "Tail"], 2, 1, 0.005),
       ("frontroots_Y", ["Shoulder_front_L", "Thigh_front_L", "Thigh_front_R"], 1, 1, 0.006), ("frontroots_Z", ["Shoulder_front_L", "Thigh_front_L", "Thigh_front_R"], 2, 1, 0.006)]
CH = [c for c in CH if all(b in roots for b in c[1])]
PARAMS = []   # (通道序號, 係數序號)
for ci, c in enumerate(CH):
    for k in range(1 + 2 * c[3]): PARAMS.append((ci, k))
theta = np.zeros(len(PARAMS)); STEP = np.array([CH[ci][4] * (1.0 if k == 0 else 0.7) for ci, k in PARAMS])
t = np.arange(L) / L
BASIS = np.stack([np.ones(L), np.cos(2*np.pi*t), np.sin(2*np.pi*t), np.cos(4*np.pi*t), np.sin(4*np.pi*t)])
GROUND = {n: BASEP[n][:, 2].min() for n in roots if n.startswith("Foot_")}
def apply(th):
    off = {}
    for (ci, k), v in zip(PARAMS, th):
        if v == 0: continue
        name, bones, ax, h, st = CH[ci]
        for b in bones: off.setdefault(b, np.zeros((L, 3)))[:, ax] += v * BASIS[k]
    for n in roots:
        P = BASEP[n] + off.get(n, 0)
        if n in GROUND: P[:, 2] = np.maximum(P[:, 2], GROUND[n])      # 腳不准穿地
        loc = P @ Ri[n].T; loc = np.vstack([loc, loc[:1]])
        fr = np.arange(S, E + 1, dtype=np.float32)
        for i in range(3):
            fc = FC.get((n, i))
            if fc is None: continue
            co = np.empty(2 * len(fc.keyframe_points), np.float32); co[0::2] = fr; co[1::2] = loc[:, i]
            fc.keyframe_points.foreach_set("co", co); fc.update()
# --- 3) 渲剪影的設定 ---
for o in bpy.data.objects:
    if o.name.startswith("FurShell_"): o.hide_render = True
sc.render.engine = "BLENDER_WORKBENCH"; sc.display.shading.light = "FLAT"; sc.display.shading.color_type = "SINGLE"; sc.display.shading.single_color = (1, 1, 1)
sc.render.film_transparent = True; im = sc.render.image_settings
if hasattr(im, "media_type"): im.media_type = "IMAGE"
im.file_format = "PNG"; im.color_mode = "RGBA"; sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 800, 600, 100
cam = bpy.data.objects.new("fitcam", bpy.data.cameras.new("fitcam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = 0.9
cam.location = (-3 * math.cos(EL), -0.05, 0.08 + 3 * math.sin(EL)); cam.rotation_euler = (math.radians(90) - EL, 0, math.radians(-90))
TMP = tempfile.mkdtemp(prefix="fitpose_")
srv = subprocess.Popen([PY, "-I", f"{D}/score_server.py", KIND, REF] + ([TRAIN] if TRAIN else []), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=D)
assert srv.stdout.readline().startswith("READY")
NEV = [0]
def evaluate(th):
    apply(th); NEV[0] += 1
    for i in range(16):
        f = S + L * i / 16; sc.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
        sc.render.filepath = os.path.join(TMP, f"p{i:02d}.png"); bpy.ops.render.render(write_still=True)
    srv.stdin.write(TMP + "\n"); srv.stdin.flush(); return json.loads(srv.stdout.readline())
def log(s):
    with open(LOG, "a") as f: f.write(s + "\n")
    print("FIT", s, flush=True)
t0 = time.time(); best = evaluate(theta); log(f"start {json.dumps(best)}")
it = 0
while time.time() - t0 < MAXMIN * 60:
    improved = False
    for j in np.random.default_rng(it).permutation(len(PARAMS)):
        if time.time() - t0 > MAXMIN * 60: break
        for sg in (1, -1):
            th = theta.copy(); th[j] += sg * STEP[j]; r = evaluate(th)
            if r["total"] > best["total"] + 0.002:
                theta, best, improved = th, r, True; break
    it += 1
    log(f"pass {it} evals {NEV[0]} {round(time.time()-t0)}s best {json.dumps(best)}")
    if not improved:
        STEP /= 2
        if STEP.max() < 0.0015: break
apply(theta)
for o in list(bpy.data.objects):
    if o.name == "fitcam": bpy.data.objects.remove(o)
for o in bpy.data.objects:
    if o.name.startswith("FurShell_"): o.hide_render = False
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
json.dump(dict(best=best, theta=theta.tolist(), params=[(CH[ci][0], k) for ci, k in PARAMS]), open(OUT.replace(".blend", "_fit.json"), "w"), indent=1)
srv.stdin.close(); srv.wait()
log(f"DONE {json.dumps(best)} evals {NEV[0]}")
