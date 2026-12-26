#!/usr/bin/env python3
"""短片一條龍：分鏡起始圖 → 配音 → 每鏡圖生影片（長度配合旁白）→ 配樂 → 剪接、調色、遮幅 → 中／英／雙語字幕。

用法：python3 -I ~/ai-studio/tools/pipeline/short_film.py film.json
可以中斷後再跑同一個 film.json：已做好的步驟（同名檔案已存在）會跳過，從斷掉的地方接著做。

film.json：
{"name": "film_221530", "folder": "console/20261215/film_221530",
 "w": 1280, "h": 704,                      # 影片尺寸（直式 704x1280）；起始圖自動用 1920x1088 / 1088x1920
 "style": "共用畫風句（每張起始圖前面）",
 "motion_tail": "每鏡動作後面共用的一句（光線、背景保持不變、運鏡）",
 "shots": [{"image": "起始圖畫面描述", "motion": "動作描述", "zh": "中文旁白", "en": "英文旁白", "seconds": 3.4}],
 "voice": {"lang": "zh|en|none", "speaker": "warm_female（預設，VoxCPM2）或 Serena 等 Qwen 聲音", "instruct": "語氣（只有 Qwen 用）"},
 "subs": "zh|en|both|none", "music": {"tags": "曲風…", "bpm": 90, "key": "D minor"} 或 null,
 "letterbox": true, "grade": "teal_orange|warm|cool|bw|none", "fade": 0.25}
輸出：AI素材/videos/<folder>/<name>.mp4（有字幕）、<name>_nosub.mp4、<name>_zh.srt／_en.srt、report.md
"""
import json, math, os, re, subprocess, sys, time, urllib.request

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
S = os.path.join(STUDIO, "scripts")
PY_COMFY = os.path.join(STUDIO, "comfyui/.venv/bin/python")
PY_TTS = os.path.join(STUDIO, "tts-zh-env/bin/python")
COMFY = "http://127.0.0.1:8188"
FPS = 24
cfg_path = os.path.abspath(sys.argv[1])
F = json.load(open(cfg_path))
NAME, FOLDER = F["name"], F["folder"]
W, H = F.get("w", 1280), F.get("h", 704)
IW, IH = (1088, 1920) if H > W else (1920, 1088)
SHOTS = F["shots"]
VOICE = F.get("voice") or {"lang": "none"}
WORK = os.path.join(os.path.dirname(cfg_path), NAME + "_work")
OUT = os.path.join(OUTPUT, "videos", FOLDER)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
report = [f"# 短片 {NAME}", "", f"開始：{time.strftime('%Y-%m-%d %H:%M')}，{len(SHOTS)} 鏡，{W}×{H}", ""]


VOX = os.path.join(STUDIO, "voxcpm-env/bin/python")


def warm(sp):   # 配音首選 VoxCPM2；沒裝就退回 Qwen3-TTS
    return sp in (None, "", "warm_female") and os.path.isfile(VOX) and os.path.isfile(os.path.join(STUDIO, "models-voxcpm2/model.safetensors"))


