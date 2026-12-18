"""等角剖面電競小房間（夜）：全程式生成、一層一層「長出來」的 Blender 立體透視模型（逐層搭建短片用）。
沿用 world_cat_street.py 的做法（mat()+WIPE 掃材質、pop() 彈出、bmesh 合併、EEVEE+AgX+Bloom）。
層：1 Shell → 2 Furniture → 3 Electronics → 4 Decor → 5 Materials → 6 Night → 7 Life（貓）→ 8 Final（環繞）。
用法：Blender -b --factory-startup -noaudio -P world_iso_room.py -- params.json outdir
params: w h samples frames[f0,f1] step anim preview_frames pct raytrace save_blend
"""
import bpy, bmesh, math, random, json, sys, os, colorsys
from mathutils import Vector, Matrix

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

T = {"shell": 1, "furn": 140, "elec": 300, "decor": 450, "mat": 590, "night": 730, "life": 900, "final": 1060, "end": 1260}
T.update(P.get("timeline", {}))
W, D, H = 4.0, 4.0, 2.8          # 房間內寬（x）、深（y）、牆高
WT = 0.2                          # 牆厚
STATS = {}
EVENTS = []                       # 音效提示 (格, 說明)


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


def hexc(h):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def coll(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


C_WORLD = coll("room")


def _fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except AttributeError:
        return [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]


def linearize(idb):
    for fc in _fcurves(idb):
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


def key_value(v, pairs):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


G_WIPE, V_WIPE = value_group("WIPE")      # 材質由近到遠掃過（座標 y-x）
G_NIGHT, V_NIGHT = value_group("NIGHT")   # 檯燈、月亮、星星
G_LED, V_LED = value_group("LED")         # 燈條依序掃亮（0→6.2）
G_SCR, V_SCR = value_group("SCREEN")      # 螢幕開機
G_CITY, V_CITY = value_group("CITY")      # 城市窗戶
G_TIME, V_TIME = value_group("TIME")      # 秒

TN = T["night"]
key_value(V_WIPE, [(1, -6.0), (T["mat"] + 5, -6.0), (T["night"] - 15, 6.0)])
key_value(V_NIGHT, [(1, 0.0), (TN + 40, 0.0), (TN + 75, 1.0)])
key_value(V_LED, [(1, 0.0), (TN + 15, 0.0), (TN + 105, 6.2)])
key_value(V_SCR, [(1, 0.0), (TN + 70, 0.0), (TN + 72, 1.0), (TN + 74, 0.15), (TN + 77, 1.0), (TN + 79, 0.5), (TN + 82, 1.0)])
key_value(V_CITY, [(1, 0.0), (TN + 30, 0.0), (TN + 110, 1.0)])
key_value(V_TIME, [(1, 0.0), (1261, 1260 / 24)])
linearize(G_LED); linearize(G_TIME); linearize(G_SCR)
EVENTS += [(TN + 15, "LED strips start sweeping on (electric hum / zip)"), (TN + 45, "desk lamp clicks on"),
           (TN + 70, "monitors flicker on (CRT/boot blip)"), (TN + 95, "PC fans spin up (whirr)")]

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def math_node(N, L, op, a, b=None, clamp=False):
    n = N.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, x in enumerate((a, b)):
        if x is None:
            continue
        if isinstance(x, (int, float)):
            n.inputs[i].default_value = x
        else:
            L.new(x, n.inputs[i])
    return n.outputs[0]


def base_mat(name, col, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    real = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    real.inputs["Roughness"].default_value = rough
    real.inputs["Metallic"].default_value = metal
    if col is not None and not isinstance(col, list):
        real.inputs["Base Color"].default_value = (*col, 1)
    return m, nt, real


def finish(name, m, nt, real):
    """黏土＋掃過：WIPE - (y - x) > 0 的地方換成真材質。"""
    N, L = nt.nodes, nt.links
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    clay = N.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); clay.inputs["Roughness"].default_value = 0.85
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    s = math_node(N, L, "SUBTRACT", sep.outputs["Y"], sep.outputs["X"])
    d = math_node(N, L, "SUBTRACT", gnode(nt, G_WIPE).outputs[0], s)
    k = math_node(N, L, "MULTIPLY", d, 1.5, clamp=True)
    mix = N.new("ShaderNodeMixShader")
    L.new(k, mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


def mat(name, col, rough=0.6, metal=0.0, emis=None, ek=0.0, tex=None, glow=None, coat=0.0):
    if name in M:
        return M[name]
    m, nt, real = base_mat(name, col, rough, metal)
    N, L = nt.nodes, nt.links
    cs = real.inputs["Base Color"]
    if coat:
        try:
            real.inputs["Coat Weight"].default_value = coat
        except Exception:
            pass
    if tex == "wood":       # 木紋：Wave 帶狀＋每塊板子隨機色差
        tc = N.new("ShaderNodeTexCoord")
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 3.0
        wv.inputs["Distortion"].default_value = 6.0; wv.inputs["Detail"].default_value = 3
        L.new(tc.outputs["Object"], wv.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].color = (*[c * 0.72 for c in col], 1); e[1].color = (*col, 1)
        L.new(wv.outputs["Fac"], cr.inputs["Fac"])
        oi = N.new("ShaderNodeObjectInfo")
        hm = N.new("ShaderNodeMix"); hm.data_type = "RGBA"; hm.blend_type = "MULTIPLY"
        L.new(cr.outputs["Color"], hm.inputs["A"])
        rr = N.new("ShaderNodeValToRGB"); e = rr.color_ramp.elements
        e[0].color = (0.8, 0.78, 0.76, 1); e[1].color = (1.08, 1.04, 1.0, 1)
        L.new(oi.outputs["Random"], rr.inputs["Fac"]); L.new(rr.outputs["Color"], hm.inputs["B"])
        hm.inputs["Factor"].default_value = 1.0
        L.new(hm.outputs["Result"], cs)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
        L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "wall":     # 牆面：微微的灰泥起伏
        tc = N.new("ShaderNodeTexCoord")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 6
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.9 for c in col], 1)
        e[1].position, e[1].color = 0.75, (*col, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.04
        L.new(nz.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "fabric":   # 布料：細紋
        tc = N.new("ShaderNodeTexCoord")
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 60.0
        L.new(tc.outputs["Object"], wv.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05
        L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
        real.inputs["Sheen Weight"].default_value = 0.4
    elif tex == "rug":      # 地毯：條紋＋邊框
        tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ")
        L.new(tc.outputs["Generated"], sep.inputs[0])
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "X"
        wv.inputs["Scale"].default_value = 6.0
        L.new(tc.outputs["Generated"], wv.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        e[0].color = (*col, 1); e[1].position = 0.7; e[1].color = (*[c * 0.6 for c in col], 1)
        L.new(wv.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 400
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.3
        L.new(nz.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "calico":   # 三花：白底＋橘、黑斑
        tc = N.new("ShaderNodeTexCoord")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 4.5; nz.inputs["Detail"].default_value = 2
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        e[0].color = (*hexc("#f4efe6"), 1); e[1].position = 0.52; e[1].color = (*hexc("#e38a3a"), 1)
        el = e.new(0.62); el.color = (*hexc("#2b2522"), 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
        real.inputs["Sheen Weight"].default_value = 0.6
    elif tex == "calico2":  # 頭：白＋橘
        tc = N.new("ShaderNodeTexCoord")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 1
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        e[0].color = (*hexc("#f4efe6"), 1); e[1].position = 0.5; e[1].color = (*hexc("#e38a3a"), 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
        real.inputs["Sheen Weight"].default_value = 0.6
    elif tex == "rand" and isinstance(col, list):
        oi = N.new("ShaderNodeObjectInfo")
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        for i, c in enumerate(col):
            el = e[i] if i < 2 else e.new(0)
            el.position, el.color = i / len(col), (*c, 1)
        L.new(oi.outputs["Random"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
    if emis is not None:
        real.inputs["Emission Color"].default_value = (*emis, 1)
        k = math_node(N, L, "MULTIPLY", gnode(nt, glow or G_NIGHT).outputs[0], ek)
        L.new(k, real.inputs["Emission Strength"])
    return finish(name, m, nt, real)


def led_mat(name, idx, axis, ek=6.0, base=(0.05, 0.05, 0.06), dim=0.0):
    """RGB 燈條：LED 值依序掃亮第 idx 條；色相 = 時間＋沿燈條位置，持續循環。"""
    if name in M:
        return M[name]
    m, nt, real = base_mat(name, base, 0.35)
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Generated"], sep.inputs[0])
    u = sep.outputs[axis]
    on = math_node(N, L, "MULTIPLY", math_node(N, L, "SUBTRACT",
                   math_node(N, L, "SUBTRACT", gnode(nt, G_LED).outputs[0], idx), u), 12.0, clamp=True)
    t = math_node(N, L, "MULTIPLY", gnode(nt, G_TIME).outputs[0], 0.22)
    hue = math_node(N, L, "FRACT", math_node(N, L, "ADD", math_node(N, L, "ADD", t, math_node(N, L, "MULTIPLY", u, 0.7)), idx * 0.13))
    cc = N.new("ShaderNodeCombineColor"); cc.mode = "HSV"
    L.new(hue, cc.inputs[0]); cc.inputs[1].default_value = 0.88; cc.inputs[2].default_value = 1.0
    L.new(cc.outputs[0], real.inputs["Emission Color"])
    L.new(math_node(N, L, "ADD", math_node(N, L, "MULTIPLY", on, ek), dim), real.inputs["Emission Strength"])
    return finish(name, m, nt, real)


def led_hue(f, u, idx):
    return (f / 24 * 0.22 + u * 0.7 + idx * 0.13) % 1.0


def screen_mat(name, kind):
    """螢幕畫面：game＝會捲動的山景遊戲畫面；chat＝往上捲的文字列。"""
    m, nt, real = base_mat(name, hexc("#0c0d12"), 0.15)
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Generated"], sep.inputs[0])
    t = gnode(nt, G_TIME).outputs[0]
    if kind == "game":
        wave = math_node(N, L, "MULTIPLY", math_node(N, L, "SINE", math_node(N, L, "ADD", math_node(N, L, "MULTIPLY", sep.outputs["Y"], 13.0),
                                                                            math_node(N, L, "MULTIPLY", t, 2.2))), 0.07)
        wave2 = math_node(N, L, "MULTIPLY", math_node(N, L, "SINE", math_node(N, L, "ADD", math_node(N, L, "MULTIPLY", sep.outputs["Y"], 29.0),
                                                                             math_node(N, L, "MULTIPLY", t, 4.1))), 0.03)
        v = math_node(N, L, "ADD", math_node(N, L, "ADD", sep.outputs["Z"], wave), wave2)
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        e[0].color = (*hexc("#1b6b5a"), 1); e[1].position = 0.32; e[1].color = (*hexc("#2fd0b8"), 1)
        for p_, c_ in ((0.42, "#5a3cc8"), (0.6, "#7d62ff"), (0.8, "#ff7ac8")):
            el = e.new(p_); el.color = (*hexc(c_), 1)
        L.new(v, cr.inputs["Fac"]); col = cr.outputs["Color"]
    else:
        sh = math_node(N, L, "ADD", sep.outputs["Z"], math_node(N, L, "MULTIPLY", t, 0.06))
        cv = N.new("ShaderNodeCombineXYZ"); L.new(sep.outputs["Y"], cv.inputs[0]); L.new(sh, cv.inputs[1])
        br = N.new("ShaderNodeTexBrick"); br.inputs["Scale"].default_value = 9.0
        br.inputs["Color1"].default_value = (*hexc("#69e2ff"), 1); br.inputs["Color2"].default_value = (*hexc("#b98cff"), 1)
        br.inputs["Mortar"].default_value = (*hexc("#14162a"), 1); br.inputs["Mortar Size"].default_value = 0.05
        br.inputs["Brick Width"].default_value = 0.9; br.inputs["Row Height"].default_value = 0.12
        L.new(cv.outputs[0], br.inputs["Vector"]); col = br.outputs["Color"]
    L.new(col, real.inputs["Emission Color"])
    L.new(math_node(N, L, "MULTIPLY", gnode(nt, G_SCR).outputs[0], 3.2), real.inputs["Emission Strength"])
    return finish(name, m, nt, real)


def city_win_mat():
    m, nt, real = base_mat("city_win", hexc("#20223a"), 0.4)
    N, L = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    nz = N.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"; nz.inputs["Scale"].default_value = 9.0
    nz.inputs["Detail"].default_value = 0
    L.new(geo.outputs["Position"], nz.inputs["Vector"])
    L.new(math_node(N, L, "MULTIPLY", gnode(nt, G_TIME).outputs[0], 0.35), nz.inputs["W"])
    thr = math_node(N, L, "SUBTRACT", 1.02, math_node(N, L, "MULTIPLY", gnode(nt, G_CITY).outputs[0], 0.55))
    on = math_node(N, L, "MULTIPLY", math_node(N, L, "SUBTRACT", nz.outputs["Fac"], thr), 30.0, clamp=True)
    real.inputs["Emission Color"].default_value = (*hexc("#ffd98a"), 1)
    L.new(math_node(N, L, "MULTIPLY", on, 6.0), real.inputs["Emission Strength"])
    return finish("city_win", m, nt, real)


def sky_mat():
    m, nt, real = base_mat("sky", hexc("#1a1840"), 1.0)
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].color = (*hexc("#7a4fb8"), 1); e[1].color = (*hexc("#141238"), 1)
    L.new(sep.outputs["Z"], cr.inputs["Fac"])
    vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 26.0
    L.new(tc.outputs["Object"], vo.inputs["Vector"])
    star = math_node(N, L, "MULTIPLY", math_node(N, L, "SUBTRACT", 0.05, vo.outputs["Distance"]), 60.0, clamp=True)
    add = N.new("ShaderNodeMix"); add.data_type = "RGBA"; add.blend_type = "ADD"
    L.new(star, add.inputs["Factor"]); L.new(cr.outputs["Color"], add.inputs["A"]); add.inputs["B"].default_value = (1, 1, 1, 1)
    L.new(add.outputs["Result"], real.inputs["Emission Color"])
    day = math_node(N, L, "ADD", 0.25, math_node(N, L, "MULTIPLY", gnode(nt, G_NIGHT).outputs[0], 1.2))
    L.new(day, real.inputs["Emission Strength"])
    return finish("sky", m, nt, real)


# ---------- 幾何小工具 ----------
def bm_obj(name, bm, material, smooth=False, origin=None, parent=None, coll_=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
    ob = bpy.data.objects.new(name, me)
    if origin is not None:
        ob.location = origin
    me.materials.append(material)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    (coll_ or C_WORLD).objects.link(ob)
    if parent is not None:
        ob.parent = parent
    stat("objects")
    stat("faces", len(me.polygons))
    return ob


def box(bm, c, s, rz=0.0, rx=0.0, ry=0.0):
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    for ang, ax in ((rx, "X"), (ry, "Y"), (rz, "Z")):
        if ang:
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, ax), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


TMP_ME = bpy.data.meshes.new("_tmp")


def rbox(bm, c, s, r=0.02, seg=2, rz=0.0, rx=0.0, ry=0.0):
    """倒角方塊：在暫存 bmesh 倒角、轉好位置，再併進 bm。"""
    t = bmesh.new()
    vs = bmesh.ops.create_cube(t, size=1.0)["verts"]
    bmesh.ops.scale(t, vec=Vector(s), verts=vs)
    r = min(r, min(s) * 0.49)
    bmesh.ops.bevel(t, geom=t.verts[:] + t.edges[:], offset=r, segments=seg, affect="EDGES", profile=0.5)
    for ang, ax in ((rx, "X"), (ry, "Y"), (rz, "Z")):
        if ang:
            bmesh.ops.rotate(t, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, ax), verts=t.verts[:])
    bmesh.ops.translate(t, vec=Vector(c), verts=t.verts[:])
    t.to_mesh(TMP_ME); t.free()
    bm.from_mesh(TMP_ME)


def cyl(bm, c, r1, r2, h, seg=16, axis="Z", rz=0.0):
    vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)["verts"]
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    if rz:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def ico(bm, c, r, sub=2, sz=(1, 1, 1), rot=None):
    vs = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)["verts"]
    bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    if rot:
        for ang, ax in rot:
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, ax), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def torus(bm, c, R, r, axis="X", seg=24, rseg=8, arc=1.0, rot=None):
    vs, ring = [], []
    closed = arc >= 0.999
    n = seg if closed else seg + 1
    for i in range(n):
        a = 2 * math.pi * arc * i / seg
        row = []
        for j in range(rseg):
            b = 2 * math.pi * j / rseg
            p = Vector(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
            row.append(bm.verts.new(p)); vs.append(row[-1])
        ring.append(row)
    for i in range(seg if closed else seg):
        i2 = (i + 1) % n
        for j in range(rseg):
            bm.faces.new((ring[i][j], ring[i2][j], ring[i2][(j + 1) % rseg], ring[i][(j + 1) % rseg]))
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    if rot:
        for ang, ax in rot:
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, ax), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def tube(bm, a, b, r, seg=8):
    a, b = Vector(a), Vector(b); d = b - a
    vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)["verts"]
    q = d.to_track_quat("Z", "Y")
    bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=vs)
    bmesh.ops.translate(bm, vec=(a + b) / 2, verts=vs)
    return vs


# ---------- 彈出動畫 ----------
POPS = []


def pop(ob, f, kind="grow"):
    f = int(f)
    POPS.append((ob, f, kind))
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 1.8), (8, 0.0), (12, 0.08), (16, 0.0)):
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


def window(t0, t1, i, n):
    return t0 + (t1 - t0) * (i / max(1, n - 1))


# =====================================================================
# 1 SHELL：底座、地板、兩面牆（含窗洞）
# =====================================================================
WALL_COL = hexc("#8f88d6")


def build_shell():
    t = T["shell"]
    bm = bmesh.new(); rbox(bm, (W / 2 - 0.1, D / 2 + 0.1, -0.2), (W + 0.5, D + 0.5, 0.3), r=0.06, seg=3)
    base = bm_obj("base", bm, mat("base", hexc("#3a3466"), rough=0.7), origin=(W / 2, D / 2, -0.35))
    pop(base, t + 2, "rise")
    # 地板：16 排木板，每排長短不一（總共數木板數）
    rows = 16
    n_pl = 0
    wood = mat("floor", hexc("#b8835a"), rough=0.55, tex="wood")
    for r in range(rows):
        bm = bmesh.new()
        y0 = r * D / rows
        x = -random.uniform(0, 0.9)
        while x < W:
            ln = random.uniform(0.8, 1.5)
            xa, xb = max(0, x), min(W, x + ln)
            if xb - xa > 0.05:
                rbox(bm, ((xa + xb) / 2, y0 + D / rows / 2, -0.03), (xb - xa - 0.008, D / rows - 0.008, 0.06), r=0.006, seg=1)
                n_pl += 1
            x += ln
        o = bm_obj(f"floor{r}", bm, wood, origin=(W / 2, y0, -0.06))
        pop(o, t + 14 + (rows - 1 - r) * 2.5, "rise")
    stat("floor_planks", n_pl)
    EVENTS.append((t + 14, f"{n_pl} floor planks pop in row by row (wood clacks, 16 rows)"))
    wall_m = mat("wall", WALL_COL, rough=0.85, tex="wall")
    cap_m = mat("wallcap", hexc("#b7b1ec"), rough=0.8)
    # 左牆（x=0），從前往後長
    bm = bmesh.new(); rbox(bm, (-WT / 2, (D + WT) / 2, H / 2), (WT, D + WT, H), r=0.03)
    lw = bm_obj("wall_left", bm, wall_m, origin=(-WT / 2, D / 2, 0)); pop(lw, t + 58, "rise")
    # 後牆（y=D）：窗洞 x 2.0–3.2、z 1.1–2.2，由四塊牆組成
    wx0, wx1, wz0, wz1 = 2.0, 3.2, 1.1, 2.2
    bm = bmesh.new()
    yc = D + WT / 2
    rbox(bm, ((0 + wx0) / 2, yc, H / 2), (wx0, WT, H), r=0.02)
    rbox(bm, ((wx1 + W) / 2, yc, H / 2), (W - wx1, WT, H), r=0.02)
    box(bm, ((wx0 + wx1) / 2, yc, wz0 / 2), (wx1 - wx0 + 0.02, WT, wz0))
    box(bm, ((wx0 + wx1) / 2, yc, (wz1 + H) / 2), (wx1 - wx0 + 0.02, WT, H - wz1))
    bw = bm_obj("wall_back", bm, wall_m, origin=(W / 2, yc, 0)); pop(bw, t + 70, "rise")
    bm = bmesh.new()
    rbox(bm, (-WT / 2, (D + WT) / 2, H + 0.02), (WT + 0.04, D + WT + 0.04, 0.05), r=0.02)
    rbox(bm, ((W - WT) / 2, yc, H + 0.02), (W + WT + 0.04, WT + 0.04, 0.05), r=0.02)
    pop(bm_obj("wall_caps", bm, cap_m, origin=(W / 2, D, H)), t + 92)
    # 踢腳板
    bm = bmesh.new()
    box(bm, (0.01, D / 2, 0.05), (0.02, D, 0.1)); box(bm, (W / 2, D - 0.01, 0.05), (W, 0.02, 0.1))
    pop(bm_obj("baseboard", bm, mat("baseboard", hexc("#e9e4f7"), rough=0.5), origin=(0, D, 0)), t + 100, "rise")
    # 窗框：外框＋中梃＋窗台＋捲簾
    bm = bmesh.new()
    fw = 0.06
    rbox(bm, (wx0 + fw / 2, D + 0.02, (wz0 + wz1) / 2), (fw, 0.14, wz1 - wz0 + 0.12), r=0.012)
    rbox(bm, (wx1 - fw / 2, D + 0.02, (wz0 + wz1) / 2), (fw, 0.14, wz1 - wz0 + 0.12), r=0.012)
    rbox(bm, ((wx0 + wx1) / 2, D + 0.02, wz1 - fw / 2 + 0.06), (wx1 - wx0, 0.14, fw), r=0.012)
    rbox(bm, ((wx0 + wx1) / 2, D + 0.06, (wz0 + wz1) / 2), (0.035, 0.05, wz1 - wz0), r=0.008)
    rbox(bm, ((wx0 + wx1) / 2, D - 0.06, wz0 - 0.02), (wx1 - wx0 + 0.24, 0.2, 0.05), r=0.015)   # 窗台
    for k in range(3):   # 窗台下支架
        rbox(bm, (wx0 + 0.1 + k * (wx1 - wx0 - 0.2) / 2, D - 0.06, wz0 - 0.08), (0.03, 0.12, 0.08), r=0.008)
    wf = bm_obj("window_frame", bm, mat("woodframe", hexc("#a0704a"), rough=0.5, tex="wood"), origin=((wx0 + wx1) / 2, D, wz0))
    pop(wf, t + 110)
    bm = bmesh.new()
    cyl(bm, ((wx0 + wx1) / 2, D - 0.05, wz1 + 0.04), 0.055, 0.055, wx1 - wx0 + 0.1, seg=20, axis="X")
    for k in range(5):   # 半放下的百葉
        box(bm, ((wx0 + wx1) / 2, D - 0.04, wz1 - 0.03 - k * 0.035), (wx1 - wx0 - 0.04, 0.012, 0.022), rx=0.35)
    cyl(bm, (wx1 - 0.08, D - 0.08, wz1 - 0.35), 0.006, 0.006, 0.6, seg=6)   # 拉繩
    pop(bm_obj("blind", bm, mat("blind", hexc("#d9d5ee"), rough=0.6), origin=((wx0 + wx1) / 2, D, wz1)), t + 122, "drop")
    EVENTS.append((t + 58, "left wall rises (deep whoosh)")); EVENTS.append((t + 70, "back wall with window cut-out rises (whoosh)"))


# =====================================================================
# 2 FURNITURE：書桌、電競椅、床（床墊、枕頭、垂墜毯子）、層架、地毯
# =====================================================================
DESK = dict(x0=0.0, x1=0.72, y0=1.2, y1=3.9, top=0.76)
BED = dict(x0=1.95, x1=3.95, y0=2.5, y1=3.98)
BED_TOP = 0.55


def blanket_bm():
    """毯子：蓋住床的左半，從床的正面與左端垂下來（高度函數＋皺褶）。"""
    bm = bmesh.new()
    xa, xb, ya, yb = 1.62, 2.95, 2.12, 3.95
    nx, ny = 34, 44
    top = BED_TOP + 0.035
    grid = []
    for i in range(nx + 1):
        row = []
        for j in range(ny + 1):
            u, v = xa + (xb - xa) * i / nx, ya + (yb - ya) * j / ny
            dx = max(0.0, BED["x0"] + 0.06 - u)       # 超出床左端多少
            dy = max(0.0, BED["y0"] + 0.06 - v)       # 超出床正面多少
            d = math.hypot(dx, dy)
            wr = 0.006 * math.sin(u * 11 + v * 5) + 0.004 * math.sin(v * 17 - u * 3)
            if d <= 0:
                p = Vector((u, v, top + wr + 0.03 * math.exp(-((u - 2.55) ** 2) * 30)))   # 摺邊隆起
            else:
                bend = 0.09
                if d < bend:   # 圓弧轉角
                    ang = d / bend * (math.pi / 2)
                    out = bend * math.sin(ang); down = bend * (1 - math.cos(ang))
                else:
                    out = bend; down = bend + (d - bend)
                nxv, nyv = (dx / d, dy / d) if d > 1e-6 else (0, 0)
                ex = u + dx - nxv * out
                ey = v + dy - nyv * out
                sway = 0.015 * math.sin((u if dy > dx else v) * 17) * min(1, down * 3)
                p = Vector((ex - nxv * sway * 0.6, ey - nyv * sway, top + wr - down))
                p.z = max(p.z, 0.16)
            row.append(bm.verts.new(p))
        grid.append(row)
    for i in range(nx):
        for j in range(ny):
            bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=-0.025)
    return bm


