#!/usr/bin/env python3
"""把任意圖片整理成管線吃得下的尺寸（不改原檔，另存新檔）。控制台的「修圖」「無縫循環」會自動呼叫。

用法：~/ai-studio/comfyui/.venv/bin/python -I prep.py 輸入圖 輸出.png --fit 1920 [--mult 16]   # 長邊縮到上限以內，寬高取 16 的倍數
      ~/ai-studio/comfyui/.venv/bin/python -I prep.py 輸入圖 輸出.png --cover 1920x1080          # 置中裁切填滿
      加 --mask：當成遮罩處理（縮放後重新變成純黑白）
會照手機照片的方向資訊轉正。印出最後的「寬x高」。
"""
import argparse
from PIL import Image, ImageOps

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("dst")
ap.add_argument("--fit", type=int); ap.add_argument("--mult", type=int, default=16)
ap.add_argument("--cover"); ap.add_argument("--mask", action="store_true")
a = ap.parse_args()
im = ImageOps.exif_transpose(Image.open(a.src))
if im.mode in ("RGBA", "LA", "P"):   # 透明的地方墊白底（遮罩墊黑底）
    im = im.convert("RGBA")
    bg = Image.new("RGBA", im.size, (0, 0, 0, 255) if a.mask else (255, 255, 255, 255))
    im = Image.alpha_composite(bg, im)
im = im.convert("L" if a.mask else "RGB")
if a.cover:
    w, h = (int(x) for x in a.cover.split("x"))
    im = ImageOps.fit(im, (w, h), Image.LANCZOS)
elif a.fit:
    k = min(1.0, a.fit / max(im.size))
    w, h = (max(a.mult, int(x * k) // a.mult * a.mult) for x in im.size)
    im = im.resize((w, h), Image.LANCZOS)
if a.mask:
    im = im.point(lambda v: 255 if v > 100 else 0)
im.save(a.dst)
print(f"{im.size[0]}x{im.size[1]}")
