#!/usr/bin/env python3
"""批次生圖：讀取 jobs JSON，依序送到本機 ComfyUI（127.0.0.1:8188），用 Z-Image-Turbo GGUF。
用法：python3 -I gen-batch.py jobs.json
jobs.json 格式：
{"style": "共用風格", "negative": "反向提示", "cfg": 1, "suffix": "",
 "jobs": [{"name": "boxing", "folder": "robot-fight/cards", "w": 768, "h": 768, "text": "內容"}]}
job 可選 "control": 姿勢圖路徑（OpenPose 骨架等）、"control_strength": 0.65–1.0，經 ControlNet 控制姿勢與方向。
cfg 為 1 時反向提示不會生效（Z-Image-Turbo 的特性）；cfg 大於 1 才會套用，時間約加倍。
輸出：桌面「AI素材」/images/<folder>/<name>_00001_.png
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
CONTROLNET = "Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2602-8steps.safetensors"
INPUT_DIR = os.path.join(STUDIO, "comfyui/input")


def post(path, data):
    req = urllib.request.Request(URL + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def get(path):
    return json.load(urllib.request.urlopen(URL + path))


def build(job, cfg, style, negative, suffix, seed):
    text = ", ".join(x for x in (style, job["text"]) if x) + suffix
    neg_node = ({"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": negative}} if cfg > 1 and negative
                else {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}})
    g = {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": UNET}},
        "2": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": CLIP, "type": "lumina2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": text}},
        "6": neg_node,
        "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": job["w"], "height": job["h"], "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0],
              "seed": seed, "steps": 8, "cfg": cfg, "sampler_name": "res_multistep", "scheduler": "simple", "denoise": 1}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": f"{job.get('root', 'images')}/{job['folder']}/{job['name']}"}},
    }
    if job.get("control"):  # optional pose/depth/edge image through the Z-Image Fun ControlNet (built-in nodes)
        g["20"] = {"class_type": "ModelPatchLoader", "inputs": {"name": CONTROLNET}}
        g["21"] = {"class_type": "LoadImage", "inputs": {"image": job["_control"]}}
        g["22"] = {"class_type": "ZImageFunControlnet", "inputs": {"model": ["1", 0], "model_patch": ["20", 0], "vae": ["3", 0],
                   "image": ["21", 0], "strength": job.get("control_strength", 0.8)}}
        g["4"]["inputs"]["model"] = ["22", 0]
    return g


def main():
    cfgfile = json.load(open(sys.argv[1]))
    cfg = cfgfile.get("cfg", 1)
    jobs = cfgfile["jobs"]
    t0 = time.time()
    for i, job in enumerate(jobs, 1):
        job.setdefault("root", cfgfile.get("root", "images"))  # top-level folder inside AI素材
        if job.get("control"):  # copy the control image into ComfyUI's input folder
            job["_control"] = "ctrl_" + os.path.basename(job["control"])
            shutil.copy(job["control"], os.path.join(INPUT_DIR, job["_control"]))
        seed = job.get("seed", random.randint(0, 2**31))
        pid = post("/prompt", {"extra_data": {"studio_job": os.environ.get("STUDIO_JOB", "")}, "prompt": build(job, cfg, cfgfile.get("style", ""), cfgfile.get("negative", ""),
                                               cfgfile.get("suffix", ""), seed)})["prompt_id"]
        t = time.time()
        while True:
            h = get(f"/history/{pid}")
            if h:
                h = h[pid]
                break
            if time.time() - t > 900:
                post("/interrupt", {})
                print(f"[{i}/{len(jobs)}] {job['name']} 超過 15 分鐘，已中止", flush=True)
                return 1
            time.sleep(1)
        status = h["status"]["status_str"]
        files = [im["subfolder"] + "/" + im["filename"] for o in h["outputs"].values() for im in o.get("images", [])]
        print(f"[{i}/{len(jobs)}] {job['name']} {status} {time.time()-t:.0f}s seed={seed} {files}", flush=True)
        if status != "success":
            return 1
    print(f"完成，共 {len(jobs)} 張，總時間 {time.time()-t0:.0f} 秒", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
