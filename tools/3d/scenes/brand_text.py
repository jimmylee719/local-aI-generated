"""把字疊到橫幅底圖，並做縮圖檢查表。用法 python brand_text.py 資料夾"""
import sys, os
from PIL import Image, ImageDraw, ImageFont
D = sys.argv[1]
T = {"impact": ("WRECKTONIC", "What breaks first? New simulation every day.", "#111114", "#111114", "#FFC400"),
     "how": ("SLICEPEDIA", "Everything, cut open in 3D. New every day.", "#FFFFFF", "#FFE46B", "#0A5CFF"),
     "versus": ("COLOSSAL VERSUS", "Epic 3D comparisons. Every Tuesday & Saturday.", "#FFFFFF", "#FFE46B", "#E3142B")}
def font(s, i): return ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", s, index=i)
def fit(t, w, s, i):
    while font(s, i).getlength(t) > w: s -= 2
    return font(s, i)
for k, (a, b, c1, c2, _) in T.items():
    im = Image.open(f"{D}/{k}_base.png").convert("RGB"); d = ImageDraw.Draw(im)
    d.text((1280, 690), a, font=fit(a, 1330, 210, 8), fill=c1, anchor="mm"); d.text((1280, 822), b, font=fit(b, 1200, 58, 0), fill=c2, anchor="mm")
    im.save(f"{D}/{k}_banner.png")
S = Image.new("RGB", (1560, 1130), "white"); d = ImageDraw.Draw(S)
for i, k in enumerate(T):
    a = Image.open(f"{D}/{k}_avatar.png").convert("RGB")
    for (z, x, y) in ((300, 0, 0), (88, 310, 0), (36, 410, 0), (24, 460, 0)):
        m = Image.new("L", (z * 4, z * 4)); ImageDraw.Draw(m).ellipse((0, 0, z * 4, z * 4), fill=255); S.paste(a.resize((z, z), Image.LANCZOS), (i * 520 + x, y), m.resize((z, z)))
    S.paste(Image.open(f"{D}/{k}_banner.png").crop((0, 508, 2560, 931)).resize((1560, 258), Image.LANCZOS), (0, 320 + i * 270))
S.save(f"{D}/總表.png")
