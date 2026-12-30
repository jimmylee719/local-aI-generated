"""AI 工作室生的地表照片 → 可無縫重複、去光影、定平均色的貼圖（RGB＝顏色、A＝高度）"""
import sys, os, numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter as gf
SRC, OUT = sys.argv[1], sys.argv[2]; N = 1024
lin = lambda c: np.where(c < .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
srgb = lambda c: np.where(c < .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055)
# 名稱: (平均線性色, 對比, 飽和, 去光影的模糊半徑比例)
T = dict(dirt=((.250, .135, .080), 1.15, .85, .06), grassground=((.105, .092, .030), 1.10, .9, .08), cliff=((.115, .112, .080), 1.15, .9, .10), forest=((.066, .078, .026), 1.10, 1.0, .12), slope=((.098, .094, .026), 1.10, .95, .10))
for k, (mean, con, sa, bl) in T.items():
    p = sorted(q for q in os.listdir(SRC) if q.startswith((k + "_", k + "b_")))[-1]; a = lin(np.asarray(Image.open(f"{SRC}/{p}").convert("RGB"), float) / 255)
    m = 64; a = a[m:-m, m:-m]; H = a.shape[0]; w = H // 5; n = H - w                                    # 裁邊、重疊羽化成無縫
    def tile(q):
        f = np.linspace(0, 1, w); f = f * f * (3 - 2 * f); f = f.reshape(-1, *[1] * (q.ndim - 1)); top = q[:n].copy(); s = np.sqrt(f ** 2 + (1 - f) ** 2); mu = q.mean(0, keepdims=True).mean(1, keepdims=True) if q.ndim == 3 else q.mean()
        top[:w] = ((q[:w] - mu) * f + (q[n:n + w] - mu) * (1 - f)) / s + mu; return top
    a = tile(tile(a).swapaxes(0, 1)).swapaxes(0, 1); a = np.maximum(a, .002)
    lo = np.stack([gf(a[..., i], bl * n, mode="wrap") for i in range(3)], -1); a = a / lo * a.mean((0, 1))
    if k == "forest":                                      # 抹掉小路：偏紅的地方換成附近草地
        q = np.clip((a[..., 0] / a[..., 1] - 1.16) * 7, 0, 1); q = np.clip(gf(q, 3, mode="wrap") * 2.2, 0, 1)[..., None]; g_ = np.stack([gf(a[..., i] * (1 - q[..., 0]), 26, mode="wrap") / (gf(1 - q[..., 0], 26, mode="wrap") + 1e-3) for i in range(3)], -1); a = a * (1 - q) + g_ * (.8 + .4 * np.random.default_rng(1).uniform(size=q.shape)) * q
    if k == "dirt": l = a @ np.array([.3, .6, .1]); a = a * np.minimum(1, np.quantile(l, .93) / l)[..., None]   # 白石子不要太跳
    l = a @ np.array([.3, .6, .1]); a = l[..., None] + (a - l[..., None]) * sa; a = a.mean((0, 1)) * (np.maximum(a, .001) / a.mean((0, 1))) ** con; a = a * np.array(mean) / a.mean((0, 1))
    l = np.log(a @ np.array([.3, .6, .1]) + 1e-4); h = .55 * (l - gf(l, 24, mode="wrap")) + .45 * (gf(l, 3, mode="wrap") - gf(l, 60, mode="wrap")); h = np.clip(.5 + h / (4.2 * h.std()), 0, 1)
    im = np.concatenate([np.clip(srgb(a), 0, 1), h[..., None]], -1); Image.fromarray((im * 255 + .5).astype(np.uint8)).resize((N, N), Image.LANCZOS).save(f"{OUT}/{k}.png"); print(k, a.mean((0, 1)).round(3), "接縫差", round(float(np.abs(a[0] - a[-1]).mean() / np.abs(a[1:] - a[:-1]).mean()), 2))
S = Image.new("RGB", (512 * 5, 1024))
for i, k in enumerate(T): q = Image.open(f"{OUT}/{k}.png"); r = q.convert("RGB").resize((256, 256)); [S.paste(r, (512 * i + 256 * u, 256 * v)) for u in (0, 1) for v in (0, 1)]; S.paste(q.split()[3].resize((512, 512)).convert("RGB"), (512 * i, 512))
S.save(f"{OUT}/sheet.jpg", quality=90)
