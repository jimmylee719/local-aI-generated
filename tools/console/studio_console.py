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
- 不刪任何檔案。只標準函式庫，不用額外安裝。
"""
import json, os, re, shutil, signal, subprocess, sys, threading, time, urllib.request, uuid
from datetime import datetime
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
      "3d": os.path.join(STUDIO, "3d-env/bin/python")}
S = os.path.join(STUDIO, "scripts")
PORT = 8790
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
                ("tts-zh-env", "配音"), ("tts-env", "英文配音"), ("3d-env", "3D"), ("studio_console.py", "控制台"),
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


def save_history():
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
VOICES = ["Serena", "Vivian", "Uncle_Fu", "Dylan", "Eric", "Ryan", "Aiden", "Ono_Anna", "Sohee"]


def build(kind, p, jid):
    """回傳 (標題, argv, 需要 ComfyUI, 成品資料夾)。"""
    day = datetime.now().strftime("%Y%m%d")
    stamp = datetime.now().strftime("%H%M%S")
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
        n = clamp(p.get("count"), 1, 8, 1)
        cfg = {"root": "images", "cfg": 1, "style": (p.get("style") or "").strip(),
               "jobs": [{"folder": folder, "name": f"img_{stamp}_{i + 1}", "text": text, "seed": rand_seed(),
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
    elif kind == "voice":
        need_text()
        sp = p.get("speaker") if p.get("speaker") in VOICES else "Serena"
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
        voice = {"lang": lang, "speaker": p.get("speaker") if p.get("speaker") in VOICES else ("Serena" if lang == "zh" else "Ryan")}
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
    elif kind == "anim":
        preset = "backflip" if p.get("preset") == "backflip" else ""
        keys = [{"text": t.strip()} for t in (p.get("keys") or "").splitlines() if t.strip()][:40]
        if not preset and len(keys) < 2:
            raise ValueError("自訂關鍵格至少要寫 2 行（一行一格）")
        subject = (p.get("subject") or "").strip()
        if not subject:
            raise ValueError("請描述角色（每一格都用同一段描述，角色才會一致）")
        fps = clamp(p.get("fps"), 8, 120, 24)
        mode = p.get("mode") if p.get("mode") in ("smooth", "stop_motion", "slowmo") else "smooth"
        w, h = size(p.get("size"), IMG_SIZES, "1024x1024")
        name = f"anim_{stamp}"
        cfg = {"name": name, "folder": f"{folder}/{name}", "style": (p.get("style") or "").strip(), "subject": subject,
               "preset": preset, "detail": 13 if str(p.get("detail")) == "13" else 9, "keys": keys,
               "w": w, "h": h, "seed": rand_seed() % 100000, "control_strength": 0.9,
               "duration": max(0.5, min(10.0, float(p.get("duration") or 1.2))), "fps": fps, "mode": mode, "hold": 0.4}
        argv, comfy, out = [PY_COMFY, "-I", os.path.join(STUDIO, "tools/pipeline/frame_anim.py"), jf], True, f"videos/{folder}/{name}"
        nk = (13 if cfg["detail"] == 13 else 9) if preset else len(keys)
        title = f"逐格動畫 {nk} 格→{fps}fps（約 {nk * 3 + 2} 分鐘）"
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
                             "speaker": p.get("speaker") if p.get("speaker") in VOICES else ("Serena" if lang == "zh" else "Ryan"),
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
    elif kind == "3d":
        img = need_file()
        outdir = os.path.join(OUTPUT, "3d", folder)
        os.makedirs(outdir, exist_ok=True)
        dims = (p.get("dims") or "1x1x1").strip()
        if not re.fullmatch(r"[\d.]+x[\d.]+x[\d.]+", dims):
            raise ValueError("尺寸請寫成 寬x深x高（公尺），例如 1x1x1")
        base = os.path.join(outdir, f"model_{stamp}")
        argv = [PY["3d"], "-I", os.path.join(STUDIO, "tools/3d/img2glb.py"), img, base + ".glb", "--size", dims,
                "--faces", str(clamp(p.get("faces"), 1000, 50000, 8000)), "--preview", base + "_preview.png"]
        cfg, comfy, out = None, False, "3d"
        title = f"圖轉 3D（{dims} 公尺）"
    else:
        raise ValueError("不認得的工作類型")
    if cfg is not None:
        with open(jf, "w") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    return title, argv, comfy, os.path.join(OUTPUT, out) if kind in ("film", "anim", "post") else os.path.join(OUTPUT, out, folder)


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
        if kind == "anim":
            n = (13 if str(p.get("detail")) == "13" else 9) if p.get("preset") == "backflip" else len([t for t in (p.get("keys") or "").splitlines() if t.strip()])
            return n * 180 + 120
        if kind == "post":
            return 60 + (90 if p.get("narr_mode") == "tts" else 0) + (150 if p.get("music_mode") == "gen" else 0) + (120 if p.get("subs_mode") == "whisper" else 0)
        if kind == "subs":
            return 150
        if kind == "3d":
            return 120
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
    tpct = min(0.95, elapsed / est)
    if pct is None or pct < 0.02:
        pct, how = tpct, "time"
    else:
        how = "steps"
    pct = max(0.01, min(0.99, pct))
    remain = max(0, elapsed / pct - elapsed) if how == "steps" and elapsed > 30 else max(0, est - elapsed)
    return {"pct": round(pct * 100), "elapsed": int(elapsed), "remain": int(remain), "how": how}


# ---------- 執行佇列（一次一項） ----------
def worker():
    while True:
        job = None
        with lock:
            for j in jobs:
                if j["status"] == "排隊中":
                    job = j
                    break
        if not job:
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
        if job["comfy"]:
            if not comfy_up():
                note("ComfyUI 沒開，正在啟動（約 20–60 秒）…")
            if not comfy_start():
                with lock:
                    job.update(status="失敗", ended=now(), error="ComfyUI 啟動失敗，看 ~/ai-studio/logs/comfyui.log")
                return
        else:
            note("先請 ComfyUI 釋放模型，讓出記憶體")
            comfy_free()
        note("開始：" + " ".join(os.path.basename(a) if i < 3 else a for i, a in enumerate(job["argv"])))
        env = dict(os.environ, PYTHONUNBUFFERED="1",
                   PHONEMIZER_ESPEAK_LIBRARY="/opt/homebrew/lib/libespeak-ng.dylib")
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
        try:
            proc = subprocess.Popen(job["argv"], stdout=log, stderr=subprocess.STDOUT, cwd=JOBDIR, env=env,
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
            if not f.startswith(".") and os.path.getmtime(p) >= since - 1:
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
    if job["comfy"] and comfy_up():  # 腳本送進 ComfyUI 的工作也要停
        for path, data in (("/queue", {"clear": True}), ("/interrupt", {})):
            try:
                http(path, data)
            except Exception:
                pass
    try:
        os.killpg(proc.pid, signal.SIGTERM)  # 只停這項工作自己開的程式
    except Exception:
        pass
    return "取消中"


def notify(title, msg):
    """macOS 通知（文字當參數傳，不拼進指令）。"""
    subprocess.run(["osascript", "-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                    "-e", "end run", title, msg], capture_output=True, timeout=10)


def busy():
    with lock:
        return any(j["status"] in ("排隊中", "執行中", "取消中") for j in jobs)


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


# ---------- 網頁伺服器 ----------
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".png": "image/png",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".mp3": "audio/mpeg", ".wav": "audio/wav",
        ".flac": "audio/flac", ".mp4": "video/mp4", ".mov": "video/quicktime", ".glb": "model/gltf-binary",
        ".srt": "text/plain; charset=utf-8", ".json": "application/json"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def host_ok(self):  # 擋 DNS rebinding：只接受本機網址
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost")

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
                lst = [{k: v for k, v in j.items() if k != "argv"} for j in jobs[-40:]]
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
                                   "auto_close": AUTO_CLOSE})
        if u.path == "/api/files":
            return self.send(200, recent_files())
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
            with lock:
                jobs.append(job)
            save_history()
            return self.send(200, {"id": jid})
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
                busy = any(j["status"] in ("排隊中", "執行中", "取消中") for j in jobs)
            if busy and not body.get("force"):
                return self.send(409, {"error": "還有工作在跑或排隊"})
            if busy:
                for j in list(jobs):
                    if j["status"] in ("排隊中", "執行中"):
                        cancel(j["id"])
            r = comfy_stop()
            save_history()
            self.send(200, {"result": r})
            threading.Thread(target=lambda: (time.sleep(0.5), os._exit(0)), daemon=True).start()
            return
        self.send(404, {"error": "not found"})


def main():
    global PORT
    if "--port" in sys.argv:
        PORT = int(sys.argv[sys.argv.index("--port") + 1])
    load_history()
    threading.Thread(target=worker, daemon=True).start()
    if AUTO_CLOSE:
        threading.Thread(target=auto_close, daemon=True).start()
    if "--start-comfy" in sys.argv:
        threading.Thread(target=comfy_start, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"AI 工作室指揮台：http://127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
