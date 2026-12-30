"""推著走的粉筆自己畫出虛線（Wrecktonic，2026-12-30）：圓黑板不動，馬達手臂帶粉筆繞圈，彈簧夾頭；只有「傾斜方向」和「速度」在變。
- **虛線是算出來的**：_chalk_sim.py 兩個自由度的黏滑力學（黏住→彈簧壓緊→滑脫跳起→再黏住），粉筆、彈簧、痕跡都讀同一份資料；摩擦、彈簧、質量是假設值。
- 痕跡：一張「角度 × 圈」的極座標圖每格重寫，黑板著色器自己取樣（不是疊一層薄片，不會閃）。
- 分段：A 全景真實速度 → B 1/6 速，同一支粉筆從拖改成推 → C 微距慢動作 → E 俯拍六支一起畫 → E2 貼近看間距 → F 板擦一圈擦乾淨，接回第 1 格。
- 為什麼黑板不動：黑板轉、鏡頭不動的話，每格移動超過半個間距，虛線會像車輪倒轉。
單位：1 = 10 公分。用法：Blender -b --factory-startup -noaudio -P world_phys_chalk_dots.py -- params.json outdir
"""
import bpy, bmesh, math, random, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, noise as mnoise
argv = sys.argv[sys.argv.index("--") + 1:]; P = json.load(open(argv[0])); OUT = argv[1]; os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import _craft, _chalk_sim as cs
random.seed(7); bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; FPS = 24; sc.render.fps = FPS; OUT_END = 468; T00 = time.time(); TAU = 2 * math.pi
def s01(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, t): return a + (b - a) * t
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
# ============================================================ 物理：六圈，同一支夾頭、同樣壓力、同一個傾角
RM = [.28, .251, .222, .193, .164, .135]; DR = .29; OM = 2.3; BETA = 64.0; S = 10.0
SK = P.get("scale_t", 2.1)                                    # 相似律：k÷SK、m×SK → 週期、位移、跳高、間距一起 ×SK，力不變
SIM = dict(ka=6105.6 / SK, kb=495.45 / SK, m=.0115 * SK, mus=.578, muk=.273, vs=.5, N0=2.179, ca=.476, cb=.1356, L0=.085, rough=.08, sub=50, z0=P.get("z0", .0035)); L0 = SIM["L0"] * S
def dots(r, v, skip=.35):
    i0 = int(skip * cs.OUT); s = (v * r["t"] - r["x"])[i0:]; on = (r["N"] > .05)[i0:]; e = np.flatnonzero(np.diff(on.astype(int))); m = []
    for a in [j + 1 for j in e if not on[j]]:
        z = next((j for j in e if j > a and on[j]), None)
        if z is None: continue
        if m and s[a] - m[-1][1] < .0008: m[-1][1] = max(m[-1][1], s[z])
        else: m.append([s[a], s[z]])
    m = np.array(m); p = np.diff(m[:, 0]); return dict(n=len(m), pitch_mm=round(float(p.mean()) * 1e3, 1), gap_mm=round(float((m[1:, 0] - m[:-1, 1]).mean()) * 1e3, 1), cv=round(float(p.std() / p.mean()), 3), per_s=round(float(v / p.mean()), 1))
def trim(r, t0=.4):
    """從一次落地開始用（前面剛落筆的亂跳不要）。"""
    on = r["N"] > .05; a = int(t0 * cs.OUT); j = next(j for j in range(a, len(on)) if on[j] and not on[j - int(.004 * cs.OUT):j].any()); return dict(t=r["t"][:len(on) - j], **{k: r[k][j:] - 0 for k in ("x", "z", "N")})
RE = [cs.simulate(4.4, OM * r, BETA, 1, seed=11 + i, **SIM) for i, r in enumerate(RM)]; RE = [trim(q, 1.) for q in RE]
RA = trim(cs.simulate(3.8, OM * RM[0], BETA, 1, seed=5, **SIM))
TB0, TB1 = .62, .75                                            # B 段：什麼時候開始、結束把傾角從拖(116°)轉成推(64°)
def betaB(t): return lerp(180 - BETA, BETA, s01((t - TB0) / (TB1 - TB0)))
_t = np.arange(int(1.4 * cs.OUT)) / cs.OUT; RB = cs.simulate(1.4, OM * RM[0], np.array([betaB(x) for x in _t]), 1, seed=8, **{**SIM, "z0": 0.})
STATS = dict(rings=[dots(q, OM * r) for q, r in zip(RE, RM)], speeds=[round(OM * r, 2) for r in RM], hop_mm=round(float(RA["z"][1400:].max()) * 1e3, 2), drag_ink=round(float((cs.simulate(1.5, OM * RM[0], 180 - BETA, 1, seed=3, **SIM)["N"][1000:] > .05).mean()), 3), beta=BETA, force_N=[round(float(x), 2) for x in np.percentile(RA["N"][1400:], (5, 50, 99))])
# 微距：從一次落地後開始
XPK = float(np.percentile(RA["x"], 99.5)); _on = RA["N"] > .05; _ld = [j for j in np.flatnonzero(np.diff(_on.astype(int)) > 0) if j > 1.2 * cs.OUT]; LAND = [_ld[0]]
for j in _ld:
    if j - LAND[-1] > .012 * SK * cs.OUT: LAND.append(j)
LAND = np.array(LAND) / cs.OUT; CYC = float(np.diff(LAND).mean()); STATS["cycle_ms"] = round(CYC * 1e3, 1); STATS["slow_x"] = round(3.6 / (2 * CYC)); print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"))
if P.get("sim_only"): sys.exit(0)
def samp(r, k, t): return float(np.interp(t, r["t"], r[k]))
# ============================================================ 影片時間表
UA, UB, UC, UE, UF0, UF = 2.45, 6.05, 11.45, 15.0, 16.55, OUT_END / FPS; ULAND = UF - .45; PHA = -2.05
CK_T = [(UB, LAND[0] - .001), (UB + 3.6, LAND[2] - .001), (UC, LAND[2] + 4.6 * CYC)]
W0, W1 = UF0 + .10, UF0 + 1.92; WW = TAU * 1.04 / (W1 - W0)
SLOW = .30; TL = .45 * SLOW                                      # 結尾落筆到開場都用 0.3 倍速；第 1 格時已經畫了 TL 秒
def ramp(f, U, U0=0., n=60): a = np.linspace(U0, U, n); return float(np.trapezoid([f(x) for x in a], a))
def tA(U): return TL + ramp(lambda x: lerp(SLOW, 1., s01((x - .8) / .8)), U)
def phF(U): return PHA - ramp(lambda x: lerp(OM * SLOW, WW, s01((x - UF0 + .3) / .3) * (1 - s01((x - W1) / .32))), UF, U, 90)      # F 段手臂角度，結束剛好接 A
def seg(U): return "A" if U < UA else "B" if U < UB else "C" if U < UC else "E" if U < UE else "G" if U < UF0 else "F"
ELAND = UC + .22
# ============================================================ 小工具
C_W = bpy.data.collections.new("world"); sc.collection.children.link(C_W)
def hexc(h): h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))
M = {}
def mat(n, col, rough=.5, metal=0., coat=0., emit=0.):
    if n in M: return M[n]
    m = bpy.data.materials.new(n); m.use_nodes = True; b = next(q for q in m.node_tree.nodes if q.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal; b.inputs["Coat Weight"].default_value = coat
    if emit: b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
    M[n] = m; return m
def ob_from(name, bm, mats, smooth=False, parent=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for x in (mats if isinstance(mats, (list, tuple)) else [mats]): me.materials.append(x)
    if smooth: me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(35))
    o = bpy.data.objects.new(name, me); C_W.objects.link(o); o.parent = parent; return o
def box(bm, lo, hi, bevel=0., mi=0, m=None, seg_=2):
    vs = bmesh.ops.create_cube(bm, size=1.)["verts"]
    for v in vs: v.co = Vector([lerp(lo[i], hi[i], v.co[i] + .5) for i in range(3)])
    if bevel: q = bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=bevel, segments=seg_, affect="EDGES", profile=.5); vs = list({v for f in q["faces"] for v in f.verts} | {v for v in vs if v.is_valid})
    for f in {f for v in vs for f in v.link_faces}: f.material_index = mi
    if m is not None: bmesh.ops.transform(bm, matrix=m, verts=vs)
    return vs
