#!/usr/bin/env python3
"""逐格動畫：生成幾張「關鍵格」（同畫風、同 seed，可用姿勢骨架固定動作），再用 RIFE 補出中間的格子，接成 24／30／60／120 fps 的動畫。

用法：python3 -I ~/ai-studio/tools/pipeline/frame_anim.py anim.json
anim.json：
{"name": "flip_220000", "folder": "console/20261215/flip_220000",
 "style": "共用畫風", "subject": "角色描述（每格都一樣，角色才會一致）",
 "preset": "backflip" 或 "",                 # backflip：自動產生後空翻的側面姿勢骨架與每格描述
 "detail": 9,                                 # backflip 關鍵格數：9（每 90°）或 13（每 45°，比較順、比較久）
 "keys": [{"text": "這一格的動作描述", "pose": "/姿勢骨架.png（選填）"}],   # preset 為空時自己寫
 "w": 1024, "h": 1024, "seed": 1234, "control_strength": 0.9,
 "duration": 1.2, "fps": 24, "mode": "smooth|stop_motion|slowmo", "hold": 0.4}
- smooth：RIFE 補幀到 fps；stop_motion：不補幀、每格停一下（定格／手繪動畫感）；slowmo：補到 fps 後用 30fps 播放（慢動作）。
- 輸出：AI素材/videos/<folder>/<name>.mp4、關鍵格 AI素材/images/<folder>/key_XX_…png、關鍵格總覽 _keys.jpg。
- 已做好的關鍵格會跳過（重跑同一個檔案只補沒做的）。
注意：每格是獨立生成的，角色細節會有些微差異（閃爍感）；大動作之間 RIFE 補出來的是「變形過渡」，關鍵格越多越順。
"""
import json, math, os, shutil, subprocess, sys, time, urllib.request

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
COMFY = "http://127.0.0.1:8188"
INPUT_DIR = os.path.join(STUDIO, "comfyui/input")
RIFE = "rife_v4.26.safetensors"
sys.path.insert(0, os.path.join(STUDIO, "tools/images"))

cfg_path = os.path.abspath(sys.argv[1])
A = json.load(open(cfg_path))
NAME, FOLDER = A["name"], A["folder"]
W, H = A.get("w", 1024), A.get("h", 1024)
WORK = os.path.join(os.path.dirname(cfg_path), NAME + "_work")
IMG_DIR = os.path.join(OUTPUT, "images", FOLDER)
VID_DIR = os.path.join(OUTPUT, "videos", FOLDER)
for d in (WORK, IMG_DIR, VID_DIR):
    os.makedirs(d, exist_ok=True)
t0 = time.time()


def log(m):
    print(f"[逐格 {time.strftime('%H:%M:%S')}] {m}", flush=True)


