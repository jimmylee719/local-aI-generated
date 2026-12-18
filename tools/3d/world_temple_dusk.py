"""黃昏山寺：全程式生成的 Blender 世界（沒有下載任何模型或貼圖）。
用法：Blender -b --factory-startup -noaudio -P temple_dusk.py -- params.json outdir
params: stage(1-7) w h samples frame(單張) anim(true=渲整段) frames[f0,f1] save_blend
stage：1 粗模 2 細模 3 材質 4 草 5 櫻花 6 黃昏光 7 生命（鹿、兔、螢火蟲、花瓣）
"""
import bpy, bmesh, math, random, json, sys, os
from mathutils import Vector, Matrix, Euler, noise

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
STAGE = int(P.get("stage", 7))
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
F0, F1 = P.get("frames", [1, 144])
sc.frame_start, sc.frame_end = F0, F1

RUN, RISE, NSTEP, HALFW = 0.45, 0.25, 29, 1.7
TOPY, TOPZ = NSTEP * RUN, NSTEP * RISE
PAG = Vector((2.7, 19.0, TOPZ))
STATS = {}
EMIT = []          # (socket, 黃昏時的值)：stage<6 設 0
TAG = {}           # obj -> 出現的 stage
MODSTAGE = []      # (modifier, stage)


def stat(k, n):
    STATS[k] = STATS.get(k, 0) + n


def hexc(h):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def coll(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


C_WORLD, C_SRC = coll("world"), coll("sources")
C_SRC.hide_render = True
C_SRC.hide_viewport = True


def smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def ramp(y):
    return max(0.0, min(TOPZ, y / TOPY * TOPZ))


def terrain_z(x, y):
    ax = abs(x)
    side = 0.04 * max(0.0, ax - 2.1) ** 1.5
    back = 0.03 * max(0.0, y - 30) ** 1.6
    n = noise.noise(Vector((x * 0.11, y * 0.11, 0.3))) * 0.7 + noise.noise(Vector((x * 0.45, y * 0.45, 1.7))) * 0.12
    corridor = 1 - smoothstep(1.9, 3.6, ax)
    d = ((x - PAG.x) ** 2 + (y - PAG.y) ** 2) ** 0.5
    flat = 1 - smoothstep(5.0, 8.0, d)
    return ramp(y) - 0.14 * corridor + (side + back + n * (1 - corridor)) * (1 - flat)


# ---------------- 材質 ----------------
def new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    return m


def bsdf(m):
    return next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def mat_p(name, col, rough=0.6, emis=None, es=0.0, metal=0.0):
    m = new_mat(name)
    b = bsdf(m)
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emis:
        b.inputs["Emission Color"].default_value = (*emis, 1)
        b.inputs["Emission Strength"].default_value = es
        EMIT.append((b.inputs["Emission Strength"], es))
    return m


def mat_noise(name, c1, c2, scale=3.0, rough=0.85, moss=None, bump=0.25, coord="Object"):
    """石頭／樹皮：雜訊混色＋凹凸；moss 給顏色就在凹處長青苔（AO）。"""
    m = new_mat(name)
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = bsdf(m)
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 8
    L.new(tc.outputs[coord], nz.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (*c1, 1)
    cr.color_ramp.elements[1].color = (*c2, 1)
    L.new(nz.outputs["Fac"], cr.inputs["Fac"])
    col = cr.outputs["Color"]
    if moss:
        ao = N.new("ShaderNodeAmbientOcclusion")
        ao.inputs["Distance"].default_value = 0.4
        inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        L.new(ao.outputs["AO"], inv.inputs[1])
        nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = scale * 2.3
        L.new(tc.outputs[coord], nz2.inputs["Vector"])
        mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
        L.new(inv.outputs[0], mul.inputs[0]); L.new(nz2.outputs["Fac"], mul.inputs[1])
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.05; mr.inputs["From Max"].default_value = 0.35
        L.new(mul.outputs[0], mr.inputs["Value"])
        mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
        L.new(mr.outputs["Result"], mix.inputs["Factor"])
        L.new(col, mix.inputs["A"])
        mix.inputs["B"].default_value = (*moss, 1)
        col = mix.outputs["Result"]
    L.new(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump
    nz3 = N.new("ShaderNodeTexNoise"); nz3.inputs["Scale"].default_value = scale * 6
    L.new(tc.outputs[coord], nz3.inputs["Vector"])
    L.new(nz3.outputs["Fac"], bp.inputs["Height"])
    L.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def mat_random(name, cols, rough=0.6, emis_k=0.0, sss=0.0):
    """每個實例（GN instance）用 Object Info 的 Random 從 cols 挑色。"""
    m = new_mat(name)
    nt = m.node_tree; N, L = nt.nodes, nt.links
    b = bsdf(m)
    oi = N.new("ShaderNodeObjectInfo")
    cr = N.new("ShaderNodeValToRGB")
    els = cr.color_ramp.elements
    for i, c in enumerate(cols):
        if i < 2:
            els[i].position = i / max(1, len(cols) - 1)
            els[i].color = (*c, 1)
        else:
            e = els.new(i / (len(cols) - 1)); e.color = (*c, 1)
    if len(cols) > 2:
        els[1].position = 1 / (len(cols) - 1)
    L.new(oi.outputs["Random"], cr.inputs["Fac"])
    L.new(cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    if emis_k:
        L.new(cr.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emis_k
        EMIT.append((b.inputs["Emission Strength"], emis_k))
    if sss:
        try:
            b.inputs["Subsurface Weight"].default_value = sss
        except KeyError:
            pass
    return m


def mat_emit(name, col, strength):
    m = new_mat(name)
    nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        if n.type == "BSDF_PRINCIPLED":
            N.remove(n)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    e = N.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*col, 1)
    e.inputs["Strength"].default_value = strength
    L.new(e.outputs[0], out.inputs["Surface"])
    return m


M = {}
M["stone"] = mat_noise("stone", hexc("#4f4b47"), hexc("#9a9184"), 1.6, moss=hexc("#56652f"))
M["curb"] = mat_noise("curb", hexc("#5d5952"), hexc("#8e877d"), 3.0, moss=hexc("#46552a"))
M["ground"] = mat_noise("ground", hexc("#3b3524"), hexc("#55502f"), 0.6, rough=0.95, bump=0.1)
M["bark"] = mat_noise("bark", hexc("#2a1c16"), hexc("#4a3426"), 6.0, rough=0.9, bump=0.6)
M["red"] = mat_p("vermilion", hexc("#a8321f"), 0.45)
M["plaster"] = mat_p("plaster", hexc("#e2d6bd"), 0.8)
M["darkwood"] = mat_p("darkwood", hexc("#33221a"), 0.7)
M["gold"] = mat_p("gold", hexc("#caa24c"), 0.3, metal=1.0)
M["window"] = mat_p("window", hexc("#f0b36a"), 0.5, emis=hexc("#ffb060"), es=6.0)
M["glow"] = mat_p("lantern_glow", hexc("#ffcf8a"), 0.5, emis=hexc("#ff9a40"), es=14.0)
# 屋瓦：波紋＝一排排瓦
m = new_mat("roof_tiles"); nt = m.node_tree; b = bsdf(m)
tc = nt.nodes.new("ShaderNodeTexCoord"); wv = nt.nodes.new("ShaderNodeTexWave")
wv.inputs["Scale"].default_value = 5.0
nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
cr = nt.nodes.new("ShaderNodeValToRGB")
cr.color_ramp.elements[0].color = (*hexc("#23262e"), 1); cr.color_ramp.elements[1].color = (*hexc("#4a4f5c"), 1)
nt.links.new(wv.outputs["Fac"], cr.inputs["Fac"]); nt.links.new(cr.outputs["Color"], b.inputs["Base Color"])
bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.5
nt.links.new(wv.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
b.inputs["Roughness"].default_value = 0.55
M["roof"] = m
M["blossom"] = mat_random("blossom", [hexc("#fbe3ea"), hexc("#f6bfd0"), hexc("#ee9db9"), hexc("#fff4f6")], 0.5, emis_k=0.12, sss=0.3)
M["clump"] = mat_p("blossom_fill", hexc("#a8607a"), 0.85)
M["grass"] = mat_random("grass", [hexc("#4c6e2c"), hexc("#73903a"), hexc("#98a24a"), hexc("#5d8232")], 0.7, sss=0.2)
# 草：根部深、尖端亮（實例本身的座標 z）
_g = M["grass"]; _N, _L = _g.node_tree.nodes, _g.node_tree.links; _b = bsdf(_g)
_tc = _N.new("ShaderNodeTexCoord"); _sp = _N.new("ShaderNodeSeparateXYZ"); _L.new(_tc.outputs["Object"], _sp.inputs[0])
_mr = _N.new("ShaderNodeMapRange"); _mr.inputs["From Min"].default_value = 0.0; _mr.inputs["From Max"].default_value = 0.27
_L.new(_sp.outputs["Z"], _mr.inputs["Value"])
_mx = _N.new("ShaderNodeMix"); _mx.data_type = "RGBA"; _mx.blend_type = "MULTIPLY"
_L.new(_mr.outputs["Result"], _mx.inputs["Factor"])
_src = _b.inputs["Base Color"].links[0].from_socket
_mx2 = _N.new("ShaderNodeMix"); _mx2.data_type = "RGBA"
_L.new(_mr.outputs["Result"], _mx2.inputs["Factor"])
_dk = _N.new("ShaderNodeMix"); _dk.data_type = "RGBA"; _dk.blend_type = "MULTIPLY"; _dk.inputs["Factor"].default_value = 1.0
_L.new(_src, _dk.inputs["A"]); _dk.inputs["B"].default_value = (0.25, 0.3, 0.2, 1)
_lt = _N.new("ShaderNodeMix"); _lt.data_type = "RGBA"; _lt.inputs["Factor"].default_value = 0.35
_L.new(_src, _lt.inputs["A"]); _lt.inputs["B"].default_value = (*hexc("#e0d47a"), 1)
_L.new(_dk.outputs["Result"], _mx2.inputs["A"]); _L.new(_lt.outputs["Result"], _mx2.inputs["B"])
_L.new(_mx2.outputs["Result"], _b.inputs["Base Color"])
M["wild"] = mat_random("wildflower", [hexc("#fff8e8"), hexc("#f3d34a"), hexc("#b9a0e6"), hexc("#fff8e8")], 0.5)
M["petal"] = mat_random("petal", [hexc("#fbd3df"), hexc("#f6b7c9"), hexc("#fff0f4")], 0.5, emis_k=0.15)
M["moon"] = mat_emit("moon", hexc("#fff1d6"), 9.0)
M["clay"] = mat_p("clay", (0.55, 0.55, 0.55), 0.7)


# ---------------- 幾何小工具 ----------------
def link(ob, stage, c=None):
    (c or C_WORLD).objects.link(ob)
    TAG[ob] = stage
    return ob


def bm_obj(name, bm, mat, stage, smooth=False, bevel=0.0):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    if mat:
        me.materials.append(mat)
    if bevel:
        md = ob.modifiers.new("bevel", "BEVEL"); md.width = bevel; md.segments = 2
        md.limit_method = "ANGLE"
    stat("triangles_est", sum(len(p.vertices) - 2 for p in me.polygons))
    return link(ob, stage)


def box(bm, c, s, rz=0.0, rx=0.0, ry=0.0):
    mt = Matrix.Translation(Vector(c)) @ Euler((rx, ry, rz)).to_matrix().to_4x4() @ Matrix.Diagonal((s[0], s[1], s[2], 1))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mt)
    stat("blocks", 1)


def cyl(bm, c, r1, r2, h, seg=16, rz=0.0):
    mt = Matrix.Translation(Vector(c)) @ Euler((0, 0, rz)).to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h, matrix=mt)


def ico(bm, c, r, sub=2, sz=(1, 1, 1)):
    mt = Matrix.Translation(Vector(c)) @ Matrix.Diagonal((sz[0], sz[1], sz[2], 1))
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r, matrix=mt)


# ---------------- 1. 地形 ----------------
def build_terrain():
    xs = [i * 0.5 for i in range(-90, 91)]
    ys = [j * 0.5 for j in range(-30, 101)]
    verts, mask = [], []
    for y in ys:
        for x in xs:
            verts.append((x, y, terrain_z(x, y)))
            inside_stairs = abs(x) < 2.05 and y < TOPY + 1
            near_pag = abs(x - PAG.x) < 4.8 and abs(y - PAG.y) < 4.8
            path = abs(x) < 1.3 and TOPY <= y < PAG.y
            mask.append(0.0 if (inside_stairs or near_pag or path or y > 40) else 1.0)
    nx = len(xs)
    faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i)
             for j in range(len(ys) - 1) for i in range(nx - 1)]
    me = bpy.data.meshes.new("terrain"); me.from_pydata(verts, [], faces)
    a = me.attributes.new("grassmask", "FLOAT", "POINT")
    a.data.foreach_set("value", mask)
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(M["ground"])
    ob = bpy.data.objects.new("terrain", me)
    return link(ob, 1)


