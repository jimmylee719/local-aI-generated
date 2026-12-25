"""三根一樣重的鋼管（三角、方、圓）各被 1 公噸重錘砸一次，看誰先擋下來（Wrecktonic，2026-12-25）。
- **只差形狀**：周長 565 mm、壁厚 4.5 mm、高 0.9 m 都一樣，所以三根都是 18 公斤；重錘 1,000 kg 從 10 m 落下，撞擊速度 50 km/h。
- **力學**：平均壓潰力照 Abramowicz & Jones：方管 52.22·(C/t)^(1/3)·M0（四個角，每個角平均分攤）；圓管 (20.79·√(D/t)+11.90)/(0.86−0.568·√(t/D))·M0；
  三角管沒有現成公式，用同一個「每個角的力 × 三個角」推估。等減速到停，壓扁長度 = m·g·h ÷ (Pm − m·g)。沒算應變率變硬。
- **皺褶**：每一褶是一段彎來彎去的弧（切線角 = α·cos），總長不變；α 由壓扁長度反解，一褶壓滿才換下一褶。褶長用理論值。
  方管一層往外一層往內（剖面變長方形、周長不變）；圓管整圈往外撐；三角管三面同進同出。
- 發亮＝鋼板被拉長的地方：方管、三角管在角上，圓管是整圈（圓管才會比較能擋）。
- 468 格：落下（慢動作）→ 三個形狀近景（發亮）→ 切開看皺褶 → 誰先停 → 結果 → 倒帶接回第 1 格。
用法：Blender -b --factory-startup -noaudio -P world_phys_tube_drop.py -- params.json outdir
"""
import bpy, bmesh, math, random, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, noise as mnoise

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
FPS = 24; sc.render.fps = FPS
OUT_END = 468
STATS = {}
T00 = time.time()
def s01(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, t): return a + (b - a) * t

# ============================================================ 物理
G = 9.81; MASS = 1000.0; HD = 10.0; V0 = math.sqrt(2 * G * HD)
PER, TW, LT = .5655, .0045, .90; SY = 250e6; M0 = SY * TW ** 2 / 4
DIA = PER / math.pi; CSQ, CTR = PER / 4, PER / 3
PM = [.75 * 52.22 * (CTR / TW) ** (1 / 3) * M0, 52.22 * (CSQ / TW) ** (1 / 3) * M0,
      (20.79 * math.sqrt(DIA / TW) + 11.90) / (.86 - .568 * math.sqrt(TW / DIA)) * M0 * 2 / math.sqrt(3)]
EFF = [.73, .73, .86 - .568 * math.sqrt(TW / DIA)]
_h = .25
for _ in range(60): _h = math.sqrt(math.pi * (TW / (DIA / 2)) / math.sqrt(3) / (1 + 2 / 3 * _h))
HF = [.99 * CTR ** (2 / 3) * TW ** (1 / 3), .99 * CSQ ** (2 / 3) * TW ** (1 / 3), _h * DIA / 2]      # 半褶長
NFOLD = [max(4, round(LT / (2 * h))) for h in HF]; LF = [LT / n for n in NFOLD]                      # 每褶用掉的管長（湊整數褶）
DMAX = [MASS * G * HD / (p - MASS * G) for p in PM]; ACC = [p / MASS - G for p in PM]; TS = [V0 / a for a in ACC]
def drop(i, t):
    """重錘底面比管口原本高度低多少（m）；還沒碰到是負的。"""
    if t < 0: return V0 * t - G * t * t / 2 * -1 if False else V0 * t - .5 * G * t * t
    t = min(t, TS[i]); return V0 * t - ACC[i] * t * t / 2
NAMES = ["triangle", "square", "round"]
STATS.update(mass_kg=MASS, drop_m=HD, impact_kmh=round(V0 * 3.6, 1), tube_kg=round(PER * TW * LT * 7850, 1), names=NAMES, mean_load_kN=[round(p / 1e3) for p in PM],
             crushed_cm=[round(d * 100, 1) for d in DMAX], stop_ms=[round(t * 1e3, 1) for t in TS], folds=[round(d / (e * l), 1) for d, e, l in zip(DMAX, EFF, LF)], room_left=[round(d / (e * LT), 2) for d, e in zip(DMAX, EFF)])
# 影片秒 U → 物理秒
TK = [(0, -.085), (1.9, 0), (3.6, .0085), (5.4, .0178), (7.3, .0262), (9.2, .0340), (11.3, .0480), (12.2, .0640), (13.2, .0880), (17.1, .1010)]
UR, UEND = 17.1, (OUT_END - 1) / FPS
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
def pt_of(U):
    if U <= UR: return float(pchip([a for a, _ in TK], [[b] for _, b in TK], U)[0])
    k = (U - UR) / (UEND - UR); k = k * k * (3 - 2 * k) * .85 + k * .15; return lerp(.0900, -.085, k)
STATS["stop_U"] = [round(next(u for u in np.arange(0, UR, .01) if pt_of(u) >= t), 2) for t in TS]
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("sim_only"):
    print("DONE"); sys.exit(0)

# ============================================================ 小工具
def coll(n):
    c = bpy.data.collections.new(n); sc.collection.children.link(c); return c
C_W = coll("world")
def hexc(h):
    h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))
