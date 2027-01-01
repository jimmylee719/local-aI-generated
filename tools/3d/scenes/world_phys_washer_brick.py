"""洗衣機裡放一塊 2.5 公斤的磚頭，一路加速到 1,100 多轉：彈簧脫鉤 → 外殼一片片飛 → 外筒自己跳出去跑掉（Wrecktonic，2027-01-01）。
- 全部動作來自 _washer_sim.py（十五件剛體、軸承、彈簧、螺絲強度），結果存 data_washer_brick.npz；這裡只負責外觀、時間表、鏡頭。
- 影片時間 U → 模擬時間 W（wm()）：關鍵的兩次拆解放慢，最後倒帶接回第 1 格。姿勢烤成每秒 120 個關鍵格，動態模糊直接有。
- 面板透視：用著色器照高度掃掉（不是半透明），邊緣一條橘線。面板落地後的凹折是外觀（不影響模擬）。
用法：Blender -b --factory-startup -noaudio -P world_phys_washer_brick.py -- params.json outdir
"""
import bpy, bmesh, math, random, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, Quaternion
argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = argv[1]; os.makedirs(OUT, exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import _craft, _washer_sim as WS
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; FPS = 24; sc.render.fps = FPS; OUT_END = 468; UEND = (OUT_END - 1) / FPS; T00 = time.time(); TAU = 2 * math.pi
def s01(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, t): return a + (b - a) * t
def pchip(K, x):
    xs = np.array([k[0] for k in K], float); ys = np.array([np.atleast_1d(k[1]) for k in K], float)
    h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0
        m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); H = h[i, 0]; t = (x - xs[i]) / H
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H * m[i + 1]

# ============================================================ 模擬
DATA = os.path.join(HERE, "data_washer_brick.npz")
if P.get("resim") or not os.path.exists(DATA):
    r_ = WS.run()
    np.savez_compressed(DATA, X=r_["X"][::2].astype(np.float32), Q=r_["Q"][::2].astype(np.float32), rpm=r_["rpm"][::2].astype(np.float32), Fb=r_["Fb"][::2].astype(np.float32),
                        ev=json.dumps(r_["ev"]), JA=json.dumps(r_["JA"]), SA=json.dumps(r_["SA"]), names=json.dumps(r_["names"]))
Z = np.load(DATA); SX, SQ, RPM, FB = (Z[k].astype(float) for k in ("X", "Q", "rpm", "Fb"))
EV, JA, SA, NM = (json.loads(str(Z[k])) for k in ("ev", "JA", "SA", "names")); BP = WS.parts(); SR = 240.
for b in range(SQ.shape[1]):                                  # 四元數連續
    s = np.cumprod(np.concatenate([[1.], np.where((SQ[1:, b] * SQ[:-1, b]).sum(1) < 0, -1., 1.)])); SQ[:, b] *= s[:, None]
EVT = {n: t for t, n in EV}; N0 = len(SX)
def samp(A, W):
    f = min(max(W * SR, 0), N0 - 1.001); i = int(f); return A[i] * (1 - f + i) + A[i + 1] * (f - i)
def xf(n, W):
    i = NM.index(n); return Vector(samp(SX[:, i], W)), Quaternion(samp(SQ[:, i], W)).normalized()
def kavg(A, t, w=.12): return float(A[int((t - w) * SR):int((t + w) * SR)].mean())
TW = [(0, 0), (1.15, 1.15), (2.25, 2.35), (3.35, 3.45), (4.1, 4.16), (5.15, 4.52), (6.45, 6.0), (6.75, 6.18), (8.35, 6.66), (9.5, 7.72), (9.8, 7.9), (12.5, 9.0), (15.0, 11.4), (16.2, 12.6), (17.05, 13.3)]
UR = 17.05
def wm(U):
    if U <= UR: return float(pchip(TW, U)[0])
    k = (U - UR) / (UEND - UR); return 13.3 * (1 - (.78 * k * k * (3 - 2 * k) + .22 * k))
_u = np.arange(0, UR, .02); _w = np.array([wm(u) for u in _u])
STATS = dict(events=EV, brick_kg=BP["brick"]["m"], rpm_spring=round(kavg(RPM, EVT["spring1"])), rpm_front=round(kavg(RPM, EVT["front0"])), rpm_lid=round(kavg(RPM, EVT["lid0"])), rpm_max=round(float(RPM.max())),
             kgf_front=round(kavg(FB, EVT["front0"]) / 9.81), kgf_lid=round(kavg(FB, EVT["lid0"]) / 9.81), kgf_max=round(max(kavg(FB, t, .25) for t in np.arange(7, 10, .1)) / 9.81),
             film={n: round(float(np.interp(t, _w, _u)), 2) for t, n in EV}, tub_end=[round(float(v), 2) for v in SX[-1, NM.index("tub")]])
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("sim_only"): print("DONE"); sys.exit(0)

# ============================================================ 小工具
def hexc(h): h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))
def link(o): sc.collection.objects.link(o); return o
EMP = {}
for n in NM: EMP[n] = link(bpy.data.objects.new("B_" + n, None)); EMP[n].rotation_mode = "QUATERNION"
CEN = {n: Vector(BP[n]["c"]) for n in NM}; CEN["brick"] = Vector((0, 0, 0))
def obj(name, bm, mats, body=None, smooth=True, ang=35):
    """body：用機器座標建好，自動搬到那件的重心座標並掛上去。"""
    me = bpy.data.meshes.new(name); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if body: bmesh.ops.translate(bm, vec=-CEN[body], verts=bm.verts[:])
    bm.to_mesh(me); bm.free()
    for x in (mats if isinstance(mats, (list, tuple)) else [mats]): me.materials.append(x)
    if smooth: me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(ang))
    o = link(bpy.data.objects.new(name, me))
    if body: o.parent = EMP[body]
    return o
def box(bm, lo, hi, bev=0., seg=2, mi=0):
    vs = bmesh.ops.create_cube(bm, size=1)["verts"]; lo, hi = Vector(lo), Vector(hi)
    for v in vs: v.co = Vector([lerp(lo[i], hi[i], v.co[i] + .5) for i in range(3)])
    fs = {f for v in vs for f in v.link_faces}
    bev = min(bev, .42 * min(hi[i] - lo[i] for i in range(3)))
    if bev:
        r = bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=bev, segments=seg, affect="EDGES", profile=.5); fs |= set(r["faces"]) | {f for v in r["verts"] for f in v.link_faces}
    for f in fs:
        if f.is_valid: f.material_index = mi
AXM = {"Z": Matrix.Identity(3), "Y": Matrix(((1, 0, 0), (0, 0, 1), (0, 1, 0))), "X": Matrix(((0, 0, 1), (1, 0, 0), (0, 1, 0)))}
def lathe(bm, prof, c=(0, 0, 0), seg=64, mi=0, axis="Z", close=False):
    """prof＝[(r, 沿軸座標)]；axis="Y" 時沿軸座標就是 y。close＝輪廓頭尾相接（環狀零件）。"""
    q = AXM[axis]; c = Vector(c); pr = None; first = None; prof = list(prof) + ([prof[0]] if close else [])
    for n, (r, z) in enumerate(prof):
        if close and n == len(prof) - 1: ring = first
        else: ring = [bm.verts.new(c + q @ Vector((0, 0, z)))] if r < 1e-6 else [bm.verts.new(c + q @ Vector((r * math.cos(TAU * k / seg), r * math.sin(TAU * k / seg), z))) for k in range(seg)]
        if first is None: first = ring
        if pr and not (len(pr) == 1 and len(ring) == 1):
            for k in range(seg):
                a = [pr[k % len(pr)], pr[(k + 1) % len(pr)], ring[(k + 1) % len(ring)], ring[k % len(ring)]]; bm.faces.new(list(dict.fromkeys(a))).material_index = mi
        pr = ring
def disc(r, z0, z1, ch): return [(0, z0), (r - ch, z0), (r - ch * .3, z0 + ch * .3), (r, z0 + ch), (r, z1 - ch), (r - ch * .3, z1 - ch * .3), (r - ch, z1), (0, z1)]
def tube(bm, path, r, mi=0, seg=12):
    pr = None; n = None
    for i, p in enumerate(path):
        d = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized(); n = (n - d * n.dot(d)).normalized() if n else d.orthogonal().normalized(); b_ = d.cross(n)
        ring = [bm.verts.new(p + (n * math.cos(TAU * k / seg) + b_ * math.sin(TAU * k / seg)) * r) for k in range(seg)]
        if pr:
            for k in range(seg): bm.faces.new((pr[k], pr[(k + 1) % seg], ring[(k + 1) % seg], ring[k])).material_index = mi
        else: bm.faces.new(ring[::-1]).material_index = mi
        pr = ring
    bm.faces.new(pr).material_index = mi
def pipe(bm, pts, r, mi=0, seg=12, bend=.03):
    pts = [Vector(p) for p in pts]; path = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u, v = (a - b).normalized(), (c - b).normalized(); k = min(bend, (a - b).length / 2, (c - b).length / 2)
        for j in range(7): t = j / 6; path.append((b + u * k) * (1 - t) ** 2 + b * 2 * t * (1 - t) + (b + v * k) * t * t)
    path.append(pts[-1]); tube(bm, path, r, mi, seg)
def turned(bm, M_, fn):
    """fn() 加進來的點整批套用矩陣 M_。"""
    old = set(bm.verts); fn()                                 # 倒角刪過點之後，新點不一定排在最後面，要用集合比
    for v in [v for v in bm.verts if v not in old]: v.co = M_ @ v.co

