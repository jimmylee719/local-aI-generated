"""渦輪扇噴射引擎剖面原理片（2026-12-22，頻道 B「How It Works 3D」，20 秒循環格式）。
真實情境：黃昏起飛滾行的商務噴射機，後機身掛的雙軸渦輪扇引擎。上半部被一個平面切開（切面亮橘），一次一件事：
  1 風扇吸進來的空氣大多走外圈（旁通），小部分進核心
  2 八級壓縮機把空氣擠進越來越窄的通道
  3 燃燒室點火，熱氣往後衝
  4 熱氣吹轉金色低壓渦輪 → 金色軸穿過中間 → 轉動最前面的風扇
剖切不用布林：clipped() 在著色器裡照世界座標裁掉平面外側、背面塗成切面，所以轉動的葉片也能「活切」，切面位置還能做動畫。
單位 1 = 5 cm；引擎軸 = Y（空氣往 +Y 流）、Z 上、X 外側（飛機在 -X 側）。低壓軸金色、高壓軸藍色。
用法：Blender -b --factory-startup -noaudio -P world_how_jet_engine.py -- params.json outdir
"""
import bpy, bmesh, math, json, sys, os, time, random
from mathutils import Vector, Matrix, Quaternion

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = os.path.abspath(argv[1])
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
NF = 468
F0, F1 = P.get("frames", [1, NF])
sc.frame_start, sc.frame_end = 1, NF
STATS = {}
CLAY = P.get("clay", False)
rng = random.Random(7)


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n




# ---------------- 材質 ----------------
def nodes_of(m):
    nt = m.node_tree
    return nt, nt.nodes, nt.links, next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")


def new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    return m


def metal(name, col, rough=(0.18, 0.38), brush=40.0, scratch=0.04, metallic=1.0, grime=0.12, scale=1.0, emit=None):
    """金屬：拉長雜訊驅動粗糙度、高頻雜訊做細刮痕、低頻雜訊做髒污不均。"""
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Metallic"].default_value = metallic
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (brush * scale, 1.5 * scale, 1.5 * scale)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6.0; nz.inputs["Detail"].default_value = 10
    L.new(mp.outputs["Vector"], nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough[0]; mr.inputs["To Max"].default_value = rough[1]
    mr.inputs["From Min"].default_value = 0.3; mr.inputs["From Max"].default_value = 0.7
    L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 90.0; nz2.inputs["Detail"].default_value = 4
    L.new(mp.outputs["Vector"], nz2.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = scratch; bump.inputs["Distance"].default_value = 0.02
    L.new(nz2.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    mp3 = N.new("ShaderNodeMapping"); mp3.inputs["Scale"].default_value = (scale * 0.35,) * 3
    L.new(tc.outputs["Object"], mp3.inputs["Vector"])
    nz3 = N.new("ShaderNodeTexNoise"); nz3.inputs["Scale"].default_value = 1.2; nz3.inputs["Detail"].default_value = 5
    L.new(mp3.outputs["Vector"], nz3.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.32, (*[c * (1 - grime * 2) for c in col], 1)
    e[1].position, e[1].color = 0.72, (*col, 1)
    L.new(nz3.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 0.0
    return m


def cast_alu(name, col=(0.56, 0.56, 0.54)):
    """鑄鋁：砂模鑄造的顆粒凹凸、粗糙度高、低處積油污。"""
    m = metal(name, col, rough=(0.32, 0.5), brush=1.0, scratch=0.0, metallic=0.9, grime=0.12, scale=0.3)
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord")
    g = N.new("ShaderNodeTexNoise"); g.inputs["Scale"].default_value = 22.0; g.inputs["Detail"].default_value = 3
    L.new(tc.outputs["Object"], g.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05; bump.inputs["Distance"].default_value = 0.02
    L.new(g.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def cutface(name, col):
    """剖切面：銑削細環紋（亮、低粗糙度）。"""
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Metallic"].default_value = 0.65
    b.inputs["Base Color"].default_value = (*col, 1)
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (0, 3.0, -9.0)
    mp.inputs["Rotation"].default_value = (0, math.pi / 2, 0)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "RINGS"; wv.inputs["Scale"].default_value = 2.2
    wv.inputs["Distortion"].default_value = 0.4
    L.new(mp.outputs["Vector"], wv.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05; bump.inputs["Distance"].default_value = 0.01
    L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 0.3; mr.inputs["To Max"].default_value = 0.42
    L.new(wv.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    return m


def plastic(name, col, rough=0.45, coat=0.0):
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (*col, 1)
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 4.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough * 0.75; mr.inputs["To Max"].default_value = rough * 1.25
    L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs["Result"], b.inputs["Roughness"])
    try:
        b.inputs["Coat Weight"].default_value = coat
    except Exception:
        pass
    return m

def glow(name, col, k=0.0):
    m = new_mat(name)
    nt, N, L, b = nodes_of(m)
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Emission Color"].default_value = (*col, 1)
    b.inputs["Emission Strength"].default_value = k
    b.inputs["Roughness"].default_value = 0.3
    return m


C_MAIN = bpy.data.collections.new("jet"); sc.collection.children.link(C_MAIN)
C_ENV = bpy.data.collections.new("env"); sc.collection.children.link(C_ENV)
# ---------------- 幾何工具 ----------------
def lathe(bm, prof, seg=32, axis="Z", c=(0, 0, 0), rot=None):
    """車削：prof=[(r, h)...]，r=0 的點收成一點。rot：額外旋轉矩陣（在平移前）。"""
    before = set(bm.verts)
    rings = []
    for r, h in prof:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, h))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), h))
                          for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            for k in range(seg):
                bm.faces.new((a[0], b[(k + 1) % seg], b[k]))
        elif len(b) == 1:
            for k in range(seg):
                bm.faces.new((a[k], a[(k + 1) % seg], b[0]))
        else:
            for k in range(seg):
                bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    if prof[0][0] > 1e-6:
        bm.faces.new(list(reversed(rings[0])))
    if prof[-1][0] > 1e-6:
        bm.faces.new(rings[-1])
    vs = [v for v in bm.verts if v not in before]
    if axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.pi / 2, 3, "X"), verts=vs)
    elif axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    if rot is not None:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=rot, verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def box(bm, lo, hi):
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    s = [h - l for l, h in zip(lo, hi)]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    bmesh.ops.translate(bm, vec=Vector([(l + h) / 2 for l, h in zip(lo, hi)]), verts=vs)
    return vs


def cylX(bm, x0, x1, r, c=(0, 0), seg=48):   # c=(y, z)
    return lathe(bm, [(0, x0), (r, x0), (r, x1), (0, x1)], seg, "X", (0, c[0], c[1]))


def cylZ(bm, z0, z1, r, c=(0, 0), seg=40):   # c=(x, y)
    return lathe(bm, [(0, z0), (r, z0), (r, z1), (0, z1)], seg, "Z", (c[0], c[1], 0))
def tube(bm, pts, r, seg=28):
    """沿折線掃掠圓管（兩端封口，可當布林刀具）。"""
    pts = [Vector(p) for p in pts]
    rings = []
    n0 = None
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if n0 is None:
            n0 = t.cross(Vector((1, 0, 0)))
            if n0.length < 1e-3:
                n0 = t.cross(Vector((0, 1, 0)))
        n0 = (n0 - t * n0.dot(t)).normalized()
        b0 = t.cross(n0)
        rings.append([bm.verts.new(p + (n0 * math.cos(2 * math.pi * k / seg) + b0 * math.sin(2 * math.pi * k / seg)) * r)
                      for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])


def catmull(ctrl, n=10):
    c = [Vector(p) for p in ctrl]
    c = [c[0] * 2 - c[1]] + c + [c[-1] * 2 - c[-2]]
    out = []
    for i in range(1, len(c) - 2):
        p0, p1, p2, p3 = c[i - 1], c[i], c[i + 1], c[i + 2]
        for j in range(n):
            t = j / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(c[-2])
    return out


def tmp_obj(name, fill):
    bm = bmesh.new(); fill(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    return ob


def finish(ob, mats, smooth_angle=0.6):
    me = ob.data
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=smooth_angle)
    except Exception as ex:
        print("sharp", ex)
    stat("objects"); stat("faces", len(me.polygons))
    return ob


def bool_mod(ob, op, cutter):
    md = ob.modifiers.new("b", "BOOLEAN"); md.operation = op; md.object = cutter
    for k, v in (("solver", "EXACT"), ("use_self", True), ("use_hole_tolerant", True)):
        try:
            setattr(md, k, v)
        except Exception:
            pass


def bake(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(ob.evaluated_get(dg))


def plain(name, fill, mats, parent=None, smooth_angle=0.6, coll=None):
    bm = bmesh.new(); fill(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); (coll or C_MAIN).objects.link(ob)
    ob.parent = parent
    return finish(ob, mats, smooth_angle)


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None); C_MAIN.objects.link(e); e.location = loc; e.parent = parent
    return e


# ---------------- 圓角幾何工具（真實鑄件沒有銳利方角） ----------------
def rrect_pts(cu, cv, hu, hv, r, n=6):
    r = min(r, hu - 1e-3, hv - 1e-3)
    pts = []
    for (sx, sy, a0) in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        ox, oy = cu + sx * (hu - r), cv + sy * (hv - r)
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return pts


def prism(bm, pts, a0, a1, axis="Z"):
    """2D 外形沿某軸擠出成封閉實體。Z: (u,v)=(x,y)；X: (u,v)=(y,z)；Y: (u,v)=(x,z)。"""
    def m(u, v, a):
        return (u, v, a) if axis == "Z" else (a, u, v) if axis == "X" else (u, a, v)
    v0 = [bm.verts.new(m(u, v, a0)) for u, v in pts]
    v1 = [bm.verts.new(m(u, v, a1)) for u, v in pts]
    n = len(pts)
    bm.faces.new(list(reversed(v0))); bm.faces.new(v1)
    for i in range(n):
        bm.faces.new((v0[i], v0[(i + 1) % n], v1[(i + 1) % n], v1[i]))


def rbox(bm, cu, cv, hu, hv, r, a0, a1, axis="Z", n=6):
    prism(bm, rrect_pts(cu, cv, hu, hv, r, n), a0, a1, axis)


def pchip_slopes(xs, ys, end_zero=True):
    """Fritsch–Carlson 單調三次：經過關鍵點時速度連續、不會衝過頭。"""
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0] = d[0] if n > 1 else 0.0
    if n > 2 and m[0] * d[0] <= 0:
        m[0] = 0.0
    m[-1] = 0.0 if end_zero else d[-1]
    return m


