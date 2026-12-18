"""彈珠台機器：全程式生成、一層一層長出來，最後彈珠真的在軌道上跑、升降輪把彈珠送回頂端、骨牌一路倒下（逐層搭建短片用，動畫片型）。
做法沿用 world_cat_street.py（mat() 黏土→材質掃過（這支改成由下往上掃）、pop() 彈出、bmesh 合併零件、EEVEE + AgX + Bloom、逐格渲 f%04d.png）。
動畫：整條彈珠路徑（滑槽→螺旋塔→陡降→垂直迴圈→平台→漏斗→接球彎→回程軌）先取樣成 1 cm 一點的折線，
每顆彈珠用「沿軌道的一維動力學」算速度：a = -G·t_z - 摩擦(c1·v + c2·v²)，G = 5/7·g（滾動球），
彈珠中心永遠在軌道底板上方一個半徑（不穿模），旋轉角速度 = (n × v)/r（純滾動）；排隊時彼此不重疊。
升降輪 8 個杯子，杯子轉到最低點把等待的彈珠接走、轉到最高點放到滑槽。骨牌用逐塊的倒下角速度＋接觸約束（後一塊靠在前一塊背面）。
層：1 Base → 2 Tracks → 3 Mechanism → 4 Details → 5 Materials → 6 Run → 7 Finale → 8 Final
用法：Blender -b --factory-startup -noaudio -P world_marble_run.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct step resume save_blend raytrace
"""
import bpy, bmesh, math, random, json, sys, os
from mathutils import Vector, Matrix, Quaternion

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(5)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
FPS = 24
F0, F1 = P.get("frames", [1, 1260])
sc.frame_start, sc.frame_end = F0, F1

T = {"base": 1, "tracks": 110, "mech": 255, "details": 385, "mat": 505, "run": 625, "finale": 925, "final": 1060, "end": 1260}
T.update(P.get("timeline", {}))
END = T["end"]
STATS = {}
R_M = 0.065          # 彈珠半徑
ZTOP = 3.75          # 材質掃描的頂


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