def cyl(bm, a, b, r0, r1=None, seg_=24, mi=0):
    a, b = Vector(a), Vector(b); d = b - a; vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg_, radius1=r0, radius2=r0 if r1 is None else r1, depth=d.length, matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4())["verts"]
    for f in {f for v in vs for f in v.link_faces}: f.material_index = mi
    return vs
def lathe(bm, prof, seg_=48, mi=0, wob=None):
    """繞 z 軸旋轉一條輪廓 [(r, z)]，頭尾封口。"""
    R = []
    for r, z in prof: R.append([bm.verts.new((r * math.cos(TAU * i / seg_) * (1 if not wob else 1 + wob(TAU * i / seg_, z)), r * math.sin(TAU * i / seg_) * (1 if not wob else 1 + wob(TAU * i / seg_, z)), z)) for i in range(seg_)])
    for p, q in zip(R, R[1:]):
        for i in range(seg_): bm.faces.new((p[i], p[(i + 1) % seg_], q[(i + 1) % seg_], q[i])).material_index = mi
    bm.faces.new(R[0][::-1]).material_index = mi; bm.faces.new(R[-1]).material_index = mi
def empty(n, parent=None, loc=(0, 0, 0)): o = bpy.data.objects.new(n, None); C_W.objects.link(o); o.parent = parent; o.location = loc; return o
class NT:
    def __init__(s, m): s.N, s.L = m.node_tree.nodes, m.node_tree.links; s.b = next(n for n in s.N if n.type == "BSDF_PRINCIPLED"); s.tc = s.N.new("ShaderNodeTexCoord").outputs["Object"]
    def put(s, k, v): (s.L.new(v, k) if hasattr(v, "links") else setattr(k, "default_value", v if not isinstance(v, tuple) or len(v) != 3 or k.type != "RGBA" else (*v, 1)))
    def noise(s, scale, d=5, r=.55, vec=None, st=None):
        n = s.N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = scale, d, r; v = vec or s.tc
        if st: mp = s.N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = st; s.L.new(v, mp.inputs["Vector"]); v = mp.outputs[0]
        s.L.new(v, n.inputs["Vector"]); return n.outputs["Fac"]
    def mr(s, f, a, z, lo=0., hi=1., smooth=False):
        n = s.N.new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
        for k, v in zip(("Value", "From Min", "From Max", "To Min", "To Max"), (f, a, z, lo, hi)): s.put(n.inputs[k], v)
        return n.outputs[0]
    def m(s, op, *a):
        n = s.N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate(a): s.put(n.inputs[i], v)
        return n.outputs[0]
    def mix(s, f, A, B, mode="MIX"):
        x = s.N.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode; s.put(x.inputs["Factor"], f); q = [k for k in x.inputs if k.type == "RGBA"]; s.put(q[0], A); s.put(q[1], B); return next(k for k in x.outputs if k.type == "RGBA")
    def bump(s, h, k, d): n = s.N.new("ShaderNodeBump"); n.inputs["Strength"].default_value = k; n.inputs["Distance"].default_value = d; s.L.new(h, n.inputs["Height"]); s.L.new(n.outputs[0], s.b.inputs["Normal"])
def newmat(n): m = bpy.data.materials.new(n); m.use_nodes = True; return m, NT(m)
COL = [hexc(c) for c in ("#fbfaf4", "#ffba08", "#ff5a0a", "#a640ff", "#1c97ee", "#45c840")]
# ============================================================ 黑板（痕跡在著色器裡）
NB = 8192; IMG = bpy.data.images.new("marks", NB, 6, alpha=True, float_buffer=True); IMG.colorspace_settings.name = "Non-Color"; IMG.alpha_mode = "CHANNEL_PACKED"; BUF = np.zeros((6, NB, 4), np.float32)
for i in range(6): BUF[i, :, :3] = COL[i]
def boardmat():
    m, q = newmat("board"); sp = q.N.new("ShaderNodeSeparateXYZ"); q.L.new(q.tc, sp.inputs[0]); x, y = sp.outputs[0], sp.outputs[1]; r = q.m("SQRT", q.m("ADD", q.m("MULTIPLY", x, x), q.m("MULTIPLY", y, y))); an = q.m("FRACT", q.m("DIVIDE", q.m("ARCTAN2", y, x), TAU))
    k = q.m("MINIMUM", q.m("MAXIMUM", q.m("ROUND", q.m("DIVIDE", q.m("SUBTRACT", RM[0] * S, r), DR)), 0.), 5.); off = q.m("ABSOLUTE", q.m("SUBTRACT", r, q.m("SUBTRACT", RM[0] * S, q.m("MULTIPLY", k, DR)))); cb = q.N.new("ShaderNodeCombineXYZ"); q.put(cb.inputs[0], q.m("ADD", an, q.m("DIVIDE", q.m("MULTIPLY", q.m("SUBTRACT", q.noise(30, 4, .7), .5), P.get("ragged", .10)), q.m("MULTIPLY", r, TAU)))); q.put(cb.inputs[1], q.m("DIVIDE", q.m("ADD", k, .5), 6.))
    im = q.N.new("ShaderNodeTexImage"); im.name = "MARKS"; im.image = IMG; im.interpolation = "Closest"            # Linear 會吃到縮小貼圖：六圈的顏色和痕跡互相混、圈與圈之間冒細線
    im.projection = "FLAT"; im.extension = "REPEAT"; q.L.new(cb.outputs[0], im.inputs[0]); p = im.outputs["Alpha"]
    gr = q.m("ADD", q.m("MULTIPLY", q.noise(34, 4, .7), .5), q.m("MULTIPLY", q.noise(120, 3, .7), .5)); w = q.m("MULTIPLY", q.m("SQRT", q.mr(p, .10, .42, 0, 1)), P.get("mark_w", .042)); prof = q.mr(off, q.m("MULTIPLY", w, .45), q.m("ADD", q.m("MULTIPLY", w, 1.2), .0008), 1, 0)
    den = q.m("MULTIPLY", prof, q.mr(p, .03, .8, .35, 1.)); a = q.mr(q.m("ADD", den, q.m("MULTIPLY", q.m("SUBTRACT", gr, .5), P.get("grain", 3.4))), .28, .72, 0, 1, True); a = q.m("MULTIPLY", q.m("MULTIPLY", a, q.mr(den, .02, .14)), q.mr(p, .09, .14))
    st = q.N.new("ShaderNodeCombineXYZ"); q.put(st.inputs[0], q.m("MULTIPLY", r, 2.2)); q.put(st.inputs[1], q.m("MULTIPLY", q.m("SINE", q.m("MULTIPLY", an, TAU)), 2.6)); q.put(st.inputs[2], q.m("MULTIPLY", q.m("COSINE", q.m("MULTIPLY", an, TAU)), 2.6))
    arc = q.noise(1.6, 6, .6, st.outputs[0]); cl = q.noise(.55, 6); sw = q.noise(1.1, 5, .6, None, (3.2, .9, 1)); sw2 = q.noise(1.3, 5, .6, None, (.8, 3.4, 1)); hz = q.m("ADD", q.m("MULTIPLY", q.mr(cl, .3, .72), .62), q.m("ADD", q.m("MULTIPLY", q.mr(arc, .45, .75, 0, 1, True), .20), q.m("ADD", q.m("MULTIPLY", q.mr(sw, .48, .72, 0, 1, True), .22), q.m("MULTIPLY", q.mr(sw2, .5, .74, 0, 1, True), .22)))); hz = q.m("MULTIPLY", hz, q.mr(q.noise(75, 4, .7), .3, .7, .75, 1.1))
    base = q.mix(q.mr(q.noise(2.2, 6), .3, .7), hexc("#143a30"), hexc("#1d4a3d")); base = q.mix(q.m("MULTIPLY", hz, P.get("haze", .24)), base, hexc("#9fb8ac")); base = q.mix(q.m("MULTIPLY", a, .95), base, q.mix(1., im.outputs["Color"], q.mr(gr, .35, .65, .50, .78), "MULTIPLY")); sc1 = q.mr(q.noise(5., 2, .5, None, (.35, 9., 1)), .695, .715); sc2 = q.mr(q.noise(4.2, 2, .5, None, (8., .5, 1)), .70, .72); base = q.mix(q.m("MULTIPLY", q.m("MAXIMUM", sc1, sc2), q.m("MULTIPLY", q.m("SUBTRACT", 1., a), .06)), base, hexc("#b9cdc2")); q.L.new(base, q.b.inputs["Base Color"])
    q.L.new(q.mix(a, (.63, .63, .63), (.97, .97, .97)), q.b.inputs["Roughness"]); q.b.inputs["Specular IOR Level"].default_value = .22; q.bump(q.m("ADD", q.m("MULTIPLY", a, 1.), q.m("MULTIPLY", q.noise(210, 2), .05)), .5, .006); return m
