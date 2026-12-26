#!/usr/bin/env python3
"""圖生影片：用本機 ComfyUI 的 FastWan2.2-TI2V-5B（Wan2.2 5B 的 3 步蒸餾版，GGUF Q6_K），從一張起始圖生一小段影片。
用法：~/ai-studio/comfyui/.venv/bin/python -I gen-wan-i2v.py jobs.json
jobs.json：{"jobs": [{"image": "/絕對路徑/start.png", "text": "英文動作描述", "name": "輸出名", "folder": "lofi-channel/clips",
             "w": 640, "h": 352, "frames": 81, "seed": 1}]}
- 預設：FastWan，ManualSigmas "1, 0.757, 0.522, 0" + lcm 取樣（DMD 蒸餾用法），cfg 1，不用 steps。
- 16GB 實測（2026-11-30）：640x352、81 格 80 秒（舊版 Wan2.2 要 616 秒）；960x544、81 格 227 秒；768x768、81 格 469 秒。
- 注意：後半段顏色與細節會偏離起始圖；畫面裡的文字會被重畫成亂碼，文字請在影片做好後用程式疊上去。
- 寬高需為 32 的倍數；frames 需為 4 的倍數 + 1；24fps。
- 選項："shift"（實測對 ManualSigmas 無作用）、"tiled" 分塊解碼（預設開；2026-12-15 實測 1280×704 一般解碼會記憶體不足、退回分塊但已拖到 14 分鐘，分塊直接做 3 分鐘、畫面一樣）、"timeout_min" 單段上限（預設 30，超過就中止並繼續下一段）。
- 輸出：桌面「AI素材」/videos/<folder>/<name>_00001_.mp4
"""
import json, os, sys, time, urllib.request

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    # 全機一次只跑一個大程式：自己去排隊（tools/heavy.py），輪到了再重新執行這支
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "tools", "heavy.py"),
                                  "--comfy", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))  # 安裝根目錄
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))  # 成品輸出根目錄
from PIL import Image

URL = "http://127.0.0.1:8188"
INPUT_DIR = os.path.join(STUDIO, "comfyui/input")
NEG = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，"
       "畸形的，毁容的，形态畸形的肢体，静止不动的画面，杂乱的背景，三条腿，多余的腿，两只猫，倒着走，镜头移动")


def post(path, data):
    req = urllib.request.Request(URL + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    body = urllib.request.urlopen(req).read()
    return json.loads(body) if body.strip() else {}  # /interrupt 回空內容


def get(path):
    return json.load(urllib.request.urlopen(URL + path))


def build(job):
    w, h = job.get("w", 1280), job.get("h", 704)  # 預設原生解析度（畫質優先；趕時間用 960×544）
    name = f"wan_start_{job['name']}.png"
    Image.open(os.path.expanduser(job["image"])).convert("RGB").resize((w, h), Image.LANCZOS).save(os.path.join(INPUT_DIR, name))
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": job.get("unet", "FastWan2.2-TI2V-5B-Q6_K-comfy.gguf")}},
        "2": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": "umt5-xxl-encoder-Q4_K_M.gguf", "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
        "4": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": job.get("shift", 8)}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": job["text"]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": job.get("negative", NEG)}},
        "12": {"class_type": "LoadImage", "inputs": {"image": name}},
        "7": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"vae": ["3", 0], "width": w, "height": h,
              "length": job.get("frames", 81), "batch_size": 1, "start_image": ["12", 0]}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0],
              "seed": job.get("seed", 1), "steps": job.get("steps", 20), "cfg": job.get("cfg", 5), "sampler_name": "uni_pc",
              "scheduler": "simple", "denoise": 1}} if job.get("classic") else
             {"class_type": "SamplerCustom", "inputs": {"model": ["4", 0], "add_noise": True, "noise_seed": job.get("seed", 1),
              "cfg": job.get("cfg", 1), "positive": ["5", 0], "negative": ["6", 0], "sampler": ["13", 0], "sigmas": ["14", 0],
              "latent_image": ["7", 0]}},
        "13": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": job.get("sampler", "lcm")}},
        "14": {"class_type": "ManualSigmas", "inputs": {"sigmas": job.get("sigmas", "1, 0.757, 0.522, 0")}},
        "9": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["8", 0], "vae": ["3", 0], "tile_size": job.get("tile_size", 512),
              "overlap": 64, "temporal_size": job.get("temporal_size", 32), "temporal_overlap": 8}} if job.get("tiled", True) else
             {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "CreateVideo", "inputs": {"images": ["9", 0], "fps": 24}},
        "11": {"class_type": "SaveVideo", "inputs": {"video": ["10", 0], "filename_prefix": f"videos/{job['folder']}/{job['name']}",
               "format": "auto", "codec": "auto"}},
    }


def main():
    cfg = json.load(open(sys.argv[1]))
    jobs, failed = cfg["jobs"], []
    for i, job in enumerate(jobs, 1):
        limit = job.get("timeout_min", cfg.get("timeout_min", 30)) * 60  # 單段上限，預設 30 分鐘
        pid = post("/prompt", {"extra_data": {"studio_job": os.environ.get("STUDIO_JOB", "")}, "prompt": build(job)})["prompt_id"]
        t = time.time()
        while True:
            h = get(f"/history/{pid}")
            if h:
                h = h[pid]
                break
            if time.time() - t > limit:
                post("/interrupt", {})  # 只在步驟之間生效；卡在 VAE 解碼等單一長步驟時要等它做完
                print(f"[{i}/{len(jobs)}] {job['name']} 超過 {limit // 60:.0f} 分鐘，已送出中止，等它停下來…", flush=True)
                while not get(f"/history/{pid}"):
                    time.sleep(5)
                h = None
                break
            time.sleep(2)
        if h is None:
            failed.append(job["name"])
            continue
        st = h["status"]["status_str"]
        files = [o2["subfolder"] + "/" + o2["filename"] for o in h["outputs"].values() for k in ("images", "videos", "gifs") for o2 in o.get(k, [])]
        print(f"[{i}/{len(jobs)}] {job['name']} {st} {time.time()-t:.0f}s {files}", flush=True)
        if st != "success":
            print(json.dumps(h["status"].get("messages", [])[-1:], ensure_ascii=False)[:2000], flush=True)
            failed.append(job["name"])
    if failed:
        print("失敗或中止：" + "、".join(failed), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
