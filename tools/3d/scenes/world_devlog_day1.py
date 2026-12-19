"""Devlog Day 1：「我讓 AI 做一款破壞遊戲——第一天：做出世界」（頻道 C 第 1 支，代號 c1）。
畫面要像遊戲引擎內截圖：可愛低多邊形玩具小鎮、斜俯視角。全程式生成，沒有外部模型或圖片。
時間軸（1080 格 = 45 秒）：
  1 空白網格地板（引擎剛開新專案，原點有 XYZ 小箭頭）
  2 地台升起 → 道路、人行道、草地 → 建築一棟棟長高 → 樹、路燈、車子掉下來；主角大樓由 1 m 方塊一層層疊起來
  3 「由可拆的小塊組成」：青色接縫線從下往上掃過所有建築，主角大樓被選取（橘色外框）、拆開成方塊再合回
  4 黃色履帶吊車從右邊坡道開進來、轉向大樓、把破壞球拉到後方
  5 放開 → 破壞球（運動學）撞進大樓，方塊用 Blender 剛體倒塌＋粉塵；擺回來再撞
  6 最後 48 格：慢動作重播撞擊瞬間（0.5 倍速），鏡頭從撞擊點拉遠看整個小鎮
剛體模擬：渲染前在腳本裡把整段算完（time_scale 0.5 → 每格 1/48 秒，慢動作直接用），記錄每塊的位置與旋轉，
存成 outdir/sim_cache_<腳本指紋>.npz，之後關掉剛體世界，由 apply_state(f) 逐格擺放；中途重跑結果一模一樣。
用法：Blender -b --factory-startup -noaudio -P world_devlog_day1.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct step resume save_blend raytrace exposure
        clay（true＝所有材質換成同一種灰黏土，燈光、幾何、模擬不變；做「灰模 vs 成品」對比用）
"""
import bpy, bmesh, math, random, json, sys, os, hashlib, time
from mathutils import Vector, Matrix, Quaternion, noise
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
SCRIPT = sys.argv[sys.argv.index("-P") + 1]
random.seed(21)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
F0, F1 = P.get("frames", [1, 1080])
END = 1080
sc.frame_start, sc.frame_end = F0, F1

T = {"plate": 52, "roads": 66, "bld": 96, "target": 120, "trees": 214, "lamps": 236, "cars": 262,
     "seam": 352, "select": 392, "explode": 424, "regroup": 486, "crane": 540, "park": 636,
     "slew": 642, "winch": 676, "release": 705, "replay": 1032, "end": END}
STATS = {}
DEG = math.pi / 180
BASE = 0.45            # 街廓人行道頂面
GRASS_Z = BASE + 0.03  # 草地頂面（比人行道高 3 cm，不共面）
ROAD_Z = 0.30          # 地台／路面
H = 11.0               # 地台半寬
RW = 2.5               # 路半寬
G = 9.81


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
C_DYN = coll("dynamic")
C_SIM = coll("sim_only")


def s5(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * t * (t * (t * 6 - 15) + 10)


def back_out(t, k=1.7):
    t = min(1.0, max(0.0, t))
    t -= 1
    return 1 + t * t * ((k + 1) * t + k)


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


G_SH, V_SH = value_group("SEAM_H")     # 掃描線高度
G_SA, V_SA = value_group("SEAM_A")     # 接縫亮度
key_value(V_SH, [(1, -1.0), (T["seam"], -1.0), (T["seam"] + 62, 13.0)])
key_value(V_SA, [(1, 0.0), (T["seam"] - 1, 0.0), (T["seam"] + 4, 1.0), (T["regroup"] - 6, 1.0), (T["regroup"] + 34, 0.0)])


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def seam_group():
    """1 m 方塊接縫：世界座標離格線（x,y 在 .5，z 在 0.45+k）很近、且該軸不是法線方向 → 亮線。"""
    ng = bpy.data.node_groups.new("SEAMS", "ShaderNodeTree")
    ng.interface.new_socket("Mask", in_out="OUTPUT", socket_type="NodeSocketFloat")
    N, L = ng.nodes, ng.links
    out = N.new("NodeGroupOutput")
    geo = N.new("ShaderNodeNewGeometry")
    sub = N.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"; sub.inputs[1].default_value = (0.5, 0.5, BASE)
    L.new(geo.outputs["Position"], sub.inputs[0])
    sq = N.new("ShaderNodeSeparateXYZ"); L.new(sub.outputs[0], sq.inputs[0])
    sn = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Normal"], sn.inputs[0])
    lines = []
    for ax in ("X", "Y", "Z"):
        fr = N.new("ShaderNodeMath"); fr.operation = "FRACT"; L.new(sq.outputs[ax], fr.inputs[0])
        m5 = N.new("ShaderNodeMath"); m5.operation = "SUBTRACT"; m5.inputs[1].default_value = 0.5; L.new(fr.outputs[0], m5.inputs[0])
        ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(m5.outputs[0], ab.inputs[0])
        gt = N.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.5 - 0.035
        L.new(ab.outputs[0], gt.inputs[0])
        na = N.new("ShaderNodeMath"); na.operation = "ABSOLUTE"; L.new(sn.outputs[ax], na.inputs[0])
        inv = N.new("ShaderNodeMath"); inv.operation = "LESS_THAN"; inv.inputs[1].default_value = 0.5; L.new(na.outputs[0], inv.inputs[0])
        mu = N.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; L.new(gt.outputs[0], mu.inputs[0]); L.new(inv.outputs[0], mu.inputs[1])
        lines.append(mu)
    mx1 = N.new("ShaderNodeMath"); mx1.operation = "MAXIMUM"; L.new(lines[0].outputs[0], mx1.inputs[0]); L.new(lines[1].outputs[0], mx1.inputs[1])
    mx2 = N.new("ShaderNodeMath"); mx2.operation = "MAXIMUM"; L.new(mx1.outputs[0], mx2.inputs[0]); L.new(lines[2].outputs[0], mx2.inputs[1])
    sz = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sz.inputs[0])
    hh = gnode(ng, G_SH)
    d = N.new("ShaderNodeMath"); d.operation = "SUBTRACT"; L.new(hh.outputs[0], d.inputs[0]); L.new(sz.outputs["Z"], d.inputs[1])
    lit = N.new("ShaderNodeMath"); lit.operation = "MULTIPLY"; lit.use_clamp = True; lit.inputs[1].default_value = 3.0; L.new(d.outputs[0], lit.inputs[0])
    ad = N.new("ShaderNodeMath"); ad.operation = "ABSOLUTE"; L.new(d.outputs[0], ad.inputs[0])
    band = N.new("ShaderNodeMath"); band.operation = "MULTIPLY_ADD"; band.use_clamp = True
    band.inputs[1].default_value = -1.4; band.inputs[2].default_value = 1.0; L.new(ad.outputs[0], band.inputs[0])
    tot = N.new("ShaderNodeMath"); tot.operation = "MULTIPLY_ADD"; tot.inputs[1].default_value = 2.2
    L.new(band.outputs[0], tot.inputs[0]); L.new(lit.outputs[0], tot.inputs[2])
    aa = gnode(ng, G_SA)
    m1 = N.new("ShaderNodeMath"); m1.operation = "MULTIPLY"; L.new(tot.outputs[0], m1.inputs[0]); L.new(aa.outputs[0], m1.inputs[1])
    m2 = N.new("ShaderNodeMath"); m2.operation = "MULTIPLY"; L.new(m1.outputs[0], m2.inputs[0]); L.new(mx2.outputs[0], m2.inputs[1])
    L.new(m2.outputs[0], out.inputs[0])
    return ng


G_SEAM = seam_group()
SEAM_COL = hexc("#3fe6ff")
M = {}


