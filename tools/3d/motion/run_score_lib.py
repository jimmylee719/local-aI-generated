"""run_score.py 的函式版（給常駐評分用）"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from motion_score import features, sim
def mtiles(p):
    a = np.array(Image.open(p).convert("L")).astype(float); return [a[r*225:(r+1)*225, c*400:(c+1)*400] for r in range(2) for c in range(2)]
def seg_m(t):
    m = (t < 170) & (t > 30); m[:12] = False; m[-12:] = False; m[:, :6] = False; m[:, -6:] = False
    m = ndi.binary_opening(m, np.ones((3, 3))); lab, n = ndi.label(m); s = ndi.sum(m, lab, range(1, n + 1))
    m = lab == (1 + int(np.argmax(s))); m = ndi.binary_closing(m, np.ones((7, 7))); return ndi.binary_fill_holes(m)
def ref_features(REF):
    T = mtiles(f"{REF}/m0.png")[2:] + mtiles(f"{REF}/m1.png") + mtiles(f"{REF}/m2.png")[:2]
    return features([seg_m(t) for t in T])[0]
def score(fr, fm):
    best = None
    for s in range(16):
        rows = [sim(fr[i], fm[(2 * i + s) % 16]) for i in range(8)]
        t = float(np.mean([r[0] for r in rows]))
        if best is None or t > best[0]: best = (t, s, rows)
    t, s, rows = best
    return dict(total=t, shift=s, leg=float(np.mean([r[1] for r in rows])), contact=float(np.mean([r[2] for r in rows])), topline=float(np.mean([r[3] for r in rows])))
