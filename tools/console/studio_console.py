#!/usr/bin/env python3
"""AI 工作室指揮台：本機網頁介面，用表單下指令、依序生成，不需要 Claude。

用法：python3 -I ~/ai-studio/tools/console/studio_console.py [--port 8790] [--start-comfy]
然後瀏覽器開 http://127.0.0.1:8790 （只聽本機 127.0.0.1，不對區域網路開放）。
通常用 ~/ai-studio 裡的「AI 工作室.app」開，會一併啟動 ComfyUI 並打開網頁。

做的事：
- 開／關 ComfyUI（只關用 ~/ai-studio 啟動腳本開的那個）。
- 把表單轉成各腳本的工作檔（存在 projects/_console/jobs/），一次只跑一項（16GB 規則）。
- ComfyUI 的工作前確認 ComfyUI 有開；非 ComfyUI 的工作前先請 ComfyUI 釋放模型。
- 成品一律新檔名（加時間），不覆蓋舊檔；存在 AI素材/<類別>/console/<日期>/。
- 不會自己刪檔案；成品庫的「移到垃圾桶」要使用者按下並確認，檔案移到 macOS 垃圾桶，可以拿回來。
- 只用標準函式庫，不用額外安裝。
"""
import glob, hashlib, json, os, re, shutil, signal, subprocess, sys, threading, time, urllib.request, uuid
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
SETTINGS = os.path.join(STUDIO, "settings.json")   # 每台電腦自己的設定（不會上傳 GitHub）
DEFAULT_OUTPUT = os.path.expanduser("~/Desktop/AI素材")


def load_settings():
    try:
        return json.load(open(SETTINGS))
    except Exception:
        return {}


OUTPUT = os.environ.get("AI_OUTPUT") or load_settings().get("output") or DEFAULT_OUTPUT
os.environ["AI_OUTPUT"] = OUTPUT   # 所有生成腳本與 ComfyUI 都讀這個變數
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(STUDIO, "projects", "_console")
JOBDIR, UPLOADS, LOGDIR = (os.path.join(WORK, d) for d in ("jobs", "uploads", "logs"))
HISTORY = os.path.join(WORK, "history.json")
COMFY = "http://127.0.0.1:8188"
PY_COMFY = os.path.join(STUDIO, "comfyui/.venv/bin/python")
PY = {"sfx": os.path.join(STUDIO, "sfx-env/bin/python"), "tts": os.path.join(STUDIO, "tts-zh-env/bin/python"),
      "vox": os.path.join(STUDIO, "voxcpm-env/bin/python")}
S = os.path.join(STUDIO, "scripts")
PORT = int(os.environ.get("STUDIO_PORT", "8790"))
AUTO_CLOSE = "--auto-close" in sys.argv
for d in (JOBDIR, UPLOADS, LOGDIR):
    os.makedirs(d, exist_ok=True)

lock = threading.Lock()
jobs = []            # 每項：id kind title status created started ended argv log outdir outputs error
current = {"proc": None, "job": None}
comfy_started_by_us = {"proc": None}
seen = {"t": time.time()}   # 網頁最後一次來問狀態的時間（關掉網頁後用來判斷要不要自動關閉）
IDLE_CLOSE = 180            # 網頁關掉超過 3 分鐘、而且沒有工作在跑或排隊，就自動關閉（--auto-close 時）


# ---------- 小工具 ----------
def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def http(path, data=None, timeout=5):
    req = urllib.request.Request(COMFY + path, json.dumps(data).encode() if data is not None else None,
                                 {"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout).read()


def comfy_up():
    try:
        http("/", timeout=2)
        return True
    except Exception:
        return False


def comfy_start(wait=120):
    if comfy_up():
        return True
    log = open(os.path.join(STUDIO, "logs", "comfyui.log"), "a")
    comfy_started_by_us["proc"] = subprocess.Popen(
        [os.path.join(S, "start-comfyui.sh"), "--disable-auto-launch"], stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True)
    for _ in range(wait):
        if comfy_up():
            return True
        time.sleep(1)
    return False


def comfy_stop():
    r = subprocess.run(["zsh", os.path.join(S, "comfyui-close.sh")], capture_output=True, text=True, timeout=40)
    return r.stdout.strip()


def comfy_free():
    if comfy_up():
        try:
            http("/free", {"unload_models": True, "free_memory": True}, timeout=10)
        except Exception:
            pass


def sh(argv):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return ""


# 屬於 AI 工作室的程式（合併成一項顯示，括號裡列出各自佔用）
STUDIO_PARTS = [("comfyui/main.py", "ComfyUI"), ("main.py --listen 127.0.0.1 --port 8188", "ComfyUI"), ("sfx-env", "音效"),
                ("tts-zh-env", "配音"), ("voxcpm-env", "配音"), ("tts-env", "英文配音"), ("studio_console.py", "控制台"),
                ("ai-studio/", "其他工具"), ("ffmpeg", "ffmpeg")]
FRIENDLY = [("ollama", "Ollama"), ("openclaw", "龍蝦 OpenClaw"), ("Blender", "Blender")]


def top_memory(n=3):
    """用 top 的實際佔用量（含 GPU 共用記憶體），依程式加總；AI 工作室的所有程式算成一項。"""
    out = sh(["top", "-l", "1", "-o", "mem", "-n", "40", "-stats", "pid,mem"])
    usage = {}
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+([\d.]+)([KMGB])[+-]?\s*$", line)
        if m:
            usage[m.group(1)] = float(m.group(2)) * {"B": 1 / 1024, "K": 1, "M": 1024, "G": 1048576}[m.group(3)]
    if not usage:
        return []
    args = sh(["ps", "-o", "pid=,args=", "-p", ",".join(usage)])
    tot, parts = {}, {}
    for line in args.splitlines():
        bits = line.strip().split(None, 1)
        if len(bits) < 2 or bits[0] not in usage:
            continue
        cmd, kb = bits[1], usage[bits[0]]
        part = next((lab for key, lab in STUDIO_PARTS if key in cmd), None)
        if part:
            name = "AI 工作室"
            parts[part] = parts.get(part, 0) + kb
        else:
            name = next((lab for key, lab in FRIENDLY if key in cmd), None)
            if not name:
                m = re.search(r"/([^/]+)\.app/", cmd)
                name = m.group(1) if m else os.path.basename(cmd.split()[0])
        tot[name] = tot.get(name, 0) + kb
    res = []
    for k, v in sorted(tot.items(), key=lambda x: -x[1])[:n]:
        e = {"name": k, "gb": round(v / 1048576, 1)}
        if k == "AI 工作室":
            e["parts"] = [{"name": a, "gb": round(b / 1048576, 1)} for a, b in sorted(parts.items(), key=lambda x: -x[1]) if b >= 104858]
        res.append(e)
    return res


def memory():
    free = re.search(r"free percentage:\s*(\d+)%", sh(["memory_pressure", "-Q"]))
    swap = re.search(r"used = ([\d.]+)M", sh(["sysctl", "-n", "vm.swapusage"]))
    return {"free_pct": int(free.group(1)) if free else None,
            "swap_gb": round(float(swap.group(1)) / 1024, 1) if swap else None,
            "ollama_loaded": bool(sh(["pgrep", "-f", "ollama/llama-server"]).strip()), "top": top_memory()}


def disk_free():
    try:
        return round(shutil.disk_usage(OUTPUT if os.path.isdir(OUTPUT) else os.path.expanduser("~")).free / 1e9)
    except OSError:
        return None


history_gate = threading.Lock()   # 網頁請求和工作執行緒可能同時存檔


def save_history():
    with history_gate:
        with lock:
            data = [{k: v for k, v in j.items() if k != "argv"} for j in jobs[-200:]]
        tmp = HISTORY + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, HISTORY)


def load_history():
    try:
        for j in json.load(open(HISTORY)):
            if j.get("status") in ("排隊中", "執行中"):
                j["status"] = "已中斷"  # 上次關掉時還沒跑完
            jobs.append(j)
    except Exception:
        pass


def allowed_path(p):
    """只允許讀 AI素材 與上傳資料夾裡的檔案。"""
    rp = os.path.realpath(os.path.expanduser(p))
    return any(rp == r or rp.startswith(r + os.sep) for r in (os.path.realpath(OUTPUT), os.path.realpath(UPLOADS)))


def set_output(path):
    """變更成品資料夾：必須在家目錄底下；有工作在跑時不能改；ComfyUI 開著會先關掉，下次生成自動用新位置重開。"""
    global OUTPUT
    home = os.path.realpath(os.path.expanduser("~"))
    p = os.path.realpath(os.path.expanduser((path or "").strip() or DEFAULT_OUTPUT))
    if not p.startswith(home + os.sep):
        return 400, {"error": "請選家目錄（" + home + "）底下的資料夾"}
    if p.startswith(os.path.realpath(STUDIO) + os.sep) or p == os.path.realpath(STUDIO):
        return 400, {"error": "不要放在 ai-studio 程式資料夾裡，請選別的位置（例如桌面、文件、外接硬碟）"}
    with lock:
        if any(j["status"] in ("排隊中", "執行中", "取消中") for j in jobs):
            return 409, {"error": "還有工作在跑或排隊，做完再改"}
    if comfy_up() and comfy_busy():
        return 409, {"error": "ComfyUI 正在生成（可能是別的程式在用），等它做完再改"}
    os.makedirs(p, exist_ok=True)
    st = load_settings(); st["output"] = p
    json.dump(st, open(SETTINGS, "w"), ensure_ascii=False, indent=1)
    changed = os.path.realpath(OUTPUT) != p
    OUTPUT = p
    os.environ["AI_OUTPUT"] = p
    if changed and comfy_up():
        comfy_stop()   # ComfyUI 的輸出位置在啟動時決定，關掉後下次會用新位置重開
    return 200, {"output": p, "restarted_comfy": changed}


def find_srt(video):
    """找影片旁邊同名開頭的字幕檔（自動字幕、短片、後製合成產生的），回傳 {zh, en} 內容。"""
    d, stem = os.path.dirname(video), os.path.splitext(os.path.basename(video))[0]
    stem = re.sub(r"_(nosub|zh|en|auto|ja)$", "", stem)
    out = {}
    for f in sorted(os.listdir(d)):
        if f.endswith(".srt") and f.startswith(stem):
            txt = open(os.path.join(d, f), encoding="utf-8", errors="replace").read()[:200000]
            key = "zh" if re.search(r"[一-龥]", txt) else "en"
            out.setdefault(key, txt)
    return out


def clamp(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(v)))
    except Exception:
        return default


def size(v, allowed, default):
    return tuple(int(x) for x in (v if v in allowed else default).split("x"))


def rand_seed():
    return int.from_bytes(os.urandom(4), "big") & 0x7FFFFFFF


# ---------- 表單 → 指令 ----------
IMG_SIZES = ["1024x1024", "1920x1088", "1088x1920", "1152x864", "864x1152"]
VID_SIZES = ["1280x704", "960x544", "704x1280"]
VOICES = ["warm_female", "Serena", "Vivian", "Uncle_Fu", "Dylan", "Eric", "Ryan", "Aiden", "Ono_Anna", "Sohee"]


SHOT_SIZES = ["1280x720", "1920x1080", "1080x1920", "720x1280", "1080x1080"]
SHOT_MOVES = {"turntable": "物件自轉", "orbit": "鏡頭環繞", "push": "慢慢推近", "crane": "由低升高"}
SHOT_LIGHTS = {"studio": "白棚", "warm": "暖色", "night": "冷色夜晚", "sunset": "夕陽"}
WATCH = {}   # 工作 id → 算圖資料夾與總格數（數 PNG 算進度）


def seed_of(p):
    """使用者指定的種子；空白就隨機。"""
    s = str(p.get("seed") or "").strip()
    return int(s) % 2 ** 31 if s.isdigit() else rand_seed()


def video_seconds(f):
    """影片長度（秒）；讀不出來回傳 0。"""
    try:
        return float(sh([shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "format=duration", "-of", "csv=p=0", f]).strip())
    except ValueError:
        return 0


