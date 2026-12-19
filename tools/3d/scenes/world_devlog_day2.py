"""Devlog Day 2：「讓建築照結構真的倒塌」（頻道 C 第 2 支，代號 c2）。
沿用 Day 1（world_devlog_day1.py）的小鎮、配色、建築、吊車、剛體快取逐格擺放、clay 參數，看起來是同一款遊戲。
時間軸（1080 格 = 45 秒）：
  1–66    Day 1 重播：沒有連結的 1 m 方塊大樓被破壞球打中，整團歪扭倒成玩具積木（A 組剛體）
  66–84   倒帶（Ctrl+Z）回原狀 → 換成新大樓
  84–300  解法視覺化：牆變半透明（除錯畫面），每個連結（rigid body constraint：FIXED＋breaking threshold）
          用發光細線＋節點顯示；柱子青色（強）、樓板黃色（中）、牆白色（弱）；之後切成應力熱圖
  300–396 測試 1：一樓 4 根柱子綁炸藥、LED 閃爍
  396–580 引爆：閃光＋煙，一樓柱子消失 → 上面樓層整層往下坐 → 連鎖崩塌；連結受力變紅、斷掉時消失並閃一下（B 組）
  580–612 倒帶回原狀，換成同一棟（C 組）
  612–744 黃色吊車開進來、轉向、把破壞球拉到後方
  744–1031 放開 → 破壞球打中大樓一角：打穿一個洞、連結一條條斷、局部樓板垮下、其他部分還站著（粉塵＋碎塊）
  1032–1080 最後 48 格：撞擊瞬間 0.4 倍慢動作重播
剛體：A、B、C 三組放在同一個剛體世界，用 collision collection 分層（互不碰撞），只算一次（每步 1/48 秒），
記錄每塊位置／旋轉存成 outdir/sim_cache_<物理參數指紋>.npz，之後關掉剛體世界，由 apply_state(f) 逐格內插擺放。
連結斷裂、應力、粉塵、碎塊、閃光全部從快取算出（固定亂數種子），中途重跑結果一模一樣。
用法：Blender -b --factory-startup -noaudio -P world_devlog_day2.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct step resume save_blend raytrace exposure sim_only
        clay（true＝所有材質換成灰黏土，燈光、幾何、模擬不變；做「灰模 vs 成品」對比用）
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

# 小鎮在第 1 格前就已經蓋好（沿用 Day 1 的 pop 動畫，時間全部放在負的格數）
T = {"plate": -300, "roads": -290, "bld": -260, "target": -240, "trees": -200, "lamps": -190, "cars": -170,
     "seam": -100, "regroup": -50}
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



# =====================================================================
# Day 2：時間軸
# =====================================================================
FA_END, FAB = 66, 84            # A：Day 1 重播到 66，倒帶到 84
F_GHOST = 100                   # 牆開始變透明
F_LINK0, F_LINK1 = 118, 214     # 連結由下往上長出來
F_HEAT = 262                    # 切成應力熱圖
F_CHARGE = 312                  # 開始綁炸藥
FB = 396                        # 引爆
T_BLAST = 0.5                   # 引爆在 B 組模擬裡的時間（秒）
FB_REW0, FB_REW1 = 580, 612     # B 倒帶
F_CR0, F_CR1 = 612, 668         # 吊車開進來
F_SLEW = 670                    # 轉向（28 格）
F_WINCH = 704                   # 捲揚拉到後方（28 格）
RC = 744                        # 放開破壞球
F_SLOW = 940                    # 之後模擬時間放慢（餘震＋結果畫面）
REPLAY = 1032                   # 最後 48 格慢動作重播
SLOWMO = 0.4

# =====================================================================
# 新大樓：柱子（強）＋樓板（中）＋牆（弱），每個接觸面一個 FIXED 連結
# =====================================================================
SIM_VER = "d2v1"
NFL = 8                          # 0 = 一樓挑空（只有柱子），1–7 有牆，8 = 屋頂
SLAB_T, WALL_T = 0.22, 0.30
TOPZ = BASE + NFL + SLAB_T + 0.3
DENS = 2400.0
THR = {"col": 900.0, "slab": 260.0, "wall": 70.0}       # breaking threshold（每個子步的衝量）
THR_SCALE = {"B": P.get("thr_b", 3.0), "C": P.get("thr_c", 15.0)}   # 實測：B 整層坐下後連鎖崩塌、C 只壞一角
LINK_W = {"col": 0.07, "slab": 0.05, "wall": 0.035}
TYPE_COL = {"col": hexc("#3fe6ff"), "slab": hexc("#ffc93f"), "wall": hexc("#f4f1ea")}
CENTER2 = Vector(((TX0 + TX1) / 2, (TY0 + TY1) / 2, BASE + 4.5))

G_GH, V_GH = value_group("GHOST")   # 0 = 實心，1 = 除錯透明
G_HT, V_HT = value_group("HEAT")    # 0 = 類型顏色，1 = 應力熱圖
key_value(V_GH, [(1, 0.0), (F_GHOST, 0.0), (F_GHOST + 22, 1.0), (FB - 30, 1.0), (FB - 8, 0.62),
                 (FB_REW0, 0.62), (FB_REW1 - 4, 0.0)])
key_value(V_HT, [(1, 0.0), (F_HEAT, 0.0), (F_HEAT + 16, 1.0)])


def mat2(name, col, rough=0.7, ca=0.3, var=0.0, metal=0.0):
    """Day 1 的材質＋「除錯透明」：alpha = 1 - GHOST*(1-ca)。"""
    m = mat(name, col, rough=rough, metal=metal, var=var)
    nt = m.node_tree; N, L = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    g = gnode(nt, G_GH)
    a = N.new("ShaderNodeMath"); a.operation = "MULTIPLY_ADD"
    a.inputs[1].default_value = -(1 - ca); a.inputs[2].default_value = 1.0
    L.new(g.outputs[0], a.inputs[0]); L.new(a.outputs[0], bs.inputs["Alpha"])
    try:
        m.surface_render_method = "DITHERED"
    except Exception:
        pass
    return m


M2 = dict(col=mat2("d2_col", hexc("#cfd1d4"), rough=0.75, ca=0.32, var=0.05),
          slab=mat2("d2_slab", hexc("#b4b8bd"), rough=0.8, ca=0.3, var=0.05),
          band=mat2("d2_band", hexc("#e8743b"), rough=0.6, ca=0.3),
          wall=mat2("d2_wall", hexc("#efede6"), rough=0.72, ca=0.1, var=0.04),
          trim=mat2("d2_trim", hexc("#fbfaf6"), rough=0.55, ca=0.1),
          glass=mat2("d2_glass", hexc("#3aa6c0"), rough=0.15, ca=0.1, metal=0.05))
MAT_LIST = [M2["col"], M2["slab"], M2["band"], M2["wall"], M2["trim"], M2["glass"]]
MI = {k: i for i, k in enumerate(["col", "slab", "band", "wall", "trim", "glass"])}

EDGE = [(1, 0), (2, 0), (1, 3), (2, 3), (0, 1), (0, 2), (3, 1), (3, 2)]
CORNER = [(0, 0), (3, 0), (0, 3), (3, 3)]


def edge_dir(i, j):
    if i == 0: return (-1, 0)
    if i == 3: return (1, 0)
    if j == 0: return (0, -1)
    return (0, 1)


def face_box(bm, d, face_xy, along_c, zc, thick, along_len, h, mi, off, bev=0.0):
    """貼在外牆面的凸出物：d=外法線，face_xy=牆面座標，off=中心離牆面距離。"""
    dx, dy = d
    if dx:
        box(bm, (face_xy + dx * off, along_c, zc), (thick, along_len, h), mi=mi, bev=bev)
    else:
        box(bm, (along_c, face_xy + dy * off, zc), (along_len, thick, h), mi=mi, bev=bev)


def piece_geo(kind, k, i, j):
    """回傳 (bm, 核心盒 lo, hi)；凸出物只往外，原點之後放在邊界框中心。"""
    bm = bmesh.new()
    z0 = BASE + k
    if kind == "slab_in":
        lo = Vector((TX0 + 1, TY0 + 1, z0)); hi = Vector((TX0 + 3, TY0 + 3, z0 + SLAB_T))
        box(bm, (lo + hi) / 2, hi - lo, mi=MI["slab"], bev=0.02)
        return bm, lo, hi
    x0, y0 = TX0 + i, TY0 + j
    if kind == "col":
        h = 1.0 if k < NFL else SLAB_T + 0.3
        lo = Vector((x0, y0, z0)); hi = Vector((x0 + 1, y0 + 1, z0 + h))
        box(bm, (lo + hi) / 2, hi - lo, mi=MI["col"], bev=0.035)
        if k >= 1:
            dx = -1 if i == 0 else 1; dy = -1 if j == 0 else 1
            fx = x0 if dx < 0 else x0 + 1; fy = y0 if dy < 0 else y0 + 1
            face_box(bm, (dx, 0), fx, y0 + 0.5 + dy * 0.035, z0 + SLAB_T / 2, 0.05, 1.07, SLAB_T, MI["band"], 0.01)
            face_box(bm, (0, dy), fy, x0 + 0.5 + dx * 0.035, z0 + SLAB_T / 2, 0.05, 1.07, SLAB_T, MI["band"], 0.01)
        return bm, lo, hi
    d = edge_dir(i, j)
    fx = x0 if d[0] < 0 else x0 + 1
    fy = y0 if d[1] < 0 else y0 + 1
    face = fx if d[0] else fy
    along = (y0 + 0.5) if d[0] else (x0 + 0.5)
    if kind == "slab":
        lo = Vector((x0, y0, z0)); hi = Vector((x0 + 1, y0 + 1, z0 + SLAB_T))
        box(bm, (lo + hi) / 2, hi - lo, mi=MI["slab"], bev=0.02)
        face_box(bm, d, face, along, z0 + SLAB_T / 2, 0.05, 1.0, SLAB_T, MI["band"], 0.01)
        if k == NFL:   # 屋頂女兒牆
            if d[0]:
                box(bm, (face - d[0] * 0.1, along, z0 + SLAB_T + 0.15), (0.2, 1.0, 0.3), mi=MI["trim"], bev=0.02)
            else:
                box(bm, (along, face - d[1] * 0.1, z0 + SLAB_T + 0.15), (1.0, 0.2, 0.3), mi=MI["trim"], bev=0.02)
        return bm, lo, hi
    # wall：外側 0.3 m，樓板上方到上一層樓板
    za, zb = z0 + SLAB_T, z0 + 1.0
    if d[0]:
        xa = x0 if d[0] < 0 else x0 + 1 - WALL_T
        lo = Vector((xa, y0, za)); hi = Vector((xa + WALL_T, y0 + 1, zb))
    else:
        ya = y0 if d[1] < 0 else y0 + 1 - WALL_T
        lo = Vector((x0, ya, za)); hi = Vector((x0 + 1, ya + WALL_T, zb))
    box(bm, (lo + hi) / 2, hi - lo, mi=MI["wall"], bev=0.025)
    zc = (za + zb) / 2 + 0.02
    face_box(bm, d, face, along, zc, 0.06, 0.62, 0.56, MI["trim"], 0.02, bev=0.02)
    face_box(bm, d, face, along, zc, 0.04, 0.46, 0.42, MI["glass"], 0.045, bev=0.01)
    face_box(bm, d, face, along, zc - 0.3, 0.1, 0.72, 0.06, MI["trim"], 0.04, bev=0.015)
    return bm, lo, hi


SCEN = {}


def build_structure(tag, layer):
    pieces = []

    def add(kind, k, i, j, kin=False):
        bm, lo, hi = piece_geo(kind, k, i, j)
        xs = [v.co.x for v in bm.verts]; ys = [v.co.y for v in bm.verts]; zs = [v.co.z for v in bm.verts]
        oc = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2))
        vol = (hi - lo).x * (hi - lo).y * (hi - lo).z
        ob = bm_obj(f"{tag}_{kind}_{k}_{i}_{j}", bm, MAT_LIST, origin=tuple(oc), col=C_DYN)
        ob.rotation_mode = "QUATERNION"
        kk = "slab" if kind == "slab_in" else kind
        pieces.append(dict(ob=ob, kind=kk, k=k, lo=lo, hi=hi, rest=oc.copy(), mass=vol * DENS, kin=kin, layer=layer))
    for k in range(NFL + 1):
        for (i, j) in CORNER:
            add("col", k, i, j, kin=(tag == "B" and k == 0))
        if k == 0:
            continue
        add("slab_in", k, 1, 1)
        for (i, j) in EDGE:
            add("slab", k, i, j)
        if k < NFL:
            for (i, j) in EDGE:
                add("wall", k, i, j)
    links = []
    eps = 0.004
    for a in range(len(pieces)):
        pa = pieces[a]
        if pa["kin"]:
            continue
        for b in range(a + 1, len(pieces)):
            pb = pieces[b]
            if pb["kin"]:
                continue
            lo = [max(pa["lo"][d], pb["lo"][d]) for d in range(3)]
            hi = [min(pa["hi"][d], pb["hi"][d]) for d in range(3)]
            ext = [hi[d] - lo[d] for d in range(3)]
            if min(ext) < -eps:
                continue
            nz = sum(1 for e in ext if abs(e) <= eps); npos = sum(1 for e in ext if e > 0.05)
            if nz != 1 or npos != 2:
                continue
            kinds = {pa["kind"], pb["kind"]}
            typ = "wall" if "wall" in kinds else ("col" if kinds == {"col"} else "slab")
            links.append(dict(a=a, b=b, piv=Vector([(lo[d] + hi[d]) / 2 for d in range(3)]), typ=typ))
    if tag == "C":   # 一樓柱子固定在基礎上
        for a, pa in enumerate(pieces):
            if pa["kind"] == "col" and pa["k"] == 0:
                links.append(dict(a=a, b=-1, piv=Vector(((pa["lo"].x + pa["hi"].x) / 2, (pa["lo"].y + pa["hi"].y) / 2, BASE)),
                                  typ="col"))
    SCEN[tag] = dict(pieces=pieces, links=links, layer=layer)
    STATS[f"{tag}_pieces"] = len(pieces)
    STATS[f"{tag}_links"] = len(links)
    for t_ in ("col", "slab", "wall"):
        STATS[f"{tag}_links_{t_}"] = sum(1 for l in links if l["typ"] == t_)


def build_ground_slab():
    """一樓地坪（靜態）：十字形 9 格，角落讓給柱子。"""
    bm = bmesh.new()
    box(bm, (TX0 + 2, TY0 + 2, BASE + SLAB_T / 2 - 0.001), (2.0, 4.0, SLAB_T), bev=0.02)
    box(bm, (TX0 + 0.5, TY0 + 2, BASE + SLAB_T / 2 - 0.001), (1.0, 2.0, SLAB_T), bev=0.02)
    box(bm, (TX1 - 0.5, TY0 + 2, BASE + SLAB_T / 2 - 0.001), (1.0, 2.0, SLAB_T), bev=0.02)
    bm_obj("ground_slab", bm, M2["slab"])
    # 一樓大廳：深色內核（電梯井）讓挑空層不是空的
    bm = bmesh.new()
    box(bm, (TX0 + 2, TY0 + 2.2, BASE + SLAB_T + 0.39), (0.9, 0.7, 0.76), bev=0.03)
    o = bm_obj("lobby_core", bm, mat("lobbycore", hexc("#5b6068"), rough=0.6))
    return o


# =====================================================================
# 吊車：A 組停在中間（Day 1 位置），C 組停在大樓東角
# =====================================================================
PARK_A = (TX0 + TX1) / 2
PARK_C = TX1 - 0.55
L_A = LCAB
L_C = 5.8
KD_C = 0.22
DRAG_C = 8.0


def root_mx(x):
    z = h_road(x)
    pitch = math.atan((h_road(x - 0.3) - h_road(x + 0.3)) / 0.6)
    return Matrix.Translation((x, CRANE_Y, z)) @ Matrix.Rotation(pitch, 4, "Y")


def crane_state(f):
    """回傳 (x, yaw, 看得到嗎)。"""
    if f < FAB:
        return PARK_A, math.pi / 2, True
    if f < F_CR0:
        return 27.0, math.pi, False
    x = 27.0 + (PARK_C - 27.0) * s5(F_CR0, F_CR1, f)
    yaw = math.pi - (math.pi / 2) * s5(F_SLEW, F_SLEW + 28, f)
    return x, yaw, True


def tip_at(x, yaw):
    return root_mx(x) @ Matrix.Translation((0, 0, UPPER_Z)) @ Matrix.Rotation(yaw, 4, "Z") @ TIP_LOCAL


TIP_A = tip_at(PARK_A, math.pi / 2)
TIP_C = tip_at(PARK_C, math.pi / 2)


def ball_A(ts):
    th = TH0 * math.exp(-KD * ts) * math.cos(OMEGA * ts)
    return TIP_A + Vector((0, -L_A * math.sin(th), -L_A * math.cos(th)))


def inside_bld(p, r):
    return (p.y + r > TY0 + 0.12 and TX0 - r < p.x < TX1 + r and p.z - r < TOPZ)


BALLC = []


def precompute_ballC(n_steps):
    """放開後：單擺＋打進大樓時的阻力（球被大樓吃掉能量，打一個洞後擺回來）。每 1/48 秒存一點。"""
    th, om = TH0, 0.0
    sub = 20
    dt = 1 / 48 / sub
    for s in range(n_steps + 2):
        p = TIP_C + Vector((0, -L_C * math.sin(th), -L_C * math.cos(th)))
        BALLC.append(p)
        for _ in range(sub):
            p = TIP_C + Vector((0, -L_C * math.sin(th), -L_C * math.cos(th)))
            drag = DRAG_C if (inside_bld(p, BALL_R) and om < 0) else 0.0
            a = -(G / L_C) * math.sin(th) - KD_C * om - drag * om
            om += a * dt; th += om * dt


def ball_C(ts):
    x = ts * 48
    i = int(min(len(BALLC) - 2, max(0, math.floor(x))))
    u = min(1.0, max(0.0, x - i))
    return BALLC[i].lerp(BALLC[i + 1], u)


PRE = {}


def precompute_pre():
    """C 組放開前：吊車行駛、轉向造成的擺盪（懸點加速度驅動），再用捲揚拉到後方。"""
    a = b = va = vb = 0.0
    sub = 8
    dt = 1 / 24 / sub
    prev = None
    vel_prev = Vector((0, 0, 0))
    for f in range(F_CR0 - 2, RC + 1):
        x, yaw, _ = crane_state(max(f, F_CR0))
        tp = tip_at(x, yaw)
        vel = (tp - prev) * 24 if prev is not None else Vector((0, 0, 0))
        acc = (vel - vel_prev) * 24 if prev is not None else Vector((0, 0, 0))
        prev, vel_prev = tp, vel
        for _ in range(sub):
            aa = -(G / L_C) * math.sin(a) - acc.x / L_C * math.cos(a) - 0.5 * va
            ab = -(G / L_C) * math.sin(b) - acc.y / L_C * math.cos(b) - 0.5 * vb
            va += aa * dt; vb += ab * dt; a += va * dt; b += vb * dt
        w = s5(F_WINCH, F_WINCH + 28, f)
        a_ = a * (1 - w)
        b_ = b * (1 - w) + (-TH0) * w
        off = Vector((L_C * math.sin(a_), L_C * math.sin(b_), 0))
        off.z = -math.sqrt(max(0.01, L_C * L_C - off.x ** 2 - off.y ** 2))
        PRE[f] = tp + off


# =====================================================================
# 剛體模擬（A、B、C 三組同一個世界，collision collection 分層）
# =====================================================================
T_END = 9.4
NS = int(T_END * 48) + 2
SIM = {}


def sim_colliders():
    out = []

    def mk(name, c, s, layers=(0, 1, 2)):
        bm = bmesh.new(); box(bm, c, s)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); C_SIM.objects.link(o)
        o.hide_render = True
        out.append((o, layers))
        return o
    mk("col_floor", (0, 0, -0.25), (260, 260, 0.5))
    mk("col_plate", (0, 0, (ROAD_Z - 0.4) / 2), (2 * H, 2 * H, ROAD_Z + 0.4))
    for i, (sx, sy) in enumerate(QUADS):
        cx, cy = sx * (RW + H) / 2, sy * (RW + H) / 2
        mk(f"col_block{i}", (cx, cy, (ROAD_Z + BASE) / 2), (H - RW, H - RW, BASE - ROAD_Z))
    mk("col_crane_loA", (PARK_A, CRANE_Y, ROAD_Z + 0.6), (4.2, 2.4, 1.2), (0,))
    mk("col_crane_upA", (PARK_A, CRANE_Y - 0.2, ROAD_Z + UPPER_Z + 0.85), (2.1, 4.4, 1.7), (0,))
    mk("col_crane_loC", (PARK_C, CRANE_Y, ROAD_Z + 0.6), (4.2, 2.4, 1.2), (2,))
    mk("col_crane_upC", (PARK_C, CRANE_Y - 0.2, ROAD_Z + UPPER_Z + 0.85), (2.1, 4.4, 1.7), (2,))
    for k, (c, s) in enumerate(COLS):
        mk(f"col_prop{k}", c, s)
    # 新大樓一樓地坪（B、C 層）
    found = mk("col_gslab1", (TX0 + 2, TY0 + 2, BASE + SLAB_T / 2), (2.0, 4.0, SLAB_T), (1, 2))
    mk("col_gslab2", (TX0 + 2, TY0 + 2, BASE + SLAB_T / 2), (4.0, 2.0, SLAB_T), (1, 2))
    SIM["found"] = found
    mk("col_core", (TX0 + 2, TY0 + 2.2, BASE + SLAB_T + 0.39), (0.9, 0.7, 0.76), (1, 2))
    return out


def set_layers(rb, layers):
    for i in range(20):
        rb.collision_collections[i] = i in layers


def sim_key():
    s = json.dumps([SIM_VER, THR, THR_SCALE, NFL, SLAB_T, WALL_T, DENS, L_A, L_C, KD_C, DRAG_C, T_BLAST, NS, PARK_C, TH0])
    return hashlib.md5(s.encode()).hexdigest()[:12]


def run_sim():
    cache = os.path.join(OUT, f"sim_cache_{sim_key()}.npz")
    groups = [("A", CHUNKS), ("B", SCEN["B"]["pieces"]), ("C", SCEN["C"]["pieces"])]
    if os.path.exists(cache):
        d = np.load(cache)
        for tag, _ in groups:
            SIM[tag] = dict(loc=d[f"loc{tag}"], quat=d[f"quat{tag}"])
        SIM["src"] = "cache"
        return
    t0 = time.time()
    with bpy.context.temp_override(scene=sc):
        bpy.ops.rigidbody.world_add()
    rw = sc.rigidbody_world
    rw.time_scale = 0.5
    for attr, v in (("substeps_per_frame", 10), ("solver_iterations", 24)):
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

    for o, layers in sim_colliders():
        rb = add_rb(o, "PASSIVE"); rb.collision_shape = "BOX"; rb.friction = 0.8; rb.restitution = 0.1
        set_layers(rb, layers)
    # A：Day 1 的 1 m 方塊（沒有連結）
    for c in CHUNKS:
        ob = c["ob"]
        ob.location = c["rest"]; ob.rotation_quaternion = (1, 0, 0, 0)
        rb = add_rb(ob, "ACTIVE")
        rb.collision_shape = "CYLINDER" if ob.name == "watertank" else "BOX"
        rb.mass = 2.0 if c.get("extra") else 8.0
        rb.friction = 0.55; rb.restitution = 0.05
        rb.linear_damping = 0.12; rb.angular_damping = 0.3
        rb.use_deactivation = True; rb.use_start_deactivated = True
        rb.use_margin = True; rb.collision_margin = 0.02
        set_layers(rb, (0,))
    ballA = CRANE["ball"]
    ballA.location = ball_A(0.0)
    rb = add_rb(ballA, "ACTIVE"); rb.kinematic = True; rb.collision_shape = "SPHERE"; rb.mass = 200
    set_layers(rb, (0,))
    for s in range(1, NS + 1):
        ballA.location = ball_A((s - 1) / 48.0); ballA.keyframe_insert("location", frame=s)
    # B、C：結構大樓
    for tag in ("B", "C"):
        S = SCEN[tag]
        for p in S["pieces"]:
            ob = p["ob"]; ob.location = p["rest"]; ob.rotation_quaternion = (1, 0, 0, 0)
            rb = add_rb(ob, "ACTIVE")
            rb.collision_shape = "BOX"
            rb.mass = p["mass"]
            rb.friction = 0.6; rb.restitution = 0.03
            rb.linear_damping = 0.1; rb.angular_damping = 0.25
            rb.use_margin = True; rb.collision_margin = 0.02
            rb.use_deactivation = True
            rb.use_start_deactivated = (tag == "C")
            set_layers(rb, (S["layer"],))
            if p["kin"]:   # 炸藥柱：引爆後 3 個模擬步內沉到地下（其他東西失去支撐）
                rb.kinematic = True
                sb = 1 + int(round(T_BLAST * 48))
                for s, dz in ((1, 0.0), (sb, 0.0), (sb + 3, -1.6), (NS, -1.6)):
                    ob.location = p["rest"] + Vector((0, 0, dz)); ob.keyframe_insert("location", frame=s)
                ob.location = p["rest"]
        for l in S["links"]:
            e = bpy.data.objects.new(f"lk_{tag}", None); C_SIM.objects.link(e)
            e.location = l["piv"]
            with bpy.context.temp_override(scene=sc, view_layer=vl, object=e, active_object=e, selected_objects=[e]):
                bpy.ops.rigidbody.constraint_add(type="FIXED")
            rc = e.rigid_body_constraint
            rc.object1 = S["pieces"][l["a"]]["ob"]
            rc.object2 = S["pieces"][l["b"]]["ob"] if l["b"] >= 0 else SIM["found"]
            rc.use_breaking = True
            rc.breaking_threshold = THR[l["typ"]] * THR_SCALE[tag]
            rc.disable_collisions = False
    ballC = bpy.data.objects.new("ballC_sim", bpy.data.meshes.new("ballC_sim")); C_SIM.objects.link(ballC)
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=BALL_R); bm.to_mesh(ballC.data); bm.free()
    ballC.hide_render = True
    ballC.location = ball_C(0.0)
    rb = add_rb(ballC, "ACTIVE"); rb.kinematic = True; rb.collision_shape = "SPHERE"; rb.mass = 2000
    set_layers(rb, (2,))
    for s in range(1, NS + 1):
        ballC.location = ball_C((s - 1) / 48.0); ballC.keyframe_insert("location", frame=s)
    print("sim setup", round(time.time() - t0, 1), "s")
    arrs = {}
    for tag, lst in groups:
        n = len(lst)
        arrs[tag] = (np.zeros((NS + 1, n, 3), dtype=np.float32), np.zeros((NS + 1, n, 4), dtype=np.float32))
    for s in range(1, NS + 1):
        sc.frame_set(s)
        dg = bpy.context.evaluated_depsgraph_get()
        for tag, lst in groups:
            loc, quat = arrs[tag]
            for i, c in enumerate(lst):
                lo, q, _ = c["ob"].evaluated_get(dg).matrix_world.decompose()
                loc[s, i] = lo; quat[s, i] = (q.w, q.x, q.y, q.z)
        if s % 48 == 0:
            print("sim step", s, round(time.time() - t0, 1), "s")
    save = {}
    for tag, _ in groups:
        loc, quat = arrs[tag]
        loc[0] = loc[1]; quat[0] = quat[1]
        save[f"loc{tag}"] = loc; save[f"quat{tag}"] = quat
        SIM[tag] = dict(loc=loc, quat=quat)
    rw.enabled = False
    for o in (ballA, ballC):
        o.animation_data_clear()
    for tag in ("B",):
        for p in SCEN[tag]["pieces"]:
            if p["kin"]:
                p["ob"].animation_data_clear()
    sc.frame_start, sc.frame_end = F0, F1
    np.savez(cache, **save)
    SIM["src"] = f"sim {time.time() - t0:.1f}s"
    STATS["sim_seconds"] = round(time.time() - t0, 1)


def interp(tag, ts):
    """模擬時間 ts（秒）→ 每塊的位置、四元數（線性＋nlerp 內插）。"""
    loc, quat = SIM[tag]["loc"], SIM[tag]["quat"]
    x = 1 + ts * 48
    i = int(min(NS - 1, max(1, math.floor(x))))
    u = float(min(1.0, max(0.0, x - i)))
    lo = loc[i] * (1 - u) + loc[i + 1] * u
    q0, q1 = quat[i], quat[i + 1]
    sgn = np.sign(np.sum(q0 * q1, axis=1, keepdims=True)); sgn[sgn == 0] = 1
    q = q0 * (1 - u) + q1 * sgn * u
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    return lo, q


def qrot(q, v):
    """批次四元數旋轉：q (n,4) wxyz，v (n,3)。"""
    w = q[:, :1]; xyz = q[:, 1:]
    t = 2 * np.cross(xyz, v)
    return v + w * t + np.cross(xyz, t)


# =====================================================================
# 從快取分析：連結斷裂、應力、粉塵、碎塊、閃光
# =====================================================================
PUFFS = []
SHARDS = []
FLASHES = {}


def analyse_links(tag):
    S = SCEN[tag]; pcs = S["pieces"]; L_ = S["links"]
    loc, quat = SIM[tag]["loc"], SIM[tag]["quat"]
    rest = np.array([list(p["rest"]) for p in pcs], dtype=np.float32)
    nl = len(L_)
    ia = np.array([l["a"] for l in L_]); ib = np.array([l["b"] for l in L_])
    piv = np.array([list(l["piv"]) for l in L_], dtype=np.float32)
    ra = piv - rest[ia]
    rb_ = piv - rest[np.maximum(ib, 0)]
    d = np.zeros((NS + 1, nl), dtype=np.float32)
    for s in range(1, NS + 1):
        pa = loc[s, ia] + qrot(quat[s, ia], ra)
        pb = loc[s, np.maximum(ib, 0)] + qrot(quat[s, np.maximum(ib, 0)], rb_)
        pb[ib < 0] = piv[ib < 0]
        d[s] = np.linalg.norm(pa - pb, axis=1)
    d[0] = d[1]
    brk = np.full(nl, 10 ** 6, dtype=np.int32)
    for li in range(nl):
        idx = np.nonzero(d[:, li] > 0.05)[0]
        for s in idx:
            if s + 4 <= NS and (d[s:s + 5, li] > 0.03).all():
                brk[li] = s
                break
            if s + 4 > NS:
                brk[li] = s
                break
    S["d"] = d; S["brk"] = brk
    base = np.array([0.12 + 0.38 * max(0.0, 1 - (min(pcs[l["a"]]["k"], pcs[l["b"]]["k"] if l["b"] >= 0 else 0)) / NFL)
                     * (1.0 if l["typ"] != "wall" else 0.35) for l in L_], dtype=np.float32)
    S["base"] = base
    for typ in ("col", "slab", "wall"):
        m = np.array([l["typ"] == typ for l in L_])
        STATS[f"{tag}_broken_{typ}"] = int(((brk < 10 ** 6) & m).sum())
    STATS[f"{tag}_broken"] = int((brk < 10 ** 6).sum())
    # 閃光：每個斷掉的連結在斷的那一刻閃一下
    FLASHES[tag] = sorted([(int(brk[li]) / 48.0, li) for li in range(nl) if brk[li] < 10 ** 6])
    # 碎塊：從斷點噴出
    rnd = random.Random(11 if tag == "B" else 12)
    vel = (loc[2:] - loc[:-2]) * 24.0
    for t_, li in FLASHES[tag][:90]:
        s = int(t_ * 48)
        l = L_[li]
        v0 = Vector(vel[min(len(vel) - 1, max(0, s - 1)), l["a"]].tolist())
        for _ in range(rnd.choice((1, 1, 2))):
            SHARDS.append(dict(tag=tag, t0=t_, p=l["piv"].copy(), v=v0 * 0.6 + Vector((rnd.uniform(-1.6, 1.6), rnd.uniform(-1.6, 1.6),
                                                                                         rnd.uniform(0.5, 2.6))),
                               size=rnd.uniform(0.07, 0.17), spin=Vector((rnd.uniform(-9, 9), rnd.uniform(-9, 9), rnd.uniform(-9, 9)))))


def analyse_dust(tag, lst):
    loc = SIM[tag]["loc"]
    rnd = random.Random({"A": 5, "B": 6, "C": 7}[tag])
    vel = (loc[2:] - loc[1:-1]) * 48.0
    events = []
    for i in range(loc.shape[1]):
        vz = vel[:, i, 2]
        for s in range(2, len(vz)):
            if vz[s - 1] < -3.2 and vz[s] > vz[s - 1] * 0.35 and loc[s + 1, i, 2] < 3.5:
                events.append((float(-vz[s - 1]), s, i))
                break
    events.sort(reverse=True)
    for spd, s, i in events[:30]:
        p = Vector(loc[s + 1, i].tolist()); p.z = max(p.z - 0.35, BASE)
        PUFFS.append(dict(tag=tag, t0=s / 48.0, p=p, v=Vector((rnd.uniform(-0.8, 0.8), rnd.uniform(-0.8, 0.8), 0.25)),
                          size=0.6 + min(0.7, spd * 0.06), smoke=False))


def first_move(tag, thr=0.03):
    loc = SIM[tag]["loc"]
    moved = np.linalg.norm(loc - loc[1][None], axis=2).max(axis=1)
    return int(np.argmax(moved > thr)) if (moved > thr).any() else 60


def analyse_sim():
    # A：Day 1 重播的撞擊時間
    sA = first_move("A")
    SIM["tA_imp"] = (sA - 1) / 48.0
    SIM["tA0"] = max(0.0, SIM["tA_imp"] - 0.3)
    bp = ball_A(SIM["tA_imp"])
    rnd = random.Random(5)
    for k in range(9):
        a = rnd.uniform(-1.2, 1.2)
        PUFFS.append(dict(tag="A", t0=SIM["tA_imp"] + rnd.uniform(0, 0.12), p=bp + Vector((rnd.uniform(-0.6, 0.6), 0.9, rnd.uniform(-0.6, 0.6))),
                          v=Vector((math.sin(a) * 2.2, 1.0 + rnd.uniform(-0.6, 1.4), rnd.uniform(-0.4, 1.4))), size=rnd.uniform(0.55, 0.95), smoke=False))
    analyse_dust("A", CHUNKS)
    # B：炸藥煙＋倒塌粉塵
    for (i, j) in CORNER:
        c = Vector((TX0 + i + 0.5, TY0 + j + 0.5, BASE + 0.5))
        out = Vector((-1 if i == 0 else 1, -1 if j == 0 else 1, 0)).normalized()
        for m in range(7):
            a = rnd.uniform(-1.0, 1.0)
            dv = Matrix.Rotation(a, 3, "Z") @ out
            PUFFS.append(dict(tag="B", t0=T_BLAST + rnd.uniform(0, 0.08), p=c + dv * 0.4,
                              v=dv * rnd.uniform(2.0, 3.6) + Vector((0, 0, rnd.uniform(0.3, 1.4))), size=rnd.uniform(0.6, 1.0), smoke=True))
    analyse_links("B")
    analyse_dust("B", SCEN["B"]["pieces"])
    # C：撞擊
    sC = first_move("C")
    SIM["tC_imp"] = (sC - 1) / 48.0
    bp = ball_C(SIM["tC_imp"])
    for k in range(12):
        a = rnd.uniform(-1.3, 1.3)
        PUFFS.append(dict(tag="C", t0=SIM["tC_imp"] + rnd.uniform(0, 0.15), p=bp + Vector((rnd.uniform(-0.6, 0.6), 0.7, rnd.uniform(-0.6, 0.6))),
                          v=Vector((math.sin(a) * 2.0, rnd.uniform(-0.6, 1.0), rnd.uniform(-0.3, 1.3))), size=rnd.uniform(0.35, 0.7), smoke=False))
    for k in range(26):
        SHARDS.append(dict(tag="C", t0=SIM["tC_imp"] + rnd.uniform(0, 0.1), p=bp + Vector((rnd.uniform(-0.6, 0.6), 0.8, rnd.uniform(-0.6, 0.6))),
                           v=Vector((rnd.uniform(-3, 3), rnd.uniform(-4.5, -0.5), rnd.uniform(0.5, 4.5))), size=rnd.uniform(0.08, 0.2),
                           spin=Vector((rnd.uniform(-12, 12), rnd.uniform(-12, 12), rnd.uniform(-12, 12)))))
    analyse_links("C")
    analyse_dust("C", SCEN["C"]["pieces"])
    STATS["tA_imp"] = round(SIM["tA_imp"], 3); STATS["tC_imp"] = round(SIM["tC_imp"], 3)
    STATS["impact_frame_C"] = round(RC + SIM["tC_imp"] * 24, 1)
    STATS["puffs"] = len(PUFFS); STATS["shards"] = len(SHARDS)
    for tag in ("B", "C"):
        loc = SIM[tag]["loc"]
        rest = loc[1]
        STATS[f"{tag}_moved_end"] = int((np.linalg.norm(loc[-1] - rest, axis=1) > 0.5).sum())
        sb = 1 + int(T_BLAST * 48)
        if tag == "B":
            STATS["B_broken_before_blast"] = int((SCEN["B"]["brk"] < sb).sum())
            STATS["B_max_drift_before_blast"] = float(np.abs(loc[1:sb] - rest[None]).max())
        else:
            STATS["C_broken_before_hit"] = int((SCEN["C"]["brk"] < sC - 1).sum())
            west = np.array([p["rest"].x < TX0 + 1.6 for p in SCEN["C"]["pieces"]])
            STATS["C_west_still_standing"] = int(((np.linalg.norm(loc[-1] - rest, axis=1) < 0.15) & west).sum())
            STATS["C_west_total"] = int(west.sum())
            STATS["C_still"] = int((np.linalg.norm(loc[-1] - rest, axis=1) < 0.15).sum())
        for tt in (1, 1.25, 1.5, 1.75, 2, 3, 4, 6, 8):
            s = min(NS, int(tt * 48))
            STATS[f"{tag}_broken_by_{tt}s"] = int((SCEN[tag]["brk"] <= s).sum())
        STATS[f"{tag}_top_z_end"] = float(loc[-1][:, 2].max())


# =====================================================================
# 顯示用物件：連結線、節點、粉塵、碎塊、閃光、炸藥
# =====================================================================
LINKVIS = {}


def build_linkvis(tag):
    S = SCEN[tag]; nl = len(S["links"]); npc = len(S["pieces"])
    me = bpy.data.meshes.new(f"links_{tag}")
    verts = [(0, 0, 0)] * (nl * 8)
    faces = []
    for li in range(nl):
        o = li * 8
        faces += [(o, o + 1, o + 2, o + 3), (o + 4, o + 5, o + 6, o + 7)]
    me.from_pydata(verts, [], faces)
    tc = me.color_attributes.new("tcol", "FLOAT_COLOR", "POINT")
    cols = []
    for l in S["links"]:
        cols += list(TYPE_COL[l["typ"]]) + [1.0]
    tc.data.foreach_set("color", np.repeat(np.array(cols, dtype=np.float32).reshape(nl, 4), 8, axis=0).ravel())
    me.attributes.new("heat", "FLOAT", "POINT")
    m = bpy.data.materials.new("linkglow")
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "tcol"
    ah = N.new("ShaderNodeAttribute"); ah.attribute_name = "heat"
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.0, (*hexc("#36e07a"), 1)
    e[1].position, e[1].color = 1.0, (*hexc("#ff2a1f"), 1)
    mid = cr.color_ramp.elements.new(0.5); mid.color = (*hexc("#ffd23f"), 1)
    L.new(ah.outputs["Fac"], cr.inputs["Fac"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"
    L.new(gnode(nt, G_HT).outputs[0], mx.inputs["Factor"])
    L.new(at.outputs["Color"], mx.inputs["A"]); L.new(cr.outputs["Color"], mx.inputs["B"])
    L.new(mx.outputs["Result"], bs.inputs["Emission Color"])
    bs.inputs["Emission Strength"].default_value = 4.0
    me.materials.append(m)
    ob = bpy.data.objects.new(f"links_{tag}", me); C_DYN.objects.link(ob)
    try:
        ob.visible_shadow = False
    except Exception:
        pass
    # 節點（每塊中心一顆小亮點）
    bmn = bmesh.new()
    for _ in range(npc):
        t = bmesh.new(); bmesh.ops.create_icosphere(t, subdivisions=1, radius=0.075); merge(bmn, t)
    men = bpy.data.meshes.new(f"nodes_{tag}"); bmn.to_mesh(men); bmn.free()
    men.materials.append(mat("nodeglow", hexc("#ffffff"), rough=0.4, emis=hexc("#e8fbff"), ek=3.0))
    obn = bpy.data.objects.new(f"nodes_{tag}", men); C_DYN.objects.link(obn)
    try:
        obn.visible_shadow = False
    except Exception:
        pass
    base_ico = np.array([v.co[:] for v in men.vertices], dtype=np.float32).reshape(npc, -1, 3)
    base_ico -= base_ico.mean(axis=1, keepdims=True)
    LINKVIS[tag] = dict(ob=ob, me=me, obn=obn, men=men, ico=base_ico)
    stat("faces", len(me.polygons) + len(men.polygons))


def link_appear(l, piv_z):
    return F_LINK0 + (F_LINK1 - F_LINK0) * (piv_z - BASE) / (NFL + 0.5)


def update_linkvis(tag, f, ts, lo, q, show):
    V = LINKVIS[tag]; S = SCEN[tag]
    ob, me, obn, men = V["ob"], V["me"], V["obn"], V["men"]
    ob.hide_render = not show; obn.hide_render = not show
    if not show:
        return
    L_ = S["links"]; nl = len(L_)
    s_now = 1 + ts * 48
    ia = np.array([l["a"] for l in L_]); ib = np.array([l["b"] for l in L_])
    pa = lo[ia].astype(np.float64)
    pb = lo[np.maximum(ib, 0)].astype(np.float64)
    piv = np.array([list(l["piv"]) for l in L_])
    pb[ib < 0] = piv[ib < 0]
    app = np.array([link_appear(l, l["piv"].z) for l in L_])
    u = np.clip((f - app) / 8.0, 0, 1)
    pb = pa + (pb - pa) * u[:, None]
    brk = S["brk"]
    alive = (brk > s_now) & (u > 0)
    dvec = pb - pa
    ln = np.linalg.norm(dvec, axis=1); ln[ln < 1e-6] = 1e-6
    dirv = dvec / ln[:, None]
    ref = np.where(np.abs(dirv[:, 2:3]) < 0.9, np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]))
    p1 = np.cross(dirv, ref); p1 /= np.linalg.norm(p1, axis=1, keepdims=True)
    p2 = np.cross(dirv, p1)
    w = np.array([LINK_W[l["typ"]] for l in L_])[:, None] * 0.5
    a1, a2 = p1 * w, p2 * w
    V8 = np.stack([pa + a1, pb + a1, pb - a1, pa - a1, pa + a2, pb + a2, pb - a2, pa - a2], axis=1)
    V8[~alive] = piv[~alive][:, None, :]
    me.vertices.foreach_set("co", V8.astype(np.float32).ravel())
    si = int(min(NS, max(1, round(s_now))))
    dd = S["d"][si]
    heat = np.maximum(S["base"], np.clip(dd / 0.025, 0, 1))
    pre = np.clip(1 - (brk - s_now) / 14.0, 0, 1)
    heat = np.maximum(heat, pre)
    me.attributes["heat"].data.foreach_set("value", np.repeat(heat.astype(np.float32), 8))
    me.update()
    # 節點：第一條連結長出來後出現；所有連結都斷了就熄掉
    first = np.full(len(S["pieces"]), 1e9)
    alive_any = np.zeros(len(S["pieces"]), dtype=bool)
    for li, l in enumerate(L_):
        for k_ in (l["a"], l["b"]):
            if k_ >= 0:
                first[k_] = min(first[k_], app[li])
                alive_any[k_] |= bool(alive[li])
    vis = (f >= first) & alive_any
    pts = V["ico"] + lo[:, None, :]
    pts[~vis] = lo[~vis][:, None, :]
    men.vertices.foreach_set("co", pts.astype(np.float32).ravel())
    men.update()


PUFF_OBS = []
SHARD_OBS = []
FLASH_OBS = []
FX = {}


def build_fx():
    m_dust = mat("dust", hexc("#e2d5bd"), rough=1.0, alpha_obj=True)
    m_smoke = mat("smoke", hexc("#8f8f8c"), rough=1.0, alpha_obj=True)
    meshes = []
    for v in range(3):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        for vt in bm.verts:
            vt.co *= 1.0 + 0.28 * noise.noise(vt.co * 1.6 + Vector((v * 3.1, v * 1.7, 0)))
        me = bpy.data.meshes.new(f"puff{v}"); bm.to_mesh(me); bm.free()
        for p_ in me.polygons:
            p_.use_smooth = True
        meshes.append(me)
    for k, pf in enumerate(PUFFS):
        me = meshes[k % 3].copy(); me.materials.clear(); me.materials.append(m_smoke if pf["smoke"] else m_dust)
        ob = bpy.data.objects.new(f"puff{k}", me); C_DYN.objects.link(ob)
        ob.rotation_euler = (random.random() * 3, random.random() * 3, random.random() * 3)
        try:
            ob.visible_shadow = False
        except Exception:
            pass
        ob.hide_render = True
        PUFF_OBS.append(ob)
    m_sh = mat("shard", hexc("#b9bcc0"), rough=0.85, var=0.2)
    m_sh2 = mat("shard_w", hexc("#efede6"), rough=0.8, var=0.15)
    for k, sd in enumerate(SHARDS):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=0, radius=1.0)
        rr = random.Random(k)
        for vt in bm.verts:
            vt.co = Vector((vt.co.x * rr.uniform(0.5, 1.3), vt.co.y * rr.uniform(0.5, 1.3), vt.co.z * rr.uniform(0.35, 1.0)))
        me = bpy.data.meshes.new(f"shard{k}"); bm.to_mesh(me); bm.free()
        me.materials.append(m_sh if k % 3 else m_sh2)
        ob = bpy.data.objects.new(f"shard{k}", me); C_DYN.objects.link(ob)
        ob.hide_render = True
        SHARD_OBS.append(ob)
    m_fl = mat("flash", hexc("#fff4d6"), rough=0.5, emis=hexc("#fff0c8"), ek=12.0, alpha_obj=True)
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    mef = bpy.data.meshes.new("flash"); bm.to_mesh(mef); bm.free(); mef.materials.append(m_fl)
    for p_ in mef.polygons:
        p_.use_smooth = True
    for k in range(48):
        ob = bpy.data.objects.new(f"flash{k}", mef); C_DYN.objects.link(ob)
        try:
            ob.visible_shadow = False
        except Exception:
            pass
        ob.hide_render = True
        FLASH_OBS.append(ob)
    # 炸藥：4 包（紅色＋黑色膠帶＋LED）＋爆炸火球＋點光源
    m_tnt = mat("tnt", hexc("#c9302c"), rough=0.6)
    m_tape = mat("tape", hexc("#25272b"), rough=0.7)
    m_led = mat("led", hexc("#ff3030"), rough=0.3, emis=hexc("#ff2a2a"), ek=14.0)
    m_fire = mat("fireball", hexc("#ffb347"), rough=0.6, emis=hexc("#ff9a2e"), ek=16.0, alpha_obj=True)
    FX["tnt"] = []; FX["led"] = []; FX["fire"] = []; FX["lights"] = []
    for n, (i, j) in enumerate(CORNER):
        dx = -1 if i == 0 else 1; dy = -1 if j == 0 else 1
        c = Vector((TX0 + i + 0.5 + dx * 0.56, TY0 + j + 0.5 + dy * 0.56, BASE + 0.55))
        bm = bmesh.new()
        for k in range(3):
            cyl(bm, (c.x - dy * 0.0 + (k - 1) * 0.12 * (1 if dx * dy > 0 else -1), c.y + (k - 1) * 0.12 * (1 if dx * dy < 0 else 1) * 0, c.z),
                0.07, 0.07, 0.5, seg=10, mi=0)
        box(bm, (c.x, c.y, c.z + 0.12), (0.36, 0.36, 0.06), mi=1)
        box(bm, (c.x, c.y, c.z - 0.12), (0.36, 0.36, 0.06), mi=1)
        ob = bm_obj(f"tnt{n}", bm, [m_tnt, m_tape], origin=tuple(c), col=C_DYN)
        bm = bmesh.new(); ico(bm, (c.x + dx * 0.1, c.y + dy * 0.1, c.z + 0.2), 0.045, sub=1)
        led = bm_obj(f"led{n}", bm, m_led, col=C_DYN)
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        for vt in bm.verts:
            vt.co *= 1.0 + 0.3 * noise.noise(vt.co * 2.1 + Vector((n, 0, 0)))
        fo = bm_obj(f"fire{n}", bm, m_fire, smooth=True, col=C_DYN)
        fo.location = c
        try:
            fo.visible_shadow = False
        except Exception:
            pass
        lt = bpy.data.objects.new(f"blast_light{n}", bpy.data.lights.new(f"blast_light{n}", "POINT"))
        lt.data.color = (1.0, 0.62, 0.3); lt.data.shadow_soft_size = 0.6; lt.location = c + Vector((dx * 0.8, dy * 0.8, 0.6))
        sc.collection.objects.link(lt)
        FX["tnt"].append(ob); FX["led"].append(led); FX["fire"].append(fo); FX["lights"].append(lt)


def scen_of(f):
    return "A" if f < FAB else ("B" if f < FB_REW1 else "C")


def ts_of(f):
    if f < FAB:
        if f <= FA_END:
            return SIM["tA0"] + (f - 1) / 24.0
        te = SIM["tA0"] + (FA_END - 1) / 24.0
        return te * (1 - s5(FA_END, FAB - 2, f))
    if f < FB_REW1:
        rest = T_BLAST - 0.04
        if f < FB:
            return rest
        if f < FB_REW0:
            return T_BLAST + (f - FB) / 24.0
        te = T_BLAST + (FB_REW0 - FB) / 24.0
        return rest + (te - rest) * (1 - s5(FB_REW0, FB_REW1 - 4, f))
    if f < RC:
        return 0.0
    if f < F_SLOW:
        return (f - RC) / 24.0
    if f < REPLAY:
        return (F_SLOW - RC) / 24.0 + (f - F_SLOW) / 96.0
    return max(0.0, SIM["tC_imp"] - 0.12) + (f - REPLAY) * SLOWMO / 24.0


# =====================================================================
# 相機
# =====================================================================
CAMK = [  # (格, 位置, 目標, 焦距)；目標放低一點 → 大樓在畫面中上方，下方 1/4 留給字幕
    (1, (3.0, -7.2, 8.2), (-6.4, 4.6, 4.2), 30),
    (66, (4.0, -8.4, 8.8), (-6.4, 4.8, 3.8), 30),
    (84, (2.2, -4.2, 7.6), (-6.5, 5.5, 3.9), 30),
    (180, (0.2, -5.4, 8.0), (-6.5, 5.5, 4.1), 30),
    (300, (2.4, -5.2, 8.0), (-6.5, 5.5, 3.8), 30),
    (380, (3.4, -6.0, 7.0), (-6.5, 5.5, 3.4), 30),
    (470, (4.4, -7.4, 8.0), (-6.5, 5.5, 2.9), 30),
    (580, (5.0, -8.0, 8.6), (-6.5, 5.5, 3.0), 30),
    (612, (4.5, -6.5, 10.0), (-4.0, 2.0, 4.2), 30),
    (668, (6.0, -3.0, 10.0), (-5.0, 3.4, 5.0), 30),
    (744, (6.7, -2.4, 9.9), (-5.6, 4.0, 5.3), 30),
    (790, (5.5, -1.3, 8.9), (-5.7, 4.5, 5.4), 30),
    (880, (6.4, -0.9, 9.7), (-6.0, 4.9, 4.6), 30),
    (940, (7.0, -0.6, 10.2), (-6.0, 5.0, 4.4), 30),
    (1031, (6.5, -3.8, 10.5), (-6.0, 5.0, 4.2), 30),
]
CAM_REPLAY = [
    (REPLAY, (2.0, 0.4, 8.0), (-5.5, 4.2, 5.8), 28),
    (REPLAY + 24, (3.5, -0.2, 8.6), (-5.6, 4.4, 5.5), 29),
    (END, (5.5, -1.2, 9.4), (-5.8, 4.6, 5.0), 30),
]


def hermite(keys, f, idx):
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


def shake_amp(f):
    amp = 0.0
    if f < FAB:
        tA = ts_of(f) if f <= FA_END else -1
        if tA >= SIM["tA_imp"]:
            amp += 0.2 * math.exp(-(tA - SIM["tA_imp"]) * 4.0)
    elif f < FB_REW0:
        if f >= FB:
            amp += 0.32 * math.exp(-(f - FB) / 10.0) + 0.12 * math.exp(-max(0, f - FB - 26) / 14.0) * (f > FB + 26)
    elif RC <= f < REPLAY:
        ts = ts_of(f)
        if ts >= SIM["tC_imp"]:
            amp += 0.24 * math.exp(-(ts - SIM["tC_imp"]) * 3.5)
    elif f >= REPLAY:
        ts = ts_of(f)
        if ts >= SIM["tC_imp"]:
            amp += 0.1 * math.exp(-(ts - SIM["tC_imp"]) * 3.0)
    return amp


def cam_state(f):
    if f >= REPLAY:
        u = (f - REPLAY) / (END - REPLAY)
        keys, ff = CAM_REPLAY, REPLAY + (END - REPLAY) * (1 - (1 - u) ** 1.6)
    else:
        keys, ff = CAMK, f
    loc = hermite(keys, ff, 1); tgt = hermite(keys, ff, 2); lens = hermite(keys, ff, 3)
    # 輕微手持感
    hs = Vector((math.sin(f * 0.071) + 0.5 * math.sin(f * 0.173), math.sin(f * 0.053 + 1.3), 0.6 * math.sin(f * 0.097 + 2.1)))
    loc = loc + hs * 0.035
    amp = shake_amp(f)
    if amp > 0.002:
        sh = Vector((math.sin(f * 2.3) + 0.5 * math.sin(f * 5.1), math.sin(f * 1.7 + 1) + 0.5 * math.cos(f * 4.3), math.sin(f * 3.1 + 2)))
        loc = loc + sh * amp; tgt = tgt + sh * amp * 0.5
    return loc, tgt, lens


# =====================================================================
# 每格擺放
# =====================================================================
def place_group(lst, lo, q, show):
    for i, c in enumerate(lst):
        ob = c["ob"]
        ob.hide_render = not show
        if show:
            ob.location = Vector(lo[i].tolist())
            ob.rotation_quaternion = Quaternion(q[i].tolist())


def apply_state(f):
    sn = scen_of(f)
    ts = ts_of(f)
    for tag, lst in (("A", CHUNKS), ("B", SCEN["B"]["pieces"]), ("C", SCEN["C"]["pieces"])):
        if tag == sn:
            lo, q = interp(tag, ts)
            place_group(lst, lo, q, True)
            if tag == "B":   # 炸藥柱：引爆後不顯示（被煙蓋住）
                for i, p in enumerate(lst):
                    if p["kin"] and f >= FB and f < FB_REW0 + 10:
                        p["ob"].hide_render = True
            if tag in LINKVIS:
                show = (tag == "B" and F_LINK0 <= f < FB_REW1 - 6)
                update_linkvis(tag, f, ts, lo, q, show)
        else:
            place_group(lst, None, None, False)
            if tag in LINKVIS:
                update_linkvis(tag, f, 0, None, None, False)
    # 吊車＋球
    x, yaw, vis = crane_state(f)
    lower, upper = CRANE["lower"], CRANE["upper"]
    lower.matrix_world = root_mx(x)
    upper.location = (0, 0, UPPER_Z); upper.rotation_euler = (0, 0, yaw)
    for o in list(lower.children_recursive):
        o.hide_render = not vis
    ball, cable = CRANE["ball"], CRANE["cable"]
    ball.hide_render = not vis; cable.hide_render = not vis
    if sn == "A":
        bp = ball_A(ts); tp = TIP_A; Lc = L_A
    else:
        tp = tip_at(x, yaw); Lc = L_C
        bp = ball_C(ts) if f >= RC else PRE.get(f, tp - Vector((0, 0, L_C)))
    ball.location = bp
    d = bp - tp
    top = bp - d.normalized() * (BALL_R + 0.5)
    dd = top - tp
    cable.location = tp
    cable.rotation_euler = dd.to_track_quat("Z", "Y").to_euler()
    cable.scale = (1, 1, dd.length)
    ball.rotation_euler = (-d).to_track_quat("Z", "Y").to_euler()
    # 粉塵／煙
    for k, pf in enumerate(PUFFS):
        ob = PUFF_OBS[k]
        if pf["tag"] != sn or ts < pf["t0"] or ts > pf["t0"] + 5.0:
            ob.hide_render = True
            continue
        a = ts - pf["t0"]
        life = 2.2 if pf["smoke"] else 1.3
        alpha = (0.9 if pf["smoke"] else 0.82) * min(1.0, a * 10) * math.exp(-a / life)
        if alpha < 0.02:
            ob.hide_render = True
            continue
        ob.hide_render = False
        sz = pf["size"] * (0.3 + 1.0 * (1 - math.exp(-a * 2.6))) * (1 + 0.25 * a)
        ob.scale = (sz, sz, sz * 0.85)
        ob.location = pf["p"] + pf["v"] * ((1 - math.exp(-a * 1.6)) / 1.6) + Vector((0, 0, (0.45 if pf["smoke"] else 0.3) * a))
        ob.color = (1, 1, 1, alpha)
    # 碎塊
    for k, sd in enumerate(SHARDS):
        ob = SHARD_OBS[k]
        if sd["tag"] != sn or ts < sd["t0"]:
            ob.hide_render = True
            continue
        a = ts - sd["t0"]
        p = sd["p"] + sd["v"] * a + Vector((0, 0, -0.5 * G * a * a))
        floor = BASE + 0.05 if (RW < abs(p.x) < H and RW < abs(p.y) < H) else ROAD_Z + 0.05
        spin = 1.0
        if p.z < floor + sd["size"] * 0.5:
            # 落地：找落地時間，之後停住（只滑一點）
            vz, z0 = sd["v"].z, sd["p"].z - floor - sd["size"] * 0.5
            disc = vz * vz + 2 * G * max(0.0, z0)
            tl = (vz + math.sqrt(disc)) / G if disc >= 0 else a
            tl = min(tl, a)
            p = sd["p"] + sd["v"] * tl + Vector((0, 0, -0.5 * G * tl * tl))
            slide = Vector((sd["v"].x, sd["v"].y, 0)) * 0.12 * (1 - math.exp(-(a - tl) * 5))
            p = p + slide
            p.z = floor + sd["size"] * 0.4
            a = tl
            spin = 1.0
        ob.hide_render = False
        ob.location = p
        ob.rotation_euler = (sd["spin"] * a * spin).to_tuple()
        ob.scale = (sd["size"],) * 3
    # 閃光（連結斷掉那一刻）
    used = 0
    if sn in FLASHES:
        L_ = SCEN[sn]["links"]
        recent = [(t_, li) for (t_, li) in FLASHES[sn] if ts - 0.16 <= t_ <= ts]
        if f >= REPLAY or (sn == "C" and f < RC):
            recent = [r for r in recent] if f >= REPLAY else []
        lo, q = interp(sn, ts)
        for t_, li in recent[-24:]:
            ob = FLASH_OBS[used]; used += 1
            l = L_[li]
            pa = Vector(lo[l["a"]].tolist())
            u = (ts - t_) / 0.16
            ob.hide_render = False
            ob.location = l["piv"].lerp(pa, 0.25) if l["b"] >= 0 else l["piv"]
            s_ = (0.04 + 0.11 * math.sin(min(1.0, u) * math.pi)) * (1.4 if l["typ"] == "col" else 1.0)
            ob.scale = (s_, s_, s_)
            ob.color = (1, 1, 1, max(0.0, 1 - u))
    for k in range(used, len(FLASH_OBS)):
        FLASH_OBS[k].hide_render = True
    # 炸藥、LED、火球、爆炸光
    for n in range(4):
        tf = F_CHARGE + n * 8
        on = sn == "B" and tf <= f < FB
        ob = FX["tnt"][n]; ob.hide_render = not on
        if on:
            u = min(1.0, (f - tf) / 8.0)
            s_ = back_out(u)
            ob.scale = (s_, s_, s_)
        period = max(3, int(16 - 13 * s5(F_CHARGE + 30, FB, f)))
        FX["led"][n].hide_render = not (on and (f // max(1, period // 2)) % 2 == 0 and f >= tf + 8)
        fo = FX["fire"][n]; lt = FX["lights"][n]
        a = (f - FB) if sn == "B" else -1
        if 0 <= a < 16:
            fo.hide_render = False
            s_ = 0.3 + 0.9 * (1 - math.exp(-a / 2.5))
            fo.scale = (s_, s_, s_ * 0.9)
            fo.color = (1, 1, 1, max(0.0, 1 - a / 16) ** 1.5)
            lt.data.energy = 20000 * math.exp(-a / 3.0)
        else:
            fo.hide_render = True
            lt.data.energy = 0.0
    loc, tgt, lens = cam_state(f)
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.clip_start = min(1.0, max(0.05, (tgt - loc).length * 0.01))
    focus.location = tgt


# =====================================================================
# 建場景
# =====================================================================
build_grid()
build_ground()
build_town()
hull = build_target()
hull.hide_render = True
build_ground_slab()
build_structure("B", 1)
build_structure("C", 2)
build_props()
build_crane()
precompute_ballC(NS + 4)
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
focus = bpy.data.objects.new("focus", None); sc.collection.objects.link(focus)
if P.get("dof", True):
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = focus
    cam.data.dof.aperture_fstop = P.get("fstop", 2.2)

run_sim()
if P.get("sim_only"):
    analyse_sim()
    print("STATS", json.dumps(STATS, indent=1))
    json.dump({"stats": STATS}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
    sys.exit(0)
analyse_sim()
build_linkvis("B")
build_fx()

if P.get("clay"):
    clay = bpy.data.materials.new("CLAY")
    try:
        clay.use_nodes = True
    except Exception:
        pass
    cb = next(n for n in clay.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    cb.inputs["Base Color"].default_value = (0.42, 0.43, 0.45, 1); cb.inputs["Roughness"].default_value = 0.85
    keep = {"dust", "smoke", "outline", "linkglow", "nodeglow", "flash", "fireball", "led"}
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.2), ("Strength", 0.4), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

print("STATS", json.dumps(STATS), "SIM", SIM.get("src"))
json.dump({"stats": STATS, "impact_frame_C": STATS.get("impact_frame_C"), "tA0": SIM.get("tA0"), "tC_imp": SIM.get("tC_imp")},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    apply_state(P.get("frame", 800))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "devlog_day2.blend"))
r.image_settings.file_format = "PNG"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _smooth   # 60 格輸出：apply_state 兩格之間內插，見 _smooth.py
frames = _smooth.out_times(F0, F1, 24, P.get("out_fps", 24)) if P.get("anim") else [(fr, fr) for fr in P.get("preview_frames", [P.get("frame", 800)])]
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
