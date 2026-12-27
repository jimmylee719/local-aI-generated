"""兩顆一樣的鉛彈正面對撞，三種速度、三種結果（Wrecktonic，2026-12-27）。
- **只改速度**：每顆 14×26 mm、39 g 的純鉛圓頭彈，每一邊 50／150／450 m/s（112／336／1,007 mph），完全對正。
- **形狀是模擬算的**：`_bullet_sim.py`（軸對稱 MPM，鉛的 Steinberg–Guinan 強度）先算好存成 data_bullet_clash.npz，
  外皮和剖面格子都是跟著材料走的追蹤點，所以紋理、切面上的格線會照鉛真正流動的方向變形。
  50 → 26 mm 縮成 17.9 mm 後彈開；150 → 壓成 56 mm 寬的薄餅；450 → 整片攤開噴走。
- 450 的薄片邊緣怎麼裂成手指和液滴：模擬只到「90–98% 質量在哪個半徑」，圓周方向的手指、液滴大小是照水花的樣子加的（示意）。
- 左彈銀色、右彈銅色只為了分得出誰是誰。每條跑道各自的慢動作（時鐘是物理微秒）。
- 468 格：三對一起衝 → 50 彈開 → 150 切開看流動、合起來看餅 → 450 噴開 → 三個結果 → 同時倒帶接回第 1 格。
用法：Blender -b --factory-startup -noaudio -P world_phys_bullet_clash.py -- params.json outdir　（1 單位 = 1 公分）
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
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
def s01(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def ss(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)
def lerp(a, b, t): return a + (b - a) * t

# ============================================================ 模擬資料（mm、µs → 公分）
D = np.load(os.path.join(HERE, "data_bullet_clash.npz")); NI, NJ, NO = [int(v) for v in D["dims"]]
TR = [D[f"tr{i}"].astype(np.float32) / 1000 for i in (1, 2, 3)]; TT = [D[f"t{i}"] for i in (1, 2, 3)]; RQ = [D[f"rq{i}"] / 10 for i in (1, 2, 3)]
VZ = [float(D[f"vz{i}"]) for i in (1, 2, 3)]; VEL = [50., 150., 450.]; TR0 = D["tr0"] / 10; BL, BR = 2.6, .7
def state(i, t):
    """第 i 條跑道、接觸後 t µs：追蹤點 (r, z) 公分；t<0 是還沒碰到。"""
    if t <= 0: return TR0 + np.array([0, -VEL[i] * t * 1e-4], np.float32)
    f = min(t / TT[i][1], len(TT[i]) - 1.001); k = int(f); X = TR[i][k] * (1 - (f - k)) + TR[i][k + 1] * (f - k); q = s01(t / (TT[i][1] * 3)); X = X - np.array([0, .03 * q], np.float32)      # 模擬開始時離對稱面 0.3 mm
    if t > TT[i][-1]: X = X + np.array([0, VZ[i] * (t - TT[i][-1]) * 1e-4], np.float32)
    return X
_l1 = TR[0][-1][NI * NJ:]; _l2 = TR[1][-1][NI * NJ:]
STATS.update(v_ms=VEL, v_mph=[round(v * 2.23694) for v in VEL], bullet_g=39.0, bullet_mm=[14, 26], short_after_mm=round(float(np.ptp(_l1[:, 1])) * 10, 1), rebound_ms=round(VZ[0], 1), disc_mm=round(float(_l2[:, 0].max()) * 20), disc_times_wider=round(float(_l2[:, 0].max()) / BR, 1), disc_thick_mm=round(float(np.ptp(_l2[_l2[:, 0] < 1][:, 1])) * 10, 1),
             energy_times=[1, 9, 81], pressure_vs_strength=[round(11340 * v * v / 100e6, 1) for v in VEL])
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
UR, UEND = 17.3, (OUT_END - 1) / FPS
# 影片秒 → 每條跑道的物理微秒（接觸＝0）
CLK = [[(0, -400), (1.9, 0), (3.3, 230), (4.1, 520), (5.0, 2300), (6.5, 4200), (UR, 5200)],
       [(0, -185), (1.9, -95), (5.0, -40), (5.75, 0), (7.0, 95), (8.3, 215), (9.2, 330), (UR, 420)],
       [(0, -62), (1.9, -36), (8.8, -17), (9.95, 0), (10.9, 11), (12.2, 25), (13.8, 40), (15.2, 52), (UR, 60)]]
def clock(i, U):
    if U <= UR: return float(pchip([a for a, _ in CLK[i]], [[b] for _, b in CLK[i]], U)[0])
    k = (U - UR) / (UEND - UR); a, z = CLK[i][-1][1], CLK[i][0][1]; v0 = (CLK[i][1][1] - z) / CLK[i][1][0]      # 倒帶：三條同時倒回接觸瞬間，再退回起點；最後的速度接第 1 格
    return float(pchip([0, .5, 1], [[a], [0], [z]], s01(k) * .9 + k * .1)[0])
STATS["contact_U"] = [round(next(u for u in np.arange(0, UR, .01) if clock(i, u) >= 0), 2) for i in range(3)]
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
    for f in {f for v in vs for f in v.link_faces}: f.material_index = miM = {}
import _craft
LZ = [6.5, 0.0, -9.4]; LCOL = ["#2fa8e0", "#f2a51a", "#e8402c"]
# ============================================================ 材質
def nodes(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; N_, L = m.node_tree.nodes, m.node_tree.links; return m, N_, L, next(n for n in N_ if n.type == "BSDF_PRINCIPLED")
def kit(N_, L):
    def mt(op, a, b_=0.0, cl=False):
        x = N_.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
        for i, v in enumerate((a, b_)): (L.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
        return x.outputs[0]
    def mix(f, A, B, mode="MIX"):
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode; (L.new(f, x.inputs["Factor"]) if hasattr(f, "links") else setattr(x.inputs["Factor"], "default_value", f)); S_ = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S_, (A, B)): (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    def mr(f, a, z, lo, hi):
        r_ = N_.new("ShaderNodeMapRange"); L.new(f, r_.inputs["Value"]); [setattr(r_.inputs[k_], "default_value", v_) for k_, v_ in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi))]; return r_.outputs[0]
    def nz(v, s, st=(1, 1, 1), d=5, rg=.55):
        mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = st; L.new(v, mp.inputs[0]); n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = s; n.inputs["Detail"].default_value = d; n.inputs["Roughness"].default_value = rg; L.new(mp.outputs[0], n.inputs["Vector"]); return n.outputs["Fac"]
    return mt, mix, mr, nz
def metal(name, col, dark_, rough):
    """彈身金屬：紋理用材料座標 rest（跟著鉛一起被拉開）；wet＝噴開後變得像液面一樣亮。"""
    m, N_, L, b = nodes(name); mt, mix, mr, nz = kit(N_, L); a = N_.new("ShaderNodeAttribute"); a.attribute_name = "rest"; w = N_.new("ShaderNodeAttribute"); w.attribute_name = "wet"; g = N_.new("ShaderNodeAttribute"); g.attribute_name = "groove"
    v = a.outputs["Vector"]; big, fine = nz(v, 1.6, d=6), nz(v, 9, (1, 1, .12), 4); dry = mt("SUBTRACT", 1.0, w.outputs["Fac"])
    c = mix(mt("MULTIPLY", mr(big, .42, .66, 0, .55), dry), hexc(col), hexc(dark_)); c = mix(mt("MULTIPLY", g.outputs["Fac"], .75), c, tuple(q * .22 for q in hexc(dark_))); L.new(c, b.inputs["Base Color"]); b.inputs["Metallic"].default_value = 1.0
    L.new(mix(w.outputs["Fac"], mix(mr(fine, .3, .7, 0, 1), (rough,) * 3, (rough + .16,) * 3), (P.get("wetr", .13),) * 3), b.inputs["Roughness"])
    bp = N_.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = .02; L.new(mt("MULTIPLY", dry, .13), bp.inputs["Strength"]); L.new(fine, bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"]); return m
MET = [metal("lead", "#b4bcc6", "#6d7681", .26), metal("copper", "#e08a52", "#8f4320", .24)]
def capmat(name, col, line):
    """切面：亮橘底＋跟著材料變形的格線。"""
    m, N_, L, b = nodes(name); mt, mix, mr, nz = kit(N_, L); uv = N_.new("ShaderNodeUVMap"); sp = N_.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs[0], sp.inputs[0])
    gl = lambda c, p_, w_: mt("LESS_THAN", mt("ABSOLUTE", mt("SUBTRACT", mt("FRACT", mt("ADD", mt("DIVIDE", c, p_), .5)), .5)), w_ / p_)
    grid = mt("MAXIMUM", gl(sp.outputs["X"], .175, .013), gl(sp.outputs["Y"], .2, .015)); c = mix(grid, mix(mr(nz(uv.outputs[0], 7, (1, 4, 1), 6), .3, .7, 0, .5), hexc(col), tuple(.55 * q for q in hexc(col))), hexc(line)); L.new(c, b.inputs["Base Color"]); L.new(c, b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = P.get("cap", .10); b.inputs["Metallic"].default_value = .0; b.inputs["Specular IOR Level"].default_value = .25; tc = N_.new("ShaderNodeTexCoord"); L.new(mr(nz(tc.outputs["Object"], 5, (1, 1, 7), 5), .3, .7, .50, .72), b.inputs["Roughness"]); return m
CAPM = [capmat("cap_l", "#a3adb6", "#1c232a"), capmat("cap_r", "#d4591a", "#3a1200")]
# ============================================================ 子彈：每格重算的旋轉面＋兩片切面
MS = 170                                                   # 沿外皮的點數（每格重新均分）
OZ = TR0[NI * NJ:]; OS = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(OZ, axis=0).T))]); OSN = OS / OS[-1]
CAPF = np.array([(i * NJ + j, (i + 1) * NJ + j, (i + 1) * NJ + j + 1, i * NJ + j + 1) for i in range(NI - 1) for j in range(NJ - 1)])
rng = np.random.default_rng(11)
NF = 32
def _fin(seed):
    g_ = np.random.default_rng(seed); return np.sort((np.arange(NF) + g_.uniform(-.45, .45, NF)) * 2 * np.pi / NF + g_.uniform(0, .2)), np.clip(g_.lognormal(math.log(.16), .62, NF), .04, .36), g_.uniform(.026, .058, NF)
FIN = [_fin(41), _fin(57)]                                   # 左（銀）、右（銅）各裂各的，縫隙間看得到另一顆
def fingers(th, sd):
    T, A, W = FIN[sd]; d = (th[:, None] - T[None] + np.pi) % (2 * np.pi) - np.pi; return (A * np.exp(-np.abs(d / W) ** 2.0)).sum(1)
def wobble(th): return .045 * _w1(th)                       # 整片外形不圓
_fk = np.random.default_rng(21); FKT, FKR, FKP = _fk.integers(2, 46, 34), _fk.normal(0, 13, 34), _fk.uniform(0, 6.28, 34); FKA = 1 / FKT ** .55; FKA = FKA / np.sqrt((FKA ** 2).sum() / 2)
def film(th, e, k):                                          # 液膜表面：沿半徑拉長的流紋（標準差約 1）＋一圈圈往外的波
    a = np.exp(1j * (FKT[:, None] * th[None] + FKP[:, None])); b = np.exp(1j * FKR[:, None] * e[None]) * FKA[:, None]; return np.real(b.T @ a) + .7 * np.sin(29 * e - 9 * k)[:, None] * (1 + .8 * np.sin(3 * th + 5 * e.mean()))[None]
def harm(seed, ks, pw):
    g_ = np.random.default_rng(seed); a, f = g_.normal(0, 1, len(ks)) / np.array(ks, float) ** pw, g_.uniform(0, 6.28, len(ks)); return lambda th: (a[:, None] * np.sin(np.array(ks)[:, None] * th[None] + f[:, None])).sum(0)
_w1, _f1 = harm(31, [2, 3, 4, 5, 6, 7], .3), harm(32, [2, 3, 4, 5, 7, 9], .35)
_e1, _nk = harm(5, list(range(2, 30)), .55), np.random.default_rng(8); NK_T, NK_A = _nk.uniform(0, 6.28, 9), _nk.uniform(.05, .16, 9)
def edge1(th):      # 餅邊：碎形起伏＋幾道裂口
    d = (th[:, None] - NK_T[None] + np.pi) % (2 * np.pi) - np.pi; return .016 * _e1(th) - (NK_A * np.exp(-np.abs(d) / .035)).sum(1)
edge2 = harm(6, [2, 3, 4, 5, 7], .6)
CAPY = np.tile(.004 + .05 * (1 - np.tile(np.arange(NJ), NI) / NJ), 2)
class Bullet:
    def __init__(s, lane, side, nth):
        s.i, s.side, s.nth = lane, side, nth; n, m = nth + 1, MS; s.n = n; a = (np.arange(m - 1)[:, None] * n + np.arange(nth)[None]).ravel(); F = np.stack([a, a + 1, a + n + 1, a + n], 1)
        if side < 0: F = F[:, ::-1]
        s.nv = n * m; nc = NI * NJ; C1 = CAPF + s.nv; C2 = CAPF[:, ::-1] + s.nv + nc
        if side > 0: C1, C2 = C1[:, ::-1], C2[:, ::-1]
        F = np.concatenate([F, C1, C2]); me = bpy.data.meshes.new(f"L{lane + 1}_{'left' if side < 0 else 'right'}"); me.vertices.add(s.nv + 2 * nc); me.loops.add(F.size); me.polygons.add(len(F)); me.loops.foreach_set("vertex_index", F.ravel().astype(np.int32)); me.polygons.foreach_set("loop_start", (np.arange(len(F)) * 4).astype(np.int32))
        try: me.polygons.foreach_set("loop_total", np.full(len(F), 4, np.int32))
        except Exception: pass
        me.polygons.foreach_set("use_smooth", np.arange(len(F)) < len(F) - 2 * len(CAPF)); k = 0 if side < 0 else 1; me.materials.append(MET[k]); me.materials.append(CAPM[k]); me.polygons.foreach_set("material_index", (np.arange(len(F)) >= len(F) - 2 * len(CAPF)).astype(np.int32))
        uv = np.zeros((s.nv + 2 * nc, 2)); uv[s.nv:] = np.tile(TR0[:nc], (2, 1)); me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv[F.ravel()].astype(np.float32).ravel())
        for q, ty in (("rest", "FLOAT_VECTOR"), ("wet", "FLOAT"), ("groove", "FLOAT")): me.attributes.new(q, ty, "POINT")
        s.me = me; s.ob = bpy.data.objects.new(me.name, me); C_W.objects.link(s.ob); s.ob.location = (0, 0, LZ[lane])
    def set(s, t, phi, spin):
        i, n = s.i, s.n; X = state(i, t); o = X[NI * NJ:]; g = X[:NI * NJ]; r, z = o[:, 0].copy(), o[:, 1].copy(); wet = 0.0; tau = max(0, t) * VEL[i] * 1e-4 / BL
        if i == 2 and t > 0:                # 薄片：外緣收在「大部分質量」的半徑，太薄的地方給看得見的厚度
            Re = sheet_r(t); kn = max(.6 * Re, .745); r = np.where(r < kn, r, kn + (Re - kn) * np.tanh((r - kn) / (Re - kn))); wet = s01((t - 4) / 22)
        d = np.concatenate([[0], np.cumsum(np.hypot(np.diff(r), np.diff(z)))]); q = np.interp(np.linspace(0, d[-1], MS), d, np.arange(len(d))); idx = np.arange(len(d)); r, z, sr = np.interp(q, idx, r), np.interp(q, idx, z), np.interp(q, idx, OS); r[0] = r[-1] = 0
        if t > 0: z = np.maximum(z, 0)
        if i > 0 and t > 0:                 # 平滑重新取樣留下的小折角
            for _ in range(2): r[1:-1] = (r[:-2] + 2 * r[1:-1] + r[2:]) / 4; z[1:-1] = (z[:-2] + 2 * z[1:-1] + z[2:]) / 4
        th = phi / 2 + (2 * np.pi - phi) * np.arange(n) / (n - 1); ct, st = np.cos(th), np.sin(th); R = np.repeat(r[:, None], n, 1); Z = np.repeat(z[:, None], n, 1); ths = th + spin
        fresh = 1 - s01(tau / .9); gr = np.zeros(MS)
        for c in (1.45, 1.80, 2.15): gr = np.maximum(gr, np.exp(-((sr - c - .28) / .055) ** 4))
        keep = max(fresh, .55 if i == 0 else 0); R -= (.045 * gr * keep)[:, None]; rf = .5 + .5 * np.tanh(6 * np.sin(6 * ths[None] + sr[:, None] * 1.1)); side_ = ss((sr - 1.35) / .15) * (1 - ss((sr - 2.88) / .08)); R -= .013 * rf * side_[:, None] * keep
        grv = np.clip(gr[:, None] * keep + .35 * rf * side_[:, None] * keep, 0, 1)
        if i == 1 and t > 0:                # 餅邊有一點不圓、起皺
            k = s01((t - 20) / 200) * (1 - s01(phi / 1.2)); e = ss((R / max(.8, r.max()) - .55) / .45); R *= 1 + k * e * edge1(th)[None]; Z = Z + s.side * k * e ** 2 * .10 * edge2(th)[None]
        if i == 2 and t > 0:
            e = R / Re; k = s01((t - 7) / 40); er = r / Re; fg = fingers(th, int(s.side > 0)); wb = wobble(th) + (1 - k) * s01(t / 7) * (.030 * _e1(th + s.side)) * (Re > .8); R = R * (1 + k * wb[None] * ss((e - .25) / .6) + k * ((1.5 if s.side > 0 else 1.3) * fg[None] + (.09 if s.side < 0 else 0)) * ss((e - .74) / .26) ** 1.6)
            hm = .016 + .008 * k; tip = np.clip(fg / .3, 0, 1.4)[None]; bead = (.020 + .040 * k) * np.exp(-((e - .97) / .035) ** 2) * (.7 + 1.5 * tip); edge = min(np.argmax(r), int(np.nonzero(z < .02)[0].max(initial=0))); bk = (np.arange(MS) > edge)[:, None]
            Z = np.where(bk, np.maximum(Z, hm + bead), np.minimum(Z, .002)); Z = np.where(bk, Z + (.0075 + .012 * k) * (film(th, er, k) + 1.6) * ss((e - .30) / .35) * ss((r[:, None] - .85) / .5) * (1 - .8 * ss((e - .88) / .1)) * s01(t / 8), Z); Z = Z + s.side * k * .20 * _f1(th)[None] * ss((e - .35) / .65) ** 1.5
        V = np.zeros((s.nv + 2 * NI * NJ, 3)); V[:s.nv, 0] = (s.side * (Z + .007)).ravel(); V[:s.nv, 1] = (-R * ct[None]).ravel(); V[:s.nv, 2] = (R * st[None]).ravel()
        for q, a in enumerate((phi / 2, 2 * np.pi - phi / 2)): b_ = s.nv + q * NI * NJ; V[b_:b_ + NI * NJ] = np.stack([s.side * (np.maximum(g[:, 1], 0) + .007), -g[:, 0] * math.cos(a), g[:, 0] * math.sin(a)], 1) if phi > .01 else 0
        if phi > .01: V[s.nv:, 1] -= CAPY * phi / math.pi        # 噴流尖端的格子會疊在一起，每排往鏡頭錯開一點才不會閃
        rest = np.zeros((len(V), 3)); rest[:s.nv] = np.stack([np.repeat(BR * np.cos(ths)[None], MS, 0) * np.minimum(1, sr / .8)[:, None], np.repeat(BR * np.sin(ths)[None], MS, 0) * np.minimum(1, sr / .8)[:, None], np.repeat(sr[:, None], n, 1) + 9 * (s.side > 0) + 3 * i], -1).reshape(-1, 3)
        me = s.me; me.vertices.foreach_set("co", V.astype(np.float32).ravel()); me.attributes["rest"].data.foreach_set("vector", rest.astype(np.float32).ravel()); me.attributes["wet"].data.foreach_set("value", np.full(len(V), wet, np.float32)); q = np.zeros(len(V), np.float32); q[:s.nv] = grv.ravel(); me.attributes["groove"].data.foreach_set("value", q); me.update(); s.ob.update_tag()
_qt = TT[2]; _w = np.clip((_qt - 20) / 60, 0, 1); _RE = np.maximum(RQ[2][:, 4] * (1 - _w) + RQ[2][:, 2] * _w, .775 + .032 * _qt)
def sheet_r(t): return float(np.interp(t, _qt, _RE))
BUL = [Bullet(i, sd, P.get("nth", [132, 180, 640])[i]) for i in range(3) for sd in (-1, 1)]
# ---------- 液滴：從手指尖脫離，之後等速飛（真空近似），大小和軸向速度隨機
ND = P.get("drops", 2600); _b = bmesh.new(); bmesh.ops.create_icosphere(_b, subdivisions=2, radius=1); IV = np.array([v.co[:] for v in _b.verts]); IF = np.array([[v.index for v in f.verts] for f in _b.faces]); _b.free()
dt0 = 5 + 85 * rng.random(ND) ** 1.25; dfk = rng.integers(0, NF, ND); spray = rng.random(ND) < .45; dth = np.where(spray, rng.uniform(0, 2 * np.pi, ND), np.where(np.arange(ND) % 2 == 1, FIN[1][0][dfk], FIN[0][0][dfk]) + rng.normal(0, .035, ND)); dsz = np.clip(rng.lognormal(math.log(.024), .62, ND), .008, .072) * np.where(spray, .62, 1.0); dax = rng.normal(0, .075, ND) * np.where(spray, 1.6, 1); dfg = np.where(np.arange(ND) % 2 == 1, fingers(dth, 1), fingers(dth, 0)); dsp = rng.uniform(.98, 1.30, ND); DOB = []; dlong = rng.uniform(1.0, 6.5, ND); JIT = 1 + .22 * np.random.default_rng(4).normal(0, 1, (ND, len(IV), 1)).clip(-1.2, 1.2)
for sd in (0, 1):
    k = np.where(np.arange(ND) % 2 == sd)[0]; me = bpy.data.meshes.new(f"drops{sd}"); F = (IF[None] + (np.arange(len(k)) * len(IV))[:, None, None]).reshape(-1, 3); me.vertices.add(len(k) * len(IV)); me.loops.add(F.size); me.polygons.add(len(F)); me.loops.foreach_set("vertex_index", F.ravel().astype(np.int32)); me.polygons.foreach_set("loop_start", (np.arange(len(F)) * 3).astype(np.int32))
    try: me.polygons.foreach_set("loop_total", np.full(len(F), 3, np.int32))
    except Exception: pass
    me.polygons.foreach_set("use_smooth", np.ones(len(F), bool)); me.materials.append(MET[sd]); at = me.attributes.new("wet", "FLOAT", "POINT"); at.data.foreach_set("value", np.ones(len(me.vertices), np.float32)); o = bpy.data.objects.new(f"drops{sd}", me); C_W.objects.link(o); o.location = (0, 0, LZ[2]); DOB.append((o, k))
def drops(t):
    rb = np.interp(dt0, _qt, _RE); k = ss((dt0 - 9) / 40); re_ = rb * (1 + k * wobble(dth) + k * 1.5 * dfg); u = rb / dt0 * dsp; age = t - dt0; r = re_ + u * np.maximum(age, 0); x = dax * (r - re_ * .75) + .20 * k * _f1(dth); on = (age > 0) & (r < 16); grow = ss(age / 5); st_ = 1 + dlong * np.exp(-np.maximum(age, 0) / 16); face = ss((np.cos(dth) - .35) / .3) * ss((r - 2.6) / 1.4)      # 飛向鏡頭的淡掉，不要擋住主體
    er = np.stack([0 * dth, -np.cos(dth), np.sin(dth)], 1); et = np.stack([0 * dth, np.sin(dth), np.cos(dth)], 1); c = r[:, None] * er; c[:, 0] = x; c[~on] = (0, 40, 0); s_ = dsz * grow * on * (1 - face)
    for o, q in DOB:
        IVj = IV[None] * JIT[q]; V = c[q][:, None] + (IVj[:, :, 0:1] * (s_ * st_)[q][:, None, None]) * er[q][:, None] + (IVj[:, :, 1:2] * (s_ / np.sqrt(st_))[q][:, None, None]) * et[q][:, None]; V[..., 0] += IVj[:, :, 2] * (s_ / np.sqrt(st_))[q][:, None]; o.data.vertices.foreach_set("co", V.astype(np.float32).ravel()); o.data.update(); o.hide_render = bool(t <= 5)
# ============================================================ 實驗台：發射管、立柱、背板、光學桌
steel = mat("steel", hexc("#9aa1a8"), .30, 1.0); darks = mat("darks", hexc("#22262b"), .42, .6); black = mat("blackp", hexc("#14171b"), .55, .1); alu = _craft.paint("alu", hexc("#aeb5bb"), .36, 1.0, micro=.04, scale=3)
def flat(name, col, e=1.0):
    if name not in M: m = mat(name, col, 1.0, emit=e); b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0
    return M[name]
def tube(bm, x0, x1, ro, ri, c, seg=64, ch=.05):
    """空心管（兩端倒角），沿 X。"""
    pr = [(x0 + ch, ri), (x0, ri + ch), (x0, ro - ch), (x0 + ch, ro), (x1 - ch, ro), (x1, ro - ch), (x1, ri + ch), (x1 - ch, ri)]; rs = [[bm.verts.new((c[0] + x, c[1] + r * math.cos(6.28318 * a / seg), c[2] + r * math.sin(6.28318 * a / seg))) for a in range(seg)] for x, r in pr]
    for a, b_ in zip(rs, rs[1:] + rs[:1]):
        for q in range(seg): bm.faces.new((a[q], a[(q + 1) % seg], b_[(q + 1) % seg], b_[q]))
XT, PX = 6.15, 9.2
for i, z in enumerate(LZ):
    ac = _craft.paint(f"acc{i}", hexc(LCOL[i]), .38, 0, .2, grime=.12, micro=.04)
    for sx in (-1, 1):
        bm = bmesh.new(); a, b_ = sorted((sx * XT, sx * 16)); tube(bm, a, b_, 1.12, .74, (0, 0, z)); a, b_ = sorted((sx * (XT + .55), sx * (XT + 1.35))); tube(bm, a, b_, 1.42, 1.10, (0, 0, z)); a, b_ = sorted((sx * (XT + 1.36), sx * (XT + 1.52))); tube(bm, a, b_, 1.32, 1.10, (0, 0, z)); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); o = ob_from(f"tube{i}{sx}", bm, steel, True)
        bm = bmesh.new(); a, b_ = sorted((sx * (XT + .10), sx * (XT + .42))); tube(bm, a, b_, 1.20, 1.115, (0, 0, z), ch=.02); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from(f"band{i}{sx}", bm, ac, True)
        _craft.rivets(f"tb{i}{sx}", [((sx * (XT + .545), 1.26 * math.cos(q * math.pi / 4 + .39), z + 1.26 * math.sin(q * math.pi / 4 + .39)), (-sx, 0, 0)) for q in range(8)], .085, darks, None, 6)
        bm = bmesh.new(); box(bm, (sx * PX - .8, -1.75, z - 1.75), (sx * PX + .8, 3.6, z + 1.75)); o = ob_from(f"clamp{i}{sx}", bm, black); _craft.finish(o, .12, None, 3); _craft.rivets(f"cb{i}{sx}", [((sx * PX + a_ * .45, -1.75, z + c_ * 1.35), (0, -1, 0)) for a_ in (-1, 1) for c_ in (-1, 1)], .17, steel, None, 6)
TBL = -16.5
bm = bmesh.new()
for sx in (-1, 1): box(bm, (sx * PX - .9, 3.4, TBL), (sx * PX + .9, 5.2, 24)); box(bm, (sx * PX - .30, 3.30, TBL), (sx * PX - .12, 3.45, 24)); box(bm, (sx * PX + .12, 3.30, TBL), (sx * PX + .30, 3.45, 24)); box(bm, (sx * PX - 2, 2.2, TBL), (sx * PX + 2, 6.4, TBL + .8), .08, 2)
o = ob_from("posts", bm, alu); _craft.finish(o, .07, None, 2)
bm = bmesh.new(); box(bm, (-60, -34, TBL - 2), (60, 26, TBL)); o = ob_from("table", bm, _craft.paint("tablep", hexc("#3a4048"), .38, .85, micro=.05, scale=1.2)); _craft.finish(o, .1, None, 2)
bm = bmesh.new()
for a in range(-14, 15):
    for q in range(-9, 9):
        x, y = a * 2.5 + 1.25, q * 2.5
        if abs(abs(x) - PX) < 2.2 and 1.8 < y < 6.8: continue
        f = bm.faces.new([bm.verts.new((x + .32 * math.cos(6.28318 * k / 20), y + .32 * math.sin(6.28318 * k / 20), TBL + .012)) for k in range(20)])
ob_from("holes", bm, flat("hole", (.004, .005, .006)))
# 背板：1 公分格線、每條跑道的速度牌、中央對撞線
YB = 11.0
def board():
    m, N_, L, b = nodes("board"); mt, mix, mr, nz = kit(N_, L); tc = N_.new("ShaderNodeTexCoord"); sp = N_.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0]); X, Z = sp.outputs["X"], sp.outputs["Z"]
    gl = lambda c, p_, w_: mt("LESS_THAN", mt("ABSOLUTE", mt("SUBTRACT", mt("FRACT", mt("ADD", mt("DIVIDE", c, p_), .5)), .5)), w_ / p_)
    c = mix(mr(nz(tc.outputs["Object"], .10, d=3), .3, .7, 0, 1), hexc(P.get("bd1", "#06303f")), hexc(P.get("bd2", "#0f5468"))); c = mix(mt("MULTIPLY", mt("MAXIMUM", gl(X, 1, .018), gl(Z, 1, .018)), .16), c, hexc("#9fe3ee")); c = mix(mt("MULTIPLY", mt("MAXIMUM", gl(X, 5, .035), gl(Z, 5, .035)), .30), c, hexc("#c9f4fa")); L.new(c, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .62; return m
bm = bmesh.new(); box(bm, (-34, YB, TBL + .01), (34, YB + .5, 40)); ob_from("board", bm, board())
def text(s, size, loc, rot, m, off=.0, ext=.02, nm=None, al="CENTER"):
    cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.size = size; cu.extrude = ext; cu.offset = off; cu.align_x = al; cu.align_y = "CENTER"; cu.materials.append(m); o = bpy.data.objects.new(nm or "t_" + s, cu); C_W.objects.link(o); o.location = loc; o.rotation_euler = rot; return o
lit = flat("lit", (1, .97, .9), 1.25); hp = math.pi / 2; PLZ = P.get("plz", [2.9, 2.9, 2.9])
for i, z in enumerate(LZ):
    zc = z + PLZ[i]; y = 6.4; bm = bmesh.new(); box(bm, (-2.75, y, zc - .78), (2.75, y + .35, zc + .78), .10, 3); ob_from(f"plate{i}", bm, black); bm = bmesh.new(); box(bm, (-2.75, y - .03, zc - .78), (-2.45, y + .02, zc + .78)); ob_from(f"platec{i}", bm, flat(f"pc{i}", hexc(LCOL[i]), 1.1))
    text(["112", "336", "1,007"][i], 1.25, (.05, y - .03, zc + .02), (hp, 0, 0), lit, .012, .01, f"mph{i}", "CENTER"); text("MPH", .55, (1.72 if i < 2 else 2.02, y - .03, zc - .22), (hp, 0, 0), lit, .006, .01, f"mphu{i}")
    bm = bmesh.new(); [cyl(bm, (sx * 2.4, y + .3, zc), (sx * 2.4, YB, zc), .10, seg=12) for sx in (-1, 1)]; ob_from(f"platep{i}", bm, steel, True)
# 直立燈條（也給金屬反光用）
for sx in (-1, 1):
    bm = bmesh.new(); box(bm, (sx * 13.2 - .9, 7.0, TBL + 2), (sx * 13.2 + .9, 8.0, 22), .15, 2); ob_from(f"barb{sx}", bm, black); bm = bmesh.new(); box(bm, (sx * 13.2 - .55, 6.93, TBL + 2.6), (sx * 13.2 + .55, 6.99, 21.4)); ob_from(f"bar{sx}", bm, flat("ledw", (1, .93, .82), 3.0))
# ============================================================ 光
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND")
def studio():
    """金屬要有東西可以反射：上方大柔光箱、左右窄燈條、暗的地面。只有反射看得到（背景被背板擋住）。"""
    mt, mix, mr, nz = kit(WN, WL); tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0]); X, Y, Z = sp.outputs[0], sp.outputs[1], sp.outputs[2]; sm = lambda v, a, z: mt("MULTIPLY", mr(v, a, z, 0, 1), 1.0, True)
    c = mix(sm(Z, -.35, .55), hexc("#44545d"), hexc("#86a0ad")); c = mix(mt("MULTIPLY", sm(Z, .52, .60), sm(Y, .35, .2)), c, (3.4, 3.1, 2.7)); front = sm(Y, -.05, -.2)
    for x0, x1, col in ((-.72, -.50, (2.6, 2.7, 3.0)), (.62, .74, (3.0, 2.2, 1.4))): c = mix(mt("MULTIPLY", mt("MULTIPLY", sm(X, x0 - .04, x0), sm(X, x1 + .04, x1)), mt("MULTIPLY", front, sm(Z, -.35, -.25))), c, col)
    for sg in (-1, 1): c = mix(mt("MULTIPLY", mt("MULTIPLY", sm(mt("MULTIPLY", X, sg), .30, .62), sm(Y, .02, .25)), mt("MULTIPLY", sm(Z, -.55, .25), sm(Z, .75, .35))), c, (3.0, 2.8, 2.5) if sg < 0 else (3.1, 2.6, 2.0)); c = mix(mt("MULTIPLY", mt("MULTIPLY", sm(mt("MULTIPLY", X, sg), .30, .62), sm(mt("SINE", mt("MULTIPLY", mt("ADD", Z, mt("MULTIPLY", Y, .4)), 17.0)), .1, .5)), .42), c, hexc("#1c2a33"))      # 圓盤面朝左右，反射的是側後方
    WL.new(c, bg.inputs["Color"]); bg.inputs["Strength"].default_value = P.get("world", .75)
studio()
def area(name, loc, tgt, size, e, col, sh=True):
    l = bpy.data.lights.new(name, "AREA"); l.size = size; l.energy = e; l.color = col; l.use_shadow = sh; o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc; o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o
K_ = P.get("light", 1.0)
area("key", (-18, -26, 24), (0, 0, 0), 6, 26000 * K_, (1, .93, .82)); area("rim", (20, 6, 16), (0, 0, -2), 6, 12000 * K_, (.62, .82, 1)); area("wash", (0, -4, 30), (0, 11, -4), 14, 15000 * K_, (.85, .95, 1)); area("sideL", (-24, 1, 5), (0, 0, -3), 10, 9000 * K_, (1, .97, .92)); area("sideR", (24, 3, 5), (0, 0, -3), 10, 9000 * K_, (1, .92, .82)); area("fill", (-8, -24, -4), (0, 0, -8.5), 14, 5200 * K_, (1, .95, .88), False); area("back", (-15, 8, -4), (0, 0, -9.4), 4, 2400 * K_, (.9, .96, 1), False); area("low", (10, -20, -14), (0, 0, -6), 8, 5000 * K_, (1, .72, .5), False)
# ============================================================ 每一格
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 300; cam.data.clip_start = .5
WIDE = (6.5, -48.5, 2.6, 0, 0, .1, 56)
CK = [(0, WIDE), (.7, (5.2, -39, 3.6, 0, 0, 1.6, 56)), (1.75, (2.4, -15.4, 8.0, 0, 0, 6.6, 56)), (3.4, (3.0, -13.9, 8.3, 0, 0, 6.6, 56)), (4.6, (3.2, -14.8, 8.3, 0, 0, 6.6, 56)), (5.5, (4.2, -14.2, 3.0, 0, 0, .3, 56)), (7.6, (2.6, -13.4, 2.8, 0, 0, .3, 56)), (8.0, (-1.4, -13.8, 2.8, 0, 0, .4, 56)), (8.9, (-12.0, -9.8, 2.9, 0, 0, .5, 56)),
      (9.75, (-9.6, -12.2, -7.6, 0, 0, -9.2, 56)), (10.9, (-9.8, -12.6, -7.6, 0, 0, -9.2, 56)), (11.75, (-9.4, -14.2, -7.4, 0, 0, -9.2, 56)), (12.55, (9.0, -15.8, -7.2, 0, 0, -9.4, 56)), (14.4, (20.0, -13.8, -6.6, 0, 0, -9.5, 56)), (15.6, (25.0, -34.5, 2.8, 0, 0, -.6, 56)), (17.3, (22.5, -38.5, 3.0, 0, 0, -.3, 56)), (UEND, WIDE)]
def pose(U): return pchip([a for a, _ in CK], [b for _, b in CK], min(U, UEND))
def cut_(U): return s01((U - 5.05) / .65) * (1 - s01((U - 7.75) / .6))
def goto(fr):
    U = (fr - 1) / FPS; v = pose(U); p, g, lens = Vector(v[:3]), Vector(v[3:6]), float(v[6]); ts = [clock(i, U) for i in range(3)]; q = 0
    for i, u0 in enumerate(STATS["contact_U"]):
        if u0 <= U < UR: q += (.0016, .0022, .0045)[i] * math.exp(-(U - u0) / .16)
    g = g + Vector((math.sin(U * 61), 0, math.sin(U * 73 + 2))) * q * (g - p).length; cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; dd = (g - p).length
    cam.data.dof.use_dof = True; cam.data.dof.focus_distance = dd - .4; cam.data.dof.aperture_fstop = P.get("fst", .075) * (1.0 if dd > 30 else .62 + .38 * s01((dd - 18) / 12) + .55 * s01((U - 11.3) / .6) * (1 - s01((U - 14.6) / .6)))
    for b in BUL:
        t = ts[b.i]; spin = -t * VEL[b.i] * 1e-4 * .55 if t < 0 else 0; b.set(t, math.pi * P.get("phi", .66) * cut_(U) if b.i == 1 else 0, spin)
    drops(ts[2]); return [round(t, 1) for t in ts], round(sheet_r(max(0, ts[2])), 2)
bpy.app.driver_namespace["goto"] = goto
# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try: r.engine = eng; break
    except TypeError: pass
for a_, v_ in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", P.get("srays", 3))):
    try: setattr(sc.eevee, a_, v_)
    except Exception as ex: print("eevee", a_, ex)
r.resolution_x, r.resolution_y, r.resolution_percentage = P.get("w", 720), P.get("h", 1280), P.get("pct", 100)
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - Punchy")
except TypeError: pass
sc.view_settings.exposure = P.get("exposure", .1); r.use_motion_blur = False      # 60 格輸出；實例每格重寫，動態模糊抓不到
try:
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers"); hs = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
    hs.inputs["Saturation"].default_value = P.get("sat", 1.12)
    for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.8), ("Strength", .16), ("Size", .5)): gl.inputs[k_].default_value = v_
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

