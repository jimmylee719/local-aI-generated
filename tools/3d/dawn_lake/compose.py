"""合成：擦除轉場＋字 → 影片。compose.py 輸出.mp4 [起 迄] [cap=0]"""
import sys, os, json, subprocess, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
H_ = os.path.dirname(os.path.abspath(__file__)); os.chdir(H_); S = json.load(open("sched.json")); C = json.load(open("caps.json")); W, H = 1080, 1920; fps = S["fps"]; D = "out/png"
A = sys.argv[1:]; a0, a1 = (int(A[1]), int(A[2])) if len(A) > 2 else (0, S["n"]); NOTXT = "notext" in A
def F(sz, i): return ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", sz, index=i)          # 0 粗、2 中粗、5 中、7 一般
NAME = {0: ("Flat color", "no light, no texture"), 1: ("Materials", "bark, leaves, metal"), 2: ("Fresnel reflection", "far water turns to mirror"), 3: ("Wave physics", "every ripple is solved"), 4: ("Mist", "depth you can feel"), 5: ("Low backlight", "sun behind the leaves"), 6: ("A real lens", "focus, blur, glare")}
def ease(x): x = min(max(x, 0), 1); return 1 - (1 - x) ** 3
def text(img, items, al=1., dy=0):
    """items: (x, y, 字, 字型, 顏色, 錨點)；先畫柔和陰影再畫字"""
    if al <= .01: return img
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for x, y, t, f, c, an in items: d.multiline_text((x, y + dy), t, font=f, fill=(*c, 255), anchor=an, align="center", spacing=10) if "\n" in t else d.text((x, y + dy), t, font=f, fill=(*c, 255), anchor=an)
    bb = lay.getbbox(); x0, y0, x1, y1 = max(bb[0] - 70, 0), max(bb[1] - 70, 0), min(bb[2] + 70, W), min(bb[3] + 70, H); l = lay.crop((x0, y0, x1, y1)); m = l.split()[3]
    sh = np.asarray(m.filter(ImageFilter.GaussianBlur(22)), np.float32) / 255 * 1.15 + np.asarray(m.filter(ImageFilter.GaussianBlur(5)), np.float32) / 255 * .55; b = np.asarray(img.crop((x0, y0, x1, y1)), np.float32)
    b = b * (1 - np.clip(sh, 0, .72) * al)[..., None]; k = (np.asarray(m, np.float32) / 255 * al)[..., None]; b = b * (1 - k) + np.asarray(l.convert("RGB"), np.float32) * k; img.paste(Image.fromarray(b.clip(0, 255).astype(np.uint8)), (x0, y0)); return img
def load(f, L): return Image.open("%s/f%04d_L%d.png" % (D, f, L)).convert("RGB")
WH, OR = (255, 252, 245), (255, 196, 120)
def frame(f):
    g = [i for i, q in enumerate(S["seg"]) if f >= q["a"]][-1]; q = S["seg"][g]; t = f / fps; end = f >= S["cuts"][0]["a"]; L = 6 if end else q["L"]; im = load(f, L); k = f - q["a"]
    if g and not end and k < S["wipe"]:
        u = (k + 1) / (S["wipe"] + 1); u = u * u * (3 - 2 * u); x = int(u * W); o = load(f, S["seg"][g - 1]["L"]); o.paste(im.crop((0, 0, x, H)), (0, 0)); im = o; ar = np.asarray(im, np.float32).copy(); xs = np.arange(W) - x; ln = np.exp(-(xs / 2.2) ** 2) + .28 * np.exp(-(xs / 26.) ** 2)
        im = Image.fromarray((ar + (255 - ar) * np.clip(ln, 0, 1)[None, :, None]).astype(np.uint8))
    if NOTXT: return im
    if g == 0: e = 1. * (1 - ease((f - (q["b"] - 6)) / 6)); im = text(im, [(W // 2, 300, "This lake", F(104, 0), WH, "mm"), (W // 2, 412, "is all code", F(104, 0), WH, "mm")], e)
    elif not end:
        e = ease((k - 3) / 10) * (1 - ease((f - (q["b"] - 4)) / 4)) if f < S["cuts"][0]["a"] else 0; n, s = NAME[q["L"]]; d_ = int((1 - ease((k - 3) / 10)) * 26)
        im = text(im, [(84, 262, n, F(76, 0), WH, "ls"), (86, 318, s, F(38, 5), WH, "ls")], e, d_)
        dr = Image.new("RGBA", (W, H), (0, 0, 0, 0)); 
        ar = np.asarray(im, np.float32).copy()                                   # 六格進度：目前這層會長滿
        for j in range(6):
            x0, x1 = 86 + j * 62, 86 + j * 62 + 52; v = 1. if j < q["L"] - 1 else (ease((k - 4) / 14) if j == q["L"] - 1 else 0.); y = 352
            ar[y:y + 7, x0:x1] = ar[y:y + 7, x0:x1] * .55 + 255 * .28; xe = x0 + int((x1 - x0) * v)
            if xe > x0: ar[y:y + 7, x0:xe] = OR
        im = Image.fromarray(ar.clip(0, 255).astype(np.uint8))
    for a, b, s in C:
        if a - .04 <= t < b - .04: im = text(im, [(W // 2, 1370, s.replace("|", "\n"), F(56, 2), WH, "mm")], ease((t - a + .08) / .10))
    return im
if __name__ == "__main__":
    if A[0].endswith(".jpg"):
        fs = [int(x) for x in A[1].split(",")]; o = Image.new("RGB", (360 * len(fs), 640))
        for i, f in enumerate(fs): o.paste(frame(f).resize((360, 640), Image.LANCZOS), (360 * i, 0))
        o.save(A[0], quality=92); sys.exit()
    from multiprocessing import Pool
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "15", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", A[0]], stdin=subprocess.PIPE)
    with Pool(5) as P:
        for b in P.imap(lambda_ := frame, range(a0, a1), 4): p.stdin.write(b.tobytes())
    p.stdin.close(); p.wait()