def build_stairs():
    bm = bmesh.new(); bc = bmesh.new()
    for i in range(NSTEP):
        top = (i + 1) * RISE + random.uniform(-0.012, 0.012)
        y0, y1 = i * RUN, (i + 1) * RUN
        cuts = sorted(random.uniform(-HALFW + 0.5, HALFW - 0.5) for _ in range(random.choice([1, 2, 2])))
        xs = [-HALFW] + cuts + [HALFW]
        for a, b2 in zip(xs[:-1], xs[1:]):
            box(bm, ((a + b2) / 2, (y0 + y1) / 2 + 0.03, top - 0.6),
                (b2 - a - 0.025, y1 - y0 + 0.06, 1.2), rz=random.uniform(-0.012, 0.012))
        for s in (-1, 1):
            box(bc, (s * (HALFW + 0.17), (y0 + y1) / 2, top - 0.45), (0.34, RUN + 0.01, 1.2),
                rz=random.uniform(-0.01, 0.01))
    stat("steps", NSTEP)
    bm_obj("stairs", bm, M["stone"], 1, bevel=0.025)
    bm_obj("stair_curbs", bc, M["curb"], 1, bevel=0.03)


# ---------------- 塔 ----------------
def roof(bm, cx, cy, zb, R, rise, up=0.5, n=30):
    vv = {}
    for i in range(n + 1):
        for j in range(n + 1):
            x = -R + 2 * R * i / n; y = -R + 2 * R * j / n
            mm = max(abs(x), abs(y)) / R
            z = rise * (1 - mm) ** 1.7 + up * ((abs(x) / R) * (abs(y) / R)) ** 3 + 0.08 * mm ** 6
            vv[i, j] = bm.verts.new((cx + x, cy + y, zb + z))
    for i in range(n):
        for j in range(n):
            bm.faces.new((vv[i, j], vv[i + 1, j], vv[i + 1, j + 1], vv[i, j + 1]))


