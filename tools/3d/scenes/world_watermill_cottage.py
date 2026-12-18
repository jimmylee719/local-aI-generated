"""黃昏水車小屋：全程式生成、一層一層「長出來」的 Blender 場景（逐層搭建 Shorts 用，代號 cottage）。
沿用 world_cat_street.py 的做法（mat()+WIPE_T 黏土掃成真材質、pop() 彈出、bmesh 合併、相機+target、EEVEE+AgX+Bloom）。
層：1 地形（挖出河道）→ 2 粗模 → 3 細模（一顆顆石頭、木構架、窗、水車）→ 4 茅草屋頂 → 5 材質 → 6 自然（草、花、石、樹、籬笆）
    → 7 生命（放水、水車開始轉、炊煙、蝴蝶、黃金時刻）→ 8 成品（環繞鏡頭）。
用法：Blender -b --factory-startup -noaudio -P world_watermill_cottage.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct step raytrace save_blend exposure lens
"""
import bpy, bmesh, math, random, json, sys, os, time
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
F0, F1 = P.get("frames", [1, 1260])
sc.frame_start, sc.frame_end = F0, F1
PREF = bpy.context.preferences.edit

# 時間軸（格）：每一層開始的格數
T = {"terrain": 1, "block": 150, "model": 290, "roof": 470, "mat": 610, "nature": 730, "life": 880, "final": 1060,
     "end": 1260}
T.update(P.get("timeline", {}))
STATS = {}
HOUSE = (-4.0, 4.0, 0.0, 5.0)        # x0 x1 y0 y1
RIDGE_Z, WALL_Z, STONE_Z = 7.6, 5.0, 2.6
SLOPE = (RIDGE_Z - WALL_Z) / 2.5     # 屋頂斜率
WHEEL_C = Vector((-1.0, -1.25, 1.92))
WHEEL_R, WHEEL_W = 2.35, 0.85
WATER_Z = -0.12
CHIM = Vector((3.35, 2.5, 0))


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


def hexc(h):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def coll(name, link=True):
    c = bpy.data.collections.new(name)
    if link:
        sc.collection.children.link(c)
    return c


C_WORLD = coll("world")


def keys_linear(fn):
    PREF.keyframe_new_interpolation_type = "LINEAR"
    try:
        fn()
    finally:
        PREF.keyframe_new_interpolation_type = "BEZIER"


# ---------- 全域控制值 ----------
def value_group(name):
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
    v = ng.nodes.new("ShaderNodeValue")
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(v.outputs[0], out.inputs[0])
    return ng, v


def key_value(v, pairs):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


G_WIPE, V_WIPE = value_group("WIPE_T")   # 材質由近到遠掃過（y < 值 的地方換成真材質）
G_GLOW, V_GLOW = value_group("GLOW")     # 窗戶亮燈
G_TIME, V_TIME = value_group("TIME")     # 秒，給水面流動用
key_value(V_WIPE, [(1, -20.0), (T["mat"], -20.0), (T["nature"] - 12, 95.0)])
key_value(V_GLOW, [(1, 0.0), (T["life"] + 40, 0.0), (T["life"] + 110, 1.0)])
keys_linear(lambda: key_value(V_TIME, [(1, 0.0), (1261, 1260 / 24)]))

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def sk(n, name, typ=None, out=False):
    socks = n.outputs if out else n.inputs
    cands = [s for s in socks if s.name == name and (typ is None or s.type == typ)]
    for s in cands:
        if getattr(s, "is_available", getattr(s, "enabled", True)):
            return s
    if cands:
        return cands[0]
    raise KeyError(f"{n.bl_idname}.{name}/{typ}")


def put(L, sock, v):
    if isinstance(v, bpy.types.NodeSocket):
        L.new(v, sock)
    else:
        sock.default_value = v