def build_furniture():
    t = T["furn"]
    items = []
    # 書桌：桌面（倒角）＋金屬桌腳＋橫桿＋抽屜櫃
    d = DESK
    bm = bmesh.new()
    rbox(bm, ((d["x0"] + d["x1"]) / 2, (d["y0"] + d["y1"]) / 2, d["top"] - 0.02), (d["x1"] - d["x0"], d["y1"] - d["y0"], 0.04), r=0.015, seg=2)
    desk = bm_obj("desk_top", bm, mat("desk", hexc("#c99a72"), rough=0.45, tex="wood", coat=0.3), origin=(0.36, 2.5, d["top"]))
    bm = bmesh.new()
    for (x, y) in ((0.62, 1.3), (0.62, 3.8), (0.08, 1.3), (0.08, 3.8)):
        cyl(bm, (x, y, d["top"] / 2 - 0.02), 0.022, 0.022, d["top"] - 0.04, seg=12)
        cyl(bm, (x, y, 0.008), 0.04, 0.04, 0.016, seg=12)   # 腳墊
    box(bm, (0.08, 2.55, 0.12), (0.03, 2.5, 0.03)); box(bm, (0.62, 2.55, d["top"] - 0.07), (0.03, 2.5, 0.03))
    legs = bm_obj("desk_legs", bm, mat("blackmetal", hexc("#1d1c22"), rough=0.35, metal=0.8), origin=(0.36, 2.5, 0.0))
    bm = bmesh.new()   # 抽屜櫃＋把手
    rbox(bm, (0.36, 1.5, d["top"] - 0.13), (0.6, 0.45, 0.18), r=0.012)
    drawer = bm_obj("drawer", bm, mat("drawer", hexc("#efe9f6"), rough=0.4), origin=(0.36, 1.5, d["top"] - 0.04))
    bm = bmesh.new(); box(bm, (0.668, 1.5, d["top"] - 0.13), (0.015, 0.16, 0.018))
    handle = bm_obj("drawer_handle", bm, M["blackmetal"], origin=(0.67, 1.5, d["top"] - 0.13))
    items += [(legs, "rise"), (desk, "drop"), (drawer, "grow"), (handle, "grow")]
    # 電競椅：五爪腳＋輪子＋氣壓棒＋座墊＋高椅背＋頭枕＋扶手＋紅色飾條
    cx, cy, crz = 1.12, 2.45, math.radians(-8)
    chair_p = Vector((cx, cy, 0))
    rot = Matrix.Rotation(crz, 3, "Z")
    blk = mat("chair_black", hexc("#26232e"), rough=0.55, tex="fabric")
    red = mat("chair_red", hexc("#d23a4a"), rough=0.5)
    bm = bmesh.new()
    for k in range(5):
        a = 2 * math.pi * k / 5 + 0.3
        tip = Vector((0.3 * math.cos(a), 0.3 * math.sin(a), 0.06))
        tube(bm, (0, 0, 0.09), tip, 0.022, seg=8)
        ico(bm, (tip.x, tip.y, 0.035), 0.033, sub=2)
    cyl(bm, (0, 0, 0.1), 0.06, 0.05, 0.05, seg=16)
    cyl(bm, (0, 0, 0.27), 0.028, 0.028, 0.34, seg=12)
    base = bm_obj("chair_base", bm, mat("chrome", hexc("#c4c4cc"), rough=0.2, metal=1.0), origin=(0, 0, 0))
    bm = bmesh.new()
    rbox(bm, (0, 0, 0.48), (0.52, 0.5, 0.1), r=0.04, seg=3)                 # 座墊
    rbox(bm, (0.27, 0, 0.92), (0.1, 0.5, 0.78), r=0.04, seg=3, ry=-0.14)    # 椅背
    rbox(bm, (0.24, -0.27, 0.86), (0.1, 0.06, 0.55), r=0.025, ry=-0.14)     # 側翼
    rbox(bm, (0.24, 0.27, 0.86), (0.1, 0.06, 0.55), r=0.025, ry=-0.14)
    for s in (-1, 1):   # 扶手
        rbox(bm, (0.02, s * 0.29, 0.6), (0.05, 0.035, 0.2), r=0.01)
        rbox(bm, (-0.02, s * 0.29, 0.71), (0.28, 0.07, 0.035), r=0.015)
    seat = bm_obj("chair_seat", bm, blk, smooth=False, origin=(0, 0, 0))
    bm = bmesh.new()
    rbox(bm, (0.215, 0, 1.12), (0.04, 0.3, 0.14), r=0.03, seg=3, ry=-0.14)   # 頭枕
    rbox(bm, (0.205, 0, 0.62), (0.04, 0.3, 0.12), r=0.03, seg=3, ry=-0.14)   # 腰靠
    for s in (-1, 1):
        rbox(bm, (0.215, s * 0.2, 0.9), (0.03, 0.035, 0.6), r=0.012, ry=-0.14)   # 紅色飾條
        rbox(bm, (0, s * 0.255, 0.48), (0.5, 0.02, 0.06), r=0.01)
    accent = bm_obj("chair_accent", bm, red, origin=(0, 0, 0))
    for o in (base, seat, accent):
        o.rotation_euler.z = crz
        o.location = (cx, cy, o.location.z)
    items += [(base, "drop"), (seat, "drop"), (accent, "grow")]
    CHAIR.update(seat=seat, accent=accent, base=base)
    # 床：床架＋床腳＋床墊（倒角）＋枕頭＋毯子
    b = BED
    bm = bmesh.new()
    rbox(bm, ((b["x0"] + b["x1"]) / 2, (b["y0"] + b["y1"]) / 2, 0.24), (b["x1"] - b["x0"], b["y1"] - b["y0"], 0.16), r=0.03, seg=2)
    for (x, y) in ((b["x0"] + 0.08, b["y0"] + 0.08), (b["x1"] - 0.08, b["y0"] + 0.08), (b["x0"] + 0.08, b["y1"] - 0.08), (b["x1"] - 0.08, b["y1"] - 0.08)):
        rbox(bm, (x, y, 0.08), (0.07, 0.07, 0.16), r=0.01)
    rbox(bm, (b["x1"] - 0.03, (b["y0"] + b["y1"]) / 2, 0.36), (0.06, b["y1"] - b["y0"], 0.2), r=0.025)   # 低床頭板
    frame = bm_obj("bed_frame", bm, mat("bedframe", hexc("#45414f"), rough=0.5), origin=(2.95, 3.24, 0))
    bm = bmesh.new()
    rbox(bm, ((b["x0"] + b["x1"]) / 2 - 0.03, (b["y0"] + b["y1"]) / 2, 0.43), (b["x1"] - b["x0"] - 0.14, b["y1"] - b["y0"] - 0.08, 0.24), r=0.06, seg=3)
    mattress = bm_obj("mattress", bm, mat("sheet", hexc("#e9e6f2"), rough=0.75, tex="fabric"), smooth=True, origin=(2.92, 3.24, 0.32))
    bm = bmesh.new()
    rbox(bm, (3.68, 3.42, BED_TOP + 0.08), (0.34, 0.7, 0.16), r=0.075, seg=4, rz=0.05)
    pillow = bm_obj("pillow", bm, mat("pillow", hexc("#c9c3e6"), rough=0.8, tex="fabric"), smooth=True, origin=(3.68, 3.42, BED_TOP))
    bm = bmesh.new()
    rbox(bm, (3.62, 2.98, BED_TOP + 0.06), (0.26, 0.4, 0.11), r=0.05, seg=3, rz=-0.25)
    pillow2 = bm_obj("pillow_small", bm, mat("pillow2", hexc("#57508f"), rough=0.8, tex="fabric"), smooth=True, origin=(3.62, 2.98, BED_TOP))
    blanket = bm_obj("blanket", blanket_bm(), mat("blanket", hexc("#5d5796"), rough=0.85, tex="fabric"), smooth=True, origin=(2.3, 3.0, BED_TOP))
    stat("blanket_verts", 35 * 45 * 2)
    items += [(frame, "drop"), (mattress, "drop"), (pillow, "drop"), (pillow2, "drop"), (blanket, "drop")]
    # 地毯（圓角＋條紋＋流蘇）
    bm = bmesh.new(); rbox(bm, (1.55, 1.25, 0.008), (1.5, 1.35, 0.016), r=0.007, seg=1)
    rug = bm_obj("rug", bm, mat("rug", hexc("#6a63a6"), rough=0.95, tex="rug"), origin=(1.55, 1.25, 0))
    bm = bmesh.new()
    for k in range(22):
        for x in (0.79, 2.31):
            box(bm, (x, 0.6 + k * 0.062, 0.004), (0.05, 0.012, 0.006))
    fringe = bm_obj("rug_fringe", bm, mat("fringe", hexc("#d6d0ef"), rough=0.9), origin=(1.55, 1.25, 0))
    items = [(rug, "grow"), (fringe, "grow")] + items
    # 層架：書桌上方長層板＋金屬托架；後牆角落兩個小浮板
    bm = bmesh.new()
    rbox(bm, (0.15, 2.4, 1.75), (0.3, 1.9, 0.04), r=0.01)
    rbox(bm, (0.78, D - 0.13, 1.55), (0.36, 0.26, 0.035), r=0.01)
    rbox(bm, (0.78, D - 0.13, 1.9), (0.36, 0.26, 0.035), r=0.01)
    shelf = bm_obj("shelves", bm, mat("shelfwood", hexc("#c08e66"), rough=0.5, tex="wood"), origin=(0.15, 2.4, 1.75))
    bm = bmesh.new()
    for y in (1.65, 3.15):
        box(bm, (0.12, y, 1.71), (0.22, 0.02, 0.025)); box(bm, (0.012, y, 1.62), (0.025, 0.02, 0.2))
        tube(bm, (0.02, y, 1.55), (0.2, y, 1.71), 0.008)
        for z in (1.58, 1.68):   # 螺絲
            cyl(bm, (0.026, y, z), 0.008, 0.008, 0.006, seg=8, axis="X")
    brackets = bm_obj("brackets", bm, M["blackmetal"], origin=(0.1, 2.4, 1.7))
    items += [(shelf, "grow"), (brackets, "grow")]
    for i, (o, kind) in enumerate(items):
        pop(o, window(t + 6, T["elec"] - 25, i, len(items)), kind)
    stat("furniture_parts", len(items))
    EVENTS.append((t + 6, f"{len(items)} furniture pieces drop in one after another (thuds, soft bounce)"))