HAZE = hexc("#bcd3e6"); M = {}
def mat(name, col=(1, 1, 1), rough=0.5, metal=0.0, kind=None, coat=0.0, haze=0.0, emit=0.0):
    if name in M: return M[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N_, L = nt.nodes, nt.links
    b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); out = next(n for n in N_ if n.type == "OUTPUT_MATERIAL")
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = 0.08
    if emit: b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
    tc = N_.new("ShaderNodeTexCoord")
    def noise(scale, detail=5, stretch=None, vec=None):
        n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
        v = vec or tc.outputs["Object"]
        if stretch:
            mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch; L.new(v, mp.inputs["Vector"]); v = mp.outputs["Vector"]
        L.new(v, n.inputs["Vector"]); return n.outputs["Fac"]
    def rng_(fac, lo, hi, a=0.3, z=0.7):
        r_ = N_.new("ShaderNodeMapRange"); L.new(fac, r_.inputs["Value"])
        for k_, v_ in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi)): r_.inputs[k_].default_value = v_
        return r_.outputs["Result"]
    def mix(fac, A, B, mode="MIX"):
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode
        (L.new(fac, x.inputs["Factor"]) if hasattr(fac, "links") else setattr(x.inputs["Factor"], "default_value", fac))
        S = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S, (A, B)):
            (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    def bump(fac, k, dist):
        bp = N_.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = k; bp.inputs["Distance"].default_value = dist
        L.new(fac, bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
    bc = b.inputs["Base Color"]
    if kind == "wood":                 # 物件顏色 × 沿 X 的木紋
        oi = N_.new("ShaderNodeObjectInfo"); g_ = noise(2.2, 6, (0.8, 11, 11)); kn = noise(1.1, 3, (0.6, 3, 3))
        L.new(mix(1.0, mix(1.0, col, rng_(g_, 0.45, 1.2), "MULTIPLY"), rng_(kn, 0.72, 1.12), "MULTIPLY"), bc); bump(g_, 0.35, 0.01)
    elif kind == "vcol":               # 每片瓦不同深淺（頂點色）
        at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = "vc"; g_ = noise(9, 5, (6, 1, 1))
        L.new(mix(1.0, at_.outputs["Color"], rng_(g_, 0.65, 1.15), "MULTIPLY"), bc); bump(g_, 0.3, 0.006)
    elif kind == "paint":              # 工業烤漆：磨損
        g_ = noise(3.5, 8); L.new(mix(rng_(g_, 0, 0.55, 0.52, 0.72), col, tuple(x * 0.45 for x in col)), bc); L.new(rng_(noise(8), 0.28, 0.6), b.inputs["Roughness"])
    elif kind == "meadow":
        a_, c_, d_ = noise(0.05, 6), noise(0.55, 8), noise(9, 6)
        base = mix(rng_(a_, 0, 1, .4, .62), hexc("#3f6326"), hexc("#7d9440")); base = mix(rng_(c_, 0, .7, .45, .7), base, hexc("#55752c")); base = mix(rng_(noise(1.7, 7), 0, .55, .5, .66), base, hexc("#6b5a35"))
        path = N_.new("ShaderNodeAttribute"); path.attribute_name = "path"
        e_ = noise(38, 4); dirt = mix(rng_(d_, 0, 1), hexc("#7a5f43"), hexc("#a88b64")); dirt = mix(1.0, dirt, rng_(e_, .62, 1.2), "MULTIPLY")
        L.new(mix(path.outputs["Fac"], mix(1.0, base, rng_(d_, .6, 1.25), "MULTIPLY"), dirt), bc); bump(d_, 0.4, 0.04)
    elif kind == "leaf":
        oi = N_.new("ShaderNodeObjectInfo"); at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = "vc"
        c_ = mix(oi.outputs["Random"], col, tuple(x * y for x, y in zip(col, (1.7, 1.35, 1.1)))); L.new(mix(1.0, c_, at_.outputs["Color"], "MULTIPLY"), bc)
    elif kind == "grass":
        at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = "vc"; pr = N_.new("ShaderNodeAttribute"); pr.attribute_type = "INSTANCER"; pr.attribute_name = "rnd"
        c_ = mix(pr.outputs["Fac"], hexc("#4b7326"), hexc("#9fb24c")); L.new(mix(1.0, c_, at_.outputs["Color"], "MULTIPLY"), bc)
    elif kind == "hill":
        g_ = noise(0.03, 8); L.new(mix(rng_(g_, 0, 1), hexc("#38562c"), hexc("#6d8a48")), bc)
    elif kind == "icol":
        at_ = N_.new("ShaderNodeAttribute"); at_.attribute_type = "INSTANCER"; at_.attribute_name = "col"; L.new(at_.outputs["Color"], bc)
        tr = N_.new("ShaderNodeBsdfTranslucent"); L.new(at_.outputs["Color"], tr.inputs["Color"])      # 乳膠透光
        mx = N_.new("ShaderNodeMixShader"); mx.inputs[0].default_value = P.get("translu", 0.34); L.new(b.outputs[0], mx.inputs[1]); L.new(tr.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
    if haze:                           # 空氣透視：離鏡頭越遠越接近天色
        cd = N_.new("ShaderNodeCameraData"); em = N_.new("ShaderNodeEmission"); em.inputs[0].default_value = (*HAZE, 1); em.inputs[1].default_value = 0.8
        e1 = N_.new("ShaderNodeMath"); e1.operation = "DIVIDE"; L.new(cd.outputs["View Distance"], e1.inputs[0]); e1.inputs[1].default_value = -haze
        e2 = N_.new("ShaderNodeMath"); e2.operation = "EXPONENT"; L.new(e1.outputs[0], e2.inputs[0])
        mx = N_.new("ShaderNodeMixShader"); L.new(e2.outputs[0], mx.inputs[0]); L.new(em.outputs[0], mx.inputs[1]); L.new(b.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
    M[name] = m; return m
def ob_from(name, bm, mats, smooth_sh=False, c=C_W, data=False, parent=None):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for x in (mats if isinstance(mats, (list, tuple)) else [mats]): me.materials.append(x)
    if smooth_sh:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        try: me.set_sharp_from_angle(angle=math.radians(35))
        except Exception: pass
    if data: return me
    ob = bpy.data.objects.new(name, me); c.objects.link(ob)
    if parent: ob.parent = parent
    return ob
def box(bm, lo, hi, bevel=0.0, seg=2, mi=0, m=None):
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]; lo, hi = Vector(lo), Vector(hi)
    for v in vs: v.co = Vector((lerp(lo[i], hi[i], v.co[i] + 0.5) for i in range(3)))
    if bevel > 0:
        r_ = bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=bevel, segments=seg, affect="EDGES", profile=0.5); vs = list({v for f in r_["faces"] for v in f.verts} | {v for v in vs if v.is_valid})
    for f in {f for v in vs for f in v.link_faces}: f.material_index = mi
    if m is not None: bmesh.ops.transform(bm, matrix=m, verts=vs)
    return vs
def cyl(bm, a, b, r0, r1=None, seg=20, mi=0):
    a, b = Vector(a), Vector(b); d = b - a
    vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r0 if r1 is None else r1, depth=d.length, matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4())["verts"]
    for f in {f for v in vs for f in v.link_faces}: f.material_index = mi
    return vs
def ball(bm, c, r, mi=0, sx=(1, 1, 1), seg=20):
    vs = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r, matrix=Matrix.Translation(c) @ Matrix.Diagonal((*sx, 1)))["verts"]
    for f in {f for v in vs for f in v.link_faces}: f.material_index = mi
M = {}; HAZE = hexc("#d9d3c8")
# ============================================================ 鋼管：每格重算
ZB, ZT = .42, .42 + LT; TX = [-.58, 0.0, .58]; YAW = [math.radians(a) for a in P.get("yaw", [102, 28, 0])]
_al = np.linspace(0, 2.35, 600); _q = np.linspace(0, 2 * np.pi, 400, endpoint=False); _j0 = np.array([np.cos(a * np.cos(_q)).mean() for a in _al])
def inv_j0(r): return np.interp(-np.asarray(r), -_j0, _al)
def bs(u): u = np.clip(u, 0, 2); return np.where(u < 1, u * u / 2, 1 - (2 - u) ** 2 / 2)
CLIP, BTOP, CLN = [], [], []
def tube_mat():
    m = bpy.data.materials.new("tube"); m.use_nodes = True; N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); out = next(n for n in N_ if n.type == "OUTPUT_MATERIAL")
    def mt(op, a, b_=0.0, cl=False):
        x = N_.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
        for i, v in enumerate((a, b_)): (L.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
        return x.outputs[0]
    def mix(f, A, B, mode="MIX"):
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode; (L.new(f, x.inputs["Factor"]) if hasattr(f, "links") else setattr(x.inputs["Factor"], "default_value", f)); S_ = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S_, (A, B)): (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    uv = N_.new("ShaderNodeUVMap"); sp = N_.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs[0], sp.inputs[0]); U_, V_ = sp.outputs["X"], sp.outputs["Y"]
    def nz(s, st, d=5):
        mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = st; L.new(uv.outputs[0], mp.inputs[0]); n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = s; n.inputs["Detail"].default_value = d; L.new(mp.outputs[0], n.inputs["Vector"]); return n.outputs["Fac"]
    def mr(f, a, z, lo, hi): r_ = N_.new("ShaderNodeMapRange"); L.new(f, r_.inputs["Value"]); [setattr(r_.inputs[k_], "default_value", v_) for k_, v_ in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi))]; return r_.outputs[0]
    PU, PV = PER / 12, .05      # 量測格線
    gl = lambda c, p_, w_: mt("LESS_THAN", mt("ABSOLUTE", mt("SUBTRACT", mt("FRACT", mt("ADD", mt("DIVIDE", c, p_), .5)), .5)), w_ / p_)
    grid = mt("MAXIMUM", gl(U_, PU, .0011), gl(V_, PV, .0011)); inn = N_.new("ShaderNodeAttribute"); inn.attribute_name = "inside"; grid = mt("MULTIPLY", grid, mt("SUBTRACT", 1.0, inn.outputs["Fac"]))
    base = mix(mr(nz(6, (1, 1, 1)), .35, .65, 0, 1), hexc("#a9b0b7"), hexc("#ced3d8")); base = mix(mr(nz(30, (1, 14, 1), 3), .3, .7, 0, .35), base, hexc("#767d85")); base = mix(inn.outputs["Fac"], base, hexc("#b3b9bf"))
    oi = N_.new("ShaderNodeObjectInfo"); bt = N_.new("ShaderNodeValue"); BTOP.append(bt); band = mt("MAXIMUM", mt("MULTIPLY", mt("LESS_THAN", V_, .10), bt.outputs[0]), mt("GREATER_THAN", V_, LT - .05)); band = mt("MULTIPLY", band, mt("SUBTRACT", 1.0, inn.outputs["Fac"])); base = mix(band, base, oi.outputs["Color"]); base = mix(grid, base, hexc("#20242a")); g_ = N_.new("ShaderNodeAttribute"); g_.attribute_name = "heat"; hot = mt("MULTIPLY", g_.outputs["Fac"], 1.0, True)
    base = mix(hot, base, hexc("#b8420a")); L.new(base, b.inputs["Base Color"]); L.new(mt("SUBTRACT", P.get("tmetal", .85), mt("MULTIPLY", band, .75)), b.inputs["Metallic"]); L.new(mr(nz(30, (1, 14, 1), 3), .3, .7, .26, .42), b.inputs["Roughness"])
    cr = N_.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0, (1, .10, .0, 1); e[1].position, e[1].color = 1, (1, .33, .02, 1); L.new(hot, cr.inputs[0]); L.new(cr.outputs[0], b.inputs["Emission Color"]); L.new(mt("MULTIPLY", hot, P.get("heat", 1.15)), b.inputs["Emission Strength"])
    # 活切：y < vy 的部分透明，露出來的實心背面塗成切面橘
    g = N_.new("ShaderNodeNewGeometry"); ps = N_.new("ShaderNodeSeparateXYZ"); L.new(g.outputs["Position"], ps.inputs[0]); vy = N_.new("ShaderNodeValue"); vy.outputs[0].default_value = -9; CLIP.append(vy)
    k = N_.new("ShaderNodeEmission"); k.inputs[0].default_value = (1, .17, .004, 1); k.inputs[1].default_value = 1.35
    m1 = N_.new("ShaderNodeMixShader"); L.new(g.outputs["Backfacing"], m1.inputs[0]); L.new(b.outputs[0], m1.inputs[1]); L.new(k.outputs[0], m1.inputs[2])
    tr = N_.new("ShaderNodeBsdfTransparent"); m2 = N_.new("ShaderNodeMixShader"); dt = N_.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; L.new(g.outputs["Position"], dt.inputs[0]); dt.inputs[1].default_value = (0, 1, 0); CLN.append(dt); L.new(mt("LESS_THAN", dt.outputs["Value"], vy.outputs[0]), m2.inputs[0]); L.new(m1.outputs[0], m2.inputs[1]); L.new(tr.outputs[0], m2.inputs[2]); L.new(m2.outputs[0], out.inputs["Surface"])
    return m