def mat(name, col, rough=0.6, metal=0.0, seam=False, var=0.0, emis=None, ek=0.0, alpha_obj=False, cull=False):
    """seam=True：掃描時顯示 1 m 方塊接縫；var>0：每個物件亮度隨機一點（看得出一塊塊）。"""
    if name in M:
        return M[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    if var > 0:
        oi = N.new("ShaderNodeObjectInfo")
        mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 1 - var; mr.inputs["To Max"].default_value = 1 + var * 0.5
        L.new(oi.outputs["Random"], mr.inputs["Value"])
        mul = N.new("ShaderNodeVectorMath"); mul.operation = "SCALE"; mul.inputs[0].default_value = col
        L.new(mr.outputs["Result"], mul.inputs["Scale"])
        L.new(mul.outputs[0], bs.inputs["Base Color"])
    else:
        bs.inputs["Base Color"].default_value = (*col, 1)
    if seam:
        sg = gnode(nt, G_SEAM)
        k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = 5.0
        L.new(sg.outputs[0], k.inputs[0])
        bs.inputs["Emission Color"].default_value = (*SEAM_COL, 1)
        L.new(k.outputs[0], bs.inputs["Emission Strength"])
    elif emis is not None:
        bs.inputs["Emission Color"].default_value = (*emis, 1)
        bs.inputs["Emission Strength"].default_value = ek
    if alpha_obj:
        oi = N.new("ShaderNodeObjectInfo")
        L.new(oi.outputs["Alpha"], bs.inputs["Alpha"])
        try:
            m.surface_render_method = "DITHERED"
        except Exception:
            pass
    if cull:
        m.use_backface_culling = True
        try:
            m.use_backface_culling_shadow = True
        except Exception:
            pass
    M[name] = m
    return m


# ---------- 幾何小工具 ----------
def merge(dst, src, mi=0):
    vm = {v: dst.verts.new(v.co) for v in src.verts}
    for f in src.faces:
        try:
            nf = dst.faces.new([vm[v] for v in f.verts])
            nf.material_index = mi
        except ValueError:
            pass
    src.free()


def box(bm, c, s, mi=0, bev=0.0, rz=0.0, ry=0.0):
    t = bmesh.new()
    bmesh.ops.create_cube(t, size=1.0)
    bmesh.ops.scale(t, vec=Vector(s), verts=t.verts[:])
    if bev > 0:
        bmesh.ops.bevel(t, geom=t.edges[:], offset=bev, offset_type="OFFSET", segments=2, profile=0.5, affect="EDGES")
    if ry:
        bmesh.ops.rotate(t, cent=(0, 0, 0), matrix=Matrix.Rotation(ry, 3, "Y"), verts=t.verts[:])
    if rz:
        bmesh.ops.rotate(t, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=t.verts[:])
    bmesh.ops.translate(t, vec=Vector(c), verts=t.verts[:])
    merge(bm, t, mi)


def cyl(bm, c, r1, r2, h, seg=12, axis="Z", mi=0):
    t = bmesh.new()
    bmesh.ops.create_cone(t, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    if axis == "X":
        bmesh.ops.rotate(t, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=t.verts[:])
    elif axis == "Y":
        bmesh.ops.rotate(t, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=t.verts[:])
    bmesh.ops.translate(t, vec=Vector(c), verts=t.verts[:])
    merge(bm, t, mi)


def ico(bm, c, r, sub=1, sz=(1, 1, 1), mi=0):
    t = bmesh.new()
    bmesh.ops.create_icosphere(t, subdivisions=sub, radius=r)
    bmesh.ops.scale(t, vec=Vector(sz), verts=t.verts[:])
    bmesh.ops.translate(t, vec=Vector(c), verts=t.verts[:])
    merge(bm, t, mi)


def beam(bm, a, b, r, mi=0, seg=6):
    a, b = Vector(a), Vector(b)
    d = b - a
    t = bmesh.new()
    bmesh.ops.create_cone(t, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
    q = d.to_track_quat("Z", "Y")
    bmesh.ops.transform(t, matrix=q.to_matrix().to_4x4(), verts=t.verts[:])
    bmesh.ops.translate(t, vec=(a + b) / 2, verts=t.verts[:])
    merge(bm, t, mi)


def bm_obj(name, bm, mats, smooth=False, origin=None, col=C_WORLD):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
    ob = bpy.data.objects.new(name, me)
    if origin is not None:
        ob.location = origin
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = smooth
    col.objects.link(ob)
    stat("objects"); stat("faces", len(me.polygons))
    return ob


# ---------- 長出來的動畫（關鍵格，只用在不受 apply_state 控制的物件） ----------
def pop(ob, f, kind="grow"):
    f = int(f)
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=f - 1)   # 壓扁的物件在出現前也看得到 → 先藏起來
    ob.hide_render = False; ob.keyframe_insert("hide_render", frame=f)
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 3.0), (9, 0.0), (13, 0.18), (17, 0.0)):
            ob.location.z = z + dz; ob.keyframe_insert("location", index=2, frame=f + df)
        return
    s0 = (1, 1, 0.001) if kind == "rise" else (0.001, 0.001, 0.001)
    for df, s in ((-1, s0), (0, s0), (8, None), (11, None), (14, (1, 1, 1))):
        if s is None:
            k = 1.07 if df == 8 else 0.98
            s = (1, 1, k) if kind == "rise" else (k, k, k)
        ob.scale = s
        ob.keyframe_insert("scale", frame=f + df)
    ob.scale = (1, 1, 1)


def show_from(ob, f):
    ob.hide_render = True; ob.keyframe_insert("hide_render", frame=f - 1)
    ob.hide_render = False; ob.keyframe_insert("hide_render", frame=f)


# ---------- 材質表（晴天玩具色，飽和、圓角） ----------
M_GLASS = mat("glass", hexc("#5fb4ea"), rough=0.18, metal=0.05)
M_TRIM = mat("trim", hexc("#fbf6ee"), rough=0.55, seam=True)
M_DARK = mat("darkmetal", hexc("#4a4d55"), rough=0.45, metal=0.4)
M_ROOF = mat("roof", hexc("#9aa0aa"), rough=0.8, seam=True)
M_WHITE = mat("roofwhite", hexc("#f6f6f2"), rough=0.5)


# ---------- 引擎網格地板 ----------
def build_grid():
    m = bpy.data.materials.new("grid")
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Roughness"].default_value = 0.9
    geo = N.new("ShaderNodeNewGeometry")
    sp = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sp.inputs[0])

    def line(axis, period, w):
        dv = N.new("ShaderNodeMath"); dv.operation = "DIVIDE"; dv.inputs[1].default_value = period
        L.new(sp.outputs[axis], dv.inputs[0])
        fr = N.new("ShaderNodeMath"); fr.operation = "FRACT"; L.new(dv.outputs[0], fr.inputs[0])
        m5 = N.new("ShaderNodeMath"); m5.operation = "SUBTRACT"; m5.inputs[1].default_value = 0.5; L.new(fr.outputs[0], m5.inputs[0])
        ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(m5.outputs[0], ab.inputs[0])
        gt = N.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.5 - w / period
        L.new(ab.outputs[0], gt.inputs[0])
        return gt.outputs[0]

    def mx(a, b):
        n = N.new("ShaderNodeMath"); n.operation = "MAXIMUM"; L.new(a, n.inputs[0]); L.new(b, n.inputs[1]); return n.outputs[0]

    minor = mx(line("X", 1.0, 0.025), line("Y", 1.0, 0.025))
    major = mx(line("X", 10.0, 0.06), line("Y", 10.0, 0.06))
    ln = N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L.new(geo.outputs["Position"], ln.inputs[0])
    fade = N.new("ShaderNodeMapRange"); fade.inputs["From Min"].default_value = 35; fade.inputs["From Max"].default_value = 90
    fade.inputs["To Min"].default_value = 1; fade.inputs["To Max"].default_value = 0
    L.new(ln.outputs["Value"], fade.inputs["Value"])
    c0 = N.new("ShaderNodeMix"); c0.data_type = "RGBA"
    c0.inputs["A"].default_value = (*hexc("#70757d"), 1); c0.inputs["B"].default_value = (*hexc("#8b9098"), 1)
    mm = N.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; L.new(minor, mm.inputs[0]); L.new(fade.outputs[0], mm.inputs[1])
    L.new(mm.outputs[0], c0.inputs["Factor"])
    c1 = N.new("ShaderNodeMix"); c1.data_type = "RGBA"
    L.new(c0.outputs["Result"], c1.inputs["A"]); c1.inputs["B"].default_value = (*hexc("#a8adb5"), 1)
    mj = N.new("ShaderNodeMath"); mj.operation = "MULTIPLY"; L.new(major, mj.inputs[0]); L.new(fade.outputs[0], mj.inputs[1])
    L.new(mj.outputs[0], c1.inputs["Factor"])
    cur = c1.outputs["Result"]
    for axis, colh in (("Y", "#d9534f"), ("X", "#7fbf3f")):   # X 軸紅線（y≈0）、Y 軸綠線（x≈0）
        ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(sp.outputs[axis], ab.inputs[0])
        lt = N.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = 0.05; L.new(ab.outputs[0], lt.inputs[0])
        cm = N.new("ShaderNodeMix"); cm.data_type = "RGBA"
        L.new(cur, cm.inputs["A"]); cm.inputs["B"].default_value = (*hexc(colh), 1); L.new(lt.outputs[0], cm.inputs["Factor"])
        cur = cm.outputs["Result"]
    hz = N.new("ShaderNodeMix"); hz.data_type = "RGBA"          # 遠處淡成地平線的霧藍，接天空
    inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    L.new(fade.outputs[0], inv.inputs[1]); L.new(inv.outputs[0], hz.inputs["Factor"])
    L.new(cur, hz.inputs["A"]); hz.inputs["B"].default_value = (*hexc("#9fb9d2"), 1)
    L.new(hz.outputs["Result"], bs.inputs["Base Color"])
    bm = bmesh.new(); box(bm, (0, 0, -0.25), (260, 260, 0.5))
    bm_obj("grid_floor", bm, m)
    for i, (d, colh) in enumerate((((1, 0, 0), "#e0443e"), ((0, 1, 0), "#6cc23a"), ((0, 0, 1), "#3f7fe8"))):
        bm = bmesh.new(); d = Vector(d)
        beam(bm, d * 0.05 + Vector((0, 0, 0.05)), d * 1.6 + Vector((0, 0, 0.05)), 0.05, seg=8)
        t = bmesh.new(); bmesh.ops.create_cone(t, cap_ends=True, segments=10, radius1=0.15, radius2=0.0, depth=0.4)
        q = d.to_track_quat("Z", "Y"); bmesh.ops.transform(t, matrix=q.to_matrix().to_4x4(), verts=t.verts[:])
        bmesh.ops.translate(t, vec=d * 1.8 + Vector((0, 0, 0.05)), verts=t.verts[:]); merge(bm, t)
        o = bm_obj(f"gizmo{i}", bm, mat(f"gizmo{i}", hexc(colh), rough=0.4, emis=hexc(colh), ek=0.6))
        o.hide_render = False; o.keyframe_insert("hide_render", frame=T["plate"] + 4)
        o.hide_render = True; o.keyframe_insert("hide_render", frame=T["plate"] + 5)


