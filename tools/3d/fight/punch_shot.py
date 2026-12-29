"""動漫打鬥鏡頭（使用者 2026-12-29 驗收，出拳 v4）：八角籠裡，閃過刺拳 → 右直拳打中 → 頓一下 → 慢動作看頭被甩開。
一鍵出片用同資料夾的 run.sh。單獨跑：
tools/3d/blender -b --factory-startup -noaudio -P punch_shot.py -- 輸出資料夾 [--fps 30] [--only 0.5,1.2] [--w 1280 --h 720] [--samples 16]
  [--hero 角色.glb --foe 角色.glb] [--cam close＝拳頭與兩張臉的特寫，或 x,y,z,看x,看y,看z,焦距] [--check 只檢查不渲染]
要做別的招式：複製這個檔，改 f（對手）和 h（主角）兩組時間表、WARP 與 TC；場景在 ring_set.py，人物動作在 vrm_actor.py。
時間分兩種：τ＝影片時間，t＝動作時間（慢動作時 t 走得慢）。
"""
import argparse
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vrm_actor import Actor, R, Track, V  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--fps", type=float, default=30)
ap.add_argument("--only")
ap.add_argument("--w", type=int, default=1280)
ap.add_argument("--h", type=int, default=720)
ap.add_argument("--samples", type=int, default=16)
ap.add_argument("--range")
ap.add_argument("--cam")
ap.add_argument("--check", action="store_true")
ROOT = os.path.expanduser(os.environ.get("AI_OUTPUT", "~/Desktop/AI素材"))
ap.add_argument("--hero", default=ROOT + "/3d/vroid_cc0/boy_hair.glb")
ap.add_argument("--foe", default=ROOT + "/3d/vroid_cc0/boy_hair.glb")
A = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(A.out, exist_ok=True)
for p in (A.hero, A.foe):
    if not os.path.exists(os.path.expanduser(p)):
        sys.exit(f"找不到角色：{p}（下載方法見 docs/INSTALL.md 1-4）")

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
TC, DIST, DUR = 1.20, 1.055, 3.15
# 影片時間 → 動作時間：打中前真實速度、打中停一下、慢動作、再回到正常
WARP = Track((0, 0.), (1.20, TC), (1.29, TC + .010), (1.42, TC + .100), (2.02, TC + .30), (2.50, TC + .56), (DUR, TC + .96))

hero = Actor(os.path.expanduser(A.hero), "hero", (0, 0, 0), -90)
foe = Actor(os.path.expanduser(A.foe), "foe", (DIST, 0, 0), 90)

# ================================================================ 動作
def bounce(t, ph=0., amp=.012):
    k = max(0, 1 - max(0, t - .55) / .3)
    return amp * k * math.sin(2 * math.pi * (2.3 * t + ph))


f = {}
f["hips"] = Track((0, (.0, -.10, -.085)), (.45, (.0, -.06, -.09)), (.66, (-.05, -.05, -.13)), (.92, (-.13, -.04, -.12)), (TC, (-.10, .02, -.11)),
                  (TC + .05, (-.09, .0, -.11)), (TC + .25, (.02, -.13, -.13)), (TC + .55, (.10, -.34, -.20)), (TC + 1, (.14, -.62, -.46)))