TUBE_M = tube_mat()
def section(i):
    """中線一圈：座標、離最近的角多遠、面內位置（−1..1）、面法線、角方向。"""
    if i == 2:
        n = 120; a = np.arange(n) * 2 * np.pi / n; p = np.stack([np.cos(a), np.sin(a)], 1); return p * DIA / 2, np.zeros(n), np.arange(n + 1) / n * PER, p, None, a
    k = 3 if i == 0 else 4; rc = .010; side = PER / k; ap = side / 2 / math.tan(math.pi / k); half = side / 2 - rc * math.tan(math.pi / k); pts, dc, fr, nr = [], [], [], []
    for q in range(k):
        th = 2 * math.pi * q / k; n_ = np.array([math.cos(th), math.sin(th)]); t_ = np.array([-n_[1], n_[0]])
        for e in np.concatenate([np.linspace(-1, -.8, 6), np.linspace(-.8, .8, 21)[1:-1], np.linspace(.8, 1, 6)]): pts.append(n_ * ap + t_ * e * half); dc.append(side / 2 - abs(e) * half); fr.append(e * half / (side / 2)); nr.append(n_)
        c_ = n_ * ap + t_ * half - n_ * rc
        for j in range(1, 6): a = th + 2 * math.pi / k * j / 6; pts.append(c_ + rc * np.array([math.cos(a), math.sin(a)])); dc.append(0); fr.append(1.0); nr.append(np.array([math.cos(a), math.sin(a)]))
    p = np.array(pts); d = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1); u = np.concatenate([[0], np.cumsum(d)]); return p, np.array(dc), u * PER / u[-1], np.array(nr), np.array(fr), np.arctan2(p[:, 1], p[:, 0])
SEC = [section(i) for i in range(3)]; NS = [int(24 * n) + 1 for n in NFOLD]; SROW = [np.linspace(0, LT, n) for n in NS]
def profile(i, x):
    """x＝折到第幾褶（連續值）。回傳 每列的 z 縮短後位置（從上往下量）、側移、折疊量、褶幅包絡、正在折的程度。"""
    n, lf, s = NFOLD[i], LF[i], SROW[i]; k = np.arange(n); c = bs(x - k); al = inv_j0(1 - EFF[i] * c); mid = (k + .5) * lf; a = np.interp(s, mid, al); cs = np.interp(s, mid, c); act = np.interp(s, mid, 4 * c * (1 - c))
    ph = s / lf; th = a * (np.sin(2 * np.pi * ph) if i == 2 else np.cos(np.pi * ph)); ds = s[1] - s[0]
    z = np.concatenate([[0], np.cumsum((np.cos(th[1:]) + np.cos(th[:-1])) / 2) * ds]); w = np.concatenate([[0], np.cumsum((np.sin(th[1:]) + np.sin(th[:-1])) / 2) * ds]); nb = np.arange(n + 1) * 24; w = w - np.interp(s, s[nb], w[nb]); amp = np.interp(s, mid, np.abs(w[nb[:-1] + 12]))
    return z, w, cs, amp, act
XG = np.linspace(0, 14, 500); CR = [np.array([LT - profile(i, x)[0][-1] for x in XG]) for i in range(3)]
def shape(i, d):
    p, dc, u, nr, fr, a = SEC[i]; x = float(np.interp(max(d, 0), CR[i], XG)); z, w, cs, amp, act = profile(i, x); z = z * (LT - max(d, 0)) / z[-1]; R_ = len(z); lob = np.floor(SROW[i] / LF[i] - 1e-6)
    wob = 1 + .07 * np.sin(3 * a[None] + lob[:, None] * 2.1) + .05 * np.sin(5 * a[None] + lob[:, None] * 4.0)
    if i == 2: off = (w - .36 * amp)[:, None] * wob; xy = p[None] + nr[None] * off[..., None]; ht = cs[:, None] * (.16 + .84 * np.clip(w / (amp + 1e-6), 0, 1) ** 1.6)[:, None] * np.ones(len(p))
    elif i == 1:      # 相對兩面往外、另外兩面往內，下一層反過來：長方形，周長不變
        hb = CSQ / 2; xy = np.stack([p[None, :, 0] * (1 + w[:, None] * wob / hb), p[None, :, 1] * (1 - w[:, None] * wob / hb)], -1)
    else:             # 三面一起往外鼓、往內凹，角反向走一點
        r_ = np.linalg.norm(p, axis=1); rad = p / r_[:, None]; b_ = np.cos(np.pi / 2 * np.clip(np.abs(fr), 0, 1)) ** 1.3; xy = p[None] + nr[None] * (w[:, None] * b_ * wob * .92)[..., None] - rad[None] * (w[:, None] * (1 - b_) * .38)[..., None]
    if i < 2: ht = cs[:, None] * np.exp(-(dc / .0135) ** 2)[None] * (.75 + .25 * np.abs(w / (amp + 1e-6)))[:, None]
    ht = ht * (.62 + .55 * act[:, None]); X = np.concatenate([xy, np.broadcast_to((-z)[:, None, None], (R_, len(p), 1))], -1)
    ds = np.gradient(X, axis=0); dp = (np.roll(X, -1, 1) - np.roll(X, 1, 1)); n_ = np.cross(ds, dp); n_ /= np.linalg.norm(n_, axis=-1, keepdims=True) + 1e-12
    if (n_[-1] * np.concatenate([p, 0 * p[:, :1]], 1)).sum() < 0: n_ = -n_
    return X, n_, ht
