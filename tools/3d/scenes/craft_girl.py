"""「巨人有多高」：Glumdalclitch，九歲，40 呎＝12.19 m（《格列佛遊記》第二部，1726；2026-12-28）。
    import craft_girl as L; a = L.Girl(); a.update(t)      # +Y 前進；根部縮放 8.71，所以外面是公尺；地面以 a.speed*a.K 往 −Y 捲
試片：blender -b --factory-startup -noaudio -P craft_girl.py -- Girl 輸出資料夾 [check|still|motion] [寬]

原文：九歲、「不到四十呎高，以年紀來說算小」、會裁衣服、把格列佛當娃娃照顧。田裡的麥子至少四十呎高。衣服照 1720 年代鄉下女孩：亞麻襯衣、束帶背心、長裙、圍裙、軟帽。
左手掌上站著格列佛（真人 1.8 m）——畫面自己就有尺。裙子每格重算：垂墜褶＋被晚一拍的大腿推開＋下襬甩。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_micro as M  # noqa: E402
import craft_people as P  # noqa: E402

TAU, V3, ss, nss, flesh, obj, ball = C.TAU, Vector, G.ss, G.nss, G.flesh, G.obj, G.ball
q_ = .757                                                                 # 腿和腳是 Micromegas 的 .757 倍
Loft = M.Loft


def hair_mat(name, col):
    """頭髮：沿直向拉長的細雜訊當髮絲，深淺和反光都跟著走。"""
    k = G.Nodes(name)
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    f, b = k.noise(oc, 420, 3, .6, (1, 1, .06)), k.noise(oc, 30, 4)
    c = k.mix(k.rng(f, .35, .65), tuple(x * .42 for x in col), tuple(min(1, x * 1.35) for x in col))
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(b, .4, .7, 0, .4), c, tuple(x * .6 for x in col)))
    k.put(k.b.inputs["Roughness"], k.rng(f, .3, .7, .36, .62))
    k.put(k.b.inputs["Normal"], k.bump(f, .75, .0016))
    return k.m


class Girl(M.Micro):
    K = 12.19 / 1.40 * 12.19 / 11.81
    speed, freq, duty = .42, .46, .61
    near, clip = .2, 4000
    HIP, L1, L2 = .950 * q_, .455 * q_, .455 * q_
    SH, A1, A2 = (.118, -.008, 1.050), .200, .180
    ANK, HEEL, BALL = M.Micro.ANK * q_, M.Micro.HEEL * q_, M.Micro.BALL * q_
    t0, dt, tstill = 2.0, .24, 3.20

    def __init__(self, parent=None):
        e = self.root = P.empty("girl", parent)
        e.scale = (self.K,) * 3
        self.stretch = 0.
        cl = M.cloth
        self.M = dict(skin=M.face_skin(), linen=cl("g_linen", (.66, .63, .56), None, None, .75, .3, weave=420., dark=.62), skirt=cl("g_skirt", (.050, .115, .230), (.075, .155, .290), None, .85, .35, weave=330., dark=.70), stays=cl("g_stays", (.300, .050, .038), (.380, .075, .050), None, .65, .25),
                      apron=cl("g_apron", (.68, .64, .55), None, None, .8, .3, weave=330., dark=.65), hose=cl("g_hose", (.50, .46, .40), None, None, .7, .3), shoe=C.paint("g_shoe", (.085, .042, .022), .45, coat=.2, scale=18), red=C.paint("g_heel", (.10, .055, .03), .5, scale=18), silver=C.paint("g_buckle", (.70, .66, .55), .3, 1., scale=30),
                      hair=hair_mat("g_hair", (.330, .165, .060)), rib=G.flat("g_ribbon", (.42, .035, .045), .45, .5), cord=G.flat("g_cord", (.60, .52, .36), .7))
        b = next(n for n in self.M["skin"].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Subsurface Weight"].default_value = .28
        for n in self.M["skin"].node_tree.nodes:                                                  # 小孩的膚色亮一點
            if n.type == "MIX":
                for q in n.inputs:
                    if q.type == "RGBA" and not q.is_linked and q.default_value[0] > .25:
                        q.default_value = (min(1, q.default_value[0] * 1.32), min(1, q.default_value[1] * 1.42), min(1, q.default_value[2] * 1.50), 1)
        self.sleeve, self.ruff, self.shoes, self.calf = {}, {}, {}, {}
        for s in (-1, 1):
            self.sleeve[s] = Loft("sleeve", 90, 60, self.M["linen"], e, L=.42, W=.30)
            self.ruff[s] = Loft("ruff", 9, 96, self.M["linen"], e, L=.05, W=.3, thick=.002)
            self.shoes[s] = self.shoe(s)
            self.calf[s] = Loft("hose", 60, 40, self.M["hose"], e, L=.4, W=.3)
        self.hands = {1: P.hand(1, self.M["skin"], e, (.28, .42, .30)), -1: P.hand(-1, self.M["skin"], e, (.10, .16, .16), 1.25, -.004)}
        self.skirt = Loft("skirt", 120, 300, self.M["skirt"], e, L=.75, W=1.6, thick=.004)
        self.under = Loft("petticoat", 26, 220, self.M["linen"], e, L=.2, W=1.4, thick=.003)
        self.apron = Loft("apron", 100, 110, self.M["apron"], e, False, L=.6, W=.5, thick=.003)
        self.chest = P.empty("g_chest", e)
        self.head = P.empty("g_head", e)
        self.torso_static()
        self.head_static()
        self.gulliver()
        self.lag = C.Follow(lambda t: math.sin(TAU * (t * self.freq - .06)), hz=1.0, damp=.28, warm=3.)
        self.braid_f = C.Follow(lambda t: math.sin(TAU * (t * self.freq - .02)), hz=1.15, damp=.20, warm=3.)
        self.braid_b = C.Follow(lambda t: math.cos(2 * TAU * (t * self.freq - .02)), hz=1.15, damp=.25, warm=3.)

    # ---------------- 不變形的零件（胸口座標＝站直時的座標）
    TOR = [(1.105, .056, .054, -.014), (1.085, .086, .062, -.012), (1.060, .112, .072, -.008), (1.02, .118, .082, -.002), (.96, .114, .086, .002), (.90, .106, .082, .004), (.85, .100, .080, .004), (.80, .106, .086, .002)]

    def prof(self, z):
        z_, w, d, c = (np.array(v) for v in zip(*self.TOR[::-1]))
        return np.interp(z, z_, w), np.interp(z, z_, d), np.interp(z, z_, c)

    def torso_static(self):
        ch, Mt = self.chest, self.M
        P.give(flesh([(0, -.012, 1.04), (0, -.014, 1.095), (0, -.006, 1.150), (0, .004, 1.20)], [.070, .043, .040, .040], [.052, .042, .040, .042], 36), Mt["skin"], ch)
        for o in (ch.children[-1],):
            for n in ("lip", "blush", "brow", "beard"):
                P.attr(o, n, np.zeros(len(o.data.vertices)))
            P.attr(o, "rest", C.arrays(o)[0], "FLOAT_VECTOR")

        def surf(a, z, r, ex=2.3):
            w, d, c = self.prof(z)
            s, k = np.sin(a), np.cos(a)
            return np.stack([np.sign(s) * np.abs(s) ** (2 / ex) * (w + r), np.sign(k) * np.abs(k) ** (2 / ex) * (d + r) + c, z], -1)
        self.surf = surf
        L = Loft("shift", 60, 160, Mt["linen"], ch, L=.3, W=.8)                                    # 襯衣：領口抽細褶
        a = L.v * TAU
        z = 1.104 - .250 * L.u
        f = np.abs(np.sin(a * 22 + 2 * np.sin(a * 3))) ** .7 * nss(L.u, .5, .02)
        L.set(surf(a, z, .004 + .006 * f + .004 * np.exp(-((L.u - .05) / .03) ** 2)), (1 - f) * nss(L.u, .45, .05) * .7)
        L = Loft("neckfrill", 8, 200, Mt["linen"], ch, L=.03, W=.4, thick=.0015)
        a = L.v * TAU
        r = .004 + .016 * L.u + .006 * L.u * np.sin(a * 26)
        L.set(surf(a, 1.100 + .012 * np.sin(L.u * 2), r))
        L = Loft("bodice", 70, 200, Mt["stays"], ch, L=.3, W=.8, thick=.004)                       # 束帶背心：直條骨架線、前面開口
        a = (L.v - .5) * TAU
        top = 1.012 + .035 * nss(np.abs(a), .9, 2.4) - .012 * np.exp(-(a / .5) ** 2)
        bot = .822 - .030 * np.exp(-(a / .35) ** 2)
        z = top + (bot - top) * L.u
        bone = np.abs(np.sin(a * 17)) ** .35
        L.set(surf(a, z, .0085 + .0028 * bone + .003 * np.exp(-((L.u - .015) / .02) ** 2)), 1 - bone)
        for s in (-1, 1):                                                                         # 肩帶
            pts = []
            for q in np.linspace(0, 1, 9):
                aa, zz = s * (.62 + 1.75 * q), 1.005 + .098 * math.sin(math.pi * q) ** .6
                p = surf(np.array(aa), np.array(min(zz, 1.074)), .012)
                pts.append((s * (.082 + .004 * math.sin(math.pi * q)), float(p[1]) * (1 if q in (0, 1) else 1), zz))
            P.give(flesh(pts, [.013] * 9, [.0035] * 9, 14, 4), Mt["stays"], ch)
        T = []                                                                                    # 前面交叉的束帶和孔
        for i in range(8):
            z0, z1 = 1.000 - .021 * i, 1.000 - .021 * (i + 1)
            for s in (-1, 1):
                q = [surf(np.array(s * x * .24), np.array(z0 + (z1 - z0) * (1 - (x + 1) / 2)), .0165 + .002 * (s > 0)) for x in np.linspace(1, -1, 7)]
                T.append(flesh(q, [.0021] * 7, [.0021] * 7, 8, 2))
        P.give(P.join(T), Mt["cord"], ch)
        C.rivets("eyelets", [(tuple(surf(np.array(s * .25), np.array(1.000 - .021 * i), .0135)), (s * .2, 1, 0)) for i in range(9) for s in (-1, 1)], .0042, Mt["silver"], ch)
        L = Loft("band", 8, 140, Mt["apron"], ch, L=.04, W=.7, thick=.002)
        a = L.v * TAU
        L.set(surf(a, .842 - .024 * L.u, .017 + .003 * np.sin(np.pi * L.u)))
        for s in (-1, 1):                                                                         # 背後的蝴蝶結
            y = -.105
            P.give(flesh([(0, y, .83), (s * .030, y - .018, .850), (s * .062, y - .020, .842), (s * .058, y - .014, .815), (s * .026, y - .008, .822), (0, y, .83)], [.004, .013, .016, .014, .010, .004], [.003] * 6, 12, 5), Mt["apron"], ch)
            P.give(flesh([(0, y, .83), (s * .018, y - .012, .76), (s * .030, y - .020, .66), (s * .036, y - .018, .56)], [.006, .013, .015, .016], [.0025] * 4, 12, 5), Mt["apron"], ch)

    def head_static(self):
        e, Mt = self.head, self.M
        P.face("child", Mt["skin"], e, False, .0024, False)
        self.eyes, self.lids = P.live_eyes("child", Mt["skin"], e, (.115, .235, .150), (.0315, .0705, .1065))
        rng = np.random.default_rng(7)
        H = []
        for s in (-1, 1):                                                                         # 中分往兩側梳、進帽子
            for i in range(120):
                f = i / 119
                y0 = .074 - .050 * f
                z0 = .2015 - 3.2 * max(0, y0 - .015) ** 2 * 3.0
                j = rng.normal(0, 1, 3) * .0012
                Q = [(s * (.001 + .0800 * math.sin(th) * (1 + .05 * math.sin(3 * th))) + j[0], y0 - .055 * q ** 1.3 + j[1], .108 + (z0 - .108) * (math.cos(th) if th < 1.571 else .5 * math.cos(th)) + .003) for q in np.linspace(0, 1, 9) for th in (q * 1.85,)]
                r = rng.uniform(.0019, .0031)
                H.append(flesh(Q, [r] * 8 + [r * .5], [r] * 8 + [r * .5], 6, 3))
        for i in range(120):                                                                      # 額前和鬢邊的細髮
            s = rng.choice((-1, 1))
            x = rng.uniform(.010, .062)
            j = rng.normal(0, .0016, 3)
            l_ = rng.uniform(.6, 1.15)
            H.append(flesh([(s * x * .45, .070 - x * .22, .193 - x * .10), (s * x * .80 + j[0], .087 - x * .30, .184 - x * .26 + j[2]), (s * (x + .008 * l_) + j[1], .0875 - x * .42, .184 - x * .40 - .013 * l_), (s * (x + .018 * l_), .080 - x * .46, .184 - x * .55 - .022 * l_)], [.0012, .0013, .0011, .0003], [.0012, .0013, .0011, .0003], 5, 4))
        P.give(P.join(H, "hair"), Mt["hair"], e)
        P.give(ball((0, -.013, .118), (.0775, .0900, .0830), 36), Mt["hair"], e)
        self.braid = {}
        for s in (-1, 1):
            b = self.braid[s] = P.empty("braid", e, (s * .076, -.030, .055))
            S_, n = [], 64
            for k in range(3):
                Q = []
                for i in range(n):
                    q = i / (n - 1)
                    ph = q * TAU * 4.2 + k * TAU / 3
                    w = .0150 * (1 - .35 * q) * (.4 + .6 * min(1, q * 8))
                    Q.append((s * (.012 * q) + w * math.sin(ph), .55 * w * math.sin(2 * ph) + .022 * math.sin(q * 2.2), -.285 * q))
                r = [(.0112 * (1 - .35 * q) * (.55 + .45 * min(1, q * 6))) for q in np.linspace(0, 1, n)]
                S_.append(flesh(Q, r, r, 9, 1))
            for i in range(16):
                a = rng.uniform(0, TAU)
                S_.append(flesh([(s * .012, .020, -.283), (s * .012 + .008 * math.cos(a), .020 + .008 * math.sin(a), -.312), (s * .012 + .005 * math.cos(a), .020 + .005 * math.sin(a), -.340)], [.004, .0034, .0008], [.004, .0034, .0008], 6, 3))
            P.give(P.join(S_), Mt["hair"], b)
            for d in (-1, 1):
                P.give(flesh([(s * .012, .030, -.282), (s * .012 + d * .020, .038, -.268), (s * .012 + d * .036, .034, -.278), (s * .012 + d * .020, .032, -.292), (s * .012, .030, -.284)], [.004, .008, .010, .008, .004], [.002] * 5, 10, 4), Mt["rib"], b)
            P.give(flesh([(s * .012 + .0125 * math.cos(a), .020 + .0125 * math.sin(a), -.283) for a in np.linspace(0, TAU, 15)], [.0045] * 15, [.0045] * 15, 8, 1), Mt["rib"], b)
        # 軟帽：蓋住後半個頭，邊上一圈荷葉邊
        def dome(ph, th, r):
            return np.stack([(.088 + r) * np.sin(ph) * np.cos(th), .024 - (.124 + r) * np.sin(th) + .030 * np.cos(ph) * np.cos(th), .112 + (.100 + r) * np.cos(ph) * np.cos(th) - .010 * np.sin(th)], -1)
        L = Loft("cap", 46, 170, Mt["linen"], e, False, L=.2, W=.5, thick=.0022)
        ph = (L.v * 2 - 1) * 2.02
        f = np.abs(np.sin(ph * 17 + np.sin(ph * 4))) ** .6
        g = np.exp(-((L.u - .10) / .16) ** 2)
        L.set(dome(ph, L.u * 1.57, .006 + .010 * np.sin(np.pi * np.clip(L.u * 1.1, 0, 1)) + .005 * f * g), (1 - f) * g * .7)
        L = Loft("capfrill", 9, 300, Mt["linen"], e, False, L=.04, W=.6, thick=.0014)
        ph = (L.v * 2 - 1) * 2.04
        r = .005 + .020 * L.u + .0055 * L.u * np.sin(ph * 34)
        Q = dome(ph, 0 * ph, r)
        Q[..., 1] += .017 * L.u + .004 * L.u * np.cos(ph * 34)
        L.set(Q)
        P.give(flesh([dome(np.array(q), np.array(.05), .019) for q in np.linspace(-2.02, 2.02, 40)], [.0034] * 40, [.0050] * 40, 8, 1), Mt["rib"], e)

    def gulliver(self):
        """掌心上的真人（1.8 m，跟她的手差不多大）：藍外套、三角帽，揮手。"""
        g = self.gul = P.empty("gulliver", self.root)
        k = 1 / self.K
        coat, skn, wh, dk = G.flat("gv_coat", (.250, .115, .045), .7, .3), G.flat("gv_skin", (.50, .28, .19), .5), G.flat("gv_white", (.70, .67, .60), .8), G.flat("gv_dark", (.030, .026, .024), .6)
        body = P.empty("gv", g)
        body.scale = (k,) * 3
        for s in (-1, 1):
            P.give(flesh([(s * .09, 0, .52), (s * .11, .01, .30), (s * .12, 0, .10)], [.062, .058, .040], [.066, .064, .044], 16), wh, body)
            P.give(flesh([(s * .12, -.05, .04), (s * .125, .05, .045), (s * .13, .16, .03)], [.042, .048, .036], [.040, .044, .028], 14), dk, body)
            P.give(flesh([(s * .085, 0, .92), (s * .09, .01, .70), (s * .095, .005, .50)], [.095, .085, .070], [.10, .088, .072], 18), dk, body)
        sk = []
        m = 40
        for i, (z, r, fl) in enumerate(((1.46, .165, 0), (1.30, .205, 0), (1.10, .180, 0), (.98, .185, .01), (.75, .235, .03), (.52, .285, .05))):
            sk += [((r + fl * (.6 * math.sin(11 * a + z * 2) + .5 * math.sin(5 * a + 1))) * math.sin(a), (r * .68 + fl * (.6 * math.sin(11 * a + z * 2) + .5 * math.sin(5 * a + 1))) * math.cos(a) - .01, z) for a in np.linspace(.35 + (.25 if z < .8 else 0), TAU - .35 - (.25 if z < .8 else 0), m)]
        P.give(obj("gcoat", sk, [(i * m + j, i * m + j + 1, i * m + m + 1 + j, i * m + m + j) for i in range(5) for j in range(m - 1)]), coat, body)
        body.children[-1].modifiers.new("s", "SOLIDIFY").thickness = .02
        P.give(flesh([(0, 0, .88), (0, .01, 1.1), (0, .01, 1.32), (0, 0, 1.48)], [.150, .145, .165, .09], [.11, .105, .115, .08], 24), wh, body)
        for i in range(7):
            P.give(ball((.0, .128, .96 + .07 * i), (.014, .008, .014), 10), dk, body)
        self.garm = {}
        for s in (-1, 1):
            a = self.garm[s] = P.empty("garm", body, (s * .185, 0, 1.40))
            P.give(flesh([(0, 0, .02), (0, 0, -.14), (0, .01, -.30), (0, .06, -.52)], [.066, .060, .052, .060], [.070, .062, .054, .062], 16), coat, a)
            hd = P.hand(s, skn, a, (.12, .18, .12) if s > 0 else (.4, .5, .3), 1.2, 0., .004)
            hd.location, hd.rotation_euler = (0, .062, -.545), (.10, 0, 0)
            P.give(flesh([(0, .035, -.38), (0, .055, -.49)], [.072, .080], [.074, .082], 20), coat, a)          # 大翻袖
            P.give(flesh([(0, .056, -.49), (0, .064, -.545)], [.045, .062], [.045, .060], 20), wh, a)
        h = self.ghead = P.empty("ghead", body, (0, 0, 1.50))
        hf = P.empty("gface", h, (0, .0, .035))
        fs = M.face_skin()
        P.face("god", fs, hf, False, .0042)
        P.live_eyes("god", fs, hf, (.10, .17, .24))
        for s in (-1, 1):                                                                         # 兩鬢的捲髮、後面束起
            for j in range(3):
                P.give(flesh([(s * .078, -.045, .135 - .024 * j), (s * .094, -.020, .135 - .024 * j), (s * .088, .008, .132 - .024 * j)], [.012, .015, .010], [.011, .013, .010], 12), G.flat("gv_curl", (.10, .055, .028), .6), h)
        P.give(flesh([(0, -.11, .12), (0, -.13, .05), (0, -.12, -.06)], [.022, .020, .010], [.020, .018, .010], 12), dk, h)
        P.give(ball((0, -.03, .15), (.088, .090, .10), 20), G.flat("gv_hair", (.10, .055, .028), .6), h)
        V = []
        for r0 in (.085, .20):
            for j in range(48):
                a = TAU * j / 48
                c = .5 + .5 * math.cos(3 * (a - math.pi / 2))
                r = r0 if r0 < .1 else .145 + .065 * c
                V.append((r * math.cos(a), r * math.sin(a) - .005, .215 + (0 if r0 < .1 else .085 * (1 - c))))
        P.give(obj("ghat", V, [(j, (j + 1) % 48, 48 + (j + 1) % 48, 48 + j) for j in range(48)]), dk, h)
        h.children[-1].modifiers.new("s", "SOLIDIFY").thickness = .012
        P.give(flesh([(0, -.005, .21), (0, -.005, .27), (0, -.005, .31)], [.086, .084, .05], [.092, .09, .055], 24), dk, h)

    # ---------------- 動作
    def foot(self, s, t):
        p = (t * self.freq - self.PH[s]) % 1
        y, z, on = C.foot(p, self.duty, self.speed, self.freq, .052, .026)
        q = p - 1 if p > .8 else p
        a = .34 * (1 - ss(q, -.03, .10)) * ss(q, -.20, -.04) - .98 * ss(p, .36, .625) * (1 - ss(p, .625, .84))
        b = nss(np.array(a), -.02, .02)
        R = Matrix.Rotation(a, 3, "X")
        o = V3((s * .058, y, z))
        heel, bp = o + self.HEEL + R @ (self.ANK - self.HEEL), o + self.BALL + R @ (self.ANK - self.BALL)
        return bp.lerp(heel, float(b)), a

    def look(self, t):
        """看格列佛（1）↔ 看前面（0）：慢慢換，停久一點。"""
        c = (t % 5.6) / 5.6
        return ss(c, .06, .24) * (1 - ss(c, .66, .84))

    def bodypose(self, t):
        w = TAU * self.freq * t
        D = dict(pel=V3((.022 * math.sin(w - TAU * .02), 0, self.HIP + .019 * math.cos(2 * w - TAU * .60) - .015)), pyaw=.18 * math.cos(w - .25), proll=.075 * math.sin(w - .1), cyaw=-.17 * math.cos(w - .55), croll=-.035 * math.sin(w - .4), lean=-.045 + .020 * math.cos(2 * w - .8))
        k = self.look(t)
        D["hyaw"] = .30 * k - .10 * (1 - k) + .05 * math.sin(w)
        D["hpit"] = -.22 * k + .02 * (1 - k) + .022 * math.cos(2 * w - 1.6)
        D["hrol"] = .10 * k + .035 * math.sin(w - .6)
        return D

    def rig(self, t):
        D, J = self.bodypose(t), {}
        Rp = Matrix.Rotation(D["pyaw"], 3, "Z") @ Matrix.Rotation(D["proll"], 3, "Y")
        Rc = Matrix.Rotation(D["cyaw"], 3, "Z") @ Matrix.Rotation(D["croll"], 3, "Y") @ Matrix.Rotation(D["lean"], 3, "X")
        J["Rp"], J["Rc"], J["pel"] = Rp, Rc, D["pel"]
        base = J["base"] = D["pel"] + V3((0, 0, .10))
        up = J["up"] = lambda v: base + Rc @ (V3(v) - V3((0, 0, self.HIP + .10)))
        for s in (-1, 1):
            H = D["pel"] + Rp @ V3((s * .064, 0, 0))
            A, a = self.foot(s, t)
            K, _, r = G.ik2(H, A, self.L1, self.L2, V3((s * .08, 1, 0)))
            self.stretch = max(self.stretch, r)
            J["leg", s] = (H, K, A, a)
        w = TAU * self.freq * t
        S = up((self.SH[0], self.SH[1], self.SH[2]))                                               # 右手：自然擺、手肘晚半拍
        q = w - math.pi
        sw, el = -.62 * math.cos(q - .18) - .02, .34 + .34 * (.5 - .5 * math.cos(q - .85))
        d1, d2 = Rc @ V3((.26, math.sin(sw), -math.cos(sw))).normalized(), Rc @ V3((.12, math.sin(sw + el), -math.cos(sw + el))).normalized()
        E = S + d1 * self.A1
        J["arm", 1] = (S, E, E + d2 * self.A2, d2)
        S = up((-self.SH[0], self.SH[1], self.SH[2]))                                              # 左手：托著格列佛，手穩、身體在動
        tg = D["pel"].lerp(V3((0, 0, self.HIP)), .72) + V3((-.115, .212, .245)) + V3((0, 0, .006 * math.cos(2 * w - 1.9)))
        E, W, _ = G.ik2(S, tg, self.A1, self.A2, V3((-1., -.45, -.75)))
        J["arm", -1] = (S, E, W, (W - E).normalized())
        n0 = up((0, -.012, 1.135))
        J["head"] = (n0 + Rc @ V3((0, .008, .030)), Matrix.Rotation(D["hyaw"], 3, "Z") @ Matrix.Rotation(D["hpit"], 3, "X") @ Matrix.Rotation(D["hrol"], 3, "Y"))
        return J

    def skirt_at(self, a, z, r, J, Js, t):
        """裙面上的點：a 繞身體、z 靜止高度、r 往外。晚一拍的腿推開、下襬左右前後甩。"""
        sk = np.clip((.845 - z) / .665, 0, 1.05)
        w, d = np.interp(sk, [0, .10, .30, .65, 1.05], [.100, .124, .152, .186, .218]), np.interp(sk, [0, .10, .30, .65, 1.05], [.082, .102, .126, .156, .186])
        x, y = np.sin(a) * (w + r), np.cos(a) * (d + r) + .002
        b0, Rn = np.array(J["pel"]), np.array(J["Rp"])
        k = nss(sk, .9, .1)[..., None]
        P0 = np.stack([x, y, z - self.HIP], -1)
        P_ = P0 @ Rn.T * k + (P0 @ np.array(Matrix.Rotation(self.bodypose(t - .22)["pyaw"] * .8, 3, "Z")).T) * (1 - k) + b0
        m = nss(sk, .06, .30)
        P_ = self.push(P_, Js[0], .070, m, a)
        P_ = self.push(P_, Js[1], .060, m, a)
        lg = self.lag(t)
        wv = sk ** 1.7
        P_[..., 0] += .088 * wv * lg + .010 * wv * np.sin(TAU * self.freq * t * 2 + a * 3 - 2 * sk)
        P_[..., 1] += -.022 * wv + .044 * wv * np.sin(TAU * 2 * self.freq * t - 2.2 * sk + np.cos(a))
        P_[..., 2] += .010 * wv * np.cos(TAU * 2 * self.freq * t - 1.2 + 2 * np.sin(a))
        P_ = self.push(P_, J, .066, m, a)                                                         # 最後再用「現在」的腿保證不穿
        P_[..., 0] += np.sin(a) * r * .75 * m
        P_[..., 1] += np.cos(a) * r * .75 * m
        return P_

    def push(self, P_, J, r, mask, a):
        """裙面不能落在腿後面：沿裙面自己的朝向 n 看，要在腿的前緣之外（支撐函數）。
        用「離腿中心多遠就往外推」會把已經在腿後面的布往後推，腿整條穿出來（第一版）。"""
        n = np.stack([np.sin(a), np.cos(a)], -1)
        for s in (-1, 1):
            H, K, A = (np.array(v) for v in J["leg", s][:3])
            z = P_[..., 2]
            f = [np.interp(z, [A[2], max(K[2], A[2] + .02), max(H[2], A[2] + .04)], [A[q], K[q], H[q]]) for q in (0, 1)]
            rr = np.interp(z, [A[2], max(K[2], A[2] + .02), max(H[2], A[2] + .04)], [r * .72, r * .86, r])
            d = P_[..., :2] - np.stack(f, -1)
            sd, lt = np.einsum("...i,...i", d, n), d[..., 0] * n[..., 1] - d[..., 1] * n[..., 0]
            g = np.exp(-(lt / (1.25 * rr)) ** 2)
            need = np.log1p(np.exp(np.clip((rr * (1.7 * g - .7) - sd) / .010, -40, 40))) * .010
            P_[..., :2] += n * (need * mask)[..., None]
        return P_

    def update(self, t):
        J = self.rig(t)
        Js = (self.rig(t - .09), self.rig(t - .17))
        for s in (-1, 1):
            H, K, A, a = J["leg", s]
            p, T, q = M.path(H, K, A, 110, .12)
            i = 110 - 60
            kn = self.L1
            z = (q[i:] - kn) / self.L2
            r = np.interp(z, [-.2, .05, .16, .32, .5, .72, .9, 1.0], [.050, .040, .041, .043, .037, .028, .0245, .027]) * .92
            ca = lambda S_, an: .010 * np.maximum(0, -np.sin(an)) ** 2 * np.exp(-(((S_ - kn) / self.L2 - .30) / .17) ** 2) + .0014 * M.puff(S_ * 150 + np.sin(an * 2)) * np.exp(-(((S_ - kn) / self.L2 - .90) / .12) ** 2) * 2.2
            self.limb(self.calf[s], p[i:], T[i:], q[i:], r, (1, 0, 0), ca)
            R = Matrix.Rotation(a, 3, "X") @ Matrix.Rotation(-s * .10, 3, "Z")
            self.shoes[s].matrix_basis = Matrix.Translation(A - R @ self.ANK) @ R.to_4x4() @ Matrix.Scale(q_, 4)
            S, E, W, d2 = J["arm", s]
            Rc = J["Rc"]
            p, T, q = M.path(S + (S - E).normalized() * .020 + Rc @ V3((-s * .010, 0, .004)), E, W - d2 * .012, 90, .20)
            be = math.acos(max(-1, min(1, (E - S).normalized().dot(d2))))
            el, u = self.A1 + .020, q / q[-1]
            r = np.interp(u, [0, .02, .06, .14, .30, .50, .72, .88, .95, 1.], [.008, .028, .044, .055, .052, .043, .044, .043, .031, .0245])
            f = lambda S_, an: .0046 * M.puff(S_ * 50 + 3.0 * np.sin(an + s) + 1.7 * np.sin(2 * an + S_ * 9)) * (.55 + 2.0 * be * np.exp(-((S_ - el) / .055) ** 2)) * nss(S_, .015, .06) + .0040 * np.sin(an * 11 + 2 * np.sin(an * 2)) * (np.exp(-((S_ - q[-1]) / .055) ** 2) + np.exp(-((S_ - .03) / .035) ** 2))
            side = np.array(Rc @ V3((1, 0, 0)))
            self.limb(self.sleeve[s], p, T, q, r, side, f)
            dn, L = np.array(d2), self.ruff[s]
            zz = np.linspace(-.014, .022, L.n)
            self.limb(L, np.array(W) + dn * zz[:, None], np.repeat(dn[None], L.n, 0), zz, np.linspace(.0245, .041, L.n), side, lambda S_, an: .0062 * np.sin(an * 13 + 2 * np.sin(an)) * np.clip((S_ + .014) / .036, 0, 1))
            h = self.hands[s]
            if s > 0:
                Z = -d2
                Y = Rc @ V3((-.25, 1, .15))
                Y = (Y - Z * Y.dot(Z)).normalized()
                X = Y.cross(Z)
            else:                                                                                 # 手心朝上
                Z = -V3((.42, .90, .05)).normalized()
                X = V3((0, 0, 1)) - Z * Z.z
                X.normalize()
                Y = Z.cross(X)
            h.matrix_basis = Matrix.Translation(W) @ Matrix((X, Y, Z)).transposed().to_4x4() @ Matrix.Scale(.80, 4)
        # 裙子、襯裙、圍裙
        L = self.skirt
        a, z = L.v * TAU, .845 - .655 * L.u
        f = C.drop_folds(L.v, L.u, 27, 4, late=.35) if not hasattr(self, "_f") else self._f
        self._f = f
        g = nss(L.u, .0, .12) * (.014 + .046 * L.u)
        tuck = .0022 * np.sin(a * 60) * nss(L.u, .10, .02)
        band = .0045 * (np.exp(-((L.u - .90) / .006) ** 2) + np.exp(-((L.u - .93) / .006) ** 2))
        self.skP = self.skirt_at(a, z, f * g + tuck + band, J, Js, t)
        L.set(self.skP, (1 - f) * nss(L.u, .05, .4) * .95)
        L = self.under
        a, z = L.v * TAU, .275 - .105 * L.u
        w = .008 * np.sin(a * 30 + 2 * np.sin(a * 5)) * L.u - .010
        L.set(self.skirt_at(a, z, w, J, Js, t))
        L = self.apron
        v = L.v * 2 - 1
        a, z = v * (.62 + .22 * L.u), .838 - .520 * L.u
        ga = C.drop_folds(L.v, L.u, 9, 6, closed=False) if not hasattr(self, "_ga") else self._ga
        self._ga = ga
        rd = .010 + .026 * ga * (.35 + .65 * L.u) + np.interp(L.u, [0, .3, 1], [.006, .014, .026]) + .003 * np.exp(-((L.u - .955) / .006) ** 2)
        fi = np.clip(((.845 - z) / .655 * (self.skirt.n - 1)).round().astype(int), 0, self.skirt.n - 1)        # 圍裙蓋在裙褶上面：底下的褶多高就先墊多高
        sf = self._f * (.014 + .046 * self.skirt.u)
        w_ = (a / TAU % 1) * self.skirt.m
        i0 = w_.astype(int) % self.skirt.m
        rd = rd + np.maximum(sf[fi, i0], sf[fi, (i0 + 1) % self.skirt.m]) * nss(L.u, 0, .06)
        pk = np.exp(-(((np.abs(v) - .42) / .23) ** 8 + ((L.u - .44) / .15) ** 8)) * .0085                # 兩個口袋
        L.set(self.skirt_at(a, z, rd + pk, J, Js, t), (1 - ga) * nss(L.u, .02, .3) * .7)
        b, Rc = J["base"], J["Rc"]
        self.chest.matrix_basis = Matrix.Translation(b) @ Rc.to_4x4() @ Matrix.Translation((0, 0, -(self.HIP + .10)))
        n, R = J["head"]
        self.head.matrix_basis = Matrix.Translation(n) @ R.to_4x4()
        k = self.look(t)
        for e in self.eyes:
            e.rotation_euler = (-.16 * k - .02, 0, .26 * k + .10 * math.sin(.9 * t) * (1 - k))
        bl = sum(math.exp(-((t % 3.7 - x) / .060) ** 2) for x in (.9, 2.75, 2.98))
        for l_ in self.lids:
            l_.rotation_euler = (-.95 * bl - .05 * k, 0, 0)
        sw, sb = self.braid_f(t), self.braid_b(t)
        Ri = R.inverted()
        for s, o in self.braid.items():                                                           # 辮子：掛在頭上但垂直向下，晚半拍甩
            o.matrix_basis = Matrix.Translation(o.matrix_basis.translation) @ (Ri @ Matrix.Rotation(.20 * sw + s * .10, 3, "Y") @ Matrix.Rotation(.10 * sb - .16, 3, "X")).to_4x4()
        W = J["arm", -1][2]
        w = TAU * self.freq * t
        pz = W + V3((.42, .90, .0)).normalized() * .046 + V3((0, 0, .0165))
        self.gul.matrix_basis = Matrix.Translation(pz) @ Matrix.Rotation(-.55 + .15 * math.sin(.8 * t), 4, "Z") @ Matrix.Rotation(.05 * math.sin(2 * w - 1), 4, "X") @ Matrix.Rotation(.05 * math.sin(w - .5), 4, "Y")
        self.garm[1].rotation_euler = (0, -2.45 + .38 * math.sin(7.5 * t), 0)
        self.garm[-1].rotation_euler = (.25 + .12 * math.sin(2 * w), .28 + .10 * math.sin(2 * w + 1), 0)
        self.ghead.rotation_euler = (.24 * k, 0, .25 * math.sin(.7 * t))

    def hits(self, t):
        out, half = [], self.speed * self.duty / self.freq / 2
        for s in (-1, 1):
            n = math.floor(t * self.freq - self.PH[s])
            for j in range(3):
                age = t - (n - j + self.PH[s]) / self.freq
                out.append((age, (s * .058 * self.K, (.05 + half - self.speed * age) * self.K, 0.), .42))
        return sorted(x for x in out if x[0] < 3)

    def check(self):
        super().check()
        self.update(self.tstill)
        bpy.context.view_layer.update()
        z = max((o.matrix_world @ v.co).z for o in self.head.children if o.type == "MESH" for v in o.data.vertices)
        P_ = self.skP
        J = self.rig(self.tstill)
        a = self.skirt.v[0] * TAU
        d = 9
        for q in range(24):                                                                       # 整個步態週期：膝蓋和小腿中段離裙面多遠（負＝穿出去）
            tt = 2 + q / 24 / self.freq
            self.update(tt)
            J, S_ = self.rig(tt), self.skP
            for s in (-1, 1):
                for f in (0, .35, .6):
                    c = np.array(J["leg", s][1].lerp(J["leg", s][2], f))
                    row = int(np.abs(S_[..., 2].mean(1) - c[2]).argmin())
                    if row < 112:
                        e_ = S_[row, :, :2] - c[:2]
                        d = min(d, float((e_ @ (c[:2] - S_[row, :, :2].mean(0)) / (np.linalg.norm(c[:2] - S_[row, :, :2].mean(0)) + 1e-6)).max()))
        g = [(o.matrix_world @ v.co).z for o in self.gul.children_recursive if o.type == "MESH" for v in o.data.vertices]
        print("TRIS CHECK 頭頂 %.2f m（要 12.19 上下）｜腿前緣離裙面 %.3f（要 > .045）｜格列佛 %.2f m" % (z, d, max(g) - min(g)))


# ---------------------------------------------------------------- 場景：布羅丁奈格的麥田小路
def wheat(n, box, seed, h=(10.5, 13.2)):
    """四十呎高的麥子：莖、兩片葉、麥穗（一粒粒）和麥芒，全部一個網格。"""
    r = np.random.default_rng(seed)
    k = G.Nodes("m_wheat") if "m_wheat" not in bpy.data.materials else None
    if k:
        g, tn = k.attr("g"), k.attr("tone")
        k.put(k.b.inputs["Base Color"], k.mix(g, k.mix(tn, (.105, .105, .028), (.235, .185, .055)), k.mix(tn, (.44, .270, .080), (.66, .455, .165))))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .7, .25
        P.fogged(k, (.66, .62, .52), .0022)
    H = r.uniform(*h, n)
    b = np.stack([r.uniform(box[0], box[1], n), r.uniform(box[2], box[3], n), 0 * H], 1)
    a = r.uniform(0, TAU, n)
    ln = np.stack([np.cos(a), np.sin(a), 0 * a], 1) * (r.uniform(.4, 1.6, n))[:, None]
    at = lambda f: b + ln * f ** 2.2 + np.array([0, 0, 1.]) * (H * (f - .035 * f ** 6))[:, None]
    V, F, Gv, base = [], [], [], 0
    def quad(p0, p1, w0, w1, sd, g0, g1):
        nonlocal base
        V.append(np.stack([p0 - sd * w0, p0 + sd * w0, p1 + sd * w1, p1 - sd * w1], 1))
        Gv.append(np.tile([g0, g0, g1, g1], (n, 1)))
        F.append(np.arange(4)[None] + 4 * np.arange(n)[:, None] + base)
        base += 4 * n
    for q in (a, a + 1.57):
        sd = np.stack([-np.sin(q), np.cos(q), 0 * q], 1)
        for f0, f1 in ((0, .3), (.3, .6), (.6, .86)):
            quad(at(f0), at(f1), .085 * (1 - .4 * f0), .085 * (1 - .4 * f1), sd, f0 * .8, f1 * .8)
    for f0 in (.30, .52, .68):
        q = r.uniform(0, TAU, n)
        d = np.stack([np.cos(q), np.sin(q), 0 * q], 1)
        sd = np.stack([-np.sin(q), np.cos(q), 0 * q], 1)
        p = at(f0)
        L = H * .16
        p1, p2 = p + d * (L * .45)[:, None] + np.array([0, 0, 1.]) * (L * .55)[:, None], p + d * (L * 1.15)[:, None] + np.array([0, 0, 1.]) * (L * .15)[:, None]
        quad(p, p1, .06, .17, sd, .25, .45)
        quad(p1, p2, .17, .01, sd, .45, .75)
    dr = at(1.) - at(.90)
    dr /= np.linalg.norm(dr, axis=1)[:, None]
    for i in range(9):                                                                            # 麥粒：左右交錯
        f = .855 + .0155 * i
        for sg in (-1, 1):
            for q0 in (0, 1.57):
                q = a + q0 + i * .5
                sd = np.stack([-np.sin(q), np.cos(q), 0 * q], 1) * sg
                p = at(f) + sd * .13
                quad(p, p + dr * .30 + sd * .07, .02, .115, np.cross(dr, sd), .8, .95)
                quad(p + dr * .30 + sd * .07, p + dr * .52 + sd * .02, .115, .01, np.cross(dr, sd), .95, 1.)
                if i % 2 == 0:
                    quad(p + dr * .45, p + dr * 1.85 + sd * .42, .014, .004, np.cross(dr, sd), 1., 1.)
    o = obj("wheat", np.concatenate(V).reshape(-1, 3), np.concatenate(F).tolist(), bpy.data.materials["m_wheat"], False)
    P.attr(o, "g", np.concatenate(Gv).ravel())
    P.attr(o, "tone", np.tile(np.repeat(r.random(n), 4), len(V)))
    return o


def flowers(n, box, seed):
    """路邊的雛菊和罌粟，三到六公尺高。"""
    r = np.random.default_rng(seed)
    ms = [G.flat("fl_white", (.78, .76, .70), .6, .3), G.flat("fl_red", (.60, .035, .018), .55, .4), G.flat("fl_eye", (.70, .40, .03), .8), G.flat("fl_stem", (.055, .105, .024), .7), G.flat("fl_blk", (.02, .015, .02), .6)]
    A = {i: [] for i in range(5)}
    for i in range(n):
        x, y, h = r.uniform(box[0], box[1]), r.uniform(box[2], box[3]), r.uniform(2.4, 5.4)
        q, red = r.uniform(0, TAU), r.random() < .45
        top = V3((x + .5 * math.cos(q), y + .5 * math.sin(q), h))
        A[3].append(flesh([(x, y, -.1), (x + .1 * math.cos(q), y + .1 * math.sin(q), h * .55), top], [.055, .045, .035], [.055, .045, .035], 7, 4))
        ax = V3((.45 * math.cos(q) + .35, .45 * math.sin(q) + .2, 1)).normalized().to_track_quat("Z", "Y").to_matrix()
        m = 5 if red else 17
        for j in range(m):
            a = TAU * j / m
            V = []
            L, w = (.62, .46) if red else (.60, .085)
            for u in np.linspace(0, 1, 6):
                for v in (-1, 0, 1):
                    rr = .10 + L * u
                    ww = w * math.sin(math.pi * (.12 + .80 * u)) ** .7
                    V.append(top + ax @ V3((rr * math.cos(a) - v * ww * math.sin(a), rr * math.sin(a) + v * ww * math.cos(a), (.55 * u ** 1.5 if red else .10 * u - .12 * u * u) + .05 * v * v)))
            A[1 if red else 0].append(obj("pet", V, [(k * 3 + v, k * 3 + v + 1, k * 3 + 4 + v, k * 3 + 3 + v) for k in range(5) for v in range(2)]))
        c = ball((0, 0, 0), (.19, .19, .11), 16)
        c.data.transform(Matrix.Translation(top) @ ax.to_4x4())
        A[4 if red else 2].append(c)
    return [P.give(P.join(L), ms[i]) for i, L in A.items() if L]


def lane(a):
    import craft_liberty as S
    import craft_titan as T
    import craft_tripod as TR
    HZ = (.74, .70, .60)
    P.sky([(0., HZ), (.08, (.66, .70, .70)), (.26, (.30, .47, .68)), (.8, (.080, .19, .42))], (.34, .78, .56), 5.4, (1., .87, .68), .62, ((-.75, -.45, .40), 2.0, (.72, .84, 1.)))
    mv = P.empty("roll")
    k = G.Nodes("m_lane")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(oc, sp.inputs[0])
    n1, n2 = k.noise(oc, .16, 6), k.noise(oc, 1.6, 7, .65)
    path_ = k.rng(k.math("ADD", k.math("ABSOLUTE", sp.outputs[0]), k.math("MULTIPLY", n1, 3.)), 6.6, 8.4)
    dirt = k.mix(n2, (.235, .155, .085), (.420, .305, .185))
    c = k.mix(path_, dirt, k.mix(n2, (.050, .072, .020), (.120, .140, .042)))
    k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value = .95
    k.put(k.b.inputs["Normal"], k.bump(n2, .8, .22))
    P.fogged(k, HZ, .0011)
    X, Y = np.meshgrid(np.linspace(-1, 1, 160), np.linspace(-1, 1, 200), indexing="ij")
    X, Y = np.sign(X) * np.abs(X) ** 2 * 900, np.sign(Y) * np.abs(Y) ** 1.6 * 900
    Z = -.28 * np.exp(-((np.abs(X) - 2.6) / 1.0) ** 2) * 0 + .35 * nss(np.abs(X), 5.5, 9) + (C.vnoise(np.stack([X * .3, Y * .3, 0 * X], -1), 1., 4) - .5) * .5 * nss(np.abs(X), 4., 8) + nss(np.hypot(X, Y), 170, 700) * (12 + 60 * C.vnoise(np.stack([X * .004, Y * .004, 0 * X], -1), 1., 4, seed=2))
    o = obj("lane", np.stack([X, Y, Z], -1).reshape(-1, 3), [(i * 200 + j, (i + 1) * 200 + j, (i + 1) * 200 + j + 1, i * 200 + j + 1) for i in range(159) for j in range(199)], k.m)
    o.parent = mv
    for w in (wheat(5200, (-52, -10.5, -70, 95), 1), wheat(2600, (12.5, 60, 26, 120), 2), wheat(2400, (-130, -52, -60, 190), 3), wheat(3600, (13, 80, -150, -9), 9)):
        w.parent = mv
    g = G.grass(26000, (-10.5, -5.6, -60, 95), 3, (.7, 2.4))
    g2 = G.grass(26000, (5.8, 13.5, -60, 95), 4, (.7, 2.4))
    for m in {g.active_material, g2.active_material}:
        for n in m.node_tree.nodes:
            if n.type == "MIX":
                S_ = [s for s in n.inputs if s.type == "RGBA" and not s.is_linked]
                for s, c in zip(S_, ((.040, .062, .018), (.135, .170, .050)) if len(S_) == 2 else ()):
                    s.default_value = (*c, 1)
    g.parent = g2.parent = mv
    for q in flowers(58, (-10.2, -6.4, -34, 70), 5) + flowers(22, (6.6, 11, -34, 1), 6):
        q.parent = mv
    r = np.random.default_rng(8)
    pb = C.paint("m_pebble", (.36, .31, .25), .85, scale=1.5)
    L = []
    for i in range(210):
        x, y = r.normal(0, 2.9), r.uniform(-40, 70)
        if abs(abs(x) - .058 * a.K) < .42:
            continue
        s = r.uniform(.05, .22)
        L.append(ball((x, y, s * .2), (s * r.uniform(.8, 1.4), s, s * .6), 10))
    P.give(P.join(L), pb, mv)
    src = [S.tree(20 + i, 14) for i in range(3)]
    for s in src:
        s.location = (0, 0, -900)
    for i in range(26):
        x, y = r.uniform(-420, 260), r.uniform(150, 520)
        e = TR.clone(src[i % 3], (x, y, -1 + 12 * ss(math.hypot(x, y), 170, 700)), r.uniform(3.2, 5.6), r.uniform(0, 6))
        e.parent = mv
    dust = T.Dust(a.hits, n=60, ev=6, col=(.58, .45, .31), reach=1.7, life=1.7, seed=2, size=.80)
    bf = P.Birds(7, lambda i, t: (-6 + 3.2 * math.sin(.9 * t + i * 1.7) + (i % 3) * 3, 2.5 * i - 9 + 3 * math.cos(.7 * t + i), 5.4 + 1.1 * i * .6 + 1.1 * math.sin(2.1 * t + 2 * i)), .78, (.80, .34, .05), (.06, .03, .02), 5, 3.4)
    P.attr(bf.o, "tip", np.tile([1] * 7 + [0, 0, .12, .10, 1, 1] * 2, 7))
    bf.W = np.array([(.03, .30), (.03, -.26), (.30, .46), (.30, -.34), (.50, .34), (.42, -.10)])   # 蝴蝶（翼展一公尺）

    def step(t):
        mv.location.y = -a.speed * a.K * (t - 2.)
        dust.update(t)
        bf.update(t)
    return step


def follow(t):
    q = math.radians(34 - 5 * (t - 2))
    return (22.5 * math.sin(q), 22.5 * math.cos(q), 5.2), (-.2, .2, 6.2), 31


G.VIEWS["Girl"] = [((13.2, 18.6, 4.6), (-.3, 0, 6.2), 33), ((1.7, 6.4, 11.4), (-.10, .3, 11.05), 52), ((-3.3, 7.8, 9.9), (-.5, .9, 8.7), 42), ((6.0, 6.6, 2.0), (0, .1, 2.2), 34)]
G.MVIEW["Girl"] = follow

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    keep = {}

    def make():
        keep["a"] = Girl()
        return keep["a"]
    G.SCENE["Girl"] = lambda: lane(keep["a"])
    G._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