f["hy"] = Track((0, 38), (.45, 34), (.70, 52), (.98, 44), (TC + .03, 40), (TC + .22, 6), (TC + .6, -20), (TC + 1, -30))
f["hl"] = Track((0, 4), (.7, 8), (TC + .04, 6), (TC + .3, -8), (TC + 1, -16))
f["cy"] = Track((0, 32), (.42, 30), (.70, 66), (.98, 46), (TC + .015, 42), (TC + .16, -8), (TC + .5, -38), (TC + 1, -48))
f["cl"] = Track((0, 13), (.7, 20), (1.0, 15), (TC + .015, 14), (TC + .2, -14), (TC + .5, -24), (TC + 1, -36))
f["cs"] = Track((0, 0), (.7, -6), (TC + .015, -2), (TC + .25, 13), (TC + 1, 20))
f["ny"] = Track((0, 4), (.7, 6), (TC - .01, 4), (TC + .05, -26), (TC + .12, -40), (TC + .35, -22), (TC + 1, -6))
f["nl"] = Track((0, 14), (.7, 12), (TC - .01, 10), (TC + .05, -16), (TC + .13, -36), (TC + .5, -34), (TC + 1, -44))
f["ns"] = Track((0, 0), (TC - .01, 0), (TC + .05, 16), (TC + .13, 32), (TC + .6, 24), (TC + 1, 16))
JAB = V((.10, DIST - .02, 1.52))                                   # 刺拳打在主角原本頭的位置
f["jk"] = Track((0, 0), (.50, 0), (.68, 1), (.74, 1), (1.02, .12), (TC, 0), (3, 0))
f["fr"] = Track((0, (.27, .33, 1.47)), (1.02, (.27, .30, 1.44)), (TC + .04, (.27, .30, 1.42)), (TC + .3, (.36, .30, 1.27)), (TC + .7, (.44, .27, 1.25)), (TC + 1, (.46, .35, 1.36)))
f["fl"] = Track((0, (-.10, .20, 1.50)), (.7, (-.10, .20, 1.50)), (1.0, (-.15, .27, 1.38)), (TC + .04, (-.17, .28, 1.35)), (TC + .3, (-.32, .28, 1.20)), (TC + .7, (-.46, .28, 1.26)), (TC + 1, (-.44, .37, 1.40)))
f["ftR"] = Track((0, (.12, .24, 0)), (.42, (.12, .24, 0)), (.50, (.12, .31, .035)), (.60, (.12, .36, 0)), (TC + .28, (.12, .36, 0)), (TC + .45, (.14, .30, .03)), (TC + .65, (.17, .16, 0)), (TC + 1, (.17, .16, .02)))
f["ftL"] = Track((0, (-.16, -.34, 0)), (.50, (-.16, -.34, 0)), (.62, (-.16, -.28, .02)), (.72, (-.16, -.24, 0)), (TC + .10, (-.16, -.24, 0)), (TC + .24, (-.13, -.42, .06)), (TC + .40, (-.12, -.62, 0)), (TC + 1, (-.12, -.62, 0)))
f["heL"] = Track((0, 24), (.7, 34), (TC, 26), (TC + .2, 10), (TC + .4, 6), (TC + 1, 0))
f["heR"] = Track((0, 5), (.7, 0), (TC + .3, 4), (TC + .6, -14), (TC + 1, -20))
f["cu"] = Track((0, 1), (TC + .03, 1), (TC + .25, .62), (TC + 1, .45))


def foe_c(t):
    b = bounce(t, .3)
    h = f["hips"](t) + V((0, 0, b))
    k = f["jk"](t)
    ch = R(f["cy"](t), f["cl"](t), f["cs"](t))
    loose = Track((TC, 0), (TC + .3, 1))(t)
    return dict(hips=h, hipR=R(f["hy"](t), f["hl"](t), f["cs"](t) * .4), chestR=ch, headR=R(f["ny"](t), f["nl"](t), f["ns"](t)),
                fistR=dict(c=f["fr"](t), w=JAB, k=k), fistL=f_c(f["fl"](t)),
                backR=V((.6, .75, .1)).lerp(V((.3, 0, 1)), max(k, loose * .8)), backL=V((-.7, .7, .1)).lerp(V((-.4, .1, 1)), loose * .8),
                elbowR=V((.6, -.2, -1)).lerp(V((.7, 0, -.7)), k), elbowL=V((-.55, -.2, -1)),
                shrugR=.15 + .75 * k, shrugL=.15, footR=f["ftR"](t), footL=f["ftL"](t), toeR=16, toeL=52,
                heelR=f["heR"](t), heelL=f["heL"](t), curlR=f["cu"](t), curlL=f["cu"](t), face=foe_face(t))


def f_c(p):
    return dict(c=p, w=(0, 0, 0), k=0)


FC = {k: Track(*v) for k, v in {
    "BRW_Angry": ((0, .9), (TC, .9), (TC + .05, 0)), "EYE_Angry": ((0, .7), (TC, .7), (TC + .05, 0)),
    "BRW_Sorrow": ((TC, 0), (TC + .05, 1), (3, 1)), "EYE_Close": ((0, .06), (TC + .004, .06), (TC + .05, 1), (TC + .4, .8), (TC + 1, .7)),
    "MTH_Angry": ((0, .7), (TC, .7), (TC + .04, 0)), "MTH_A": ((0, 0), (.55, 0), (.66, .3), (.8, 0), (TC, 0), (TC + .06, .75), (TC + .5, .55), (TC + 1, .45)),
    "MTH_Sorrow": ((TC, 0), (TC + .06, .6), (3, .6))}.items()}