def pchip_eval(xs, ys, ms, x):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            hh = xs[i + 1] - xs[i]; t = (x - xs[i]) / hh
            h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
            return h00 * ys[i] + h10 * hh * ms[i] + h01 * ys[i + 1] + h11 * hh * ms[i + 1]
def ss(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ramp(f, a, b):
    return ss((f - a) / max(1e-6, b - a))
def keyf(f, pairs):
    if f <= pairs[0][0]:
        return pairs[0][1]
    for (f0, v0), (f1, v1) in zip(pairs, pairs[1:]):
        if f0 <= f <= f1:
            return v0 + (v1 - v0) * ss((f - f0) / max(1e-6, f1 - f0))
    return pairs[-1][1]

# ---------------- 剖切（著色器） ----------------
NCUT = Vector((math.sin(math.radians(35)), 0, math.cos(math.radians(35))))   # 切面法線：朝上、偏外側
CLIP = {"A": [], "B": []}              # A＝不轉的殼體；B＝藍色高壓轉子（講壓縮機時才切，看得到氣流被擠）
CAPS = {}


def cap_color(m):
    return (0.62, 0.10, 0.004)


def clip_nodes(m, group):
    """回傳「在切面外側＝1」的輸出；切面位置放在 Value 節點，由 update() 改。"""
    N, L = m.node_tree.nodes, m.node_tree.links
    g = N.new("ShaderNodeNewGeometry")
    d = N.new("ShaderNodeVectorMath"); d.operation = "DOT_PRODUCT"; d.inputs[1].default_value = NCUT
    L.new(g.outputs["Position"], d.inputs[0])
    v = N.new("ShaderNodeValue"); v.outputs[0].default_value = 50.0; CLIP[group].append(v)
    c = N.new("ShaderNodeMath"); c.operation = "GREATER_THAN"
    L.new(d.outputs["Value"], c.inputs[0]); L.new(v.outputs[0], c.inputs[1])
    return c.outputs[0], g


def clipped(m, group="A", cap=(0.62, 0.10, 0.004)):
    nt, N, L, b = nodes_of(m)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    c, g = clip_nodes(m, group)
    k = N.new("ShaderNodeBsdfPrincipled")   # 切面：看到的是實心零件的背面，法線換成切面法線，受光就像真的平面
    k.inputs["Base Color"].default_value = (*[c_ * 0.38 for c_ in cap], 1); k.inputs["Roughness"].default_value = 0.42
    k.inputs["Specular IOR Level"].default_value = 0.25
    k.inputs["Emission Color"].default_value = (*cap, 1); k.inputs["Emission Strength"].default_value = 0.55
    # 切面像素的位置其實在實體內側，會吃到自己的鋸齒陰影：受光只留四成，其餘用自發光；再加細銑刀紋
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "DIAGONAL"
    wv.inputs["Scale"].default_value = 0.6; wv.inputs["Distortion"].default_value = 0.8
    L.new(g.outputs["Position"], wv.inputs["Vector"])
    ws = N.new("ShaderNodeMapRange"); ws.inputs["To Min"].default_value = 0.48; ws.inputs["To Max"].default_value = 0.56
    L.new(wv.outputs["Fac"], ws.inputs["Value"]); L.new(ws.outputs["Result"], k.inputs["Emission Strength"])
    nn = N.new("ShaderNodeCombineXYZ")
    for i in range(3):
        nn.inputs[i].default_value = NCUT[i]
    L.new(nn.outputs[0], k.inputs["Normal"])
    m1 = N.new("ShaderNodeMixShader"); L.new(g.outputs["Backfacing"], m1.inputs[0])
    L.new(b.outputs[0], m1.inputs[1]); L.new(k.outputs[0], m1.inputs[2])
    tr = N.new("ShaderNodeBsdfTransparent")
    m2 = N.new("ShaderNodeMixShader"); L.new(c, m2.inputs[0]); L.new(m1.outputs[0], m2.inputs[1]); L.new(tr.outputs[0], m2.inputs[2])
    L.new(m2.outputs[0], out.inputs["Surface"])
    for a, v in (("surface_render_method", "DITHERED"), ("use_transparent_shadow", True)):
        try:
            setattr(m, a, v)
        except Exception as ex:
            print("clip", a, ex)
    return m


PULSE = []                             # 金色能量波：從低壓渦輪沿著軸跑到風扇


def pulsed(m, k=1.8, width=3.2, col=(1.0, 0.55, 0.08)):
    nt, N, L, b = nodes_of(m)
    g = N.new("ShaderNodeNewGeometry"); s = N.new("ShaderNodeSeparateXYZ"); L.new(g.outputs["Position"], s.inputs[0])
    v = N.new("ShaderNodeValue"); v.outputs[0].default_value = 999.0; PULSE.append(v)
    a = N.new("ShaderNodeMath"); a.operation = "SUBTRACT"; L.new(s.outputs["Y"], a.inputs[0]); L.new(v.outputs[0], a.inputs[1])
    q = N.new("ShaderNodeMath"); q.operation = "DIVIDE"; q.inputs[1].default_value = width; L.new(a.outputs[0], q.inputs[0])
    p = N.new("ShaderNodeMath"); p.operation = "MULTIPLY"; L.new(q.outputs[0], p.inputs[0]); L.new(q.outputs[0], p.inputs[1])
    n = N.new("ShaderNodeMath"); n.operation = "MULTIPLY"; n.inputs[1].default_value = -1.0; L.new(p.outputs[0], n.inputs[0])
    e = N.new("ShaderNodeMath"); e.operation = "EXPONENT"; L.new(n.outputs[0], e.inputs[0])
    z = N.new("ShaderNodeMath"); z.operation = "MULTIPLY"; z.inputs[1].default_value = k; L.new(e.outputs[0], z.inputs[0])
    b.inputs["Emission Color"].default_value = (*col, 1)
    L.new(z.outputs[0], b.inputs["Emission Strength"])
    return m


def seams(m, ys, w=0.055, dark=0.25):
    """整流罩接縫：幾條環狀細溝（照物件座標塗暗）。"""
    nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); s = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], s.inputs[0])
    tot = None
    for y in ys:
        c = N.new("ShaderNodeMath"); c.operation = "COMPARE"; c.inputs[1].default_value = y; c.inputs[2].default_value = w
        L.new(s.outputs["Y"], c.inputs[0])
        if tot is None:
            tot = c.outputs[0]
        else:
            a = N.new("ShaderNodeMath"); a.operation = "MAXIMUM"; L.new(tot, a.inputs[0]); L.new(c.outputs[0], a.inputs[1]); tot = a.outputs[0]
    col = tuple(b.inputs["Base Color"].default_value)
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(tot, mx.inputs["Factor"])
    mx.inputs["A"].default_value = col; mx.inputs["B"].default_value = (*[c * dark for c in col[:3]], 1)
    L.new(mx.outputs["Result"], b.inputs["Base Color"])
    return m