# ============================================================ 材質
def nodes(m): m.use_nodes = True; N, L = m.node_tree.nodes, m.node_tree.links; return N, L, next(n for n in N if n.type == "BSDF_PRINCIPLED")
def flat(name, col, rough=.5, metal=0., emit=0., coat=0.):
    m = bpy.data.materials.new(name); N, L, b = nodes(m); b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal; b.inputs["Coat Weight"].default_value = coat
    if emit: b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
    return m
def mth(N, L, op, a, b=0., cl=False):
    x = N.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
    for i, v in enumerate((a, b)): (L.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
    return x.outputs[0]
def mixc(N, L, f, A, B):
    x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; (L.new(f, x.inputs[0]) if hasattr(f, "links") else setattr(x.inputs[0], "default_value", f)); S = [s for s in x.inputs if s.type == "RGBA"]
    for s, v in zip(S, (A, B)): (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
    return next(s for s in x.outputs if s.type == "RGBA")
def noise(N, L, vec, scale, detail=4, rough=.55):
    n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail; n.inputs["Roughness"].default_value = rough; L.new(vec, n.inputs["Vector"]); return n.outputs["Fac"]
def ramp(N, L, f, a, z, lo=0., hi=1.):
    r = N.new("ShaderNodeMapRange"); L.new(f, r.inputs["Value"])
    for q, v in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi)): r.inputs[q].default_value = v
    return r.outputs[0]
