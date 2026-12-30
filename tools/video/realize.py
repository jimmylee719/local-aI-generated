#!/usr/bin/env python3
"""3D 影片轉寫實：放一支 3D（或任何清楚的）影片，動作和運鏡照原片，畫面變成照片質感。
用法：~/ai-studio/comfyui/.venv/bin/python -I realize.py job.json   （自己會排全機的隊）
job.json：{"video": "3d.mp4", "text": "英文描述：畫面裡有誰、穿什麼、在哪裡", "name": "clip", "folder": "專案",
          "strength": 0.38（參考圖改多少：0.3 接近原片、0.45 更寫實）, "seed": 5, "still": false（true＝只做一張參考圖先看）}
步驟：1 切段（一段最多 81 格）→ 2 每段挑中間一格，圖生圖成寫實參考圖 → 3 抽輪廓線、把 3D 顏色對齊參考圖 → 4 Fun-Control 生成 → 5 接起來、放回原聲。
每段 3.4 秒約 10 分鐘；最長 20 秒。原片不要有動態模糊、文字、標籤。輸出 AI_OUTPUT/videos/<folder>/<name>.mp4
"""
import json, os, shutil, subprocess, sys, tempfile
STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio")); OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(STUDIO, "tools/heavy.py"), "--comfy", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

SEG, OVER, FPS, MAXF = 81, 9, 24, 480
FF = ["ffmpeg", "-y", "-loglevel", "error"]


def log(m): print(f"[後製] {m}", flush=True)


def run(argv):
    if subprocess.run(argv).returncode: raise SystemExit(f"步驟失敗：{os.path.basename(argv[-2])}")