# ---------------- 材質（這支用的） ----------------
def mt(name, col, r0, r1, met=1.0, grime=0.06):
    return metal(name, col, rough=(r0, r1), brush=1.0, scratch=0.0, metallic=met, grime=grime)


NAC = clipped(seams(plastic("nacelle_paint", (0.60, 0.62, 0.66), 0.26, 0.5), (-20.6, -4.2, 9.5)))
LIP = clipped(mt("lip_polished", (0.80, 0.80, 0.82), 0.10, 0.18))
DUCT = clipped(mt("duct_liner", (0.30, 0.32, 0.36), 0.38, 0.5, 0.6))
COWL = clipped(mt("core_cowl", (0.52, 0.53, 0.56), 0.24, 0.36))
CASE = clipped(mt("casing", (0.36, 0.37, 0.40), 0.30, 0.42))
LINER = clipped(mt("liner_inconel", (0.55, 0.42, 0.30), 0.32, 0.46, 1.0, 0.14))
_nt, _N, _L, _b = nodes_of(LINER)     # 襯套冷卻孔
_src = _b.inputs["Base Color"].links[0].from_socket
_tc = _N.new("ShaderNodeTexCoord"); _vo = _N.new("ShaderNodeTexVoronoi"); _vo.inputs["Scale"].default_value = 2.4; _vo.inputs["Randomness"].default_value = 0.25
_L.new(_tc.outputs["Object"], _vo.inputs["Vector"])
_lt = _N.new("ShaderNodeMath"); _lt.operation = "LESS_THAN"; _lt.inputs[1].default_value = 0.3; _L.new(_vo.outputs["Distance"], _lt.inputs[0])
_mx = _N.new("ShaderNodeMix"); _mx.data_type = "RGBA"; _L.new(_lt.outputs[0], _mx.inputs["Factor"]); _L.new(_src, _mx.inputs["A"]); _mx.inputs["B"].default_value = (0.02, 0.015, 0.012, 1)
_L.new(_mx.outputs["Result"], _b.inputs["Base Color"])
VANE = clipped(mt("vanes", (0.50, 0.51, 0.53), 0.36, 0.48, 0.8))
VANE_H = clipped(mt("vanes_hot", (0.50, 0.40, 0.32), 0.30, 0.42))
HP_D = clipped(mt("hp_drum", (0.02, 0.09, 0.30), 0.28, 0.40, 0.85), "B", (0.03, 0.22, 0.75))
HP_B = clipped(mt("hp_blade", (0.05, 0.27, 0.95), 0.24, 0.34, 0.8, 0.05), "B", (0.03, 0.26, 0.95))
HP_W = clipped(mt("hp_disc", (0.02, 0.05, 0.14), 0.34, 0.46, 0.75), "B", (0.012, 0.05, 0.16))
GOLD = pulsed(mt("lp_gold", (0.95, 0.58, 0.12), 0.20, 0.32, 1.0, 0.04), 0.35)
GOLD_S = pulsed(mt("lp_shaft", (0.95, 0.58, 0.12), 0.20, 0.32, 1.0, 0.04), 2.0)
FAN_M = pulsed(mt("fan_titanium", (0.40, 0.42, 0.47), 0.22, 0.34), 0.03, 3.4)
FAN_E = pulsed(mt("fan_edge", (0.82, 0.83, 0.86), 0.14, 0.22), 0.35, 3.4)
SPIN = pulsed(plastic("spinner", (0.035, 0.037, 0.042), 0.32, 0.5), 1.0, 3.4)
WHITE = plastic("paint_white", (0.88, 0.88, 0.85), 0.45)
COPPER = clipped(mt("fuel_copper", (0.80, 0.36, 0.16), 0.24, 0.34))
CONE_T = mt("tail_cone", (0.42, 0.34, 0.30), 0.30, 0.44, 1.0, 0.14)
DARK = mt("dark_steel", (0.20, 0.21, 0.23), 0.34, 0.48)
SKIN = seams(plastic("fuselage", (0.58, 0.60, 0.64), 0.28, 0.5), (-62, -24, 14, 52, 90, 128), 0.09, 0.45)
BELLY = plastic("belly", (0.03, 0.07, 0.17), 0.30, 0.5)
STRIPE = plastic("cheat", (0.75, 0.36, 0.05), 0.32, 0.4)
PYL = plastic("pylon", (0.46, 0.48, 0.52), 0.32, 0.3)

# ---------------- 引擎尺寸（r, y） ----------------


def spl(pts, n=6):
    return [(v.x, v.y) for v in catmull([(r, y, 0) for r, y in pts], n)]


def ringY(bm, prof, seg=96):
    """封閉多邊形 (r, y) 繞 Y 軸轉一圈的實心環。"""
    rows = [[bm.verts.new((r * math.sin(2 * math.pi * k / seg), y, r * math.cos(2 * math.pi * k / seg))) for k in range(seg)] for r, y in prof]
    n = len(rows)
    for i in range(n):
        a, b = rows[i], rows[(i + 1) % n]
        for k in range(seg):
            bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))


def solidY(bm, prof, seg=96):
    lathe(bm, prof, seg, "Y")


def shell(bm, pts, th, seg=96):
    """沿路徑的薄殼（實心、厚度 th，正值往外）。"""
    q = []
    for i, (r, y) in enumerate(pts):
        r0, y0 = pts[max(0, i - 1)]; r1, y1 = pts[min(len(pts) - 1, i + 1)]
        dr, dy = r1 - r0, y1 - y0; l = math.hypot(dr, dy) or 1
        s = 1 if dy >= 0 else -1
        q.append((r + th * s * dy / l, y - th * s * dr / l))
    ringY(bm, pts + q[::-1], seg)


def lin(tab, y):
    if y <= tab[0][0]:
        return tab[0][1]
    for (a, va), (b, vb) in zip(tab, tab[1:]):
        if y <= b:
            return va + (vb - va) * (y - a) / (b - a)
    return tab[-1][1]


R_FAN, R_SPLIT, R_HUBC = 13.05, 6.6, 3.8
CASE_P = spl([(6.5, -2.6), (6.4, 0), (5.95, 4), (5.25, 9), (4.75, 12.2), (5.1, 13.1), (6.6, 14.1), (6.95, 15.5), (6.95, 18.4), (6.35, 20), (5.85, 20.9),
              (5.95, 23), (6.5, 26), (7.0, 29.5), (6.7, 32), (5.5, 35)], 5)
CASE_R = sorted((y, r) for r, y in CASE_P)
HUB_P = [(0.3, 3.5), (5, 3.65), (12.3, 3.95)]


def blades(bm, N, r0, r1, yc, c0, c1, st0, st1, camber, thick=0.09, nr=4, sweep=0.0, ph=0.0, edge=None):
    """一整級葉片：r0/r1 根部與葉尖半徑、c 弦長、st 安裝角（度；葉片前緣領先、後緣落後轉向）、camber 彎度。r1 可給函數 y→半徑。"""
    M = 7
    us = [-0.5 * math.cos(math.pi * i / (M - 1)) for i in range(M)]
    faces = []
    for i in range(N):
        rows = []
        for j in range(nr + 1):
            t = j / nr
            c = c0 + (c1 - c0) * t; st = math.radians(st0 + (st1 - st0) * t); th = thick * (1.25 - 0.6 * t)
            sec = []
            for side in (1, -1):
                for u in (us if side > 0 else us[-2:0:-1]):
                    w = camber * (1 - 4 * u * u) + side * th * math.sqrt(max(0.0, 0.25 - u * u)) * (1.15 - 0.9 * u) + (0.004 * side)
                    y = yc + sweep * t * t + c * (u * math.cos(st) - w * math.sin(st))
                    T = c * (-u * math.sin(st) - w * math.cos(st))
                    sec.append((y, T))
            row = []
            for y, T in sec:
                rt = r1(y) if callable(r1) else r1
                rb = r0(y) if callable(r0) else r0
                r = rb + (rt - rb) * t
                a = 2 * math.pi * i / N + ph + T / r
                row.append(bm.verts.new((r * math.sin(a), y, r * math.cos(a))))
            rows.append(row)
        K = len(rows[0])
        for a, b in zip(rows, rows[1:]):
            for k in range(K):
                f = bm.faces.new((a[k], a[(k + 1) % K], b[(k + 1) % K], b[k]))
                if edge and (k == 0 or k == K - 1):
                    f.material_index = 1
        bm.faces.new(rows[0][::-1]); bm.faces.new(rows[-1])


