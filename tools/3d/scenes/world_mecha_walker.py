"""雙足機甲：全程式生成、在龍門架裡一層一層組起來，通電後走出龍門架、走進起霧的黃昏廢墟街道（逐層搭建短片用，動畫片型）。
做法沿用 world_cat_street.py / world_mech_spider.py（mat() 黏土→材質掃過、pop() 彈出、bmesh 合併零件、EEVEE + AgX + Bloom、逐格渲 f%04d.png）。
原創造型：駝背的駕駛艙軀幹＋低矮楔形感測頭（單條寬面罩、沒有角／天線鰭）、方形肩甲、背包雙推進器＋雙排氣管、直腿。
動畫：雙腿每格用 Python 算解析式兩節 IK（髖滾轉＋髖俯仰＋膝）後打關鍵格，腳踝反算讓腳底貼地；
著地的腳在世界座標固定不滑。液壓缸用 Damped Track 兩段互指，關節動時會伸縮。
層：1 Frame → 2 Limbs → 3 Hydraulics → 4 Armor → 5 Materials → 6 Power On → 7 Walk → 8 Final
用法：Blender -b --factory-startup -noaudio -P world_mecha_walker.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct step resume save_blend raytrace check fog
"""
import bpy, bmesh, math, random, json, sys, os, time
from mathutils import Vector, Matrix, Euler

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

T = {"frame": 1, "limbs": 150, "hydro": 290, "armor": 420, "mat": 590, "power": 710, "walk": 850, "final": 1060, "end": 1260}
T.update(P.get("timeline", {}))
STATS = {}
CUE = []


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


G_WIPE, V_WIPE = value_group("WIPE_R")   # 材質從機甲胸口往外擴散
G_EYE, V_EYE = value_group("EYE")        # 面罩、胸口核心燈：0 關 → 1 開 → 4 爆亮
G_CITY, V_CITY = value_group("CITY")     # 城市裡的殘火、警示燈


def key_value(v, pairs):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


TP, TW, TF, TE = T["power"], T["walk"], T["final"], T["end"]
WIPE_C = Vector((0, 0, 2.6))
key_value(V_WIPE, [(1, -1.0), (T["mat"], -1.0), (T["mat"] + 70, 4.0), (TP - 10, 70.0)])
FLARE = TE - 70                       # 面罩爆亮
EYE_KEYS = [(1, 0.0), (TP + 10, 0.0), (TP + 12, 0.8), (TP + 14, 0.05), (TP + 18, 0.9), (TP + 20, 0.1), (TP + 26, 1.0),
            (FLARE - 4, 1.0), (FLARE, 4.5), (FLARE + 14, 2.6), (TE, 2.8)]