def mixc(N, L, fac, a, b, blend="MIX"):
    n = N.new("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = blend
    put(L, sk(n, "Factor", "VALUE"), fac)
    put(L, sk(n, "A", "RGBA"), a if not isinstance(a, tuple) else (*a, 1) if len(a) == 3 else a)
    put(L, sk(n, "B", "RGBA"), b if not isinstance(b, tuple) else (*b, 1) if len(b) == 3 else b)
    return sk(n, "Result", "RGBA", out=True)


def ramp(N, L, fac, stops, interp="LINEAR"):
    cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = interp
    e = cr.color_ramp.elements
    for i, (p, c) in enumerate(stops):
        el = e[i] if i < 2 else e.new(p)
        el.position, el.color = p, (*c, 1)
    L.new(fac, cr.inputs["Fac"])
    return cr.outputs["Color"]


def noise(N, L, scale, detail=4, vec=None, coord="Object", rough=0.5, mapping=None):
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail; nz.inputs["Roughness"].default_value = rough
    if vec is None:
        tc = N.new("ShaderNodeTexCoord"); vec = tc.outputs[coord]
    if mapping:
        mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = mapping
        L.new(vec, mp.inputs["Vector"]); vec = mp.outputs["Vector"]
    L.new(vec, nz.inputs["Vector"])
    return nz


def attr(N, name="rnd", kind="GEOMETRY"):
    a = N.new("ShaderNodeAttribute"); a.attribute_name = name; a.attribute_type = kind
    return a.outputs["Fac"]


def bump(N, L, h, strength, bsdf, dist=0.1):
    b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = strength
    try:
        b.inputs["Distance"].default_value = dist
    except Exception:
        pass
    L.new(h, b.inputs["Height"]); L.new(b.outputs["Normal"], bsdf.inputs["Normal"])
    return b


def mat(name, col=(0.5, 0.5, 0.5), rough=0.6, metal=0.0, build=None, emis=None, ek=0.0, glow=False, wipe=True,
        alpha=None, method=None, grid=False):
    """真材質＋黏土材質混合：WIPE_T 值決定顯示哪個。build(N, L, bsdf) 自訂程序貼圖。"""
    if name in M:
        return M[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    real = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    real.inputs["Roughness"].default_value = rough
    real.inputs["Metallic"].default_value = metal
    real.inputs["Base Color"].default_value = (*col, 1)
    if build:
        build(N, L, real)
    if emis is not None:
        real.inputs["Emission Color"].default_value = (*emis, 1)
        if glow:
            g = gnode(nt, G_GLOW)
            k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = ek
            L.new(g.outputs[0], k.inputs[0]); L.new(k.outputs[0], real.inputs["Emission Strength"])
        else:
            real.inputs["Emission Strength"].default_value = ek
    if alpha is not None:
        if isinstance(alpha, bpy.types.NodeSocket):
            L.new(alpha, real.inputs["Alpha"])
        else:
            real.inputs["Alpha"].default_value = alpha
    if method:
        for attr_, v in (("surface_render_method", method), ("blend_method", "BLEND")):
            try:
                setattr(m, attr_, v); break
            except Exception:
                pass
    if wipe:
        clay = N.new("ShaderNodeBsdfPrincipled")
        clay.inputs["Base Color"].default_value = (0.3, 0.3, 0.32, 1); clay.inputs["Roughness"].default_value = 0.8
        geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
        L.new(geo.outputs["Position"], sep.inputs[0])
        if grid:   # 地形黏土上畫 1 公尺格線，看得出地形起伏
            lines = []
            for ax in ("X", "Y"):
                fr_ = N.new("ShaderNodeMath"); fr_.operation = "FRACT"; L.new(sep.outputs[ax], fr_.inputs[0])
                sb = N.new("ShaderNodeMath"); sb.operation = "SUBTRACT"; sb.inputs[1].default_value = 0.5; L.new(fr_.outputs[0], sb.inputs[0])
                ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(sb.outputs[0], ab.inputs[0])
                gt = N.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.475; L.new(ab.outputs[0], gt.inputs[0])
                lines.append(gt.outputs[0])
            mx = N.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; L.new(lines[0], mx.inputs[0]); L.new(lines[1], mx.inputs[1])
            L.new(mixc(N, L, mx.outputs[0], (0.3, 0.3, 0.32), (0.1, 0.16, 0.24)), clay.inputs["Base Color"])
        w = gnode(nt, G_WIPE)
        mr = N.new("ShaderNodeMath"); mr.operation = "SUBTRACT"
        L.new(w.outputs[0], mr.inputs[0]); L.new(sep.outputs["Y"], mr.inputs[1])
        cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.use_clamp = True; cl.inputs[1].default_value = 0.8
        L.new(mr.outputs[0], cl.inputs[0])
        mix = N.new("ShaderNodeMixShader")
        L.new(cl.outputs[0], mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
        L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


# ---------- 程序貼圖 ----------
def b_stone(N, L, bs):
    c = ramp(N, L, attr(N), [(0.0, hexc("#8d8a84")), (0.25, hexc("#b9b2a5")), (0.45, hexc("#6f6c69")),
                              (0.62, hexc("#a8927a")), (0.8, hexc("#d2cbbd")), (1.0, hexc("#7c7f86"))])
    nz = noise(N, L, 7, 6)
    c2 = mixc(N, L, 0.35, c, nz.outputs["Color"], "MULTIPLY")
    gn = N.new("ShaderNodeNewGeometry"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(gn.outputs["Normal"], sp.inputs[0])
    mz = N.new("ShaderNodeMapRange"); mz.inputs["From Min"].default_value = 0.55; mz.inputs["From Max"].default_value = 0.9
    L.new(sp.outputs["Z"], mz.inputs["Value"])
    nm = noise(N, L, 4, 3)
    mm = N.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.use_clamp = True
    L.new(mz.outputs["Result"], mm.inputs[0]); L.new(nm.outputs["Fac"], mm.inputs[1])
    mm2 = N.new("ShaderNodeMath"); mm2.operation = "MULTIPLY"; mm2.use_clamp = True; mm2.inputs[1].default_value = 1.6
    L.new(mm.outputs[0], mm2.inputs[0])
    L.new(mixc(N, L, mm2.outputs[0], c2, hexc("#7c9a35")), bs.inputs["Base Color"])
    bump(N, L, nz.outputs["Fac"], 0.35, bs)


def b_wood(dark=1.0):
    def f(N, L, bs):
        c = ramp(N, L, attr(N), [(0.0, tuple(x * dark for x in hexc("#6b4428"))), (0.5, tuple(x * dark for x in hexc("#86593a"))),
                                  (1.0, tuple(x * dark for x in hexc("#5a3a22")))])
        nz = noise(N, L, 3.0, 8, mapping=(1.0, 1.0, 14.0))
        nz2 = noise(N, L, 3.0, 8, mapping=(14.0, 1.0, 1.0))
        g = mixc(N, L, 0.5, nz.outputs["Color"], nz2.outputs["Color"])
        L.new(mixc(N, L, 0.45, c, g, "MULTIPLY"), bs.inputs["Base Color"])
        bump(N, L, nz.outputs["Fac"], 0.25, bs)
    return f


def b_thatch(N, L, bs):
    c = ramp(N, L, attr(N), [(0.0, hexc("#9a7442")), (0.35, hexc("#c49a5c")), (0.7, hexc("#b58a4e")), (1.0, hexc("#7d5a33"))])
    nz = noise(N, L, 2.0, 6, mapping=(30.0, 2.0, 2.0))
    L.new(mixc(N, L, 0.55, c, nz.outputs["Color"], "MULTIPLY"), bs.inputs["Base Color"])
    bump(N, L, nz.outputs["Fac"], 0.6, bs)


def b_plaster(N, L, bs):
    nz = noise(N, L, 2.5, 6)
    c = ramp(N, L, nz.outputs["Fac"], [(0.35, hexc("#d9c9ad")), (0.7, hexc("#efe3cc"))])
    L.new(c, bs.inputs["Base Color"])
    nb = noise(N, L, 25, 4)
    bump(N, L, nb.outputs["Fac"], 0.12, bs)


def b_ground(N, L, bs):
    gn = N.new("ShaderNodeNewGeometry"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(gn.outputs["Position"], sp.inputs[0])
    mz = N.new("ShaderNodeMapRange"); mz.inputs["From Min"].default_value = -0.16; mz.inputs["From Max"].default_value = -0.02
    L.new(sp.outputs["Z"], mz.inputs["Value"])
    nz = noise(N, L, 0.35, 5)
    grass = ramp(N, L, nz.outputs["Fac"], [(0.3, hexc("#55783a")), (0.55, hexc("#6d8f42")), (0.75, hexc("#86a052"))])
    vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 9
    tc = N.new("ShaderNodeTexCoord"); L.new(tc.outputs["Object"], vo.inputs["Vector"])
    bed = ramp(N, L, vo.outputs["Distance"], [(0.0, hexc("#ab9b83")), (0.45, hexc("#7f715f")), (0.7, hexc("#5e5246"))])
    L.new(mixc(N, L, mz.outputs["Result"], bed, grass), bs.inputs["Base Color"])
    bump(N, L, vo.outputs["Distance"], 0.3, bs)


def b_rock(N, L, bs):
    b_stone(N, L, bs)


def b_leaf(N, L, bs):
    oi = N.new("ShaderNodeObjectInfo")
    nz = noise(N, L, 3.5, 5)
    m_ = N.new("ShaderNodeMath"); m_.operation = "ADD"
    L.new(nz.outputs["Fac"], m_.inputs[0]); L.new(oi.outputs["Random"], m_.inputs[1])
    m2 = N.new("ShaderNodeMath"); m2.operation = "MULTIPLY"; m2.inputs[1].default_value = 0.6
    L.new(m_.outputs[0], m2.inputs[0])
    L.new(ramp(N, L, m2.outputs[0], [(0.2, hexc("#2f5a22")), (0.5, hexc("#4e8a2e")), (0.8, hexc("#8fb848"))]),
          bs.inputs["Base Color"])
    bump(N, L, nz.outputs["Fac"], 0.5, bs)


def b_grass(N, L, bs):
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sp.inputs[0])
    mz = N.new("ShaderNodeMapRange"); mz.inputs["From Min"].default_value = 0.0; mz.inputs["From Max"].default_value = 0.45
    L.new(sp.outputs["Z"], mz.inputs["Value"])
    oi = N.new("ShaderNodeObjectInfo")
    base = ramp(N, L, oi.outputs["Random"], [(0.0, hexc("#3f6a22")), (0.5, hexc("#5b8a2c")), (1.0, hexc("#7f9a34"))])
    L.new(mixc(N, L, mz.outputs["Result"], base, hexc("#c8d066")), bs.inputs["Base Color"])
    try:
        bs.inputs["Subsurface Weight"].default_value = 0.0
    except Exception:
        pass


def b_petal(N, L, bs):
    oi = N.new("ShaderNodeObjectInfo")
    L.new(ramp(N, L, oi.outputs["Random"], [(0.0, hexc("#f7f3ea")), (0.3, hexc("#f28ab2")), (0.55, hexc("#ff9a2e")),
                                              (0.75, hexc("#f7f3ea")), (0.9, hexc("#ffd23f"))], "CONSTANT"),
          bs.inputs["Base Color"])


def b_water(N, L, bs):
    tg = gnode(N.id_data, G_TIME)
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    cx = N.new("ShaderNodeCombineXYZ"); mx = N.new("ShaderNodeMath"); mx.operation = "MULTIPLY"; mx.inputs[1].default_value = -0.6
    L.new(tg.outputs[0], mx.inputs[0]); L.new(mx.outputs[0], cx.inputs["X"]); L.new(cx.outputs[0], mp.inputs["Location"])
    nz = N.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"; nz.inputs["Scale"].default_value = 1.6
    nz.inputs["Detail"].default_value = 3
    L.new(mp.outputs["Vector"], nz.inputs["Vector"])
    w = N.new("ShaderNodeMath"); w.operation = "MULTIPLY"; w.inputs[1].default_value = 0.25
    L.new(tg.outputs[0], w.inputs[0]); L.new(w.outputs[0], nz.inputs["W"])
    wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 0.9; wv.inputs["Distortion"].default_value = 9
    wv.inputs["Detail"].default_value = 4
    wv.wave_type = "BANDS"; wv.bands_direction = "Y"
    L.new(mp.outputs["Vector"], wv.inputs["Vector"])
    streak = ramp(N, L, wv.outputs["Fac"], [(0.0, (0, 0, 0)), (0.95, (0, 0, 0)), (1.0, (0.45, 0.45, 0.45))])
    sp = N.new("ShaderNodeSeparateColor"); L.new(streak, sp.inputs[0])
    base = mixc(N, L, sp.outputs[0], hexc("#1f5a60"), hexc("#bfe6e0"))
    L.new(base, bs.inputs["Base Color"])
    hh = N.new("ShaderNodeMath"); hh.operation = "ADD"
    L.new(nz.outputs["Fac"], hh.inputs[0]); L.new(wv.outputs["Fac"], hh.inputs[1])
    bump(N, L, hh.outputs[0], 0.12, bs, dist=0.05)
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.7
    except Exception:
        pass


# ---------- 幾何小工具 ----------
def rlayer(bm):
    return bm.faces.layers.float.get("rnd") or bm.faces.layers.float.new("rnd")


def tag(bm, verts, v=None):
    lay = rlayer(bm)
    v = random.random() if v is None else v
    for f in {f for vv in verts for f in vv.link_faces}:
        f[lay] = v


def bm_obj(name, bm, material, smooth=False, origin=None, parent=None, coll_=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
    ob = bpy.data.objects.new(name, me)
    if origin is not None and parent is None:
        ob.location = origin
    if parent is not None:
        ob.parent = parent
    mats = material if isinstance(material, (list, tuple)) else [material]
    for mm in mats:
        me.materials.append(mm)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    (coll_ or C_WORLD).objects.link(ob)
    stat("objects"); stat("faces", len(me.polygons))
    return ob


def box(bm, c, s, rot=None, bev=0.0, rnd=None):
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    if bev > 0:
        es = list({e for v in vs for e in v.link_edges})
        r = bmesh.ops.bevel(bm, geom=vs + es, offset=bev, segments=1, affect="EDGES", profile=0.5)
        vs = list({v for f in r["faces"] for v in f.verts} | set(v for v in vs if v.is_valid))
        vs = [v for v in vs if v.is_valid]
    if rot is not None:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler(rot).to_matrix(), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    tag(bm, vs, rnd)
    return vs


def beam(bm, a, b, w, h=None, bev=0.015, rnd=None):
    """兩點之間的方木條。"""
    a, b = Vector(a), Vector(b); d = b - a
    h = h or w
    vs = box(bm, (0, 0, 0), (w, h, d.length), bev=bev, rnd=rnd)
    q = d.to_track_quat("Z", "Y")
    bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=vs)
    bmesh.ops.translate(bm, vec=(a + b) / 2, verts=vs)
    return vs


def cyl(bm, c, r1, r2, h, seg=16, axis="Z", rnd=None):
    vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)["verts"]
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    tag(bm, vs, rnd)
    return vs


def ico(bm, c, r, sub=2, sz=(1, 1, 1), jit=0.0, rot=None, rnd=None):
    vs = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)["verts"]
    if jit:
        for v in vs:
            v.co += Vector((random.uniform(-jit, jit), random.uniform(-jit, jit), random.uniform(-jit, jit)))
    bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    if rot is not None:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler(rot).to_matrix(), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    tag(bm, vs, rnd)
    return vs


def ring(bm, c, r0, r1, w, seg=40, rnd=None):
    """Y 軸向的圓環（水車輪框）：內徑 r0、外徑 r1、寬 w。"""
    vs_all = []
    rows = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ca, sa = math.cos(a), math.sin(a)
        row = [bm.verts.new((c[0] + r * ca, c[1] + y, c[2] + r * sa)) for r, y in ((r0, -w / 2), (r1, -w / 2), (r1, w / 2), (r0, w / 2))]
        rows.append(row); vs_all += row
    for i in range(seg):
        a, b = rows[i], rows[(i + 1) % seg]
        for j in range(4):
            bm.faces.new((a[j], b[j], b[(j + 1) % 4], a[(j + 1) % 4]))
    tag(bm, vs_all, rnd)
    return vs_all


# ---------- 長出來的動畫 ----------
POPS = []


def pop(ob, f, kind="grow"):
    f = int(f)
    POPS.append((ob.name, f, kind))
    if f > 4:   # 出場前完全隱藏（不然壓扁的物件會留影子）
        for ff, hv in ((1, True), (f - 2, True), (f - 1, False)):
            ob.hide_render = hv; ob.keyframe_insert("hide_render", frame=ff)
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 2.2), (9, 0.0), (13, 0.12), (17, 0.0)):
            ob.location.z = z + dz; ob.keyframe_insert("location", index=2, frame=f + df)
        return
    s0 = (1, 1, 0.001) if kind == "rise" else (0.001, 0.001, 0.001)
    for df, s in ((-1, s0), (0, s0), (7, None), (10, None), (13, (1, 1, 1))):
        if s is None:
            k = 1.08 if df == 7 else 0.97
            s = (1, 1, k) if kind == "rise" else (k, k, k)
        ob.scale = s
        ob.keyframe_insert("scale", frame=f + df)
    ob.scale = (1, 1, 1)


def vanish(ob, f, dur=10):
    ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
    ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f + dur)
    ob.hide_render = False; ob.keyframe_insert("hide_render", frame=f + dur)
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=f + dur + 1)


def window_t(t0, t1, i, n):
    return t0 + (t1 - t0) * (i / max(1, n - 1))


