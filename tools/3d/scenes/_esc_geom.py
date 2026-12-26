"""瑞士槓桿擒縱的平面幾何（純 numpy，world_how_watch_escapement.py 用；直接執行＝自我檢查）。
擒縱輪中心 (0,0)、擒縱叉軸 (0,EP)、擺輪軸 (0,EP+D)，順時針轉。u＝從正上方往右的角度。
輪角由接觸算：每個叉角下，輪子一路轉到輪齒碰到紅寶石為止，不調關鍵格。"""
import math
import numpy as np
R, TEETH, PITCH = 5.0, 15, 24.0
EP, D = R / math.cos(math.radians(30)), 10.5
PHI0, LIFT = 6.5, 26.0                         # 叉每邊擺角；衝擊釘在擺輪 ±26° 內推叉
_t = math.tan(math.radians(PHI0))
PIN_R = _t * D / (math.sin(math.radians(LIFT)) + _t * math.cos(math.radians(LIFT)))
PIN = 0.44                                     # 衝擊釘半徑
TOE, HEEL, TIP_W = 4.75, 5.0, 4.2              # 齒尖前緣、後緣半徑、寬（度）
ST_W, U_IN, U_OUT = 6.0, -33.0, 27.0           # 寶石寬（度）、入瓦與出瓦的鎖面角
DRAW = math.radians(12)
AMP = 270.0


def P(u, r):
    a = math.radians(u); return np.array((r * math.sin(a), r * math.cos(a)))


def rot(p, deg, c=(0, 0)):
    a = math.radians(deg); c = np.asarray(c, float); q = np.asarray(p, float) - c
    return np.stack((q[..., 0] * math.cos(a) - q[..., 1] * math.sin(a), q[..., 0] * math.sin(a) + q[..., 1] * math.cos(a)), -1) + c


def tooth(k=0, root=3.55):
    """第 k 齒外形（前緣＝u0，順時針為正；前緣往後傾，只有齒尖碰寶石）。"""
    u = k * PITCH
    return [P(u - TIP_W - 10.5, root), P(u - TIP_W - 6.6, root + 0.42), P(u - TIP_W - 3.9, HEEL - 0.62), P(u - TIP_W - 0.3, HEEL - 0.16), P(u - TIP_W, HEEL), P(u, TOE), P(u - 3.6, root + 0.35), P(u - 3.4, root)]


def stone(side):
    """寶石外形（叉在 0 度的位置）。side=-1 入瓦（左）、+1 出瓦（右）。"""
    u, ph = (U_IN, PHI0) if side < 0 else (U_OUT, -PHI0)          # 鎖住時的叉角
    a, b = P(u, TOE - 0.15), P(u + ST_W, HEEL + 0.05 - 0.655)     # 鎖角、放開角（鎖住時的位置）
    rad, tan = P(u, 1.0), P(u + 90, 1.0)
    f = rad * math.cos(DRAW) + tan * math.sin(DRAW)               # 鎖面往下游傾＝拉力角，把叉往鎖住的方向拉
    ln = 2.5
    return rot(np.array([a, b, b + f * (ln + 0.1), a + f * ln]), -ph, (0, EP))


def _seg_hit(a, b):
    """兩個多邊形的邊有沒有相交，或互相包含。"""
    a, b = np.asarray(a), np.asarray(b)
    p, r = a[:, None], (np.roll(a, -1, 0) - a)[:, None]
    q, s = b[None], (np.roll(b, -1, 0) - b)[None]
    cr = lambda x, y: x[..., 0] * y[..., 1] - x[..., 1] * y[..., 0]
    den = cr(r, s); den = np.where(abs(den) < 1e-12, 1e-12, den)
    t, v = cr(q - p, s) / den, cr(q - p, r) / den
    return bool(((t > 0) & (t < 1) & (v > 0) & (v < 1)).any()) or inside(a[0], b) or inside(b[0], a)


def inside(p, poly):
    x, y = p; c = False
    for (x0, y0), (x1, y1) in zip(poly, np.roll(poly, -1, 0)):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            c = not c
    return c


_ST = {-1: stone(-1), 1: stone(1)}
_TE = [np.array(tooth(k)) for k in range(-4, 5)]


def free(W, phi):
    """輪子順時針轉 W 度、叉在 phi 時，沒有任何一齒碰到寶石。"""
    for s in (-1, 1):
        q = rot(_ST[s], phi, (0, EP))
        for t in _TE:
            tt = rot(t, -W)
            if abs(tt[5][0] - q[0][0]) < 3 and _seg_hit(tt, q):
                return False
    return True


def fork_angle(th):
    """擺輪角（度，逆時針正；0＝衝擊釘在正下方）→ 衝擊釘帶到的叉角（釘往右＝叉順時針＝負）。"""
    t = math.radians(th)
    return -math.degrees(math.atan2(PIN_R * math.sin(t), D - PIN_R * math.cos(t)))


def beat_table(sgn, n=260):
    """一拍（sgn=-1：擺輪順時針經過中心，放開出瓦、鎖入瓦）：p 0→1 對應 θ 由 -sgn·LIFT 到 sgn·LIFT。
    回傳 p、輪子轉了多少（從鎖住算起）。先找鎖住的起點，再每步轉到碰到為止。"""
    ps = np.linspace(0, 1, n); W0 = U_OUT - 24 if sgn < 0 else U_IN + 24     # 鎖住時某齒前緣剛好在鎖面
    W = W0 - 1.5; out = []; let = None
    for p in ps:
        phi = fork_angle(sgn * LIFT * (2 * p - 1))
        while not free(W, phi):           # 解鎖時輪子被往後推一點點（拉力角的回退）
            W -= 0.02
        lo = W
        while free(lo + 0.05, phi) and lo - W < 3.0:
            lo += 0.05
        if lo - W >= 3.0 or (let is None and out and lo - out[-1] > 0.9):
            let = p if let is None else let
        a, b = lo, lo + 0.05
        for _ in range(9):
            m = (a + b) / 2
            a, b = (m, b) if free(m, phi) else (a, m)
        W = a; out.append(W)
    out = np.array(out); return ps, out, let


if __name__ == "__main__":
    print("PIN_R", round(PIN_R, 3), "EP", round(EP, 3))
    for s in (-1, 1):
        ps, W, let = beat_table(s)
        print(s, "鎖住", round(W[0], 3), "回退到", round(W.min(), 3), "放開 p", let, "結束", round(W[-1], 3), "轉", round(W[-1] - W[0], 3))
        print(np.round(W[::13], 2))
