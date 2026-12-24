"""派對氣球吊起 1 公噸小木屋（Wrecktonic，2026-12-24）：1,000 → 10,000 → 100,000 顆 30 公分氦氣球，木屋坐在大磅秤上，指針看得到還剩多重。
- **升力照算**：每顆 = 球體積 ×（空氣 − 氦氣密度，20°C）− 乳膠 − 細繩 ≈ 11 g。氣球團大小 = 總體積 ÷ 堆積密度 0.64，所以 10 倍數量 = 2.15 倍直徑，畫面比例是真的。
- **力學**：木屋與氣球團兩個質點，用繩子（彈簧阻尼）相連；有附加質量、空氣阻力、微風。磅秤讀數 = 1,000 kg − 繩子拉力；拉力超過重量才離地。
- **氣球位置**：10 萬顆先排成低差異序列再互相推開（網格雜湊），結果存暫存檔；每格只畫外面三層＋飛行中的，用 Geometry Nodes 實例。
- 468 格（24 格時間軸）：A 空中（接結尾）｜剪接｜B 1,000 顆 → C 10,000 顆 → D 100,000 顆｜剪接｜E1 離地特寫｜剪接｜E2 升空，最後一格＝第 1 格（時間直接連續，不用倒帶）。
用法：Blender -b --factory-startup -noaudio -P world_phys_balloon_cabin.py -- params.json outdir
"""
import bpy, bmesh, math, random, json, sys, os, time, hashlib, tempfile
import numpy as np
from mathutils import Vector, Matrix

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

# ============================================================ 物理
G = 9.81
RHO_AIR, RHO_HE = 1.204, 0.166          # 20°C、1 大氣壓，kg/m³
D_B = 0.30                              # 氣球直徑 m
LATEX, STRING = 0.0032, 0.0004          # 每顆乳膠、細繩（假設值，寫進說明）
V_B = math.pi / 6 * D_B ** 3
NET = V_B * (RHO_AIR - RHO_HE) - LATEX - STRING          # 每顆淨升力 kg
CABIN = P.get("cabin_kg", 1000.0)
N1, N2, N3 = P.get("rounds", [1000, 10000, 100000])
PACK = 0.64
def R_of(n): return D_B / 2 * (max(n, 1e-6) / PACK) ** (1 / 3)
PLAT = 0.46                             # 磅秤檯面高
RIDGE = 3.12                            # 屋脊（離木屋底）
ROPE = 2.3                              # 屋脊到氣球團底
U_A = 2.6                               # A 段秒數（空中）
TAU_END = OUT_END / FPS - U_A           # B 開始算起，到最後一格之後
B0, B1, C0, C1, D0, D1 = 0.1, 1.0, 2.7, 3.9, 6.0, 10.5
def s01(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, t): return a + (b - a) * t
def count(tau):
    """已經綁好的顆數：每一段讓半徑等速變大，看起來才是穩定長大。"""
    if tau < B1: a, b, k = 0, N1, (tau - B0) / (B1 - B0)
    elif tau < C1: a, b, k = N1, N2, (tau - C0) / (C1 - C0)
    else: a, b, k = N2, N3, (tau - D0) / (D1 - D0)
    k = min(1.0, max(0.0, k)); k = 0.7 * k + 0.3 * s01(k)
    return min(b, max(a, (lerp(a ** (1 / 3), b ** (1 / 3), k)) ** 3))

DT = 1 / 2400; EVERY = 20               # 每秒存 120 筆
def simulate():
    T = TAU_END + U_A + 0.2
    zb = zc = vb = vc = xb = xc = ub = uc = 0.0      # 木屋高度、氣球團相對靜止位置的高度；x 同理
    rows, lift_t = [], None
    k, W = 2.6e4, CABIN
    for i in range(int(T / DT)):
        t = i * DT; n = count(t); L = n * NET
        r = R_of(n); vol = n * V_B / PACK
        mc = n * (LATEX + STRING + RHO_HE * V_B) + 0.5 * RHO_AIR * vol + 0.5
        A = math.pi * r * r
        c = 2 * 0.25 * math.sqrt(k * mc)
        Tn = max(0.0, k * (zc - zb) + c * (vc - vb)) if n > 5 else 0.0      # 繩子只能拉
        fc = L * G - Tn - 0.5 * RHO_AIR * 0.47 * A * abs(vc) * vc
        vc += fc / mc * DT; zc += vc * DT
        fb = Tn - W * G - 0.5 * RHO_AIR * 1.1 * 9 * abs(vb) * vb
        if zb <= 0 and fb <= 0: vb = zb = 0.0
        else:
            if lift_t is None: lift_t = t
            vb += fb / W * DT; zb = max(0.0, zb + vb * DT)
        wind = 0.45 + 0.35 * math.sin(t * 0.9) + 0.2 * math.sin(t * 2.1 + 1)
        rel = wind - uc; ln = ROPE + r + 1.0
        side = Tn * (xc - xb) / ln
        uc += (0.5 * RHO_AIR * 0.47 * A * abs(rel) * rel - side - 0.25 * mc * uc) / mc * DT; xc += uc * DT
        if zb > 0: ub += (side - 0.3 * W * ub * 0.2) / W * DT; xb += ub * DT
        if i % EVERY == 0:
            rows.append((n, max(0.0, W - Tn / G) if zb <= 0 else 0.0, zb, zc, xb, xc, vb))
    return np.array(rows), lift_t
SIM, LIFT_T = simulate(); SIM_HZ = 1 / DT / EVERY
if LIFT_T is None: print("沒有離地")
def at(tau, j): return float(np.interp(tau * SIM_HZ, np.arange(len(SIM)), SIM[:, j]))
def tau_of(U): return TAU_END + U if U < U_A else U - U_A
STATS.update(net_g=round(NET * 1000, 2), lift_kg=[round(n * NET, 1) for n in (N1, N2, N3)], diameter_m=[round(2 * R_of(n), 2) for n in (N1, N2, N3)],
             scale_kg=[round(at(x, 1), 1) for x in (C0 - .02, D0 - .02)], need=math.ceil(CABIN / NET), lift_tau=LIFT_T, lift_out_s=None if LIFT_T is None else round(LIFT_T + U_A, 2),
             n_at_lift=None if LIFT_T is None else int(count(LIFT_T)), height_end_m=round(at(TAU_END, 2), 2), height_cut_m=round(at(TAU_END + U_A, 2), 2), v_end=round(at(TAU_END + U_A, 6), 2),
             segs={"B": U_A + B0, "C": U_A + C0, "D": U_A + D0, "D_end": U_A + D1})
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("sim_only"):
    print("DONE"); sys.exit(0)