LP = empty("LP"); HP = empty("HP")

# --- 短艙（整流罩）---
NAC_P = spl([(14.25, 26), (15.8, 17), (16.8, 6), (17.0, -7), (16.5, -16), (15.5, -21.8), (14.5, -24.0), (13.5, -23.6), (12.75, -20), (12.75, -15.5),
             (13.15, -11.5), (13.2, -3), (13.3, 6), (13.5, 16), (13.95, 26)], 7)
nac = plain("nacelle", lambda bm: ringY(bm, NAC_P, 128), (NAC, LIP, DUCT), smooth_angle=0.7)
for p in nac.data.polygons:
    r_ = math.hypot(p.center.x, p.center.z)
    p.material_index = 1 if p.center.y < -20.6 else (2 if r_ < 14.0 and p.normal.x * p.center.x + p.normal.z * p.center.z < 0 else 0)
NAC_R = sorted((y, r) for r, y in NAC_P if r < 14.0 and y > -20)
COWL_P = spl([(7.0, -2.5), (7.75, 2), (8.45, 8), (8.8, 16), (8.6, 22), (8.1, 28), (7.3, 32), (6.0, 36.2)], 6)
COWL_R = [(y, r) for r, y in COWL_P]
# --- 核心整流罩、機匣、分流環 ---
plain("core_cowl", lambda bm: shell(bm, COWL_P, -0.3), (COWL,), smooth_angle=0.7)
plain("splitter", lambda bm: ringY(bm, [(6.45, -2.2), (6.42, -3.0), (6.62, -3.7), (6.95, -3.1), (7.05, -2.2)]), (LIP,))
plain("casing", lambda bm: shell(bm, CASE_P, 0.32), (CASE,), smooth_angle=0.7)
for y in (0.6, 12.6, 20.4, 24.2, 31.0):       # 機匣法蘭
    r = lin(CASE_R, y) + 0.3
    plain(f"flange{y}", lambda bm, y=y, r=r: ringY(bm, [(r - 0.1, y - 0.22), (r + 0.42, y - 0.22), (r + 0.42, y + 0.22), (r - 0.1, y + 0.22)]), (CASE,))
plain("front_hub", lambda bm: shell(bm, spl([(4.35, -5.0), (4.2, -3), (3.75, -1), (3.55, 0.05)], 5), -0.3), (CASE,))
plain("bearing_web", lambda bm: ringY(bm, [(1.3, -3.2), (4.0, -3.2), (4.0, -2.8), (1.9, -2.6), (1.9, -1.8), (1.3, -1.8)]), (CASE,))
plain("ogv", lambda bm: blades(bm, 38, lambda y: lin(COWL_R, y) + 0.02, lambda y: lin(NAC_R, y) - 0.03, 3.0, 2.8, 3.2, -14, -10, -0.10, 0.09), (VANE,))
plain("igv", lambda bm: blades(bm, 20, 4.05, lambda y: lin(CASE_R, y) - 0.02, -1.3, 1.5, 1.5, 0, 0, 0.0, 0.12), (VANE,))

# --- 風扇（低壓軸）---
FAN = plain("fan", lambda bm: blades(bm, 24, 4.2, R_FAN, -8.7, 5.2, 6.4, 20, 60, 0.055, 0.075, 9, 0.7, edge=True), (FAN_M, FAN_E), LP, 0.8)
plain("fan_hub", lambda bm: solidY(bm, [(0, -11.45), (4.05, -11.45), (4.32, -10.8), (4.4, -5.4), (3.2, -5.3), (2.2, -4.6), (1.0, -4.4), (0, -4.4)]), (GOLD,), LP)
SP_P = [(0, -17.6)] + spl([(0.55, -17.35), (1.9, -15.6), (3.2, -13.4), (4.1, -11.5)], 6)
plain("spinner", lambda bm: solidY(bm, SP_P + [(0, -11.5)]), (SPIN,), LP, 0.7)


def spiral(bm):
    tab = sorted((r, y) for r, y in SP_P); n = 70; prev = None
    for i in range(n + 1):
        t = i / n; a = t * 2 * math.pi * 1.15; r = 0.5 + 2.9 * t; w = 0.12 + 0.36 * math.sin(math.pi * min(1, t * 1.15)) ** 0.7 * 1.2 * (0.4 + t)
        row = [bm.verts.new((q * math.sin(a), lin(tab, q) - 0.07, q * math.cos(a))) for q in (max(0.1, r - w), r, r + w)]
        if prev:
            for k in range(2):
                bm.faces.new((prev[k], prev[k + 1], row[k + 1], row[k]))
        prev = row


plain("spiral", spiral, (WHITE,), LP)
plain("lp_shaft", lambda bm: solidY(bm, [(0, -4.6), (1.0, -4.6), (1.0, 25.0), (0, 25.0)], 48), (GOLD_S,), LP)
for q in range(2):                            # 軸上的白漆線：看得出在轉
    plain(f"lp_line{q}", lambda bm, q=q: box(bm, (-0.16, -4.3, 0.98 if q else -1.06), (0.16, 24.9, 1.06 if q else -0.98)), (WHITE,), LP)

# --- 高壓壓縮機 8 級（藍）---
NST = 8
STG = [1.5 + 1.42 * i for i in range(NST)]


def tip(y):
    return lin(CASE_R, y) - 0.07


plain("hp_drum", lambda bm: ringY(bm, [(3.5, 0.35), (3.62, 5), (3.95, 12.4), (3.95, 12.75), (1.55, 12.75), (1.55, 12.35), (3.5, 12.25), (3.2, 5), (3.08, 0.8), (1.6, 0.75), (1.6, 0.35)]), (HP_D,), HP)
for i, y in enumerate(STG):
    N = 34 + 3 * i; c = 1.0 - 0.055 * i
    plain(f"hpc_r{i}", lambda bm: blades(bm, N, lin(HUB_P, y) - 0.02, tip, y, c, c * 0.95, 30, 50, 0.05, 0.10, 3, ph=i * 0.37), (HP_B,), HP)
    plain(f"hpc_w{i}", lambda bm: ringY(bm, [(2.0, y - 0.26), (2.5, y - 0.12), (3.25, y - 0.12), (3.25, y + 0.12), (2.5, y + 0.12), (2.0, y + 0.26)], 64), (HP_W,), HP)
    if i < NST - 1:
        ys = y + 0.71
        plain(f"hpc_s{i}", lambda bm: blades(bm, N + 5, lin(HUB_P, ys) + 0.08, lambda q: lin(CASE_R, q) - 0.02, ys, c * 0.62, c * 0.62, -28, -20, -0.08, 0.10, 2), (VANE,))
plain("hp_shaft", lambda bm: ringY(bm, [(1.5, 12.7), (1.9, 12.7), (1.9, 24.0), (1.5, 24.0)], 64), (HP_D,), HP)

