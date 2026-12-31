"""龍捲風沿著一條小街走、風速從 EF0 一路加到 EF5：垃圾桶、棚子、屋頂、貨車、磚牆依序飛走，最後只剩一間混凝土圓頂屋（Wrecktonic，2026-12-31）。
- **只有一個量在變**：最大風速。每樣東西鬆脫時的風速由 _tornado_sim.py 算出來（stats.json），不是手排的。
- 圓頂屋為什麼還在：整塊鋼筋混凝土約 90 公噸（殼厚 15 公分是假設），EF5 往上掀的力約 39 公噸，要到約 424 km/h 才推得動；沒有屋簷也沒有接縫可以掀。
- 真實時間播放，換鏡頭時跳過幾秒；最後整段倒帶（零件飛回去、房子自己蓋好）接回第 1 格。
- 畫面：零件全部是真的盒子，每種零件一個網格、每格用 numpy 重寫頂點；漏斗雲用 craft_saturn.Billow。
用法：blender -b --factory-startup -noaudio -P world_phys_tornado_street.py -- params.json outdir
"""
import bpy, bmesh, math, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, noise as mnoise

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
FPS = 24; sc.render.fps = FPS; OUT_END = 468
T00 = time.time()
import _tornado_sim as S
import craft_giants as G
import craft_people as PP
import craft_saturn as V_
nss = G.nss
def s01(x): x = min(1., max(0., x)); return x * x * (3 - 2 * x)
def hexc(h): h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255 + .055) / 1.055) ** 2.4 if int(h[i:i + 2], 16) > 10 else int(h[i:i + 2], 16) / 255 / 12.92 for i in (0, 2, 4))
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]

# ============================================================ 模擬（算過就讀暫存）
import hashlib
_h = hashlib.sha256(open(os.path.join(HERE, "_tornado_sim.py"), "rb").read()).hexdigest()[:12]
_c = os.path.join(HERE, "_cache", f"tornado2_{_h}.npz"); os.makedirs(os.path.dirname(_c), exist_ok=True)
if os.path.exists(_c):
    z_ = np.load(_c, allow_pickle=True); TP, TQ, STATS, TREL = z_["P"], z_["Q"], json.loads(str(z_["st"])), z_["trel"]; TW = S.layout(); AR = TW.arrays()
else:
    TW, AR, o_, STATS = S.run(); TP, TQ, TREL = o_["P"], o_["Q"], o_["trel"]; np.savez(_c, P=TP, Q=TQ, st=json.dumps(STATS), trel=TREL)
json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), ensure_ascii=False)
print("STATS", json.dumps(STATS)); print("SIM sec", round(time.time() - T00, 1))
if P.get("sim_only"): sys.exit(0)
KIND = AR["kind"]
def pose(t):
    x = min(max((t - S.T0) * 30, 0), len(TP) - 1.001); i = int(x); a = x - i
    p = TP[i] * (1 - a) + TP[i + 1] * a; q0, q1 = TQ[i], TQ[i + 1]; sg = np.where((q0 * q1).sum(1) < 0, -1, 1)[:, None]
    q = q0 * (1 - a) + q1 * sg * a
    return p, q / np.linalg.norm(q, axis=1)[:, None]

# ============================================================ 材質
SUN = np.array((-.60, -.62, .50)); SUN = SUN / np.linalg.norm(SUN)
def pmat(name, rough=.7, raw=None, bump=.25, scale=5., metal=0., coat=0., dirt=.30, col=None):
    """零件材質：頂點顏色 col＋髒污；raw＝沒上漆的面（磚的斷面、板子的切口）的顏色，靠屬性 side 分。"""
    k = G.Nodes(name); lc = k.attr("lc", "Vector"); c = k.attr("col", "Color") if col is None else col
    n1, n2 = k.noise(lc, scale, 5), k.noise(lc, scale * 7, 3)
    if raw: c = k.mix(k.attr("side"), k.mix(n2, tuple(x * .7 for x in raw), raw), c)
    d = k.math("MULTIPLY", k.rng(n1, .42, .72), dirt)
    c = k.mix(d, c, (.10, .085, .065))
    k.put(k.b.inputs["Base Color"], c); k.put(k.b.inputs["Roughness"], k.rng(n1, .2, .8, rough - .10, rough + .12)); k.b.inputs["Metallic"].default_value = metal; k.b.inputs["Coat Weight"].default_value = coat
    k.L.new(k.bump(n2, bump, .01), k.b.inputs["Normal"])
    return k.m
def smat(name, col, rough=.7, scale=3., bump=.2, amp=.25, col2=None, metal=0., coat=0., emit=0., dist=.02):
    """不動的東西：物件座標雜訊。"""
    k = G.Nodes(name); tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]; a, b = k.noise(tc, scale, 6), k.noise(tc, scale * 9, 4)
    c2 = col2 or tuple(x * (1 - amp) for x in col); c = k.mix(k.rng(a, .32, .68), c2, col); c = k.mix(k.rng(b, .35, .75, 0, amp), c, tuple(x * .6 for x in col))
    k.put(k.b.inputs["Base Color"], c); k.put(k.b.inputs["Roughness"], k.rng(b, .3, .7, max(.02, rough - .08), min(1, rough + .08))); k.b.inputs["Metallic"].default_value = metal; k.b.inputs["Coat Weight"].default_value = coat
    k.L.new(k.bump(b, bump, dist), k.b.inputs["Normal"])
    if emit: k.put(k.b.inputs["Emission Color"], col); k.b.inputs["Emission Strength"].default_value = emit
    return k.m

# ============================================================ 零件模板：每件＝幾個盒子（中心、半長、材質編號、上漆面）
def cbox(h, b):
    """24 點倒角盒：頂點依軸分三組，組 k 在 ±k 面上。"""
    b = min(b, .45 * min(h)); V, A = [], []
    for ax in range(3):
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    s = np.array((sx, sy, sz), float); V.append(s * [h[j] - (0 if j == ax else b) for j in range(3)]); A.append(ax)
    return np.array(V), np.array(A)
def _cfaces():
    I = lambda ax, sx, sy, sz: ax * 8 + (sx > 0) * 4 + (sy > 0) * 2 + (sz > 0); F = []
    def put(f, n):
        F.append((f, n))
    for ax in range(3):
        for s in (-1, 1):
            o = [(-1, -1), (1, -1), (1, 1), (-1, 1)]; q = []
            for a, b in o: c = [0, 0, 0]; c[ax] = s; c[(ax + 1) % 3] = a; c[(ax + 2) % 3] = b; q.append(I(ax, *c))
            F.append(q if s > 0 else q[::-1])
    for a1 in range(3):                                # 12 條邊
        a2 = (a1 + 1) % 3; a3 = (a1 + 2) % 3
        for s1 in (-1, 1):
            for s2 in (-1, 1):
                def c(a, s3): v = [0, 0, 0]; v[a1] = s1; v[a2] = s2; v[a3] = s3; return I(a, *v)
                q = [c(a1, -1), c(a2, -1), c(a2, 1), c(a1, 1)]; F.append(q if s1 * s2 > 0 else q[::-1])
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1): q = [I(0, sx, sy, sz), I(1, sx, sy, sz), I(2, sx, sy, sz)]; F.append(q if sx * sy * sz > 0 else q[::-1])
    return F
