"""心臟的網格（Blender 外算好存 _cache/heart.npz；craft_heart.py 讀）。單位公分，正面朝 −Y，畫面右＝+X＝這個人的左邊。
    ~/.local/share/video-skills/venv/bin/python heart_mesh.py [預覽.png]
距離場：每個腔室和血管都是有粗細的曲線，平滑聯集成一張皮；冠狀動靜脈用同一個距離場把路徑壓回表面，再一代一代分枝。"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_cache", "heart.npz")


def spline(P, n):
    P = np.asarray(P, float)
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    t = np.linspace(0, len(P) - 1 - 1e-6, n)
    i = t.astype(int)
    f = (t - i)[:, None]
    a, b, c, d = Q[i], Q[i + 1], Q[i + 2], Q[i + 3]
    return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f ** 2 + (3 * b - a - 3 * c + d) * f ** 3)


# (路徑, 半徑, 群)：群 0 心室、1 心房、2 主動脈、3 肺動脈、4 靜脈
def parts():
    L = []
    add = lambda P, R, g, n=0, k=.35: L.append((spline(np.c_[P, R], n or 10 * len(P)), g, k))  # noqa: E731
    add([(.5, .9, .6), (1.6, .5, -1.6), (2.7, -.3, -4.2), (3.55, -1.0, -6.0)], [2.35, 3.05, 2.35, 1.05], 0, 0, .9)
    add([(-2.0, -.9, -.7), (-1.0, -1.5, -2.3), (1.0, -1.7, -4.3), (2.6, -1.45, -5.6)], [2.25, 2.35, 1.75, .95], 0, 0, .8)
    add([(-1.0, -1.7, -1.6), (-.2, -2.1, .2), (.35, -2.0, 1.7)], [1.9, 1.65, 1.20], 0, 0, .7)
    add([(-3.3, .5, -.9), (-3.5, .3, .6), (-3.2, .4, 2.0)], [1.75, 2.05, 1.45], 1, 0, .45)
    add([(-3.1, -.9, 1.3), (-2.3, -1.9, 1.75), (-1.35, -2.25, 2.0)], [1.15, .95, .45], 1, 0, .30)
    add([(-1.6, 2.7, .9), (.6, 2.9, 1.0), (2.6, 2.3, 1.2)], [1.7, 2.1, 1.6], 1, 0, .45)
    add([(3.0, 1.2, 1.3), (3.5, .1, 1.5), (3.05, -.95, 1.75), (2.35, -1.55, 1.95)], [1.05, .85, .70, .38], 1, 0, .28)
    add([(-.3, -.1, .8), (-.75, -.45, 2.6), (-1.05, -.45, 4.5), (-.55, .1, 6.2), (.75, 1.1, 6.75), (1.9, 2.2, 5.9), (2.2, 3.0, 3.8), (2.1, 3.7, 0), (1.7, 3.9, -5), (1.4, 4.0, -12)], [1.45, 1.42, 1.38, 1.30, 1.18, 1.08, 1.0, .95, .92, .9], 2, 150, .22)
    add([(-.85, -.1, 6.5), (-1.5, -.2, 8.2), (-2.3, 0, 10.5), (-3.0, .1, 15)], [.68, .60, .56, .5], 2, 0, .30)
    add([(.15, .5, 7.2), (.35, .5, 9.2), (.3, .7, 15)], [.46, .42, .4], 2, 0, .26)
    add([(1.05, 1.2, 7.2), (1.7, 1.4, 9.0), (2.9, 1.6, 11.3), (5, 1.6, 15)], [.55, .48, .45, .42], 2, 0, .26)
    add([(.35, -2.0, 1.5), (.85, -1.75, 2.9), (1.25, -.75, 4.1), (1.35, .6, 4.65)], [1.28, 1.32, 1.22, 1.10], 3, 0, .22)
    add([(1.3, .6, 4.6), (2.6, 1.3, 4.9), (4.7, 2.9, 4.6), (7.0, 5.2, 3.8)], [1.05, .92, .75, .55], 3, 0, .30)
    add([(1.2, .7, 4.5), (-.4, 1.55, 4.35), (-2.6, 2.1, 4.15), (-5.0, 3.1, 3.7), (-7.0, 5.2, 3.0)], [1.05, .98, .88, .72, .5], 3, 0, .30)
    add([(-3.25, .5, 1.4), (-3.05, .45, 3.6), (-2.75, .35, 6.0), (-2.75, .2, 8.5), (-3.6, 0, 15)], [1.15, 1.02, .98, .92, .85], 4, 0, .60)
    add([(-3.0, 1.0, -1.2), (-2.7, 1.5, -3.6), (-2.5, 1.7, -12)], [1.25, 1.12, 1.1], 4, 0, .35)
    for s, x in ((-1, -1.8), (1, 2.6)):
        for z in (2.0, .3):
            add([(x, 2.7, z * .6 + .5), (x + s * 2.2, 3.1, z + .3), (x + s * 5.0, 5.0, z * 1.3)], [.72, .58, .42], 4, 0, .30)
    return L


PARTS = parts()
_A = np.concatenate([Q[:-1] for Q, *_ in PARTS])                                            # 所有線段排成一列，少量的點一次全部算完
_B = np.concatenate([Q[1:] for Q, *_ in PARTS])
_V = _B[:, :3] - _A[:, :3]
_VV = np.sum(_V * _V, 1) + 1e-9
_I0 = np.cumsum([0] + [len(Q) - 1 for Q, *_ in PARTS])[:-1]


def field(p, only=None):
    """距離（內負外正）、每一群的權重。逐段算到有粗細的線段。"""
    D = []
    for c in np.array_split(p, len(p) // 4000 + 1):
        w = c[:, None] - _A[None, :, :3]
        u = np.clip(np.einsum("nsk,sk->ns", w, _V) / _VV, 0, 1)
        w -= u[..., None] * _V
        D.append(np.minimum.reduceat(np.sqrt(np.einsum("nsk,nsk->ns", w, w)) - _A[:, 3] - u * (_B[:, 3] - _A[:, 3]), _I0, axis=1))
    D = list(np.concatenate(D).T)
    grp = np.stack([np.min([D[i] for i in range(len(D)) if PARTS[i][1] == g], 0) for g in range(5)], 1)
    out = D[0]
    for i in range(1, len(D)):                                                              # 腔室之間融得多、血管根部融得少
        k = PARTS[i][2]
        h = np.clip(.5 + .5 * (D[i] - out) / k, 0, 1)
        out = D[i] * (1 - h) + out * h - k * h * (1 - h)
    # 房室溝、前室間溝：心房和心室距離相等的地方往內收
    e = np.abs(grp[:, 0] - grp[:, 1])
    near = np.exp(-(out / 1.2) ** 2)
    out = out + .22 * np.exp(-(e / .55) ** 2) * near
    lv, rv = D[0], np.minimum(D[1], D[2])
    out = out + .13 * np.exp(-((lv - rv) / .42) ** 2) * near * (grp[:, 1] > .5) * (p[:, 1] < .5)
    return out, grp, lv - rv


def grad(p, e=.03):
    G = np.stack([field(p + np.eye(3)[i] * e)[0] - field(p - np.eye(3)[i] * e)[0] for i in range(3)], 1)
    return G / (np.linalg.norm(G, axis=1, keepdims=True) + 1e-9)


def stick(p, lift=0., n=4):
    for _ in range(n):
        p = p - grad(p) * (field(p)[0] - lift)[:, None] * .9
    return p


def vessels(rng):
    """冠狀動脈、靜脈：主幹走在溝裡，側枝沿表面往心尖長、會抖、越分越細。回傳 [(點 n×3, 半徑 n, 種類 0 動脈 1 靜脈)]"""
    out = []

    def lay(P, r0, r1, kind, n=46, lift=.05):
        q = spline(P, n)
        w = np.cumsum(rng.normal(0, 1, (n, 3)), 0)
        w = (w - np.linspace(0, 1, n)[:, None] * w[-1]) * .035
        q = stick(q + w * np.sin(np.linspace(0, math.pi, n))[:, None])
        r = np.linspace(r0, r1, n) * (1 + .07 * np.sin(np.arange(n) * .9 + rng.uniform(0, 6)))
        q = stick(q, 0, 2) + grad(q) * (r * lift)[:, None]
        out.append((q, r, kind))
        return q, r

    def branch(q0, d, L, r, kind, gen):
        """往前走一步、壓回表面、再走。"""
        n = max(8, int(L / .11))
        q, d, P = np.array(q0), np.array(d) / np.linalg.norm(d), []
        turn = rng.normal(0, .02)
        for i in range(n):
            P.append(q.copy())
            g = grad(q[None])[0]
            d = d - g * (d @ g)
            d /= np.linalg.norm(d) + 1e-9
            turn = turn * .90 + rng.normal(0, .034)
            d = d + np.cross(g, d) * turn
            q = stick((q + d * .11)[None], 0, 1)[0]
        P = np.array(P)
        R = r * np.linspace(1, .10, n) ** .7
        out.append((P + grad(P) * (R * .02)[:, None], R, kind))
        if gen > 0:
            s = rng.choice([-1, 1])
            for f in np.sort(rng.uniform(.18, .85, int(1.5 + L * .8))):
                i = int(f * n)
                g, t = grad(P[i][None])[0], P[min(i + 1, n - 1)] - P[i - 1]
                t /= np.linalg.norm(t) + 1e-9
                s = -s
                a = rng.uniform(.40, .80) * s
                branch(P[i], t * math.cos(a) + np.cross(g, t) * math.sin(a), L * (1 - f * .6) * rng.uniform(.40, .65), R[i] * .62, kind, gen - 1)

    lad = [(1.75, -2.1, 1.1), (1.95, -2.9, -.6), (2.35, -3.0, -2.4), (2.9, -2.8, -4.4), (3.5, -2.2, -6.3), (3.75, -1.2, -7.1)]
    q, r = lay(lad, .175, .075, 0)
    for f, s, L in ((.10, 1, 4.6), (.24, 1, 4.4), (.40, 1, 3.6), (.56, 1, 2.6), (.72, 1, 1.7), (.18, -1, 2.0), (.33, -1, 2.3), (.48, -1, 2.0), (.62, -1, 1.7), (.80, -1, 1.1)):
        i = int(f * len(q))
        g, t = grad(q[i][None])[0], q[i + 1] - q[i - 1]
        t /= np.linalg.norm(t)
        side = np.cross(g, t)
        side *= np.sign(side[0]) * s
        branch(q[i], t * .75 + side * .75, L, r[i] * (.72 if s > 0 else .50), 0, 2)
    rca = [(-1.3, -2.5, 1.25), (-2.5, -2.6, .5), (-3.7, -1.9, -.7), (-4.3, -.6, -1.9), (-3.8, 1.0, -2.6)]
    q, r = lay(rca, .170, .115, 0)
    for f, L in ((.22, 2.6), (.38, 3.8), (.55, 4.6), (.72, 4.2)):
        i = int(f * len(q))
        branch(q[i], np.array([.75, -.25, -1.]), L, r[i] * .62, 0, 2)
    gcv = np.array(lad)[:-1] + [.36, .10, .1]                                                 # 大心靜脈貼著 LAD 走
    q, r = lay(gcv, .165, .075, 1)
    for f, L in ((.30, 3.2), (.52, 2.6), (.7, 1.8)):
        i = int(f * len(q))
        branch(q[i], np.array([.8, .1, -.75]), L, r[i] * .6, 1, 2)
    for p, d, L in (((-2.9, -2.4, .15), (.45, -.1, -1), 5.4), ((-1.5, -2.7, .85), (.42, -.1, -1), 5.6), ((4.1, -.1, 1.0), (.05, -.25, -1), 6.2)):
        branch(stick(np.array([p]))[0], np.array(d, float), L, .085, 1, 2)
    return out


def surface_nets(F, h, o):
    """等值面 → 四邊形網格（純 numpy，不用 skimage）：有變號的格子放一個點（各邊交點的平均），每條變號的邊連四格。"""
    neg = F < 0
    n = np.array(F.shape) - 1
    A, C = np.zeros((*n, 3)), np.zeros(tuple(n))
    quads = []
    for ax in range(3):
        a, b = np.moveaxis(F, ax, 0)[:-1], np.moveaxis(F, ax, 0)[1:]
        E = np.moveaxis((a < 0) != (b < 0), 0, ax)
        t = np.moveaxis(a / np.where(a == b, 1, a - b), 0, ax)
        I = np.argwhere(E)
        P = I.astype(float)
        P[:, ax] += t[E]
        u, v = [k for k in range(3) if k != ax]
        cells = []
        for du, dv in ((0, 0), (-1, 0), (-1, -1), (0, -1)):
            c = I.copy()
            c[:, u] += du
            c[:, v] += dv
            cells.append(c)
        ok = np.all([(c >= 0).all(1) & (c < n).all(1) for c in cells], 0)
        for c in cells:
            c = c[(c >= 0).all(1) & (c < n).all(1)]
        for c in cells:
            np.add.at(A, tuple(c[ok].T), P[ok])
            np.add.at(C, tuple(c[ok].T), 1)
        q = np.stack([np.ravel_multi_index(tuple(c[ok].T), tuple(n)) for c in cells], 1)
        flip = neg[tuple(I[ok].T)] ^ (ax == 1)
        q[flip] = q[flip][:, ::-1]
        quads.append(q)
    Q = np.concatenate(quads)
    use = np.unique(Q)
    new = np.full(int(np.prod(n)), -1)
    new[use] = np.arange(len(use))
    V = (A.reshape(-1, 3)[use] / C.ravel()[use][:, None]) * h + o
    return V, new[Q]


def main():
    h = .105
    ax = [np.arange(a, b, h) for a, b in ((-7.4, 7.4), (-4.6, 5.6), (-9.0, 11.4))]
    X = np.stack(np.meshgrid(*ax, indexing="ij"), -1)
    sh = X.shape[:3]
    from concurrent.futures import ThreadPoolExecutor
    def many(P):
        with ThreadPoolExecutor(4) as ex:
            return np.concatenate(list(ex.map(lambda c: field(c)[0], np.array_split(P, 32))))
    m = 4                                                                                   # 先用 4 倍粗的格子找表面在哪，只細算附近的點
    co = X[::m, ::m, ::m]
    Fc = many(co.reshape(-1, 3)).reshape(co.shape[:3])
    F = Fc[np.ix_(*[np.minimum((np.arange(n) + m // 2) // m, k - 1) for n, k in zip(sh, Fc.shape)])].copy()
    near = np.abs(F) < h * m * 1.9
    F[near] = many(X[near])
    V, T = surface_nets(F, h, np.array([a[0] for a in ax]))
    N = grad(V)
    for _ in range(2):
        V = V - N * field(V)[0][:, None] * .8
    a = V[T]
    w = np.sum(np.cross(a[:, 2] - a[:, 0], a[:, 3] - a[:, 1]) * N[T[:, 0]], 1) < 0
    T[w] = T[w][:, ::-1]
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 3]], T[:, [3, 0]]])              # 血管交會的凹縫會有破面：一收一放抹平，不縮小
    e = np.concatenate([e, e[:, ::-1]])
    cnt = np.bincount(e[:, 0], minlength=len(V))[:, None]
    for lam in (.6, -.62) * 6:
        V = V + lam * (np.stack([np.bincount(e[:, 0], V[e[:, 1], i], len(V)) for i in range(3)], 1) / cnt - V)
    N = grad(V)
    _, G, sept = field(V)
    W = np.exp(-(G - G.min(1, keepdims=True)) / .28)
    W /= W.sum(1, keepdims=True)
    ves = vessels(np.random.default_rng(3))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    np.savez_compressed(OUT, V=V.astype("f"), T=T.astype("i4"), N=N.astype("f"), W=W.astype("f"), G=G.astype("f"), sept=sept.astype("f"),
                        vp=np.concatenate([v[0] for v in ves]).astype("f"), vr=np.concatenate([v[1] for v in ves]).astype("f"), vn=np.array([len(v[0]) for v in ves]), vk=np.array([v[2] for v in ves]))
    print("心臟", len(V), "點", len(ves), "條血管")
    if len(sys.argv) > 1:
        preview(V, N, W, ves, sys.argv[1])


def preview(V, N, W, ves, out):
    from PIL import Image
    ims = []
    for az in (0, .7, -.8):
        c, s = math.cos(az), math.sin(az)
        R = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
        im = np.zeros((900, 640, 3), "u1")
        zb = np.full((900, 640), 1e9)

        def put(P, col, r):
            Q = P @ R.T
            x, y = (320 + Q[:, 0] * 42).astype(int), (480 - Q[:, 2] * 42).astype(int)
            for i in np.argsort(-Q[:, 1]):
                if 3 < x[i] < 636 and 3 < y[i] < 896 and Q[i, 1] < zb[y[i], x[i]] + .15:
                    k = r
                    im[y[i] - k:y[i] + k + 1, x[i] - k:x[i] + k + 1] = col[i]
                    zb[y[i] - k:y[i] + k + 1, x[i] - k:x[i] + k + 1] = Q[i, 1]
        n = N @ R.T
        sh = np.clip(.25 + .75 * (n @ np.array([-.4, -.75, .5])), .05, 1)
        put(V, (np.array([[190, 60, 50], [190, 90, 80], [220, 70, 60], [90, 100, 190], [80, 90, 170]])[W.argmax(1)] * sh[:, None]).astype("u1"), 2)
        for p, r, k in ves:
            put(p, np.tile([[255, 230, 60], [120, 220, 255]][k], (len(p), 1)).astype("u1"), 1)
        ims.append(im)
    Image.fromarray(np.concatenate(ims, 1)).save(out)


if __name__ == "__main__":
    main()
