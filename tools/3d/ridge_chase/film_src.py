"""寫實版：把六段的代表格輸出成 PNG，給圖生圖當底圖。用 Blender 內建 Python 跑。"""
import sys, os; H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import numpy as np, post as P, OpenImageIO as oi
from segs import REF
for g, f in REF.items():
    a = np.clip(P.raw(P.load(f"{H}/out/exr/base_{f:04d}.exr")[0]), 0, 1) ** (1 / (1.30 if g in "DG" else 1.08)); a = (a * 255 + .5).astype(np.uint8)
    b = oi.ImageBuf(oi.ImageSpec(a.shape[1], a.shape[0], 3, oi.UINT8)); b.set_pixels(oi.ROI(), a.copy()); b.write(f"{H}/film/in_{g}.png")
