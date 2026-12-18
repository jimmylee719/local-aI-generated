"""暴風雨燈塔：全程式生成、一層一層「長出來」的 Blender 場景（逐層搭建短片用）。
沿用 world_cat_street.py 的做法（mat()+WIPE_T 黏土掃過、pop() 彈出、bmesh 合併、相機＋target、EEVEE+AgX+Bloom），
8 層：1 懸崖 → 2 塔身 → 3 細節 → 4 材質 → 5 海（Ocean 修改器長出來）→ 6 暴風（烏雲、雨、浪變大、浪花、閃電）
→ 7 點燈（燈罩亮起、光束開始旋轉）→ 8 成品（慢推＋大浪拍岩＋光束掃過鏡頭上方）。
海浪（Ocean 修改器 time/wave_scale）、浪花、泡沫、雨絲都是逐格計算，每一格都在動。
用法：Blender -b --factory-startup -noaudio -P world_storm_lighthouse.py -- params.json outdir
params: w h samples pct frames[f0,f1] step anim preview_frames frame save_blend raytrace lens exposure bloom resume ocean_res
"""
import bpy, bmesh, math, random, json, sys, os
from mathutils import Vector, Matrix, noise

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(21)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
F0, F1 = P.get("frames", [1, 1260])
sc.frame_start, sc.frame_end = F0, F1

# 時間軸（格）：每一層開始的格數
T = {"cliff": 1, "tower": 130, "detail": 280, "mat": 430, "sea": 560, "storm": 690, "light": 860, "final": 1000,
     "end": 1260}
T.update(P.get("timeline", {}))
HIT = T.get("hit", 1218)          # 成品層的大浪拍岩（格）
FLASHES = [T["storm"] + 95, T["storm"] + 140, T["light"] + 95, 1168]   # 閃電
TOP = 4.0                          # 懸崖頂面高度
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


def _fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except AttributeError:
        return [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]


def linear_keys(idb, path_has=""):
    for fc in _fcurves(idb):
        if path_has in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


# ---------- 全域控制值 ----------
def value_group(name):
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
    v = ng.nodes.new("ShaderNodeValue")
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(v.outputs[0], out.inputs[0])
    return ng, v


G_WIPE, V_WIPE = value_group("WIPE_T")      # 材質從下往上刷：z < 值 的地方換成真材質
G_LIGHT, V_LIGHT = value_group("LIGHT")     # 燈塔燈：0 熄 → 1 亮（含點火閃爍）
G_TIME, V_TIME = value_group("TIME")        # 秒（線性），給材質裡的流動泡沫用


def key_value(v, pairs):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


key_value(V_WIPE, [(1, -3.0), (T["mat"], -3.0), (T["sea"] - 25, 21.0)])
LT = T["light"]
key_value(V_LIGHT, [(1, 0), (LT + 18, 0), (LT + 22, 0.55), (LT + 26, 0.05), (LT + 31, 0.8), (LT + 35, 0.15),
                    (LT + 44, 1.0)])