# --- 燃燒室 ---
plain("inner_case", lambda bm: shell(bm, [(2.55, 13.2), (2.55, 20.2), (3.4, 20.9)], 0.22), (CASE,))
plain("diffuser", lambda bm: shell(bm, [(3.95, 12.95), (3.6, 13.5), (2.7, 14.0)], -0.2), (CASE,))
plain("liner_out", lambda bm: shell(bm, spl([(6.1, 14.5), (6.42, 15.6), (6.4, 17.6), (6.05, 19.2), (5.72, 20.2)], 5), 0.24), (LINER,))
plain("liner_in", lambda bm: shell(bm, spl([(3.75, 14.5), (3.45, 15.6), (3.5, 17.6), (3.85, 19.2), (4.15, 20.2)], 5), -0.24), (LINER,))
plain("dome", lambda bm: ringY(bm, spl([(3.7, 14.5), (4.1, 14.15), (4.95, 14.0), (5.7, 14.15), (6.15, 14.5)], 4) + [(5.7, 14.42), (4.95, 14.3), (4.1, 14.42)]), (LINER,))
plain("fuel_ring", lambda bm: ringY(bm, [(7.42 + 0.3 * math.cos(2 * math.pi * i / 14), 13.25 + 0.3 * math.sin(2 * math.pi * i / 14)) for i in range(14)]), (COPPER,))
NFL = 16
CUTA = math.radians(35)                      # 切面法線在 (sin, cos) 座標裡的角度
FLA = [CUTA + math.pi / 2 + 2 * math.pi * i / NFL + 1e-3 for i in range(NFL)]    # 有兩顆剛好在切面上
for i, a in enumerate(FLA):
    s_, c_ = math.sin(a), math.cos(a)
    plain(f"nozzle{i}", lambda bm: tube(bm, catmull([(s_ * 7.3, 13.25, c_ * 7.3), (s_ * 6.2, 13.2, c_ * 6.2), (s_ * 5.15, 13.3, c_ * 5.15), (s_ * 4.93, 14.0, c_ * 4.93), (s_ * 4.93, 14.75, c_ * 4.93)], 5), 0.24, 12), (COPPER,))
    o = plain(f"swirl{i}", lambda bm: ringY(bm, [(0.34, 14.25), (0.62, 14.25), (0.74, 14.95), (0.44, 14.95)], 24), (LINER,))
    o.location = (s_ * 4.93, 0, c_ * 4.93)

FLAME_T = []