def foe_face(t):
    return {k: v(t) for k, v in FC.items()}


# ---------------- 主角：髖 1.02、胸 1.05、手 1.08 才走，1.20 打中
h = {}
h["hips"] = Track((0, (0, -.06, -.085)), (.44, (0, -.05, -.09)), (.68, (.07, -.05, -.155)), (.92, (.085, -.075, -.18)), (1.04, (.05, -.02, -.16)),
                  (TC, (-.03, .15, -.125)), (TC + .12, (-.05, .19, -.13)), (TC + .45, (-.05, .20, -.16)), (TC + 1, (-.04, .14, -.17)))
h["hy"] = Track((0, -38), (.44, -38), (.70, -52), (.96, -64), (TC - .01, 18), (TC + .15, 34), (TC + .5, 32), (TC + 1, 6))
h["cy"] = Track((0, -32), (.44, -32), (.70, -50), (1.01, -74), (TC + .005, 40), (TC + .16, 64), (TC + .5, 58), (TC + 1, 12))
h["cl"] = Track((0, 12), (.44, 12), (.70, 20), (.96, 22), (TC, 22), (TC + .2, 25), (TC + 1, 21))
h["cs"] = Track((0, 0), (.44, 0), (.70, 20), (.94, 20), (TC, -5), (TC + .2, -9), (TC + 1, -2))
h["ny"] = Track((0, 0), (.7, -4), (1.0, -6), (TC, 5), (TC + .2, 10), (TC + 1, 2))
h["nl"] = Track((0, 13), (.7, 16), (TC, 17), (TC + .3, 12), (TC + 1, 3))
h["ns"] = Track((0, 0), (.44, 0), (.70, 17), (.94, 14), (TC, -4), (TC + 1, 0))
h["k"] = Track((0, 0), (1.045, 0), (1.10, .22), (TC, 1), (TC + .42, 1), (TC + .80, .3), (TC + 1.0, 0), (3, 0))
h["fr"] = Track((0, (.10, .20, 1.50)), (.7, (.13, .18, 1.49)), (1.03, (.17, .12, 1.46)), (TC, (.17, .15, 1.46)), (TC + 1, (.10, .20, 1.50)))
h["fl"] = Track((0, (-.27, .33, 1.47)), (.7, (-.20, .27, 1.52)), (1.0, (-.27, .30, 1.50)), (TC, (-.12, .19, 1.50)), (TC + .2, (-.10, .17, 1.49)), (TC + 1, (-.24, .30, 1.48)))
h["toR"] = Track((0, -56), (.98, -58), (TC, -8), (TC + .2, 4), (TC + 1, -14))
h["heR"] = Track((0, 16), (.7, 6), (.95, 12), (TC, 52), (TC + .15, 60), (TC + .5, 56), (TC + 1, 34))
h["ftR"] = Track((0, (.16, -.34, 0)), (TC - .05, (.16, -.34, 0)), (TC + .16, (.13, -.25, 0)), (TC + .6, (.13, -.20, 0)), (3, (.13, -.20, 0)))
h["ftL"] = Track((0, (-.12, .24, 0)), (.98, (-.12, .24, 0)), (1.08, (-.12, .31, .03)), (TC - .02, (-.12, .36, 0)), (3, (-.12, .36, 0)))

# 打中點：對手左臉頰，在 TC 的世界位置
CHEEK = (-.045, .100, 1.572)
S0 = foe.solve(foe_c(TC))
HIT = hero.local(foe.point(S0, "J_Bip_C_Head", CHEEK))
h["w"] = Track((0, tuple(HIT + V((.06, -.30, -.02)))), (1.08, tuple(HIT + V((.06, -.30, -.02)))), (TC, tuple(HIT)), (TC + .10, tuple(HIT + V((-.10, .055, -.005)))),
               (TC + .34, tuple(HIT + V((-.28, .04, -.05)))), (TC + .70, tuple(HIT + V((-.34, -.12, -.12)))), (3, tuple(HIT + V((-.2, -.4, 0)))))