key_value(V_TIME, [(0, 0.0), (1260, 52.5)])
linear_keys(G_TIME)

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def math_node(nt, op, a=None, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, x in enumerate((a, b)):
        if x is None:
            continue
        if isinstance(x, (int, float)):
            n.inputs[i].default_value = x
        else:
            nt.links.new(x, n.inputs[i])
    return n.outputs[0]


def mat(name, col, rough=0.6, metal=0.0, emis=None, ek=0.0, tex=None, alpha=None, wipe=True, light=False):
    """真材質＋黏土材質混合：WIPE_T 決定顯示哪一個（由下往上刷）。light=True 時發光乘燈塔燈值。"""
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
    col_sock = real.inputs["Base Color"]
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    if tex == "rock":
        # 岩石：大塊色差 + Voronoi 裂縫 + 下半部濕暗
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.9; nz.inputs["Detail"].default_value = 6
        L.new(geo.outputs["Position"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.35, (*[c * 0.62 for c in col], 1)
        e[1].position, e[1].color = 0.68, (*col, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"])
        vo = N.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"; vo.inputs["Scale"].default_value = 0.55
        L.new(geo.outputs["Position"], vo.inputs["Vector"])
        crack = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", vo.outputs["Distance"], 0.012), 40.0, clamp=True)
        wet = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", 1.8, sep.outputs["Z"]), 0.6, clamp=True)
        dark = math_node(nt, "MULTIPLY", crack, math_node(nt, "SUBTRACT", 1.0, math_node(nt, "MULTIPLY", wet, 0.45)))
        mc = N.new("ShaderNodeMix"); mc.data_type = "RGBA"; mc.blend_type = "MULTIPLY"
        mc.inputs["Factor"].default_value = 1.0
        L.new(cr.outputs["Color"], mc.inputs["A"])
        cc = N.new("ShaderNodeCombineXYZ")
        dk = math_node(nt, "ADD", math_node(nt, "MULTIPLY", dark, 0.75), 0.25)
        for s_ in ("X", "Y", "Z"):
            L.new(dk, cc.inputs[s_])
        L.new(cc.outputs[0], mc.inputs["B"]); L.new(mc.outputs["Result"], col_sock)
        L.new(math_node(nt, "SUBTRACT", rough, math_node(nt, "MULTIPLY", wet, 0.55)), real.inputs["Roughness"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.35
        hh = math_node(nt, "ADD", nz.outputs["Fac"], math_node(nt, "MULTIPLY", crack, 0.6))
        L.new(hh, bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "stripes":
        # 紅白條紋：物件座標 z 每 2.1 m 換一次
        tc = N.new("ShaderNodeTexCoord"); so = N.new("ShaderNodeSeparateXYZ")
        L.new(tc.outputs["Object"], so.inputs[0])
        band = math_node(nt, "FLOORED_MODULO", math_node(nt, "FLOOR", math_node(nt, "DIVIDE", so.outputs["Z"], 2.1)), 2.0)
        mc = N.new("ShaderNodeMix"); mc.data_type = "RGBA"
        L.new(band, mc.inputs["Factor"])
        mc.inputs["A"].default_value = (*col[0], 1); mc.inputs["B"].default_value = (*col[1], 1)
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6; nz.inputs["Detail"].default_value = 8
        dirt = N.new("ShaderNodeMix"); dirt.data_type = "RGBA"; dirt.blend_type = "MULTIPLY"
        L.new(math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", nz.outputs["Fac"], 0.45), 0.5, clamp=True), dirt.inputs["Factor"])
        L.new(mc.outputs["Result"], dirt.inputs["A"]); dirt.inputs["B"].default_value = (0.55, 0.5, 0.45, 1)
        L.new(dirt.outputs["Result"], col_sock)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
        L.new(nz.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "noise":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 4; nz.inputs["Detail"].default_value = 6
        L.new(geo.outputs["Position"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.75 for c in col], 1)
        e[1].position, e[1].color = 0.75, (*col, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
    elif tex == "wood":
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 3.0; wv.inputs["Distortion"].default_value = 6
        L.new(geo.outputs["Position"], wv.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].color = (*[c * 0.8 for c in col], 1); e[1].color = (*col, 1)
        L.new(wv.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
    elif tex == "rand" and isinstance(col, list):
        oi = N.new("ShaderNodeObjectInfo")
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        for i, c in enumerate(col):
            el = e[i] if i < 2 else e.new(0)
            el.position, el.color = i / len(col), (*c, 1)
        L.new(oi.outputs["Random"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
    else:
        col_sock.default_value = (*col, 1)
    if emis is not None:
        real.inputs["Emission Color"].default_value = (*emis, 1)
        if light:
            lg = gnode(nt, G_LIGHT)
            L.new(math_node(nt, "MULTIPLY", lg.outputs[0], ek), real.inputs["Emission Strength"])
        else:
            real.inputs["Emission Strength"].default_value = ek
    if alpha is not None:
        real.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            m.blend_method = "BLEND"
    if not wipe:
        M[name] = m
        return m
    clay = N.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); clay.inputs["Roughness"].default_value = 0.85
    wp = gnode(nt, G_WIPE)
    cl = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", wp.outputs[0], sep.outputs["Z"]), 1.5, clamp=True)
    mix = N.new("ShaderNodeMixShader")
    L.new(cl, mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


# ---------- 幾何小工具 ----------
def bm_obj(name, bm, material, smooth=False, origin=None, coll_=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
    ob = bpy.data.objects.new(name, me)
    if origin is not None:
        ob.location = origin
    if isinstance(material, list):
        for mm in material:
            me.materials.append(mm)
    else:
        me.materials.append(material)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    (coll_ or C_WORLD).objects.link(ob)
    stat("objects")
    stat("faces", len(me.polygons))
    return ob


def box(bm, c, s, rz=0.0):
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r["verts"]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    if rz:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def bbox(bm, c, s, rz=0.0, w=0.02):
    """倒角方塊。"""
    vs = box(bm, (0, 0, 0), s)
    edges = list({e for v in vs for e in v.link_edges})
    res = bmesh.ops.bevel(bm, geom=list(set(vs)) + edges, offset=w, segments=2, affect="EDGES", profile=0.5)
    allv = set(vs) | {v for f in res.get("faces", []) for v in f.verts}
    allv = [v for v in allv if v.is_valid]
    if rz:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=allv)
    bmesh.ops.translate(bm, vec=Vector(c), verts=allv)


def cyl(bm, c, r1, r2, h, seg=16, axis="Z", cap=True):
    res = bmesh.ops.create_cone(bm, cap_ends=cap, segments=seg, radius1=r1, radius2=r2, depth=h)
    vs = res["verts"]
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def rod(bm, a, b, r, seg=8):
    a, b = Vector(a), Vector(b); d = b - a
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
    q = d.to_track_quat("Z", "Y")
    bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=res["verts"])
    bmesh.ops.translate(bm, vec=(a + b) / 2, verts=res["verts"])


def ico(bm, c, r, sub=2, sz=(1, 1, 1)):
    vs = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)["verts"]
    bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def torus(bm, c, R, r, seg=32, rseg=6):
    ring = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        row = []
        for j in range(rseg):
            b = 2 * math.pi * j / rseg
            p = Vector(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
            row.append(bm.verts.new(p + Vector(c)))
        ring.append(row)
    for i in range(seg):
        for j in range(rseg):
            bm.faces.new((ring[i][j], ring[(i + 1) % seg][j], ring[(i + 1) % seg][(j + 1) % rseg], ring[i][(j + 1) % rseg]))


def polar(r, a, z):
    return Vector((r * math.cos(a), r * math.sin(a), z))


# ---------- 長出來的動畫 ----------
def pop(ob, f, kind="grow"):
    """kind: grow＝從原點長大（彈一下）；rise＝只往上長；drop＝從上方掉下來彈一下。"""
    f = int(f)
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 2.6), (9, 0.0), (13, 0.16), (17, 0.0)):
            ob.location.z = z + dz; ob.keyframe_insert("location", index=2, frame=f + df)
        return
    s0 = (1, 1, 0.001) if kind == "rise" else (0.001, 0.001, 0.001)
    if kind == "rise":      # 出現前完全縮成 0（不然會看到壓扁的圓盤）
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 2)
    for df, s in ((-1, s0), (0, s0), (7, None), (10, None), (13, (1, 1, 1))):
        if s is None:
            k = 1.08 if df == 7 else 0.97
            s = (1, 1, k) if kind == "rise" else (k, k, k)
        ob.scale = s
        ob.keyframe_insert("scale", frame=f + df)
    ob.scale = (1, 1, 1)


def window(t0, t1, i, n):
    return t0 + (t1 - t0) * (i / max(1, n - 1))


# =====================================================================
# 1 懸崖：噪聲位移的岩塊
# =====================================================================
ROCK_SPOTS = []     # 岩石和水面相交的位置（浪花發射點）


def rock_block(name, c, s, seed, top=None, cuts=6, amp=0.22):
    bm = bmesh.new()
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    sv = Vector(s)
    off = Vector((seed * 7.31, seed * 3.17, seed * 5.53))
    for v in bm.verts:
        u = v.co.copy()                       # -0.5..0.5
        p = Vector((u.x * sv.x, u.y * sv.y, u.z * sv.z))
        n = Vector((u.x / sv.x, u.y / sv.y, u.z / sv.z)).normalized() if u.length > 1e-6 else Vector((0, 0, 1))
        d = noise.fractal(p * 0.45 + off, 0.9, 2.1, 4) + 0.35 * noise.noise(p * 1.6 + off)
        # 大塊切面：量化成幾個階梯，讓岩石有塊狀稜角
        d = round(d * 2.5) / 2.5 * 0.6 + d * 0.4
        p += n * d * amp * min(sv)
        if top is not None and u.z > 0.49:
            p.z = sv.z / 2 + noise.noise(p * 0.7 + off) * 0.05
        v.co = p
    bmesh.ops.translate(bm, vec=Vector(c), verts=bm.verts[:])
    return bm_obj(name, bm, mat("rock", hexc("#6b5a4c"), rough=0.85, tex="rock"), origin=(c[0], c[1], c[2] - s[2] / 2))


def boulder(name, c, r, seed, sz=(1, 1, 0.8), mname="rock_dark", col="#5e534c"):
    bm = bmesh.new()
    vs = ico(bm, (0, 0, 0), r, sub=3, sz=sz)
    off = Vector((seed * 2.1, seed * 4.7, seed * 1.3))
    for v in bm.verts:
        n = v.co.normalized()
        d = noise.fractal(v.co * 0.9 + off, 0.8, 2.0, 4)
        d = round(d * 3) / 3 * 0.5 + d * 0.5
        v.co += n * d * r * 0.35
    bmesh.ops.translate(bm, vec=Vector(c), verts=bm.verts[:])
    return bm_obj(name, bm, mat(mname, hexc(col), rough=0.8, tex="rock"), origin=(c[0], c[1], c[2] - r * sz[2]))


def build_cliff():
    # 海床（海來之前的灰色底盤）
    bm = bmesh.new(); cyl(bm, (0, 6, -1.3), 60, 60, 0.2, seg=48)
    seabed = bm_obj("seabed", bm, mat("seabed", hexc("#2e3439"), rough=0.9, wipe=False))
    pop(seabed, T["cliff"], "rise")
    blocks = [
        ("cliff_main", (0.0, 0.6, TOP / 2 - 0.6), (9.0, 8.4, TOP + 1.2), 1, True),
        ("cliff_west", (-4.9, 1.8, 1.0), (4.2, 6.4, 4.4), 2, True),
        ("cliff_east", (4.6, -0.6, 0.5), (3.6, 4.6, 3.6), 3, True),
        ("cliff_front", (0.8, -4.3, 0.3), (6.2, 2.8, 3.2), 4, True),
        ("cliff_back", (1.2, 5.6, 0.8), (7.0, 3.4, 4.2), 5, True),
        ("ledge_se", (3.6, -4.0, -0.2), (2.8, 2.4, 2.2), 6, True),
    ]
    obs = []
    for i, (nm, c, s, seed, top) in enumerate(blocks):
        ob = rock_block(nm, c, s, seed, top=top)
        pop(ob, T["cliff"] + 8 + i * 9, "rise")
        obs.append(ob)
    # 水裡的大石頭
    spots = [(6.8, -2.8, 1.5), (5.6, -6.2, 1.3), (-2.6, -6.4, 1.6), (-6.8, -2.6, 1.4), (7.6, 2.2, 1.7),
             (2.8, -7.6, 1.0), (-7.6, 4.4, 1.6), (8.8, -5.6, 1.1), (4.2, 8.6, 1.5), (-4.4, 8.2, 1.3)]
    for i, (x, y, r) in enumerate(spots):
        ob = boulder(f"boulder{i}", (x, y, 0.0), r, 10 + i, sz=(1.1, 0.95, 0.85))
        pop(ob, window(T["cliff"] + 60, T["cliff"] + 110, i, len(spots)), "drop")
        ROCK_SPOTS.append((x, y, r))
    # 前景兩塊大黑石（畫面底部的框）
    for i, (x, y, r) in enumerate(((3.6, -13.5, 2.2), (-2.5, -11.5, 1.8))):
        ob = boulder(f"fg_rock{i}", (x, y, -0.2), r, 30 + i, sz=(1.3, 1.0, 0.9))
        pop(ob, T["cliff"] + 112 + i * 4, "drop")
    # 崖壁和水面的交界（浪花發射點）
    for k in range(40):
        a = 2 * math.pi * k / 40
        rx, ry = 7.4 + 0.5 * math.sin(3 * a), 7.0 + 0.4 * math.cos(2 * a)
        ROCK_SPOTS.append((rx * math.cos(a), 0.6 + ry * math.sin(a), 0.6))
    stat("rock_blocks", len(blocks) + len(spots) + 2)


# =====================================================================
# 2 塔身
# =====================================================================
Z0 = TOP + 0.45          # 塔身底
H = 10.5                 # 塔身高
R0, R1 = 1.55, 1.12
ZG = Z0 + H              # 迴廊平台底
DOOR_A = math.atan2(-0.94, 0.42)    # 門朝鏡頭方向
LAMP = Vector((0, 0, ZG + 1.35))    # 燈的位置


def r_at(z):
    return R0 + (R1 - R0) * (z - Z0) / H


def build_tower():
    t = T["tower"]
    # 八角形混凝土底座
    bm = bmesh.new(); cyl(bm, (0, 0, TOP + 0.22), 2.35, 2.3, 0.5, seg=8)
    cyl(bm, (0, 0, TOP + 0.02), 2.6, 2.6, 0.12, seg=8)
    plinth = bm_obj("plinth", bm, mat("concrete", hexc("#9a9893"), rough=0.85, tex="noise"), origin=(0, 0, TOP))
    pop(plinth, t, "rise")
    # 塔身：64 段、上窄下寬，紅白條紋
    bm = bmesh.new(); cyl(bm, (0, 0, Z0 + H / 2), R0, R1, H, seg=64)
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1], cuts=9)
    body = bm_obj("tower", bm, mat("stripes", [hexc("#c8201a"), hexc("#efece4")], rough=0.45, tex="stripes"),
                  smooth=True, origin=(0, 0, Z0))
    for p in body.data.polygons:
        p.use_smooth = abs(p.normal.z) < 0.5
    pop(body, t + 10, "rise")
    # 迴廊平台＋下方托架（20 根）
    red = mat("redmetal", hexc("#b81d17"), rough=0.4, metal=0.35)
    bm = bmesh.new(); cyl(bm, (0, 0, ZG + 0.12), 1.98, 1.98, 0.24, seg=48)
    cyl(bm, (0, 0, ZG - 0.06), 1.5, 1.5, 0.14, seg=48)
    deck = bm_obj("gallery_deck", bm, red, origin=(0, 0, ZG))
    pop(deck, t + 32)
    bm = bmesh.new()
    for k in range(20):
        a = 2 * math.pi * k / 20
        p0 = polar(R1 + 0.05, a, ZG - 0.55); p1 = polar(1.85, a, ZG - 0.02)
        rod(bm, p0, p1, 0.06, seg=6)
        box(bm, polar(R1 + 0.12, a, ZG - 0.3), (0.12, 0.12, 0.6), rz=a)
    brk = bm_obj("corbels", bm, red, origin=(0, 0, ZG))
    pop(brk, t + 38)
    # 燈室：紅色矮牆 → 玻璃 → 圓頂
    bm = bmesh.new(); cyl(bm, (0, 0, ZG + 0.55), 1.2, 1.2, 0.62, seg=40)
    watch = bm_obj("lantern_wall", bm, red, origin=(0, 0, ZG + 0.24))
    pop(watch, t + 52, "rise")
    bm = bmesh.new(); cyl(bm, (0, 0, ZG + 1.6), 1.06, 1.06, 1.5, seg=40, cap=False)
    glass = bm_obj("lantern_glass", bm, mat("glass", hexc("#bcd4dc"), rough=0.05, alpha=0.18,
                                              emis=hexc("#ffe2a8"), ek=0.6, light=True), origin=(0, 0, ZG + 0.85))
    glass.data.materials[0].use_backface_culling = False
    pop(glass, t + 62, "rise")
    bm = bmesh.new()
    cyl(bm, (0, 0, ZG + 2.42), 1.32, 1.32, 0.12, seg=40)
    cyl(bm, (0, 0, ZG + 2.78), 1.3, 0.32, 0.62, seg=40)
    ico(bm, (0, 0, ZG + 3.22), 0.3, sub=2)
    cyl(bm, (0, 0, ZG + 3.6), 0.04, 0.01, 0.75, seg=8)
    dome = bm_obj("dome", bm, red, smooth=True, origin=(0, 0, ZG + 2.36))
    pop(dome, t + 76, "drop")
    # 門框＋圓拱門
    bm = bmesh.new()
    d = polar(1, DOOR_A, 0)
    side = Vector((-d.y, d.x, 0))
    c = polar(R0 - 0.02, DOOR_A, Z0 + 0.95)
    vs = box(bm, (0, 0, 0), (0.5, 1.15, 1.9))
    vs += cyl(bm, (0, 0, 0.95), 0.575, 0.575, 0.5, seg=20, axis="X")
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(DOOR_A, 3, "Z"), verts=bm.verts[:])
    bmesh.ops.translate(bm, vec=c, verts=bm.verts[:])
    porch = bm_obj("door_frame", bm, M["redmetal"], origin=tuple(c))
    pop(porch, t + 22)
    # 三扇小窗（往上螺旋排列）
    bm = bmesh.new(); bmf = bmesh.new()
    for i, (zz, da) in enumerate(((Z0 + 3.4, 0.25), (Z0 + 6.2, -0.35), (Z0 + 8.6, 0.15))):
        a = DOOR_A + da
        rr = r_at(zz)
        cw = polar(rr + 0.02, a, zz)
        vs = box(bm, (0, 0, 0), (0.1, 0.34, 0.62)); vs += cyl(bm, (0, 0, 0.31), 0.17, 0.17, 0.1, seg=12, axis="X")
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(a, 3, "Z"), verts=vs)
        bmesh.ops.translate(bm, vec=cw, verts=vs)
        vs = box(bmf, (0, 0, 0), (0.08, 0.48, 0.08)); vs += box(bmf, (0, 0, 0.74), (0.08, 0.3, 0.06))
        vs += box(bmf, (0, 0.21, 0.32), (0.06, 0.06, 0.7)); vs += box(bmf, (0, -0.21, 0.32), (0.06, 0.06, 0.7))
        bmesh.ops.translate(bmf, vec=(0, 0, -0.38), verts=vs)
        bmesh.ops.rotate(bmf, cent=(0, 0, 0), matrix=Matrix.Rotation(a, 3, "Z"), verts=vs)
        bmesh.ops.translate(bmf, vec=polar(rr + 0.06, a, zz), verts=vs)
    win = bm_obj("windows", bm, mat("winglass", hexc("#1b2228"), rough=0.08, metal=0.3,
                                    emis=hexc("#ffcf88"), ek=2.5, light=True), origin=(0, 0, Z0 + 6))
    wfr = bm_obj("window_frames", bmf, mat("whitepaint", hexc("#ecebe6"), rough=0.5), origin=(0, 0, Z0 + 6))
    pop(win, t + 44); pop(wfr, t + 48)
    stat("tower_segments", 64)


# =====================================================================
# 3 細節：欄杆、窗格條、螺栓、樓梯扶手、看守小屋、圍籬、透鏡
# =====================================================================
def build_details():
    t = T["detail"]
    red = M["redmetal"]
    # 迴廊欄杆：36 根立柱＋3 道環
    bm = bmesh.new()
    n_post = 36
    for k in range(n_post):
        a = 2 * math.pi * k / n_post
        cyl(bm, polar(1.9, a, ZG + 0.24 + 0.5), 0.025, 0.025, 1.0, seg=6)
    for zz in (ZG + 0.62, ZG + 0.95, ZG + 1.25):
        torus(bm, (0, 0, zz), 1.9, 0.03 if zz < ZG + 1.2 else 0.045, seg=48)
    rail = bm_obj("gallery_rail", bm, red, origin=(0, 0, ZG + 0.24))
    pop(rail, t + 4, "rise")
    stat("rail_posts", n_post)
    # 燈室窗格：16 根直條＋2 道橫環
    bm = bmesh.new()
    for k in range(16):
        a = 2 * math.pi * k / 16
        box(bm, polar(1.07, a, ZG + 1.6), (0.07, 0.07, 1.52), rz=a)
    for zz in (ZG + 1.1, ZG + 1.85):
        torus(bm, (0, 0, zz), 1.07, 0.03, seg=40, rseg=4)
    bars = bm_obj("glazing_bars", bm, mat("darkmetal", hexc("#2a2a2c"), rough=0.4, metal=0.7), origin=(0, 0, ZG + 0.85))
    pop(bars, t + 14, "rise")
    stat("glazing_bars", 16)
    # 螺栓：平台邊 48 顆、底座 32 顆
    bm = bmesh.new()
    for k in range(48):
        a = 2 * math.pi * k / 48
        cyl(bm, polar(1.86, a, ZG + 0.26), 0.035, 0.035, 0.05, seg=6)
    for k in range(32):
        a = 2 * math.pi * k / 32
        cyl(bm, polar(R0 + 0.06, a, Z0 + 0.04), 0.045, 0.045, 0.08, seg=6)
    bolts = bm_obj("bolts", bm, M["darkmetal"], origin=(0, 0, ZG))
    pop(bolts, t + 22)
    stat("bolts", 80)
    # 透鏡：12 道菲涅耳玻璃環＋燈泡
    bm = bmesh.new()
    for k in range(12):
        zz = LAMP.z - 0.48 + k * 0.08
        rr = 0.42 * math.cos((k - 5.5) / 6.5 * 1.1)
        torus(bm, (0, 0, zz), rr, 0.03, seg=28, rseg=4)
    cyl(bm, (0, 0, LAMP.z - 0.62), 0.22, 0.32, 0.18, seg=16)
    cyl(bm, (0, 0, LAMP.z - 0.95), 0.08, 0.08, 0.5, seg=10)
    lens = bm_obj("lens", bm, mat("lensglass", hexc("#d8e8e0"), rough=0.05, metal=0.1,
                                  emis=hexc("#fff0c8"), ek=6.0, light=True), smooth=True, origin=tuple(LAMP))
    pop(lens, t + 30)
    bm = bmesh.new(); ico(bm, (0, 0, 0), 0.16, sub=2)
    bulb = bm_obj("bulb", bm, mat("bulb", hexc("#fff6e0"), rough=0.2, emis=hexc("#fff1cc"), ek=60.0, light=True),
                  smooth=True, origin=tuple(LAMP))
    bulb.location = LAMP
    pop(bulb, t + 34)
    stat("lens_rings", 12)
    # 門：門板＋門把＋三階台階＋兩側扶手
    d = polar(1, DOOR_A, 0); side = Vector((-d.y, d.x, 0))
    bm = bmesh.new()
    vs = box(bm, (0, 0, 0), (0.08, 0.86, 1.75)); vs += cyl(bm, (0, 0, 0.87), 0.43, 0.43, 0.08, seg=16, axis="X")
    for zz in (-0.45, 0.25):
        vs += box(bm, (0.05, 0, zz), (0.03, 0.66, 0.5))
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(DOOR_A, 3, "Z"), verts=bm.verts[:])
    bmesh.ops.translate(bm, vec=polar(R0 + 0.24, DOOR_A, Z0 + 0.9), verts=bm.verts[:])
    door = bm_obj("door", bm, mat("doorpaint", hexc("#5a1410"), rough=0.5, tex="wood"), origin=tuple(polar(R0, DOOR_A, Z0)))
    pop(door, t + 40)
    bm = bmesh.new()
    for k in range(3):
        c = polar(R0 + 0.6 + k * 0.38, DOOR_A, Z0 - 0.08 - k * 0.15)
        bbox(bm, c - Vector((0, 0, 0.15)), (0.42, 1.3, 0.3), rz=DOOR_A, w=0.03)
    steps = bm_obj("steps", bm, M["concrete"], origin=tuple(polar(R0 + 0.6, DOOR_A, TOP)))
    pop(steps, t + 46)
    bm = bmesh.new()
    for sgn in (-1, 1):
        a0 = polar(R0 + 0.45, DOOR_A, Z0 + 0.95) + side * 0.72 * sgn
        a1 = polar(R0 + 1.55, DOOR_A, TOP + 0.85) + side * 0.72 * sgn
        rod(bm, a0, a1, 0.03)
        for p_ in (a0, a1):
            rod(bm, p_, Vector((p_.x, p_.y, p_.z - 0.95)), 0.03)
        cyl(bm, a1 + Vector((0, 0, 0.0)), 0.045, 0.045, 0.06, seg=8)
    hr = bm_obj("handrails", bm, M["darkmetal"], origin=tuple(polar(R0 + 1, DOOR_A, TOP)))
    pop(hr, t + 52, "rise")
    # 看守小屋
    hx, hy, ha = -3.0, 2.3, math.radians(-25)
    def hut_bm(parts):
        bm = bmesh.new()
        for fn in parts:
            fn(bm)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(ha, 3, "Z"), verts=bm.verts[:])
        bmesh.ops.translate(bm, vec=Vector((hx, hy, TOP)), verts=bm.verts[:])
        return bm
    walls = bm_obj("hut_walls", hut_bm([lambda b: bbox(b, (0, 0, 0.95), (2.6, 2.1, 1.9), w=0.03)]),
                   M["whitepaint"], origin=(hx, hy, TOP))
    pop(walls, t + 60, "rise")

    def roof(b):
        vs = [b.verts.new(v) for v in ((-1.5, -1.3, 1.85), (1.5, -1.3, 1.85), (1.5, 0, 2.75), (-1.5, 0, 2.75))]
        b.faces.new(vs)
        vs = [b.verts.new(v) for v in ((1.5, 1.3, 1.85), (-1.5, 1.3, 1.85), (-1.5, 0, 2.75), (1.5, 0, 2.75))]
        b.faces.new(vs)
        bmesh.ops.solidify(b, geom=b.faces[:], thickness=0.12)
        box(b, (0.7, 0.5, 2.6), (0.38, 0.38, 1.0))          # 煙囪
    rf = bm_obj("hut_roof", hut_bm([roof]), mat("roofpaint", hexc("#7a2a20"), rough=0.7, tex="noise"),
                origin=(hx, hy, TOP + 1.9))
    pop(rf, t + 70, "drop")

    def hut_trim(b):
        box(b, (0.45, -1.07, 0.85), (0.7, 0.05, 1.6))          # 門
        box(b, (-0.6, -1.07, 1.15), (0.66, 0.05, 0.66))        # 窗框
        box(b, (-0.6, -1.09, 1.15), (0.04, 0.03, 0.62)); box(b, (-0.6, -1.09, 1.15), (0.62, 0.03, 0.04))
        box(b, (0, 0, 0.05), (2.7, 2.2, 0.1))                  # 基座
    tr = bm_obj("hut_trim", hut_bm([hut_trim]), M["doorpaint"], origin=(hx, hy, TOP))
    pop(tr, t + 78)
    bm = hut_bm([lambda b: box(b, (-0.6, -1.06, 1.15), (0.54, 0.02, 0.54))])
    hw = bm_obj("hut_window", bm, M["winglass"], origin=(hx, hy, TOP + 1.1))
    pop(hw, t + 80)
    # 崖邊白色木圍籬：沿前緣和東緣
    bm = bmesh.new()
    path = [Vector((-3.6, -3.1, 0)), Vector((3.3, -3.1, 0)), Vector((3.9, -2.5, 0)), Vector((3.9, 3.2, 0))]
    posts = []
    for a_, b_ in zip(path, path[1:]):
        n = max(1, int((b_ - a_).length / 0.75))
        for i in range(n):
            posts.append(a_.lerp(b_, i / n))
    posts.append(path[-1])
    for p_ in posts:
        bbox(bm, (p_.x, p_.y, TOP + 0.45), (0.1, 0.1, 0.9), w=0.015)
    for zz in (0.4, 0.78):
        for a_, b_ in zip(path, path[1:]):
            rod(bm, (a_.x, a_.y, TOP + zz), (b_.x, b_.y, TOP + zz), 0.035, seg=6)
    fence = bm_obj("fence", bm, mat("fencewood", hexc("#e6e0d2"), rough=0.6, tex="wood"), origin=(0, -3, TOP))
    pop(fence, t + 90, "rise")
    stat("fence_posts", len(posts))
    # 草叢（崖頂）
    bm = bmesh.new()
    n_g = 0
    for i in range(26):
        while True:
            x, y = random.uniform(-4.2, 3.6), random.uniform(-2.9, 4.4)
            if math.hypot(x, y) > 2.7 and math.hypot(x - hx, y - hy) > 1.8:
                break
        for j in range(5):
            a = random.uniform(0, 2 * math.pi); h = random.uniform(0.25, 0.5)
            b0 = Vector((x + random.uniform(-0.12, 0.12), y + random.uniform(-0.12, 0.12), TOP - 0.02))
            ico(bm, b0 + Vector((0, 0, h * 0.4)), 0.1, sub=1, sz=(0.8, 0.8, h * 4))
            n_g += 1
    grass = bm_obj("grass", bm, mat("grass", [hexc("#4f7d32"), hexc("#6a9638"), hexc("#3d6a2c")], rough=0.8,
                                    tex="rand"), smooth=True, origin=(0, 0, TOP))
    pop(grass, t + 100, "rise")
    stat("grass_blades", n_g)


# =====================================================================
# 5 海：Ocean 修改器（逐格演算），從海床下面升上來
# =====================================================================
OCEAN = {}


def sea_material():
    m = bpy.data.materials.new("sea")
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Roughness"].default_value = 0.12
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    # 水色：浪峰較亮的藍綠、浪谷深色
    hz = math_node(nt, "MULTIPLY", math_node(nt, "ADD", sep.outputs["Z"], 0.6), 0.45, clamp=True)
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].color = (*hexc("#0e2630"), 1); e[1].color = (*hexc("#3b8486"), 1)
    L.new(hz, cr.inputs["Fac"])
    # 泡沫：Ocean 的 foam 屬性 ＋ 靠近岩石的白沫（隨時間流動的噪聲）
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "foam"
    foam1 = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", at.outputs["Fac"], 0.25), 1.6, clamp=True)
    tm = gnode(nt, G_TIME)
    nz = N.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"; nz.inputs["Scale"].default_value = 0.9
    nz.inputs["Detail"].default_value = 8; nz.inputs["Roughness"].default_value = 0.65
    L.new(geo.outputs["Position"], nz.inputs["Vector"])
    L.new(math_node(nt, "MULTIPLY", tm.outputs[0], 0.35), nz.inputs["W"])
    # 到懸崖中心的距離
    cxy = N.new("ShaderNodeCombineXYZ"); L.new(sep.outputs["X"], cxy.inputs["X"])
    L.new(math_node(nt, "SUBTRACT", sep.outputs["Y"], 0.6), cxy.inputs["Y"])
    dist = N.new("ShaderNodeVectorMath"); dist.operation = "LENGTH"; L.new(cxy.outputs[0], dist.inputs[0])
    near = math_node(nt, "SUBTRACT", 1.0, math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", dist.outputs["Value"], 5.5), 6.0),
                     clamp=True)
    sv = gnode(nt, G_STORM)
    foam2 = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", math_node(nt, "ADD", nz.outputs["Fac"],
                                                                             math_node(nt, "MULTIPLY", near, 0.55)), 0.72), 5.0, clamp=True)
    foam2 = math_node(nt, "MULTIPLY", foam2, math_node(nt, "ADD", 0.25, math_node(nt, "MULTIPLY", sv.outputs[0], 0.75)))
    # 浪峰白沫（風暴時）
    crest = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", sep.outputs["Z"], 0.9), 1.2, clamp=True),
                      sv.outputs[0])
    foam = math_node(nt, "MAXIMUM", math_node(nt, "MAXIMUM", foam1, foam2), crest)
    mc = N.new("ShaderNodeMix"); mc.data_type = "RGBA"
    L.new(foam, mc.inputs["Factor"]); L.new(cr.outputs["Color"], mc.inputs["A"])
    mc.inputs["B"].default_value = (0.88, 0.92, 0.93, 1)
    L.new(mc.outputs["Result"], bs.inputs["Base Color"])
    L.new(math_node(nt, "ADD", 0.08, math_node(nt, "MULTIPLY", foam, 0.75)), bs.inputs["Roughness"])
    try:
        bs.inputs["Subsurface Weight"].default_value = 0.0
    except Exception:
        pass
    # 浪的細紋凹凸
    nb = N.new("ShaderNodeTexNoise"); nb.noise_dimensions = "4D"; nb.inputs["Scale"].default_value = 3.5
    nb.inputs["Detail"].default_value = 6
    L.new(geo.outputs["Position"], nb.inputs["Vector"]); L.new(math_node(nt, "MULTIPLY", tm.outputs[0], 0.6), nb.inputs["W"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.25
    L.new(nb.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], bs.inputs["Normal"])
    M["sea"] = m
    return m


def build_sea():
    me = bpy.data.meshes.new("ocean"); ob = bpy.data.objects.new("ocean", me); C_WORLD.objects.link(ob)
    md = ob.modifiers.new("Ocean", "OCEAN")
    md.geometry_mode = "GENERATE"
    md.resolution = P.get("ocean_res", 14)
    md.spatial_size = 60
    md.repeat_x = md.repeat_y = 2
    md.wind_velocity = 18.0
    md.choppiness = 1.4
    md.wave_alignment = 0.35
    md.wave_direction = math.radians(110)
    md.damping = 0.5
    md.depth = 120
    md.use_normals = True
    md.use_foam = True
    md.foam_layer_name = "foam"
    md.foam_coverage = 0.25
    try:
        md.spectrum = "PHILLIPS"
    except Exception:
        pass
    me.materials.append(sea_material())
    # Ocean GENERATE 的網格從 (0,0) 開始往 +X +Y 長：置中
    span = md.spatial_size * md.size * md.repeat_x
    ob.location = (-span / 2 + 4, -span / 2 + 14, -4.0)
    for f, z in ((1, -4.0), (T["sea"], -4.0), (T["sea"] + 45, 0.0)):
        ob.location.z = z; ob.keyframe_insert("location", index=2, frame=f)
    # 時間：線性，風暴時流動快一點
    for f, tv in ((1, 0.0), (T["storm"], (T["storm"] - 1) / 24 * 0.8), (T["end"], (T["storm"] - 1) / 24 * 0.8 + (T["end"] - T["storm"]) / 24 * 1.15)):
        md.time = tv; ob.keyframe_insert('modifiers["Ocean"].time', frame=f)
    linear_keys(ob, ".time")
    ws = P.get("wave", [0.05, 0.5, 1.7, 2.0])
    for f, v in ((1, ws[0]), (T["sea"] + 10, ws[0]), (T["sea"] + 80, ws[1]), (T["storm"], ws[1]),
                 (T["storm"] + 120, ws[2]), (T["final"], ws[2]), (T["end"], ws[3])):
        md.wave_scale = v; ob.keyframe_insert('modifiers["Ocean"].wave_scale', frame=f)
    stat("ocean_grid", md.resolution)
    OCEAN["ob"] = ob
    # 遠海（Ocean 範圍外到地平線）
    bm = bmesh.new(); cyl(bm, (0, 0, -0.35), 900, 900, 0.1, seg=64)
    far = bm_obj("far_sea", bm, mat("farsea", hexc("#16303a"), rough=0.25, wipe=False))
    for f, v in ((1, True), (T["sea"] + 30, True), (T["sea"] + 31, False)):
        far.hide_render = v; far.keyframe_insert("hide_render", frame=f)
    stat("objects", 1)


# =====================================================================
# 6 暴風：浪花、岸邊泡沫、雨絲（Geometry Nodes 用場景時間計算）
# =====================================================================
G_STORM, V_STORM = value_group("STORM")     # 0 晴 → 1 暴風
key_value(V_STORM, [(1, 0.0), (T["storm"], 0.0), (T["storm"] + 100, 1.0)])


def gn_socket_id(ng, name):
    for it in ng.interface.items_tree:
        if getattr(it, "name", None) == name and getattr(it, "in_out", "") == "INPUT":
            return it.identifier
    return None


def make_instance_src(name, bm, material):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(material)
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    o.hide_render = True; o.hide_viewport = True
    return o


def particle_gn(name, src, period, life, grav=9.8, vel_gain=(0.55, 0.45), fade=True, stretch=0.0, flat=1.0):
    """每個點：dt = floored_mod(t - toff, period)；位置 = p0 + vel*dt*k - g/2*dt²；只在 0<dt<life 顯示。"""
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Amp", in_out="INPUT", socket_type="NodeSocketFloat")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    st = N.new("GeometryNodeInputSceneTime")

    def na(attr, dt="FLOAT"):
        n = N.new("GeometryNodeInputNamedAttribute"); n.data_type = dt; n.inputs["Name"].default_value = attr
        return n.outputs["Attribute"]
    toff = na("toff"); vel = na("vel", "FLOAT_VECTOR"); sz = na("sz")
    a = math_node(ng, "SUBTRACT", st.outputs["Seconds"], toff)
    dt = math_node(ng, "FLOORED_MODULO", a, period)
    k = math_node(ng, "ADD", vel_gain[0], math_node(ng, "MULTIPLY", gi.outputs["Amp"], vel_gain[1]))
    vs = N.new("ShaderNodeVectorMath"); vs.operation = "SCALE"
    L.new(vel, vs.inputs[0]); L.new(math_node(ng, "MULTIPLY", dt, k), vs.inputs["Scale"])
    gz = N.new("ShaderNodeCombineXYZ"); L.new(math_node(ng, "MULTIPLY", math_node(ng, "MULTIPLY", dt, dt), -grav / 2), gz.inputs["Z"])
    add = N.new("ShaderNodeVectorMath"); add.operation = "ADD"
    L.new(vs.outputs[0], add.inputs[0]); L.new(gz.outputs[0], add.inputs[1])
    setp = N.new("GeometryNodeSetPosition")
    L.new(gi.outputs["Geometry"], setp.inputs["Geometry"]); L.new(add.outputs[0], setp.inputs["Offset"])
    # 大小：sz * clamp(Amp) * 淡出
    life_left = math_node(ng, "SUBTRACT", 1.0, math_node(ng, "DIVIDE", dt, life), clamp=True)
    grow = math_node(ng, "MULTIPLY", dt, 12.0, clamp=True)
    s = math_node(ng, "MULTIPLY", sz, math_node(ng, "MINIMUM", gi.outputs["Amp"], 1.0))
    s = math_node(ng, "MULTIPLY", s, math_node(ng, "MULTIPLY", grow, math_node(ng, "POWER", life_left, 0.5) if fade else 1.0))
    sel_a = N.new("FunctionNodeCompare"); sel_a.data_type = "FLOAT"; sel_a.operation = "LESS_THAN"
    L.new(dt, sel_a.inputs[0]); sel_a.inputs[1].default_value = life
    sel_b = N.new("FunctionNodeCompare"); sel_b.data_type = "FLOAT"; sel_b.operation = "GREATER_THAN"
    L.new(gi.outputs["Amp"], sel_b.inputs[0]); sel_b.inputs[1].default_value = 0.02
    band = N.new("FunctionNodeBooleanMath"); band.operation = "AND"
    L.new(sel_a.outputs["Result"], band.inputs[0]); L.new(sel_b.outputs["Result"], band.inputs[1])
    oi = N.new("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = src
    inst = N.new("GeometryNodeInstanceOnPoints")
    L.new(setp.outputs[0], inst.inputs["Points"]); L.new(oi.outputs["Geometry"], inst.inputs["Instance"])
    L.new(band.outputs["Boolean"], inst.inputs["Selection"])
    if stretch:
        # 沿著當下速度方向拉長（水花的動態拉絲）：v(t) = vel*k + (0,0,-g*dt)
        vk = N.new("ShaderNodeVectorMath"); vk.operation = "SCALE"; L.new(vel, vk.inputs[0]); L.new(k, vk.inputs["Scale"])
        gv = N.new("ShaderNodeCombineXYZ"); L.new(math_node(ng, "MULTIPLY", dt, -grav), gv.inputs["Z"])
        vt = N.new("ShaderNodeVectorMath"); vt.operation = "ADD"; L.new(vk.outputs[0], vt.inputs[0]); L.new(gv.outputs[0], vt.inputs[1])
        al = N.new("FunctionNodeAlignRotationToVector"); al.axis = "Z"
        L.new(vt.outputs[0], al.inputs["Vector"]); L.new(al.outputs["Rotation"], inst.inputs["Rotation"])
        ln = N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L.new(vt.outputs[0], ln.inputs[0])
        sz_z = math_node(ng, "MULTIPLY", s, math_node(ng, "ADD", 1.0, math_node(ng, "MULTIPLY", ln.outputs["Value"], stretch)))
        sv_ = N.new("ShaderNodeCombineXYZ"); L.new(s, sv_.inputs["X"]); L.new(s, sv_.inputs["Y"]); L.new(sz_z, sv_.inputs["Z"])
        L.new(sv_.outputs[0], inst.inputs["Scale"])
    else:
        sv_ = N.new("ShaderNodeCombineXYZ"); L.new(s, sv_.inputs["X"]); L.new(s, sv_.inputs["Y"])
        L.new(math_node(ng, "MULTIPLY", s, flat), sv_.inputs["Z"])
        L.new(sv_.outputs[0], inst.inputs["Scale"])
        rnd = N.new("FunctionNodeRandomValue"); rnd.data_type = "FLOAT_VECTOR"
        rnd.inputs["Max"].default_value = (0, 0, 6.28)
        L.new(rnd.outputs["Value"], inst.inputs["Rotation"])
    if P.get("realize", True):     # 一個網格比幾千個實例快很多（EEVEE）
        rz = N.new("GeometryNodeRealizeInstances")
        L.new(inst.outputs[0], rz.inputs[0]); L.new(rz.outputs[0], go.inputs[0])
    else:
        L.new(inst.outputs[0], go.inputs[0])
    return ng


def point_cloud(name, pts, attrs):
    me = bpy.data.meshes.new(name)
    me.from_pydata([p for p in pts], [], [])
    for an, (typ, vals) in attrs.items():
        at = me.attributes.new(an, typ, "POINT")
        if typ == "FLOAT_VECTOR":
            at.data.foreach_set("vector", [c for v in vals for c in v])
        else:
            at.data.foreach_set("value", vals)
    ob = bpy.data.objects.new(name, me); C_WORLD.objects.link(ob)
    try:
        ob.visible_shadow = False
    except Exception:
        pass
    return ob


def amp_keys(ob, md, ng, pairs):
    sid = gn_socket_id(ng, "Amp")
    props = getattr(md, "properties", None)
    if props is not None and hasattr(props, "inputs"):     # Blender 5.x
        sock = getattr(props.inputs, sid)
        for f, v in pairs:
            sock.value = v; sock.keyframe_insert("value", frame=f)
        return
    for f, v in pairs:
        md[sid] = v
        md.keyframe_insert(data_path=f'["{sid}"]', frame=f)


def build_storm_fx():
    S = T["storm"]
    foam_m = mat("foamwhite", hexc("#f2f5f5"), rough=0.45, emis=hexc("#d9e6ea"), ek=0.25, wipe=False)
    bm = bmesh.new(); ico(bm, (0, 0, 0), 1.0, sub=P.get("drop_sub", 2))
    drop = make_instance_src("droplet", bm, foam_m)
    # 浪花：沿岸 50 個拍打點，每個點每 3.2 秒噴一次（彼此錯開）
    pts, vel, toff, sz = [], [], [], []
    spots = ROCK_SPOTS
    for si, (x, y, r) in enumerate(spots):
        c = Vector((x, y, 0)); outw = Vector((x, y - 0.6, 0)).normalized()
        if outw.length < 0.1:
            outw = Vector((1, 0, 0))
        base_t = random.uniform(0, 3.2)
        n = 34 if r > 0.8 else 18
        for _ in range(n):
            a = random.uniform(0, 2 * math.pi)
            p = c + outw * (r * 0.7) + Vector((math.cos(a), math.sin(a), 0)) * random.uniform(0, r * 0.5)
            p.z = random.uniform(0.1, 0.5)
            pts.append(tuple(p))
            tang = Vector((-outw.y, outw.x, 0)) * random.uniform(-1.6, 1.6)
            v = -outw * random.uniform(0.2, 1.4) + tang + Vector((0, 0, random.uniform(4.0, 8.5)))
            vel.append(tuple(v)); toff.append(base_t + random.uniform(0, 0.3)); sz.append(random.uniform(0.035, 0.14))
    spray = point_cloud("spray", pts, {"vel": ("FLOAT_VECTOR", vel), "toff": ("FLOAT", toff), "sz": ("FLOAT", sz)})
    ng = particle_gn("spray_gn", drop, 3.2, 1.7, stretch=0.12)
    md = spray.modifiers.new("spray", "NODES"); md.node_group = ng
    amp_keys(spray, md, ng, [(1, 0.0), (S + 30, 0.0), (S + 120, 1.0), (T["final"], 1.15), (T["end"], 1.4)])
    stat("spray_droplets", len(pts))
    # 岸邊翻滾的泡沫：沿岩石邊緣 1,100 顆，週期 1.3 秒
    pts, vel, toff, sz = [], [], [], []
    for _ in range(1600):
        x, y, r = random.choice(spots)
        a = random.uniform(0, 2 * math.pi)
        p = Vector((x, y, 0)) + Vector((math.cos(a), math.sin(a), 0)) * (r * random.uniform(0.85, 1.4))
        p.z = random.uniform(-0.1, 0.15)
        pts.append(tuple(p))
        vel.append((random.uniform(-0.8, 0.8), random.uniform(-0.8, 0.8), random.uniform(0.3, 1.3)))
        toff.append(random.uniform(0, 1.3)); sz.append(random.uniform(0.07, 0.2))
    churn = point_cloud("shore_foam", pts, {"vel": ("FLOAT_VECTOR", vel), "toff": ("FLOAT", toff), "sz": ("FLOAT", sz)})
    ng2 = particle_gn("churn_gn", drop, 1.3, 1.25, grav=3.0, flat=0.55)
    md2 = churn.modifiers.new("churn", "NODES"); md2.node_group = ng2
    amp_keys(churn, md2, ng2, [(1, 0.0), (T["sea"] + 50, 0.0), (T["sea"] + 90, 0.45), (S, 0.45), (S + 100, 1.2), (T["end"], 1.4)])
    stat("foam_blobs", len(pts))
    # 成品層的大浪：從東南側岩壁一次噴出 1,600 顆
    pts, vel, toff, sz = [], [], [], []
    hit_c = Vector((5.6, -2.2, 0))
    t_hit = (HIT - 1) / 24.0
    for i in range(P.get("big_n", 3200)):
        a = random.uniform(0, 2 * math.pi)
        rr = random.uniform(0, 1.8) ** 0.7
        p = hit_c + Vector((math.cos(a) * rr * 1.4, math.sin(a) * rr, 0))
        p.z = random.uniform(0.2, 1.0)
        pts.append(tuple(p))
        up = random.uniform(6.5, 14.5)
        v = Vector((random.uniform(-1.6, 2.6), random.uniform(-1.4, 1.4), up))
        vel.append(tuple(v)); toff.append(t_hit + random.uniform(0, 0.5) * (1.2 - up / 14.5))
        sz.append((random.uniform(0.015, 0.055) if random.random() < 0.72 else random.uniform(0.07, 0.17)) * (1.45 - up / 20))
    big = point_cloud("big_wave", pts, {"vel": ("FLOAT_VECTOR", vel), "toff": ("FLOAT", toff), "sz": ("FLOAT", sz)})
    ng3 = particle_gn("bigwave_gn", drop, 1000.0, 2.2, vel_gain=(1.0, 0.0), stretch=0.1)
    md3 = big.modifiers.new("big", "NODES"); md3.node_group = ng3
    amp_keys(big, md3, ng3, [(1, 1.0)])
    stat("big_wave_droplets", len(pts))
    # 雨絲：4,000 條，斜著落下，循環
    rain_m = mat("rain", hexc("#5a636b"), rough=0.3, emis=hexc("#9fb0bd"), ek=0.35, wipe=False)
    bm = bmesh.new(); vs = box(bm, (0, 0, 0), (0.009, 0.009, 0.8))
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Vector((0.22, 0.08, -1)).normalized().to_track_quat("Z", "Y").to_matrix(),
                     verts=vs)
    streak = make_instance_src("rain_streak", bm, rain_m)
    pts, vel, toff, sz = [], [], [], []
    LR = 34.0; spd = 14.0
    dirv = Vector((0.22, 0.08, -1)).normalized()
    for _ in range(P.get("rain_n", 3000)):
        x, y = random.uniform(-16, 22), random.uniform(-30, 14)
        z = random.uniform(30, 34)
        if any(math.hypot(x - c[0], y - c[1]) < 7.0 for c in CAM_PATH):
            continue
        pts.append((x, y, z))
        vel.append(tuple(dirv * spd)); toff.append(random.uniform(0, LR / spd)); sz.append(random.uniform(0.8, 1.2))
    rain = point_cloud("rain", pts, {"vel": ("FLOAT_VECTOR", vel), "toff": ("FLOAT", toff), "sz": ("FLOAT", sz)})
    ng4 = particle_gn("rain_gn", streak, LR / spd, LR / spd, grav=0.0, vel_gain=(1.0, 0.0), fade=False)
    # 雨絲不要隨機旋轉
    for n in ng4.nodes:
        if n.bl_idname == "FunctionNodeRandomValue":
            n.inputs["Max"].default_value = (0, 0, 0)
    md4 = rain.modifiers.new("rain", "NODES"); md4.node_group = ng4
    amp_keys(rain, md4, ng4, [(1, 0.0), (S + 15, 0.0), (S + 80, 1.0)])
    stat("rain_streaks", len(pts))
    # 閃電：鋸齒折線（遠方海面），只亮 3 格
    bolt_m = mat("bolt", hexc("#e8eeff"), emis=hexc("#dfe8ff"), ek=40.0, wipe=False)
    for bi, (bx, by, f) in enumerate(((-26, 70, FLASHES[0]), (18, 80, FLASHES[1]), (-12, 85, FLASHES[2]), (-30, 75, FLASHES[3]))):
        cu = bpy.data.curves.new(f"bolt{bi}", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.12
        for br in range(3):
            sp = cu.splines.new("POLY")
            p = Vector((bx, by, 60)) if br == 0 else Vector((bx + random.uniform(-3, 3), by, random.uniform(25, 45)))
            seg = []
            n = 16 if br == 0 else 6
            for k in range(n):
                seg.append(p.copy())
                p += Vector((random.uniform(-3.2, 3.2), random.uniform(-1, 1), -(60 if br == 0 else 20) / n))
            sp.points.add(len(seg) - 1)
            for k, q in enumerate(seg):
                sp.points[k].co = (*q, 1)
        ob = bpy.data.objects.new(f"bolt{bi}", cu); C_WORLD.objects.link(ob); cu.materials.append(bolt_m)
        for ff, v in ((1, True), (f - 1, True), (f, False), (f + 2, True), (f + 4, False), (f + 5, True)):
            ob.hide_render = v; ob.keyframe_insert("hide_render", frame=ff)
        stat("lightning_bolts")


# =====================================================================
# 7 燈：旋轉光束（發光錐，加法混合，不用體積）
# =====================================================================
BEAM_W = 2.5    # 度／格（6 秒一圈）


def beam_material():
    m = bpy.data.materials.new("beam")
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        if n.type == "BSDF_PRINCIPLED":
            N.remove(n)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    tc = N.new("ShaderNodeTexCoord"); so = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], so.inputs[0])
    along = math_node(nt, "DIVIDE", so.outputs["X"], 34.0)
    fall = math_node(nt, "POWER", math_node(nt, "SUBTRACT", 1.0, along, clamp=True), 1.6)
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.7
    face = math_node(nt, "POWER", math_node(nt, "SUBTRACT", 1.0, lw.outputs["Facing"], clamp=True), 1.5)
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.35; nz.inputs["Detail"].default_value = 3
    tg = gnode(nt, G_TIME)
    nz.noise_dimensions = "4D"; L.new(math_node(nt, "MULTIPLY", tg.outputs[0], 0.4), nz.inputs["W"])
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    haze = math_node(nt, "ADD", 0.55, math_node(nt, "MULTIPLY", nz.outputs["Fac"], 0.9)) if P.get("beam_noise", False) else 1.0
    lg = gnode(nt, G_LIGHT)
    k = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", fall, face), haze), lg.outputs[0])
    em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.93, 0.78, 1)
    L.new(math_node(nt, "MULTIPLY", k, P.get("beam_k", 1.3)), em.inputs["Strength"])
    tr = N.new("ShaderNodeBsdfTransparent")
    add = N.new("ShaderNodeAddShader")
    L.new(tr.outputs[0], add.inputs[0]); L.new(em.outputs[0], add.inputs[1])
    L.new(add.outputs[0], out.inputs["Surface"])
    try:
        m.surface_render_method = P.get("beam_method", "BLENDED")
    except Exception:
        m.blend_method = "BLEND"
    m.use_backface_culling = False
    try:
        m.use_transparency_overlap = False
    except Exception:
        pass
    return m


