#!/usr/bin/env python3
"""修正 AI 圖上寫錯的中文字：把指定範圍內的深色字擦掉（用周圍顏色補平），再用蘋方繁體（PingFang TC Semibold）寫上正確文字。
用法：~/ai-studio/comfyui/.venv/bin/python -I text_overlay.py 原圖.png 輸出.png x0 y0 x1 y1 "正確文字"
x0..y1 是原本錯字的範圍（原圖像素），可先做一張加格線的截圖量出來。適用：淺色底上的深色字（木牌、標籤）。"""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import glob
FONT = next(iter(sorted(glob.glob("/System/Library/AssetsV2/com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc"))), "/System/Library/Fonts/PingFang.ttc")
TEXT = sys.argv[7]
import sys
src, out = sys.argv[1], sys.argv[2]
T = tuple(map(int, sys.argv[3:7]))
im = Image.open(src).convert("RGB")
a = np.asarray(im).astype(np.float32)
sub = a[T[1]:T[3], T[0]:T[2]]
dk = sub.mean(2) < 120
text_col = tuple(int(v) for v in np.median(sub[dk], 0))
m = np.zeros(a.shape[:2], np.uint8)
m[T[1]:T[3], T[0]:T[2]] = (sub.mean(2) < 150) * 255
mi = Image.fromarray(m).filter(ImageFilter.MaxFilter(9))
mf = np.asarray(mi).astype(np.float32) / 255
valid = 1 - mf
R = 10
num = np.asarray(Image.fromarray(np.clip(a * valid[..., None], 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(R))).astype(np.float32)
den = np.asarray(Image.fromarray((valid * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(R))).astype(np.float32)[..., None] / 255
fill = num / np.maximum(den, 1e-3)
ms = np.asarray(mi.filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32)[..., None] / 255
img = Image.fromarray(np.clip(a * (1 - ms) + fill * ms, 0, 255).astype(np.uint8))
d = ImageDraw.Draw(img)
idx = next(i for i in range(20) if ImageFont.truetype(FONT, 10, index=i).getname() == ("PingFang TC", "Semibold"))
tw, th = T[2] - T[0], T[3] - T[1]
size = int(th * 1.3)
while True:
    f = ImageFont.truetype(FONT, size, index=idx)
    bb = d.textbbox((0, 0), TEXT, font=f, stroke_width=1)
    if (bb[2] - bb[0] <= tw and bb[3] - bb[1] <= th * 1.05) or size < 12: break
    size -= 1
cx, cy = (T[0] + T[2]) / 2, (T[1] + T[3]) / 2
d.text((cx - (bb[0] + bb[2]) / 2, cy - (bb[1] + bb[3]) / 2), TEXT, font=f, fill=text_col, stroke_width=1, stroke_fill=text_col)
img.save(out)
print("ok", out, size, text_col)
