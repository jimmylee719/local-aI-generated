"""長片的直式預告：同一個 3D 場景用 1080×1920 重算（比從橫式裁切清楚，上下多出來的畫面也看得到）。
用法（複製到 長片製作/<id>/teaser/render.py 再跑）：
  python3 render.py still ship:80.3,84,89.4:.72:0,.02          先看幾格構圖 → teaser/prev/
  python3 render.py full ship:80.2,89.5:.72:0,.02 站:起,迄:…    正式算 → teaser/frames/（已有的格跳過，可中斷）
每一項是 站名:秒,秒:zoom:shift_x,shift_y，秒數用長片的時間。zoom 小於 1 退後；shift_y 變大，主體往下。
場景檔要認得 P["zoom"]、P["shift"]（寫法見 world_cmp_to_the_moon.py）。"""
import json, os, subprocess, sys, time
T = os.path.dirname(os.path.abspath(__file__)); H = os.path.dirname(T); SC = os.path.expanduser("~/ai-studio/tools/3d/scenes")
if not os.environ.get("STUDIO_LOCK_HELD"): os.execvp("python3", ["python3", "-I", os.path.expanduser("~/ai-studio/tools/heavy.py"), "/usr/bin/python3", os.path.abspath(__file__), *sys.argv[1:]])
TL, PL = json.load(open(f"{H}/timeline.json")), json.load(open(f"{H}/plan.json")); mode = sys.argv[1]
for a in sys.argv[2:]:                                                       # 站:起,迄:zoom:sx,sy　或 still 的 站:秒,秒,秒:zoom:sx,sy
    w, t, z, sh = a.split(":"); t = [float(x) for x in t.split(",")]
    fr = [int(x * 60) for x in t] if mode == "still" else list(range(int(t[0] * 60), int(t[1] * 60)))
    P = dict(who=w, timeline=TL, fps=60, **PL); P.update(res=[1080, 1920], zoom=float(z), shift=[float(x) for x in sh.split(",")], stills=fr, force=int(mode == "still"))
    j = f"{T}/_p_{w}.json"; json.dump(P, open(j, "w")); b = time.time()
    r = subprocess.run([os.path.expanduser("~/ai-studio/tools/3d/blender"), "-b", "--factory-startup", "-noaudio", "-P", f"{SC}/world_{os.path.basename(H)}.py", "--", j, f"{T}/{'prev' if mode == 'still' else 'frames'}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(w, round(time.time() - b), "秒", " | ".join(x for x in r.stdout.splitlines() if "DONE" in x or "Error" in x or "line " in x)[-500:], flush=True)
