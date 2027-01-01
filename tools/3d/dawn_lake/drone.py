"""四軸空拍機：自己設計的外形，沒有任何品牌標誌。機頭朝 +Y，翼展約 1.0 m。"""
import math, bpy, numpy as np
from nature import mesh, tubeF, tubev, TAU
from _craft import vnoise

def _loft(name, ys, hw, zt, zb, mat, e=3.2, seg=56, par=None):
    a = np.linspace(0, TAU, seg, endpoint=False); c, s = np.cos(a), np.sin(a); p = 2 / e
    x = np.sign(c) * np.abs(c) ** p; z = np.sign(s) * np.abs(s) ** p; V = []
    for y, w, t, b in zip(ys, hw, zt, zb): V.append(np.stack([x * w, 0 * x + y, (t + b) / 2 + z * (t - b) / 2], -1))
    n = len(ys); V = np.concatenate(V); c0 = V[:seg].mean(0); c1 = V[-seg:].mean(0); k = np.arange(seg); b = (n - 1) * seg
    F = tubeF(n, seg)[:, ::-1]
    o = mesh(name, np.r_[V, c0[None], c1[None]], [F, np.r_[np.stack([k, (k + 1) % seg, 0 * k + n * seg], -1), np.stack([b + (k + 1) % seg, b + k, 0 * k + n * seg + 1], -1)]], mat)
    o.parent = par; return o

def _cyl(name, p0, p1, r0, r1, mat, par, seg=32, bev=.0015):
    P = np.array([p0, p1], float); T = tubev(P, [r0, r1], seg).reshape(-1, 3); k = np.arange(seg)
    o = mesh(name, np.r_[T, P], [tubeF(2, seg), np.r_[np.stack([(k + 1) % seg, k, 0 * k + 2 * seg], -1), np.stack([seg + k, seg + (k + 1) % seg, 0 * k + 2 * seg + 1], -1)]], mat)
    o.parent = par
    if bev: b = o.modifiers.new("b", "BEVEL"); b.width = bev; b.segments = 2; b.limit_method = "ANGLE"
    return o

def _box(name, c, s, mat, par, bev=.004, rot=(0, 0, 0)):
    v = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * np.array(s) / 2
    o = mesh(name, v, np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]), mat, smooth=True)
    o.location = c; o.rotation_euler = rot; o.parent = par
    b = o.modifiers.new("b", "BEVEL"); b.width = bev; b.segments = 3; b.harden_normals = True
    return o

