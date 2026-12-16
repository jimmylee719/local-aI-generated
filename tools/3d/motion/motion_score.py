"""動作相似度：參考影片（真貓側面）剪影 vs 模型側面剪影，按步態相位逐格比。

量法（全部用「腿長」當單位，所以不同大小、不同鏡頭的貓可以比）：
  地面 = 剪影最低點；肚子線 = 由下往上第一個「橫向最長連續段 ≥ 0.35×身長」的列；腿長 = 地面 − 肚子線（整個循環取中位數）。
  身體中心 x = 離地 1.2 腿長那一列的最長連續段中點，再整圈平移到「腿區像素平均 x」（用腿對齊，避免脖子長短不同造成偏移）。
  ① 腿型（50%）：肚子線到地面的腿區，切成 6×40 格的佔有率（模糊後），軟 IoU = Σmin/Σmax。看四條腿的位置與斜度。
  ② 著地（20%）：離地 0.14 腿長內的像素（影片有透視，遠側腳看起來較高），沿 x 的分佈（模糊後）重疊率。看哪幾隻腳在地上、踩在哪。
  ③ 背線（30%）：從臀部（略過尾巴）到頭的上緣高度曲線，除以整圈平均背高後，平均誤差 0.25 以內線性給分。看背的起伏、頭的高低。
  每相位分數 = 加權和；整體 = 16 相位平均（自動找最佳的相位對齊，模型的循環起點不一定跟影片一樣）。
校準：同一支影片的第 1 圈 vs 第 2 圈＝真貓自己跟自己比的上限；錯開半圈＝明顯錯的下限。
用法：python -I motion_score.py 參考資料夾 模型剪影資料夾 輸出前綴 [--calib]
"""
import sys, os, json, glob
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

def tiles(png):
    a = np.array(Image.open(png).convert("RGB")).astype(np.float32)
    return [a[r * 300:(r + 1) * 300, c * 400:(c + 1) * 400] for r in range(2) for c in range(2)]

def seg_ref(rgb):
    b = rgb.mean(2); m = b > 28        # 背景約 19；虎斑深色條紋 25–40，門檻 40 會把背切斷
    m = ndi.binary_opening(m, np.ones((3, 3)))
    lab, n = ndi.label(m)
    if n == 0: return m
    sizes = ndi.sum(m, lab, range(1, n + 1)); m = lab == (1 + int(np.argmax(sizes)))
    m = ndi.binary_closing(m, np.ones((9, 9)), iterations=1)
    return ndi.binary_fill_holes(m)

def ref_seq(d, prefix):
    out = []
    for q in range(4): out += [seg_ref(t) for t in tiles(os.path.join(d, f"{prefix}q{q}.png"))]
    return out

def model_seq(d):
    out = []
    for p in sorted(glob.glob(os.path.join(d, "p*.png"))):
        a = np.array(Image.open(p))[..., 3] > 128
        out.append(ndi.binary_fill_holes(a))
    return out

def longest_run(row):
    best, bs, cur, cs = 0, 0, 0, 0
    for i, v in enumerate(row):
        if v:
            if cur == 0: cs = i
            cur += 1
            if cur > best: best, bs = cur, cs
        else: cur = 0
    return best, bs

def geom(m):
    ys, xs = np.nonzero(m); g = ys.max(); span = xs.max() - xs.min()
    belly = None
    for y in range(g, ys.min(), -1):
        L, _ = longest_run(m[y])
        if L >= 0.35 * span: belly = y; break
    return dict(ground=g, belly=belly, span=span)

