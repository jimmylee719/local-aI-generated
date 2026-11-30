#!/usr/bin/env python3
"""lo-fi 後製：把 ACE-Step 的乾淨輸出加上「老唱片／卡帶」質感，再做 YouTube 母帶。
1. 高頻滾降（悶悶的）、低頻清掉超低頻
2. 卡帶的音高晃動（wow & flutter）
3. 輕微飽和
4. 黑膠爆豆聲與底噪（程式合成，週期不重複）
5. 響度 -14 LUFS、真峰值 -1.5 dBTP，開頭淡入、結尾淡出
用法：~/ai-studio/sfx-env/bin/python -I lofi_fx.py 輸入.mp3 輸出前綴 [--strength 1.0]
輸出：<前綴>.wav（48kHz，剪輯用）與 <前綴>.mp3（320k）
"""
import json, subprocess, sys, tempfile, os
import numpy as np
import soundfile as sf

src, out = sys.argv[1], sys.argv[2]
k = float(sys.argv[sys.argv.index("--strength") + 1]) if "--strength" in sys.argv else 1.0
tmp = tempfile.mkdtemp()


def ff(*a):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True)


# 1–3：濾波、晃動、飽和
lp = int(9500 - 2500 * k)  # 強度 1 時約 7kHz
chain = (f"highpass=f=35,lowpass=f={lp}:p=1,lowpass=f={lp + 3000}:p=2,"
         f"vibrato=f=0.45:d={0.012 * k:.4f},vibrato=f=6.5:d={0.004 * k:.4f},"
         f"volume=-3dB,asoftclip=type=tanh")
ff("-i", src, "-af", chain, "-ar", "48000", "-ac", "2", f"{tmp}/a.wav")
x, sr = sf.read(f"{tmp}/a.wav", dtype="float32")
n = len(x)
rng = np.random.default_rng(abs(hash(os.path.basename(src))) % 2**32)

# 4：黑膠底噪與爆豆聲
hiss = rng.normal(0, 1, (n, 2)).astype(np.float32)
# 粗略帶通：差分後再平滑，偏向中高頻的沙沙聲
hiss = np.diff(hiss, axis=0, prepend=hiss[:1])
ker = np.ones(6, np.float32) / 6
hiss = np.stack([np.convolve(hiss[:, c], ker, "same") for c in range(2)], 1)
hiss *= 10 ** (-46 / 20) / (hiss.std() + 1e-9) * k
crackle = np.zeros((n, 2), np.float32)
for rate, lo, hi, dec in ((9, -52, -40, 0.0004), (0.6, -38, -30, 0.0012)):
    cnt = rng.poisson(rate * n / sr)
    pos = rng.integers(0, n - 200, cnt)
    for p in pos:
        L = int(sr * dec * rng.uniform(0.5, 1.5)) + 8
        env = np.exp(-np.arange(L) / (L / 5)).astype(np.float32)
        burst = rng.normal(0, 1, L).astype(np.float32) * env * 10 ** (rng.uniform(lo, hi) / 20)
        pan = rng.uniform(0.3, 1.0)
        crackle[p:p + L, 0] += burst * pan
        crackle[p:p + L, 1] += burst * (1.3 - pan)
y = x + hiss + crackle * k
sf.write(f"{tmp}/b.wav", y, sr, subtype="FLOAT")

# 5：兩段式響度標準化 + 淡入淡出
dur = n / sr
m = subprocess.run(["ffmpeg", "-hide_banner", "-i", f"{tmp}/b.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True).stderr
j = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
      f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,"
      f"afade=t=in:d=1.5,afade=t=out:st={max(0, dur - 4):.2f}:d=4")
ff("-i", f"{tmp}/b.wav", "-af", af, "-ar", "48000", "-c:a", "pcm_s24le", out + ".wav")
ff("-i", out + ".wav", "-c:a", "libmp3lame", "-b:a", "320k", out + ".mp3")
print("ok", out)
