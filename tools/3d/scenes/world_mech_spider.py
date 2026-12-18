"""機械蜘蛛：全程式生成、一層一層長出來，最後通電、走路、抬起前腳（逐層搭建短片用，動畫片型）。
做法沿用 world_cat_street.py（mat() 黏土→材質掃過、pop() 彈出、bmesh 合併零件、EEVEE + AgX + Bloom、逐格渲 f%04d.png）。
動畫：8 隻腳 × 3 節（基節／股節／脛節），每格用 Python 算解析式兩節 IK 後打關鍵格；
步態＝交替四足（tetrapod：R1 L2 R3 L4 一組、L1 R2 L3 R4 一組），著地的腳在世界座標固定不滑。
層：1 Core → 2 Legs → 3 Mechanics → 4 Armor → 5 Materials → 6 Power On → 7 Walk → 8 Final
用法：Blender -b --factory-startup -noaudio -P world_mech_spider.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct step resume save_blend raytrace check
"""
import bpy, bmesh, math, random, json, sys, os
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

T = {"core": 1, "legs": 150, "mech": 300, "armor": 450, "mat": 600, "power": 780, "walk": 870, "final": 1060, "end": 1260}
T.update(P.get("timeline", {}))
STATS = {}
CUE = []          # 音效提示 (格, 描述)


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


def sstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# ---------- 全域控制值 ----------
def value_group(name):
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
    v = ng.nodes.new("ShaderNodeValue")
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(v.outputs[0], out.inputs[0])
    return ng, v


G_WIPE, V_WIPE = value_group("WIPE_R")    # 材質從蜘蛛核心往外擴散：離 (0,0,1) 距離 < 值 的地方換成真材質
G_EYE, V_EYE = value_group("EYE")         # 蜘蛛的眼睛、狀態燈：0 關 → 1 開 → 3.5 爆亮
G_HALL, V_HALL = value_group("HALL")      # 機庫日光燈：1 亮；通電瞬間跳電歸零，再一盞一盞亮回來


def key_value(v, pairs):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


TP = T["power"]
key_value(V_WIPE, [(1, -1.0), (T["mat"], -1.0), (T["mat"] + 75, 2.7), (TP - 20, 34.0)])
EYE_KEYS = [(1, 0.0), (TP + 6, 0.0), (TP + 8, 0.7), (TP + 10, 0.05), (TP + 13, 0.9), (TP + 15, 0.2), (TP + 19, 1.0),
            (T["final"] + 140, 1.0), (T["final"] + 148, 3.8), (T["final"] + 165, 2.6), (T["end"], 2.9)]