def features(seq, _off=None):
    gs = [geom(m) for m in seq]
    H = float(np.median([g["ground"] - g["belly"] for g in gs]))
    if _off is None:   # 第一遍：找整圈腿區像素平均 x 相對身體中心的偏移，第二遍把它歸零（不同貓脖子、身長比例不同，用腿對齊才公平）
        offs = []
        for m, g in zip(seq, gs):
            L, s0 = longest_run(m[int(g["ground"] - 1.2 * H)]); xs = np.nonzero(m[int(g["ground"] - H):g["ground"] + 1])[1]
            offs.append((xs.mean() - (s0 + L / 2)) / H)
        return features(seq, float(np.mean(offs)))
    feats = []
    for m, g in zip(seq, gs):
        yb = int(g["ground"] - 1.2 * H); L, s0 = longest_run(m[yb]); xc = s0 + L / 2 + _off * H; xl = s0   # 用整圈的腿長中位數，不用單格肚子線（單格會跳）
        # ① 腿區 6×40 佔有率，X ∈ [-2,2] 腿長
        leg = np.zeros((6, 40))
        y0 = int(g["ground"] - H); ys, xs = np.nonzero(m[y0:g["ground"] + 1]); ys = ys + y0
        Y = (g["ground"] - ys) / H; X = (xs - xc) / H
        k = (X > -2) & (X < 2) & (Y >= 0) & (Y < 1.05)
        np.add.at(leg, (np.clip((Y[k] / 1.05 * 6).astype(int), 0, 5), ((X[k] + 2) / 4 * 40).astype(int)), 1)
        leg = ndi.gaussian_filter(leg / max(leg.sum(), 1), (1.2, 2.5))
        # ② 著地
        c = (Y < 0.14) & (X > -2) & (X < 2)   # 影片鏡頭略高於地面，遠側腳掌在畫面上比近側高一點；0.08 只抓得到近側
        con = np.histogram(X[c], bins=40, range=(-2, 2))[0].astype(float)
        con = ndi.gaussian_filter1d(con / max(con.sum(), 1), 2.5)
        # ③ 背線：從身體後端 +15% 身長（避開尾巴根）到最前端，每 0.1 腿長取上緣高度
        xs_all = np.nonzero(m.any(0))[0]; xr = xs_all.max()
        top = []
        for X0 in np.arange(-1.2, 2.2, 0.1):
            x = int(xc + X0 * H)
            if x < xl + 0.15 * L or x > xr or x < 0 or x >= m.shape[1] or not m[:, x].any(): top.append(np.nan); continue
            top.append((g["ground"] - np.argmax(m[:, x])) / H)
        feats.append(dict(leg=leg, con=con, top=np.array(top)))
    # 背線用「整個循環的平均背高」正規化：比的是起伏與頭的相對高低，不是兩隻貓腿長比例的差別
    ref_h = np.nanmedian(np.concatenate([f["top"] for f in feats]))
    for f in feats: f["top"] = f["top"] / ref_h
    return feats, H

def sim(a, b):
    s_leg = np.minimum(a["leg"], b["leg"]).sum() / max(np.maximum(a["leg"], b["leg"]).sum(), 1e-9)
    s_con = np.minimum(a["con"], b["con"]).sum() / max(np.maximum(a["con"], b["con"]).sum(), 1e-9)
    k = ~np.isnan(a["top"]) & ~np.isnan(b["top"])
    s_top = max(0.0, 1 - np.mean(np.abs(a["top"][k] - b["top"][k])) / 0.25) if k.sum() > 3 else 0.0
    return 0.5 * s_leg + 0.2 * s_con + 0.3 * s_top, s_leg, s_con, s_top

def compare(fr, fm, shift=None):
    N = len(fr); best = None
    for sh in ([shift] if shift is not None else range(N)):
        rows = [sim(fr[i], fm[(i + sh) % N]) for i in range(N)]
        tot = float(np.mean([r[0] for r in rows]))
        if best is None or tot > best[0]: best = (tot, sh, rows)
    return best

