"""登山車＋騎士。車身座標：x 右、y 前、z 上，原點在五通正下方的地面。"""
import math
import bpy, numpy as np
from mathutils import Matrix, Vector
import world as W
import _craft as C
from craft_walker import fuse, coords, setco
from drape import drape, cavity
TAU = 2 * math.pi
RW, FW = Vector((0, -.44, .372)), Vector((0, .80, .372))
BB = Vector((0, 0, .345)); BAR = Vector((0, .54, 1.03)); HW = .385


def weave(k, h=None, f=900., amt=.00035):
    """針織布紋＋大一點的起伏"""
    oc = k.n("TexCoord").outputs["Object"]; w1 = k.n("TexWave"); w1.wave_type = "BANDS"; w1.bands_direction = "DIAGONAL"; w1.inputs["Scale"].default_value = f / 6.283; w1.inputs["Distortion"].default_value = 1.; k.L.new(oc, w1.inputs["Vector"])
    x = k.n("Bump"); x.inputs["Strength"].default_value = .55; x.inputs["Distance"].default_value = 1.; k.L.new(k.math("ADD", k.math("MULTIPLY", w1.outputs["Fac"], amt), k.math("MULTIPLY", k.noise(60, 4, .6, oc), .0022)), x.inputs["Height"]); k.L.new(x.outputs[0], k.b.inputs["Normal"])


def dusty(name, col, rough, mask, amt=.5, metal=0., coat=0., bump=0., scale=16., dust=(.27, .145, .085)):
    """沾了乾土的零件：凹處和下緣較多"""
    k = W.K(name, mask); oc = k.n("TexCoord").outputs["Object"]; f = k.step(k.noise(scale, 7, .68, oc), .62 - amt * .45, .80 - amt * .35)
    k.base(k.mix(k.math("MULTIPLY", f, min(1., .35 + amt)), col, dust), rough); k.L.new(k.fmix(f, rough, .92), k.b.inputs["Roughness"]); k.L.new(k.fmix(f, metal, 0.), k.b.inputs["Metallic"]); k.L.new(k.fmix(f, coat, 0.), k.b.inputs["Coat Weight"]); k.b.inputs["Specular IOR Level"].default_value = .45
    if bump: k.bump(k.noise(scale * 9, 4, .6, oc), bump, .6)
    return k.haze()


def mat(name, col, rough=.5, metal=0., mask=1., coat=0., noise=0., scale=30):
    k = W.K(name, mask)
    c = col
    if noise: c = k.mix(k.ramp(k.noise(scale, 5, .6, k.n("TexCoord").outputs["Object"]), [(.35, (0, 0, 0)), (.65, (1, 1, 1))]), tuple(q * (1 - noise) for q in col), col)
    k.base(c, rough); k.b.inputs["Metallic"].default_value = metal; k.b.inputs["Coat Weight"].default_value = coat
    k.b.inputs["Specular IOR Level"].default_value = .45
    return k.haze()


class Geo:
    """同一個材質的零件併成一個網格"""
    def __init__(s): s.V, s.F, s.n = [], {}, 0

    def add(s, V, F):
        s.V.append(np.asarray(V, float))
        for f in (F if isinstance(F, list) else [F]): s.F.setdefault(f.shape[1], []).append(f + s.n)
        s.n += len(V)

    def tube(s, pts, r, seg=10, cap=True, closed=False):
        p = np.asarray([tuple(q) for q in pts], float); m = len(p); r = np.broadcast_to(r, m)
        if closed: t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        else: t = np.gradient(p, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None] + 1e-12
        u = np.cross(t[0], [0, 0, 1.] if abs(t[0][2]) < .9 else [1., 0, 0]); u /= np.linalg.norm(u); U = []
        for q in t:
            u = u - q * (u @ q); u /= np.linalg.norm(u); U.append(u.copy())
        U = np.array(U); B = np.cross(t, U); a = np.arange(seg) * TAU / seg
        V = (p[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * U[:, None] + np.sin(a)[None, :, None] * B[:, None])).reshape(-1, 3)
        k = m if closed else m - 1
        i = np.arange(k)[:, None] * seg + np.arange(seg); j = np.arange(k)[:, None] * seg + (np.arange(seg) + 1) % seg
        Q = np.stack([i, j, (j + seg) % (m * seg), (i + seg) % (m * seg)], -1).reshape(-1, 4)
        F = [Q]
        if cap and not closed: F += [np.arange(seg)[::-1][None], (np.arange(seg) + (m - 1) * seg)[None]]
        s.add(V, F); return s

    def cyl(s, a, b, r, seg=16, r2=None): return s.tube([a, b], [r, r if r2 is None else r2], seg)

    def box(s, c, sz, R=None):
        c, sz = np.array(c, float), np.array(sz, float) / 2
        V = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * sz
        if R is not None: V = V @ np.array(R).T
        F = np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]])
        s.add(V + c, F); return s

    def ell(s, c, r, seg=18, R=None):
        th, ph = np.meshgrid(np.linspace(0, np.pi, seg // 2 + 1), np.arange(seg) * TAU / seg, indexing="ij")
        V = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1).reshape(-1, 3) * np.array(r)
        if R is not None: V = V @ np.array(R).T
        i = np.arange(seg // 2)[:, None] * seg + np.arange(seg); j = np.arange(seg // 2)[:, None] * seg + (np.arange(seg) + 1) % seg
        s.add(V + np.array(tuple(c)), np.stack([i, i + seg, j + seg, j], -1).reshape(-1, 4)); return s

    def ob(s, name, m, parent=None, smooth=True, bevel=0):
        o = W.mesh(name, np.concatenate(s.V), [np.concatenate(f) for f in s.F.values()], m, None, smooth)
        if smooth:
            o.data.set_sharp_from_angle(angle=math.radians(38))
        if bevel: C.finish(o, bevel)
        o.parent = parent
        return o


def spline(pts, n=24):
    p = np.asarray([tuple(q) for q in pts], float); q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]]); out = []
    for i in range(1, len(q) - 2):
        for t in np.linspace(0, 1, n, endpoint=False):
            a, b, c, d = q[i - 1:i + 3]
            out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out + [q[-2]])


