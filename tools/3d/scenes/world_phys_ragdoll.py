"""碰撞測試假人 vs 長水泥樓梯：1 個 → 10 個 → 50 個＋巨型滾筒，三回合漸強布娃娃（頻道 A 物理模擬樣片 a2）。
全程式生成：寫實灰色攝影棚、三座同規格的長陡水泥樓梯（30 階、33°、防滑鼻條、兩側欄杆）、
黃黑相間的碰撞測試假人（11 段剛體：頭、胸、骨盆、上下臂×2、大小腿×2；黑黃四分圓標記貼紙）、
樓梯頂端的油壓推桿（動畫剛體 kinematic）負責「輕推」；Round 3 推的是一顆 1.5 m 的鋼滾筒。
關節：脖子／脊椎／肩／髖用 GENERIC（三軸角度限制），肘／膝用 GENERIC 只開一個軸（單向彎曲）；
身體角阻尼避免抖動；站著的假人一開始是休眠狀態（start deactivated），被碰到才醒。
渲染前一律從第 1 格依序 frame_set 把模擬算完（記憶體 point cache），同時記錄假人／滾筒位置，
再用「前後雙向平滑」算出跟拍鏡頭與撞擊震動，最後渲指定格。固定亂數種子，重跑結果相同。
Round 3 後段把 rigidbody_world.time_scale 平滑降到 SLOW 做慢動作（最後 48 格＝四肢甩動、空中翻滾）。
骨架沿用 world_phys_wrecking.py / world_cat_street.py。
用法：Blender -b --factory-startup -noaudio -P world_phys_ragdoll.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct raytrace resume save_blend lens fog slow
        timeline sim_to sim_only clay(灰模版) substeps iters
"""
import bpy, bmesh, math, random, json, sys, os, time
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
FPS = 24
sc.render.fps = FPS
END = 840
F0, F1 = P.get("frames", [1, END])
sc.frame_start, sc.frame_end = 1, END
STATS = {}

# 時間軸（格）
T = {"r1": 30, "p1": 60, "w1": 250, "r2": 265, "p2": 292, "w2": 480, "r3": 495, "p3": 648,
     "slow0": 688, "slow1": 704, "end": END}
T.update(P.get("timeline", {}))
SLOW = P.get("slow", 0.25)

# 樓梯尺寸
N_ST, RISE, RUN, W, LAND = 30, 0.18, 0.28, 4.0, 3.0
EDGE_Y = (N_ST - 1) * RUN          # 頂端平台的前緣（第 30 階和平台同高）
TOPZ = N_ST * RISE
BACK_Y = N_ST * RUN + LAND
SX = [-14.0, 0.0, 14.0]
SLOPE = math.atan2(RISE, RUN)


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
C_RB = coll("bodies")
C_COL = coll("colliders")


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def lerp(a, b, t):
    return a + (b - a) * t


def nose_z(y):   # 踏階鼻緣連線的高度
    return min(TOPZ, RISE + max(0.0, y) * RISE / RUN)


# ---------- 材質 ----------
M = {}


