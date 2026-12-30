"""時間軸、動作、鏡頭、算圖。Blender -b -P shot.py -- <模式> [選項]"""
import sys, os, math, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.expanduser("~/ai-studio/tools/3d/scenes"))
import bpy, numpy as np
from mathutils import Matrix, Vector
A = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
opt = dict(a.split("=", 1) for a in A if "=" in a)
FPS = 24; DUR = 25.3; NF = int(DUR * FPS)
bpy.ops.wm.read_factory_settings(use_empty=True)
import world as W, rider as R
sc = bpy.context.scene
V8 = 15.0
G = 9.81; CR = float(opt.get("cr", .30))

# ------------------------------------------------ 影片時間 → 場景時間
VT = [0, 2.0, 7.85, 13.95, 14.45, 20.6, 20.95, 25.4]
TT = [0, 2.0, 2.0, 7.30, 7.68, 8.80, 9.13, 13.58]


def tau(t):
    return float(np.interp(t, VT, TT))


def sb(x): return V8 * (x - 2)                         # 藍車弧長
def sr(x): return sb(x) + float(np.interp(x, [0, 2, 5, 13], [5.6, 5.6, 6.6, 8.0]))   # 紅車
def e3(t): return t * t * (3 - 2 * t)


def tcross(f, s):                                     # f(x)=s 的時間
    a, b = -3., 20.
    for _ in range(50):
        m = (a + b) / 2
        if f(m) < s: a = m
        else: b = m
    return a


class Mover:
    def __init__(s, f, whip): s.f, s.whip, s.vz = f, whip, 3.7 + 1.2 * whip; s.t0 = tcross(f, W.LIP - .2); s.z0 = W.P(W.LIP - .2)[2]; s.t1 = s._land()

    def _land(s):
        x = s.t0 + .3
        while s.z0 + s.vz * (x - s.t0) - G / 2 * (x - s.t0) ** 2 > W.P(s.f(x))[2]: x += .004
        return x

    def pitch(s, x):
        k = np.linspace(-.16, .16, 9); return float(np.mean([s.at(x + q)[6] for q in k]))

    def at(s, x):
        q = s.f(x); p = W.P(q) + W.left(q) * (.16 if s.whip == 0 else -.20); a = W.psi(q)
        def slope(k):
            if s.whip and k < W.LIP: k = min(k, W.LIP - .70)      # 不跨過起跳台的斷崖，否則離台前一格會往前栽
            return math.atan2(W.P(k + .62)[2] - W.P(k - .55)[2], 1.17)
        pit = slope(q); air = 0.; yaw = roll = 0.
        cur = (W.psi(q + 2.5) - W.psi(q - 1)) / 3.5; roll = max(-.45, min(.45, -cur * V8 * V8 / G * .50))
        u = (x - s.t0) / (s.t1 - s.t0)
        if 0 < u < 1:
            k = x - s.t0; p[2] = max(p[2], s.z0 + s.vz * k - G / 2 * k * k); air = math.sin(math.pi * u)
            p0, p1 = slope(W.LIP - .8), slope(s.f(s.t1) + .3); pit = p0 + (p1 - p0) * e3(u) + s.whip * .16 * air
            w = e3(min(1, u / .5)) * e3(min(1, (1 - u) / .42)); yaw = -s.whip * 1.12 * w; roll = roll * (1 - w) + s.whip * .42 * w
        if s.whip == 0:                                   # 藍車（鏡頭車）：過起跳台時把車頭壓平
            f = e3(min(1, max(0, (x - s.t0 + .42) / .40))) * (1 - e3(min(1, max(0, (x - s.t0 - .15) / .5)))); pit = pit * (1 - f) + math.radians(2) * f
        gr = 1 - (0 < u < 1); roll += gr * (.045 * math.sin(x * 5.3 + 2 * s.whip) + .022 * math.sin(x * 12.7 + 1))      # 車子在身體下左右晃
        # 顛簸
        bump = (1 - (0 < u < 1)) * (.016 * math.sin(x * 31 + s.whip) + .012 * math.sin(x * 53.7 + 1) + .02 * max(0, math.sin(x * 8.7)) ** 6); p[2] += bump + .012
        pit += (1 - (0 < u < 1)) * .012 * math.sin(x * 27 + 2)
        hit = math.exp(-max(0, x - s.t1) / .16) * (x > s.t1); pre = math.exp(-((x - s.t0 + .10) / .22) ** 2)
        c = .62 + CR + .10 * math.sin(x * 9.1 + s.whip) + .035 * math.sin(x * 24) + .55 * hit + .35 * pre + .25 * air
        M = Matrix.Translation(p) @ Matrix.Rotation(a + yaw, 4, "Z") @ Matrix.Rotation(pit, 4, "X") @ Matrix.Rotation(roll, 4, "Y")
        st = .085 * math.sin(x * 7.3 + s.whip) + .03 * math.sin(x * 19) + cur * .8 + .25 * s.whip * air
        return M, q / .372, st, max(0, min(1, c)), roll, air, pit