def build(M):
    """M：材質字典 shell, dark, metal, glass, prop, red, green, white"""
    R = bpy.data.objects.new("drone", None); bpy.context.scene.collection.objects.link(R)
    y = np.array([-.205, -.200, -.185, -.14, -.05, .06, .14, .18, .200, .206])
    _loft("body", y, [.030, .046, .058, .068, .074, .073, .064, .052, .036, .022], [.020, .034, .043, .052, .058, .056, .046, .034, .020, .008],
          [-.012, -.022, -.030, -.036, -.040, -.040, -.036, -.030, -.022, -.012], M["shell"], par=R)
    # 電池蓋：後上方一塊，留一圈縫
    yb = np.array([-.197, -.192, -.15, -.06, .008, .014]); _loft("bat_gap", yb, [.040, .0465, .0505, .0535, .053, .046], [.040, .048, .0565, .0625, .0605, .052], [.0] * 6, M["dark"], e=5, par=R)
    yb = np.array([-.194, -.189, -.15, -.06, .004, .010]); _loft("bat", yb, [.037, .0435, .0478, .0508, .050, .043], [.042, .051, .0600, .0660, .0640, .055], [.0] * 6, M["shell"], e=5, par=R)
    for i in range(4): _box("led%d" % i, (-.018 + i * .012, -.115, .0632), (.006, .003, .002), M["white"], R, .0006)
    _cyl("btn", (0, -.09, .060), (0, -.09, .0665), .008, .008, M["dark"], R)
    for s in (-1, 1):
        for i in range(6): _box("vent", (s * .0715, -.02 - i * .012, .012), (.006, .005, .022), M["dark"], R, .001, (0, s * -.12, .25 * s))
        _cyl("eye", (s * .030, .170, .012), (s * .031, .2015, .010), .0125, .0115, M["dark"], R); _cyl("eyeg", (s * .031, .199, .010), (s * .031, .2035, .010), .0088, .0075, M["glass"], R)
        _cyl("beye", (s * .022, .03, -.038), (s * .022, .03, -.044), .009, .008, M["glass"], R)
    # 雲台與鏡頭
    _box("gm", (0, .140, -.044), (.044, .040, .014), M["dark"], R); _cyl("gy", (0, .140, -.050), (0, .140, -.066), .014, .014, M["metal"], R)
    _box("ga", (.030, .140, -.082), (.009, .022, .046), M["shell"], R); _box("gt", (.012, .140, -.066), (.044, .022, .009), M["shell"], R)
    g = bpy.data.objects.new("gimbal", None); bpy.context.scene.collection.objects.link(g); g.parent = R; g.location = (0, .146, -.092)
    _box("cam", (0, 0, 0), (.046, .050, .040), M["shell"], g, .008); _cyl("lens", (0, .02, 0), (0, .038, 0), .0175, .0165, M["dark"], g); _cyl("lring", (0, .0372, 0), (0, .0395, 0), .0165, .0155, M["metal"], g)
    _cyl("lg", (0, .036, 0), (0, .0402, 0), .0125, .010, M["glass"], g)
    props = []
    for i, (sx, sy, my, z0) in enumerate([(-1, 1, .235, .040), (1, 1, .235, .040), (-1, -1, -.215, .058), (1, -1, -.215, .058)]):
        mx = .315 * sx; a = np.array([sx * .058, sy * .120 + (0 if sy > 0 else .0), .012]); b = np.array([mx, my, z0 - .026])
        t = np.linspace(0, 1, 16)[:, None]; P = a + (b - a) * t; P[:, 2] += .016 * np.sin(t[:, 0] * math.pi)
        T = tubev(P, np.interp(t[:, 0], [0, .12, .85, 1], [.023, .0165, .0125, .017]), 24); T = P[:, None] + (T - P[:, None]) * np.array([1, 1.1, .78])
        o = mesh("arm%d" % i, T.reshape(-1, 3), tubeF(16, 24), M["shell"]); o.parent = R
        _cyl("hinge%d" % i, a * [1, 1, 1] + [sx * .004, 0, -.018], a + [sx * .004, 0, .024], .0205, .0205, M["dark"], R)
        _cyl("mb%d" % i, (mx, my, z0 - .046), (mx, my, z0 - .006), .0215, .0235, M["shell"], R, 40); _cyl("mr%d" % i, (mx, my, z0 - .004), (mx, my, z0 + .016), .0235, .0225, M["metal"], R, 40)
        for q in range(12):
            c, s_ = math.cos(q * TAU / 12), math.sin(q * TAU / 12); _box("ms", (mx + .0228 * c, my + .0228 * s_, z0 + .006), (.0035, .004, .013), M["dark"], R, .0006, (0, 0, q * TAU / 12))
        L = .075 if sy > 0 else .045
        T = tubev(np.array([[mx, my, z0 - .044], [mx * 1.01, my, z0 - .044 - L * .6], [mx * 1.02, my, z0 - .044 - L]]), [.0135, .0085, .0100], 20); T = np.array([mx, my, 0]) + (T - [mx, my, 0]) * [1, 1.5, 1]
        k = np.arange(20); o = mesh("leg%d" % i, np.r_[T.reshape(-1, 3), [[mx * 1.02, my, z0 - .046 - L]]], [tubeF(3, 20), np.stack([40 + k, 40 + (k + 1) % 20, 0 * k + 60], -1)], M["shell"]); o.parent = R
        _box("nav%d" % i, (mx, my + sy * .0225, z0 - .032), (.016, .005, .010), M["red" if sx < 0 else "green"], R, .002)
        h = bpy.data.objects.new("prop%d" % i, None); bpy.context.scene.collection.objects.link(h); h.parent = R; h.location = (mx, my, z0 + .022)
        _cyl("hub%d" % i, (0, 0, -.004), (0, 0, .008), .011, .009, M["dark"], h)
        for w in (0, 1):                                           # 槳葉：根部扭角大、尖端後掠
            u = np.linspace(0, 1, 26); r = .012 + .168 * u; ch = np.interp(u, [0, .12, .35, .7, .93, 1], [.010, .017, .026, .020, .012, .003]); tw = np.radians(np.interp(u, [0, .3, 1], [24, 17, 7])); sw = -.012 * u ** 2.5; d = 1 if i in (0, 3) else -1
            X = np.linspace(-.5, .5, 9); cam_ = .0022 * (1 - (2 * X) ** 2)
            V = np.stack([np.repeat(r[:, None], 9, 1), d * (sw[:, None] + ch[:, None] * (X * np.cos(tw)[:, None])), ch[:, None] * X * np.sin(tw)[:, None] + cam_ + .007 * u[:, None] ** 2], -1)
            if w: V = V * [-1, -1, 1]
            ii, kk = np.meshgrid(np.arange(25), np.arange(8), indexing="ij"); q = (ii * 9 + kk).ravel()[:, None]
            o = mesh("bl%d%d" % (i, w), V.reshape(-1, 3), q + np.array([[0, 1, 10, 9]]), M["prop"]); o.parent = h
            m = o.modifiers.new("s", "SOLIDIFY"); m.thickness = .0014
        props.append((h, 1 if i in (0, 3) else -1))
    return R, props, g
