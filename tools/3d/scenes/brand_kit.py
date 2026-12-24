"""三頻道門面（大頭貼 800²、橫幅底圖 2560×1440）：全程式建模，同一套規則：純色底＋一個粗符號。
用法 blender -b --factory-startup -P brand_kit.py -- <impact|how|versus> <avatar|banner> out.png
字由 brand_text.py 疊上（橫幅的字要在正中 1546×320 內）。"""
import bpy, math, sys, random
from mathutils import Vector
which, mode, out = sys.argv[sys.argv.index("--") + 1:][:3]
av = mode == "avatar"
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; rng = random.Random(4)
def srgb(h): return tuple((c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for c in (int(h[i:i+2], 16) / 255 for i in (0, 2, 4)))
def mat(h, r=.38, metal=0, e=0):
    m = bpy.data.materials.new(h); m.use_nodes = True; b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); c = (*srgb(h), 1)
    b.inputs["Base Color"].default_value = c; b.inputs["Roughness"].default_value = r; b.inputs["Metallic"].default_value = metal
    if e: b.inputs["Emission Color"].default_value = c; b.inputs["Emission Strength"].default_value = e
    return m
def new(name, V, F, m, bev=.04):
    me = bpy.data.meshes.new(name); me.from_pydata(V, [], F); me.update(); o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    if m: me.materials.append(m)
    if bev: k = o.modifiers.new("b", "BEVEL"); k.width = bev; k.segments = 4; k.limit_method = "ANGLE"; k.angle_limit = math.radians(40)
    return o
def prism(P, y0, y1, m, bev=.04):            # P：x,z 逆時針；y0 是朝鏡頭那面
    n = len(P); V = [(x, y0, z) for x, z in P] + [(x, y1, z) for x, z in P]
    return new("p", V, [tuple(range(n)), tuple(range(2*n-1, n-1, -1))] + [(i, i+n, (i+1) % n + n, (i+1) % n) for i in range(n)], m, bev)
def plate(P, d, m, bev=.035):               # 凹多邊形用 2D 曲線填面：一般 ngon 加倒角會破面
    c = bpy.data.curves.new("k", "CURVE"); c.dimensions = "2D"; c.fill_mode = "BOTH"; c.extrude = d; c.bevel_depth = bev; c.offset = -bev
    sp = c.splines.new("POLY"); sp.points.add(len(P) - 1); sp.use_cyclic_u = True
    for q, (x, z) in zip(sp.points, P): q.co = (x, z, 0, 1)
    o = bpy.data.objects.new("k", c); sc.collection.objects.link(o); c.materials.append(m); o.rotation_euler = (math.pi / 2, 0, 0); return o
def disc(r, n=160): return [(r*math.cos(2*math.pi*i/n), r*math.sin(2*math.pi*i/n)) for i in range(n)]
def cut(P, keep):                            # 折線切圓：keep(x,z) 有號距離，>=0 留下（取樣細，邊緣乾淨）
    o = []
    for i in range(len(P)):
        a, b = P[i], P[(i+1) % len(P)]; ka, kb = keep(*a), keep(*b)
        if ka >= 0: o.append(a)
        if ka * kb < 0: t = ka / (ka - kb); o.append((a[0]+t*(b[0]-a[0]), a[1]+t*(b[1]-a[1])))
    return o
def ball(c, r, m, s=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=r, location=c); o = bpy.context.object; o.scale = s; o.data.materials.append(m); bpy.ops.object.shade_smooth(); return o
def cyl(a, b, r, m, r2=None, bev=.05):
    a, b = Vector(a), Vector(b); d = b - a
    bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=r, radius2=r if r2 is None else r2, depth=d.length, location=(a+b)/2); o = bpy.context.object
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler(); o.data.materials.append(m); bpy.ops.object.shade_smooth_by_angle(angle=.6)
    if bev: k = o.modifiers.new("b", "BEVEL"); k.width = bev; k.segments = 3; k.limit_method = "ANGLE"
    return o
def cube(c, s, m, rot=(0, 0, 0), bev=.05):
    x, y, z = (k/2 for k in s); V = [(a*x, b*y, d*z) for a in (-1, 1) for b in (-1, 1) for d in (-1, 1)]
    o = new("c", V, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], m, bev); o.location = c; o.rotation_euler = rot; return o
def wedge(o, c, s, rot=(0, 0, 0)):           # 挖掉一塊，露出裡面
    k = cube(c, s, o.data.materials[0], rot, 0); k.hide_render = True; b = o.modifiers.new("w", "BOOLEAN"); b.operation = "DIFFERENCE"; b.object = k; b.solver = "EXACT"