# ---------- 地台、道路、人行道、草地 ----------
QUADS = [(sx, sy) for sx in (-1, 1) for sy in (-1, 1)]


def h_road(x):
    ax = abs(x)
    if ax <= H:
        return ROAD_Z
    u = min(1.0, (ax - H) / 5.0)
    return ROAD_Z * (1 - u * u * (3 - 2 * u))


def build_ground():
    m_asph = mat("asphalt", hexc("#5a5f69"), rough=0.75)
    m_dirt = mat("dirt", hexc("#9a6f4a"), rough=0.9)
    bm = bmesh.new()
    t = bmesh.new(); bmesh.ops.create_cube(t, size=1.0)
    bmesh.ops.scale(t, vec=(2 * H, 2 * H, ROAD_Z + 0.4), verts=t.verts[:])
    bmesh.ops.translate(t, vec=(0, 0, (ROAD_Z - 0.4) / 2), verts=t.verts[:])
    vm = {v: bm.verts.new(v.co) for v in t.verts}
    for f in t.faces:
        bm.faces.new([vm[v] for v in f.verts]).material_index = 0 if f.normal.z > 0.5 else 1
    t.free()
    plate = bm_obj("plate", bm, [m_asph, m_dirt], origin=(0, 0, -0.4))
    pop(plate, T["plate"], "rise")
    for s in (-1, 1):   # 坡道（X 路兩端接到網格地板）
        bm = bmesh.new()
        n = 10
        rows = []
        for i in range(n + 1):
            x = s * (H + 5.4 * i / n)
            z = h_road(x) - (0.012 if i == n else 0.0)
            rows.append([bm.verts.new((x, y, z)) for y in (-RW, RW)] + [bm.verts.new((x, y, -0.4)) for y in (-RW, RW)])
        for a, b in zip(rows, rows[1:]):
            for q in ((a[0], b[0], b[1], a[1]), (a[0], a[2], b[2], b[0]), (a[1], b[1], b[3], a[3])):
                bm.faces.new(q)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        r = bm_obj(f"ramp{s}", bm, m_asph, origin=(s * H, 0, 0))
        pop(r, T["plate"] + 8, "grow")
    m_walk = mat("sidewalk", hexc("#e2ddd3"), rough=0.8)
    m_grass = mat("grass", hexc("#86cf5c"), rough=0.9)
    for i, (sx, sy) in enumerate(QUADS):
        cx, cy = sx * (RW + H) / 2, sy * (RW + H) / 2
        w = H - RW
        bm = bmesh.new(); box(bm, (cx, cy, (ROAD_Z + BASE) / 2), (w, w, BASE - ROAD_Z), bev=0.04)
        slab = bm_obj(f"block{i}", bm, m_walk, origin=(cx, cy, ROAD_Z))
        pop(slab, T["roads"] + i * 4, "rise")
        # 草地：街廓內側，臨路留 1 m 人行道
        gx0, gx1 = sorted((sx * (RW + 1.0), sx * (H - 0.12)))
        gy0, gy1 = sorted((sy * (RW + 1.0), sy * (H - 0.12)))
        bm = bmesh.new(); box(bm, ((gx0 + gx1) / 2, (gy0 + gy1) / 2, BASE + 0.015), (gx1 - gx0, gy1 - gy0, 0.03), bev=0.012)
        g = bm_obj(f"grass{i}", bm, m_grass, origin=((gx0 + gx1) / 2, (gy0 + gy1) / 2, BASE))
        pop(g, T["roads"] + 16 + i * 3, "grow")
    m_paint = mat("paint", hexc("#f7f4ec"), rough=0.6)
    m_yel = mat("paint_y", hexc("#f6c93e"), rough=0.6)
    bm = bmesh.new(); bmy = bmesh.new()
    for axis in ("X", "Y"):
        for k in range(-5, 6):
            p = k * 2.0
            if abs(p) < RW + 1.6:
                continue
            c = (p, 0, ROAD_Z + 0.025) if axis == "X" else (0, p, ROAD_Z + 0.025)
            s = (1.0, 0.16, 0.012) if axis == "X" else (0.16, 1.0, 0.012)
            box(bmy, c, s)
    for side in (-1, 1):
        for k in range(-2, 3):
            box(bm, (side * (RW + 0.9), k * 0.9, ROAD_Z + 0.025), (1.1, 0.45, 0.012))
            box(bm, (k * 0.9, side * (RW + 0.9), ROAD_Z + 0.025), (0.45, 1.1, 0.012))
    lines = bm_obj("crosswalks", bm, m_paint)
    ly = bm_obj("centerlines", bmy, m_yel)
    show_from(lines, T["roads"] + 26); show_from(ly, T["roads"] + 26)


# ---------- 建築（靜態，全部對齊 1 m 方塊格） ----------
def building(name, x0, x1, y0, y1, floors, wall_hex, t0, street=(0, -1), sign=None, tower=False, roof="flat"):
    xc, yc = (x0 + x1) / 2, (y0 + y1) / 2
    wx, wy = x1 - x0, y1 - y0
    top = BASE + floors
    wall = mat(f"wall_{name}", hexc(wall_hex), rough=0.7, seam=True)
    bm = bmesh.new(); box(bm, (xc, yc, BASE + floors / 2), (wx, wy, floors), bev=0.12)
    body = bm_obj(f"{name}_body", bm, wall, origin=(xc, yc, BASE))
    pop(body, t0, "rise")
    win, trim = bmesh.new(), bmesh.new()
    for face in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nx, ny = face
        n_cells = int(round(wy if nx else wx))
        for c in range(n_cells):
            u = (y0 if nx else x0) + c + 0.5
            for fl in range(floors):
                zc = BASE + fl + 0.55
                if fl == 0 and face == street:
                    continue
                if nx:
                    px = x1 if nx > 0 else x0
                    box(trim, (px + nx * 0.02, u, zc), (0.06, 0.6, 0.64), bev=0.02)
                    box(win, (px + nx * 0.045, u, zc), (0.04, 0.44, 0.48), bev=0.01)
                else:
                    py = y1 if ny > 0 else y0
                    box(trim, (u, py + ny * 0.02, zc), (0.6, 0.06, 0.64), bev=0.02)
                    box(win, (u, py + ny * 0.045, zc), (0.44, 0.04, 0.48), bev=0.01)
    for fl in (2, 5, 8):
        if fl < floors:
            box(trim, (xc, yc, BASE + fl), (wx + 0.14, wy + 0.14, 0.1), bev=0.03)
    box(trim, (xc, yc, top + 0.1), (wx + 0.14, wy + 0.14, 0.24), bev=0.06)
    roofb, white = bmesh.new(), bmesh.new()
    box(roofb, (xc, yc, top + 0.24), (wx - 0.4, wy - 0.4, 0.04))
    for k in range(random.randint(1, 2)):
        ax = random.uniform(x0 + 0.7, x1 - 0.7); ay = random.uniform(y0 + 0.7, y1 - 0.7)
        box(white, (ax, ay, top + 0.5), (0.6, 0.45, 0.45), bev=0.08)
    if tower:
        tx, ty = x0 + 0.9, y1 - 0.9
        for dx in (-0.35, 0.35):
            for dy in (-0.35, 0.35):
                beam(roofb, (tx + dx, ty + dy, top + 0.25), (tx + dx * 0.8, ty + dy * 0.8, top + 1.2), 0.05)
        cyl(white, (tx, ty, top + 1.6), 0.55, 0.55, 0.8, seg=16)
        cyl(white, (tx, ty, top + 2.08), 0.57, 0.2, 0.18, seg=16)
    else:
        cyl(white, (xc, yc, top + 0.55), min(wx, wy) * 0.22, min(wx, wy) * 0.22, 0.6, seg=18)
    o_w = bm_obj(f"{name}_win", win, M_GLASS, origin=(xc, yc, BASE))
    o_t = bm_obj(f"{name}_trim", trim, M_TRIM, origin=(xc, yc, BASE))
    o_r = bm_obj(f"{name}_roof", roofb, M_ROOF, origin=(xc, yc, top))
    o_h = bm_obj(f"{name}_roofw", white, M_WHITE, origin=(xc, yc, top))
    pop(o_w, t0 + 6, "rise"); pop(o_t, t0 + 4, "rise"); pop(o_r, t0 + 14, "grow"); pop(o_h, t0 + 18, "grow")
    shop, awn = bmesh.new(), bmesh.new()
    sx_, sy_ = street
    awn_col = hexc(random.choice(["#ff5b4a", "#2f8fe0", "#ffb72e", "#35b56a", "#9b5bd1"]))
    if sx_:
        px = x1 if sx_ > 0 else x0
        box(shop, (px + sx_ * 0.045, yc + 0.3, BASE + 0.5), (0.04, wy - 1.6, 0.66))
        box(shop, (px + sx_ * 0.045, y0 + 0.55, BASE + 0.45), (0.04, 0.5, 0.82))
        box(awn, (px + sx_ * 0.32, yc, BASE + 1.0), (0.6, wy - 0.3, 0.1), bev=0.04, ry=sx_ * 0.3)
    else:
        py = y1 if sy_ > 0 else y0
        box(shop, (xc + 0.3, py + sy_ * 0.045, BASE + 0.5), (wx - 1.6, 0.04, 0.66))
        box(shop, (x0 + 0.55, py + sy_ * 0.045, BASE + 0.45), (0.5, 0.04, 0.82))
        box(awn, (xc, py + sy_ * 0.32, BASE + 1.0), (wx - 0.3, 0.6, 0.1), bev=0.04)
    so = bm_obj(f"{name}_shop", shop, M_GLASS, origin=(xc, yc, BASE))
    ao = bm_obj(f"{name}_awning", awn, mat(f"awn_{name}", awn_col, rough=0.7), origin=(xc, yc, BASE + 1))
    pop(so, t0 + 20, "grow"); pop(ao, t0 + 24, "grow")
    if sign:
        face, zc = sign
        colb = hexc(random.choice(["#ff5a5f", "#2ec4b6", "#ffbf1f", "#5b6cff", "#ff7ab8"]))
        sgn = bmesh.new(); bars = bmesh.new()
        if face[0]:
            px = (x1 if face[0] > 0 else x0) + face[0] * 0.14
            box(sgn, (px, yc, zc), (0.16, min(wy - 0.6, 2.6), 0.8), bev=0.06)
            for k in range(3):
                box(bars, (px + face[0] * 0.1, yc - 0.8 + k * 0.8, zc), (0.04, 0.5, 0.38), bev=0.015)
        else:
            py = (y1 if face[1] > 0 else y0) + face[1] * 0.14
            box(sgn, (xc, py, zc), (min(wx - 0.6, 2.6), 0.16, 0.8), bev=0.06)
            for k in range(3):
                box(bars, (xc - 0.8 + k * 0.8, py + face[1] * 0.1, zc), (0.5, 0.04, 0.38), bev=0.015)
        o1 = bm_obj(f"{name}_sign", sgn, mat(f"sign_{name}", colb, rough=0.4), origin=(xc, yc, zc))
        o2 = bm_obj(f"{name}_signbar", bars, mat("signbar", hexc("#fff6e0"), rough=0.4, emis=hexc("#fff3d0"), ek=0.5),
                    origin=(xc, yc, zc))
        pop(o1, t0 + 28); pop(o2, t0 + 31)
    if roof == "gable":
        rb = bmesh.new()
        vs = [rb.verts.new(v) for v in ((x0 - 0.2, y0 - 0.2, top), (x1 + 0.2, y0 - 0.2, top), (xc, y0 - 0.2, top + 1.3),
                                         (x0 - 0.2, y1 + 0.2, top), (x1 + 0.2, y1 + 0.2, top), (xc, y1 + 0.2, top + 1.3))]
        for q in ((0, 1, 2), (5, 4, 3), (0, 2, 5, 3), (1, 4, 5, 2), (0, 3, 4, 1)):
            rb.faces.new([vs[i] for i in q])
        bmesh.ops.recalc_face_normals(rb, faces=rb.faces[:])
        bmesh.ops.bevel(rb, geom=rb.edges[:], offset=0.06, offset_type="OFFSET", segments=2, profile=0.5, affect="EDGES")
        ro = bm_obj(f"{name}_gable", rb, mat("roof_tile", hexc("#e0663f"), rough=0.6), origin=(xc, yc, top))
        pop(ro, t0 + 12, "rise")
    stat("buildings")