def flame_mat():
    m = new_mat("flame"); nt = m.node_tree; N, L = nt.nodes, nt.links
    b = nodes_of(m)[3]; out = next(n for n in N if n.type == "OUTPUT_MATERIAL"); N.remove(b)
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 14.9; mr.inputs["From Max"].default_value = 20.9; L.new(sp.outputs["Y"], mr.inputs["Value"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.25, 0.45, 1.0, 1); e[1].position, e[1].color = 1.0, (1.0, 0.16, 0.01, 1)
    for p_, c_ in ((0.10, (1.0, 0.58, 0.18, 1)), (0.45, (1.0, 0.30, 0.03, 1))):
        x = cr.color_ramp.elements.new(p_); x.color = c_
    L.new(mr.outputs["Result"], cr.inputs["Fac"])
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.3, 0.55, 1.3); L.new(tc.outputs["Object"], mp.inputs["Vector"]); FLAME_T.append(mp)
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.5; nz.inputs["Detail"].default_value = 4; L.new(mp.outputs["Vector"], nz.inputs["Vector"])
    n2 = N.new("ShaderNodeMapRange"); n2.inputs["From Min"].default_value = 0.34; n2.inputs["From Max"].default_value = 0.62; L.new(nz.outputs["Fac"], n2.inputs["Value"])
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
    f1 = N.new("ShaderNodeMath"); f1.operation = "SUBTRACT"; f1.inputs[0].default_value = 1.0; L.new(lw.outputs["Facing"], f1.inputs[1])
    a1 = N.new("ShaderNodeMath"); a1.operation = "MULTIPLY"; L.new(f1.outputs[0], a1.inputs[0]); L.new(n2.outputs["Result"], a1.inputs[1])
    fade = N.new("ShaderNodeMapRange"); fade.inputs["From Min"].default_value = 1.0; fade.inputs["From Max"].default_value = 0.55; L.new(mr.outputs["Result"], fade.inputs["Value"])
    a2 = N.new("ShaderNodeMath"); a2.operation = "MULTIPLY"; L.new(a1.outputs[0], a2.inputs[0]); L.new(fade.outputs["Result"], a2.inputs[1])
    em = N.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = P.get("flame", 1.9); L.new(cr.outputs["Color"], em.inputs["Color"])
    tr = N.new("ShaderNodeBsdfTransparent"); mx = N.new("ShaderNodeMixShader")
    L.new(a2.outputs[0], mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
    for a, v in (("surface_render_method", "BLENDED"), ("use_transparent_shadow", True), ("use_transparency_overlap", True)):
        try:
            setattr(m, a, v)
        except Exception:
            pass
    return m


FLAME = flame_mat()
FLAMES = []
for i, a in enumerate(FLA):
    if math.cos(a - CUTA) > 0.05:
        continue                              # 切掉的那半邊不畫火焰
    for k, sc_ in enumerate((1.0, 0.62)):     # 外焰＋焰心
        o = plain(f"flame{i}_{k}", lambda bm: lathe(bm, [(0, 14.9)] + [(sc_ * w, 14.9 + 5.9 * (0.6 + 0.4 * sc_) * t) for t, w in ((0.03, 0.35), (0.12, 0.72), (0.28, 0.98), (0.48, 1.0), (0.7, 0.8), (0.88, 0.45))] + [(0, 14.9 + 5.9 * (0.6 + 0.4 * sc_))], 28, "Y"), (FLAME,), smooth_angle=3.0)
        o.location = (math.sin(a) * 4.93, 0, math.cos(a) * 4.93); o.visible_shadow = False; FLAMES.append(o)

# --- 高壓渦輪 2 級（藍）、低壓渦輪 3 級（金）---
def stage(name, y, hub, N, mat, par, st=24, cam_=-0.20, c=1.05):
    plain(name, lambda bm: blades(bm, N, hub, tip, y, c, c * 0.95, st, st + 10, cam_, 0.20, 3), (mat,), par)


def ngv(name, y, hub, N, mat, c=1.0):
    plain(name, lambda bm: blades(bm, N, hub, lambda q: lin(CASE_R, q) - 0.02, y, c, c, -42, -42, 0.14, 0.20, 2), (mat,))


HOTB = HP_B
ngv("ngv0", 20.75, 4.1, 30, VANE_H)
for i, y in enumerate((21.85, 23.75)):
    stage(f"hpt{i}", y, 4.15, 44, HP_B, HP)
    plain(f"hpt_d{i}", lambda bm: ringY(bm, [(1.85, y - 0.62), (2.5, y - 0.3), (3.7, y - 0.3), (3.8, y - 0.6), (4.17, y - 0.6), (4.17, y + 0.6), (3.8, y + 0.6), (3.7, y + 0.3), (2.5, y + 0.3), (1.85, y + 0.62)]), (HP_W,), HP)
ngv("ngv1", 22.8, 4.25, 32, VANE_H, 0.9)
LPT = (25.65, 27.55, 29.45)
for i, y in enumerate(LPT):
    ngv(f"lngv{i}", y - 0.98, 4.2, 34 + 2 * i, VANE_H, 0.8)
    stage(f"lpt{i}", y, 4.0, 48, GOLD, LP)
plain("lpt_drum", lambda bm: solidY(bm, [(0, 24.9), (1.5, 24.9), (2.2, 25.2), (3.6, 25.2), (4.02, 25.05), (4.02, 30.05), (3.6, 30.1), (0, 30.1)]), (GOLD,), LP)
plain("tail_cone", lambda bm: solidY(bm, [(0, 30.35)] + spl([(3.95, 30.35), (3.8, 32), (2.95, 36), (1.5, 40.5), (0.35, 43.2)], 6) + [(0, 43.4)]), (CONE_T,), smooth_angle=0.8)
plain("exh_strut", lambda bm: blades(bm, 9, 3.6, lambda q: lin(CASE_R, q) - 0.02, 32.2, 1.9, 1.9, 0, 0, 0, 0.14), (VANE_H,))
# 機匣外的管線（切開後在核心整流罩裡看得到）
for i, a in enumerate((2.3, 2.75, 3.3, 3.9, 4.35)):
    plain(f"pipe{i}", lambda bm: tube(bm, catmull([(math.sin(a + 0.12 * math.sin(y)) * (lin(CASE_R, y) + 0.75), y, math.cos(a + 0.12 * math.sin(y)) * (lin(CASE_R, y) + 0.75)) for y in (2, 5, 8, 11, 13.0)], 5), 0.13, 10), (LINER if i % 2 else VANE,))

BPR = (R_FAN ** 2 - 7.0 ** 2) / (R_SPLIT ** 2 - R_HUBC ** 2)
STATS["bypass_area_ratio"] = round(BPR, 2)

# ---------------- 氣流（發光短線，照流道半徑與流速走） ----------------
CO = [(-62, 8.4), (-24, 7.2), (-11, 6.6), (-3, 6.3), (0, 6.2), (4, 5.75), (9, 5.05), (12.2, 4.6), (14.3, 5.9), (15.6, 6.2), (18, 6.0), (20.5, 5.5), (23, 5.75), (29.5, 6.7), (35, 5.2), (64, 5.4)]
CI = [(-62, 1.6), (-20, 1.4), (-17.5, 1.6), (-11.3, 4.7), (-5, 4.6), (0, 3.75), (12.4, 4.15), (14.3, 4.0), (16, 3.7), (18, 3.75), (20.5, 4.3), (30, 4.2), (36, 3.3), (43, 1.0), (64, 0.5)]
BO = [(-62, 15.5), (-30, 13.4), (-20, 12.3), (-11, 12.7), (0, 12.8), (26, 13.4), (64, 14.2)]
BI = [(-62, 8.8), (-24, 7.6), (-11, 7.0), (-3.7, 7.3), (2, 8.2), (8, 8.9), (16, 9.2), (22, 9.0), (28, 8.5), (36.2, 6.6), (64, 6.3)]
CV = [(-62, 1.15), (-12, 1.15), (0, 0.85), (12, 0.36), (14.5, 0.26), (16.5, 0.45), (20.5, 1.1), (24, 1.35), (30, 1.4), (36, 1.75), (64, 1.8)]
BV = [(-62, 1.2), (-12, 1.25), (0, 1.5), (26, 1.8), (64, 1.8)]
CC = [(-62, (0.16, 0.45, 1.0)), (1, (0.16, 0.45, 1.0)), (6, (0.24, 0.56, 1.0)), (13.6, (0.45, 0.74, 1.0)), (15.2, (1.0, 0.42, 0.08)), (18, (1.0, 0.62, 0.20)), (23, (1.0, 0.40, 0.06)), (31, (1.0, 0.24, 0.03)), (64, (0.6, 0.09, 0.02))]


def tof(vt):
    ys, ts = [-62.0], [0.0]
    while ys[-1] < 64:
        y = ys[-1]; ts.append(ts[-1] + 0.25 / lin(vt, y)); ys.append(y + 0.25)
    return [(t / ts[-1], y) for t, y in zip(ts, ys)], ts[-1]


CT, CT_L = tof(CV); BT, BT_L = tof(BV)


def air_mat():
    m = new_mat("air"); nt = m.node_tree; N, L = nt.nodes, nt.links
    b = nodes_of(m)[3]; out = next(n for n in N if n.type == "OUTPUT_MATERIAL"); N.remove(b)
    oi = N.new("ShaderNodeObjectInfo"); em = N.new("ShaderNodeEmission"); L.new(oi.outputs["Color"], em.inputs["Color"])
    em.inputs["Strength"].default_value = P.get("air", 2.6); L.new(em.outputs[0], out.inputs["Surface"])
    return m


AIR = air_mat()
_bm = bmesh.new()
lathe(_bm, [(0, -0.5), (0.35, -0.42), (0.5, -0.2), (0.5, 0.2), (0.35, 0.42), (0, 0.5)], 8, "Y")
AIR_ME = bpy.data.meshes.new("air"); _bm.to_mesh(AIR_ME); _bm.free(); AIR_ME.materials.append(AIR)
for p in AIR_ME.polygons:
    p.use_smooth = True
KC, KB = P.get("kc", 4), P.get("kb", 6)         # 整支片走幾趟（整數才接得回第 1 格）
AIRS = []
for kind, n in (("C", P.get("n_core", 300)), ("B", P.get("n_byp", 210))):
    for i in range(n):
        o = bpy.data.objects.new(f"air{kind}{i}", AIR_ME); C_MAIN.objects.link(o); o.visible_shadow = False
        q = rng.random()
        if kind == "C":                        # 核心氣流集中在切面附近（有些在切面前一點點），才不會被葉片擋住
            a = rng.uniform(86.5, 97) if q < 0.44 else rng.uniform(263, 273.5) if q < 0.88 else rng.uniform(97, 263)
        else:
            a = rng.uniform(91, 112) if q < 0.36 else rng.uniform(248, 269) if q < 0.72 else rng.uniform(112, 248)
        AIRS.append((o, kind, (i * 0.61803) % 1.0, rng.uniform(0.12, 0.88), math.radians(a) + CUTA))


def place_air(f):
    s = (f - 1) / (NF - 1)
    vis = 1.0
    for o, kind, ph, u, a in AIRS:
        T, K, ro, ri, vt = (CT, KC, CO, CI, CV) if kind == "C" else (BT, KB, BO, BI, BV)
        t = (ph + s * K) % 1.0
        i = min(len(T) - 2, int(t * (len(T) - 1)))
        while T[i][0] > t and i > 0:
            i -= 1
        while T[i + 1][0] < t and i < len(T) - 2:
            i += 1
        t0, y0 = T[i]; t1, y1 = T[i + 1]
        y = y0 + (y1 - y0) * (t - t0) / max(1e-9, t1 - t0)
        r = lin(ri, y) + (lin(ro, y) - lin(ri, y)) * u
        r2 = lin(ri, y + 0.5) + (lin(ro, y + 0.5) - lin(ri, y + 0.5)) * u
        v = lin(vt, y)
        ln = (1.0 if kind == "C" else 1.5) * v * 1.25 + 0.12
        w = (0.15 + 0.05 * ss((y + 4) / 5) * (1 - ss((y - 34) / 8)) if kind == "C" else 0.17) * min(1.0, (t / 0.05), (1 - t) / 0.12)
        o.location = (r * math.sin(a), y, r * math.cos(a))
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = Vector(((r2 - r) * math.sin(a), 0.5, (r2 - r) * math.cos(a))).to_track_quat("Y", "Z")
        o.scale = (max(0.001, w), ln, max(0.001, w))
        if kind == "C":
            for (ya, ca), (yb, cb) in zip(CC, CC[1:]):
                if ya <= y <= yb:
                    q = (y - ya) / (yb - ya); o.color = (*[p + (r_ - p) * q for p, r_ in zip(ca, cb)], 1); break
        else:
            o.color = (0.30, 0.68, 0.95, 1)


# ---------------- 飛機後機身 ----------------
FX, FZ, FR = -58.0, -7.0, 27.0


def fus(bm):
    st = [(-330, 1.0, 0), (30, 1.0, 0), (70, 0.93, 1.5), (110, 0.77, 5), (150, 0.55, 10), (185, 0.32, 15), (205, 0.12, 18)]
    ys = [-330 + 535 * i / 60 for i in range(61)]
    sm = [pchip_eval([s[0] for s in st], [s[k] for s in st], pchip_slopes([s[0] for s in st], [s[k] for s in st]), y) for y in ys for k in (1, 2)]
    rows = []
    for i, y in enumerate(ys):
        k, dz = sm[2 * i], sm[2 * i + 1]
        rows.append([bm.verts.new((FX + FR * k * math.sin(2 * math.pi * j / 96), y, FZ + dz + FR * k * math.cos(2 * math.pi * j / 96))) for j in range(96)])
    for a, b in zip(rows, rows[1:]):
        for j in range(96):
            f = bm.faces.new((a[j], a[(j + 1) % 96], b[(j + 1) % 96], b[j]))
            ang = 360 * (j + 0.5) / 96
            f.material_index = 1 if 118 < ang < 242 else 2 if (112 < ang < 118 or 242 < ang < 248) else 0
    bm.faces.new(rows[0]); bm.faces.new(rows[-1][::-1])


plain("fuselage", fus, (SKIN, BELLY, STRIPE), smooth_angle=0.8, coll=C_ENV)
WIN = glow("cabin", (1.0, 0.62, 0.28), 1.6)
for i in range(12):
    y = -46 - 15 * i
    a = math.radians(74)
    def win(bm, y=y, k=0):
        pts = rrect_pts(0, 0, 3.4 - 0.7 * k, 4.6 - 0.7 * k, 2.4 - 0.4 * k, 6)
        M = Matrix.Translation((FX + math.sin(a) * (FR + 0.0), y, FZ + math.cos(a) * (FR + 0.0))) @ Matrix.Rotation(a, 4, "Y") @ Matrix.Rotation(math.pi / 2, 4, "Z")
        n0 = set(bm.verts); prism(bm, pts, -0.8, 0.30 + 0.12 * k)
        bmesh.ops.transform(bm, matrix=M, verts=[v for v in bm.verts if v not in n0])
    plain(f"winf{i}", win, (DARK,), coll=C_ENV)
    plain(f"win{i}", lambda bm: win(bm, y, 1), (WIN,), coll=C_ENV)


def foil(bm, secs):
    """幾個翼剖面放樣：secs=[(中心 (x,z), 前緣 y, 弦長, 厚度, 厚度方向 (x,z))]。"""
    rows = []
    for (x, z), y0, c, th, (tx, tz) in secs:
        up = [(u, 0.5 * th * (2.97 * math.sqrt(u) - 1.26 * u - 3.52 * u * u + 2.84 * u ** 3 - 1.03 * u ** 4) / 1.0) for u in [((1 - math.cos(math.pi * i / 14)) / 2) for i in range(15)]]
        pts = [(u, w) for u, w in up] + [(u, -w) for u, w in up[-2:0:-1]]
        rows.append([bm.verts.new((x + tx * w, y0 + c * u, z + tz * w)) for u, w in pts])
    K = len(rows[0])
    for a, b in zip(rows, rows[1:]):
        for k in range(K):
            bm.faces.new((a[k], a[(k + 1) % K], b[(k + 1) % K], b[k]))
    bm.faces.new(rows[0][::-1]); bm.faces.new(rows[-1])


plain("pylon", lambda bm: foil(bm, [((-15.8, -2.0), -6, 34, 4.4, (0, 1)), ((-36, -4.0), -12, 46, 5.2, (0, 1))]), (PYL,), smooth_angle=0.6, coll=C_ENV)
plain("fin", lambda bm: foil(bm, [((FX, 14), 58, 105, 9, (1, 0)), ((FX, 118), 132, 58, 6, (1, 0))]), (BELLY,), smooth_angle=0.6, coll=C_ENV)
for s in (1, -1):
    plain(f"stab{s}", lambda bm: foil(bm, [((FX, 116), 126, 56, 5.5, (0, 1)), ((FX + s * 105, 112), 172, 26, 2.6, (0, 1))]), (SKIN,), smooth_angle=0.6, coll=C_ENV)
plain("navlight", lambda bm: bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.2, matrix=Matrix.Translation((FX, 192, 117))), (glow("nav", (1, 1, 1), 6),), coll=C_ENV)