# ---------- 地形（高度函數） ----------
def stream_yc(x):
    return -1.6 + 0.35 * math.sin(x * 0.22 + 0.6) * min(1, abs(x + 1) / 5.0)


def smooth(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def carve(x, y):
    hw = 1.25
    m1 = 1 - smooth(hw - 0.3, hw + 0.3, abs(y - stream_yc(x)))
    ex = ((x - 2.2) / 3.2) ** 2 + ((y + 4.2) / 1.9) ** 2       # 前方小池塘
    m2 = 1 - smooth(0.75, 1.15, ex)
    return max(m1, m2)


def base_h(x, y):
    d = math.hypot(x, y - 2.5)
    far = smooth(9, 24, d)
    return far * (0.9 * math.sin(x * 0.21) * math.cos(y * 0.17) + 1.4 * smooth(14, 26, y) + 0.5)


def height(x, y):
    return base_h(x, y) - 0.75 * carve(x, y)


TERR = {}


def build_terrain():
    X0, X1, Y0_, Y1_, step = -24.0, 24.0, -18.0, 28.0, 0.3
    nx, ny = int((X1 - X0) / step) + 1, int((Y1_ - Y0_) / step) + 1
    bm = bmesh.new()
    grid = []
    for j in range(ny):
        row = []
        for i in range(nx):
            x, y = X0 + i * step, Y0_ + j * step
            row.append(bm.verts.new((x, y, base_h(x, y))))
        grid.append(row)
    for j in range(ny - 1):
        for i in range(nx - 1):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    for f in bm.faces:
        f.smooth = True
    ob = bm_obj("terrain", bm, mat("ground", build=b_ground, rough=0.9, grid=True))
    ob.shape_key_add(name="flat")
    kb = ob.shape_key_add(name="carved")
    for v, k in zip(ob.data.vertices, kb.data):
        k.co.z = height(v.co.x, v.co.y)
    pop(ob, T["terrain"] + 4, "rise")
    for f, v in ((1, 0.0), (T["terrain"] + 45, 0.0), (T["terrain"] + 115, 1.0)):
        kb.value = v; kb.keyframe_insert("value", frame=f)
    TERR["ob"] = ob
    # 散佈用：烘好挖河道後高度的同一張網格（不進場景）
    bm = bmesh.new()
    gv = [[bm.verts.new((X0 + i * step, Y0_ + j * step, height(X0 + i * step, Y0_ + j * step))) for i in range(nx)] for j in range(ny)]
    for j in range(ny - 1):
        for i in range(nx - 1):
            bm.faces.new((gv[j][i], gv[j][i + 1], gv[j + 1][i + 1], gv[j + 1][i]))
    me = bpy.data.meshes.new("terrain_baked"); bm.to_mesh(me); bm.free()
    TERR["baked"] = bpy.data.objects.new("terrain_baked", me)
    # 遠山
    bm = bmesh.new()
    rows = []
    for j in range(16):
        row = []
        for i in range(61):
            x, y = -120 + i * 4, 26 + j * 6
            z = 1.5 + 6 * smooth(26, 90, y) * (0.6 + 0.4 * math.sin(x * 0.05 + 1.3) * math.cos(y * 0.07)) + 3 * math.sin(x * 0.11) ** 2 * smooth(40, 90, y)
            row.append(bm.verts.new((x, y, z)))
        rows.append(row)
    for j in range(15):
        for i in range(60):
            bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
    for f in bm.faces:
        f.smooth = True
    hills = bm_obj("far_hills", bm, mat("hills", hexc("#5d7d4a"), rough=0.95), origin=(0, 30, 0))
    pop(hills, T["terrain"] + 20, "rise")
    stat("terrain_verts", nx * ny)


# ---------- 粗模 ----------
BLOCK = {}


def build_blockout():
    x0, x1, y0, y1 = HOUSE
    clay = mat("mortar", hexc("#8b857a"), rough=0.95)
    bm = bmesh.new(); box(bm, ((x0 + x1) / 2, (y0 + y1) / 2, STONE_Z / 2), (x1 - x0 - 0.1, y1 - y0 - 0.1, STONE_Z))
    lower = bm_obj("blk_lower", bm, clay, origin=(0, 2.5, 0))
    # 上層＋兩面山牆
    bm = bmesh.new(); box(bm, (0, 2.5, (STONE_Z + WALL_Z) / 2), (x1 - x0, y1 - y0, WALL_Z - STONE_Z))
    for sx in (x0 + 0.1, x1 - 0.1):
        vs = [bm.verts.new((sx, y, z)) for y, z in ((y0, WALL_Z), (y1, WALL_Z), (2.5, RIDGE_Z - 0.1))]
        f = bm.faces.new(vs)
        bmesh.ops.solidify(bm, geom=[f], thickness=0.2)
    upper = bm_obj("blk_upper", bm, mat("plaster", build=b_plaster, rough=0.9), origin=(0, 2.5, STONE_Z))
    # 屋頂底層（茅草下的厚板）
    bm = bmesh.new()
    ov, ox = 0.75, 0.45
    ze = WALL_Z - ov * SLOPE
    prof = [(y0 - ov, ze - 0.05), (2.5, RIDGE_Z), (y1 + ov, ze - 0.05), (y1 + ov, ze - 0.3), (2.5, RIDGE_Z - 0.32), (y0 - ov, ze - 0.3)]
    va = [bm.verts.new((x0 - ox, y, z)) for y, z in prof]
    vb = [bm.verts.new((x1 + ox, y, z)) for y, z in prof]
    bm.faces.new(list(reversed(va))); bm.faces.new(vb)
    for i in range(len(prof)):
        bm.faces.new((va[i], va[(i + 1) % len(prof)], vb[(i + 1) % len(prof)], vb[i]))
    roof = bm_obj("blk_roof", bm, mat("thatch_under", hexc("#6e5232"), rough=0.95), origin=(0, 2.5, WALL_Z))
    # 煙囪核心
    bm = bmesh.new(); box(bm, (CHIM.x, CHIM.y, 6.75), (0.78, 0.78, 4.5))
    chim = bm_obj("blk_chimney", bm, clay, origin=(CHIM.x, CHIM.y, 4.5))
    # 水車量體
    bm = bmesh.new(); cyl(bm, WHEEL_C, WHEEL_R, WHEEL_R, WHEEL_W, seg=32, axis="Y")
    wheel = bm_obj("blk_wheel", bm, clay, origin=WHEEL_C)
    for i, (o, k) in enumerate(((lower, "rise"), (upper, "rise"), (roof, "rise"), (chim, "rise"), (wheel, "grow"))):
        pop(o, T["block"] + 8 + i * 18, k)
    BLOCK.update(lower=lower, upper=upper, roof=roof, chim=chim, wheel=wheel)


# ---------- 石牆：一顆一顆 ----------
OPEN_FRONT = [(1.3, 2.4, 0.85, 2.15), (2.85, 3.85, -0.1, 2.25)]   # 前牆窗、門的開口 (x0 x1 z0 z1)


def stone_course(bm, z, h, faces_spec):
    """faces_spec: [(axis, fixed, a0, a1, outward)]；axis='x' 表示沿 x 排（前後牆）。回傳石頭數。"""
    n = 0
    for axis, fixed, a0, a1, outs in faces_spec:
        a = a0 - random.uniform(0, 0.25)
        while a < a1:
            L_ = random.uniform(0.32, 0.62)
            ac = a + L_ / 2
            if ac > a1 + 0.05:
                break
            skip = False
            if axis == "x" and outs < 0:
                for ox0, ox1, oz0, oz1 in OPEN_FRONT:
                    if ox0 - 0.12 < ac < ox1 + 0.12 and oz0 - 0.1 < z < oz1 + 0.12:
                        skip = True
            if not skip:
                hh = h * random.uniform(0.85, 1.05); d = random.uniform(0.2, 0.3)
                off = outs * random.uniform(0.0, 0.05)
                if axis == "x":
                    c = (ac, fixed + off, z + random.uniform(-0.02, 0.02)); sz = (L_ * 0.94, d, hh)
                else:
                    c = (fixed + off, ac, z + random.uniform(-0.02, 0.02)); sz = (d, L_ * 0.94, hh)
                ico(bm, c, 0.5, sub=2, sz=sz, jit=0.06, rot=(0, random.uniform(-0.06, 0.06) if axis == "x" else 0, 0))
                n += 1
            a += L_
    return n


def build_stones():
    x0, x1, y0, y1 = HOUSE
    rows = 10
    h = STONE_Z / rows
    total = 0
    objs = []
    stone_m = mat("stone", build=b_stone, rough=0.75)
    for r in range(rows):
        z = h * (r + 0.5)
        bm = bmesh.new()
        spec = [("x", y0 - 0.02, x0 - 0.1, x1 + 0.1, -1), ("x", y1 + 0.02, x0 - 0.1, x1 + 0.1, 1),
                ("y", x0 - 0.02, y0 + 0.1, y1 - 0.1, -1), ("y", x1 + 0.02, y0 + 0.1, y1 - 0.1, 1)]
        total += stone_course(bm, z, h, spec)
        o = bm_obj(f"stones_row{r}", bm, stone_m, smooth=True, origin=(0, 2.5, z))
        objs.append(o)
    for i, o in enumerate(objs):
        pop(o, T["model"] + 4 + i * 7, "drop")
    # 煙囪石頭
    cz0, cz1 = 6.6, 9.0
    crow = 9; ch = (cz1 - cz0) / crow
    cobjs = []
    for r in range(crow):
        z = cz0 + ch * (r + 0.5)
        bm = bmesh.new()
        hx = 0.42
        spec = [("x", CHIM.y - hx, CHIM.x - hx - 0.05, CHIM.x + hx + 0.05, -1), ("x", CHIM.y + hx, CHIM.x - hx - 0.05, CHIM.x + hx + 0.05, 1),
                ("y", CHIM.x - hx, CHIM.y - hx, CHIM.y + hx, -1), ("y", CHIM.x + hx, CHIM.y - hx, CHIM.y + hx, 1)]
        total += stone_course(bm, z, ch, spec)
        cobjs.append(bm_obj(f"chim_row{r}", bm, stone_m, smooth=True, origin=(CHIM.x, CHIM.y, z)))
    bm = bmesh.new(); box(bm, (CHIM.x, CHIM.y, 9.07), (1.05, 1.05, 0.16), bev=0.03)
    cobjs.append(bm_obj("chim_cap", bm, stone_m, origin=(CHIM.x, CHIM.y, 9.07)))
    bm = bmesh.new(); cyl(bm, (CHIM.x, CHIM.y, 9.42), 0.2, 0.17, 0.55, seg=20)
    cyl(bm, (CHIM.x, CHIM.y, 9.68), 0.23, 0.23, 0.06, seg=20)
    cobjs.append(bm_obj("chim_pot", bm, mat("terracotta", hexc("#b0482e"), rough=0.7), smooth=True, origin=(CHIM.x, CHIM.y, 9.1)))
    for i, o in enumerate(cobjs):
        pop(o, T["roof"] + 70 + i * 5, "drop")
    stat("stones", total)


# ---------- 木構架、窗、門 ----------
def build_timber():
    x0, x1, y0, y1 = HOUSE
    wood = mat("timber", build=b_wood(0.75), rough=0.7)
    pieces = []
    # 1) 圈梁（石牆頂）＋頂梁
    bm = bmesh.new()
    for zc, hh in ((STONE_Z + 0.13, 0.26), (WALL_Z - 0.08, 0.16)):
        box(bm, (0, y0 - 0.06, zc), (x1 - x0 + 0.3, 0.22, hh), bev=0.02)
        box(bm, (0, y1 + 0.06, zc), (x1 - x0 + 0.3, 0.22, hh), bev=0.02)
        box(bm, (x0 - 0.06, 2.5, zc), (0.22, y1 - y0 + 0.1, hh), bev=0.02)
        box(bm, (x1 + 0.06, 2.5, zc), (0.22, y1 - y0 + 0.1, hh), bev=0.02)
    pieces.append(bm_obj("beams_plates", bm, wood, origin=(0, 2.5, STONE_Z)))
    # 2) 前後牆立柱與斜撐
    zb, zt = STONE_Z + 0.26, WALL_Z - 0.16
    bm = bmesh.new()
    for yy, s in ((y0 - 0.04, -1), (y1 + 0.04, 1)):
        for px in (-3.92, -2.95, -1.55, -0.05, 1.05, 2.55, 3.92):
            beam(bm, (px, yy, zb), (px, yy, zt), 0.17, 0.12)
        for a, b in (((-3.85, zb), (-3.02, zt)), ((0.02, zb), (0.98, zt)), ((3.85, zb), (2.62, zt)),
                     ((-1.48, zb), (-0.12, zt))):
            beam(bm, (a[0], yy, a[1]), (b[0], yy, b[1]), 0.14, 0.1)
        box(bm, (-0.75, yy, 3.75), (1.4, 0.1, 0.13), bev=0.015)
    pieces.append(bm_obj("posts_front_back", bm, wood, origin=(0, 2.5, 3.8)))
    # 3) 側牆＋山牆立柱
    bm = bmesh.new()
    for xx in (x0 - 0.04, x1 + 0.04):
        for py in (0.08, 1.2, 2.5, 3.8, 4.92):
            beam(bm, (xx, py, zb), (xx, py, zt), 0.12, 0.17)
        beam(bm, (xx, 0.15, zb), (xx, 1.15, zt), 0.1, 0.14); beam(bm, (xx, 4.85, zb), (xx, 3.85, zt), 0.1, 0.14)
        beam(bm, (xx, 2.5, WALL_Z), (xx, 2.5, RIDGE_Z - 0.2), 0.12, 0.17)
        beam(bm, (xx, 0.2, WALL_Z + 0.05), (xx, 2.5, RIDGE_Z - 0.25), 0.1, 0.15)
        beam(bm, (xx, 4.8, WALL_Z + 0.05), (xx, 2.5, RIDGE_Z - 0.25), 0.1, 0.15)
        box(bm, (xx, 2.5, 6.05), (0.12, 2.4, 0.13), bev=0.015)
    pieces.append(bm_obj("posts_sides", bm, wood, origin=(0, 2.5, 4.5)))
    for i, o in enumerate(pieces):
        pop(o, T["model"] + 80 + i * 12, "drop")
    return wood


def build_openings(wood):
    glass = mat("window_glow", hexc("#3a2c20"), rough=0.2, emis=hexc("#ffb459"), ek=6.0, glow=True)
    frame_m = mat("frame", build=b_wood(0.55), rough=0.6)
    iron = mat("iron", hexc("#2a2826"), rough=0.45, metal=0.85)
    wins = [  # (面, 中心橫向座標, z0, z1, 寬)
        ("front", -2.25, 3.3, 4.4, 1.0), ("front", 1.8, 3.3, 4.4, 1.0), ("front", 1.85, 0.9, 2.05, 0.95),
        ("left", 2.5, 3.3, 4.35, 0.9), ("back", 0.6, 3.3, 4.4, 1.0), ("right", 1.3, 3.35, 4.35, 0.85)]
    objs = []
    for i, (face, u, z0, z1, w) in enumerate(wins):
        bm_g, bm_f = bmesh.new(), bmesh.new()
        hz = z1 - z0; zc = (z0 + z1) / 2
        if face in ("front", "back"):
            yy = -0.03 if face == "front" else 5.03
            s = -1 if face == "front" else 1
            P_ = lambda a, b, c: (u + a, yy + s * b, zc + c)
            S_ = lambda a, b, c: (a, b, c)
        else:
            xx = -4.03 if face == "left" else 4.03
            s = -1 if face == "left" else 1
            P_ = lambda a, b, c: (xx + s * b, u + a, zc + c)
            S_ = lambda a, b, c: (b, a, c)
        box(bm_g, P_(0, -0.02, 0), S_(w, 0.03, hz))
        fw = 0.09
        for a in (-w / 2, w / 2):
            box(bm_f, P_(a, 0.05, 0), S_(fw, 0.12, hz + fw), bev=0.012)
        for c in (-hz / 2, hz / 2):
            box(bm_f, P_(0, 0.05, c), S_(w + fw, 0.12, fw), bev=0.012)
        box(bm_f, P_(0, 0.03, 0), S_(0.045, 0.06, hz))              # 窗櫺
        for c in (-hz / 6, hz / 6):
            box(bm_f, P_(0, 0.03, c), S_(w, 0.06, 0.045))
        box(bm_f, P_(0, 0.14, -hz / 2 - 0.08), S_(w + 0.35, 0.22, 0.09), bev=0.02)   # 窗台
        box(bm_f, P_(0, 0.1, hz / 2 + 0.1), S_(w + 0.4, 0.14, 0.14), bev=0.02)        # 楣樑
        org = P_(0, 0, 0)
        g_ = bm_obj(f"glass{i}", bm_g, glass, origin=org)
        f_ = bm_obj(f"winframe{i}", bm_f, frame_m, origin=org)
        objs += [(g_, f_)]
    # 門：木板＋鐵鉸鏈＋門把（前牆，石牆層）
    bm_d, bm_i = bmesh.new(), bmesh.new()
    dx, dw, dh = 3.33, 0.9, 2.05
    for k in range(5):
        box(bm_d, (dx - dw / 2 + dw / 10 + k * dw / 5, -0.06, dh / 2 + 0.02), (dw / 5 - 0.012, 0.07, dh), bev=0.008, rnd=random.random())
    for zz in (0.45, 1.6):
        box(bm_i, (dx - 0.05, -0.11, zz), (dw * 0.85, 0.02, 0.07))
        for k in range(4):
            cyl(bm_i, (dx - dw / 2 + 0.12 + k * 0.2, -0.125, zz), 0.018, 0.018, 0.02, seg=8, axis="Y")
    ico(bm_i, (dx + dw / 2 - 0.15, -0.14, 1.05), 0.045, sub=1)
    for a in (dx - dw / 2 - 0.07, dx + dw / 2 + 0.07):
        box(bm_d, (a, -0.08, dh / 2 + 0.05), (0.12, 0.14, dh + 0.1), bev=0.015, rnd=0.2)
    box(bm_d, (dx, -0.08, dh + 0.12), (dw + 0.3, 0.16, 0.16), bev=0.02, rnd=0.3)
    box(bm_d, (dx, -0.25, 0.04), (dw + 0.4, 0.4, 0.08), bev=0.02, rnd=0.8)    # 門檻
    door = bm_obj("door", bm_d, frame_m, origin=(dx, 0, 1.0))
    hinge = bm_obj("door_iron", bm_i, iron, origin=(dx, 0, 1.0))
    t = T["model"] + 120
    for i, (g_, f_) in enumerate(objs):
        pop(f_, t + i * 6, "grow"); pop(g_, t + i * 6 + 3, "grow")
    pop(door, t + 40, "rise"); pop(hinge, t + 50, "grow")
    stat("windows", len(objs))


# ---------- 水車 ----------
WHEEL = {}


def build_wheel():
    C = WHEEL_C
    pivot = bpy.data.objects.new("wheel_pivot", None); C_WORLD.objects.link(pivot)
    pivot.location = C
    wood = mat("wheel_wood", build=b_wood(0.9), rough=0.65)
    wet = mat("wheel_wet", build=b_wood(0.6), rough=0.35)
    iron = mat("iron", hexc("#2a2826"), rough=0.45, metal=0.85)
    O = (0, 0, 0)
    parts = []
    # 輪框（前後）
    for k, yy in enumerate((-WHEEL_W / 2, WHEEL_W / 2)):
        bm = bmesh.new(); ring(bm, (0, yy, 0), WHEEL_R - 0.32, WHEEL_R - 0.05, 0.11, seg=48)
        parts.append(("rim", bm_obj(f"wheel_rim{k}", bm, wood, smooth=False, origin=None, parent=pivot)))
    # 輪轂
    bm = bmesh.new(); cyl(bm, O, 0.36, 0.36, WHEEL_W + 0.18, seg=20, axis="Y")
    for yy in (-WHEEL_W / 2 - 0.1, WHEEL_W / 2 + 0.1):
        cyl(bm, (0, yy, 0), 0.4, 0.4, 0.05, seg=20, axis="Y")
    hub = bm_obj("wheel_hub", bm, wood, smooth=True, parent=pivot)
    # 輻條（每側 8 根）
    spokes = []
    for k, yy in enumerate((-WHEEL_W / 2, WHEEL_W / 2)):
        for i in range(8):
            a = 2 * math.pi * i / 8
            bm = bmesh.new()
            beam(bm, (0.3 * math.cos(a), yy, 0.3 * math.sin(a)), ((WHEEL_R - 0.2) * math.cos(a), yy, (WHEEL_R - 0.2) * math.sin(a)),
                 0.13, 0.1, rnd=random.random())
            spokes.append(bm_obj(f"spoke{k}_{i}", bm, wood, parent=pivot))
    # 槳板（20 片，徑向）
    paddles = []
    NP = 20
    for i in range(NP):
        a = 2 * math.pi * (i + 0.5) / NP
        bm = bmesh.new()
        r0, r1 = WHEEL_R - 0.42, WHEEL_R + 0.12
        beam(bm, (r0 * math.cos(a), 0, r0 * math.sin(a)), (r1 * math.cos(a), 0, r1 * math.sin(a)), 0.06, WHEEL_W + 0.06,
             bev=0.01, rnd=random.random())
        paddles.append(bm_obj(f"paddle{i}", bm, wet, parent=pivot))
    # 鐵箍與螺栓
    bm = bmesh.new()
    for yy in (-WHEEL_W / 2 - 0.065, WHEEL_W / 2 + 0.065):
        ring(bm, (0, yy, 0), WHEEL_R - 0.09, WHEEL_R - 0.03, 0.02, seg=48)
        ring(bm, (0, yy, 0), WHEEL_R - 0.31, WHEEL_R - 0.26, 0.02, seg=48)
        for i in range(8):
            a = 2 * math.pi * i / 8
            for rr in (WHEEL_R - 0.25, 0.55):
                cyl(bm, (rr * math.cos(a), yy - 0.01 * (1 if yy > 0 else -1), rr * math.sin(a)), 0.028, 0.028, 0.06, seg=8, axis="Y")
        for i in range(NP):
            a = 2 * math.pi * (i + 0.5) / NP
            cyl(bm, ((WHEEL_R - 0.18) * math.cos(a), yy, (WHEEL_R - 0.18) * math.sin(a)), 0.022, 0.022, 0.05, seg=8, axis="Y")
    bands = bm_obj("wheel_iron", bm, iron, parent=pivot)
    # 軸（跟著轉）
    bm = bmesh.new(); cyl(bm, (0, 0, 0), 0.11, 0.11, 2.5, seg=16, axis="Y")
    cyl(bm, (0, -1.15, 0), 0.15, 0.15, 0.08, seg=16, axis="Y")
    axle = bm_obj("wheel_axle", bm, iron, smooth=True, parent=pivot)
    # 前支架（不轉）：A 字木架站在河床
    bm = bmesh.new()
    yy = C.y - 0.72
    for dx in (-0.75, 0.75):
        beam(bm, (C.x + dx, yy, -0.75), (C.x + dx * 0.12, yy, C.z - 0.1), 0.2, 0.18, rnd=0.3)
    box(bm, (C.x, yy, C.z - 0.18), (0.55, 0.26, 0.3), bev=0.03, rnd=0.5)
    box(bm, (C.x, yy, 0.2), (1.2, 0.16, 0.16), bev=0.02, rnd=0.7)
    stand = bm_obj("wheel_stand", bm, wood, origin=(C.x, yy, -0.75))
    bm = bmesh.new(); box(bm, (C.x, yy, C.z + 0.0), (0.6, 0.3, 0.06), bev=0.01)   # 軸承鐵片
    cyl(bm, (C.x, yy, C.z), 0.16, 0.16, 0.3, seg=16, axis="Y")
    bearing = bm_obj("wheel_bearing", bm, iron, origin=(C.x, yy, C.z))
    # 牆上的軸承座
    bm = bmesh.new(); box(bm, (C.x, -0.12, C.z), (0.6, 0.25, 0.6), bev=0.04, rnd=0.6)
    wallblock = bm_obj("wheel_wallblock", bm, wood, origin=(C.x, -0.1, C.z))
    # 出場順序
    t = T["model"] + 35
    vanish(BLOCK["wheel"], t - 4)
    pop(axle, t); pop(hub, t + 4)
    for i, o in enumerate(spokes):
        pop(o, t + 8 + i * 2)
    for i, (_, o) in enumerate(parts):
        pop(o, t + 44 + i * 4)
    for i, o in enumerate(paddles):
        pop(o, t + 54 + i * 2)
    pop(bands, t + 98); pop(stand, t + 70, "rise"); pop(bearing, t + 84); pop(wallblock, t + 30)
    WHEEL.update(pivot=pivot)
    stat("wheel_parts", 2 + len(spokes) + len(paddles) + 6)


def animate_wheel():
    pivot = WHEEL["pivot"]
    fs = T["life"] + 45                 # 水滿了開始轉
    omega = 2 * math.pi / (24 * 6.5)    # 6.5 秒一圈
    ramp_n = 84

    def ang(f):
        if f <= fs:
            return 0.0
        t = f - fs
        if t < ramp_n:
            return -omega * t * t / (2 * ramp_n)
        return -omega * (ramp_n / 2 + (t - ramp_n))

    def ins():
        for f in list(range(1, fs + 1, 40)) + list(range(fs, T["end"] + 3, 3)):
            pivot.rotation_euler = (0, ang(f), 0)
            pivot.keyframe_insert("rotation_euler", index=1, frame=f)
    keys_linear(ins)
    WHEEL["omega"] = omega


# ---------- 茅草屋頂 ----------
def build_thatch():
    x0, x1, y0, y1 = HOUSE
    ov, ox = 0.75, 0.45
    th = mat("thatch", build=b_thatch, rough=0.95)
    run = 2.5 + ov
    Ls = math.hypot(run, run * SLOPE)
    rows = 14
    objs = []
    n_tuft = 0
    for side in (-1, 1):
        ze = WALL_Z - ov * SLOPE
        ye = 2.5 + side * run           # 屋簷 y
        up = Vector((0, -side * run, run * SLOPE)).normalized()       # 往屋脊方向
        nrm = Vector((0, side * SLOPE, 1)).normalized()               # 屋頂外法線
        for r in range(rows):
            s = (r / rows) * (Ls - 0.35)
            base = Vector((0, ye, ze)) + up * s
            bm = bmesh.new()
            x = x0 - ox - 0.05
            while x < x1 + ox + 0.05:
                w = random.uniform(0.11, 0.17)
                ln = random.uniform(0.55, 0.85)
                if CHIM.x - 0.5 < x < CHIM.x + 0.5 and r > rows - 4:
                    x += w; continue
                # 一束：底寬頂窄的四角錐台，躺在屋面上，尾端朝下
                vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=w * 0.55, radius2=w * 0.3, depth=ln)["verts"]
                for v in vs:
                    v.co.z += ln / 2
                    v.co.x *= 1.0; v.co.y *= 0.55
                # 本地：z=沿屋面往下、y=法線
                down = -up
                mtx = Matrix(((1, 0, 0), (0, nrm.y, down.y), (0, nrm.z, down.z)))
                rot = Matrix.Rotation(random.uniform(-0.15, 0.15), 3, "Y") @ Matrix.Rotation(random.uniform(-0.05, 0.22), 3, "X")
                for v in vs:
                    v.co = mtx @ (rot @ v.co)
                    v.co += base + up * 0.35 + nrm * (0.06 + random.uniform(-0.02, 0.03)) + Vector((x, 0, 0))
                tag(bm, vs)
                n_tuft += 1
                x += w * 0.78
            o = bm_obj(f"thatch_{'f' if side < 0 else 'b'}{r}", bm, th, origin=tuple(base))
            objs.append((r, side, o))
    # 屋脊捲
    bm = bmesh.new()
    cyl(bm, (0, 2.5, RIDGE_Z + 0.12), 0.32, 0.32, x1 - x0 + 2 * ox + 0.1, seg=14, axis="X")
    for k in range(int((x1 - x0 + 2 * ox) / 0.5) + 1):
        xx = x0 - ox + k * 0.5
        cyl(bm, (xx, 2.5, RIDGE_Z + 0.12), 0.345, 0.345, 0.08, seg=14, axis="X", rnd=0.1)
    ridge = bm_obj("thatch_ridge", bm, th, smooth=True, origin=(0, 2.5, RIDGE_Z))
    objs.sort(key=lambda t: (t[0], t[1]))
    t0, t1 = T["roof"] + 6, T["roof"] + 100
    for i, (_, _, o) in enumerate(objs):
        pop(o, window_t(t0, t1, i, len(objs)), "drop")
    pop(ridge, t1 + 10, "grow")
    stat("thatch_bundles", n_tuft)