def build_town():
    t = T["bld"]
    building("tower", 3.5, 7.5, 3.5, 7.5, 11, "#5aa9e6", t + 0, street=(0, -1), sign=((-1, 0), BASE + 7.5), tower=True)
    building("shop1", 8.5, 10.5, 3.5, 6.5, 3, "#f7d154", t + 10, street=(0, -1), sign=((0, -1), BASE + 1.8))
    building("flat1", 8.5, 10.5, 7.5, 10.5, 5, "#b48ee8", t + 18, street=(1, 0))
    building("office", -9.5, -4.5, -7.5, -3.5, 4, "#f29b4b", t + 26, street=(0, 1), sign=((1, 0), BASE + 4.0), tower=True)
    building("corner", -4.5, -3.5, -7.5, -3.5, 3, "#7ccf6a", t + 32, street=(1, 0))
    building("house1", 3.5, 6.5, -6.5, -3.5, 2, "#f4e9d8", t + 40, street=(0, 1), roof="gable")
    building("house2", 3.5, 5.5, -10.5, -7.5, 2, "#f2685a", t + 48, street=(-1, 0), roof="gable")
    building("cafe", 8.5, 10.5, -5.5, -3.5, 1, "#ff9fc0", t + 54, street=(0, 1))


# ---------- 主角大樓：144 塊 1 m 方塊（剛體） ----------
TX0, TX1, TY0, TY1, TFL = -8.5, -4.5, 3.5, 7.5, 9
TC = Vector(((TX0 + TX1) / 2, (TY0 + TY1) / 2, BASE + TFL / 2))
CHUNKS = []


def build_target():
    wall = mat("brick", hexc("#f0603f"), rough=0.7, seam=True, var=0.12)
    trimm = mat("brick_trim", hexc("#fff3e2"), rough=0.6, seam=True)
    nx_, ny_ = int(TX1 - TX0), int(TY1 - TY0)
    for r in range(TFL):
        for i in range(nx_):
            for j in range(ny_):
                c = Vector((TX0 + i + 0.5, TY0 + j + 0.5, BASE + r + 0.5))
                bm = bmesh.new()
                box(bm, c, (1.0, 1.0, 1.0), mi=0, bev=0.06)
                faces = []
                if i == 0: faces.append((-1, 0))
                if i == nx_ - 1: faces.append((1, 0))
                if j == 0: faces.append((0, -1))
                if j == ny_ - 1: faces.append((0, 1))
                for fx, fy in faces:
                    if r == 0 and (fx, fy) == (0, -1) and i in (1, 2):
                        box(bm, (c.x, c.y - 0.52, c.z - 0.08), (0.72, 0.05, 0.8), mi=1, bev=0.02)
                        box(bm, (c.x, c.y - 0.545, c.z - 0.1), (0.56, 0.04, 0.68), mi=2)
                        continue
                    p = c + Vector((fx * 0.5, fy * 0.5, 0.05))
                    sx, sy = (0.06, 0.62) if fx else (0.62, 0.06)
                    box(bm, (p.x + fx * 0.02, p.y + fy * 0.02, p.z), (sx, sy, 0.64), mi=1, bev=0.02)
                    sx2, sy2 = (0.04, 0.46) if fx else (0.46, 0.04)
                    box(bm, (p.x + fx * 0.045, p.y + fy * 0.045, p.z), (sx2, sy2, 0.48), mi=2, bev=0.01)
                if r == TFL - 1:
                    for fx, fy in faces:
                        if fx:
                            box(bm, (c.x + fx * 0.42, c.y, c.z + 0.6), (0.16, 1.0, 0.2), mi=1, bev=0.03)
                        else:
                            box(bm, (c.x, c.y + fy * 0.42, c.z + 0.6), (1.0, 0.16, 0.2), mi=1, bev=0.03)
                # 原點放在邊界框中心：剛體 BOX 以原點為中心取邊界框，窗戶只往外凸，這樣才不會跟鄰塊重疊
                xs = [v.co.x for v in bm.verts]; ys = [v.co.y for v in bm.verts]; zs = [v.co.z for v in bm.verts]
                oc = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2))
                ob = bm_obj(f"chunk_{r}_{i}_{j}", bm, [wall, trimm, M_GLASS], origin=tuple(oc), col=C_DYN)
                ob.rotation_mode = "QUATERNION"
                CHUNKS.append(dict(ob=ob, rest=oc.copy(), row=r, delay=random.uniform(0, 5)))
    tz = BASE + TFL
    bm = bmesh.new()
    cyl(bm, (0, 0, 0.0), 0.5, 0.5, 0.95, seg=16)
    cyl(bm, (0, 0, 0.56), 0.52, 0.18, 0.2, seg=16)
    for dx in (-0.32, 0.32):
        for dy in (-0.32, 0.32):
            beam(bm, (dx, dy, -0.47), (dx, dy, -0.95), 0.05)
    c = Vector((TX0 + 1.0, TY1 - 1.0, tz + 0.2 + 0.95))
    ob = bm_obj("watertank", bm, M_WHITE, col=C_DYN)
    ob.location = c; ob.rotation_mode = "QUATERNION"
    CHUNKS.append(dict(ob=ob, rest=c.copy(), row=TFL, delay=2, extra=True))
    bm = bmesh.new(); box(bm, (0, 0, 0), (0.9, 0.6, 0.5), bev=0.08)
    c = Vector((TX1 - 1.2, TY0 + 1.0, tz + 0.2 + 0.25))
    ob = bm_obj("ac_unit", bm, mat("ac", hexc("#d9dde2"), rough=0.5), col=C_DYN)
    ob.location = c; ob.rotation_mode = "QUATERNION"
    CHUNKS.append(dict(ob=ob, rest=c.copy(), row=TFL, delay=4, extra=True))
    stat("chunks", len(CHUNKS))
    bm = bmesh.new(); box(bm, (0, 0, 0), (TX1 - TX0 + 0.18, TY1 - TY0 + 0.18, TFL + 0.4))
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    hull = bm_obj("select_outline", bm, mat("outline", hexc("#ff9a1f"), rough=1, emis=hexc("#ff9a1f"), ek=6.0, cull=True),
                  col=C_DYN)
    hull.location = TC + Vector((0, 0, 0.14))
    try:
        hull.visible_shadow = False
    except Exception:
        pass
    return hull


# ---------- 樹、路燈、消防栓、紅綠燈、長椅、車、雲 ----------
COLS = []   # 模擬用的靜態碰撞盒（中心, 尺寸）


