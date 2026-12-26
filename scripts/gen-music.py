#!/usr/bin/env python3
"""批次生音樂：讀取 jobs JSON，依序送到本機 ComfyUI（127.0.0.1:8188），用 ACE-Step 1.5 turbo（內建節點）。
用法：python3 -I gen-music.py music_jobs.json
music_jobs.json 格式：
{"root": "music", "jobs": [{"folder": "pixel-biohazard", "name": "bgm_explore", "tags": "曲風、樂器、情緒描述（英文效果較好）",
  "lyrics": "[Instrumental]", "seconds": 60, "bpm": 90, "key": "D minor", "language": "en", "seed": 1}]}
純音樂：lyrics 填 "[Instrumental]"。gain_db（預設 -4）在存檔前調整音量：ACE-Step 輸出常超過上限，不降會削波破音。有歌詞時用 [Verse] [Chorus] 等段落標記，language 設成歌詞語言（中文用 zh）。
輸出：桌面「AI素材」/<root>/<folder>/<name>_00001_.mp3
"""
import os
import json, random, sys, time, urllib.request

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    # 全機一次只跑一個大程式：自己去排隊（tools/heavy.py），輪到了再重新執行這支
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "tools", "heavy.py"),
                                  "--comfy", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])

URL = "http://127.0.0.1:8188"
UNET, TE_SMALL, TE_LM, VAE = ("acestep_v1.5_turbo.safetensors", "qwen_0.6b_ace15.safetensors",
                              "qwen_1.7b_ace15.safetensors", "ace_1.5_vae.safetensors")


def post(path, data):
    req = urllib.request.Request(URL + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def get(path):
    return json.load(urllib.request.urlopen(URL + path))


def build(job, seed):
    secs = job.get("seconds", 60)
    return {  # 依官方範本 audio_ace_step_1_5_split.json
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": UNET, "weight_dtype": "default"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": TE_SMALL, "clip_name2": TE_LM, "type": "ace"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "5": {"class_type": "TextEncodeAceStepAudio1.5", "inputs": {
            "clip": ["2", 0], "tags": job["tags"], "lyrics": job.get("lyrics", "[Instrumental]"), "seed": seed,
            "bpm": job.get("bpm", 120), "duration": secs, "timesignature": str(job.get("timesig", 4)),
            "language": job.get("language", "en"), "keyscale": job.get("key", "C major"), "generate_audio_codes": True,
            "cfg_scale": 2.0, "temperature": 0.85, "top_p": 0.9, "top_k": 0, "min_p": 0.0}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "7": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": secs, "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["7", 0],
              "seed": seed, "steps": 8, "cfg": 1, "sampler_name": "euler", "scheduler": "simple", "denoise": 1}},
        "9": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "11": {"class_type": "AudioAdjustVolume", "inputs": {"audio": ["9", 0], "volume": job.get("gain_db", -4)}},
        "10": {"class_type": "SaveAudioMP3", "inputs": {"audio": ["11", 0], "quality": "V0",
               "filename_prefix": f"{job['root']}/{job['folder']}/{job['name']}"}},
    }


def main():
    cfgfile = json.load(open(sys.argv[1]))
    jobs = cfgfile["jobs"]
    t0 = time.time()
    for i, job in enumerate(jobs, 1):
        job.setdefault("root", cfgfile.get("root", "music"))
        seed = job.get("seed", random.randint(0, 2**31))
        pid = post("/prompt", {"extra_data": {"studio_job": os.environ.get("STUDIO_JOB", "")}, "prompt": build(job, seed)})["prompt_id"]
        t = time.time()
        while True:
            h = get(f"/history/{pid}")
            if h:
                h = h[pid]
                break
            if time.time() - t > 1800:
                post("/interrupt", {})
                print(f"[{i}/{len(jobs)}] {job['name']} 超過 30 分鐘，已中止", flush=True)
                return 1
            time.sleep(1)
        status = h["status"]["status_str"]
        files = [a["subfolder"] + "/" + a["filename"] for o in h["outputs"].values() for a in o.get("audio", [])]
        print(f"[{i}/{len(jobs)}] {job['name']} {status} {time.time()-t:.0f}s seed={seed} {files}", flush=True)
        if status != "success":
            print(json.dumps(h["status"].get("messages", [])[-1:], ensure_ascii=False)[:2000], flush=True)
            return 1
    print(f"完成，共 {len(jobs)} 首，總時間 {time.time()-t0:.0f} 秒", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
