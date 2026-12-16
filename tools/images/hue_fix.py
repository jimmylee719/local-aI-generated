"""把指定色相範圍（預設紫 255–330°）的高飽和像素轉成目標色相（預設紅 355°）。Z-Image 畫紅寶石常變紫紅，用這個修。
用法：python -I hue_fix.py IN.png OUT.png [--from 255 330] [--to 355] [--sat 0.3]"""
import sys, argparse, numpy as np
from PIL import Image
ap = argparse.ArgumentParser(); ap.add_argument("i"); ap.add_argument("o")
ap.add_argument("--from", dest="fr", type=float, nargs=2, default=[255, 330]); ap.add_argument("--to", type=float, default=355)
ap.add_argument("--sat", type=float, default=0.3); a = ap.parse_args()
im = Image.open(a.i).convert("HSV"); h, s, v = [np.asarray(c).astype(np.float32) for c in im.split()]
hd, sd = h / 255 * 360, s / 255
sel = (hd >= a.fr[0]) & (hd <= a.fr[1]) & (sd >= a.sat)
w = np.clip((sd - a.sat) / 0.15, 0, 1) * sel
nh = (hd * (1 - w) + a.to * w) % 360
out = Image.merge("HSV", [Image.fromarray((nh / 360 * 255).astype(np.uint8)), Image.fromarray(s.astype(np.uint8)), Image.fromarray(v.astype(np.uint8))]).convert("RGB")
out.save(a.o); print(int(sel.sum()), "px changed ->", a.o)