key_value(V_EYE, EYE_KEYS)
key_value(V_HALL, [(1, 1.0), (TP, 1.0), (TP + 2, 0.0), (TP + 22, 0.0), (TP + 62, 1.0)])
CUE += [(TP + 2, "power cut: all hangar lights die (clunk)"), (TP + 8, "eyes flicker on (electric buzz)"),
        (TP + 19, "eyes lock on (power-up whine)"), (TP + 22, "hangar tubes start clacking back on one by one until ~" + str(TP + 62))]

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def mat(name, col, rough=0.5, metal=0.0, emis=None, ek=0.0, tex=None, gate="eye", rand_on=False, coat=0.0):
    """真材質＋黏土材質混合（WIPE_R 決定）；發光強度乘 EYE 或 HALL 值（rand_on：每個物件隨機門檻，一盞一盞亮）。"""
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
        except Exception:
            pass
    col_sock = real.inputs["Base Color"]
    if tex == "concrete":
        tc = N.new("ShaderNodeTexCoord")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.9; nz.inputs["Detail"].default_value = 10
        nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 22; nz2.inputs["Detail"].default_value = 6
        L.new(tc.outputs["Object"], nz.inputs["Vector"]); L.new(tc.outputs["Object"], nz2.inputs["Vector"])
        vo = N.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"; vo.inputs["Scale"].default_value = 0.42
        try:
            vo.inputs["Detail"].default_value = 2.0; vo.inputs["Randomness"].default_value = 1.0
        except Exception:
            pass
        # 裂縫：先用雜訊扭曲座標再算 Voronoi 邊線
        warp = N.new("ShaderNodeVectorMath"); warp.operation = "ADD"
        sc_ = N.new("ShaderNodeVectorMath"); sc_.operation = "SCALE"; sc_.inputs["Scale"].default_value = 0.35
        L.new(nz.outputs["Color"], sc_.inputs[0]); L.new(tc.outputs["Object"], warp.inputs[0]); L.new(sc_.outputs[0], warp.inputs[1])
        L.new(warp.outputs[0], vo.inputs["Vector"])
        crk = N.new("ShaderNodeMapRange"); crk.inputs["From Min"].default_value = 0.0; crk.inputs["From Max"].default_value = 0.006
        crk.inputs["To Min"].default_value = 0.0; crk.inputs["To Max"].default_value = 1.0
        L.new(vo.outputs["Distance"], crk.inputs["Value"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.78 for c in col], 1)
        e[1].position, e[1].color = 0.72, (*[min(1, c * 1.12) for c in col], 1)
        mixn = N.new("ShaderNodeMath"); mixn.operation = "MULTIPLY"
        L.new(nz.outputs["Fac"], mixn.inputs[0]); L.new(nz2.outputs["Fac"], mixn.inputs[1])
        add = N.new("ShaderNodeMath"); add.operation = "MULTIPLY_ADD"; add.inputs[1].default_value = 0.6
        L.new(nz2.outputs["Fac"], add.inputs[0]); L.new(nz.outputs["Fac"], add.inputs[2])
        cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.inputs[1].default_value = 0.62
        L.new(add.outputs[0], cl.inputs[0]); L.new(cl.outputs[0], cr.inputs["Fac"])
        dark = N.new("ShaderNodeMix"); dark.data_type = "RGBA"; dark.blend_type = "MULTIPLY"
        L.new(crk.outputs["Result"], dark.inputs["Factor"])  # 0 在裂縫上
        inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
        L.new(crk.outputs["Result"], inv.inputs[1]); L.new(inv.outputs[0], dark.inputs["Factor"])
        L.new(cr.outputs["Color"], dark.inputs["A"]); dark.inputs["B"].default_value = (0.5, 0.5, 0.52, 1)
        L.new(dark.outputs["Result"], col_sock)
        rr = N.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = 0.3; rr.inputs["To Max"].default_value = 0.85
        L.new(nz.outputs["Fac"], rr.inputs["Value"]); rr.inputs["From Min"].default_value = 0.35; rr.inputs["From Max"].default_value = 0.65
        L.new(rr.outputs["Result"], real.inputs["Roughness"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.18
        L.new(nz2.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "corr":   # 浪板：沿 X/Y 的波紋凹凸
        tc = N.new("ShaderNodeTexCoord")
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 9.0
        try:
            wv.bands_direction = "Z"   # 直條
        except Exception:
            pass
        wv.wave_profile = "SIN"
        L.new(tc.outputs["Generated"], wv.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.55
        L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3; nz.inputs["Detail"].default_value = 6
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.35, (*[c * 0.7 for c in col], 1)
        e[1].position, e[1].color = 0.7, (*col, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
    elif tex == "metal":  # 金屬：粗糙度帶雜訊刮痕
        tc = N.new("ShaderNodeTexCoord")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 14; nz.inputs["Detail"].default_value = 8
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        rr = N.new("ShaderNodeMapRange"); rr.inputs["From Min"].default_value = 0.3; rr.inputs["From Max"].default_value = 0.7
        rr.inputs["To Min"].default_value = rough * 0.6; rr.inputs["To Max"].default_value = rough * 1.5
        L.new(nz.outputs["Fac"], rr.inputs["Value"]); L.new(rr.outputs["Result"], real.inputs["Roughness"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.78 for c in col], 1)
        e[1].position, e[1].color = 0.75, (*[min(1, c * 1.15) for c in col], 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
    elif tex == "wood":
        tc = N.new("ShaderNodeTexCoord")
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "RINGS"; wv.inputs["Scale"].default_value = 3.5
        wv.inputs["Distortion"].default_value = 6; wv.inputs["Detail"].default_value = 3
        L.new(tc.outputs["Object"], wv.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.2, (*[c * 0.65 for c in col], 1)
        e[1].position, e[1].color = 0.8, (*col, 1)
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
        if gate is None:
            real.inputs["Emission Strength"].default_value = ek
        else:
            g = gnode(nt, G_EYE if gate == "eye" else G_HALL)
            if rand_on:
                oi = N.new("ShaderNodeObjectInfo")
                sub = N.new("ShaderNodeMath"); sub.operation = "SUBTRACT"
                mul0 = N.new("ShaderNodeMath"); mul0.operation = "MULTIPLY"; mul0.inputs[1].default_value = 0.85
                L.new(oi.outputs["Random"], mul0.inputs[0])
                L.new(g.outputs[0], sub.inputs[0]); L.new(mul0.outputs[0], sub.inputs[1])
                sat = N.new("ShaderNodeMath"); sat.operation = "MULTIPLY"; sat.use_clamp = True; sat.inputs[1].default_value = 10.0
                L.new(sub.outputs[0], sat.inputs[0]); on = sat.outputs[0]
            else:
                on = g.outputs[0]
            k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = ek
            L.new(on, k.inputs[0]); L.new(k.outputs[0], real.inputs["Emission Strength"])
    # 黏土＋擴散掃過
    clay = N.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); clay.inputs["Roughness"].default_value = 0.8
    geo = N.new("ShaderNodeNewGeometry")
    dist = N.new("ShaderNodeVectorMath"); dist.operation = "DISTANCE"; dist.inputs[1].default_value = (0, 0, 1.0)
    L.new(geo.outputs["Position"], dist.inputs[0])
    wipe = gnode(nt, G_WIPE)
    mr = N.new("ShaderNodeMath"); mr.operation = "SUBTRACT"
    L.new(wipe.outputs[0], mr.inputs[0]); L.new(dist.outputs["Value"], mr.inputs[1])
    cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.use_clamp = True; cl.inputs[1].default_value = 6.0
    L.new(mr.outputs[0], cl.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(cl.outputs[0], mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


# ---------- 材質 ----------
GUN = mat("gunmetal", hexc("#9aa1a8"), rough=0.34, metal=0.9, tex="metal")
GUND = mat("gunmetal_dark", hexc("#4a5057"), rough=0.36, metal=1.0, tex="metal")
BRASS = mat("brass", hexc("#c9a04a"), rough=0.26, metal=1.0, tex="metal")
COPPER = mat("copper", hexc("#b8693f"), rough=0.3, metal=1.0, tex="metal")
CHROME = mat("chrome", hexc("#d9dbe0"), rough=0.1, metal=1.0)
RUBBER = mat("rubber", hexc("#111214"), rough=0.75)
BLACKM = mat("black_mech", hexc("#141518"), rough=0.35, metal=0.85)
CABLE = mat("cable", hexc("#0d0d0f"), rough=0.45)
CABLE_O = mat("cable_orange", hexc("#c2521d"), rough=0.5)
LENS = mat("eye_lens", hexc("#3a1404"), rough=0.1, emis=hexc("#ff6a10"), ek=28.0, gate="eye", coat=1.0)
STATUS_O = mat("status_orange", hexc("#2a0d02"), rough=0.3, emis=hexc("#ff7a1a"), ek=16.0, gate="eye")
STATUS_G = mat("status_green", hexc("#02200a"), rough=0.3, emis=hexc("#3dff6a"), ek=10.0, gate="eye")


# ---------- 幾何：多材質 bmesh 建構器 ----------
class MB:
    def __init__(s, material=None):
        s.bm = bmesh.new(); s.mats = []; s.cur = 0
        if material is not None:
            s.m(material)

    def m(s, material):
        if material not in s.mats:
            s.mats.append(material)
        s.cur = s.mats.index(material)
        return s

    def _tag(s, vs):
        for v in vs:
            for f in v.link_faces:
                f.material_index = s.cur

    def box(s, c, sz, bev=0.0, rz=0.0, rx=0.0, ry=0.0, seg=2):
        bm = s.bm
        vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
        if rx or ry or rz:
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler((rx, ry, rz), "XYZ").to_matrix(), verts=vs)
        bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
        s._tag(vs)
        if bev > 0:
            edges = list({e for v in vs for e in v.link_edges})
            bmesh.ops.bevel(bm, geom=vs + edges, offset=bev, offset_type="OFFSET", segments=seg, profile=0.5,
                            affect="EDGES", clamp_overlap=True)
        return s

    def cyl(s, c, r1, r2, h, seg=16, axis="Z", rot=None):
        bm = s.bm
        vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)["verts"]
        if axis == "X":
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
        elif axis == "Y":
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
        if rot is not None:
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=rot, verts=vs)
        bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
        s._tag(vs)
        return s

    def tube(s, a, b, r, seg=10, r2=None):
        a, b = Vector(a), Vector(b); d = b - a
        if d.length < 1e-6:
            return s
        bm = s.bm
        vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=d.length)["verts"]
        q = d.to_track_quat("Z", "Y")
        bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=vs)
        bmesh.ops.translate(bm, vec=(a + b) / 2, verts=vs)
        s._tag(vs)
        return s

    def ico(s, c, r, sub=2, sz=(1, 1, 1)):
        vs = bmesh.ops.create_icosphere(s.bm, subdivisions=sub, radius=r)["verts"]
        bmesh.ops.scale(s.bm, vec=Vector(sz), verts=vs)
        bmesh.ops.translate(s.bm, vec=Vector(c), verts=vs)
        s._tag(vs)
        return s

    def torus(s, c, R, r, axis="Z", seg=20, rseg=8):
        bm = s.bm; vs = []; ring = []
        for i in range(seg):
            a = 2 * math.pi * i / seg; row = []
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
        s._tag(vs)
        return s

    def gear(s, c, r, th, n, axis="Y"):
        """齒輪：圓盤＋n 顆齒＋輪轂。"""
        s.cyl(c, r, r, th, seg=max(16, n * 2), axis=axis)
        for i in range(n):
            a = 2 * math.pi * i / n
            if axis == "Y":
                p = Vector((math.cos(a) * (r + 0.012), 0, math.sin(a) * (r + 0.012)))
                s.box(Vector(c) + p, (0.024, th, 0.024), ry=-a)
            elif axis == "X":
                p = Vector((0, math.cos(a) * (r + 0.012), math.sin(a) * (r + 0.012)))
                s.box(Vector(c) + p, (th, 0.024, 0.024), rx=a)
            else:
                p = Vector((math.cos(a) * (r + 0.012), math.sin(a) * (r + 0.012), 0))
                s.box(Vector(c) + p, (0.024, 0.024, th), rz=a)
        return s

    def bolt(s, c, r=0.012, h=0.012, axis="Z"):
        return s.cyl(c, r, r, h, seg=6, axis=axis)

    def obj(s, name, origin=None, parent=None, smooth=False, coll_=None):
        me = bpy.data.meshes.new(name)
        s.bm.to_mesh(me); s.bm.free()
        if origin is not None:
            me.transform(Matrix.Translation(-Vector(origin)))
        ob = bpy.data.objects.new(name, me)
        for mm in s.mats:
            me.materials.append(mm)
        if smooth:
            for p in me.polygons:
                p.use_smooth = True
            try:
                me.set_sharp_from_angle(angle=math.radians(40))
            except Exception:
                pass
        (coll_ or C_WORLD).objects.link(ob)
        if parent is not None:
            ob.parent = parent
        if origin is not None:
            ob.location = origin
        stat("objects")
        stat("faces", len(me.polygons))
        return ob


def empty(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    C_WORLD.objects.link(e)
    if parent is not None:
        e.parent = parent
    e.location = loc
    e.empty_display_size = 0.1
    return e


# ---------- 長出來的動畫 ----------
POPS = []


def pop(ob, f, kind="grow"):
    f = int(f)
    POPS.append((ob, f, kind))
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 2.6), (9, 0.0), (13, 0.12), (17, 0.0)):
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


def wire(name, pts, r, material, f_start, f_len=20, parent=None):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = r; cu.bevel_resolution = 2
    sp = cu.splines.new("BEZIER"); sp.bezier_points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        bp = sp.bezier_points[i]; bp.co = p; bp.handle_left_type = bp.handle_right_type = "AUTO"
    cu.resolution_u = 8
    try:
        cu.bevel_factor_mapping_end = "SPLINE"
    except Exception:
        pass
    ob = bpy.data.objects.new(name, cu); C_WORLD.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    ob.data.materials.append(material)
    cu.bevel_factor_end = 0.0; cu.keyframe_insert("bevel_factor_end", frame=f_start)
    cu.bevel_factor_end = 1.0; cu.keyframe_insert("bevel_factor_end", frame=f_start + f_len)
    stat("cables")
    return ob


# =====================================================================
#                              機庫
# =====================================================================
HX, HY0, HY1, HH = 13.0, -17.0, 18.0, 9.0      # 半寬、前後牆 y、高
TUBES = []      # 日光燈位置


def build_hangar():
    TC_ = T["core"]
    floor_m = mat("concrete", hexc("#575a5e"), rough=0.5, tex="concrete")
    mb = MB(floor_m).box((0, (HY0 + HY1) / 2, -0.5), (2 * HX, HY1 - HY0, 1.0))
    pop(mb.obj("floor"), TC_, "rise")
    # 地坪伸縮縫（每 4 公尺）＋黃色安全線
    mb = MB(mat("joint", hexc("#2a2b2d"), rough=0.8))
    for i in range(-3, 4):
        mb.box((i * 4.0 + 2.0, (HY0 + HY1) / 2, 0.0005), (0.025, HY1 - HY0, 0.002))
    for j in range(-4, 5):
        mb.box((0, j * 4.0 + 2.0, 0.0005), (2 * HX, 0.025, 0.002))
    pop(mb.obj("floor_joints"), T["legs"] + 70)
    mb = MB(mat("safety_yellow", hexc("#d9a21a"), rough=0.55))
    for x in (-5.2, 5.2):
        mb.box((x, -1.0, 0.0012), (0.12, 26, 0.002))
    for y in (-6.5, 6.5):                         # 轉台區的框線
        mb.box((0, y, 0.0012), (10.4, 0.12, 0.002))
    pop(mb.obj("safety_lines"), T["legs"] + 80)
    # 牆：下段混凝土、中段橘色帶、上段浪板
    low_m = mat("wall_low", hexc("#3c4044"), rough=0.7, tex="concrete")
    corr_m = mat("wall_corr", hexc("#5a636c"), rough=0.5, metal=0.5, tex="corr")
    stripe_m = mat("stripe", hexc("#b5531f"), rough=0.5)
    walls = []
    for nm, c, sz in (("wall_back", (0, HY1, HH / 2), (2 * HX, 0.3, HH)), ("wall_front", (0, HY0, HH / 2), (2 * HX, 0.3, HH)),
                      ("wall_L", (-HX, (HY0 + HY1) / 2, HH / 2), (0.3, HY1 - HY0, HH)), ("wall_R", (HX, (HY0 + HY1) / 2, HH / 2), (0.3, HY1 - HY0, HH))):
        mb = MB(corr_m).box((c[0], c[1], HH / 2 + 0.75), (sz[0], sz[1], HH - 1.5))
        mb.m(low_m).box((c[0], c[1], 0.75), (sz[0] + 0.06, sz[1] + 0.06, 1.5))
        mb.m(stripe_m).box((c[0], c[1], 3.2), (sz[0] + 0.08, sz[1] + 0.08, 0.16))
        walls.append(mb.obj(nm, origin=(c[0], c[1], 0)))
    for i, w in enumerate(walls):
        pop(w, TC_ + 8 + i * 6, "rise")
    # 屋頂板
    mb = MB(mat("roof", hexc("#2b2f33"), rough=0.7, metal=0.4, tex="corr")).box((0, (HY0 + HY1) / 2, HH + 0.1), (2 * HX, HY1 - HY0, 0.2))
    pop(mb.obj("roof", origin=(0, 0, HH)), TC_ + 40, "rise")
    # 鋼柱（H 型鋼）沿側牆
    beam_m = mat("steel_beam", hexc("#2e3338"), rough=0.45, metal=0.7, tex="metal")
    cols = []
    for s in (-1, 1):
        for y in range(-14, 17, 5):
            x = s * (HX - 0.35)
            mb = MB(beam_m)
            mb.box((x, y, HH / 2), (0.36, 0.06, HH)).box((x - 0.15, y, HH / 2), (0.03, 0.34, HH)).box((x + 0.15, y, HH / 2), (0.03, 0.34, HH))
            mb.box((x, y, 0.12), (0.6, 0.6, 0.24), bev=0.03)                      # 柱腳
            for z in (0.4, 0.4 + 0.1):
                mb.m(BRASS)
            mb.m(beam_m)
            cols.append(mb.obj(f"col{len(cols)}", origin=(x, y, 0)))
    for i, o in enumerate(cols):
        pop(o, TC_ + 50 + i * 4, "rise")
    # 後牆鋼柱
    for x in (-9, -4.5, 0, 4.5, 9):
        mb = MB(beam_m)
        mb.box((x, HY1 - 0.35, HH / 2), (0.06, 0.36, HH)).box((x, HY1 - 0.2, HH / 2), (0.34, 0.03, HH)).box((x, HY1 - 0.5, HH / 2), (0.34, 0.03, HH))
        pop(mb.obj(f"colb{x}", origin=(x, HY1, 0)), TC_ + 90 + int(x * 2 + 20), "rise")
    # 屋架（Mechanics 層一起長）：下弦、上弦、斜撐、縱向檁條
    trusses = []
    for k, y in enumerate(range(-14, 17, 5)):
        mb = MB(beam_m)
        mb.box((0, y, HH - 1.6), (2 * HX - 0.8, 0.16, 0.16))
        n = 16
        pts = []
        for i in range(n + 1):
            x = -HX + 0.4 + i * (2 * HX - 0.8) / n
            ztop = HH - 0.2
            pts.append((x, ztop))
            mb.box((x, y, (HH - 1.6 + ztop) / 2), (0.08, 0.1, ztop - HH + 1.6))
        for i in range(n):
            x0, z0 = pts[i][0], HH - 1.6; x1, z1 = pts[i + 1][0], pts[i + 1][1]
            if i % 2:
                x0, x1 = x1, x0
            mb.tube((x0, y, z0), (x1, y, z1), 0.035, seg=6)
        mb.box((0, y, HH - 0.25), (2 * HX - 0.8, 0.16, 0.12))
        trusses.append(mb.obj(f"truss{k}", origin=(0, y, HH - 1)))
    for i, o in enumerate(trusses):
        pop(o, T["mech"] + 20 + i * 12)
    mb = MB(beam_m)
    for x in range(-12, 13, 3):
        mb.box((x, (HY0 + HY1) / 2, HH - 0.12), (0.1, HY1 - HY0, 0.14))
    pop(mb.obj("purlins", origin=(0, 0, HH)), T["mech"] + 110, "rise")
    # 日光燈具（吊掛）：燈罩＋發光燈管＋吊鍊
    tube_m = mat("tube", hexc("#e8eef8"), rough=0.3, emis=hexc("#f2f6ff"), ek=14.0, gate="hall", rand_on=True)
    house_m = mat("lamp_house", hexc("#2b2d30"), rough=0.4, metal=0.8)
    k = 0
    for y in (-11, -5.5, 0, 5.5, 11):
        for x in (-6.5, 0, 6.5):
            z = HH - 2.6
            mb = MB(house_m).box((x, y, z + 0.08), (2.6, 0.32, 0.12), bev=0.02)
            mb.m(CABLE).tube((x - 1.0, y, z + 0.1), (x - 1.0, y, HH - 1.6), 0.008, seg=5).tube((x + 1.0, y, z + 0.1), (x + 1.0, y, HH - 1.6), 0.008, seg=5)
            hs = mb.obj(f"lamph{k}", origin=(x, y, z))
            mb = MB(tube_m).cyl((x, y - 0.07, z - 0.01), 0.035, 0.035, 2.4, seg=10, axis="X").cyl((x, y + 0.07, z - 0.01), 0.035, 0.035, 2.4, seg=10, axis="X")
            tb = mb.obj(f"tube{k}", origin=(x, y, z))
            pop(hs, T["armor"] + 6 + k * 2, "drop"); pop(tb, T["armor"] + 10 + k * 2)
            TUBES.append((x, y, z))
            k += 1
    # 鐵捲門＋高窗（右後方透進日光，像目標圖右上）
    door_m = mat("door", hexc("#4b535b"), rough=0.5, metal=0.6, tex="metal")
    mb = MB(door_m)
    for i in range(30):
        mb.box((HX - 0.18, 8.0, 0.1 + i * 0.16), (0.06, 5.0, 0.14), bev=0.01)
    mb.m(mat("door_frame", hexc("#b5531f"), rough=0.5)).box((HX - 0.2, 5.4, 2.5), (0.2, 0.2, 5.0)).box((HX - 0.2, 10.6, 2.5), (0.2, 0.2, 5.0)).box((HX - 0.2, 8.0, 5.0), (0.2, 5.4, 0.25))
    pop(mb.obj("roller_door", origin=(HX, 8, 0)), T["armor"] + 30, "rise")
    win_m = mat("daylight", hexc("#cfe0ff"), rough=0.1, emis=hexc("#dfeaff"), ek=7.0, gate=None)
    frm_m = mat("win_frame", hexc("#1c1f22"), rough=0.5, metal=0.6)
    mb = MB(win_m).box((HX - 0.16, 8.0, 6.6), (0.04, 5.0, 1.8))
    mb2 = MB(frm_m)
    for i in range(6):
        mb2.box((HX - 0.2, 5.5 + i * 1.0, 6.6), (0.08, 0.08, 1.9))
    for z in (5.7, 6.6, 7.5):
        mb2.box((HX - 0.2, 8.0, z), (0.08, 5.1, 0.08))
    pop(mb.obj("window", origin=(HX, 8, 6.6)), T["armor"] + 36); pop(mb2.obj("window_frame", origin=(HX, 8, 6.6)), T["armor"] + 38)
    mb = MB(win_m).box((-6.0, HY1 - 0.16, 6.8), (6.0, 0.04, 1.4))
    mb2 = MB(frm_m)
    for i in range(7):
        mb2.box((-9.0 + i * 1.0, HY1 - 0.2, 6.8), (0.08, 0.08, 1.5))
    mb2.box((-6.0, HY1 - 0.2, 6.8), (6.1, 0.08, 0.08))
    pop(mb.obj("window_b", origin=(-6, HY1, 6.8)), T["armor"] + 40); pop(mb2.obj("window_b_frame", origin=(-6, HY1, 6.8)), T["armor"] + 42)
    # 牆上的配電箱、紅色警示燈、滅火器
    mb = MB(mat("panel_box", hexc("#6f7a80"), rough=0.5, metal=0.5)).box((-HX + 0.3, 6.0, 1.9), (0.3, 1.0, 1.3), bev=0.03)
    mb.m(mat("red", hexc("#a3201a"), rough=0.4)).cyl((-HX + 0.3, 3.8, 1.6), 0.12, 0.12, 0.6, seg=14).cyl((-HX + 0.5, 8.0, 4.0), 0.25, 0.25, 0.1, seg=20, axis="X")
    pop(mb.obj("wall_bits", origin=(-HX, 6, 1.5)), T["armor"] + 50)


def build_props():
    wood = mat("crate_wood", hexc("#9a7448"), rough=0.75, tex="wood")
    drum_m = mat("drum", [hexc("#2a4f7a"), hexc("#8a1f1a"), hexc("#3d4a35"), hexc("#b5531f")], rough=0.45, metal=0.5, tex="rand")
    items = []
    spots = [(-8.5, 9.5), (-9.6, 10.6), (-8.0, 12.0), (9.5, -3.0), (10.3, -4.2), (-10.5, -6.0), (-9.4, -7.4), (8.8, 13.0)]
    for i, (x, y) in enumerate(spots):
        mb = MB(wood)
        w = random.uniform(0.9, 1.3)
        mb.box((x, y, w / 2), (w, w, w), bev=0.02)
        for zz in (0.18, w - 0.18):
            mb.box((x, y, zz), (w + 0.04, w + 0.04, 0.1), bev=0.01)
        if i % 3 == 0:
            mb.box((x + 0.1, y - 0.05, w + 0.35), (0.7, 0.7, 0.7), bev=0.02, rz=0.3)
        items.append(mb.obj(f"crate{i}", origin=(x, y, 0)))
    for i, (x, y) in enumerate(((-10.6, 1.5), (-10.0, 2.4), (-10.8, 3.2), (10.4, 1.2), (10.9, 2.3), (9.8, 15.5))):
        mb = MB(drum_m).cyl((x, y, 0.45), 0.3, 0.3, 0.9, seg=20)
        mb.m(GUND).torus((x, y, 0.3), 0.3, 0.018, seg=20, rseg=6).torus((x, y, 0.62), 0.3, 0.018, seg=20, rseg=6)
        items.append(mb.obj(f"drum{i}", origin=(x, y, 0)))
    # 工作台＋工具推車
    mb = MB(GUND).box((7.5, 14.6, 0.9), (2.4, 0.9, 0.08), bev=0.01)
    for dx in (-1.1, 1.1):
        for dy in (-0.38, 0.38):
            mb.box((7.5 + dx, 14.6 + dy, 0.45), (0.06, 0.06, 0.9))
    mb.m(mat("toolred", hexc("#9c1d18"), rough=0.35, metal=0.4)).box((6.8, 14.6, 1.1), (0.6, 0.4, 0.3), bev=0.02)
    items.append(mb.obj("bench", origin=(7.5, 14.6, 0)))
    items.sort(key=lambda o: o.location.length)
    for i, o in enumerate(items):
        pop(o, window(T["armor"] + 60, T["mat"] - 20, i, len(items)), "drop")
    stat("props", len(items))


# =====================================================================
#                              蜘蛛
# =====================================================================
L0, L1, L2 = 0.22, 0.85, 1.15          # 基節、股節、脛節長度
FOOT_R = 0.04                           # 腳尖球半徑（著地時球心高度）
BODY_Z, Z_STAND = 0.70, 1.15            # 站立身高、在轉台上的身高
R_STAND = 1.30                          # 中立站姿：腳尖離髖關節的水平距離
R_FOLD, Z_FOLD = 0.95, -0.42            # 收腿姿勢（相對髖關節）
ATT_Y = [-0.33, -0.11, 0.11, 0.33]
ANG = [-55, -20, 20, 55]                # 腳張開角度（從 +X 往 +Y，負＝往前；前方是 -Y）
TC, SW = 24, 0.45                       # 步態週期（格）、擺盪占比
V_MAX = 0.032                           # 巡航速度（公尺／格）

root = empty("spider_root")
LEGS = []


def build_body():
    tc, tm, ta = T["core"], T["mech"], T["armor"]
    # ---- Core：胸甲、腹部、頸、8 個髖座 ----
    mb = MB(GUN).box((0, 0, 0), (0.8, 0.88, 0.3), bev=0.06, seg=3)
    thorax = mb.obj("thorax", parent=root)
    mb = MB(GUND).box((0, 0.8, 0.1), (0.72, 0.74, 0.44), bev=0.12, rx=0.12, seg=3)
    abdomen = mb.obj("abdomen", origin=(0, 0.5, 0), parent=root)
    mb = MB(GUND)
    for s in (-1, 1):
        for y in ATT_Y:
            mb.cyl((s * 0.39, y, -0.02), 0.1, 0.1, 0.1, seg=20, axis="X")
    sockets = mb.obj("hip_sockets", parent=root)
    pop(thorax, tc + 24); pop(abdomen, tc + 34); pop(sockets, tc + 44)
    # ---- Mechanics：腹下齒輪組、液壓、管線、螺栓 ----
    mb = MB(BLACKM)
    mb.box((0, 0.05, -0.2), (0.5, 0.6, 0.12), bev=0.02)
    mb.m(BRASS).gear((0.12, 0.05, -0.27), 0.09, 0.035, 12, axis="Z").gear((-0.1, 0.2, -0.27), 0.065, 0.035, 10, axis="Z")
    mb.m(BLACKM).gear((-0.08, -0.12, -0.27), 0.07, 0.035, 10, axis="Z")
    for x in (-0.18, 0.0, 0.18):
        mb.cyl((x, -0.32, -0.16), 0.045, 0.045, 0.22, seg=14, axis="Y")
    belly = mb.obj("belly_gears", parent=root, smooth=True)
    pop(belly, tm + 6)
    mb = MB(BLACKM)
    for s in (-1, 1):   # 胸→腹 的四支液壓缸
        for z in (0.1, -0.06):
            mb.m(BLACKM).tube((s * 0.27, 0.32, z), (s * 0.27, 0.55, z + 0.03), 0.032, seg=12)
            mb.m(CHROME).tube((s * 0.27, 0.55, z + 0.03), (s * 0.25, 0.78, z + 0.07), 0.016, seg=10)
    pist = mb.obj("body_pistons", parent=root, smooth=True)
    pop(pist, tm + 14)
    mb = MB(GUND)   # 螺栓：胸甲上緣一圈
    for i in range(16):
        t = i / 15
        for s in (-1, 1):
            mb.bolt((s * 0.37, -0.4 + t * 0.8, 0.15), r=0.014, h=0.02)
        mb.bolt((-0.36 + t * 0.72, -0.42, 0.15), r=0.014, h=0.02); mb.bolt((-0.36 + t * 0.72, 0.42, 0.15), r=0.014, h=0.02)
    bolts = mb.obj("thorax_bolts", parent=root)
    pop(bolts, tm + 110)
    # 管線：腹部→每個髖座（橘、黑交錯，曲線長出來）
    k = 0
    for s in (-1, 1):
        for i, y in enumerate(ATT_Y):
            p0 = Vector((s * 0.12, 0.55, 0.22)); p3 = Vector((s * 0.4, y, 0.07))
            pts = [p0, Vector((s * 0.2, 0.4, 0.26)), Vector((s * 0.33, (0.4 + y) / 2, 0.2)), p3]
            wire(f"cable{k}", pts, 0.013, CABLE_O if (i + (s > 0)) % 2 else CABLE, tm + 40 + k * 5, parent=root)
            k += 1
    CUE.append((tm + 40, "8 hydraulic lines snake out from the abdomen to the hips (hiss) until ~" + str(tm + 95)))
    # ---- Armor：胸甲黃銅飾條、腹部分節裝甲、狀態燈、排氣口 ----
    mb = MB(BRASS)
    mb.box((0, 0, 0.165), (0.66, 0.74, 0.03), bev=0.012)
    mb.m(GUND).box((0, 0, 0.18), (0.56, 0.64, 0.03), bev=0.01)
    mb.m(BRASS).box((0, -0.05, 0.2), (0.14, 0.38, 0.04), bev=0.012)
    trim = mb.obj("thorax_trim", parent=root)
    pop(trim, ta + 10)
    plates = []
    for i in range(4):   # 腹部 4 片重疊裝甲
        y = 0.5 + i * 0.16
        mb = MB(GUN).box((0, y, 0.33 - i * 0.025), (0.66 - i * 0.05, 0.2, 0.05), bev=0.02, rx=0.12)
        mb.m(BRASS).box((0, y - 0.09, 0.355 - i * 0.025), (0.62 - i * 0.05, 0.02, 0.02), rx=0.12)
        for s in (-1, 1):
            mb.m(GUND).bolt((s * (0.27 - i * 0.025), y, 0.36 - i * 0.025), r=0.012, h=0.02)
        plates.append(mb.obj(f"abd_plate{i}", origin=(0, y, 0.3), parent=root))
    for i, o in enumerate(plates):
        pop(o, ta + 18 + i * 5)
    mb = MB(GUND)
    for s in (-1, 1):
        for j in range(4):
            mb.box((s * 0.37, 0.62 + j * 0.08, 0.08), (0.03, 0.05, 0.14))
    mb.m(BLACKM).cyl((0.0, 1.17, 0.12), 0.06, 0.07, 0.12, seg=14, axis="Y").cyl((0.15, 1.15, 0.05), 0.04, 0.05, 0.1, seg=12, axis="Y").cyl((-0.15, 1.15, 0.05), 0.04, 0.05, 0.1, seg=12, axis="Y")
    vents = mb.obj("abd_vents", parent=root, smooth=True)
    pop(vents, ta + 44)
    mb = MB(STATUS_O)
    for s in (-1, 1):
        for j in range(3):
            mb.box((s * 0.405, -0.25 + j * 0.06, 0.08), (0.012, 0.03, 0.03))
    mb.m(STATUS_G).box((0.12, 0.98, 0.3), (0.04, 0.04, 0.015)).box((-0.12, 0.98, 0.3), (0.04, 0.04, 0.015))
    leds = mb.obj("status_leds", parent=root)
    pop(leds, ta + 50)


HEAD = {}


def build_head():
    tc, tm, ta = T["core"], T["mech"], T["armor"]
    head = empty("head_pivot", parent=root, loc=(0, -0.42, 0.06))
    HEAD["pivot"] = head
    # Core：頭部方塊＋頸
    mb = MB(GUN).box((0, -0.24, 0.06), (0.5, 0.42, 0.36), bev=0.05, seg=3)
    mb.m(GUND).box((0, 0.02, 0.0), (0.3, 0.16, 0.2), bev=0.02)
    hcore = mb.obj("head_core", origin=(0, -0.2, 0.05), parent=head)
    pop(hcore, tc + 54)
    # Mechanics：頭下方的黑色機械叢（目標圖下巴那團）
    mb = MB(BLACKM)
    for i, (x, z) in enumerate(((-0.12, -0.17), (0.12, -0.17), (0.0, -0.2), (-0.2, -0.12), (0.2, -0.12))):
        mb.cyl((x, -0.35, z), 0.05, 0.05, 0.16, seg=14)
        mb.m(CHROME).cyl((x, -0.35, z - 0.1), 0.018, 0.018, 0.06, seg=8).m(BLACKM)
    mb.gear((0.0, -0.2, -0.16), 0.08, 0.03, 12, axis="X")
    mb.m(BRASS).gear((0.16, -0.12, -0.14), 0.05, 0.025, 8, axis="X")
    jaw = mb.obj("head_mech", origin=(0, -0.3, -0.15), parent=head, smooth=True)
    pop(jaw, tm + 26)
    # Armor：黃銅頭殼、雙眼感測器、側管、頂部螺栓與天線
    mb = MB(BRASS)
    mb.box((0, -0.25, 0.255), (0.54, 0.46, 0.05), bev=0.02)                 # 頂殼
    for s in (-1, 1):
        mb.box((s * 0.265, -0.24, 0.06), (0.04, 0.44, 0.4), bev=0.015)      # 側殼
    mb.box((0, -0.455, 0.2), (0.54, 0.05, 0.12), bev=0.015)                  # 眉
    mb.box((0, -0.455, -0.08), (0.5, 0.05, 0.1), bev=0.015)                  # 下顎板
    mb.m(GUND)
    for x in (-0.2, -0.1, 0.0, 0.1, 0.2):
        mb.bolt((x, -0.36, 0.285), r=0.014, h=0.02)
        mb.bolt((x, -0.12, 0.285), r=0.014, h=0.02)
    mb.m(BRASS).cyl((-0.15, -0.08, 0.32), 0.03, 0.03, 0.07, seg=10).ico((-0.15, -0.08, 0.37), 0.035, sub=1)     # 天線座
    mb.m(CHROME).cyl((0.12, -0.2, 0.33), 0.022, 0.022, 0.08, seg=10).m(GUND).cyl((0.12, -0.2, 0.38), 0.04, 0.04, 0.025, seg=12)
    shell = mb.obj("head_shell", origin=(0, -0.24, 0.25), parent=head, smooth=True)
    pop(shell, ta + 70)
    # 雙眼：黑色外框＋黃銅環＋發光鏡片
    mb = MB(BLACKM)
    for s in (-1, 1):
        mb.cyl((s * 0.125, -0.5, 0.07), 0.115, 0.115, 0.1, seg=28, axis="Y")
        mb.m(BRASS).torus((s * 0.125, -0.555, 0.07), 0.1, 0.014, axis="Y", seg=28, rseg=8).m(BLACKM)
    eyes = mb.obj("eye_housings", origin=(0, -0.5, 0.07), parent=head, smooth=True)
    mb = MB(LENS)
    for s in (-1, 1):
        mb.ico((s * 0.125, -0.545, 0.07), 0.085, sub=3, sz=(1, 0.45, 1))
    lens = mb.obj("eye_lenses", origin=(0, -0.55, 0.07), parent=head, smooth=True)
    pop(eyes, ta + 80); pop(lens, ta + 86)
    # 側邊管（目標圖左側那支）＋散熱鰭片
    mb = MB(GUND).cyl((-0.33, -0.3, 0.1), 0.05, 0.05, 0.36, seg=18, axis="Y")
    mb.m(BRASS).cyl((-0.33, -0.5, 0.1), 0.058, 0.058, 0.04, seg=18, axis="Y")
    mb.m(GUN)
    for j in range(6):
        mb.cyl((-0.33, -0.44 + j * 0.05, 0.1), 0.07, 0.07, 0.012, seg=18, axis="Y")
    barrel = mb.obj("side_barrel", origin=(-0.3, -0.3, 0.1), parent=head, smooth=True)
    pop(barrel, ta + 92)
    # 眼睛的點光源（亮度跟著 EYE）
    for s in (-1, 1):
        ld = bpy.data.lights.new(f"eye_light{s}", "POINT"); ld.color = hexc("#ff7a20"); ld.shadow_soft_size = 0.05
        try:
            ld.use_shadow = False
        except Exception:
            pass
        lo = bpy.data.objects.new(f"eye_light{s}", ld); C_WORLD.objects.link(lo)
        lo.parent = head; lo.location = (s * 0.125, -0.68, 0.06)
        for f, v in EYE_KEYS:
            ld.energy = 9.0 * v; ld.keyframe_insert("energy", frame=f)
    stat("lights", 2)


def build_leg(side, i):
    """一隻腳：髖（yaw）→ 股節（pitch）→ 脛節（膝 pitch）。每節自己的區域座標沿 +X。"""
    tl, tm, ta = T["legs"], T["mech"], T["armor"]
    s = side
    nm = f"{'R' if s > 0 else 'L'}{i + 1}"
    att = Vector((s * 0.42, ATT_Y[i], -0.02))
    hip = empty(f"hip_{nm}", parent=root, loc=att)
    fem = empty(f"femur_{nm}", parent=hip, loc=(L0, 0, 0))
    tib = empty(f"tibia_{nm}", parent=fem, loc=(L1, 0, 0))
    order = [0, 4, 1, 5, 2, 6, 3, 7][(0 if s > 0 else 4) + i]       # 左右交錯長出來
    t0 = tl + 6 + order * 15
    # ---- Legs（core）----
    mb = MB(GUND).cyl((0, 0, 0), 0.085, 0.085, 0.2, seg=20)
    mb.m(GUN).box((0.12, 0, 0), (0.2, 0.11, 0.12), bev=0.02)
    mb.m(GUND).cyl((L0, 0, 0), 0.08, 0.08, 0.17, seg=20, axis="Y")
    pop(mb.obj(f"coxa_{nm}", parent=hip, smooth=True), t0)
    mb = MB(GUN).tube((0.06, 0, 0), (L1 - 0.06, 0, 0), 0.062, seg=18)
    mb.m(GUND).cyl((L1, 0, 0), 0.07, 0.07, 0.15, seg=20, axis="Y")
    pop(mb.obj(f"femur_{nm}_core", parent=fem, smooth=True), t0 + 4)
    mb = MB(GUN).tube((0.05, 0, 0), (0.62, 0, 0), 0.05, seg=16, r2=0.044)
    mb.m(COPPER).tube((0.6, 0, 0), (L2 - 0.08, 0, 0), 0.03, seg=14, r2=0.026)
    mb.m(RUBBER).tube((L2 - 0.1, 0, 0), (L2 - 0.02, 0, 0), 0.036, seg=14, r2=0.03).ico((L2, 0, 0), FOOT_R, sub=2)
    pop(mb.obj(f"tibia_{nm}_core", parent=tib, smooth=True), t0 + 8)
    CUE.append((t0, f"leg {nm} snaps on (metal clank)"))
    # ---- Mechanics：每節一支液壓缸＋螺栓＋管線 ----
    tm0 = tm + 8 + order * 9
    mb = MB(BLACKM)
    mb.tube((0.14, 0, 0.1), (0.5, 0, 0.1), 0.028, seg=12)
    mb.m(CHROME).tube((0.5, 0, 0.1), (0.74, 0, 0.1), 0.013, seg=10)
    mb.m(GUND).box((0.14, 0, 0.075), (0.04, 0.03, 0.05)).box((0.74, 0, 0.075), (0.04, 0.03, 0.05))
    for a in range(6):
        ang = 2 * math.pi * a / 6
        mb.bolt((L1 + 0.05 * math.cos(ang), 0.078, 0.05 * math.sin(ang)), r=0.009, h=0.012, axis="Y")
        mb.bolt((L1 + 0.05 * math.cos(ang), -0.078, 0.05 * math.sin(ang)), r=0.009, h=0.012, axis="Y")
    mb.m(CABLE).tube((0.05, 0.0, -0.075), (L1 - 0.08, 0.0, -0.075), 0.011, seg=6)
    pop(mb.obj(f"femur_{nm}_mech", parent=fem, smooth=True), tm0)
    mb = MB(BLACKM)
    mb.tube((0.1, 0, 0.075), (0.38, 0, 0.068), 0.022, seg=10)
    mb.m(CHROME).tube((0.38, 0, 0.068), (0.56, 0, 0.06), 0.011, seg=8)
    mb.m(GUND).box((0.1, 0, 0.055), (0.035, 0.03, 0.04)).box((0.56, 0, 0.045), (0.035, 0.03, 0.04))
    for a in range(6):
        ang = 2 * math.pi * a / 6
        mb.bolt((0.05 * math.cos(ang), 0.0, 0.05 * math.sin(ang)), r=0.006, h=0.004, axis="Y")
    mb.m(CABLE_O).tube((0.05, 0.0, -0.06), (0.6, 0.0, -0.045), 0.009, seg=6)
    pop(mb.obj(f"tibia_{nm}_mech", parent=tib, smooth=True), tm0 + 4)
    mb = MB(GUND)
    for a in range(6):
        ang = 2 * math.pi * a / 6
        mb.bolt((0.06 * math.cos(ang), 0.06 * math.sin(ang), 0.105), r=0.009, h=0.012)
    pop(mb.obj(f"coxa_{nm}_bolts", parent=hip), tm0 + 2)
    # ---- Armor：黃銅蓋、股節頂板、膝蓋護甲、銅套環 ----
    ta0 = ta + 96 + order * 6
    mb = MB(BRASS).cyl((0, 0, 0.11), 0.07, 0.075, 0.03, seg=20)
    mb.cyl((L0, 0.092, 0), 0.055, 0.055, 0.02, seg=18, axis="Y").cyl((L0, -0.092, 0), 0.055, 0.055, 0.02, seg=18, axis="Y")
    pop(mb.obj(f"coxa_{nm}_armor", parent=hip, smooth=True), ta0)
    mb = MB(BRASS)
    mb.box((0.32, 0, 0.055), (0.3, 0.1, 0.03), bev=0.012)
    mb.cyl((0.1, 0, 0), 0.07, 0.07, 0.035, seg=18, axis="X").cyl((L1 - 0.12, 0, 0), 0.07, 0.07, 0.035, seg=18, axis="X")
    mb.cyl((L1, 0.085, 0), 0.05, 0.05, 0.02, seg=18, axis="Y").cyl((L1, -0.085, 0), 0.05, 0.05, 0.02, seg=18, axis="Y")
    pop(mb.obj(f"femur_{nm}_armor", parent=fem, smooth=True), ta0 + 2)
    mb = MB(BRASS)
    mb.box((0.14, 0, 0.0), (0.16, 0.115, 0.115), bev=0.02)                    # 膝下護甲（目標圖的黃銅方塊）
    mb.cyl((0.6, 0, 0), 0.05, 0.05, 0.045, seg=16, axis="X")
    mb.m(COPPER).cyl((0.85, 0, 0), 0.036, 0.036, 0.03, seg=14, axis="X")
    pop(mb.obj(f"tibia_{nm}_armor", parent=tib, smooth=True), ta0 + 4)
    group = (i + (0 if s > 0 else 1)) % 2
    a = math.radians(ANG[i])
    d = Vector((s * math.cos(a), math.sin(a), 0.0))
    LEGS.append(dict(name=nm, side=s, i=i, att=att, hip=hip, fem=fem, tib=tib, group=group, dir=d,
                     neutral=Vector((att.x, att.y, 0)) + d * R_STAND, prev_yaw=math.atan2(d.y, d.x),
                     seed=random.random() * 100))


# ---------- 轉台 ----------
STAND = {}


def build_stand():
    tc = T["core"]
    hazard = mat("hazard", hexc("#d9a21a"), rough=0.5)
    mb = MB(GUND).cyl((0, 0, 0.002), 1.25, 1.25, 0.004, seg=48)
    mb.m(hazard)
    for k in range(24):
        a = 2 * math.pi * k / 24
        if k % 2 == 0:
            mb.box((math.cos(a) * 1.12, math.sin(a) * 1.12, 0.0045), (0.2, 0.12, 0.002), rz=a)
    mb.m(BLACKM).torus((0, 0, 0.002), 0.66, 0.02, seg=48, rseg=6)
    ring = mb.obj("stand_ring")
    pop(ring, tc + 12, "grow")
    lift = empty("stand_lift")
    mb = MB(GUND).cyl((0, 0, Z_STAND - 0.32 - 0.45), 0.24, 0.3, 0.9, seg=28)
    mb.m(CHROME).cyl((0, 0, Z_STAND - 0.32 - 1.3), 0.16, 0.16, 0.9, seg=20)
    col_ = mb.obj("stand_column", parent=lift, smooth=True)
    plate = empty("stand_plate", parent=lift, loc=(0, 0, Z_STAND - 0.32))
    mb = MB(GUN).cyl((0, 0, -0.04), 0.58, 0.58, 0.08, seg=48)
    mb.m(BRASS).torus((0, 0, -0.0), 0.58, 0.02, seg=48, rseg=6)
    mb.m(GUND)
    for k in range(12):
        a = 2 * math.pi * k / 12
        mb.bolt((math.cos(a) * 0.5, math.sin(a) * 0.5, 0.005), r=0.016, h=0.014)
    top = mb.obj("stand_plate_mesh", parent=plate, smooth=True)
    pop(col_, tc + 16, "rise"); pop(top, tc + 20)
    STAND.update(lift=lift, plate=plate)


# =====================================================================
#                         動畫：身體軌跡、步態、IK
# =====================================================================
TW, TF, TE = T["walk"], T["final"], T["end"]
U0, U1 = TP + 36, TP + 64               # 展開腳
D0, D1 = TP + 64, TW - 2                # 轉台降下、身體落到自己腳上
TSTOP = TF - 6
REAR0, REAR1 = TF + 132, TF + 162       # 抬前腳

# 行走距離：速度曲線積分（緩起、巡航、緩停）
S = {}
acc = 0.0
for f in range(1, TE + 40):
    if TW <= f <= TSTOP:
        v = V_MAX * sstep(TW, TW + 40, f) * (1 - sstep(TSTOP - 44, TSTOP, f))
    else:
        v = 0.0
    acc += v
    S[f] = acc
WALK_DIST = S[TE]


def speed(f):
    return S.get(f, WALK_DIST) - S.get(f - 1, 0.0)


def tt_yaw(f):
    """轉台：build 期間轉一整圈，停在面對鏡頭。"""
    e = sstep(1, TP - 12, f)
    return -2 * math.pi * (1 - e)


def body(f):
    """身體世界座標位置與旋轉（XYZ euler）。前方是 -Y。"""
    yaw = tt_yaw(f) if f < TP else 0.0
    z = Z_STAND
    x = y = 0.0
    rx = ry = 0.0
    if TP + 20 <= f < U0:   # 通電抖動
        z += 0.008 * math.sin(f * 2.7) * (1 - sstep(U0 - 8, U0, f))
    if f >= D0:
        z = lerp(Z_STAND, BODY_Z, sstep(D0, D1, f))
    if f >= TW:
        y = -S.get(f, WALK_DIST)
        k = min(1.0, speed(f) / V_MAX)
        cw = (f - TW) / TC
        z = BODY_Z - 0.022 * k * math.cos(4 * math.pi * cw) + 0.0
        x = 0.028 * k * math.sin(2 * math.pi * cw)
        ry = math.radians(2.2) * k * math.sin(2 * math.pi * cw)
        rx = math.radians(-2.0) * k
    if f >= TSTOP:   # 停下：輕輕呼吸
        z = BODY_Z + 0.008 * math.sin((f - TSTOP) * 0.12) * (1 - sstep(REAR0 - 10, REAR0, f))
    if f >= REAR0 - 12:
        r = sstep(REAR0, REAR1, f)
        pre = sstep(REAR0 - 12, REAR0, f) * (1 - r)          # 先壓低蓄力
        z += 0.30 * r - 0.06 * pre
        y += 0.28 * r
        rx += math.radians(-24) * r + math.radians(3) * pre
        if f > REAR1:
            rx += math.radians(1.2) * math.sin((f - REAR1) * 0.35)
    return Vector((x, y, z)), Euler((rx, ry, yaw), "XYZ")


def root_matrix(f):
    loc, rot = body(f)
    return Matrix.LocRotScale(loc, rot, None)


def home(leg, f):
    """路徑（沒有晃動）上的中立腳位：世界座標，z＝球半徑。"""
    y = -S.get(int(round(f)), WALK_DIST) if f >= TW else 0.0
    n = leg["neutral"]
    return Vector((n.x, n.y + y, FOOT_R))


def planted(leg, k):
    o = 0.5 * leg["group"]
    f_land = TW + (k + SW - o) * TC
    if f_land <= TW:
        return home(leg, TW)
    return home(leg, f_land + (1 - SW) * TC / 2)


FOOTFALLS = []


def foot_walk(leg, f):
    o = 0.5 * leg["group"]
    c = (f - TW) / TC + o
    k = math.floor(c); u = c - k
    if u < SW:
        a, b = planted(leg, k - 1), planted(leg, k)
        dist = (b - a).length
        if dist < 0.01:
            return b.copy(), False
        t = u / SW
        te = 0.5 - 0.5 * math.cos(math.pi * t)
        p = a.lerp(b, te)
        p.z = FOOT_R + min(0.24, 0.1 + 0.28 * dist) * math.sin(math.pi * t) ** 0.8
        return p, True
    return planted(leg, k), False


def fold_local(leg, f):
    """收腿：相對身體（root 區域座標）的腳尖位置，通電時會抽動。"""
    p = leg["att"] + Vector((leg["dir"].x, leg["dir"].y, 0)) * R_FOLD + Vector((0, 0, Z_FOLD))
    if TP + 20 <= f < U0 + 4:
        sd = leg["seed"]
        tw = 0
        for j in range(3):   # 每隻腳 3 次機械抽動
            fj = TP + 22 + int((sd * 7.3 + j * 13.1) % 16) + j * 3
            tw += math.exp(-((f - fj) / 1.6) ** 2)
        p += Vector((leg["dir"].x, leg["dir"].y, 0)) * 0.09 * tw + Vector((0, 0, 0.07 * tw))
    return p


def foot_target(leg, f, M_root):
    """這一格腳尖的世界座標目標。"""
    if f < U0:
        return M_root @ fold_local(leg, f)
    stand_p = home(leg, TW)
    if f < U1:   # 展開：從收腿劃一道弧線踩到地上
        t = sstep(U0, U1, f)
        p = (M_root @ fold_local(leg, f)).lerp(stand_p, t)
        p.z += 0.35 * math.sin(math.pi * t)
        return p
    if f < TW:
        return stand_p
    p, _ = foot_walk(leg, f)
    if leg["i"] == 0 and f >= REAR0 - 4:   # 前腳抬起來、在空中扒動
        b = sstep(REAR0 - 4, REAR0 + 22, f)
        s = leg["side"]
        osc = math.sin((f - REAR0) * 0.32 + (0 if s > 0 else math.pi)) * sstep(REAR0 + 18, REAR1 + 6, f)
        raised = leg["att"] + Vector((s * 0.62, -0.78 - 0.08 * osc, 0.62 + 0.1 * osc))
        p = p.lerp(M_root @ raised, b)
    return p


def solve(leg, p_world, Minv):
    pl = Minv @ p_world
    d = pl - leg["att"]
    yaw = math.atan2(d.y, d.x)
    py = leg["prev_yaw"]
    while yaw - py > math.pi:
        yaw -= 2 * math.pi
    while yaw - py < -math.pi:
        yaw += 2 * math.pi
    leg["prev_yaw"] = yaw
    rh = math.hypot(d.x, d.y)
    u, w = rh - L0, d.z
    D = math.hypot(u, w)
    Dc = min(max(D, abs(L1 - L2) + 1e-3), L1 + L2 - 1e-3)
    phi = math.atan2(w, u)
    a = math.acos(max(-1.0, min(1.0, (L1 * L1 + Dc * Dc - L2 * L2) / (2 * L1 * Dc))))
    t1 = phi + a
    kx, kz = L1 * math.cos(t1), L1 * math.sin(t1)
    t2 = math.atan2(w - kz, u - kx)
    return yaw, -t1, -(t2 - t1), abs(D - Dc)


def animate():
    stand_lift, stand_plate = STAND["lift"], STAND["plate"]
    frames = list(range(1, TP - 1, 6)) + list(range(TP - 1, TE + 1))
    if (TP - 2) not in frames:
        frames.insert(0, TP - 2)
    frames = sorted(set(frames))
    max_err = 0.0
    on_ground_prev = {}
    for f in frames:
        loc, rot = body(f)
        root.location = loc; root.rotation_euler = rot
        root.keyframe_insert("location", frame=f); root.keyframe_insert("rotation_euler", frame=f)
        Mr = Matrix.LocRotScale(loc, rot, None)
        Minv = Mr.inverted()
        for leg in LEGS:
            p = foot_target(leg, f, Mr)
            if p.z < FOOT_R - 1e-4:
                p.z = FOOT_R
            yaw, b1, b2, err = solve(leg, p, Minv)
            max_err = max(max_err, err if f >= U1 else 0.0)
            leg["hip"].rotation_euler = (0, 0, yaw); leg["hip"].keyframe_insert("rotation_euler", index=2, frame=f)
            leg["fem"].rotation_euler = (0, b1, 0); leg["fem"].keyframe_insert("rotation_euler", index=1, frame=f)
            leg["tib"].rotation_euler = (0, b2, 0); leg["tib"].keyframe_insert("rotation_euler", index=1, frame=f)
            if f >= TW and f < TF:
                g = p.z <= FOOT_R + 1e-4
                if g and on_ground_prev.get(leg["name"]) is False:
                    FOOTFALLS.append((f, leg["name"]))
                on_ground_prev[leg["name"]] = g
        # 轉台：build 期間跟著轉，通電後降進地板
        stand_plate.rotation_euler = (0, 0, rot.z if f < TP else 0.0)
        stand_plate.keyframe_insert("rotation_euler", index=2, frame=f)
        dz = -1.25 * sstep(D0 - 4, D1 - 6, f)
        stand_lift.location = (0, 0, dz); stand_lift.keyframe_insert("location", index=2, frame=f)
    # 頭部掃描
    hp = HEAD["pivot"]
    for f, a in ((1, 0.0), (TP + 24, 0.0), (TP + 34, 0.4), (TP + 48, -0.4), (TP + 60, 0.0), (TF + 8, 0.0), (TF + 30, 0.35),
                 (TF + 60, 0.35), (TF + 82, -0.3), (TF + 108, -0.25), (TF + 126, 0.0), (TE, 0.0)):
        hp.rotation_euler = (0, 0, a); hp.keyframe_insert("rotation_euler", index=2, frame=f)
    for f, a in ((1, 0.0), (REAR0, 0.0), (REAR1, math.radians(14)), (TE, math.radians(12))):   # 抬身時頭往下看鏡頭
        hp.rotation_euler.x = a; hp.keyframe_insert("rotation_euler", index=0, frame=f)
    STATS["ik_max_reach_error_m"] = round(max_err, 4)
    STATS["walk_distance_m"] = round(WALK_DIST, 2)


def check_feet():
    """在 Blender 裡實際取樣：著地的腳在世界座標的滑動量、最低點。"""
    worst_slide, lowest = 0.0, 9.0
    prev = {}
    for f in range(TW, TF + 40, 1):
        sc.frame_set(f)
        for leg in LEGS:
            p = leg["tib"].matrix_world @ Vector((L2, 0, 0))
            lowest = min(lowest, p.z - FOOT_R)
            if p.z <= FOOT_R + 0.002 and leg["name"] in prev and prev[leg["name"]].z <= FOOT_R + 0.002:
                worst_slide = max(worst_slide, (p - prev[leg["name"]]).length)
            prev[leg["name"]] = p
    STATS["planted_foot_max_slide_m_per_frame"] = round(worst_slide, 5)
    STATS["foot_lowest_penetration_m"] = round(min(0.0, lowest), 5)


# ---------- 建場景 ----------
build_hangar()
build_props()
build_stand()
build_body()
build_head()
for s in (1, -1):
    for i in range(4):
        build_leg(s, i)
animate()

# 音效提示
CUE += [(T["core"] + 24, "spider chassis blocks pop in"), (T["mat"], "materials ripple out from the core (shimmer)"),
        (U0, "legs unfold with servo whirr until " + str(U1)), (D0, "turntable retracts into the floor (hydraulic hiss)"),
        (TW, "walk starts: 4-foot stomps every 12 frames"), (TSTOP, "spider halts (heavy settle)"),
        (REAR0 - 12, "crouch / charge-up"), (REAR0, "rears up, front legs lift (servo scream)"),
        (TF + 148, "eyes flare (bass hit)")]

# ---------- 燈光 ----------
world = bpy.data.worlds.new("hangar_air"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (*hexc("#2a3038"), 1)
for f, v in ((1, 0.5), (TP, 0.5), (TP + 2, 0.08), (TP + 22, 0.08), (TP + 62, 0.75), (TE, 0.75)):
    bg.inputs["Strength"].default_value = v; bg.inputs["Strength"].keyframe_insert("default_value", frame=f)

random.seed(5)
AREA = []
for i, (x, y) in enumerate(((-6.5, -5.5), (6.5, -5.5), (0, 0), (-6.5, 5.5), (6.5, 5.5), (0, -11))):
    ld = bpy.data.lights.new(f"tube_area{i}", "AREA"); ld.shape = "RECTANGLE"; ld.size = 2.6; ld.size_y = 0.3
    ld.color = hexc("#eef2ff")
    lo = bpy.data.objects.new(f"tube_area{i}", ld); lo.location = (x, y, HH - 2.75); C_WORLD.objects.link(lo)
    on = TP + 24 + int(random.random() * 36)
    for f, v in ((1, 0.75), (TP, 0.75), (TP + 2, 0.0), (on, 0.0), (on + 2, 1.0), (on + 4, 0.25), (on + 6, 1.45)):
        ld.energy = 420 * v; ld.keyframe_insert("energy", frame=f)
    CUE.append((on, f"tube light {i} clacks on"))
    AREA.append(lo)
# 後牆、前牆打亮（背景不要死黑）
for nm_, loc_, aim in (("wash_back", (0, 9.0, 7.5), (0, 1, -0.35)), ("wash_front", (0, -9.0, 7.5), (0, -1, -0.35))):
    ld = bpy.data.lights.new(nm_, "AREA"); ld.shape = "RECTANGLE"; ld.size = 18; ld.size_y = 4; ld.color = hexc("#dfe6f0")
    try:
        ld.use_shadow = False
    except Exception:
        pass
    lo = bpy.data.objects.new(nm_, ld); lo.location = loc_; C_WORLD.objects.link(lo)
    lo.rotation_euler = Vector(aim).to_track_quat("-Z", "Y").to_euler()
    for f, v in ((1, 0.3), (TP, 0.3), (TP + 2, 0.0), (TP + 50, 0.0), (TP + 54, 1.0)):
        ld.energy = 2500 * v; ld.keyframe_insert("energy", frame=f)
# 窗外日光
ld = bpy.data.lights.new("daylight", "AREA"); ld.shape = "RECTANGLE"; ld.size = 5.0; ld.size_y = 1.8; ld.energy = 700
ld.color = hexc("#cfe0ff")
lo = bpy.data.objects.new("daylight", ld); lo.location = (HX - 0.4, 8.0, 6.6); C_WORLD.objects.link(lo)
lo.rotation_euler = Vector((-1, -0.25, -0.35)).to_track_quat("-Z", "Y").to_euler()
# 主角輪廓光（後上方）＋ 地面暖色補光
ld = bpy.data.lights.new("rim", "SPOT"); ld.spot_size = math.radians(55); ld.spot_blend = 0.6; ld.color = hexc("#ffd8b0")
lo = bpy.data.objects.new("rim", ld); C_WORLD.objects.link(lo)
tr = lo.constraints.new("TRACK_TO"); tr.target = root; tr.track_axis = "TRACK_NEGATIVE_Z"; tr.up_axis = "UP_Y"
for f, loc_, e in ((1, (-2.5, 4.0, 5.0), 500), (TP, (-2.5, 4.0, 5.0), 500), (TP + 2, (-2.5, 4.0, 5.0), 0), (TP + 40, (-2.5, 4.0, 5.0), 0),
                   (TP + 60, (-2.5, 4.0, 5.0), 650), (TW, (-2.5, 4.0, 5.0), 650), (TF, (-2.5, 0.5, 5.0), 700), (TE, (-1.5, -0.5, 4.6), 900)):
    lo.location = loc_; lo.keyframe_insert("location", frame=f)
    ld.energy = e; ld.keyframe_insert("energy", frame=f)
stat("lights", 9)

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.sensor_width = 36
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tcn = cam.constraints.new("TRACK_TO"); tcn.target = tgt; tcn.track_axis = "TRACK_NEGATIVE_Z"; tcn.up_axis = "UP_Y"
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.focus_object = tgt
sc.camera = cam


def cam_at(f):
    """(相機位置, 注視點, 焦距)。"""
    if f < TP:
        keys = [(1, (6.2, -9.5, 5.2), (0, 0, 1.2), 26), (T["legs"], (4.2, -6.4, 3.0), (0, 0, 1.0), 28),
                (T["mech"], (3.5, -5.3, 2.3), (0, 0, 0.95), 30), (T["armor"], (2.9, -4.7, 1.85), (0, -0.1, 1.0), 30),
                (T["mat"], (2.4, -4.6, 1.55), (0, 0, 0.95), 28), (TP, (1.1, -4.4, 0.95), (0, 0, 1.0), 28)]
    elif f < TW:
        keys = [(TP, (1.1, -4.4, 0.95), (0, 0, 1.0), 28), (TW, (0.75, -4.6, 0.32), (0, 0, 0.82), 26)]
    elif f < TF:
        bl, _ = body(f)
        # 低機位：先在正前方等，蜘蛛靠近時往右讓開，蜘蛛從鏡頭左邊走過
        side = sstep(TW, TW + 50, f)
        cy = -(WALK_DIST - 0.9)
        drift = sstep(TW + 50, TSTOP, f)
        pos = Vector((lerp(0.75, 2.6, side) + 0.3 * drift, lerp(-4.6, cy - 0.3, side) + 0.3 * drift, lerp(0.32, 0.3, side)))
        t = Vector((bl.x * 0.5, bl.y - 0.45, 0.74))
        return pos, t, 26 - 4 * side
    else:
        # Final：繞停下的蜘蛛低空轉半圈到正前方，最後慢慢推近
        bl, _ = body(f)
        c = Vector((0, -WALK_DIST, 0))
        p_end = Vector((2.9, -(WALK_DIST - 0.9), 0.3)) - c
        a0 = math.atan2(p_end.y, p_end.x); a1 = math.radians(-82)
        k = sstep(TF, REAR0 + 6, f)
        a = lerp(a0, a1, k)
        rad = lerp(p_end.length, 2.9, k) - 0.4 * sstep(REAR0 - 20, TE, f)
        pos = c + Vector((math.cos(a) * rad, math.sin(a) * rad, lerp(0.3, 0.2, k)))
        t = Vector((lerp(bl.x, 0, k), bl.y - 0.15, lerp(0.68, 0.7, k) + 0.3 * sstep(REAR0, REAR1, f)))
        return pos, t, lerp(21, 24, k)
    for (fa, pa, ta_, la), (fb, pb, tb, lb) in zip(keys, keys[1:]):
        if fa <= f <= fb:
            e = sstep(fa, fb, f)
            return Vector(pa).lerp(Vector(pb), e), Vector(ta_).lerp(Vector(tb), e), lerp(la, lb, e)
    return Vector(keys[-1][1]), Vector(keys[-1][2]), keys[-1][3]


for f in list(range(1, TP, 6)) + list(range(TP, TE + 1, 2)):
    p_, t_, l_ = cam_at(f)
    cam.location = p_; cam.keyframe_insert("location", frame=f)
    tgt.location = t_; tgt.keyframe_insert("location", frame=f)
    cam.data.lens = l_; cam.data.keyframe_insert("lens", frame=f)
for f_, v_ in ((1, 8.0), (TP, 8.0), (TW, 3.2), (TE, 2.8)):
    cam.data.dof.aperture_fstop = v_; cam.data.keyframe_insert("dof.aperture_fstop", frame=f_)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
                  ("shadow_resolution_scale", P.get("shadow_res", 0.5))):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
try:
    sc.eevee.ray_tracing_options.resolution_scale = "2"
except Exception as ex:
    print("rt res", ex)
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.0), ("Strength", 0.5), ("Size", 0.6), ("Clamp", True), ("Maximum", 20.0)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

if P.get("check", True):
    check_feet()
STATS["footfalls"] = len(FOOTFALLS)
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "cues": sorted(CUE), "footfalls": FOOTFALLS[:80]},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "mech_spider.blend"))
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
        t0 = time.time()
        sc.frame_set(fr)
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDER_SEC", fr, round(time.time() - t0, 2))
print("DONE")
if P.get("dbg"): exec(open(P["dbg"]).read())
