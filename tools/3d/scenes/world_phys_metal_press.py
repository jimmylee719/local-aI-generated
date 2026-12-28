"""同一股油壓推五根一樣的推桿，壓五種金屬：鋁、銅、黃銅、不鏽鋼、碳化鎢，誰不肯扁（Wrecktonic，2026-12-28）。
- **只差材質**：五塊料都是 Ø36×54 mm；五根推桿接同一條油路（帕斯卡原理），任何時刻受力都一樣。
- **整支只有一個量：每根推桿的噸數 F**。高度由 F = K·ε^n·A·Q(x) 反解；ε = ln(H0/h)、A = V/h（體積不變）、
  Q = 2(eˣ−x−1)/x²、x = 2μR/h 是切片法積分出來的摩擦修正（μ = 0.10）。K、n 用維基 Strain hardening exponent 的表。
- 碳化鎢不會塑性變形：只縮 σH/E；到抗壓強度 2.7 GPa（維基）＝280 公噸就碎。碎片初速用彈性能 σ²/2E 換成動能的上限再打折。
- 側面刻 5 mm 方格：格子的 UV 是壓之前的座標，所以會跟著材料一起變扁變寬，看得出金屬往哪流。
- 468 格：五根同時碰到 → 鋁和銅 → 黃銅和不鏽鋼 → 碳化鎢撐到碎 → 推桿抬起看結果 → 倒帶接回第 1 格。
用法：Blender -b --factory-startup -noaudio -P world_phys_metal_press.py -- params.json outdir
"""
import bpy, bmesh, math, random, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, Quaternion

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
FPS = 24; sc.render.fps = FPS
OUT_END = 468; UEND = (OUT_END - 1) / FPS
T00 = time.time()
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

# ============================================================ 物理（mm、N、MPa；畫面 1 單位 = 100 mm）
H0, D0, MU, TON = 54.0, 36.0, .10, 9806.65
VOL = math.pi * D0 ** 2 / 4 * H0
NAMES = ["ALUMINUM", "COPPER", "BRASS", "STEEL", "CARBIDE"]
KN = [(180, .20), (325, .54), (900, .49), (1275, .45)]
WC_S, WC_E = 2700.0, 620e3
FB = WC_S * math.pi * D0 ** 2 / 4 / TON                      # 碎掉的噸數
def load_t(h, K, n):
    e = math.log(H0 / h); A = VOL / h; x = 2 * MU * math.sqrt(A / math.pi) / h
    return K * e ** n * A * 2 * (math.exp(x) - x - 1) / (x * x) / TON
FG = np.linspace(0, 360, 721); HT = []
for K, n in KN:
    row = []
    for f in FG:
        a, b = 2.0, H0 - 1e-9
        for _ in range(50):
            m = (a + b) / 2
            if load_t(m, K, n) > f: a = m
            else: b = m
        row.append(b)
    HT.append(np.array(row))
def height(i, f): return float(np.interp(f, FG, HT[i])) if i < 4 else H0 * (1 - f * TON / (math.pi * D0 ** 2 / 4) / WC_E)
STATS = dict(billet_mm=[D0, H0], break_t=round(FB, 1), final_mm=[round(height(i, FB), 1) for i in range(4)], final_dia_mm=[round(math.sqrt(4 * VOL / math.pi / height(i, FB)), 0) for i in range(4)],
             carbide_shrink_mm=round(H0 - height(4, FB), 2), at={str(f): [round(height(i, f), 1) for i in range(5)] for f in (25, 50, 100, 150, 200, 250)},
             shard_v_max=round(math.sqrt(2 * (WC_S * 1e6) ** 2 / 2 / (WC_E * 1e6) / 15600), 1))
# 主時間 W（倒帶就是 W 倒著走）
UB, UR = 10.9, 16.95                                          # 碎掉、開始倒帶
FK = [(0, 0), (.42, 0), (1.0, 9), (1.7, 18), (2.4, 25), (3.6, 50), (5.2, 96), (5.8, 110), (7.2, 172), (8.6, 234), (9.3, 250), (10.3, 273), (UB, FB), (UB + .25, 32), (UB + .8, 0), (99, 0)]
def force(W): return float(pchip(FK, W)[0])
def fmax(W): return force(W) if W < UB else FB
GAP = [(0, 17), (.42, 0), (99, 0)]
LIFT = [(0, 0), (13.35, 0), (14.6, 128), (99, 128)]
def wm(U):
    if U <= UR: return U
    k = (U - UR) / (UEND - UR); return UR * (1 - (.80 * k * k * (3 - 2 * k) + .20 * k))
STATS["force_at_U"] = {str(u): round(force(u)) for u in (1.7, 2.4, 5.2, 5.8, 8.6, 9.3, 10.3)}
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("sim_only"): print("DONE"); sys.exit(0)

# ============================================================ 小工具
U1 = .01                                                      # mm → 單位
def hexc(h): h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))
def link(o): sc.collection.objects.link(o); return o
def obj(name, bm, mats, smooth=True, ang=35):
    me = bpy.data.meshes.new(name); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
    for x in (mats if isinstance(mats, (list, tuple)) else [mats]): me.materials.append(x)
    if smooth: me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(ang))
    return link(bpy.data.objects.new(name, me))
def box(bm, lo, hi, bev=0., seg=2, mi=0):
    vs = bmesh.ops.create_cube(bm, size=1)["verts"]; lo, hi = Vector(lo), Vector(hi)
    for v in vs: v.co = Vector([lerp(lo[i], hi[i], v.co[i] + .5) for i in range(3)])
    fs = {f for v in vs for f in v.link_faces}
    if bev:
        r = bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=bev, segments=seg, affect="EDGES", profile=.5); fs |= set(r["faces"]) | {f for v in r["verts"] for f in v.link_faces}
    for f in fs:
        if f.is_valid: f.material_index = mi
def lathe(bm, prof, c=(0, 0, 0), seg=64, mi=0, axis="Z"):
    """prof＝[(r, z)]，r=0 收成一點。"""
    q = {"Z": Matrix.Identity(3), "Y": Matrix.Rotation(math.pi / 2, 3, "X"), "X": Matrix.Rotation(math.pi / 2, 3, "Y")}[axis]; c = Vector(c); pr = None
    for r, z in prof:
        ring = [bm.verts.new(c + q @ Vector((0, 0, z)))] if r < 1e-6 else [bm.verts.new(c + q @ Vector((r * math.cos(6.2831853 * k / seg), r * math.sin(6.2831853 * k / seg), z))) for k in range(seg)]
        if pr:
            for k in range(seg):
                a = [pr[k % len(pr)], pr[(k + 1) % len(pr)], ring[(k + 1) % len(ring)], ring[k % len(ring)]]
                f = bm.faces.new(list(dict.fromkeys(a))); f.material_index = mi
        pr = ring
def disc(r, z0, z1, ch):                                     # 倒角圓柱輪廓
    return [(0, z0), (r - ch, z0), (r - ch * .3, z0 + ch * .3), (r, z0 + ch), (r, z1 - ch), (r - ch * .3, z1 - ch * .3), (r - ch, z1), (0, z1)]
def hexbolt(bm, c, r, h, mi=0, axis="Z", rot=0.):
    q = {"Z": Matrix.Identity(3), "Y": Matrix.Rotation(math.pi / 2, 3, "X")}[axis]; c = Vector(c)
    lathe(bm, [(0, 0), (r * 1.45, 0), (r * 1.45, h * .16), (r * 1.38, h * .22), (0, h * .22)], c, 24, mi, axis)
    rs = [(r, h * .2), (r, h * .86), (r * .84, h)]; pr = None
    for rr, z in rs:
        ring = [bm.verts.new(c + q @ Vector((rr * math.cos(rot + k * math.pi / 3), rr * math.sin(rot + k * math.pi / 3), z))) for k in range(6)]
        if pr:
            for k in range(6): bm.faces.new((pr[k], pr[(k + 1) % 6], ring[(k + 1) % 6], ring[k])).material_index = mi
        pr = ring
    bm.faces.new(pr).material_index = mi
