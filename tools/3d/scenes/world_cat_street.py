"""黃昏貓咪小巷：全程式生成、一層一層「長出來」的 Blender 世界（逐層搭建短片用）。
參考 tools/3d/world_temple_dusk.py 的做法（高度函數、bmesh 合併、GN 撒點、世界節點天空），
但改成一支連續動畫：1 粗模 → 2 細模 → 3 材質 → 4 道具 → 5 黃昏點燈 → 6 生命（三花貓走進巷子）→ 7 成品。
用法：Blender -b --factory-startup -noaudio -P world_cat_street.py -- params.json outdir
params: w h samples frames[f0,f1] step(每幾格渲一張) frame(單張預覽) anim save_blend raytrace cat(glb 路徑)
"""
import bpy, bmesh, math, random, json, sys, os
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(11)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 24
F0, F1 = P.get("frames", [1, 1260])
sc.frame_start, sc.frame_end = F0, F1

# 時間軸（格）：每一層開始的格數
T = {"block": 1, "detail": 150, "mat": 330, "props": 470, "dusk": 620, "life": 820, "final": 1020, "end": 1260}
T.update(P.get("timeline", {}))
STREET_W, WALK_W = 2.6, 1.1          # 半寬：車道、人行道
BX = STREET_W + WALK_W               # 建築正面的 x
Y0, Y1 = -4.0, 44.0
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


# ---------- 全域控制值：材質掃過、入夜 ----------
def value_group(name):
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
    v = ng.nodes.new("ShaderNodeValue")
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(v.outputs[0], out.inputs[0])
    return ng, v


G_WIPE, V_WIPE = value_group("WIPE_T")      # 材質從近到遠掃過：y < 值 的地方換成真材質
G_NIGHT, V_NIGHT = value_group("NIGHT")     # 0 白天 → 1 入夜（燈一盞一盞亮）


def key_value(v, pairs):
    for f, x in pairs:
        v.outputs[0].default_value = x
        v.outputs[0].keyframe_insert("default_value", frame=f)


key_value(V_WIPE, [(1, Y0 - 3), (T["mat"], Y0 - 3), (T["props"] - 10, Y1 + 6)])
key_value(V_NIGHT, [(1, 0.0), (T["dusk"] + 60, 0.0), (T["life"] - 10, 1.0)])

M = {}


def gnode(nt, group):
    n = nt.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    return n


