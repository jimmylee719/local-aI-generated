#!/usr/bin/env python3
"""後製合成：任何一支影片 ＋ 旁白（現做或現成音檔）＋ 配樂（現做或現成）＋ 字幕（依旁白稿或自動聽打），一次合成。

用法：python3 -I ~/ai-studio/tools/pipeline/post_mix.py post.json
post.json：
{"name": "post_221500", "folder": "console/20261215/post_221500", "video": "/絕對路徑/in.mp4",
 "narration": {"mode": "none|tts|file", "zh": "中文稿", "en": "English script", "lang": "zh|en", "speaker": "warm_female（預設，VoxCPM2 溫柔女聲）或 Serena 等 Qwen 聲音",
               "instruct": "語氣", "file": "/現成旁白.wav", "start": 0.5},
 "music": {"mode": "none|gen|file", "tags": "曲風…", "bpm": 90, "file": "/現成音樂.mp3", "volume": 0.5},
 "keep_original": 0.0,            # 原影片聲音保留比例（0＝不要，1＝原音量）
 "subs": {"mode": "none|script|whisper", "langs": "zh|en|both", "whisper_lang": "auto", "soft": false},
 "extend": true}                  # 旁白比影片長時，停在最後一格把影片拉長
輸出：AI素材/videos/<folder>/<name>.mp4（以及 _nosub.mp4、srt）
"""
import json, os, re, subprocess, sys, time, urllib.request

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
COMFY = "http://127.0.0.1:8188"
PY_COMFY = os.path.join(STUDIO, "comfyui/.venv/bin/python")
cfg_path = os.path.abspath(sys.argv[1])
C = json.load(open(cfg_path))
NAME, FOLDER, SRC = C["name"], C["folder"], C["video"]
WORK = os.path.join(os.path.dirname(cfg_path), NAME + "_work")
OUT = os.path.join(OUTPUT, "videos", FOLDER)
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
N, M, SB = C.get("narration") or {"mode": "none"}, C.get("music") or {"mode": "none"}, C.get("subs") or {"mode": "none"}


VOX = os.path.join(STUDIO, "voxcpm-env/bin/python")


def warm(sp):   # 配音首選 VoxCPM2；沒裝就退回 Qwen3-TTS
    return sp in (None, "", "warm_female") and os.path.isfile(VOX) and os.path.isfile(os.path.join(STUDIO, "models-voxcpm2/model.safetensors"))


def log(m):
    print(f"[後製 {time.strftime('%H:%M:%S')}] {m}", flush=True)


def run(argv):
    log("執行：" + " ".join(os.path.basename(a) if i < 3 else a for i, a in enumerate(argv[:4])))
    if subprocess.run(argv).returncode:
        raise SystemExit("步驟失敗：" + " ".join(argv[:3]))


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def has_audio(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", p],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())


def comfy(up_needed):
    try:
        urllib.request.urlopen(COMFY + "/", timeout=3)
        alive = True
    except Exception:
        alive = False
    if up_needed and not alive:
        subprocess.Popen([os.path.join(STUDIO, "scripts/start-comfyui.sh"), "--disable-auto-launch"],
                         stdout=open(os.path.join(STUDIO, "logs/comfyui.log"), "a"), stderr=subprocess.STDOUT, start_new_session=True)
        for _ in range(150):
            try:
                urllib.request.urlopen(COMFY + "/", timeout=3)
                return
            except Exception:
                time.sleep(1)
        raise SystemExit("ComfyUI 啟動失敗")
    if not up_needed and alive:
        req = urllib.request.Request(COMFY + "/free", json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                     {"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10).read()
        except Exception:
            pass


vlen = dur(SRC)
if vlen <= 0:
    raise SystemExit("讀不到影片長度")
start = float(N.get("start", 0.5))

# ---------- 1. 旁白 ----------
narr = None
lang = N.get("lang", "zh")
script = (N.get("zh") if lang == "zh" else N.get("en")) or ""
if N.get("mode") == "file" and N.get("file"):
    narr = N["file"]
elif N.get("mode") == "tts" and script.strip():
    vdir = os.path.join(OUTPUT, "voice", FOLDER)
    narr = os.path.join(vdir, "narration.wav")
    if not os.path.exists(narr):
        comfy(False)
        log("1/4 生成旁白")
        use_vox, sp = warm(N.get("speaker")), N.get("speaker")
        if sp in (None, "", "warm_female"):
            sp = "Serena" if lang == "zh" else "Ryan"
        j = {"name": "narration", "text": script.strip(), "ref": "warm_female"} if use_vox else {
             "name": "narration", "text": script.strip(), "speaker": sp, "language": "Chinese" if lang == "zh" else "English"}
        if N.get("instruct") and not use_vox:
            j["instruct"] = N["instruct"]
        jf = os.path.join(WORK, "voice.json")
        json.dump({"folder": FOLDER, "jobs": [j]}, open(jf, "w"), ensure_ascii=False)
        run([VOX, "-I", os.path.join(STUDIO, "scripts/gen-voice-vox.py"), jf] if use_vox else
            [os.path.join(STUDIO, "tts-zh-env/bin/python"), "-I", os.path.join(STUDIO, "scripts/gen-voice-zh.py"), jf])
nlen = dur(narr) if narr else 0.0
total = max(vlen, start + nlen + 0.6) if (narr and C.get("extend", True)) else vlen

# ---------- 2. 配樂 ----------
music = None
if M.get("mode") == "file" and M.get("file"):
    music = M["file"]
elif M.get("mode") == "gen" and (M.get("tags") or "").strip():
    mdir = os.path.join(OUTPUT, "music", FOLDER)
    c = sorted(f for f in os.listdir(mdir) if f.startswith("bgm_")) if os.path.isdir(mdir) else []
    if c:
        music = os.path.join(mdir, c[-1])
    else:
        comfy(True)
        log("2/4 生成配樂")
        jf = os.path.join(WORK, "music.json")
        json.dump({"root": "music", "jobs": [{"folder": FOLDER, "name": "bgm", "tags": M["tags"], "lyrics": "[Instrumental]",
                   "seconds": min(240, int(total) + 15), "bpm": M.get("bpm", 90), "key": M.get("key", "C major"), "seed": 7, "gain_db": -4}]},
                  open(jf, "w"), ensure_ascii=False)
        run(["python3", "-I", os.path.join(STUDIO, "scripts/gen-music.py"), jf])
        c = sorted(f for f in os.listdir(mdir) if f.startswith("bgm_"))
        music = os.path.join(mdir, c[-1]) if c else None
comfy(False)

# ---------- 3. 混音 ----------
log("3/4 混音")
inputs, filt, mix = ["-i", SRC], [], []
vf = f"tpad=stop_mode=clone:stop_duration={total - vlen + 0.1:.2f}" if total > vlen + 0.05 else "null"
k = 1
keep = float(C.get("keep_original", 0))
if keep > 0 and has_audio(SRC):
    filt.append(f"[0:a]aresample=48000,volume={keep},apad[orig]")
    mix.append("[orig]")
if narr:
    inputs += ["-i", narr]
    ms = int(start * 1000)
    filt.append(f"[{k}:a]aresample=48000,adelay={ms}|{ms},apad[nar]")
    k += 1
if music:
    inputs += ["-i", music]
    vol = float(M.get("volume", 0.5))
    fo = max(0, total - 2.5)
    filt.append(f"[{k}:a]aresample=48000,atrim=0:{total:.2f},afade=t=in:d=1,afade=t=out:st={fo:.2f}:d=2.5,volume={vol},apad[mus]")
    if narr:
        filt.append("[nar]asplit=2[nar1][sc]")
        filt.append("[mus][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[duck]")
        mix += ["[nar1]", "[duck]"]
    else:
        mix.append("[mus]")
elif narr:
    mix.append("[nar]")
nosub = os.path.join(OUT, f"{NAME}_nosub.mp4")
if mix:
    filt.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0,atrim=0:{total:.2f},loudnorm=I=-16:TP=-1.5:LRA=11[a]")
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt), "-map", "0:v", "-map", "[a]",
         "-filter:v", vf, "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", nosub])
