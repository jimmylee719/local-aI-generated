"""跳格檢查：任何 craft_*.py 的選手，整段動作逐格取樣，抓「只有一格突然跳很遠、前後都很順」的零件或煙團（九格圖抓不到）。
用法：blender -b --factory-startup -noaudio -P pop_check.py -- 模組 類別 起 迄 [容許時刻,…] [bad]
每個物件取最多 400 點，算每格位移；某一格的位移 > 前後鄰格中位數的 RATIO 倍、而且超過物件大小的 MIN，就報出來。
容許時刻＝本來就該瞬間發生的（撞擊、開砲）。bad＝校準用：故意在中間讓第一個會動的物件跳一下，必須被抓到。
煙團（Billow）每格照遠近重排，頂點位移沒有意義，改查 flow() 的粒子位置。結束代碼 0 通過、2 沒過。"""
import importlib
import os
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
RATIO, MIN, FPS = 5., .004, 60


def main():
    av = sys.argv[sys.argv.index("--") + 1:]
    t0, t1 = float(av[2]), float(av[3])
    ok = [float(x) for x in av[4].split(",")] if len(av) > 4 and av[4] not in ("bad", "-") else []
    bad = av[-1] == "bad"
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    M = importlib.import_module(av[0])
    a = getattr(M, av[1])()
    sc = bpy.context.scene
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera, cam.location = cam, (0, -300, 100)                                    # 鏡頭不動，才不會把「面向鏡頭的片子」轉動算進來
    bpy.context.view_layer.update()
    a.update(t0); bpy.context.view_layer.update()
    rng = np.random.default_rng(0)
    O = []
    for o in bpy.data.objects:
        if o.type == "MESH" and not o.name.startswith("billow") and len(o.data.vertices):
            n = len(o.data.vertices)
            O.append((o, np.sort(rng.choice(n, min(n, 400), replace=False))))
    T = np.arange(int((t1 - t0) * FPS)) / FPS + t0
    P, W = {o.name: [] for o, _ in O}, []
    s0 = time.time()
    first = None
    for i, t in enumerate(T):
        a.update(float(t)); bpy.context.view_layer.update()
        for o, ix in O:
            v = np.empty(len(o.data.vertices) * 3, "f"); o.data.vertices.foreach_get("co", v)
            m = np.array(o.matrix_world)
            P[o.name].append(v.reshape(-1, 3)[ix] @ m[:3, :3].T + m[:3, 3])
        if hasattr(a, "flow") and hasattr(a, "B"):
            f = a.flow(float(t)); W.append((f["p"], f["a"]))
    R = []

    def look(name, X, size, vis=None):
        d = np.linalg.norm(np.diff(X, axis=0), axis=2)                              # (格, 點)
        if vis is not None:
            d = np.where((vis[1:] > .05) & (vis[:-1] > .05), d, np.nan)
        for i in range(2, len(d) - 2):
            nb = np.nanmax(np.stack([d[i - 2], d[i - 1], d[i + 1], d[i + 2]]), 0) if vis is None else np.fmax(np.fmax(d[i - 2], d[i - 1]), np.fmax(d[i + 1], d[i + 2]))
            hit = (d[i] > RATIO * nb) & (d[i] > MIN * size)
            if hit.mean() > (.02 if vis is None else .002) and not any(abs(T[i] - q) < .06 for q in ok):
                R.append((T[i], name, float(np.nanmax(d[i])), float(hit.mean())))
    with np.errstate(all="ignore"):
        for name, X in P.items():
            X = np.array(X)
            size = float(np.linalg.norm(np.ptp(X[0], axis=0))) or 1.
            mv = np.ptp(X, axis=0).max() > 1e-4 * size
            if bad and first is None and mv:
                first = name
                X[len(X) // 2:] += max(.03 * size, 8 * float(np.linalg.norm(np.diff(X, axis=0), axis=2).max()))    # 比它自己最快的那格大 8 倍，才是看得見的跳
            if mv:
                look(name, X, size)
        if W:
            X, A = np.array([w[0] for w in W]), np.array([w[1] for w in W])
            look("煙團", X, float(np.nanpercentile(np.linalg.norm(X[-1] - X[-1].mean(0), axis=1), 90)), A)
    for t, n, d, h in R[:12]:
        print("TRIS POP t=%.2f %s 跳 %.2f（%.0f%% 的點）" % (t, n, d, 100 * h))
    print("TRIS POP %s %s %d 格 %.0f 秒：%s" % (av[1], "壞樣本" if bad else "", len(T), time.time() - s0, "通過" if not R else "沒過 %d 處" % len(R)))
    sys.stdout.flush()
    os._exit(2 if R else 0)


main()
