"""破壞球 vs 積木塔 v2（頻道 A 物理模擬樣片 a1v2）：10 kg → 20 kg → 1,000 kg，同一個擺錘、同一個擊中點，只改球重。
和 v1（world_phys_wrecking.py）的差別（2026-12-19 熱門片研究＋使用者回饋）：
- **擊中點每一輪都一樣**（使用者：「一下打到上面一下打中間，擊中點要相同才能比較破壞力」）：三顆球同半徑、同擺長、
  同樞軸相對位置、同放手角度、同時放手；撞擊瞬間球心都在塔正面中央、塔高一半的同一點，撞擊速度相同，只有質量不同。
  三座塔同時模擬（相隔 30 m 互不影響），影片依序剪三座塔＝三輪；stats.json 記錄每輪實測接觸點與速度。
- **尺度對**：積木是真實玩具的 12.5 倍大（大尺寸剛體才穩），所以時間加快 √12.5 ≈ 3.5 倍：腳本內做時間重映射
  （輸出時間 → 模擬時間），不是 ffmpeg 加速。模擬步長 1/48 秒 × 6 substeps（288 Hz），慢動作重播也走同一個重映射。
- 長焦 100 mm＋淺景深（f/0.22＝12.5 倍尺度下的 f/2.8，對焦擊中點）、旁邊站一個同樣放大 12.5 倍的積木小人當尺度參照。
- 碎塊低彈性、高摩擦；部分整磚拆成兩塊 2x2（大塊少、小塊多）。
- 18 秒（432 格）：第 1 格球已經在擺、0.3 秒內撞到；每輪 4.5–5 秒；重播 3.5 秒；最後一輪真速一次＋低角度 0.25 倍慢動作重播再斜坡回真速；
  最後一格的鏡位＝第 1 格的鏡位（循環）。
相機不打關鍵格：每個輸出格由腳本依「輸出時間」直接擺（同一段模擬會被不同鏡頭重複使用），剪接點＝換塔／換鏡位。
用法：Blender -b --factory-startup -noaudio -P world_phys_wrecking_v2.py -- params.json outdir
params: w h samples frames[f0,f1]（輸出時間軸，24 格） anim out_fps blur preview_frames pct raytrace layers fog sim_only clay masses speed
"""
import bpy, bmesh, math, random, json, sys, os, time
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
FPS = 24                     # 輸出時間軸（剪接、字卡、音效都用這個格數）
SIM_FPS = 48                 # 模擬格率（剛體每格 1/48 秒）
SPEED = P.get("speed", 3.5)  # √12.5：12.5 倍大的積木要快 3.5 倍才像真的玩具
SLOWF = P.get("slow", 0.25)
sc.render.fps = SIM_FPS
STATS = {}

# 輸出時間軸（秒）：三輪＋重播
SEG = [  # (名稱, 塔, 輸出長度秒)
    ("R1", 0, 4.5), ("R2", 1, 5.0), ("R3", 2, 5.0), ("RP", 2, 3.5)]
OUT_END = int(round(sum(s[2] for s in SEG) * FPS))       # 432 格 = 18 秒
F0, F1 = P.get("frames", [1, OUT_END])
S_START = P.get("s_start", 0.7)    # 每輪從模擬第 0.7 秒開始：第 1 格球已經在畫面右上角往下擺
RP_SLOW = P.get("rp_slow", 2.8)   # 重播 0.25 倍的輸出秒數（= 玩具時間 撞擊前 0.2 → 撞擊後 0.5 秒；最震撼的爆開＋倒塌落在最後 2 秒）
RP_RAMP = P.get("rp_ramp", 0.5)
SIM_LEN = 18.4                # 模擬秒數（最長一輪 5 秒 × 3.5 + 0.7）
SIM_END = int(SIM_LEN * SIM_FPS) + 4
sc.frame_start, sc.frame_end = 1, SIM_END

# 積木尺寸（2x4 積木放大 12.5 倍）
SCALE = 12.5
BL, BW, BH = 0.4, 0.2, 0.12
NX, NY = P.get("nx", 4), P.get("ny", 6)   # 偶數層沿 X 4 塊 × 6 排（1.6 × 1.2 m）；奇數層轉 90°（v1 是 1.2 × 0.8，太細，10 kg 就整根倒）
LAYERS = P.get("layers", 45)
TW, TD = NX * BL, NY * BW
TOP = LAYERS * BH
TOWER_X = [-30.0, 0.0, 30.0]
GRID = 0.004                      # 積木之間的細縫

# 擺錘（三輪完全相同）：撞擊瞬間＝擺到最低點，球心在塔正面中央、半高
BALL_R = P.get("ball_r", 0.4)
HIT_Z = round(TOP * 0.5, 3)       # 2.7 m（塔高 5.4 m 的一半）
L_PEND = 7.0
HP = HIT_Z + L_PEND               # 樞軸高度 9.7 m（畫面外）
FACE_Y = -TD / 2
YP = FACE_Y - BALL_R - 0.003      # 樞軸 y：球擺到最低點時剛好碰到塔正面
TH0 = -1.0                        # 放手角度（rad，約 57°）
MASSES = P.get("masses", [10, 20, 1000])   # 10 kg 彈開、20 kg 剛好推倒、1 噸直接打穿（實測門檻在 10–20 kg 之間）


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
C_BRICK = coll("bricks")


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def lerp(a, b, t):
    return a + (b - a) * t