TUBES = []
for i in range(3):
    n, r_ = len(SEC[i][0]), NS[i]; N = n * r_; ii = (np.arange(r_ - 1)[:, None] * n + np.arange(n)[None]).ravel(); jj = (np.arange(r_ - 1)[:, None] * n + (np.arange(n) + 1)[None] % n).ravel()
    outer = np.stack([ii, ii + n, jj + n, jj], 1); inner = outer[:, ::-1] + N; a_, b_ = np.arange(n), (np.arange(n) + 1) % n; top = np.stack([a_, b_, b_ + N, a_ + N], 1); q = (r_ - 1) * n; bot = np.stack([a_ + q, a_ + q + N, b_ + q + N, b_ + q], 1)
    F = np.concatenate([outer, inner, top, bot]); me = bpy.data.meshes.new(f"tube{i + 1}"); me.vertices.add(2 * N); me.loops.add(F.size); me.polygons.add(len(F)); me.loops.foreach_set("vertex_index", F.ravel()); me.polygons.foreach_set("loop_start", np.arange(len(F)) * 4)
    try: me.polygons.foreach_set("loop_total", np.full(len(F), 4))
    except Exception: pass
    me.polygons.foreach_set("use_smooth", np.ones(len(F), bool)); u = SEC[i][2]; pc, rw = np.tile(np.arange(n), r_ - 1), np.repeat(np.arange(r_ - 1), n); s = SROW[i]
    uo = np.stack([np.stack([u[pc], s[rw]], 1), np.stack([u[pc], s[rw + 1]], 1), np.stack([u[pc + 1], s[rw + 1]], 1), np.stack([u[pc + 1], s[rw]], 1)], 1); uvs = np.concatenate([uo, uo[:, ::-1], np.full((2 * n, 4, 2), .013)])
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", uvs.astype(np.float32).ravel()); me.attributes.new("heat", "FLOAT", "POINT"); at = me.attributes.new("inside", "FLOAT", "POINT"); at.data.foreach_set("value", np.concatenate([np.zeros(N), np.ones(N)]).astype(np.float32))
    me.materials.append(TUBE_M); o = bpy.data.objects.new(f"tube{i + 1}", me); C_W.objects.link(o); o.location = (TX[i], 0, 0); o.rotation_euler = (0, 0, YAW[i]); o.color = (*hexc(["#d5281c", "#1767c9", "#1f9a3c"][i]), 1); TUBES.append(o)
def set_tube(i, d, gain):
    X, n_, ht = shape(i, d); V = np.concatenate([(X + n_ * TW / 2).reshape(-1, 3), (X - n_ * TW / 2).reshape(-1, 3)]); top = ZT - max(d, 0); V[:, 2] += top; V[:, 2] = np.clip(V[:, 2], ZB + .0005, top - .0005); me = TUBES[i].data
    me.vertices.foreach_set("co", V.astype(np.float32).ravel()); h = ht.ravel() * gain; me.attributes["heat"].data.foreach_set("value", np.concatenate([h, h]).astype(np.float32)); me.update(); TUBES[i].update_tag(); return top
for i in range(3): set_tube(i, 0, 0)
if TUBES[0].data.validate(): print("MESH 有壞面")
# ============================================================ 重錘、導軌塔、底座
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import _craft
WCOL = ["#d5281c", "#1767c9", "#1f9a3c"]; steel = mat("steel", hexc("#8f959c"), .34, .9); dark = mat("dark", hexc("#1b1d20"), .5, .3); WHITE = mat("wpaint", (.86, .86, .83), .5); worn = _craft.paint("worn", hexc("#9a9c9f"), .38, 1.0, micro=.05)
def text(s, size, loc, rot, m, off=.0, ext=.002, nm=None):
    cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.size = size; cu.extrude = ext; cu.offset = off; cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.materials.append(m); o = bpy.data.objects.new(nm or "t_" + s, cu); C_W.objects.link(o); o.location = loc; o.rotation_euler = rot; return o
def icon(i, r, m, nm, z=.004):
    """形狀記號：粗框的三角、方、圓。"""
    bm = bmesh.new(); k = (3, 4, 48)[i]; a0 = (math.pi / 2, math.pi / 4, 0)[i]; r = r * (1.18, 1.16, 1.0)[i]; rr = [r, r - .20 * r / math.cos(math.pi / k)]
    v = [[[bm.verts.new((q * math.cos(a0 + 2 * math.pi * j / k), q * math.sin(a0 + 2 * math.pi * j / k) - (.18 * r if i == 0 else 0), h)) for j in range(k)] for q in rr] for h in (0, z)]
    for j in range(k):
        n = (j + 1) % k; bm.faces.new((v[1][0][j], v[1][0][n], v[1][1][n], v[1][1][j])); bm.faces.new((v[0][0][n], v[0][0][j], v[1][0][j], v[1][0][n])); bm.faces.new((v[0][1][j], v[0][1][n], v[1][1][n], v[1][1][j]))
    return ob_from(nm, bm, m)
WT = []
for i in range(3):
    e = bpy.data.objects.new(f"wt{i + 1}", None); C_W.objects.link(e); e.location = (TX[i], 0, ZT); WT.append(e); pm = _craft.paint(f"wp{i}", hexc(WCOL[i]), .42, 0, .15, worn=(hexc("#8d8f92"), .10), grime=.28, scale=5, micro=.08)
    bm = bmesh.new(); box(bm, (-.18, -.18, .045), (.18, .18, .98)); o = ob_from(f"wbody{i + 1}", bm, pm, parent=e); _craft.finish(o, .014, worn, 3)
    bm = bmesh.new(); box(bm, (-.168, -.168, .012), (.168, .168, .043), .005, 2, 1); box(bm, (-.150, -.150, 0), (.150, .150, .0118), .003, 1, 1)                     # 硬鋼打擊面
    for sx in (-1, 1):
        for z in (.13, .86): box(bm, (sx * .18 - (.0 if sx > 0 else .080), -.075, z - .04), (sx * .18 + (.080 if sx > 0 else 0), .038, z + .04), .006, 2)                   # 導靴
        cyl(bm, (sx * .11, 0, .98), (sx * .11, 0, 1.025), .03, seg=24)
    box(bm, (-.15, -.05, 1.025), (.15, .05, 1.055), .006, 2); o = ob_from(f"wfoot{i + 1}", bm, [steel, mat("footd", hexc("#565c63"), .42, .85)], True, parent=e)
    bm = bmesh.new(); n = 28; tor = [[bm.verts.new((.055 * math.cos(6.2832 * a / n) * 1 + .013 * math.cos(6.2832 * b / 10) * math.cos(6.2832 * a / n), .013 * math.sin(6.2832 * b / 10), 1.105 + (.055 + .013 * math.cos(6.2832 * b / 10)) * math.sin(6.2832 * a / n))) for b in range(10)] for a in range(n)]
    for a in range(n):
        for b in range(10): bm.faces.new((tor[a][b], tor[(a + 1) % n][b], tor[(a + 1) % n][(b + 1) % 10], tor[a][(b + 1) % 10]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from(f"weye{i + 1}", bm, steel, True, parent=e)
    _craft.rivets(f"wbolt{i + 1}", [((sx * .150, -.18, z), (0, -1, 0)) for sx in (-1, 1) for z in (.085, .365, .655, .94)], .012, steel, e, 6)
    q = icon(i, .100, WHITE, f"wicon{i + 1}"); q.parent = e; q.location = (0, -.1805, .66); q.rotation_euler = (math.pi / 2, 0, 0); q = text("1,000 kg", .073, (0, -.1805, .25), (math.pi / 2, 0, 0), WHITE, .0022, .002, f"wkg{i + 1}"); q.parent = e
RX = [-.87, -.29, .29, .87]; ytower = mat("towery", hexc(P.get("tower", "#3b4a55")), .5, kind="paint"); HT = 11.6
bm = bmesh.new(); bs_ = bmesh.new()
for x in RX:
    box(bm, (x - .036, .040, ZB), (x + .036, .052, HT)); box(bm, (x - .006, .052, ZB), (x + .006, .13, HT)); box(bm, (x - .036, .13, ZB), (x + .036, .142, HT)); box(bs_, (x - .022, -.045, ZB), (x + .022, .039, HT), .003, 1)
    box(bm, (x - .045, .72, -.0), (x + .045, .81, HT), .008, 1); box(bm, (x - .06, -.07, ZB), (x + .06, .16, ZB + .018), .003, 1)
    for q in range(12):
        z = ZB + .55 + q * .92; box(bm, (x - .02, .142, z), (x + .02, .72, z + .04)); cyl(bm, (x, .145, z + .04), (x, .72, z + .90), .013, seg=8)
        for h in (.12, .34, .56, .78): cyl(bs_, (x, -.050, z + h), (x, -.045, z + h), .008, seg=6)
for q in range(12):
    z = ZB + .55 + q * .92; box(bm, (-.91, .765, z - .045), (.91, .80, z + .045), .004, 1)
    for a, b in zip(RX, RX[1:]): cyl(bm, (a + .04, .782, z + .05), (b - .04, .782, z + .87), .012, seg=8)
box(bm, (-.99, -.10, HT), (.99, .85, HT + .22), .02, 2); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from("tower", bm, ytower); ob_from("rails", bs_, steel)
bm = bmesh.new(); box(bm, (-1.02, -.36, 0), (1.02, .90, .345)); o = ob_from("plinth", bm, mat("plc", hexc("#8d8a84"), .85, kind="paint")); _craft.finish(o, .015, None, 2)
bm = bmesh.new()
for x in TX: box(bm, (x - .215, -.25, .347), (x + .215, .25, ZB), .008, 2)
ob_from("anvil", bm, steel, True); _craft.rivets("anvilb", [((x + a * .185, b * .215, ZB), (0, 0, 1)) for x in TX for a in (-1, 1) for b in (-1, 1)], .018, dark, None, 6)
def hazard():
    m = mat("hazard", hexc("#f2b705"), .5); N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); tc = N_.new("ShaderNodeTexCoord"); sp = N_.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0]); a = N_.new("ShaderNodeMath"); L.new(sp.outputs["X"], a.inputs[0]); L.new(sp.outputs["Z"], a.inputs[1]); d = N_.new("ShaderNodeMath"); d.operation = "MULTIPLY"; L.new(a.outputs[0], d.inputs[0]); d.inputs[1].default_value = 7; f = N_.new("ShaderNodeMath"); f.operation = "FRACT"; L.new(d.outputs[0], f.inputs[0]); g = N_.new("ShaderNodeMath"); g.operation = "GREATER_THAN"; L.new(f.outputs[0], g.inputs[0]); g.inputs[1].default_value = .5
    x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; L.new(g.outputs[0], x.inputs["Factor"]); q = [s for s in x.inputs if s.type == "RGBA"]; q[0].default_value = (*hexc("#f2b705"), 1); q[1].default_value = (*hexc("#17181a"), 1); L.new(next(s for s in x.outputs if s.type == "RGBA"), b.inputs["Base Color"]); return m
