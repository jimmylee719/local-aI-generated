# 由 punch_shot.py 載入：材質、八角籠、燈光、鏡頭、特效、渲染
rnd = random.Random(7)


def col(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x < .04045 else ((x + .055) / 1.055)**2.4 for x in c) + (1,)


class NT:
    """少打字的節點小幫手。"""

    def __init__(self, m):
        m.use_nodes = True
        self.t = m.node_tree

    def n(self, kind, **k):
        x = self.t.nodes.new(kind)
        for a, b in k.items():
            setattr(x, a, b)
        return x

    def l(self, a, b):
        self.t.links.new(a, b)

    def math(self, op, a, b=None, clamp=False):
        x = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                x.inputs[i].default_value = v
            else:
                self.l(v, x.inputs[i])
        return x.outputs[0]

    def mix(self, blend, fac, a, b):
        x = self.n("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        for i, v in ((0, fac), (6, a), (7, b)):
            if isinstance(v, (int, float, tuple)):
                x.inputs[i].default_value = v
            else:
                self.l(v, x.inputs[i])
        return x.outputs[2]

    def dot(self, a, vec):
        x = self.n("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        self.l(a, x.inputs[0])
        x.inputs[1].default_value = Vector(vec).normalized()
        return x.outputs["Value"]

    def step(self, v, a, b):
        x = self.n("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        self.l(v, x.inputs[0])
        x.inputs[1].default_value, x.inputs[2].default_value = a, b
        return x.outputs[0]


KEY = (-.62, -.50, .80)                                            # 主光：攝影機左上方
RIML, RIMR = (-.85, .45, .30), (.85, .50, .28)                       # 輪廓光：左冷、右暖


def toon(m, base=None, alpha=None, shadow=(.36, .30, .55, 1), rim=1., lit=.97, soft=.025, cut=.36, shade=True, cast=True):
    """卡通材質：貼圖 × 三階明暗（暗部偏紫）＋左冷右暖輪廓光。base 是節點輸出或顏色。"""
    g = NT(m)
    out = next((x for x in g.t.nodes if x.type == "OUTPUT_MATERIAL"), None) or g.n("ShaderNodeOutputMaterial")
    c = base
    geo = g.n("ShaderNodeNewGeometry")
    if shade:
        k = g.step(g.dot(geo.outputs["Normal"], KEY), cut - soft, cut + soft)
        if cast:                                                     # 真的影子（手臂遮到臉、頭髮的影子）
            d = g.n("ShaderNodeBsdfDiffuse")
            s = g.n("ShaderNodeShaderToRGB")
            bw = g.n("ShaderNodeRGBToBW")
            g.l(d.outputs[0], s.inputs[0])
            g.l(s.outputs[0], bw.inputs[0])
            k = g.math("MULTIPLY", k, g.step(bw.outputs[0], .10, .16))
        deep = g.step(g.dot(geo.outputs["Normal"], KEY), -.62, -.50)
        sh = g.mix("MULTIPLY", 1., c, shadow)
        sh = g.mix("MIX", deep, g.mix("MULTIPLY", 1., sh, (.62, .60, .72, 1)), sh)
        c = g.mix("MIX", k, sh, g.mix("MULTIPLY", 1., c, (lit, lit, lit * .97, 1)))
    if rim:
        lw = g.n("ShaderNodeLayerWeight")
        lw.inputs[0].default_value = .5
        for d, cc in ((RIML, (.25, .62, 1.5, 1)), (RIMR, (1.7, .55, .20, 1))):
            r = g.math("MULTIPLY", g.step(lw.outputs["Facing"], .60, .68), g.step(g.dot(geo.outputs["Normal"], d), .42, .52))
            c = g.mix("ADD", g.math("MULTIPLY", r, .75 * rim), c, cc)
    em = g.n("ShaderNodeEmission")
    if isinstance(c, tuple):
        em.inputs[0].default_value = c
    else:
        g.l(c, em.inputs[0])
    sh = em.outputs[0]
    if alpha is not None:
        tr, mx = g.n("ShaderNodeBsdfTransparent"), g.n("ShaderNodeMixShader")
        g.l(alpha, mx.inputs[0])
        g.l(tr.outputs[0], mx.inputs[1])
        g.l(sh, mx.inputs[2])
        sh = mx.outputs[0]
    g.l(sh, out.inputs[0])


def mat(name, c, **k):
    m = bpy.data.materials.new(name)
    NT(m)
    for x in [x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED"]:
        m.node_tree.nodes.remove(x)
    toon(m, c, **k)
    return m


def glow(name, c, power=1., alpha=None):
    m = bpy.data.materials.new(name)
    g = NT(m)
    out = next(x for x in g.t.nodes if x.type == "OUTPUT_MATERIAL")
    em = g.n("ShaderNodeEmission")
    em.inputs[0].default_value, em.inputs[1].default_value = c, power
    g.l(em.outputs[0], out.inputs[0])
    return m, g, em, out


INK = glow("ink", (.006, .005, .012, 1))[0]
INK.use_backface_culling = True
INK.use_backface_culling_shadow = True                                # 不然描邊外殼會把整個人罩在影子裡


def ink(o, th, group=None):
    o.data.materials.append(INK)
    s = o.modifiers.new("ink", "SOLIDIFY")
    s.thickness, s.offset, s.use_flip_normals, s.use_rim = th, 1, True, False
    s.material_offset = len(o.data.materials) - 1


# ---------------------------------------------------------------- 角色
LOOK = {"hero": dict(cloth=None, hair=None), "foe": dict(cloth=(.13, .15, .21, 1), hair=(4.2, 1.15, .55, 1))}
for a, L in ((hero, LOOK['hero']), (foe, LOOK['foe'])):
    for m in a.mats:
        nt = m.node_tree
        tx = next((x for x in nt.nodes if x.type == "TEX_IMAGE"), None)   # VRM 匯入是「不受光」材質，沒有 Principled：直接抓貼圖
        if not tx:
            continue
        g = NT(m)
        c, al = tx.outputs["Color"], (None if any(k in m.name for k in ("Body_00", "Face_00_SKIN", "Bottoms", "Shoes", "Tops")) else tx.outputs["Alpha"])
        n = m.name
        eye = any(x in n for x in ("Eye", "FaceBrow", "FaceMouth"))
        if "Tops" in n and L["cloth"]:
            c = g.mix("MULTIPLY", 1., c, L["cloth"])
        if "HAIR" in n and L["hair"]:
            c = g.mix("ADD", 1., g.mix("MULTIPLY", 1., c, L["hair"]), (.06, .008, .004, 1))
        if eye:
            toon(m, c, al, shade=False, rim=0)
        elif "Face_00_SKIN" in n:
            toon(m, c, al, shadow=(.66, .42, .46, 1), rim=.5, cut=.02, cast=True)
        elif "SKIN" in n:
            toon(m, c, al, shadow=(.62, .38, .44, 1), rim=.8)
        elif "HAIR" in n:
            toon(m, c, al, shadow=(.45, .42, .62, 1), rim=1.)
        else:
            toon(m, c, al, shadow=(.42, .40, .66, 1), rim=.9)
        if al is not None and hasattr(m, "surface_render_method"):
            m.surface_render_method = "DITHERED"
    for k in ("Body", "Hair"):
        ink(a.mesh[k], .0032 if k == "Body" else .0024)


def mesh(name, vs, fs, m, smooth=False, parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in vs], [], fs)
    me.update()
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    if m:
        me.materials.append(m)
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o.parent = parent
    return o


def box(name, c, s, m, bevel=0., rot=None, seg=2):
    vs = [Vector((x * s[0] / 2, y * s[1] / 2, z * s[2] / 2)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    o = mesh(name, vs, fs, m)
    o.location = c
    if rot:
        o.rotation_euler = rot
    if bevel:
        b = o.modifiers.new("b", "BEVEL")
        b.width, b.segments = bevel, seg
        o.data.polygons.foreach_set("use_smooth", [True] * 6)
    return o


# ---- 露指拳套：蓋住手背和指根，跟著手掌骨
def glove(a, s, m, trim):
    x = 1 if s == "R" else -1
    H = a.H
    w, k = H[f"J_Bip_{s}_Hand"], H[f"J_Bip_{s}_Middle1"]
    arm = a.arm
    hb = f"J_Bip_{s}_Hand"

    def pad(name, c, size, mm, bev, sub=2):
        o = box(name, (0, 0, 0), size, mm, bev, seg=4)
        su = o.modifiers.new("s", "SUBSURF")
        su.levels = su.render_levels = sub
        o.parent, o.parent_type, o.parent_bone = arm, "BONE", hb
        bone = arm.data.bones[hb]
        rest = arm.matrix_world @ bone.matrix_local @ Matrix.Translation((0, bone.length, 0))
        o.matrix_parent_inverse = Matrix()
        o.matrix_basis = rest.inverted() @ arm.matrix_world @ Matrix.Translation(c)
        ink(o, .0032)
        return o
    y = (H[f"J_Bip_{s}_Index1"].y + H[f"J_Bip_{s}_Little1"].y) / 2
    pad("knuckle", (k.x + x * .004, y, k.z + .010), (.062, .094, .046), m, .02)
    pad("backhand", ((w.x + k.x) / 2, y, k.z + .004), (.066, .080, .044), m, .018)
    pad("cuff", (w.x - x * .008, w.y, w.z + .001), (.050, .068, .060), trim, .02)


BLK, RED, BLU = mat("glv_k", col("1d2030"), rim=1.2), mat("glv_r", col("c4202c")), mat("glv_b", col("2357c9"))
for s in "RL":
    glove(hero, s, BLU, mat("wrap", col("e8e6e0")))
    glove(foe, s, RED, mat("wrap2", col("23242e")))

# ---------------------------------------------------------------- 八角籠
RAD, CX = 4.3, .63
canvas = bpy.data.materials.new("canvas")
g = NT(canvas)
for x in [x for x in g.t.nodes if x.type == "BSDF_PRINCIPLED"]:
    g.t.nodes.remove(x)
tc = g.n("ShaderNodeTexCoord")
ln = g.n("ShaderNodeVectorMath", operation="LENGTH")
g.l(tc.outputs["Object"], ln.inputs[0])
r_ = ln.outputs["Value"]
ns = g.n("ShaderNodeTexNoise")
ns.inputs["Scale"].default_value = 1.6
ns.inputs["Detail"].default_value = 5
g.l(tc.outputs["Object"], ns.inputs["Vector"])
c = g.mix("MIX", g.step(ns.outputs[0], .40, .66), col("8fb3cc"), col("a9c9dc"))
ring = g.math("MULTIPLY", g.step(r_, 1.32, 1.335), g.math("SUBTRACT", 1., g.step(r_, 1.52, 1.535)))
c = g.mix("MIX", ring, c, col("20325c"))
c = g.mix("MIX", g.math("MULTIPLY", g.math("SUBTRACT", 1., g.step(r_, .92, .935)), .92), c, col("b3262f"))
c = g.mix("MULTIPLY", g.step(r_, 1.2, 4.6), c, (.20, .22, .38, 1))            # 光池：中央亮、外圍暗
toon(canvas, c, shadow=(.34, .33, .58, 1), rim=0, cut=-.9, cast=True)
floor = mesh("floor", [(8.5 * math.cos(math.pi / 4 * (i + .5)), 8.5 * math.sin(math.pi / 4 * (i + .5)), 0) for i in range(8)], [tuple(range(8))], canvas)
floor.location.x = CX

fence, g, em, out = glow("fence", col("0c0e1a"))
uv = g.n("ShaderNodeUVMap")
sp = g.n("ShaderNodeSeparateXYZ")
g.l(uv.outputs[0], sp.inputs[0])
f1 = g.math("PINGPONG", g.math("ADD", sp.outputs[0], sp.outputs[1]), .5)
f2 = g.math("PINGPONG", g.math("SUBTRACT", sp.outputs[0], sp.outputs[1]), .5)
wire = g.math("LESS_THAN", g.math("MINIMUM", f1, f2), .055)
tr, mx = g.n("ShaderNodeBsdfTransparent"), g.n("ShaderNodeMixShader")
g.l(wire, mx.inputs[0])
g.l(tr.outputs[0], mx.inputs[1])
g.l(em.outputs[0], mx.inputs[2])
g.l(mx.outputs[0], out.inputs[0])
fence.surface_render_method = "DITHERED"
PAD, PADR = mat("pad", col("171a2b"), rim=1.1), mat("padr", col("b01e2a"), rim=.6)
for i in range(8):
    a0, a1 = math.pi / 4 * (i + .5), math.pi / 4 * (i + 1.5)
    p, q = (Vector((CX + RAD * math.cos(a), RAD * math.sin(a), 0)) for a in (a0, a1))
    mid = (p + q) / 2
    if mid.y < -1.2:                                                 # 攝影機那側不架籠子
        continue
    L = (q - p).length
    o = mesh("fence", [p + V((0, 0, .1)), q + V((0, 0, .1)), q + V((0, 0, 1.72)), p + V((0, 0, 1.72))], [(0, 1, 2, 3)], fence)
    u = o.data.uv_layers.new(name="UVMap")
    for k, xy in enumerate(((0, 0), (L / .11, 0), (L / .11, 1.62 / .11), (0, 1.62 / .11))):
        u.data[k].uv = xy
    ang = math.atan2((q - p).y, (q - p).x)
    box("rail", mid + V((0, 0, 1.76)), (L, .13, .13), PAD, .05, (0, 0, ang))
    box("base", mid + V((0, 0, .06)), (L, .12, .14), PAD, .04, (0, 0, ang))
    for e in (p, q):
        box("post", e + V((0, 0, .92)), (.17, .17, 1.80), PADR if i % 2 else PAD, .06, (0, 0, ang))

# 觀眾：暗色剪影，三階藍紫，會跟著晃；加手機亮點
def silhouette():
    vs, fs, n = [], [], 10
    prof = [(.0, .27), (.30, .30), (.46, .25), (.53, .09), (.58, .085), (.62, .115), (.70, .125), (.78, .10), (.82, .02)]
    for z, r in prof:
        for k in range(n):
            a = 2 * math.pi * k / n
            vs.append((r * math.cos(a), r * .62 * math.sin(a), z))
    for i in range(len(prof) - 1):
        for k in range(n):
            fs.append((i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k))
    return vs, fs


SV, SF = silhouette()
for row in range(9):
    shade = [(.012, .014, .035, 1), (.020, .020, .055, 1), (.035, .028, .075, 1)]
    ms = [glow(f"crowd{row}{k}", tuple(c * .55 * (1 + row * .10) for c in shade[k][:3]) + (1,))[0] for k in range(3)]
    rad = 6.0 + row * .85
    for grp in range(4):
        vs, fs, mi = [], [], []
        n = int(rad * 3.0 / .62 / 4)
        for k in range(n):
            a = math.radians(-12) + math.radians(204) * (k * 4 + grp + rnd.uniform(-.3, .3)) / (n * 4)
            s, zz = rnd.uniform(.9, 1.12), .35 + row * .46 + rnd.uniform(-.06, .06)
            b = len(vs)
            ca, sa = math.cos(a + math.pi / 2), math.sin(a + math.pi / 2)
            for v in SV:
                vs.append((CX + rad * math.cos(a) + s * (v[0] * ca - v[1] * sa), rad * math.sin(a) + s * (v[0] * sa + v[1] * ca), zz + v[2] * s))
            fs += [tuple(b + i for i in ff) for ff in SF]
            mi += [rnd.randrange(3)] * len(SF)
        o = mesh("crowd", vs, fs, None, True)
        for m in ms:
            o.data.materials.append(m)
        o.data.polygons.foreach_set("material_index", mi)
        for i in range(0, N, 3):                                     # 打中後一起跳起來
            t = WARP(i / A.fps)
            j = max(0, min(1, (t - TC - .05) / .25))
            o.location.z = .03 * math.sin(5 * t + grp * 1.7 + row) + j * .16 * abs(math.sin(4.2 * t + grp * .9 + row * .5))
            o.keyframe_insert("location", index=2, frame=i)
PH = glow("phone", (1, .95, .85, 1), 6.)[0]
vs, fs = [], []
for _ in range(34):
    a, row = math.radians(rnd.uniform(0, 180)), rnd.uniform(0, 8)
    rad, z, s = 5.7 + row * .85, .95 + row * .46 + rnd.uniform(0, .25), rnd.uniform(.010, .016)
    c = Vector((CX + rad * math.cos(a), rad * math.sin(a), z))
    b = len(vs)
    vs += [c + V((x * s, 0, y * s)) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    fs.append((b, b + 1, b + 2, b + 3))
mesh("phones", vs, fs, PH)

# 看台上方的燈排與光束
LAMP = glow("lamp", (.75, .88, 1, 1), 9.)[0]
LAMPW = glow("lampw", (1, .62, .30, 1), 7.)[0]


def beam(p, q, r0, r1, c, power):
    m, g, em, out = glow("beam", c, power)
    lw = g.n("ShaderNodeLayerWeight")
    lw.inputs[0].default_value = .5
    tc = g.n("ShaderNodeTexCoord")
    sp = g.n("ShaderNodeSeparateXYZ")
    g.l(tc.outputs["Generated"], sp.inputs[0])
    k = g.math("POWER", g.math("SUBTRACT", 1., lw.outputs["Facing"]), 2.2)
    k = g.math("MULTIPLY", k, g.math("POWER", sp.outputs[2], 1.6))
    k = g.math("MULTIPLY", k, power)
    g.l(k, em.inputs[1])
    tr, ad = g.n("ShaderNodeBsdfTransparent"), g.n("ShaderNodeAddShader")
    g.l(tr.outputs[0], ad.inputs[0])
    g.l(em.outputs[0], ad.inputs[1])
    g.l(ad.outputs[0], out.inputs[0])
    m.surface_render_method = "BLENDED"
    m.use_backface_culling = True
    p, q = Vector(p), Vector(q)
    L, n = (p - q).length, 40
    vs = [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n), z) for z, r in ((0, r1), (L, r0)) for k in range(n)]
    o = mesh("beam", vs, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], m, True)
    o.location, o.rotation_mode = q, "QUATERNION"
    o.rotation_quaternion = (p - q).to_track_quat("Z", "Y")
    o.visible_shadow = False


for k, x in enumerate((-5.2, -2.6, 0, 2.6, 5.2, 7.2)):
    warm = k in (0, 5)
    p = (CX + x - .8, 6.6 + .3 * abs(x), 6.5)
    box("lamp", p, (.62, .12, .20), LAMPW if warm else LAMP, .04)
    beam(p, (CX + x * .35, 1.2, 0), .12, 1.15, (1, .55, .25, 1) if warm else (.40, .62, 1, 1), .85)

w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
bg = next(x for x in w.node_tree.nodes if x.type == "BACKGROUND")
bg.inputs[0].default_value = (.010, .012, .040, 1)

key = bpy.data.objects.new("key", bpy.data.lights.new("key", "SUN"))
key.data.energy, key.data.angle = 3.2, math.radians(1.2)
key.rotation_mode = "QUATERNION"
key.rotation_quaternion = Vector(KEY).to_track_quat("Z", "Y")
sc.collection.objects.link(key)

# ---------------------------------------------------------------- 特效：汗珠、打擊星芒、腳下灰塵
HITW = hero.W @ HIT
DROP = glow("drop", (.62, .82, 1, 1), 1.1)[0]
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1)
ico = bpy.context.object.data
ico.materials.append(DROP)
bpy.data.objects.remove(bpy.context.object, do_unlink=True)
for k in range(90):
    o = bpy.data.objects.new("drop", ico)
    sc.collection.objects.link(o)
    d = Vector((rnd.gauss(.75, .5), rnd.gauss(.35, .55), rnd.gauss(.35, .5))).normalized()
    v = d * rnd.uniform(1.0, 4.8)
    s, p0 = rnd.choice((.0016, .002, .0026, .0036)), HITW + Vector((.03, rnd.uniform(-.05, .05), rnd.uniform(-.05, .08)))
    o.rotation_mode = "QUATERNION"
    for i in range(N):
        a = WARP(i / A.fps) - TC - .004
        live = 0 < a < .75
        a_ = max(a, 0)
        dr = (1 - math.exp(-2.2 * a_)) / 2.2
        o.location = p0 + v * dr + Vector((0, 0, -4.9 * a_ * a_))
        vel = v * math.exp(-2.2 * a_) + Vector((0, 0, -9.8 * a_))
        o.rotation_quaternion = vel.to_track_quat("Z", "Y")
        st = 1 + min(3.2, vel.length * .7)
        o.scale = (s, s, s * st) if live else (0, 0, 0)
        o.keyframe_insert("location", frame=i)
        o.keyframe_insert("rotation_quaternion", frame=i)
        o.keyframe_insert("scale", frame=i)

# ---------------------------------------------------------------- 鏡頭（τ）
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.clip_start = .03
cam.rotation_mode = "QUATERNION"
cam.data.dof.use_dof, cam.data.dof.aperture_fstop = True, 1.1
cam.data.dof.focus_object = None
CP = Track((0, (1.15, -3.30, .80)), (.62, (1.35, -2.62, .92)), (.98, (1.30, -2.22, 1.02)), (1.22, (.62, -1.90, 1.14)), (1.36, (.52, -1.80, 1.16)), (2.05, (.62, -1.95, 1.12)), (DUR, (1.15, -3.15, .72)))
CA = Track((0, (.55, 0, 1.02)), (.62, (.42, 0, 1.15)), (.98, (.40, 0, 1.22)), (1.22, (.72, 0, 1.40)), (2.05, (.92, 0, 1.34)), (DUR, (1.02, 0, 1.0)))
CL = Track((0, 38), (1.0, 38), (1.22, 40), (2.05, 42), (DUR, 38))
CR = Track((0, -2), (1.02, -3), (1.22, 5), (2.05, 4), (DUR, 1))
for i in range(N):
    tau = i / A.fps
    p, a = CP(tau), CA(tau)
    k = max(0, tau - 1.20)
    s = (math.exp(-k * 7.5) if tau >= 1.20 else 0) * .055
    p = p + V((s * math.sin(k * 71), 0, s * math.sin(k * 93 + .6)))
    a = a + V((-s * math.sin(k * 71) * .7, 0, s * 1.1 * math.sin(k * 83 + 1)))
    p = p + V((.010 * math.sin(tau * 2.1), .008 * math.sin(tau * 1.7 + 1), .010 * math.sin(tau * 2.7 + 2)))
    q = (a - p).to_track_quat("-Z", "Y").to_matrix().to_4x4() @ Matrix.Rotation(math.radians(CR(tau)), 4, "Z")
    cam.location, cam.rotation_quaternion = p, q.to_quaternion()
    cam.data.lens = CL(tau)
    cam.data.dof.focus_distance = -p.y
    cam.data.dof.keyframe_insert("focus_distance", frame=i)
    cam.keyframe_insert("location", frame=i)
    cam.keyframe_insert("rotation_quaternion", frame=i)
    cam.data.keyframe_insert("lens", frame=i)
if A.cam and A.cam != 'close':
    x = [float(v) for v in A.cam.split(",")]
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    cam.location, cam.data.lens = x[:3], x[6]
    cam.rotation_quaternion = (Vector(x[3:6]) - Vector(x[:3])).to_track_quat("-Z", "Y")

# 逐格關鍵格之間用直線接（動態模糊取樣用）
for ac in bpy.data.actions:
    for fc in (ac.fcurves if hasattr(ac, "fcurves") else [c for l in ac.layers for st in l.strips for cb in st.channelbags for c in cb.fcurves]):
        fc.keyframe_points.foreach_set("interpolation", [1] * len(fc.keyframe_points))

r = sc.render
r.engine = "BLENDER_EEVEE"
sc.eevee.taa_render_samples = A.samples
r.use_motion_blur, r.motion_blur_shutter = True, .32
r.resolution_x, r.resolution_y = A.w, A.h
sc.view_settings.view_transform = "Standard"
r.image_settings.file_format = "PNG"
r.fps = int(A.fps)
fr = [round(float(x) * A.fps) for x in A.only.split(",")] if A.only else range(N)
if A.range:
    a, b = A.range.split("-")
    fr = range(int(a), int(b) + 1)
if A.check:
    fr = []
import time  # noqa: E402
for i in fr:
    q = time.time()
    sc.frame_set(i)
    if A.cam == 'close':                                             # 特寫檢查：影格 → (看哪裡, 從哪裡看)
        cam.animation_data_clear()
        cam.data.animation_data_clear()
        W3 = lambda a, b: a.arm.matrix_world @ a.arm.pose.bones['J_Bip_' + b].head
        for tag, at, off in (('fist', W3(hero, 'R_Middle1'), (.05, -.42, .02)), ('hface', W3(hero, 'C_Head') + V((.04, 0, .07)), (.40, -.50, 0)), ('fface', W3(foe, 'C_Head') + V((-.02, 0, .07)), (-.30, -.58, .02))):
            cam.location, cam.data.lens = at + V(off), 40
            cam.rotation_quaternion = (-V(off)).to_track_quat('-Z', 'Y')
            cam.data.dof.use_dof = False
            r.filepath = os.path.join(A.out, f'f{i:04d}_{tag}.png')
            bpy.ops.render.render(write_still=True)
        continue
    r.filepath = os.path.join(A.out, f"f{i:04d}.png")
    bpy.ops.render.render(write_still=True)
    print("FRAME", i, "%.1fs" % (time.time() - q), flush=True)
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
import json  # noqa: E402
pt = []
for i in range(N):
    sc.frame_set(i)
    q = world_to_camera_view(sc, cam, HITW)
    pt.append([q.x, 1 - q.y])
json.dump(dict(fps=A.fps, hit=1.20, pts=pt), open(os.path.join(A.out, "hit.json"), "w"))