F24 = [f for f in _cfaces() if isinstance(f, list)]
F24Q, F24T = np.array([f for f in F24 if len(f) == 4]), np.array([f for f in F24 if len(f) == 3])

def parts(kind, h, rng):
    """(中心, 半長, 倒角, 材質槽)；材質槽：0 上漆 1 木/灰 2 玻璃 3 金屬 4 布 5 深色 6 白漆"""
    x, y, z = h
    if kind == "block": return [((0, 0, 0), h, .012, 0)]
    if kind == "board": return [((0, 0, 0), h, .010, 0)]
    if kind == "plank": return [((0, 0, 0), h, .006, 0)]
    if kind == "picket": return [((0, 0, 0), h, .008, 6), ((0, .030, .22), (.16, .012, .035), .005, 6), ((0, .030, -.22), (.16, .012, .035), .005, 6)]
    if kind == "rafter": return [((0, 0, 0), h, .008, 1)]
    if kind == "tin": return [((0, 0, 0), (x, y, .004), .001, 3)] + [((0, -y + (i + .5) * y / 4, .012), (x, .022, .012), .006, 3) for i in range(8)]
    if kind == "roof":
        L = [((0, 0, -.02), (x, y, .020), .004, 1)]
        for i in range(4):
            n = 3; cx = -x + (i + .5) * x / 2
            for j in range(n):
                w = y / n; L.append(((cx, -y + (2 * j + 1) * w, .012 + .006 * ((i + j) % 2)), (x / 4 + .012, w - .008, .011), .004, 0))
        return L
    if kind == "window":
        f = .055; L = [((0, 0, s * (z - f)), (x, y, f), .008, 6) for s in (-1, 1)] + [((s * (x - f), 0, 0), (f, y, z - 2 * f), .008, 6) for s in (-1, 1)]
        return L + [((0, 0, 0), (.022, y * .7, z - 2 * f), .004, 6), ((0, 0, 0), (x - 2 * f, y * .7, .022), .004, 6), ((0, 0, 0), (x - 2 * f, .008, z - 2 * f), .002, 2)]
    if kind == "door": return [((0, 0, 0), h, .010, 0)] + [((0, 0, dz), (x * .66, y + .012, .34), .010, 0) for dz in (-.5, .4)] + [((x * .78, 0, -.05), (.03, y + .05, .03), .01, 3)]
    if kind == "bin":
        L = [((0, 0, -.06), (x * .92, y * .88, z - .10), .05, 0), ((0, 0, z - .07), (x, y, .035), .02, 0), ((0, -y + .02, z - .13), (x * .8, .02, .02), .01, 5)]
        return L + [((s * x * .8, -y * .8, -z + .10), (.03, .10, .10), .03, 5) for s in (-1, 1)]
    if kind == "chair":
        L = [((0, 0, -.02), (x * .9, y * .9, .018), .01, 0)] + [((sx * x * .85, sy * y * .85, -.22), (.022, .022, .20), .006, 0) for sx in (-1, 1) for sy in (-1, 1)]
        return L + [((0, y * .9, .10 + i * .11), (x * .85, .014, .035), .006, 0) for i in range(3)] + [((sx * x * .9, y * .9, .16), (.022, .02, .25), .006, 0) for sx in (-1, 1)] + [((sx * x * .92, 0, .14), (.022, y * .85, .014), .006, 0) for sx in (-1, 1)]
    if kind == "sofa": return [((0, 0, -.16), (x, y, .17), .05, 4), ((0, y - .10, .10), (x, .11, .30), .06, 4)] + [((s * (x - .10), 0, .02), (.11, y, .24), .06, 4) for s in (-1, 1)] + [((s * .37, -.06, .06), (.35, y * .7, .07), .04, 4) for s in (-1, 1)]
    if kind == "bed": return [((0, 0, -.18), (x, y, .10), .02, 1), ((0, 0, .02), (x * .98, y * .97, .12), .05, 6), ((x * .15, 0, .10), (x * .8, y * .99, .07), .04, 4), ((-x + .03, 0, .12), (.03, y, .30), .02, 1), ((-x * .72, 0, .17), (.16, y * .7, .05), .04, 6)]
    if kind == "fridge": return [((0, 0, 0), h, .03, 6), ((0, -y - .01, -.22), (x * .97, .02, z * .70), .015, 6), ((0, -y - .01, z * .74), (x * .97, .02, z * .24), .015, 6), ((x * .75, -y - .05, .1), (.012, .012, .22), .005, 3)]
    if kind == "tub": return [((0, 0, -z + .05), (x * .92, y * .88, .05), .04, 6)] + [((s * (x - .05), 0, 0), (.05, y, z), .03, 6) for s in (-1, 1)] + [((0, s * (y - .05), 0), (x, .05, z), .03, 6) for s in (-1, 1)]
    raise KeyError(kind)

PAL = {"house": ["#e9b83a", "#5aa7c9", "#e2705a", "#b8402c", "#e8dcc0", "#3f86c0"], "roof": ["#4a4d55", "#6b3d30", "#3d4a58", "#474a4e", "#7a3b2b", "#52443c"],
       "bin": ["#2f7a45", "#2a5fa8", "#d8a51e"], "chair": ["#f2f2ee", "#e8582e", "#36a0b8"], "scrap": ["#efeadd", "#8a7a4a", "#6d8f3c", "#c9b58a"], "leaf": ["#4f7a2c", "#6a8f34", "#3d6828"], "shed": ["#a5532f", "#5f7f63"]}
