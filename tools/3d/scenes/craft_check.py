#!/usr/bin/env python3
"""動作檢查：滑步、頓動、骨頭被拉長、頭不穩（2026-12-24，使用者：動作要更流暢）。渲染前跑，幾秒就好。

對象：craft_animals.py 裡有 joints(t)、speed、freq、duty、PH 的角色類別（新角色照同樣介面寫就能查）。
用法：Blender -b --factory-startup -noaudio -P craft_check.py -- Cheetah [jump|kink|slide 壞樣本]
結束代碼 0＝通過、2＝沒過。
門檻：著地腳相對地面的滑動 ≤ 腳步長的 4%；取樣加倍時最大加速度不能跟著變大 ≥ 1.5 倍（平滑的動作不會變，有折點或瞬移會變 2–4 倍）；兩骨鏈接點誤差 ≤ 2 cm；頭的上下起伏 ≤ 軀幹長的 12%。
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import craft_animals  # noqa: E402

SLIP, JERK, GAP, HEAD = .04, 1.5, .02, .12


def check(a, secs=1.0, hz=240):
    n = int(secs * hz)
    F = [a.joints(3 + i / hz) for i in range(n)]
    bad, info = [], {}
    worst = 0
    for key, bone in (("F", "F3"), ("H", "H3")):
        for q in "LR":
            P = [f[bone + q][1] for f in F]
            step = a.speed * a.duty / a.freq
            run, start = [], None
            for i in range(n + 1):
                on = i < n and ((3 + i / hz) * a.freq - a.PH[key + q]) % 1 < a.duty
                if on and start is None:
                    start = i
                if not on and start is not None:
                    if start > 0 and i < n:
                        run.append((start, i - 1))
                    start = None
            for s, e in run:
                slip = max(abs((P[i].y - P[s].y) + a.speed * (i - s) / hz) for i in range(s, e + 1))
                worst = max(worst, slip / step, max(abs(P[i].z - P[s].z) for i in range(s, e + 1)) / step)
    info["滑步／步長"] = round(worst, 3)
    if worst > SLIP:
        bad.append("腳著地時在滑（或離地）")
    def peak(G, b, h):
        P = [g[b][1] for g in G]
        return max((P[i + 1] - 2 * P[i] + P[i - 1]).length * h * h for i in range(1, len(P) - 1))
    fine = [a.joints(3 + i / (hz * 4)) for i in range(int(secs * hz * 4))]
    jerk, where = max((peak(fine, b, hz * 4) / max(peak(fine[::2], b, hz * 2), 20), b) for b in F[0])
    info["折點倍數"] = (round(jerk, 2), where)
    if jerk > JERK:
        bad.append(f"{where} 有頓點")
    gap = max((f[x + q][1] - f[y + q][0]).length for f in F for q in "LR" for x, y in (("F1", "F2"), ("F2", "F3"), ("H1", "H2"), ("H2", "H3")))
    info["關節脫開公尺"] = round(gap, 4)
    if gap > GAP:
        bad.append("關節接不起來")
    z = [f["head"][0].z for f in F]
    body = (F[0]["chest"][1] - F[0]["pelvis"][0]).length
    info["頭起伏／軀幹"] = round((max(z) - min(z)) / body, 3)
    if (max(z) - min(z)) / body > HEAD:
        bad.append("頭上下晃太多")
    return bad, info


if __name__ == "__main__":
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    av = sys.argv[sys.argv.index("--") + 1:]
    who = getattr(craft_animals, av[0])()
    if len(av) > 1:                                     # 校準用的壞樣本：jump＝瞬移 5 mm、kink＝速度折點、slide＝腳滑
        good, who_j = who.joints, av[1]

        def broken(t):
            J = good(t)
            ph = t * who.freq % 1
            d = {"jump": .005 * (ph > .5), "kink": .05 * abs(ph - .5), "slide": .0}[who_j]
            for b, (h, e) in list(J.items()):
                if b == "head" and d:
                    J[b] = (h, e + type(e)((0, 0, d)))
                if who_j == "slide" and b[:2] == "F3":
                    J[b] = (h, e + type(e)((0, .1 * __import__("math").sin(ph * 6.283), 0)))
            return J
        who.joints = broken
    bad, info = check(who)
    print("CRAFT", info, "通過" if not bad else "沒過：" + "；".join(bad))
    sys.stdout.flush()
    os._exit(2 if bad else 0)