def pipe(bm, pts, r, mi=0, seg=20, bend=.12):
    """直管＋圓角彎頭。"""
    pts = [Vector(p) for p in pts]; path = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u, v = (a - b).normalized(), (c - b).normalized(); k = min(bend, (a - b).length / 2, (c - b).length / 2)
        for j in range(9): t = j / 8; path.append((b + u * k) * (1 - t) ** 2 + b * 2 * t * (1 - t) + (b + v * k) * t * t)
    path.append(pts[-1]); pr = None; n = None
    for i, p in enumerate(path):
        d = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        n = (n - d * n.dot(d)).normalized() if n else d.orthogonal().normalized(); b_ = d.cross(n)
        ring = [bm.verts.new(p + (n * math.cos(6.2831853 * k / seg) + b_ * math.sin(6.2831853 * k / seg)) * r) for k in range(seg)]
        if pr:
            for k in range(seg): bm.faces.new((pr[k], pr[(k + 1) % seg], ring[(k + 1) % seg], ring[k])).material_index = mi
        pr = ring

# ============================================================ 材質
def flat(name, col, rough=.5, metal=0., emit=0., coat=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal; b.inputs["Coat Weight"].default_value = coat
    if emit: b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
    return m
def metal(name, col, rough, axis=2, k=.5, dirt=.12):
    """拋光／車削金屬：細而直的加工紋＋很淡的大塊油污；不用 paint()，粗糙度雜訊在鏡面上會變花斑。axis＝紋路繞哪根軸（2＝一圈圈，None＝軸向拉絲）。"""
    m = bpy.data.materials.new(name); m.use_nodes = True; N, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N if n.type == "BSDF_PRINCIPLED"); b.inputs["Metallic"].default_value = 1
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (.4, .4, 60) if axis == 2 else (45, 45, .6); L.new(tc.outputs["Object"], mp.inputs[0])
    n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1; n.inputs["Detail"].default_value = 3; L.new(mp.outputs[0], n.inputs["Vector"]); n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 1.6; n2.inputs["Detail"].default_value = 5; L.new(tc.outputs["Object"], n2.inputs["Vector"])
    def mr(f, a, z, lo, hi): r_ = N.new("ShaderNodeMapRange"); L.new(f, r_.inputs["Value"]); [setattr(r_.inputs[q], "default_value", v) for q, v in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi))]; return r_.outputs[0]
    ad = N.new("ShaderNodeMath"); ad.operation = "ADD"; L.new(mr(n.outputs["Fac"], .3, .7, rough * (1 - k * .5), rough * (1 + k * .5)), ad.inputs[0]); L.new(mr(n2.outputs["Fac"], .5, .75, 0, dirt), ad.inputs[1]); L.new(ad.outputs[0], b.inputs["Roughness"])
    x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; L.new(mr(n2.outputs["Fac"], .5, .78, 0, .5), x.inputs[0]); S = [q for q in x.inputs if q.type == "RGBA"]; S[0].default_value = (*col, 1); S[1].default_value = (*[c * .55 for c in col], 1); L.new(next(q for q in x.outputs if q.type == "RGBA"), b.inputs["Base Color"])
    return m