PAL = {k: np.array([hexc(c) for c in v]) for k, v in PAL.items()}
class Pieces:
    """同一群零件一個網格：基準頂點（零件座標）＋每格整批旋轉平移。"""
    def __init__(self, name, idx, mats):
        r = np.random.default_rng(len(name)); self.idx = np.asarray(idx); BV, BI, FF, MI, COL, SD = [], [], [], [], [], []; nv = 0
        for n, i in enumerate(self.idx):
            kd, h = KIND[i], AR["half"][i]; ci = int(AR["colr"][i])
            pal = PAL["house"] if kd in ("block", "board") else PAL["roof"] if kd in ("roof", "door", "sofa", "bed", "fridge", "tub") else PAL.get(kd, PAL["shed"])
            c0 = pal[ci % len(pal)] * r.uniform(.84, 1.10)
            if kd in ("sofa", "bed"): c0 = PAL["house"][(ci + 2) % 6] * .8
            for ctr, hh, b, mt in parts(kd, h, r):
                v, ax = cbox(hh, b); c = c0 * (r.uniform(.80, 1.14) if kd == "roof" else 1)
                BV.append(v + ctr); BI.append(np.full(24, n)); COL.append(np.tile(np.r_[c, 1], (24, 1))); SD.append((ax == 1) * 1. if kd in ("block", "board") else np.ones(24)); FF.append(nv); MI.append(mt); nv += 24
        self.B, self.I = np.concatenate(BV), np.concatenate(BI); FF = np.array(FF)
        Q = (FF[:, None, None] + F24Q[None]).reshape(-1, 4); Tt = (FF[:, None, None] + F24T[None]).reshape(-1, 3)
        me = bpy.data.meshes.new(name); me.vertices.add(nv); nl = Q.size + Tt.size; me.loops.add(nl); me.polygons.add(len(Q) + len(Tt))
        me.loops.foreach_set("vertex_index", np.r_[Q.ravel(), Tt.ravel()].astype("i")); me.polygons.foreach_set("loop_start", np.r_[np.arange(len(Q)) * 4, Q.size + np.arange(len(Tt)) * 3].astype("i"))
        me.polygons.foreach_set("material_index", np.r_[np.repeat(MI, len(F24Q)), np.repeat(MI, len(F24T))].astype("i")); me.vertices.foreach_set("co", self.B.astype("f").ravel()); me.update(calc_edges=True); me.validate()
        for m in mats: me.materials.append(m)
        a = me.attributes.new("col", "FLOAT_COLOR", "POINT"); a.data.foreach_set("color", np.concatenate(COL).astype("f").ravel())
        self.o = bpy.data.objects.new(name, me); sc.collection.objects.link(self.o); PP.attr(self.o, "side", np.concatenate(SD)); off = r.uniform(0, 50, (len(self.idx), 3)); PP.attr(self.o, "lc", self.B + off[self.I], "FLOAT_VECTOR")
    def put(self, p, R, hide):
        q = p[self.idx].copy(); q[hide[self.idx]] = (0, 0, -60); V = np.einsum("nij,nj->ni", R[self.idx][self.I], self.B) + q[self.I]
        self.o.data.vertices.foreach_set("co", V.astype("f").ravel()); self.o.data.update()
M_WOOD = pmat("wood", .75, col=hexc("#94754f"), scale=9, bump=.4); M_GLASS = smat("glass", (.05, .075, .09), .06, coat=1., amp=.1, bump=0.); M_METAL = pmat("metal", .38, col=hexc("#9aa3a8"), metal=.85, scale=4)
M_CLOTH = pmat("cloth", .9, scale=12, bump=.5); M_BLACK = pmat("black", .6, col=(.02, .02, .022)); M_WHITE = pmat("white", .5, col=hexc("#ece8de"), dirt=.22)
MATS = lambda m0: [m0, M_WOOD, M_GLASS, M_METAL, M_CLOTH, M_BLACK, M_WHITE]
GR = [("masonry", ("block",), pmat("masonry", .85, raw=hexc("#9b978c"), bump=.6, scale=6)), ("siding", ("board",), pmat("siding", .6, raw=hexc("#6b5338"), bump=.3)),
      ("roofs", ("roof",), pmat("shingle", .92, bump=.8, scale=9)), ("stuff", ("plank", "tin", "rafter", "window", "door", "picket", "bin", "chair", "sofa", "bed", "fridge", "tub"), pmat("painted", .5, bump=.2))]
PCS = [Pieces(n, np.where(np.isin(KIND, k))[0], MATS(m)) for n, k, m in GR]
class Bits:
    """樹葉團和碎屑：每件幾片小四邊形。"""
    def __init__(self, name, kind, m, quads, seed):
        r = np.random.default_rng(seed); self.idx = np.where(KIND == kind)[0]; n = len(self.idx); h = AR["half"][self.idx]; B = []; C_ = []; c = PAL[kind][AR["colr"][self.idx].astype(int) % len(PAL[kind])]
        for j in range(quads):
            if kind == "leaf":
                d = r.normal(0, 1, (n, 3)); d /= np.linalg.norm(d, axis=1)[:, None]; ctr = d * h * r.uniform(.2, 1.05, n)[:, None]; u = np.cross(d, r.normal(0, 1, (n, 3))); u /= np.linalg.norm(u, axis=1)[:, None]; w = np.cross(d, u) + d * r.uniform(-.5, .5, n)[:, None]; L, W = r.uniform(.08, .15, n)[:, None], r.uniform(.045, .075, n)[:, None]
                B.append(np.stack([ctr - u * L, ctr - w * W, ctr + u * L, ctr + w * W], 1)); C_.append(np.repeat((c * r.uniform(.6, 1.35, n)[:, None])[:, None], 4, 1))
            else:
                z = np.zeros(n); B.append(np.stack([np.stack([sx * h[:, 0], sy * h[:, 1], z + .02 * sx * sy], 1) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1)); C_.append(np.repeat(c[:, None], 4, 1))
        self.B = np.stack(B, 1).reshape(-1, 3); self.I = np.repeat(np.arange(n), 4 * quads); N = len(self.B) // 4
        self.o = G.obj(name, self.B, np.arange(N * 4).reshape(-1, 4).tolist(), m, False); a = self.o.data.attributes.new("col", "FLOAT_COLOR", "POINT"); C2 = np.stack(C_, 1).reshape(-1, 3); a.data.foreach_set("color", np.c_[C2, np.ones(len(C2))].astype("f").ravel()); PP.attr(self.o, "lc", self.B, "FLOAT_VECTOR")
        self.gone = r.random(n) < .72; self.B0 = self.B.copy()
    def put(self, p, R, hide, t=0.):
        if KIND[self.idx[0]] == "leaf":                    # 鬆脫後葉團散開：變小，多數一秒多就散光
            u = np.clip((t - np.nan_to_num(TREL[self.idx], nan=1e9)) / 1.3, 0, 1); self.B = self.B0 * (1 - u * np.where(self.gone, 1., .62))[self.I, None]
        Pieces.put(self, p, R, hide)
def leafmat():
    k = G.Nodes("leaf"); c = k.attr("col", "Color"); k.put(k.b.inputs["Base Color"], c); k.b.inputs["Roughness"].default_value = .6; k.b.inputs["Subsurface Weight"].default_value = 0.
    t = k.N.new("ShaderNodeBsdfTranslucent"); k.put(t.inputs[0], c); mx = k.N.new("ShaderNodeMixShader"); mx.inputs[0].default_value = .35; o = next(x for x in k.N if x.type == "OUTPUT_MATERIAL"); k.L.new(k.b.outputs[0], mx.inputs[1]); k.L.new(t.outputs[0], mx.inputs[2]); k.L.new(mx.outputs[0], o.inputs[0]); return k.m
M_LEAF = leafmat()
PCS += [Bits("leaves", "leaf", M_LEAF, 34, 4), Bits("scraps", "scrap", M_LEAF, 1, 5)]
# ---------- 貨車
import craft_lightning as CL
before = set(bpy.data.objects); van = CL.Van(); VANO = [o for o in bpy.data.objects if o not in before]
for o in VANO:
    if o.type == "LIGHT": bpy.data.objects.remove(o)
VROOT = PP.empty("vanroot", None, (0, 0, 0)); van.g.parent = VROOT; van.g.location = (0, -2.85, -1.32); IV = int(np.where(KIND == "van")[0][0])
print("PIECES sec", round(time.time() - T00, 1), sum(len(p.B) for p in PCS))

# ============================================================ 地面、街道、地基、圓頂
rs = np.random.default_rng(2)
def bx(bm, lo, hi, bev=.0, mi=0):
    r_ = bmesh.ops.create_cube(bm, size=1.); vs = r_["verts"]
    for v in vs: v.co = [lo[j] + (v.co[j] + .5) * (hi[j] - lo[j]) for j in range(3)]
    fs = {f for v in vs for f in v.link_faces}
    for f in fs: f.material_index = mi
    if bev: bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=bev, segments=2, affect="EDGES", profile=.6)
