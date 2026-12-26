#!/usr/bin/env python3
"""配音首選：VoxCPM2（Apache-2.0，MLX 8-bit），環境 ~/ai-studio/voxcpm-env。旁白、頻道、遊戲角色都用這個；日韓文、方言才用 gen-voice-zh.py。
用法：~/ai-studio/voxcpm-env/bin/python -I ~/ai-studio/scripts/gen-voice-vox.py vox_jobs.json      # 會自己排隊（tools/heavy.py），不用另外包
vox_jobs.json：
{"folder": "專案", "jobs": [
  {"name": "s01", "text": "Ever wonder how a rice cooker knows the rice is done?", "ref": "warm_female"},
  {"name": "wizard_01", "text": "年輕人，你終於來了。", "voice": "年老的男巫師，沙啞低沉，神祕緩慢", "seed": 1},
  {"name": "wizard_02", "text": "這座山，已經等了你三百年。", "ref": "wizard_01"}]}
ref：拿一段聲音當參考，整支片才會是同一個人。可以寫：內建聲音 warm_female（溫柔女聲，依文字自動選中文或英文）、
  ~/ai-studio/voices/ 裡的檔名（不含 .wav）、同一份工作檔裡前面的 name，或音檔路徑。
  只能用 AI 生成的聲音、使用者自己的聲音，或本人同意的錄音。
voice：沒有 ref 時，用一句話描述聲音：性別年齡、音色、情緒、語速（中英文都可以）。seed 省略就隨機，會印出來。
長文會自動拆成一兩句一段、用同一個聲音念完再接起來（一次念 20 秒會吃到 9GB，拆開約 6GB）。
其他（可省略）："simplify": false 不轉簡體；"lufs": -18 音量（整份或單一 job，null＝不調整；模型原檔偏小聲而且每段不同）；"gap": 0.35 自動拆段時的停頓秒數。
輸出：桌面「AI素材」/voice/<folder>/<name>.wav，48kHz 單聲道，同名不覆蓋。做完用 tools/ears/listen.py transcribe 聽打回來比對。
"""
import json, os, re, shutil, subprocess, sys, time, urllib.request

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
MODEL = os.path.join(STUDIO, "models-voxcpm2")
HEAVY = os.path.join(STUDIO, "tools/heavy.py")
VDIR = os.path.join(STUDIO, "voices")   # 常用的參考聲音；內建聲音第一次用到時自動做一份
BUILTIN = {   # 2026-12-26 使用者認可；同一個描述＋種子重做
    "warm_female_en": ("Young American woman, warm and gentle voice, natural storytelling narration, steady relaxed pace",
                       "Hi there, and welcome back. Today, let's take a closer look at something you use every day.", 1),
    "warm_female_zh": ("台灣年輕女性，聲音溫柔自然，語速平穩的旁白", "你有沒有想過，電鍋怎麼知道飯煮好了？答案藏在鍋底的一塊磁鐵裡。", 1)}


