"""3D 比較長片「繞地球一圈要多久」（2026-12-24，第三頻道試片，16:9）。
一鏡到底的超車：鏡頭跟著現在的參賽者，下一個更快的從後面衝上來。三段：road（沿海公路）、orbit（近地軌道）、globe（整顆地球，光用真實速度繞）。
世界以參賽者為原點，地面往 -Y 捲動（D＝累積距離），所以不會有大座標抖動。1 單位＝1 公尺（orbit、globe 是示意比例）。
用法：Blender -b --factory-startup -noaudio -P world_cmp_speed_lap.py -- params.json outdir
params：part、timeline（[{id,start,dur}]，秒）、fps、frames [起,迄]（整片的格號）、stills [格…]、res [w,h]、samples
"""
import bpy, bmesh, math, json, sys, os, random, time
from mathutils import Vector, Matrix, Euler, noise

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = os.path.abspath(argv[1]); os.makedirs(OUT, exist_ok=True)
PART = P["part"]; FPS = P.get("fps", 30); TL = {s["id"]: s for s in P["timeline"]}
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; rng = random.Random(11)
pi = math.pi


# ---------- 小工具 ----------
def ss(a, b, x):
    if b == a: return float(x >= b)
    x = max(0, min(1, (x - a) / (b - a))); return x * x * (3 - 2 * x)


def lerp(a, b, t): return a + (b - a) * t


def srgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)


FOG = srgb("e8a27a") if PART == "road" else None


def mat(name, col, rough=.5, metal=0, emit=0, alpha=1, fog=True, bump=0, bscale=30, vary=0, coat=0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links
    b = next(n for n in N if n.type == "BSDF_PRINCIPLED"); out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    if emit: b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
    if alpha < 1: b.inputs["Alpha"].default_value = alpha; m.surface_render_method = "BLENDED"
    if bump or vary:
        tc = N.new("ShaderNodeTexCoord"); nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = bscale; nz.inputs["Detail"].default_value = 8
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        if bump:
            bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = .05
            L.new(nz.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
        if vary:
            mx = N.new("ShaderNodeMapRange"); mx.inputs["From Min"].default_value = .3; mx.inputs["From Max"].default_value = .7
            mx.inputs["To Min"].default_value = 1 - vary; mx.inputs["To Max"].default_value = 1 + vary
            vm = N.new("ShaderNodeVectorMath"); vm.operation = "SCALE"; vm.inputs[0].default_value = col
            L.new(nz.outputs["Fac"], mx.inputs["Value"]); L.new(mx.outputs["Result"], vm.inputs["Scale"]); L.new(vm.outputs[0], b.inputs["Base Color"])
    if fog and FOG: fogify(m)
    return m


def fogify(m, dist=2100):
    nt = m.node_tree; N, L = nt.nodes, nt.links; out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    src = out.inputs["Surface"].links[0].from_socket
    cd = N.new("ShaderNodeCameraData"); mt = N.new("ShaderNodeMath"); mt.operation = "DIVIDE"; mt.inputs[1].default_value = -dist
    ex = N.new("ShaderNodeMath"); ex.operation = "EXPONENT"; sb = N.new("ShaderNodeMath"); sb.operation = "SUBTRACT"; sb.inputs[0].default_value = 1
    em = N.new("ShaderNodeEmission"); em.inputs[0].default_value = (*FOG, 1); mx = N.new("ShaderNodeMixShader")
    L.new(cd.outputs["View Distance"], mt.inputs[0]); L.new(mt.outputs[0], ex.inputs[0]); L.new(ex.outputs[0], sb.inputs[1])
    L.new(sb.outputs[0], mx.inputs[0]); L.new(src, mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])


def link(o, parent=None):
    sc.collection.objects.link(o)
    if parent: o.parent = parent
    return o


def empty(name, parent=None): return link(bpy.data.objects.new(name, None), parent)


def obj(verts, faces, m, parent=None, smooth=False, name="m"):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    if smooth:
        for p in me.polygons: p.use_smooth = True
    o = link(bpy.data.objects.new(name, me), parent); o.data.materials.append(m); return o


def loft(secs, m, parent=None, cap=True, smooth=True):
    """secs: [(y, [(x,z)…])]，每段點數相同。"""
    n = len(secs[0][1]); V = [(x, y, z) for y, s in secs for x, z in s]; F = []
    for i in range(len(secs) - 1):
        for j in range(n): F.append((i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j))
    if cap: F += [tuple(range(n)), tuple(range((len(secs) - 1) * n, len(secs) * n))]
    return obj(V, F, m, parent, smooth)


def ring(rx, rz=None, cx=0, cz=0, n=32, e=2):
    rz = rz or rx; o = []
    for k in range(n):
        a = 2 * pi * k / n; c, s = math.cos(a), math.sin(a)
        o.append((cx + rx * math.copysign(abs(c) ** (2 / e), c), cz + rz * math.copysign(abs(s) ** (2 / e), s)))
    return o


def lathe(prof, m, parent=None, n=40, cz=0, cx=0): return loft([(y, ring(max(r, 1e-4), n=n, cz=cz, cx=cx)) for y, r in prof], m, parent)


def cyl(a, b, r, m, parent=None, n=20, r2=None):
    a, b = Vector(a), Vector(b); d = b - a; q = d.to_track_quat("Y", "Z").to_matrix(); r2 = r if r2 is None else r2
    V = []
    for p, rr in ((a, r), (b, r2)):
        for x, z in ring(rr, n=n): V.append(tuple(p + q @ Vector((x, 0, z))))
    F = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n)), tuple(range(n, 2 * n))]
    o = obj(V, F, m, parent)
    for p in o.data.polygons: p.use_smooth = len(p.vertices) == 4
    return o


def box(c, s, m, parent=None, bev=0):
    x, y, z = [k / 2 for k in s]; V = [(c[0] + i * x, c[1] + j * y, c[2] + k * z) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    o = obj(V, [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)], m, parent)
    if bev: b = o.modifiers.new("b", "BEVEL"); b.width = bev; b.segments = 3
    return o


def ball(c, r, m, parent=None, s=(1, 1, 1), seg=28):
    me = bpy.data.meshes.new("b"); bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = link(bpy.data.objects.new("b", me), parent); o.location = c; o.scale = s; o.data.materials.append(m); return o


