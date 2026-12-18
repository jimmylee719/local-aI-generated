"""黑紅蒸汽火車：全程式生成、一層一層「長出來」，最後真的開出鄉間小站（逐層搭建短片用）。
沿用 world_cat_street.py 的做法（mat()+WIPE_T 黏土→真材質、pop() 彈出、bmesh 合併、相機＋target、EEVEE+AgX+Bloom）。
層：1 底盤 → 2 鍋爐 → 3 走行裝置 → 4 細節 → 5 上漆 → 6 車站 → 7 發車 → 8 成品。
走行裝置的連桿是真的運動學：輪子純滾動（角度＝距離／半徑），曲柄銷位置由輪角算出，
聯結桿（coupling rod）永遠平行軌道，主連桿（main rod）連曲柄銷與在導軌裡滑動的十字頭。
用法：Blender -b --factory-startup -noaudio -P world_steam_train.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct raytrace bloom save_blend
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
PREF = bpy.context.preferences.edit

T = {"chassis": 1, "boiler": 150, "gear": 300, "details": 450, "paint": 600, "station": 730,
     "depart": 880, "final": 1050, "end": 1260}
T.update(P.get("timeline", {}))
STATS = {}
CUES = []      # 音效提示 (frame, text)


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


def cue(f, txt):
    CUES.append((int(f), txt))


def hexc(h):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def coll(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


C_WORLD = coll("world")
C_TRAIN = coll("train")
C_STEAM = coll("steam")

# ---------- 尺寸（公尺） ----------
GAUGE = 1.435
YR = GAUGE / 2             # 軌道中心線 y
Z_RAIL = 0.37              # 軌頂
RD = 0.75                  # 動輪半徑
RS = 0.42                  # 導輪、煤水車輪半徑
ZC = Z_RAIL + RD           # 動輪軸心高
ZCS = Z_RAIL + RS
RC = 0.32                  # 曲柄半徑
LMAIN = 2.5                # 主連桿長
DRIVERS = [2.6, 0.85, -0.9]  # 三對動輪 x；主連桿接中間那對
XMAIN = DRIVERS[1]
Y_CPL = 0.86               # 聯結桿平面
Y_MAIN = 0.965             # 主連桿／十字頭平面
PHASE = {-1: 0.0, 1: math.pi / 2}   # 左右曲柄差 90°
X_STACK, Z_STACK = 5.4, 4.62

# ---------- 列車位置 x(f)：試滾一圈 → 停 → 發車加速 ----------
CIRC = 2 * math.pi * RD
F_ROLL0, F_ROLL1 = T["gear"] + 98, T["gear"] + 144
F_GO = T["depart"] + 35
VMAX, ACC = P.get("vmax", 0.13), 200


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


XS = [0.0] * (T["end"] + 2)
_x = 0.0
for f in range(1, T["end"] + 2):
    if f <= F_ROLL0:
        _x = 0.0
    elif f <= F_ROLL1:
        _x = CIRC * smooth((f - F_ROLL0) / (F_ROLL1 - F_ROLL0))
    elif f <= F_GO:
        _x = CIRC
    else:
        _x += VMAX * smooth((f - F_GO) / ACC)
    XS[f] = _x


def theta(f):
    return XS[f] / RD


def fcurves_of(idb):
    ad = getattr(idb, "animation_data", None)
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except AttributeError:
        return [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]


def set_linear(idb, paths=None):
    for fc in fcurves_of(idb):
        if paths is None or fc.data_path in paths:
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


G_WIPE, V_WIPE = value_group("WIPE_T")   # 上漆：x > 值 的地方是真材質（從車頭往車尾刷）
G_LAMP, V_LAMP = value_group("LAMP")     # 頭燈


def key_value(v, pairs):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


XP = CIRC  # 上漆時車的位置
PREF.keyframe_new_interpolation_type = "LINEAR"
key_value(V_WIPE, [(1, 900), (T["paint"] + 4, 900), (T["paint"] + 14, XP + 9.5), (T["paint"] + 100, XP - 9.5),
                   (T["paint"] + 112, XP - 70), (T["paint"] + 113, -2000)])
key_value(V_LAMP, [(1, 0.0), (T["depart"] + 4, 0.0), (T["depart"] + 9, 1.0)])
cue(T["depart"] + 5, "headlamp clicks on")
set_linear(G_WIPE); set_linear(G_LAMP)

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def mat(name, col, rough=0.6, metal=0.0, tex=None, emis=None, ek=0.0, coat=0.0, scale=1.0):
    """真材質＋黏土材質混合（WIPE_T 決定），刷過的交界有一條金色亮線。"""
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
    if coat:
        try:
            real.inputs["Coat Weight"].default_value = coat
            real.inputs["Coat Roughness"].default_value = 0.08
        except KeyError:
            pass
    cs = real.inputs["Base Color"]
    if tex == "wood":
        tc = N.new("ShaderNodeTexCoord")
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 3.0 * scale
        wv.inputs["Distortion"].default_value = 6; wv.inputs["Detail"].default_value = 4
        wv.bands_direction = "X"
        L.new(tc.outputs["Object"], wv.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].color = (*[c * 0.55 for c in col], 1); e[1].color = (*col, 1)
        L.new(wv.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.3
        L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "gravel":
        tcg = N.new("ShaderNodeTexCoord")
        vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 9 * scale
        L.new(tcg.outputs["Object"], vo.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.0, (*[c * 0.45 for c in col], 1)
        e[1].position, e[1].color = 1.0, (*[min(1, c * 1.35) for c in col], 1)
        el = e.new(0.5); el.color = (*[c * 0.95 for c in col], 1)
        L.new(vo.outputs["Color"], cr.inputs["Fac"]) if "Color" in vo.outputs else L.new(vo.outputs[1], cr.inputs["Fac"])
        L.new(cr.outputs["Color"], cs)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.8
        L.new(vo.outputs["Distance"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "grass":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.9 * scale; nz.inputs["Detail"].default_value = 6
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.7 for c in col], 1)
        e[1].position, e[1].color = 0.72, (*[min(1, c * 1.25) for c in col], 1)
        el = e.new(0.55); el.color = (*hexc("#8a9a45"), 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
    elif tex == "brick":
        br = N.new("ShaderNodeTexBrick"); br.inputs["Scale"].default_value = 2.2 * scale
        br.inputs["Color1"].default_value = (*col, 1); br.inputs["Color2"].default_value = (*[c * 0.8 for c in col], 1)
        br.inputs["Mortar"].default_value = (*[min(1, c * 1.5) for c in col], 1); br.inputs["Mortar Size"].default_value = 0.015
        L.new(br.outputs["Color"], cs)
    elif tex == "rooftile":
        tc = N.new("ShaderNodeTexCoord")
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 3.2
        wv.bands_direction = "Z"; wv.wave_profile = "SAW"
        L.new(tc.outputs["Object"], wv.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].color = (*[c * 0.6 for c in col], 1); e[1].color = (*col, 1)
        L.new(wv.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.6
        L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "rand" and isinstance(col, list):
        oi = N.new("ShaderNodeObjectInfo")
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        for i, c in enumerate(col):
            el = e[i] if i < 2 else e.new(0)
            el.position, el.color = i / len(col), (*c, 1)
        L.new(oi.outputs["Random"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
    elif tex == "noise":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0 * scale; nz.inputs["Detail"].default_value = 5
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.35, (*[c * 0.8 for c in col], 1)
        e[1].position, e[1].color = 0.7, (*col, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], cs)
    else:
        cs.default_value = (*col, 1)
    if emis is not None:
        real.inputs["Emission Color"].default_value = (*emis, 1)
        lp = gnode(nt, G_LAMP)
        k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = ek
        L.new(lp.outputs[0], k.inputs[0]); L.new(k.outputs[0], real.inputs["Emission Strength"])
    clay = N.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); clay.inputs["Roughness"].default_value = 0.8
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    wipe = gnode(nt, G_WIPE)
    d = N.new("ShaderNodeMath"); d.operation = "SUBTRACT"
    L.new(sep.outputs["X"], d.inputs[0]); L.new(wipe.outputs[0], d.inputs[1])
    cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.use_clamp = True; cl.inputs[1].default_value = 4.0
    L.new(d.outputs[0], cl.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(cl.outputs[0], mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    # 刷漆交界的亮線
    ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(d.outputs[0], ab.inputs[0])
    sc_ = N.new("ShaderNodeMath"); sc_.operation = "MULTIPLY"; sc_.inputs[1].default_value = 7.0; L.new(ab.outputs[0], sc_.inputs[0])
    inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.use_clamp = True; inv.inputs[0].default_value = 1.0
    L.new(sc_.outputs[0], inv.inputs[1])
    em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.72, 0.3, 1)
    es = N.new("ShaderNodeMath"); es.operation = "MULTIPLY"; es.inputs[1].default_value = 9.0
    L.new(inv.outputs[0], es.inputs[0]); L.new(es.outputs[0], em.inputs["Strength"])
    add = N.new("ShaderNodeAddShader")
    L.new(mix.outputs[0], add.inputs[0]); L.new(em.outputs[0], add.inputs[1])
    L.new(add.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


def plain_mat(name, col, rough=1.0, emis=0.0, alpha_obj=False):
    """蒸汽、雲：不參與上漆；alpha 由物件顏色（ob.color[3]）控制。"""
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emis
    try:
        b.inputs["Subsurface Weight"].default_value = 0.0
    except KeyError:
        pass
    if alpha_obj:
        oi = N.new("ShaderNodeObjectInfo")
        L.new(oi.outputs["Alpha"], b.inputs["Alpha"])
        try:
            m.surface_render_method = "DITHERED"
        except Exception:
            pass
    return m


# ---------- 幾何小工具 ----------
def add(bm, fn, mi=0, smooth_=False):
    """在 bm 裡加一個零件，新面設材質槽 mi；smooth_ 時只把 ≤4 邊的面設平滑（蓋子維持平面）。"""
    bm.faces.ensure_lookup_table()
    n0 = len(bm.faces)
    fn()
    bm.faces.ensure_lookup_table()
    for i in range(n0, len(bm.faces)):
        f = bm.faces[i]
        f.material_index = mi
        if smooth_ and len(f.verts) <= 4:
            f.smooth = True


def mk(name, bm, mats, origin=None, parent=None, col=None, smooth_all=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if smooth_all:
        for p in me.polygons:
            p.use_smooth = True
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
    ob = bpy.data.objects.new(name, me)
    if origin is not None:
        ob.location = origin
    for m_ in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m_)
    (col or (C_TRAIN if parent else C_WORLD)).objects.link(ob)
    if parent:
        ob.parent = parent
    stat("objects"); stat("faces", len(me.polygons))
    return ob


def _xf(bm, vs, c, rx=0.0, ry=0.0, rz=0.0):
    for ang, ax in ((rx, "X"), (ry, "Y"), (rz, "Z")):
        if ang:
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, ax), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def box(bm, c, s, rx=0.0, ry=0.0, rz=0.0, bev=0.0, seg=2):
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r["verts"]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    _xf(bm, vs, c, rx, ry, rz)
    if bev:
        es = list({e for v in vs for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=vs + es, offset=bev, offset_type="OFFSET", segments=seg, profile=0.5,
                        affect="EDGES", clamp_overlap=True)


def cyl(bm, c, r1, r2, h, seg=16, axis="Z"):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    vs = res["verts"]
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.pi / 2, 3, "X"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def ico(bm, c, r, sub=2, sz=(1, 1, 1)):
    vs = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)["verts"]
    bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def ring(bm, c, ro, ri, w, seg=32, a0=0.0, a1=2 * math.pi, axis="Y"):
    """環／扇形（在 x-z 平面，角度 0 = 朝上，沿軸厚度 w）；axis='X' 時改在 y-z 平面。"""
    full = abs(a1 - a0 - 2 * math.pi) < 1e-6
    n = seg if full else seg + 1
    rows = []
    for k in range(n):
        a = a0 + (a1 - a0) * k / seg
        sa, ca = math.sin(a), math.cos(a)
        row = []
        for (r, yy) in ((ro, -w / 2), (ro, w / 2), (ri, w / 2), (ri, -w / 2)):
            p = (r * sa, yy, r * ca) if axis == "Y" else (yy, r * sa, r * ca)
            row.append(bm.verts.new(Vector(p) + Vector(c)))
        rows.append(row)
    rng = range(n) if full else range(n - 1)
    for k in rng:
        a, b = rows[k], rows[(k + 1) % n]
        for j in range(4):
            bm.faces.new((a[j], b[j], b[(j + 1) % 4], a[(j + 1) % 4]))
    if not full:
        bm.faces.new(rows[0]); bm.faces.new(list(reversed(rows[-1])))


def seg_cyl(bm, a, b, r, seg=8):
    a, b = Vector(a), Vector(b); d = b - a
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
    q = d.to_track_quat("Z", "Y")
    bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=res["verts"])
    bmesh.ops.translate(bm, vec=(a + b) / 2, verts=res["verts"])


def rivet_row(bm, pts, r=0.022):
    for p in pts:
        ico(bm, p, r, sub=1, sz=(1, 1, 1))
    stat("rivets", len(pts))


# ---------- 彈出動畫 ----------
POPS = []


def pop(ob, f, kind="grow"):
    """grow 從原點長大；rise 只往上長；x 沿 x 長；drop 從上方掉下來彈一下。"""
    f = int(f)
    POPS.append((ob, f, kind))
    PREF.keyframe_new_interpolation_type = "BEZIER"
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 2.2), (9, 0.0), (13, 0.12), (17, 0.0)):
            ob.location.z = z + dz; ob.keyframe_insert("location", index=2, frame=f + df)
        ob.location.z = z
        return
    s0 = {"rise": (1, 1, 0.001), "x": (0.001, 1, 1)}.get(kind, (0.001, 0.001, 0.001))
    ob.scale = (0.0001, 0.0001, 0.0001); ob.keyframe_insert("scale", frame=f - 2)
    for df, s in ((-1, s0), (0, s0), (7, None), (10, None), (13, (1, 1, 1))):
        if s is None:
            k = 1.08 if df == 7 else 0.97
            s = {"rise": (1, 1, k), "x": (k, 1, 1)}.get(kind, (k, k, k))
        ob.scale = s
        ob.keyframe_insert("scale", frame=f + df)
    ob.scale = (1, 1, 1)


def window(t0, t1, i, n):
    return t0 + (t1 - t0) * (i / max(1, n - 1))


# ---------- 材質表 ----------
BLACK = lambda: mat("loco_black", hexc("#141416"), rough=0.22, coat=0.6)
RED = lambda: mat("loco_red", hexc("#b8201b"), rough=0.3, coat=0.4)
BRASS = lambda: mat("brass", hexc("#c9973a"), rough=0.22, metal=1.0)
STEEL = lambda: mat("steel", hexc("#b7b9bd"), rough=0.22, metal=1.0)
TIRE = lambda: mat("tire", hexc("#d9d6cf"), rough=0.35, metal=0.4)
DARK = lambda: mat("gunmetal", hexc("#2c2d30"), rough=0.4, metal=0.7)
WHITE = lambda: mat("trim_white", hexc("#ece7dc"), rough=0.35)
GLASS = lambda: mat("cab_glass", hexc("#1b2530"), rough=0.05, metal=0.2)

root = bpy.data.objects.new("loco_root", None); sc.collection.objects.link(root)


def T_(name, bm, mats, origin=None, smooth_all=False):
    return mk(name, bm, mats, origin=origin, parent=root, smooth_all=smooth_all)


# =================== 1 底盤：地面、道碴、枕木、鋼軌、車架 ===================
X_TRK0, X_TRK1 = -45.0, 115.0


def build_track():
    bm = bmesh.new(); box(bm, (35, 0, -0.05), (600, 600, 0.1))
    ground = mk("ground", bm, mat("grass", hexc("#5f8a3a"), rough=0.9, tex="grass"))
    pop(ground, T["chassis"], "rise")
    # 道碴：梯形斷面
    bm = bmesh.new()
    prof = [(-2.3, 0.0), (-1.55, 0.2), (1.55, 0.2), (2.3, 0.0)]
    vs0 = [bm.verts.new((X_TRK0, y, z)) for y, z in prof]
    vs1 = [bm.verts.new((X_TRK1, y, z)) for y, z in prof]
    for i in range(3):
        bm.faces.new((vs0[i], vs1[i], vs1[i + 1], vs0[i + 1]))
    bm.faces.new(list(reversed(vs0))); bm.faces.new(vs1)
    ballast = mk("ballast", bm, mat("ballast", hexc("#8d8880"), rough=0.95, tex="gravel"))
    pop(ballast, T["chassis"] + 6, "rise")
    # 枕木（木紋）＋道釘，分 12 段從車下往兩邊彈出
    wood = mat("sleeper", hexc("#6b4c35"), rough=0.85, tex="wood", scale=2)
    n_sl = 0; chunks = 12
    span = (X_TRK1 - X_TRK0) / chunks
    order = sorted(range(chunks), key=lambda c: abs(X_TRK0 + (c + 0.5) * span - 1.5))
    for rank, c in enumerate(order):
        bm = bmesh.new()
        x = X_TRK0 + c * span + 0.35
        while x < X_TRK0 + (c + 1) * span:
            jx = random.uniform(-0.02, 0.02)
            add(bm, lambda: box(bm, (x + jx, 0, 0.215), (0.24, 2.5, 0.13), rz=random.uniform(-0.02, 0.02), bev=0.015, seg=1), 0)
            for s in (-1, 1):
                for dy in (-0.11, 0.11):
                    add(bm, lambda: box(bm, (x, s * YR + dy, 0.29), (0.06, 0.04, 0.025)), 1)
            n_sl += 1; x += 0.7
        ob = mk(f"sleepers{c}", bm, [wood, DARK()], origin=(X_TRK0 + (c + 0.5) * span, 0, 0.2))
        pop(ob, T["chassis"] + 12 + rank * 4, "rise")
    stat("sleepers", n_sl); stat("spikes", n_sl * 4)
    # 鋼軌：I 形斷面沿 x 擠出
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new()
        L = X_TRK1 - X_TRK0; cx = (X_TRK0 + X_TRK1) / 2
        add(bm, lambda: box(bm, (cx, s * YR, 0.29), (L, 0.14, 0.02)), 0)
        add(bm, lambda: box(bm, (cx, s * YR, 0.32), (L, 0.025, 0.045)), 0)
        add(bm, lambda: box(bm, (cx, s * YR, Z_RAIL - 0.015), (L, 0.07, 0.03)), 1)
        ob = mk(f"rail{i}", bm, [mat("rail", hexc("#5b4a3e"), rough=0.6, metal=0.6), mat("railtop", hexc("#c8c6c2"), rough=0.15, metal=1.0)],
                origin=(1.5, s * YR, 0.3))
        pop(ob, T["chassis"] + 66 + i * 5, "x")
    cue(T["chassis"] + 12, "sleepers pop in a wave (12 bursts, 4 frames apart)")
    cue(T["chassis"] + 66, "rails slide out (2 long whooshes)")


def build_frame():
    f0 = T["chassis"] + 80
    # 主車架板
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new(); box(bm, (1.6, s * 0.55, 1.3), (9.7, 0.06, 0.8), bev=0.01, seg=1)
        for x in DRIVERS:   # 軸箱
            box(bm, (x, s * 0.55, ZC), (0.32, 0.1, 0.36), bev=0.02)
        pop(T_(f"frame{i}", bm, DARK(), origin=(1.6, s * 0.55, 1.3)), f0 + i * 3, "x")
    # 動輪軸
    bm = bmesh.new()
    for x in DRIVERS:
        cyl(bm, (x, 0, ZC), 0.09, 0.09, 1.3, seg=12, axis="Y")
    cyl(bm, (5.7, 0, ZCS), 0.07, 0.07, 1.3, seg=12, axis="Y")
    pop(T_("axles", bm, STEEL(), origin=(1.6, 0, ZC)), f0 + 8, "x")
    # 前緩衝樑（紅）＋緩衝器＋連結器
    bm = bmesh.new(); box(bm, (6.5, 0, 1.3), (0.16, 2.6, 0.6), bev=0.03)
    beam = T_("buffer_beam", bm, RED(), origin=(6.5, 0, 1.3)); pop(beam, f0 + 14)
    rb = bmesh.new()
    rivet_row(rb, [(6.585, y, z) for y in (-1.2, -0.6, 0.6, 1.2) for z in (1.08, 1.52)])
    pop(T_("beam_rivets", rb, DARK(), origin=(6.6, 0, 1.3)), f0 + 22)
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new()
        add(bm, lambda: cyl(bm, (6.68, s * 0.85, 1.3), 0.15, 0.15, 0.2, seg=24, axis="X"), 0, True)   # 底座（紅）
        add(bm, lambda: cyl(bm, (6.83, s * 0.85, 1.3), 0.07, 0.07, 0.35, seg=16, axis="X"), 2, True)   # 柱
        add(bm, lambda: cyl(bm, (7.03, s * 0.85, 1.3), 0.21, 0.23, 0.07, seg=32, axis="X"), 1, True)  # 盤
        pop(T_(f"buffer{i}", bm, [RED(), DARK(), STEEL()], origin=(6.6, s * 0.85, 1.3)), f0 + 26 + i * 4, "drop")
    bm = bmesh.new()
    box(bm, (6.7, 0, 1.25), (0.25, 0.08, 0.12)); box(bm, (6.86, 0, 1.18), (0.06, 0.08, 0.24))
    for z in (1.08,):
        box(bm, (6.95, 0, z), (0.2, 0.05, 0.05))
    pop(T_("coupler", bm, DARK(), origin=(6.6, 0, 1.25)), f0 + 34)
    # 後拖樑
    bm = bmesh.new(); box(bm, (-3.32, 0, 1.4), (0.14, 2.3, 0.5), bev=0.02)
    pop(T_("drag_beam", bm, RED(), origin=(-3.32, 0, 1.4)), f0 + 20)
    # 踏板（走道）＋紅色裙板＋白色收邊
    bm = bmesh.new(); box(bm, (2.72, 0, 1.95), (7.55, 2.62, 0.06))
    pop(T_("running_board", bm, BLACK(), origin=(2.72, 0, 1.95)), f0 + 38, "x")
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new()
        add(bm, lambda: box(bm, (2.72, s * 1.31, 1.84), (7.55, 0.04, 0.2)), 0)
        add(bm, lambda: box(bm, (2.72, s * 1.33, 1.975), (7.55, 0.025, 0.035)), 1)
        pop(T_(f"valance{i}", bm, [RED(), WHITE()], origin=(2.72, s * 1.31, 1.88)), f0 + 44 + i * 3, "x")
    # 駕駛室地板
    bm = bmesh.new(); box(bm, (-2.15, 0, 1.95), (2.3, 2.62, 0.06))
    pop(T_("cab_floor", bm, BLACK(), origin=(-2.15, 0, 1.95)), f0 + 50, "x")
    # 導輪轉向架架子
    bm = bmesh.new()
    for s in (-1, 1):
        box(bm, (5.7, s * 0.52, 0.95), (1.1, 0.06, 0.25), bev=0.01, seg=1)
        box(bm, (5.7, s * 0.52, ZCS), (0.26, 0.12, 0.26), bev=0.02)
    box(bm, (5.15, 0, 1.0), (0.12, 1.1, 0.1))
    pop(T_("pony_frame", bm, DARK(), origin=(5.7, 0, 0.95)), f0 + 54)
    # 煤水車底架＋轉向架側框（含彈簧）
    bm = bmesh.new(); box(bm, (-6.0, 0, 1.3), (4.9, 2.2, 0.12), bev=0.01, seg=1)
    box(bm, (-3.5, 0, 1.2), (0.12, 2.1, 0.3), bev=0.01)
    pop(T_("tender_frame", bm, DARK(), origin=(-6.0, 0, 1.26)), f0 + 58, "x")
    for j, xb in enumerate((-4.875, -7.175)):
        for s in (-1, 1):
            bm = bmesh.new()
            box(bm, (xb, s * 0.9, 0.95), (1.5, 0.06, 0.16), bev=0.01, seg=1)
            for xa in (xb - 0.475, xb + 0.475):
                box(bm, (xa, s * 0.92, ZCS), (0.24, 0.12, 0.26), bev=0.02)
            for k in range(4):   # 疊板彈簧
                box(bm, (xb, s * 0.93, 1.08 - k * 0.035), (0.9 - k * 0.18, 0.08, 0.03))
            pop(T_(f"bogie{j}{s}", bm, DARK(), origin=(xb, s * 0.9, 0.95)), f0 + 60 + j * 4 + (s + 1))


# =================== 2 鍋爐：鍋爐筒、煙箱、火箱、駕駛室、煤水車 ===================
ZB, RB = 2.72, 0.85


def build_boiler():
    f0 = T["boiler"] + 6
    for i, (xa, xb) in enumerate(((-1.0, 1.0), (1.0, 3.0), (3.0, 4.8))):
        bm = bmesh.new(); add(bm, lambda: cyl(bm, ((xa + xb) / 2, 0, ZB), RB, RB, xb - xa, seg=48, axis="X"), 0, True)
        pop(T_(f"boiler{i}", bm, BLACK(), origin=(xa, 0, ZB)), f0 + i * 12, "x")
    stat("boiler_rings", 3)
    # 煙箱＋前板＋門
    bm = bmesh.new(); add(bm, lambda: cyl(bm, (5.4, 0, ZB), 0.9, 0.9, 1.2, seg=48, axis="X"), 0, True)
    add(bm, lambda: box(bm, (5.4, 0, 1.98), (1.2, 1.1, 0.16)), 0)   # 鞍座
    pop(T_("smokebox", bm, BLACK(), origin=(5.4, 0, ZB)), f0 + 40)
    bm = bmesh.new()
    add(bm, lambda: cyl(bm, (6.03, 0, ZB), 0.9, 0.86, 0.06, seg=48, axis="X"), 0, True)
    add(bm, lambda: ico(bm, (6.06, 0, ZB), 0.64, sub=3, sz=(0.12, 1, 1)), 0, True)
    add(bm, lambda: cyl(bm, (6.13, 0, ZB), 0.13, 0.13, 0.05, seg=32, axis="X"), 1, True)   # 中央紅圓
    add(bm, lambda: box(bm, (6.17, 0, ZB - 0.14), (0.03, 0.04, 0.2)), 2)                   # 把手
    add(bm, lambda: box(bm, (6.19, 0, ZB), (0.03, 0.22, 0.04)), 2)
    for z in (ZB + 0.3, ZB - 0.3):   # 鉸鏈帶
        add(bm, lambda: box(bm, (6.12, -0.18, z), (0.03, 0.85, 0.06), bev=0.01, seg=1), 3)
    door = T_("smokebox_door", bm, [BLACK(), RED(), BRASS(), DARK()], origin=(6.05, 0, ZB))
    pop(door, f0 + 50)
    cue(f0 + 50, "smokebox door clunks shut")
    # 火箱（方頂）
    bm = bmesh.new(); box(bm, (-0.5, 0, 2.75), (1.0, 1.82, 1.5), bev=0.08, seg=3)
    pop(T_("firebox", bm, BLACK(), origin=(-0.5, 0, 2.0)), f0 + 60, "rise")
    # 駕駛室：前牆（兩個圓窗）、側牆（窗洞）、拱形車頂
    bm = bmesh.new(); box(bm, (-1.03, 0, 2.95), (0.06, 2.5, 2.0))
    pop(T_("cab_front", bm, BLACK(), origin=(-1.03, 0, 1.95)), f0 + 72, "rise")
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new()
        y = s * 1.25
        box(bm, (-2.15, y, 2.4), (2.3, 0.06, 0.9), bev=0.015, seg=1)        # 下半
        box(bm, (-1.15, y, 3.4), (0.3, 0.06, 1.1))                           # 前柱
        box(bm, (-1.7, y, 3.8), (0.8, 0.06, 0.3))                            # 窗上
        box(bm, (-2.35, y, 3.4), (0.5, 0.06, 1.1))                           # 窗與門之間
        box(bm, (-3.0, y, 3.85), (0.8, 0.06, 0.2))                           # 門上樑
        box(bm, (-3.32, y, 3.4), (0.12, 0.06, 1.1))                          # 後柱
        pop(T_(f"cab_side{i}", bm, BLACK(), origin=(-2.15, y, 1.95)), f0 + 80 + i * 5, "rise")
    bm = bmesh.new()
    ny = 14
    top, bot = [], []
    for k in range(ny + 1):
        yy = -1.42 + 2.84 * k / ny
        z = 3.95 + 0.28 * (1 - (yy / 1.42) ** 2)
        top.append((yy, z))
    vs = [[bm.verts.new((x, yy, z + dz)) for (yy, z) in top] for x in (-3.5, -0.88) for dz in (0.0, 0.06)]
    A, A2, B, B2 = vs[0], vs[1], vs[2], vs[3]
    for k in range(ny):
        bm.faces.new((A2[k], B2[k], B2[k + 1], A2[k + 1]))   # 上
        bm.faces.new((A[k], A[k + 1], B[k + 1], B[k]))       # 下
    for P_, Q in ((A, A2), (B, B2)):
        for k in range(ny):
            bm.faces.new((P_[k], P_[k + 1], Q[k + 1], Q[k]))
    for k in (0, ny):
        bm.faces.new((A[k], B[k], B2[k], A2[k]))
    for p in bm.faces:
        p.smooth = True
    roof = T_("cab_roof", bm, BLACK(), origin=(-2.2, 0, 4.1))
    pop(roof, f0 + 96, "drop")
    cue(f0 + 96 + 9, "cab roof lands (thud)")
    # 煤水車箱體
    bm = bmesh.new(); box(bm, (-6.0, 0, 2.15), (4.8, 2.5, 1.7), bev=0.07, seg=3)
    box(bm, (-6.0, 0, 3.04), (4.9, 2.62, 0.08), bev=0.02, seg=1)
    box(bm, (-3.62, 0, 2.65), (0.08, 2.3, 0.7))   # 前擋煤板
    pop(T_("tender_tank", bm, BLACK(), origin=(-6.0, 0, 1.3)), f0 + 108, "rise")
    cue(f0 + 108, "tender rises (long rising whoosh)")


# =================== 3 走行裝置：動輪、汽缸、導軌、十字頭、連桿 ===================
KIN = []   # 需要逐格關鍵格的物件


def wheel_mesh(R, s, phase, spokes, pin_out, counter=True):
    bm = bmesh.new()
    so = s  # 外側方向
    add(bm, lambda: ring(bm, (0, 0, 0), R, R - 0.09, 0.14, seg=48), 1, True)                       # 輪箍（白）
    add(bm, lambda: ring(bm, (0, -so * 0.055, 0), R + 0.035, R - 0.04, 0.03, seg=48), 2, True)    # 輪緣
    add(bm, lambda: ring(bm, (0, so * 0.01, 0), R - 0.09, R - 0.15, 0.1, seg=48), 0, True)        # 輪輞
    add(bm, lambda: cyl(bm, (0, so * 0.01, 0), 0.19 * R / 0.75, 0.19 * R / 0.75, 0.17, seg=24, axis="Y"), 0, True)
    add(bm, lambda: cyl(bm, (0, so * 0.1, 0), 0.08, 0.06, 0.06, seg=16, axis="Y"), 2, True)       # 軸蓋
    r_in, r_out = 0.17 * R / 0.75, R - 0.12
    for k in range(spokes):
        a = 2 * math.pi * k / spokes + phase
        L = r_out - r_in

        def sp(a=a, L=L):
            r = bmesh.ops.create_cube(bm, size=1.0); vs = r["verts"]
            bmesh.ops.scale(bm, vec=Vector((0.055 * R / 0.75, 0.065, L)), verts=vs)
            bmesh.ops.translate(bm, vec=Vector((0, so * 0.01, r_in + L / 2)), verts=vs)
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(a, 3, "Y"), verts=vs)
        add(bm, sp, 0)
    stat("spokes", spokes)
    if counter:   # 平衡塊（和曲柄相對）
        add(bm, lambda: ring(bm, (0, so * 0.03, 0), R - 0.13, 0.24, 0.07, seg=10,
                             a0=phase + math.pi - 0.8, a1=phase + math.pi + 0.8), 0, True)
        # 曲柄銷
        px, pz = RC * math.sin(phase), RC * math.cos(phase)
        add(bm, lambda: cyl(bm, (px, so * 0.06, pz), 0.11, 0.11, 0.06, seg=20, axis="Y"), 0, True)
        add(bm, lambda: cyl(bm, (px, so * (0.06 + pin_out) / 2, pz), 0.055, 0.055, pin_out - 0.06, seg=16, axis="Y"), 2, True)
        add(bm, lambda: cyl(bm, (px, so * pin_out, pz), 0.075, 0.075, 0.025, seg=16, axis="Y"), 2, True)
    return bm


def build_gear():
    f0 = T["gear"] + 4
    wm = [RED(), TIRE(), STEEL()]
    # 汽缸＋閥箱＋導軌
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new()
        add(bm, lambda: cyl(bm, (4.5, s * Y_MAIN, ZC), 0.3, 0.3, 1.0, seg=32, axis="X"), 0, True)
        add(bm, lambda: box(bm, (4.5, s * Y_MAIN, ZC + 0.38), (0.9, 0.42, 0.26), bev=0.03), 0)
        for xx in (4.0, 5.0):
            add(bm, lambda: cyl(bm, (xx, s * Y_MAIN, ZC), 0.33, 0.33, 0.05, seg=32, axis="X"), 1, True)
        add(bm, lambda: cyl(bm, (3.97, s * Y_MAIN, ZC), 0.08, 0.08, 0.08, seg=16, axis="X"), 1, True)   # 填料函
        add(bm, lambda: box(bm, (4.6, s * 0.86, 1.75), (0.16, 0.14, 0.4)), 0)     # 蒸汽管
        rb_pts = [(xx + 0.026 * (1 if xx > 4.5 else -1), s * Y_MAIN + 0.3 * math.sin(a), ZC + 0.3 * math.cos(a))
                  for xx in (4.0, 5.0) for a in (2 * math.pi * k / 12 for k in range(12))]
        add(bm, lambda: rivet_row(bm, rb_pts, r=0.018), 1)
        cyl_ob = T_(f"cylinder{i}", bm, [BLACK(), STEEL()], origin=(4.5, s * Y_MAIN, ZC))
        pop(cyl_ob, f0 + i * 4)
        bm = bmesh.new()
        for dz in (0.15, -0.15):
            box(bm, (3.42, s * Y_MAIN, ZC + dz), (1.15, 0.07, 0.04), bev=0.008, seg=1)
        box(bm, (2.88, s * Y_MAIN, ZC), (0.05, 0.07, 0.36))
        box(bm, (2.88, s * 0.75, ZC + 0.17), (0.05, 0.35, 0.05))   # 導軌支架
        pop(T_(f"guides{i}", bm, STEEL(), origin=(3.42, s * Y_MAIN, ZC)), f0 + 10 + i * 3, "x")
    # 動輪 6 個（左右曲柄差 90°）
    for j, x in enumerate(DRIVERS):
        for i, s in enumerate((-1, 1)):
            pin_out = (Y_MAIN + 0.035 - YR) if j == 1 else (Y_CPL + 0.03 - YR)
            bm = wheel_mesh(RD, s, PHASE[s], 12, pin_out)
            w = T_(f"driver{j}{'LR'[i]}", bm, wm, origin=None)
            w.location = (x, s * YR, ZC)
            pop(w, f0 + 18 + j * 7 + i * 3, "drop")
            KIN.append(("wheel", w, RD))
            cue(f0 + 18 + j * 7 + i * 3 + 9, f"driver wheel {j * 2 + i + 1}/6 lands (metal clank)")
    # 導輪、煤水車輪（8 輻、無曲柄）
    small = [(5.7, "pony")] + [(x, "tender") for x in (-4.4, -5.35, -6.7, -7.65)]
    for j, (x, kind) in enumerate(small):
        for i, s in enumerate((-1, 1)):
            bm = wheel_mesh(RS, s, 0.0, 8, 0, counter=False)
            w = T_(f"{kind}wheel{j}{'LR'[i]}", bm, wm)
            w.location = (x, s * YR, ZCS)
            pop(w, f0 + 42 + j * 5 + i * 2, "drop")
            KIN.append(("wheel", w, RS))
    # 聯結桿、主連桿、十字頭＋活塞桿
    rodm = [STEEL(), DARK()]
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new()
        span = DRIVERS[0] - DRIVERS[1]
        add(bm, lambda: box(bm, (0, 0, 0), (2 * span, 0.05, 0.1), bev=0.012, seg=1), 0)
        for xx in (-span, 0, span):
            add(bm, lambda: cyl(bm, (xx, 0, 0), 0.095, 0.095, 0.06, seg=24, axis="Y"), 0, True)
        add(bm, lambda: box(bm, (0, s * 0.03, 0), (2 * span - 0.3, 0.012, 0.04)), 1)   # 油溝
        cr = T_(f"coupling_rod{i}", bm, rodm)
        cr.location = rod_pose(1, s)["cpl"]
        pop(cr, f0 + 78 + i * 4, "x")
        KIN.append(("cpl", cr, s))
        bm = bmesh.new()
        verts = []
        for xx, hh in ((0.1, 0.14), (LMAIN - 0.08, 0.09)):
            verts.append((xx, hh))
        a0, a1 = verts
        vv = [bm.verts.new(v) for v in ((a0[0], -0.03, -a0[1] / 2), (a1[0], -0.03, -a1[1] / 2), (a1[0], -0.03, a1[1] / 2), (a0[0], -0.03, a0[1] / 2))]
        vw = [bm.verts.new(v) for v in ((a0[0], 0.03, -a0[1] / 2), (a1[0], 0.03, -a1[1] / 2), (a1[0], 0.03, a1[1] / 2), (a0[0], 0.03, a0[1] / 2))]
        def rodbody(vv=vv, vw=vw):
            bm.faces.new(vv); bm.faces.new(list(reversed(vw)))
            for k in range(4):
                bm.faces.new((vv[k], vw[k], vw[(k + 1) % 4], vv[(k + 1) % 4]))
        add(bm, rodbody, 0)
        add(bm, lambda: cyl(bm, (0, 0, 0), 0.12, 0.12, 0.07, seg=24, axis="Y"), 0, True)
        add(bm, lambda: cyl(bm, (LMAIN, 0, 0), 0.075, 0.075, 0.07, seg=20, axis="Y"), 0, True)
        add(bm, lambda: cyl(bm, (LMAIN, 0, 0), 0.035, 0.035, 0.12, seg=12, axis="Y"), 1, True)
        mr = T_(f"main_rod{i}", bm, rodm)
        pz = rod_pose(1, s)
        mr.location = pz["main"]; mr.rotation_euler = (0, pz["main_ry"], 0)
        pop(mr, f0 + 90 + i * 4, "x")
        KIN.append(("main", mr, s))
        bm = bmesh.new()
        add(bm, lambda: box(bm, (0, 0, 0), (0.32, 0.1, 0.2), bev=0.015), 0)
        add(bm, lambda: cyl(bm, (0.16 + 0.55, 0, 0), 0.035, 0.035, 1.1, seg=12, axis="X"), 1, True)
        ch = T_(f"crosshead{i}", bm, [STEEL(), STEEL()])
        ch.location = pz["xh"]
        pop(ch, f0 + 100 + i * 3)
        KIN.append(("xh", ch, s))
    cue(f0 + 78, "coupling rods snap on (2 clicks)")
    cue(f0 + 90, "main rods snap on (2 clicks)")
    cue(F_ROLL0, "test roll: one wheel revolution (4.71 m), soft rumble + rod clank")


def rod_pose(f, s):
    """運動學：輪角 θ=x/R，曲柄銷 = 輪心 + RC·(sin(θ+φ), cos(θ+φ))，十字頭在 z=輪心高 上滑動。"""
    th = theta(f) + PHASE[s]
    px, pz = RC * math.sin(th), RC * math.cos(th)
    pin = Vector((XMAIN + px, s * Y_MAIN, ZC + pz))
    dz = ZC - pin.z
    xh = pin.x + math.sqrt(LMAIN * LMAIN - dz * dz)
    ry = math.atan2(-dz, xh - pin.x)
    return {"cpl": Vector((XMAIN + px, s * Y_CPL, ZC + pz)), "main": pin, "main_ry": ry,
            "xh": Vector((xh, s * Y_MAIN, ZC))}


# =================== 4 細節：煙囪、汽包、鐘、汽笛、頭燈、扶手、鉚釘、管路、煤 ===================
def build_details():
    f0 = T["details"] + 6
    bm = bmesh.new()
    add(bm, lambda: cyl(bm, (X_STACK, 0, 3.62), 0.42, 0.3, 0.2, seg=32), 0, True)
    add(bm, lambda: cyl(bm, (X_STACK, 0, 4.1), 0.27, 0.32, 0.85, seg=32), 0, True)
    add(bm, lambda: cyl(bm, (X_STACK, 0, 4.57), 0.37, 0.36, 0.1, seg=32), 0, True)
    add(bm, lambda: cyl(bm, (X_STACK, 0, 4.625), 0.27, 0.27, 0.01, seg=32), 1, False)
    stack = T_("smokestack", bm, [BLACK(), mat("soot", hexc("#050505"), rough=0.9)], origin=(X_STACK, 0, 3.55))
    pop(stack, f0, "drop")
    cue(f0 + 9, "smokestack lands (deep clank)")
    bm = bmesh.new()
    add(bm, lambda: cyl(bm, (2.0, 0, 3.62), 0.46, 0.42, 0.2, seg=32), 0, True)
    add(bm, lambda: cyl(bm, (2.0, 0, 3.8), 0.4, 0.4, 0.3, seg=32), 1, True)
    add(bm, lambda: ico(bm, (2.0, 0, 3.95), 0.4, sub=3, sz=(1, 1, 0.55)), 1, True)
    pop(T_("steam_dome", bm, [BLACK(), BRASS()], origin=(2.0, 0, 3.55)), f0 + 10, "drop")
    bm = bmesh.new()
    add(bm, lambda: cyl(bm, (0.5, 0, 3.66), 0.32, 0.3, 0.26, seg=28), 0, True)
    add(bm, lambda: ico(bm, (0.5, 0, 3.8), 0.3, sub=3, sz=(1, 1, 0.5)), 1, True)
    pop(T_("sand_dome", bm, [BLACK(), BRASS()], origin=(0.5, 0, 3.55)), f0 + 18, "drop")
    bm = bmesh.new()   # 鐘
    add(bm, lambda: box(bm, (1.25, 0, 3.7), (0.06, 0.34, 0.06)), 1)
    add(bm, lambda: box(bm, (1.25, 0.15, 3.85), (0.05, 0.05, 0.3)), 1)
    add(bm, lambda: box(bm, (1.25, -0.15, 3.85), (0.05, 0.05, 0.3)), 1)
    add(bm, lambda: cyl(bm, (1.25, 0, 3.86), 0.17, 0.09, 0.22, seg=24), 0, True)
    add(bm, lambda: ico(bm, (1.25, 0, 3.98), 0.09, sub=2), 0, True)
    pop(T_("bell", bm, [BRASS(), DARK()], origin=(1.25, 0, 3.6)), f0 + 26, "drop")
    cue(f0 + 26 + 9, "brass bell lands (ding)")
    bm = bmesh.new()   # 汽笛＋安全閥
    add(bm, lambda: cyl(bm, (-0.6, 0.2, 3.85), 0.03, 0.03, 0.35, seg=12), 0, True)
    add(bm, lambda: cyl(bm, (-0.6, 0.2, 4.12), 0.07, 0.07, 0.24, seg=20), 0, True)
    add(bm, lambda: cyl(bm, (-0.6, 0.2, 4.26), 0.09, 0.0, 0.07, seg=20), 0, True)
    for yy in (-0.2, -0.05):
        add(bm, lambda: cyl(bm, (-0.45, yy, 3.6), 0.05, 0.05, 0.25, seg=14), 0, True)
        add(bm, lambda: cyl(bm, (-0.45, yy, 3.75), 0.07, 0.04, 0.06, seg=14), 0, True)
    pop(T_("whistle", bm, BRASS(), origin=(-0.6, 0, 3.55)), f0 + 32, "drop")
    # 頭燈（煙箱頂、側邊）＋前方兩盞標識燈
    bm = bmesh.new()
    add(bm, lambda: box(bm, (5.85, -0.5, 3.48), (0.3, 0.22, 0.2)), 0)
    add(bm, lambda: cyl(bm, (5.9, -0.5, 3.78), 0.21, 0.21, 0.4, seg=32, axis="X"), 1, True)
    add(bm, lambda: ring(bm, (6.11, -0.5, 3.78), 0.23, 0.15, 0.05, seg=32, axis="X"), 1, True)
    add(bm, lambda: cyl(bm, (6.1, -0.5, 3.78), 0.16, 0.16, 0.02, seg=32, axis="X"), 2, True)
    add(bm, lambda: cyl(bm, (5.9, -0.5, 4.02), 0.05, 0.05, 0.12, seg=12), 1, True)
    lamp_m = mat("headlamp_lens", hexc("#fff1c9"), rough=0.1, emis=hexc("#ffe2a8"), ek=18.0)
    pop(T_("headlamp", bm, [DARK(), BRASS(), lamp_m], origin=(5.9, -0.5, 3.5)), f0 + 40, "drop")
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new()
        add(bm, lambda: cyl(bm, (6.3, s * 0.95, 2.1), 0.12, 0.12, 0.18, seg=24, axis="X"), 0, True)
        add(bm, lambda: cyl(bm, (6.4, s * 0.95, 2.1), 0.1, 0.1, 0.02, seg=24, axis="X"), 1, True)
        add(bm, lambda: box(bm, (6.3, s * 0.95, 2.26), (0.04, 0.04, 0.12)), 0)
        pop(T_(f"marker{i}", bm, [WHITE(), mat("marker_lens", hexc("#f4f1ea"), rough=0.1, emis=hexc("#fff6dd"), ek=4.0)],
               origin=(6.3, s * 0.95, 2.0)), f0 + 46 + i * 3, "drop")
    # 扶手＋立柱、前方扶手
    for i, s in enumerate((-1, 1)):
        bm = bmesh.new()
        y = s * (RB + 0.13); zr = ZB + 0.22
        seg_cyl(bm, (-0.95, y, zr), (5.95, y, zr), 0.022, seg=8)
        for x in (-0.6, 0.6, 1.8, 3.0, 4.2, 5.4):
            seg_cyl(bm, (x, s * (RB - 0.02), zr), (x, y, zr), 0.018, seg=6)
            ico(bm, (x, y, zr), 0.035, sub=1)
        stat("stanchions", 6)
        pop(T_(f"handrail{i}", bm, STEEL(), origin=(2.5, y, zr)), f0 + 56 + i * 4, "x")
    bm = bmesh.new()
    seg_cyl(bm, (6.18, -0.75, 1.98), (6.18, -0.75, 3.1), 0.022)
    seg_cyl(bm, (6.18, 0.75, 1.98), (6.18, 0.75, 3.1), 0.022)
    pop(T_("front_rails", bm, STEEL(), origin=(6.18, 0, 2.0)), f0 + 64, "rise")
    # 鍋爐束帶
    bm = bmesh.new()
    for x in (-0.95, 0.95, 2.95, 4.75):
        add(bm, lambda: ring(bm, (x, 0, ZB), RB + 0.012, RB - 0.02, 0.05, seg=48, axis="X"), 0, True)
    pop(T_("boiler_bands", bm, STEEL(), origin=(2, 0, ZB)), f0 + 70, "x")
    # 鉚釘：煙箱前板一圈、煙箱兩道接縫、緩衝樑、駕駛室邊、煤水車邊
    batches = []
    pts = [(6.07, 0.8 * math.sin(a), ZB + 0.8 * math.cos(a)) for a in (2 * math.pi * k / 36 for k in range(36))]
    pts += [(6.0 - 0.02, 0, 0)][:0]
    batches.append(("rivets_front", pts))
    pts = []
    for x in (4.84, 5.95):
        for k in range(40):
            a = 2 * math.pi * k / 40
            if math.cos(a) < -0.75:
                continue
            pts.append((x, (RB + 0.06) * math.sin(a), ZB + (RB + 0.06) * math.cos(a)))
    for x in (1.0, 3.0):
        for k in range(44):
            a = 2 * math.pi * k / 44
            if math.cos(a) < -0.6:
                continue
            pts.append((x, (RB + 0.005) * math.sin(a), ZB + (RB + 0.005) * math.cos(a)))
    batches.append(("rivets_boiler", pts))
    pts = []
    for s in (-1, 1):
        for k in range(16):
            pts.append((-3.28 + k * 0.152, s * 1.285, 2.03))
        for k in range(8):
            pts.append((-1.03 + 0, s * 1.285, 2.1 + k * 0.24))
        for k in range(30):
            pts.append((-8.33 + k * 0.158, s * 1.28, 2.95))
            pts.append((-8.33 + k * 0.158, s * 1.28, 1.4))
    batches.append(("rivets_cab_tender", pts))
    for j, (nm, pts) in enumerate(batches):
        bm = bmesh.new(); rivet_row(bm, pts, r=0.022)
        pop(T_(nm, bm, BLACK()), f0 + 76 + j * 8)
    cue(f0 + 76, f"rivets pop in 3 bursts ({STATS.get('rivets', 0)} rivets) — rapid tick-tick")
    # 管路（黃銅注水器管、砂管、排氣管）
    bm = bmesh.new()
    for s in (-1, 1):
        y = s * 0.95
        pts = [(-0.95, y, 3.1), (-0.95, y, 2.15), (2.2, y, 2.15), (2.4, s * 0.9, 1.98)]
        for a, b in zip(pts, pts[1:]):
            seg_cyl(bm, a, b, 0.035, seg=10)
        for a in pts[1:-1]:
            ico(bm, a, 0.045, sub=1)
        seg_cyl(bm, (0.5, s * 0.25, 3.62), (0.5, s * 0.92, 2.6), 0.025, seg=8)       # 砂管
        seg_cyl(bm, (0.5, s * 0.92, 2.6), (1.5, s * 1.05, 1.9), 0.025, seg=8)
    pop(T_("pipes", bm, BRASS(), origin=(0.6, 0, 2.2)), f0 + 104)
    # 駕駛室窗框（黃銅）＋玻璃＋圓窗
    bm = bmesh.new(); bg = bmesh.new()
    for s in (-1, 1):
        y = s * 1.285
        add(bm, lambda: box(bm, (-1.7, y, 3.62), (0.86, 0.04, 0.05)), 0)
        add(bm, lambda: box(bm, (-1.7, y, 2.88), (0.86, 0.04, 0.05)), 0)
        add(bm, lambda: box(bm, (-1.3, y, 3.25), (0.05, 0.04, 0.78)), 0)
        add(bm, lambda: box(bm, (-2.1, y, 3.25), (0.05, 0.04, 0.78)), 0)
        box(bg, (-1.7, s * 1.25, 3.25), (0.78, 0.015, 0.72))
        add(bm, lambda: ring(bm, (-1.07, s * 0.72, 3.62), 0.2, 0.15, 0.04, seg=28, axis="X"), 0, True)
        cyl(bg, (-1.05, s * 0.72, 3.62), 0.16, 0.16, 0.01, seg=28, axis="X")
    pop(T_("window_frames", bm, BRASS(), origin=(-1.7, 0, 3.25)), f0 + 112)
    pop(T_("cab_glass", bg, GLASS(), origin=(-1.7, 0, 3.25)), f0 + 116)
    # 車號牌（黃銅字）
    for i, s in enumerate((-1, 1)):
        cu = bpy.data.curves.new(f"num{i}", "FONT"); cu.body = "1926"; cu.size = 0.32; cu.extrude = 0.012
        cu.align_x = "CENTER"; cu.align_y = "CENTER"
        tx = bpy.data.objects.new(f"cab_number{i}", cu); C_TRAIN.objects.link(tx); tx.parent = root
        tx.location = (-2.15, s * 1.29, 2.45); tx.rotation_euler = (math.pi / 2, 0, 0 if s < 0 else math.pi)
        cu.materials.append(BRASS())
        pop(tx, f0 + 122 + i * 2)
    # 煤（三堆）
    coal_m = mat("coal", hexc("#121212"), rough=0.45, metal=0.2)
    for j in range(3):
        bm = bmesh.new()
        xc = -4.3 - j * 0.85
        for k in range(28):
            ico(bm, (xc + random.uniform(-0.5, 0.5), random.uniform(-1.0, 1.0), 3.05 + random.uniform(0.0, 0.45) * (1 - abs(j - 1) * 0.3)),
                random.uniform(0.12, 0.24), sub=1, sz=(1, 1, 0.8))
        stat("coal_lumps", 28)
        pop(T_(f"coal{j}", bm, coal_m, origin=(xc, 0, 3.1)), f0 + 128 + j * 4, "drop")
    cue(f0 + 128 + 9, "coal dumps into tender (3 gravel crunches)")
    # 煤水車細節：紅色腰線、後梯、水箱蓋、後緩衝器
    bm = bmesh.new()
    for s in (-1, 1):
        add(bm, lambda: box(bm, (-6.0, s * 1.255, 1.55), (4.7, 0.02, 0.06)), 0)
        add(bm, lambda: box(bm, (-6.0, s * 1.255, 2.85), (4.7, 0.02, 0.04)), 0)
        add(bm, lambda: box(bm, (-2.15, s * 1.27, 2.08), (2.2, 0.02, 0.04)), 0)
    add(bm, lambda: cyl(bm, (-7.6, 0, 3.12), 0.32, 0.32, 0.08, seg=28), 1, True)
    for s in (-1, 1):
        add(bm, lambda: cyl(bm, (-8.5, s * 0.85, 1.35), 0.15, 0.15, 0.2, seg=20, axis="X"), 0, True)
        add(bm, lambda: cyl(bm, (-8.65, s * 0.85, 1.35), 0.2, 0.2, 0.06, seg=24, axis="X"), 2, True)
        for k in range(5):
            add(bm, lambda: box(bm, (-8.43, s * 0.95, 1.5 + k * 0.3), (0.04, 0.3, 0.03)), 2)
    pop(T_("tender_details", bm, [RED(), BRASS(), DARK()], origin=(-6, 0, 2)), f0 + 140)


# =================== 6 車站：月台、站房、燈柱、圍籬、山丘、樹、草 ===================
def build_station():
    f0 = T["station"] + 4
    # 月台
    bm = bmesh.new()
    add(bm, lambda: box(bm, (0, 5.0, 0.45), (30, 5.8, 0.9)), 0)
    pl = mk("platform", bm, [mat("platform_brick", hexc("#b26a4d"), rough=0.85, tex="brick", scale=1.0)], origin=(0, 5.0, 0))
    pop(pl, f0, "rise")
    bm = bmesh.new()
    add(bm, lambda: box(bm, (0, 2.3, 0.91), (30.02, 0.6, 0.04), bev=0.01, seg=1), 0)
    add(bm, lambda: box(bm, (0, 2.7, 0.935), (30.02, 0.12, 0.01)), 1)
    pop(mk("platform_edge", bm, [mat("concrete", hexc("#c9c4ba"), rough=0.8, tex="noise", scale=4),
                                 mat("safety_yellow", hexc("#e8c12a"), rough=0.5)], origin=(0, 2.3, 0.9)), f0 + 6, "x")
    # 站房
    wall_m = mat("station_wall", hexc("#e9dcc0"), rough=0.85, tex="noise", scale=2)
    trim_m = mat("station_trim", hexc("#7a3b2a"), rough=0.6)
    bm = bmesh.new()
    add(bm, lambda: box(bm, (0, 10.4, 2.4), (11, 4.0, 3.0)), 0)
    add(bm, lambda: box(bm, (0, 10.4, 1.2), (11.1, 4.1, 0.6)), 1)     # 牆裙
    pop(mk("station_house", bm, [wall_m, trim_m], origin=(0, 10.4, 0.9)), f0 + 14, "rise")
    bm = bmesh.new()
    for s in (-1, 1):
        vs = [bm.verts.new(v) for v in ((-6.2, 10.4 + s * 2.9, 3.65), (6.2, 10.4 + s * 2.9, 3.65), (6.2, 10.4, 5.3), (-6.2, 10.4, 5.3))]
        bm.faces.new(vs)
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.12)
    for s in (-1, 1):   # 山牆
        vs = [bm.verts.new(v) for v in ((s * 5.5, 8.4, 3.9), (s * 5.5, 12.4, 3.9), (s * 5.5, 10.4, 5.2))]
        bm.faces.new(vs)
    roof = mk("station_roof", bm, [mat("roof_tiles", hexc("#a34a33"), rough=0.7, tex="rooftile")], origin=(0, 10.4, 4.2))
    pop(roof, f0 + 30, "drop")
    cue(f0 + 39, "station roof lands")
    # 門窗
    bm = bmesh.new()
    for x in (-4.2, -2.3, 2.3, 4.2):
        add(bm, lambda: box(bm, (x, 8.38, 2.5), (1.0, 0.06, 1.3)), 0)
        add(bm, lambda: box(bm, (x, 8.35, 2.5), (1.12, 0.04, 0.08)), 1)
        add(bm, lambda: box(bm, (x, 8.35, 2.5), (0.06, 0.04, 1.4)), 1)
        add(bm, lambda: box(bm, (x, 8.33, 1.82), (1.25, 0.12, 0.08)), 1)
    add(bm, lambda: box(bm, (0, 8.38, 2.05), (1.4, 0.06, 2.3)), 2)
    add(bm, lambda: box(bm, (0, 8.34, 3.3), (1.6, 0.06, 0.12)), 1)
    stat("station_windows", 4)
    pop(mk("station_openings", bm, [GLASS(), mat("window_white", hexc("#f2efe6"), rough=0.5),
                                     mat("door_wood", hexc("#6a3f26"), rough=0.6, tex="wood")], origin=(0, 8.36, 2.2)), f0 + 44)
    # 站名牌
    bm = bmesh.new(); box(bm, (0, 8.1, 3.6), (3.2, 0.08, 0.5), bev=0.02)
    pop(mk("sign_board", bm, [mat("sign_navy", hexc("#1f3550"), rough=0.5)], origin=(0, 8.1, 3.6)), f0 + 52, "drop")
    cu = bpy.data.curves.new("sign_txt", "FONT"); cu.body = "MAPLE HILL"; cu.size = 0.3; cu.extrude = 0.01
    cu.align_x = "CENTER"; cu.align_y = "CENTER"
    tx = bpy.data.objects.new("sign_text", cu); C_WORLD.objects.link(tx)
    tx.location = (0, 8.05, 3.6); tx.rotation_euler = (math.pi / 2, 0, 0)
    cu.materials.append(mat("sign_letters", hexc("#f3ead2"), rough=0.4))
    pop(tx, f0 + 58)
    # 月台燈柱、長椅、行李、圍籬
    post_m = mat("iron_green", hexc("#24382c"), rough=0.4, metal=0.5)
    for i, x in enumerate((-12, -7, 7, 12)):
        bm = bmesh.new()
        add(bm, lambda: cyl(bm, (x, 3.4, 2.2), 0.06, 0.05, 2.6, seg=12), 0, True)
        add(bm, lambda: cyl(bm, (x, 3.4, 1.0), 0.12, 0.08, 0.2, seg=12), 0, True)
        add(bm, lambda: cyl(bm, (x, 3.4, 3.62), 0.18, 0.12, 0.38, seg=6), 1, True)
        add(bm, lambda: cyl(bm, (x, 3.4, 3.88), 0.04, 0.24, 0.14, seg=6), 0, True)
        add(bm, lambda: ico(bm, (x, 3.4, 3.98), 0.07, sub=1), 2, True)
        pop(mk(f"lamp_post{i}", bm, [post_m, mat("lamp_glass", hexc("#f4ecd0"), rough=0.1), RED()], origin=(x, 3.4, 0.9)),
            f0 + 64 + i * 5, "rise")
    stat("lamp_posts", 4)
    bench_m = mat("bench_wood", hexc("#9a6a3f"), rough=0.7, tex="wood")
    for i, x in enumerate((-9.5, 9.5)):
        bm = bmesh.new()
        for k in range(3):
            add(bm, lambda: box(bm, (x, 6.6 + k * 0.13, 1.35), (1.8, 0.11, 0.04)), 0)
        for k in range(3):
            add(bm, lambda: box(bm, (x, 6.98, 1.5 + k * 0.13), (1.8, 0.04, 0.1)), 0)
        for xx in (x - 0.8, x + 0.8):
            add(bm, lambda: box(bm, (xx, 6.75, 1.12), (0.06, 0.5, 0.44)), 1)
        pop(mk(f"bench{i}", bm, [bench_m, post_m], origin=(x, 6.8, 0.9)), f0 + 86 + i * 4, "drop")
    bm = bmesh.new()   # 行李箱、牛奶罐
    for k, (x, y) in enumerate(((-5.5, 4.8), (-5.0, 5.2), (6.2, 5.5))):
        add(bm, lambda: box(bm, (x, y, 1.12), (0.6, 0.4, 0.44), bev=0.04), 0)
    for k, (x, y) in enumerate(((8.0, 4.4), (8.4, 4.5), (8.2, 4.9))):
        add(bm, lambda: cyl(bm, (x, y, 1.25), 0.17, 0.17, 0.7, seg=16), 1, True)
        add(bm, lambda: cyl(bm, (x, y, 1.66), 0.1, 0.12, 0.12, seg=16), 1, True)
    pop(mk("luggage", bm, [mat("luggage", hexc("#7b4a2b"), rough=0.6), mat("milk_can", hexc("#c9ccd0"), rough=0.3, metal=0.9)],
           origin=(0, 5, 0.9)), f0 + 96, "drop")
    fence_m = mat("fence", hexc("#f0ebe0"), rough=0.7)
    n_post = 0
    for c in range(6):
        bm = bmesh.new()
        xa = -30 + c * 20
        x = xa
        while x < xa + 20:
            box(bm, (x, -9.5, 0.55), (0.09, 0.09, 1.1)); n_post += 1; x += 2.0
        for z in (0.45, 0.85):
            box(bm, (xa + 10, -9.5, z), (20, 0.04, 0.1))
        pop(mk(f"fence{c}", bm, fence_m, origin=(xa + 10, -9.5, 0)), f0 + 100 + c * 3, "rise")
    stat("fence_posts", n_post)
    # 號誌機
    bm = bmesh.new()
    add(bm, lambda: cyl(bm, (-21, 2.6, 2.6), 0.08, 0.06, 5.2, seg=12), 0, True)
    add(bm, lambda: box(bm, (-21, 2.45, 4.6), (1.1, 0.04, 0.22)), 1)
    add(bm, lambda: box(bm, (-21.3, 2.43, 4.6), (0.12, 0.05, 0.22)), 2)
    add(bm, lambda: ico(bm, (-21, 2.6, 5.25), 0.1, sub=1), 0)
    pop(mk("signal", bm, [post_m, RED(), WHITE()], origin=(-21, 2.6, 0)), f0 + 118, "rise")
    # 山丘
    hill_m = mat("hills", hexc("#6e9a4a"), rough=0.95, tex="noise", scale=0.08)
    far_m = mat("far_hills", hexc("#8fae8a"), rough=0.95)
    for i, (x, y, sx, sy, sz, m_) in enumerate(((-30, 70, 60, 30, 14, hill_m), (40, 80, 70, 35, 18, hill_m), (110, 60, 50, 30, 12, hill_m),
                                                (0, 150, 120, 40, 30, far_m), (120, 160, 120, 40, 36, far_m), (-90, 130, 80, 40, 26, far_m),
                                                (60, -90, 80, 30, 16, hill_m), (160, 40, 50, 60, 20, hill_m))):
        bm = bmesh.new(); ico(bm, (x, y, -sz * 0.35), 1.0, sub=3, sz=(sx, sy, sz))
        pop(mk(f"hill{i}", bm, m_, origin=(x, y, 0), smooth_all=True), f0 + 2 + i * 3, "rise")
    # 樹（低多邊形）
    leaf_m = mat("leaves", [hexc("#4f7f34"), hexc("#6a9a3c"), hexc("#3d6b30"), hexc("#7fa848")], rough=0.8, tex="rand")
    bark_m = mat("bark", hexc("#5a3f2c"), rough=0.9)
    spots = [(-16, 12), (-11, 15), (14, 13), (19, 16), (25, 9), (31, 12), (40, 10), (47, 14), (55, 9), (62, 13), (-22, 9),
             (28, 22), (50, 24), (8, 18), (-4, 17), (70, 18), (44, -14), (58, -16), (30, -15), (75, -12), (20, -18), (85, 10)]
    for i, (x, y) in enumerate(spots):
        bm = bmesh.new()
        h = random.uniform(3.5, 6.5)
        add(bm, lambda: cyl(bm, (x, y, h * 0.3), 0.16, 0.12, h * 0.6, seg=8), 0, True)
        for k in range(4):
            add(bm, lambda: ico(bm, (x + random.uniform(-0.6, 0.6), y + random.uniform(-0.6, 0.6), h * (0.62 + 0.13 * k)),
                                 random.uniform(1.0, 1.6) * (1 - k * 0.16), sub=2), 1, True)
        pop(mk(f"tree{i}", bm, [bark_m, leaf_m], origin=(x, y, 0)), f0 + 20 + i * 4, "grow")
    stat("trees", len(spots))
    cue(f0 + 20, f"{len(spots)} trees pop up (soft pops, 4 frames apart)")
    # 草叢＋小花（相機那一側與月台後方）
    grass_m = mat("grass_tufts", [hexc("#5e8f37"), hexc("#7aa843"), hexc("#4c7a2f")], rough=0.8, tex="rand")
    n_t = 0
    for c, (xa, xb, ya, yb, n) in enumerate(((-25, 15, -9.3, -2.6, 900), (15, 60, -9.3, -2.6, 1100), (60, 90, -9.3, -2.6, 500),
                                             (15, 70, 2.6, 9.0, 700), (-30, -15, 2.6, 9, 250))):
        bm = bmesh.new()
        for _ in range(n):
            x, y = random.uniform(xa, xb), random.uniform(ya, yb)
            hgt = random.uniform(0.12, 0.32)
            for b in range(4):
                a = random.uniform(0, 2 * math.pi); lean = random.uniform(0.03, 0.09)
                v0 = bm.verts.new((x + 0.03 * math.cos(a + 1.5), y + 0.03 * math.sin(a + 1.5), 0))
                v1 = bm.verts.new((x - 0.03 * math.cos(a + 1.5), y - 0.03 * math.sin(a + 1.5), 0))
                v2 = bm.verts.new((x + lean * math.cos(a), y + lean * math.sin(a), hgt * random.uniform(0.7, 1.1)))
                bm.faces.new((v0, v1, v2))
            n_t += 1
        pop(mk(f"grass{c}", bm, grass_m, origin=((xa + xb) / 2, (ya + yb) / 2, 0)), f0 + 24 + c * 6, "rise")
    stat("grass_tufts", n_t)
    flower_m = mat("flowers", [hexc("#f5f0e0"), hexc("#f2c934"), hexc("#e86a8a")], rough=0.6, tex="rand")
    for c in range(3):
        bm = bmesh.new()
        for _ in range(140):
            x, y = random.uniform(-20 + c * 30, 10 + c * 30), random.choice((random.uniform(-9, -2.8), random.uniform(3, 9)))
            if -15 < x < 15 and y > 0:
                continue
            ico(bm, (x, y, random.uniform(0.15, 0.3)), 0.045, sub=1)
        pop(mk(f"flowers{c}", bm, flower_m, origin=(c * 30 - 5, 0, 0)), f0 + 50 + c * 6)
    # 天上的雲
    cloud_m = plain_mat("cloud", (0.95, 0.96, 0.98), rough=1.0, emis=0.35)
    for i, (x, y, z, s) in enumerate(((-40, 160, 45, 14), (30, 190, 60, 18), (100, 170, 40, 12), (60, -150, 50, 16),
                                      (150, 120, 55, 15), (-10, 140, 70, 10))):
        bm = bmesh.new()
        for k in range(9):
            ico(bm, (x + random.uniform(-1.4, 1.4) * s, y + random.uniform(-0.3, 0.3) * s, z + random.uniform(-0.15, 0.35) * s),
                random.uniform(0.45, 0.8) * s, sub=2, sz=(1, 1, 0.7))
        ob = mk(f"cloud{i}", bm, cloud_m, origin=(x, y, z), smooth_all=True)
        pop(ob, f0 + 10 + i * 5)


# =================== 7 蒸汽：每個活塞衝程排一口 ===================
STEAM_M = None
PUFFS = []


def puff_mesh(name, size, n=9):
    bm = bmesh.new()
    for k in range(n):
        r = random.uniform(0.34, 0.6)
        ico(bm, (random.uniform(-0.35, 0.35), random.uniform(-0.3, 0.3), random.uniform(-0.15, 0.35)), r, sub=3)
    for k in range(10):   # 表面小泡泡：花椰菜狀
        a, b = random.uniform(0, 6.28), random.uniform(-0.3, 1.3)
        p = Vector((math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b))) * 0.62
        ico(bm, (p.x, p.y, p.z + 0.1), random.uniform(0.15, 0.26), sub=2)
    ob = mk(name, bm, STEAM_M, col=C_STEAM, smooth_all=True)
    return ob


def ease_out(t):
    return 1 - (1 - t) ** 2.4


def puff(fs, p0, life, size, drift, rise, name):
    ob = puff_mesh(name, size)
    PREF.keyframe_new_interpolation_type = "LINEAR"
    ob.location = p0; ob.scale = (0, 0, 0); ob.color = (1, 1, 1, 1)
    ob.keyframe_insert("scale", frame=fs - 1); ob.keyframe_insert("location", frame=fs - 1)
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=fs - 2)
    ob.hide_render = False; ob.keyframe_insert("hide_render", frame=fs - 1)
    ob.keyframe_insert("color", frame=fs - 1)
    rz0 = random.uniform(0, 6.28)
    steps = list(range(0, life + 1, 4))
    if steps[-1] != life:
        steps.append(life)
    for st in steps:
        t = st / life; e = ease_out(t)
        ob.location = Vector(p0) + Vector((drift[0] * e, drift[1] * e, rise * e))
        k = size * (0.22 + 0.78 * ease_out(min(1, t * 1.6)) + 0.3 * t)
        ob.scale = (k, k, k * 0.9)
        ob.rotation_euler = (0, 0, rz0 + 0.6 * t)
        ob.color = (1, 1, 1, 1.0 if t < 0.45 else max(0.0, 1 - (t - 0.45) / 0.55))
        for path in ("location", "scale", "rotation_euler", "color"):
            ob.keyframe_insert(path, frame=fs + st)
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=fs + life + 1)
    set_linear(ob, {"location", "scale", "rotation_euler", "color"})
    PUFFS.append(ob)
    stat("steam_puffs")
    return ob


def build_steam():
    global STEAM_M
    STEAM_M = plain_mat("steam", (0.97, 0.97, 0.98), rough=1.0, emis=0.7, alpha_obj=True)
    rnd = random.Random(5)
    # 發車前：汽笛噴一口、煙囪冒兩口
    fw = T["depart"] + 8
    puff(fw, (XS[fw] - 0.6, 0.2, 4.35), 40, 0.45, (-0.4, 0, 0), 1.2, "whistle_steam")
    cue(fw, "WHISTLE (2 s)")
    for k, fi in enumerate((T["depart"] + 14, T["depart"] + 26)):
        puff(fi, (XS[fi] + X_STACK, 0, Z_STACK), 90, 0.9, (-0.6, rnd.uniform(-0.3, 0.3), 0), 2.6, f"idle_puff{k}")
    # 每轉 4 口：θ 跨過 π/2 的倍數
    q = math.pi / 2
    last = math.floor(theta(F_GO) / q)
    chuffs = []
    for f in range(F_GO + 1, T["end"] + 1):
        n = math.floor(theta(f) / q)
        if n != last:
            chuffs.append(f); last = n
    chuffs = [F_GO + 3] + [c for c in chuffs if c > F_GO + 12]   # 起步第一口：汽門一開就排
    for k, fc in enumerate(chuffs):
        v = XS[fc] - XS[fc - 1]
        big = 1.0 + 0.6 * min(1, (fc - F_GO) / 260)
        life = int(150 + 30 * min(1, (fc - F_GO) / 260))
        puff(fc, (XS[fc] + X_STACK, rnd.uniform(-0.05, 0.05), Z_STACK + 0.05), life, 1.45 * big,
             (-0.9 - rnd.uniform(0, 0.8), rnd.uniform(-0.6, 0.6), 0), 6.0 + rnd.uniform(0, 1.5), f"chuff{k}")
        if k < 10:   # 剛起步：排水閥在汽缸兩側噴白汽
            s = -1 if k % 2 == 0 else 1
            puff(fc, (XS[fc] + 5.05, s * 1.25, ZC - 0.15), 46, 0.55, (0.3, s * 1.6, 0), 0.5, f"cock{k}")
    STATS["chuffs"] = len(chuffs)
    CHUFFS.extend(chuffs)


CHUFFS = []

# ---------- 建場景 ----------
build_track()
build_frame()
build_boiler()
build_gear()
build_details()
build_station()
build_steam()

# ---------- 逐格運動：列車、輪子、連桿 ----------
PREF.keyframe_new_interpolation_type = "LINEAR"
kf = sorted(set([1] + list(range(F_ROLL0 - 1, F_ROLL1 + 2)) + list(range(F_GO - 1, T["end"] + 1))))
for f in kf:
    root.location = (XS[f], 0, 0); root.keyframe_insert("location", index=0, frame=f)
    th = theta(f)
    for kind, ob, arg in KIN:
        if kind == "wheel":
            ob.rotation_euler = (0, XS[f] / arg, 0); ob.keyframe_insert("rotation_euler", index=1, frame=f)
        else:
            pz = rod_pose(f, arg)
            if kind == "cpl":
                ob.location = pz["cpl"]; ob.keyframe_insert("location", frame=f)
            elif kind == "main":
                ob.location = pz["main"]; ob.keyframe_insert("location", frame=f)
                ob.rotation_euler = (0, pz["main_ry"], 0); ob.keyframe_insert("rotation_euler", index=1, frame=f)
            elif kind == "xh":
                ob.location = pz["xh"]; ob.keyframe_insert("location", frame=f)
set_linear(root)
for _k, _ob, _a in KIN:
    set_linear(_ob, {"location", "rotation_euler"})
cue(F_GO, "train starts: first chuff, cylinder-cock hiss for ~2 s, then chuffs every stroke")

# 檢查運動學：主連桿長度恆定、聯結桿水平
err = 0.0
for f in range(F_GO, T["end"] + 1, 7):
    for s in (-1, 1):
        pz = rod_pose(f, s)
        err = max(err, abs((pz["xh"] - pz["main"]).length - LMAIN))
STATS["rod_length_error_m"] = round(err, 6)

# ---------- 燈光、天空 ----------
world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
mr = WN.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.0; mr.inputs["From Max"].default_value = 0.55
WL.new(sp.outputs["Z"], mr.inputs["Value"])
ramp = WN.new("ShaderNodeValToRGB"); e = ramp.color_ramp.elements
e[0].color = (*hexc("#d3e6f5"), 1); e[1].color = (*hexc("#3f86d8"), 1)
WL.new(mr.outputs["Result"], ramp.inputs["Fac"]); WL.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.0

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(3); sun.data.energy = 4.2; sun.data.color = (1.0, 0.96, 0.9)
sun.rotation_euler = Vector((-0.45, 0.55, -0.7)).to_track_quat("-Z", "Y").to_euler()
fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", "SUN")); sc.collection.objects.link(fill)
fill.data.energy = 0.8; fill.data.color = (0.75, 0.85, 1.0)
try:
    fill.data.use_shadow = False
except Exception:
    pass
fill.rotation_euler = Vector((0.5, -0.6, -0.5)).to_track_quat("-Z", "Y").to_euler()

# ---------- 相機（相對列車位置，Hermite 平滑） ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 24)
cam.data.clip_start = 0.05; cam.data.clip_end = 800
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
sc.camera = cam
SHOTS = [
    (1, (7.0, -8.0, 5.0), (0.8, 0, 0.7)),
    (140, (6.2, -6.8, 3.6), (1.5, 0, 1.1)),
    (165, (7.2, -6.4, 3.8), (2.0, 0, 2.0)),
    (290, (4.2, -7.0, 3.3), (0.0, 0, 2.0)),
    (310, (4.6, -6.0, 1.6), (1.9, 0, 1.25)),
    (395, (3.2, -5.7, 1.4), (1.3, 0, 1.25)),
    (446, (2.6, -5.5, 1.4), (1.0, 0, 1.25)),
    (468, (7.5, -5.2, 4.6), (2.6, 0, 3.2)),
    (585, (-4.5, -6.4, 4.2), (-1.8, 0, 2.5)),
    (612, (10, -6.5, 3.0), (3.5, 0, 2.3)),
    (722, (-1.5, -8.0, 2.8), (-4.5, 0, 2.1)),
    (752, (13, -15, 7.5), (0, 4, 2.4)),
    (865, (8, -8.5, 2.2), (1.5, 1, 2.3)),
    (895, (4.4, -6.8, 1.3), (1.7, 0, 1.6)),
    (1040, (2.6, -6.5, 1.25), (1.3, 0, 1.65)),
    (1080, (6.5, -5.6, 1.0), (3.2, 0, 2.3)),
    (1165, (11.6, -3.8, 1.0), (4.8, 0, 2.5)),
    (1260, (10.3, -3.4, 0.92), (4.4, 0, 2.75)),
]
SHOTS = P.get("shots", SHOTS)


def herm(f):
    ks = SHOTS
    if f <= ks[0][0]:
        return Vector(ks[0][1]), Vector(ks[0][2])
    if f >= ks[-1][0]:
        return Vector(ks[-1][1]), Vector(ks[-1][2])
    i = max(j for j in range(len(ks)) if ks[j][0] <= f)
    out = []
    for c in (1, 2):
        p0, p1 = Vector(ks[i][c]), Vector(ks[i + 1][c])
        t0, t1 = ks[i][0], ks[i + 1][0]
        def tan(j):
            if j <= 0 or j >= len(ks) - 1:
                return Vector((0, 0, 0))
            return (Vector(ks[j + 1][c]) - Vector(ks[j - 1][c])) / (ks[j + 1][0] - ks[j - 1][0]) * 0.8
        m0, m1 = tan(i) * (t1 - t0), tan(i + 1) * (t1 - t0)
        t = (f - t0) / (t1 - t0)
        h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
        out.append(h00 * p0 + h10 * m0 + h01 * p1 + h11 * m1)
    return out[0], out[1]


PREF.keyframe_new_interpolation_type = "LINEAR"
for f in range(1, T["end"] + 1):
    c, t_ = herm(f)
    off = Vector((XS[f], 0, 0))
    cam.location = c + off; cam.keyframe_insert("location", frame=f)
    tgt.location = t_ + off; tgt.keyframe_insert("location", frame=f)

set_linear(cam); set_linear(tgt)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
                  ("shadow_resolution_scale", 1.0), ("use_shadow_jitter_viewport", False)):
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.2), ("Strength", 0.3), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

for c_ in sorted(CUES):
    print("CUE", c_)
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "cues": sorted(CUES), "chuffs": CHUFFS,
           "x_end": XS[T["end"]], "f_go": F_GO, "roll": [F_ROLL0, F_ROLL1]},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "steam_train.blend"))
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
        print("RENDERTIME", fr, round(time.time() - t0, 2))
print("DONE")
