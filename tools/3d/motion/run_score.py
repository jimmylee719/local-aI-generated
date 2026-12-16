"""跑步（奔跑）相似度：Muybridge 1887 貓奔跑照片 17–24（8 格＝一步）vs 模型 run 動作 16 相位。
量法同 motion_score.py（腿型 50%、著地 20%、背線 30%，以腿長為單位），差別：參考只有一圈 8 格，
模型 16 相位取「第 2i+s 格」對參考第 i 格，找最佳 s。參考是黑貓白底，用暗色切剪影（白腳掌會被切掉，屬已知誤差）。
用法：python -I run_score.py 參考資料夾 模型剪影資料夾 輸出前綴"""
import sys, os, json, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_score import *
def mtiles(p):
    a = np.array(Image.open(p).convert("L")).astype(float); return [a[r*225:(r+1)*225, c*400:(c+1)*400] for r in range(2) for c in range(2)]
def seg_m(t):
    m = (t < 170) & (t > 30)   # 白底約 215、貓約 100–160；<30 是截圖的黑邊
    m[:12] = False; m[-12:] = False; m[:, :6] = False; m[:, -6:] = False
    m = ndi.binary_opening(m, np.ones((3, 3))); lab, n = ndi.label(m); s = ndi.sum(m, lab, range(1, n + 1))
    m = lab == (1 + int(np.argmax(s))); m = ndi.binary_closing(m, np.ones((7, 7))); return ndi.binary_fill_holes(m)
REF, MOD, PRE = sys.argv[1:4]
T = mtiles(f"{REF}/m0.png")[2:] + mtiles(f"{REF}/m1.png") + mtiles(f"{REF}/m2.png")[:2]
ref = [seg_m(t) for t in T]; fr, _ = features(ref)
mod = model_seq(MOD); fm, _ = features(mod)
best = None
for s in range(16):
    rows = [sim(fr[i], fm[(2 * i + s) % 16]) for i in range(8)]
    t = float(np.mean([r[0] for r in rows]))
    if best is None or t > best[0]: best = (t, s, rows)
t, s, rows = best
res = dict(total=t, shift=s, leg=float(np.mean([r[1] for r in rows])), contact=float(np.mean([r[2] for r in rows])), topline=float(np.mean([r[3] for r in rows])), per_phase=[round(r[0], 3) for r in rows])
json.dump(res, open(PRE + ".json", "w"), indent=1)
modsel = [mod[(2 * i + s) % 16] for i in range(8)]
sheet(ref, modsel, 0, rows, PRE + ".png", f"RUN total {t*100:.1f}%  leg {res['leg']*100:.0f}  contact {res['contact']*100:.0f}  topline {res['topline']*100:.0f}  (blue=Muybridge cat, orange=model)")
print("SCORE", json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in res.items() if k != "per_phase"}))