def build_pagoda():
    cx, cy = PAG.x, PAG.y
    plat, plas, red, dark, win, rf, gold = (bmesh.new() for _ in range(7))
    z = TOPZ
    box(plat, (cx, cy, z + 0.3), (9.0, 9.0, 0.7))
    for k in range(3):     # 平台前的小台階
        box(plat, (cx, cy - 4.5 - 0.25 - k * 0.32, z + 0.6 - 0.17 * (k + 1)), (3.0, 0.34, 0.34))
    z += 0.65
    tiers = [(2.3, 2.6, 3.9, 1.05), (1.85, 2.05, 3.2, 0.9), (1.42, 1.85, 2.6, 0.8)]
    n_br = 0
    for ti, (s, h, R, rise) in enumerate(tiers):
        box(plas, (cx, cy, z + h / 2), (2 * s, 2 * s, h))
        for px in (-s, -s / 3, s / 3, s):
            for py in (-s, s):
                for (ax, ay) in ((px, py), (py, px)):
                    cyl(red, (cx + ax * 1.01, cy + ay * 1.01, z + h / 2), 0.12, 0.12, h, 12)
        for zz in (z + 0.12, z + h - 0.18):
            for sgn in (-1, 1):
                box(red, (cx, cy + sgn * (s + 0.05), zz), (2 * s + 0.3, 0.14, 0.2))
                box(red, (cx + sgn * (s + 0.05), cy, zz), (0.14, 2 * s + 0.3, 0.2))
        for sgn in (-1, 1):
            for off in (-s / 1.7, s / 1.7):
                box(win, (cx + off, cy + sgn * (s + 0.03), z + h * 0.52), (0.55, 0.06, h * 0.45))
                box(win, (cx + sgn * (s + 0.03), cy + off, z + h * 0.52), (0.06, 0.55, h * 0.45))
        # 斗栱：三層往外伸的木塊
        for k in range(3):
            d = s + 0.18 + k * 0.22
            zz = z + h + 0.02 + k * 0.11
            t = -d
            while t <= d + 1e-6:
                for sgn in (-1, 1):
                    box(dark, (cx + t, cy + sgn * d, zz), (0.13, 0.32, 0.11))
                    box(dark, (cx + sgn * d, cy + t, zz), (0.32, 0.13, 0.11))
                    n_br += 4
                t += 0.25
        if ti > 0:   # 欄杆
            d = s + 0.42
            for sgn in (-1, 1):
                box(red, (cx, cy + sgn * d, z + 0.55), (2 * d, 0.07, 0.07))
                box(red, (cx + sgn * d, cy, z + 0.55), (0.07, 2 * d, 0.07))
                t = -d
                while t <= d + 1e-6:
                    box(red, (cx + t, cy + sgn * d, z + 0.3), (0.06, 0.06, 0.5))
                    box(red, (cx + sgn * d, cy + t, z + 0.3), (0.06, 0.06, 0.5))
                    t += 0.35
            box(dark, (cx, cy, z - 0.03), (2 * d + 0.1, 2 * d + 0.1, 0.12))
        roof(rf, cx, cy, z + h + 0.38, R, rise, up=0.55)
        z = z + h + 0.38 + rise * 0.55
    stat("bracket_pieces", n_br)
    # 相輪（塔頂）
    cyl(gold, (cx, cy, z + 1.4), 0.07, 0.05, 2.8, 12)
    for k in range(7):
        cyl(gold, (cx, cy, z + 0.6 + k * 0.28), 0.26 - k * 0.012, 0.26 - k * 0.012, 0.06, 20)
    ico(gold, (cx, cy, z + 2.9), 0.14, 2)
    bm_obj("pagoda_platform", plat, M["stone"], 1, bevel=0.03)
    bm_obj("pagoda_walls", plas, M["plaster"], 1)
    rob = bm_obj("pagoda_roofs", rf, M["roof"], 1, smooth=True)
    sm = rob.modifiers.new("thick", "SOLIDIFY"); sm.thickness = 0.16; sm.offset = -1
    bm_obj("pagoda_red", red, M["red"], 2, smooth=False)
    bm_obj("pagoda_brackets", dark, M["darkwood"], 2)
    bm_obj("pagoda_windows", win, M["window"], 2)
    bm_obj("pagoda_spire", gold, M["gold"], 2, smooth=True)


# ---------------- 石燈籠 ----------------
LANTERN_POS = [(-2.5, 1.8), (2.5, 1.8), (-2.5, 7.6), (2.5, 7.6),
               (PAG.x - 3.4, PAG.y - 5.6), (PAG.x + 3.4, PAG.y - 5.6)]
LIGHTS = []


def build_lanterns():
    st, gl = bmesh.new(), bmesh.new()
    for (x, y) in LANTERN_POS:
        z = terrain_z(x, y) - 0.05
        if abs(x) < 3 and y < TOPY:
            z = max(z, ramp(y) - 0.1)
        rz = random.uniform(0, 0.5)
        cyl(st, (x, y, z + 0.1), 0.34, 0.3, 0.2, 6, rz)
        cyl(st, (x, y, z + 0.6), 0.09, 0.09, 0.8, 12)
        cyl(st, (x, y, z + 1.04), 0.29, 0.25, 0.1, 6, rz)
        cyl(gl, (x, y, z + 1.25), 0.19, 0.19, 0.32, 6, rz)
        for k in range(6):  # 火袋的石框
            a = rz + k * math.pi / 3
            box(st, (x + 0.2 * math.cos(a), y + 0.2 * math.sin(a), z + 1.25), (0.06, 0.06, 0.34), rz=a)
        cyl(st, (x, y, z + 1.53), 0.46, 0.06, 0.26, 6, rz)
        ico(st, (x, y, z + 1.72), 0.08, 1)
        LIGHTS.append(Vector((x, y, z + 1.25)))
    stat("lanterns", len(LANTERN_POS))
    bm_obj("lanterns_stone", st, M["curb"], 2, bevel=0.01)
    bm_obj("lanterns_glow", gl, M["glow"], 2)


# ---------------- 櫻花樹 ----------------
TREES = [(-4.6, 5.5, 101, 1.15), (4.2, 1.5, 202, 0.9), (-5.2, 14.5, 303, 1.25), (-1.6, 22.5, 404, 1.0)]


