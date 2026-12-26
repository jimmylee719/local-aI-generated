#!/usr/bin/env python3
"""批次生音效：MOSS-SoundEffect v2.0（Apache-2.0），在獨立環境 ~/ai-studio/sfx-env 執行，不經過 ComfyUI。
用法：~/ai-studio/sfx-env/bin/python -I ~/ai-studio/scripts/gen-sfx.py sfx_jobs.json
sfx_jobs.json 格式：
{"folder": "pixel-biohazard", "steps": 50, "jobs": [{"name": "footstep_snow", "text": "英文或中文描述", "seconds": 3, "seed": 1}]}
輸出：桌面「AI素材」/sfx/<folder>/<name>.wav（48kHz 單聲道）
注意：模型每次都算滿 30 秒再裁切，所以短音效也不會比較快；把多個描述放進同一個 jobs 檔，模型只載入一次。
"""
import json, os, sys, time

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    # 全機一次只跑一個大程式：自己去排隊（tools/heavy.py），輪到了再重新執行這支
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "tools", "heavy.py"),
                                  "--free", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))  # 安裝根目錄
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))  # 成品輸出根目錄
os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")  # 原始碼的 torch.compile 是給 NVIDIA 顯卡用的，Mac 上關掉
os.environ.setdefault("HF_HUB_OFFLINE", "1")        # 只讀本機模型，不連網
import torch, soundfile

sys.path.insert(0, os.path.join(STUDIO, "vendor/moss-tts"))
from moss_soundeffect_v2 import MossSoundEffectPipeline
from moss_soundeffect_v2.diffsynth.models.dac_vae import DAC
from moss_soundeffect_v2.diffsynth.models import wan_audio_dit, wan_video_dit
from moss_soundeffect_v2.diffsynth.pipelines import wan_audio

MODEL = os.path.join(STUDIO, "models-sfx/MOSS-SoundEffect-v2.0")
OUT = os.path.join(OUTPUT, "sfx")


def safe_dac_load(path, *args, **kwargs):
    # 原本的 DAC.load 會先嘗試執行檔案裡打包的程式碼；這裡只讀權重（weights_only）
    d = torch.load(path, "cpu", weights_only=True)
    model = DAC(**d["metadata"]["kwargs"])
    model.load_state_dict(d["state_dict"], strict=False)
    model.metadata = d["metadata"]
    return model


DAC.load = safe_dac_load


def sinusoidal_embedding_1d(dim, position):
    # Mac 的 MPS 不支援 float64：照原本的算法在 CPU 上用 float64 算，再搬回原裝置
    pos = position.detach().cpu().double()
    sinusoid = torch.outer(pos, torch.pow(10000, -torch.arange(dim // 2, dtype=torch.float64).div(dim // 2)))
    x = torch.cat([torch.cos(sinusoid), torch.sin(sinusoid)], dim=1)
    return x.to(position.device, position.dtype)


_orig_freqs = wan_audio_dit.precompute_freqs_cis


def precompute_freqs_cis(*args, **kwargs):
    # 位置頻率一樣用 float64 算，存成 complex64（原始碼註解也寫 complex64），MPS 才放得下
    return _orig_freqs(*args, **kwargs).to(torch.complex64)


wan_audio_dit.precompute_freqs_cis = precompute_freqs_cis

for _m in (wan_audio, wan_audio_dit, wan_video_dit):
    if hasattr(_m, "sinusoidal_embedding_1d"):
        _m.sinusoidal_embedding_1d = sinusoidal_embedding_1d


def main():
    cfg = json.load(open(sys.argv[1]))
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    t0 = time.time()
    pipe = MossSoundEffectPipeline.from_pretrained(MODEL, torch_dtype=torch.bfloat16, device=device)
    # 官方載入器只把文字編碼器轉 bf16，主模型（DiT 1.42B）仍是 float32（約 5.7GB），16GB 會大量 swap。
    # 只轉權重、不轉 buffer（RoPE 頻率是 complex，轉了會出錯）。實測 2026-11-30：10 步 427 秒 → 34 秒，輸出相關係數 0.999。
    for p in pipe.transformer.parameters():
        p.data = p.data.to(torch.bfloat16)
    if device == "mps":
        torch.mps.empty_cache()
    print(f"模型載入 {time.time()-t0:.0f}s，裝置 {device}", flush=True)
    outdir = os.path.join(OUT, cfg.get("folder", "misc"))
    os.makedirs(outdir, exist_ok=True)
    for i, job in enumerate(cfg["jobs"], 1):
        t = time.time()
        audio = pipe(prompt=job["text"], seconds=job.get("seconds", 5), seed=job.get("seed", 0),
                     num_inference_steps=job.get("steps", cfg.get("steps", 50)), cfg_scale=job.get("cfg", 4.0))
        wav = audio[0].detach().float().cpu().numpy().T
        path = os.path.join(outdir, f"{job['name']}.wav")
        peak = float(abs(wav).max()) if wav.size else 0.0
        if peak > 0.89:  # 模型有時會輸出到 0 dBFS（破音）；整段等比例降到 -1 dBFS，不改變聲音
            wav = wav * (0.89 / peak)
            print(f"  峰值 {peak:.2f} 太高，已降到 -1 dBFS", flush=True)
        soundfile.write(path, wav, pipe.sample_rate)
        print(f"[{i}/{len(cfg['jobs'])}] {job['name']} {time.time()-t:.0f}s -> {path}", flush=True)
    print(f"完成，共 {len(cfg['jobs'])} 個，總時間 {time.time()-t0:.0f} 秒", flush=True)


if __name__ == "__main__":
    main()
