#!/usr/bin/env python3
"""游動檢查（craft_sea.py 的角色）：折點、體積塌陷、頭晃、尾巴有沒有真的在推（幾秒）。
用法：Blender -b --factory-startup -noaudio -P swim_check.py -- SpermWhale [kink|jump 壞樣本]；結束代碼 0＝通過、2＝沒過。
門檻：取樣加倍時最大加速度不能變大 ≥ 1.5 倍；邊長變化 ≤ 25%（第 99.5 百分位）；頭 ≤ 身長 3%；尾端擺幅（峰對峰）為身長 10–30%（鯨豚約 20%）。"""
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import craft_sea  # noqa: E402


def check(a, broken=None):
    body = a.body
    V0 = a._co(body)
    E = np.empty(len(body.data.edges) * 2, "i")
    body.data.edges.foreach_get("vertices", E)
    E = E.reshape(-1, 2)[::7]
    rest = next(b for o, b in a.b.items if o is body)
    L0 = np.linalg.norm(rest[E[:, 0]] - rest[E[:, 1]], axis=1)
    idx = np.unique(np.concatenate([np.argsort(rest[:, 1])[:: len(rest) // 60], [int(rest[:, 1].argmin()), int(rest[:, 1].argmax())]]))
    T, n = 2 / a.freq, 160

    def run(n):
        P, st = [], 0
        for i in range(n):
            t = T * i / n
            a.update(t)
            V = a._co(body)
            if broken == "jump" and t % (1 / a.freq) > .5 / a.freq:
                V[:, 2] += .05
            if broken == "kink":
                V[:, 2] += .6 * abs(t * a.freq % 1 - .5)
            P.append(V[idx])
            if i % 10 == 0:
                L = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
                st = max(st, float(np.percentile(abs(L / np.maximum(L0, 1e-4) - 1)[L0 > .004], 99.5)))
        return np.array(P), st
    P, st = run(n)
    Q, _ = run(n * 2)
    acc = lambda P, n: np.linalg.norm(P[2:] - 2 * P[1:-1] + P[:-2], axis=2).max() * (n / T) ** 2
    ys = rest[idx, 1]
    ax = 0 if np.ptp(P[:, ys.argmin(), 0]) > np.ptp(P[:, ys.argmin(), 2]) else 2      # 魚左右擺、鯨豚上下擺：量主要擺動的方向
    tail, head = P[:, ys.argmin(), ax], P[:, ys.argmax(), ax]
    info = {"折點倍數": round(float(acc(Q, n * 2) / acc(P, n)), 2), "邊長變化": round(st, 3), "頭擺幅／身長": round(float(np.ptp(head)) / a.L, 3), "尾擺幅／身長": round(float(np.ptp(tail)) / a.L, 3)}
    v = list(info.values())
    bad = [m for m, x in (("有頓點", v[0] >= 1.5), ("皮被拉扯", v[1] > .25), ("頭晃太多", v[2] > .03), ("尾巴擺幅不對", not .10 <= v[3] <= .30)) if x]
    return bad, info


if __name__ == "__main__":
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    av = sys.argv[sys.argv.index("--") + 1:]
    bad, info = check(getattr(craft_sea, av[0])(), av[1] if len(av) > 1 else None)
    print("SWIM", info, "通過" if not bad else "沒過：" + "；".join(bad))
    sys.stdout.flush()
    os._exit(2 if bad else 0)