def objco(N): return N.new("ShaderNodeTexCoord").outputs["Object"]
def stretched(N, L, scale, loc=(0, 0, 0)):
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = scale; mp.inputs["Location"].default_value = loc; L.new(objco(N), mp.inputs[0]); return mp.outputs[0]
def bump(N, L, b, h, k, d=.003): bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = k; bp.inputs["Distance"].default_value = d; L.new(h, bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
WIPE = []                                                     # 透視掃描：世界高度 > 值 的部分不見
def wipe(m, line=.0):
    N, L = m.node_tree.nodes, m.node_tree.links; out = next(n for n in N if n.type == "OUTPUT_MATERIAL"); src = out.inputs["Surface"].links[0].from_socket
    v = N.new("ShaderNodeValue"); v.outputs[0].default_value = 9; WIPE.append(v); g = N.new("ShaderNodeNewGeometry"); s = N.new("ShaderNodeSeparateXYZ"); L.new(g.outputs["Position"], s.inputs[0])
    d = mth(N, L, "SUBTRACT", v.outputs[0], s.outputs[2]); em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (1, .22, .02, 1); em.inputs["Strength"].default_value = 3.
    a = N.new("ShaderNodeMixShader"); L.new(mth(N, L, "LESS_THAN", d, line), a.inputs[0]); L.new(src, a.inputs[1]); L.new(em.outputs[0], a.inputs[2])
    t = N.new("ShaderNodeBsdfTransparent"); c = N.new("ShaderNodeMixShader"); L.new(mth(N, L, "LESS_THAN", d, 0.), c.inputs[0]); L.new(a.outputs[0], c.inputs[1]); L.new(t.outputs[0], c.inputs[2]); L.new(c.outputs[0], out.inputs["Surface"]); return m
def enamel(name, col=(.80, .81, .80), rough=.24):
    """白色烤漆：很淡的灰塵和刮痕，不要斑駁。"""
    m = bpy.data.materials.new(name); N, L, b = nodes(m); tc = objco(N); n = noise(N, L, tc, 5, 6); n2 = noise(N, L, tc, 60, 3)
    L.new(mixc(N, L, ramp(N, L, n, .50, .78, 0, .5), col, tuple(c * q for c, q in zip(col, (.84, .82, .77)))), b.inputs["Base Color"])
    L.new(mth(N, L, "ADD", ramp(N, L, n, .3, .7, rough - .05, rough + .09), ramp(N, L, n2, .55, .7, 0, .05)), b.inputs["Roughness"])
    b.inputs["Coat Weight"].default_value = .35; b.inputs["Coat Roughness"].default_value = .12; return m
def steel(name, col, rough, stretch=(1, 90, 1), k=.35):
    m = bpy.data.materials.new(name); N, L, b = nodes(m); b.inputs["Metallic"].default_value = 1; b.inputs["Base Color"].default_value = (*col, 1)
    L.new(ramp(N, L, noise(N, L, stretched(N, L, stretch), 3, 3), .3, .7, rough * (1 - k), rough * (1 + k)), b.inputs["Roughness"]); return m
def galv(name):
    m = bpy.data.materials.new(name); N, L, b = nodes(m); b.inputs["Metallic"].default_value = .9; v = N.new("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = 150; L.new(objco(N), v.inputs["Vector"])
    s = N.new("ShaderNodeSeparateColor"); L.new(v.outputs["Color"], s.inputs[0]); L.new(mixc(N, L, s.outputs[0], (.44, .47, .49), (.60, .63, .65)), b.inputs["Base Color"]); L.new(ramp(N, L, s.outputs[1], 0, 1, .32, .48), b.inputs["Roughness"]); return m
def perforated(name):
    """不鏽鋼內筒：交錯小孔（深色、孔邊凸一圈），孔排照角度和深度算。"""
    m = bpy.data.materials.new(name); N, L, b = nodes(m); s = N.new("ShaderNodeSeparateXYZ"); L.new(objco(N), s.inputs[0]); M = lambda op, a, c=0., cl=False: mth(N, L, op, a, c, cl)
    ang = M("DIVIDE", M("ARCTAN2", s.outputs[0], s.outputs[2]), TAU / 78); row = M("DIVIDE", s.outputs[1], .0165)
    odd = M("MULTIPLY", M("FLOORED_MODULO", M("FLOOR", row), 2), .5); fx = M("SUBTRACT", M("FRACT", M("ADD", ang, odd)), .5); fy = M("MULTIPLY", M("SUBTRACT", M("FRACT", row), .5), .86)
    d = M("SQRT", M("ADD", M("MULTIPLY", fx, fx), M("MULTIPLY", fy, fy))); hole = M("LESS_THAN", d, .155)
    L.new(mixc(N, L, hole, (.66, .67, .68), (.015, .016, .018)), b.inputs["Base Color"]); L.new(M("SUBTRACT", 1., hole), b.inputs["Metallic"])
    L.new(ramp(N, L, noise(N, L, stretched(N, L, (1, 60, 1)), 4, 3), .3, .7, .20, .34), b.inputs["Roughness"]); bump(N, L, b, ramp(N, L, d, .15, .30, 0, 1), .5); return m
WHITEP, WHITE, WHITE2 = enamel("enamel_panel"), wipe(enamel("enamel_front"), .010), enamel("enamel"); INSIDE, INSIDEW, GALV = enamel("primer", (.50, .51, .50), .5), wipe(enamel("primerw", (.50, .51, .50), .5)), galv("galv2"); SUS = steel("sus", (.67, .68, .69), .36)
CHROME, CHROMEW = flat("chrome", (.80, .81, .82), .10, 1.), wipe(flat("chromew", (.80, .81, .82), .10, 1.)); PERF = perforated("perf")
TUBM = _craft.paint("tub_pp", (.55, .57, .57), .42, 0., grime=.16, scale=5, micro=.05); RUB, RUBW = flat("rubber", (.018, .019, .021), .62), wipe(flat("rubberw", (.018, .019, .021), .5))
DARK = flat("dark", (.022, .024, .028), .35); DARKM = _craft.paint("darkmetal", (.05, .055, .06), .4, .7, grime=.3, scale=12); COPPER = flat("copper", (.72, .28, .12), .3, 1.); SPRM = flat("springm", hexc("#f2571a"), .34, 0, .25)
ORANGE = flat("orange", hexc("#f2681c"), .4); BLUE = flat("blue", hexc("#2f6fb3"), .42); YEL = flat("yel", hexc("#f6bd12"), .34, 0, 0, .25); BEAK = flat("beak", hexc("#e8641a"), .4); BLK = flat("blk", (.01, .01, .012), .3); INK = flat("ink", (.10, .11, .13), .5)
def concrete(name, c1, c2, k=6.):
    m = bpy.data.materials.new(name); N, L, b = nodes(m); tc = objco(N); n = noise(N, L, tc, k, 8, .65); n2 = noise(N, L, tc, k * 14, 4, .6)
    col = mixc(N, L, ramp(N, L, n, .35, .68), c1, c2); col = mixc(N, L, ramp(N, L, n2, .60, .72, 0, .45), col, tuple(c * .55 for c in c1)); col = mixc(N, L, ramp(N, L, noise(N, L, tc, k * .22, 5, .6), .54, .70, 0, .30), col, tuple(c * .62 for c in c1))
    L.new(col, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .86; bump(N, L, b, mth(N, L, "ADD", n, mth(N, L, "MULTIPLY", n2, .7)), .35, .004); return m
CONC = concrete("conc_weight", (.34, .34, .33), (.46, .45, .43), 12)
def brickmat(name, c1=(.42, .145, .082), c2=(.29, .092, .054)):
    m = bpy.data.materials.new(name); N, L, b = nodes(m); tc = objco(N); n = noise(N, L, tc, 16, 8, .7); n2 = noise(N, L, tc, 130, 3)
    L.new(mixc(N, L, ramp(N, L, n2, .62, .74, 0, .6), mixc(N, L, ramp(N, L, n, .35, .65), c1, c2), (.62, .40, .30)), b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .88; bump(N, L, b, mth(N, L, "ADD", n, n2), .55); return m
BRK = brickmat("brick"); _b = nodes(BRK)[2]; _b.inputs["Emission Color"].default_value = (.60, .17, .07, 1); _b.inputs["Emission Strength"].default_value = P.get("brick_glow", .09)
def glassm():
    m = bpy.data.materials.new("glass"); m.use_nodes = True; m.surface_render_method = "BLENDED"; N, L = m.node_tree.nodes, m.node_tree.links; out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    gl = N.new("ShaderNodeBsdfGlossy"); gl.inputs["Roughness"].default_value = .04; gl.inputs["Color"].default_value = (.9, .95, 1, 1); t = N.new("ShaderNodeBsdfTransparent"); t.inputs["Color"].default_value = (.86, .90, .91, 1)
    f = N.new("ShaderNodeLayerWeight"); f.inputs["Blend"].default_value = .22; x = N.new("ShaderNodeMixShader"); L.new(ramp(N, L, f.outputs["Facing"], 0, 1, .05, .55), x.inputs[0]); L.new(t.outputs[0], x.inputs[1]); L.new(gl.outputs[0], x.inputs[2]); L.new(x.outputs[0], out.inputs["Surface"]); return wipe(m)
GLASS = glassm()

# ============================================================ 機器（機器座標：正面 -y，轉軸高 AX）
AX = WS.AX
def screws(bm, pts, n=(0, -1, 0), r=.006):
    q = Vector((0, 0, 1)).rotation_difference(Vector(n)).to_matrix().to_4x4()
    for p in pts: turned(bm, Matrix.Translation(p) @ q, lambda: lathe(bm, [(r, 0), (r, .0012), (r * .8, .0026), (r * .3, .003), (r * .3, .0012), (0, .0012)], (0, 0, 0), 14))
# --- 骨架
bm = bmesh.new()
for sx in (-1, 1):
    for sy in (-1, 1):
        x, y = sx * .289, sy * .289; box(bm, (min(x, x - sx * .034), y - .0015, .03), (max(x, x - sx * .034), y + .0015, .838)); box(bm, (x - .0015, min(y, y - sy * .034), .03), (x + .0015, max(y, y - sy * .034), .838))
        box(bm, (min(x - sx * .032, x - sx * .0345), min(y, y - sy * .010), .03), (max(x - sx * .032, x - sx * .0345), max(y, y - sy * .010), .838))
for s in (-1, 1): box(bm, (-.289, min(s * .291, s * .262), .810), (.289, max(s * .291, s * .262), .8125)); box(bm, (-.289, s * .291 - .0012, .785), (.289, s * .291 + .0012, .838))
for sx in (-1, 1):
    box(bm, (sx * .2885 - .0015, -.27, .79), (sx * .2885 + .0015, .27, .838))
    for y0, y1 in ((.055, .175), (-.155, -.035)): box(bm, (min(sx * .2885, sx * .185), y0, .8125), (max(sx * .2885, sx * .185), y1, .8155))
box(bm, (-.288, -.288, .046), (.288, .288, .049))
for s in (-1, 1): box(bm, (-.288, s * .288 - .0015, .03), (.288, s * .288 + .0015, .085)); box(bm, (s * .288 - .0015, -.288, .03), (s * .288 + .0015, .288, .085))
for k in range(5): box(bm, (-.22, -.2 + k * .1 - .012, .049), (.22, -.2 + k * .1 + .012, .054), .003, 1)
_craft.finish(obj("frame", bm, GALV, "frame"), .0008, None, 1)
bm = bmesh.new(); box(bm, (-.287, .290, .05), (.287, .293, .838))
for k in range(4): box(bm, (-.24, .293, .14 + k * .17), (.24, .299, .25 + k * .17), .006, 2); box(bm, (-.24, .284, .14 + k * .17), (.24, .290, .25 + k * .17), .005, 2)
obj("back", bm, GALV, "frame"); bm = bmesh.new()
for sx in (-1, 1):
    for sy in (-1, 1): lathe(bm, [(0, 0), (.026, 0), (.029, .004), (.029, .012), (.024, .016), (.011, .018), (.011, .034), (0, .034)], (sx * .255, sy * .255, 0), 28)
obj("feet", bm, RUB, "frame")
bm = bmesh.new(); pipe(bm, [(-.10, .25, .07), (-.10, .23, .30), (-.24, .25, .34), (-.24, .25, .78)], .012); pipe(bm, [(.16, -.20, .075), (.16, -.14, .10), (.06, -.10, .17)], .019); lathe(bm, disc(.045, -.285, -.20, .006), (.19, 0, .105), 32, axis="Y"); obj("hoses", bm, RUB, "frame")
# --- 側板：大塊沖壓凹框＋折邊
def sheet(name, sx):
    bm = bmesh.new(); ny, nz = 44, 60; x0 = sx * .2985; G = []
    for j in range(nz + 1):
        row = []
        for i in range(ny + 1):
            y, z = lerp(-.290, .290, i / ny), lerp(.045, .836, j / nz); d = math.hypot(max(abs(y) - .19, 0), max(abs(z - .44) - .30, 0)); row.append(bm.verts.new((x0 - sx * s01(1 - d / .030) * .007, y, z)))
        G.append(row)
    for j in range(nz):
        for i in range(ny): bm.faces.new((G[j][i], G[j][i + 1], G[j + 1][i + 1], G[j + 1][i]))
    R = [G[0][i] for i in range(ny + 1)] + [G[j][ny] for j in range(1, nz + 1)] + [G[nz][i] for i in range(ny - 1, -1, -1)] + [G[j][0] for j in range(nz - 1, 0, -1)]; P2 = [bm.verts.new((v.co.x - sx * .012, v.co.y, v.co.z)) for v in R]; n = len(R)
    for k in range(n): bm.faces.new((R[k], R[(k + 1) % n], P2[(k + 1) % n], P2[k]))
    o = obj(name, bm, [WHITE2, INSIDE], name); m = o.modifiers.new("sol", "SOLIDIFY"); m.thickness = .0016; m.offset = -1; m.material_offset = 1; return o
SIDE = [sheet("sideL", -1), sheet("sideR", 1)]
# --- 前板：圓洞、折邊、下檢修蓋
def frontplate():
    bm = bmesh.new(); S = 96; y0 = -.3005; rings = []; z0, z1 = .050, .688; A = [TAU * k / S for k in range(S)]
    for x, z in ((.2885, z0), (.2885, z1), (-.2885, z1), (-.2885, z0)):
        a = math.atan2(z - AX, x) % TAU; A[min(range(S), key=lambda q: abs((A[q] - a + math.pi) % TAU - math.pi))] = a
    for t in np.linspace(0, 1, 12):
        ring = []
        for a in A:
            c, s = math.cos(a), math.sin(a); R = min(.2885 / max(abs(c), 1e-6), ((z1 - AX) if s > 0 else (AX - z0)) / max(abs(s), 1e-6)); r = lerp(.225, R, t ** 1.15); ring.append(bm.verts.new((r * c, y0 + .007 * (1 - s01((r - .231) / .018)), AX + r * s)))
        rings.append(ring)
    rings.insert(0, [bm.verts.new(v.co + Vector((0, .014, 0))) for v in rings[0]]); rings.append([bm.verts.new(v.co + Vector((0, .012, 0))) for v in rings[-1]])
    for p, q in zip(rings, rings[1:]):
        for k in range(S): bm.faces.new((p[k], p[(k + 1) % S], q[(k + 1) % S], q[k]))
    o = obj("front", bm, [WHITE, INSIDEW], "front"); m = o.modifiers.new("sol", "SOLIDIFY"); m.thickness = .0016; m.offset = -1; m.material_offset = 1; return o
FRONT = frontplate(); bm = bmesh.new(); box(bm, (.115, -.3045, .085), (.235, -.300, .205), .006, 3); obj("hatch", bm, WHITE, "front")
bm = bmesh.new(); box(bm, (.155, -.3062, .180), (.195, -.3040, .190), .002, 2); screws(bm, [(-.27, -.3005, .068), (.27, -.3005, .068), (-.27, -.3005, .675), (.27, -.3005, .675)]); obj("frontbits", bm, RUBW, "front")
# --- 門：鍍鉻外圈、黑內圈、玻璃碗、把手、鉸鏈
bm = bmesh.new(); lathe(bm, [(.1880, -.305), (.1880, -.331), (.1960, -.342), (.2100, -.346), (.2240, -.340), (.2320, -.326), (.2320, -.304), (.2250, -.302), (.2000, -.302)], (0, 0, AX), 96, 0, "Y", True); obj("doorring", bm, CHROMEW, "door")
bm = bmesh.new(); lathe(bm, [(.1700, -.318), (.1700, -.336), (.1800, -.344), (.1945, -.3435), (.1945, -.318)], (0, 0, AX), 96, 0, "Y", True); obj("doorinner", bm, RUBW, "door")
bm = bmesh.new(); lathe(bm, [(.172, -.326), (.170, -.300), (.162, -.262), (.145, -.240), (.112, -.229), (.055, -.225), (0, -.224)], (0, 0, AX), 96, 0, "Y"); obj("glass", bm, GLASS, "door").visible_shadow = False
bm = bmesh.new(); box(bm, (.196, -.366, AX - .045), (.220, -.340, AX + .045), .009, 4); obj("handle", bm, CHROMEW, "door"); bm = bmesh.new()
for s in (-1, 1): box(bm, (-.250, -.326, AX + s * .07 - .018), (-.214, -.306, AX + s * .07 + .018), .005, 3)
obj("hinge", bm, CHROMEW, "door")
# --- 控制面板：抽屜、旋鈕、轉速顯示窗
bm = bmesh.new(); box(bm, (-.2965, -.316, .694), (.2965, -.288, .8385), .008, 4); obj("panelbody", bm, WHITEP, "panel")
bm = bmesh.new(); box(bm, (-.283, -.3195, .708), (-.118, -.314, .826), .006, 3); obj("drawer", bm, WHITEP, "panel"); bm = bmesh.new(); box(bm, (-.235, -.3205, .716), (-.166, -.3185, .735), .004, 2); obj("drawergrip", bm, DARK, "panel")
bm = bmesh.new(); box(bm, (.030, -.3185, .722), (.276, -.315, .816), .006, 3); obj("window", bm, BLK, "panel"); KN = Vector((-.040, 0, .767))
bm = bmesh.new(); lathe(bm, [(0, -.348), (.026, -.348), (.030, -.345), (.032, -.336), (.034, -.320), (.040, -.3185), (.040, -.315), (0, -.315)], KN, 48, 0, "Y"); obj("knob", bm, CHROME, "panel")
bm = bmesh.new(); box(bm, (KN.x - .0025, -.3495, KN.z + .006), (KN.x + .0025, -.3475, KN.z + .026))
for a in np.linspace(-2.4, 2.4, 11): x, z = KN.x + .050 * math.sin(a), KN.z + .050 * math.cos(a); box(bm, (x - .002, -.3172, z - .002), (x + .002, -.3155, z + .002))
obj("ticks", bm, INK, "panel", False)
LED = flat("led", hexc("#ff5a1a"), .5, 0, P.get("led", 4.0)); LEDO = flat("ledoff", (.018, .012, .010), .5)
def text(name, s, size, loc, m, body=None, rot=(math.pi / 2, 0, 0), ext=.0004):
    c = bpy.data.curves.new(name, "FONT"); c.body = s; c.size = size; c.align_x = "CENTER"; c.align_y = "CENTER"; c.extrude = ext; c.offset = size * .012; c.materials.append(m); o = link(bpy.data.objects.new(name, c)); o.rotation_euler = rot; o.location = Vector(loc) - (CEN[body] if body else Vector())
    if body: o.parent = EMP[body]
    return o
text("rpmt", "RPM", .022, (.2465, -.3192, .745), LED, "panel")
SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", " ": ""}
DG = bpy.data.meshes.new("digits"); DG.materials.append(LED); DG.materials.append(LEDO); DGO = link(bpy.data.objects.new("digits", DG)); DGO.parent = EMP["panel"]; DGO.location = Vector((.043, -.3190, .769)) - CEN["panel"]; DGO.visible_shadow = False
def digits(s):
    V, F, MI = [], [], []; w, h, t, adv = .029, .066, .0082, .0435; g = .0012
    R = dict(a=(g + t / 2, h / 2 - t / 2, w - g - t / 2, h / 2 + t / 2), g=(g + t / 2, -t / 2, w - g - t / 2, t / 2), d=(g + t / 2, -h / 2 - t / 2, w - g - t / 2, -h / 2 + t / 2), f=(-t / 2, g, t / 2, h / 2 - g), b=(w - t / 2, g, w + t / 2, h / 2 - g), e=(-t / 2, -h / 2 + g, t / 2, -g), c=(w - t / 2, -h / 2 + g, w + t / 2, -g))
    for k, ch in enumerate(s):
        x = k * adv + .004
        for q, r in R.items(): i = len(V); V += [(x + r[0], 0, r[1]), (x + r[2], 0, r[1]), (x + r[2], 0, r[3]), (x + r[0], 0, r[3])]; F.append((i, i + 1, i + 2, i + 3)); MI.append(0 if q in SEG[ch] else 1)
    DG.clear_geometry(); DG.from_pydata(V, [], F); DG.polygons.foreach_set("material_index", MI); DG.update()
# --- 上蓋
bm = bmesh.new(); box(bm, (-.3025, -.318, .8405), (.3025, .302, .8700), .009, 4); bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if e.calc_length() > .2], cuts=14, use_grid_fill=True)
for f in bm.faces: f.material_index = int(f.calc_center_median().z < .8406)
LID = obj("lid", bm, [WHITE2, INSIDE], "lid")
# --- 外筒：灰白塑膠、加強肋、夾扣、黑色橡膠伸縮圈
TC = (0, .01, AX); bm = bmesh.new(); lathe(bm, [(.214, -.190), (.214, -.196), (.235, -.196), (.250, -.190), (.2555, -.178), (.2555, .165), (.245, .190), (.20, .204), (.06, .212), (.06, .206), (.198, .198), (.241, .184), (.2505, .163), (.2505, -.176), (.236, -.190)], TC, 112, 0, "Y", True)
for k in range(32): turned(bm, Matrix.Translation(TC) @ Matrix.Rotation(TAU * k / 32, 4, "Y"), lambda: (box(bm, (.252, -.170, -.0016), (.2612, .160, .0016)), box(bm, (.222, -.2035, -.0016), (.246, -.195, .0016))))
for y in (-.10, 0, .10): lathe(bm, [(.254, y - .0018), (.2612, y - .0018), (.2612, y + .0018), (.254, y + .0018)], TC, 112, 0, "Y", True)
lathe(bm, [(.254, -.158), (.2616, -.158), (.2616, -.140), (.254, -.140)], TC, 112, 0, "Y", True); obj("tub", bm, TUBM, "tub", True, 28); bm = bmesh.new()
for k in range(12): turned(bm, Matrix.Translation(TC) @ Matrix.Rotation(TAU * (k + .5) / 12, 4, "Y"), lambda: box(bm, (.2605, -.168, -.013), (.2655, -.130, .013), .0015, 1))
obj("clips", bm, SUS, "tub")
bm = bmesh.new(); lathe(bm, [(.2060, -.190), (.2190, -.194), (.2230, -.203), (.2180, -.212), (.2100, -.216), (.2100, -.224), (.2190, -.229), (.2230, -.238), (.2180, -.247), (.2040, -.250), (.1980, -.245), (.2060, -.238), (.2040, -.226), (.1970, -.220), (.2040, -.209), (.2000, -.198), (.1920, -.186)], TC, 112, 0, "Y", True); obj("gasket", bm, RUB, "tub", True, 60)
bm = bmesh.new(); lathe(bm, [(.2185, -.205), (.2262, -.205), (.2262, -.2005), (.2185, -.2005)], TC, 96, 0, "Y", True); obj("gasketring", bm, SUS, "tub")
bm = bmesh.new(); pipe(bm, [(-.05, .15, AX + .25), (-.09, .17, AX + .30), (-.20, .20, AX + .29)], .016); pipe(bm, [(.13, -.05, AX - .235), (.15, -.06, AX - .29)], .020); obj("tubhose", bm, RUB, "tub")
# --- 內筒：沖孔不鏽鋼、三片提升肋、後面星形支架、皮帶輪
bm = bmesh.new(); lathe(bm, [(.2375, -.150), (.2375, .148)], (0, 0, AX), 128, 0, "Y"); lathe(bm, [(.2400, .150), (.2400, -.152)], (0, 0, AX), 128, 0, "Y"); obj("drumwall", bm, PERF, "drum")
bm = bmesh.new(); lathe(bm, [(.2375, -.150), (.2362, -.162), (.230, -.167), (.216, -.168), (.208, -.165), (.204, -.158), (.207, -.155), (.215, -.159), (.228, -.158), (.2372, -.150)], (0, 0, AX), 128, 0, "Y"); lathe(bm, [(.2375, .148), (.228, .152), (.20, .150), (.185, .142), (.10, .140), (.06, .147), (.030, .147), (.026, .138), (0, .136)], (0, 0, AX), 128, 0, "Y"); obj("drumends", bm, SUS, "drum")
bm = bmesh.new()
for k in range(3):
    a = math.pi / 2 + TAU * k / 3; rr = []
    for i in range(17):
        y = lerp(-.140, .140, i / 16); e = math.sqrt(max(0, 1 - abs(2 * i / 16 - 1) ** 6)); pr = []
        for j in range(13): u = lerp(-1, 1, j / 12); w = .026 * u; r = .2374 - .044 * e * (1 - abs(u) ** 2.4); pr.append(bm.verts.new((r * math.cos(a) - w * math.sin(a), y, AX + r * math.sin(a) + w * math.cos(a))))
        rr.append(pr)
    for p, q in zip(rr, rr[1:]):
        for j in range(12): bm.faces.new((p[j], p[j + 1], q[j + 1], q[j]))
obj("paddles", bm, SUS, "drum", True, 60); bm = bmesh.new()
for k in range(5):
    for r in (.055, .088, .120, .150): a = TAU * k / 5 + r * 4; lathe(bm, [(0, .1375), (.0085, .1375), (.0085, .1365), (0, .1365)], (r * math.cos(a), 0, AX + r * math.sin(a)), 16, 0, "Y")
obj("backholes", bm, BLK, "drum")
bm = bmesh.new(); lathe(bm, [(.128, .232), (.134, .230), (.134, .252), (.128, .250), (.128, .245), (.030, .244), (.030, .238), (.128, .238)], (0, 0, AX), 72, 0, "Y", True); lathe(bm, disc(.016, .15, .262, .003), (0, 0, AX), 24, 0, "Y"); obj("pulley", bm, SUS, "drum")
# --- 混凝土配重、馬達、皮帶
bm = bmesh.new(); pts = [(-.165, .813), (.165, .813), (.165, AX + .205)] + [(.264 * math.cos(a), AX + .264 * math.sin(a)) for a in np.linspace(math.radians(52), math.radians(128), 20)] + [(-.165, AX + .205)]
fr = [bm.verts.new((x, -.10, z)) for x, z in pts]; bk = [bm.verts.new((x, .12, z)) for x, z in pts]; bm.faces.new(fr); bm.faces.new(bk[::-1])
for i in range(len(fr)): bm.faces.new((fr[i], fr[(i + 1) % len(fr)], bk[(i + 1) % len(fr)], bk[i]))
_craft.finish(obj("weight", bm, CONC, "concrete"), .006, None, 3, 40); bm = bmesh.new()
for sx in (-1, 1):
    for y in (-.05, .07): lathe(bm, disc(.013, .813, .817, .001), (sx * .125, y, 0), 24); lathe(bm, disc(.008, .815, .826, .001), (sx * .125, y, 0), 6)
obj("weightbolts", bm, SUS, "concrete")
MC = Vector((.05, 0, .135)); bm = bmesh.new(); lathe(bm, disc(.048, .0, .125, .006), MC, 48, 0, "Y")
for k in range(11): y = .015 + k * .009; lathe(bm, [(.0475, y), (.052, y), (.052, y + .004), (.0475, y + .004)], MC, 48, 0, "Y", True)
obj("motor", bm, DARKM, "motor"); bm = bmesh.new(); lathe(bm, [(.022, -.004), (.042, -.006), (.046, .002), (.020, .002)], MC, 40, 0, "Y", True); obj("coils", bm, COPPER, "motor"); bm = bmesh.new(); lathe(bm, disc(.014, .12, .26, .002), MC, 24, 0, "Y")
for s in (-1, 1): box(bm, (MC.x + s * .036 - .006, .02, .17), (MC.x + s * .036 + .006, .10, .215), .002, 1)
obj("shaft", bm, SUS, "motor")
d_ = Vector((0, 0, AX)) - Vector((MC.x, 0, MC.z)); al = math.atan2(d_.z, d_.x); be = math.acos((.135 - .0145) / d_.length)
pq = [(MC.x + .0145 * math.cos(a), MC.z + .0145 * math.sin(a)) for a in np.linspace(al + math.pi - be, al + math.pi + be, 12)] + [(.135 * math.cos(a), AX + .135 * math.sin(a)) for a in np.linspace(al - math.pi + be, al + math.pi - be, 60)]
bm = bmesh.new(); A_ = [[bm.verts.new((x, y, z)) for x, z in pq] for y in (.233, .249)]
for i in range(len(pq)): bm.faces.new((A_[0][i], A_[0][(i + 1) % len(pq)], A_[1][(i + 1) % len(pq)], A_[1][i]))
BELT = obj("belt", bm, RUB, "motor"); m = BELT.modifiers.new("s", "SOLIDIFY"); m.thickness = .003
# --- 彈簧、阻尼腳（每格兩端對位）
def coil(name, turns, R, r, hook=.14):
    bm = bmesh.new(); n = turns * 18; path = [Vector((0, 0, 0)), Vector((0, 0, hook * .55))]
    for i in range(n + 1): t = i / n; k = s01(min(t, 1 - t) * 12); path.append(Vector((R * k * math.cos(TAU * turns * t), R * k * math.sin(TAU * turns * t), lerp(hook, 1 - hook, t))))
    tube(bm, path + [Vector((0, 0, 1 - hook * .55)), Vector((0, 0, 1))], r, 0, 8); return obj(name, bm, SPRM, None, True, 60)
SPR = {}
for n, (a, b, L0) in SA.items():
    if n.startswith("spring"): o = coil(n, 11, .0155, .0031)
    else: bm = bmesh.new(); lathe(bm, [(0, 0), (.007, 0), (.007, .62), (0, .62)], seg=20, mi=1); lathe(bm, [(0, .42), (.015, .42), (.017, .44), (.017, .97), (.011, 1), (0, 1)], seg=28); o = obj(n, bm, [DARKM, CHROME])
    o.rotation_mode = "QUATERNION"; SPR[n] = (o, Vector(a), Vector(b), L0)
# --- 磚頭：邊角磨圓、表面坑疤、三個孔
bm = bmesh.new(); box(bm, (-.1, -.05, -.0325), (.1, .05, .0325)); bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=22, use_grid_fill=True); bm.verts.ensure_lookup_table(); PV = np.array([v.co[:] for v in bm.verts]); nz_ = _craft.vnoise(PV + 5, 26, 4) - .5; HB = np.array((.1, .05, .0325))
for v, p, q in zip(bm.verts, PV, nz_): e = np.sort(HB - np.abs(p)); k = max(0, 1 - e[1] / .008); v.co = Vector(p - np.sign(p) * (HB - np.abs(p) < 1e-4) * (.0032 * k * (1 + 3 * max(0, q)) + .0012 * max(0, -q)))
obj("brickm", bm, BRK, "brick", True, 50); bm = bmesh.new()
for x in (-.055, 0, .055):
    for s in (-1, 1): lathe(bm, [(0, s * .0326), (.0135, s * .0326), (.0135, s * .0300), (0, s * .0300)], (x, 0, 0), 24)
obj("brickholes", bm, flat("bh", (.05, .018, .012), .95), "brick")
# --- 黃色小鴨、洗衣精
def ball(bm, c, r, s=(1, 1, 1), mi=0, seg=32): turned(bm, Matrix.Translation(c) @ Matrix.Diagonal((*s, 1)), lambda: lathe(bm, [(r * math.sin(a) if 0 < i < 16 else 0, -r * math.cos(a)) for i, a in enumerate(np.linspace(0, math.pi, 17))], (0, 0, 0), seg, mi))
dz = Vector(BP["duck"]["c"]); z_ = dz.z - .045; bm = bmesh.new(); ball(bm, (dz.x, dz.y, z_ + .029), .030, (1.0, 1.35, .96)); ball(bm, (dz.x, dz.y - .018, z_ + .068), .0235); ball(bm, (dz.x, dz.y + .036, z_ + .046), .012, (1, 1.5, 1))
for s in (-1, 1): ball(bm, (dz.x + s * .027, dz.y + .006, z_ + .034), .014, (.5, 1.5, .9))
o = obj("duckb", bm, YEL, "duck", True, 180); m = o.modifiers.new("r", "REMESH"); m.mode = "VOXEL"; m.voxel_size = .0022; m.use_smooth_shade = True; m = o.modifiers.new("s", "SMOOTH"); m.factor = .6; m.iterations = 8
bm = bmesh.new(); ball(bm, (dz.x, dz.y - .043, z_ + .063), .011, (1.15, 1.0, .5)); obj("beak", bm, BEAK, "duck", True, 180); bm = bmesh.new()
for s in (-1, 1): ball(bm, (dz.x + s * .0105, dz.y - .0385, z_ + .074), .0036)
obj("eyes", bm, BLK, "duck", True, 180)
BC = Vector(BP["bottle"]["c"]); bm = bmesh.new(); pr = None; sg = lambda v, e: math.copysign(abs(v) ** e, v)
for u, h in [(.93, 0), (1, .008), (1, .13), (.97, .155), (.80, .182), (.45, .200), (.34, .206), (.34, .222)]:
    ring = [bm.verts.new((BC.x + .060 * u * sg(math.cos(a), .6), BC.y + .038 * u * sg(math.sin(a), .6), BC.z - .125 + h)) for a in np.linspace(0, TAU, 48, endpoint=False)]
    if pr:
        for k in range(48): bm.faces.new((pr[k], pr[(k + 1) % 48], ring[(k + 1) % 48], ring[k]))
    else: bm.faces.new(ring[::-1])
    pr = ring
obj("bottle", bm, BLUE, "bottle", True, 40); bm = bmesh.new(); lathe(bm, [(0, .200), (.024, .200), (.025, .204), (.0235, .246), (.021, .250), (0, .250)], (BC.x, BC.y, BC.z - .125), 32); obj("cap", bm, ORANGE, "bottle")
bm = bmesh.new(); box(bm, (BC.x - .040, BC.y - .0392, BC.z - .095), (BC.x + .040, BC.y - .0372, BC.z - .005), .004, 2); obj("label", bm, flat("lab", (.82, .82, .78), .5), "bottle"); text("labt", "SOAP", .026, (BC.x, BC.y - .0398, BC.z - .045), BLUE, "bottle")
# ============================================================ 面板凹折（外觀）：落地後兩端往上翹
DENT = [(.35, .4), (-.5, -.35), (.1, -.6), (-.15, .55)]
def bend(o, axis, amp, t_ev, body, mid=0.):
    q = Quaternion(SQ[-1, NM.index(body)]); up = q.inverted() @ Vector((0, 0, 1)); na = max(range(3), key=lambda k: abs(up[k])); sg_ = 1 if up[na] > 0 else -1
    if o.data.shape_keys is None: o.shape_key_add(name="Basis")
    k = o.shape_key_add(name="bent"); ext = max(abs(v.co[axis]) for v in o.data.vertices); ot = [a for a in range(3) if a not in (na, axis)][0]
    for v, kv in zip(o.data.vertices, k.data):
        u = v.co[axis] / ext - mid; w = v.co[ot]; d = amp * (abs(u) ** 1.6) * (1 + .35 * math.sin(w * 9 + 1)) + amp * .08 * math.sin(u * 11 + w * 7) * max(0, 1 - abs(u)) ** .5; d += -.016 * sum(math.exp(-((u - a) ** 2 * 14 + (w / .29 - b_) ** 2 * 10)) for a, b_ in DENT); c = v.co.copy(); c[na] += sg_ * max(-.006, d); kv.co = c
    return k, t_ev
BENDS = [bend(SIDE[0], 2, .030, 6.55, "sideL"), bend(SIDE[1], 2, .030, 8.5, "sideR", .1), bend(FRONT, 2, .035, 6.55, "front", -.2), bend(LID, 0, .018, 9.0, "lid")]

# ============================================================ 場地：後院水泥地、草、木籬笆、樹、磚堆、洗衣籃
bm = bmesh.new()
for i in range(-3, 4):
    for j in range(-4, 3): box(bm, (i * 1.8 - .895, j * 1.8 - .195, -.12), (i * 1.8 + .895, j * 1.8 + 1.595, 0), .008, 2)
obj("slab", bm, concrete("slab", (.20, .185, .165), (.30, .28, .25), 2.6)); bm = bmesh.new(); box(bm, (-30, -30, -.16), (30, 40, -.045)); obj("soil", bm, flat("soil", (.06, .045, .03), .95))
WOOD = []
for k, c in enumerate([(.30, .20, .125), (.25, .165, .105), (.34, .235, .155), (.22, .15, .10), (.28, .20, .14)]):
    m = bpy.data.materials.new(f"wood{k}"); N, L, b = nodes(m); L.new(mixc(N, L, ramp(N, L, noise(N, L, stretched(N, L, (22, 22, 1.3), (k * 3, 0, k)), 1, 6, .6), .35, .7), c, tuple(q * .55 for q in c)), b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .8; WOOD.append(m)
bm = bmesh.new(); r = random.Random(4); x = -7.5
while x < 10: w = r.uniform(.135, .15); box(bm, (x, 3.60 + r.uniform(0, .006), .02), (x + w, 3.625, 1.85 + r.uniform(-.012, .012)), .004, 1, r.randrange(5)); x += w + r.uniform(.006, .012)
for z in (.35, 1.45): box(bm, (-7.5, 3.63, z), (10, 3.68, z + .09), .004, 1, 1)
for k in range(8): box(bm, (-7.3 + k * 2.4, 3.55, .0), (-7.2 + k * 2.4, 3.64, 1.93), .006, 2, 3); box(bm, (-7.32 + k * 2.4, 3.53, 1.93), (-7.18 + k * 2.4, 3.66, 1.95), .004, 1, 1)
box(bm, (-7.5, 3.57, 1.845), (10, 3.66, 1.875), .004, 1, 2); obj("fence", bm, WOOD); LEAF = [flat(f"leaf{k}", c, .6) for k, c in enumerate(((.050, .115, .022), (.075, .155, .030), (.035, .085, .020), (.11, .19, .045)))]
def leafcloud(name, blobs, n, size, seed):
    g = np.random.default_rng(seed); w_ = np.array([b[1] ** 2 for b in blobs]); q = g.choice(len(blobs), n, p=w_ / w_.sum()); C = np.array([b[0] for b in blobs])[q]; R = np.array([b[1] for b in blobs])[q][:, None]; S_ = np.array([b[2] for b in blobs])[q]
    un = lambda a: a / np.linalg.norm(a, axis=1, keepdims=True); d = un(g.normal(size=(n, 3))); p = C + d * R * S_ * g.uniform(.8, 1.05, (n, 1)); a = un(g.normal(size=(n, 3))); b = un(np.cross(a, d + g.normal(size=(n, 3)) * .5)); s = size * g.uniform(.6, 1.3, (n, 1))
    V = np.stack([p - a * s, p - b * s * .45, p + a * s, p + b * s * .45], 1).reshape(-1, 3); me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], np.arange(4 * n).reshape(-1, 4).tolist()); [me.materials.append(m) for m in LEAF]; me.polygons.foreach_set("material_index", g.integers(0, 4, n).tolist()); return link(bpy.data.objects.new(name, me))