def slab(pts, z0, z1, m, parent=None):
    """XY 平面多邊形擠出（機翼、尾翼用）。"""
    n = len(pts); V = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
    return obj(V, [tuple(range(n)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], m, parent)


def fin(pts, x0, x1, m, parent=None):
    n = len(pts); V = [(x0, y, z) for y, z in pts] + [(x1, y, z) for y, z in pts]
    return obj(V, [tuple(range(n)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], m, parent)


def tube(pts, rad, m, parent=None, n=14):
    """沿折線的變粗管子（蝸牛殼、尾巴）。"""
    V, F = [], []; pts = [Vector(p) for p in pts]; up = Vector((1, 0, 0))
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized(); s = t.cross(up); s = s.normalized() if s.length > 1e-4 else Vector((0, 0, 1)); u = s.cross(t)
        for k in range(n): a = 2 * pi * k / n; V.append(tuple(p + (u * math.cos(a) + s * math.sin(a)) * rad[i]))
    for i in range(len(pts) - 1):
        for k in range(n): F.append((i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k))
    F += [tuple(range(n)), tuple(range((len(pts) - 1) * n, len(pts) * n))]
    return obj(V, F, m, parent, True)


def glow(name, col, power, soft=2.0, along=None):
    """噴焰、光暈：邊緣透明的發光材質（用視角衰減，不用體積）。along＝沿 Y 淡出的長度。"""
    m = bpy.data.materials.new(name); m.use_nodes = True; m.surface_render_method = "BLENDED"; nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        if n.type == "BSDF_PRINCIPLED": N.remove(n)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL"); em = N.new("ShaderNodeEmission"); em.inputs[0].default_value = (*col, 1); em.inputs[1].default_value = power
    tr = N.new("ShaderNodeBsdfTransparent"); mx = N.new("ShaderNodeMixShader"); lw = N.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
    iv = N.new("ShaderNodeMath"); iv.operation = "SUBTRACT"; iv.inputs[0].default_value = 1; pw = N.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = soft
    L.new(lw.outputs["Facing"], iv.inputs[1]); L.new(iv.outputs[0], pw.inputs[0]); s = pw.outputs[0]
    if along:
        tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = along[0]; mr.inputs["From Max"].default_value = along[1]
        mu = N.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; L.new(tc.outputs["Object"], sp.inputs[0]); L.new(sp.outputs[1], mr.inputs["Value"]); L.new(mr.outputs[0], mu.inputs[0]); L.new(s, mu.inputs[1]); s = mu.outputs[0]
    L.new(s, mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
    return m


def sun(rot, e, col, ang=.02):
    d = bpy.data.lights.new("s", "SUN"); d.energy = e; d.color = col; d.angle = ang; o = link(bpy.data.objects.new("s", d)); o.rotation_euler = rot; return o


def lamp(p, e, col, parent=None, r=.3):
    d = bpy.data.lights.new("p", "POINT"); d.energy = e; d.color = col; d.shadow_soft_size = r; o = link(bpy.data.objects.new("p", d), parent); o.location = p; return o


UPD = []          # 每格更新：f(t, D)
RACERS = {}       # id -> dict(root, x, cam=(方位角°, 仰角°, 距離, 看的高度, 焦段))
cam = bpy.data.cameras.new("cam"); camo = link(bpy.data.objects.new("cam", cam)); sc.camera = camo; cam.clip_end = 20000; cam.clip_start = .02


def racer(i, x, z, az, el, dist, look, lens, drift=14, enter=-90, leave=-60, tgt=(0, 0)):
    r = empty(i); RACERS[i] = dict(root=r, x=x, z=z, cam=(az, el, dist, look, lens), drift=drift, enter=enter, leave=leave, tgt=tgt); return r


# =============================================================== road
if PART == "road":
    ORDER = ["snail", "fogg", "sprint", "nautilus", "cheetah", "falcon", "nerve", "maglev", "ssc", "sr71"]
    VIS = dict(intro=.05, snail=.05, fogg=10, sprint=11, nautilus=22, cheetah=29, falcon=62, nerve=80, maglev=110, ssc=190, sr71=330)
    TILE = 600
    # 天空：日落漸層＋雲
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; N, L = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in N if n.type == "BACKGROUND")
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); cr = N.new("ShaderNodeValToRGB"); E = cr.color_ramp.elements
    E[0].position = 0; E[0].color = (*FOG, 1); E[1].position = 1; E[1].color = (*srgb("16244f"), 1)
    for p, c in ((.06, "f0a070"), (.16, "c9748a"), (.38, "4d568f")): k = E.new(p); k.color = (*srgb(c), 1)
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.2, 1.2, 5); nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.6; nz.inputs["Detail"].default_value = 9; nz.inputs["Roughness"].default_value = .58
    cm = N.new("ShaderNodeMapRange"); cm.inputs["From Min"].default_value = .5; cm.inputs["From Max"].default_value = .72; cm.inputs["To Max"].default_value = .85
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs["B"].default_value = (*srgb("ffd2a6"), 1) if False else (1, .66, .42, 1)
    L.new(tc.outputs["Generated"], sp.inputs[0]); L.new(sp.outputs[2], cr.inputs[0]); L.new(tc.outputs["Generated"], mp.inputs[0]); L.new(mp.outputs[0], nz.inputs["Vector"]); L.new(nz.outputs["Fac"], cm.inputs["Value"])
    L.new(cm.outputs[0], mx.inputs["Factor"]); L.new(cr.outputs[0], [s for s in mx.inputs if s.name == "A" and s.type == "RGBA"][0]); [s for s in mx.inputs if s.name == "B" and s.type == "RGBA"][0].default_value = (1, .62, .42, 1)
    L.new([s for s in mx.outputs if s.type == "RGBA"][0], bg.inputs[0]); bg.inputs[1].default_value = .85
    SUND = Vector((-.80, .56, .30)).normalized(); sun((-SUND).to_track_quat("-Z", "Y").to_euler(), 3.7, (1, .7, .44), .015)
    sd = ball(SUND * 9000, 330, glow("sund", (1, .72, .4), 14, 1.2)); ball(SUND * 9100, 1500, glow("sunh", (1, .5, .22), 1.0, 3.5))
    # 地面 tile
    asph = mat("asph", srgb("54565d"), .82, bump=.5, bscale=26, vary=.22); sand = mat("sand", srgb("b98a5c"), .95, bump=.8, bscale=.55, vary=.25)
    line = mat("line", srgb("f2ead8"), .6, vary=.12, bscale=14); yel = mat("yel", srgb("f0a91c"), .6, vary=.12, bscale=14); conc = mat("conc", srgb("a8a29a"), .85, bump=.3, bscale=4, vary=.12)
    steel = mat("steel", srgb("9aa2ab"), .3, 1); rock = mat("rock", srgb("7c5a43"), .9, bump=.9, bscale=1.4, vary=.3); green = mat("green", srgb("4c6a34"), .8, vary=.3, bscale=3); wood = mat("wood", srgb("5b4030"), .85, vary=.2, bscale=6)
    lampm = mat("lampm", (1, .72, .38), .4, emit=9, fog=False)

    class Batch:
        def __init__(s): s.V, s.F = [], []
        def add(s, V, F): n = len(s.V); s.V += V; s.F += [tuple(i + n for i in f) for f in F]
        def box(s, c, d):
            x, y, z = [k / 2 for k in d]; s.add([(c[0] + i * x, c[1] + j * y, c[2] + k * z) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)], [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)])
        def blob(s, c, r, sq=.7, seed=0, n=2):
            bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=n, radius=r); V = []
            for v in bm.verts: k = 1 + .55 * noise.noise(v.co / r * 1.3 + Vector((seed, 0, 0))); V.append((c[0] + v.co.x * k, c[1] + v.co.y * k, c[2] + v.co.z * k * sq))
            s.add(V, [tuple(v.index for v in f.verts) for f in bm.faces]); bm.free()
    B = {k: Batch() for k in ("asph", "sand", "line", "yel", "conc", "steel", "rock", "green", "wood", "lampm")}
    B["asph"].box((1, TILE / 2, -.1), (26, TILE, .2))
    # 沙地：起伏格網（兩端高度相同才接得起來）
    xs = [14, 18, 26, 40, 70, 120, 220, 420, 800, 1600, 3000]; ny = 60; V, F = [], []
    for j in range(ny + 1):
        y = TILE * j / ny; a = 2 * pi * j / ny
        for x in xs: V.append((x, y, -.12 + (0 if x < 20 else min(30, (x - 18) * .05) * (.4 + noise.noise(Vector((x * .02, 2.2 * math.cos(a), 2.2 * math.sin(a))))))))
    for j in range(ny):
        for i in range(len(xs) - 1): a = j * len(xs) + i; F.append((a, a + 1, a + len(xs) + 1, a + len(xs)))
    B["sand"].add(V, F); B["sand"].box((-14.5, TILE / 2, -.6), (6, TILE, .9))
    for y in range(0, TILE, 12):
        for x in (-4.5, .5): B["line"].box((x, y + 2, .012), (.16, 4, .02))
    for x in (-11.4, 13.2): B["yel"].box((x, TILE / 2, .012), (.2, TILE, .02))
    for x in (6.3, 7.8): B["steel"].box((x, TILE / 2, .06), (.09, TILE, .14))          # 火車軌道
    for y in range(0, TILE, 2): B["wood"].box((7.05, y + .5, .0), (2.5, .45, .06))
    for y in range(0, TILE, 4): B["conc"].box((-12.6, y + 2, .4), (.35, 3.7, .8))          # 海邊護欄
    for y in range(0, TILE, 50):
        B["steel"].box((14.6, y, 4), (.16, .16, 8)); B["steel"].box((13.2, y, 8), (3, .12, .12)); B["lampm"].box((11.9, y, 7.9), (.7, .3, .1))
    for k in range(150):
        x = 17 + 120 * rng.random() ** 2; y = rng.random() * TILE; r = .3 + 1.6 * rng.random() ** 3 * (1 + x / 60)
        (B["rock"] if k % 2 else B["green"]).blob((x, y, .02 * (x - 16)), r, .7, k)
    for k in range(26):                                                                    # 仙人掌
        x = 20 + 70 * rng.random(); y = rng.random() * TILE; h = 3 + 3 * rng.random(); z = .012 * (x - 16)
        B["green"].box((x, y, z + h / 2), (.5, .5, h)); s = rng.choice((-1, 1)); B["green"].box((x + s * .8, y, z + h * .55), (1.2, .38, .38)); B["green"].box((x + s * 1.35, y, z + h * .72), (.38, .38, h * .35))
    for k in range(11): B["rock"].blob((420 + 700 * rng.random(), rng.random() * TILE, 0), 26 + 60 * rng.random(), .9, k + 50, 3)     # 遠方岩山
    for k in range(40): B["rock"].blob((-18.5 - 3 * rng.random(), rng.random() * TILE, -1.1), .8 + 1.1 * rng.random(), .8, k + 90)
    MM = dict(asph=asph, sand=sand, line=line, yel=yel, conc=conc, steel=steel, rock=rock, green=green, wood=wood, lampm=lampm); tiles = []; ME = {}
    for k, b in B.items():
        me = bpy.data.meshes.new(k); me.from_pydata(b.V, [], b.F); me.materials.append(MM[k]); ME[k] = me
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
        if k == "sand":
            for p in me.polygons: p.use_smooth = True
            bm = bmesh.new(); bm.from_mesh(me); [f.normal_flip() for f in bm.faces if f.normal.z < 0 and len(f.verts) == 4 and abs(f.normal.z) > .5 and f.calc_center_median().x > 14]; bm.to_mesh(me); bm.free()
    for k in range(5):
        e = empty(f"tile{k}"); tiles.append(e)
        for n, me in ME.items(): link(bpy.data.objects.new(n, me), e)
    # 海
    sea = bpy.data.materials.new("sea"); sea.use_nodes = True; N, L = sea.node_tree.nodes, sea.node_tree.links; b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*srgb("0c3b4d"), 1); b.inputs["Roughness"].default_value = .12; b.inputs["Specular IOR Level"].default_value = .8
    tc = N.new("ShaderNodeTexCoord"); smp = N.new("ShaderNodeMapping"); bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .55; bp.inputs["Distance"].default_value = .5
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = .22; n1.inputs["Detail"].default_value = 7; L.new(tc.outputs["Object"], smp.inputs[0]); L.new(smp.outputs[0], n1.inputs["Vector"]); L.new(n1.outputs["Fac"], bp.inputs["Height"]); L.new(bp.outputs[0], b.inputs["Normal"])
    fogify(sea, 2200); obj([(-9000, -6000, -.9), (-15, -6000, -.9), (-15, 6000, -.9), (-9000, 6000, -.9)], [(0, 1, 2, 3)], sea)

    def env(t, D):
        for k, e in enumerate(tiles): e.location.y = (k - 2) * TILE - (D % TILE)
        smp.inputs["Location"].default_value = (t * .25, D, t * .1)
    UPD.append(env)

    # ---- 1 蝸牛 ----
    r = racer("snail", -2.2, 0, 142, 5, .62, .105, 46, 26, 0, -8)
    skin = mat("skin", srgb("a08a62"), .35, bump=.6, bscale=220, vary=.25, coat=.5); shell = mat("shell", srgb("8a4f22"), .3, bump=.3, bscale=60, vary=.45, coat=.8)
    pts, rad = [], []
    for k in range(120):
        u = k / 119; a = -.6 + u * 5.6 * pi; q = .006 * math.exp(1.95 * u); pts.append((.016 * (1 - u) * 1.6, -.012 + q * 1.55 * math.cos(a), .066 + q * 1.55 * math.sin(a))); rad.append(q * .82)
    tube(pts, rad, shell, r, 20); tube([(-p[0], p[1], p[2]) for p in pts], rad, shell, r, 20)
    body = loft([(-.13, ring(.003, .002, 0, .003)), (-.09, ring(.014, .008, 0, .008)), (-.03, ring(.024, .014, 0, .013)), (.03, ring(.024, .017, 0, .016)), (.07, ring(.02, .019, 0, .024)), (.1, ring(.017, .017, 0, .036)), (.118, ring(.011, .012, 0, .042)), (.126, ring(.002, .003, 0, .043))], skin, r)
    for s in (-1, 1):
        tube([(s * .008, .108, .05), (s * .014, .122, .072), (s * .019, .13, .092)], [.0035, .0026, .002], skin, r); ball((s * .019, .13, .094), .0042, mat("eye", (.01, .01, .01), .1, fog=False), r); tube([(s * .006, .12, .036), (s * .01, .134, .033)], [.002, .0012], skin, r)
    UPD.append(lambda t, D, b=body: setattr(b, "scale", (1, 1 + .025 * math.sin(t * 2.4), 1)))

    # ---- 2 蒸汽火車（1872）----
    r = racer("fogg", 7.05, .13, 146, 5, 26, 3, 36, 20, -110, -150, (0, 0))
    grn = mat("grn", srgb("1f4a34"), .28, .2, coat=.7); blk = mat("blk", srgb("17181b"), .4, .6); red = mat("red", srgb("a3231c"), .35, coat=.5); brass = mat("brass", srgb("d9a441"), .22, 1); car = mat("car", srgb("6d2420"), .3, coat=.7, vary=.08, bscale=3); win = mat("win", (1, .7, .35), .2, emit=2.2)
    lathe([(-3.2, .82), (3.2, .82)], grn, r, cz=1.95); lathe([(3.2, .88), (4.3, .88), (4.36, .8), (4.42, .3)], blk, r, cz=1.95)
    for y in (-2.2, -.8, .6, 2, 3.2): lathe([(y, .85), (y + .08, .85)], brass, r, cz=1.95)
    cyl((0, 3.8, 2.7), (0, 3.8, 3.7), .2, blk, r, r2=.36); cyl((0, 1.2, 2.7), (0, 1.2, 3.15), .3, brass, r, r2=.2); cyl((0, -.6, 2.7), (0, -.6, 3.05), .22, brass, r)
    box((0, -4.1, 2.2), (2.2, 1.9, 1.9), grn, r, .05); box((0, -4.1, 3.3), (2.5, 2.3, .12), blk, r); box((0, 0, .95), (1.7, 9.2, .22), blk, r); box((1.02, -3.9, 2.55), (.2, .9, .7), win, r); box((-1.02, -3.9, 2.55), (.2, .9, .7), win, r)
    obj([(-1.1, 4.5, .9), (1.1, 4.5, .9), (-1.1, 4.5, .1), (1.1, 4.5, .1), (0, 5.7, .1), (0, 4.9, .85)], [(0, 1, 5), (0, 2, 4, 5), (1, 3, 4, 5), (2, 3, 4), (0, 1, 3, 2)], red, r); ball((0, 4.5, 2.95), .24, mat("hl", (1, .8, .5), .2, emit=16), r)
    WH = []
    def wheel(y, R, par, mt=red):
        for s in (-1, 1):
            e = empty("wh", par); e.location = (s * .75, y, R); WH.append((e, R)); o = [(-.06, R), (.06, R), (.06, R * .84), (-.06, R * .84)]
            V, F = [], []
            for k in range(36):
                a = 2 * pi * k / 36
                for x, q in o: V.append((x, q * math.cos(a), q * math.sin(a)))
            for k in range(36):
                for j in range(4): F.append((k * 4 + j, k * 4 + (j + 1) % 4, ((k + 1) % 36) * 4 + (j + 1) % 4, ((k + 1) % 36) * 4 + j))
            obj(V, F, blk, e)
            for k in range(6): a = pi * k / 6; box((0, 0, 0), (.06, .09, R * 1.8), mt, e).rotation_euler.x = a
            cyl((-.1, 0, 0), (.1, 0, 0), R * .16, brass, e)
    for y in (-2.4, -.5, 1.4): wheel(y, .85, r)
    for y in (3.1, 4): wheel(y, .42, r)
    ROD = [box((s * .92, -.5, .85), (.06, 4.1, .12), steel, r) for s in (-1, 1)]
    for c in range(4):
        y0 = -8.2 - c * 12.4 if c else -7.2
        if c == 0: box((0, y0, 1.55), (2.1, 3.2, 1.3), grn, r, .05); [wheel(y0 + d, .42, r) for d in (-1, 1)]; ball((0, y0, 2.1), .95, blk, r, (1, 1.4, .5)); continue
        y0 += 4.6; box((0, y0, 2.15), (2.5, 11.4, 2.1), car, r, .06); box((0, y0, 3.3), (2.7, 11.8, .25), blk, r, .1); box((0, y0, 1.35), (2.56, 11.42, .1), brass, r)
        for k in range(7): [box((s * 1.26, y0 - 4.6 + k * 1.53, 2.45), (.05, .95, .95), win, r) for s in (-1, 1)]
        [wheel(y0 + d, .42, r) for d in (-4.3, -3.3, 3.3, 4.3)]
    puff = []; pm = glow("steam", (.95, .74, .6), .8, 1.7)
    for k in range(46): puff.append(ball((0, 0, 0), 1, pm, r, seg=16))
    def train(t, D):
        for e, R in WH: e.rotation_euler.x = -(D / R) % (2 * pi)
        a = -(D / .85)
        for q in ROD: q.location = (0, .5 * math.sin(-a), .5 * math.cos(a) - 0)
        for k, o in enumerate(puff): u = ((t * .55 + k / 46) % 1); o.location = (.7 * noise.noise(Vector((k * 3.1, u * 2, 0))) * (1 + 3 * u), 3.8 - 34 * u, 3.8 + 4.2 * u ** .55); q = .28 + 2.1 * u; o.scale = (q, q * 1.2, q) if u < .96 else (0.01,) * 3
    UPD.append(train)

    # ---- 3 跑者（假人造型）----
    r = racer("sprint", 1.0, 0, 128, 3, 4.8, 1.12, 44, 34, -60, -40)
    suit = mat("suit", srgb("e8380c"), .35, coat=.5); dark = mat("dark", srgb("23262d"), .4); gl = mat("visor", (.1, .8, 1), .2, emit=3)
    def limb(par, L1, r1, r2, m):
        e = empty("j", par); lathe([(-L1 - .02, .001), (-L1, r2 * .8), (-L1 + .05, r2), (-L1 * .35, r1 * 1.08), (-.03, r1), (.03, r1 * .7), (.05, .001)], m, e, 20).rotation_euler.x = pi / 2; return e
    hip = empty("hip", r); tor = loft([(-.02, ring(.13, .1)), (.12, ring(.12, .09)), (.32, ring(.17, .11)), (.46, ring(.185, .11)), (.54, ring(.09, .08)), (.6, ring(.055, .055))], suit, hip); tor.rotation_euler.x = pi / 2; tor.scale = (1, 1, -1)
    hd = empty("hd", hip); hd.location = (0, 0, .74); ball((0, .01, 0), .115, dark, hd, (.86, 1, 1.15)); ball((0, .055, .015), .085, gl, hd, (.95, .8, .42))
    J = {}
    for s in (-1, 1):
        a = limb(hip, .44, .085, .055, suit); a.location = (s * .09, 0, 0); k = limb(a, .43, .06, .036, dark); k.location = (0, 0, -.45); ft = box((0, .07, -.46), (.085, .26, .07), suit, k, .025)
        u = limb(hip, .29, .055, .04, suit); u.location = (s * .215, 0, .47); f = limb(u, .27, .042, .028, dark); f.location = (0, 0, -.3); ball((0, 0, -.31), .042, suit, f); J[s] = (a, k, u, f)
    def run(t, D):
        ph = t * 2 * pi * 2.1; hip.location = (0, 0, .93 + .05 * abs(math.sin(ph))); hip.rotation_euler = (-.16, 0, .12 * math.sin(ph))
        for s in (-1, 1):
            p = ph + (0 if s > 0 else pi); a, k, u, f = J[s]; a.rotation_euler.x = .22 + .95 * math.sin(p); k.rotation_euler.x = -(.25 + 1.55 * max(0, math.cos(p + .35)) ** 1.3); u.rotation_euler.x = -.95 * math.sin(p); f.rotation_euler.x = 1.45 + .3 * math.sin(p)
    UPD.append(run)

    # ---- 4 鸚鵡螺號 ----
    r = racer("nautilus", -33, -.3, 122, 7, 50, 3.6, 38, 24, -160, -130)
    iron = mat("iron", srgb("4b5a5c"), .34, .9, bump=.35, bscale=2.2, vary=.35); cop = mat("cop", srgb("a8653a"), .3, 1, vary=.3, bscale=1.5); port = mat("port", (1, .78, .3), .2, emit=11); foam = glow("foam", (.95, .8, .74), .75, 1.6)
    lathe([(-20, .05), (-17, .9), (-10, 2.2), (0, 2.75), (9, 2.3), (15, 1.2), (18.5, .42), (22, .03)], iron, r, 48, 1.0)
    for y in range(-16, 17, 3): R = 2.78 * math.sqrt(max(.02, 1 - (y / 21.0) ** 2)) + .05; lathe([(y, R), (y + .28, R)], cop, r, 48, 1.0)
    for k in range(22): y = -13 + k * 1.3; fin([(y, 3.5 - .008 * y * y), (y + .9, 3.5 - .008 * y * y), (y + .1, 4.6 - .009 * y * y)], -.09, .09, cop, r)
    box((0, 1.5, 4.1), (1.8, 4.6, 1.5), iron, r, .4); [ball((s * .88, 2.7, 4.3), .5, port, r, (.5, 1, 1)) for s in (-1, 1)]; [ball((s * 2.55, y, 1.9), .62, port, r, (.4, 1, 1)) for s in (-1, 1) for y in (-3.5, 5.5)]; [lathe([(y - .75, .78), (y + .75, .78)], cop, r, 24, 1.9, s * 2.2) for s in (-1, 1) for y in ()]
    slab([(-7, -15), (7, -15), (5, -11.5), (-5, -11.5)], .9, 1.15, cop, r); lamp((0, 24, 3), 9000, (1, .75, .35), r, 1)
    fo = []
    for k in range(170): o = ball((0, 0, 0), 1, foam, r, (1, 1, .3), 12); fo.append((o, rng.random(), rng.choice((-1, 1)), rng.random()))
    def wake(t, D):
        for o, p, s, q in fo: u = (p + t * .75) % 1; y = 19 - 62 * u; o.location = (s * (.6 + 2.6 * min(1, u * 3) + 7 * u * u + q * 1.4), y, -.55 + .7 * math.sin(pi * min(1, u * 4)) * q); k = (.35 + 1.6 * u) * (1 - u) * 1.6 + .05; o.scale = (k, k * 2, k * .45)
        RACERS["nautilus"]["root"].rotation_euler = (.018 * math.sin(t * 1.3), .02 * math.sin(t), 0)
    UPD.append(wake)

    # ---- 5 獵豹 ----
    r = racer("cheetah", -2.0, 0, 122, 2.5, 4.3, .86, 44, 36, -70, -60)
    fur = mat("fur", srgb("d79a45"), .75, bump=.25, bscale=90); N, L = fur.node_tree.nodes, fur.node_tree.links; b = next(n for n in N if n.type == "BSDF_PRINCIPLED"); tc = N.new("ShaderNodeTexCoord"); vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 15; vo.inputs["Randomness"].default_value = .75
    c2 = N.new("ShaderNodeValToRGB"); c2.color_ramp.elements[0].position = .27; c2.color_ramp.elements[0].color = (.012, .008, .005, 1); c2.color_ramp.elements[1].position = .34; c2.color_ramp.elements[1].color = (*srgb("dca050"), 1); L.new(tc.outputs["Object"], vo.inputs["Vector"]); L.new(vo.outputs["Distance"], c2.inputs[0]); L.new(c2.outputs[0], b.inputs["Base Color"])
    cream = mat("cream", srgb("efdcb8"), .8); bl = mat("bl", (.01, .008, .006), .4)
    cb = empty("cb", r); fr = empty("fr", cb); rr = empty("rr", cb)
    loft([(-.12, ring(.10, .12, 0, .0)), (.05, ring(.115, .15, 0, -.01)), (.25, ring(.125, .185, 0, -.02)), (.42, ring(.115, .17, 0, 0)), (.55, ring(.08, .11, 0, .05)), (.68, ring(.058, .072, 0, .13)), (.76, ring(.05, .055, 0, .17))], fur, fr)
    loft([(-.62, ring(.03, .04, 0, .04)), (-.52, ring(.1, .11, 0, .02)), (-.36, ring(.125, .15, 0, 0)), (-.15, ring(.105, .115, 0, .01)), (.05, ring(.1, .11, 0, .0)), (.16, ring(.09, .1, 0, 0))], fur, rr)
    ch = empty("ch", fr); ch.location = (0, .8, .19); ball((0, .02, 0), .088, fur, ch, (.88, 1.1, .95)); ball((0, .115, -.028), .05, cream, ch, (.9, 1.05, .75)); ball((0, .165, -.018), .016, bl, ch); [ball((s * .058, -.03, .075), .03, bl, ch, (1, .5, 1)) for s in (-1, 1)]; [ball((s * .045, .085, .022), .015, mat("ey", (1, .55, .08), .15, emit=1.2), ch) for s in (-1, 1)]; [tube([(s * .04, .1, .01), (s * .034, .135, -.02), (s * .032, .15, -.045)], [.006, .007, .004], bl, ch) for s in (-1, 1)]
    tl = [tube([(0, -k * .16, 0), (0, -(k + 1) * .16, 0)], [.03 - .003 * k, .027 - .003 * k], fur if k < 4 else bl, None) for k in range(5)]; pe = rr
    for k, o in enumerate(tl): e = empty("te", pe); e.location = (0, -.6, .05) if k == 0 else (0, -.16, 0); o.parent = e; o.location.y = 0; o.data.transform(Matrix.Translation((0, k * .16, 0))); pe = e; tl[k] = e
    G = {}
    for n, par, y, z in (("fl", fr, .3, -.06), ("frr", fr, .3, -.06), ("rl", rr, -.42, -.02), ("rrr", rr, -.42, -.02)):
        s = -1 if n in ("fl", "rl") else 1; a = limb(par, .32, .07 if n[0] == "f" else .095, .038, fur); a.location = (s * .085, y, z); k = limb(a, .34, .04, .024, fur); k.location = (0, 0, -.33); ball((0, .025, -.35), .036, cream, k, (.9, 1.5, .7)); G[n] = (a, k)
    def cat(t, D):
        ph = t * 2 * pi * 2.7; fx = math.sin(ph); cb.location = (0, 0, .78 + .07 * math.sin(ph + .9)); fr.rotation_euler.x = -.2 * fx; rr.rotation_euler.x = .28 * fx; ch.rotation_euler.x = .16 * fx
        for n, (a, k) in G.items():
            o = {"fl": 0, "frr": .45, "rl": pi, "rrr": pi + .4}[n]; q = ph + o + pi / 2; a.rotation_euler.x = 1.05 * math.sin(q) + (.05 if n[0] == "f" else -.1); k.rotation_euler.x = (-1.35 * max(0, math.cos(q)) - .15) if n[0] == "f" else (.35 - 1.5 * max(0, math.cos(q)))
        for k, e in enumerate(tl): e.rotation_euler.x = -.1 + .16 * math.sin(ph - k * .6); e.rotation_euler.z = .12 * math.sin(t * 5 - k)
    UPD.append(cat)

    # ---- 6 遊隼 ----
    r = racer("falcon", -5.5, 5.2, 130, -5, 2.7, .06, 46, 40, -80, -70)
    fb = mat("fb", srgb("46505f"), .6, bump=.4, bscale=60, vary=.3); fw = mat("fw", srgb("e9dfcd"), .7, bump=.4, bscale=70, vary=.2); byl = mat("byl", srgb("f4b400"), .4)
    fa = empty("fa", r); loft([(-.42, ring(.012, .01)), (-.3, ring(.06, .035)), (-.1, ring(.085, .075)), (.1, ring(.1, .092)), (.22, ring(.075, .075, 0, .012)), (.31, ring(.062, .064, 0, .02)), (.37, ring(.03, .034, 0, .012)), (.385, ring(.004, .004, 0, .008))], fw, fa); loft([(-.45, ring(.03, .01, 0, .018)), (-.3, ring(.062, .034, 0, .014)), (-.1, ring(.088, .07, 0, .018)), (.1, ring(.102, .085, 0, .02)), (.22, ring(.077, .07, 0, .026)), (.31, ring(.064, .058, 0, .034)), (.355, ring(.03, .03, 0, .028))], fb, fa)
    tube([(0, .36, .012), (0, .405, .006), (0, .415, -.014)], [.02, .013, .003], byl, fa); [ball((s * .045, .325, .035), .013, bl, fa) for s in (-1, 1)]; [ball((s * .048, .325, .035), .017, byl, fa, (.5, 1, 1)) for s in (-1, 1)]
    WG = []
    for s in (-1, 1):
        e = empty("wg", fa); e.location = (s * .07, .12, .045); WG.append((e, s)); slab([(0, .08), (s * .16, .1), (s * .27, .0), (s * .3, -.2), (s * .24, -.5), (s * .2, -.46), (s * .15, -.28), (0, -.18)], -.006, .01, fb, e)
        for k in range(6): slab([(s * (.13 + .025 * k), -.2), (s * (.16 + .025 * k), -.2), (s * (.17 + .02 * k), -.38 - .035 * k), (s * (.15 + .02 * k), -.38 - .035 * k)], -.012, -.007, fw if k % 2 else fb, e)
    slab([(-.05, -.36), (.05, -.36), (.075, -.62), (-.075, -.62)], .004, .016, fb, fa); stk = [cyl((0, -1.2, 0), (0, 0, 0), .004, glow("stk", (1, .85, .7), 1.6, 1), r, 8) for _ in range(26)]
    def bird(t, D):
        fa.rotation_euler = (-.2 + .03 * math.sin(t * 9), .16 * math.sin(t * 1.7), 0); fa.location = (.05 * math.sin(t * 2.1), 0, .05 * math.sin(t * 2.7))
        for e, s in WG: e.rotation_euler.y = -s * (.18 + .05 * math.sin(t * 17))
        for k, o in enumerate(stk): u = (t * 2.4 + k * .377) % 1; a = k * 2.4; q = .35 + .5 * ((k * .618) % 1); o.location = (q * math.cos(a), 2.2 - 6 * u, q * math.sin(a))
    UPD.append(bird)

    # ---- 7 神經訊號 ----
    r = racer("nerve", 1.5, 3.0, 125, 3, 14, .4, 40, 26, -120, -90)
    axo = mat("axo", srgb("ffb0a0"), .3, alpha=.5, coat=.6); mye = mat("mye", srgb("ffe3bd"), .28, coat=.8, vary=.1, bscale=1); ele = glow("ele", (.05, .55, 1), 6, 1.6); el2 = glow("el2", (.03, .35, 1), 1.0, 5)
    ax = empty("ax", r); cyl((0, -240, 0), (0, 240, 0), .3, axo, ax, 24); MY = [lathe([(-3.1, .3), (-2.8, .72), (-1.5, .85), (1.5, .85), (2.8, .72), (3.1, .3)], mye, ax, 28) for _ in range(46)]
    ball((0, 0, 0), .95, ele, r, (1, 1.8, 1)); ball((0, 0, 0), 2.6, el2, r, (1, 1.7, 1)); RG = [lathe([(-.05, 1), (.05, 1)], mat("rg", (.03, .45, 1), .3, emit=3.5, fog=False), r, 40) for _ in range(5)]; lamp((0, 0, 1.6), 1600, (.2, .7, 1), r, .5); ta = [cyl((0, -7, 0), (0, 0, 0), .05, glow("ta", (.05, .5, 1), 4, 1, (-7, 0)), r, 8) for _ in range(9)]
    def nerve(t, D):
        for k, o in enumerate(MY): o.location.y = (k - 23) * 7.2 - (D % 7.2)
        for k, o in enumerate(RG): u = (t * 1.5 + k / 5) % 1; q = .95 + .7 * u; o.scale = (q, 1, q); o.location.y = 1 - 13 * u; o.hide_render = u > .93
        for k, o in enumerate(ta): a = k * .7 + t * 9; o.location = (1.1 * math.cos(a), 0, 1.1 * math.sin(a))
    UPD.append(nerve)

    # ---- 8 磁浮 ----
    r = racer("maglev", -6.8, .28, 118, 5, 25, 2.6, 34, 22, -170, -150, (0, 5))
    wht = mat("wht", srgb("f1f3f6"), .16, .1, coat=1); blu = mat("blu", srgb("1746b8"), .18, .2, coat=1); gls = mat("gls", (.015, .02, .03), .05, .3); lb = mat("lb", (.2, .65, 1), .3, emit=6)
    def sec(w, h, z0): return [(x, max(z, z0 + .0)) for x, z in ring(w, h, 0, z0 + h, 40, 3.4)]
    loft([(-13, sec(1.45, 1.5, 0)), (-2, sec(1.45, 1.5, 0)), (2, sec(1.42, 1.3, 0)), (6, sec(1.34, .95, 0)), (9.5, sec(1.2, .6, 0)), (12.4, sec(.95, .34, .0)), (14, sec(.5, .15, .06)), (14.3, sec(.05, .04, .16))], wht, r)
    for c in range(1, 4): y = -13.3 - c * 24.6 + 24.6; loft([(y - 24.2, sec(1.45, 1.5, 0)), (y, sec(1.45, 1.5, 0))], wht, r); box((0, y - 12, .78), (2.95, 24, .3), blu, r); [box((s * 1.46, y - 12, 1.95), (.04, 22.5, .42), gls, r) for s in (-1, 1)]
    box((0, -7, .78), (2.95, 11.5, .3), blu, r); [box((s * 1.46, -6.5, 1.95), (.04, 11, .42), gls, r) for s in (-1, 1)]; ball((0, 5.0, 1.55), 1, gls, r, (.8, 2.0, .55)); [ball((s * .72, 11.6, .6), .16, mat("mh", (1, .97, .9), .2, emit=22), r, (1, 2, .6)) for s in (-1, 1)]
    [box((s * 1.2, -36, -.12), (.12, 98, .06), lb, r) for s in (-1, 1)]; [box((s * 1.75 , 0, .1), (.16, 1200, .5), conc, r) for s in ()]

    # ---- 9 超音速車 ----
    r = racer("ssc", 2.2, .35, 128, 4, 19, 1.7, 38, 22, -200, -140)
    bk = mat("bk", srgb("14161b"), .2, .5, coat=1); fl = glow("fl", (1, .28, .03), 6, 1.0, (-12, -6.6)); fc = glow("fc", (.6, .75, 1), 9, 1.0, (-9.2, -6.6)); shk = glow("shk", (1, .9, .8), .55, .55)
    loft([(-7, ring(.45, .4, 0, .6)), (-3, ring(.62, .62, 0, .7)), (2, ring(.58, .62, 0, .7)), (5, ring(.42, .45, 0, .6)), (8, ring(.16, .17, 0, .48)), (9.6, ring(.01, .01, 0, .46))], bk, r); ball((0, 2.2, 1.18), .5, gls, r, (.75, 1.9, .55))
    for s in (-1, 1):
        lathe([(-6.6, .5), (-5, .62), (1.4, .66), (2.2, .6), (2.3, .5), (1.6, .42)], bk, r, 36, .75, s * 1.15); lathe([(1.9, .1), (2.5, .02)], steel, r, 20, .75, s * 1.15); lathe([(-6.75, .47), (-6.5, .5)], mat("noz", (1, .35, .05), .4, emit=8), r, 32, .75, s * 1.15); q = lathe([(-12, .02), (-10, .3), (-8, .5), (-6.6, .46)], fl, r, 28, .75, s * 1.15); lathe([(-9.4, .02), (-8, .22), (-6.6, .3)], fc, r, 24, .75, s * 1.15)
        [box((s * 1.15, y, .0), (.3, .95, .75), steel, r, .1) for y in (1.2,)]
    fin([(-7, .9), (-4.4, 1.1), (-6.2, 3.3), (-7.2, 3.3)], -.07, .07, bk, r); slab([(-1.3, -7.2), (1.3, -7.2), (.9, -6.4), (-.9, -6.4)], 3.25, 3.35, bk, r); box((0, 0, .32), (.5, 3, .1), red, r); lamp((0, -8, 1), 5000, (1, .5, .15), r, .5)
    cone = empty("cone", r); _c = lambda *a, **k: None; _c([(9.4, ring(.05, .05, 0, .4)), (-14, ring(17, 17, 0, .4))], shk, r, cap=False); dst = []; dm = glow("dst", (.85, .5, .28), .6, 2.2)
    for k in range(110): dst.append((ball((0, 0, 0), 1, dm, r, seg=12), rng.random(), rng.choice((-1, 1)), rng.random()))
    def car9(t, D):
        for o, p, s, q in dst: u = (p + t * 1.6) % 1; o.location = (s * (1.4 + 5 * u + q), -4 - 55 * u, .1 + 2.6 * u * q); k = .3 + 3.4 * u * (1 - u * .4); o.scale = (k, k * 2.2, k * .7)
        cone.scale = (1 + .02 * math.sin(t * 60),) * 3
    UPD.append(car9)

    # ---- 10 黑鳥 ----
    r = racer("sr71", 0, 6.5, 138, 5, 47, 1, 38, 40, -320, -150)
    bb = mat("bb", srgb("1b1e26"), .36, .5, bump=.12, bscale=3, vary=.2); fl2 = glow("fl2", (1, .3, .05), 5, 1.0, (-34, -12.5)); fc2 = glow("fc2", (.6, .7, 1), 9, 1.0, (-22, -12.5)); sr = empty("sr", r)
    loft([(-15, ring(.3, .3)), (-9, ring(1, .7)), (0, ring(1.5, .85, e=1.7)), (6, ring(1.6, .8, e=1.5)), (11, ring(1.2, .62, e=1.5)), (15, ring(.6, .36, e=1.6)), (17.6, ring(.02, .02))], bb, sr); ball((0, 11.4, .55), .5, gls, sr, (.8, 2.2, .7))
    slab([(0, 6), (1.5, 4.5), (4, 1.5), (8.4, -7.5), (8.4, -9), (5, -11), (0, -12.5), (-5, -11), (-8.4, -9), (-8.4, -7.5), (-4, 1.5), (-1.5, 4.5)], -.13, .13, bb, sr)
    for s in (-1, 1):
        lathe([(-12.5, .8), (-10, 1.05), (-2, 1.1), (1.5, .95), (1.7, .78), (.8, .6)], bb, sr, 36, 0, s * 4.6); lathe([(.6, .6), (3.4, .02)], steel, sr, 24, 0, s * 4.6); lathe([(-12.7, .74), (-12.3, .8)], mat("noz2", (1, .35, .06), .4, emit=9), sr, 32, 0, s * 4.6); f = fin([(-12.3, .6), (-6.4, .8), (-9.4, 3.9), (-12.4, 3.9)], -.07, .07, bb, sr); f.location.x = s * 4.6; f.rotation_euler.y = -s * .24
        lathe([(-34, .02), (-28, .4), (-18, .75), (-12.5, .72)], fl2, sr, 28, 0, s * 4.6); lathe([(-22, .02), (-17, .3), (-12.5, .46)], fc2, sr, 24, 0, s * 4.6)
        for k in range(5): ball((s * 4.6, -14.6 - k * 2.4, 0), .34 - .04 * k, mat("dia", (1, .8, .6), .3, emit=16, fog=False), sr, (1, 1.5, 1), 16)
    S10 = TL["sr71"]
    def jet(t, D):
        u = ss(S10["start"] + S10["dur"] - 3.2, S10["start"] + S10["dur"], t); sr.rotation_euler = (.03 * math.sin(t) + .55 * u, .12 * math.sin(t * .8), 0); sr.location = (0, 160 * u * u, 90 * u * u)
    UPD.append(jet)

