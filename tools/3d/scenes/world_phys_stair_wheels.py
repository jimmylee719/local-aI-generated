"""同一座樓梯、同一台推車、同樣直徑的三種輪子（圓輪、三連輪、對數螺線輪），誰載水上樓不會灑（Wrecktonic，2026-12-26）。
- **只差輪子**：三種輪子最外圈都是直徑 59 公分，前後軸剛好差 3 階，所以兩個軸永遠同一個相位、車身不會前後傾。都是每 0.65 秒上一階、輪軸沿自己的路徑等速。
- **輪軸路徑是幾何算的**：圓輪＝平的一段＋繞階梯邊緣的圓弧；三連輪＝卡在牆角翻 120°；螺線輪＝把「輪軸到樓梯的距離」當半徑，
  dθ/du = 1/d(u)，直線路面對應對數螺線（Hall & Wagon, Roads and Wheels, 1992）。踏面 28、高 17.5 公分時，4 瓣剛好一瓣一階，輪軸走直線。
- **水**：長方形水箱的線性晃動模態（前 5 個），被水箱加速度推；超過箱緣的部分就灑出去，水位跟著降。橡膠和彈簧用 30 毫秒的平滑代替。
- 468 格：三台一起上 → 圓輪近景 → 三連輪近景 → 螺線輪近景（接觸點、輪軸直線）→ 三條軸跡 → 剩多少水 → 倒帶接回第 1 格。
用法：Blender -b --factory-startup -noaudio -P world_phys_stair_wheels.py -- params.json outdir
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
# ============================================================ 幾何與物理
T, R = .28, .175; HY = math.hypot(T, R); AL = math.atan2(R, T); M1, M2 = R / T, T / R; CA, SAL = math.cos(AL), math.sin(AL)
NP = 4; LR = 2 * math.pi / NP / (1 / M1 + 1 / M2); DMIN = T * R / HY / (math.exp(LR) - 1); DMAX = DMIN * math.exp(LR); RO = DMAX
ARM = HY / math.sqrt(3); SR = RO - ARM          # 三連輪：臂長讓下一顆小輪剛好落進下一階的牆角
TSTEP = P.get("tstep", .65); SIG = .030; TL, TWD, TH, LEV0 = .34, .24, .30, .285; G = 9.81
def seg(kind, n=4000):
    """一階的輪軸路徑（相對這一階踏面前緣）與轉角，等弧長。"""
    if kind == 0:
        c = math.sqrt(RO * RO - (RO - R) ** 2); fl = T - c; a0 = math.atan2(RO - R, -c); p1 = np.linspace(0, 1, n // 8, endpoint=False); q = np.linspace(a0, math.pi / 2, n)
        x = np.r_[p1 * fl, T + RO * np.cos(q)]; z = np.r_[0 * p1 + RO, R + RO * np.sin(q)]; th = np.r_[p1 * fl / RO, fl / RO + a0 - q]
    elif kind == 1:
        a = np.linspace(math.pi + AL - math.pi / 6, AL + math.pi / 6, n); x = T - SR + ARM * np.cos(a); z = SR + ARM * np.sin(a); th = a[0] - a
    else:
        u = np.linspace(0, HY, n); x = u * CA - DMIN * SAL; z = u * SAL + DMIN * CA; u1 = (DMAX - DMIN) / M1
        th = np.where(u < u1, np.log((DMIN + M1 * np.minimum(u, u1)) / DMIN) / M1, LR / M1 + np.log(DMAX / (DMAX - M2 * np.maximum(u - u1, 0))) / M2)
    L = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(z)))]; return x, z, th, L / L[-1]
SEG = [seg(k) for k in range(3)]
def axle(k, s):
    s = np.asarray(s, float); i = np.floor(s); f = s - i; x, z, th, L = SEG[k]
    return i * T + np.interp(f, L, x), i * R + np.interp(f, L, z), i * th[-1] + np.interp(f, L, th)
# 影片秒 U → 物理秒
TK = [(0, 0), (2.35, 2.35), (2.9, 2.72), (5.2, 3.90), (5.75, 4.25), (8.0, 5.40), (8.5, 5.75), (10.2, 6.75), (12.5, 7.66), (13.2, 8.22), (14.45, 9.70), (15.1, 10.14), (17.2, 10.42), (17.45, 10.44)]
UR, UEND = 17.45, (OUT_END - 1) / FPS; TEND = TK[-1][1]
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
def tp_of(U):
    if U <= UR: return float(pchip([a for a, _ in TK], [[b] for _, b in TK], U)[0])
    k = (U - UR) / (UEND - UR); return TEND * (1 - (k * k * k * (k * (6 * k - 15) + 10) * .8 + .2 * k * k * (3 - 2 * k)) )
MOD = np.arange(1, 6); GX = np.linspace(0, 1, 41); CMAT = np.cos(np.outer(GX, MOD) * math.pi)
def sim(k, t0=-.65, t1=TEND + .1, dt=1 / 2000):
    t = np.arange(t0 - .3, t1 + .3, dt); x, z, _ = axle(k, t / TSTEP); m_ = int(4 * SIG / dt)
    g = np.exp(-.5 * (np.arange(-m_, m_ + 1) * dt / SIG) ** 2); g /= g.sum()
    xs = np.convolve(x - t * T / TSTEP, g, "same") + t * T / TSTEP; zs = np.convolve(z - t * R / TSTEP, g, "same") + t * R / TSTEP
    ax = np.gradient(np.gradient(xs, dt), dt); az = np.gradient(np.gradient(zs, dt), dt); m = (t >= t0) & (t <= t1); t, xs, zs, ax, az = [q[m] for q in (t, xs, zs, ax, az)]
    a = np.zeros(5); v = np.zeros(5); n = MOD; lev = LEV0; A = np.zeros((len(t), 5)); LV = np.zeros(len(t)); Q = np.zeros((len(t), 2)); frc = np.where(n % 2 == 1, 4 * TL / (n * n * math.pi ** 2), 0)
    for i in range(len(t)):
        w2 = G * n * math.pi / TL * np.tanh(n * math.pi * max(lev, .02) / TL); ge = max(-.4, 1 + az[i] / G); z_ = .015 * (1 + .6 * n) + .6 * abs(a[0])
        v += (-2 * z_ * np.sqrt(w2) * v - w2 * ge * a + w2 * frc * ax[i] / G) * dt; a = a + v * dt
        ex = np.maximum(0, lev + CMAT @ a - TH); E = ex.mean()
        if E > 0:
            if t[i] >= 0:
                o = min(E, E * 28 * dt); lev -= o; sd = ex[:20].sum() / ex.sum(); Q[i] = (o * sd, o * (1 - sd)); q = 1 - min(.5, 3 * dt * (E / .004) ** .5); a = a * q; v = v * q
            else: a = a * (1 - 10 * dt); v = v * (1 - 10 * dt)
        A[i] = a; LV[i] = lev
    return dict(t=t, x=xs, z=zs, vx=np.gradient(xs, dt), vz=np.gradient(zs, dt), A=A, L=LV, Q=Q * TL * TWD * 1e3)
SIM = [sim(k) for k in range(3)]
def at(k, key, t):
    S = SIM[k]; i = (t - S["t"][0]) * 2000; j = int(min(max(i, 0), len(S["t"]) - 2)); f = min(max(i - j, 0), 1); return S[key][j] * (1 - f) + S[key][j + 1] * f
def bump(k): x, z, *_ = SEG[k]; d = z * CA - x * SAL; return float(d.max() - d.min())
STATS.update(names=["round", "tri-star", "spiral"], wheel_cm=round(RO * 200, 1), step_cm=[28, 17.5], tstep_s=TSTEP, axle_bump_cm=[round(bump(k) * 100, 1) for k in range(3)], tank_L=round(TL * TWD * LEV0 * 1e3, 1),
             left_pct=[round(float(at(k, "L", TEND)) / LEV0 * 100) for k in range(3)], lost_L=[round(float(LEV0 - at(k, "L", TEND)) * TL * TWD * 1e3, 1) for k in range(3)], steps=round(TEND / TSTEP, 1))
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
for o_ in list(C_W.objects):
    if o_.name.split(".")[0] in ("slab", "ground", "stones", "container"): o_.location.z += -9 * .175 - .35
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=9000); bmesh.ops.translate(bm, vec=(0, 0, -9 * .175 - .9), verts=bm.verts[:]); ob_from("far", bm, mat("farm", hexc("#d3b48c"), .95, haze=900))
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
# ============================================================ 樓梯：三座一樣的，一座比一座高
LY, LZ = [0, .80, 1.60], [0, 1.30, 2.60]; HWY = .34; S0, S1 = -9, 31; ZG = -9 * R - .35      # ZG＝地面高度
LCOL = ["#d5281c", "#ffc400", "#1f9a3c"]; JUICE = hexc("#0a86d8")
conc = concrete()
def wallmat():
    m = mat("wall", hexc("#b9b2a6"), .86); N_, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); tc = N_.new("ShaderNodeTexCoord"); c = hexc("#aba395")
    for s, d, lo, hi, st in ((.7, 6, .74, 1.16, (1, 1, 1)), (3.0, 7, .82, 1.10, (3, 1, .35)), (46, 3, .90, 1.07, (1, 1, 1))):
        mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = st; L.new(tc.outputs["Object"], mp.inputs[0]); n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = s; n.inputs["Detail"].default_value = d; L.new(mp.outputs[0], n.inputs["Vector"])
        r_ = N_.new("ShaderNodeMapRange"); L.new(n.outputs["Fac"], r_.inputs["Value"]); [setattr(r_.inputs[k_], "default_value", v_) for k_, v_ in (("From Min", .3), ("From Max", .7), ("To Min", lo), ("To Max", hi))]
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs["Factor"].default_value = 1; q = [s_ for s_ in x.inputs if s_.type == "RGBA"]; (L.new(c, q[0]) if hasattr(c, "links") else setattr(q[0], "default_value", (*c, 1))); L.new(r_.outputs[0], q[1]); c = next(s_ for s_ in x.outputs if s_.type == "RGBA")
    L.new(c, b.inputs["Base Color"]); return m
WALL = wallmat(); NOSE = mat("nose", hexc("#26282b"), .62, .2); STEP = mat("stepc", hexc("#cfc8bb"), .8, kind="paint")
for k in range(3):
    y, zo = LY[k], LZ[k]; lane = _craft.paint(f"lane{k}", hexc(LCOL[k]), .45, 0, .1, worn=(hexc("#b5aea2"), .06), grime=.22, scale=4, micro=.05)
    bm = bmesh.new(); bw = bmesh.new(); bn = bmesh.new(); bl = bmesh.new(); holes = []
    for i in range(S0, S1):
        z = zo + i * R; box(bm, (i * T + .0012, y - HWY, z - R + .0008), ((i + 1) * T + .03, y + HWY, z), .0035, 2)
        if i % 3 == 0:
            zt = z - R - .002; zz = zt; q = 0
            while zz > ZG - 1.2 and q < 9: box(bw, (i * T + .004, y - HWY + .022, max(zz - .70, ZG - 1.2)), ((i + 3) * T - .004, y + HWY - .02, zz - .006), .006, 2); zz -= .70; q += 1
            for j, (dx, dz) in enumerate(((.14, .18), (.70, .18), (.14, .52), (.70, .52))): holes += [((i * T + dx, y - HWY + .0215, zt - dz - q_ * .70), (0, -1, 0)) for q_ in range(3)]
        if i % 3: box(bw, (i * T, y - HWY + .022, zo + (i - i % 3) * R - R - .02), ((i + 1) * T, y + HWY - .02, z - R - .002))
        for a_ in (.012, .026, .040): box(bn, (i * T + a_, y - HWY + .02, z - .002), (i * T + a_ + .009, y + HWY - .02, z + .0006))
        box(bl, (i * T + .0008, y - HWY - .003, z - .052), ((i + 1) * T - .004, y - HWY + .004, z - .012), .0015, 1)      # 側面色帶
    ob_from(f"steps{k + 1}", bm, STEP); ob_from(f"wall{k + 1}", bw, WALL); ob_from(f"nose{k + 1}", bn, NOSE); ob_from(f"band{k + 1}", bl, lane); _craft.rivets(f"tie{k + 1}", holes, .013, NOSE, None, 10)
    for i in range(S0 + 1, S1): text(str(i - S0), .062, ((i + .5) * T, y - HWY - .0006, zo + i * R - .112), (math.pi / 2, 0, 0), mat("num", hexc("#5a564f"), .8), .001, .0005, f"no{k}_{i}")
# ============================================================ 輪子
rubber = mat("rubber", hexc("#17181a"), .72, kind=None); RUBB = _craft.paint("rubb", hexc("#1d1f22"), .74, 0, grime=.25, scale=14, micro=.3); alu = _craft.paint("alu", hexc("#b9bdc1"), .30, .92, micro=.04); dkm = _craft.paint("dkm", hexc("#2c3036"), .45, .55, micro=.06); spring = mat("spring", hexc("#e8542a"), .35, .2)
PAINT = [_craft.paint(f"cp{k}", hexc(LCOL[k]), .38, 0, .25, worn=(hexc("#8d8f92"), .05), grime=.2, scale=5, micro=.06) for k in range(3)]
WW = .062       # 輪寬
def DY(side): return sorted((side * (WW / 2 - .014), side * (WW / 2 - .026)))      # 輪盤靠外側的薄板
def plate(bm, outer, holes, y0, y1, mi=0):
    """外輪廓＋孔（x,z 逆時針）擠成 y0..y1 的板。"""
    from mathutils.geometry import tessellate_polygon
    loops = [[Vector((x, z, 0)) for x, z in l] for l in [outer] + holes]; tri = tessellate_polygon(loops); pts = [q for l in loops for q in l]; a = [bm.verts.new((q.x, y0, q.y)) for q in pts]; b = [bm.verts.new((q.x, y1, q.y)) for q in pts]
    for t in tri:
        for vs in ((a[t[0]], a[t[1]], a[t[2]]), (b[t[2]], b[t[1]], b[t[0]])):
            try: bm.faces.new(vs).material_index = mi
            except ValueError: pass
    o = 0
    for l in loops:
        n = len(l)
        for j in range(n): f = bm.faces.new((a[o + j], b[o + j], b[o + (j + 1) % n], a[o + (j + 1) % n])); f.material_index = mi; f.smooth = True
        o += n
def circ(cx, cz, r, n=28, ph=0): return [(cx + r * math.cos(ph + 2 * math.pi * j / n), cz + r * math.sin(ph + 2 * math.pi * j / n)) for j in range(n)]
def spiral(k_=26):
    """輪廓極座標 (θ, r)，θ=0 是第一個凹點，逆時針；接觸方向＝正下（樓梯座標）時轉角 0。"""
    o = []; th = 0
    for p in range(NP):
        for j in range(k_): x = LR / M1 * j / k_; o.append((th + x, DMIN * math.exp(M1 * x)))
        th += LR / M1
        for j in range(k_): x = LR / M2 * j / k_; o.append((th + x, DMAX * math.exp(-M2 * x)))
        th += LR / M2
    return o
SPR = spiral()
def inset(pts, d):
    """多邊形往內縮（尖角用斜接、限制長度）。"""
    P_ = np.array(pts); a = P_ - np.roll(P_, 1, 0); b = np.roll(P_, -1, 0) - P_; na = np.stack([-a[:, 1], a[:, 0]], 1); nb = np.stack([-b[:, 1], b[:, 0]], 1); na /= np.linalg.norm(na, axis=1)[:, None]; nb /= np.linalg.norm(nb, axis=1)[:, None]; m = na + nb; m /= np.maximum(1e-9, np.linalg.norm(m, axis=1))[:, None]; return P_ + m * (d / np.maximum(.45, (m * na).sum(1)))[:, None]
def wheel(k, nm, side):
    """輪心在原點，軸是 y；side＝−1 朝鏡頭。回傳 (轉動的 empty, 三連輪的小輪清單)。"""
    e = bpy.data.objects.new(nm, None); C_W.objects.link(e); y0, y1 = -WW / 2, WW / 2; small = []; bolts = []
    def add(tag, bm, m, bev=.003, par=e, wn=True):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6); o = ob_from(nm + tag, bm, m, parent=par)
        if bev: _craft.finish(o, bev, None, 2, 40)
        return o
    if k == 0:
        prof = [(RO - .040, y0 + .004), (RO - .020, y0), (RO - .006, y0 + .005), (RO, y0 + .016), (RO, y1 - .016), (RO - .006, y1 - .005), (RO - .020, y1), (RO - .040, y1 - .004)]; bm = bmesh.new(); n = 96; rg = [[bm.verts.new((r_ * math.cos(6.28318 * j / n), y, r_ * math.sin(6.28318 * j / n))) for r_, y in prof] for j in range(n)]
        for j in range(n):
            for q in range(len(prof)): bm.faces.new((rg[j][q], rg[j][(q + 1) % len(prof)], rg[(j + 1) % n][(q + 1) % len(prof)], rg[(j + 1) % n][q]))
        o = add("_tyre", bm, RUBB, 0); [setattr(p, "use_smooth", True) for p in o.data.polygons]
        slots = []
        for j in range(5):
            a = j * 2 * math.pi / 5; w_ = .40; slots.append([(.215 * math.cos(a + q * w_), .215 * math.sin(a + q * w_)) for q in np.linspace(-1, 1, 12)] + [(.095 * math.cos(a - q * w_ * .72), .095 * math.sin(a - q * w_ * .72)) for q in np.linspace(-1, 1, 7)])
        bm = bmesh.new(); plate(bm, circ(0, 0, RO - .036, 96), slots, *DY(side)); add("_disc", bm, PAINT[k]); bolts = [((.075 * math.cos(q * 1.2566 + .63), side * (WW / 2 - .014), .075 * math.sin(q * 1.2566 + .63)), (0, side, 0)) for q in range(5)] + [((.236 * math.cos(q * .3141), side * (WW / 2 - .014), .236 * math.sin(q * .3141)), (0, side, 0)) for q in range(20)]
    elif k == 1:
        c = [(ARM * math.cos(a), ARM * math.sin(a)) for a in (math.radians(90), math.radians(210), math.radians(330))]; out = []
        for j in range(3):          # Y 形支架：臂端圓頭、臂間凹弧
            a = math.radians(90 + 120 * j); out += [(ARM * math.cos(a) + .034 * math.cos(a + q), ARM * math.sin(a) + .034 * math.sin(a + q)) for q in np.linspace(-1.7, 1.7, 14)]; a2 = a + math.pi / 3; out += [(.058 * math.cos(a2 + q) , .058 * math.sin(a2 + q)) for q in np.linspace(-.35, .35, 5)]
        for yy, tg in ((side * (WW / 2 + .004), "_ya"), (-side * (WW / 2 + .004), "_yb")): bm = bmesh.new(); plate(bm, out, [circ(ARM * .55 * math.cos(math.radians(90 + 120 * j)), ARM * .55 * math.sin(math.radians(90 + 120 * j)), .017, 20) for j in range(3)], yy - .005, yy + .005); add(tg, bm, PAINT[k], .002)
        for j, (cx, cz) in enumerate(c):
            s_ = bpy.data.objects.new(f"{nm}_s{j}", None); C_W.objects.link(s_); s_.parent = e; s_.location = (cx, 0, cz); small.append(s_); bm = bmesh.new(); prof = [(SR - .034, y0 + .008), (SR - .010, y0 + .002), (SR, y0 + .012), (SR, y1 - .012), (SR - .010, y1 - .002), (SR - .034, y1 - .008)]; n = 60; rg = [[bm.verts.new((r_ * math.cos(6.28318 * q / n), y, r_ * math.sin(6.28318 * q / n))) for r_, y in prof] for q in range(n)]
            for q in range(n):
                for w_ in range(len(prof)): bm.faces.new((rg[q][w_], rg[q][(w_ + 1) % 6], rg[(q + 1) % n][(w_ + 1) % 6], rg[(q + 1) % n][w_]))
            o = add(f"_t{j}", bm, RUBB, 0, s_); [setattr(p, "use_smooth", True) for p in o.data.polygons]; bm = bmesh.new(); plate(bm, circ(0, 0, SR - .031, 48), [circ(.047 * math.cos(q * 1.2566), .047 * math.sin(q * 1.2566), .011, 14) for q in range(5)], y0 + .014, y1 - .014); add(f"_r{j}", bm, alu, .0015, s_); bm = bmesh.new(); cyl(bm, (cx, -WW / 2 - .018, cz), (cx, WW / 2 + .018, cz), .012, seg=6); add(f"_ax{j}", bm, dkm, .0015)
    else:
        pts = [(r_ * math.cos(a), r_ * math.sin(a)) for a, r_ in SPR]; ins = [tuple(q) for q in inset(pts, .016)]
        bm = bmesh.new(); n = len(pts); V = [[bm.verts.new((x, y, z)) for x, z in l] for l, y in ((pts, y0), (pts, y1), (ins, y1), (ins, y0))]
        for q in range(4):
            for j in range(n): f = bm.faces.new((V[q][j], V[q][(j + 1) % n], V[(q + 1) % 4][(j + 1) % n], V[(q + 1) % 4][j])); f.smooth = q in (0, 2)
        add("_tyre", bm, RUBB, .003); hl = []
        for p in range(NP):
            a = p * 2 * math.pi / NP + LR / M1; hl += [circ(.183 * math.cos(a - .10), .183 * math.sin(a - .10), .030, 28), circ(.128 * math.cos(a - .34), .128 * math.sin(a - .34), .019, 22)]
        bm = bmesh.new(); plate(bm, ins, hl, *DY(side)); add("_disc", bm, PAINT[k], .002); bolts = [((.088 * math.cos(q * math.pi / 4 + .2), side * (WW / 2 - .014), .088 * math.sin(q * math.pi / 4 + .2)), (0, side, 0)) for q in range(8)]
    bm = bmesh.new(); cyl(bm, (0, -WW / 2 - .012, 0), (0, WW / 2 + .012, 0), .042, seg=40); cyl(bm, (0, side * (WW / 2 + .010), 0), (0, side * (WW / 2 + .026), 0), .026, seg=6); add("_hub", bm, alu, .003); bolts += [((.032 * math.cos(q * 1.0472), side * (WW / 2 + .0118), .032 * math.sin(q * 1.0472)), (0, side, 0)) for q in range(6)]
    _craft.rivets(nm + "_b", bolts, .0055, alu, e, 8); return e, small
# ============================================================ 推車（原點＝兩軸中點；底盤跟著輪軸，水箱在彈簧上）
WBX, WBZ = 3 * T, 3 * R; YW = .245; DECK = .355; CARTS = []; PCT = []
glass = bpy.data.materials.new("glass"); glass.use_nodes = True; GN, GL = glass.node_tree.nodes, glass.node_tree.links; GB = next(n for n in GN if n.type == "BSDF_PRINCIPLED"); GB.inputs["Base Color"].default_value = (.80, .93, .96, 1); GB.inputs["Roughness"].default_value = .04; GB.inputs["Alpha"].default_value = .06; glass.surface_render_method = "BLENDED"; glass.use_transparent_shadow = True
gedge = mat("gedge", hexc("#bfe3e6"), .15, emit=.12); JM = mat("juice", JUICE, .10, coat=.5); JB = next(n for n in JM.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); JN, JL = JM.node_tree.nodes, JM.node_tree.links
at_ = JN.new("ShaderNodeAttribute"); at_.attribute_name = "dep"; cr_ = JN.new("ShaderNodeValToRGB"); e_ = cr_.color_ramp.elements; e_[0].position, e_[0].color = 0, (*hexc("#c9f3ff"), 1); e_[1].position, e_[1].color = 1, (*hexc("#0459b4"), 1)
for p_, h_ in ((.028, "#7fd8f7"), (.075, "#1fa0e6"), (.45, "#0a7bd2")): cr_.color_ramp.elements.new(p_).color = (*hexc(h_), 1)
JL.new(at_.outputs["Fac"], cr_.inputs[0]); JL.new(cr_.outputs[0], JB.inputs["Base Color"]); JL.new(cr_.outputs[0], JB.inputs["Emission Color"]); JB.inputs["Emission Strength"].default_value = .16
DM = mat("dropm", hexc("#4fc0f2"), .06, coat=1.0, emit=.10); DB = next(n for n in DM.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); DB.inputs["Alpha"].default_value = .55; DM.surface_render_method = "BLENDED"
ledm = mat("led", (.012, .013, .016), .35); duckm = _craft.paint("duck", hexc("#ffd21c"), .32, 0, .4, grime=.06, micro=.02); beak = mat("beak", hexc("#ff6a13"), .4); blk = mat("blk", (.01, .01, .012), .25)
for k in range(3):
    e = bpy.data.objects.new(f"cart{k + 1}", None); C_W.objects.link(e); d = bpy.data.objects.new(f"deck{k + 1}", None); C_W.objects.link(d); pm = PAINT[k]; ax_ = [(-WBX / 2, -WBZ / 2), (WBX / 2, WBZ / 2)]; WH = []
    bm = bmesh.new()                                                                      # 底盤：兩根斜樑、橫桿、直立架
    for sy in (-1, 1):
        q = Matrix.Translation((0, sy * .155, 0)) @ Matrix.Rotation(-AL, 4, "Y"); box(bm, (-HY * 1.5 - .05, -.014, -.030), (HY * 1.5 + .05, .014, .030), .004, 2, 0, q)
        for x in (-.135, .135): box(bm, (x - .016, sy * .155 - .013, x * R / T + .02), (x + .016, sy * .155 + .013, DECK - .085), .003, 2)
        box(bm, (-.185, sy * .155 - .015, DECK - .085), (.185, sy * .155 + .015, DECK - .060), .003, 2)
    for x in (-.34, -.20, .20, .34): cyl(bm, (x, -.15, x * R / T), (x, .15, x * R / T), .012, seg=16)
    for x in (-.17, .17): box(bm, (x - .015, -.15, DECK - .084), (x + .015, .15, DECK - .061), .002, 1)
    o = ob_from(f"chassis{k + 1}", bm, pm, parent=e); _craft.finish(o, .002, None, 2)
    bm = bmesh.new(); box(bm, (-.105, -.12, -.075), (.105, .12, .045), .010, 3, 0, Matrix.Translation((0, 0, -.012)) @ Matrix.Rotation(-AL, 4, "Y"))      # 電池馬達箱
    for x, z in ax_: cyl(bm, (x, -YW + .02, z), (x, YW - .02, z), .015, seg=20); cyl(bm, (x, -.145, z), (x, -.175, z), .046, seg=28); cyl(bm, (x, .145, z), (x, .175, z), .046, seg=28); cyl(bm, (x - .0, -.13, z), (x, .13, z), .036, seg=24)
    ob_from(f"motor{k + 1}", bm, dkm, True, parent=e)
    _craft.rivets(f"cb{k + 1}", [((x, -.170, x * R / T + dz), (0, -1, 0)) for x in (-.36, -.25, -.05, .05, .25, .36) for dz in (-.012, .014)] + [((x, -.171, DECK - .0725), (0, -1, 0)) for x in (-.165, -.055, .055, .165)], .0052, alu, e, 8)
    for x, z in ax_:
        for sy in (-1, 1): h, sm = wheel(k, f"w{k + 1}{'r' if x < 0 else 'f'}{'n' if sy < 0 else 'b'}", sy); h.parent = e; h.location = (x, sy * YW, z); WH.append((h, sm))
    SPG = []
    for x in (-.135, .135):                                                               # 彈簧（上端跟水箱、下端跟底盤）
        for sy in (-1, 1):
            cu = bpy.data.curves.new("sp", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = .0042; cu.bevel_resolution = 3; sp_ = cu.splines.new("POLY"); n = 90; sp_.points.add(n - 1)
            for j in range(n): a = j / (n - 1); sp_.points[j].co = (.0165 * math.cos(a * 5 * 6.2832), .0165 * math.sin(a * 5 * 6.2832), a, 1)
            cu.materials.append(spring); o = bpy.data.objects.new(f"spring{k + 1}", cu); C_W.objects.link(o); o.parent = e; o.location = (x, sy * .125, DECK - .060); SPG.append(o)
    bm = bmesh.new(); box(bm, (-.21, -.165, 0), (.21, .165, .022), .004, 2)                # 台面＋水箱座＋護角
    o = ob_from(f"tray{k + 1}", bm, pm, parent=d); _craft.finish(o, .003, None, 2)
    bm = bmesh.new(); hx, hy = TL / 2 + .005, TWD / 2 + .005; z0, z1 = .022, .030 + TH
    box(bm, (-hx - .008, -hy - .008, z0), (hx + .008, hy + .008, z0 + .010), .002, 1)
    ob_from(f"tbase{k + 1}", bm, dkm, True, parent=d)
    bm = bmesh.new()
    for sx in (-1, 1): box(bm, (sx * hx - .0035, -hy, z0 + .010), (sx * hx + .0035, hy, z1))
    for sy in (-1, 1): box(bm, (-hx, sy * hy - .0035, z0 + .010), (hx, sy * hy + .0035, z1))
    o = ob_from(f"glass{k + 1}", bm, glass, parent=d); o.visible_shadow = False
    bm = bmesh.new()
    for sx in (-1, 1):
        for sy in (-1, 1): box(bm, (sx * hx - .006, sy * hy - .006, z0 + .010), (sx * hx + .006, sy * hy + .006, z1), .002, 1)
    for sy in (-1, 1): box(bm, (-hx - .006, sy * hy - .006, z1 - .002), (hx + .006, sy * hy + .006, z1 + .008), .003, 2)
    for sx in (-1, 1): box(bm, (sx * hx - .006, -hy - .006, z1 - .002), (sx * hx + .006, hy + .006, z1 + .008), .003, 2)
    ob_from(f"rim{k + 1}", bm, gedge, parent=d)
    bm = bmesh.new()
    for q in range(1, 6): box(bm, (-hx + .008, -hy - .0045, z0 + .010 + q * .05 - .001), (-hx + (.045 if q % 2 else .060), -hy - .0036, z0 + .010 + q * .05 + .001))
    for q in range(9): box(bm, (-hx + .010 + q * .038, -hy - .0048, z0 + .010 + LEV0 - .0022), (-hx + .034 + q * .038, -hy - .0036, z0 + .010 + LEV0 + .0022))      # 起始水位虛線
    ob_from(f"ticks{k + 1}", bm, WHITE, parent=d)
    bm = bmesh.new(); box(bm, (-.172, -.186, -.088), (.172, -.166, .028), .006, 2); ob_from(f"plate{k + 1}", bm, ledm, parent=d); t_ = text("100%", .112, (0, -.1868, -.030), (math.pi / 2, 0, 0), mat("ledt", (1, .96, .88), .5, emit=1.5), .0018, .0006, f"pct{k + 1}"); t_.parent = d; PCT.append(t_)
    me = bpy.data.meshes.new("juice"); nx, ny = 41, 7; xs_ = np.linspace(-TL / 2 + .0005, TL / 2 - .0005, nx); ys_ = np.linspace(-TWD / 2 + .0005, TWD / 2 - .0005, ny)
    top = [(x, y, .1) for x in xs_ for y in ys_]; bot = [(x, y, 0) for x in xs_ for y in (ys_[0], ys_[-1])] ; F_ = [(i * ny + j, (i + 1) * ny + j, (i + 1) * ny + j + 1, i * ny + j + 1) for i in range(nx - 1) for j in range(ny - 1)]; o0 = nx * ny; V_ = list(top)
    fr_ = len(V_); DL = (0, .008, .02, .07, 1); V_ += [(x, ys_[0], .1 - .02 * q) for q in range(5) for x in xs_]; F_ += [(fr_ + (q + 1) * nx + i, fr_ + (q + 1) * nx + i + 1, fr_ + q * nx + i + 1, fr_ + q * nx + i) for q in range(4) for i in range(nx - 1)]
    bk = len(V_); V_ += [(x, ys_[-1], .1) for x in xs_] + [(x, ys_[-1], 0) for x in xs_]; F_ += [(bk + i, bk + i + 1, bk + nx + i + 1, bk + nx + i) for i in range(nx - 1)]
    lf = len(V_); V_ += [(xs_[0], y, .1) for y in ys_] + [(xs_[0], y, 0) for y in ys_]; F_ += [(lf + i, lf + i + 1, lf + ny + i + 1, lf + ny + i) for i in range(ny - 1)]
    rt = len(V_); V_ += [(xs_[-1], y, .1) for y in ys_] + [(xs_[-1], y, 0) for y in ys_]; F_ += [(rt + ny + i, rt + ny + i + 1, rt + i + 1, rt + i) for i in range(ny - 1)]
    me.from_pydata(V_, [], F_); me.attributes.new("dep", "FLOAT", "POINT"); me.materials.append(JM); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); jo = bpy.data.objects.new(f"juice{k + 1}", me); C_W.objects.link(jo); jo.parent = d; jo.location = (0, 0, z0 + .010); jv = np.array(V_, float); jt = jv[:, 2] > .05; jd = np.where(jt, 0., 1.); jd[fr_:fr_ + 5 * nx] = np.repeat(DL, nx); jd[:o0] = .055
    bm = bmesh.new(); ball(bm, (0, 0, .012), .046, 0, (1.18, .92, .72), 28); ball(bm, (.030, 0, .066), .030, 0, (1, .95, 1), 24); ball(bm, (.062, 0, .060), .012, 1, (1.2, 1.1, .5), 14); ball(bm, (-.052, 0, .030), .016, 0, (1.3, 1, .8), 14)
    for sy in (-1, 1): ball(bm, (.050, sy * .015, .074), .0048, 2, seg=10); ball(bm, (-.006, sy * .036, .020), .024, 0, (1.25, .45, .75), 16)
    dk = ob_from(f"duck{k + 1}", bm, [duckm, beak, blk], True, parent=d); CARTS.append(dict(e=e, d=d, wh=WH, sp=SPG, jo=jo, jv=jv, jt=jt, jd=jd, fr=(fr_, fr_ + 5 * nx), dk=dk, jz=z0 + .010))
# ============================================================ 軸跡、接觸點
TR = []; TRO = []; TRM = [mat(f"tr{k}", hexc(("#ff6a5a", "#ffd34a", "#6dff8e")[k]), .5, emit=1.5) for k in range(3)]
sg = np.linspace(-9, 24, 33 * 60 + 1)
for k in range(3):
    x, z, _ = axle(k, sg); cu = bpy.data.curves.new(f"trace{k + 1}", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = .0085; cu.bevel_resolution = 2; sp_ = cu.splines.new("POLY"); sp_.points.add(len(sg) - 1); sp_.points.foreach_set("co", np.column_stack([x, np.full(len(sg), LY[k] - YW - WW / 2 - .034), z + LZ[k], np.ones(len(sg))]).astype(np.float32).ravel()); cu.materials.append(TRM[k]); cu.bevel_factor_mapping_end = "SPLINE"; o = bpy.data.objects.new(f"trace{k + 1}", cu); C_W.objects.link(o); o.visible_shadow = False; TR.append(o); c2 = cu.copy(); c2.materials.clear(); c2.materials.append(mat("trd", (.012, .012, .015), .6)); o2 = bpy.data.objects.new(f"traceo{k + 1}", c2); C_W.objects.link(o2); o2.visible_shadow = False; o2.location.y = .014; TRO.append(o2)
    ln = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(z)))]; TR[-1]["len"] = float(ln[-1])
bm = bmesh.new(); ball(bm, (0, 0, 0), .019, seg=20); DOT = ob_from("dot", bm, mat("dot", (.95, .98, 1), .5, emit=1.6), True); DOT.visible_shadow = False
bm = bmesh.new(); box(bm, (-.0045, -.002, 0), (.0045, .002, 1)); SPK = ob_from("spk", bm, M["dot"]); SPK.visible_shadow = False
# 顏色對應：長弧＝踏面（橘）、短弧＝豎面（白）；只在螺線輪近景淡入
PAIR = []
for nm_, h_ in (("pa", "#ff7a1a"), ("pb", "#f4f7ff")):
    m = mat(nm_, hexc(h_), .5, emit=1.25); b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (0, 0, 0, 1); m.surface_render_method = "BLENDED"; PAIR.append((m, b))
pts_ = [(r_ * math.cos(a), r_ * math.sin(a)) for a, r_ in SPR]; in_ = [tuple(q) for q in inset(pts_, .0165)]; n = len(pts_); bm = bmesh.new(); yr = -WW / 2 - .0012; kk = n // (2 * NP)
for j in range(n):
    f = bm.faces.new([bm.verts.new((x, yr, z)) for x, z in (pts_[j], pts_[(j + 1) % n], in_[(j + 1) % n], in_[j])]); f.material_index = (j // kk) % 2
RIB = ob_from("ribbon", bm, [PAIR[0][0], PAIR[1][0]], parent=CARTS[2]["wh"][2][0]); RIB.visible_shadow = False
bm = bmesh.new(); yf = LY[2] - HWY - .0045
for i in range(S0, S1):
    z = LZ[2] + i * R
    for (x0_, z0_, x1_, z1_), mi in (((i * T + .016, z - .017, (i + 1) * T, z - .0005), 0), ((i * T + .001, z - R, i * T + .015, z - .0005), 1)):
        f = bm.faces.new([bm.verts.new(q) for q in ((x0_, yf, z0_), (x1_, yf, z0_), (x1_, yf, z1_), (x0_, yf, z1_))]); f.material_index = mi
EDG = ob_from("edges", bm, [PAIR[0][0], PAIR[1][0]]); EDG.visible_shadow = False
# ============================================================ 灑出去的水珠和水漬
rng = np.random.default_rng(5); DR = []; TP_ = P.get("drops", 5200)
for k in range(2):
    S = SIM[k]; Q = S["Q"]; tot = Q.sum(); cum = np.cumsum(Q.sum(1)); n = int(TP_ * (1 if k else .62)); pick = np.searchsorted(cum, (np.arange(n) + rng.random(n)) / n * tot); pick = np.minimum(pick, len(S["t"]) - 1)
    for j in pick:
        t0 = S["t"][j] + rng.uniform(-.01, .05); left = rng.random() < Q[j, 0] / max(1e-12, Q[j].sum()); sx = -1 if left else 1; et = float(np.abs(S["A"][j][0])); r_ = (tot / n * 1e-3 * .75 / math.pi) ** (1 / 3) * rng.lognormal(-.35, .55); fr = rng.random() < .30; x0 = S["x"][j] - WBX / 2
        if fr: px = sx * rng.uniform(.06, .17); py = -TWD / 2 - .01; vx, vy = rng.normal(0, .2) + sx * .2, -rng.uniform(.15, .55)
        else: px = sx * (TL / 2 + rng.uniform(-.05, .014)); py = rng.uniform(-.115, .115); vx, vy = sx * rng.uniform(.15, .95), rng.normal(0, .14)
        DR.append((k, t0, x0 + px, LY[k] + py, 0, vx + S["vx"][j] * .9, vy, rng.uniform(.25, 1.25) + S["vz"][j] * .8, r_, rng.uniform(0, 6.28)))
DR = np.array(DR); DR[:, 8] = np.minimum(DR[:, 8], 1.9 * np.median(DR[:, 8]))
def deck_xz(k, t): return at(k, "x", t) + WBX / 2 * 0, at(k, "z", t)
for q in range(len(DR)): DR[q, 4] = LZ[int(DR[q, 0])] + at(int(DR[q, 0]), "z", DR[q, 1]) - WBZ / 2 + DECK + .032 + TH + .012
LAND = np.zeros((len(DR), 5))          # 落地時間、位置、種類（0 踏面 1 豎面 2 掉到旁邊）
for q, (k, t0, x, y, z, vx, vy, vz, r_, _) in enumerate(DR):
    k = int(k); px, pz = x, z
    for j in range(1, 500):
        tt = j * .004; nx_, ny_, nz_ = x + vx * tt, y + vy * tt, z + vz * tt - G / 2 * tt * tt; zt = LZ[k] + math.floor(nx_ / T) * R
        if abs(ny_ - LY[k]) > HWY + .004:
            if nz_ < zt - 1.6 or nz_ < ZG: LAND[q] = (tt, nx_, ny_, nz_, 2); break
        elif nz_ < zt + .002:
            LAND[q] = (tt, nx_, ny_, zt, 0) if pz >= zt - .012 else (tt, math.floor(nx_ / T) * T, ny_, nz_, 1); break
        px, pz = nx_, nz_
ICO = bmesh.new(); bmesh.ops.create_icosphere(ICO, subdivisions=2, radius=1); ICO.verts.ensure_lookup_table(); IV = np.array([v.co[:] for v in ICO.verts]); IF = np.array([[v.index for v in f.verts] for f in ICO.faces]); ICO.free(); ND = len(DR); NV = len(IV)
def many(nm, V, F, m):
    me = bpy.data.meshes.new(nm); me.from_pydata(V.tolist(), [], F.tolist()); me.materials.append(m); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); o = bpy.data.objects.new(nm, me); C_W.objects.link(o); return o
DROPS = many("drops", np.tile([[0., 0, -9]], (ND * NV, 1)), (IF[None] + (np.arange(ND) * NV)[:, None, None]).reshape(-1, 3), DM); DROPS.visible_shadow = False
SK = 20; ang = np.linspace(0, 2 * math.pi, SK, endpoint=False); WETM = mat("wet", hexc("#1f3f50"), .04, coat=.6); WB = next(n for n in WETM.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); WETM.surface_render_method = "BLENDED"; w1_ = WETM.node_tree.nodes.new("ShaderNodeAttribute"); w1_.attribute_name = "ed"; w2_ = WETM.node_tree.nodes.new("ShaderNodeMapRange"); w2_.interpolation_type = "SMOOTHSTEP"; w2_.inputs["From Max"].default_value = .45; w2_.inputs["To Max"].default_value = .40; WETM.node_tree.links.new(w1_.outputs["Fac"], w2_.inputs["Value"]); WETM.node_tree.links.new(w2_.outputs["Result"], WB.inputs["Alpha"]); SPV = np.zeros((ND, SK + 1, 3)); 
for q in range(ND):
    r_ = DR[q, 8] * rng.uniform(3.2, 5.6); ph = rng.uniform(0, 6.28, 3); rr = r_ * (1 + .16 * np.sin(2 * ang + ph[0]) + .12 * np.sin(3 * ang + ph[1]) + .09 * np.sin(5 * ang + ph[2])); st = rng.uniform(.85, 1.35); SPV[q, 1:, 0] = rr * np.cos(ang) * st; SPV[q, 1:, 1] = rr * np.sin(ang)
SF = np.array([[0, 1 + j, 1 + (j + 1) % SK] for j in range(SK)]); SPLAT = many("splats", np.tile([[0., 0, -9]], (ND * (SK + 1), 1)), (SF[None] + (np.arange(ND) * (SK + 1))[:, None, None]).reshape(-1, 3), WETM); SPLAT.visible_shadow = False; SPLAT.data.attributes.new("ed", "FLOAT", "POINT").data.foreach_set("value", np.tile(np.r_[1., np.zeros(SK)], ND).astype(np.float32))
def water(t):
    dt = t - DR[:, 1]; fly = (dt > 0) & (dt < LAND[:, 0]); c = DR[:, 2:5] + DR[:, 5:8] * dt[:, None]; c[:, 2] -= G / 2 * dt * dt; v = DR[:, 5:8].copy(); v[:, 2] -= G * dt; sp_ = np.linalg.norm(v, axis=1); d = v / np.maximum(1e-6, sp_)[:, None]; st = 1 + np.minimum(1.3, sp_ * .17)
    r_ = DR[:, 8] * np.clip(dt / .05, 0, 1); al = (IV[None] * d[:, None]).sum(2); V = IV[None] * (r_ / np.sqrt(st))[:, None, None] + d[:, None] * (al * (r_ * (st - 1 / np.sqrt(st)))[:, None])[..., None] + c[:, None]; V[~fly] = (0, 0, -9); DROPS.data.vertices.foreach_set("co", V.astype(np.float32).ravel()); DROPS.data.update()
    a = dt - LAND[:, 0]; g = np.where(a > 0, 1 - np.exp(-np.maximum(a, 0) / .06), 0) * (LAND[:, 4] < 2); W = SPV * g[:, None, None]; off = .0010 + (np.arange(ND) % 60) * .00005; W2 = np.zeros_like(W); f = LAND[:, 4] == 0; W2[f] = W[f]; W2[f, :, 2] = off[f, None]; w_ = LAND[:, 4] == 1; W2[w_, :, 1] = W[w_, :, 1]; W2[w_, :, 2] = W[w_, :, 0]; W2[w_, :, 0] = -off[w_, None] * 1.0; W2 += LAND[:, None, 1:4]
    # 水漬不能伸出踏面邊
    k = DR[:, 0].astype(int); i = np.floor(LAND[:, 1] / T + 1e-6); lo, hi = i * T + .003, (i + 1) * T - .001; W2[f, :, 0] = np.clip(W2[f, :, 0], lo[f, None], hi[f, None]); y0 = np.array(LY)[k]; W2[..., 1] = np.clip(W2[..., 1], (y0 - HWY + .004)[:, None], (y0 + HWY - .004)[:, None]); zt = np.array(LZ)[k] + i * R; W2[w_, :, 2] = np.clip(W2[w_, :, 2], (zt - R + .002)[w_, None], (zt - .005)[w_, None]); W2[g <= 0] = (0, 0, -9)
    SPLAT.data.vertices.foreach_set("co", W2.astype(np.float32).ravel()); SPLAT.data.update()
# ============================================================ 每一格
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 9000
xl = bpy.data.lights.new("xfill", "AREA"); xl.size = 1.4; xl.color = (1, .93, .84); XF = bpy.data.objects.new("xfill", xl); sc.collection.objects.link(XF); xl.use_shadow = False
# 鏡位都相對「等速往上走的中心點」C(t)：(U, 相機 xyz, 看向 xyz, 焦距)。L1/L2/L3＝三台車的中心
L1, L2, L3 = [np.array((0, LY[k], LZ[k])) for k in range(3)]
def K(U, p, g, lens, o=(0, 0, 0)): return (U, tuple(np.array(p, float) + o) + tuple(np.array(g, float) + o) + (lens,))
WIDE = ((1.55, -6.6, 2.9), (.08, .7, 1.86), 51)
CK = [K(0, *WIDE), K(2.2, (1.25, -6.5, 2.75), (.08, .7, 1.84), 51),
      K(3.0, (.85, -2.45, .86), (.16, 0, .26), 42, L1), K(5.1, (.55, -2.40, .78), (.16, 0, .26), 42, L1),
      K(5.9, (.80, -2.45, .92), (.14, 0, .36), 43, L2), K(7.9, (.50, -2.40, .84), (.14, 0, .36), 43, L2),
      K(8.7, (.80, -2.75, .95), (.16, 0, .34), 42, L3), K(10.0, (.62, -2.55, .72), (.24, 0, .32), 45, L3),
      K(10.8, (.52, -2.45, .60), (.25, 0, .30), 48, L3), K(12.4, (.40, -2.40, .54), (.25, 0, .30), 48, L3),
      K(13.2, (-.10, -6.7, 2.45), (-.12, .7, 1.80), 49), K(14.3, (.10, -6.6, 2.45), (-.08, .7, 1.80), 49),
      K(14.85, (.22, -1.95, .92), (.03, 0, .40), 48, L1), K(15.5, (.20, -1.93, .90), (.03, 0, .40), 48, L1),
      K(15.85, (.20, -1.93, .90), (.03, 0, .40), 48, L2), K(16.45, (.18, -1.91, .88), (.03, 0, .40), 48, L2),
      K(16.8, (.18, -1.91, .88), (.03, 0, .40), 48, L3), K(17.45, (.20, -1.95, .90), (.03, 0, .40), 48, L3), K(18.7, *WIDE), K(UEND, *WIDE)]
def pose(U): U = min(U, UEND); return pchip([a for a, _ in CK], [b for _, b in CK], U)
LAST = [None] * 3
def goto(fr):
    U = (fr - 1) / FPS; t = tp_of(U); s = t / TSTEP; C = Vector((s * T + X0, 0, s * R + Z0)); v = pose(U); p, g, lens = Vector(v[:3]) + C, Vector(v[3:6]) + C, float(v[6])
    n = Vector((mnoise.noise((U * .9, 0, 3)), mnoise.noise((U * .9, 5, 3)), mnoise.noise((U * .9, 9, 3)))) * .010 * (g - p).length / 3 * math.sin(math.pi * U / UEND) ** .5 if 0 < U < UEND else Vector((0, 0, 0))
    cam.location = p; cam.rotation_euler = (g + n - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; cam.data.clip_start = .06; near = max(pulse(U, 2.3, 12.4, .7), pulse(U, 14.4, 17.5, .6))
    cam.data.dof.use_dof = True; cam.data.dof.focus_distance = max(.3, (g - p).length - .2); cam.data.dof.aperture_fstop = lerp(P.get("f_wide", 11.), P.get("f_near", 3.2), near)
    xl.energy = P.get("xfill", 26) * near + .001; XF.location = p + Vector((-.5, .1, .7)); XF.rotation_euler = (g - XF.location).to_track_quat("-Z", "Y").to_euler()
    for k in range(3):
        q = CARTS[k]; x, z, th = [float(a) for a in axle(k, s)]; base = Vector((x + WBX / 2 - WBX, LY[k], z + LZ[k] + WBZ / 2 - WBZ)); q["e"].location = base
        bx, bz = float(at(k, "x", t)), float(at(k, "z", t)); dk = Vector((bx - WBX / 2, LY[k], bz + LZ[k] - WBZ / 2 + DECK)); q["d"].location = dk; rel = dk - base; h = rel.z - (DECK - .060)
        for o in q["sp"]: o.matrix_basis = Matrix(((1, 0, rel.x, o.location.x), (0, 1, 0, o.location.y), (0, 0, h, DECK - .060), (0, 0, 0, 1)))
        for w_, sm in q["wh"]:
            # 螺線輪：θ=0 的凹點要指向樓梯法線（斜面座標正下）；三連輪：起點時一臂朝牆角
            a = {0: th, 1: th + PH1, 2: th - (-math.pi / 2 + AL)}[k]; w_.rotation_euler = (0, a, 0)
            for o in sm: o.rotation_euler = (0, -a, 0)
        A, lev = at(k, "A", t), float(at(k, "L", t)); V = q["jv"]; xx = V[:, 0] / TL + .5; et = np.cos(np.outer(xx, MOD) * math.pi) @ A; yy = V[:, 1] / TWD; amp = min(1, abs(A[0]) / .06); et = et + .0035 * amp * np.sin(xx * 17 + t * 21) * np.cos(yy * 6 + t * 9) ; top = np.clip(lev + et, .012, TH + .022 + 0 * et); W = V.copy(); W[:, 2] = np.where(q["jt"], top, .0015); a_, b_ = q["fr"]; W[a_:b_, 2] = top[a_:b_] * (1 - q["jd"][a_:b_]) + .0015 * q["jd"][a_:b_]
        q["jo"].data.vertices.foreach_set("co", W.astype(np.float32).ravel()); (q["jo"].data.attributes["dep"].data.foreach_set("value", q["jd"].astype(np.float32)) if LAST[k] is None else None); q["jo"].data.update()
        dxn = .5 + .06 * math.sin(t * .9 + k); f = lambda c: lev + float(np.cos(MOD * math.pi * c) @ A); sl = (f(dxn + .1) - f(dxn - .1)) / (.2 * TL); q["dk"].location = ((dxn - .5) * TL, .02, q["jz"] + min(f(dxn), TH + .02) - .006); q["dk"].rotation_euler = (0, -math.atan(sl) * .9, .35 * math.sin(t * .7 + k * 2) - .25)
        pc = f"{round(lev / LEV0 * 100)}%"
        if pc != LAST[k]: PCT[k].data.body = pc; LAST[k] = pc
        # 軸跡畫到前軸（前軸＝後軸早 3 階，所以同一條線穿過兩個軸）
        sf = min(max((s + 9) / 33, 0), 1); LX = TRL[k]; TR[k].data.bevel_factor_end = float(np.interp(s, sg, LX))
    tr = pulse(U, 2.5, 14.4, .5)
    for k in range(3):
        TR[k].data.bevel_depth = .0105 * tr; TR[k].hide_render = TRO[k].hide_render = tr < .02; TRO[k].data.bevel_depth = .0165 * tr; TRO[k].data.bevel_factor_end = TR[k].data.bevel_factor_end
    # 螺線輪接觸點：輪軸往樓梯法線方向
    c_ = pulse(U, 9.6, 12.7, .4); x, z, _ = [float(a) for a in axle(2, s)]; f_ = (s - math.floor(s)) * HY; u1 = (DMAX - DMIN) / M1; d_ = DMIN + M1 * f_ if f_ < u1 else DMAX - M2 * (f_ - u1); yy = LY[2] - YW - WW / 2 - .030; e_ = Vector((x, yy, z + LZ[2]))
    pr_ = pulse(U, 9.9, 12.6, .5)
    for o in (RIB, EDG): o.hide_render = pr_ < .02
    for m_, b_ in PAIR: b_.inputs["Alpha"].default_value = pr_
    for o in (DOT, SPK): o.hide_render = c_ < .02
    DOT.location = e_ + Vector((SAL, 0, -CA)) * d_; DOT.scale = [max(.01, c_)] * 3; SPK.location = e_; SPK.rotation_euler = (0, math.pi - AL, 0); SPK.scale = (1, 1, d_ * max(.01, c_)); water(t); return round(t, 3), round(s, 2), [c for c in LAST]
X0 = -.46; Z0 = -.09
PH1 = -AL
TRL = []
for k in range(3): x, z, _ = axle(k, sg); ln = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(z)))]; TRL.append(ln / ln[-1])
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