r = random.Random(8); leafcloud("trees", [((r.uniform(-9, 14), r.uniform(6, 10), r.uniform(1.6, 4.6)), r.uniform(1.0, 2.0), (1, .8, .9)) for _ in range(38)], 150000, .065, 1)
leafcloud("bush", [((x, 3.25, .30), .36, (1.1, .7, 1)) for x in (-3.4, -2.8, -2.3, -1.75)] + [((x, 3.25, .26), .30, (1.1, .7, 1)) for x in (5.6, 6.1, 6.6)], 9000, .035, 2)
g = np.random.default_rng(5); NG = P.get("grass", 60000); gx, gy, ga, hh = g.uniform(-7.5, 10, NG), g.uniform(2.99, 3.62, NG), g.uniform(0, TAU, NG), g.uniform(.03, .085, NG); dx, dy = .003 * np.cos(ga), .003 * np.sin(ga); zb = np.full(NG, -.045); _e = SX[-1, NM.index('tub')]; gy = np.where((np.abs(gx - _e[0]) < .55) & (gy < _e[1] + .34), 3.45, gy)
V = np.stack([np.stack([gx - dx, gy - dy, zb], 1), np.stack([gx + dx, gy + dy, zb], 1), np.stack([gx + g.normal(0, .02, NG), gy + g.normal(0, .02, NG), hh], 1)], 1)
me = bpy.data.meshes.new("grass"); me.from_pydata(V.reshape(-1, 3).tolist(), [], np.arange(3 * NG).reshape(-1, 3).tolist()); [me.materials.append(m) for m in LEAF]; me.polygons.foreach_set("material_index", g.integers(0, 4, NG).tolist()); link(bpy.data.objects.new("grass", me))
bm = bmesh.new(); r = random.Random(6)                         # 磚堆
for lay in range(5):
    for i in range(4):
        for j in range(3):
            if lay == 4 and (i > 1 or j > 1): continue
            x, y = -3.0 + i * .215 + r.uniform(-.004, .004), 2.55 + j * .107 + r.uniform(-.004, .004); box(bm, (x, y, lay * .068), (x + .2, y + .1, lay * .068 + .065), .004, 2)