def fin(name, bm, mats, smooth=False):
    me = bpy.data.meshes.new(name); bm.normal_update(); bm.to_mesh(me); bm.free(); [me.materials.append(m) for m in mats]; me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons)); o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o
def ground():
    k = G.Nodes("grass"); tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]; a, b, c = k.noise(tc, .035, 5), k.noise(tc, .9, 5), k.noise(tc, 14, 4)
    col = k.mix(k.rng(a, .35, .65), hexc("#56632f"), hexc("#7f7b48")); col = k.mix(k.rng(b, .4, .7, 0, .6), col, hexc("#3f4f25")); col = k.mix(k.rng(c, .35, .7, 0, .55), col, hexc("#8f8858")); d_ = k.noise(tc, .22, 6); col = k.mix(k.rng(d_, .56, .66, 0, .85), col, hexc("#6b5439"))
    k.put(k.b.inputs["Base Color"], col); k.b.inputs["Roughness"].default_value = .95; k.L.new(k.bump(c, .6, .05), k.b.inputs["Normal"])
    n = 90; g = np.sinh(np.linspace(-1, 1, n) * 4.2) / math.sinh(4.2) * 2400; X, Y = np.meshgrid(g, g + 40, indexing="ij"); r = np.hypot(X, Y - 40); Z = nss(r, 170, 1300) * (16 + 26 * np.sin(X * .004 + 1) * np.cos(Y * .0033)) - .02
    G.obj("ground", np.stack([X, Y, Z], -1).reshape(-1, 3), [(i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1) for i in range(n - 1) for j in range(n - 1)], k.m)
ground()
ASPH = smat("asphalt", hexc("#56565a"), .9, .7, .8, .5, dist=.012, col2=hexc("#37373a")); CONC = smat("concrete", hexc("#b9b4a7"), .85, 1.6, .4, .28); LINE = smat("line", hexc("#e6c24a"), .7, 4., .3, .4); FLOOR = smat("floor", hexc("#9c7448"), .6, 2.5, .3, .3)
bm = bmesh.new(); bx(bm, (-3.5, -140, -.2), (3.5, 420, .03)); fin("street", bm, [ASPH])
bm = bmesh.new()
for s in (-1, 1):
    for i in range(110):
        y = -80 + i * 2.4
        bx(bm, (min(s * 3.5, s * 3.72), y, -.1), (max(s * 3.5, s * 3.72), y + 2.385, .15), .02); bx(bm, (min(s * 3.74, s * 5.6), y, -.1), (max(s * 3.74, s * 5.6), y + 2.37, .11), .012)
fin("walk", bm, [CONC])
bm = bmesh.new(); [bx(bm, (-.09, -80 + i * 6, .03), (.09, -77 + i * 6, .055)) for i in range(60)]; fin("dash", bm, [LINE])
bm = bmesh.new(); bf = bmesh.new()
for cx, cy, ex, ey, ez in TW.boxes:
    bx(bm, (cx - ex - .15, cy - ey - .15, -.2), (cx + ex + .15, cy + ey + .15, .0), .03)
    if ez > 2.4:
        bx(bf, (cx - ex + .28, cy - ey + .28, -.1), (cx + ex - .28, cy + ey - .28, .045)); s = 1 if cx < 0 else -1; x0, x1 = sorted((cx + s * (ex + .15), s * -5.62)); bx(bm, (x0, cy - .7, -.1), (x1, cy + .7, .06), .015)
bx(bm, (-12., 49.2, -.1), (-5.62, 56.8, .05), .02); fin("slabs", bm, [CONC]); fin("floors", bf, [FLOOR])
DX, DY, DR = S.DOME
def domemat():
    k = G.Nodes("dome"); tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]; a, b, c = k.noise(tc, .55, 6), k.noise(tc, 5, 5), k.noise(tc, 34, 4); sx = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(tc, sx.inputs[0]); st = k.noise(tc, 2.2, 4, stretch=(1, 1, .12))
    col = k.mix(k.rng(a, .3, .7), hexc("#efe9da"), hexc("#dcd3bf")); col = k.mix(k.math("MULTIPLY", k.rng(st, .5, .75), .40), col, hexc("#9a9282")); col = k.mix(k.math("MULTIPLY", k.rng(sx.outputs[2], 1.2, 0.), .45), col, hexc("#8a7c62"))
    dv = k.N.new("ShaderNodeValue"); dv.name = "DIRT"; m1, m2 = k.noise(tc, 1.1, 7), k.noise(tc, 7.5, 3); col = k.mix(k.math("MULTIPLY", k.rng(m1, .40, .66), k.math("MULTIPLY", dv.outputs[0], .75)), col, hexc("#7a6248")); col = k.mix(k.math("MULTIPLY", k.rng(m2, .63, .68), dv.outputs[0]), col, hexc("#4a3d31"))
    k.put(k.b.inputs["Base Color"], col); k.put(k.b.inputs["Roughness"], k.rng(b, .3, .7, .62, .82)); k.L.new(k.bump(c, .25, .02, k.bump(b, .3, .05)), k.b.inputs["Normal"]); return k.m