def tree(x, y, i, t):
    COLS.append(((x, y, GRASS_Z + 1.1), (1.0, 1.0, 2.2)))
    bm = bmesh.new(); cyl(bm, (x, y, GRASS_Z + 0.45), 0.11, 0.09, 0.9, seg=8)
    trunk = bm_obj(f"trunk{i}", bm, mat("bark", hexc("#8a5a36"), rough=0.9), origin=(x, y, GRASS_Z))
    bm = bmesh.new()
    s = random.uniform(0.85, 1.2)
    ico(bm, (x, y, GRASS_Z + 1.25 * s), 0.62 * s, sub=2, sz=(1, 1, 1.05))
    ico(bm, (x + 0.12, y - 0.08, GRASS_Z + 1.85 * s), 0.42 * s, sub=2)
    crown = bm_obj(f"crown{i}", bm, mat("leaf", hexc("#4dbb52"), rough=0.8, var=0.18), smooth=True, origin=(x, y, GRASS_Z + 0.9))
    pop(trunk, t, "rise"); pop(crown, t + 4, "grow")


def lamp(x, y, rz, i, t):
    COLS.append(((x, y, BASE + 1.4), (0.16, 0.16, 2.8)))
    bm = bmesh.new()
    cyl(bm, (x, y, BASE + 1.4), 0.06, 0.05, 2.8, seg=8)
    cyl(bm, (x, y, BASE + 0.08), 0.14, 0.14, 0.16, seg=8)
    d = Vector((math.cos(rz), math.sin(rz), 0))
    beam(bm, (x, y, BASE + 2.75), (x + d.x * 0.6, y + d.y * 0.6, BASE + 2.8), 0.035)
    lo = bm_obj(f"lamp{i}", bm, M_DARK, origin=(x, y, BASE))
    bm = bmesh.new(); box(bm, (x + d.x * 0.65, y + d.y * 0.65, BASE + 2.74), (0.34, 0.2, 0.1), rz=rz, bev=0.03)
    hd = bm_obj(f"lamphead{i}", bm, mat("lamphead", hexc("#fff3cf"), rough=0.3, emis=hexc("#fff0c0"), ek=0.8),
                origin=(x, y, BASE + 2.7))
    pop(lo, t, "rise"); pop(hd, t + 6, "grow")


def car(x, y, rz, i, t, colh):
    COLS.append(((x, y, ROAD_Z + 0.5), (1.9, 0.95, 1.0) if abs(math.sin(rz)) < 0.5 else (0.95, 1.9, 1.0)))
    bm = bmesh.new()
    L_ = 1.9
    box(bm, (0, 0, 0.42), (L_, 0.95, 0.42), bev=0.14, mi=0)
    box(bm, (-0.12, 0, 0.78), (1.05, 0.84, 0.36), bev=0.12, mi=0)
    box(bm, (0.36, 0, 0.78), (0.04, 0.7, 0.24), mi=1)
    box(bm, (-0.6, 0, 0.78), (0.04, 0.7, 0.24), mi=1)
    for sy in (-1, 1):
        box(bm, (-0.12, sy * 0.435, 0.79), (0.8, 0.02, 0.22), mi=1)
    for sx in (-0.6, 0.6):
        for sy in (-0.42, 0.42):
            cyl(bm, (sx, sy, 0.22), 0.2, 0.2, 0.16, seg=12, axis="Y", mi=2)
    box(bm, (L_ / 2 + 0.01, 0.3, 0.46), (0.03, 0.16, 0.1), mi=3); box(bm, (L_ / 2 + 0.01, -0.3, 0.46), (0.03, 0.16, 0.1), mi=3)
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=bm.verts[:])
    bmesh.ops.translate(bm, vec=(x, y, ROAD_Z), verts=bm.verts[:])
    o = bm_obj(f"car{i}", bm, [mat(f"car_{colh}", hexc(colh), rough=0.35, metal=0.1), M_GLASS,
                               mat("tire", hexc("#2a2c30"), rough=0.8), mat("headlight", hexc("#fff8e0"), emis=hexc("#fff8e0"), ek=1.0)],
               origin=(x, y, ROAD_Z))
    pop(o, t, "drop")
    stat("cars")


def build_props():
    trees = [(9.3, -9.4), (7.6, -9.8), (9.6, -7.6), (-10.2, 10.2), (-3.1, 10.3),
             (-10.3, -10.2), (-8.6, -10.3), (3.6, 9.4), (5.2, 10.3), (7.3, 9.6), (-3.1, -9.8), (3.6, -1.0 - 9.4)]
    for i, (x, y) in enumerate(sorted(trees, key=lambda p: p[0] - p[1])):
        tree(x, y, i, T["trees"] + i * 2)
    lamps = [(-RW - 0.45, -9.0, 0), (RW + 0.45, -9.0, math.pi), (-RW - 0.45, 9.0, 0), (RW + 0.45, 9.0, math.pi),
             (9.0, RW + 0.45, -math.pi / 2), (-9.0, -RW - 0.45, math.pi / 2), (9.0, -RW - 0.45, math.pi / 2)]
    for i, (x, y, rz) in enumerate(lamps):
        lamp(x, y, rz, i, T["lamps"] + i * 3)
    m_red = mat("hydrant", hexc("#e8382f"), rough=0.5)
    for i, (x, y) in enumerate(((2.9, -2.9), (-2.9, 2.95), (9.8, 2.9))):
        bm = bmesh.new(); cyl(bm, (x, y, BASE + 0.25), 0.1, 0.1, 0.5, seg=10); cyl(bm, (x, y, BASE + 0.52), 0.12, 0.04, 0.1, seg=10)
        cyl(bm, (x, y, BASE + 0.32), 0.04, 0.04, 0.34, seg=8, axis="X")
        pop(bm_obj(f"hydrant{i}", bm, m_red, origin=(x, y, BASE)), T["lamps"] + 22 + i * 2)
    m_wood = mat("benchwood", hexc("#c4874c"), rough=0.7)
    for i, (x, y, rz) in enumerate(((7.4, -6.6, 0), (6.6, -9.8, math.pi / 2))):
        bm = bmesh.new()
        box(bm, (0, 0, 0.42), (1.2, 0.4, 0.06), bev=0.02); box(bm, (0, 0.2, 0.68), (1.2, 0.05, 0.32), bev=0.02)
        for sx in (-0.5, 0.5):
            box(bm, (sx, 0, 0.2), (0.06, 0.36, 0.4), mi=1)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=bm.verts[:])
        bmesh.ops.translate(bm, vec=(x, y, GRASS_Z), verts=bm.verts[:])
        pop(bm_obj(f"bench{i}", bm, [m_wood, M_DARK], origin=(x, y, GRASS_Z)), T["lamps"] + 28 + i * 2)
    for i, (x, y, rz) in enumerate(((RW + 0.4, RW + 0.4, math.pi), (-RW - 0.4, -RW - 0.4, 0))):
        bm = bmesh.new(); cyl(bm, (x, y, BASE + 1.3), 0.06, 0.06, 2.6, seg=8)
        COLS.append(((x, y, BASE + 1.3), (0.16, 0.16, 2.6)))
        d = Vector((math.cos(rz), math.sin(rz), 0))
        beam(bm, (x, y, BASE + 2.5), (x + d.x * 1.6, y + d.y * 1.6, BASE + 2.5), 0.045)
        box(bm, (x + d.x * 1.5, y + d.y * 1.5, BASE + 2.25), (0.24, 0.24, 0.62), bev=0.04)
        po = bm_obj(f"tlight{i}", bm, M_DARK, origin=(x, y, BASE))
        bm = bmesh.new()
        for k in range(3):
            ico(bm, (x + d.x * 1.5 - d.y * 0.13, y + d.y * 1.5 + d.x * 0.13, BASE + 2.45 - k * 0.19), 0.065, sub=1)
        lo = bm_obj(f"tlamp{i}", bm, mat("tlamp", hexc("#3aff7a"), rough=0.3, emis=hexc("#3aff7a"), ek=2.0),
                    origin=(x, y, BASE + 2.25))
        pop(po, T["lamps"] + 14 + i * 3, "rise"); pop(lo, T["lamps"] + 20 + i * 3)
    cars = [(6.5, 1.6, 0, "#2f8fe0"), (9.2, -1.6, math.pi, "#ffb72e"), (-1.6, -7.5, math.pi / 2, "#ff5b4a"),
            (1.6, 8.6, -math.pi / 2, "#35b56a"), (-10.0, -1.6, math.pi, "#f6f6f2"), (1.6, -9.0, -math.pi / 2, "#9b5bd1")]
    for i, (x, y, rz, colh) in enumerate(cars):
        car(x, y, rz, i, T["cars"] + i * 7, colh)
    # 遠方的雲（低多邊形圓團）
    m_cloud = mat("cloud", hexc("#ffffff"), rough=1.0)
    for i, (x, y, z, s) in enumerate(((-24, 30, 14, 2.4), (6, 40, 17, 3.0), (30, 24, 15, 2.2), (-36, 6, 12, 2.0),
                                       (34, 44, 20, 3.2), (-14, 46, 21, 2.6))):
        bm = bmesh.new()
        for k in range(5):
            ico(bm, (x + (k - 2) * s * 0.75, y + random.uniform(-0.5, 0.5), z + (1.0 - abs(k - 2) * 0.45) * s * 0.4),
                s * (1.0 - abs(k - 2) * 0.18), sub=2, sz=(1, 0.8, 0.85))
        o = bm_obj(f"cloud{i}", bm, m_cloud, smooth=True, origin=(x, y, z))
        try:
            o.visible_shadow = False
        except Exception:
            pass