bm = bmesh.new(); box(bm, (-1.00, -.368, .285), (1.00, -.361, .335)); ob_from("stripe", bm, hazard())
# 底座上的計數牌：壓扁幾公分
def flat(name, col):
    if name not in M: m = mat(name, col, 1.0, emit=1.0); b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0
    return M[name]
CNT = []; lit = mat("cnt", (1, .97, .90), .5, emit=1.15)
for i in range(3):
    bm = bmesh.new(); box(bm, (TX[i] - .272, -.392, .012), (TX[i] + .272, -.362, .272), .008, 2); ob_from(f"plate{i + 1}", bm, flat("platec", (.014, .015, .019))); bm = bmesh.new(); box(bm, (TX[i] - .272, -.396, .012), (TX[i] + .272, -.3925, .030)); ob_from(f"platel{i + 1}", bm, mat(f"pl{i}", hexc(WCOL[i]), .5, emit=.8))
    q = icon(i, .050, lit, f"pic{i + 1}", .002); q.location = (TX[i] - .195, -.3935, .150); q.rotation_euler = (math.pi / 2, 0, 0); CNT.append(text("0", .195, (TX[i] +   .060, -.3935, .165), (math.pi / 2, 0, 0), lit, .004, .001, f"cnt{i + 1}")); text("cm crushed", .062, (TX[i] +   .060, -.3935, .058), (math.pi / 2, 0, 0), lit, .001, .001, f"cntu{i + 1}")
# 原本高度的白線
bm = bmesh.new(); box(bm, (-.86, -.212, ZT - .006), (.86, -.204, ZT + .006)); HLINE = ob_from("startline", bm, mat("hl", (1, .97, .9), .5, emit=1.3)); HLINE.visible_shadow = False
DIM = []
for i in range(3):
    bm = bmesh.new(); box(bm, (-.009, -.004, -1), (.009, .004, 0)); o = ob_from(f"dim{i + 1}", bm, M["hl"]); bm = bmesh.new(); box(bm, (-.055, -.004, -.009), (.055, .004, .009)); t_ = ob_from(f"dimt{i + 1}", bm, M["hl"]); t0_ = bpy.data.objects.new(f"dimz{i + 1}", t_.data); C_W.objects.link(t0_); t0_.location = (TX[i] + .225, -.208, ZT); t0_.visible_shadow = False; DIM.append((o, t_, t0_))
    for q in (o, t_): q.visible_shadow = False
# 掉漆碎片：每一褶成形時往外噴
rng = np.random.default_rng(3); FL_ = []
for i in range(3):
    n = P.get("flakes", 110); t0 = TS[i] * rng.random(n) ** 1.0 * .92; a = rng.uniform(0, 2 * np.pi, n); r0 = .10 if i == 2 else .085; sp_ = rng.uniform(1.2, 6.0, n); FL_.append(np.column_stack([t0, np.full(n, i), TX[i] + r0 * np.cos(a), r0 * np.sin(a), ZT - np.array([drop(i, q) for q in t0]) - rng.uniform(.01, .05, n), sp_ * np.cos(a), sp_ * np.sin(a), rng.uniform(-1.0, 2.2, n), rng.uniform(.0025, .0085, n), rng.uniform(-90, 90, n), rng.uniform(0, 6.28, n)]))
FK = np.concatenate(FL_); nf = len(FK); fme = bpy.data.meshes.new("flakes"); fme.from_pydata([(0, 0, -5)] * (nf * 4), [], [(4 * q, 4 * q + 1, 4 * q + 2, 4 * q + 3) for q in range(nf)]); [fme.materials.append(mat(f"flake{q}", hexc(c_), .5)) for q, c_ in enumerate(WCOL)]; fme.polygons.foreach_set("material_index", FK[:, 1].astype(np.int32)); KJ = rng.uniform(.25, 1.25, (nf, 4, 1)); fob = bpy.data.objects.new("flakes", fme); C_W.objects.link(fob)
def flakes(t):
    dt = t - FK[:, 0]; ok = dt > 0; c = FK[:, 2:5] + FK[:, 5:8] * dt[:, None]; c[:, 2] -= G / 2 * dt * dt; c[~ok] = (0, 0, -5); a = FK[:, 10] + FK[:, 9] * dt; b = FK[:, 10] * 2 + FK[:, 9] * .7 * dt; s = FK[:, 8][:, None] * (1 - s01((t - .045) / .03))
    u = np.stack([np.cos(a) * np.cos(b), np.sin(a) * np.cos(b), np.sin(b)], 1) * s; v = np.stack([-np.sin(a), np.cos(a), 0 * a], 1) * s * .6; V = c[:, None] + np.stack([-u - v, u - v, u + v, v - u], 1) * KJ; fme.vertices.foreach_set("co", V.astype(np.float32).ravel()); fme.update()
# ============================================================ 場地：水泥板、木邊框和公尺刻度、乾湖床、貨櫃、方山
bm = bmesh.new()
for q in range(-3, 3):
    for w_ in (-2, -1, 0, 1): box(bm, (q * 3.6 + .008, w_ * 3.4 + .008, -.12), ((q + 1) * 3.6 - .008, (w_ + 1) * 3.4 - .008, 0), .012, 1)