M_DOME = domemat(); TEAL = smat("teal", hexc("#1f8a8c"), .45, 3., .2, .25, coat=.3); STEEL = smat("steel", hexc("#7d858a"), .4, 3., .15, .2, metal=.8)
def dome():
    nu, nv = 144, 40; V = []
    for j in range(nv + 1):
        a = math.pi / 2 * j / nv
        for i in range(nu):
            u = 2 * math.pi * i / nu; r = DR - .035 * math.exp(-((i % 12) - (0 if i % 12 < 6 else 12)) ** 2 / .18) * (j < nv - 2) - .03 * (j in (13, 26)); V.append((r * math.cos(a) * math.cos(u), r * math.cos(a) * math.sin(u), r * math.sin(a)))
    F = [(j * nu + i, j * nu + (i + 1) % nu, (j + 1) * nu + (i + 1) % nu, (j + 1) * nu + i) for j in range(nv) for i in range(nu)]
    o = G.obj("dome", V, F, M_DOME); o.location = (DX, DY, 0)
    def arch(w, h, d0, d1, th, m, nm, az, solid=False):
        """拱形門框／雨庇：從圓頂表面伸出來。az＝朝向。"""
        q = [(-w, 0)] + [(-w, h * .5)] + [(w * -math.cos(math.pi * i / 24), h * .5 + w * math.sin(math.pi * i / 24)) for i in range(1, 24)] + [(w, h * .5), (w, 0)]
        n = len(q); q2 = [(x * (w + th) / w, z if z == 0 else z + (th if z > h * .5 else 0)) for x, z in q]; V = []
        for ring, y in ((q, d1), (q2, d1), (q2, d0), (q, d0)): V += [(x, y, z) for x, z in ring]
        F = [(a * n + i, a * n + i + 1, b * n + i + 1, b * n + i) for a, b in ((0, 1), (1, 2), (3, 0)) for i in range(n - 1)]
        if solid: V, F = [(x, d1, z) for x, z in q], [list(range(n))]
        o = G.obj(nm, V, F, m, False); o.data.set_sharp_from_angle(angle=.6); o.rotation_euler = (0, 0, az); o.location = (DX, DY, 0); bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free(); return o
    A = .35                                          # 門朝鏡頭偏街道
    arch(.80, 2.5, -DR + .9, -DR - .55, .20, M_DOME, "porch", A); arch(.80, 2.5, 0, -DR - .05, 0, TEAL, "doorface", A, True)
    bm = bmesh.new()
    for dz in (.35, 1.05): bx(bm, (-.56, -DR - .12, dz), (.56, -DR - .04, dz + .52), .03)
    bx(bm, (.50, -DR - .20, 1.02), (.58, -DR - .06, 1.22), .02, 1); bx(bm, (-.95, -DR - .9, -.05), (.95, -DR - .1, .14), .03, 2); o = fin("doorpanels", bm, [TEAL, STEEL, CONC]); o.rotation_euler = (0, 0, A); o.location = (DX, DY, 0)
    for az in (A - .72, A + .72, A - 1.5, A + 1.5):       # 圓窗：深框＋鋼格
        el = .36; M = Matrix.Translation((DX, DY, 0)) @ Matrix.Rotation(az, 4, "Z") @ Matrix.Rotation(-el, 4, "X") @ Matrix.Translation((0, -DR, 0)) @ Matrix.Rotation(math.pi / 2, 4, "X")
        bm = bmesh.new(); n = 48; pr = [(.52, -.30), (.52, .06), (.56, .12), (.68, .12), (.72, .06), (.72, -.30)]; R_ = [[bm.verts.new((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)) for i in range(n)] for r, z in pr]
        for a, b in zip(R_[:-1], R_[1:]):
            for i in range(n): bm.faces.new((a[i], b[i], b[(i + 1) % n], a[(i + 1) % n]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces); o = fin("rim", bm, [M_DOME], True); o.matrix_world = M; o.data.set_sharp_from_angle(angle=.7)
        bm = bmesh.new(); f = bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=.53); [setattr(v.co, "z", .02) for v in f["verts"]]; o = fin("pane", bm, [M_GLASS]); o.matrix_world = M
        bm = bmesh.new(); bx(bm, (-.03, -.52, .035), (.03, .52, .075), .008); bx(bm, (-.52, -.03, .035), (.52, .03, .075), .008); o = fin("bars", bm, [STEEL]); o.matrix_world = M
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=96, radius1=DR + .55, radius2=DR + .45, depth=.30); o = fin("ring", bm, [CONC]); o.location = (DX, DY, .02)
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=.42, radius2=.34, depth=.5); o = fin("vent", bm, [STEEL], True); o.location = (DX, DY, DR + .1); o.data.set_sharp_from_angle(angle=.6)
dome()
# ---------- 樹幹（葉子被剝光，樹幹留著）、遠處樹林、電線桿、草
BARK = smat("bark", hexc("#5b4632"), .95, 6., .9, .4)
TREES = [(-7.6, 91, 4.4), (8.2, 88, 4.0), (-8, 66, 4.7), (19.5, 64, 4.3), (-20, 42, 4.6), (7.9, 40, 4.4), (-20.5, 17, 4.6), (20.8, 16, 4.2)]
import _craft as C
for x, y, h in TREES:
    V, F = [], []
    def limb(a, b, r0, r1, n=7, seg=10):
        pts = np.array([np.array(a) + (np.array(b) - np.array(a)) * u + np.array((math.sin(u * 5 + a[2]), math.cos(u * 4 + a[0]), 0)) * .07 * u for u in np.linspace(0, 1, n)]); v = np.asarray(C.tubev(pts, np.linspace(r0, r1, n), seg)).reshape(-1, 3); F.extend([[i + len(V) for i in f] for f in C.quads(n, seg)]); V.extend(v.tolist())
    limb((0, 0, -.1), (0, 0, h), .19, .10)
    for i in range(9): a = i * 2.4; z = h * (.55 + .05 * i); l = 1.5 - .06 * i; limb((0, 0, z), (l * math.cos(a), l * math.sin(a), z + .9), .07, .015)
    o = G.obj("trunk", V, F, BARK); o.location = (x, y, 0)
def treeline():
    r = np.random.default_rng(8); B = []; C_ = []
    for _ in range(420):
        a = r.uniform(-.2, math.pi + .2); d = r.uniform(230, 520); x, y = d * math.cos(a), 40 + d * math.sin(a); s = r.uniform(5, 11); hz = s01((d - 200) / 420) * .55; g0 = float(nss(math.hypot(x, y - 40), 170, 1300)) * 20
        for _ in range(46):
            q = r.normal(0, 1, 3); q /= np.linalg.norm(q); c = np.array((x, y, g0 + s * .55)) + q * np.array((s * .75, s * .75, s * .6)) * r.uniform(.6, 1); u = np.cross(q, r.normal(0, 1, 3)); u /= np.linalg.norm(u); w = np.cross(q, u); e = s * .26
            B += [c - u * e, c - w * e, c + u * e, c + w * e]; k = (.6 + .5 * q[2]) * r.uniform(.8, 1.2); C_ += [np.array(hexc("#3e5526")) * k * (1 - hz) + np.array((.20, .25, .26)) * hz] * 4
    o = G.obj("treeline", B, np.arange(len(B)).reshape(-1, 4).tolist(), M_LEAF, False); a = o.data.attributes.new("col", "FLOAT_COLOR", "POINT"); a.data.foreach_set("color", np.c_[np.array(C_), np.ones(len(C_))].astype("f").ravel())
