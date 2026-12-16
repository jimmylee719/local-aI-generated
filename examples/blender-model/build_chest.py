"""Blender 建模訓練 r1：寶箱，三種風格（只改風格這一件事）。
用法：Blender -b --factory-startup -noaudio -P build_chest.py -- <lowpoly|toon|textured> out.glb
慣例（跟 img2glb 一致）：匯出後 Y 朝上、正面 -Z、原點底部中心；蓋子是獨立物件，原點在後方鉸鍊，遊戲轉蓋子就能開箱。
"""
import math, sys, os
import bpy, bmesh
from mathutils import Vector

style, out = sys.argv[sys.argv.index("--") + 1:][:2]
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
sc = bpy.context.scene

W, D, H = 0.8, 0.5, 0.35          # 箱身 寬 深 高（公尺）；Blender 正面 +Y → glTF -Z
R = D / 2                          # 蓋子半圓半徑
LOW = style == "lowpoly"
SEG = 10 if LOW else 40            # 圓柱分段（半圓用一半）

def mat(name, color, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m

if LOW:
    WOOD = mat("wood", (0.30, 0.13, 0.045), 0.9)
    METAL = mat("metal", (0.90, 0.58, 0.10), 0.6)
    DARK = mat("dark", (0.08, 0.06, 0.05), 0.9)
else:
    WOOD = mat("wood", (0.34, 0.15, 0.05), 0.65)
    METAL = mat("metal", (1.0, 0.74, 0.30), 0.32, 1.0)
    DARK = mat("dark", (0.05, 0.04, 0.035), 0.7)

def box(sx, sy, sz, loc, m):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object; o.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(m); return o

def half_cyl(r, length, x, m, z0=H):
    """沿 X 軸的半圓柱（上半），底面在 z0。"""
    bpy.ops.mesh.primitive_cylinder_add(vertices=SEG, radius=r, depth=length, location=(x, 0, z0), rotation=(0, math.pi / 2, 0))
    o = bpy.context.object
    bpy.ops.object.transform_apply(rotation=True)
    bm = bmesh.new(); bm.from_mesh(o.data)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, 0), plane_no=(0, 0, -1), clear_outer=True)
    edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    bmesh.ops.edgeloop_fill(bm, edges=edges)
    bm.to_mesh(o.data); bm.free()
    o.data.materials.append(m); return o

# ---- 箱身 ----
base_parts = [box(W, D, H, (0, 0, H / 2), WOOD)]
for x in (-W * 0.3, W * 0.3):                                   # 兩條直向鐵條
    base_parts.append(box(0.07, D + 0.024, H + 0.004, (x, 0, H / 2 + 0.002), METAL))
base_parts.append(box(W + 0.032, D + 0.032, 0.045, (0, 0, H - 0.0225), METAL))   # 上緣鐵框
base_parts.append(box(W + 0.032, D + 0.032, 0.04, (0, 0, 0.02), METAL))          # 底緣鐵框
base_parts.append(box(0.13, 0.03, 0.15, (0, D / 2 + 0.02, H - 0.07), METAL))      # 鎖片
bpy.ops.mesh.primitive_cylinder_add(vertices=6 if LOW else 24, radius=0.018, depth=0.02, location=(0, D / 2 + 0.037, H - 0.06), rotation=(math.pi / 2, 0, 0))
kh = bpy.context.object; bpy.ops.object.transform_apply(rotation=True); kh.data.materials.append(DARK)
base_parts.append(kh)                                           # 鑰匙孔