def log(msg):
    print(f"[短片 {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(argv, **kw):
    log("執行：" + " ".join(os.path.basename(a) if i < 3 else a for i, a in enumerate(argv[:4])) + (" …" if len(argv) > 4 else ""))
    r = subprocess.run(argv, **kw)
    if r.returncode != 0:
        raise SystemExit(f"步驟失敗（代碼 {r.returncode}）：{' '.join(argv[:3])}")


def comfy_up():
    try:
        urllib.request.urlopen(COMFY + "/", timeout=3)
        return True
    except Exception:
        return False


def comfy_need():
    if comfy_up():
        return
    log("啟動 ComfyUI …")
    subprocess.Popen([os.path.join(S, "start-comfyui.sh"), "--disable-auto-launch"],
                     stdout=open(os.path.join(STUDIO, "logs", "comfyui.log"), "a"), stderr=subprocess.STDOUT,
                     start_new_session=True)
    for _ in range(150):
        if comfy_up():
            return
        time.sleep(1)
    raise SystemExit("ComfyUI 啟動失敗")


def comfy_free():
    if comfy_up():
        req = urllib.request.Request(COMFY + "/free", json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                     {"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10).read()
        except Exception:
            pass


def dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def first(pattern_dir, prefix, ext):
    if not os.path.isdir(pattern_dir):
        return None
    c = sorted(f for f in os.listdir(pattern_dir) if f.startswith(prefix) and f.endswith(ext))
    return os.path.join(pattern_dir, c[-1]) if c else None


def write(name, data):
    p = os.path.join(WORK, name)
    json.dump(data, open(p, "w"), ensure_ascii=False, indent=1)
    return p


def sid(i):
    return f"shot{i + 1:02d}"


# ---------- 1. 起始圖 ----------
img_dir = os.path.join(OUTPUT, "images", FOLDER)
todo = [i for i in range(len(SHOTS)) if not first(img_dir, sid(i) + "_", ".png")]
if todo:
    comfy_need()
    log(f"1/6 起始圖：{len(todo)} 張（每張約 2 分鐘）")
    base_seed = F.get("seed", 7202)
    job = {"root": "images", "cfg": 1, "style": F.get("style", ""),
           "jobs": [{"folder": FOLDER, "name": sid(i), "text": SHOTS[i]["image"], "seed": base_seed + i, "w": IW, "h": IH}
                    for i in todo]}
    run(["python3", "-I", os.path.join(S, "gen-batch.py"), write("images.json", job)])
images = [first(img_dir, sid(i) + "_", ".png") for i in range(len(SHOTS))]
if not all(images):
    raise SystemExit("有起始圖沒做出來，看上方紀錄")
report.append(f"- 起始圖：{img_dir}")

# ---------- 2. 配音 ----------
lang = VOICE.get("lang", "none")
voice_dir = os.path.join(OUTPUT, "voice", FOLDER)
narr = [(s.get("zh") if lang == "zh" else s.get("en") if lang == "en" else "") or "" for s in SHOTS]
narr = [n.strip() for n in narr]
if lang != "none" and any(narr):
    todo = [i for i, n in enumerate(narr) if n and not os.path.exists(os.path.join(voice_dir, sid(i) + ".wav"))]
    if todo:
        comfy_free()
        log(f"2/6 配音：{len(todo)} 句")
        jobs, use_vox, sp = [], warm(VOICE.get("speaker")), VOICE.get("speaker")
        if sp in (None, "", "warm_female"):
            sp = "Serena" if lang == "zh" else "Ryan"
        for i in todo:
            if use_vox:
                jobs.append({"name": sid(i), "text": narr[i], "ref": "warm_female"})
                continue
            j = {"name": sid(i), "text": narr[i], "speaker": sp,
                 "language": "Chinese" if lang == "zh" else "English"}
            if VOICE.get("instruct"):
                j["instruct"] = VOICE["instruct"]
            jobs.append(j)
        run([VOX if use_vox else PY_TTS, "-I", os.path.join(S, "gen-voice-vox.py" if use_vox else "gen-voice-zh.py"), write("voice.json", {"folder": FOLDER, "jobs": jobs})])
voices = [os.path.join(voice_dir, sid(i) + ".wav") if narr[i] and lang != "none" else None for i in range(len(SHOTS))]
voices = [v if v and os.path.exists(v) else None for v in voices]

# ---------- 每鏡長度：旁白多長，畫面就多長（最短 3.4 秒、最長 3 段約 10 秒） ----------
PAD_IN, PAD_OUT = 0.35, 0.55
lengths = []
for i, s in enumerate(SHOTS):
    want = float(s.get("seconds") or 3.4)
    if voices[i]:
        want = max(want, PAD_IN + dur(voices[i]) + PAD_OUT)
    lengths.append(round(min(max(want, 2.0), 10.0), 2))

# ---------- 3. 每鏡影片 ----------
vid_dir = os.path.join(OUTPUT, "videos", FOLDER)
tail = F.get("motion_tail", "")
clips = []
for i, s in enumerate(SHOTS):
    motion = " ".join(x for x in (s.get("motion", ""), tail) if x)
    final = os.path.join(vid_dir, sid(i) + ".mp4")
    single = first(vid_dir, sid(i) + "_00001", ".mp4")
    if os.path.exists(final):
        clips.append(final)
        continue
    if s.get("still"):  # 靜態圖慢慢推近（不用影片模型；玻璃、X 光、全像疊合的動物會被模型變回普通動物）
        n = int(round(lengths[i] * FPS))
        run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", images[i], "-vf",
             f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
             f"zoompan=z='1+0.10*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS}",
             "-frames:v", str(n), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", final])
        log(f"3/6 第 {i + 1}/{len(SHOTS)} 鏡用靜態推鏡（{lengths[i]} 秒）")
        clips.append(final)
        continue
    if lengths[i] <= 81 / FPS + 0.05:
        if not single:
            comfy_need()
            log(f"3/6 影片 第 {i + 1}/{len(SHOTS)} 鏡（3.4 秒，{W}×{H}）")
            run([PY_COMFY, "-I", os.path.join(S, "gen-wan-i2v.py"),
                 write(f"video_{sid(i)}.json", {"jobs": [{"image": images[i], "text": motion, "name": sid(i), "folder": FOLDER,
                                                         "w": W, "h": H, "frames": 81, "seed": s.get("seed", 2)}]})])
            single = first(vid_dir, sid(i) + "_00001", ".mp4")
        # 顏色鎖定：丟掉開頭 0.25 秒的「跳色」，其餘每格鎖在第一個穩定格的亮度與飽和度（2026-12-16 加入）
        locked = os.path.join(vid_dir, sid(i) + "_lock.mp4")
        if single and F.get("color_lock", True) and not os.path.exists(locked):
            r = subprocess.run([PY_COMFY, "-I", os.path.join(STUDIO, "tools/video/color_lock.py"), single, locked],
                               capture_output=True, text=True)
            if r.returncode != 0:
                log(f"顏色鎖定失敗，用原片：{r.stderr.strip()[-200:]}")
        if single and os.path.exists(locked):
            single = locked
        clips.append(single)
    else:
        segs = max(2, math.ceil((lengths[i] * FPS - 81) / 80) + 1)
        comfy_need()
        log(f"3/6 影片 第 {i + 1}/{len(SHOTS)} 鏡（{lengths[i]} 秒，串 {segs} 段）")
        run([PY_COMFY, "-I", os.path.join(STUDIO, "tools/video/chain_i2v.py"),
             write(f"chain_{sid(i)}.json", {"name": sid(i), "folder": FOLDER, "image": images[i], "w": W, "h": H, "frames": 81,
                                           "seed": s.get("seed", 2), "seconds": lengths[i], "color_match": 0.75,
                                           "segments": [motion] * segs})])
        clips.append(final)
if not all(c and os.path.exists(c) for c in clips):
    raise SystemExit("有影片片段沒做出來，看上方紀錄")

# ---------- 4. 配樂 ----------
total = sum(lengths)
music = None
if F.get("music"):
    mdir = os.path.join(OUTPUT, "music", FOLDER)
    music = first(mdir, "bgm_", ".mp3")
    if not music:
        comfy_need()
        log(f"4/6 配樂（{math.ceil(total) + 2} 秒）")
        m = F["music"]
        run(["python3", "-I", os.path.join(S, "gen-music.py"),
             write("music.json", {"root": "music", "jobs": [{"folder": FOLDER, "name": "bgm", "tags": m["tags"],
                                  "lyrics": "[Instrumental]", "seconds": min(240, math.ceil(total) + 2),
                                  "bpm": m.get("bpm", 90), "key": m.get("key", "D minor"), "seed": 11, "gain_db": -4}]})])
        music = first(mdir, "bgm_", ".mp3")
comfy_free()

# ---------- 5. 剪接 ----------
log("5/6 剪接、調色、混音")
GRADES = {
    "teal_orange": "colorbalance=rs=-0.04:gs=0.0:bs=0.05:rh=0.05:gh=0.01:bh=-0.05,eq=contrast=1.06:saturation=1.08",
    "warm": "colorbalance=rm=0.04:bm=-0.04,eq=contrast=1.04:saturation=1.05",
    "cool": "colorbalance=rm=-0.03:bm=0.05,eq=contrast=1.05:saturation=0.95",
    "bw": "hue=s=0,eq=contrast=1.15",
    "none": "",
}
grade = GRADES.get(F.get("grade", "teal_orange"), "")
fade = float(F.get("fade", 0.25))
parts = []
for i, c in enumerate(clips):
    L = lengths[i]
    have = dur(c)
    vf = [f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}", f"fps={FPS}"]
    if have < L - 0.05:  # 片段比旁白短：放慢一點，不夠再停在最後一格
        slow = min(L / max(have, 0.1), 1.35)
        vf.append(f"setpts={slow:.3f}*PTS")
        vf.append(f"tpad=stop_mode=clone:stop_duration={max(0, L - have * slow) + 0.1:.2f}")
    if grade:
        vf.append(grade)
    if F.get("grade", "teal_orange") != "none":
        vf.append("vignette=angle=PI/5")
    if F.get("letterbox", True) and W > H:
        bar = int(round((H - W / 2.39) / 2 / 2)) * 2
        if bar > 0:
            vf.append(f"drawbox=x=0:y=0:w=iw:h={bar}:color=black:t=fill,drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black:t=fill")
    if fade > 0:
        vf.append(f"fade=t=in:st=0:d={fade},fade=t=out:st={L - fade:.2f}:d={fade}")
    p = os.path.join(WORK, f"part_{i:02d}.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", c, "-t", f"{L:.2f}", "-vf", ",".join(vf), "-an",
         "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", p])
    parts.append(p)
lst = os.path.join(WORK, "parts.txt")
open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
silent = os.path.join(WORK, "picture.mp4")
run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent])

