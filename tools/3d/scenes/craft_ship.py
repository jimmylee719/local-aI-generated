"""被旋風捲上天的希臘船（琉善《真實的故事》，2 世紀，公版）。長片直接 import：
    import craft_ship as G; a = G.GreekShip(parent=None); a.update(t)      # 船頭 +Y，水線附近 z=0，單位公尺
試片：blender -b --factory-startup -noaudio -P craft_ship.py -- GreekShip 輸出資料夾 [build|still|still02|motion] [寬]

做法（2026-12-26）：船殼是一個參數曲面 H(u, v)，木板、護舷木、回紋帶、鉚釘、眼睛、槳口全部從同一個函數取點，永遠貼著船殼。
原文：旋風把船捲上天，七天七夜在空中航行，第八天看到月亮。船上 50 個同伴。船的樣子照古希臘單排槳帆船（penteconter）的通式。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_diver as D  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_subs as B  # noqa: E402
import craft_voyage as V_  # noqa: E402
from craft_station import bar, block, drum  # noqa: E402
from craft_swans import cloth, rest_of, unit  # noqa: E402
from craft_walker import coords, fuse, normals, puff, setco  # noqa: E402

TAU = C.TAU
HL = 10.5                                                                    # 半長


def H(u, v, out=0.):
    """船殼：u −1 船尾…1 船頭、v 0 龍骨…1 舷緣；out＝往外推幾公尺。回傳右舷 (x, y, z)。"""
    u, v = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float))
    b = 1.95 * np.clip(1 - np.abs(u) ** 2.7, 0, 1) ** .72 + .035
    top = 1.05 + .95 * np.abs(u) ** 3.2 + .35 * np.clip(-u, 0, 1) ** 5
    bot = -.95 + 1.25 * np.abs(u) ** 4.2 + .25 * np.clip(-u, 0, 1) ** 3
    full = .50 + .75 * np.abs(u) ** 2
    x = b * np.sin(np.clip(v, 0, 1) * math.pi / 2 * .97) ** full
    y = HL * u * (1 + .045 * (v - .5) * np.abs(u) ** 3)
    z = bot + (top - bot) * v ** 1.25
    if np.any(out):
        e = 1e-3
        du = np.stack([a - b_ for a, b_ in zip(H(u + e, v), H(u - e, v))], -1)
        dv = np.stack([a - b_ for a, b_ in zip(H(u, np.minimum(v + e, 1)), H(u, np.maximum(v - e, 0)))], -1)
        n = unit(np.cross(dv, du))
        n = n * np.where(n[..., :1] < 0, -1, 1)
        return x + n[..., 0] * out, y + n[..., 1] * out, z + n[..., 2] * out
    return x, y, z


def wood(name, col, dark, wet=False, rough=.6):
    """船板：木紋沿船身、每塊板深淺不同（屬性 pl）、板縫填瀝青（屬性 gap）、水線下有藤壺和水草的雜色。"""
    k = S.Nodes(name)

    def at(nm):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = nm
        return a.outputs["Fac"]
    g = k.noise(k.rest((1, .055, 1)), 26, 7, .62, 1.0)
    c = k.mix(k.ramp(g, .32, .70), dark, col)
    c = k.mix(k.math("MULTIPLY", at("pl"), .55), c, tuple(x * .45 for x in col))
    c = k.mix(k.ramp(k.noise(k.rest((1, .3, 1)), 1.6, 7, .66), .50, .78, 0, .5), c, (.050, .040, .030))
    if wet:
        c = k.mix(k.math("MULTIPLY", at("weed"), k.ramp(k.noise(k.rest(), 7, 9, .72), .42, .60)), c, (.050, .085, .035))
        c = k.mix(k.math("MULTIPLY", at("weed"), k.ramp(k.noise(k.rest(), 34, 6, .7), .60, .68)), c, (.46, .45, .40))
    c = k.mix(at("gap"), c, (.012, .010, .009))
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Roughness"], k.ramp(k.noise(k.rest(), 5, 6, .6), .3, .7, rough - .18, rough + .12) if not wet else k.ramp(at("weed"), 0, 1, rough, .22))
    k.b.inputs["Specular IOR Level"].default_value = .45
    k.put(k.b.inputs["Normal"], k.bump(g, .38, .010))
    return k.m


class GreekShip:
    tstill, t0, dt = 2.10, 1.0, .19
    row = .42                                                                 # 每秒划幾下

    def __init__(self, parent=None, spout=True):
        self.root = r = B.empty("ship_root", parent)
        self.s = s = B.empty("ship", r)
        P = C.paint
        self.M = M = dict(hull=wood("gs_hull", (.150, .078, .036), (.070, .034, .016), True), deck=wood("gs_deck", (.36, .235, .125), (.21, .125, .062)), spar=wood("gs_spar", (.30, .185, .090), (.16, .090, .042)),
                          red=P("gs_red", (.40, .040, .022), .50, scale=3, grime=.4), ochre=P("gs_ochre", (.66, .40, .085), .50, scale=3, grime=.3), white=P("gs_white", (.72, .69, .60), .55, scale=5, grime=.3),
                          black=P("gs_black", (.018, .016, .016), .42, scale=5), blue=P("gs_blue", (.025, .11, .26), .48, scale=5), bronze=P("gs_bronze", (.46, .27, .10), .42, 1, scale=5, grime=.5),
                          rope=S.simple("gs_rope", (.44, .35, .22), .85), clay=P("gs_clay", (.44, .19, .085), .68, scale=9, grime=.4), skin=D.FreeDiver._skin(), hair=P("gs_hair", (.040, .024, .015), .6, scale=60, micro=.6),
                          tun=cloth("gs_tun", (.66, .62, .52), .85), tun2=cloth("gs_tun2", (.36, .070, .035), .85), tun3=cloth("gs_tun3", (.055, .13, .21), .85))
        self._hull(M, s)
        self._trim(M, s)
        self._inside(M, s)
        self._rig(M, s)
        self._oars(M, s)
        if spout:
            self._spout(r)
        self.update(0)

    # ------------------------------------------------ 船殼
    def _hull(self, M, s):
        nst, nu = 15, 260                                                      # 每舷幾列木板
        vs, gap, pid = [], [], []
        for i in range(nst):
            for f, g in ((.0, 1), (.045, 0), (.35, 0), (.65, 0), (.955, 0)):
                vs.append((i + f) / nst)
                gap.append(g)
                pid.append(i)
        vs.append(1.), gap.append(0), pid.append(nst - 1)
        vs, gap, pid = np.array(vs), np.array(gap), np.array(pid)
        us = np.sin(np.linspace(-1, 1, nu) * math.pi / 2 * .985) / math.sin(math.pi / 2 * .985)
        U, W = np.meshgrid(us, vs, indexing="ij")
        nv = len(vs)
        # 每列木板有幾個接頭（錯開），接頭也是一道縫
        rng = np.random.default_rng(3)
        G = np.tile(gap, (nu, 1)).astype(float)
        PL = np.zeros_like(G)
        for i in range(nst):
            cut = np.sort(rng.uniform(-.92, .92, 4)) + rng.uniform(-.05, .05)
            seg = np.searchsorted(cut, us)
            PL[:, pid == i] = rng.random(5)[seg][:, None]
            for c in cut:
                k = np.argmin(abs(us - c))
                G[k, pid == i] = .30
        for sd in (-1, 1):
            x, y, z = H(U, W, .030 - .016 * G + .006 * S.fbm(np.stack([U * 8, W * 6, 0 * U], -1), 1.2, 4, 2))
            V = np.stack([x * sd, y, z], -1).reshape(-1, 3)
            F = [(i * nv + j, i * nv + j + 1, (i + 1) * nv + j + 1, (i + 1) * nv + j) if sd > 0 else (i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1) for i in range(nu - 1) for j in range(nv - 1)]
            F = [tuple(reversed(f)) for f in F]                                  # 法線要朝外：反了厚度會長到外面，把飾帶和釘子全蓋住
            o = S.mesh("hull", V, F, M["hull"], s)
            o.data.set_sharp_from_angle(angle=math.radians(40))
            S.paint_attr(o, "gap", G.ravel())
            S.paint_attr(o, "pl", PL.ravel())
            S.paint_attr(o, "weed", S.smooth(-z, -.10, .35).ravel())
            q = o.modifiers.new("t", "SOLIDIFY")
            q.thickness, q.offset = .07, -1
            # 木釘：每列木板兩排
            sp = []
            for i in range(nst):
                for f in (.22, .78):
                    for u in np.arange(-.94, .95, .040):
                        a, b, c = H(u, (i + f) / nst, .029)
                        a1 = H(u, (i + f) / nst, .10)
                        sp.append(((sd * a, b, c), (sd * (a1[0] - a), a1[1] - b, a1[2] - c)))
            C.rivets("nails", sp, .014, M["black"], s, 8)
        # 龍骨、船首柱、船尾翹起的扇形飾（aphlaston）
        q = np.linspace(-1, 1, 90)
        x, y, z = H(q, 0 * q)
        P = np.stack([0 * y, y, z - .06], -1)
        bow = B.spline([P[-1], P[-1] + [0, .30, .45], P[-1] + [0, .55, 1.15], P[-1] + [0, .62, 1.95], P[-1] + [0, .40, 2.65], P[-1] + [0, .02, 2.85], P[-1] + [0, -.20, 2.62]], 50)
        self.bowp = bow[24]
        self._keel(np.concatenate([P[:-1], bow]), [.115] * 89 + list(np.linspace(.115, .055, 50)), M["spar"], s)
        st = P[0]
        for j in range(5):
            a = (j - 2) * .16
            G_ = B.spline([st, st + [a * .15, -.42, .75], st + [a * .5, -.72, 1.85], st + [a * 1.0, -.45, 3.0 + .10 * abs(j - 2)], st + [a * 1.7, .45, 3.75 - .12 * abs(j - 2)], st + [a * 2.2, 1.25, 3.62 - .15 * abs(j - 2)]], 60)
            B.tube("aph", G_, np.concatenate([np.linspace(.115, .075, 40), np.linspace(.075, .018, 20)]), M["red" if j % 2 else "ochre"], s, 12)
        C.finish(drum([(-.04, .20), (.0, .235), (.03, .20), (.05, .10)], 40, [M["bronze"]], B.empty("aphd", s, tuple(st + [0, -.42, 2.75]), (0, -1, .1))), .01, None, 2)
        # 撞角：青銅、三道鰭
        t = Vector(P[-1]) + Vector((0, .05, .10))
        S.loft("ram", np.linspace(0, 1.05, 30), lambda Y, A: (lambda e: (e[0], e[1] + t.z - .12 + .10 * Y))(S.superellipse(A, .27 - .05 * Y, .36 - .08 * Y, .36 - .08 * Y, 3.2)), M["bronze"], B.empty("ram", s, (0, t.y - .35, 0)), 40)
        for dz in (-.21, 0, .21):
            C.finish(block((0, t.y + .52, t.z - .06 + dz), (.62, .34, .085), [M["bronze"]], s, .014), .014, None, 2)

    def _keel(self, P, w, mat, s):
        T = unit(np.gradient(P, axis=0))
        N = np.stack([0 * T[:, 0], -T[:, 2], T[:, 1]], -1)
        w = np.array(w)[:, None]
        X = np.array([1., 0, 0])[None]
        G = np.stack([P + X * w * .62 + N * w, P - X * w * .62 + N * w, P - X * w * .62 - N * w, P + X * w * .62 - N * w], 1)
        n = len(P)
        o = S.mesh("keel", G.reshape(-1, 3), [(i * 4 + a, i * 4 + (a + 1) % 4, i * 4 + 4 + (a + 1) % 4, i * 4 + 4 + a) for i in range(n - 1) for a in range(4)] + [(3, 2, 1, 0), tuple(range((n - 1) * 4, n * 4))], mat, s)
        C.finish(o, .022, None, 2)

    # ------------------------------------------------ 船身外面的飾帶
    def strip(self, name, u0, u1, v0, v1, th, mat, s, n=180, base=.03):
        """貼在船殼上的一條（護舷木、彩帶）：兩舷都做。"""
        u = np.linspace(u0, u1, n)
        for sd in (-1, 1):
            a, b, c, d = (np.stack(H(u, 0 * u + v, o_), -1) * [sd, 1, 1] for v, o_ in ((v0, base), (v0, base + th), (v1, base + th), (v1, base)))
            o = S.mesh(name, np.stack([a, b, c, d], 1).reshape(-1, 3), [(i * 4 + q, i * 4 + (q + 1) % 4, i * 4 + 4 + (q + 1) % 4, i * 4 + 4 + q) for i in range(n - 1) for q in range(4)] + [(3, 2, 1, 0), tuple(range(n * 4 - 4, n * 4))], mat, s)
            B.bm_fix(o) if hasattr(B, "bm_fix") else None
            C.finish(o, min(.02, th * .3), None, 2)

    def _trim(self, M, s):
        self.strip("wale", -.985, .985, .70, .735, .060, M["spar"], s)
        self.strip("wale", -.985, .985, .925, .955, .060, M["spar"], s)
        self.strip("paint", -.975, .975, .742, .918, .012, M["red"], s)
        self.strip("gun", -.995, .990, .985, 1.0, .10, M["spar"], s)
        # 回紋（希臘鑰匙）：一條折線沿著紅帶走
        key = [(0, 0), (0, 1), (.80, 1), (.80, .30), (.42, .30), (.42, .62)]
        pitch, V, F = .046, [], []
        n0 = 0

        def seg(a, b, sd):
            nonlocal n0
            w = .011
            (u0, v0), (u1, v1) = a, b
            if abs(u0 - u1) > 1e-6:
                Q = [(min(u0, u1) - w * .19, v0 - w), (max(u0, u1) + w * .19, v0 - w), (max(u0, u1) + w * .19, v0 + w), (min(u0, u1) - w * .19, v0 + w)]
            else:
                Q = [(u0 - w * .19, min(v0, v1) - w), (u0 + w * .19, min(v0, v1) - w), (u0 + w * .19, max(v0, v1) + w), (u0 - w * .19, max(v0, v1) + w)]
            for o_ in (.040, .056):
                for u, v in Q:
                    x, y, z = H(u, v, o_)
                    V.append((sd * x, y, z))
            F.extend([(n0, n0 + 1, n0 + 2, n0 + 3), (n0 + 4, n0 + 7, n0 + 6, n0 + 5)] + [(n0 + a_, n0 + 4 + a_, n0 + 4 + (a_ + 1) % 4, n0 + (a_ + 1) % 4) for a_ in range(4)])
            n0 += 8
        for sd in (-1, 1):
            for i in range(37):
                u0 = -.86 + i * pitch
                if u0 > .74:
                    break
                K = [(u0 + a * pitch, .768 + b * .122) for a, b in key]
                for a, b in zip(K, K[1:]):
                    seg(a, b, sd)
                seg((u0, .768), (u0 - pitch * .20, .768), sd) if i else None
        o = S.mesh("key", V, F, M["ochre"], s)
        o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
        # 船頭的眼睛
        for sd in (-1, 1):
            for r0, r1, m, o_ in ((0, 1., "white", .060), (0, .56, "blue", .080), (0, .30, "black", .096)):
                nr, na = 6, 56
                Q, Fq = [], []
                for i in range(nr):
                    for j in range(na):
                        a, rr = TAU * j / na, r1 * (i + .02) / (nr - 1 + .02)
                        lens = 1. if m != "white" else 1 + .75 * abs(math.cos(a)) ** 5 * (1 if math.cos(a) < 0 else .55)
                        x, y, z = H(.862 + .026 * rr * math.cos(a) * lens, .60 + .115 * rr * math.sin(a) * (1 if m != "white" else .92), o_ + .012 * (1 - (rr / r1) ** 2))
                        Q.append((sd * x, y, z))
                S.mesh("eye", Q, [(i * na + j, i * na + (j + 1) % na, (i + 1) * na + (j + 1) % na, (i + 1) * na + j) for i in range(nr - 1) for j in range(na)], M[m], s, rest=False).modifiers.new("t", "SOLIDIFY").thickness = .02
            Pq = []
            for a in np.linspace(0, TAU, 61):
                l_ = 1 + .75 * abs(math.cos(a)) ** 5 * (1 if math.cos(a) < 0 else .55)
                x, y, z = H(.862 + .0275 * math.cos(a) * l_, .60 + .112 * math.sin(a), .066)
                Pq.append((sd * x, y, z))
            B.tube("eyer", Pq, .022, M["black"], s, 8)
            Pq = [tuple(np.array(H(.826 + .072 * q, .735 + .035 * math.sin(math.pi * q) - .03 * q, .07)) * [sd, 1, 1]) for q in np.linspace(0, 1, 26)]
            B.tube("browl", Pq, [.036 * math.sin(math.pi * (.06 + .88 * i / 25)) ** .6 for i in range(26)], M["red"], s, 10)

    # ------------------------------------------------ 甲板和船艙
    def _inside(self, M, s):
        us = np.linspace(-.93, .93, 90)
        zd = .28
        dk = lambda u: float(np.interp(zd, H(np.full(60, u), np.linspace(0, 1, 60))[2], H(np.full(60, u), np.linspace(0, 1, 60))[0]))  # noqa: E731
        w = np.array([dk(u) if H(u, 0.)[2] < zd else 0 for u in us]) - .06
        n = 11
        for i in range(n):                                                                                              # 甲板條
            a, b = -1 + 2 * i / n + .006, -1 + 2 * (i + 1) / n - .006
            Q = [(np.clip(ww, .02, 9) * f, HL * u, zd + d) for u, ww in zip(us, w) for f, d in ((a, 0), (b, 0), (b, -.05), (a, -.05))]
            o = S.mesh("plank", Q, [(k * 4 + q, k * 4 + (q + 1) % 4, k * 4 + 4 + (q + 1) % 4, k * 4 + 4 + q) for k in range(89) for q in range(4)], M["deck"], s)
            o.data.set_sharp_from_angle(angle=.6)
            S.paint_attr(o, "pl", np.full(len(Q), (i * .37) % 1))
        for sg, u0, u1, hh in ((1, .70, .93, 1.02), (-1, -.95, -.70, 1.10)):                                               # 船首、船尾小甲板
            u = np.linspace(u0, u1, 16)
            ww = np.array([np.interp(hh, H(np.full(60, q), np.linspace(0, 1, 60))[2], H(np.full(60, q), np.linspace(0, 1, 60))[0]) for q in u]) - .03
            for i in range(8):
                a, b = -1 + 2 * i / 8 + .008, -1 + 2 * (i + 1) / 8 - .008
                o = S.mesh("plank", [(k_ * f, HL * q, hh + d) for q, k_ in zip(u, ww) for f, d in ((a, 0), (b, 0), (b, -.05), (a, -.05))], [(k * 4 + q, k * 4 + (q + 1) % 4, k * 4 + 4 + (q + 1) % 4, k * 4 + 4 + q) for k in range(15) for q in range(4)] + [(3, 2, 1, 0), (60, 61, 62, 63)], M["deck"], s)
                o.data.set_sharp_from_angle(angle=.6)
                S.paint_attr(o, "pl", np.full(64, (i * .41) % 1))
            bar((-ww[0 if sg > 0 else -1], HL * (u0 if sg > 0 else u1), hh - .06), (ww[0 if sg > 0 else -1], HL * (u0 if sg > 0 else u1), hh - .06), .055, M["spar"], s, 12)
        for u in np.arange(-.86, .87, .043):                                                                             # 肋材
            for sd in (-1, 1):
                Pq = np.stack(H(np.full(16, u), np.linspace(.48, .985, 16), -.075), -1) * [sd, 1, 1]
                B.tube("rib", Pq, .040, M["spar"], s, 6)
        # 圓盾：掛在舷緣，花色各不同；雙耳陶罐
        for i, u in enumerate(np.linspace(-.60, .60, 11)):
            for sd in (-1, 1):
                x, y, z = H(u, .97, .19)
                x1, y1, z1 = H(u, .97, .5)
                e = B.empty("shield", s, (sd * x, y, z + .08), (sd * (x1 - x), y1 - y, .06))
                R = .37
                C.finish(drum([(-.012, R * .995), (.008, R), (.020, R * .97), (.022, R * .86), (.050, R * .80), (.088, R * .5), (.104, R * .2), (.106, .01)], 56, [M["bronze"]], e), .004, None, 2)
                m1, m2 = (("red", "ochre"), ("blue", "white"), ("ochre", "black"), ("white", "red"))[(i + (sd > 0)) % 4]
                yy = lambda r_: float(np.interp(r_, [0, .074, .185, .296], [.106, .104, .088, .050])) + .004  # noqa: E731,B023
                Q = [(r_ * math.cos(a), yy(r_), r_ * math.sin(a)) for r_ in np.linspace(.01, .29, 12) for a in np.linspace(0, TAU, 56, endpoint=False)]
                S.mesh("face", Q, [(a * 56 + b, (a + 1) * 56 + b, (a + 1) * 56 + (b + 1) % 56, a * 56 + (b + 1) % 56) for a in range(11) for b in range(56)], M[m1], e, rest=False)
                kd = i % 3
                for j in range((3, 8, 5)[kd]):                                                                            # 三腳紋、星、月牙點
                    a0 = TAU * j / (3, 8, 5)[kd]
                    L = []
                    for q in np.linspace(0, 1, 12):
                        r_, a = .03 + .22 * q, a0 + (1.5 * q if kd == 0 else 0)
                        wd = (.030 * (1 - .75 * q)) if kd < 2 else .034 * math.sin(math.pi * (.05 + .9 * q))
                        for g in (-1, 1):
                            p, q_ = r_ * math.cos(a) - g * wd * math.sin(a), r_ * math.sin(a) + g * wd * math.cos(a)
                            L.append((p, yy(math.hypot(p, q_)) + .004, q_))
                    S.mesh("mark", L, [(k * 2, k * 2 + 1, k * 2 + 3, k * 2 + 2) for k in range(11)], M[m2], e, rest=False)
        rng = np.random.default_rng(5)
        prof = [(0, .035), (.05, .055), (.18, .125), (.42, .185), (.60, .175), (.70, .110), (.76, .062), (.90, .055), (.94, .072), (.97, .070)]
        for i in range(12):
            y, x = -5.6 + (i // 2) * .45, (-.28 if i % 2 else .22) + rng.uniform(-.04, .04)
            e = B.empty("amph", s, (x, y, zd), (rng.uniform(-.16, .16), rng.uniform(-.16, .16), 1))
            o = drum([(float(a), float(b)) for a, b in zip(np.linspace(0, .97, 40), S.curve([p[0] for p in prof], [p[1] for p in prof])(np.linspace(0, .97, 40)))], 40, [M["clay"]], e)
            o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
            C.finish(ring_(e, .44, .186), .002, None, 1).data.materials.__setitem__(0, M["black"])
            for g in (-1, 1):
                B.tube("ear", B.spline([(g * .055, .88, 0), (g * .16, .86, 0), (g * .175, .74, 0), (g * .125, .66, 0)], 18), .017, M["clay"], e, 8)
        for i, y in enumerate((-2.2, 3.4)):                                                                               # 繩圈
            B.tube("coil", [((.18 + .004 * k / 3) * math.cos(a) + .1, y + (.18 + .004 * k / 3) * math.sin(a), zd + .025 + .030 * a / TAU) for k, a in enumerate(np.linspace(0, TAU * 5, 180))], .021, M["rope"], s, 8)

    # ------------------------------------------------ 帆和索具
    def _rig(self, M, s):
        self.my, self.zt, self.zy = .55, 8.9, 8.15                                                                         # 桅杆 y、頂、帆桁高
        my = self.my
        e = B.empty("mast", s, (0, my, -.6), (0, 0, 1))
        C.finish(drum([(0, .155), (3, .150), (7, .115), (9.5, .085), (9.56, .11), (9.66, .11), (9.72, .04)], 32, [M["spar"]], e), .01, None, 2)
        for z in (1.6, 3.2, 4.8, 6.4, 8.0):
            B.tube("woold", [(.150 * math.cos(a), z + .10 * a / (TAU * 5), .150 * math.sin(a)) for a in np.linspace(0, TAU * 5, 110)], .014, M["rope"], e, 6)
        y = self.yard = B.empty("yard", s, (0, my + .24, self.zy))
        for sd in (-1, 1):
            C.finish(drum([(0, .095), (2.4, .080), (4.55, .045), (4.60, .055), (4.66, .02)], 24, [M["spar"]], B.empty("yd", y, (0, 0, 0), (sd, 0, 0))), .006, None, 2)
        B.tube("sling", [(.16 * math.cos(a) * 1.1, -.12 + .21 * math.sin(a), .06 * math.sin(a * .143)) for a in np.linspace(0, TAU * 6, 150)], .018, M["rope"], y, 6)
        self.sn, self.sm = 80, 110
        k = S.Nodes("gs_sail")                                                                                            # 帆布：拼縫、直條、月牙和星，用帆自己的座標畫
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.rest(), sp.inputs[0])
        x, z = sp.outputs[0], sp.outputs[1]
        c = k.mix(k.ramp(k.noise(k.rest(), 1.6, 7, .62), .3, .72), (.74, .66, .50), (.56, .47, .32))
        st = k.math("SINE", k.math("MULTIPLY", x, TAU / 1.72))
        c = k.mix(k.math("MULTIPLY", k.ramp(st, .28, .33), .88), c, (.38, .050, .028))
        def disc(cx, cz, r0):  # noqa: E306
            a = k.math("ADD", k.math("POWER", k.math("SUBTRACT", x, cx), 2.), k.math("POWER", k.math("SUBTRACT", z, cz), 2.))
            return k.ramp(k.math("SQRT", a), r0 - .012, r0 + .012, 1, 0)
        moon = k.math("MULTIPLY", disc(0., .1, 1.28), k.math("SUBTRACT", 1., disc(.52, .32, 1.06)))
        c = k.mix(disc(0., .1, 1.72), c, (.030, .085, .17))
        c = k.mix(k.math("SUBTRACT", disc(0., .1, 1.72), disc(0., .1, 1.62)), c, (.70, .46, .12))
        c = k.mix(moon, c, (.86, .74, .42))
        for cx, cz, r0 in ((.62, .40, .12), (.95, -.25, .08), (.35, .86, .07), (1.12, .62, .06)):
            c = k.mix(disc(cx, cz, r0), c, (.86, .74, .42))
        seam = k.ramp(k.math("ABSOLUTE", k.math("SINE", k.math("MULTIPLY", x, math.pi / .62))), .0, .035, 1, 0)
        seam = k.math("MAXIMUM", seam, k.ramp(k.math("ABSOLUTE", k.math("SINE", k.math("MULTIPLY", z, math.pi / 1.15))), .0, .022, 1, 0))
        c = k.mix(k.math("MULTIPLY", seam, .55), c, (.20, .15, .09))
        k.put(k.b.inputs["Base Color"], c)
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .85, .2
        n = k.bump(seam, .6, .02)
        k.put(k.b.inputs["Normal"], k.bump(k.noise(k.rest(), 160, 3, .5), .22, .004, n))
        n_, m_ = self.sn, self.sm
        self.sail = S.mesh("sail", self._sailv(0.), [(i * m_ + j, i * m_ + j + 1, (i + 1) * m_ + j + 1, (i + 1) * m_ + j) for i in range(n_ - 1) for j in range(m_ - 1)], k.m, s)
        U, W = np.meshgrid(np.linspace(0, 1, n_), np.linspace(-1, 1, m_), indexing="ij")
        rest_of(self.sail, np.stack([W.ravel() * 4.25, 2.75 - 5.9 * U.ravel(), 0 * U.ravel()], -1))
        q = self.sail.modifiers.new("t", "SOLIDIFY")
        q.thickness, q.offset = .018, 0
        line = lambda nm, n, r_: B.tube(nm, np.stack([np.zeros(n), np.zeros(n), np.linspace(0, 1, n)], -1), r_, M["rope"], s, 6)  # noqa: E731
        self.brail = [line("brail", self.sn, .013) for _ in range(9)]                                                     # 帆前面的捲帆索，跟著帆鼓起來
        self.edge = [line("bolt", self.sn, .016) for _ in range(2)] + [line("foot", self.sm, .016)]
        self.sheet = [line("sheet", 30, .015) for _ in range(4)]
        self.robands = [B.tube("rob", [(w * 4.22 + .010 * math.cos(a), .24 - .24 + .100 * math.cos(a), -.045 + .115 * math.sin(a)) for a in np.linspace(0, TAU, 21)], .013, M["rope"], y, 6) for w in np.linspace(-1, 1, 19)]
        for sd in (-1, 1):                                                                                                # 側支索、前後支索
            for i, u in enumerate((-.10, -.18, -.26)):
                a, b, c_ = H(u, .985, .12)
                B.rope("shroud", np.linspace((sd * a, b, c_), (sd * .06, my - .05, self.zt - .15 - .12 * i), 30), .024, M["rope"], s, 3, .14, 5)
                C.finish(drum([(-.035, .075), (0, .090), (.035, .075)], 20, [M["spar"]], B.empty("de", s, tuple(np.array((sd * a, b, c_)) * .95 + np.array((sd * .06, my, self.zt)) * .05), (0, 1, 0))), .006, None, 2)
            B.rope("lift", np.linspace((sd * 4.3, my + .24, self.zy + .05), (0, my + .05, self.zt + .02), 24), .017, M["rope"], s, 3, .10, 5)
        x_, y_, z_ = self.bowp
        for q in range(4):
            B.tube("knot", [(.10 * math.cos(a), y_ - .02 + .12 * math.sin(a), z_ - .07 + .045 * q + .02 * math.sin(a)) for a in np.linspace(0, TAU, 25)], .026, M["rope"], s, 6)
        B.rope("forestay", np.linspace((0, y_ - .06, z_), (0, my + .06, self.zt - .05), 50), .030, M["rope"], s, 3, .16, 5)
        x_, y_, z_ = H(-.93, 1.)
        for sd in (-1, 1):
            B.rope("backstay", np.linspace((sd * .22, y_, z_ + .1), (sd * .03, my - .06, self.zt - .05), 50), .026, M["rope"], s, 3, .16, 5)
        self.pen = S.mesh("pennant", self._penv(0.), [(i * 6 + j, i * 6 + j + 1, i * 6 + j + 7, i * 6 + j + 6) for i in range(59) for j in range(5)], M["tun2"], s)
        q = self.pen.modifiers.new("t", "SOLIDIFY")
        q.thickness = .01

    def _sailv(self, t):
        U, W = np.meshgrid(np.linspace(0, 1, self.sn), np.linspace(-1, 1, self.sm), indexing="ij")
        gust = 1 + .17 * math.sin(t * 1.7) + .08 * math.sin(t * 3.7 + 1)
        full = np.sin(math.pi * np.clip(U * .86 + .02, 0, 1)) ** .8 * (1 - np.abs(W) ** 2.6 * .75)
        rib = 1 - .10 * np.abs(np.sin(W * math.pi * 4.5)) ** .5 * 0                                                      # 捲帆索把帆分成一條條鼓包
        d = 1.55 * gust * full * rib + .13 * np.abs(np.cos(W * math.pi * 4)) ** .8 * full ** .6
        wv = .115 * U * np.sin(t * 5.1 - U * 7 + W * 3) * (1 + 1.8 * np.abs(W) ** 4) + .055 * U ** 2 * np.sin(t * 8.7 - U * 11 + W * 9)
        x = W * (4.25 - .32 * np.sin(math.pi * U) ** 1.0 * np.abs(W) ** 3 - .22 * U)
        y = self.my + .33 + d + wv + .55 * U ** 2
        z = self.zy - .10 - 5.65 * U - .28 * (1 - W ** 2) * -U ** 6 * 1. + .05 * np.sin(W * 9.5 * math.pi) ** 2 * (1 - U) ** 8 * -1
        return np.stack([x, y, z], -1).reshape(-1, 3)

    def _penv(self, t):
        U, W = np.meshgrid(np.linspace(0, 1, 60), np.linspace(-1, 1, 6), indexing="ij")
        x = .30 * U * np.sin(t * 5.5 - 7 * U) + .16 * U * np.sin(t * 9 - 13 * U + 1)
        w = .19 * (1 - .82 * U)
        return np.stack([x + .02 * W, self.my + .05 + 2.5 * U * .96, self.zt + .28 + w * W + .14 * U * np.sin(t * 4.3 - 5 * U + 2) + .12 * U], -1).reshape(-1, 3)

    # ------------------------------------------------ 槳和划槳的人
    def _oars(self, M, s):
        self.oar, self.men = [], []
        us = np.linspace(-.56, .56, 13)
        o = drum([(-1.12, .024), (-1.10, .032), (-.75, .032), (-.70, .045), (.4, .045), (2.6, .036), (3.05, .034)], 14, [M["spar"]], None, "oar")
        bl = [(.034, 3.0, .018), (.085, 3.2, .014), (.115, 3.55, .011), (.110, 3.95, .009), (.060, 4.12, .007)]
        Q = [(sx * w, y, sz * h) for w, y, h in bl for sx, sz in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
        b = S.mesh("blade", Q, [(i * 4 + a, i * 4 + (a + 1) % 4, i * 4 + 4 + (a + 1) % 4, i * 4 + 4 + a) for i in range(4) for a in range(4)] + [(3, 2, 1, 0), (16, 17, 18, 19)], M["ochre"], None, rest=False)
        cu = drum([(-.10, .062), (.10, .058)], 16, [M["black"]], None, "leather")
        man = self._sailor(M)
        hv = [a for a, k_ in man if k_ == "hair"]                                                                            # 三種髮型、四種膚色、每人身高和時間差不同
        tone = [C.paint("gs_tone%d" % q, c_, .52, scale=30, grime=.12, micro=.05) for q, c_ in enumerate(((.42, .22, .14), (.30, .145, .085), (.48, .27, .18), (.19, .088, .050)))]
        self.tone = tone
        self.jit = np.random.default_rng(9).uniform(-1, 1, (40, 3))
        for i, u in enumerate(us):
            for sd in (-1, 1):
                x, y, z = H(u, .845, .06)
                p = B.empty("oarp", s, (sd * x, y, z))
                p.rotation_mode = "QUATERNION"
                for src in (o, b, cu):
                    c = src if False else bpy.data.objects.new(src.name, src.data)
                    bpy.context.scene.collection.objects.link(c)
                    c.parent = p
                C.finish(ring_(B.empty("port", s, (sd * (x - .01), y, z), (sd, 0, .1)), .0, .085, .05, .115), .008, None, 2).data.materials.__setitem__(0, M["black"])
                self.oar.append((p, sd, u))
                e = B.empty("man", s, (sd * (x - 1.02), y + .60, .34))
                C.finish(block((sd * (x - 1.02), y + .60, .625), (.80, .28, .05), [M["deck"]], s, .01), .008, None, 2)
                for g in (-.33, .33):
                    block((sd * (x - 1.02) + g, y + .60, .44), (.05, .22, .33), [M["spar"]], s, .006)
                parts = []
                for src, kind in man:
                    if kind == "hair" and src is not hv[(i * 5 + (sd > 0) * 2) % 3]:
                        continue
                    m = {"skin": tone[(i * 3 + (sd > 0)) % 4], "tun": M[("tun", "tun2", "tun", "tun3")[(i * 2 + (sd > 0)) % 4]]}.get(kind)
                    c = bpy.data.objects.new("m", src.data)
                    if m:
                        c.data = src.data.copy()
                        c.data.materials[0] = m
                    bpy.context.scene.collection.objects.link(c)
                    h = e if kind != "arm" else e
                    c.parent = h
                    parts.append((c, kind))
                e.scale = (1 + .05 * self.jit[len(self.men), 0],) * 2 + (1 + .045 * self.jit[len(self.men), 1],)
                self.men.append((e, sd, i))
        for q in (o, b, cu) + tuple(a for a, _ in man):
            q.hide_render = True
        # 兩支舵槳
        self.st = []
        for sd in (-1, 1):
            x, y, z = H(-.86, .97, .16)
            p = B.empty("steer", s, (sd * x, y, z))
            p.rotation_euler = (-.42, sd * -.10, 0)
            q = B.empty("sq", p, (0, 0, 0), (0, 0, -1))
            C.finish(drum([(-1.7, .035), (0, .055), (1.6, .05)], 16, [M["spar"]], q), .004, None, 2)
            Q = [(sx * h, yy, sz * w) for yy, w, h in ((1.4, .06, .035), (1.7, .20, .028), (2.6, .27, .020), (3.0, .22, .014), (3.1, .12, .010)) for sx, sz in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
            S.mesh("sb", Q, [(i * 4 + a, i * 4 + (a + 1) % 4, i * 4 + 4 + (a + 1) % 4, i * 4 + 4 + a) for i in range(4) for a in range(4)] + [(3, 2, 1, 0), (16, 17, 18, 19)], M["red"], q, rest=False)
            B.tube("slash", [(.085 * math.cos(a), .02 * a - .15, .085 * math.sin(a)) for a in np.linspace(0, TAU * 3, 70)], .015, M["rope"], q, 6)
            self.st.append((p, sd))
        e = B.empty("helm", s, (0, HL * -.80, 1.12))                                                                       # 舵手站在船尾
        for src, kind in [q for q in man if q[1] != "hair" or q[0] is hv[0]]:
            c = bpy.data.objects.new("hm", src.data)
            bpy.context.scene.collection.objects.link(c)
            c.parent, c.location = e, (0, 0, .30)
        self.helm = e
        n = len(self.men) * 2                                                                                             # 手臂：每格從肩膀接到自己那支槳的握把
        self.asg, self.ask = 22, 12
        self.arms = S.mesh("arms", np.random.default_rng(1).normal(size=(n * self.asg * self.ask, 3)), [(a * self.asg * self.ask + i * self.ask + k, a * self.asg * self.ask + i * self.ask + (k + 1) % self.ask, a * self.asg * self.ask + (i + 1) * self.ask + (k + 1) % self.ask, a * self.asg * self.ask + (i + 1) * self.ask + k) for a in range(n) for i in range(self.asg - 1) for k in range(self.ask)] + [tuple(a * self.asg * self.ask + (self.asg - 1) * self.ask + k for k in range(self.ask)) for a in range(n)], M["skin"], s)
        for q in tone:
            self.arms.data.materials.append(q)
        mi = np.repeat([1 + (i * 3 + (sd > 0)) % 4 for _, sd, i in self.men for _ in (0, 1)], (self.asg - 1) * self.ask)
        self.arms.data.polygons.foreach_set("material_index", np.r_[mi, [1 + (i * 3 + (sd > 0)) % 4 for _, sd, i in self.men for _ in (0, 1)]].astype("i"))
        S.paint_attr(self.arms, "panel", np.zeros(n * self.asg * self.ask))
        self.arms.data.attributes["rest"].data.foreach_set("vector", np.tile([.3, .3, .3], n * self.asg * self.ask).astype("f"))

    def _sailor(self, M):
        """坐著划槳的水手（泛用造型）：短袍、鬈髮、手往前伸握槳。面向船尾（−Y）。中景用，不拍近景。"""
        T, d = D.sections, S.simple("tmp", (.1, .1, .1), .5)
        z0 = .34
        f = -1.
        body = fuse([T("t", [((0, 0, z0 - .02), .175, .135, 2.4), ((0, 0, z0 + .12), .160, .125, 2.3), ((0, 0, z0 + .30), .175, .125, 2.4), ((0, 0, z0 + .43), .185, .110, 2.3), ((0, 0, z0 + .50), .10, .085, 2)], d, None)]
                    + [B.tube("sl", [(s * .13, 0, z0 + .43), (s * .20, f * .03, z0 + .40), (s * .245, f * .10, z0 + .32)], [.075, .082, .080], d, None, 20) for s in (-1, 1)]
                    + [B.tube("lap", [(s * .08, 0, z0 + .02), (s * .10, f * .22, z0 + .05), (s * .11, f * .40, z0 + .02)], [.105, .105, .092], d, None, 20) for s in (-1, 1)], "tunic", .011, 6, d)
        V, N = coords(body), normals(body)
        h = .011 * puff(V[:, 0] * 34 + V[:, 2] * 8 + 2.2 * S.fbm(V, 7, 3, 3)) * S.smooth(-V[:, 2], -(z0 + .46), -(z0 + .36))
        S.paint_attr(body, "crease", .8 * S.smooth(-h, .0015, .006))
        setco(body, V + N * h[:, None])
        rest_of(body, V)
        limbs = fuse([B.tube("l", B.spline([(s * .11, f * .36, z0 + .02), (s * .12, f * .46, z0 - .02), (s * .12, f * .46, z0 - .28), (s * .12, f * .58, z0 - .33)], 24), [.062 - .024 * q for q in np.linspace(0, 1, 24)], d, None, 14) for s in (-1, 1)]
                     + [T("n", [((0, 0, z0 + .47), .055, .055, 2), ((0, f * .01, z0 + .58), .052, .055, 2)], d, None)]
                     + [T("hd", [((0, f * .025, z0 + .565), .045, .060, 2), ((0, f * .020, z0 + .62), .066, .086, 2), ((0, f * .010, z0 + .69), .074, .094, 2), ((0, 0, z0 + .75), .060, .078, 2), ((0, 0, z0 + .775), .03, .04, 2)], d, None)]
                     + [T("ns", [((0, f * .100, z0 + .685), .010, .010, 2), ((0, f * .118, z0 + .652), .014, .014, 2), ((0, f * .104, z0 + .640), .012, .010, 2)], d, None, 20, 6)], "limbs", .0075, 5, M["skin"])
        rest_of(limbs)
        S.paint_attr(limbs, "panel", np.zeros(len(limbs.data.vertices)))
        rng = np.random.default_rng(2)
        P = []
        for i in range(210):                                                                                              # 鬈髮和鬍子：小球團
            a, e_ = rng.uniform(0, TAU), rng.uniform(-.25, 1.5)
            v = np.array([math.cos(e_) * math.sin(a) * .078, math.cos(e_) * math.cos(a) * .098 - f * .004, math.sin(e_) * .090])
            if v[1] * f > .045 and v[2] < .050:
                continue
            P.append(v + [0, 0, z0 + .695])
        for i in range(60):
            a = rng.uniform(-1.2, 1.2)
            P.append(np.array([.064 * math.sin(a), f * (.030 + .072 * math.cos(a)), z0 + .60 + rng.uniform(-.030, .022) + .020 * abs(a)]))
        u, v = np.meshgrid(np.linspace(0, math.pi, 7), np.linspace(0, TAU, 9, endpoint=False), indexing="ij")
        ic = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
        V = np.concatenate([p + ic * rng.uniform(.014, .024) for p in P])
        hair = S.mesh("hair", V, [(i * 63 + a * 9 + j, i * 63 + a * 9 + (j + 1) % 9, i * 63 + (a + 1) * 9 + (j + 1) % 9, i * 63 + (a + 1) * 9 + j) for i in range(len(P)) for a in range(6) for j in range(9)], M["hair"], None, rest=False)
        eye = [np.array([s_ * .027, f * .0885, z0 + .690]) + ic * [.0085, .0060, .0062] for s_ in (-1, 1)] + [np.array([s_ * (.013 + .008 * q), f * (.0965 - .0035 * q), z0 + .7060 + .0022 * math.sin(q)]) + ic * [.0062, .0042, .0036] for s_ in (-1, 1) for q in range(5)] \
            + [np.array([.0062 * q, f * (.1000 - .0010 * q * q), z0 + .6300]) + ic * [.0062, .0052, .0030] for q in range(-3, 4)]                     # 眼、眉、鬍子
        cap = [np.array([math.cos(e_) * math.sin(a) * .079, math.cos(e_) * math.cos(a) * .099 - f * .004, math.sin(e_) * .090 + z0 + .695]) + ic * .0105 for e_ in np.linspace(.42, 1.5, 9) for a in np.linspace(0, TAU, 30)]
        band = [np.array([math.sin(a) * .083, math.cos(a) * .104 - f * .002, z0 + .735]) + ic * [.011, .011, .009] for a in np.linspace(0, TAU, 60)]
        nb = len(P) - 60
        out = [(body, "tun"), (limbs, "skin")]
        base = V.reshape(len(P), 63, 3)
        for nm, blobs, mt in (("hair0", list(base) + eye, "hair"), ("hair1", cap + eye + list(base[nb:]), "hair"), ("hair2", list(base[:nb]) + band + eye, "hair")):
            n = len(blobs)
            o = S.mesh(nm, np.concatenate(blobs), [(i * 63 + a * 9 + j, i * 63 + a * 9 + (j + 1) % 9, i * 63 + (a + 1) * 9 + (j + 1) % 9, i * 63 + (a + 1) * 9 + j) for i in range(n) for a in range(6) for j in range(9)], M[mt], None, rest=False)
            if nm == "hair2":
                o.data.materials.append(M["red"])
                o.data.polygons.foreach_set("material_index", ((np.arange(n * 54) // 54 >= nb) & (np.arange(n * 54) // 54 < nb + 60)).astype("i"))
            out.append((o, "hair"))
        hair.hide_render = True
        return out

    # ------------------------------------------------ 旋風和海水
    def _spout(self, r):
        """把船托上來的水旋風：三層反方向捲的薄水幕（透明度用跟著轉的雜訊），加上繞著飛的水珠和幾條被捲上來的魚。"""
        self.clock, self.wat = [], []
        self.sp = B.empty("spout", r)
        for i, (k0, op) in enumerate(((1., 1.), (.84, 1.), (1.16, .75))):
            nz, na = 90, 120
            Z = -(.15 + 29.85 * np.linspace(0, 1, nz) ** 1.4)
            A = np.linspace(0, TAU, na, endpoint=False)
            R = self._rad(Z) * k0
            ZZ, AA = np.meshgrid(Z, A, indexing="ij")
            V = np.stack([R[:, None] * np.cos(AA) * .72, R[:, None] * np.sin(AA) * self._ys(ZZ), ZZ], -1).reshape(-1, 3)
            k = S.Nodes("gs_water")
            tc = k.N.new("ShaderNodeAttribute")
            tc.attribute_name = "wuv"
            sp = k.N.new("ShaderNodeSeparateXYZ")
            k.L.new(tc.outputs["Vector"], sp.inputs[0])
            ck = k.N.new("ShaderNodeValue")
            self.clock.append(ck)
            tw = k.math("ADD", sp.outputs[0], k.math("ADD", k.math("MULTIPLY", sp.outputs[1], .16 * (1.2 - .3 * i)), k.math("MULTIPLY", ck.outputs[0], (1.9, 2.5, 1.4)[i])))
            cb = k.N.new("ShaderNodeCombineXYZ")
            k.L.new(k.math("MULTIPLY", k.math("COSINE", tw), 1.6), cb.inputs[0])
            k.L.new(k.math("MULTIPLY", k.math("SINE", tw), 1.6), cb.inputs[1])
            k.L.new(k.math("SUBTRACT", k.math("MULTIPLY", sp.outputs[1], .085), k.math("MULTIPLY", ck.outputs[0], .35)), cb.inputs[2])
            big, fine = k.noise(cb.outputs[0], 1.5, 6, .62, .5), k.noise(cb.outputs[0], 7.5, 8, .70, .4)
            a = k.math("MULTIPLY", k.ramp(big, .30, .54), k.ramp(fine, .24, .50)) if i != 1 else k.ramp(big, .22, .44, .55, 1.)          # 裡面那層幾乎不透明：才看得出是一根水柱
            crest = k.ramp(k.math("ADD", fine, k.ramp(sp.outputs[1], -2.4, -.15, .30, -.22)), .26, .34)                    # 上緣被雜訊咬成一塊塊浪頭，不是模糊的切線
            fade = k.math("MULTIPLY", crest, k.ramp(sp.outputs[1], -29, -17))
            foam = k.ramp(k.math("ADD", fine, k.ramp(sp.outputs[1], -3.2, -.4, 0, .16)), .52, .72)
            k.put(k.b.inputs["Base Color"], k.mix(foam, (.018, .105, .150), (.80, .87, .89)))
            k.b.inputs["Roughness"].default_value = .22
            k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", k.math("MULTIPLY", a, fade), op, True))
            k.put(k.b.inputs["Normal"], k.bump(fine, .8, .25))
            k.b.inputs["Emission Color"].default_value = (.35, .62, .80, 1)
            k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", foam, .06))
            k.m.surface_render_method = "BLENDED"
            o = S.mesh("water", V, [(i_ * na + j, i_ * na + (j + 1) % na, (i_ + 1) * na + (j + 1) % na, (i_ + 1) * na + j) for i_ in range(nz - 1) for j in range(na)], k.m, self.sp, rest=False)
            o.data.attributes.new("wuv", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", np.stack([AA, ZZ, 0 * AA], -1).astype("f").ravel())
            o.visible_shadow = False
            self.wat.append((o, coords(o), AA.ravel(), ZZ.ravel(), i))
        self.nd = 9000
        rng = np.random.default_rng(6)
        self.dr = rng.random((self.nd, 6))
        u, v = np.meshgrid(np.linspace(0, math.pi, 5), np.linspace(0, TAU, 6, endpoint=False), indexing="ij")
        self.ds = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
        self.drops = S.mesh("drops", self._dropv(0.), [(i * 30 + a * 6 + j, i * 30 + a * 6 + (j + 1) % 6, i * 30 + (a + 1) * 6 + (j + 1) % 6, i * 30 + (a + 1) * 6 + j) for i in range(self.nd) for a in range(4) for j in range(6)], S.bubble_mat("gs_drop", (.80, .92, 1.), .95, .30), self.sp, rest=False)
        fm = C.paint("gs_fish", (.34, .42, .48), .24, .55, coat=.5, scale=12)
        self.fish = []
        y = np.linspace(-.42, .42, 30)
        o0 = S.loft("fish", y, lambda Y, A: S.superellipse(A, .058 * np.clip(1 - (Y / .425) ** 2, .02, 1) ** .7 * (1 + .5 * Y), .105 * np.clip(1 - (Y / .425) ** 2, .03, 1) ** .7, .115 * np.clip(1 - (Y / .425) ** 2, .03, 1) ** .7, 2), fm, None, 20)
        t0 = S.mesh("ftail", [(0, -.36, 0), (0, -.62, .17), (0, -.54, 0), (0, -.62, -.17), (0, .10, .09), (0, -.12, .20), (0, -.18, .07)], [(0, 1, 2), (0, 2, 3), (4, 5, 6)], fm, None, rest=False)
        for i in range(11):
            e = B.empty("fishe", self.sp)
            e.rotation_mode = "QUATERNION"
            tl = B.empty("ft", e, (0, -.30, 0))
            for q in (o0, t0):
                c = bpy.data.objects.new("f", q.data)
                bpy.context.scene.collection.objects.link(c)
                c.parent = e if q is o0 else tl
                c.location = (0, 0, 0) if q is o0 else (0, .30, 0)
            self.fish.append((e, tl, rng.random(4)))
        o0.hide_render = t0.hide_render = True
        # 從船底滴下來的海水
        self.strands = 70
        self.wr = rng.random((self.strands * 14, 4))
        self.drip = S.mesh("drip", self._dripv(0.), [(i * 30 + a * 6 + j, i * 30 + a * 6 + (j + 1) % 6, i * 30 + (a + 1) * 6 + (j + 1) % 6, i * 30 + (a + 1) * 6 + j) for i in range(self.strands * 14) for a in range(4) for j in range(6)], self.drops.data.materials[0], self.s, rest=False)

    def _waterv(self, V, A, Z, i, t, inv, fwd):
        """水面每格重算：上緣起伏、外形會變；落在船殼裡的點推到船底外側（水包著船身，不會灌進船艙）。"""
        e = np.exp(Z / 2.6)
        w = np.sin(3 * A + 2.1 * t + i) + .7 * np.sin(5 * A - 3.3 * t + 2 * i) + .5 * np.sin(9 * A + 4.6 * t) + .35 * np.sin(14 * A + 7 * t + i)
        r = 1 + .055 * e * w + .035 * np.sin(2 * A + 1.7 * t + .5 * Z)
        P = np.stack([V[:, 0] * r, V[:, 1] * r, V[:, 2] + .30 * e * w - .25 * e], -1)
        Q = np.c_[P, np.ones(len(P))] @ np.array(inv).T
        u = np.clip(Q[:, 1] / HL, -.995, .995)
        b = 1.95 * np.clip(1 - np.abs(u) ** 2.7, 0, 1) ** .72 + .035
        top = 1.05 + .95 * np.abs(u) ** 3.2 + .35 * np.clip(-u, 0, 1) ** 5
        bot = -.95 + 1.25 * np.abs(u) ** 4.2 + .25 * np.clip(-u, 0, 1) ** 3
        full = .50 + .75 * np.abs(u) ** 2
        x = np.clip(np.abs(Q[:, 0]) / (b + .12), 0, 1)
        v = np.arcsin(x ** (1 / full)) / (math.pi / 2 * .97)
        skin = bot + (top - bot) * np.clip(v, 0, 1) ** 1.25 - .14 - .05 * i                                               # 船殼在這個 (x, y) 的高度
        inside = (x < 1) & (np.abs(Q[:, 1]) < HL * .99)
        Q[:, 2] = np.where(inside, np.minimum(Q[:, 2], skin), Q[:, 2])
        return (Q @ np.array(fwd).T)[:, :3]

    @staticmethod
    def _ys(z):
        """往上張開成一個托住船底的盆：上面沿船身拉長，下面收成圓柱。"""
        return 1.05 + 1.75 * np.exp(-(np.asarray(z, float) / 4.2) ** 2)

    @staticmethod
    def _rad(z):
        d = -np.asarray(z, float)
        return 1.75 + 1.75 * np.exp(-((d - .6) / 3.2) ** 2) + .055 * d + .0012 * d ** 2

    def _dropv(self, t):
        R = self.dr
        z = -.25 - 25 * ((R[:, 0] - t * (.045 + .05 * R[:, 1])) % 1) ** 2.3
        a = TAU * R[:, 2] - t * (1.6 + 1.6 * R[:, 3]) * 1.0 - z * .16
        rr = self._rad(z) * (1.02 + .55 * R[:, 4] ** 2)
        sz = (.007 + .034 * R[:, 5] ** 6) * S.smooth(-z, .22, .8) * (1 - S.smooth(-z, 22, 26))
        ys = self._ys(z)
        P = np.stack([rr * np.cos(a) * .72, rr * np.sin(a) * ys, z + .3 * np.sin(a * 2 + R[:, 1] * 9)], -1)
        T = np.stack([-np.sin(a) * .72, np.cos(a) * 1.55, 0 * a], -1) * -1
        st = 1 + 1.4 * (self.ds @ np.array([1., 0, 0]))
        return (P[:, None] + self.ds[None] * sz[:, None, None] + T[:, None] * ((self.ds[:, 0] * 1.5)[None, :, None] * sz[:, None, None])).reshape(-1, 3)

    def _dripv(self, t):
        R = self.wr
        k = np.repeat(np.arange(self.strands), 14)
        u = -.88 + 1.72 * ((k * .6180) % 1)
        sd = np.where(k % 2, 1., -1.)
        x, y, z = H(u, np.full(len(u), .03 + .30 * ((k * .377) % 1)), .02)
        age = (R[:, 0] + t * (.75 + .3 * ((k * .29) % 1))) % 1
        P = np.stack([sd * x + .05 * (R[:, 1] - .5), y + .06 * (R[:, 2] - .5) - .3 * age ** 2, z - 3.4 * age ** 2], -1)
        s_ = (.005 + .011 * R[:, 3] ** 3) * S.smooth(age, 0, .06) * (1 - S.smooth(age, .75, 1))
        return (P[:, None] + self.ds[None] * s_[:, None, None] * np.stack([np.ones(len(u)), np.ones(len(u)), 1 + 4.5 * age], -1)[:, None]).reshape(-1, 3)

    # ------------------------------------------------ 每格
    def ship_mat(self, t):
        w = TAU * .24 * t
        return Matrix.Translation((.22 * math.sin(w * .8), 0, .42 * math.sin(w))) @ Matrix.Rotation(.10 + .095 * math.sin(w - .9), 4, "X") @ Matrix.Rotation(.115 * math.sin(w * .8 + .6), 4, "Y") @ Matrix.Rotation(.05 * math.sin(w * .5), 4, "Z")

    def update(self, t):
        from mathutils import Quaternion
        self.s.matrix_basis = self.ship_mat(t)
        G = self._sailv(t)
        setco(self.sail, G)
        G = G.reshape(self.sn, self.sm, 3)
        tv = B.Bathysphere._tv
        for k, o in enumerate(self.brail):
            j = int(round((k + 1) / 10 * (self.sm - 1)))
            setco(o, tv(G[:, j] + [0, .030, 0], .013, 6))
        for o, P, r_ in zip(self.edge, (G[:, 0], G[:, -1], G[-1]), (.016,) * 3):
            setco(o, tv(P, r_, 6))
        for k, o in enumerate(self.sheet):                                                                               # 帆腳索：帆角 → 舷緣；中間微微鬆、會抖
            sd = -1 if k % 2 else 1
            a = G[-1, 0 if sd < 0 else -1]
            b = np.array(H(-.66 if k < 2 else .66, .97, -.10)) * [sd, 1, 1]
            q = np.linspace(0, 1, 30)[:, None]
            setco(o, tv(a * (1 - q) + b * q + np.array([.10 * sd, .0, -.22]) * np.sin(math.pi * q) + np.array([.03, .02, 0]) * np.sin(TAU * q) * math.sin(t * 6 + k), .015, 6))
        setco(self.pen, self._penv(t))
        p = t * self.row
        for o, sd, u in self.oar:                                                                                        # 划槳：入「水」慢拉、抬起快回；前後相鄰差一點點
            f = TAU * (p - .012 * (u * 10))
            f = f + .32 * math.sin(f)
            sw, li = .46 * math.cos(f), -.20 - .13 * math.sin(f + .15)
            d = Vector((sd * math.cos(li) * math.cos(sw), math.cos(li) * math.sin(sw), math.sin(li)))
            fe = .55 * (1 + math.sin(f - .1)) * .5
            o.rotation_quaternion = d.to_track_quat("Y", "Z") @ Quaternion((0, 1, 0), sd * (.15 + 1.2 * (1 - fe)))
        for q, (e, sd, i) in enumerate(self.men):
            f = TAU * (p - .012 * (-.56 + 1.12 * i / 12) * 10)
            f = f + .32 * math.sin(f)
            j_ = self.jit[q]
            e.rotation_euler = (.27 * (1 + .18 * j_[2]) * math.cos(f - .10 + .16 * j_[0]) - .02, .05 * j_[1], .07 * j_[2] + .05 * math.sin(f + j_[0]))                              # 握把往船尾推時身體往前（船尾）傾
        G = []
        for (e, sd, i), (o, sd2, u) in zip(self.men, self.oar):
            Mm = Matrix.Translation(e.location) @ e.rotation_euler.to_matrix().to_4x4()
            d = o.rotation_quaternion @ Vector((0, 1, 0))
            for g in (-1, 1):
                sh = Mm @ Vector((g * .235, -.075, .665))
                hd = o.location - d * (1.02 if g * sd < 0 else .86)
                el, w = C.ik(sh, hd, .30, .30, (g * .6, .25, -.8))
                P = B.spline([sh, sh.lerp(el, .55), el, el.lerp(hd, .5), hd, hd + (hd - el).normalized() * .055 + Vector((0, 0, .02))], self.asg)
                R_ = np.interp(np.linspace(0, 1, self.asg), [0, .25, .42, .55, .74, .86, .95, 1.], [.052, .047, .040, .041, .029, .040, .042, .020])
                G.append(P[:, None] + (B.Bathysphere._tv(P, 1., self.ask).reshape(self.asg, self.ask, 3) - P[:, None]) * R_[:, None, None])
        setco(self.arms, np.concatenate(G).reshape(-1, 3))
        self.helm.rotation_euler = (.03 * math.sin(t), .03 * math.sin(t * 1.3), .35 + .1 * math.sin(t * .6))
        for q, sd in self.st:
            q.rotation_euler = (-.42 + .03 * math.sin(t * 1.1), sd * -.10, .16 * math.sin(t * .8))
        if hasattr(self, "sp"):
            for c in self.clock:
                c.outputs[0].default_value = t
            Ms = self.s.matrix_basis
            iv = Ms.inverted()
            for o, V, A, Z, i in self.wat:
                setco(o, self._waterv(V, A, Z, i, t, iv, Ms))
            setco(self.drops, self._dropv(t))
            setco(self.drip, self._dripv(t))
            for e, tl, R in self.fish:
                z = -2.6 - 7.5 * ((R[0] - t * .035) % 1)
                a = TAU * R[1] - t * (1.1 + .5 * R[2])
                rr = float(self._rad(z)) * (1.10 + .28 * R[3])
                e.location = (rr * math.cos(a) * .72, rr * math.sin(a) * float(self._ys(z)), z + .25 * math.sin(t * 2 + 9 * R[0]))
                d = Vector((math.sin(a) * .72, -math.cos(a) * 1.55, .25 + .35 * math.cos(t * 2 + 9 * R[0]))).normalized()
                e.rotation_quaternion = d.to_track_quat("Y", "Z")
                tl.rotation_euler.z = .45 * math.sin(t * 13 + 9 * R[2])


def ring_(e, y, r, w=.02, r2=None):
    """小圈：沿 e 的 +Y。"""
    r2 = r2 or r + .006
    return B.Bathysphere._ring(e, [(y - w / 2, r), (y - w / 2, r2), (y + w / 2, r2), (y + w / 2, r)], S.simple("ring", (.05, .05, .05), .5), 40)


VIEWS = {"GreekShip": [((20.5, 18.5, 2.6), (0, .4, .4), 30), ((7.4, 14.6, 2.6), (.3, 7.0, 1.15), 36), ((-9.5, -11.5, 8.2), (.2, -.5, 1.5), 32), ((6.6, -1.6, 3.6), (0, 1.2, 1.1), 30)]}
MVIEW = {"GreekShip": ((20.5, 15.5, 1.2), (0, .4, .6), 30)}

if __name__ == "__main__" and "--" in sys.argv:
    V_.VIEWS.update(VIEWS)
    V_.MVIEW.update(MVIEW)
    V_.SUN["GreekShip"], V_.SUNE["GreekShip"], V_.FILL["GreekShip"], V_.STRIP["GreekShip"] = (.80, .30, .50), 4.4, 2600, 700
    V_.DRIFT["GreekShip"] = (0, 0, 0)
    V_.EARTH["GreekShip"] = ((-150, -150, -95), 92)
    V_.MOON["GreekShip"] = ((-120, 100, 52), 20)
    V_.GreekShip = GreekShip
    av = sys.argv[sys.argv.index("--") + 1:]
    V_._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
