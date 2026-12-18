#!/usr/bin/env python3
"""把 blender_punch.py 的 34 格排成動漫節奏，輸出原始影片＋anime_fx 特效設定。
用法：python3 -I punch_retime.py 渲染資料夾 輸出前綴
  → 輸出前綴_raw.mp4、輸出前綴_fx.json；接著：python3 -I tools/video/anime_fx.py 前綴_raw.mp4 前綴_fx.mp4 前綴_fx.json
節奏（使用者 2026-12-18 驗收）：架勢與拉拳一拍二（每 2 格換畫）→ 拉滿停 4 格 → 出拳一拍一 →
命中後白閃 1 格、墨線衝擊格 2 格，再震動＋集中線＋衝擊波 → 收尾一拍二、最後停 4 格。共 43 格約 1.8 秒。
"""
import json, os, shutil, subprocess, sys

src, prefix = sys.argv[1], sys.argv[2]
seq = [1, 1, 3, 3, 5, 5, 7, 7, 9, 9, 11, 11, 13, 13, 15, 15, 17, 17, 18, 18, 18, 18, 19, 20, 20, 20,
       21, 22, 22, 24, 24, 26, 26, 28, 28, 30, 30, 32, 32, 34, 34, 34, 34]
hit = seq.index(20) + 1                       # 第一格命中後再接衝擊格
d = prefix + "_seq"
shutil.rmtree(d, ignore_errors=True)
os.makedirs(d)
for i, f in enumerate(seq):
    shutil.copy(os.path.join(src, f"f{f:03d}.png"), os.path.join(d, f"{i:03d}.png"))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "24", "-i", os.path.join(d, "%03d.png"),
                "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", prefix + "_raw.mp4"], check=True)
t = hit / 24
cx, cy = 0.33, 0.62                            # 拳頭在畫面的位置（預設鏡頭）
fx = {"zoom": [{"t": 0.42, "dur": 0.45, "from": 1.0, "to": 1.06, "cx": 0.5, "cy": 0.45, "ease": "out"}],
      "flash": [{"t": t, "frames": 1, "color": [255, 255, 255]}],
      "impact": [{"t": t + 1 / 24, "frames": 2, "cx": cx, "cy": cy, "rays": 30}],
      "shake": [{"t": t + 3 / 24, "dur": 0.55, "amp": 0.03, "decay": True, "seed": 2}],
      "speed_lines": [{"t": t + 3 / 24, "dur": 0.75, "cx": cx, "cy": cy, "count": 70, "alpha": 0.75, "inner": 0.33, "mode": "radial"}],
      "shockwave": [{"t": t + 3 / 24, "dur": 0.5, "cx": cx, "cy": cy, "r0": 0.1, "r1": 0.8, "squash": 0.8, "width": 0.03}],
      "grade": {"sat": 1.08, "contrast": 1.05, "grain": 0.02}}
json.dump(fx, open(prefix + "_fx.json", "w"), indent=1)
print("frames", len(seq), "hit t", round(t, 3))
