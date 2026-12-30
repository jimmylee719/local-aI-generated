"""配重投石機（長片「能量」第 3 位，SIEGE TREBUCHET）。公尺、地面 z=0、往 +X 丟；t=0 扳機放開。
    import craft_trebuchet as T; a = T.Trebuchet(parent=None); a.update(t)
試片：blender -b --factory-startup -noaudio -P craft_trebuchet.py -- Trebuchet 輸出資料夾 [check|still|still02|motion] [寬]
擺動由 treb_sim.py 用約束力積分（鉸接配重＋甩索＋18 公斤石球），不是手調關鍵格：石球先在滑槽裡往後拖，再離槽，最後像鞭子追過手臂。
木頭：每根樑自己的木紋座標（沿長度拉長、用雜訊扭過）、手斧削痕、真的裂縫、年輪端面。"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_people as P  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_subs as U  # noqa: E402
import craft_titan as T_  # noqa: E402
import treb_sim as X  # noqa: E402

TAU, V3, unit = C.TAU, Vector, C._unit
oak, Timber, Iron, boulders = C.oak, C.Timber, C.Iron, C.boulders
WX, WZ, WR = -4.7, 2.35, 1.98                                  # 踏輪的軸和半徑
ROUND = .125                                                    # 18 公斤的石灰岩球，半徑 12.5 公分


def clock(t):
    """影片秒 → 真實秒：甩索追上手臂到出手後放慢到約三成，再回到原速。平滑，沒有折點。"""
    a, b, k, w = 1.50, 3.75, .78, .20                                                     # 慢動作的起訖（影片秒）、少掉的速度、過渡
    sp = lambda x: w * math.log1p(math.exp(min(60., x / w))) if x / w < 60 else x
    return t - k * (sp(t - a) - sp(t - b)) + k * (sp(-a) - sp(-b))


def forged(name="tb_iron"):
    k = G.Nodes(name)
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b = k.noise(oc, 5, 7, .65), k.noise(oc, 60, 4, .6)
    rust = k.rng(a, .46, .64)
    k.put(k.b.inputs["Base Color"], k.mix(rust, k.mix(b, (.055, .055, .060), (.115, .112, .112)), k.mix(b, (.105, .042, .018), (.20, .085, .034))))
    k.put(k.b.inputs["Metallic"], k.math("SUBTRACT", .85, k.math("MULTIPLY", rust, .8)))
    k.put(k.b.inputs["Roughness"], k.rng(b, .3, .7, .40, .66))
    k.put(k.b.inputs["Normal"], k.bump(b, .35, .003, k.bump(k.noise(oc, 16, 3), .4, .008)))
    return k.m


def hemp(name="tb_rope", col=(.46, .34, .19)):
    k = G.Nodes(name)
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a = k.noise(oc, 70, 4, .7)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(a, .3, .7), tuple(x * .5 for x in col), col))
    k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .88, .15
    k.put(k.b.inputs["Normal"], k.bump(a, .7, .004))
    return k.m


def rock_mat(name, col, dark, scale=3.):
    k = G.Nodes(name)
    r = k.attr("rest", "Vector")
    a, b = k.noise(r, scale, 8, .66), k.noise(r, scale * 9, 5, .7)
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(b, .58, .72, 0, .6), k.mix(k.rng(a, .32, .68), dark, col), tuple(x * .4 for x in dark)))
    k.b.inputs["Roughness"].default_value = .88
    k.put(k.b.inputs["Normal"], k.bump(b, .5, .006, k.bump(a, .6, .02)))
    return k.m


def soldier(cloth, hood, skin, hose, up=0, seed=0):
    """操作投石機的人（遠景 1.7 m）：及膝的束腰外衣、兜帽披肩、皮帶、綁腿。up 0 手叉腰、1 指著、2 手遮眼看。"""
    r = np.random.default_rng(seed)
    F = G.flesh
    L = [F([(s * .10, .02 * s, .62), (s * .115, .05 * s, .34), (s * .12, .02 * s, .08), (s * .13, .03 * s + .02, .035), (s * .14, .03 * s + .17, .03)], [.08, .06, .042, .05, .035], [.085, .065, .045, .045, .03], 12, 3) for s in (-1, 1)]
    legs = P.give(P.join(L), hose)
    a = np.linspace(0, TAU, 48, endpoint=False)
    pr = [(.46, .235, .175), (.60, .225, .165), (.80, .200, .145), (.98, .165, .118), (1.03, .170, .122), (1.20, .200, .135), (1.36, .205, .125), (1.46, .120, .085), (1.50, .05, .05)]
    z = np.linspace(0, len(pr) - 1, 40)
    H, W, D = (np.interp(z, range(len(pr)), q) for q in zip(*pr))
    fold = np.clip((1.0 - H) / .5, 0, 1)[:, None] * .026 * (np.abs(np.sin(a * 5 + r.uniform(0, 6) + .6 * np.sin(a * 2)))[None] - .5)
    V = np.stack([np.cos(a) * (W[:, None] + fold), np.sin(a) * (D[:, None] + fold), np.broadcast_to(H[:, None], (40, 48))], -1).reshape(-1, 3)
    body = G.obj("tunic", V, C.quads(40, 48), None)
    arms = []
    for s in (-1, 1):
        sh = (s * .205, 0, 1.38)
        if up and s > 0:
            pts = [sh, (s * .33, .16, 1.42), (s * .30, .46, 1.50)] if up == 1 else [sh, (s * .40, .12, 1.36), (s * .13, .17, 1.60)]
        else:
            pts = [sh, (s * .40, -.06, 1.14), (s * .20, .13, 1.00)] if not up else [sh, (s * .27, .0, 1.12), (s * .25, .10, .88)]
        arms.append(F(pts, [.070, .058, .040], [.072, .058, .040], 12, 4))
        P.give(G.ball(pts[2], (.042, .042, .05), 10), skin, legs)
    P.give(P.join([body] + arms), cloth, legs)
    b = np.linspace(0, TAU, 41)
    U.tube("belt", np.stack([np.cos(b) * .176, np.sin(b) * .130, 1.0 + 0 * b], -1), .020, hose, legs, 8)
    pr = [(1.31, .225, .150), (1.38, .200, .130), (1.45, .125, .100), (1.52, .105, .105), (1.62, .112, .128), (1.70, .095, .118), (1.755, .045, .070), (1.765, .01, .02)]
    z = np.linspace(0, len(pr) - 1, 32)
    H, W, D = (np.interp(z, range(len(pr)), q) for q in zip(*pr))
    V = np.stack([np.cos(a) * W[:, None], np.sin(a) * D[:, None] - .012, np.broadcast_to(H[:, None], (32, 48))], -1)
    front = np.exp(-((H[:, None] - 1.61) / .065) ** 2) * np.exp(-((np.angle(np.exp(1j * (a - math.pi / 2)))) / .62) ** 2)[None]
    V[..., 1] -= .075 * front                                                                     # 兜帽的臉口
    P.give(G.obj("hood", V.reshape(-1, 3), C.quads(32, 48), None), hood, legs)
    P.give(G.ball((0, .022, 1.605), (.072, .088, .100), 16), skin, legs)
    return legs


class Trebuchet:
    speed, near, clip = 0, .1, 2500
    t0, dt, tstill = .15, .52, 1.62

    def __init__(self, parent=None, crew=True):
        self.S = X.sim()
        self.rel = self.S["rel"]
        self.root = r = P.empty("treb", parent)
        self.oak, self.iron, self.rope = oak("tb_oak"), forged(), hemp()
        self.frame = f = P.empty("frame", r)
        self._frame(f)
        self._wheels(f)
        self.arm = P.empty("arm", f, (0, 0, X.PZ))
        self._arm(self.arm)
        self.box = P.empty("cw", f)
        self._box(self.box)
        self._sling(f)
        line = np.linspace([0, 0, 0], [0, 0, 1.], 50)
        self.pull, self.mp = U.rope('pull', line, .030, self.rope, f, 3, .14, 6)
        self.lan, self.ml = U.rope('lanyard', line, .013, self.rope, r, 3, .07, 5)
        K = Iron()
        a = np.linspace(-2.4, 2.4, 22)
        K.rod(np.stack([.10 * np.sin(a), 0 * a, .10 * np.cos(a)], -1), .020, 10)
        self.sh = P.empty('shackle', f)
        K.make('shackle', self.iron, self.sh)
        self._props(r, crew)

    # ---------------- 架子
    def _frame(self, e):
        w, I = Timber(3), Iron()
        for s in (-1, 1):
            y = s * 1.5
            sole = w.beam((-8.6, y, .52), (6.2, y, .52), .42, .42, cracks=5)
            for u in (.25, 4.75, 8.6, 12.2, 14.5):
                I.band(sole, u, .09)
            top = X.PZ - .30
            legs = []
            for sx in (-1, 1):
                q = w.beam((sx * 3.75, y, .70), (sx * .26, y, top), .29, .40, up=(0, 1, 0), cracks=3)
                legs.append(q)
                I.band(q, .28, .08)
                I.band(q, q.L - .5, .08)
                g = np.array([sx * 3.75, y, .72])                                                        # 腳座：前後各一塊楔木
                w.beam(g + [sx * .22, 0, .10], g + [sx * .85, 0, .06], .30, .24, h1=.06, cracks=0)
            post = w.beam((0, y, .72), (0, y, top), .36, .38, up=(1, 0, 0), cracks=3)
            I.band(post, .3, .08)
            for z, half in ((2.35, 2.72), (4.35, 1.62)):                                                  # 橫檔，兩片夾住腳
                for k in (-1, 1):
                    q = w.beam((-half - .34, y + k * .235, z), (half + .34, y + k * .235, z), .11, .27, cracks=2)
                    for x in (-half, 0, half):
                        for dz in (-.06, .06):
                            I.nails.append(((x + dz * .6, y + k * .295, z + dz), (0, k, 0)))
            for sx in (-1, 1):                                                                            # 斜撐
                w.beam((sx * .15, y, 2.5), (sx * 1.72, y, 4.24), .17, .20, up=(0, 1, 0), cracks=1)
            # 軸承座：兩塊厚木夾住軸、鐵帶從上面箍下來
            for sx in (-1, 1):
                w.beam((sx * .31, y, X.PZ - .42), (sx * .31, y, X.PZ + .20), .40, .26, up=(1, 0, 0), cracks=1)
            w.beam((-.52, y, X.PZ - .32), (.52, y, X.PZ - .32), .44, .22, cracks=1)
            a = np.linspace(0, math.pi, 20)
            for yy in (-.13, .13):
                P_ = [(.455, y + yy, X.PZ - .40), (.455, y + yy, X.PZ + .12)] + [(.455 * np.sign(math.cos(x)) * abs(math.cos(x)) ** .22, y + yy, X.PZ + .16 + .165 * math.sin(x) ** .22) for x in a[1:-1]] + [(-.455, y + yy, X.PZ + .12), (-.455, y + yy, X.PZ - .40)]
                N_ = [(1, 0, 0), (1, 0, 0)] + [(math.cos(x), 0, math.sin(x) + .2) for x in a[1:-1]] + [(-1, 0, 0), (-1, 0, 0)]
                I.strap(P_, N_, .075, .014, 9)
            cap = w.beam((-.42, y, X.PZ + .245), (.42, y, X.PZ + .245), .36, .13, cracks=0)
            # 側撐：地上一根橫木伸出去，斜頂到架子
            w.beam((-.0 - .9, s * 1.2, .20), (-.9, s * 4.1, .20), .30, .28, cracks=1)
            w.beam((.9, s * 1.2, .20), (.9, s * 4.1, .20), .30, .28, cracks=1)
            for sx in (-.9, .9):
                q = w.beam((sx, s * 3.85, .34), (sx * .62, s * 1.74, 4.62), .22, .24, up=(1, 0, 0), cracks=2)
                I.band(q, .35, .06, .010, 1)
                w.beam((sx, s * 3.99, .36), (sx, s * 3.99, .62), .22, .16, up=(1, 0, 0), cracks=0)
            # 踏輪的軸柱
            q = w.beam((WX, y, .72), (WX, y, WZ + .30), .30, .34, up=(1, 0, 0), cracks=2)
            I.band(q, 1.18, .07)
            I.band(q, 1.85, .07)
            w.beam((WX - 1.05, y, .72), (WX - .16, y, WZ - .75), .16, .18, up=(0, 1, 0), cracks=1)
        for x, h in ((-8.2, 1.95), (-6.9, 1.8), (-2.6, 1.8), (2.9, 1.95), (5.7, 1.95)):                    # 枕木
            w.beam((x, -h, .17), (x, h, .17), .34, .30, cracks=2)
        # 滑槽：三塊底板、兩側擋板，石球拖過的地方磨亮
        for j, y in enumerate((-.19, 0, .19)):
            w.beam((-13.0, y, .455), (-.4, y, .455), .185, .07, cracks=2, wear=[(5 + k * 1.3, 1.4) for k in range(5)] if j == 1 else None, tone=.2)
        for s in (-1, 1):
            w.beam((-13.0, s * .335, .54), (-.4, s * .335, .54), .09, .24, cracks=2)
        for x in (-12.6, -11.2, -9.6):
            w.beam((x, -.75, .20), (x, .75, .20), .26, .42, cracks=1)
        # 扳機座：兩根短柱夾住臂尖下方的鐵鉤
        for s in (-1, 1):
            q = w.beam((-9.1, s * .56, .30), (-9.1, s * .56, 1.62), .20, .22, up=(1, 0, 0), cracks=1)
            I.band(q, 1.1, .05, .009, 1)
            w.beam((-8.2, s * .56, .42), (-9.0, s * .56, 1.32), .14, .16, up=(0, 1, 0), cracks=0)
        I.rod([(-9.1, -.70, 1.45), (-9.1, .70, 1.45)], .028)
        self.wood = w.make("treb_frame", self.oak, e)
        self.fe = I.make("treb_iron", self.iron, e)
        # 主軸
        ax = Timber(8)
        q = ax.beam((0, -2.02, 0), (0, 2.02, 0), .34, .34, round_=.5, cracks=3, hew=.5, wear=[(.5, .2), (3.5, .2)])
        J = Iron()
        for u in (.10, .84, 3.20, 3.94):
            J.band(q, u, .07, .012, 0)
        self.axle = P.empty("axle", e, (0, 0, X.PZ))
        ax.make("axle", self.oak, self.axle)
        J.make("axle_fe", self.iron, self.axle)
        # 鐵鉤（扳機）
        self.hook = P.empty("hook", e, (-9.1, 0, 1.45))
        K = Iron()
        a = np.linspace(-.6, 3.6, 26)
        K.rod([(.0, 0, -.22), (.0, 0, 0)] + [(-.13 + .13 * math.cos(x), 0, .10 + .14 * math.sin(x)) for x in a], np.linspace(.030, .016, 28))
        K.rod([(0, -.04, 0), (0, .04, 0)], .060, 20)
        K.make("hook", self.iron, self.hook)

    def _wheels(self, e):
        self.tread = q = P.empty("tread", e, (WX, 0, WZ))
        w, I = Timber(12), Iron()
        w.beam((0, -3.0, 0), (0, 3.0, 0), .26, .26, round_=.5, cracks=2, hew=.4)
        for s in (-1, 1):
            for yy in (2.0, 2.86):
                y = s * yy
                n = 16
                for k in range(n):                                                                       # 輪圈：一段一段的弧木接起來
                    a0, a1 = TAU * k / n, TAU * (k + 1) / n
                    p = [np.array([WR * math.cos(a), y, WR * math.sin(a)]) for a in (a0 - .012, a1 + .012)]
                    b = w.beam(p[0], p[1], .11, .20, up=(-math.cos((a0 + a1) / 2), 0, -math.sin((a0 + a1) / 2)), cracks=0, hew=.5, step=.06, bend=-WR * (1 - math.cos(math.pi / n)))
                    I.nails += [(b(.10, s * (1 if yy > 2.4 else -1) * 1.04, 0), (0, s if yy > 2.4 else -s, 0)), (b(b.L - .10, s * (1 if yy > 2.4 else -1) * 1.04, 0), (0, s if yy > 2.4 else -s, 0))]
                for k in range(4):                                                                       # 輻條：四根貫穿、前後錯開
                    a = TAU * k / 8 + .2
                    d = np.array([math.cos(a), 0, math.sin(a)])
                    o = np.array([0, s * (.020 if k % 2 else -.020), 0]) + [0, y, 0]
                    w.beam(o - d * (WR - .085), o + d * (WR - .085), .055, .15, up=(0, 1, 0), cracks=1, hew=.6)
            for k in range(40):                                                                          # 踏板
                a = TAU * k / 40
                c = np.array([(WR - .11) * math.cos(a), 0, (WR - .11) * math.sin(a)])
                w.beam(c + [0, s * 2.065, 0], c + [0, s * 2.795, 0], .235, .045, up=(math.cos(a), 0, math.sin(a)), cracks=0, hew=.5, step=.2)
        for y in (-1.26, 1.26):
            a = np.linspace(0, TAU, 33)
            I.rod([(.20 * math.cos(x), y, .20 * math.sin(x)) for x in a], .022)
        w.make("tread", self.oak, q)
        I.make("tread_fe", self.iron, q)
        a = np.linspace(0, TAU * 17, 700)                                                               # 絞盤上纏的繩
        U.rope("wound", np.stack([.165 * np.cos(a), -.55 + 1.1 * a / a[-1], .165 * np.sin(a)], -1), .032, self.rope, q, 3, .14, 6)

    # ---------------- 手臂
    def _arm(self, e):
        w, I = Timber(21), Iron()
        z0 = X.SHORT + .42
        m = w.beam((-z0, 0, 0), (X.LONG, 0, 0), .46, .62, up=(0, 0, 1), w1=.17, h1=.20, cracks=7, step=.08)
        for s in (-1, 1):
            c = w.beam((-z0 + .05, s * .285, 0), (3.9, s * .215, 0), .13, .50, w1=.08, h1=.30, cracks=3)
        for s in (-1, 1):
            w.beam((-1.5, 0, s * .345), (2.6, 0, s * .315), .30, .13, w1=.22, h1=.07, cracks=1)
        A = lambda u: (.46 + (.17 - .46) * (u + z0) / (z0 + X.LONG), .62 + (.20 - .62) * (u + z0) / (z0 + X.LONG))
        def ring(u, W, H):
            f = lambda u_, y=0., z=0.: np.array([u_, y * W / 2, z * H / 2])
            f.d, f.s, f.t, f.w, f.h = np.array([1., 0, 0]), np.array([0, 1., 0]), np.array([0, 0, 1.]), lambda _: W, lambda _: H
            return f
        def hull(u):                                                                                     # 主樑＋兩側夾木＋上下墊木的外形
            f = (u + z0 - .05) / (3.9 + z0 - .05)
            g = (u + 1.5) / 4.1
            return 2 * (.285 - .070 * f + (.13 - .05 * f) / 2), max(A(u)[1], 2 * (.345 - .03 * g) + .13 - .06 * g if 0 < g < 1 else 0)
        for u, n, big in ((-1.35, 9, 1), (1.15, 10, 1), (2.35, 9, 1), (3.60, 9, 1), (5.4, 7, 0), (7.3, 7, 0), (9.2, 7, 0)):             # 麻繩一圈圈綁緊
            W, H = A(u)
            if big:
                W, H = hull(u)
            a = np.linspace(0, TAU * n, n * 26)
            c, s_ = np.cos(a), np.sin(a)
            rr = (np.abs(c) ** 7 + np.abs(s_) ** 7) ** (-1 / 7)
            U.rope("lash", np.stack([u + (a / a[-1] - .5) * n * .047, c * rr * (W / 2 + .024), s_ * rr * (H / 2 + .024)], -1), .025, self.rope, e, 5, .42, 6)
        for u in (-2.62, -2.02, -.62, .55, 1.75, 2.95):
            I.band(ring(u, *hull(u)), u, .10, .016, 3)
        for u in (6.4, 8.3, 10.3, 11.18):
            W, H = A(u)
            I.band(ring(u, W + .01, H + .01), u, .055, .010, 2)
        I.rod([(-X.SHORT, -.78, 0), (-X.SHORT, .78, 0)], .058, 24)                                       # 配重的銷
        for s in (-1, 1):
            I.rod([(-X.SHORT, s * .70, 0), (-X.SHORT, s * .735, 0)], .105, 24)
        a = np.linspace(0, TAU, 33)
        for s in (-1, 1):                                                                               # 主軸穿過手臂的鐵襯板
            c_, s_ = np.cos(a[:-1]), np.sin(a[:-1])
            I.add(np.concatenate([np.stack([q * c_, 0 * c_ + s * y, q * s_], -1) for q, y in ((.18, .30), (.18, .366), (.186, .372), (.300, .372), (.306, .366), (.306, .30))]), C.quads(6, 32, 0, False))
            for x in a[:-1:4]:
                I.nails.append(((.245 * math.cos(x), s * .372, .245 * math.sin(x)), (0, s, 0)))
        a = np.linspace(0, 1, 16)                                                                       # 臂尖的彎鐵叉
        I.rod(np.stack([X.LONG - .22 + .62 * a, 0 * a, .10 * a ** 2 - .02], -1), np.interp(a, [0, .3, 1], [.030, .026, .013]), 12)
        a = np.linspace(0, TAU, 25)
        I.rod(np.stack([X.LONG - .12 + 0 * a, .125 * np.cos(a), .135 * np.sin(a)], -1), .016, 10)
        w.make("arm", self.oak, e)
        I.make("arm_fe", self.iron, e, .020)

    # ---------------- 配重箱（原點＝銷）
    def _box(self, e):
        w, I = Timber(31), Iron()
        hx, hy, zt, zb = .98, .80, -1.60, -3.20
        n = 6
        h = (zt - zb) / n
        for j in range(n):
            z = zb + (j + .5) * h
            for s in (-1, 1):
                w.beam((-hx, s * hy, z), (hx, s * hy, z), .085, h - .012, cracks=2, tone=.15 + .7 * w.r.random())
                w.beam((s * hx, -hy + .05, z), (s * hx, hy - .05, z), .085, h - .012, cracks=1)
        for x in np.linspace(-hx + .15, hx - .15, 6):
            w.beam((x, -hy, zb - .03), (x, hy, zb - .03), .30, .09, cracks=1)
        for sx in (-1, 1):
            for sy in (-1, 1):
                w.beam((sx * (hx + .02), sy * (hy + .02), zb - .12), (sx * (hx + .02), sy * (hy + .02), zt + .10), .17, .17, up=(1, 0, 0), cracks=1)
        for s in (-1, 1):
            w.beam((-hx - .2, s * (hy + .10), zb + .10), (hx + .2, s * (hy + .10), zb + .10), .12, .20, cracks=1)
            for sx in (-1, 1):                                                                          # 四根吊木：從銷張開到箱子
                q = w.beam((sx * .07, s * .575, .16), (sx * .62, s * (hy + .115), zb + .02), .11, .20, up=(1, 0, 0), cracks=2)
                I.band(q, .16, .10, .012, 0)
            for x in (-.62, .62, 0):
                I.strap([(x, s * (hy + .044), zt - .02), (x, s * (hy + .044), (zt + zb) / 2), (x, s * (hy + .044), zb - .02)], [(0, s, 0)] * 3, .07, .010, 6)
            for z in (zt - .16, (zt + zb) / 2 - .1):
                for sx in (-1, 1):
                    a = [(sx * (hx - .42), s * (hy + .046), z), (sx * (hx - .10), s * (hy + .046), z)]
                    I.strap(a, [(0, s, 0)] * 2, .06, .010, 3)
        w.make("cwbox", self.oak, e)
        I.make("cw_fe", self.iron, e)
        rng = np.random.default_rng(5)
        L = [((rng.uniform(-hx + .2, hx - .2), rng.uniform(-hy + .2, hy - .2), zt - .20 + .20 * (1 - (i % 3) / 2) * rng.random()), rng.uniform(.13, .25)) for i in range(64)]
        V, F, R = boulders(L, 7)
        o = S.mesh("ballast", V, F, rock_mat("tb_rock", (.36, .335, .29), (.17, .155, .135)), e)
        P.attr(o, "rest", R, "FLOAT_VECTOR")

    # ---------------- 甩索
    def _sling(self, e):
        line = np.linspace([0, 0, 0], [0, 0, 1.], 60)
        self.s1, self.m1 = U.rope("sling_a", line, .020, self.rope, e, 3, .085, 6)
        self.s2, self.m2 = U.rope("sling_b", line, .020, self.rope, e, 3, .085, 6)
        k = G.Nodes("tb_leather")
        r = k.attr("rest", "Vector")
        a = k.noise(r, 16, 6, .65)
        k.put(k.b.inputs["Base Color"], k.mix(k.rng(a, .3, .7), (.085, .040, .020), (.23, .115, .055)))
        k.b.inputs["Roughness"].default_value = .55
        k.put(k.b.inputs["Normal"], k.bump(a, .5, .006))
        self.np_, self.nq = 25, 15
        p, q = np.meshgrid(np.linspace(-1, 1, self.np_), np.linspace(-1, 1, self.nq), indexing="ij")
        self.pq = p, q
        self.pouch = S.mesh("pouch", np.stack([p * .3, q * .15, 0 * p], -1).reshape(-1, 3), [(i * self.nq + j, (i + 1) * self.nq + j, (i + 1) * self.nq + j + 1, i * self.nq + j + 1) for i in range(self.np_ - 1) for j in range(self.nq - 1)], k.m, e)
        md = self.pouch.modifiers.new("th", "SOLIDIFY")
        md.thickness, md.offset = .010, 1
        V, F, R = boulders([((0, 0, 0), ROUND)], 3, 40, .028)
        self.ball = S.mesh("stone", V, F, rock_mat("tb_ball", (.56, .53, .46), (.33, .305, .26), 14), e)
        ringp = np.linspace(0, TAU, 21)
        K = Iron()
        K.rod(np.stack([.045 * np.cos(ringp), 0 * ringp, .045 * np.sin(ringp)], -1), .009, 8)
        self.ring = P.empty("ring", e)
        K.make("ring", self.iron, self.ring)

    def _props(self, e, crew):
        """現場：備用石彈堆、撬棍、擋箭牌、備料、操作的人（遠景用）。"""
        rng = np.random.default_rng(4)
        L = []
        for lv, m in ((0, 4), (1, 3), (2, 2), (3, 1)):
            for i in range(m):
                for j in range(m):
                    L.append(((-7.6 + (i - (m - 1) / 2) * .262, -4.6 + (j - (m - 1) / 2) * .262, .118 + lv * .182), ROUND))
        V, F, R = boulders(L, 9, 24, .035)
        o = S.mesh("shot_pile", V, F, rock_mat("tb_pile", (.50, .47, .41), (.29, .27, .23), 12), e)
        P.attr(o, "rest", R, "FLOAT_VECTOR")
        w = Timber(44)
        for i, (x, y, a, L_) in enumerate(((3.4, -5.2, .10, 4.2), (3.5, -5.62, .06, 3.9), (3.3, -5.40, .08, 4.0))):
            z = .16 if i < 2 else .44
            w.beam((x, y, z), (x + L_ * math.cos(a), y + L_ * math.sin(a), z), .27, .27, cracks=3)
        for x, y, a in ((7.5, 6.5, .3), (10.2, 7.4, .1), (-13.5, 7.6, -.2)):                               # 擋箭牌
            c, s = math.cos(a), math.sin(a)
            for j in range(9):
                q = (j - 4) * .23
                w.beam((x + q * s * .2, y + q, .05), (x + q * s * .2 - .55, y + q, 2.05 + .10 * rng.random()), .215, .05, up=(1, 0, 0), cracks=1, step=.2)
            for z in (.5, 1.5):
                w.beam((x - z * .27 + .08, y - 1.05, z), (x - z * .27 + .08, y + 1.05, z), .08, .12, cracks=0)
        w.make("props", self.oak, e)
        self.men = []
        if not crew:
            return
        cloth = [C.paint(f"tb_cl{i}", c, .92, scale=9, grime=.45, micro=.6) for i, c in enumerate(((.16, .045, .032), (.060, .085, .12), (.20, .155, .090), (.085, .095, .050), (.24, .205, .155)))]
        skin, hose = C.paint("tb_skin", (.42, .24, .165), .6), C.paint("tb_hose", (.075, .058, .044), .9, scale=9)
        for i, (x, y, a, up) in enumerate(((-14.2, 5.2, -2.2, 0), (-12.8, 6.3, -2.0, 1), (-8.0, 7.5, -2.7, 0), (-2.0, 9.0, 3.0, 2), (5.2, 9.5, 2.6, 0), (-15.6, 4.4, -1.7, 2))):
            m = soldier(cloth[i % 5], cloth[(i + 2) % 5], skin, hose, up, i)
            m.parent, m.location, m.rotation_euler = e, (x, y, 0), (0, 0, a)
            self.men.append((m, a, rng.uniform(0, 6)))

    # ---------------- 每格
    def state(self, t):
        a, cx, cz, bx, bz = X.at(self.S, t)
        tip = np.array([X.LONG * math.cos(a), 0, X.PZ + X.LONG * math.sin(a)])
        pin = np.array([-X.SHORT * math.cos(a), 0, X.PZ - X.SHORT * math.sin(a)])
        return a, tip, pin, np.array([cx, 0, cz]), np.array([bx, 0, bz])

    slow = True

    def update(self, t):
        if self.slow:
            t = clock(t)
        a, tip, pin, cw, end = self.state(t)
        rt = self.rel["t"]
        self.arm.rotation_euler = self.axle.rotation_euler = (0, -a, 0)
        d = cw - pin
        self.box.location, self.box.rotation_euler = pin, (0, -math.atan2(d[0], -d[2]), 0)
        # 架子吃力：配重的加速度推著它前後晃一點，放開和出手時各顫一下
        k = lambda x: math.exp(-(t - x) * 3.) * math.sin((t - x) * 24) * G.ss(t, x, x + .06) if t > x else 0.
        self.frame.location = (.018 * k(.0) - .040 * k(rt - .15), 0, .006 * k(.0) + .010 * k(rt - .1))
        self.frame.rotation_euler = (0, .0022 * k(rt - .15), 0)
        self.hook.rotation_euler = (0, -1.25 * G.ss(t, 0, .16) + .25 * k(.12), 0)
        self.tread.rotation_euler = (0, .10 * k(.0) + .05 * math.sin(.5 * t), 0)
        u = np.linspace(0, 1, 50)[:, None]                                                            # 絞盤拉繩：放開時脫鉤，掉到滑槽邊
        p0 = np.array([WX - .19, .30, WZ + .02])
        up_ = np.array([-math.sin(X.A0), 0, math.cos(X.A0)])
        h0 = np.array([5.55 * math.cos(X.A0), .30, X.PZ + 5.55 * math.sin(X.A0)]) + up_ * .30
        tt = max(0., t - .02)
        fall = min(tt, .62)
        g_ = G.ss(tt, .0, .55)
        h1 = h0 + np.array([-.75 * g_, .55 * g_, 0])
        h1[2] = max(.42, h0[2] - 4.9 * fall ** 2)
        mid = np.array([0, .25 * g_, -.9 * g_]) * 4 * u * (1 - u)
        L_ = p0 + (h1 - p0) * u + mid
        L_[:, 2] = np.maximum(L_[:, 2], .40 + .02 * np.sin(u[:, 0] * 20))
        self.mp(L_)
        self.sh.location = h1
        self.sh.rotation_euler = (0, 1.2 * g_, 0)
        q0, q1 = np.array([-9.1, .70, 1.62 - .25 * G.ss(t, 0, .16)]), np.array([-12.55, 5.95, 1.25]) + np.array([-.35, .35, .05]) * G.ss(t, -.25, .12)
        L_ = q0 + (q1 - q0) * u - np.array([0, 0, 1.]) * (.18 + .75 * G.ss(t, .1, .9)) * 4 * u * (1 - u)
        L_[:, 2] = np.maximum(L_[:, 2], .06)
        self.ml(L_)
        # 皮兜和石球：往外的方向＝臂尖→石球
        ro = unit(end - tip)
        ta = np.array([ro[2], 0, -ro[0]])
        free = G.ss(t, rt, rt + .16)
        b = X.ball(self.S, t)
        ball = np.array([b[0], 0, b[1]])
        self.ball.location = ball
        self.ball.rotation_euler = (0, -a + 7. * max(0, t - rt), 0)
        p, q = self.pq
        Rp = ROUND + .012
        fp = p * 1.72 * (1 - .45 * free)
        W = (.150 - .055 * np.abs(p) ** 2.2) * q
        lift = np.sqrt(np.maximum(1e-6, 1 - np.minimum(1, (W / Rp) ** 2 * .55)))
        rad = Rp * lift * (1 + .55 * free)
        c = end if t > rt else ball
        tail = np.maximum(0, np.abs(p) - .80) / .20
        Q = c + (np.cos(fp) * rad)[..., None] * ro + (np.sin(fp) * rad * (1 + .35 * tail))[..., None] * ta + W[..., None] * np.array([0, 1., 0]) - (.13 * tail)[..., None] * ro
        Q[..., 0] += .012 * free * np.sin(p * 5 + t * 21)
        P.setv(self.pouch, Q.reshape(-1, 3))
        e1, e2 = Q[0, self.nq // 2], Q[-1, self.nq // 2]
        u = np.linspace(0, 1, 60)[:, None]
        sag = .30 * (1 - G.ss(t, .0, .55)) + .035
        side = np.array([0, 1., 0])
        base = lambda p0, p1, s: p0 + (p1 - p0) * u + side * s * .06 * np.sin(np.pi * u) - np.array([0, 0, 1.]) * sag * 4 * u * (1 - u) * (.35 if s > 0 else .28)
        at0 = tip - np.array([math.cos(a), 0, math.sin(a)]) * .12
        dirn = np.array([math.cos(a), 0, math.sin(a)])
        nup = np.array([-math.sin(a), 0, math.cos(a)])
        at1 = tip + dirn * .26 + nup * .045
        A_, B_ = base(at0, e1, 1), base(at1, e2, -1)
        if sag > .04:                                                                                # 還躺在滑槽裡的時候不能穿過槽底
            A_[:, 2], B_[:, 2] = np.maximum(A_[:, 2], .515), np.maximum(B_[:, 2], .515)
        self.m1(A_)
        if t > rt:
            B_ = B_ * (1 - free) + self._trail(t, e2) * free
        self.m2(B_)
        self.ring.location = B_[0]
        for m, h, f in self.men:                                                                     # 人：重心左右換、看著石球轉一點
            m.rotation_euler = (.012 * math.sin(.9 * t + f) + .10 * G.ss(t, .6, 1.8), .015 * math.sin(.7 * t + f), h - .55 * G.ss(t, 1.2 + .1 * f, 2.6 + .1 * f))
            m.location.z = .05 * math.sin(math.pi * min(1, max(0, (t - .25 - .03 * f) / .28))) ** 2

    def _trail(self, t, e2):
        """脫鉤的那條繩：跟在皮兜後面甩，走皮兜剛走過的路，剩下的長度垂下來。回傳從繩頭到皮兜的 60 點。"""
        rt = self.rel["t"]
        s = np.linspace(0, .9, 80)
        H = np.array([X.at(self.S, max(rt - .2, t - x))[3:] for x in s])
        H = np.stack([H[:, 0], .10 * np.sin(s * 7 + t * 5) * np.minimum(1, s * 4), H[:, 1]], -1)
        H[:, 2] -= 2.2 * s ** 2
        H += e2 - H[0]
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(H, axis=0), axis=1))])
        x = np.linspace(0, X.SLING - .3, 60)
        o = np.stack([np.interp(x, L, H[:, k]) for k in range(3)], -1)
        over = np.maximum(0, x - L[-1])
        o[:, 2] -= over
        o[:, 0] += .10 * np.sin(over * 1.3 + 2 * t)
        o[:, 2] = np.maximum(o[:, 2], .05)
        for _ in range(4):
            o[1:-1] = (o[:-2] + 2 * o[1:-1] + o[2:]) / 4
        return o[::-1]

    def check(self):
        r = self.rel
        v = math.hypot(*r["v"])
        bad = []
        J = []
        for hz in (240, 480):
            Z = np.array([np.concatenate([self.state(i / hz)[k] for k in (1, 2, 3, 4)]) for i in range(int(5 * hz))])
            J.append(np.abs(np.diff(Z, 2, axis=0)).max() * hz * hz)
        # 箱子四角、石球和踏輪軸、地面的距離
        low, gap = 9, 9
        for i in range(0, 12 * 60):
            a, tip, pin, cw, end = self.state(i / 60)
            th = math.atan2(cw[0] - pin[0], -(cw[2] - pin[2]))
            for x, z in ((-1.1, -3.35), (1.1, -3.35), (-1.1, -1.5), (1.1, -1.5)):
                c = pin + [x * math.cos(th) - z * math.sin(th), 0, x * math.sin(th) + z * math.cos(th)]
                low, gap = min(low, c[2]), min(gap, math.hypot(c[0] - WX, c[2] - WZ))
        if low < .75: bad.append(f"箱子碰到底架 {low:.2f}")
        if gap < .3: bad.append(f"箱子碰到絞盤 {gap:.2f}")
        print(f"TRIS check 出手 {r['t']:.2f}s {v:.1f} m/s、動能 {.5 * X.MB * v * v:.0f} J、折點倍數 {J[1] / J[0]:.2f}、箱底最低 {low:.2f} m、離絞盤 {gap:.2f} m", bad or "通過")
        print("TRIS 三角形", sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))


# ---------------------------------------------------------------- 場景：城外的草地，傍晚
HAZE = (.62, .50, .40)


def tree_mesh(seed, tint):
    """闊葉樹：分枝＋一團一團的小葉片（遠景共用網格）。"""
    r = np.random.default_rng(seed)
    bark, leaf = C.paint("tb_bark", (.12, .085, .06), .9, scale=5, micro=.9), G.Nodes("tb_leaf")
    leaf.put(leaf.b.inputs["Base Color"], leaf.mix(leaf.attr("tone"), tuple(x * .30 for x in tint), tint))
    leaf.b.inputs["Roughness"].default_value = .6
    P.fogged(leaf, HAZE, .0013)
    O = [G.flesh([(0, 0, -.2), (.1, 0, 2.2), (.0, .1, 4.8), (.1, 0, 7.5)], [.34, .26, .19, .07], [.34, .26, .19, .07], 10, 3)]
    cl = []
    for i in range(46):
        a, z = r.uniform(0, TAU), r.uniform(3.2, 10.2)
        R = 3.6 * math.sqrt(max(.05, 1 - ((z - 6.3) / 4.6) ** 2)) * r.uniform(.55, 1.)
        c = np.array([R * math.cos(a), R * math.sin(a), z])
        cl.append((c, r.uniform(.55, 1.45)))
        O.append(G.flesh([(0, 0, max(2, z - 2.4)), tuple(c * [.5, .5, 1] - [0, 0, .7]), tuple(c)], [.10, .06, .02], [.10, .06, .02], 6, 2))
    n = 1150
    Pt, Tn = [], []
    for c, R in cl:
        d = unit(r.normal(size=(n, 3)))
        Pt.append(c + d * (R * r.uniform(.55, 1.5, n) * r.random(n) ** .5)[:, None] * [1.1, 1.1, .62])
        Tn.append(np.clip(.45 + .42 * d[:, 2] + r.normal(0, .15, n), 0, 1))
    Pt, Tn = np.concatenate(Pt), np.concatenate(Tn)
    u = unit(r.normal(size=Pt.shape)) * .21
    w = unit(np.cross(u, r.normal(size=Pt.shape))) * .13
    V = np.stack([Pt - u, Pt + w, Pt + u, Pt - w], 1).reshape(-1, 3)
    o = G.obj("tb_leaves", V, np.arange(len(V)).reshape(-1, 4).tolist(), leaf.m, False)
    P.attr(o, "tone", np.repeat(Tn, 4))
    b = P.give(P.join(O), bark)
    return o, b


def castle(parent, loc, s=1.):
    """遠處的石城：城牆、圓塔、城垛、主樓。"""
    e = P.empty("castle", parent, loc)
    e.scale = (s,) * 3
    k = G.Nodes("tb_wall")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b = k.noise(oc, .12, 7, .65), k.noise(oc, 1.1, 6, .7, (1, 1, 2.2))
    c = k.mix(k.rng(a, .3, .7), (.36, .295, .22), (.20, .165, .125))
    k.put(k.b.inputs["Base Color"], k.mix(k.rng(b, .45, .66, 0, .6), c, (.19, .165, .135)))
    k.b.inputs["Roughness"].default_value = .9
    k.put(k.b.inputs["Normal"], k.bump(b, .6, .3))
    br = k.N.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value, br.inputs["Mortar Size"].default_value, br.inputs["Row Height"].default_value, br.inputs["Brick Width"].default_value = 1., .05, .62, 1.35
    for n_, v in (("Color1", (.55, .55, .55)), ("Color2", (1., 1., 1.)), ("Mortar", (.24, .24, .24))):
        br.inputs[n_].default_value = (*v, 1)
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(oc, sp.inputs[0])
    cb = k.N.new("ShaderNodeCombineXYZ")
    k.L.new(k.math("ADD", sp.outputs[0], k.math("MULTIPLY", sp.outputs[1], .8)), cb.inputs[0])
    k.L.new(sp.outputs[2], cb.inputs[1])
    k.L.new(cb.outputs[0], br.inputs["Vector"])
    base = k.b.inputs["Base Color"].links[0].from_socket
    drip = k.rng(k.noise(oc, .35, 6, .65, (1, 1, .10)), .48, .70, 0, .55)                           # 往下流的水痕
    k.put(k.b.inputs["Base Color"], k.mix(drip, k.mix(.75, base, br.outputs[0], "MULTIPLY"), (.105, .092, .072)))
    P.fogged(k, HAZE, .0013)
    kd, kr = G.Nodes("tb_dark"), G.Nodes("tb_roof")
    kd.put(kd.b.inputs["Base Color"], (.014, .012, .011))
    ro = kr.N.new("ShaderNodeTexCoord").outputs["Object"]
    kr.put(kr.b.inputs["Base Color"], kr.mix(kr.rng(kr.noise(ro, 1.2, 6, .7), .35, .65), (.055, .060, .075), (.115, .105, .105)))
    for q in (kd, kr):
        P.fogged(q, HAZE, .0013)
    V, F = [], []

    def box(x0, x1, y0, y1, z0, z1):
        i = len(V)
        V.extend([(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])
        F.extend([tuple(i + q for q in f) for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))])

    def tower(x, y, r, h, n=28):
        i = len(V)
        pr = [(r * 1.12, -3), (r, 2.5), (r, h - 2), (r * 1.10, h - 1.4), (r * 1.10, h), (r * .92, h), (r * .92, h - 1)]
        V.extend([(x + q * math.cos(TAU * k_ / n), y + q * math.sin(TAU * k_ / n), z) for q, z in pr for k_ in range(n)])
        F.extend([tuple(i + q for q in f) for f in C.quads(len(pr), n, 0, True)])
        for k_ in range(0, n, 2):
            a0 = TAU * k_ / n
            cx, cy = x + r * 1.01 * math.cos(a0), y + r * 1.01 * math.sin(a0)
            box(cx - .5, cx + .5, cy - .5, cy + .5, h - .1, h + 1.2)
    xs = (-46, -25, -5, 16, 40)
    for x0, x1 in zip(xs, xs[1:]):
        box(x0, x1, -1.4, 1.4, -3, 10)
        for x in np.arange(x0 + 1, x1, 2.4):
            box(x, x + 1.3, -1.5, -.8, 9.9, 11.3)
    for x, h in zip(xs, (15, 14, 17, 14, 16)):
        tower(x, 0, 3.6, h)
    box(-14, 6, 14, 32, -3, 25)
    for x, y in ((-14, 14), (6, 14), (-14, 32), (6, 32)):
        tower(x, y, 2.6, 29)
    for x in np.arange(-13, 6, 2.6):
        box(x, x + 1.4, 13.7, 14.6, 24.9, 26.4)
    o = S.mesh("castle", V, F, k.m, e)
    V, F = [], []
    for x, h in zip(xs, (15, 14, 17, 14, 16)):                                                      # 箭窗
        for z, da in ((h - 4.6, 0), (h - 9., .5), (h - 4.6, -.75)):
            c, s_ = x + 3.55 * math.sin(da), -3.55 * math.cos(da)
            box(c - .20, c + .20, s_ - .16, s_ + .3, z, z + 1.7)
    for x in (-10.5, -6., -1.5, 2.8):
        for z in (15.5, 20.):
            box(x - .45, x + .45, 13.86, 14.2, z, z + 2.2)
    for x in np.arange(-41, 38, 7.):
        box(x - .16, x + .16, -1.55, -1.2, 5.6, 7.2)
    S.mesh("slits", V, F, kd.m, e)
    V, F = [], []
    for x, y, r_, h in ((-14, 14, 2.9, 29), (6, 14, 2.9, 29), (-5, 0, 4.1, 17), (40, 0, 4.1, 16)):      # 圓錐屋頂
        i = len(V)
        n = 28
        V.extend([(x + q * math.cos(TAU * k_ / n), y + q * math.sin(TAU * k_ / n), z) for q, z in ((r_, h + 1.2), (r_ * .52, h + 4.6), (.05, h + 8.6)) for k_ in range(n)])
        F.extend([tuple(i + q for q in f) for f in C.quads(3, n, 0, True)])
    S.mesh("roofs", V, F, kr.m, e)
    return o, e


def scene():
    sc = bpy.context.scene
    _, sun = P.sky([(0., (.86, .60, .38)), (.06, (.74, .57, .43)), (.20, (.34, .43, .54)), (.75, (.060, .135, .29))], (-.84, -.22, .33), 8.2, (1., .72, .42), .44, ((.45, .80, .30), 3.0, (.80, .86, 1.)))
    W = sc.world.node_tree                                                                          # 天上的薄雲：照方向投影到一片平面
    N, L = W.nodes, W.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    src = bg.inputs[0].links[0].from_socket
    tc = next(n for n in N if n.type == "TEX_COORD")
    sp = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Generated"], sp.inputs[0])

    def m(op, a, b):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]
    z = m("ADD", m("MAXIMUM", sp.outputs[2], 0.), .10)
    cb = N.new("ShaderNodeCombineXYZ")
    L.new(m("DIVIDE", sp.outputs[0], z), cb.inputs[0])
    L.new(m("MULTIPLY", m("DIVIDE", sp.outputs[1], z), 1.9), cb.inputs[1])
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value, nz.inputs["Roughness"].default_value, nz.inputs["Distortion"].default_value = .52, 9, .60, .35
    L.new(cb.outputs[0], nz.inputs["Vector"])
    rp = N.new("ShaderNodeMapRange")
    rp.interpolation_type = "SMOOTHSTEP"
    for k_, v in zip(("From Min", "From Max", "To Min", "To Max"), (.47, .70, 0, .80)):
        rp.inputs[k_].default_value = v
    L.new(nz.outputs["Fac"], rp.inputs["Value"])
    mx = N.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    s_ = [x for x in mx.inputs if x.type == "RGBA"]
    L.new(rp.outputs["Result"], mx.inputs[0])
    L.new(src, s_[0])
    s_[1].default_value = (1.0, .76, .54, 1)
    L.new(next(x for x in mx.outputs if x.type == "RGBA"), bg.inputs[0])
    # 地：踩爛的泥地在機器周圍，外面是草
    k = G.Nodes("tb_ground")
    oc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    a, b, f = k.noise(oc, .16, 6), k.noise(oc, 2.2, 8, .68), k.noise(oc, 21, 5, .7)
    mud = k.attr("mud")
    gr = k.mix(k.rng(a, .3, .7), (.075, .095, .028), (.135, .135, .046))
    dirt = k.mix(k.rng(b, .3, .7), (.135, .092, .058), (.255, .185, .120))
    mm = k.rng(k.math("ADD", mud, k.math("MULTIPLY", k.math("SUBTRACT", b, .5), .8)), .35, .65)
    k.put(k.b.inputs["Base Color"], k.mix(mm, gr, dirt))
    k.b.inputs["Roughness"].default_value = .95
    k.put(k.b.inputs["Normal"], k.bump(f, .5, .02, k.bump(b, .8, .07)))
    P.fogged(k, HAZE, .0013)
    n = 220
    g = np.linspace(-1, 1, n + 1)
    g = np.sign(g) * (np.abs(g) * 14 + np.abs(g) ** 5 * 886)
    Xg, Yg = np.meshgrid(g, g, indexing="ij")
    R = np.hypot(Xg, Yg)
    md = np.exp(-(np.maximum(0, np.abs(Xg + 3) - 9.5) / 1.8) ** 2) * np.exp(-(np.maximum(0, np.abs(Yg) - 4.2) / 1.4) ** 2)
    hill = S.smooth(R, 60, 420) * (9 + 11 * np.sin(Xg * .010 + 1.3) * np.cos(Yg * .012 + .4)) + 16 * np.exp(-(((Xg - 232) / 58) ** 2 + ((Yg - 74) / 62) ** 2))
    Zg = hill + .10 * (C.vnoise(np.stack([Xg, Yg, 0 * Xg], -1), .8, 4) - .5) * (.35 + md) - .03
    o = G.obj("ground", np.stack([Xg, Yg, Zg], -1).reshape(-1, 3), [(i * (n + 1) + j, (i + 1) * (n + 1) + j, (i + 1) * (n + 1) + j + 1, i * (n + 1) + j + 1) for i in range(n) for j in range(n)], k.m)
    P.attr(o, "mud", md.ravel())
    # 草：機器周圍稀、外面密
    gm = G.Nodes("tb_grass")
    q = gm.attr("g")
    gm.put(gm.b.inputs["Base Color"], gm.mix(q, gm.mix(gm.attr("tone"), (.060, .085, .020), (.10, .12, .030)), gm.mix(gm.attr("tone"), (.135, .185, .048), (.31, .285, .105))))
    gm.b.inputs["Roughness"].default_value, gm.b.inputs["Specular IOR Level"].default_value = .7, .2
    P.fogged(gm, HAZE, .0013)
    rng = np.random.default_rng(3)
    for cnt, bx, sd, h in ((330000, (-32, 26, -27, 30), 2, (.12, .38)), (200000, (-60, 120, 8, 110), 4, (.25, .65)), (90000, (25, 215, -45, 150), 6, (.5, 1.1))):
        gg = G.grass(cnt, bx, sd, h)
        gg.data.materials.clear()
        gg.data.materials.append(gm.m)
        V, _ = C.arrays(gg)
        V = V.reshape(-1, 5, 3)
        c = V[:, 0, :2]
        mdv = np.exp(-(np.maximum(0, np.abs(c[:, 0] + 3) - 9.5) / 1.8) ** 2) * np.exp(-(np.maximum(0, np.abs(c[:, 1]) - 4.2) / 1.4) ** 2)
        kill = rng.random(len(c)) < mdv * 1.35 - .10
        r = np.hypot(c[:, 0], c[:, 1])
        V[:, :, 2] += (S.smooth(r, 60, 420) * (9 + 11 * np.sin(c[:, 0] * .010 + 1.3) * np.cos(c[:, 1] * .012 + .4)) + 16 * np.exp(-(((c[:, 0] - 232) / 58) ** 2 + ((c[:, 1] - 74) / 62) ** 2)))[:, None] - .03
        V[kill] = (0, 0, -9)
        P.setv(gg, V)
    castle(None, (228, 74, 15.5), 1.2)[1].rotation_euler = (0, 0, math.radians(-72))
    kinds = [tree_mesh(1, (.20, .23, .065)), tree_mesh(2, (.30, .24, .065)), tree_mesh(3, (.15, .20, .060))]
    for i in range(110):
        x, y = rng.uniform(-170, 330), rng.uniform(-60, 210)
        if y < 58 and x < 250 or math.hypot(x - 228, y - 74) < 66 or abs(math.degrees(math.atan2(y + 22, x + 15)) - 21.5) < 11 and x < 235:
            continue
        z0 = float(S.smooth(math.hypot(x, y), 60, 420) * (9 + 11 * math.sin(x * .010 + 1.3) * math.cos(y * .012 + .4)) + 16 * math.exp(-(((x - 232) / 58) ** 2 + ((y - 74) / 62) ** 2)))
        s, a_ = rng.uniform(.8, 1.35), rng.uniform(0, TAU)
        for src_ in kinds[i % 3]:
            d = src_.copy()
            sc.collection.objects.link(d)
            d.location, d.scale, d.rotation_euler = (x, y, z0 - .1), (s, s, s * rng.uniform(.9, 1.15)), (0, 0, a_)
    for kd in kinds:
        for o in kd:
            o.location = (0, -400, -60)
    a = KEEP["a"]
    rt = a.rel["t"]

    def hits(t):
        t = clock(t)
        L = []
        for i in range(3):
            q = .45 + i * .22
            if t > q:
                b = X.ball(a.S, q)
                L.append((t - q, (b[0], -.1, .62), .16))
        if t > rt - .25:
            L.append((t - rt + .25, (1.4, 0, .12), .30))
        return L
    dust = T_.Dust(hits, n=60, ev=6, col=(.66, .53, .39), reach=2.0, life=2.2, seed=3, size=.55, tall=.5)

    tk = G.Nodes("tb_trail")                                                                        # 石球拖著的一道淡塵：遠了也看得到往哪飛
    em, tr, mx_ = tk.N.new("ShaderNodeEmission"), tk.N.new("ShaderNodeBsdfTransparent"), tk.N.new("ShaderNodeMixShader")
    em.inputs[0].default_value, em.inputs[1].default_value = (1., .86, .66, 1), .85
    tk.put(mx_.inputs[0], tk.attr("fade"))
    tk.L.new(tr.outputs[0], mx_.inputs[1])
    tk.L.new(em.outputs[0], mx_.inputs[2])
    tk.L.new(mx_.outputs[0], next(x for x in tk.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    tk.m.surface_render_method = "BLENDED"
    q_ = np.linspace(0, 1, 48)
    trail = S.mesh("trail", np.zeros((48 * 10, 3)), C.quads(48, 10, 0, False), tk.m)
    P.attr(trail, "fade", np.repeat(.30 * (1 - q_) ** 1.4 * np.minimum(1, q_ * 6), 10))
    trail.visible_shadow = False

    def step(t):
        dust.update(t)
        now = clock(t)
        T0 = max(rt, now - .40)
        B_ = np.array([X.ball(a.S, now - (now - T0) * x) for x in q_]) if now > rt + .01 else np.zeros((48, 2)) - 60
        P.setv(trail, C.tubev(np.stack([B_[:, 0] + 1e-4 * q_, 0 * q_, B_[:, 1] + 1e-3 * q_], -1), .055 + .075 * q_, 10).reshape(-1, 3))
        cam = sc.camera
        cam.data.dof.use_dof = False
    return step


KEEP = {}


def make():
    KEEP["a"] = Trebuchet()
    return KEEP["a"]


def swing(t):
    """跟拍：低機位從側後方，手臂揚起時跟著抬頭、出手後往石球飛的方向帶一點。"""
    u, w = G.ss(t, .1, 1.9), G.ss(t, 2.7, 4.5)
    return (-13.5 - 6.5 * u - 11 * w, -19.5 - 11.5 * u - 17 * w, 2.0 + .4 * u + .8 * w), (-3.2 + 5.2 * u + 14. * w, 0, 5.2 + 8.9 * u + 9.5 * w), 24


G.SCENE["Trebuchet"] = scene
G.VIEWS["Trebuchet"] = [((-16.5, -24.5, 2.3), (.5, 0, 9.0), 25), ((5.9, -6.6, 3.3), (.6, 0, 5.2), 34), ((-9.6, -6.4, 2.6), (-4.9, -1.2, 2.3), 35), ((3.2, -4.6, 8.6), (-.3, -.3, 6.5), 45)]
G.MVIEW["Trebuchet"] = swing

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    G._demo("Trebuchet", os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960, make)
