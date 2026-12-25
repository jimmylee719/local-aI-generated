"""巨石滾過汽水罐海（Wrecktonic，2026-12-25）：同一顆直徑 1 公尺、1.4 公噸的花崗岩球，用 7、14、21 km/h 滾進一整片空鋁罐，壓扁幾個才停。
- **只改一個變數**：三條滑道坡度一樣，只有起跑高度不同（高度照能量守恆反推，出口速度剛好 1:2:3）。
- **罐子**：六角密排，每個罐子一個高度值。平均壓潰力照薄壁圓筒公式 6.08·Y·t^1.5·D^0.5（約 450 N），彈塑性：往下壓才耗能，壓過就不回彈。
- **石頭**：滾動不打滑；減速 = 前半邊罐子的反作用力矩 ÷（1.4·M·R），下沉用垂直方向的力平衡，步長 1/4000 秒。
- 468 格：A 7 km/h（正面）｜剪接｜B 14 km/h（側跟）｜剪接｜C 21 km/h（石頭追著鏡頭跑）→ 升高俯看三條壓痕（1:4:8 的長條圖）→ 整段倒帶回第 1 格。
用法：Blender -b --factory-startup -noaudio -P world_phys_boulder_cans.py -- params.json outdir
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
G = 9.81
R = 0.5; RHO = 2700.0; MASS = RHO * 4 / 3 * math.pi * R ** 3          # 花崗岩
CD, CH, CMIN = .0662, .122, .020                                      # 罐子直徑、高、壓到底的高度 m
FCAN = 6.08 * 300e6 * (.097e-3) ** 1.5 * CD ** .5                     # 平均壓潰力 N（Alexander 1960）
KMH = P.get("kmh", [7, 14, 21]); V0 = [k / 3.6 for k in KMH]
LANE = [-1.36, 0.0, 1.36]; FL, FW = P.get("field", 13.6), 2.06
PIT = CD * 1.004; KEL = 9e5; HZ = 240; DT = 1 / 4800
_x, _y, _r, x = [], [], 0, PIT / 2 + .002
while x < FL - PIT / 2:
    q = np.arange(-FW + PIT / 2 + (PIT / 2 if _r % 2 else 0), FW - PIT / 2 + 1e-6, PIT); _x += [x] * len(q); _y += list(q); x += PIT * math.sqrt(3) / 2; _r += 1
CX, CY = np.array(_x), np.array(_y); NC = len(CX)
# 滑道：直坡 → 圓弧 → 平的一小段，出口 x = 0，檯面高 = 罐頂
TH = math.radians(33); ARC = 2.6; FLAT = .35
def surf(s):
    """沿檯面從出口往回量 s：回傳 (x, z, 坡度角)。"""
    if s < FLAT: return -s, CH, 0.0
    a = (s - FLAT) / ARC
    if a < TH: return -FLAT - ARC * math.sin(a), CH + ARC * (1 - math.cos(a)), a
    d = s - FLAT - ARC * TH; return -FLAT - ARC * math.sin(TH) - d * math.cos(TH), CH + ARC * (1 - math.cos(TH)) + d * math.sin(TH), TH
def center(s): x, z, a = surf(s); return x + R * math.sin(a), z + R * math.cos(a), a
def start_s(v):
    need = CH + R + .7 * v * v / G; lo, hi = 0.0, 12.0
    for _ in range(60):
        m = (lo + hi) / 2; lo, hi = (m, hi) if center(m)[1] < need else (lo, m)
    return lo
S0 = [start_s(v) for v in V0]
def run(i):
    """一條滑道：從放手開始，回傳每 1/HZ 秒的 (球心 x, z, 滾角) 和碰過的罐子高度。"""
    rows = []; s, u = S0[i], 1e-4; t = 0.0; ang = 0.0; n = 0; every = int(1 / DT / HZ)
    while s > 0:
        x0, z0, a = center(s); ds = 1e-4; dc = math.dist(center(s)[:2], center(max(0, s - ds))[:2]) / ds if s > ds else 1.0      # 球心走的長度 ÷ 檯面長度
        if n % every == 0: rows.append((x0, z0, ang))
        u += G * math.sin(a) / 1.4 * DT; s -= u * DT / dc; ang += u * DT / R; t += DT; n += 1
    edge = t; idx = np.nonzero(np.abs(CY - LANE[i]) < R * .8)[0]; X, Y = CX[idx], CY[idx] - LANE[i]; h = np.full(len(idx), CH); H = []; hist0 = len(rows)
    x, z, vx, vz = 0.0, CH + R, u, 0.0
    while vx > 0 and x < FL - .3:
        if n % every == 0: rows.append((x, z, ang)); H.append(h.astype(np.float32).copy())
        dx = X - x; q = R * R - dx ** 2 - Y ** 2; k = np.nonzero(q > 0)[0]; low = z - np.sqrt(q[k]); f = KEL * np.maximum(0, h[k] - low); fy = np.where(low > CMIN, FCAN, FCAN + (CMIN - low) * 8e6)
        yl = f > fy; h[k[yl]] = low[yl] + fy[yl] / KEL; f = np.minimum(f, fy)
        vx -= float((f * dx[k]).sum()) / (1.4 * MASS * R) * DT; vz += (float(f.sum()) / MASS - G - 6 * vz) * DT if x > 0 else 0; x += vx * DT; z += vz * DT; ang += vx * DT / R; t += DT; n += 1
    rows.append((x, z, ang)); H.append(h.astype(np.float32).copy())
    return dict(rows=np.array(rows), edge=edge, stop=t, idx=idx, H=np.array(H), n0=hist0, v=u, x=x, E=.7 * MASS * u * u, W=float(((CH - h) * FCAN).sum()))
SIM = [run(i) for i in range(3)]
HIT = .010                                                             # 矮了 1 公分以上才算壓扁
def crushed(s, k): return int(((CH - s["H"][k]) > HIT).sum())
# 電影時間：第 2、3 顆等前一顆停了再放；第 3 顆碰到罐子時慢動作；停下 → 俯看 → 倒帶
REL = [-.30]; g1, g2 = P.get("gaps", [.85, 1.0])
REL.append(REL[0] + SIM[0]["stop"] + g1 - SIM[1]["edge"]); REL.append(REL[1] + SIM[1]["stop"] + g2 - SIM[2]["edge"])
ED = [REL[i] + SIM[i]["edge"] for i in range(3)]; ST = [REL[i] + SIM[i]["stop"] for i in range(3)]
SLO = P.get("slow", [.0, .23, .096])                                   # 提早多少秒進慢動作、慢動作蓋住的物理秒數、倍率
TOT = OUT_END / FPS; REW = P.get("rewind", 3.5)
pa, pb = ED[2] - SLO[0], ED[2] - SLO[0] + SLO[1]
ua = pa; ub = ua + SLO[1] / SLO[2]; uc = ub + ST[2] - pb; UR = TOT - REW
def pt_of(U):
    if U <= ua: return U
    if U <= ub: return pa + (U - ua) * SLO[2]
    if U <= uc: return pb + U - ub
    if U <= UR: return ST[2] + .01
    k = min(1.0, (U - UR) / REW); return ST[2] * (1 - (.65 * s01(k) + .35 * (1 - (1 - k) ** 2)))
def U_of(pt): return next(u for u in np.arange(0, UR, .01) if pt_of(u) >= pt)
def ball_at(i, pt):
    s = SIM[i]; k = min(len(s["rows"]) - 1.0, max(0.0, (pt - REL[i]) * HZ)); a = int(k); b = min(a + 1, len(s["rows"]) - 1); v = s["rows"][a] * (1 - k + a) + s["rows"][b] * (k - a)
    t = pt - ST[i]; w = .012 * math.exp(-t * 5) * math.sin(t * 11) if t > 0 else 0.0      # 停下時的小回彈
    return float(v[0]) + w, float(v[1]), float(v[2]) + w / R
def cans_at(i, pt): s = SIM[i]; return min(len(s["H"]) - 1, max(-1, int((pt - REL[i]) * HZ) - s["n0"]))
CNT = [crushed(s, -1) for s in SIM]
STATS.update(boulder_kg=round(MASS), f_can=round(FCAN), j_per_can=round(FCAN * (CH - CMIN), 1), field_cans=NC, kmh=[round(s["v"] * 3.6, 2) for s in SIM], drop_m=[round(center(S0[i])[1] - CH - R, 2) for i in range(3)],
             cans=CNT, ratio=[round(c / CNT[0], 2) for c in CNT], trail_m=[round(s["x"], 2) for s in SIM], energy_j=[round(s["E"]) for s in SIM], work_j=[round(s["W"]) for s in SIM],
             edge_out=[round(float(U_of(e)), 2) for e in ED], stop_out=[round(float(U_of(e)), 2) for e in ST], hero=[round(uc, 2), round(UR, 2)])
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
def named(N_, nm, dt):
    n_ = N_.new("GeometryNodeInputNamedAttribute"); n_.data_type = dt; n_.inputs["Name"].default_value = nm
    return next(o for o in n_.outputs if o.enabled and o.type == {"FLOAT_VECTOR": "VECTOR", "INT": "INT"}.get(dt, "VALUE"))
def gn_pick(name, src_coll):
    """點雲 → 實例；點上的 idx 選集合裡第幾個網格（照名稱排序），rot、scl 是向量。"""
    me = bpy.data.meshes.new(name); ob = bpy.data.objects.new(name, me); C_W.objects.link(ob); ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    for io in ("INPUT", "OUTPUT"): ng.interface.new_socket("Geometry", in_out=io, socket_type="NodeSocketGeometry")
    N_, L = ng.nodes, ng.links; gi, go = N_.new("NodeGroupInput"), N_.new("NodeGroupOutput"); ci = N_.new("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = src_coll
    ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    ip = N_.new("GeometryNodeInstanceOnPoints"); ip.inputs["Pick Instance"].default_value = True; e = N_.new("FunctionNodeEulerToRotation")
    L.new(named(N_, "rot", "FLOAT_VECTOR"), e.inputs[0]); L.new(gi.outputs[0], ip.inputs["Points"]); L.new(ci.outputs[0], ip.inputs["Instance"]); L.new(e.outputs[0], ip.inputs["Rotation"])
    L.new(named(N_, "scl", "FLOAT_VECTOR"), ip.inputs["Scale"]); L.new(named(N_, "idx", "INT"), ip.inputs["Instance Index"]); L.new(ip.outputs[0], go.inputs[0]); ob.modifiers.new(name, "NODES").node_group = ng; return ob
def fill(ob, pos, rot, scl, idx, col, scf=None):
    me = ob.data; me.clear_geometry(); n = len(pos)
    if n:
        me.vertices.add(n); me.vertices.foreach_set("co", np.asarray(pos, np.float32).ravel())
        for nm, dt, v, key, ty in (("rot", "FLOAT_VECTOR", rot, "vector", np.float32), ("scl", "FLOAT_VECTOR", scl, "vector", np.float32), ("idx", "INT", idx, "value", np.int32), ("col", "FLOAT_COLOR", col, "color", np.float32), ("scuff", "FLOAT", np.zeros(n) if scf is None else scf, "value", np.float32)):
            a = me.attributes.new(nm, dt, "POINT"); a.data.foreach_set(key, np.asarray(v, ty).ravel())
    me.update(); ob.update_tag()

# ============================================================ 汽水罐：10 種壓扁程度 × 3 種皺法
def can_mats():
    m = bpy.data.materials.new("can_body"); m.use_nodes = True; N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED")
    uv = N_.new("ShaderNodeUVMap"); sp = N_.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs[0], sp.inputs[0]); at_ = N_.new("ShaderNodeAttribute"); at_.attribute_type = "INSTANCER"; at_.attribute_name = "col"
    def mth(op, a, b_=0.0, cl=False):
        x = N_.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
        for i, v in enumerate((a, b_)): (L.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
        return x.outputs[0]
    def mix(f, A, B):
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; L.new(f, x.inputs["Factor"]); S = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S, (A, B)): (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    U_, V_ = sp.outputs["X"], sp.outputs["Y"]; wave = mth("ADD", mth("MULTIPLY", mth("SINE", mth("MULTIPLY", U_, 12.566)), .10), .52)
    band = mth("LESS_THAN", mth("ABSOLUTE", mth("SUBTRACT", V_, wave)), .085); thin = mth("LESS_THAN", mth("ABSOLUTE", mth("SUBTRACT", V_, mth("SUBTRACT", wave, .15))), .018)
    low_ = mth("LESS_THAN", mth("ABSOLUTE", mth("SUBTRACT", V_, .185)), .075); band = mth("MAXIMUM", band, low_)
    bare = mth("MAXIMUM", mth("LESS_THAN", V_, .075), mth("GREATER_THAN", V_, .885))
    c = mix(mth("MAXIMUM", band, thin), (.86, .86, .86), at_.outputs["Color"]); c = mix(bare, c, (.74, .75, .77)); cr_ = N_.new("ShaderNodeAttribute"); cr_.attribute_name = "crease"; mu = N_.new("ShaderNodeMix"); mu.data_type = "RGBA"; mu.blend_type = "MULTIPLY"; mu.inputs["Factor"].default_value = 1; Su = [q for q in mu.inputs if q.type == "RGBA"]; L.new(c, Su[0]); L.new(cr_.outputs["Fac"], Su[1]); L.new(next(q for q in mu.outputs if q.type == "RGBA"), b.inputs["Base Color"])
    L.new(mth("SUBTRACT", .60, mth("MULTIPLY", mth("MAXIMUM", band, thin), .25)), b.inputs["Metallic"]); b.inputs["Roughness"].default_value = .30; b.inputs["Coat Weight"].default_value = .25
    al = bpy.data.materials.new("can_lid"); al.use_nodes = True; N2, L2 = al.node_tree.nodes, al.node_tree.links; b2 = next(n for n in N2 if n.type == "BSDF_PRINCIPLED")
    a2 = N2.new("ShaderNodeAttribute"); a2.attribute_type = "INSTANCER"; a2.attribute_name = "col"; sf = N2.new("ShaderNodeAttribute"); sf.attribute_type = "INSTANCER"; sf.attribute_name = "scuff"
    tc = N2.new("ShaderNodeTexCoord"); no = N2.new("ShaderNodeTexNoise"); no.inputs["Scale"].default_value = 120; no.inputs["Detail"].default_value = 4; mp = N2.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, .22, 1); L2.new(tc.outputs["Object"], mp.inputs[0]); L2.new(mp.outputs[0], no.inputs["Vector"])
    ad = N2.new("ShaderNodeMath"); ad.operation = "MULTIPLY_ADD"; ad.use_clamp = True; L2.new(sf.outputs["Fac"], ad.inputs[0]); ad.inputs[1].default_value = P.get("scuff", 4.7); sb = N2.new("ShaderNodeMath"); sb.operation = "MULTIPLY"; L2.new(no.outputs["Fac"], sb.inputs[0]); sb.inputs[1].default_value = -7.4; L2.new(sb.outputs[0], ad.inputs[2])
    mx = N2.new("ShaderNodeMix"); mx.data_type = "RGBA"; L2.new(ad.outputs[0], mx.inputs["Factor"]); S2 = [q for q in mx.inputs if q.type == "RGBA"]; L2.new(a2.outputs["Color"], S2[0]); S2[1].default_value = (.80, .81, .83, 1); L2.new(next(q for q in mx.outputs if q.type == "RGBA"), b2.inputs["Base Color"])
    mr_ = N2.new("ShaderNodeMapRange"); L2.new(ad.outputs[0], mr_.inputs[0]); mr_.inputs["To Min"].default_value = .45; mr_.inputs["To Max"].default_value = .85; L2.new(mr_.outputs[0], b2.inputs["Metallic"]); b2.inputs["Roughness"].default_value = .38
    tab = mat("can_tab", (.62, .63, .65), .32, .95); hole = mat("can_mark", (.36, .37, .39), .45, .8); return [m, al, tab, hole, mat("can_rim", (.78, .79, .81), .28, .85)]
CAN_M = can_mats(); K = 10; NV = 4
def can_mesh(name, h, var, seg, hi):
    c = (CH - h) / (CH - CMIN); q = lerp(1, .35, c ** 3); b0, b1 = .008 * q, .015 * q; body = h - b0 - b1; HN, HL = 8, .099 / 8; mf = max(0.0, (.099 - body) / (HL * .9)); rnd = random.Random(var * 7 + 1)
    order = {3: sorted(range(HN), key=lambda j: abs(j - 2.2)), 0: sorted(range(HN), key=lambda j: -j), 1: sorted(range(HN), key=lambda j: abs(j - 4.3)), 2: sorted(range(HN), key=lambda j: j)}[var]; fo = [0.0] * HN
    for r_, j in enumerate(order): fo[j] = min(1.0, max(0.0, mf - r_))
    rings = [(.020, .004 * q, .02), (.0245, 0.0, .03), (CD / 2, b0, .07)]; z = b0
    lo = [(CD / 2, 0, 0)]
    for j in range(1, HN + 1):
        z += HL * (1 - .9 * fo[j - 1]); a = (fo[j - 1] + (fo[j] if j < HN else fo[j - 1])) / 2 if j < HN else fo[j - 1] * .4
        if a < .01 and j < HN and not (0 < j < HN and (fo[j - 1] > 0 or fo[j] > 0)): continue
        rings.append((CD / 2 + (.0030 if j % 2 else -.0058) * a, z, .07 + .81 * j / HN, a, j))
    rings += [(.0285, z + b1 * .72, .93), (.0290, z + b1, .95), (.0280, z + b1, .96), (.0262, z + b1 - .0045 * q, .97)]; nlid = len(rings) - 3
    if rings[-4][2] < .9: nlid = len(rings) - 3
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); crl = bm.verts.layers.float.new("crease"); prev = None; ph0 = rnd.uniform(0, 6.28); tilt = (.10 + .20 * rnd.random()) * c; top = None; allr = []
    for ri, rg in enumerate(rings):
        rr, zz, v = rg[:3]; a, j = (rg[3], rg[4]) if len(rg) > 3 else (0, 0); ring = []
        for s in range(seg):
            f = 2 * math.pi * s / seg; rad = rr + .0017 * a * math.cos(4 * f + ph0 + (math.pi if j % 2 else 0)); x = rad * math.cos(f); y = rad * math.sin(f); w_ = bm.verts.new((x, y, max(0.0, zz + tilt * x * min(1, v * 1.1) + ((.0046 * math.sin(2 * f + ph0) + .0016 * math.sin(3 * f + ph0 * 2)) * c if v > .9 else 0)))); w_[crl] = 1 - (.62 * a if j % 2 == 0 else 0); ring.append(w_)
        if prev:
            for s in range(seg):
                fc = bm.faces.new((prev[0][s], prev[0][(s + 1) % seg], ring[(s + 1) % seg], ring[s])); fc.material_index = (4 if ri - nlid < 2 else 1) if ri >= nlid else 0
                for l, (uu, vv) in zip(fc.loops, ((s, prev[1]), (s + 1, prev[1]), (s + 1, v), (s, v))): l[uvl].uv = (uu / seg, vv)
        prev = (ring, v); allr.append(ring)
    bm.faces.new(prev[0]).material_index = 1; bm.faces.new(allr[0][::-1]).material_index = 1
    if hi and c < .55:                     # 拉環、開口
        zt = h - .0045 * q; T_ = Matrix.Translation((0, 0, zt + tilt * 0)) @ Matrix.Rotation(-math.atan(tilt), 4, "Y")
        def ringf(cx, a0, b0_, a1, b1_, z0, z1, mi, n=14):      # 橢圓環：外圈 a0×b0、內圈 a1×b1；z1 > z0 就有厚度
            vv = [[bm.verts.new(T_ @ Vector((cx + a_ * math.cos(6.2832 * k_ / n), b_ * math.sin(6.2832 * k_ / n), z_))) for k_ in range(n)] for a_, b_, z_ in ((a0, b0_, z0), (a0, b0_, z1), (a1, b1_, z1), (a1, b1_, z0))]
            for p_, q_ in ((0, 1), (1, 2), (2, 3)):
                for k_ in range(n): bm.faces.new((vv[p_][k_], vv[p_][(k_ + 1) % n], vv[q_][(k_ + 1) % n], vv[q_][k_])).material_index = mi
        ringf(.0125, .0100, .0082, .0090, .0072, .0002, .0008, 3)                      # 開口刻線
        ringf(-.0068, .0125, .0072, .0062, .0040, .0010, .0026, 2); ringf(.0030, .0060, .0062, .0001, .0001, .0010, .0024, 2)      # 拉環：後半有洞、前半壓在開口上
        ringf(.0010, .0024, .0024, .0001, .0001, .0024, .0034, 4, 8)                   # 鉚釘
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); me = ob_from(name, bm, CAN_M, data=True); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    try: me.set_sharp_from_angle(angle=math.radians(38 if c > .02 else 50))
    except Exception: pass
    return me
def can_coll(name, seg, hi):
    cl = bpy.data.collections.new(name)
    for k in range(K):
        for v in range(NV): o = bpy.data.objects.new(f"{name}_{k:02d}_{v}", can_mesh(f"{name}_{k:02d}_{v}", CH - (CH - CMIN) * k / (K - 1), v, seg, hi)); cl.objects.link(o)
    return cl
CUTY, CUTOBJ = P.get("cuty", .125), []
CAN_HI, CAN_LO = gn_pick("cans_hi", can_coll("canh", 20, True)), gn_pick("cans_lo", can_coll("canl", 10, False))
rng = np.random.default_rng(5)
C_YAW = rng.uniform(0, 6.28, NC); C_VAR = rng.integers(0, NV, NC); C_TL = rng.normal(0, 1, (NC, 2)); LCOL = [hexc(c) for c in P.get("lane_cols", ["#2fa51f", "#f0301a", "#0a6fe0"])]
C_COL = np.ones((NC, 4)); _ln = np.argmin(np.abs(CY[:, None] - np.array(LANE)[None]), 1); C_COL[:, :3] = np.array(LCOL)[_ln]; C_COL[:, :3] *= rng.uniform(.88, 1.06, NC)[:, None]
_dy = CY - np.array(LANE)[_ln]; _a = -np.sign(_dy) * np.clip(np.abs(_dy) / .12, 0, 1); _b = .55 * np.ones(NC)      # 被球擠開：往外、往前倒（世界座標的軸，換到罐子自己的座標）
CEN2 = 1 + .85 * np.clip(1 - np.abs(_dy) / .19, 0, 1) ** .5
CENT = .88 * np.ones(NC)
LNX = _a * np.cos(C_YAW) + _b * np.sin(C_YAW); LNY = -_a * np.sin(C_YAW) + _b * np.cos(C_YAW)
# 棧板上的庫存罐（只畫外層）
PX, PR, PC, PCOL = [], [], [], []
PALLETS = [(-3.9, 3.5, 0), (-2.3, 3.65, 2), (-3.6, -3.7, 1), (-2.0, -3.55, 0), (4.2, -4.4, 1), (5.9, -4.3, 2)]
for (px, py, li) in PALLETS:
    for lay in range(P.get("layers", 9)):
        for i in range(16):
            for j in range(14):
                if 0 < i < 15 and 0 < j < 13 and lay < 8: continue
                PX.append((px + (i - 7.5) * .0675, py + (j - 6.5) * .0675, .155 + lay * .131)); PR.append((0, 0, random.uniform(0, 6.28))); PCOL.append((*LCOL[li], 1))
TB = []
for i, s_ in enumerate(SIM):
    hit = (CH - s_["H"]) > .03; ok = np.nonzero(hit.any(0))[0]; t0 = REL[i] + (s_["n0"] + hit.argmax(0)[ok]) / HZ; pick = rng.random(len(ok)) < .34; ok, t0 = ok[pick], t0[pick]; gi_ = s_["idx"][ok]; n = len(ok); sd = np.sign(CY[gi_] - LANE[i] + 1e-6)
    TB.append(np.column_stack([t0, CX[gi_] + .10, CY[gi_], rng.uniform(.3, 1.6, n), sd * rng.uniform(.3, 1.5, n), rng.uniform(1.0, 3.0, n), rng.uniform(-22, 22, (n, 3))]))
TB = np.concatenate(TB); TB_T = (TB[:, 5] + np.sqrt(TB[:, 5] ** 2 + 2 * G * .01)) / G
bm = bmesh.new(); _n = 14; _o, _q = [], []            # 拉環：長圓片，一頭有洞
for k_ in range(_n):
    a = 2 * math.pi * k_ / _n; _o.append((.0060 * math.copysign(1, math.cos(a)) + .0068 * math.cos(a), .0072 * math.sin(a))); _q.append((.0052 + .0042 * math.cos(a), .0044 * math.sin(a)))
_v = [[[bm.verts.new((x_, y_, z_)) for x_, y_ in ring] for ring in (_o, _q)] for z_ in (-.0007, .0007)]
for k_ in range(_n):
    j_ = (k_ + 1) % _n; (ao, ai), (bo, bi) = _v; bm.faces.new((ao[j_], ao[k_], ai[k_], ai[j_])); bm.faces.new((bo[k_], bo[j_], bi[j_], bi[k_])); bm.faces.new((ao[k_], ao[j_], bo[j_], bo[k_])); bm.faces.new((ai[j_], ai[k_], bi[k_], bi[j_]))
tc_ = bpy.data.collections.new("tabs"); tc_.objects.link(bpy.data.objects.new("tab_0", ob_from("tab_0", bm, CAN_M[2], data=True))); TABS = gn_pick("tabs_fly", tc_)
def tabs_at(pt, cut=False):
    dt = pt - TB[:, 0]; k = dt > 0; t = np.minimum(dt[k], TB_T[k]); b_ = TB[k]; p_ = np.column_stack([b_[:, 1] + b_[:, 3] * t, b_[:, 2] + b_[:, 4] * t, CH + .012 + b_[:, 5] * t - G / 2 * t * t]); inside = (np.abs(p_[:, 1]) < FW) | (dt[k] < TB_T[k]); p_[:, 2] = np.where(inside, np.maximum(p_[:, 2], .128), .16)
    p_[cut & (p_[:, 1] > LANE[2] + CUTY) & (dt[k] >= TB_T[k]), 2] = -1; land = dt[k] >= TB_T[k]; rt = b_[:, 6:9] * t[:, None]; rt[land, :2] *= .02; fill(TABS, p_, rt, np.full((len(p_), 3), 1.25), np.zeros(len(p_)), np.ones((len(p_), 4)))
o = gn_pick("stock", bpy.data.collections["canl"]); fill(o, PX, PR, np.ones((len(PX), 3)), [random.randrange(NV) for _ in PX], PCOL)

# ============================================================ 石頭（同一個網格三顆）
def granite():
    m = bpy.data.materials.new("granite"); m.use_nodes = True; N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); tc = N_.new("ShaderNodeTexCoord")
    def nz(s, d=6, r_=.6): n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = s; n.inputs["Detail"].default_value = d; n.inputs["Roughness"].default_value = r_; L.new(tc.outputs["Object"], n.inputs["Vector"]); return n.outputs["Fac"]
    def ramp(f, stops):
        c = N_.new("ShaderNodeValToRGB"); e = c.color_ramp.elements; e[0].position, e[0].color = stops[0][0], (*stops[0][1], 1); e[1].position, e[1].color = stops[-1][0], (*stops[-1][1], 1)
        for p_, c_ in stops[1:-1]: c.color_ramp.elements.new(p_).color = (*c_, 1)
        L.new(f, c.inputs[0]); return c.outputs[0]
    def mix(f, A, B, mode="MIX"):
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode; (L.new(f, x.inputs["Factor"]) if hasattr(f, "links") else setattr(x.inputs["Factor"], "default_value", f)); S = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S, (A, B)): (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    big = ramp(nz(2.4, 8), [(.32, hexc("#77706a")), (.5, hexc("#9b938b")), (.68, hexc("#bdb3a8"))]); spk = ramp(nz(42, 3, .7), [(.36, (.30, .29, .28)), (.46, (.85, .85, .85)), (.60, (1.0, 1.0, 1.0)), (.70, (1.45, 1.40, 1.32))]); c = mix(1.0, big, spk, "MULTIPLY")
    def mt(op, a, b_=0.0, cl=False):          # 紅漆：用物件座標即時算，近看邊緣也乾淨
        x = N_.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
        for i, v in enumerate((a, b_)): (L.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
        return x.outputs[0]
    nm = N_.new("ShaderNodeVectorMath"); nm.operation = "NORMALIZE"; L.new(tc.outputs["Object"], nm.inputs[0]); sp = N_.new("ShaderNodeSeparateXYZ"); L.new(nm.outputs[0], sp.inputs[0]); X, Y, Z = sp.outputs
    wb = mt("ADD", mt("MULTIPLY", mt("SUBTRACT", nz(9, 3), .5), .030), mt("MULTIPLY", mt("SUBTRACT", nz(70, 4), .5), .010))
    A_ = mt("ARCTAN2", Z, X); arc = mt("SUBTRACT", 1.484, mt("ABSOLUTE", mt("SUBTRACT", A_, 1.134)))
    b1 = mt("MINIMUM", mt("SUBTRACT", .046, mt("ABSOLUTE", mt("SUBTRACT", Y, .10))), arc); b2 = mt("MINIMUM", mt("SUBTRACT", .034, mt("ABSOLUTE", X)), mt("MINIMUM", mt("SUBTRACT", Z, .02), mt("SUBTRACT", mt("ABSOLUTE", Y), .22)))
    ds = N_.new("ShaderNodeVectorMath"); ds.operation = "DISTANCE"; L.new(nm.outputs[0], ds.inputs[0]); ds.inputs[1].default_value = Vector((-.62, .12, -.76)).normalized(); b3 = mt("SUBTRACT", .14, ds.outputs["Value"])
    pm = mt("MULTIPLY", mt("ADD", mt("MAXIMUM", b1, mt("MAXIMUM", b2, b3)), wb), 260.0, True)
    r_ = N_.new("ShaderNodeMapRange"); L.new(nz(26, 6, .7), r_.inputs["Value"]); [setattr(r_.inputs[k_], "default_value", v_) for k_, v_ in (("From Min", .30), ("From Max", .36), ("To Min", .35), ("To Max", 1))]
    c = mix(mt("MULTIPLY", pm, r_.outputs[0]), c, hexc("#d92c00")); L.new(c, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .8
    bp = N_.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .75; bp.inputs["Distance"].default_value = .012; L.new(nz(19, 12, .74), bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"]); return m
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=6, radius=R)
FAC = [Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized() for _ in range(26)]
for v in bm.verts:
    d = v.co.normalized(); ch = max(0.0, max(d.dot(f) for f in FAC) - .930) / .070      # 敲平的小面
    dd = .5 + .5 * mnoise.fractal(d * 2.2, 1.0, 2.0, 5); v.co = d * (R - .016 * dd - .034 * ch - .010 * abs(mnoise.noise(d * 9)) - .005 * abs(mnoise.noise(d * 23)))
ME_B = ob_from("boulder", bm, granite(), data=True); ME_B.polygons.foreach_set("use_smooth", [True] * len(ME_B.polygons)); BALL = []
for i in range(3): o = bpy.data.objects.new(f"boulder{i + 1}", ME_B); C_W.objects.link(o); o.rotation_mode = "XYZ"; BALL.append(o)

# ============================================================ 滑道
def plywood():
    m = mat("ply", hexc("#d8b47c"), .6); N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); tc = N_.new("ShaderNodeTexCoord"); mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (.45, 15, .45); L.new(tc.outputs["Object"], mp.inputs[0]); n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 3.2; n.inputs["Detail"].default_value = 7; n.inputs["Distortion"].default_value = .6; L.new(mp.outputs[0], n.inputs["Vector"])
    c = N_.new("ShaderNodeValToRGB"); e = c.color_ramp.elements; e[0].position, e[0].color = .3, (*hexc("#b98d55"), 1); e[1].position, e[1].color = .66, (*hexc("#e6c795"), 1); L.new(n.outputs["Fac"], c.inputs[0]); L.new(c.outputs[0], b.inputs["Base Color"]); return m
steel = mat("rampsteel", hexc("#1d6f86"), .42, kind="paint", coat=.2); ply = plywood(); dark = mat("dark", (.03, .032, .036), .5); yel = mat("yel", hexc("#e8a000"), .5); signw = mat("signw", hexc("#d9d6cc"), .5); chrome = mat("bolt", (.6, .61, .63), .3, 1.0)
def sweep(bm, ss, y0, y1, t0, t1, mi=0):
    """沿檯面拉出一條長方體：y0..y1 寬，法線方向 t0..t1。"""
    pr = None
    for s in ss:
        x, z, a = surf(s); nx, nz_ = math.sin(a), math.cos(a); cur = [bm.verts.new((x + nx * t, y, z + nz_ * t)) for y, t in ((y0, t0), (y1, t0), (y1, t1), (y0, t1))]
        if pr:
            for i in range(4): bm.faces.new((pr[i], pr[(i + 1) % 4], cur[(i + 1) % 4], cur[i])).material_index = mi
        else: bm.faces.new(cur[::-1]).material_index = mi
        pr = cur
    bm.faces.new(pr).material_index = mi
GATE = []; SIGN = []
for i in range(3):
    y = LANE[i]; top = S0[i] + 1.0; bm = bmesh.new(); s = 0.0; pan = 1.22
    while s < top - .05: e = min(top, s + pan); sweep(bm, list(np.linspace(s + (.004 if s else .0), e - .004, 12)), y - .52, y + .52, -.030, 0.0); s = e
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from(f"deck{i + 1}", bm, ply)
    bm = bmesh.new(); ss = list(np.linspace(0, top, 50))
    for sy in (-1, 1): sweep(bm, ss, y + sy * .54 - .025, y + sy * .54 + .025, -.115, .075); sweep(bm, ss, y + sy * .30 - .02, y + sy * .30 + .02, -.09, -.030)
    n_ = max(2, int(top / .72)); legs = [surf(lerp(.75, top - .08, q / (n_ - 1))) for q in range(n_)]; pv = None
    for (x, z, a) in legs:
        if z < .30: continue
        for sy in (-1, 1): box(bm, (x - .03, y + sy * .54 - .03, 0), (x + .03, y + sy * .54 + .03, z - .06)); box(bm, (x - .08, y + sy * .54 - .08, 0), (x + .08, y + sy * .54 + .08, .014))
        box(bm, (x - .025, y - .52, z - .17), (x + .025, y + .52, z - .115))
        if z > .8: cyl(bm, (x, y - .52, .12), (x, y + .52, z - .2), .014, seg=8); cyl(bm, (x, y + .52, .12), (x, y - .52, z - .2), .014, seg=8)
        if pv:
            for sy in (-1, 1): cyl(bm, (pv[0], y + sy * .54, .10), (x, y + sy * .54, z - .2), .016, seg=8); cyl(bm, (pv[0], y + sy * .54, pv[1] * .55), (x, y + sy * .54, z * .55), .016, seg=8)
        pv = (x, z)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from(f"ramp{i + 1}", bm, steel)
    bm = bmesh.new()                                         # 螺栓、後擋
    for s in np.arange(.3, top, .3):
        x, z, a = surf(float(s))
        for sy in (-1, 1): p_ = Vector((x + math.sin(a) * -.02, y + sy * .568, z + math.cos(a) * -.02)); cyl(bm, p_, p_ + Vector((0, sy * .012, 0)), .013, seg=8)
    ob_from(f"bolts{i + 1}", bm, chrome)
    x, z, a = surf(top); bm = bmesh.new(); m_ = Matrix.Translation((x, y, z)) @ Matrix.Rotation(-a, 4, "Y") if False else Matrix.Translation((x, y, z)) @ Matrix.Rotation(a, 4, "Y"); box(bm, (-.02, -.52, 0), (.04, .52, .16), .008, 1, 0, m=m_); ob_from(f"stop{i + 1}", bm, yel)
    zb = z + .62; bm = bmesh.new(); box(bm, (x - .20, y - .56, zb), (x - .16, y + .56, zb + .52), .015, 2); [cyl(bm, (x - .18, y + sy * .42, z - .2), (x - .18, y + sy * .42, zb + .02), .022, seg=8, mi=1) for sy in (-1, 1)]; box(bm, (x - .165, y - .56, zb), (x - .155, y + .56, zb + .055), mi=1); ob_from(f"sign{i + 1}", bm, [signw, yel]); SIGN.append((x - .150, y, zb + .29))
    s_ = S0[i] - .36; x, z, a = surf(max(.05, s_)); bm = bmesh.new()      # 前擋塊：放手時往下收
    for sy in (-1, 1): box(bm, (-.03, sy * .19 - .09, -.02), (.03, sy * .19 + .09, .155), .008, 1, 0)
    g_ = ob_from(f"gate{i + 1}", bm, mat("gate", hexc("#e2231a"), .4, coat=.3)); g_.location = (x, y, z); g_.rotation_euler = (0, a, 0); GATE.append((g_, Vector((x, y, z)), Vector((math.sin(a), 0, math.cos(a)))))

# ============================================================ 場地：水泥板、木邊框和公尺刻度、乾湖床、貨櫃、方山
bm = bmesh.new()
for q in range(-3, 5):
    for w_ in (-1, 0): box(bm, (q * 3.6 + .008, w_ * 3.4 + .008, -.12), ((q + 1) * 3.6 - .008, (w_ + 1) * 3.4 - .008, 0), .012, 1)
def concrete():
    m = mat("concrete", hexc("#a39d93"), .88); N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); tc = N_.new("ShaderNodeTexCoord"); cs = []
    for s, d in ((.45, 6), (7, 8), (60, 3)): n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = s; n.inputs["Detail"].default_value = d; L.new(tc.outputs["Object"], n.inputs["Vector"]); cs.append(n.outputs["Fac"])
    c = hexc("#b0a898")
    for f, lo, hi in zip(cs, (.72, .78, .88), (1.18, 1.12, 1.08)):
        r_ = N_.new("ShaderNodeMapRange"); L.new(f, r_.inputs["Value"]); [setattr(r_.inputs[k_], "default_value", v_) for k_, v_ in (("From Min", .3), ("From Max", .7), ("To Min", lo), ("To Max", hi))]
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs["Factor"].default_value = 1; S = [s for s in x.inputs if s.type == "RGBA"]; (L.new(c, S[0]) if hasattr(c, "links") else setattr(S[0], "default_value", (*c, 1))); L.new(r_.outputs[0], S[1]); c = next(s for s in x.outputs if s.type == "RGBA")
    L.new(c, b.inputs["Base Color"]); return m
ob_from("slab", bm, concrete())
bm = bmesh.new()
for sy in (-1, 1):
    x = 0.0
    if sy > 0: b0_, bm = bm, bmesh.new()
    while x < FL - .01: e = min(FL, x + 1.7); box(bm, (x + .003, sy * (FW + .025) - .022, 0), (e - .003, sy * (FW + .025) + .022, .15), .004, 1); x = e
    if sy > 0: CUTOBJ.append(ob_from("frame_near", bm, ply)); bm = b0_
box(bm, (FL + .003, -FW - .047, 0), (FL + .045, FW + .047, .15), .004, 1); box(bm, (-.05, -FW - .047, 0), (-.006, FW + .047, CH - .035), .003, 1); ob_from("frame", bm, ply)
bm = bmesh.new()
for sy in (-1, 1):
    for q in range(0, int(FL * 2) + 1): h_ = .10 if q % 2 == 0 else .05; yy = sy * (FW + .050); box(bm, (q * .5 - .008, yy - .002, .149 - h_), (q * .5 + .008, yy + .002, .149))
CUTOBJ.append(ob_from("ticks", bm, dark))
def text(s, size, loc, rot, m, off=.0, ext=.002, nm=None):
    cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.size = size; cu.extrude = ext; cu.offset = off; cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.materials.append(m); o = bpy.data.objects.new(nm or "t_" + s, cu); C_W.objects.link(o); o.location = loc; o.rotation_euler = rot; return o
for i, p_ in enumerate(SIGN): text(f"{KMH[i]} km/h", .27, p_, (math.pi / 2, 0, math.pi / 2), dark, .010, .002, f"kmh{i + 1}")
for q in range(1, int(FL) + 1): CUTOBJ.append(text(f"{q} m", .085, (q + .17, FW + .053, .10), (math.pi / 2, 0, math.pi), dark, .0015))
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
    if abs(y) < 5 and -11 < x < 18.5: continue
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import _craft; CT = {}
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
for a_ in ((-13.5, -4.2, 0, hp, "#b5432c"), (-13.4, 2.1, 0, hp, "#2c5f7c"), (-13.6, -1.0, 2.6, hp + .02, "#d8a02c"), (-12.6, 8.0, 0, hp + .5, "#d9d5cb"), (3.0, -11.5, 0, .04, "#3c7a5a"), (9.6, -11.8, 0, -.03, "#b5432c"), (6.0, -11.6, 2.6, .02, "#2c5f7c")): container(*a_)
bm = bmesh.new(); bw = bmesh.new()                            # 棧板、隔板、束帶
for (px, py, li) in PALLETS:
    for q in range(6): box(bm, (px - .56, py - .47 + q * .172, .115), (px + .56, py - .47 + q * .172 + .10, .140), .003, 1)
    for q in (-.5, -.045, .41): box(bm, (px - .56, py + q, .022), (px + .56, py + q + .09, .113), .003, 1)
    for lay in range(1, 10): box(bw, (px - .55, py - .48, .155 + lay * .131 - .0085), (px + .55, py + .48, .155 + lay * .131 - .0015))
ob_from("pallets", bm, mat("pal", hexc("#a9814f"), .8, kind="wood")); ob_from("sheets", bw, mat("card", hexc("#b98f5f"), .85))
bm = bmesh.new()                                              # 交通錐
for (x, y) in ((-1.2, 4.6), (1.8, 4.0), (4.8, 4.0), (7.8, 4.0), (10.8, 4.0), (13.9, 4.0), (14.7, 0), (14.4, -3.0), (10.8, -3.1), (7.8, -3.1), (1.8, -3.1)):
    box(bm, (x - .19, y - .19, 0), (x + .19, y + .19, .035), .01, 1, 1); cyl(bm, (x, y, .03), (x, y, .70), .135, .028, 24, 0); cyl(bm, (x, y, .30), (x, y, .47), .0935, .067, 24, 2)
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
MAN = dummy((-2.62, -2.3, 0), -.5, "#ff6a1a", False); MAN2 = dummy((-3.3, -1.0, 0), -.35, "#2f8fe0", False)
MAN = dummy((3.4, -2.95, 0), 1.75, "#ff6a1a"); MAN2 = dummy((8.6, -3.0, 0), 1.9, "#2f8fe0", False); dummy((12.2, -3.0, 0), 1.9, "#ff6a1a")
# 量測線：俯看時沿著每條壓痕旁邊長出來
RULE = []
for i in range(3):
    bm = bmesh.new(); box(bm, (0, -.022, 0), (1, .022, .004)); o_ = ob_from(f"rule{i + 1}", bm, mat("rulew", (1, .97, .9), .5, emit=1.2)); bm = bmesh.new(); box(bm, (-.022, -.085, 0), (.022, .085, .005)); e1 = ob_from(f"ruleA{i + 1}", bm, M["rulew"]); e2 = bpy.data.objects.new(f"ruleB{i + 1}", e1.data); C_W.objects.link(e2)
    for q_ in (o_, e1, e2): q_.visible_shadow = False
    RULE.append((o_, e1, e2))
def rules(gr):
    for i, (o_, e1, e2) in enumerate(RULE):
        g_ = gr[i]; y_ = LANE[i] + .47
        for q_ in (o_, e1, e2): q_.hide_render = g_ <= .01
        o_.location = (0, y_, .150); o_.scale = (max(1e-3, SIM[i]["x"] * g_), 1, 1); e1.location = (.02, y_, .149); e2.location = (SIM[i]["x"] * g_, y_, .149)
# 數字牌：跟著石頭，數壓扁幾個
TXT = []
def flat(name, col):                     # 不吃光影的牌子
    if name not in M: m = mat(name, col, 1.0, emit=1.0); b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0
    return M[name]
for i in range(3):
    e_ = bpy.data.objects.new(f"tag{i + 1}", None); C_W.objects.link(e_); bm = bmesh.new(); box(bm, (-.56, -.215, -.03), (.56, .215, 0), .02, 3); pl_ = ob_from(f"tagp{i + 1}", bm, flat("tagp", (.016, .017, .021))); pl_.parent = e_; pl_.visible_shadow = False
    bm = bmesh.new(); box(bm, (-.56, -.255, -.028), (.56, -.222, 0), .006, 1); q_ = ob_from(f"tagc{i + 1}", bm, mat(f"tagc{i}", LCOL[i], .5, emit=.8)); q_.parent = e_; q_.visible_shadow = False
    t_ = text("0", .29, (0, .055, .004), (0, 0, 0), mat("tagt", (1, .97, .90), .5, emit=1.1), .008, .001, f"tagt{i + 1}"); t_.parent = e_; t_.visible_shadow = False
    u_ = text(f"{KMH[i]} km/h", .135, (0, -.135, .004), (0, 0, 0), M["tagt"], .004, .001, f"tagu{i + 1}"); u_.parent = e_; u_.visible_shadow = False; TXT.append((e_, t_))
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

xl = bpy.data.lights.new("xfill", "AREA"); xl.size = 2.2; xl.energy = P.get("xfill", 50); xl.color = (1, .86, .70); xl.use_shadow = False; XF = bpy.data.objects.new("xfill", xl); sc.collection.objects.link(XF)      # 剖面特寫的補光
# ============================================================ 每一格
def set_state(pt, campos, tags=(1, 1, 1), low=0.0, side=0.0, cut=False):
    hh = np.full(NC, CH); info = []
    for i in range(3):
        x, z, a = ball_at(i, pt); BALL[i].location = (x, LANE[i], z); BALL[i].rotation_euler = (0, a + i * .9 + .5, 0); k = cans_at(i, pt); n = 0
        if k >= 0: hh[SIM[i]["idx"]] = SIM[i]["H"][k]; n = crushed(SIM[i], k)
        info.append((x, z, n)); g_, p0, nr = GATE[i]; g_.location = p0 - nr * (.128 * s01((pt - REL[i] + .10) / .12))
        e_, t_ = TXT[i]; d = Vector(campos) - Vector((x, LANE[i], z)); sc_ = min(2.3, max(.62, d.length / 6.0)) * (.7 + .3 * tags[i]); show = n > 0 and tags[i] > .04; t_.data.body = f"{n:,}"
        for o in (e_, *e_.children): o.hide_render = not show
        e_.location = Vector((x, LANE[i] + side * sc_, z + R + .16 + .26 * sc_ - (.42 if side > 1.9 else 0))).lerp(Vector((x + 1.08, LANE[i] - (.16 if i == 2 else 0), .45)), low); sc_ *= lerp(1, .80, low); e_.scale = (sc_, sc_, sc_); e_.rotation_euler = cam.rotation_euler
    c = (CH - hh) / (CH - CMIN); lv = np.clip(np.round(c * (K - 1)), 0, K - 1).astype(int); hs = CH - (CH - CMIN) * lv / (K - 1); idx = lv * NV + C_VAR
    LX = P.get("lean", .30) * np.clip(c * 3.2, 0, 1) * (1 - np.clip(c * 1.25, 0, 1))
    scl = np.stack([np.ones(NC), np.ones(NC), np.clip(hh / hs, .5, 1.3)], 1); rot = np.stack([C_TL[:, 0] * .10 * c + LX * LNX, C_TL[:, 1] * .10 * c + LX * LNY, C_YAW], 1); pos = np.stack([CX, CY, np.zeros(NC)], 1)
    near = np.linalg.norm(pos - np.array(campos), axis=1) < P.get("lod", 5.5); keep = ~(cut & (CY > LANE[2] + CUTY))
    for o_ in CUTOBJ: o_.hide_render = cut
    for ob, m_ in ((CAN_HI, near & keep), (CAN_LO, ~near & keep)): fill(ob, pos[m_], rot[m_], scl[m_], idx[m_], C_COL[m_], (c * (CENT + (CEN2 - CENT) * np.clip((np.linalg.norm(pos - np.array(campos), axis=1) - 1.6) / 1.6, 0, 1)))[m_])
    tabs_at(pt, cut); return info
# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 1600
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
CUT1 = P.get("cut1", ED[1] - .75); CUT2 = P.get("cut2", ED[2] - .42); UC1, UC2 = CUT1, float(U_of(CUT2)); UC3 = ub + P.get("macro", .0); XS = [s["x"] for s in SIM]
A0 = (3.9, .55, 1.12, -.2, -.34, 1.12, 24); A1 = (4.1, -.10, 1.40, .9, -1.22, .62, 24)
HERO0 = (FL + 1.0, .75, 3.6, 7.5, .25, .4, 24); HERO1 = (11.0, .25, 12.6, 7.1, 0, 0, 24)
def pose(U):
    pt = pt_of(U)
    if U < UC1: return pchip([0, UC1], [A0, A1], U), "A"
    if U < UC2:
        x = ball_at(1, pt)[0]; xm = max(-.6, x); k = s01((U - UC1) / (UC2 - UC1)); return np.array([xm + lerp(2.1, 2.9, k), lerp(2.75, 2.5, k), lerp(2.7, 3.2, k), xm + lerp(-.1, -1.0, k), 0, lerp(.55, .30, k), 24]), "B"
    if ua + P.get("cut_in", .12) < U < UC3:       # 剖面：靠鏡頭這側的罐子和木框切掉，看罐子在球底下折扁
        x = ball_at(2, pt_of(U))[0]; q = s01((U - ua - .32) / .85); w = s01((U - ua - 1.25) / 1.0); return np.array([x + lerp(.30, .10, q) - .05 * w, LANE[2] + 1.36, lerp(.30, .235, q), x + lerp(.12, .035, q) - .05 * w, LANE[2], lerp(.40, .185, q) + .05 * w, lerp(30, 66, q) - 20 * w]), "X"
    if U < UC3:
        x = ball_at(2, pt_of(U))[0]; f_ = min(max(x, .1), 1.15); f_ = f_ if x < 1.15 else 1.15 + .25 * (1 - math.exp(-(x - 1.15) / .25)); q = s01((x - 1.25) / 1.3)
        return np.array([f_ + lerp(1.95, 1.75, q), LANE[2] + lerp(.80, 1.02, q), lerp(.46, .84, q), f_ + lerp(.10, -.35, q), LANE[2] + lerp(.10, .02, q), lerp(.40, .04, q), 26]), "C1"
    if U < uc - .55:
        x = ball_at(2, pt)[0]; k = s01((U - UC3) / (uc - UC3)); xx = max(-.3, x)
        return cpose(xx, k), "C"
    x = XS[2]; end = pose_c_end()
    if U < UR: return pchip([uc - .55, uc + .1, uc + 1.45, UR + .3], [end[0], end[1], HERO0 if False else HERO1, HERO2], U), "H"
    k = s01((U - UR) / REW); a = np.array(pchip([uc - .55, uc + .1, uc + 1.45, UR + .3], [end[0], end[1], HERO1, HERO2], UR)); mid = np.array((8.5, .8, 4.0, 2.5, -.1, .5, 24)); u = k
    return (1 - u) ** 2 * a + 2 * u * (1 - u) * mid + u * u * np.array(A0), "R"
HERO2 = (10.3, 0, 13.6, 7.0, 0, 0, 24)
def cpose(x, k): return np.array([x + lerp(3.3, 2.5, k), LANE[2] + lerp(1.75, 2.1, s01(k * 1.5)), lerp(1.45, 2.2, k), x + lerp(0, -.7, k), LANE[2] - lerp(.05, .35, k), lerp(.95, .30, k), 24])
def pose_c_end(): return [cpose(ball_at(2, pt_of(u))[0], s01((u - UC3) / (uc - UC3))) for u in (uc - .56, uc + .1)]
def shake(U):
    s = 0.0
    for i in range(3):
        pt = pt_of(U)
        if ED[i] <= pt < ST[i] and U < UR: s = max(s, (.012, .014, .02)[i] * (1 - (pt - ED[i]) / (ST[i] - ED[i])) ** .7)
    return s
def tags(U, nm):
    if nm in ("C1", "X"): return (0, 0, 0)
    if nm == "C": return (0, 0, 1)
    if nm == "H": return (s01((U - uc - .85) / .22), s01((U - uc - 1.2) / .22), 1 - s01((U - uc - .1) / .15) if U < uc + .4 else s01((U - uc - .5) / .22))
    if nm == "R": return (s01((pt_of(U) - ST[0] - .15) / .25), 1, 1)
    if nm == "B": return (0, 1, 0)
    return (1, 1, 1)
def goto(fr):
    U = (fr - 1) / FPS; v, nm = pose(U); p, g, lens = Vector(v[:3]), Vector(v[3:6]), float(v[6]); q = shake(U) * (g - p).length / 4.2 * (.35 if nm in ("C1", "X") else 1); tt = U if nm not in ("C1", "X") else pt_of(U) * 1.6
    g = g + Vector((0, math.sin(tt * 47) + .6 * math.sin(tt * 71 + 1), math.sin(tt * 59 + 2) + .5 * math.sin(tt * 83))) * q
    cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; cam.data.clip_start = .08
    XF.hide_render = nm != "X"; XF.location = p + Vector((.8, .5, .55)); XF.rotation_euler = (Vector((g.x, g.y, .18)) - XF.location).to_track_quat("-Z", "Y").to_euler()
    rules([s01((U - uc - t_) / .55) * (1 - s01((U - UR) / .35)) if nm in "HR" and U > uc else 0 for t_ in (.75, 1.1, 1.45)])
    return nm, round(pt_of(U), 2), [(round(a, 2), n) for a, z, n in set_state(pt_of(U), p, tags(U, nm), (1 if nm in "HR" and U > uc + .4 else 0), (.75 * (1 - s01((U - UC3 - .5) / 1.6)) if nm == "C" else 1.98 if nm == "B" else 0), nm == "X")]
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
