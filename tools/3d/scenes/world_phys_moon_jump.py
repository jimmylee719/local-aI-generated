"""同一台怪獸卡車、同一個跳台、同樣時速 60 公里，在月球／地球／木星的重力下各飛過幾台校車（Wrecktonic，2026-12-27）。
- **只差重力**：起跳前三個世界完全一樣（_jump_sim.py）；空中是拋體，落地用懸吊＋會壓扁的車頂算。完全沒被碰到的校車：木星 3、地球 8、月球 51。
- **月球照真實時間飛 10.3 秒**：中間切去看地球、木星跳完，回來它還在飛（影片時間＝月球物理時間）。
- 468 格：月球起跳 → 地球 → 月球最高點 → 木星 → 月球落地（慢動作、定格）→ 退回跳台看三條弧線 → 倒帶接回第 1 格。
- 一座跳台、一排 56 台校車三個世界共用，只換地面、天空、燈；木星沒有地面，畫成雲上的鋼平台（說明欄要寫）。
用法：Blender -b --factory-startup -noaudio -P world_phys_moon_jump.py -- params.json outdir
"""
import bpy, bmesh, math, random, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, noise as mnoise

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _jump_sim as JS
random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
FPS = 24; sc.render.fps = FPS; OUT_END = 468; UEND = (OUT_END - 1) / FPS
T00 = time.time()
def s01(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def s05(x): x = min(1.0, max(0.0, x)); return x ** 3 * (x * (6 * x - 15) + 10)
def lerp(a, b, t): return a + (b - a) * t
def pulse(U, a, b, r=.35): return s01((U - a) / r) * (1 - s01((U - b) / r))

def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
# ============================================================ 物理與時間表
SIM = {w: JS.Jump(w) for w in ("moon", "earth", "jupiter")}
COUNT = {w: J.cleared for w, J in SIM.items()}
STATS = dict(cleared=COUNT, air_s={w: round(J.tl, 2) for w, J in SIM.items()}, land_kmh={w: round(J.vl, 1) for w, J in SIM.items()}, apex_m={w: round(float(J.v0[1] ** 2 / 2 / J.g), 1) for w, J in SIM.items()}, first_touch_m={w: round(J.first, 1) for w, J in SIM.items()}, crush_m={w: round(float(J.Ds[-1].max()), 2) for w, J in SIM.items()}, v0_kmh=60, angle_deg=30, g=JS.G)
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("sim_only"): print("DONE"); sys.exit(0)
T_OFF = .42                                        # 月球：物理時間＝U − T_OFF
UA, UB, UC, UD = 2.1, 5.25, 7.0, 9.35              # 切換點：月→地→月→木→月
TLM, TLE, TLJ = [float(SIM[w].tl) for w in ("moon", "earth", "jupiter")]
def ramp_time(tab, U):                             # 分段線性速度 → 平滑時間表
    return float(pchip([a for a, _ in tab], [[b] for _, b in tab], U)[0])
TE = [(UA, -.55), (UA + .6, .05), (UA + 1.2, .65), (UA + 2.18, TLE - .09), (UA + 2.36, TLE), (UA + 2.75, TLE + .13), (UA + 3.0, TLE + .34), (UB, TLE + .50)]
TJ = [(UC, -.62), (UC + .6, -.02), (UC + 1.2, .56), (UC + 1.40, TLJ), (UC + 1.8, TLJ + .13), (UC + 2.05, TLJ + .34), (UD, TLJ + .58)]
ULM = TLM + T_OFF; UFZ, UBACK, UREW = ULM + 1.25, 13.5, 15.3; TFZ = TLM + .40
TM = [(UD, UD - T_OFF), (ULM - .25, TLM - .25), (ULM, TLM - .03), (ULM + .5, TLM + .15), (UFZ, TFZ - .02), (UREW, TFZ)]
def clock(U):
    """影片秒 → (世界, 物理秒)"""
    if U < UA: return "moon", U - T_OFF
    if U < UB: return "earth", ramp_time(TE, U)
    if U < UC: return "moon", U - T_OFF
    if U < UD: return "jupiter", ramp_time(TJ, U)
    if U < UREW: return "moon", ramp_time(TM, U)
    k = (U - UREW) / (UEND - UREW); return "moon", lerp(TFZ, -T_OFF, .75 * s05(k) + .25 * s01(k))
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
import craft_jump as CJ, craft_sea as S, craft_space as X, craft_voyage as V_, craft_subs as B, _craft
ENV = {w: coll("env_" + w) for w in SIM}
def grab(w, before):
    for o in [o for o in sc.collection.all_objects if o not in before]:
        for c in list(o.users_collection): c.objects.unlink(o)
        ENV[w].objects.link(o)
# ============================================================ 地球：乾湖床、方山、雲
HAZE = hexc("#d9d3c8"); _b = set(sc.collection.all_objects)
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
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=8, y_segments=8, size=1400); ob_from("ground_e", bm, playa())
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
grab("earth", _b)
# ============================================================ 光與天空
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND")
SUN_ = Vector(P.get("sun_dir", (-.42, .50, -.62))).normalized()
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
WE = w
# ============================================================ 月球：自己的地面（整條跑道都夠細）、山、地球
SUNM = Vector((-.66, -.56, .36)).normalized(); _b = set(sc.collection.all_objects)
X.studio_world(SUNM, (.19, .185, .18), 1.3); WM = sc.world
rng = np.random.default_rng(5)
gx = np.r_[-1500 + 1420 * (1 - np.geomspace(1, .001, 60)), np.arange(-79, 240, .62), 241 + 1700 * np.geomspace(.001, 1, 70)]
gy = np.r_[-900 + 846 * (1 - np.geomspace(1, .001, 60)), np.arange(-53, 80, .55), 81 + 2400 * np.geomspace(.001, 1, 90)]
GX, GY = np.meshgrid(gx, gy, indexing="ij"); Xf, Yf = GX.ravel(), GY.ravel(); PP = np.stack([Xf, Yf, 0 * Xf], -1)
dist = np.maximum(np.abs(Yf - 1) - 11, 0) + np.maximum(-Xf - 22, 0) + np.maximum(Xf - 190, 0); far = S.smooth(dist, 0, 26)
Zg = .05 * S.fbm(PP, .9, 5, 4) + far * (.9 * S.fbm(PP, .035, 1, 4) + .22 * S.fbm(PP, .2, 2, 4))
for _ in range(3400):
    rad = min(.35 * (1 - rng.random()) ** (-1 / 1.6), 26); cx, cy = rng.uniform(-75, 235), rng.uniform(-50, 78 + 200 * rng.random() ** 3)
    dd = max(abs(cy - 1) - 9, 0) + max(-cx - 20, 0) + max(cx - 185, 0)
    if dd < rad * 1.5 and rad > .55: continue
    i0, i1 = np.searchsorted(gx, [cx - rad * 2.3, cx + rad * 2.3]); j0, j1 = np.searchsorted(gy, [cy - rad * 2.3, cy + rad * 2.3])
    if i1 <= i0 or j1 <= j0: continue
    q = np.hypot(GX[i0:i1, j0:j1] - cx, GY[i0:i1, j0:j1] - cy) / rad; Zg2 = Zg.reshape(GX.shape); Zg2[i0:i1, j0:j1] += (np.where(q < 1, -(1 - q * q) * .40, 0) + .09 * np.exp(-((q - 1.04) / .22) ** 2)) * rad * .62 * rng.uniform(.5, 1)