STEELW = _craft.paint("bare_edge", hexc("#b9bec2"), .34, 1., grime=.2, scale=9)
TEAL = _craft.paint("press_paint", hexc(P.get("paint", "#1c6a70")), .36, 0., coat=.25, worn=(hexc("#8a9094"), .03), grime=.35, scale=2.2, micro=.05)
CAST = _craft.paint("cast", hexc("#33393d"), .55, .55, grime=.4, scale=3, micro=.2)
DARK = _craft.paint("black_oxide", hexc("#202326"), .42, .8, grime=.3, scale=6, micro=.06)
CHROME = metal("chrome", hexc("#d5dade"), .13, None, .3, .05)
TOOL = metal("tool_steel", hexc("#6c747b"), .34, 2, .5, .10)
PIPEM = metal("pipe", hexc("#b4babe"), .24, None, .3, .12)
YEL = _craft.paint("yellow", hexc("#f2b01c"), .45, 0., grime=.3, scale=3, micro=.05)
BLK, WHT, RED = flat("blk", (.012, .013, .014), .5), flat("wht", (.80, .79, .75), .5), flat("red", hexc("#d8241c"), .4)
def ring_scratch(m, k=.10, f=220):                            # 車床紋：一圈一圈（用離軸半徑），畫在工具端面和料的頂面
    N, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N if n.type == "BSDF_PRINCIPLED"); tc = N.new("ShaderNodeTexCoord"); s = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], s.inputs[0])
    c = N.new("ShaderNodeCombineXYZ"); L.new(s.outputs[0], c.inputs[0]); L.new(s.outputs[1], c.inputs[1]); ln = N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L.new(c.outputs[0], ln.inputs[0])
    w = N.new("ShaderNodeTexNoise"); w.noise_dimensions = "1D"; w.inputs["Scale"].default_value = f; w.inputs["Detail"].default_value = 2; L.new(ln.outputs["Value"], w.inputs["W"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = k; bp.inputs["Distance"].default_value = .004; L.new(w.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"]); return m
ring_scratch(TOOL, .12)
def billet_mat(name, c1, c2, rough, grid):
    """側面方格跟著 UV（壓之前的 mm 座標）走；頂底面是同心刀紋。屬性 cap＝1 表示端面。"""
    m = bpy.data.materials.new(name); m.use_nodes = True; N, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N if n.type == "BSDF_PRINCIPLED"); b.inputs["Metallic"].default_value = 1
    def mt(op, a, b_=0., cl=False):
        x = N.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
        for i, v in enumerate((a, b_)): (L.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
        return x.outputs[0]
    def mix(f, A, B):
        x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; L.new(f, x.inputs[0]); S = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S, (A, B)): (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    uv = N.new("ShaderNodeUVMap"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs[0], sp.inputs[0]); X, Y = sp.outputs[0], sp.outputs[1]
    cap = N.new("ShaderNodeAttribute"); cap.attribute_name = "cap"; side = mt("SUBTRACT", 1., cap.outputs["Fac"])
    ln = lambda c, p, w: mt("LESS_THAN", mt("ABSOLUTE", mt("SUBTRACT", mt("FRACT", mt("ADD", mt("DIVIDE", c, p), .5)), .5)), w / p)
    PX = math.pi * D0 / 24
    g = mt("MULTIPLY", mt("MAXIMUM", ln(X, PX, .22), ln(Y, 5., .22)), side)
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = .16; nz.inputs["Detail"].default_value = 7; L.new(uv.outputs[0], nz.inputs["Vector"])
    base = mix(mt("MULTIPLY", mt("SUBTRACT", nz.outputs["Fac"], .38), 3.2, True), c1, c2); L.new(mix(g, base, grid), b.inputs["Base Color"])
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (.02, 3.2, 1); L.new(uv.outputs[0], mp.inputs[0]); n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 1.; n2.inputs["Detail"].default_value = 4; L.new(mp.outputs[0], n2.inputs["Vector"])
    L.new(mt("ADD", mt("MULTIPLY", n2.outputs["Fac"], .16), rough - .08), b.inputs["Roughness"])
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .16; bp.inputs["Distance"].default_value = .004; L.new(n2.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"]); return m
BM_ = [billet_mat("al", hexc("#e4e8eb"), hexc("#cdd3d8"), .40, hexc("#454b52")), billet_mat("cu", hexc("#e58a5c"), hexc("#c9673c"), .22, hexc("#4a1d10")),
       billet_mat("br", hexc("#ecc75c"), hexc("#cf9f36"), .22, hexc("#4e380e")), billet_mat("ss", hexc("#a4b0bd"), hexc("#8a97a5"), .26, hexc("#23272b")), billet_mat("wc", hexc("#33363b"), hexc("#26292d"), .30, hexc("#b5bac0"))]
WCIN = _craft.paint("wc_break", hexc("#666c73"), .45, .8, grime=.35, scale=22, micro=.6)

# ============================================================ 機台（z=0 是砧面，x 每 130 mm 一根推桿，前面是 -y）
SP = 1.30; XS = [SP * (i - 2) for i in range(5)]
bm = bmesh.new(); box(bm, (-3.95, -.86, -2.6), (3.95, 1.25, -1.105)); box(bm, (-3.75, -.72, -5.0), (3.75, 1.15, -2.5)); box(bm, (-3.95, -.95, -5.1), (3.95, 1.35, -4.7)); o = obj("bed", bm, TEAL); _craft.finish(o, .06, STEELW, 3)
bm = bmesh.new(); box(bm, (-3.95, -.74, -1.10), (3.95, 1.15, -.24)); o = obj("bolster", bm, CAST); _craft.finish(o, .03, STEELW, 2)
bm = bmesh.new()
for x in (-3.25, -1.95, -.65, .65, 1.95, 3.25): box(bm, (x - .03, -.743, -1.04), (x + .03, 1.0, -.236))
obj("tslots", bm, BLK)
bm = bmesh.new(); box(bm, (-3.95, -.80, 2.95), (3.95, 1.25, 4.15)); o = obj("crosshead", bm, TEAL); _craft.finish(o, .07, STEELW, 3)
bm = bmesh.new()
for sx in (-1, 1):                                            # 立柱、螺帽
    for y in (.40,): lathe(bm, disc(.33, -.3, 3.0, .02), (sx * 3.52, y, 0), 48)
obj("columns", bm, CHROME)
bm = bmesh.new()
for sx in (-1, 1):
    for y in (.40,):
        lathe(bm, disc(.46, -.236, -.04, .03), (sx * 3.52, y, 0), 48); lathe(bm, disc(.46, 2.74, 2.945, .03), (sx * 3.52, y, 0), 48)
        for k in range(8): a = k * math.pi / 4 + .2; hexbolt(bm, (sx * 3.52 + .395 * math.cos(a), y + .395 * math.sin(a), -.04), .035, .045)
        lathe(bm, disc(.42, 4.15, 4.42, .04), (sx * 3.52, y, 0), 6); lathe(bm, disc(.28, 4.4, 4.58, .03), (sx * 3.52, y, 0), 32)
obj("collars", bm, DARK)
bm = bmesh.new(); bd = bmesh.new()
for x in (-2.45, 0, 2.45):
    box(bm, (x - 1.08, -.775, -4.5), (x + 1.08, -.70, -2.85), .05, 3)
    for k in range(9): box(bd, (x - .70, -.80, -4.25 + k * .085), (x + .70, -.77, -4.215 + k * .085), .01, 1)
    box(bd, (x + .62, -.86, -3.35), (x + .70, -.775, -3.05), .02, 2)
    for sx in (-1, 1): [hexbolt(bd, (x + sx * .96, -.775, z), .035, .04, axis="Y") for z in (-4.38, -2.97)]
o = obj("doors", bm, TEAL); _craft.finish(o, .012, STEELW, 2); obj("doorbits", bd, DARK)
bm = bmesh.new(); [hexbolt(bm, (x, -.86, z), .045, .05, axis="Y") for x in np.linspace(-3.7, 3.7, 12) for z in (-1.28, -2.42)]; [hexbolt(bm, (x, -.80, z), .045, .05, axis="Y") for x in np.linspace(-3.7, 3.7, 12) for z in (3.08, 4.02)]; obj("bodybolts", bm, STEELW)
# 砧座：硬化工具鋼圓座；壓力機缸蓋
for i, x in enumerate(XS):
    bm = bmesh.new(); lathe(bm, disc(.60, -.236, -.14, .015), seg=96); o = obj(f"abase{i}", bm, DARK); o.location = (x, 0, 0)
    bm = bmesh.new(); lathe(bm, disc(.565, -.138, 0, .018), seg=96); o = obj(f"anvil{i}", bm, TOOL); o.location = (x, 0, 0)
bm = bmesh.new(); bz = bmesh.new()
for x in XS:
    lathe(bm, [(.34, 3.), (.57, 3.), (.595, 2.975), (.595, 2.79), (.575, 2.77), (.42, 2.77), (.40, 2.7), (.34, 2.68)], (x, 0, 0), 72)
    for k in range(10): a = (k + .5) * math.pi / 5; hexbolt(bz, (x + .52 * math.cos(a), .52 * math.sin(a), 2.765), .042, -.055)
obj("glands", bm, CAST); obj("gbolts", bz, STEELW)
bm = bmesh.new(); [lathe(bm, [(.305, 2.74), (.36, 2.74), (.36, 2.655), (.345, 2.64), (.305, 2.64)], (x, 0, 0), 64) for x in XS]; obj("seals", bm, BLK)
RAM = []
for i, x in enumerate(XS):                                    # 推桿（原點在壓頭底面）
    e = link(bpy.data.objects.new(f"ram{i}", None)); bm = bmesh.new(); lathe(bm, [(.30, .50), (.30, 2.70), (0, 2.70)], seg=72); o = obj(f"rod{i}", bm, CHROME); o.parent = e
    bm = bmesh.new(); lathe(bm, disc(.40, .135, .56, .025), seg=72)
    for k in range(6): a = k * math.pi / 3; hexbolt(bm, (.345 * math.cos(a), .345 * math.sin(a), .56), .026, .04)
    o = obj(f"holder{i}", bm, DARK); o.parent = e
    bm = bmesh.new(); lathe(bm, disc(.565, 0, .14, .020), seg=96); o = obj(f"die{i}", bm, TOOL); o.parent = e; RAM.append(e)
# 油路：一條主管分五支（同一股油）
bm = bmesh.new(); fb = bmesh.new(); ZM = 4.90
pipe(bm, [(-3.35, .1, ZM), (3.35, .1, ZM)], .17, seg=32)
for x in XS:
    pipe(bm, [(x, .1, ZM), (x, .1, 4.1)], .105, seg=28); lathe(fb, disc(.24, 4.15, 4.25, .02), (x, .1, 0), 40); lathe(fb, disc(.155, 4.45, 4.59, .015), (x, .1, 0), 6)
    lathe(fb, disc(.22, -.14, .14, .03), (x, .1, ZM), 40, axis="X")
    for k in range(6): a = k * math.pi / 3 + .3; hexbolt(fb, (x + .19 * math.cos(a), .1 + .19 * math.sin(a), 4.25), .03, .045)
for sx in (-1, 1): lathe(fb, disc(.23, -.1, .1, .03), (sx * 3.35, .1, ZM), 40, axis="X")
pipe(bm, [(3.3, .1, ZM), (3.72, .1, ZM), (3.72, .1, 6.6)], .17, seg=32, bend=.3)
obj("pipes", bm, PIPEM); obj("fittings", fb, DARK)
# 大壓力表
GC = Vector((0, -.86, 3.55)); GR = 1.02
bm = bmesh.new(); lathe(bm, [(GR - .10, .02), (GR - .10, .10), (GR - .02, .14), (GR + .05, .10), (GR + .07, 0), (GR + .07, -.30), (GR, -.36), (0, -.36)], GC, 96, 0, "Y"); obj("gauge_case", bm, DARK)
bm = bmesh.new(); lathe(bm, [(0, -.0), (GR - .09, 0)], GC, 96, 0, "Y"); obj("dial", bm, flat("dialw", (.86, .85, .80), .45))
def gang(t): return math.radians(225 - 270 * t / 400)
def ringseg(bm, a0, a1, r0, r1, y, mi, n=1):
    for j in range(n):
        a, b = lerp(a0, a1, j / n), lerp(a0, a1, (j + 1) / n)
        bm.faces.new([bm.verts.new((GC.x + r * math.cos(t), GC.y - y, GC.z + r * math.sin(t))) for r, t in ((r0, a), (r1, a), (r1, b), (r0, b))]).material_index = mi
bm = bmesh.new()
for t in range(0, 401, 10): a = gang(t); w = .012 if t % 50 else .022; ringseg(bm, a - w, a + w, .74 if t % 50 else .66, .84, .012, 0)
ringseg(bm, gang(FB), gang(400), .855, .905, .012, 1, 14); obj("ticks", bm, [BLK, RED], False)
def text(name, s, size, loc, m, ext=.004, rot=(math.pi / 2, 0, 0)):
    c = bpy.data.curves.new(name, "FONT"); c.body = s; c.size = size; c.align_x = "CENTER"; c.align_y = "CENTER"; c.extrude = ext; c.offset = size * .018; c.materials.append(m)
    o = link(bpy.data.objects.new(name, c)); o.location = loc; o.rotation_euler = rot; return o
for t in range(0, 401, 100): a = gang(t); text(f"gn{t}", str(t), .20, (GC.x + .50 * math.cos(a), GC.y - .014, GC.z + .50 * math.sin(a)), BLK)
text("gunit", "TONS PER RAM", .082, (0, GC.y - .014, GC.z - .63), BLK)
bm = bmesh.new(); bm.faces.new([bm.verts.new(v) for v in ((-.20, 0, -.035), (.78, 0, -.008), (.78, 0, .008), (-.20, 0, .035))]); lathe(bm, disc(.075, -.01, .04, .01), (0, 0, 0), 32, 0, "Y"); NEED = obj("needle", bm, RED, False); NEED.location = GC + Vector((0, -.045, 0))
GE = link(bpy.data.objects.new("gauge", None)); GE.location = GC; GE.scale = (.60,) * 3
for o in list(sc.objects):
    if o.name in ("gauge_case", "dial", "ticks", "gunit", "needle") or o.name.startswith("gn"): o.parent = GE; o.matrix_parent_inverse = Matrix.Translation(-GC)
# 名牌、LED
NAMEM = flat("nameink", (.86, .84, .76), .5)
LEDF = flat("ledbox", (.010, .011, .012), .6)
def led_mat(n, c, e): return flat(n, hexc(c), .5, 0, e)
GRN, AMB = led_mat("led_g", "#35ff7a", P.get("led", 2.6)), led_mat("led_a", "#ffb020", P.get("led", 2.6)); OFFM = flat("ledoff", (.022, .026, .024), .6); LRED = led_mat("led_r", "#ff3a24", 3.0)
bm = bmesh.new(); bn = bmesh.new()
for i, x in enumerate(XS):
    box(bm, (x - .53, -.80, -.72), (x + .53, -.725, -.275), .025, 2)
    for sx in (-1, 1): hexbolt(bn, (x + sx * .585, -.742, -.90), .024, .028, axis="Y")
    b2 = bmesh.new(); box(b2, (-.36, -.475, .19), (.36, -.33, .51), .025, 2); o = obj(f"rambox{i}", b2, LEDF); o.parent = RAM[i]
obj("ledbox", bm, LEDF); obj("ledbolts", bn, STEELW)
for i, x in enumerate(XS): text(f"nm{i}", NAMES[i], .205, (x, -.746, -.905), NAMEM)
text("brandL", "SAME OIL", .40, (-2.15, -.807, 3.55), NAMEM); text("brandR", "SAME PUSH", .40, (2.15, -.807, 3.55), NAMEM)
SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", " ": "", "-": "g"}
def seg_mesh(me, s, sz=1.):                              # 七段字：直接重寫網格
    V, F, MI = [], [], []; w, h, t, adv = .112, .235, .032, .168; n = 3; x0 = -.30; k = -1; dot = 0
    def quad(xa, za, xb, zb, mi):
        i = len(V); V.extend([(xa, 0, za), (xb, 0, za), (xb, 0, zb), (xa, 0, zb)]); F.append((i, i + 1, i + 2, i + 3)); MI.append(mi)
    for ch in s:
        if ch == ".": quad(x0 + k * adv + w + .026, -h / 2 - t / 2, x0 + k * adv + w + .062, -h / 2 + t / 2 + .004, 0); dot = .034; continue
        k += 1; x = x0 + k * adv + dot; g = .006
        for q, r in dict(a=(g + t / 2, h / 2 - t / 2, w - g - t / 2, h / 2 + t / 2), g=(g + t / 2, -t / 2, w - g - t / 2, t / 2), d=(g + t / 2, -h / 2 - t / 2, w - g - t / 2, -h / 2 + t / 2), f=(-t / 2, g, t / 2, h / 2 - g), b=(w - t / 2, g, w + t / 2, h / 2 - g), e=(-t / 2, -h / 2 + g, t / 2, -g), c=(w - t / 2, -h / 2 + g, w + t / 2, -g)).items():
            quad(x + r[0], r[1], x + r[2], r[3], 0 if q in SEG[ch] else 1)
    me.clear_geometry(); me.from_pydata([(a * sz, b, c * sz) for a, b, c in V], [], F); me.polygons.foreach_set("material_index", MI); me.update(); return x0 + n * adv + .10
def led(name, loc, on, unit):
    me = bpy.data.meshes.new(name); me.materials.append(on); me.materials.append(OFFM); o = link(bpy.data.objects.new(name, me)); o.location = loc
    return o, text(name + "u", unit, .15, (loc[0] + .29, loc[1], loc[2] - .07), on, 0)
LH = [led(f"lh{i}", (x - .07, -.806, -.495), GRN, "mm") for i, x in enumerate(XS)]; LF = [led(f"lf{i}", (.02, -.481, .35), AMB, "t") for i, x in enumerate(XS)]
for o, u in LH: u.location.x += .13; u.location.z -= .03; u.data.size = .17
for i in range(5):
    for o in LF[i]: o.parent = RAM[i]
    LF[i][1].location.x = .27
# 黃黑警示條、小銘牌
bm = bmesh.new()
for k in range(34):
    x = -3.9 + k * .23
    if x + .23 < 3.9: bm.faces.new([bm.verts.new((a, -.866, b)) for a, b in ((x, -1.66), (x + .115, -1.66), (x + .215, -1.49), (x + .10, -1.49))]).material_index = 0
obj("stripes", bm, YEL, False)

# ============================================================ 料：每格重寫頂點
NS, NZ, NC = 96, 22, 9                                        # 圈、側面層、端面環
def billet(i):
    th = np.arange(NS) * 2 * np.pi / NS; me = bpy.data.meshes.new(f"billet{i}"); F = []; rows = NC + NZ + 1 + NC
    for a in range(rows - 1):
        for k in range(NS): F.append((a * NS + k, a * NS + (k + 1) % NS, (a + 1) * NS + (k + 1) % NS, (a + 1) * NS + k))
    F += [tuple(range(NS))[::-1], tuple((rows - 1) * NS + k for k in range(NS))]
    me.from_pydata([(0, 0, 0)] * (rows * NS), [], F); me.materials.append(BM_[i]); me.polygons.foreach_set("use_smooth", [True] * len(F))
    row = np.repeat(np.arange(rows), NS); cap = ((row < NC) | (row > NC + NZ)).astype(np.float32); at = me.attributes.new("cap", "FLOAT", "POINT"); at.data.foreach_set("value", cap)
    uv = me.uv_layers.new(name="uv"); buf = np.zeros((len(me.loops), 2)); L = 0
    for a in range(rows - 1):
        z = [(min(max(q - NC, 0), NZ)) / NZ * H0 for q in (a, a, a + 1, a + 1)]
        for k in range(NS): buf[L:L + 4, 0] = [math.pi * D0 * (k + q) / NS for q in (0, 1, 1, 0)]; buf[L:L + 4, 1] = z; L += 4
    uv.data.foreach_set("uv", buf.ravel()); o = link(bpy.data.objects.new(f"billet{i}", me)); o.location = (XS[i], 0, 0); return o, th
BIL = [billet(i) for i in range(5)]; rg = np.random.default_rng(4); EAR = [(rg.uniform(0, 6.28, 4), rg.uniform(.4, 1, 4)) for _ in range(5)]
def shape(i, h):
    o, th = BIL[i]; e = math.log(H0 / h); R = math.sqrt(VOL / math.pi / h); B = .20 * h * (1 - math.exp(-2.2 * e)) if i < 4 else 0
    Re = (-4 / 3 * B + math.sqrt(16 / 9 * B * B - 4 * (8 / 15 * B * B - R * R))) / 2         # 體積不變
    u = np.linspace(-1, 1, NZ + 1); u = np.sign(u) * (1 - (1 - np.abs(u)) ** 1.25); prof = Re + B * (1 - u * u)
    ch = min(.8, h * .06); prof = prof - ch * np.clip((np.abs(u) - (1 - 2.2 * ch / h * 2)) / (2.2 * ch / h * 2), 0, 1) ** 2      # 邊緣小圓角
    k = min(1, e / 1.6) ** 1.4 * .012 * (i < 4); ph, am = EAR[i]; wob = 1 + k * sum(a * np.cos(q * th + p) for q, a, p in zip((2, 3, 5, 9), am * (1, .8, .6, .45), ph))
    rr = np.concatenate([np.linspace(.06, .985, NC) * prof[0], prof, np.linspace(.985, .06, NC) * prof[-1]]); zz = np.concatenate([np.zeros(NC), (u + 1) / 2 * h, np.full(NC, h)])
    V = np.empty((len(rr), NS, 3)); V[..., 0] = rr[:, None] * np.cos(th) * wob; V[..., 1] = rr[:, None] * np.sin(th) * wob; V[..., 2] = zz[:, None] + .02
    o.data.vertices.foreach_set("co", (V * U1).astype(np.float32).ravel()); o.data.update()
# ============================================================ 碳化鎢碎片：Voronoi 切好，自己算飛行
rr = random.Random(11); SHN = P.get("shards", 190); seeds = []
while len(seeds) < SHN:
    a, r, z = rr.uniform(0, 6.283), 18 * math.sqrt(rr.random()), rr.uniform(0, H0); p = Vector((r * math.cos(a), r * math.sin(a), z)); dm = 2.0 + 7.0 * rr.random() ** 2.2
    if all((p - q).length > dm for q in seeds): seeds.append(p)
SH = []
for n, s in enumerate(seeds):
    bm = bmesh.new(); lathe(bm, [(0, 0), (17.99, 0), (17.99, H0), (0, H0)], seg=80); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces: f.material_index = 0
    for q in sorted(seeds, key=lambda q: (q - s).length)[1:26]:
        d = q - s
        r = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(s + q) / 2, plane_no=d.normalized(), clear_outer=True, dist=1e-5)
        ed = [e for e in r["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if ed:
            for f in bmesh.ops.contextual_create(bm, geom=ed)["faces"]: f.material_index = 1
    if len(bm.verts) < 4: bm.free(); continue
    uvl = bm.loops.layers.uv.new("uv")                        # 外皮沿用整塊料的方格，碎開那一格才不會變臉
    for f in bm.faces:
        a0 = math.atan2(f.calc_center_median().y, f.calc_center_median().x) % 6.2831853
        for lp in f.loops: a = math.atan2(lp.vert.co.y, lp.vert.co.x) % 6.2831853; a += 6.2831853 * round((a0 - a) / 6.2831853); lp[uvl].uv = (D0 / 2 * a, lp.vert.co.z)
    c = sum((v.co for v in bm.verts), Vector()) / len(bm.verts); bmesh.ops.scale(bm, vec=(U1 * .985,) * 3, verts=bm.verts[:], space=Matrix.Translation(-c)); bmesh.ops.translate(bm, vec=c * (1 - 1) - c + c * 0, verts=bm.verts[:])
    pts = np.array([v.co[:] for v in bm.verts]); mid = (pts.min(0) + pts.max(0)) / 2
    bmesh.ops.translate(bm, vec=Vector(-mid), verts=bm.verts[:]); pts = pts - mid
    o = obj(f"shard{len(SH):03d}", bm, [BM_[4], WCIN], False); SH.append((o, pts, Vector(c) + Vector(mid) / U1))      # 擺放中心＝網格中心，不然還沒碎方格就錯位
def fly():
    """每片：物理秒的軌跡（mm、秒）。撞砧面、床台、前後推桿柱子會彈；靠近中心的被壓頭蓋住，飛得慢。"""
    N = len(SH); p = np.array([s[2][:] for s in SH]); rad = np.linalg.norm(p[:, :2], axis=1); g = np.random.default_rng(3); size = np.array([np.ptp(s[1], axis=0).min() for s in SH]) / U1
    aa = np.arctan2(p[:, 1], p[:, 0]) + g.normal(0, .35, N); f_ = (aa + np.pi / 2 + np.pi) % (2 * np.pi) - np.pi; near_ = np.abs(f_) < .80; aa[near_] = -np.pi / 2 + np.sign(f_[near_]) * (.80 + .5 * g.random(near_.sum()))      # 正前方的往兩側導開，不擋燈箱
    dirn = np.stack([np.cos(aa), np.sin(aa)], 1); sp = STATS["shard_v_max"] * 1000 * (.05 + .85 * (rad / 18) ** 2.0) * g.uniform(.2, 1, N)
    v = np.zeros((N, 3)); v[:, :2] = dirn * sp[:, None] + g.normal(0, .10, (N, 2)) * sp[:, None]; v[:, 2] = (p[:, 2] - 25) / 27 * sp * .28 + g.normal(0, .08, N) * sp
    ax = g.normal(size=(N, 3)); ax /= np.linalg.norm(ax, axis=1)[:, None]; w = g.uniform(60, 420, N) * (sp / sp.max() * .8 + .2); ang = np.zeros(N); T = [0.]; Ps, An = [p.copy()], [ang.copy()]; t = 0; r0 = np.maximum(size * .5, .8); rl = np.array([np.linalg.norm(s[1], axis=1).max() for s in SH]) / U1      # rl＝最遠的角，側面碰撞用
    cx = [(100 * XS[4] - 100 * XS[k], 0, 40) for k in range(4)] + [(100 * (3.52 - XS[4]), 40, 48)]; cx = [(-a if j < 4 else a, b, c) for j, (a, b, c) in enumerate(cx)]
    while t < 1.6:
        dt = 1e-4 if t < .02 else 5e-4; v[:, 2] -= 9810 * dt; p += v * dt; ang += w * dt; t += dt
        rr_ = np.linalg.norm(p[:, :2], axis=1); onb = (np.abs(p[:, 1] - 20) < 94); floor = np.where(rr_ < 57, 0., np.where(onb, -24., -900.))
        for k in range(4): floor = np.where(np.hypot(p[:, 0] + (XS[4] - XS[k]) * 100, p[:, 1]) < 57, 0., floor)
        hit = p[:, 2] < floor + r0; deep = p[:, 2] < floor - 6; hit &= ~deep; p[hit, 2] = (floor + r0)[hit]; v[hit, 2] *= -.28; v[hit, :2] *= .72; w[hit] *= .55
        low = hit & (np.abs(v[:, 2]) < 60); v[low, 2] = 0; v[low, :2] *= .8
        for a, b, c in cx:
            d = p[:, :2] - (a, b); q = np.linalg.norm(d, axis=1); m = q < c + rl; u = d / np.maximum(q, 1e-6)[:, None]; vn = (v[:, :2] * u).sum(1); m &= vn < 0
            v[m, :2] -= 1.35 * vn[m, None] * u[m]; p[m, :2] = (np.array((a, b)) + u * (c + rl)[:, None])[m]
        if t > .0014: v[rr_ < 55, :2] *= math.exp(-dt * 420)          # 壓頭蓋下來，夾在中間的碎渣留在砧座上
        for k in range(5):                                       # 掉到床台上的，擋在砧座外面
            c0 = np.array((-(XS[4] - XS[k]) * 100, 0)); d = p[:, :2] - c0; q = np.linalg.norm(d, axis=1); m = (p[:, 2] < r0 - 1.5) & (p[:, 2] > -40) & (q < 61 + rl); p[m, :2] = c0 + (d / np.maximum(q, 1e-6)[:, None])[m] * (61 + rl)[m, None]
        zt = lerp(H0, RUBZ, float(np.interp(t, (.0006, .006), (0, 1)))); q = np.linalg.norm(p[:, :2], axis=1); m = (p[:, 2] > zt - r0) & (p[:, 2] < zt + 62) & (q > 48) & (q < 58 + r0); p[m, :2] *= ((58 + r0) / q)[m, None]      # 不插進壓頭側面
        T.append(t); Ps.append(p.copy()); An.append(ang.copy())
    return np.array(T), np.array(Ps), np.array(An), ax
RUBZ = 11.0                                                   # 壓頭停在碎渣上的高度
FT, FP, FA, FX = fly()
PK = [(UB, 0), (UB + .05, .0009), (UB + .22, .0030), (UB + .75, .0068), (UB + 1.15, .015), (UB + 1.6, .12), (UB + 2.5, .75), (UB + 3.6, 1.59), (99, 1.59)]     # 影片秒 → 物理秒（碎掉後慢約 100 倍，1 秒後回到正常速度）
RUB = [(0, 0), (.0006, 0), (.006, 1), (9, 1)]
def shards(W):
    on = W >= UB - CRK; BIL[4][0].hide_render = on
    for s in SH: s[0].hide_render = not on
    if not on: return height(4, force(W))
    t = float(pchip(PK, W)[0]); k = float(pchip(RUB, t)[0]); top = lerp(height(4, FB), RUBZ, k)
    P_ = np.array([np.interp(t, FT, FP[:, j, c]) for j in range(len(SH)) for c in range(3)]).reshape(-1, 3)
    for j, (o, pts, c) in enumerate(SH):
        ck = lerp(1.0152, .962, s01(((W - UB + CRK) / CRK * 1.25 - CKD[j]) / .25)) if W < UB else lerp(.962, 1., s01((W - UB) / .08)); ck *= 1 - s01((-P_[j][1] - 95) / 60) * (P_[j][2] > -20); o.scale = (max(ck, .001),) * 3; q = Quaternion(Vector(FX[j]), float(np.interp(t, FT, FA[:, j]))); M = np.array(q.to_matrix()); z = pts @ M[2]; x, y, zz = P_[j]; under = math.hypot(x, y) < 60
        zz = zz * U1; lo, hi = -z.min(), top * U1 - z.max()
        if under and LIFT_NOW[0] < 1: zz = min(zz, max(hi, lo + .001))
        fl = 0. if (under or (abs(y) < 60 and any(math.hypot(x + (XS[4] - XS[n]) * 100, y) < 60 for n in range(4)))) else -.24
        if zz > fl - .06: zz = max(zz, fl + lo + .0015)
        o.location = (XS[4] + x * U1, y * U1, zz); o.rotation_mode = "QUATERNION"; o.rotation_quaternion = q
    return top
LIFT_NOW = [0.]; CRK = .42; CKD = np.array([min(1, np.linalg.norm(np.array(s[2][:]) - (6, -17, 40)) / 52) for s in SH])      # 碎掉前細裂紋從右上一點往外長；裂到之前每片貼緊，外形和方格不動
# 細碎屑與火花：小四面體，用彈道式
CN = P.get("chips", 520); g = np.random.default_rng(8); cme = bpy.data.meshes.new("chips"); ca = g.uniform(0, 2 * np.pi, CN); cs = STATS["shard_v_max"] * 1000 * g.beta(2, 1.6, CN) * 1.0; cv = np.stack([np.cos(ca) * cs, np.sin(ca) * cs, g.normal(0, .20, CN) * cs], 1)
cp = np.stack([np.cos(ca) * 17, np.sin(ca) * 17, g.uniform(3, 51, CN)], 1); cr = g.lognormal(-.75, .55, CN).clip(.15, 1.6); TET = np.array([(1, 1, 1), (-1, -1, 1), (-1, 1, -1), (1, -1, -1)]) * .6; crot = g.normal(size=(CN, 3, 3)); crot = np.linalg.qr(crot)[0]; SPK = g.random(CN) < .24; SLEN = g.lognormal(2.3, .7, CN).clip(2, 40)
cme.from_pydata([(0, 0, 0)] * (4 * CN), [], [tuple(4 * i + q for q in f) for i in range(CN) for f in ((0, 1, 2), (0, 3, 1), (0, 2, 3), (1, 3, 2))]); cme.materials.append(WCIN); cme.materials.append(flat("spark", hexc("#ffb45a"), .5, 0, 14)); cme.polygons.foreach_set("material_index", np.repeat(SPK, 4).astype(np.int32)); CH = link(bpy.data.objects.new("chips", cme)); CH.location = (XS[4], 0, 0)
def chips(W):
    t = float(pchip(PK, W)[0]) if W >= UB else 0; CH.hide_render = not (UB <= W < UB + 1.75)
    if CH.hide_render: return
    drag = 1 / (1 + .9 * cs * t / 1000 / np.maximum(cr, .3) * .25); p = cp + cv * t * drag[:, None]; p[:, 2] -= 4905 * t * t; cut = p[:, 2] < -23; p[cut, 2] = -23
    size = np.where(SPK, .26, cr) * (1 - s01((W - UB - 1.0) / .7)); d = cv / np.maximum(cs, 1)[:, None]
    V = np.einsum("nij,kj->nki", crot, TET) * size[:, None, None]; st = np.where(SPK, SLEN * np.exp(-t / .004), .0); V += d[:, None, :] * ((V * d[:, None, :]).sum(2) * st[:, None])[..., None]; V += p[:, None, :]
    hide = np.zeros(CN, bool)
    for k in range(4): hide |= np.hypot(p[:, 0] + (XS[4] - XS[k]) * 100, p[:, 1]) < 60
    V[hide] = p[hide][:, None, :] * 0 + (0, 0, -60)
    cme.vertices.foreach_set("co", (V * U1).astype(np.float32).ravel()); cme.update()

# 粉塵：朝鏡頭的柔邊方片，快速散開、變淡
DN = 54; g = np.random.default_rng(21); da = g.uniform(0, 2 * np.pi, DN); dv, dz, ds, dp = g.uniform(.25, 1, DN), g.uniform(4, 48, DN), g.uniform(9, 20, DN), g.uniform(0, 50, DN)
dme = bpy.data.meshes.new("dust"); dme.from_pydata([(0, 0, 0)] * (4 * DN), [], [(4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3) for i in range(DN)]); duv = dme.uv_layers.new(name="uv"); duv.data.foreach_set("uv", np.tile([0, 0, 1, 0, 1, 1, 0, 1], DN).astype(np.float32)); dat = dme.attributes.new("a", "FLOAT", "POINT"); dof_ = dme.attributes.new("o", "FLOAT", "POINT"); dof_.data.foreach_set("value", np.repeat(dp, 4).astype(np.float32))
def dust_mat():
    m = flat("dust", hexc("#8a857e"), 1.); m.surface_render_method = "BLENDED"; N, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N if n.type == "BSDF_PRINCIPLED"); b.inputs["Specular IOR Level"].default_value = 0; b.inputs["Emission Color"].default_value = (*hexc("#a59d92"), 1); b.inputs["Emission Strength"].default_value = .16
    uv = N.new("ShaderNodeUVMap"); v = N.new("ShaderNodeVectorMath"); v.operation = "DISTANCE"; L.new(uv.outputs[0], v.inputs[0]); v.inputs[1].default_value = (.5, .5, 0); r_ = N.new("ShaderNodeMapRange"); r_.interpolation_type = "SMOOTHERSTEP"; L.new(v.outputs["Value"], r_.inputs[0]); [setattr(r_.inputs[k], "default_value", x) for k, x in (("From Min", .5), ("From Max", .02), ("To Min", 0), ("To Max", 1))]
    of = N.new("ShaderNodeAttribute"); of.attribute_name = "o"; n = N.new("ShaderNodeTexNoise"); n.noise_dimensions = "4D"; n.inputs["Scale"].default_value = 3.2; n.inputs["Detail"].default_value = 5; L.new(uv.outputs[0], n.inputs["Vector"]); L.new(of.outputs["Fac"], n.inputs["W"]); r2 = N.new("ShaderNodeMapRange"); L.new(n.outputs["Fac"], r2.inputs[0]); r2.inputs["From Min"].default_value, r2.inputs["From Max"].default_value = .36, .68
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "a"; k = None
    for x in (r_.outputs[0], r2.outputs[0], at.outputs["Fac"]):
        if k is None: k = x; continue
        q = N.new("ShaderNodeMath"); q.operation = "MULTIPLY"; L.new(k, q.inputs[0]); L.new(x, q.inputs[1]); k = q.outputs[0]
    L.new(k, b.inputs["Alpha"]); return m
dme.materials.append(dust_mat()); DU = link(bpy.data.objects.new("dust", dme)); DU.location = (XS[4], 0, 0); DU.visible_shadow = False
def dust(W, cam_m):
    k = W - UB; DU.hide_render = not (0 <= k < 1.9)
    if DU.hide_render: return
    out = 16 + 62 * (1 - math.exp(-k / .22)) * dv; c = np.stack([np.cos(da) * out, np.sin(da) * out, dz * (1 - .35 * s01(k / .6)) + 9 * k * dv], 1); sz = ds * (.6 + 1.5 * (1 - math.exp(-k / .35))); a = .15 * s01(k / .05) * math.exp(-k / .36) * (1 - s01((k - 1.2) / .7))
    X, Y = np.array(cam_m.col[0][:3]), np.array(cam_m.col[1][:3]); V = np.stack([c + (i * X + j * Y) * sz[:, None] for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1)
    dme.vertices.foreach_set("co", (V * U1).astype(np.float32).ravel()); dat.data.foreach_set("value", np.full(4 * DN, a, np.float32)); dme.update()

# ============================================================ 工廠背景、光
def bokeh():
    bm = bmesh.new(); r = random.Random(5)
    box(bm, (-40, 9.0, -9), (14, 9.2, 14)); box(bm, (-40, -12, -5.3), (14, 9.2, -5.1)); return obj("wall", bm, _craft.paint("wall", hexc("#2c3a42"), .7, 0, grime=.4, scale=.35, micro=.1))
bokeh()
bm = bmesh.new()
for x in (-6.2, -5.4, 5.3, 6.4): pipe(bm, [(x, 8.2, -6), (x, 8.2, 12)], .16)
for z in (1.5, 5.8): box(bm, (-14, 8.0, z), (14, 8.4, z + .35))
obj("wallpipes", bm, CAST)
bm = bmesh.new()
for x in (-18, -14.4, -10.8, -7.2, -3.6, 0, 3.6, 7.2):
    for zz in range(3):
        for xx in range(3): box(bm, (x - 1.45 + xx * 1.0, 8.6, 4.4 + zz * 1.3), (x - .55 + xx * 1.0, 8.7, 5.6 + zz * 1.3))
obj("windows", bm, flat("win", hexc("#a9cfe6"), .5, 0, P.get("win", .9)), False)
bm = bmesh.new(); r = random.Random(3)
for z in (-3.4, -1.6, .2, 2.0): box(bm, (-22, 6.6, z), (9, 7.9, z + .09), 0, 1, 0)
for x in np.arange(-22.5, 9.1, 2.25): box(bm, (x - .06, 6.6, -5.2), (x + .06, 6.72, 3.2), 0, 1, 0)
for z in (-3.31, -1.51, .29):
    x = -21.8
    while x < 8.6: w_ = r.uniform(.4, 1.1); box(bm, (x, 6.7, z), (x + w_, 7.6, z + r.uniform(.5, 1.3)), .03, 1, r.randint(1, 4)); x += w_ + r.uniform(.08, .5)
obj("shelves", bm, [CAST] + [flat(f"bin{k}", hexc(h), .6) for k, h in enumerate(("#5c3427", "#263f52", "#6e5a2c", "#3a4146"))])
W1, W2 = flat("bk_warm", hexc("#ffb15c"), .5, 0, 7), flat("bk_cool", hexc("#8fd0ff"), .5, 0, 5); r = random.Random(12)
bm = bmesh.new()
for k in range(26):
    x, z = r.uniform(-8, 8), r.uniform(-4.5, 9.5); s = r.uniform(.06, .13); lathe(bm, [(0, 0), (s, 0), (s, .05), (0, .05)], (x, 7.86, z), 24, int(k % 3 == 0), "Y")
obj("lamps", bm, [W1, W2], False)
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])   # 柔光箱給金屬反射：上方大片、左右直條、中間暗帶
def wmth(op, a, b=0., cl=False):
    x = WN.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
    for i, v in enumerate((a, b)): (WL.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
    return x.outputs[0]
band = lambda s, c, w_, e: wmth("SUBTRACT", 1., wmth("MULTIPLY", wmth("SUBTRACT", wmth("ABSOLUTE", wmth("SUBTRACT", s, c)), w_), e, True), True)
front = wmth("MULTIPLY", wmth("SUBTRACT", .1, sp.outputs["Y"]), 5, True)
L1 = wmth("MULTIPLY", wmth("MULTIPLY", band(sp.outputs["X"], -.62, .16, 14), front), 1.9); L2 = wmth("MULTIPLY", wmth("MULTIPLY", band(sp.outputs["X"], .70, .07, 14), front), 1.3); TOP_ = wmth("MULTIPLY", wmth("MULTIPLY", wmth("SUBTRACT", sp.outputs["Z"], .55), 3.2, True), .62)
tot = wmth("ADD", wmth("ADD", wmth("ADD", L1, L2), TOP_), .13); cc = WN.new("ShaderNodeMix"); cc.data_type = "RGBA"; WL.new(front, cc.inputs[0]); S_ = [s for s in cc.inputs if s.type == "RGBA"]; S_[0].default_value = (*hexc("#7fa7c4"), 1); S_[1].default_value = (*hexc("#fff0de"), 1)
WL.new(next(s for s in cc.outputs if s.type == "RGBA"), bg.inputs["Color"]); WL.new(wmth("MULTIPLY", tot, P.get("world", .62)), bg.inputs["Strength"])
def area(n, loc, to, size, e, col, sh=True):
    l = bpy.data.lights.new(n, "AREA"); l.shape = "RECTANGLE"; l.size, l.size_y = size; l.energy = e; l.color = col; l.use_shadow = sh; l.specular_factor = {"key": .35, "rimR": .45, "rimL": .5}.get(n, 1)
    try: l.use_shadow_jitter = True; l.shadow_filter_radius = 1.5
    except Exception: pass
    o = link(bpy.data.objects.new(n, l)); o.location = loc; o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o
KL = P.get("key", 1.)
area("key", (-6.5, -8.5, 6.5), (0, 0, 1), (3.2, 4.2), 1500 * KL, (1, .93, .84)); area("fill", (6.5, -9, 2.5), (0, 0, 1), (3, 5), 420 * KL, (.80, .90, 1)); area("rimL", (-6, 5, 5), (0, 0, 1), (1.5, 5), 900 * KL, (.55, .80, 1)); area("rimR", (6, 5, 4), (0, 0, 1), (1.5, 5), 900 * KL, (1, .70, .42)); area("wallw", (0, 3, -3), (0, 9, 3), (9, 3), 420, (.45, .72, .9), False)
area("low", (0, -4.6, .35), (0, 0, .2), (8, 1.0), 400 * KL, (1, .95, .88), False).data.specular_factor = .08
FL = bpy.data.lights.new("burst", "POINT"); FL.color = (1, .72, .38); FL.shadow_soft_size = .3; FLO = link(bpy.data.objects.new("burst", FL)); FLO.location = (XS[4], -.75, .3)

# ============================================================ 鏡頭：(px, py, pz, 看 x, y, z, 焦長)
cam = link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))); sc.camera = cam; cam.data.sensor_fit = "HORIZONTAL"; cam.data.sensor_width = 36
WIDE = (5.2, -9.4, 3.5, .13, 0, 1.60, 62)
CK = [(0, WIDE), (1.2, (4.2, -9.4, 2.7, .02, 0, 1.35, 61)), (2.2, (-1.35, -6.6, 1.3, -1.97, 0, .22, 82)), (5.15, (-1.85, -6.3, 1.0, -1.98, 0, .12, 82)), (5.9, (.90, -6.3, 1.15, .62, 0, .22, 83)), (8.55, (1.2, -6.2, 1.0, .62, 0, .15, 83)), (9.3, (2.2, -5.2, .85, 2.44, 0, .27, 85)), (10.85, (2.75, -4.4, .70, 2.56, 0, .28, 85)),
      (12.3, (3.2, -5.4, 1.1, 2.42, 0, .25, 82)), (13.5, (6.2, -7.6, 5.0, .45, 0, .60, 62)), (14.5, (6.8, -7.5, 6.3, .18, 0, .05, 72)), (16.7, (5.9, -8.2, 6.0, .12, 0, .05, 71)), (17.5, (5.5, -8.8, 5.0, .12, 0, .9, 66)), (19.0, (5.22, -9.38, 3.55, .13, 0, 1.58, 62)), (UEND, WIDE)]
def goto(fr):
    U = min(UEND, max(0, (fr - 1) / FPS)); W = wm(U); F = force(W); Fm = fmax(W); v = pchip(CK, U); p, t = Vector(v[:3]), Vector(v[3:6])
    q = .020 * math.exp(-max(0, W - UB) / .35) * (W >= UB) * (U < UR) + .0011 * s01((W - 9.2) / 1.5) * (W < UB) * (U < UR); d = (t - p).length / 7
    t = t + Vector((math.sin(U * 83) + .5 * math.sin(U * 131 + 1), 0, math.sin(U * 97 + 2) + .5 * math.sin(U * 149))) * q * d
    cam.location = p; cam.rotation_euler = (t - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = float(v[6]); cam.data.clip_start, cam.data.clip_end = 1., 60
    cam.data.dof.use_dof = True; cam.data.dof.focus_distance = (Vector((t.x, -.25, t.z)) - p).length; cam.data.dof.aperture_fstop = P.get("fstop", .9)
    gap, lift = float(pchip(GAP, W)[0]), float(pchip(LIFT, W)[0]); LIFT_NOW[0] = lift; top5 = shards(W); chips(W); dust(W, cam.rotation_euler.to_matrix()); hs = []
    for i in range(5):
        h = height(i, Fm); hs.append(h)
        if i < 4 or W < UB: shape(i, h)
        z = (h if i < 4 or W < UB else top5) + gap + .04; RAM[i].location = (XS[i], 0, max(z, lerp(z, 140, lift / 128)) * U1)
        o, u = LH[i]; s = f"{h:4.1f}".rjust(4) if i < 4 or W < UB else "---"; seg_mesh(o.data, s, 1.32)
        red = i == 4 and W >= UB
        if o.data.materials[0] != (LRED if red else GRN): o.data.materials[0] = LRED if red else GRN
        seg_mesh(LF[i][0].data, f"{F:3.0f}")
    NEED.rotation_euler = (0, -gang(F + .8 * math.sin(U * 60) * s01((F - 250) / 90)), 0)
    FL.energy = 110 * math.exp(-max(0, W - UB) / .10) if W >= UB and U < UR else 0
    return round(F, 1), [round(x, 1) for x in hs]
# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try: r.engine = eng; break
    except TypeError: pass
for a_, v_ in (("taa_render_samples", P.get("samples", 20)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", 2)):
    try: setattr(sc.eevee, a_, v_)
    except Exception as ex: print("eevee", a_, ex)
r.resolution_x, r.resolution_y, r.resolution_percentage = P.get("w", 1080), P.get("h", 1920), P.get("pct", 100)
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - Punchy"); sc.view_settings.exposure = P.get("exposure", .35); r.use_motion_blur = False
ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng; ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = ng.nodes.new("CompositorNodeRLayers"); hs_ = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput"); hs_.inputs["Saturation"].default_value = P.get("sat", 1.12)
for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.5), ("Strength", .20), ("Size", .5)): gl.inputs[k_].default_value = v_
ng.links.new(rl.outputs["Image"], hs_.inputs["Image"]); ng.links.new(hs_.outputs[0], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], go_.inputs[0]); r.use_compositing = True
sc.frame_start, sc.frame_end = 1, OUT_END; r.image_settings.file_format = "PNG"; bpy.app.driver_namespace["goto"] = goto; goto(1)
print("BUILD sec", round(time.time() - T00, 1), "shards", len(SH))
if P.get("anim"):
    import _smooth
    F0, F1 = P.get("frames", [1, OUT_END])
    for i, t in _smooth.out_times(F0, F1, FPS, P.get("out_fps", FPS)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path): continue
        goto(t); r.filepath = path; bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [1]):
        sc.frame_set(int(fr)); t_ = time.time(); q = goto(float(fr)); t2 = time.time(); r.filepath = os.path.join(OUT, f"prev_{int(fr):04d}.png"); bpy.ops.render.render(write_still=True)
        print("RENDER", fr, q, "state", round(t2 - t_, 2), "render", round(time.time() - t2, 2), flush=True)
if os.environ.get("FRAMING"):          # framing_check.py、clip_check.py 用 frame_set 換格：沒有這個 handler 會每格都查到第 1 格
    _busy = [False]
    bpy.app.handlers.frame_change_post.append(lambda scene, *a: None if _busy[0] else goto(scene.frame_current) and None)
    bpy.app.handlers.render_init.append(lambda *a: _busy.__setitem__(0, True))
    for h_ in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel): h_.append(lambda *a: _busy.__setitem__(0, False))
print("DONE")