# ============================================================ 氣球排列
def pack(N):
    """第 k 顆的半徑照 k 遞增，方向用低差異序列，再互相推開；前 n 顆永遠是一個大小正確的球團。"""
    key = hashlib.sha256(json.dumps([N, D_B, PACK, 5]).encode()).hexdigest()[:12]
    cf = os.path.join(tempfile.gettempdir(), f"balloon_pack_{key}.npy")
    if os.path.exists(cf):
        try: return np.load(cf)
        except Exception: pass
    k = np.arange(N) + 0.5
    rad = D_B / 2 * (k / PACK) ** (1 / 3)
    z = 2 * np.mod(k * 0.7548776662466927, 1) - 1; az = 2 * np.pi * np.mod(k * 0.5698402909980532, 1)
    s = np.sqrt(1 - z * z); p = np.stack([s * np.cos(az), s * np.sin(az), z], 1) * rad[:, None]
    rng = np.random.default_rng(1); p += rng.normal(0, 0.03, p.shape); d = D_B * 0.97
    off = [(i, j, l) for i in (-1, 0, 1) for j in (-1, 0, 1) for l in (-1, 0, 1) if (i, j, l) > (0, 0, 0)] + [(0, 0, 0)]
    for it in range(26):
        c = np.floor(p / d).astype(np.int64) + 200
        h = c[:, 0] * 160000 + c[:, 1] * 400 + c[:, 2]; o = np.argsort(h, kind="stable"); hs = h[o]
        mv = np.zeros_like(p)
        for q in off:
            hq = h + q[0] * 160000 + q[1] * 400 + q[2]
            a = np.searchsorted(hs, hq, "left"); b = np.searchsorted(hs, hq, "right")
            for m in range(int((b - a).max())):
                ok = np.nonzero(a + m < b)[0]; j = o[a[ok] + m]
                if q == (0, 0, 0):
                    w = j > ok; ok, j = ok[w], j[w]
                v = p[ok] - p[j]; l = np.linalg.norm(v, axis=1) + 1e-9; g = np.maximum(0, d - l) * 0.42
                u = v / l[:, None] * g[:, None]
                np.add.at(mv, ok, u); np.add.at(mv, j, -u)
        p += np.clip(mv, -0.08, 0.08)
        l = np.linalg.norm(p, axis=1); p *= (1 + 0.35 * (rad - l) / np.maximum(l, 1e-6))[:, None]
    np.save(cf + f".{os.getpid()}.npy", p); os.replace(cf + f".{os.getpid()}.npy", cf)
    return p
SLOT = pack(N3)
SR = np.linalg.norm(SLOT, axis=1)
_d = SLOT / np.maximum(SR, 1e-6)[:, None]
LUMP = 1 + 0.018 * np.sin(_d[:, 0] * 5 + 1) * np.sin(_d[:, 1] * 4.3 + 2) + 0.014 * np.sin(_d[:, 2] * 6.5 + _d[:, 0] * 4)      # 外形不要是完美的球
low = np.clip(-_d[:, 2], 0, 1)
SLOT = SLOT * LUMP[:, None]; SLOT[:, 0] *= 1 - 0.09 * low ** 2; SLOT[:, 1] *= 1 - 0.09 * low ** 2; SLOT[:, 2] *= 1 + 0.07 * low      # 往繩結收成水滴
print("PACK sec", round(time.time() - T00, 1))
_ts = np.linspace(0, TAU_END, 6000); _ns = np.array([count(t) for t in _ts])
JOIN = np.interp(np.arange(N3) + 0.5, _ns, _ts)               # 第 k 顆綁上去的時刻
rng = np.random.default_rng(4)
FLY = rng.uniform(0.8, 1.35, N3); FLY[N2:] *= .68     # 從箱子飛到定位的秒數
JOIN[:N1] = np.sort(JOIN[:N1]); PHASE = rng.uniform(0, 6.28, N3); SIZE = rng.uniform(0.93, 1.07, N3)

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
def text(s, size, loc, m, parent=None, ext=0.006):
    cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.size = size; cu.extrude = ext; cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.materials.append(m)
    o = bpy.data.objects.new("t_" + s, cu); C_W.objects.link(o); o.location = loc; o.rotation_euler = (math.pi / 2, 0, 0)
    if parent: o.parent = parent
    return o

# ============================================================ 木屋（底在 z=0，原點在中心；整間掛在 CAB 空物件上）
CAB = bpy.data.objects.new("CAB", None); C_W.objects.link(CAB)
HX, HY, WH = 1.6, 1.3, 2.02; RH = RIDGE - WH - .06
logm = mat("log", hexc("#b87f48"), 0.62, kind="wood"); logd = mat("log_dark", hexc("#6b4526"), 0.65, kind="wood"); trim = mat("trim", hexc("#ece3cf"), 0.5)
bm = bmesh.new(); box(bm, (-HX - .12, -HY - .12, 0), (HX + .12, HY + .12, 0.14), 0.015); ob_from("cab_floor", bm, logd, parent=CAB)
bm = bmesh.new(); lr = 0.094; k = 0
z = 0.14 + lr
DX = (-0.62, 0.20); WX = (0.62, 1.28); WZ = (0.95, 1.62)         # 門、窗的開口
while z < WH - .06:
    for y in (-HY, HY):
        cuts = [(-HX - .2, HX + .2)]
        if y < 0:
            for a, b_, z0, z1 in ((*DX, 0, 1.86), (*WX, *WZ)):
                if z0 - .02 < z < z1 + .03: cuts = [q for c_ in cuts for q in ([(c_[0], a), (b_, c_[1])] if c_[0] < a and b_ < c_[1] else [c_])]
        for a, b_ in cuts: cyl(bm, (a, y, z), (b_, y, z), lr * random.uniform(.97, 1.03), seg=16)
    for x in (-HX, HX): e_ = .2 if z < 1.68 else (RIDGE - .16 - lr - z) / (RH / HY) - HY; cyl(bm, (x, -HY - e_, z), (x, HY + e_, z), lr * .985, seg=16)
    z += lr * 1.86
ob_from("cab_logs", bm, logm, True, parent=CAB)
bm = bmesh.new()                         # 山牆：直木板
for sx in (-1, 1):
    n_ = 13
    for q in range(1, n_ - 1):
        y0 = -HY + 2 * HY * q / n_; y1 = -HY + 2 * HY * (q + 1) / n_ - .012; h = RH * (1 - max(abs(y0), abs(y1)) / HY) - .10
        box(bm, (sx * HX - .05, y0, WH), (sx * HX + .05, y1, WH + max(.02, h)), 0.0, 1)