treeline()
def grass():
    r = np.random.default_rng(9); n = 170000; x = r.uniform(-34, 52, n); y = -62 + 165 * r.random(n) ** 1.3
    for x0, x1, y0, y1, m in ((13, 42, -20, 3, 230000), (5.8, 17, 2, 25, 90000), (6, 17, 60, 73, 40000)): x, y = np.r_[x, r.uniform(x0, x1, m)], np.r_[y, r.uniform(y0, y1, m)]
    n = len(x); ok = np.abs(x) > 5.75
    for cx, cy, ex, ey, ez in TW.boxes: ok &= ~((np.abs(x - cx) < ex + .2) & (np.abs(y - cy) < ey + .2)); ok &= ~((np.abs(y - cy) < .8) & (np.abs(x) < abs(cx)) & (x * cx > 0) & (ez > 2.4))
    ok &= np.hypot(x - DX, y - DY) > DR + .6; ok &= ~((x > -12.1) & (x < -5.6) & (y > 49) & (y < 57)); x, y = x[ok], y[ok]; n = len(x); a = r.normal(2.6, .9, n); h = r.uniform(.05, .17, n) * (1 + .9 * (r.random(n) < .06)) * (.55 + .9 * (np.sin(x * 1.7 + np.sin(y * 1.3) * 2) * np.cos(y * 1.9 + x * .6) * .5 + .5)); w = r.uniform(.006, .013, n); b = h * r.uniform(.5, 1.5, n); dx, dy = np.cos(a), np.sin(a); z = np.zeros(n)
    q_ = lambda sx, sy, zz: np.stack([x + dx * sx - dy * sy, y + dy * sx + dx * sy, zz], 1)
    V = np.stack([q_(0, w, z - .02), q_(0, -w, z - .02), q_(b * .35, -w * .8, h * .62), q_(b * .35, w * .8, h * .62), q_(b, 0, h)], 1).reshape(-1, 3); i5 = np.arange(n)[:, None] * 5
    o = G.obj("blades", V, (i5 + [0, 1, 2, 3]).tolist() + (i5 + [3, 2, 4]).tolist(), M_LEAF, False); c = np.array(hexc("#6f7f33")) * r.uniform(.6, 1.35, n)[:, None] * np.where(r.random(n) < .25, 1.4, 1.)[:, None]; at = o.data.attributes.new("col", "FLOAT_COLOR", "POINT"); at.data.foreach_set("color", np.repeat(np.c_[c, np.ones(n)], 5, 0).astype("f").ravel()); o.visible_shadow = False
grass()