def concrete():
    m = mat("concrete", hexc("#a39d93"), .88); N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); tc = N_.new("ShaderNodeTexCoord"); cs = []
    for s, d in ((.45, 6), (7, 8), (60, 3)): n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = s; n.inputs["Detail"].default_value = d; L.new(tc.outputs["Object"], n.inputs["Vector"]); cs.append(n.outputs["Fac"])
    c = hexc("#b0a898")
    for f, lo, hi in zip(cs, (.72, .78, .88), (1.18, 1.12, 1.08)):
        r_ = N_.new("ShaderNodeMapRange"); L.new(f, r_.inputs["Value"]); [setattr(r_.inputs[k_], "default_value", v_) for k_, v_ in (("From Min", .3), ("From Max", .7), ("To Min", lo), ("To Max", hi))]
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs["Factor"].default_value = 1; S = [s for s in x.inputs if s.type == "RGBA"]; (L.new(c, S[0]) if hasattr(c, "links") else setattr(S[0], "default_value", (*c, 1))); L.new(r_.outputs[0], S[1]); c = next(s for s in x.outputs if s.type == "RGBA")
    L.new(c, b.inputs["Base Color"]); return m
ob_from("slab", bm, concrete())
def playa():
    m = mat("playa", rough=.95, haze=900); N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); tc = N_.new("ShaderNodeTexCoord")
    def nz(s, d): n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = s; n.inputs["Detail"].default_value = d; L.new(tc.outputs["Object"], n.inputs["Vector"]); return n.outputs["Fac"]
    vo = N_.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"; vo.inputs["Scale"].default_value = 1.5; ad = N_.new("ShaderNodeMix"); ad.data_type = "VECTOR"; ad.inputs["Factor"].default_value = .12
    vn = N_.new("ShaderNodeTexNoise"); vn.inputs["Scale"].default_value = 2.5; vn.inputs["Detail"].default_value = 5; L.new(tc.outputs["Object"], vn.inputs["Vector"]); S = [s for s in ad.inputs if s.type == "VECTOR" and s.name in "AB"]; L.new(tc.outputs["Object"], S[0]); L.new(vn.outputs["Color"], S[1]); L.new(next(s for s in ad.outputs if s.type == "VECTOR"), vo.inputs["Vector"])
    def mr(f, a, z, lo, hi): r_ = N_.new("ShaderNodeMapRange"); L.new(f, r_.inputs["Value"]); [setattr(r_.inputs[k_], "default_value", v_) for k_, v_ in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi))]; return r_.outputs[0]
    def mix(f, A, B, mode="MIX"):
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode; (L.new(f, x.inputs["Factor"]) if hasattr(f, "links") else setattr(x.inputs["Factor"], "default_value", f)); S = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S, (A, B)): (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    ck = mr(vo.outputs["Distance"], .004, .035, 0, 1); c = mix(mr(nz(.06, 7), .35, .65, 0, 1), hexc("#c8a67c"), hexc("#dcc3a0")); c = mix(1.0, c, mr(nz(5, 7), .3, .7, .82, 1.1), "MULTIPLY"); c = mix(ck, hexc("#8f7050"), c); L.new(c, b.inputs["Base Color"])
    bp = N_.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .5; bp.inputs["Distance"].default_value = .03; L.new(ck, bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"]); return m
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=8, y_segments=8, size=900); bmesh.ops.translate(bm, vec=(0, 0, -.05), verts=bm.verts[:]); ob_from("ground", bm, playa())
bm = bmesh.new()
rs = random.Random(9)
for q in range(700):
    a = rs.uniform(0, 6.28); d = 7 + 40 * rs.random() ** 1.6; x, y = 3 + d * math.cos(a) * 1.3, d * math.sin(a); r_ = .03 + .14 * rs.random() ** 4
    if abs(y) < 7.5 and -11.5 < x < 11.5: continue
    vs = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r_, matrix=Matrix.Translation((x, y, -.05 + r_ * .3)) @ Matrix.Rotation(rs.uniform(0, 3), 4, "Z") @ Matrix.Diagonal((1.3, .9, .65, 1)))["verts"]
    for v in vs: v.co += Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1))) * r_ * .16
ob_from("stones", bm, mat("stone", hexc("#a98a66"), .9, kind="paint"))
def mesa(cx, cy, rx, ry, h, sd):
    bm = bmesh.new(); prof = [(1.55, 0), (1.28, .18), (1.12, .42), (1.05, .5), (1.02, .78), (.98, .80), (.96, .97), (.90, 1.0)]; n = 90; pr = None
    for rr, hh in prof:
        ring = []
        for q in range(n):
            a = 6.283 * q / n; w_ = 1 + .16 * mnoise.fractal(Vector((math.cos(a) * 2 + sd, math.sin(a) * 2, 0)), 1, 2, 4) + .05 * mnoise.noise(Vector((math.cos(a) * 14 + sd, math.sin(a) * 14, hh * 2))); ring.append(bm.verts.new((cx + rx * rr * w_ * math.cos(a), cy + ry * rr * w_ * math.sin(a), h * hh - 1)))
        if pr:
            for q in range(n): bm.faces.new((pr[q], pr[(q + 1) % n], ring[(q + 1) % n], ring[q]))
        pr = ring
    bm.faces.new(pr); return ob_from("mesa", bm, MESA)
def mesamat():
    m = mat("mesa", rough=.95, haze=P.get("haze", 620)); N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); tc = N_.new("ShaderNodeTexCoord"); sp = N_.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0]); n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = .05; n.inputs["Detail"].default_value = 6; L.new(tc.outputs["Object"], n.inputs["Vector"])
    a_ = N_.new("ShaderNodeMath"); a_.operation = "MULTIPLY_ADD"; L.new(n.outputs["Fac"], a_.inputs[0]); a_.inputs[1].default_value = 14; L.new(sp.outputs["Z"], a_.inputs[2]); f = N_.new("ShaderNodeMath"); f.operation = "MULTIPLY"; L.new(a_.outputs[0], f.inputs[0]); f.inputs[1].default_value = .022; fr = N_.new("ShaderNodeMath"); fr.operation = "FRACT"; L.new(f.outputs[0], fr.inputs[0])
    c = N_.new("ShaderNodeValToRGB"); e = c.color_ramp.elements; e[0].position, e[0].color = 0, (*hexc("#a85a36"), 1); e[1].position, e[1].color = 1, (*hexc("#a85a36"), 1)
    for p_, h_ in ((.2, "#c67a4c"), (.38, "#8f4a2e"), (.55, "#d39263"), (.75, "#b0653f")): c.color_ramp.elements.new(p_).color = (*hexc(h_), 1)
    L.new(fr.outputs[0], c.inputs[0]); mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, 1, .22); L.new(tc.outputs["Object"], mp.inputs[0]); n3 = N_.new("ShaderNodeTexNoise"); n3.inputs["Scale"].default_value = .16; n3.inputs["Detail"].default_value = 10; n3.inputs["Roughness"].default_value = .66; L.new(mp.outputs[0], n3.inputs["Vector"])
    r3 = N_.new("ShaderNodeMapRange"); L.new(n3.outputs["Fac"], r3.inputs[0]); [setattr(r3.inputs[k_], "default_value", v_) for k_, v_ in (("From Min", .32), ("From Max", .68), ("To Min", .50), ("To Max", 1.3))]; x3 = N_.new("ShaderNodeMix"); x3.data_type = "RGBA"; x3.blend_type = "MULTIPLY"; x3.inputs["Factor"].default_value = 1; S3 = [q for q in x3.inputs if q.type == "RGBA"]; L.new(c.outputs[0], S3[0]); L.new(r3.outputs[0], S3[1])
    L.new(next(q for q in x3.outputs if q.type == "RGBA"), b.inputs["Base Color"]); bp = N_.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .8; bp.inputs["Distance"].default_value = 3.0; L.new(n3.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"]); return m
MESA = mesamat()
for a_ in ((-330, -60, 70, 50, 74, 1), (-420, 90, 95, 60, 92, 4), (-300, 210, 60, 48, 58, 7), (-260, -250, 80, 55, 66, 11), (60, -420, 110, 60, 80, 15), (-90, -330, 46, 40, 60, 19), (240, -360, 80, 60, 62, 23), (-120, 360, 90, 60, 70, 31), (300, 300, 120, 70, 80, 37), (420, -60, 100, 80, 76, 41)): mesa(*a_)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); CT = {}
def container(x, y, z, yaw, col):
    bm = bmesh.new(); Lc, Wc, Hc = 6.06, 2.44, 2.59; prof = []; q = -Lc / 2 + .15
    while q < Lc / 2 - .2: prof += [(q, 0), (q + .06, .05), (q + .15, .05), (q + .21, 0)]; q += .278
    for sy in (-1, 1):
        pr = None
        for (x_, d_) in prof:
            c = [bm.verts.new((x_, sy * (Wc / 2 - .06 + d_), z_)) for z_ in (.16, Hc - .10)]
            if pr: bm.faces.new((pr[0], c[0], c[1], pr[1]))
            pr = c
    for sx in (-1, 1):
        for sy in (-1, 1): box(bm, (sx * (Lc / 2 - .08) - .08, sy * (Wc / 2 - .08) - .08, 0), (sx * (Lc / 2 - .08) + .08, sy * (Wc / 2 - .08) + .08, Hc), .012, 1)
        box(bm, (sx * (Lc / 2 - .06) - .03, -Wc / 2 + .1, .1), (sx * (Lc / 2 - .06) + .03, Wc / 2 - .1, Hc - .08), .008, 1)
        for y_ in (-.8, -.35, .35, .8): cyl(bm, (sx * (Lc / 2 + .0), y_, .2), (sx * (Lc / 2 + .0), y_, Hc - .2), .022, seg=8)
    for sy in (-1, 1): box(bm, (-Lc / 2, sy * Wc / 2 - .06 * (sy > 0) - .0, 0), (Lc / 2, sy * Wc / 2 + .06 * (sy < 0), .16)); box(bm, (-Lc / 2, sy * Wc / 2 - .06 * (sy > 0), Hc - .10), (Lc / 2, sy * Wc / 2 + .06 * (sy < 0), Hc))
    box(bm, (-Lc / 2 + .05, -Wc / 2 + .05, Hc - .07), (Lc / 2 - .05, Wc / 2 - .05, Hc - .03)); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = ob_from("container", bm, CT.setdefault(col, _craft.paint("ct" + col, hexc(col), .5, grime=.18, scale=1.6, micro=.05))); o.location = (x, y, z); o.rotation_euler = (0, 0, yaw)