# ---------- 黃色履帶吊車＋破壞球 ----------
YEL = hexc("#ffbe1a")
CRANE = {}
TIP_LOCAL = Vector((3.4, 0.0, 10.1))
PIV_LOCAL = Vector((0.6, 0.0, 1.0))
UPPER_Z = 1.1
CRANE_Y = -1.8
PARK_X = (TX0 + TX1) / 2
LCAB = 7.5          # 鋼索長
BALL_R = 0.9
TH0 = 50 * DEG      # 拉到後方的角度
KD = 0.045          # 擺盪衰減
OMEGA = math.sqrt(G / LCAB)


def build_crane():
    m_y = mat("crane_yellow", YEL, rough=0.42)
    m_k = mat("crane_black", hexc("#2b2d32"), rough=0.6)
    m_t = mat("track", hexc("#45474d"), rough=0.75, metal=0.3)
    lower = bpy.data.objects.new("crane_lower", None); C_DYN.objects.link(lower)
    upper = bpy.data.objects.new("crane_upper", None); C_DYN.objects.link(upper)
    upper.parent = lower; upper.location = (0, 0, UPPER_Z)
    bm = bmesh.new()
    for sy in (-0.85, 0.85):
        box(bm, (0, sy, 0.42), (4.2, 0.62, 0.62), bev=0.24, mi=0)
        for k in range(15):
            x = -2.0 + k * 0.285
            box(bm, (x, sy, 0.75), (0.12, 0.66, 0.06), mi=0)
        for x in (-1.9, 1.9):
            cyl(bm, (x, sy + (0.33 if sy > 0 else -0.33), 0.42), 0.26, 0.26, 0.06, seg=14, axis="Y", mi=1)
    box(bm, (0, 0, 0.6), (3.0, 1.2, 0.45), bev=0.06, mi=1)
    cyl(bm, (0, 0, 0.95), 0.95, 0.95, 0.3, seg=24, mi=1)
    o = bm_obj("crane_tracks", bm, [m_t, m_k], col=C_DYN); o.parent = lower
    bm = bmesh.new()
    box(bm, (-0.3, 0, 0.75), (3.0, 1.9, 1.1), bev=0.14, mi=0)
    box(bm, (-1.95, 0, 0.75), (0.7, 2.0, 1.0), bev=0.1, mi=1)
    for k in range(5):
        box(bm, (-2.32, -0.8 + k * 0.4, 0.75), (0.04, 0.2, 0.9), mi=0)
    box(bm, (0.95, 0.62, 1.15), (1.0, 0.72, 1.3), bev=0.12, mi=0)
    box(bm, (1.47, 0.62, 1.35), (0.04, 0.56, 0.6), mi=2)
    box(bm, (0.95, 0.99, 1.35), (0.76, 0.04, 0.6), mi=2)
    box(bm, (0.95, 0.25, 1.35), (0.76, 0.04, 0.6), mi=2)
    cyl(bm, (-1.0, -0.6, 1.75), 0.08, 0.08, 0.9, seg=8, mi=1)
    box(bm, (-0.6, 0, 1.33), (1.6, 1.4, 0.06), mi=1)
    box(bm, (0.6, -0.4, 1.0), (0.6, 0.3, 0.4), mi=1)
    up = bm_obj("crane_house", bm, [m_y, m_k, M_GLASS], col=C_DYN); up.parent = upper
    bm = bmesh.new()
    a, b = PIV_LOCAL, TIP_LOCAL
    d = (b - a); ln = d.length; ax = d.normalized()
    side = Vector((0, 1, 0)); upv = ax.cross(side).normalized()

    def p(t, s, u):
        w = 0.36 * (1 - 0.45 * t)
        return a + ax * (t * ln) + side * (s * w) + upv * (u * w)
    corners = ((-1, -1), (-1, 1), (1, 1), (1, -1))
    for s, u in corners:
        beam(bm, p(0, s, u), p(1, s, u), 0.06, seg=6)
    n = 12
    for k in range(n):
        t0, t1 = k / n, (k + 1) / n
        for ci in range(4):
            s0, u0 = corners[ci]; s1, u1 = corners[(ci + 1) % 4]
            beam(bm, p(t0, s0, u0), p(t1, s1, u1), 0.028, seg=4)
            beam(bm, p(t1, s0, u0), p(t1, s1, u1), 0.028, seg=4)
    cyl(bm, b + Vector((0.12, 0, 0.05)), 0.28, 0.28, 0.34, seg=16, axis="Y")
    boom = bm_obj("crane_boom", bm, m_y, col=C_DYN); boom.parent = upper
    bm = bmesh.new()
    beam(bm, (-1.7, 0, 1.35), (-1.2, 0, 2.6), 0.05, seg=6); beam(bm, (-1.2, 0, 2.6), (b.x + 0.1, 0, b.z + 0.05), 0.03, seg=5)
    st = bm_obj("crane_stays", bm, m_k, col=C_DYN); st.parent = upper
    bm = bmesh.new()
    t = bmesh.new(); bmesh.ops.create_uvsphere(t, u_segments=28, v_segments=16, radius=BALL_R); merge(bm, t, 0)
    cyl(bm, (0, 0, BALL_R + 0.06), 0.24, 0.18, 0.24, seg=14, mi=0)
    t = bmesh.new()
    ring = [(0.0, 0.2 * math.cos(2 * math.pi * i_ / 16), BALL_R + 0.38 + 0.2 * math.sin(2 * math.pi * i_ / 16)) for i_ in range(16)]
    for i_ in range(16):
        beam(t, ring[i_], ring[(i_ + 1) % 16], 0.05, seg=5)
    merge(bm, t, 0)
    ball = bm_obj("wrecking_ball", bm, mat("ballsteel", hexc("#2f3239"), rough=0.3, metal=0.85), smooth=True, col=C_DYN)
    bm = bmesh.new(); cyl(bm, (0, 0, 0.5), 0.045, 0.045, 1.0, seg=6)
    cable = bm_obj("cable", bm, mat("cable", hexc("#17181b"), rough=0.5, metal=0.6), col=C_DYN)
    CRANE.update(lower=lower, upper=upper, ball=ball, cable=cable)


def crane_x(f):
    return 27.0 + (PARK_X - 27.0) * s5(T["crane"], T["park"], f)


def crane_root_matrix(f):
    x = crane_x(f)
    z = h_road(x)
    pitch = math.atan((h_road(x - 0.3) - h_road(x + 0.3)) / 0.6)
    return Matrix.Translation((x, CRANE_Y, z)) @ Matrix.Rotation(pitch, 4, "Y")


def crane_yaw(f):
    return math.pi - (math.pi / 2) * s5(T["slew"], T["slew"] + 30, f)


def tip_pos(f):
    return crane_root_matrix(f) @ Matrix.Translation((0, 0, UPPER_Z)) @ Matrix.Rotation(crane_yaw(f), 4, "Z") @ TIP_LOCAL


TIP_PARK = tip_pos(T["slew"] + 40)


def ball_after(ts):
    th = TH0 * math.exp(-KD * ts) * math.cos(OMEGA * ts)
    return TIP_PARK + Vector((0, -LCAB * math.sin(th), -LCAB * math.cos(th)))


PRE = {}


def precompute_pre():
    """放開前：吊車行駛、轉向造成的擺盪（小角度擺，懸點加速度驅動），再用捲揚拉到後方。"""
    a = b = va = vb = 0.0
    sub = 8
    dt = 1 / 24 / sub
    prev = None
    vel_prev = Vector((0, 0, 0))
    for f in range(T["crane"] - 2, T["release"] + 1):
        tp = tip_pos(f)
        vel = (tp - prev) * 24 if prev is not None else Vector((0, 0, 0))
        acc = (vel - vel_prev) * 24 if prev is not None else Vector((0, 0, 0))
        prev, vel_prev = tp, vel
        for _ in range(sub):
            aa = -(G / LCAB) * math.sin(a) - acc.x / LCAB * math.cos(a) - 0.5 * va
            ab = -(G / LCAB) * math.sin(b) - acc.y / LCAB * math.cos(b) - 0.5 * vb
            va += aa * dt; vb += ab * dt; a += va * dt; b += vb * dt
        w = s5(T["winch"], T["winch"] + 26, f)
        a_ = a * (1 - w)
        b_ = b * (1 - w) + (-TH0) * w
        off = Vector((LCAB * math.sin(a_), LCAB * math.sin(b_), 0))
        off.z = -math.sqrt(max(0.01, LCAB * LCAB - off.x ** 2 - off.y ** 2))
        PRE[f] = tp + off


# ---------- 剛體模擬（只算一次，之後用快取擺放） ----------
R = T["release"]
NS = 1 + 2 * (T["replay"] - 1 - R)     # 模擬格數（每格 1/48 秒）
SIM = {}


def sim_colliders():
    out = []

    def mk(name, c, s):
        bm = bmesh.new(); box(bm, c, s)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); C_SIM.objects.link(o)
        o.hide_render = True
        out.append(o)
    mk("col_floor", (0, 0, -0.25), (260, 260, 0.5))
    mk("col_plate", (0, 0, (ROAD_Z - 0.4) / 2), (2 * H, 2 * H, ROAD_Z + 0.4))
    for i, (sx, sy) in enumerate(QUADS):
        cx, cy = sx * (RW + H) / 2, sy * (RW + H) / 2
        mk(f"col_block{i}", (cx, cy, (ROAD_Z + BASE) / 2), (H - RW, H - RW, BASE - ROAD_Z))
    # 停好的吊車（履帶＋上部車體）、樹、路燈、車
    mk("col_crane_lo", (PARK_X, CRANE_Y, ROAD_Z + 0.6), (4.2, 2.4, 1.2))
    mk("col_crane_up", (PARK_X, CRANE_Y - 0.2, ROAD_Z + UPPER_Z + 0.85), (2.1, 4.4, 1.7))
    for k, (c, s) in enumerate(COLS):
        mk(f"col_prop{k}", c, s)
    return out


