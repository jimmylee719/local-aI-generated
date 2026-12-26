#!/usr/bin/env python3
"""批次中文（與英日韓等 10 種語言）配音：Qwen3-TTS-12Hz-1.7B-CustomVoice（Apache-2.0），環境 ~/ai-studio/tts-zh-env。
用法：~/ai-studio/tts-zh-env/bin/python -I ~/ai-studio/scripts/gen-voice-zh.py voice_jobs.json
voice_jobs.json：
{"folder": "專案", "jobs": [{"name": "intro", "text": "要念的文字（寫繁體即可，送進模型前會自動轉簡體以免唸錯；加 "simplify": false 可關掉）", "speaker": "Serena",
  "instruct": "用台灣口音、自然平穩的旁白語氣說", "language": "Chinese"}],
 "gen": {"temperature": 0.7, "top_p": 0.9}}   # gen 可省略：預設 0.7／0.9（2026-12-15 實測比官方 0.9／1.0 少錯字、聽起來較舒服），也可寫在單一 job 裡
聲音（speaker）：Serena 溫柔女聲、Vivian 明亮女聲、Uncle_Fu 低沉男聲、Dylan 北京腔男聲、Eric 四川腔男聲、
  Ryan／Aiden 英文男聲、Ono_Anna 日文女聲、Sohee 韓文女聲。instruct 可省略。
輸出：桌面「AI素材」/voice/<folder>/<name>.wav。實測（M6 16GB、MPS bf16）：約 1 秒做 1 秒語音。
做完請用 tools/ears/listen.py transcribe 聽打回來比對，念錯的字改寫法（同音字、加空格）再生一次。
"""
import json, os, shutil, subprocess, sys, time

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    # 全機一次只跑一個大程式：自己去排隊（tools/heavy.py），輪到了再重新執行這支
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "tools", "heavy.py"),
                                  "--free", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # 只讀本機模型，不連網
import torch, soundfile as sf
from qwen_tts import Qwen3TTSModel

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
MODEL = os.path.join(STUDIO, "models-tts-zh/Qwen3-TTS-12Hz-1.7B-CustomVoice")

def to_simplified(s):
    """模型主要學簡體：繁體字（獵、導、縮…）常被唸錯成別的字。送進模型前用 OpenCC 轉成簡體，
    只換字不換詞（tw2s），唸出來仍是原本的句子；字幕照用原本的繁體稿。"""
    if not s or not shutil.which("opencc"):
        return s
    r = subprocess.run(["opencc", "-c", "tw2s"], input=s, capture_output=True, text=True)
    return r.stdout.rstrip("\n") if r.returncode == 0 and r.stdout.strip() else s


if len(sys.argv) < 2:
    sys.exit(__doc__)
cfg = json.load(open(sys.argv[1]))
if not os.path.isdir(MODEL):
    sys.exit(f"找不到模型 {MODEL}：先執行 python3 -I setup/download_models.py --only voice-zh")
dev = "mps" if torch.backends.mps.is_available() else "cpu"
t0 = time.time()
model = Qwen3TTSModel.from_pretrained(MODEL, device_map=dev, dtype=torch.bfloat16 if dev == "mps" else torch.float32,
                                      attn_implementation="sdpa")
print(f"模型載入 {time.time()-t0:.0f}s，裝置 {dev}", flush=True)
outdir = os.path.join(OUTPUT, "voice", cfg.get("folder", "misc"))
os.makedirs(outdir, exist_ok=True)
for i, job in enumerate(cfg["jobs"], 1):
    t = time.time()
    text, instruct = job["text"], job.get("instruct")
    if job.get("simplify", cfg.get("simplify", True)):
        text, instruct = to_simplified(text), to_simplified(instruct)
    kw = dict(text=text, language=job.get("language", "Chinese"), speaker=job.get("speaker", "Serena"))
    if instruct:
        kw["instruct"] = instruct
    kw.update({"temperature": 0.7, "top_p": 0.9, **cfg.get("gen", {}), **job.get("gen", {})})  # 取樣設定：預設 0.7／0.9，工作檔可覆寫
    wavs, sr = model.generate_custom_voice(**kw)
    path = os.path.join(outdir, f"{job['name']}.wav")
    if os.path.exists(path) and not cfg.get("overwrite"):
        base, n = path[:-4], 2
        while os.path.exists(f"{base}_v{n}.wav"):
            n += 1
        path = f"{base}_v{n}.wav"  # 不覆蓋舊檔
    sf.write(path, wavs[0], sr)
    print(f"[{i}/{len(cfg['jobs'])}] {job['name']} {time.time()-t:.0f}s，{len(wavs[0])/sr:.1f} 秒 -> {path}", flush=True)
print(f"完成，共 {len(cfg['jobs'])} 段，總時間 {time.time()-t0:.0f} 秒")