CHAIR = {}

# =====================================================================
# 3 ELECTRONICS：雙螢幕、主機（風扇）、鍵盤（每顆鍵）、滑鼠、耳機、檯燈、線材
# =====================================================================
FANS = []
LIGHTS = []    # (name, loc, color, energy, kind, on_frame)


def build_electronics():
    t = T["elec"]
    items = []
    top = DESK["top"]
    blk = mat("plastic_black", hexc("#16151b"), rough=0.35)
    # 雙螢幕（各自旋轉朝向椅子）
    for i, (y, rz, kind) in enumerate(((2.05, 0.2, "game"), (2.9, -0.2, "chat"))):
        bm = bmesh.new()
        rbox(bm, (0.0, 0, 0.36), (0.035, 0.66, 0.4), r=0.012, seg=2)          # 機身
        box(bm, (-0.03, 0, 0.2), (0.03, 0.06, 0.22))                         # 支架
        rbox(bm, (-0.03, 0, 0.008), (0.2, 0.26, 0.016), r=0.006)             # 底座
        box(bm, (-0.035, 0, 0.36), (0.02, 0.2, 0.2))                         # 背後 VESA
        for s in (-1, 1):
            cyl(bm, (-0.047, s * 0.06, 0.36 + s * 0.06), 0.008, 0.008, 0.006, seg=8, axis="X")   # 螺絲
        mon = bm_obj(f"monitor{i}", bm, blk, origin=(0, 0, 0))
        bm = bmesh.new(); box(bm, (0.0185, 0, 0.365), (0.003, 0.62, 0.36))
        scr = bm_obj(f"screen{i}", bm, screen_mat(f"screen_{kind}", kind), origin=(0, 0, 0))
        for o in (mon, scr):
            o.location = (0.24, y, top); o.rotation_euler.z = rz
        items += [(mon, "drop"), (scr, "grow")]
    LIGHTS.append(("mon", (0.75, 2.45, 1.15), hexc("#7fb4ff"), 70, "screen", TN + 72))
    # 主機：機殼＋玻璃側板＋三顆風扇（RGB 光圈）＋腳墊
    px, py, pz = 0.33, 3.62, top
    bm = bmesh.new()
    rbox(bm, (px, py, pz + 0.28), (0.46, 0.38, 0.52), r=0.015, seg=2)
    for (x, y) in ((px - 0.18, py - 0.15), (px + 0.18, py - 0.15), (px - 0.18, py + 0.15), (px + 0.18, py + 0.15)):
        cyl(bm, (x, y, pz + 0.01), 0.02, 0.02, 0.02, seg=8)
    case = bm_obj("pc_case", bm, mat("pc_case", hexc("#1b1a22"), rough=0.3, metal=0.5), origin=(px, py, pz))
    bm = bmesh.new(); box(bm, (px + 0.232, py, pz + 0.28), (0.006, 0.33, 0.47))
    glass = bm_obj("pc_front", bm, mat("pc_glass", hexc("#2a2838"), rough=0.08, metal=0.2), origin=(px + 0.23, py, pz))
    bm = bmesh.new(); box(bm, (px, py - 0.193, pz + 0.3), (0.38, 0.004, 0.4))
    sidep = bm_obj("pc_side", bm, mat("pc_side", hexc("#2a2838"), rough=0.05, metal=0.3), origin=(px, py - 0.19, pz))
    items += [(case, "drop"), (glass, "grow"), (sidep, "grow")]
    ring_m = led_mat("fan_ring", 5, "Z", ek=9.0)
    fan_m = mat("fan_blade", hexc("#2b2933"), rough=0.4)
    for k in range(3):
        fz = pz + 0.13 + k * 0.145
        c = Vector((px + 0.226, py, fz))
        bm = bmesh.new(); torus(bm, (0, 0, 0), 0.062, 0.008, axis="X", seg=24, rseg=6)
        ring = bm_obj(f"fan_ring{k}", bm, ring_m, origin=None); ring.location = c
        bm = bmesh.new()
        cyl(bm, (0, 0, 0), 0.02, 0.02, 0.012, seg=14, axis="X")
        for j in range(7):
            vs = box(bm, (0, 0, 0.037), (0.004, 0.022, 0.04))
            bmesh.ops.rotate(bm, cent=(0, 0, 0.037), matrix=Matrix.Rotation(0.5, 3, "Z"), verts=vs)
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(2 * math.pi * j / 7, 3, "X"), verts=vs)
        blades = bm_obj(f"fan{k}", bm, fan_m); blades.location = c - Vector((0.004, 0, 0))
        FANS.append(blades)
        items += [(ring, "grow"), (blades, "grow")]
    LIGHTS.append(("pc", (0.75, 3.55, 1.05), hexc("#c07bff"), 25, "led", TN + 90))
    # 滑鼠墊＋鍵盤（每顆鍵帽都是獨立幾何，RGB 背光）＋滑鼠
    bm = bmesh.new(); rbox(bm, (0.43, 2.5, top + 0.002), (0.36, 1.05, 0.004), r=0.002, seg=1)
    pad = bm_obj("mousepad", bm, led_mat("pad_edge", 4.6, "Y", ek=1.2, base=hexc("#1e1d2a")), origin=(0.43, 2.5, top))
    kx, ky = 0.42, 2.42
    bm = bmesh.new(); rbox(bm, (kx, ky, top + 0.013), (0.15, 0.46, 0.018), r=0.006)
    kbase = bm_obj("keyboard_base", bm, blk, origin=(kx, ky, top))
    bm = bmesh.new()
    nkeys = 0
    rows = [14, 14, 13, 12]
    for r, n in enumerate(rows):
        x = kx + 0.052 - r * 0.027
        off = r * 0.006
        for c in range(n):
            y = ky - 0.205 + off + c * 0.03 + (0.004 if r == 3 else 0)
            rbox(bm, (x, y, top + 0.028), (0.022, 0.024, 0.014), r=0.004, seg=1)
            nkeys += 1
    rbox(bm, (kx - 0.056, ky - 0.04, top + 0.028), (0.022, 0.15, 0.014), r=0.004, seg=1)   # 空白鍵
    for c in (-0.19, -0.16, 0.08, 0.11, 0.14, 0.17):
        rbox(bm, (kx - 0.056, ky + c, top + 0.028), (0.022, 0.024, 0.014), r=0.004, seg=1)
    nkeys += 7
    keys = bm_obj("keycaps", bm, led_mat("keys", 4.3, "Y", ek=2.0, base=hexc("#232130"), dim=0.0), origin=(kx, ky, top))
    stat("keycaps", nkeys)
    bm = bmesh.new(); ico(bm, (0.44, 2.86, top + 0.016), 0.03, sub=2, sz=(1.0, 0.65, 0.45))
    box(bm, (0.465, 2.86, top + 0.03), (0.012, 0.004, 0.004))
    mouse = bm_obj("mouse", bm, blk, smooth=True, origin=(0.44, 2.86, top))
    items += [(pad, "grow"), (kbase, "drop"), (keys, "drop"), (mouse, "drop")]
    EVENTS.append((t + 40, f"keyboard drops in: {nkeys} keycaps (clicky key rattle)"))
    # 耳機＋耳機架
    hx, hy = 0.32, 3.2
    bm = bmesh.new()
    cyl(bm, (hx, hy, top + 0.01), 0.05, 0.055, 0.02, seg=16)
    cyl(bm, (hx, hy, top + 0.14), 0.01, 0.01, 0.26, seg=10)
    box(bm, (hx, hy, top + 0.27), (0.03, 0.09, 0.015))
    stand = bm_obj("hp_stand", bm, M["blackmetal"], origin=(hx, hy, top))
    bm = bmesh.new()
    torus(bm, (0, 0, 0), 0.085, 0.012, axis="Y", seg=18, rseg=8, arc=0.5)
    for s in (-1, 1):
        cyl(bm, (s * 0.085, 0, -0.03), 0.045, 0.045, 0.035, seg=18, axis="X")
        cyl(bm, (s * 0.075, 0, -0.03), 0.04, 0.04, 0.02, seg=18, axis="X")
    hp = bm_obj("headphones", bm, mat("headphones", hexc("#ece8f6"), rough=0.35), smooth=True)
    hp.location = (hx, hy, top + 0.29); hp.rotation_euler = (0, 0, math.pi / 2)
    items += [(stand, "grow"), (hp, "drop")]
    # 檯燈：底座＋兩節燈臂＋燈罩＋燈泡（夜裡亮）
    lx, ly = 0.2, 1.33
    bm = bmesh.new()
    cyl(bm, (lx, ly, top + 0.012), 0.07, 0.075, 0.024, seg=20)
    tube(bm, (lx, ly, top + 0.02), (lx + 0.1, ly + 0.02, top + 0.3), 0.012)
    tube(bm, (lx + 0.1, ly + 0.02, top + 0.3), (lx + 0.27, ly + 0.08, top + 0.38), 0.012)
    ico(bm, (lx + 0.1, ly + 0.02, top + 0.3), 0.02, sub=1)
    lamp = bm_obj("lamp", bm, mat("lamp", hexc("#f2b8c6"), rough=0.4), origin=(lx, ly, top))
    bm = bmesh.new()
    vs = cyl(bm, (0, 0, 0), 0.07, 0.03, 0.1, seg=20)
    shade = bm_obj("lamp_shade", bm, M["lamp"], smooth=True)
    shade.location = (lx + 0.3, ly + 0.09, top + 0.36); shade.rotation_euler = (0.25, -0.6, 0)
    bm = bmesh.new(); ico(bm, (0, 0, -0.03), 0.03, sub=2)
    bulb = bm_obj("lamp_bulb", bm, mat("bulb", hexc("#fff0d0"), rough=0.2, emis=hexc("#ffc98a"), ek=30.0), smooth=True, parent=shade)
    items += [(lamp, "grow"), (shade, "grow")]
    LIGHTS.append(("lamp", (lx + 0.36, ly + 0.12, top + 0.25), hexc("#ffb878"), 22, "lamp", TN + 45))
    # 線材：螢幕→主機、鍵盤→主機、主機→地面插座（沿路長出來）
    cable_m = mat("cable", hexc("#111114"), rough=0.5)
    paths = [
        [(0.2, 2.05, top + 0.3), (0.1, 2.3, top + 0.05), (0.06, 3.0, top + 0.006), (0.14, 3.4, top + 0.1)],
        [(0.2, 2.9, top + 0.3), (0.1, 3.1, top + 0.03), (0.12, 3.42, top + 0.12)],
        [(0.35, 2.2, top + 0.015), (0.2, 2.4, top + 0.006), (0.08, 2.8, top + 0.006), (0.12, 3.4, top + 0.06)],
        [(0.12, 3.75, top + 0.1), (0.04, 3.85, top - 0.1), (0.03, 3.9, 0.3), (0.06, 3.85, 0.01), (0.5, 3.9, 0.01), (1.0, 3.96, 0.08)],
        [(0.15, 1.33, top + 0.01), (0.03, 1.25, top - 0.05), (0.02, 1.25, 0.2), (0.06, 1.0, 0.01)],
    ]
    for i, pts in enumerate(paths):
        wire(f"cable{i}", smooth_path([Vector(p) for p in pts]), 0.007, cable_m, t + 110 + i * 5)
    bm = bmesh.new(); rbox(bm, (1.0, D - 0.012, 0.16), (0.08, 0.02, 0.12), r=0.006)
    items.append((bm_obj("outlet", bm, mat("outlet", hexc("#f1eef8"), rough=0.4), origin=(1.0, D, 0.16)), "grow"))
    for i, (o, kind) in enumerate(items):
        pop(o, window(t + 6, t + 105, i, len(items)), kind)
    stat("electronics_parts", len(items))
    EVENTS.append((t + 110, "5 cables draw themselves along the desk (zip)"))


