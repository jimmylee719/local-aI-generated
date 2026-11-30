#!/usr/bin/env python3
"""把 render.py 做好的各段接成完整影片（有字幕版、無字幕版），並依時間位移合併三種字幕檔。
用法：~/ai-studio/comfyui/.venv/bin/python -I concat.py project.json
輸出：<output_dir>/full/<name>_full_sub.mp4、_nosub.mp4、_en.srt、_zh.srt、_bi.srt"""
import json, os, subprocess, sys

proj_path = os.path.abspath(sys.argv[1])
base = os.path.dirname(proj_path)
cfg = json.load(open(proj_path))
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))
NAME = cfg.get("name", "narrated")
OUT = os.path.join(base, os.path.expanduser(cfg.get("output_dir", os.path.join(OUTPUT, "videos", NAME))))
FULL = os.path.join(OUT, "full"); os.makedirs(FULL, exist_ok=True)
ids = [s["id"] for s in cfg["segments"]]


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                capture_output=True, text=True).stdout)


def ts(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse(t):
    h, m, s = t.split(":"); s, ms = s.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


for kind in ("sub", "nosub"):
    files = [os.path.join(OUT, f"{i}_{kind}.mp4") for i in ids]
    inputs = sum([["-i", f] for f in files], [])
    fc = "".join(f"[{k}:v][{k}:a]" for k in range(len(files))) + f"concat=n={len(files)}:v=1:a=1[v][a]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", os.path.join(FULL, f"{NAME}_full_{kind}.mp4")], check=True)

offs, t = [], 0.0
for i in ids:
    offs.append(t); t += dur(os.path.join(OUT, f"{i}_nosub.mp4"))
for kind in ("en", "zh", "bi"):
    n, out = 0, []
    for i, off in zip(ids, offs):
        for b in open(os.path.join(OUT, f"{i}_{kind}.srt")).read().strip().split("\n\n"):
            lines = b.split("\n")
            a, z = lines[1].split(" --> ")
            n += 1
            out.append(f"{n}\n{ts(parse(a) + off)} --> {ts(parse(z) + off)}\n" + "\n".join(lines[2:]))
    open(os.path.join(FULL, f"{NAME}_full_{kind}.srt"), "w").write("\n\n".join(out) + "\n")
print("total", round(t, 1), "s ->", FULL)
