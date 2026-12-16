"""畫「AI 工作室」的 App 圖示（1024×1024 PNG）：跟 Shorts Pilot 同風格的圓角漸層方塊，
白色圖案是一個畫框（圖片／影片）裡的大小兩顆星芒（AI 生成）。用法：python draw_app_icon.py 輸出.png"""
import sys
from PIL import Image, ImageDraw

S = 4  # 先畫 4 倍大再縮小，邊緣才平滑
N = 1024 * S
def sc(v): return int(v * S)

# 漸層：左上青綠 → 右下藍紫
c1, c2 = (20, 184, 166), (79, 70, 229)
import numpy as np
t = (np.add.outer(np.arange(N), np.arange(N)) / (2 * N - 2) * 255).astype("uint8")  # 左上 0 → 右下 255
px = Image.fromarray(t, "L")
grad = Image.composite(Image.new("RGB", (N, N), c2), Image.new("RGB", (N, N), c1), px)

mask = Image.new("L", (N, N), 0)
ImageDraw.Draw(mask).rounded_rectangle([sc(100), sc(100), sc(924), sc(924)], radius=sc(190), fill=255)
icon = Image.new("RGBA", (N, N), (0, 0, 0, 0))
icon.paste(grad, (0, 0), mask)

d = ImageDraw.Draw(icon)
W = (255, 255, 255, 255)
# 畫框
d.rounded_rectangle([sc(270), sc(300), sc(754), sc(724)], radius=sc(48), outline=W, width=sc(34))

def sparkle(cx, cy, r, w):
    pts = []
    import math
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2
        rr = r if i % 2 == 0 else w
        pts.append((sc(cx + rr * math.cos(a)), sc(cy + rr * math.sin(a))))
    d.polygon(pts, fill=W)

sparkle(495, 525, 150, 34)   # 大星芒
sparkle(640, 395, 62, 15)    # 小星芒
icon.resize((1024, 1024), Image.LANCZOS).save(sys.argv[1])
print("saved", sys.argv[1])
