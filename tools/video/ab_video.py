"""A/B 比較多支 AI 影片片段：同一套後製（取段、放大、2.39:1 裁切、調色），排成一支對照影片。
用 ComfyUI 的 Python 執行（有 PIL、numpy）：
  ~/ai-studio/comfyui/.venv/bin/python -I ab_video.py ab_video.json

ab_video.json：
{"out": "~/Desktop/AI素材/_ab/heroine/_compare.mp4",
 "start": 8, "n": 67, "crop_shift": -110, "aspect": 2.39,
 "clips":  [{"label": "V1 原版", "file": "/絕對路徑/clip1.mp4"},
            {"label": "V1 顏色拉回", "file": "/絕對路徑/clip1.mp4", "match": "/絕對路徑/起始圖.png", "match_strength": 0.8}],
 "grades": ["film", "bright"]}

- 每一列是一支片段，每一欄是一種調色；同一欄只差在片段本身。
- 調色：none（不調）、film（預告用的柔和 S 曲線＋青橘＋重暗角）、bright（同色調、較亮、暗角較輕）。
- match：把每一格的顏色（各色版的平均與對比）拉回起始圖，修後半段的色偏，不用重新生成；
  match_strength 0–1（預設 0.8，1 是完全拉回）。動作、構圖不會變。
- 另外輸出 _compare_frames.jpg（每支取開頭、中段、結尾三格）和每支片段的亮度變化，
  亮度一路往下掉代表影片後半段變暗，是常見的漂移。
"""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PANEL_W = 960


def font(size):
    for f in ("/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/STHeiti Medium.ttc"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def read_frames(path):
    w, h = map(int, subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "stream=width,height", "-of", "csv=p=0", path],
                                   capture_output=True, text=True, check=True).stdout.strip().split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def color_match(frames, ref, strength=0.8):
    """逐格把顏色統計拉回參考圖（Reinhard 色彩轉移，在 RGB 各色版做平均與標準差對齊）。"""
    r = ref.reshape(-1, 3).astype(np.float32)
    mu_r, sd_r = r.mean(0), r.std(0) + 1e-6
    out = []
    for f in frames:
        x = f.astype(np.float32)
        mu, sd = x.reshape(-1, 3).mean(0), x.reshape(-1, 3).std(0) + 1e-6
        y = (x - mu) / sd * sd_r + mu_r
        out.append(np.clip(x + strength * (y - x), 0, 255).astype(np.uint8))
    return np.stack(out)


def make_grader(pw, ph, kind, rng):
    yy, xx = np.mgrid[0:ph, 0:pw]
    r2 = ((xx - pw / 2) / (pw / 2)) ** 2 * 0.7 + ((yy - ph / 2) / (ph / 2)) ** 2 * 0.5
    strength, floor, s_amt, lift = {"film": (0.38, 0.55, 0.55, 0.0), "bright": (0.18, 0.78, 0.35, 0.06)}.get(kind, (0, 1, 0, 0))
    vig = np.clip(1 - strength * r2, floor, 1)[..., None].astype(np.float32)

    def grade(img):
        if kind == "none":
            return img
        x = img.astype(np.float32) / 255
        x = x * x * (3 - 2 * x) * s_amt + x * (1 - s_amt)          # S 曲線
        x = x + lift * (1 - x)                                     # 提亮暗部（bright）
        lum = x.mean(axis=2, keepdims=True)
        x = x + np.clip(1 - lum * 2, 0, 1) * np.array([-0.03, 0.01, 0.035]) \
              + np.clip(lum * 2 - 1, 0, 1) * np.array([0.04, 0.012, -0.03])
        x = x * vig + rng.normal(0, 0.014, x.shape[:2])[..., None]
        return np.clip(x * 255, 0, 255).astype(np.uint8)
    return grade


def main():
    cfg = json.load(open(sys.argv[1]))
    out = os.path.expanduser(cfg["out"])
    start, n, shift = cfg.get("start", 8), cfg.get("n", 67), cfg.get("crop_shift", 0)
    pw = PANEL_W
    ph = int(round(pw / cfg.get("aspect", 2.39) / 2) * 2)
    grades, clips = cfg.get("grades", ["film", "bright"]), cfg["clips"]
    rng = np.random.default_rng(7)
    graders = [make_grader(pw, ph, g, rng) for g in grades]
    head, lab = 44, 0
    W, H = pw * len(grades), head + (ph + 34) * len(clips)
    W, H = W + W % 2, H + H % 2

    shots = []
    for c in clips:
        fr = read_frames(os.path.expanduser(c["file"]))[start:start + n]
        if c.get("match"):
            ref = Image.open(os.path.expanduser(c["match"])).convert("RGB").resize((fr.shape[2], fr.shape[1]), Image.LANCZOS)
            fr = color_match(fr, np.asarray(ref), c.get("match_strength", 0.8))
        crops = []
        for f in fr:
            im = Image.fromarray(f).resize((pw, int(pw * f.shape[0] / f.shape[1])), Image.LANCZOS)
            top = (im.height - ph) // 2 + int(shift * pw / 1920)
            crops.append(np.asarray(im.crop((0, top, pw, top + ph))))
        shots.append(crops)
        lum = [float(x.mean()) for x in crops]
        q = len(lum) // 4
        print(f"{c['label']}: 亮度 開頭 {np.mean(lum[:q]):.0f} → 中段 {np.mean(lum[q:3*q]):.0f} → 結尾 {np.mean(lum[3*q:]):.0f}"
              f"（{len(crops)} 格）")

    os.makedirs(os.path.dirname(out), exist_ok=True)
    f_lab, f_head = font(22), font(24)
    base = Image.new("RGB", (W, H), "black")
    d = ImageDraw.Draw(base)
    for k, g in enumerate(grades):
        d.text((k * pw + 12, 10), f"調色：{g}", fill="white", font=f_head)
    for r, c in enumerate(clips):
        d.text((12, head + r * (ph + 34) + ph + 4), c["label"], fill="white", font=f_lab)

    nmax = max(len(s) for s in shots)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", "24", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", out],
                          stdin=subprocess.PIPE)
    stills = []
    for j in range(nmax):
        canvas = base.copy()
        for r, s in enumerate(shots):
            f = s[min(j, len(s) - 1)]
            for k, gr in enumerate(graders):
                canvas.paste(Image.fromarray(gr(f)), (k * pw, head + r * (ph + 34)))
        if j in (0, nmax // 2, nmax - 1):
            stills.append(canvas)
        ff.stdin.write(canvas.tobytes())
    ff.stdin.close()
    ff.wait()

    # 靜態對照：第一欄調色，三個時間點並排
    sw = pw // 2
    sh_ = ph // 2
    sheet = Image.new("RGB", (sw * 3, head + (sh_ + 30) * len(clips)), "white")
    d = ImageDraw.Draw(sheet)
    for t, name in enumerate(("開頭", "中段", "結尾")):
        d.text((t * sw + 8, 10), name, fill="black", font=f_head)
    for r, c in enumerate(clips):
        for t, s in enumerate((0, len(shots[r]) // 2, len(shots[r]) - 1)):
            sheet.paste(Image.fromarray(graders[-1](shots[r][s])).resize((sw, sh_)), (t * sw, head + r * (sh_ + 30)))
        d.text((8, head + r * (sh_ + 30) + sh_ + 2), c["label"], fill="black", font=f_lab)
    sheet.save(out.replace(".mp4", "_frames.jpg"), quality=88)
    print("對照影片 ->", out)


if __name__ == "__main__":
    main()