ob_from("cab_gable", bm, logd, parent=CAB)
bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc")     # 屋瓦：一片一片
EAVE = 0.38; slope = math.atan2(RH, HY); SL = (HY + EAVE) / math.cos(slope)
rows = 11
for s in (-1, 1):
    for r_ in range(rows):
        d0 = SL * (1 - (r_ + 1.35) / rows); d1 = SL * (1 - r_ / rows); x = -HX - .34 - (r_ % 2) * .09
        while x < HX + .34:
            w = random.uniform(.15, .23); tone = random.uniform(.6, 1.25); cc = tuple(c_ * tone for c_ in hexc(random.choice(("#3f6b52", "#376149", "#4a7a5c", "#355a48"))))
            before = set(bm.faces)
            m_ = Matrix.Translation((0, 0, RIDGE)) @ Matrix.Rotation(-s * slope if s > 0 else slope, 4, "X")
            lift = 0.03 + 0.012 * (r_ % 2) + random.uniform(0, .008)
            y_a, y_b = s * max(0, d0), s * d1
            box(bm, (max(x, -HX - .34), min(y_a, y_b), -.015), (min(x + w - .008, HX + .34), max(y_a, y_b), .015), 0, m=m_ @ Matrix.Translation((0, 0, lift)) @ Matrix.Rotation(-s * .022, 4, "X"))
            for f in set(bm.faces) - before:
                for l in f.loops: l[vc] = (*cc, 1)
            x += w
ob_from("cab_roof", bm, mat("shingle", kind="vcol", rough=0.75), parent=CAB)
bm = bmesh.new()
for s in (-1, 1): box(bm, (-HX - .30, min(0, s * SL), -.05), (HX + .30, max(0, s * SL), -.005), m=Matrix.Translation((0, 0, RIDGE)) @ Matrix.Rotation(-s * slope if s > 0 else slope, 4, "X"))
cyl(bm, (-HX - .36, 0, RIDGE + .05), (HX + .36, 0, RIDGE + .05), .06)
ob_from("cab_deck", bm, logd, parent=CAB)
bm = bmesh.new()                                               # 門窗框、門、煙囪、花台
for (a, b_, z0, z1) in ((*DX, .14, 1.86), (*WX, *WZ)):
    y = -HY - .10
    box(bm, (a - .07, y - .03, z0), (a + .01, y + .12, z1 + .07), .008); box(bm, (b_ - .01, y - .03, z0), (b_ + .07, y + .12, z1 + .07), .008); box(bm, (a - .09, y - .035, z1), (b_ + .09, y + .12, z1 + .09), .008)
box(bm, (WX[0] - .09, -HY - .16, WZ[0] - .06), (WX[1] + .09, -HY + .02, WZ[0] + .02), .008)
xm = sum(WX) / 2; zm = sum(WZ) / 2; box(bm, (xm - .018, -HY - .08, WZ[0]), (xm + .018, -HY - .04, WZ[1])); box(bm, (WX[0], -HY - .078, zm - .018), (WX[1], -HY - .042, zm + .018))
ob_from("cab_trim", bm, trim, parent=CAB)
bm = bmesh.new()
for q in range(5): x0 = lerp(DX[0] + .02, DX[1] - .02, q / 5); box(bm, (x0, -HY - .05, .15), (x0 + (DX[1] - DX[0] - .04) / 5 - .008, -HY + .01, 1.85), .006, 1)
for z_ in (.5, 1.5): box(bm, (DX[0] + .03, -HY - .07, z_ - .05), (DX[1] - .03, -HY - .04, z_ + .05), .005, 1)
ob_from("cab_door", bm, mat("door", hexc("#c23b26"), 0.45, kind="paint"), parent=CAB)
bm = bmesh.new(); ball(bm, (DX[1] - .1, -HY - .10, 1.0), .035); ob_from("cab_knob", bm, mat("brass", hexc("#d9a93f"), .25, 1.0), True, parent=CAB)
bm = bmesh.new(); box(bm, (WX[0], -HY - .02, WZ[0]), (WX[1], -HY + .0, WZ[1])); ob_from("cab_glass", bm, mat("glow", hexc("#ffc56e"), .15, emit=0.9), parent=CAB)
bm = bmesh.new(); box(bm, (WX[0] - .05, -HY - .36, WZ[0] - .26), (WX[1] + .05, -HY - .12, WZ[0] - .08), .01); ob_from("cab_planter", bm, logd, parent=CAB)
bm = bmesh.new()
for q in range(34):
    c_ = (random.uniform(*WX), -HY - .24 + random.uniform(-.09, .09), WZ[0] - .06 + random.uniform(0, .12)); ball(bm, c_, random.uniform(.03, .05), q % 3, seg=8)
ob_from("cab_flowers", bm, [mat("fl_g", hexc("#4f7d2c"), .7), mat("fl_r", hexc("#ff4d6d"), .5), mat("fl_y", hexc("#ffd23f"), .5)], True, parent=CAB)
bm = bmesh.new()                                               # 磚煙囪
for r_ in range(9):
    for q in range(2):
        o_ = .0 if r_ % 2 else .01
        box(bm, (-1.15 + q * .19 + o_, .35, 2.45 + r_ * .105), (-1.15 + q * .19 + .18 + o_, .71, 2.45 + r_ * .105 + .095), .008, 1)
box(bm, (-1.2, .30, 3.40), (-.72, .76, 3.48), .01); ob_from("cab_chimney", bm, mat("brick", hexc("#a2503a"), .8, kind="paint"), parent=CAB)
HOOKX = [-1.5, -.9, -.3, .3, .9, 1.5]
bm = bmesh.new()
for x in HOOKX: cyl(bm, (x, 0, RIDGE + .05), (x, 0, RIDGE + .22), .03); ball(bm, (x, 0, RIDGE + .24), .055)
ob_from("cab_hooks", bm, mat("steel", (.55, .56, .58), .3, 1.0), True, parent=CAB)

# ============================================================ 磅秤
teal = mat("teal", hexc("#1f6f8b"), 0.4, kind="paint", coat=.2); dark = mat("dark", (.03, .032, .036), .5); steel = M["steel"]
bm = bmesh.new()
box(bm, (-2.15, -1.95, .28), (2.15, 1.95, .44), .03, 3); box(bm, (-2.0, -1.8, .06), (2.0, 1.8, .26), .02, 1, 1)
for sx in (-1, 1):
    for sy in (-1, 1): box(bm, (sx * 1.85 - .25, sy * 1.65 - .25, 0), (sx * 1.85 + .25, sy * 1.65 + .25, .10), .015, 1, 1)
ob_from("scale_body", bm, [teal, dark])
bm = bmesh.new(); box(bm, (-2.02, -1.82, .43), (2.02, 1.82, PLAT - .004), .004, 1)
ob_from("scale_plate", bm, mat("plate", (.42, .43, .44), .38, .9, kind="paint"))
bm = bmesh.new()                                               # 警示斜紋邊
for q in range(22):
    x0 = -2.1 + q * .195; vs = [bm.verts.new(v) for v in ((x0, -1.956, .30), (x0 + .10, -1.956, .30), (x0 + .16, -1.956, .42), (x0 + .06, -1.956, .42))]; bm.faces.new(vs)