def build_tree(name, x, y, seed, sc_):
    rng = random.Random(seed)
    base = Vector((x, y, terrain_z(x, y) - 0.1))
    verts, edges, radii, tips = [], [], [], []

    def add(p, r):
        verts.append(p.copy()); radii.append(r); return len(verts) - 1

    def grow(i0, p, d, L, r, depth):
        cur, q = i0, p.copy()
        for k in range(3):
            d = (d + Vector((rng.uniform(-.28, .28), rng.uniform(-.28, .28), rng.uniform(-.12, .1)))).normalized()
            q = q + d * (L / 3)
            ni = add(q, r * (1 - 0.22 * (k + 1) / 3)); edges.append((cur, ni)); cur = ni
        if depth == 0:
            tips.append((q.copy(), d.copy())); return
        nch = 2 if depth > 3 else rng.choice([2, 3, 3])
        for c in range(nch):
            ang = 2 * math.pi * c / nch + rng.uniform(-.7, .7)
            out = Vector((math.cos(ang), math.sin(ang), 0))
            nd = (d * 0.45 + out * 0.85 + Vector((0, 0, 0.18))).normalized()
            grow(cur, q, nd, L * rng.uniform(.62, .8), r * 0.6, depth - 1)
        if depth <= 2:
            tips.append((q.copy(), d.copy()))

    root = add(base, 0.34 * sc_)
    lean = Vector((rng.uniform(-.25, .25), rng.uniform(-.15, .15), 1)).normalized()
    grow(root, base, lean, 2.3 * sc_, 0.3 * sc_, 5)
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], edges, [])
    ob = bpy.data.objects.new(name, me)
    link(ob, 2)
    sk = ob.modifiers.new("skin", "SKIN")
    for i, sv in enumerate(me.skin_vertices[0].data):
        sv.radius = (max(radii[i], 0.02), max(radii[i], 0.02))
        sv.use_root = (i == 0)
    sd = ob.modifiers.new("sub", "SUBSURF"); sd.levels = 1; sd.render_levels = 2
    me.materials.append(M["bark"])
    bm = bmesh.new()
    for (p, d) in tips:
        r = rng.uniform(0.3, 0.55) * sc_
        c0 = p + d * 0.12 + Vector((0, 0, 0.08))
        ico(bm, c0, r, 2, (1, 1, 0.75))
        for _ in range(rng.choice([1, 2, 3])):
            off = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.9, 0.4))) * r * 1.1
            ico(bm, c0 + off, r * rng.uniform(0.45, 0.75), 2, (1, 1, 0.8))
    cl = bm_obj(name + "_blossom", bm, M["clump"], 5, smooth=True)
    stat("clumps", len(tips))
    return cl


# ---------------- 遠山、月亮 ----------------
def build_mountains():
    layers = [(80, 30, 16, "#4f3b5e", 0.9), (115, 44, 26, "#735879", 1.0), (165, 62, 40, "#a07a98", 1.0)]
    for k, (y, base, amp, col, st) in enumerate(layers):
        verts, faces = [], []
        xs = [x * 2.0 for x in range(-110, 111)]
        for x in xs:
            pr = 0.0; f = 0.012; a = 1.0
            for o in range(5):
                pr += a * (1 - abs(noise.noise(Vector((x * f, k * 7.3, o * 3.1)))))
                f *= 2.1; a *= 0.48
            ztop = base + amp * (pr - 1.0)
            verts += [(x, y + k * 3, -20.0), (x, y, ztop)]
        for i in range(len(xs) - 1):
            a0 = 2 * i
            faces.append((a0, a0 + 2, a0 + 3, a0 + 1))
        me = bpy.data.meshes.new(f"mount{k}"); me.from_pydata(verts, [], faces)
        me.materials.append(mat_emit(f"mount{k}", hexc(col), st))
        link(bpy.data.objects.new(f"mountains_{k}", me), 1)


def build_moon(cam_pos):
    R = 3.4
    bm = bmesh.new()
    pts = []
    for k in range(41):
        a = math.radians(-103 + 206 * k / 40)
        pts.append((R * math.cos(a), R * math.sin(a), 0))
    for k in range(31):
        a = math.radians(77 - 154 * k / 30)
        pts.append((-0.45 * R + R * math.cos(a), R * math.sin(a), 0))
    vs = [bm.verts.new(p) for p in pts]
    bm.faces.new(vs)
    ob = bm_obj("moon", bm, M["moon"], 6)
    az, el, dist = math.radians(-9), math.radians(36), 170
    ob.location = cam_pos + Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))) * dist
    ob.rotation_euler = (0, 0, 0)
    return ob


# ---------------- 幾何節點：撒草、撒花 ----------------
def sk_in(node, name, k=0):
    socks = [s for s in node.inputs if s.name == name and getattr(s, "enabled", True) and not getattr(s, "is_unavailable", False)]
    return socks[k]


def sk_out(node, name):
    return [s for s in node.outputs if s.name == name and getattr(s, "enabled", True) and not getattr(s, "is_unavailable", False)][0]


def gn_group(name):
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = ng.nodes.new("NodeGroupInput"); go = ng.nodes.new("NodeGroupOutput")
    return ng, gi, go


def rand(N, dtype, lo, hi, seed):
    rv = N.new("FunctionNodeRandomValue"); rv.data_type = dtype
    sk_in(rv, "Min").default_value = lo
    sk_in(rv, "Max").default_value = hi
    sk_in(rv, "Seed").default_value = seed
    return sk_out(rv, "Value")


def gn_scatter(target, name, items, keep=True, mask=None, stage=4):
    """items: [(instance_obj, density, smin, smax, tilt, full_rot, seed)]"""
    ng, gi, go = gn_group(name)
    N, L = ng.nodes, ng.links
    join = N.new("GeometryNodeJoinGeometry")
    if keep:
        L.new(gi.outputs[0], join.inputs[0])
    for (inst, dens, smin, smax, tilt, full, seed) in items:
        dist = N.new("GeometryNodeDistributePointsOnFaces"); dist.distribute_method = "RANDOM"
        sk_in(dist, "Density").default_value = dens
        sk_in(dist, "Seed").default_value = seed
        L.new(gi.outputs[0], dist.inputs["Mesh"])
        if mask:
            na = N.new("GeometryNodeInputNamedAttribute"); na.data_type = "FLOAT"
            na.inputs["Name"].default_value = mask
            cp = N.new("FunctionNodeCompare"); cp.data_type = "FLOAT"; cp.operation = "GREATER_THAN"
            L.new(sk_out(na, "Attribute"), sk_in(cp, "A")); sk_in(cp, "B").default_value = 0.5
            L.new(cp.outputs["Result"], dist.inputs["Selection"])
        oi = N.new("GeometryNodeObjectInfo"); oi.transform_space = "ORIGINAL"
        oi.inputs["Object"].default_value = inst
        iop = N.new("GeometryNodeInstanceOnPoints")
        L.new(dist.outputs["Points"], iop.inputs["Points"])
        L.new(oi.outputs["Geometry"], iop.inputs["Instance"])
        if full:
            rot = rand(N, "FLOAT_VECTOR", (0, 0, 0), (6.283, 6.283, 6.283), seed + 11)
        else:
            rot = rand(N, "FLOAT_VECTOR", (-tilt, -tilt, 0), (tilt, tilt, 6.283), seed + 11)
        L.new(rot, iop.inputs["Rotation"])
        L.new(rand(N, "FLOAT", smin, smax, seed + 23), iop.inputs["Scale"])
        L.new(iop.outputs["Instances"], join.inputs[0])
    L.new(join.outputs[0], go.inputs[0])
    md = target.modifiers.new(name, "NODES"); md.node_group = ng
    MODSTAGE.append((md, stage))
    return md


def src_mesh(name, verts, faces, mat):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); C_SRC.objects.link(ob)
    return ob


def blade_src():
    v = [(-0.014, 0, 0), (0.014, 0, 0), (-0.008, 0.012, 0.13), (0.008, 0.012, 0.13), (0, 0.04, 0.27)]
    return src_mesh("blade", v, [(0, 1, 3, 2), (2, 3, 4)], M["grass"])


def flower_src(name, r, mat, petals=5):
    v = [(0, 0, 0)]
    n = petals * 2
    for k in range(n):
        a = 2 * math.pi * k / n
        rr = r if k % 2 == 0 else r * 0.45
        v.append((rr * math.cos(a), rr * math.sin(a), 0.004 * (k % 2)))
    f = [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]
    return src_mesh(name, v, f, mat)