obj("bricks", bm, brickmat("brick2", (.26, .115, .080), (.17, .072, .050))); BX = Vector((1.22, 1.55, 0))     # 洗衣籃＋毛巾
bm = bmesh.new(); lathe(bm, [(0, .005), (.17, .005), (.185, .015), (.235, .29), (.25, .295), (.25, .305), (.228, .30), (.178, .02), (0, .012)], BX, 48); obj("basket", bm, flat("basket", hexc("#3f8fa8"), .5))
for k, (c, px, py) in enumerate((("#e9e4d8", -.06, 0), ("#d9694a", .09, .04), ("#f0c95a", .0, -.10))):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=5, radius=.13); nn = _craft.vnoise(np.array([v.co[:] for v in bm.verts]) + k * 7, 9, 4)
    for v, q in zip(bm.verts, nn): v.co = v.co * (.9 + 1.2 * abs(float(q) - .5)); v.co.z *= .62; v.co += BX + Vector((px, py, .30))
    obj(f"towel{k}", bm, _craft.paint(f"cloth{k}", hexc(c), .95, 0, grime=.15, scale=20, micro=.5), None, True, 180)

# ============================================================ 飛散的螺絲、灰塵（彈道，不互撞）
g = np.random.default_rng(12); PT = []
for t, n in EV:
    if n not in JA or n.startswith("bear"): continue
    b, loc = JA[n]; p, q = xf(b, t); base = p + q @ Vector(loc)
    for k in range(3): PT.append((t, base, Vector(g.normal(0, 1.1, 3)) + Vector((base.x * 3, base.y * 3 - .4, 1.5 + 1.2 * g.random())), g.normal(size=3) * 18))