def segments(n):
    """(起點, 格數)：每段 4 的倍數 + 1，相鄰段重疊至少 OVER 格。"""
    if n < SEG + OVER: n = min(n, SEG); return [(0, (n - 1) // 4 * 4 + 1)]      # 多不到半秒就不另開一段
    k = -(-(n - OVER) // (SEG - OVER)); return [(round(i * (n - SEG) / (k - 1)), SEG) for i in range(k)]


def edges(rgb):
    """乾淨的細輪廓：亮度細線＋大色塊邊界，非極大值抑制。畫面邊緣留空，免得 AI 在邊上畫出假字。"""
    def one(a, s, t):
        y, x = np.gradient(gaussian_filter(a, s)); g = np.hypot(x, y); q = lambda dy, dx: np.roll(g, (dy, dx), (0, 1)); h = np.abs(x) > np.abs(y)
        dg = np.minimum(np.abs(x), np.abs(y)) > .41 * np.maximum(np.abs(x), np.abs(y)); s1 = x * y > 0
        A = np.where(dg, np.where(s1, q(1, 1), q(1, -1)), np.where(h, q(0, 1), q(1, 0))); B = np.where(dg, np.where(s1, q(-1, -1), q(-1, 1)), np.where(h, q(0, -1), q(-1, 0)))
        return (g > t) & (g >= A) & (g >= B)
    a = rgb.astype(np.float32) / 255; l = a @ np.array([.3, .6, .1], np.float32); e = one(l, 2.0, .028) | one(a[..., 0] - a[..., 1], 3.0, .010) | one(a[..., 2] - a[..., 0], 3.0, .012)
    k = e | np.roll(e, 1, 0) | np.roll(e, 1, 1); k[:4] = k[-4:] = False; k[:, :4] = k[:, -4:] = False; return np.repeat((k * 255).astype(np.uint8)[..., None], 3, -1)


def write(frames, path, crf=8, audio=None):
    h, w = frames[0].shape[:2]; cmd = FF + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-"]
    if audio: cmd += ["-i", audio, "-map", "0:v", "-map", "1:a?", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    p = subprocess.Popen(cmd + ["-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", path], stdin=subprocess.PIPE)
    for f in frames: p.stdin.write(f.tobytes())
    p.stdin.close()
    if p.wait(): raise SystemExit("影片寫不出來")


def read(path, w, h, n=None):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", f"fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase:flags=area,crop={w}:{h}", *(["-frames:v", str(n)] if n else []),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    if not len(a): raise SystemExit("這支影片讀不出來")
    return a.reshape(-1, h, w, 3)


def newest(d, stem):
    return max((os.path.join(d, f) for f in os.listdir(d) if f.startswith(stem + "_")), key=os.path.getmtime)


def main():
    J = json.load(open(sys.argv[1])); vid = os.path.expanduser(J["video"]); name, folder = J["name"], J.get("folder", "realize"); out = os.path.join(OUTPUT, "videos", folder); os.makedirs(out, exist_ok=True)
    s = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", vid], capture_output=True, text=True).stdout.strip().split("x")
    if len(s) < 2: raise SystemExit("這支影片讀不出來")
    w, h = (960, 544) if int(s[0]) >= int(s[1]) else (544, 960)
    src = read(vid, w, h, MAXF)
    if len(src) < 17: raise SystemExit("影片太短，至少要 0.7 秒")
    sg = segments(len(src)); text, seed = J["text"].strip().rstrip("."), int(J.get("seed", 5)); still = bool(J.get("still")); tmp = tempfile.mkdtemp(prefix="realize_")
    if still: sg = sg[len(sg) // 2:][:1]
    log(f"1/4 共 {len(src)} 格，分 {len(sg)} 段；先做寫實參考圖")
    refs = []
    for i, (a, n) in enumerate(sg):
        p = f"{tmp}/{name}_r{i}.png"; Image.fromarray(src[a + n // 2]).resize((w * 3 // 2, h * 3 // 2), Image.LANCZOS).save(p)
        refs.append(dict(name=f"{name}_ref{i + 1}", folder=folder, image=p, denoise=float(J.get("strength", .38)), seed=11, text=f"Real photograph, {text}, natural light, realistic colors, sharp detail, documentary photography"))
    json.dump(dict(style="", jobs=refs), open(f"{tmp}/refs.json", "w")); run([sys.executable, "-I", os.path.join(STUDIO, "scripts/img2img.py"), f"{tmp}/refs.json"])
    rp = [newest(os.path.join(OUTPUT, "images", folder), r["name"]) for r in refs]
    if still: shutil.copy(rp[0], f"{out}/{name}_ref.png"); shutil.rmtree(tmp); print(f"完成 {out}/{name}_ref.png"); return
    log("2/4 抽輪廓線、對齊顏色"); jobs = []
    for i, (a, n) in enumerate(sg):
        f = src[a:a + n]; r = np.asarray(Image.open(rp[i]).convert("RGB").resize((w // 4, h // 4), Image.BOX), np.float32); q = f[n // 2, ::4, ::4].astype(np.float32); ms, ss, mr, sr = q.mean((0, 1)), q.std((0, 1)) + 1, r.mean((0, 1)), r.std((0, 1))
        write([np.clip((x - ms) * (sr / ss) ** .7 + mr, 0, 255).astype(np.uint8) for x in f], f"{tmp}/{name}_v{i}.mp4"); write([edges(x) for x in f], f"{tmp}/{name}_e{i}.mp4")
        jobs.append(dict(name=f"{name}_s{i + 1}", folder=f"{folder}/{name}_parts", control=f"{tmp}/{name}_e{i}.mp4", init=f"{tmp}/{name}_v{i}.mp4", ref=rp[i], w=w, h=h, frames=n, seed=seed, denoise=float(J.get("denoise", .88)),
                         text=f"Real footage, {text}, natural light, realistic colors, documentary footage shot on a real camera"))
    log(f"3/4 生成 {len(jobs)} 段"); json.dump(dict(timeout_min=60, jobs=jobs), open(f"{tmp}/clips.json", "w")); run([sys.executable, "-I", os.path.join(STUDIO, "scripts/gen-wan-control.py"), f"{tmp}/clips.json"])
    log("4/4 接起來"); N = sg[-1][0] + sg[-1][1]; res = [None] * N
    for i, (a, n) in enumerate(sg):
        c = read(newest(os.path.join(out, f"{name}_parts"), f"{name}_s{i + 1}"), w, h); e = sg[i - 1][0] + sg[i - 1][1] if i else a       # e＝前一段的結尾
        for k in range(min(n, len(c))):
            f = a + k; t = 1. if i == 0 or f >= e else max(0., (f - (e - OVER) + 1) / (OVER + 1))                    # 只在重疊的最後 9 格淡化，免得殘影
            if t > 0: res[f] = c[k] if t >= 1 or res[f] is None else (res[f] * (1 - t) + c[k] * t).astype(np.uint8)
    write([x for x in res if x is not None], f"{out}/{name}.mp4", 15, vid); shutil.rmtree(tmp); print(f"完成 {out}/{name}.mp4")


if __name__ == "__main__":
    main()