def post(path, data):
    req = urllib.request.Request(COMFY + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    body = urllib.request.urlopen(req, timeout=30).read()
    return json.loads(body) if body.strip() else {}


def get(path):
    return json.load(urllib.request.urlopen(COMFY + path, timeout=30))


def comfy_need():
    try:
        urllib.request.urlopen(COMFY + "/", timeout=3)
        return
    except Exception:
        pass
    log("啟動 ComfyUI …")
    subprocess.Popen([os.path.join(STUDIO, "scripts/start-comfyui.sh"), "--disable-auto-launch"],
                     stdout=open(os.path.join(STUDIO, "logs/comfyui.log"), "a"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(150):
        try:
            urllib.request.urlopen(COMFY + "/", timeout=3)
            return
        except Exception:
            time.sleep(1)
    raise SystemExit("ComfyUI 啟動失敗")


# ---------- 後空翻：側面姿勢骨架（人物面向右，以髖部為原點） ----------
BASE = {  # 每個點 (x, y)；COCO-18：鼻、頸、右肩、右肘、右腕、左肩、左肘、左腕、右髖、右膝、右踝、左髖、左膝、左踝、右眼、左眼、右耳、左耳
    "stand":  [(28, -250), (0, -200), (-6, -192), (2, -105), (8, -25), (6, -192), (12, -105), (18, -25),
               (-4, 0), (6, 130), (0, 260), (4, 0), (12, 130), (8, 260), (0, 0), (22, -262), (0, 0), (-4, -255)],
    "crouch": [(95, -205), (55, -170), (48, -162), (-20, -120), (-70, -70), (62, -162), (-10, -118), (-60, -66),
               (-4, 0), (95, 70), (10, 150), (4, 0), (102, 72), (18, 150), (0, 0), (88, -218), (0, 0), (60, -215)],
    "reach":  [(22, -252), (0, -200), (-6, -192), (6, -285), (10, -370), (6, -192), (14, -285), (20, -370),
               (-4, 0), (4, 132), (-6, 262), (4, 0), (10, 132), (2, 262), (0, 0), (16, -264), (0, 0), (-8, -256)],
    "tuck":   [(40, -190), (0, -150), (-6, -142), (55, -95), (95, -40), (6, -142), (62, -92), (100, -36),
               (-4, 0), (95, -60), (55, 20), (4, 0), (102, -55), (62, 25), (0, 0), (35, -203), (0, 0), (10, -200)],
    "land":   [(80, -215), (45, -178), (38, -170), (100, -150), (150, -120), (52, -170), (108, -148), (158, -118),
               (-4, 0), (90, 75), (10, 150), (4, 0), (97, 77), (18, 150), (0, 0), (74, -228), (0, 0), (46, -224)],
}
HIDDEN_SIDE = {14, 16}  # 側面看不到另一邊的眼睛和耳朵


def backflip_keys(detail):
    steps = [45 * k for k in range(1, 8)] if detail >= 13 else [90, 180, 270]
    seq = [("stand", 0, 0, "standing upright on the ground, relaxed, about to perform a backflip"),
           ("crouch", 0, 0, "crouching low with knees bent, swinging both arms back, preparing to jump"),
           ("reach", 0, 150, "leaping straight up into the air, arms raised high above the head, body fully stretched")]
    for a in steps:
        lift = 330 * math.sin(math.radians(min(a, 360 - 0.01) / 2 + 20))
        pos = "upside down" if 135 <= a <= 225 else "rotating backward"
        seq.append(("tuck", -a, int(lift), f"high in mid-air, body tucked tightly with knees pulled to the chest, {pos}, "
                                           f"spinning backward through a backflip, rotated about {a} degrees"))
    seq += [("reach", -345, 40, "finishing the backflip in mid-air, body opening up and feet reaching toward the ground"),
            ("land", 0, 0, "landing firmly on both feet, knees bent to absorb the impact, arms forward for balance"),
            ("stand", 0, 0, "standing proudly after landing the backflip, confident smile")]
    return seq


def draw_pose(kind, angle, lift, path):
    from poses import draw
    th = math.radians(angle)
    cx, cy = 512, 640 - lift
    pts = []
    for x, y in BASE[kind]:
        rx, ry = x * math.cos(th) - y * math.sin(th), x * math.sin(th) + y * math.cos(th)
        pts.append((cx + rx, cy + ry))
    draw(pts, HIDDEN_SIDE, path)


# ---------- 1. 關鍵格 ----------
keys = A.get("keys") or []
if A.get("preset") == "backflip":
    keys = []
    for i, (kind, ang, lift, text) in enumerate(backflip_keys(A.get("detail", 9))):
        p = os.path.join(WORK, f"pose_{i:02d}.png")
        draw_pose(kind, ang, lift, p)
        keys.append({"text": text, "pose": p})
    W = H = 1024  # 姿勢骨架畫在 1024² 上
if len(keys) < 2:
    raise SystemExit("至少要 2 個關鍵格")
subject = A.get("subject", "").strip()
jobs = []
for i, k in enumerate(keys):
    nm = f"key_{i:02d}"
    if any(f.startswith(nm + "_") and f.endswith(".png") for f in os.listdir(IMG_DIR)):
        continue
    j = {"folder": FOLDER, "name": nm, "seed": A.get("seed", 1234), "w": W, "h": H,
         "text": " ".join(x for x in (subject + ("," if subject else ""), k["text"]) if x).strip()}
    if k.get("pose"):
        ctrl = f"fa_{NAME}_{i:02d}.png"
        shutil.copy(k["pose"], os.path.join(WORK, ctrl))
        j["control"], j["control_strength"] = os.path.join(WORK, ctrl), A.get("control_strength", 0.9)
    jobs.append(j)
if jobs:
    comfy_need()
    log(f"1/3 關鍵格：{len(jobs)} 張（有姿勢控制每張約 2–4 分鐘）")
    jf = os.path.join(WORK, "keys.json")
    json.dump({"root": "images", "cfg": 1, "style": A.get("style", ""), "jobs": jobs}, open(jf, "w"), ensure_ascii=False, indent=1)
    r = subprocess.run(["python3", "-I", os.path.join(STUDIO, "scripts/gen-batch.py"), jf])
    if r.returncode:
        raise SystemExit("關鍵格生成失敗")
key_files = []
for i in range(len(keys)):
    c = sorted(f for f in os.listdir(IMG_DIR) if f.startswith(f"key_{i:02d}_") and f.endswith(".png"))
    if not c:
        raise SystemExit(f"第 {i + 1} 張關鍵格不見了")
    key_files.append(os.path.join(IMG_DIR, c[-1]))

# 關鍵格總覽（方便挑壞掉的格子重做）
cols = min(len(key_files), 5)
rows = math.ceil(len(key_files) / cols)
tile = 240
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *sum([["-i", f] for f in key_files], []), "-filter_complex",
                "".join(f"[{i}:v]scale={tile}:{tile}:force_original_aspect_ratio=decrease,pad={tile}:{tile}:(ow-iw)/2:(oh-ih)/2[t{i}];"
                        for i in range(len(key_files)))
                + "".join(f"[t{i}]" for i in range(len(key_files)))
                + f"xstack=inputs={len(key_files)}:layout=" + "|".join(f"{(i % cols) * tile}_{(i // cols) * tile}" for i in range(len(key_files)))
                + ":fill=black", os.path.join(VID_DIR, f"{NAME}_keys.jpg")])

# ---------- 2. 補幀 ----------
mode = A.get("mode", "smooth")
fps = int(A.get("fps", 24))
dur = float(A.get("duration", 1.2))
frames_dir = os.path.join(WORK, f"frames_{time.strftime('%H%M%S')}")  # 每次新資料夾，不刪舊的
os.makedirs(frames_dir)
if mode == "stop_motion":
    log("2/3 定格模式：不補幀")
    for i, f in enumerate(key_files):
        shutil.copy(f, os.path.join(frames_dir, f"f_{i:05d}.png"))
    play_fps = max(1, round((len(key_files)) / dur))
else:
    comfy_need()
    m = max(2, min(16, round((dur * fps - 1) / (len(key_files) - 1))))
    log(f"2/3 RIFE 補幀：{len(key_files)} 張關鍵格 ×{m} → {(len(key_files) - 1) * m + 1} 格")
    g = {"m": {"class_type": "FrameInterpolationModelLoader", "inputs": {"model_name": RIFE}}}
    names = []
    for i, f in enumerate(key_files):
        nm = f"fa_{NAME}_key{i:02d}.png"
        shutil.copy(f, os.path.join(INPUT_DIR, nm))
        g[f"l{i}"] = {"class_type": "LoadImage", "inputs": {"image": nm}}
        names.append(f"l{i}")
    prev = [names[0], 0]
    for i in range(1, len(names)):
        g[f"b{i}"] = {"class_type": "ImageBatch", "inputs": {"image1": prev, "image2": [names[i], 0]}}
        prev = [f"b{i}", 0]
    g["fi"] = {"class_type": "FrameInterpolate", "inputs": {"interp_model": ["m", 0], "images": prev, "multiplier": m}}
    prefix = f"images/{FOLDER}/_rife_{int(time.time())}/f"
    g["save"] = {"class_type": "SaveImage", "inputs": {"images": ["fi", 0], "filename_prefix": prefix}}
    pid = post("/prompt", {"prompt": g})["prompt_id"]
    t = time.time()
    while True:
        h = get(f"/history/{pid}")
        if h:
            h = h[pid]
            break
        if time.time() - t > 1800:
            post("/interrupt", {})
            raise SystemExit("補幀超過 30 分鐘，已中止")
        time.sleep(1)
    if h["status"]["status_str"] != "success":
        raise SystemExit("補幀失敗：" + json.dumps(h["status"].get("messages", [])[-2:], ensure_ascii=False)[:600])
    outs = sorted(os.path.join(OUTPUT, im["subfolder"], im["filename"]) for o in h["outputs"].values() for im in o.get("images", []))
    for i, f in enumerate(outs):
        shutil.copy(f, os.path.join(frames_dir, f"f_{i:05d}.png"))
    play_fps = 30 if mode == "slowmo" else fps
    log(f"   補出 {len(outs)} 格（原始格存在 {os.path.dirname(outs[0])}）")

# ---------- 3. 接成影片 ----------
hold = float(A.get("hold", 0.4))
out = os.path.join(VID_DIR, f"{NAME}.mp4")
n = len(os.listdir(frames_dir))
vf = f"scale={W}:{H}:flags=lanczos,format=yuv420p"
if hold > 0:
    vf = f"tpad=start_mode=clone:start_duration={hold}:stop_mode=clone:stop_duration={hold}," + vf
r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(play_fps), "-i", os.path.join(frames_dir, "f_%05d.png"),
                    "-vf", vf, "-r", str(max(play_fps, 24)), "-c:v", "libx264", "-crf", "16", "-preset", "medium", out])
if r.returncode:
    raise SystemExit("接影片失敗")
log(f"3/3 完成：{out}（{n} 格、{play_fps} fps 播放、約 {n / play_fps + 2 * hold:.1f} 秒，花 {(time.time() - t0) / 60:.0f} 分鐘）")
print(out, flush=True)
