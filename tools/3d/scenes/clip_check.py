#!/usr/bin/env python3
"""穿模檢查：指定的零件有多少比例埋進另一個實體裡（訓練紀錄「穿模」第 3 次出現後做成自動檢查，2026-12-24）。

scenes.json 那個場景加 "clip"（不影響渲染指紋）：
  "clip": [{"frames": [236, 256, 276], "parts": ["Lc0_"], "solids": ["table", "L0_"], "max_in": 0.45}]
  parts／solids：物件名稱或開頭字串；max_in：單一零件最多可以有多少比例的頂點在實體裡（接頭本來就會埋一點，不要設 0）。
  校準只有一支片：地震台改之前（柱子穿進台面看不見）50–100%，改之後最多 37%（倒塌尾聲被瓦礫壓住的一根），所以先抓 0.45。
  solids 要是封閉實體；隱藏的物件不算。
用法（系統 python3，約 10–30 秒）：python3 -I clip_check.py <場景代號>
結束代碼 0＝通過、2＝有零件埋進去、1＝沒跑成或沒寫 clip。只查寫進規則的零件，沒寫的不會發現。
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def in_blender():
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    sc = bpy.context.scene
    dirs = [Vector(d).normalized() for d in ((.31, .17, .93), (-.62, .41, .67), (.23, -.88, .41))]

    def pick(names):
        return [o for o in sc.objects if o.type == "MESH" and not o.hide_render and o.name.startswith(tuple(names))]

    def inside(tree, p):      # 三個方向各數穿過幾個面，奇數＝在裡面；三票取兩票
        votes = 0
        for d in dirs:
            q, n = p.copy(), 0
            while n < 60:
                hit = tree.ray_cast(q, d)[0]
                if hit is None:
                    break
                n += 1
                q = hit + d * 1e-4
            votes += n % 2
        return votes >= 2
    place = bpy.app.driver_namespace.get("goto") or (lambda f: None)     # 沒有這行，用 goto() 擺位的場景每格都查到同一個畫面、永遠通過（2026-12-28 五種金屬才發現）
    rows = []
    for r in json.loads(os.environ["CLIPCHK"]):
        for f in r["frames"]:
            sc.frame_set(f + 1 if f < sc.frame_end else f - 1)
            sc.frame_set(f)
            place(f)
            bpy.context.view_layer.update()
            solids = [(o.name, BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons])) for o in pick(r["solids"])]
            for o in pick(r["parts"]):
                pts = [o.matrix_world @ v.co for v in o.data.vertices]
                frac = sum(any(inside(t, p) for n, t in solids if n != o.name) for p in pts) / max(1, len(pts))
                rows.append({"frame": f, "part": o.name, "in": round(frac, 2), "ok": frac <= r.get("max_in", .45)})
    print("CLIP " + json.dumps(rows))


def main():
    sys.path.insert(0, HERE)
    import render_scene as R
    sid = sys.argv[1]
    sc = R.scenes()[sid]
    if not sc.get("clip"):
        raise SystemExit("scenes.json 沒寫 clip 規則")
    p = R.params(sc)
    p.pop("anim", None)
    p.update(pct=5, samples=1, preview_frames=[1], frames=[1, 1] if sc["kind"] == "build" else [1])
    if len(sys.argv) > 2:
        p.update(json.loads(sys.argv[2]))
    with tempfile.TemporaryDirectory() as d:
        pj = os.path.join(d, "p.json")
        with open(pj, "w", encoding="utf-8") as f:
            json.dump(p, f)
        r = subprocess.run([R.BLENDER, "-b", "--factory-startup", "-noaudio", "-P", os.path.join(HERE, sc["script"]),
                            "-P", os.path.abspath(__file__), "--", pj, d], capture_output=True, text=True,
                           env={**os.environ, "FRAMING": "[]", "CLIPCHK": json.dumps(sc["clip"])})
    line = next((x for x in r.stdout.splitlines() if x.startswith("CLIP ")), None)
    if not line:
        raise SystemExit("沒跑成：" + (r.stdout + r.stderr)[-400:])
    rows = json.loads(line[5:])
    bad = [x for x in rows if not x["ok"]]
    print(json.dumps({"scene": sid, "pass": bool(rows) and not bad, "checked": len(rows), "worst": sorted(rows, key=lambda x: -x["in"])[:6], "bad": bad[:12]}, ensure_ascii=False))
    sys.exit(2 if bad else 0 if rows else 1)


if __name__ == "__main__":
    in_blender() if "CLIPCHK" in os.environ else main()