RB_ = 3.12; bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=256, radius=RB_, matrix=Matrix.Identity(4)); ob_from("board", bm, boardmat())
def woodmat(n, a, b, st, sc_=1.):
    m, q = newmat(n); g = q.noise(2.2 * sc_, 7, .6, None, st); f = q.noise(16 * sc_, 6, .65, None, (st[0] * 1.6, st[1], st[2])); po = q.noise(40 * sc_, 2, .5, None, (st[0] * 1.2, st[1] * 1.6, st[2])); at = q.N.new("ShaderNodeAttribute"); at.attribute_name = "vc"; c = q.mix(q.mr(g, .32, .68), hexc(a), hexc(b)); c = q.mix(1., c, q.mr(f, .3, .7, .66, 1.14), "MULTIPLY"); c = q.mix(1., c, q.mr(po, .30, .40, .55, 1.), "MULTIPLY"); c = q.mix(1., c, q.mr(at.outputs["Fac"], 0, 1, .72, 1.12), "MULTIPLY"); q.L.new(c, q.b.inputs["Base Color"]); q.L.new(q.mr(q.noise(5, 5), .3, .7, .34, .58), q.b.inputs["Roughness"]); q.bump(q.m("ADD", g, q.m("MULTIPLY", f, .5)), .25, .02); return m
RIMW = mat("x", (1, 1, 1)); BRASS = mat("brass", hexc("#e8b468"), .24, 1.)
m_, q_ = newmat("rimwood"); sp_ = q_.N.new("ShaderNodeSeparateXYZ"); q_.L.new(q_.tc, sp_.inputs[0]); an_ = q_.m("ARCTAN2", sp_.outputs[1], sp_.outputs[0]); rr_ = q_.m("SQRT", q_.m("ADD", q_.m("MULTIPLY", sp_.outputs[0], sp_.outputs[0]), q_.m("MULTIPLY", sp_.outputs[1], sp_.outputs[1]))); cc_ = q_.N.new("ShaderNodeCombineXYZ"); q_.put(cc_.inputs[0], q_.m("MULTIPLY", rr_, 11.)); q_.put(cc_.inputs[1], q_.m("MULTIPLY", an_, 3.2)); q_.put(cc_.inputs[2], q_.m("MULTIPLY", sp_.outputs[2], 12.)); g_ = q_.noise(1.3, 7, .6, cc_.outputs[0]); g2_ = q_.noise(7., 6, .65, cc_.outputs[0]); q_.L.new(q_.mix(1., q_.mix(q_.mr(g_, .3, .7), hexc("#74401f"), hexc("#b06d38")), q_.mr(g2_, .3, .7, .62, 1.14), "MULTIPLY"), q_.b.inputs["Base Color"]); q_.b.inputs["Roughness"].default_value = .38; q_.b.inputs["Coat Weight"].default_value = .25; q_.bump(g_, .2, .01)
bm = bmesh.new(); pr = [(RB_ - .015, -.18), (RB_ - .015, .035), (RB_ + .012, .075), (RB_ + .16, .085), (RB_ + .205, .05), (RB_ + .215, -.18)]; R_ = [[bm.verts.new((r * math.cos(TAU * i / 256), r * math.sin(TAU * i / 256), z)) for i in range(256)] for r, z in pr]
for j in range(len(pr)):
    for i in range(256): bm.faces.new((R_[j][i], R_[j][(i + 1) % 256], R_[(j + 1) % 6][(i + 1) % 256], R_[(j + 1) % 6][i]))
ob_from("rim", bm, m_, True); bm = bmesh.new()
for i in range(12): a = TAU * (i + .5) / 12; c = Vector((math.cos(a), math.sin(a), 0)) * (RB_ + .095); cyl(bm, c + Vector((0, 0, .07)), c + Vector((0, 0, .10)), .034, .028); box(bm, (-.026, -.005, .0985), (.026, .005, .1015), 0, 1, Matrix.Translation(c) @ Matrix.Rotation(i * 1.3, 4, "Z"))
ob_from("screws", bm, [BRASS, mat("slot", (.02, .015, .01), .8)], True)
# ============================================================ 桌子、牆、道具
TZ = -.18; bm = bmesh.new(); vl = bm.loops.layers.float_color.new("vc"); rs = random.Random(3); y = -11.
while y < 13:
    w = rs.uniform(1.1, 1.5); x = -19 - rs.uniform(0, 5)
    while x < 19:
        L_ = rs.uniform(7, 12); vs = box(bm, (x + .008, y + .008, TZ - .3), (x + L_ - .008, y + w - .008, TZ), .014, 0, None, 1); v_ = rs.random()
        for f in {f for v in vs for f in v.link_faces}:
            for l in f.loops: l[vl] = (v_, v_, v_, 1)
        x += L_
    y += w
vs = box(bm, (-20, -11.5, TZ - .4), (20, 13.2, TZ - .06))
for f in {f for v in vs for f in v.link_faces}:
    for l in f.loops: l[vl] = (0, 0, 0, 1)