def sheet(ref, mod, sh, rows, out, title):
    W, Hh = 200, 150; N = len(ref)
    im = Image.new("RGB", (W * 8, (Hh + 18) * 2 + 40), (25, 25, 28)); d = ImageDraw.Draw(im)
    d.text((8, 8), title, fill=(240, 240, 240))
    def Hof(seq): return float(np.median([geom(x)["ground"] - geom(x)["belly"] for x in seq]))
    HR, HM = Hof(ref), Hof(mod)
    OFF = {}
    for seq, H in ((ref, HR), (mod, HM)):
        o = []
        for m in seq:
            g = geom(m); L, s0 = longest_run(m[int(g["ground"] - 1.2 * H)]); xs = np.nonzero(m[int(g["ground"] - H):g["ground"] + 1])[1]; o.append((xs.mean() - (s0 + L / 2)) / H)
        for m in seq: OFF[id(m)] = float(np.mean(o))
    def norm(m, H):   # 跟量分數一樣：以整圈腿長為單位、對齊地面與身體中心
        g = geom(m); L, s0 = longest_run(m[int(g["ground"] - 1.2 * H)]); c = s0 + L / 2 + OFF[id(m)] * H; s = 42 / max(H, 1)
        o = np.zeros((Hh, W), bool); yy, xx = np.nonzero(m)
        X = ((xx - c) * s + W / 2).astype(int); Y = ((yy - g["ground"]) * s + Hh - 8).astype(int)
        k = (X >= 0) & (X < W) & (Y >= 0) & (Y < Hh); o[Y[k], X[k]] = True; return ndi.binary_closing(o, iterations=1)
    for i in range(N):
        r, m = norm(ref[i], HR), norm(mod[(i + sh) % N], HM)
        rgb = np.zeros((Hh, W, 3), np.uint8); rgb[r] = (90, 160, 255); rgb[m] = (255, 170, 60); rgb[r & m] = (235, 235, 235)
        x, y = (i % 8) * W, 40 + (i // 8) * (Hh + 18)
        im.paste(Image.fromarray(rgb), (x, y)); d.text((x + 4, y + Hh + 2), f"{i:02d}  {rows[i][0]*100:.0f}%", fill=(255, 220, 120))
    im.save(out)

def template(fs):
    """多圈真貓特徵逐相位平均＝真貓模板（減少單圈取樣雜訊）"""
    out = []
    for i in range(len(fs[0])):
        out.append(dict(leg=np.mean([f[i]["leg"] for f in fs], 0), con=np.mean([f[i]["con"] for f in fs], 0),
                        top=np.nanmean([f[i]["top"] for f in fs], 0)))
    return out

if __name__ == "__main__":
    import warnings; warnings.filterwarnings("ignore")
    REF, MOD, PRE = sys.argv[1:4]
    cyc = [p for p in ("", "c2", "c3") if os.path.exists(os.path.join(REF, f"{p}q0.png"))]
    seqs = [ref_seq(REF, p) for p in cyc]; fsx = [features(q)[0] for q in seqs]
    tpl = template(fsx); res = {}
    if "--calib" in sys.argv and len(fsx) >= 3:
        loo = [compare(fsx[k], template([f for j, f in enumerate(fsx) if j != k]), 0)[0] for k in range(len(fsx))]
        res["ceiling_real_vs_real(leave-one-out)"] = float(np.mean(loo))
        res["floor_quarter_cycle_off"] = float(np.mean([compare(fsx[k], template([f for j, f in enumerate(fsx) if j != k]), 4)[0] for k in range(len(fsx))]))
        res["floor_half_cycle_off"] = float(np.mean([compare(fsx[k], template([f for j, f in enumerate(fsx) if j != k]), 8)[0] for k in range(len(fsx))]))
    m = model_seq(MOD); fm, Hm = features(m)
    tot, sh, rows = compare(tpl, fm)
    res.update(total=tot, shift=sh, leg=float(np.mean([r[1] for r in rows])), contact=float(np.mean([r[2] for r in rows])),
               topline=float(np.mean([r[3] for r in rows])), per_phase=[round(r[0], 3) for r in rows])
    json.dump(res, open(PRE + ".json", "w"), indent=1, ensure_ascii=False)
    sheet(seqs[0], m, sh, rows, PRE + ".png", f"total {tot*100:.1f}%  leg {res['leg']*100:.0f}  contact {res['contact']*100:.0f}  topline {res['topline']*100:.0f}  (blue=real cat, orange=model, white=overlap)")
    print("SCORE", json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in res.items() if k != "per_phase"}, ensure_ascii=False))
