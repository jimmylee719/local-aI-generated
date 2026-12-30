"""3D 轉寫實：Wan2.2-Fun-5B-Control 照「輪廓線影片」的動作和運鏡，生成照片質感的影片。
用法：comfyui/.venv/bin/python -I scripts/gen-wan-control.py jobs.json（自己會排全機的隊）
工作：{"jobs":[{"name","control":輪廓線影片,"ref":真實化參考圖,"init":3D 畫面影片(可省),"denoise":0.88,"text","w":960,"h":544,"frames":81,"seed","folder"}]}
預設用加速檔：強度 0.6、6 步、cfg 1（960×544、81 格約 7 分鐘）；"lora": null 改回原本 20 步、cfg 5（約 25 分鐘）。
輸出 AI_OUTPUT/videos/<folder>/<name>。做法見 skill 的 references/video.md §3f。"""
import os, sys, json, time, shutil, importlib.util
ST = os.path.expanduser("~/ai-studio")
LORA = "Wan2_2_5B_FastWanFullAttn_lora_rank_128_bf16.safetensors"
if os.environ.get("STUDIO_LOCK_HELD") != "1":
    os.execv("/usr/bin/python3", ["python3", "-I", ST + "/tools/heavy.py", "--comfy", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])
sp = importlib.util.spec_from_file_location("g", ST + "/scripts/gen-wan-i2v.py"); G = importlib.util.module_from_spec(sp); sp.loader.exec_module(G)
NEG = "3d render, cgi, video game, cartoon, plastic, toy, mannequin, 色调艳丽，过曝，细节模糊不清，字幕，画作，最差质量，低质量，JPEG压缩残留，畸形的，静止不动的画面，三条腿"
def inp(p): n = "ctl_" + os.path.basename(p); shutil.copy(os.path.expanduser(p), os.path.join(G.INPUT_DIR, n)); return n
def build(j):
    w, h, L = j.get("w", 960), j.get("h", 544), j.get("frames", 81); lora = j.get("lora", LORA)
    g = {"1": ("UnetLoaderGGUF", dict(unet_name=j.get("unet", "Wan2.2-Fun-5B-Control-Q6_K.gguf"))), "2": ("CLIPLoaderGGUF", dict(clip_name="umt5-xxl-encoder-Q4_K_M.gguf", type="wan")),
         "3": ("VAELoader", dict(vae_name="wan2.2_vae.safetensors")), "4": ("ModelSamplingSD3", dict(model=["1", 0], shift=j.get("shift", 8))),
         "5": ("CLIPTextEncode", dict(clip=["2", 0], text=j["text"])), "6": ("CLIPTextEncode", dict(clip=["2", 0], text=j.get("negative", NEG))),
         "20": ("LoadVideo", dict(file=inp(j["control"]))), "21": ("GetVideoComponents", dict(video=["20", 0]))}
    c = dict(positive=["5", 0], negative=["6", 0], vae=["3", 0], width=w, height=h, length=L, batch_size=1, control_video=["21", 0])
    if j.get("ref"): g["12"] = ("LoadImage", dict(image=inp(j["ref"]))); c["ref_image"] = ["12", 0]
    g["7"] = ("Wan22FunControlToVideo", c); lat = ["7", 2]
    if j.get("init"):
        g["22"] = ("LoadVideo", dict(file=inp(j["init"]))); g["23"] = ("GetVideoComponents", dict(video=["22", 0]))
        g["24"] = ("ImageFromBatch", dict(image=["23", 0], batch_index=0, length=L)); g["25"] = ("ImageScale", dict(image=["24", 0], upscale_method="lanczos", width=w, height=h, crop="center"))
        g["26"] = ("VAEEncode", dict(pixels=["25", 0], vae=["3", 0])); lat = ["26", 0]
    if lora: g["31"] = ("LoraLoaderModelOnly", dict(model=["1", 0], lora_name=lora, strength_model=j.get("lora_w", .6))); g["4"][1]["model"] = ["31", 0]
    g["8"] = ("KSampler", dict(model=["4", 0], positive=["7", 0], negative=["7", 1], latent_image=lat, seed=j.get("seed", 1), steps=j.get("steps", 6 if lora else 20),
              cfg=j.get("cfg", 1 if lora else 5), sampler_name=j.get("sampler", "uni_pc"), scheduler="simple", denoise=j.get("denoise", .88 if j.get("init") else 1)))
    g["9"] = ("VAEDecodeTiled", dict(samples=["8", 0], vae=["3", 0], tile_size=512, overlap=64, temporal_size=32, temporal_overlap=8))
    g["10"] = ("CreateVideo", dict(images=["9", 0], fps=24)); g["11"] = ("SaveVideo", dict(video=["10", 0], filename_prefix=f"videos/{j.get('folder', 'control')}/{j['name']}", format="auto", codec="auto"))
    return {k: dict(class_type=a, inputs=b) for k, (a, b) in g.items()}
G.build = build; sys.exit(G.main())
