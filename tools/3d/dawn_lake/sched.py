"""照旁白長度排時間表 → sched.json"""
import json, os, subprocess
V = (os.environ.get("AI_OUTPUT") or os.path.expanduser("~/Desktop/AI素材")) + "/voice/dawn-lake/"
dur = lambda n: float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", V + n + ".wav"]))
d = [dur("s%d" % i) for i in range(9)]; fps = 30; t = .25; seg = []; vo = []
order = [6, 0, 1, 2, 3, 4, 5, 6]                       # 主鏡頭每一段的層
for i, L in enumerate(order):
    vo.append(round(t, 3)); e = t + d[i] + (.45 if i else .30); seg.append(dict(L=L, a=0 if i == 0 else seg[-1]["b"], b=round(e * fps))); t = e + .12
sh = [(1, 3.85, 3.3), (2, 1.2, 3.4), (3, .4, 4.4)]; f = seg[-1]["b"]; cuts = []
for s, T0, n in sh: cuts.append(dict(shot=s, T0=T0, a=f, b=f + round(n * fps))); f += round(n * fps)
vo.append(round(cuts[1]["a"] / fps + 1.2, 3))
json.dump(dict(fps=fps, seg=seg, cuts=cuts, vo=vo, dur=d, n=f, wipe=14, dip=seg[4]["a"] / fps), open("sched.json", "w"), indent=1); print(seg, cuts, vo, f, f / fps)