BG = {"impact": "FFC400", "how": "0A5CFF", "versus": "E3142B"}[which]
W, K = mat("FFFFFF"), mat("111114", .3)
if which == "impact":                        # 撞裂的圓：裂縫就是 W（Wrecktonic）
    if av:
        L = [(-2.6, 1.25), (-1.12, -1.0), (0, .62), (1.12, -1.0), (2.6, 1.25)]
        def lineabove(d):
            Q = [(x, z + d) for x, z in L]; R = 2.12; c = [p for p in disc(R, 720)]
            f = lambda x: next(a[1]+(b[1]-a[1])*(x-a[0])/(b[0]-a[0]) for a, b in zip(Q, Q[1:]) if a[0] <= x <= b[0])
            return Q, c, f
        Q, C, f = lineabove(.24); up = [p for p in C if p[1] >= f(p[0])]; up.sort(key=lambda p: math.atan2(p[1], p[0]))
        plate(up + [q for q in Q if q[0]**2+q[1]**2 < 2.1**2], .3, K)
        Q, C, f = lineabove(-.24); lo = [p for p in C if p[1] <= f(p[0])]; lo.sort(key=lambda p: math.atan2(p[1], p[0]) % (2*math.pi) if p[0] < 0 or p[1] < 0 else math.atan2(p[1], p[0]) + 2*math.pi)
        plate(lo + [q for q in Q[::-1] if q[0]**2+q[1]**2 < 2.1**2], .3, K)
    else:
        S = mat("1B1B20", .22, .6); R = [mat("FF4B12"), W, K]
        ball((-9.2, 0, .1), 1.85, S); cyl((-9.2, 0, 1.8), (-10.6, 0, 9), .13, K); cyl((-9.23, 0, 1.75), (-9.33, 0, 2.3), .42, S)
        for i in range(10):
            for j in range(-6, 7):
                d = max(0, 1 - abs(j) / 5.) ; x = 9.0 + (i % 4) * .92; 
                if i >= 4: continue
                p = d * (1.1 + rng.random() * 1.2) * (1.4 - i * .3)
                cube((x + p * .7, -rng.random() * p, j * .92 + (rng.random() - .5) * p * .7), (.86, .86, .86), R[(i + j) % 3], tuple((rng.random() - .5) * p * .9 for _ in range(3)))
        for _ in range(26):
            s = .1 + .2 * rng.random(); cube((7.7 + 2.2 * rng.random(), -1 - rng.random(), (rng.random() - .5) * 7), (s, s, s), R[rng.randrange(3)], tuple(rng.random() * 3 for _ in range(3)), .02)