mt = np.zeros_like(Xf)
for mx, my, mr, mh in ((420, 700, 330, 150), (900, 420, 300, 170), (60, 900, 380, 190), (-420, 760, 300, 130), (1150, -60, 330, 150), (760, 1050, 420, 260), (1250, 700, 380, 230), (900, -500, 260, 110)): mt += mh * np.exp(-((np.hypot(Xf - mx, Yf - my) / mr) ** 2) * 2.2)
Zg = Zg + .62 * mt * (1 + .16 * S.fbm(PP, .012, 8, 5)) - .02
ny = len(gy); idx = np.arange(len(gx) * ny).reshape(len(gx), ny); Fq = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)
def fastmesh(nm, V, F, m, smooth=True):
    me = bpy.data.meshes.new(nm); me.vertices.add(len(V)); me.vertices.foreach_set("co", np.asarray(V, "f").ravel()); n = F.shape[1]; me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.astype("i").ravel()); me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, F.size, n, dtype="i")); me.update(calc_edges=True); me.polygons.foreach_set("use_smooth", np.full(len(F), smooth)); me.materials.append(m); o = bpy.data.objects.new(nm, me); sc.collection.objects.link(o); return o
def regolith():
    k = S.Nodes("rego"); tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
    c = k.mix(k.ramp(k.noise(tc, .10, 8, .62), .35, .68), (.135, .130, .124), (.215, .207, .197)); c = k.mix(k.ramp(k.noise(tc, 3.2, 7, .7), .48, .8, 0, .55), c, (.09, .087, .083)); k.put(k.b.inputs["Base Color"], c)
    k.b.inputs["Roughness"].default_value = 1.; k.b.inputs["Specular IOR Level"].default_value = .06; c2 = k.mix(k.ramp(k.noise(tc, .028, 5, .55, .8), .44, .60), (1., 1., 1.), (.50, .50, .52)); mm = k.N.new('ShaderNodeMix'); mm.data_type = 'RGBA'; mm.blend_type = 'MULTIPLY'; mm.inputs[0].default_value = 1.; q_ = [z for z in mm.inputs if z.type == 'RGBA']; k.L.new(c, q_[0]); k.L.new(c2, q_[1]); k.put(k.b.inputs['Base Color'], next(z for z in mm.outputs if z.type == 'RGBA')); n = k.bump(k.noise(tc, .16, 7, .6), .55, .9); n = k.bump(k.noise(tc, 1.3, 7, .6), .5, .13, n); n = k.bump(k.noise(tc, 11, 6, .66), .6, .03, n); k.put(k.b.inputs["Normal"], n); return k.m