# ---------------- 跑道（往 +Y 後退；所有東西都是 1200 一個週期） ----------------
GZ, PER = -70.0, 1200.0
GROUND = empty("ground", (FX, 0, GZ))


def asphalt():
    m = new_mat("asphalt"); nt, N, L, b = nodes_of(m)
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.11, 0.0015, 0.1)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 1.0; n1.inputs["Detail"].default_value = 7; L.new(mp.outputs["Vector"], n1.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.33, (0.022, 0.024, 0.030, 1); e[1].position, e[1].color = 0.72, (0.070, 0.074, 0.086, 1)
    L.new(n1.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.55
    return m


plain("runway", lambda bm: box(bm, (-460, -3000, -4), (460, 14000, 0)), (asphalt(),), None, coll=C_ENV).location = (FX, 0, GZ)
plain("grass", lambda bm: box(bm, (-14000, -3000, -12), (14000, 14000, -6)), (plastic("grass", (0.028, 0.045, 0.020), 0.95),), None, coll=C_ENV).location = (FX, 0, GZ)
PAINT = plastic("runway_paint", (0.34, 0.34, 0.33), 0.6)
plain("edge_lines", lambda bm: [box(bm, (s * 425 - 9, -3000, 0.5), (s * 425 + 9, 14000, 1.6)) for s in (1, -1)], (PAINT,), None, coll=C_ENV).location = (FX, 0, GZ)
plain("dashes", lambda bm: [box(bm, (-9, i * PER, 0.5), (9, i * PER + 620, 1.6)) for i in range(-15, 9)], (PAINT,), GROUND, coll=C_ENV)
LAMP = glow("lamp", (1.0, 0.62, 0.25), 9)
plain("lamps", lambda bm: [bmesh.ops.create_icosphere(bm, subdivisions=1, radius=5.5, matrix=Matrix.Translation((s * 470, i * PER / 2, 9))) for s in (1, -1) for i in range(-28, 18)], (LAMP,), GROUND, coll=C_ENV)
TAXI = glow("taxi", (0.10, 0.30, 1.0), 9)
plain("taxi", lambda bm: [bmesh.ops.create_icosphere(bm, subdivisions=1, radius=4.5, matrix=Matrix.Translation((s * 900, i * PER / 2 + 200, 9))) for s in (1, -1) for i in range(-28, 18)], (TAXI,), GROUND, coll=C_ENV)


def hills(bm, r, h, seed):
    rg = random.Random(seed); fs = [(rg.uniform(3, 22), rg.uniform(0, 6.3), rg.uniform(0.2, 1)) for _ in range(9)]
    prev = None
    for i in range(181):
        a = math.pi * i / 180
        z = h * (0.55 + 0.45 * sum(k * math.sin(w * a + p) for w, p, k in fs) / 2.4)
        row = [bm.verts.new((r * math.cos(a), r * math.sin(a), q)) for q in (-90, max(20, z))]
        if prev:
            bm.faces.new((prev[0], row[0], row[1], prev[1]))
        prev = row


plain("hill_far", lambda bm: hills(bm, 13000, 760, 5), (plastic("hill_a", (0.10, 0.11, 0.17), 1.0),), coll=C_ENV)
plain("hill_near", lambda bm: hills(bm, 11000, 380, 8), (plastic("hill_b", (0.035, 0.045, 0.06), 1.0),), coll=C_ENV)
TOWN = glow("town", (1.0, 0.66, 0.32), 7)
plain("town", lambda bm: [bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rng.uniform(9, 20), matrix=Matrix.Translation((10400 * math.cos(a), 10400 * math.sin(a), rng.uniform(-40, 60)))) for a in [rng.uniform(0.3, 2.84) for _ in range(130)]], (TOWN,), coll=C_ENV)

# ---------------- 光 ----------------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn = world.node_tree
bg = next(n for n in wn.nodes if n.type == "BACKGROUND")
tcw = wn.nodes.new("ShaderNodeTexCoord"); sep = wn.nodes.new("ShaderNodeSeparateXYZ")
wn.links.new(tcw.outputs["Generated"], sep.inputs[0])
crw = wn.nodes.new("ShaderNodeValToRGB"); e = crw.color_ramp.elements
mrw = wn.nodes.new("ShaderNodeMapRange"); mrw.inputs["From Min"].default_value = -1.0
e[0].position, e[0].color = 0.47, (0.045, 0.05, 0.065, 1)
e[1].position, e[1].color = 0.95, (0.07, 0.12, 0.27, 1)
for p_, c_ in ((0.502, (1.0, 0.46, 0.17, 1)), (0.54, (0.85, 0.40, 0.24, 1)), (0.61, (0.36, 0.30, 0.40, 1)), (0.72, (0.13, 0.19, 0.38, 1))):
    x_ = crw.color_ramp.elements.new(p_); x_.color = c_
wn.links.new(sep.outputs["Z"], mrw.inputs["Value"]); wn.links.new(mrw.outputs["Result"], crw.inputs["Fac"]); wn.links.new(crw.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world_k", 0.8)


def area(name, loc, aim, size, power, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = power; ld.color = col
    ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    stat("lights")
    return ob


sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 3.6); sun.angle = math.radians(4); sun.color = (1.0, 0.68, 0.42)
for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 3.0)):
    try:
        setattr(sun, k_, v_)
    except Exception as ex:
        print("sun", k_, ex)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
so.rotation_euler = (Vector((0, 0, 0)) - Vector((95, -60, 48))).to_track_quat("-Z", "Y").to_euler()
DLIGHTS = [area("top_soft", (10, 6, 80), (0, 8, 0), 60, 1.0, (0.86, 0.92, 1.0)), area("rim", (-30, 62, 46), (0, 14, 0), 26, 1.0, (0.70, 0.84, 1.0)),
           area("strip", (55, -30, 40), (0, 6, 0), 18, 1.0, (1.0, 0.84, 0.64))]
