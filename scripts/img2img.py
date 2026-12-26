#!/usr/bin/env python3
"""img2img with Z-Image-Turbo GGUF through local ComfyUI (127.0.0.1:8188).
Usage: python3 -I img2img.py jobs.json
jobs.json: {"style": "...", "jobs": [{"name": "x", "folder": "heater/x", "image": "/abs/path.png",
             "text": "prompt", "denoise": 0.35, "seed": 1}]}
The input image is copied into ComfyUI's input folder. Output: ~/Desktop/AI素材/images/<folder>/<name>_00001_.png
"""
import json, os, random, shutil, sys, time, urllib.request

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    # 全機一次只跑一個大程式：自己去排隊（tools/heavy.py），輪到了再重新執行這支
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "tools", "heavy.py"),
                                  "--comfy", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))  # 安裝根目錄
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))  # 成品輸出根目錄

URL = "http://127.0.0.1:8188"
UNET, CLIP, VAE = "z-image-turbo-Q5_K_M.gguf", "Qwen3-4B-Q4_K_M.gguf", "ae.safetensors"
INPUT_DIR = os.path.join(STUDIO, "comfyui/input")


def post(path, data):
    req = urllib.request.Request(URL + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def get(path):
    return json.load(urllib.request.urlopen(URL + path))


def build(job, style, seed):
    text = ", ".join(x for x in (style, job["text"]) if x)
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": UNET}},
        "2": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": CLIP, "type": "lumina2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": text}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "7": {"class_type": "LoadImage", "inputs": {"image": job["_input"]}},
        "11": {"class_type": "VAEEncode", "inputs": {"pixels": ["7", 0], "vae": ["3", 0]}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["11", 0],
              "seed": seed, "steps": job.get("steps", 8), "cfg": 1, "sampler_name": "res_multistep", "scheduler": "simple",
              "denoise": job["denoise"]}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": f"images/{job['folder']}/{job['name']}"}},
    }


def main():
    cfg = json.load(open(sys.argv[1]))
    t0 = time.time()
    for i, job in enumerate(cfg["jobs"], 1):
        fn = "i2i_" + os.path.basename(job["image"])
        shutil.copy(job["image"], os.path.join(INPUT_DIR, fn))
        job["_input"] = fn
        seed = job.get("seed", random.randint(0, 2**31))
        pid = post("/prompt", {"extra_data": {"studio_job": os.environ.get("STUDIO_JOB", "")}, "prompt": build(job, cfg.get("style", ""), seed)})["prompt_id"]
        t = time.time()
        while True:
            h = get(f"/history/{pid}")
            if h:
                h = h[pid]
                break
            if time.time() - t > 900:
                post("/interrupt", {})
                print(f"[{i}] {job['name']} timeout", flush=True)
                return 1
            time.sleep(1)
        status = h["status"]["status_str"]
        files = [im["subfolder"] + "/" + im["filename"] for o in h["outputs"].values() for im in o.get("images", [])]
        print(f"[{i}/{len(cfg['jobs'])}] {job['name']} {status} {time.time()-t:.0f}s {files}", flush=True)
        if status != "success":
            return 1
    print(f"done {time.time()-t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