def wild_src():
    bm = bmesh.new()
    box(bm, (0, 0, 0.07), (0.006, 0.006, 0.14))
    ico(bm, (0, 0, 0.15), 0.018, 1)
    STATS["blocks"] -= 1
    me = bpy.data.meshes.new("wild"); bm.to_mesh(me); bm.free()
    me.materials.append(M["wild"])
    ob = bpy.data.objects.new("wild", me); C_SRC.objects.link(ob)
    return ob


# ---------------- 生命：鹿、兔 ----------------
def skin_obj(name, pts, edges, radii, mat, parent, levels=2):
    me = bpy.data.meshes.new(name); me.from_pydata(pts, edges, [])
    ob = bpy.data.objects.new(name, me)
    link(ob, 7); ob.parent = parent
    ob.modifiers.new("skin", "SKIN")
    for i, sv in enumerate(me.skin_vertices[0].data):
        sv.radius = (radii[i], radii[i])
        sv.use_root = (i == 0)
    sd = ob.modifiers.new("sub", "SUBSURF"); sd.levels = 1; sd.render_levels = levels
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    return ob


def deer_mat():
    m = new_mat("deer"); nt = m.node_tree; N, L = nt.nodes, nt.links; b = bsdf(m)
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])
    geo = N.new("ShaderNodeNewGeometry"); sn = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Normal"], sn.inputs[0])
    belly = N.new("ShaderNodeMapRange")
    belly.inputs["From Min"].default_value = -0.1; belly.inputs["From Max"].default_value = -0.6
    L.new(sn.outputs["Z"], belly.inputs["Value"])
    m1 = N.new("ShaderNodeMix"); m1.data_type = "RGBA"
    m1.inputs["A"].default_value = (*hexc("#7b4a27"), 1); m1.inputs["B"].default_value = (*hexc("#d9b98f"), 1)
    L.new(belly.outputs["Result"], m1.inputs["Factor"])
    vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 16
    L.new(tc.outputs["Object"], vo.inputs["Vector"])
    spot = N.new("ShaderNodeMath"); spot.operation = "LESS_THAN"; spot.inputs[1].default_value = 0.13
    L.new(vo.outputs["Distance"], spot.inputs[0])
    hi = N.new("ShaderNodeMapRange"); hi.inputs["From Min"].default_value = 0.85; hi.inputs["From Max"].default_value = 0.95
    L.new(sep.outputs["Z"], hi.inputs["Value"])
    up = N.new("ShaderNodeMapRange"); up.inputs["From Min"].default_value = 0.2; up.inputs["From Max"].default_value = 0.6
    L.new(sn.outputs["Z"], up.inputs["Value"])
    k1 = N.new("ShaderNodeMath"); k1.operation = "MULTIPLY"; L.new(spot.outputs[0], k1.inputs[0]); L.new(hi.outputs["Result"], k1.inputs[1])
    k2 = N.new("ShaderNodeMath"); k2.operation = "MULTIPLY"; L.new(k1.outputs[0], k2.inputs[0]); L.new(up.outputs["Result"], k2.inputs[1])
    neck = N.new("ShaderNodeMapRange"); neck.inputs["From Min"].default_value = 1.15; neck.inputs["From Max"].default_value = 1.25
    L.new(sep.outputs["Z"], neck.inputs["Value"])
    k3 = N.new("ShaderNodeMath"); k3.operation = "SUBTRACT"; L.new(k2.outputs[0], k3.inputs[0]); L.new(neck.outputs["Result"], k3.inputs[1])
    k3.use_clamp = True
    m2 = N.new("ShaderNodeMix"); m2.data_type = "RGBA"
    L.new(k3.outputs[0], m2.inputs["Factor"]); L.new(m1.outputs["Result"], m2.inputs["A"])
    m2.inputs["B"].default_value = (*hexc("#efe2c8"), 1)
    hoof = N.new("ShaderNodeMapRange"); hoof.inputs["From Min"].default_value = 0.16; hoof.inputs["From Max"].default_value = 0.08
    L.new(sep.outputs["Z"], hoof.inputs["Value"])
    m3 = N.new("ShaderNodeMix"); m3.data_type = "RGBA"
    L.new(hoof.outputs["Result"], m3.inputs["Factor"]); L.new(m2.outputs["Result"], m3.inputs["A"])
    m3.inputs["B"].default_value = (*hexc("#1f1712"), 1)
    L.new(m3.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.75
    try:
        b.inputs["Sheen Weight"].default_value = 0.4
    except KeyError:
        pass
    return m


def build_stag():
    root = bpy.data.objects.new("stag", None); link(root, 7)
    k = 9
    root.location = (-0.55, k * RUN + RUN / 2 + 0.02, (k + 1) * RISE)
    root.rotation_euler = (0, 0, math.radians(200))
    pts, rad, ed = [], [], []

    def a(p, r, parent=None):
        pts.append(p); rad.append(r)
        i = len(pts) - 1
        if parent is not None:
            ed.append((parent, i))
        return i
    Hh = a((-0.5, 0, 1.02), .19); Mm = a((-0.05, 0, 1.0), .215, Hh); Cc = a((0.38, 0, 1.04), .2, Mm)
    N1 = a((0.56, 0.06, 1.3), .12, Cc); N2 = a((0.63, 0.15, 1.52), .095, N1)
    Hd = a((0.65, 0.23, 1.62), .1, N2); Sn = a((0.73, 0.37, 1.55), .062, Hd); a((0.77, 0.44, 1.52), .042, Sn)
    for s in (-1, 1):
        f0 = a((0.36, s * 0.1, 0.9), .08, Cc); f1 = a((0.38, s * 0.11, 0.52), .05, f0)
        f2 = a((0.37, s * 0.11, 0.2), .036, f1); a((0.39, s * 0.11, 0.02), .033, f2)
        b0 = a((-0.48, s * 0.11, 0.9), .12, Hh); b1 = a((-0.6, s * 0.11, 0.6), .07, b0)
        b2 = a((-0.48, s * 0.11, 0.28), .038, b1); a((-0.5, s * 0.11, 0.02), .033, b2)
    t1 = a((-0.7, 0, 1.06), .05, Hh); a((-0.75, 0, 0.97), .034, t1)
    body = skin_obj("stag_body", pts, ed, rad, deer_mat(), root)
    stat("stag_parts", 1)
    hd, sn = Vector((0.65, 0.23, 1.62)), Vector((0.73, 0.37, 1.55))
    fwd = (sn - hd).normalized(); upv = Vector((0, 0, 1)); side = fwd.cross(upv).normalized()
    # 鹿角
    bone = mat_p("antler", hexc("#d9cbaa"), 0.6)
    for s in (-1, 1):
        P0 = hd + side * s * 0.055 + upv * 0.07
        A1 = P0 + upv * 0.2 + side * s * 0.09 - fwd * 0.06
        A2 = A1 + upv * 0.22 + side * s * 0.11 - fwd * 0.09
        A3 = A2 + upv * 0.2 + side * s * 0.04 - fwd * 0.03
        pts2 = [P0, A1, A1 + fwd * 0.17 + upv * 0.05, A2, A2 + fwd * 0.13 + upv * 0.09, A3, A3 + upv * 0.08 + fwd * 0.06, A3 - fwd * 0.1 + upv * 0.06]
        ed2 = [(0, 1), (1, 2), (1, 3), (3, 4), (3, 5), (5, 6), (5, 7)]
        r2 = [.032, .026, .014, .022, .013, .016, .01, .01]
        skin_obj(f"antler_{s}", [tuple(p) for p in pts2], ed2, r2, bone, root, levels=1)
    # 耳朵、眼睛、眼皮
    earm = mat_p("deer_ear", hexc("#6e4326"), 0.8)
    eyem = mat_p("eye", (0.01, 0.01, 0.01), 0.08)
    lidm = mat_p("lid", hexc("#6e4326"), 0.8)
    STAG = {"root": root}
    for s in (-1, 1):
        bm = bmesh.new(); ico(bm, (0, 0, 0.07), 0.07, 2, (0.45, 0.25, 1.0))
        ear = bm_obj(f"ear_{s}", bm, earm, 7, smooth=True)
        ear.parent = root
        ear.location = hd + side * s * 0.09 + upv * 0.06 - fwd * 0.04
        ear.rotation_euler = (s * 1.1, -0.4, math.atan2(side.y, side.x))
        STAG[f"ear{s}"] = ear
        ep = hd + fwd * 0.045 + side * s * 0.078 + upv * 0.025
        bm = bmesh.new(); ico(bm, (0, 0, 0), 0.021, 2)
        e = bm_obj(f"eye_{s}", bm, eyem, 7, smooth=True); e.parent = root; e.location = ep
        bm = bmesh.new(); ico(bm, (0, 0, 0), 0.025, 2)
        lid = bm_obj(f"lid_{s}", bm, lidm, 7, smooth=True); lid.parent = root; lid.location = ep
        STAG[f"lid{s}"] = lid
    return STAG


def build_rabbit():
    root = bpy.data.objects.new("rabbit", None); link(root, 7)
    pts, rad, ed = [], [], []

    def a(p, r, parent=None):
        pts.append(p); rad.append(r)
        i = len(pts) - 1
        if parent is not None:
            ed.append((parent, i))
        return i
    r0 = a((-0.11, 0, 0.12), .1); r1 = a((0.0, 0, 0.13), .09, r0); r2 = a((0.09, 0, 0.17), .065, r1)
    hd = a((0.15, 0, 0.21), .068, r2); a((0.21, 0, 0.195), .034, hd)
    for s in (-1, 1):
        h0 = a((-0.09, s * 0.06, 0.08), .06, r0); a((-0.0, s * 0.06, 0.012), .026, h0)
        f0 = a((0.09, s * 0.04, 0.07), .025, r1); a((0.11, s * 0.04, 0.012), .02, f0)
    a((-0.21, 0, 0.15), .045, r0)
    white = mat_p("rabbit_fur", hexc("#f4f1ec"), 0.7)
    try:
        bsdf(white).inputs["Subsurface Weight"].default_value = 0.2
    except KeyError:
        pass
    skin_obj("rabbit_body", pts, ed, rad, white, root)
    earm = mat_p("rabbit_ear", hexc("#f2c9c9"), 0.6)
    for s in (-1, 1):
        skin_obj(f"rabbit_ear_{s}", [(0.13, s * 0.03, 0.26), (0.11, s * 0.045, 0.35), (0.09, s * 0.05, 0.44)], [(0, 1), (1, 2)],
                 [.022, .024, .012], earm, root, levels=1)
        bm = bmesh.new(); ico(bm, (0.185, s * 0.05, 0.225), 0.012, 2)
        e = bm_obj(f"rabbit_eye_{s}", bm, bpy.data.materials["eye"], 7, smooth=True); e.parent = root
    return root


# ---------------- 生命：螢火蟲、落花（隨時間動） ----------------
def gn_motes(name, inst, count, lo, hi, kind, stage=7):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me); link(ob, stage)
    ng, gi, go = gn_group(name)
    N, L = ng.nodes, ng.links
    pts = N.new("GeometryNodePoints"); pts.inputs["Count"].default_value = count
    pos = rand(N, "FLOAT_VECTOR", lo, hi, 5)
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(pos, sep.inputs[0])
    # 地面坡度：z 加上台階高度
    rp = N.new("ShaderNodeMath"); rp.operation = "MULTIPLY"; rp.inputs[1].default_value = TOPZ / TOPY
    L.new(sep.outputs["Y"], rp.inputs[0])
    rc = N.new("ShaderNodeClamp"); rc.inputs["Min"].default_value = 0; rc.inputs["Max"].default_value = TOPZ
    L.new(rp.outputs[0], rc.inputs["Value"])
    tm = N.new("GeometryNodeInputSceneTime")
    r1 = rand(N, "FLOAT", 0.0, 1.0, 9)
    comb = N.new("ShaderNodeCombineXYZ")
    if kind == "petal":
        H = hi[2] - lo[2]
        m1 = N.new("ShaderNodeMath"); m1.operation = "MULTIPLY_ADD"
        L.new(tm.outputs["Seconds"], m1.inputs[0]); m1.inputs[1].default_value = 0.55
        m2 = N.new("ShaderNodeMath"); m2.operation = "MULTIPLY"; m2.inputs[1].default_value = H
        L.new(r1, m2.inputs[0]); L.new(m2.outputs[0], m1.inputs[2])
        md = N.new("ShaderNodeMath")
        try:
            md.operation = "FLOORED_MODULO"
        except TypeError:
            md.operation = "MODULO"
        L.new(m1.outputs[0], md.inputs[0]); md.inputs[1].default_value = H
        z = N.new("ShaderNodeMath"); z.operation = "SUBTRACT"; z.inputs[0].default_value = hi[2]
        L.new(md.outputs[0], z.inputs[1])
        z2 = N.new("ShaderNodeMath"); z2.operation = "ADD"; L.new(z.outputs[0], z2.inputs[0]); L.new(rc.outputs[0], z2.inputs[1])
        sw = N.new("ShaderNodeMath"); sw.operation = "MULTIPLY_ADD"
        L.new(tm.outputs["Seconds"], sw.inputs[0]); sw.inputs[1].default_value = 1.4
        r20 = N.new("ShaderNodeMath"); r20.operation = "MULTIPLY"; r20.inputs[1].default_value = 40
        L.new(r1, r20.inputs[0]); L.new(r20.outputs[0], sw.inputs[2])
        sn_ = N.new("ShaderNodeMath"); sn_.operation = "SINE"; L.new(sw.outputs[0], sn_.inputs[0])
        sx = N.new("ShaderNodeMath"); sx.operation = "MULTIPLY_ADD"; L.new(sn_.outputs[0], sx.inputs[0])
        sx.inputs[1].default_value = 0.35; L.new(sep.outputs["X"], sx.inputs[2])
        dy = N.new("ShaderNodeMath"); dy.operation = "MULTIPLY_ADD"; L.new(tm.outputs["Seconds"], dy.inputs[0])
        dy.inputs[1].default_value = -0.25; L.new(sep.outputs["Y"], dy.inputs[2])
        L.new(sx.outputs[0], comb.inputs["X"]); L.new(dy.outputs[0], comb.inputs["Y"]); L.new(z2.outputs[0], comb.inputs["Z"])
    else:   # 螢火蟲：4D 雜訊漂移
        z2 = N.new("ShaderNodeMath"); z2.operation = "ADD"; L.new(sep.outputs["Z"], z2.inputs[0]); L.new(rc.outputs[0], z2.inputs[1])
        base = N.new("ShaderNodeCombineXYZ")
        L.new(sep.outputs["X"], base.inputs["X"]); L.new(sep.outputs["Y"], base.inputs["Y"]); L.new(z2.outputs[0], base.inputs["Z"])
        nz = N.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"; nz.inputs["Scale"].default_value = 0.35
        L.new(base.outputs[0], nz.inputs["Vector"])
        w = N.new("ShaderNodeMath"); w.operation = "MULTIPLY"; w.inputs[1].default_value = 0.12
        L.new(tm.outputs["Seconds"], w.inputs[0]); L.new(w.outputs[0], nz.inputs["W"])
        off = N.new("ShaderNodeVectorMath"); off.operation = "SUBTRACT"
        L.new(nz.outputs["Color"], off.inputs[0]); off.inputs[1].default_value = (0.5, 0.5, 0.5)
        sc2 = N.new("ShaderNodeVectorMath"); sc2.operation = "SCALE"; sk_in(sc2, "Scale").default_value = 3.0
        L.new(off.outputs[0], sc2.inputs[0])
        comb = N.new("ShaderNodeVectorMath"); comb.operation = "ADD"
        L.new(base.outputs[0], comb.inputs[0]); L.new(sc2.outputs[0], comb.inputs[1])
    L.new(comb.outputs[0], pts.inputs["Position"])
    oi = N.new("GeometryNodeObjectInfo"); oi.transform_space = "ORIGINAL"; oi.inputs["Object"].default_value = inst
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(pts.outputs[0], iop.inputs["Points"]); L.new(oi.outputs["Geometry"], iop.inputs["Instance"])
    rot = rand(N, "FLOAT_VECTOR", (0, 0, 0), (6.283, 6.283, 6.283), 13)
    if kind == "petal":
        spin = N.new("ShaderNodeVectorMath"); spin.operation = "SCALE"
        spin.inputs[0].default_value = (2.1, 1.3, 0.7)
        L.new(tm.outputs["Seconds"], sk_in(spin, "Scale"))
        rr = N.new("ShaderNodeVectorMath"); rr.operation = "ADD"
        L.new(rot, rr.inputs[0]); L.new(spin.outputs[0], rr.inputs[1]); rot = rr.outputs[0]
    L.new(rot, iop.inputs["Rotation"])
    L.new(iop.outputs["Instances"], go.inputs[0])
    ob.modifiers.new(name, "NODES").node_group = ng
    stat(name, count)
    return ob