ob_from("scale_stripe", bm, mat("yel", hexc("#f4b81a"), .5))
DIAL = Vector((2.72, -2.15, 1.72)); DR = 1.0
bm = bmesh.new(); cyl(bm, (DIAL.x, DIAL.y + .12, 0), (DIAL.x, DIAL.y + .12, DIAL.z), .10, .08); box(bm, (DIAL.x - .4, DIAL.y - .15, 0), (DIAL.x + .4, DIAL.y + .4, .08), .02); box(bm, (1.9, DIAL.y + .05, .12), (DIAL.x, DIAL.y + .3, .24), .02)
cyl(bm, (DIAL.x, DIAL.y - .06, DIAL.z), (DIAL.x, DIAL.y + .18, DIAL.z), DR + .09, seg=72); ob_from("dial_case", bm, teal, True)
bm = bmesh.new(); cyl(bm, (DIAL.x, DIAL.y - .075, DIAL.z), (DIAL.x, DIAL.y - .05, DIAL.z), DR, seg=72); ob_from("dial_face", bm, mat("face", (.80, .79, .74), .4))
FULL = 1200.0
def ang(kg): return math.radians(225 - 270 * kg / FULL)
bm = bmesh.new()
for q in range(61):
    a = ang(q * 20); big = q % 10 == 0; mid = q % 5 == 0; r0 = DR * (.80 if big else .86 if mid else .90); w = .022 if big else .012 if mid else .006
    d_ = Vector((math.cos(a), 0, math.sin(a))); n_ = Vector((-d_.z, 0, d_.x)); c_ = DIAL + Vector((0, -.082, 0))
    bm.faces.new([bm.verts.new(c_ + d_ * r0 + n_ * w), bm.verts.new(c_ + d_ * r0 - n_ * w), bm.verts.new(c_ + d_ * DR * .95 - n_ * w), bm.verts.new(c_ + d_ * DR * .95 + n_ * w)])
ob_from("dial_ticks", bm, dark)
for kg in range(0, 1201, 200):
    a = ang(kg); text(str(kg), .20 if kg < 1000 else .165, DIAL + Vector((math.cos(a) * DR * .63, -.085, math.sin(a) * DR * .66)), dark)
text("kg", .22, DIAL + Vector((0, -.085, -.42)), dark)
bm = bmesh.new(); vs = [bm.verts.new(v) for v in ((-.2, 0, .045), (-.2, 0, -.045), (.10, 0, -.05), (.50, 0, -.012), (.50, 0, .012), (.10, 0, .05))]; f = bm.faces.new(vs)
g_ = bmesh.ops.extrude_face_region(bm, geom=[f]); bmesh.ops.translate(bm, vec=(0, -.02, 0), verts=[v for v in g_["geom"] if isinstance(v, bmesh.types.BMVert)]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
cyl(bm, (0, .0, 0), (0, -.05, 0), .08, seg=28)
NEED = ob_from("needle", bm, mat("red", hexc("#e0261b"), .35, emit=.15)); NEED.location = DIAL + Vector((0, -.10, 0))

# ============================================================ 假人（抬頭、一手指天）
def dummy(loc, yaw, col, point=True):
    bm = bmesh.new()
    def cap(a, b_, r0, r1, mi=0): cyl(bm, a, b_, r0, r1, 20, mi); ball(bm, a, r0, mi); ball(bm, b_, r1, mi)
    for s in (-1, 1):
        cap((0, s * .10, .88), (0, s * .115, .49), .085, .062); cap((0, s * .115, .47), (-.01, s * .12, .10), .062, .045); box(bm, (-.07, s * .12 - .05, 0), (.19, s * .12 + .05, .09), .03, 3, 1)
        if s > 0 and point: cap((0, .22, 1.40), (.17, .30, 1.62), .055, .046); cap((.18, .30, 1.64), (.30, .30, 1.90), .045, .036); ball(bm, (.315, .30, 1.94), .048)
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
MAN = dummy((-2.62, -2.3, 0), -.5, "#ff6a1a"); MAN2 = dummy((-3.3, -1.0, 0), -.35, "#2f8fe0", False)

# ============================================================ 氣球箱（後方和兩側，氣球從這裡飛出來）
CRATES = []
for a in (4, 21, 38, 55, 125, 142, 159, 176):          # 正後方不放：離地特寫的縫隙後面要乾淨
    r_ = 7.4
    CRATES.append((r_ * math.cos(math.radians(a)), r_ * math.sin(math.radians(a))))
bm = bmesh.new()
for x in (-.8, .8):
    for q in range(4): box(bm, (x - .03, -.8, .05 + q * .27), (x + .03, .8, .28 + q * .27), .008, 1); box(bm, (-.77, x - .03, .05 + q * .27), (.77, x + .03, .28 + q * .27), .008, 1)
for sx in (-1, 1):
    for sy in (-1, 1): box(bm, (sx * .75 - .05, sy * .75 - .05, 0), (sx * .75 + .05, sy * .75 + .05, 1.14), .008, 1)
ME_CR = ob_from("bcrate", bm, mat("cratewood", hexc("#c99a5e"), .7, kind="wood"), data=True)
for (x, y) in CRATES:
    o = bpy.data.objects.new("bcrate", ME_CR); C_W.objects.link(o); o.location = (x, y, 0); o.rotation_euler = (0, 0, random.uniform(0, 1.5))
CR_AZ = np.array([math.atan2(y, x) for x, y in CRATES]); CR_XY = np.array(CRATES)
_az = np.arctan2(SLOT[:, 1], SLOT[:, 0]) + rng.normal(0, .35, N3)
_diff = np.abs(np.angle(np.exp(1j * (_az[:, None] - CR_AZ[None])))); CRI = np.argmin(_diff, 1); del _diff
SRC = np.stack([CR_XY[CRI, 0] + rng.uniform(-.6, .6, N3), CR_XY[CRI, 1] + rng.uniform(-.6, .6, N3), np.full(N3, .7)], 1)
PAL1 = np.array([hexc(h) for h in ("#ff2d2d", "#ff3b30", "#f0142f", "#ff5a36")]); PAL2 = np.array([hexc(h) for h in ("#ffd400", "#ffc21a", "#ff9500", "#fff3d6", "#ffe14d")])
PAL3 = np.array([hexc(h) for h in ("#ff2430", "#ff2430", "#ff8000", "#ffd000", "#ffd000", "#25c44e", "#149cff", "#1f7bff", "#ff5fa8", "#f8f5ee")])
COL = PAL3[rng.integers(0, len(PAL3), N3)]; COL[:N2] = PAL2[rng.integers(0, len(PAL2), N2)]; COL[:N1] = PAL1[rng.integers(0, len(PAL1), N1)]
COL4 = np.concatenate([COL, np.ones((N3, 1))], 1).astype(np.float32)

def balloon_mesh(name, u, v, tail=False):
    bm = bmesh.new(); r = D_B / 2; prof = []
    for q in range(v + 1):
        a = math.pi * q / v; zz = math.cos(a); rr = math.sin(a)
        if zz < 0: rr *= 1 - .16 * zz * zz; zz *= 1.16
        prof.append((rr * r, zz * r))
    prof[-1] = (.012, -1.16 * r); prof.append((.024, -1.27 * r))
    top = bm.verts.new((0, 0, r)); prev = None
    for rr, zz in prof[1:]:
        ring = [bm.verts.new((rr * math.cos(2 * math.pi * j / u), rr * math.sin(2 * math.pi * j / u), zz)) for j in range(u)]
        for j in range(u):
            bm.faces.new((top, ring[j], ring[(j + 1) % u]) if prev is None else (prev[j], ring[j], ring[(j + 1) % u], prev[(j + 1) % u]))
        prev = ring
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if tail:
        pv = Vector((0, 0, -1.25 * r))
        for i in range(1, 6):
            nx = Vector((.02 * math.sin(i * 1.5), .02 * math.cos(i * 1.2) - .02, -1.25 * r - .13 * i)); cyl(bm, pv, nx, .0045, None, 4, 1); pv = nx
    o = ob_from(name, bm, mat("latex", rough=P.get("b_rough", .24), kind="icol", coat=.35), c=C_W); o.data.materials.append(mat("cord", (.86, .84, .78), .7)); o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons)); o.hide_render = True; o.hide_viewport = True
    return o
