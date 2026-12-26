#!/usr/bin/env python3
"""局部重繪：在原圖上只重畫遮罩範圍（白色＝重畫），其他地方保持原樣。用本機 ComfyUI + Z-Image-Turbo GGUF。
用法：~/ai-studio/comfyui/.venv/bin/python -I gen-inpaint.py jobs.json
jobs.json：{"jobs": [{"image": "/絕對路徑/原圖.png", "mask": "/絕對路徑/遮罩.png", "text": "整張圖的描述（含遮罩內要出現的東西）",
             "name": "輸出名", "folder": "lofi-channel/poses", "seed": 1, "denoise": 1.0, "feather": 12}]}
輸出：桌面「AI素材」/images/<folder>/<name>_00001_.png（模型原始輸出）
      以及 <name>.png：用羽化遮罩貼回原圖的版本，遮罩外與原圖逐像素相同（拿來做動畫用這張）。
"""
import json, os, shutil, sys, time, urllib.request

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    # 全機一次只跑一個大程式：自己去排隊（tools/heavy.py），輪到了再重新執行這支
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "tools", "heavy.py"),
                                  "--comfy", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))  # 安裝根目錄
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))  # 成品輸出根目錄
from PIL import Image, ImageFilter

URL = "http://127.0.0.1:8188"
INPUT_DIR = os.path.join(STUDIO, "comfyui/input")
OUT_ROOT = OUTPUT


def post(path, data):
    req = urllib.request.Request(URL + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def get(path):
    return json.load(urllib.request.urlopen(URL + path))


def build(job, img_name, mask_name):
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "z-image-turbo-Q5_K_M.gguf"}},
        "2": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": "Qwen3-4B-Q4_K_M.gguf", "type": "lumina2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": job["text"]}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "11": {"class_type": "LoadImage", "inputs": {"image": img_name}},
        "12": {"class_type": "LoadImageMask", "inputs": {"image": mask_name, "channel": "red"}},
        "13": {"class_type": "VAEEncode", "inputs": {"pixels": ["11", 0], "vae": ["3", 0]}},
        "14": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["13", 0], "mask": ["12", 0]}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["14", 0],
              "seed": job.get("seed", 1), "steps": 8, "cfg": 1, "sampler_name": "res_multistep", "scheduler": "simple",
              "denoise": job.get("denoise", 1.0)}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": f"images/{job['folder']}/{job['name']}"}},
    }


def main():
    jobs = json.load(open(sys.argv[1]))["jobs"]
    for i, job in enumerate(jobs, 1):
        img_name, mask_name = f"inp_{job['name']}.png", f"inp_{job['name']}_mask.png"
        shutil.copy(job["image"], os.path.join(INPUT_DIR, img_name))
        Image.open(job["mask"]).convert("RGB").save(os.path.join(INPUT_DIR, mask_name))
        pid = post("/prompt", {"extra_data": {"studio_job": os.environ.get("STUDIO_JOB", "")}, "prompt": build(job, img_name, mask_name)})["prompt_id"]
        t = time.time()
        while True:
            h = get(f"/history/{pid}")
            if h:
                h = h[pid]
                break
            time.sleep(1)
        st = h["status"]["status_str"]
        files = [a["subfolder"] + "/" + a["filename"] for o in h["outputs"].values() for a in o.get("images", [])]
        if st != "success":
            print(f"[{i}/{len(jobs)}] {job['name']} {st}", json.dumps(h["status"].get("messages", [])[-1:], ensure_ascii=False)[:1500], flush=True)
            return 1
        gen = Image.open(os.path.join(OUT_ROOT, files[0])).convert("RGB")
        base = Image.open(job["image"]).convert("RGB")
        m = Image.open(job["mask"]).convert("L").filter(ImageFilter.GaussianBlur(job.get("feather", 12)))
        comp = Image.composite(gen.resize(base.size), base, m)
        comp_path = os.path.join(OUT_ROOT, "images", job["folder"], job["name"] + ".png")
        comp.save(comp_path)
        print(f"[{i}/{len(jobs)}] {job['name']} {st} {time.time()-t:.0f}s -> {comp_path}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