def build_beam(cam_xy_at_sweep):
    rot = bpy.data.objects.new("beam_rotor", None); sc.collection.objects.link(rot)
    rot.location = LAMP
    bm = bmesh.new()
    for sgn in (1, -1):
        res = bmesh.ops.create_cone(bm, cap_ends=False, segments=64, radius1=0.35, radius2=4.6, depth=34.0)
        vs = res["verts"]
        bmesh.ops.translate(bm, vec=(0, 0, 17.0), verts=vs)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2 * sgn, 3, "Y"), verts=vs)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(-5) * sgn, 3, "Y"), verts=vs)
    # 前後兩道光：+X 和 -X（各自往下 5 度）
    for v in bm.verts:
        pass
    me = bpy.data.meshes.new("beam"); bm.to_mesh(me); bm.free()
    # 物件座標 X 要沿著光束長度：-X 那道用 |X|
    me.materials.append(beam_material())
    beam = bpy.data.objects.new("beam", me); C_WORLD.objects.link(beam)
    beam.parent = rot
    stat("objects"); stat("faces", len(me.polygons))
    # 光束 -X 那一側的漸層：把材質的 X 改用絕對值
    nt = me.materials[0].node_tree
    so = next(n for n in nt.nodes if n.type == "SEPRGB" or n.bl_idname == "ShaderNodeSeparateXYZ")
    absx = nt.nodes.new("ShaderNodeMath"); absx.operation = "ABSOLUTE"
    lk = next(l for l in nt.links if l.from_node == so and l.from_socket.name == "X")
    dst = lk.to_socket; nt.links.remove(lk)
    nt.links.new(so.outputs["X"], absx.inputs[0]); nt.links.new(absx.outputs[0], dst)
    # 旋轉：在 sweep 格指向鏡頭
    f_sweep = P.get("sweep_frame", 1220)
    a_target = math.degrees(math.atan2(cam_xy_at_sweep[1] - LAMP.y, cam_xy_at_sweep[0] - LAMP.x))
    a0 = a_target - BEAM_W * (f_sweep - T["light"])
    for f in (T["light"], T["end"] + 10):
        rot.rotation_euler = (0, 0, math.radians(a0 + BEAM_W * (f - T["light"])))
        rot.keyframe_insert("rotation_euler", index=2, frame=f)
    linear_keys(rot)
    # 跟著光束轉的聚光燈（照亮雨和浪）
    for sgn in (1, -1):
        sl = bpy.data.lights.new(f"beam_spot{sgn}", "SPOT"); sl.color = (1.0, 0.92, 0.75)
        sl.spot_size = math.radians(16); sl.spot_blend = 0.6; sl.shadow_soft_size = 0.2
        try:
            sl.use_shadow = False
        except Exception:
            pass
        so_ = bpy.data.objects.new(f"beam_spot{sgn}", sl); sc.collection.objects.link(so_)
        so_.parent = rot
        so_.rotation_euler = Vector((sgn, 0, -0.09)).to_track_quat("-Z", "Y").to_euler()
        for f, v in ((1, 0), (T["light"] + 30, 0), (T["light"] + 46, 60000)):
            sl.energy = v; sl.keyframe_insert("energy", frame=f)
    # 燈室裡的點光
    pl = bpy.data.lights.new("lamp", "POINT"); pl.color = (1.0, 0.85, 0.6); pl.shadow_soft_size = 0.3
    pl.use_shadow = False
    plo = bpy.data.objects.new("lamp", pl); plo.location = LAMP; sc.collection.objects.link(plo)
    for f, v in ((1, 0), (LT + 18, 0), (LT + 22, 400), (LT + 26, 30), (LT + 31, 600), (LT + 35, 80), (LT + 44, 900)):
        pl.energy = v; pl.keyframe_insert("energy", frame=f)
    return rot