ob_from("table", bm, woodmat("tablew", "#6d4527", "#a87646", (.55, 4.2, 4.2)))
bm = bmesh.new(); box(bm, (-40, 14, -12), (40, 14.4, 22)); [box(bm, a, b) for a, b in (((-20.4, -30, -12), (-20, 14.4, 22)), ((20, -30, -12), (20.4, 14.4, 22)))]
for k in range(34): box(bm, (-20 + k * 1.2 + .03, 13.88, -12), (-20 + k * 1.2 + 1.17, 14.01, 3.2), .03, 1)
for k in range(30): [box(bm, (min(sx * 20, sx * 19.88), -22 + k * 1.2 + .03, -12), (max(sx * 20, sx * 19.88), -22 + k * 1.2 + 1.17, 3.2), .03, 1) for sx in (-1, 1)]
m, q = newmat("wall"); q.L.new(q.mix(q.mr(q.noise(.3, 6), .3, .7), hexc("#c9b795"), hexc("#dccbab")), q.b.inputs["Base Color"]); q.b.inputs["Roughness"].default_value = .9; ob_from("wall", bm, [m, mat("wains", hexc("#7d5a3a"), .55)])
bm = bmesh.new(); box(bm, (-9, 13.8, 4.2), (9, 13.95, 13), .02); m, q = newmat("wboard"); q.L.new(q.mix(q.mr(q.noise(.5, 7), .3, .75), hexc("#1b4437"), hexc("#3f6a5b")), q.b.inputs["Base Color"]); q.b.inputs["Roughness"].default_value = .8; ob_from("wallboard", bm, m)
bm = bmesh.new()
for a, b in (((-9.3, 13.6, 3.9), (9.3, 13.98, 4.25)), ((-9.3, 13.6, 12.95), (9.3, 13.98, 13.3)), ((-9.3, 13.6, 3.9), (-8.95, 13.98, 13.3)), ((8.95, 13.6, 3.9), (9.3, 13.98, 13.3)), ((-9.3, 13.1, 3.8), (9.3, 13.98, 3.95))): box(bm, a, b, .03)
ob_from("wframe", bm, mat("wfr", hexc("#8a5a30"), .5)); bm = bmesh.new(); rs = random.Random(5)
for k in range(5):
    for i in range(26): a = math.pi * i / 26; c = (-5.6 + math.cos(a) * (1 + k * .55), 13.74, 5. + math.sin(a) * (1 + k * .55)); d = (-math.sin(a) * .1, 0, math.cos(a) * .1); cyl(bm, [c[j] - d[j] for j in range(3)], [c[j] + d[j] for j in range(3)], .035, seg_=6)
for l in range(6): x = 1.; z = 11.8 - l * .95; [cyl(bm, (x + i * .42, 13.74, z + rs.uniform(-.14, .14)), (x + i * .42 + .32, 13.74, z + rs.uniform(-.14, .14)), .035, seg_=6) for i in range(rs.randint(9, 16))]
ob_from("doodle", bm, mat("dood", (.75, .78, .74), .9))
def chalkmat(n, c):
    m, q = newmat(n); q.L.new(q.mix(1., q.mix(q.mr(q.noise(9, 6), .3, .7), tuple(x * .86 for x in c), c), q.mr(q.noise(70, 3), .3, .7, .86, 1.05), "MULTIPLY"), q.b.inputs["Base Color"]); q.b.inputs["Roughness"].default_value = .97; q.b.inputs["Specular IOR Level"].default_value = .1; q.b.inputs["Subsurface Weight"].default_value = .0; q.bump(q.m("ADD", q.noise(60, 5, .7), q.m("MULTIPLY", q.noise(14, 4), .8)), .5, .010); return m
VT = .036
CM = [chalkmat(f"chalk{i}", c) for i, c in enumerate(COL)]
def stick(n, L_, m, worn=True, parent=None):
    """粉筆：z=0 是尖端（磨圓、略偏），往 +z 長。"""
    pf = [(.05 * math.sin(a), .05 - .05 * math.cos(a)) for a in np.linspace(.03, math.pi / 2, 22)] + [(.05, .13)] if worn else [(.040, 0), (.048, .006), (.05, .02)]
    pf += [(.05, z) for z in np.linspace(.2, L_ - .02, 14)] + [(.048, L_ - .005), (.040, L_)]; bm = bmesh.new(); lathe(bm, pf, 40, 0, lambda a, z: .05 * mnoise.noise(Vector((math.cos(a) * 2.2, math.sin(a) * 2.2, z * 14))) * (.6 if z < .14 else .35))
    if parent is not None:
        for v in bm.verts:
            for sg_ in (-1, 1):                                  # 以球心 (0,0,.05) 為準，沿板面法線方向最多伸出 VT
                nn = Vector((0, sg_ * math.cos(math.radians(BETA)), -math.sin(math.radians(BETA)))); d_ = (v.co - Vector((0, 0, .05))).dot(nn) - VT
                if d_ > 0: v.co -= nn * d_
    return ob_from(n, bm, m, True, parent)
rs = random.Random(21)
for i, (x, y, a, L_, k) in enumerate(((-2.7, -4.3, .5, .8, 0), (-2.2, -4.75, .25, .62, 1), (-1.75, -4.2, -.7, .8, 4), (2.95, -4.45, 2.2, .8, 3), (3.3, -4.0, 1.1, .5, 2), (2.3, 4.7, .3, .8, 5), (1.7, 4.45, 1.9, .55, 0), (-3.4, -5.5, 1.3, .8, 5), (.7, -5.4, .1, .45, 0), (3.1, -6.1, 2.6, .8, 1), (-.9, -6.4, .8, .7, 2))): o = stick(f"loose{i}", L_, CM[k], i % 2); o.location = (x, y, TZ + .049); o.rotation_euler = (math.pi / 2, 0, a)
def eraser(n, loc, yaw):
    bm = bmesh.new(); box(bm, (-.65, -.26, .16), (.65, .26, .32), .05, 0, None, 3); [box(bm, (-.64 + i * .1605, -.255, 0), (-.64 + i * .1605 + .148, .255, .175), .012, 1) for i in range(8)]; o = ob_from(n, bm, [mat("erw", hexc("#9b5a2c"), .42, coat=.2), FELT], True); o.location = loc; o.rotation_euler = (0, 0, yaw)
FELT, q = newmat("felt"); q.L.new(q.mix(q.mr(q.noise(7, 6), .35, .7), hexc("#33363a"), hexc("#8d9290")), q.b.inputs["Base Color"]); q.b.inputs["Roughness"].default_value = 1.; q.bump(q.noise(90, 3), .7, .012)
eraser("er1", (-2.55, 4.6, TZ), .35); eraser("er2", (2.35, -5.2, TZ), -.5)
bm = bmesh.new(); BX = Matrix.Translation((-1.0, 5.35, TZ)) @ Matrix.Rotation(-.18, 4, "Z")      # 粉筆盒
for a, b in (((-.8, -.45, 0), (.8, .45, .03)), ((-.8, -.45, 0), (.8, -.42, .5)), ((-.8, .42, 0), (.8, .45, .5)), ((-.8, -.45, 0), (-.77, .45, .5)), ((.77, -.45, 0), (.8, .45, .5))): box(bm, a, b, .004, 0, BX)
ob_from("cbox", bm, mat("card", hexc("#c8b48a"), .85))
for i in range(6):
    for j in range(12): o = stick(f"bx{i}{j}", .44 + .03 * ((i * 5 + j * 3) % 4), CM[(i * 7 + j * 5) % 6] if (i + j) % 3 == 0 else CM[0], False); o.location = BX @ Vector((-.70 + j * .127, -.34 + i * .135, .03))
