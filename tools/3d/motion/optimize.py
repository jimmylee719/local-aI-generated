"""自動訓練（座標下降）：每次只動一個參數，量跟真貓模板的相似度，有進步才留下。
用法：python3 optimize.py 基底.blend 名稱  → motion/opt/名稱_log.txt、最佳結果 motion/opt/名稱_best.blend"""
import subprocess, json, sys, os, itertools
from concurrent.futures import ThreadPoolExecutor
BASE, NAME = sys.argv[1], sys.argv[2]
ACT = os.environ.get("ACT", "Walk"); END = os.environ.get("END", "28"); KIND = os.environ.get("KIND", "walk")   # KIND=run 用 Muybridge 奔跑參考
D = os.path.expanduser("~/ai-studio/projects/blender-lab/cat/realcat"); OPT = f"{D}/motion/opt"; os.makedirs(OPT, exist_ok=True)
B = "/Applications/Blender.app/Contents/MacOS/Blender"; PY = os.path.expanduser("~/ai-studio/comfyui/.venv/bin/python")
P = dict(FL=0.0, FR=0.0, BL=0.0, BR=0.0, stridef=1.0, strideh=1.0, sf=0.0, sh=0.0, liftf=1.0, lifth=1.0, head=0.0, tilt=0.0, body=0.0)
STEP = dict(head=0.015, tilt=0.01, body=0.01, FL=1.0, FR=1.0, BL=1.0, BR=1.0, stridef=0.12, strideh=0.12, sf=0.012, sh=0.012, liftf=0.3, lifth=0.3)
LIM = dict(stridef=(0.6, 1.5), strideh=(0.6, 1.5), liftf=(0.5, 2.0), lifth=(0.5, 2.0), sf=(-0.05, 0.05), sh=(-0.05, 0.05))
cache, n = {}, itertools.count()
def ops(p):
    o = [f"shiftfoot:{k},{p[k]}" for k in ("FL", "FR", "BL", "BR") if p[k]]
    o += [f"head:0,{p['head']}", f"tilt:{p['tilt']}", f"body:{p['body']}"]
    o += [f"stridef:{p['stridef']}", f"strideh:{p['strideh']}", f"spread:{p['sf']},{p['sh']}", f"liftf:{p['liftf']}", f"lifth:{p['lifth']}"]
    return o
def ev(p):
    key = json.dumps(p, sort_keys=True)
    if key in cache: return cache[key]
    i = next(n); tag = f"{NAME}_{i:03d}"; bl = f"{OPT}/{tag}.blend"
    subprocess.run([B, "-b", "--factory-startup", "--disable-autoexec", "-noaudio", BASE, "-P", f"{D}/motion/walk_edit.py", "--", ACT, bl] + ops(p), capture_output=True)
    subprocess.run([B, "-b", "--factory-startup", "--disable-autoexec", "-noaudio", bl, "-P", f"{D}/motion/render_masks.py", "--", ACT, "16", f"{OPT}/{tag}_m", "1", END], capture_output=True, env=dict(os.environ, ELEV="8" if KIND == "walk" else "0"))
    r = subprocess.run([PY, "-I", f"{D}/motion/motion_score.py" if KIND == "walk" else f"{D}/motion/run_score.py", f"{D}/motion_ref/walk_yt_qHexBb35ens" if KIND == "walk" else f"{D}/motion_ref/run_muybridge_HYsGEFpRZlA", f"{OPT}/{tag}_m", f"{OPT}/{tag}_s"], capture_output=True, text=True)
    try: sc = json.loads(r.stdout.split("SCORE", 1)[1])["total"]
    except Exception: sc = 0.0
    cache[key] = (sc, tag)
    with open(f"{OPT}/{NAME}_log.txt", "a") as f: f.write(f"{tag} {sc:.4f} {ops(p)}\n")
    return cache[key]
best = dict(P); bs, btag = ev(best)
print("start", bs, flush=True)
for it in range(6):
    improved = False
    for k in list(P):
        cands = []
        for sgn in (1, -1):
            q = dict(best); q[k] = round(q[k] + sgn * STEP[k], 4)
            if k in LIM and not (LIM[k][0] <= q[k] <= LIM[k][1]): continue
            cands.append(q)
        with ThreadPoolExecutor(2) as ex: res = list(ex.map(ev, cands))
        for q, (s, t) in zip(cands, res):
            if s > bs + 0.003: best, bs, btag, improved = q, s, t, True
        print(it, k, round(bs, 4), btag, flush=True)
    if not improved:
        for k in STEP: STEP[k] /= 2
        if STEP["FL"] < 0.5: break
json.dump(dict(score=bs, tag=btag, params=best, ops=ops(best)), open(f"{OPT}/{NAME}_best.json", "w"), indent=1)
print("BEST", bs, btag, ops(best), flush=True)