blue, red = Mover(sb, 0.), Mover(sr, 1.)


# ------------------------------------------------ 鏡頭
def look(p, d, roll=0.):
    q = Vector(d).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    return Matrix.Translation(p) @ q @ Matrix.Rotation(roll, 4, "Z")


def wob(x, k, a, f): return a * (math.sin(x * f + k) + .6 * math.sin(x * f * 2.13 + 2.1 * k) + .35 * math.sin(x * f * 4.7 + 3.7 * k)) / 1.95


def cam_chase(x):
    """空拍追車：從遠處衝到車後"""
    K = [0, .5, 1.05, 1.6, 2.0]
    I = lambda v: float(np.interp(x, _kx, W.gauss1(np.interp(_kx, K, v), 14)))
    s = sb(x); dist, lat, h = I([31, 17, 7.4, 4.1, 3.45]), I([-3., -2.2, -1.2, -.95, -.92]), I([8.4, 5.4, 3.3, 2.7, 2.5])
    p = W.P(s) - np.array([-math.sin(W.psi(s - dist / 2)), math.cos(W.psi(s - dist / 2)), 0]) * dist + W.left(s) * lat; p[2] = W.P(s)[2] + h
    yaw, pit = W.psi(s - min(dist, 6) / 2) + math.radians(I([-3, -1, 2, 4, 4])), math.radians(I([-13, -15, -19, -22, -23]))
    d = (-math.sin(yaw) * math.cos(pit), math.cos(yaw) * math.cos(pit), math.sin(pit)); return Vector(p), Vector(d), 72.


_kx = np.linspace(-.5, 2.5, 301)


def cam_pov(x):
    M = blue.at(x)[0]; s = sb(x); g = sum(math.atan2(W.P(s + q + 1)[2] - W.P(s + q - 1)[2], 2) for q in (-2, 0, 2, 4, 6, 9)) / 6
    k = e3(min(1, max(0, (x - blue.t0 + 1.32) / .80))) * (1 - e3(min(1, max(0, (x - blue.t0 - .22) / .72))))        # 飛躍：抬頭看天
    pit = (.62 * g - math.radians(26)) * (1 - k) - math.radians(4.0) * k; rel = blue.pitch(x) - pit
    dn = min(.80, max(.17, .64 * math.tan(min(.95, max(.1, math.radians(21) + rel)))))                              # 把手固定在畫面八成高
    p = M @ Vector((0, -.10, 1.045 + dn)); a = .55 * W.psi(s + 1.) + .45 * W.psi(s + 7)
    d = Vector((-math.sin(a) * math.cos(pit), math.cos(a) * math.cos(pit), math.sin(pit))); return p, d, 100.


def camera(t):
    x = tau(t)
    if t <= 7.85: p, d, f = cam_chase(x); rl = wob(x, 3, .012, 6)
    elif t < 8.27:
        k = ((t - 7.85) / .42) ** 1.35; a, b = cam_chase(2.0), cam_pov(x); off = a[0] - Vector(W.P(sb(2.0))); a0 = Vector(W.P(sb(x))) + off
        p = a0.lerp(b[0] + Vector((0, 0, .12)), k); d = a[1].lerp(b[1], e3(k)); f = 72 + 28 * k; rl = 0
    else: p, d, f = cam_pov(x); rl = .62 * -blue.at(x)[4] + wob(x, 5, .014, 7)
    sh = (.007 if t < 8.27 else .016) * (0 if 2 <= t <= 7.85 else 1)
    d = Vector(d).normalized() + Vector((wob(x, 1, sh, 17), 0, wob(x, 2, sh, 21)))
    return look(p, d, rl), f


def sundir(t):
    """太陽：山脊段從右側打（左坡進陰影），飛躍前轉到前方逆光"""
    k = e3(min(1, max(0, (t - 9.) / 4.6))); az, el = math.radians(84 + (27 - 84) * k), math.radians(33 + (19 - 33) * k)
    return Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))


def setup():
    W.build(draft="draft" in A); W.light()
    b = R.Rider("B", (.022, .085, .40), (.72, .72, .69), ((.76, .76, .74), (.62, .62, .61)), (.045, .045, .05), (.030, .030, .033), (.035, .035, .038), pov=True, mask=1.)
    r = R.Rider("R", (.50, .028, .022), (.10, .012, .012), ((.46, .030, .022), (.30, .022, .018)), (.05, .05, .055), (.030, .030, .033), (.05, .05, .06), mask=.5)
    c = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(c); sc.camera = c; c.data.clip_start, c.data.clip_end = .06, 12000
    birds()
    return b, r, c