bm = bmesh.new(); lathe(bm, [(.36, 0), (.42, .03), (.43, .9), (.415, .92), (.395, .9), (.385, .1), (.02, .08)], 56); hp = [(.42 + .27 * math.sin(math.pi * i / 14), .22 + .5 * i / 14) for i in range(15)]; [cyl(bm, (a[0], 0, a[1]), (b[0], 0, b[1]), .055, seg_=12) for a, b in zip(hp, hp[1:])]; cyl(bm, (0, 0, .5), (0, 0, .74), .392, mi=1, seg_=56); o = ob_from("mug", bm, [mat("mugm", hexc("#d8432f"), .22, coat=.5), mat("coffee", hexc("#2b1408"), .12)], True); o.location = (3.05, 4.9, TZ); o.rotation_euler = (0, 0, -.7)
bm = bmesh.new(); box(bm, (-1.5, -.15, 0), (1.5, .15, .025), .006); [box(bm, (-1.45 + i * .1, .15 - (.11 if i % 5 == 0 else .06), .024), (-1.443 + i * .1, .148, .0262), 0, 1) for i in range(30)]; o = ob_from("ruler", bm, [mat("rulm", hexc("#e2b84e"), .4, coat=.2), mat("ink", (.02, .02, .02), .7)]); o.location = (-.7, -4.85, TZ); o.rotation_euler = (0, 0, .12)
# ============================================================ 手臂機器
ALU = _craft.paint("alu", hexc("#c3c8cc"), .30, 1., grime=.22, scale=7, micro=.04); GUN = _craft.paint("gun", hexc("#33383e"), .42, .75, grime=.25, scale=6, micro=.05); EDGE = _craft.paint("edge", hexc("#dfe3e6"), .25, 1., grime=.1, micro=.02); ARCM = _craft.paint("arcm", hexc("#8e959b"), .42, .9, grime=.05, scale=3, micro=.01); RED = _craft.paint("redp", hexc("#1d62b5"), .34, 0., coat=.4, grime=.25, scale=5, micro=.04); STEEL = mat("steel", hexc("#aeb4b9"), .22, 1.); BLK = mat("blk", (.02, .021, .024), .55); WHT = mat("wht", (.86, .86, .82), .6)
ZA, HA, WA = 1.74, .12, .12; HUB = empty("hub"); bm = bmesh.new(); lathe(bm, [(.52, -.1), (.52, .05), (.49, .08), (.30, .11), (.27, .16), (.27, 1.32), (.25, 1.36)], 64); ob_from("post", bm, GUN, True); bm = bmesh.new(); [cyl(bm, (math.cos(a) * .42, math.sin(a) * .42, .07), (math.cos(a) * .42, math.sin(a) * .42, .12), .035, seg_=6) for a in np.arange(6) * TAU / 6]; ob_from("pbolt", bm, STEEL, True)
bm = bmesh.new(); lathe(bm, [(.24, 1.38), (.33, 1.40), (.34, 1.44), (.34, 2.04), (.31, 2.09), (.12, 2.10), (.10, 2.15), (.02, 2.16)], 64, 0); [box(bm, (.325, -.012, 1.46), (.352, .012, 1.59), .004, 1, Matrix.Rotation(i * TAU / 24, 4, "Z")) for i in range(24)]; ob_from("motor", bm, [RED, GUN], True, HUB)
X0, X1 = -3.05, 3.05; bm = bmesh.new()                          # 鋁擠型手臂：上下左右有溝
for lo, hi in (((X0, -WA, ZA - HA), (X1, -WA + .07, ZA + HA)), ((X0, WA - .07, ZA - HA), (X1, WA, ZA + HA)), ((X0, -.035, ZA - HA), (X1, .035, ZA + HA)), ((X0 + .002, -WA + .02, ZA - .05), (X1 - .002, WA - .02, ZA + .05))): box(bm, lo, hi, .008, 0)
o = ob_from("arm", bm, ALU, False, HUB); bm = bmesh.new(); [box(bm, (x - .012, -WA - .012, ZA - HA - .012), (x + .012, WA + .012, ZA + HA + .012), .008) for x in (X0, X1)]; ob_from("caps", bm, BLK, False, HUB)
def bolt(bm, c, ax, r=.022, h=.018): c = Vector(c); ax = Vector(ax); cyl(bm, c, c + ax * h, r, seg_=6)
def arcplate(bm, r0, r1, a0, a1, x0, x1, n=60):
    pt = lambda r, a, x: bm.verts.new((x, -r * math.cos(a), r * math.sin(a))); pv = None
    for i in range(n + 1):
        a = lerp(a0, a1, i / n); q = [pt(r0, a, x0), pt(r1, a, x0), pt(r1, a, x1), pt(r0, a, x1)]
        if pv:
            for j in range(4): bm.faces.new((pv[j], pv[(j + 1) % 4], q[(j + 1) % 4], q[j]))
        else: bm.faces.new(q[::-1])
        pv = q
    bm.faces.new(pv)
RIG = []
for i, r in enumerate(RM):                                      # 尖端在 (r, 0, 0)；弧形量角板以尖端為圓心
    x = r * S; bk = -.155; bm = bmesh.new(); box(bm, (x + bk - .06, -.31, ZA - .19), (x + bk + .06, .31, ZA + .19), .018); o = ob_from(f"block{i}", bm, GUN, False, HUB); bm = bmesh.new(); [bolt(bm, (x + bk + .06, sy * .24, ZA + sz * .13), (1, 0, 0)) for sy in (-1, 1) for sz in (-1, 1)]; ob_from(f"bb{i}", bm, STEEL, True, HUB)
    rg = empty(f"rig{i}", HUB, (x, 0, VT)); bm = bmesh.new(); [cyl(bm, (bk, sy * .20, 1.10), (bk, sy * .20, 2.02), .026) for sy in (-1, 1)]; ob_from(f"rods{i}", bm, STEEL, True, rg)
    bm = bmesh.new(); box(bm, (bk - .045, -.27, 1.07), (bk + .045, .27, 1.19), .014); box(bm, (bk - .045, -.26, 1.97), (bk + .045, .26, 2.04), .014); arcplate(bm, .985, 1.12, math.radians(42), math.radians(138), bk - .022, bk + .022); ob_from(f"arc{i}", bm, _craft.paint(f"arcp{i}", hexc("#e8e6df"), .4, 0., grime=.2, micro=.03) if i == 0 else ARCM, False, rg)
    if i == 0:                                                  # 刻度，每 5 度
        bm = bmesh.new()
        for d in range(45, 136, 5): a = math.radians(d); L_ = .055 if d % 15 == 0 else .03; box(bm, (bk + .0215, -.004, 1.112 - L_), (bk + .0245, .004, 1.112), 0, 0, Matrix.Rotation(math.pi / 2 - a, 4, "X"))
        ob_from("ticks", bm, BLK, False, rg)
    ca = empty(f"car{i}", rg); bm = bmesh.new(); box(bm, (bk - .05, -.095, .955), (bk + .055, .095, 1.15), .016, 0); box(bm, (bk + .04, -.045, .85), (.052, .045, 1.02), .012, 0); cyl(bm, (bk + .06, 0, .85), (.050, 0, .85), .052, mi=0, seg_=40); cyl(bm, (.048, 0, .85), (.060, 0, .85), .036, mi=1, seg_=36); cyl(bm, (.0595, 0, .85), (.0606, 0, .85), .021, mi=2, seg_=6); [cyl(bm, (.050, y_, .965), (.060, y_, .965), .011, mi=1, seg_=6) for y_ in (-.024, .024)]; cyl(bm, (bk + .05, 0, 1.085), (bk + .13, 0, 1.085), .045, mi=2); ob_from(f"carm{i}", bm, [RED, STEEL, BLK], True, ca)
    pv = empty(f"pv{i}", rg); bm = bmesh.new(); cyl(bm, (0, 0, -.46), (0, 0, .06), .017); lathe(bm, [(.030, -.052), (.058, -.054), (.062, -.058), (.062, -.074), (.058, -.078), (.018, -.078)], 48); ob_from(f"rod{i}", bm, STEEL, True, pv)
    ch = empty(f"ch{i}", pv); bm = bmesh.new(); CZ = .55; lathe(bm, [(r_, .3 + (z_ - .3) * (CZ if z_ > .33 else .8)) for r_, z_ in [(.0505, .300), (.056, .3005), (.0605, .303), (.064, .308), (.0675, .318), (.0695, .330), (.0700, .345), (.0700, .415), (.0690, .419), (.0690, .424), (.0705, .427)] + [(.0712 + .0001 * (k % 2), .430 + k * .0045) for k in range(25)] + [(.0705, .545), (.0690, .548), (.0690, .553), (.0700, .557), (.0700, .580), (.0690, .588), (.0660, .596), (.0610, .604), (.0560, .609), (.0300, .611)]], 120, 0, lambda a, z: (.030 * max(math.sin(30 * a + 400 * z), math.sin(30 * a - 400 * z)) if .373 < z < .430 else 0.)); [box(bm, (.0480, -.0042, .329), (.0702, .0042, .360), 0, 1, Matrix.Rotation(k * TAU / 3 + .5, 4, "Z")) for k in range(3)]; ob_from(f"collet{i}", bm, [BRASS, BLK], True, ch); stick(f"stick{i}", .455, CM[i], True, ch)
    # 彈簧：單位長度 1，z 往下
    sm = bpy.data.materials.new(f"spr{i}"); sm.use_nodes = True; sb = next(n for n in sm.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); sb.inputs["Base Color"].default_value = (*hexc("#c9ced2"), 1); sb.inputs["Metallic"].default_value = 1.; sb.inputs["Roughness"].default_value = .25; sb.inputs["Emission Color"].default_value = (*hexc("#ff5200"), 1)
    SQ = 14; nt_, sg_, wr = 6.5, 260, .0095; me = bpy.data.meshes.new(f"spring{i}"); me.from_pydata([(0, 0, 0)] * (sg_ * SQ), [], [(a * SQ + b, a * SQ + (b + 1) % SQ, a * SQ + SQ + (b + 1) % SQ, a * SQ + SQ + b) for a in range(sg_ - 1) for b in range(SQ)]); me.materials.append(sm); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); so = bpy.data.objects.new(f"spring{i}", me); C_W.objects.link(so); so.parent = pv; RIG.append(dict(rg=rg, ca=ca, pv=pv, ch=ch, so=so, sb=sb))