# =============================================================== 地球材質（orbit、globe 共用）
def earth_mat(scale):
    m = bpy.data.materials.new("earth"); m.use_nodes = True; N, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N if n.type == "BSDF_PRINCIPLED"); tc = N.new("ShaderNodeTexCoord")
    def nz(s, d=10, r=.55, off=0):
        mp = N.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (off, off, off); n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = s * scale; n.inputs["Detail"].default_value = d; n.inputs["Roughness"].default_value = r; L.new(tc.outputs["Object"], mp.inputs[0]); L.new(mp.outputs[0], n.inputs["Vector"]); return n.outputs["Fac"]
    def mr(s, a, c, x=0, y=1):
        k = N.new("ShaderNodeMapRange"); k.inputs["From Min"].default_value = a; k.inputs["From Max"].default_value = c; k.inputs["To Min"].default_value = x; k.inputs["To Max"].default_value = y; L.new(s, k.inputs["Value"]); return k.outputs[0]
    def mul(a, c): k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; L.new(a, k.inputs[0]); (L.new(c, k.inputs[1]) if not isinstance(c, float) else setattr(k.inputs[1], "default_value", c)); return k.outputs[0]
    def mix(f, a, c):
        k = N.new("ShaderNodeMix"); k.data_type = "RGBA"; A = [s for s in k.inputs if s.type == "RGBA"]; L.new(f, k.inputs["Factor"])
        for s, v in zip(A, (a, c)): (setattr(s, "default_value", (*v, 1)) if isinstance(v, tuple) else L.new(v, s))
        return [s for s in k.outputs if s.type == "RGBA"][0]
    # 真實大陸：earth_mask.py 的遮罩＋雜訊海岸線；顏色照緯度（赤道綠、副熱帶沙漠、溫帶綠、極地白）
    ev = N.new("ShaderNodeTexEnvironment"); ev.image = bpy.data.images.load(P["earth_mask"]); ev.image.colorspace_settings.name = "Non-Color"; L.new(tc.outputs["Object"], ev.inputs[0])
    ad = N.new("ShaderNodeMath"); ad.operation = "ADD"; L.new(ev.outputs[0], ad.inputs[0]); L.new(mr(nz(14, 12, .62), 0, 1, -.32, .32), ad.inputs[1]); land = mr(ad.outputs[0], .49, .53)
    nv = N.new("ShaderNodeVectorMath"); nv.operation = "NORMALIZE"; L.new(tc.outputs["Object"], nv.inputs[0]); sz = N.new("ShaderNodeSeparateXYZ"); L.new(nv.outputs[0], sz.inputs[0]); ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L.new(sz.outputs[2], ab.inputs[0])
    wb = N.new("ShaderNodeMath"); wb.operation = "ADD"; L.new(ab.outputs[0], wb.inputs[0]); L.new(mr(nz(4, 8, .6, 5), 0, 1, -.13, .13), wb.inputs[1]); lr = N.new("ShaderNodeValToRGB"); e = lr.color_ramp.elements; e[0].position = 0; e[0].color = (*srgb("2f5a26"), 1); e[1].position = .97; e[1].color = (*srgb("f0f4f8"), 1)
    for q, c in ((.17, "4a6a30"), (.3, "c39a62"), (.47, "b08d58"), (.6, "56703a"), (.8, "4d6040"), (.9, "8f9a92")): k = e.new(q); k.color = (*srgb(c), 1)
    L.new(wb.outputs[0], lr.inputs[0]); lc = lr.outputs[0]; base = mix(land, srgb("0a2f5e"), lc); cl = mr(nz(2.6, 14, .62, 9), .53, .76, 0, .85); L.new(mix(cl, base, (.95, .96, .98)), b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .55; vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 70 * scale; L.new(tc.outputs["Object"], vo.inputs["Vector"]); pt = mr(vo.outputs["Distance"], .16, .02); de = mr(nz(5, 6, .7, 3), .5, .68)
    geo = N.new("ShaderNodeNewGeometry"); dt = N.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; dt.inputs[1].default_value = SUND; L.new(geo.outputs["Normal"], dt.inputs[0]); night = mr(dt.outputs["Value"], .05, -.12)
    L.new(mul(mul(mul(pt, de), mul(land, night)), 26.0), b.inputs["Emission Strength"]); b.inputs["Emission Color"].default_value = (1, .56, .2, 1); return m


def stars(lum=1.0):
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; N, L = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in N if n.type == "BACKGROUND"); tc = N.new("ShaderNodeTexCoord"); vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 130; cr = N.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position = .03; e[0].color = (1, 1, 1, 1); e[1].position = .085; e[1].color = (0, 0, 0, 1)
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 60; mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = .52; mr.inputs["From Max"].default_value = .75; mr.inputs["To Max"].default_value = 3.5 * lum
    L.new(tc.outputs["Generated"], vo.inputs["Vector"]); L.new(tc.outputs["Generated"], nz.inputs["Vector"]); L.new(vo.outputs["Distance"], cr.inputs[0]); L.new(cr.outputs[0], bg.inputs[0]); L.new(nz.outputs["Fac"], mr.inputs["Value"]); L.new(mr.outputs[0], bg.inputs[1])