def firefly_mat():
    m = new_mat("firefly"); nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        if n.type == "BSDF_PRINCIPLED":
            N.remove(n)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    e = N.new("ShaderNodeEmission"); e.inputs["Color"].default_value = (*hexc("#d8ff6a"), 1)
    oi = N.new("ShaderNodeObjectInfo"); fr = N.new("ShaderNodeValue")
    fr.outputs[0].default_value = 0
    fr.outputs[0].keyframe_insert("default_value", frame=0)
    fr.outputs[0].default_value = 1000
    fr.outputs[0].keyframe_insert("default_value", frame=1000)
    try:
        for fc in m.node_tree.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    except Exception:
        try:
            from bpy_extras import anim_utils
            ad = m.node_tree.animation_data
            cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
            for fc in cb.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
        except Exception as ex:
            print("firefly linear fail", ex)
    m1 = N.new("ShaderNodeMath"); m1.operation = "MULTIPLY"; m1.inputs[1].default_value = 0.16
    L.new(fr.outputs[0], m1.inputs[0])
    m2 = N.new("ShaderNodeMath"); m2.operation = "MULTIPLY_ADD"; m2.inputs[1].default_value = 60
    L.new(oi.outputs["Random"], m2.inputs[0]); L.new(m1.outputs[0], m2.inputs[2])
    s = N.new("ShaderNodeMath"); s.operation = "SINE"; L.new(m2.outputs[0], s.inputs[0])
    mx = N.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; mx.inputs[1].default_value = 0.0; L.new(s.outputs[0], mx.inputs[0])
    pw = N.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 3.0; L.new(mx.outputs[0], pw.inputs[0])
    st = N.new("ShaderNodeMath"); st.operation = "MULTIPLY_ADD"; st.inputs[1].default_value = 60; st.inputs[2].default_value = 4
    L.new(pw.outputs[0], st.inputs[0]); L.new(st.outputs[0], e.inputs["Strength"])
    L.new(e.outputs[0], out.inputs["Surface"])
    return m