def run_sim():
    key = hashlib.md5(open(SCRIPT, "rb").read()).hexdigest()[:12]
    cache = os.path.join(OUT, f"sim_cache_{key}.npz")
    if os.path.exists(cache):
        d = np.load(cache)
        SIM.update(loc=d["loc"], quat=d["quat"], src="cache")
        return
    t0 = time.time()
    with bpy.context.temp_override(scene=sc):
        bpy.ops.rigidbody.world_add()
    rw = sc.rigidbody_world
    rw.time_scale = 0.5
    for attr, v in (("substeps_per_frame", 10), ("solver_iterations", 20)):
        try:
            setattr(rw, attr, v)
        except Exception as ex:
            print("rw", attr, ex)
    rw.point_cache.frame_start = 1
    rw.point_cache.frame_end = NS
    sc.frame_start, sc.frame_end = 1, NS
    vl = bpy.context.view_layer

    def add_rb(ob, kind):
        with bpy.context.temp_override(scene=sc, view_layer=vl, object=ob, active_object=ob, selected_objects=[ob]):
            bpy.ops.rigidbody.object_add(type=kind)
        return ob.rigid_body

    for o in sim_colliders():
        rb = add_rb(o, "PASSIVE"); rb.collision_shape = "BOX"; rb.friction = 0.8; rb.restitution = 0.1
    for c in CHUNKS:
        ob = c["ob"]
        ob.location = c["rest"]; ob.rotation_quaternion = (1, 0, 0, 0); ob.hide_render = False
        rb = add_rb(ob, "ACTIVE")
        rb.collision_shape = "CYLINDER" if ob.name == "watertank" else "BOX"
        rb.mass = 2.0 if c.get("extra") else 8.0
        rb.friction = 0.55; rb.restitution = 0.05
        rb.linear_damping = 0.12; rb.angular_damping = 0.3
        rb.use_deactivation = True; rb.use_start_deactivated = True
        rb.use_margin = True; rb.collision_margin = 0.02
    ball = CRANE["ball"]
    ball.location = ball_after(0.0)
    rb = add_rb(ball, "ACTIVE"); rb.kinematic = True; rb.collision_shape = "SPHERE"; rb.mass = 200
    for s in range(1, NS + 1):
        ball.location = ball_after((s - 1) / 48.0)
        ball.keyframe_insert("location", frame=s)
    n = len(CHUNKS)
    loc = np.zeros((NS + 1, n, 3), dtype=np.float32)
    quat = np.zeros((NS + 1, n, 4), dtype=np.float32)
    for s in range(1, NS + 1):
        sc.frame_set(s)
        dg = bpy.context.evaluated_depsgraph_get()
        for i, c in enumerate(CHUNKS):
            lo, q, _ = c["ob"].evaluated_get(dg).matrix_world.decompose()
            loc[s, i] = lo; quat[s, i] = (q.w, q.x, q.y, q.z)
    loc[0] = loc[1]; quat[0] = quat[1]
    rw.enabled = False
    ball.animation_data_clear()
    sc.frame_start, sc.frame_end = F0, F1
    np.savez(cache, loc=loc, quat=quat)
    SIM.update(loc=loc, quat=quat, src=f"sim {time.time() - t0:.1f}s")
    STATS["sim_seconds"] = round(time.time() - t0, 1)


def sim_time(f):
    if f < R:
        return None
    if f < T["replay"]:
        return (f - R) / 24.0
    return SIM["t_rep0"] + (f - T["replay"]) / 48.0


def sim_index(ts):
    return int(min(NS, max(1, round(1 + ts * 48))))


# ---------- 粉塵 ----------
PUFFS = []
PUFF_OBS = []


def analyse_sim():
    loc = SIM["loc"]
    rest = loc[1]
    moved = np.linalg.norm(loc - rest[None], axis=2).max(axis=1)
    hit = int(np.argmax(moved > 0.03)) if (moved > 0.03).any() else 80
    t_imp = (hit - 1) / 48.0
    SIM["t_imp"] = t_imp
    SIM["f_imp"] = R + t_imp * 24
    SIM["t_rep0"] = max(0.0, round((t_imp - 0.12) * 48) / 48.0)
    bp = ball_after(t_imp)
    rnd = random.Random(5)
    for k in range(9):
        a = rnd.uniform(-1.2, 1.2)
        v = Vector((math.sin(a) * 2.2, 1.0 + rnd.uniform(-0.6, 1.4), rnd.uniform(-0.4, 1.4)))
        PUFFS.append(dict(t0=t_imp + rnd.uniform(0, 0.12), p=bp + Vector((rnd.uniform(-0.6, 0.6), 0.9, rnd.uniform(-0.6, 0.6))),
                          v=v, size=rnd.uniform(0.55, 0.95)))
    vel = (loc[2:] - loc[1:-1]) * 48.0
    events = []
    for i in range(loc.shape[1]):
        vz = vel[:, i, 2]
        for s in range(2, len(vz)):
            if vz[s - 1] < -3.2 and vz[s] > vz[s - 1] * 0.35 and loc[s + 1, i, 2] < 3.5:
                events.append((float(-vz[s - 1]), s, i))
                break
    events.sort(reverse=True)
    for spd, s, i in events[:34]:
        p = Vector(loc[s + 1, i].tolist()); p.z = max(p.z - 0.35, BASE)
        PUFFS.append(dict(t0=s / 48.0, p=p, v=Vector((rnd.uniform(-0.8, 0.8), rnd.uniform(-0.8, 0.8), 0.25)),
                          size=0.6 + min(0.7, spd * 0.06)))
    STATS["puffs"] = len(PUFFS)
    STATS["impact_frame"] = round(SIM["f_imp"], 1)
    hits, inside = [], False
    for s in range(1, NS + 1):
        bpos = ball_after((s - 1) / 48)
        now = bpos.y + BALL_R > TY0 and TX0 < bpos.x < TX1
        if now and not inside:
            hits.append(round((s - 1) / 48, 3))
        inside = now
    SIM["hits"] = hits
    fallen = int((np.linalg.norm(loc[-1] - rest, axis=1) > 0.5).sum())
    STATS["chunks_moved_end"] = fallen


def build_puffs():
    m = mat("dust", hexc("#e2d5bd"), rough=1.0, alpha_obj=True)
    meshes = []
    for v in range(3):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        for vt in bm.verts:
            vt.co *= 1.0 + 0.28 * noise.noise(vt.co * 1.6 + Vector((v * 3.1, v * 1.7, 0)))
        me = bpy.data.meshes.new(f"puff{v}"); bm.to_mesh(me); bm.free()
        for p_ in me.polygons:
            p_.use_smooth = True
        me.materials.append(m)
        meshes.append(me)
    for k in range(len(PUFFS)):
        ob = bpy.data.objects.new(f"puff{k}", meshes[k % 3]); C_DYN.objects.link(ob)
        ob.rotation_euler = (random.random() * 3, random.random() * 3, random.random() * 3)
        try:
            ob.visible_shadow = False
        except Exception:
            pass
        ob.hide_render = True
        PUFF_OBS.append(ob)
        stat("faces", len(meshes[0].polygons))


# ---------- 相機 ----------
CAM_MAIN = [  # (格, 位置, 目標, 焦距)
    (1, (5.2, -6.4, 4.6), (0.2, 0.3, 0.3), 30),       # 開場貼近原點的 XYZ 箭頭（引擎新專案）
    (64, (19, -23.5, 19.5), (0.2, 0.4, 0.4), 30),
    (150, (22, -24, 21), (-0.5, 1.0, 2.2), 30),
    (290, (18.5, -22, 19), (-1.5, 1.5, 3.0), 30),
    (360, (10, -14.5, 13.5), (-5.0, 4.5, 4.4), 30),
    (440, (4.5, -10.5, 10.0), (-6.4, 5.4, 4.6), 30),
    (520, (7.5, -12, 11), (-5.5, 4.0, 4.0), 30),
    (590, (17, -15, 13), (2.0, -0.5, 2.5), 30),
    (650, (13.0, -14.0, 12.5), (-5.0, 0.5, 4.5), 30),
    (705, (11.0, -13.0, 11.5), (-6.0, 2.5, 5.0), 30),
    (760, (10.0, -12.5, 10.5), (-6.4, 4.5, 4.8), 30),
    (860, (6.0, -15.0, 12.0), (-6.5, 5.5, 3.2), 30),
    (950, (9.0, -17.0, 13.0), (-6.0, 5.0, 2.6), 30),
    (1031, (13.0, -19.5, 15.0), (-5.0, 4.0, 2.4), 30),
]
CAM_REPLAY = [
    (T["replay"], (0.6, -1.2, 2.0), (-6.4, 4.4, 5.4), 22),
    (T["replay"] + 26, (2.0, -9.0, 6.0), (-6.2, 4.5, 4.8), 24),
    (END, (13.5, -21.0, 18.5), (-3.0, 2.5, 3.0), 28),
]