# ============================================================ 天空、光
w_ = bpy.data.worlds.new("storm"); sc.world = w_; w_.use_nodes = True; N, L = w_.node_tree.nodes, w_.node_tree.links; bg = next(n for n in N if n.type == "BACKGROUND")
tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0]); cr = N.new("ShaderNodeValToRGB"); L.new(sp.outputs[2], cr.inputs[0]); e_ = cr.color_ramp.elements
e_[0].position, e_[0].color = 0., (*hexc("#c9b98a"), 1); e_[1].position, e_[1].color = .55, (*hexc("#27343d"), 1)
for p_, c_ in ((.05, "#b9b592"), (.13, "#7d9391"), (.28, "#465a62")): q = e_.new(p_); q.color = (*hexc(c_), 1)
nz = N.new("ShaderNodeTexNoise"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, 1, 3.2); L.new(tc.outputs["Generated"], mp.inputs[0]); L.new(mp.outputs[0], nz.inputs["Vector"]); nz.inputs["Scale"].default_value = 3.; nz.inputs["Detail"].default_value = 7
mr = N.new("ShaderNodeMapRange"); L.new(nz.outputs["Fac"], mr.inputs[0]); mr.inputs[1].default_value, mr.inputs[2].default_value, mr.inputs[3].default_value, mr.inputs[4].default_value = .3, .7, .72, 1.22
vm = N.new("ShaderNodeVectorMath"); vm.operation = "SCALE"; L.new(cr.outputs[0], vm.inputs[0]); L.new(mr.outputs[0], vm.inputs["Scale"]); L.new(vm.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = P.get("sky", .85)
sl = bpy.data.lights.new("sun", "SUN"); sl.energy, sl.angle, sl.color = P.get("sun", 4.2), .02, (1., .87, .68); so = bpy.data.objects.new("sun", sl); sc.collection.objects.link(so); so.rotation_euler = Vector(SUN).to_track_quat("Z", "Y").to_euler()

# ============================================================ 漏斗雲
class Funnel:
    N = (4200, 900, 620, 330)                         # 漏斗、地面塵裙、雲底、甩出去的塵
    def __init__(self):
        r = np.random.default_rng(6); self.k = np.repeat(np.arange(4), self.N); n = len(self.k); self.u, self.q, self.e, self.s, self.w = r.random(n), r.uniform(0, 2 * math.pi, n), r.normal(0, 1, n), np.clip(r.lognormal(0, .35, n), .5, 2.), r.random(n)
        self.b = V_.Billow(n, SUN, 7, ((.040, .046, .050), (.56, .52, .45)), ((.050, .037, .026), (.155, .112, .072)), planes=(420., -60.))
    def axis(self, z, t):
        lag = z * .016; x, y = S.path(t - lag); k = z / 90
        rp = float(nss(t, 15., 20.)); x = x + rp * 6.5 * np.sin(z * .085 - t * .5) * np.clip(z / 14, 0, 1)
        return x + 2.6 * np.sin(z * .055 - t * .9) * k ** .6 + 9 * k * k * math.sin(t * .22 + .5), y + 2. * np.cos(z * .05 - t * .8) * k ** .6
    def flow(self, t):
        k = self.k; V = float(S.vmax(t)) / 92; fade = float(nss(t, 27., 18.5)); rope = float(nss(t, 15., 20.5)); wd = (.24 + .98 * V) * (1 - .62 * rope); n = len(k); p, s, a, h, dd = np.zeros((n, 3)), np.ones(n), np.zeros(n), np.zeros(n), np.zeros(n)
        i = k == 0; z = ((self.u[i] + t * (.05 + .03 * self.w[i])) % 1) ** 1.25; Z = z * 96; Rz = (3.4 * (1 - .72 * rope) + .105 * Z + 30 * z ** 3.) * wd; cut = float(nss(t, 19.4, 21.4)); gv = self.w[i] < .36; arm = np.floor(self.q[i] / (2 * math.pi) * 4); fr_ = self.q[i] / (2 * math.pi) * 4 - arm - .5; th = (arm + fr_ * np.where(gv, .9, .42) + np.where(gv, .5, 0)) * 2 * math.pi / 4 + t * 3.6 - 6.5 * np.log1p(Z / 12); ax, ay = self.axis(Z, t); rr = Rz * np.where(gv, .90, 1.05) * (1 + .03 * self.e[i])
        p[i] = np.stack([ax + rr * np.cos(th), ay + rr * np.sin(th), Z - .5], 1); s[i] = self.s[i] ** .6 * (.20 * Rz + .8); dd[i] = np.where(gv, .55, 0); a[i] = .80 * nss(z, 0, .03) * nss(z, 1, .93) * (1 - .45 * rope * (1 - z)) * nss(Z, 26 * cut - 6, 26 * cut + .01); h[i] = .90 * np.exp(-Z / (6 + 9 * V)) + .06
        i = k == 1; f = (self.u[i] + t * (.28 + .2 * self.w[i])) % 1; Rs = (4.5 + 9 * f * (.4 + .8 * self.w[i])) * (.55 + .6 * V); th = self.q[i] + t * 3.6 - 1.2 * f; ax, ay = self.axis(0 * f, t)
        s[i] = self.s[i] * (1.3 + 3.0 * f) * (.6 + .5 * V); p[i] = np.stack([ax + Rs * np.cos(th), ay + Rs * np.sin(th), .3 + s[i] * .35 + f * 5.5 * np.abs(self.e[i]) * V], 1); a[i] = (.05 + .055 * V) * nss(f, 0, .12) * nss(f, 1, .45) * (1 - .9 * rope); h[i] = .95
        i = k == 2; R2 = 14 + 210 * self.u[i] ** .75; th = self.q[i] + t * .5 / (1 + R2 / 40); ax, ay = self.axis(0 * R2 + 90, t); s[i] = self.s[i] * (12 + .13 * R2); p[i] = np.stack([ax * .8 + R2 * np.cos(th), ay + R2 * np.sin(th), 92 + 5 * self.e[i] + .05 * R2 + s[i] * .3], 1); a[i] = .72; dd[i] = .58 + .30 * self.w[i]
        i = k == 3; f = (self.u[i] + t * .34) % 1; Rs = 9 + 24 * f; th = self.q[i] + t * 1.9 - f; ax, ay = self.axis(0 * f, t); s[i] = self.s[i] * (2. + 4. * f); p[i] = np.stack([ax + Rs * np.cos(th), ay + Rs * np.sin(th), 1 + 16 * f * self.w[i]], 1); a[i] = .008 * V * nss(f, 0, .2) * nss(f, 1, .5) * (1 - rope); h[i] = .7
        if 4.6 < t < 7.4:                   # 貨車周圍的塵片拿掉，車身輪廓才完整
            dvn = np.linalg.norm(p - pose(t)[0][IV], axis=1) - s * 1.35; a = np.where((k == 1) | (k == 3), a * np.clip((dvn - 1.5) / 4, 0, 1), a)
        a = a * np.where(k == 2, .35 + .65 * fade, fade); on = (a > .01) & (k != 2); sh = np.zeros(n)
        if on.sum() > 30: sh = self.b.shade(p, s, np.where(on, a, 0), cell=4.5, steps=7, dens=.75)
        d = np.where(k == 2, dd, np.clip(sh * np.where(k == 0, .8, .5) + dd, 0, 1))
        return dict(p=p, s=s * 1.35, a=a, h=np.clip(h, 0, 1), d=d)
    def update(self, t): self.b.update(t, self.flow(t), split=1e6 * -1)
FN = Funnel()
print("BUILD objects sec", round(time.time() - T00, 1))

# ============================================================ 時間表與鏡頭（影片秒 U → 模擬秒 t）
SEG = [(0., 2.7, 0., 2.7), (2.7, 5.2, 2.8, 4.35), (5.2, 7.8, 4.95, 6.85), (7.8, 10.1, 7.9, 9.75), (10.1, 12.7, 9.7, 11.7), (12.7, 14.7, 11.9, 13.9), (14.7, 17.3, 18.2, 20.8), (17.3, 18.5, 20.8, 12.2), (18.5, 19.5, 2.7, 0.)]
UEND = 19.5
def seg_of(U): return next((i for i, q in enumerate(SEG) if U < q[1] - 1e-6), len(SEG) - 1)
def tau(U):
    i = seg_of(U); a, b, t0, t1 = SEG[i]; u = (U - a) / (b - a)
    if i == 7: u = pchip([0, .25, 1], [[0], [.12], [1]], u)[0]
    if i == 8: u = pchip([0, .7, 1], [[0], [.82], [1]], min(u / .955, 1))[0]
    return t0 + (t1 - t0) * float(u)
W0 = (.8, 46, 2.2, -.5, 92, 18.5, 25)
CAM = {0: [(0, W0), (2.7, (1.2, 35, 2.4, -.6, 82, 17.5, 25))],
       1: [(0, (1.6, 38, 1.7, 8.0, 76, 8.6, 40)), (2.5, (1.4, 38.5, 1.9, 7.6, 76, 9.4, 40))],
       2: [(0, (1.2, 22, 1.6, -9.3, 53, 5.2, 62)), (2.6, (1.6, 20, 1.8, -9.3, 53, 5.6, 54))],
       3: [(0, (6.5, 4.2, .9, 9.6, 28, 6.8, 27)), (2.3, (6.3, 3.6, 1.0, 9.2, 28, 7.4, 26.5))],
       4: [(0, (.2, -42, 1.7, 2.0, 6, 14.2, 25.5)), (1.3, (.5, -41.5, 1.7, 2.4, 6, 14., 26)), (2.6, (1.2, -41, 1.8, 4.0, 6, 13.4, 27.5))],
       5: [(0, (21.5, -20, 1.5, 12.2, 3, 5.6, 36)), (2., (22.5, -18.5, 1.6, 12.6, 3, 5.4, 36))],
       6: [(0, (33.5, -12, 1.5, 12.0, 4.0, 7.2, 40)), (2.6, (36, -13.5, 4.6, 11.6, 4.4, 6.8, 40))],
       7: [(0, (36, -13.5, 4.6, 11.6, 4.4, 6.8, 40)), (1.2, (37, -14, 5.0, 11.6, 4.4, 7.2, 38))],
       8: [(0, (1.2, 35, 2.4, -.6, 82, 17.5, 25)), (.7, W0), (1.05, W0)]}
def view(U):
    i = seg_of(U); K_ = CAM[i]; v = np.array(pchip([a for a, _ in K_], [b for _, b in K_], U - SEG[i][0]), float)
    if i == 2:                              # 鏡頭跟著貨車搖（前後 .25 秒平均，不抖）
        m = np.mean([pose(tau(U) + d)[0][IV] for d in (-.25, -.12, 0, .12, .25)], 0); v[3] += .85 * (m[0] + 9.5); v[4] += .85 * (m[1] - 53); v[5] += .6 * (m[2] - 1.3)
    return v, i
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_start, cam.data.clip_end = .3, 4000
HALF = np.asarray(AR["half"])
NEAR = np.where(KIND == "leaf", 13., np.where(KIND == "scrap", 5., np.where(np.isin(KIND, ["plank", "tin", "roof"]), 11., 6.)))
DV = next(n for n in M_DOME.node_tree.nodes if n.name == "DIRT").outputs[0]
def dusty(m, src, amt):                 # 草葉、草地：掃過之後蒙一層塵土（顏色輸出改道，多接一個混色）
    nt = m.node_tree; o = src(nt); to = [l.to_socket for l in o.links]; mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; v = nt.nodes.new("ShaderNodeValue"); tc = nt.nodes.new("ShaderNodeNewGeometry"); nz_ = nt.nodes.new("ShaderNodeTexNoise"); nz_.inputs["Scale"].default_value = .55; nz_.inputs["Detail"].default_value = 6; nt.links.new(tc.outputs["Position"], nz_.inputs["Vector"])
    mr_ = nt.nodes.new("ShaderNodeMapRange"); nt.links.new(nz_.outputs["Fac"], mr_.inputs[0]); mr_.inputs[1].default_value, mr_.inputs[2].default_value, mr_.inputs[3].default_value, mr_.inputs[4].default_value = .38, .62, .25, 1.; mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; nt.links.new(mr_.outputs[0], mu.inputs[0]); nt.links.new(v.outputs[0], mu.inputs[1])
    A_, B_ = [i for i in mx.inputs if i.type == "RGBA"]; nt.links.new(mu.outputs[0], mx.inputs[0]); nt.links.new(o, A_); B_.default_value = (*hexc("#6f5b40"), 1); [nt.links.new(next(x for x in mx.outputs if x.type == "RGBA"), t_) for t_ in to]; return v.outputs[0], amt
_bl, _gr = bpy.data.objects["blades"], bpy.data.objects["ground"]; _bm = _bl.data.materials[0].copy(); _bl.data.materials[0] = _bm
DUST = [dusty(_bm, lambda nt: next(n for n in nt.nodes if n.type == "ATTRIBUTE" and n.attribute_name == "col").outputs["Color"], .80),
        dusty(_gr.data.materials[0], lambda nt: next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].links[0].from_socket, .75)]