# ---------- 材質（寫實：粗糙度變化＋細微凹凸） ----------
M = {}


def noise_range(N, L, scale, lo, hi, detail=4, coord=None):
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
    if coord is not None:
        L.new(coord, nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = lo; mr.inputs["To Max"].default_value = hi
    L.new(nz.outputs["Fac"], mr.inputs["Value"])
    return nz, mr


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
    if kind == "plastic":   # ABS 塑膠：顏色放物件顏色；粗糙度 0.25–0.42 變化＋細微模具紋
        oi = N.new("ShaderNodeObjectInfo")
        hsv = N.new("ShaderNodeHueSaturation"); hsv.inputs["Saturation"].default_value = 1.0
        L.new(oi.outputs["Color"], hsv.inputs["Color"]); L.new(hsv.outputs["Color"], b.inputs["Base Color"])
        tc = N.new("ShaderNodeTexCoord")
        nz, mr = noise_range(N, L, 6.0, 0.25, 0.42, coord=tc.outputs["Object"])
        L.new(mr.outputs["Result"], b.inputs["Roughness"])
        nz2 = N.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 90; L.new(tc.outputs["Object"], nz2.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.04; bump.inputs["Distance"].default_value = 0.002
        L.new(nz2.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
        try:
            b.inputs["Coat Weight"].default_value = 0.15; b.inputs["Coat Roughness"].default_value = 0.12
        except Exception:
            pass
    elif kind == "steel":   # 帶刮痕的鋼：拉長的噪點＝刮痕，驅動粗糙度
        tc = N.new("ShaderNodeTexCoord")
        mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 28.0, 1.0)
        mp.inputs["Rotation"].default_value = (0.3, 0.5, 0.9)
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        sc_ = N.new("ShaderNodeTexNoise"); sc_.inputs["Scale"].default_value = 9; sc_.inputs["Detail"].default_value = 8
        L.new(mp.outputs["Vector"], sc_.inputs["Vector"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.45, (0.10, 0.10, 0.10, 1)
        e[1].position, e[1].color = 0.62, (0.38, 0.38, 0.38, 1)
        L.new(sc_.outputs["Fac"], cr.inputs["Fac"])
        nz, mr = noise_range(N, L, 3.0, 0.0, 0.12, coord=tc.outputs["Object"])
        add = N.new("ShaderNodeMath"); add.operation = "ADD"
        L.new(cr.outputs["Color"], add.inputs[0]); L.new(mr.outputs["Result"], add.inputs[1])
        L.new(add.outputs[0], b.inputs["Roughness"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
        L.new(sc_.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    elif kind == "floor":   # 攝影棚地面：淡淡污漬、粗糙度變化
        tc = N.new("ShaderNodeTexCoord")
        nz, mr = noise_range(N, L, 0.25, 0.0, 1.0, detail=5, coord=tc.outputs["Object"])
        cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
        e[0].position, e[0].color = 0.3, (*[c * 0.86 for c in col], 1)
        e[1].position, e[1].color = 0.72, (*col, 1)
        L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], b.inputs["Base Color"])
        nz2, mr2 = noise_range(N, L, 1.6, rough - 0.15, rough + 0.12, detail=6, coord=tc.outputs["Object"])
        L.new(mr2.outputs["Result"], b.inputs["Roughness"])
        nz3 = N.new("ShaderNodeTexNoise"); nz3.inputs["Scale"].default_value = 40; L.new(tc.outputs["Object"], nz3.inputs["Vector"])
        bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05
        L.new(nz3.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], b.inputs["Normal"])
    M[name] = m
    return m


# ---------- 幾何 ----------
def bm_obj(name, bm, material, smooth_sh=False, parent=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    me.materials.append(material)
    if smooth_sh:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    C_WORLD.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    stat("objects"); stat("faces", len(me.polygons))
    return ob


def box(bm, c, s, bevel=0.0, seg=2):
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r["verts"]
    bmesh.ops.scale(bm, vec=Vector(s), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(c), verts=vs)
    if bevel > 0:
        es = list({e for v in vs for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=es, offset=bevel, segments=seg, affect="EDGES", profile=0.5)


def cyl(bm, c, r1, r2, h, seg=16):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    bmesh.ops.translate(bm, vec=Vector(c), verts=res["verts"])


def torus_verts(bm, R, r, seg=14, rseg=6):
    ring, vs = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        row = []
        for j in range(rseg):
            b_ = 2 * math.pi * j / rseg
            p = Vector(((R + r * math.cos(b_)) * math.cos(a), (R + r * math.cos(b_)) * math.sin(a), r * math.sin(b_)))
            row.append(bm.verts.new(p)); vs.append(row[-1])
        ring.append(row)
    for i in range(seg):
        for j in range(rseg):
            bm.faces.new((ring[i][j], ring[(i + 1) % seg][j], ring[(i + 1) % seg][(j + 1) % rseg], ring[i][(j + 1) % rseg]))
    return vs


# 積木網格：本體（剛體碰撞＝外框剛好是本體）＋凸點（子物件，只負責外觀）。full＝2x4、half＝2x2
def brick_meshes():
    pl = mat("plastic", (1, 1, 1), kind="plastic")
    out = {}
    for nm, ln, nx in (("full", BL, 4), ("half", BW, 2)):
        bm = bmesh.new()
        box(bm, (0, 0, 0), (ln - GRID, BW - GRID, BH), bevel=0.01, seg=2)
        me_body = bpy.data.meshes.new(f"brick_{nm}"); bm.to_mesh(me_body); bm.free()
        bm = bmesh.new()
        for i in range(nx):
            for j in range(2):
                res = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.03, radius2=0.03, depth=0.024)
                vs = res["verts"]
                bmesh.ops.translate(bm, vec=Vector((-(nx - 1) * 0.05 + i * 0.1, -0.05 + j * 0.1, BH / 2 + 0.010)), verts=vs)
                top = [f for f in bm.faces if f.verts[0] in vs and all(v.co.z > BH / 2 + 0.02 for v in f.verts)]
                bmesh.ops.bevel(bm, geom=list({e for f in top for e in f.edges}), offset=0.004, segments=2, affect="EDGES")
        me_stud = bpy.data.meshes.new(f"studs_{nm}"); bm.to_mesh(me_stud); bm.free()
        for me in (me_body, me_stud):
            for p in me.polygons:
                p.use_smooth = True
            me.materials.append(pl)
            try:
                me.set_sharp_from_angle(angle=math.radians(35))
            except Exception:
                pass
        out[nm] = (me_body, me_stud)
    return out



PALETTE = [hexc(h) for h in ("#c4281c", "#0d69ac", "#f5cd2f", "#287f46", "#f2f3f2", "#1b2a34", "#a0a5a9")]
WEIGHTS = [1.3, 1.2, 0.9, 1.0, 1.6, 1.0, 0.25]
BRICKS = []
TOWER_OF = []


def layer_cells(k, x0):
    """4 層一循環的交錯疊砌：每一條垂直接縫都會被上下層蓋住（不會裂成幾根獨立的柱子）。"""
    cells = []   # (x, y, rz, kind)
    m = k % 4
    if m in (0, 2):   # 沿 X：0＝3 塊整磚；2＝兩端半磚＋中間 2 塊整磚（接縫錯開半塊）
        for j in range(NY):
            y = -TD / 2 + BW / 2 + j * BW
            if m == 0:
                for i in range(NX):
                    cells.append((x0 - TW / 2 + BL / 2 + i * BL, y, 0.0, "full"))
            else:
                xs = [(-TW / 2 + BW / 2, "half")] + [(-TW / 2 + BW + BL / 2 + i * BL, "full") for i in range(NX - 1)] + [(TW / 2 - BW / 2, "half")]
                for (dx, kd) in xs:
                    cells.append((x0 + dx, y, 0.0, kd))
    else:             # 沿 Y：1＝兩塊整磚（接縫 y=0）；3＝兩端半磚＋中間整磚（接縫 y=±0.2）
        for i in range(NX * 2):
            x = x0 - TW / 2 + BW / 2 + i * BW
            if m == 1:
                for j in range(NY // 2):
                    cells.append((x, -TD / 2 + BL / 2 + j * BL, math.pi / 2, "full"))
            else:
                cells.append((x, -TD / 2 + BW / 2, math.pi / 2, "half"))
                for j in range(NY // 2 - 1):
                    cells.append((x, -TD / 2 + BW + BL / 2 + j * BL, math.pi / 2, "full"))
                cells.append((x, TD / 2 - BW / 2, math.pi / 2, "half"))
    return cells


def build_tower(ti, x0):
    """三座塔用同一個亂數種子＝顏色與拆塊位置完全一樣（公平比較）。"""
    rnd = random.Random(100)
    n = 0
    for k in range(LAYERS):
        z = BH / 2 + k * BH
        for (x, y, rz, kd) in layer_cells(k, x0):
            col = rnd.choices(PALETTE, WEIGHTS)[0]
            parts = [(x, y, kd)]
            if kd == "full" and rnd.random() < P.get("split", 0.3):   # 拆成兩塊 2x2：碎塊有大有小
                ax = Vector((math.cos(rz), math.sin(rz), 0)) * (BW / 2)
                parts = [(x - ax.x, y - ax.y, "half"), (x + ax.x, y + ax.y, "half")]
            for (px, py, pk) in parts:
                me_body, me_stud = BRICK_ME[pk]
                ob = bpy.data.objects.new(f"b{ti}_{n}", me_body)
                ob.location = (px, py, z); ob.rotation_euler = (0, 0, rz)
                c2 = col if len(parts) == 1 or pk != "half" else (col if rnd.random() < 0.6 else rnd.choices(PALETTE, WEIGHTS)[0])
                ob.color = (*c2, 1)
                C_BRICK.objects.link(ob)
                st = bpy.data.objects.new(f"s{ti}_{n}", me_stud)
                st.parent = ob; st.color = ob.color
                C_WORLD.objects.link(st)
                ob["p0"] = (px, py, z)
                BRICKS.append(ob); TOWER_OF.append(ti)
                stat("faces", len(me_body.polygons) + len(me_stud.polygons))
                n += 1
    stat("bricks", n)


# ---------- 攝影棚 ----------
def build_studio():
    flm = mat("floor", hexc("#8e9094"), rough=0.55, kind="floor")
    bm = bmesh.new(); box(bm, (0, 0, 0), (300, 60, 1.0))
    fl = bm_obj("floor", bm, flm); fl.location = (0, 0, -0.5)
    bm = bmesh.new()
    R_, y0, n = 8.0, 16.0, 20
    prof = [(y0 - 0.5, 0.002)]
    for i in range(n + 1):
        a = (math.pi / 2) * i / n
        prof.append((y0 + R_ * math.sin(a), 0.002 + R_ * (1 - math.cos(a))))
    prof.append((y0 + R_, 90.0))
    rows = []
    for x in (-150.0, 150.0):
        rows.append([bm.verts.new((x, y, z)) for (y, z) in prof])
    for i in range(len(prof) - 1):
        bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
    bm_obj("cyc", bm, flm, smooth_sh=True)
    return fl


# ---------- 尺度參照：積木小人（真實 4 cm 高 × 12.5 = 0.5 m） ----------
def build_minifig(ti, x, y, rz):
    root = bpy.data.objects.new(f"fig{ti}", None); C_WORLD.objects.link(root)
    root.location = (x, y, 0); root.rotation_euler = (0, 0, rz)
    pl = mat("plastic", (1, 1, 1), kind="plastic")
    def part(name, col, build):
        bm = bmesh.new(); build(bm)
        ob = bm_obj(f"{name}{ti}", bm, pl, smooth_sh=True, parent=root)
        ob.color = (*hexc(col), 1)
        try:
            ob.data.set_sharp_from_angle(angle=math.radians(35))
        except Exception:
            pass
        return ob
    def legs(bm):
        for s in (-1, 1):
            box(bm, (s * 0.049, 0.0, 0.062), (0.094, 0.10, 0.124), bevel=0.006)
            box(bm, (s * 0.049, -0.018, 0.016), (0.094, 0.135, 0.032), bevel=0.006)   # 腳掌往前
        box(bm, (0, 0, 0.142), (0.196, 0.10, 0.036), bevel=0.006)                    # 臀
    def torso(bm):
        r = bmesh.ops.create_cube(bm, size=1.0); vs = r["verts"]
        for v in vs:
            v.co.x *= (0.196 if v.co.z < 0 else 0.15); v.co.y *= 0.10; v.co.z *= 0.16
            v.co.z += 0.24
        bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=0.006, segments=2, affect="EDGES")
        for s in (-1, 1):   # 手臂（往下、稍微往前）
            vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
            bmesh.ops.scale(bm, vec=Vector((0.052, 0.06, 0.135)), verts=vs)
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(s * 0.12, 3, "Y") @ Matrix.Rotation(-0.25, 3, "X"), verts=vs)
            bmesh.ops.translate(bm, vec=Vector((s * 0.112, -0.012, 0.255)), verts=vs)
    def skin(bm):
        cyl(bm, (0, 0, 0.330), 0.035, 0.035, 0.022, seg=20)        # 脖子
        cyl(bm, (0, 0, 0.395), 0.061, 0.061, 0.11, seg=28)          # 頭
        cyl(bm, (0, 0, 0.460), 0.037, 0.037, 0.022, seg=20)         # 頭頂凸點
        for s in (-1, 1):   # 手（C 形簡化成短圓柱，朝前）
            res = bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=0.026, radius2=0.026, depth=0.05)
            bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2 - 0.4, 3, "X"), verts=res["verts"])
            bmesh.ops.translate(bm, vec=Vector((s * 0.122, -0.06, 0.185)), verts=res["verts"])
    part("figlegs", "#1b2a34", legs)
    part("figtorso", "#c4281c", torso)
    part("figskin", "#f5cd2f", skin)
    # 臉（兩眼一嘴：黑色小圓點，浮在頭表面外 2 mm）
    face = mat("face", hexc("#111111"), rough=0.4)
    bm = bmesh.new()
    for ex in (-0.022, 0.022):
        res = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.008, radius2=0.008, depth=0.004)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=res["verts"])
        bmesh.ops.translate(bm, vec=Vector((ex, -0.063, 0.41)), verts=res["verts"])
    box(bm, (0, -0.0625, 0.383), (0.03, 0.004, 0.006), bevel=0.0015, seg=1)   # 嘴
    bm_obj(f"figface{ti}", bm, face, parent=root)
    # 碰撞用的隱形盒子（被碎塊打到不會穿過去）
    px = bpy.data.objects.new(f"figcol{ti}", bpy.data.meshes.new(f"figcol{ti}"))
    bm = bmesh.new(); box(bm, (0, 0, 0), (0.2, 0.12, 0.47)); bm.to_mesh(px.data); bm.free()
    px.location = (x, y, 0.235); px.rotation_euler = (0, 0, rz); px.hide_render = True
    C_WORLD.objects.link(px)
    return px