def noise_range(N, L, scale, lo, hi, detail=4, coord=None):
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
    if coord is not None:
        L.new(coord, nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = lo; mr.inputs["To Max"].default_value = hi
    L.new(nz.outputs["Fac"], mr.inputs["Value"])
    return nz, mr


def ramp(N, stops):
    cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    while len(e) < len(stops):
        e.new(0.5)
    for el, (pos, col) in zip(e, stops):
        el.position = pos; el.color = (*col, 1) if len(col) == 3 else col
    return cr


def mat(name, col, rough=0.5, metal=0.0, kind=None):
    if P.get("clay") and name != "_clay":   # 灰模版：所有材質換成同一種灰黏土（燈光、幾何、模擬不變）
        return mat("_clay", (0.5, 0.5, 0.5), rough=0.8)
    if name in M:
        return M[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N, L = nt.nodes, nt.links
    b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Base Color"].default_value = (*col, 1)
    tc = N.new("ShaderNodeTexCoord")
    if kind == "concrete":   # 清水模：大塊色差＋細斑點＋小孔洞，粗糙度變化
        nz, _ = noise_range(N, L, 0.9, 0, 1, detail=6, coord=tc.outputs["Object"])
        cr = ramp(N, [(0.3, tuple(c * 0.78 for c in col)), (0.7, tuple(min(1, c * 1.08) for c in col))])
        L.new(nz.outputs["Fac"], cr.inputs["Fac"])
        vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 38; L.new(tc.outputs["Object"], vo.inputs["Vector"])
        pit = ramp(N, [(0.0, (0.35, 0.35, 0.35)), (0.06, (1, 1, 1))])
        L.new(vo.outputs["Distance"], pit.inputs["Fac"])
        mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 0.55
        L.new(cr.outputs["Color"], mix.inputs[6]); L.new(pit.outputs["Color"], mix.inputs[7])
        nz4 = N.new("ShaderNodeTexNoise"); nz4.inputs["Scale"].default_value = 140; L.new(tc.outputs["Object"], nz4.inputs["Vector"])
        spk = ramp(N, [(0.35, (0.82, 0.82, 0.82)), (0.65, (1, 1, 1))]); L.new(nz4.outputs["Fac"], spk.inputs["Fac"])
        mix2 = N.new("ShaderNodeMix"); mix2.data_type = "RGBA"; mix2.blend_type = "MULTIPLY"; mix2.inputs["Factor"].default_value = 0.6
        L.new(mix.outputs[2], mix2.inputs[6]); L.new(spk.outputs["Color"], mix2.inputs[7])
        L.new(mix2.outputs[2], b.inputs["Base Color"])
        _, mr2 = noise_range(N, L, 2.2, rough - 0.12, rough + 0.1, detail=5, coord=tc.outputs["Object"])
        L.new(mr2.outputs["Result"], b.inputs["Roughness"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.25; bump.inputs["Distance"].default_value = 0.004
        L.new(vo.outputs["Distance"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    elif kind == "dummy":    # 假人塑膠皮：物件顏色＋磨損髒污＋粗糙度變化
        oi = N.new("ShaderNodeObjectInfo")
        nz, _ = noise_range(N, L, 7.0, 0, 1, detail=6, coord=tc.outputs["Object"])
        dirt = ramp(N, [(0.58, (1, 1, 1)), (0.75, (0.55, 0.52, 0.48))])
        L.new(nz.outputs["Fac"], dirt.inputs["Fac"])
        mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 1.0
        L.new(oi.outputs["Color"], mix.inputs[6]); L.new(dirt.outputs["Color"], mix.inputs[7])
        L.new(mix.outputs[2], b.inputs["Base Color"])
        _, mr = noise_range(N, L, 5.0, 0.32, 0.55, coord=tc.outputs["Object"])
        L.new(mr.outputs["Result"], b.inputs["Roughness"])
        nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 160; L.new(tc.outputs["Object"], nz2.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05; bump.inputs["Distance"].default_value = 0.001
        L.new(nz2.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
        try:
            b.inputs["Coat Weight"].default_value = 0.12; b.inputs["Coat Roughness"].default_value = 0.2
        except Exception:
            pass
    elif kind == "marker":   # 四分圓標記：UV 象限黑黃交錯＋黑框
        uv = N.new("ShaderNodeUVMap")
        sp = N.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs["UV"], sp.inputs[0])
        mu = N.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; L.new(sp.outputs["X"], mu.inputs[0]); L.new(sp.outputs["Y"], mu.inputs[1])
        gt = N.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.0; L.new(mu.outputs[0], gt.inputs[0])
        ln = N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L.new(uv.outputs["UV"], ln.inputs[0])
        ring = N.new("ShaderNodeMath"); ring.operation = "GREATER_THAN"; ring.inputs[1].default_value = 0.86; L.new(ln.outputs["Value"], ring.inputs[0])
        mx = N.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; L.new(gt.outputs[0], mx.inputs[0]); L.new(ring.outputs[0], mx.inputs[1])
        cr = ramp(N, [(0.5, hexc("#e8b80c")), (0.51, hexc("#0c0c0d"))])
        L.new(mx.outputs[0], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
    elif kind == "hazard":   # 黃黑斜紋
        mp = N.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, 0.785)
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        wv = N.new("ShaderNodeTexWave"); wv.inputs["Scale"].default_value = 2.2; wv.wave_profile = "SAW"
        L.new(mp.outputs["Vector"], wv.inputs["Vector"])
        cr = ramp(N, [(0.5, hexc("#e2b007")), (0.51, hexc("#111111"))])
        L.new(wv.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
        _, mr = noise_range(N, L, 6.0, 0.35, 0.6, coord=tc.outputs["Object"])
        L.new(mr.outputs["Result"], b.inputs["Roughness"])
    elif kind in ("steel", "paint"):   # 刮痕金屬／烤漆：拉長噪點驅動粗糙度
        mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 24.0, 1.0)
        mp.inputs["Rotation"].default_value = (0.3, 0.5, 0.9)
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        sc_ = N.new("ShaderNodeTexNoise"); sc_.inputs["Scale"].default_value = 9; sc_.inputs["Detail"].default_value = 8
        L.new(mp.outputs["Vector"], sc_.inputs["Vector"])
        cr = ramp(N, [(0.45, (rough * 0.6,) * 3), (0.62, (rough * 1.5,) * 3)])
        L.new(sc_.outputs["Fac"], cr.inputs["Fac"])
        L.new(cr.outputs["Color"], b.inputs["Roughness"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.06
        L.new(sc_.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    elif kind == "floor":
        nz, _ = noise_range(N, L, 0.25, 0, 1, detail=5, coord=tc.outputs["Object"])
        cr = ramp(N, [(0.3, tuple(c * 0.86 for c in col)), (0.72, col)])
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
        _, mr2 = noise_range(N, L, 1.6, rough - 0.15, rough + 0.12, detail=6, coord=tc.outputs["Object"])
        L.new(mr2.outputs["Result"], b.inputs["Roughness"])
        nz3 = N.new("ShaderNodeTexNoise"); nz3.inputs["Scale"].default_value = 40; L.new(tc.outputs["Object"], nz3.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05
        L.new(nz3.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    elif kind == "cyc":      # 攝影棚背板：均勻打亮的淺灰（模擬打在背板上的大柔光）
        nz, _ = noise_range(N, L, 0.15, 0, 1, detail=3, coord=tc.outputs["Object"])
        cr = ramp(N, [(0.3, tuple(c * 0.9 for c in col)), (0.7, col)])
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
        try:
            L.new(cr.outputs["Color"], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = P.get("cyc_emit", 0.55)
        except Exception as ex:
            print("cyc emission", ex)
    elif kind == "rubber":   # 防滑條：橫向溝紋
        wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Y"; wv.inputs["Scale"].default_value = 60
        L.new(tc.outputs["Object"], wv.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.4
        L.new(wv.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    M[name] = m
    return m


# ---------- 幾何小工具 ----------
def mesh_obj(name, bm, mats, smooth_sh=False, coll_=None, parent=None, data_only=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    for m_ in mats:
        me.materials.append(m_)
    if smooth_sh:
        for p in me.polygons:
            p.use_smooth = True
        try:
            me.set_sharp_from_angle(angle=math.radians(40))
        except Exception:
            pass
    if data_only:
        return me
    ob = bpy.data.objects.new(name, me)
    (coll_ or C_WORLD).objects.link(ob)
    if parent is not None:
        ob.parent = parent
    stat("objects"); stat("faces", len(me.polygons))
    return ob


def setmat(geom_faces, idx):
    for f in geom_faces:
        f.material_index = idx


def box(bm, c, s, bevel=0.0, seg=2, mi=0):
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r["verts"]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    if bevel > 0:
        es = list({e for v in vs for e in v.link_edges})
        res = bmesh.ops.bevel(bm, geom=es, offset=bevel, segments=seg, affect="EDGES", profile=0.5)
        vs = list({v for v in vs if v.is_valid} | set(res.get("verts", [])))
    fs = list({f for v in vs if v.is_valid for f in v.link_faces})
    setmat(fs, mi)
    return vs


def cyl(bm, c, r1, r2, h, seg=16, mi=0, rot=None):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    vs = res["verts"]
    if rot is not None:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=rot, verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    setmat(list({f for v in vs for f in v.link_faces}), mi)
    return vs


def sphere(bm, c, r, u=24, v=12, mi=0, scale=None):
    res = bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=r)
    vs = res["verts"]
    if scale is not None:
        bmesh.ops.scale(bm, vec=Vector(scale), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    setmat(list({f for v_ in vs for f in v_.link_faces}), mi)
    return vs


def capsule(bm, c, r, length, seg=16, mi=0):
    """沿 Z 的膠囊（總長 length）：圓柱＋兩端半球。"""
    h = max(0.001, length - 2 * r)
    vs = []
    rings = 5
    rows = []
    for k in range(-rings, rings + 1):   # 下半球 → 上半球
        if k <= 0:
            a = (k / rings) * (math.pi / 2)
            z = -h / 2 + r * math.sin(a)
        else:
            a = (k / rings) * (math.pi / 2)
            z = h / 2 + r * math.sin(a)
        rr = r * math.cos(a)
        if k == 0:   # 加一圈到圓柱頂
            rows.append([(rr * math.cos(2 * math.pi * i / seg), rr * math.sin(2 * math.pi * i / seg), -h / 2) for i in range(seg)])
            rows.append([(rr * math.cos(2 * math.pi * i / seg), rr * math.sin(2 * math.pi * i / seg), h / 2) for i in range(seg)])
        else:
            rows.append([(max(rr, 1e-4) * math.cos(2 * math.pi * i / seg), max(rr, 1e-4) * math.sin(2 * math.pi * i / seg), z) for i in range(seg)])
    V = [[bm.verts.new(Vector(p) + Vector(c)) for p in row] for row in rows]
    for j in range(len(V) - 1):
        for i in range(seg):
            f = bm.faces.new((V[j][i], V[j][(i + 1) % seg], V[j + 1][(i + 1) % seg], V[j + 1][i]))
            f.material_index = mi
    bot = bm.faces.new(list(reversed(V[0]))); bot.material_index = mi
    top = bm.faces.new(V[-1]); top.material_index = mi
    bmesh.ops.remove_doubles(bm, verts=[v for row in V for v in row], dist=1e-5)
    return


def disc(bm, uvl, c, normal, r, mi, seg=24, wrap=None):
    """標記貼紙：圓片（中心 c，法線 normal），UV 以中心為原點 -1..1。
    wrap=("cyl", R)：貼在沿 Z 的圓柱面（半徑 R＋3 mm）；("sph", 中心, R)：貼在球面。"""
    n = Vector(normal).normalized()
    t = n.orthogonal().normalized()
    u_ = n.cross(t)
    rings = [0.0, 0.34, 0.68, 1.0]
    V = []
    for rf in rings:
        row = []
        for i in range(1 if rf == 0 else seg):
            a = 2 * math.pi * i / seg
            q = Vector(c) + r * rf * (math.cos(a) * t + math.sin(a) * u_)
            if wrap and wrap[0] == "cyl":
                xy = Vector((q.x, q.y))
                xy = xy.normalized() * (wrap[1] + 0.003)
                q = Vector((xy.x, xy.y, q.z))
            elif wrap and wrap[0] == "sph":
                ctr = Vector(wrap[1])
                q = ctr + (q - ctr).normalized() * (wrap[2] + 0.003)
            row.append((bm.verts.new(q), (rf * math.cos(a), rf * math.sin(a))))
        V.append(row)

    def face(vs):
        f = bm.faces.new([v for v, _ in vs])
        f.material_index = mi
        for lp, (_, uv) in zip(f.loops, vs):
            lp[uvl].uv = uv
    for i in range(seg):
        face([V[0][0], V[1][i], V[1][(i + 1) % seg]])
    for k in range(1, len(rings) - 1):
        for i in range(seg):
            face([V[k][i], V[k + 1][i], V[k + 1][(i + 1) % seg], V[k][(i + 1) % seg]])


# ---------- 攝影棚＋樓梯 ----------
def build_studio():
    flm = mat("floor", hexc("#8d8f93"), rough=0.6, kind="floor")
    bm = bmesh.new(); box(bm, (0, 0, 0), (300, 90, 1.0))   # 剛體 BOX 以原點為中心 → 物件原點放在盒子中心
    fl = mesh_obj("floor", bm, [flm]); fl.location = (0, 0, -0.5)
    bm = bmesh.new()
    R_, y0, n = 9.0, 24.0, 20
    prof = [(y0 - 0.5, 0.002)]
    for i in range(n + 1):
        a = (math.pi / 2) * i / n
        prof.append((y0 + R_ * math.sin(a), 0.002 + R_ * (1 - math.cos(a))))
    prof.append((y0 + R_, 90.0))
    rows = [[bm.verts.new((x, y, z)) for (y, z) in prof] for x in (-150.0, 150.0)]
    for i in range(len(prof) - 1):
        bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
    cym = mat("cyc", hexc("#b9bbbe"), rough=0.7, kind="cyc")
    mesh_obj("cyc", bm, [cym], smooth_sh=True)
    return fl


COLLIDERS = []


def collider(name, c, s, rot=None):
    bm = bmesh.new(); box(bm, (0, 0, 0), s)
    ob = mesh_obj(name, bm, [mat("floor", (0.5, 0.5, 0.5))], coll_=C_COL)
    ob.location = c
    if rot is not None:
        ob.rotation_euler = rot
    ob.hide_render = True
    COLLIDERS.append(ob)
    return ob


def build_stair(si, x0):
    conc = mat("concrete", hexc("#a9a7a2"), rough=0.82, kind="concrete")
    # 視覺：整座樓梯一個實心體（側面是一整片，不會有重疊共面），鼻緣倒角
    prof = [(0.0, -0.05)]
    for i in range(1, N_ST + 1):
        y = (i - 1) * RUN
        prof.append((y, i * RISE))
        if i < N_ST:
            prof.append((i * RUN, i * RISE))
    prof += [(BACK_Y, TOPZ), (BACK_Y, -0.05)]
    bm = bmesh.new()
    L_ = [bm.verts.new((x0 - W / 2, y, z)) for (y, z) in prof]
    R_ = [bm.verts.new((x0 + W / 2, y, z)) for (y, z) in prof]
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((L_[i], L_[j], R_[j], R_[i]))
    bm.faces.new(list(reversed(L_))); bm.faces.new(R_)
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    es = [e for e in bm.edges if e.calc_face_angle(0) > 0.3]
    bmesh.ops.bevel(bm, geom=es, offset=0.012, segments=2, affect="EDGES", profile=0.5, clamp_overlap=True)
    st = mesh_obj(f"stair{si}", bm, [conc])
    # 防滑鼻條（6 mm 高，底面埋進混凝土，不和踏面共面）
    rub = mat("rubber", hexc("#2a2b2d"), rough=0.7, kind="rubber")
    alu = mat("alu", hexc("#9a9ca0"), rough=0.35, metal=1.0, kind="steel")
    bm = bmesh.new()
    for i in range(1, N_ST + 1):
        y = (i - 1) * RUN
        box(bm, (x0, y + 0.05, i * RISE + 0.001), (W - 0.3, 0.05, 0.01), mi=0)
        box(bm, (x0, y + 0.012, i * RISE - 0.006), (W - 0.3, 0.03, 0.028), mi=1)
    mesh_obj(f"nosing{si}", bm, [rub, alu])
    # 碰撞：每階一個 BOX（原點在中心）＋平台
    for i in range(1, N_ST):
        h = i * RISE + 0.05
        collider(f"st{si}_{i}", (x0, (i - 0.5) * RUN, h / 2 - 0.05), (W, RUN, h))
    h = TOPZ + 0.05
    collider(f"land{si}", (x0, (EDGE_Y + BACK_Y) / 2, h / 2 - 0.05), (W, BACK_Y - EDGE_Y, h))
    # 欄杆（側掛在樓梯側面）＋看不見的碰撞板（範圍＝欄杆，避免假人飛出畫面）
    paint = mat("rail", hexc("#b8babd"), rough=0.4, metal=0.6, kind="paint")
    bm = bmesh.new()
    L_s = math.hypot(EDGE_Y + 0.3, nose_z(EDGE_Y) - nose_z(0) + 0.3 * RISE / RUN)
    for sgn in (-1, 1):
        xr = x0 + sgn * (W / 2 + 0.06)
        ys = [(k - 0.5) * RUN for k in range(2, N_ST, 4)] + [EDGE_Y + 1.0, EDGE_Y + 2.0, BACK_Y - 0.15]
        for y in ys:
            zt = nose_z(y) + 1.0
            zb = (math.floor(y / RUN) + 1) * RISE - 0.25 if y < EDGE_Y else TOPZ - 0.25
            cyl(bm, (xr, y, (zt + zb) / 2), 0.022, 0.022, zt - zb, seg=12)
            box(bm, (xr - sgn * 0.035, y, zb + 0.08), (0.03, 0.12, 0.16), bevel=0.006, seg=1)   # 側掛底座
        for hh in (1.0, 0.55, 0.12):
            y0_, y1_ = -0.15, EDGE_Y
            z0_, z1_ = nose_z(y0_) - 0.15 * RISE / RUN + hh, nose_z(y1_) + hh
            ln = math.hypot(y1_ - y0_, z1_ - z0_)
            cyl(bm, (xr, (y0_ + y1_) / 2, (z0_ + z1_) / 2), 0.025 if hh == 1.0 else 0.016, 0.025 if hh == 1.0 else 0.016, ln, seg=14,
                rot=Matrix.Rotation(-(math.pi / 2 - SLOPE), 3, "X"))
            cyl(bm, (xr, (EDGE_Y + BACK_Y) / 2, TOPZ + hh), 0.025 if hh == 1.0 else 0.016, 0.025 if hh == 1.0 else 0.016,
                BACK_Y - EDGE_Y, seg=14, rot=Matrix.Rotation(math.pi / 2, 3, "X"))
        cx = x0 + sgn * (W / 2 + 0.1)
        yc = (EDGE_Y - 0.4) / 2
        collider(f"rail{si}_{sgn}", (cx, yc, nose_z(yc) + 0.35), (0.2, math.hypot(EDGE_Y + 0.4, (EDGE_Y + 0.4) * RISE / RUN), 1.5),
                 rot=(SLOPE, 0, 0))
        collider(f"railL{si}_{sgn}", (cx, (EDGE_Y + BACK_Y) / 2, TOPZ + 0.45), (0.2, BACK_Y - EDGE_Y + 0.4, 1.3))
    mesh_obj(f"rails{si}", bm, [paint], smooth_sh=True)
    collider(f"back{si}", (x0, BACK_Y + 0.1, TOPZ + 1.0), (W + 0.4, 0.2, 2.0))
    return st


# ---------- 碰撞測試假人 ----------
YEL = mat("dummy", (1, 1, 1), kind="dummy")
BLK = mat("dummy_black", hexc("#18181a"), rough=0.5)
JNT = mat("joint", hexc("#4a4c50"), rough=0.35, metal=0.8, kind="steel")
MRK = mat("marker", (1, 1, 1), rough=0.35, kind="marker")
DMATS = [YEL, BLK, JNT, MRK]
YI, BI, JI, MI = 0, 1, 2, 3

# 站姿（假人座標：原點＝兩腳中間地面，面向 -Y，Z 向上）
HIP_Z, KNEE_Z, SH_Z, SH_X, HIP_X = 0.885, 0.445, 1.455, 0.235, 0.10
ABD = math.radians(10)
UA_L, FA_L, TH_L, SH_L = 0.30, 0.34, 0.42, 0.43


PMOFF = {}


def part_meshes():
    """每種部位一份網格（共用）；L/R 各一份（標記貼在外側）。肢體沿自身 Z（+Z 指向近端關節），原點在中心。"""
    out = {}

    def mk(name, fn):
        bm = bmesh.new()
        uvl = bm.loops.layers.uv.new("UVMap")
        fn(bm, uvl)
        lo = Vector((min(v.co[i] for v in bm.verts) for i in range(3)))
        hi = Vector((max(v.co[i] for v in bm.verts) for i in range(3)))
        ctr = (lo + hi) / 2   # 剛體形狀以物件原點為中心 → 網格要以外框中心為原點
        bmesh.ops.translate(bm, vec=-ctr, verts=bm.verts[:])
        PMOFF[name] = ctr
        out[name] = mesh_obj("me_" + name, bm, DMATS, smooth_sh=True, data_only=True)

    def head(bm, uvl):
        sphere(bm, (0, 0, 0.0475), 0.115, u=28, v=14, mi=YI, scale=(1.0, 1.06, 1.08))
        cyl(bm, (0, 0, -0.07), 0.045, 0.05, 0.1, seg=16, mi=JI)    # 脖子
        for s in (-1, 1):
            disc(bm, uvl, (s * 0.1185, 0, 0.0475), (s, 0, 0), 0.045, MI, wrap=("sph", (0, 0, 0.0475), 0.115))
        box(bm, (0, -0.105, 0.01), (0.09, 0.03, 0.04), bevel=0.01, seg=2, mi=BI)   # 下巴／面罩
    mk("head", head)

    def chest(bm, uvl):
        box(bm, (0, 0, 0), (0.40, 0.24, 0.40), bevel=0.06, seg=3, mi=YI)
        box(bm, (0, 0, -0.17), (0.36, 0.22, 0.06), bevel=0.02, seg=2, mi=BI)     # 腰部黑色護圈
        disc(bm, uvl, (0, -0.1235, 0.06), (0, -1, 0), 0.065, MI)
        disc(bm, uvl, (0, 0.1235, 0.06), (0, 1, 0), 0.065, MI)
        box(bm, (0, -0.118, -0.08), (0.22, 0.012, 0.04), bevel=0.004, seg=1, mi=BI)   # 胸前編號牌
    mk("chest", chest)

    def pelvis(bm, uvl):
        box(bm, (0, 0, 0), (0.32, 0.21, 0.17), bevel=0.045, seg=3, mi=BI)
        for s in (-1, 1):
            disc(bm, uvl, (s * 0.1635, 0, 0.0), (s, 0, 0), 0.042, MI)
    mk("pelvis", pelvis)

    for s, sd in ((-1, "R"), (1, "L")):
        def uarm(bm, uvl, s=s):
            capsule(bm, (0, 0, 0), 0.055, UA_L, mi=YI)
            sphere(bm, (0, 0, UA_L / 2 - 0.01), 0.06, u=16, v=8, mi=JI)          # 肩關節蓋
            disc(bm, uvl, (s * 0.058, 0, -0.02), (s, 0, 0), 0.04, MI, wrap=("cyl", 0.055))
        mk("uarm" + sd, uarm)

        def farm(bm, uvl, s=s):
            capsule(bm, (0, 0, 0.03), 0.048, FA_L - 0.06, mi=YI)
            sphere(bm, (0, 0, FA_L / 2 - 0.01), 0.052, u=16, v=8, mi=JI)         # 手肘
            sphere(bm, (0, 0, -FA_L / 2 + 0.05), 0.05, u=16, v=8, mi=BI, scale=(0.85, 1.0, 1.05))   # 黑色手套
        mk("farm" + sd, farm)

        def thigh(bm, uvl, s=s):
            capsule(bm, (0, 0, 0), 0.075, TH_L, mi=YI)
            sphere(bm, (0, 0, TH_L / 2 - 0.02), 0.078, u=16, v=8, mi=JI)
            disc(bm, uvl, (s * 0.0785, 0, -0.02), (s, 0, 0), 0.055, MI, wrap=("cyl", 0.075))
        mk("thigh" + sd, thigh)

        def shin(bm, uvl, s=s):
            capsule(bm, (0, 0, 0.04), 0.063, SH_L - 0.08, mi=YI)
            sphere(bm, (0, 0, SH_L / 2 - 0.01), 0.068, u=16, v=8, mi=JI)          # 膝蓋
            box(bm, (0, -0.045, -SH_L / 2 + 0.035), (0.115, 0.22, 0.10), bevel=0.035, seg=3, mi=BI)   # 黑靴
        mk("shin" + sd, shin)
    return out


PM = part_meshes()
MASS = {"head": 4.5, "chest": 16, "pelvis": 10, "uarm": 2.5, "farm": 1.8, "thigh": 8, "shin": 4.2}
SHAPE = {"head": "CAPSULE", "chest": "BOX", "pelvis": "BOX", "uarm": "CAPSULE", "farm": "CAPSULE",
         "thigh": "CAPSULE", "shin": "CONVEX_HULL"}
D = math.radians
DUMMIES = []        # 每個：dict(parts=..., group=...)
JOINTS = []         # (empty, obj1, obj2, limits)
YELLOWS = [hexc(h) for h in ("#f2c40f", "#f0bd0a", "#f5cb1c", "#e9b80c", "#f4c612")]


def part_layout():
    """回傳 {部位: (中心, 旋轉 Euler)}，假人座標。"""
    lay = {"pelvis": (Vector((0, 0, 0.97)), Euler((0, 0, 0))),
           "chest": (Vector((0, 0, 1.285)), Euler((0, 0, 0))),
           "head": (Vector((0, 0, 1.62)), Euler((0, 0, 0)))}
    for s, sd in ((-1, "R"), (1, "L")):
        d = Vector((s * math.sin(ABD), 0, -math.cos(ABD)))
        sh = Vector((s * SH_X, 0, SH_Z))
        rot = Euler((0, -s * ABD, 0))
        lay["uarm" + sd] = (sh + d * (0.015 + UA_L / 2), rot)
        el = sh + d * (0.015 + UA_L + 0.01)
        lay["farm" + sd] = (el + d * (0.005 + FA_L / 2), rot)
        lay["thigh" + sd] = (Vector((s * HIP_X, 0, HIP_Z - 0.008 - TH_L / 2)), Euler((0, 0, 0)))
        lay["shin" + sd] = (Vector((s * HIP_X, 0, KNEE_Z - 0.005 - SH_L / 2 + 0.01)), Euler((0, 0, 0)))
        lay["_sh" + sd] = sh
        lay["_el" + sd] = el
        lay["_hip" + sd] = Vector((s * HIP_X, 0, HIP_Z))
        lay["_knee" + sd] = Vector((s * HIP_X, 0, KNEE_Z))
    lay["_neck"] = Vector((0, 0, 1.505))
    lay["_spine"] = Vector((0, 0, 1.075))
    return lay


LAY = part_layout()


def build_dummy(pos, yaw, group, rnd):
    Mw = Matrix.Translation(Vector(pos)) @ Matrix.Rotation(yaw, 4, "Z")
    col = (*rnd.choice(YELLOWS), 1)
    di = len(DUMMIES)
    parts = {}
    for nm in ("pelvis", "chest", "head", "uarmL", "uarmR", "farmL", "farmR", "thighL", "thighR", "shinL", "shinR"):
        c, e = LAY[nm]
        ob = bpy.data.objects.new(f"d{di}_{nm}", PM[nm])
        ob.matrix_world = Mw @ Matrix.Translation(c) @ e.to_matrix().to_4x4() @ Matrix.Translation(PMOFF[nm])
        ob.color = col
        C_RB.objects.link(ob)
        stat("faces", len(PM[nm].polygons)); stat("objects")
        parts[nm] = ob
    jl = [("_neck", "chest", "head", dict(x=(-40, 30), y=(-25, 25), z=(-50, 50))),
          ("_spine", "pelvis", "chest", dict(x=(-35, 20), y=(-15, 15), z=(-25, 25)))]
    for s, sd in ((-1, "R"), (1, "L")):
        # 角度慣例：obj2 相對 obj1 的 XYZ Euler；手臂往外張＝(s>0 時 Y 負)；往前彎＝X 負；膝往後彎＝X 正
        jl.append(("_sh" + sd, "chest", "uarm" + sd, dict(x=(-120, 50), y=((-75, 6) if s > 0 else (-6, 75)), z=(-45, 45))))
        jl.append(("_el" + sd, "uarm" + sd, "farm" + sd, dict(x=(-140, 2), y=(0, 0), z=(-8, 8))))
        jl.append(("_hip" + sd, "pelvis", "thigh" + sd, dict(x=(-100, 25), y=((-45, 4) if s > 0 else (-4, 45)), z=(-25, 25))))
        jl.append(("_knee" + sd, "thigh" + sd, "shin" + sd, dict(x=(-2, 140), y=(0, 0), z=(-4, 4))))
    for (pk, a, b, lim) in jl:
        em = bpy.data.objects.new(f"j{di}{pk}", None)
        em.matrix_world = Mw @ Matrix.Translation(LAY[pk])
        sc.collection.objects.link(em)
        JOINTS.append((em, parts[a], parts[b], lim))
    DUMMIES.append(dict(parts=parts, group=group, pos=Vector(pos)))
    return parts


# ---------- 推桿（油壓缸＋黃黑斜紋推板，kinematic） ----------
RAMS = []


def build_ram(ri, x0, width, z, y_front0, keys, ph=0.5):
    steel = mat("steel", hexc("#5d6066"), rough=0.4, metal=1.0, kind="steel")
    chrome = mat("chrome", hexc("#d9dbde"), rough=0.08, metal=1.0)
    haz = mat("hazard", (1, 1, 1), kind="hazard")
    pad = mat("pad", hexc("#1d1d1f"), rough=0.75)
    th = 0.1
    bm = bmesh.new()
    box(bm, (0, 0.01, 0), (width, th - 0.02, ph), bevel=0.012, seg=2, mi=0)
    box(bm, (0, -th / 2 + 0.012, 0), (width - 0.04, 0.03, ph - 0.04), bevel=0.01, seg=2, mi=1)   # 黑色緩衝墊
    plate = mesh_obj(f"ram{ri}", bm, [haz, pad])
    plate.location = (x0, y_front0 + th / 2, z)
    C_WORLD.objects.unlink(plate); C_RB.objects.link(plate)
    # 活塞桿（子物件，跟著推板）＋缸體（固定）
    rod_len = 2.2
    bm = bmesh.new()
    for dx in ([0.0] if width < 1 else [-width * 0.3, width * 0.3]):
        cyl(bm, (dx, th / 2 + rod_len / 2, 0), 0.035, 0.035, rod_len, seg=16, rot=Matrix.Rotation(math.pi / 2, 3, "X"))
    mesh_obj(f"rod{ri}", bm, [chrome], smooth_sh=True, parent=plate)
    bm = bmesh.new()
    for dx in ([0.0] if width < 1 else [-width * 0.3, width * 0.3]):
        cyl(bm, (x0 + dx, BACK_Y - 0.55, z), 0.085, 0.085, 0.9, seg=20, rot=Matrix.Rotation(math.pi / 2, 3, "X"))
        cyl(bm, (x0 + dx, BACK_Y - 0.98, z), 0.095, 0.095, 0.05, seg=20, rot=Matrix.Rotation(math.pi / 2, 3, "X"))
        box(bm, (x0 + dx, BACK_Y - 0.12, (z + TOPZ) / 2 - 0.02), (0.14, 0.14, z - TOPZ + 0.2), bevel=0.01, seg=1)   # 支架
    box(bm, (x0, BACK_Y - 0.12, TOPZ + 0.02), (max(0.6, width * 0.7), 0.4, 0.04), bevel=0.008, seg=1)       # 底座鋼板
    mesh_obj(f"ramhouse{ri}", bm, [steel], smooth_sh=True)
    for (f, yf) in keys:   # 推板前緣位置的關鍵格
        plate.location.y = yf + th / 2
        plate.keyframe_insert("location", index=1, frame=f)
    RAMS.append(plate)
    return plate


# ---------- 滾筒 ----------
def build_roller(x0, r, length, y, z):
    body = mat("roller", hexc("#3b3f45"), rough=0.45, metal=0.9, kind="paint")
    yp = mat("roller_paint", hexc("#e3b40a"), rough=0.45, kind="paint")
    haz = mat("hazard", (1, 1, 1), kind="hazard")
    steel = mat("steel", hexc("#5d6066"), rough=0.4, metal=1.0, kind="steel")
    bm = bmesh.new()
    seg = 64
    vs = cyl(bm, (0, 0, 0), r, r, length, seg=seg, mi=0)
    for f in bm.faces:   # 一條軸向黃色漆帶 → 看得出在滾
        if len(f.verts) == 4:
            a = math.atan2(f.calc_center_median().y, f.calc_center_median().x)
            if abs(a) < 0.25 or abs(a - math.pi / 2) < 0.08:
                f.material_index = 1
    es = [e for e in bm.edges if e.calc_face_angle(0) > 0.5]
    bmesh.ops.bevel(bm, geom=es, offset=0.03, segments=3, affect="EDGES", profile=0.5)
    for s in (-1, 1):
        cyl(bm, (0, 0, s * (length / 2 + 0.006)), r * 0.82, r * 0.82, 0.012, seg=seg, mi=2)   # 端面黃黑斜紋板（離端面 6 mm）
        cyl(bm, (0, 0, s * (length / 2 + 0.05)), 0.2, 0.17, 0.1, seg=24, mi=3)              # 軸轂
        for k in range(8):
            a = 2 * math.pi * k / 8
            cyl(bm, (0.32 * math.cos(a), 0.32 * math.sin(a), s * (length / 2 + 0.022)), 0.025, 0.025, 0.02, seg=8, mi=3)
    ob = mesh_obj("roller", bm, [body, yp, haz, steel], smooth_sh=True, coll_=C_RB)
    ob.location = (x0, y, z)
    ob.rotation_euler = (0, math.pi / 2, 0)
    return ob


# ---------- 建場景 ----------
t0 = time.time()
floor = build_studio()
for si, x0 in enumerate(SX):
    build_stair(si, x0)

rnd = random.Random(3)
# Round 1：1 個假人站在頂端平台邊緣
build_dummy((SX[0], EDGE_Y + 0.2, TOPZ), 0.0, 1, rnd)
# Round 2：10 個（兩排 × 5）
for row, yy in enumerate((EDGE_Y + 0.22, EDGE_Y + 0.85)):
    for k in range(5):
        xx = SX[1] + (k - 2) * 0.8 + (0.0 if row == 0 else rnd.uniform(-0.05, 0.05))
        build_dummy((xx, yy, TOPZ), rnd.uniform(-0.12, 0.12), 2, rnd)
# Round 3：50 個站在樓梯上（每隔一階一排，4／3 交錯），面向樓下或回頭看滾筒
spots = []
for ri, i in enumerate(range(1, 22, 2)):     # 11 排（第 1–21 階），5／4 交錯 = 50 個；上面 8 階留給滾筒加速
    xs = [-1.6, -0.8, 0.0, 0.8, 1.6] if ri % 2 == 0 else [-1.2, -0.4, 0.4, 1.2]
    for xx in xs:
        spots.append((i, xx))
rnd3 = random.Random(5)
for (i, xx) in spots:
    up = rnd3.random() < 0.3      # 30% 轉身面向上方（看著滾筒衝下來）
    yaw = (math.pi if up else 0.0) + rnd3.uniform(-0.12, 0.12)
    yc = (i - 0.5) * RUN + (-0.035 if up else 0.03)
    build_dummy((SX[2] + xx + rnd3.uniform(-0.025, 0.025), yc, i * RISE), yaw, 3, rnd3)
STATS["dummies"] = len(DUMMIES)

# 推桿
P1, P2, P3 = T["p1"], T["p2"], T["p3"]
D1 = EDGE_Y + 0.2
build_ram(0, SX[0], 0.55, TOPZ + 1.28, D1 + 0.4,
          [(1, D1 + 0.4), (P1, D1 + 0.4), (P1 + 8, D1 + 0.2), (P1 + 18, D1 - 0.12),
           (P1 + 40, D1 - 0.12), (P1 + 80, D1 + 0.6)])
D2 = EDGE_Y + 0.85
build_ram(1, SX[1], 3.9, TOPZ + 0.95, D2 + 0.3,
          [(1, D2 + 0.3), (P2, D2 + 0.3), (P2 + 10, D2 + 0.05), (P2 + 26, EDGE_Y + 0.08),
           (P2 + 56, EDGE_Y + 0.08), (P2 + 110, D2 + 0.6)], ph=1.1)
R_ROLL, L_ROLL = 0.75, 3.6
RY0 = EDGE_Y + 1.15
roller = build_roller(SX[2], R_ROLL, L_ROLL, RY0, TOPZ + R_ROLL + 0.003)
build_ram(2, SX[2], 3.0, TOPZ + R_ROLL, RY0 + R_ROLL + 0.25,
          [(1, RY0 + R_ROLL + 0.25), (P3, RY0 + R_ROLL + 0.25), (P3 + 14, RY0 + R_ROLL + 0.02),
           (P3 + 34, RY0 + R_ROLL - 0.95), (P3 + 60, RY0 + R_ROLL - 0.95), (P3 + 110, RY0 + R_ROLL + 0.4)])
for pl in RAMS:
    if pl.animation_data and pl.animation_data.action:
        try:
            for fc in pl.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
        except Exception:
            pass

# ---------- 剛體 ----------
sc.frame_set(1)
with bpy.context.temp_override(scene=sc):
    bpy.ops.rigidbody.world_add()
rbw = sc.rigidbody_world
rbw.substeps_per_frame = P.get("substeps", 10)
rbw.solver_iterations = P.get("iters", 20)
rbw.point_cache.frame_start = 1
rbw.point_cache.frame_end = END
if rbw.collection is None:
    rbw.collection = bpy.data.collections.new("RigidBodyWorld")


def add_rb(objs, typ):
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    with bpy.context.temp_override(selected_objects=objs, active_object=objs[0], object=objs[0]):
        bpy.ops.rigidbody.objects_add(type=typ)


add_rb([floor] + COLLIDERS, "PASSIVE")
for o in [floor] + COLLIDERS:
    o.rigid_body.collision_shape = "BOX"; o.rigid_body.friction = 0.55; o.rigid_body.restitution = 0.25
allparts = [p for d in DUMMIES for p in d["parts"].values()]
add_rb(allparts, "ACTIVE")
for d in DUMMIES:
    for nm, o in d["parts"].items():
        rb = o.rigid_body
        base = nm.rstrip("LR")
        rb.collision_shape = SHAPE[base]
        rb.mass = MASS[base]
        rb.friction = P.get("friction", 0.5)
        rb.restitution = 0.15
        rb.linear_damping = 0.05
        rb.angular_damping = P.get("ang_damp", 0.35)
        rb.use_deactivation = True
        rb.use_start_deactivated = True
        rb.deactivate_linear_velocity = 0.06
        rb.deactivate_angular_velocity = 0.1
        if rb.collision_shape == "CONVEX_HULL":
            rb.use_margin = True; rb.collision_margin = 0.004
add_rb(RAMS, "ACTIVE")
for o in RAMS:
    o.rigid_body.kinematic = True; o.rigid_body.collision_shape = "BOX"; o.rigid_body.mass = 50; o.rigid_body.friction = 0.3
add_rb([roller], "ACTIVE")
rb = roller.rigid_body
rb.collision_shape = "CYLINDER"; rb.mass = P.get("roller_kg", 3000); rb.friction = 0.8; rb.restitution = 0.2
rb.linear_damping = 0.02; rb.angular_damping = 0.05
rb.use_deactivation = True; rb.use_start_deactivated = True

# 關節
t_j = time.time()
for (em, a, b, lim) in JOINTS:
    with bpy.context.temp_override(object=em, active_object=em, selected_objects=[em]):
        bpy.ops.rigidbody.constraint_add(type="GENERIC")
    c = em.rigid_body_constraint
    c.object1 = a; c.object2 = b
    c.disable_collisions = True
    c.use_override_solver_iterations = True
    c.solver_iterations = P.get("joint_iters", 30)
    for ax in "xyz":
        setattr(c, f"use_limit_lin_{ax}", True)
        setattr(c, f"limit_lin_{ax}_lower", 0.0); setattr(c, f"limit_lin_{ax}_upper", 0.0)
        lo, hi = lim[ax]
        setattr(c, f"use_limit_ang_{ax}", True)
        setattr(c, f"limit_ang_{ax}_lower", D(lo)); setattr(c, f"limit_ang_{ax}_upper", D(hi))
STATS["joints"] = len(JOINTS)
print("JOINTS sec", round(time.time() - t_j, 1))

# 慢動作
for f in range(1, END + 1):
    k = smooth((f - T["slow0"]) / max(1, T["slow1"] - T["slow0"]))
    rbw.time_scale = lerp(1.0, SLOW, k)
    rbw.keyframe_insert("time_scale", frame=f)
SCALE = {f: lerp(1.0, SLOW, smooth((f - T["slow0"]) / max(1, T["slow1"] - T["slow0"]))) for f in range(0, END + 2)}

# ---------- 燈光／世界 ----------
world = bpy.data.worlds.new("studio"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tcw = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tcw.outputs["Generated"], sp.inputs[0])
crw = WN.new("ShaderNodeValToRGB"); e = crw.color_ramp.elements
e[0].position, e[0].color = 0.45, (*hexc("#8f9296"), 1)
e[1].position, e[1].color = 0.9, (*hexc("#dfe2e6"), 1)
WL.new(sp.outputs["Z"], crw.inputs["Fac"]); WL.new(crw.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world", 0.6)
if P.get("fog", 0.004) > 0:
    vol = WN.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = P.get("fog", 0.004)
    vol.inputs["Color"].default_value = (0.9, 0.92, 0.95, 1)
    wo = next(n for n in WN if n.type == "OUTPUT_WORLD")
    WL.new(vol.outputs[0], wo.inputs["Volume"])


def area(name, loc, aim, size, energy, col=(1, 1, 1), shadow=True):
    ld = bpy.data.lights.new(name, "AREA"); ld.shape = "RECTANGLE"; ld.size = size[0]; ld.size_y = size[1]
    ld.energy = energy; ld.color = col
    try:
        ld.use_shadow = shadow
    except Exception:
        pass
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo)
    lo.location = loc
    lo.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return lo


key = bpy.data.objects.new("key", bpy.data.lights.new("key", "SUN")); sc.collection.objects.link(key)
key.data.energy = P.get("sun", 3.6); key.data.angle = math.radians(6); key.data.color = (1.0, 0.96, 0.9)
key.rotation_euler = Vector((0.55, -0.35, -0.75)).to_track_quat("-Z", "Y").to_euler()
for i, x0 in enumerate(SX):
    area(f"soft{i}", (x0 + 7, -5, 9), (x0, 4, 2.5), (10, 7), 2600, (1.0, 0.98, 0.96))
    area(f"fill{i}", (x0 - 8, 2, 6), (x0, 4, 3), (6, 6), 700, (0.9, 0.94, 1.0), shadow=False)
    area(f"top{i}", (x0, EDGE_Y, TOPZ + 6), (x0, EDGE_Y, TOPZ), (5, 4), 900, (1, 0.97, 0.93))

# ---------- 相機（物件先建好，關鍵格等模擬完再打） ----------
LENS = P.get("lens", 42)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = LENS
cam.data.clip_start = 0.05; cam.data.clip_end = 400
aim = bpy.data.objects.new("cam_aim", None); sc.collection.objects.link(aim)
foc = bpy.data.objects.new("cam_focus", None); sc.collection.objects.link(foc)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = aim; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
sc.camera = cam
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.focus_object = foc

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)),
                  ("shadow_resolution_scale", 1.0), ("use_shadows", True), ("volumetric_tile_size", "8")):
    try:
        setattr(sc.eevee, attr, val)
    except Exception as ex:
        print("eevee", attr, ex)
r.resolution_x, r.resolution_y = P.get("w", 720), P.get("h", 1280)
r.resolution_percentage = P.get("pct", 100)
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = P.get("look", "AgX - Medium High Contrast")
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", 0.0)
if P.get("bloom", True):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers"); gl_ = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
        for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.5), ("Strength", 0.2), ("Size", 0.6)):
            try:
                gl_.inputs[k_].default_value = v_
            except Exception as ex:
                print("glare", k_, ex)
        ng.links.new(rl.outputs["Image"], gl_.inputs["Image"]); ng.links.new(gl_.outputs["Image"], go_.inputs[0])
        r.use_compositing = True
    except Exception as ex:
        print("bloom 失敗：", ex)
print("BUILD sec", round(time.time() - t0, 1), "parts", len(allparts), "joints", len(JOINTS))

# ---------- 模擬（每次都從第 1 格開始；同時記錄位置） ----------
need = END if P.get("anim") else max([F1] + list(P.get("preview_frames", [])))
need = min(END, max(need, P.get("sim_to", 0)))
REC = {}   # f -> {"d": [chest pos...], "roller": pos}
t1 = time.time()
for f in range(1, need + 1):
    sc.frame_set(f)
    REC[f] = {"d": [d["parts"]["chest"].matrix_world.translation.copy() for d in DUMMIES],
              "h": [d["parts"]["head"].matrix_world.translation.copy() for d in DUMMIES],
              "roller": roller.matrix_world.translation.copy()}
    if f % 60 == 0:
        print("SIM", f, round(time.time() - t1, 1), flush=True)
SIM_SEC = round(time.time() - t1, 1)
print("SIM sec", SIM_SEC, "frames", need)

# 健檢：爆衝／穿地／飛出
bad_far, bad_low, max_sep = 0, 0, 0.0
for di, d in enumerate(DUMMIES):
    x0 = SX[d["group"] - 1]
    p = REC[need]["d"][di]
    if abs(p.x - x0) > 6 or p.y < -12 or p.y > BACK_Y + 1:
        bad_far += 1
    for nm in ("head", "shinL", "farmR"):
        q = d["parts"][nm].matrix_world.translation
        max_sep = max(max_sep, (q - p).length)
    if p.z < -0.2:
        bad_low += 1
for g in (1, 2, 3):
    ids = [i for i, d in enumerate(DUMMIES) if d["group"] == g]
    for f in range(2, need + 1):
        if any((REC[f]["d"][i] - REC[1]["d"][i]).length > 0.05 for i in ids):
            STATS[f"first_move_g{g}"] = f; break
    for f in range(2, need + 1):
        if sum(1 for i in ids if (REC[f]["d"][i] - REC[1]["d"][i]).length > 0.05) >= len(ids) * 0.9:
            STATS[f"most_moved_g{g}"] = f; break
STATS.update(sim_sec=SIM_SEC, sim_frames=need, far_dummies=bad_far, below_floor=bad_low, max_part_sep=round(max_sep, 2))

# ---------- 依模擬結果打相機關鍵格 ----------
def med(vals):
    s = sorted(vals)
    return s[len(s) // 2]


def subject(f):
    f = max(1, min(need, f))
    rec = REC[f]
    if f < T["w1"] + 12:
        return rec["d"][0], 0
    if f < T["w2"] + 12:
        ps = [p for p, d in zip(rec["d"], DUMMIES) if d["group"] == 2]
        return Vector((med([p.x for p in ps]), med([p.y for p in ps]), med([p.z for p in ps]))), 1
    rp = rec["roller"]
    if f < T["p3"] + 22:   # 滾筒還沒掉下來：鏡頭沿著人群往上搖到頂端的滾筒
        k = smooth((f - T["r3"]) / (T["p3"] + 22 - T["r3"]))
        yy = lerp(1.2, EDGE_Y - 0.6, k)
        return Vector((SX[2], yy, nose_z(yy) + 1.0)), 2
    return rp + Vector(P.get("roll_lead", (0, -1.0, -0.25))), 2


def zero_phase(vals, a):
    fw, out = [], []
    s = vals[0]
    for v in vals:
        s = s.lerp(v, a); fw.append(s)
    s = fw[-1]
    for v in reversed(fw):
        s = s.lerp(v, a); out.append(s)
    return list(reversed(out))


raw = [subject(f)[0] for f in range(1, END + 1)]
rid = [subject(f)[1] for f in range(1, END + 1)]
SUBJ = zero_phase(raw, P.get("cam_smooth", 0.09))

# 撞擊強度：追蹤目前回合所有假人的胸口加速度（扣掉慢動作）
IMP = [0.0] * (END + 2)
for f in range(2, min(need, END) - 1):
    g = 1 if f < T["w1"] + 12 else (2 if f < T["w2"] + 12 else 3)
    sc_ = max(SCALE[f], 0.05)
    best = 0.0
    for di, d in enumerate(DUMMIES):
        if d["group"] != g:
            continue
        a = (REC[f + 1]["d"][di] - 2 * REC[f]["d"][di] + REC[f - 1]["d"][di]).length * FPS * FPS / (sc_ * sc_)
        best = max(best, a)
    if g == 3:
        a = (REC[f + 1]["roller"] - 2 * REC[f]["roller"] + REC[f - 1]["roller"]).length * FPS * FPS / (sc_ * sc_)
        best = max(best, a * 3)
    IMP[f] = best
SHAKE_FR = []
last = -99
for f in range(2, END):
    if IMP[f] > P.get("imp_thr", 60) and IMP[f] >= IMP[f - 1] and IMP[f] >= IMP[f + 1] and f - last > 8:
        SHAKE_FR.append((f, min(1.0, IMP[f] / 250.0))); last = f
STATS["impacts"] = [f for f, _ in SHAKE_FR]


def shake(f):
    v = Vector((0, 0, 0))
    for (fh, s) in SHAKE_FR:
        d = f - fh
        if 0 <= d <= 14:
            a = 0.05 * s * math.exp(-d / 3.5)
            v += Vector((a * math.sin(d * 2.9), a * 0.5 * math.sin(d * 3.7 + 1), a * math.cos(d * 3.3)))
    return v


def handheld(f):
    return Vector((0.012 * math.sin(f * 0.11) + 0.006 * math.sin(f * 0.37 + 2),
                   0.008 * math.sin(f * 0.13 + 1),
                   0.01 * math.sin(f * 0.09 + 4) + 0.005 * math.sin(f * 0.41)))


ZOOM = LENS / 42.0
OFFS = [Vector(o) for o in P.get("cam_offs", [(4.2, -4.6, 1.1), (5.2, -5.6, 1.6), (6.4, -5.6, 1.1)])]


def rig(f):
    """回合內的鏡頭：相機 = 主體 + 偏移（隨時間微微繞），瞄準點略低於主體 → 主體落在畫面中上方。"""
    s = SUBJ[f - 1]
    g = rid[f - 1]
    off = OFFS[g].copy()
    if g == 0:
        off.rotate(Matrix.Rotation(0.25 * smooth((f - T["r1"]) / 200.0), 3, "Z"))
    elif g == 1:
        off.rotate(Matrix.Rotation(0.2 * smooth((f - T["r2"]) / 240.0), 3, "Z"))
    else:
        if f >= T["slow0"]:   # 慢動作：慢慢繞＋推近
            b = smooth((f - T["slow0"]) / (END - T["slow0"]))
            off.rotate(Matrix.Rotation(P.get("slow_orbit", 0.2) * b, 3, "Z"))
            off *= lerp(1.0, P.get("slow_dolly", 1.08), b)
    off *= ZOOM
    p = s + off
    a = s + Vector((0, 0, P.get("aim_dz", -0.55)))
    if g == 2 and f < T["p3"] + 22:
        p = s + Vector(P.get("cam_crowd", (6.2, -6.0, 1.0))) * ZOOM
    return p, a, s


PL, AL, SL = [], [], []
for f in range(1, END + 1):
    # 回合交界：平滑甩鏡
    if T["w1"] <= f < T["r2"] or T["w2"] <= f < T["r3"]:
        fa, fb = (T["w1"], T["r2"]) if f < T["r2"] else (T["w2"], T["r3"])
        k = smooth((f - fa) / (fb - fa))
        pa, aa, sa = rig(fa - 1)
        pb, ab, sb = rig(fb)
        p, a, s = pa.lerp(pb, k), aa.lerp(ab, k), sa.lerp(sb, k)
    else:
        p, a, s = rig(f)
    PL.append(p); AL.append(a); SL.append(s)
PL = zero_phase(PL, P.get("cam_smooth2", 0.14))
AL = zero_phase(AL, P.get("cam_smooth2", 0.14))
for f in range(1, END + 1):
    p, a, s = PL[f - 1] + shake(f) + handheld(f), AL[f - 1], SL[f - 1]
    p.z = max(p.z, 0.4)
    cam.location = p; cam.keyframe_insert("location", frame=f)
    aim.location = a; aim.keyframe_insert("location", frame=f)
    foc.location = s; foc.keyframe_insert("location", frame=f)
    dist = (p - s).length
    cam.data.dof.aperture_fstop = P.get("fstop", 2.4) * (dist / 7.0)
    cam.data.dof.keyframe_insert("aperture_fstop", frame=f)
    cam.data.clip_start = max(0.05, min(0.5, dist * 0.01))
    cam.data.keyframe_insert("clip_start", frame=f)

print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "shakes": SHAKE_FR,
           "roller_track": {f: tuple(round(c, 2) for c in REC[f]["roller"]) for f in range(1, need + 1, 6)},
           "d0_track": {f: tuple(round(c, 2) for c in REC[f]["d"][0]) for f in range(1, need + 1, 6)}},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "phys_ragdoll.blend"))
if P.get("sim_only"):
    print("DONE"); sys.exit(0)
r.image_settings.file_format = "PNG"
if P.get("anim"):   # 60 格輸出：見 _smooth.py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _smooth
    _smooth.blur(sc, P.get("blur", False))
    for i, t in _smooth.out_times(F0, F1, FPS, P.get("out_fps", FPS)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        _smooth.goto(sc, t)
        r.filepath = path
        bpy.ops.render.render(write_still=True)
else:
    for fr in sorted(P.get("preview_frames", [END])):
        sc.frame_set(fr)
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        ts = time.time()
        bpy.ops.render.render(write_still=True)
        print("RENDER", fr, round(time.time() - ts, 2), flush=True)
print("DONE")