REGO = regolith(); fastmesh("ground_m", np.stack([Xf, Yf, Zg], -1), Fq, REGO)
bm = bmesh.new()
for q in range(620):
    r_ = .08 * (1 - rng.random()) ** (-1 / 1.7); r_ = min(r_, 1.6); x, y = rng.uniform(-35, 215), rng.choice([-1, 1]) * (9 + 34 * rng.random() ** 1.7) + 1
    vs = bmesh.ops.create_icosphere(bm, subdivisions=4 if r_ > .4 else 3 if r_ > .15 else 1, radius=r_, matrix=Matrix.Translation((x, y, r_ * .22)) @ Matrix.Rotation(rng.uniform(0, 3), 4, "Z") @ Matrix.Diagonal((1.2, .9, .7, 1)))["verts"]
    for v in vs: v.co += Vector(mnoise.noise_vector(v.co * (1.3 / r_) + Vector((q, 0, 0)))) * r_ * .30 + Vector(mnoise.noise_vector(v.co * (4.5 / r_))) * r_ * .07
ob_from("rocks_m", bm, REGO)
EB = V_.EarthBall((3480, 1330, 940), 320, SUNM, None, (.42, .15, 2.2)); [setattr(n_.inputs['Emission Strength'], 'default_value', .9) for n_ in next(o for o in EB.e.children if o.name.startswith('air')).data.materials[0].node_tree.nodes if n_.type == 'BSDF_PRINCIPLED']; [setattr(n_.inputs['Coat Weight'], 'default_value', 0) for o in EB.e.children for n_ in o.data.materials[0].node_tree.nodes if n_.type == 'BSDF_PRINCIPLED']; grab("moon", _b)
# ============================================================ 木星：雲海上的鋼平台
_b = set(sc.collection.all_objects); DK = _craft.paint("deck", (.34, .35, .37), .50, .35, grime=.25, scale=.5, micro=.05); DE = _craft.paint("decke", (.95, .36, .02), .5, 0, grime=.2)
bm = bmesh.new()
for i in range(-9, 45):
    for j in range(-3, 3): box(bm, (i * 5 + .03, 1 + j * 4.5 + .03, -.30), ((i + 1) * 5 - .03, 1 + (j + 1) * 4.5 - .03, 0), .03, 2)
ob_from("deck", bm, DK); bm = bmesh.new()
for y in (-12.8, 14.8): box(bm, (-45, y - .18, -.9), (225, y + .18, .16), .03)
for i in range(-9, 46): cyl(bm, (i * 5, -12.8, .1), (i * 5, -12.8, 1.25), .045, seg=8); cyl(bm, (i * 5, 14.8, .1), (i * 5, 14.8, 1.25), .045, seg=8)
for y in (-12.8, 14.8):
    for z in (.7, 1.25): cyl(bm, (-45, y, z), (225, y, z), .035, seg=8)
ob_from("deckrail", bm, DE)
def clouds_j():
    k = S.Nodes("jcl"); g = k.N.new("ShaderNodeNewGeometry").outputs["Position"]; sp = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(g, sp.inputs[0])
    st = k.N.new("ShaderNodeVectorMath"); st.operation = "MULTIPLY"; st.inputs[1].default_value = (.0016, .0042, .009); k.L.new(g, st.inputs[0])
    w1 = k.noise(st.outputs[0], .55, 9, .60, 2.6); y = k.math("ADD", k.math("ADD", k.math("MULTIPLY", sp.outputs[1], .00042), k.math("MULTIPLY", sp.outputs[2], .0016)), k.math("MULTIPLY", w1, 1.25)); fr = k.math("FRACT", y)
    c = k.N.new("ShaderNodeValToRGB"); e = c.color_ramp.elements; e[0].color = (*hexc("#e7cfa8"), 1); e[1].color = (*hexc("#e7cfa8"), 1)
    for p_, h_ in ((.20, "#eebf8c"), (.36, "#d99a68"), (.50, "#f7e2c0"), (.64, "#fff4e2"), (.80, "#e8b283")): e.new(p_).color = (*hexc(h_), 1)
    k.L.new(fr, c.inputs[0]); puff = k.noise(g, .010, 6, .5, .6); col = k.mix(k.ramp(puff, .30, .75, 0, .35), c.outputs[0], hexc("#fff6e8")); k.put(k.b.inputs["Base Color"], col); k.b.inputs["Roughness"].default_value = 1.; k.b.inputs["Specular IOR Level"].default_value = 0.; k.put(k.b.inputs["Emission Color"], col); k.b.inputs["Emission Strength"].default_value = .16
    k.put(k.b.inputs["Normal"], k.bump(puff, .35, 12.)); em = k.N.new("ShaderNodeEmission"); em.inputs[0].default_value = (*hexc("#fbe0b8"), 1); em.inputs[1].default_value = 1.0
    cd = k.N.new("ShaderNodeCameraData"); f = k.math("SUBTRACT", 1., k.math("EXPONENT", k.math("DIVIDE", cd.outputs["View Distance"], -3600.))); mx = k.N.new("ShaderNodeMixShader"); k.L.new(f, mx.inputs[0]); k.L.new(k.b.outputs[0], mx.inputs[1]); k.L.new(em.outputs[0], mx.inputs[2]); k.L.new(mx.outputs[0], next(n for n in k.N if n.type == "OUTPUT_MATERIAL").inputs[0]); return k.m