hp = math.pi / 2

for a_ in ((-4.6, 9.6, 0, .05, "#2c5f7c"), (2.9, 9.9, 0, -.04, "#b5432c"), (-4.3, 9.7, 2.6, .03, "#d8a02c"), (9.6, 8.6, 0, .5, "#3c7a5a"), (-11.4, 6.6, 0, -.7, "#d9d5cb")): container(*a_)
bm = bmesh.new()
for (x, y) in ((-1.55, -.55), (1.6, -.45), (-2.3, 1.2), (2.4, 1.3), (-.35, 3.6), (.5, 3.7)):
    box(bm, (x - .19, y - .19, .001), (x + .19, y + .19, .035), .01, 1, 1); cyl(bm, (x, y, .03), (x, y, .70), .135, .028, 24, 0); cyl(bm, (x, y, .30), (x, y, .47), .0935, .067, 24, 2)
ob_from("cones", bm, [mat("cone", hexc("#ff5a14"), .45), dark, mat("conew", (.86, .86, .84), .4)], True)
# ============================================================ 假人（抬頭、一手指天）
def dummy(loc, yaw, col, point=True):
    bm = bmesh.new()
    def cap(a, b_, r0, r1, mi=0): cyl(bm, a, b_, r0, r1, 20, mi); ball(bm, a, r0, mi); ball(bm, b_, r1, mi)
    for s in (-1, 1):
        cap((0, s * .10, .88), (0, s * .115, .49), .085, .062); cap((0, s * .115, .47), (-.01, s * .12, .10), .062, .045); box(bm, (-.07, s * .12 - .05, 0), (.19, s * .12 + .05, .09), .03, 3, 1)
        if s > 0 and point: cap((0, .22, 1.40), (.12, .40, 1.58), .055, .046); cap((.12, .41, 1.60), (.20, .52, 1.86), .045, .036); ball(bm, (.205, .53, 1.90), .048)
        else: cap((0, s * .22, 1.40), (-.01, s * .27, 1.12), .055, .046); cap((-.01, s * .27, 1.10), (.05, s * .28, .86), .045, .036); ball(bm, (.06, s * .28, .81), .048)
    box(bm, (-.10, -.17, .86), (.10, .17, 1.02), .05, 3, 1); box(bm, (-.115, -.19, 1.03), (.115, .19, 1.47), .07, 4, 2); cap((0, 0, 1.45), (-.02, 0, 1.55), .05, .05, 1)
    ball(bm, (-.03, 0, 1.64), .108, 0, (1.05, .92, 1.12), 28)
    for s in (-1, 1): ball(bm, (.068, s * .042, 1.672), .024, 1, (.6, 1, 1.25), 12)
    def target(c, n, r_):          # 黑白四分校準標
        q_ = Vector(n).to_track_quat("Z", "Y").to_matrix().to_4x4(); m_ = Matrix.Translation(c) @ q_
        for i in range(24):
            a0, a1 = i * math.pi / 12, (i + 1) * math.pi / 12; f = bm.faces.new([bm.verts.new(m_ @ Vector(v)) for v in ((0, 0, 0), (r_ * math.cos(a0), r_ * math.sin(a0), 0), (r_ * math.cos(a1), r_ * math.sin(a1), 0))]); f.material_index = 1 if (i // 6) % 2 else 3
    target((.128, 0, 1.30), (1, 0, 0), .085)
    for s in (-1, 1): target((-.03, s * .112, 1.65), (0, s, .05), .052)
    ob = ob_from("dummy", bm, [mat("dm_y", hexc("#f2c40f"), .45), mat("dm_k", (.02, .02, .022), .5), mat("dm_v" + str(col), hexc(col), .6), mat("dm_w", (.85, .85, .83), .5)], True); ob.location = loc; ob.scale = (1.28, 1.28, 1.04); ob.rotation_euler = (0, 0, yaw); return ob
dummy((-1.22, 2.9, 0), -1.2, "#ff6a1a"); dummy((1.24, 3.0, 0), -1.9, "#2f8fe0", False)
# ============================================================ 光與天空
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND")
SUN = Vector(P.get("sun_dir", (-.42, .50, -.62))).normalized()
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0, (*hexc("#f2dcc0"), 1); e[1].position, e[1].color = .9, (*hexc("#5f9ad2"), 1)
for p_, h_ in ((.10, "#d9dcd8"), (.32, "#a9cbe2"), (.6, "#78afdf")): cr.color_ramp.elements.new(p_).color = (*hexc(h_), 1)
WL.new(sp.outputs["Z"], cr.inputs["Fac"])
def wm(op, a, b_, cl=False):
    x = WN.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
    for i, v in enumerate((a, b_)): (WL.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
    return x.outputs[0]
den = wm("ADD", wm("MAXIMUM", sp.outputs["Z"], 0.0), .16); cb = WN.new("ShaderNodeCombineXYZ"); WL.new(wm("DIVIDE", sp.outputs["X"], den), cb.inputs[0]); WL.new(wm("DIVIDE", sp.outputs["Y"], den), cb.inputs[1])
def cloud(off):
    mp = WN.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = off; WL.new(cb.outputs[0], mp.inputs["Vector"]); n_ = WN.new("ShaderNodeTexNoise"); n_.inputs["Scale"].default_value = 1.15; n_.inputs["Detail"].default_value = 9; n_.inputs["Roughness"].default_value = .56; WL.new(mp.outputs[0], n_.inputs["Vector"]); return n_.outputs["Fac"]
S_ = P.get("cloud_off", (3.1, 1.7, 0)); c0_, c1_ = cloud(S_), cloud((S_[0] - .10, S_[1] - .08, 0))
cov = wm("MULTIPLY", wm("MULTIPLY", wm("SUBTRACT", c0_, .52), 8.5, True), wm("MULTIPLY", sp.outputs["Z"], 9, True)); lit = wm("ADD", wm("MULTIPLY", wm("SUBTRACT", c0_, c1_), 5.0), .62, True)
def wmix(f, A, B):
    x = WN.new("ShaderNodeMix"); x.data_type = "RGBA"; WL.new(f, x.inputs["Factor"]); S = [s for s in x.inputs if s.type == "RGBA"]
    for s, v in zip(S, (A, B)): (WL.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
    return next(s for s in x.outputs if s.type == "RGBA")
WL.new(wmix(cov, cr.outputs["Color"], wmix(lit, hexc("#d9dfe8"), (2.1, 1.95, 1.75))), bg.inputs["Color"]); bg.inputs["Strength"].default_value = P.get("world", .58)
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 12.5); sun.angle = math.radians(1.0); sun.color = (1, .78, .50)
for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 1.5), ("shadow_maximum_resolution", .002)):
    try: setattr(sun, k_, v_)
    except Exception as ex: print("sun", k_, ex)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so); so.rotation_euler = SUN.to_track_quat("-Z", "Y").to_euler()