def hexc(h):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def coll(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


C_WORLD = coll("machine")


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


# ---------- 全域控制值 ----------
def value_group(name):
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
    v = ng.nodes.new("ShaderNodeValue")
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(v.outputs[0], out.inputs[0])
    return ng, v


G_WIPE, V_WIPE = value_group("WIPE_T")      # 材質由下往上掃：z < 值 的地方換成真材質
G_NEON, V_NEON = value_group("NEON")        # 霓虹電源：0 關 → 1 開，結尾閃到 3


def key_value(v, pairs, interp=None):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


key_value(V_WIPE, [(1, -0.3), (T["mat"], -0.3), (T["run"] - 15, ZTOP + 0.4)])

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def mat(name, col, rough=0.5, metal=0.0, emis=None, ek=0.0, tex=None, glass=False, coat=0.0):
    """真材質＋黏土材質混合（掃描值決定顯示哪一個）；發光強度乘霓虹電源值。"""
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
        real.inputs["Coat Weight"].default_value = coat
        real.inputs["Coat Roughness"].default_value = 0.08
    col_sock = real.inputs["Base Color"]
    if tex == "wood":
        geo = N.new("ShaderNodeNewGeometry")
        mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 0.25)
        L.new(geo.outputs["Position"], mp.inputs["Vector"])
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "RINGS"; wv.rings_direction = "Z"
        wv.inputs["Scale"].default_value = 7.0; wv.inputs["Distortion"].default_value = 3.0
        wv.inputs["Detail"].default_value = 1.5; wv.inputs["Detail Scale"].default_value = 0.8
        L.new(mp.outputs["Vector"], wv.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.2, (*[c * 0.78 for c in col], 1)
        e[1].position, e[1].color = 0.8, (*col, 1)
        L.new(wv.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.04
        L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "table":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 40; nz.inputs["Detail"].default_value = 4
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.4, (*[c * 0.8 for c in col], 1)
        e[1].position, e[1].color = 0.65, (*[min(1, c * 1.2) for c in col], 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
    else:
        col_sock.default_value = (*col, 1)
    if glass:
        real.inputs["Transmission Weight"].default_value = 1.0
        real.inputs["IOR"].default_value = 1.5
        for attr in ("use_raytrace_refraction",):
            try:
                setattr(m, attr, True)
            except Exception:
                pass
    if emis is not None:
        real.inputs["Emission Color"].default_value = (*emis, 1)
        pw = gnode(nt, G_NEON)
        k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = ek
        L.new(pw.outputs[0], k.inputs[0]); L.new(k.outputs[0], real.inputs["Emission Strength"])
    clay = N.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); clay.inputs["Roughness"].default_value = 0.85
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    wipe = gnode(nt, G_WIPE)
    mr = N.new("ShaderNodeMath"); mr.operation = "SUBTRACT"
    L.new(wipe.outputs[0], mr.inputs[0]); L.new(sep.outputs["Z"], mr.inputs[1])
    cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.use_clamp = True; cl.inputs[1].default_value = 6.0
    L.new(mr.outputs[0], cl.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(cl.outputs[0], mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


WOOD = hexc("#eabf80")
RED, BLUE, GREEN, YELLOW = hexc("#e3432f"), hexc("#2c5fe0"), hexc("#79c043"), hexc("#f3c331")
NEON_PINK, NEON_CYAN = hexc("#ff2fb4"), hexc("#29d9ff")


# ---------- 幾何小工具 ----------
def bm_obj(name, bm, material, smooth_=False, origin=None, sharp=None, coll_=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
    ob = bpy.data.objects.new(name, me)
    if origin is not None:
        ob.location = origin
    me.materials.append(material)
    if smooth_:
        me.shade_smooth()
        if sharp:
            try:
                me.set_sharp_from_angle(angle=math.radians(sharp))
            except Exception:
                pass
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


def _verts_after(bm, n0):
    bm.verts.ensure_lookup_table()
    return [bm.verts[i] for i in range(n0, len(bm.verts))]


def rbox(bm, c, s, bev=0.012, rot=None):
    """倒角方塊：c 中心、s 尺寸、rot 旋轉矩陣（3x3）。"""
    bm.verts.ensure_lookup_table(); n0 = len(bm.verts)
    r = bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(s), verts=r["verts"])
    if bev > 0:
        es = list({e for v in r["verts"] for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=r["verts"] + es, offset=min(bev, min(s) * 0.45), segments=2, affect="EDGES", profile=0.5)
    vs = _verts_after(bm, n0)
    if rot is not None:
        bmesh.ops.transform(bm, matrix=Matrix(rot).to_4x4(), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def cyl(bm, c, r1, r2, h, seg=24, axis="Z", rot=None):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    vs = res["verts"]
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    if rot is not None:
        bmesh.ops.transform(bm, matrix=Matrix(rot).to_4x4(), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def rod(bm, a, b, r, seg=10):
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


def torus(bm, c, R, r, axis="Z", seg=48, rseg=10):
    ring = []; vs = []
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
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    return vs


def lathe(bm, c, prof, seg=48, closed=False):
    """prof: [(rho, z)]，繞 Z 軸轉一圈。"""
    rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        rings.append([bm.verts.new((c[0] + r * math.cos(a), c[1] + r * math.sin(a), c[2] + z)) for r, z in prof])
    n = len(prof)
    for i in range(seg):
        for j in range(n - 1 + (1 if closed else 0)):
            j2 = (j + 1) % n
            bm.faces.new((rings[i][j], rings[(i + 1) % seg][j], rings[(i + 1) % seg][j2], rings[i][j2]))


def stadium(cx, cy, hx, hy, n=20):
    """跑道形（長邊沿 X）的外框點，半圓半徑 = hy。"""
    pts = []
    straight = hx - hy
    for i in range(n + 1):
        a = -math.pi / 2 + math.pi * i / n
        pts.append((cx + straight + hy * math.cos(a), cy + hy * math.sin(a)))
    for i in range(n + 1):
        a = math.pi / 2 + math.pi * i / n
        pts.append((cx - straight + hy * math.cos(a), cy + hy * math.sin(a)))
    return pts


def prism(bm, pts, z0, z1, bev=0.0):
    n0 = len(bm.verts)
    bot = [bm.verts.new((x, y, z0)) for x, y in pts]
    top = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(list(reversed(bot))); bm.faces.new(top)
    n = len(pts)
    for i in range(n):
        bm.faces.new((bot[i], bot[(i + 1) % n], top[(i + 1) % n], top[i]))
    if bev > 0:
        bm.edges.ensure_lookup_table()
        es = [e for e in bm.edges if e.verts[0] in top + bot and e.verts[1] in top + bot
              and ((e.verts[0] in top) == (e.verts[1] in top))]
        bmesh.ops.bevel(bm, geom=es, offset=bev, segments=3, affect="EDGES", profile=0.5)


def gear(bm, c, R, teeth, th, axis="X", tooth_h=0.05, hole=0.03):
    """平齒輪（法線沿 X）：外框鋸齒＋擠出厚度。"""
    pts = []
    for i in range(teeth):
        a0 = 2 * math.pi * i / teeth
        da = 2 * math.pi / teeth
        for f, rr in ((0.0, R), (0.18, R + tooth_h), (0.5, R + tooth_h), (0.68, R)):
            a = a0 + f * da
            pts.append((rr * math.cos(a), rr * math.sin(a)))
    n0 = len(bm.verts)
    bot = [bm.verts.new((-th / 2, x, y)) for x, y in pts]
    top = [bm.verts.new((th / 2, x, y)) for x, y in pts]
    bm.faces.new(bot); bm.faces.new(list(reversed(top)))
    n = len(pts)
    for i in range(n):
        bm.faces.new((bot[(i + 1) % n], bot[i], top[i], top[(i + 1) % n]))
    vs = bot + top
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


# ---------- 長出來的動畫 ----------
def pop(ob, f, kind="grow", dur=13):
    f = int(f)
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 1.6), (8, 0.0), (12, 0.08), (15, 0.0)):
            ob.location.z = z + dz; ob.keyframe_insert("location", index=2, frame=f + df)
        return
    s0 = (1, 1, 0.001) if kind == "rise" else (0.001, 0.001, 0.001)
    k1, k2 = int(dur * 0.55), int(dur * 0.77)
    for df, s in ((-1, s0), (0, s0), (k1, None), (k2, None), (dur, (1, 1, 1))):
        if s is None:
            k = 1.08 if df == k1 else 0.97
            s = (1, 1, k) if kind == "rise" else (k, k, k)
        ob.scale = s
        ob.keyframe_insert("scale", frame=f + df)
    ob.scale = (1, 1, 1)


def window(t0, t1, i, n):
    return t0 + (t1 - t0) * (i / max(1, n - 1))


def _fcurves(ob, data=None):
    idb = data if data is not None else ob
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except AttributeError:
        return [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]


def bake(ob, path, frames, values, interp="LINEAR"):
    """一次寫入大量關鍵格：values[i] 是第 i 格的向量（或純量）。"""
    vec = isinstance(values[0], (tuple, list, Vector, Quaternion))
    dim = len(values[0]) if vec else 1
    for k in range(dim):
        ob.keyframe_insert(path, index=k if vec else -1, frame=frames[0])
    fcs = [fc for fc in _fcurves(ob) if fc.data_path == path]
    for fc in fcs:
        k = fc.array_index
        kp = fc.keyframe_points
        kp.clear()
        kp.add(len(frames))
        co = []
        for f, v in zip(frames, values):
            co += [f, (v[k] if vec else v)]
        kp.foreach_set("co", co)
        kp.foreach_set("interpolation", [1 if interp == "LINEAR" else 0] * len(frames))
        fc.update()


# ======================================================================
#  彈珠路徑（從升降輪頂的滑槽開始，到升降輪底的閘門結束）
# ======================================================================
UP = Vector((0, 0, 1))
WX = 1.30            # 升降輪杯子中心的 x
WGATE = 1.14         # 杯口外（等待點／放出點）的 x
WZC, WR = 1.80, 1.05  # 升降輪中心高度、杯子半徑
SP_R, SP_Z0, SP_Z1, SP_TURNS = 0.72, 2.74, 1.86, 2.0
FUN_C = Vector((-1.2, -0.45, 0.0))
FUN_RH, FUN_RR, FUN_ZR, FUN_A = 0.10, 0.42, 1.125, math.radians(20)
FUN_ZH = FUN_ZR - (FUN_RR - FUN_RH) * math.tan(FUN_A)
LOOP_B = Vector((-0.62, SP_R, 1.30)); LOOP_RHO = 0.17; LOOP_SHIFT = -0.2


def hermite(p0, t0, p1, t1, n, k=1.0):
    p0, p1 = Vector(p0), Vector(p1)
    L = (p1 - p0).length * k
    m0, m1 = Vector(t0).normalized() * L, Vector(t1).normalized() * L
    out = []
    for i in range(n + 1):
        u = i / n
        h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
        out.append(h00 * p0 + h10 * m0 + h01 * p1 + h11 * m1)
    return out


def catmull(pts, t0, t1, n_per=40):
    pts = [Vector(p) for p in pts]
    out = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        ta = Vector(t0) if i == 0 else (pts[i + 1] - pts[i - 1]) * 0.5
        tb = Vector(t1) if i == len(pts) - 2 else (pts[i + 2] - pts[i]) * 0.5
        seg = (b - a).length
        ma = ta.normalized() * seg; mb = tb.normalized() * seg
        for j in range(n_per + (1 if i == len(pts) - 2 else 0)):
            u = j / n_per
            h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
            out.append(h00 * a + h10 * ma + h01 * b + h11 * mb)
    return out


def fun_point(rho, th):
    zs = FUN_ZH + (rho - FUN_RH) * math.tan(FUN_A)
    rad = Vector((math.cos(th), math.sin(th), 0))
    surf = FUN_C + rad * rho + Vector((0, 0, zs))
    nrm = Vector((-math.sin(FUN_A) * rad.x, -math.sin(FUN_A) * rad.y, math.cos(FUN_A)))
    return surf + nrm * R_M, nrm


SEGS = []   # (name, points, normals or None, track, friction)


def seg(name, pts, nrm=None, track=True, fric=1.0):
    SEGS.append((name, pts, nrm, track, fric))


def build_path():
    top = Vector((WGATE, 0.0, WZC + WR))
    sp0 = Vector((SP_R * math.cos(math.pi / 2), SP_R * math.sin(math.pi / 2), SP_Z0))
    seg("chute", hermite(top, (-1, 0, 0), sp0, (-1, 0, 0), 60, k=1.1))
    n = 600; A = 2 * math.pi * SP_TURNS
    spiral = []
    for i in range(n + 1):
        a = math.pi / 2 + A * i / n
        spiral.append(Vector((SP_R * math.cos(a), SP_R * math.sin(a), SP_Z0 + (SP_Z1 - SP_Z0) * i / n)))
    seg("spiral", spiral)
    sp1 = spiral[-1]
    seg("drop", hermite(sp1, (-1, 0, 0), LOOP_B, (-1, 0, 0), 60), fric=0.5)
    loop, ln = [], []
    C0 = LOOP_B + Vector((0, 0, LOOP_RHO))
    for i in range(181):
        u = 2 * math.pi * i / 180
        sh = LOOP_SHIFT * (u - math.sin(u)) / (2 * math.pi)
        p = LOOP_B + Vector((-LOOP_RHO * math.sin(u), sh, LOOP_RHO * (1 - math.cos(u))))
        loop.append(p)
        c = C0 + Vector((0, sh, 0))
        ln.append((c - p).normalized())
    seg("loop", loop, ln, fric=0.5)
    ent, _ = fun_point(0.40, math.pi)
    seg("runout", hermite(loop[-1], (-1, 0, 0), ent, (0, -1, -0.02), 80, k=1.0))
    fun, fn = [], []
    TURNS = 2.25; m = 400
    for i in range(m + 1):
        u = i / m
        rho = 0.40 + (0.12 - 0.40) * u
        th = math.pi + 2 * math.pi * TURNS * u
        p, nn = fun_point(rho, th); fun.append(p); fn.append(nn)
    seg("funnel", fun, fn, track=False, fric=0.22)
    t_end = (fun[-1] - fun[-2]).normalized()
    hole = FUN_C + Vector((0, 0, FUN_ZH - 0.13))
    seg("fall", hermite(fun[-1], t_end, hole, (0, 0, -1), 30, k=0.8), track=False, fric=0.2)
    r0 = FUN_C + Vector((0.32, -0.04, FUN_ZH - 0.27))
    seg("catch", hermite(hole, (0, 0, -1), r0, (1, 0, -0.12), 30, k=0.9))
    gate = Vector((WGATE, 0.0, WZC - WR))
    seg("return", catmull([r0, (-0.25, -0.66, 0.86), (0.72, -0.5, 0.80), gate], (1, 0, -0.12), (1, 0, -0.03), 50))


build_path()


def resample(segs, ds=0.01):
    raw, rn, rt, rf, rname = [], [], [], [], []
    for name, pts, nrm, track, fric in segs:
        for i, p in enumerate(pts):
            if raw and (p - raw[-1]).length < 1e-6:
                continue
            raw.append(p); rn.append(nrm[i] if nrm else None); rt.append(track); rf.append(fric); rname.append(name)
    cum = [0.0]
    for a, b in zip(raw, raw[1:]):
        cum.append(cum[-1] + (b - a).length)
    L = cum[-1]
    N = int(L / ds) + 1
    Ps, Ns, Ts, Fs, TRK, NM = [], [], [], [], [], []
    j = 0
    for i in range(N + 1):
        s = min(L, i * ds)
        while j < len(cum) - 2 and cum[j + 1] < s:
            j += 1
        u = (s - cum[j]) / max(1e-9, cum[j + 1] - cum[j])
        Ps.append(raw[j].lerp(raw[j + 1], u))
        Fs.append(rf[j]); TRK.append(rt[j] and rt[j + 1]); NM.append(rname[j])
        Ns.append(rn[j] if rn[j] is not None else None)
    for i in range(len(Ps)):
        a, b = Ps[max(0, i - 1)], Ps[min(len(Ps) - 1, i + 1)]
        Ts.append((b - a).normalized())
    prev = UP
    for i in range(len(Ps)):
        t = Ts[i]
        n = Ns[i] if Ns[i] is not None else UP
        n = n - t * n.dot(t)
        if n.length < 0.2:
            n = prev - t * prev.dot(t)
        n.normalize(); Ns[i] = n; prev = n
    return dict(P=Ps, N=Ns, T=Ts, F=Fs, TRK=TRK, NAME=NM, L=Ps and (len(Ps) - 1) * ds, ds=ds)


PATH = resample(SEGS)
STATS["path_len_m"] = round(PATH["L"], 2)

# 骨牌終場用的金色彈珠路徑
GOLD_S = Vector((0.42, -0.86, 0.36 + R_M))
GOLD_DIR = Vector((0.42, -1.0, 0)).normalized()
gp = hermite(GOLD_S, (GOLD_DIR.x, GOLD_DIR.y, -0.05), Vector((0.86, -1.82, R_M)), (GOLD_DIR.x, GOLD_DIR.y, 0), 60)
gp2 = [gp[-1] + GOLD_DIR * (0.5 * i / 20) for i in range(1, 21)]
GSEGS = [("gold", gp + gp2, None, True, 1.0)]
GPATH = resample(GSEGS)


def path_at(PT, s):
    ds = PT["ds"]
    x = max(0.0, min(PT["L"], s)) / ds
    i = min(int(x), len(PT["P"]) - 2)
    u = x - i
    p = PT["P"][i].lerp(PT["P"][i + 1], u)
    t = PT["T"][i].lerp(PT["T"][i + 1], u).normalized()
    n = PT["N"][i].lerp(PT["N"][i + 1], u).normalized()
    return p, t, n, PT["F"][i]


# ======================================================================
#  模擬：彈珠＋升降輪
# ======================================================================
G = 5.4            # 5/7 g（場景單位）
C1, C2 = 0.12, 0.16
SUB = 10
NCUP = 8
OMEGA = 2 * math.pi / (NCUP * 16) * FPS   # 每 16 格一個杯子經過底部（rad/s）
DELTA = math.radians(14)
GAP = 2 * R_M + 0.004
NMARB = 8
MARB_COLS = [hexc(c) for c in ("#2f6bff", "#ff5a2a", "#36d17a", "#ff2fb4", "#ffd23f", "#9b5cff", "#18d0d8", "#ff3b3b")]


def wheel_pos(phi, x):
    return Vector((x, WR * math.sin(phi), WZC - WR * math.cos(phi)))


def cup_x(phi):
    if phi < DELTA:
        return WGATE + (WX - WGATE) * smooth(phi / DELTA)
    if phi > math.pi - DELTA:
        return WX - (WX - WGATE) * smooth((phi - (math.pi - DELTA)) / DELTA)
    return WX


def simulate():
    t_run = T["run"]
    frames = list(range(t_run - 40, END + 1))
    marbles = []
    s_sp = PATH["NAME"].index("spiral") * PATH["ds"]
    for k in range(NMARB):   # 一半在回程軌排隊、一半直接放在螺旋上
        s0 = PATH["L"] - k * GAP if k < NMARB // 2 else s_sp + 0.3 + (k - NMARB // 2) * 2.0
        marbles.append(dict(state="track", s=s0, v=0.0, q=Quaternion(), cup=None, phi=0.0,
                            pos=[], rot=[], laps=0))
    theta = -0.05
    W_THETA = {}
    cup_busy = [None] * NCUP
    dt = 1.0 / FPS / SUB
    min_normal = 99.0
    seg_t = {}
    for f in frames:
        if f >= t_run:
            for _ in range(SUB):
                tt = (f - t_run) / FPS
                om = OMEGA * smooth(tt / 2.0)
                prev_theta = theta
                theta += om * dt
                for k in range(NCUP):   # 杯子經過最低點（相位跨過 2π 的倍數）
                    a0 = (prev_theta + 2 * math.pi * k / NCUP) % (2 * math.pi)
                    a1 = (theta + 2 * math.pi * k / NCUP) % (2 * math.pi)
                    if a1 < a0 and cup_busy[k] is None:
                        waiting = [m for m in marbles if m["state"] == "wait"]
                        if waiting:
                            m = waiting[0]; m["state"] = "wheel"; m["cup"] = k; cup_busy[k] = m
                            m["phi0"] = theta + 2 * math.pi * k / NCUP - a1
                # 輪上的彈珠
                for m in marbles:
                    if m["state"] == "wheel":
                        m["phi"] = theta + 2 * math.pi * m["cup"] / NCUP - m["phi0"]
                        m["q"] = Quaternion((1, 0, 0), om * dt) @ m["q"]
                        if m["phi"] >= math.pi:
                            clear = all(not (o["state"] == "track" and o["s"] < GAP) for o in marbles)
                            if clear:
                                cup_busy[m["cup"]] = None
                                m.update(state="track", s=0.0, v=0.35, cup=None, laps=m["laps"] + 1)
                            else:
                                m["phi"] = math.pi
                # 軌道上的彈珠
                trk = sorted([m for m in marbles if m["state"] in ("track", "wait")], key=lambda m: -m["s"])
                for i, m in enumerate(trk):
                    if m["state"] == "wait":
                        continue
                    p, t, n, fr = path_at(PATH, m["s"])
                    v = m["v"]
                    a = -G * t.z - fr * (C1 * v + C2 * v * v)
                    v = max(0.04, v + a * dt)
                    ds_ = v * dt
                    s_new = m["s"] + ds_
                    if i > 0:
                        ahead = trk[i - 1]
                        lim = ahead["s"] - GAP
                        if s_new > lim:
                            s_new = max(m["s"], lim); v = min(v, ahead["v"] if ahead["state"] != "wait" else 0.0)
                    if s_new >= PATH["L"]:
                        s_new = PATH["L"]; v = 0.0; m["state"] = "wait"
                    real = s_new - m["s"]
                    m["s"], m["v"] = s_new, v
                    if real > 0:
                        w_axis = n.cross(t)
                        m["q"] = Quaternion(w_axis, real / R_M) @ m["q"]
                    nm = PATH["NAME"][min(len(PATH["NAME"]) - 1, int(m["s"] / PATH["ds"]))]
                    if nm == "loop":
                        # 迴圈：軌道支撐力要 > 0（N/m = v²κ + g·n_z）
                        i0 = int(m["s"] / PATH["ds"])
                        pa, pb, pc = PATH["P"][i0 - 3], PATH["P"][i0], PATH["P"][min(i0 + 3, len(PATH["P"]) - 1)]
                        kap = ((pa - 2 * pb + pc) / (0.03 ** 2)).length
                        min_normal = min(min_normal, v * v * kap + G * 1.4 * n.z)
                    if m is marbles[0] and m["laps"] == 1:
                        seg_t.setdefault(nm, f)
        W_THETA[f] = theta
        for m in marbles:
            m["q"].normalize()
            if m["state"] == "wheel":
                pos = wheel_pos(m["phi"], cup_x(m["phi"]))
            else:
                p, t, n, _ = path_at(PATH, m["s"])
                pos = p
            m["pos"].append(pos.copy())
            q = m["q"].copy()
            if m["rot"] and q.dot(m["rot"][-1]) < 0:
                q.negate()
            m["rot"].append(q)
    print("SIM min loop normal accel", round(min_normal, 2), "segment entry frames (lap1):", seg_t)
    STATS["loop_min_normal"] = round(min_normal, 2)
    STATS["lap1_segments"] = seg_t
    STATS["laps"] = [m["laps"] for m in marbles]
    return frames, marbles, W_THETA


SIM_FRAMES, MARBLES, W_THETA = simulate()


def gold_sim():
    t0 = T["finale"] + 14
    s, v, q = 0.0, 0.0, Quaternion()
    pos, rot, frames = [], [], []
    hit = None
    for f in range(T["run"] - 40, END + 1):
        if f >= t0 and hit is None:
            for _ in range(SUB):
                p, t, n, fr = path_at(GPATH, s)
                a = -G * t.z - fr * (C1 * v + C2 * v * v)
                v = max(0.04, v + a / FPS / SUB)
                ds_ = v / FPS / SUB
                if s + ds_ >= GPATH["L"]:
                    ds_ = GPATH["L"] - s; hit = f
                s += ds_
                q = Quaternion(n.cross(t), ds_ / R_M) @ q
                if hit:
                    break
        p, t, n, _ = path_at(GPATH, s)
        if hit is not None and f > hit:   # 撞到第一塊骨牌：反彈一點點後停下
            k = min(1.0, (f - hit) / 8)
            p = p - GPATH["T"][-1] * (0.025 * math.sin(k * math.pi / 2))
        pos.append(p); q.normalize(); rot.append(q.copy()); frames.append(f)
    print("GOLD hit frame", hit)
    return frames, pos, rot, hit


GOLD_FRAMES, GOLD_POS, GOLD_ROT, GOLD_HIT = gold_sim()
STATS["domino_hit_frame"] = GOLD_HIT


# ======================================================================
#  建模
# ======================================================================
def build_table():
    bm = bmesh.new()
    lathe(bm, (0, 0, 0), [(0.0, 0.0), (4.6, 0.0), (4.66, -0.04), (4.66, -0.14), (4.6, -0.18), (0.0, -0.18)], seg=96)
    ob = bm_obj("table", bm, mat("table", hexc("#17181c"), rough=0.42, tex="table", coat=0.15), smooth_=True, sharp=50)
    pop(ob, T["base"], "rise")


def build_base():
    m_blue = mat("blue", BLUE, rough=0.32, coat=0.5)
    m_green = mat("green", GREEN, rough=0.4, coat=0.4)
    bm = bmesh.new(); prism(bm, stadium(0, 0, 2.15, 1.25, 24), 0.0, 0.12, bev=0.03)
    base = bm_obj("base_blue", bm, m_blue, smooth_=True, sharp=40)
    bm = bmesh.new(); prism(bm, stadium(0, 0, 2.05, 1.15, 24), 0.12, 0.16, bev=0.012)
    top = bm_obj("base_green", bm, m_green, smooth_=True, sharp=40)
    pop(base, T["base"] + 8, "rise"); pop(top, T["base"] + 18, "rise")
    # 霓虹邊條
    bm = bmesh.new()
    pts = stadium(0, 0, 2.165, 1.265, 24)
    prism(bm, pts, 0.045, 0.075)
    neon = bm_obj("base_neon", bm, mat("neon_cyan", [c * 0.3 for c in NEON_CYAN], emis=NEON_CYAN, ek=9.0), origin=(0, 0, 0.06))
    pop(neon, T["details"] + 70)
    # 中央塔：4 根木柱＋底座＋頂蓋＋圓錐
    m_wood = mat("wood", WOOD, rough=0.55, tex="wood")
    m_red = mat("red", RED, rough=0.35, coat=0.5)
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        bm = bmesh.new(); rbox(bm, (0.12 * sx, 0.12 * sy, 1.58), (0.075, 0.075, 2.84), bev=0.012)
        post = bm_obj(f"post{i}", bm, m_wood, smooth_=True, sharp=40, origin=(0.12 * sx, 0.12 * sy, 0.16))
        pop(post, T["base"] + 30 + i * 5, "rise", dur=18)
    bm = bmesh.new(); cyl(bm, (0, 0, 0.2), 0.34, 0.32, 0.08, seg=40)
    foot = bm_obj("tower_foot", bm, m_red, smooth_=True, sharp=40, origin=(0, 0, 0.16)); pop(foot, T["base"] + 24)
    bm = bmesh.new(); cyl(bm, (0, 0, 3.04), 0.36, 0.36, 0.08, seg=48)
    cap = bm_obj("tower_cap", bm, m_blue, smooth_=True, sharp=40, origin=(0, 0, 3.0)); pop(cap, T["base"] + 56)
    bm = bmesh.new(); cyl(bm, (0, 0, 3.36), 0.42, 0.02, 0.56, seg=48); ico(bm, (0, 0, 3.68), 0.07, sub=3)
    cone = bm_obj("tower_roof", bm, m_red, smooth_=True, sharp=50, origin=(0, 0, 3.08)); pop(cone, T["base"] + 64)
    # 升降輪的藍色立柱
    bm = bmesh.new()
    rbox(bm, (1.56, -0.13, 1.0), (0.12, 0.1, 1.7), bev=0.02); rbox(bm, (1.56, 0.13, 1.0), (0.12, 0.1, 1.7), bev=0.02)
    rbox(bm, (1.56, 0, 1.86), (0.14, 0.42, 0.14), bev=0.025)
    up = bm_obj("wheel_upright", bm, m_blue, smooth_=True, sharp=40, origin=(1.56, 0, 0.16)); pop(up, T["base"] + 72, "rise", dur=18)
    bm = bmesh.new(); rbox(bm, (1.56, 0, 0.21), (0.4, 0.6, 0.1), bev=0.025)
    upf = bm_obj("upright_foot", bm, m_red, smooth_=True, sharp=40, origin=(1.56, 0, 0.16)); pop(upf, T["base"] + 68)


TRACK_PROFILE = None


def u_profile(W=0.1, t=0.022, Tb=0.032, H=0.072, c=0.008):
    r = R_M
    return [(-W, -r - Tb + c), (-W + c, -r - Tb), (W - c, -r - Tb), (W, -r - Tb + c), (W, -r + H - c), (W - c, -r + H),
            (W - t + c, -r + H), (W - t, -r + H - c), (W - t, -r), (-W + t, -r), (-W + t, -r + H - c), (-W + t - c, -r + H),
            (-W + c, -r + H), (-W, -r + H - c)]


def sweep(bm, Ps, Ns, Ts, prof, closed=True, cap=True):
    rings = []
    for p, n, t in zip(Ps, Ns, Ts):
        b = t.cross(n).normalized()
        rings.append([bm.verts.new(p + b * u + n * v) for u, v in prof])
    k = len(prof)
    for a, c in zip(rings, rings[1:]):
        for j in range(k if closed else k - 1):
            j2 = (j + 1) % k
            bm.faces.new((a[j], c[j], c[j2], a[j2]))
    if cap and closed:
        bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    return rings


def track_ranges(PT):
    """把要建軌道的取樣點切成連續區段。"""
    out, cur = [], []
    for i, ok in enumerate(PT["TRK"]):
        if ok:
            cur.append(i)
        elif cur:
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return out


def build_tracks():
    m_wood = mat("wood", WOOD, rough=0.55, tex="wood")
    STEP = 3
    chunks = []
    for rng in track_ranges(PATH):
        idx = rng[::STEP]
        if idx[-1] != rng[-1]:
            idx.append(rng[-1])
        CH = 9   # 每段幾個環
        for c0 in range(0, len(idx) - 1, CH):
            sub = idx[c0:c0 + CH + 1]
            if len(sub) < 2:
                continue
            bm = bmesh.new()
            sweep(bm, [PATH["P"][i] for i in sub], [PATH["N"][i] for i in sub], [PATH["T"][i] for i in sub], u_profile())
            o = PATH["P"][sub[0]]
            ob = bm_obj(f"track{len(chunks):03d}", bm, m_wood, smooth_=True, sharp=35, origin=o)
            chunks.append(ob)
    for i, ob in enumerate(chunks):
        pop(ob, window(T["tracks"] + 4, T["mech"] - 30, i, len(chunks)), dur=8)
    stat("track_chunks", len(chunks))
    # 漏斗（車削）
    m_yel = mat("yellow", YELLOW, rough=0.3, coat=0.5)
    prof = []
    for i in range(13):
        rho = FUN_RH + (FUN_RR - FUN_RH) * i / 12
        prof.append((rho, FUN_ZH + (rho - FUN_RH) * math.tan(FUN_A)))
    prof += [(FUN_RR + 0.03, FUN_ZR + 0.012), (FUN_RR + 0.05, FUN_ZR - 0.02), (FUN_RR + 0.03, FUN_ZR - 0.05)]
    prof += [(rho + 0.0, z - 0.035) for rho, z in reversed(prof[:13])]
    bm = bmesh.new(); lathe(bm, (FUN_C.x, FUN_C.y, 0), prof, seg=64)
    fun = bm_obj("funnel", bm, m_yel, smooth_=True, sharp=60, origin=(FUN_C.x, FUN_C.y, FUN_ZH))
    pop(fun, T["tracks"] + 100, dur=16)
    bm = bmesh.new(); torus(bm, (FUN_C.x, FUN_C.y, FUN_ZH - 0.025), FUN_RH + 0.01, 0.018, seg=32, rseg=8)
    ring = bm_obj("funnel_ring", bm, mat("blue", BLUE), smooth_=True, origin=(FUN_C.x, FUN_C.y, FUN_ZH))
    pop(ring, T["tracks"] + 112)
    return chunks


# ---------- 升降輪、齒輪、曲柄 ----------
WHEEL_OBJS = []


def build_mechanism():
    m_green = mat("green", GREEN, rough=0.4, coat=0.4)
    m_red = mat("red", RED, rough=0.35, coat=0.5)
    m_yel = mat("yellow", YELLOW, rough=0.3, coat=0.5)
    m_steel = mat("steel", hexc("#c9ccd2"), rough=0.25, metal=1.0)
    c = Vector((0, 0, 0))   # 輪的局部座標（原點在軸心）
    bm = bmesh.new()
    torus(bm, (0, 0, 0), WR, 0.045, axis="X", seg=72, rseg=12)
    bmesh.ops.translate(bm, vec=Vector((0.12, 0, 0)), verts=bm.verts[:])
    torus(bm, (0.12, 0, 0), WR - 0.12, 0.022, axis="X", seg=64, rseg=8)
    rim = bm_obj("wheel_rim", bm, m_green, smooth_=True, origin=None)
    bm = bmesh.new()
    for k in range(NCUP):
        a = 2 * math.pi * k / NCUP + math.pi / NCUP
        rod(bm, (0.12, 0, 0), (0.12, WR * math.sin(a), -WR * math.cos(a)), 0.022, seg=10)
    cyl(bm, (0.12, 0, 0), 0.13, 0.13, 0.12, seg=32, axis="X")
    cyl(bm, (0.04, 0, 0), 0.07, 0.09, 0.06, seg=24, axis="X")
    spokes = bm_obj("wheel_spokes", bm, m_red, smooth_=True, sharp=40)
    # 杯子：沿 X 的短管（外徑 0.095、內徑 0.075），口朝 -X；後方有托板接到輪圈
    bm = bmesh.new()
    for k in range(NCUP):
        a = 2 * math.pi * k / NCUP
        y, z = WR * math.sin(a), -WR * math.cos(a)
        prof = [(0.077, -0.08), (0.095, -0.08), (0.098, -0.06), (0.098, 0.07), (0.077, 0.07)]
        rings = []
        for i in range(24):
            b = 2 * math.pi * i / 24
            rings.append([bm.verts.new((xx, y + rr * math.cos(b), z + rr * math.sin(b))) for rr, xx in prof])
        for i in range(24):
            for j in range(len(prof)):
                j2 = (j + 1) % len(prof)
                bm.faces.new((rings[i][j], rings[(i + 1) % 24][j], rings[(i + 1) % 24][j2], rings[i][j2]))
        cyl(bm, (0.085, y, z), 0.095, 0.095, 0.03, seg=24, axis="X")
        rod(bm, (0.09, y, z), (0.12, y * 0.97, z * 0.97), 0.03, seg=8)
    cups = bm_obj("wheel_cups", bm, m_yel, smooth_=True, sharp=40)
    holder = bpy.data.objects.new("wheel", None); C_WORLD.objects.link(holder)
    holder.location = (WX, 0, WZC)
    for o in (rim, spokes, cups):
        o.parent = holder
    WHEEL_OBJS.append(holder)
    # 大齒輪（同軸，外側）＋小齒輪＋曲柄
    bm = bmesh.new(); gear(bm, (0.42, 0, 0), 0.36, 28, 0.05, tooth_h=0.045)
    cyl(bm, (0.42, 0, 0), 0.06, 0.06, 0.08, seg=20, axis="X")
    for k in range(5):
        a = 2 * math.pi * k / 5
        cyl(bm, (0.45, 0.22 * math.cos(a), 0.22 * math.sin(a)), 0.05, 0.05, 0.02, seg=16, axis="X")
    g1 = bm_obj("gear_big", bm, m_red, smooth_=True, sharp=30); g1.parent = holder
    sg = bpy.data.objects.new("gear_small", None); C_WORLD.objects.link(sg)
    sg.location = (WX + 0.42, 0.0, WZC - 0.36 - 0.15 - 0.045)
    bm = bmesh.new(); gear(bm, (0, 0, 0), 0.15, 12, 0.05, tooth_h=0.045)
    cyl(bm, (0.05, 0, 0), 0.04, 0.04, 0.1, seg=16, axis="X")
    rbox(bm, (0.1, 0, 0.11), (0.03, 0.05, 0.26), bev=0.01)
    cyl(bm, (0.16, 0, 0.2), 0.03, 0.03, 0.14, seg=16, axis="X")
    ico(bm, (0.24, 0, 0.2), 0.045, sub=2)
    g2 = bm_obj("gear_small_mesh", bm, m_yel, smooth_=True, sharp=30); g2.parent = sg
    WHEEL_OBJS.append(sg)
    # 軸與軸承
    bm = bmesh.new(); cyl(bm, (WX + 0.2, 0, WZC), 0.03, 0.03, 0.7, seg=16, axis="X")
    cyl(bm, (WX + 0.42 - 0.07, 0, sg.location.z), 0.025, 0.025, 0.25, seg=12, axis="X")
    axle = bm_obj("axles", bm, m_steel, smooth_=True, sharp=40)
    # 小齒輪的支架
    bm = bmesh.new(); rbox(bm, (1.62, 0, (sg.location.z + 0.16) / 2), (0.08, 0.12, sg.location.z - 0.16), bev=0.015)
    br = bm_obj("gear_bracket", bm, mat("blue", BLUE), smooth_=True, sharp=40, origin=(1.62, 0, 0.16))
    t0 = T["mech"]
    pop(axle, t0 + 4); pop(holder, t0 + 10, dur=16); pop(br, t0 + 50, "rise")
    pop(sg, t0 + 58); stat("cups", NCUP)
    # 霓虹圈：在輪後方
    bm = bmesh.new(); torus(bm, (0, 0, 0), 1.24, 0.022, axis="X", seg=96, rseg=8)
    nr = bm_obj("neon_ring", bm, mat("neon_pink", [c * 0.3 for c in NEON_PINK], emis=NEON_PINK, ek=10.0), smooth_=True,
                origin=None)
    nr.location = (WX + 0.32, 0, WZC)
    pop(nr, T["details"] + 76)
    # 閘門（金色彈珠的發射台）
    m_wood = mat("wood", WOOD, rough=0.55, tex="wood")
    bm = bmesh.new(); rbox(bm, (GOLD_S.x - GOLD_DIR.x * 0.08, GOLD_S.y - GOLD_DIR.y * 0.08, 0.26), (0.3, 0.3, 0.2), bev=0.02)
    lb = bm_obj("launcher", bm, m_red, smooth_=True, sharp=40, origin=(GOLD_S.x, GOLD_S.y, 0.16))
    pop(lb, t0 + 70, "rise")
    gate = bpy.data.objects.new("gate_hinge", None); C_WORLD.objects.link(gate)
    gpnt = GOLD_S + GOLD_DIR * 0.09
    gate.location = (gpnt.x, gpnt.y, 0.36 + 0.14)
    gate.rotation_euler = (0, 0, math.atan2(GOLD_DIR.y, GOLD_DIR.x))
    bm = bmesh.new(); rbox(bm, (0, 0, -0.07), (0.02, 0.2, 0.14), bev=0.006); cyl(bm, (0, 0, 0), 0.015, 0.015, 0.24, seg=10, axis="Y")
    gf = bm_obj("gate_flap", bm, mat("yellow", YELLOW), smooth_=True, sharp=40); gf.parent = gate
    pop(gate, t0 + 80)
    # 閘門打開：繞水平軸往上掀
    f = T["finale"] + 4
    gate.keyframe_insert("rotation_euler", frame=f)
    gate.rotation_euler = (0, -math.radians(95), math.atan2(GOLD_DIR.y, GOLD_DIR.x))
    gate.keyframe_insert("rotation_euler", frame=f + 8)
    return holder, sg


# ---------- 細節：支撐、螺絲、邊條、骨牌 ----------
DOMINOES = []


def build_details():
    t0 = T["details"]
    m_red = mat("red", RED, rough=0.35, coat=0.5)
    m_steel = mat("steel", hexc("#c9ccd2"), rough=0.25, metal=1.0)
    m_wood = mat("wood", WOOD, rough=0.55, tex="wood")
    m_trim = [mat("trim_r", RED, rough=0.35, coat=0.5), mat("trim_b", BLUE, rough=0.32, coat=0.5),
              mat("trim_g", GREEN, rough=0.4, coat=0.4), mat("trim_y", YELLOW, rough=0.3, coat=0.5)]
    # 邊條：每條軌道區段兩側牆頂上的彩色細條
    items = []
    for ri, rng in enumerate(track_ranges(PATH)):
        idx = rng[::3]
        if len(idx) < 3:
            continue
        for side in (-1, 1):
            u0 = side * (0.1 - 0.011)
            prof = [(u0 - 0.013, -R_M + 0.072), (u0 + 0.013, -R_M + 0.072), (u0 + 0.013, -R_M + 0.084), (u0 - 0.013, -R_M + 0.084)]
            bm = bmesh.new()
            sweep(bm, [PATH["P"][i] for i in idx], [PATH["N"][i] for i in idx], [PATH["T"][i] for i in idx], prof)
            o = PATH["P"][idx[len(idx) // 2]]
            ob = bm_obj(f"trim{ri}_{side}", bm, m_trim[ri % 4], origin=o)
            items.append(ob)
    for i, ob in enumerate(items):
        pop(ob, t0 + 4 + i * 3)
    # 螺旋的支撐臂＋塔上的紅色箍環＋螺絲
    arms, collars, bolts = bmesh.new(), bmesh.new(), bmesh.new()
    n_arm = int(SP_TURNS * 6)
    for k in range(n_arm + 1):
        u = k / n_arm
        a = math.pi / 2 + 2 * math.pi * SP_TURNS * u
        z = SP_Z0 + (SP_Z1 - SP_Z0) * u - R_M - 0.06
        d = Vector((math.cos(a), math.sin(a), 0))
        rot = Matrix.Rotation(a, 3, "Z")
        rbox(arms, d * 0.4 + Vector((0, 0, z)), (0.5, 0.05, 0.035), bev=0.008, rot=rot)
        cyl(collars, (0, 0, z), 0.2, 0.2, 0.05, seg=32)
        for s_ in (-1, 1):
            cyl(bolts, d * (SP_R + 0.0) + Vector((0, 0, z + 0.02)) + d.cross(UP) * 0.05 * s_, 0.012, 0.012, 0.02, seg=8)
        cyl(bolts, d * 0.21 + Vector((0, 0, z + 0.02)), 0.013, 0.013, 0.02, seg=8)
    ob_a = bm_obj("spiral_arms", arms, m_wood, smooth_=True, sharp=40, origin=(0, 0, 1.6))
    ob_c = bm_obj("tower_collars", collars, m_red, smooth_=True, sharp=40, origin=(0, 0, 1.6))
    ob_b = bm_obj("bolts", bolts, m_steel, smooth_=True, sharp=40, origin=(0, 0, 1.6))
    pop(ob_a, t0 + 20, dur=16); pop(ob_c, t0 + 30, dur=16); pop(ob_b, t0 + 44, dur=10)
    # 其他軌道的立柱（落地木桿＋紅色底座）
    posts, feet = bmesh.new(), bmesh.new()
    for nm, stride in (("chute", 60), ("drop", 40), ("runout", 45), ("catch", 99), ("return", 45)):
        ids = [i for i, n in enumerate(PATH["NAME"]) if n == nm]
        for i in ids[stride // 2::stride]:
            p, nn = PATH["P"][i], PATH["N"][i]
            if nn.z < 0.8:
                continue
            ztop = p.z - R_M - 0.032
            if ztop < 0.25 or (abs(p.x) < 0.3 and abs(p.y) < 0.3):
                continue
            cyl(posts, (p.x, p.y, (ztop + 0.16) / 2), 0.022, 0.022, ztop - 0.16, seg=12)
            cyl(feet, (p.x, p.y, 0.18), 0.06, 0.06, 0.04, seg=20)
    # 滑槽吊臂（從塔頂接過去）
    for i in [i for i, n in enumerate(PATH["NAME"]) if n == "chute"][20::35]:
        p = PATH["P"][i]
        rod(posts, (p.x, p.y, p.z - R_M - 0.03), (p.x * 0.3, p.y * 0.3, 3.0), 0.018, seg=10)
    # 漏斗三腳架
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.4
        q = FUN_C + Vector((0.3 * math.cos(a), 0.3 * math.sin(a), 0))
        rod(posts, (q.x, q.y, 0.16), (q.x, q.y, FUN_ZH + 0.06), 0.022)
        cyl(feet, (q.x, q.y, 0.18), 0.055, 0.055, 0.04, seg=20)
    # 迴圈的兩根支柱
    for dy in (0.0, LOOP_SHIFT):
        q = LOOP_B + Vector((-LOOP_RHO, dy, 0))
        rod(posts, (q.x - 0.18, q.y, 0.16), (q.x - 0.18, q.y, LOOP_B.z + LOOP_RHO), 0.02)
        rod(posts, (q.x - 0.18, q.y, LOOP_B.z + LOOP_RHO), (q.x - 0.11, q.y, LOOP_B.z + LOOP_RHO), 0.018)
        cyl(feet, (q.x - 0.18, q.y, 0.18), 0.055, 0.055, 0.04, seg=20)
    ob_p = bm_obj("track_posts", posts, m_wood, smooth_=True, sharp=40, origin=(0, 0, 0.16))
    ob_f = bm_obj("post_feet", feet, m_red, smooth_=True, sharp=40, origin=(0, 0, 0.16))
    pop(ob_p, t0 + 56, "rise", dur=16); pop(ob_f, t0 + 50)
    # 骨牌：沿著弧線排，從金色彈珠撞擊點開始
    m_dom = mat("domino", hexc("#e9c79c"), rough=0.5, tex="wood")
    DW, DD, DH, SPC = 0.13, 0.04, 0.27, 0.135
    end = GPATH["P"][-1]
    head = math.atan2(GOLD_DIR.y, GOLD_DIR.x)
    pos = end + GOLD_DIR * (R_M + DD) + Vector((0, 0, -R_M))
    for i in range(28):
        bm = bmesh.new(); rbox(bm, (-DD / 2, 0, DH / 2), (DD, DW, DH), bev=0.006)
        for s_ in (-1, 1):   # 骨牌點（淺凹圓點）
            cyl(bm, (0.001, 0.035 * s_, DH * 0.72), 0.011, 0.011, 0.004, seg=10, axis="X")
        cyl(bm, (0.001, 0, DH * 0.3), 0.011, 0.011, 0.004, seg=10, axis="X")
        ob = bm_obj(f"domino{i:02d}", bm, m_dom, smooth_=True, sharp=40)
        ob.location = (pos.x, pos.y, 0.0)
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = Quaternion((0, 0, 1), head)
        DOMINOES.append((ob, head))
        pop(ob, t0 + 60 + i * 2, "drop")
        head += math.radians(5.6)
        pos = pos + Vector((math.cos(head), math.sin(head), 0)) * SPC
    cx = sum(o.location.x for o, _ in DOMINOES) / len(DOMINOES)
    cy = sum(o.location.y for o, _ in DOMINOES) / len(DOMINOES)
    STATS["domino_center"] = (round(cx, 2), round(cy, 2))
    return DW, DD, DH, SPC


# ---------- 彈珠物件 ----------
def build_marbles():
    m_glass = mat("glass", hexc("#e8f4ff"), rough=0.03, glass=True)
    objs = []
    for k in range(NMARB):
        bm = bmesh.new(); ico(bm, (0, 0, 0), R_M, sub=3)
        ob = bm_obj(f"marble{k}", bm, m_glass, smooth_=True)
        ob.rotation_mode = "QUATERNION"
        col = MARB_COLS[k % len(MARB_COLS)]
        bm = bmesh.new()
        ico(bm, (0, 0, 0), R_M * 0.62, sub=2, sz=(1.0, 0.22, 0.85))
        ico(bm, (0, 0, 0), R_M * 0.5, sub=2, sz=(0.25, 1.0, 0.7))
        core = bm_obj(f"marble{k}_core", bm, mat(f"core{k}", col, rough=0.3, emis=col, ek=0.6), smooth_=True)
        core.parent = ob
        objs.append(ob)
    bm = bmesh.new(); ico(bm, (0, 0, 0), R_M, sub=3)
    gold = bm_obj("marble_gold", bm, mat("gold", hexc("#ffc94a"), rough=0.12, metal=1.0), smooth_=True)
    gold.rotation_mode = "QUATERNION"
    bm = bmesh.new()
    for k in range(6):   # 金珠上的小圓點，看得出在滾
        a = 2 * math.pi * k / 6
        ico(bm, (R_M * 0.97 * math.cos(a), 0, R_M * 0.97 * math.sin(a)), 0.012, sub=1)
    ico(bm, (0, R_M * 0.97, 0), 0.012, sub=1); ico(bm, (0, -R_M * 0.97, 0), 0.012, sub=1)
    dots = bm_obj("gold_dots", bm, mat("red", RED), smooth_=True); dots.parent = gold
    return objs, gold


def animate_marbles(objs, gold):
    t_run = T["run"]
    for k, (ob, m) in enumerate(zip(objs, MARBLES)):
        fr = SIM_FRAMES
        pos = [p.copy() for p in m["pos"]]
        t_in = t_run - 34 + k * 3
        sc_ = []
        for j, f in enumerate(fr):   # 掉進回程軌排隊（彈一下）
            d = f - t_in
            if d < 0:
                pos[j] = pos[j] + Vector((0, 0, 1.5)); sc_.append((0.001,) * 3)
            else:
                if d < 9:
                    pos[j] = pos[j] + Vector((0, 0, 1.5 * (1 - (d / 9) ** 2)))
                elif d < 15:
                    pos[j] = pos[j] + Vector((0, 0, 0.05 * math.sin((d - 9) / 6 * math.pi)))
                sc_.append((1.0,) * 3)
        bake(ob, "location", fr, pos)
        bake(ob, "rotation_quaternion", fr, m["rot"])
        bake(ob, "scale", fr, sc_, interp="CONSTANT")
    pos = [p.copy() for p in GOLD_POS]; sc_ = []
    t_in = t_run - 10
    for j, f in enumerate(GOLD_FRAMES):
        d = f - t_in
        if d < 0:
            pos[j] = pos[j] + Vector((0, 0, 1.5)); sc_.append((0.001,) * 3)
        else:
            if d < 9:
                pos[j] = pos[j] + Vector((0, 0, 1.5 * (1 - (d / 9) ** 2)))
            sc_.append((1.0,) * 3)
    bake(gold, "location", GOLD_FRAMES, pos)
    bake(gold, "rotation_quaternion", GOLD_FRAMES, GOLD_ROT)
    bake(gold, "scale", GOLD_FRAMES, sc_, interp="CONSTANT")


def animate_wheel(holder, sg):
    fr = [f for f in SIM_FRAMES if f >= T["run"] - 1]
    vals = [(W_THETA.get(f, -0.05), 0.0, 0.0) for f in fr]
    bake(holder, "rotation_euler", fr, vals)
    ratio = 28 / 12
    bake(sg, "rotation_euler", fr, [(-v[0] * ratio + math.pi / 12, 0.0, 0.0) for v in vals])


# ---------- 骨牌倒下：逐塊角動力學＋接觸約束 ----------
def domino_sim(DD, DH, SPC):
    n = len(DOMINOES)
    th = [0.0] * n; om = [0.0] * n; started = [False] * n
    A = 3 * 9.81 * 0.55 / (2 * DH)      # 角加速度係數
    SUBD = 20; dt = 1.0 / FPS / SUBD

    def lim(theta_next):
        # 本塊的頂前角不能穿過下一塊的背面（線）
        bx = SPC - DD * math.cos(theta_next); bz = DD * math.sin(theta_next)
        nb = (-math.cos(theta_next), math.sin(theta_next))
        lo, hi = 0.0, math.pi / 2
        for _ in range(30):
            mid = (lo + hi) / 2
            qx, qz = DH * math.sin(mid), DH * math.cos(mid)
            dist = (qx - bx) * nb[0] + (qz - bz) * nb[1]
            if dist >= 0:
                lo = mid
            else:
                hi = mid
        return lo
    out = {i: [] for i in range(n)}
    frames = list(range(GOLD_HIT, END + 1))
    started[0] = True; om[0] = 2.4
    last_fall = None
    for f in frames:
        for _ in range(SUBD):
            for i in range(n):
                if not started[i]:
                    continue
                om[i] += A * math.sin(th[i] + 0.04) * dt
                th[i] = min(th[i] + om[i] * dt, math.pi / 2 - 0.004)
                if th[i] >= math.pi / 2 - 0.005:
                    om[i] = 0.0
            for i in range(n - 2, -1, -1):
                if not started[i]:
                    continue
                L_ = lim(th[i + 1])
                if th[i] >= L_:
                    if not started[i + 1]:
                        started[i + 1] = True; om[i + 1] = max(om[i + 1], om[i] * 0.85)
                        L_ = lim(th[i + 1])
                    if th[i] > L_:
                        th[i] = L_; om[i] = min(om[i], om[i + 1] * 1.0)
        for i in range(n):
            out[i].append(th[i])
        if last_fall is None and th[-1] >= math.pi / 2 - 0.01:
            last_fall = f
    print("DOMINO last down frame", last_fall)
    for i, (ob, head) in enumerate(DOMINOES):
        qs = [Quaternion((0, 0, 1), head) @ Quaternion((0, 1, 0), a) for a in out[i]]
        bake(ob, "rotation_quaternion", frames, qs)
    return last_fall


# ---------- 建場景 ----------
build_table()
build_base()
TRACK_CHUNKS = build_tracks()
WHEEL, SGEAR = build_mechanism()
DW, DD, DH, SPC = build_details()
MOBJ, GOLD = build_marbles()
animate_marbles(MOBJ, GOLD)
animate_wheel(WHEEL, SGEAR)
LAST_DOWN = domino_sim(DD, DH, SPC) or (GOLD_HIT + 90)
STATS["domino_last_down"] = LAST_DOWN

# 霓虹電源：Run 開始閃兩下亮起，最後一塊骨牌倒下時全亮閃三下
tr = T["run"]
key_value(V_NEON, [(1, 0.0), (tr - 1, 0.0), (tr + 2, 1.0), (tr + 4, 0.1), (tr + 7, 1.0), (tr + 9, 0.3), (tr + 12, 1.0),
                   (LAST_DOWN, 1.0), (LAST_DOWN + 2, 3.2), (LAST_DOWN + 6, 0.8), (LAST_DOWN + 9, 3.0), (LAST_DOWN + 13, 0.9),
                   (LAST_DOWN + 16, 2.6), (LAST_DOWN + 30, 1.4), (END, 1.4)])

# ---------- 燈光 ----------
world = bpy.data.worlds.new("studio"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
grad = WN.new("ShaderNodeValToRGB"); e = grad.color_ramp.elements
e[0].position, e[0].color = 0.45, (*hexc("#141519"), 1)
e[1].position, e[1].color = 0.75, (*hexc("#2a2c33"), 1)
WL.new(sp.outputs["Z"], grad.inputs["Fac"]); WL.new(grad.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.8


def area(name, loc, look, size, energy, col=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = energy; ld.color = col
    ob = bpy.data.objects.new(name, ld); ob.location = loc; sc.collection.objects.link(ob)
    ob.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ld


area("key", (-4.5, -5.0, 6.5), (0, 0, 1.2), 3.0, 650, (1.0, 0.95, 0.88))
area("fill", (5.5, -3.5, 3.0), (0.5, 0, 1.0), 4.0, 160, (0.8, 0.88, 1.0))
area("rim", (1.0, 6.0, 5.5), (0, 0, 1.5), 3.0, 700, (0.85, 0.9, 1.0))
area("top", (-1.0, 2.0, 8.0), (0, 0, 0), 2.0, 120)
for nm, loc, col, en in (("neon_pink_l", (WX + 0.45, 0, WZC), NEON_PINK, 120), ("neon_cyan_l", (0, -1.9, 0.25), NEON_CYAN, 90),
                         ("neon_cyan_l2", (-1.6, 1.4, 0.25), NEON_CYAN, 60)):
    ld = bpy.data.lights.new(nm, "POINT"); ld.color = col; ld.shadow_soft_size = 0.4
    try:
        ld.use_shadow = False
    except Exception:
        pass
    lo = bpy.data.objects.new(nm, ld); lo.location = loc; sc.collection.objects.link(lo)
    for f, v in ((1, 0), (tr - 1, 0), (tr + 2, 1), (tr + 4, 0.1), (tr + 7, 1), (tr + 9, 0.3), (tr + 12, 1),
                 (LAST_DOWN, 1), (LAST_DOWN + 2, 3), (LAST_DOWN + 6, 0.8), (LAST_DOWN + 9, 2.8), (LAST_DOWN + 30, 1.3)):
        ld.energy = en * v; ld.keyframe_insert("energy", frame=f)
stat("lights", 7)

# ---------- 相機：球座標關鍵點＋時間 Hermite（速度連續） ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 36
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.aperture_fstop = 5.6
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
cam.data.dof.focus_object = tgt
sc.camera = cam
DH_ = LAST_DOWN
DCX, DCY = STATS["domino_center"]
SHOTS = P.get("shots") or [
    # frame, azimuth(deg), elevation(deg), distance, target, lens
    (1, -58, 34, 10.5, (0.0, 0.0, 0.7), 34),
    (T["tracks"], -78, 22, 8.6, (-0.1, 0.1, 1.45), 36),
    (T["mech"] + 20, -30, 14, 7.0, (0.8, 0.0, 1.5), 36),
    (T["details"] + 40, -108, 20, 7.8, (0.1, -0.4, 1.15), 36),
    (T["mat"] + 40, -72, 17, 8.4, (0.1, 0.0, 1.45), 38),
    (T["run"] + 40, -88, 11, 6.6, (0.35, 0.15, 1.8), 38),
    (T["run"] + 170, -145, 14, 6.0, (-0.8, 0.0, 1.35), 38),
    (T["finale"] - 10, -72, 20, 6.8, (1.0, -1.5, 0.7), 36),
    (GOLD_HIT + 24, -78, 40, 5.2, (DCX - 0.15, DCY + 0.1, 0.0), 36),
    (T["final"] + 10, -52, 22, 7.6, (0.9, -1.1, 0.95), 36),
    (END - 40, -98, 10, 6.3, (0.1, -0.1, 1.55), 36),
    (END, -112, 8, 5.7, (0.1, 0.0, 1.7), 36),
]


def cam_eval(f):
    S = SHOTS
    if f <= S[0][0]:
        i = 0; u = 0.0
    elif f >= S[-1][0]:
        i = len(S) - 2; u = 1.0
    else:
        i = max(j for j in range(len(S) - 1) if S[j][0] <= f)
        u = (f - S[i][0]) / (S[i + 1][0] - S[i][0])

    def vec(sh):
        return [sh[1], sh[2], sh[3], *sh[4], sh[5]]
    a, b = vec(S[i]), vec(S[i + 1])
    ta, tb = S[i][0], S[i + 1][0]
    h = tb - ta

    def slope(j):
        if j <= 0 or j >= len(S) - 1:
            return [0.0] * len(a)
        p0, p2 = vec(S[j - 1]), vec(S[j + 1])
        return [(y - x) / (S[j + 1][0] - S[j - 1][0]) for x, y in zip(p0, p2)]
    ma, mb = slope(i), slope(i + 1)
    h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    v = [h00 * x + h10 * h * p + h01 * y + h11 * h * q for x, y, p, q in zip(a, b, ma, mb)]
    az, el, dist, tx, ty, tz, lens = v
    az, el = math.radians(az), math.radians(el)
    t_ = Vector((tx, ty, tz))
    c = t_ + dist * Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    return c, t_, lens


cf = list(range(1, END + 1, 2))
cl, tl, ll = [], [], []
for f in cf:
    c, t_, lens = cam_eval(f)
    cl.append(c); tl.append(t_); ll.append(lens)
bake(cam, "location", cf, cl)
bake(tgt, "location", cf, tl)
for f, l in zip(cf[::4], ll[::4]):
    cam.data.lens = l; cam.data.keyframe_insert("lens", frame=f)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
try:
    sc.eevee.ray_tracing_options.resolution_scale = "1"
    sc.eevee.ray_tracing_options.use_denoise = True
    sc.eevee.ray_tracing_options.trace_max_roughness = 0.22
except Exception as ex:
    print("rt opts", ex)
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
json.dump({"stats": STATS, "timeline": T}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "marble_run.blend"))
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
        t0_ = time.time()
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDER_TIME", fr, round(time.time() - t0_, 2))
print("DONE")
