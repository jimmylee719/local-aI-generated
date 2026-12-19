"""復古螺旋槳飛機：全程式生成、一層一層「長出來」，最後在日出草地機場起飛（逐層搭建短片用）。
沿用 world_cat_street.py 的做法（mat()+掃過值、pop() 彈出、bmesh 合併、相機＋target、EEVEE+AgX+Bloom）。
層：1 機身（截面圈 → 放樣蒙皮，黏土模型放在展示架上）→ 2 機翼與尾翼（翼樑、翼肋 → 蒙皮）→ 3 引擎（星型
9 缸、整流罩、三葉螺旋槳、整流錐）→ 4 細節（起落架落地、座艙罩、飛行員、蒙皮接縫、鉚釘、天線）→ 5 塗裝（拋光銀、
紅條紋、仿註冊號圖形）→ 6 機場（地面從飛機向外長出：跑道、草、機庫、風向袋、圍籬、樹）→ 7 起飛（發動、
螺旋槳轉起來、滑跑、抬尾、拉起、收輪）→ 8 成品（爬升進日出）。
用法：Blender -b --factory-startup -noaudio -P world_prop_plane.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct step resume save_blend raytrace dof grass(密度倍率)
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

T = {"fuse": 1, "wings": 150, "engine": 290, "details": 430, "paint": 570, "airfield": 690,
     "takeoff": 830, "final": 1050, "end": 1260}
T.update(P.get("timeline", {}))
FA = T["airfield"]                 # 機場長出來的起點
RA_DUR = 95                        # 機場半徑長大的格數
STATS = {}
DEG = math.pi / 180
SUN_VEC = Vector((-0.5, 1.0, 0.16)).normalized()   # 指向太陽（前方偏左、仰角約 8 度）


def stat(k, n=1):
    STATS[k] = STATS.get(k, 0) + n


def hexc(h):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def coll(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


C_PLANE = coll("plane")
C_FIELD = coll("airfield")


def sstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def RA(f):
    """機場半徑（公尺）：從飛機腳下往外長，二次方加速。"""
    u = min(1.0, max(0.0, (f - FA) / RA_DUR))
    return -1.0 + 9.0 * min(1.0, u * 12.0) + 1600.0 * u * u


def f_at_radius(d):
    lo, hi = FA, FA + RA_DUR
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if RA(mid) < d else (lo, mid)
    return hi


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


G = {}
for nm in ("WIPE", "LIGHTS", "STROBE", "REV_FUSE", "REV_WING", "REV_STAB", "REV_FIN", "REV_A", "BLADE_A", "DISC_A"):
    G[nm] = value_group(nm)

# 塗裝掃過：機頭 → 機尾（世界 Y 由大到小），值是 -y 的門檻
key_value(G["WIPE"][1], [(1, -4.5), (T["paint"] + 6, -4.5), (T["paint"] + 100, 6.5)])
key_value(G["LIGHTS"][1], [(1, 0.0), (T["takeoff"] + 6, 0.0), (T["takeoff"] + 12, 1.0)])
key_value(G["BLADE_A"][1], [(1, 1.0), (T["takeoff"] + 32, 1.0), (T["takeoff"] + 50, 0.16)])
key_value(G["DISC_A"][1], [(1, 0.0), (T["takeoff"] + 30, 0.0), (T["takeoff"] + 52, 1.0)])
# 機身蒙皮從機頭往後長（顯示 y > -R）
key_value(G["REV_FUSE"][1], [(1, -2.6), (T["fuse"] + 50, -2.6), (T["fuse"] + 112, 5.3)])
key_value(G["REV_WING"][1], [(1, 0.3), (T["wings"] + 58, 0.3), (T["wings"] + 92, 5.5)])
key_value(G["REV_STAB"][1], [(1, 0.0), (T["wings"] + 92, 0.0), (T["wings"] + 110, 1.95)])
key_value(G["REV_FIN"][1], [(1, 1.8), (T["wings"] + 102, 1.8), (T["wings"] + 122, 3.15)])
key_value(G["REV_A"][1], [(f, RA(f)) for f in range(FA - 2, FA + RA_DUR + 2)])
# 尾燈閃爍
st = [(1, 0.0)]
for f in range(T["takeoff"] + 20, T["end"] + 30, 30):
    st += [(f, 0.0), (f + 1, 1.0), (f + 3, 0.0)]
key_value(G["STROBE"][1], st)

M = {}


def gnode(nt, name):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = G[name][0]
    return n.outputs[0]


def nm_(nt, op, a, b=0.0, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def sepv(nt, v):
    s = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(v, s.inputs[0])
    return s.outputs


def band(nt, x, lo, hi, soft=0.005):
    a = nm_(nt, "MULTIPLY", nm_(nt, "SUBTRACT", x, lo), 1.0 / soft, clamp=True)
    b = nm_(nt, "MULTIPLY", nm_(nt, "SUBTRACT", hi, x), 1.0 / soft, clamp=True)
    return nm_(nt, "MULTIPLY", a, b)


def above(nt, x, t, soft=0.005):
    return nm_(nt, "MULTIPLY", nm_(nt, "SUBTRACT", x, t), 1.0 / soft, clamp=True)


def mixc(nt, fac, c1, c2):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    ins = {s.identifier: s for s in n.inputs}
    if isinstance(fac, (int, float)):
        ins["Factor_Float"].default_value = fac
    else:
        nt.links.new(fac, ins["Factor_Float"])
    for k, c in (("A_Color", c1), ("B_Color", c2)):
        if isinstance(c, tuple):
            ins[k].default_value = (*c[:3], 1)
        else:
            nt.links.new(c, ins[k])
    return n.outputs[2] if n.outputs[2].enabled else next(o for o in n.outputs if o.enabled)


def mat(name, col, rough=0.5, metal=0.0, emis=None, ek=0.0, egroup=None, wipe=True, reveal=None,
        alpha=None, alpha_group=None, blended=False, col_fn=None, haze=False, spec=0.5, coat=0.0):
    """wipe：黏土 → 真材質（塗裝層從機頭掃到機尾，掃過處有一條青色掃描光）。
    reveal=(群組名, 軸, 正負)：物件座標 sign*c < R 的地方才看得到（蒙皮長出來）；軸 'R' 為到原點的水平距離（世界）。"""
    if name in M:
        return M[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    real = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    real.inputs["Roughness"].default_value = rough
    real.inputs["Metallic"].default_value = metal
    try:
        real.inputs["Specular IOR Level"].default_value = spec
        if coat:
            real.inputs["Coat Weight"].default_value = coat
            real.inputs["Coat Roughness"].default_value = 0.08
    except KeyError:
        pass
    tco = N.new("ShaderNodeTexCoord")
    if col_fn is not None:
        L.new(col_fn(nt, tco.outputs["Object"]), real.inputs["Base Color"])
    elif isinstance(col, list):   # 每個物件／instance 隨機一色
        oi = N.new("ShaderNodeObjectInfo")
        cr = N.new("ShaderNodeValToRGB")
        cr.color_ramp.interpolation = "LINEAR"
        e = cr.color_ramp.elements
        for i, c in enumerate(col):
            el = e[i] if i < 2 else e.new(0)
            el.position, el.color = i / (len(col) - 1), (*c, 1)
        L.new(oi.outputs["Random"], cr.inputs["Fac"])
        L.new(cr.outputs["Color"], real.inputs["Base Color"])
    else:
        real.inputs["Base Color"].default_value = (*col, 1)
    if emis is not None:
        real.inputs["Emission Color"].default_value = (*emis, 1)
        if egroup:
            L.new(nm_(nt, "MULTIPLY", gnode(nt, egroup), ek), real.inputs["Emission Strength"])
        else:
            real.inputs["Emission Strength"].default_value = ek
    a_sock = None
    if alpha is not None:
        a_sock = alpha
    if alpha_group:
        g = gnode(nt, alpha_group)
        a_sock = g if a_sock is None else nm_(nt, "MULTIPLY", g, a_sock)
    if a_sock is not None:
        if isinstance(a_sock, (int, float)):
            real.inputs["Alpha"].default_value = a_sock
        else:
            L.new(a_sock, real.inputs["Alpha"])
    shader = real.outputs[0]
    if wipe:
        clay = N.new("ShaderNodeBsdfPrincipled")
        clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1)
        clay.inputs["Roughness"].default_value = 0.8
        geo = N.new("ShaderNodeNewGeometry")
        y = sepv(nt, geo.outputs["Position"])[1]
        w = gnode(nt, "WIPE")
        d = nm_(nt, "ADD", w, y)                         # W - (-y)
        fac = nm_(nt, "MULTIPLY", d, 4.0, clamp=True)
        mix = N.new("ShaderNodeMixShader")
        L.new(fac, mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(shader, mix.inputs[2])
        glow = nm_(nt, "SUBTRACT", 1.0, nm_(nt, "MULTIPLY", nm_(nt, "ABSOLUTE", d), 9.0), clamp=True)
        em = N.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (0.35, 0.85, 1.0, 1)
        L.new(nm_(nt, "MULTIPLY", glow, 7.0), em.inputs["Strength"])
        add = N.new("ShaderNodeAddShader")
        L.new(mix.outputs[0], add.inputs[0]); L.new(em.outputs[0], add.inputs[1])
        shader = add.outputs[0]
    if haze:
        cd = N.new("ShaderNodeCameraData")
        hf = nm_(nt, "SUBTRACT", 1.0, nm_(nt, "EXPONENT", nm_(nt, "MULTIPLY", cd.outputs["View Distance"], -1.0 / haze)))
        hz = N.new("ShaderNodeEmission")
        hz.inputs["Color"].default_value = (*hexc("#e9c9b0"), 1)
        hz.inputs["Strength"].default_value = 1.0
        mx = N.new("ShaderNodeMixShader")
        L.new(nm_(nt, "MULTIPLY", hf, 0.92), mx.inputs[0]); L.new(shader, mx.inputs[1]); L.new(hz.outputs[0], mx.inputs[2])
        shader = mx.outputs[0]
    if reveal:
        grp, axis, sign = reveal
        if axis == "R":
            geo = N.new("ShaderNodeNewGeometry")
            s = sepv(nt, geo.outputs["Position"])
            c = nm_(nt, "SQRT", nm_(nt, "ADD", nm_(nt, "MULTIPLY", s[0], s[0]), nm_(nt, "MULTIPLY", s[1], s[1])))
            k = 2.0
        else:
            s = sepv(nt, tco.outputs["Object"])
            c = s["XYZ".index(axis[-1])]
            if axis.startswith("A"):
                c = nm_(nt, "ABSOLUTE", c)
            if sign < 0:
                c = nm_(nt, "MULTIPLY", c, -1.0)
            k = 60.0
        a = nm_(nt, "MULTIPLY", nm_(nt, "SUBTRACT", gnode(nt, grp), c), k, clamp=True)
        tr = N.new("ShaderNodeBsdfTransparent")
        mx = N.new("ShaderNodeMixShader")
        L.new(a, mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(shader, mx.inputs[2])
        shader = mx.outputs[0]
    L.new(shader, out.inputs["Surface"])
    if blended:
        m.surface_render_method = "BLENDED"
    M[name] = m
    return m


# ---------- 幾何小工具 ----------
OFF = {}          # 空物件在機身座標的位置（建模時沒有旋轉）


def empty(name, loc, parent=None):
    e = bpy.data.objects.new(name, None)
    C_PLANE.objects.link(e)
    if parent is not None:
        e.parent = parent
        e.location = Vector(loc) - OFF.get(parent, Vector())
    else:
        e.location = loc
    OFF[e] = Vector(loc)
    return e


def bm_obj(name, bm, material, smooth=False, origin=None, parent=None, coll_=None, recalc=False):
    if recalc:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    origin = Vector(origin) if origin is not None else Vector()
    me.transform(Matrix.Translation(-origin))
    ob = bpy.data.objects.new(name, me)
    (coll_ or C_PLANE).objects.link(ob)
    if parent is not None:
        ob.parent = parent
        ob.location = origin - OFF.get(parent, Vector())
    else:
        ob.location = origin
    if isinstance(material, (list, tuple)):
        for mm in material:
            me.materials.append(mm)
    else:
        me.materials.append(material)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    stat("objects")
    stat("faces", len(me.polygons))
    return ob


def part(bm, fn):
    """在暫存 bm 建零件，再搬進 bm（方便各自轉動與位移）。"""
    t = bmesh.new()
    fn(t)
    me = bpy.data.meshes.new("_tmp")
    t.to_mesh(me)
    t.free()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)


def xform(t, mtx):
    bmesh.ops.transform(t, matrix=mtx, verts=t.verts[:])


def cube(bm, c, s, rz=0.0, rx=0.0, bevel=0.0, seg=2):
    t = bmesh.new()
    bmesh.ops.create_cube(t, size=1.0)
    bmesh.ops.scale(t, vec=Vector(s), verts=t.verts[:])
    if bevel:
        bmesh.ops.bevel(t, geom=t.edges[:], offset=bevel, segments=seg, affect="EDGES", profile=0.5)
    mtx = Matrix.Translation(Vector(c)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(rx, 4, "X")
    xform(t, mtx)
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)


def cyl(bm, c, r1, r2, h, seg=16, axis="Z", mtx=None):
    t = bmesh.new()
    bmesh.ops.create_cone(t, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    if axis == "X":
        xform(t, Matrix.Rotation(math.pi / 2, 4, "Y"))
    elif axis == "Y":
        xform(t, Matrix.Rotation(-math.pi / 2, 4, "X"))
    if mtx is not None:
        xform(t, mtx)
    xform(t, Matrix.Translation(Vector(c)))
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)


def rod(bm, a, b, r, seg=8):
    a, b = Vector(a), Vector(b)
    d = b - a
    t = bmesh.new()
    bmesh.ops.create_cone(t, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
    q = d.to_track_quat("Z", "Y")
    xform(t, Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4())
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)


def ico(bm, c, r, sub=2, sz=(1, 1, 1)):
    t = bmesh.new()
    bmesh.ops.create_icosphere(t, subdivisions=sub, radius=r)
    bmesh.ops.scale(t, vec=Vector(sz), verts=t.verts[:])
    xform(t, Matrix.Translation(Vector(c)))
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)


def torus(bm, c, R, r, axis="X", seg=24, rseg=10):
    t = bmesh.new()
    ring = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        row = []
        for j in range(rseg):
            b = 2 * math.pi * j / rseg
            row.append(t.verts.new(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b))))
        ring.append(row)
    for i in range(seg):
        for j in range(rseg):
            t.faces.new((ring[i][j], ring[(i + 1) % seg][j], ring[(i + 1) % seg][(j + 1) % rseg], ring[i][(j + 1) % rseg]))
    if axis == "X":
        xform(t, Matrix.Rotation(math.pi / 2, 4, "Y"))
    elif axis == "Y":
        xform(t, Matrix.Rotation(math.pi / 2, 4, "X"))
    xform(t, Matrix.Translation(Vector(c)))
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)


def loft(bm, secs, cap0=True, cap1=True, closed=True):
    t = bmesh.new()
    rows = [[t.verts.new(Vector(p)) for p in s] for s in secs]
    n = len(secs[0])
    for a, b in zip(rows, rows[1:]):
        for j in range(n if closed else n - 1):
            j2 = (j + 1) % n
            t.faces.new((a[j], a[j2], b[j2], b[j]))
    if cap0 and closed:
        t.faces.new(list(reversed(rows[0])))
    if cap1 and closed:
        t.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)


def tube(bm, pts, r, seg=6, closed=False):
    """沿折線掃一個細圓管（座艙罩框、蒙皮接縫）。"""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    secs = []
    for i, p in enumerate(pts):
        if closed:
            d = pts[(i + 1) % n] - pts[i - 1]
        else:
            d = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        d.normalize()
        up = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
        u = d.cross(up).normalized()
        v = d.cross(u).normalized()
        secs.append([p + r * (math.cos(2 * math.pi * k / seg) * u + math.sin(2 * math.pi * k / seg) * v) for k in range(seg)])
    t = bmesh.new()
    rows = [[t.verts.new(q) for q in s] for s in secs]
    m = len(rows) if closed else len(rows) - 1
    for i in range(m):
        a, b = rows[i], rows[(i + 1) % len(rows)]
        for j in range(seg):
            t.faces.new((a[j], a[(j + 1) % seg], b[(j + 1) % seg], b[j]))
    if not closed:
        t.faces.new(list(reversed(rows[0]))); t.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)


def lathe(bm, prof, c, seg=40):
    """把 (半徑, y) 封閉輪廓繞 Y 軸轉一圈（整流罩、整流錐）。"""
    secs = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        secs.append([Vector((c[0] + r * math.cos(a), y, c[2] + r * math.sin(a))) for r, y in prof])
    t = bmesh.new()
    rows = [[t.verts.new(q) for q in s] for s in secs]
    n = len(prof)
    for i in range(seg):
        a, b = rows[i], rows[(i + 1) % seg]
        for j in range(n - 1):
            t.faces.new((a[j], a[j + 1], b[j + 1], b[j]))
    bmesh.ops.remove_doubles(t, verts=t.verts[:], dist=1e-5)
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)


def cr(keys, x, ends="one"):
    """Hermite（非均勻 Catmull-Rom）：keys = [(x, v1, v2, ...)] 依 x 遞增。"""
    xs = [k[0] for k in keys]
    nv = len(keys[0]) - 1
    if x <= xs[0]:
        return list(keys[0][1:])
    if x >= xs[-1]:
        return list(keys[-1][1:])
    i = max(j for j in range(len(xs) - 1) if xs[j] <= x)
    x0, x1 = xs[i], xs[i + 1]
    t = (x - x0) / (x1 - x0)
    h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    out = []
    for c in range(1, nv + 1):
        def tan(k):
            if 0 < k < len(xs) - 1:
                return (keys[k + 1][c] - keys[k - 1][c]) / (xs[k + 1] - xs[k - 1])
            if ends == "zero":
                return 0.0
            if k == 0:
                return (keys[1][c] - keys[0][c]) / (xs[1] - xs[0])
            return (keys[k][c] - keys[k - 1][c]) / (xs[k] - xs[k - 1])
        dx = x1 - x0
        out.append(h00 * keys[i][c] + h10 * tan(i) * dx + h01 * keys[i + 1][c] + h11 * tan(i + 1) * dx)
    return out


# ---------- 長出來的動畫 ----------
def pop(ob, f, kind="grow", off=(0, 0, 0), dur=14):
    f = int(f)
    if f > 3:     # 彈出之前完全不渲染（省時間、避免縮成一片的殘影）
        ob.hide_render = True; ob.keyframe_insert("hide_render", frame=1)
        ob.hide_render = True; ob.keyframe_insert("hide_render", frame=f - 2)
        ob.hide_render = False; ob.keyframe_insert("hide_render", frame=f - 1)
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 1.6), (8, 0.0), (11, 0.08), (14, 0.0)):
            ob.location.z = z + dz; ob.keyframe_insert("location", index=2, frame=f + df)
        return
    if kind == "slide":
        loc = ob.location.copy()
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        ob.location = loc + Vector(off); ob.keyframe_insert("location", frame=f)
        ob.location = loc; ob.keyframe_insert("location", frame=f + dur)
        return
    s0 = (1, 1, 0.001) if kind == "rise" else (0.001, 0.001, 0.001)
    for df, s in ((-1, s0), (0, s0), (7, None), (10, None), (13, (1, 1, 1))):
        if s is None:
            k = 1.08 if df == 7 else 0.97
            s = (1, 1, k) if kind == "rise" else (k, k, k)
        ob.scale = s
        ob.keyframe_insert("scale", frame=f + df)
    ob.scale = (1, 1, 1)


def vanish(ob, f, d=8):
    ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
    ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f + d)


def hide_at(ob, f, hidden=True):
    ob.hide_render = not hidden; ob.keyframe_insert("hide_render", frame=f - 1)
    ob.hide_render = hidden; ob.keyframe_insert("hide_render", frame=f)


SPARKS = []   # 音效提示（格, 說明）


def cue(f, txt):
    SPARKS.append((int(f), txt))


# =====================================================================
#                                飛機
# =====================================================================
RIG = bpy.data.objects.new("plane_rig", None)
C_PLANE.objects.link(RIG)
RIG.rotation_mode = "YXZ"        # 先滾轉(Y) → 俯仰(X) → 航向(Z)
OFF[RIG] = Vector()

# 機身截面（y, 半寬, 半高, 中心 z）
FUS = [(-5.0, 0.05, 0.11, 1.84), (-4.5, 0.15, 0.24, 1.78), (-3.6, 0.26, 0.35, 1.72), (-2.6, 0.37, 0.46, 1.67),
       (-1.6, 0.47, 0.56, 1.63), (-0.6, 0.56, 0.635, 1.60), (0.3, 0.60, 0.665, 1.585), (1.2, 0.62, 0.665, 1.57),
       (2.0, 0.615, 0.64, 1.56), (2.38, 0.60, 0.61, 1.56)]
E_FUS = 2.5


def fus(y):
    return cr(FUS, y)


def sring(y, hw, hh, zc, n=36, e=E_FUS, grow=0.0):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        x = (hw + grow) * math.copysign(abs(c) ** (2 / e), c)
        z = zc + (hh + grow) * math.copysign(abs(s) ** (2 / e), s)
        pts.append(Vector((x, y, z)))
    return pts


def fus_side_x(y, z):
    hw, hh, zc = fus(y)
    q = min(0.999, abs(z - zc) / hh)
    return hw * (1 - q ** E_FUS) ** (1 / E_FUS)


def fus_top(y):
    hw, hh, zc = fus(y)
    return zc + hh


def silver_fn(nt, co):
    """拋光銀＋兩條紅色腰線（沿機身中線、往尾巴收窄）。"""
    x, y, z = sepv(nt, co)
    zc = nm_(nt, "ADD", nm_(nt, "MULTIPLY", y, -0.045), 1.56)
    f = nm_(nt, "MINIMUM", nm_(nt, "ADD", nm_(nt, "MULTIPLY", y, 0.09), 0.55 + 0.09 * 4.9), 1.0)
    d = nm_(nt, "DIVIDE", nm_(nt, "SUBTRACT", z, zc), f)
    b1 = band(nt, d, 0.02, 0.13, 0.006)
    b2 = band(nt, d, -0.075, -0.04, 0.005)
    mask = nm_(nt, "MAXIMUM", b1, b2)
    mask = nm_(nt, "MULTIPLY", mask, band(nt, y, -4.75, 2.6, 0.02))
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0
    nt.links.new(co, nz.inputs["Vector"])
    base = mixc(nt, nz.outputs["Fac"], hexc("#a9adb3"), hexc("#d4d7dc"))
    return mixc(nt, mask, base, hexc("#b8221d"))


def wing_fn(nt, co):
    x, y, z = sepv(nt, co)
    ax = nm_(nt, "ABSOLUTE", x)
    mask = band(nt, ax, 3.95, 4.18, 0.01)
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.0
    nt.links.new(co, nz.inputs["Vector"])
    base = mixc(nt, nz.outputs["Fac"], hexc("#a5a9af"), hexc("#d0d3d8"))
    return mixc(nt, mask, base, hexc("#b8221d"))


def stab_fn(nt, co):
    x, y, z = sepv(nt, co)
    mask = above(nt, nm_(nt, "ABSOLUTE", x), 1.42, 0.01)
    return mixc(nt, mask, hexc("#c4c7cc"), hexc("#b8221d"))


def fin_fn(nt, co):
    x, y, z = sepv(nt, co)
    hinge = nm_(nt, "SUBTRACT", nm_(nt, "MULTIPLY", z, -0.33), 3.9)   # 方向舵鉸鏈線（斜）
    red = nm_(nt, "MULTIPLY", nm_(nt, "SUBTRACT", hinge, y), 100.0, clamp=True)
    w = nm_(nt, "MAXIMUM", band(nt, z, 2.18, 2.26, 0.006), nm_(nt, "MAXIMUM", band(nt, z, 2.42, 2.5, 0.006), band(nt, z, 2.66, 2.74, 0.006)))
    c = mixc(nt, red, hexc("#c4c7cc"), hexc("#b8221d"))
    return mixc(nt, nm_(nt, "MULTIPLY", red, w), c, hexc("#ecebe6"))


def cowl_fn(nt, co):
    x, y, z = sepv(nt, co)
    red = above(nt, y, 2.86, 0.01)
    return mixc(nt, red, hexc("#c9ccd1"), hexc("#b8221d"))


def blade_fn(nt, co):
    x, y, z = sepv(nt, co)
    r = nm_(nt, "SQRT", nm_(nt, "ADD", nm_(nt, "MULTIPLY", x, x), nm_(nt, "MULTIPLY", z, z)))
    return mixc(nt, above(nt, r, 1.0, 0.01), hexc("#1d1d1f"), hexc("#f2b705"))


M_SILVER = mat("fuselage", None, rough=0.16, metal=1.0, col_fn=silver_fn, reveal=("REV_FUSE", "Y", -1))
M_WING = mat("wing", None, rough=0.2, metal=1.0, col_fn=wing_fn, reveal=("REV_WING", "AX", 1))
M_STAB = mat("stab", None, rough=0.2, metal=1.0, col_fn=stab_fn, reveal=("REV_STAB", "AX", 1))
M_FIN = mat("fin", None, rough=0.25, metal=0.85, col_fn=fin_fn, reveal=("REV_FIN", "Z", 1))
M_COWL = mat("cowl", None, rough=0.14, metal=1.0, col_fn=cowl_fn, coat=0.6)
M_CHROME = mat("chrome", hexc("#d9dce0"), rough=0.08, metal=1.0)
M_DARK = mat("darkmetal", hexc("#2b2c2f"), rough=0.45, metal=0.8)
M_ENGINE = mat("engine", hexc("#4a4c50"), rough=0.4, metal=0.9)
M_EXH = mat("exhaust", hexc("#6b4a36"), rough=0.6, metal=0.7)
M_RUBBER = mat("rubber", hexc("#1a1a1a"), rough=0.75)
M_PANEL = mat("panel", hexc("#5d6268"), rough=0.35, metal=1.0)
M_RIVET = mat("rivet", hexc("#e2e4e8"), rough=0.12, metal=1.0)
M_BLADE = mat("blade", None, rough=0.35, metal=0.3, col_fn=blade_fn, alpha_group="BLADE_A", blended=True)
M_GLASS = mat("glass", hexc("#9fb6c4"), rough=0.03, metal=0.0, alpha=0.22, blended=True, spec=1.0)
M_FRAME = mat("canopyframe", hexc("#b9bcc1"), rough=0.2, metal=1.0)
M_MARK = mat("marking", hexc("#1b2a4a"), rough=0.3, wipe=False)
M_SKIN = mat("skin", hexc("#d9a27f"), rough=0.6)
M_LEATHER = mat("leather", hexc("#5a3720"), rough=0.55)
M_SCARF = mat("scarf", hexc("#efe9dc"), rough=0.8)
M_SEAT = mat("seat", hexc("#3a2a20"), rough=0.6)
M_NAVR = mat("nav_red", hexc("#ff2a1a"), rough=0.2, emis=hexc("#ff2a1a"), ek=25.0, egroup="LIGHTS")
M_NAVG = mat("nav_green", hexc("#22ff55"), rough=0.2, emis=hexc("#22ff55"), ek=25.0, egroup="LIGHTS")
M_STROBE = mat("strobe", hexc("#ffffff"), rough=0.2, emis=hexc("#ffffff"), ek=80.0, egroup="STROBE")
M_CLAY = mat("clay_stand", hexc("#55575c"), rough=0.7, wipe=False)


def build_fuselage():
    t0 = T["fuse"]
    ys = []
    y = 2.38
    while y > -4.98:
        ys.append(y)
        y -= 0.14 if y > -3.6 else 0.09
    ys.append(-4.98)
    secs = [sring(y, *fus(y)) for y in ys]
    bm = bmesh.new(); loft(bm, secs)
    skin = bm_obj("fuselage", bm, M_SILVER, smooth=True, parent=RIG)
    stat("plane_faces", len(skin.data.polygons))
    cue(t0 + 50, "skin starts sweeping over the rings (whoosh)")
    # 截面圈：14 個圈先彈出來，蒙皮蓋過去之後縮回機身裡
    ring_ys = [2.3 - i * 0.55 for i in range(14)]
    for i, ry in enumerate(ring_ys):
        hw, hh, zc = fus(ry)
        bm = bmesh.new(); tube(bm, sring(ry, hw, hh, zc, n=40, grow=0.012), 0.016, seg=6, closed=True)
        ob = bm_obj(f"ring{i}", bm, mat("ringclay", hexc("#6c6f75"), rough=0.5, wipe=False), parent=RIG, origin=(0, ry, zc))
        pop(ob, t0 + 8 + i * 3)
        vanish(ob, t0 + 112 + i, 8)
    cue(t0 + 8, "14 cross-section rings pop in (ticks every 3 frames)")
    stat("fuselage_rings", len(ring_ys))
    stat("fuselage_loft_sections", len(ys))


def build_stand():
    plat_bm = bmesh.new()
    cyl(plat_bm, (0, -0.6, -0.155), 6.5, 6.5, 0.25, seg=96)
    torus(plat_bm, (0, -0.6, -0.03), 6.45, 0.035, axis="Z", seg=96, rseg=6)
    plat = bm_obj("platform", plat_bm, mat("platclay", hexc("#4b4d52"), rough=0.75, wipe=False), origin=(0, -0.6, -0.03),
                  coll_=C_FIELD)
    pop(plat, T["fuse"], "rise")
    hide_at(plat, FA + 16)
    bm = bmesh.new()
    cyl(bm, (0, -0.6, 0.0), 0.55, 0.6, 0.08, seg=32)
    cyl(bm, (0, -0.6, 0.45), 0.07, 0.09, 0.9, seg=16)
    cube(bm, (0, -0.6, 0.9), (0.9, 0.22, 0.06), bevel=0.02)
    for s in (-1, 1):
        cube(bm, (s * 0.42, -0.6, 1.02), (0.06, 0.2, 0.26), rz=0, bevel=0.015)
    stand = bm_obj("stand", bm, M_CLAY, origin=(0, -0.6, 0), coll_=C_FIELD)
    pop(stand, T["fuse"] + 4, "rise")
    d = T["details"]
    stand.keyframe_insert("location", frame=d + 38)
    stand.location.z = -1.15
    stand.keyframe_insert("location", frame=d + 56)
    hide_at(stand, d + 60)
    cue(d + 38, "display stand sinks away, plane settles onto its wheels (thud)")


# ----- 機翼 -----
def airfoil(t=0.12, m=0.02, p=0.4, n=12):
    xs = [(1 - math.cos(math.pi * i / n)) / 2 for i in range(n + 1)]

    def yt(x):
        return 5 * t * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x * x + 0.2843 * x ** 3 - 0.1036 * x ** 4)

    def yc(x):
        if m == 0:
            return 0.0
        return m / p ** 2 * (2 * p * x - x * x) if x < p else m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x * x)
    up = [(x, yc(x) + yt(x)) for x in reversed(xs)]
    lo = [(x, yc(x) - yt(x)) for x in xs[1:-1]]
    return up + lo, (lambda x: yc(x) + yt(x)), (lambda x: yc(x) - yt(x))


TAN_DIH = math.tan(6 * DEG)


def wing_geom(xa):
    """展向位置 |x| → 前緣 y、弦長、前緣 z、厚度、翼尖收圓係數。"""
    le = 0.85 - 0.35 * (xa - 0.45) / 4.55
    c = 2.1 - 1.05 * (xa - 0.45) / 4.55
    z = 1.08 + (xa - 0.45) * TAN_DIH
    t = 0.15 - 0.05 * (xa - 0.45) / 4.55
    k = 1.0
    if xa > 5.0:
        k = math.sqrt(max(0.0, 1 - ((xa - 5.0) / 0.3) ** 2))
    return le, c, z, t, k


def wing_section(xa, side, shrink=1.0):
    le, c, z, t, k = wing_geom(xa)
    prof, _, _ = airfoil(t=t)
    k = max(k, 0.18) * shrink
    q = 0.4    # 以 40% 弦長為中心縮放（翼尖收圓）
    return [Vector((side * xa, le - (q + (xc - q) * k) * c, z + zc * c * k)) for xc, zc in prof]


def wing_upper(xa, frac):
    le, c, z, t, k = wing_geom(xa)
    _, up, _ = airfoil(t=t)
    return Vector((xa, le - frac * c, z + up(frac) * c))


def build_wings():
    t0 = T["wings"]
    xs = [0.45 + i * 0.35 for i in range(14)] + [5.0, 5.1, 5.18, 5.24, 5.28]
    xs = sorted(set(round(x, 3) for x in xs if x <= 5.0) | {5.1, 5.18, 5.24, 5.28})
    bm = bmesh.new()
    for side in (-1, 1):
        loft(bm, [wing_section(x, side) for x in xs])
    w = bm_obj("wing", bm, M_WING, smooth=True, parent=RIG)
    stat("plane_faces", len(w.data.polygons))
    # 翼樑
    bm = bmesh.new()
    for side in (-1, 1):
        secs = []
        for xa in (0.3, 5.05):
            le, c, z, t, k = wing_geom(xa)
            yy = le - 0.3 * c
            hh = t * c * 0.42
            secs.append([Vector((side * xa, yy + dy, z + 0.02 + dz)) for dy, dz in ((-0.05, -hh), (0.05, -hh), (0.05, hh), (-0.05, hh))])
        loft(bm, secs)
    spar = bm_obj("spar", bm, mat("sparclay", hexc("#6c6f75"), rough=0.5, wipe=False), parent=RIG, origin=(0, 0.2, 1.1))
    pop(spar, t0 + 6)
    cue(t0 + 6, "main spar snaps in")
    # 翼肋：每邊 12 片，由翼根往翼尖
    ribs = [0.7 + i * 0.37 for i in range(12)]
    for i, xa in enumerate(ribs):
        for side in (-1, 1):
            le, c, z, t, k = wing_geom(xa)
            bm = bmesh.new()
            loft(bm, [wing_section(xa - 0.012, side, 0.97), wing_section(xa + 0.012, side, 0.97)])
            ob = bm_obj(f"rib{side}_{i}", bm, mat("ribclay", hexc("#7a7d83"), rough=0.5, wipe=False), parent=RIG,
                        origin=(side * xa, le - 0.4 * c, z))
            pop(ob, t0 + 14 + i * 3)
            hide_at(ob, t0 + 100)
    cue(t0 + 14, "24 wing ribs pop root→tip (rapid ticks, 36 frames)")
    stat("wing_ribs", len(ribs) * 2)
    cue(t0 + 58, "wing skin sweeps root→tip")
    # 水平尾翼
    bm = bmesh.new()
    sx = [0.12, 0.4, 0.7, 1.0, 1.3, 1.55, 1.68, 1.76, 1.82]
    for side in (-1, 1):
        secs = []
        for xa in sx:
            c = 1.0 - 0.42 * xa / 1.7
            le = -3.95 - 0.28 * xa / 1.7
            k = math.sqrt(max(0.0, 1 - ((xa - 1.55) / 0.3) ** 2)) if xa > 1.55 else 1.0
            k = max(k, 0.2)
            prof, _, _ = airfoil(t=0.09, m=0.0, n=10)
            secs.append([Vector((side * xa, le - (0.4 + (xc - 0.4) * k) * c, 1.86 + zc * c * k)) for xc, zc in prof])
        loft(bm, secs)
    stab = bm_obj("stabilizer", bm, M_STAB, smooth=True, parent=RIG)
    # 垂直尾翼
    bm = bmesh.new()
    secs = []
    for zz in [1.85, 2.1, 2.35, 2.6, 2.8, 2.92, 3.0, 3.05, 3.08]:
        u = (zz - 1.85) / 1.15
        c = 1.35 - 0.7 * u
        le = -3.7 - 0.75 * u
        k = math.sqrt(max(0.0, 1 - ((zz - 2.8) / 0.3) ** 2)) if zz > 2.8 else 1.0
        k = max(k, 0.2)
        prof, _, _ = airfoil(t=0.1, m=0.0, n=10)
        secs.append([Vector((zc * c * k, le - (0.35 + (xc - 0.35) * k) * c, zz)) for xc, zc in prof])
    loft(bm, secs)
    fin = bm_obj("fin", bm, M_FIN, smooth=True, parent=RIG)
    stat("plane_faces", len(stab.data.polygons) + len(fin.data.polygons))
    cue(t0 + 92, "tailplane + fin sweep in")


# ----- 引擎 -----
CX = (0.0, 0.0, 1.56)    # 引擎軸心（x, -, z）


def build_engine():
    t0 = T["engine"]
    # 曲軸箱
    bm = bmesh.new()
    cyl(bm, (0, 2.78, 1.56), 0.24, 0.24, 0.22, seg=28, axis="Y")
    cyl(bm, (0, 2.98, 1.56), 0.2, 0.13, 0.2, seg=28, axis="Y")
    for k in range(9):
        a = 2 * math.pi * k / 9
        rod(bm, (0.2 * math.cos(a), 2.92, 1.56 + 0.2 * math.sin(a)), (0.47 * math.cos(a), 2.86, 1.56 + 0.47 * math.sin(a)), 0.012, seg=6)
    case = bm_obj("crankcase", bm, M_ENGINE, smooth=True, parent=RIG, origin=(0, 2.8, 1.56))
    pop(case, t0 + 4)
    # 9 個氣缸（散熱片 7 片）
    for k in range(9):
        a = 2 * math.pi * k / 9 + math.pi / 2
        d = Vector((math.cos(a), 0, math.sin(a)))
        bm = bmesh.new()
        base = Vector((0, 2.78, 1.56)) + d * 0.22
        rod(bm, base, base + d * 0.26, 0.068, seg=14)
        for j in range(7):
            p = base + d * (0.05 + j * 0.033)
            t = bmesh.new()
            bmesh.ops.create_cone(t, cap_ends=True, segments=16, radius1=0.098, radius2=0.098, depth=0.012)
            q = d.to_track_quat("Z", "Y")
            xform(t, Matrix.Translation(p) @ q.to_matrix().to_4x4())
            me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)
        hp = base + d * 0.29
        cube(bm, hp, (0.13, 0.13, 0.08), bevel=0.02)
        bmesh.ops.rotate(bm, cent=hp, matrix=Matrix.Rotation(-(a - math.pi / 2), 3, "Y"),
                         verts=[v for v in bm.verts if (v.co - hp).length < 0.12])
        ob = bm_obj(f"cyl{k}", bm, M_ENGINE, smooth=False, parent=RIG, origin=tuple(base))
        pop(ob, t0 + 10 + k * 4)
        stat("plane_faces", len(ob.data.polygons))
    cue(t0 + 10, "9 radial cylinders clunk in one by one (every 4 frames)")
    stat("engine_cylinders", 9)
    stat("cooling_fins", 63)
    # 整流罩：從前方滑上
    prof = [(0.63, 2.26), (0.655, 2.45), (0.665, 2.7), (0.655, 2.9), (0.63, 3.0), (0.6, 3.05), (0.56, 3.055),
            (0.535, 3.02), (0.53, 2.9), (0.55, 2.5), (0.58, 2.26), (0.63, 2.26)]
    bm = bmesh.new(); lathe(bm, prof, CX, seg=48)
    cowl = bm_obj("cowling", bm, M_COWL, smooth=True, parent=RIG, origin=(0, 2.6, 1.56))
    pop(cowl, t0 + 54, "slide", off=(0, 2.2, 0), dur=16)
    cue(t0 + 54, "cowling slides on over the engine (metal clank at +16)")
    # 排氣管
    bm = bmesh.new()
    for s in (-1, 1):
        rod(bm, (s * 0.36, 2.35, 1.12), (s * 0.42, 1.95, 0.9), 0.04, seg=10)
        rod(bm, (s * 0.44, 2.2, 1.05), (s * 0.5, 1.8, 0.86), 0.035, seg=10)
    ex = bm_obj("exhaust", bm, M_EXH, smooth=True, parent=RIG, origin=(0, 2.1, 1.0))
    pop(ex, t0 + 76)
    # 螺旋槳
    prop = empty("prop", (0, 3.15, 1.56), parent=RIG)
    prop.rotation_mode = "XYZ"
    bm = bmesh.new(); cyl(bm, (0, 3.12, 1.56), 0.15, 0.15, 0.12, seg=24, axis="Y")
    hub = bm_obj("prop_hub", bm, M_DARK, smooth=True, parent=prop, origin=(0, 3.15, 1.56))
    pop(hub, t0 + 86)
    for b in range(3):
        bm = bmesh.new()
        secs = []
        rs = [0.12, 0.2, 0.35, 0.5, 0.65, 0.8, 0.92, 1.02, 1.1, 1.15]
        for r in rs:
            u = (r - 0.12) / 1.03
            chord = 0.11 + 0.17 * math.sin(math.pi * min(1, u * 1.15)) * (1 - 0.35 * u)
            if r > 1.08:
                chord *= 0.55 + 0.45 * (1.15 - r) / 0.07
            th = 0.06 - 0.04 * u
            tw = (38 - 26 * u) * DEG
            prof, _, _ = airfoil(t=0.12, m=0.03, n=8)
            pts = []
            for xc, zc in prof:
                px, py = (xc - 0.35) * chord, zc * chord * th / 0.12 * 1.6
                # 弦在 x、厚度在 y，繞半徑軸扭轉
                qx = px * math.cos(tw) - py * math.sin(tw)
                qy = px * math.sin(tw) + py * math.cos(tw)
                pts.append(Vector((qx, qy, r)))
            secs.append(pts)
        loft(bm, secs)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(b * 2 * math.pi / 3, 3, "Y"), verts=bm.verts[:])
        bmesh.ops.translate(bm, vec=Vector((0, 3.15, 1.56)), verts=bm.verts[:])
        bl = bm_obj(f"blade{b}", bm, M_BLADE, smooth=True, parent=prop, origin=(0, 3.15, 1.56))
        pop(bl, t0 + 96 + b * 5)
    cue(t0 + 96, "3 prop blades grow out of the hub")
    prof = [(0.0, 3.62), (0.06, 3.6), (0.12, 3.53), (0.165, 3.42), (0.19, 3.3), (0.2, 3.17), (0.0, 3.17)]
    bm = bmesh.new(); lathe(bm, prof, CX, seg=32)
    sp = bm_obj("spinner", bm, M_CHROME, smooth=True, parent=prop, origin=(0, 3.2, 1.56))
    pop(sp, t0 + 114)
    cue(t0 + 114, "chrome spinner pops on (ding)")
    # 模糊盤（轉速快的時候出現）
    bm = bmesh.new()
    t = bmesh.new()
    bmesh.ops.create_circle(t, cap_ends=True, segments=64, radius=1.17)
    xform(t, Matrix.Translation((0, 3.2, 1.56)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    disc_m = bpy.data.materials.new("blurdisc")
    try:
        disc_m.use_nodes = True
    except Exception:
        pass
    nt = disc_m.node_tree; N, L = nt.nodes, nt.links
    outn = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    bsdf = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tco = N.new("ShaderNodeTexCoord")
    x, y, z = sepv(nt, tco.outputs["Object"])
    r = nm_(nt, "SQRT", nm_(nt, "ADD", nm_(nt, "MULTIPLY", x, x), nm_(nt, "MULTIPLY", z, z)))
    tipm = band(nt, r, 1.0, 1.16, 0.015)
    L.new(mixc(nt, tipm, hexc("#1f1f22"), hexc("#f2b705")), bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.4
    av = nm_(nt, "ADD", 0.1, nm_(nt, "MULTIPLY", tipm, 0.3))
    av = nm_(nt, "MULTIPLY", av, nm_(nt, "SUBTRACT", 1.0, nm_(nt, "MULTIPLY", nm_(nt, "SUBTRACT", r, 1.16), 60.0, clamp=True)))
    L.new(nm_(nt, "MULTIPLY", av, gnode(nt, "DISC_A")), bsdf.inputs["Alpha"])
    disc_m.surface_render_method = "BLENDED"
    disc = bm_obj("prop_disc", bm, disc_m, parent=RIG, origin=(0, 3.2, 1.56))
    hide_at(disc, T["takeoff"] + 28, hidden=False)
    disc.hide_render = True; disc.keyframe_insert("hide_render", frame=1)
    return prop


# ----- 細節 -----
GEAR = {}


def wheel(name, c, R, r, parent, t_pop, hub_r):
    we = empty(name, c, parent=parent)
    we.rotation_mode = "XYZ"
    bm = bmesh.new(); torus(bm, c, R, r, axis="X", seg=32, rseg=12)
    tire = bm_obj(name + "_tire", bm, M_RUBBER, smooth=True, parent=we, origin=c)
    bm = bmesh.new()
    cyl(bm, c, hub_r, hub_r, r * 1.5, seg=24, axis="X")
    ico(bm, (c[0] + math.copysign(r * 0.8, c[0] if c[0] else 1), c[1], c[2]), hub_r * 0.7, sub=2, sz=(0.45, 1, 1))
    for k in range(5):
        a = 2 * math.pi * k / 5
        ico(bm, (c[0] + math.copysign(r * 0.76, c[0] if c[0] else 1), c[1] + hub_r * 0.55 * math.cos(a), c[2] + hub_r * 0.55 * math.sin(a)),
            0.012, sub=1)
    hub = bm_obj(name + "_hub", bm, M_CHROME, smooth=True, parent=we, origin=c)
    pop(tire, t_pop, "drop"); pop(hub, t_pop + 2, "drop")
    return we


def build_details(prop):
    t0 = T["details"]
    # 主起落架（收輪時繞 Y 軸往內轉）
    for s in (-1, 1):
        piv = empty(f"gear_piv{s}", (s * 1.6, 0.05, 1.05), parent=RIG)
        piv.rotation_mode = "XYZ"
        GEAR[s] = piv
        bm = bmesh.new()
        rod(bm, (s * 1.6, 0.05, 1.08), (s * 1.6, 0.02, 0.62), 0.055, seg=14)
        rod(bm, (s * 1.6, 0.02, 0.64), (s * 1.6, 0.0, 0.36), 0.036, seg=14)
        rod(bm, (s * 1.6, 0.0, 0.36), (s * 1.75, 0.0, 0.36), 0.03, seg=10)
        cube(bm, (s * 1.6, 0.09, 0.56), (0.03, 0.12, 0.05), bevel=0.01)       # 扭力臂
        cube(bm, (s * 1.66, -0.04, 0.82), (0.012, 0.22, 0.42), bevel=0.006)   # 起落架艙門
        strut = bm_obj(f"strut{s}", bm, M_CHROME, smooth=True, parent=piv, origin=(s * 1.6, 0.05, 1.05))
        pop(strut, t0 + 4 + (s + 1) * 2, "rise")
        wheel(f"wheel{s}", (s * 1.75, 0.0, 0.36), 0.255, 0.105, piv, t0 + 14 + (s + 1) * 2, 0.17)
    cue(t0 + 14, "main wheels drop and bounce (rubber thump x2)")
    # 尾輪
    bm = bmesh.new()
    rod(bm, (0, -4.5, 1.6), (0, -4.66, 1.1), 0.03, seg=10)
    rod(bm, (-0.06, -4.68, 1.1), (0.06, -4.68, 1.1), 0.02, seg=8)
    tw_strut = bm_obj("tailstrut", bm, M_CHROME, smooth=True, parent=RIG, origin=(0, -4.5, 1.6))
    pop(tw_strut, t0 + 22, "rise")
    GEAR["tail"] = wheel("tailwheel", (0.0, -4.68, 1.04), 0.095, 0.045, RIG, t0 + 26, 0.06)
    # 座艙：座椅、儀表板、飛行員
    bm = bmesh.new()
    cube(bm, (0, -0.95, 1.72), (0.5, 0.12, 0.5), bevel=0.04)
    cube(bm, (0, -0.8, 1.52), (0.5, 0.45, 0.1), bevel=0.03)
    seat = bm_obj("seat", bm, M_SEAT, parent=RIG, origin=(0, -0.85, 1.5))
    bm = bmesh.new(); cube(bm, (0, 0.12, 2.05), (0.8, 0.08, 0.26), bevel=0.02)
    for k in range(5):
        cyl(bm, (-0.24 + k * 0.12, 0.075, 2.06 + (0.05 if k % 2 else -0.05)), 0.035, 0.035, 0.012, seg=16, axis="Y")
    dash = bm_obj("dashboard", bm, M_DARK, parent=RIG, origin=(0, 0.1, 2.0))
    pop(seat, t0 + 64); pop(dash, t0 + 66)
    bm = bmesh.new()
    ico(bm, (0, -0.82, 1.98), 0.2, sub=2, sz=(1.15, 0.85, 1.2))
    jacket = bm_obj("pilot_body", bm, M_LEATHER, smooth=True, parent=RIG, origin=(0, -0.82, 1.9))
    bm = bmesh.new(); ico(bm, (0, -0.78, 2.33), 0.11, sub=3, sz=(0.9, 1, 1.1))
    head = bm_obj("pilot_head", bm, M_SKIN, smooth=True, parent=RIG, origin=(0, -0.78, 2.3))
    bm = bmesh.new()
    ico(bm, (0, -0.8, 2.37), 0.118, sub=3, sz=(0.95, 1.05, 0.95))
    cube(bm, (0, -0.8, 2.26), (0.27, 0.16, 0.12))
    helmet = bm_obj("pilot_helmet", bm, M_LEATHER, smooth=True, parent=RIG, origin=(0, -0.8, 2.37))
    bm = bmesh.new()
    for s in (-1, 1):
        torus(bm, (s * 0.045, -0.69, 2.42), 0.03, 0.009, axis="Y", seg=16, rseg=6)
    gog = bm_obj("goggles", bm, M_CHROME, smooth=True, parent=RIG, origin=(0, -0.69, 2.42))
    bm = bmesh.new(); torus(bm, (0, -0.8, 2.2), 0.09, 0.035, axis="Z", seg=20, rseg=8)
    scarf = bm_obj("scarf", bm, M_SCARF, smooth=True, parent=RIG, origin=(0, -0.8, 2.2))
    for i, o in enumerate((jacket, head, helmet, gog, scarf)):
        pop(o, t0 + 70 + i * 2, "drop" if i == 0 else "grow")
    cue(t0 + 70, "pilot drops into the seat (cartoon plop)")
    # 座艙罩：擋風玻璃固定、後段滑動
    def canopy_h(y):
        return 0.34 * sstep(0.34, 0.0, y) * (1 - sstep(-1.2, -1.75, y))

    def canopy_ring(y, n=14, g=0.0):
        hw, hh, zc = fus(y)
        zb = zc + hh * 0.5
        w = fus_side_x(y, zb) * 0.98
        ztop = fus_top(y) + canopy_h(y)
        pts = []
        for i in range(n + 1):
            a = math.pi * i / n
            pts.append(Vector(((w + g) * math.cos(a), y, zb + (ztop - zb + g) * math.sin(a) ** 0.75)))
        return pts

    def canopy_part(y0, y1, nm, origin):
        ys = [y0 + (y1 - y0) * i / 10 for i in range(11)]
        bm = bmesh.new(); loft(bm, [canopy_ring(y) for y in ys], closed=False)
        g = bm_obj(nm + "_glass", bm, M_GLASS, smooth=True, parent=RIG, origin=origin)
        bm = bmesh.new()
        for y in (y0, y1):
            tube(bm, canopy_ring(y, g=0.006), 0.018, seg=6)
        tube(bm, [canopy_ring(y, g=0.008)[7] for y in ys], 0.014, seg=6)
        for k in (0, 14):
            tube(bm, [canopy_ring(y, g=0.004)[k] for y in ys], 0.016, seg=6)
        f = bm_obj(nm + "_frame", bm, M_FRAME, smooth=True, parent=RIG, origin=origin)
        return g, f
    wg, wf = canopy_part(0.36, -0.3, "windscreen", (0, 0.0, 2.3))
    sg, sf = canopy_part(-0.3, -1.78, "slider", (0, -1.0, 2.3))
    pop(wg, t0 + 80); pop(wf, t0 + 80)
    pop(sg, t0 + 84, "slide", off=(0, -0.9, 0.0), dur=16); pop(sf, t0 + 84, "slide", off=(0, -0.9, 0.0), dur=16)
    cue(t0 + 100, "canopy slides shut (click)")
    # 蒙皮接縫＋鉚釘
    bm = bmesh.new()
    seams = [1.75, 0.5, -1.9, -2.95, -3.95]
    for y in seams:
        tube(bm, sring(y, *fus(y), n=48, grow=0.004), 0.0055, seg=5, closed=True)
    for xa in (3.0, 4.85):     # 副翼縫
        for s in (-1, 1):
            tube(bm, [Vector((s * xa, p.y, p.z + 0.006)) for p in (wing_upper(xa, f) for f in (0.72, 0.8, 0.9, 0.99))], 0.005, seg=5)
    for s in (-1, 1):
        tube(bm, [Vector((s * p.x, p.y, p.z + 0.006)) for p in (wing_upper(x, 0.72) for x in [3.0 + i * 0.185 for i in range(11)])], 0.005, seg=5)
    pl = bm_obj("panel_lines", bm, M_PANEL, smooth=True, parent=RIG)
    pop(pl, t0 + 96)
    n_riv = 0
    for g_i, ygrp in enumerate((seams[:2], seams[2:3], seams[3:])):
        bm = bmesh.new()
        for y in ygrp:
            for dy in (-0.03, 0.03):
                pts = sring(y + dy, *fus(y + dy), n=64, grow=0.0)
                for p in pts:
                    ico(bm, p, 0.0085, sub=1)
                    n_riv += 1
        if g_i == 0:
            for s in (-1, 1):
                for frac in (0.25, 0.72):
                    xa = 0.75
                    while xa < 4.9:
                        p = wing_upper(xa, frac)
                        ico(bm, (s * p.x, p.y, p.z), 0.0085, sub=1)
                        n_riv += 1
                        xa += 0.09
        rv = bm_obj(f"rivets{g_i}", bm, M_RIVET, smooth=True, parent=RIG, origin=(0, ygrp[0], 1.6))
        pop(rv, t0 + 104 + g_i * 5)
    stat("rivets", n_riv)
    cue(t0 + 104, f"{n_riv} rivets sparkle in (3 quick shimmers)")
    # 天線
    top = fus_top(-2.1)
    bm = bmesh.new(); rod(bm, (0, -2.1, top - 0.05), (0, -2.32, top + 0.42), 0.014, seg=8)
    mast = bm_obj("antenna", bm, M_DARK, parent=RIG, origin=(0, -2.1, top))
    pop(mast, t0 + 116, "rise")
    cu = bpy.data.curves.new("antenna_wire", "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = 0.005; cu.bevel_resolution = 1
    a, b = Vector((0, -2.32, top + 0.42)), Vector((0, -4.6, 3.02))
    pts = [a.lerp(b, i / 11) - Vector((0, 0, 0.04 * 4 * (i / 11) * (1 - i / 11))) for i in range(12)]
    spn = cu.splines.new("POLY"); spn.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        spn.points[i].co = (*p, 1)
    wire = bpy.data.objects.new("antenna_wire", cu); C_PLANE.objects.link(wire)
    wire.parent = RIG
    cu.materials.append(M_DARK)
    cu.bevel_factor_end = 0.0; cu.keyframe_insert("bevel_factor_end", frame=t0 + 118)
    cu.bevel_factor_end = 1.0; cu.keyframe_insert("bevel_factor_end", frame=t0 + 134)
    # 翼尖航行燈、尾燈、空速管、踏板
    for s, mm in ((-1, M_NAVR), (1, M_NAVG)):
        le, c, z, t, k = wing_geom(5.25)
        bm = bmesh.new(); ico(bm, (s * 5.27, le - 0.25 * c + 0.05, z + 0.01), 0.04, sub=2, sz=(1, 1.6, 0.8))
        pop(bm_obj(f"navlight{s}", bm, mm, smooth=True, parent=RIG, origin=(s * 5.27, le - 0.2 * c, z)), t0 + 124)
    bm = bmesh.new(); ico(bm, (0, -5.04, 1.86), 0.03, sub=2)
    pop(bm_obj("strobe", bm, M_STROBE, smooth=True, parent=RIG, origin=(0, -5.04, 1.86)), t0 + 126)
    le, c, z, t, k = wing_geom(3.6)
    bm = bmesh.new(); rod(bm, (-3.6, le - 0.2 * c, z - 0.12), (-3.6, le + 0.35, z - 0.12), 0.012, seg=8)
    rod(bm, (-3.6, le - 0.2 * c, z - 0.02), (-3.6, le - 0.2 * c, z - 0.12), 0.01, seg=6)
    pop(bm_obj("pitot", bm, M_CHROME, parent=RIG, origin=(-3.6, le, z - 0.1)), t0 + 128)
    cue(t0 + 124, "wingtip nav lights + pitot + antenna wire")


def glyphs():
    """仿註冊號：5 個方塊字形（不是真的註冊號），兩側各一組，塗裝掃過時彈出。"""
    G5 = [["010", "111", "101", "111", "010"], ["111", "010", "010", "010", "111"], ["000", "000", "111", "000", "000"],
          ["101", "101", "111", "001", "001"], ["111", "001", "011", "001", "111"]]
    px = 0.03
    zc = 1.5
    obs = []
    for s in (-1, 1):
        for gi, g in enumerate(G5):
            bm = bmesh.new()
            y0 = -1.95 - gi * 0.125 if s > 0 else -1.95 - (4 - gi) * 0.125
            for r, row in enumerate(g):
                for c, ch in enumerate(row):
                    if ch == "1":
                        cc = (c if s > 0 else 2 - c)
                        yy = y0 - cc * px
                        zz = zc + (2 - r) * px
                        xx = s * (fus_side_x(yy, zz) + 0.002)
                        cube(bm, (xx, yy, zz), (0.006, px * 0.92, px * 0.92))
            ob = bm_obj(f"glyph{s}_{gi}", bm, M_MARK, parent=RIG, origin=(s * 0.4, y0, zc))
            obs.append((ob, y0))
    return obs


def build_paint():
    t0 = T["paint"]
    for ob, y0 in glyphs():
        # 掃描線經過 y0 時彈出：WIPE = -y0
        f = t0 + 6 + 94 * (-y0 + 4.5) / 11.0
        pop(ob, f + 4)
    cue(t0 + 6, "paint scan line sweeps nose→tail (rising synth sweep, 94 frames)")
    cue(t0 + 70, "registration glyphs stamp on (5 stamps)")


build_fuselage()
build_stand()
build_wings()
PROP = build_engine()
build_details(PROP)
build_paint()

# =====================================================================
#                                機場
# =====================================================================
def ground_fn(nt, co):
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    p = geo.outputs["Position"]
    vor = nt.nodes.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 0.006
    nt.links.new(p, vor.inputs["Vector"])
    cr_ = nt.nodes.new("ShaderNodeValToRGB"); e = cr_.color_ramp.elements
    e[0].position, e[0].color = 0.0, (*hexc("#5d7a3a"), 1)
    e[1].position, e[1].color = 1.0, (*hexc("#8a8a4a"), 1)
    el = e.new(0.45); el.color = (*hexc("#476b31"), 1)
    el = e.new(0.75); el.color = (*hexc("#a89a5c"), 1)
    nt.links.new(vor.outputs["Distance"], cr_.inputs["Fac"])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.35; nz.inputs["Detail"].default_value = 8
    nt.links.new(p, nz.inputs["Vector"])
    near = mixc(nt, nz.outputs["Fac"], hexc("#4f7334"), hexc("#7d9a45"))
    s = sepv(nt, p)
    d = nm_(nt, "ABSOLUTE", s[0])
    fac = nm_(nt, "MULTIPLY", nm_(nt, "SUBTRACT", d, 40.0), 0.02, clamp=True)
    return mixc(nt, fac, near, cr_.outputs["Color"])


def asphalt_fn(nt, co):
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    p = geo.outputs["Position"]
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.5; nz.inputs["Detail"].default_value = 10
    nt.links.new(p, nz.inputs["Vector"])
    s = sepv(nt, p)
    stain = band(nt, nm_(nt, "ABSOLUTE", s[0]), 0.6, 2.4, 0.8)
    base = mixc(nt, nz.outputs["Fac"], hexc("#3b3c3f"), hexc("#5c5d60"))
    return mixc(nt, nm_(nt, "MULTIPLY", stain, 0.5), base, hexc("#26262a"))


REV = ("REV_A", "R", 1)
M_GROUND = mat("ground", None, rough=0.95, col_fn=ground_fn, wipe=False, reveal=REV, haze=520.0, spec=0.2)
M_ASPH = mat("asphalt", None, rough=0.7, col_fn=asphalt_fn, wipe=False, reveal=REV, haze=520.0, spec=0.3)
M_PAINT = mat("runway_paint", hexc("#e6e3da"), rough=0.6, wipe=False, reveal=REV, haze=520.0)
M_RLIGHT = mat("runway_light", hexc("#fff1cf"), rough=0.3, emis=hexc("#ffdca0"), ek=12.0, wipe=False, reveal=REV)


MARK_Z = 0.03   # 標線底面離跑道 2.5cm：原本跟跑道面同高；遠景閃爍主因見相機迴圈的 clip_start（2026-12-19 使用者回報）


def build_ground():
    bm = bmesh.new()
    t = bmesh.new()
    bmesh.ops.create_grid(t, x_segments=1, y_segments=1, size=3000)
    xform(t, Matrix.Translation((0, 400, -0.02)))
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    bm_obj("ground", bm, M_GROUND, coll_=C_FIELD)
    bm = bmesh.new(); cube(bm, (0, 320, -0.03), (14, 760, 0.06))
    bm_obj("runway", bm, M_ASPH, coll_=C_FIELD)
    bm = bmesh.new()
    y = -48
    while y < 690:
        cube(bm, (0, y + 4, MARK_Z), (0.35, 8, 0.01)); y += 16
    for s in (-1, 1):
        cube(bm, (s * 6.6, 320, MARK_Z), (0.25, 760, 0.01))
        for k in range(6):
            cube(bm, (s * (1.6 + k * 0.8), -50, MARK_Z), (0.45, 12, 0.01))
    bm_obj("runway_marks", bm, M_PAINT, coll_=C_FIELD)
    bm = bmesh.new(); bm2 = bmesh.new()
    y = -55
    n = 0
    while y < 690:
        for s in (-1, 1):
            cyl(bm, (s * 7.45, y, 0.15), 0.04, 0.04, 0.3, seg=8)
            cyl(bm2, (s * 7.45, y, 0.33), 0.07, 0.06, 0.08, seg=10)
            n += 1
        y += 30
    bm_obj("rl_posts", bm, mat("rlpost", hexc("#3d4a3a"), rough=0.6, wipe=False, reveal=REV), coll_=C_FIELD)
    bm_obj("rl_caps", bm2, M_RLIGHT, coll_=C_FIELD)
    stat("runway_lights", n)
    stat("runway_length_m", 760)
    cue(FA + 4, "ground ripples outward from under the plane (low boom + rising swell, 95 frames)")


def popd(ob, d, kind="rise"):
    pop(ob, f_at_radius(d) + 2, kind)


def build_buildings():
    # 機庫（門朝跑道）
    hx, hy = 34.0, -30.0
    W, D, H = 18.0, 24.0, 6.5
    corr = mat("corrugated", hexc("#cfd0cc"), rough=0.45, metal=0.6, wipe=False, haze=520.0)
    nt = corr.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    wv = nt.nodes.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 0.6
    geo = nt.nodes.new("ShaderNodeNewGeometry"); nt.links.new(geo.outputs["Position"], wv.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.4
    nt.links.new(wv.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bm = bmesh.new()
    cube(bm, (hx, hy, H / 2), (W, D, H), bevel=0.05)
    body = bm_obj("hangar", bm, corr, origin=(hx, hy, 0), coll_=C_FIELD)
    bm = bmesh.new()
    t = bmesh.new()
    vs = [t.verts.new(v) for v in ((-W / 2 - 0.4, 0, 0), (W / 2 + 0.4, 0, 0), (0, 0, 2.4))]
    f = t.faces.new(vs)
    r = bmesh.ops.extrude_face_region(t, geom=[f])
    bmesh.ops.translate(t, vec=(0, D + 0.8, 0), verts=[v for v in r["geom"] if isinstance(v, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    xform(t, Matrix.Translation((hx, hy - D / 2 - 0.4, H)) @ Matrix.Rotation(0, 4, "Z"))
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    roof = bm_obj("hangar_roof", bm, mat("roof", hexc("#7f858c"), rough=0.5, metal=0.5, wipe=False, haze=520.0),
                  origin=(hx, hy, H), coll_=C_FIELD)
    # 門：朝 -X（跑道）；暗的機庫內部 + 兩片拉門
    bm = bmesh.new(); cube(bm, (hx - W / 2 - 0.02, hy, 2.6), (0.06, 14, 5.2))
    dark = bm_obj("hangar_inside", bm, mat("hangar_dark", hexc("#141416"), rough=0.9, wipe=False), origin=(hx - W / 2, hy, 0),
                  coll_=C_FIELD)
    bm = bmesh.new()
    for s in (-1, 1):
        cube(bm, (hx - W / 2 - 0.15, hy + s * 9.5, 2.7), (0.12, 5.0, 5.4), bevel=0.03)
    doors = bm_obj("hangar_doors", bm, mat("door", hexc("#9aa3a8"), rough=0.5, metal=0.5, wipe=False, haze=520.0),
                   origin=(hx - W / 2, hy, 0), coll_=C_FIELD)
    bm = bmesh.new()
    for k in range(6):
        cube(bm, (hx - 5 + k * 2.2, hy + D / 2 + 0.03, 4.6), (1.3, 0.06, 0.7))
    win = bm_obj("hangar_windows", bm, mat("hwin", hexc("#2b2620"), rough=0.2, emis=hexc("#ffbf7a"), ek=3.0, wipe=False),
                 origin=(hx, hy + D / 2, 4.6), coll_=C_FIELD)
    d = Vector((hx, hy)).length - 10
    for i, o in enumerate((body, roof, dark, doors, win)):
        popd(o, d + i * 3, "rise" if i < 2 else "grow")
    cue(f_at_radius(d) + 2, "hangar rises (big metallic whoomp)")
    # 辦公小屋＋油槽
    bm = bmesh.new(); cube(bm, (22, -14, 1.6), (5, 7, 3.2), bevel=0.04)
    shed = bm_obj("office", bm, mat("office", hexc("#e8dcc4"), rough=0.8, wipe=False, haze=520.0), origin=(22, -14, 0), coll_=C_FIELD)
    bm = bmesh.new()
    t = bmesh.new()
    vs = [t.verts.new(v) for v in ((-3.0, 0, 0), (3.0, 0, 0), (0, 0, 1.3))]
    f = t.faces.new(vs); r = bmesh.ops.extrude_face_region(t, geom=[f])
    bmesh.ops.translate(t, vec=(0, 8, 0), verts=[v for v in r["geom"] if isinstance(v, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    xform(t, Matrix.Translation((22, -18, 3.2)))
    me = bpy.data.meshes.new("_tmp"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    sroof = bm_obj("office_roof", bm, mat("redroof", hexc("#8f3a2c"), rough=0.7, wipe=False, haze=520.0), origin=(22, -14, 3.2),
                   coll_=C_FIELD)
    bm = bmesh.new()
    for yy in (-16, -12):
        cube(bm, (19.47, yy, 1.8), (0.06, 1.4, 1.0))
    owin = bm_obj("office_win", bm, mat("owin", hexc("#2b2620"), rough=0.2, emis=hexc("#ffc890"), ek=4.0, wipe=False),
                  origin=(19.5, -14, 1.8), coll_=C_FIELD)
    bm = bmesh.new(); cyl(bm, (28, -6, 1.6), 1.1, 1.1, 4.5, seg=24, axis="Y")
    for yy in (-7.6, -4.4):
        cube(bm, (28, yy, 0.45), (1.6, 0.25, 0.9))
    tank = bm_obj("fuel_tank", bm, mat("tank", hexc("#d8d3c4"), rough=0.4, metal=0.3, wipe=False, haze=520.0),
                  origin=(28, -6, 0), coll_=C_FIELD)
    for i, o in enumerate((shed, sroof, owin, tank)):
        popd(o, Vector((24, -12)).length + i * 2, "rise" if i != 2 else "grow")


WINDSOCK = {}


def build_windsock():
    x, y = 13.0, -12.0
    bm = bmesh.new()
    cyl(bm, (x, y, 2.6), 0.05, 0.04, 5.2, seg=10)
    cyl(bm, (x, y, 0.06), 0.4, 0.45, 0.12, seg=16)
    pole = bm_obj("windsock_pole", bm, mat("pole", hexc("#e8e6e1"), rough=0.5, wipe=False), origin=(x, y, 0), coll_=C_FIELD)
    piv = bpy.data.objects.new("windsock_piv", None); C_FIELD.objects.link(piv); piv.location = (x, y, 5.1)
    piv.rotation_mode = "XYZ"
    ring = []
    secs = []
    n = 8
    for i in range(n + 1):
        u = i / n
        r = 0.32 - 0.17 * u
        secs.append([Vector((r * math.cos(2 * math.pi * k / 16), -0.15 - u * 2.1, -0.08 * u * u + r * math.sin(2 * math.pi * k / 16)))
                     for k in range(16)])
    bm = bmesh.new(); loft(bm, secs, cap0=False, cap1=False)
    torus(bm, (0, -0.15, 0), 0.32, 0.015, axis="Y", seg=20, rseg=5)

    def sock_fn(nt, co):
        x_, y_, z_ = sepv(nt, co)
        wv = nm_(nt, "FRACT", nm_(nt, "MULTIPLY", nm_(nt, "ADD", y_, 0.15), -5 / 2.1))
        return mixc(nt, above(nt, wv, 0.5, 0.02), hexc("#d8321e"), hexc("#f2eee6"))
    sm = mat("sock", None, rough=0.8, col_fn=sock_fn, wipe=False)
    sock = bm_obj("windsock", bm, sm, smooth=True, coll_=C_FIELD)
    sock.parent = piv
    popd(pole, Vector((x, y)).length, "rise")
    pop(sock, f_at_radius(Vector((x, y)).length) + 10, "drop")
    cue(f_at_radius(Vector((x, y)).length) + 10, "windsock drops on and starts flapping")
    for f in range(1, T["end"] + 2, 2):
        piv.rotation_euler = (0.06 * math.sin(f * 0.37) + 0.03 * math.sin(f * 0.91), 0.05 * math.sin(f * 0.53),
                              -0.35 + 0.12 * math.sin(f * 0.21) + 0.05 * math.sin(f * 0.67))
        piv.keyframe_insert("rotation_euler", frame=f)


def build_fence():
    posts = []
    for y in range(-80, 260, 4):
        posts.append((-22.0, float(y)))
    for x in range(-60, 61, 4):
        posts.append((float(x), -84.0))
    chunks = {}
    for p in posts:
        k = int(Vector(p).length // 12)
        chunks.setdefault(k, []).append(p)
    pm = mat("fencepost", hexc("#7a5c3e"), rough=0.85, wipe=False, haze=520.0)
    for k, ps in chunks.items():
        bm = bmesh.new()
        for (x, y) in ps:
            cube(bm, (x, y, 0.6), (0.12, 0.12, 1.2), rz=random.uniform(-0.1, 0.1), bevel=0.02)
        c = Vector((sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps), 0))
        ob = bm_obj(f"fence{k}", bm, pm, origin=c, coll_=C_FIELD)
        popd(ob, k * 12 + 6, "rise")
    wm = mat("fencewire", hexc("#3b3b3b"), rough=0.6, wipe=False)
    for zz in (0.45, 0.85, 1.1):
        for a, b in (((-22, -80), (-22, 256)), ((-60, -84), (60, -84))):
            cu = bpy.data.curves.new("fw", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.008
            spn = cu.splines.new("POLY"); spn.points.add(1)
            spn.points[0].co = (a[0], a[1], zz, 1); spn.points[1].co = (b[0], b[1], zz, 1)
            ob = bpy.data.objects.new("fencewire", cu); C_FIELD.objects.link(ob); cu.materials.append(wm)
            cu.bevel_factor_end = 0.0; cu.keyframe_insert("bevel_factor_end", frame=FA + 22)
            cu.bevel_factor_end = 1.0; cu.keyframe_insert("bevel_factor_end", frame=FA + 60)
    stat("fence_posts", len(posts))


# ----- 草、花、樹（Geometry Nodes 撒點，半徑跟著機場長大）-----
def gn_scatter(name, area_faces, src, density, smin, smax, tilt, seed):
    bm = bmesh.new()
    for (x0, y0, x1, y1) in area_faces:
        vs = [bm.verts.new(v) for v in ((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0))]
        bm.faces.new(vs)
    area = sum(abs(x1 - x0) * abs(y1 - y0) for (x0, y0, x1, y1) in area_faces)
    stat(name + "_instances", int(area * density))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); C_FIELD.objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    try:
        dist.distribute_method = "RANDOM"
    except Exception:
        pass
    L.new(gi.outputs[0], dist.inputs["Mesh"])
    dist.inputs["Density"].default_value = density
    dist.inputs["Seed"].default_value = seed
    pos = N.new("GeometryNodeInputPosition")
    wn = N.new("ShaderNodeTexWhiteNoise"); wn.noise_dimensions = "3D"
    L.new(pos.outputs[0], wn.inputs["Vector"])
    sub = N.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"; sub.inputs[1].default_value = (0.5, 0.5, 0.5)
    L.new(wn.outputs["Color"], sub.inputs[0])
    mul = N.new("ShaderNodeVectorMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = (2 * tilt, 2 * tilt, 0)
    L.new(sub.outputs[0], mul.inputs[0])
    rz = N.new("ShaderNodeCombineXYZ")
    m_ = N.new("ShaderNodeMath"); m_.operation = "MULTIPLY"; m_.inputs[1].default_value = 6.2832
    L.new(wn.outputs["Value"], m_.inputs[0]); L.new(m_.outputs[0], rz.inputs["Z"])
    addv = N.new("ShaderNodeVectorMath"); addv.operation = "ADD"
    L.new(mul.outputs[0], addv.inputs[0]); L.new(rz.outputs[0], addv.inputs[1])
    e2r = N.new("FunctionNodeEulerToRotation"); L.new(addv.outputs[0], e2r.inputs[0])
    # 尺寸：隨機 × 機場半徑長大係數
    sepc = N.new("ShaderNodeSeparateXYZ"); L.new(wn.outputs["Color"], sepc.inputs[0])
    sz = N.new("ShaderNodeMapRange"); sz.inputs["To Min"].default_value = smin; sz.inputs["To Max"].default_value = smax
    L.new(sepc.outputs["Z"], sz.inputs["Value"])
    flat = N.new("ShaderNodeVectorMath"); flat.operation = "MULTIPLY"; flat.inputs[1].default_value = (1, 1, 0)
    L.new(pos.outputs[0], flat.inputs[0])
    ln = N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L.new(flat.outputs[0], ln.inputs[0])
    tm = N.new("GeometryNodeInputSceneTime")
    u = N.new("ShaderNodeMapRange"); u.clamp = True
    u.inputs["From Min"].default_value = FA; u.inputs["From Max"].default_value = FA + RA_DUR
    L.new(tm.outputs["Frame"], u.inputs["Value"])
    u2 = N.new("ShaderNodeMath"); u2.operation = "MULTIPLY"; L.new(u.outputs[0], u2.inputs[0]); L.new(u.outputs[0], u2.inputs[1])
    u12 = N.new("ShaderNodeMath"); u12.operation = "MULTIPLY"; u12.use_clamp = True; u12.inputs[1].default_value = 12.0
    L.new(u.outputs[0], u12.inputs[0])
    lin = N.new("ShaderNodeMath"); lin.operation = "MULTIPLY_ADD"; L.new(u12.outputs[0], lin.inputs[0])
    lin.inputs[1].default_value = 9.0; lin.inputs[2].default_value = -1.0
    R = N.new("ShaderNodeMath"); R.operation = "MULTIPLY_ADD"; L.new(u2.outputs[0], R.inputs[0])
    R.inputs[1].default_value = 1600.0; L.new(lin.outputs[0], R.inputs[2])
    dif = N.new("ShaderNodeMath"); dif.operation = "SUBTRACT"; L.new(R.outputs[0], dif.inputs[0]); L.new(ln.outputs["Value"], dif.inputs[1])
    gf = N.new("ShaderNodeMath"); gf.operation = "MULTIPLY"; gf.use_clamp = True; gf.inputs[1].default_value = 0.4
    L.new(dif.outputs[0], gf.inputs[0])
    sc_ = N.new("ShaderNodeMath"); sc_.operation = "MULTIPLY"; L.new(sz.outputs["Result"], sc_.inputs[0]); L.new(gf.outputs[0], sc_.inputs[1])
    oi = N.new("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = src
    inst = N.new("GeometryNodeInstanceOnPoints")
    L.new(dist.outputs["Points"], inst.inputs["Points"]); L.new(oi.outputs["Geometry"], inst.inputs["Instance"])
    L.new(e2r.outputs[0], inst.inputs["Rotation"]); L.new(sc_.outputs[0], inst.inputs["Scale"])
    L.new(inst.outputs[0], go.inputs[0])
    md = ob.modifiers.new(name, "NODES"); md.node_group = ng
    if name != "trees":
        ob.visible_shadow = False
    return ob


def src_obj(name, bm, mats):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m_ in mats:
        me.materials.append(m_)
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    o.hide_render = True; o.hide_viewport = True
    for p in me.polygons:
        p.use_smooth = True
    return o


def tuft(nb=5, hmin=0.22, hmax=0.45, seed=0):
    rnd = random.Random(seed)
    bm = bmesh.new()
    lay = bm.verts.layers.float.new("hgt")
    for k in range(nb):
        a = 2 * math.pi * k / nb + rnd.uniform(-0.4, 0.4)
        h = rnd.uniform(hmin, hmax)
        w = rnd.uniform(0.012, 0.022)
        lean = rnd.uniform(0.05, 0.22) * h
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0))
        base = d * rnd.uniform(0.0, 0.04)
        rows = []
        for i in range(4):
            t = i / 4
            c = base + d * lean * t * t + Vector((0, 0, h * t))
            ww = w * (1 - t * 0.85)
            v1 = bm.verts.new(c - side * ww); v2 = bm.verts.new(c + side * ww)
            v1[lay] = t; v2[lay] = t
            rows.append((v1, v2))
        tip = bm.verts.new(base + d * lean + Vector((0, 0, h))); tip[lay] = 1.0
        for (a1, a2), (b1, b2) in zip(rows, rows[1:]):
            bm.faces.new((a1, a2, b2, b1))
        bm.faces.new((rows[-1][0], rows[-1][1], tip))
    return bm


def grass_mat(name, dark, light, tip):
    m = mat(name, dark, rough=0.55, wipe=False, haze=520.0, spec=0.35)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "hgt"
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    c1 = mixc(nt, oi.outputs["Random"], dark, light)
    c2 = mixc(nt, at.outputs["Fac"], hexc("#1f3014"), c1)
    c3 = mixc(nt, nm_(nt, "MULTIPLY", nm_(nt, "MULTIPLY", at.outputs["Fac"], at.outputs["Fac"]), oi.outputs["Random"]), c2, tip)
    nt.links.new(c3, bsdf.inputs["Base Color"])
    return m


def build_vegetation(gk):
    gm = grass_mat("grass", hexc("#3a6524"), hexc("#78a23e"), hexc("#a9bb62"))
    gsrc = src_obj("tuft_src", tuft(5, 0.2, 0.42, 1), [gm])
    gsrc2 = src_obj("tuft_big_src", tuft(6, 0.2, 0.4, 2), [gm])
    fm = mat("flower", [hexc("#f4f1ea"), hexc("#f4f1ea"), hexc("#f3c33a"), hexc("#e2542a")], rough=0.6, wipe=False)
    bm = bmesh.new()
    ico(bm, (0, 0, 0.2), 0.022, sub=1, sz=(1, 1, 0.6))
    fsrc = src_obj("flower_src", bm, [fm])
    gn_scatter("grass_L", [(-15.0, -70.0, -7.25, 270.0)], gsrc, 8.0 * gk, 0.7, 1.3, 0.25, 3)
    gn_scatter("grass_R", [(7.25, -70.0, 14.0, 270.0)], gsrc, 4.0 * gk, 0.7, 1.3, 0.25, 4)
    gn_scatter("grass_fg", [(-14.0, 4.0, -7.1, 18.0), (-14.0, 18.0, -7.4, 110.0)], gsrc2, 16.0 * gk, 0.6, 1.2, 0.35, 5)
    gn_scatter("flowers", [(-14.0, -40.0, -7.4, 200.0), (7.4, -40.0, 13.0, 120.0)], fsrc, 1.2, 0.6, 1.4, 0.0, 6)
    gn_scatter("flowers_fg", [(-15.0, 4.0, -7.4, 30.0)], fsrc, 5.0, 0.7, 1.5, 0.0, 8)
    # 樹：三個樹冠球＋樹幹
    lm = mat("leaves", [hexc("#2e4a22"), hexc("#3f5e27"), hexc("#55702e"), hexc("#2a3f22")], rough=0.8, wipe=False, haze=520.0)
    tm = mat("trunk", hexc("#4a3628"), rough=0.9, wipe=False, haze=520.0)
    bm = bmesh.new()
    cyl(bm, (0, 0, 1.6), 0.25, 0.18, 3.2, seg=8)
    bm.faces.ensure_lookup_table()
    nf = len(bm.faces)
    for (x, y, z, r) in ((0, 0, 4.6, 2.3), (0.9, 0.4, 3.9, 1.7), (-0.8, -0.3, 4.0, 1.8), (0.1, -0.7, 5.6, 1.4)):
        ico(bm, (x, y, z), r, sub=1, sz=(1, 1, 0.9))
    bm.faces.ensure_lookup_table()
    for i, f in enumerate(bm.faces):
        f.material_index = 0 if i < nf else 1
    tsrc = src_obj("tree_src", bm, [tm, lm])
    for p in tsrc.data.polygons:
        p.use_smooth = False
    gn_scatter("trees", [(-420, -320, 420, -150), (-420, -150, -60, 760), (70, -150, 420, 760), (-420, 760, 420, 900),
                         (-60, -150, -30, -95)], tsrc, 0.0028 * P.get("trees", 1.0), 0.8, 1.6, 0.06, 7)
    # 遠山
    hm = mat("hills", hexc("#5b6e4a"), rough=0.9, wipe=False, haze=420.0)
    bm = bmesh.new()
    for (x, y, rx, h) in ((-900, -900, 520, 120), (-200, -1150, 600, 150), (600, -950, 500, 110), (1100, 300, 600, 140),
                          (-1150, 500, 600, 130), (300, 1500, 700, 160), (-700, 1400, 600, 140), (1000, 1300, 550, 120)):
        ico(bm, (x, y, -h * 0.4), rx, sub=3, sz=(1, 0.8, h / rx))
    hills = bm_obj("hills", bm, hm, smooth=True, coll_=C_FIELD)
    pop(hills, f_at_radius(900), "rise")


build_ground()
build_buildings()
build_windsock()
build_fence()
build_vegetation(P.get("grass", 1.0))

# =====================================================================
#                      飛機運動（物理近似）與相機
# =====================================================================
FR_CRANK = T["takeoff"] + 10       # 840 啟動馬達
FR_CATCH = T["takeoff"] + 28       # 858 點火
FR_ROLL = T["takeoff"] + 55        # 885 鬆煞車滑跑
T_LO = 4.75                        # 滑跑後幾秒離地


def settle_pitch(f):
    d0 = T["details"] + 46        # 476
    keys = [(d0, 0.0), (d0 + 18, 11.5), (d0 + 24, 10.8), (d0 + 30, 11.0)]
    if f <= keys[0][0]:
        return 0.0
    for (fa, a), (fb, b) in zip(keys, keys[1:]):
        if f <= fb:
            u = (f - fa) / (fb - fa)
            if fa == d0:
                return a + (b - a) * u * u            # 自由落下（加速）
            return a + (b - a) * sstep(0, 1, u)
    return 11.0


STATE = {}


def simulate():
    x = y = z = 0.0
    v = 0.0
    wang = tang = pang = 0.0
    wom = tom = 0.0
    for f in range(1, T["end"] + 40):
        t = (f - FR_ROLL) / 24.0
        pitch = settle_pitch(f)
        psi = 16 * DEG * sstep(1100, 1250, f)
        if f >= FR_ROLL:
            a_g = 5.4 * sstep(0, 0.7, t)
            a = a_g + (1.0 - a_g) * sstep(T_LO, T_LO + 2.0, t)
            v += a / 24
            vz = 4.2 * sstep(T_LO, T_LO + 2.6, t)
            x += -math.sin(psi) * v / 24
            y += math.cos(psi) * v / 24
            z += vz / 24
            pitch = 11 + (1.5 - 11) * sstep(2.3, 3.4, t) + (8.5 - 1.5) * sstep(4.15, 4.95, t) + (11.5 - 8.5) * sstep(5.0, 7.5, t)
        dpsi = 16 * (sstep(1100, 1250, f + 1) - sstep(1100, 1250, f - 1)) / 2
        roll = -dpsi * 70
        # 輪子：著地時 v/r，離地後減速
        if z < 0.05 and f >= FR_ROLL:
            wom = v / 0.36 / 24
        else:
            wom *= 0.9
        wang += wom
        on_tail = pitch > 6 and z < 0.05
        if on_tail and f >= FR_ROLL:
            tom = v / 0.14 / 24
        else:
            tom *= 0.9
        tang += tom
        # 螺旋槳（度／格）
        if f < T["engine"] + 125:
            pom = 0.0
        elif f < T["engine"] + 140:
            pom = 7.0 * math.sin(math.pi * (f - T["engine"] - 125) / 15)
        elif FR_CRANK <= f < FR_CATCH:
            pom = 9.0 * (0.35 + 0.65 * abs(math.sin((f - FR_CRANK) * 0.5)))
        elif f >= FR_CATCH:
            pom = 58 - (58 - 14) * math.exp(-(f - FR_CATCH) / 7.0)
            if f >= FR_ROLL:
                pom += 6 * sstep(FR_ROLL, FR_ROLL + 30, f)
        else:
            pom = 0.0
        pang += pom
        gear = 88 * sstep(T["takeoff"] + 200, T["takeoff"] + 240, f)
        STATE[f] = dict(x=x, y=y, z=z, pitch=pitch, roll=roll, yaw=psi / DEG, v=v, wheel=wang, tail=tang, prop=pang, gear=gear)
    return STATE


simulate()
LIFTOFF = next(f for f in sorted(STATE) if STATE[f]["z"] > 0.05)
cue(FR_CRANK, "starter whine + engine coughs (prop jerks)")
cue(FR_CATCH, "engine catches: radial roar + exhaust puffs, prop spins up")
cue(FR_ROLL, "brakes off, full throttle, rolling")
cue(FR_ROLL + int(2.3 * 24), "tail lifts off the runway")
cue(LIFTOFF, "liftoff (wheels leave ground, rumble stops)")
cue(T["takeoff"] + 200, "gear retracts (hydraulic whirr + clunk at +40)")


def rig_matrix(s):
    return Matrix.Translation((s["x"], s["y"], s["z"])) @ Euler((s["pitch"] * DEG, s["roll"] * DEG, s["yaw"] * DEG), "YXZ").to_matrix().to_4x4()


# 寫關鍵格
for f in range(1, T["end"] + 2):
    s = STATE[f]
    if f < T["details"] + 40 and f not in (1, T["details"] + 40):
        continue
    RIG.location = (s["x"], s["y"], s["z"]); RIG.keyframe_insert("location", frame=f)
    RIG.rotation_euler = (s["pitch"] * DEG, s["roll"] * DEG, s["yaw"] * DEG); RIG.keyframe_insert("rotation_euler", frame=f)
for f in range(1, T["end"] + 2):
    s = STATE[f]
    if f < T["engine"] + 120 and f != 1:
        continue
    if T["engine"] + 145 < f < FR_CRANK - 2:
        continue
    PROP.rotation_euler = (0, s["prop"] * DEG, 0); PROP.keyframe_insert("rotation_euler", frame=f)
for f in [1] + list(range(FR_ROLL - 2, T["end"] + 2)):
    s = STATE[f]
    for k in (-1, 1):
        w = bpy.data.objects[f"wheel{k}"]
        w.rotation_euler = (-s["wheel"], 0, 0); w.keyframe_insert("rotation_euler", frame=f)
        GEAR[k].rotation_euler = (0, k * s["gear"] * DEG, 0); GEAR[k].keyframe_insert("rotation_euler", frame=f)
    GEAR["tail"].rotation_euler = (-s["tail"], 0, 0); GEAR["tail"].keyframe_insert("rotation_euler", frame=f)
stat("rig_keyframes", T["end"])

# 排氣煙
puff_m = bpy.data.materials.new("puff")
try:
    puff_m.use_nodes = True
except Exception:
    pass
_nt = puff_m.node_tree
_b = next(n for n in _nt.nodes if n.type == "BSDF_PRINCIPLED")
_b.inputs["Base Color"].default_value = (0.55, 0.55, 0.57, 1); _b.inputs["Roughness"].default_value = 1.0
_oi = _nt.nodes.new("ShaderNodeObjectInfo"); _nt.links.new(_oi.outputs["Alpha"], _b.inputs["Alpha"])
puff_m.surface_render_method = "BLENDED"
for i, f0 in enumerate((FR_CATCH, FR_CATCH + 3, FR_CATCH + 6, FR_CATCH + 10, FR_CATCH + 15)):
    s = rig_matrix(STATE[f0])
    p0 = s @ Vector((-0.5 if i % 2 else 0.5, 1.85, 0.85))
    bm = bmesh.new(); ico(bm, (0, 0, 0), 0.25, sub=2)
    me = bpy.data.meshes.new(f"puff{i}"); bm.to_mesh(me); bm.free(); me.materials.append(puff_m)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(f"puff{i}", me); C_FIELD.objects.link(ob)
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=1)
    ob.hide_render = False; ob.keyframe_insert("hide_render", frame=f0)
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=f0 + 36)
    for df in range(0, 37, 3):
        u = df / 36
        ob.location = p0 + Vector(((0.4 if i % 2 else -0.4) * u, -3.2 * u, 0.6 * u))
        sc_ = 0.4 + 2.4 * u ** 0.6
        ob.scale = (sc_, sc_, sc_)
        ob.color = (1, 1, 1, 0.75 * (1 - u) ** 1.5)
        for path in ("location", "scale", "color"):
            ob.keyframe_insert(path, frame=f0 + df)

# ---------- 世界：日出天空 ----------
world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
wnt = world.node_tree
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord")
nrm = WN.new("ShaderNodeVectorMath"); nrm.operation = "NORMALIZE"; WL.new(tc.outputs["Generated"], nrm.inputs[0])
dvec = nrm.outputs["Vector"]
dz = sepv(wnt, dvec)[2]
mr = WN.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -0.1; mr.inputs["From Max"].default_value = 0.75
WL.new(dz, mr.inputs["Value"])
ramp = WN.new("ShaderNodeValToRGB"); e = ramp.color_ramp.elements
e[0].position, e[0].color = 0.0, (*hexc("#c9ad98"), 1)
e[1].position, e[1].color = 1.0, (*hexc("#8fa6c2"), 1)
for p_, c_ in ((0.115, "#f7c99c"), (0.2, "#f2d9c2"), (0.4, "#dcdcdc"), (0.65, "#b3c0cf")):
    el = e.new(p_); el.color = (*hexc(c_), 1)
WL.new(mr.outputs["Result"], ramp.inputs["Fac"])
dot = WN.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"; dot.inputs[1].default_value = tuple(SUN_VEC)
WL.new(dvec, dot.inputs[0])
dpos = nm_(wnt, "MAXIMUM", dot.outputs["Value"], 0.0)
g_wide = nm_(wnt, "MULTIPLY", nm_(wnt, "POWER", dpos, 5.0), 0.55)
g_mid = nm_(wnt, "MULTIPLY", nm_(wnt, "POWER", dpos, 60.0), 1.6)
g_disc = nm_(wnt, "MULTIPLY", nm_(wnt, "POWER", dpos, 6000.0), 60.0)
hzb = nm_(wnt, "EXPONENT", nm_(wnt, "MULTIPLY", nm_(wnt, "ABSOLUTE", nm_(wnt, "SUBTRACT", dz, 0.02)), -9.0))
g_hz = nm_(wnt, "MULTIPLY", nm_(wnt, "MULTIPLY", nm_(wnt, "POWER", dpos, 3.0), hzb), 0.7)
gsum = nm_(wnt, "ADD", nm_(wnt, "ADD", g_wide, g_mid), nm_(wnt, "ADD", g_disc, g_hz))
warm = WN.new("ShaderNodeVectorMath"); warm.operation = "SCALE"; warm.inputs[0].default_value = (1.0, 0.62, 0.32)
WL.new(gsum, warm.inputs["Scale"])
# 雲：拉長的雜訊，只在地平線上方
cv = WN.new("ShaderNodeVectorMath"); cv.operation = "DIVIDE"
WL.new(dvec, cv.inputs[0])
czv = WN.new("ShaderNodeCombineXYZ")
dzp = nm_(wnt, "ADD", nm_(wnt, "MAXIMUM", dz, 0.0), 0.06)
for k in ("X", "Y", "Z"):
    WL.new(dzp, czv.inputs[k])
WL.new(czv.outputs[0], cv.inputs[1])
cs = WN.new("ShaderNodeVectorMath"); cs.operation = "MULTIPLY"; cs.inputs[1].default_value = (0.5, 1.6, 0.0)
WL.new(cv.outputs[0], cs.inputs[0])
cn = WN.new("ShaderNodeTexNoise"); cn.inputs["Scale"].default_value = 1.2; cn.inputs["Detail"].default_value = 6
cn.inputs["Roughness"].default_value = 0.6
WL.new(cs.outputs[0], cn.inputs["Vector"])
cmask = nm_(wnt, "MULTIPLY", nm_(wnt, "SUBTRACT", cn.outputs["Fac"], 0.5), 2.2, clamp=True)
cmask = nm_(wnt, "MULTIPLY", cmask, band(wnt, dz, 0.015, 0.32, 0.05))
ccol = mixc(wnt, nm_(wnt, "MINIMUM", nm_(wnt, "MULTIPLY", dpos, 1.3), 1.0), hexc("#e6c2b8"), hexc("#ffcf98"))
sky = mixc(wnt, nm_(wnt, "MULTIPLY", cmask, 0.45), ramp.outputs["Color"], ccol)
addc = WN.new("ShaderNodeVectorMath"); addc.operation = "ADD"
WL.new(sky, addc.inputs[0]); WL.new(warm.outputs[0], addc.inputs[1])
WL.new(addc.outputs[0], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("sky", 1.0)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(1.5)
sun.data.energy = P.get("sun", 3.6)
sun.data.color = (1.0, 0.8, 0.6)
sun.rotation_euler = (-SUN_VEC).to_track_quat("-Z", "Y").to_euler()
fill = bpy.data.objects.new("skyfill", bpy.data.lights.new("skyfill", "SUN")); sc.collection.objects.link(fill)
fill.data.energy = 0.5; fill.data.color = (0.75, 0.82, 1.0)
fill.rotation_euler = Vector((0.4, 0.5, -1.0)).to_track_quat("-Z", "Y").to_euler()
try:
    fill.data.use_shadow = False
except Exception:
    pass

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_start = 0.05; cam.data.clip_end = 5000
cam.data.shift_y = -0.06
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
sc.camera = cam
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.focus_object = tgt


def smax(a, b, k):
    return 0.5 * (a + b + math.sqrt((a - b) ** 2 + k * k))


def plane_pt(f, local):
    return rig_matrix(STATE[f]) @ Vector(local)


def cam_take(f):
    """起飛＋成品：先在跑道邊低角度，飛機經過後並行追；離地後變成空對空跟拍。"""
    s = STATE[f]
    Pp = Vector((s["x"], s["y"], s["z"]))
    psi = s["yaw"] * DEG
    Rz = Matrix.Rotation(psi, 3, "Z")
    tg = plane_pt(f, (0, -0.4, 1.45)) - Vector((0, 0, 0.3 * (1 - sstep(LIFTOFF, T["final"], f))))
    gx = -9.0 - 3.2 * sstep(FR_ROLL - 10, FR_ROLL + 60, f)
    g = Vector((gx, smax(9.2, s["y"] - 3.5, 8.0), 0.95 + 0.1 * sstep(FR_ROLL, FR_ROLL + 60, f) + 0.5 * s["z"]))
    keys = [(T["final"] - 60, -12.5, -3.5, -0.4), (T["final"], -12.0, -5.0, -1.0), (T["final"] + 70, -8.0, -12.5, -1.0),
            (T["final"] + 140, 0.5, -12.5, 0.4), (T["end"], 4.2, -12.0, 1.1)]
    ox, oy, oz = cr(keys, f, ends="zero")
    air = Pp + Rz @ Vector((ox, oy, oz))
    air.z += 1.4
    w = sstep(LIFTOFF - 5, T["final"] + 10, f)
    pos = g.lerp(air, w)
    lens = 26 - 2 * sstep(FR_ROLL, FR_ROLL + 90, f) + 4 * sstep(T["final"], T["end"], f)
    return pos, tg, lens


def sph(tg, az, el, d):
    a, e_ = az * DEG, el * DEG
    return Vector(tg) + d * Vector((math.cos(e_) * math.cos(a), math.cos(e_) * math.sin(a), math.sin(e_)))


# 建模各層：(格, target, 方位角, 仰角, 距離, 鏡頭)
CK = [
    (1, (0, -1.2, 1.4), 105, 38, 10.5, 32),
    (70, (0, -1.3, 1.5), 128, 30, 10.0, 32),
    (T["wings"] - 4, (0, -1.0, 1.5), 150, 26, 11.0, 32),
    (T["wings"] + 60, (0, -0.6, 1.3), 128, 42, 17.0, 30),
    (T["engine"] - 4, (0, -2.8, 1.9), 215, 24, 9.5, 32),
    (T["engine"] + 45, (0, 2.6, 1.56), 112, 10, 5.4, 38),
    (T["engine"] + 110, (0, 2.7, 1.6), 78, 6, 5.6, 38),
    (T["details"] - 2, (0, 2.2, 1.6), 48, 12, 7.5, 35),
    (T["details"] + 50, (0, 0.2, 1.0), 22, 6, 8.5, 32),
    (T["details"] + 92, (0, -1.0, 2.1), -40, 20, 7.2, 34),
    (T["paint"] - 4, (0, -1.0, 1.7), -20, 15, 11.5, 30),
    (T["paint"] + 40, (0, -0.6, 1.6), 2, 9, 14.5, 30),
    (T["airfield"] - 6, (0, -1.2, 1.6), -30, 14, 14.5, 30),
    (T["airfield"] + 45, (0, 0.0, 1.0), -62, 30, 42.0, 28),
    (T["airfield"] + 105, (0, 0.0, 1.2), 40, 16, 22.0, 28),
]
p830, t830, l830 = cam_take(T["takeoff"])
dv = p830 - t830
CK.append((T["takeoff"], tuple(t830), math.degrees(math.atan2(dv.y, dv.x)), math.degrees(math.asin(dv.z / dv.length)),
           dv.length, l830))
CKK = [(f, tg[0], tg[1], tg[2], az, el, d, ln) for f, tg, az, el, d, ln in CK]
for f in range(1, T["end"] + 2):
    if f < T["takeoff"]:
        tx, ty, tz, az, el, d, ln = cr(CKK, f, ends="zero")
        pos, tg, lens = sph((tx, ty, tz), az, el, d), Vector((tx, ty, tz)), ln
    else:
        pos, tg, lens = cam_take(f)
    cam.location = pos; cam.keyframe_insert("location", frame=f)
    tgt.location = tg; tgt.keyframe_insert("location", frame=f)
    cam.data.lens = lens; cam.data.keyframe_insert("lens", frame=f)
    # 近裁切跟著對焦距離放大，深度精度才夠，遠景的薄層不會閃
    cam.data.clip_start = min(1.0, max(0.05, (pos - tg).length * 0.01)); cam.data.keyframe_insert("clip_start", frame=f)
for f_, v_ in ((1, 11.0), (T["airfield"], 11.0), (T["takeoff"], 2.8), (T["final"], 4.0)):
    cam.data.dof.aperture_fstop = v_; cam.data.keyframe_insert("dof.aperture_fstop", frame=f_)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", False)),
                  ("shadow_resolution_scale", P.get("shadow_res", 0.5))):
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.0), ("Strength", 0.4), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

STATS["liftoff_frame"] = LIFTOFF
STATS["liftoff_speed_ms"] = round(STATE[LIFTOFF]["v"], 1)
STATS["roll_distance_m"] = round(STATE[LIFTOFF]["y"], 1)
STATS["final_altitude_m"] = round(STATE[T["end"]]["z"], 1)
STATS["final_speed_ms"] = round(STATE[T["end"]]["v"], 1)
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "cues": sorted(SPARKS)}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "prop_plane.blend"))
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
        t_ = time.time()
        bpy.ops.render.render(write_still=True)
        print("RENDERTIME", fr, round(time.time() - t_, 2))
print("DONE")