DL_W = [P.get("top_w", 3.4e4), P.get("rim_w", 3.0e4), P.get("strip_w", 4.0e4)]
_il = bpy.data.lights.new("inlet_fill", "POINT"); _il.color = (1.0, 0.86, 0.70); _il.shadow_soft_size = 4.0; _il.use_shadow = False; _il.energy = P.get("inlet_w", 9000)
_io = bpy.data.objects.new("inlet_fill", _il); sc.collection.objects.link(_io); _io.location = (10, -36, 8)
FIRE = []
for s in (1, -1):                         # 火光：打在燃燒室和渦輪上
    ld = bpy.data.lights.new("fire", "POINT"); ld.color = (1.0, 0.42, 0.10); ld.shadow_soft_size = 1.0; ld.use_shadow = False
    ob = bpy.data.objects.new("fire", ld); sc.collection.objects.link(ob)
    a = CUTA + s * math.radians(84); ob.location = (math.sin(a) * 5.0, 18.0, math.cos(a) * 5.0); FIRE.append(ld)

# ---------------- 相機 ----------------
# ---------------- 相機 ----------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 20000
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
cam.data.dof.focus_object = tgt
sc.camera = cam
EXT = ((36, -90, 34), (-5, 0, -1), 38)
SHOTS = [(1, *EXT), (24, (34, -84, 38), (-4, 0, -1), 38), (74, (24, -56, 66), (0, 3, 0), 40), (100, (20, -46, 62), (0, 0, 0), 42), (150, (16, -40, 60), (0, 1.5, 0), 42),
         (182, (14, -5, 44), (1.2, 9.4, 0), 48), (214, (13, -3, 42), (1.0, 10.4, 0), 49), (246, (11, 0, 40), (0, 16.6, 0.4), 48), (284, (12, 2, 38), (0, 17.6, 0.4), 48),
         (312, (13, 7, 36), (0, 26.2, 0.6), 50), (336, (14, 5, 39), (0, 25.4, 0.5), 48), (364, (20, -42, 66), (1.0, 6.5, 0), 38), (394, (22, -46, 66), (0.6, 5, 0), 39),
         (442, (34, -86, 37), (-4, 0, -1), 38), (NF, *EXT)]
SHOTS = [tuple(s) for s in P.get("shots", SHOTS)]
_SX = [s[0] for s in SHOTS]
CURVES = []
for comp in range(7):
    ys = [(list(s[1]) + list(s[2]) + [s[3]])[comp] for s in SHOTS]
    CURVES.append((ys, pchip_slopes(_SX, ys)))

# ---------------- 時間軸：低壓軸轉角（度）、跑道位移 ----------------
W0 = 13.0                                 # 廣角每格 13°；特寫放慢，葉片才看得清楚
SP = {"mid": 3.0}


def rate(f):
    m = SP["mid"]
    return keyf(f, [(1, W0), (34, W0), (92, m), (330, m), (356, m * 1.5), (392, m * 1.8), (436, W0), (NF, W0)])


def integrate():
    A = [0.0] * (NF + 2)
    for f in range(2, NF + 2):
        A[f] = A[f - 1] + rate(f - 0.5)
    return A


LPA = integrate(); _t = round((LPA[NF] - LPA[1]) / 360) * 360
for _ in range(60):
    SP["mid"] *= 1 + 0.5 * (_t - (LPA[NF] - LPA[1])) / 1100; LPA = integrate()
GT = round((LPA[NF] - LPA[1]) * (60.0 / W0) / PER) * PER
GK = GT / (LPA[NF] - LPA[1])
STATS.update({"lp_mid_deg": SP["mid"], "lp_total": LPA[NF] - LPA[1], "ground_total": GT, "core_frames": CT_L, "byp_frames": BT_L})


def at(T, fl):
    f0 = max(1, min(NF, int(math.floor(fl)))); fr = fl - f0
    return T[f0] + (T[f0 + 1] - T[f0]) * fr


R_NAC, R_HP = 17.6, 7.6


def update(scene, depsgraph=None):
    f = scene.frame_current + scene.frame_subframe
    a = at(LPA, f)
    LP.rotation_euler = (0, math.radians(a), 0)
    HP.rotation_euler = (0, math.radians(a * 1.7), 0)
    g = (a - LPA[1]) * GK
    GROUND.location = (FX, g, GZ)
    ca = R_NAC * (1 - ramp(f, 38, 84)) + R_NAC * ramp(f, 396, 434)
    for v in CLIP["A"]:
        v.outputs[0].default_value = ca
    cb = R_HP * (1 - ramp(f, 148, 180)) + R_HP * ramp(f, 424, 436)
    for v in CLIP["B"]:
        v.outputs[0].default_value = cb
    yw = 999.0
    if 338 <= f <= 402:
        yw = 32 - 50 * (((f - 338) % 32) / 32) if f < 402 else 999.0
    for v in PULSE:
        v.outputs[0].default_value = yw
    place_air(f)
    for mp in FLAME_T:
        mp.inputs["Location"].default_value = (0, -0.16 * f, 0.02 * f)
    fl = 1 + 0.12 * math.sin(f * 1.9) + 0.08 * math.sin(f * 3.1 + 1)
    op = ramp(f, 50, 84) * (1 - ramp(f, 396, 424))
    for o in FLAMES:
        o.hide_render = op < 0.01
        o.scale = (1, 1, 1)
    for ld in FIRE:
        ld.energy = P.get("fire_w", 700) * fl * op
    v = [pchip_eval(_SX, ys, ms, f) for ys, ms in CURVES]
    la, tt = Vector(v[0:3]), Vector(v[3:6])
    cam.data.lens = v[6]
    d = la - tt
    hk = P.get("shake", 0.0016) * d.length * (1 - ramp(f, 440, NF)) * ramp(f, 1, 20)
    la = la + Vector((math.sin(f * 0.051) + 0.5 * math.sin(f * 0.137 + 1), math.sin(f * 0.043 + 2), math.sin(f * 0.061 + 4))) * hk
    cam.location = la; tgt.location = tt
    roll = -math.radians(P.get("roll", 12)) * ramp(f, 148, 186) * (1 - ramp(f, 330, 364))   # 近景把引擎轉正一點，直幅比較好讀
    cam.rotation_euler = ((tt - la).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), roll)).to_euler()
    cam.data.clip_start = max(1.0, d.length * 0.05)
    close = 1 - ss((d.length - 70) / 28)
    cam.data.dof.aperture_fstop = P.get("fstop", 0.10)
    for o, w in zip(DLIGHTS, DL_W):
        o.data.energy = w * (0.25 + 0.75 * op) * (0.45 + 0.55 * close)


bpy.app.handlers.frame_change_pre.clear()
bpy.app.handlers.frame_change_pre.append(update)

# ---------------- 渲染設定 ----------------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
                  ("shadow_resolution_scale", 1.0), ("use_gtao", True), ("volumetric_end", 400.0), ("volumetric_start", 2.0),
                  ("use_volumetric_shadows", True), ("volumetric_tile_size", P.get("vtile", "8"))):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
if P.get("mblur", P.get("blur", False)):   # scenes.json 用 blur（和其他 20 秒片型一樣）；快門照輸出格率換算成 180°
    r.use_motion_blur = True
    r.motion_blur_shutter = P.get("shutter", 0.5 * 24 / P.get("out_fps", 24))
    try:
        sc.eevee.motion_blur_steps = P.get("mb_steps", 1)
    except Exception as ex:
        print("mb", ex)
r.resolution_x, r.resolution_y = P.get("w", 720), P.get("h", 1280)
r.resolution_percentage = P.get("pct", 100)
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = P.get("look", "AgX - Medium High Contrast")
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", 0.15)
if P.get("bloom", True):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); gl_ = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.5), ("Strength", 0.45), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "frames": NF, "shots": [s[0] for s in SHOTS]}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "jet_engine.blend"))
r.image_settings.file_format = "PNG"
if P.get("anim"):   # 60 格輸出：handler 照小數格算，見 _smooth.py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _smooth
    for i, t in _smooth.out_times(F0, F1, 24, P.get("out_fps", 24)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        _smooth.goto(sc, t, lerp=False)
        update(sc)                 # frame_set 到目前這格時不會觸發 handler（第 1 格會停在建場景時的狀態）
        r.filepath = path
        bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [NF - 20]):
        sc.frame_set(fr)
        update(sc)
        t0 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}{'_clay' if CLAY else ''}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")