def goto(fr):
    U = min((fr - 1) / FPS, UEND); t = tau(U); v, i = view(U); p, g = Vector(v[:3]), Vector(v[3:6]); cx, cy = S.path(t); D = math.hypot(cx - p.x, cy - p.y); k = float(S.vmax(t)) / 92 * math.exp(-D / 60) * (i < 6) * .035 * min(U / .6, 1)
    p += Vector((math.sin(U * 31) + .6 * math.sin(U * 47 + 1), 0, math.sin(U * 37 + 2) + .5 * math.sin(U * 53))) * k; g += Vector((math.sin(U * 29 + 3), 0, math.sin(U * 41))) * k * 2.2
    cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = float(v[6]); bpy.context.view_layer.update()
    pp, qq = pose(t)
    if t > 4.85:
        dv_ = pp - pp[IV]; Rv = S.rot(qq[IV:IV + 1])[0]; lo_ = dv_ @ Rv; hv = np.array((1.25, 3.0, 1.45)); hs_ = np.linalg.norm(HALF, axis=1); e_ = np.linalg.norm(lo_ / (hv[None] * 1.45 + hs_[:, None] * 1.1), axis=1); m_ = (e_ < 1) & (np.nan_to_num(TREL, nan=1e9) < t); m_[IV] = False
        lo_[m_] /= np.maximum(e_[m_], .05)[:, None]; pp = pp.copy(); z0 = pp[m_, 2].copy(); pp[m_] = pp[IV] + lo_[m_] @ Rv.T; pp[m_, 2] = np.maximum(pp[m_, 2], np.minimum(z0, hs_[m_]))
    R = S.rot(qq); hide = np.linalg.norm(pp - np.array(p), axis=1) < NEAR
    for o in PCS: o.put(pp, R, hide, t) if isinstance(o, Bits) else o.put(pp, R, hide)
    VROOT.location = pp[IV]; VROOT.rotation_mode = "QUATERNION"; VROOT.rotation_quaternion = qq[IV]; FN.update(t)
    st_ = float(nss(S.vmax(t), 32., 92.)); DV.default_value = float(nss(t, 11.4, 13.6)); [setattr(v_, "default_value", a_ * float(nss(t, 12.2, 15.))) for v_, a_ in DUST]      # 越強天越暗，走了就放晴
    cl = float(nss(t, 16., 19.5)); bg.inputs[1].default_value = P.get("sky", .85) * (1.05 - .52 * st_ + .20 * cl); sl.energy = P.get("sun", 4.2) * (1.05 - .55 * st_ + .55 * cl); FN.b.gain.default_value = 1.08 - .42 * st_
    if i == 7: bg.inputs[1].default_value *= 1.25; sl.energy *= 1.35
    return round(t, 2)
bpy.app.driver_namespace["goto"] = goto
# ---------- 渲染設定 ----------
r = sc.render; r.engine = "BLENDER_EEVEE"
for a_, v_ in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", 1), ("shadow_resolution_scale", P.get("shres", .6))):
    try: setattr(sc.eevee, a_, v_)
    except Exception as ex: print("eevee", a_, ex)
r.resolution_x, r.resolution_y, r.resolution_percentage = P.get("w", 720), P.get("h", 1280), P.get("pct", 100)
sc.view_settings.view_transform = "AgX"
try: sc.view_settings.look = P.get("look", "AgX - Medium High Contrast")
except TypeError: pass
sc.view_settings.exposure = P.get("exposure", .2); r.use_motion_blur = False
ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng; ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = ng.nodes.new("CompositorNodeRLayers"); hs = ng.nodes.new("CompositorNodeHueSat"); go_ = ng.nodes.new("NodeGroupOutput"); hs.inputs["Saturation"].default_value = P.get("sat", 1.08); ng.links.new(rl.outputs["Image"], hs.inputs["Image"]); ng.links.new(hs.outputs[0], go_.inputs[0]); r.use_compositing = True
sc.frame_start, sc.frame_end = 1, OUT_END; r.image_settings.file_format = "PNG"
print("BUILD sec", round(time.time() - T00, 1), flush=True)
if P.get("anim"):
    import _smooth
    F0, F1 = P.get("frames", [1, OUT_END])
    for i, t in _smooth.out_times(F0, F1, FPS, P.get("out_fps", FPS)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path): continue
        goto(t); r.filepath = path; bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [1]):
        sc.frame_set(int(fr)); t_ = time.time(); q = goto(fr); t2 = time.time(); r.filepath = os.path.join(OUT, f"prev_{int(fr):04d}.png"); bpy.ops.render.render(write_still=True)
        print("RENDER", fr, q, "state", round(t2 - t_, 2), "render", round(time.time() - t2, 2), flush=True)
if os.environ.get("FRAMING"):          # framing_check.py 用 frame_set 換格
    _busy = [False]
    def _on(scene, *a):
        if not _busy[0]: goto(scene.frame_current)
    bpy.app.handlers.frame_change_post.append(_on)
    bpy.app.handlers.render_init.append(lambda *a: _busy.__setitem__(0, True))
    for h_ in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel): h_.append(lambda *a: _busy.__setitem__(0, False))
print("DONE")