# ---- 蓋子 ----
def half_ring(r_out, thick, length, x, m, z0=H):
    """沿 X 軸的半圓環鐵條（只有弧形帶子，沒有側面圓板）。"""
    me = bpy.data.meshes.new("ring"); bm = bmesh.new()
    n = SEG // 2
    rows = []
    for xx in (x - length / 2, x + length / 2):
        ring = []
        for r in (r_out, r_out - thick):
            ring.append([bm.verts.new((xx, math.cos(math.pi * i / n) * r, z0 + math.sin(math.pi * i / n) * r)) for i in range(n + 1)])
        rows.append(ring)
    (a_o, a_i), (b_o, b_i) = rows
    for i in range(n):
        bm.faces.new((a_o[i], b_o[i], b_o[i + 1], a_o[i + 1]))   # 外側
        bm.faces.new((a_i[i + 1], b_i[i + 1], b_i[i], a_i[i]))   # 內側
        bm.faces.new((a_o[i + 1], a_i[i + 1], a_i[i], a_o[i]))   # 左側邊
        bm.faces.new((b_o[i], b_i[i], b_i[i + 1], b_o[i + 1]))   # 右側邊
    for (o_, i_) in ((a_o, a_i), (b_o, b_i)):
        pass
    for j in (0, n):                                              # 兩端底面
        bm.faces.new((a_o[j], a_i[j], b_i[j], b_o[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("ring", me); sc.collection.objects.link(o)
    o.data.materials.append(m); return o

lid_parts = [half_cyl(R, W, 0, WOOD)]
for x in (-W * 0.3, W * 0.3):
    lid_parts.append(half_ring(R + 0.014, 0.03, 0.07, x, METAL))
lid_parts.append(half_ring(R + 0.014, 0.03, 0.035, -W / 2 + 0.0165, METAL))
lid_parts.append(half_ring(R + 0.014, 0.03, 0.035, W / 2 - 0.0165, METAL))

def join(parts, name):
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts: p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.object; o.name = name
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(o.data); bm.free()
    return o

base = join(base_parts, "chest_base")
lid = join(lid_parts, "chest_lid")
# 原點：箱身底部中心；蓋子在後方鉸鍊（y=-D/2, z=H）
bpy.context.scene.cursor.location = (0, 0, 0)
bpy.ops.object.select_all(action="DESELECT"); base.select_set(True); bpy.context.view_layer.objects.active = base
bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
bpy.context.scene.cursor.location = (0, -D / 2, H)
bpy.ops.object.select_all(action="DESELECT"); lid.select_set(True); bpy.context.view_layer.objects.active = lid
bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
lid.parent = base; lid.matrix_parent_inverse = base.matrix_world.inverted()

for o in (base, lid):
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    if LOW:
        bpy.ops.object.shade_flat()
    else:
        bpy.ops.object.shade_smooth()
        bv = o.modifiers.new("bevel", "BEVEL"); bv.width = 0.008; bv.segments = 3
        bv.limit_method = "ANGLE"; bv.harden_normals = True
        bpy.ops.object.modifier_apply(modifier="bevel")

# ---- textured：程序木紋＋金屬刮痕烘焙成一張貼圖（glTF 只帶圖片貼圖，程序節點要先烘）----
if style == "textured":
    sc.render.engine = "CYCLES"
    try:
        p = bpy.context.preferences.addons["cycles"].preferences
        p.compute_device_type = "METAL"; p.get_devices()
        for d in p.devices: d.use = d.type == "METAL"
        sc.cycles.device = "GPU"
    except Exception as e:
        print("GPU 失敗，用 CPU", e)
    sc.cycles.samples = 4

    def wood_nodes(m):
        nt = m.node_tree; N = nt.nodes; Lk = nt.links
        b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
        tc = N.new("ShaderNodeTexCoord")
        mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.5, 18, 18)
        Lk.new(tc.outputs["Object"], mp.inputs["Vector"])
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6; nz.inputs["Detail"].default_value = 8
        Lk.new(mp.outputs["Vector"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB")
        WOODS = {"light": ((0.32, 0.17, 0.07), (0.72, 0.46, 0.22)),   # 淺色橡木
                 "mid": ((0.13, 0.05, 0.015), (0.40, 0.19, 0.07)),   # r1 中間色
                 "dark": ((0.045, 0.018, 0.007), (0.19, 0.08, 0.028))}  # 深色胡桃木
        lo, hi = WOODS[os.environ.get("WOOD", "dark")]
        cr.color_ramp.elements[0].color = (*lo, 1); cr.color_ramp.elements[1].color = (*hi, 1)
        Lk.new(nz.outputs["Fac"], cr.inputs["Fac"])
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Z"; wv.wave_profile = "SAW"
        wv.inputs["Scale"].default_value = 4.2
        Lk.new(tc.outputs["Object"], wv.inputs["Vector"])
        sr = N.new("ShaderNodeValToRGB")                       # 木板接縫：鋸齒波最暗的一小段
        sr.color_ramp.elements[0].position = 0.0; sr.color_ramp.elements[0].color = (0, 0, 0, 1)
        sr.color_ramp.elements[1].position = 0.04; sr.color_ramp.elements[1].color = (1, 1, 1, 1)
        Lk.new(wv.outputs["Fac"], sr.inputs["Fac"])
        mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 1
        Lk.new(cr.outputs["Color"], mx.inputs[6]); Lk.new(sr.outputs["Color"], mx.inputs[7])
        Lk.new(mx.outputs[2], b.inputs["Base Color"])

    def metal_nodes(m):
        nt = m.node_tree; N = nt.nodes; Lk = nt.links
        b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
        tc = N.new("ShaderNodeTexCoord")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 40; nz.inputs["Detail"].default_value = 10
        Lk.new(tc.outputs["Object"], nz.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB")
        METALS = {"gold": ((0.45, 0.28, 0.06), (0.95, 0.66, 0.18), 0.32),     # 亮金色（r1–r2）
                  "iron": ((0.035, 0.035, 0.04), (0.16, 0.16, 0.17), 0.45),   # 黑鐵
                  "bronze": ((0.22, 0.10, 0.04), (0.62, 0.34, 0.14), 0.38)}  # 古銅
        mlo, mhi, mr = METALS[os.environ.get("METAL", "gold")]
        cr.color_ramp.elements[0].color = (*mlo, 1); cr.color_ramp.elements[1].color = (*mhi, 1)
        b.inputs["Roughness"].default_value = mr
        Lk.new(nz.outputs["Fac"], cr.inputs["Fac"])
        Lk.new(cr.outputs["Color"], b.inputs["Base Color"])

    wood_nodes(WOOD); metal_nodes(METAL)
    for o in (base, lid):
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        for i, m in enumerate(o.data.materials):                # 每個物件用自己的材質副本：共用材質會讓後烘的物件改掉前一個的貼圖接線
            o.data.materials[i] = m.copy()
        while o.data.uv_layers: o.data.uv_layers.remove(o.data.uv_layers[0])   # 合併後的舊 UV 會互相重疊，全部清掉重展
        o.data.uv_layers.new(name="UVMap")
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.01)
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.pack_islands(rotate=True, margin=0.008)
        bpy.ops.object.mode_set(mode="OBJECT")
        TEX = int(os.environ.get("TEX", "512"))
        img = bpy.data.images.new(o.name + "_basecolor", TEX, TEX)
        nodes = {}
        for m in o.data.materials:
            it = m.node_tree.nodes.new("ShaderNodeTexImage"); it.image = img
            m.node_tree.nodes.active = it; nodes[m.name] = it
        sc.render.bake.margin = max(2, TEX // 170)
        tmp = []
        for m in o.data.materials:
            nt = m.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
            out_n = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].links else None
            em = nt.nodes.new("ShaderNodeEmission")
            if src: nt.links.new(src, em.inputs["Color"])
            else: em.inputs["Color"].default_value = b.inputs["Base Color"].default_value
            old = out_n.inputs["Surface"].links[0].from_socket
            nt.links.new(em.outputs[0], out_n.inputs["Surface"]); tmp.append((nt, out_n, old, em))
            nt.nodes.active = nodes[m.name]
        bpy.ops.object.bake(type="EMIT")
        for nt, out_n, old, em in tmp:
            nt.links.new(old, out_n.inputs["Surface"]); nt.nodes.remove(em)
        img.filepath_raw = os.path.join(os.path.dirname(out), o.name + "_bake.png"); img.file_format = "PNG"; img.save(); img.pack()
        for m in o.data.materials:                              # 改接成貼圖，讓 glTF 帶得走
            b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            m.node_tree.links.new(nodes[m.name].outputs["Color"], b.inputs["Base Color"])
        # 每個物件一張圖：材質共用同一張貼圖
    # 匯出時同一張圖重複出現沒關係，glTF 只存一次

os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True, export_yup=True, use_selection=True)
tris = sum(len(p.vertices) - 2 for o in (base, lid) for p in o.data.polygons)
print(f"OK {style} tris={tris} size={os.path.getsize(out)//1024}KB -> {out}")
