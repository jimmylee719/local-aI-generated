"""診斷：真貓模板 vs 模型，逐相位比腿的前後位置、著地點、背線與頭高。用法：python -I diagnose.py 參考 模型剪影 [shift]"""
import sys, warnings; warnings.filterwarnings("ignore"); sys.path.insert(0, __file__.rsplit("/", 1)[0])
from motion_score import *
REF, MOD = sys.argv[1:3]
fsx = [features(ref_seq(REF, p))[0] for p in ("", "c2", "c3")]; tpl = template(fsx)
fm, _ = features(model_seq(MOD)); tot, sh, rows = compare(tpl, fm)
if len(sys.argv) > 3: sh = int(sys.argv[3])
X = np.linspace(-2, 2, 40, endpoint=False) + 0.05
def peaks(c):
    c = c / max(c.max(), 1e-9); out = []
    for i in range(1, 39):
        if c[i] > 0.25 and c[i] >= c[i - 1] and c[i] >= c[i + 1]: out.append(round(float(X[i]), 2))
    return out
print("shift", sh, "total", round(tot, 3))
print("ph | ref contacts        | mod contacts        | legX ref/mod front  hind | top(head) ref/mod | back(mid) ref/mod")
TX = np.arange(-1.2, 2.2, 0.1)
for i in range(16):
    a, b = tpl[i], fm[(i + sh) % 16]
    lr, lm = a["leg"].sum(0), b["leg"].sum(0)
    fr = (lr[20:] * X[20:]).sum() / lr[20:].sum(); fmm = (lm[20:] * X[20:]).sum() / lm[20:].sum()
    hr = (lr[:20] * X[:20]).sum() / lr[:20].sum(); hm = (lm[:20] * X[:20]).sum() / lm[:20].sum()
    def head(t): v = t[~np.isnan(t)]; return v[-3:].mean() if len(v) else np.nan
    def mid(t): k = (TX > -0.4) & (TX < 0.6); return np.nanmean(t[k])
    print(f"{i:2d} | {str(peaks(a['con'])):20s}| {str(peaks(b['con'])):20s}| {fr:5.2f}/{fmm:5.2f}  {hr:5.2f}/{hm:5.2f} | {head(a['top']):.2f}/{head(b['top']):.2f} | {mid(a['top']):.2f}/{mid(b['top']):.2f}")
# 背線形狀（整圈平均）
ta = np.nanmean([t["top"] for t in tpl], 0); tb = np.nanmean([f["top"] for f in fm], 0)
print("topline X:", " ".join(f"{x:.1f}" for x in TX[::2]))
print("ref      :", " ".join("  - " if np.isnan(v) else f"{v:.2f}" for v in ta[::2]))
print("model    :", " ".join("  - " if np.isnan(v) else f"{v:.2f}" for v in tb[::2]))
