"""一粒米一直加倍，第幾次會埋掉一棟兩層樓的房子（Wrecktonic，2026-12-26）。
- **數量照算**：第 n 次加倍 = 2^n 粒；體積 = 粒數 × 20 mg ÷ 800 kg/m³；米堆是圓錐，安息角 30° → 高度、半徑直接算出來，畫面比例是真的。
- **被埋掉的時刻**：每個東西的最高點都比米堆表面低才算（need_n()），瓢蟲不算（它會走開）。
- **開頭 512 粒**：Blender 剛體真的一粒一粒掉（放大 100 倍算，存暫存檔）；之後表面一層米用面積座標往外流（a = u²，密度不變），像真的崩落。
- 鏡頭在對數座標裡一路拉遠 500 倍；下方計數板是另一個場景疊上去的，不吃景深。
- 468 格（24 格時間軸）：A 米淹到房子（接結尾）｜剪接｜B 一粒米 → C 一路拉遠 → D 第 39 次整棟不見 → E 倒帶回 A 的第 1 格。
用法：Blender -b --factory-startup -noaudio -P world_phys_rice_doubling.py -- params.json outdir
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
def s01(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, t): return a + (b - a) * t
def pchip1(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs); d = np.diff(ys) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0: w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h[i] * m[i + 1]

# ============================================================ 米的數學
G_MASS, BULK, REPOSE = 20e-6, 800.0, math.radians(30)      # 一粒 20 mg、堆積密度 800 kg/m³、安息角 30°（出處見 shorts-pilot scenes.yaml）
VG = G_MASS / BULK; TAN = math.tan(REPOSE)
GL, GW = .0070, .0020                                       # 米粒長、寬 m
def height(n): return (3 * VG * 2 ** n * TAN ** 2 / math.pi) ** (1 / 3)
def need_n(pts):                                            # 最高點全部低於米堆表面要加倍幾次
    h = max(z + TAN * math.hypot(x, y) for x, y, z in pts); return math.log2(math.pi * h ** 3 / (3 * TAN ** 2 * VG))
# 房子、車、信箱、地精、球、碗的位置
HX0, HX1, HY0, HY1, WALL, RIDGE = 3.7, 10.9, 0.2, 8.2, 5.35, 7.75
VAN = (-3.45, -1.1); MAIL = (1.95, -1.75); GNOME = (-.60, -.34); BALL = (.30, -.13); BALL2 = (.53, -.225); BOWL = (-.125, -.066)
CHIM = (HX0 + 1.9, 5.6, 8.25)
CUTA = 45                                                   # 第 1 個剪接點
N_KEYS = [(CUTA, 0), (57, 0), (96, 6), (128, 12.4), (160, 18.2), (192, 22.8), (222, 26.4), (252, 30.4), (284, 34.0), (314, 36.4), (342, 38), (351, 38.02), (365, 38.42), (386, 39), (414, 39), (OUT_END + 1, 35.6)]
def n_raw(f):
    if f < CUTA: return lerp(35.6, 36.7, (f - 1) / (CUTA - 1))
    return float(pchip1(*zip(*N_KEYS), f))
def n_of(f):                                                # 一次一次加倍：每一步先快後停
    x = n_raw(f)
    if f >= 342 or f < CUTA or x < 1e-6: return x
    k = math.floor(x + 1e-9); u = x - k; return k + lerp(u, s01(u / .8), .75)
STATS.update(grain_mg=G_MASS * 1e6, bulk=BULK, repose_deg=30,
             bury={k: round(need_n(v), 2) for k, v in dict(
                 bowl=[(BOWL[0] - .06, BOWL[1], .062)], ball=[(BALL2[0], BALL2[1], .22), (BALL2[0] + .09, BALL2[1], .18)], gnome=[(GNOME[0] - .20, GNOME[1] - .11, .45)],
                 mailbox=[(MAIL[0], MAIL[1] - .25, 1.30)], van=[(VAN[0] - .95, VAN[1] - 1.6, 1.85), (VAN[0] - .95, VAN[1] + 1.9, 1.85)],
                 house=[((HX0 + HX1) / 2, HY1 + .3, RIDGE), (HX0, HY1, WALL), (HX1 + .4, HY1, WALL), (CHIM[0], CHIM[1] + .3, CHIM[2])]).items()},
             at_38=dict(h=round(height(38), 1)), at_39=dict(grains=2 ** 39, tonnes=round(2 ** 39 * G_MASS / 1000), h_m=round(height(39), 1), wide_m=round(2 * height(39) / TAN, 1), m3=round(2 ** 39 * VG)))
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("sim_only"): print("DONE"); sys.exit(0)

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
# ============================================================ 共用：屬性遮罩材質（頂點存有號距離，邊緣平滑）、旋轉體
def sdf_mat(name, layers, base, rough=.35, coat=.3, metal=0.0, bump=0.0):
    """layers=[(屬性名, 顏色, 粗糙度, 邊寬)]：屬性 < 0 的地方蓋上那層。"""
    m = mat(name, base, rough, metal, coat=coat); nt = m.node_tree; N_, L = nt.nodes, nt.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED")
    rgb = N_.new("ShaderNodeRGB"); rgb.outputs[0].default_value = (*base, 1); col = rgb.outputs[0]; val = N_.new("ShaderNodeValue"); val.outputs[0].default_value = rough; ro = val.outputs[0]
    tc = N_.new("ShaderNodeTexCoord"); nz = N_.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 7; nz.inputs["Detail"].default_value = 8; L.new(tc.outputs["Object"], nz.inputs["Vector"])
    for nm, c, rr, e in layers:
        at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = nm; mr = N_.new("ShaderNodeMapRange"); L.new(at_.outputs["Fac"], mr.inputs["Value"])
        for k_, v_ in (("From Min", -e), ("From Max", e), ("To Min", 1), ("To Max", 0)): mr.inputs[k_].default_value = v_
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; L.new(mr.outputs["Result"], x.inputs["Factor"]); S = [s for s in x.inputs if s.type == "RGBA"]; L.new(col, S[0]); S[1].default_value = (*c, 1); col = next(s for s in x.outputs if s.type == "RGBA")
        y = N_.new("ShaderNodeMix"); y.data_type = "FLOAT"; L.new(mr.outputs["Result"], y.inputs[0]); S = [s for s in y.inputs if s.type == "VALUE" and s.name in "AB"]; L.new(ro, S[0]); S[1].default_value = rr; ro = next(s for s in y.outputs if s.type == "VALUE")
    mr = N_.new("ShaderNodeMapRange"); L.new(nz.outputs["Fac"], mr.inputs["Value"])
    for k_, v_ in (("From Min", .3), ("From Max", .75), ("To Min", 1.06), ("To Max", .84)): mr.inputs[k_].default_value = v_
    x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs["Factor"].default_value = 1; S = [s for s in x.inputs if s.type == "RGBA"]; L.new(col, S[0]); L.new(mr.outputs["Result"], S[1])
    L.new(next(s for s in x.outputs if s.type == "RGBA"), b.inputs["Base Color"]); L.new(ro, b.inputs["Roughness"]); return m
def np_mesh(name, V, F, m, attrs=None, parent=None, smooth=True):
    me = bpy.data.meshes.new(name); me.from_pydata(np.asarray(V, float).tolist(), [], [tuple(int(i) for i in f) for f in F])
    for k_, v_ in (attrs or {}).items(): me.attributes.new(k_, "FLOAT", "POINT").data.foreach_set("value", np.asarray(v_, np.float32))
    me.materials.append(m)
    if smooth: me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = bpy.data.objects.new(name, me); C_W.objects.link(o)
    if parent: o.parent = parent
    return o
def lathe(name, prof, m, seg=64, attr=None, loc=(0, 0, 0), parent=None):
    V, F, A = [], [], []
    for i, (r_, z_) in enumerate(prof):
        for j in range(seg):
            a = 2 * math.pi * j / seg; V.append((r_ * math.cos(a), r_ * math.sin(a), z_)); A.append(attr(i, a, r_, z_) if attr else 0)
            if i: q = (i - 1) * seg; F.append((q + j, q + (j + 1) % seg, i * seg + (j + 1) % seg, i * seg + j))
    o = np_mesh(name, V, F, m, {"s1": A} if attr else None, parent); o.location = loc; return o
def rrect(x, y, x0, x1, y0, y1, r_):                         # 圓角矩形的有號距離
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; qx = np.abs(x - cx) - (x1 - x0) / 2 + r_; qy = np.abs(y - cy) - (y1 - y0) / 2 + r_
    return np.minimum(np.maximum(qx, qy), 0) + np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) - r_

white = mat("white", hexc("#f1ede2"), .42); glassm = mat("glass", hexc("#24343f"), .05, coat=1.0); chrome = mat("chrome", (.75, .76, .78), .16, 1.0); black = mat("black", (.018, .019, .021), .55)

# ============================================================ 房子：兩層樓、山牆朝鏡頭
def house():
    xm = (HX0 + HX1) / 2; hw = (HX1 - HX0) / 2; rise = RIDGE - WALL; BASE = .36
    sid = mat("siding", hexc("#4f7f95"), .55, kind="paint2"); brick = mat("brick", hexc("#9a4a35"), .85, kind="paint")
    # 雨淋板：每排一條斜板，往下外凸
    V, F = [], []
    def quad(a, b_, c_, d_): i = len(V); V.extend((a, b_, c_, d_)); F.append((i, i + 1, i + 2, i + 3))
    dz = .165; z_ = BASE
    while z_ < RIDGE - .12:
        z1 = min(z_ + dz, RIDGE - .02); o0, o1 = .034, .004
        k0 = min(1, max(0, (RIDGE - z_) / rise)); k1 = min(1, max(0, (RIDGE - z1) / rise)); a0, a1 = hw * k0, hw * k1
        for y, s in ((HY0, -1), (HY1, 1)):
            p = [(xm - a0, y + s * o0, z_), (xm + a0, y + s * o0, z_), (xm + a1, y + s * o1, z1), (xm - a1, y + s * o1, z1)]; quad(*(p if s < 0 else p[::-1]))
            quad(*((xm - a0, y, z_), (xm + a0, y, z_), (xm + a0, y + s * o0, z_), (xm - a0, y + s * o0, z_)))
        if z1 <= WALL + .02:
            for x, s in ((HX0, -1), (HX1, 1)):
                p = [(x + s * o0, HY0, z_), (x + s * o0, HY1, z_), (x + s * o1, HY1, z1), (x + s * o1, HY0, z1)]; quad(*(p if s > 0 else p[::-1])); quad((x, HY0, z_), (x, HY1, z_), (x + s * o0, HY1, z_), (x + s * o0, HY0, z_))
        z_ += dz
    np_mesh("h_siding", V, F, sid, smooth=False)
    bm = bmesh.new(); box(bm, (HX0 - .03, HY0 - .03, -.05), (HX1 + .03, HY1 + .03, BASE), .01); ob_from("h_base", bm, brick)
    bm = bmesh.new()                                          # 白色收邊：牆角、簷口、腰線
    for x in (HX0, HX1):
        for y in (HY0, HY1): sx, sy = (-1 if x == HX0 else 1), (-1 if y == HY0 else 1); box(bm, (min(x - sx * .13, x + sx * .055), min(y - sy * .13, y + sy * .055), BASE), (max(x - sx * .13, x + sx * .055), max(y - sy * .13, y + sy * .055), WALL), .006, 1)
    box(bm, (HX0 - .05, HY0 - .06, 2.86), (HX1 + .05, HY0 + .02, 3.04), .006, 1); box(bm, (HX0 - .06, HY0, 2.86), (HX0 + .02, HY1, 3.04), .006, 1)
    win = []
    def window(face, c, z0, w_, h_):                          # face: 'F' 正面（x=c）、'L' 左側（y=c）
        def B(u0, u1, v0, v1, d0, d1, b_=bm, bev=.005):
            if face == "F": box(b_, (c + u0, HY0 - d1, z0 + v0), (c + u1, HY0 - d0, z0 + v1), bev, 1)
            elif face == "L": box(b_, (HX0 - d1, c + u0, z0 + v0), (HX0 - d0, c + u1, z0 + v1), bev, 1)
            else: box(b_, (HX1 + d0, c + u0, z0 + v0), (HX1 + d1, c + u1, z0 + v1), bev, 1)
        a = w_ / 2
        B(-a - .10, -a, -.02, h_ + .02, 0, .085); B(a, a + .10, -.02, h_ + .02, 0, .085); B(-a - .14, a + .14, h_, h_ + .13, 0, .11); B(-a - .15, a + .15, -.09, 0, 0, .15)
        B(-a, a, h_ / 2 - .025, h_ / 2 + .025, .03, .07); B(-.016, .016, 0, h_, .03, .062)
        for s in (0, 1): B(-a, a, s * (h_ - .045), s * (h_ - .045) + .045, .03, .066); B(-a if s == 0 else a - .045, -a + .045 if s == 0 else a, 0, h_, .03, .066)
        win.append((face, c, z0, w_, h_)); return B
    gl = bmesh.new(); sh = bmesh.new(); cu = bmesh.new()
    spots = [("F", xm - 2.15, 3.5, .95, 1.35), ("F", xm, 3.5, .95, 1.35), ("F", xm + 2.15, 3.5, .95, 1.35), ("F", xm + 1.75, 1.0, 1.7, 1.45), ("F", xm, 5.75, .7, .85)] + [("L", y, 3.5, .95, 1.35) for y in (1.5, 4.0, 6.6)] + [("L", y, 1.0, .95, 1.5) for y in (1.6, 4.4, 6.8)] + [("R", y, 3.5, .95, 1.35) for y in (1.5, 4.2, 6.9)] + [("R", y, 1.0, .95, 1.5) for y in (1.5, 4.2, 6.9)]
    for s in spots:
        B = window(*s); a = s[3] / 2; h_ = s[4]; B(-a, a, 0, h_, .036, .044, gl, 0); B(-a, -a + s[3] * .24, .03, h_ - .03, .0445, .0455, cu, 0); B(a - s[3] * .24, a, .03, h_ - .03, .0445, .0455, cu, 0)
        if s[3] == .95:
            for q in (-1, 1):
                u0 = q * (a + .13) + (0 if q > 0 else -.34); B(u0, u0 + .34, 0, h_, 0, .055, sh, .004)
                for i in range(int(h_ / .09)): B(u0 + .04, u0 + .30, .05 + i * .09, .05 + i * .09 + .055, .055, .072, sh, 0)
    ob_from("h_glass", gl, glassm); ob_from("h_shutter", sh, mat("shutter", hexc("#1f3440"), .5)); ob_from("h_curtain", cu, mat("curtain", hexc("#8fa0a3"), .25, coat=.8))
    for s in (-1, 1):                                          # 山牆斜邊板、簷溝
        L_ = math.hypot(hw + .42, rise * (hw + .42) / hw); m_ = Matrix.Translation((xm, 0, RIDGE + .02)) @ Matrix.Rotation(s * math.atan2(rise, hw), 4, "Y")
        for y in (HY0 - .42, HY1 + .36): box(bm, (min(0, s * L_), y, -.20), (max(0, s * L_), y + .06, .03), .005, 1, m=m_)
        ex = xm + s * (hw + .42); ez = RIDGE - rise * (hw + .42) / hw; cyl(bm, (ex, HY0 - .40, ez - .02), (ex, HY1 + .40, ez - .02), .07, seg=12)
        cyl(bm, (xm + s * (hw + .07), HY0 - .10, .1), (xm + s * (hw + .07), HY0 - .10, ez - .1), .04, seg=10)
    # 門廊
    px0, px1, py = xm - 3.1, xm - .15, HY0 - 1.55
    for x in (px0 + .12, px1 - .12): box(bm, (x - .09, py + .06, .36), (x + .09, py + .24, 2.55), .012); box(bm, (x - .13, py + .02, .36), (x + .13, py + .28, .55), .01); box(bm, (x - .13, py + .02, 2.42), (x + .13, py + .28, 2.55), .01)
    box(bm, (px0 - .05, py, 2.55), (px1 + .05, HY0, 2.74), .01)
    for q in range(12):
        x = px0 + .2 + q * .098
        if x < px0 + 1.0: box(bm, (x, py + .12, .46), (x + .035, py + .155, 1.18), 0)
    box(bm, (px0 + .1, py + .09, 1.18), (px0 + 1.05, py + .18, 1.25), .008); box(bm, (px0 + .1, py + .1, .42), (px0 + 1.05, py + .17, .48), 0)
    dx = xm - 1.35; box(bm, (dx - .62, HY0 - .09, .36), (dx - .50, HY0, 2.48), .006); box(bm, (dx + .50, HY0 - .09, .36), (dx + .62, HY0, 2.48), .006); box(bm, (dx - .66, HY0 - .11, 2.44), (dx + .66, HY0, 2.58), .006)
    ob_from("h_trim", bm, white)
    bm = bmesh.new()
    for q in range(12): y = py + q * .13; box(bm, (px0, y, .28), (px1, y + .12, .36), .004, 1)
    for q in range(2): box(bm, (px0 + 1.15, py - .28 * (q + 1), .0), (px1 - .05, py - .28 * q, .24 - .12 * q), .01)
    ob_from("h_deck", bm, mat("deck", hexc("#8f7358"), .7, kind="wood"))
    bm = bmesh.new(); box(bm, (dx - .5, HY0 - .05, .37), (dx + .5, HY0 - .01, 2.44), .004)
    for (u0, u1, v0, v1) in ((-.38, -.05, .55, 1.15), (.05, .38, .55, 1.15), (-.38, -.05, 1.3, 1.95), (.05, .38, 1.3, 1.95)): box(bm, (dx + u0, HY0 - .072, v0), (dx + u1, HY0 - .045, v1), .012, 1)
    ob_from("h_door", bm, mat("doorred", hexc("#c8321f"), .32, kind="paint2", coat=.5)); bm = bmesh.new(); ball(bm, (dx + .42, HY0 - .11, 1.32), .04); ob_from("h_knob", bm, chrome, True)
    # 屋瓦
    bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc")
    def slope(x_mid, z_top, run, drop, ya, yb, side, rows):
        ang_ = math.atan2(drop, run); SL = math.hypot(run, drop); m_ = Matrix.Translation((x_mid, 0, z_top)) @ Matrix.Rotation(side * ang_, 4, "Y")
        for r_ in range(rows):
            d0, d1 = SL * (r_ - .25) / rows, SL * (r_ + 1) / rows; y = ya - (r_ % 2) * .13
            while y < yb:
                w_ = random.uniform(.24, .33); tone = random.uniform(.72, 1.22); cc = tuple(c_ * tone for c_ in hexc(random.choice(("#4a4c52", "#55565b", "#3f4148", "#5c5652")))); before = set(bm.faces)
                box(bm, (min(side * max(0, d0), side * d1), max(ya, y), .035 + .004 * (r_ % 2)), (max(side * max(0, d0), side * d1), min(yb, y + w_ - .008), .062 + .004 * (r_ % 2)), 0, m=m_ @ Matrix.Translation((side * max(0, d0), 0, 0)) @ Matrix.Rotation(-side * .045, 4, "Y") @ Matrix.Translation((-side * max(0, d0), 0, 0)))
                for f in set(bm.faces) - before:
                    for l in f.loops: l[vc] = (*cc, 1)
                y += w_
    k_ = (hw + .45) / hw
    for s in (-1, 1): slope(xm, RIDGE + .03, hw * k_, rise * k_, HY0 - .46, HY1 + .42, s, 19)
    ob_from("h_shingle", bm, mat("shingle", kind="vcol", rough=.85))
    bm = bmesh.new()
    for s in (-1, 1): box(bm, (min(0, s * hw * k_ / math.cos(math.atan2(rise, hw))), HY0 - .43, -.02), (max(0, s * hw * k_ / math.cos(math.atan2(rise, hw))), HY1 + .40, .03), m=Matrix.Translation((xm, 0, RIDGE + .02)) @ Matrix.Rotation(s * math.atan2(rise, hw), 4, "Y"))
    cyl(bm, (xm, HY0 - .46, RIDGE + .07), (xm, HY1 + .42, RIDGE + .07), .075, seg=12); ob_from("h_ridge", bm, mat("ridge", hexc("#3b3d43"), .8))
    bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc")          # 門廊屋頂
    for r_ in range(7):
        y = px0 - .2 - (r_ % 2) * .13
        while y < px1 + .2:
            w_ = random.uniform(.24, .33); tone = random.uniform(.72, 1.22); before = set(bm.faces)
            box(bm, (max(px0 - .2, y), -.27 * (r_ + 1) * .98, .03), (min(px1 + .2, y + w_ - .008), -.27 * r_ + .06, .055), 0, m=Matrix.Translation((0, HY0, 3.02)) @ Matrix.Rotation(math.atan2(.30, 1.8), 4, "X") @ Matrix.Rotation(.03, 4, "X"))
            for f in set(bm.faces) - before:
                for l in f.loops: l[vc] = (*(c_ * tone for c_ in hexc("#4a4c52")), 1)
            y += w_
    ob_from("h_porchroof", bm, M["shingle"]); bm = bmesh.new(); box(bm, (px0 - .18, -1.84, -.03), (px1 + .18, 0, .02), m=Matrix.Translation((0, HY0, 3.02)) @ Matrix.Rotation(math.atan2(.30, 1.8), 4, "X")); ob_from("h_porchdeck", bm, white)
    bm = bmesh.new(); box(bm, (HX0 + .02, HY0 + .02, 0), (HX1 - .02, HY1 - .02, WALL - .02)); ob_from("h_core", bm, black)      # 實心，陽光才不會從空屋漏到另一面
    # 煙囪
    bm = bmesh.new(); cx, cy, cz = CHIM
    zz = RIDGE - 2.6; r_ = 0
    while zz < cz - .16:
        for (x0, x1, y0, y1) in ((-.32, .32, -.42, -.30), (-.32, .32, .30, .42), (-.32, -.20, -.30, .30), (.20, .32, -.30, .30)):
            lx, ly = x1 - x0, y1 - y0; ax = 0 if lx > ly else 1; n_ = 3; o_ = (.5 if r_ % 2 else 0) / n_
            for q in range(-1, n_ + 1):
                t0, t1 = max(0, q / n_ + o_), min(1, (q + 1) / n_ + o_)
                if t1 - t0 < .02: continue
                lo = [cx + x0, cy + y0, zz]; hi = [cx + x1, cy + y1, zz + .072]; base = lo[ax]; ln = lx if ax == 0 else ly; lo[ax] = base + t0 * ln + .005; hi[ax] = base + t1 * ln - .005; box(bm, lo, hi, .004, 1)
        zz += .082; r_ += 1
    box(bm, (cx - .29, cy - .39, RIDGE - 2.6), (cx + .29, cy + .39, cz - .15), 0, mi=1); box(bm, (cx - .38, cy - .48, cz - .16), (cx + .38, cy + .48, cz - .05), .012, mi=1); cyl(bm, (cx, cy, cz - .05), (cx, cy, cz + .0), .12, .10, 16, 0)
    ob_from("h_chimney", bm, [brick, mat("mortar", hexc("#a9a296"), .9)])
# ============================================================ 露營小巴（圓角方盒投影＋有號距離遮罩）
def van():
    LX, LY, Z0, Z1 = .86, 2.12, .34, 1.88; n = 84; V, F = [], []; R_ = .34
    idx = {}
    def add(p):
        k = tuple(round(c, 5) for c in p)
        if k not in idx: idx[k] = len(V); V.append(p)
        return idx[k]
    for ax in range(3):
        for s in (-1, 1):
            u, v = (ax + 1) % 3, (ax + 2) % 3; g = np.linspace(-1, 1, n + 1); ids = np.zeros((n + 1, n + 1), int)
            for i, a in enumerate(g):
                for j, b_ in enumerate(g): p = [0, 0, 0]; p[ax], p[u], p[v] = s, a, b_; ids[i, j] = add(p)
            for i in range(n):
                for j in range(n): q = (ids[i, j], ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]); F.append(q if s > 0 else q[::-1])
    V = np.array(V); half = np.array([LX, LY, (Z1 - Z0) / 2]); p = V * half; inn = np.clip(p, -(half - R_), half - R_); d = p - inn; l = np.linalg.norm(d, axis=1)[:, None]; p = inn + d / np.maximum(l, 1e-9) * np.minimum(R_, np.maximum(l, 0) * 1.0 + 0 * l) if False else inn + d / np.maximum(l, 1e-9) * R_ * (np.abs(V).max(1)[:, None])
    p[:, 2] += (Z0 + Z1) / 2; t = np.clip((p[:, 2] - 1.0) / .88, 0, 1); p[:, 0] *= 1 - .11 * t ** 1.3; fr = np.clip(-(p[:, 1]) / LY, 0, 1) ** 3; p[:, 1] += .26 * t * fr; bk = np.clip(p[:, 1] / LY, 0, 1) ** 3; p[:, 1] -= .10 * t * bk
    x, y, z_ = p.T; side = np.abs(x) > .62
    wy = [(-1.52, -.78), (-.66, .12), (.24, 1.02), (1.14, 1.78)]; gl = np.full(len(p), 9.0)
    for a, b_ in wy: gl = np.where(side, np.minimum(gl, rrect(y, z_, a, b_, 1.14, 1.62, .09)), gl)
    front = (y < -1.25) & ~side | ((y < -1.6)); gl = np.where(y < -1.55, np.minimum(np.where(side & (y > -1.62), gl, 9), np.minimum(rrect(x, z_, -.66, -.03, 1.13, 1.63, .09), rrect(x, z_, .03, .66, 1.13, 1.63, .09))), gl)
    gl = np.where((y > 1.7) & (np.abs(x) < .72), rrect(x, z_, -.55, .55, 1.16, 1.60, .10), gl)
    vee = np.where(y < -1.4, np.abs(x) * .42, .20); low = z_ - (.74 + np.where(y < -1.4, vee * 1.0, .27)); belt = np.abs(low) - .016
    arch = np.minimum(np.hypot(y + 1.28, z_ - .34), np.hypot(y - 1.28, z_ - .34)) - .385; arch = np.where(np.abs(x) > .55, arch, 9)
    seams = np.minimum.reduce([np.abs(rrect(y, z_, -1.60, -.72, .50, 1.70, .08)), np.abs(rrect(y, z_, -.18 - .54, .18, .50, 1.70, .06))]) - .006; seams = np.where(side, seams, 9)
    m = sdf_mat("vanpaint", [("low", hexc("#e0502a"), .22, .006), ("belt", (.8, .8, .8), .2, .005), ("seam", (.05, .03, .02), .6, .004), ("gask", (.015, .015, .016), .5, .006), ("glass", hexc("#1f2e38"), .04, .006), ("arch", (.01, .01, .01), .9, .008)], hexc("#f0e8d4"), .22, 1.0)
    global VANO; root = VANO = bpy.data.objects.new("VAN", None); C_W.objects.link(root); root.location = (*VAN, 0); root.rotation_euler = (0, 0, math.radians(P.get("van_yaw", 9)))
    np_mesh("van_body", p, F, m, {"glass": gl, "gask": gl - .035, "low": low, "belt": belt, "arch": arch, "seam": seams}, root)
    tyre = mat("tyre", (.022, .022, .024), .8); cream = mat("hub", hexc("#efe6cf"), .3, coat=.6)
    for sx in (-1, 1):
        for wy_ in (-1.28, 1.28):
            pr = [(.10, -.09), (.29, -.10), (.325, -.075), (.33, 0), (.325, .075), (.29, .10), (.215, .095)]; o = lathe("van_tyre", pr, tyre, 48, parent=root); o.location = (sx * .80, wy_, .33); o.rotation_euler = (0, sx * math.pi / 2, 0)
            pr = [(.225, .080), (.215, .100), (.17, .085), (.15, .092), (.12, .112), (.07, .125), (.0005, .130)]; o = lathe("van_hub", pr, cream, 48, parent=root); o.location = (sx * .80, wy_, .33); o.rotation_euler = (0, sx * math.pi / 2, 0)
    bm = bmesh.new()
    for y_, s in ((-2.20, -1), (2.17, 1)): box(bm, (-.84, y_ - .045, .42), (.84, y_ + .045, .58), .04, 4); box(bm, (-.6, y_ - s * .12 - .05, .44), (-.5, y_ + .05, .54), 0); box(bm, (.5, y_ - s * .12 - .05, .44), (.6, y_ + .05, .54), 0)
    for sx in (-1, 1):
        cyl(bm, (sx * .58, -2.085, .90), (sx * .58, -2.150, .90), .135, .125, 36); cyl(bm, (sx * .80, -1.52, 1.18), (sx * 1.0, -1.60, 1.26), .010, seg=8); cyl(bm, (sx * 1.0, -1.585, 1.30), (sx * 1.0, -1.615, 1.30), .085, seg=24)
        cyl(bm, (sx * .32, -2.0, 1.12), (sx * .10, -1.915, 1.40), .008, seg=6); cyl(bm, (sx * .84, -.80, 1.02), (sx * .90, -.80, 1.02), .012, seg=8); box(bm, (sx * .905 - .012, -.92, 1.005), (sx * .905 + .012, -.78, 1.035), .008)
    for y_ in (-1.0, -.2, .6, 1.4): cyl(bm, (-.66, y_, 1.98), (.66, y_, 1.98), .016, seg=10); [cyl(bm, (s * .66, y_, 1.98), (s * .70, y_, 1.80), .013, seg=8) for s in (-1, 1)]
    for s in (-1, -.5, 0, .5, 1): cyl(bm, (s * .66, -1.1, 2.0), (s * .66, 1.5, 2.0), .013, seg=8)
    ob_from("van_chrome", bm, chrome, True, parent=root)
    bm = bmesh.new()
    for sx in (-1, 1): ball(bm, (sx * .58, -2.140, .90), .108, 0, (1, .35, 1), 28)
    ob_from("van_lamp", bm, mat("lamp", (.9, .9, .82), .08, coat=1.0, emit=.25), True, parent=root)
    bm = bmesh.new()
    for sx in (-1, 1): ball(bm, (sx * .60, -2.10, 1.12), .045, 0, (1.2, .5, .8), 16)
    ob_from("van_ind", bm, mat("amber", hexc("#ff9a1f"), .2, coat=1.0, emit=.2), True, parent=root)
    bm = bmesh.new(); box(bm, (-.20, -2.262, .44), (.20, -2.246, .55), .004); ob_from("van_plate", bm, white, parent=root)
    bm = bmesh.new(); box(bm, (-.50, -.75, 2.015), (.06, .05, 2.27), .02, 2, 0); box(bm, (-.50, .16, 2.015), (.35, .98, 2.20), .02, 2, 1); box(bm, (.16, -.70, 2.015), (.52, -.02, 2.32), .06, 3, 2)
    ob_from("van_bags", bm, [mat("bag1", hexc("#7a4a25"), .55, kind="paint"), mat("bag2", hexc("#2f6b62"), .5, kind="paint"), mat("bag3", hexc("#d9b23a"), .7, kind="paint")], parent=root)

# ============================================================ 信箱、地精、足球、碗、瓢蟲
def props():
    x, y = MAIL; bm = bmesh.new(); box(bm, (x - .05, y - .05, -.02), (x + .05, y + .05, 1.0), .008); box(bm, (x - .04, y - .24, .92), (x + .04, y + .24, 1.0), .008); cyl(bm, (x, y - .2, .93), (x, y - .03, .70), .022, seg=8); ob_from("mail_post", bm, mat("post", hexc("#9a7a55"), .75, kind="wood"))
    bm = bmesh.new(); n = 24; prof = [(-.10, 0), (.10, 0), (.10, .13)] + [(.10 * math.cos(a), .13 + .10 * math.sin(a)) for a in np.linspace(0, math.pi, n)][1:] ; rings = []
    for yy, k_ in ((-.265, .97), (-.25, 1.03), (-.225, 1.03), (-.222, 1), (.235, 1), (.25, .96)): rings.append([bm.verts.new((x + px * k_, y + yy, 1.0 + .11 + (pz - .11) * k_)) for px, pz in prof])
    for a, b_ in zip(rings, rings[1:]):
        for j in range(len(prof)): bm.faces.new((a[j], a[(j + 1) % len(prof)], b_[(j + 1) % len(prof)], b_[j]))
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from("mail_box", bm, mat("mailblue", hexc("#2b62a8"), .35, coat=.4, kind="paint2"), True)
    bm = bmesh.new(); box(bm, (x - .118, y - .10, 1.10), (x - .104, y - .075, 1.36), .003); box(bm, (x - .118, y - .10, 1.28), (x - .104, y + .04, 1.37), .003); cyl(bm, (x, y - .275, 1.14), (x, y - .262, 1.14), .016, seg=14); ob_from("mail_flag", bm, mat("flag", hexc("#e23322"), .35, coat=.4))
    gx, gy = GNOME; global GNO; E_ = GNO = bpy.data.objects.new("GNOME", None); C_W.objects.link(E_); E_.location = (gx, gy, 0); E_.rotation_euler = (0, 0, math.radians(-100 + 8)); 
    coatm = mat("coat", hexc("#2c5fa3"), .45, coat=.5, kind="paint2"); hat = mat("hat", hexc("#d5281d"), .4, coat=.5, kind="paint2"); skinm = mat("skin", hexc("#e2a37f"), .45, coat=.4); beard = mat("beard", hexc("#eeeae0"), .55, coat=.3)
    lathe("gn_body", [(.001, .045), (.10, .045), (.112, .06), (.115, .11), (.108, .17), (.09, .23), (.066, .275), (.03, .295), (.001, .30)], coatm, 40, parent=E_)
    lathe("gn_belt", [(.112, .125), (.119, .127), (.119, .152), (.111, .154)], black, 40, parent=E_)
    lathe("gn_hat", [(.001, .318), (.082, .322), (.086, .335), (.076, .352), (.058, .40), (.034, .455), (.012, .495), (.001, .502)], hat, 40, parent=E_)
    bm = bmesh.new(); ball(bm, (0, 0, .30), .066, 0, (1, 1, .95), 28); ball(bm, (.068, 0, .298), .019, 0, (1, 1, 1), 16); [ball(bm, (.075, s * .078, .165), .024, 0, (1, 1, 1), 16) for s in (-1, 1)]; ob_from("gn_skin", bm, skinm, True, parent=E_)
    bm = bmesh.new()
    for s in (-1, 1): cyl(bm, (0, s * .085, .245), (.055, s * .105, .19), .030, .026, 16); cyl(bm, (.055, s * .105, .19), (.075, s * .08, .165), .026, .024, 16); ball(bm, (.055, s * .105, .19), .027); ball(bm, (0, s * .085, .245), .031)
    ob_from("gn_arms", bm, coatm, True, parent=E_)
    bm = bmesh.new()
    for i in range(15):
        a = (i - 7) / 7; cyl(bm, (.052 + .012 * (1 - a * a), a * .050, .285 - .01 * abs(a)), (.105 - .028 * a * a, a * .040, .165 + .055 * abs(a)), .015, .004, 10)
    for s in (-1, 1): cyl(bm, (.072, s * .004, .284), (.066, s * .045, .272), .012, .004, 10)
    ob_from("gn_beard", bm, beard, True, parent=E_)
    bm = bmesh.new(); [ball(bm, (.040, s * .045, .030), .045, 0, (1.35, .85, .75), 20) for s in (-1, 1)]; [ball(bm, (.0615, s * .024, .313), .0065, 0, (1, 1, 1), 10) for s in (-1, 1)]; ob_from("gn_boots", bm, black, True, parent=E_)
    bm = bmesh.new(); box(bm, (.113, -.016, .126), (.123, .016, .153), .002); ob_from("gn_buckle", bm, mat("brass", hexc("#d9a93f"), .25, 1.0), parent=E_)
    # 足球：12 個五邊形＋六邊形縫線
    ph = (1 + 5 ** .5) / 2; ic = np.array([(0, a, b_ * ph) for a in (-1, 1) for b_ in (-1, 1)] + [(a, b_ * ph, 0) for a in (-1, 1) for b_ in (-1, 1)] + [(b_ * ph, 0, a) for a in (-1, 1) for b_ in (-1, 1)], float); ic /= np.linalg.norm(ic[0])
    do = []
    for i in range(12):
        for j in range(i):
            for k_ in range(j):
                if min(ic[i] @ ic[j], ic[i] @ ic[k_], ic[j] @ ic[k_]) > .4: c_ = ic[i] + ic[j] + ic[k_]; do.append(c_ / np.linalg.norm(c_))
    do = np.array(do); bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=6, radius=1); V = np.array([v.co for v in bm.verts]); F = [[v.index for v in f.verts] for f in bm.faces]; bm.free()
    dot = V @ ic.T; near = dot.argmax(1); c_ = ic[near]; ed = np.full(len(V), -9.0)
    for i in range(12):
        for j in range(12):
            if i != j and ic[i] @ ic[j] > .4: q = near == i; t_ = ic[j] - ic[i] * (ic[i] @ ic[j]); t_ /= np.linalg.norm(t_); ed[q] = np.maximum(ed[q], np.arctan2(V[q] @ t_, V[q] @ ic[i]))
    pent = ed - .285; s2 = np.sort(V @ do.T, 1); hx = (np.arccos(np.clip(s2[:, -2], -1, 1)) - np.arccos(np.clip(s2[:, -1], -1, 1))) - .02; seam = np.where(pent > 0, np.minimum(hx, np.abs(pent) - .010), np.abs(pent) - .010)
    r_ = .11 * (1 - .012 * np.exp(-(np.maximum(seam, 0) / .02) ** 2)); o = np_mesh("ball", V * r_[:, None], F, sdf_mat("ballm", [("pent", (.022, .022, .026), .35, .006), ("seam", (.12, .12, .12), .7, .006)], hexc("#f2f0ea"), .34, .4), {"pent": pent, "seam": seam}); o.location = (*BALL, .11); o.rotation_euler = (.5, .35, .2)
    # 飯碗
    out_ = [(.001, .006), (.026, .006), (.029, .0), (.033, .0), (.033, .009), (.043, .018), (.054, .034), (.0595, .050), (.0615, .0610), (.0608, .0622), (.0592, .0610), (.0570, .050), (.051, .036), (.040, .021), (.024, .0125), (.001, .011)]
    prof = [(a[0] + (b_[0] - a[0]) * t, a[1] + (b_[1] - a[1]) * t) for a, b_ in zip(out_, out_[1:]) for t in np.linspace(0, 1, 7)[:-1]] + [out_[-1]]
    def band(i, a, rr, z_): return min(abs(z_ - .0555) - .0022, abs(z_ - .0500) - .0008, abs(z_ - .0125) - .0010, (z_ - .0300 - .0085 * math.sin(a * 12)) if z_ > .031 else (.0220 - .0 - z_ if False else 9)) if i < 60 else abs(z_ - .0555) - .0012
    def wave(i, a, rr, z_): w_ = .0315 + .0075 * math.sin(a * 11); return min(abs(z_ - .0560) - .0021, abs(z_ - .0510) - .0007, abs(z_ - w_) - .0016, abs(z_ - w_ + .0065) - .0008, abs(z_ - .0125) - .001) if i < 54 else abs(z_ - .0560) - .0011
    lathe("bowl", prof, sdf_mat("bowlm", [("s1", hexc("#1d4fa0"), .12, .0005)], hexc("#eef0ee"), .12, 1.0), 220, wave, (*BOWL, 0))
    # 瓢蟲（朝 +X 走）
    E2 = bpy.data.objects.new("BUG", None); C_W.objects.link(E2); bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1); V = np.array([v.co for v in bm.verts]); F = [[v.index for v in f.verts] for f in bm.faces]; bm.free()
    q = V.copy(); q[:, 2] = np.where(q[:, 2] > 0, q[:, 2] * .78, q[:, 2] * .18); sp = np.full(len(V), 9.0)
    for a, b_ in ((.62, 0), (.28, .46), (.28, -.46), (-.25, .52), (-.25, -.52), (-.66, .30), (-.66, -.30)): sp = np.minimum(sp, np.hypot(q[:, 0] - a, q[:, 1] - b_) - .135)
    sp = np.minimum(np.where(q[:, 2] > .05, sp, 9), np.abs(q[:, 1]) - .012); np_mesh("bug_shell", q * np.array([.0034, .0030, .0032]) + np.array([0, 0, .0013]), F, sdf_mat("bugm", [("s1", (.012, .010, .010), .2, .012)], hexc("#d81e12"), .14, 1.0), {"s1": sp}, E2)
    bm = bmesh.new(); ball(bm, (.0033, 0, .0017), .00125, 0, (.9, 1.35, .9), 20); ball(bm, (.0041, 0, .0016), .0007, 0, (1, 1.2, .9), 16)
    for s in (-1, 1): ball(bm, (.0040, s * .00095, .0021), .00036, 1, (1, 1, 1), 10); cyl(bm, (.0044, s * .0004, .0019), (.0055, s * .0013, .0024), .00008, seg=5)
    ob_from("bug_head", bm, [mat("bugblack", (.012, .011, .011), .25, coat=.8), white], True, parent=E2)
    legs = []
    for s in (-1, 1):
        for i, xx in enumerate((.0020, .0002, -.0016)):
            bm = bmesh.new(); cyl(bm, (0, 0, 0), (0, s * .0014, .0005), .00016, seg=6); cyl(bm, (0, s * .0014, .0005), (.0002, s * .0022, -.0011), .00012, .00008, seg=6); o = ob_from("bug_leg", bm, M["bugblack"], True, parent=E2); o.location = (xx, s * .0022, .0012); legs.append((o, (i + (s > 0)) % 2))
    return E2, legs
house(); van(); BUG, LEGS = props()
print("PROPS sec", round(time.time() - T00, 1))

# ============================================================ 草原
rg = random.Random(3)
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
for v in bm.verts: v[pl] = 0; v.co.z = gz(v.co.x, v.co.y)
GROUND = ob_from("ground", bm, mat("meadow", rough=.95, kind="meadow", haze=1100), True)
def blades(nb, hmin, hmax, seed):
    rd = random.Random(seed); bm = bmesh.new(); vc = bm.verts.layers.float_color.new("vc")
    for q in range(nb):
        a = rd.uniform(0, 6.28); h = rd.uniform(hmin, hmax); d_ = Vector((math.cos(a), math.sin(a), 0)); s_ = Vector((-d_.y, d_.x, 0)); o = d_ * rd.uniform(0, .07); w = rd.uniform(.008, .015); lean = rd.uniform(.1, .45) * h; pr = None
        for i in range(4):
            t = i / 3; c_ = o + d_ * lean * t * t + Vector((0, 0, h * t)); ww = w * (1 - .92 * t); pair = (bm.verts.new(c_ - s_ * ww), bm.verts.new(c_ + s_ * ww))
            for v in pair: v[vc] = (*([.35 + .85 * t] * 3), 1)
            if pr: bm.faces.new((pr[0], pr[1], pair[1], pair[0]))
            pr = pair
    o = ob_from("tuft", bm, mat("grass", rough=.6, kind="grass", haze=1100)); o.hide_render = True; o.hide_viewport = True; return o
def on_drive(x, y): return -5.6 < x < 2.75 and y < 6.5
def scatter(name, src, n, rmax, smin, smax, tilt=.25):
    pts, rot, scl = [], [], []
    while len(pts) < n:
        r_ = rmax * rg.random() ** .6; a = rg.uniform(0, 6.28); x, y = r_ * math.cos(a) + 2, r_ * math.sin(a) - 9
        if on_drive(x, y) or (HX0 - .1 < x < HX1 + .1 and HY0 - .1 < y < HY1 + .1) or (HX0 + .5 < x < HX0 + 3.6 and HY0 - 2.2 < y < HY0) or math.hypot(x - CAM_F[0], y - CAM_F[1]) < 5: continue
        pts.append((x, y, gz(x, y))); rot.append((rg.uniform(-tilt, tilt), rg.uniform(-tilt, tilt), rg.uniform(0, 6.28))); scl.append(rg.uniform(smin, smax) * (1 + r_ / 40))
    o = gn_points(name, src, None); fill(o, pts, rot, scl, None, [rg.random() for _ in pts]); return o
CAM_F = (6, -40); gk = P.get("grass", 1.0)
scatter("grass_a", blades(10, .06, .15, 1), int(60000 * gk), 36, .7, 1.3).visible_shadow = False
# 車道：一塊一塊水泥板（細石子、裂縫、接縫溝）
def concrete():
    m = mat("concrete", hexc("#a59d90"), .86); nt = m.node_tree; N_, L = nt.nodes, nt.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); g = N_.new("ShaderNodeNewGeometry"); col = None; hs = None
    CONC["amp"] = []
    for sc_, det, lo, hi, size in ((.8, 6, .80, 1.13, 1.0), (9, 6, .86, 1.10, .1), (120, 5, .70, 1.22, .008), (900, 3, .62, 1.30, .001)):
        n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = sc_; n.inputs["Detail"].default_value = det; L.new(g.outputs["Position"], n.inputs["Vector"]); r_ = N_.new("ShaderNodeMapRange"); L.new(n.outputs["Fac"], r_.inputs["Value"])
        for k_, v_ in (("From Min", .32), ("From Max", .68), ("To Min", lo), ("To Max", hi)): r_.inputs[k_].default_value = v_
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; S = [s for s in x.inputs if s.type == "RGBA"]
        if col is None: S[0].default_value = (*hexc("#a59d90"), 1)
        else: L.new(col, S[0])
        L.new(r_.outputs["Result"], S[1]); col = next(s for s in x.outputs if s.type == "RGBA"); x.inputs["Factor"].default_value = 1; CONC["amp"].append((x.inputs["Factor"], size))
        if size == .008: hs = n.outputs["Fac"]
    v = N_.new("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = 520; L.new(g.outputs["Position"], v.inputs["Vector"])      # 露出來的小石子
    r_ = N_.new("ShaderNodeMapRange"); L.new(v.outputs["Color"], r_.inputs["Value"])
    for k_, v_ in (("From Min", .15), ("From Max", .85), ("To Min", .80), ("To Max", 1.16)): r_.inputs[k_].default_value = v_
    x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; S = [s for s in x.inputs if s.type == "RGBA"]; L.new(col, S[0]); L.new(r_.outputs["Result"], S[1]); col = next(s for s in x.outputs if s.type == "RGBA"); CONC["amp"].append((x.inputs["Factor"], .002))
    L.new(col, b.inputs["Base Color"]); bp = N_.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = .0008; bp.inputs["Strength"].default_value = .5; L.new(hs, bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"]); CONC["bump"] = bp.inputs["Strength"]; return m
CONC = {}; cm = concrete()
bm = bmesh.new(); ys = [6.5 - 2.75 * q for q in range(24)]; xs2 = [-5.6, -2.8, -.02 + .75, 2.75]
xs2 = [-5.6, -2.85, -.7 + .6, 2.75]; xs2[2] = .9
for x0, x1 in zip(xs2, xs2[1:]):
    for y1, y0 in zip(ys, ys[1:]): box(bm, (x0 + .008, y0 + .008, -.12), (x1 - .008, y1 - .008, 0), .006, 2)
ob_from("drive", bm, cm)
bm = bmesh.new(); box(bm, (-5.6, ys[-1], -.10), (2.75, 6.5, -.018)); ob_from("drive_gap", bm, mat("gap", hexc("#4a4338"), .95))
# 圍籬、樹籬、花圃
bm = bmesh.new()
for (xa, xb, y) in ((-26, HX0 - .3, 10.5), (HX1 + .3, 30, 10.5)):
    x = xa
    while x < xb: h = 1.35; box(bm, (x, y, gz(x, y) - .05), (x + .11, y + .03, h), .006, 1); x += .165
    for z_ in (.35, 1.05): box(bm, (xa, y + .03, z_), (xb, y + .08, z_ + .09), 0)
for y in (HY0, HY1): box(bm, (HX1 - .02, y - .02, 2.86), (HX1 + .06, y + .02, 3.04), 0)
box(bm, (HX1 - .02, HY0, 2.86), (HX1 + .06, HY1, 3.04), .006, 1)
ob_from("fence", bm, white)
def bush(seed, r_, n):
    rd = random.Random(seed); bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc")
    for i in range(n):
        z_ = rd.uniform(-.2, 1); a = rd.uniform(0, 6.28); s_ = math.sqrt(1 - z_ * z_); d_ = Vector((s_ * math.cos(a), s_ * math.sin(a), z_)); p_ = d_ * r_ * rd.uniform(.72, 1.05)
        leafcard(bm, vc, p_ + Vector((0, 0, .2 * r_)), (d_ + Vector((rd.uniform(-.7, .7), rd.uniform(-.7, .7), rd.uniform(-.2, .8)))).normalized(), Vector((rd.uniform(-1, 1), rd.uniform(-1, 1), rd.uniform(-1, .4))).normalized(), .055, .085, .45 + .45 * (z_ + .2) + rd.uniform(-.12, .15))
    return ob_from("bush", bm, [mat("bark", hexc("#5a4230"), .9, haze=1100), mat("bushleaf", hexc("#4a7a2c"), .6, kind="leaf")], data=True)
def leafcard(bm, vc, c, n, up, w, h, tone):
    s = n.cross(up); s = s.normalized() if s.length > 1e-4 else Vector((1, 0, 0)); u_ = s.cross(n).normalized()
    f = bm.faces.new([bm.verts.new(c - s * w * .3 - u_ * h * .5), bm.verts.new(c + s * w * .3 - u_ * h * .5), bm.verts.new(c + s * w * .5), bm.verts.new(c + u_ * h * .5), bm.verts.new(c - s * w * .5)])
    for l in f.loops: l[vc] = (tone, tone, tone, 1)
    f.material_index = 1
BU = [bush(i, .42, 1500) for i in range(3)]
for i, (x, y) in enumerate([(HX0 + 4.0 + q * .72, HY0 - .55) for q in range(5)] + [(HX0 - .5, HY0 + 1.0 + q * .85) for q in range(8)] + [(HX1 + .5, HY0 + q * .9) for q in range(4)]):
    o = bpy.data.objects.new("bush", BU[i % 3]); C_W.objects.link(o); o.location = (x, y, 0); o.rotation_euler = (0, 0, i * 1.7); k_ = .85 + .3 * ((i * 37) % 10) / 10; o.scale = (k_, k_, k_)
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
    return ob_from("pine", bm, [mat("bark", hexc("#5a4230"), .9, haze=1100), mat("needle", hexc("#2c4d2a"), .75, kind="leaf", haze=1100)], data=True)
def oak(seed):
    rd = random.Random(seed); bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc"); cyl(bm, (0, 0, 0), (.1, 0, 3.4), .34, .2, 9); C_ = []
    for q in range(17):
        a = rd.uniform(0, 6.28); r_ = 2.5 * math.sqrt(rd.random()); c_ = Vector((r_ * math.cos(a), r_ * math.sin(a), 5.0 + rd.uniform(-1.3, 2.3) * (1 - r_ / 4))); C_.append((c_, rd.uniform(1.0, 1.55))); cyl(bm, (.1, 0, 3.0), c_, .10, .03, 5)
    for c_, r_ in C_:
        for i in range(300):
            z_ = rd.uniform(-.75, 1); a = rd.uniform(0, 6.28); s_ = math.sqrt(1 - z_ * z_); d_ = Vector((s_ * math.cos(a), s_ * math.sin(a), z_)); p_ = c_ + d_ * r_ * rd.uniform(.78, 1.08)
            leafcard(bm, vc, p_, (d_ + Vector((rd.uniform(-.7, .7), rd.uniform(-.7, .7), rd.uniform(-.3, .8)))).normalized(), Vector((rd.uniform(-1, 1), rd.uniform(-1, 1), rd.uniform(-1, .4))).normalized(), .24, .34, .5 + .35 * (z_ + .75) + rd.uniform(-.12, .15))
    return ob_from("oak", bm, [M["bark"], mat("oakleaf", hexc("#44682a"), .7, kind="leaf", haze=1100)], data=True)
PINES, OAKS = [pine(1), pine(2)], [oak(1), oak(2)]
def tree(x, y, s, kind):
    o = bpy.data.objects.new("tree", rg.choice(PINES if kind else OAKS)); C_W.objects.link(o); o.location = (x, y, gz(x, y) - .1); o.rotation_euler = (0, 0, rg.uniform(0, 6.28)); o.scale = (s * rg.uniform(.9, 1.1), s * rg.uniform(.9, 1.1), s)
for q in range(150):
    a = math.radians(rg.uniform(14, 192)); r_ = rg.uniform(27, 100); x, y = r_ * math.cos(a), r_ * math.sin(a)
    
    tree(x, y, rg.uniform(.75, 1.35) * (1 if r_ > 40 else .8), rg.random() < .6)
bm = bmesh.new()                                               # 遠山（兩層）
for ring, (rad, hh, sd) in enumerate(((330, 62, 1), (560, 130, 5))):
    pr = None
    for q in range(161):
        a = 6.283 * q / 160; h_ = hh * (.45 + .3 * math.sin(a * 3 + sd) + .2 * math.sin(a * 7 + sd * 2) + .10 * math.sin(a * 17 + sd) + .05 * math.sin(a * 41)); col_ = [bm.verts.new((r2 * math.cos(a), r2 * math.sin(a), z2)) for r2, z2 in ((rad - 110, -6), (rad - 50, max(0, h_) * .55), (rad, max(4, h_)), (rad + 40, -5))]
        if pr:
            for i in range(3): bm.faces.new((pr[i], col_[i], col_[i + 1], pr[i + 1]))
        pr = col_
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from("hills", bm, mat("hill", rough=.95, kind="hill", haze=600), True)
# ============================================================ 光與天空
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND")
SUN = Vector(P.get("sun_dir", (.57, .82, -.74))).normalized()
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0, (*hexc("#f0e6d6"), 1); e[1].position, e[1].color = .9, (*hexc("#3c84d2"), 1)
for p_, h_ in ((.10, "#c6dcea"), (.32, "#8cc0ea"), (.6, "#5a9cdb")): cr.color_ramp.elements.new(p_).color = (*hexc(h_), 1)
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
WL.new(wmix(cov, cr.outputs["Color"], wmix(lit, hexc("#d9dfe8"), (2.1, 1.95, 1.75))), bg.inputs["Color"]); bg.inputs["Strength"].default_value = P.get("world", .50)
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 14.5); sun.angle = math.radians(1.0); sun.color = (1, .89, .74)
for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 1.5), ("shadow_maximum_resolution", .002)):
    try: setattr(sun, k_, v_)
    except Exception as ex: print("sun", k_, ex)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so); so.rotation_euler = SUN.to_track_quat("-Z", "Y").to_euler()

# ============================================================ 米：一粒的模型、剛體的前 512 粒、流動的表面、從天上倒下來的米流
def rice_mat(inst):
    m = mat("rice_i" if inst else "rice_s", hexc("#e9dfc6"), .42, coat=.12); nt = m.node_tree; N_, L = nt.nodes, nt.links; b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); out = next(n for n in N_ if n.type == "OUTPUT_MATERIAL")
    def mr(s, a, z, lo, hi):
        r_ = N_.new("ShaderNodeMapRange"); L.new(s, r_.inputs["Value"])
        for k_, v_ in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi)): r_.inputs[k_].default_value = v_
        return r_.outputs["Result"]
    def mul(A, B):
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = "MULTIPLY"; x.inputs["Factor"].default_value = 1; S = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S, (A, B)): (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    base = hexc(P.get("rice", "#fff6e4"))
    if inst:
        a_ = N_.new("ShaderNodeAttribute"); a_.attribute_type = "INSTANCER"; a_.attribute_name = "rnd"; c = mul(base, mr(a_.outputs["Fac"], 0, 1, 1.02, 1.20))
    else:                                        # 遠看：沿坡往下流的條紋＋細顆粒，座標是（方向, 離中心比例），跟著米堆長大
        a_ = N_.new("ShaderNodeAttribute"); a_.attribute_name = "nu"; off = N_.new("ShaderNodeCombineXYZ"); RICE["off"] = off.inputs[2]
        def layer(scale, det, k):
            mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = scale; L.new(a_.outputs["Vector"], mp.inputs["Vector"]); ad = N_.new("ShaderNodeVectorMath"); L.new(mp.outputs[0], ad.inputs[0]); sc_ = N_.new("ShaderNodeVectorMath"); sc_.operation = "SCALE"; sc_.inputs["Scale"].default_value = k; L.new(off.outputs[0], sc_.inputs[0]); L.new(sc_.outputs[0], ad.inputs[1])
            n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1; n.inputs["Detail"].default_value = det; L.new(ad.outputs[0], n.inputs["Vector"]); return n.outputs["Fac"]
        big, mid, fine = layer((7, 7, 1), 5, .6), layer((42, 42, 1), 5, 2.0), layer((230, 230, 1), 2, 6)
        c = mul(mul(mul(base, mr(big, .3, .7, .88, 1.08)), mr(mid, .3, .7, .92, 1.08)), mr(fine, .3, .7, P.get("fine_lo", .84), 1.16))
        bp = N_.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .42; RICE["bump"] = bp.inputs["Distance"]; ad = N_.new("ShaderNodeMath"); ad.operation = "MULTIPLY_ADD"; L.new(mid, ad.inputs[0]); ad.inputs[1].default_value = 2.4; L.new(fine, ad.inputs[2]); L.new(ad.outputs[0], bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
    L.new(c, b.inputs["Base Color"]); tr = N_.new("ShaderNodeBsdfTranslucent"); L.new(c, tr.inputs["Color"]); mx = N_.new("ShaderNodeMixShader"); mx.inputs[0].default_value = .46 if inst else .28; L.new(b.outputs[0], mx.inputs[1]); L.new(tr.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
    return m
RICE = {}; RI, RS = rice_mat(True), rice_mat(False)
def grain(name, seg, rings):
    V, F = [], []
    for i in range(rings + 1):
        t = -1 + 2 * i / rings; x = math.sin(t * math.pi / 2); r_ = GW / 2 * max(.02, (1 - abs(x) ** 2.7)) ** .5
        for j in range(seg): a = 6.28318 * j / seg; V.append((x * GL / 2, r_ * math.cos(a) + .00022 * (1 - x * x), r_ * .88 * math.sin(a)))
    for i in range(rings):
        for j in range(seg): F.append((i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j))
    F += [tuple(range(seg))[::-1], tuple(rings * seg + j for j in range(seg))]; o = np_mesh(name, V, F, RI); o.hide_render = True; o.hide_viewport = True; return o
G_HI, G_LO = grain("grain_hi", 14, 14), grain("grain_lo", 6, 5)
NRB = 512; F_RB1 = 150                                       # 剛體算到第幾格
def rb_sim():
    """放大 100 倍、重力 40：看起來約 2 倍慢動作。一粒一粒照 n(f) 的時間放下去。"""
    key = hashlib.sha256(json.dumps([N_KEYS[:5], NRB, F_RB1, 8]).encode()).hexdigest()[:12]; cf = os.path.join(tempfile.gettempdir(), f"rice_rb_{key}.npy")
    if os.path.exists(cf): return np.load(cf)
    s2 = bpy.data.scenes.new("rb"); win = bpy.context.window; old = bpy.context.scene; win.scene = s2
    fr = np.arange(CUTA, F_RB1 + 1, .25); cn = np.array([2 ** n_of(f) if f > 57.01 else 1 for f in fr]); rel = np.array([fr[min(len(fr) - 1, int(np.searchsorted(cn, k + 1 - 1e-6)))] for k in range(NRB)])
    s2.gravity = (0, 0, -40.0); s2.frame_start, s2.frame_end = 1, F_RB1 - CUTA + 1; s2.render.fps = 24; bpy.ops.rigidbody.world_add(); rw = s2.rigidbody_world; rw.substeps_per_frame = 24; rw.solver_iterations = 30; rw.point_cache.frame_start, rw.point_cache.frame_end = 1, F_RB1 - CUTA + 1
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -.5)); g = bpy.context.object; g.scale = (60, 60, 1); bpy.ops.rigidbody.object_add(type="PASSIVE"); g.rigid_body.friction = .9; g.rigid_body.collision_shape = "BOX"
    me = bpy.data.meshes.new("rbg"); me.from_pydata([tuple(c * 100 for c in v.co) for v in G_LO.data.vertices], [], [tuple(p.vertices) for p in G_LO.data.polygons]); proto = bpy.data.objects.new("rbg", me); s2.collection.objects.link(proto); bpy.context.view_layer.objects.active = proto; bpy.ops.object.select_all(action="DESELECT"); proto.select_set(True); bpy.ops.rigidbody.object_add(type="ACTIVE"); rb = proto.rigid_body; rb.collision_shape = "CONVEX_HULL"; rb.friction = .75; rb.restitution = .12; rb.linear_damping = .05; rb.angular_damping = .35; rb.collision_margin = .004; rb.use_margin = True
    rd = random.Random(12); obs = []; rad = lambda k: min(1.15, .16 * k ** .40)
    for k in range(NRB):
        o = proto if k == 0 else proto.copy()
        if k: s2.collection.objects.link(o)
        a, q = rd.uniform(0, 6.28), rad(k) * math.sqrt(rd.random()); o.location = (q * math.cos(a), q * math.sin(a), 3.4 + rd.uniform(0, 1.0 + min(4.5, k * .03)) if k else .12); o.rotation_euler = (rd.uniform(-1, 1), rd.uniform(-1, 1), rd.uniform(0, 6.28)) if k else (0, 0, .5)
        f0 = max(1, int(round(rel[k] - CUTA)) + 1)
        if k:
            o.rigid_body.kinematic = True; o.rigid_body.keyframe_insert("kinematic", frame=1); o.rigid_body.kinematic = False; o.rigid_body.keyframe_insert("kinematic", frame=f0)
        obs.append((o, f0))
    out = np.full((s2.frame_end, NRB, 7), np.nan)
    for f in range(1, s2.frame_end + 1):
        s2.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        for k, (o, f0) in enumerate(obs):
            if f >= f0: mw = o.evaluated_get(dg).matrix_world; q = mw.to_quaternion(); t = mw.translation; out[f - 1, k] = (t.x / 100, t.y / 100, t.z / 100, *q)
    win.scene = old; bpy.data.scenes.remove(s2)
    np.save(cf, out); return out
RB = rb_sim(); print("RB sec", round(time.time() - T00, 1), "heap", np.nanmax(RB[-1, :, 2]), np.nanpercentile(np.hypot(RB[-1, :, 0], RB[-1, :, 1]), 95))
from mathutils import Quaternion
def rb_at(f):
    x = min(len(RB) - 1.001, max(0, f - CUTA)); i = int(x); u = x - i; a, b_ = RB[i], RB[i + 1]; ok = ~np.isnan(a[:, 0]) & ~np.isnan(b_[:, 0]); p = a[ok, :3] * (1 - u) + b_[ok, :3] * u; q0, q1 = a[ok, 3:], b_[ok, 3:].copy(); q1[(q0 * q1).sum(1) < 0] *= -1; q = q0 * (1 - u) + q1 * u
    return p, np.array([Quaternion(v).normalized().to_euler() for v in q]) if len(q) else np.zeros((0, 3))
P_RB, P_SURF, P_FAR, P_FALL = gn_points("rice_rb", G_HI, None), gn_points("rice_surf", G_HI, None), gn_points("rice_far", G_LO, None), gn_points("rice_fall", G_LO, None)
# 米堆表面
NPH, NU = 300, 150; _ph = 2 * np.pi * np.arange(NPH) / NPH; _u = np.concatenate([[0], np.linspace(.012, 1, NU)]); _U, _PH = np.meshgrid(_u, _ph, indexing="ij")
def toe(ph): return 1 + .030 * np.sin(ph * 3 + 1) + .022 * np.sin(ph * 7 + 2.2) + .012 * np.sin(ph * 17 + .5)
SURGE = []
def surges(n):
    """每一次加倍從頂端衝下來一波：(方向, 高度, 前緣位置)。最後一次朝房子。"""
    SURGE.clear()
    if n < 27: return
    k = min(38, math.floor(n)); p = n - k; pf = -1.35 + .9 * math.sin(k * 2.4) if k < 37 else .62; amp = (.050 if k == 38 else .013) * s01((n - 27) / 3) * s01(p / .06) * (1 - s01((p - .60) / .3)); fr_ = .10 + 1.25 * p
    if amp > 1e-4: SURGE.append((pf, amp, fr_))
def surf(u, ph, h, q):
    """u：離中心比例。真圓錐，加上小小的崩落舌狀起伏（往外流）。"""
    lob = .009 * np.sin(ph * 9 + 2.4 * np.sin(u * 7 - q * 5) + 1) * np.sin(u * 13 - q * 9) + .008 * np.sin(ph * 23 + 3 * np.sin(u * 11 - q * 7)) * np.sin(u * 21 - q * 14 + ph * 2)
    k = np.clip(u * 6, 0, 1) * np.clip((1.03 - u) * 7, 0, 1); z_ = h * (1 - u + lob * k - .030 * np.exp(-(u / .045) ** 2)); r_ = h / TAN * u * (1 + (toe(ph) - 1) * u * u)
    x, y = r_ * np.cos(ph), r_ * np.sin(ph)
    for pf, amp, fr_ in SURGE:
        d = np.angle(np.exp(1j * (ph - pf))); wd = np.exp(-(d / .55) ** 4); e = (u - fr_ + .05 * d * d + .010 * np.sin(ph * 11 + 2) * np.sin(ph * 5.3) + .004 * np.sin(ph * 27 + 3 * np.sin(ph * 6)) + .004 * np.sin(ph * 61 + 1)) ; z_ = z_ + amp * h * wd * np.where(e < 0, np.exp(e / .16), np.exp(-(e / .050) ** 2))
    if h > 1.0:
        c_, s_ = math.cos(VANO.rotation_euler.z), math.sin(VANO.rotation_euler.z); dx, dy = x - VANO.location.x, y - VANO.location.y; lx, ly = dx * c_ + dy * s_, -dx * s_ + dy * c_
        d = np.hypot(np.maximum(np.abs(lx) - .80, 0), np.maximum(np.abs(ly) - 2.05, 0)); z_ = z_ + .50 * np.clip(1 - d / .85, 0, 1) ** 2 * np.clip(z_ / .35, 0, 1) * np.clip((1.9 - z_) * 2, 0, 1)
        d = np.hypot(np.maximum(np.maximum(HX0 - x, x - HX1), 0), np.maximum(np.maximum(HY0 - y, y - HY1), 0)); z_ = z_ + .42 * np.clip(1 - d / 1.3, 0, 1) ** 2 * np.clip(z_ / 1.6, 0, 1) * np.clip((WALL - .9 - z_) * 1.2, 0, 1)
    return x, y, z_
_F = [(i * NPH + j, (i + 1) * NPH + j, (i + 1) * NPH + (j + 1) % NPH, i * NPH + (j + 1) % NPH) for i in range(NU) for j in range(NPH)]
PILE = np_mesh("pile", np.zeros((len(_U.ravel()), 3)), _F, RS); _a = PILE.data.attributes.new("nu", "FLOAT_VECTOR", "POINT"); _a.data.foreach_set("vector", np.stack([_U * np.cos(_PH), _U * np.sin(_PH), 0 * _U], -1).astype(np.float32).ravel())
NS = 1500000; NCAP = P.get("ncap", 240000); rs = np.random.default_rng(5); S_A, S_PH, S_ROT, S_R, S_SC, S_LAY = rs.random(NS), rs.random(NS) * 2 * np.pi, rs.random((NS, 3)), rs.random(NS), rs.uniform(.88, 1.10, NS), rs.random(NS)
_fs = np.arange(1, OUT_END + 2, .25); _n = np.array([n_of(f) for f in _fs]); _Q = _n      # 流了多少＝加倍了幾次
def flow(f): return float(np.interp(f, _fs, _Q))
def rate(f): return (n_of(min(OUT_END + 1, f + .5)) - n_of(max(1 if f < CUTA else CUTA, f - .5)))
NF = 12000; F_P, F_A, F_R, F_ROT = rs.random(NF), rs.random(NF) * 6.283, np.sqrt(rs.random(NF)), rs.random((NF, 3)) * 6.28
def set_rice(f, L, px):
    """L＝鏡頭到目標距離；px＝目標處一個像素多大（m）。"""
    n = n_of(f); h = height(n); q = flow(f); surges(n); e = np.zeros((0, 3)); ground = .0006
    if CUTA <= f and n < 12.5 and f < 300: p, r_ = rb_at(f); fill(P_RB, p, r_, np.ones(len(p)), None, S_R[:len(p)])
    else: fill(P_RB, e, e, [], None, [])
    on = n > 8.7
    hs = h * lerp(.55, 1, s01((n - 8.7) / 1.6))
    PILE.hide_render = not on
    if on:
        x, y, z_ = surf(_U, _PH, hs, q); z_ = np.maximum(z_, -.02 * hs) - (.0012 if n < 23 else 0); PILE.data.vertices.foreach_set("co", np.stack([x, y, z_], -1).astype(np.float32).ravel()); PILE.data.update(); None
        RICE["off"].default_value = -q * 1.3; RICE["bump"].default_value = .006 * hs
        size = max(1.0, P.get("min_px", lerp(3.0, 5.0, s01((n - 24) / 8))) * px / GL); area = math.pi * (hs / TAN) ** 2 / math.cos(REPOSE); need = area * 2.6 / (GL * GW * size * size); N = int(min(NS if n > 26 else 90000, max(60, need)))
        hop = min(1, abs(rate(f)) * 6); fast = S_LAY[:N] < .45; a = S_A[:N] + q * np.where(fast, .55, .16); a = a - np.floor(a); a = a * 1.012; loose = S_LAY[:N] > .972; u = np.sqrt(a); u = np.where(loose, 1 + .22 * S_A[:N] ** 2, u)
        if N > 90000:                                        # 遠景：只留鏡頭看得到的那一面，才鋪得滿
            c_ = np.angle(np.exp(1j * (S_PH[:N] - math.atan2(cam.location.y, cam.location.x)))); ix = np.nonzero((np.abs(c_) < 1.45) | (u < .12))[0][:NCAP]
        else: ix = np.arange(N)
        u, fast, loose = u[ix], fast[ix], loose[ix]
        x, y, z_ = surf(u, S_PH[ix], hs, q); g = GW * size; z_ = np.where(loose, g * .5, np.maximum(z_, 0) + g * (.05 + .75 * S_LAY[ix])) + np.where(fast & ~loose, hop * g * 1.6 * np.abs(np.sin(S_R[ix] * 50 + q * 30)), 0)
        rot = np.stack([(S_ROT[ix, 0] - .5) * 1.0, (S_ROT[ix, 1] - .5) * .9 + np.where(loose, 0, .5 * np.cos(S_ROT[ix, 2] * 6.283 - S_PH[ix]) * TAN), S_ROT[ix, 2] * 6.283 + np.where(fast, q * 6 * (S_R[ix] - .5), 0)], 1)
        d = (np.stack([x, y, z_], 1), rot, S_SC[ix] * size, None, S_R[ix])
        hi = GL * size / px > 14; fill(P_SURF, *(d if hi else (e, e, [], None, []))); fill(P_FAR, *((e, e, [], None, []) if hi else d))
    else: fill(P_SURF, e, e, [], None, []); fill(P_FAR, e, e, [], None, [])
    if n > 8.0 and abs(rate(f)) > .004:                      # 倒下來的米流
        size = max(1.0, 4.8 * px / GL); top = max(L * .95, h * 1.5); k = s01(abs(rate(f)) / .03); m_ = int(NF * min(1, (n - 7.5) / 4)); t = F_P[:m_] + q * 1.1 + f * 21 / OUT_END; t = t - np.floor(t); z_ = h * .96 + (top - h * .96) * (1 - t) ** 1.0
        r_ = (lerp(.045, .085, s01((n - 21) / 10)) * h + 1.5 * GW) * np.where(np.arange(m_) % 2, F_R[:m_], .5 * F_R[:m_]) * (1 + .5 * t) * (.35 + .65 * k); st = np.where(size > 1.5, 1, 0); rot = np.stack([F_ROT[:m_, 0] * (1 - st), np.where(st, math.pi / 2 + (F_ROT[:m_, 1] - 3.14) * .05, F_ROT[:m_, 1]), F_ROT[:m_, 2]], 1); w_ = .02 * h * np.stack([np.sin(z_ / top * 5 + f * 2 * math.pi * 8 / OUT_END), np.cos(z_ / top * 4 + f * 2 * math.pi * 7 / OUT_END)], 1) * ((z_ - h) / top)[:, None]
        pos = np.stack([r_ * np.cos(F_A[:m_]) + w_[:, 0], r_ * np.sin(F_A[:m_]) + w_[:, 1], z_], 1); scl = np.full(m_, size * (1.9 if size > 1.5 else 1.0))
        ns = int(2600 * k * s01((n - 9) / 3)); t = F_P[:ns] * 7 + q * 2.2 + f * 28 / OUT_END; t = t - np.floor(t); a = F_A[:ns] * 3.3 + 1; vr = (.16 + .42 * F_R[:ns]) * h; up = (.10 + .34 * S_R[:ns]) * h      # 落點濺起、滾下來
        rr = .05 * h + vr * t; zz = np.maximum(h * .97 - rr * TAN + size * GW, h * .97 + up * 4 * t * (1 - t) * .55 - rr * TAN * .9); pos = np.concatenate([pos, np.stack([rr * np.cos(a), rr * np.sin(a), zz], 1)]); rot = np.concatenate([rot, F_ROT[:ns] + t[:, None] * 6]); scl = np.concatenate([scl, np.full(ns, size * .9)]); fill(P_FALL, pos, rot, scl, None, np.concatenate([S_R[:m_], S_R[:ns]]))
        CORE.hide_render = n < 19; rc = lerp(.045, .085, s01((n - 21) / 10)) * h * .52 * (.35 + .65 * k) * s01((n - 19) / 3); CORE.scale = (rc, rc, top - h * .93); CORE.location = (w_[0, 0] * 0, 0, h * .93)
        if SURGE:                                             # 浪頭翻滾的米
            pf, amp, fr_ = SURGE[0]; m2 = 9000; a = pf + (F_P[:m2] - .5) * 1.25; hop = np.abs(np.sin(F_A[:m2] + q * 26)); uu = np.clip(fr_ + (F_R[:m2] - .62) * .15 - .05 * (a - pf) ** 2, .02, .96); x, y, zz = surf(uu, a, h, q); px2 = px * 5 / GL
            pos = np.stack([x, y, np.maximum(zz, 0) + hop * S_R[:m2] ** 2 * amp * h * .9 + GW * px2 * .5], 1); fill(P_ROLL, pos, F_ROT[:m2] + (q * 20) * (S_R[:m2, None] - .5), np.full(m2, px2 * s01(amp / .012) * (1 - s01((fr_ - .72) / .18))), None, S_R[:m2])
        else: fill(P_ROLL, e, e, [], None, [])
    else: fill(P_FALL, e, e, [], None, []); fill(P_ROLL, e, e, [], None, []); CORE.hide_render = True
    return n, h
P_ROLL = gn_points("rice_roll", G_LO, None)
CORE = lathe("rice_core", [(1 + .16 * math.sin(i * 1.7), i / 40) for i in range(41)], RI, 28)
def set_objs(n):
    """米堆推到誰，誰就讓：球往外滾、地精往外倒、小巴被推歪。"""
    k = s01((n - 19.9) / 3.4); x, y = lerp(BALL[0], BALL2[0], k), lerp(BALL[1], BALL2[1], k); o = bpy.data.objects["ball"]; o.location = (x, y, .11); d = Vector((BALL2[0] - BALL[0], BALL2[1] - BALL[1], 0)); ax = Vector((-d.y, d.x, 0)).normalized()
    o.rotation_mode = "QUATERNION"; o.rotation_quaternion = Quaternion(ax, d.length * k / .11) @ B_Q0
    k = s01((n - 24.2) / 2.0); GNO.rotation_mode = "QUATERNION"; GNO.rotation_quaternion = Quaternion(Vector((GNOME[1], -GNOME[0], 0)).normalized(), -math.radians(30) * k) @ G_Q0
    k = s01((n - 31.0) / 2.2); VANO.location = (VAN[0] - .42 * k, VAN[1], .05 * k); VANO.rotation_euler = (0, -math.radians(4.5) * k, math.radians(9 + 7 * k))
from mathutils import Euler
B_Q0, G_Q0 = bpy.data.objects["ball"].rotation_euler.to_quaternion(), GNO.rotation_euler.to_quaternion()
def set_bug(f):                                              # 瓢蟲：從米粒旁邊走開
    t = (f - CUTA) / FPS; vis = CUTA <= f < 175; d = .0045 * max(0, t) + .014 * max(0, t - 1.0) ** 2; a = math.radians(200)
    BUG.location = (-.0098 + math.cos(a) * d, -.0045 + math.sin(a) * d, 0); BUG.rotation_euler = (0, 0, a + .10 * math.sin(t * 5))
    for o, s in LEGS: o.rotation_euler = (0, 0, .42 * math.sin(d / .0011 + s * math.pi))
    for o in BUG.children:
        if o.hide_render == vis: o.hide_render = not vis

# ============================================================ 相機：對數座標一路拉遠
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 2500; cam.data.lens = 36
def h_cam(f): return height(max(4.0, float(pchip1(*zip(*N_KEYS), f))))
FA, FE = (5.6, 3.2, 4.0, 27.0, 50, 13.0), (4.2, 2.0, 5.2, 58.0, 38, 17.0)      # (目標 xyz, 距離, 方位角, 仰角)：房子近景、整棟不見的大景
def pose(f):
    if f < CUTA: k = (f - 1) / (CUTA - 1); return [lerp(a, b_, k) for a, b_ in zip(FA, (5.7, 3.4, 4.3, 26.0, 46, 14.0))]
    if f >= 414: k = s01((f - 414) / (OUT_END + 1 - 414)); v = [lerp(a, b_, k) for a, b_ in zip(FE, FA)]; v[3] = math.exp(lerp(math.log(FE[3]), math.log(FA[3]), k)); return v
    h = h_cam(f); D = max(.062, 5.9 * h + .038); u = s01((f - CUTA) / 200); v = [.10 * h, 0, .52 * h + .0006, D, lerp(16, -12, u), lerp(30, 11, s01((f - 60) / 130))]
    k = s01((f - 268) / 62); G_ = (6.6, 5.2, 5.6, 32.0, 66, 19.0); w = [lerp(a, b_, k) for a, b_ in zip(v, G_)]; w[3] = math.exp(lerp(math.log(D), math.log(G_[3]), k)); k = s01((f - 318) / 34); C_ = (7.4, 6.6, 6.2, 25.5, 78, 24.0); w = [lerp(a, b_, k) for a, b_ in zip(w, C_)]; k = s01((f - 370) / 32); D = w[3]; w = [lerp(a, b_, k) for a, b_ in zip(w, FE)]; w[3] = math.exp(lerp(math.log(D), math.log(FE[3]), k)); return w
# ---------- 計數板（另一個場景，疊在最上面） ----------
hud = bpy.data.scenes.new("HUD"); hc = bpy.data.objects.new("hudcam", bpy.data.cameras.new("hudcam")); hc.data.type = "ORTHO"; hc.data.ortho_scale = 19.2; hc.location = (0, 0, 10); hud.collection.objects.link(hc); hud.camera = hc; hud.render.film_transparent = True
def flat(name, c, a=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; N_ = m.node_tree.nodes; N_.clear(); e_ = N_.new("ShaderNodeEmission"); e_.inputs[0].default_value = (*c, 1); o = N_.new("ShaderNodeOutputMaterial"); m.node_tree.links.new(e_.outputs[0], o.inputs[0]); return m
def panel(x0, x1, y0, y1, z_, m, r_=.12, skew=0):
    bm = bmesh.new(); pts = [((x1 - r_ if cx else x0 + r_) + r_ * math.cos(a), (y1 - r_ if cy else y0 + r_) + r_ * math.sin(a)) for cx, cy, a0 in ((1, 1, 0), (0, 1, 90), (0, 0, 180), (1, 0, 270)) for a in np.radians(np.linspace(a0, a0 + 90, 8))]
    if skew: pts = [(x0, y0), (x1, y0), (x1 + skew, y1), (x0 + skew, y1)]
    bm.faces.new([bm.verts.new((x, y, z_)) for x, y in pts]); me = bpy.data.meshes.new("pn"); bm.to_mesh(me); bm.free(); me.materials.append(m); o = bpy.data.objects.new("pn", me); hud.collection.objects.link(o); return o
f_bold = next((bpy.data.fonts.load(p_) for p_ in ("/System/Library/Fonts/Avenir Next.ttc", "/System/Library/Fonts/Supplemental/Arial Bold.ttf") if os.path.exists(p_) and p_.endswith(".ttf")), None)
def htext(s, size, x, y, m, align="CENTER"):
    cu = bpy.data.curves.new("ht", "FONT"); cu.body = s; cu.size = size; cu.align_x = align; cu.align_y = "CENTER"; cu.materials.append(m); o = bpy.data.objects.new("ht", cu); o.location = (x, y, 1); hud.collection.objects.link(o)
    if f_bold: cu.font = f_bold
    return o
ink, cre, org = flat("h_ink", (.012, .013, .016)), flat("h_cre", (.95, .92, .82)), flat("h_org", (1.0, .28, .03))
HY = P.get("hud_y", -5.85)
panel(-4.55, 4.55, HY - 1.02, HY + 1.12, 0, ink, .16)
q = -4.4
while q < 4.2: panel(q, q + .28, HY + .92, HY + 1.08, .1, org, skew=.14); q += .56
T_N = htext("0", 1.55, -3.15, HY - .06, org); htext("TIMES DOUBLED", .42, -1.55, HY + .52, cre, "LEFT"); T_G = htext("1 grain", .70, -1.55, HY - .22, cre, "LEFT")
BAR = panel(0, 1, HY - .82, HY - .70, .2, org, .001); panel(-1.55, 4.25, HY - .80, HY - .72, .1, flat("h_dim", (.10, .10, .11)), .02); BAR.location.x = -1.55
def set_hud(n):      # 一開始倒就換數字：數字＝正在倒的這一次
    k = min(39, int(math.floor(n + .965))); g = 2 ** k; T_N.data.body = str(k); s = f"{g:,}"; T_G.data.body = s + (" grain" if g == 1 else " grains"); T_G.data.size = min(.72, 5.75 / (.535 * len(T_G.data.body))) if len(s) > 9 else .72; BAR.scale.x = max(.001, 5.8 * n / 39)
# ---------- 米堆底下的房子輪廓（第三個場景，同一台相機） ----------
ghost = bpy.data.scenes.new("GHOST"); ghost.collection.objects.link(cam); ghost.camera = cam; ghost.render.film_transparent = True
def ghost_house():
    xm = (HX0 + HX1) / 2; e = .4; k_ = (RIDGE - WALL) / (HX1 - xm); S = []; bm = bmesh.new()
    for y in (HY0, HY1): S += [((HX0, y, 0), (HX0, y, WALL)), ((HX1, y, 0), (HX1, y, WALL)), ((HX0, y, 0), (HX1, y, 0)), ((HX0 - e, y, WALL - e * k_), (xm, y, RIDGE)), ((HX1 + e, y, WALL - e * k_), (xm, y, RIDGE))]
    S += [((x, HY0, z_), (x, HY1, z_)) for x, z_ in ((HX0, 0), (HX1, 0), (HX0 - e, WALL - e * k_), (HX1 + e, WALL - e * k_), (xm, RIDGE))]
    for cx, z0, w_, h_ in ((xm - 2.15, 3.5, .95, 1.35), (xm, 3.5, .95, 1.35), (xm + 2.15, 3.5, .95, 1.35), (xm + 1.75, 1.0, 1.7, 1.45), (xm - 1.35, .3, 1.0, 2.1)):
        c = [(cx - w_ / 2, HY0, z0), (cx + w_ / 2, HY0, z0), (cx + w_ / 2, HY0, z0 + h_), (cx - w_ / 2, HY0, z0 + h_)]; S += list(zip(c, c[1:] + c[:1]))
    back = lambda p: (p[1] >= HY1 and p[0] < xm + .1) or (p[0] < HX0 + .01 and p[2] == 0 and p[1] >= HY1)
    for a, b_ in S:
        w_, mi = (.055, 1) if back(a) or back(b_) else (.13, 0); cyl(bm, a, b_, w_, seg=8, mi=mi); ball(bm, a, w_, mi, seg=8); ball(bm, b_, w_, mi, seg=8)
    ez = WALL - e * k_
    for pts in ([(HX0, HY0, 0), (HX1, HY0, 0), (HX1, HY0, WALL), (xm, HY0, RIDGE), (HX0, HY0, WALL)], [(HX1, HY0, 0), (HX1, HY1, 0), (HX1, HY1, WALL), (HX1, HY0, WALL)], [(xm, HY0, RIDGE), (HX1 + e, HY0, ez), (HX1 + e, HY1, ez), (xm, HY1, RIDGE)]):
        fc = bm.faces.new([bm.verts.new(p) for p in pts]); fc.material_index = 2
    me = bpy.data.meshes.new("gh"); bm.to_mesh(me); bm.free(); me.materials.append(flat("g_org", (1.7, .30, .015))); me.materials.append(flat("g_back", (.55, .11, .01))); gf = flat("g_fill", (1.5, .36, .03)); me.materials.append(gf); N_, L_ = gf.node_tree.nodes, gf.node_tree.links; em = next(x for x in N_ if x.type == "EMISSION"); tr = N_.new("ShaderNodeBsdfTransparent"); mx = N_.new("ShaderNodeMixShader"); mx.inputs[0].default_value = .20; L_.new(tr.outputs[0], mx.inputs[1]); L_.new(em.outputs[0], mx.inputs[2]); L_.new(mx.outputs[0], next(x for x in N_ if x.type == "OUTPUT_MATERIAL").inputs[0]); gf.surface_render_method = "BLENDED"; ghost.collection.objects.link(bpy.data.objects.new("gh", me))
ghost_house()
def goto(f):
    tx, ty, tz, D, az, el = pose(f); az, el = math.radians(az), math.radians(el); g = Vector((tx, ty, tz)); U = f * 2 * math.pi / OUT_END; j = D * .0016
    p = g + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * D; g += Vector((math.sin(U * 7) + .5 * math.sin(U * 17 + 2), 0, .8 * math.sin(U * 9 + 1) + .4 * math.sin(U * 21))) * j
    cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.clip_start = min(.5, .06 * D); cam.data.dof.use_dof = D < 1.5 and P.get("dof", True); cam.data.dof.focus_distance = D * .97; cam.data.dof.aperture_fstop = .036 / (.020 * min(D, .22)); sun.shadow_maximum_resolution = max(.00004, min(.01, D * .00035))
    px = D * .5625 / 1080; set_objs(n_of(f)); n, h = set_rice(f, D, px); set_bug(f); set_hud(n); GHOST_F.default_value = s01((f - 389) / 7) * (1 - s01((f - 413) / 8)) if f > 380 else 0
    for s_, size in CONC["amp"]: s_.default_value = s01((size / px - .6) / 3) if size < .5 else 1
    CONC["bump"].default_value = .5 * s01((.008 / px - 1) / 4); vis = D > .35
    return round(n, 2), round(h, 3), round(D, 3)

# ============================================================ 渲染設定
r = sc.render
for s_ in (sc, hud, ghost):
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try: s_.render.engine = eng; break
        except TypeError: pass
    s_.render.resolution_x, s_.render.resolution_y, s_.render.resolution_percentage = P.get("w", 720), P.get("h", 1280), P.get("pct", 100)
for a_, v_ in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", 1)):
    try: setattr(sc.eevee, a_, v_)
    except Exception as ex: print("eevee", a_, ex)
hud.eevee.taa_render_samples = ghost.eevee.taa_render_samples = 8
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - Punchy")
except TypeError: pass
sc.view_settings.exposure = P.get("exposure", .36); r.use_motion_blur = False
ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng; ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = ng.nodes.new("CompositorNodeRLayers"); rh = ng.nodes.new("CompositorNodeRLayers"); rh.scene = hud; hs = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); ao = ng.nodes.new("CompositorNodeAlphaOver"); go_ = ng.nodes.new("NodeGroupOutput")
hs.inputs["Saturation"].default_value = P.get("sat", 1.18)
for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.8), ("Strength", .15), ("Size", .5)): gl.inputs[k_].default_value = v_
AO_I = [s for s in ao.inputs if s.type == "RGBA"]
rg_ = ng.nodes.new("CompositorNodeRLayers"); rg_.scene = ghost; ag = ng.nodes.new("CompositorNodeAlphaOver"); AG_I = [s for s in ag.inputs if s.type == "RGBA"]; GHOST_F = next(s for s in ag.inputs if s.type == "VALUE"); GHOST_F.default_value = 0
ng.links.new(rl.outputs["Image"], hs.inputs["Image"]); ng.links.new(hs.outputs[0], AG_I[0]); ng.links.new(rg_.outputs["Image"], AG_I[1]); ng.links.new(ag.outputs[0], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], AO_I[0]); ng.links.new(rh.outputs["Image"], AO_I[1]); ng.links.new(ao.outputs[0], go_.inputs[0]); r.use_compositing = True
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
bpy.app.driver_namespace["goto"] = goto      # framing_check.py 直接叫這個擺位；換格 handler 裡改網格會讓 Blender 5.3 當掉
print("DONE")
