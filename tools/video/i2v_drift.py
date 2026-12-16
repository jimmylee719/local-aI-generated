"""量 AI 影片從起始圖「飄走」多少：第 0 格 vs 第 8 格（開頭重畫）、第 8 格 vs 最後一格（之後的漂移）。
數字是 64×36 縮圖的平均像素差（0–255）與飽和度變化。

用法：
  python -I i2v_drift.py 影片1.mp4 [影片2.mp4 ...]
  python -I i2v_drift.py 影片.mp4 --vs 起始圖.png     # 再加一項：最後一格和起始圖的相似度（100 − 差 ÷ 2.55）；
                                                     列出的每支影片都和這同一張圖比，一次只放同一張圖做的影片

參考值（2026-12-17，FastWan 960×544）：寫實場景 0→8 差 18–30；水彩、黏土、大片淺景深 37–46（模型重畫了畫風）。
color_lock 之後 0→8 差應降到 2–14；程式動畫（scene_loop、exploded_anim）約 1–2。"""
import sys, subprocess, numpy as np
from PIL import Image


def frames(p):
    o = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", p, "-vf", "scale=64:36", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(o, np.uint8).reshape(-1, 36, 64, 3).astype(float)


def sat(f):
    return (f.max(2) - f.min(2)).mean()


args = sys.argv[1:]
ref = None
if "--vs" in args:
    i = args.index("--vs")
    ref = np.asarray(Image.open(args[i + 1]).convert("RGB").resize((64, 36), Image.BILINEAR)).astype(float)
    del args[i:i + 2]
if not args:
    sys.exit(__doc__)
for p in args:
    F = frames(p)
    name = p.split("/")[-1]
    if len(F) < 9:
        print(f"{name:32s} 讀不到足夠的格數（{len(F)}），檔案還沒寫完或壞掉")
        continue
    d08 = np.abs(F[0] - F[8]).mean()
    d8e = np.abs(F[8] - F[-1]).mean()
    line = f"{name:32s} 0→8 差 {d08:5.1f}  8→尾 差 {d8e:5.1f}  飽和 {sat(F[0]):5.1f}→{sat(F[8]):5.1f}→{sat(F[-1]):5.1f}"
    if ref is not None:
        line += f"  最後一格對起始圖 相似度 {100 - np.abs(F[-1] - ref).mean() / 2.55:5.1f}%"
    print(line)