def hermite(keys, f, idx):
    """依時間比例調整切線的 Catmull-Rom（頭尾速度為 0）。"""
    fs = [k[0] for k in keys]

    def pv(j):
        v = keys[min(len(keys) - 1, max(0, j))][idx]
        return Vector(v) if not isinstance(v, (int, float)) else Vector((v, 0, 0))
    if f <= fs[0]:
        r = pv(0)
    elif f >= fs[-1]:
        r = pv(len(keys) - 1)
    else:
        i = max(j for j in range(len(fs)) if fs[j] <= f)
        u = (f - fs[i]) / (fs[i + 1] - fs[i])
        p0, p1, p2, p3 = pv(i - 1), pv(i), pv(i + 1), pv(i + 2)
        d1 = fs[i + 1] - fs[i]
        d0 = fs[i] - fs[i - 1] if i > 0 else d1
        d2 = fs[i + 2] - fs[i + 1] if i + 2 < len(fs) else d1
        m1 = (p2 - p0) / (d0 + d1) * d1 if i > 0 else Vector((0, 0, 0))
        m2 = (p3 - p1) / (d1 + d2) * d1 if i + 2 < len(fs) else Vector((0, 0, 0))
        u2, u3 = u * u, u * u * u
        r = (2 * u3 - 3 * u2 + 1) * p1 + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * p2 + (u3 - u2) * m2
    return r if idx < 3 else r.x


def cam_state(f):
    if f >= T["replay"]:
        u = (f - T["replay"]) / (END - T["replay"])
        keys, ff = CAM_REPLAY, T["replay"] + (END - T["replay"]) * (1 - (1 - u) ** 2.2)
    else:
        keys, ff = CAM_MAIN, f
    loc = hermite(keys, ff, 1); tgt = hermite(keys, ff, 2); lens = hermite(keys, ff, 3)
    ts = sim_time(f)
    if ts is not None and SIM.get("hits"):
        amp = 0.0
        for k, th in enumerate(SIM["hits"][:3]):
            if ts >= th:
                amp += (0.22 if k == 0 else 0.1) * math.exp(-(ts - th) * 4.0)
        if f >= T["replay"]:
            amp *= 0.5
        if amp > 0.002:
            sh = Vector((math.sin(f * 2.3) + 0.5 * math.sin(f * 5.1), math.sin(f * 1.7 + 1) + 0.5 * math.cos(f * 4.3),
                         math.sin(f * 3.1 + 2)))
            loc = loc + sh * amp; tgt = tgt + sh * amp * 0.5
    return loc, tgt, lens


# ---------- 每格擺放 ----------
HULL = {}


def chunk_pre(c, f):
    """放開前：一層層疊起來 → 拆開展示 → 合回去。"""
    t_in = T["target"] + c["row"] * 8 + c["delay"]
    if c.get("extra"):
        t_in = T["target"] + TFL * 8 + 6 + c["delay"]
    if f < t_in:
        return None, None
    u = (f - t_in) / 10.0
    rest = c["rest"]
    if u < 1:
        z = rest.z + 4.0 * (1 - u * u)
    else:
        z = rest.z + max(0.0, 0.16 * math.sin(min(1.0, (u - 1) * 1.6) * math.pi)) * math.exp(-(u - 1))
    pos = Vector((rest.x, rest.y, z))
    e_out = s5(T["explode"], T["explode"] + 26, f)
    e_in = back_out((f - T["regroup"]) / 26.0) if f >= T["regroup"] else 0.0
    e = e_out * (1 - e_in)
    q = Quaternion((1, 0, 0, 0))
    if e > 0:
        d = rest - TC
        pos = pos + Vector((d.x, d.y, d.z * 0.55)) * 0.32 * e
        rnd = (int(hashlib.md5(c["ob"].name.encode()).hexdigest()[:6], 16) % 1000) / 1000.0
        q = Quaternion(Vector((rnd - 0.5, 0.5 - rnd * 0.7, 0.3)).normalized(), 0.35 * e * (rnd - 0.5))
    return pos, q


def apply_state(f):
    ts = sim_time(f)
    if ts is None:
        for c in CHUNKS:
            pos, q = chunk_pre(c, f)
            ob = c["ob"]
            if pos is None:
                ob.hide_render = True
                continue
            ob.hide_render = False
            ob.location = pos; ob.rotation_quaternion = q
    else:
        s = sim_index(ts)
        for i, c in enumerate(CHUNKS):
            ob = c["ob"]; ob.hide_render = False
            ob.location = Vector(SIM["loc"][s, i].tolist())
            ob.rotation_quaternion = Quaternion(SIM["quat"][s, i].tolist())
    vis = f >= T["crane"]
    lower, upper = CRANE["lower"], CRANE["upper"]
    lower.matrix_world = crane_root_matrix(f)
    upper.location = (0, 0, UPPER_Z); upper.rotation_euler = (0, 0, crane_yaw(f))
    for o in list(lower.children_recursive):
        o.hide_render = not vis
    ball, cable = CRANE["ball"], CRANE["cable"]
    bp = ball_after(ts) if ts is not None else PRE[max(min(PRE), min(f, max(PRE)))]
    tp = tip_pos(f)
    ball.hide_render = not vis; cable.hide_render = not vis
    ball.location = bp
    d = bp - tp
    top = bp - d.normalized() * (BALL_R + 0.5)
    dd = top - tp
    cable.location = tp
    cable.rotation_euler = dd.to_track_quat("Z", "Y").to_euler()
    cable.scale = (1, 1, dd.length)
    ball.rotation_euler = (-d).to_track_quat("Z", "Y").to_euler()
    for k, pf in enumerate(PUFFS):
        ob = PUFF_OBS[k]
        if ts is None or ts < pf["t0"] or ts > pf["t0"] + 4.0:
            ob.hide_render = True
            continue
        a = ts - pf["t0"]
        alpha = 0.82 * min(1.0, a * 10) * math.exp(-a / 1.3)
        if alpha < 0.02:
            ob.hide_render = True
            continue
        ob.hide_render = False
        sz = pf["size"] * (0.3 + 1.0 * (1 - math.exp(-a * 2.6))) * (1 + 0.22 * a)
        ob.scale = (sz, sz, sz * 0.85)
        ob.location = pf["p"] + pf["v"] * ((1 - math.exp(-a * 1.6)) / 1.6) + Vector((0, 0, 0.3 * a))
        ob.color = (1, 1, 1, alpha)
    HULL["ob"].hide_render = not ((T["select"] <= f < T["explode"] + 4) or (T["regroup"] + 22 <= f < T["regroup"] + 46))
    loc, tgt, lens = cam_state(f)
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.clip_start = min(1.0, max(0.05, (tgt - loc).length * 0.01))


# ---------- 建場景 ----------
build_grid()
build_ground()
build_town()
HULL["ob"] = build_target()
build_props()
build_crane()
precompute_pre()

world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
e[0].position, e[0].color = 0.0, (*hexc("#c4e1f8"), 1)
e[1].position, e[1].color = 0.45, (*hexc("#4f9be8"), 1)
WL.new(sp.outputs["Z"], cr.inputs["Fac"]); WL.new(cr.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.0

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.energy = 3.4; sun.data.angle = 6 * DEG; sun.data.color = (1.0, 0.96, 0.9)
sun.rotation_euler = Vector((0.45, 0.62, -0.95)).to_track_quat("-Z", "Y").to_euler()

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_end = 600
sc.camera = cam

run_sim()
analyse_sim()
build_puffs()

# 灰模版：所有物件換成同一種灰黏土（粉塵保留透明、外框保留發光；燈光、幾何、模擬不變）
if P.get("clay"):
    clay = bpy.data.materials.new("CLAY")
    try:
        clay.use_nodes = True
    except Exception:
        pass
    cb = next(n for n in clay.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    cb.inputs["Base Color"].default_value = (0.42, 0.43, 0.45, 1); cb.inputs["Roughness"].default_value = 0.85
    keep = {"dust", "outline"}
    for ob in bpy.data.objects:
        if ob.type != "MESH":
            continue
        for slot in ob.material_slots:
            if slot.material and slot.material.name not in keep:
                slot.material = clay
    for me in bpy.data.meshes:
        for i, m_ in enumerate(me.materials):
            if m_ and m_.name not in keep:
                me.materials[i] = clay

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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.2), ("Strength", 0.35), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

print("STATS", json.dumps(STATS), "SIM", SIM.get("src"), "t_imp", SIM.get("t_imp"), "hits", SIM.get("hits"))
json.dump({"stats": STATS, "timeline": T, "impact_frame": SIM.get("f_imp"), "hits_sim_s": SIM.get("hits"),
           "replay_sim_t0": SIM.get("t_rep0")}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    apply_state(P.get("frame", 760))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "devlog_day1.blend"))
r.image_settings.file_format = "PNG"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _smooth   # 60 格輸出：apply_state 兩格之間內插，見 _smooth.py
frames = _smooth.out_times(F0, F1, 24, P.get("out_fps", 24)) if P.get("anim") else [(fr, fr) for fr in P.get("preview_frames", [P.get("frame", 760)])]
tag = "clay_" if P.get("clay") else ""
for idx, fr in frames:
    path = os.path.join(OUT, f"f{idx:04d}.png" if P.get("anim") else f"prev_{tag}{fr:04d}.png")
    if P.get("anim") and os.path.exists(path) and P.get("resume", True):
        continue
    t0 = time.time()
    _smooth.goto(sc, fr, apply_state)
    r.filepath = path
    bpy.ops.render.render(write_still=True)
    print("FRAME", fr, f"{time.time() - t0:.2f}s")
print("DONE")
