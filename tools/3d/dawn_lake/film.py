"""分鏡：每一格是哪一層、鏡頭和空拍機在哪裡。T＝場景時間（秒），30 fps。"""
import math
import numpy as np
from mathutils import Vector, Matrix, Quaternion
SUN = Vector((-.085, 1., .145)).normalized()
def ss(a, b, x): t = min(max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t)
# (哪一棵, x, y, 轉向, 大小)
TREES = [(1, -4.7, 9.4, 2.6, 1.05), (0, 7.6, 13.5, 2.2, .95), (2, -7.8, 17, 1.1, .95), (1, 6.1, 21.5, 3.3, 1.0), (0, -4.6, 26.5, 5.2, 1.0), (2, 8.6, 29, .6, 1.05),
         (1, -8.8, 35, 3.6, 1.1), (0, 6.2, 37, 4.4, 1.05), (2, -5.6, 45, 2.6, 1.0), (1, 9.8, 48, 1.4, 1.1), (0, -12, 55, .4, 1.2), (2, 7.2, 60, 5., 1.1), (1, -8, 68, 2., 1.1), (0, 14, 70, 3., 1.3), (2, -18, 74, 1., 1.3), (1, 18, 40, 1., 1.2), (0, -16, 24, 2., 1.1), (2, 15, 18, 4., 1.1), (2, -19, 44, 4., 1.2)]
STAKES = [(-2.2, 10.6, 1.15), (-2.75, 10.9, .9), (2.5, 14.6, 1.1), (2.75, 16.2, .8), (-2.4, 20.5, 1.2), (2.2, 27.5, 1.25), (2.4, 29.2, .9), (-2.1, 33, 1.1), (-2.3, 34.8, .85), (1.9, 43, 1.1)]
REEDS = [(-4.9, 9.7, .8), (-6.2, 11.6, .9), (4.6, 11.6, .9), (5.6, 13.4, 1.), (-6.8, 16, 1.), (4.4, 20.6, .8), (5.2, 22.4, 1.), (-3.9, 25.4, .8), (-5.4, 27.4, 1.), (4.7, 36, .9), (-6.6, 44, 1.), (-9.6, 36, 1.1), (8.2, 60, 1.1), (9.4, 30, 1.)]
def look(p, q, roll=0.):
    f = (Vector(q) - Vector(p)).normalized(); return Matrix.LocRotScale(Vector(p), f.to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), roll), None)
import os, json
_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sched.json"); SCH = json.load(open(_p))
DIP = [SCH["dip"]]                                                       # 水波那一層開始的時間：空拍機降低、鏡頭放慢，波紋才追得上
_t = np.arange(-30, 90, .02); _v = np.array([.62 - .46 * (1 - ss(4.6, 7., x)) - .42 * ss(DIP[0] - 1.2, DIP[0] + .6, x) + .36 * ss(DIP[0] + 9, DIP[0] + 13, x) for x in _t]); _c = np.cumsum(_v) * .02; _c -= np.interp(0, _t, _c)
def cy(T): return float(np.interp(T, _t, _c))
W = lambda T, a, f, p: a * (math.sin(T * f + p) + .5 * math.sin(T * f * 2.3 + p * 2))      # 手持的微晃
def drone(shot, T):
    """空拍機位置 (x, y, z)。shot 0 主鏡頭；1 貼水面迎面飛來；2 高空；3 近景環繞"""
    if shot == 1: u = T - 4; return np.array([.30 - .12 * T + .25 * math.sin(T * .7), 24.5 - 2.1 * T, .74 + .16 * math.sin(T * 1.1) + .9 * ss(6.6, 8.8, T)])
    if shot == 2: return np.array([-.6 + .55 * T, 9.5 + 3.1 * T, 5.2 + .75 * T])
    if shot == 3: return np.array([.3 + .10 * math.sin(T * .8), 20 + .5 * T, 1.45 + .06 * math.sin(T * 1.3)])
    y = cy(T) + 4.2 + .30 * math.sin(T * .43); x = .10 + .30 * math.sin(T * .52 + .4) - .26 * (1 - ss(4.6, 7.5, T))
    z = 2.05 - .42 * (1 - ss(4.8, 7.5, T)) + .07 * math.sin(T * .9) - .50 * ss(DIP[0] - 1., DIP[0] + 1., T) + .45 * ss(DIP[0] + 12., DIP[0] + 15, T)
    return np.array([x, y, z])