bm = bmesh.new(); lathe(bm, [(0, 0), (.0032, 0), (.0032, .020), (.0075, .020), (.0075, .024), (.005, .027), (0, .027)], seg=10); o = obj("screw", bm, SUS); SME = o.data; bpy.data.objects.remove(o); SCR = []
for k, d in enumerate(PT): o = link(bpy.data.objects.new(f"scr{k}", SME)); o.rotation_mode = "QUATERNION"; SCR.append((o, d))
def screw_at(d, W):
    t0, p, v, w = d; t = max(0, W - t0); tf = (v.z + math.sqrt(v.z ** 2 + 2 * 9.81 * max(p.z, .01))) / 9.81
    if t < tf: q = Vector((p.x + v.x * t, p.y + v.y * t, p.z + v.z * t - 4.905 * t * t))
    else: u = t - tf; vb = .32 * (9.81 * tf - v.z); s = .25 * (1 - math.exp(-u * 4)); q = Vector((p.x + v.x * (tf + s), p.y + v.y * (tf + s), max(.004, vb * u - 4.905 * u * u)))
    return q, Quaternion(Vector(w).normalized(), np.linalg.norm(w) * min(t, tf + .35)), t > 0
HIT = []; zt = SX[:, NM.index("tub")]; vz = np.gradient(zt[:, 2]) * SR; jv = vz[6:] - vz[:-6]
for i in range(int(8.9 * SR), len(jv)):
    if jv[i] > 1.1 and jv[i] == jv[max(0, i - 12):i + 13].max() and zt[i, 2] < .55 and (not HIT or i / SR - HIT[-1][0] > .14): HIT.append((i / SR, zt[i + 3, 0], zt[i + 3, 1], float(jv[i])))