# ============================================================ 每一格
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 1600
xl = bpy.data.lights.new("xfill", "AREA"); xl.size = 1.2; xl.color = (1, .90, .78); XF = bpy.data.objects.new("xfill", xl); sc.collection.objects.link(XF); xl.use_shadow = False
CK = [(0, (.72, -2.80, 2.62, .02, 0, 1.78, 24)), (1.9, (.30, -2.50, 1.75, 0, 0, 1.38, 24)), (3.0, (-.10, -2.25, 1.36, -.05, 0, 1.12, 24)), (4.0, (-.50, -.60, 1.10, -.58, 0, 1.035, 33)), (5.3, (-.54, -.56, 1.04, -.58, 0, .955, 33)), (6.0, (-.04, -.57, 1.01, .0, 0, .93, 33)), (7.2, (.05, -.55, .96, .0, 0, .885, 33)),
      (7.95, (.54, -.57, .97, .58, 0, .885, 33)), (9.1, (.60, -.56, .94, .58, 0, .855, 33)), (10.0, (.57, -.58, .90, .58, 0, .835, 33)), (10.75, (.27, -.52, .82, .0, 0, .785, 33)), (11.35, (.28, -.54, .79, .0, 0, .755, 33)), (12.05, (-.04, -2.46, 1.25, 0, 0, 1.06, 24)), (13.8, (-.18, -2.36, 1.15, 0, 0, 1.02, 24)), (14.65, (-.47, -1.22, .86, -.58, 0, .49, 30)), (15.15, (-.45, -1.18, .85, -.575, 0, .49, 30)), (15.8, (.05, -1.18, .85, .0, 0, .50, 30)), (16.25, (.08, -1.18, .86, .01, 0, .51, 30)), (17.0, (.48, -1.20, .92, .57, 0, .55, 30)), (17.35, (.47, -1.32, 1.0, .53, 0, .70, 29)), (18.4, (.56, -2.48, 1.95, .05, 0, 1.45, 24)), (19.05, (.71, -2.77, 2.56, .02, 0, 1.74, 24)), (UEND, (.72, -2.80, 2.62, .02, 0, 1.78, 24))]
def pose(U): U = min(U, UEND); return pchip([a for a, _ in CK], [b for _, b in CK], U)
def cut_(U): return s01((U - 9.25) / .6) * (1 - s01((U - 11.15) / .25))
def goto(fr):
    U = (fr - 1) / FPS; t = pt_of(U); v = pose(U); p, g, lens = Vector(v[:3]), Vector(v[3:6]), float(v[6]); q = 0
    if 0 <= t < TS[0] and U < UR: q = .006 * math.exp(-max(0, U - 1.9) / .45) + .0009
    g = g + Vector((math.sin(U * 61) + .5 * math.sin(U * 97 + 1), 0, math.sin(U * 73 + 2) + .5 * math.sin(U * 113))) * q * (g - p).length / 3
    cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; cam.data.clip_start = .06
    cam.data.dof.use_dof = True; cam.data.dof.focus_distance = max(.3, (Vector((g.x, -.08, g.z)) - p).length); cam.data.dof.aperture_fstop = lerp(P.get('f_wide', 9.0), P.get('f_near', 2.4), s01((U - 3.1) / .8) * (1 - s01((U - 11.4) / .7)))
    near = s01((U - 3.1) / .8) * (1 - s01((U - 11.4) / .7)) * (1 + 1.6 * cut_(U)) + s01((U - 14.5) / .5) * (1 - s01((U - 17.3) / .5)); xl.energy = P.get("xfill", 9) * near + .001; XF.location = p + Vector((-.45, .15, .35)); XF.rotation_euler = (Vector((g.x, 0, g.z)) - XF.location).to_track_quat("-Z", "Y").to_euler()
    gain = s01((U - 3.4) / .6) * (1 - s01((U - 9.1) / .4)); cut = s01((U - 9.25) / .6) * (1 - s01((U - 11.15) / .25)); CLIP[0].outputs[0].default_value = lerp(-.16, .002, cut) if cut > 0 else -9
    BTOP[0].outputs[0].default_value = 1 - s01((U - 2.6) / .8) * (1 - s01((U - 17.5) / .7)); a_ = YAW[1] - math.pi / 2 if U > 10.35 else -math.pi / 2; CLN[0].inputs[1].default_value = (-math.cos(a_), -math.sin(a_), 0)      # 方管沿著自己的面切，切線才會是連續的波浪
    zs = []
    for i in range(3):
        d = drop(i, t); top = set_tube(i, d, gain) if d > 0 else set_tube(i, 0, 0); WT[i].location.z = ZT - d + .0005; zs.append(d); CNT[i].data.body = f"{max(0, d) * 100:.0f}"
        k = s01((U - STATS["stop_U"][i] - .05) / .35) * (1 - s01((U - 13.95) / .25)); o, e, e0 = DIM[i]
        for w_ in (o, e, e0): w_.hide_render = bool(k < .01)
        o.location = (TX[i] + .225, -.208, ZT); o.scale = (1, 1, max(1e-3, max(d, 0) * k)); e.location = (TX[i] + .225, -.208, ZT - max(d, 0) * k)
    HLINE.hide_render = True; HLINE.scale = (s01((U - 11.7) / .5) * (1 - s01((U - 14.35) / .3)) + 1e-3, 1, 1); flakes(t); return round(t * 1e3, 1), [round(d, 3) for d in zs]
# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try: r.engine = eng; break
    except TypeError: pass
for a_, v_ in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", 1)):
    try: setattr(sc.eevee, a_, v_)
    except Exception as ex: print("eevee", a_, ex)
r.resolution_x, r.resolution_y, r.resolution_percentage = P.get("w", 720), P.get("h", 1280), P.get("pct", 100)
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - Punchy")
except TypeError: pass
sc.view_settings.exposure = P.get("exposure", .42); r.use_motion_blur = False      # 60 格輸出；實例每格重寫，動態模糊抓不到
try:
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers"); hs = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
    hs.inputs["Saturation"].default_value = P.get("sat", 1.22)
    for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.6), ("Strength", .22), ("Size", .5)): gl.inputs[k_].default_value = v_
    ng.links.new(rl.outputs["Image"], hs.inputs["Image"]); ng.links.new(hs.outputs[0], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], go_.inputs[0]); r.use_compositing = True
except Exception as ex: print("COMP 失敗", ex)
sc.frame_start, sc.frame_end = 1, OUT_END; r.image_settings.file_format = "PNG"
print("BUILD sec", round(time.time() - T00, 1))
if P.get("anim"):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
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

