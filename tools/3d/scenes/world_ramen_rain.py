"""雨夜東京小巷拉麵店：全程式生成、一層一層「長出來」的 Blender 場景（逐層搭建短片用）。
沿用 world_cat_street.py 的做法（mat()+WIPE_T 黏土掃過、pop() 彈出、bmesh 合併、相機＋target、EEVEE+AgX+Bloom），
7 層：1 粗模 → 2 細模 → 3 材質 → 4 道具 → 5 入夜點燈 → 6 雨（雨絲、水面漣漪、鍋子蒸氣、霓虹閃爍）→ 7 成品（推軌到暖簾）。
雨、漣漪、蒸氣都是 Geometry Nodes 用場景時間算的，每一格都在動。
用法：Blender -b --factory-startup -noaudio -P world_ramen_rain.py -- params.json outdir
params: w h samples pct frames[f0,f1] step anim preview_frames frame save_blend raytrace lens exposure bloom resume
"""
import bpy, bmesh, math, random, json, sys, os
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

# 時間軸（格）：每一層開始的格數
T = {"block": 1, "model": 140, "mat": 330, "props": 460, "lights": 620, "rain": 800, "final": 1040, "end": 1260}
T.update(P.get("timeline", {}))
NIGHT0, NIGHT1 = T["lights"] + 25, T["rain"] - 30      # 入夜值 0→1 的區間（線性）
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
C_FX = coll("fx")


def _fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except AttributeError:
        return [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]


def set_interp(idb, mode):
    for fc in _fcurves(idb):
        for kp in fc.keyframe_points:
            kp.interpolation = mode


# ---------- 全域控制值 ----------
def value_group(name):
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
    v = ng.nodes.new("ShaderNodeValue")
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(v.outputs[0], out.inputs[0])
    return ng, v


G_WIPE, V_WIPE = value_group("WIPE_T")      # 材質由左下往右上刷過：z+0.35x < 值 的地方換成真材質
G_NIGHT, V_NIGHT = value_group("NIGHT")     # 0 白天 → 1 入夜（每個發光物件有自己的 on 門檻）
G_FLICK, V_FLICK = value_group("FLICK")     # 壞掉的霓虹閃爍


def key_value(v, pairs):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


key_value(V_WIPE, [(1, -7.0), (T["mat"], -7.0), (T["props"] - 12, 13.0)])
key_value(V_NIGHT, [(1, 0.0), (NIGHT0, 0.0), (NIGHT1, 1.0)])
set_interp(G_NIGHT, "LINEAR")
# 霓虹閃爍：雨層開始後每隔一陣子壞一下（常數插值，真正的跳閃）
rng_f = random.Random(5)
fl = [(1, 1.0)]
f = T["rain"] + 60
while f < T["end"]:
    burst = rng_f.random() < 0.7
    if burst:
        for _ in range(rng_f.randint(2, 5)):
            fl.append((f, rng_f.choice([0.05, 0.15, 0.4]))); f += rng_f.randint(1, 3)
            fl.append((f, 1.0)); f += rng_f.randint(1, 4)
    f += rng_f.randint(30, 70)
fl = [x for x in fl if x[0] < T["end"] - 60] + [(T["end"] - 60, 1.0)]   # 鉤子那兩秒不閃
key_value(V_FLICK, fl)
set_interp(G_FLICK, "CONSTANT")
FLICK_KEYS = fl

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def _ramp(N, L, fac, c0, c1, p0=0.0, p1=1.0):
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = p0, (*c0, 1)
    e[1].position, e[1].color = p1, (*c1, 1)
    L.new(fac, cr.inputs["Fac"])
    return cr