# ---------- 自然：草、花（GN 撒點）、石頭、樹、籬笆、雲 ----------
class GN:
    def __init__(self, name):
        self.ng = ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.N, self.L = ng.nodes, ng.links
        self.gi = self.N.new("NodeGroupInput"); self.go = self.N.new("NodeGroupOutput")

    def inp(self, name, default=0.0):
        s = self.ng.interface.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value = default
        return s.identifier

    def node(self, t, **kw):
        n = self.N.new(t)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def set(self, sock, v):
        put(self.L, sock, v)

    def math(self, op, a, b=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op); n.use_clamp = clamp
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        return n.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        if scale is not None:
            self.set(sk(n, "Scale"), scale)
        return sk(n, "Value", out=True) if op in ("LENGTH", "DISTANCE", "DOT_PRODUCT") else sk(n, "Vector", out=True)

    def comb(self, x, y, z):
        n = self.node("ShaderNodeCombineXYZ")
        for s, v in zip(n.inputs, (x, y, z)):
            self.set(s, v)
        return n.outputs[0]

    def sep(self, v):
        n = self.node("ShaderNodeSeparateXYZ"); self.set(n.inputs[0], v)
        return n.outputs

    def rnd(self, lo, hi, seed, typ="FLOAT", ID=None):
        n = self.node("FunctionNodeRandomValue", data_type=typ)
        st = "VALUE" if typ == "FLOAT" else "INT"
        self.set(sk(n, "Min", st), lo); self.set(sk(n, "Max", st), hi)
        self.set(sk(n, "Seed"), seed)
        if ID is not None:
            self.set(sk(n, "ID"), ID)
        return sk(n, "Value", st, out=True)

    def time(self):
        return sk(self.node("GeometryNodeInputSceneTime"), "Seconds", out=True)

    def pos(self):
        return self.node("GeometryNodeInputPosition").outputs[0]

    def index(self):
        return self.node("GeometryNodeInputIndex").outputs[0]