BIRD = []


def birds():
    k = R.mat("bird", (.012, .012, .014), .8, mask=0.); g = np.random.default_rng(5); ctr = W.P(180) + np.array([-24, 30, 34.])
    for i in range(34):
        far = i > 24; o = W.mesh(f"bird{i}", np.array([[0, .55, 0], [0, -.55, 0], [-1.15, 0, 0], [1.15, 0, 0]], float), np.array([[0, 2, 1], [0, 1, 3]]), k, None, False); BIRD.append((o, ctr + (g.normal(size=3) * (11, 9, 5) if not far else g.normal(size=3) * (9, 9, 1.5) + (34, 30, -8)), g.uniform(0, 6), g.uniform(.8, 1.3)))


def frame(t, b, r, c):
    x = tau(t)
    for o, m, k in ((b, blue, 0), (r, red, 1)):
        M, roll, st, cr, ln, air, _ = m.at(x); o.update(M, roll, st, cr, ln * -.5, -st * .6 + .25 * air * k, x)
    b.show(t >= 8.22)
    for o in bpy.data.objects:
        if o.type == "LIGHT": o.rotation_mode = "QUATERNION"; o.rotation_quaternion = sundir(t).to_track_quat("Z", "Y")
    mw, f = camera(t); c.matrix_world = mw; c.data.angle = math.radians(f)
    s = sb(x) - (30 if t < 8 else 1.)
    for o, s0, s1 in W.CHUNKS:
        o.hide_render = s1 < s - 4 or s0 > s + (150 if "grass" not in o.name and "flower" not in o.name and "rock" not in o.name else 95 if "B" in o.name else 62)
    for i, (o, p, ph, z) in enumerate(BIRD):
        fl = .45 * math.sin(x * 17 * z + ph); v = o.data.vertices; v[2].co.z = v[3].co.z = fl * 1.8; o.location = Vector(p) + Vector((x * 2.2, x * 1.1, .8 * math.sin(x * .9 + ph))); o.rotation_euler = (0, 0, -1.1 + .2 * math.sin(ph)); o.data.update()


def engine(w, h, spp):
    sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x, sc.render.resolution_y = w, w * 17 // 30; sc.render.resolution_percentage = 100; e = sc.eevee
    e.taa_render_samples = spp; e.use_shadows = True; e.shadow_ray_count = 1; e.shadow_step_count = 4; e.use_fast_gi = True; e.fast_gi_method = "GLOBAL_ILLUMINATION" if False else e.fast_gi_method
    e.use_raytracing = opt.get("rt", "1") == "1"            # 開了才有接觸陰影、環境遮蔽
    if e.use_raytracing: e.ray_tracing_options.trace_max_roughness = 0.; e.fast_gi_method = "GLOBAL_ILLUMINATION"; e.fast_gi_distance = 6.; e.fast_gi_ray_count = 2; e.fast_gi_step_count = 8; e.fast_gi_resolution = "2"; e.ray_tracing_options.resolution_scale = "2"
    try: e.shadow_pool_size = "1024"
    except TypeError: pass
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = 0.; sc.render.fps = FPS
    vl = sc.view_layers[0]; vl.use_pass_z = True; a = vl.aovs.add(); a.name = "mask"; a.type = "VALUE"; sc.render.use_motion_blur = False


def clay(vl):
    k = W.K("clay"); k.base((.62, .62, .62), .9); m = k.haze(); return m