ux = np.linspace(-1, 1, 360); gx = 60 + np.sign(ux) * np.abs(ux) ** 1.5 * 9000; gy = np.r_[-2500, -900, -300, -80, 24 + 11000 * np.linspace(0, 1, 330) ** 2.1]; GX, GY = np.meshgrid(gx, gy, indexing="ij"); PP = np.stack([GX.ravel(), GY.ravel() * 1.0, 0 * GX.ravel()], -1); yy = GY.ravel(); amp = S.smooth(yy, 60, 1500)
WX = PP + 90 * np.stack([S.fbm(PP, .004, 21, 2), S.fbm(PP, .004, 22, 2), 0 * yy], -1)
puf = lambda f, sd: np.sqrt(np.maximum(1 - (2 * np.abs(((S.fbm(WX, f, sd, 1) * 1.3 + .5) % 1.) - .5)) ** 2, 0))          # 圓頂相接、谷底是折線：像積雲
mask = S.smooth(S.fbm(PP, .0017, 11, 2), -.25, .55)
Zc = -80 - 40 * (1 - amp) + amp * mask * (230 + 150 * puf(.0042, 3)) + (.25 + .75 * amp) * (52 * puf(.010, 5) + 20 * puf(.026, 7)) + 120 * S.smooth(yy, 3000, 9000)
idx = np.arange(GX.size).reshape(GX.shape); fastmesh("cloudsea", np.stack([GX.ravel(), yy, Zc], -1), np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4), clouds_j())
def ioball():
    k = S.Nodes("io"); tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]; k.put(k.b.inputs["Base Color"], k.mix(k.ramp(k.noise(tc, .012, 8, .6), .4, .62), (.80, .62, .22), (.42, .22, .09))); k.b.inputs["Roughness"].default_value = 1.; return k.m
bm = bmesh.new(); ball(bm, (0, 0, 0), 190, seg=64); o_ = ob_from("io", bm, ioball(), True); o_.location = (3300, 1900, 1500); o_.visible_shadow = False
grab("jupiter", _b)
WJ = bpy.data.worlds.new("wj"); WJ.use_nodes = True; k_ = WJ.node_tree; bgj = next(n for n in k_.nodes if n.type == "BACKGROUND"); tc = k_.nodes.new("ShaderNodeTexCoord"); sp = k_.nodes.new("ShaderNodeSeparateXYZ"); k_.links.new(tc.outputs["Generated"], sp.inputs[0])
mp = k_.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.6, 1.6, 13); k_.links.new(tc.outputs["Generated"], mp.inputs[0]); nz = k_.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.6; nz.inputs["Detail"].default_value = 8; k_.links.new(mp.outputs[0], nz.inputs[0])
ad = k_.nodes.new("ShaderNodeMath"); ad.operation = "MULTIPLY_ADD"; k_.links.new(nz.outputs["Fac"], ad.inputs[0]); ad.inputs[1].default_value = .13; k_.links.new(sp.outputs["Z"], ad.inputs[2]); cr = k_.nodes.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = .05, (*hexc("#fff0d2"), 1); e[1].position, e[1].color = .95, (*hexc("#2a3350"), 1)
for p_, h_ in ((.12, "#fdeacb"), (.19, "#eec08f"), (.25, "#fff1da"), (.32, "#e3ab7c"), (.40, "#f1cfae"), (.50, "#b99aa8"), (.62, "#7f86b4"), (.78, "#40578f")): e.new(p_).color = (*hexc(h_), 1)
k_.links.new(ad.outputs[0], cr.inputs[0]); k_.links.new(cr.outputs[0], bgj.inputs[0]); bgj.inputs[1].default_value = P.get("wj", 1.0)
# ============================================================ 燈：三個世界各一盞太陽
def mksun(d, en, col, ang):
    l = bpy.data.lights.new("sun", "SUN"); l.energy, l.color, l.angle = en, col, math.radians(ang)
    for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 1.2), ("shadow_maximum_resolution", .004)):
        try: setattr(l, k_, v_)
        except Exception as ex: print("sun", k_, ex)
    o = bpy.data.objects.new("sun", l); sc.collection.objects.link(o); o.rotation_euler = (-Vector(d)).to_track_quat("-Z", "Y").to_euler(); return o
SUNS = dict(moon=mksun(SUNM, P.get("sun_m", 8.2), (1, .965, .91), .6), earth=mksun((-.45, -.62, .62), P.get("sun_e", 9.5), (1, .82, .58), 1.), jupiter=mksun((-.55, -.66, .45), P.get("sun_j", 7.5), (1, .88, .70), 2.5))
WORLD = dict(moon=WM, earth=WE, jupiter=WJ); EXPO = dict(moon=P.get("ex_m", .72), earth=P.get("ex_e", .30), jupiter=P.get("ex_j", .45))
# ============================================================ 跳台：弧形鋼板、桁架、警示條
STEEL = _craft.paint("rsteel", (.30, .32, .35), .42, .85, grime=.3, scale=1.2, micro=.06); ORG = _craft.paint("rorg", (1., .34, .015), .42, 0, .3, grime=.18, scale=2, micro=.04); BLK = CJ.flat("rblk", (.015, .015, .017), .6); WHT = CJ.flat("rwht", (.86, .86, .84), .5)
prof = [(0., JS.ZR)] + [(-(JS.LS * k / 6) * JS.CA, JS.ZR - JS.LS * k / 6 * JS.SA) for k in range(1, 7)]
c0 = np.array(prof[-1]) + JS.RC * np.array([-JS.SA, JS.CA]); prof += [tuple(c0 + JS.RC * np.array([math.sin(a), -math.cos(a)])) for a in np.linspace(JS.ANG, 0, 22)[1:]]; prof = np.array(prof); RW = 2.55
def strip(nm, y0, y1, up, th, m, a=0, b=None):
    p = prof[a:b]; V, F = [], []
    for (x, z) in p: V += [(x, y0, z + up), (x, y1, z + up), (x, y1, z + up - th), (x, y0, z + up - th)]
    for i in range(len(p) - 1):
        for k in range(4): F.append((i * 4 + k, i * 4 + (k + 1) % 4, (i + 1) * 4 + (k + 1) % 4, (i + 1) * 4 + k))
    n = len(p); F += [(0, 3, 2, 1), ((n - 1) * 4, (n - 1) * 4 + 1, (n - 1) * 4 + 2, (n - 1) * 4 + 3)]; o = S.mesh(nm, V, F, m, None, rest=False); bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); bm.to_mesh(o.data); bm.free(); o.data.set_sharp_from_angle(angle=math.radians(40)); return o