print("外筒撞地", [tuple(round(float(v), 2) for v in h) for h in HIT])
SIZE = {}; g = np.random.default_rng(33); cb = bmesh.new(); bmesh.ops.create_icosphere(cb, subdivisions=1, radius=.009)
for v in cb.verts: v.co *= float(g.uniform(.6, 1.3))
o = obj("crumb", cb, [brickmat("crumbr", (.27, .105, .065), (.19, .070, .045))], None, False); CMR = o.data; bpy.data.objects.remove(o); cb = bmesh.new(); bmesh.ops.create_icosphere(cb, subdivisions=1, radius=.008)
for v in cb.verts: v.co *= float(g.uniform(.6, 1.3))
o = obj("crumb2", cb, [concrete("crumbc", (.30, .28, .25), (.42, .40, .36))], None, False); CMC = o.data; bpy.data.objects.remove(o)
for t, x, y, dv in HIT:
    for k in range(int(min(26, 10 + 6 * dv))): a = g.uniform(0, TAU); sp_ = g.uniform(.5, 2.2); o = link(bpy.data.objects.new("crumbo", CMR if k % 2 else CMC)); o.rotation_mode = "QUATERNION"; SIZE[o.name] = float(g.lognormal(-.55, .6)); SCR.append((o, (t, Vector((x + .1 * math.cos(a), y - .1 + .1 * math.sin(a), .02)), Vector((sp_ * math.cos(a), sp_ * math.sin(a), g.uniform(.8, 2.6))), g.normal(size=3) * 14)))
MK = []; mm = bpy.data.materials.new("scuff"); mm.surface_render_method = "BLENDED"; N, L, b = nodes(mm); b.inputs["Base Color"].default_value = (.60, .58, .54, 1); b.inputs["Roughness"].default_value = .9; uv = N.new("ShaderNodeUVMap"); sx_ = N.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs[0], sx_.inputs[0])
ed = mth(N, L, "MULTIPLY", mth(N, L, "MULTIPLY", sx_.outputs[0], mth(N, L, "SUBTRACT", 1., sx_.outputs[0])), mth(N, L, "MULTIPLY", sx_.outputs[1], mth(N, L, "SUBTRACT", 1., sx_.outputs[1]))); L.new(mth(N, L, "MULTIPLY", ramp(N, L, ed, .004, .05), ramp(N, L, noise(N, L, stretched(N, L, (9, 34, 1)), 1, 7, .75), .50, .64, 0, .55)), b.inputs["Alpha"])
for q, (t, x, y, dv) in enumerate(HIT):
    i = int(t * SR); d = zt[min(i + 14, N0 - 1), :2] - zt[max(i - 6, 0), :2]; a = math.atan2(d[1], d[0]); ln, wd = .16 + .07 * min(dv, 3), .07; bm = bmesh.new(); vs = [bm.verts.new(v) for v in ((-ln, -wd, 0), (ln, -wd, 0), (ln, wd, 0), (-ln, wd, 0))]; f = bm.faces.new(vs); ul = bm.loops.layers.uv.new("uv")
    for lp, c in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))): lp[ul].uv = c
    o = obj(f"scuff{q}", bm, mm); o.location = (x, y - .05, .0025 + .0004 * q); o.rotation_euler = (0, 0, a); o.visible_shadow = False; MK.append((o, t))
g = np.random.default_rng(21); DT = [(t, x + g.normal(0, .14), y - .1 + g.normal(0, .12), g.normal(0, .6), g.uniform(.08, .2)) for t, x, y, dv in [(8.27, .15, .05, 1), (8.5, .3, .0, 1), (8.72, .35, .0, 1), (8.95, .15, .0, 1)] + HIT if t < 11.3 for _ in range(11)]
for t, c, k in [(5.3, (0, 0), 10), (5.9, (0, 0), 10), (6.45, (-.3, -1.3), 14), (6.5, (-.5, 0), 10), (7.9, (.15, .1), 12), (8.6, (.5, .1), 12), (9.15, (-.5, -2.5), 12), (9.35, (1.0, 0), 10)]: DT += [(t, c[0] + g.normal(0, .22), c[1] + g.normal(0, .2), g.normal(0, .5), g.uniform(.1, .28)) for _ in range(k)]
DN = len(DT); dme = bpy.data.meshes.new("dust"); dme.from_pydata([(0, 0, -5)] * (4 * DN), [], [(4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3) for i in range(DN)]); duv = dme.uv_layers.new(name="uv"); duv.data.foreach_set("uv", np.tile([0, 0, 1, 0, 1, 1, 0, 1], DN).astype(np.float32)); dme.attributes.new("a", "FLOAT", "POINT")
def dust_mat():
    m = bpy.data.materials.new("dust"); m.surface_render_method = "BLENDED"; N, L, b = nodes(m); b.inputs["Base Color"].default_value = (.55, .50, .43, 1); b.inputs["Roughness"].default_value = 1; b.inputs["Specular IOR Level"].default_value = 0; uv = N.new("ShaderNodeUVMap"); v = N.new("ShaderNodeVectorMath"); v.operation = "DISTANCE"; L.new(uv.outputs[0], v.inputs[0]); v.inputs[1].default_value = (.5, .5, 0)
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "a"; L.new(mth(N, L, "MULTIPLY", mth(N, L, "MULTIPLY", ramp(N, L, v.outputs["Value"], .5, .1), ramp(N, L, noise(N, L, objco(N), 9, 4), .3, .7)), at.outputs["Fac"]), b.inputs["Alpha"]); return m
dme.materials.append(dust_mat()); DU = link(bpy.data.objects.new("dust", dme)); DU.visible_shadow = False
def dust(W, M_):
    V = np.zeros((DN, 4, 3)); A = np.zeros((DN, 4)); X_, Y_ = np.array(M_.col[0][:3]), np.array(M_.col[1][:3])
    for i, (t, x, y, vx, s) in enumerate(DT):
        u = W - t
        if not 0 < u < 1.6: V[i] = (0, 0, -5); continue
        c = np.array((x + vx * (1 - math.exp(-u * 2.5)) * .4, y, .05 + s * .35 + .10 * u)); z = s * (.45 + .9 * (1 - math.exp(-u * 3))); A[i] = .26 * s01(u / .08) * (1 - s01(u / 1.6))
        for j, (a, b) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))): V[i, j] = c + (X_ * a + Y_ * b) * z
    dme.vertices.foreach_set("co", V.astype(np.float32).ravel()); dme.attributes["a"].data.foreach_set("value", A.astype(np.float32).ravel()); dme.update()

# ============================================================ 光、天空
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(WN.new("ShaderNodeTexCoord").outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); WL.new(mth(WN, WL, "ADD", mth(WN, WL, "MULTIPLY", sp.outputs[2], .5), .5), cr.inputs[0]); E_ = cr.color_ramp.elements; E_[0].position = 0; E_[0].color = (.20, .18, .15, 1); E_[1].position = 1; E_[1].color = (.20, .40, .78, 1)
for p_, c in ((.49, (.22, .20, .16)), (.505, (.10, .13, .06)), (.56, (.14, .18, .08)), (.60, (.85, .84, .78)), (.72, (.50, .68, .92))): e = E_.new(p_); e.color = (*c, 1)
WL.new(cr.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = P.get("world", .60)
s = bpy.data.lights.new("sun", "SUN"); s.energy = P.get("sun", 6.4); s.angle = math.radians(2.6); s.color = (1, .80, .56); link(bpy.data.objects.new("sun", s)).rotation_euler = Vector((.74, .50, -.58)).to_track_quat("-Z", "Y").to_euler()
l = bpy.data.lights.new("fill", "AREA"); l.size = 2.5; l.energy = 24; l.color = (.80, .90, 1); l.use_shadow = False; o = link(bpy.data.objects.new("fill", l)); o.location = (2.6, -4.2, 2.2); o.rotation_euler = (Vector((0, 0, .5)) - o.location).to_track_quat("-Z", "Y").to_euler()
gob = leafcloud("gobo", [((-3.6 + q * .55, -2.6 + (q * 7 % 5) * .5, 3.0 + (q % 3) * .3), .42, (1, 1, .5)) for q in range(9)], 420, .075, 7); gob.visible_camera = False; gob.visible_glossy = False     # 鏡頭看不到的樹枝，只投影子
l = bpy.data.lights.new("rim", "AREA"); l.size = 1.6; l.energy = 70; l.color = (1, .90, .74); o = link(bpy.data.objects.new("rim", l)); o.location = (-1.6, 2.6, 2.3); o.rotation_euler = (Vector((0, 0, .7)) - o.location).to_track_quat("-Z", "Y").to_euler()
IN = bpy.data.lights.new("inner", "POINT"); IN.energy = P.get("inner", 1.1); IN.color = (1, .93, .84); IN.shadow_soft_size = .08; IN.use_shadow = False; INO = link(bpy.data.objects.new("inner", IN)); INO.parent = EMP["tub"]; INO.location = (-.05, -.16, .10)

# ============================================================ 鏡頭：(px, py, pz, 看 x, y, z, 焦長)
cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))); sc.camera = cam; cam.rotation_mode = "QUATERNION"; cam.data.sensor_fit = "HORIZONTAL"; cam.data.sensor_width = 36; cam.data.clip_start, cam.data.clip_end = .1, 80
WIDE = (1.0, -3.95, 1.25, -.075, -.42, .56, 120)
CK = [(0, WIDE), (.5, (.95, -3.3, 1.18, .0, -.36, .57, 120)), (1.5, (.34, -1.95, .92, .0, -.25, .50, 76)), (3.2, (.18, -1.75, .80, .0, -.25, .49, 72)), (4.05, (.20, -2.15, .46, .0, -.1, .475, 84)), (5.1, (.24, -2.15, .46, .0, -.1, .475, 85)),
      (6.4, (1.05, -2.9, 1.02, -.05, -.25, .47, 97)), (8.3, (1.45, -3.0, 1.0, -.08, -.35, .44, 94)), (9.5, (1.45, -3.0, 1.05, .08, .0, .52, 104)), (10.7, (1.45, -3.3, 1.05, .17, .0, .50, 85)), (12.0, (1.10, -3.4, 1.0, .50, .05, .45, 92)), (12.7, (.90, -3.0, .80, .86, .08, .37, 102)),
      (13.3, (.75, -2.5, .78, 1.33, .58, .36, 104)), (14.1, (1.15, -1.5, .78, 2.22, 1.62, .32, 102)), (15.0, (2.1, -.5, .80, 3.33, 2.64, .29, 106)), (16.1, (4.25, .05, .80, 3.88, 2.94, .20, 122)), (17.05, (4.65, .15, .76, 3.91, 2.97, .19, 128)), (17.75, (3.3, -3.0, 1.1, 1.7, 1.2, .45, 84)), (18.35, (1.8, -3.7, 1.2, .1, -.1, .54, 100)), (UEND, WIDE)]