_a = np.linspace(0, 1, 260); _th = _a * TAU * 10.5; _q = np.arange(SQ) * TAU / SQ; _az = np.interp(_a, (0, .11, .89, 1), (.0, .05, .95, 1.))      # 兩端併圈
def spring(i, z0, z1):
    R0, wr = .046, .0095; c = np.c_[R0 * np.cos(_th), R0 * np.sin(_th), z0 + (z1 - z0) * _az]; n = np.c_[np.cos(_th), np.sin(_th), 0 * _th]; V = c[:, None] + wr * (np.cos(_q)[None, :, None] * n[:, None] + np.sin(_q)[None, :, None] * np.array((0, 0, 1.))); me = RIG[i]["so"].data; me.vertices.foreach_set("co", V.astype(np.float32).ravel()); me.update()
# 板擦（手臂另一側）
ER = empty("eraserrig", HUB); bm = bmesh.new(); box(bm, (-3.0, -.17, .19), (-.56, .17, .34), .03, 0, None, 3); [box(bm, (-3.03 + k * .1545, -.165, 0), (-3.03 + k * .1545 + .144, .165, .20), .014, 1) for k in range(16)]; [cyl(bm, (x, 0, .33), (x, 0, 2.06), .028, mi=2) for x in (-2.5, -1.1)]; [box(bm, (x - .09, -.09, .335), (x + .09, .09, .40), .012, 3) for x in (-2.5, -1.1)]; ob_from("eraserbar", bm, [M["erw"], FELT, STEEL, GUN], True, ER); bm = bmesh.new(); [box(bm, (x - .10, -.19, ZA - .19), (x + .10, .19, ZA + .19), .018) for x in (-2.5, -1.1)]; ob_from("eblock", bm, GUN, False, HUB)
# ============================================================ 痕跡：每一趟先算好「板上每個角度什麼時候被畫到、多用力」
NREF = float(np.percentile(RA["N"][1400:][RA["N"][1400:] > .05], 60))
def track(r, om, rm, ph0, t0=0., t1=9.):
    k = (r["t"] >= t0) & (r["t"] < t1); t, x, N = r["t"][k], r["x"][k], r["N"][k]; a = ph0 + om * t - x / rm; on = N > .05; p = np.clip(N / NREF, .0, 1.) ** .4; pr = np.zeros(NB, np.float32); ton = np.full(NB, 1e9)
    b = np.floor(a / TAU * NB).astype(int); last = None
    for j in range(len(b)):
        if not on[j]: last = None; continue
        lo = b[j] if last is None else last
        for q in range(min(lo, b[j]), max(lo, b[j]) + 1):
            if pr[q % NB] < p[j]: pr[q % NB] = p[j]
            if ton[q % NB] > t[j]: ton[q % NB] = t[j]
        last = b[j]
    ker = np.exp(-(np.arange(-12, 13) / 3.5) ** 2 / 2); ker /= ker.sum(); pr = np.convolve(np.r_[pr[-12:], pr, pr[:12]], ker, "valid").astype(np.float32); tt = ton.copy()
    for s_ in range(-3, 4): tt = np.minimum(tt, np.roll(ton, s_))
    return pr, tt
PHB, PHC, PHE = -1.75, -1.35, 2.2; TRK = dict(A=track(RA, OM, RM[0], PHA - OM * TL), B=track(RB, OM, RM[0], PHB), C=track(RA, OM, RM[0], PHC - OM * LAND[0]), E=[track(q, OM, r, PHE, 0, TAU / OM + .02 - .0) for q, r in zip(RE, RM)])
_ang = np.arange(NB) / NB * TAU
def marks(sg, tp, wipe=None, fade=0.):
    BUF[:, :, 3] = 0
    if sg in "ABC": pr, tt = TRK[sg]; BUF[0, :, 3] = pr * (tt <= tp)
    elif sg in "EGF":
        for i, (pr, tt) in enumerate(TRK["E"]): BUF[i, :, 3] = pr * (tt <= tp)
        if wipe is not None:                                     # wipe=(板擦起點角, 已經擦過的角度)
            d = (_ang - wipe[0]) % TAU; k = np.clip((wipe[1] - d) / .05, 0, 1); BUF[:, :, 3] *= (1 - k * (1 - .10 * (1 - fade)))[None]
            if tp > 50: pr, tt = TRK["A"]; BUF[0, :, 3] = np.maximum(BUF[0, :, 3], pr * (tt <= tp - 100))
    IMG.pixels.foreach_set(BUF.ravel()); IMG.update()
# ---------- 量尺：最外圈、最內圈各挑一個最接近平均的空白，標實際長度 ----------
BARS = []; WB = mat("wbar", (1., 1., .97), .6, emit=.55)
def ruler(i, a_mid, side):
    pr = TRK["E"][i][0]; on = pr > .12; e = np.flatnonzero(np.diff(on.astype(int))); r = RM[i] * S; best = None
    for j in e:
        if on[j] and not on[(j + 1) % NB]:
            k = next((q for q in e if q > j and on[(q + 1) % NB]), None)
            if k is None: continue
            a0, a1 = j / NB * TAU, k / NB * TAU; mm = (a1 - a0) * RM[i] * 1e3; am = (a0 + a1) / 2; d = abs((am - a_mid + math.pi) % TAU - math.pi)
            if d < .16 * 2.8 / r and (best is None or abs(mm - STATS["rings"][i]["gap_mm"]) < abs(best[2] - STATS["rings"][i]["gap_mm"])): best = (a0, a1, mm)
    a0, a1, mm = best; rr = r + side * (.105 if side > 0 else .125); bm = bmesh.new(); n = 12; z0, z1 = .004, .012
    for q in range(n):
        u, v = lerp(a0, a1, q / n), lerp(a0, a1, (q + 1) / n); cyl(bm, (rr * math.cos(u), rr * math.sin(u), .010), (rr * math.cos(v), rr * math.sin(v), .010), .0085, seg_=8)
    for a in (a0, a1): cyl(bm, ((rr - .045) * math.cos(a), (rr - .045) * math.sin(a), .010), ((rr + .045) * math.cos(a), (rr + .045) * math.sin(a), .010), .0085, seg_=8)
    BARS.append(ob_from(f"bar{i}", bm, WB)); am = (a0 + a1) / 2; cu = bpy.data.curves.new(f"mm{i}", "FONT"); cu.body = f"{mm:.0f} mm"; cu.size = .125 if side > 0 else .16; cu.extrude = .003; cu.offset = .004; cu.align_x = "CENTER"; cu.align_y = "TOP" if side > 0 else "BOTTOM"; cu.materials.append(WB); o = bpy.data.objects.new(f"mm{i}", cu); C_W.objects.link(o); rt = r + (.158 if side > 0 else -.185); o.location = (rt * math.cos(am), rt * math.sin(am), .010); o.rotation_euler = (0, 0, am + math.pi / 2); BARS.append(o); return round(mm, 1)