strip("rdeck", -RW, RW, -.012, .07, STEEL); [strip("redge", s * RW - .07, s * RW + .07, .05, .26, ORG) for s in (-1, 1)]
L_ = np.r_[0, np.cumsum(np.hypot(*np.diff(prof, axis=0).T))]
def on(s): return Vector((np.interp(s, L_, prof[:, 0]), 0, np.interp(s, L_, prof[:, 1])))
def nrm(s): d = (on(s + .02) - on(max(s - .02, 0))).normalized(); return Vector((d.z, 0, -d.x)) if d.x < 0 else Vector((-d.z, 0, d.x))
bm = bmesh.new()
for k in range(1, 26):                                   # 防滑橫條
    s = .45 + k * .36
    if s < L_[-1] - .2: a = on(s) + nrm(s) * .004; cyl(bm, a + Vector((0, -RW + .1, 0)), a + Vector((0, RW - .1, 0)), .018, seg=6)
ob_from("rgrip", bm, STEEL)
for k in range(12):                                      # 坡口斜紋
    y = -RW + k * (2 * RW / 12); w_ = 2 * RW / 12
    if k % 2 == 0: S.mesh("hz", [Vector((0, y, JS.ZR - .004)), Vector((0, y + w_, JS.ZR - .004)), on(.34) + Vector((0, y + w_ - .12, .006)), on(.34) + Vector((0, y - .12 if k else y, .006))], [(0, 1, 2, 3)], WHT, None, rest=False)
    S.mesh("hf", [(.012, y, JS.ZR - .02), (.012, y + w_, JS.ZR - .02), (.012, y + w_ - .10, JS.ZR - .26), (.012, y - .10, JS.ZR - .26)], [(0, 1, 2, 3)], WHT if k % 2 else ORG, None, rest=False)
bm = bmesh.new()
for sy in (-1, 1):
    y = sy * (RW - .1); XS = [-.12, -1.5, -2.9, -4.3, -5.7, -7.0]
    for i, x in enumerate(XS):
        z = float(np.interp(-x, -prof[:, 0], prof[:, 1])) - .12
        if z > .15: cyl(bm, (x, y, 0), (x, y, z), .07, seg=12)
        if i < len(XS) - 1:
            z2 = float(np.interp(-XS[i + 1], -prof[:, 0], prof[:, 1])) - .12
            if z2 > .1: cyl(bm, (x, y, .1), (XS[i + 1], y, z2), .042, seg=10)
            if z2 > .3: cyl(bm, (x, y, z), (XS[i + 1], y, .1), .042, seg=10)
    cyl(bm, (0, y, .08), (-7.2, y, .08), .06, seg=12)
for x in (-.12, -2.9, -5.7): cyl(bm, (x, -RW, .1), (x, RW, .1), .05, seg=10)
ob_from("rtruss", bm, ORG, True)
# ============================================================ 校車一排、卡車
NB = 56; bus_x = lambda i: JS.X1 + JS.BUSW / 2 + i * JS.PITCH
MOFF, MON = CJ.bus_mats(False), CJ.bus_mats(True); BOFF = CJ.bus_mesh(MOFF); BONN = BOFF.copy()
for i, m_ in enumerate(MON): BONN.materials[i] = m_
print("BUS verts", len(BOFF.vertices), round(time.time() - T00, 1)); BV = np.zeros(len(BOFF.vertices) * 3, "f"); BOFF.vertices.foreach_get("co", BV); BV = BV.reshape(-1, 3).astype(float)
DOFF, DON = CJ.flat("num", (.93, .93, .90), .6), CJ.flat("numon", (.03, 1., .09), .5, 0, 1.5)
BUS, NUM = [], []
def digits(s, size, m, nm="num"):
    cu = bpy.data.curves.new(nm, "FONT"); cu.body, cu.size, cu.align_x, cu.align_y, cu.offset, cu.extrude = s, size, "CENTER", "CENTER", size * .028, .004; o = bpy.data.objects.new(nm, cu); sc.collection.objects.link(o); me = bpy.data.meshes.new_from_object(o); bpy.data.objects.remove(o); me.materials.clear(); me.materials.append(m); o = bpy.data.objects.new(nm, me); sc.collection.objects.link(o); return o