FINAL_END_CAM = (9.6, -23.5, 6.4)
shots = [
    (1, (12.0, -19.0, 12.5), (0.5, 0, 1.0)),
    (T["tower"] - 20, (14.0, -24.0, 14.0), (0.5, 0, 4.5)),
    (T["tower"] + 90, (11.0, -21.0, 13.0), (0.6, 0, 10.0)),
    (T["detail"], (5.4, -8.6, 18.2), (0.0, 0, 16.0)),
    (T["detail"] + 36, (2.2, -8.8, 17.4), (0.0, 0, 16.2)),
    (T["detail"] + 72, (4.6, -9.0, 7.6), (-0.2, -0.5, 5.2)),
    (T["detail"] + 125, (1.0, -12.5, 8.0), (-1.2, 0.8, 4.8)),
    (T["mat"], (8.5, -15.5, 6.0), (0.5, 0, 6.5)),
    (T["mat"] + 100, (9.5, -17.0, 12.0), (0.5, 0, 11.0)),
    (T["sea"], (13.0, -24.0, 5.0), (1.5, 0, 4.5)),
    (T["sea"] + 110, (15.0, -25.0, 3.6), (2.0, 0, 5.5)),
    (T["storm"] + 40, (11.0, -24.0, 5.5), (2.5, 0, 8.0)),
    (T["light"] - 20, (8.0, -18.0, 9.0), (1.5, 0, 12.0)),
    (T["light"] + 10, (4.6, -7.6, 17.6), (0.0, 0, 16.8)),
    (T["light"] + 120, (6.5, -12.0, 15.0), (1.2, 0, 15.0)),
    (T["final"], (14.0, -33.0, 4.0), (3.0, 0, 8.6)),
    (T["end"], FINAL_END_CAM, (2.8, 0, 10.0)),
]
CAM_PATH = []
for _a, _b in zip(shots, shots[1:]):
    for _k in range(8):
        CAM_PATH.append(Vector(_a[1]).lerp(Vector(_b[1]), _k / 8))