def mat(name, col, rough=0.6, metal=0.0, emis=None, ek=0.0, tex=None, grain="Z", flick=False, clay=True, alpha=None):
    """真材質＋黏土材質混合（掃過值決定）；發光 = 物件自己的 on 門檻 × 入夜值（× 閃爍）。"""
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
    tc = N.new("ShaderNodeTexCoord")
    if tex == "wood":   # 木紋：拉長的 Wave + Noise 扭曲
        mp = N.new("ShaderNodeMapping")   # 順紋方向拉長，讓紋路是細長條
        mp.inputs["Scale"].default_value = {"Z": (1, 1, 0.12), "X": (0.12, 1, 1), "Y": (1, 0.12, 1)}[grain]
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"
        wv.bands_direction = {"Z": "X", "X": "Z", "Y": "Z"}[grain]
        wv.inputs["Scale"].default_value = 9.0; wv.inputs["Distortion"].default_value = 3.5
        wv.inputs["Detail"].default_value = 4.0; wv.inputs["Detail Scale"].default_value = 1.5
        L.new(mp.outputs["Vector"], wv.inputs["Vector"])
        cr = _ramp(N, L, wv.outputs["Fac"], [c * 0.55 for c in col], [min(1, c * 1.2) for c in col], 0.15, 0.85)
        L.new(cr.outputs["Color"], cs)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.12
        L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "stucco":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.0; nz.inputs["Detail"].default_value = 8
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = _ramp(N, L, nz.outputs["Fac"], [c * 0.78 for c in col], col, 0.3, 0.72)
        L.new(cr.outputs["Color"], cs)
        nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 60; nz2.inputs["Detail"].default_value = 4
        L.new(tc.outputs["Object"], nz2.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.18
        L.new(nz2.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "asphalt":   # 濕柏油：粗糙度用雜訊分成「水窪亮面」和「乾一點」
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 14; nz.inputs["Detail"].default_value = 10
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = _ramp(N, L, nz.outputs["Fac"], [c * 0.6 for c in col], [min(1, c * 1.3) for c in col], 0.35, 0.7)
        L.new(cr.outputs["Color"], cs)
        big = N.new("ShaderNodeTexNoise"); big.inputs["Scale"].default_value = 0.35; big.inputs["Detail"].default_value = 3
        L.new(tc.outputs["Object"], big.inputs["Vector"])
        rr = N.new("ShaderNodeMapRange")
        rr.inputs["From Min"].default_value = 0.42; rr.inputs["From Max"].default_value = 0.58
        rr.inputs["To Min"].default_value = rough; rr.inputs["To Max"].default_value = 0.06
        L.new(big.outputs["Fac"], rr.inputs["Value"]); L.new(rr.outputs["Result"], real.inputs["Roughness"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.2
        L.new(nz.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "tiles":
        br = N.new("ShaderNodeTexBrick"); br.inputs["Scale"].default_value = 2.2
        L.new(tc.outputs["Object"], br.inputs["Vector"])
        br.inputs["Color1"].default_value = (*col, 1); br.inputs["Color2"].default_value = (*[c * 0.84 for c in col], 1)
        br.inputs["Mortar"].default_value = (*[c * 0.45 for c in col], 1); br.inputs["Mortar Size"].default_value = 0.015
        br.offset = 0.0; br.squash = 1.0
        L.new(br.outputs["Color"], cs)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.3; bump.invert = True
        L.new(br.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "fabric":
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 40; wv.bands_direction = "Z"
        L.new(tc.outputs["Object"], wv.inputs["Vector"])
        cr = _ramp(N, L, wv.outputs["Fac"], [c * 0.8 for c in col], col)
        L.new(cr.outputs["Color"], cs)
    elif tex == "rand" and isinstance(col, list):
        oi = N.new("ShaderNodeObjectInfo")
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        for i, c in enumerate(col):
            el = e[i] if i < 2 else e.new(0)
            el.position, el.color = i / len(col), (*c, 1)
        L.new(oi.outputs["Random"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
    else:
        cs.default_value = (*col, 1)
    if emis is not None:
        real.inputs["Emission Color"].default_value = (*emis, 1)
        night = gnode(nt, G_NIGHT)
        at = N.new("ShaderNodeAttribute"); at.attribute_type = "OBJECT"; at.attribute_name = "on"
        sub = N.new("ShaderNodeMath"); sub.operation = "SUBTRACT"
        L.new(night.outputs[0], sub.inputs[0]); L.new(at.outputs["Fac"], sub.inputs[1])
        sat = N.new("ShaderNodeMath"); sat.operation = "MULTIPLY"; sat.use_clamp = True; sat.inputs[1].default_value = 12.0
        L.new(sub.outputs[0], sat.inputs[0])
        k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = ek
        L.new(sat.outputs[0], k.inputs[0])
        if flick:
            fk = gnode(nt, G_FLICK)
            k2 = N.new("ShaderNodeMath"); k2.operation = "MULTIPLY"
            L.new(k.outputs[0], k2.inputs[0]); L.new(fk.outputs[0], k2.inputs[1]); k = k2
        L.new(k.outputs[0], real.inputs["Emission Strength"])
    if alpha is not None:
        real.inputs["Alpha"].default_value = alpha
    if not clay:
        M[name] = m
        return m
    cl_ = N.new("ShaderNodeBsdfPrincipled")
    cl_.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); cl_.inputs["Roughness"].default_value = 0.85
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    xs = N.new("ShaderNodeMath"); xs.operation = "MULTIPLY_ADD"; xs.inputs[1].default_value = 0.35
    L.new(sep.outputs["X"], xs.inputs[0]); L.new(sep.outputs["Z"], xs.inputs[2])
    wipe = gnode(nt, G_WIPE)
    mr = N.new("ShaderNodeMath"); mr.operation = "SUBTRACT"
    L.new(wipe.outputs[0], mr.inputs[0]); L.new(xs.outputs[0], mr.inputs[1])
    cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.use_clamp = True; cl.inputs[1].default_value = 2.0
    L.new(mr.outputs[0], cl.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(cl.outputs[0], mix.inputs[0]); L.new(cl_.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


# ---------- 幾何小工具 ----------
def bm_obj(name, bm, material, smooth=False, origin=None, on=None, coll_=None):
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
    if on is not None:
        ob["on"] = on
    stat("objects")
    stat("faces", len(me.polygons))
    return ob


def _xf(bm, vs, c, rot):
    rx, ry, rz = rot
    for ax, a in (("X", rx), ("Y", ry), ("Z", rz)):
        if a:
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(a, 3, ax), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def box(bm, c, s, rot=(0, 0, 0), bev=0.0, seg=2):
    if bev <= 0:
        r = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector(s), verts=r["verts"])
        _xf(bm, r["verts"], c, rot)
        return
    # 倒角後新點可能塞進舊的記憶體槽，不能用索引找：用一個 int 圖層標記「舊點」
    lay = bm.verts.layers.int.get("old") or bm.verts.layers.int.new("old")
    for v in bm.verts:
        v[lay] = 1
    r = bmesh.ops.create_cube(bm, size=1.0)
    for v in r["verts"]:
        v[lay] = 0
    bmesh.ops.scale(bm, vec=Vector(s), verts=r["verts"])
    es = list({e for v in r["verts"] for e in v.link_edges})
    bmesh.ops.bevel(bm, geom=es, offset=min(bev, min(s) * 0.45), offset_type="OFFSET", segments=seg,
                    profile=0.5, affect="EDGES", clamp_overlap=True)
    vs = [v for v in bm.verts if v[lay] == 0]
    _xf(bm, vs, c, rot)


def cyl(bm, c, r1, r2, h, seg=16, axis="Z", rot=(0, 0, 0), sz=None):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    vs = res["verts"]
    if sz:
        bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    _xf(bm, vs, c, rot)


def ico(bm, c, r, sub=2, sz=(1, 1, 1)):
    vs = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)["verts"]
    bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def uvs(bm, c, r, sz=(1, 1, 1), useg=16, vseg=10):
    vs = bmesh.ops.create_uvsphere(bm, u_segments=useg, v_segments=vseg, radius=r)["verts"]
    bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def torus(bm, c, R, r, axis="Z", seg=20, rseg=8):
    vs, ring = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        row = []
        for j in range(rseg):
            b = 2 * math.pi * j / rseg
            p = Vector(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
            row.append(bm.verts.new(p)); vs.append(row[-1])
        ring.append(row)
    for i in range(seg):
        for j in range(rseg):
            bm.faces.new((ring[i][j], ring[(i + 1) % seg][j], ring[(i + 1) % seg][(j + 1) % rseg], ring[i][(j + 1) % rseg]))
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def rod(bm, a, b, r, seg=8):
    a, b = Vector(a), Vector(b); d = b - a
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
    q = d.to_track_quat("Z", "Y")
    bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=res["verts"])
    bmesh.ops.translate(bm, vec=(a + b) / 2, verts=res["verts"])


def stroke(bm, x, y, z, L, th, ang, d=0.02):
    """招牌字的一筆：XZ 平面上一根旋轉過的扁條（ang 度，逆時針）。"""
    box(bm, (x, y, z), (L, d, th), rot=(0, -math.radians(ang), 0), bev=0.006, seg=1)


# ---------- 長出來的動畫 ----------
POPS = []


def tm_fit(f):
    """細模層的彈出時間表寫得比較寬鬆，統一壓進 [model, mat) 這一層裡。"""
    if T["model"] <= f < T["props"]:
        return T["model"] + (f - T["model"]) * 0.58
    return f


def pop(ob, f, kind="grow"):
    f = int(tm_fit(f))
    POPS.append((ob.name, f, kind))
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 2.2), (9, 0.0), (13, 0.12), (17, 0.0)):
            ob.location.z = z + dz; ob.keyframe_insert("location", index=2, frame=f + df)
        ob.location.z = z
        return
    s0 = (1, 1, 0.001) if kind == "rise" else ((0.001, 1, 1) if kind == "slidex" else (0.001, 0.001, 0.001))
    for df, s in ((-1, s0), (0, s0), (7, None), (10, None), (13, (1, 1, 1))):
        if s is None:
            k = 1.08 if df == 7 else 0.97
            s = (1, 1, k) if kind == "rise" else ((k, 1, 1) if kind == "slidex" else (k, k, k))
        ob.scale = s
        ob.keyframe_insert("scale", frame=f + df)
    ob.scale = (1, 1, 1)


def vanish(ob, f):
    """粗模方塊在細模長出來時收掉。"""
    ob.keyframe_insert("scale", frame=f)
    ob.scale = (1, 1, 0.001); ob.keyframe_insert("scale", frame=f + 8)
    ob.hide_render = False; ob.keyframe_insert("hide_render", frame=f + 8)
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=f + 9)
    ob.scale = (1, 1, 1)


def window(t0, t1, i, n):
    return t0 + (t1 - t0) * (i / max(1, n - 1))


TB, TM, TP = T["block"], T["model"], T["props"]
LAMPS = []     # (pos, color, watts, kind, on, shadow, extra)
SWAY = []      # (obj, amp, speed, phase)

# ================= 材質 =================
M_ASPH = mat("asphalt", hexc("#34363b"), rough=0.4, tex="asphalt")
M_WALK = mat("tiles", hexc("#6e6c69"), rough=0.22, tex="tiles")
M_CURB = mat("curb", hexc("#7d7c79"), rough=0.5)
M_STUCCO = mat("stucco", hexc("#b0a294"), rough=0.85, tex="stucco")
M_STUCCO_D = mat("stucco_dark", hexc("#6e6762"), rough=0.85, tex="stucco")
M_WOOD = mat("wood", hexc("#9a6a3f"), rough=0.55, tex="wood", grain="Z")
M_WOODH = mat("wood_h", hexc("#a87445"), rough=0.5, tex="wood", grain="X")
M_WOODD = mat("wood_dark", hexc("#3b2516"), rough=0.6, tex="wood", grain="X")
M_TILE = mat("roof_tile", hexc("#30353b"), rough=0.28, metal=0.1)
M_INK = mat("ink", hexc("#14100c"), rough=0.5)
M_IRON = mat("iron", hexc("#24262a"), rough=0.35, metal=0.85)
M_STEEL = mat("steel", hexc("#9ea3a8"), rough=0.3, metal=0.9)
M_CONC = mat("pole_conc", hexc("#8f8c86"), rough=0.75, tex="stucco")
M_WIRE = mat("wire", hexc("#111111"), rough=0.6)
M_WHITE = mat("vend_body", hexc("#e6e8ea"), rough=0.3)
M_DARKGLASS = mat("dark_glass", hexc("#141a22"), rough=0.05, metal=0.2)
M_NOREN = mat("noren", hexc("#8e1616"), rough=0.9, tex="fabric")
M_SHUTTER = mat("shutter", hexc("#8a9096"), rough=0.45, metal=0.6)
M_PIPE = mat("pipe", hexc("#b9b4ab"), rough=0.5)
M_AC = mat("ac_unit", hexc("#d9d7d0"), rough=0.5)
M_NEI_L = mat("nei_left", hexc("#6f7378"), rough=0.85, tex="stucco")
M_NEI_R = mat("nei_right", hexc("#9c8a78"), rough=0.85, tex="stucco")
M_FAR = mat("far", hexc("#3c414c"), rough=0.9)
# 發光（入夜後依 on 門檻亮）
M_LANTERN = mat("lantern", hexc("#c42a1c"), rough=0.6, emis=hexc("#ff3412"), ek=1.7)
M_INTERIOR = mat("interior", hexc("#c9a77e"), rough=0.8, emis=hexc("#ffb26a"), ek=1.6)
M_VEND = mat("vend_glow", hexc("#e8f1ff"), rough=0.1, emis=hexc("#e3f0ff"), ek=5.0)
M_BULB = mat("bulb", hexc("#fff3dc"), rough=0.2, emis=hexc("#ffdca8"), ek=22.0)
M_WINLIT = mat("win_lit", hexc("#2a2c30"), rough=0.08, emis=hexc("#ffa95a"), ek=0.08)
M_NEON = mat("neon_pink", hexc("#5a1030"), rough=0.3, emis=hexc("#ff2f8a"), ek=9.0, flick=True)
M_NEON_C = mat("neon_cyan", hexc("#103a44"), rough=0.3, emis=hexc("#28e6ff"), ek=7.0, flick=True)
M_FLAME = mat("burner", hexc("#202838"), rough=0.4, emis=hexc("#3a7bff"), ek=12.0)
M_DOORGLASS = mat("door_glass", hexc("#3a3128"), rough=0.08, emis=hexc("#ffbe7a"), ek=0.9)
M_SHOPGLOW = mat("shop_glow", hexc("#2c2824"), rough=0.1, emis=hexc("#ffcf8f"), ek=1.5)
M_EAVE = mat("eave_strip", hexc("#fff0d0"), rough=0.3, emis=hexc("#ffc98a"), ek=1.2)


# ================= 1. 粗模＋2. 細模 =================
def build_ground():
    bm = bmesh.new(); box(bm, (0, -7.0, -0.1), (30, 10.8, 0.2))
    road = bm_obj("road", bm, M_ASPH, origin=(0, -7, 0))
    bm = bmesh.new(); box(bm, (0, -0.8, 0.065), (30, 1.6, 0.13))
    walk = bm_obj("sidewalk", bm, M_WALK, origin=(0, -0.8, 0))
    bm = bmesh.new(); box(bm, (0, -1.66, 0.07), (30, 0.14, 0.15), bev=0.02)
    curb = bm_obj("curb", bm, M_CURB, origin=(0, -1.66, 0))
    pop(road, TB, "rise"); pop(walk, TB + 5, "rise"); pop(curb, TB + 9, "rise")
    # 細節：排水溝蓋、人孔、白線、水窪
    bm = bmesh.new()
    for i in range(-20, 20):
        box(bm, (i * 0.7, -1.82, 0.004), (0.6, 0.22, 0.01))
        for k in range(7):
            box(bm, (i * 0.7 - 0.24 + k * 0.08, -1.82, 0.01), (0.02, 0.2, 0.012))
    grate = bm_obj("gutter_grates", bm, M_IRON, origin=(0, -1.82, 0))
    bm = bmesh.new(); cyl(bm, (1.6, -4.2, 0.006), 0.36, 0.36, 0.012, seg=32)
    for k in range(5):
        torus(bm, (1.6, -4.2, 0.012), 0.06 + k * 0.06, 0.008, seg=24, rseg=4)
    manhole = bm_obj("manhole", bm, M_IRON, origin=(1.6, -4.2, 0))
    bm = bmesh.new()
    box(bm, (0, -2.05, 0.003), (30, 0.1, 0.006)); box(bm, (0, -9.5, 0.003), (30, 0.1, 0.006))
    for i in range(-6, 7):
        box(bm, (i * 2.4, -5.8, 0.003), (1.3, 0.1, 0.006))
    lines = bm_obj("road_paint", bm, mat("paint", hexc("#cfcabb"), rough=0.4), origin=(0, -5.8, 0))
    pop(grate, TM + 4, "slidex"); pop(manhole, TM + 8); pop(lines, TM + 10, "slidex")
    for i, (x, y, r) in enumerate(((-0.6, -2.9, 1.1), (1.8, -3.0, 0.8), (-2.2, -4.6, 1.0), (0.4, -6.4, 1.4), (-3.4, -2.6, 0.7))):
        bm = bmesh.new(); n = 22
        vs = [bm.verts.new((x + r * (1 + 0.22 * math.sin(3 * a + i)) * math.cos(a),
                            y + r * 0.55 * (1 + 0.2 * math.cos(2 * a + i)) * math.sin(a), 0.003))
              for a in (2 * math.pi * j / n for j in range(n))]
        bm.faces.new(vs)
        pud = bm_obj(f"puddle{i}", bm, mat("puddle", hexc("#1a1d22"), rough=0.02), origin=(x, y, 0.003))
        pop(pud, TM + 14 + i * 3)


def build_main():
    # --- 粗模：一樓量體（之後收掉換細模）、樓上、後棟 ---
    bm = bmesh.new(); box(bm, (0, 0.95, 1.54), (4.8, 1.9, 3.08))
    gf_block = bm_obj("block_groundfloor", bm, M_STUCCO, origin=(0, 0.95, 0))
    bm = bmesh.new(); box(bm, (0, 0.13, 5.49), (4.8, 0.26, 4.82))
    upper = bm_obj("upper_floor", bm, M_STUCCO, origin=(0, 0.13, 3.08))
    bm = bmesh.new(); box(bm, (0, 4.0, 3.95), (4.8, 7.6, 7.9))
    back = bm_obj("main_back", bm, M_STUCCO_D, origin=(0, 4, 0))
    pop(gf_block, TB + 14, "rise"); pop(upper, TB + 22, "rise"); pop(back, TB + 18, "rise")
    vanish(gf_block, TM + 6)

    # --- 一樓門面：柱、窗台開口、門框、橫楣 ---
    bm = bmesh.new()
    box(bm, (-2.28, 0.1, 1.54), (0.24, 0.2, 3.08))           # 左柱
    box(bm, (0.375, 0.1, 1.3), (0.15, 0.2, 2.6))             # 窗與門之間
    box(bm, (2.03, 0.1, 1.54), (0.74, 0.2, 3.08))            # 右牆（販賣機後）
    box(bm, (0, 0.1, 2.92), (4.8, 0.2, 0.32))                # 上方牆
    walls = bm_obj("gf_walls", bm, M_STUCCO, origin=(0, 0.1, 0))
    pop(walls, TM + 8, "rise")
    bm = bmesh.new()
    box(bm, (0, -0.02, 2.68), (4.84, 0.1, 0.16), bev=0.015)  # 木橫楣
    box(bm, (-0.885, -0.04, 1.02), (2.65, 0.06, 0.05), bev=0.01)
    for x in (-2.15, 0.31, 0.45, 1.66):                       # 立框
        box(bm, (x, -0.01, 1.3), (0.07, 0.08, 2.6), bev=0.012)
    beams = bm_obj("lintels", bm, M_WOODD, origin=(0, 0, 2.6))
    pop(beams, TM + 14, "grow")

    # --- 店內（亮的後牆、側牆、天花、層架、吊燈、菜單牌） ---
    bm = bmesh.new()
    box(bm, (0.05, 1.8, 1.5), (4.4, 0.06, 3.0))
    # 側牆前緣縮到 y=0.24：原本 0.2 跟 main_back 正面貼齊，左柱旁一直閃（2026-12-22 zfight_check 抓到）
    box(bm, (-2.15, 1.02, 1.5), (0.06, 1.56, 3.0)); box(bm, (2.25, 1.02, 1.5), (0.06, 1.56, 3.0))
    interior = bm_obj("interior_walls", bm, M_INTERIOR, origin=(0, 1.8, 0), on=0.04)
    bm = bmesh.new()
    box(bm, (0.05, 1.0, 2.98), (4.4, 1.6, 0.04)); box(bm, (0.05, 1.0, 0.02), (4.4, 1.6, 0.04))
    for i in range(6):
        box(bm, (-1.9 + i * 0.78, 1.0, 2.9), (0.06, 1.6, 0.1))     # 天花橫木
    box(bm, (-0.9, 1.72, 1.55), (2.2, 0.16, 0.03), bev=0.005)     # 層架
    box(bm, (-0.9, 1.72, 1.95), (2.2, 0.16, 0.03), bev=0.005)
    ceil = bm_obj("interior_wood", bm, M_WOODD, origin=(0, 1, 2.9))
    bm = bmesh.new()   # 菜單木牌：後牆一排直條
    for i in range(10):
        box(bm, (-1.85 + i * 0.2, 1.76, 2.38), (0.15, 0.02, 0.4), bev=0.006)
    menu = bm_obj("menu_tags", bm, M_WOODH, origin=(-1, 1.76, 2.38))
    bm = bmesh.new()
    for i in range(10):
        for k in range(random.randint(3, 5)):
            box(bm, (-1.85 + i * 0.2, 1.745, 2.52 - k * 0.07), (0.018 + random.random() * 0.03, 0.01, 0.035))
    menu_ink = bm_obj("menu_ink", bm, M_INK, origin=(-1, 1.745, 2.38))
    bm = bmesh.new()
    for x in (-1.2, 0.0):   # 吊燈燈罩
        cyl(bm, (x, 0.9, 2.55), 0.04, 0.2, 0.16, seg=20)
        rod(bm, (x, 0.9, 2.63), (x, 0.9, 2.96), 0.006)
    shades = bm_obj("pendant_shades", bm, M_WHITE, origin=(-0.6, 0.9, 2.6))
    bm = bmesh.new()
    for x in (-1.2, 0.0):
        uvs(bm, (x, 0.9, 2.46), 0.05)
    bulbs = bm_obj("pendant_bulbs", bm, M_BULB, origin=(-0.6, 0.9, 2.46), on=0.06)
    bm = bmesh.new()   # 牆上兩張海報框
    box(bm, (1.2, 1.76, 1.95), (0.5, 0.03, 0.66), bev=0.01); box(bm, (1.9, 1.76, 1.7), (0.3, 0.03, 0.4), bev=0.01)
    posters = bm_obj("posters", bm, mat("poster", hexc("#e9e2d2"), rough=0.7), origin=(1.5, 1.76, 1.8))
    for i, o in enumerate((interior, ceil, menu, menu_ink, shades, bulbs, posters)):
        pop(o, TM + 20 + i * 4, "grow")

    # --- 吧台：直條木板正面、檯面、托架 ---
    bm = bmesh.new()
    for i in range(18):
        box(bm, (-2.1 + i * 0.137 + 0.068, -0.03, 0.5), (0.13, 0.06, 1.0), bev=0.008, seg=1)
    planks = bm_obj("counter_planks", bm, M_WOOD, origin=(-0.9, 0, 0))
    bm = bmesh.new()
    box(bm, (-0.9, 0.15, 1.08), (2.6, 0.95, 0.06), bev=0.02)
    for x in (-1.9, -0.9, 0.1):
        box(bm, (x, -0.24, 0.98), (0.05, 0.12, 0.14), bev=0.01)
    top = bm_obj("counter_top", bm, M_WOODH, origin=(-0.9, 0.15, 1.08))
    bm = bmesh.new()
    box(bm, (-0.9, 0.85, 0.85), (2.6, 0.5, 0.05)); box(bm, (-0.9, 1.05, 0.45), (2.6, 0.08, 0.8))
    kitchen = bm_obj("back_counter", bm, M_STEEL, origin=(-0.9, 0.85, 0.85))
    for o, k in ((planks, "rise"), (top, "grow"), (kitchen, "grow")):
        pop(o, TM + 30 + [planks, top, kitchen].index(o) * 5, k)

    # --- 木拉門：框、下半直條、上半玻璃格 ---
    bm = bmesh.new()
    x0, x1, z1 = 0.5, 1.62, 2.55
    xc = (x0 + x1) / 2
    box(bm, (x0 + 0.03, -0.02, z1 / 2), (0.06, 0.06, z1), bev=0.01); box(bm, (x1 - 0.03, -0.02, z1 / 2), (0.06, 0.06, z1), bev=0.01)
    box(bm, (xc, -0.02, z1 - 0.03), (x1 - x0, 0.06, 0.06), bev=0.01); box(bm, (xc, -0.02, 0.05), (x1 - x0, 0.06, 0.1), bev=0.01)
    box(bm, (xc, -0.02, 1.0), (x1 - x0, 0.06, 0.06), bev=0.01)
    for i in range(1, 3):   # 上半格子
        box(bm, (x0 + i * (x1 - x0) / 3, -0.03, 1.77), (0.025, 0.04, 1.5))
    for k in range(1, 4):
        box(bm, (xc, -0.03, 1.0 + k * 0.38), (x1 - x0, 0.04, 0.025))
    for i in range(8):      # 下半直條
        box(bm, (x0 + 0.1 + i * 0.13, -0.035, 0.55), (0.06, 0.03, 0.84), bev=0.006, seg=1)
    door = bm_obj("sliding_door", bm, M_WOOD, origin=(xc, 0, 0))
    bm = bmesh.new(); box(bm, (xc, 0.0, 1.78), (x1 - x0 - 0.08, 0.02, 1.5))
    dglass = bm_obj("door_glass", bm, M_DOORGLASS, origin=(xc, 0, 1.78), on=0.08)
    bm = bmesh.new(); box(bm, (x0 + 0.12, -0.07, 1.15), (0.03, 0.03, 0.28), bev=0.008)
    box(bm, (x0 + 0.12, -0.06, 1.05), (0.05, 0.02, 0.06))
    handle = bm_obj("door_handle", bm, M_IRON, origin=(x0 + 0.12, -0.07, 1.15))
    pop(door, TM + 46, "rise"); pop(dglass, TM + 52, "grow"); pop(handle, TM + 56)

    # --- 瓦片屋簷 ---
    a = math.atan2(0.28, 0.95); Ls = 0.99
    bm = bmesh.new(); box(bm, (0, -0.475, 3.03), (4.95, Ls, 0.05), rot=(a, 0, 0))
    for i in range(16):   # 簷下椽木
        box(bm, (-2.4 + i * 0.32, -0.45, 2.95), (0.05, 0.92, 0.07), rot=(a, 0, 0))
    box(bm, (0, -0.94, 2.76), (4.98, 0.05, 0.14), bev=0.015)     # 簷口封板
    slab = bm_obj("eave_slab", bm, M_WOODD, origin=(0, 0, 3.08))
    pop(slab, TB + 30, "grow")
    tiles = []
    ncol = 21
    for i in range(ncol):
        x = -2.4 + i * 0.24
        bm = bmesh.new()
        for k in range(4):
            s = 0.15 + k * 0.24
            cyl(bm, (x, -s * math.cos(a), 3.1 - s * math.sin(a)), 0.105, 0.098, 0.3, seg=12, axis="Y",
                rot=(a, 0, 0), sz=(1, 1, 0.5))
        cyl(bm, (x, -0.97 * math.cos(a), 3.1 - 0.97 * math.sin(a)), 0.1, 0.1, 0.04, seg=14, axis="Y", rot=(a, 0, 0))
        tiles.append(bm_obj(f"tiles{i:02d}", bm, M_TILE, smooth=True, origin=(x, -0.5, 2.95)))
    bm = bmesh.new(); box(bm, (0, -0.02, 3.17), (4.98, 0.12, 0.1), bev=0.02)
    flash = bm_obj("eave_flashing", bm, M_TILE, origin=(0, 0, 3.17))
    for i, o in enumerate(tiles):
        pop(o, TM + 60 + i * 2, "grow")
    pop(flash, TM + 60 + ncol * 2 + 2, "slidex")
    bm = bmesh.new(); box(bm, (0, -0.86, 2.7), (4.6, 0.03, 0.02))
    strip = bm_obj("eave_light", bm, M_EAVE, origin=(0, -0.86, 2.7), on=0.16)
    pop(strip, TM + 108)
    LAMPS.append(((0, -0.75, 2.6), hexc("#ffc98a"), 15, "eave", 0.16, False, None))

    # --- 木招牌＋「ラーメン」筆畫＋兩盞鵝頸燈 ---
    bm = bmesh.new(); box(bm, (0, -0.06, 3.78), (3.0, 0.1, 0.72), bev=0.01)
    board = bm_obj("sign_board", bm, mat("sign_wood", hexc("#c8a476"), rough=0.6, tex="wood", grain="X"), origin=(0, -0.06, 3.78))
    bm = bmesh.new()
    for (x, z, sx, sz) in ((0, 4.16, 3.14, 0.06), (0, 3.4, 3.14, 0.06), (-1.54, 3.78, 0.06, 0.82), (1.54, 3.78, 0.06, 0.82)):
        box(bm, (x, -0.1, z), (sx, 0.08, sz), bev=0.012)
    frame = bm_obj("sign_frame", bm, M_WOODD, origin=(0, -0.1, 3.78))
    bm = bmesh.new(); y = -0.12; cz = 3.78
    c = -1.05   # ラ
    stroke(bm, c, y, cz + 0.17, 0.24, 0.055, 0); stroke(bm, c, y, cz + 0.05, 0.34, 0.055, 0)
    stroke(bm, c + 0.15, y, cz - 0.03, 0.16, 0.055, 80); stroke(bm, c + 0.03, y, cz - 0.15, 0.3, 0.055, 38)
    c = -0.35   # ー
    stroke(bm, c, y, cz, 0.42, 0.06, 0)
    c = 0.35    # メ
    stroke(bm, c, y, cz, 0.46, 0.06, 55); stroke(bm, c - 0.06, y, cz, 0.24, 0.055, -42)   # 長撇（右上→左下）＋短點（左中→右下）交叉
    c = 1.05    # ン
    stroke(bm, c - 0.13, y, cz + 0.12, 0.11, 0.055, -35); stroke(bm, c + 0.03, y, cz - 0.04, 0.4, 0.06, 38)
    glyphs = bm_obj("sign_glyphs", bm, M_INK, origin=(0, y, cz))
    bm = bmesh.new()
    for x in (-0.8, 0.8):
        rod(bm, (x, 0.0, 4.35), (x, -0.4, 4.42), 0.012)
        cyl(bm, (x, -0.42, 4.38), 0.05, 0.035, 0.12, seg=14, rot=(math.radians(-35), 0, 0))
    goose = bm_obj("gooseneck", bm, M_IRON, origin=(0, -0.2, 4.38))
    pop(board, TM + 112, "slidex"); pop(frame, TM + 116); pop(glyphs, TM + 122); pop(goose, TM + 128)
    for x in (-0.8, 0.8):
        LAMPS.append(((x, -0.45, 4.3), hexc("#ffe2b8"), 22, "spot", 0.5, False, (0, 1.0)))

    # --- 暖簾：桿＋五片布（原點在桿上，雨層會隨風擺） ---
    bm = bmesh.new(); cyl(bm, (-0.25, -0.13, 2.58), 0.022, 0.022, 3.95, seg=12, axis="X")
    for x in (-2.2, 1.7):
        uvs(bm, (x, -0.13, 2.58), 0.035)
    rodo = bm_obj("noren_rod", bm, M_WOODD, origin=(-0.25, -0.13, 2.58))
    pop(rodo, TM + 132, "slidex")
    norens = []
    for i in range(5):
        x = -2.12 + i * 0.77 + 0.37
        bm = bmesh.new()
        # 布：細分平面＋一點波浪（不是平板）
        nx, nz = 8, 6
        vv = [[bm.verts.new((x - 0.36 + 0.72 * u / nx, -0.13 + 0.012 * math.sin(u * 1.7 + i), 2.56 - 0.5 * w / nz))
               for u in range(nx + 1)] for w in range(nz + 1)]
        for w in range(nz):
            for u in range(nx):
                bm.faces.new((vv[w][u], vv[w][u + 1], vv[w + 1][u + 1], vv[w + 1][u]))
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.012)
        for k in range(3):   # 布環
            torus(bm, (x - 0.25 + k * 0.25, -0.13, 2.58), 0.035, 0.008, axis="X", seg=12, rseg=4)
        o = bm_obj(f"noren{i}", bm, M_NOREN, smooth=True, origin=(x, -0.13, 2.58))
        norens.append(o); SWAY.append((o, 0.07, 1.3, i * 0.9))
        pop(o, TM + 138 + i * 4, "grow")
    # --- 三顆紅燈籠（從簷下掉下來；原點在吊鉤） ---
    for i, x in enumerate((-1.85, -0.5, 1.2)):
        yc, zc, ztop = -0.55, 2.34, 2.88
        bm = bmesh.new()
        uvs(bm, (x, yc, zc), 0.23, sz=(1, 1, 1.3), useg=20, vseg=12)
        lan = bm_obj(f"lantern{i}", bm, M_LANTERN, smooth=True, origin=(x, yc, ztop), on=0.2 + i * 0.1)
        bm = bmesh.new()
        for k in range(7):   # 竹骨：沿橢圓的細環
            t = -0.8 + k * (1.6 / 6)
            rr = 0.232 * math.sqrt(max(0.0, 1 - t * t))
            torus(bm, (x, yc, zc + 0.3 * t), rr, 0.005, seg=24, rseg=4)
        cyl(bm, (x, yc, zc + 0.29), 0.11, 0.11, 0.07, seg=18); cyl(bm, (x, yc, zc - 0.29), 0.11, 0.11, 0.07, seg=18)
        rod(bm, (x, yc, zc + 0.32), (x, yc, ztop), 0.006)
        torus(bm, (x, yc, ztop - 0.02), 0.025, 0.005, axis="X", seg=12, rseg=4)
        box(bm, (x, yc, zc - 0.42), (0.03, 0.03, 0.16))
        # 燈籠正面的黑字（兩三筆）
        fy = yc - 0.235
        stroke(bm, x - 0.02, fy, zc + 0.08, 0.12, 0.03, 10, d=0.01); stroke(bm, x + 0.02, fy, zc - 0.04, 0.16, 0.03, -60, d=0.01)
        stroke(bm, x - 0.05, fy, zc - 0.09, 0.08, 0.03, 30, d=0.01)
        ribs = bm_obj(f"lantern_ribs{i}", bm, M_INK, origin=(x, yc, ztop))
        ribs.parent = lan; ribs.location = (0, 0, 0)
        SWAY.append((lan, 0.06, 0.9 + i * 0.17, i * 1.7))
        pop(lan, TM + 166 + i * 6, "drop")
        LAMPS.append(((x, yc - 0.55, zc - 0.45), hexc("#ff5a2a"), 30, "lantern", 0.2 + i * 0.1, False, None))

    # --- 樓上窗、冷氣、排水管 ---
    bm = bmesh.new()
    x0, x1, z0, z1 = -1.1, 1.3, 4.55, 6.35
    for (cx, cz, sx, sz) in (((x0 + x1) / 2, z0, x1 - x0 + 0.16, 0.08), ((x0 + x1) / 2, z1, x1 - x0 + 0.16, 0.08),
                             (x0, (z0 + z1) / 2, 0.08, z1 - z0), (x1, (z0 + z1) / 2, 0.08, z1 - z0),
                             ((x0 + x1) / 2, (z0 + z1) / 2, 0.05, z1 - z0)):
        box(bm, (cx, -0.04, cz), (sx, 0.1, sz), bev=0.012)
    box(bm, ((x0 + x1) / 2, -0.1, z0 - 0.07), (x1 - x0 + 0.3, 0.2, 0.05), bev=0.01)   # 窗台
    wframe = bm_obj("upper_window_frame", bm, M_WOODD, origin=(0.1, 0, 5.4))
    bm = bmesh.new()
    for k in range(9):   # 鐵窗格柵
        rod(bm, (x0 + 0.1 + k * 0.27, -0.16, z0), (x0 + 0.1 + k * 0.27, -0.16, z0 + 0.9), 0.008)
    rod(bm, (x0 + 0.05, -0.16, z0 + 0.9), (x1 - 0.05, -0.16, z0 + 0.9), 0.01)
    grill = bm_obj("window_grill", bm, M_IRON, origin=(0.1, -0.16, 4.55))
    pop(grill, TM + 202)
    bm = bmesh.new(); box(bm, (0.1, -0.01, 5.45), (x1 - x0 - 0.05, 0.02, z1 - z0 - 0.05))
    wglass = bm_obj("upper_window_glass", bm, M_WINLIT, origin=(0.1, 0, 5.45), on=0.82)
    bm = bmesh.new()
    box(bm, (1.95, -0.3, 4.75), (0.78, 0.3, 0.55), bev=0.03)
    box(bm, (1.95, -0.3, 4.44), (0.6, 0.34, 0.04))
    acu = bm_obj("ac_unit", bm, M_AC, origin=(1.95, -0.3, 4.75))
    bm = bmesh.new()
    torus(bm, (1.83, -0.455, 4.75), 0.19, 0.012, axis="Y", seg=24, rseg=4)
    for k in range(7):
        box(bm, (1.83, -0.46, 4.6 + k * 0.05), (0.36, 0.01, 0.01))
    rod(bm, (1.6, -0.18, 4.5), (1.6, -0.08, 4.2), 0.02); rod(bm, (1.6, -0.08, 4.2), (1.6, -0.08, 3.25), 0.022)
    rod(bm, (2.3, -0.18, 4.5), (2.3, -0.18, 4.4), 0.015)
    acg = bm_obj("ac_grille", bm, M_IRON, origin=(1.95, -0.3, 4.75))
    bm = bmesh.new()
    cyl(bm, (-2.3, -0.12, 3.9), 0.055, 0.055, 7.8, seg=14)
    for k in range(9):
        torus(bm, (-2.3, -0.12, 0.6 + k * 0.85), 0.06, 0.008, seg=14, rseg=4)
    box(bm, (-0.05, -0.1, 7.75), (4.9, 0.16, 0.1), bev=0.02)    # 屋簷天溝
    box(bm, (-2.0, -0.12, 0.5), (0.3, 0.16, 0.36), bev=0.02)    # 瓦斯錶箱
    pipes = bm_obj("pipes", bm, M_PIPE, origin=(-2.3, -0.12, 0))
    bm = bmesh.new(); box(bm, (0, 0.13, 8.02), (4.86, 0.3, 0.25), bev=0.02)
    parapet = bm_obj("parapet", bm, M_STUCCO_D, origin=(0, 0.13, 7.9))
    for i, (o, k) in enumerate(((wframe, "grow"), (wglass, "grow"), (acu, "grow"), (acg, "grow"), (pipes, "rise"), (parapet, "slidex"))):
        pop(o, TM + 178 + i * 4, k)


def build_vending():
    x, y = 2.15, -0.33
    bm = bmesh.new(); box(bm, (x, y, 0.06 + 0.13 + 0.92), (0.86, 0.64, 1.84), bev=0.04, seg=3)
    body = bm_obj("vend_body", bm, M_WHITE, origin=(x, y, 0.13))
    pop(body, TB + 40, "rise")
    fy = y - 0.33
    bm = bmesh.new(); box(bm, (x, fy - 0.005, 1.52), (0.72, 0.01, 0.72))
    panel = bm_obj("vend_panel", bm, M_VEND, origin=(x, fy, 1.52), on=0.6)
    bm = bmesh.new()
    for k in range(4):   # 層板
        box(bm, (x, fy - 0.06, 1.2 + k * 0.22), (0.72, 0.11, 0.015))
    for (cx_, cz_, sx_, sz_) in ((x, 1.9, 0.8, 0.04), (x, 1.14, 0.8, 0.04), (x - 0.38, 1.52, 0.04, 0.8), (x + 0.38, 1.52, 0.04, 0.8)):
        box(bm, (cx_, fy - 0.06, cz_), (sx_, 0.12, sz_), bev=0.01)
    box(bm, (x, fy - 0.01, 0.72), (0.5, 0.04, 0.16), bev=0.01)   # 取物口
    box(bm, (x + 0.27, fy - 0.01, 1.03), (0.1, 0.03, 0.18), bev=0.01)   # 投幣
    for k in range(8):
        cyl(bm, (x - 0.3 + k * 0.085, fy - 0.005, 1.13), 0.012, 0.012, 0.02, seg=10, axis="Y")   # 按鈕列
    box(bm, (x, fy - 0.0, 0.25), (0.8, 0.04, 0.1))              # 下方通風
    for k in range(10):
        box(bm, (x - 0.33 + k * 0.073, fy - 0.025, 0.25), (0.02, 0.02, 0.07))
    trim = bm_obj("vend_trim", bm, M_IRON, origin=(x, fy, 1.0))
    bm = bmesh.new(); box(bm, (x, fy - 0.005, 0.93), (0.62, 0.02, 0.24))
    ad = bm_obj("vend_ad", bm, mat("vend_ad", hexc("#d8452c"), rough=0.3, emis=hexc("#ff7a4a"), ek=1.5), origin=(x, fy, 0.93), on=0.62)
    pop(panel, TM + 196, "grow"); pop(trim, TM + 200); pop(ad, TM + 204)
    # 瓶子：三排 × 8 支，四種顏色各一個物件（一排一排彈出）
    cols = [hexc("#e23c2c"), hexc("#3fae4a"), hexc("#f2c33a"), hexc("#3a78d8")]
    n = 0
    for row in range(3):
        groups = [bmesh.new() for _ in cols]
        for k in range(8):
            g = (k + row * 3) % 4
            bx, bz = x - 0.3 + k * 0.085, 1.22 + row * 0.22
            cyl(groups[g], (bx, fy - 0.06, bz + 0.07), 0.026, 0.026, 0.13, seg=10)
            cyl(groups[g], (bx, fy - 0.06, bz + 0.16), 0.026, 0.012, 0.05, seg=10)
            cyl(groups[g], (bx, fy - 0.06, bz + 0.195), 0.013, 0.013, 0.02, seg=10)
        for g, b_ in enumerate(groups):
            if len(b_.verts):
                o = bm_obj(f"bottles{row}_{g}", b_, mat(f"bottle{g}", cols[g], rough=0.2, emis=cols[g], ek=0.6),
                           origin=(x, fy, 1.2 + row * 0.22), on=0.62)
                pop(o, TM + 208 + n * 2); n += 1
            else:
                b_.free()
    LAMPS.append(((x - 0.1, y - 1.1, 1.3), hexc("#d8ecff"), 80, "vend", 0.6, False, None))


def build_neighbours():
    # 左鄰：鐵捲門＋直立霓虹招牌
    bm = bmesh.new(); box(bm, (-5.25, 3.9, 4.75), (5.6, 7.6, 9.5))
    lb = bm_obj("nei_left", bm, M_NEI_L, origin=(-5.25, 3.9, 0))
    bm = bmesh.new(); box(bm, (5.3, 3.8, 3.4), (5.7, 7.8, 6.8))
    rb = bm_obj("nei_right", bm, M_NEI_R, origin=(5.3, 3.8, 0))
    pop(lb, TB + 26, "rise"); pop(rb, TB + 34, "rise")
    bm = bmesh.new()
    box(bm, (-4.7, 0.06, 1.35), (3.6, 0.12, 2.7))
    for k in range(40):
        box(bm, (-4.7, -0.01, 0.08 + k * 0.066), (3.56, 0.025, 0.03))
    box(bm, (-4.7, -0.05, 2.78), (3.8, 0.2, 0.22), bev=0.02)
    shutter = bm_obj("nei_shutter", bm, M_SHUTTER, origin=(-4.7, 0, 0))
    pop(shutter, TM + 220, "rise")
    lit, dark, frm = bmesh.new(), bmesh.new(), bmesh.new()
    for fl in range(1, 3):
        for c in range(3):
            wx, wz = -7.0 + c * 1.5, fl * 3.0 + 1.6
            tgt = lit if (c + fl) % 2 == 0 else dark
            box(tgt, (wx, -0.01, wz), (0.9, 0.03, 1.2))
            box(frm, (wx, -0.04, wz - 0.65), (1.05, 0.14, 0.06), bev=0.01)
            box(frm, (wx, -0.03, wz + 0.64), (1.0, 0.06, 0.06))
            if random.random() < 0.5:
                box(frm, (wx + 0.65, -0.25, wz - 0.85), (0.5, 0.3, 0.4), bev=0.02)
    for c in range(3):   # 右鄰樓上
        wx, wz = 3.5 + c * 1.6, 4.4
        tgt = lit if c != 1 else dark
        box(tgt, (wx, -0.01, wz), (1.0, 0.03, 1.3))
        box(frm, (wx, -0.04, wz - 0.7), (1.1, 0.14, 0.06), bev=0.01)
    box(frm, (4.95, -0.5, 3.55), (3.6, 1.0, 0.06))                # 右鄰陽台
    for k in range(25):
        rod(frm, (3.2 + k * 0.145, -0.98, 3.58), (3.2 + k * 0.145, -0.98, 4.4), 0.008)
    rod(frm, (3.15, -0.98, 4.42), (6.75, -0.98, 4.42), 0.02)
    o1 = bm_obj("nei_win_lit", lit, M_WINLIT, origin=(0, 0, 4), on=0.86)
    o2 = bm_obj("nei_win_dark", dark, M_DARKGLASS, origin=(0, 0, 4))
    o3 = bm_obj("nei_frames", frm, M_IRON, origin=(0, 0, 4))
    for i, o in enumerate((o2, o1, o3)):
        pop(o, TM + 226 + i * 4)
    # 右鄰一樓：玻璃店面＋藍色遮雨棚
    bm = bmesh.new(); box(bm, (4.75, -0.02, 1.35), (3.4, 0.04, 2.3))
    shop = bm_obj("nei_shop_glass", bm, M_SHOPGLOW, origin=(4.75, 0, 1.3), on=0.9)
    bm = bmesh.new()
    for x in (3.0, 4.15, 5.3, 6.45):
        box(bm, (x, -0.08, 1.3), (0.08, 0.1, 2.6), bev=0.01)   # 比 nei_right 牆面（y=-0.1）凸出 3 cm，原本貼齊會閃
    box(bm, (4.75, -0.085, 2.55), (3.6, 0.1, 0.08))
    vv = [bm.verts.new(v) for v in ((2.9, 0, 3.1), (6.6, 0, 3.1), (6.6, -0.9, 2.75), (2.9, -0.9, 2.75))]
    bm.faces.new(vv); bmesh.ops.solidify(bm, geom=[f for f in bm.faces if len(f.verts) == 4 and f.verts[0] in vv], thickness=0.03)
    sframe = bm_obj("nei_shop_frame", bm, mat("awn_blue", hexc("#2c5a7a"), rough=0.6), origin=(4.75, 0, 2.5))
    pop(shop, TM + 238); pop(sframe, TM + 242)
    LAMPS.append(((4.75, -0.9, 1.6), hexc("#ffcf8f"), 90, "shop", 0.9, False, None))
    # 直立霓虹招牌（會閃）
    sx, sy = -3.35, -0.45
    bm = bmesh.new(); box(bm, (sx, sy, 4.6), (0.16, 0.7, 2.6), bev=0.03)
    rod(bm, (sx, 0.1, 5.7), (sx, sy + 0.35, 5.7), 0.02); rod(bm, (sx, 0.1, 3.5), (sx, sy + 0.35, 3.5), 0.02)
    nbox = bm_obj("neon_box", bm, mat("neon_box", hexc("#1d1f25"), rough=0.4, metal=0.4), origin=(sx, sy, 4.6))
    bm = bmesh.new()
    for s in (-1, 1):   # 兩面發光字塊
        for k in range(4):
            box(bm, (sx + s * 0.085, sy, 3.7 + k * 0.6), (0.01, 0.46, 0.42), bev=0.01)
    nface = bm_obj("neon_face", bm, M_NEON, origin=(sx, sy, 4.6), on=0.72)
    bm = bmesh.new()
    for s in (-1, 1):
        for k in range(4):
            for e in ((0, 0.23, 0.44, 0.02), (0, -0.23, 0.44, 0.02)):
                box(bm, (sx + s * 0.09, sy + e[1], 3.7 + k * 0.6), (0.012, e[3], e[2]))
            box(bm, (sx + s * 0.09, sy, 3.7 + k * 0.6 + 0.22), (0.012, 0.48, 0.02))
    nrim = bm_obj("neon_rim", bm, M_NEON_C, origin=(sx, sy, 4.6), on=0.74)
    pop(nbox, TM + 248, "rise"); pop(nface, TM + 254); pop(nrim, TM + 258)
    LAMPS.append(((sx - 0.2, sy - 0.6, 4.6), hexc("#ff3a8f"), 45, "neon", 0.72, False, None))
    # 遠景剪影樓＋窗點
    bm = bmesh.new(); bm2 = bmesh.new()
    x = -16
    while x < 16:
        w = random.uniform(3, 6); h = random.uniform(11, 20)
        box(bm, (x + w / 2, 16, h / 2), (w - 0.2, 5, h))
        for r_ in range(int(h // 2.2)):
            for c in range(int(w // 1.2)):
                if random.random() < 0.35:
                    box(bm2, (x + 0.6 + c * 1.2, 13.45, 1.6 + r_ * 2.2), (0.5, 0.05, 0.8))
        x += w
    far = bm_obj("far_towers", bm, M_FAR, origin=(0, 16, 0))
    farw = bm_obj("far_windows", bm2, mat("far_win", hexc("#2a2f3a"), rough=0.3, emis=hexc("#ffd59a"), ek=2.2), origin=(0, 13.4, 0), on=0.9)
    pop(far, TB + 50, "rise"); pop(farw, TM + 262)


def catenary(p0, p1, sag, n=28):
    p0, p1 = Vector(p0), Vector(p1)
    return [p0.lerp(p1, i / (n - 1)) - Vector((0, 0, sag * 4 * (i / (n - 1)) * (1 - i / (n - 1)))) for i in range(n)]


def wire(name, pts, r, material, f_start, f_len=22):
    f_start = int(tm_fit(f_start))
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
    stat("wires")
    return ob


def build_pole():
    px, py = -3.0, -1.42
    bm = bmesh.new(); cyl(bm, (px, py, 4.6), 0.15, 0.11, 9.2, seg=16)
    pole = bm_obj("pole", bm, M_CONC, origin=(px, py, 0))
    pop(pole, TB + 46, "rise")
    bm = bmesh.new()
    box(bm, (px, py, 8.6), (1.9, 0.12, 0.12), bev=0.02); box(bm, (px, py, 8.0), (1.4, 0.1, 0.1), bev=0.02)
    for xx in (-0.8, -0.3, 0.3, 0.8):
        cyl(bm, (px + xx, py, 8.72), 0.03, 0.04, 0.12, seg=10)
    for k in range(10):   # 腳踏釘
        s = 1 if k % 2 else -1
        rod(bm, (px, py, 2.2 + k * 0.45), (px + s * 0.26, py, 2.2 + k * 0.45), 0.014)
    cyl(bm, (px + 0.3, py + 0.05, 6.9), 0.24, 0.24, 0.75, seg=18)          # 變壓器
    cyl(bm, (px + 0.3, py + 0.05, 7.3), 0.26, 0.26, 0.05, seg=18)
    rod(bm, (px, py, 5.6), (px + 1.0, py, 5.75), 0.03)                     # 路燈臂
    box(bm, (px + 1.05, py, 5.7), (0.35, 0.16, 0.08), bev=0.02)
    box(bm, (px, py - 0.14, 2.5), (0.22, 0.02, 0.5))                       # 電線桿上的地址牌
    fix = bm_obj("pole_hardware", bm, M_IRON, origin=(px, py, 6))
    bm = bmesh.new(); box(bm, (px + 1.05, py, 5.65), (0.28, 0.12, 0.02))
    lamp = bm_obj("street_lamp", bm, M_BULB, origin=(px + 1.05, py, 5.65), on=0.12)
    bm = bmesh.new(); box(bm, (px, py - 0.155, 2.5), (0.2, 0.01, 0.46))
    plate = bm_obj("pole_plate", bm, mat("plate", hexc("#2a5fb0"), rough=0.4), origin=(px, py, 2.5))
    pop(fix, TM + 266); pop(lamp, TM + 270); pop(plate, TM + 272)
    LAMPS.append(((px + 1.05, py, 5.45), hexc("#ffd9a0"), 100, "street", 0.12, True, None))
    k = 0
    for j, (xx, zz) in enumerate(((-0.8, 8.72), (-0.3, 8.72), (0.3, 8.72), (0.8, 8.72))):
        a = (px + xx, py, zz)
        wire(f"line_r{j}", catenary(a, (11, py + 1.2 + j * 0.3, 8.3 + 0.2 * j), 0.9 + 0.12 * j), 0.013, M_WIRE, TM + 274 + k * 3); k += 1
        wire(f"line_l{j}", catenary(a, (-14, py - 0.4, 8.4), 0.5), 0.013, M_WIRE, TM + 274 + k * 3); k += 1
    wire("drop_main", catenary((px + 0.3, py, 8.0), (-2.4, -0.06, 6.6), 0.25), 0.012, M_WIRE, TM + 300)
    wire("drop_main2", catenary((px - 0.3, py, 8.0), (-2.38, -0.06, 6.3), 0.35), 0.01, M_WIRE, TM + 304)
    wire("ac_cable", catenary((1.55, -0.18, 4.55), (-2.2, -0.15, 4.4), 0.12), 0.012, M_WIRE, TM + 306)
    wire("cable_bundle", [Vector((-2.25, -0.2, 7.6)), Vector((-2.25, -0.2, 3.3)), Vector((-2.1, -0.2, 3.25)),
                          Vector((-1.7, -0.2, 3.25))], 0.018, M_WIRE, TM + 308)


# ================= 4. 道具 =================
def bicycle(x, y, rz, name):
    bm = bmesh.new()
    torus(bm, (0, -0.52, 0.33), 0.31, 0.022, axis="X"); torus(bm, (0, 0.52, 0.33), 0.31, 0.022, axis="X")
    for k in range(10):   # 輻條
        a = k * math.pi / 5
        for yc in (-0.52, 0.52):
            rod(bm, (0, yc, 0.33), (0, yc + 0.3 * math.cos(a), 0.33 + 0.3 * math.sin(a)), 0.003, seg=4)
    for a, b in (((0, -0.52, 0.33), (0, -0.05, 0.75)), ((0, -0.05, 0.75), (0, 0.45, 0.75)), ((0, 0.45, 0.75), (0, 0.52, 0.33)),
                 ((0, -0.05, 0.75), (0, 0.1, 0.33)), ((0, 0.1, 0.33), (0, 0.52, 0.33)), ((0, 0.45, 0.75), (0, 0.5, 0.95))):
        rod(bm, a, b, 0.018)
    box(bm, (0, -0.05, 0.8), (0.1, 0.22, 0.05), bev=0.02); box(bm, (0, 0.5, 0.95), (0.5, 0.03, 0.03))
    box(bm, (0, 0.66, 0.78), (0.3, 0.24, 0.18))
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=bm.verts[:])
    bmesh.ops.translate(bm, vec=Vector((x, y, 0.13)), verts=bm.verts[:])
    return bm_obj(name, bm, mat("bike_blue", hexc("#2f6d9e"), rough=0.35, metal=0.5), origin=(x, y, 0.13))


def build_props():
    items = []
    # 吧台上：兩口大湯鍋＋爐子（藍火）、碗、水壺、筷筒、杯子
    POTS.extend([(-1.55, 0.3, 1.47), (-0.75, 0.3, 1.47)])
    for i, (x, y, z) in enumerate(POTS):
        bm = bmesh.new()
        box(bm, (x, y, 1.14), (0.42, 0.42, 0.06), bev=0.01)          # 爐座
        cyl(bm, (x, y, 1.31), 0.2, 0.2, 0.3, seg=24)                  # 鍋身
        torus(bm, (x, y, 1.46), 0.2, 0.015, seg=24, rseg=6)          # 鍋口
        for s in (-1, 1):
            torus(bm, (x + s * 0.22, y, 1.4), 0.04, 0.01, axis="X", seg=12, rseg=4)   # 把手
        pot = bm_obj(f"pot{i}", bm, M_STEEL, smooth=False, origin=(x, y, 1.11))
        bm = bmesh.new(); torus(bm, (x, y, 1.175), 0.13, 0.012, seg=20, rseg=4)
        flame = bm_obj(f"burner{i}", bm, M_FLAME, origin=(x, y, 1.175), on=0.07)
        items += [pot, flame]
    bm = bmesh.new()
    for k in range(4):   # 疊碗
        cyl(bm, (-0.1, 0.05, 1.14 + k * 0.045), 0.075, 0.11, 0.05, seg=20)
    for k in range(3):
        cyl(bm, (0.08, 0.2, 1.14 + k * 0.045), 0.075, 0.11, 0.05, seg=20)
    bowls = bm_obj("bowls", bm, mat("ceramic", hexc("#ece6da"), rough=0.25), smooth=True, origin=(0, 0.1, 1.11))
    bm = bmesh.new()
    uvs(bm, (-2.0, 0.2, 1.21), 0.09, sz=(1, 1, 0.9)); cyl(bm, (-2.0, 0.2, 1.31), 0.03, 0.04, 0.05)
    rod(bm, (-1.92, 0.2, 1.22), (-1.85, 0.2, 1.3), 0.012)
    kettle = bm_obj("kettle", bm, M_STEEL, smooth=True, origin=(-2.0, 0.2, 1.11))
    bm = bmesh.new(); cyl(bm, (0.15, -0.12, 1.19), 0.045, 0.045, 0.16, seg=14)
    chop = bm_obj("chopstick_pot", bm, M_STEEL, origin=(0.15, -0.12, 1.11))
    bm = bmesh.new()
    for k in range(9):
        rod(bm, (0.15 + random.uniform(-0.02, 0.02), -0.12 + random.uniform(-0.02, 0.02), 1.2),
            (0.15 + random.uniform(-0.04, 0.04), -0.12 + random.uniform(-0.04, 0.04), 1.36), 0.004, seg=4)
    sticks = bm_obj("chopsticks", bm, mat("bamboo", hexc("#e0c48a"), rough=0.6), origin=(0.15, -0.12, 1.2))
    bm = bmesh.new()
    for k in range(3):
        cyl(bm, (-0.3 + k * 0.12, -0.15, 1.15), 0.035, 0.03, 0.08, seg=12)
    cups = bm_obj("cups", bm, mat("cup", hexc("#4a6b7a"), rough=0.3), origin=(-0.2, -0.15, 1.11))
    items += [bowls, kettle, chop, sticks, cups]
    # 長凳（板凳＋斜腳＋橫撐）
    bm = bmesh.new()
    box(bm, (-1.2, -0.62, 0.62), (1.7, 0.34, 0.06), bev=0.015)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(bm, (-1.2 + sx * 0.7, -0.62 + sy * 0.11, 0.37), (0.06, 0.06, 0.5), rot=(sy * 0.12, 0, 0), bev=0.01, seg=1)
        box(bm, (-1.2 + sx * 0.7, -0.62, 0.3), (0.05, 0.26, 0.05))
    box(bm, (-1.2, -0.62, 0.3), (1.4, 0.04, 0.05))
    bench = bm_obj("bench", bm, M_WOODH, origin=(-1.2, -0.62, 0.13))
    # 腳踏墊、雨傘架＋傘、A 字立牌
    bm = bmesh.new(); box(bm, (1.06, -0.4, 0.14), (0.9, 0.5, 0.015), bev=0.005)
    mat_ = bm_obj("door_mat", bm, mat("mat", hexc("#6b5a44"), rough=0.95), origin=(1.06, -0.4, 0.13))
    bm = bmesh.new(); cyl(bm, (0.38, -0.3, 0.4), 0.1, 0.1, 0.5, seg=16)
    stand = bm_obj("umbrella_stand", bm, M_STEEL, origin=(0.38, -0.3, 0.13))
    bm = bmesh.new()
    rod(bm, (0.36, -0.3, 0.2), (0.3, -0.28, 1.0), 0.008)
    cyl(bm, (0.33, -0.29, 0.62), 0.06, 0.01, 0.75, seg=8, rot=(0, -0.08, 0))
    umb = bm_obj("umbrella", bm, mat("umb", hexc("#d5dde3"), rough=0.3, alpha=None), origin=(0.36, -0.3, 0.2))
    bm = bmesh.new()
    for s in (-1, 1):
        box(bm, (-2.75, -0.75 + s * 0.12, 0.62), (0.5, 0.03, 0.9), rot=(s * 0.14, 0, 0), bev=0.01)
    aframe = bm_obj("a_frame_sign", bm, M_WOODD, origin=(-2.75, -0.75, 0.13))
    bm = bmesh.new()
    for s in (-1, 1):
        box(bm, (-2.75, -0.75 + s * 0.14, 0.64), (0.42, 0.01, 0.78), rot=(s * 0.14, 0, 0))
    aboard = bm_obj("a_frame_board", bm, mat("chalk", hexc("#1f2a24"), rough=0.8), origin=(-2.75, -0.75, 0.13))
    bm = bmesh.new()
    for s in (-1, 1):
        for k in range(5):
            box(bm, (-2.75 + random.uniform(-0.05, 0.05), -0.75 + s * 0.155, 0.9 - k * 0.12),
                (random.uniform(0.15, 0.3), 0.01, 0.025), rot=(s * 0.14, 0, 0))
    achalk = bm_obj("a_frame_text", bm, mat("chalk_text", hexc("#eae6d8"), rough=0.8), origin=(-2.75, -0.75, 0.13))
    items += [bench, mat_, stand, umb, aframe, aboard, achalk]
    # 啤酒箱堆、三角錐、垃圾桶、腳踏車、紙箱
    for i, (x, y, z, rz) in enumerate(((-3.7, -0.5, 0.13, 0.05), (-3.7, -0.5, 0.45, -0.08), (-4.15, -0.45, 0.13, 0.1))):
        bm = bmesh.new()
        box(bm, (x, y, z + 0.16), (0.42, 0.34, 0.3), rot=(0, 0, rz), bev=0.02)
        crate = bm_obj(f"beer_crate{i}", bm, mat(f"crate{i % 2}", hexc(["#e8b520", "#c42a2a"][i % 2]), rough=0.5), origin=(x, y, z))
        bm = bmesh.new()
        for a_ in range(4):
            for b_ in range(3):
                cyl(bm, (x - 0.15 + a_ * 0.1, y - 0.1 + b_ * 0.1, z + 0.34), 0.028, 0.012, 0.09, seg=8)
        btl = bm_obj(f"crate_bottles{i}", bm, mat("brown_glass", hexc("#4a2a12"), rough=0.1), origin=(x, y, z))
        items += [crate, btl]
    for i, (x, y) in enumerate(((-2.45, -1.3), (-3.55, -1.25))):
        bm = bmesh.new(); cyl(bm, (x, y, 0.45), 0.17, 0.025, 0.6, seg=16); box(bm, (x, y, 0.15), (0.4, 0.4, 0.04), bev=0.01)
        cone = bm_obj(f"cone{i}", bm, mat("cone", hexc("#ff5a1a"), rough=0.5), origin=(x, y, 0.13))
        bm = bmesh.new(); cyl(bm, (x, y, 0.48), 0.105, 0.075, 0.12, seg=16)
        band = bm_obj(f"cone_band{i}", bm, mat("reflect", hexc("#f2f2f2"), rough=0.2), origin=(x, y, 0.13))
        items += [cone, band]
    bm = bmesh.new(); cyl(bm, (2.95, -0.35, 0.52), 0.24, 0.22, 0.75, seg=20); cyl(bm, (2.95, -0.35, 0.92), 0.26, 0.26, 0.06, seg=20)
    bin_ = bm_obj("trash_bin", bm, mat("bin_red", hexc("#a52a24"), rough=0.4), origin=(2.95, -0.35, 0.13))
    bike = bicycle(3.9, -0.75, math.radians(90), "bicycle")
    bm = bmesh.new(); box(bm, (6.0, -0.4, 0.33), (0.5, 0.4, 0.4), bev=0.01); box(bm, (6.05, -0.4, 0.68), (0.42, 0.36, 0.3), rot=(0, 0, 0.3), bev=0.01)
    boxes = bm_obj("cardboard", bm, mat("cardboard", hexc("#a8814f"), rough=0.85), origin=(6.0, -0.4, 0.13))
    bm = bmesh.new(); cyl(bm, (-0.25, -0.25, 0.35), 0.16, 0.12, 0.42, seg=16)
    potp = bm_obj("plant_pot", bm, mat("terracotta", hexc("#8e4a32"), rough=0.8), origin=(-0.25, -0.25, 0.13))
    bm = bmesh.new()
    for j in range(5):
        ico(bm, (-0.25 + random.uniform(-0.1, 0.1), -0.25 + random.uniform(-0.08, 0.08), 0.68 + j * 0.08), random.uniform(0.11, 0.17), sub=1)
    leaf = bm_obj("plant", bm, mat("leaf", hexc("#3d6e36"), rough=0.7), smooth=True, origin=(-0.25, -0.25, 0.6))
    items += [bin_, bike, boxes, potp, leaf]
    items.sort(key=lambda o: (o.location.x))
    for i, o in enumerate(items):
        pop(o, window(TP + 6, T["lights"] - 24, i, len(items)), "drop")
    stat("props", len(items))
    LAMPS.append(((-0.4, 0.9, 2.3), hexc("#ffb76b"), 130, "interior", 0.04, True, None))
    LAMPS.append(((1.0, 1.0, 2.2), hexc("#ffb76b"), 60, "interior", 0.05, False, None))


POTS = []


# ================= 6. 雨、漣漪、蒸氣（Geometry Nodes，用場景時間每格算） =================
class GB:
    def __init__(self, name):
        self.ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
        it = self.ng.interface
        it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        self.dens = it.new_socket("Density", in_out="INPUT", socket_type="NodeSocketFloat")
        it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.N, self.L = self.ng.nodes, self.ng.links
        self.gi, self.go = self.N.new("NodeGroupInput"), self.N.new("NodeGroupOutput")
        self.t = self.N.new("GeometryNodeInputSceneTime").outputs["Seconds"]

    def link(self, x, sock):
        if isinstance(x, (int, float)):
            sock.default_value = x
        elif isinstance(x, tuple):
            sock.default_value = x
        else:
            self.L.new(x, sock)

    def m(self, op, a, b=None, c=None):
        n = self.N.new("ShaderNodeMath"); n.operation = op
        for i, x in enumerate((a, b, c)):
            if x is not None:
                self.link(x, n.inputs[i])
        return n.outputs[0]

    def rand(self, lo, hi, idx=None, seed=0):
        n = self.N.new("FunctionNodeRandomValue"); n.data_type = "FLOAT"
        n.inputs["Min"].default_value = lo; n.inputs["Max"].default_value = hi; n.inputs["Seed"].default_value = seed
        if idx is not None:
            self.L.new(idx, n.inputs["ID"])
        return n.outputs[0]

    def xyz(self, x, y, z):
        n = self.N.new("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self.link(v, n.inputs[i])
        return n.outputs[0]

    def finish(self, geo, inst_obj, scale=None, rot=None, store=None):
        if store is not None:
            st = self.N.new("GeometryNodeStoreNamedAttribute"); st.data_type = "FLOAT"; st.domain = "POINT"
            st.inputs["Name"].default_value = "phase"
            self.L.new(geo, st.inputs["Geometry"]); self.L.new(store, st.inputs["Value"]); geo = st.outputs[0]
        cmp = self.N.new("FunctionNodeCompare"); cmp.data_type = "FLOAT"; cmp.operation = "GREATER_THAN"
        self.L.new(self.rand(0.0, 1.0, seed=99), cmp.inputs["A"]); self.L.new(self.gi.outputs["Density"], cmp.inputs["B"])
        dl = self.N.new("GeometryNodeDeleteGeometry"); dl.domain = "POINT"
        self.L.new(geo, dl.inputs["Geometry"]); self.L.new(cmp.outputs[0], dl.inputs["Selection"])
        oi = self.N.new("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = inst_obj
        ip = self.N.new("GeometryNodeInstanceOnPoints")
        self.L.new(dl.outputs[0], ip.inputs["Points"]); self.L.new(oi.outputs["Geometry"], ip.inputs["Instance"])
        if scale is not None:
            self.link(scale, ip.inputs["Scale"])
        if rot is not None:
            ip.inputs["Rotation"].default_value = rot
        self.L.new(ip.outputs[0], self.go.inputs[0])


def fx_material(name, col, emis, ek, alpha_from_phase, base_alpha, facing=False):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    m.surface_render_method = "BLENDED"
    try:
        m.use_transparency_overlap = False
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = (*col, 1); bs.inputs["Roughness"].default_value = 0.15
    bs.inputs["Emission Color"].default_value = (*emis, 1); bs.inputs["Emission Strength"].default_value = ek
    a = N.new("ShaderNodeValue"); a.outputs[0].default_value = base_alpha; aout = a.outputs[0]
    if alpha_from_phase:
        at = N.new("ShaderNodeAttribute"); at.attribute_type = "INSTANCER"; at.attribute_name = "phase"
        inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
        L.new(at.outputs["Fac"], inv.inputs[1])
        f_in = N.new("ShaderNodeMath"); f_in.operation = "MULTIPLY"; f_in.use_clamp = True; f_in.inputs[1].default_value = 5.0
        L.new(at.outputs["Fac"], f_in.inputs[0])
        mm = N.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; L.new(inv.outputs[0], mm.inputs[0]); L.new(f_in.outputs[0], mm.inputs[1])
        mm2 = N.new("ShaderNodeMath"); mm2.operation = "MULTIPLY"; L.new(mm.outputs[0], mm2.inputs[0]); L.new(aout, mm2.inputs[1])
        aout = mm2.outputs[0]
    if facing:   # 球心實、邊緣淡：軟軟的蒸氣團
        lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
        inv2 = N.new("ShaderNodeMath"); inv2.operation = "SUBTRACT"; inv2.inputs[0].default_value = 1.0
        L.new(lw.outputs["Facing"], inv2.inputs[1])
        pw = N.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 2.2
        L.new(inv2.outputs[0], pw.inputs[0])
        mm3 = N.new("ShaderNodeMath"); mm3.operation = "MULTIPLY"; L.new(aout, mm3.inputs[0]); L.new(pw.outputs[0], mm3.inputs[1])
        aout = mm3.outputs[0]
    L.new(aout, bs.inputs["Alpha"])
    return m


def src_object(name, bm, material):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(material)
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me); C_FX.objects.link(o)
    o.hide_render = True; o.hide_viewport = True
    return o


def point_cloud(name, pts, ng, dens_keys, show_from):
    me = bpy.data.meshes.new(name); me.from_pydata(pts, [], [])
    ob = bpy.data.objects.new(name, me); C_FX.objects.link(ob)
    md = ob.modifiers.new(name, "NODES"); md.node_group = ng.ng
    sid = ng.dens.identifier
    try:
        inp = getattr(md.properties.inputs, sid)          # Blender 5.x
        for f, v in dens_keys:
            inp.value = v; inp.keyframe_insert("value", frame=f)
    except AttributeError:
        for f, v in dens_keys:
            md[sid] = v; md.keyframe_insert(f'["{sid}"]', frame=f)
    for f, h in ((1, True), (show_from - 1, True), (show_from, False)):
        ob.hide_render = h; ob.keyframe_insert("hide_render", frame=f)
    try:
        ob.visible_shadow = False
    except Exception:
        pass
    stat("fx_points", len(pts))
    return ob


def build_fx():
    R0 = T["rain"]
    rnd = random.Random(21)
    # 雨絲：7000 根，z 每秒落 7.5 m，WRAP 回頂端 → 無限下雨
    bm = bmesh.new(); box(bm, (0, 0, 0), (0.0028, 0.0028, 0.3))
    streak = src_object("rain_streak", bm, fx_material("rain", (0.8, 0.85, 0.95), (0.55, 0.62, 0.78), 0.45, False, 0.28))
    g = GB("rain_gn")
    pos = g.N.new("GeometryNodeInputPosition").outputs[0]
    sp = g.N.new("ShaderNodeSeparateXYZ"); g.L.new(pos, sp.inputs[0])
    zf = g.m("WRAP", g.m("SUBTRACT", sp.outputs["Z"], g.m("MULTIPLY", g.t, 7.5)), 6.8, -0.2)
    xf = g.m("ADD", sp.outputs["X"], g.m("MULTIPLY", g.m("SUBTRACT", 6.8, zf), 0.06))   # 一點風：越往下越偏
    stp = g.N.new("GeometryNodeSetPosition")
    g.L.new(g.gi.outputs[0], stp.inputs["Geometry"]); g.L.new(g.xyz(xf, sp.outputs["Y"], zf), stp.inputs["Position"])
    g.finish(stp.outputs[0], streak, rot=(0.0, -0.06, 0.0))
    pts = [(rnd.uniform(-5.5, 5.5), rnd.uniform(-3.7, -0.05), rnd.uniform(-0.2, 6.8)) for _ in range(5000)]
    pts += [(rnd.uniform(-7, 7), rnd.uniform(-7.5, -3.7), rnd.uniform(-0.2, 6.8)) for _ in range(2500)]
    point_cloud("rain", pts, g, [(1, 0.0), (R0, 0.0), (R0 + 50, 1.0)], R0)
    # 漣漪：路面＋人行道上 1100 個點，每點 0.7 秒一圈，每一圈換個隨機位置
    bm = bmesh.new(); torus(bm, (0, 0, 0), 1.0, 0.025, seg=28, rseg=4)
    ring = src_object("ripple_ring", bm, fx_material("ripple", (0.75, 0.8, 0.88), (0.6, 0.68, 0.8), 0.25, True, 0.4))
    g = GB("ripple_gn")
    idx = g.N.new("GeometryNodeInputIndex").outputs[0]
    cyc = g.m("ADD", g.m("MULTIPLY", g.t, 1.45), g.rand(0.0, 1.0, idx, seed=3))
    ph = g.m("FRACT", cyc)
    k = g.m("FLOOR", cyc)
    id2 = g.m("ADD", g.m("MULTIPLY", k, 7919.0), idx)
    off = g.xyz(g.rand(-0.6, 0.6, id2, seed=11), g.rand(-0.35, 0.35, id2, seed=12), 0.0)
    stp = g.N.new("GeometryNodeSetPosition")
    g.L.new(g.gi.outputs[0], stp.inputs["Geometry"]); g.L.new(off, stp.inputs["Offset"])
    g.finish(stp.outputs[0], ring, scale=g.m("MULTIPLY_ADD", ph, 0.11, 0.01), store=ph)
    pts = [(rnd.uniform(-6, 6), rnd.uniform(-6.8, -1.85), 0.004) for _ in range(800)]
    pts += [(rnd.uniform(-6, 6), rnd.uniform(-1.5, -0.15), 0.134) for _ in range(300)]
    point_cloud("ripples", pts, g, [(1, 0.0), (R0 + 15, 0.0), (R0 + 70, 1.0)], R0 + 15)
    # 蒸氣：每口鍋 40 團，往上飄、左右擺、越高越大越淡
    bm = bmesh.new(); ico(bm, (0, 0, 0), 1.0, sub=2)
    puff = src_object("steam_puff", bm, fx_material("steam", (0.95, 0.93, 0.9), (1.0, 0.86, 0.72), 0.5, True, 0.2, facing=True))
    g = GB("steam_gn")
    idx = g.N.new("GeometryNodeInputIndex").outputs[0]
    r = g.rand(0.0, 1.0, idx, seed=5)
    ph = g.m("FRACT", g.m("ADD", g.m("MULTIPLY", g.t, 0.42), r))
    r2, r3 = g.rand(0.0, 6.283, idx, seed=6), g.rand(0.0, 6.283, idx, seed=7)   # 擺動相位與 ph 無關（不然會排成一條螺旋）
    bx, by = g.rand(-0.12, 0.12, idx, seed=8), g.rand(-0.1, 0.1, idx, seed=9)    # 從整個鍋口冒出來
    sw = g.m("ADD", bx, g.m("MULTIPLY", g.m("SINE", g.m("ADD", g.m("MULTIPLY", g.t, 1.3), r2)), g.m("MULTIPLY", ph, 0.16)))
    sy = g.m("ADD", by, g.m("MULTIPLY", g.m("COSINE", g.m("ADD", g.m("MULTIPLY", g.t, 0.9), r3)), g.m("MULTIPLY", ph, 0.08)))
    up = g.m("MULTIPLY", g.m("POWER", ph, 0.75), 1.1)
    stp = g.N.new("GeometryNodeSetPosition")
    g.L.new(g.gi.outputs[0], stp.inputs["Geometry"]); g.L.new(g.xyz(sw, sy, up), stp.inputs["Offset"])
    g.finish(stp.outputs[0], puff, scale=g.m("MULTIPLY_ADD", ph, 0.26, 0.06), store=ph)
    pts = [p for p in POTS for _ in range(110)]
    point_cloud("steam", pts, g, [(1, 0.0), (R0 + 10, 0.0), (R0 + 60, 1.0)], R0 + 10)


# ---------- 建場景 ----------
build_ground()
build_main()
build_vending()
build_neighbours()
build_pole()
build_props()
build_fx()

# 雨層：燈籠、暖簾隨風擺（每 6 格一個關鍵格的正弦）
for ob, amp, spd, ph in SWAY:
    for f in range(T["rain"], T["end"] + 7, 6):
        tt = (f - T["rain"]) / 24.0
        ramp = min(1.0, (f - T["rain"]) / 60.0)
        ob.rotation_euler = (amp * ramp * math.sin(tt * spd * 2.0 + ph), amp * 0.5 * ramp * math.sin(tt * spd * 1.3 + ph * 2), 0)
        ob.keyframe_insert("rotation_euler", frame=f)

# ---------- 天空與燈光 ----------
world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
day = WN.new("ShaderNodeValToRGB"); e = day.color_ramp.elements
e[0].position, e[0].color = 0.45, (*hexc("#b9c3cc"), 1); e[1].position, e[1].color = 0.8, (*hexc("#7d8fa3"), 1)
night = WN.new("ShaderNodeValToRGB"); e = night.color_ramp.elements
e[0].position, e[0].color = 0.45, (*hexc("#2b2f45"), 1); e[1].position, e[1].color = 0.8, (*hexc("#070912"), 1)
WL.new(sp.outputs["Z"], day.inputs["Fac"]); WL.new(sp.outputs["Z"], night.inputs["Fac"])
mx = WN.new("ShaderNodeMix"); mx.data_type = "RGBA"
WL.new(day.outputs["Color"], mx.inputs["A"]); WL.new(night.outputs["Color"], mx.inputs["B"])
WL.new(mx.outputs["Result"], bg.inputs["Color"])
for f, v, s in ((1, 0.0, 0.9), (T["lights"], 0.0, 0.9), (T["lights"] + 110, 1.0, 0.35)):
    mx.inputs["Factor"].default_value = v; mx.inputs["Factor"].keyframe_insert("default_value", frame=f)
    bg.inputs["Strength"].default_value = s; bg.inputs["Strength"].keyframe_insert("default_value", frame=f)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(8)
sun.rotation_euler = Vector((-0.45, 0.75, -0.6)).to_track_quat("-Z", "Y").to_euler()
for f, en, col in ((1, 2.6, (1, 0.96, 0.9)), (T["lights"], 2.6, (1, 0.96, 0.9)), (T["lights"] + 100, 0.0, (0.5, 0.55, 0.9))):
    sun.data.energy = en; sun.data.keyframe_insert("energy", frame=f)
    sun.data.color = col; sun.data.keyframe_insert("color", frame=f)
fill = bpy.data.objects.new("moon_fill", bpy.data.lights.new("moon_fill", "SUN")); sc.collection.objects.link(fill)
fill.data.color = (0.45, 0.55, 1.0); fill.rotation_euler = Vector((0.3, 0.8, -0.5)).to_track_quat("-Z", "Y").to_euler()
try:
    fill.data.use_shadow = False
except Exception:
    pass
for f, en in ((1, 0.0), (T["lights"] + 40, 0.0), (T["lights"] + 120, 0.22)):
    fill.data.energy = en; fill.data.keyframe_insert("energy", frame=f)


def on_frame(on):
    return NIGHT0 + on * (NIGHT1 - NIGHT0)


LIGHT_ON = []
for i, (p, col, en, kind, on, shadow, extra) in enumerate(LAMPS):
    if kind == "spot":
        ld = bpy.data.lights.new(f"L_{kind}{i}", "SPOT"); ld.spot_size = math.radians(70); ld.spot_blend = 0.6
    else:
        ld = bpy.data.lights.new(f"L_{kind}{i}", "POINT")
    ld.color = col; ld.shadow_soft_size = 0.15
    try:
        ld.use_shadow = shadow
    except Exception:
        pass
    lo = bpy.data.objects.new(f"L_{kind}{i}", ld); lo.location = p; sc.collection.objects.link(lo)
    if kind == "spot":
        lo.rotation_euler = Vector((0, 0.35, -1.0)).to_track_quat("-Z", "Y").to_euler()
    f_on = int(on_frame(on)) + 1
    LIGHT_ON.append((f_on, kind))
    ld.energy = 0.0; ld.keyframe_insert("energy", frame=f_on - 1)
    ld.energy = en; ld.keyframe_insert("energy", frame=f_on + 6)
    if kind == "neon":   # 跟霓虹材質一起閃
        for f, v in FLICK_KEYS:
            if f > f_on + 6:
                ld.energy = en * v; ld.keyframe_insert("energy", frame=f)
        set_interp(ld, "CONSTANT")
stat("lights", len(LAMPS))

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 28)
cam.data.shift_y = -0.08          # 主體往畫面上方放（下方 1/4 給字卡）
cam.data.clip_start = 0.05
cam.data.dof.use_dof = P.get("dof", True)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tco = cam.constraints.new("TRACK_TO"); tco.target = tgt; tco.track_axis = "TRACK_NEGATIVE_Z"; tco.up_axis = "UP_Y"
cam.data.dof.focus_object = tgt
for f_, v_ in ((1, 64.0), (T["rain"], 64.0), (T["rain"] + 80, 4.0), (T["final"], 4.0), (T["end"], 2.4)):
    cam.data.dof.aperture_fstop = v_; cam.data.keyframe_insert("dof.aperture_fstop", frame=f_)
sc.camera = cam
SHOTS = [
    (1, (6.0, -13.0, 6.5), (0.0, 0.0, 1.1)),
    (T["model"], (4.6, -11.5, 5.0), (0.0, 0.0, 1.5)),
    (T["model"] + 100, (3.4, -9.4, 3.4), (-0.2, 0.0, 1.9)),
    (T["mat"], (-3.4, -9.4, 3.0), (0.0, 0.0, 2.5)),
    (T["props"], (2.8, -7.2, 1.6), (-0.5, 0.0, 1.35)),
    (T["props"] + 100, (1.0, -6.4, 1.9), (-0.8, 0.0, 1.5)),
    (T["lights"], (0.8, -11.0, 3.2), (0.0, 0.0, 3.1)),
    (T["rain"], (-2.4, -8.6, 0.85), (0.0, 0.0, 2.0)),
    (T["rain"] + 130, (2.5, -7.8, 1.1), (0.2, 0.0, 2.1)),
    (T["final"], (1.5, -8.8, 1.55), (-0.2, 0.0, 2.25)),
    (T["end"], (-0.35, -4.9, 1.62), (-0.45, 0.0, 2.42)),
]
for f, loc, t in SHOTS:
    cam.location = loc; cam.keyframe_insert("location", frame=f)
    tgt.location = t; tgt.keyframe_insert("location", frame=f)
# 最後一段推軌：結尾不要完全停住（鉤子那 2 秒還在往前推）
for fc in _fcurves(cam) + _fcurves(tgt):
    kps = fc.keyframe_points
    if len(kps):
        kps[-1].interpolation = "BEZIER"
        kps[-1].handle_left_type = "FREE"
        kps[-1].handle_left = (kps[-1].co.x - 40, kps[-1].co.y - (kps[-1].co.y - kps[-2].co.y) * 0.25)

if P.get("cam"):   # 除錯用：固定鏡頭
    cam.animation_data_clear(); tgt.animation_data_clear()
    cam.location, tgt.location = P["cam"][0], P["cam"][1]

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
                  ("shadow_resolution_scale", 0.75)):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
try:
    sc.eevee.ray_tracing_options.resolution_scale = "2"
except Exception as ex:
    print("rt opts", ex)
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 0.9), ("Strength", 0.55), ("Size", 0.7)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "night": [NIGHT0, NIGHT1], "lights_on": sorted(LIGHT_ON),
           "pops": len(POPS), "pop_frames": sorted(p[1] for p in POPS),
           "flicker": [f for f, v in FLICK_KEYS if v < 1]}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "ramen_rain.blend"))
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
        t0 = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")
