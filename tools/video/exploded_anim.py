"""爆炸圖動畫（2026-12-17，重現 YouTube「AI 爆炸圖」效果）：組合好的機器 → 零件沿垂直軸分層浮起 → 爆炸圖。
不靠影片模型：FastWan 這類 i2v 會讓零件融化、變色、亂轉。這支程式只需要「一張爆炸圖」（白棚、零件垂直分層、中間有空白間隙）：
  1. 把底座線（--base-y）以上的零件依空白列切成一層一層（--cut 手動補切，--keep 框住屬於底座的東西）；
  2. 零件挖掉的地方用同一列左右背景內插補回，得到「空底座」；
  3. 起始格 = 各層往下收合、疊在底座上（下層先畫，最上層蓋在最上面），看起來就是組好的機器；
  4. 上層先動、三次方減速＋一點回彈，做出機械感；可 --pingpong 再組回去，--push 慢推鏡頭。
用法：python -I exploded_anim.py END.png OUT.mp4 --base-y 432 [--land-y 540] [--cut 178] [--keep x0,y0,x1,y1]
      [--seconds 4] [--fps 24] [--hold 0.8] [--pingpong] [--push 1.04] [--start 另一張組合圖]
  --base-y：底座（不會動的部分）頂端的 y；--land-y：收合時整疊零件的底部落點（轉盤中心一帶）。
  先用網格標 y 座標看圖再填（見 skill references/video.md「爆炸圖動畫」）。
"""
import argparse, os, subprocess, tempfile
import numpy as np
from PIL import Image, ImageFilter

ap = argparse.ArgumentParser()
ap.add_argument("end"); ap.add_argument("out")
ap.add_argument("--start", help="組合好的起始格（可省略：省略時零件收合疊在底座上就是起始格）")
ap.add_argument("--keep", action="append", default=[], help="x0,y0,x1,y1：這個框裡的東西屬於底座，不會被切成零件（例如底座上的唱臂）")
ap.add_argument("--base-y", type=int, required=True)
ap.add_argument("--seconds", type=float, default=4.0)
ap.add_argument("--fps", type=int, default=24)
ap.add_argument("--hold", type=float, default=0.8, help="頭尾各停幾秒")
ap.add_argument("--pingpong", action="store_true", help="分開後再倒回去組合")
ap.add_argument("--push", type=float, default=1.04, help="整段鏡頭慢推的放大倍率")
ap.add_argument("--thr", type=float, default=60)
ap.add_argument("--land-y", type=int, help="收合時整疊零件的底部落在哪個 y（通常是轉盤／機身中心，預設 base-y+40）")
ap.add_argument("--cut", type=int, action="append", default=[], help="強制在這個 y 切成兩層")
ap.add_argument("--stack", type=float, default=0.10, help="收合時每層露出多少比例的厚度")
a = ap.parse_args()

E = np.asarray(Image.open(a.end).convert("RGB")).astype(np.float32)
H, W, _ = E.shape
by = a.base_y

# 背景估計：每一列用左右兩側邊緣的顏色內插（白色無縫背景是平滑漸層）
left = E[:, 10:60].mean(1); right = E[:, -60:-10].mean(1)
xs = np.linspace(0, 1, W)[None, :, None]
BG = left[:, None, :] * (1 - xs) + right[:, None, :] * xs

diff = np.abs(E - BG).sum(2)
obj = diff > a.thr
obj[by:] = False
for box in a.keep:
    x0, y0, x1, y1 = map(int, box.split(","))
    obj[y0:y1, x0:x1] = False
