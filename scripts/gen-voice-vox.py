#!/usr/bin/env python3
"""用一句話描述聲音來配音：VoxCPM2（Apache-2.0，MLX 8-bit），環境 ~/ai-studio/voxcpm-env。遊戲角色、特殊聲線用這個；一般旁白預設仍是 gen-voice-zh.py。
用法：~/ai-studio/voxcpm-env/bin/python -I ~/ai-studio/scripts/gen-voice-vox.py vox_jobs.json      # 會自己排隊（tools/heavy.py），不用另外包
vox_jobs.json：
{"folder": "專案", "jobs": [
  {"name": "wizard_01", "text": "年輕人，你終於來了。", "voice": "年老的男巫師，沙啞低沉，神祕緩慢", "seed": 1},
  {"name": "wizard_02", "text": "這座山，已經等了你三百年。", "ref": "wizard_01"}]}
一兩句一段（80 字以內），不要整篇一次念：記憶體 6GB → 9GB。整支片要同一個人：先做一段滿意的，之後每一句（含第一句）都用它當 ref。
voice：性別年齡、音色、情緒、語速（中英文都可以）。seed 省略就隨機，會印出來。
ref：拿一段聲音當參考，寫同一份工作檔裡前面的 name，或音檔路徑。只能用 AI 生成的聲音、使用者自己的聲音，或本人同意的錄音。
其他（可省略）："simplify": false 不轉簡體；"lufs": -18 音量（整份或單一 job，null＝不調整；模型原檔偏小聲而且每段不同）。
輸出：桌面「AI素材」/voice/<folder>/<name>.wav，48kHz 單聲道，同名不覆蓋。做完用 tools/ears/listen.py transcribe 聽打回來比對。
"""
import json, os, re, shutil, subprocess, sys, time

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
MODEL = os.path.join(STUDIO, "models-voxcpm2")
HEAVY = os.path.join(STUDIO, "tools/heavy.py")

if len(sys.argv) < 2:
    sys.exit(__doc__)
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
if not os.path.isfile(os.path.join(MODEL, "model.safetensors")):
    sys.exit(f"找不到模型 {MODEL}：先執行 python3 -I setup/download_models.py --only voice-vox")

# 先檢查整份工作檔，寫錯的不要排完隊才發現
names = []
for job in cfg["jobs"]:
    if not (job.get("text") or "").strip():
        sys.exit(f"{job.get('name')}：沒有 text")
    ref = job.get("ref")
    if ref and ref not in names and not os.path.isfile(os.path.expanduser(ref)):
        sys.exit(f"{job['name']}：找不到 ref「{ref}」（要是前面某一段的 name，或存在的音檔）")
    if len(job["text"]) > 80 and not job["text"].isascii():
        print(f"提醒：{job['name']} 有 {len(job['text'])} 字，一次念越長越吃記憶體；建議拆成一兩句一段，用同一個 ref", flush=True)
    names.append(job["name"])

if os.environ.get("STUDIO_LOCK_HELD") != "1":   # 約吃 6GB（一兩句一段）：全機排隊，輪到了再回來跑
    os.execv("/usr/bin/python3", ["python3", "-I", HEAVY, sys.executable, "-I", os.path.abspath(__file__), os.path.abspath(sys.argv[1])])

os.environ.setdefault("HF_HUB_OFFLINE", "1")    # 只讀本機模型，不連網
import mlx.core as mx, numpy as np, soundfile as sf
from mlx_audio.tts.utils import load


def to_simplified(s):
    """和 gen-voice-zh.py 一樣：繁體先轉簡體以免唸錯；有日文假名就不轉。"""
    if not s or s.isascii() or re.search(r"[\u3040-\u30ff]", s) or not shutil.which("opencc"):
        return s
    r = subprocess.run(["opencc", "-c", "tw2s"], input=s, capture_output=True, text=True)
    return r.stdout.rstrip("\n") if r.returncode == 0 and r.stdout.strip() else s


def level(path, target):
    """量整段響度（LUFS）後補到 target，峰值壓在 -1 dB 左右。"""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    if not m or float(m[-1]) <= -69:
        return "量不到響度，音量沒調整"
    gain = target - float(m[-1])
    tmp = path[:-4] + ".tmp.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89:level=disabled",
                    "-ar", "48000", "-c:a", "pcm_s16le", tmp], check=True)
    os.replace(tmp, path)
    return f"音量 {gain:+.1f} dB"


mx.set_cache_limit(256 * 1024 * 1024)   # 算完的暫存馬上還給系統，不然尖峰會多好幾 GB
t0 = time.time()
model = load(MODEL)
print(f"模型載入 {time.time()-t0:.0f}s", flush=True)
outdir = os.path.join(OUTPUT, "voice", cfg.get("folder", "misc"))
os.makedirs(outdir, exist_ok=True)
made = {}
for i, job in enumerate(cfg["jobs"], 1):
    t = time.time()
    seed = int(job["seed"]) if job.get("seed") is not None else int.from_bytes(os.urandom(3), "big")
    mx.random.seed(seed)
    text, voice = job["text"].strip(), (job.get("voice") or "").strip()
    if job.get("simplify", cfg.get("simplify", True)):
        text, voice = to_simplified(text), to_simplified(voice)
    kw = {}
    if voice:
        kw["instruct"] = voice
    if job.get("ref"):
        kw["ref_audio"] = made.get(job["ref"]) or os.path.expanduser(job["ref"])
    audio = np.concatenate([np.array(r.audio).reshape(-1) for r in model.generate(text=text, **kw)])
    mx.clear_cache()
    path = os.path.join(outdir, f"{job['name']}.wav")
    base, n = path[:-4], 2
    while os.path.exists(path):   # 不覆蓋舊檔
        path, n = f"{base}_v{n}.wav", n + 1
    sf.write(path, audio, model.sample_rate)
    lufs = job.get("lufs", cfg.get("lufs", -18))
    note = level(path, float(lufs)) if lufs is not None else "音量沒調整"
    made[job["name"]] = path
    print(f"[{i}/{len(cfg['jobs'])}] {job['name']} {time.time()-t:.0f}s，{len(audio)/model.sample_rate:.1f} 秒，種子 {seed}，{note} -> {path}", flush=True)
print(f"完成，共 {len(cfg['jobs'])} 段，總時間 {time.time()-t0:.0f} 秒，記憶體尖峰 {mx.get_peak_memory()/1e9:.1f}GB")