def modifier_key(md, ident, pairs):
    props = getattr(md, "properties", None)
    if props is not None and hasattr(props, "inputs"):     # Blender 5.x：modifier.properties.inputs.Socket_N.value
        sock = getattr(props.inputs, ident)
        for f, v in pairs:
            sock.value = v
            sock.keyframe_insert("value", frame=f)
        return
    for f, v in pairs:
        md[ident] = v
        md.keyframe_insert(data_path=f'["{ident}"]', frame=f)


def scatter(name, target, src_coll, n_src, density, seed, center, radius, smin, smax, grow_from, grow_pairs, wind=0.3):
    g = GN(name)
    gid = g.inp("Grow")
    dist = g.node("GeometryNodeDistributePointsOnFaces")
    g.L.new(g.gi.outputs["Geometry"], sk(dist, "Mesh"))
    g.set(sk(dist, "Density"), density); g.set(sk(dist, "Seed"), seed)
    p = g.sep(g.pos())
    dry = g.math("GREATER_THAN", p[2], -0.03)
    inside = g.math("MULTIPLY", g.math("MULTIPLY", g.math("GREATER_THAN", p[0], -4.5), g.math("LESS_THAN", p[0], 4.5)),
                    g.math("MULTIPLY", g.math("GREATER_THAN", p[1], -0.35), g.math("LESS_THAN", p[1], 5.5)))
    d = g.vmath("DISTANCE", g.pos(), center)
    near = g.math("LESS_THAN", d, radius)
    sel = g.math("MULTIPLY", g.math("MULTIPLY", dry, g.math("SUBTRACT", 1.0, inside)), near)
    g.set(sk(dist, "Selection"), sel)
    ci = g.node("GeometryNodeCollectionInfo")
    sk(ci, "Collection").default_value = src_coll
    sk(ci, "Separate Children").default_value = True; sk(ci, "Reset Children").default_value = True
    iop = g.node("GeometryNodeInstanceOnPoints")
    g.L.new(sk(dist, "Points", out=True), sk(iop, "Points"))
    g.L.new(ci.outputs[0], sk(iop, "Instance"))
    sk(iop, "Pick Instance").default_value = True
    g.set(sk(iop, "Instance Index"), g.rnd(0, n_src - 1, seed + 1, "INT"))
    g.set(sk(iop, "Rotation"), g.comb(g.rnd(-0.12, 0.12, seed + 5), g.rnd(-0.12, 0.12, seed + 6), g.rnd(0, 6.283, seed + 2)))
    dd = g.vmath("DISTANCE", g.pos(), grow_from)
    gf = g.math("DIVIDE", g.math("SUBTRACT", g.math("MULTIPLY", g.gi.outputs["Grow"], radius + 8), dd), 2.0, clamp=True)
    g.set(sk(iop, "Scale"), g.math("MULTIPLY", g.rnd(smin, smax, seed + 3), gf))
    last = sk(iop, "Instances", out=True)
    if wind:
        ri = g.node("GeometryNodeRotateInstances")
        g.L.new(last, sk(ri, "Instances"))
        nz = g.node("ShaderNodeTexNoise", noise_dimensions="4D")
        nz.inputs["Scale"].default_value = 0.3
        g.set(nz.inputs["Vector"], g.pos()); g.set(nz.inputs["W"], g.math("MULTIPLY", g.time(), 0.45))
        v = g.vmath("SUBTRACT", sk(nz, "Color", out=True), (0.5, 0.5, 0.5))
        v = g.vmath("MULTIPLY", v, (wind, wind, 0.0))
        g.set(sk(ri, "Rotation"), v)
        sk(ri, "Local Space").default_value = True
        last = sk(ri, "Instances", out=True)
    g.L.new(last, g.go.inputs[0])
    holder = bpy.data.objects.new(name, target.data)
    C_WORLD.objects.link(holder)
    md = holder.modifiers.new(name, "NODES"); md.node_group = g.ng
    modifier_key(md, gid, grow_pairs)
    try:
        holder.visible_shadow = False
    except Exception:
        pass
    return holder