# 去雜點、外擴一點，羽化成 alpha
m = Image.fromarray((obj * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(3))
alpha = np.asarray(m.filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32) / 255
# 分層：每一列有多少物件像素，空白列切開
rows = (np.asarray(m) > 0).sum(1)
bands, on = [], False
for y in range(by):
    if rows[y] > 2 and not on: s, on = y, True
    if rows[y] <= 2 and on:
        if y - s > 6: bands.append([s, y])
        on = False
if on: bands.append([s, by])
# 太近的層（間隙 < 4px）合併
merged = []
for b in bands:
    if merged and b[0] - merged[-1][1] < 4: merged[-1][1] = b[1]
    else: merged.append(b)
bands = merged
# 手動切線：兩層被唱臂之類的東西連在一起時，用 --cut 指定 y 切開
for c in sorted(a.cut):
    for b in list(bands):
        if b[0] < c < b[1]:
            i = bands.index(b); bands[i:i + 1] = [[b[0], c], [c, b[1]]]
print("layers:", bands)

# 底座畫面：爆炸圖把浮起來的零件換成背景
# 背景補洞：每一列被零件遮住的區段，用左右兩端的背景顏色線性內插（白棚中間比邊緣亮，不能只用邊緣色）
hole = np.asarray(m.filter(ImageFilter.MaxFilter(15))) > 0
FILL = E.copy()
for y in np.where(hole.any(1))[0]:
    r = hole[y]; x = 0
    while x < W:
        if r[x]:
            x0 = x
            while x < W and r[x]: x += 1
            l = E[y, max(x0 - 2, 0)]; rr = E[y, min(x + 1, W - 1)]
            t = np.linspace(0, 1, x - x0)[:, None]
            FILL[y, x0:x] = l * (1 - t) + rr * t
        x += 1
FILL = np.asarray(Image.fromarray(FILL.astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))).astype(np.float32) * hole[..., None] + E * (~hole[..., None])
holeA = np.asarray(Image.fromarray((hole * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))).astype(np.float32)[..., None] / 255
base = E * (1 - holeA) + FILL * holeA  # 用外擴過的遮罩補背景，不留零件的淡淡輪廓
S = np.asarray(Image.open(a.start).convert("RGB")).astype(np.float32) if a.start else base

# 每一層收合時的位移：最下層落在 land-y，上面的依序疊上去（每層露出 --stack 比例的厚度）
n = len(bands)
offsets = []
cursor = a.land_y if a.land_y else by + 40  # 收合時零件底部落在機身裡
for b0, b1 in reversed(bands):
    h = b1 - b0
    target_bottom = cursor
    offsets.append(target_bottom - b1)
    cursor = target_bottom - int(h * a.stack)
offsets = offsets[::-1]

def ease(t):  # 機械感：先加速、後減速，最後有一點點回彈
    t = min(max(t, 0), 1)
    e = 1 - (1 - t) ** 3
    return e + 0.035 * np.sin(np.pi * t) * (t > 0.6) * (1 - t) * 4

def frame(p):
    """p: 0=組合 1=爆炸"""
    # 背景：起始格 → 底座（前 35% 交叉淡化）
    f = np.clip(p / 0.35, 0, 1)
    img = S * (1 - f) + base * f
    for k in reversed(range(n)):  # 下層先畫，上層（唱片）蓋在最上面
        b0, b1 = bands[k]
        # 上層先動（stagger）
        st = (k / max(n, 1)) * 0.35
        t = (p - st) / (1 - 0.35)
        dy = offsets[k] * (1 - ease(t))
        dyi = int(round(dy))
        lay = E[b0:b1]; al = alpha[b0:b1] * (min(1.0, p / 0.12) if a.start else 1.0)
        y0, y1 = b0 + dyi, b1 + dyi
        c0, c1 = max(y0, 0), min(y1, H)
        if c1 <= c0: continue
        sl = slice(c0 - y0, c1 - y0)
        A = al[sl][..., None]
        img[c0:c1] = img[c0:c1] * (1 - A) + lay[sl] * A
    return img

N = int(a.seconds * a.fps); hold = int(a.hold * a.fps)
seq = [0.0] * hold + [i / (N - 1) for i in range(N)] + [1.0] * hold
if a.pingpong:
    seq = seq + seq[::-1]
tmp = tempfile.mkdtemp()
T = len(seq)
for i, p in enumerate(seq):
    img = frame(p)
    z = 1 + (a.push - 1) * i / max(T - 1, 1)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    if z > 1.0001:
        w2, h2 = int(W / z), int(H / z)
        x0, y0 = (W - w2) // 2, int((H - h2) * 0.4)
        im = im.crop((x0, y0, x0 + w2, y0 + h2)).resize((W, H), Image.LANCZOS)
    im.save(f"{tmp}/{i:05d}.png")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps), "-i", f"{tmp}/%05d.png",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", a.out], check=True)
print("frames", T, "->", a.out)