# ---------- 擺錘：三輪同一個幾何，只差質量 ----------
BALL_LOOK = [   # (材質名, 顏色, 粗糙度, 金屬, kind)：越重看起來越「實」
    ("ball_plastic", "#e8742a", 0.35, 0.0, "plastic"),
    ("ball_alu", "#c6cad0", 0.3, 1.0, "steel"),
    ("ball_steel", "#9a9ea5", 0.3, 1.0, "steel"),
]


def ball_pos(x0, th):
    return Vector((x0, YP + L_PEND * math.sin(th), HP - L_PEND * math.cos(th)))


def build_ball(ti):
    x0 = TOWER_X[ti]
    arm = bpy.data.objects.new(f"arm{ti}", None); C_WORLD.objects.link(arm)
    arm.location = (x0, YP, HP)
    chainm = mat("chain", hexc("#8a8d93"), rough=0.3, metal=1.0, kind="steel")
    bm = bmesh.new()
    rr = 0.03
    link_len = rr * 9
    n = int((L_PEND - BALL_R * 1.35) / link_len) + 1
    for i in range(n):
        zc = -link_len / 2 - i * link_len
        vs = torus_verts(bm, link_len * 0.6, rr, seg=14, rseg=6)
        bmesh.ops.scale(bm, vec=Vector((0.58, 1.0, 1.0)), verts=vs)
        m_ = Matrix.Rotation(math.pi / 2, 3, "X")
        if i % 2:
            m_ = Matrix.Rotation(math.pi / 2, 3, "Z") @ m_
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=m_, verts=vs)
        bmesh.ops.translate(bm, vec=Vector((0, 0, zc)), verts=vs)
    bm_obj(f"chain{ti}", bm, chainm, smooth_sh=True, parent=arm)
    nm, col, rough, metal, kind = BALL_LOOK[ti]
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=56, v_segments=28, radius=BALL_R)
    ball = bm_obj(f"ball{ti}", bm, mat(nm, hexc(col), rough=rough, metal=metal, kind=kind), smooth_sh=True)
    ball.color = (*hexc(col), 1)
    bm = bmesh.new()
    cyl(bm, (0, 0, BALL_R * 1.02), BALL_R * 0.24, BALL_R * 0.2, BALL_R * 0.16, seg=24)
    vs = torus_verts(bm, BALL_R * 0.13, BALL_R * 0.04, seg=16, rseg=8)
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector((0, 0, BALL_R * 1.26)), verts=vs)
    vs = torus_verts(bm, BALL_R * 1.0, BALL_R * 0.022, seg=72, rseg=6)   # 焊道／分模線
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(0.35, 3, "Y"), verts=vs)
    bm_obj(f"ballhw{ti}", bm, mat("steel_dark", hexc("#8d9097"), rough=0.32, metal=1.0, kind="steel"), smooth_sh=True, parent=ball)
    ball.location = ball_pos(x0, TH0)
    ball.rotation_euler = (TH0, 0, 0)
    dt_ = arm.constraints.new("DAMPED_TRACK"); dt_.target = ball; dt_.track_axis = "TRACK_NEGATIVE_Z"
    pv = bpy.data.objects.new(f"pivot_rb{ti}", bpy.data.meshes.new(f"pivot_rb{ti}"))
    bm = bmesh.new(); box(bm, (0, 0, 0), (0.2, 0.2, 0.2)); bm.to_mesh(pv.data); bm.free()
    pv.location = (x0, YP, HP + 0.6); pv.hide_render = True
    C_WORLD.objects.link(pv)
    return ball, pv