def blade_clump(bm, nb=6):
    for _ in range(nb):
        bx, by = random.uniform(-0.07, 0.07), random.uniform(-0.07, 0.07)
        h = random.uniform(0.22, 0.48); w = random.uniform(0.022, 0.035)
        a = random.uniform(0, 2 * math.pi); bend = random.uniform(0.05, 0.2)
        dx, dy = math.cos(a), math.sin(a)
        px, py = -dy, dx
        prev = None
        for k in range(4):
            t = k / 3
            cx = bx + dx * bend * t * t; cy = by + dy * bend * t * t; cz = h * t
            ww = w * (1 - t) + 0.002
            pair = (bm.verts.new((cx - px * ww, cy - py * ww, cz)), bm.verts.new((cx + px * ww, cy + py * ww, cz)))
            if prev:
                bm.faces.new((prev[0], prev[1], pair[1], pair[0]))
            prev = pair


def build_nature():
    src = coll("grass_src", link=False)
    gm = mat("grass", build=b_grass, rough=0.6, wipe=False)
    for i in range(4):
        bm = bmesh.new(); blade_clump(bm, 7)
        o = bm_obj(f"grass_v{i}", bm, gm, coll_=src)
    fsrc = coll("flower_src", link=False)
    stem_m = mat("stem", hexc("#3f6e2a"), rough=0.6, wipe=False)
    petal_m = mat("petal", build=b_petal, rough=0.5, wipe=False)
    center_m = mat("flower_center", hexc("#f0b81a"), rough=0.5, wipe=False)
    for i in range(4):
        bm = bmesh.new()
        h = random.uniform(0.22, 0.38)
        cyl(bm, (0, 0, h / 2), 0.008, 0.006, h, seg=5)
        np_ = random.choice((5, 6, 8)); pr = random.uniform(0.035, 0.05)
        for k in range(np_):
            a = 2 * math.pi * k / np_
            v = ico(bm, (pr * math.cos(a), pr * math.sin(a), h + 0.01), 0.5, sub=1, sz=(pr * 1.7, pr * 0.8, 0.012),
                    rot=(0, 0.2, a))
            for f in {f for vv in v for f in vv.link_faces}:
                f.material_index = 1
        v = ico(bm, (0, 0, h + 0.02), 0.5, sub=1, sz=(pr * 0.8, pr * 0.8, 0.03))
        for f in {f for vv in v for f in vv.link_faces}:
            f.material_index = 2
        # 兩片葉子
        for k in range(2):
            a = random.uniform(0, 6.28)
            ico(bm, (0.05 * math.cos(a), 0.05 * math.sin(a), 0.06), 0.5, sub=1, sz=(0.1, 0.03, 0.008), rot=(0, -0.4, a))
        bm_obj(f"flower_v{i}", bm, [stem_m, petal_m, center_m], coll_=fsrc)
    terr = TERR["ob"]
    tmp = TERR["baked"]
    # 只撒在相機看得到的範圍
    tn = T["nature"]
    g = scatter("grass_gn", tmp, src, 4, 14.0, 3, (0.5, -3.0, 0.0), 13.0, 0.7, 1.4, (0.0, -6.0, 0.0),
                [(1, 0.0), (tn + 4, 0.0), (tn + 70, 1.0)], wind=0.35)
    fl = scatter("flowers_gn", tmp, fsrc, 4, 0.9, 11, (0.5, -3.5, 0.0), 11.0, 1.1, 1.8, (0.0, -6.0, 0.0),
                 [(1, 0.0), (tn + 30, 0.0), (tn + 95, 1.0)], wind=0.2)
    stat("grass_density_per_m2", 14); stat("flower_density_per_m2", 0.9)
    # 石頭（岸邊、池邊，上面長青苔）
    rock_m = mat("rock", build=b_rock, rough=0.8)
    rocks = []
    spots = []
    for x in [-9, -7.6, -6.3, -5.0, -3.6, 0.9, 1.8, 4.4, 5.6, 6.8, 8.2]:
        spots.append((x + random.uniform(-0.3, 0.3), stream_yc(x) - 1.35 - random.uniform(0, 0.3)))
    for x in [-8.4, -6.8, -5.4, 3.4, 4.9, 6.2, 7.6]:
        spots.append((x, stream_yc(x) + 1.3 + random.uniform(0, 0.2)))
    for a in range(9):
        ang_ = -0.3 - a * 0.33
        spots.append((2.2 + 3.35 * math.cos(ang_), -4.2 + 2.05 * math.sin(ang_)))
    for i, (x, y) in enumerate(spots):
        r = random.uniform(0.25, 0.6)
        z = height(x, y)
        bm = bmesh.new()
        ico(bm, (x, y, z + r * 0.25), 1.0, sub=3, sz=(r * random.uniform(1.0, 1.6), r * random.uniform(0.8, 1.2), r * 0.7),
            jit=0.12, rot=(0, 0, random.uniform(0, 6.28)))
        rocks.append(bm_obj(f"rock{i}", bm, rock_m, smooth=True, origin=(x, y, z)))
    rocks.sort(key=lambda o: o.location.y)
    for i, o in enumerate(rocks):
        pop(o, window_t(tn + 10, tn + 60, i, len(rocks)), "drop")
    stat("rocks", len(rocks))
    # 籬笆
    fence_m = mat("fence", build=b_wood(1.15), rough=0.75)
    runs = [((-10.5, -0.45), (-4.6, -0.45)), ((4.6, -0.45), (10.5, -0.45)), ((-10.5, -3.6), (-3.8, -3.45))]
    fobjs = []
    for ri, (a, b) in enumerate(runs):
        a, b = Vector((*a, 0)), Vector((*b, 0))
        n = max(2, int((b - a).length / 1.15) + 1)
        posts = []
        bm = bmesh.new()
        for k in range(n):
            p = a.lerp(b, k / (n - 1))
            z = height(p.x, p.y)
            box(bm, (p.x, p.y, z + 0.5), (0.13, 0.13, 1.0), bev=0.02)
            vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=0.09, radius2=0.001, depth=0.12)["verts"]
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 4, 3, "Z"), verts=vs)
            bmesh.ops.translate(bm, vec=Vector((p.x, p.y, z + 1.06)), verts=vs); tag(bm, vs)
            posts.append(Vector((p.x, p.y, z)))
        po = bm_obj(f"fence_posts{ri}", bm, fence_m, origin=(a.x, a.y, 0))
        bm = bmesh.new()
        for p0, p1 in zip(posts, posts[1:]):
            for hz in (0.38, 0.78):
                beam(bm, p0 + Vector((0, -0.08, hz)), p1 + Vector((0, -0.08, hz)), 0.06, 0.11, rnd=random.random())
        ra = bm_obj(f"fence_rails{ri}", bm, fence_m, origin=(a.x, a.y, 0))
        fobjs.append((po, ra))
    for i, (po, ra) in enumerate(fobjs):
        pop(po, tn + 40 + i * 10, "rise"); pop(ra, tn + 52 + i * 10, "grow")
    # 樹
    build_tree((7.2, 3.2), tn + 70)
    build_tree((-8.5, 5.5), tn + 85, s=0.85)
    # 雲
    cloud_m = mat("cloud", hexc("#ffffff"), rough=1.0, emis=hexc("#fff4e8"), ek=0.6)
    for i, (x, y, z, s) in enumerate(((-30, 85, 26, 1.3), (22, 90, 30, 1.6), (-5, 100, 38, 1.1), (45, 95, 22, 1.2))):
        bm = bmesh.new()
        for k in range(8):
            ico(bm, (x + random.uniform(-6, 6) * s, y + random.uniform(-2, 2), z + random.uniform(-0.5, 2.5) * s),
                random.uniform(2.5, 4.5) * s, sub=3, sz=(1.3, 1, 0.75))
        cl = bm_obj(f"cloud{i}", bm, cloud_m, smooth=True, origin=(x, y, z))
        pop(cl, tn + 20 + i * 8)

        def ins(cl=cl, x=x):
            for f, dx in ((tn + 30, 0.0), (T["end"] + 1, 6.0)):
                cl.location.x = x + dx; cl.keyframe_insert("location", index=0, frame=f)
        keys_linear(ins)