def smooth_path(pts, n=40):
    """Catmull-Rom 平滑曲線點。"""
    out = []
    P_ = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        for k in range(n // (len(pts) - 1)):
            s = k / (n // (len(pts) - 1))
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s * s + (-p0 + 3 * p1 - 3 * p2 + p3) * s ** 3))
    out.append(pts[-1])
    return out


def wire(name, pts, r, material, f_start, f_len=22):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = r; cu.bevel_resolution = 2
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (*p, 1)
    try:
        cu.bevel_factor_mapping_end = "SPLINE"
    except Exception:
        pass
    ob = bpy.data.objects.new(name, cu); C_WORLD.objects.link(ob)
    ob.data.materials.append(material)
    cu.bevel_factor_end = 0.0; cu.keyframe_insert("bevel_factor_end", frame=f_start)
    cu.bevel_factor_end = 1.0; cu.keyframe_insert("bevel_factor_end", frame=f_start + f_len)
    stat("cables")
    return ob


# =====================================================================
# 4 DECOR：盆栽、書、公仔、海報、相框、馬克杯、窗外城市與月亮
# =====================================================================
def plant(name, c, pot_r, pot_h, n_leaf, leaf_len, pot_col="#e9e5f2", spread=0.9):
    x, y, z = c
    bm = bmesh.new()
    cyl(bm, (x, y, z + pot_h / 2), pot_r, pot_r * 0.78, pot_h, seg=20)
    torus(bm, (x, y, z + pot_h), pot_r, pot_r * 0.12, axis="Z", seg=20, rseg=6)
    pot = bm_obj(f"{name}_pot", bm, mat(f"pot_{pot_col}", hexc(pot_col), rough=0.5), origin=(x, y, z))
    bm = bmesh.new(); cyl(bm, (x, y, z + pot_h - 0.01), pot_r * 0.92, pot_r * 0.92, 0.01, seg=16)
    soil = bm_obj(f"{name}_soil", bm, mat("soil", hexc("#3a2a20"), rough=0.95), origin=(x, y, z + pot_h))
    bm = bmesh.new()
    for i in range(n_leaf):
        a = 2 * math.pi * i / n_leaf + random.uniform(-0.25, 0.25)
        tilt = random.uniform(0.35, spread)
        ll = leaf_len * random.uniform(0.75, 1.1)
        vs = ico(bm, (0, 0, ll / 2), 1.0, sub=2, sz=(ll * 0.22, ll * 0.06, ll / 2))
        for v in vs:   # 葉片中間凹（摺痕）
            v.co.y += abs(v.co.x) * 0.25
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(tilt, 3, "X"), verts=vs)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(a, 3, "Z"), verts=vs)
        bmesh.ops.translate(bm, vec=Vector((x, y, z + pot_h - 0.01)), verts=vs)
        tube(bm, (x, y, z + pot_h - 0.02), (x + math.sin(a) * math.sin(tilt) * ll * -0.05, y - math.cos(a) * math.sin(tilt) * ll * -0.05, z + pot_h + 0.02), 0.004, seg=5)
    leaves = bm_obj(f"{name}_leaves", bm, mat("leaf", [hexc("#3f9a4a"), hexc("#5cb85a"), hexc("#2f7a3f")], rough=0.55, tex="rand"),
                    smooth=True, origin=(x, y, z + pot_h))
    stat("leaves", n_leaf)
    return [(pot, "drop"), (soil, "grow"), (leaves, "grow")]