t0 = time.time()
BRICK_ME = brick_meshes()
floor = build_studio()
for ti, x0 in enumerate(TOWER_X):
    build_tower(ti, x0)
FIG = [build_minifig(ti, x0 - 1.9, -2.5, -0.42) for ti, x0 in enumerate(TOWER_X)]
BALLS, PIVOTS = zip(*[build_ball(ti) for ti in range(3)])

# ---------- 剛體 ----------
sc.frame_set(1)
with bpy.context.temp_override(scene=sc):
    bpy.ops.rigidbody.world_add()
rbw = sc.rigidbody_world
rbw.substeps_per_frame = P.get("substeps", 6)     # 48 格 × 6 = 288 Hz（v1 是 24 × 10 = 240 Hz）
rbw.solver_iterations = P.get("iters", 20)
rbw.point_cache.frame_start = 1
rbw.point_cache.frame_end = SIM_END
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


add_rb(BRICKS, "ACTIVE")
for o in BRICKS:
    rb = o.rigid_body
    rb.collision_shape = "BOX"
    rb.mass = 0.3
    rb.friction = P.get("fric", 0.9)          # 塑膠積木互相卡住、不要滑來滑去
    rb.restitution = P.get("rest", 0.04)      # 低彈性：不要像橡膠
    rb.linear_damping = 0.08
    rb.angular_damping = P.get("adamp", 0.3)
    rb.use_deactivation = True
    rb.use_start_deactivated = True
    rb.deactivate_linear_velocity = 0.08
    rb.deactivate_angular_velocity = 0.12