YAW = {0: .55, 1: math.pi - .30, 2: -.2, 3: 2.45}
def attitude(shot, T):
    e = .05; p0, p1, p2 = (drone(shot, T + d) for d in (-e, 0, e)); v = (p2 - p0) / (2 * e); a = (p2 - 2 * p1 + p0) / e ** 2
    yaw = YAW[shot] + .10 * math.sin(T * .6) - (.25 * v[0] if shot == 0 else 0); c, s = math.cos(yaw), math.sin(yaw)
    fwd, rt = -v[0] * s + v[1] * c, v[0] * c + v[1] * s; af, ar = -a[0] * s + a[1] * c, a[0] * c + a[1] * s
    n = .006 * math.sin(T * 7.1) + .004 * math.sin(T * 11.3)
    return Matrix.LocRotScale(Vector(p1), Matrix.Rotation(yaw, 3, "Z").to_quaternion() @ Quaternion((1, 0, 0), -.03 - .055 * fwd - .05 * af + n) @ Quaternion((0, 1, 0), .06 * rt + .05 * ar + n), None)
def cam(shot, T):
    if shot == 1: d = drone(1, T); p = (-.55 + W(T, .02, .5, 0), 5.2 + .25 * T, .34 + W(T, .012, .7, 1)); return look(p, (d[0] * .85 - .12, d[1], d[2] * .8 + .12 - .42 * ss(5.55, 7.15, T)), W(T, .006, .5, 1))
    if shot == 2: u = ss(-1, 8, T); p = (1.5 - .15 * T, 1. + 2.0 * T, 5.5 + 9. * u); return look(p, (p[0] - .6, p[1] + 10, p[2] - .9 - 1.9 * u), W(T, .004, .5, 1))
    if shot == 3: d = drone(3, T); a = -2.05 + .17 * T; r = 2.15; p = (d[0] + r * math.cos(a), d[1] + r * math.sin(a), d[2] - .20 + W(T, .01, .6, 1)); return look(p, (d[0] - .05, d[1], d[2] + .10), W(T, .006, .5, 1))
    p = (W(T, .05, .5, 0) - .1, cy(T), 1.36 + W(T, .03, .6, 1)); return look(p, (p[0] + .02 + W(T, .03, .4, 2), p[1] + 10, p[2] - .55), W(T, .004, .5, 1))
FOV = {0: 62., 1: 44., 2: 60., 3: 46.}; FS = {0: 1.6, 1: 2.0, 2: 8., 3: 2.4}
def birds(T): return (9 - 1.5 * (T % 60), 62 + 1.0 * T, 15 + .15 * T), (-1.5, 1.0, .1)
def at(f, T=None):
    """正片影格 0～n；測試用＝鏡頭×1000＋場景時間×30＋10000"""
    if f >= 10000: sh = (f - 10000) // 1000; T0 = (f % 1000) / 30.; L = 6
    else:
        T0, sh, L = f / 30., 0, [g["L"] for g in SCH["seg"] if f >= g["a"]][-1]
        for c in SCH["cuts"]:
            if c["a"] <= f < c["b"]: sh, T0 = c["shot"], c["T0"] + (f - c["a"]) / 30.
    T = T0 if T is None else T
    return dict(L=L, T=T, shot=sh, cam=cam(sh, T), dr=attitude(sh, T), fov=FOV[sh], fstop=FS[sh])