def has_cjk(s):
    return bool(re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", s))


def voice_name(ref, text):
    return f"{ref}_{'zh' if has_cjk(text) else 'en'}" if ref == "warm_female" else ref


def saved_voice(name):
    return os.path.join(VDIR, f"{name}.wav")


def chunks(text):
    """拆成一兩句一段（中文約 40 字、英文約 130 字）；單句太長才在逗號拆。"""
    cap, longest, glue = (40, 60, "") if has_cjk(text) else (130, 180, " ")
    parts = []
    for s in re.split(r"(?<=[。！？!?；])\s*|(?<=\.)\s+|\n+", text):
        parts += re.split(r"(?<=[，、,;])\s*", s) if len(s) > longest else [s]
    out = []
    for s in (x.strip() for x in parts):
        if s and out and len(out[-1]) + len(s) < cap:
            out[-1] += glue + s
        elif s:
            out.append(s)
    return out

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
    if ref and ref not in names and voice_name(ref, job["text"]) not in BUILTIN and not os.path.isfile(saved_voice(ref)) and not os.path.isfile(os.path.expanduser(ref)):
        sys.exit(f"{job['name']}：找不到 ref「{ref}」（內建聲音 warm_female、voices 資料夾裡的檔名、前面某一段的 name，或存在的音檔）")
    names.append(job["name"])

def comfy_busy():
    """ComfyUI（生圖、生影片、音樂，包含遠端送來的）不拿排隊鎖，所以另外看它忙不忙；批次兩張圖之間會空一下，多看幾次。"""
    for _ in range(4):
        try:
            q = json.load(urllib.request.urlopen("http://127.0.0.1:8188/queue", timeout=5))
            if q["queue_running"] or q["queue_pending"]:
                return True
        except TimeoutError:
            return True      # 有開但忙到沒回應
        except Exception:
            return False     # 沒開
        time.sleep(1.5)
    return False


def wait_comfy(minutes):
    end, told = time.time() + minutes * 60, False
    while comfy_busy():
        if time.time() > end:
            sys.exit(75)     # 不硬跑，免得記憶體不夠
        if not told:
            print(f"[排隊] ComfyUI 正在生成；等它做完再配音（最多等 {minutes} 分鐘）", flush=True)
            told = True
        time.sleep(15)


held = os.environ.get("STUDIO_LOCK_HELD") == "1"
wait_comfy(30 if held else 360)     # 拿著鎖時少等一點，別讓後面的人一直卡住
if not held:   # 約吃 6GB（一兩句一段）：全機排隊，輪到了再回來跑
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
def speak(text, simplify, **kw):
    if simplify:
        text = to_simplified(text)
    audio = np.concatenate([np.array(r.audio).reshape(-1) for r in model.generate(text=text, **kw)])
    mx.clear_cache()
    return audio


def loud(a):
    a = np.abs(a)
    return float(np.sqrt(np.mean(a[a > a.max() * 0.05] ** 2))) or 1.0


def find_ref(ref, text):
    if ref in made:
        return made[ref]
    name = voice_name(ref, text)
    if not os.path.isfile(saved_voice(name)) and name in BUILTIN:
        voice, line, seed = BUILTIN[name]
        os.makedirs(VDIR, exist_ok=True)
        mx.random.seed(seed)
        tmp = saved_voice(name)[:-4] + ".new.wav"
        sf.write(tmp, speak(line, True, instruct=to_simplified(voice)), model.sample_rate)
        level(tmp, -18.0)
        os.replace(tmp, saved_voice(name))
        print(f"第一次用內建聲音，做好參考聲音：{saved_voice(name)}", flush=True)
    return saved_voice(name) if os.path.isfile(saved_voice(name)) else os.path.expanduser(ref)


t0 = time.time()
model = load(MODEL)
print(f"模型載入 {time.time()-t0:.0f}s", flush=True)
outdir = os.path.join(OUTPUT, "voice", cfg.get("folder", "misc"))
os.makedirs(outdir, exist_ok=True)
made = {}
for i, job in enumerate(cfg["jobs"], 1):
    t = time.time()
    seed = int(job["seed"]) if job.get("seed") is not None else int.from_bytes(os.urandom(3), "big")
    text, voice = job["text"].strip(), (job.get("voice") or "").strip()
    simp = job.get("simplify", cfg.get("simplify", True))
    kw = {"ref_audio": find_ref(job["ref"], text)} if job.get("ref") else {}
    if voice:
        kw["instruct"] = to_simplified(voice) if simp else voice
    mx.random.seed(seed)
    todo, takes, tmp = chunks(text), [], os.path.join(outdir, f".{job['name']}_{os.getpid()}_ref.wav")
    for part in todo:
        takes.append(speak(part, simp, **kw))
        if len(takes) == 1 and len(todo) > 1 and "ref_audio" not in kw:   # 後面幾段跟第一段用同一個聲音
            sf.write(tmp, takes[0], model.sample_rate)
            level(tmp, -18.0)
            kw = {"ref_audio": tmp}
    if os.path.exists(tmp):
        os.remove(tmp)
    gap = np.zeros(int(float(job.get("gap", cfg.get("gap", 0.35))) * model.sample_rate), np.float32)
    audio = takes[0]
    for a in takes[1:]:
        audio = np.concatenate([audio, gap, a * (loud(takes[0]) / loud(a))])
    path = os.path.join(outdir, f"{job['name']}.wav")
    base, n = path[:-4], 2
    while os.path.exists(path):   # 不覆蓋舊檔
        path, n = f"{base}_v{n}.wav", n + 1
    sf.write(path, audio, model.sample_rate)
    lufs = job.get("lufs", cfg.get("lufs", -18))
    note = level(path, float(lufs)) if lufs is not None else "音量沒調整"
    made[job["name"]] = path
    print(f"[{i}/{len(cfg['jobs'])}] {job['name']} {time.time()-t:.0f}s，{len(audio)/model.sample_rate:.1f} 秒，{len(todo)} 段，種子 {seed}，{note} -> {path}", flush=True)
print(f"完成，共 {len(cfg['jobs'])} 段，總時間 {time.time()-t0:.0f} 秒，記憶體尖峰 {mx.get_peak_memory()/1e9:.1f}GB")