# ---------- 建場景 ----------
build_cliff()
build_tower()
build_details()
build_sea()
build_storm_fx()

# ---------- 天空、太陽、閃光 ----------
world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
hz = math_node(world.node_tree, "MULTIPLY", math_node(world.node_tree, "ADD", sp.outputs["Z"], 0.02), 2.2, clamp=True)
day = WN.new("ShaderNodeValToRGB"); e = day.color_ramp.elements
e[0].color = (*hexc("#d8e2ea"), 1); e[1].color = (*hexc("#6f97bf"), 1)
WL.new(hz, day.inputs["Fac"])
# 烏雲：方向向量投影到雲層平面，4D 噪聲隨時間流動
dv = WN.new("ShaderNodeVectorMath"); dv.operation = "DIVIDE"
WL.new(tc.outputs["Generated"], dv.inputs[0])
zz = WN.new("ShaderNodeCombineXYZ")
zc = math_node(world.node_tree, "ADD", math_node(world.node_tree, "MAXIMUM", sp.outputs["Z"], 0.0), 0.12)
for s_ in ("X", "Y", "Z"):
    WL.new(zc, zz.inputs[s_])
WL.new(zz.outputs[0], dv.inputs[1])
cn = WN.new("ShaderNodeTexNoise"); cn.noise_dimensions = "4D"; cn.inputs["Scale"].default_value = 0.85
cn.inputs["Detail"].default_value = 7; cn.inputs["Roughness"].default_value = 0.62
WL.new(dv.outputs[0], cn.inputs["Vector"])
tgw = gnode(world.node_tree, G_TIME); WL.new(math_node(world.node_tree, "MULTIPLY", tgw.outputs[0], 0.05), cn.inputs["W"])
storm = WN.new("ShaderNodeValToRGB"); e = storm.color_ramp.elements
e[0].position, e[0].color = 0.38, (*hexc("#1b1f27"), 1)
e[1].position, e[1].color = 0.68, (*hexc("#59606c"), 1)
WL.new(cn.outputs["Fac"], storm.inputs["Fac"])
hor = WN.new("ShaderNodeMix"); hor.data_type = "RGBA"      # 地平線附近亮一點（海天交界）
WL.new(math_node(world.node_tree, "SUBTRACT", 1.0, math_node(world.node_tree, "MULTIPLY", sp.outputs["Z"], 6.0), clamp=True),
       hor.inputs["Factor"])