def build_tree(xy, t0, s=1.0):
    x, y = xy
    z0 = height(x, y)
    bark = mat("bark", build=b_wood(0.7), rough=0.9)
    leaf = mat("leaf", build=b_leaf, rough=0.7)
    bm = bmesh.new()
    pts = [Vector((x, y, z0 - 0.2))]
    for k in range(1, 6):
        pts.append(pts[-1] + Vector((random.uniform(-0.25, 0.25), random.uniform(-0.25, 0.25), 0.9 * s)))
    for k, (a, b) in enumerate(zip(pts, pts[1:])):
        r0, r1 = 0.36 * s * (1 - k / 6), 0.36 * s * (1 - (k + 1) / 6)
        d = b - a
        vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=r0, radius2=r1, depth=d.length)["verts"]
        bmesh.ops.transform(bm, matrix=d.to_track_quat("Z", "Y").to_matrix().to_4x4(), verts=vs)
        bmesh.ops.translate(bm, vec=(a + b) / 2, verts=vs); tag(bm, vs, 0.5)
    tops = []
    for k in range(6):
        a = 2 * math.pi * k / 6 + random.uniform(-0.3, 0.3)
        base = pts[2 + k % 3]
        tip = base + Vector((math.cos(a) * 1.6 * s, math.sin(a) * 1.6 * s, random.uniform(0.6, 1.3) * s))
        d = tip - base
        vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.12 * s, radius2=0.04 * s, depth=d.length)["verts"]
        bmesh.ops.transform(bm, matrix=d.to_track_quat("Z", "Y").to_matrix().to_4x4(), verts=vs)
        bmesh.ops.translate(bm, vec=(base + tip) / 2, verts=vs); tag(bm, vs, 0.3)
        tops.append(tip)
    trunk = bm_obj(f"trunk_{x:.0f}", bm, bark, smooth=True, origin=(x, y, z0))
    bm = bmesh.new()
    for tp in tops + [pts[-1] + Vector((0, 0, 0.3 * s))]:
        for k in range(3):
            ico(bm, tp + Vector((random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5), random.uniform(-0.2, 0.5))) * s,
                random.uniform(0.85, 1.35) * s, sub=2, jit=0.12)
    top = pts[3]
    canopy = bm_obj(f"canopy_{x:.0f}", bm, leaf, smooth=True, origin=tuple(top))
    pop(trunk, t0, "rise"); pop(canopy, t0 + 14, "grow")
    # 風吹搖動（輕微）
    for f in range(t0 + 30, T["end"] + 13, 12):
        canopy.rotation_euler = (0.025 * math.sin(f * 0.11 + x), 0.02 * math.cos(f * 0.083 + y), 0)
        canopy.keyframe_insert("rotation_euler", frame=f)
    stat("trees")


# ---------- 生命：水、炊煙、水花、蝴蝶 ----------
def build_water():
    bm = bmesh.new()
    X0, X1, Ya, Yb, st = -24.0, 24.0, -6.8, -0.1, 0.4
    nx, ny = int((X1 - X0) / st) + 1, int((Yb - Ya) / st) + 1
    g = [[bm.verts.new((X0 + i * st, Ya + j * st, 0)) for i in range(nx)] for j in range(ny)]
    for j in range(ny - 1):
        for i in range(nx - 1):
            bm.faces.new((g[j][i], g[j][i + 1], g[j + 1][i + 1], g[j + 1][i]))
    wm = mat("water", hexc("#2a6a6e"), rough=0.06, build=b_water, wipe=False)
    w = bm_obj("water", bm, wm)
    tl = T["life"]
    for f, z in ((1, -1.2), (tl + 4, -0.8), (tl + 50, WATER_Z)):
        w.location.z = z; w.keyframe_insert("location", index=2, frame=f)
    w.hide_render = True; w.keyframe_insert("hide_render", frame=tl + 3)
    w.hide_render = False; w.keyframe_insert("hide_render", frame=tl + 4)