key_value(V_EYE, EYE_KEYS)
key_value(V_CITY, [(1, 0.0), (TW + 20, 0.0), (TW + 140, 1.0)])
CUE += [(TP + 12, "visor flickers on (electric buzz)"), (TP + 26, "visor locks on (power-up whine, bass swell)"), (FLARE, "visor flares (big bass hit / synth stab)")]

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def mat(name, col, rough=0.5, metal=0.0, emis=None, ek=0.0, tex=None, gate="eye", coat=0.0, wipe=True, rand_on=False):
    """真材質＋黏土材質混合（WIPE_R 決定）；發光乘 EYE 或 CITY 值。"""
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
            real.inputs["Coat Roughness"].default_value = 0.15
        except Exception:
            pass
    col_sock = real.inputs["Base Color"]
    tc = N.new("ShaderNodeTexCoord")
    if tex == "paint":        # 烤漆：極輕微的色差＋邊緣磨損的粗糙度變化
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6; nz.inputs["Detail"].default_value = 8
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.35, (*[c * 0.9 for c in col], 1)
        e[1].position, e[1].color = 0.7, (*col, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
        rr = N.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = rough * 0.7; rr.inputs["To Max"].default_value = rough * 1.6
        L.new(nz.outputs["Fac"], rr.inputs["Value"]); L.new(rr.outputs["Result"], real.inputs["Roughness"])
    elif tex == "metal":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 14; nz.inputs["Detail"].default_value = 8
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        rr = N.new("ShaderNodeMapRange"); rr.inputs["From Min"].default_value = 0.3; rr.inputs["From Max"].default_value = 0.7
        rr.inputs["To Min"].default_value = rough * 0.6; rr.inputs["To Max"].default_value = rough * 1.5
        L.new(nz.outputs["Fac"], rr.inputs["Value"]); L.new(rr.outputs["Result"], real.inputs["Roughness"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.78 for c in col], 1)
        e[1].position, e[1].color = 0.75, (*[min(1, c * 1.15) for c in col], 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
    elif tex == "asphalt":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.5; nz.inputs["Detail"].default_value = 10
        nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 0.25; nz2.inputs["Detail"].default_value = 4
        L.new(tc.outputs["Object"], nz.inputs["Vector"]); L.new(tc.outputs["Object"], nz2.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.6 for c in col], 1)
        e[1].position, e[1].color = 0.75, (*[min(1, c * 1.3) for c in col], 1)
        mx = N.new("ShaderNodeMath"); mx.operation = "MULTIPLY_ADD"; mx.inputs[1].default_value = 0.5
        L.new(nz.outputs["Fac"], mx.inputs[0]); L.new(nz2.outputs["Fac"], mx.inputs[2])
        L.new(mx.outputs[0], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
        rr = N.new("ShaderNodeMapRange"); rr.inputs["From Min"].default_value = 0.42; rr.inputs["From Max"].default_value = 0.6
        rr.inputs["To Min"].default_value = 0.25; rr.inputs["To Max"].default_value = 0.85   # 低窪處較亮滑（像濕的）
        L.new(nz2.outputs["Fac"], rr.inputs["Value"]); L.new(rr.outputs["Result"], real.inputs["Roughness"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.2
        L.new(nz.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "concrete":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.7; nz.inputs["Detail"].default_value = 10
        nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 9; nz2.inputs["Detail"].default_value = 6
        L.new(tc.outputs["Object"], nz.inputs["Vector"]); L.new(tc.outputs["Object"], nz2.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.32, (*[c * 0.55 for c in col], 1)      # 燒焦／水漬
        e[1].position, e[1].color = 0.68, (*col, 1)
        mx = N.new("ShaderNodeMath"); mx.operation = "MULTIPLY_ADD"; mx.inputs[1].default_value = 0.35
        L.new(nz2.outputs["Fac"], mx.inputs[0]); L.new(nz.outputs["Fac"], mx.inputs[2])
        L.new(mx.outputs[0], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.25
        L.new(nz2.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "hazard":     # 黃黑斜紋
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 3.0
        try:
            wv.bands_direction = "DIAGONAL"
        except Exception:
            pass
        wv.wave_profile = "SAW"
        L.new(tc.outputs["Object"], wv.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"; e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.0, (*hexc("#e0a419"), 1)
        e[1].position, e[1].color = 0.5, (*hexc("#141414"), 1)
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
            g = gnode(nt, G_EYE if gate == "eye" else G_CITY)
            on = g.outputs[0]
            if rand_on:
                oi = N.new("ShaderNodeObjectInfo")
                sub = N.new("ShaderNodeMath"); sub.operation = "SUBTRACT"
                mul0 = N.new("ShaderNodeMath"); mul0.operation = "MULTIPLY"; mul0.inputs[1].default_value = 0.85
                L.new(oi.outputs["Random"], mul0.inputs[0]); L.new(on, sub.inputs[0]); L.new(mul0.outputs[0], sub.inputs[1])
                sat = N.new("ShaderNodeMath"); sat.operation = "MULTIPLY"; sat.use_clamp = True; sat.inputs[1].default_value = 8.0
                L.new(sub.outputs[0], sat.inputs[0]); on = sat.outputs[0]
            k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = ek
            L.new(on, k.inputs[0]); L.new(k.outputs[0], real.inputs["Emission Strength"])
    if not wipe:
        M[name] = m
        return m
    clay = N.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); clay.inputs["Roughness"].default_value = 0.8
    geo = N.new("ShaderNodeNewGeometry")
    dist = N.new("ShaderNodeVectorMath"); dist.operation = "DISTANCE"; dist.inputs[1].default_value = tuple(WIPE_C)
    L.new(geo.outputs["Position"], dist.inputs[0])
    wipe_ = gnode(nt, G_WIPE)
    mr = N.new("ShaderNodeMath"); mr.operation = "SUBTRACT"
    L.new(wipe_.outputs[0], mr.inputs[0]); L.new(dist.outputs["Value"], mr.inputs[1])
    cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.use_clamp = True; cl.inputs[1].default_value = 5.0
    L.new(mr.outputs[0], cl.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(cl.outputs[0], mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


# ---------- 材質 ----------
WHITE = mat("armor_white", hexc("#e6e4df"), rough=0.32, tex="paint", coat=0.6)
WHITE2 = mat("armor_white_shade", hexc("#c9c8c4"), rough=0.36, tex="paint", coat=0.4)
ORANGE = mat("armor_orange", hexc("#e57a22"), rough=0.34, tex="paint", coat=0.5)
RED = mat("armor_red", hexc("#9a3b33"), rough=0.4, tex="paint", coat=0.3)
FRAME = mat("frame_gunmetal", hexc("#4a4f56"), rough=0.38, metal=0.9, tex="metal")
FRAMED = mat("frame_dark", hexc("#26292e"), rough=0.42, metal=0.8, tex="metal")
JOINT = mat("joint_black", hexc("#16171a"), rough=0.4, metal=0.6)
CHROME = mat("chrome_rod", hexc("#dcdfe4"), rough=0.08, metal=1.0)
BRASS = mat("brass_bolt", hexc("#c9a04a"), rough=0.3, metal=1.0)
RUBBER = mat("rubber", hexc("#121214"), rough=0.75)
CABLE = mat("cable", hexc("#0e0e10"), rough=0.45)
CABLE_O = mat("cable_orange", hexc("#c4581f"), rough=0.5)
PANEL = mat("panel_line", hexc("#2a2b2e"), rough=0.6)
VENT = mat("vent_dark", hexc("#1a1b1d"), rough=0.5, metal=0.5)
VISOR = mat("visor", hexc("#061830"), rough=0.08, emis=hexc("#3aa2ff"), ek=22.0, gate="eye", coat=1.0)
CORE = mat("core_light", hexc("#061a33"), rough=0.2, emis=hexc("#2f7dff"), ek=14.0, gate="eye")
THRUST = mat("thruster_glow", hexc("#101318"), rough=0.3, emis=hexc("#56b8ff"), ek=9.0, gate="eye")


# ---------- 多材質 bmesh 建構器 ----------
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

    def box(s, c, sz, bev=0.0, rz=0.0, rx=0.0, ry=0.0, seg=2, taper=None):
        bm = s.bm
        vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        if taper is not None:     # 上面（+Z）縮小：taper=(sx, sy)
            for v in vs:
                if v.co.z > 0:
                    v.co.x *= taper[0]; v.co.y *= taper[1]
        bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
        if rx or ry or rz:
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Euler((rx, ry, rz), "XYZ").to_matrix(), verts=vs)
        bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
        s._tag(vs)
        if bev > 0:
            edges = list({e for v in vs for e in v.link_edges})
            res = bmesh.ops.bevel(bm, geom=vs + edges, offset=bev, offset_type="OFFSET", segments=seg, profile=0.5,
                                  affect="EDGES", clamp_overlap=True)
            for f_ in res["faces"]:
                f_.material_index = s.cur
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
        vs = bmesh.ops.create_cone(s.bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=d.length)["verts"]
        q = d.to_track_quat("Z", "Y")
        bmesh.ops.transform(s.bm, matrix=q.to_matrix().to_4x4(), verts=vs)
        bmesh.ops.translate(s.bm, vec=(a + b) / 2, verts=vs)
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

    def bolt(s, c, r=0.018, h=0.016, axis="Z"):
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
                me.set_sharp_from_angle(angle=math.radians(35))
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
def pop(ob, f, kind="grow", vec=(0, 0, 1), dist=0.6):
    """grow 彈出；rise 往上長；drop 從上方掉下；bolt 從 vec 方向滑進來鎖上（裝甲）。"""
    f = int(f)
    stat("pops")
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 3.0), (9, 0.0), (13, 0.15), (17, 0.0)):
            ob.location.z = z + dz; ob.keyframe_insert("location", index=2, frame=f + df)
        return
    if kind == "bolt":
        base = ob.location.copy(); v = Vector(vec).normalized() * dist
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, k in ((0, 1.0), (8, -0.04), (11, 0.015), (14, 0.0)):
            ob.location = base + v * k; ob.keyframe_insert("location", frame=f + df)
        ob.location = base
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


def wire(name, pts, r, material, f_start, f_len=20, parent=None, out=None):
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
    if out is not None:      # 拔掉（反向收回）
        cu.bevel_factor_start = 0.0; cu.keyframe_insert("bevel_factor_start", frame=out)
        cu.bevel_factor_start = 1.0; cu.keyframe_insert("bevel_factor_start", frame=out + 14)
    stat("cables")
    return ob


# =====================================================================
#                              機甲骨架（空物件階層）
# =====================================================================
HIPX, HIPZ = 0.44, -0.12          # 髖關節（骨盆區域座標）
L1, L2 = 1.2, 1.2                 # 大腿、小腿
AH = 0.30                          # 腳踝離地高（腳底平貼地面時）
TOE, HEEL = 0.58, 0.34            # 腳尖、腳跟離腳踝的水平距離
FOOT_W = 0.42
Z_SLUMP, Z_STAND, Z_WALK = 2.02, 2.24, 2.17
SHX, SHY, SHZ = 1.02, 0.06, 0.86  # 肩關節（胸腔區域座標）
UA, FA = 0.78, 0.80               # 上臂、前臂
CHEST_Z = 0.52                    # 胸腔原點（骨盆區域座標）
TC, SW = 40, 0.40                 # 步態週期（格）、擺盪占比
V_MAX = 0.046                     # 巡航（公尺／格）

pelvis = empty("pelvis")
chest = empty("chest", parent=pelvis, loc=(0, 0, CHEST_Z))
head = empty("head_pivot", parent=chest, loc=(0, -0.5, 1.06))
backpack = empty("backpack", parent=chest, loc=(0, 0.66, 0.74))
LEGS, ARMS = [], []
for s in (1, -1):
    nm = "R" if s > 0 else "L"
    hip = empty(f"hip_{nm}", parent=pelvis, loc=(s * HIPX, 0, HIPZ))
    knee = empty(f"knee_{nm}", parent=hip, loc=(0, 0, -L1))
    ank = empty(f"ankle_{nm}", parent=knee, loc=(0, 0, -L2))
    hip.rotation_mode = knee.rotation_mode = ank.rotation_mode = "XYZ"
    LEGS.append(dict(name=nm, side=s, hip=hip, knee=knee, ank=ank, group=0 if s > 0 else 1,
                     neutral=Vector((s * 0.50, 0.0, AH)), prev=Euler((0, 0, 0)), seed=random.random()))
    sh = empty(f"shoulder_{nm}", parent=chest, loc=(s * SHX, SHY, SHZ))
    el = empty(f"elbow_{nm}", parent=sh, loc=(0, 0, -UA))
    wr = empty(f"wrist_{nm}", parent=el, loc=(0, 0, -FA))
    ARMS.append(dict(name=nm, side=s, sh=sh, el=el, wr=wr, fingers=[]))


# =====================================================================
#                              1. Frame：內骨架
# =====================================================================
def build_frame():
    t0 = T["frame"] + 20
    # 骨盆框
    mb = MB(FRAME)
    for x in (-0.36, 0.36):
        for y in (-0.22, 0.22):
            mb.tube((x, y, -0.18), (x, y, 0.18), 0.035, seg=8)
    for z in (-0.18, 0.18):
        for y in (-0.22, 0.22):
            mb.tube((-0.36, y, z), (0.36, y, z), 0.035, seg=8)
        for x in (-0.36, 0.36):
            mb.tube((x, -0.22, z), (x, 0.22, z), 0.035, seg=8)
    mb.m(JOINT)
    for s in (-1, 1):
        mb.cyl((s * HIPX, 0, HIPZ), 0.13, 0.13, 0.16, seg=20, axis="X")
    pop(mb.obj("frame_pelvis", parent=pelvis, smooth=True), t0)
    # 脊椎（骨盆 → 胸腔）
    mb = MB(FRAMED).cyl((0, 0.05, 0.36), 0.09, 0.09, 0.4, seg=16)
    for k in range(4):
        mb.m(JOINT).cyl((0, 0.05, 0.2 + k * 0.1), 0.13, 0.13, 0.04, seg=16)
    pop(mb.obj("frame_spine", parent=pelvis, smooth=True), t0 + 8, "rise")
    # 胸腔肋籠
    mb = MB(FRAME)
    for k, z in enumerate((0.15, 0.45, 0.75, 1.02)):
        w = 0.62 + 0.08 * min(k, 2)
        pts = [(-w, -0.42, z), (w, -0.42, z), (w, 0.42, z), (-w, 0.42, z)]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            mb.tube(a, b, 0.03, seg=8)
    for x in (-0.6, 0.6):
        for y in (-0.42, 0.42):
            mb.tube((x * 1.05, y, 0.15), (x * 1.2, y, 1.02), 0.035, seg=8)
    mb.tube((0, 0.42, 0.0), (0, 0.42, 1.1), 0.05, seg=10)
    mb.tube((-SHX, SHY, SHZ), (SHX, SHY, SHZ), 0.05, seg=10)                       # 肩軸
    mb.m(JOINT)
    for s in (-1, 1):
        mb.ico((s * SHX, SHY, SHZ), 0.14, sub=2)
    mb.cyl((0, -0.38, 1.1), 0.12, 0.12, 0.1, seg=16)                                 # 頸座
    pop(mb.obj("frame_ribcage", parent=chest, smooth=True), t0 + 16)
    # 四肢骨：每節一支管＋關節球
    k = 0
    for leg in LEGS:
        mb = MB(FRAME).tube((0, 0, -0.1), (0, 0, -L1 + 0.12), 0.06, seg=10)
        mb.m(JOINT).ico((0, 0, -L1), 0.12, sub=2)
        pop(mb.obj(f"bone_thigh_{leg['name']}", parent=leg["hip"], smooth=True), t0 + 30 + k * 6)
        mb = MB(FRAME).tube((0, 0, -0.1), (0, 0, -L2 + 0.1), 0.055, seg=10)
        mb.m(JOINT).ico((0, 0, -L2), 0.1, sub=2)
        pop(mb.obj(f"bone_shin_{leg['name']}", parent=leg["knee"], smooth=True), t0 + 42 + k * 6)
        mb = MB(FRAME)
        for x in (-0.12, 0.12):
            mb.tube((x, -TOE + 0.08, -AH + 0.08), (x, HEEL - 0.06, -AH + 0.08), 0.03, seg=8)
        mb.tube((0, 0, 0), (-0.12, -TOE + 0.08, -AH + 0.08), 0.03, seg=8).tube((0, 0, 0), (0.12, HEEL - 0.06, -AH + 0.08), 0.03, seg=8)
        pop(mb.obj(f"bone_foot_{leg['name']}", parent=leg["ank"], smooth=True), t0 + 54 + k * 6)
        k += 1
    for arm in ARMS:
        mb = MB(FRAME).tube((0, 0, -0.12), (0, 0, -UA + 0.1), 0.045, seg=10)
        mb.m(JOINT).ico((0, 0, -UA), 0.1, sub=2)
        pop(mb.obj(f"bone_upper_{arm['name']}", parent=arm["sh"], smooth=True), t0 + 70 + k * 6)
        mb = MB(FRAME).tube((0, 0, -0.08), (0, 0, -FA + 0.08), 0.045, seg=10)
        mb.m(JOINT).ico((0, 0, -FA), 0.075, sub=2)
        pop(mb.obj(f"bone_fore_{arm['name']}", parent=arm["el"], smooth=True), t0 + 80 + k * 6)
        k += 1
    stat("frame_struts", 12 + 16 + 5 + 4 * 4 + 4 * 2)


# =====================================================================
#                              2. Limbs：肌肉體積、手、腳
# =====================================================================
def build_limbs():
    t0 = T["limbs"] + 6
    # 骨盆核心、腰部
    mb = MB(FRAMED).box((0, 0, 0.0), (0.78, 0.5, 0.38), bev=0.06)
    mb.m(JOINT).cyl((0, 0.02, 0.3), 0.26, 0.3, 0.26, seg=24)
    pop(mb.obj("core_pelvis", parent=pelvis, smooth=True), t0)
    # 胸腔核心：駝背的駕駛艙箱體（前上方往前凸）
    mb = MB(FRAMED).box((0, 0.0, 0.58), (1.1, 0.86, 1.0), bev=0.08, taper=(1.2, 1.0))
    mb.box((0, -0.3, 0.95), (0.9, 0.4, 0.38), bev=0.06)
    mb.m(JOINT).cyl((0, -0.4, 1.12), 0.2, 0.2, 0.12, seg=20)
    pop(mb.obj("core_chest", parent=chest, smooth=True), t0 + 10)
    # 頭的核心
    mb = MB(FRAMED).box((0, -0.04, 0.12), (0.56, 0.5, 0.26), bev=0.05)
    mb.m(JOINT).cyl((0, 0.05, -0.02), 0.14, 0.16, 0.14, seg=18)
    pop(mb.obj("core_head", parent=head, smooth=True), t0 + 20)
    k = 0
    for leg in LEGS:
        nm = leg["name"]
        mb = MB(FRAMED).box((0, -0.02, -L1 / 2), (0.36, 0.38, L1 - 0.3), bev=0.07, taper=(1.15, 1.1))
        mb.m(JOINT).cyl((0, 0, 0), 0.17, 0.17, 0.3, seg=20, axis="X").cyl((0, 0, -L1), 0.16, 0.16, 0.34, seg=20, axis="X")
        pop(mb.obj(f"thigh_{nm}", parent=leg["hip"], smooth=True), t0 + 30 + k * 10)
        mb = MB(FRAMED).box((0, 0.04, -0.5), (0.32, 0.36, 0.68), bev=0.07, taper=(1.12, 1.15))   # 小腿肚
        mb.box((0, 0.0, -L2 + 0.32), (0.26, 0.28, 0.4), bev=0.05)
        mb.m(JOINT).cyl((0, 0, -L2), 0.13, 0.13, 0.3, seg=18, axis="X")
        pop(mb.obj(f"shin_{nm}", parent=leg["knee"], smooth=True), t0 + 36 + k * 10)
        mb = MB(FRAMED).box((0, -0.1, -AH + 0.1), (FOOT_W - 0.06, TOE + HEEL - 0.2, 0.18), bev=0.05)
        mb.m(RUBBER).box((0, (HEEL - TOE) / 2, -AH + 0.025), (FOOT_W, TOE + HEEL, 0.05), bev=0.015)
        mb.m(JOINT).box((0, 0.0, -0.1), (0.22, 0.26, 0.2), bev=0.04)
        pop(mb.obj(f"foot_{nm}", parent=leg["ank"], smooth=True), t0 + 42 + k * 10)
        k += 1
    for arm in ARMS:
        nm, s = arm["name"], arm["side"]
        mb = MB(FRAMED).cyl((0, 0, -UA / 2), 0.16, 0.14, UA - 0.22, seg=20)
        mb.m(JOINT).ico((0, 0, 0), 0.17, sub=2).cyl((0, 0, -UA), 0.13, 0.13, 0.26, seg=18, axis="X")
        pop(mb.obj(f"upperarm_{nm}", parent=arm["sh"], smooth=True), t0 + 60 + k * 10)
        mb = MB(FRAMED).box((0, 0, -FA / 2 + 0.02), (0.26, 0.28, FA - 0.16), bev=0.06, taper=(0.85, 0.85))
        mb.m(JOINT).cyl((0, 0, -FA), 0.09, 0.09, 0.2, seg=14, axis="Y")
        pop(mb.obj(f"forearm_{nm}", parent=arm["el"], smooth=True), t0 + 66 + k * 10)
        # 手：手掌＋三指（各三節）＋拇指（兩節），每節一個空物件，可彎
        hand = empty(f"hand_{nm}", parent=arm["wr"], loc=(0, 0, -0.04))
        arm["hand"] = hand
        mb = MB(FRAMED).box((0, 0, -0.14), (0.16, 0.26, 0.22), bev=0.035)
        mb.m(JOINT)
        for fy in (-0.085, 0.0, 0.085):
            mb.cyl((0, fy, -0.26), 0.028, 0.028, 0.08, seg=10, axis="X")
        pop(mb.obj(f"palm_{nm}", parent=hand, smooth=True), t0 + 72 + k * 10)
        tf = t0 + 76 + k * 10
        for fi, fy in enumerate((-0.085, 0.0, 0.085)):
            par = hand; base = Vector((0, fy, -0.26))
            segs = []
            for j, ln in enumerate((0.1, 0.085, 0.07)):
                jt = empty(f"finger_{nm}{fi}{j}", parent=par, loc=base if j == 0 else (0, 0, -segs[-1]))
                mb = MB(FRAMED).box((0, 0, -ln / 2), (0.06, 0.055, ln - 0.01), bev=0.012)
                mb.m(JOINT).cyl((0, 0, 0), 0.026, 0.026, 0.07, seg=8, axis="X")
                pop(mb.obj(f"fseg_{nm}{fi}{j}", parent=jt, smooth=True), tf + fi * 2 + j * 2)
                arm["fingers"].append(dict(e=jt, j=j, thumb=False))
                par = jt; segs.append(ln)
                stat("finger_segments")
        par = hand; prev = None
        for j, ln in enumerate((0.09, 0.075)):     # 拇指：在掌心內側前方，往內下方
            jt = empty(f"thumb_{nm}{j}", parent=par, loc=(-s * 0.08, -0.12, -0.1) if j == 0 else (0, 0, -prev))
            mb = MB(FRAMED).box((0, 0, -ln / 2), (0.06, 0.06, ln - 0.01), bev=0.012)
            mb.m(JOINT).cyl((0, 0, 0), 0.028, 0.028, 0.07, seg=8, axis="Y")
            pop(mb.obj(f"tseg_{nm}{j}", parent=jt, smooth=True), tf + 8 + j * 2)
            arm["fingers"].append(dict(e=jt, j=j, thumb=True))
            par = jt; prev = ln
            stat("finger_segments")
        k += 1
    CUE.append((t0 + 30, "leg volumes thunk on (heavy clanks) until ~" + str(t0 + 60)))
    CUE.append((t0 + 76, "fingers click on one joint at a time (small ratchet ticks, 22 parts)"))


# =====================================================================
#                              3. Hydraulics：液壓缸、管線
# =====================================================================
PISTONS = []


def piston(name, par_a, pa, par_b, pb, r, f, lc=None):
    """液壓缸：缸體在 A（指向 B）、活塞桿在 B（指向 A）。兩邊都用 Damped Track，關節動就伸縮。"""
    ea = empty(f"pa_{name}", parent=par_a, loc=pa)
    eb = empty(f"pb_{name}", parent=par_b, loc=pb)
    sc.frame_set(1)
    bpy.context.view_layer.update()
    L = (ea.matrix_world.translation - eb.matrix_world.translation).length
    lc = lc or L * 0.62
    mb = MB(FRAMED).cyl((0, lc / 2, 0), r, r, lc, seg=14, axis="Y")
    mb.m(JOINT).cyl((0, 0, 0), r * 1.35, r * 1.35, r * 2.2, seg=12, axis="X").cyl((0, lc, 0), r * 1.15, r * 1.15, 0.03, seg=14, axis="Y")
    mb.m(CABLE_O).torus((0, lc * 0.3, 0), r * 1.02, r * 0.18, axis="Y", seg=14, rseg=5)
    cylo = mb.obj(f"cyl_{name}", parent=ea, smooth=True)
    mb = MB(CHROME).cyl((0, L * 0.42, 0), r * 0.48, r * 0.48, L * 0.84, seg=10, axis="Y")
    mb.m(JOINT).cyl((0, 0, 0), r * 1.2, r * 1.2, r * 2.0, seg=12, axis="X")
    rod = mb.obj(f"rod_{name}", parent=eb, smooth=True)
    for o, tgt in ((cylo, eb), (rod, ea)):
        c = o.constraints.new("DAMPED_TRACK"); c.target = tgt; c.track_axis = "TRACK_Y"
    pop(cylo, f); pop(rod, f + 5)
    PISTONS.append(name)
    stat("pistons")


def build_hydraulics():
    t0 = T["hydro"] + 8
    k = 0
    for leg in LEGS:
        nm, s = leg["name"], leg["side"]
        piston(f"knee{nm}", leg["hip"], (0, -0.24, -0.35), leg["knee"], (0, -0.2, -0.28), 0.055, t0 + k * 20)
        piston(f"calf{nm}", leg["knee"], (0, 0.24, -0.28), leg["ank"], (0, 0.26, -0.05), 0.05, t0 + 8 + k * 20)
        piston(f"hip{nm}", pelvis, (s * 0.2, 0.26, 0.05), leg["hip"], (s * 0.03, 0.22, -0.4), 0.05, t0 + 14 + k * 20)
        k += 1
    for arm in ARMS:
        nm, s = arm["name"], arm["side"]
        piston(f"elbow{nm}", arm["sh"], (0, 0.18, -0.2), arm["el"], (0, 0.17, -0.22), 0.04, t0 + 50 + k * 12)
        piston(f"deltoid{nm}", chest, (s * 0.62, 0.36, 0.55), arm["sh"], (s * 0.04, 0.16, -0.3), 0.045, t0 + 56 + k * 12)
        k += 1
    for i, (x, y) in enumerate(((-0.3, -0.2), (0.3, -0.2), (-0.3, 0.24), (0.3, 0.24))):
        piston(f"waist{i}", pelvis, (x, y, 0.12), chest, (x * 1.2, y * 1.3, 0.26), 0.045, t0 + 74 + i * 4)
    CUE.append((t0, f"{len(PISTONS)} hydraulic pistons slide in (pneumatic hiss each) until ~{t0 + 90}"))
    # 管線：每節裡面、背包→胸口
    ci = 0
    tc0 = t0 + 70
    for leg in LEGS:
        s = leg["side"]
        for j, (dx, m_) in enumerate(((0.16, CABLE), (0.2, CABLE_O))):
            pts = [Vector((s * dx, 0.1, -0.15)), Vector((s * (dx + 0.06), 0.16, -0.55)), Vector((s * dx, 0.12, -1.0))]
            wire(f"cab_thigh{ci}", pts, 0.018, m_, tc0 + ci * 3, parent=leg["hip"]); ci += 1
        pts = [Vector((s * 0.15, 0.05, -0.15)), Vector((s * 0.2, 0.1, -0.6)), Vector((s * 0.14, 0.12, -1.0))]
        wire(f"cab_shin{ci}", pts, 0.016, CABLE, tc0 + ci * 3, parent=leg["knee"]); ci += 1
    for arm in ARMS:
        s = arm["side"]
        pts = [Vector((s * 0.12, 0.08, -0.1)), Vector((s * 0.17, 0.0, -0.4)), Vector((s * 0.12, -0.08, -0.65))]
        wire(f"cab_arm{ci}", pts, 0.015, CABLE_O, tc0 + ci * 3, parent=arm["sh"]); ci += 1
        pts = [Vector((s * 0.13, 0.1, -0.08)), Vector((s * 0.15, 0.12, -0.4)), Vector((s * 0.1, 0.1, -0.7))]
        wire(f"cab_fore{ci}", pts, 0.014, CABLE, tc0 + ci * 3, parent=arm["el"]); ci += 1
    for j in range(6):    # 背包 → 胸腔頂部的管線束
        x = -0.3 + j * 0.12
        pts = [Vector((x, 0.5, 0.95)), Vector((x * 1.1, 0.25, 1.18 + 0.03 * (j % 2))), Vector((x * 0.8, -0.1, 1.14))]
        wire(f"cab_neck{ci}", pts, 0.022, CABLE_O if j % 2 else CABLE, tc0 + 20 + j * 3, parent=chest); ci += 1
    stat("cable_runs", ci)
    # 螺栓：每個關節一圈
    mb = MB(BRASS)
    for s in (-1, 1):
        for a in range(8):
            ang = 2 * math.pi * a / 8
            mb.bolt((s * (HIPX + 0.17), 0.09 * math.cos(ang), HIPZ + 0.09 * math.sin(ang)), r=0.016, h=0.02, axis="X")
    pop(mb.obj("hip_bolts", parent=pelvis), t0 + 100)
    stat("bolts", 16)


# =====================================================================
#                              4. Armor：白色裝甲、橘色飾條、面板線、標記
# =====================================================================
def panel_lines(mb, pts_list, r=0.008):
    mb.m(PANEL)
    for a, b in pts_list:
        mb.tube(a, b, r, seg=4)


def build_armor():
    t0 = T["armor"] + 4
    CUE.append((t0, "armor plates slam/bolt on, ~1 every 3 frames (metal clunks + impact wrench) until ~" + str(TP - 30)))
    order = []
    # ---- 骨盆：前裙甲、側裙甲、後裙甲 ----
    mb = MB(WHITE).box((0, -0.3, -0.08), (0.46, 0.12, 0.42), bev=0.04, rx=-0.12, taper=(1.2, 1))
    mb.m(RED).box((0, -0.37, -0.02), (0.2, 0.03, 0.14), bev=0.015, rx=-0.12)
    mb.m(ORANGE).box((0, -0.375, -0.02), (0.08, 0.03, 0.05), rx=-0.12)
    order.append((mb.obj("skirt_front", origin=(0, -0.3, 0), parent=pelvis, smooth=True), (0, -1, 0)))
    for s in (-1, 1):
        mb = MB(WHITE).box((s * 0.6, 0.0, -0.14), (0.1, 0.56, 0.46), bev=0.035, ry=s * 0.18)
        mb.m(WHITE2).box((s * 0.65, 0.0, -0.15), (0.03, 0.36, 0.26), bev=0.01, ry=s * 0.18)
        mb.m(BRASS).bolt((s * 0.66, -0.2, 0.02), axis="X").bolt((s * 0.66, 0.2, 0.02), axis="X")
        order.append((mb.obj(f"skirt_side{s}", origin=(s * 0.6, 0, 0), parent=pelvis, smooth=True), (s, 0, 0)))
    mb = MB(WHITE).box((0, 0.3, -0.06), (0.7, 0.1, 0.36), bev=0.035, rx=0.15)
    order.append((mb.obj("skirt_back", origin=(0, 0.3, 0), parent=pelvis, smooth=True), (0, 1, 0)))
    mb = MB(RED).box((0, 0, 0.3), (0.56, 0.44, 0.24), bev=0.05, taper=(1.15, 1.1))     # 腰
    order.append((mb.obj("waist_band", origin=(0, 0, 0.3), parent=pelvis, smooth=True), (0, -1, 0)))
    # ---- 胸甲：駝背駕駛艙 ----
    mb = MB(WHITE)
    mb.box((0, -0.32, 0.9), (1.3, 0.5, 0.5), bev=0.06, rx=0.3)                      # 上胸（往前傾的駝背）
    mb.box((0, -0.44, 0.5), (1.06, 0.2, 0.5), bev=0.05, rx=-0.16, taper=(0.8, 1))  # 下胸（往內收）
    for s in (-1, 1):
        mb.box((s * 0.66, -0.02, 0.62), (0.18, 0.86, 0.9), bev=0.05)                 # 側甲
    panel_lines(mb, [((-0.6, -0.59, 1.0), (0.6, -0.59, 1.0)), ((0, -0.58, 0.74), (0, -0.56, 1.06)),
                     ((-0.76, -0.3, 0.3), (-0.76, 0.3, 0.3)), ((0.76, -0.3, 0.3), (0.76, 0.3, 0.3))])
    mb.m(BRASS)
    for x in (-0.55, -0.35, 0.35, 0.55):
        mb.bolt((x, -0.6, 1.08), r=0.016, h=0.02, axis="Y")
    order.append((mb.obj("chest_plate", origin=(0, -0.4, 0.7), parent=chest, smooth=True), (0, -1, 0)))
    mb = MB(ORANGE)
    for s in (-1, 1):   # 橘色進氣口：外框＋5 片百葉（放在胸側，不排成臉）
        mb.box((s * 0.5, -0.56, 0.84), (0.26, 0.06, 0.3), bev=0.02, rx=0.3, rz=s * 0.35)
        mb.m(VENT).box((s * 0.5, -0.585, 0.84), (0.2, 0.04, 0.24), rx=0.3, rz=s * 0.35)
        mb.m(ORANGE)
        for j in range(6):
            mb.box((s * 0.5, -0.6, 0.75 + j * 0.035), (0.19, 0.02, 0.012), rx=0.8, rz=s * 0.35)
    order.append((mb.obj("chest_vents", origin=(0, -0.6, 0.86), parent=chest), (0, -1, 0)))
    mb = MB(WHITE2).box((0, -0.36, 1.12), (1.0, 0.24, 0.14), bev=0.03)            # 衣領（頭坐在裡面）
    for s in (-1, 1):
        mb.box((s * 0.46, -0.3, 1.2), (0.14, 0.56, 0.3), bev=0.03)
    mb.m(ORANGE).box((0, -0.49, 1.12), (0.7, 0.03, 0.04))
    order.append((mb.obj("collar", origin=(0, -0.38, 1.18), parent=chest, smooth=True), (0, 0, 1)))
    mb = MB(JOINT)          # 胸口核心燈：一顆六角形＋兩側短光條
    mb.cyl((0, -0.56, 0.46), 0.11, 0.11, 0.06, seg=6, axis="Y", rot=Matrix.Rotation(-0.16, 3, "X"))
    mb.m(ORANGE).torus((0, -0.585, 0.46), 0.115, 0.018, axis="Y", seg=6, rseg=4)
    mb.m(CORE).cyl((0, -0.59, 0.46), 0.08, 0.08, 0.03, seg=6, axis="Y", rot=Matrix.Rotation(-0.16, 3, "X"))
    for s in (-1, 1):
        mb.box((s * 0.26, -0.565, 0.36), (0.16, 0.02, 0.025), rx=-0.16)
    order.append((mb.obj("core_lights", origin=(0, -0.58, 0.48), parent=chest, smooth=True), (0, -1, 0)))
    # ---- 頭：低矮楔形感測頭，一條寬面罩（沒有角、沒有臉） ----
    mb = MB(WHITE)
    mb.box((0, -0.06, 0.2), (0.7, 0.58, 0.2), bev=0.05, taper=(0.86, 0.8))
    mb.box((0, -0.3, 0.06), (0.66, 0.14, 0.14), bev=0.035)
    mb.m(WHITE2)
    for s in (-1, 1):
        mb.box((s * 0.38, -0.02, 0.12), (0.08, 0.42, 0.24), bev=0.025)          # 側頰
        mb.cyl((s * 0.43, -0.02, 0.14), 0.07, 0.07, 0.04, seg=18, axis="X")      # 耳罩（圓形感測器）
    mb.m(ORANGE).box((0, -0.12, 0.31), (0.14, 0.42, 0.025), bev=0.008)            # 頭頂橘線（平的，不是角）
    mb.m(PANEL).box((0, 0.1, 0.305), (0.5, 0.015, 0.012))
    order.append((mb.obj("head_shell", origin=(0, -0.06, 0.2), parent=head, smooth=True), (0, 0, 1)))
    mb = MB(JOINT).box((0, -0.375, 0.16), (0.62, 0.04, 0.12), bev=0.012)
    mb.m(VISOR).box((0, -0.395, 0.16), (0.56, 0.02, 0.07), bev=0.008)
    visor = mb.obj("visor", origin=(0, -0.39, 0.16), parent=head)
    order.append((visor, (0, -1, 0)))
    # ---- 背包：雙推進器＋雙排氣管 ----
    mb = MB(WHITE).box((0, 0.12, 0.0), (0.96, 0.44, 0.86), bev=0.06)
    mb.m(WHITE2).box((0, 0.35, 0.0), (0.7, 0.06, 0.6), bev=0.02)
    mb.m(ORANGE).box((0, 0.375, 0.22), (0.5, 0.02, 0.06))
    mb.m(VENT)
    for j in range(4):
        mb.box((0, 0.38, -0.05 - j * 0.07), (0.5, 0.02, 0.03))
    for s in (-1, 1):
        mb.m(FRAMED).cyl((s * 0.3, 0.32, -0.55), 0.13, 0.2, 0.3, seg=20)          # 推進器噴嘴（朝下）
        mb.m(JOINT).cyl((s * 0.3, 0.32, -0.38), 0.12, 0.12, 0.08, seg=20)
        mb.m(WHITE2).cyl((s * 0.36, 0.16, 0.65), 0.08, 0.08, 0.8, seg=16)          # 排氣管
        mb.m(FRAMED).cyl((s * 0.36, 0.16, 1.07), 0.09, 0.07, 0.06, seg=16)
    pack = mb.obj("backpack_shell", parent=backpack, smooth=True)
    order.append((pack, (0, 1, 0)))
    mb = MB(THRUST)
    for s in (-1, 1):
        mb.cyl((s * 0.3, 0.32, -0.69), 0.17, 0.17, 0.01, seg=20)
    order.append((mb.obj("thruster_glow", parent=backpack), (0, 0, -1)))
    # ---- 肩甲：方形大盒＋橘色上緣 ----
    for s in (-1, 1):
        mb = MB(WHITE)
        mb.box((s * (SHX + 0.1), SHY, SHZ + 0.2), (0.62, 0.78, 0.4), bev=0.06, taper=(0.9, 0.92))
        mb.box((s * (SHX + 0.36), SHY, SHZ - 0.06), (0.1, 0.7, 0.42), bev=0.04)
        mb.m(ORANGE).box((s * (SHX + 0.1), SHY, SHZ + 0.405), (0.5, 0.64, 0.025), bev=0.01)
        mb.box((s * (SHX + 0.415), SHY - 0.22, SHZ + 0.05), (0.015, 0.2, 0.08))
        mb.m(PANEL).box((s * (SHX + 0.415), SHY + 0.05, SHZ - 0.05), (0.012, 0.5, 0.012))
        mb.box((s * (SHX + 0.1), SHY - 0.395, SHZ + 0.2), (0.5, 0.012, 0.012))
        mb.m(BRASS)
        for y in (-0.25, 0.0, 0.25):
            mb.bolt((s * (SHX + 0.415), SHY + y, SHZ + 0.14), axis="X")
        order.append((mb.obj(f"pauldron_{'R' if s > 0 else 'L'}", origin=(s * SHX, SHY, SHZ + 0.2), parent=chest, smooth=True), (s, 0, 0.6)))
    # ---- 手臂 ----
    for arm in ARMS:
        nm, s = arm["name"], arm["side"]
        mb = MB(WHITE).box((s * 0.02, 0, -UA / 2), (0.32, 0.36, 0.46), bev=0.05)
        mb.m(PANEL).box((s * 0.18, 0, -UA / 2), (0.012, 0.3, 0.012))
        order.append((mb.obj(f"arm_upper_{nm}", origin=(0, 0, -UA / 2), parent=arm["sh"], smooth=True), (s, 0, 0)))
        mb = MB(WHITE).box((0, -0.01, -FA / 2 - 0.02), (0.4, 0.42, 0.58), bev=0.06, taper=(1.08, 1.08))   # 臂甲（大）
        mb.m(ORANGE).box((s * 0.205, -0.12, -0.2), (0.012, 0.1, 0.05)).box((s * 0.205, -0.12, -0.28), (0.012, 0.1, 0.05))
        mb.m(PANEL).box((0, -0.215, -FA / 2), (0.3, 0.012, 0.012)).box((s * 0.205, 0.08, -FA / 2), (0.012, 0.012, 0.4))
        mb.m(ORANGE).torus((0, 0, -0.02), 0.17, 0.035, seg=24, rseg=8)              # 肘環
        mb.m(BRASS).bolt((s * 0.205, 0.12, -0.12), axis="X").bolt((s * 0.205, 0.12, -0.5), axis="X")
        order.append((mb.obj(f"arm_fore_{nm}", origin=(0, 0, -FA / 2), parent=arm["el"], smooth=True), (s, -0.3, 0)))
        mb = MB(WHITE2).box((s * 0.07, 0, -0.12), (0.04, 0.24, 0.18), bev=0.015)     # 手背甲
        order.append((mb.obj(f"hand_guard_{nm}", origin=(0, 0, -0.12), parent=arm["hand"], smooth=True), (s, 0, 0)))
    # ---- 腿 ----
    for leg in LEGS:
        nm, s = leg["name"], leg["side"]
        mb = MB(WHITE).box((0, -0.06, -0.55), (0.46, 0.44, 0.74), bev=0.07, taper=(1.1, 1.05))
        mb.m(PANEL).box((0, -0.29, -0.55), (0.3, 0.012, 0.012)).box((s * 0.235, -0.1, -0.55), (0.012, 0.012, 0.5))
        mb.m(BRASS).bolt((s * 0.24, -0.2, -0.3), axis="X").bolt((s * 0.24, -0.2, -0.8), axis="X")
        order.append((mb.obj(f"leg_thigh_{nm}", origin=(0, 0, -0.55), parent=leg["hip"], smooth=True), (0, -1, 0)))
        mb = MB(WHITE).box((0, -0.22, -0.02), (0.36, 0.14, 0.34), bev=0.05, rx=-0.15)     # 膝蓋護甲（盾形）
        mb.m(ORANGE).box((0, -0.3, -0.02), (0.26, 0.03, 0.06), rx=-0.15)
        mb.m(ORANGE).cyl((s * 0.18, 0.0, 0.0), 0.12, 0.12, 0.04, seg=24, axis="X")      # 膝側橘色環
        mb.m(JOINT).cyl((s * 0.2, 0.0, 0.0), 0.07, 0.07, 0.03, seg=18, axis="X")
        order.append((mb.obj(f"leg_knee_{nm}", origin=(0, -0.2, 0), parent=leg["knee"], smooth=True), (0, -1, 0)))
        mb = MB(WHITE).box((0, -0.12, -0.55), (0.42, 0.24, 0.78), bev=0.07, taper=(1.15, 1.2))   # 脛甲
        mb.box((0, 0.12, -0.45), (0.38, 0.22, 0.6), bev=0.08, taper=(1.15, 1.0))                # 小腿肚
        mb.m(ORANGE).box((0, -0.245, -0.32), (0.22, 0.02, 0.05), rz=0.0).box((s * 0.1, -0.245, -0.4), (0.03, 0.02, 0.14))
        mb.m(PANEL).box((0, -0.245, -0.72), (0.3, 0.012, 0.012)).box((s * 0.23, 0, -0.6), (0.012, 0.3, 0.012))
        mb.m(ORANGE).cyl((s * 0.2, 0.0, -L2), 0.1, 0.1, 0.04, seg=20, axis="X")
        mb.m(BRASS).bolt((s * 0.23, -0.14, -0.3), axis="X").bolt((s * 0.23, -0.14, -0.85), axis="X")
        order.append((mb.obj(f"leg_shin_{nm}", origin=(0, 0, -0.55), parent=leg["knee"], smooth=True), (0, -1, 0)))
        mb = MB(WHITE).box((0, -0.08, -AH + 0.2), (FOOT_W, 0.5, 0.18), bev=0.05, taper=(0.85, 0.8))
        mb.m(RED).box((0, -TOE + 0.12, -AH + 0.12), (FOOT_W + 0.02, 0.26, 0.16), bev=0.04, taper=(0.9, 0.6))   # 紅色鞋頭
        mb.box((0, HEEL - 0.07, -AH + 0.12), (FOOT_W - 0.04, 0.16, 0.16), bev=0.04)                         # 腳跟
        order.append((mb.obj(f"leg_foot_{nm}", origin=(0, -0.1, -AH + 0.15), parent=leg["ank"], smooth=True), (0, -1, 0.3)))
    # 標記：肩甲上的編號格子、腿側斜紋（用方塊拼）
    for s in (-1, 1):
        mb = MB(ORANGE)
        x = s * (SHX + 0.418)
        for j in range(3):
            mb.box((x, SHY + 0.18 - j * 0.07, SHZ - 0.1), (0.01, 0.045, 0.14 - j * 0.03))
        mb.m(PANEL).cyl((x, SHY - 0.22, SHZ - 0.12), 0.06, 0.06, 0.008, seg=20, axis="X")
        order.append((mb.obj(f"decal_pauldron{s}", origin=(x, SHY, SHZ), parent=chest), (s, 0, 0)))
    n = len(order)
    for i, (o, v) in enumerate(order):
        pop(o, window(t0, TP - 34, i, n), "bolt", vec=v, dist=0.7)
    STATS["armor_pieces"] = n


# =====================================================================
#                              龍門架、地面、城市
# =====================================================================
GANTRY = {}
GX, GY0, GY1, GH = 2.55, -0.5, 1.7, 6.6


def build_gantry():
    t0 = T["frame"]
    steel = mat("gantry_steel", hexc("#5b6168"), rough=0.45, metal=0.8, tex="metal")
    yel = mat("gantry_yellow", hexc("#d39a1c"), rough=0.5, tex="paint")
    haz = mat("hazard", hexc("#d9a21a"), rough=0.5, tex="hazard")
    # 地面墊：混凝土平台＋黃黑邊
    mb = MB(mat("pad", hexc("#6c6e70"), rough=0.7, tex="concrete")).box((0, 0.6, 0.04), (7.0, 5.0, 0.08), bev=0.02)
    mb.m(haz)
    for y in (-1.88, 3.08):
        mb.box((0, y, 0.085), (7.0, 0.22, 0.012))
    pop(mb.obj("gantry_pad", origin=(0, 0.6, 0)), t0 + 2, "rise")
    towers = []
    for s in (-1, 1):
        mb = MB(yel)
        x0, x1 = s * GX, s * (GX + 0.9)
        for x in (x0, x1):
            for y in (GY0, GY1):
                mb.box((x, y, GH / 2), (0.16, 0.16, GH), bev=0.015)
        nr = 11
        mb.m(steel)
        for i in range(nr + 1):
            z = 0.3 + i * (GH - 0.4) / nr
            for (a, b) in (((x0, GY0), (x1, GY0)), ((x0, GY1), (x1, GY1)), ((x1, GY0), (x1, GY1))):
                mb.tube((a[0], a[1], z), (b[0], b[1], z), 0.035, seg=6)
            if i < nr:
                z2 = 0.3 + (i + 1) * (GH - 0.4) / nr
                mb.tube((x1, GY0 if i % 2 else GY1, z), (x1, GY1 if i % 2 else GY0, z2), 0.03, seg=6)
                mb.tube((x0 if i % 2 else x1, GY0, z), (x1 if i % 2 else x0, GY0, z2), 0.03, seg=6)
        # 走道平台＋欄杆
        for z in (2.9, 4.9):
            mb.m(steel).box(((x0 + x1) / 2 - s * 0.35, (GY0 + GY1) / 2, z), (1.6, GY1 - GY0 + 0.2, 0.06))
            mb.m(yel)
            for y in (GY0 - 0.08, GY1 + 0.08):
                mb.tube((x0 - s * 1.1, y, z + 1.0), (x1, y, z + 1.0), 0.025, seg=6)
                mb.tube((x0 - s * 1.1, y, z), (x0 - s * 1.1, y, z + 1.0), 0.025, seg=6)
            mb.tube((x0 - s * 1.1, GY0 - 0.08, z + 1.0), (x0 - s * 1.1, GY1 + 0.08, z + 1.0), 0.025, seg=6)
        towers.append(mb.obj(f"tower{s}", origin=(s * GX, 0.6, 0)))
    for i, o in enumerate(towers):
        pop(o, t0 + 8 + i * 10, "rise")
    # 上方橫樑＋後方框架
    mb = MB(yel).box((0, GY1, GH - 0.1), (2 * GX + 1.0, 0.3, 0.3), bev=0.02).box((0, GY0, GH - 0.1), (2 * GX + 1.0, 0.3, 0.3), bev=0.02)
    mb.box((0, GY1, 3.6), (2 * GX + 1.0, 0.24, 0.24), bev=0.02)
    mb.m(steel)
    for x in range(-5, 6):
        mb.tube((x * 0.48, GY0, GH - 0.1), (x * 0.48, GY1, GH - 0.1), 0.03, seg=6)
    mb.m(haz).box((0, GY0 - 0.155, GH - 0.1), (2 * GX + 0.9, 0.01, 0.22))
    top = mb.obj("gantry_top", origin=(0, 0.6, GH))
    pop(top, t0 + 30)
    # 吊臂與夾爪（通電時收起）：後框 → 背包兩側
    sc.frame_set(1); bpy.context.view_layer.update()
    bp = backpack.matrix_world.translation.copy()
    arms = []
    for s in (-1, 1):
        piv = empty(f"clamp_pivot{s}", loc=(s * 0.62, GY1 - 0.1, bp.z))
        mb = MB(yel).box((0, -(GY1 - 0.1 - bp.y - 0.3) / 2, 0), (0.18, GY1 - 0.1 - bp.y - 0.3, 0.22), bev=0.02)
        mb.m(haz).box((s * 0.092, -(GY1 - 0.1 - bp.y - 0.3) / 2, 0), (0.01, GY1 - 0.1 - bp.y - 0.5, 0.16))
        mb.m(FRAMED).box((0, -(GY1 - 0.1 - bp.y - 0.3) - 0.06, 0), (0.3, 0.14, 0.4), bev=0.02)
        mb.m(steel).cyl((0, 0, 0), 0.14, 0.14, 0.32, seg=16)
        ob = mb.obj(f"clamp_arm{s}", parent=piv)
        pop(ob, t0 + 40 + (s + 1) * 4, "grow")
        arms.append((piv, s))
    # 頂部吊鉤（往下抓住背包頂）
    hoist = empty("hoist", loc=(0, bp.y + 0.12, 0))
    mb = MB(steel).tube((0, 0, GH - 0.2), (0, 0, bp.z + 1.25), 0.04, seg=8)
    mb.m(yel).box((0, 0, bp.z + 1.2), (0.6, 0.2, 0.12), bev=0.02)
    mb.m(FRAMED).box((-0.25, 0, bp.z + 1.08), (0.06, 0.16, 0.2)).box((0.25, 0, bp.z + 1.08), (0.06, 0.16, 0.2))
    hob = mb.obj("hoist_hook", parent=hoist)
    pop(hob, t0 + 50, "grow")
    GANTRY.update(arms=arms, hoist=hoist)
    for piv, s in arms:      # 夾爪與吊鉤：通電後收起
        for f, a in ((1, 0.0), (TP + 40, 0.0), (TP + 64, 1.0)):
            piv.rotation_euler = (0, 0, s * math.radians(96) * a); piv.keyframe_insert("rotation_euler", frame=f)
    for f, z in ((1, 0.0), (TP + 44, 0.0), (TP + 70, 1.6)):
        hoist.location.z = z; hoist.keyframe_insert("location", index=2, frame=f)
    # 臍帶管：塔 → 背包（通電時拔掉收回）
    for i, s in enumerate((-1, 1)):
        p0 = Vector((s * GX, 0.6, 3.6)); p2 = bp + Vector((s * 0.4, 0.2, -0.2))
        wire(f"umbilical{i}", [p0, (p0 + p2) / 2 + Vector((0, 0.2, -0.9)), p2], 0.05, CABLE_O if i else CABLE,
             T["hydro"] + 120 + i * 6, f_len=24, out=TP + 30 + i * 4)
    stat("gantry_parts", 9)
    CUE.append((T["frame"] + 8, "gantry towers rise (steel scaffold clatter)"))


ROADW = 5.0


def build_ground():
    t0 = T["frame"]
    ground = MB(mat("asphalt", hexc("#3e3d42"), rough=0.6, tex="asphalt")).box((0, -12, -0.05), (80, 90, 0.1))
    pop(ground.obj("ground", origin=(0, -12, 0)), t0, "rise")
    # 街道細節在 Walk 層才長出來
    tw = TW - 10
    mb = MB(mat("road_yellow", hexc("#d3a31f"), rough=0.55))
    for x in (-0.09, 0.09):
        y = 6.0
        while y > -55:
            ln = random.uniform(2.5, 5.5)
            mb.box((x, y - ln / 2, 0.004), (0.1, ln, 0.008))
            y -= ln + random.uniform(0.3, 1.5)
    mb.m(mat("road_white", hexc("#bdbab2"), rough=0.6))
    for s in (-1, 1):
        mb.box((s * (ROADW - 0.3), -24, 0.004), (0.12, 60, 0.008))
    lines = mb.obj("road_lines")
    mb = MB(mat("crack", hexc("#18181a"), rough=0.9))
    for i in range(60):
        x0, y0 = random.uniform(-ROADW, ROADW), random.uniform(-50, 8)
        p = Vector((x0, y0, 0.003)); a = random.uniform(0, math.pi)
        for j in range(random.randint(3, 6)):
            a += random.uniform(-0.7, 0.7); ln = random.uniform(0.15, 0.6)
            q = p + Vector((math.cos(a) * ln, math.sin(a) * ln, 0))
            mb.tube(p, q, 0.009, seg=4); p = q
    cracks = mb.obj("road_cracks")
    curb_m = mat("curb", hexc("#8b8a86"), rough=0.75, tex="concrete")
    walk_m = mat("sidewalk", hexc("#77756f"), rough=0.8, tex="concrete")
    mb = MB(curb_m)
    for s in (-1, 1):
        mb.box((s * ROADW, -20, 0.08), (0.25, 66, 0.16), bev=0.02)
        mb.m(walk_m).box((s * (ROADW + 1.4), -20, 0.07), (2.6, 66, 0.14))
        mb.m(curb_m)
    walks = mb.obj("sidewalks", origin=(0, -20, 0))
    pop(lines, tw + 4); pop(cracks, tw + 10, "grow"); pop(walks, tw - 6, "rise")
    stat("road_cracks", 60)


def ruin(idx, side, y0, w, depth, h, t):
    """一棟廢墟：樓板、柱、外牆窗格；頂部參差（每欄樓數不同）、缺角露鋼筋。"""
    conc = mat(f"conc{idx % 4}", hexc(random.choice(["#8a857c", "#7a7f84", "#94887a", "#6f7378"])), rough=0.85, tex="concrete")
    xf = side * (ROADW + 2.8)                 # 正面（臨街）的 x
    xc = xf + side * depth / 2
    yc = y0 + w / 2
    fl = max(2, int(h // 3.2))
    ncol = max(2, int(w // 2.2))
    cw = w / ncol
    col_fl = [fl - (random.randint(0, 2) if random.random() < 0.6 else 0) for _ in range(ncol)]
    mb = MB(conc)
    inner = MB(mat("interior", hexc("#1a1a1d"), rough=0.9))
    reb = MB(mat("rebar", hexc("#4a3426"), rough=0.6, metal=0.6))
    glow = MB(mat("ember_win", hexc("#2a1208"), rough=0.6, emis=hexc("#ff6a1f"), ek=6.0, gate="city", rand_on=True))
    inner.box((xc + side * 0.3, yc, fl * 3.2 / 2), (depth - 1.2, w - 0.6, fl * 3.2))
    for c in range(ncol):
        yy = y0 + (c + 0.5) * cw
        nf = col_fl[c]
        for f in range(nf):
            z = f * 3.2
            mb.box((xf + side * depth / 2, yy, z + 3.1), (depth, cw, 0.22))                # 樓板（臨街露出邊緣）
            mb.box((xf + side * 0.15, y0 + c * cw + 0.18, z + 1.6), (0.3, 0.36, 3.2))       # 柱
            mb.box((xf + side * 0.12, yy, z + 0.45), (0.24, cw - 0.2, 0.9))                 # 窗台下牆
            mb.box((xf + side * 0.12, yy, z + 2.85), (0.24, cw - 0.2, 0.5))                 # 窗上樑
            if random.random() < 0.08:
                glow.box((xf + side * 0.7, yy, z + 1.6), (0.05, cw * 0.6, 1.4))
        top = nf * 3.2
        if nf < fl or random.random() < 0.5:     # 斷掉的頂：鋼筋往上戳
            for k in range(random.randint(2, 5)):
                yb = yy + random.uniform(-cw / 2.5, cw / 2.5)
                reb.tube((xf + side * random.uniform(0.2, 1.5), yb, top), (xf + side * random.uniform(0.0, 1.8), yb + random.uniform(-0.3, 0.3),
                                                                      top + random.uniform(0.5, 1.6)), 0.025, seg=5)
            mb.ico((xf + side * 0.8, yy, top + 0.1), random.uniform(0.35, 0.7), sub=1, sz=(1.3, 1.0, 0.5))
    mb.box((xf + side * 0.15, y0 + w - 0.18, max(col_fl) * 3.2 / 2), (0.3, 0.36, max(col_fl) * 3.2))
    mb.box((xc + side * (depth / 2 - 0.15), yc, max(col_fl) * 3.2 / 2), (0.3, w, max(col_fl) * 3.2))   # 後牆
    for _ in range(random.randint(4, 8)):   # 牆腳瓦礫
        mb.ico((xf - side * random.uniform(0.2, 1.4), y0 + random.uniform(0, w), 0.1), random.uniform(0.2, 0.55),
               sub=1, sz=(1.2, 1.0, 0.6))
    obs = [mb.obj(f"ruin{idx}", origin=(xc, yc, 0)), inner.obj(f"ruin_in{idx}", origin=(xc, yc, 0))]
    if len(reb.bm.verts):
        obs.append(reb.obj(f"ruin_rebar{idx}", origin=(xc, yc, 0)))
    else:
        reb.bm.free()
    if len(glow.bm.verts):
        obs.append(glow.obj(f"ruin_glow{idx}", origin=(xc, yc, 0)))
    else:
        glow.bm.free()
    for o in obs:
        pop(o, t, "rise")
    stat("ruins")
    stat("ruin_floors", sum(col_fl))


def build_city():
    idx = 0
    t0 = TW - 6
    for side in (-1, 1):
        y = 9.0
        while y > -50:
            w = random.uniform(6, 10)
            h = random.uniform(9, 22)
            d = random.uniform(7, 10)
            dist = abs(y - 0)
            ruin(idx, side, y - w, w, d, h, t0 + int(min(110, dist * 2.2)) + random.randint(0, 8))
            idx += 1
            y -= w + random.uniform(0.0, 1.5)
    # 遠方剪影（霧裡）
    mb = MB(mat("far_city", hexc("#5a5560"), rough=0.9))
    for k in range(26):
        x = random.uniform(-40, 40); yy = random.uniform(-80, -60) if random.random() < 0.6 else random.uniform(20, 40)
        if abs(x) < 8 and yy > 0:
            continue
        w = random.uniform(5, 12); hh = random.uniform(18, 45)
        mb.box((x, yy, hh / 2), (w, w, hh))
        if random.random() < 0.5:
            mb.box((x + random.uniform(-2, 2), yy, hh + 2.5), (w * 0.3, w * 0.3, 5))
    pop(mb.obj("far_city", origin=(0, -60, 0)), t0 + 40, "rise")
    CUE.append((t0, f"{idx} ruined buildings rise from the street in a wave (deep rumble) until ~{t0 + 118}"))


def build_street_props():
    t0 = TW + 10
    items = []
    rust = mat("car_rust", [hexc("#5a3a2a"), hexc("#3a3f44"), hexc("#6b5a3a"), hexc("#2f3a40")], rough=0.7, metal=0.3, tex="rand")
    glass = mat("car_glass", hexc("#101216"), rough=0.1, metal=0.2)
    for i, (x, y, rz) in enumerate(((-3.6, -9.0, 0.25), (3.2, -17.0, -0.4), (-3.2, -24.0, 0.1), (3.8, 4.5, 0.15), (-2.5, -34.0, 0.6))):
        mb = MB(rust).box((0, 0, 0.55), (1.8, 4.2, 0.6), bev=0.12)
        mb.box((0, 0.3, 1.05), (1.6, 2.0, 0.5), bev=0.12, taper=(0.9, 0.75))
        mb.m(glass).box((0, -0.68, 1.05), (1.5, 0.05, 0.36), rx=0.6)
        mb.m(RUBBER)
        for dx in (-0.82, 0.82):
            for dy in (-1.3, 1.3):
                mb.cyl((dx, dy, 0.3), 0.3, 0.3, 0.22, seg=14, axis="X")
        bm = mb.bm
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=bm.verts[:])
        bmesh.ops.translate(bm, vec=Vector((x, y, 0)), verts=bm.verts[:])
        items.append(mb.obj(f"car{i}", origin=(x, y, 0), smooth=True))
    bar_m = mat("barrier", hexc("#b8b4aa"), rough=0.8, tex="concrete")
    red_m = mat("barrier_red", hexc("#a8322a"), rough=0.6)
    for i, (x, y, rz) in enumerate(((-3.9, -19, 0.2), (-2.7, -19.6, -0.1), (2.2, -29, 0.4), (4.3, -6.0, 1.4), (-4.2, 1.5, 1.6))):
        mb = MB(bar_m).box((0, 0, 0.3), (0.6, 1.8, 0.6), taper=(0.4, 1.0), bev=0.03)
        mb.m(red_m).box((0, 0, 0.48), (0.26, 1.81, 0.1))
        bm = mb.bm
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=bm.verts[:])
        bmesh.ops.translate(bm, vec=Vector((x, y, 0)), verts=bm.verts[:])
        items.append(mb.obj(f"barrier{i}", origin=(x, y, 0)))
    pole_m = mat("lamp_pole", hexc("#3b3f44"), rough=0.5, metal=0.7)
    for i, (s, y, lean) in enumerate(((1, -4.0, 0.0), (-1, -12.0, 0.35), (1, -20.0, 0.12), (-1, -28.0, 0.0), (1, -36.0, -0.5))):
        x = s * (ROADW + 0.5)
        mb = MB(pole_m).cyl((0, 0, 3.0), 0.08, 0.1, 6.0, seg=10).tube((0, 0, 5.9), (-s * 1.4, 0, 6.2), 0.05, seg=6)
        mb.box((-s * 1.5, 0, 6.15), (0.5, 0.22, 0.12), bev=0.02)
        bm = mb.bm
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(lean, 3, "Y" if s > 0 else "X"), verts=bm.verts[:])
        bmesh.ops.translate(bm, vec=Vector((x, y, 0)), verts=bm.verts[:])
        items.append(mb.obj(f"streetlamp{i}", origin=(x, y, 0)))
    deb = mat("debris", [hexc("#77736c"), hexc("#5b5852"), hexc("#3a3836")], rough=0.85, tex="rand")
    for i in range(14):
        x = random.uniform(-ROADW + 0.5, ROADW - 0.5); y = random.uniform(-40, 6)
        if abs(x) < 1.6 and -9 < y < 2:      # 機甲走的路線不放
            continue
        mb = MB(deb)
        for j in range(random.randint(2, 5)):
            mb.box((x + random.uniform(-0.6, 0.6), y + random.uniform(-0.6, 0.6), 0.08), (random.uniform(0.2, 0.6), random.uniform(0.2, 0.5), random.uniform(0.1, 0.25)),
                   rz=random.uniform(0, 3), rx=random.uniform(-0.3, 0.3))
        items.append(mb.obj(f"debris{i}", origin=(x, y, 0)))
    # 警示燈（城市層的紅色小光點）
    beacon = mat("beacon", hexc("#300808"), rough=0.3, emis=hexc("#ff2a1a"), ek=18.0, gate="city", rand_on=True)
    for i, (x, y, z) in enumerate(((-3.9, -19, 0.62), (2.2, -29, 0.62), (GX + 0.45, 0.6, GH + 0.15), (-GX - 0.45, 0.6, GH + 0.15))):
        mb = MB(beacon).ico((x, y, z), 0.09, sub=2)
        items.append(mb.obj(f"beacon{i}", origin=(x, y, z), smooth=True))
    items.sort(key=lambda o: -o.location.y)
    for i, o in enumerate(items):
        pop(o, window(t0, t0 + 110, i, len(items)), "drop")
    stat("street_props", len(items))
    CUE.append((t0, f"{len(items)} street props drop in (cars, barriers, lamps, debris: thuds) until ~{t0 + 110}"))


# ---------- 蒸氣、腳步揚塵 ----------
PUFF_M = None


def puff_mat():
    global PUFF_M
    if PUFF_M:
        return PUFF_M
    m = bpy.data.materials.new("steam")
    m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = (0.85, 0.84, 0.86, 1); bs.inputs["Roughness"].default_value = 1.0
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.0
    except Exception:
        pass
    oi = N.new("ShaderNodeObjectInfo")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 6
    tc = N.new("ShaderNodeTexCoord"); L.new(tc.outputs["Object"], nz.inputs["Vector"])
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.85
    nm_ = N.new("ShaderNodeMapRange"); nm_.inputs["From Min"].default_value = 0.38; nm_.inputs["From Max"].default_value = 0.68
    L.new(nz.outputs["Fac"], nm_.inputs["Value"])
    a1 = N.new("ShaderNodeMath"); a1.operation = "MULTIPLY"
    L.new(oi.outputs["Alpha"], a1.inputs[0]); L.new(nm_.outputs["Result"], a1.inputs[1])
    a2 = N.new("ShaderNodeMath"); a2.operation = "MULTIPLY"; a2.use_clamp = True
    inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    L.new(lw.outputs["Facing"], inv.inputs[1])
    L.new(a1.outputs[0], a2.inputs[0]); L.new(inv.outputs[0], a2.inputs[1])
    tr = N.new("ShaderNodeBsdfTransparent")
    tl = N.new("ShaderNodeBsdfTranslucent"); tl.inputs["Color"].default_value = (0.8, 0.8, 0.82, 1)
    em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (0.75, 0.76, 0.8, 1); em.inputs["Strength"].default_value = 0.25
    soft = N.new("ShaderNodeAddShader")       # 柔和雲霧：半透光＋一點自發光，不要有球體高光和暗面
    L.new(tl.outputs[0], soft.inputs[0]); L.new(em.outputs[0], soft.inputs[1])
    mx = N.new("ShaderNodeMixShader")
    L.new(a2.outputs[0], mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(soft.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], out.inputs["Surface"])
    try:
        m.surface_render_method = "BLENDED"
    except Exception:
        pass
    PUFF_M = m
    return m


def puff(name, loc, f, life=30, r0=0.1, r1=0.7, rise=0.8, parent=None, a0=0.9, flat=False):
    mb = MB(puff_mat()).ico((0, 0, 0), 1.0, sub=2, sz=(1, 1, 0.35 if flat else 1))
    ob = mb.obj(name, smooth=True, parent=parent)
    ob.location = loc
    ob.color = (1, 1, 1, 0); ob.keyframe_insert("color", frame=f - 1)
    ob.scale = (0.001,) * 3; ob.keyframe_insert("scale", frame=f - 1)
    for df, k, a in ((0, 0.0, a0), (life * 0.3, 0.55, a0 * 0.8), (life, 1.0, 0.0)):
        rr = lerp(r0, r1, 1 - (1 - k) ** 2)
        ob.scale = (rr, rr, rr); ob.keyframe_insert("scale", frame=f + df)
        ob.location = Vector(loc) + Vector((0, 0, rise * k)); ob.keyframe_insert("location", frame=f + df)
        ob.color = (1, 1, 1, a); ob.keyframe_insert("color", frame=f + df)
    ob.keyframe_insert("scale", frame=f + life + 1)
    ob.scale = (0.001,) * 3; ob.keyframe_insert("scale", frame=f + life + 2)
    stat("puffs")
    return ob


def build_steam():
    ts = TP + 34
    for s in (-1, 1):   # 背包兩支排氣管＋推進器
        for j in range(3):
            puff(f"steam_stack{s}{j}", (s * 0.36, 0.16, 1.15), ts + j * 7, life=40, r0=0.08, r1=0.6, rise=1.4, parent=backpack, a0=0.85)
        puff(f"steam_thr{s}", (s * 0.3, 0.32, -0.75), ts + 4, life=34, r0=0.12, r1=0.7, rise=-0.3, parent=backpack, a0=0.7)
    for leg in LEGS:    # 膝蓋旁洩壓
        for j in range(2):
            puff(f"steam_knee{leg['name']}{j}", (leg['side'] * 0.3, 0.05, -0.05), ts + 12 + j * 6, life=28, r0=0.05, r1=0.38,
                 rise=0.3, parent=leg["knee"], a0=0.75)
    CUE.append((ts, "steam vents blast from exhaust stacks, thrusters and knees (pressure-release hiss) until ~" + str(ts + 50)))


# =====================================================================
#                         動畫：身體軌跡、步態、IK
# =====================================================================
U0, U1 = TP + 70, TP + 120              # 從低頭垂手 → 站起來
TSTOP = TF + 12
S = {}
acc = 0.0
for f in range(1, TE + 60):
    v = V_MAX * sstep(TW, TW + 36, f) * (1 - sstep(TSTOP - 40, TSTOP, f)) if TW <= f <= TSTOP else 0.0
    acc += v
    S[f] = acc
WALK_DIST = S[TE]


def speed(f):
    return S.get(f, WALK_DIST) - S.get(f - 1, 0.0)


def body(f):
    """骨盆世界位置與旋轉（XYZ）。前方是 -Y。"""
    z = lerp(Z_SLUMP, Z_STAND, sstep(U0, U1, f))
    x = y = rx = ry = rz = 0.0
    if f >= TW - 10:
        z = lerp(Z_STAND, Z_WALK, sstep(TW - 10, TW + 20, f))
    if f >= TW:
        y = -S.get(f, WALK_DIST)
        k = min(1.0, speed(f) / V_MAX)
        c = (f - TW) / TC
        z += -0.045 * k * math.cos(4 * math.pi * (c - 0.2))
        x = 0.075 * k * math.sin(2 * math.pi * (c - 0.45))
        ry = math.radians(2.5) * k * math.sin(2 * math.pi * (c - 0.45))
        rz = math.radians(4.0) * k * math.sin(2 * math.pi * (c - 0.2))
    if f >= TSTOP - 10:   # 停下、重心落定、呼吸
        st = sstep(TSTOP - 10, TSTOP + 16, f)
        z = lerp(z, Z_STAND - 0.04, st) + 0.01 * math.sin((f - TSTOP) * 0.1) * st
    return Vector((x, y, z)), Euler((rx, ry, rz), "XYZ")


def chest_rot(f):
    hunch = lerp(0.36, 0.24, sstep(U0, U1, f))
    rz = 0.0; rx = hunch
    if f >= TW:
        k = min(1.0, speed(f) / V_MAX)
        c = (f - TW) / TC
        rz = -math.radians(6.0) * k * math.sin(2 * math.pi * (c - 0.2))
        rx += math.radians(3.0) * k
    if TP + 20 <= f < U0:     # 通電時一陣抖動
        rx += 0.01 * math.sin(f * 2.3) * (1 - sstep(U0 - 10, U0, f))
    if f >= FLARE - 20:       # 爆亮前挺胸
        rx -= 0.06 * sstep(FLARE - 20, FLARE, f)
    return Euler((rx, 0, rz), "XYZ")


def home(leg, f):
    y = -S.get(int(round(f)), WALK_DIST) if f >= TW else 0.0
    n = leg["neutral"]
    return Vector((n.x, n.y + y, AH))


def planted(leg, k):
    o = 0.5 * leg["group"]
    f_land = TW + (k + SW - o) * TC
    if f_land <= TW:
        return home(leg, TW)
    return home(leg, f_land + (1 - SW) * TC / 2)


def foot_target(leg, f):
    """(腳踝世界座標, 腳的俯仰角, 是否在空中)。"""
    if f < TW:
        return home(leg, TW), 0.0, False
    o = 0.5 * leg["group"]
    c = (f - TW) / TC + o
    k = math.floor(c); u = c - k
    if u < SW:
        a, b = planted(leg, k - 1), planted(leg, k)
        dist = (b - a).length
        if dist < 0.01:
            return b.copy(), 0.0, False
        t = u / SW
        te = 0.5 - 0.5 * math.cos(math.pi * t)
        p = a.lerp(b, te)
        p.z = AH + min(0.42, 0.12 + 0.3 * dist) * math.sin(math.pi * t) ** 0.8
        pitch = 0.34 * math.sin(math.pi * t) * (1 - 1.8 * t) * min(1.0, dist / 1.0)
        return p, pitch, True
    return planted(leg, k), 0.0, False


def lift_for_pitch(p, pitch):
    """腳尖／腳跟不可以穿地：抬高腳踝。"""
    zt = -TOE * math.sin(pitch) - AH * math.cos(pitch)
    zh = HEEL * math.sin(pitch) - AH * math.cos(pitch)
    need = -min(zt, zh)
    if p.z < need:
        p = p.copy(); p.z = need
    return p


def solve_leg(leg, target, pitch, M_pel):
    Mh = M_pel @ Matrix.Translation((leg["side"] * HIPX, 0, HIPZ))
    d = Mh.inverted() @ target
    roll = math.atan2(-d.x, -d.z)
    w = math.hypot(d.x, d.z)
    fy = d.y
    D = math.hypot(fy, w)
    Dc = min(max(D, 0.3), L1 + L2 - 1e-3)
    phi = math.atan2(fy, w)
    al = math.acos(max(-1.0, min(1.0, (L1 * L1 + Dc * Dc - L2 * L2) / (2 * L1 * Dc))))
    a1 = phi - al
    a2 = math.atan2(fy - L1 * math.sin(a1), w - L1 * math.cos(a1))
    R_ank = M_pel.to_3x3() @ Matrix.Rotation(roll, 3, "Y") @ Matrix.Rotation(a2, 3, "X")
    R_des = Matrix.Rotation(M_pel.to_euler("XYZ").z * 0.5, 3, "Z") @ Matrix.Rotation(pitch, 3, "X")
    loc_e = (R_ank.inverted() @ R_des).to_euler("XYZ", leg["prev"])
    leg["prev"] = loc_e
    return roll, a1, a2, loc_e, abs(D - Dc)


FOOTFALLS = []


def arm_pose(arm, f):
    """肩（俯仰、外展）、肘、手指彎曲 0..1。"""
    s = arm["side"]
    slump = 1 - sstep(U0, U1, f)
    pitch = 0.05 + 0.25 * slump
    abd = s * 0.08
    elbow = -0.25 - 0.1 * slump
    curl = 0.25 + 0.15 * slump
    if TP + 40 <= f < TW:      # 通電後握拳兩次（測試手指）
        g = math.exp(-((f - (TP + 95)) / 7) ** 2) + math.exp(-((f - (TP + 118)) / 6) ** 2)
        curl += 0.7 * g
        elbow -= 0.35 * g
    if f >= TW:
        k = min(1.0, speed(f) / V_MAX)
        c = (f - TW) / TC
        sw = math.cos(2 * math.pi * (c - SW - 0.12))
        pitch += 0.32 * k * sw * (-1 if s < 0 else 1)
        elbow += -0.18 * k * (0.5 + 0.5 * sw * (-1 if s < 0 else 1))
    if f >= TSTOP - 10:
        st = sstep(TSTOP - 10, TSTOP + 20, f)
        pitch = lerp(pitch, 0.05, st); elbow = lerp(elbow, -0.32, st)
    if f >= FLARE - 24:        # 爆亮時雙拳握緊、手肘微收
        g = sstep(FLARE - 24, FLARE - 4, f)
        curl = lerp(curl, 1.0, g); elbow -= 0.25 * g; abd += s * 0.06 * g
    return pitch, abd, elbow, curl


def head_rot(f, cam_pos=None):
    """回傳頭的「世界」偏航與俯仰（正值＝往下看）；之後再換成相對胸腔的旋轉，轉頭時面罩不會歪。"""
    yaw = 0.0; pitch = lerp(0.55, 0.08, sstep(U0 - 10, U1 + 10, f))
    if TP + 40 <= f < TW:        # 開機掃描：左右看
        yaw = 0.35 * math.sin((f - TP - 40) * 0.05) * sstep(TP + 40, TP + 60, f) * (1 - sstep(TW - 20, TW, f))
    if f >= TW:
        pitch += 0.08
    if f >= TSTOP + 20 and cam_pos is not None:   # 轉頭看鏡頭
        hw = head.matrix_world.translation
        d = cam_pos - hw
        want = math.atan2(d.x, -d.y)             # 從 -Y 量起的偏航（往 +X 為正，繞 Z 正轉）
        tilt = math.atan2(-d.z, math.hypot(d.x, d.y))
        k = sstep(TSTOP + 20, TSTOP + 52, f)
        yaw = lerp(yaw, max(-1.1, min(1.1, want)), k)
        pitch = lerp(pitch, max(-0.1, min(0.45, tilt * 0.8)), k)
    return yaw, pitch


def head_local(yaw_w, pitch_w):
    Rc = chest.matrix_world.to_3x3().normalized()
    body_yaw = Rc.to_euler("XYZ").z
    R_des = Matrix.Rotation(body_yaw + yaw_w, 3, "Z") @ Matrix.Rotation(pitch_w, 3, "X")
    return (Rc.inverted() @ R_des).to_euler("XYZ")


CAMP = {}


def animate():
    frames = sorted(set(list(range(1, TP, 4)) + list(range(TP, TE + 1))))
    max_err = 0.0
    air_prev = {}
    CUE.append((TP + 40, "gantry clamps unlock and swing away, hoist hook lifts (heavy servo + latch clunk) until ~" + str(TP + 70)))
    CUE.append((U0, "mecha straightens up out of its slump (rising hydraulic groan) until ~" + str(U1)))
    for f in frames:
        loc, rot = body(f)
        pelvis.location = loc; pelvis.rotation_euler = rot
        pelvis.keyframe_insert("location", frame=f); pelvis.keyframe_insert("rotation_euler", frame=f)
        chest.rotation_euler = chest_rot(f); chest.keyframe_insert("rotation_euler", frame=f)
        Mp = Matrix.LocRotScale(loc, rot, None)
        for leg in LEGS:
            p, pitch, air = foot_target(leg, f)
            p = lift_for_pitch(p, pitch)
            roll, a1, a2, fe, err = solve_leg(leg, p, pitch, Mp)
            max_err = max(max_err, err)
            leg["hip"].rotation_euler = (a1, roll, 0); leg["hip"].keyframe_insert("rotation_euler", frame=f)
            leg["knee"].rotation_euler = (a2 - a1, 0, 0); leg["knee"].keyframe_insert("rotation_euler", frame=f)
            leg["ank"].rotation_euler = fe; leg["ank"].keyframe_insert("rotation_euler", frame=f)
            if TW <= f <= TSTOP + 10:
                if air_prev.get(leg["name"]) and not air:
                    FOOTFALLS.append((f, leg["name"], (p.x, p.y)))
                air_prev[leg["name"]] = air
        for arm in ARMS:
            pitch, abd, elbow, curl = arm_pose(arm, f)
            arm["sh"].rotation_euler = (pitch, abd, 0); arm["sh"].keyframe_insert("rotation_euler", frame=f)
            arm["el"].rotation_euler = (elbow, 0, 0); arm["el"].keyframe_insert("rotation_euler", frame=f)
            arm["wr"].rotation_euler = (0.1, 0, 0); arm["wr"].keyframe_insert("rotation_euler", frame=f)
            s = arm["side"]
            for fg in arm["fingers"]:
                if fg["thumb"]:
                    fg["e"].rotation_euler = (-0.5 * curl * (1 if fg["j"] == 0 else 1.3), 0, 0)
                else:
                    fg["e"].rotation_euler = (0, s * (0.35 + 1.0 * curl) * (0.8 if fg["j"] == 0 else 1.0), 0)
                fg["e"].keyframe_insert("rotation_euler", frame=f)
    STATS["ik_max_reach_error_m"] = round(max_err, 4)
    STATS["walk_distance_m"] = round(WALK_DIST, 2)
    # 揚塵：每個腳步一圈
    for i, (f, nm, (x, y)) in enumerate(FOOTFALLS):
        puff(f"dust{i}", (x, y - 0.1, 0.05), f, life=26, r0=0.2, r1=1.1, rise=0.15, a0=0.55, flat=True)
    CUE.append((TW, f"walk: {len(FOOTFALLS)} heavy footfalls at frames " + ",".join(str(f) for f, _, _ in FOOTFALLS)))


def check_feet():
    worst_slide, lowest = 0.0, 9.0
    prev = {}
    for f in range(TW, TSTOP + 30):
        sc.frame_set(f)
        for leg in LEGS:
            Ma = leg["ank"].matrix_world
            pts = [Ma @ Vector((x, y, -AH)) for x in (-FOOT_W / 2, FOOT_W / 2) for y in (-TOE, HEEL)]
            lowest = min(lowest, min(p.z for p in pts))
            a = Ma.translation.copy()
            if a.z <= AH + 0.002 and leg["name"] in prev and prev[leg["name"]].z <= AH + 0.002:
                worst_slide = max(worst_slide, (a - prev[leg["name"]]).length)
            prev[leg["name"]] = a
    STATS["planted_foot_max_slide_m_per_frame"] = round(worst_slide, 5)
    STATS["sole_lowest_z_m"] = round(lowest, 4)


# ---------- 建場景 ----------
build_frame()
build_limbs()
build_hydraulics()
build_armor()
build_ground()
build_city()
build_street_props()
build_steam()
animate()
build_gantry()

CUE += [(T["frame"] + 20, "inner skeleton struts click together"), (T["mat"], "materials ripple out from the chest (shimmer)"),
        (TSTOP, "mecha halts, weight settles (heavy hydraulic sigh)"), (TSTOP + 20, "head servo turns toward camera (whirr)"),
        (FLARE - 24, "fists clench (ratchet)")]

# ---------- 燈光 ----------
world = bpy.data.worlds.new("dusk"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
studio = WN.new("ShaderNodeValToRGB"); e = studio.color_ramp.elements
e[0].position, e[0].color = 0.45, (*hexc("#3a3f48"), 1); e[1].position, e[1].color = 0.75, (*hexc("#14171c"), 1)
dusk = WN.new("ShaderNodeValToRGB"); e = dusk.color_ramp.elements
e[0].position, e[0].color = 0.48, (*hexc("#d9a6a0"), 1); e[1].position, e[1].color = 0.8, (*hexc("#4a3f5e"), 1)
el = e.new(0.58); el.color = (*hexc("#b48a9c"), 1)
WL.new(sp.outputs["Z"], studio.inputs["Fac"]); WL.new(sp.outputs["Z"], dusk.inputs["Fac"])
mixw = WN.new("ShaderNodeMix"); mixw.data_type = "RGBA"
WL.new(studio.outputs["Color"], mixw.inputs["A"]); WL.new(dusk.outputs["Color"], mixw.inputs["B"]); WL.new(mixw.outputs["Result"], bg.inputs["Color"])
for f, v in ((1, 0.0), (TP + 60, 0.0), (TW + 60, 1.0)):
    mixw.inputs["Factor"].default_value = v; mixw.inputs["Factor"].keyframe_insert("default_value", frame=f)
for f, v in ((1, 0.6), (TP, 0.6), (TW + 60, 0.9)):
    bg.inputs["Strength"].default_value = v; bg.inputs["Strength"].keyframe_insert("default_value", frame=f)
world.mist_settings.start = 5.0; world.mist_settings.depth = 55.0; world.mist_settings.falloff = "QUADRATIC"

# 主光：工作室頂光 → 黃昏低角度暖光（從後左方，打出輪廓）
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(3)
for f, en, col, d in ((1, 1.9, (1.0, 0.97, 0.94), (0.45, 0.6, -0.65)), (TP + 60, 1.9, (1.0, 0.97, 0.94), (0.45, 0.6, -0.65)),
                      (TW + 60, 3.2, hexc("#ffb08a"), (0.35, -0.85, -0.38)), (TE, 3.2, hexc("#ffb08a"), (0.35, -0.85, -0.38))):
    sun.data.energy = en; sun.data.keyframe_insert("energy", frame=f)
    sun.data.color = col; sun.data.keyframe_insert("color", frame=f)
    sun.rotation_euler = Vector(d).to_track_quat("-Z", "Y").to_euler(); sun.keyframe_insert("rotation_euler", frame=f)
# 補光（冷色）＋背後輪廓光
fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", "SUN")); sc.collection.objects.link(fill)
fill.data.color = hexc("#9fb0ff"); fill.data.angle = math.radians(20)
fill.rotation_euler = Vector((-0.5, 0.7, -0.5)).to_track_quat("-Z", "Y").to_euler()
for f, en in ((1, 0.8), (TW, 0.8), (TW + 60, 0.55)):
    fill.data.energy = en; fill.data.keyframe_insert("energy", frame=f)
rim = bpy.data.objects.new("rim", bpy.data.lights.new("rim", "SPOT")); C_WORLD.objects.link(rim)
rim.data.spot_size = math.radians(50); rim.data.spot_blend = 0.6; rim.data.color = hexc("#ffcfb0")
trk = rim.constraints.new("TRACK_TO"); trk.target = chest; trk.track_axis = "TRACK_NEGATIVE_Z"; trk.up_axis = "UP_Y"
rim.parent = pelvis; rim.location = (-2.5, 5.0, 4.0)
rim.data.energy = 1800
# 面罩藍光
vl = bpy.data.lights.new("visor_light", "POINT"); vl.color = hexc("#4aa8ff"); vl.shadow_soft_size = 0.1
try:
    vl.use_shadow = False
except Exception:
    pass
vlo = bpy.data.objects.new("visor_light", vl); C_WORLD.objects.link(vlo); vlo.parent = head; vlo.location = (0, -0.75, 0.16)
for f, v in EYE_KEYS:
    vl.energy = 35.0 * v; vl.keyframe_insert("energy", frame=f)
stat("lights", 5)

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.sensor_width = 36
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tcn = cam.constraints.new("TRACK_TO"); tcn.target = tgt; tcn.track_axis = "TRACK_NEGATIVE_Z"; tcn.up_axis = "UP_Y"
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.focus_object = tgt
cam.data.clip_end = 300
sc.camera = cam
SHAKE = [f for f, _, _ in FOOTFALLS]


def cam_at(f):
    """(相機位置, 注視點, 焦距)。主體在畫面中上方：注視點略低於主體中心。"""
    if f < TW:
        keys = [(1, (4.6, -6.4, 3.4), (0, 0.2, 1.7), 26), (T["limbs"], (-4.0, -5.8, 2.2), (0, 0.1, 1.7), 27),
                (T["hydro"], (-4.7, -2.7, 1.4), (0.0, 0.0, 1.7), 26), (T["hydro"] + 100, (-4.1, -3.5, 1.9), (0.0, 0.0, 1.9), 26), (T["armor"], (-3.4, -5.2, 2.9), (0, 0, 2.0), 26),
                (T["mat"], (3.8, -5.8, 1.6), (0, 0, 1.9), 27), (TP, (1.4, -5.6, 0.8), (0, -0.2, 2.2), 26),
                (TW - 30, (1.2, -6.0, 0.7), (0, -0.2, 2.1), 26), (TW, (1.2, -7.4, 0.7), (0, -0.5, 1.9), 28)]
        for (fa, pa, ta_, la), (fb, pb, tb, lb) in zip(keys, keys[1:]):
            if fa <= f <= fb:
                e = sstep(fa, fb, f)
                return Vector(pa).lerp(Vector(pb), e), Vector(ta_).lerp(Vector(tb), e), lerp(la, lb, e)
        return Vector(keys[-1][1]), Vector(keys[-1][2]), keys[-1][3]
    bl, _ = body(f)
    if f < TF:
        k = sstep(TW, TF, f)
        pos = Vector((lerp(1.2, 2.2, k), lerp(-7.4, -13.4, k), lerp(0.7, 0.75, k)))
        t = Vector((bl.x * 0.4, bl.y - 0.3, lerp(1.9, 1.8, k)))
        return pos, t, lerp(28, 27, k)
    # Final：繞到正前方偏左的低角度英雄鏡頭，最後慢慢推近
    c = Vector((0, -WALK_DIST, 0))
    p_start = Vector((2.2, -13.4, 0.75)) - c
    a0 = math.atan2(p_start.y, p_start.x); a1 = math.radians(-108)
    k = sstep(TF, TE - 30, f)
    a = lerp(a0, a1, k)
    rad = lerp(p_start.length, 5.7, k) - 0.45 * sstep(TE - 110, TE, f)
    pos = c + Vector((math.cos(a) * rad, math.sin(a) * rad, lerp(0.75, 0.6, k)))
    t = Vector((lerp(bl.x * 0.4, 0, k), bl.y - 0.2, lerp(1.8, 1.55, k)))
    return pos, t, lerp(27, 26, k)


for f in list(range(1, TW, 4)) + list(range(TW, TE + 1, 2)):
    p_, t_, l_ = cam_at(f)
    if TW <= f <= TSTOP + 10:    # 腳步落地時鏡頭震一下
        sh = sum(math.exp(-((f - g) / 2.5) ** 2) * math.sin((f - g) * 2.2) for g in SHAKE if -2 <= f - g <= 10)
        p_ = p_ + Vector((0, 0, 0.025 * sh))
    cam.location = p_; cam.keyframe_insert("location", frame=f)
    tgt.location = t_; tgt.keyframe_insert("location", frame=f)
    cam.data.lens = l_; cam.data.keyframe_insert("lens", frame=f)
for f_, v_ in ((1, 6.0), (TP, 6.0), (TW, 4.0), (TE, 3.2)):
    cam.data.dof.aperture_fstop = v_; cam.data.keyframe_insert("dof.aperture_fstop", frame=f_)

# 頭：看鏡頭（要相機與身體的關鍵格都打好再算）
for f in list(range(1, TP, 4)) + list(range(TP, TE + 1, 2)):
    sc.frame_set(f)
    head.rotation_euler = head_local(*head_rot(f, cam.matrix_world.translation.copy()))
    head.keyframe_insert("rotation_euler", frame=f)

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
vlay = sc.view_layers[0]
vlay.use_pass_mist = True
try:
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
    sc.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N_ = ng.nodes
    rl = N_.new("CompositorNodeRLayers"); go_ = N_.new("NodeGroupOutput")
    img = rl.outputs["Image"]
    if P.get("fog", True):
        # 霧：Mist 通道 × 霧量（Walk 層才濃起來）→ 混成黃昏霧色
        fogk = N_.new("ShaderNodeMath"); fogk.operation = "MULTIPLY"; fogk.use_clamp = True
        ng.links.new(rl.outputs["Mist"], fogk.inputs[0])
        for f, v in ((1, 0.25), (TW - 20, 0.25), (TW + 80, 0.92), (TE, 0.92)):
            fogk.inputs[1].default_value = v; fogk.inputs[1].keyframe_insert("default_value", frame=f)
        rgb = N_.new("CompositorNodeRGB")
        fogc = N_.new("ShaderNodeMix"); fogc.data_type = "RGBA"
        ng.links.new(rgb.outputs[0], fogc.inputs["A"])
        rgb.outputs[0].default_value = (*hexc("#1c2026"), 1)
        rgb2 = N_.new("CompositorNodeRGB"); rgb2.outputs[0].default_value = (*hexc("#a8899a"), 1)
        ng.links.new(rgb2.outputs[0], fogc.inputs["B"])
        for f, v in ((1, 0.0), (TP + 60, 0.0), (TW + 60, 1.0)):
            fogc.inputs["Factor"].default_value = v; fogc.inputs["Factor"].keyframe_insert("default_value", frame=f)
        mix = N_.new("ShaderNodeMix"); mix.data_type = "RGBA"
        ng.links.new(fogk.outputs[0], mix.inputs["Factor"]); ng.links.new(img, mix.inputs["A"]); ng.links.new(fogc.outputs["Result"], mix.inputs["B"])
        img = mix.outputs["Result"]
    if P.get("bloom", True):
        gl_ = N_.new("CompositorNodeGlare")
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.0), ("Strength", 0.5), ("Size", 0.6), ("Clamp", True), ("Maximum", 20.0)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(img, gl_.inputs["Image"]); img = gl_.outputs["Image"]
    ng.links.new(img, go_.inputs[0])
    r.use_compositing = True
except Exception as ex:
    print("compositor 失敗：", ex)

if P.get("check", True):
    check_feet()
STATS["footfalls"] = len(FOOTFALLS)
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "cues": sorted(CUE), "footfalls": [(f, n) for f, n, _ in FOOTFALLS]},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "mecha_walker.blend"))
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
        print("RENDER_SEC", fr, round(time.time() - t0, 2))
print("DONE")