WL.new(storm.outputs["Color"], hor.inputs["A"]); hor.inputs["B"].default_value = (*hexc("#3c4652"), 1)
mix = WN.new("ShaderNodeMix"); mix.data_type = "RGBA"
WL.new(day.outputs["Color"], mix.inputs["A"]); WL.new(hor.outputs["Result"], mix.inputs["B"])
WL.new(mix.outputs["Result"], bg.inputs["Color"])
fac = mix.inputs["Factor"]
for f, v in ((1, 0.0), (T["storm"], 0.0), (T["storm"] + 100, 1.0)):
    fac.default_value = v; fac.keyframe_insert("default_value", frame=f)
str_keys = [(1, 0.9), (T["storm"], 0.9), (T["storm"] + 100, 0.75)]
for fl in FLASHES:
    str_keys += [(fl - 1, 0.6), (fl, 3.5), (fl + 2, 0.9), (fl + 3, 2.6), (fl + 6, 0.6)]
for f, v in sorted(str_keys):
    bg.inputs["Strength"].default_value = v; bg.inputs["Strength"].keyframe_insert("default_value", frame=f)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(3)
sun.rotation_euler = Vector((-0.55, 0.6, -0.6)).to_track_quat("-Z", "Y").to_euler()
for f, en, col in ((1, 3.4, (1, 0.96, 0.9)), (T["storm"], 3.4, (1, 0.96, 0.9)), (T["storm"] + 100, 0.9, (0.7, 0.8, 1.0))):
    sun.data.energy = en; sun.data.keyframe_insert("energy", frame=f)
    sun.data.color = col; sun.data.keyframe_insert("color", frame=f)
