#!/usr/bin/env python3
"""構圖與曝光檢查：主體在指定的格占畫面多寬、有沒有出畫；全片取 6 格看死白、死黑像素（兩種落差都第 3 次出現後做成自動檢查，2026-12-22）。

scenes.json 那個場景加 "framing"（不影響渲染指紋）：
  "framing": [{"frames": [1, 468], "objects": ["wheel_L_tyre", "wheel_R_tyre"], "min_w": 0.8, "max_out": 0.02}]
  min_w：這幾個物件合起來的外框至少占畫面寬多少；max_out：外框超出畫面左右上下邊緣最多多少（畫面寬高的比例）。
  max_top（選填）：外框最高到畫面多高（0＝底、1＝頂）。上方字卡約到 0.81，有字卡的那幾格寫 0.8，主角才不會被字卡壓到（2026-12-27 卡車跳校車，品管全過仍被壓）。
用法（系統 python3，約 10–30 秒）：python3 -I framing_check.py <場景代號>
結束代碼 0＝通過、2＝有格沒過、1＝沒跑成。沒寫 framing 就只查曝光。構圖只看物件外框，不管前面有沒有東西擋住。
"""
import json
import os
import subprocess
import sys
import tempfile

MAX_WHITE, MAX_BLACK = 0.01, 0.45     # 死白校準：評過曝的機械錶 1.4–2.7%，差速器、四行程、彈子鎖都是 0；死黑還沒有壞例可校準，先抓寬
HERE = os.path.dirname(os.path.abspath(__file__))


def in_blender():
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    rules = json.loads(os.environ["FRAMING"])
    rows = []
    place = bpy.app.driver_namespace.get("goto") or (lambda f: None)     # 場景有登記擺位函式就直接叫（換格 handler 裡改網格會當掉，2026-12-26 米堆）
    for r in rules:
        for f in r["frames"]:
            sc.frame_set(f + 1 if f < sc.frame_end else f - 1)   # frame_set 到目前這格不會觸發 handler，先離開再回來
            sc.frame_set(f)
            place(f)
            bpy.context.view_layer.update()
            pts = [world_to_camera_view(sc, sc.camera, bpy.data.objects[n].matrix_world @ v.co)
                   for n in r["objects"] for v in bpy.data.objects[n].data.vertices]
            x, y = [p.x for p in pts], [p.y for p in pts]
            w, out = max(x) - min(x), max(0 - min(x), max(x) - 1, 0 - min(y), max(y) - 1, 0)
            rows.append({"frame": f, "w": round(w, 3), "out": round(out, 3), "top": round(max(y), 3),
                         "ok": w >= r.get("min_w", 0) and out <= r.get("max_out", 0) and max(y) <= r.get("max_top", 9)})
    # 曝光：小圖渲幾格，數「死白」與「死黑」像素
    import numpy as np
    r_ = sc.render
    r_.resolution_percentage = 15
    r_.use_motion_blur = False
    tmp = sys.argv[-1]
    expo = []
    for i in range(6):
        f = round(sc.frame_start + (sc.frame_end - sc.frame_start) * i / 5)
        sc.frame_set(f + 1 if f < sc.frame_end else f - 1)
        sc.frame_set(f)
        place(f)
        r_.filepath = os.path.join(tmp, f"expo{f}.png")
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(r_.filepath)
        a = np.array(im.pixels[:], np.float32).reshape(-1, 4)[:, :3]
        lum = a.max(axis=1)
        white, black = float((a.min(axis=1) > 0.97).mean()), float((lum < 0.03).mean())
        expo.append({"frame": f, "white": round(white, 3), "black": round(black, 3), "mean": round(float(a.mean()), 3),
                     "ok": white <= MAX_WHITE and black <= MAX_BLACK})
    print("FRAMING " + json.dumps({"framing": rows, "exposure": expo}))


def main():
    sys.path.insert(0, HERE)
    import render_scene as R
    sid = sys.argv[1]
    sc = R.scenes()[sid]
    p = R.params(sc)
    p.pop("anim", None)
    p.update(pct=5, samples=4, preview_frames=[1], frames=[1, 1] if sc["kind"] == "build" else [1])
    with tempfile.TemporaryDirectory() as d:
        pj = os.path.join(d, "p.json")
        with open(pj, "w", encoding="utf-8") as f:
            json.dump(p, f)
        r = subprocess.run([R.BLENDER, "-b", "--factory-startup", "-noaudio", "-P", os.path.join(HERE, sc["script"]),
                            "-P", os.path.abspath(__file__), "--", pj, d], capture_output=True, text=True,
                           env={**os.environ, "FRAMING": json.dumps(sc.get("framing", []))})
    line = next((x for x in r.stdout.splitlines() if x.startswith("FRAMING ")), None)
    if not line:
        raise SystemExit("沒跑成：" + (r.stdout + r.stderr)[-400:])
    res = json.loads(line[8:])
    ok = all(x["ok"] for x in res["framing"] + res["exposure"])
    print(json.dumps({"scene": sid, "pass": ok, "沒寫 framing": not res["framing"], **res}, ensure_ascii=False))
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    in_blender() if "FRAMING" in os.environ else main()