def wire():
    """3D MESH 畫面：每株一個亂數色，地面青色加格線"""
    k = W.K("wire"); r = k.n("ObjectInfo").outputs["Random"]; h = k.n("CombineColor"); h.mode = "HSV"; k.L.new(r, h.inputs[0]); h.inputs[1].default_value, h.inputs[2].default_value = .62, .55
    sp = k.n("SeparateXYZ"); k.L.new(k.pos(), sp.inputs[0]); cd = k.n("CameraData").outputs["View Distance"]; cell = 1.
    ln = [k.math("LESS_THAN", k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", k.math("MULTIPLY", sp.outputs[i], 2.4)), .5)), k.math("ADD", .02, k.math("MULTIPLY", cd, .0012))) for i in (0, 1)]
    g = k.math("MAXIMUM", *ln); oi = k.n("ObjectInfo"); base = k.mix(oi.outputs["Alpha"], oi.outputs["Color"], h.outputs[0]); k.base(k.mix(k.math("MULTIPLY", g, k.math("MULTIPLY", k.math("SUBTRACT", 1., oi.outputs["Alpha"]), .7)), base, (.02, .10, .11)), .9); return k.haze()


def png(path, t, b, r, c):
    frame(t, b, r, c); sc.render.image_settings.media_type = "IMAGE"; sc.render.image_settings.file_format = "PNG"; sc.render.filepath = path; bpy.ops.render.render(write_still=True)


def exr(path, t, b, r, c):
    frame(t, b, r, c); im = sc.render.image_settings; im.media_type = "MULTI_LAYER_IMAGE"; im.file_format = "OPEN_EXR_MULTILAYER"; im.color_depth = "16"; im.exr_codec = "DWAA"; sc.render.filepath = path; bpy.ops.render.render(write_still=True)


def meta(t):
    """後製要的：前後半個快門的相機、紅車後輪位置、太陽方向"""
    x = tau(t); live = (tau(t + .02) - tau(t - .02)) / .04
    if 1.95 <= t <= 7.9: live = 1.
    dt = .5 / FPS * live * 1.2; o = {}
    if 1.95 <= t <= 7.86:                              # 定格：模糊照行進中的速度
        q = [cam_chase(2.0 - dt), cam_chase(2.0 + dt)]; ms = [look(p, d) for p, d, _ in q]; m0 = camera(t)[0]
        mid = look(*cam_chase(2.0)[:2]); ms = [m0 @ mid.inverted() @ m for m in ms]
    else:
        h = dt / max(live, .05); lo, hi = (8.271, 99) if t >= 8.27 else (7.86, 8.269) if t > 7.86 else (0, 1.999)
        ms = [camera(min(hi, max(lo, t + q)))[0] for q in (-h, h)]
    m, f = camera(t); o["m"] = [list(map(list, k)) for k in (m, *ms)]; o["f"] = f; o["x"] = x; o["sun"] = list(W.SUN); o["dt"] = dt
    pf = []
    for mv, col in ((red, 1), (blue, 0)):
        if col == 0 and t > 7.95: continue
        for i in range(46):
            a = i * .030 + (x % .030); y = x - a; M, *_, air, _ = mv.at(y)
            if air > 0: continue
            g = np.random.default_rng(int(round(y / .030)) + 777 * col + 5000); w = M @ Vector((0, -.60, .06)); v = g.normal(size=3) * (.42, .42, .22) + (0, 0, .42)
            boost = 1 + 2.2 * math.exp(-max(0, y - mv.t1) / .18) * (y > mv.t1) + 1.2 * math.exp(-((y - mv.t0) / .12) ** 2)
            pf.append([*(np.array(w) + v * a * (1 - .3 * a)), .10 + .62 * a ** .7, float((1 - a / 1.4) ** 1.5 * min(1, a / .05) * boost), float(g.uniform(0, 50))])
    o["puff"] = pf; return o


if "events" in A:
    print("EV 藍起跳 %.2f 落地 %.2f 紅起跳 %.2f 落地 %.2f" % tuple(float(np.interp(q, TT[2:], VT[2:])) for q in (blue.t0, blue.t1, red.t0, red.t1))); sys.exit()


if __name__ == "__main__":
    import json
    t0 = time.time(); b, r, c = setup(); R.POLE[:] = [float(q) for q in opt.get("pole", ".60,-.45,-.50").split(",")]; print("建好", round(time.time() - t0, 1), "秒", flush=True)
    vl = sc.view_layers[0]
    if A[0] == "still":
        engine(int(opt.get("w", 960)), int(opt.get("w", 960)) * 9 // 16, int(opt.get("spp", 12)))
        for t in map(float, opt["t"].split(",")):
            png(f"{HERE}/out/{opt.get('tag', 'a')}_{t:05.2f}.png", t, b, r, c)
    if A[0] == "exr":                                  # 影格：f=清單或 a-b；ps=base,clay,wire
        engine(int(opt.get("w", 1280)), int(opt.get("w", 1280)) * 9 // 16, int(opt.get("spp", 20))); D = opt["dir"]; os.makedirs(D, exist_ok=True)
        fr = []
        for q in opt["f"].split(","):
            q, _, st = q.partition(":"); a, *z = q.split("-"); fr += range(int(a), int(z[0]) + 1 if z else int(a) + 1, int(st or 1))
        ov = dict(base=None, clay=clay(0), wire=wire())
        for ps in opt.get("ps", "base").split(","):
            vl.material_override = ov[ps]; t1 = time.time(); k = 0
            for f in fr:
                p = f"{D}/{ps}_{f:04d}.exr"
                if os.path.exists(p): continue
                json.dump(meta(f / FPS), open(f"{D}/m_{f:04d}.json", "w")); exr(p, f / FPS, b, r, c); k += 1
            print(ps, k, "格", round(time.time() - t1, 1), "秒", flush=True)