def gn_points(name, src, extra):
    """點雲 → 實例；點上有 rot、sc 和 extra（顏色）屬性。"""
    me = bpy.data.meshes.new(name); ob = bpy.data.objects.new(name, me); C_W.objects.link(ob)
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"); ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N_, L = ng.nodes, ng.links; gi, go = N_.new("NodeGroupInput"), N_.new("NodeGroupOutput")
    def named(nm, dt):
        n_ = N_.new("GeometryNodeInputNamedAttribute"); n_.data_type = dt; n_.inputs["Name"].default_value = nm
        return next(o for o in n_.outputs if o.enabled and o.type == ("VECTOR" if dt == "FLOAT_VECTOR" else "VALUE"))
    oi = N_.new("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = src
    ip = N_.new("GeometryNodeInstanceOnPoints"); e = N_.new("FunctionNodeEulerToRotation")
    L.new(named("rot", "FLOAT_VECTOR"), e.inputs[0]); L.new(gi.outputs[0], ip.inputs["Points"]); L.new(oi.outputs["Geometry"], ip.inputs["Instance"]); L.new(e.outputs[0], ip.inputs["Rotation"]); L.new(named("sc", "FLOAT"), ip.inputs["Scale"]); L.new(ip.outputs[0], go.inputs[0])
    ob.modifiers.new(name, "NODES").node_group = ng; return ob
def fill(ob, pos, rot, scl, col=None, rnd=None):
    me = ob.data; me.clear_geometry(); n = len(pos)
    if n:
        me.vertices.add(n); me.vertices.foreach_set("co", np.asarray(pos, np.float32).ravel())
        for nm, dt, v, key in (("rot", "FLOAT_VECTOR", rot, "vector"), ("sc", "FLOAT", scl, "value"), ("col", "FLOAT_COLOR", col, "color"), ("rnd", "FLOAT", rnd, "value")):
            if v is not None:
                a = me.attributes.new(nm, dt, "POINT"); a.data.foreach_set(key, np.asarray(v, np.float32).ravel())
    me.update(); ob.update_tag()
B_HI = gn_points("balloons_hi", balloon_mesh("bal_hi", 26, 16, True), "col"); B_LO = gn_points("balloons_lo", balloon_mesh("bal_lo", 13, 8), "col")

# ============================================================ 草原
rg = random.Random(3)
def path_w(x, y):      # 門口小路：往鏡頭左前方彎
    cx = -.2 - .012 * (y + 2) ** 2 * (1 if y < -2 else 0); return max(0.0, 1 - max(0, abs(x - cx) - .55) / .5) if y < -1.6 else 0.0
def gz(x, y):
    r_ = math.hypot(x, y); return -.02 + s01((r_ - 12) / 40) * (1.3 * math.sin(x * .05 + 1) * math.cos(y * .043) - .3)
bm = bmesh.new(); pl = bm.verts.layers.float.new("path")
xs = [math.copysign(abs(q / 60) ** 2.2 * 420, q) for q in range(-60, 61)]; grid = []
for x in xs:
    row = []
    for y in xs:
        v = bm.verts.new((x, y, gz(x, y))); row.append(v)
    grid.append(row)
for a, b_ in zip(grid, grid[1:]):
    for j in range(len(xs) - 1): bm.faces.new((a[j], b_[j], b_[j + 1], a[j + 1]))
bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if all(abs(v.co.x) < 9 and -30 < v.co.y < 0 for v in e.verts)], cuts=2, use_grid_fill=True)
for v in bm.verts: v[pl] = path_w(v.co.x + .12 * math.sin(v.co.y * 3), v.co.y); v.co.z = gz(v.co.x, v.co.y)
GROUND = ob_from("ground", bm, mat("meadow", rough=.95, kind="meadow", haze=700), True)
def blades(nb, hmin, hmax, seed):
    rd = random.Random(seed); bm = bmesh.new(); vc = bm.verts.layers.float_color.new("vc")
    for q in range(nb):
        a = rd.uniform(0, 6.28); h = rd.uniform(hmin, hmax); d_ = Vector((math.cos(a), math.sin(a), 0)); s_ = Vector((-d_.y, d_.x, 0)); o = d_ * rd.uniform(0, .07); w = rd.uniform(.008, .015); lean = rd.uniform(.1, .45) * h; pr = None
        for i in range(4):
            t = i / 3; c_ = o + d_ * lean * t * t + Vector((0, 0, h * t)); ww = w * (1 - .92 * t); pair = (bm.verts.new(c_ - s_ * ww), bm.verts.new(c_ + s_ * ww))
            for v in pair: v[vc] = (*([.35 + .85 * t] * 3), 1)
            if pr: bm.faces.new((pr[0], pr[1], pair[1], pair[0]))
            pr = pair
    o = ob_from("tuft", bm, mat("grass", rough=.6, kind="grass", haze=700)); o.hide_render = True; o.hide_viewport = True; return o
