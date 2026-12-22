#!/usr/bin/env python3
"""找「共面閃爍」（z-fighting）：兩個面疊在一起或太近，遠景時會一格一格互相搶位置。

原理：同一格完全凍結，只把攝影機近裁切面（clip_start）放大一點再渲一次。正常的畫面兩張一樣；
只有深度精度不夠、在搶位置的面會變。成品影片的像素分不出來（水面、下雨、快轉的零件看起來也像閃爍，2026-12-22 實測），
所以要在 Blender 裡測，不要拿影片測。

用法（系統 python3，正式渲染前跑一次，約 1 分鐘內）：
  python3 -I zfight_check.py <場景代號> [--frames 100,600,1200] [--params-json '{…}'] [--out 資料夾] [--script 別的腳本.py]
  沒給 --frames：全片平均取 30 格（閃爍只出現在部分格：飛機舊版 12 格只有 2 格抓到，取太少會漏）。
結束代碼 0＝通過、2＝有閃爍、1＝沒跑成。有問題的格會存 zf_XXXX_標記.png（紅色＝在搶位置的地方）。
修法：薄層（標線、貼紙、水窪、地毯）底面抬離至少 2 cm（桌上小物 2 mm）；clip_start 跟著鏡頭距離放大（約距離的 1%）。
"""
import json
import os
import sys

LIMIT = 0.20     # 會變的像素佔畫面 % 超過這個＝有閃爍（校準見 blender.md「共面零件會閃」）
DIFF = 0.06      # 單一像素亮度差（0–1）超過這個才算變
NUDGE = 1.13     # 近裁切面放大倍數


def in_blender():
    import bpy
    import numpy as np
    from types import SimpleNamespace
    pj, out, script = sys.argv[sys.argv.index("--") + 1:][:3]
    rows = []

    def pixels(path):
        im = bpy.data.images.load(path, check_existing=False)
        w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        bpy.data.images.remove(im)
        return a.reshape(h, w, 4)

    def save(a, path):
        h, w = a.shape[:2]
        im = bpy.data.images.new("zf", w, h)
        im.pixels.foreach_set(a.astype(np.float32).ravel())
        im.filepath_raw = path
        im.file_format = "PNG"
        im.save()
        bpy.data.images.remove(im)

    def render(**_):
        sc = bpy.context.scene
        r, cam = sc.render, sc.camera.data
        r.use_motion_blur = False
        f = sc.frame_current
        ad = cam.animation_data
        act, slot = (ad.action, getattr(ad, "action_slot", None)) if ad else (None, None)
        if act:
            ad.action = None            # 關鍵格會把 clip_start 蓋回去；拿掉後其他值停在這一格
        near = cam.clip_start
        imgs = []
        for tag, k in (("a", 1.0), ("b", NUDGE)):
            cam.clip_start = near * k
            r.filepath = os.path.join(out, f"zf_{f:04d}_{tag}.png")
            bpy.ops.render.render(write_still=True)
            imgs.append(pixels(r.filepath))
        cam.clip_start = near
        if act:
            ad.action = act
            if slot is not None:
                ad.action_slot = slot
        d = np.abs(imgs[0][..., :3] - imgs[1][..., :3]).max(2) > DIFF
        pct = float(d.mean() * 100)
        if pct > LIMIT:
            m = imgs[0] * 0.45
            m[..., 3] = 1
            m[d] = (1, 0, 0, 1)
            save(m, os.path.join(out, f"zf_{f:04d}_標記.png"))
        for tag in "ab":
            os.remove(os.path.join(out, f"zf_{f:04d}_{tag}.png"))
        rows.append({"frame": f, "pct": round(pct, 3), "clip_start": round(near, 4)})
        with open(os.path.join(out, "zfight.json"), "w") as fh:
            json.dump(rows, fh)

    with open(script, encoding="utf-8") as fh:
        src = fh.read().replace("bpy.ops.render.render(", "_zf_render.render(")
    sys.argv = sys.argv[:sys.argv.index("--")] + ["--", pj, out]
    sys.path.insert(0, HERE)
    g = {"__name__": "__main__", "__file__": os.path.join(HERE, os.path.basename(script)),
         "_zf_render": SimpleNamespace(render=render)}
    exec(compile(src, script, "exec"), g)


HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    import subprocess
    import tempfile
    sys.path.insert(0, HERE)
    import render_scene as rs
    a = sys.argv[1:]
    if not a or a[0].startswith("-"):
        raise SystemExit(__doc__)
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    sc = rs.scenes()[a[0]]
    n = sc["frames"]
    p = rs.params(sc, rs.load_override(opt("--params-json")))
    fr = [int(x) for x in opt("--frames").split(",")] if opt("--frames") else sorted(
        {max(1, round(n * (i + 0.5) / 30)) for i in range(30)})
    p.pop("anim", None)
    script = os.path.abspath(opt("--script") or os.path.join(HERE, sc["script"]))
    with open(script, encoding="utf-8") as fh:
        reads_pf = "preview_frames" in fh.read()
    p["preview_frames" if sc["kind"] == "build" or reads_pf else "frames"] = fr
    p["blur"] = False
    out = os.path.abspath(os.path.expanduser(opt("--out") or tempfile.mkdtemp(prefix="zfight_")))
    os.makedirs(out, exist_ok=True)
    res = os.path.join(out, "zfight.json")
    if os.path.exists(res):
        os.remove(res)
    pj = os.path.join(out, "params.json")
    with open(pj, "w", encoding="utf-8") as fh:
        json.dump(p, fh, ensure_ascii=False)
    with open(os.path.join(out, "blender.log"), "w", encoding="utf-8") as lf:
        rc = subprocess.run([rs.BLENDER, "-b", "--factory-startup", "-noaudio", "--python-exit-code", "3", "-P",
                             os.path.abspath(__file__), "--", pj, out, script], stdout=lf, stderr=subprocess.STDOUT).returncode
    rows = json.load(open(res)) if os.path.exists(res) else []
    if rc != 0 or len(rows) < len(set(fr)):
        print(f"沒跑成（結束代碼 {rc}，{len(rows)}/{len(set(fr))} 格），看 {out}/blender.log")
        raise SystemExit(1)
    bad = [r for r in rows if r["pct"] > LIMIT]
    print(json.dumps({"scene": a[0], "pass": not bad, "limit_pct": LIMIT, "worst": max(rows, key=lambda r: r["pct"]),
                      "bad_frames": bad, "frames": rows, "out": out}, ensure_ascii=False))
    raise SystemExit(2 if bad else 0)


if __name__ == "__main__":
    if "--" in sys.argv and "bpy" in sys.modules:
        in_blender()
    else:
        main()
