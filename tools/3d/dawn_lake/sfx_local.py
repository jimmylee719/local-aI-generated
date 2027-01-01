"""沒有 MOSS 的 Mac：用程式合成空拍機懸停聲和清晨湖面聲（純 numpy，幾秒）。輸出位置和 gen-sfx.py 相同：<AI_OUTPUT>/sfx/dawn-lake/{drone,lake}.wav"""
import os, wave
import numpy as np
SR = 48000; D = (os.environ.get("AI_OUTPUT") or os.path.expanduser("~/Desktop/AI素材")) + "/sfx/dawn-lake/"; os.makedirs(D, exist_ok=True)
def band(n, lo, hi, r, tilt=0.):
    """頻帶雜訊：頻域做，頭尾自然相接。"""
    f = np.fft.rfftfreq(n, 1 / SR); X = r.normal(size=len(f)) + 1j * r.normal(size=len(f)); g = 1 / (1 + (lo / np.maximum(f, 1)) ** 6) / (1 + (f / hi) ** 6) * np.maximum(f, 20.) ** tilt
    x = np.fft.irfft(X * g, n); return x / np.sqrt(np.mean(x ** 2))
def slow(n, hz, r):
    """慢慢變的曲線（平均 0、標準差 1）。"""
    f = np.fft.rfftfreq(n, 1 / SR); X = (r.normal(size=len(f)) + 1j * r.normal(size=len(f))) * np.exp(-(f / hz) ** 2); X[0] = 0; x = np.fft.irfft(X, n); return x / x.std()
def save(name, x):
    p = D + name + ".wav"
    if os.path.exists(p): print("已存在，不覆蓋：" + p); return
    x = x / np.abs(x).max() * .5; w = wave.open(p, "wb"); w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype("<i2").tobytes()); w.close(); print(p)
def drone(sec=20):
    r = np.random.default_rng(3); n = sec * SR; o = np.zeros((n, 2))
    for i, base in enumerate((176., 181.5, 187., 192.)):                                  # 四顆馬達轉速略有不同，疊起來才有空拍機那種拍頻
        ph = 2 * np.pi * np.cumsum(base * (1 + .006 * slow(n, .8, r) + .002 * slow(n, 6, r))) / SR; s = sum(np.sin(ph * k + r.uniform(0, 6)) * a for k, a in ((1, 1.), (2, .75), (3, .42), (4, .30), (5, .16), (6, .12), (8, .07), (11, .04)))
        air = band(n, 700, 5200, r, -.5) * (1 + .45 * np.sin(ph)) * .55; p = (i - 1.5) * .18; o += (s * .55 + air)[:, None] * np.array([1 - p, 1 + p])
    return o * (1 + .07 * slow(n, .5, r))[:, None]
def lake(sec=28):
    r = np.random.default_rng(4); n = sec * SR; o = np.zeros((n, 2)); t = np.arange(n) / SR
    for c in (0, 1): o[:, c] += band(n, 250, 1500, r, -.8) * .10 + band(n, 1800, 7000, r, -.5) * .018
    def add(x, at, pan, g): k = int(at * SR); x = x[:n - k]; o[k:k + len(x)] += x[:, None] * np.array([1 - pan, 1 + pan]) * g
    for at in np.arange(.4, sec - 2, 1.55) + r.uniform(-.45, .45, len(np.arange(.4, sec - 2, 1.55))):   # 小浪輕拍：一團悶的水聲＋幾顆氣泡
        m = int(r.uniform(.7, 1.3) * SR); u = np.linspace(0, 1, m); add(band(m, 180, r.uniform(700, 1300), r, -.6) * np.sin(np.pi * u ** .55) ** 2, max(at, 0), r.uniform(-.5, .5), r.uniform(.10, .22))
        for _ in range(r.integers(2, 6)):
            q = int(r.uniform(.03, .08) * SR); v = np.arange(q) / SR; f0 = r.uniform(380, 1100); add(np.sin(2 * np.pi * (f0 * v + f0 * 2.2 * v * v)) * np.exp(-v * 55) * np.minimum(v * 900, 1), max(at, 0) + r.uniform(.1, .8), r.uniform(-.6, .6), r.uniform(.03, .10))
    for b in range(3):                                                                    # 遠處三隻鳥，各有自己的叫法
        f0, pan, far = r.uniform(2500, 4300), r.uniform(-.8, .8), r.uniform(.035, .07); mot = [(r.uniform(.05, .13), r.uniform(-.25, .3), r.uniform(.9, 1.15)) for _ in range(r.integers(2, 6))]; at = r.uniform(.5, 4)
        while at < sec - 2:
            x = at
            for d, sw, k in mot:
                v = np.linspace(0, 1, int(d * SR)); ph = 2 * np.pi * np.cumsum(f0 * k * (1 + sw * v + .02 * np.sin(2 * np.pi * 28 * v * d))) / SR; y = np.sin(ph) * np.sin(np.pi * v) ** 1.4
                for e, g in ((0, 1.), (.09, .30), (.21, .16), (.37, .08)): add(y, x + e, pan * (1 - e), far * g)   # 湖面回音
                x += d + .05
            at = x + r.uniform(2.2, 6)
    return o
if __name__ == "__main__": save("drone", drone()); save("lake", lake())