def scatter(name, src, n, rmax, smin, smax, tilt=.25, test=None, front=True):
    pts, rot, scl = [], [], []
    while len(pts) < n:
        r_ = rmax * rg.random() ** .62; a = rg.uniform(0, 6.28); x, y = r_ * math.cos(a), r_ * math.sin(a) - 7
        if (abs(x) < 2.3 and abs(y) < 2.1) or (abs(x - 2.7) < .5 and abs(y + 2.1) < .5) or path_w(x, y) > rg.uniform(.05, .6): continue
        if math.hypot(x - .45, y + 10.4) < (2.4 if name.startswith('fl') else .5) or math.hypot(x + .5, y + 11.5) < .45: continue      # 鏡頭正前方不要擋一大片
        if any(abs(x - cx) < .85 and abs(y - cy) < .85 for cx, cy in CRATES): continue
        pts.append((x, y, gz(x, y))); rot.append((rg.uniform(-tilt, tilt), rg.uniform(-tilt, tilt), rg.uniform(0, 6.28))); scl.append(rg.uniform(smin, smax) * (1 + r_ / 40))
    o = gn_points(name, src, None); fill(o, pts, rot, scl, None, [rg.random() for _ in pts]); return o
gk = P.get("grass", 1.0)
scatter("grass_a", blades(9, .10, .26, 1), int(46000 * gk), 42, .7, 1.35).visible_shadow = False
scatter("grass_b", blades(7, .22, .46, 2), int(9000 * gk), 34, .7, 1.2)
for q, (h_, n_) in enumerate((("#fff6e0", 1500), ("#ffcf33", 900), ("#d65bd0", 650), ("#ff5a3c", 380))):
    bm = bmesh.new(); vs = cyl(bm, (0, 0, 0), (0, 0, .30), .006, .004, 5, 0)
    for i in range(6): a = i * 1.047; ball(bm, (.034 * math.cos(a), .034 * math.sin(a), .305), .024, 1, (1, 1, .45), 12)
    ball(bm, (0, 0, .315), .018, 2, seg=10)
    o = ob_from("fl", bm, [M["fl_g"], mat("petal" + str(q), hexc(h_), .6), mat("fl_c", hexc("#e8a512"), .6)], True); o.hide_render = True; o.hide_viewport = True
    scatter("flowers" + str(q), o, int(n_ * gk), 30, .7, 1.5).visible_shadow = False
pb = bmesh.new(); bmesh.ops.create_icosphere(pb, subdivisions=2, radius=.05)
for v in pb.verts: v.co = Vector((v.co.x * 1.25, v.co.y, v.co.z * .6)) * (1 + .18 * math.sin(v.co.x * 90 + v.co.y * 70))
po = ob_from("pebble", pb, mat("stone", hexc("#9c9080"), .85, kind="paint"), True); po.hide_render = True; po.hide_viewport = True
pp = []
while len(pp) < 900:
    y = rg.uniform(-14, -2.1); x = rg.uniform(-4, 2)
    if path_w(x, y) > .35: pp.append((x, y, gz(x, y)))
fill(gn_points("pebbles", po, None), pp, [(0, 0, rg.uniform(0, 6.28)) for _ in pp], [rg.uniform(.2, 1.0) ** 2 for _ in pp])
# 木柵欄（後方弧形）
bm = bmesh.new(); prev = None
for q in range(47):
    a = math.radians(lerp(-28, 208, q / 46)); x, y = 19 * math.cos(a), 17 * math.sin(a); z_ = gz(x, y); p_ = Vector((x, y, z_))
    box(bm, (x - .07, y - .07, z_ - .1), (x + .07, y + .07, z_ + 1.25), .015, 1)
    if prev is not None:
        for h_ in (.45, .95): cyl(bm, prev + Vector((0, 0, h_)), p_ + Vector((0, 0, h_)), .05, .045, 8)
    prev = p_
ob_from("fence", bm, mat("fencew", hexc("#8d6f4e"), .85, kind="wood"), True)
# 樹：松（一圈圈下垂枝葉片）和闊葉（葉片雲），各做一棵再複製
def leafcard(bm, vc, c, n, up, w, h, tone):
    s = n.cross(up); s = s.normalized() if s.length > 1e-4 else Vector((1, 0, 0)); u_ = s.cross(n).normalized()
    f = bm.faces.new([bm.verts.new(c - s * w * .3 - u_ * h * .5), bm.verts.new(c + s * w * .3 - u_ * h * .5), bm.verts.new(c + s * w * .5), bm.verts.new(c + u_ * h * .5), bm.verts.new(c - s * w * .5)])
    for l in f.loops: l[vc] = (tone, tone, tone, 1)
    f.material_index = 1
def pine(seed):
    rd = random.Random(seed); bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc"); H_ = 11.0; cyl(bm, (0, 0, 0), (0, 0, H_ * .95), .24, .03, 8)
    z_ = 1.3
    while z_ < H_ - .15:
        R_ = 2.7 * (1 - z_ / H_) ** .85 + .12; nb = max(5, int(15 * R_ / 2.7) + 4); a0 = rd.uniform(0, 6)
        for q in range(nb):
            a = a0 + 6.283 * q / nb + rd.uniform(-.2, .2); d_ = Vector((math.cos(a), math.sin(a), 0)); L_ = R_ * rd.uniform(.75, 1.12)
            for i in range(int(4 + L_ * 5)):
                t = (i + .5) / int(4 + L_ * 5); c_ = d_ * L_ * t + Vector((0, 0, z_ - .42 * L_ * t * t + rd.uniform(-.06, .06)))
                for s in (-1, 1): sd = Vector((-d_.y, d_.x, 0)) * s; leafcard(bm, vc, c_ + sd * .14 * (1.2 - t), (Vector((0, 0, 1)) + d_ * .5 + sd * rd.uniform(-.4, .6)).normalized(), (sd + d_ * .9).normalized(), .17, .46, .35 + .85 * t * rd.uniform(.7, 1.15))
        z_ += .40
    return ob_from("pine", bm, [mat("bark", hexc("#5a4230"), .9, haze=700), mat("needle", hexc("#2c4d2a"), .75, kind="leaf", haze=700)], data=True)