print("RULER", ruler(0, -1.21, 1), ruler(5, -1.21, -1))
# ---------- 粉末 ----------
NG = 80; EV = [j / cs.OUT for j in np.flatnonzero(np.diff((RA["N"] > .05).astype(int)) < 0) if LAND[0] - .05 < j / cs.OUT < LAND[0] + .5]; EV = [e for i, e in enumerate(EV) if i == 0 or e - EV[i - 1] > .010 * SK]; rn = np.random.default_rng(4); GR = []
for e in EV:
    x = samp(RA, "x", e) * S
    for j in range(NG): GR.append((e, OM * RM[0] * S * e - x, rn.uniform(.35, 1.) * 4.2 * rn.choice((1, 1, -.35)), rn.normal(0, .9), rn.uniform(.6, 3.4), .0006 + .0026 * rn.random() ** 3))
GR = np.array(GR); bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.); bv = np.array([v.co[:] for v in bm.verts]); bf = [[v.index for v in f.verts] for f in bm.faces]; bm.free(); bv = bv * rn.uniform(.7, 1.2, (len(bv), 1)); me = bpy.data.meshes.new("dust"); me.from_pydata([(0, 0, 0)] * (len(bv) * len(GR)), [], [[q + len(bv) * g for q in f] for g in range(len(GR)) for f in bf]); me.materials.append(CM[0]); DUST = bpy.data.objects.new("dust", me); C_W.objects.link(DUST)
def dust(t, ph0):
    d = t - GR[:, 0]; al = d > 0; g = 98.1; z0 = .01; tl = (GR[:, 4] + np.sqrt(GR[:, 4] ** 2 + 2 * g * z0)) / g; dd = np.minimum(np.maximum(d, 0), tl); s = GR[:, 1] + GR[:, 2] * dd; z = np.maximum(z0 + GR[:, 4] * dd - g / 2 * dd ** 2, GR[:, 5] * .7); a = ph0 + s / (RM[0] * S); r = RM[0] * S + .012 + GR[:, 3] * dd * .6; c = np.c_[r * np.cos(a), r * np.sin(a), z]; V = c[:, None] + bv[None] * (GR[:, 5] * al)[:, None, None]; me = DUST.data; me.vertices.foreach_set("co", V.astype(np.float32).ravel()); me.update()
# ============================================================ 光
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (*hexc("#a9bed6"), 1); bg.inputs[1].default_value = P.get("amb", .8)
WN, WL = w.node_tree.nodes, w.node_tree.links; tc_ = WN.new("ShaderNodeTexCoord"); sx = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc_.outputs["Generated"], sx.inputs[0])      # 房間把天空擋住了，這張只給金屬反射：上亮下暗＋幾條直立燈帶
def wm(op, *a):
    n = WN.new("ShaderNodeMath"); n.operation = op
    for k, v in enumerate(a): (WL.new(v, n.inputs[k]) if hasattr(v, "links") else setattr(n.inputs[k], "default_value", v))
    return n.outputs[0]
az = wm("ARCTAN2", sx.outputs[1], sx.outputs[0]); band = wm("POWER", wm("ADD", wm("MULTIPLY", wm("SINE", wm("MULTIPLY", az, 5.)), .5), .5), 3.); up = wm("ADD", wm("MULTIPLY", sx.outputs[2], .55), .45); val = wm("ADD", .16, wm("ADD", wm("MULTIPLY", wm("MAXIMUM", up, 0.), .75), wm("MULTIPLY", band, 1.5))); cx = WN.new("ShaderNodeMix"); cx.data_type = "RGBA"; cx.inputs["Factor"].default_value = 1.; cx.blend_type = "MULTIPLY"; k_ = [q for q in cx.inputs if q.type == "RGBA"]; k_[0].default_value = (*hexc("#c3cbd8"), 1); WL.new(val, k_[1]); WL.new(next(q for q in cx.outputs if q.type == "RGBA"), bg.inputs[0])
def area(n, loc, tgt, e, size, col, sy=None):
    l = bpy.data.lights.new(n, "AREA"); l.energy = e; l.color = col; l.size = size
    if sy: l.shape = "RECTANGLE"; l.size_y = sy
    o = bpy.data.objects.new(n, l); sc.collection.objects.link(o); o.location = loc; o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 5.2); sun.angle = .05; sun.color = (1, .86, .66); so_ = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so_); so_.rotation_euler = Vector((.72, -.42, -.80)).to_track_quat("-Z", "Y").to_euler()
area("window", (-9, 7, 9), (0, 0, 0), P.get("win", 1700), 6, (.82, .90, 1.), 4); area("fill", (7, -9, 7), (0, 0, 0), P.get("fill", 600), 6, (1, .93, .84))
bm = bmesh.new(); D = Vector((.72, -.42, -.80)).normalized(); Q = D.to_track_quat("-Z", "Y").to_matrix().to_4x4(); G_ = Matrix.Translation(-D * 22) @ Q                      # 窗框影子（鏡頭看不到的擋板）
for x in np.arange(-9, 9.1, 3.0): box(bm, (x - .22, -12, -.05), (x + .22, 12, .05), 0, 0, G_)
for y in np.arange(-10, 10.1, 4.0): box(bm, (-12, y - .20, -.05), (12, y + .20, .05), 0, 0, G_)
o = ob_from("gobo", bm, BLK); o.visible_camera = False; o.visible_glossy = False; o.visible_diffuse = False
kl = area("key", (0, 0, 5), (0, 0, 0), 1, .8, (1, .95, .88)); kl.data.use_shadow = True
# ============================================================ 每一格
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 200
WIDE = np.array((.0, -5.6, 13.0, 0, .12, .1, 41.)); 
def arml(p, ph): x, y, z = p; c, s = math.cos(ph), math.sin(ph); return np.array((x * c - y * s, x * s + y * c, z))
R0_ = RM[0] * S
def view(U, sg, ph):
    if sg in "AF":
        k = s01((U - .85) / 1.25) if sg == "A" else 1 - s01((U - W1 + .06) / .92); q = (U / 2.) if sg == "A" else -(UF - U) / 2.; n_ = np.r_[arml((R0_ + 1.45 - .12 * q, -2.25, 1.22 + .10 * q), ph), arml((R0_ - .02, -.26, .33), ph), 51.]; return n_ + (WIDE - n_) * k, None, lerp(5., 16., k)
    if sg == "B":
        u = (U - UA) / (UB - UA); k = s01((u - .55) / .45); p = arml((R0_ + 2.85 + .1 * k, .75 - .75 * k, 1.75 + .25 * k), ph); g = arml((R0_ - .02, -.06 - .42 * k, .48 - .08 * k), ph); return np.r_[p, g, 43.], None, 5.6
    if sg == "C":
        u = (U - UB) / (UC - UB); p = arml((R0_ + 2.2, .34 - .14 * u, .74 - .05 * u), ph); g = arml((R0_, -.150, .325), ph); return np.r_[p, g, 70. - 5 * s01((U - UB - 3.4) / 1.2)], None, 6.3
    if sg == "E": u = (U - UC) / (UE - UC); return np.array((0., -.9 - .05 * u, 16.0 - .3 * u, 0, .02, 0, 48.)), None, 16.
    u = (U - UE) / (UF0 - UE); a = -1.25 + .10 * u; c = np.array((math.cos(a), math.sin(a))); t_ = np.array((-c[1], c[0])); p = c * 3.9 + t_ * (.15 - .3 * u); g = c * 1.86; return np.array((p[0], p[1], 3.15 - .1 * u, g[0], g[1], 0, 43.)), None, 9.
