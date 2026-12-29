"""同樣落差、同樣終點、三條滑道（直線、懸崖、往下凹的曲線），哪顆保齡球先撞破玻璃（Wrecktonic，2026-12-29；phys_stair_wheels 的續作）。
- **只差路線**：三顆一樣的球、落差 1.1 公尺、水平 3.15 公尺，同一瞬間放手。凹的那條是最速降線（擺線），中間比終點還低 20 公分，最後要爬上來，還是第一。
- **時間是算的**：球心走路線、在兩根圓管上滾不打滑，能量守恆 v = sqrt(2 g h / k)，k = 1 + 2/5 (R / r_eff)²；時間 = ∫ ds / v。三條的終點速度一樣，只差多久到。沒算空氣阻力和打滑。
- **玻璃**：每片預先切好，撞到才換成碎片，自己算飛行和落地；球衝進籃子、壓進海綿停住。
- 鏡頭：全景起跑 → 三條各一段跟拍 → 終點三連撞 → 秒數 → 倒帶接回第 1 格。牆上的點是每 0.1 秒球在哪裡。
用法：Blender -b --factory-startup -noaudio -P world_phys_drop_race.py -- params.json outdir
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
def pulse(U, a, b, r=.35): return s01((U - a) / r) * (1 - s01((U - b) / r))
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
# ============================================================ 幾何與物理
G = 9.81; R, RT, GAP = .15, .018, .095; DR_ = math.sqrt((R + RT) ** 2 - GAP ** 2); REFF = R * DR_ / (R + RT); KI = 1 + .4 * (R / REFF) ** 2; GE = G / KI
H, LX = 1.10, 3.15; ZF = [3.80, 2.28, .80]; YB = -.30; NAMES = ["STRAIGHT", "CLIFF", "DIP"]
lo_, hi_ = 2., 6.
for _ in range(80):
    m_ = (lo_ + hi_) / 2
    if (m_ - math.sin(m_)) / (1 - math.cos(m_)) < LX / H: lo_ = m_
    else: hi_ = m_
TH = lo_; AC = H / (1 - math.cos(TH))
def route(k, n=16000):
    """球心路線（起點原點、z 往上），點往起點加密。"""
    q = np.linspace(0, 1, n)
    if k == 0: return np.c_[q ** 2 * LX, -q ** 2 * H]
    if k == 2: t = q * TH; return np.c_[AC * (t - np.sin(t)), -AC * (1 - np.cos(t))]
    ph, rf = math.radians(80), .42; yc = H - rf * (1 - math.cos(ph)); xl = yc / math.tan(ph); cx = xl + rf * math.sin(ph); a = np.linspace(ph, 0, n // 3)
    return np.vstack([np.c_[q ** 2 * xl, -q ** 2 * yc], np.c_[cx - rf * np.sin(a), -H + rf * (1 - np.cos(a))][1:], np.c_[np.linspace(cx, LX, n // 3), np.full(n // 3, -H)][1:]])
PATH = []
for k in range(3):
    p = route(k); ds = np.hypot(*np.diff(p, axis=0).T); v = np.sqrt(np.maximum(-2 * GE * p[:, 1], 0)); t = np.r_[0, np.cumsum(2 * ds / (v[1:] + v[:-1]))]
    PATH.append(dict(p=p, s=np.r_[0, np.cumsum(ds)], v=v, t=t, T=float(t[-1])))
TK = [q["T"] for q in PATH]; VF = float(PATH[0]["v"][-1])
STATS = dict(times=[round(x, 3) for x in TK], length=[round(float(q["s"][-1]), 3) for q in PATH], finish_speed=round(VF, 3), dip_below=round(float(-PATH[2]["p"][:, 1].min() - H), 3), k=round(KI, 3), drop=H, across=LX, theta=round(TH, 3))
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"))
if P.get("sim_only"): sys.exit(0)
def frame_end(k): p = PATH[k]["p"]; d = p[-1] - p[-40]; return d / np.linalg.norm(d)
EN = [frame_end(k) for k in range(3)]; FOAM, BLEN, DST = .42, .62, .10; V1 = VF * .94; TFREE = (FOAM - R + R) / V1
def ballat(k, t):
    """球心（x, z 世界座標）和滾動角。撞玻璃後：直飛到海綿，指數減速停住。"""
    q = PATH[k]; o = np.array((0, ZF[k] + H))
    if t <= q["T"]: return np.array((np.interp(t, q["t"], q["p"][:, 0]), np.interp(t, q["t"], q["p"][:, 1]))) + o, float(np.interp(t, q["t"], q["s"])) / REFF
    dt = t - q["T"]; a = V1 * min(dt, TFREE) + (DST * (1 - math.exp(-V1 * (dt - TFREE) / DST)) if dt > TFREE else 0)
    return q["p"][-1] + o + EN[k] * a, (q["s"][-1] + a) / REFF
def smoothpos(k, t, w=.07):
    a = np.linspace(-2, 2, 17); g = np.exp(-a * a / 2); g /= g.sum(); return sum(gi * ballat(k, max(0, t + ai * w))[0] for gi, ai in zip(g, a))
# ---------- 影片秒 → 物理秒：前面三段跟拍各自重跑，最後一段連續到倒帶 ----------
UEND = (OUT_END - 1) / FPS; TA = .10; T1, T2, T3 = TK[2], TK[1], TK[0]
SEGS = [(0, 2.3, [(0, TA), (2.3, .88)]), (2.3, 4.25, [(2.3, .25), (4.25, 1.08)]), (4.25, 6.35, [(4.25, .02), (5.0, .30), (6.35, .84)]), (6.35, 8.9, [(6.35, .02), (7.1, .28), (8.9, .98)]),
        (8.9, 11.0, [(8.9, .52), (10.5, T1 - .10), (11.0, T1 - .008)]), (11.0, 12.3, [(11.0, T1 - .022), (11.2, T1), (11.75, T1 + .055), (12.3, T1 + .19)]),      # 冠軍撞破：硬切大特寫，慢 10 倍以上
        (12.3, 99, [(12.3, T2 - .035), (12.65, T2), (13.1, T2 + .10), (13.75, T3), (14.2, T3 + .10), (14.9, T3 + .75), (16.9, T3 + 1.7), (17.3, T3 + 1.2), (18.0, 1.15), (UEND, TA)])]
def seg_of(U): return next(i for i, q in enumerate(SEGS) if U < q[1] - 1e-6)
def tau(U): K_ = SEGS[seg_of(U)][2]; return float(pchip([a for a, _ in K_], [[b] for _, b in K_], min(max(U, K_[0][0]), K_[-1][0]))[0])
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import _craft
WCOL = ["#d5281c", "#1767c9", "#1f9a3c"]; steel = mat("steel", hexc("#8f959c"), .34, .9); dark = mat("dark", hexc("#1b1d20"), .5, .3); WHITE = mat("wpaint", (.86, .86, .83), .5); worn = _craft.paint("worn", hexc("#9a9c9f"), .38, 1.0, micro=.05)
def text(s, size, loc, rot, m, off=.0, ext=.002, nm=None):
    cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.size = size; cu.extrude = ext; cu.offset = off; cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.materials.append(m); o = bpy.data.objects.new(nm or "t_" + s, cu); C_W.objects.link(o); o.location = loc; o.rotation_euler = rot; return o
# ============================================================ 場地（沿用鋼管那支：水泥板、乾湖床、貨櫃、方山）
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
for a_ in ((-6.6, 9.6, 0, .05, "#2c5f7c"), (.6, 9.9, 0, -.04, "#d9d5cb"), (-5.9, 9.7, 2.6, .03, "#d8a02c"), (7.4, 10.2, 0, .03, "#3c7a5a"), (7.9, 10.1, 2.6, -.03, "#2c5f7c"), (14.2, 9.4, 0, -.05, "#d8a02c"), (13.6, 9.6, 2.6, .02, "#b5432c"), (-13.4, 7.6, 0, -.6, "#d9d5cb")): container(*a_)
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=9000); bmesh.ops.translate(bm, vec=(0, 0, -.60), verts=bm.verts[:]); ob_from("far", bm, mat("farm", hexc("#d3b48c"), .95, haze=900))
# ============================================================ 光與天空
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND")
SUN = Vector(P.get("sun_dir", (-.42, .50, -.62))).normalized()
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0, (*hexc("#e9ead9"), 1); e[1].position, e[1].color = .9, (*hexc("#2f7fd0"), 1)
for p_, h_ in ((.10, "#a9d2ef"), (.32, "#62aeea"), (.6, "#3f8fdc")): cr.color_ramp.elements.new(p_).color = (*hexc(h_), 1)
WL.new(sp.outputs["Z"], cr.inputs["Fac"])
def wm(op, a, b_, cl=False):
    x = WN.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
    for i, v in enumerate((a, b_)): (WL.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
    return x.outputs[0]
den = wm("ADD", wm("MAXIMUM", sp.outputs["Z"], 0.0), .16); cb = WN.new("ShaderNodeCombineXYZ"); WL.new(wm("DIVIDE", sp.outputs["X"], den), cb.inputs[0]); WL.new(wm("DIVIDE", sp.outputs["Y"], den), cb.inputs[1])
def cloud(off):
    mp = WN.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = off; WL.new(cb.outputs[0], mp.inputs["Vector"]); n_ = WN.new("ShaderNodeTexNoise"); n_.inputs["Scale"].default_value = 1.15; n_.inputs["Detail"].default_value = 9; n_.inputs["Roughness"].default_value = .56; WL.new(mp.outputs[0], n_.inputs["Vector"]); return n_.outputs["Fac"]
S_ = P.get("cloud_off", (5.3, 2.2, 0)); c0_, c1_ = cloud(S_), cloud((S_[0] - .10, S_[1] - .08, 0))
cov = wm("MULTIPLY", wm("MULTIPLY", wm("SUBTRACT", c0_, .52), 8.5, True), wm("MULTIPLY", sp.outputs["Z"], 9, True)); lit = wm("ADD", wm("MULTIPLY", wm("SUBTRACT", c0_, c1_), 5.0), .62, True)
def wmix(f, A, B):
    x = WN.new("ShaderNodeMix"); x.data_type = "RGBA"; WL.new(f, x.inputs["Factor"]); S = [s for s in x.inputs if s.type == "RGBA"]
    for s, v in zip(S, (A, B)): (WL.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
    return next(s for s in x.outputs if s.type == "RGBA")
WL.new(wmix(cov, cr.outputs["Color"], wmix(lit, hexc("#d9dfe8"), (2.1, 1.95, 1.75))), bg.inputs["Color"]); bg.inputs["Strength"].default_value = P.get("world", .72)
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 12.5); sun.angle = math.radians(1.0); sun.color = (1, .78, .50)
for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 1.5), ("shadow_maximum_resolution", .002)):
    try: setattr(sun, k_, v_)
    except Exception as ex: print("sun", k_, ex)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so); so.rotation_euler = SUN.to_track_quat("-Z", "Y").to_euler()
# ============================================================ 滑道牆
LC = ["#e02a1d", "#efbd00", "#27b34a"]; X0, X1, ZT = -.55, 4.12, 5.62
PANEL = _craft.paint("panel", hexc(P.get("panel", "#2f6f8c")), .5, 0., worn=(hexc("#8aa6b0"), .035), grime=.34, scale=2.2, micro=.10); FR = _craft.paint("frame", hexc("#2b3136"), .45, .5, grime=.3, scale=4, micro=.08); BOLT = mat("bolt", hexc("#b9bec4"), .3, .95)
LN = mat("line", (.80, .84, .86), .6); PAINT = [_craft.paint(f"rail{k}", hexc(LC[k]), .30, 0., coat=.4, worn=(hexc("#a9aeb3"), .06), grime=.30, scale=11, micro=.05) for k in range(3)]; RUB = mat("rub", (.018, .019, .021), .7)
def bolt(bm, x, y, z, r=.014, h=.010): cyl(bm, (x, y, z), (x, y - h * .35, z), r * 1.5, seg=14); cyl(bm, (x, y - h * .35, z), (x, y - h, z), r, r * .92, seg=6)
bm = bmesh.new(); bb = bmesh.new(); NX, NZ = 4, 4; pw, ph_ = (X1 - X0) / NX, (ZT - .22) / NZ
for i in range(NX):
    for j in range(NZ):
        a, b = X0 + i * pw, .22 + j * ph_; box(bm, (a + .006, 0, b + .006), (a + pw - .006, .06, b + ph_ - .006), .006, 2)
        for u in (.05, pw / 2, pw - .05):
            for v_ in (.05, ph_ - .05): bolt(bb, a + u, 0, b + v_, .009, .006)
ob_from("panels", bm, PANEL)
bm = bmesh.new(); box(bm, (X0 - .02, .066, .10), (X1 + .02, .12, ZT))
for x in (X0 - .06, X1 + .06):
    box(bm, (x - .06, -.05, 0), (x + .06, .16, ZT + .06), .008, 2); box(bm, (x - .20, -.22, 0), (x + .20, .34, .03), .008, 2)
    for u in (-.14, .14):
        for v_ in (-.15, .27): cyl(bb, (x + u, v_, .03), (x + u, v_, .055), .022, seg=6)
    for z in np.arange(.4, ZT, .55): bolt(bb, x, -.05, z, .016, .014)
box(bm, (X0 - .12, -.05, ZT), (X1 + .12, .16, ZT + .12), .008, 2); box(bm, (X0, -.05, .06), (X1, .14, .20), .008, 2)
for x in (X0 + .4, X1 - .4, (X0 + X1) / 2): cyl(bm, (x, .14, ZT - .5), (x, 2.6, .05), .045, seg=16)
ob_from("frame", bm, FR); ob_from("bolts", bb, BOLT, True)
# 方格線（0.5 公尺）、起點線、終點格紋
bm = bmesh.new()
for x in np.arange(0, 4.01, .5): box(bm, (x - .0022, -.0016, .24), (x + .0022, .002, ZT - .02))
for z in np.arange(.5, ZT, .5): box(bm, (X0 + .01, -.0017, z - .0022), (X1 - .01, .002, z + .0022))
ob_from("grid", bm, mat("gridm", hexc("#6fa3ba"), .6))
bm = bmesh.new(); bk = bmesh.new()
for k in range(3):
    zf = ZF[k]
    for i in range(int(LX / .12)): box(bm, (i * .12 + .02, -.0045, zf - .006), (i * .12 + .085, .001, zf + .006))
    for i in range(3):
        for j in range(8): box(bm if (i + j) % 2 else bk, (LX - .075 + i * .05, -.0040, zf - .20 + j * .05), (LX - .025 + i * .05, .001, zf - .15 + j * .05))
ob_from("lines", bm, LN); ob_from("checks", bk, RUB)
for k, (x, z) in enumerate(((.62, .20), (1.22, .55), (1.22, .55))): text(NAMES[k], .25, (x, -.004, ZF[k] + z), (math.pi / 2, 0, 0), LN, .004, .002)
# ---------- 滑道 ----------
def tangent(k):
    p = PATH[k]["p"]; i = np.unique(np.searchsorted(PATH[k]["s"], np.linspace(0, PATH[k]["s"][-1], 160)).clip(0, len(p) - 1)); q = p[i]; d = np.gradient(p, axis=0)[i]; d /= np.linalg.norm(d, axis=1)[:, None]
    if k == 2: d[0] = (0, -1)
    return q, d
def tube(name, pts, r, m, seg=5):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = seg; cu.use_fill_caps = True; s_ = cu.splines.new("POLY"); s_.points.add(len(pts) - 1); s_.points.foreach_set("co", np.c_[pts, np.ones(len(pts))].astype(np.float32).ravel()); s_.use_smooth = True; cu.materials.append(m)
    o = bpy.data.objects.new(name, cu); C_W.objects.link(o); return o
CROSS = _craft.paint("cross", hexc("#4a5157"), .4, .7, grime=.3, scale=8, micro=.06)
for k in range(3):
    q, d = tangent(k); q = np.vstack([q[0] - d[0] * .24, q[0] - d[0] * .12, q, q[-1] + d[-1] * .10]); d = np.vstack([d[0], d[0], d, d[-1]]); n = np.c_[-d[:, 1], d[:, 0]]; o_ = np.array((0, ZF[k] + H))
    c = q + o_ - n * DR_
    for sy, nm in ((-1, "f"), (1, "b")): tube(f"rail{k}{nm}", np.c_[c[:, 0], np.full(len(c), YB + sy * GAP), c[:, 1]], RT, PAINT[k])
    L_ = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]; bm = bmesh.new(); bb = bmesh.new(); N_BR = 9
    for j, s_ in enumerate(np.linspace(.05, L_[-1] - .05, N_BR)):
        a = np.array([np.interp(s_, L_, c[:, i]) for i in (0, 1)]); nn = np.array([np.interp(s_, L_, n[:, i]) for i in (0, 1)]); nn /= np.linalg.norm(nn); e = a - nn * .027
        cyl(bm, (e[0], YB - GAP - .022, e[1]), (e[0], YB + GAP + .022, e[1]), .0125, seg=16)
        cyl(bm, (e[0], YB + GAP + .02, e[1]), (e[0], -.014, e[1]), .020, seg=20); cyl(bm, (e[0], YB + GAP - .012, e[1]), (e[0], YB + GAP + .034, e[1]), .026, seg=20)
        box(bm, (e[0] - .055, -.015, e[1] - .055), (e[0] + .055, .0, e[1] + .055), .005, 2)
        for u in (-1, 1):
            for v_ in (-1, 1): bolt(bb, e[0] + u * .038, -.015, e[1] + v_ * .038, .0075, .007)
    # 放手的擋板（已經翻開）和後擋
    a = c[0]; dd, nn = d[0], n[0]; X = Vector((dd[0], 0, dd[1])); Z = Vector((nn[0], 0, nn[1])); Mx = Matrix((X, Vector((0, 1, 0)), Z)).transposed().to_4x4(); Mx.translation = Vector((a[0], YB, a[1]))
    box(bm, (-.018, -GAP - .03, -.03), (.0, GAP + .03, .24), .005, 2, 0, Mx); ob_from(f"brk{k}", bm, CROSS, True); ob_from(f"brb{k}", bb, BOLT, True)
    bm = bmesh.new(); box(bm, (.0, -.07, .06), (.022, .07, .22), .008, 2, 0, Mx); ob_from(f"pad{k}", bm, RUB)
# ---------- 保齡球 ----------
def ballmat(k):
    m = mat(f"bowl{k}", hexc(LC[k]), .34, coat=.45); N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); b.inputs["Coat Roughness"].default_value = .22; tc = N_.new("ShaderNodeTexCoord"); n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 5.5; n.inputs["Detail"].default_value = 5; n.inputs["Distortion"].default_value = 2.6; L.new(tc.outputs["Object"], n.inputs["Vector"])
    cr_ = N_.new("ShaderNodeValToRGB"); e = cr_.color_ramp.elements; c = hexc(LC[k]); e[0].position, e[0].color = .36, (*[x * .30 for x in c], 1); e[1].position, e[1].color = .62, (*[min(1, x * 1.05 + .02) for x in c], 1); L.new(n.outputs["Fac"], cr_.inputs[0])
    sp_ = N_.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp_.inputs[0]); ab = N_.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(sp_.outputs["Z"], ab.inputs[0]); lt = N_.new("ShaderNodeMapRange"); L.new(ab.outputs[0], lt.inputs[0]); [setattr(lt.inputs[a], "default_value", v) for a, v in (("From Min", .0125), ("From Max", .0140), ("To Min", 1), ("To Max", 0))]
    x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; L.new(lt.outputs[0], x.inputs[0]); S = [s for s in x.inputs if s.type == "RGBA"]; L.new(cr_.outputs[0], S[0]); S[1].default_value = (.86, .85, .80, 1); L.new(next(s for s in x.outputs if s.type == "RGBA"), b.inputs["Base Color"]); return m
BALLS = []; HOLE = mat("hole", (.01, .01, .012), .5)
for k in range(3):
    bm = bmesh.new(); ball(bm, (0, 0, 0), R, seg=96); o = ob_from(f"ball{k}", bm, [ballmat(k), HOLE], True)
    bm = bmesh.new()
    for az, el in ((-.26, .62), (.26, .62), (0, 1.12)):
        d_ = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))); cyl(bm, d_ * (R - .045), d_ * (R + .03), .0165, seg=28)
    for f in bm.faces: f.material_index = 1
    cut = ob_from(f"cut{k}", bm, [ballmat(k), HOLE]); md = o.modifiers.new("b", "BOOLEAN"); md.object = cut; md.operation = "DIFFERENCE"; md.solver = "EXACT"
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); o.modifiers.clear(); o.data = me; bpy.data.objects.remove(cut); BALLS.append(o)
# ---------- 籃子、海綿、玻璃 ----------
def frame3(k):
    e = EN[k]; X = Vector((e[0], 0, e[1])); Z = Vector((-e[1], 0, e[0])); m = Matrix((X, Vector((0, 1, 0)), Z)).transposed().to_4x4(); p = PATH[k]["p"][-1] + (0, ZF[k] + H) + e * (R + .004); m.translation = Vector((p[0], YB, p[1])); return m
FM = [frame3(k) for k in range(3)]; RB = .205
def torus(bm, x, r, rt, mi=0, n=64, m_=12):
    vs = [[bm.verts.new((x + rt * math.cos(b), (r + rt * math.sin(b)) * math.cos(a), (r + rt * math.sin(b)) * math.sin(a))) for b in [6.28318 * j / m_ for j in range(m_)]] for a in [6.28318 * i / n for i in range(n)]]
    for i in range(n):
        for j in range(m_): bm.faces.new((vs[i][j], vs[(i + 1) % n][j], vs[(i + 1) % n][(j + 1) % m_], vs[i][(j + 1) % m_])).material_index = mi
FOAMM = mat("foam", hexc("#f07a1c"), .95); FOAMS = []
GLASS = mat("glassm", hexc("#bfe9f2"), .03); gb = next(n for n in GLASS.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); gb.inputs["Alpha"].default_value = .13; GLASS.surface_render_method = "BLENDED"; GEDGE = mat("gedge", hexc("#7fdfe2"), .10, emit=.40)
PANE = []; BASK = []
for k in range(3):
    bm = bmesh.new()
    for x in (.22, .42, BLEN): torus(bm, x, RB, .008)
    torus(bm, .0, RB + .004, .017, 1)
    for j in range(16): a = 6.28318 * (j + .5) / 16; cyl(bm, (0, RB * math.cos(a), RB * math.sin(a)), (BLEN, RB * math.cos(a), RB * math.sin(a)), .0055, seg=10)
    cyl(bm, (BLEN - .004, 0, 0), (BLEN + .012, 0, 0), RB + .008, seg=64)
    for x in (.10, .52): cyl(bm, (x, RB, 0), (x, -YB - .012, 0), .020, seg=20)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); o = ob_from(f"basket{k}", bm, [CROSS, PAINT[k]], True); o.matrix_world = FM[k]; BASK.append(o)
    bm = bmesh.new()
    for x in (.10, .52): box(bm, (x - .05, -YB - .015, -.05), (x + .05, -YB, .05), .005, 2)
    o = ob_from(f"bfoot{k}", bm, CROSS); o.matrix_world = FM[k]
    nr, na = 22, 56; rr = np.linspace(0, .192, nr); V = [(FOAM, 0, 0)] + [(FOAM, r_ * math.cos(6.28318 * j / na), r_ * math.sin(6.28318 * j / na)) for r_ in rr[1:] for j in range(na)] + [(BLEN - .006, .192 * math.cos(6.28318 * j / na), .192 * math.sin(6.28318 * j / na)) for j in range(na)]
    F = [(0, 1 + j, 1 + (j + 1) % na) for j in range(na)] + [(1 + i * na + j, 1 + (i + 1) * na + j, 1 + (i + 1) * na + (j + 1) % na, 1 + i * na + (j + 1) % na) for i in range(nr - 1) for j in range(na)]
    me = bpy.data.meshes.new(f"foam{k}"); me.from_pydata(V, [], F); me.materials.append(FOAMM); me.polygons.foreach_set("use_smooth", [True] * len(F)); me.validate(); o = bpy.data.objects.new(f"foam{k}", me); C_W.objects.link(o); o.matrix_world = FM[k]; V = np.array(V); FOAMS.append((o, V, np.hypot(V[:, 1], V[:, 2]), V[:, 0] < FOAM + .001))
    bm = bmesh.new(); cyl(bm, (-.003, 0, 0), (.003, 0, 0), .190, seg=72)
    for f in bm.faces: f.material_index = 0 if len(f.verts) > 4 else 1
    o = ob_from(f"pane{k}", bm, [GLASS, GEDGE]); o.matrix_world = FM[k]; o.visible_shadow = False; PANE.append(o)
# ---------- 碎玻璃：放射狀 Voronoi，自己算飛行 ----------
def clip(poly, a, n_):
    out = []; m_ = len(poly)
    for i in range(m_):
        p, q = poly[i], poly[(i + 1) % m_]; dp, dq = np.dot(p - a, n_), np.dot(q - a, n_)
        if dp <= 0: out.append(p)
        if (dp < 0 < dq) or (dq < 0 < dp): out.append(p + (q - p) * dp / (dp - dq))
    return out
SHD = []; RG = .190; NS = P.get("shards", 120)
for k in range(3):
    g = np.random.default_rng(20 + k); sd = []
    while len(sd) < NS:
        r_, a = RG * g.random() ** .85, g.uniform(0, 6.283); p = np.array((r_ * math.cos(a), r_ * math.sin(a)))
        if all(np.hypot(*(p - q)) > .011 + .075 * r_ for q in sd): sd.append(p)
        elif g.random() < .002: break
    sd = np.array(sd); V, F, MI, OWN, CEN = [], [], [], [], []
    for i, s in enumerate(sd):
        poly = [np.array((RG * math.cos(6.28318 * j / 72), RG * math.sin(6.28318 * j / 72))) for j in range(72)]
        for j in np.argsort(np.hypot(*(sd - s).T))[1:22]: poly = clip(poly, (s + sd[j]) / 2, sd[j] - s)
        if len(poly) < 3: continue
        poly = np.array(poly); c = poly.mean(0); b0, m_ = len(V), len(poly); idx = len(CEN); CEN.append(c)
        for x in (-.0045, .0045): V += [(x, *(q - c)) for q in poly]; OWN += [idx] * m_
        F.append(tuple(range(b0, b0 + m_))[::-1]); F.append(tuple(range(b0 + m_, b0 + 2 * m_))); MI += [0, 0]
        for j in range(m_): F.append((b0 + j, b0 + (j + 1) % m_, b0 + m_ + (j + 1) % m_, b0 + m_ + j)); MI.append(1)
    V, OWN, CEN = np.array(V), np.array(OWN), np.array(CEN); N = len(CEN); me = bpy.data.meshes.new(f"shards{k}"); me.from_pydata(V.tolist(), [], F); me.materials.append(GLASS); me.materials.append(GEDGE); me.polygons.foreach_set("material_index", np.array(MI, np.int32)); o = bpy.data.objects.new(f"shards{k}", me); C_W.objects.link(o); o.visible_shadow = False
    B = np.array(FM[k].to_3x3()); o0 = np.array(FM[k].translation); p = np.c_[np.zeros(N), CEN] @ B.T + o0; r_ = np.hypot(*CEN.T); u = CEN / np.maximum(r_, 1e-4)[:, None]; fw = VF * (.85 * np.exp(-(r_ / .10) ** 2) + .10) * g.uniform(.5, 1.1, N); bk_ = g.random(N) < .30; fw[bk_] = -g.uniform(.3, 1.5, bk_.sum())
    v = np.c_[fw, u * (g.uniform(.3, 1.6, N) * (.5 + r_ / RG))[:, None]] @ B.T; v[:, 1] -= g.uniform(.3, 2.0, N); v += g.normal(0, .15, (N, 3)); ax = g.normal(size=(N, 3)); ax /= np.linalg.norm(ax, axis=1)[:, None]; w_ = g.uniform(3, 22, N); an = np.zeros(N); flat_ = np.zeros(N)
    PS, AN, FL = [p.copy()], [an.copy()], [flat_.copy()]; dt = 1 / 480
    for i in range(int(2.6 / dt)):
        v[:, 2] -= G * dt; p = p + v * dt; an = an + w_ * dt; hit = p[:, 2] < .006
        p[hit, 2] = .006; bn = hit & (v[:, 2] < -.6); v[bn, 2] *= -.22; v[bn, :2] *= .7; w_[bn] *= .6; st = hit & ~bn; v[st, 2] = 0; v[st, :2] *= .86; w_[st] = 0; flat_[st] = np.minimum(1, flat_[st] + dt / .05)
        wl = (p[:, 1] > -.02) & (v[:, 1] > 0); v[wl, 1] *= -.3; ax_ = (p - o0) @ B[:, 0]; ins = (ax_ > FOAM - .02) & (ax_ < BLEN) & (np.linalg.norm(p - o0 - np.outer(ax_, B[:, 0]), axis=1) < RB); v[ins] -= np.outer(np.maximum(0, v[ins] @ B[:, 0]) * 1.1, B[:, 0])
        PS.append(p.copy()); AN.append(an.copy()); FL.append(flat_.copy())
    SHD.append(dict(o=o, V=V, own=OWN, P=np.array(PS), A=np.array(AN), F=np.array(FL), ax=ax, B=B, dt=dt, N=N, yaw=g.uniform(0, 6.28, N)))
def rod(ax, a):
    c, s = np.cos(a), np.sin(a); x, y, z = ax.T; C = 1 - c
    return np.stack([np.stack([c + x * x * C, x * y * C - z * s, x * z * C + y * s], -1), np.stack([y * x * C + z * s, c + y * y * C, y * z * C - x * s], -1), np.stack([z * x * C - y * s, z * y * C + x * s, c + z * z * C], -1)], 1)
def shatter(k, t):
    q = SHD[k]; dt = t - TK[k]; on = dt > 0; PANE[k].hide_render = on; q["o"].hide_render = not on
    if not on: return
    f = min(dt / q["dt"], len(q["P"]) - 1.001); i = int(f); a = f - i; p = q["P"][i] * (1 - a) + q["P"][i + 1] * a; an = q["A"][i] * (1 - a) + q["A"][i + 1] * a; fl = q["F"][i] * (1 - a) + q["F"][i + 1] * a
    M_ = rod(q["ax"], an) @ q["B"]; z = np.tile([[0., 1, 0]], (q["N"], 1)); y_ = np.stack([np.cos(q["yaw"]), np.sin(q["yaw"]), 0 * q["yaw"]], 1); FLT = np.stack([np.tile([[0., 0, 1]], (q["N"], 1)), y_, np.cross(np.tile([[0., 0, 1]], (q["N"], 1)), y_)], 2)
    M_ = M_ * (1 - fl)[:, None, None] + FLT * fl[:, None, None]; sc_ = 1 - .06 * min(1, dt / .02); W = np.einsum("nij,nj->ni", M_[q["own"]], q["V"] * sc_) + p[q["own"]]; W[:, 2] = np.maximum(W[:, 2], .002)
    q["o"].data.vertices.foreach_set("co", W.astype(np.float32).ravel()); q["o"].data.update()
# ---------- 計時板 ----------
BC = [(2.42, 4.98), (2.42, 3.16), (2.42, 1.66)]; SEGON = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abfgcd"}
BOARD = mat("board", (.010, .011, .013), .45, coat=.3); OFFM = mat("off", (.030, .032, .036), .6); LEDM = [mat(f"led{k}", hexc(("#ff5a48", "#ffd23c", "#5cff86")[k]), .5, emit=2.6) for k in range(3)]; DIG = []; RANK = []; LEDS = [next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Emission Strength"] for m in LEDM]
def segpoly(s, w=.082, h=.155, t=.034, sl=.10):
    g_ = .005; q = {"a": ((-w, 2 * h), (w, 2 * h)), "g": ((-w, h), (w, h)), "d": ((-w, 0), (w, 0)), "f": ((-w, h), (-w, 2 * h)), "b": ((w, h), (w, 2 * h)), "e": ((-w, 0), (-w, h)), "c": ((w, 0), (w, h))}[s]
    a, b = np.array(q[0], float), np.array(q[1], float); d = (b - a) / np.linalg.norm(b - a); n = np.array((-d[1], d[0])) * t / 2; a += d * g_; b -= d * g_; k_ = d * t / 2
    return [(x + sl * z, z - h) for x, z in (a, a + k_ + n, b - k_ + n, b, b - k_ - n, a + k_ - n)]
def flatpoly(bm, pts, y, mi=0): f = bm.faces.new([bm.verts.new((x, y, z)) for x, z in pts]); f.normal_update(); (f.normal_flip() if f.normal.y > 0 else None); f.material_index = mi
for k in range(3):
    cx, cz = BC[k]; bm = bmesh.new(); box(bm, (cx - .80, -.075, cz - .27), (cx + .80, -.004, cz + .27), .018, 3); ob_from(f"board{k}", bm, BOARD, True)
    bm = bmesh.new(); box(bm, (cx - .80, -.082, cz - .285), (cx + .80, -.010, cz - .255), .006, 2); ob_from(f"bar{k}", bm, PAINT[k]); row = []
    for j, dx in enumerate((-.10, .20, .44)):
        S_ = {}
        for s in "abcdefg":
            for nm, m_, y in (("x", OFFM, -.0765), ("o", LEDM[k], -.0785)): bm = bmesh.new(); flatpoly(bm, [(cx + dx + x, cz + z) for x, z in segpoly(s)], y); o = ob_from(f"d{k}{j}{s}{nm}", bm, m_); o.visible_shadow = False; S_[s + nm] = o
        row.append(S_)
    bm = bmesh.new(); cyl(bm, (cx + .045, -.076, cz - .155), (cx + .045, -.0785, cz - .155), .020, seg=20); ob_from(f"dot{k}", bm, LEDM[k]); text("s", .20, (cx + .66, -.078, cz - .10), (math.pi / 2, 0, 0), LEDM[k], .002, .001)
    r_ = text(("3RD", "2ND", "1ST")[k], .24, (cx - .51, -.078, cz), (math.pi / 2, 0, 0), LEDM[k], .006, .001, f"rank{k}"); RANK.append(r_); DIG.append(row)
LASTD = [None] * 3
def clock(k, t):
    s = f"{min(t, TK[k]):.2f}".replace(".", ""); RANK[k].hide_render = t < TK[k]
    if s == LASTD[k]: return
    LASTD[k] = s
    for j, c in enumerate(s):
        for q in "abcdefg": DIG[k][j][q + "o"].hide_render = q not in SEGON[c]
# ---------- 每 0.1 秒一點 ----------
DOTS = []
for k in range(3):
    for j in range(1, int(TK[k] / .1 + .999)):
        c, _ = ballat(k, j * .1); bm = bmesh.new(); ball(bm, (0, -.004, 0), .036, sx=(1, .55, 1), seg=28); o = ob_from(f"tick{k}{j:02d}", bm, mat(f"dot{k}", hexc(LC[k]), .3, emit=.7), True); o.location = (c[0], 0, c[1]); o.visible_shadow = False; DOTS.append((o, j * .1))
# ---------- 速度拖尾：長度＝最近 0.16 秒走過的路，越快越長 ----------
TRAIL = []; NT = 48
for k in range(3):
    m = bpy.data.materials.new(f"trail{k}"); m.use_nodes = True; N_, L = m.node_tree.nodes, m.node_tree.links; N_.clear(); o_ = N_.new("ShaderNodeOutputMaterial"); at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = "a"; em = N_.new("ShaderNodeEmission"); em.inputs[0].default_value = (*[min(1, x * 1.1 + .06) for x in hexc(LC[k])], 1); em.inputs[1].default_value = 1.7; tr = N_.new("ShaderNodeBsdfTransparent"); mx = N_.new("ShaderNodeMixShader"); L.new(at_.outputs["Fac"], mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], o_.inputs[0]); m.surface_render_method = "BLENDED"
    me = bpy.data.meshes.new(f"trail{k}"); me.from_pydata([(0, 0, 0)] * (NT * 3), [], [(3 * i + j, 3 * i + 3 + j, 3 * i + 4 + j, 3 * i + 1 + j) for i in range(NT - 1) for j in (0, 1)]); me.materials.append(m); me.attributes.new("a", "FLOAT", "POINT"); o = bpy.data.objects.new(f"trail{k}", me); C_W.objects.link(o); o.visible_shadow = False; TRAIL.append(o)
def trail(k, t, sg, gain):
    o = TRAIL[k]; u = np.linspace(0, 1, NT); ts = np.clip(t - sg * u * .16, 0, None); p = np.array([ballat(k, x)[0] for x in ts]); L_ = float(np.hypot(*np.diff(p, axis=0).T).sum()); o.hide_render = gain < .01 or L_ < .02 or (sg > 0 and t > TK[k] + .02)
    if o.hide_render: return
    d = np.gradient(p, axis=0); n = np.c_[-d[:, 1], d[:, 0]]; n /= np.maximum(np.linalg.norm(n, axis=1), 1e-6)[:, None]; w_ = R * .92 * (1 - u) ** .55; V = np.zeros((NT, 3, 3)); V[..., 1] = YB
    for j, q in enumerate((-1, 0, 1)): V[:, j, 0] = p[:, 0] + n[:, 0] * w_ * q; V[:, j, 2] = p[:, 1] + n[:, 1] * w_ * q
    a = np.zeros((NT, 3)); a[:, 1] = .85 * (1 - u) ** 1.3 * gain; o.data.vertices.foreach_set("co", V.astype(np.float32).ravel()); o.data.attributes["a"].data.foreach_set("value", a.astype(np.float32).ravel()); o.data.update()
# ---------- 場邊 ----------
def cone(x, y, s=1.):
    bm = bmesh.new(); box(bm, (x - .19 * s, y - .19 * s, 0), (x + .19 * s, y + .19 * s, .035 * s), .010, 2, 2)
    for a, b, mi in ((.035, .20, 0), (.20, .33, 1), (.33, .46, 0), (.46, .56, 1), (.56, .70, 0)): f = lambda h: (.145 - .165 * h) * s; cyl(bm, (x, y, a * s), (x, y, b * s), f(a), f(b), 32, mi)
    ob_from("cone", bm, [mat("cor", hexc("#f0561a"), .5), LN, RUB], True)
for a_ in ((-1.35, -.75), (5.0, -.9, 1.), (5.6, .6), (-2.1, .9), (2.35, -2.05, .8), (3.55, -2.2, .8)): cone(*a_)
# 地上的警示線（牆前 0.8 公尺）和備用球架
bm = bmesh.new(); bk = bmesh.new()
for i, x in enumerate(np.arange(X0, X1 - .05, .15)):
    q = bm if i % 2 else bk; vs = box(q, (x, -.92, .0), (x + .15, -.80, .0025))
    for v in vs: v.co.x += (v.co.y + .86) * .9
ob_from("hz_y", bm, mat("hzy", hexc("#f0b01a"), .6, kind="paint")); ob_from("hz_k", bk, RUB)
bm = bmesh.new(); RX0, RX1, RY = .10, 1.62, -1.62
for dy in (-.085, .085): cyl(bm, (RX0, RY + dy, .24), (RX1, RY + dy, .24), .016, seg=20)
for x in (RX0 + .06, RX1 - .06):
    for dy in (-1, 1): cyl(bm, (x, RY + dy * .085, .235), (x, RY + dy * .19, .012), .014, seg=16); cyl(bm, (x, RY + dy * .19, 0), (x, RY + dy * .19, .02), .030, seg=20)
    cyl(bm, (x, RY - .14, .11), (x, RY + .14, .11), .010, seg=12)
for x in (RX0, RX1): box(bm, (x - .012, RY - .11, .22), (x + .012, RY + .11, .36), .005, 2)
ob_from("rack", bm, CROSS, True)
for i, c in enumerate(("#2257c4", "#7a2fb0", "#22252a", "#e8e4da")):
    LC.append(c); bm = bmesh.new(); ball(bm, (0, 0, 0), R, seg=64); o = ob_from(f"spare{i}", bm, ballmat(3 + i), True); o.location = (RX0 + .20 + i * .335, RY, .24 + math.sqrt((R + .016) ** 2 - .085 ** 2)); o.rotation_euler = (.5 + i, .7 * i, .4 + 1.3 * i)
def bag(x, y, z, yaw):
    bm = bmesh.new(); ball(bm, (0, 0, 0), .5, seg=40)
    for v in bm.verts: c = v.co; e = .55; c.x, c.y, c.z = [math.copysign(abs(q * 2) ** e, q) / 2 * s for q, s in zip(c, (.62, .36, .15))]; c.z += .012 * mnoise.noise(Vector((c.x * 9 + x, c.y * 9, z * 7))); c.y += .02 * mnoise.noise(Vector((c.x * 6 + y, 1, z)))
    o = ob_from("bag", bm, _BAG, True); o.location = (x, y, z + .072); o.rotation_euler = (0, 0, yaw)
_BAG = _craft.paint("bagm", hexc("#b8a27a"), .92, 0., grime=.3, scale=12, micro=.4)
for sx, x in ((-1, X0 - .08), (1, X1 + .08)):
    for a_ in ((0, -.52, 0, .1), (sx * .36, -.38, 0, 1.4), (sx * .10, -.46, .14, -.12)): bag(x + a_[0], a_[1], a_[2], a_[3])
# ============================================================ 每一格
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 9000
xl = bpy.data.lights.new("xfill", "AREA"); xl.size = 1.6; xl.color = (1, .95, .88); XF = bpy.data.objects.new("xfill", xl); sc.collection.objects.link(XF); xl.use_shadow = False
WIDE = (.35, -9.2, 3.1, 1.78, 0, 3.02, 40); FIN = (1.75, -6.9, 2.75, 3.02, YB, 2.62, 41)
P1 = (2.05, -4.45, 1.55, 2.84, YB, 1.72, 32); P2 = (2.05, -4.45, 4.1, 2.815, YB, 4.28, 35.5); END_ = (.75, -9.35, 3.1, 1.80, 0, 3.10, 40)
CK = [(8.9, WIDE), (9.6, (.6, -9.0, 3.05, 1.9, 0, 2.98, 40)), (10.6, P1), (11.0, (2.10, -4.25, 1.5, 2.86, YB, 1.62, 32)), (12.29, (2.10, -4.25, 1.5, 2.86, YB, 1.62, 32)), (12.3, (2.05, -4.45, 3.1, 2.815, YB, 3.34, 35.5)), (12.95, (2.07, -4.42, 3.15, 2.815, YB, 3.38, 35.5)), (13.5, P2), (14.2, (2.10, -4.40, 4.06, 2.815, YB, 4.24, 35.5)), (15.1, END_), (17.0, (.62, -9.25, 3.1, 1.79, 0, 3.06, 40)), (18.8, WIDE), (99, WIDE)]
FOL = {1: (0, (-.55, -2.05, .28), (.10, 0, .03), 42), 2: (1, (-.30, -2.00, -.42), (.10, 0, .02), 42), 3: (2, (-.50, -2.10, .42), (.10, 0, .02), 42)}; _pb = next(n for n in PAINT[2].node_tree.nodes if n.type == "BSDF_PRINCIPLED"); _pb.inputs["Emission Color"].default_value = (.05, 1., .16, 1); RG_ = _pb.inputs["Emission Strength"]; HIDE = [o for o in C_W.objects if o.name.startswith(("cone", "rack", "spare"))]
def view(U):
    i = seg_of(U)
    if i == 0: a = np.array(WIDE); a[0] += .22 * U / 2.3; a[1] += .35 * U / 2.3; return a, 0
    if i == 5:                         # 冠軍的籠口大特寫
        u = (U - 11.0) / 1.3; g = np.array(FM[2].translation); return np.r_[g + (-.62 + .16 * u, -1.72 - .10 * u, .06 - .05 * u), g + (.06 + .18 * s01(u * 1.1), .02, -.15), 50], 2
    if i in (4, 6): return np.array(pchip([a for a, _ in CK], [b for _, b in CK], min(U, UEND))), 0
    k, o, g, le = FOL[i]; c = smoothpos(k, tau(U)); c = np.array((c[0], YB, c[1])); u = (U - SEGS[i][0]) / (SEGS[i][1] - SEGS[i][0]); return np.r_[c + o + np.array((.35 * u, .25 * u, 0)), c + g, le], 1
def goto(fr):
    U = min((fr - 1) / FPS, UEND); t = tau(U); v, near = view(U); p, g = Vector(v[:3]), Vector(v[3:6]); cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = float(v[6]); cam.data.clip_start = .08
    cam.data.dof.use_dof = True; cam.data.dof.focus_distance = max(.3, (g - p).length - .1); cam.data.dof.aperture_fstop = {0: 11., 1: P.get("f_near", 3.5), 2: 7.}[near]; jolt = [(math.exp(-(t - TK[k]) / .045) * math.sin((t - TK[k]) * 95) if 0 < t - TK[k] < .5 and 8.9 <= U < 16.9 else 0.) for k in range(3)]
    cam.location += Vector((.3, 0, 1)) * .020 * sum(jolt); xl.energy = P.get("xfill", 30) if near else .001; XF.location = p + Vector((-.6, .2, .9)); XF.rotation_euler = (g - XF.location).to_track_quat("-Z", "Y").to_euler()
    for k in range(3):
        c, a = ballat(k, t); BALLS[k].location = (c[0], YB, c[1]); BALLS[k].rotation_euler = (0, a + (.4, .2, -.35)[k], 0); shatter(k, t); clock(k, t); o, V, r_, fm_ = FOAMS[k]; q = -R - .004 + float(np.dot(c - (PATH[k]["p"][-1] + (0, ZF[k] + H)), EN[k])); W = V.copy(); s_ = q + np.sqrt(np.maximum(R * R - r_ ** 2, 0)) + .002; d_ = max(0, q + R - FOAM); W[fm_, 0] = np.maximum(FOAM + d_ * .35 * np.exp(-(np.maximum(0, r_[fm_] - .10) / .05) ** 2), np.where(r_[fm_] < R, s_[fm_], 0)); o.data.vertices.foreach_set("co", W.astype(np.float32).ravel()); o.data.update()
    i_ = seg_of(U); sg = -1 if U > 16.9 else 1; gn = (s01((U - .15) / .5) if i_ == 0 else 1.) * (1 - s01((U - 18.6) / .7)); w_ = pulse(U, 14.8, 16.6)
    for k in range(3): trail(k, t, sg, gn); LEDS[k].default_value = 2.6 + w_ * ((2.2 + 1.3 * math.sin((U - 14.8) * 7.5)) if k == 2 else -2.25)
    RG_.default_value = .55 * w_ * (1 + .6 * math.sin((U - 14.8) * 7.5))
    for o in HIDE: o.hide_render = i_ in (1, 2, 3)
    for k in range(3): m_ = FM[k] @ Matrix.Translation((.014 * jolt[k], 0, 0)); BASK[k].matrix_world = m_; FOAMS[k][0].matrix_world = m_
    for o, tj in DOTS: k_ = s01((t - tj) / .05); o.hide_render = k_ <= 0; o.scale = (max(k_, .01), 1, max(k_, .01))
    return round(t, 3)
bpy.app.driver_namespace["goto"] = goto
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