add_rb([floor] + list(FIG), "PASSIVE")
for o in [floor] + list(FIG):
    o.rigid_body.collision_shape = "BOX"; o.rigid_body.friction = 0.95; o.rigid_body.restitution = 0.02
add_rb(list(BALLS), "ACTIVE")
add_rb(list(PIVOTS), "PASSIVE")
for ti, (o, pv) in enumerate(zip(BALLS, PIVOTS)):
    rb = o.rigid_body
    rb.collision_shape = "SPHERE"
    rb.mass = MASSES[ti]
    rb.friction = 0.4
    rb.restitution = 0.1
    rb.linear_damping = 0.02       # 阻尼和質量無關 → 三顆球撞擊前的擺盪完全一樣
    rb.angular_damping = 0.02
    rb.use_deactivation = False
    pv.rigid_body.collision_collections[0] = False
    pv.rigid_body.collision_collections[19] = True
    c = bpy.data.objects.new(f"hinge{o.name}", None); c.location = (TOWER_X[ti], YP, HP)
    sc.collection.objects.link(c)
    with bpy.context.temp_override(object=c, active_object=c, selected_objects=[c]):
        bpy.ops.rigidbody.constraint_add(type="POINT")
    c.rigid_body_constraint.object1 = pv
    c.rigid_body_constraint.object2 = o