elif which == "how":                         # 切開錯位的圓：外殼、內層、核心（Slicepedia）
    Y, O = mat("FFD21F", .35, 0, .25), mat("FF6A13")
    def sliced(R, cx=0, cz=0, sh=.42, gap=.09, th=math.radians(38)):
        nx, nz = -math.sin(th), math.cos(th); tx, tz = math.cos(th), math.sin(th)
        for s in (1, -1):
            for k, (r, m) in enumerate(((1, W), (.74, O), (.4, Y))):
                P = cut(disc(R * r, 240), lambda x, z: s * (nx * x + nz * z))
                o = prism(P, -.3 - .09 * k, .3, m, .03); o.location = (cx + s * (tx * sh + nx * gap), 0, cz + s * (tz * sh + nz * gap))
    if av: sliced(1.95)
    else:
        G = mat("C9D3E6", .3, .5)
        # 左：切開的星球；右：切開的電池與齒輪
        for j, (r, m) in enumerate(((2.0, W), (1.62, O), (1.05, Y))):
            o = ball((-9.3, 0, 0), r, m)
            if r > 1.1: e = 1.6 + .07 * j; wedge(o, (-9.3 + e, -e, e), (3.2, 3.2, 3.2))
        for j, (r, x1, m) in enumerate(((1.15, 0, K), (.92, .12, G), (.62, .2, O), (.28, .7, Y))):
            o = cyl((8.3 - x1, 0, 0), (12.4, 0, 0), r, m, bev=.04)
            if r > .3: e = 1.2 + .06 * j; wedge(o, (10.2, -e, e), (3.0 - .36 * j, 2.4, 2.4))
        T = 12
        gear = [(( 1.25 if (i // 2) % 2 else 1.0) * math.cos(math.pi * (i + .5) / T), (1.25 if (i // 2) % 2 else 1.0) * math.sin(math.pi * (i + .5) / T)) for i in range(2 * T)]
        for (x, z, s, m) in ((10.6, 4.9, 1.5, W), (8.0, -5.0, 1.5, O), (-11.0, 5.0, 1.5, O), (-7.6, -5.0, 1.5, W)):
            o = prism([(a * s, b * s) for a, b in gear], -.25, .25, m, .02); o.location = (x, .5, z); c = cyl((x, -.6, z), (x, 1.2, z), .42 * s, mat(BG, .6, 0, .6), bev=0)
else:                                        # 巨大的 V 對小小的 s：大小懸殊就是頻道主題
    def letter(P, y0, m, x, z, s): o = prism([(a * s, b * s) for a, b in P], y0, .4, m, .06); o.location = (x, 0, z); return o
    V = [(-1, 1), (-.36, 1), (0, -.12), (.36, 1), (1, 1), (.32, -1), (-.32, -1)]
    if av:
        letter(V[::-1], -.5, W, -.36, .06, 1.3)
        cu = bpy.data.curves.new("s", "FONT"); cu.body = "S"; cu.font = bpy.data.fonts.load("/System/Library/Fonts/Supplemental/Arial Black.ttf"); cu.size = 2.0; cu.extrude = .4; cu.bevel_depth = .03; cu.align_x = "CENTER"; cu.align_y = "CENTER"
        o = bpy.data.objects.new("s", cu); sc.collection.objects.link(o); cu.materials.append(mat('FFD21F', .4, 0, .2)); o.location = (1.08, -.35, -.66); o.rotation_euler = (math.pi / 2, 0, 0)
    else:
        G = mat("FFC400", .3); D = mat("7A0615", .5)
        cyl((-11.9, 0, -2.0), (-11.9, 0, -1.72), .11, W, bev=0); ball((-11.9, 0, -1.6), .1, W)                          # 人
        cube((-10.9, 0, -1.8), (.8, .6, .22), G); cube((-10.95, 0, -1.6), (.42, .5, .22), G)                              # 車
        for x in (-11.15, -10.65): cyl((x, -.36, -1.92), (x, .3, -1.92), .1, K, bev=0)
        cube((-9.8, 0, -1.45), (.7, .7, 1.1), W); prism([(-10.25, -.9), (-9.35, -.9), (-9.8, -.4)], -.45, .45, K)          # 房子
        cyl((-8.6, 0, -1.9), (-8.6, 0, .55), .36, W); cyl((-8.6, 0, .55), (-8.6, 0, 1.5), .36, K, .02)                    # 火箭
        for s in (-1, 1): prism([(-8.6 + s * .3, -1.2), (-8.6 + s * .85, -2.0), (-8.6 + s * .3, -1.9)][::s], -.06, .06, K)
        cube((-10.2, .3, -2.15), (5.2, 1.6, .22), D)
        ball((12.0, 2, .1), 2.7, G)                                                                                        # 巨大行星與環
        bpy.ops.mesh.primitive_torus_add(major_radius=3.75, minor_radius=.26, major_segments=160, location=(12.0, 2, .1), rotation=(math.radians(74), math.radians(18), 0)); o = bpy.context.object; o.scale = (1, 1, .25); o.data.materials.append(W); bpy.ops.object.shade_smooth()
        ball((8.5, -1, 1.45), .34, K)
bpy.ops.mesh.primitive_plane_add(size=90, location=(0, 6, 0), rotation=(math.pi / 2, 0, 0)); bg = mat(BG, 1, 0, .0); bpy.context.object.data.materials.append(bg)
b = next(n for n in bg.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Specular IOR Level"].default_value = 0; b.inputs["Emission Color"].default_value = (*srgb(BG), 1); b.inputs["Emission Strength"].default_value = 1
def area(p, s, e): 
    d = bpy.data.lights.new("a", "AREA"); d.energy = e; d.size = s; o = bpy.data.objects.new("a", d); sc.collection.objects.link(o); o.location = p; o.rotation_euler = (-Vector(p)).to_track_quat("-Z", "Y").to_euler()
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; n = next(k for k in w.node_tree.nodes if k.type == "BACKGROUND"); n.inputs[0].default_value = (1, 1, 1, 1); n.inputs[1].default_value = .6
k = .8 if av else 3.4
area((-5, -9, 8), 4, 900 * k); area((7, -9, 2), 6, 260 * k)
c = bpy.data.cameras.new("c"); c.type = "ORTHO"; c.ortho_scale = 4.9 if av else 25.6; o = bpy.data.objects.new("c", c); sc.collection.objects.link(o); sc.camera = o; o.location = (0, -30, 0); o.rotation_euler = (math.pi / 2, 0, 0)
sc.render.resolution_x, sc.render.resolution_y = (800, 800) if av else (2560, 1440)
sc.render.engine = "CYCLES"; sc.cycles.samples = 32; sc.cycles.use_denoising = True; sc.view_settings.view_transform = "Standard"; sc.render.filepath = out
bpy.ops.render.render(write_still=True)
