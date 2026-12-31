"""縫紉機鎖式線跡的幾何與時序（純 numpy，不開 Blender 就能驗算；world_how_sewing.py 用）。
座標 mm：旋轉鉤的軸沿 Y、觀眾在 -Y；X＝送布方向（布往 -X 走）；Z 向上，鉤的中心在原點。
u＝第幾針（整數＝針在最高點），一針＝針上下一次、鉤轉兩圈。所有零件和兩條線的形狀都是 u 的函數。
  針：眼的高度 14.6–46.6；φ=180° 最低，回升 1.9 mm 時（φ=208°）鉤尖剛好到針後面，勾住線圈。
  線圈：勾住後跟著鉤繞過整個梭殼（前面一股走梭殼正面、後面一股走梭殼背面），過了最低點就滑脫，從另一邊收回去。
  挑線桿：高度不是手調，是「線的總長不變」解出來的：線圈最大時它最低，收線時它最高。
簡化：線、針、針距放大；防止梭殼跟著轉的擋片沒畫。
"""
import numpy as np

YN = -2.1                      # 針和針洞的 y（在鉤刃前面）
PITCH = 6.0
Z_PLATE, Z_F0, Z_F1 = 22.4, 22.9, 27.3         # 針板頂、布底、布頂
Z_MID = (Z_F0 + Z_F1) / 2
RT = 0.55                      # 線的半徑
EYE_LO, STROKE, TIP_BELOW = 14.6, 32.0, 2.2
R_CASE, CASE_Y0, CASE_Y1 = 12.0, -6.5, 4.0
R_APEX = 16.3
CAP = 208.0                    # 鉤尖到針的時刻
SPUR = 9.0                     # 線停在鉤尖後面幾度
REL = 197.0                    # 線圈頂點轉到這個角度就滑脫
FEED = (330.0, 444.0)          # 送布區間
T_DISC, GUIDE, LEV_XY = np.array([15., -36., 112.]), np.array([0., -35., 100.]), (7.5, -41.0)
Z_LEV_TOP = 214.0


