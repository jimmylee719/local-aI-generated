"""python3 flicker.py 影片.mp4：找只有 1–4 格的閃爍（鏡頭角度換組、模型消失、壞格）。印出格號；沒有就印 OK、結束碼 0。約 20 秒。
作法：縮成 96×54，中間那段和「前後兩格內插」的差 ÷ 附近本來的動量；剪接和快速搖鏡最高約 1.15，真的閃爍 1.9–2.6（2026-12-29 巨人片實測 3 處全中、無誤報），門檻 1.5。"""
import subprocess, sys
import numpy as np
W, H = 96, 54
a = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", f"scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout, np.uint8).reshape(-1, H, W).astype("f4")
d, hit = lambda x, y: np.abs(x - y).mean(), []
for k in (1, 2, 3, 4):
    for n in range(2, len(a) - k - 1):
        A, B = a[n - 1], a[n + k]
        e = min(d(a[n + j], A + (B - A) * (j + 1) / (k + 1)) for j in range(k))
        q = e / (max(d(a[n - 1], a[n - 2]), d(a[n + k + 1], B)) + .5 * d(A, B) + .5)
        if e > 2 and q > 1.5:
            hit.append((n, n + k - 1, q))
for x, y, q in sorted(hit):
    print(f"閃爍 f{x}–{y}（{x / 60:.2f} 秒，比值 {q:.2f}）")
print(f"{len(a)} 格，" + (f"{len(hit)} 處閃爍" if hit else "OK 沒有閃爍"))
sys.exit(bool(hit))
