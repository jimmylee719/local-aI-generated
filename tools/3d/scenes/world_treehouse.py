"""黃昏樹屋：全程式生成、一層一層「長出來」的 Blender 場景（逐層搭建 Shorts 用，代號 treehouse）。
沿用 world_cat_street.py 的做法（mat()+WIPE_T 黏土掃成真材質、pop() 彈出、bmesh 合併、相機+target、EEVEE+AgX+Bloom）。
層：1 樹（樹幹長高、樹根爬出、70 根枝條一代一代長出去）→ 2 平台（斜撐、樑、甲板一片片鋪）→ 3 小屋（直立木板、拱窗、門、
    屋瓦一排排、欄杆）→ 4 細節（梯子、吊橋、鞦韆、燈籠、串燈、木桶、鳥屋）→ 5 樹葉（GN 撒上千叢葉子、草、灌木、遠景樹）
    → 6 材質（由下往上刷）→ 7 黃昏（太陽落下、窗與串燈一盞盞亮、螢火蟲、樹葉隨風擺、鞦韆盪）→ 8 成品（環繞升鏡）。
材質掃描沿 Z（由地面往樹梢刷）；風、螢火蟲、葉子長出都是 Geometry Nodes 依時間算，不是假的。
用法：Blender -b --factory-startup -noaudio -P world_treehouse.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct step raytrace save_blend exposure lens dof
"""
import bpy, bmesh, math, random, json, sys, os
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(5)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
F0, F1 = P.get("frames", [1, 1260])
sc.frame_start, sc.frame_end = F0, F1

T = {"tree": 1, "platform": 190, "cabin": 340, "details": 500, "foliage": 650, "mat": 795, "dusk": 905,
     "final": 1050, "end": 1260}
T.update(P.get("timeline", {}))
N0, N1 = T["dusk"] + 40, T["dusk"] + 130          # 入夜值 0→1（燈一盞盞亮）
DZ = 4.5                                           # 甲板面高度
DECK = (-2.8, 3.2, -2.9, 1.5)                      # x0 x1 y0 y1
CAB = (-2.0, 0.9, -2.5, 0.6)                       # 小屋外牆
WALL_H, RIDGE_H = 2.5, 1.15
STATS = {}


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