SHK = np.convolve(np.abs(np.gradient(np.gradient(SX[:, 0, 2]))), np.ones(12) / 12, "same"); SHK = SHK / SHK.max()
def camera(U, W):
    v = pchip(CK, U); p, t = Vector(v[:3]), Vector(v[3:6]); q = (.0045 * s01((W - 4.4) / 2) + .008 * samp(SHK, W)) * (1 - s01((W - 9.6) / .8)) * (U < UR) * (t - p).length / 4
    if U > UR: t = t.lerp(Vector(samp(SX[:, NM.index('tub')], W)), s01((U - UR) / .15) * (1 - s01((U - 17.9) / .5)))      # 倒帶時跟著外筒飛回機殼
    t = t + Vector((math.sin(U * 41) + .5 * math.sin(U * 67 + 1), 0, math.sin(U * 47 + 2) + .5 * math.sin(U * 73))) * q; return p, (t - p).to_track_quat("-Z", "Y"), float(v[6]), t
HP = Vector((-.234, -.312, AX))                               # 門：W 1.0 前開著，繞左邊鉸鏈甩上
def door_open(W): return math.radians(118) * (1 - s01((W - .52) / .46)) if W < 1 else 0
def spring_at(n, W):
    o, a, b, L0 = SPR[n]; pf, qf = xf("frame", W); top = pf + qf @ b; pt, qt = xf("tub", W); bot = pt + qt @ a; t0 = EVT.get(n, 99)
    if W > t0:                                                # 脫鉤：掛在機殼上晃；阻尼腳倒在底盤
        u = W - t0; p0, q0 = xf("tub", t0); pf0, qf0 = xf("frame", t0); d0 = ((p0 + q0 @ a) - (pf0 + qf0 @ b)).normalized(); dn = Vector((0, 0, -1)); sx = math.copysign(1, b.x)
        if n.startswith("spring"): bot = top + (dn + Vector((.55 * sx, -.15, 0)) * math.exp(-u * .9) * math.sin(u * 9.5) + (d0 - dn) * math.exp(-u * 12)).normalized() * L0 * .93
        else: k = s01(u / .3); bot = top + (qf @ Vector((-sx * k, .12, 1 - .93 * k))).normalized() * L0
    d = top - bot; return bot, Vector((0, 0, 1)).rotation_difference(d), Vector((1, 1, d.length))

# ============================================================ 烤關鍵格：每秒影片 120 格
SUB = 5; KN_ = (OUT_END - 1) * SUB + 1; FR = 1 + np.arange(KN_) / SUB
def bake(o, rows, paths):
    o.animation_data_create(); act = bpy.data.actions.new(o.name + "_a"); o.animation_data.action = act; c = 0
    for path, n in paths:
        for i in range(n):
            f = act.fcurve_ensure_for_datablock(o, path, index=i) if hasattr(act, "fcurve_ensure_for_datablock") else act.fcurves.new(path, index=i)
            f.keyframe_points.add(len(rows)); f.keyframe_points.foreach_set("co", np.stack([FR, rows[:, c]], 1).astype(np.float32).ravel()); f.keyframe_points.foreach_set("interpolation", [1] * len(rows)); f.update(); c += 1
def fixq(R, c=3):
    s = np.cumprod(np.concatenate([[1.], np.where((R[1:, c:c + 4] * R[:-1, c:c + 4]).sum(1) < 0, -1., 1.)])); R[:, c:c + 4] *= s[:, None]; return R
t_ = time.time(); US = (FR - 1) / FPS; WSU = np.array([wm(u) for u in US]); TR = {n: np.zeros((KN_, 7)) for n in NM}; ST = {n: np.zeros((KN_, 10)) for n in SPR}; CT = np.zeros((KN_, 7)); LN = np.zeros((KN_, 2)); SC_ = np.zeros((len(SCR), KN_, 10)); BV = np.zeros((KN_, len(BENDS)))
for k, (U, W) in enumerate(zip(US, WSU)):
    for n in NM:
        p, q = xf(n, W)
        if n == "door" and W < 1: pf, qf = xf("front", W); rq = Quaternion((0, 0, 1), -door_open(W)); q = qf @ rq; p = pf + qf @ (HP - CEN["front"] + rq @ (CEN["door"] - HP))
        if n == 'brick' and W < .30: q = q @ Quaternion((1, 0, 0), math.radians(58) * (1 - s01(W / .30))) @ Quaternion((0, 0, 1), math.radians(-24) * (1 - s01(W / .30)))      # 飛行中的姿態（外觀）
        TR[n][k] = (*p, *q)
    for n in SPR: b_, q, s_ = spring_at(n, W); ST[n][k] = (*b_, *q, *s_)
    p, q, l_, t = camera(U, W); CT[k] = (*p, *q); LN[k] = (l_, (t - p).length)
    for j, (o, d) in enumerate(SCR): a, q, on = screw_at(d, W); SC_[j, k] = (*a, *q, *((max(1e-4, 1.7 * SIZE.get(o.name, 1.) * s01(((a - p).length - 1.5) / .9)),) * 3 if on else (1e-4,) * 3))
    BV[k] = [s01((W - t0) / .12) for kb, t0 in BENDS]
PQ = [("location", 3), ("rotation_quaternion", 4)]
for n in NM: bake(EMP[n], fixq(TR[n]), PQ)
for n in SPR: bake(SPR[n][0], fixq(ST[n]), PQ + [("scale", 3)])
bake(cam, fixq(CT), PQ)
for j, (o, d) in enumerate(SCR): bake(o, fixq(SC_[j]), PQ + [("scale", 3)])
near_ = min((float(np.linalg.norm(TR[n][k, :3] - CT[k, :3])), n, round(US[k], 2)) for n in NM for k in range(0, KN_, 5)); print("BAKE", round(time.time() - t_, 1), "離鏡頭最近", near_)
def wipe_z(U): return lerp(.95, -.02, s01((U - 3.35) / .85)) if U < 5 else lerp(-.02, .95, s01((U - 5.15) / .75))
def goto(fr):
    fr = min(max(float(fr), 1), OUT_END); f = int(fr + 1e-6); sc.frame_set(f, subframe=min(.9999, max(0, fr - f))); U = (fr - 1) / FPS; W = wm(U); k = min(KN_ - 1, int(round((fr - 1) * SUB))); rpm = float(samp(RPM, W))
    digits(f"{int(round(max(0, rpm))):4d}" if W < EVT["panel0"] else "    "); cam.data.lens = LN[k, 0]; cam.data.dof.use_dof = True; cam.data.dof.focus_distance = LN[k, 1] - .12; cam.data.dof.aperture_fstop = P.get("fstop", 2.2)
    for v in WIPE: v.outputs[0].default_value = wipe_z(U) if 3.3 < U < 5.9 else 9
    for j, (kb, t0) in enumerate(BENDS): kb.value = BV[k, j]
    for o, t0 in MK: o.hide_render = W < t0
    sc.render.motion_blur_shutter = P.get('shutter', .13) * (.35 if U > UR else 1)
    BELT.hide_render = W > 7.0; dust(W, cam.matrix_world.to_3x3()); return round(U, 2), round(W, 2), round(rpm)
# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try: r.engine = eng; break
    except TypeError: pass
for a_, v_ in (("taa_render_samples", P.get("samples", 24)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", 2)):
    try: setattr(sc.eevee, a_, v_)
    except Exception as ex: print("eevee", a_, ex)
r.resolution_x, r.resolution_y, r.resolution_percentage = P.get("w", 1080), P.get("h", 1920), P.get("pct", 100)
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - High Contrast"); sc.view_settings.exposure = P.get("exposure", .28); r.use_motion_blur = bool(P.get("blur", True)); r.motion_blur_shutter = P.get("shutter", .13)
for o in (sc.eevee, r):
    try: o.motion_blur_steps = P.get("steps", 1)
    except Exception: pass
ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng; ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = ng.nodes.new("CompositorNodeRLayers"); hs_ = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput"); hs_.inputs["Saturation"].default_value = P.get("sat", 1.14)
for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.6), ("Strength", .16), ("Size", .5)): gl.inputs[k_].default_value = v_
ng.links.new(rl.outputs["Image"], hs_.inputs["Image"]); ng.links.new(hs_.outputs[0], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], go_.inputs[0]); r.use_compositing = True
sc.frame_start, sc.frame_end = 1, OUT_END; r.image_settings.file_format = "PNG"; bpy.app.driver_namespace["goto"] = goto; goto(1); print("BUILD sec", round(time.time() - T00, 1))
if P.get("anim"):
    import _smooth
    F0, F1 = P.get("frames", [1, OUT_END])
    for i, t in _smooth.out_times(F0, F1, FPS, P.get("out_fps", FPS)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path): continue
        goto(t); r.filepath = path; bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [1]):
        q = goto(float(fr)); t2 = time.time(); r.filepath = os.path.join(OUT, f"prev_{float(fr):06.1f}.png"); bpy.ops.render.render(write_still=True); print("RENDER", fr, q, round(time.time() - t2, 2), flush=True)
print("DONE")
