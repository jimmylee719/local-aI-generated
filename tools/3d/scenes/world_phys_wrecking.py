"""破壞球 vs 積木塔：10 kg → 500 kg → 20,000 kg 三回合漸強破壞（頻道 A 物理模擬樣片 a1）。
全程式生成：寫實灰色攝影棚（無接縫弧形背板＋略帶污漬的地面）、三座同規格的細高積木塔
（每座 45 層 × 12 塊 2x4 積木，倒角＋凸點、交錯疊砌）、三組鏈條＋帶刮痕的鋼球。
積木是 Blender 剛體（Bullet），球是「動畫剛體」（kinematic）：擺盪角度由腳本自己積分單擺算出
（含碰撞時的彈回／穿過時的阻力），撞擊時機完全可控、每次重跑結果相同。
Round 3 撞擊前把 rigidbody_world.time_scale 平滑降到 0.2 做慢動作，球的擺盪也用同一條「模擬時間」。
渲染前一律從第 1 格依序 frame_set 到要渲的最後一格把模擬算完（記憶體 point cache），再渲指定格。
骨架沿用 world_cat_street.py（params.json、coll()、bmesh、相機 + target、EEVEE + AgX + Bloom、preview_frames、逐格 f%04d.png 跳過已存在、stats.json）。
用法：Blender -b --factory-startup -noaudio -P world_phys_wrecking.py -- params.json outdir
params: w h samples frames[f0,f1] anim preview_frames pct raytrace resume save_blend layers lens fog slow sim_only clay(灰模版)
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
FPS = 24
sc.render.fps = FPS
END = 840
F0, F1 = P.get("frames", [1, END])
sc.frame_start, sc.frame_end = 1, END
STATS = {}

# 時間軸（格）
T = {"r1": 30, "r1_rel": 70, "w1": 250, "r2": 275, "r2_rel": 315, "w2": 540, "r3": 565,
     "r3_rel": 735, "slow0": 782, "slow1": 800, "end": END}
T.update(P.get("timeline", {}))
SLOW = P.get("slow", 0.25)

# 積木尺寸（2x4 積木放大 12.5 倍）
BL, BW, BH = 0.4, 0.2, 0.12
NX, NY = 3, 4                     # 偶數層沿 X 3 塊 × 4 排（1.2 × 0.8 m）；奇數層轉 90°：6 × 2
LAYERS = P.get("layers", 45)
TW, TD = NX * BL, NY * BW
TOP = LAYERS * BH
TOWER_X = [-16.0, 0.0, 16.0]
HP = 11.5                         # 鏈條樞軸高度（畫面外）
GRID = 0.004                      # 積木之間的細縫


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
                for j in range(2):
                    cells.append((x, -TD / 2 + BL / 2 + j * BL, math.pi / 2, "full"))
            else:
                cells.append((x, -TD / 2 + BW / 2, math.pi / 2, "half"))
                cells.append((x, 0.0, math.pi / 2, "full"))
                cells.append((x, TD / 2 - BW / 2, math.pi / 2, "half"))
    return cells


def build_tower(ti, x0):
    rnd = random.Random(100 + ti)
    n = 0
    for k in range(LAYERS):
        z = BH / 2 + k * BH
        for (x, y, rz, kd) in layer_cells(k, x0):
            me_body, me_stud = BRICK_ME[kd]
            ob = bpy.data.objects.new(f"b{ti}_{n}", me_body)
            ob.location = (x, y, z); ob.rotation_euler = (0, 0, rz)
            ob.color = (*rnd.choices(PALETTE, WEIGHTS)[0], 1)
            C_BRICK.objects.link(ob)
            st = bpy.data.objects.new(f"s{ti}_{n}", me_stud)
            st.parent = ob; st.color = ob.color
            C_WORLD.objects.link(st)
            BRICKS.append(ob)
            stat("faces", len(me_body.polygons) + len(me_stud.polygons))
            n += 1
    stat("bricks", n)


# ---------- 擺盪：自己積分單擺，用「模擬時間」 ----------
G = 9.81


def sim_time_table():
    ts, s, scale = {}, 0.0, {}
    for f in range(1, END + 2):
        k = smooth((f - T["slow0"]) / max(1, T["slow1"] - T["slow0"]))
        scale[f] = lerp(1.0, SLOW, k)
    for f in range(1, END + 2):
        ts[f] = s
        s += scale[f] / FPS
    return ts, scale


ST, SCALE = sim_time_table()


def hz(L):   # 樞軸在 HP、擺到最低點的球心高度 = HP - L
    return HP - L


ROUNDS = [   # 撞擊高度：R1 塔頂角、R2 塔身中段、R3 塔身上 2/3
    dict(name="R1", kg=10, damp_ball=0.35, L=HP - (TOP - 0.1), r=0.3, th0=-0.4, yp=-0.62, rel=T["r1_rel"], mode="bounce", k=900.0, damp=0.3),
    dict(name="R2", kg=500, L=HP - 2.9, r=0.8, th0=-0.95, yp=0.0, rel=T["r2_rel"], mode="through", c=2.0, damp=0.9),
    dict(name="R3", kg=20000, L=HP - 3.3, r=1.5, th0=-2.0, lift=-0.75, yp=0.0, rel=T["r3_rel"], mode="through", c=0.3, damp=0.7),
]


def integrate(R):
    s_rel = ST[R["rel"]]
    dt = 1 / 4800
    th, om = R["th0"], 0.0
    face = -TD / 2
    out = [(s_rel, th)]
    s = s_rel
    s_end = ST[END + 1] + 0.1
    hit = None
    while s < s_end:
        acc = -(G / R["L"]) * math.sin(th)
        yb = R["yp"] + R["L"] * math.sin(th)
        front = yb + R["r"]
        inside = (front > face) and (yb - R["r"] < TD / 2 + 0.6)
        if inside and hit is None:
            hit = s
        if R["mode"] == "bounce":
            pen = front - face
            if pen > 0:
                acc += -R["k"] * pen / R["L"] - (6.0 * om if om > 0 else 0)
            acc += -R["damp"] * om
        else:
            if inside and om > 0:
                acc += -R["c"] * om
            if hit is not None and s - hit > 0.3:
                acc += -R["damp"] * om
        om += acc * dt
        th += om * dt
        s += dt
        if s - out[-1][0] >= 1 / 480:
            out.append((s, th))
    R["hit_s"] = hit
    return out


def sample(tab, s):
    if s <= tab[0][0]:
        return tab[0][1]
    lo, hi = 0, len(tab) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if tab[m][0] <= s:
            lo = m
        else:
            hi = m
    a, b = tab[lo], tab[hi]
    t = (s - a[0]) / max(1e-9, b[0] - a[0])
    return a[1] + (b[1] - a[1]) * t


def frame_of_sim(s):
    for f in range(1, END + 1):
        if ST[f + 1] > s:
            return f + (s - ST[f]) / max(1e-9, ST[f + 1] - ST[f])
    return END


# ---------- 攝影棚 ----------
def build_studio():
    flm = mat("floor", hexc("#8e9094"), rough=0.55, kind="floor")
    bm = bmesh.new(); box(bm, (0, 0, 0), (300, 60, 1.0))   # 剛體 BOX 以原點為中心 → 物件原點放在盒子中心
    fl = bm_obj("floor", bm, flm); fl.location = (0, 0, -0.5)
    # 無接縫弧形背板（地面在 y=18 往上彎成牆）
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


def build_ball(ti, R):
    x0 = TOWER_X[ti]
    arm = bpy.data.objects.new(f"arm{ti}", None); C_WORLD.objects.link(arm)
    arm.location = (x0, R["yp"], HP)
    steel = mat("steel", hexc("#b9bcc2"), rough=0.2, metal=1.0, kind="steel")
    chainm = mat("chain", hexc("#8a8d93"), rough=0.3, metal=1.0, kind="steel_c")
    bm = bmesh.new()
    rr = [0.02, 0.032, 0.05][ti]
    link_len = rr * 9
    n = int((R["L"] - R["r"] * 1.35) / link_len) + 1
    for i in range(n):
        zc = -link_len / 2 - i * link_len
        vs = torus_verts(bm, link_len * 0.6, rr, seg=14, rseg=6)
        bmesh.ops.scale(bm, vec=Vector((0.58, 1.0, 1.0)), verts=vs)   # 拉長的環（長軸 y）
        m_ = Matrix.Rotation(math.pi / 2, 3, "X")                        # 長軸轉成直立
        if i % 2:
            m_ = Matrix.Rotation(math.pi / 2, 3, "Z") @ m_
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=m_, verts=vs)
        bmesh.ops.translate(bm, vec=Vector((0, 0, zc)), verts=vs)
    bm_obj(f"chain{ti}", bm, chainm, smooth_sh=True, parent=arm)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=56, v_segments=28, radius=R["r"])
    ball = bm_obj(f"ball{ti}", bm, steel, smooth_sh=True)
    bm = bmesh.new()
    cyl(bm, (0, 0, R["r"] * 1.02), R["r"] * 0.24, R["r"] * 0.2, R["r"] * 0.16, seg=24)
    vs = torus_verts(bm, R["r"] * 0.13, R["r"] * 0.04, seg=16, rseg=8)
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
    bmesh.ops.translate(bm, vec=Vector((0, 0, R["r"] * 1.26)), verts=vs)
    vs = torus_verts(bm, R["r"] * 1.0, R["r"] * 0.022, seg=72, rseg=6)   # 焊道
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(0.35, 3, "Y"), verts=vs)
    bm_obj(f"ballhw{ti}", bm, mat("steel_dark", hexc("#8d9097"), rough=0.32, metal=1.0, kind="steel"), smooth_sh=True, parent=ball)
    tab = integrate(R)   # 只用來估撞擊格（相機、音效對時）；真正的擺盪交給剛體＋鉸鏈約束
    def put(th, f=None):
        ball.location = (x0, R["yp"] + R["L"] * math.sin(th), HP - R["L"] * math.cos(th))
        ball.rotation_euler = (th, 0, 0)
        if f is not None:
            ball.keyframe_insert("location", frame=f); ball.keyframe_insert("rotation_euler", index=0, frame=f)
    if "lift" in R:   # 巨球：吊車慢慢把它拉高到釋放角度（釋放前是動畫剛體）
        f0, f1 = T["r3"] - 10, R["rel"] - 14
        for f in range(f0, f1 + 1, 2):
            put(lerp(R["lift"], R["th0"], smooth((f - f0) / (f1 - f0))), f)
    put(R["th0"])
    dt_ = arm.constraints.new("DAMPED_TRACK"); dt_.target = ball; dt_.track_axis = "TRACK_NEGATIVE_Z"
    pv = bpy.data.objects.new(f"pivot_rb{ti}", bpy.data.meshes.new(f"pivot_rb{ti}"))
    bm = bmesh.new(); box(bm, (0, 0, 0), (0.2, 0.2, 0.2)); bm.to_mesh(pv.data); bm.free()
    pv.location = (x0, R["yp"], HP + 0.6); pv.hide_render = True
    C_WORLD.objects.link(pv)
    R["pivot_rb"] = pv
    R["hit_f"] = round(frame_of_sim(R["hit_s"]), 1) if R["hit_s"] else None
    print(R["name"], "L", round(R["L"], 2), "hit frame", R["hit_f"])
    return ball


t0 = time.time()
BRICK_ME = brick_meshes()
floor = build_studio()
for ti, x0 in enumerate(TOWER_X):
    build_tower(ti, x0)
BALLS = [build_ball(ti, R) for ti, R in enumerate(ROUNDS)]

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


add_rb(BRICKS, "ACTIVE")
for o in BRICKS:
    rb = o.rigid_body
    rb.collision_shape = "BOX"
    rb.mass = 0.3
    rb.friction = 0.7
    rb.restitution = 0.15
    rb.linear_damping = 0.06
    rb.angular_damping = 0.12
    rb.use_deactivation = True
    rb.use_start_deactivated = P.get("start_deact", True)
    rb.deactivate_linear_velocity = 0.05
    rb.deactivate_angular_velocity = 0.08
    if P.get("margin") is not None:
        rb.use_margin = True
        rb.collision_margin = P["margin"]
add_rb([floor], "PASSIVE")
floor.rigid_body.collision_shape = "BOX"; floor.rigid_body.friction = 0.75; floor.rigid_body.restitution = 0.35
# 球是真的剛體（質量＝字卡上的數字），用鉸鏈（POINT 約束）掛在樞軸上；釋放前用 kinematic 固定住
add_rb(BALLS, "ACTIVE")
add_rb([R["pivot_rb"] for R in ROUNDS], "PASSIVE")
for o, R in zip(BALLS, ROUNDS):
    rb = o.rigid_body
    rb.collision_shape = "SPHERE"
    rb.mass = R["kg"]
    rb.friction = 0.4
    rb.restitution = 0.15
    rb.linear_damping = R.get("damp_ball", 0.0)
    rb.angular_damping = 0.02 + R.get("damp_ball", 0.0)
    rb.use_deactivation = False
    rb.kinematic = True; rb.keyframe_insert("kinematic", frame=1); rb.keyframe_insert("kinematic", frame=R["rel"])
    rb.kinematic = False; rb.keyframe_insert("kinematic", frame=R["rel"] + 1)
    R["pivot_rb"].rigid_body.collision_collections[0] = False
    R["pivot_rb"].rigid_body.collision_collections[19] = True
    c = bpy.data.objects.new(f"hinge{o.name}", None); c.location = (o.location.x, R["yp"], HP)
    sc.collection.objects.link(c)
    with bpy.context.temp_override(object=c, active_object=c, selected_objects=[c]):
        bpy.ops.rigidbody.constraint_add(type="POINT")
    c.rigid_body_constraint.object1 = R["pivot_rb"]
    c.rigid_body_constraint.object2 = o
for f in range(1, END + 1):
    rbw.time_scale = SCALE[f]
    rbw.keyframe_insert("time_scale", frame=f)

# ---------- 燈光／世界（大面積柔光＋方向主光＋淡淡空氣感） ----------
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
    area(f"soft{i}", (x0 - 6, -9, 10), (x0, 0, 2.5), (9, 6), 2200, (1.0, 0.98, 0.96))
    area(f"rim{i}", (x0 + 7, 6, 7), (x0, 0, 3), (5, 5), 900, (0.88, 0.93, 1.0), shadow=False)

# ---------- 相機 ----------
LENS = P.get("lens", 40)
ZOOM = LENS / 26.0                # 位置以 26mm 寫，換焦段時等比例拉遠
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.lens = LENS
cam.data.clip_start = 0.1; cam.data.clip_end = 500
tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
sc.camera = cam
cam.data.dof.use_dof = P.get("dof", True)
cam.data.dof.focus_object = tgt

HIT = [R["hit_f"] or 100 for R in ROUNDS]


def orbit(x0, ang, rad, h, ty=0.0, tz=2.0):
    return (Vector((x0 + rad * math.cos(ang), ty + rad * math.sin(ang), h)), Vector((x0, ty, tz)))


def shake(f, fh, amp):
    d = f - fh
    if d < 0 or d > 16:
        return Vector((0, 0, 0))
    a = amp * math.exp(-d / 4.0)
    return Vector((a * math.sin(d * 2.9), a * 0.5 * math.sin(d * 3.7 + 1), a * math.cos(d * 3.3)))


def handheld(f):
    return Vector((0.012 * math.sin(f * 0.11) + 0.006 * math.sin(f * 0.37 + 2),
                   0.008 * math.sin(f * 0.13 + 1),
                   0.01 * math.sin(f * 0.09 + 4) + 0.005 * math.sin(f * 0.41)))


TM = TOP * 0.55


def cam_at(f):
    X1, X2, X3 = TOWER_X
    if f < T["r1"]:   # 開場：斜看三座塔
        k = smooth((f - 1) / (T["r1"] - 1))
        p0, t0_ = Vector((X1 - 11, -12, 7.5)), Vector((X1 + 6, 2, 3.2))
        p1, t1_ = Vector((X1 - 8, -9.5, 6.0)), Vector((X1 + 2, 0, 3.4))
        return p0.lerp(p1, k), t0_.lerp(t1_, k)
    if f < T["w1"]:   # Round 1：推近塔頂，撞擊後慢慢繞
        h = HIT[0]
        a = smooth((f - T["r1"]) / max(1, h - T["r1"]))
        p, t = orbit(X1, lerp(-2.35, -2.15, a), lerp(8.0, 5.0, a), lerp(5.6, 5.4, a), ty=-0.6, tz=lerp(3.6, 4.6, a))
        if f > h:
            b = smooth((f - h) / max(1, T["w1"] - h))
            p, t = orbit(X1, lerp(-2.15, -1.6, b), lerp(5.0, 6.2, b), lerp(5.4, 4.2, b), ty=-0.4, tz=lerp(4.6, 3.2, b))
        return p + shake(f, h, 0.03), t
    if f < T["r2"]:   # 甩鏡到第二座
        k = smooth((f - T["w1"]) / (T["r2"] - T["w1"]))
        pa, ta = orbit(X1, -1.6, 6.2, 4.2, ty=-0.4, tz=3.2)
        pb, tb = orbit(X2, -2.3, 9.5, 4.0, ty=-1.8, tz=3.4)
        return pa.lerp(pb, k), ta.lerp(tb, k)
    if f < T["w2"]:   # Round 2
        h = HIT[1]
        a = smooth((f - T["r2"]) / max(1, h - T["r2"]))
        p, t = orbit(X2, lerp(-2.3, -2.1, a), lerp(9.5, 7.6, a), lerp(4.0, 3.4, a), ty=lerp(-1.8, -0.4, a), tz=lerp(3.4, 3.0, a))
        if f > h:
            b = smooth((f - h) / max(1, T["w2"] - h))
            p, t = orbit(X2, lerp(-2.1, -1.0, b), lerp(7.6, 8.6, b), lerp(3.4, 4.6, b), ty=-0.4, tz=lerp(3.0, 1.8, b))
        return p + shake(f, h, 0.07), t
    if f < T["r3"]:
        k = smooth((f - T["w2"]) / (T["r3"] - T["w2"]))
        pa, ta = orbit(X2, -1.0, 8.6, 4.6, ty=-0.4, tz=1.8)
        pb, tb = Vector((X3 - 7.0, -9.5, 1.6)), Vector((X3, -3.0, 5.2))
        return pa.lerp(pb, k), ta.lerp(tb, k)
    h = HIT[2]
    if f < T["r3_rel"]:   # 仰拍巨球 → 拉開
        k = smooth((f - T["r3"]) / (T["r3_rel"] - T["r3"]))
        p = Vector((X3 - 7.0, -9.5, 1.6)).lerp(Vector((X3 - 10.0, -10.0, 3.6)), k)
        t = Vector((X3, -3.0, 5.2)).lerp(Vector((X3 - 0.4, -2.2, 4.4)), k)
        return p, t
    if f < h:   # 球擺下來：推近
        k = smooth((f - T["r3_rel"]) / max(1, h - T["r3_rel"]))
        p = Vector((X3 - 10.0, -10.0, 3.6)).lerp(Vector((X3 - 6.4, -4.6, 3.0)), k)
        t = Vector((X3 - 0.4, -2.2, 4.4)).lerp(Vector((X3, -0.3, 3.3)), k)
        return p, t
    b = (f - h) / max(1, END - h)   # 撞擊後：慢動作環繞
    ang0 = math.atan2(-4.6, -6.4)
    ang = ang0 + 1.0 * smooth(b) + 0.25 * b
    rad = lerp(7.9, 8.8, smooth(b))
    p = Vector((X3 + rad * math.cos(ang), rad * math.sin(ang), lerp(3.0, 3.8, smooth(b))))
    t = Vector((X3, lerp(-0.3, 1.8, smooth(b)), lerp(3.3, 2.6, b)))
    return p + shake(f, h, 0.1), t


for f in range(1, END + 1):
    p, t = cam_at(f)
    p = t + (p - t) * ZOOM + handheld(f)
    p.z = max(p.z, 0.35)
    cam.location = p; cam.keyframe_insert("location", frame=f)
    tgt.location = t; tgt.keyframe_insert("location", frame=f)
    d = (p - t).length   # 撞擊附近開大光圈（淺景深）
    near_hit = max(math.exp(-((f - hf) / 30.0) ** 2) for hf in HIT)
    cam.data.dof.aperture_fstop = lerp(5.6, 2.2, near_hit) * (d / 12.0)
    cam.data.dof.keyframe_insert("aperture_fstop", frame=f)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for attr, val in (("taa_render_samples", P.get("samples", 24)), ("use_raytracing", P.get("raytrace", True)),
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
print("BUILD sec", round(time.time() - t0, 1), "hits", HIT)

# ---------- 先把整段模擬算完（每次都從第 1 格開始，結果固定） ----------
Z0 = [o.location.z for o in BRICKS]
need = max([F1] + list(P.get("preview_frames", [])))
t1 = time.time()
for f in range(1, need + 1):
    sc.frame_set(f)
    if P.get("dbg") and f in (1, 2, 5, 10, 20, 40):
        print("DBG", f, [tuple(round(c, 3) for c in BRICKS[i].matrix_world.translation) for i in (0, 5, 300, 640)], flush=True)
    if f % 60 == 0:
        print("SIM", f, round(time.time() - t1, 1), flush=True)
SIM_SEC = round(time.time() - t1, 1)
print("SIM sec", SIM_SEC, "frames", need)
moved = sum(1 for o, z in zip(BRICKS, Z0) if abs(o.matrix_world.translation.z - z) > 0.05)
STATS["moved_bricks_at_%d" % need] = moved
far = 0
for o in BRICKS:
    p = o.matrix_world.translation
    if min(abs(p.x - x) for x in TOWER_X) > 12 or abs(p.y) > 14 or p.z < -1:
        far += 1
STATS["far_bricks_at_%d" % need] = far
STATS["sim_sec"] = SIM_SEC
STATS["sim_frames"] = need
print("STATS", json.dumps(STATS))
json.dump({"stats": STATS, "timeline": T, "hits": HIT}, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("save_blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "phys_wrecking.blend"))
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
