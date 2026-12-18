"""從任何手持影片量出鏡頭的轉動（yaw／pitch／roll），存成 handheld 軌跡 JSON，再套到 Blender 相機。
用途：拿手機隨便拍一段「像攝影師那樣走、看、轉頭」的影片（拍什麼都行），就能把真人的手持節奏搬進 3D 場景。

只用 numpy＋PIL＋ffmpeg（不用 OpenCV）：每格縮成灰階小圖，用相位相關（phase correlation）量相鄰兩格的整體位移，
左右兩半各量一次，平均位移→yaw／pitch，兩半上下位移差→roll。假設鏡頭主要是轉動（手持近似成立）。
限制：鏡頭往前走時，近景視差會被當成轉動的一部分；畫面大多是天空或白牆時量不準（會印出可信度）。

    python3 -I video2track.py 手持.mp4 out.json --hfov 65 [--fps 30] [--start 0 --seconds 8]
hfov：拍攝時的水平視角（度）。iPhone 主鏡頭橫拍約 65–70，直拍約 40–45；0.5× 超廣角約 100。
"""
import argparse, json, math, subprocess, sys
import numpy as np


def frames(path, fps, w, start, seconds):
    cmd = ["ffmpeg", "-v", "error", "-ss", str(start)] + (["-t", str(seconds)] if seconds else []) + [
        "-i", path, "-vf", f"fps={fps},scale={w}:-2,format=gray", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height:stream_side_data=rotation", "-of", "json", path],
                           capture_output=True, text=True)
    st = json.loads(probe.stdout)["streams"][0]
    W, H = st["width"], st["height"]
    rot = 0
    for sd in st.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) == 90:
        W, H = H, W
    h = int(round(w * H / W / 2) * 2)
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (w * h)
    return np.frombuffer(raw[: n * w * h], np.uint8).reshape(n, h, w).astype(np.float32), (W, H)


def phase_shift(a, b, win):
    """b 相對於 a 的位移（像素，子像素精度）與尖峰可信度。"""
    A = np.fft.rfft2((a - a.mean()) * win)
    B = np.fft.rfft2((b - b.mean()) * win)
    R = A * np.conj(B)
    R /= np.abs(R) + 1e-9
    r = np.fft.irfft2(R, s=a.shape)
    iy, ix = np.unravel_index(np.argmax(r), r.shape)
    peak = r[iy, ix]

    def sub(c, m, axis_vals):
        l, cc, rr = axis_vals
        d = (l - rr) / (2 * (l - 2 * cc + rr) + 1e-9)
        return c + d

    h, w = r.shape
    dy = sub(iy, h, (r[(iy - 1) % h, ix], r[iy, ix], r[(iy + 1) % h, ix]))
    dx = sub(ix, w, (r[iy, (ix - 1) % w], r[iy, ix], r[iy, (ix + 1) % w]))
    if dy > h / 2:
        dy -= h
    if dx > w / 2:
        dx -= w
    return -dx, -dy, float(peak)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("out")
    ap.add_argument("--hfov", type=float, default=65.0)
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--width", type=int, default=256)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--seconds", type=float, default=0.0)
    a = ap.parse_args()
    F, (W, H) = frames(a.video, a.fps, a.width, a.start, a.seconds)
    n, h, w = F.shape
    if n < 2:
        sys.exit("讀不到影格")
    f_px = (w / 2) / math.tan(math.radians(a.hfov) / 2)   # 縮圖上的焦距（像素）
    half = w // 2
    win = np.outer(np.hanning(h), np.hanning(half)).astype(np.float32)
    yaw = pitch = roll = 0.0
    samples = [{"t": 0.0, "yaw": 0.0, "pitch": 0.0, "roll": 0.0, "x": 0.0, "y": 0.0, "z": 0.0}]
    confs = []
    for i in range(1, n):
        L = phase_shift(F[i - 1][:, :half], F[i][:, :half], win)
        R = phase_shift(F[i - 1][:, half:], F[i][:, half:], win)
        dx = (L[0] + R[0]) / 2
        dy = (L[1] + R[1]) / 2
        droll = (L[1] - R[1]) / (half)          # 左半往下、右半往上 = 逆時針 roll（弧度近似）
        conf = min(L[2], R[2]); confs.append(conf)
        # 畫面內容往右移 = 鏡頭往左轉（yaw 正）；畫面往下移 = 鏡頭往上（pitch 正）
        yaw += math.degrees(math.atan2(dx, f_px))
        pitch += math.degrees(math.atan2(dy, f_px))
        roll += math.degrees(-droll)
        samples.append({"t": round(i / a.fps, 4), "yaw": round(yaw, 4), "pitch": round(pitch, 4),
                        "roll": round(roll, 4), "x": 0.0, "y": 0.0, "z": 0.0})
    conf = float(np.median(confs))
    out = {"fps": a.fps, "source": "video", "video": a.video, "hfov": a.hfov, "confidence": round(conf, 3),
           "samples": samples}
    json.dump(out, open(a.out, "w"))
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    from handheld import stats
    print(f"{n} 格，可信度中位數 {conf:.3f}（< 0.05 表示畫面太單調、量不準）", stats(out))


if __name__ == "__main__":
    main()