# ---------------- 組裝 ----------------
cam_start, cam_end = Vector((0.35, -6.8, 1.75)), Vector((0.15, -3.2, 2.45))
terrain = build_terrain()
build_stairs()
build_pagoda()
build_lanterns()
clumps = [build_tree(f"sakura_{i}", x, y, s, k) for i, (x, y, s, k) in enumerate(TREES)]
build_mountains()
moon = build_moon((cam_start + cam_end) / 2)

blade = blade_src()
wild = wild_src()
flower = flower_src("flower", 0.03, M["blossom"])
petal = flower_src("petal", 0.022, M["petal"], petals=1)
fly = bpy.data.objects.new("fly_src", bpy.data.meshes.new("fly_src"))
bm = bmesh.new(); ico(bm, (0, 0, 0), 0.02, 1); bm.to_mesh(fly.data); bm.free()
fly.data.materials.append(firefly_mat()); C_SRC.objects.link(fly)

gn_scatter(terrain, "grass", [(blade, P.get("grass_density", 42), 0.45, 1.05, 0.35, False, 1),
                              (wild, 0.5, 0.7, 1.3, 0.2, False, 2)], keep=True, mask="grassmask", stage=4)
for cl in clumps:
    gn_scatter(cl, "bloom_" + cl.name, [(flower, P.get("bloom_density", 150), 0.7, 1.3, 0, True, 3)], keep=True, stage=5)

stag = build_stag()
rabbit = build_rabbit()
gn_motes("fireflies", fly, 406, (-7, -3, 0.4), (7, 24, 3.2), "fly")
gn_motes("petals", petal, 1600, (-7, -4, 0), (6, 20, 9), "petal")

# 動畫：鹿眨眼、耳朵、呼吸；兔子跳下台階
for f, sz in ((1, 0.01), (40, 0.01), (42, 1), (45, 0.01), (110, 0.01), (112, 1), (115, 0.01)):
    for s in (-1, 1):
        lid = stag[f"lid{s}"]; lid.scale = (sz, sz, sz); lid.keyframe_insert("scale", frame=f)
for s in (-1, 1):
    ear = stag[f"ear{s}"]; r0 = ear.rotation_euler.copy()
    for f, d in ((1, 0), (60, 0), (64, 0.5), (69, 0), (128, 0), (131, -0.4), (135, 0)):
        ear.rotation_euler = (r0.x + d * s, r0.y, r0.z); ear.keyframe_insert("rotation_euler", frame=f)
root = stag["root"]
for f in range(1, 150, 24):
    root.scale = (1, 1, 1); root.keyframe_insert("scale", frame=f)
    root.scale = (1, 1.012, 1.008); root.keyframe_insert("scale", frame=f + 12)
step0 = 15
rabbit.rotation_euler = (0, 0, math.radians(-95))
for h in range(9):
    k = step0 - h
    f = 1 + h * 17
    pos = Vector((0.75 + 0.05 * math.sin(h), k * RUN + RUN / 2, (k + 1) * RISE))
    nxt = Vector((0.75 + 0.05 * math.sin(h + 1), (k - 1) * RUN + RUN / 2, k * RISE))
    rabbit.location = pos; rabbit.keyframe_insert("location", frame=f)
    rabbit.location = pos; rabbit.keyframe_insert("location", frame=f + 7)
    rabbit.location = (pos + nxt) / 2 + Vector((0, 0, 0.22)); rabbit.keyframe_insert("location", frame=f + 11)
    rabbit.location = nxt; rabbit.keyframe_insert("location", frame=f + 15)

