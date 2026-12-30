"""閃電的分枝：介電崩潰模型（dielectric breakdown，Laplacian growth），純 numpy，不進 Blender。單位公尺，z=0 地面。
做法（論文 Kim、Sewall、Sud、Lin 的點電荷近似）：通道上每個點都是電荷，候選格的電位 φ=Σ(1−r0/r)，被選中的機率 ∝ φ^η；η 越大分枝越少越直（1.35 最像真的；2.6 以上幾乎只剩一條）。
再加往下的背景電場，讓梯級先導一步一步找地；碰地的那條回溯到雲＝主通道。格距約 32 公尺（真的梯級約 50 公尺）。
    B = build(); B["paths"] = [dict(P=(n,3) 細折線, t=(n,) 先導到達的時刻 0–1, main=bool, lv=層, r=相對粗細)]
自己跑：python lightning_sim.py 輸出.png"""
import os
import sys

import numpy as np

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_cache")
NB = np.array([(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) if (a, b, c) != (0, 0, 0)])


def grow(top=1250., h=32., eta=1.35, pull=1.3, seed=4, target=(0., 0.), cap=2600):
    rng = np.random.default_rng(seed)
    P, par = [np.array([0, 0, round(top / h)])], [-1]
    seen = {tuple(P[0])}
    up = []
    C, cp, phi = [], [], []                                     # 候選格、從誰長出來、電位

    def add(i):
        nonlocal C, cp, phi
        p = P[i]
        if len(C):
            r = np.linalg.norm(np.array(C) - p, axis=1)
            phi = list(np.array(phi) + 1 - .5 / np.maximum(r, .5))
        A = np.array(P)
        for d in NB:
            q = tuple(p + d)
            if q in seen or q[2] < 0 or q[2] > top / h + 1:
                continue
            seen.add(q)
            C.append(np.array(q))
            cp.append(i)
            up.append(float(d[2]) - .55 * float(np.sign(d[:2] @ (p[:2] - np.array(P[max(0, par[i])])[:2]))))
            phi.append(float((1 - .5 / np.linalg.norm(A - np.array(q), axis=1)).sum()))
    occ = {tuple(P[0]): 0}
    add(0)
    tg = np.array([target[0] / h, target[1] / h])
    while len(P) < cap and C:
        f, c = np.array(phi), np.array(C)
        f = (f - f.min()) / (np.ptp(f) + 1e-9)
        z = c[:, 2] / (top / h)
        side = np.linalg.norm(c[:, :2] - tg * (1 - z)[:, None], axis=1) / (top / h)
        e = np.clip(f + pull * (1 - z) - .55 * side - .16 * np.array(up), 1e-3, None)
        w = (e / e.max()) ** (eta * 4)
        j = rng.choice(len(w), p=w / w.sum())
        q, a = C.pop(j), cp.pop(j); phi.pop(j); up.pop(j)
        near = [occ[k] for k in (tuple(q + d) for d in NB) if k in occ]                 # 旁邊已經有別的枝：不長，分枝才不會繞回來打結
        if any(k not in (a, par[a]) and par[k] != a for k in near):
            continue
        P.append(q); par.append(a)
        occ[tuple(q)] = len(P) - 1
        add(len(P) - 1)
        if P[-1][2] == 0:
            break
    return np.array(P, float) * h, np.array(par)


def rough(P, rng, amp=.17, it=3):
    """中點位移：每段對折三次，偏移和段長成正比 → 遠看近看都有折角。端點不動。"""
    for _ in range(it):
        d = P[1:] - P[:-1]
        L = np.linalg.norm(d, axis=1, keepdims=True)
        n = rng.normal(0, 1, d.shape)
        n -= d * (n * d).sum(1, keepdims=True) / (L * L + 1e-9)
        M = (P[1:] + P[:-1]) / 2 + n * L * amp
        Q = np.empty((len(P) + len(M), 3))
        Q[::2], Q[1::2] = P, M
        P = Q
    return P


def build(seed=4, fresh=False, **kw):
    f = os.path.join(CACHE, f"lightning_{seed}.npz")
    if os.path.exists(f) and not fresh:
        return dict(paths=list(np.load(f, allow_pickle=True)["paths"]))
    X, par = grow(seed=seed, **kw)
    n = len(X)
    rng = np.random.default_rng(seed + 100)
    X[1:, :2] += rng.uniform(-.38, .38, (n - 1, 2)) * 32
    X[1:, 2] += rng.uniform(-.3, .3, n - 1) * 32 * (X[1:, 2] > 40)
    kids = [[] for _ in range(n)]
    for i in range(1, n):
        kids[par[i]].append(i)
    size = np.ones(n)
    for i in range(n - 1, 0, -1):
        size[par[i]] += size[i]
    main = np.zeros(n, bool)
    i = n - 1
    while i >= 0:
        main[i] = True
        i = par[i]
    paths, stack = [], [(0, 0, None)]
    while stack:                                                # 每條枝：從分岔點一路跟著主通道，或跟著最大的那支
        i, lv, base = stack.pop()
        L = [i] if base is None else [base, i]
        while kids[i]:
            k = sorted(kids[i], key=lambda q: (main[q], size[q]))
            for q in k[:-1]:
                if size[q] >= 2 or rng.random() < .35:          # 單格的小毛刺只留三成，不然像毛刷
                    stack.append((q, lv + 1, i))
            i = k[-1]
            L.append(i)
        Q = X[L]
        T = np.array([q / (n - 1) for q in L], float)
        T = np.maximum.accumulate(T)
        R = rough(Q, rng)
        u = np.linspace(0, len(Q) - 1, len(R))
        paths.append(dict(P=R, t=np.interp(u, range(len(T)), T), main=bool(main[L[-1]]), lv=lv, r=float((size[L[1]] / n) ** .38 if len(L) > 1 else .1)))
    os.makedirs(CACHE, exist_ok=True)
    np.savez_compressed(f, paths=np.array(paths, dtype=object))
    return dict(paths=paths)


if __name__ == "__main__":
    from PIL import Image, ImageDraw
    W, S = 520, 2
    seeds = [int(x) for x in sys.argv[2:]] or [1, 2, 3, 4, 5, 6]
    im = Image.new("RGB", (W * len(seeds), 760), (12, 14, 24))
    d = ImageDraw.Draw(im)
    for j, s in enumerate(seeds):
        B = build(s, True)["paths"]
        for b in sorted(B, key=lambda q: q["main"]):
            pt = [(W * j + W / 2 + p[0] * .5, 720 - p[2] * .55) for p in b["P"]]
            c = (255, 255, 255) if b["main"] else (110, 120, 210)
            d.line(pt, fill=c, width=4 if b["main"] else max(1, round(4 * b["r"])))
        print(s, "枝", len(B), "點", sum(len(b["P"]) for b in B), "主通道長 %.0f" % np.linalg.norm(np.diff(next(b for b in B if b["main"])["P"], axis=0), axis=1).sum(), "落點", np.round(next(b for b in B if b["main"])["P"][-1]))
    im.save(sys.argv[1])
