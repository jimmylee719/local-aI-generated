"""正六邊形鏡箱裡的光：反射路徑（入射角＝反射角）和「畫過的面積比例」。純 Python，給 world_phys_hex_light.py 用。
座標：六邊形中心在原點、外接圓半徑 R、上下兩邊是平的；光從下邊 (x0, -√3R/2) 往上射，角度從 +X 量。
鏡子是理想的（不損耗、沒有厚度），入口當成鏡面；打到頂點（離頂點 < 1e-6）就換起點重算。
"""
import math


def hexagon(R):
    return [(R * math.cos(math.radians(60 * k)), R * math.sin(math.radians(60 * k))) for k in range(6)]


def trace(R, x0, deg, length):
    """回傳 [(x, y), ...] 折線，總長 = length；以及每個轉折點的累積長度。"""
    V = hexagon(R)
    E = [(V[k], V[(k + 1) % 6]) for k in range(6)]
    p = (x0, -math.sqrt(3) * R / 2)
    d = (math.cos(math.radians(deg)), math.sin(math.radians(deg)))
    last = 4                                   # 下邊：頂點 4→5
    pts, acc, s = [p], [0.0], 0.0
    while s < length:
        best = None
        for k, (a, b) in enumerate(E):
            if k == last:
                continue
            ex, ey = b[0] - a[0], b[1] - a[1]
            den = d[0] * ey - d[1] * ex
            if abs(den) < 1e-12:
                continue
            t = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
            u = ((a[0] - p[0]) * d[1] - (a[1] - p[1]) * d[0]) / den
            if t > 1e-9 and -1e-9 <= u <= 1 + 1e-9 and (best is None or t < best[0]):
                best = (t, k, u)
        t, k, u = best
        if min(u, 1 - u) * 2 * R * math.sin(math.pi / 6) < 1e-6:
            raise ValueError("打到頂點，換起點")
        if s + t >= length:
            t = length - s
            pts.append((p[0] + d[0] * t, p[1] + d[1] * t)); acc.append(length)
            break
        p = (p[0] + d[0] * t, p[1] + d[1] * t); s += t
        a, b = E[k]
        ex, ey = b[0] - a[0], b[1] - a[1]
        L = math.hypot(ex, ey); nx, ny = ey / L, -ex / L
        dot = d[0] * nx + d[1] * ny
        d = (d[0] - 2 * dot * nx, d[1] - 2 * dot * ny)
        last = k
        pts.append(p); acc.append(s)
    return pts, acc


def period(R, x0, deg, max_b=400):
    """第幾次反彈後回到起點和原方向（沒有就回傳 None）。"""
    pts, acc = trace(R, x0, deg, 1200 * R)
    d0 = (math.cos(math.radians(deg)), math.sin(math.radians(deg)))
    for j in range(2, min(max_b, len(pts) - 1)):
        a, b = pts[j], pts[j + 1]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1e-9:
            continue
        d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        # 起點在線段 a→b 上、方向相同
        cx = (pts[0][0] - a[0]) * d[1] - (pts[0][1] - a[1]) * d[0]
        if abs(cx) < 1e-6 and abs(d[0] - d0[0]) < 1e-6 and abs(d[1] - d0[1]) < 1e-6:
            return j, acc[j] + math.hypot(pts[0][0] - a[0], pts[0][1] - a[1])
    return None


def inside(R, x, y):
    x, y = abs(x), abs(y)
    h = math.sqrt(3) * R / 2
    return y <= h and math.sqrt(3) * x + y <= 2 * h


def coverage(R, pts, acc, width, marks, n=240):
    """光跡寬 width；回傳走到 marks（遞增的累積長度）各點時，六邊形裡被畫過的面積比例。"""
    cell = 2 * R / n
    tot = 0
    ins = [[inside(R, -R + (i + .5) * cell, -R + (j + .5) * cell) for i in range(n)] for j in range(n)]
    tot = sum(sum(r) for r in ins)
    hit = [[False] * n for _ in range(n)]
    cnt = 0
    rad = width / 2
    rc = int(rad / cell) + 1
    step = min(cell, rad) * .7
    out, mi = [], 0
    for (a, b, s0, s1) in zip(pts, pts[1:], acc, acc[1:]):
        L = s1 - s0
        if L <= 0:
            continue
        k = max(1, int(L / step))
        for q in range(k + 1):
            s = s0 + L * q / k
            while mi < len(marks) and marks[mi] < s:
                out.append(cnt / tot); mi += 1
            x = a[0] + (b[0] - a[0]) * q / k; y = a[1] + (b[1] - a[1]) * q / k
            ci, cj = int((x + R) / cell), int((y + R) / cell)
            for j in range(max(0, cj - rc), min(n, cj + rc + 1)):
                yy = -R + (j + .5) * cell - y
                row, irow = hit[j], ins[j]
                for i in range(max(0, ci - rc), min(n, ci + rc + 1)):
                    if not row[i] and irow[i]:
                        xx = -R + (i + .5) * cell - x
                        if xx * xx + yy * yy <= rad * rad:
                            row[i] = True; cnt += 1
    while mi < len(marks):
        out.append(cnt / tot); mi += 1
    return out


if __name__ == "__main__":
    R = 3.0
    for x0 in (0.0, -0.41, 0.37):
        for deg in (60, 90, math.degrees(math.atan(math.sqrt(3) / 2)), math.degrees(math.atan(math.sqrt(3) * 3 / 5)), math.degrees(math.atan(math.sqrt(3) * 2 / 3)), math.degrees(math.atan(math.sqrt(3) / 5)), 45, 37, 50, 75):
            try:
                pr = period(R, x0, deg)
                pts, acc = trace(R, x0, deg, 180 * R)
                cv = coverage(R, pts, acc, .15, [acc[-1]])[0]
                print("x0 %.2f deg %.3f period %s bounces %d cover %.3f" % (x0, deg, pr and (pr[0], round(pr[1] / R, 2)), len(pts) - 2, cv))
            except ValueError as e:
                print(x0, deg, e)