def empty(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(e); e.parent = parent; e.location = loc; return e


def wheel(tag, par, c, M):
    w = empty(tag, par, c)
    a = np.linspace(0, TAU, 73)[:-1]; circ = lambda R, x=0.: np.stack([np.full(72, x), R * np.cos(a), R * np.sin(a)], 1)
    g = Geo(); g.tube(circ(.342), .029, 14, closed=True)
    for k in range(66):                                     # 胎塊
        t = k * TAU / 66
        for x, rr, w_, l in ((-.011, .374, .013, .014), (.011, .374, .013, .014), (-.027, .363, .010, .012), (.027, .363, .010, .012)):
            tt = t + (TAU / 132 if abs(x) > .02 else (0 if x < 0 else TAU / 264)); R = np.array(Matrix.Rotation(tt, 3, "X")) @ np.array(Matrix.Rotation(-x * 26 if abs(x) > .02 else 0, 3, "Y"))
            g.box((x, -rr * math.sin(tt), rr * math.cos(tt)), (w_, l, .012), R)
    g.ob(tag + "tyre", M["tyre"], w)
    g = Geo().tube(circ(.308, .010), .008, 8, closed=True).tube(circ(.308, -.010), .008, 8, closed=True).tube(circ(.302), .009, 8, closed=True); g.ob(tag + "rim", M["black"], w)
    g = Geo()
    for k in range(32):
        t = k * TAU / 32; x = .026 * (1 if k % 2 else -1); t2 = t + (.55 if k % 4 < 2 else -.55)
        g.cyl((x, .024 * math.cos(t2), .024 * math.sin(t2)), (0, .302 * math.cos(t), .302 * math.sin(t)), .0013, 5)
    g.ob(tag + "spoke", M["steel"], w)
    Geo().cyl((-.05, 0, 0), (.05, 0, 0), .017).cyl((-.03, 0, 0), (-.023, 0, 0), .03).cyl((.023, 0, 0), (.03, 0, 0), .03).ob(tag + "hub", M["accent"], w)
    g = Geo()                                               # 碟盤
    g.tube(np.stack([np.full(72, -.045), .088 * np.cos(a), .088 * np.sin(a)], 1), .005, 6, closed=True)
    for k in range(6): t = k * TAU / 6; g.cyl((-.045, .02 * math.cos(t), .02 * math.sin(t)), (-.045, .086 * math.cos(t + .4), .086 * math.sin(t + .4)), .003, 6)
    g.ob(tag + "disc", M["steel"], w)
    return w


POLE = [.80, -.55, -.05]      # 手肘朝向；真實化版在建好後改成往下夾


def joints(c=0., lean=0., hy=0., pov=False):
    """騎姿：c 0＝站高、1＝蹲低。回傳骨頭頭尾"""
    hip = Vector((lean * .12, -.40 - .08 * c, 1.03 - .16 * c)); ch = Vector((lean * .06, -.01 - .02 * c, 1.27 - .17 * c)); nk = ch + Vector((0, .135, .075))
    J = dict(pelvis=(hip + Vector((0, -.06, -.02)), hip + Vector((0, .05, .05))), spine=(hip + Vector((0, .05, .05)), ch - Vector((0, .08, .06))), chest=(ch - Vector((0, .08, .06)), nk))
    for sx, n in ((-1, "L"), (1, "R")):
        sh = ch + Vector((sx * .185, .06, .035)); hd = Vector((sx * .335, .47, 1.075))
        el, h2 = C.ik(sh, hd, .30, .27, (sx * POLE[0], POLE[1], POLE[2])); J["ua" + n] = (sh, el); J["fa" + n] = (el, h2)
        ft = Vector((sx * .135, (.165 if sx < 0 else -.165) - .045, .455)); hj = hip + Vector((sx * .095, 0, -.03))
        kn, f2 = C.ik(hj, ft, .43, .42, (sx * .42, 1., .15)); J["th" + n] = (hj, kn); J["sh" + n] = (kn, f2)
    J["head"] = (nk + Vector((0, .02, 0)), nk + Vector((0, .10, .11)))
    return J


def hand(sx, M, par):
    """握把的手套：四指繞過握把、拇指在下，關節上有色塊"""
    ax = np.array([.0, .54, 1.045]); g = Geo(); kn = Geo()
    for i in range(4):
        x = sx * (.300 + .0215 * i); r = .0118 - .0006 * abs(i - 1); L = (1, 1.08, 1.04, .9)[i]
        th = np.linspace(2.75, 2.75 - 3.9 * L, 12); R = .0300
        p = np.stack([np.full(12, x), ax[1] + R * -np.cos(th) * 1.05, ax[2] + R * np.sin(th)], 1); g.tube(p, r, 10); g.ell(p[0], (r, r, r)); g.ell(p[-1], (r, r, r))
        kn.ell(p[2] + np.array([0, .000, .0085]), (.0088, .013, .0068), 12); kn.ell(p[5] + np.array([0, .007, .006]), (.0078, .008, .0065), 12)
    pc = np.array([sx * .331, ax[1] - .052, ax[2] + .010])
    R = np.array(Matrix.Rotation(.35, 3, "X")); g.ell(pc, (.046, .046, .022), 20, R); g.ell(pc + (0, -.038, -.012), (.036, .036, .024), 20, R)
    g.tube(spline([pc + (-sx * .030, -.01, -.012), (sx * .283, ax[1] - .018, ax[2] - .030), (sx * .285, ax[1] + .016, ax[2] - .034)], 6), .0125, 10)
    g.tube([pc + (0, -.05, -.016), pc + (sx * .012, -.085, -.032)], [.030, .022], 16)
    o = g.ob("hand", M["glove"]); o = fuse([o], "hand", .0036, 3, M["glove"]); o.parent = par
    k = kn.ob("knuckle", M["knuckle"], par)
    cf = Geo().tube([pc + (0, -.078, -.026), pc + (sx * .003, -.098, -.034)], [.0335, .0340], 20).ob("cuff", M["cuff"], par)
    cf.hide_render = True; return [o, k, cf]


class Rider:
    def _glove(s, tag, mask):
        k = W.K(tag + "glove", mask); oc = k.n("TexCoord").outputs["Object"]; v = k.n("TexVoronoi"); v.inputs["Scale"].default_value = 420; k.L.new(oc, v.inputs["Vector"]); f = k.noise(55, 5, .65, oc)
        k.base(k.mix(k.step(f, .45, .75), (.022, .023, .027), (.062, .060, .060)), .82); k.b.inputs["Sheen Weight"].default_value = .2; k.bump(k.math("ADD", k.math("MULTIPLY", v.outputs["Distance"], .45), f), .0022, .75); return k.haze()

    def __init__(s, tag, jersey, band, helmet, accent, knuckle, shoe, pov=False, mask=1.):
        s.tag = tag
        M = s.M = dict(tyre=dusty(tag + "tyre", (.020, .019, .018), .82, mask, .30, bump=.0012, scale=26, dust=(.17, .095, .058)), black=mat(tag + "blk", (.014, .014, .016), .38, .2, coat=.3, mask=mask), steel=mat(tag + "steel", (.5, .5, .5), .3, 1., mask=mask),
                       accent=mat(tag + "acc", accent, .3, .4, coat=.4, mask=mask), frame=dusty(tag + "frame", (.022, .026, .034), .30, mask, .30, .35, .7, scale=9), glove=s._glove(tag, mask),
                       knuckle=mat(tag + "kn", knuckle, .55, mask=mask), cuff=mat(tag + "cuff", (.05, .05, .055), .7, mask=mask), skin=mat(tag + "skin", (.45, .24, .15), .5, mask=mask), shoe=dusty(tag + "shoe", shoe, .55, mask, .36, bump=.0006, scale=20), sole=dusty(tag + "sole", (.62, .62, .60), .7, mask, .55, scale=18),
                       grip=mat(tag + "grip", (.012, .012, .013), .8, mask=mask), vis=mat(tag + "vis", (.05, .03, .02), .08, .5, mask=mask), strap=mat(tag + "strap", (.03, .03, .033), .6, mask=mask))
        s.root = empty(tag); s.bike = empty(tag + "bike", s.root); s.steer = empty(tag + "steer", s.bike)
        s.fw = wheel(tag + "fw", s.steer, FW, M); s.rw = wheel(tag + "rw", s.bike, RW, M)
        V = Vector; ht, hb, st = V((0, .455, .93)), V((0, .505, .80)), V((0, -.17, .70))
        g = Geo(); g.cyl(ht + (ht - hb) * .12, hb, .027, 20).tube(spline([hb + V((0, -.01, .02)), V((0, .28, .56)), BB + V((0, .03, .02))], 8), .029, 16).tube(spline([ht - V((0, 0, .02)), V((0, .15, .80)), st - V((0, 0, .04))], 8), .021, 14)
        g.cyl(BB, st, .019, 14).cyl(BB - V((.045, 0, 0)), BB + V((.045, 0, 0)), .026, 18)
        for sx in (-1, 1):
            g.tube(spline([BB + V((sx * .03, -.03, .04)), V((sx * .055, -.25, .39)), RW + V((sx * .068, 0, 0))], 6), .012, 10).tube(spline([st + V((sx * .02, .03, -.07)), V((sx * .05, -.27, .58)), RW + V((sx * .068, 0, 0))], 6), .010, 10)
        g.ob(tag + "frame", M["frame"], s.bike)
        Geo().cyl((0, .02, .60), (0, .21, .70), .024, 16).ob(tag + "shock", M["accent"], s.bike)
        Geo().tube(np.stack([.028 * np.cos(np.linspace(0, 44, 220)), np.linspace(.04, .19, 220) - .008 * np.sin(np.linspace(0, 44, 220)), np.linspace(.61, .69, 220) + .026 * np.sin(np.linspace(0, 44, 220))], 1), .0035, 6).ob(tag + "coil", M["black"], s.bike)
        Geo().cyl(st, (0, -.20, .82), .0145, 14).ob(tag + "post", M["black"], s.bike)
        sd = Geo().ell((0, -.27, .845), (.068, .10, .022), 20).ell((0, -.14, .848), (.026, .12, .018), 20).ob("sd", M["black"]); fuse([sd], tag + "saddle", .006, 6, M["black"]).parent = s.bike
        s.crank = empty(tag + "crank", s.bike, BB)
        g = Geo()
        for sx, q in ((-1, 1), (1, -1)):
            g.tube([(sx * .055, 0, 0), (sx * .075, .165 * q, 0)], [.014, .010], 10); 
        a = np.linspace(0, TAU, 61)[:-1]; g.tube(np.stack([0 * a + .045, .066 * np.cos(a), .066 * np.sin(a)], 1), .005, 6, closed=True)
        for k in range(5): g.cyl((.045, 0, 0), (.045, .066 * math.cos(k * TAU / 5), .066 * math.sin(k * TAU / 5)), .006, 6)
        g.ob(tag + "cr", M["black"], s.crank)
        g = Geo()
        for sx, q in ((-1, 1), (1, -1)): g.box((sx * .135, .165 * q, 0), (.10, .095, .016))
        g.ob(tag + "ped", M["accent"], s.crank, bevel=.003)
        g = Geo()
        for i in range(8): g.tube(np.stack([0 * a + .03 + .0042 * i, RW.y + (.078 - .0075 * i) * np.cos(a), RW.z + (.078 - .0075 * i) * np.sin(a)], 1), .0022, 5, closed=True)
        g.cyl((.045, RW.y + .05, RW.z + .05), (.045, .02, BB.z + .066), .0035, 6).cyl((.045, RW.y + .02, RW.z - .07), (.045, .0, BB.z - .066), .0035, 6).ob(tag + "cass", M["steel"], s.bike)
        # 前叉、把手
        g = Geo(); g2 = Geo(); g3 = Geo()
        for sx in (-1, 1):
            top = V((sx * .064, .478, .88)); ax = FW + V((sx * .064, -.012, .0)); mid = top.lerp(ax, .52)
            g2.cyl(top, mid, .0175, 16); g.cyl(mid + (top - mid) * .06, ax, .0225, 16); g3.cyl(top - V((0, 0, .0)), top + V((0, -.008, .020)), .0205, 18); g.cyl(top + V((0, -.008, .018)), top + V((0, -.010, .024)), .012, 14)
        g.box((0, .482, .875), (.165, .055, .032)); g.cyl((0, .505, .80), (0, .447, .985), .021, 16); g.box((0, .495, 1.005), (.046, .09, .045))
        g.tube(np.stack([.064 * np.cos(np.linspace(0, np.pi, 14)), np.full(14, FW.y - .055), .69 + .055 * np.sin(np.linspace(0, np.pi, 14))], 1), .011, 10)
        g.ob(tag + "fork", M["black"], s.steer, bevel=.002); g2.ob(tag + "stan", mat(tag + "gold", (.35, .16, .05), .18, 1., mask=mask), s.steer); g3.ob(tag + "caps", M["accent"], s.steer)
        bar = spline([(-HW, .51, 1.047), (-.24, .53, 1.045), (-.10, .54, 1.012), (0, .54, 1.008), (.10, .54, 1.012), (.24, .53, 1.045), (HW, .51, 1.047)], 6)
        Geo().tube(bar, .0145, 14).ob(tag + "bar", M["black"], s.steer)
        g, h, l = Geo(), Geo(), Geo()
        for sx in (-1, 1):
            g.cyl((sx * .272, .532, 1.046), (sx * .392, .509, 1.047), .0175, 16)
            for x in (.268, .392): h.cyl((sx * x, .532 - (x - .268) * .185, 1.046), (sx * (x + .010), .531 - (x - .268) * .185, 1.046), .0205, 18)
            l.cyl((sx * .192, .536, 1.043), (sx * .210, .534, 1.045), .0195, 18)
            l.box((sx * .225, .555, 1.036), (.05, .030, .026)); l.tube(spline([(sx * .215, .57, 1.034), (sx * .25, .600, 1.024), (sx * .335, .592, 1.018)], 6), .0052, 8)
            l.tube(spline([(sx * .205, .57, 1.036), (sx * .13, .68, 1.06), (sx * .03, .66, .99), (sx * .02, .56, .90)], 10), .0030, 7); l.tube(spline([(sx * .19, .56, 1.03), (sx * .10, .645, 1.10), (-sx * .02, .64, 1.01), (-sx * .03, .52, .86)], 10), .0026, 7)
        for i in range(15): g.tube([(sx_ * (.282 + .0068 * i), .530 - .0068 * i * .185, 1.046) for sx_ in (-1,)] + [(-(.2845 + .0068 * i), .5296 - .0068 * i * .185, 1.046)], .0192, 16); g.tube([(.282 + .0068 * i, .530 - .0068 * i * .185, 1.046), (.2845 + .0068 * i, .5296 - .0068 * i * .185, 1.046)], .0192, 16)
        g.ob(tag + "grip", M["grip"], s.steer); h.ob(tag + "lock", M["accent"], s.steer); l.ob(tag + "lever", M["black"], s.steer, bevel=0)
        s.hands = hand(-1, M, s.steer) + hand(1, M, s.steer)
        s.pov = pov; s.body = []
        s._body(jersey, band, helmet, mask)
        if pov: s._povarms(jersey, mask)

    def _body(s, jersey, band, helmet, mask):
        J = joints(.35); M = s.M; tag = s.tag; V = Vector
        def limb(a, b, r0, r1, n=7): return Geo().tube([a.lerp(b, t) for t in np.linspace(0, 1, n)], np.linspace(r0, r1, n), 18).ell(a, (r0,) * 3).ell(b, (r1,) * 3)
        # 上衣
        ps = []
        a, b = J["pelvis"][1], J["chest"][1]
        for t in np.linspace(-.10, .97, 20):
            rx, rz = (float(np.interp(t, (-.10, .10, .32, .55, .78, .97), v)) for v in ((.136, .138, .146, .165, .181, .136), (.104, .105, .109, .116, .114, .086)))
            p = a.lerp(b, t); q = (b - a).to_track_quat("Z", "X").to_matrix(); ps.append(Geo().ell(p, (rz, rx, .13), 24, q).ob("p", None))
        ps.append(Geo().cyl(b - V((0, .02, .02)), b + V((0, .045, .045)), .062, 18).ob("p", None))
        for n in "LR":
            e, h = J["fa" + n]; w = e.lerp(h, .90)
            ps.append(limb(J["ua" + n][0], J["ua" + n][1], .058, .047).ob("p", None)); ps.append(limb(e, w, .046, .034).ob("p", None))
        bones = {k: J[k] for k in ("spine", "chest", "uaL", "uaR", "faL", "faR")}; bones["pelvis"] = J["pelvis"]
        k = W.K(tag + "jersey", mask); bt = k.attr("bt"); r = k.math("MULTIPLY", k.step(bt, .520, .526), k.math("SUBTRACT", 1., k.step(bt, .714, .720))); pin_ = k.math("ADD", k.math("MULTIPLY", k.step(bt, .500, .504), k.math("SUBTRACT", 1., k.step(bt, .511, .515))), k.math("MULTIPLY", k.step(bt, .725, .729), k.math("SUBTRACT", 1., k.step(bt, .736, .740)))); c = k.mix(r, k.mix(pin_, jersey, tuple(q * .30 for q in jersey)), band); c = k.mix(k.step(bt, .984, .990), c, (.03, .03, .035)); am = k.attr("arm"); c = k.mix(k.step(am, .35, .45), c, jersey); c = k.mix(k.math("MULTIPLY", k.step(am, .30, .36), k.math("SUBTRACT", 1., k.step(am, .46, .52))), c, tuple(q * .30 for q in jersey)); f = k.attr("fold")
        k.base(k.mix(k.math("MULTIPLY", f, .55), c, tuple(q * .25 for q in jersey)), .78); k.b.inputs["Sheen Weight"].default_value = .25
        weave(k); m = k.haze()

        def shape(o):
            v, n = C.arrays(o); ax = np.array((b - a).normalized()); t = (v - np.array(a)) @ ax / (b - a).length
            arm = np.zeros(len(v)); u = np.zeros(len(v))
            for q in "LR":
                for j, (h0, t0) in enumerate((J["ua" + q], J["fa" + q])):
                    p0, d = np.array(h0), np.array(t0 - h0); L = np.linalg.norm(d); uu = (v - p0) @ d / L / L; dd = np.linalg.norm(v - p0 - np.clip(uu, 0, 1)[:, None] * d, axis=1)
                    k_ = (dd < .095) & (np.abs(v[:, 0]) > .19); u = np.where(k_, uu + j, u); arm = np.maximum(arm, k_)
            side = np.abs(v[:, 0]); W_ = lambda nm, x: o.data.attributes.new(nm, "FLOAT", "POINT").data.foreach_set("value", np.asarray(x, "f"))
            pin = np.maximum(np.maximum(W.ss(1.80, 1.90, u) * arm, W.ss(.93, .99, t) * (1 - arm)), .6 * W.ss(-.02, -.12, t) * (1 - arm)); pin = np.where((arm > 0) & (u < 1.8), 0, pin)
            setco(o, v + n * (.004 + .016 * (1 - arm) * W.ss(.4, -.05, t))[:, None]); W_("fold", drape(o, "jersey", pin, .060, .012, 40, .8, 9., 2.5))
            W_("bt", t); W_("arm", arm.astype(float))
        jo, ja = C.skin(tag + "jersey", ps, bones, m, .017, 5, shape); ja.parent = s.bike; jo.modifiers.new("ss", "SUBSURF").render_levels = 2
        # 褲子
        ps = [Geo().ell(J["pelvis"][0].lerp(J["pelvis"][1], .4), (.140, .116, .108), 24).ob("p", None)]
        for n in "LR":
            kn, f2 = J["sh" + n]
            ps.append(limb(J["th" + n][0], J["th" + n][1], .088, .062).ob("p", None)); ps.append(limb(kn, kn.lerp(f2, .93), .060, .046).ob("p", None))
        k = W.K(tag + "pants", mask); fo = k.attr("fold"); k.base(k.mix(k.math("MULTIPLY", fo, .7), (.026, .027, .032), (.007, .007, .008)), .8); k.b.inputs["Sheen Weight"].default_value = .04; weave(k, f=1100.); m = k.haze()

        def shape2(o):
            v, n = C.arrays(o); u = np.zeros(len(v))
            for q in "LR":
                for j, (h0, t0) in enumerate((J["th" + q], J["sh" + q])):
                    p0, d = np.array(h0), np.array(t0 - h0); L2 = d @ d; uu = np.clip((v - p0) @ d / L2, 0, 1); dd = np.linalg.norm(v - p0 - uu[:, None] * d, axis=1); u = np.where(dd < .11, uu + j, u)
            pin = np.maximum(W.ss(1.84, 1.92, u), W.ss(.0, .05, (v - np.array(J["pelvis"][0].lerp(J["pelvis"][1], .4))) @ np.array((J["pelvis"][1] - J["pelvis"][0]).normalized()) - .02) * (u < .12))
            setco(o, v + n * .005); f = drape(o, "pants", pin, .10, .022, 40, .8, 9., 2.5); o.data.attributes.new("fold", "FLOAT", "POINT").data.foreach_set("value", f.astype("f")); v, n = C.arrays(o); ax = np.array((b - a).normalized()); t = (v - np.array(a)) @ ax / (b - a).length; setco(o, v - n * (.040 * W.ss(-.13, .0, t))[:, None])
        po, pa = C.skin(tag + "pants", ps, {k_: J[k_] for k_ in ("pelvis", "thL", "thR", "shL", "shR")}, m, .017, 5, shape2); pa.parent = s.bike; po.modifiers.new("ss", "SUBSURF").render_levels = 2
        s.ja, s.pa = ja, pa
        # 鞋
        g, g2 = Geo(), Geo()
        for sx, q in ((-1, 1), (1, -1)):
            y = .165 * q; g.ell((sx * .135, y + .045, .395), (.043, .095, .034), 20).ell((sx * .135, y - .055, .415), (.038, .055, .052), 20).ell((sx * .135, y - .045, .455), (.040, .046, .045), 18)
            g2.ell((sx * .135, y + .005, .366), (.046, .150, .013), 20)
        o = fuse([g.ob("sh", M["shoe"])], tag + "shoe", .006, 4, M["shoe"]); o.parent = s.bike; s2 = g2.ob(tag + "sole", M["sole"], s.bike)
        # 頭（自己一個節點）
        s.head = empty(tag + "head", s.bike); H = Geo()
        k = W.K(tag + "helmet", mask); tc = k.n("TexCoord").outputs["Object"]; sp = k.n("SeparateXYZ"); k.L.new(tc, sp.inputs[0])
        ab = k.math("ABSOLUTE", sp.outputs[0]); st = k.math("LESS_THAN", k.math("ABSOLUTE", k.math("SUBTRACT", ab, .052)), .014); k.base(k.mix(st, helmet[0], helmet[1]), .25); k.b.inputs["Coat Weight"].default_value = .6; hm = k.haze()
        th, ph = np.meshgrid(np.linspace(0, 1.86, 20), np.arange(40) * TAU / 40, indexing="ij")
        rr = 1 + .035 * np.maximum(0, np.cos(ph * 2)) * np.sin(th); y = np.sin(th) * np.sin(ph) * .142 * rr; x = np.sin(th) * np.cos(ph) * .112 * rr; z = np.cos(th) * .128
        z = z + np.where(z < 0, .35 * z * (np.sin(ph) > .2) * -1, 0) + .008 * np.abs(np.sin(x / .112 * 7)) * (th < 1.3)
        i = np.arange(19)[:, None] * 40 + np.arange(40); j = np.arange(19)[:, None] * 40 + (np.arange(40) + 1) % 40
        ho = W.mesh(tag + "helm", np.stack([x, y, z], -1).reshape(-1, 3), np.stack([i, i + 40, j + 40, j], -1).reshape(-1, 4), hm); md = ho.modifiers.new("s", "SOLIDIFY"); md.thickness = .014; ho.modifiers.new("ss", "SUBSURF").render_levels = 1; ho.parent = s.head
        vt = Geo()
        for xx in (-.084, -.044, 0., .044, .084):
            for y0 in (-.098, -.036, .030):
                zz = .128 * math.sqrt(max(0, 1 - (xx / .112) ** 2 - (y0 / .142) ** 2)); nn = Vector((xx / .112 ** 2, y0 / .142 ** 2, zz / .128 ** 2)).normalized(); vt.ell(Vector((xx, y0, zz)) + nn * .0045, (.0125, .0265, .0075), 14, nn.to_track_quat("Z", "Y").to_matrix())
        vt.ob(tag + "vent", M["black"], s.head)
        Geo().ell((0, .02, -.055), (.078, .092, .10), 24).ob(tag + "face", M["skin"], s.head); Geo().cyl((0, -.01, -.085), (0, -.07, -.21), .056, 22).ell((0, -.035, -.055), (.084, .080, .072), 24).ob(tag + "neck", M["glove"], s.head)
        a = np.linspace(0, TAU, 49)[:-1]; Geo().add(*band_ring(.119, .150, -.012, .017)) or None
        g = Geo(); g.add(*band_ring(.1165, .1475, -.010, .024)); g.ob(tag + "strap", M["strap"], s.head)
        Geo().ell((0, .105, -.030), (.080, .035, .040), 20).ob(tag + "gog", M["vis"], s.head)
        g = Geo(); ug = np.linspace(-1, 1, 13); 
        va = np.stack([.098 * ug, .125 + .02 * (1 - ug ** 2), .040 + .030 * (1 - ug ** 2)], 1); vb = np.stack([.080 * ug, .215 + .02 * (1 - ug ** 2), .050 + .028 * (1 - ug ** 2)], 1); g.add(np.concatenate([va, vb]), np.stack([np.arange(12), np.arange(12) + 1, np.arange(12) + 14, np.arange(12) + 13], 1))
        o = g.ob(tag + "visor", M["black"], s.head); o.modifiers.new("s", "SOLIDIFY").thickness = .006
        s.body = [jo, po, o, ho] + [c for c in s.head.children]
        s.legs = [bpy.data.objects[tag + "shoe"], bpy.data.objects[tag + "sole"], po]

    def _povarms(s, jersey, mask):
        """第一人稱的袖子：每格不變形，從手腕往鏡頭兩側放樣，真的皺褶"""
        s.arms = []
        k = W.K(s.tag + "sleeve", mask); f = k.attr("fold"); k.base(k.mix(k.math("MULTIPLY", f, .6), jersey, tuple(q * .3 for q in jersey)), .8); k.b.inputs["Sheen Weight"].default_value = .3; weave(k); m = k.haze()
        for sx in (-1, 1):
            c = spline([(sx * .333, .425, 1.022), (sx * .385, .33, 1.000), (sx * .50, .20, .985), (sx * .60, .06, .99), (sx * .60, -.16, 1.05)], 14); n = len(c); u = np.linspace(0, 1, n); a = np.arange(26) * TAU / 26
            t = np.gradient(c, axis=0); t /= np.linalg.norm(t, axis=1)[:, None]; b = np.cross(t, [0, 0, 1.]); b /= np.linalg.norm(b, axis=1)[:, None]; w = np.cross(b, t)
            r0 = np.interp(u, [0, .05, .2, .5, 1], [.049, .060, .078, .098, .118]); U, A = np.meshgrid(u, a, indexing="ij")
            R = r0[:, None] * (1 + .04 * np.sin(2 * A)) * 1.06
            V = c[:, None] + R[..., None] * (np.cos(A)[..., None] * b[:, None] + np.sin(A)[..., None] * w[:, None]); i = np.arange(n - 1)[:, None] * 26 + np.arange(26); j = np.arange(n - 1)[:, None] * 26 + (np.arange(26) + 1) % 26
            o = W.mesh(s.tag + "sleeve" + str(sx), V.reshape(-1, 3), np.stack([i, j, j + 26, i + 26], -1).reshape(-1, 4), m, None, True); pin = np.maximum(W.ss(.05, .015, U), W.ss(.97, .995, U)).ravel()
            fo = drape(o, "sleeve" + "LR"[sx > 0], pin, .10, (.003 + .022 * W.ss(.04, .22, U)).ravel(), 45, .8, 9., 2.5); o.data.attributes.new("fold", "FLOAT", "POINT").data.foreach_set("value", fo.astype("f")); o.parent = s.bike; o.modifiers.new('ss', 'SUBSURF').render_levels = 2; s.arms.append(o)

    def show(s, pov):
        """pov=True：只留車、手、第一人稱袖子"""
        for o in s.body + s.legs: o.hide_render = pov
        for o in getattr(s, "arms", []): o.hide_render = not pov

    def update(s, M, roll, steer, c, lean, hy, t):
        s.root.matrix_world = M
        for w in (s.fw, s.rw): w.rotation_euler = (-roll, 0, 0)
        # 轉向軸：頭管
        ax = Vector((0, -.06, .19)).normalized(); p = Vector((0, .50, .82))
        s.steer.matrix_local = Matrix.Translation(p) @ Matrix.Rotation(steer, 4, ax) @ Matrix.Translation(-p)
        J = joints(c, lean)
        C.pose(s.ja, {k: J[k] for k in ("spine", "chest", "uaL", "uaR", "faL", "faR", "pelvis")}); C.pose(s.pa, {k: J[k] for k in ("pelvis", "thL", "thR", "shL", "shR")})
        s.head.matrix_local = Matrix.Translation(J["head"][1] + Vector((0, .045, .085))) @ Matrix.Rotation(hy, 4, "Z") @ Matrix.Rotation(-.10, 4, "X")


def band_ring(rx, ry, z, h):
    a = np.linspace(0, TAU, 49)[:-1]; n = 48
    V = np.concatenate([np.stack([rx * np.cos(a) * q, ry * np.sin(a) * q, np.full(n, z + dz) - .02 * np.sin(a)], 1) for dz, q in ((-h / 2, 1.), (h / 2, .985))])
    i = np.arange(n); j = (i + 1) % n
    return V, np.stack([i, j, j + n, i + n], 1)