def ss(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def ramp(x, a, b):
    return ss((x - a) / (b - a))


def split(u):
    """回傳 (第幾針 k, φ)；φ 從 84° 到 444°：一輪從『布送完、針要下來』開始。"""
    k = np.floor(u - 84 / 360)
    return int(k), (u - k) * 360


def eye_z(phi):
    return EYE_LO + STROKE / 2 * (1 + np.cos(np.radians(phi)))


def hook_deg(u):
    """鉤尖角度：從正上方順時針（觀眾看）。"""
    return 2 * (u * 360 - CAP)


def feed_x(phi):
    return -PITCH * ramp(phi, *FEED)


def polar(r, deg):
    a = np.radians(deg)
    return np.array([r * np.sin(a), r * np.cos(a)])


REL_PHI = CAP + (REL + SPUR) / 2
OUT_PHI = 340.0


def apex(phi):
    """線圈頂點 (x, z)；None＝還沒被勾住。"""
    if phi < CAP:
        return None
    th = 2 * (phi - CAP) - SPUR
    e = eye_z(CAP)
    if phi <= REL_PHI:
        w = ramp(phi, CAP, CAP + 9)
        return (1 - w) * np.array([0, e]) + w * polar(R_APEX, max(th, 0))
    t = (phi - REL_PHI) / (OUT_PHI - REL_PHI)
    if t <= 1:
        # 起步速度等於鉤的速度，之後被挑線桿拉快
        v0 = 2 * (OUT_PHI - REL_PHI)
        th = REL + v0 * t + (352 - REL - v0) * t ** 2
        r = R_APEX - 1.2 * np.sin(np.pi * t) + (20.6 - R_APEX) * ss((t - .72) / .28)
        return polar(r, th)
    x = feed_x(phi)
    a = polar(20.6, 352)
    w = ramp(phi, OUT_PHI, 424)
    return np.array([a[0] * (1 - ramp(phi, OUT_PHI, 372)) + x, a[1] * (1 - w) + (Z_MID - RT) * w])


def smooth_poly(p, n, it=3):
    """等弧長取樣再輕輕磨圓。"""
    p = np.asarray(p, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    keep = np.concatenate([[True], np.diff(d) > 1e-6]); p, d = p[keep], d[keep]
    s = np.linspace(0, d[-1], n)
    q = np.stack([np.interp(s, d, p[:, i]) for i in range(3)], 1)
    for _ in range(it):
        q[1:-1] = .25 * q[:-2] + .5 * q[1:-1] + .25 * q[2:]
    return q


def length(p):
    return float(np.linalg.norm(np.diff(np.asarray(p), axis=0), axis=1).sum())


def leg(a, b, side, n=60):
    """從針洞側 a 到頂點 b 的一股線。side=-1 走梭殼正面、+1 走背面；半徑越過梭殼邊緣時貼著殼繞過去。"""
    t = np.linspace(0, 1, n)[:, None]
    xz = np.asarray(a)[None] * (1 - t) + np.asarray(b)[None] * t
    r = np.hypot(xz[:, 0], xz[:, 1])
    base, face = (YN - .15, CASE_Y0 - 1.25) if side < 0 else (2.75, CASE_Y1 + 1.4)
    w = 1 - ss((r - 12.7) / 4.4)
    y = base + (face - base) * w
    # 進針洞前收回到洞裡
    h = ss((xz[:, 1] - 19.5) / 1.4)          # 過針板那一段要筆直，出了針板才鼓開
    y = y * (1 - h) + (YN + .6 * side) * h
    return np.stack([xz[:, 0], y, xz[:, 1]], 1)


def seam_top(x, lo=None):
    """布面上從 x-PITCH 到 x 的一段面線（微微拱起）。"""
    t = np.linspace(0, 1, 14)
    z = Z_F1 + RT * .75 - 1.3 * (np.exp(-t / .09) + np.exp(-(1 - t) / .09))
    return np.stack([x - PITCH + PITCH * t, YN + .6 - 1.2 * (1 - t) ** 1, z], 1) if False else \
        np.stack([x - PITCH + PITCH * t, np.interp(t, [0, 1], [YN - .55, YN + .55]), z], 1)


def u_locked(x):
    """鎖好的一針：面線下到布中間、勾住底線、再上來。"""
    a = np.linspace(0, np.pi, 11)
    zb = Z_MID - RT
    mid = np.stack([np.full(11, x), YN + .6 * np.cos(a), zb + .35 - .55 * np.sin(a)], 1)
    return np.concatenate([[[x, YN + .55, Z_F1 - .9]], mid, [[x, YN - .55, Z_F1 - .9]]])


def top_thread(u):
    """面線。回傳 (布裡和布下的 path, 上段 path, 挑線桿高度)。path 從舊針腳往新的方向走。"""
    k, phi = split(u)
    fx = feed_x(phi)
    xp = fx - PITCH                              # 上一針
    ez = eye_z(phi)
    A = apex(phi)
    seam = []
    for i in range(16, 0, -1):
        seam += [u_locked(xp - PITCH * i + 0), seam_top(xp - PITCH * (i - 1))]
    seam = np.concatenate(seam)
    eye_b, eye_f = np.array([0, YN + .75, ez]), np.array([0, YN - .75, ez])
    hole_top = np.array([fx, YN + .55, Z_F1 + .2])
    prev = np.concatenate([u_locked(xp), [[xp + .05, YN - .55, Z_F1 - .1]]])     # 最後一個 U 算在這一段：接點在背面，前面看不到
    if A is None:
        if ez > Z_F1 + 1.5:                      # 針還在布上面：線從上一針斜拉到針眼
            low = np.array([*prev, [xp + .8, YN, Z_F1 + RT], eye_b])
        else:
            span = np.stack([np.linspace(xp + .5, -1.1, 8), np.linspace(YN - .5, YN + .5, 8), np.full(8, Z_F1 + RT * .8)], 1)
            b = 4.4 * ramp(phi, 195, CAP + 2)        # 針往回升，多出來的線往背面鼓成一個圈
            t = np.linspace(0, 1, 26)
            z = (Z_F1 - .3) * (1 - t) + ez * t
            y = YN + 1.35 + b * np.clip(np.sin(np.pi * np.clip((20.6 - z) / max(.1, 20.6 - ez), 0, 1)), 0, None) ** .75
            y[-1] = YN + .75
            low = np.concatenate([prev, span, np.stack([np.zeros(26), y, z], 1)])
        need_ref = low
    else:
        hx = np.array([fx, 21.8]) if A[1] < 20.7 else np.array([fx, max(A[1] + .3, 21.8)])
        back = leg(hx, A, 1)
        start = np.array([0, ez]) if ez < 21.5 else hx
        front = leg(start, A, -1)
        if ez < 21.5:
            front[0] = eye_b
        if A[1] > 20.7:                          # 已經縮進針洞：小 U
            a = np.linspace(0, np.pi, 11)
            turn = np.stack([np.full(11, A[0]), YN + .6 * np.cos(a), A[1] + .35 - .55 * np.sin(a)], 1)
            body = turn
        else:
            a = np.linspace(0, np.pi, 9)[1:-1]
            f_, b_ = front[-1], back[-1]
            d = np.array([A[0], A[1]]) - hx; d = d / max(1e-6, np.linalg.norm(d))
            c, h = (f_ + b_) / 2, (b_[1] - f_[1]) / 2
            turn = np.stack([c[0] + d[0] * .9 * np.sin(a), c[1] + h * np.cos(a), c[2] + d[1] * .9 * np.sin(a)], 1)
            body = np.concatenate([back, turn, front[::-1]])
        span = np.stack([np.linspace(xp + .5, fx - .5, 8), np.linspace(YN - .5, YN + .5, 8), np.full(8, Z_F1 + RT * .8)], 1)
        parts = [prev, span, [hole_top - [0, 0, .7]], body]
        if ez >= 21.5:
            parts += [[[fx, YN - .55, Z_F1 - .3]]] if ez > Z_F1 + 1 else [[[0, YN - .55, min(ez, Z_F1)]]]
            parts += [[eye_b]] if ez > Z_F1 + 1 else []
        low = np.concatenate([np.atleast_2d(q) for q in parts])
        need_ref = low
    up = np.array([eye_f, [0, YN - 1.25, ez + 1.6], [0, YN - 1.4, ez + 23], [0, YN - 5.4, ez + 27], [0, YN - 5.6, ez + 31], GUIDE])
    need = length(need_ref) + length(up)
    used = PITCH + 2 * (Z_F1 - Z_MID) + 1.0
    return seam, low, up, need - used * ramp(phi, 380, 440), phi


_LEV = None


def lever_z(u):
    """線總長不變 → 挑線桿的高度；再抹平約 5°（真的線有一點彈性）。"""
    global _LEV
    if _LEV is None:
        need = np.array([top_thread(i / 720)[3] for i in range(720)])
        g = np.exp(-.5 * (np.arange(-40, 41) / 10) ** 2); g /= g.sum()
        need = np.convolve(np.concatenate([need[-40:], need, need[:40]]), g, "valid")
        _LEV = Z_LEV_TOP - (need - need.min()) / 2
    x = (u % 1) * 720; i = int(x); t = x - i
    return float(_LEV[i % 720] * (1 - t) + _LEV[(i + 1) % 720] * t)


# 鉤刃：角度都是「落後鉤尖幾度」。刃是細長的弧，只有 WALL 那段和後面的圓盤相連，線的後股才有縫可走
BLADE_END, WALL = 303.0, (303.0, 332.0)


def blade_y(a):
    """落後 a 度處刃的前後面 y。鉤尖貼近針（前面 -1.1），往後退到 0，針和線下來時才不會撞到。"""
    w = ss(np.asarray(a, float) / 55)
    return -1.05 + 1.1 * w, -.45 + 2.1 * ss(np.asarray(a, float) / 30)


def bobbin_thread(u):
    """底線：梭殼 → 針洞 → 布底 → 每一針往上勾到布中間。"""
    k, phi = split(u)
    fx = feed_x(phi)
    xp = fx - PITCH
    out = []
    ex = np.array([[-3.2, CASE_Y0 - .1, 7.2], [-3.0, CASE_Y0 - .55, 9.6], [-2.2, CASE_Y0 - .35, 12.4], [-1.4, -4.2, 16.5]])
    A = apex(phi)
    x_new = None
    if A is not None and A[1] > 20.7:           # 新的一針正在被拉上去：底線跟著被勾起來
        x_new = fx
        z_new = A[1] + RT * 1.7
    pts = [q for q in ex]
    if x_new is not None:
        pts += [[x_new * .6 + .5, YN - .5, min(20.3, z_new - 2.2)], *[[x_new - 2.3 * q, YN, min(Z_F0 - .55, z_new - .5) + (z_new - min(Z_F0 - .55, z_new - .5)) * (1 - q * q) ** 1.25] for q in np.linspace(-.3, 1, 12)]]
    else:
        pts += [[-1.6, YN - .2, 20.5], [xp * .45, YN, Z_F0 - .55]]
    for i in range(17):
        x = xp - PITCH * i
        a = np.linspace(-1, 1, 15)
        pts += [[x - 2.3 * q, YN, Z_F0 - .55 + (Z_MID + RT * .7 - Z_F0 + .55) * (1 - q * q) ** 1.25] for q in a]
    return np.array(pts, float)


if __name__ == "__main__":
    us = np.linspace(0, 1, 721)[:-1] + 84.5 / 360
    z = np.array([lever_z(u) for u in us])
    ph = np.array([split(u)[1] for u in us])
    print("lever", z.min().round(1), "at", ph[z.argmin()], z.max().round(1), "at", ph[z.argmax()], "max step", np.abs(np.diff(np.append(z, z[0]))).max().round(2))
    i = np.argsort(-np.abs(np.diff(z)))[:8]; print([(round(ph[j], 1), round(z[j + 1] - z[j], 2)) for j in i])
    L = [length(top_thread(u)[1]) for u in us]; print("loop max", max(L), "at", ph[int(np.argmax(L))])
    # 線有沒有插進梭殼、鉤刃
    bad = 0
    for u in us:
        low = smooth_poly(top_thread(u)[1], 260, 22); r = np.hypot(low[:, 0], low[:, 2])
        s = (r < R_CASE) & (low[:, 1] > CASE_Y0) & (low[:, 1] < CASE_Y1); bad += s.any()
        hook = hook_deg(u); a = (hook - np.degrees(np.arctan2(low[:, 0], low[:, 2]))) % 360
        y0, y1 = blade_y(a); in_ = (r > 17.5) & (r < 19.3)
        b = in_ & (low[:, 1] > y0 - .4) & (low[:, 1] < y1 + .4) & (a > 3) & (a < BLADE_END)
        w = in_ & (low[:, 1] > y0 - .4) & (a > WALL[0]) & (a < WALL[1])
        if b.any() or w.any() or s.any():
            print("hit", round(split(u)[1], 1), "case", s.sum(), "blade", b.sum(), "wall", w.sum())