def oak(seed):
    rd = random.Random(seed); bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc"); cyl(bm, (0, 0, 0), (.1, 0, 3.4), .34, .2, 9); C_ = []
    for q in range(17):
        a = rd.uniform(0, 6.28); r_ = 2.5 * math.sqrt(rd.random()); c_ = Vector((r_ * math.cos(a), r_ * math.sin(a), 5.0 + rd.uniform(-1.3, 2.3) * (1 - r_ / 4))); C_.append((c_, rd.uniform(1.0, 1.55))); cyl(bm, (.1, 0, 3.0), c_, .10, .03, 5)
    for c_, r_ in C_:
        for i in range(300):
            z_ = rd.uniform(-.75, 1); a = rd.uniform(0, 6.28); s_ = math.sqrt(1 - z_ * z_); d_ = Vector((s_ * math.cos(a), s_ * math.sin(a), z_)); p_ = c_ + d_ * r_ * rd.uniform(.78, 1.08)
            leafcard(bm, vc, p_, (d_ + Vector((rd.uniform(-.7, .7), rd.uniform(-.7, .7), rd.uniform(-.3, .8)))).normalized(), Vector((rd.uniform(-1, 1), rd.uniform(-1, 1), rd.uniform(-1, .4))).normalized(), .24, .34, .5 + .35 * (z_ + .75) + rd.uniform(-.12, .15))
    return ob_from("oak", bm, [M["bark"], mat("oakleaf", hexc("#44682a"), .7, kind="leaf", haze=700)], data=True)
PINES, OAKS = [pine(1), pine(2)], [oak(1), oak(2)]
def tree(x, y, s, kind):
    o = bpy.data.objects.new("tree", rg.choice(PINES if kind else OAKS)); C_W.objects.link(o); o.location = (x, y, gz(x, y) - .1); o.rotation_euler = (0, 0, rg.uniform(0, 6.28)); o.scale = (s * rg.uniform(.9, 1.1), s * rg.uniform(.9, 1.1), s)
for q in range(150):
    a = math.radians(rg.uniform(-55, 235)); r_ = rg.uniform(30, 105); x, y = r_ * math.cos(a), r_ * math.sin(a)
    if abs(math.degrees(a) - 68) < 13 and r_ > 30: continue          # 留一個缺口看到湖和遠山
    tree(x, y, rg.uniform(.75, 1.35) * (1 if r_ > 40 else .8), rg.random() < .6)
bm = bmesh.new()                                               # 遠山（兩層）
for ring, (rad, hh, sd) in enumerate(((330, 62, 1), (560, 130, 5))):
    pr = None
    for q in range(161):
        a = 6.283 * q / 160; h_ = hh * (.45 + .3 * math.sin(a * 3 + sd) + .2 * math.sin(a * 7 + sd * 2) + .10 * math.sin(a * 17 + sd) + .05 * math.sin(a * 41)); col_ = [bm.verts.new((r2 * math.cos(a), r2 * math.sin(a), z2)) for r2, z2 in ((rad - 110, -6), (rad - 50, max(0, h_) * .55), (rad, max(4, h_)), (rad + 40, -5))]
        if pr:
            for i in range(3): bm.faces.new((pr[i], col_[i], col_[i + 1], pr[i + 1]))
        pr = col_
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from("hills", bm, mat("hill", rough=.95, kind="hill", haze=420), True)
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=1, matrix=Matrix.Translation((48, 118, .9)) @ Matrix.Diagonal((46, 34, 1, 1))); ob_from("lake", bm, mat("lake", hexc("#3f7fa8"), .06, coat=.5))

# ============================================================ 光與天空
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND")
SUN = Vector(P.get("sun_dir", (.74, .46, -.50))).normalized()
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0, (*hexc("#f0e6d6"), 1); e[1].position, e[1].color = .9, (*hexc("#5f9ad2"), 1)
for p_, h_ in ((.10, "#c6dcea"), (.32, "#a0cbea"), (.6, "#78afdf")): cr.color_ramp.elements.new(p_).color = (*hexc(h_), 1)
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

fl_ = bpy.data.lights.new("fill", "AREA"); fl_.size = 9; fl_.energy = P.get("fill", 480); fl_.color = (1, .90, .78); fl_.use_shadow = False      # 氣球團遮住太陽時，屋子正面不要全黑
flo = bpy.data.objects.new("fill", fl_); sc.collection.objects.link(flo); flo.location = (-5, -13, 7); flo.rotation_euler = (Vector((0, 0, 2)) - flo.location).to_track_quat("-Z", "Y").to_euler()