# 聲音：旁白放在每鏡開頭後 0.35 秒；配樂墊底，有旁白時自動壓低
starts = [sum(lengths[:i]) for i in range(len(lengths))]
inputs, filt, labels = ["-i", silent], [], []
k = 1
for i, v in enumerate(voices):
    if v:
        inputs += ["-i", v]
        ms = int((starts[i] + PAD_IN) * 1000)
        filt.append(f"[{k}:a]aresample=48000,adelay={ms}|{ms},apad[v{k}]")
        labels.append(f"[v{k}]")
        k += 1
mix_out = None
if labels:
    filt.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,atrim=0:{total:.2f}[nar]")
    mix_out = "[nar]"
if music:
    inputs += ["-i", music]
    fo = max(0, total - 2.5)
    filt.append(f"[{k}:a]aresample=48000,atrim=0:{total:.2f},afade=t=in:d=1.0,afade=t=out:st={fo:.2f}:d=2.5,volume=0.55[m]")
    if mix_out:
        filt.append("[nar]asplit=2[nar1][sc]")
        filt.append("[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[duck]")
        filt.append("[nar1][duck]amix=inputs=2:normalize=0[mix]")
        mix_out = "[mix]"
    else:
        mix_out = "[m]"
nosub = os.path.join(OUT, f"{NAME}_nosub.mp4")
if mix_out:
    filt.append(f"{mix_out}loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt), "-map", "0:v", "-map", "[aout]",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.2f}", nosub])
