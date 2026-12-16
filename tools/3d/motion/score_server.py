"""常駐評分：先算好真貓模板，之後每讀到一行「剪影資料夾」就回一行分數 JSON（省掉每次重算參考）。
用法：python -I score_server.py walk|run 參考資料夾 [訓練圈 例 ,c2]   ← 第 3 個參數給訓練用的圈（留一圈驗收）"""
import sys, os, json, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_score import *
KIND, REF = sys.argv[1], sys.argv[2]
if KIND == "walk":
    cyc = sys.argv[3].split(",") if len(sys.argv) > 3 else ["", "c2", "c3"]
    tpl = template([features(ref_seq(REF, p))[0] for p in cyc])
    held = [p for p in ["", "c2", "c3"] if p not in cyc]
    tplH = template([features(ref_seq(REF, p))[0] for p in held]) if held else None
    def score(fm):
        t, s, rows = compare(tpl, fm); out = dict(total=t, shift=s, leg=float(np.mean([r[1] for r in rows])), contact=float(np.mean([r[2] for r in rows])), topline=float(np.mean([r[3] for r in rows])))
        if tplH: out["heldout"] = compare(tplH, fm)[0]
        return out
else:
    import run_score_lib as R
    fr = R.ref_features(REF)
    def score(fm): return R.score(fr, fm)
print("READY", flush=True)
for line in sys.stdin:
    d = line.strip()
    try:
        fm, _ = features(model_seq(d)); print(json.dumps(score(fm)), flush=True)
    except Exception as e:
        print(json.dumps(dict(total=0.0, error=str(e))), flush=True)