# ---------- 燈光／世界 ----------
world = bpy.data.worlds.new("studio"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
e[0].position, e[0].color = 0.45, (*hexc("#8f9296"), 1)
e[1].position, e[1].color = 0.9, (*hexc("#dfe2e6"), 1)
WL.new(sp.outputs["Z"], cr.inputs["Fac"]); WL.new(cr.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world", 0.6)
if P.get("fog", 0.003) > 0:
    vol = WN.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = P.get("fog", 0.003)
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
key.data.energy = P.get("sun", 4.0); key.data.angle = math.radians(9); key.data.color = (1.0, 0.96, 0.9)
key.rotation_euler = Vector((0.55, 0.45, -0.7)).to_track_quat("-Z", "Y").to_euler()
for i, x0 in enumerate(TOWER_X):
    area(f"soft{i}", (x0 - 7, -9, 10), (x0, 0, 2.5), (9, 6), 2200, (1.0, 0.98, 0.96))
    area(f"rim{i}", (x0 + 7, 6, 7), (x0, 0, 3), (5, 5), 900, (0.88, 0.93, 1.0), shadow=False)
    area(f"bgl{i}", (x0 + 6, 4, 10), (x0 + 12, 18, 5), (16, 9), P.get("bg_light", 3500), (1.0, 0.99, 0.97), shadow=False)   # 背板打亮

# ---------- 相機（每格由腳本擺，不打關鍵格） ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.clip_start = 0.1; cam.data.clip_end = 500
cam.data.sensor_fit = "AUTO"
sc.camera = cam
cam.data.dof.use_dof = P.get("dof", True)
FSTOP = P.get("fstop", 2.8 / SCALE)   # f/0.22：12.5 倍大的場景要這麼淺，景深才和實拍玩具 f/2.8 一樣
LENS_STD, LENS_LOW = P.get("lens", 90), P.get("lens_low", 85)


def std_pose(x0, k):
    """標準鏡位（三輪一模一樣，只差塔的位置）：側前方、長焦，k=0→1 慢慢推近 6%。"""
    t = Vector((x0 - 0.28, -1.39, 2.05))
    p0 = Vector((x0 - 11.0, -20.5, 3.3))
    p = t + (p0 - t) * lerp(1.0, 0.94, k)
    return p, t, LENS_STD


def low_pose(x0, k):
    """重播：低角度仰拍擊中點，k=0→1 很慢地往旁邊滑。"""
    t = Vector((x0 - 0.15, -1.0, lerp(2.35, 2.25, k)))
    p = Vector((x0 + lerp(2.4, 2.9, k), lerp(-8.2, -8.0, k), 0.4))
    return p, t, LENS_LOW


def handheld(u):
    return Vector((0.006 * math.sin(u * 2.6) + 0.003 * math.sin(u * 8.9 + 2),
                   0.004 * math.sin(u * 3.1 + 1),
                   0.005 * math.sin(u * 2.2 + 4) + 0.0025 * math.sin(u * 9.8)))


def shake(du, amp):   # du＝撞擊後輸出秒數
    if du < 0 or du > 0.7:
        return Vector((0, 0, 0))
    a = amp * math.exp(-du / 0.17)
    return Vector((a * math.sin(du * 70), a * 0.5 * math.sin(du * 89 + 1), a * math.cos(du * 79)))


def place_cam(p, t, lens, focus):
    cam.location = p
    cam.rotation_euler = (t - p).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    fwd = (t - p).normalized()
    cam.data.dof.focus_distance = max(0.5, (focus - p).dot(fwd))
    cam.data.dof.aperture_fstop = FSTOP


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
print("BUILD sec", round(time.time() - t0, 1))

# ---------- 先把整段模擬算完（每次都從第 1 格開始，結果固定），順便量球的軌跡 ----------
t1 = time.time()
BTRACK = [[] for _ in BALLS]          # 每個模擬格的球心
ACT = [[0] * (SIM_END + 1) for _ in BALLS]   # 每個模擬格每座塔「在動的積木」數
prev = [o.matrix_world.translation.copy() for o in BRICKS]
for f in range(1, SIM_END + 1):
    sc.frame_set(f)
    for i, b in enumerate(BALLS):
        BTRACK[i].append(b.matrix_world.translation.copy())
    for j, o in enumerate(BRICKS):
        q = o.matrix_world.translation
        if (q - prev[j]).length > 0.5 / SIM_FPS:       # 速度 > 0.5 m/s
            ACT[TOWER_OF[j]][f] += 1
        prev[j] = q.copy()
    if f % 96 == 0:
        print("SIM", f, round(time.time() - t1, 1), flush=True)
SIM_SEC = round(time.time() - t1, 1)
print("SIM sec", SIM_SEC, "frames", SIM_END)


def sim_t(f):   # 模擬格 → 模擬秒
    return (f - 1) / SIM_FPS


# 接觸點：球的正面到達塔正面（y = FACE_Y）的那一刻（撞擊前三顆球軌跡相同，用線性內插求精確時間）
CONTACT = []
for i, tr in enumerate(BALLS):
    tr = BTRACK[i]
    hit = None
    for k in range(1, len(tr)):
        if tr[k].y + BALL_R >= FACE_Y + GRID / 2:
            a = (FACE_Y + GRID / 2 - (tr[k - 1].y + BALL_R)) / max(1e-9, tr[k].y - tr[k - 1].y)
            a = max(0.0, min(1.0, a))
            pos = tr[k - 1].lerp(tr[k], a)
            v = (tr[k - 1] - tr[k - 2]).length * SIM_FPS if k >= 2 else 0
            hit = dict(sim_s=round(sim_t(k) + a / SIM_FPS, 4), center=[round(c, 3) for c in pos],
                       rel_to_tower=[round(pos.x - TOWER_X[i], 3), round(pos.y, 3), round(pos.z, 3)], speed_ms=round(v, 2))
            break
    if hit is None:   # 沒碰到正面（不該發生）：取 y 最大的那格
        k = max(range(len(tr)), key=lambda k: tr[k].y)
        hit = dict(sim_s=round(sim_t(k + 1), 4), center=[round(c, 3) for c in tr[k]], speed_ms=0, note="no face contact")
    CONTACT.append(hit)
print("CONTACT", json.dumps(CONTACT))

# 撞擊事件（給音效）：球速一個模擬格內突然改變 > 0.6 m/s
EVENTS = []
for i, tr in enumerate(BTRACK):
    last = -9
    for k in range(2, len(tr) - 1):
        v0 = (tr[k] - tr[k - 1]) * SIM_FPS
        v1 = (tr[k + 1] - tr[k]) * SIM_FPS
        dv = (v1 - v0).length - 9.81 / SIM_FPS
        if dv > 0.3 and sim_t(k + 1) - last > 0.3:
            EVENTS.append((i, round(sim_t(k + 1), 3), round(dv, 2), round(v0.length, 2)))
            last = sim_t(k + 1)

# ---------- 輸出時間 → 模擬時間（時間重映射） ----------
HIT_S = [c["sim_s"] for c in CONTACT]


def rp_rate(u):   # 重播段的速度（模擬秒／輸出秒）：0.25 倍 → 斜坡 → 真速
    if u < RP_SLOW:
        return SPEED * SLOWF
    return lerp(SPEED * SLOWF, SPEED, smooth((u - RP_SLOW) / RP_RAMP))


def rp_sim(u):    # 重播段 u 秒時的模擬時間（數值積分）
    s0 = HIT_S[2] - 0.2 * SPEED   # 玩具時間「撞擊前 0.2 秒」
    n = max(1, int(u * 600))
    h = u / n
    return s0 + sum(rp_rate((j + 0.5) * h) for j in range(n)) * h


SEG_T = []
acc = 0.0
for (nm, ti, ln) in SEG:
    SEG_T.append((nm, ti, acc, acc + ln))
    acc += ln


def omap(t):
    """輸出時間軸的格（24 格、可帶小數，從 1 起）→ (段名, 塔, 段內秒數 u, 模擬秒, 速度)。"""
    U = (t - 1) / FPS
    for (nm, ti, a, b) in SEG_T:
        if U < b - 1e-9 or nm == SEG_T[-1][0]:
            u = U - a
            if nm == "RP":
                return nm, ti, u, rp_sim(u), rp_rate(u)
            return nm, ti, u, S_START + u * SPEED, SPEED
    raise ValueError(t)


def out_frame_of(seg, s):
    """某段裡模擬秒 s 對應的輸出格（24 格時間軸）。"""
    for (nm, ti, a, b) in SEG_T:
        if nm != seg:
            continue
        if nm == "RP":
            lo, hi = 0.0, b - a
            if not (rp_sim(lo) <= s <= rp_sim(hi)):
                return None
            for _ in range(40):
                m = (lo + hi) / 2
                lo, hi = (m, hi) if rp_sim(m) < s else (lo, m)
            return round(1 + (a + lo) * FPS, 1)
        u = (s - S_START) / SPEED
        return round(1 + (a + u) * FPS, 1) if 0 <= u <= b - a else None


def cam_at(t):
    nm, ti, u, s, rate = omap(t)
    x0 = TOWER_X[ti]
    focus = Vector((x0, FACE_Y, HIT_Z))
    if nm == "RP":
        ln = SEG_T[-1][3] - SEG_T[-1][2]
        p, tg, lens = low_pose(x0, u / ln)
        k = smooth((u - RP_SLOW * 0.55) / (ln - RP_SLOW * 0.55 - 0.1))    # 爆開之後升回標準鏡位（約 1.8 秒）
        p1, t1_, l1 = std_pose(x0, 0.0)                                    # 最後一格＝第 1 格的鏡位（循環）
        p, tg, lens = p.lerp(p1, k), tg.lerp(t1_, k), lerp(lens, l1, k)
        hit_u = None
    else:
        a, b = [(x[2], x[3]) for x in SEG_T if x[0] == nm][0]
        p, tg, lens = std_pose(x0, u / (b - a))
        hit_u = (HIT_S[ti] - S_START) / SPEED
    if hit_u is not None:
        tg = tg + shake(u - hit_u, 0.012 * (1 + math.log10(MASSES[ti])))
    U = (t - 1) / FPS
    return p, tg + handheld(U), lens, focus, rate


def set_view(t):
    p, tg, lens, focus, rate = cam_at(t)
    place_cam(p, tg, lens, focus)
    return rate


# ---------- 回報：時間軸、接觸點、音效格 ----------
TL = []
for (nm, ti, a, b) in SEG_T:
    TL.append(dict(seg=nm, tower=ti, kg=MASSES[ti], out_frames=[int(round(a * FPS)) + 1, int(round(b * FPS))],
                   sim_s=[round(omap(1 + a * FPS)[3], 3), round(omap(b * FPS)[3], 3)]))
HIT_OUT = {nm: out_frame_of(nm, HIT_S[ti]) for (nm, ti, a, b) in SEG_T}
SFX = []
for (i, s, dv, v) in EVENTS:
    for (nm, ti, a, b) in SEG_T:
        if ti == i:
            fo = out_frame_of(nm, s)
            if fo is not None:
                SFX.append(dict(seg=nm, out_frame=fo, sim_s=s, dv=dv, ball_speed=v))
DEBRIS = {}
for (nm, ti, a, b) in SEG_T:
    rows = []
    for fo in range(int(round(a * FPS)) + 1, int(round(b * FPS)) + 1):
        sf = 1 + omap(fo)[3] * SIM_FPS
        rows.append((fo, ACT[ti][min(SIM_END, int(round(sf)))]))
    DEBRIS[nm] = rows
DISP = [0, 0, 0]
for j, o in enumerate(BRICKS):   # 模擬結束時離開原位 > 0.3 m 的積木（破壞程度）
    if (o.matrix_world.translation - Vector(o.get("p0", (0, 0, 0)))).length > 0.3:
        DISP[TOWER_OF[j]] += 1
STATS["displaced_end"] = DISP
STATS["bricks_per_tower"] = [TOWER_OF.count(i) for i in range(3)]
STATS["sim_sec"] = SIM_SEC
STATS["sim_frames"] = SIM_END
STATS["sim_fps"] = SIM_FPS
STATS["substeps"] = rbw.substeps_per_frame
print("STATS", json.dumps(STATS))
print("TIMELINE", json.dumps(TL))
print("HIT_OUT", json.dumps(HIT_OUT))
print("SFX", json.dumps(SFX))
json.dump({"stats": STATS, "timeline": TL, "contact": CONTACT, "hit_out_frame": HIT_OUT, "sfx": SFX,
           "debris_active": {k: v[::4] for k, v in DEBRIS.items()}, "masses": MASSES,
           "pendulum": dict(L=L_PEND, pivot_z=HP, pivot_y=round(YP, 4), th0=TH0, ball_r=BALL_R, hit_z=HIT_Z)},
          open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "phys_wrecking_v2.blend"))
if P.get("sim_only"):
    print("DONE"); sys.exit(0)

r.image_settings.file_format = "PNG"
if P.get("anim"):   # 60 格輸出：見 _smooth.py；每個輸出格先算模擬格（重映射），相機照輸出時間擺
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _smooth
    ofps = P.get("out_fps", FPS)
    _smooth.blur(sc, P.get("blur", False))
    for i, t in _smooth.out_times(F0, F1, FPS, ofps):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path) and P.get("resume", True):
            continue
        nm, ti, u, s, rate = omap(t)
        _smooth.goto(sc, 1 + s * SIM_FPS)
        rate = set_view(t)
        if P.get("blur"):   # 180° 快門＝半個輸出格；換算成模擬格（快動作模糊多、慢動作模糊少）
            try:
                sc.render.motion_blur_shutter = min(2.0, 0.5 * rate * SIM_FPS / ofps)
            except Exception as ex:
                print("shutter", ex)
        r.filepath = path
        ts = time.time()
        bpy.ops.render.render(write_still=True)
        print("RENDER", i, round(t, 2), nm, round(s, 3), round(time.time() - ts, 2), flush=True)
else:
    for fr in sorted(P.get("preview_frames", [OUT_END])):
        nm, ti, u, s, rate = omap(fr)
        sf = 1 + s * SIM_FPS
        sc.frame_set(int(math.floor(sf)), subframe=sf - math.floor(sf))
        set_view(fr)
        r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png")
        ts = time.time()
        bpy.ops.render.render(write_still=True)
        print("RENDER", fr, nm, round(s, 3), round(time.time() - ts, 2), flush=True)
print("DONE")