def figure(name, c, hair, shirt, s=1.0):
    x, y, z = c
    bm = bmesh.new(); cyl(bm, (x, y, z + 0.008 * s), 0.035 * s, 0.035 * s, 0.016 * s, seg=16)
    cyl(bm, (x, y, z + 0.06 * s), 0.018 * s, 0.024 * s, 0.07 * s, seg=12)
    for d in (-1, 1):
        tube(bm, (x, y + d * 0.02 * s, z + 0.08 * s), (x, y + d * 0.035 * s, z + 0.05 * s), 0.006 * s, seg=6)
    body = bm_obj(f"{name}_body", bm, mat(f"fig_{shirt}", hexc(shirt), rough=0.4), smooth=True, origin=(x, y, z))
    bm = bmesh.new(); ico(bm, (x, y, z + 0.125 * s), 0.035 * s, sub=2)
    head = bm_obj(f"{name}_head", bm, mat("skin", hexc("#f5d2b8"), rough=0.5), smooth=True, origin=(x, y, z + 0.1 * s))
    bm = bmesh.new(); ico(bm, (x - 0.004 * s, y, z + 0.137 * s), 0.038 * s, sub=2, sz=(1.0, 1.05, 0.8))
    ico(bm, (x - 0.02 * s, y, z + 0.11 * s), 0.02 * s, sub=1)
    hr = bm_obj(f"{name}_hair", bm, mat(f"hair_{hair}", hexc(hair), rough=0.5), smooth=True, origin=(x, y, z + 0.13 * s))
    return [(body, "drop"), (head, "grow"), (hr, "grow")]