def real_parts(secs):
    """3D 轉寫實要分幾段（一段 81 格，重疊 9 格；和 tools/video/realize.py 一致）。"""
    n = int(secs * 24)
    return 1 if n < 90 else -(-(n - 9) // 72)


def prep_image(src, name, *args):
    """整理成管線能用的尺寸，存成工作用的複本（原檔不動）。"""
    dst = os.path.join(UPLOADS, f"{datetime.now():%Y%m%d_%H%M%S}_{name}")
    r = subprocess.run([PY_COMFY, "-I", os.path.join(STUDIO, "tools/images/prep.py"), src, dst, *args], capture_output=True, text=True, timeout=60)
    if r.returncode or not os.path.isfile(dst):
        raise ValueError("這張圖讀不出來，請換 PNG、JPG 或 WebP")
    return dst


def loop_effects(items, secs):
    """網頁上框的範圍（0–1 的比例）換成 scene_loop.py 的座標（1920×1080）。"""
    cfg, k = {}, secs / 30
    turns = lambda n: max(1, round(n * k))   # 每種週期都是整數圈，首尾才接得起來
    for e in (items or [])[:24]:
        t = e.get("t")
        try:
            x0, x1 = sorted(max(0.0, min(1.0, float(e[a]))) * 1920 for a in ("x0", "x1"))
            y0, y1 = sorted(max(0.0, min(1.0, float(e[a]))) * 1080 for a in ("y0", "y1"))
        except (KeyError, TypeError, ValueError):
            continue
        cx, cy, rx, ry = (int(v) for v in ((x0 + x1) / 2, (y0 + y1) / 2, max(8, (x1 - x0) / 2), max(8, (y1 - y0) / 2)))
        box = [int(x0), int(y0), int(max(x1, x0 + 16)), int(max(y1, y0 + 16))]
        if t == "glow":
            cfg.setdefault("glow", []).append({"cx": cx, "cy": cy, "r": max(rx, ry)})
        elif t == "steam":
            cfg.setdefault("steam", []).append({"x": cx, "y": box[3], "h": ry * 2, "cycles": turns(10), "alpha": 36, "r0": max(5, rx // 5), "grow": max(12, rx // 2)})
        elif t == "fire":
            cfg.setdefault("fire", []).append({"cx": cx, "cy": cy, "rx": rx, "ry": ry, "amp": 5, "light_r": max(300, rx * 6), "core_r": rx, "core_base": 0.03,
                                               "n1": turns(47), "n2": turns(61)})
        elif t == "embers":
            cfg.setdefault("embers", []).append({"x": cx, "y": box[3], "h": ry * 2, "spread": rx, "count": 22})
        elif t == "breath":
            cfg.setdefault("breath", []).append({"cx": cx, "cy": cy, "rx": rx, "ry": ry, "period": 3.0 if secs % 3 == 0 else secs / turns(10)})
        elif t == "shimmer":
            cfg.setdefault("shimmer", []).append({"box": box, "amp": 2.0, "n": turns(15)})
        elif t == "record":
            cfg.setdefault("record", []).append({"cx": cx, "cy": cy, "a": rx, "b": ry, "revs": turns(17), "static_light": True})
        elif t == "rain":
            cfg["rain"] = {"box": box, "count": 220}
        elif t == "dust":
            cfg["dust"] = {"x": [box[0], box[2]], "y": [box[1], box[3]], "count": 30}
        elif t == "sweep":
            cfg["sweep"] = [{"passes": turns(6), "width": 500, "alpha": 0.10, "color": [255, 170, 90]}]
    if not cfg:
        raise ValueError("請至少加一種會動的效果")
    return cfg


def scene_list():
    """tools/3d/scenes/scenes.json 裡的程式建模場景，附上缺不缺素材。"""
    try:
        data = json.load(open(os.path.join(STUDIO, "tools/3d/scenes/scenes.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for k, v in data.items():
        if k.startswith("_"):
            continue
        miss = [n for n in v.get("needs") or [] if not glob.glob(os.path.expanduser(str((v.get("params") or {}).get(n) or "")))]
        if not os.path.isfile(os.path.join(STUDIO, "tools/3d/scenes", v.get("script") or "")):
            miss.append(v.get("script") or "場景腳本")
        out.append({"id": k, "title": v.get("title") or k, "summary": v.get("summary") or "", "kind": v.get("kind"), "est_min": v.get("est_min"),
                    "frames": int(v.get("frames") or 0), "seconds": round((v.get("frames") or 0) / (v.get("fps") or 24)),
                    "approved": bool(v.get("accepted")), "ready": not miss, "missing": miss})
    return out


_stamp = {"last": ""}


def next_stamp():
    """成品檔名用的時間。同一秒送出兩項時往後加一秒，才不會互相覆蓋。"""
    t = datetime.now()
    while t.strftime("%Y%m%d%H%M%S") <= _stamp["last"]:
        t += timedelta(seconds=1)
    _stamp["last"] = t.strftime("%Y%m%d%H%M%S")
    return t.strftime("%H%M%S")


def build(kind, p, jid):
    """回傳 (標題, argv, 需要 ComfyUI, 成品資料夾)。"""
    day = datetime.now().strftime("%Y%m%d")
    stamp = next_stamp()
    folder = f"console/{day}"
    jf = os.path.join(JOBDIR, f"{day}_{stamp}_{kind}_{jid}.json")
    text = (p.get("text") or "").strip()

    def need_text():
        if not text:
            raise ValueError("請填寫描述")

    def need_file(key="file"):
        f = (p.get(key) or "").strip()
        if not f or not allowed_path(f) or not os.path.isfile(os.path.expanduser(f)):
            raise ValueError("請先上傳或選一個檔案")
        return os.path.realpath(os.path.expanduser(f))

    if kind == "image":
        need_text()
        w, h = size(p.get("size"), IMG_SIZES, "1024x1024")
        n, seed0 = clamp(p.get("count"), 1, 8, 1), seed_of(p)
        cfg = {"root": "images", "cfg": 1, "style": (p.get("style") or "").strip(),
               "jobs": [{"folder": folder, "name": f"img_{stamp}_{i + 1}", "text": text, "seed": seed0 + i,
                         "w": w, "h": h} for i in range(n)]}
        argv, comfy, out = ["python3", "-I", os.path.join(S, "gen-batch.py"), jf], True, "images"
        title = f"圖片 ×{n}（{w}×{h}）"
    elif kind == "music":
        tags = (p.get("tags") or text).strip()
        if not tags:
            raise ValueError("請填寫曲風描述")
        lyrics = (p.get("lyrics") or "").strip() or "[Instrumental]"
        secs = clamp(p.get("seconds"), 10, 240, 60)
        cfg = {"root": "music", "jobs": [{"folder": folder, "name": f"music_{stamp}", "tags": tags, "lyrics": lyrics,
               "seconds": secs, "bpm": clamp(p.get("bpm"), 40, 220, 90), "key": p.get("key") or "C major",
               "language": p.get("language") or "en", "seed": rand_seed(), "gain_db": -4}]}
        argv, comfy, out = ["python3", "-I", os.path.join(S, "gen-music.py"), jf], True, "music"
        title = f"音樂 {secs} 秒"
    elif kind == "sfx":
        need_text()
        n = clamp(p.get("count"), 1, 4, 1)
        secs = clamp(p.get("seconds"), 1, 30, 5)
        cfg = {"folder": folder, "steps": 50, "jobs": [{"name": f"sfx_{stamp}_{i + 1}", "text": text, "seconds": secs,
               "seed": rand_seed()} for i in range(n)]}
        argv, comfy, out = [PY["sfx"], "-I", os.path.join(S, "gen-sfx.py"), jf], False, "sfx"
        title = f"音效 ×{n}（{secs} 秒）"
    elif kind == "voice" and p.get("engine") in ("warm", "vox"):
        need_text()
        if not os.path.isfile(PY["vox"]):
            raise ValueError("還沒安裝 VoxCPM2：先跑 zsh setup/install.sh，再跑 python3 -I setup/download_models.py --only voice-vox")
        warm, desc = p.get("engine") == "warm", (p.get("instruct") or "").strip()
        if not desc and not warm:
            raise ValueError("請描述想要的聲音，例如「年老的男巫師，沙啞低沉」")
        cfg = {"folder": folder, "jobs": [{"name": f"voice_{stamp}", "text": text, "seed": rand_seed(), **({"ref": "warm_female"} if warm else {"voice": desc})}]}
        argv, comfy, out = [PY["vox"], "-I", os.path.join(S, "gen-voice-vox.py"), jf], False, "voice"   # 腳本自己排隊
        title = "配音（溫柔女聲）" if warm else f"配音（自己描述：{desc[:12]}）"
    elif kind == "voice":
        need_text()
        sp = p.get("speaker") if p.get("speaker") in VOICES[1:] else "Serena"
        job = {"name": f"voice_{stamp}", "text": text, "speaker": sp, "language": p.get("language") or "Chinese"}
        if (p.get("instruct") or "").strip():
            job["instruct"] = p["instruct"].strip()
        cfg = {"folder": folder, "jobs": [job]}
        argv, comfy, out = [PY["tts"], "-I", os.path.join(S, "gen-voice-zh.py"), jf], False, "voice"
        title = f"配音（{sp}）"
    elif kind == "video":
        need_text()
        img = need_file()
        w, h = size(p.get("size"), VID_SIZES, "1280x704")
        secs = p.get("seconds") if p.get("seconds") in ("3.4", "7", "10", "15") else "3.4"
        name = f"video_{stamp}"
        if secs == "3.4":
            cfg = {"jobs": [{"image": img, "text": text, "name": name, "folder": folder, "w": w, "h": h,
                             "frames": 81, "seed": rand_seed()}]}
            argv = [PY_COMFY, "-I", os.path.join(S, "gen-wan-i2v.py"), jf]
        else:
            s = int(secs)
            segs = max(2, -(-(s * 24 - 81) // 80) + 1)
            cfg = {"name": name, "folder": folder, "image": img, "w": w, "h": h, "frames": 81, "seed": rand_seed(),
                   "seconds": s, "color_match": 0.75, "segments": [text] * segs}
            argv = [PY_COMFY, "-I", os.path.join(STUDIO, "tools/video/chain_i2v.py"), jf]
        comfy, out = True, "videos"
        title = f"影片 {secs} 秒（{w}×{h}）"
    elif kind == "film":
        shots = []
        for sh in (p.get("shots") or [])[:20]:
            img = (sh.get("image") or "").strip()
            if not img:
                continue
            shots.append({"image": img, "motion": (sh.get("motion") or "").strip(), "zh": (sh.get("zh") or "").strip(),
                          "en": (sh.get("en") or "").strip(), "seconds": 3.4, "still": bool(sh.get("still"))})
        if not shots:
            raise ValueError("至少要有一鏡（填畫面描述）")
        w, h = size(p.get("size"), VID_SIZES, "1280x704")
        name = f"film_{stamp}"
        lang = p.get("voice_lang") if p.get("voice_lang") in ("zh", "en", "none") else "zh"
        voice = {"lang": lang, "speaker": p.get("speaker") if p.get("speaker") in VOICES else "warm_female"}
        if (p.get("instruct") or "").strip():
            voice["instruct"] = p["instruct"].strip()
        film = {"name": name, "folder": f"{folder}/{name}", "w": w, "h": h, "seed": rand_seed() % 100000,
                "style": (p.get("style") or "").strip(), "motion_tail": (p.get("motion_tail") or "").strip(),
                "shots": shots, "voice": voice,
                "subs": p.get("subs") if p.get("subs") in ("zh", "en", "both", "none") else "both",
                "music": {"tags": p["music_tags"].strip(), "bpm": clamp(p.get("bpm"), 40, 200, 90)} if (p.get("music_tags") or "").strip() else None,
                "letterbox": bool(p.get("letterbox")) and w > h,
                "grade": p.get("grade") if p.get("grade") in ("teal_orange", "warm", "cool", "bw", "none") else "teal_orange"}
        cfg = film
        argv, comfy, out = ["python3", "-I", os.path.join(STUDIO, "tools/pipeline/short_film.py"), jf], True, f"videos/{folder}/{name}"
        est = sum(3 + (10 if w == 1280 or h == 1280 else 4) for _ in shots)
        title = f"短片 {len(shots)} 鏡（約 {est} 分鐘起）"
        folder = f"{folder}/{name}"
    elif kind == "post":
        vid = need_file("video")
        nm = p.get("narr_mode") if p.get("narr_mode") in ("none", "tts", "file") else "none"
        mm = p.get("music_mode") if p.get("music_mode") in ("none", "gen", "file") else "none"
        def opt_file(key):
            f = (p.get(key) or "").strip()
            if f and allowed_path(f) and os.path.isfile(f):
                return os.path.realpath(f)
            raise ValueError("旁白或配樂選了「用現成檔案」，但還沒選檔案")
        lang = p.get("lang") if p.get("lang") in ("zh", "en") else "zh"
        name = f"post_{stamp}"
        cfg = {"name": name, "folder": f"{folder}/{name}", "video": vid,
               "narration": {"mode": nm, "zh": (p.get("zh") or "").strip(), "en": (p.get("en") or "").strip(), "lang": lang,
                             "speaker": p.get("speaker") if p.get("speaker") in VOICES else "warm_female",
                             "instruct": (p.get("instruct") or "").strip(), "file": opt_file("narr_file") if nm == "file" else "", "start": 0.5},
               "music": {"mode": mm, "tags": (p.get("music_tags") or "").strip(), "bpm": clamp(p.get("bpm"), 40, 200, 90),
                         "file": opt_file("music_file") if mm == "file" else "", "volume": max(0.05, min(1.0, float(p.get("music_volume") or 0.5)))},
               "keep_original": max(0.0, min(1.0, float(p.get("keep_original") or 0))),
               "subs": {"mode": p.get("subs_mode") if p.get("subs_mode") in ("none", "script", "whisper", "custom") else "none",
                        "srt_zh": (p.get("srt_zh") or "")[:200000], "srt_en": (p.get("srt_en") or "")[:200000],
                        "langs": p.get("subs_langs") if p.get("subs_langs") in ("zh", "en", "both") else "zh",
                        "whisper_lang": p.get("whisper_lang") if p.get("whisper_lang") in ("auto", "zh", "en", "ja") else "auto",
                        "soft": bool(p.get("soft"))}, "extend": True}
        if nm == "tts" and not (cfg["narration"][lang]):
            raise ValueError("旁白選了「現在生成」，請填" + ("中文稿" if lang == "zh" else "英文稿"))
        if mm == "gen" and not cfg["music"]["tags"]:
            raise ValueError("配樂選了「自動生成」，請填曲風")
        argv, comfy, out = ["python3", "-I", os.path.join(STUDIO, "tools/pipeline/post_mix.py"), jf], mm == "gen", f"videos/{folder}/{name}"
        title = "後製合成（" + "＋".join(x for x, on in (("旁白", nm != "none"), ("配樂", mm != "none"), ("字幕", cfg["subs"]["mode"] != "none")) if on) + "）"
    elif kind == "subs":
        src = need_file()
        lang = p.get("language") if p.get("language") in ("zh", "en", "ja", "auto") else "auto"
        outdir = os.path.join(OUTPUT, "videos", folder)
        os.makedirs(outdir, exist_ok=True)
        dst = os.path.join(outdir, f"subs_{stamp}.mp4")
        argv = ["zsh", os.path.join(STUDIO, "tools/subtitles/auto_subs.sh"), src, dst, lang]
        if p.get("soft"):
            argv.append("--soft")
        cfg, comfy, out = None, False, "videos"
        title = f"自動字幕（{lang}{'，可開關' if p.get('soft') else '，燒進畫面'}）"
    elif kind == "real":
        need_text()
        src = need_file()
        if not src.lower().endswith(LIB_TYPES["video"]):
            raise ValueError("請選一支影片（.mp4 或 .mov）")
        secs = video_seconds(src)
        if not secs:
            raise ValueError("這支影片讀不出來，請換一支")
        if secs > 20.5:
            raise ValueError(f"一次最長 20 秒，這支有 {secs:.0f} 秒，請先剪短")
        name, still = f"real_{stamp}", bool(p.get("still"))
        cfg = {"video": src, "text": text, "name": name, "folder": folder, "seed": seed_of(p), "still": still,
               "strength": {"0.3": 0.3, "0.45": 0.45}.get(str(p.get("strength")), 0.38)}
        argv, comfy, out = [PY_COMFY, "-I", os.path.join(STUDIO, "tools/video/realize.py"), jf], True, "videos"
        title = "3D 轉寫實（先看一格）" if still else f"3D 轉寫實 {secs:.1f} 秒（約 {real_parts(secs) * 10} 分鐘）"
    elif kind == "talk":
        src, wav, still = need_file(), need_file("audio"), bool(p.get("still"))
        name = f"talk_{stamp}"
        if still:       # 只看臉抓得準不準，不用台詞
            os.makedirs(os.path.join(OUTPUT, "videos", folder), exist_ok=True)
            argv = [PY_COMFY, "-I", os.path.join(STUDIO, "tools/video/talkface/fit.py"), src, "--check", os.path.join(OUTPUT, "videos", folder, name + "_check.jpg")]
            cfg = None
        else:
            need_text()
            os.makedirs(os.path.join(OUTPUT, "videos", folder), exist_ok=True)
            cfg = {"fps": 30, "jobs": [{"image": src, "out": os.path.join(OUTPUT, "videos", folder, name + ".mp4"), "lines": [{"wav": wav, "text": text, "start": 0.3}]}]}
            argv = [PY_COMFY, "-I", os.path.join(STUDIO, "tools/video/talkface/talk.py"), jf]
        comfy, out = False, "videos"
        title = "圖片說話（先看一格）" if still else "圖片說話"
    elif kind == "edit":
        need_text()
        src = need_file()
        n = clamp(p.get("count"), 1, 4, 1)
        paint = p.get("mode") == "inpaint"
        img = prep_image(src, f"edit_{jid}.png", "--fit", "1920")
        base_seed, name = seed_of(p), f"edit_{stamp}"
        if paint:
            m = prep_image(need_file("mask"), f"edit_{jid}_mask.png", "--fit", "1920", "--mask")
            cfg = {"jobs": [{"image": img, "mask": m, "text": text, "name": f"{name}_{i + 1}", "folder": folder, "seed": base_seed + i,
                             "denoise": 1.0, "feather": clamp(p.get("feather"), 0, 60, 12)} for i in range(n)]}
            argv = [PY_COMFY, "-I", os.path.join(S, "gen-inpaint.py"), jf]
        else:
            den = max(0.15, min(0.9, float(p.get("strength") or 0.45)))
            cfg = {"jobs": [{"image": img, "text": text, "name": f"{name}_{i + 1}", "folder": folder, "seed": base_seed + i,
                             "denoise": den} for i in range(n)]}
            argv = ["python3", "-I", os.path.join(S, "img2img.py"), jf]
        comfy, out = True, "images"
        title = f"修圖 ×{n}（{'局部重畫' if paint else '整張改'}）"
    elif kind == "loop":
        img = prep_image(need_file(), f"loop_{jid}.png", "--cover", "1920x1080")
        secs = clamp(p.get("seconds"), 10, 60, 30)
        cfg = {"image": img, **loop_effects(p.get("effects"), secs)}
        outdir = os.path.join(OUTPUT, "videos", folder)
        os.makedirs(outdir, exist_ok=True)
        argv = [PY_COMFY, "-I", os.path.join(STUDIO, "tools/video/scene_loop.py"), jf]
        if p.get("still"):
            argv += ["--preview", "3", os.path.join(outdir, f"loop_{stamp}_preview.png")]
        else:
            argv += [os.path.join(outdir, f"loop_{stamp}.mp4"), "--seconds", str(secs)]
        comfy, out = False, "videos"
        title = "無縫循環：先看一格" if p.get("still") else f"無縫循環 {secs} 秒"
    elif kind == "longplay":
        loop = need_file("loop")
        songs = [os.path.realpath(x) for x in (p.get("songs") or [])[:60] if isinstance(x, str) and allowed_path(x) and os.path.isfile(x)]
        if not songs:
            raise ValueError("請至少選一首音樂")
        mins = clamp(p.get("minutes"), 5, 180, 60)
        name = f"longplay_{stamp}"
        cfg = {"out": os.path.join(OUTPUT, "videos", folder, name), "keep": 600, "sets": {"songs": songs},
               "videos": [{"name": name, "loop": loop, "set": "songs", "minutes": mins}]}
        argv = ["/bin/zsh", "-c", 'python3 -I "$0" "$1" master && python3 -I "$0" "$1" video', os.path.join(STUDIO, "tools/video/longplay.py"), jf]
        comfy, out = False, f"videos/{folder}/{name}"
        title = f"長播放 {mins} 分鐘（{len(songs)} 首）"
        folder = f"{folder}/{name}"
    elif kind == "shot3d":
        if not os.path.exists(BLENDER):
            raise ValueError("找不到 Blender，請先到 blender.org 安裝（免費）")
        if p.get("subject") == "perfume":
            subject, who = {"builtin": "perfume"}, "示範香水瓶"
        else:
            f = (p.get("file") or "").strip()
            f = os.path.realpath(os.path.expanduser(f)) if f else ""
            if not f or not os.path.isfile(f) or not (allowed_path(f) or bl_target(f)) or not f.lower().endswith((".glb", ".gltf", ".obj", ".fbx")):
                raise ValueError("請選一個 3D 模型（.glb、.obj 或 .fbx）")
            subject, who = {"model": f, "height": 1.0, "yaw": clamp(p.get("yaw"), -180, 270, 0)}, os.path.basename(f)
            if str(p.get("action") or "").strip():
                subject["action"] = str(p["action"]).strip()[:120]
        w, h = size(p.get("size"), SHOT_SIZES, "1280x720")
        secs = clamp(p.get("seconds"), 2, 15, 6)
        move = p.get("move") if p.get("move") in SHOT_MOVES else "turntable"
        hexc = p.get("backdrop") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(p.get("backdrop") or "")) else "#d1ccc7"
        eng = "cycles" if p.get("engine") == "cycles" else "eevee"
        name = f"shot_{stamp}"
        outdir = os.path.join(OUTPUT, "videos", folder)
        os.makedirs(outdir, exist_ok=True)
        cfg = {"out": os.path.join(outdir, name + ".mp4"), "seconds": secs, "fps": 24, "w": w, "h": h, "engine": eng,
               "samples": 64, "subject": subject, "move": move, "degrees": clamp(p.get("degrees"), 20, 720, 360 if move == "turntable" else 120),
               "light": p.get("light") if p.get("light") in SHOT_LIGHTS else "studio",
               "backdrop": [round((int(hexc[i:i + 2], 16) / 255) ** 2.2, 4) for i in (1, 3, 5)],   # 網頁色碼 → Blender 線性色
               "pedestal": bool(p.get("pedestal", True)), "lens": clamp(p.get("lens"), 24, 135, 70), "elev": clamp(p.get("elev"), -5, 60, 12),
               "fit": max(0.6, min(1.8, float(p.get("fit") or 1))),
               "live": {"title": f"3D 鏡頭：{who}", "prompt": f"{SHOT_MOVES[move]}・{SHOT_LIGHTS.get(p.get('light'), '白棚')}・{w}x{h}・{secs} 秒・{eng}"}}
        argv = ["python3", "-I", os.path.join(STUDIO, "tools/3d/blender_shot.py"), jf]
        if p.get("still"):
            argv += ["--still", "1" if move in ("turntable", "orbit") else str(secs * 12)]   # 自轉、環繞看第一格，和取景器同一個角度
        else:
            WATCH[jid] = {"dir": os.path.join(outdir, name + "_frames"), "n": secs * 24}
        comfy, out = False, "videos"
        title = f"3D 鏡頭：{who}（{'先看一格' if p.get('still') else SHOT_MOVES[move] + f' {secs} 秒'}）"
    elif kind == "scene3d":
        if not os.path.exists(BLENDER):
            raise ValueError("找不到 Blender，請先到 blender.org 安裝（免費）")
        sc = next((x for x in scene_list() if x["id"] == p.get("scene")), None)
        if not sc:
            raise ValueError("請選一個 3D 場景")
        if not sc["ready"]:
            raise ValueError("這個場景缺少素材檔：" + "、".join(sc["missing"]))
        name = f"scene_{sc['id']}_{stamp}"
        outdir = os.path.join(OUTPUT, "videos", folder, name)
        argv = ["python3", "-I", os.path.join(STUDIO, "tools/3d/scenes/render_scene.py"), "render", sc["id"], outdir]
        if p.get("still"):
            n = sc["frames"]
            argv += ["--preview", f"{n // 4},{n // 2},{n * 9 // 10}"]
        else:
            WATCH[jid] = {"dir": os.path.join(outdir, "frames"), "n": sc["frames"]}
        cfg, comfy, out = None, False, f"videos/{folder}/{name}"
        folder = f"{folder}/{name}"
        title = f"3D 場景：{sc['title']}（{'先看 3 格' if p.get('still') else '整段'}）"
    else:
        raise ValueError("不認得的工作類型")
    if cfg is not None:
        with open(jf, "w") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    return title, argv, comfy, os.path.join(OUTPUT, out) if kind in ("film", "anim", "post", "longplay", "scene3d") else os.path.join(OUTPUT, out, folder)


# ---------- 進度估計 ----------
STAGE_W = {"anim": [0.85, 0.12, 0.03], "film": [0.22, 0.05, 0.58, 0.08, 0.05, 0.02], "post": [0.3, 0.4, 0.2, 0.1]}


def estimate(kind, p):
    """粗估秒數（依實測速度），進度條在沒有分段訊息時用時間推算。"""
    try:
        if kind == "image":
            w, h = size(p.get("size"), IMG_SIZES, "1024x1024")
            return clamp(p.get("count"), 1, 8, 1) * (65 * w * h / 1048576 + 10) + 20
        if kind == "music":
            return clamp(p.get("seconds"), 10, 240, 60) * 1.6 + 40
        if kind == "sfx":
            return clamp(p.get("count"), 1, 4, 1) * 90 + 30
        if kind == "voice":
            return 40 + len(p.get("text") or "") * 0.4
        if kind == "video":
            w, h = size(p.get("size"), VID_SIZES, "1280x704")
            per = 600 if max(w, h) >= 1280 else 230 if max(w, h) >= 960 else 90
            secs = float(p.get("seconds") or 3.4)
            return per * max(1, -(-(secs * 24 - 81) // 80) + 1 if secs > 3.4 else 1) + 30
        if kind == "film":
            w, h = size(p.get("size"), VID_SIZES, "1280x704")
            n = len([x for x in (p.get("shots") or []) if (x.get("image") or "").strip()])
            return n * 60 * (3 + (10 if max(w, h) >= 1280 else 4)) + 120
        if kind == "post":
            return 60 + (90 if p.get("narr_mode") == "tts" else 0) + (150 if p.get("music_mode") == "gen" else 0) + (120 if p.get("subs_mode") == "whisper" else 0)
        if kind == "subs":
            return 150
        if kind == "real":
            f = os.path.expanduser(p.get("file") or "")
            return 150 if p.get("still") else real_parts(video_seconds(f) or 3.4) * 600 + 30
        if kind == "talk":
            return 10 if p.get("still") else 60
        if kind == "edit":
            return clamp(p.get("count"), 1, 4, 1) * 110 + 20
        if kind == "loop":
            return 25 if p.get("still") else clamp(p.get("seconds"), 10, 60, 30) * 6 + 20
        if kind == "longplay":
            return 30 + len(p.get("songs") or []) * 15 + clamp(p.get("minutes"), 5, 180, 60) * 2
        if kind == "shot3d":
            per = 6 if p.get("engine") == "cycles" else 0.8
            return 30 if p.get("still") else clamp(p.get("seconds"), 2, 15, 6) * 24 * per + 20
        if kind == "scene3d":
            sc = next((x for x in scene_list() if x["id"] == p.get("scene")), {})
            return 120 if p.get("still") else (sc.get("est_min") or 20) * 60
    except Exception:
        pass
    return 300


def progress(j):
    """從紀錄檔的「k/M 階段」和「[i/N] 項目」推算百分比；沒有就用經過時間 ÷ 估計時間（最多 95%）。"""
    try:
        started = datetime.strptime(j["started"], "%Y-%m-%d %H:%M:%S").timestamp()
    except Exception:
        return None
    elapsed = time.time() - started
    m0 = re.search(r"約 (\d+) 分鐘", j.get("title") or "")
    est = j.get("est") or (int(m0.group(1)) * 60 if m0 else 300)
    try:
        with open(j["log"], "rb") as f:
            text = f.read()[-200000:].decode("utf-8", "replace")
    except Exception:
        text = ""
    waits = [x for x in text.splitlines() if x.startswith("[排隊]")]
    if waits:
        m = re.search(r"輪到了（等了 (\d+) 分鐘）", " ".join(waits))
        if not m:
            return {"wait": waits[-1][5:]}
        elapsed = max(1, elapsed - int(m.group(1)) * 60)
    stage = item = None
    for line in text.splitlines():
        m = re.match(r"\[(?:逐格|短片|後製)[^\]]*\]\s*(\d+)/(\d+)\s", line)
        if m:
            stage, item = (int(m.group(1)), int(m.group(2))), None
            continue
        m = re.match(r"\[(\d+)/(\d+)\]", line)
        if m:
            item = (int(m.group(1)), int(m.group(2)))
    pct = None
    if stage and stage[1] > 1:
        k, M = stage
        w = STAGE_W.get(j.get("kind")) or [1 / M] * M
        w = w if len(w) == M else [1 / M] * M
        sub = item[0] / item[1] if item else 0.0
        pct = sum(w[:k - 1]) + w[k - 1] * sub
    elif item and item[1] > 1:
        pct = item[0] / item[1]
    w = WATCH.get(j.get("id"))
    if w and pct is None:   # Blender 算圖：數已經算好的格數
        try:
            pct = sum(f.endswith(".png") for f in os.listdir(w["dir"])) / max(1, w["n"])
        except OSError:
            pass
    tpct = min(0.95, elapsed / est)
    if pct is None or pct < 0.02:
        pct, how = tpct, "time"
    else:
        how = "steps"
    pct = max(0.01, min(0.99, pct))
    remain = max(0, elapsed / pct - elapsed) if how == "steps" and elapsed > 30 else max(0, est - elapsed)
    return {"pct": round(pct * 100), "elapsed": int(elapsed), "remain": int(remain), "how": how}


# ---------- 執行佇列（一次一項） ----------
LIGHT = ("loop", "longplay", "subs")   # 只吃 CPU 或不到 1GB，不用排全機的隊


def worker():
    while True:
        job = None
        with lock:
            for j in jobs:
                if j["status"] == "排隊中":
                    job = j
                    break
        if not job or bl_running():   # Blender 工作在跑時先等（16GB 一次只跑一個大程式）
            time.sleep(1)
            continue
        run(job)
        save_history()


def run(job):
    start = time.time()
    log_path = job["log"]
    with open(log_path, "a") as log:
        def note(msg):
            log.write(f"[指揮台 {now()}] {msg}\n")
            log.flush()
        with lock:
            job.update(status="執行中", started=now())
        note("開始：" + " ".join(os.path.basename(a) if i < 3 else a for i, a in enumerate(job["argv"])))
        env = dict(os.environ, PYTHONUNBUFFERED="1", STUDIO_JOB=job["id"],
                   PHONEMIZER_ESPEAK_LIBRARY="/opt/homebrew/lib/libespeak-ng.dylib")
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
        argv = job["argv"]
        if job["kind"] not in LIGHT:   # 全機一次只跑一個大程式：和別的專案排同一條隊
            argv = ["/usr/bin/python3", "-I", os.path.join(STUDIO, "tools", "heavy.py"),
                    "--comfy" if job["comfy"] else "--free"] + argv   # 輪到了才開 ComfyUI／請它放掉模型
        try:
            proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, cwd=JOBDIR, env=env,
                                    start_new_session=True)
        except Exception as e:
            with lock:
                job.update(status="失敗", ended=now(), error=str(e))
            return
        with lock:
            current.update(proc=proc, job=job)
        rc = proc.wait()
        with lock:
            current.update(proc=None, job=None)
            cancelled = job["status"] == "取消中"
        outs = collect(job["outdir"], start)
        with lock:
            job["outputs"] = outs
            job["ended"] = now()
            job["seconds"] = round(time.time() - start)
            if cancelled:
                job["status"] = "已取消"
            elif rc == 0:
                job["status"] = "完成" if outs else "完成（沒找到新檔）"
            else:
                job.update(status="失敗", error=f"結束代碼 {rc}，看下方紀錄")
        note(f"結束：{job['status']}，{job['seconds']} 秒，{len(outs)} 個檔案")
    left = sum(j["status"] == "排隊中" for j in jobs)
    notify("AI 工作室", f"{job['title']}：{job['status']}（{len(outs)} 個檔案）" + (f"，還有 {left} 項排隊" if left else "，全部做完了"))


def collect(d, since):
    found = []
    for root, _, files in os.walk(d):
        for f in files:
            p = os.path.join(root, f)
            if not f.startswith(".") and os.path.getmtime(p) >= since:
                found.append(p)
    return sorted(found)


def cancel(jid):
    with lock:
        job = next((j for j in jobs if j["id"] == jid), None)
        if not job:
            return "找不到"
        if job["status"] == "排隊中":
            job["status"] = "已取消"
            return "已取消"
        if job["status"] != "執行中" or current["job"] is not job:
            return "已結束，不用取消"
        job["status"] = "取消中"
        proc = current["proc"]
    try:
        os.killpg(proc.pid, signal.SIGTERM)  # 只停這項工作自己開的程式
    except Exception:
        pass
    if job["comfy"] and comfy_up():
        stop_prompts(jid)
    return "取消中"


def stop_prompts(jid):
    """停掉這項工作送進 ComfyUI 的部分。引擎是大家共用的，別的程式送的不能動。"""
    try:
        q = json.loads(http("/queue"))
        mine = lambda k: [x[1] for x in q.get(k, []) if (x[3] or {}).get("studio_job") == jid]
        waiting = mine("queue_pending")
        if waiting:
            http("/queue", {"delete": waiting})
        for pid in mine("queue_running"):
            http("/interrupt", {"prompt_id": pid})
    except Exception:
        pass


def notify(title, msg):
    """macOS 通知（文字當參數傳，不拼進指令）。"""
    subprocess.run(["osascript", "-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                    "-e", "end run", title, msg], capture_output=True, timeout=10)


def busy():
    with lock:
        return any(j["status"] in ("排隊中", "執行中", "取消中") for j in jobs + bjobs)


def comfy_busy():
    """ComfyUI 自己的網頁介面若有工作在跑或排隊，也不要關。"""
    try:
        q = json.loads(http("/queue", timeout=3))
        return bool(q.get("queue_running") or q.get("queue_pending"))
    except Exception:
        return False


def auto_close():
    """網頁關掉、工作都跑完，就關 ComfyUI 和指揮台，把記憶體還給系統。"""
    while True:
        time.sleep(15)
        if time.time() - seen["t"] > IDLE_CLOSE and not busy() and not comfy_busy():
            r = comfy_stop()
            save_history()
            if r == "ok":
                notify("AI 工作室", "網頁已關閉、工作都做完了，已關閉 ComfyUI 釋放記憶體。")
            os._exit(0)


def tail(path, n=12):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 6000))
            lines = f.read().decode("utf-8", "replace").replace("\r", "\n").splitlines()
        return [l for l in lines if l.strip()][-n:]
    except Exception:
        return []


def recent_files(limit=60):
    exts = (".png", ".jpg", ".jpeg", ".webp", ".mp3", ".wav", ".flac", ".mp4", ".mov", ".glb", ".srt")
    found = []
    for sub in ("images", "music", "sfx", "voice", "videos", "3d"):
        base = os.path.join(OUTPUT, sub)
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            dirs[:] = [d for d in dirs if d != "_live"]   # Blender 即時快照不放進成品庫
            for f in files:
                if f.lower().endswith(exts) and not f.startswith("."):
                    p = os.path.join(root, f)
                    try:
                        found.append((os.path.getmtime(p), p))
                    except OSError:
                        pass
    found.sort(reverse=True)
    return [{"path": p, "name": os.path.relpath(p, OUTPUT), "time": datetime.fromtimestamp(t).strftime("%m-%d %H:%M")}
            for t, p in found[:limit]]


LIB_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".mp3", ".wav", ".flac", ".m4a", ".mp4", ".mov", ".glb", ".blend")
LIB_TYPES = {"image": (".png", ".jpg", ".jpeg", ".webp"), "video": (".mp4", ".mov"), "audio": (".mp3", ".wav", ".flac", ".m4a"), "3d": (".glb", ".blend")}
SEQ_MIN = 12   # 同一個資料夾、同一個名字、只差編號的圖超過這個數量，就當成動畫分格收成一張


def library(typ="", q="", offset=0, limit=60):
    """成品庫：分類、搜尋、分頁；算圖的連續分格收成一張，不會洗版。"""
    exts = LIB_TYPES.get(typ, LIB_EXTS)
    words = [w for w in q.lower().split() if w]
    singles, groups = [], {}
    for sub in ("images", "music", "sfx", "voice", "videos", "3d"):
        for root, dirs, files in os.walk(os.path.join(OUTPUT, sub)):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "_live" and not d.endswith("_frames")
                       and not (d == "masters" and os.path.basename(root).startswith("longplay_"))]
            for f in files:
                if f.startswith(".") or not f.lower().endswith(exts):
                    continue
                if f.startswith("edit_") and f.endswith("_00001_.png") and f[:-11] + ".png" in files:   # 局部重畫的中間檔
                    continue
                p = os.path.join(root, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                it = (st.st_mtime, p, st.st_size)
                m = re.match(r"(.*?)(\d{2,})(\.(?:png|jpe?g|webp))$", f, re.I)
                if m:
                    groups.setdefault((root, m.group(1), m.group(3).lower()), []).append(it)
                else:
                    singles.append(it + (0,))
    for g in groups.values():
        if len(g) >= SEQ_MIN:
            g.sort(key=lambda x: x[1])
            mid = g[len(g) // 2]
            singles.append((max(x[0] for x in g), mid[1], sum(x[2] for x in g), len(g)))
        else:
            singles += [x + (0,) for x in g]
    if words:
        singles = [x for x in singles if all(w in os.path.relpath(x[1], OUTPUT).lower() for w in words)]
    singles.sort(reverse=True)
    with lock:
        owner = {o: j for j in jobs for o in (j.get("outputs") or [])}
    items = []
    for t, p, sz, n in singles[offset:offset + limit]:
        j = owner.get(p)
        items.append({"path": p, "name": os.path.relpath(p, OUTPUT), "time": datetime.fromtimestamp(t).strftime("%m-%d %H:%M"), "bytes": sz, "seq": n,
                      "job": j["id"] if j else "", "prompt": (j.get("prompt") or j.get("summary") or "") if j else "", "reuse": bool(j and j.get("ui"))})
    return {"items": items, "total": len(singles)}


THUMBS = os.path.join(WORK, "thumbs")
os.makedirs(THUMBS, exist_ok=True)
thumb_gate = threading.Semaphore(3)


def make_thumb(p):
    """成品庫用的小圖（480px JPG，有快取）：圖片用 macOS 內建 sips，影片用 ffmpeg 抓一格。做不出來回傳 None。"""
    rp = os.path.realpath(os.path.expanduser(p or ""))
    if not allowed_path(rp) or not os.path.isfile(rp):
        return None
    ext = os.path.splitext(rp)[1].lower()
    if ext == ".glb":   # 同名的 _preview.png 當縮圖
        rp, ext = os.path.splitext(rp)[0] + "_preview.png", ".png"
        if not os.path.isfile(rp):
            return None
    out = os.path.join(THUMBS, hashlib.sha1(f"{rp}|{os.path.getmtime(rp)}".encode()).hexdigest()[:24] + ".jpg")
    if os.path.isfile(out):
        return out
    tmp = out[:-4] + f".{threading.get_ident()}.jpg"
    ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    grab = lambda ss: [ff, "-y", "-loglevel", "error", "-ss", ss, "-i", rp, "-frames:v", "1", "-vf", "scale=480:-2", tmp]
    with thumb_gate:
        try:
            for cmd in ([["sips", "-s", "format", "jpeg", "-Z", "480", rp, "--out", tmp]] if ext in LIB_TYPES["image"]
                        else [grab("1"), grab("0")] if ext in LIB_TYPES["video"] else []):
                subprocess.run(cmd, capture_output=True, timeout=30)
                if os.path.isfile(tmp) and os.path.getsize(tmp):
                    os.replace(tmp, out)
                    return out
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def prune_thumbs(keep=3000):
    fs = sorted((os.path.join(THUMBS, f) for f in os.listdir(THUMBS)), key=os.path.getmtime, reverse=True)
    for f in fs[keep:]:
        try:
            os.remove(f)
        except OSError:
            pass


def trash(p):
    """把一個成品移到 macOS 垃圾桶（可以拿回來）。只准動成品資料夾裡的檔案。"""
    rp = os.path.realpath(os.path.expanduser(p or ""))
    if not rp.startswith(os.path.realpath(OUTPUT) + os.sep) or not os.path.isfile(rp) or not rp.lower().endswith(LIB_EXTS):
        raise ValueError("只能移動成品資料夾裡的檔案")
    with lock:
        if any(j["status"] in ("執行中", "取消中") for j in jobs + bjobs):
            raise ValueError("有工作正在跑，做完再清（避免移走它正在用的檔案）")
    base, ext = os.path.splitext(os.path.basename(rp))
    bin_dir, n = os.path.expanduser("~/.Trash"), 1
    dst = os.path.join(bin_dir, base + ext)
    while os.path.exists(dst):
        n += 1
        dst = os.path.join(bin_dir, f"{base} {n}{ext}")
    shutil.move(rp, dst)
    return dst


def ready_status():
    """每個功能的環境和模型裝好沒（只看檔案在不在、大小對不對），給設定頁和選單用。"""
    have = {}
    try:
        for f in json.load(open(os.path.join(STUDIO, "setup/models.json"), encoding="utf-8"))["files"]:
            p = os.path.join(STUDIO, f["dest"])
            have.setdefault(f["group"], []).append(os.path.isfile(p))
    except (OSError, ValueError, KeyError):
        pass
    g = lambda name: all(have.get(name) or [True])
    comfy = os.path.exists(PY_COMFY)
    ex = os.path.exists
    return {"image": comfy and g("image"), "video": comfy and g("video"), "music": comfy and g("music"), "sfx": ex(PY["sfx"]) and g("sfx"),
            "voice": ex(PY["vox"]) and g("voice-vox"), "voice_qwen": ex(PY["tts"]) and g("voice-zh"), "subs": g("ears"),
            "real": comfy and g("image") and g("video") and g("video-control"), "blender": ex(BLENDER),
            "talk": comfy and ex(PY["sfx"]) and ex("/opt/homebrew/lib/libespeak-ng.dylib")}


# ---------- 即時監看（Live）：ComfyUI 生成過程 + Blender 3D 快照 ----------
# ComfyUI：控制台自己連 ComfyUI 的 websocket（ComfyUI 會擋不同埠的網頁直連），收進度與預覽圖。
# Blender：腳本用 tools/3d/live_view.py 把每一步的快照寫到 AI素材/3d/_live/，狀態寫 logs/live/blender.json。
import base64, socket, struct
LIVE_DIR = os.path.join(STUDIO, "logs", "live")
os.makedirs(LIVE_DIR, exist_ok=True)
live = {"state": "idle", "prompt_id": None, "value": 0, "max": 0, "t0": 0, "t_end": 0, "queue": 0,
        "pv": None, "pv_n": 0, "frames": [], "finals": [], "last_video": None, "connected": False,
        "graph": None, "node": None, "steps": [], "title": ""}


def node_phase(ct):
    """ComfyUI 節點種類 → 白話的「現在在做什麼」。"""
    c = (ct or "").lower()
    if "loader" in c or "load" in c and "image" not in c:
        return "載入模型"
    if "loadimage" in c or c == "loadimage":
        return "讀起始圖"
    if "textencode" in c or "cliptext" in c or "encodeace" in c:
        return "讀提示詞"
    if "vaeencode" in c or "imagetovideo" in c or "i2v" in c:
        return "準備起始圖"
    if "sampler" in c:
        return "取樣（由模糊到清楚）"
    if "vaedecode" in c:
        return "解碼成畫面"
    if c.startswith("save") or "createvideo" in c or "combine" in c:
        return "存檔"
    return ct or ""


def live_phase():
    """現在這次生成在哪個階段＋取樣還要多久。收得到 executing 事件就照節點，收不到就照進度推。"""
    g, nid = live.get("graph") or {}, live.get("node")
    ct = ((g.get(str(nid)) or g.get(nid) or {}).get("class_type") if nid is not None and isinstance(g, dict) else None)
    v, m = live["value"], live["max"]
    if ct:
        ph = node_phase(ct)
    elif not m:
        ph = "準備中：載入模型、讀提示詞"
    elif v < m:
        ph = "取樣（由模糊到清楚）"
    else:
        ph = "最後一步：解碼成畫面、存檔"
    st, eta, per = live.get("steps") or [], None, None
    if len(st) >= 2 and st[-1][1] > st[0][1]:
        per = (st[-1][0] - st[0][0]) / (st[-1][1] - st[0][1])
        if m and v < m:
            eta = int(per * (m - v) - (time.time() - st[-1][0]))
    elif len(st) == 1 and m and v < m:
        per = (st[0][0] - live["t0"]) / max(1, st[0][1])   # 只有一步：用「開始到第一步」粗估（含載入，會偏長）
    return {"phase": ph, "node_class": ct, "step_sec": round(per, 1) if per else None,
            "eta": max(0, eta) if eta is not None else None}


def live_settings():
    return {"process_video": load_settings().get("process_video", False)}


def ws_open():
    s = socket.create_connection(("127.0.0.1", 8188), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    s.sendall((f"GET /ws?clientId=studio-live-{uuid.uuid4().hex[:8]} HTTP/1.1\r\nHost: 127.0.0.1:8188\r\n"
               f"Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    buf = b""
    while b"\r\n\r\n" not in buf:
        c = s.recv(4096)
        if not c:
            raise OSError("closed")
        buf += c
    head, rest = buf.split(b"\r\n\r\n", 1)
    if b" 101" not in head.split(b"\r\n")[0]:
        raise OSError("websocket 升級失敗")
    s.settimeout(60)
    return s, bytearray(rest)


def ws_send(s, op, payload=b""):  # 用戶端送出的框要加遮罩
    mask = os.urandom(4)
    head = bytes([0x80 | op, 0x80 | len(payload)]) + mask  # 只送 pong/close，長度一定 < 126
    s.sendall(head + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))


def ws_messages(s, buf):
    def need(n):
        while len(buf) < n:
            try:
                c = s.recv(1 << 16)
            except socket.timeout:
                continue
            if not c:
                raise EOFError
            buf.extend(c)
    parts, first_op = [], None
    while True:
        need(2)
        b0, b1 = buf[0], buf[1]
        op, fin, ln, off = b0 & 15, b0 >> 7, b1 & 127, 2
        if ln == 126:
            need(4); ln = struct.unpack(">H", bytes(buf[2:4]))[0]; off = 4
        elif ln == 127:
            need(10); ln = struct.unpack(">Q", bytes(buf[2:10]))[0]; off = 10
        mk = None
        if b1 & 128:
            need(off + 4); mk = bytes(buf[off:off + 4]); off += 4
        need(off + ln)
        payload = bytes(buf[off:off + ln]); del buf[:off + ln]
        if mk:
            payload = bytes(b ^ mk[i % 4] for i, b in enumerate(payload))
        if op == 9:
            ws_send(s, 10, payload[:120]); continue
        if op == 8:
            raise EOFError
        if op in (1, 2):
            first_op, parts = op, [payload]
        elif op == 0:
            parts.append(payload)
        if fin and first_op:
            yield first_op, b"".join(parts)
            first_op, parts = None, []


def live_frame_dir(pid):
    return os.path.join(LIVE_DIR, "comfy", f"{datetime.now():%Y%m%d}", (pid or "x")[:12])


def png_size(p):
    try:
        with open(p, "rb") as f:
            h = f.read(24)
        if h[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", h[16:24])
    except OSError:
        pass
    return None


def make_process_video(frames, finals):
    """把預覽圖（由模糊到清楚）接成短片，最後停在成品上。存到 AI素材/videos/process/日期/。"""
    imgs = [f for f in finals if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and os.path.isfile(f)]
    if len(frames) < 2 or not shutil.which("ffmpeg") and not os.path.exists("/opt/homebrew/bin/ffmpeg"):
        return None
    ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    final = imgs[0] if imgs else None
    w, h = (png_size(final) or (1024, 1024)) if final else (1024, 1024)
    w, h = min(w, 1920) // 2 * 2, min(h, 1920) // 2 * 2
    lst = os.path.join(os.path.dirname(frames[0]), "list.txt")
    with open(lst, "w") as f:
        for i, fr in enumerate(frames):
            f.write(f"file '{fr}'\nduration {0.45 if i else 0.6}\n")
        if final:
            f.write(f"file '{final}'\nduration 2.0\nfile '{final}'\n")
        else:
            f.write(f"file '{frames[-1]}'\nduration 1.2\nfile '{frames[-1]}'\n")
    outdir = os.path.join(OUTPUT, "videos", "process", f"{datetime.now():%Y-%m-%d}")
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f"過程_{datetime.now():%H%M%S}.mp4")
    vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p"
    r = subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-vf", vf,
                        "-c:v", "libx264", "-crf", "18", "-movflags", "+faststart", out], capture_output=True, timeout=300)
    return out if r.returncode == 0 and os.path.isfile(out) else None


def live_finish():
    frames, finals = list(live["frames"]), list(live["finals"])
    live.update(state="done", t_end=time.time(), node=None)
    rec_comfy_end("完成")
    if live_settings()["process_video"] and len(frames) >= 2:
        def job():
            v = make_process_video(frames, finals)
            if v:
                live["last_video"] = v
        threading.Thread(target=job, daemon=True).start()


def comfy_begin(pid):
    if live["state"] == "running" and (not pid or pid == live["prompt_id"]):
        return
    if live["state"] == "running":
        live_finish()
    live.update(state="running", prompt_id=pid, value=0, max=0, t0=time.time(), frames=[], finals=[], last_ev=time.time(),
                node=None, steps=[], graph=None, last_video=None)
    rec_comfy_start(pid)


def comfy_queue_watch():
    """每秒看一次 ComfyUI 的佇列：工作一進「執行中」就開始顯示（不用等第一個進度），也拿到工作流程來判斷階段。
    ComfyUI 的開始／節點訊息只送給送出工作的那個連線，控制台不一定收得到，所以靠佇列補。"""
    while True:
        time.sleep(1)
        if not live["connected"]:
            continue
        try:
            q = json.loads(urllib.request.urlopen(COMFY + "/queue", timeout=3).read())
        except Exception:
            continue
        run = [it for it in q.get("queue_running", []) if len(it) > 2]
        live["queue"] = len(run) + len(q.get("queue_pending", []))
        if not run:
            continue
        pid, g = run[0][1], run[0][2]
        if live["state"] != "running" or live["prompt_id"] != pid:
            comfy_begin(pid)
        if live["prompt_id"] == pid and not live.get("graph"):
            live["graph"] = g


def comfy_finish_watch():
    """用 ComfyUI 的佇列判斷這次生成結束了沒（結束訊息收不到時的備案），並從歷史紀錄補上成品檔。"""
    while True:
        time.sleep(1)
        pid = live["prompt_id"]
        if live["state"] != "running" or time.time() - live.get("last_ev", 0) < 2.5:
            continue
        try:
            q = json.loads(urllib.request.urlopen(COMFY + "/queue", timeout=5).read())
            if any(len(it) > 1 and it[1] == pid for it in q.get("queue_running", [])):
                continue
            h = json.loads(urllib.request.urlopen(f"{COMFY}/history/{pid}", timeout=5).read()).get(pid) or {}
        except Exception:
            continue
        if live["state"] != "running" or live["prompt_id"] != pid:
            continue
        for node in (h.get("outputs") or {}).values():
            for k in ("images", "gifs", "video", "videos"):
                for it in node.get(k) or []:
                    if isinstance(it, dict) and it.get("type") == "output" and it.get("filename"):
                        fp = os.path.join(OUTPUT, it.get("subfolder") or "", it["filename"])
                        if fp not in live["finals"]:
                            live["finals"].append(fp)
                            rec_comfy_final(fp)
        if (h.get("status") or {}).get("status_str", "success") == "success":
            live_finish()
        else:
            live.update(state="done", t_end=time.time())
            rec_comfy_end("失敗")


def comfy_watch():
    while True:
        if not comfy_up():
            live["connected"] = False
            time.sleep(3)
            continue
        try:
            s, buf = ws_open()
            live["connected"] = True
            for op, data in ws_messages(s, buf):
                if op == 2 and len(data) > 8:
                    ev = struct.unpack(">I", data[:4])[0]
                    if ev == 1:
                        img = data[8:]
                    elif ev == 4:
                        ml = struct.unpack(">I", data[4:8])[0]; img = data[8 + ml:]
                    else:
                        continue
                    live["pv"] = img; live["pv_n"] += 1; live["last_ev"] = time.time()
                    if live["state"] == "running":
                        d = live_frame_dir(live["prompt_id"]); os.makedirs(d, exist_ok=True)
                        p = os.path.join(d, f"{len(live['frames']):04d}.{'png' if img[:4] == b'\x89PNG' else 'jpg'}")
                        with open(p, "wb") as f:
                            f.write(img)
                        live["frames"].append(p)
                        rec_comfy_frame(p)
                    continue
                try:
                    m = json.loads(data)
                except ValueError:
                    continue
                t, d = m.get("type"), m.get("data") or {}
                if t == "status":
                    live["queue"] = ((d.get("status") or {}).get("exec_info") or {}).get("queue_remaining", 0)
                elif t == "execution_start":
                    comfy_begin(d.get("prompt_id"))
                elif t == "progress":
                    # 開始／結束訊息只送給送出工作的那個連線（腳本送的看不到），所以用「進度」判斷開始
                    comfy_begin(d.get("prompt_id"))
                    v, mx = d.get("value", 0), d.get("max", 0)
                    if mx != live["max"] or v < live["value"]:
                        live["steps"] = []          # 換了一個取樣節點（例如音樂、兩段取樣）：重算每步時間
                    if not live["steps"] or live["steps"][-1][1] != v:
                        live["steps"].append((time.time(), v))
                    live.update(value=v, max=mx, last_ev=time.time())
                elif t == "executing" and d.get("node") is not None:
                    comfy_begin(d.get("prompt_id"))
                    live["node"] = d.get("node")
                elif t == "executed":
                    for k in ("images", "gifs", "video", "videos"):
                        for it in (d.get("output") or {}).get(k) or []:
                            if isinstance(it, dict) and it.get("type") == "output" and it.get("filename"):
                                live["finals"].append(os.path.join(OUTPUT, it.get("subfolder") or "", it["filename"]))
                                rec_comfy_final(live["finals"][-1])
                elif t in ("execution_success", "execution_error", "execution_interrupted") and live["state"] == "running":
                    if t != "execution_success":
                        live.update(state="done", t_end=time.time())
                        rec_comfy_end("失敗" if t == "execution_error" else "中斷")
                    else:
                        live_finish()
                elif t == "executing" and d.get("node") is None and live["state"] == "running":
                    live_finish()
        except (OSError, EOFError, ValueError):
            pass
        live["connected"] = False
        time.sleep(2)


def blender_live():
    try:
        st = json.load(open(os.path.join(LIVE_DIR, "blender.json")))
    except (OSError, ValueError):
        return None
    st["age"] = int(time.time() - st.get("t", 0))
    keep = lambda p: p and allowed_path(p) and os.path.isfile(p)
    st["image"] = st.get("image") if keep(st.get("image")) else None
    st["history"] = [h for h in st.get("history", []) if keep(h.get("image"))][-40:]
    st["frames"] = [p for p in st.get("frames") or [] if keep(p)]
    return st


# ---------- 錄影模式：每次生成都自動錄（畫面＋當次用的提示詞），只放在 logs/live/recordings，不進 AI素材 ----------
# 想留下來才按「💾 存到 AI素材」，做成 MP4（附同名 .txt 提示詞）存到 AI素材/videos/錄影/日期/。
REC_DIR = os.path.join(LIVE_DIR, "recordings")
os.makedirs(REC_DIR, exist_ok=True)
rec_lock = threading.Lock()
recs = {}                       # 錄製中或最近讀過的錄影
rec_cur = {"ai": None}          # 目前 ComfyUI 這次執行的錄影 id
PROMPT_KEYS = ("text", "prompt", "tags", "lyrics", "positive", "negative", "text_g", "text_l", "caption")
PARAM_KEYS = ("seed", "noise_seed", "steps", "cfg", "width", "height", "length", "batch_size", "seconds", "bpm",
              "sampler_name", "scheduler", "denoise", "fps", "frame_rate", "unet_name", "ckpt_name", "model_name")


def rec_file(rid):
    return os.path.join(REC_DIR, re.sub(r"[^\w\-]", "_", rid)[:80] + ".json")


def rec_save(r):
    tmp = rec_file(r["id"]) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(r, f, ensure_ascii=False)
    os.replace(tmp, rec_file(r["id"]))


def rec_load(rid):
    with rec_lock:
        if rid in recs:
            return recs[rid]
    try:
        return json.load(open(rec_file(rid)))
    except (OSError, ValueError):
        return None


def graph_text(g):
    """從 ComfyUI 的工作流程抓出提示詞與主要參數，讓使用者知道「這樣寫會得到什麼」。"""
    texts, params = [], {}
    for nid, n in sorted((g or {}).items(), key=lambda kv: str(kv[0])):
        if not isinstance(n, dict):
            continue
        ct = n.get("class_type", "")
        for k, v in (n.get("inputs") or {}).items():
            if isinstance(v, str) and k in PROMPT_KEYS and len(v.strip()) > 1:
                texts.append(f"【{ct} · {k}】\n{v.strip()}")
            elif k in PARAM_KEYS and isinstance(v, (int, float, str)) and not isinstance(v, bool) and str(v).strip():
                params.setdefault(k, v)
    out = "\n\n".join(texts) or "（這次沒有文字提示詞，例如只有圖生圖或後製）"
    if params:
        out += "\n\n【參數】\n" + "\n".join(f"{k} = {v}" for k, v in params.items())
    return out


def rec_comfy_prompt(rid, pid):
    for _ in range(15):
        try:
            q = json.loads(urllib.request.urlopen(COMFY + "/queue", timeout=5).read())
            g = next((it[2] for it in q.get("queue_running", []) + q.get("queue_pending", [])
                      if len(it) > 2 and it[1] == pid), None)
            if g is None:
                h = json.loads(urllib.request.urlopen(f"{COMFY}/history/{pid}", timeout=5).read())
                g = (h.get(pid) or {}).get("prompt", [None, None, None])[2]
            if g:
                with rec_lock:
                    r = recs.get(rid)
                    if r is not None:
                        r["prompt"] = graph_text(g)
                        if r["title"].startswith("ComfyUI 生成"):   # 腳本送的工作：用提示詞開頭當標題
                            first = next((ln for ln in r["prompt"].splitlines()[1:] if ln.strip()), "")
                            if first and not first.startswith("（"):
                                r["title"] = "生成：" + (first[:36] + "…" if len(first) > 36 else first)
                        rec_save(r)
                return
        except Exception:
            pass
        time.sleep(1)


def rec_comfy_start(pid):
    with lock:
        j = current["job"]
        title = j["title"] if j else "ComfyUI 生成（腳本或 ComfyUI 網頁送出的）"
    rid = f"ai_{datetime.now():%Y%m%d_%H%M%S}_{(pid or 'x')[:8]}"
    r = {"id": rid, "kind": "ai", "title": title, "prompt": "（讀取中…）", "t0": time.time(), "t_end": None,
         "state": "錄影中", "frames": [], "finals": []}
    with rec_lock:
        recs[rid] = r
        rec_cur["ai"] = rid
        rec_save(r)
    threading.Thread(target=rec_comfy_prompt, args=(rid, pid), daemon=True).start()


def rec_comfy_frame(p):
    with rec_lock:
        r = recs.get(rec_cur["ai"] or "")
        if r is None:
            return
        r["frames"].append({"p": p, "t": round(time.time() - r["t0"], 2), "msg": f"第 {live['value']}/{live['max']} 步" if live["max"] else ""})
        if len(r["frames"]) % 10 == 0:
            rec_save(r)


def rec_comfy_final(p):
    with rec_lock:
        r = recs.get(rec_cur["ai"] or "")
        if r is not None and p not in r["finals"]:
            r["finals"].append(p)


def rec_comfy_end(state):
    with rec_lock:
        r = recs.get(rec_cur["ai"] or "")
        if r is None or r["state"] != "錄影中":
            return
        r.update(state=state, t_end=time.time())
        for f in r["finals"]:   # 最後停在成品（預覽圖解析度低）
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and os.path.isfile(f):
                r["frames"].append({"p": f, "t": round(r["t_end"] - r["t0"], 2), "msg": "成品：" + os.path.basename(f)})
        rec_save(r)


def rec_blender_watch():
    """Blender 腳本每拍一張（tools/3d/live_view.py），就記進那一次的錄影。"""
    status, last = os.path.join(LIVE_DIR, "blender.json"), 0
    while True:
        time.sleep(0.5)
        try:
            m = os.path.getmtime(status)
            if m == last:
                continue
            last = m
            st = json.load(open(status))
        except (OSError, ValueError):
            continue
        d = st.get("dir") or ""
        if not d:
            continue
        rid = "bl_" + os.path.basename(d.rstrip("/"))
        r = rec_load(rid) or {"id": rid, "kind": "blender", "title": st.get("title") or "Blender",
                              "prompt": st.get("prompt") or "", "t0": st.get("t0") or st.get("t") or time.time(),
                              "t_end": None, "state": "錄影中", "frames": [], "finals": []}
        seen = {f["p"] for f in r["frames"]}
        for h in st.get("history") or []:
            p = h.get("image")
            if p and p not in seen and os.path.isfile(p):
                r["frames"].append({"p": p, "t": round((h.get("t") or st.get("t", time.time())) - r["t0"], 2),
                                    "msg": f"{h.get('step', '')}. {h.get('msg', '')}"})
                seen.add(p)
        p = st.get("image")
        if p and p not in seen and os.path.isfile(p):
            r["frames"].append({"p": p, "t": round(st.get("t", time.time()) - r["t0"], 2), "msg": st.get("msg", "")})
        turn = [f for f in st.get("frames") or [] if f not in seen and os.path.isfile(f)]
        for k, f in enumerate(turn):   # 轉一圈的格子拍得很快，輪詢會漏，用完整清單補上（每格約 0.12 秒）
            r["frames"].append({"p": f, "t": round(st.get("t", time.time()) - r["t0"] - (len(turn) - 1 - k) * 0.12, 2),
                                "msg": f"轉一圈（{k + 1}/{len(turn)}）"})
            seen.add(f)
        if st.get("prompt"):
            r["prompt"] = st["prompt"]
        r["frames"].sort(key=lambda f: f["t"])
        if st.get("state") == "done":
            r.update(state="完成", t_end=st.get("t"))
        with rec_lock:
            recs[rid] = r
            rec_save(r)


def rec_list(kind, limit=60):
    out = []
    for p in sorted((os.path.join(REC_DIR, f) for f in os.listdir(REC_DIR) if f.endswith(".json")),
                    key=os.path.getmtime, reverse=True):
        try:
            r = json.load(open(p))
        except (OSError, ValueError):
            continue
        if kind and r.get("kind") != kind or not r.get("frames"):
            continue
        end = r.get("t_end") or (r["t0"] + (r["frames"][-1]["t"] if r["frames"] else 0))
        out.append({"id": r["id"], "kind": r["kind"], "title": r["title"], "state": r["state"], "n": len(r["frames"]),
                    "time": datetime.fromtimestamp(r["t0"]).strftime("%m-%d %H:%M"), "dur": int(max(0, end - r["t0"])),
                    "prompt": (r.get("prompt") or "")[:160]})
        if len(out) >= limit:
            break
    return out


def rec_frame_ok(p):
    rp = os.path.realpath(p)
    return os.path.isfile(rp) and any(rp.startswith(os.path.realpath(b) + os.sep) for b in (LIVE_DIR, OUTPUT))


def rec_export(rid, speed=1.0):
    """把一次錄影做成 MP4：照真實時間播（每格最長 3 秒），最後停在成品 2 秒；提示詞存成同名 .txt。"""
    r = rec_load(rid)
    if not r or not r.get("frames"):
        raise ValueError("找不到這段錄影")
    ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    if not os.path.exists(ff):
        raise ValueError("找不到 ffmpeg")
    speed = speed if speed in (1, 2, 4) else 1
    fr = [f for f in r["frames"] if rec_frame_ok(f["p"])]
    finals = [f for f in r.get("finals", []) if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and rec_frame_ok(f)]
    if not fr:
        raise ValueError("錄影的畫面檔已經不在了")
    last = finals[0] if finals else fr[-1]["p"]
    w, h = png_size(last) or png_size(fr[-1]["p"]) or (1280, 720)
    w, h = min(w, 1920) // 2 * 2, min(h, 1920) // 2 * 2
    tmpd = os.path.join(REC_DIR, "_export"); os.makedirs(tmpd, exist_ok=True)
    lst = os.path.join(tmpd, rid + ".txt")
    with open(lst, "w") as f:
        for i, x in enumerate(fr):
            nxt = fr[i + 1]["t"] if i + 1 < len(fr) else x["t"] + 1.0
            f.write(f"file '{x['p']}'\nduration {min(3.0, max(0.05, nxt - x['t'])) / speed:.3f}\n")
        f.write(f"file '{last}'\nduration 2.0\nfile '{last}'\n")
    slug = re.sub(r"[^\w\-]+", "_", r["title"])[:40].strip("_") or "錄影"
    outdir = os.path.join(OUTPUT, "videos", "錄影", f"{datetime.now():%Y-%m-%d}")
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f"{slug}_{datetime.now():%H%M%S}{'' if speed == 1 else f'_{speed}x'}.mp4")
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,"
          "fps=30,format=yuv420p")
    p = subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-vf", vf,
                        "-c:v", "libx264", "-crf", "18", "-movflags", "+faststart", out], capture_output=True, timeout=900)
    if p.returncode != 0 or not os.path.isfile(out):
        raise ValueError("影片製作失敗：" + p.stderr.decode("utf-8", "replace")[-300:])
    with open(out[:-4] + ".txt", "w") as f:
        f.write(f"{r['title']}\n錄於 {datetime.fromtimestamp(r['t0']):%Y-%m-%d %H:%M:%S}，{len(fr)} 格\n\n{r.get('prompt') or ''}\n")
    return out


def live_status():
    with lock:
        j = current["job"]
        job = {"title": j["title"], "kind": j["kind"], "comfy": bool(j.get("comfy")), "progress": progress(j),
               "last": (tail(j["log"]) or [""])[-1][:160] if j.get("log") else ""} if j else None
    el = (live["t_end"] if live["state"] == "done" else time.time()) - live["t0"] if live["t0"] else 0
    rid = rec_cur.get("ai")
    title = (recs.get(rid) or {}).get("title", "") if rid else ""
    return {"comfy": {k: live[k] for k in ("state", "value", "max", "queue", "pv_n", "connected", "last_video")}
            | {"elapsed": int(el), "frames": len(live["frames"]), "title": title,
               "ago": int(time.time() - live["t_end"]) if live["state"] == "done" and live["t_end"] else None}
            | (live_phase() if live["state"] == "running" else {}),
            "job": job, "blender": blender_live(), "settings": live_settings()}


# ---------- 清除紀錄：工作佇列、錄影、Blender 指令紀錄（只刪紀錄與暫存畫面；AI素材 裡的成品不動） ----------
ACTIVE = ("排隊中", "執行中", "取消中")


def inside(p, base):
    rp, rb = os.path.realpath(p), os.path.realpath(base)
    return rp.startswith(rb + os.sep)


def history_clear(jid=None):
    with lock:
        drop = [j for j in jobs if j.get("status") not in ACTIVE and (jid is None or j["id"] == jid)]
        for j in drop:
            jobs.remove(j)
    for j in drop:
        lg = j.get("log") or ""
        if lg and inside(lg, LOGDIR) and os.path.isfile(lg):
            os.remove(lg)
    save_history()
    return len(drop)


def rec_delete(rid):
    r = rec_load(rid)
    if not r or r.get("state") == "錄影中":
        return False
    for f in r.get("frames") or []:              # ComfyUI 每一步的預覽圖（只在 logs/live 裡）
        p = f.get("p") or ""
        if inside(p, LIVE_DIR) and os.path.isfile(p):
            os.remove(p)
            try:
                os.rmdir(os.path.dirname(p))
            except OSError:
                pass
    if r.get("kind") == "blender":               # Blender 快照資料夾（AI素材/3d/_live/<這一次>）
        live3d = os.path.join(OUTPUT, "3d", "_live")
        dirs = {os.path.dirname(f.get("p") or "") for f in r.get("frames") or []}
        for d in dirs:
            if d and inside(d, live3d) and os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
        st = os.path.join(LIVE_DIR, "blender.json")
        try:
            if os.path.realpath(json.load(open(st)).get("dir") or "x") in {os.path.realpath(d) for d in dirs}:
                os.remove(st)                    # 面板正顯示這一次 → 回到待命
        except (OSError, ValueError):
            pass
    with rec_lock:
        recs.pop(rid, None)
        if rec_cur.get("ai") == rid:
            rec_cur["ai"] = None
    try:
        os.remove(rec_file(rid))
    except OSError:
        pass
    return True


# ---------- 🧊 Blender 指令（背景 Blender 工作佇列＋連到 Blender 視窗的 MCP 外掛） ----------
# 背景工作：系統的 Blender -b --factory-startup --disable-autoexec 執行 tools/3d/blender_ops.py；
# 用 macOS sandbox-exec 包起來：家目錄裡只准寫成品資料夾 3d/blender-console、3d/_live 和即時監看狀態，不准連網路，
# 所以就算是下載來的 .blend 或自己打的 Python，也改不到、蓋不掉原本的檔案。
BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
BLENDER_APP = BLENDER.split(".app/")[0] + ".app" if ".app/" in BLENDER else "Blender"
BL_OPS = os.path.join(STUDIO, "tools", "3d", "blender_ops.py")
BL_LOG = os.path.join(STUDIO, "logs", "blender_console")
BL_HIST = os.path.join(STUDIO, "logs", "blender_console_history.json")
BL_JOBS = os.path.join(BL_LOG, "jobs.json")
BL_EXTS = (".blend", ".glb")
SANDBOX = "/usr/bin/sandbox-exec"
MCP_PORT = int(os.environ.get("BLENDER_MCP_PORT", "9876"))
os.makedirs(os.path.join(BL_LOG, "specs"), exist_ok=True)
bjobs = []
bcur = {"proc": None, "job": None}
bl_lock = threading.Lock()          # 同一時間只跑一個 Blender（背景工作或讀取檔案資訊）
bl_cache = {}                       # 檔案資訊快取：(路徑, 修改時間, 大小) → 結果
BL_NOISE = re.compile(r"^\s*\||Dependency cycle|dependency cycles|^\s*$|^Fra:\d+|^Read prefs|^Color management|"
                      r"^\d\d:\d\d\.\d+\s+(depsgraph|blend|render|eevee|gpu)\s|\.thumbnails/|^Blender quit")
BL_OPS_ZH = {"turntable": "轉台預覽", "render_action": "渲染動作分格", "export_glb": "匯出 .glb", "verify_glb": "驗收 .glb",
             "measure": "量測動作", "python": "Python 指令（背景）"}
BL_RES = ["640x480", "960x640", "1280x720", "1920x1080", "1080x1920"]
BL_VIEWS = {"side": "側面", "front": "正面", "34": "3/4 斜角", "back": "背面", "top": "俯視"}


def bl_roots():
    return [(os.path.realpath(os.path.join(STUDIO, "projects")), "專案"), (os.path.realpath(os.path.join(OUTPUT, "3d")), "AI素材/3d")]


def bl_out():
    return os.path.join(OUTPUT, "3d", "blender-console", datetime.now().strftime("%Y-%m-%d"))


def bl_target(p):
    """目標檔案只能是允許的資料夾裡的 .blend／.glb（解開捷徑與 .. 之後再檢查）。不合格回傳 None。"""
    if not isinstance(p, str) or not p or "\x00" in p:
        return None
    rp = os.path.realpath(os.path.expanduser(p))
    if not rp.lower().endswith(BL_EXTS) or not os.path.isfile(rp):
        return None
    return rp if any(rp.startswith(r + os.sep) for r, _ in bl_roots()) else None


def bl_files(limit=400):
    found = []
    for root, label in bl_roots():
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x not in ("_live", "_console", "node_modules")]
            for f in files:
                if f.lower().endswith(BL_EXTS) and not f.startswith("."):
                    p = os.path.join(d, f)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    found.append({"path": p, "name": os.path.relpath(p, root), "root": label, "bytes": st.st_size,
                                  "mtime": st.st_mtime, "time": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                                  "ext": os.path.splitext(f)[1].lower()})
    found.sort(key=lambda x: -x["mtime"])
    return found[:limit]


def bl_sandbox_profile():
    """產生沙盒規則：家目錄裡只准寫這幾個地方；全部不准連網路。"""
    home = os.path.realpath(os.path.expanduser("~"))
    allow = [os.path.join(OUTPUT, "3d", "blender-console"), os.path.join(OUTPUT, "3d", "_live"), LIVE_DIR,
             os.path.join(home, "Library", "Caches")]
    for a in allow:
        os.makedirs(a, exist_ok=True)
    q = lambda s: '"' + os.path.realpath(s).replace("\\", "\\\\").replace('"', '\\"') + '"'
    rules = ["(version 1)", "(allow default)", "(deny network*)", "(allow network* (local unix))",
             f"(deny file-write* (subpath {q(home)}))"] + [f"(allow file-write* (subpath {q(a)}))" for a in allow]
    out = os.path.realpath(OUTPUT)
    if not (out + os.sep).startswith(home + os.sep):   # 成品放在外接硬碟：那顆硬碟上也只准寫這兩個資料夾
        rules.insert(4, f"(deny file-write* (subpath {q(out)}))")
    path = os.path.join(BL_LOG, "sandbox.sb")
    with open(path, "w") as f:
        f.write("\n".join(rules) + "\n")
    return path


def bl_argv(op, target, spec_path):
    argv = [BLENDER, "-b", "--factory-startup", "--disable-autoexec", "-noaudio", "--python-exit-code", "1"]
    if target.lower().endswith(".blend"):
        argv.append(target)
    argv += ["-P", BL_OPS, "--", op, spec_path]
    if os.path.exists(SANDBOX):
        argv = [SANDBOX, "-f", bl_sandbox_profile()] + argv
    return argv


def bl_env():
    env = dict(os.environ, PYTHONUNBUFFERED="1", STUDIO_JOB=job["id"], PYTHONDONTWRITEBYTECODE="1", AI_OUTPUT=OUTPUT, AI_STUDIO=STUDIO)
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    return env


def bl_spec(jid, op, target, params, title):
    spec = {"target": target, "out_dir": bl_out(), "stamp": datetime.now().strftime("%Y%m%d_%H%M%S"), "title": title,
            "params": params, "op": op}
    p = os.path.join(BL_LOG, "specs", f"{datetime.now():%Y%m%d_%H%M%S}_{op}_{jid}.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)
    return p, spec


def read_text(path, limit=400000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - limit))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def bl_lines(path, n=200):
    """紀錄的最後 n 行，濾掉 Blender 一大堆「依賴循環」之類的雜訊和內部標記。"""
    out = []
    for l in re.split(r"[\r\n]+", read_text(path)):
        if BL_NOISE.search(l) or l.startswith("@@RESULT@@"):
            continue
        if l.startswith("@@PROGRESS@@"):
            continue
        out.append(l[:600])
    return out[-n:]


def bl_parse(path):
    """從紀錄找最後的結果 JSON 與進度。"""
    res, prog = None, None
    for l in re.split(r"[\r\n]+", read_text(path, 4_000_000)):
        if l.startswith("@@RESULT@@ "):
            try:
                res = json.loads(l[11:])
            except ValueError:
                pass
        elif l.startswith("@@PROGRESS@@ "):
            m = re.match(r"@@PROGRESS@@ (\d+)/(\d+) ?(.*)", l)
            if m:
                prog = {"i": int(m.group(1)), "n": int(m.group(2)), "msg": m.group(3)}
    return res, prog


def other_blender_bg():
    """有沒有別的背景 Blender（例如在終端機或 Claude 跑的 Blender -b）正在跑。"""
    mine = bcur["proc"].pid if bcur["proc"] else -1
    for line in sh(["ps", "-axo", "pid=,args="]).splitlines():
        bits = line.strip().split(None, 1)
        if len(bits) == 2 and "MacOS/Blender" in bits[1] and re.search(r"\s(-b|--background)(\s|$)", bits[1]) \
                and int(bits[0]) != mine and "sandbox-exec" not in bits[1] and "heavy.py" not in bits[1]:
            return int(bits[0])
    return None


def bl_gate(check_queue=True):
    """回傳「現在不能跑 Blender」的原因；可以跑就回傳 None。"""
    if comfy_up() and comfy_busy():
        return "ComfyUI 正在生成（16GB 記憶體不夠同時跑 Blender）"
    with lock:
        if current["job"] is not None:
            return "控制台有其他生成工作在跑（" + current["job"]["title"] + "）"
    if check_queue and bcur["job"] is not None:
        return "已經有一個 Blender 工作在跑"
    pid = other_blender_bg()
    if pid:
        return f"已經有另一個背景 Blender 在跑（PID {pid}）"
    return None


def bl_running():
    return bcur["job"] is not None


def bl_save():
    with lock:
        data = [{k: v for k, v in j.items() if k not in ("argv",)} for j in bjobs[-100:]]
    tmp = BL_JOBS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, BL_JOBS)


def bl_load():
    try:
        for j in json.load(open(BL_JOBS, encoding="utf-8")):
            if j.get("status") in ("排隊中", "執行中", "取消中"):
                j["status"] = "已中斷"
            bjobs.append(j)
    except Exception:
        pass


def hist_load():
    try:
        h = json.load(open(BL_HIST, encoding="utf-8"))
        return h if isinstance(h, list) else []
    except Exception:
        return []


def hist_add(entry):
    with lock:
        h = [x for x in hist_load() if x.get("id") != entry.get("id")]
        h.insert(0, entry)
        h = h[:50]
        tmp = BL_HIST + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(h, f, ensure_ascii=False, indent=1)
        os.replace(tmp, BL_HIST)


def hist_update(hid, **kw):
    with lock:
        h = hist_load()
        for x in h:
            if x.get("id") == hid:
                x.update(kw)
        with open(BL_HIST, "w", encoding="utf-8") as f:
            json.dump(h[:50], f, ensure_ascii=False, indent=1)


def bl_make_job(op, target, p):
    """檢查參數、組成工作。回傳 job 或丟出 ValueError（中文訊息）。"""
    if op not in BL_OPS_ZH:
        raise ValueError("不認得的 Blender 指令")
    name = os.path.basename(target)
    params = {}
    if op == "turntable":
        params["frames"] = clamp(p.get("frames"), 8, 120, 36)
        title = f"轉台預覽 · {name}（{params['frames']} 張）"
    elif op in ("render_action", "measure"):
        act = str(p.get("action") or "").strip()[:120]
        if not act:
            raise ValueError("請選一個動作")
        params["action"] = act
        if op == "render_action":
            params["view"] = p.get("view") if p.get("view") in BL_VIEWS else "side"
            params["res"] = p.get("res") if p.get("res") in BL_RES else "960x640"
            params["engine"] = "workbench" if p.get("engine") == "workbench" else "eevee"
            title = f"渲染動作分格 · {act} · {BL_VIEWS[params['view']]}（{params['res']}）"
        else:
            bones = str(p.get("bones") or "").strip()[:600]
            if bones and not re.fullmatch(r"[\w.\-\s,:]+", bones):
                raise ValueError("骨頭名稱只能有英數字、點、底線、減號，用逗號分開")
            params["bones"] = bones
            title = f"量測動作 · {act}"
    elif op == "export_glb":
        acts = p.get("actions") or []
        if not isinstance(acts, list) or not all(isinstance(a, str) and len(a) <= 120 for a in acts):
            raise ValueError("動作清單格式不對")
        params["actions"] = acts[:100]
        params["deform_only"] = bool(p.get("deform_only", True))
        title = f"匯出 .glb · {name}（{'、'.join(acts) if acts else '全部動作'}）"
    elif op == "verify_glb":
        if not target.lower().endswith(".glb"):
            raise ValueError("驗收只能選 .glb 檔")
        params["frames"] = clamp(p.get("frames"), 2, 12, 6)
        title = f"驗收 .glb · {name}"
    else:  # python
        code = p.get("code")
        if not isinstance(code, str) or not code.strip():
            raise ValueError("請輸入 Python 指令")
        if len(code) > 100_000:
            raise ValueError("指令太長（上限 10 萬字）")
        params["code"] = code
        title = f"Python 指令（背景）· {name}"
    jid = uuid.uuid4().hex[:8]
    spec_path, spec = bl_spec(jid, op, target, params, title)
    return {"id": jid, "op": op, "title": title, "target": target, "params": {k: v for k, v in params.items() if k != "code"},
            "status": "排隊中", "created": now(), "spec": spec_path, "out_dir": spec["out_dir"],
            "log": os.path.join(BL_LOG, f"{datetime.now():%Y%m%d_%H%M%S}_{op}_{jid}.log"), "outputs": [], "result": None,
            "argv": ["/usr/bin/python3", "-I", os.path.join(STUDIO, "tools", "heavy.py"), "--free"] + bl_argv(op, target, spec_path)}   # 全機排隊


def bl_worker():
    while True:
        with lock:
            job = next((j for j in bjobs if j["status"] == "排隊中"), None)
        if not job:
            time.sleep(1)
            continue
        why = bl_gate()
        if why:
            job["wait"] = why + "，做完會自動開始"
            time.sleep(3)
            continue
        job.pop("wait", None)
        bl_run(job)
        bl_save()


def bl_run(job):
    start = time.time()
    with open(job["log"], "a", encoding="utf-8") as log:
        def note(msg):
            log.write(f"[指揮台 {now()}] {msg}\n")
            log.flush()
        try:           # 檔名的時間和日期資料夾用「開始執行」的時間
            spec = json.load(open(job["spec"], encoding="utf-8"))
            spec.update(stamp=datetime.now().strftime("%Y%m%d_%H%M%S"), out_dir=bl_out())
            with open(job["spec"], "w", encoding="utf-8") as f:
                json.dump(spec, f, ensure_ascii=False, indent=1)
            job["out_dir"] = spec["out_dir"]
        except (OSError, ValueError):
            pass
        note("開始：" + job["title"] + ("（沙盒：只准寫成品資料夾、不連網路）" if os.path.exists(SANDBOX) else "（沒有 sandbox-exec，未加沙盒）"))
        with bl_lock:
            with lock:
                job.update(status="執行中", started=now())
            try:
                proc = subprocess.Popen(job["argv"], stdout=log, stderr=subprocess.STDOUT, cwd=BL_LOG, env=bl_env(),
                                        start_new_session=True)
            except Exception as e:
                with lock:
                    job.update(status="失敗", ended=now(), error=str(e))
                return
            with lock:
                job["pid"] = proc.pid
                bcur.update(proc=proc, job=job)
            rc = proc.wait()
            with lock:
                bcur.update(proc=None, job=None)
    res, _ = bl_parse(job["log"])
    if res is not None:   # 指令自己回報的成品（最準）
        outs = [p for p in (res.get("outputs") or []) if isinstance(p, str) and allowed_path(p) and os.path.isfile(p)]
    else:                 # 沒有回報（失敗或使用者的 Python）：列出這段時間在日期資料夾裡新出現的檔案
        outs = [p for p in collect(job["out_dir"], start + 1) if not p.endswith(".txt")]
    with lock:
        cancelled = job["status"] == "取消中"
        job.update(outputs=outs[:400], result=res, rc=rc, ended=now(), seconds=round(time.time() - start, 1))
        if cancelled:
            job["status"] = "已取消"
        elif rc == 0 and res is not None:
            job["status"] = "完成"
        else:
            job.update(status="失敗", error=f"結束代碼 {rc}，看下方紀錄")
    if job.get("hist"):
        hist_update(job["hist"], status=job["status"], rc=rc, seconds=job["seconds"])
    if job["status"] != "完成":   # 被取消或當掉時 Blender 來不及寫「結束」，幫即時監看收尾
        try:
            lp = os.path.join(LIVE_DIR, "blender.json")
            st = json.load(open(lp, encoding="utf-8"))
            if st.get("state") == "running" and st.get("title") == job["title"]:
                st.update(state="done", msg=job["status"], t=time.time())
                with open(lp + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(st, f, ensure_ascii=False)
                os.replace(lp + ".tmp", lp)
        except (OSError, ValueError):
            pass
    with open(job["log"], "a", encoding="utf-8") as log:
        log.write(f"[指揮台 {now()}] 結束：{job['status']}，結束代碼 {rc}，{job['seconds']} 秒，{len(outs)} 個檔案\n")
    notify("AI 工作室 · Blender", f"{job['title']}：{job['status']}")


def bl_cancel(jid):
    with lock:
        job = next((j for j in bjobs if j["id"] == jid), None)
        if not job:
            return "找不到"
        if job["status"] == "排隊中":
            job["status"] = "已取消"
            return "已取消"
        if job["status"] != "執行中" or bcur["job"] is not job:
            return "已結束，不用取消"
        job["status"] = "取消中"
        proc = bcur["proc"]
    try:
        os.killpg(proc.pid, signal.SIGTERM)   # 只停這項工作自己開的 Blender（和它叫的 ffmpeg）
    except Exception:
        pass
    def hard():
        time.sleep(8)
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
    threading.Thread(target=hard, daemon=True).start()
    return "取消中"


def bl_inspect(target):
    st = os.stat(target)
    key = (target, st.st_mtime, st.st_size)
    if key in bl_cache:
        return 200, bl_cache[key]
    why = bl_gate()
    if why:
        return 409, {"error": why + "，等一下再讀取檔案資訊"}
    if not bl_lock.acquire(blocking=False):
        return 409, {"error": "Blender 正在忙，等一下再讀取"}
    try:
        jid = uuid.uuid4().hex[:8]
        spec_path, _ = bl_spec(jid, "inspect", target, {}, "inspect")
        spec = json.load(open(spec_path, encoding="utf-8"))
        spec["out_dir"] = ""
        json.dump(spec, open(spec_path, "w", encoding="utf-8"), ensure_ascii=False)
        logp = os.path.join(BL_LOG, "inspect_last.log")
        t0 = time.time()
        with open(logp, "w", encoding="utf-8") as log:
            proc = subprocess.Popen(bl_argv("inspect", target, spec_path), stdout=log, stderr=subprocess.STDOUT, cwd=BL_LOG,
                                    env=bl_env(), start_new_session=True)
            with lock:
                bcur["inspect"] = proc
            try:
                rc = proc.wait(timeout=180)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                return 500, {"error": "讀取超過 3 分鐘，已停止"}
            finally:
                bcur.pop("inspect", None)
        res, _ = bl_parse(logp)
        if rc != 0 or not res:
            return 500, {"error": f"讀取失敗（結束代碼 {rc}）", "log": bl_lines(logp, 40)}
        res["seconds"] = round(time.time() - t0, 1)
        bl_cache[key] = res
        return 200, res
    finally:
        bl_lock.release()


def bl_status():
    with lock:
        lst = [{k: v for k, v in j.items() if k not in ("argv",)} for j in bjobs[-30:]]
    qpos = 0
    for j in lst:
        if j["status"] in ("執行中", "取消中"):
            j["tail"] = bl_lines(j["log"], 14)
            _, prog = bl_parse(j["log"])
            j["progress"] = prog
            try:
                j["elapsed"] = int(time.time() - datetime.strptime(j["started"], "%Y-%m-%d %H:%M:%S").timestamp())
            except Exception:
                j["elapsed"] = None
        elif j["status"] == "失敗":
            j["tail"] = bl_lines(j["log"], 14)
        if j["status"] == "排隊中":
            qpos += 1
            j["queue_pos"] = qpos
    return {"jobs": lst[::-1], "blender": os.path.exists(BLENDER), "sandbox": os.path.exists(SANDBOX),
            "out_dir": bl_out(), "gate": None if bl_running() else bl_gate(), "running": bl_running()}


# ---- 連到開著的 Blender 視窗（Blender MCP 外掛，127.0.0.1:9876，一個 JSON 送過去、一個 JSON 回來）----
def mcp_call(cmd, timeout=120):
    try:
        s = socket.create_connection(("127.0.0.1", MCP_PORT), timeout=2)
    except OSError:
        gui = any("MacOS/Blender" in l and not re.search(r"\s(-b|--background)(\s|$)", l)
                  for l in sh(["ps", "-axo", "args="]).splitlines())
        return {"running": False, "gui": gui, "message":
                ("Blender 視窗開著，但 MCP 外掛的伺服器沒啟動：在 Blender 的 3D 視窗按 N 開側邊欄 →「MCP for Blender」分頁 →"
                 "「Connect to MCP server」，再按一次「檢查連線」。") if gui else
                "Blender 視窗沒有開（或沒裝 Blender MCP 外掛）。可以先用「背景執行」模式，或按「開啟到 Blender 視窗」。"}
    try:
        s.settimeout(timeout)
        s.sendall(json.dumps(cmd).encode())
        buf = b""
        while True:
            c = s.recv(1 << 16)
            if not c:
                break
            buf += c
            try:
                return {"running": True, "reply": json.loads(buf.decode("utf-8"))}
            except (ValueError, UnicodeDecodeError):
                continue
        return {"running": True, "error": "Blender 沒有回應就斷線了"}
    except socket.timeout:
        return {"running": True, "error": f"等了 {timeout} 秒 Blender 都沒回應（可能還在算，或卡住了）"}
    except OSError as e:
        return {"running": True, "error": str(e)}
    finally:
        s.close()


def mcp_exec(code):
    pre = (f"import os, sys\nOUT_DIR = {json.dumps(bl_out())}\nos.makedirs(OUT_DIR, exist_ok=True)\n"
           f"SAVE_AS = os.path.join(OUT_DIR, 'gui_' + __import__('time').strftime('%Y%m%d_%H%M%S') + '.blend')\n"
           f"sys.path.insert(0, {json.dumps(os.path.join(STUDIO, 'tools', '3d'))})\n")
    t0 = time.time()
    r = mcp_call({"type": "execute_code", "params": {"code": pre + code}})
    r["seconds"] = round(time.time() - t0, 2)
    rep = r.pop("reply", None)
    if rep is not None:
        if rep.get("status") == "success":
            res = rep.get("result") or {}
            r.update(ok=True, stdout=res.get("result", "") if isinstance(res, dict) else str(res))
        else:
            msg = rep.get("message", "")
            try:
                d = json.loads(msg)
                r.update(ok=False, stderr=d.get("traceback") or d.get("message"), error=f"{d.get('exception_type', '錯誤')}：{d.get('message', '')}")
            except (ValueError, TypeError, AttributeError):
                r.update(ok=False, error=msg or "Blender 回報錯誤")
    return r


# ---------- 網頁伺服器 ----------
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".png": "image/png",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".mp3": "audio/mpeg", ".wav": "audio/wav",
        ".flac": "audio/flac", ".m4a": "audio/mp4", ".mp4": "video/mp4", ".mov": "video/quicktime", ".glb": "model/gltf-binary",
        ".srt": "text/plain; charset=utf-8", ".json": "application/json", ".csv": "text/csv; charset=utf-8"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def host_ok(self):  # 擋 DNS rebinding：只接受本機網址
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost")

    def same_origin(self):  # 會執行程式碼的請求：還要求瀏覽器標明是從控制台頁面本身送出的
        o, host = self.headers.get("Origin") or "", self.headers.get("Host") or ""
        sfs = self.headers.get("Sec-Fetch-Site")
        return bool(o) and o == "http://" + host and urlparse(o).hostname in ("127.0.0.1", "localhost") \
            and (sfs is None or sfs == "same-origin")

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.host_ok():
            return self.send(403, {"error": "只接受本機"})
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            return self.send(200, open(os.path.join(HERE, "index.html"), "rb").read(), MIME[".html"])
        if u.path == "/presets.json":
            return self.send(200, open(os.path.join(HERE, "presets.json"), "rb").read(), MIME[".json"])
        if u.path == "/api/status":
            seen["t"] = time.time()
            with lock:
                lst = [{**{k: v for k, v in j.items() if k not in ("argv", "ui")}, "reuse": bool(j.get("ui"))} for j in jobs[-40:]]
            qpos = 0
            for j in lst:
                if j["status"] in ("執行中", "取消中") or (j.get("error") and j["status"] == "失敗"):
                    j["tail"] = tail(j["log"])
                if j["status"] == "執行中":
                    j["progress"] = progress(j)
                if j["status"] == "排隊中":
                    qpos += 1
                    j["queue_pos"] = qpos
            return self.send(200, {"comfy": comfy_up(), "memory": memory(), "jobs": lst[::-1], "output": OUTPUT,
                                   "auto_close": AUTO_CLOSE, "disk_gb": disk_free(),
                                   "bl_active": sum(j["status"] in ("排隊中", "執行中", "取消中") for j in bjobs)})
        if u.path == "/api/live":
            seen["t"] = time.time()
            return self.send(200, live_status())
        if u.path == "/api/live/preview":
            if not live["pv"]:
                return self.send(404, {"error": "還沒有預覽"})
            return self.send(200, live["pv"], "image/png" if live["pv"][:4] == b"\x89PNG" else "image/jpeg")
        if u.path == "/api/rec/list":
            return self.send(200, rec_list(parse_qs(u.query).get("kind", [""])[0]))
        if u.path == "/api/rec/get":
            r = rec_load(parse_qs(u.query).get("id", [""])[0])
            if not r:
                return self.send(404, {"error": "找不到這段錄影"})
            return self.send(200, {**r, "frames": [{"i": i, "t": f["t"], "msg": f.get("msg", "")} for i, f in enumerate(r["frames"])],
                                   "live": r["state"] == "錄影中"})
        if u.path == "/api/rec/frame":
            q = parse_qs(u.query)
            r = rec_load(q.get("id", [""])[0])
            try:
                f = r["frames"][int(q.get("i", ["0"])[0])]["p"]
            except (TypeError, ValueError, IndexError, KeyError):
                return self.send(404, {"error": "沒有這一格"})
            if not rec_frame_ok(f):
                return self.send(404, {"error": "畫面檔不在了"})
            return self.serve_file(os.path.realpath(f))
        if u.path == "/api/files":
            return self.send(200, recent_files())
        if u.path == "/api/library":
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            return self.send(200, library(q.get("type", ""), q.get("q", "")[:200], clamp(q.get("offset"), 0, 10 ** 6, 0), clamp(q.get("limit"), 1, 200, 60)))
        if u.path == "/thumb":
            t = make_thumb(parse_qs(u.query).get("p", [""])[0])
            return self.serve_file(t) if t else self.send(404, {"error": "沒有縮圖"})
        if u.path == "/api/ready":
            return self.send(200, ready_status())
        if u.path == "/api/scenes":
            return self.send(200, scene_list())
        if u.path == "/api/job/ui":
            jid = parse_qs(u.query).get("id", [""])[0]
            with lock:
                j = next((x for x in jobs if x["id"] == jid), None)
            return self.send(200, {"kind": j["kind"], "ui": j["ui"]}) if j and j.get("ui") else self.send(404, {"error": "這一筆沒有留下設定（舊版做的）"})
        if u.path == "/model":   # 3D 檢視器讀模型：成品資料夾、上傳的，或專案裡的 .glb
            p = parse_qs(u.query).get("p", [""])[0]
            rp = bl_target(p) or (os.path.realpath(os.path.expanduser(p)) if p and allowed_path(p) else "")
            if not rp or not rp.lower().endswith(".glb") or not os.path.isfile(rp):
                return self.send(404, {"error": "找不到或不允許"})
            return self.serve_file(rp)
        if u.path.startswith("/lib/"):
            base = os.path.realpath(os.path.join(HERE, "lib"))
            rp = os.path.realpath(os.path.join(HERE, u.path.lstrip("/")))
            if not rp.startswith(base + os.sep) or not rp.endswith(".js") or not os.path.isfile(rp):
                return self.send(404, {"error": "not found"})
            return self.send(200, open(rp, "rb").read(), "text/javascript; charset=utf-8")
        if u.path == "/api/blender/files":
            return self.send(200, bl_files())
        if u.path == "/api/blender/status":
            seen["t"] = time.time()
            return self.send(200, bl_status())
        if u.path == "/api/blender/log":
            jid = parse_qs(u.query).get("id", [""])[0]
            with lock:
                j = next((x for x in bjobs if x["id"] == jid), None)
            return self.send(200, {"lines": bl_lines(j["log"], 200) if j else []})
        if u.path == "/api/blender/history":
            return self.send(200, hist_load())
        if u.path == "/api/log":
            jid = parse_qs(u.query).get("id", [""])[0]
            with lock:
                j = next((x for x in jobs if x["id"] == jid), None)
            return self.send(200, {"lines": tail(j["log"], 200) if j else []})
        if u.path == "/api/srt":
            v = parse_qs(u.query).get("video", [""])[0]
            if not allowed_path(v) or not os.path.isfile(v):
                return self.send(404, {"error": "找不到影片"})
            return self.send(200, find_srt(os.path.realpath(v)))
        if u.path == "/file":
            p = parse_qs(u.query).get("p", [""])[0]
            if not allowed_path(p) or not os.path.isfile(p):
                return self.send(404, {"error": "找不到或不允許"})
            return self.serve_file(os.path.realpath(p))
        self.send(404, {"error": "not found"})

    def serve_file(self, p):  # 支援 Range，Safari 播影片需要
        sz = os.path.getsize(p)
        ctype = MIME.get(os.path.splitext(p)[1].lower(), "application/octet-stream")
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        start, end = 0, sz - 1
        if rng and (rng.group(1) or rng.group(2)):
            if rng.group(1):
                start = int(rng.group(1))
                end = int(rng.group(2)) if rng.group(2) else sz - 1
            else:
                start = max(0, sz - int(rng.group(2)))
            end = min(end, sz - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{sz}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_POST(self):
        # 只接受本機網頁送來的請求：自訂標頭會讓別的網站的請求被瀏覽器擋下（CORS）
        if not self.host_ok() or self.headers.get("X-Studio") != "1":
            return self.send(403, {"error": "只接受指揮台頁面"})
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        if u.path == "/api/upload":
            if n > 2 * 1024 ** 3:
                return self.send(413, {"error": "檔案太大（上限 2GB）"})
            name = re.sub(r"[^\w.\-]+", "_", urllib.request.unquote(self.headers.get("X-Filename") or "upload"))[-80:]
            p = os.path.join(UPLOADS, f"{datetime.now():%Y%m%d_%H%M%S}_{name}")
            with open(p, "wb") as f:
                left = n
                while left > 0:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            return self.send(200, {"path": p})
        body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        if u.path == "/api/history/clear":
            return self.send(200, {"removed": history_clear(body.get("id") or None)})
        if u.path == "/api/rec/delete":
            ids = [body["id"]] if body.get("id") else [r["id"] for r in rec_list(body.get("kind") or None, 10 ** 6)]
            return self.send(200, {"removed": sum(rec_delete(str(i)) for i in ids)})
        if u.path == "/api/rec/save":
            try:
                out = rec_export(str(body.get("id") or ""), int(body.get("speed") or 1))
            except (ValueError, subprocess.TimeoutExpired) as e:
                return self.send(400, {"error": str(e)})
            return self.send(200, {"path": out})
        if u.path == "/api/jobs":
            jid = uuid.uuid4().hex[:8]
            try:
                title, argv, comfy, outdir = build(body.get("kind"), body.get("params") or {}, jid)
            except ValueError as e:
                return self.send(400, {"error": str(e)})
            job = {"id": jid, "kind": body.get("kind"), "title": title, "summary": ((body.get("params") or {}).get("text") or (body.get("params") or {}).get("theme") or "")[:80],
                   "status": "排隊中", "created": now(), "argv": argv, "comfy": comfy, "outdir": outdir,
                   "log": os.path.join(LOGDIR, f"{datetime.now():%Y%m%d_%H%M%S}_{jid}.log"), "outputs": [],
                   "est": int(estimate(body.get("kind"), body.get("params") or {}))}
            pr = body.get("params") or {}
            job["prompt"] = str(pr.get("text") or pr.get("tags") or pr.get("theme") or "")[:4000]
            if isinstance(body.get("ui"), dict) and len(json.dumps(body["ui"])) < 200_000:
                job["ui"] = body["ui"]   # 表單內容：之後可以「用同樣設定再做」
            with lock:
                jobs.append(job)
            save_history()
            return self.send(200, {"id": jid})
        if u.path.startswith("/api/blender/"):
            return self.blender_post(u.path, body)
        if u.path == "/api/trash":
            try:
                return self.send(200, {"to": trash(body.get("path"))})
            except (ValueError, OSError, shutil.Error) as e:
                return self.send(400, {"error": str(e)})
        if u.path == "/api/cancel":
            r = cancel(body.get("id"))
            save_history()
            return self.send(200, {"result": r})
        if u.path == "/api/comfy/start":
            return self.send(200, {"ok": comfy_start()})
        if u.path == "/api/comfy/stop":
            with lock:
                busy = current["job"] is not None and current["job"]["comfy"]
            if busy:
                return self.send(409, {"error": "有工作正在用 ComfyUI，先取消或等它跑完"})
            return self.send(200, {"result": comfy_stop()})
        if u.path == "/api/live/settings":
            cfg = load_settings(); cfg["process_video"] = bool(body.get("process_video"))
            with open(SETTINGS, "w") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=1)
            return self.send(200, live_settings())
        if u.path == "/api/settings":
            return self.send(*set_output(body.get("output")))
        if u.path == "/api/choose_folder":
            r = subprocess.run(["osascript", "-e", 'POSIX path of (choose folder with prompt "選擇成品要存放的資料夾")'],
                               capture_output=True, text=True, timeout=600)
            return self.send(200, {"path": r.stdout.strip().rstrip("/") if r.returncode == 0 else ""})
        if u.path == "/api/reveal":
            p = body.get("path") or OUTPUT
            if allowed_path(p) or p == OUTPUT:
                subprocess.run(["open", "-R", p] if os.path.isfile(p) else ["open", p])
            return self.send(200, {"ok": True})
        if u.path == "/api/shutdown":
            with lock:
                busy = any(j["status"] in ("排隊中", "執行中", "取消中") for j in jobs + bjobs)
            if busy and not body.get("force"):
                return self.send(409, {"error": "還有工作在跑或排隊"})
            if busy:
                for j in list(jobs):
                    if j["status"] in ("排隊中", "執行中"):
                        cancel(j["id"])
                for j in list(bjobs):
                    if j["status"] in ("排隊中", "執行中"):
                        bl_cancel(j["id"])
                bl_save()
            r = comfy_stop()
            save_history()
            self.send(200, {"result": r})
            threading.Thread(target=lambda: (time.sleep(0.5), os._exit(0)), daemon=True).start()
            return
        self.send(404, {"error": "not found"})

    def blender_post(self, path, body):
        if path == "/api/blender/history/clear":
            with lock:
                with open(BL_HIST, "w", encoding="utf-8") as f:
                    json.dump([], f)
            return self.send(200, {"ok": True})
        if path == "/api/blender/inspect":
            t = bl_target(body.get("target"))
            if not t:
                return self.send(400, {"error": "只能選 ~/ai-studio/projects 或 AI素材/3d 裡的 .blend／.glb"})
            return self.send(*bl_inspect(t))
        if path == "/api/blender/jobs":
            op = body.get("op")
            if op == "python" and not self.same_origin():
                return self.send(403, {"error": "Python 指令只接受從控制台頁面送出"})
            t = bl_target(body.get("target"))
            if not t:
                return self.send(400, {"error": "請先選一個 .blend／.glb（只能是 ~/ai-studio/projects 或 AI素材/3d 裡的）"})
            if not os.path.exists(BLENDER):
                return self.send(500, {"error": "找不到 Blender：" + BLENDER})
            if comfy_up() and comfy_busy():
                return self.send(409, {"error": "ComfyUI 正在生成，16GB 記憶體不夠同時跑 Blender，等它做完再按"})
            try:
                job = bl_make_job(op, t, body.get("params") or {})
            except ValueError as e:
                return self.send(400, {"error": str(e)})
            if op == "python":
                job["hist"] = job["id"]
                hist_add({"id": job["id"], "t": now(), "mode": "背景", "target": t, "code": body["params"]["code"][:20000],
                          "status": "排隊中"})
            with lock:
                bjobs.append(job)
            bl_save()
            return self.send(200, {"id": job["id"], "title": job["title"]})
        if path == "/api/blender/cancel":
            r = bl_cancel(body.get("id"))
            bl_save()
            return self.send(200, {"result": r})
        if path == "/api/blender/open":
            t = bl_target(body.get("target"))
            if not t:
                return self.send(400, {"error": "不允許的檔案"})
            r = subprocess.run(["open", "-a", BLENDER_APP, t], capture_output=True, text=True, timeout=30)
            return self.send(200 if r.returncode == 0 else 500, {"ok": r.returncode == 0, "error": r.stderr.strip()})
        if path == "/api/blender/mcp/ping":
            r = mcp_call({"type": "ping"}, timeout=5)
            if r.get("running") and "reply" in r:
                r["ok"] = (r.pop("reply") or {}).get("status") == "success"
            return self.send(200, r)
        if path == "/api/blender/mcp":
            if not self.same_origin():
                return self.send(403, {"error": "Python 指令只接受從控制台頁面送出"})
            code = body.get("code")
            if not isinstance(code, str) or not code.strip() or len(code) > 100_000:
                return self.send(400, {"error": "請輸入 Python 指令（上限 10 萬字）"})
            r = mcp_exec(code)
            if r.get("running"):
                hist_add({"id": uuid.uuid4().hex[:8], "t": now(), "mode": "Blender 視窗", "target": "", "code": code[:20000],
                          "status": "完成" if r.get("ok") else "失敗", "seconds": r.get("seconds")})
            return self.send(200, r)
        return self.send(404, {"error": "not found"})


def main():
    global PORT
    if "--port" in sys.argv:
        PORT = int(sys.argv[sys.argv.index("--port") + 1])
    load_history()
    prune_thumbs()
    threading.Thread(target=worker, daemon=True).start()
    bl_load()
    threading.Thread(target=bl_worker, daemon=True).start()
    threading.Thread(target=comfy_watch, daemon=True).start()
    threading.Thread(target=rec_blender_watch, daemon=True).start()
    threading.Thread(target=comfy_finish_watch, daemon=True).start()
    threading.Thread(target=comfy_queue_watch, daemon=True).start()
    if AUTO_CLOSE:
        threading.Thread(target=auto_close, daemon=True).start()
    if "--start-comfy" in sys.argv:
        threading.Thread(target=comfy_start, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"AI 工作室指揮台：http://127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