def mat(name, col, rough=0.6, metal=0.0, emis=None, ek=0.0, tex=None, alpha=None, rand_on=True):
    """真材質＋黏土材質混合：掃過的值決定顯示哪一個；發光強度乘入夜值（每個物件隨機順序亮燈）。"""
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
    col_sock = real.inputs["Base Color"]
    if tex == "asphalt":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 9; nz.inputs["Detail"].default_value = 8
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.35, (*[c * 0.55 for c in col], 1)
        e[1].position, e[1].color = 0.7, (*[min(1, c * 1.25) for c in col], 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.25
        L.new(nz.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], real.inputs["Normal"])
    elif tex == "tiles":
        br = N.new("ShaderNodeTexBrick"); br.inputs["Scale"].default_value = 3.0
        br.inputs["Color1"].default_value = (*col, 1); br.inputs["Color2"].default_value = (*[c * 0.82 for c in col], 1)
        br.inputs["Mortar"].default_value = (*[c * 0.5 for c in col], 1); br.inputs["Mortar Size"].default_value = 0.012
        br.offset = 0.0
        L.new(br.outputs["Color"], col_sock)
    elif tex == "wall":
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.6; nz.inputs["Detail"].default_value = 6
        tc = N.new("ShaderNodeTexCoord"); L.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.72 for c in col], 1)
        e[1].position, e[1].color = 0.75, (*col, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], col_sock)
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
        night = gnode(nt, G_NIGHT)
        if rand_on:   # 入夜值超過這個物件的隨機門檻才亮：燈一盞一盞亮起來
            oi = N.new("ShaderNodeObjectInfo")
            sub = N.new("ShaderNodeMath"); sub.operation = "SUBTRACT"
            mul0 = N.new("ShaderNodeMath"); mul0.operation = "MULTIPLY"; mul0.inputs[1].default_value = 0.85
            L.new(oi.outputs["Random"], mul0.inputs[0])
            L.new(night.outputs[0], sub.inputs[0]); L.new(mul0.outputs[0], sub.inputs[1])
            sat = N.new("ShaderNodeMath"); sat.operation = "MULTIPLY"; sat.use_clamp = True; sat.inputs[1].default_value = 8.0
            L.new(sub.outputs[0], sat.inputs[0]); on = sat.outputs[0]
        else:
            on = night.outputs[0]
        k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = ek
        L.new(on, k.inputs[0]); L.new(k.outputs[0], real.inputs["Emission Strength"])
    if alpha is not None:
        real.inputs["Alpha"].default_value = alpha
    # 黏土＋掃過
    clay = N.new("ShaderNodeBsdfPrincipled")
    clay.inputs["Base Color"].default_value = (0.42, 0.43, 0.46, 1); clay.inputs["Roughness"].default_value = 0.85
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    wipe = gnode(nt, G_WIPE)
    mr = N.new("ShaderNodeMath"); mr.operation = "SUBTRACT"
    L.new(wipe.outputs[0], mr.inputs[0]); L.new(sep.outputs["Y"], mr.inputs[1])
    cl = N.new("ShaderNodeMath"); cl.operation = "MULTIPLY"; cl.use_clamp = True; cl.inputs[1].default_value = 1.2
    L.new(mr.outputs[0], cl.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(cl.outputs[0], mix.inputs[0]); L.new(clay.outputs[0], mix.inputs[1]); L.new(real.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    M[name] = m
    return m


# ---------- 幾何小工具 ----------
def bm_obj(name, bm, material, smooth=False, origin=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if origin is not None:   # 原點移到指定點（長出來的動畫以原點為中心縮放）
        me.transform(Matrix.Translation(-Vector(origin)))
    ob = bpy.data.objects.new(name, me)
    if origin is not None:
        ob.location = origin
    me.materials.append(material)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    C_WORLD.objects.link(ob)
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


def cyl(bm, c, r1, r2, h, seg=16, axis="Z"):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    vs = res["verts"]
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def ico(bm, c, r, sub=2, sz=(1, 1, 1)):
    vs = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)["verts"]
    bmesh.ops.scale(bm, vec=Vector(sz), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


def torus(bm, c, R, r, axis="X", seg=20, rseg=8):
    vs = []
    ring = []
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
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)


# ---------- 長出來的動畫 ----------
POPS = []   # (obj, frame, kind)


def pop(ob, f, kind="grow"):
    """kind: grow＝從原點長大（彈一下）；rise＝只往上長；drop＝從上方掉下來彈一下。"""
    f = int(f)
    POPS.append((ob, f, kind))
    if kind == "drop":
        z = ob.location.z
        ob.scale = (0.001, 0.001, 0.001); ob.keyframe_insert("scale", frame=f - 1)
        ob.scale = (1, 1, 1); ob.keyframe_insert("scale", frame=f)
        for df, dz in ((0, 2.6), (9, 0.0), (13, 0.16), (17, 0.0)):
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


# ---------- 地面 ----------
def build_ground():
    bm = bmesh.new(); box(bm, (0, (Y0 + Y1) / 2, -0.05), (STREET_W * 2, Y1 - Y0, 0.1))
    road = bm_obj("road", bm, mat("asphalt", hexc("#3b3f47"), rough=0.55, tex="asphalt"))
    walks = []
    for s in (-1, 1):
        bm = bmesh.new(); box(bm, (s * (STREET_W + WALK_W / 2), (Y0 + Y1) / 2, 0.06), (WALK_W, Y1 - Y0, 0.12))
        walks.append(bm_obj(f"sidewalk{s}", bm, mat("tiles", hexc("#b7aea1"), rough=0.8, tex="tiles")))
        bm = bmesh.new(); box(bm, (s * STREET_W, (Y0 + Y1) / 2, 0.065), (0.12, Y1 - Y0, 0.13))
        walks.append(bm_obj(f"curb{s}", bm, mat("curb", hexc("#8c8b88"), rough=0.7)))
    bm = bmesh.new()
    for i in range(14):   # 中線虛線（沒有字）
        box(bm, (0, Y0 + 1.5 + i * 3.4, 0.003), (0.1, 1.6, 0.006))
    lines = bm_obj("lane_marks", bm, mat("paint", hexc("#d9d4c7"), rough=0.5))
    bm = bmesh.new(); cyl(bm, (0.9, 6.5, 0.004), 0.38, 0.38, 0.012, seg=32)
    manhole = bm_obj("manhole", bm, mat("iron", hexc("#2b2a29"), rough=0.4, metal=0.8))
    pop(road, T["block"], "rise")
    for i, o in enumerate(walks):
        pop(o, T["block"] + 6 + i * 3, "rise")
    pop(lines, T["detail"] + 4); pop(manhole, T["detail"] + 10)
    # 遠方橫街的地面
    bm = bmesh.new(); box(bm, (0, Y1 + 4, -0.05), (40, 8, 0.1))
    pop(bm_obj("cross_street", bm, M["asphalt"]), T["block"] + 4, "rise")


# ---------- 建築 ----------
WALLS = ["#c9b8a6", "#9aa5a8", "#b98f7a", "#d8cfc0", "#8e9a8f", "#a3876a", "#c2a48a", "#7f8a96"]
NEON = [hexc("#ff3fa4"), hexc("#29e3ff"), hexc("#ffd23f"), hexc("#ff6a2b"), hexc("#7dff6a"), hexc("#b06bff")]
LAMPS = []          # 點光源位置與顏色（入夜後亮）
SIGNS = []
BUILD_ORDER = []


def building(side, y0, width, floors, idx):
    s = side
    depth = 6.0
    h = floors * 3.0 + 0.4
    x_face = s * BX
    xc = s * (BX + depth / 2)
    yc = y0 + width / 2
    wall_col = hexc(random.choice(WALLS))
    bm = bmesh.new(); box(bm, (xc, yc, h / 2), (depth, width - 0.08, h))
    body = bm_obj(f"bld{idx}", bm, mat(f"wall{idx}", wall_col, rough=0.85, tex="wall"), origin=(xc, yc, 0))
    t_block = T["block"] + 10 + idx * 4
    pop(body, t_block, "rise")
    BUILD_ORDER.append(body)
    det = T["detail"] + 6 + idx * 6
    # 屋頂女兒牆、水塔
    bm = bmesh.new()
    box(bm, (x_face + s * 0.08, yc, h + 0.25), (0.16, width - 0.1, 0.5))
    box(bm, (s * (BX + depth - 0.08), yc, h + 0.25), (0.16, width - 0.1, 0.5))
    if random.random() < 0.45:
        cyl(bm, (xc + s * 1.2, yc, h + 0.9), 0.55, 0.55, 1.3, seg=14)
    pop(bm_obj(f"roof{idx}", bm, mat(f"wall{idx}d", [c * 0.8 for c in wall_col], rough=0.9), origin=(xc, yc, h)), det)
    # 一樓店面：木作門面＋玻璃（夜裡暖光）＋遮雨棚
    shop_col = hexc(random.choice(["#4a3426", "#2f3a3f", "#5a2f2a", "#3d3d3d"]))
    bm = bmesh.new(); box(bm, (x_face - s * 0.04, yc, 1.45), (0.1, width - 0.4, 2.9))
    pop(bm_obj(f"shopframe{idx}", bm, mat(f"shopwood{idx}", shop_col, rough=0.6), origin=(x_face, yc, 1.4)), det + 2)
    bm = bmesh.new(); box(bm, (x_face - s * 0.1, yc, 1.25), (0.04, width - 1.0, 2.0))
    glass = bm_obj(f"shopglass{idx}", bm, mat("shopglow", hexc("#2a2622"), rough=0.15, emis=hexc("#ff9e55"), ek=0.8),
                   origin=(x_face, yc, 1.25))
    pop(glass, det + 4)
    LAMPS.append(((x_face - s * 1.0, yc, 2.2), hexc("#ffb36b"), 40, "shop"))
    awn_col = hexc(random.choice(["#b8322c", "#2c6e8f", "#e0a42b", "#3c7a4a", "#8a3b78", "#d8d0c0"]))
    bm = bmesh.new()
    awn_w = width - 0.6
    ax = x_face - s * 0.55
    for k in range(2):
        pass
    verts = [bm.verts.new(v) for v in ((x_face, yc - awn_w / 2, 3.05), (x_face, yc + awn_w / 2, 3.05),
                                        (x_face - s * 1.1, yc + awn_w / 2, 2.6), (x_face - s * 1.1, yc - awn_w / 2, 2.6))]
    bm.faces.new(verts if s > 0 else list(reversed(verts)))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.04)
    box(bm, (x_face - s * 1.1, yc, 2.48), (0.04, awn_w, 0.25))
    pop(bm_obj(f"awning{idx}", bm, mat(f"awn{idx}", awn_col, rough=0.75), origin=(x_face, yc, 3.0)), det + 8)
    # 樓上窗戶：亮／暗兩個物件
    lit_bm, dark_bm = bmesh.new(), bmesh.new()
    frame_bm = bmesh.new()
    ncol = max(1, int(width // 1.6))
    for fl in range(1, floors):
        for c in range(ncol):
            wy = y0 + (c + 0.5) * width / ncol
            wz = fl * 3.0 + 1.5
            tgt = lit_bm if random.random() < 0.55 else dark_bm
            box(tgt, (x_face - s * 0.02, wy, wz), (0.04, 0.85, 1.2))
            box(frame_bm, (x_face - s * 0.05, wy, wz - 0.66), (0.14, 1.0, 0.08))   # 窗台
            if random.random() < 0.3:   # 冷氣室外機
                box(frame_bm, (x_face - s * 0.3, wy + 0.65, wz - 0.9), (0.45, 0.6, 0.45))
    for nm, b_, mm in (("lit", lit_bm, mat("win_lit", hexc("#2b2d33"), rough=0.1, emis=hexc("#ffb86a"), ek=1.1)),
                       ("dark", dark_bm, mat("win_dark", hexc("#1d2430"), rough=0.08, metal=0.3)),
                       ("sill", frame_bm, mat("sill", hexc("#d9d6cf"), rough=0.7))):
        if len(b_.verts):
            pop(bm_obj(f"{nm}{idx}", b_, mm, origin=(x_face, yc, 4.5)), det + 12)
        else:
            b_.free()
    # 直立招牌（只有色塊和光條，不放字）
    if random.random() < 0.75 and floors >= 2:
        col = random.choice(NEON)
        sy = y0 + random.uniform(0.6, width - 0.6)
        sz = random.uniform(3.6, 4.6)
        bm = bmesh.new(); box(bm, (x_face - s * 0.55, sy, sz), (0.6, 0.14, 2.2))
        board = bm_obj(f"sign{idx}", bm, mat("signbox", hexc("#22252b"), rough=0.4, metal=0.4), origin=(x_face, sy, sz))
        bm = bmesh.new()
        for k in range(4):
            box(bm, (x_face - s * 0.55, sy, sz - 0.8 + k * 0.53), (0.42, 0.16, 0.3 + random.random() * 0.08))
        glow = bm_obj(f"signglow{idx}", bm, mat(f"neon{NEON.index(col)}", [c * 0.4 for c in col], rough=0.3, emis=col, ek=4.5),
                      origin=(x_face, sy, sz))
        pop(board, det + 16); pop(glow, det + 18)
        SIGNS.append(glow)
        LAMPS.append(((x_face - s * 1.1, sy, sz), col, 60, "neon"))
    return h


def build_buildings():
    idx = 0
    for s in (-1, 1):
        y = Y0
        while y < Y1 - 1:
            w = random.uniform(3.6, 6.2)
            fl = random.choice([2, 3, 3, 4, 4, 5])
            building(s, y, min(w, Y1 - y), fl, idx)
            idx += 1
            y += w
    # 巷尾：橫街對面的一排高樓剪影（窗點發光）
    bm = bmesh.new(); bm2 = bmesh.new()
    x = -16
    while x < 16:
        w = random.uniform(3, 6); h = random.uniform(10, 22)
        box(bm, (x + w / 2, Y1 + 11, h / 2), (w - 0.2, 5, h))
        for r in range(int(h // 2.2)):
            for c in range(int(w // 1.2)):
                if random.random() < 0.4:
                    box(bm2, (x + 0.6 + c * 1.2, Y1 + 8.45, 1.6 + r * 2.2), (0.5, 0.05, 0.8))
        x += w
    far = bm_obj("far_towers", bm, mat("far", hexc("#4a5060"), rough=0.9), origin=(0, Y1 + 11, 0))
    farw = bm_obj("far_windows", bm2, mat("far_win", hexc("#2a2f3a"), rough=0.3, emis=hexc("#ffd59a"), ek=2.5, rand_on=False),
                  origin=(0, Y1 + 8.4, 0))
    pop(far, T["block"] + 60, "rise"); pop(farw, T["detail"] + 120)


# ---------- 電線桿與電線、燈籠串 ----------
def catenary(p0, p1, sag, n=24):
    return [p0.lerp(p1, i / (n - 1)) - Vector((0, 0, sag * 4 * (i / (n - 1)) * (1 - i / (n - 1)))) for i in range(n)]


def wire(name, pts, r, material, f_start, f_len=24):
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


def build_poles():
    tops = []
    pole_m = mat("pole", hexc("#8d8a84"), rough=0.75)
    wire_m = mat("wire", hexc("#141414"), rough=0.6)
    for i, y in enumerate([1.5, 10.5, 19.5, 28.5, 37.5]):
        s = -1 if i % 2 == 0 else 1
        x = s * (STREET_W + 0.35)
        bm = bmesh.new(); cyl(bm, (x, y, 4.2), 0.13, 0.1, 8.4, seg=12)
        box(bm, (x, y, 7.6), (1.6, 0.12, 0.12))      # 橫擔
        box(bm, (x, y, 7.0), (1.2, 0.1, 0.1))
        cyl(bm, (x - s * 0.2, y, 6.2), 0.22, 0.22, 0.6, seg=12)   # 變壓器
        pole = bm_obj(f"pole{i}", bm, pole_m, origin=(x, y, 0))
        pop(pole, T["detail"] + 30 + i * 10, "rise")
        # 路燈
        bm = bmesh.new(); box(bm, (x - s * 0.7, y, 5.2), (1.2, 0.08, 0.08)); box(bm, (x - s * 1.3, y, 5.12), (0.4, 0.22, 0.1))
        arm_ = bm_obj(f"lamparm{i}", bm, pole_m, origin=(x, y, 5.2)); pop(arm_, T["detail"] + 44 + i * 10)
        bm = bmesh.new(); box(bm, (x - s * 1.3, y, 5.06), (0.34, 0.18, 0.02))
        bulb = bm_obj(f"lampbulb{i}", bm, mat("streetlamp", hexc("#fff4dc"), rough=0.2, emis=hexc("#ffe2b0"), ek=25.0),
                      origin=(x - s * 1.3, y, 5.06)); pop(bulb, T["detail"] + 46 + i * 10)
        LAMPS.append(((x - s * 1.3, y, 4.9), hexc("#ffd9a0"), 260, "street"))
        tops.append((Vector((x - 0.75, y, 7.6)), Vector((x + 0.75, y, 7.6)), Vector((x - 0.6, y, 7.0)), Vector((x + 0.6, y, 7.0))))
    k = 0
    for a, b in zip(tops, tops[1:]):
        for j in range(4):
            wire(f"wire{k}", catenary(a[j], b[j], 0.45 + 0.1 * j), 0.012, wire_m, T["detail"] + 90 + k * 2); k += 1
    # 電線拉到兩邊建築
    for i, t in enumerate(tops):
        for s in (-1, 1):
            p1 = Vector((s * BX, t[0].y + random.uniform(-2, 2), random.uniform(5.5, 7.5)))
            wire(f"drop{k}", catenary(t[2] if s < 0 else t[3], p1, 0.3), 0.01, wire_m, T["detail"] + 110 + i * 3); k += 1


def build_lanterns():
    rope_m = mat("rope", hexc("#3a2a1e"), rough=0.8)
    lan_m = mat("lantern", hexc("#c4301f"), rough=0.6, emis=hexc("#ff5a2a"), ek=6.0)
    for row, (y, z) in enumerate(((14.5, 5.4), (24.0, 5.6))):
        a, b = Vector((-BX, y, z)), Vector((BX, y + 0.4, z))
        pts = catenary(a, b, 0.7, n=30)
        wire(f"lanrope{row}", pts, 0.015, rope_m, T["props"] + 20 + row * 20)
        n = 7
        for i in range(n):
            p = pts[int((i + 0.5) / n * (len(pts) - 1))]
            bm = bmesh.new(); ico(bm, (p.x, p.y, p.z - 0.32), 0.2, sub=2, sz=(1, 1, 1.35))
            cyl(bm, (p.x, p.y, p.z - 0.06), 0.09, 0.09, 0.06, seg=10); cyl(bm, (p.x, p.y, p.z - 0.58), 0.09, 0.09, 0.05, seg=10)
            lan = bm_obj(f"lantern{row}_{i}", bm, lan_m, smooth=True, origin=(p.x, p.y, p.z - 0.32))
            pop(lan, T["props"] + 30 + row * 20 + i * 3, "drop")
        LAMPS.append(((0, y, z - 0.9), hexc("#ff6a3a"), 140, "lantern"))


# ---------- 道具 ----------
def bicycle(x, y, rz, i):
    bm = bmesh.new()
    torus(bm, (0, -0.52, 0.33), 0.31, 0.025, axis="X"); torus(bm, (0, 0.52, 0.33), 0.31, 0.025, axis="X")
    for a, b in (((0, -0.52, 0.33), (0, -0.05, 0.75)), ((0, -0.05, 0.75), (0, 0.45, 0.75)), ((0, 0.45, 0.75), (0, 0.52, 0.33)),
                 ((0, -0.05, 0.75), (0, 0.1, 0.33)), ((0, 0.1, 0.33), (0, 0.52, 0.33)), ((0, 0.45, 0.75), (0, 0.5, 0.95))):
        a, b = Vector(a), Vector(b); d = b - a
        res = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.018, radius2=0.018, depth=d.length)
        q = d.to_track_quat("Z", "Y")
        bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=res["verts"])
        bmesh.ops.translate(bm, vec=(a + b) / 2, verts=res["verts"])
    box(bm, (0, -0.05, 0.8), (0.1, 0.22, 0.05)); box(bm, (0, 0.5, 0.95), (0.5, 0.03, 0.03))
    box(bm, (0, 0.62, 0.78), (0.28, 0.22, 0.18))   # 前籃
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rz, 3, "Z"), verts=bm.verts[:])
    bmesh.ops.translate(bm, vec=Vector((x, y, 0.12)), verts=bm.verts[:])
    col = random.choice([hexc("#2f6d9e"), hexc("#b63c2f"), hexc("#e8e1d0"), hexc("#3d7d4b")])
    return bm_obj(f"bike{i}", bm, mat(f"bike{i}", col, rough=0.35, metal=0.5), origin=(x, y, 0.12))


def build_props():
    items = []
    k = 0
    for i, (s, y) in enumerate(((-1, 4.2), (1, 12.8), (-1, 21.0), (1, 30.5))):
        items.append(bicycle(s * (BX - 0.55), y, math.radians(random.uniform(-12, 12)), i))
    for i, (s, y) in enumerate(((1, 3.0), (1, 4.0))):   # 自動販賣機
        x = s * (BX - 0.45)
        bm = bmesh.new(); box(bm, (x, y, 0.95), (0.7, 0.92, 1.8))
        vm = bm_obj(f"vending{i}", bm, mat(f"vend{i}", hexc(["#e8e8e8", "#c8262c"][i]), rough=0.35), origin=(x, y, 0.12))
        bm = bmesh.new(); box(bm, (x - s * 0.36, y, 1.2), (0.03, 0.78, 1.1))
        vf = bm_obj(f"vendface{i}", bm, mat("vendglow", hexc("#dfe9ff"), rough=0.1, emis=hexc("#d8ecff"), ek=6.0), origin=(x, y, 0.12))
        items += [vm, vf]
        LAMPS.append(((x - s * 0.9, y, 1.2), hexc("#cfe4ff"), 70, "vend"))
    for i in range(12):   # 盆栽
        s = random.choice((-1, 1)); y = random.uniform(0, 38); x = s * (BX - 0.3)
        bm = bmesh.new(); cyl(bm, (x, y, 0.32), 0.2, 0.15, 0.4, seg=12)
        p1 = bm_obj(f"pot{i}", bm, mat("pot", hexc("#9c5a3c"), rough=0.8), origin=(x, y, 0.12))
        bm = bmesh.new()
        for j in range(3):
            ico(bm, (x + random.uniform(-0.12, 0.12), y + random.uniform(-0.12, 0.12), 0.65 + j * 0.12), random.uniform(0.16, 0.26), sub=1)
        p2 = bm_obj(f"bush{i}", bm, mat("leaf", [hexc("#3f7a3a"), hexc("#5b8f3e"), hexc("#2f5f35")], rough=0.8, tex="rand"),
                    smooth=True, origin=(x, y, 0.5))
        items += [p1, p2]
    for i in range(6):   # 木箱、垃圾袋、三角錐
        s = random.choice((-1, 1)); y = random.uniform(2, 36); x = s * (BX - 0.35)
        bm = bmesh.new()
        kind = i % 3
        if kind == 0:
            box(bm, (x, y, 0.37), (0.5, 0.5, 0.5)); box(bm, (x, y + 0.1, 0.87), (0.45, 0.45, 0.45), rz=0.3)
            o = bm_obj(f"crate{i}", bm, mat("crate", hexc("#a27a4e"), rough=0.8), origin=(x, y, 0.12))
        elif kind == 1:
            ico(bm, (x, y, 0.35), 0.32, sub=2, sz=(1, 0.9, 0.75)); ico(bm, (x, y + 0.45, 0.3), 0.26, sub=2, sz=(1, 1, 0.8))
            o = bm_obj(f"bag{i}", bm, mat("trashbag", hexc("#1b1d21"), rough=0.25), smooth=True, origin=(x, y, 0.12))
        else:
            cyl(bm, (x, y, 0.45), 0.18, 0.02, 0.62, seg=14); box(bm, (x, y, 0.15), (0.42, 0.42, 0.05))
            o = bm_obj(f"cone{i}", bm, mat("cone", hexc("#ff6a1f"), rough=0.5), origin=(x, y, 0.12))
        items.append(o)
    for i, (x, y, r) in enumerate(((0.6, 2.5, 0.9), (-1.2, 8.6, 1.1), (1.4, 16.0, 0.8), (-0.4, 22.5, 1.3), (0.9, 31.0, 1.0))):
        bm = bmesh.new()
        n = 18
        vs = [bm.verts.new((x + r * (1 + 0.25 * math.sin(3 * a + i)) * math.cos(a), y + r * 0.6 * (1 + 0.2 * math.cos(2 * a)) * math.sin(a), 0.004))
              for a in (2 * math.pi * j / n for j in range(n))]
        bm.faces.new(vs)
        o = bm_obj(f"puddle{i}", bm, mat("puddle", hexc("#2a3038"), rough=0.04, metal=0.0), origin=(x, y, 0.004))
        items.append(o)
    items.sort(key=lambda o: o.location.y)
    for i, o in enumerate(items):
        pop(o, window(T["props"], T["dusk"] - 25, i, len(items)), "grow" if o.name.startswith("puddle") else "drop")
    stat("props", len(items))


# ---------- 空中的灰塵光點（生命層） ----------
def build_motes():
    me = bpy.data.meshes.new("motes")
    pts = [(random.uniform(-3, 3), random.uniform(-1, 30), random.uniform(0.5, 6)) for _ in range(260)]
    me.from_pydata(pts, [], [])
    ob = bpy.data.objects.new("motes", me); C_WORLD.objects.link(ob)
    bm = bmesh.new(); ico(bm, (0, 0, 0), 0.012, sub=1)
    src_me = bpy.data.meshes.new("mote_src"); bm.to_mesh(src_me); bm.free()
    src_me.materials.append(mat("mote", hexc("#ffd8a0"), emis=hexc("#ffd8a0"), ek=12.0, rand_on=False))
    src = bpy.data.objects.new("mote_src", src_me); sc.collection.objects.link(src)
    src.hide_render = True; src.hide_viewport = True
    ng = bpy.data.node_groups.new("motes_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    st = N.new("GeometryNodeInputSceneTime")
    pos = N.new("GeometryNodeInputPosition")
    nz = N.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"; nz.inputs["Scale"].default_value = 0.35
    L.new(pos.outputs[0], nz.inputs["Vector"])
    ws = N.new("ShaderNodeMath"); ws.operation = "MULTIPLY"; ws.inputs[1].default_value = 0.08
    L.new(st.outputs["Seconds"], ws.inputs[0]); L.new(ws.outputs[0], nz.inputs["W"])
    sub = N.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"; sub.inputs[1].default_value = (0.5, 0.5, 0.5)
    L.new(nz.outputs["Color"], sub.inputs[0])
    scl = N.new("ShaderNodeVectorMath"); scl.operation = "SCALE"; scl.inputs["Scale"].default_value = 2.2
    L.new(sub.outputs[0], scl.inputs[0])
    setp = N.new("GeometryNodeSetPosition")
    L.new(gi.outputs[0], setp.inputs["Geometry"]); L.new(scl.outputs[0], setp.inputs["Offset"])
    oi = N.new("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = src
    inst = N.new("GeometryNodeInstanceOnPoints")
    L.new(setp.outputs[0], inst.inputs["Points"]); L.new(oi.outputs["Geometry"], inst.inputs["Instance"])
    L.new(inst.outputs[0], go.inputs[0])
    md = ob.modifiers.new("motes", "NODES"); md.node_group = ng
    ob.scale = (1, 1, 1)
    for f, v in ((1, 0), (T["life"] + 20, 0), (T["life"] + 21, 1)):
        ob.hide_render = (v == 0); ob.keyframe_insert("hide_render", frame=f)
        ob.hide_viewport = (v == 0); ob.keyframe_insert("hide_viewport", frame=f)


# ---------- 三花貓（AI 工作室訓練的 18519 v10） ----------
CAT = {}


def build_cat():
    path = os.path.expanduser(P.get("cat", ""))
    if not path or not os.path.exists(path):
        print("沒有貓模型，略過"); return
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.name.startswith("Icosphere") or (o.users_collection and o.users_collection[0].name == "glTF_not_exported"):
            bpy.data.objects.remove(o)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    holder = bpy.data.objects.new("cat_holder", None); sc.collection.objects.link(holder)
    for o in new:
        if o.parent is None:
            o.parent = holder
    A = bpy.data.actions.get("Walk")
    ad = arm.animation_data or arm.animation_data_create()
    for t in list(ad.nla_tracks):
        ad.nla_tracks.remove(t)
    ad.action = None
    # 量步幅：前左腳趾在一個循環裡前後移動的距離 = 每圈前進距離
    tmp = ad.nla_tracks.new(); strip = tmp.strips.new("Walk", 1, A)
    try:
        if getattr(A, "slots", None) and len(A.slots):
            strip.action_slot = A.slots[0]
    except (AttributeError, TypeError):
        pass
    f0, f1 = int(A.frame_range[0]), int(A.frame_range[1])
    ys = []
    pb = arm.pose.bones.get("Toe_Pointer_L_front")
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        ys.append((arm.matrix_world @ pb.head).y)
    stride = max(ys) - min(ys)
    cycle = f1 - f0
    speed = stride / cycle * P.get("stride_k", 1.0)        # 公尺／格（模型原尺寸）
    scale = P.get("cat_scale", 1.0)
    span = T["end"] - T["life"]
    strip.repeat = (T["end"] + 50) / cycle + 1
    strip.frame_start = 1
    # 貓沿著巷子朝鏡頭方向（-Y）走：模型頭朝 -Y
    y_start = P.get("cat_y0", 16.0)
    x_path = P.get("cat_x", 0.9)
    holder.scale = (scale, scale, scale)
    dist = speed * scale * span
    for f, y in ((T["life"], y_start), (T["end"], y_start - dist)):
        holder.location = (x_path, y, 0.0); holder.keyframe_insert("location", frame=f)
    for fc in _fcurves(holder):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    holder.hide_render = True; holder.keyframe_insert("hide_render", frame=T["life"] - 1)
    holder.hide_render = False; holder.keyframe_insert("hide_render", frame=T["life"])
    for o in new:
        o.hide_render = True; o.keyframe_insert("hide_render", frame=T["life"] - 1)
        o.hide_render = False; o.keyframe_insert("hide_render", frame=T["life"])
    CAT.update(holder=holder, y0=y_start, speed=speed * scale, x=x_path, stride=stride, cycle=cycle)
    print("CAT stride", round(stride, 3), "cycle", cycle, "m/frame", round(speed * scale, 4), "dist", round(dist, 2))


def _fcurves(ob):
    ad = ob.animation_data
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except AttributeError:
        return [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]


def cat_pos(f):
    if not CAT:
        return Vector((0.9, 10, 0))
    d = max(0, f - T["life"]) * CAT["speed"]
    return Vector((CAT["x"], CAT["y0"] - d, 0))


# ---------- 建場景 ----------
build_ground()
build_buildings()
build_poles()
build_lanterns()
build_props()
build_motes()
build_cat()

# ---------- 燈光 ----------
world = bpy.data.worlds.new("sky"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
mr = WN.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.0; mr.inputs["From Max"].default_value = 1.0
WL.new(sp.outputs["Z"], mr.inputs["Value"])
day = WN.new("ShaderNodeValToRGB"); e = day.color_ramp.elements
e[0].color = (*hexc("#cfe0ee"), 1); e[1].color = (*hexc("#4f86c6"), 1)
dusk = WN.new("ShaderNodeValToRGB"); e = dusk.color_ramp.elements
e[0].position, e[0].color = 0.0, (*hexc("#ff9a6a"), 1)
e[1].position, e[1].color = 1.0, (*hexc("#0e1033"), 1)
for p_, c_ in ((0.12, "#e8708a"), (0.3, "#7b4f9a"), (0.55, "#2b2a66")):
    el = e.new(p_); el.color = (*hexc(c_), 1)
WL.new(mr.outputs["Result"], day.inputs["Fac"]); WL.new(mr.outputs["Result"], dusk.inputs["Fac"])
mix = WN.new("ShaderNodeMix"); mix.data_type = "RGBA"
WL.new(day.outputs["Color"], mix.inputs["A"]); WL.new(dusk.outputs["Color"], mix.inputs["B"])
WL.new(mix.outputs["Result"], bg.inputs["Color"])
fac = mix.inputs["Factor"]
for f, v in ((1, 0.0), (T["dusk"], 0.0), (T["dusk"] + 120, 1.0)):
    fac.default_value = v; fac.keyframe_insert("default_value", frame=f)
for f, v in ((1, 0.8), (T["dusk"], 0.8), (T["dusk"] + 120, 0.55)):
    bg.inputs["Strength"].default_value = v; bg.inputs["Strength"].keyframe_insert("default_value", frame=f)

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.data.angle = math.radians(2)
for f, en, col, d in ((1, 3.2, (1, 0.97, 0.92), (0.35, 0.55, -0.75)), (T["dusk"], 3.2, (1, 0.97, 0.92), (0.35, 0.55, -0.75)),
                      (T["dusk"] + 110, 1.1, (1.0, 0.45, 0.25), (0.25, 0.95, -0.18)), (T["dusk"] + 190, 0.15, (0.6, 0.6, 1.0), (0.2, 0.9, -0.3))):
    sun.data.energy = en; sun.data.keyframe_insert("energy", frame=f)
    sun.data.color = col; sun.data.keyframe_insert("color", frame=f)
    sun.rotation_euler = Vector(d).to_track_quat("-Z", "Y").to_euler(); sun.keyframe_insert("rotation_euler", frame=f)
fill = bpy.data.objects.new("moon_fill", bpy.data.lights.new("moon_fill", "SUN")); sc.collection.objects.link(fill)
fill.data.color = (0.55, 0.62, 1.0); fill.rotation_euler = Vector((-0.4, 0.3, -1.0)).to_track_quat("-Z", "Y").to_euler()
for f, en in ((1, 0.0), (T["dusk"] + 80, 0.0), (T["dusk"] + 180, 0.4)):
    fill.data.energy = en; fill.data.keyframe_insert("energy", frame=f)

# 點光源：照入夜值的順序一盞一盞亮（跟發光材質大致同步）
random.seed(3)
for i, (p, col, en, kind) in enumerate(LAMPS):
    ld = bpy.data.lights.new(f"L_{kind}{i}", "POINT"); ld.color = col; ld.shadow_soft_size = 0.25
    try:
        ld.use_shadow = kind in ("street", "lantern")
    except Exception:
        pass
    lo = bpy.data.objects.new(f"L_{kind}{i}", ld); lo.location = p; sc.collection.objects.link(lo)
    on = T["dusk"] + 70 + int(random.random() * (T["life"] - T["dusk"] - 100))
    if kind == "street":
        on = T["dusk"] + 90 + i % 5 * 6
    ld.energy = 0.0; ld.keyframe_insert("energy", frame=on - 1)
    ld.energy = en * (1.25 if kind == "neon" else 1.0); ld.keyframe_insert("energy", frame=on + 4)
    if kind == "neon" and random.random() < 0.5:   # 招牌閃一下
        for df, v in ((40, 1), (42, 0.1), (44, 1), (46, 0.2), (49, 1)):
            ld.energy = en * v; ld.keyframe_insert("energy", frame=on + df)
stat("lights", len(LAMPS))

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = P.get("lens", 24)
cam.data.dof.use_dof = P.get("dof", True)
for f_, v_ in ((1, 64.0), (T["life"], 64.0), (T["life"] + 80, 2.8)):
    cam.data.dof.aperture_fstop = v_; cam.data.keyframe_insert("dof.aperture_fstop", frame=f_)
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
cam.data.dof.focus_object = tgt
sc.camera = cam
shots = [
    (1, (0.0, -3.0, 31.0), (0, 15, 0.0)),
    (T["detail"], (2.0, -9.0, 22.0), (0, 15, 1.0)),
    (T["mat"], (-1.6, -10.0, 12.5), (0, 14, 2.0)),
    (T["props"], (-1.2, -5.0, 8.0), (0, 12, 1.5)),
    (T["dusk"], (1.2, -4.0, 5.5), (0, 12, 3.0)),
    (T["life"] - 40, (1.6, -1.0, 3.2), (0.5, 13, 2.4)),
]
for f, loc, t in shots:
    cam.location = loc; cam.keyframe_insert("location", frame=f)
    tgt.location = t; tgt.keyframe_insert("location", frame=f)
# 生命層：鏡頭降到貓的高度，跟著貓（每 20 格打一個關鍵格）
for f in range(T["life"] + 20, T["end"] + 1, 20):
    c = cat_pos(f)
    k = min(1.0, (f - T["life"]) / (T["final"] - T["life"]))
    back = 2.6 - 1.2 * k
    cam.location = (c.x + 0.9 - 0.5 * k, c.y - back, 1.5 - 1.05 * k)
    cam.keyframe_insert("location", frame=f)
    tgt.location = (c.x, c.y + 0.4 - 0.2 * k, 0.75 - 0.5 * k)
    tgt.keyframe_insert("location", frame=f)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 24)), ("use_raytracing", P.get("raytrace", True)),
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
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.0), ("Strength", 0.45), ("Size", 0.65)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)

print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "cat": {k: v for k, v in CAT.items() if k != "holder"}},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "cat_street.blend"))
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
    for fr in P.get("preview_frames", [P.get("frame", 1000)]):
        sc.frame_set(fr)
        print("CAMDBG", fr, tuple(round(x, 2) for x in cam.matrix_world.translation), tuple(round(x, 2) for x in tgt.matrix_world.translation))
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
print("DONE")