for i in range(NB):
    o = bpy.data.objects.new(f"bus{i + 1}", BOFF); sc.collection.objects.link(o); o.location = (bus_x(i), 0, 0); BUS.append(o)
    n = digits(str(i + 1), .92, DOFF); n.location = (bus_x(i), CJ.YF - .022, 2.09); n.rotation_euler = (math.pi / 2, 0, 0); n.material_slots[0].link = "OBJECT"; NUM.append(n)
POOL = []
for k in range(5):
    m1, m2 = BOFF.copy(), BONN.copy(); o = bpy.data.objects.new(f"crushed{k}", m1); sc.collection.objects.link(o); POOL.append((o, m1, m2))
TK = CJ.MonsterTruck(); PLIST = [o for o in TK.e.children_recursive]
# ============================================================ 碎玻璃、弧線、數字牌
NG = 620; gr = np.random.default_rng(3); GB = np.stack([gr.uniform(-1, 1, NG), gr.uniform(0, 1, NG), gr.uniform(0, 1, NG)], 1); GVV = np.stack([gr.normal(0, .8, NG) + .5, -1.4 - 2.6 * gr.random(NG) ** 1.6, gr.normal(1.2, 1.3, NG)], 1); GAX = gr.normal(size=(NG, 3)); GAX /= np.linalg.norm(GAX, axis=1, keepdims=True); GSP = gr.uniform(-9, 9, NG); GSZ = .025 + .060 * gr.random(NG) ** 2.2; TRI = np.array([(-.6, -.4, 0), (.7, -.5, 0), (.1, .8, 0)])
GLM = CJ.flat("shard", (.55, .72, .80), .06, 0, .25, 1.); SH = fastmesh("shards", np.zeros((NG * 3, 3)), np.arange(NG * 3).reshape(-1, 3), GLM, False)
ACOL = dict(jupiter=(1., .30, .02), earth=(.05, .42, 1.), moon=(1., .97, .88)); ARC = {}
for w in SIM:
    J = SIM[w]; ts = np.linspace(0, J.tl, 160); cu = bpy.data.curves.new("arc_" + w, "CURVE"); cu.dimensions = "3D"; sp = cu.splines.new("POLY"); sp.points.add(159); 
    for q, t in zip(sp.points, ts): p_ = J.air(t); q.co = (p_[0], 0, p_[1], 1)
    cu.bevel_depth = .1; cu.bevel_resolution = 3; cu.use_fill_caps = True; cu.materials.append(CJ.flat("arcm_" + w, ACOL[w], .5, 0, 1.6 if w == "moon" else 2.6)); o = bpy.data.objects.new("arc_" + w, cu); sc.collection.objects.link(o); o.visible_shadow = False; ARC[w] = o
BRD = {}
BVIEW = Vector((-20, -26.5, 23)); BPOS = {"jupiter": Vector((9.5, -9.0, 2.4)), "earth": Vector((25.5, -10.0, 3.4)), "moon": Vector((57, 3, 11.6))}; LEAD = {}
for w, size in (("jupiter", 3.6), ("earth", 5.2), ("moon", 10.)):
    e_ = B.empty("board_" + w); m_ = CJ.flat("bt_" + w, ACOL[w], .5, 0, 1.5); bk = CJ.flat("bk_" + w, (.012, .013, .016), .6); d = digits(str(COUNT[w]), size, m_, "bn_" + w); d.parent = e_; d.location = (0, size * .08, .03 * size)
    t_ = digits(w.upper(), size * .235, m_, "bl_" + w); t_.parent = e_; t_.location = (0, -size * .47, .03 * size); wd = max(size * .235 * .70 * len(w) + size * .16, size * (.72 * len(str(COUNT[w])) + .3)); bm = bmesh.new(); box(bm, (-wd / 2, -size * .68, -.02 * size), (wd / 2, size * .62, .012 * size), .008 * size, 2); o = ob_from("bb_" + w, bm, bk); o.parent = e_; o.visible_shadow = d.visible_shadow = t_.visible_shadow = False; BRD[w] = e_
    J = SIM[w]; q_ = (BVIEW - BPOS[w]).to_track_quat('Z', 'Y'); a_ = BPOS[w] + q_ @ (Vector((wd / 2, 0, 0)) if w == 'moon' else Vector((-wd * .3, size * .62, 0))); e2 = J.air(J.tl); b_ = Vector((e2[0], 0, e2[1])); r_ = dict(jupiter=.07, earth=.10, moon=.26)[w]; bm = bmesh.new(); cyl(bm, a_, b_, r_, seg=10); ball(bm, b_, r_ * 3.2, seg=16); LEAD[w] = ob_from('lead_' + w, bm, m_); LEAD[w].visible_shadow = False