def atmos(R, k, parent=None, p=5.0, e=2.2):
    """大氣邊光：背面法線的外殼，越靠邊越亮。"""
    m = bpy.data.materials.new("atm"); m.use_nodes = True; m.surface_render_method = "BLENDED"; N, L = m.node_tree.nodes, m.node_tree.links
    for n in list(N):
        if n.type == "BSDF_PRINCIPLED": N.remove(n)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL"); em = N.new("ShaderNodeEmission"); em.inputs[0].default_value = (.12, .42, 1, 1); em.inputs[1].default_value = e; tr = N.new("ShaderNodeBsdfTransparent"); mx = N.new("ShaderNodeMixShader"); lw = N.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5; pw = N.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = p
    L.new(lw.outputs["Facing"], pw.inputs[0]); iv = N.new("ShaderNodeMath"); iv.operation = "MULTIPLY"; iv.inputs[1].default_value = .85; L.new(pw.outputs[0], iv.inputs[0]); L.new(iv.outputs[0], mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
    return ball((0, 0, 0), R * k, m, parent, seg=128)


if PART == "orbit":
    ORDER = ["iss", "shell", "apollo", "parker"]; VIS = dict(iss=.028, shell=.045, apollo=.05, parker=.22); SUND = Vector((-.42, .86, .2)).normalized(); stars()
    R = 600; ec = empty("ec"); ec.location = (0, 0, -R - 26); g = ball((0, 0, 0), R, earth_mat(3 / R), ec, seg=256); atmos(R, 1.010, ec, 14, 1.6)
    sun((-SUND).to_track_quat("-Z", "Y").to_euler(), 5.5, (1, .93, .82), .01); ec2 = bpy.data.collections.new("earthc"); ec2.objects.link(g); s2 = sun((-SUND).to_track_quat("-Z", "Y").to_euler(), 5.5, (1, .93, .82), .01); s2.data.use_shadow = False; s2.light_linking.receiver_collection = ec2; MODELS = bpy.data.collections.new("models"); SUN1 = [o for o in sc.objects if o.type == "LIGHT" and o != s2][0]
    ball(SUND * 6000, 130, glow("sd", (1, .95, .85), 30, .8)); ball(SUND * 6100, 900, glow("sh", (1, .6, .3), 1.1, 4)); sun((.5, .6, 0), .35, (.4, .6, 1), .5)
    UPD.append(lambda t, D: setattr(g, "rotation_euler", (.4 + D, pi / 2 - .3, .9))); g.rotation_mode = "ZYX"
    white = mat("white", srgb("e8eaec"), .4, .1, bump=.1, bscale=3, vary=.06); silver = mat("silver", srgb("c4c9cf"), .35, .3, bump=.15, bscale=5); gold = mat("gold", srgb("e0a63a"), .35, .3, bump=.6, bscale=7); cell = mat("cell", srgb("14255e"), .22, .6); grid = mat("grid", srgb("c28a3a"), .35, .8); blk = mat("blk", srgb("15161a"), .5); brass = mat("brass", srgb("d29a3c"), .34, .35, bump=.1, bscale=3, vary=.15); red = mat("red", srgb("b22a1e"), .4)
    trl = glow("trl", (1, .32, .06), 2.5, 1.0, (-60, 0)); trc = glow("trc", (.08, .45, 1), 3, 1.0, (-60, 0))
    def panel(c, w, h, par):
        box(c, (w, h, .05), cell, par); [box((c[0] + w * (k / 8 - .5), c[1], c[2] + .035), (.05, h, .02), grid, par) for k in range(9)]; [box((c[0], c[1] + h * (k / 3 - .5), c[2] + .035), (w, .05, .02), grid, par) for k in range(4)]
    # 太空站（桁架垂直於飛行方向，和真的一樣）
    r = racer("iss", 0, 0, 128, 24, 44, 0, 40, 30, 0, -90); box((0, 0, 0), (42, .9, .9), silver, r)
    for k in range(29): box((-21 + k * 1.5, 0, 0), (.12, 1.1, 1.1), white, r)
    for s in (-1, 1):
        for x in (13.5, 19.5): [panel((s * x, d * 9.3, 0), 4.6, 15, r) for d in (-1, 1)]; cyl((s * x, -2, 0), (s * x, 2, 0), .25, gold, r)
        box((s * 6, -4.5, -.6), (3.2, 7, .08), white, r)
    lathe([(-11, .5), (-10.4, 1.5), (-5, 1.5), (-4.6, 1.2), (-4.4, 1.55), (1, 1.55), (1.3, 1.2), (1.6, 1.6), (7.4, 1.6), (7.9, .7)], white, r, 36, -1.7); [cyl((-6 * 1, y, -1.7), (6, y, -1.7), 1.45, white, r, 32) for y in (5.4,)]; cyl((0, -8, -1.7), (0, -8, -5), 1.1, silver, r, 28); [panel((s * 4.6, -9, -1.7), 5.6, 2, r) for s in (-1, 1)]; ball((0, 2.2, -3.4), .9, blk, r)
    # 凡爾納砲彈
    r = racer("shell", -3, 0, 126, 9, 17, 0, 42, 30, -90, -8); r2 = empty("sh2", r); lathe([(-4.4, 1.7), (-4.2, 1.95), (1.2, 1.95), (2.6, 1.75), (3.9, 1.25), (4.8, .6), (5.2, .02)], brass, r2, 56)
    for y in (-4, -2.2, -.4, 1.2): lathe([(y, 2.03), (y + .22, 2.03)], gold, r2, 56); [ball((2.02 * math.cos(a * pi / 12), y + .11, 2.02 * math.sin(a * pi / 12)), .075, silver, r2, seg=10) for a in range(24)]
    for a in (0, pi / 2, pi, 1.5 * pi): e = empty("w", r2); e.rotation_euler.y = a; ball((0, .4, 1.93), .5, mat("lit", (1, .72, .3), .2, emit=9), e, (1, 1, .22)); tube([(.6 * math.cos(k * pi / 12), .4 + .6 * math.sin(k * pi / 12), 1.97) for k in range(25)], [.09] * 25, gold, e, 8)
    cyl((0, -60, 0), (0, -4.4, 0), .1, trl, r, 20, 1.5); UPD.append(lambda t, D, e=r2: setattr(e, "rotation_euler", (0, t * .35, 0)))
    # 阿波羅指揮艙（返航，防熱盾朝前）
    r = racer("apollo", 3.4, 0, 162, 9, 16, 0, 42, 30, -90, -90); r2 = empty("ap", r); lathe([(2.0, .02), (1.9, 1), (1.6, 1.8), (1.25, 1.97), (1.05, 1.97), (-1.6, .72), (-2.0, .45), (-2.3, .42)], silver, r2, 56); lathe([(2.08, .02), (1.98, 1), (1.68, 1.84), (1.4, 1.99)], mat("shield", srgb("4a2f20"), .8, bump=.5, bscale=5, emit=0), r2, 56)
    for a in range(5): e = empty("w", r2); e.rotation_euler.y = a * 2 * pi / 5; box((0, -.35, 1.36), (.45, .4, .1), blk, e, .05).rotation_euler.x = -.44
    pl = ball((0, 2.0, 0), 2.35, glow("pl", (1, .3, .05), 3, 6), r2, (1.0, .28, 1.0)); [cyl((0, -46, 0), (0, -2.2, 0), rr, glow("pt%d" % k, c, pw, 2.4, (-46, -2)), r, 28, .4) for k, (c, pw, rr) in enumerate((((1, .25, .03), 1.6, 2.1), ((1, .5, .15), 2.2, 1.1)))]; lamp((0, 4, 0), 3500, (1, .5, .2), r, 1)
    UPD.append(lambda t, D, e=pl: setattr(e, "scale", (1.0 + .03 * math.sin(t * 47), .28 + .04 * math.sin(t * 61), 1.0)))
    # 帕克太陽探測器（防熱盾朝太陽）
    r = racer("parker", 0, 0, 40, 14, 21, 0, 40, 44, -140, -90); hexa = [(2.4 * math.cos(a * pi / 4 + pi / 8), 2.4 * math.sin(a * pi / 4 + pi / 8)) for a in range(8)]; loft([(2.6, hexa), (3.0, hexa)], white, r, smooth=False); loft([(1.4, ring(1.0, n=8)), (2.6, ring(1.7, n=8))], blk, r, cap=False); loft([(-3, ring(1.05, n=6)), (1.2, ring(1.05, n=6))], gold, r, smooth=False); [panel((s * 2.4, .2, 0), 2.2, 1.1, r) for s in (-1, 1)]; [cyl((1.0 * math.cos(a), 1.6, 1.0 * math.sin(a)), (4.6 * math.cos(a), -1.2, 4.6 * math.sin(a)), .05, silver, r, 8) for a in (.8, 2.35, 3.9, 5.5)]; cyl((0, -3, 0), (0, -6.5, 0), .06, silver, r); cyl((0, -60, 0), (0, -3, 0), .05, trc, r, 20, 1.0)
    st = [cyl((0, -14, 0), (0, 0, 0), .025, glow("st", (.4, .65, 1), 2, 1), r, 6) for _ in range(46)]
    UPD.append(lambda t, D: [setattr(o, "location", ((3.5 + 8 * ((k * .618) % 1)) * math.cos(k * 2.4), 60 - 150 * ((t * 1.9 + k * .377) % 1), (3.5 + 8 * ((k * .618) % 1)) * math.sin(k * 2.4))) for k, o in enumerate(st)])

if PART == "globe":
    SUND = Vector((-.75, -.35, .45)).normalized(); stars(); g = ball((0, 0, 0), 5, earth_mat(.55), None, seg=192); atmos(5, 1.028, None, 5, 1.5); sun((-SUND).to_track_quat("-Z", "Y").to_euler(), 5, (1, .94, .85), .01); sun((1.2, 0, 2.6), .25, (.35, .55, 1), .5)
    def trail(name, col, R, n, w, par):
        """一整圈切成 n 小段，每段一個物件色（alpha 當亮度）：頭亮尾暗。"""
        m = bpy.data.materials.new(name); m.use_nodes = True; m.surface_render_method = "BLENDED"; N, L = m.node_tree.nodes, m.node_tree.links
        for k in list(N):
            if k.type == "BSDF_PRINCIPLED": N.remove(k)
        out = next(k for k in N if k.type == "OUTPUT_MATERIAL"); em = N.new("ShaderNodeEmission"); em.inputs[0].default_value = (*col, 1); em.inputs[1].default_value = 3.2; oi = N.new("ShaderNodeObjectInfo"); mx = N.new("ShaderNodeMixShader"); tr = N.new("ShaderNodeBsdfTransparent"); L.new(oi.outputs["Alpha"], mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
        S = []
        for i in range(n): a0, a1 = 2 * pi * i / n, 2 * pi * (i + 1.02) / n; S.append(tube([(R * math.cos(lerp(a0, a1, k / 3)), R * math.sin(lerp(a0, a1, k / 3)), 0) for k in range(4)], [w] * 4, m, par, 8))
        return S
    pf, pl = empty("pf"), empty("pl"); pf.rotation_euler = (.42, .12, 0); pl.rotation_euler = (-.38, .3, 0); TF = trail("tf", (1, .28, .03), 5.12, 90, .035, pf); TW = trail("tw", (.25, .65, 1), 5.75, 120, .055, pl)
    hf = ball((0, 0, 0), .13, glow("hf", (1, .5, .15), 14, .8), pf); hw = ball((0, 0, 0), .2, glow("hw", (.7, .9, 1), 18, .8), pl); a, b_, c_ = TL["fiber"], TL["light"], TL["outro"]
    def laps(t, D):
        g.rotation_euler = (.25, 0, -2.1 + t * .05); vf = 1 if P.get("teaser") else ss(a["start"] + .2, a["start"] + .9, t); vl = 1 if P.get("teaser") else ss(b_["start"] - .1, b_["start"] + .5, t)
        for S, h, R, per, v in ((TF, hf, 5.12, 40075 / 204500, vf), (TW, hw, 5.75, 40075 / 299792.458, vl)):      # 真實速度
            th = 2 * pi * (t / per % 1); h.location = (R * math.cos(th), R * math.sin(th), 0); h.scale = (max(v, .001),) * 3
            for i, o in enumerate(S): d = ((th - 2 * pi * (i + .5) / len(S)) % (2 * pi)) / (2 * pi); o.color = (1, 1, 1, v * (.1 + .9 * max(0, 1 - d * 1.35) ** 2))
    UPD.append(laps)

# =============================================================== 鏡頭與時間軸
def polar(az, el, d): a, e = math.radians(az), math.radians(el); return Vector((d * math.cos(e) * math.cos(a), d * math.cos(e) * math.sin(a), d * math.sin(e)))


NFR = int(round(max(s["start"] + s["dur"] for s in TL.values()) * FPS)); DS = [0.0] * (NFR + 2)
if PART != "globe":
    sg = [s for s in P["timeline"] if s["id"] in VIS]; v = VIS[sg[0]["id"]]
    for f in range(1, NFR + 2):
        t = f / FPS; tv = v0 = VIS[sg[0]["id"]]
        for k in range(1, len(sg)): tv = math.exp(lerp(math.log(tv), math.log(VIS[sg[k]["id"]]), ss(sg[k]["start"] - .4, sg[k]["start"] + 1.6, t)))
        DS[f] = DS[f - 1] + tv / FPS


def pose(i, t):
    r = RACERS[i]; s = TL[i]; u = (t - s["start"]) / s["dur"]; az, el, d, lk, ln = r["cam"]; return Vector((r["x"] + r["tgt"][0], r["tgt"][1], r["z"] + lk)), az + r["drift"] * (u - .5), el, math.log(d * (1.06 - .12 * u)), ln


def update(t):
    f = t * FPS; i0 = int(max(0, min(NFR, math.floor(f)))); D = 0 if PART == "globe" else lerp(DS[i0], DS[i0 + 1], f - i0)
    for fn in UPD: fn(t, D)
    if PART == "globe":
        s0, s1, s2 = TL["fiber"], TL["light"], TL["outro"]; u = ss(s0["start"], s0["start"] + 5, t); w = ss(s2["start"], s2["start"] + s2["dur"], t); d = lerp(17, 21, u) + 16 * w; p = polar(-90 + (t - s0["start"]) * 1.6, 12 + 8 * w, d)
        if P.get("teaser"): q = min(1, t / P["teaser"]); d = lerp(20, 15.5, q) * (1 - .62 * ss(.82, 1, q)); p = polar(-90 + 14 * q, 14 - 6 * q, d)      # 開場：地球＋兩道光，最後衝進大氣層
        camo.location = p; cam.lens = 42; camo.rotation_euler = (-p + Vector((0, 0, .1))).to_track_quat("-Z", "Y").to_euler(); return
    for k, i in enumerate(ORDER):
        r = RACERS[i]; s = TL[i]; o = r["root"]; a = s["start"]; e = a + s["dur"]
        ein = 1 - ss(a - .5, a + 1.5, t) if k else 0; y = r["enter"] * ein ** 1.4 if k else 0; last = k == len(ORDER) - 1
        if not last: y += r["leave"] * 2.2 * ss(e + .1, e + 2.4, t) ** 1.5
        vis = (t > a - .5 or k == 0) and (last or t < e + 2.4); o.location = (r["x"], y, r["z"]); o.scale = (1,) * 3 if vis else (1e-4,) * 3
    cur = 0
    for k, i in enumerate(ORDER):
        if t >= TL[i]["start"]: cur = k
    A = pose(ORDER[cur], t); w = 1.0
    if cur: w = ss(TL[ORDER[cur]]["start"], TL[ORDER[cur]]["start"] + 1.7, t)
    if w < 1: Z = pose(ORDER[cur - 1], t); A = tuple(Z[j].lerp(A[j], w) if j == 0 else lerp(Z[j], A[j], w) for j in range(5))
    tg, az, el, ld, ln = A
    if PART == "road" and t < TL["snail"]["start"]:                    # 開場：從公路上空一路降到蝸牛
        u = ss(TL["snail"]["start"] * .35, TL["snail"]["start"] - .2, t); ld = lerp(math.log(70 - 1.6 * t), ld, u ** 1.5); el = lerp(15, el, u); az = lerp(238 + 2.2 * t, az, u); tg = Vector((lerp(-6, tg.x, u), lerp(20, tg.y, u ** .5), lerp(5, tg.z, u ** .5)))
    p = tg + polar(az, el, math.exp(ld)); sh = .0016 * math.exp(ld) * min(1, .15 + 6 * abs(DS[i0 + 1] - DS[i0]) / 12)
    if PART == "road": p.z = max(p.z, .05); p += Vector((noise.noise(Vector((t * 9, 0, 0))), noise.noise(Vector((0, t * 9, 0))), noise.noise(Vector((0, 0, t * 9))))) * sh
    if PART == "road":
        s = TL["sr71"]; u = ss(s["start"] + s["dur"] - 3.2, s["start"] + s["dur"], t); tg = tg + Vector((0, 160 * u * u, 90 * u * u)) * .93
    camo.location = p; cam.lens = ln; camo.rotation_euler = (tg - p).to_track_quat("-Z", "Y").to_euler()


if PART == "orbit":
    for o in sc.objects:
        if o.type == "MESH" and o != g: MODELS.objects.link(o)
    SUN1.light_linking.receiver_collection = MODELS
# 發光／透明物不投影（太陽光暈球會把太陽擋住）
for o in sc.objects:
    if o.type == "MESH" and o.data.materials and o.data.materials[0] and (o.data.materials[0].surface_render_method == "BLENDED" or o.data.materials[0].name.startswith(("rg", "dia"))): o.visible_shadow = False
r = sc.render; r.engine = next((e for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT") if e in [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] or True), "BLENDER_EEVEE")
r.resolution_x, r.resolution_y = P.get("res", [1920, 1080]); r.resolution_percentage = 100; r.fps = FPS; r.image_settings.file_format = "JPEG" if P.get("jpeg", True) else "PNG"; r.image_settings.quality = 95
for k, v in (("taa_render_samples", P.get("samples", 16)), ("use_shadows", True), ("shadow_step_count", 4), ("use_raytracing", False)):
    try: setattr(sc.eevee, k, v)
    except Exception as ex: print("eevee", k, ex)
sc.view_settings.view_transform = "AgX"
try: sc.view_settings.look = "AgX - Medium High Contrast"
except Exception: pass
sc.view_settings.exposure = P.get("exposure", 0 if PART == "road" else .1)
BLUR = P.get("blur", True)


def frame(f):
    t = f / FPS; sc.frame_set(1); update(t); bpy.context.view_layer.update()
    r.filepath = os.path.join(OUT, f"f{f:05d}" + (".jpg" if P.get("jpeg", True) else ".png"))
    if os.path.exists(r.filepath) and not P.get("force"): return
    bpy.ops.render.render(write_still=True)


T0 = time.time(); L_ = P.get("stills") or range(P["frames"][0], P["frames"][1])
for n, f in enumerate(L_): frame(f)
print(f"DONE {len(list(L_))} frames {time.time() - T0:.1f}s")