def hexc(h):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def coll(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


C_WORLD = coll("world")


def value_group(name):
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
    v = ng.nodes.new("ShaderNodeValue")
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(v.outputs[0], out.inputs[0])
    return ng, v


G_WIPE, V_WIPE = value_group("WIPE_T")     # z < 值 的地方換成真材質（由地面往上刷）
G_NIGHT, V_NIGHT = value_group("NIGHT")


def key_value(v, pairs, linear=False):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


key_value(V_WIPE, [(1, -1.5), (T["mat"], -1.5), (T["mat"] + 95, 17.0)])
key_value(V_NIGHT, [(1, 0.0), (N0, 0.0), (N1, 1.0)])
for ng in (G_NIGHT,):
    ad = ng.animation_data
    if ad and ad.action:
        try:
            fcs = list(ad.action.fcurves)
        except AttributeError:
            fcs = [fc for ly in ad.action.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]
        for fc in fcs:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


def night_on_frame(thr):
    return int(N0 + thr * (N1 - N0))


M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def mat(name, col, rough=0.6, metal=0.0, emis=None, ek=0.0, tex=None, axis=(1, 1, 1), on="random", bump=0.0):
    """真材質＋黏土混合（Z 掃描）；發光 × 入夜值，on=random 依物件／實例亂數、obcolor 依 ob.color 門檻、None 同時亮。"""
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
    cs = real.inputs["Base Color"]

    def noise_ramp(scale, detail, stretch, c0, c1, p0=0.3, p1=0.75, bump_k=0.0):
        tc = N.new("ShaderNodeTexCoord")
        mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
        L.new(mp.outputs[0], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = p0, (*c0, 1)
        e[1].position, e[1].color = p1, (*c1, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"])
        if bump_k:
            b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = bump_k
            L.new(nz.outputs["Fac"], b.inputs["Height"]); L.new(b.outputs["Normal"], real.inputs["Normal"])
        return cr.outputs["Color"]

    def tint_random(sock, lo=0.78, hi=1.18):
        oi = N.new("ShaderNodeObjectInfo")
        mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = lo; mr.inputs["To Max"].default_value = hi
        L.new(oi.outputs["Random"], mr.inputs["Value"])
        vm = N.new("ShaderNodeVectorMath"); vm.operation = "SCALE"
        L.new(sock, vm.inputs[0]); L.new(mr.outputs["Result"], vm.inputs["Scale"])
        return vm.outputs[0]

    if tex == "bark":
        c = noise_ramp(4.0, 8, (7, 7, 0.55), [x * 0.45 for x in col], col, 0.32, 0.72, bump_k=0.55)
        L.new(c, cs)
    elif tex == "wood":
        c = noise_ramp(3.5, 5, axis, [x * 0.68 for x in col], col, 0.3, 0.7, bump_k=0.12)
        L.new(tint_random(c), cs)
    elif tex == "grass":
        c = noise_ramp(0.35, 4, (1, 1, 1), [x * 0.55 for x in col], col, 0.35, 0.7, bump_k=0.1)
        L.new(c, cs)
    elif tex == "stone":
        c = noise_ramp(2.5, 6, (1, 1, 1), [x * 0.6 for x in col], col, 0.35, 0.7, bump_k=0.35)
        L.new(tint_random(c, 0.8, 1.15), cs)
    elif tex == "rand" and isinstance(col, list):
        oi = N.new("ShaderNodeObjectInfo")
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "LINEAR"; e = cr.color_ramp.elements
        for i, c_ in enumerate(col):
            el = e[i] if i < 2 else e.new(0.5)
            el.position, el.color = i / (len(col) - 1), (*c_, 1)
        L.new(oi.outputs["Random"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
    elif tex == "tint":
        cs.default_value = (*col, 1)
        rgb = N.new("ShaderNodeRGB"); rgb.outputs[0].default_value = (*col, 1)
        L.new(tint_random(rgb.outputs[0]), cs)
    else:
        cs.default_value = (*col, 1)
    if emis is not None:
        real.inputs["Emission Color"].default_value = (*emis, 1)
        night = gnode(nt, G_NIGHT)
        if on in ("random", "obcolor"):
            oi = N.new("ShaderNodeObjectInfo")
            sub = N.new("ShaderNodeMath"); sub.operation = "SUBTRACT"
            mul0 = N.new("ShaderNodeMath"); mul0.operation = "MULTIPLY"; mul0.inputs[1].default_value = 0.85
            L.new(oi.outputs["Random" if on == "random" else "Color"], mul0.inputs[0])
            if on == "obcolor":
                mul0.inputs[1].default_value = 1.0
            L.new(night.outputs[0], sub.inputs[0]); L.new(mul0.outputs[0], sub.inputs[1])
            sat = N.new("ShaderNodeMath"); sat.operation = "MULTIPLY"; sat.use_clamp = True; sat.inputs[1].default_value = 8.0
            L.new(sub.outputs[0], sat.inputs[0]); o_ = sat.outputs[0]
        else:
            o_ = night.outputs[0]
        k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = ek
        L.new(o_, k.inputs[0]); L.new(k.outputs[0], real.inputs["Emission Strength"])
    clay = N.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); clay.inputs["Roughness"].default_value = 0.85
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    wipe = gnode(nt, G_WIPE)
    mr = N.new("ShaderNodeMath"); mr.operation = "SUBTRACT"
    L.new(wipe.outputs[0], mr.inputs[0]); L.new(sep.outputs["Z"], mr.inputs[1])
    cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.use_clamp = True; cl.inputs[1].default_value = 2.0
    L.new(mr.outputs[0], cl.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(cl.outputs[0], mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


# ---------- 材質表 ----------
MAT = dict(
    bark=lambda: mat("bark", hexc("#6e5440"), rough=0.85, tex="bark"),
    deck=lambda: mat("deck", hexc("#a8774c"), rough=0.7, tex="wood", axis=(6, 0.5, 6)),
    wallw=lambda: mat("wallw", hexc("#b98a5c"), rough=0.7, tex="wood", axis=(5, 5, 0.35)),
    trim=lambda: mat("trim", hexc("#6e4a30"), rough=0.65, tex="wood", axis=(1.5, 1.5, 1.5)),
    beam=lambda: mat("beam", hexc("#83593a"), rough=0.75, tex="wood", axis=(1.2, 1.2, 1.2)),
    roof=lambda: mat("roof", hexc("#3b3f4a"), rough=0.7, tex="tint"),
    rope=lambda: mat("rope", hexc("#b49a6a"), rough=0.9),
    iron=lambda: mat("iron", hexc("#22201e"), rough=0.4, metal=0.85),
    win=lambda: mat("win", hexc("#2a2018"), rough=0.15, emis=hexc("#ffad4a"), ek=5.5, on="obcolor"),
    langlass=lambda: mat("langlass", hexc("#3a2a18"), rough=0.2, emis=hexc("#ffb257"), ek=14.0, on="obcolor"),
    bulb=lambda: mat("bulb", hexc("#4a4030"), rough=0.3, emis=hexc("#ffd48a"), ek=22.0, on="random"),
    firefly=lambda: mat("firefly", hexc("#d8ff8a"), rough=0.5, emis=hexc("#e6ff7a"), ek=30.0, on=None),
    grass=lambda: mat("grassground", hexc("#4c6d2e"), rough=0.95, tex="grass"),
    blade=lambda: mat("blade", [hexc("#3f6a26"), hexc("#5d8a34"), hexc("#7c9c3e"), hexc("#34562a")], rough=0.8, tex="rand"),
    leaf=lambda: mat("leaf", [hexc("#2f5a26"), hexc("#4a7a2e"), hexc("#6a9a3a"), hexc("#8eae48"), hexc("#3f6a2a")],
                     rough=0.65, tex="rand"),
    bush=lambda: mat("bush", [hexc("#2c4f24"), hexc("#44702c"), hexc("#5f8a38")], rough=0.8, tex="rand"),
    stone=lambda: mat("stone", hexc("#8a8a86"), rough=0.8, tex="stone"),
    bgtrunk=lambda: mat("bgtrunk", hexc("#5a3e2c"), rough=0.9),
    bgleaf=lambda: mat("bgleaf", [hexc("#3a5a34"), hexc("#4e6e3c"), hexc("#2f4a30")], rough=0.85, tex="rand"),
    hill=lambda: mat("hill", hexc("#3e5560"), rough=1.0),
    barrel=lambda: mat("barrel", hexc("#9a6a40"), rough=0.7, tex="wood", axis=(4, 4, 0.4)),
    wire=lambda: mat("wire", hexc("#1a1612"), rough=0.6),
    door=lambda: mat("door", hexc("#7c5232"), rough=0.6, tex="wood", axis=(5, 5, 0.4)),
)


def G(k):
    return MAT[k]()


# ---------- 幾何小工具 ----------
def bm_obj(name, bm, mats, smooth=False, origin=None, coll_=None):
    if not isinstance(mats, (list, tuple)):
        mats = [mats]
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
    ob = bpy.data.objects.new(name, me)
    if origin is not None:
        ob.location = origin
    for m_ in mats:
        me.materials.append(m_)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    (coll_ or C_WORLD).objects.link(ob)
    stat("objects"); stat("faces", len(me.polygons))
    return ob


def tag(bm, verts, mi):
    fs = set()
    for v in verts:
        fs.update(v.link_faces)
    for f in fs:
        f.material_index = mi


def obox(bm, c, size, ax=(1, 0, 0), ay=(0, 1, 0), az=(0, 0, 1), bev=0.0, mi=0):
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r["verts"]
    bmesh.ops.scale(bm, vec=Vector(size), verts=vs)
    m3 = Matrix((Vector(ax).normalized(), Vector(ay).normalized(), Vector(az).normalized())).transposed()
    bmesh.ops.transform(bm, matrix=m3.to_4x4(), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    faces = {f for v in vs for f in v.link_faces}
    if bev > 0:
        es = list({e for v in vs for e in v.link_edges})
        try:
            res = bmesh.ops.bevel(bm, geom=list(vs) + es, offset=bev, segments=1, affect="EDGES", profile=0.5)
            faces = {f for f in faces if f.is_valid} | set(res.get("faces", []))
        except Exception as ex:
            print("bevel", ex)
    if mi:
        for f in faces:
            f.material_index = mi
    return [v for f in faces for v in f.verts]


def box(bm, c, s, bev=0.0, mi=0):
    return obox(bm, c, s, bev=bev, mi=mi)


def cyl(bm, c, r1, r2, h, seg=16, axis="Z", mi=0):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    vs = res["verts"]
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    if mi:
        tag(bm, vs, mi)
    return vs


def seg(bm, a, b, r, n=8, mi=0, r2=None):
    a, b = Vector(a), Vector(b); d = b - a
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r if r2 is None else r2, depth=d.length)
    q = d.to_track_quat("Z", "Y")
    bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=res["verts"])
    bmesh.ops.translate(bm, vec=(a + b) / 2, verts=res["verts"])
    if mi:
        tag(bm, res["verts"], mi)
    return res["verts"]


def ico(bm, c, r, sub=2, sz=(1, 1, 1), jit=0.0, mi=0):
    vs = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)["verts"]
    if jit:
        for v in vs:
            v.co *= 1 + random.uniform(-jit, jit)
    bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    if mi:
        tag(bm, vs, mi)
    return vs


def torus(bm, c, R, r, axis="Z", seg_=20, rseg=6, arc=1.0, mi=0):
    vs, ring = [], []
    n = seg_ + (0 if arc >= 1.0 else 1)
    for i in range(n):
        a = 2 * math.pi * arc * i / seg_
        row = []
        for j in range(rseg):
            b = 2 * math.pi * j / rseg
            p = Vector(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
            row.append(bm.verts.new(p)); vs.append(row[-1])
        ring.append(row)
    for i in range(seg_ if arc >= 1.0 else seg_):
        for j in range(rseg):
            bm.faces.new((ring[i][j], ring[(i + 1) % n][j], ring[(i + 1) % n][(j + 1) % rseg], ring[i][(j + 1) % rseg]))
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    if mi:
        tag(bm, vs, mi)
    return vs


# ---------- 動畫小工具 ----------
def pop(ob, f, kind="grow", h=2.2):
    f = int(f)
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, h), (8, 0.0), (11, h * 0.05), (14, 0.0)):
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


def grow_z(ob, f0, f1):
    ob.scale = (1, 1, 0.001); ob.keyframe_insert("scale", frame=f0 - 1); ob.keyframe_insert("scale", frame=f0)
    ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f1)


def window(t0, t1, i, n):
    return t0 + (t1 - t0) * (i / max(1, n - 1))


def curve_obj(name, splines, material, f0, dur, bev_res=2, caps=True):
    """splines: [[(pos, radius), ...], ...]；bevel_factor_end 0→1 讓它沿長度「長出來」。"""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = 1.0; cu.bevel_resolution = bev_res
    try:
        cu.use_fill_caps = caps
    except Exception:
        pass
    for pts in splines:
        sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
        for i, (p, r) in enumerate(pts):
            sp.points[i].co = (*p, 1); sp.points[i].radius = r
    try:
        cu.bevel_factor_mapping_end = "SPLINE"
    except Exception:
        pass
    ob = bpy.data.objects.new(name, cu); C_WORLD.objects.link(ob)
    ob.data.materials.append(material)
    cu.bevel_factor_end = 0.0; cu.keyframe_insert("bevel_factor_end", frame=int(f0))
    cu.bevel_factor_end = 1.0; cu.keyframe_insert("bevel_factor_end", frame=int(f0 + dur))
    stat("curves")
    return ob


def catenary(p0, p1, sag, n=24):
    p0, p1 = Vector(p0), Vector(p1)
    return [p0.lerp(p1, i / (n - 1)) - Vector((0, 0, sag * 4 * (i / (n - 1)) * (1 - i / (n - 1)))) for i in range(n)]


def wire(name, pts, r, material, f0, dur=24):
    return curve_obj(name, [[(p, r) for p in pts]], material, f0, dur, bev_res=1, caps=False)


# ---------- GN 撒點（葉叢、草、串燈、螢火蟲）：依 birth 屬性長出來、風擺、飄動、閃爍 ----------
def src_mesh(name, bm, material):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(material)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    ob.hide_render = True; ob.hide_viewport = True
    return ob, len(me.polygons)


def scatter(name, pts, birth, src, nfaces, scale=None, rot=None, dur=10, sway=0.0, sway_speed=0.5, sway_scale=0.18,
            drift=0.0, drift_speed=0.08, blink=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in pts], [], [])
    n = len(pts)
    scale = scale or [1.0] * n
    rot = rot or [(0, 0, 0)] * n
    a = me.attributes.new("birth", "FLOAT", "POINT"); a.data.foreach_set("value", [float(b) for b in birth])
    a = me.attributes.new("sc", "FLOAT", "POINT"); a.data.foreach_set("value", [float(s) for s in scale])
    a = me.attributes.new("rot", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", [c for r in rot for c in r])
    ob = bpy.data.objects.new(name, me); C_WORLD.objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    Nn, L = ng.nodes, ng.links
    gi, go = Nn.new("NodeGroupInput"), Nn.new("NodeGroupOutput")
    st = Nn.new("GeometryNodeInputSceneTime")

    def named(nm, dt="FLOAT"):
        n_ = Nn.new("GeometryNodeInputNamedAttribute"); n_.data_type = dt; n_.inputs["Name"].default_value = nm
        return next(o for o in n_.outputs if o.enabled and (o.type == ("VECTOR" if dt == "FLOAT_VECTOR" else "VALUE")))

    def math(op, a_, b_=None, clamp=False):
        m_ = Nn.new("ShaderNodeMath"); m_.operation = op; m_.use_clamp = clamp
        for i, x in enumerate((a_, b_)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                m_.inputs[i].default_value = x
            else:
                L.new(x, m_.inputs[i])
        return m_.outputs[0]

    def vmath(op, a_, b_):
        m_ = Nn.new("ShaderNodeVectorMath"); m_.operation = op
        L.new(a_, m_.inputs[0])
        if isinstance(b_, (int, float)):
            m_.inputs["Scale"].default_value = b_
        elif isinstance(b_, tuple):
            m_.inputs[1].default_value = b_
        else:
            L.new(b_, m_.inputs[1])
        return m_.outputs[0]

    def noise4(scale_, speed):
        pos = Nn.new("GeometryNodeInputPosition")
        nz = Nn.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"; nz.inputs["Scale"].default_value = scale_
        nz.inputs["Detail"].default_value = 1.0
        L.new(pos.outputs[0], nz.inputs["Vector"])
        L.new(math("MULTIPLY", st.outputs["Seconds"], speed), nz.inputs["W"])
        return vmath("SUBTRACT", nz.outputs["Color"], (0.5, 0.5, 0.5))

    # 長大：smoothstep((frame - birth)/dur)，帶一點彈性
    b_ = named("birth")
    t_ = math("DIVIDE", math("SUBTRACT", st.outputs["Frame"], b_), float(dur))
    t_ = math("MULTIPLY", t_, 1.0, clamp=True)
    sm = math("MULTIPLY", math("MULTIPLY", t_, t_), math("SUBTRACT", 3.0, math("MULTIPLY", t_, 2.0)))
    over = math("MULTIPLY", math("SINE", math("MULTIPLY", t_, 3.14159)), 0.18)
    grow = math("ADD", sm, over)
    s_ = math("MULTIPLY", grow, named("sc"))
    if blink:
        rv = Nn.new("FunctionNodeRandomValue"); rv.data_type = "FLOAT"
        rvo = next(o for o in rv.outputs if o.enabled and o.type == "VALUE")
        ph = math("ADD", math("MULTIPLY", st.outputs["Seconds"], 2.3), math("MULTIPLY", rvo, 40.0))
        bl = math("ADD", math("MULTIPLY", math("SINE", ph), 1.6), 0.55, clamp=True)
        s_ = math("MULTIPLY", s_, math("ADD", math("MULTIPLY", bl, 0.8), 0.2))
    geo = gi.outputs[0]
    if drift:
        setp = Nn.new("GeometryNodeSetPosition")
        L.new(geo, setp.inputs["Geometry"]); L.new(vmath("SCALE", noise4(0.3, drift_speed), drift), setp.inputs["Offset"])
        geo = setp.outputs[0]
    rot_ = named("rot", "FLOAT_VECTOR")
    if sway:
        rot_ = vmath("ADD", rot_, vmath("SCALE", noise4(sway_scale, sway_speed), sway))
    oi = Nn.new("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = src
    inst = Nn.new("GeometryNodeInstanceOnPoints")
    L.new(geo, inst.inputs["Points"]); L.new(oi.outputs["Geometry"], inst.inputs["Instance"])
    L.new(rot_, inst.inputs["Rotation"]); L.new(s_, inst.inputs["Scale"])
    L.new(inst.outputs[0], go.inputs[0])
    md = ob.modifiers.new(name, "NODES"); md.node_group = ng
    stat("instances_" + name, n); stat("instanced_faces", n * nfaces)
    return ob


# ============================================================
# 1 樹：樹幹（根部板根）、樹根、三代枝條
# ============================================================
LOBES = [math.radians(a) for a in (15, 80, 150, 215, 305)]     # 板根方向（避開正前方 -Y＝270° 放梯子）


def trunk_center(z):
    return Vector((0.12 * math.sin(z * 0.33), 0.07 * math.sin(z * 0.27 + 1.0), z))


def trunk_r(z, th):
    zc = max(z, 0.0)
    R = 0.56 - 0.012 * zc + 0.6 * math.exp(-zc / 0.75)
    lobe = sum(max(0.0, math.cos(th - a)) ** 8 for a in LOBES)
    return R * (1 + 0.6 * lobe * math.exp(-zc / 0.9)) + 0.028 * math.sin(9 * th + z * 0.9) + 0.012 * math.sin(23 * th - z * 2.1)


def build_tree():
    bm = bmesh.new()
    nseg, zs = 40, [-0.4 + i * 0.25 for i in range(39)]
    rings = []
    for z in zs:
        c = trunk_center(z)
        rings.append([bm.verts.new((c.x + trunk_r(z, th) * math.cos(th), c.y + trunk_r(z, th) * math.sin(th), z))
                      for th in (2 * math.pi * j / nseg for j in range(nseg))])
    for a, b in zip(rings, rings[1:]):
        for j in range(nseg):
            bm.faces.new((a[j], a[(j + 1) % nseg], b[(j + 1) % nseg], b[j]))
    bm.faces.new(list(reversed(rings[-1])))
    # 樹瘤
    for z, th in ((2.0, 0.6), (3.3, 2.6), (1.4, 4.1), (5.6, 5.5)):
        c = trunk_center(z); r = trunk_r(z, th)
        ico(bm, (c.x + r * math.cos(th), c.y + r * math.sin(th), z), 0.13, sub=1, sz=(1, 1, 1.4), jit=0.15)
    trunk = bm_obj("trunk", bm, G("bark"), smooth=True, origin=(0, 0, -0.4))
    grow_z(trunk, T["tree"] + 6, T["tree"] + 80)
    STATS["trunk_rings"] = len(zs)
    # 樹根：沿地面爬出去
    roots = []
    for i, a in enumerate(LOBES + [math.radians(a) for a in (45, 185, 255)]):
        L_ = random.uniform(1.6, 2.6)
        pts = []
        for k in range(12):
            t = k / 11
            d = 0.7 + t * L_
            aa = a + 0.25 * math.sin(t * 3 + i)
            pts.append(((d * math.cos(aa), d * math.sin(aa), 0.25 * (1 - t) ** 1.5 - 0.06), 0.24 * (1 - t) + 0.03))
        roots.append(curve_obj(f"root{i}", [pts], G("bark"), T["tree"] + 20 + i * 4, 40))
    # 枝條
    BR = []

    def path(p0, d, length, r0, r1, n=12, up=0.15, wob=0.25):
        pts, p, d = [], Vector(p0), Vector(d).normalized()
        step = length / (n - 1)
        for k in range(n):
            t = k / (n - 1)
            pts.append((tuple(p), r0 + (r1 - r0) * t ** 0.8))
            d = (d + Vector((random.uniform(-wob, wob), random.uniform(-wob, wob), up * (0.5 - t)))).normalized()
            p = p + d * step
        return pts

    def at(pts, t):
        i = min(len(pts) - 1, int(t * (len(pts) - 1)))
        return Vector(pts[i][0]), pts[i][1], (Vector(pts[min(i + 1, len(pts) - 1)][0]) - Vector(pts[max(i - 1, 0)][0])).normalized()

    f_start = T["tree"] + 72
    gen1 = []
    azs = [20, 75, 130, 185, 235, 295, 345]
    for i, az in enumerate(azs):
        az = math.radians(az + random.uniform(-12, 12))
        z0 = random.uniform(6.4, 8.4)
        c = trunk_center(z0)
        el = math.radians(random.uniform(22, 42))
        d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        pts = path(c, d, random.uniform(4.4, 5.8), random.uniform(0.3, 0.36), 0.1, n=14, up=0.12)
        f0 = f_start + i * 5
        gen1.append((pts, f0, 32))
    lead = path(trunk_center(8.8), (0.05, 0.02, 1), 5.0, 0.38, 0.12, n=14, up=0.0, wob=0.1)
    gen1.append((lead, f_start + 10, 34))
    gen2, gen3 = [], []
    for pts, f0, dur in gen1:
        for t in (0.38, 0.62, 0.86):
            p, r, d = at(pts, t)
            side = Vector((-d.y, d.x, 0)).normalized() * random.choice((-1, 1))
            nd = (d + side * random.uniform(0.7, 1.1) + Vector((0, 0, random.uniform(0.2, 0.6)))).normalized()
            p2 = path(p, nd, random.uniform(2.0, 3.0), r * 0.72, 0.05, n=10, up=0.2)
            gen2.append((p2, f0 + dur * t, 22))
    for pts, f0, dur in gen2:
        for t in (0.5, 0.88):
            p, r, d = at(pts, t)
            side = Vector((-d.y, d.x, 0)).normalized() * random.choice((-1, 1))
            nd = (d + side * random.uniform(0.6, 1.0) + Vector((0, 0, 0.3))).normalized()
            p3 = path(p, nd, random.uniform(1.2, 1.8), r * 0.75, 0.025, n=7, up=0.3)
            gen3.append((p3, f0 + dur * t, 16))
    for g, lst, res in ((1, gen1, 3), (2, gen2, 2), (3, gen3, 1)):
        for i, (pts, f0, dur) in enumerate(lst):
            BR.append(curve_obj(f"branch{g}_{i}", [pts], G("bark"), f0, dur, bev_res=res))
        stat(f"branches_gen{g}", len(lst))
    return gen1, gen2, gen3


# ============================================================
# 2 平台：斜撐、主樑、格柵、甲板（一片片鋪）
# ============================================================
def build_platform():
    t0 = T["platform"]
    x0, x1, y0, y1 = DECK
    items = []
    # 斜撐：從樹幹 z=2.4 斜上到甲板下
    braces = [(x0 + 0.5, y0 + 0.5), (x1 - 0.5, y0 + 0.5), (x0 + 0.5, y1 - 0.4), (x1 - 0.5, y1 - 0.4), (x1 - 0.5, -0.7), (x0 + 0.4, -0.7)]
    for i, (bx, by) in enumerate(braces):
        bm = bmesh.new()
        a = trunk_center(2.5); d = Vector((bx, by, 0)) - Vector((a.x, a.y, 0)); d.normalize()
        start = Vector((a.x, a.y, 2.5)) + d * 0.35
        seg(bm, start, (bx, by, DZ - 0.42), 0.1, n=8)
        ob = bm_obj(f"brace{i}", bm, G("beam"), origin=tuple(start))
        pop(ob, t0 + 6 + i * 5)
        items.append(ob)
    # 主樑（沿 X）＋圍樑
    bm = bmesh.new()
    for y in (y0 + 0.5, -0.7, y1 - 0.4):
        box(bm, ((x0 + x1) / 2, y, DZ - 0.33), (x1 - x0 + 0.1, 0.2, 0.26), bev=0.02)
    pop(bm_obj("beams", bm, G("beam"), origin=(0, 0, DZ - 0.33)), t0 + 40)
    bm = bmesh.new()
    for x in (x0 + 0.05, x1 - 0.05):
        box(bm, (x, (y0 + y1) / 2, DZ - 0.14), (0.1, y1 - y0, 0.2), bev=0.015)
    for y in (y0 + 0.05, y1 - 0.05):
        box(bm, ((x0 + x1) / 2, y, DZ - 0.14), (x1 - x0, 0.1, 0.2), bev=0.015)
    pop(bm_obj("rim_joists", bm, G("trim"), origin=(0, 0, DZ - 0.14)), t0 + 52)
    # 格柵（沿 Y）
    bm = bmesh.new()
    nj = 0
    x = x0 + 0.4
    while x < x1 - 0.2:
        box(bm, (x, (y0 + y1) / 2, DZ - 0.14), (0.08, y1 - y0 - 0.2, 0.18)); x += 0.5; nj += 1
    pop(bm_obj("joists", bm, G("beam"), origin=(0, 0, DZ - 0.14)), t0 + 62)
    stat("joists", nj)
    # 甲板：一片一片從左鋪到右
    w, gap = 0.2, 0.025
    n = int((x1 - x0) / (w + gap))
    for i in range(n):
        x = x0 + (i + 0.5) * (w + gap)
        bm = bmesh.new()
        box(bm, (x, (y0 + y1) / 2 + random.uniform(-0.03, 0.03), DZ - 0.025), (w, y1 - y0 + 0.08, 0.05), bev=0.012)
        for yy in (y0 + 0.5, -0.7, y1 - 0.4):   # 釘子
            for dx in (-0.05, 0.05):
                cyl(bm, (x + dx, yy, DZ + 0.001), 0.012, 0.012, 0.006, seg=6, mi=1)
        ob = bm_obj(f"plank{i}", bm, [G("deck"), G("iron")], origin=(x, 0, DZ))
        pop(ob, window(t0 + 75, t0 + 140, i, n), "drop", h=1.2)
    stat("deck_planks", n)


# ============================================================
# 3 小屋：直立木板牆（窗洞）、拱窗、門、山牆、屋瓦、欄杆
# ============================================================
WINDOWS = []      # (name, center, normal)
LIGHTS = []       # (pos, color, energy, thr, kind)


def arch_window(name, c, nrm, w, h, f, thr):
    """c=窗下緣中心；nrm=朝外法線（水平）；w 寬 h 直邊高，上面半圓拱。"""
    nrm = Vector(nrm).normalized(); side = Vector((-nrm.y, nrm.x, 0)); up = Vector((0, 0, 1))
    c = Vector(c)
    r = w / 2
    bm = bmesh.new()
    t = 0.07
    for s in (-1, 1):
        obox(bm, c + side * s * (r + t / 2) + up * (h / 2) + nrm * 0.02, (t, 0.12, h), ax=side, ay=nrm, az=up, bev=0.01)
    obox(bm, c + up * (-0.04) + nrm * 0.06, (w + 0.3, 0.2, 0.07), ax=side, ay=nrm, az=up, bev=0.015)   # 窗台
    vs = torus(bm, (0, 0, 0), r + t / 2, t / 2, axis="Z", seg_=14, rseg=5, arc=0.5)
    m3 = Matrix((side, up, nrm)).transposed()
    bmesh.ops.transform(bm, matrix=m3.to_4x4(), verts=vs)
    bmesh.ops.translate(bm, vec=c + up * h + nrm * 0.02, verts=vs)
    obox(bm, c + up * (h * 0.55) + nrm * 0.03, (0.04, 0.04, h * 1.1 + r), ax=side, ay=nrm, az=up)          # 直櫺
    obox(bm, c + up * (h * 0.62) + nrm * 0.03, (w, 0.04, 0.04), ax=side, ay=nrm, az=up)                    # 橫櫺
    frame = bm_obj(name + "_frame", bm, G("trim"), origin=tuple(c))
    # 發光玻璃（矩形＋半圓）
    bm = bmesh.new()
    pts = [c - side * r] + [c + up * h + side * (-r * math.cos(math.pi * k / 12)) + up * (r * math.sin(math.pi * k / 12))
                            for k in range(13)] + [c + side * r]
    vs = [bm.verts.new(p - nrm * 0.0) for p in pts]
    f_ = bm.faces.new(vs)
    if f_.normal.dot(nrm) < 0:
        f_.normal_flip()
    glass = bm_obj(name + "_glass", bm, G("win"), origin=tuple(c))
    glass.color = (thr, thr, thr, 1)
    pop(frame, f); pop(glass, f + 4)
    WINDOWS.append((name, c, nrm))
    LIGHTS.append((tuple(c + up * (h * 0.7) - nrm * 0.9), hexc("#ffa04a"), 55, thr, "window"))


def plank_wall(name, p0, p1, z0, top_fn, holes, f0, f1, wdir_out):
    """p0→p1 牆線上排直立木板；holes=[(u0,u1,zb,zt_fn)] 以沿牆距離 u 表示的窗/門洞。"""
    p0, p1 = Vector(p0), Vector(p1)
    L_ = (p1 - p0).length; d = (p1 - p0).normalized(); nrm = Vector(wdir_out).normalized()
    w = 0.2
    n = int(L_ / w)
    obs = []
    for i in range(n):
        u = (i + 0.5) * L_ / n
        base = p0 + d * u
        top = top_fn(base)
        segs = [(z0, top)]
        for (u0, u1, zb, zt_fn) in holes:
            if u0 < u < u1:
                zt = zt_fn(u)
                segs = [(z0, zb)] + ([(zt, top)] if zt < top - 0.02 else [])
        bm = bmesh.new()
        for za, zb_ in segs:
            if zb_ - za > 0.02:
                obox(bm, (base.x, base.y, (za + zb_) / 2), (L_ / n - 0.012, 0.05, zb_ - za),
                     ax=d, ay=nrm, az=(0, 0, 1), bev=0.008)
        if len(bm.verts):
            ob = bm_obj(f"{name}{i}", bm, G("wallw"), origin=(base.x, base.y, z0))
            obs.append(ob)
        else:
            bm.free()
    for i, ob in enumerate(obs):
        pop(ob, window(f0, f1, i, len(obs)), "rise")
    stat("wall_planks", len(obs))
    return obs


def build_cabin():
    t0 = T["cabin"]
    cx0, cx1, cy0, cy1 = CAB
    xc = (cx0 + cx1) / 2; hw = (cx1 - cx0) / 2
    zw = DZ + WALL_H; zr = zw + RIDGE_H

    def gable_top(p):
        return zw + RIDGE_H * max(0.0, 1 - abs(p.x - xc) / hw)

    flat = lambda p: zw
    # 前牆（山牆面，朝 -Y）：拱窗
    wx0, ww, wz, wh = -1.25, 1.0, DZ + 0.85, 0.75
    u0 = wx0 - cx0
    arch_top = lambda u: wz + wh + math.sqrt(max(0.0, (ww / 2 + 0.07) ** 2 - (u - (u0 + ww / 2)) ** 2)) + 0.04
    plank_wall("front", (cx0, cy0, 0), (cx1, cy0, 0), DZ, gable_top, [(u0 - 0.07, u0 + ww + 0.07, wz - 0.02, arch_top)],
               t0 + 4, t0 + 40, (0, -1, 0))
    plank_wall("back", (cx1, cy1, 0), (cx0, cy1, 0), DZ, gable_top, [], t0 + 8, t0 + 44, (0, 1, 0))
    # 右牆（朝陽台）：門＋小窗
    dy0, dy1 = -2.05, -1.25
    rw_y0, rw_ww = -0.85, 0.8
    plank_wall("right", (cx1, cy0, 0), (cx1, cy1, 0), DZ, flat,
               [(dy0 - cy0 - 0.06, dy1 - cy0 + 0.06, DZ, lambda u: DZ + 1.95),
                (rw_y0 - cy0 - 0.07, rw_y0 + rw_ww - cy0 + 0.07, DZ + 1.0 - 0.02,
                 lambda u: DZ + 1.0 + 0.6 + math.sqrt(max(0.0, (0.47) ** 2 - (u - (rw_y0 + 0.4 - cy0)) ** 2)) + 0.04)],
               t0 + 12, t0 + 48, (1, 0, 0))
    lw_y0 = -1.7
    plank_wall("left", (cx0, cy1, 0), (cx0, cy0, 0), DZ, flat,
               [(cy1 - lw_y0 - 0.8 - 0.07, cy1 - lw_y0 + 0.07, DZ + 1.0 - 0.02,
                 lambda u: DZ + 1.6 + math.sqrt(max(0.0, 0.47 ** 2 - (u - (cy1 - lw_y0 - 0.4)) ** 2)) + 0.04)],
               t0 + 16, t0 + 52, (-1, 0, 0))
    # 角柱、腰帶飾板
    bm = bmesh.new()
    for x in (cx0, cx1):
        for y in (cy0, cy1):
            box(bm, (x, y, DZ + WALL_H / 2), (0.14, 0.14, WALL_H), bev=0.015)
    for (a, b) in (((cx0, cy0), (cx1, cy0)), ((cx1, cy0), (cx1, cy1)), ((cx0, cy0), (cx0, cy1)), ((cx0, cy1), (cx1, cy1))):
        a, b = Vector((*a, 0)), Vector((*b, 0)); d = (b - a); n_ = Vector((-d.y, d.x, 0)).normalized()
        mid = (a + b) / 2
        for z in (DZ + 0.06, zw - 0.05):
            obox(bm, (mid.x, mid.y, z), (d.length + 0.12, 0.08, 0.1), ax=d, ay=n_, az=(0, 0, 1), bev=0.01)
    pop(bm_obj("cabin_trim", bm, G("trim"), origin=(xc, (cy0 + cy1) / 2, DZ)), t0 + 56)
    # 窗：門窗框在牆後彈出（窗的亮燈門檻 thr 決定入夜後亮的順序）
    arch_window("win_front", (wx0 + ww / 2, cy0 - 0.03, wz), (0, -1, 0), ww, wh, t0 + 60, 0.12)
    arch_window("win_right", (cx1 + 0.03, rw_y0 + rw_ww / 2, DZ + 1.0), (1, 0, 0), rw_ww, 0.6, t0 + 66, 0.45)
    arch_window("win_left", (cx0 - 0.03, lw_y0 + 0.4, DZ + 1.0), (-1, 0, 0), 0.8, 0.6, t0 + 70, 0.7)
    # 門：三片直板＋橫擋＋門把；門上小燈
    bm = bmesh.new()
    for k in range(3):
        y = dy0 + (k + 0.5) * (dy1 - dy0) / 3
        obox(bm, (cx1 + 0.05, y, DZ + 0.95), (0.05, (dy1 - dy0) / 3 - 0.01, 1.9), bev=0.008)
    for z in (DZ + 0.4, DZ + 1.5):
        box(bm, (cx1 + 0.09, (dy0 + dy1) / 2, z), (0.03, dy1 - dy0 - 0.06, 0.1))
    door = bm_obj("door", bm, G("door"), origin=(cx1, dy0, DZ))
    bm = bmesh.new()
    ico(bm, (cx1 + 0.12, dy0 + 0.12, DZ + 1.0), 0.035, sub=1)
    for s in (-1, 1):
        box(bm, (cx1 + 0.1, (dy0 + dy1) / 2 + s * 0.3, DZ + 0.4), (0.02, 0.18, 0.04))
        box(bm, (cx1 + 0.1, (dy0 + dy1) / 2 + s * 0.3, DZ + 1.5), (0.02, 0.18, 0.04))
    knob = bm_obj("door_iron", bm, G("iron"), origin=(cx1, dy0, DZ))
    bm = bmesh.new()
    for s in (-1, 1):
        box(bm, (cx1 + 0.06, (dy0 + dy1) / 2 + s * ((dy1 - dy0) / 2 + 0.05), DZ + 1.0), (0.08, 0.08, 2.0), bev=0.01)
    box(bm, (cx1 + 0.06, (dy0 + dy1) / 2, DZ + 2.02), (0.1, dy1 - dy0 + 0.2, 0.1), bev=0.01)
    dframe = bm_obj("door_frame", bm, G("trim"), origin=(cx1, dy0, DZ))
    pop(dframe, t0 + 62); pop(door, t0 + 66); pop(knob, t0 + 70)
    # 屋頂：脊沿 Y，兩坡；屋瓦一排排從屋簷往上
    ov, ovy = 0.4, 0.35
    ridge = Vector((xc, 0, zr + 0.06))
    rows = 9
    for s in (-1, 1):
        eave = Vector((xc + s * (hw + ov), 0, zw - ov * RIDGE_H / hw + 0.06))
        dvec = (eave - ridge); slen = dvec.length; dn = dvec.normalized()
        nrm = Vector((s * RIDGE_H / hw, 0, 1)).normalized()
        ax = Vector((0, 1, 0))
        for k in range(rows):
            u = slen * (1 - (k + 0.5) / rows)
            bm = bmesh.new()
            y = cy0 - ovy + (0.08 if k % 2 else 0.0)
            while y < cy1 + ovy - 0.05:
                wsh = random.uniform(0.24, 0.32)
                c = ridge + dn * u + nrm * (0.03 + 0.012 * (k % 2)) + Vector((0, y + wsh / 2, 0))
                obox(bm, c, (wsh - 0.02, slen / rows * 1.35, 0.035), ax=ax, ay=dn, az=nrm, bev=0.006)
                y += wsh
            ob = bm_obj(f"shingles{'LR'[s > 0]}{k}", bm, G("roof"), origin=tuple(ridge + dn * u))
            pop(ob, t0 + 80 + k * 6 + (0 if s < 0 else 3), "drop", h=1.0)
        stat("shingle_rows", rows)
        # 屋頂底板（擋住縫隙）
        bm = bmesh.new()
        obox(bm, ridge + dn * (slen / 2) - nrm * 0.0, (cy1 - cy0 + 2 * ovy, slen, 0.04), ax=ax, ay=dn, az=nrm)
        pop(bm_obj(f"roofdeck{s}", bm, G("trim"), origin=tuple(ridge + dn * (slen / 2))), t0 + 76)
    # 屋脊、山牆封簷板
    bm = bmesh.new()
    cyl(bm, (xc, (cy0 + cy1) / 2, zr + 0.12), 0.09, 0.09, cy1 - cy0 + 2 * ovy + 0.06, seg=10, axis="Y")
    for yy in (cy0 - ovy - 0.02, cy1 + ovy + 0.02):
        for s in (-1, 1):
            a = Vector((xc, yy, zr + 0.06)); b = Vector((xc + s * (hw + ov), yy, zw - ov * RIDGE_H / hw + 0.04))
            d = b - a
            obox(bm, (a + b) / 2, (d.length + 0.1, 0.06, 0.2), ax=d, ay=(0, 1, 0), az=Vector((-d.z, 0, d.x)) * s, bev=0.01)
    pop(bm_obj("ridge_fascia", bm, G("trim"), origin=(xc, cy0, zr)), t0 + 138)
    stat("ridge_z", round(zr, 2))
    # 欄杆：陽台與甲板邊（左邊留吊橋入口）
    x0, x1, y0, y1 = DECK
    runs = [((cx1 + 0.1, y0 + 0.06), (x1 - 0.06, y0 + 0.06)), ((x1 - 0.06, y0 + 0.06), (x1 - 0.06, y1 - 0.06)),
            ((x1 - 0.06, y1 - 0.06), (x0 + 0.06, y1 - 0.06)), ((x0 + 0.06, y1 - 0.06), (x0 + 0.06, -0.55)),
            ((x0 + 0.06, -1.55), (x0 + 0.06, y0 + 0.06)), ((x0 + 0.06, y0 + 0.06), (cx0 - 0.1, y0 + 0.06))]
    posts = []
    RAIL = []
    for ri, (a, b) in enumerate(runs):
        a, b = Vector((*a, DZ)), Vector((*b, DZ)); d = b - a; L_ = d.length
        n = max(2, int(L_ / 0.5) + 1)
        for k in range(n):
            p = a.lerp(b, k / (n - 1))
            bm = bmesh.new(); box(bm, (p.x, p.y, DZ + 0.5), (0.08, 0.08, 1.0), bev=0.012)
            box(bm, (p.x, p.y, DZ + 1.03), (0.11, 0.11, 0.05), bev=0.01)
            posts.append(bm_obj(f"post{ri}_{k}", bm, G("trim"), origin=(p.x, p.y, DZ)))
        bm = bmesh.new()
        nd = Vector((-d.y, d.x, 0)).normalized()
        for z, hh in ((DZ + 0.98, 0.07), (DZ + 0.5, 0.05)):
            obox(bm, ((a + b) / 2).to_2d().to_3d() + Vector((0, 0, z)), (L_ + 0.08, 0.09, hh), ax=d, ay=nd, az=(0, 0, 1), bev=0.01)
        RAIL.append((a + Vector((0, 0, 1.02)), b + Vector((0, 0, 1.02))))
        rail = bm_obj(f"rail{ri}", bm, G("deck"), origin=tuple(a))
        pop(rail, t0 + 150 + ri * 2)
    for i, o in enumerate(posts):
        pop(o, window(t0 + 100, t0 + 148, i, len(posts)), "rise")
    stat("rail_posts", len(posts))
    return RAIL, (xc, hw, zw, zr, ov, ovy)


# ============================================================
# 4 細節：梯子、吊橋、鞦韆、燈籠、串燈、木桶、鳥屋、石頭
# ============================================================
def lantern(name, p, f, thr, hang=0.0, post=False):
    """p＝燈籠中心。hang>0 時掛在支架下方（會擺動，原點在掛點）。"""
    p = Vector(p)
    top = p + Vector((0, 0, 0.18 + hang))
    bm = bmesh.new()
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(bm, (p.x + sx * 0.085, p.y + sy * 0.085, p.z), (0.02, 0.02, 0.26))
    cyl(bm, (p.x, p.y, p.z + 0.16), 0.15, 0.02, 0.1, seg=4)
    cyl(bm, (p.x, p.y, p.z - 0.14), 0.12, 0.12, 0.03, seg=4)
    if hang:
        seg(bm, (p.x, p.y, p.z + 0.2), top, 0.008, n=5)
    torus(bm, (p.x, p.y, p.z + 0.23), 0.035, 0.008, axis="X", seg_=10, rseg=4)
    vs = []
    vs += box(bm, (p.x, p.y, p.z), (0.15, 0.15, 0.22), mi=1)
    origin = tuple(top) if hang else tuple(p)
    ob = bm_obj(name, bm, [G("iron"), G("langlass")], origin=origin)
    ob.color = (thr, thr, thr, 1)
    pop(ob, f, "drop" if not hang else "grow", h=1.0)
    LIGHTS.append((tuple(p + Vector((0, -0.15, 0))), hexc("#ffa850"), 30, thr, "lantern"))
    return ob


def sway(ob, f0, f1, amp, period, axis=0, ramp=60, phase=0.0, step=6):
    for f in range(int(f0), int(f1) + 1, step):
        a = amp * min(1.0, (f - f0) / ramp) * math.sin(2 * math.pi * (f - f0) / period + phase)
        ob.rotation_euler[axis] = a
        ob.keyframe_insert("rotation_euler", index=axis, frame=f)


def build_details(gen2, RAIL, roofinfo):
    t0 = T["details"]
    xc, hw, zw, zr, ov, ovy = roofinfo
    # 梯子：樹幹正前方，從地面到甲板下的活板門
    bot, topz = 0.0, DZ - 0.3
    yb = -(trunk_r(0.2, -math.pi / 2) + 0.35)
    yt = -(trunk_r(topz, -math.pi / 2) + 0.18)
    bm = bmesh.new()
    for s in (-1, 1):
        seg(bm, (s * 0.27, yb, bot - 0.05), (s * 0.27, yt, topz + 0.32), 0.045, n=8)
    rails = bm_obj("ladder_rails", bm, G("beam"), origin=(0, yb, 0))
    pop(rails, t0 + 4, "rise")
    nr = 12
    for k in range(nr):
        z = 0.35 + k * (topz - 0.35) / (nr - 1)
        y = yb + (yt - yb) * (z / (topz + 0.3))
        bm = bmesh.new(); cyl(bm, (0, y, z), 0.032, 0.032, 0.66, seg=8, axis="X")
        for s in (-1, 1):
            cyl(bm, (s * 0.27, y - 0.04, z), 0.012, 0.012, 0.03, seg=6, axis="Y", mi=1)
        pop(bm_obj(f"rung{k}", bm, [G("beam"), G("iron")], origin=(0, y, z)), t0 + 14 + k * 3)
    stat("ladder_rungs", nr)
    # 吊橋：甲板左側 → 遠端木樁平台
    A = Vector((DECK[0] - 0.02, -1.05, DZ - 0.02)); B = Vector((-11.0, 1.4, DZ - 0.25))
    d = (B - A); dh = Vector((d.x, d.y, 0)).normalized(); perp = Vector((-dh.y, dh.x, 0))
    sag = 0.55
    base = catenary(A, B, sag, n=60)
    hand = [catenary(A + perp * s * 0.5 + Vector((0, 0, 0.95)), B + perp * s * 0.5 + Vector((0, 0, 0.95)), sag * 0.75, n=40)
            for s in (-1, 1)]
    low = [catenary(A + perp * s * 0.45, B + perp * s * 0.45, sag, n=40) for s in (-1, 1)]
    for i, pts in enumerate(hand + low):
        wire(f"bridge_rope{i}", pts, 0.022, G("rope"), t0 + 30 + i * 4, 40)
    nplank = 30
    for k in range(nplank):
        t = (k + 0.5) / nplank
        p = Vector(base[int(t * 59)]); p2 = Vector(base[min(59, int(t * 59) + 1)])
        tang = (p2 - p).normalized()
        bm = bmesh.new()
        obox(bm, p + Vector((0, 0, -0.02)), (0.16, 0.95, 0.045), ax=tang, ay=perp, az=tang.cross(perp), bev=0.01)
        for s in (-1, 1):   # 吊索
            hp = Vector(hand[0 if s < 0 else 1][int(t * 39)])
            if k % 2 == 0:
                seg(bm, p + perp * s * 0.45, hp, 0.01, n=5, mi=1)
        ob = bm_obj(f"bridge_plank{k}", bm, [G("deck"), G("rope")], origin=tuple(p))
        ob.rotation_euler.z = random.uniform(-0.04, 0.04)
        pop(ob, t0 + 40 + k * 2.2, "drop", h=1.4)
    stat("bridge_planks", nplank)
    bm = bmesh.new()
    for s in (-1, 1):
        q = B + perp * s * 0.55
        cyl(bm, (q.x, q.y, q.z - 1.2), 0.11, 0.09, 3.6, seg=10)
    obox(bm, B + Vector((0, 0, -0.08)) - dh * 0.5, (1.4, 1.5, 0.1), ax=dh, ay=perp, az=(0, 0, 1), bev=0.02)
    cyl(bm, (B.x - dh.x * 0.6, B.y - dh.y * 0.6, B.z / 2 - 0.3), 0.55, 0.4, B.z - 0.2, seg=14)
    pop(bm_obj("bridge_far", bm, G("beam"), origin=(B.x, B.y, 0)), t0 + 26, "rise")
    lantern("lantern_bridge", B + perp * 0.55 + Vector((0, 0, 0.85)), t0 + 108, 0.35)
    # 鞦韆：掛在甲板前緣下方，會盪
    piv = Vector((-1.6, DECK[2] + 0.5, DZ - 0.46))
    bm = bmesh.new()
    seat_z = 1.0
    for s in (-1, 1):
        seg(bm, piv + Vector((s * 0.36, 0, 0)), (piv.x + s * 0.4, piv.y, seat_z + 0.05), 0.016, n=6, mi=1)
        torus(bm, (piv.x + s * 0.36, piv.y, piv.z + 0.02), 0.05, 0.012, axis="X", seg_=10, rseg=4, mi=2)
    box(bm, (piv.x, piv.y, seat_z), (0.95, 0.32, 0.05), bev=0.012)
    swing = bm_obj("swing", bm, [G("deck"), G("rope"), G("iron")], origin=tuple(piv))
    pop(swing, t0 + 70, "grow")
    sway(swing, t0 + 100, T["end"], 0.16, 82, axis=0, ramp=80)
    # 燈籠：小屋前角兩盞（掛著會晃）、地面燈柱一盞
    cx0, cx1, cy0, cy1 = CAB
    for i, (x, thr) in enumerate(((cx0 - 0.25, 0.2), (cx1 + 0.25, 0.55))):
        bm = bmesh.new()
        box(bm, (x * 0.5 + (cx0 if i == 0 else cx1) * 0.5, cy0 - 0.08, DZ + 2.0), (abs(x - (cx0 if i == 0 else cx1)) + 0.05, 0.05, 0.05))
        pop(bm_obj(f"bracket{i}", bm, G("iron"), origin=(x, cy0, DZ + 2.0)), t0 + 96 + i * 4)
        lo = lantern(f"lantern_cabin{i}", (x, cy0 - 0.08, DZ + 1.7), t0 + 100 + i * 4, thr, hang=0.12)
        sway(lo, t0 + 120, T["end"], 0.07, 64 + i * 9, axis=0 if i else 1, ramp=50, phase=i * 1.7)
    bm = bmesh.new(); box(bm, (1.7, -2.9, 0.65), (0.12, 0.12, 1.3), bev=0.015)
    pop(bm_obj("lamp_post", bm, G("beam"), origin=(1.7, -2.9, 0)), t0 + 100, "rise")
    lantern("lantern_post", (1.7, -2.9, 1.45), t0 + 110, 0.05)
    # 木桶、木箱、鳥屋
    def barrel(name, p, f):
        bm = bmesh.new()
        n_, h = 10, 0.8
        rings = []
        for k in range(n_ + 1):
            z = p[2] + h * k / n_
            r = 0.27 + 0.05 * math.sin(math.pi * k / n_)
            rings.append([bm.verts.new((p[0] + r * math.cos(a), p[1] + r * math.sin(a), z))
                          for a in (2 * math.pi * j / 18 for j in range(18))])
        for a_, b_ in zip(rings, rings[1:]):
            for j in range(18):
                bm.faces.new((a_[j], a_[(j + 1) % 18], b_[(j + 1) % 18], b_[j]))
        bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
        for z, r in ((0.12, 0.29), (0.4, 0.325), (0.68, 0.29)):
            torus(bm, (p[0], p[1], p[2] + z), r, 0.015, seg_=20, rseg=4, mi=1)
        ob = bm_obj(name, bm, [G("barrel"), G("iron")], smooth=True, origin=p)
        pop(ob, f, "drop")

    barrel("barrel0", (1.55, -1.25, 0.0), t0 + 112)
    barrel("barrel1", (2.15, -0.75, 0.0), t0 + 116)
    barrel("barrel2", (2.7, 0.9, DZ), t0 + 120)
    bm = bmesh.new(); box(bm, (2.25, -1.55, 0.22), (0.44, 0.44, 0.44), bev=0.02)
    for s in (-1, 1):
        obox(bm, (2.25, -1.78, 0.22), (0.6, 0.02, 0.06), ax=(1, s, 0), ay=(0, 0, 1), az=(0, -1, 0))
    pop(bm_obj("crate", bm, G("trim"), origin=(2.25, -1.55, 0)), t0 + 124, "drop")
    th = math.radians(-40); z = 2.7
    c = trunk_center(z); r = trunk_r(z, th) + 0.12
    hp = Vector((c.x + r * math.cos(th), c.y + r * math.sin(th), z))
    nrm = Vector((math.cos(th), math.sin(th), 0)); side = Vector((-nrm.y, nrm.x, 0))
    bm = bmesh.new()
    obox(bm, hp, (0.3, 0.26, 0.34), ax=side, ay=nrm, az=(0, 0, 1), bev=0.015)
    for s in (-1, 1):
        obox(bm, hp + side * s * 0.12 + Vector((0, 0, 0.24)), (0.27, 0.36, 0.03), ax=side * s + Vector((0, 0, 0.9)), ay=nrm,
             az=Vector((0, 0, 1)) - side * s * 0.9, mi=1)
    cyl(bm, tuple(hp + nrm * 0.135 + Vector((0, 0, 0.04))), 0.045, 0.045, 0.02, seg=10)
    seg(bm, hp + nrm * 0.13 - Vector((0, 0, 0.06)), hp + nrm * 0.22 - Vector((0, 0, 0.06)), 0.01, n=5, mi=1)
    pop(bm_obj("birdhouse", bm, [G("barrel"), G("roof")], origin=tuple(hp)), t0 + 128)
    # 石頭、踏腳石
    rocks = []
    for i in range(9):
        a = random.uniform(0, 2 * math.pi); d_ = random.uniform(2.2, 6.5)
        x, y = d_ * math.cos(a), d_ * math.sin(a)
        if -1.0 < x < 1.0 and y < 0:
            continue
        bm = bmesh.new(); s_ = random.uniform(0.25, 0.55)
        ico(bm, (x, y, s_ * 0.25), s_, sub=2, sz=(1.2, 1.0, 0.6), jit=0.18)
        rocks.append(bm_obj(f"rock{i}", bm, G("stone"), smooth=True, origin=(x, y, 0)))
    for k in range(7):
        y = -2.2 - k * 0.85; x = 0.25 * math.sin(k * 1.3) + 0.6
        bm = bmesh.new(); ico(bm, (x, y, 0.0), 0.28, sub=2, sz=(1.2, 1.0, 0.18), jit=0.12)
        rocks.append(bm_obj(f"step{k}", bm, G("stone"), smooth=True, origin=(x, y, 0)))
    for i, o in enumerate(rocks):
        pop(o, window(t0 + 126, t0 + 146, i, len(rocks)))
    stat("rocks", len(rocks))
    # 串燈：山牆封簷、陽台欄杆、吊橋扶手、樹冠裡垂下來
    strands = []
    fr = Vector((xc, CAB[2] - ovy - 0.08, zr + 0.0))
    for s in (-1, 1):
        e = Vector((xc + s * (hw + ov), CAB[2] - ovy - 0.08, zw - ov * RIDGE_H / hw - 0.05))
        strands.append(catenary(fr, e, 0.08, n=30))
    for (a, b) in RAIL[:3]:
        strands.append(catenary(a + Vector((0, 0, 0.04)), b + Vector((0, 0, 0.04)), 0.18, n=30))
    for h_ in hand:
        strands.append([Vector(p) + Vector((0, 0, -0.03)) for p in h_])
    canopy_pairs = []
    for pts, f0, dur in gen2[::2]:
        p0 = Vector(pts[2][0]); p1 = Vector(pts[-2][0])
        if p0.z > zr + 0.3:
            canopy_pairs.append((p0, p1))
    for (a, b) in canopy_pairs[:7]:
        strands.append(catenary(a, b, 0.5, n=20))
    pts_all, birth = [], []
    f_s = t0 + 118
    for si, pts in enumerate(strands):
        wire(f"string{si}", pts, 0.006, G("wire"), f_s + si * 2, 18)
        L_ = sum((Vector(pts[i + 1]) - Vector(pts[i])).length for i in range(len(pts) - 1))
        n = max(3, int(L_ / 0.32))
        for k in range(n):
            q = Vector(pts[int((k + 0.5) / n * (len(pts) - 1))])
            pts_all.append(tuple(q - Vector((0, 0, 0.045))))
            birth.append(f_s + si * 2 + 18 * (k / n))
    bm = bmesh.new(); ico(bm, (0, 0, 0), 0.045, sub=1, sz=(1, 1, 1.25)); cyl(bm, (0, 0, 0.055), 0.015, 0.015, 0.03, seg=6)
    bsrc, nf = src_mesh("bulb_src", bm, G("bulb"))
    scatter("string_bulbs", pts_all, birth, bsrc, nf, dur=6)
    stat("string_bulbs", len(pts_all))
    LIGHTS.append(((1.8, -3.6, DZ + 1.6), hexc("#ffc070"), 40, 0.5, "string"))


# ============================================================
# 5 樹葉與地面植物（GN 撒點）
# ============================================================
def leaf_cluster_bm(nleaf=9):
    bm = bmesh.new()
    for i in range(nleaf):
        L_ = random.uniform(0.28, 0.4); w = L_ * 0.45
        prof = [(0, 0, 0), (w * 0.8, L_ * 0.3, 0.01), (w * 0.6, L_ * 0.7, 0.0), (0, L_, -0.01), (-w * 0.6, L_ * 0.7, 0.0),
                (-w * 0.8, L_ * 0.3, 0.01)]
        vs = [bm.verts.new(p) for p in prof]
        mid = bm.verts.new((0, L_ * 0.45, 0.025))
        for k in range(6):
            bm.faces.new((vs[k], vs[(k + 1) % 6], mid))
        m_ = (Matrix.Translation((random.uniform(-0.15, 0.15), random.uniform(-0.15, 0.15), random.uniform(-0.1, 0.12)))
              @ Matrix.Rotation(random.uniform(0, 2 * math.pi), 4, "Z") @ Matrix.Rotation(random.uniform(-0.9, 0.5), 4, "X"))
        bmesh.ops.transform(bm, matrix=m_, verts=vs + [mid])
    return bm


def build_foliage(gen1, gen2, gen3, roofinfo):
    t0 = T["foliage"]
    xc, hw, zw, zr, ov, ovy = roofinfo
    pts, birth, sc_, rot = [], [], [], []
    hub = Vector((0, 0, 7.5))
    samples = []
    for lst, n, j, t_lo in ((gen3, 40, 0.75, 0.25), (gen2, 24, 0.9, 0.45), (gen1, 12, 1.0, 0.6)):
        for bp, f0, dur in lst:
            for _ in range(n):
                t = random.uniform(t_lo, 1.0)
                p = Vector(bp[min(len(bp) - 1, int(t * (len(bp) - 1)))][0])
                p += Vector((random.gauss(0, j), random.gauss(0, j), random.gauss(0, j * 0.7) + 0.15))
                samples.append(p)
    for _ in range(1300):   # 樹冠外殼補滿（橢球殼）
        u = Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized() * random.uniform(0.6, 1.0)
        samples.append(Vector((u.x * 6.8, u.y * 5.6, 11.2 + u.z * 3.6)))
    for p in samples:
        # 讓開小屋與吊橋（前方低處不擋）
        if p.z < zr + 0.5 and DECK[0] - 1 < p.x < DECK[1] + 1 and DECK[2] - 1.5 < p.y < DECK[3] + 1:
            continue
        if p.z < 6.8:
            continue
        pts.append(tuple(p))
    dmax = max((Vector(p) - hub).length for p in pts)
    for p in pts:
        d = (Vector(p) - hub).length / dmax
        birth.append(t0 + 8 + 105 * d + random.uniform(-6, 6))
        sc_.append(random.uniform(1.0, 1.6))
        rot.append((random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5), random.uniform(0, 6.28)))
    lsrc, nf = src_mesh("leaf_src", leaf_cluster_bm(9), G("leaf"))
    scatter("leaf_clusters", pts, birth, lsrc, nf, scale=sc_, rot=rot, dur=12, sway=0.32, sway_speed=0.55, sway_scale=0.16)
    stat("leaf_clusters", len(pts)); stat("leaves", len(pts) * 9)
    # 草叢
    bm = bmesh.new()
    for i in range(7):
        a = random.uniform(0, 2 * math.pi); h = random.uniform(0.18, 0.36); w = 0.025
        lean = Vector((math.cos(a), math.sin(a), 0)) * random.uniform(0.04, 0.12)
        o = Vector((random.uniform(-0.06, 0.06), random.uniform(-0.06, 0.06), 0))
        side = Vector((-math.sin(a), math.cos(a), 0)) * w
        v = [bm.verts.new(o - side), bm.verts.new(o + side), bm.verts.new(o + lean * 0.5 + side * 0.6 + Vector((0, 0, h * 0.55))),
             bm.verts.new(o + lean + Vector((0, 0, h))), bm.verts.new(o + lean * 0.5 - side * 0.6 + Vector((0, 0, h * 0.55)))]
        bm.faces.new((v[0], v[1], v[2], v[4])); bm.faces.new((v[4], v[2], v[3]))
    gsrc, nfg = src_mesh("grass_src", bm, G("blade"))
    gp, gb, gs, gr = [], [], [], []
    for i in range(5200):
        r = 1.2 + 11 * math.sqrt(random.random()); a = random.uniform(0, 2 * math.pi)
        x, y = r * math.cos(a), r * math.sin(a) - 2.5
        if abs(x - 0.6) < 0.35 and -8.5 < y < -2.0:   # 踏腳石步道
            continue
        gp.append((x, y, 0)); gb.append(t0 + 4 + 40 * (r / 12) + random.uniform(0, 8))
        gs.append(random.uniform(0.8, 1.7)); gr.append((0, 0, random.uniform(0, 6.28)))
    scatter("grass_tufts", gp, gb, gsrc, nfg, scale=gs, rot=gr, dur=8, sway=0.12, sway_speed=0.7, sway_scale=0.4)
    stat("grass_tufts", len(gp))
    # 灌木
    bm = bmesh.new()
    for k in range(6):
        ico(bm, (random.uniform(-0.35, 0.35), random.uniform(-0.35, 0.35), random.uniform(0.2, 0.45)), random.uniform(0.28, 0.42),
            sub=2, jit=0.12)
    bsrc, nfb = src_mesh("bush_src", bm, G("bush"))
    bp_, bb, bs, br = [], [], [], []
    for i in range(26):
        r = random.uniform(3.0, 13); a = random.uniform(0, 2 * math.pi)
        x, y = r * math.cos(a), r * math.sin(a)
        if -2.5 < x < 3.0 and -9 < y < -1.5:
            continue
        bp_.append((x, y, 0)); bb.append(t0 + 20 + random.uniform(0, 50)); bs.append(random.uniform(0.8, 1.6))
        br.append((0, 0, random.uniform(0, 6.28)))
    scatter("bushes", bp_, bb, bsrc, nfb, scale=bs, rot=br, dur=10, sway=0.04)
    stat("bushes", len(bp_))
    # 背景樹（簡化）與遠山
    trees = []
    for i, (x, y, s) in enumerate(((-8, 9, 1.0), (-13, 16, 1.3), (9, 8, 1.1), (14, 15, 1.4), (-5, 22, 1.2), (6, 24, 1.3),
                                   (-17, 6, 1.1), (18, 5, 1.0), (0, 32, 1.6), (-11, 28, 1.4), (12, 30, 1.5))):
        bm = bmesh.new()
        cyl(bm, (x, y, 1.6 * s), 0.25 * s, 0.18 * s, 3.2 * s, seg=10)
        trunk = bm_obj(f"bgtrunk{i}", bm, G("bgtrunk"), origin=(x, y, 0))
        bm = bmesh.new()
        for k in range(7):
            ico(bm, (x + random.uniform(-1.3, 1.3) * s, y + random.uniform(-1, 1) * s, (3.6 + random.uniform(-0.4, 1.6)) * s),
                random.uniform(1.0, 1.6) * s, sub=2, jit=0.15)
        crown = bm_obj(f"bgcrown{i}", bm, G("bgleaf"), smooth=True, origin=(x, y, 3.5 * s))
        f = t0 + 30 + i * 6
        pop(trunk, f, "rise"); pop(crown, f + 6)
        trees.append(trunk)
    bm = bmesh.new()
    for x, y, r, h in ((-40, 90, 45, 16), (10, 110, 55, 22), (55, 95, 40, 14), (-80, 120, 50, 20)):
        ico(bm, (x, y, -2), r, sub=3, sz=(1, 0.5, h / r))
    pop(bm_obj("hills", bm, G("hill"), smooth=True, origin=(0, 100, 0)), t0 + 20, "rise")
    stat("bg_trees", len(trees))


def build_ground():
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=140)
    g = bm_obj("ground", bm, G("grass"), origin=(0, 0, 0))
    pop(g, T["tree"])


def build_fireflies():
    pts, birth = [], []
    for i in range(170):
        if i < 140:
            p = (random.uniform(-8, 8), random.uniform(-9, 6), random.uniform(0.3, 3.6))
        else:
            p = (random.uniform(-6, 6), random.uniform(-5, 5), random.uniform(5.0, 11.0))
        pts.append(p); birth.append(T["dusk"] + 60 + random.uniform(0, 80))
    bm = bmesh.new(); ico(bm, (0, 0, 0), 0.024, sub=1)
    fsrc, nf = src_mesh("firefly_src", bm, G("firefly"))
    scatter("fireflies", pts, birth, fsrc, nf, dur=10, drift=1.8, drift_speed=0.12, blink=True)
    stat("fireflies", len(pts))


# ---------- 建場景 ----------
build_ground()
G1, G2, G3 = build_tree()
build_platform()
RAIL, ROOF = build_cabin()
build_details(G2, RAIL, ROOF)
build_foliage(G1, G2, G3, ROOF)
build_fireflies()

# ---------- 天空與燈光 ----------
world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
mr = WN.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -0.05; mr.inputs["From Max"].default_value = 0.6
WL.new(sp.outputs["Z"], mr.inputs["Value"])
day = WN.new("ShaderNodeValToRGB"); e = day.color_ramp.elements
e[0].color = (*hexc("#dfe8ee"), 1); e[1].color = (*hexc("#6f9fd0"), 1)
dusk = WN.new("ShaderNodeValToRGB"); e = dusk.color_ramp.elements
e[0].position, e[0].color = 0.0, (*hexc("#ffbf94"), 1)
e[1].position, e[1].color = 1.0, (*hexc("#6466ac"), 1)
for p_, c_ in ((0.2, "#f7a0b2"), (0.45, "#c8a0d4"), (0.75, "#7e7cbc")):
    el = e.new(p_); el.color = (*hexc(c_), 1)
WL.new(mr.outputs["Result"], day.inputs["Fac"]); WL.new(mr.outputs["Result"], dusk.inputs["Fac"])
mix = WN.new("ShaderNodeMix"); mix.data_type = "RGBA"
WL.new(day.outputs["Color"], mix.inputs["A"]); WL.new(dusk.outputs["Color"], mix.inputs["B"])
WL.new(mix.outputs["Result"], bg.inputs["Color"])
fac = mix.inputs["Factor"]
for f, v in ((1, 0.0), (T["dusk"], 0.0), (T["dusk"] + 110, 1.0)):
    fac.default_value = v; fac.keyframe_insert("default_value", frame=f)
for f, v in ((1, 0.9), (T["dusk"], 0.9), (T["dusk"] + 110, 0.85)):
    bg.inputs["Strength"].default_value = v; bg.inputs["Strength"].keyframe_insert("default_value", frame=f)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(3)
for f, en, col, d in ((1, 2.8, (1, 0.97, 0.92), (0.45, 0.6, -0.7)), (T["dusk"], 2.8, (1, 0.97, 0.92), (0.45, 0.6, -0.7)),
                      (T["dusk"] + 90, 2.0, (1.0, 0.5, 0.28), (-0.55, 0.8, -0.2)),
                      (T["dusk"] + 150, 1.1, (1.0, 0.42, 0.3), (-0.6, 0.78, -0.12))):
    sun.data.energy = en; sun.data.keyframe_insert("energy", frame=f)
    sun.data.color = col; sun.data.keyframe_insert("color", frame=f)
    sun.rotation_euler = Vector(d).to_track_quat("-Z", "Y").to_euler(); sun.keyframe_insert("rotation_euler", frame=f)
fill = bpy.data.objects.new("sky_fill", bpy.data.lights.new("sky_fill", "SUN")); sc.collection.objects.link(fill)
fill.data.color = (0.62, 0.6, 1.0); fill.rotation_euler = Vector((0.3, 0.6, -0.8)).to_track_quat("-Z", "Y").to_euler()
try:
    fill.data.use_shadow = False
except Exception:
    pass
for f, en in ((1, 0.0), (T["dusk"] + 40, 0.0), (T["dusk"] + 140, 1.0)):
    fill.data.energy = en; fill.data.keyframe_insert("energy", frame=f)

for i, (p, col, en, thr, kind) in enumerate(LIGHTS):
    ld = bpy.data.lights.new(f"L_{kind}{i}", "POINT"); ld.color = col; ld.shadow_soft_size = 0.2
    try:
        ld.use_shadow = kind == "window"
    except Exception:
        pass
    lo = bpy.data.objects.new(f"L_{kind}{i}", ld); lo.location = p; sc.collection.objects.link(lo)
    on = night_on_frame(thr)
    ld.energy = 0.0; ld.keyframe_insert("energy", frame=on)
    ld.energy = en; ld.keyframe_insert("energy", frame=on + 10)
stat("lights", len(LIGHTS))

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 28)
cam.data.clip_end = 400
cam.data.dof.use_dof = P.get("dof", True)
for f_, v_ in ((1, 64.0), (T["final"], 64.0), (T["final"] + 60, 6.0)):
    cam.data.dof.aperture_fstop = v_; cam.data.keyframe_insert("dof.aperture_fstop", frame=f_)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
cam.data.dof.focus_object = tgt
sc.camera = cam
shots = [
    (1, (1.2, -11.5, 2.0), (0, 0, 3.6)),
    (150, (2.6, -15.5, 5.0), (0, 0, 7.0)),
    (T["platform"] + 25, (5.2, -10.5, 8.8), (0.2, -0.6, 4.3)),
    (T["platform"] + 130, (3.8, -10.0, 9.2), (0.0, -0.6, 4.6)),
    (T["cabin"] + 30, (-3.2, -9.6, 7.6), (-0.4, -1.0, 6.0)),
    (T["cabin"] + 140, (-0.8, -10.4, 8.0), (-0.4, -1.0, 6.3)),
    (T["details"] + 22, (2.6, -7.2, 2.6), (0.2, -1.3, 2.5)),
    (T["details"] + 75, (-2.0, -8.6, 3.6), (-2.2, -1.2, 3.4)),
    (T["details"] + 132, (-5.8, -9.4, 6.2), (-4.2, -0.4, 4.6)),
    (T["foliage"] + 45, (-1.0, -17.0, 7.0), (0, 0, 8.4)),
    (T["foliage"] + 135, (1.2, -19.0, 8.0), (0, 0, 8.8)),
    (T["mat"] + 30, (-2.2, -13.5, 2.4), (0, 0, 2.8)),
    (T["mat"] + 95, (-2.4, -15.0, 8.4), (0, 0, 9.2)),
    (T["dusk"] + 30, (-2.6, -8.4, 3.6), (-0.5, -1.0, 5.8)),
    (T["final"] - 10, (-1.6, -7.3, 2.9), (-0.5, -1.0, 5.8)),
]
for f, loc, t in shots:
    cam.location = loc; cam.keyframe_insert("location", frame=f)
    tgt.location = t; tgt.keyframe_insert("location", frame=f)
# 成品：升鏡＋環繞（從低角度繞到右前方、拉遠拉高，看到整棵樹）
a0 = math.atan2(-1.6, 7.3); a1 = math.radians(P.get("orbit_end_deg", 30))
d0, d1 = math.hypot(1.6, 7.3), P.get("final_dist", 14.2)
h0, h1 = 2.9, P.get("final_h", 4.0)
tz1 = P.get("final_tz", 7.7)
for f in range(T["final"] + 10, T["end"] + 1, 10):
    u = (f - (T["final"] - 10)) / (T["end"] + 40 - (T["final"] - 10))
    u = u * u * (3 - 2 * u)
    a = a0 + (a1 - a0) * u; dd = d0 + (d1 - d0) * u; hh = h0 + (h1 - h0) * u
    cam.location = (dd * math.sin(a), -dd * math.cos(a), hh); cam.keyframe_insert("location", frame=f)
    tgt.location = (-0.5 + 0.5 * u, -1.0 + 1.0 * u, 5.8 + (tz1 - 5.8) * u); tgt.keyframe_insert("location", frame=f)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", False)),
                  ("shadow_resolution_scale", 1.0)):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.0), ("Strength", 0.5), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "night": [N0, N1]}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "treehouse.blend"))
r.image_settings.file_format = "PNG"
import time as _t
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
        t_ = _t.time()
        sc.frame_set(fr)
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(_t.time() - t_, 2))
print("DONE")