else:
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", SRC, "-filter:v", vf, "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p",
         "-c:a", "copy", "-t", f"{total:.2f}", nosub])


# ---------- 4. 字幕 ----------
def ts(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def script_srt(text, maxlen, path, t0, length):
    bits = [b for b in re.split(r"(?<=[，。！？；、,.!?;])\s*", text.strip()) if b.strip()]
    merged = []
    for b in bits:
        if merged and len(merged[-1]) + len(b) <= maxlen:
            merged[-1] += b
        else:
            merged.append(b)
    n = sum(len(b) for b in merged) or 1
    rows, t = [], t0
    for b in merged:
        d = length * len(b) / n
        rows.append((t, t + d, b.strip().rstrip("，,、。")))
        t += d
    open(path, "w").write("".join(f"{i + 1}\n{ts(a)} --> {ts(b)}\n{x}\n\n" for i, (a, b, x) in enumerate(rows)))
    return path


final = nosub
srts = {}
mode = SB.get("mode", "none")
langs = SB.get("langs", "zh")
if mode == "script":
    t0, length = (start, nlen) if narr else (0.3, total - 0.6)
    for key in ("zh", "en"):
        if langs in (key, "both") and (N.get(key) or "").strip():
            srts[key] = script_srt(N[key], 16 if key == "zh" else 42, os.path.join(OUT, f"{NAME}_{key}.srt"), t0, length)
elif mode == "custom":
    for key in ("zh", "en"):
        txt = (SB.get("srt_" + key) or "").strip()
        if txt and langs in (key, "both"):
            if "-->" not in txt:  # 沒有時間軸：一行一句，平均分配在旁白（或整支影片）上
                t0, length = (start, nlen) if narr else (0.3, total - 0.6)
                lines = [x.strip() for x in txt.splitlines() if x.strip()]
                n = sum(len(x) for x in lines) or 1
                rows, t = [], t0
                for x in lines:
                    d = length * len(x) / n
                    rows.append((t, t + d, x)); t += d
                txt = "".join(f"{i + 1}\n{ts(a)} --> {ts(b)}\n{x}\n\n" for i, (a, b, x) in enumerate(rows))
            path = os.path.join(OUT, f"{NAME}_{key}.srt")
            open(path, "w", encoding="utf-8").write(txt.strip() + "\n")
            srts[key] = path
elif mode == "whisper":
    comfy(False)
    log("4/4 自動聽打字幕")
    base = os.path.join(OUT, f"{NAME}_auto")
    wl = SB.get("whisper_lang", "auto")
    run([os.path.join(STUDIO, "sfx-env/bin/python"), "-I", os.path.join(STUDIO, "tools/ears/listen.py"), "transcribe", nosub,
         "--lang", wl, "--subs", "--out", base])
    srts["zh" if wl == "zh" or (wl == "auto" and re.search(r"[一-龥]", open(base + ".srt").read())) else "en"] = base + ".srt"
if srts:
    final = os.path.join(OUT, f"{NAME}.mp4")
    args = sum([[f"--{k}", v] for k, v in srts.items()], [])
    run([PY_COMFY, "-I", os.path.join(STUDIO, "tools/subtitles/burn_subs.py"), nosub, final, *args] + (["--soft"] if SB.get("soft") else []))
log(f"完成：{final}（{total:.1f} 秒）")
print(final, flush=True)