def build_decor():
    t = T["decor"]
    items = []
    top = DESK["top"]
    items += plant("plant_floor", (0.32, 0.38, 0.0), 0.13, 0.24, 11, 0.42, pot_col="#c8613d", spread=1.1)
    items += plant("plant_desk", (0.5, 1.3, top), 0.045, 0.07, 9, 0.12, pot_col="#f0ecf6")
    items += plant("plant_shelf", (0.14, 2.45, 1.77), 0.06, 0.09, 10, 0.16, pot_col="#e7e2f2")
    items += plant("plant_sill", (2.95, D - 0.07, 1.075), 0.045, 0.07, 8, 0.13, pot_col="#f0ecf6", spread=0.6)
    items += plant("plant_bed", (3.75, 2.25, 0.0), 0.1, 0.2, 9, 0.32, pot_col="#e7e2f2")
    # 書（一排、隨機顏色高度）
    bcols = ["#d35d6e", "#5aa9e6", "#f4c95d", "#7bc67e", "#9a7ad6", "#ef8a5b", "#4f5d9a"]
    y = 1.6
    for i in range(7):
        th = random.uniform(0.025, 0.04); hgt = random.uniform(0.15, 0.21)
        bm = bmesh.new(); rbox(bm, (0.14, y + th / 2, 1.77 + hgt / 2), (0.17, th, hgt), r=0.004, seg=1, rx=(0.25 if i == 6 else 0))
        items.append((bm_obj(f"book{i}", bm, mat(f"book{i}", hexc(bcols[i]), rough=0.6), origin=(0.14, y, 1.77)), "drop"))
        y += th + 0.004
    stat("books", 7)
    items += figure("fig_a", (0.14, 2.0, 1.77), "#ff8a3d", "#3b3a6e", 1.1)
    items += figure("fig_b", (0.14, 3.05, 1.77), "#ff7a2f", "#2c2b55", 1.15)
    items += figure("fig_c", (0.78, D - 0.13, 1.92), "#3a3a3a", "#d23a4a", 0.95)
    bm = bmesh.new(); rbox(bm, (0.14, 2.75, 1.82), (0.08, 0.1, 0.09), r=0.015, seg=2)   # 小方塊玩偶
    items.append((bm_obj("toybox", bm, mat("toy_orange", hexc("#f0a04a"), rough=0.4), origin=(0.14, 2.75, 1.77)), "drop"))
    bm = bmesh.new(); rbox(bm, (0.8, D - 0.13, 1.61), (0.1, 0.1, 0.09), r=0.03, seg=3)
    items.append((bm_obj("toy_teal", bm, mat("toy_teal", hexc("#3cc1c8"), rough=0.35), origin=(0.8, D - 0.13, 1.57)), "drop"))
    # 馬克杯
    bm = bmesh.new(); cyl(bm, (0.56, 1.62, top + 0.045), 0.035, 0.035, 0.09, seg=20)
    torus(bm, (0.56, 1.66, top + 0.05), 0.022, 0.007, axis="X", seg=14, rseg=6)
    items.append((bm_obj("mug", bm, mat("mug", hexc("#f6c3cf"), rough=0.3), origin=(0.56, 1.62, top)), "drop"))
    # 海報（左牆前段）：漸層遊戲海報；相框（後牆床上方）
    bm = bmesh.new(); rbox(bm, (0.012, 0.75, 1.55), (0.02, 0.62, 0.86), r=0.008)
    pframe = bm_obj("poster_frame", bm, mat("poster_frame", hexc("#25233a"), rough=0.4), origin=(0.0, 0.75, 1.55))
    bm = bmesh.new(); box(bm, (0.024, 0.75, 1.55), (0.004, 0.54, 0.78))
    poster = bm_obj("poster", bm, poster_mat(), origin=(0.02, 0.75, 1.55))
    bm = bmesh.new(); rbox(bm, (3.7, D - 0.012, 1.6), (0.34, 0.02, 0.42), r=0.008)
    fr = bm_obj("photo_frame", bm, M["poster_frame"], origin=(3.7, D, 1.6))
    bm = bmesh.new(); box(bm, (3.7, D - 0.024, 1.6), (0.26, 0.004, 0.34))
    ph = bm_obj("photo", bm, mat("photo", hexc("#c9c3e6"), rough=0.6), origin=(3.7, D - 0.02, 1.6))
    bm = bmesh.new(); ico(bm, (3.7, D - 0.03, 1.58), 0.06, sub=2, sz=(1, 0.2, 1)); ico(bm, (3.7, D - 0.03, 1.5), 0.09, sub=2, sz=(1, 0.2, 0.5))
    phg = bm_obj("photo_glyph", bm, mat("glyph", hexc("#4a4580"), rough=0.6), origin=(3.7, D - 0.03, 1.6))
    items += [(pframe, "grow"), (poster, "grow"), (fr, "grow"), (ph, "grow"), (phg, "grow")]
    # 窗外：天空板（星星）＋月亮＋城市剪影大樓（窗戶會閃）
    city = []
    bm = bmesh.new(); box(bm, (2.55, D + 0.62, 1.1), (2.3, 0.02, 2.3))
    sky = bm_obj("sky", bm, sky_mat(), origin=(2.6, D + 0.62, 0))
    bm = bmesh.new(); ico(bm, (2.25, D + 0.58, 1.86), 0.07, sub=3)
    moon = bm_obj("moon", bm, mat("moon", hexc("#fff3d6"), rough=0.5, emis=hexc("#fff0c8"), ek=8.0), smooth=True, origin=(2.25, D + 0.58, 1.86))
    city += [(sky, "grow"), (moon, "grow")]
    bm = bmesh.new(); bmw = bmesh.new()
    nwin = 0
    x = 1.45
    rng = random.Random(5)
    while x < 3.45:
        w = rng.uniform(0.16, 0.3); h = rng.uniform(0.9, 1.75); yb = D + rng.uniform(0.34, 0.5)
        box(bm, (x + w / 2, yb, h / 2), (w - 0.02, 0.06, h))
        for r in range(int((h - 0.3) / 0.07)):
            for c in range(max(1, int((w - 0.04) / 0.05))):
                box(bmw, (x + 0.03 + c * 0.05, yb - 0.031, 0.35 + r * 0.07), (0.022, 0.004, 0.035))
                nwin += 1
        x += w
    bldg = bm_obj("city", bm, mat("city", hexc("#2a2752"), rough=0.9), origin=(2.6, D + 0.4, 0))
    wins = bm_obj("city_windows", bmw, city_win_mat(), origin=(2.6, D + 0.4, 0))
    city += [(bldg, "rise"), (wins, "grow")]
    stat("city_windows", nwin)
    for i, (o, kind) in enumerate(items):
        pop(o, window(t + 6, t + 100, i, len(items)), kind)
    for i, (o, kind) in enumerate(city):
        pop(o, t + 104 + i * 6, kind)
    stat("decor_parts", len(items) + len(city))
    EVENTS.append((t + 6, f"{len(items)} decor props pop in (plants, books, figures; light pops/plinks)"))
    EVENTS.append((t + 104, f"city skyline rises behind the window ({nwin} windows)"))