LIFT = .28
INNER = [o for o in C_W.objects if o.type == "MESH" and o.name[-1] in "12345" and o.name.startswith(("rods", "arc", "carm", "rod", "collet", "stick", "spring", "block", "bb"))]
TEXN = bpy.data.materials["board"].node_tree.nodes["MARKS"]
def pose(i, x, z, beta, lift, force):
    q = RIG[i]; b = math.radians(beta); pre = SIM["N0"] / (SIM["ka"] * math.sin(b) ** 2 + SIM["kb"] * math.cos(b) ** 2) * S if lift < 1e-6 else 0
    q["rg"].location.z = VT + lift - pre; q["ca"].rotation_euler = (math.pi / 2 - b, 0, 0)     # 局部 +Z 轉到 (−cosβ, sinβ)
    pv = np.array((-L0 * math.cos(b), L0 * math.sin(b))); tip = np.array((-x * S, z * S + pre)); d = pv - tip; L_ = float(np.hypot(*d)); th = math.atan2(-d[0], d[1]); q["pv"].location = (0, pv[0], pv[1]); q["pv"].rotation_euler = (th, 0, 0); q["ch"].location = (0, 0, -L_ - .048); spring(i, -.078, .432 - L_); fk = min(1., force); sb_ = q["sb"].inputs; sb_["Emission Strength"].default_value = P.get("glow", .45) * fk; sb_["Metallic"].default_value = 1 - fk; sb_["Base Color"].default_value = (*[lerp(a, b_, fk) for a, b_ in zip(hexc("#c9ced2"), (1., .17, .0))], 1)
def goto(fr):
    U = min((fr - 1) / FPS, UF - 1 / FPS); sg = seg(U); hero = None; lifts = [LIFT] * 6; el = .30; wipe = None; tp = 0; fade = 0
    if sg == "A": tp = tA(U); ph = PHA + OM * (tp - TL); hero = (RA, tp); lifts[0] = 0
    elif sg == "B": tp = (U - UA) / 6. + .30; ph = PHB + OM * tp; hero = (RB, tp); lifts[0] = 0
    elif sg == "C": tp = float(np.interp(U, *zip(*CK_T))); ph = PHC + OM * (tp - LAND[0]); hero = (RA, tp); lifts[0] = 0
    elif sg == "E": tp = U - ELAND; ph = PHE + OM * tp
    elif sg == "G": tp = 40.; ph = -1.2 + math.pi / 2
    else:
        ph = phF(U); tp = 40. if U < ULAND else 100 + (U - ULAND) * SLOW; hero = (RA, (U - ULAND) * SLOW) if U >= ULAND else None; lifts[0] = LIFT * (1 - s01((U - ULAND + .22) / .22)) if U < ULAND else 0; el = .30 * (1 - s01((U - UF0 + .05) / .16)) + .30 * s01((U - W1) / .22)
        wipe = (phF(W0) + math.pi, max(0., ph - phF(W0)) if U > W0 else 0.) ; wipe = (wipe[0], min(wipe[1], TAU * 1.02)); fade = s01((U - W1 + .5) / .8)
    HUB.rotation_euler = (0, 0, ph); ER.location.z = el
    for i in range(6):
        b = BETA; x = z = 0; f = 0.
        if sg == "E":
            TE = TAU / OM; lifts[i] = LIFT * .6 * (1 - s01((tp + .2) / .2)) if tp < 0 else LIFT * s01((tp - TE - .02) / .25)
            if 0 <= tp < TE + .02: x, z = samp(RE[i], "x", tp), samp(RE[i], "z", tp)
        elif i == 0 and hero:
            r, t = hero; x, z = samp(r, "x", t), samp(r, "z", t); b = betaB(t) if sg == "B" else BETA
            if sg in "BC": bb = math.radians(b); f = max(0., min(1., x / XPK)) ** 1.5 * s01((90 - b) / 20)
        pose(i, x, z, b, lifts[i], f)
    for o in INNER: o.hide_render = sg in "BC"
    marks(sg, tp, wipe, fade);
    for o in BARS: o.hide_render = sg != "G" or U < UE + .25
    DUST.hide_render = sg != "C"
    if sg == "C": dust(tp, PHC - OM * LAND[0])
    v, _, fs = view(U, sg, ph); p, g = Vector(v[:3]), Vector(v[3:6]); cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = float(v[6]); cam.data.clip_start = .3; cam.data.dof.use_dof = True; fp = Vector(arml((R0_, 0, .10), ph)) if sg in "BC" or (sg in "AF" and fs < 15) else g; fw = (g - p).normalized(); cam.data.dof.focus_distance = max(.3, (fp - p).dot(fw)); cam.data.dof.aperture_fstop = fs
    near = sg in "BC" or (sg in "AF" and fs < 15.9); kl.data.energy = max(.001, P.get("key", 45) * (1 if sg in "BC" else (16 - fs) / 11.))
    if near: kp = Vector(arml((R0_ + 1.4, 1.9, 2.0), ph)); kl.location = kp; kl.rotation_euler = (Vector(arml((R0_, 0, .3), ph)) - kp).to_track_quat("-Z", "Y").to_euler()
    return sg, round(tp, 4)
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
try: sc.view_settings.view_transform = P.get("vt", "Khronos PBR Neutral"); sc.view_settings.look = P.get("look", "None")
except TypeError: pass
sc.view_settings.exposure = P.get("exposure", .18); r.use_motion_blur = False
try:
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng; ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor"); rl = ng.nodes.new("CompositorNodeRLayers"); hs = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput"); hs.inputs["Saturation"].default_value = P.get("sat", 1.12)
    for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.6), ("Strength", .2), ("Size", .5)): gl.inputs[k_].default_value = v_
    ng.links.new(rl.outputs["Image"], hs.inputs["Image"]); ng.links.new(hs.outputs[0], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], go_.inputs[0]); r.use_compositing = True
except Exception as ex: print("COMP 失敗", ex)
sc.frame_start, sc.frame_end = 1, OUT_END; r.image_settings.file_format = "PNG"; print("BUILD sec", round(time.time() - T00, 1))
if P.get("anim"):
    import _smooth
    F0, F1 = P.get("frames", [1, OUT_END])
    for i, t in _smooth.out_times(F0, F1, FPS, P.get("out_fps", FPS)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path): continue
        goto(t); r.filepath = path; bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [1]):
        t_ = time.time(); q = goto(fr); t2 = time.time(); r.filepath = os.path.join(OUT, f"prev_{int(round(fr * 10)):05d}.png"); bpy.ops.render.render(write_still=True); print("RENDER", fr, q, "state", round(t2 - t_, 2), "render", round(time.time() - t2, 2), flush=True)
if os.environ.get("FRAMING"):          # framing_check.py 用 frame_set 換格
    _busy = [False]
    def _on(scene, *a):
        if not _busy[0]: goto(scene.frame_current)
    bpy.app.handlers.frame_change_post.append(_on); bpy.app.handlers.render_init.append(lambda *a: _busy.__setitem__(0, True))
    for h_ in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel): h_.append(lambda *a: _busy.__setitem__(0, False))
print("DONE")