else:
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-c", "copy", nosub])


# ---------- 6. 字幕 ----------
def ts(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def cues(text, start, length, maxlen):
    """一句太長就依標點切成幾段，時間依字數分配。"""
    bits = [b for b in re.split(r"(?<=[，。！？；、,.!?;])\s*", text) if b.strip()]
    merged = []
    for b in bits:
        if merged and len(merged[-1]) + len(b) <= maxlen:
            merged[-1] += b
        else:
            merged.append(b)
    n = sum(len(b) for b in merged) or 1
    out, t = [], start
    for b in merged:
        d = length * len(b) / n
        out.append((t, t + d, b.strip().rstrip("，,、。")))
        t += d
    return out


def make_srt(key, maxlen):
    rows = []
    for i, s in enumerate(SHOTS):
        text = (s.get(key) or "").strip()
        if not text:
            continue
        spoken = voices[i] is not None  # 有配音就跟著配音的時間（另一種語言的字幕也對齊同一句）
        st = starts[i] + (PAD_IN if spoken else 0.2)
        ln = dur(voices[i]) if spoken else lengths[i] - 0.5
        rows += cues(text, st, ln, maxlen)
    if not rows:
        return None
    p = os.path.join(OUT, f"{NAME}_{key}.srt")
    open(p, "w").write("".join(f"{n + 1}\n{ts(a)} --> {ts(b)}\n{t}\n\n" for n, (a, b, t) in enumerate(rows)))
    return p


subs = F.get("subs", "none")
final = os.path.join(OUT, f"{NAME}.mp4")
srt = {k: make_srt(k, 16 if k == "zh" else 42) for k in ("zh", "en") if subs in (k, "both")}
srt = {k: v for k, v in srt.items() if v}
if srt:
    log("6/6 字幕：" + "、".join(srt))
    args = []
    for k, v in srt.items():
        args += [f"--{k}", v]
    run([PY_COMFY, "-I", os.path.join(STUDIO, "tools/subtitles/burn_subs.py"), nosub, final, *args])
else:
    final = nosub

took = (time.time() - t0) / 60
report += [f"- 每鏡長度（秒）：{', '.join(str(x) for x in lengths)}，總長 {total:.1f} 秒",
           f"- 配音：{lang}，字幕：{subs}，配樂：{'有' if music else '無'}",
           f"- 成品：{final}", f"- 無字幕版：{nosub}", f"- 花費：{took:.0f} 分鐘", "",
           "沒有確認的：畫面有沒有變形、配音有沒有念錯字，請看過聽過再用。想換某一鏡：把那一鏡的 shotNN 檔改名，再跑一次同一個工作檔，只會重做那一鏡。"]
open(os.path.join(OUT, f"{NAME}_report.md"), "w").write("\n".join(report) + "\n")
log(f"完成：{final}（{total:.1f} 秒，{took:.0f} 分鐘）")
print(final, flush=True)