# 相機
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 24)
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = 5.6
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tgt.location = (0.7, 16, 8.6)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
cam.location = cam_start; cam.keyframe_insert("location", frame=F0)
cam.location = cam_end; cam.keyframe_insert("location", frame=F1)
dof_t = bpy.data.objects.new("focus", None); sc.collection.objects.link(dof_t)
dof_t.location = (-0.4, 4.3, 3.4); cam.data.dof.focus_object = dof_t
sc.camera = cam
mc = moon.constraints.new("TRACK_TO"); mc.target = cam; mc.track_axis = "TRACK_Z"; mc.up_axis = "UP_Y"

# 光
world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wn = world.node_tree; WN, WL = wn.nodes, wn.links
bg = next(n for n in WN if n.type == "BACKGROUND")
wout = next(n for n in WN if n.type == "OUTPUT_WORLD")
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
fill = bpy.data.objects.new("moonlight", bpy.data.lights.new("moonlight", "SUN")); sc.collection.objects.link(fill)
lamp_objs = []
for i, p in enumerate(LIGHTS):
    ld = bpy.data.lights.new(f"lantern{i}", "POINT"); ld.energy = 60; ld.color = (1.0, 0.62, 0.32)
    ld.shadow_soft_size = 0.12
    lo = bpy.data.objects.new(f"lantern_light{i}", ld); lo.location = p; sc.collection.objects.link(lo)
    lamp_objs.append(lo)
win_light = bpy.data.lights.new("pagoda_glow", "POINT"); win_light.energy = 400; win_light.color = (1.0, 0.6, 0.3)
win_light.shadow_soft_size = 1.5
wl = bpy.data.objects.new("pagoda_glow", win_light); wl.location = PAG + Vector((0, -4.0, 2.5)); sc.collection.objects.link(wl)

dusk = STAGE >= 6
if dusk:
    tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ")
    WL.new(tc.outputs["Generated"], sp.inputs[0])
    mr = WN.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.05; mr.inputs["From Max"].default_value = 1.25
    WL.new(sp.outputs["Z"], mr.inputs["Value"])
    cr = WN.new("ShaderNodeValToRGB"); el = cr.color_ramp.elements
    el[0].position = 0.0; el[0].color = (*hexc("#ffc28c"), 1)
    el[1].position = 1.0; el[1].color = (*hexc("#12153a"), 1)
    for pos_, col in ((0.1, "#f7a090"), (0.24, "#c67aa6"), (0.42, "#6c5095"), (0.68, "#2a2a63")):
        e = el.new(pos_); e.color = (*hexc(col), 1)
    WL.new(mr.outputs["Result"], cr.inputs["Fac"])
    vo = WN.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 260
    WL.new(tc.outputs["Generated"], vo.inputs["Vector"])
    stv = WN.new("ShaderNodeMapRange"); stv.inputs["From Min"].default_value = 0.06; stv.inputs["From Max"].default_value = 0.0
    WL.new(vo.outputs["Distance"], stv.inputs["Value"])
    hz = WN.new("ShaderNodeMapRange"); hz.inputs["From Min"].default_value = 0.3; hz.inputs["From Max"].default_value = 0.7
    WL.new(sp.outputs["Z"], hz.inputs["Value"])
    stm = WN.new("ShaderNodeMath"); stm.operation = "MULTIPLY"
    WL.new(stv.outputs["Result"], stm.inputs[0]); WL.new(hz.outputs["Result"], stm.inputs[1])
    st2 = WN.new("ShaderNodeMath"); st2.operation = "MULTIPLY"; st2.inputs[1].default_value = 3.0
    WL.new(stm.outputs[0], st2.inputs[0])
    add = WN.new("ShaderNodeMix"); add.data_type = "RGBA"; add.blend_type = "ADD"
    add.inputs["Factor"].default_value = 1.0
    WL.new(cr.outputs["Color"], add.inputs["A"])
    cmb = WN.new("ShaderNodeCombineColor"); WL.new(st2.outputs[0], cmb.inputs[0]); WL.new(st2.outputs[0], cmb.inputs[1]); WL.new(st2.outputs[0], cmb.inputs[2])
    WL.new(cmb.outputs[0], add.inputs["B"])
    WL.new(add.outputs["Result"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = P.get("sky", 1.4)
    if P.get("fog", 0):
        vol = WN.new("ShaderNodeVolumePrincipled")
        vol.inputs["Color"].default_value = (*hexc("#ffd0dc"), 1)
        vol.inputs["Density"].default_value = P.get("fog", 0)
        vol.inputs["Anisotropy"].default_value = 0.4
        WL.new(vol.outputs[0], wout.inputs["Volume"])
        try:
            sc.eevee.volumetric_end = 140
        except Exception:
            pass
    sun.data.energy = 2.2; sun.data.color = (1.0, 0.5, 0.3); sun.data.angle = math.radians(3)
    sun.rotation_euler = Vector((0.45, -1.0, -0.07)).to_track_quat("-Z", "Y").to_euler()
    fill.data.energy = 0.35; fill.data.color = (0.55, 0.62, 1.0)
    fill.rotation_euler = Vector((0.4, 0.5, -1.0)).to_track_quat("-Z", "Y").to_euler()
else:
    bg.inputs["Color"].default_value = (*hexc("#9fb4cf"), 1); bg.inputs["Strength"].default_value = 0.9
    sun.data.energy = 3.5; sun.data.color = (1, 0.97, 0.92); sun.data.angle = math.radians(2)
    sun.rotation_euler = Vector((0.3, 0.6, -0.8)).to_track_quat("-Z", "Y").to_euler()
    fill.hide_render = True
    for lo in lamp_objs + [wl]:
        lo.hide_render = True
    for sock, v in EMIT:
        sock.default_value = 0.0

# 依 stage 顯示
for ob, stg in TAG.items():
    ob.hide_render = stg > STAGE
    ob.hide_viewport = stg > STAGE
for md, stg in MODSTAGE:
    md.show_render = stg <= STAGE
    md.show_viewport = stg <= STAGE
if STAGE <= 2:
    bpy.context.view_layer.material_override = M["clay"]

# 渲染設定
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
try:
    sc.eevee.taa_render_samples = P.get("samples", 24)
except Exception:
    pass
for attr, val in (("use_raytracing", P.get("raytrace", False)), ("shadow_resolution_scale", 1.0)):
    try:
        setattr(sc.eevee, attr, val)
    except Exception:
        pass
r.resolution_x, r.resolution_y = P.get("w", 540), P.get("h", 960)
r.resolution_percentage = 100
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", 0.0)
# 光暈（bloom）：5.x 合成器
if dusk and P.get("bloom", True):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); gl_ = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
        for k, v in (("Type", "Bloom"), ("Threshold", 0.9), ("Strength", 0.5), ("Size", 0.7)):
            try:
                gl_.inputs[k].default_value = v
            except Exception as ex:
                print("glare", k, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

if STAGE >= 4 and P.get("count", True):
    dg = bpy.context.evaluated_depsgraph_get()
    for inst in dg.object_instances:
        if inst.is_instance:
            stat("inst_" + inst.object.name, 1)
print("STATS", json.dumps(STATS))
json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "temple_dusk.blend"))
r.image_settings.file_format = "PNG"
if P.get("anim"):
    for fr in range(F0, F1 + 1):
        sc.frame_set(fr)
        r.filepath = os.path.join(OUT, f"f{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
else:
    sc.frame_set(P.get("frame", 72))
    r.filepath = os.path.join(OUT, f"stage{STAGE}.png")
    bpy.ops.render.render(write_still=True)
print("DONE")