HF = {k: Track(*v) for k, v in {
    "BRW_Angry": ((0, 1), (3, 1)), "EYE_Angry": ((0, .75), (1, 1), (3, 1)), "EYE_Close": ((0, .08), (.70, .28), (1.0, .18), (TC, .05), (3, .1)),
    "MTH_Angry": ((0, .8), (3, .8)), "MTH_E": ((0, 0), (.7, .35), (1.02, .7), (1.12, .2), (3, 0)),
    "MTH_A": ((0, 0), (1.06, 0), (TC, .62), (TC + .3, .55), (TC + .6, .1), (TC + 1, 0)), "HA_Fung1": ((0, 0), (1.06, 0), (TC, .5), (TC + .6, 0))}.items()}


def hero_c(t):
    k = h["k"](t)
    e = 1 - (1 - k)**1.6                                            # 肩往前送比手快一點；不要用 min() 硬切，會有折點
    return dict(hips=h["hips"](t) + V((0, 0, bounce(t))), hipR=R(h["hy"](t), 6, h["cs"](t) * .35), chestR=R(h["cy"](t), h["cl"](t), h["cs"](t)),
                headR=R(h["ny"](t), h["nl"](t), h["ns"](t)), fistR=dict(c=h["fr"](t), w=h["w"](t), k=k), fistL=f_c(h["fl"](t)),
                backR=V((.7, .7, .1)).lerp(V((.25, 0, 1)), e), backL=V((-.6, .75, .1)), elbowR=V((.55, -.3, -1)).lerp(V((1, -.1, -.45)), e),
                elbowL=V((-.5, -.2, -1)), shrugR=.12 + .88 * e, shrugL=.15, footR=h["ftR"](t), footL=h["ftL"](t), toeR=h["toR"](t), toeL=-18,
                heelR=h["heR"](t), heelL=0, curlR=1., curlL=1., face={n: v(t) for n, v in HF.items()})


hero.simulate(hero_c, 0, TC + 1.05)
foe.simulate(foe_c, 0, TC + 1.05)
hero.gap = foe.gap = 0
N = int(round(DUR * A.fps)) + 1
for i in range(N):
    t = WARP(i / A.fps)
    hero.apply(hero_c(t), t, i)
    foe.apply(foe_c(t), t, i)
print("CHECK 腳離目標 hero %.3f foe %.3f" % (hero.gap, foe.gap))
SH = hero.solve(hero_c(TC))
hp = SH["J_Bip_R_Hand"]
fist = hp[1] + hp[0] @ V((hero.hl, 0, 0))
print("CHECK 拳心離打點 %.3f" % (fist - HIT).length)


def probe(hz):
    """髖、頭、兩手在動作時間裡的最大加速度；取樣加倍時不該跟著變大（變大＝有折點或瞬移）。"""
    out = {}
    for nm, a, cf in (("hero", hero, hero_c), ("foe", foe, foe_c)):
        P = [a.solve(cf(i / hz)) for i in range(int((TC + .95) * hz))]
        for b in ("C_Hips", "C_Head", "R_Hand", "L_Hand", "R_LowerArm", "L_LowerArm", "R_LowerLeg", "L_LowerLeg"):
            q = [p["J_Bip_" + b][1] for p in P]
            out[nm + " " + b] = max((q[i + 1] - 2 * q[i] + q[i - 1]).length * hz * hz for i in range(1, len(q) - 1))
    return out


p1, p2 = probe(240), probe(480)
print("CHECK 折點（>1.6 要看）", {k: round(p2[k] / p1[k], 2) for k in p1 if p2[k] / p1[k] > 1.6})
mn = 9
for i in range(0, 200):
    t = 1.0 + i / 200 * .9
    a, b = hero.solve(hero_c(t))["J_Bip_R_Hand"], foe.solve(foe_c(t))
    fw = hero.W @ (a[1] + a[0] @ V((hero.hl, 0, 0)))
    hd = foe.point(b, "J_Bip_C_Head", (0, .02, 1.63))
    mn = min(mn, ((fw - hd).length, round(t, 3))) if mn != 9 else ((fw - hd).length, t)
print("CHECK 拳心到頭心最近 %.3f（t=%.3f）" % mn)

exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ring_set.py")).read())