def particles(name, count, mesh_ob, material, build_pos, on_pairs):
    """GN 循環粒子：build_pos(g, phase, idx) -> (位置, 縮放, fade)。"""
    g = GN(name)
    on = g.inp("On")
    pts = g.node("GeometryNodePoints")
    g.set(sk(pts, "Count"), count)
    idx = g.index()
    pos, scl, fade = build_pos(g, idx)
    g.set(sk(pts, "Position"), pos)
    st = g.node("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    g.L.new(sk(pts, "Points", out=True) if any(s.name == "Points" for s in pts.outputs) else pts.outputs[0], sk(st, "Geometry"))
    sk(st, "Name").default_value = "fade"
    g.set(sk(st, "Value", "VALUE"), fade)
    oi = g.node("GeometryNodeObjectInfo"); sk(oi, "Object").default_value = mesh_ob
    iop = g.node("GeometryNodeInstanceOnPoints")
    g.L.new(sk(st, "Geometry", out=True), sk(iop, "Points"))
    g.L.new(sk(oi, "Geometry", out=True), sk(iop, "Instance"))
    g.set(sk(iop, "Scale"), g.math("MULTIPLY", scl, g.gi.outputs["On"]))
    g.set(sk(iop, "Rotation"), g.comb(0, g.rnd(0, 6.28, 9, ID=idx), g.rnd(0, 6.28, 10, ID=idx)))
    g.L.new(sk(iop, "Instances", out=True), g.go.inputs[0])
    me = bpy.data.meshes.new(name + "_pts")
    holder = bpy.data.objects.new(name, me); C_WORLD.objects.link(holder)
    md = holder.modifiers.new(name, "NODES"); md.node_group = g.ng
    modifier_key(md, on, on_pairs)
    try:
        holder.visible_shadow = False
    except Exception:
        pass
    return holder


def src_obj(name, bm, material):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(material)
    o = bpy.data.objects.new(name, me)
    return o


def build_smoke():
    N_ = 34
    tl = T["life"]

    def f(g, idx):
        t = g.time()
        ph = g.math("FRACT", g.math("ADD", g.math("MULTIPLY", t, 1 / 6.0), g.math("DIVIDE", idx, float(N_))))
        rx = g.rnd(-0.5, 0.5, 21, ID=idx); ry = g.rnd(-0.5, 0.5, 22, ID=idx)
        wob = g.math("SINE", g.math("ADD", g.math("MULTIPLY", t, 0.9), g.math("MULTIPLY", idx, 1.7)))
        x = g.math("ADD", g.math("MULTIPLY", ph, g.math("ADD", 1.6, g.math("MULTIPLY", wob, 0.35))), g.math("MULTIPLY", rx, g.math("MULTIPLY", ph, 0.7)))
        y = g.math("ADD", g.math("MULTIPLY", ph, 0.8), g.math("MULTIPLY", ry, g.math("MULTIPLY", ph, 0.7)))
        z = g.math("MULTIPLY", g.math("POWER", ph, 0.8), 4.2)
        pos = g.vmath("ADD", g.comb(x, y, z), (CHIM.x, CHIM.y, 9.75))
        scl = g.math("ADD", 0.22, g.math("MULTIPLY", ph, 1.25))
        fade = g.math("MULTIPLY", g.math("MULTIPLY", ph, 6.0, clamp=True), g.math("SUBTRACT", 1.0, ph))
        return pos, scl, fade

    bm = bmesh.new(); ico(bm, (0, 0, 0), 0.5, sub=2, jit=0.06)

    def b_smoke(N, L, bs):
        a = attr(N, "fade", "INSTANCER")
        m_ = N.new("ShaderNodeMath"); m_.operation = "MULTIPLY"; m_.inputs[1].default_value = 0.55
        L.new(a, m_.inputs[0]); L.new(m_.outputs[0], bs.inputs["Alpha"])
        bs.inputs["Base Color"].default_value = (0.85, 0.84, 0.82, 1)
    sm = mat("smoke", rough=1.0, build=b_smoke, wipe=False, method="BLENDED", emis=hexc("#ffd9b0"), ek=0.15)
    src = src_obj("smoke_puff", bm, sm)
    particles("smoke", N_, src, sm, f, [(1, 0.0), (tl + 60, 0.0), (tl + 100, 1.0)])


def build_splash():
    N_ = 70
    tl = T["life"]
    p0 = (WHEEL_C.x + 0.9, WHEEL_C.y, WATER_Z + 0.02)

    def f(g, idx):
        t = g.time()
        ph = g.math("FRACT", g.math("ADD", g.math("MULTIPLY", t, 1.5), g.rnd(0, 1, 31, ID=idx)))
        tt = g.math("MULTIPLY", ph, 0.55)
        vx = g.rnd(0.4, 1.9, 32, ID=idx); vy = g.rnd(-0.5, 0.5, 33, ID=idx); vz = g.rnd(0.9, 2.3, 34, ID=idx)
        ox = g.rnd(-0.6, 0.5, 35, ID=idx)
        x = g.math("ADD", ox, g.math("MULTIPLY", vx, tt))
        y = g.math("MULTIPLY", vy, tt)
        z = g.math("SUBTRACT", g.math("MULTIPLY", vz, tt), g.math("MULTIPLY", g.math("MULTIPLY", tt, tt), 4.9))
        pos = g.vmath("ADD", g.comb(x, y, z), p0)
        scl = g.math("MULTIPLY", g.rnd(0.03, 0.07, 36, ID=idx), g.math("SUBTRACT", 1.0, g.math("MULTIPLY", ph, 0.6)))
        return pos, scl, g.math("SUBTRACT", 1.0, ph)

    bm = bmesh.new(); ico(bm, (0, 0, 0), 1.0, sub=1)
    dm = mat("droplet", hexc("#e8f6f4"), rough=0.1, emis=hexc("#e8f6f4"), ek=0.8, wipe=False)
    src = src_obj("droplet_src", bm, dm)
    particles("splash", N_, src, dm, f, [(1, 0.0), (T["life"] + 60, 0.0), (T["life"] + 110, 1.0)])
    # 水車下的白色水沫（兩片扁平的發白圓盤，跟著時間微晃）
    foam_m = mat("foam", hexc("#e6f2ef"), rough=0.6, wipe=False, alpha=0.7, method="BLENDED")
    bm = bmesh.new()
    for k in range(7):
        ico(bm, (WHEEL_C.x + random.uniform(-0.4, 1.3), WHEEL_C.y + random.uniform(-0.35, 0.35), WATER_Z + 0.01),
            random.uniform(0.18, 0.35), sub=2, sz=(1.6, 1, 0.08))
    foam = bm_obj("foam", bm, foam_m, smooth=True, origin=(WHEEL_C.x, WHEEL_C.y, WATER_Z))
    pop(foam, T["life"] + 80)


BUTTER = []


def build_butterflies():
    tl = T["life"]
    cols = ["#ff8a1f", "#fff3d6", "#5aa8ff", "#ffcf2e", "#ff6fb0", "#ff8a1f"]
    for i, c in enumerate(cols):
        wm = mat(f"wing{i}", hexc(c), rough=0.5, wipe=False, emis=hexc(c), ek=0.25)
        body = bpy.data.objects.new(f"butterfly{i}", None); C_WORLD.objects.link(body)
        wings = []
        for side in (-1, 1):
            bm = bmesh.new()
            ctr = bm.verts.new((0, 0, 0))
            ring_ = []
            for k in range(11):
                a = math.pi * k / 10   # 半圓：前翅＋後翅兩瓣
                rr = 0.13 * (0.75 + 0.35 * abs(math.sin(2 * a)))
                ring_.append(bm.verts.new((side * rr * math.sin(a), rr * math.cos(a) * 0.8, 0)))
            for k in range(10):
                vs = (ctr, ring_[k], ring_[k + 1]) if side > 0 else (ctr, ring_[k + 1], ring_[k])
                bm.faces.new(vs)
            w = bm_obj(f"wing{i}_{side}", bm, wm, parent=body)
            wings.append((side, w))
        bm = bmesh.new(); ico(bm, (0, 0, 0), 0.5, sub=1, sz=(0.02, 0.1, 0.02))
        bm_obj(f"bbody{i}", bm, mat("bbody", hexc("#1a1612"), wipe=False), parent=body)
        cx, cy = random.uniform(-3.5, 2.5), random.uniform(-4.6, -3.1)
        cz = random.uniform(0.6, 1.4)
        ph = random.uniform(0, 6.28)
        A, B = random.uniform(0.8, 1.6), random.uniform(0.4, 0.65)
        w1, w2 = random.uniform(0.025, 0.04), random.uniform(0.035, 0.055)

        def path(f):
            t = f - tl
            return Vector((cx + A * math.sin(w1 * t + ph), cy + B * math.sin(w2 * t + ph * 1.3),
                           cz + 0.25 * math.sin(0.11 * t + ph) + 0.05 * math.sin(0.9 * t)))
        start = tl + 30 + i * 12
        body.scale = (0.001,) * 3; body.keyframe_insert("scale", frame=start - 1)
        body.scale = (1, 1, 1); body.keyframe_insert("scale", frame=start + 6)
        for f in range(start - 1, T["end"] + 4, 3):
            p = path(f); d = path(f + 1) - p
            body.location = p; body.keyframe_insert("location", frame=f)
            body.rotation_euler = (0, 0, math.atan2(d.y, d.x) - math.pi / 2)
            body.keyframe_insert("rotation_euler", index=2, frame=f)
        for side, w in wings:
            k = 0
            for f in range(start - 1, T["end"] + 4, 3):
                w.rotation_euler = (0, side * (-1.0 if k % 2 == 0 else 0.35), 0)
                w.keyframe_insert("rotation_euler", index=1, frame=f)
                k += 1
        BUTTER.append(body)
    stat("butterflies", len(cols))


# ---------- 建場景 ----------
t_build = time.time()
build_terrain()
build_blockout()
build_stones()
wood_m = build_timber()
build_openings(wood_m)
build_wheel()
animate_wheel()
build_thatch()
build_nature()
build_water()
build_smoke()
build_splash()
build_butterflies()
print("BUILD seconds", round(time.time() - t_build, 1))

# ---------- 燈光：白天 → 黃金時刻 ----------
world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
mr = WN.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.0; mr.inputs["From Max"].default_value = 1.0
WL.new(sp.outputs["Z"], mr.inputs["Value"])
day = ramp(WN, WL, mr.outputs["Result"], [(0.0, hexc("#dce8f0")), (0.12, hexc("#a6c8e6")), (0.55, hexc("#5a8fcf"))])
gold = ramp(WN, WL, mr.outputs["Result"], [(0.0, hexc("#ffc890")), (0.05, hexc("#f9dcc0")), (0.16, hexc("#acc9e4")),
                                           (0.55, hexc("#5a8ccc"))])
fac_node = WN.new("ShaderNodeMix"); fac_node.data_type = "RGBA"
WL.new(day, sk(fac_node, "A", "RGBA")); WL.new(gold, sk(fac_node, "B", "RGBA"))
WL.new(sk(fac_node, "Result", "RGBA", out=True), bg.inputs["Color"])
fac = sk(fac_node, "Factor", "VALUE")
tl = T["life"]
for f, v in ((1, 0.0), (tl + 20, 0.0), (tl + 140, 1.0)):
    fac.default_value = v; fac.keyframe_insert("default_value", frame=f)
bg.inputs["Strength"].default_value = P.get("sky", 0.9)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(1.5)
for f, en, col, d in ((1, 3.4, (1, 0.97, 0.93), (0.45, 0.55, -0.7)), (tl + 20, 3.4, (1, 0.97, 0.93), (0.45, 0.55, -0.7)),
                      (tl + 150, 4.6, (1.0, 0.6, 0.32), (0.62, 0.74, -0.24))):
    sun.data.energy = en; sun.data.keyframe_insert("energy", frame=f)
    sun.data.color = col; sun.data.keyframe_insert("color", frame=f)
    sun.rotation_euler = Vector(d).to_track_quat("-Z", "Y").to_euler(); sun.keyframe_insert("rotation_euler", frame=f)
# 窗內暖光（照到窗台）
for i, p in enumerate(((-2.25, -0.6, 3.85), (1.8, -0.6, 3.85), (1.85, -0.6, 1.5))):
    ld = bpy.data.lights.new(f"winlight{i}", "POINT"); ld.color = hexc("#ffb86a"); ld.shadow_soft_size = 0.3
    try:
        ld.use_shadow = False
    except Exception:
        pass
    lo = bpy.data.objects.new(f"winlight{i}", ld); lo.location = p; sc.collection.objects.link(lo)
    for f, en in ((1, 0.0), (tl + 50, 0.0), (tl + 110, 35.0)):
        ld.energy = en; ld.keyframe_insert("energy", frame=f)

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 24)
cam.data.clip_end = 400
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
sc.camera = cam
shots = [
    (1, (0.0, -21.0, 17.0), (0, 0.0, 0.0)),
    (T["block"] - 20, (3.0, -17.0, 12.5), (0, 0.0, 0.5)),
    (T["block"] + 10, (-6.5, -16.0, 9.0), (0, 1.0, 3.0)),
    (T["model"] - 15, (-5.5, -14.0, 7.0), (0, 1.0, 3.2)),
    (T["model"] + 10, (-4.6, -9.0, 3.0), (-0.6, -0.4, 2.0)),
    (T["model"] + 110, (-0.5, -8.2, 2.6), (0.6, 0.0, 2.2)),
    (T["roof"] - 15, (3.0, -9.0, 4.8), (0.5, 0.5, 4.0)),
    (T["roof"] + 10, (3.5, -10.0, 9.8), (0.0, 2.0, 6.2)),
    (T["roof"] + 125, (-2.5, -10.5, 10.5), (0.3, 2.2, 6.6)),
    (T["mat"] + 5, (-3.5, -13.0, 6.0), (0.0, 1.0, 3.6)),
    (T["nature"] - 8, (2.0, -13.5, 5.0), (0.0, 1.0, 3.4)),
    (T["nature"] + 10, (6.5, -14.5, 4.2), (0.0, 0.0, 2.8)),
    (T["life"] - 20, (-3.0, -14.5, 3.6), (0.0, 0.0, 2.6)),
    (T["life"] + 10, (-4.2, -7.8, 2.5), (-1.0, -1.3, 0.9)),
    (T["life"] + 90, (0.6, -7.0, 1.9), (-0.9, -1.3, 1.4)),
    (T["life"] + 150, (0.8, -8.0, 3.6), (1.6, 1.5, 6.6)),
]
for f, loc, t in shots:
    cam.location = loc; cam.keyframe_insert("location", frame=f)
    tgt.location = t; tgt.keyframe_insert("location", frame=f)
# 成品：環繞（緩入緩出）
CEN = Vector((0.4, 1.0, 0.0))
fa, fb = T["final"] + 10, T["end"]


def orbit(f):
    u = max(0.0, min(1.0, (f - fa) / (fb - fa)))
    e = u * u * (3 - 2 * u) * 0.75 + u * 0.25
    az = math.radians(-132 + 58 * e)
    R = 16.5 - 3.0 * e
    z = 5.0 - 2.2 * e
    loc = CEN + Vector((R * math.cos(az), R * math.sin(az), z))
    tg = Vector((0.0 - 0.3 * e, 0.6, 4.3 - 0.4 * e))
    return loc, tg


def ins_orbit():
    for f in range(fa, fb + 5, 4):
        loc, tg = orbit(f)
        cam.location = loc; cam.keyframe_insert("location", frame=f)
        tgt.location = tg; tgt.keyframe_insert("location", frame=f)
keys_linear(ins_orbit)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr_, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
                   ("shadow_resolution_scale", P.get("shadow_res", 0.75)), ("use_shadow_jitter_viewport", False)):
    try:
        setattr(sc.eevee, attr_, val)
    except Exception as ex:
        print("eevee", attr_, ex)
r.resolution_x, r.resolution_y = P.get("w", 720), P.get("h", 1280)
r.resolution_percentage = P.get("pct", 100)
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", 0.0)
if P.get("bloom", True):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); gl_ = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.0), ("Strength", 0.35), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

if P.get("eval_stats", True):   # 成品格的實際數量（含 GN 草、花實例）
    sc.frame_set(T["end"] - 10)
    dg = bpy.context.evaluated_depsgraph_get()
    inst, tri = {}, 0
    for oi_ in dg.object_instances:
        ob_ = oi_.object
        if ob_.type == "MESH":
            n_ = sum(len(p_.vertices) - 2 for p_ in ob_.data.polygons)
            tri += n_
            if oi_.is_instance:
                k_ = oi_.parent.name if oi_.parent else "?"
                inst[k_] = inst.get(k_, 0) + 1
    STATS["final_triangles"] = tri
    STATS["instances"] = inst
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "wheel_omega_rad_per_frame": WHEEL.get("omega")},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "watermill_cottage.blend"))
r.image_settings.file_format = "PNG"
if P.get("anim"):
    step = P.get("step", 1)
    for fr in range(F0, F1 + 1, step):
        path = os.path.join(OUT, f"f{fr:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        sc.frame_set(fr)
        r.filepath = path
        bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [P.get("frame", 1250)]):
        t0 = time.time()
        sc.frame_set(fr)
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("FRAMETIME", fr, round(time.time() - t0, 2))
print("DONE")