# ============================================================ 每一格
STR_N = 110; _fi = np.arange(STR_N); _sz = -np.cos(np.radians(62) * np.sqrt((_fi + .5) / STR_N)); _sa = _fi * 2.39996; _sr = np.sqrt(1 - _sz ** 2)
STR_D = np.stack([_sr * np.cos(_sa), _sr * np.sin(_sa), _sz], 1); STR_H = np.array([HOOKX[int(np.clip(round((d[0] + .9) / 1.8 * 5), 0, 5))] for d in STR_D])
STRO = bpy.data.objects.new("strings", bpy.data.meshes.new("strings")); C_W.objects.link(STRO); STRO.data.materials.append(mat("cord", (.86, .84, .78), .7))
SEG = 7; _q = np.arange(SEG); _f = np.concatenate([np.stack([i * 3 + j + 0 * _q[:1], i * 3 + (j + 1) % 3 + 0 * _q[:1], (i + 1) * 3 + (j + 1) % 3 + 0 * _q[:1], (i + 1) * 3 + j + 0 * _q[:1]], 1) for i in range(SEG) for j in range(3)])
def set_state(tau, campos):
    n = count(tau); r = R_of(n); zb, zc, xb, xc = (at(tau, j) for j in (2, 3, 4, 5))
    up = PLAT + zb; CAB.location = (xb, 0, up)
    lt = tau - (LIFT_T or 1e9); wob = math.exp(-max(0, lt) / 2.2) * (1 if lt > 0 else 0)
    CAB.rotation_euler = (math.radians(1.3) * wob * math.sin(lt * 2.7), -math.radians(2.4) * wob * math.sin(lt * 2.1) + .5 * (xc - xb) / (ROPE + r) * s01(lt / 1.5), math.radians(5) * (1 - math.cos(max(0, lt) * .22)))
    NEED.rotation_euler = (0, -ang(at(tau, 1)), 0)
    bpy.context.view_layer.update(); RM = CAB.matrix_world
    cen = np.array([xc, 0, PLAT + RIDGE + ROPE + zc + r * 1.02])
    kmax = min(N3, int(np.searchsorted(JOIN, tau + 1.7))); idx = np.arange(kmax)
    s = (tau - (JOIN[:kmax] - FLY[:kmax])) / FLY[:kmax]; keep = (s > 0) & ((s < 1) | (SR[:kmax] > r - P.get("shell", 1.0)))
    idx = idx[keep]; s = np.clip(s[keep], 0, 1)
    tw = tau * 1.3; brea = np.stack([np.sin(tw + PHASE[idx]), np.cos(tw * 1.1 + PHASE[idx] * 1.7), np.sin(tw * .9 + PHASE[idx] * 2.3)], 1) * .012
    sway = .02 * r * np.stack([np.sin(tau * 1.1 + SLOT[idx, 2] * .35), np.cos(tau * .9 + SLOT[idx, 2] * .3), 0 * s], 1)
    tgt = cen + SLOT[idx] + brea + sway; pos = tgt.copy(); fl = np.nonzero(s < 1)[0]
    if len(fl):
        k_ = idx[fl]; u = s[fl][:, None]; u = 1 - (1 - u) ** 1.7; hd = tgt[fl] - cen; hl = np.linalg.norm(hd[:, :2], axis=1)[:, None] + 1e-6
        p1 = np.concatenate([(SRC[k_, :2] * .52 + hd[:, :2] / hl * (r + 1.0) * .26), np.maximum(3.0, cen[2] + .15 * hd[:, 2:3] - .45 * r)], 1)
        j_ = np.stack([np.sin(PHASE[k_] * 5 + tau * 3), np.cos(PHASE[k_] * 7 + tau * 2.6), np.sin(PHASE[k_] * 3)], 1) * (.34 * np.sin(np.pi * u)) * (1 + r * .05)
        pos[fl] = (1 - u) ** 2 * SRC[k_] + 2 * u * (1 - u) * p1 + u * u * tgt[fl] + j_
    kn = np.array([xb, 0, up + RIDGE]); d = pos - kn; th = np.arccos(np.clip(d[:, 2] / np.linalg.norm(d, axis=1), -1, 1)); ph = np.arctan2(d[:, 1], d[:, 0])
    rot = np.stack([0 * th, th * np.where(s < 1, .3, 1) + .12 * np.sin(PHASE[idx] * 3 + tau), ph], 1); scl = SIZE[idx] * np.where(s < 1, np.clip(.25 + s * 5, 0, 1), 1)
    hi = n <= N2 * 1.3 and tau < D0 + .8; emp = np.zeros((0, 3))
    fill(B_HI, *( (pos, rot, scl, COL4[idx]) if hi else (emp, emp, []) )); fill(B_LO, *( (emp, emp, []) if hi else (pos, rot, scl, COL4[idx]) ))
    vs = []; act = n > 3
    if act:                                                # 繩子：屋脊掛鉤 → 氣球團下半部
        slack = 1 + .25 * max(0, 1 - n / 400)
        for q in range(STR_N if n > 800 else max(4, int(STR_N * n / 800))):
            a = np.array(RM @ Vector((STR_H[q], 0, RIDGE + .24))); dd = STR_D[q]; b_ = cen + dd * np.array([r * .85, r * .85, r]) * .97; m_ = (a + b_) / 2; t_ = np.linspace(0, 1, SEG + 1)[:, None]
            ln_ = a + (b_ - a) * t_; ln_[:, :2] += (np.sin(np.pi * t_) * .05 * r * (dd[:2])); rad = max(.006, .00055 * np.linalg.norm(m_ - np.array(campos)))
            v_ = (b_ - a) / np.linalg.norm(b_ - a); e1 = np.cross(v_, [0, 1, .1]); e1 /= np.linalg.norm(e1); e2 = np.cross(v_, e1)
            vs.append(np.stack([ln_ + rad * (math.cos(g) * e1 + math.sin(g) * e2) for g in (0, 2.094, 4.189)], 1).reshape(-1, 3))
    me = STRO.data; me.clear_geometry()
    if vs:
        V = np.concatenate(vs); nv = (SEG + 1) * 3; F = np.concatenate([_f + q * nv for q in range(len(vs))]); me.from_pydata(V.tolist(), [], F.tolist()); me.update()
    return n, zb

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 1500
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
CUT1 = P.get("cut1", (LIFT_T or 10.2) - .35); CUT2 = CUT1 + P.get("close", 2.0)          # 離地特寫的起訖
KB = [(0, (-.3, -11.2, 1.5, .25, 0, 4.2, 24)), (C0, (-.7, -11.8, 1.5, .25, 0, 4.6, 24)), (C1, (-1.6, -13.0, 1.4, .3, 0, 6.0, 23)), (D0, (-1.9, -13.6, 1.35, .3, 0, 6.2, 23)), (D0 + 2.4, (-2.6, -16.8, 1.2, .2, 0, 8.2, 21)), (CUT1, (-3.0, -18.6, 1.1, .1, 0, 9.6, 20))]
KE1 = [(0, (.6, -10.6, .95, 1.12, 0, 2.95, 26)), (2.0, (.3, -10.2, .7, 1.12, 0, 3.2, 26))]
KE2 = [(0, (-6.0, -15.6, 1.1, 0, 0, 9.0, 20, 0)), (2.2, (-7.6, -15.6, 1.4, 0, 0, 8.6, 20, .45)), (4.6, (-8.4, -16.4, 2.4, 0, 0, 9.2, 20, 1)), (7.4, (-5.0, -17.8, 3.0, 0, 0, 8.7, 20, 1))]      # 最後一欄：鏡頭跟著木屋升高的比例
def pose(tau):
    if tau < CUT1: v = pchip(*zip(*KB), tau); z_ = 0; nm = "B"
    elif tau < CUT2: v = pchip(*zip(*KE1), tau - CUT1); z_ = 0; nm = "E1"
    else:
        v = pchip(*zip(*KE2), tau - CUT2); z_ = at(tau, 2); nm = "E2"; c = float(v[7]); p = Vector(v[:3]); g = Vector(v[3:6]); xb = at(tau, 4) * c; return Vector((p.x + xb, p.y, p.z + z_ * c)), Vector((g.x + xb, g.y, g.z + z_ * lerp(.55, 1, c))), float(v[6]), nm
    return Vector(v[:3]), Vector(v[3:6]), float(v[6]), nm
def goto(fr):
    U = (fr - 1) / FPS; tau = tau_of(U); p, g, lens, nm = pose(tau)
    w_ = U * 2 * math.pi / (OUT_END / FPS); hh = .035 if nm != "E1" else .012       # 手持晃動：整數週期，頭尾相接
    g = g + Vector((math.sin(w_ * 7) + .5 * math.sin(w_ * 19 + 2), 0, .8 * math.sin(w_ * 9 + 1) + .4 * math.sin(w_ * 23))) * hh
    cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; cam.data.clip_start = .12 if nm != "E1" else .3
    for o in (MAN, MAN2): o.hide_render = nm == "E1"          # 特寫只看縫隙和指針
    n, zb = set_state(tau, p); return nm, tau, n, zb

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
sc.view_settings.exposure = P.get("exposure", .72); r.use_motion_blur = False      # 慢速升空、60 格輸出，不需要動態模糊
try:
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers"); hs = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
    hs.inputs["Saturation"].default_value = P.get("sat", 1.12)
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