# ============================================================ 鏡頭：每段一張表。(U, 跟車比例, 相機 xyz, 看向 xyz, 焦距)；跟車比例 1＝座標相對卡車，0＝世界座標
F1P = ((-18.6, -11.2, 7.4), (.2, .4, 5.3), 31)
def W(U, p, g, l): return (U, (0., *p, *g, l))
def R_(U, p, g, l): return (U, (1., *p, *g, l))
def blend(U, f, p, g, l): return (U, (f, *p, *g, l))
CAM = dict(
    A=[W(0, *F1P), W(.45, (-17.2, -11.4, 7.6), (3.4, 0, 6.2), 31), W(1.2, (-10.5, -12.5, 9.0), (13.5, 0, 9.4), 31), W(UA, (-1.5, -14.5, 11.5), (25.2, 0, 13.6), 31)],
    B=[W(UA, (3.5, -21.5, 6.4), (-3.2, 0, 3.7), 32), W(UA + .9, (11.0, -20.5, 7.0), (7.6, 0, 4.9), 32), W(UA + 1.9, (22.5, -16.5, 6.6), (22.0, 0, 4.4), 33), W(UA + 2.5, (25.6, -15.4, 5.9), (26.4, -.6, 3.4), 31), W(UB, (28.0, -16.0, 6.2), (28.8, -.6, 3.8), 31)],
    C=[R_(UB, (12.5, -16.5, -5.5), (-3.0, 0, -7.0), 21.5), R_(UC, (9.0, -18.5, -3.0), (-3.4, 0, -7.4), 22)],
    D=[W(UC, (1.8, -19.0, 5.8), (-4.6, 0, 3.6), 32), W(UC + .9, (8.2, -16.0, 5.9), (5.6, 0, 4.0), 33), W(UC + 1.45, (10.8, -15.4, 5.9), (11.6, -.6, 3.5), 31), W(UD, (12.6, -15.8, 6.1), (13.5, -.6, 3.6), 31)],
    E=[W(UD, (147.5, -26, 11.5), (132.5, 0, 11.0), 30), W(ULM - .35, (150.5, -18.5, 7.8), (145.6, 0, 6.0), 31), W(ULM + .1, (149.2, -15.6, 6.0), (149.0, -.6, 3.7), 30), W(ULM + .75, (149.6, -15.8, 5.9), (150.7, -.6, 3.6), 27.5), W(UFZ, (149.4, -16.2, 6.3), (150.9, -.6, 3.7), 27),
       W(UFZ + .45, (128, -17, 13), (150, 0, 6), 32), W(UBACK - .35, (16, -31, 25.5), (72, 0, 9.5), 30), W(UBACK + .15, (-20, -29, 21.5), (28, -4.5, 10.6), 29), W(UREW, (-22.0, -28, 20.8), (27, -4.5, 10.6), 29), W(UREW + 1.6, (-20.5, -18.5, 15.2), (22, 0, 9.6), 30), W(UEND - .55, (-16.8, -10.8, 7.9), (3.4, 0, 5.7), 31), W(UEND, *F1P)])
CUTS = [("A", 0, UA), ("B", UA, UB), ("C", UB, UC), ("D", UC, UD), ("E", UD, 99)]
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 40000
fl = bpy.data.lights.new("fill", "AREA"); fl.size = 7; FL = bpy.data.objects.new("fill", fl); sc.collection.objects.link(FL); fl.use_shadow = False
# 橡皮筋：弧線與牌子在「看三條弧線」那段出現
BVIEW = Vector((-20, -26.5, 23))
for w in SIM:
    J = SIM[w]; tb = J.tl * (.52 if w == "moon" else .55); p_ = J.air(tb); q = Vector((p_[0], 0, p_[1]))
    q = BPOS[w]; BRD[w].location = q; BRD[w].rotation_euler = (BVIEW - q).to_track_quat("Z", "Y").to_euler()
