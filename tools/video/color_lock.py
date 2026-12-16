#!/usr/bin/env python3
"""修正圖生影片「後半段變暗、變飽和」：每一格的亮度與色彩飽和度拉回第一格（起始圖）的統計值。

用法：color_lock.py 輸入.mp4 輸出.mp4 [--strength 1.0] [--ref 起始圖.png] [--skip 6]
- 先丟掉開頭 6 格（約 0.25 秒）：2026-12-16 逐格量測，FastWan 每支片前 5–6 格對比 +30～50%、飽和 +10～25%，之後才穩定。
- 在 YCbCr 空間比：Y 的平均／標準差對齊參考，Cb/Cr 相對中性灰的偏移量依標準差比例縮放（＝飽和度回到原本）。
- 參考預設是第一格；給 --ref 就用原始起始圖（更準）。
- 修正量做時間平滑（避免閃爍），strength 0–1 可以只修一部分。
只用 numpy＋ffmpeg，不需要模型。2026-12-16 加入（FastWan 寫實片實測：亮度 -2～-19%、飽和 -1～+19%）。
"""
import argparse, json, subprocess, sys
import numpy as np

def probe(p):
    o = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate", "-of", "json", p], capture_output=True, text=True).stdout)
    s = o["streams"][0]
    return s["width"], s["height"], s["r_frame_rate"]

def to_ycc(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    return y, (b - y) * 0.564, (r - y) * 0.713

def from_ycc(y, cb, cr):
    r = y + 1.403 * cr
    b = y + 1.773 * cb
    g = (y - 0.299 * r - 0.114 * b) / 0.587
    return np.clip(np.stack([r, g, b], -1), 0, 1)

def stats(rgb):
    y, cb, cr = to_ycc(rgb)
    return np.array([y.mean(), y.std() + 1e-6, cb.mean(), cr.mean(), np.sqrt(cb ** 2 + cr ** 2).mean() + 1e-6])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst")
    ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--ref", help="起始圖（png/jpg），預設用第一格")
    ap.add_argument("--smooth", type=int, default=9, help="時間平滑的格數")
    ap.add_argument("--skip", type=int, default=6, help="丟掉開頭幾格：FastWan 前 5–6 格（約 0.25 秒）會從起始圖「跳」成模型自己的對比與飽和度，看起來像閃一下")
    a = ap.parse_args()
    w, h, fps = probe(a.src)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    if a.skip > 0 and len(fr) > a.skip + 24:
        fr = fr[a.skip:]
    if a.ref:
        rr = subprocess.run(["ffmpeg", "-v", "error", "-i", a.ref, "-vf", f"scale={w}:{h}", "-f", "rawvideo",
                             "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        ref = stats(np.frombuffer(rr, np.uint8).reshape(h, w, 3).astype(np.float32) / 255)
    else:
        ref = stats(fr[0].astype(np.float32) / 255)
    st = np.array([stats(f[::4, ::4].astype(np.float32) / 255) for f in fr])
    # 時間平滑（只平滑統計值，畫面本身不動）
    k = max(1, a.smooth)
    pad = np.pad(st, ((k // 2, k // 2), (0, 0)), mode="edge")
    st = np.array([pad[i:i + k].mean(0) for i in range(len(st))])
    out = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                            "-r", fps, "-i", "-",
                            "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", a.dst],
                           stdin=subprocess.PIPE)
    s = a.strength
    for f, cs in zip(fr, st):
        y, cb, cr = to_ycc(f.astype(np.float32) / 255)
        ys = 1 + s * (ref[1] / cs[1] - 1)
        y = (y - cs[0]) * ys + cs[0] + s * (ref[0] - cs[0])
        cs_scale = 1 + s * (ref[4] / cs[4] - 1)
        cb = (cb - cs[2]) * cs_scale + cs[2] + s * (ref[2] - cs[2])
        cr = (cr - cs[3]) * cs_scale + cs[3] + s * (ref[3] - cs[3])
        out.stdin.write((from_ycc(y, cb, cr) * 255 + 0.5).astype(np.uint8).tobytes())
    out.stdin.close(); out.wait()
    print(f"{a.dst}：{len(fr)} 格，修正強度 {s}")

if __name__ == "__main__":
    sys.exit(main())
