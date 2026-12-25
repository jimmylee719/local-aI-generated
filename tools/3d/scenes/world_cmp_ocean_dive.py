"""3D 比較長片「潛到海底最深處」（第三頻道，16:9）。鏡頭沿著一條測深繩一路往下掉，一站一位選手。
一次只載入一位選手（記憶體小、全機一次一個 Blender 也不會爆），站和站之間靠鏡頭加速下墜接起來，看起來像一鏡到底。
場景以選手為原點，長度單位＝選手身長 k；海雪和測深繩往上捲（＝我們在下潛），有海床的站是鏡頭落到海床才停。
用法：~/ai-studio/tools/3d/blender -b --factory-startup -noaudio -P world_cmp_ocean_dive.py -- params.json 輸出資料夾
params：who（站名）、timeline（[{id,start,dur}] 秒）、fps、res、samples、stills [格…] 或 step（每幾格渲一格）；格號是整片的格號，接片直接照號碼排。
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_diver as D  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_subs as K  # noqa: E402

# 站：類別、環境（blue 有陽光／deep 全黑）、海床離中心多遠（身長）、測深繩位置、鏡頭 [(時間比例, 位置, 看哪裡, 焦段)]
ST = {
    "freediver": dict(c=D.FreeDiver, env="blue", col=(.007, .042, .078), t0=.2, cam=[(0, (.62, 1.25, .22), (.04, 0, .05), 40), (.45, (.30, .84, .20), (.03, 0, .165), 42), (1, (.02, .92, .10), (.0, 0, .10), 38)]),
    "penguin": dict(c=S.EmperorPenguin, env="blue", col=(.0045, .028, .056), cam=[(0, (1.20, .10, .30), (0, -.02, -.03), 36), (.5, (1.04, .60, .20), (0, .03, -.03), 38), (1, (.62, .92, .08), (0, .08, -.02), 36)]),
    "bathysphere": dict(c=K.Bathysphere, env="blue", far=1.2, sx=-.015, col=(.0016, .011, .025), cam=[(0, (1.45, 1.25, .60), (0, 0, .22), 34), (.55, (1.05, 1.35, .22), (0, 0, .06), 38), (1, (.45, 1.30, -.02), (0, 0, .03), 38)]),
    "sperm": dict(c=S.SpermWhale, env="deep", glow=3.4, cam=[(0, (1.05, -.60, .34), (0, -.08, -.03), 36), (.5, (1.22, .22, .12), (0, -.01, -.04), 36), (1, (.72, .86, -.02), (0, .24, -.03), 38)]),
    "beaked": dict(c=S.BeakedWhale, env="deep", glow=2.2, cam=[(0, (1.20, .50, .06), (0, 0, -.04), 37), (.55, (.80, .84, -.04), (0, .20, -.03), 40), (1, (1.02, .20, .26), (0, .02, -.04), 36)]),
    "alvin": dict(c=K.Alvin, env="deep", floor=.262, far=1.13, sand=.42, cam=[(0, (1.10, 1.10, .30), (0, .06, .01), 36), (.35, (.98, 1.14, .16), (0, .10, .0), 39), (.75, (.62, 1.06, .02), (.02, .26, -.10), 50), (1, (.98, 1.05, .14), (0, .08, .01), 37)]),
    "dumbo": dict(c=S.DumboOctopus, env="deep", floor=1.0, far=1.16, wall=1, sx=.03, cam=[(0, (1.62, .30, .28), (0, -.17, -.05), 36), (.5, (1.35, .85, .12), (0, -.12, -.04), 36), (1, (1.50, -.20, .30), (0, -.15, -.05), 36)]),
    "wells": dict(c=K.ElsteadSphere, env="deep", sparks=1, sx=-.03, below=(.0016, .0125, .0120), glow=1.2, cam=[(0, (1.10, 1.45, .24), (0, 0, -.02), 33), (.5, (.84, 1.30, .10), (0, 0, -.01), 34), (1, (.40, 1.42, .04), (0, 0, -.02), 34)]),
    "snailfish": dict(c=S.Snailfish, env="deep", floor=.62, sand=.42, slope=.42, flip=1, cam=[(0, (1.12, .20, .62), (0, -.04, -.0), 37), (.5, (1.0, -.30, .70), (0, -.03, .0), 37), (1, (.98, .70, .26), (0, .03, .0), 38)]),
    "trieste": dict(c=K.Trieste, env="deep", floor=.335, cam=[(0, (.98, .98, .14), (0, 0, .0), 34), (.5, (.86, .86, -.04), (0, .01, -.01), 35), (1, (.52, 1.02, -.12), (0, .02, -.01), 34)]),
    "limiting": dict(c=K.LimitingFactor, env="deep", floor=.42, far=1.22, cam=[(0, (.88, 1.12, .30), (0, 0, .02), 36), (.5, (.38, 1.32, .08), (0, 0, .01), 38), (1, (-.35, 1.25, -.04), (0, 0, -.01), 37)]),
    "nautilus": dict(c=K.Nautilus, env="deep", rock=1, far=1.2, cam=[(0, (.56, -.92, .22), (0, -.12, 0), 36), (.45, (1.08, .16, .16), (0, .02, 0), 35), (.8, (.60, .70, .12), (0, .10, .01), 38), (1, (.66, .86, .10), (0, .06, 0), 36)]),
}
# 片頭、片尾是快切：每一小段用哪一站、佔幾成時間、從那一站鏡頭路線的哪裡取到哪裡
CUTS = {"intro": [("freediver", .21, .38, .52), ("sperm", .18, .72, .95), ("snailfish", .17, .35, .6), ("limiting", .16, .3, .6), ("nautilus", .28, .62, .98)],
        "outro": [("freediver", .17, .55, .9), ("penguin", .16, .45, .8), ("snailfish", .17, .7, 1.), ("trieste", .50, .15, .75)]}


def segs(tl, who):
    """這一站在整片裡出現的每一段：[(起秒, 迄秒, 鏡頭起, 鏡頭迄, 是不是主段)]"""
    out = []
    for s in tl:
        if s["id"] == who:
            out.append((s["start"], s["start"] + s["dur"], 0., 1., True))
        t = s["start"]
        for w, share, a, b in CUTS.get(s["id"], []):
            e = t + s["dur"] * share
            if w == who:
                out.append((t, e, a, b, False))
            t = e
    return sorted(out)


# ---------------------------------------------------------------- 環境
def ground(k, z, rock=False, seed=2, dim=1., slope=0., wall=0):
    """海床：緩坡、流痕、小坑，撒上半埋的結核；rock＝四周是岩層（鸚鵡螺號那站：真正的海已經在五公里上面）。"""
    n = 260
    u = np.linspace(-1, 1, n)
    g = np.sign(u) * np.abs(u) ** 1.7 * 5.5 * k                                         # 中間密、外圍疏
    X, Y = np.meshgrid(g, g, indexing="ij")
    P = np.stack([X, Y, X * 0], -1).reshape(-1, 3) / k
    amp = .30 if rock else .10
    H = amp * S.fbm(P, 1.1, seed, 4) + .012 * S.fbm(P * [1, .35, 1], 9, seed + 1, 4) + (.10 * np.abs(S.fbm(P, 3.1, seed + 2, 4)) if rock else 0)
    r = np.hypot(P[:, 0], P[:, 1])
    H = (H - H[np.argmin(r)]) * S.smooth(r, .10, .9) + .012 * S.fbm(P, 14, 7, 3) * .4
    H += (.55 if rock else .16) * S.smooth(r, 1.2, 4.5) * (1 + .5 * S.fbm(P, .8, 9, 2))   # 遠處抬起來：海溝的谷底
    away = -(P[:, 0] * .55 + P[:, 1] * .83)                                              # 斜坡：遠處繼續往下掉，看得出還沒到最深處
    H -= slope * np.maximum(away - .35, 0) ** 1.25 * S.smooth(away, .3, 1.2)
    H += wall * 2.6 * S.smooth(-P[:, 0] + .25 * S.fbm(P * [.3, 1, 1], 1.6, 13, 4), .75, 1.9) * (1 + .22 * S.fbm(P, 4.5, 14, 4))      # 海溝的岩壁（在選手後面）
    V = np.stack([X.ravel(), Y.ravel(), z * k + H * k], -1)
    m = S.Nodes("ooze")
    p = m.rest((1 / k,) * 3)
    c = m.mix(m.ramp(m.noise(p, 2.2, 8, .62), .34, .68), (.30, .235, .165) if not rock else (.105, .085, .072), (.185, .145, .105) if not rock else (.045, .040, .038))
    c = m.mix(m.ramp(m.noise(p, 46, 5, .7), .58, .72, 0, .55), c, (.085, .066, .050))
    m.put(m.b.inputs["Base Color"], m.mix(1 - dim, c, (.004, .005, .007)))                # dim：淺色的選手要暗的沙地襯
    m.b.inputs["Roughness"].default_value = .93
    m.put(m.b.inputs["Normal"], m.bump(m.noise(p, 120, 5, .65), .5, .004 * k, m.bump(m.noise(p, 17, 7, .6, .4), .55, .02 * k)))
    F = [(i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1) for i in range(n - 1) for j in range(n - 1)]
    S.mesh("floor", V, F, m.m)
    rng = np.random.default_rng(seed)
    N = 520 if not rock else 900                                                          # 石頭：一個網格裝全部，每顆形狀不同
    q = np.stack([rng.normal(size=N), rng.normal(size=N)], 1) * [1.15, 1.15]
    q = q[np.hypot(q[:, 0], q[:, 1]) > .16]
    R = np.minimum(.0055 * rng.lognormal(0, .75, len(q)), .05) * (2.4 if rock else 1)
    fi = np.array([[(i, j) for j in range(12)] for i in range(7)]).reshape(-1, 2)
    a, b = fi[:, 0] / 6 * math.pi, fi[:, 1] / 12 * TAU
    sp = np.stack([np.sin(a) * np.cos(b), np.sin(a) * np.sin(b), np.cos(a)], -1)
    ix = lambda v: np.clip(np.searchsorted(g / k, v), 0, n - 1)
    hz = V[:, 2].reshape(n, n)[ix(q[:, 0]), ix(q[:, 1])]
    VV, FF = [], []
    for i, (xy, rr) in enumerate(zip(q, R)):
        s = sp * (1 + .20 * S.fbm(sp + i * 3.7, 2.1, 5, 3))[:, None] * rng.uniform(.7, 1.25, 3) * rr * k
        i0 = i * len(sp)
        VV.append(s + [xy[0] * k, xy[1] * k, hz[i] + rr * k * .15])
        FF += [(i0 + a_ * 12 + b_, i0 + (a_ + 1) * 12 + b_, i0 + (a_ + 1) * 12 + (b_ + 1) % 12, i0 + a_ * 12 + (b_ + 1) % 12) for a_ in range(6) for b_ in range(12)]
    S.mesh("stones", np.concatenate(VV), FF, C.paint("stone", (.060, .052, .046) if not rock else (.085, .070, .060), .85, scale=9 / k, micro=.5))


def strata(k):
    """岩層剖面：C 形斷面沿船身拉長，船停在岩石裡的空腔，靠鏡頭這側切開，上下看得到一層一層的岩石。真正的海在五公里上面。"""
    prof = S.curve(np.linspace(0, 1, 11), [.36, .355, .35, .30, -.10, -.36, -.42, -.36, -.05, .30, .35]), S.curve(np.linspace(0, 1, 11), [-2.2, -.9, -.30, -.235, -.225, -.17, .02, .20, .29, .33, .44])
    u = np.unique(np.concatenate([np.linspace(0, .22, 90), np.linspace(.22, .92, 210), np.linspace(.92, 1, 20)]))
    y = np.linspace(-1, 1, 420)
    y = np.sign(y) * np.abs(y) ** 1.35 * 3.2
    x_, z_ = prof[0](u), prof[1](u)
    x_, z_ = np.concatenate([x_, np.full(60, x_[-1])]), np.concatenate([z_, np.linspace(z_[-1], 2.2, 61)[1:]])
    X, Y = np.meshgrid(x_, y, indexing="ij")
    Z = np.repeat(z_[:, None], len(y), 1)
    P = np.stack([X, Y, Z], -1).reshape(-1, 3)
    d = np.gradient(np.stack([x_, z_], -1), axis=0)
    N = np.stack([-d[:, 1], d[:, 0]], -1) / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-9)      # 往空腔裡
    tilt = P[:, 2] + .10 * P[:, 1] + .035 * S.fbm(P, 1.4, 61, 3)
    ledge = np.abs(((tilt * 13.) % 1) - .5) * 2                                          # 軟硬層交錯：硬層凸、軟層凹
    h = .016 * (ledge ** .5 - .6) + .030 * S.fbm(P, 3.2, 62, 5) + .010 * np.abs(S.fbm(P * [1, 1, 2], 12, 63, 4))
    NN = np.repeat(np.stack([N[:, 0], N[:, 0] * 0, N[:, 1]], -1)[:, None], len(y), 1).reshape(-1, 3)
    m = S.Nodes("strata")
    q = m.rest((1 / k,) * 3)
    sp = m.N.new("ShaderNodeSeparateXYZ")
    m.L.new(q, sp.inputs[0])
    t = m.math("ADD", m.math("ADD", sp.outputs[2], m.math("MULTIPLY", sp.outputs[1], .10)), m.math("MULTIPLY", m.math("SUBTRACT", m.noise(q, 2.2, 6, .6), .5), .16))
    c = m.mix(m.ramp(m.math("SINE", m.math("MULTIPLY", t, 82.)), -.2, .5), (.100, .068, .046), (.215, .165, .115))
    c = m.mix(m.ramp(m.math("SINE", m.math("MULTIPLY", t, 29.)), .35, .75), c, (.190, .078, .038))      # 鐵紅色的層
    c = m.mix(m.ramp(m.math("SINE", m.math("ADD", m.math("MULTIPLY", t, 47.), 1.7)), .72, .92), c, (.040, .036, .036))
    c = m.mix(m.ramp(m.noise(q, 30, 6, .7), .55, .75, 0, .5), c, (.05, .042, .036))
    m.put(m.b.inputs["Base Color"], c)
    m.b.inputs["Roughness"].default_value = .88
    m.put(m.b.inputs["Normal"], m.bump(m.noise(q, 60, 6, .7), .6, .006 * k, m.bump(m.noise(m.rest((1 / k, 1 / k, 6 / k)), 14, 7, .65), .6, .02 * k)))
    n = len(y)
    F = [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j) for i in range(len(x_) - 1) for j in range(n - 1)]
    o = S.mesh("strata", (P + NN * h[:, None]) * k, F, m.m)
    o.data.attributes["rest"].data.foreach_set("vector", (P * k).astype("f").ravel())
    K.bm_fix(o)


def sparks(k, seed=8, n=130):
    """威爾斯那一站：小說寫鋼球四周一路有發光的小生物。"""
    r = np.random.default_rng(seed)
    P = r.uniform(-1, 1, (n, 3)) * [1.5 * k, 1.5 * k, .9 * k]
    P = P[np.hypot(P[:, 0], P[:, 1]) > .45 * k]
    o = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], float)
    V = (P[:, None] + o[None] * (.0011 * k * r.lognormal(0, .8, len(P)))[:, None, None]).reshape(-1, 3)
    F = [tuple(i * 6 + q for q in f) for i in range(len(P)) for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))]
    return S.mesh("sparks", V, F, K.glow("spark", (.04, .55, .50), 1.6), rest=False)


def line(k, at):
    """測深繩：絞股的白繩，每 .25 身長一圈橘色標記、每 1 身長一塊牌子；往上捲就看得出下潛多快。一個週期 2k，前後各接一段。"""
    e = K.empty("line")
    z = np.linspace(-3 * k, 3 * k, 400)
    K.rope("rope", np.stack([z * 0 + at[0] * k, z * 0 + at[1] * k, z], 1), .0030 * k, C.paint("ln_rope", (.55, .54, .50), .7, scale=30 / k), e, lay=.03 * k)
    tag, plate = K.glow("ln_tag", (1., .30, .05), .55), K.glow("ln_plate", (.95, .90, .78), .35)
    for i in range(-12, 13):
        big = i % 4 == 0
        h, r = (.020 * k, .0085 * k) if big else (.010 * k, .0065 * k)
        o = K.tube("mk", [(at[0] * k, at[1] * k, i * .25 * k + q * h) for q in (-1, -.98, .98, 1)], [r * .8, r, r, r * .8], plate if big else tag, e, 20)
        for p in o.data.polygons:
            p.use_smooth = len(p.vertices) == 4
    return e


TAU = 2 * math.pi


def main():
    av = sys.argv[sys.argv.index("--") + 1:]
    P, OUT = json.load(open(av[0])), os.path.abspath(av[1])
    os.makedirs(OUT, exist_ok=True)
    who, FPS, tl = P["who"], P.get("fps", 60), P["timeline"]
    cfg, SG = ST[who], segs(tl, P["who"])
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    a = cfg["c"]()
    k = a.L * getattr(a, "k", 1.)
    if "floor" in cfg:
        ground(k, -cfg["floor"], dim=cfg.get("sand", .8), slope=cfg.get("slope", 0.), wall=cfg.get("wall", 0))
    if cfg.get("rock"):
        strata(k)
    sn = S.snow(1700, np.array([1.6, 1.6, .9]) * k, r=.00034 * k)
    snows = [sn]
    for q in (-1, 1):
        o = bpy.data.objects.new("snow2", sn.data)
        sc.collection.objects.link(o)
        snows.append(o)
    if cfg.get("sparks"):                                                               # 跟海雪一起往上飄，不要釘在原地像星星
        sk = sparks(k)
        sk.parent = sn
        for q in snows[1:]:
            o = bpy.data.objects.new("sparks2", sk.data)
            sc.collection.objects.link(o)
            o.parent = q
    if cfg.get("rock"):
        for o in [*snows, a.wake]:                                                      # 岩石裡沒有海雪、也沒有氣泡
            o.hide_render = True
    cam0 = Vector(cfg["cam"][0][1])                                                     # 繩子放在選手後面、畫面左邊三分之一
    vd = Vector((-cam0.x, -cam0.y, 0)).normalized()
    left = Vector((-vd.y, vd.x, 0))
    lp = vd * .42 + left * .60
    ln = line(k, lp) if "floor" not in cfg and not cfg.get("rock") else None
    if cfg["env"] == "blue":
        S.ocean(cfg["col"], 4 * k)
        S.caustic_sun(1.5 * cfg["col"][2] / .062, (.30, .42, 0))
        S.area((k * .75, k * .75, k * .35), (0, k * .2, 0), k * .35, 34 * k * k, (.80, .93, 1), "DISK")
        S.area((-k * .5, -k * .3, k * .55), (0, 0, 0), k * .3, 17 * k * k, (.30, .62, 1), "DISK")
        if who in ("freediver", "bathysphere"):
            S.area((k * .9, -k * 1.1, k * .3), (0, 0, 0), k * .7, 14 * k * k, (.60, .82, 1), "DISK")
    else:
        S.deep_light(k, 1, getattr(a, "rim", 17))
        g = cfg.get("glow", .55) + .35
        w = next(n for n in sc.world.node_tree.nodes if n.type == "MIX")
        w_ = [s for s in w.inputs if s.type == "RGBA"]
        w_[1].default_value = (.0012 * g, .0090 * g, .0190 * g, 1)                      # 上方還有一點點藍：看得出哪邊是上面
        if issubclass(cfg["c"], (K.Alvin, K.Trieste, K.LimitingFactor, K.ElsteadSphere, K.Nautilus)):
            S.area((k * .30, k * 1.05, -k * .22), (0, k * .15, -k * .08), k * .22, 9 * k * k, (.90, .96, 1), "DISK")
        if cfg.get("rock"):
            S.area((k * 1.25, -k * .75, k * .45), (0, 0, 0), k * .6, 26 * k * k, (1., .93, .82), "DISK")
            S.area((k * 1.1, k * 1.2, -k * .25), (0, k * .1, 0), k * .5, 13 * k * k, (.72, .85, 1), "DISK")
        if "floor" in cfg:
            S.area((k * .2, k * .5, k * 1.5), (0, k * .1, 0), k * .5, 30 * k * k, (.86, .94, 1), "DISK")       # 照亮海床的頂燈
    wm = next(n for n in sc.world.node_tree.nodes if n.type == "MIX")
    wsock = [s for s in wm.inputs if s.type == "RGBA"]
    if cfg.get("below"):
        wsock[0].default_value = (*cfg["below"], 1)
    wown = [tuple(s.default_value)[:3] for s in wsock]

    def wcol(w):
        """某一站的水色（下、上）。"""
        c_ = ST[w]
        if c_["env"] == "blue":
            return [tuple(v * .35 for v in c_["col"]), tuple(min(1, v * 5.5) for v in c_["col"])]
        g_ = c_.get("glow", .55) + .35
        return [c_.get("below", (.00012, .00039, .0007)), (.0012 * g_, .0090 * g_, .0190 * g_)]
    order = [s["id"] for s in tl if s["id"] in ST]
    prev = order[order.index(who) - 1] if order.index(who) else None
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.clip_start, cam.data.clip_end = .004 * k, 60 * k
    # 鏡頭路線：角度、仰角、log 距離、看的點、焦段，各自走 PCHIP
    U = [c[0] for c in cfg["cam"]]
    rows = []
    for _, p, tg, lens in cfg["cam"]:
        d = Vector(p) - Vector(tg)
        rows.append((math.atan2(d.y, d.x), math.asin(d.z / d.length), math.log(d.length), *tg, lens))
    R = np.array(rows)
    R[:, 0] = np.unwrap(R[:, 0])
    if len(U) == 2:
        U, R = [0, .5, 1], np.array([R[0], (R[0] + R[1]) / 2, R[1]])
    path = [S.curve(U, R[:, i]) for i in range(7)]
    ease = lambda x, a_, b_: float(S.smooth(x, a_, b_))
    TEND = tl[-1]["start"] + tl[-1]["dur"]

    def scene_at(t, seg):
        s0, s1, a0, a1, mainp = seg
        u = min(1, max(0, (t - s0) / (s1 - s0)))
        q = a0 + (a1 - a0) * (.12 * u + .88 * (u * u * (3 - 2 * u)))
        az, el, ld, x, y, z, lens = (float(f(q)) for f in path)
        d = math.exp(ld) * 1.06 * cfg.get("far", 1.)
        tg = Vector((x, y, z))
        off = 0.
        if mainp:                                                                        # 進場從上面落下來、煞住；出場往下掉
            e = min(1, max(0, (t - s0) / 1.25))
            off += 2.1 * (1 - e) ** 3
            e = min(1, max(0, (t - (s1 - .42)) / .42))
            off -= 2.1 * e ** 2.6 if s1 < TEND - .01 else 0
        h = Vector((noise.noise((t * .35, 0, 0)), noise.noise((0, t * .31, 5)), noise.noise((3, 0, t * .33)))) * .006 * d      # 手持感：慢而小
        p = tg + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * d + h + Vector((0, 0, off))
        tg = tg + Vector((0, 0, off))
        return p * k, (tg - p).to_track_quat("-Z", "Y"), lens, off

    def scroll(t):
        """測深繩和海雪往上捲了多少（身長）：平常慢慢沉，落到海床的站幾乎停住。"""
        v = .035 if "floor" in cfg else .16
        return v * t

    r = sc.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y = P.get("res", [1920, 1080])
    r.fps = FPS
    r.image_settings.file_format, r.image_settings.quality = "JPEG", 95
    ee = sc.eevee
    for n_, v in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("rt", True)), ("shadow_ray_count", 2), ("shadow_step_count", 6)):
        if hasattr(ee, n_):
            setattr(ee, n_, v)
    r.use_motion_blur, r.motion_blur_shutter = P.get("blur", True), .4
    sc.view_settings.look = next((i.identifier for i in type(sc.view_settings).bl_rna.properties["look"].enum_items if "Medium High" in i.identifier), sc.view_settings.look)
    cam.data.shift_x, cam.data.shift_y = -.05 if cfg.get("flip") else cfg.get("sx", .05), -.045                                                              # 主體往左讓開深度尺、往上讓開字卡
    cam.rotation_mode = "QUATERNION"

    def frame(f, seg):
        t = f / FPS
        a.update(cfg.get("t0", 0.) + t - seg[0] + (0 if seg[4] else 2.))
        w_u = ease((t - seg[0]) / 1.1, 0., 1.) if seg[4] and prev else 1.
        for i, s_ in enumerate(wsock):
            s_.default_value = (*(a_ + (b_ - a_) * w_u for a_, b_ in zip(wcol(prev)[i] if prev else wown[i], wown[i])), 1)
        sc.frame_set(f)
        old = None
        for o in [cam, *snows] + ([ln] if ln else []):
            o.animation_data_clear()
        for df in (-1, 0, 1):                                                            # 鏡頭、海雪、繩子有真的動態模糊：前後各一格的關鍵格
            tt = (f + df) / FPS
            p, q, lens, off = scene_at(tt, seg)
            if old:
                q.make_compatible(old)
            old = q
            cam.location, cam.rotation_quaternion = p, q
            cam.keyframe_insert("location", frame=f + df)
            cam.keyframe_insert("rotation_quaternion", frame=f + df)
            z = scroll(tt)
            for i, o in enumerate(snows):
                H = 1.8 * k
                camz = scene_at(t, seg)[3] * k
                n0 = round((camz - z * k) / H)                                           # 三塊雪永遠圍著鏡頭
                o.location = (0, 0, z * k + (n0 + i - 1) * H)
                o.keyframe_insert("location", frame=f + df)
            if ln:
                n0 = round((scene_at(t, seg)[3] - z) / 1.)
                ln.location = (0, 0, (z + n0) * k)
                ln.keyframe_insert("location", frame=f + df)
        cam.data.lens = scene_at(t, seg)[2]
        fast = abs(scene_at(t + .5 / FPS, seg)[3] - scene_at(t - .5 / FPS, seg)[3])
        for own in (r, ee):
            if hasattr(own, "motion_blur_steps"):
                own.motion_blur_steps = 8 if fast > .03 else 1
        sc.frame_set(f)
        r.filepath = os.path.join(OUT, f"f{f:05d}.jpg")
        if os.path.exists(r.filepath) and not P.get("force"):
            return
        bpy.ops.render.render(write_still=True)

    t0, n = time.time(), 0
    want = set(P["stills"]) if P.get("stills") else None
    for sg in SG:
        for f in range(int(round(sg[0] * FPS)), int(round(sg[1] * FPS)), 1):
            if (f in want) if want is not None else (f % P.get("step", 1) == 0):
                if os.path.exists(os.path.join(OUT, f"f{f:05d}.jpg")) and not P.get("force"):
                    continue
                frame(f, sg)
                n += 1
    print(f"DONE {who} {n} 格 {time.time() - t0:.1f} 秒")


if __name__ == "__main__" and "--" in sys.argv:
    main()
