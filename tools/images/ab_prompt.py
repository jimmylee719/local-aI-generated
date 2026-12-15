"""A/B 比較兩種提示詞：同樣的 seed、同樣的尺寸，只換提示詞，做成一張對照圖。
用 ComfyUI 的 Python 執行（有 PIL），ComfyUI 要先開著：
  ~/ai-studio/comfyui/.venv/bin/python -I ab_prompt.py ab.json

ab.json：
{"name": "cat_wildcat", "w": 864, "h": 1536, "seeds": [1001, 2001],
 "variants": [
   {"label": "A",  "style": "共用畫風（可省略）", "text": "原本的提示詞"},
   {"label": "A+", "text": "照 references/prompt-quality.md 擴寫後的提示詞"}
 ]}

輸出：AI_OUTPUT/_ab/<name>/<label>_s<seed>_00001_.png，以及對照圖 AI_OUTPUT/_ab/<name>/_compare.jpg
（每一列是一個提示詞版本，每一欄是一個 seed，同一欄只差在提示詞）。
已經生過的圖會跳過，改了提示詞就換 label（例如 A+2），不會覆蓋舊圖。
"""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.abspath(os.path.join(HERE, "..", ".."))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))


def font(size):
    for f in ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def main():
    cfg = json.load(open(sys.argv[1]))
    name, seeds = cfg["name"], cfg["seeds"]
    w, h = cfg.get("w", 1024), cfg.get("h", 1024)
    outdir = os.path.join(OUTPUT, "_ab", name)
    safe = lambda s: s.replace("+", "plus").replace(" ", "_")
    path = lambda v, s: os.path.join(outdir, f"{safe(v['label'])}_s{s}_00001_.png")

    for v in cfg["variants"]:
        jobs = [{"folder": name, "name": f"{safe(v['label'])}_s{s}", "text": v["text"], "seed": s, "w": w, "h": h}
                for s in seeds if not os.path.exists(path(v, s))]
        if not jobs:
            continue
        batch = {"root": "_ab", "cfg": 1, "style": v.get("style", ""), "suffix": v.get("suffix", ""), "jobs": jobs}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(batch, f, ensure_ascii=False)
        print(f"[{v['label']}] 生成 {len(jobs)} 張…", flush=True)
        subprocess.run([sys.executable, "-I", os.path.join(STUDIO, "scripts", "gen-batch.py"), f.name], check=True)
        os.unlink(f.name)

    # 對照圖：列 = 版本，欄 = seed
    T = 360
    th = int(T * h / w) if w < h else T
    tw = T if w < h else int(T * w / h)
    head, lab = 40, 70
    sheet = Image.new("RGB", (lab + tw * len(seeds), head + th * len(cfg["variants"])), "white")
    d = ImageDraw.Draw(sheet)
    for c, s in enumerate(seeds):
        d.text((lab + c * tw + 8, 10), f"seed {s}", fill="black", font=font(20))
    for r, v in enumerate(cfg["variants"]):
        d.text((8, head + r * th + th // 2 - 14), v["label"], fill="black", font=font(26))
        for c, s in enumerate(seeds):
            p = path(v, s)
            if os.path.exists(p):
                im = Image.open(p).convert("RGB").resize((tw, th))
                sheet.paste(im, (lab + c * tw, head + r * th))
    out = os.path.join(outdir, "_compare.jpg")
    sheet.save(out, quality=88)
    print("對照圖 ->", out)


if __name__ == "__main__":
    main()