def poster_mat():
    m, nt, real = base_mat("poster", hexc("#ff7ac8"), 0.5)
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].color = (*hexc("#2b1f6e"), 1); e[1].color = (*hexc("#ff6fb5"), 1)
    el = e.new(0.55); el.color = (*hexc("#7d4cff"), 1)
    L.new(sep.outputs["Z"], cr.inputs["Fac"])
    vo = N.new("ShaderNodeTexWave"); vo.wave_type = "RINGS"; vo.inputs["Scale"].default_value = 3.0
    L.new(tc.outputs["Generated"], vo.inputs["Vector"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "SCREEN"; mx.inputs["Factor"].default_value = 0.35
    L.new(cr.outputs["Color"], mx.inputs["A"]); L.new(vo.outputs["Color"], mx.inputs["B"])
    L.new(mx.outputs["Result"], real.inputs["Base Color"])
    L.new(mx.outputs["Result"], real.inputs["Emission Color"])
    L.new(math_node(N, L, "MULTIPLY", gnode(nt, G_NIGHT).outputs[0], 0.35), real.inputs["Emission Strength"])
    return finish("poster", m, nt, real)


# =====================================================================
# 6 NIGHT：RGB 燈條（依序掃亮）
# =====================================================================
def build_leds():
    strips = [  # (name, center, size, axis, idx)
        ("led_desk", (0.012, 2.4, 0.98), (0.012, 2.2, 0.012), "Y", 0),
        ("led_shelf", (0.03, 2.4, 1.725), (0.012, 1.86, 0.008), "Y", 1),
        ("led_top_left", (0.012, D / 2, H - 0.06), (0.012, D, 0.014), "Y", 2),
        ("led_top_back", (W / 2, D - 0.012, H - 0.06), (W, 0.012, 0.014), "X", 3),
        ("led_bed", (2.95, BED["y0"] + 0.02, 0.14), (1.9, 0.012, 0.01), "X", 3.5),
    ]
    for i, (nm, c, s, ax, idx) in enumerate(strips):
        bm = bmesh.new(); box(bm, c, s)
        o = bm_obj(nm, bm, led_mat(f"m_{nm}", idx, ax, ek=14.0), origin=c)
        pop(o, T["decor"] + 112 + i * 3, "grow")
    stat("led_strips", len(strips))
    LIGHTS.append(("led_desk", (0.35, 2.4, 1.1), (1, 1, 1), 70, "ledcyc0", TN + 25))
    LIGHTS.append(("led_top", (0.6, 3.4, 2.45), (1, 1, 1), 110, "ledcyc2", TN + 50))
    LIGHTS.append(("led_bed", (2.9, 2.35, 0.12), (1, 1, 1), 30, "ledcyc3", TN + 70))


# =====================================================================
# 7 LIFE：用基本形體做的三花貓（走過地板 → 跳上床 → 捲起來睡，尾巴擺動）
# =====================================================================
CAT = {}
CS = 1.3      # 貓整體比例


def build_cat():
    calico = mat("calico", None, rough=0.7, tex="calico")
    white = mat("cat_white", hexc("#f4efe6"), rough=0.7)
    dark = mat("cat_dark", hexc("#141216"), rough=0.3)
    pink = mat("cat_pink", hexc("#f2a0ae"), rough=0.5)
    holder = bpy.data.objects.new("cat", None); sc.collection.objects.link(holder)
    holder.scale = (CS, CS, CS)
    bm = bmesh.new(); ico(bm, (0, 0, 0), 1.0, sub=3, sz=(0.1, 0.19, 0.095))
    ico(bm, (0, 0.09, -0.025), 1.0, sub=2, sz=(0.075, 0.1, 0.07))      # 胸口
    body = bm_obj("cat_body", bm, calico, smooth=True, parent=holder); body.location = (0, 0, 0.17)
    head = bpy.data.objects.new("cat_neck", None); sc.collection.objects.link(head); head.parent = body
    head.location = (0, 0.15, 0.05)
    bm = bmesh.new(); ico(bm, (0, 0.08, 0.07), 0.095, sub=3, sz=(1.08, 0.95, 0.92))
    for s in (-1, 1):   # 耳朵
        vs = cyl(bm, (0, 0, 0), 0.038, 0.004, 0.075, seg=10)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(s * -0.35, 3, "Y"), verts=vs)
        bmesh.ops.translate(bm, vec=Vector((s * 0.055, 0.07, 0.165)), verts=vs)
    hd = bm_obj("cat_head", bm, mat("calico_head", None, rough=0.7, tex="calico2"), smooth=True, parent=head)
    bm = bmesh.new(); ico(bm, (0, 0.165, 0.045), 0.04, sub=2, sz=(1.2, 0.7, 0.75))
    for s in (-1, 1):
        for k in range(3):   # 鬍鬚
            tube(bm, (s * 0.03, 0.165, 0.045 + k * 0.008), (s * 0.11, 0.17, 0.04 + k * 0.018), 0.0018, seg=4)
    muz = bm_obj("cat_muzzle", bm, white, smooth=True, parent=head)
    bm = bmesh.new(); ico(bm, (0, 0.195, 0.062), 0.012, sub=1, sz=(1.2, 0.8, 0.7))
    for s in (-1, 1):
        vs = cyl(bm, (s * 0.05, 0.085, 0.155), 0.018, 0.003, 0.03, seg=8)
    nose = bm_obj("cat_nose", bm, pink, smooth=True, parent=head)
    eyes = []
    for s in (-1, 1):
        bm = bmesh.new(); ico(bm, (0, 0, 0), 1.0, sub=2, sz=(0.016, 0.01, 0.019))
        e = bm_obj(f"cat_eye{s}", bm, dark, smooth=True, parent=head); e.location = (s * 0.04, 0.168, 0.09)
        e.rotation_euler.z = s * 0.35
        eyes.append(e)
    legs = []
    for nm, (lx, ly) in (("FL", (-0.058, 0.12)), ("FR", (0.058, 0.12)), ("BL", (-0.06, -0.12)), ("BR", (0.06, -0.12))):
        bm = bmesh.new(); cyl(bm, (0, 0, -0.07), 0.026, 0.024, 0.14, seg=12)
        ico(bm, (0, 0.008, -0.138), 1.0, sub=2, sz=(0.03, 0.036, 0.018))
        lg = bm_obj(f"cat_leg{nm}", bm, white if nm[0] == "F" else calico, smooth=True, parent=holder)
        lg.location = (lx, ly, 0.145)
        legs.append(lg)
    tail = []
    par = body
    loc = Vector((0, -0.18, 0.03))
    for i in range(7):
        r0 = 0.024 - i * 0.0018
        bm = bmesh.new(); vs = cyl(bm, (0, -0.03, 0), r0, r0 - 0.0018, 0.064, seg=10, axis="Y")
        ico(bm, (0, -0.06, 0), r0 - 0.0015, sub=1)
        sg = bm_obj(f"cat_tail{i}", bm, calico if i < 5 else bpy.data.materials["cat_dark"], smooth=True, parent=par)
        sg.location = loc
        tail.append(sg); par = sg; loc = Vector((0, -0.058, 0))
    stat("cat_parts", 6 + 2 + 4 + 7)
    CAT.update(holder=holder, body=body, neck=head, eyes=eyes, legs=legs, tail=tail)
    allp = [body, hd, muz, nose] + eyes + legs + tail
    for o in allp + [holder]:
        o.hide_render = True; o.keyframe_insert("hide_render", frame=T["life"] - 1)
        o.hide_render = False; o.keyframe_insert("hide_render", frame=T["life"])


def smooth(a):
    a = max(0.0, min(1.0, a))
    return a * a * (3 - 2 * a)


def lerp(a, b, s):
    return a + (b - a) * s


def heading(dx, dy):
    return math.atan2(-dx, dy)


L0 = T["life"]
CP = dict(p0=Vector((0.95, 0.5)), p1=Vector((2.68, 1.95)), p1b=Vector((2.8, 2.02)), hop=Vector((3.02, 3.12)), c=Vector((3.2, 3.3)))
CP["h1"] = heading(*(CP["p1"] - CP["p0"]))
CP["h2"] = heading(*(CP["hop"] - CP["p1b"]))
CP["h3"] = heading(*(CP["c"] - CP["hop"]))
CP["hf"] = heading(1.0, -1.0)            # 最後臉朝鏡頭
GND = 0.017                              # 地毯上的高度


def cat_state(f):
    """回傳 (位置 xyz, 朝向, 模式, 參數)。所有格數相對於 Life 開始。"""
    t = f - L0
    p0, p1, p1b, hp, c = CP["p0"], CP["p1"], CP["p1b"], CP["hop"], CP["c"]
    st = dict(walk=0.0, crouch=0.0, air=0.0, curl=0.0, squash=0.0)
    if t < 10:      # 從天而降
        s = max(0, t) / 10
        z = lerp(1.4, GND, s * s)
        return Vector((p0.x, p0.y, z)), CP["h1"], dict(st, air=1.0 - s)
    if t < 18:
        st["squash"] = math.sin((t - 10) / 8 * math.pi) * 0.6
        return Vector((p0.x, p0.y, GND)), CP["h1"], st
    if t < 86:      # 走過地板
        s = smooth((t - 18) / 68) * 0.92 + ((t - 18) / 68) * 0.08
        p = p0.lerp(p1, s)
        st["walk"] = 1.0
        return Vector((p.x, p.y, GND)), CP["h1"], st
    if t < 98:      # 轉向床
        s = smooth((t - 86) / 12)
        p = p1.lerp(p1b, s)
        st["walk"] = 0.6
        return Vector((p.x, p.y, GND)), lerp(CP["h1"], CP["h2"], s), st
    if t < 104:     # 蹲低蓄力
        st["crouch"] = smooth((t - 98) / 6)
        return Vector((p1b.x, p1b.y, GND)), CP["h2"], st
    if t < 118:     # 跳上床
        s = (t - 104) / 14
        p = p1b.lerp(hp, smooth(s) * 0.6 + s * 0.4)
        z = lerp(GND, BED_TOP, s) + 0.62 * 4 * s * (1 - s)
        st["air"] = math.sin(s * math.pi)
        st["crouch"] = max(0, 1 - s * 4)
        return Vector((p.x, p.y, z)), CP["h2"], st
    if t < 126:     # 落地
        st["squash"] = math.sin((t - 118) / 8 * math.pi) * 0.8
        return Vector((hp.x, hp.y, BED_TOP)), lerp(CP["h2"], CP["h3"], smooth((t - 118) / 8)), st
    if t < 142:     # 在床上走兩步
        s = smooth((t - 126) / 16)
        p = hp.lerp(c, s)
        st["walk"] = 0.7
        return Vector((p.x, p.y, BED_TOP)), CP["h3"], st
    # 轉身、捲起來
    s = smooth((t - 142) / 30)
    st["curl"] = s
    st["walk"] = 0.5 * (1 - s) if t < 165 else 0.0
    return Vector((c.x, c.y, BED_TOP - 0.075 * CS * s)), lerp(CP["h3"], CP["hf"], s), st


def animate_cat():
    h = CAT["holder"]
    dist = 0.0
    prev = None
    stride = 0.2 * CS
    for f in range(L0 - 2, T["end"] + 1):
        pos, hd, st = cat_state(f)
        if prev is not None and st["walk"] > 0:
            dist += (pos.xy - prev.xy).length + 0.004 * st["walk"]   # 原地轉身也會踏步
        prev = pos
        if (f - L0) % 2 and f != T["end"]:
            continue
        ph = dist / stride * 2 * math.pi
        bob = 0.006 * abs(math.sin(ph)) * st["walk"]
        h.location = (pos.x, pos.y, pos.z + bob * CS); h.keyframe_insert("location", frame=f)
        h.rotation_euler = (0, 0, hd); h.keyframe_insert("rotation_euler", frame=f)
        # 身體：蹲、落地壓扁、睡覺呼吸
        b = CAT["body"]
        breath = 0.03 * math.sin(f / 24 * 2 * math.pi * 0.45) * st["curl"]
        sq = st["squash"]
        b.scale = (1 + 0.12 * sq + 0.1 * st["curl"], 1 - 0.05 * sq - 0.06 * st["curl"], 1 - 0.18 * sq - 0.04 * st["curl"] + breath)
        b.location = (0, 0, 0.17 - 0.035 * st["crouch"] - 0.02 * sq)
        b.rotation_euler = (-0.12 * st["crouch"] + 0.15 * st["air"] * (1 if (f - L0) > 104 else 0), 0, 0)
        b.keyframe_insert("scale", frame=f); b.keyframe_insert("location", frame=f); b.keyframe_insert("rotation_euler", frame=f)
        # 腿：對角步態；跳躍時前伸後蹬；捲起時收起來
        for i, lg in enumerate(CAT["legs"]):
            front = i < 2
            off = 0 if i in (0, 3) else math.pi
            a = 0.55 * math.sin(ph + off) * st["walk"]
            if st["air"] > 0 and (f - L0) > 100:
                a = lerp(a, 0.75 if front else -0.85, st["air"])
            elif st["air"] > 0:
                a = lerp(a, 0.25 if front else -0.25, st["air"])
            a = lerp(a, -1.5 if front else 1.45, st["curl"])
            lg.rotation_euler = (a, 0, 0)
            lg.location = (lg.location.x, lg.location.y, 0.145 - 0.03 * st["crouch"] * (1 if front else 0.4) - 0.075 * st["curl"])
            sc_ = 1 - 0.45 * st["curl"]
            lg.scale = (1, 1, sc_)
            lg.keyframe_insert("rotation_euler", frame=f); lg.keyframe_insert("location", frame=f); lg.keyframe_insert("scale", frame=f)
        # 頭：走路微點頭；睡覺時趴下轉向
        n = CAT["neck"]
        nod = 0.06 * math.sin(ph * 2) * st["walk"]
        look = 0.25 * math.sin(f / 37) * (1 - st["curl"]) if st["walk"] < 0.1 else 0
        n.rotation_euler = (nod + 0.3 * st["crouch"] + 0.12 * st["curl"] + 0.04 * math.sin(f / 30) * st["curl"], 0, look + 0.25 * st["curl"])
        n.location = (0, 0.15 - 0.01 * st["curl"], 0.05 - 0.03 * st["curl"])
        n.keyframe_insert("rotation_euler", frame=f); n.keyframe_insert("location", frame=f)
        # 眼睛：睡著閉上（眨眼一次）
        blink = 1.0
        if 0 <= (f - L0) % 70 < 3 and st["curl"] < 0.5:
            blink = 0.15
        for e in CAT["eyes"]:
            e.scale = (1, 1, max(0.12, min(blink, 1 - 0.88 * smooth((st["curl"] - 0.4) / 0.6))))
            e.keyframe_insert("scale", frame=f)
        # 尾巴：抬起並擺動；睡覺時繞到身體側邊，尾尖慢慢甩
        k = st["curl"]
        amp = lerp(0.28, 0.16, k)
        for i, sg in enumerate(CAT["tail"]):
            sw = amp * math.sin(f / 24 * 2 * math.pi * lerp(0.55, 0.3, k) - i * 0.7) * (0.5 + i * 0.15)
            if i == 0:
                pitch = lerp(-0.95, 0.35, k); yaw = lerp(0, 0.55, k)
            else:
                pitch = lerp(0.22, 0.02, k); yaw = lerp(0, 0.42, k)
            sg.rotation_euler = (pitch, 0, yaw + sw)
            sg.keyframe_insert("rotation_euler", frame=f)
    EVENTS.append((L0, "cat drops in and lands (soft thump + meow)"))
    EVENTS.append((L0 + 104, "cat jumps onto the bed (whoosh + soft landing)"))
    EVENTS.append((L0 + 142, "cat circles and curls up (purr loop to the end)"))


def cat_pos(f):
    p, _, _ = cat_state(f)
    return Vector((p.x, p.y, p.z + 0.25))


# ---------- 建場景 ----------
build_shell()
build_furniture()
build_electronics()
build_decor()
build_leds()
build_cat()
animate_cat()

# 主機風扇：夜晚開始轉，加速到 0.9 轉／秒
f_on = TN + 95
ang = 0.0
for f in range(f_on, T["end"] + 1, 3):
    sp = 0.235 * smooth((f - f_on) / 40)    # rad/格
    for i, fo in enumerate(FANS):
        fo.rotation_euler.x = ang + i * 0.4
        fo.keyframe_insert("rotation_euler", index=0, frame=f)
    ang += sp * 3
for fo in FANS:
    linearize(fo)
stat("fan_blades", len(FANS) * 7)

# ---------- 世界與燈光 ----------
world = bpy.data.worlds.new("bg"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
for f, c, s in ((1, "#c4bff0", 0.9), (TN, "#c4bff0", 0.9), (TN + 70, "#8a5fc8", 0.6)):
    bg.inputs["Color"].default_value = (*hexc(c), 1); bg.inputs["Color"].keyframe_insert("default_value", frame=f)
    bg.inputs["Strength"].default_value = s; bg.inputs["Strength"].keyframe_insert("default_value", frame=f)

# 背景地面（接陰影，和世界色融合）
bm = bmesh.new(); box(bm, (2, 2, -0.36), (80, 80, 0.02))
gm, gnt, greal = base_mat("ground", hexc("#8b84c9"), 1.0)
gnt.links.new(greal.outputs[0], next(n for n in gnt.nodes if n.type == "OUTPUT_MATERIAL").inputs["Surface"])
gcol = greal.inputs["Base Color"]
for f, c in ((1, "#a8a2e0"), (TN, "#a8a2e0"), (TN + 70, "#8068c8")):
    gcol.default_value = (*hexc(c), 1); gcol.keyframe_insert("default_value", frame=f)
    greal.inputs["Emission Color"].default_value = (*hexc(c), 1); greal.inputs["Emission Color"].keyframe_insert("default_value", frame=f)
for f, v in ((1, 0.0), (TN, 0.0), (TN + 70, 0.22)):
    greal.inputs["Emission Strength"].default_value = v; greal.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)
ground = bm_obj("ground", bm, gm)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(4)
for f, en, col, d in ((1, 3.0, (1, 0.96, 0.9), (-0.45, 0.6, -0.75)), (TN, 3.0, (1, 0.96, 0.9), (-0.45, 0.6, -0.75)),
                      (TN + 70, 0.45, (0.75, 0.68, 1.0), (-0.5, 0.75, -0.55))):
    sun.data.energy = en; sun.data.keyframe_insert("energy", frame=f)
    sun.data.color = col; sun.data.keyframe_insert("color", frame=f)
    sun.rotation_euler = Vector(d).to_track_quat("-Z", "Y").to_euler(); sun.keyframe_insert("rotation_euler", frame=f)
# 窗外月光（夜晚從窗戶斜射進來）
moon_l = bpy.data.objects.new("moonlight", bpy.data.lights.new("moonlight", "AREA")); sc.collection.objects.link(moon_l)
moon_l.data.size = 1.0; moon_l.data.color = hexc("#9fb0ff")
moon_l.location = (2.4, D + 0.9, 2.4); moon_l.rotation_euler = Vector((0.15, -1.0, -0.55)).to_track_quat("-Z", "Y").to_euler()
for f, en in ((1, 0), (TN + 30, 0), (TN + 80, 60)):
    moon_l.data.energy = en; moon_l.data.keyframe_insert("energy", frame=f)
LIGHTS.append(("fill", (3.2, 0.6, 2.2), hexc("#b49cff"), 50, "fill", TN + 40))
for nm, p, col, en, kind, on in LIGHTS:
    ld = bpy.data.lights.new(f"L_{nm}", "POINT"); ld.shadow_soft_size = 0.15; ld.color = col
    try:
        ld.use_shadow = kind in ("lamp",)
    except Exception:
        pass
    lo = bpy.data.objects.new(f"L_{nm}", ld); lo.location = p; sc.collection.objects.link(lo)
    ld.energy = 0.0; ld.keyframe_insert("energy", frame=on - 1)
    ld.energy = en; ld.keyframe_insert("energy", frame=on + 6)
    if kind.startswith("ledcyc"):   # 燈光顏色跟燈條色相同步
        idx = float(kind[6:])
        for f in range(TN, T["end"] + 1, 6):
            ld.color = colorsys.hsv_to_rgb(led_hue(f, 0.5, idx), 0.75, 1.0)
            ld.keyframe_insert("color", frame=f)
    if kind == "screen":            # 螢幕光跟著開機閃一下
        for df, v in ((1, 0.2), (3, 1), (5, 0.5), (8, 1)):
            ld.energy = en * v; ld.keyframe_insert("energy", frame=on + df + 6)
stat("lights", len(LIGHTS) + 2)

# ---------- 相機：正交、等角、慢慢旋轉 ----------
pivot = bpy.data.objects.new("cam_pivot", None); sc.collection.objects.link(pivot)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.parent = pivot; cam.location = (0, -30, 0); cam.rotation_euler = (math.pi / 2, 0, 0)
cam.data.type = "ORTHO"; cam.data.clip_end = 100
cam.data.shift_y = P.get("shift_y", -0.07)
sc.camera = cam
C0 = Vector((W / 2, D / 2, 0.9))
shots = [   # (格, 方位角°, 仰角°, ortho, 目標)
    (1, 45, 50, 12.6, C0),
    (110, 40, 40, 11.8, C0),
    (T["furn"] + 20, 48, 38, 11.4, C0),
    (T["elec"] - 20, 52, 36, 10.0, Vector((1.6, 2.4, 0.9))),
    (T["elec"] + 30, 40, 30, 4.8, Vector((0.4, 2.55, 1.05))),
    (T["elec"] + 130, 56, 30, 4.6, Vector((0.4, 2.7, 1.0))),
    (T["decor"] + 30, 50, 36, 10.6, C0),
    (T["mat"] - 10, 38, 36, 10.8, C0),
    (T["mat"] + 120, 52, 34, 11.2, C0),
    (TN + 30, 46, 32, 9.6, Vector((1.8, 2.5, 1.1))),
    (TN + 150, 40, 32, 9.2, Vector((1.8, 2.5, 1.0))),
]
for f, az, el, osc, tg in shots:
    pivot.location = tg; pivot.keyframe_insert("location", frame=f)
    pivot.rotation_euler = (-math.radians(el), 0, math.radians(az)); pivot.keyframe_insert("rotation_euler", frame=f)
    cam.data.ortho_scale = osc; cam.data.keyframe_insert("ortho_scale", frame=f)
# 生命層：跟著貓（每 10 格一個關鍵格）
for f in range(L0 + 6, T["final"] + 1, 10):
    c = cat_pos(f)
    tg = Vector((c.x, c.y, c.z)) * 0.75 + Vector((2.0, 2.3, 0.6)) * 0.25
    pivot.location = tg; pivot.keyframe_insert("location", frame=f)
    pivot.rotation_euler = (-math.radians(33), 0, math.radians(44 + 6 * math.sin((f - L0) / 60))); pivot.keyframe_insert("rotation_euler", frame=f)
    cam.data.ortho_scale = 4.9; cam.data.keyframe_insert("ortho_scale", frame=f)
# 成品：拉遠、慢慢環繞整個模型
for f, az, el, osc in ((T["final"] + 25, 26, 34, 11.4), (T["end"], 62, 30, 10.6)):
    pivot.location = C0; pivot.keyframe_insert("location", frame=f)
    pivot.rotation_euler = (-math.radians(el), 0, math.radians(az)); pivot.keyframe_insert("rotation_euler", frame=f)
    cam.data.ortho_scale = osc; cam.data.keyframe_insert("ortho_scale", frame=f)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", False)),
                  ("shadow_resolution_scale", 1.0), ("use_shadows", True)):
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 0.9), ("Strength", 0.5), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

STATS["pops"] = len(POPS)
STATS["materials"] = len(M)
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "events": sorted(EVENTS)}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "iso_room.blend"))
r.image_settings.file_format = "PNG"
import time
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
        sc.frame_set(fr)
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print("RENDER_TIME", fr, round(time.time() - t0, 2))
print("DONE")