LASTW = [None]; WI = {}
for w, J in SIM.items(): d = J.Ds[-1]; xs = J.x0 + (np.arange(len(d)) + .5) * J.cell; WI[w] = [i for i in range(NB) if d[(xs > bus_x(i) - 1.22) & (xs < bus_x(i) + 1.22)].max(initial=0) > .01][:5]
print("CRUSH", {w: [i + 1 for i in v] for w, v in WI.items()})
GK = np.exp(-.5 * (np.arange(-6, 7) * .1 / .22) ** 2); GK /= GK.sum(); from numpy.lib.stride_tricks import sliding_window_view as swv
def goto(fr):
    U = min(max((fr - 1) / FPS, 0), UEND); w, t = clock(U); J = SIM[w]
    if w != LASTW[0]:
        for k, c in ENV.items(): c.hide_render = c.hide_viewport = k != w; SUNS[k].hide_render = k != w
        sc.world = WORLD[w]; sc.view_settings.exposure = EXPO[w]; LASTW[0] = w
    c, th, sf, sr = J.state(t); TK.e.location = (c[0], 0, c[1]); TK.e.rotation_euler = (0, -th, 0); TK.update(sf, sr, J.dist(t) / JS.RT)
    # 校車：飛過去的亮燈；落點那幾台換成會壓扁的
    back = c[0] - WB2 - JS.RT; x0, cell, D = J.crush(t); hot = WI[w] if D.max() > 0 else []; xs = x0 + (np.arange(len(D)) + .5) * cell; Dm = swv(np.pad(D, 2, mode="edge"), 5).max(1); Ds = np.maximum(np.convolve(Dm, GK, "same"), D)
    for i in range(NB):
        on_ = i < COUNT[w] and back > bus_x(i) + JS.BUSW / 2 and t > 0; BUS[i].data = BONN if on_ else BOFF; BUS[i].hide_render = i in hot; NUM[i].material_slots[0].material = DON if on_ else DOFF; NUM[i].hide_render = False
    for k, (o, m1, m2) in enumerate(POOL):
        o.hide_render = k >= len(hot)
        if k < len(hot):
            i = hot[k]; me = m2 if i < COUNT[w] else m1; o.data = me; o.location = (bus_x(i), 0, 0); dv = np.interp(BV[:, 0] + bus_x(i), xs, Ds); V = CJ.crush(BV, dv); me.vertices.foreach_set("co", V.astype("f").ravel()); me.update()
            j = int((bus_x(i) - x0) / cell)
            if D[max(j - 6, 0):j + 7].max() > .015: NUM[i].hide_render = True
    # 碎玻璃：每片從自己那台車頂壓到 5 公分的時刻飛出去，照當地重力落下
    if hot:
        W_ = np.full((NG, 3, 3), -99.); hh = hot[:4]; bi = np.array([hh[q % len(hh)] for q in range(NG)])
        for i in hh:
            j = int((bus_x(i) - J.x0) / J.cell); col = J.Ds[:, max(j - 6, 0):j + 7].max(1); n_ = int(np.argmax(col > .015)); ti = J.R[n_, 0] if col.max() > .015 else 1e9; s_ = t - ti; q = bi == i
            if s_ > 0:
                p0 = np.stack([bus_x(i) + GB[q, 0] * 1.0, np.full(q.sum(), CJ.YF - .03), 1.72 + GB[q, 2] * .75], 1); p_ = p0 + GVV[q] * s_; p_[:, 2] -= .5 * J.g * s_ * s_; a = GSP[q] * s_; ax = GAX[q]; sz = GSZ[q] * min(1, s_ / .003)
                for v_ in range(3):
                    r0 = TRI[v_]; r_ = np.cos(a)[:, None] * r0 + np.sin(a)[:, None] * np.cross(ax, r0) + ((1 - np.cos(a)) * (ax @ r0))[:, None] * ax; W_[q, v_] = p_ + r_ * sz[:, None]
                W_[q, :, 2] = np.maximum(W_[q, :, 2], .02)
        SH.data.vertices.foreach_set("co", W_.astype("f").ravel()); SH.data.update(); SH.hide_render = False
    else: SH.hide_render = True
    # 弧線
    show = pulse(U, UFZ + .5, UREW + .9, .5)
    for k, o in ARC.items():
        live = k == w; full = show if w == "moon" else 0; th_ = max(.045 * (1 if live and t > 0 else 0), (.17 if k != "moon" else .24) * full); o.hide_render = bool(th_ < .004); th_ = float(th_); o.data.bevel_depth = th_; o.data.bevel_factor_end = 1. if (full > .01 and k != w) else min(max(t / SIM[k].tl, .001), 1.)
        for ch in list(BRD[k].children) + [LEAD[k]]: ch.hide_render = bool(full < .3)
        BRD[k].scale = [max(full, .001)] * 3
    # 鏡頭
    s = next(a for a, u0, u1 in CUTS if u0 <= U < u1); v = pchip([a for a, _ in CAM[s]], [b for _, b in CAM[s]], U); a = Vector((c[0], 0, c[1])) * float(v[0]); p, g, lens = Vector(v[1:4]) + a, Vector(v[4:7]) + a, float(v[7]); D_ = (g - p).length
    sh = math.sin(math.pi * U / UEND) ** .5 if 0 < U < UEND else 0; n = Vector((mnoise.noise((U * .9, 0, 3)), mnoise.noise((U * .9, 5, 3)), mnoise.noise((U * .9, 9, 3)))) * .0045 * D_ * sh
    ti = t - J.tl; kick = math.exp(-ti / .12) * math.sin(ti * 55) * .010 * D_ if ti > 0 and U < UFZ + .5 else 0
    cam.location = p; cam.rotation_euler = (g + n + Vector((0, 0, kick)) - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; cam.data.clip_start = .25; tr = (Vector((c[0], 0, c[1])) - p).length
    near = 1 - s01((tr - 14) / 22); cam.data.dof.use_dof = True; cam.data.dof.focus_distance = tr; cam.data.dof.aperture_fstop = lerp(14, 1.6, near); FL.location = p + Vector((-3, -1, 3)); FL.rotation_euler = (g - FL.location).to_track_quat("-Z", "Y").to_euler(); fl.energy = dict(moon=230, earth=500, jupiter=700)[w] * min(1.6, (tr / 14) ** 2); fl.color = dict(moon=(.75, .85, 1), earth=(1, .93, .85), jupiter=(1, .82, .66))[w]
    return w, round(t, 3), [round(float(q), 2) for q in c]
WB2 = JS.WB / 2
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
r.use_motion_blur = False
try:
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers"); hs = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
    hs.inputs["Saturation"].default_value = P.get("sat", 1.14)
    for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.5), ("Strength", .25), ("Size", .5)): gl.inputs[k_].default_value = v_
    ng.links.new(rl.outputs["Image"], hs.inputs["Image"]); ng.links.new(hs.outputs[0], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], go_.inputs[0]); r.use_compositing = True
except Exception as ex: print("COMP 失敗", ex)
sc.frame_start, sc.frame_end = 1, OUT_END; r.image_settings.file_format = "PNG"
bpy.app.driver_namespace["goto"] = goto
print("BUILD sec", round(time.time() - T00, 1))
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
print("DONE")
