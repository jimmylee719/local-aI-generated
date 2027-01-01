"""混音：旁白＋配樂（旁白時壓低）＋空拍機聲（跟距離走）＋湖面環境音＋轉場。mix.py 配樂.mp3 → out/mix.wav"""
import json, os, subprocess, sys, math
import numpy as np
SR = 48000; S = json.load(open("sched.json")); N = int((S["n"] / 30) * SR); D = (os.environ.get("AI_OUTPUT") or os.path.expanduser("~/Desktop/AI素材")) + "/"
def rd(p, ch=2): return np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", p, "-ac", str(ch), "-ar", str(SR), "-f", "f32le", "-"]), np.float32).reshape(-1, ch).astype(np.float64).copy()
def loop(a, n, x=1.5):
    k = int(x * SR); o = a.copy(); f = np.linspace(0, 1, k)[:, None]
    while len(o) < n: o = np.r_[o[:-k], o[-k:] * np.sqrt(1 - f) + a[:k] * np.sqrt(f), a[k:]]
    return o[:n]
db = lambda x: 10 ** (x / 20); rms = lambda a: math.sqrt(np.mean(a ** 2) + 1e-12)
t = np.arange(N) / SR; out = np.zeros((N, 2)); vo = np.zeros(N)
for i, s in enumerate(S["vo"]):
    a = rd(D + "voice/dawn-lake/s%d.wav" % i, 1)[:, 0]; k = int(s * SR); a = a[:N - k]; vo[k:k + len(a)] += a * db(-20) / rms(a[np.abs(a) > .01])
env = np.convolve((np.abs(vo) > .01).astype(float)[::480], np.ones(35) / 35, "same"); env = np.interp(t, np.arange(len(env)) * .01, np.clip(env * 1.6, 0, 1))
m = rd(sys.argv[1]); m = np.r_[np.zeros((int(1.8 * SR), 2)), m]; m = np.r_[m, np.zeros((max(0, N - len(m)), 2))][:N]
e_ = np.sqrt(np.convolve((m ** 2).mean(1)[::480], np.ones(200) / 200, "same") + 1e-7); m *= np.interp(t, np.arange(len(e_)) * .01, np.clip((e_ / rms(m)) ** -.45, .6, 2.6))[:, None]; ct = S["cuts"][0]["a"] / 30
g = db(-27) * (1 - .38 * env) * np.interp(t, [0, 4.8, 5.2, 33, 39, ct, ct + .3, N / SR - 1.6, N / SR], [1.2, 1.2, .55, .8, 1.15, 1.2, 1.75, 1.75, 0]); out += m / rms(m) * g[:, None]
lk = loop(rd(D + "sfx/dawn-lake/lake.wav"), N); se = [q["a"] / 30 for q in S["seg"]]
out += lk / rms(lk) * (db(-36) * np.interp(t, [0, se[1], se[1] + .3, se[4] - .2, se[4] + .5, N / SR - 1, N / SR], [1, 1, .05, .05, 1.35, 1.35, 0]))[:, None]     # 色塊階段幾乎沒聲音，水波那層才回來
dr = loop(rd(D + "sfx/dawn-lake/drone.wav"), N); c = [q["a"] / 30 for q in S["cuts"]]
gd = np.interp(t, [0, se[1], se[1] + .3, se[2], se[2] + .5, se[4], se[4] + 1, se[5] + 2, c[0] - .1, c[0], c[0] + 2.2, c[1] - .05, c[1], c[2] - .05, c[2], N / SR - 1.2, N / SR], [1, 1, .1, .1, .6, .7, 1.5, .9, .8, .5, 2.6, 3., .22, .22, 2.0, 1.6, 0])
pan = np.interp(t, [0, c[0], c[1] - .1, c[1], N / SR], [.1, .1, .35, 0, 0]); out += dr / rms(dr) * (db(-37) * gd)[:, None] * np.stack([1 - pan, 1 + pan], -1)
def put(p, at, lv, pk=None):
    a = rd(p); q = np.argmax(np.abs(a).max(1)) if pk is None else int(pk * SR); k = int(at * SR) - q; a = a / np.abs(a).max() * db(lv); s0 = max(0, -k); k = max(k, 0); a = a[s0:][:N - k]; out[k:k + len(a)] += a
for i, s in enumerate(se[1:]): put("snd/whoosh_%d.wav" % (2 + i % 2), s + .22, -21)
put("snd/boom.wav", c[0] + .03, -13); put("snd/riser.wav", c[0], -23)
out += vo[:, None]; out[:int(.01 * SR)] *= np.linspace(0, 1, int(.01 * SR))[:, None]
out.astype(np.float32).tofile("out/mix.f32"); subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "out/mix.f32", "-af", "loudnorm=I=-14:TP=-1.2:LRA=11", "-ar", str(SR), "out/mix.wav"], check=True); os.remove("out/mix.f32")