flash = bpy.data.objects.new("flash", bpy.data.lights.new("flash", "SUN")); sc.collection.objects.link(flash)
flash.data.use_shadow = False; flash.data.color = (0.8, 0.86, 1.0); flash.rotation_euler = Vector((0.2, -0.9, -0.5)).to_track_quat("-Z", "Y").to_euler()
fk = [(1, 0.0)]
for fl in FLASHES:
    fk += [(fl - 1, 0.0), (fl, 9.0), (fl + 2, 1.0), (fl + 3, 6.0), (fl + 6, 0.0)]
for f, v in fk:
    flash.data.energy = v; flash.data.keyframe_insert("energy", frame=f)
rim = bpy.data.objects.new("rim", bpy.data.lights.new("rim", "SUN")); sc.collection.objects.link(rim)
rim.data.use_shadow = False; rim.data.color = (0.6, 0.72, 1.0); rim.rotation_euler = Vector((-0.6, -0.8, -0.35)).to_track_quat("-Z", "Y").to_euler()
for f, v in ((1, 0.0), (T["storm"], 0.0), (T["storm"] + 100, 2.2)):
    rim.data.energy = v; rim.data.keyframe_insert("energy", frame=f)

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 30)
cam.data.clip_end = 1500
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
sc.camera = cam
for f, loc, t in shots:
    cam.location = loc; cam.keyframe_insert("location", frame=f)
    tgt.location = t; tgt.keyframe_insert("location", frame=f)

build_beam(FINAL_END_CAM)
for _o in list(sc.objects):     # 除錯：關掉某些物件量速度
    if any(_o.name.startswith(k) for k in P.get("kill", [])):
        bpy.data.objects.remove(_o)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.0), ("Strength", 0.5), ("Size", 0.7)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "hit": HIT, "flashes": FLASHES},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "storm_lighthouse.blend"))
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
    import time
    for fr in P.get("preview_frames", [P.get("frame", 1250)]):
        t0 = time.time()
        sc.frame_set(fr)
        if P.get("probe") and OCEAN:
            dg = bpy.context.evaluated_depsgraph_get()
            ev = OCEAN["ob"].evaluated_get(dg)
            zs = [v.co.z for v in ev.data.vertices]
            print("OCEANZ", fr, round(min(zs), 2), round(max(zs), 2), len(zs))
        t1 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("FRAMETIME", fr, round(time.time() - t0, 2), "eval", round(t1 - t0, 2))
print("DONE")
