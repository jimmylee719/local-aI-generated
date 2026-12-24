#!/usr/bin/env python3
"""游動檢查（craft_sea.py 的角色）：折點、體積塌陷、頭晃、尾巴有沒有真的在推（幾秒）。
craft_diver.FreeDiver 也能查：身體這張皮之外，手臂（會離開把手）另外量折點。
用法：Blender -b --factory-startup -noaudio -P swim_check.py -- SpermWhale [kink|jump 壞樣本]；結束代碼 0＝通過、2＝沒過。
門檻：取樣加倍時最大加速度不能變大 ≥ 1.5 倍；邊長變化 ≤ 25%（第 99.5 百分位）；頭 ≤ 身長 3%；尾端擺幅（峰對峰）為身長 10–30%（鯨豚約 20%）。"""
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import craft_diver  # noqa: E402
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
    step = getattr(a, "update_body", a.update)               # 只量身體這張皮，其他零件不用每格重算

    def run(n):
        P, st = [], 0
        for i in range(n):
            t = T * i / n
            step(t)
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
    Q, st = run(n * 2)                                      # 兩倍取樣裡本來就包含一倍的那些點，不用跑兩次
    P = Q[::2]
    acc = lambda P, n: np.linalg.norm(P[2:] - 2 * P[1:-1] + P[:-2], axis=2).max() * (n / T) ** 2
    ys = rest[idx, 1]
    ax = 0 if np.ptp(P[:, ys.argmin(), 0]) > np.ptp(P[:, ys.argmin(), 2]) else 2      # 魚左右擺、鯨豚上下擺：量主要擺動的方向
    tail, head = P[:, ys.argmin(), ax], P[:, ys.argmax(), ax]
    info = {"折點倍數": round(float(acc(Q, n * 2) / acc(P, n)), 2), "邊長變化": round(st, 3), "頭擺幅／身長": round(float(np.ptp(head)) / a.L, 3), "尾擺幅／身長": round(float(np.ptp(tail)) / a.L, 3)}
    if getattr(a, "soft", False):                          # 章魚這種開合游的：只查折點和皮被拉扯（膜會開合，放寬到 45%）
        info = {k: info[k] for k in ("折點倍數", "邊長變化")}
        if hasattr(a, "_armv"):                             # 人的手臂：每格重新放樣，直接量右手臂的點
            T_, m_ = 6., 240
            A = np.array([a._armv(1, T_ * i / (2 * m_))[0][::97] for i in range(2 * m_)])
            info["手臂折點"] = round(float(np.linalg.norm(np.diff(A, 2, 0), axis=2).max() * (2 * m_) ** 2 / (np.linalg.norm(np.diff(A[::2], 2, 0), axis=2).max() * m_ ** 2)), 2)
            info["折點倍數"] = max(info["折點倍數"], info["手臂折點"])
        return [m for m, x in (("有頓點", info["折點倍數"] >= 1.5), ("皮被拉扯", st > .45)) if x], info
    v = list(info.values())
    bad = [m for m, x in (("有頓點", v[0] >= 1.5), ("皮被拉扯", v[1] > .25), ("頭晃太多", v[2] > .03), ("尾巴擺幅不對", not .10 <= v[3] <= .30)) if x]
    return bad, info


if __name__ == "__main__":
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    av = sys.argv[sys.argv.index("--") + 1:]
    bad, info = check(next(getattr(m, av[0]) for m in (craft_sea, craft_diver) if hasattr(m, av[0]))(), av[1] if len(av) > 1 else None)
    print("SWIM", info, "通過" if not bad else "沒過：" + "；".join(bad))
    sys.stdout.flush()
    os._exit(2 if bad else 0)
