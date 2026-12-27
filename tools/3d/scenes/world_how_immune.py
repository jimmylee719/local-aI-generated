"""手指被木刺刺到，免疫系統怎麼反應（2026-12-27，頻道 B「Slicepedia」，虛擬題，20 秒循環格式）。
真實情境：指腹壓到木板上豎起的木刺。一次一件事：
  1 沿著木刺鑽進皮膚：綠色細菌跟著木刺進來、一隻變兩隻
  2 藍色巨噬細胞（本來就住在組織裡）包住一隻，放出橘色訊號
  3 訊號飄到血管：血管變寬、血流變多（外面看就是紅、熱、腫）
  4 白色嗜中性球在血管壁上滾、停住、從兩片內皮細胞的縫擠出來
  5 一群嗜中性球沿著訊號爬過去，把細菌一隻隻包住
  6 退回手指：又紅又腫，抬起來消掉，接回第 1 格
對應：綠棒＝細菌、藍＝巨噬細胞、白＋紫核＝嗜中性球、橘點＝細胞激素／趨化因子、紅圓盤＝紅血球。
形狀不調關鍵格：細胞表面＝方向的函數（星形），包住細菌＝球和膠囊的平滑聯集；擠過血管壁＝兩個球加細頸、總體積不變；
追細菌的路徑由 simulate() 跑出來（趨化＋互相推開＋避開木刺）。簡化：細菌放大、時間從幾小時壓到幾秒。觀眾在 -Y。
用法：Blender -b --factory-startup -noaudio -P world_how_immune.py -- params.json outdir
"""
import bpy, bmesh, math, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, Quaternion

T00 = time.time()
argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = os.path.abspath(argv[1]); os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; FPS = 24; NF = 468; sc.render.fps = FPS
rng = np.random.default_rng(11); STATS = {}


def ss(x, a=0.0, b=1.0):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def lerp(a, b, t): return a + (b - a) * t


def pchip(xs, ys, x):
    n = len(xs); h = [xs[i + 1] - xs[i] for i in range(n - 1)]; d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]; m = [0.0] * n
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    x = min(max(x, xs[0]), xs[-1]); i = min(n - 2, max(0, int(np.searchsorted(xs, x, "right")) - 1)); t = (x - xs[i]) / h[i]
    return (2 * t**3 - 3 * t * t + 1) * ys[i] + (t**3 - 2 * t * t + t) * h[i] * m[i] + (3 * t * t - 2 * t**3) * ys[i + 1] + (t**3 - t * t) * h[i] * m[i + 1]


# ============================================================ 時間表（24 格制）
CUT1, CUT2 = 50, 411                       # 進皮膚、回手指的換景（兩邊同方向甩鏡）
F_POKE = 22                                # 木刺碰到皮膚
F_EAT0 = 113                               # 巨噬細胞開始包第一隻
F_SIG = 156                                # 放出訊號
F_DIL = (200, 236)                         # 血管變寬
ZW = 6.2; TW = .34                         # 血管下壁的高度、半厚
SEAMS = (1.6, -4.8, 4.8, -1.6)
RN, RM = 1.15, 2.15
# 嗜中性球：(離開血管的縫, 開始擠, 擠完, y)；hero 是第 0 隻
EXITS = [(1.6, 266, 308, 0.0), (-4.8, 296, 318, .3), (4.8, 288, 312, .2), (-1.6, 304, 326, .3)]
BACK = [(-3.7, 4.7, 9.0, 294), (6.4, 4.7, 9.0, 296)]   # 從後面別條血管來的：x,y,z,開始走
NN = len(EXITS) + len(BACK)


def vessel_R(f): return 1.75 + 1.35 * float(ss(f, *F_DIL)) + .03 * math.sin(f * .55)


# ============================================================ 材質
def coll(n):
    c = bpy.data.collections.new(n); sc.collection.children.link(c); return c


C_M, C_R = coll("micro"), coll("real")
def hx(h): h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))
FOG = hx("#4a1220")


class Mt:
    """小幫手：原理化材質＋雜訊＋往 +Y 漸濃的霧。"""
    def __init__(s, name, col, rough=.45, sss=0.0, coat=0.0, fog=True, emit=0.0):
        s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.N, s.L = s.m.node_tree.nodes, s.m.node_tree.links
        s.b = next(n for n in s.N if n.type == "BSDF_PRINCIPLED"); s.out = next(n for n in s.N if n.type == "OUTPUT_MATERIAL"); b = s.b
        b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = .15
        if sss: b.inputs["Subsurface Weight"].default_value = sss; b.inputs["Subsurface Radius"].default_value = (1, .35, .2); b.inputs["Subsurface Scale"].default_value = .25
        if emit: b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
        s.tc = s.N.new("ShaderNodeTexCoord"); s.geo = s.N.new("ShaderNodeNewGeometry"); s.col = col
        if fog:
            sp = s.N.new("ShaderNodeSeparateXYZ"); s.L.new(s.geo.outputs["Position"], sp.inputs[0])
            fa = s.rng(sp.outputs["Y"], 0, .95, 2.2, 13.0); e = s.N.new("ShaderNodeEmission"); e.inputs[0].default_value = (*FOG, 1); e.inputs[1].default_value = .55
            s.mx = s.N.new("ShaderNodeMixShader"); s.L.new(fa, s.mx.inputs[0]); s.L.new(b.outputs[0], s.mx.inputs[1]); s.L.new(e.outputs[0], s.mx.inputs[2]); s.L.new(s.mx.outputs[0], s.out.inputs[0])
    def rng(s, v, lo, hi, a=.3, z=.7, smooth=False):
        r = s.N.new("ShaderNodeMapRange"); s.L.new(v, r.inputs["Value"])
        if smooth: r.interpolation_type = "SMOOTHSTEP"
        for k, q in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi)): r.inputs[k].default_value = q
        return r.outputs["Result"]
    def noise(s, scale, det=4, stretch=None, attr=None):
        n = s.N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = det
        v = s.attr(attr, "Vector") if attr else s.tc.outputs["Object"]
        if stretch: mp = s.N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch; s.L.new(v, mp.inputs["Vector"]); v = mp.outputs["Vector"]
        s.L.new(v, n.inputs["Vector"]); return n.outputs["Fac"]
    def attr(s, name, out="Color"):
        a = s.N.new("ShaderNodeAttribute"); a.attribute_name = name; return a.outputs[out]
    def mix(s, fac, A, B, mode="MIX"):
        x = s.N.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode
        s.L.new(fac, x.inputs["Factor"]) if hasattr(fac, "links") else setattr(x.inputs["Factor"], "default_value", fac)
        for q, v in zip([i for i in x.inputs if i.type == "RGBA"], (A, B)): s.L.new(v, q) if hasattr(v, "links") else setattr(q, "default_value", (*v, 1))
        return next(o for o in x.outputs if o.type == "RGBA")
    def math(s, op, a, b=0.0):
        n = s.N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b)): s.L.new(v, n.inputs[i]) if hasattr(v, "links") else setattr(n.inputs[i], "default_value", v)
        return n.outputs[0]
    def base(s, c): s.L.new(c, s.b.inputs["Base Color"]); return s
    def bump(s, h, k, dist=.05):
        bp = s.N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = k; bp.inputs["Distance"].default_value = dist; s.L.new(h, bp.inputs["Height"]); s.L.new(bp.outputs[0], s.b.inputs["Normal"]); s.bp = bp; return s
    def value(s, v=0.0): n = s.N.new("ShaderNodeValue"); n.outputs[0].default_value = v; return n.outputs[0]
    def facing(s):
        lw = s.N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = .5; return lw.outputs["Facing"]


def rim(mt_, col, k, p=2.5):               # 邊緣亮一圈：顯微動畫的味道，也讓同色的東西分得開
    f = mt_.math("POWER", mt_.facing(), p); mt_.b.inputs["Emission Color"].default_value = (*col, 1); mt_.L.new(mt_.math("MULTIPLY", f, k), mt_.b.inputs["Emission Strength"])
    return mt_


# ============================================================ 網格工具
def mesh_ob(name, V, F, m, c=C_M, smooth=True, attrs=None):
    me = bpy.data.meshes.new(name); V = np.asarray(V, np.float32); F = np.asarray(F, np.int32)
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel()); k = F.shape[1]
    me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.ravel()); me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, F.size, k, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(F), smooth)); me.update(calc_edges=True); me.materials.append(m.m if isinstance(m, Mt) else m)
    for n, (tp, a) in (attrs or {}).items():
        at = me.attributes.new(n, tp, "POINT"); at.data.foreach_set("vector" if tp == "FLOAT_VECTOR" else "color" if tp == "FLOAT_COLOR" else "value", np.asarray(a, np.float32).ravel())
    o = bpy.data.objects.new(name, me); c.objects.link(o); return o


def setco(o, V): o.data.vertices.foreach_set("co", np.asarray(V, np.float32).ravel()); o.data.update()


def uvs(nl, nu):
    """UV 球（極軸 Z）：方向、緯度 0..1、四邊面（極點用很小的一圈代替，全部是四邊形）。"""
    th = np.linspace(0, 1, nl) * math.pi; th[0], th[-1] = .004, math.pi - .004; ph = np.arange(nu) / nu * 2 * math.pi
    D = np.stack([np.outer(np.sin(th), np.cos(ph)), np.outer(np.sin(th), np.sin(ph)), np.outer(np.cos(th), np.ones(nu))], -1).reshape(-1, 3)
    i = np.arange(nl - 1)[:, None]; j = np.arange(nu)[None]; j2 = (j + 1) % nu
    F = np.stack([(i * nu + j), ((i + 1) * nu + j), ((i + 1) * nu + j2), (i * nu + j2)], -1).reshape(-1, 4)
    return D, np.repeat(th / math.pi, nu), F


def merge(parts):
    V, F, n = [], [], 0
    for v, f in parts: V.append(v); F.append(np.asarray(f) + n); n += len(v)
    return np.concatenate(V), np.concatenate(F)


def tube(pts, r, seg=8):
    pts = np.asarray(pts, float); r = np.broadcast_to(r, len(pts)); T = np.gradient(pts, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
    a = np.cross(T, [.13, .97, .2]); a /= np.linalg.norm(a, axis=1)[:, None]; b = np.cross(T, a); ph = np.arange(seg) / seg * 2 * math.pi
    V = pts[:, None] + r[:, None, None] * (a[:, None] * np.cos(ph)[None, :, None] + b[:, None] * np.sin(ph)[None, :, None])
    i = np.arange(len(pts) - 1)[:, None]; j = np.arange(seg)[None]; j2 = (j + 1) % seg
    return V.reshape(-1, 3), np.stack([i * seg + j, i * seg + j2, (i + 1) * seg + j2, (i + 1) * seg + j], -1).reshape(-1, 4)


_K = rng.normal(size=(14, 3)); _K /= np.linalg.norm(_K, axis=1)[:, None]; _W = rng.uniform(.6, 1.4, 14); _PH = rng.uniform(0, 6.28, 14)
def dnoise(D, freq, t, seed=0.0):          # 方向上的平滑雜訊：正弦和，會慢慢流動
    q = D @ (_K.T * freq); return np.sin(q * _W * 1.0 + _PH + seed * 3.7 + t * _W).sum(1) / 5.0


# ============================================================ 木刺（真實和顯微同一個外形）
def spl_r(z, tip=-.4): return np.where(z < tip, .06 + .19 * np.clip(tip - z, 0, None) ** .93, 0)
SHEAR = -.10


def splinter(tip, L, nz=150, na=56, hairs=9):
    h = np.linspace(0, 1, nz) ** 1.5 * L; ph = np.arange(na) / na * 2 * math.pi; r = spl_r(tip - h - 1e-4, tip)
    fib = np.zeros((nz, na)); g = np.random.default_rng(3)
    for k in range(26):                    # 縱向纖維溝、斷裂的階
        c, w, a = g.uniform(0, 6.28), g.uniform(.05, .16), g.uniform(-.16, .07); d = (ph - c + math.pi) % (2 * math.pi) - math.pi; st = g.uniform(0, .5) * L
        fib += a * np.exp(-(d / w) ** 2)[None] * ss(h, st, st + g.uniform(.2, 1.4))[:, None]
    face = 1 + .13 * np.cos(ph * 2 + .6) + .09 * np.cos(ph * 3 + 1.9) + .05 * np.cos(ph * 5)
    rr = r[:, None] * (face[None] + fib); z = tip - h
    V = np.stack([rr * np.cos(ph) + SHEAR * (z - tip)[:, None], rr * np.sin(ph) * .8, np.repeat(z[:, None], na, 1)], -1).reshape(-1, 3)
    i = np.arange(nz - 1)[:, None]; j = np.arange(na)[None]; j2 = (j + 1) % na
    F = np.stack([i * na + j, (i + 1) * na + j, (i + 1) * na + j2, i * na + j2], -1).reshape(-1, 4); parts = [(V, F)]
    for k in range(hairs):                 # 翹起的細纖維
        s = g.uniform(.12, .75); a = g.uniform(2.6, 6.8); zz = tip - s * L; rad = float(spl_r(np.array([zz]), tip)[0]) * 1.0; u = np.linspace(0, 1, 9); l_ = g.uniform(.5, 1.3)
        p = np.stack([(rad * (.9 + .5 * u**2 * l_)) * math.cos(a) + SHEAR * (zz + u * l_ - tip), (rad * (.9 + .5 * u**2 * l_)) * math.sin(a) * .8, zz + u * l_], -1); parts.append(tube(p, .055 * (1 - .85 * u), 6))
    return merge(parts)


def wood(name, fog, sc_=1.0, c1="#7a4a22", c2="#d9a566"):
    m = Mt(name, hx(c2), .62, fog=fog); g1, g2 = m.noise(1.6 * sc_, 6, (5, 5, .35)), m.noise(5 * sc_, 5, (6, 6, .25))
    c = m.mix(m.rng(g1, 0, 1, .34, .66), hx(c1), hx(c2)); c = m.mix(1.0, c, m.mix(m.rng(g2, 0, 1, .35, .6), (.55, .5, .45), (1.08, 1.05, 1)), "MULTIPLY"); m.base(c).bump(g2, .55, .08 / sc_); return m


# ============================================================ 顯微世界：皮膚
SPL = mesh_ob("splinter", *splinter(-.4, 27, 230), wood("spl_wood", True))
def spl_off(f): return -3.4 * (1 - float(ss(f, CUT1 - 8, 78)))        # 木刺還在往裡推


def push(V, off):                          # 皮膚細胞被木刺擠開：離軸距離 d → sqrt(d²+r²)
    z = V[:, 2]; r = spl_r(z - off) * 1.02; ax = SHEAR * (z - off + .4); dx, dy = V[:, 0] - ax, V[:, 1]; d = np.hypot(dx, dy) + 1e-6; k = np.sqrt(d * d + r * r * 1.1 * np.exp(-(d / 5) ** 2)) / d
    W = V.copy(); W[:, 0] = ax + dx * k; W[:, 1] = np.where(V[:, 1] < .02, V[:, 1], dy * lerp(1, k, .5)); return W


def skin():
    D, _, F = uvs(13, 20); D = D[:, [0, 2, 1]]; parts, col, nuc = [], [], []; g = np.random.default_rng(5)
    S = np.sign(D) * np.abs(D) ** .72
    z = -5.0; rows = []
    for k in range(13):
        h = [1.75, 1.6, 1.5, 1.35, 1.15, .95, .78, .62, .5, .42, .38, .34, .32][k]; rows.append((z - h / 2, h, k)); z -= h * .97
    for zc, h, k in rows:
        w = 1.75 if k < 2 else 2.0 + .16 * k; nd = 9 if k == 0 else 2
        for r in range(nd):
            for i in range(-9, 10):
                x = (i + .5 * ((k + r) % 2)) * w + g.uniform(-.13, .13)
                if abs(x) > 13: continue
                y = .55 + r * w * .88 + g.uniform(-.1, .1); zz = zc + g.uniform(-.09, .09) * h + (.3 * math.sin(x * .55 + r * .4) if k == 0 else .3 * math.sin(x * .55) * max(0, 1 - k / 6))
                sz = np.array([w * .515, w * .5, h * .53]) * g.uniform(.95, 1.05, 3); v = S * sz * (1 + .05 * dnoise(D, 2.2, 0, i * 1.3 + k + r))[:, None] + [x, y, zz]
                if r == 0: v[:, 1] = np.maximum(v[:, 1], .0 + .02 * k)
                parts.append((v, F)); t = k / 12; c = np.array(hx("#c87468")) * (1 - t) + np.array(hx("#d9b088")) * t; c = c * g.uniform(.8, 1.15); col.append(np.tile([*c, 1], (len(v), 1)))
                if r == 0 and k < 8: nuc.append(((D * [w * .17, .05, min(.4, h * .27)]) + [x + g.uniform(-.1, .1), -.015, zz], F))
    V, FF = merge(parts); m = Mt("keratin", (1, .6, .5), .5, 0, .15); n1 = m.noise(1.4, 5); c = m.mix(1.0, m.attr("vc"), m.mix(m.rng(n1, 0, 1), (.8, .72, .7), (1.1, 1.05, 1.05)), "MULTIPLY"); m.base(c).bump(m.noise(5, 3), .22, .05); rim(m, hx("#ff9a86"), .38, 3)
    a = mesh_ob("skin", V, FF, m, attrs={"vc": ("FLOAT_COLOR", np.concatenate(col))}); VN, FN = merge(nuc); mn = Mt("ker_nuc", hx("#8d3358"), .5, .1); b = mesh_ob("skin_nuc", VN, FN, mn)
    return a, V, b, VN


SK, SK_V, SKN, SKN_V = skin()
MEMB = None


# ============================================================ 顯微世界：血管（一片片內皮細胞拼成，縫才會真的打開）
def vessel():
    nu, nv = 25, 13; u = np.linspace(-1, 1, nu); v = np.linspace(-1, 1, nv); U, VV = [a.ravel() for a in np.meshgrid(u, v, indexing="ij")]
    edge = np.sqrt(np.clip((1 - np.abs(U) ** 12) * (1 - np.abs(VV) ** 8), 0, 1)); nuc = np.exp(-(((U / .26) ** 2 + (VV / .40) ** 2) ** 1.6))
    i = np.arange(nu - 1)[:, None]; j = np.arange(nv - 1)[None]; q = np.stack([i * nv + j, i * nv + j + 1, (i + 1) * nv + j + 1, (i + 1) * nv + j], -1).reshape(-1, 4); n = nu * nv
    X, PH, H, TX, HUE, NUC, Fs = [], [], [], [], [], [], []; g = np.random.default_rng(8); k = 0; dph = math.radians(36)
    for r in range(6):                     # φ：從正下方往後繞到正上方；前面整個切開
        pc = math.radians(-11) + dph * (r + .5)
        for c in range(-7, 7):
            x0 = 1.6 + 3.2 * c + (1.6 if r % 2 else 0); xc = x0 + 1.6
            for s in (1, -1):
                X.append(xc + U * 1.585); PH.append(pc + VV * dph * .497 * (1 + .34 * np.cos(math.pi * U) * (1 if s else 1))); H.append(s * TW * edge + (s > 0) * .26 * nuc * edge); TX.append(np.full(n, xc)); HUE.append(np.full(n, g.uniform(.90, 1.08))); NUC.append(nuc * (s > 0)); Fs.append((q if s > 0 else q[:, ::-1]) + k); k += n
    d = {a: np.concatenate(b) for a, b in zip("X PH H TX HUE NUC".split(), (X, PH, H, TX, HUE, NUC))}; d["row0"] = d["PH"] < math.radians(26)
    m = Mt("endo", hx("#c8323a"), .5, .12, .12); n1 = m.noise(2.2, 5, (.5, 2, 2)); c = m.mix(1.0, m.attr("vc"), m.mix(m.rng(n1, 0, 1), (.72, .66, .68), (1.12, 1.1, 1.1)), "MULTIPLY"); m.base(c).bump(m.noise(4, 4, (.5, 2, 2)), .3, .06)
    m.b.inputs["Emission Color"].default_value = (1, .2, .02, 1); hot = m.attr("hot", "Fac"); f_ = m.math("MULTIPLY", m.math("POWER", m.facing(), 2.5), .3); m.L.new(m.math("ADD", m.math("MULTIPLY", hot, .75), f_), m.b.inputs["Emission Strength"])
    base = np.array(hx("#e58a86"))[None] * d["HUE"][:, None]; base = base * (1 - d["NUC"][:, None]) + np.array(hx("#a84a72"))[None] * d["NUC"][:, None]
    o = mesh_ob("vessel", np.zeros((k, 3)), np.concatenate(Fs), m, attrs={"vc": ("FLOAT_COLOR", np.c_[base, np.ones(k)]), "hot": ("FLOAT", np.zeros(k))}); return o, d


VES, VD = vessel()


def gap(xe, f):                            # 每條縫打開多少（有細胞正在擠過去時）
    g = 0.0
    for x, a, b, y in EXITS:
        if x == xe: g = max(g, float(ss(f, a - 5, a + 7) * (1 - ss(f, b - 5, b + 9))))
    return g


def set_vessel(f):
    R = vessel_R(f); x = VD["X"].copy(); az = ZW + R; near = np.where(VD["row0"], 1.0, 0.0)
    for xe in SEAMS:
        g_ = gap(xe, f) * .52; s = np.sign(VD["TX"] - xe); w = near * (np.abs(VD["TX"] - xe) < 1.7); x += s * w * g_ * np.exp(-np.abs(VD["X"] - xe) / 1.1) * np.exp(-((VD["PH"] - .12) / .42) ** 2)
    lift = np.zeros_like(x)
    for xe in SEAMS: lift += near * gap(xe, f) * .16 * np.exp(-((VD["X"] - xe) / .7) ** 2)
    r = R - VD["H"] + lift * 0; wav = .10 * np.sin(x * .5 + 1) + .05 * np.sin(x * 1.3 + VD["PH"] * 2)
    r = r + wav * ss(VD["PH"], .3, .9); setco(VES, np.stack([x, r * np.sin(VD["PH"]), az - r * np.cos(VD["PH"])], -1))
    hot = near * np.exp(-((VD["X"] - 1.0) / 5) ** 2) * float(ss(f, 178, 205)) * (.45 + .25 * math.sin(f * .3)) * (1 - .6 * float(ss(f, 330, 380))); VES.data.attributes["hot"].data.foreach_set("value", hot.astype(np.float32))
    return R


# ---------- 血管外圍的平滑肌環（只看得到後面和上面）、紅血球 ----------
_ang = np.linspace(math.radians(62), math.radians(172), 30)
MUS = []
_mm = Mt("muscle", hx("#7d1f30"), .45, .1, .2); _mm.bump(_mm.noise(5, 4, (1, 3, 3)), .4, .06); rim(_mm, hx("#ff7a7a"), .25, 3)
for i, x in enumerate(np.arange(-14, 14.1, 1.25)):
    V, F = tube(np.stack([np.full(30, 0) + .12 * np.sin(_ang * 3 + i), np.sin(_ang), -np.cos(_ang)], -1), .0001, 8); o = mesh_ob(f"mus{i}", V, F, _mm); MUS.append((o, x, F))
def set_muscle(R):
    for i, (o, x, F) in enumerate(MUS):
        q = R + TW + .28; V, _ = tube(np.stack([x + .14 * np.sin(_ang * 3 + i), q * np.sin(_ang), ZW + R - q * np.cos(_ang)], -1), .30 * np.sqrt(np.clip(np.sin((_ang - _ang[0]) / (_ang[-1] - _ang[0]) * math.pi), .02, 1)), 8); setco(o, V)


def rbc_mesh():
    D, _, F = uvs(17, 28); r = np.hypot(D[:, 0], D[:, 1]); t = np.sqrt(np.clip(1 - r * r, 0, 1)) * (.21 + .72 * r**2 - .55 * r**4); V = np.stack([D[:, 0] * .66, D[:, 1] * .66, np.sign(D[:, 2]) * t * .60], -1)
    m = Mt("rbc", hx("#b80c16"), .36, .15, .2); m.bump(m.noise(6, 3), .1, .03); rim(m, hx("#ff5a4a"), .5, 2.2); o = mesh_ob("rbc0", V, F, m); return o
RBC = [rbc_mesh()]
NR = 64
for i in range(1, NR): o = bpy.data.objects.new(f"rbc{i}", RBC[0].data); C_M.objects.link(o); RBC.append(o)
_ra, _rr, _rx, _rs = rng.uniform(-.35, 3.6, NR), np.sqrt(rng.uniform(.0, 1, NR)), (np.arange(NR) + rng.uniform(0, .6, NR)) * 28 / NR, rng.uniform(0, 6.28, (NR, 3))
_flow = np.cumsum([.085 + .10 * float(ss(f, F_DIL[0], F_DIL[1])) for f in range(NF + 2)])
def set_rbc(f, R):
    i = int(f); s = _flow[i] + (f - i) * (_flow[i + 1] - _flow[i])
    for k, o in enumerate(RBC):
        a = 1.25 + (_ra[k] - 1.25) * .8; r = _rr[k] * (R - 1.15); x = (_rx[k] + s * (1.25 - .45 * _rr[k])) % 28 - 14; y = r * math.sin(a) + .25; z = ZW + R - r * math.cos(a) + .35
        lim = ZW + TW + 2 * RN + .85
        if y < 1.3: z = max(z, min(lim, ZW + 2 * R - 1.1))          # 貼著下壁滾的白血球走這一條，紅血球讓開
        o.location = (x, y, z); o.rotation_euler = (_rs[k, 0] + s * .22, _rs[k, 1] + s * .17 + 1.2, _rs[k, 2]); o.hide_render = k >= 36 + 28 * float(ss(f, *F_DIL)) and f < F_DIL[1]


# ---------- 膠原纖維、纖維母細胞、背景 ----------
def tissue():
    g = np.random.default_rng(21); parts = []
    for i in range(46):
        y = g.uniform(4.2, 13); x0, z0 = g.uniform(-13, 13), g.uniform(-4.5, 7 if y < 6 else 16); a = g.normal(.25, .75); u = np.linspace(-1, 1, 26); L = g.uniform(5, 11); w = g.uniform(.25, .9)
        p = np.stack([x0 + u * L * math.cos(a) + w * np.sin(u * 3 + i), y + .5 * np.sin(u * 2 + i * 2), z0 + u * L * math.sin(a) + w * np.cos(u * 4 + i)], -1); p[:, 2] = np.maximum(p[:, 2], -5.2); r = g.uniform(.05, .17)
        for q in range(3 if r > .1 else 1): t = 2.1 * q + u * 7; parts.append(tube(p + r * .8 * np.stack([0 * t, np.sin(t), np.cos(t)], -1), r * .75, 7))
    m = Mt("collagen", hx("#a85a60"), .7); m.bump(m.noise(9, 3), .3, .03); rim(m, hx("#ffb0a0"), .2, 2.5); mesh_ob("collagen", *merge(parts), m)
    D, lat, F = uvs(40, 28); mf = Mt("fibro", hx("#b8607a"), .4, .2, .2); rim(mf, hx("#ff9ab0"), .5, 2.5); mf.bump(mf.noise(3, 4), .3, .06)
    for i, (x, y, z, a) in enumerate(((-6.3, 3.6, 2.6, .5), (6.2, 4.4, -1.8, -.6), (3.2, 7, 3.2, .2), (-2.5, 8, -2.5, -.3))):
        V = D * np.stack([np.full(len(D), 3.1), .42 + .25 * np.exp(-(D[:, 0] / .3) ** 2), .42 + .3 * np.exp(-(D[:, 0] / .3) ** 2)], -1); V = D[:, [2, 1, 0]] * [3.1, .5, .55]; V[:, 1:] *= (.25 + .9 * np.exp(-(V[:, :1] / 1.1) ** 2)); V[:, 2] += .35 * np.sin(V[:, 0] * 1.1)
        o = mesh_ob(f"fibro{i}", V, F, mf); o.location = (x, y, z); o.rotation_euler = (0, a, .2)
    b = Mt("backdrop", FOG, 1, fog=False); n = b.noise(.09, 6); n2 = b.noise(.35, 5); c = b.mix(b.rng(n, 0, 1, .35, .65), hx("#22060f"), hx("#6d1c2b")); c = b.mix(b.rng(n2, 0, .5, .5, .7), c, hx("#8b2c38")); e = b.N.new("ShaderNodeEmission"); b.L.new(c, e.inputs[0]); e.inputs[1].default_value = .8; b.L.new(e.outputs[0], b.out.inputs[0])
    mesh_ob("backdrop", [(-40, 17, -40), (40, 17, -40), (40, 17, 40), (-40, 17, 40)], [(0, 1, 2, 3)], b, smooth=False)
tissue()


# ============================================================ 細菌
NB = 10
BP = np.array([(-2.3, -.4, .9), (2.0, -.4, .9), (3.7, -.2, .3), (-1.2, -.5, -1.6), (1.9, -.5, -2.1), (4.5, -.2, -2.7), (-3.3, -.3, -3.1), (-1.5, -.2, 2.2), (4.4, -.1, 3.0), (-5.2, .2, -2.35)])
PAR = [-1, -1, -1, -1, -1, 2, 3, 1, 2, -1, 4, 3, 7, 1, 6]          # 分裂：從哪一隻變出來（-1＝跟著木刺進來）
BT = [66, 68, 70, 69, 72, 92, 90, 88, 98, 74, 100, 104, 106, 103, 110]   # 離開木刺／分裂的時間
BL, BRR = .62, .40                         # 半長（圓柱段）、半徑


def bact_mesh():
    D, lat, F = uvs(30, 22); V = D * BRR; V[:, 2] += np.sign(D[:, 2]) * BL * np.clip(np.abs(D[:, 2]) * 4, 0, 1); V[:, :2] *= (1 + .05 * np.sin(V[:, 2:3] * 9)); parts = [(V, F)]; g = np.random.default_rng(4)
    for i in range(22):
        a, z = g.uniform(0, 6.28), g.uniform(-.95, .95); u = np.linspace(0, 1, 7); l_ = g.uniform(.2, .36); r0 = BRR * math.sqrt(max(.1, 1 - max(0, abs(z) - BL) ** 2 / BRR**2)) * .97
        parts.append(tube(np.stack([(r0 + u * l_) * np.cos(a + .5 * u * u), (r0 + u * l_) * np.sin(a + .5 * u * u), z + .12 * np.sin(u * 4 + i) * u], -1), .024 * (1 - .6 * u), 5))
    return merge(parts)
_bm = bact_mesh(); BAC = []; BFADE = []
for i in range(NB):
    m = Mt(f"bact{i}", hx("#3fae2a"), .32, .2, .35); n = m.noise(4.5, 4); fd = m.value(0); c = m.mix(m.rng(n, 0, 1, .35, .65), hx("#1f7d22"), hx("#86d63c")); m.base(m.mix(fd, c, hx("#8a8f76"))).bump(m.noise(7, 3), .7, .06); rim(m, hx("#b8ff5a"), .8, 2.2)
    BAC.append(mesh_ob(f"bact{i}", *_bm, m)); BFADE.append(fd)
_vm = Mt('vacuole', hx('#d8f0ff'), .15, 0, .5, fog=False); _vm.L.new(_vm.math('ADD', _vm.math('MULTIPLY', _vm.math('POWER', _vm.facing(), 1.6), .8), .06), _vm.b.inputs['Alpha']); _vm.b.inputs['Emission Color'].default_value = (.7, .9, 1, 1); _vm.b.inputs['Emission Strength'].default_value = .25; _vm.m.surface_render_method = 'BLENDED'; _vm.m.use_backface_culling = True
_vD, _, _vF = uvs(26, 26); _vV = _vD * (BRR + .16); _vV[:, 2] += np.sign(_vD[:, 2]) * BL * np.clip(np.abs(_vD[:, 2]) * 4, 0, 1); VAC = [mesh_ob(f'vac{i}', _vV, _vF, _vm) for i in range(NB)]
for o in VAC: o.visible_shadow = False
_bq = [Quaternion(Vector(rng.normal(size=3)).normalized(), rng.uniform(.3, 1.3)) @ Quaternion((0, 1, 0), rng.uniform(.6, 2.2)) for _ in range(NB)]


def bact_free(i, f):
    """沒被抓之前的位置與方向。"""
    w = np.array([.16 * math.sin(f * .09 + i * 2.1), .10 * math.sin(f * .07 + i), .16 * math.sin(f * .083 + i * 1.3 + 1)])
    q = _bq[i] @ Quaternion((.4, .3, .86), .25 * math.sin(f * .11 + i * 1.7)); p1 = BP[i] + w
    if PAR[i] < 0:
        k = float(ss(f, BT[i] - 6, BT[i] + 24)); zz = -1.2 - .62 * i * .62 + spl_off(f); r = float(spl_r(np.array([zz - spl_off(f)]))[0]) + .25; a = [-2.4, -.9, -.5, -2.2, -1.2, 0, 0, 0, 0, -2.9][i]
        p0 = np.array([SHEAR * (zz - spl_off(f) + .4) + r * math.cos(a), r * math.sin(a) * .8, zz]); return lerp(p0, p1, k), Quaternion((0, 1, 0), .12).slerp(q, k)
    k = float(ss(f, BT[i] - 4, BT[i] + 26)); pp, pq = bact_free(PAR[i], f)
    if k <= 0: return pp, pq
    d = pq @ Vector((0, 0, 1)); s0 = pp + np.array(d) * (.95 * float(ss(k, 0, .22))); return lerp(s0, p1, float(ss(k, .15, 1))), pq.slerp(q, float(ss(k, .2, 1)))


# ============================================================ 白血球：模擬（趨化、互推、避開木刺），每 1/2.5 格一步
DT = .4; NS = int((NF + 2) / DT)
MPATH = lambda f: np.array([pchip([60, 95, 116, 150, 175, 240, 300, 420], [-7.8, -6.1, -5.25, -4.9, -4.7, -4.7, -5.9, -6.8], f), .25, pchip([60, 100, 128, 150, 420], [1.8, 1.4, 1.15, 1.1, .9], f)])


def simulate():
    """回傳每一步的中心、朝向，以及每隻細菌什麼時候被誰抓。0..NN-1＝嗜中性球，NN＝巨噬細胞。"""
    pos = np.zeros((NS, NN, 3)); head = np.zeros((NS, NN, 3)); head[:, :, 2] = -1; eaten = {}; p = np.zeros((NN, 3)); h = np.tile([0., 0, -1], (NN, 1)); busy = [0.0] * NN; tgt = [-1] * NN; count = [0] * NN
    eaten[0] = (NN, F_EAT0); eaten[9] = (NN, 332); start = [e[2] for e in EXITS] + [b[3] for b in BACK]; v = np.zeros((NN, 3))
    for s in range(NS):
        f = s * DT
        for i in range(NN):
            if i < len(EXITS):
                if f <= start[i]: p[i] = (EXITS[i][0], EXITS[i][3], ZW - TW - .92 * RN); continue
            elif f <= start[i]: p[i] = BACK[i - len(EXITS)][:3]; continue
            free = [b for b in range(NB) if b not in eaten and b not in [tgt[k] for k in range(NN) if k != i]]
            if f >= busy[i] and tgt[i] < 0 and free and f < 398: tgt[i] = min(free, key=lambda b: np.linalg.norm(BP[b] - p[i]) + (.8 if count[i] else 0))
            want = np.zeros(3)
            if f >= busy[i] and tgt[i] >= 0:
                b, _ = bact_free(tgt[i], f); d = b - p[i]; L = np.linalg.norm(d); want = d / L
                if L < RN + .98 and abs(d[1]) < .7: eaten[tgt[i]] = (i, f); busy[i] = f + 34; tgt[i] = -1; count[i] += 1; want *= 0; h[i] = d / L
            elif f >= busy[i]: want = np.array([.25 * math.sin(i * 2.4), 0, .15 * math.cos(i * 1.7)])
            sp = .36 * ss(f, start[i], start[i] + 8); acc = want * sp
            for k in range(NN):
                if k != i and f > start[k]:
                    d = (p[i] - p[k]) * [1, .25, 1]; L = np.linalg.norm(d) + 1e-6; acc += d / L * max(0, 2.75 * RN - L) * .34
            for b_, (c_, f_) in eaten.items():          # 別人正在包的細菌也要讓開
                if c_ != i and c_ != NN and f_ <= f < f_ + 40: d = (p[i] - (p[c_] + h[c_] * RN * 1.3)) * [1, .25, 1]; L = np.linalg.norm(d) + 1e-6; acc += d / L * max(0, RN + 1.0 - L) * .4
            d = p[i] - MPATH(f); L = np.linalg.norm(d); acc += d / L * max(0, RM + RN * 1.35 - L) * .4
            zz = p[i][2]; ax = SHEAR * (zz + .4); d = np.array([p[i][0] - ax, p[i][1] + .01, 0]); L = np.linalg.norm(d); acc += d / L * max(0, float(spl_r(np.array([min(zz, -.4) - .6]))[0]) + RN * 1.05 - L) * .5 * ss(-zz, -2.2, -.8)
            acc[1] += (.1 * math.sin(i * 2.2) - p[i][1]) * .2 * ss(-zz, -4.2, -3.0); behind = i >= len(EXITS) and zz > 4.2; acc = np.array([0, 0, -.42]) if behind else acc; acc[2] += max(0, -5 + RN * .85 - zz) * .2; v[i] += (acc - v[i]) * .16; p[i] = p[i] + v[i] * DT * (1.0 if f >= busy[i] else .35); p[i][2] = max(p[i][2], -5 + RN * .95)
            if np.linalg.norm(want) > 0: h[i] += (want - h[i]) * .06; h[i] /= np.linalg.norm(h[i])
        pos[s], head[s] = p, h
    return pos, head, eaten


SIM_P, SIM_H, EATEN = simulate()
STATS["eaten"] = {str(b): [int(c), round(float(f), 1)] for b, (c, f) in sorted(EATEN.items())}; STATS["left"] = [b for b in range(NB) if b not in EATEN]; print("EATEN", STATS, flush=True)
def sim(a, f, i): s = f / DT; k = min(NS - 2, int(s)); return lerp(a[k, i], a[k + 1, i], s - k)
E_DUR = {NN: 40}                            # 包住要幾格：巨噬細胞大口、慢一點（給人看清楚）


def bact_state(i, f):
    """位置、方向、縮放、褪色、包住進度。"""
    p, q = bact_free(i, f)
    if i not in EATEN or f < EATEN[i][1] - 6: return p, q, 1.0, 0.0, 0.0
    c, fe = EATEN[i]; dur = E_DUR.get(c, 17); C = MPATH(f) if c == NN else sim(SIM_P, f, c); C0 = MPATH(fe) if c == NN else sim(SIM_P, fe, c); R = RM if c == NN else RN
    pf, qf = bact_free(i, fe); d = pf - C0; d /= np.linalg.norm(d); al = float(ss(f, fe - 6, fe + dur * .5)); e = float(ss(f, fe, fe + dur)); pull = float(ss(f, fe + dur * .85, fe + dur + 15)); dig = float(ss(f, fe + dur + 8, fe + dur + 50))
    z = Vector((0, 0, 1)); qd = z.rotation_difference(Vector(d)); 
    if qf.dot(qd) < 0: qd.negate()
    if (qf @ z).dot(Vector(d)) < 0: qd = (-z).rotation_difference(Vector(d))
    D0 = np.linalg.norm(pf - C0); D = lerp(max(D0, R + .80), R * .42, pull); w = C + d * D; w[2] = max(w[2], -4.35); return lerp(p, w, float(ss(f, fe - 6, fe + 5))), q.slerp(qd, al), 1 - .55 * dig, dig, e


# ============================================================ 白血球：外形
def cell_mats(name, shell, inner, nuc, gran, a0):
    s = Mt(name + "_shell", shell, .22, 0, .6, fog=False); fc = s.facing(); s.L.new(s.math("ADD", s.math("MULTIPLY", s.math("POWER", fc, 1.7), .85), a0), s.b.inputs["Alpha"]); s.b.inputs["Emission Color"].default_value = (*shell, 1); s.L.new(s.math("MULTIPLY", s.math("POWER", fc, 2.2), .55), s.b.inputs["Emission Strength"]); s.bump(s.noise(2.6, 4, attr="rest"), .35, .08)
    s.m.surface_render_method = "BLENDED"; s.m.use_backface_culling = True
    b = Mt(name + "_back", inner, .7, 0, 0, fog=False); n = b.noise(1.6, 5, attr="rest"); b.base(b.mix(b.rng(n, 0, 1), tuple(c * .72 for c in inner), inner)); b.b.inputs["Emission Color"].default_value = (*inner, 1); b.b.inputs["Emission Strength"].default_value = .22
    t = b.N.new("ShaderNodeBsdfTransparent"); x = b.N.new("ShaderNodeMixShader"); b.L.new(b.math("MULTIPLY", b.geo.outputs["Backfacing"], b.math("LESS_THAN", b.attr("cup", "Fac"), .5)), x.inputs[0]); b.L.new(t.outputs[0], x.inputs[1]); b.L.new(b.b.outputs[0], x.inputs[2]); b.L.new(x.outputs[0], b.out.inputs[0]); b.m.surface_render_method = "DITHERED"; b.m.use_transparent_shadow = True
    nu = Mt(name + "_nuc", nuc, .35, .2, .3, fog=False); nu.base(nu.mix(nu.rng(nu.noise(3.5, 5), 0, 1), tuple(c * .55 for c in nuc), nuc)).bump(nu.noise(5, 4), .4, .06); rim(nu, tuple(min(1, c * 1.8) for c in nuc), .5, 2.2)
    g = Mt(name + "_gran", gran, .4, 0, .2, fog=False, emit=.15); return s, b, nu, g


class Cell:
    def __init__(s, name, R, res, mats, nlobe, ngran, seed):
        s.name, s.R, s.seed, s.res = name, R, seed, res; s.D, s.lat, F = uvs(*res); s.phi = np.arctan2(s.D[:, 1], s.D[:, 0]); at = {"rest": ("FLOAT_VECTOR", s.D * R), "cup": ("FLOAT", np.zeros(len(s.D)))}
        s.shell = mesh_ob(name, s.D * R, F, mats[0], attrs=at); s.shell.visible_shadow = True; s.back = bpy.data.objects.new(name + "_b", s.shell.data); C_M.objects.link(s.back); s.back.material_slots[0].link = "OBJECT"; s.back.material_slots[0].material = mats[1].m; s.back.visible_shadow = False
        g = np.random.default_rng(100 + seed); d = g.normal(size=(ngran, 3)); s.gd = d / np.linalg.norm(d, axis=1)[:, None]; s.gf = g.uniform(.55, .86, ngran); s.gr = g.uniform(.022, .05, ngran) * (R / 1.15) ** .5
        ico, _, fi = uvs(6, 7); s.ico = ico; s.gran = mesh_ob(name + "_g", np.zeros((ngran * len(ico), 3)), np.concatenate([fi + k * len(ico) for k in range(ngran)]), mats[3]); s.gran.visible_shadow = False
        D2, _, F2 = uvs(20, 28); s.lobes = []
        for k in range(nlobe): s.lobes.append(mesh_ob(f"{name}_n{k}", D2 * (1 + .06 * dnoise(D2, 3, 0, k + seed))[:, None], F2, mats[2]))
        a = np.arange(nlobe) / nlobe * 5.0 + seed; s.ld = np.stack([np.cos(a) * .85, np.sin(a) * .35 - .2, np.sin(a) * .85], -1); s.ld /= np.linalg.norm(s.ld, axis=1)[:, None]; s.objs = [s.shell, s.back, s.gran, *s.lobes]
    def hide(s, h):
        for o in s.objs: o.hide_render = h
    def radial(s, D, f, head, amp, foods, lob=.5):
        """方向 → 表面半徑。foods：[(方向, 距離, 進度)]，和膠囊做平滑聯集。"""
        R = s.R; s.cup = np.zeros(len(D)); r = R * (1 + amp * dnoise(D, 2.4, f * .045, s.seed) + amp * .5 * dnoise(D, 5.5, -f * .06, s.seed + 5)); c = D @ head; r = r + R * lob * .55 * np.exp(5 * (c - 1)) * (1 + .5 * dnoise(D, 6, f * .08, s.seed)) - R * .14 * lob * np.exp(-((c + .3) / .6) ** 2)
        if s.name == "macro":              # 巨噬細胞：會伸縮的皺褶和偽足
            for k in range(9): a = _K[k]; r = r + R * .26 * (.5 + .5 * math.sin(f * .05 + k * 1.9)) * np.exp(26 * (D @ a - 1))
        for d, dist, e, sz in foods:
            ct = np.clip(D @ d, -1, 1); sn = np.sqrt(1 - ct * ct) + 1e-4; e1 = float(ss(e, .02, .62)); hl = (BL + BRR) * sz; reach = lerp(R * .9, dist + hl + .20, e1); w = BRR * sz + .24 + .26 * math.sin(math.pi * min(e, 1) ** .8); cap = np.where(ct > 0, np.minimum(reach * (1 - .22 * np.clip(sn * reach / w, 0, 1) ** 4), w / sn), 0); r = (r**9 + np.clip(cap, 0, None) ** 9) ** (1 / 9)
            if e < 1:                      # 杯口：偽足先從四周長出去、杯底退到細菌後端；最後杯口像光圈一樣收攏
                pit = max(.35 * R, dist - hl - .10); tp = math.asin(min(.9, (BRR + .10) / max(.5, dist - hl * .55))) * (1 - .97 * float(ss(e, .62, 1))); th = np.arccos(ct); m = (1 - ss(th, tp - .10, tp + .10)) * (1 - float(ss(e, .93, 1))); r = lerp(r, lerp(r, np.minimum(r, pit), float(ss(e, 0, .2))), m); s.cup = np.maximum(s.cup, (1 - ss(th, tp + .06, tp + .13)) * (dist > R * .6))
        if foods:                          # 杯口、包囊的稜線抹圓：在緯度×經度的格子上平均幾次
            nl, nu = s.res; q = r.reshape(nl, nu)
            for _ in range(6 if s.name == 'macro' else 5): q = .5 * q + .125 * (np.roll(q, 1, 1) + np.roll(q, -1, 1) + np.concatenate([q[:1], q[:-1]]) + np.concatenate([q[1:], q[-1:]]))
            r = q.ravel()
        return r
    def put(s, C, M, f, head, amp, foods, lob, roll=None):
        D = s.D; fr = D if roll is None else D @ roll; r = s.radial(D, f, head, amp, foods, lob) if roll is None else s.R * (1 + amp * dnoise(fr, 2.4, f * .045, s.seed) + amp * .7 * dnoise(fr, 6, 0, s.seed + 5)); V = C + D * r[:, None]; V[:, 2] = np.where(V[:, 2] < -4.3, -4.72 + .42 * np.exp((V[:, 2] + 4.3) / .42), V[:, 2]) if s.name != 'macro' else V[:, 2]; setco(s.shell, V)
        if roll is None: s.shell.data.attributes['cup'].data.foreach_set('value', s.cup.astype(np.float32))
        gd = s.gd if roll is None else s.gd @ roll.T; s.set_in(C + gd * (s.gf * s.R * (1 + .0 * s.gf))[:, None], [(C + (l if roll is None else roll @ l) * s.R * .42 + head * s.R * .1, .36 * s.R) for l in s.ld])
    def set_in(s, gp, lb):
        setco(s.gran, (gp[:, None] + s.ico[None] * s.gr[:, None, None]).reshape(-1, 3))
        for o, (p, r) in zip(s.lobes, lb): o.location = p; o.scale = (r, r, r) if np.isscalar(r) else r
    def squeeze(s, X, Y, q, f):
        """擠過血管壁：上球（1-q 的體積）＋細頸＋下球（q 的體積），沿外形弧長重新分配緯度。"""
        R = s.R; ra, rb = max(.02, (1 - q)) ** (1 / 3) * R, max(.02, q) ** (1 / 3) * R; on = float(ss(q, .0, .06) * (1 - ss(q, .94, 1))); za, zb = ZW + TW + .92 * ra - .05, ZW - TW - .92 * rb + .05
        if q < .06: zb = lerp(za - ra + rb, zb, float(ss(q, 0, .06)))
        if q > .94: za = lerp(zb + rb - ra, za, float(1 - ss(q, .94, 1)))
        z = np.linspace(max(za + ra, zb + rb), min(zb - rb, za - ra), 500); A = np.sqrt(np.clip(ra * ra - (z - za) ** 2, 0, None)); B = np.sqrt(np.clip(rb * rb - (z - zb) ** 2, 0, None)); nk = .40 * R * on * ((z < za) & (z > zb)); rr = (A**6 + B**6 + nk**6) ** (1 / 6)
        ds = np.hypot(np.diff(z), np.diff(rr)); L = np.r_[0, np.cumsum(ds)]; L /= L[-1]; cz = za * (1 - q) + zb * q; rad = np.interp(s.lat, L, rr); zz = np.interp(s.lat, L, z); n = 1 + .05 * dnoise(s.D, 2.4, f * .045, s.seed) + .025 * dnoise(s.D, 5.5, -f * .06, s.seed + 5)
        setco(s.shell, np.stack([X + rad * n * np.cos(s.phi), Y + rad * n * np.sin(s.phi), cz + (zz - cz) * n], -1)); w = math.sin(math.pi * q) ** .6 if 0 < q < 1 else 0
        def inn(d, fr):
            la = np.arccos(np.clip(d[:, 2], -1, 1)) / math.pi; ph = np.arctan2(d[:, 1], d[:, 0]); r_ = np.interp(la, L, rr); z_ = np.interp(la, L, z); return np.stack([X + r_ * fr * np.cos(ph), Y + r_ * fr * np.sin(ph), cz + (z_ - cz) * lerp(fr, np.maximum(fr, .8), w)], -1), r_
        gp, _ = inn(s.gd, s.gf); ld = s.ld / 1.0; lp, lr = inn(ld, np.full(len(ld), .42)); lb = []
        for p in lp:
            k = float(np.interp(-(p[2] + np.linspace(-.27, .27, 7) * R), -z, rr).min()); k = max(k, .3 * R); rl = min(.36 * R, .80 * k); of = np.array([p[0] - X, p[1] - Y]); of *= min(1, max(0, .9 * k - rl) / (np.linalg.norm(of) + 1e-6)); lb.append((np.array([X + of[0], Y + of[1], p[2]]), (rl, rl, .36 * R * (.36 * R / max(rl, .1)) ** .5)))
        s.set_in(gp, lb)


_mN = cell_mats("neu", hx("#f6f7ff"), hx("#d6d0f2"), hx("#6a2bb0"), hx("#f6e9ff"), .10); _mM = cell_mats("mac", hx("#58c8ff"), hx("#2b74b8"), hx("#27348f"), hx("#bdeaff"), .12)
NEU = [Cell(f"neu{i}", RN, (72, 84), _mN, 4, 46, i) for i in range(NN)]; MAC = Cell("macro", RM, (170, 200), _mM, 3, 110, 40)
MAC.ld = np.array([(-.55, .1, .65), (-.95, .1, .0), (-.55, .1, -.65)]); MAC.ld /= np.linalg.norm(MAC.ld, axis=1)[:, None]
ROLL0 = 200                                 # hero 進畫面


def foods_of(c, f, C):
    out = []
    for b, (cc, fe) in EATEN.items():
        if cc == c and fe <= f < fe + 72: p, _, sc_, _, e = bact_state(b, f); d = p - C; L = np.linalg.norm(d); out.append((d / L, L, e, sc_))
    return out


def set_cells(f):
    C = MPATH(f); fe = EATEN[0][1]; tgt = bact_free(0, f)[0] - C if f < fe + 40 else np.array([.4, -.2, 1.0]); h = tgt / np.linalg.norm(tgt)
    if f >= fe + 40: k = float(ss(f, fe + 40, fe + 60)); a = bact_free(0, fe + 40)[0] - MPATH(fe + 40); h = lerp(a / np.linalg.norm(a), h, k); h /= np.linalg.norm(h)
    MAC.hide(not (CUT1 <= f < CUT2)); MAC.put(C, None, f, h, 0.085, foods_of(NN, f, C), 0.22 + .22 * float(ss(f, 100, fe) * (1 - ss(f, fe + 10, fe + 40))))
    for i, c in enumerate(NEU):
        vis = CUT1 <= f < CUT2
        if i < len(EXITS):
            xe, a, b, y = EXITS[i]; t0 = (200, 244, 188, 222, 280, 284, 286)[i]
            if f < t0: c.hide(True); continue
            c.hide(not vis); zr = ZW + TW + .92 * RN - .05
            if f < a:                      # 滾：越滾越慢，停在縫上
                u = min(1, (f - t0) / ((258, 288, 252, 280, 316, 320, 322)[i] - t0)); y = y + (1.9 * math.sin(math.pi * u ** .8) if i in (4, 5) else 0); Rv = vessel_R(f) - TW - .9 * RN; zr += Rv - math.sqrt(max(.01, Rv * Rv - min(y * y, Rv * Rv * .95))); x = xe - 11.0 * (1 - u) ** 2.0; ang = (x - xe) / RN; roll = np.array(Matrix.Rotation(ang, 3, "Y")); c.put(np.array([x, y, zr]), None, f, np.zeros(3), .05, [], 0, roll); continue
            if f < b: c.squeeze(xe, y, float(ss(f, a, b)), f); continue
            st = b
        else: st = BACK[i - len(EXITS)][3]; c.hide(not vis or f < 300)
        C = sim(SIM_P, f, i); h = sim(SIM_H, f, i); h = h / np.linalg.norm(h); c.put(C, None, f, h, .05, foods_of(i, f, C), .42 * float(ss(f, st, st + 12)))


def set_bact(f):
    for i, o in enumerate(BAC):
        p, q, s, fd, e = bact_state(i, f); o.location = p; o.rotation_mode = "QUATERNION"; o.rotation_quaternion = q; o.scale = (s, s, s); BFADE[i].default_value = fd; o.hide_render = not (CUT1 <= f < CUT2) or (PAR[i] >= 0 and f < BT[i] - 4) or fd > .985; v = VAC[i]; k = float(ss(e, .9, 1)); v.location = p; v.rotation_mode = 'QUATERNION'; v.rotation_quaternion = q; v.scale = (s * k,) * 3; v.hide_render = o.hide_render or k < .02


# ============================================================ 橘色訊號
NSG = 230
_sb = np.sort(np.r_[F_SIG + 13 * rng.integers(0, 4, 130) + rng.uniform(0, 4, 130), rng.uniform(F_SIG + 52, 400, NSG - 130)]); _sd = rng.normal(size=(NSG, 3)); _sd /= np.linalg.norm(_sd, axis=1)[:, None]; _sx = np.stack([rng.uniform(-6, 6.5, NSG), rng.uniform(-1.2, 1.6, NSG), ZW - TW - .25 - rng.uniform(0, 1, NSG) ** 2 * 5], -1); _sl = rng.uniform(34, 52, NSG); _sr = rng.uniform(.085, .15, NSG)
_ic, _, _if = uvs(8, 10); ms = Mt("signal", (1.0, .42, .015), .3, fog=False, emit=2.6); SIG = mesh_ob("signal", np.zeros((NSG * len(_ic), 3)), np.concatenate([_if + k * len(_ic) for k in range(NSG)]), ms); SIG.visible_shadow = False
def set_sig(f):
    t = (f - _sb) / _sl; C = np.array([MPATH(b) for b in _sb]) if not hasattr(set_sig, "C") else set_sig.C; set_sig.C = C; d = _sd * [1, .6, 1]; d[:, 1] = -np.abs(d[:, 1]); st = C + d * RM * .95; k = np.clip(t, 0, 1); k = (1 - (1 - k) ** 1.7)[:, None]
    w = np.stack([np.sin(f * .07 + _sb), .5 * np.sin(f * .05 + _sb * 2), np.cos(f * .06 + _sb * 1.3)], -1) * .35 * np.clip(t, 0, 1)[:, None]; p = st + (_sx - st) * k + d * (1.2 * np.sin(np.clip(t, 0, 1) * math.pi))[:, None] + w; s = _sr * ss(t, 0, .12) * (1 - ss(t, 1.3, 2.3)); setco(SIG, (p[:, None] + _ic[None] * s[:, None, None]).reshape(-1, 3))


# ============================================================ 真實世界：手指、木板（單位約 cm，放在 x=+500）
OX = 500.0
TIPR = .82                                  # 木刺露出木板多高
def finger():
    nz, na = 260, 128; z = np.linspace(0, 1, nz) ** 1.25 * 10.5; ph = np.arange(na) / na * 2 * math.pi; tab = lambda xs, ys: np.array([pchip(xs, ys, q) for q in z])
    cap = np.sqrt(np.clip(1 - np.clip(1 - z / .95, 0, 1) ** 2.3, 0, 1)); W = tab([0, 1, 2, 2.7, 3.6, 4.9, 6, 8, 10.5], [.80, .83, .80, .83, .80, .93, .88, .95, 1.05]) * cap
    fr = tab([0, 1.1, 1.9, 2.62, 3.7, 4.95, 6.3, 8, 10.5], [.74, .82, .76, .64, .80, .70, .88, .92, 1.0]) * cap; bk = tab([0, .9, 1.6, 2.6, 3.6, 4.9, 6, 8, 10.5], [.50, .55, .60, .69, .62, .80, .74, .80, .9]) * np.sqrt(np.clip(1 - np.clip(1 - z / .7, 0, 1) ** 2.6, 0, 1))
    cs, sn = np.cos(ph), np.sin(ph); X = W[:, None] * np.sign(cs) * np.abs(cs) ** .93; Y = np.where(sn < 0, fr[:, None] * -np.abs(sn) ** .93, bk[:, None] * np.abs(sn) ** .93); Zc = np.repeat(z[:, None], na, 1)
    pad = np.clip(-sn, 0, 1)[None]; bck = np.clip(sn, 0, 1)[None]; dn = np.zeros((nz, na))
    for c, a, w in ((2.55, .075, .055), (2.75, .035, .04), (4.85, .085, .06), (5.08, .05, .045)): dn -= a * pad**.6 * np.exp(-((Zc + .06 * np.cos(ph * 2)[None] - c) / w) ** 2)
    for c, a, w in ((2.35, .02, .035), (2.5, .03, .035), (2.66, .032, .035), (2.82, .022, .035), (4.5, .03, .05), (4.72, .045, .05), (4.95, .05, .05), (5.2, .035, .05)): dn -= a * bck**1.5 * np.exp(-((Zc + .05 * np.sin(ph * 7 + c * 9)[None] + .25 * (cs**2)[None] * (1 if c > 2.6 and c < 4 or c > 4.9 else -1) - c) / w) ** 2)
    nx, nz_ = X / .60, (Zc - .84) / .74; sd = (np.abs(nx) ** 3.2 + np.abs(nz_) ** 3.2) ** (1 / 3.2) - 1; on = (sn > 0)[None]; dn += on * (.045 * np.exp(-((sd - .13) / .10) ** 2) * (Zc > .5) - .05 * ss(-sd, -.06, .05))
    nrm = np.stack([X, Y, 0 * X], -1); nrm /= np.linalg.norm(nrm, axis=-1)[..., None] + 1e-9; V = np.stack([X, Y, Zc], -1) + nrm * dn[..., None]
    rest = V.copy(); i = np.arange(nz - 1)[:, None]; j = np.arange(na)[None]; j2 = (j + 1) % na; F = np.stack([i * na + j, i * na + j2, (i + 1) * na + j2, (i + 1) * na + j], -1).reshape(-1, 4)
    def bend(Q):                           # 遠位、近位指節各彎一點：上半截往指腹那側彎
        Q = Q.reshape(-1, 3).copy(); s = np.linspace(0, 11, 400); a = math.radians(16) * ss(s, 2.1, 3.2) + math.radians(30) * ss(s, 4.2, 5.8); cy, cz = np.r_[0, np.cumsum(-np.sin(a[:-1]) * np.diff(s))], np.r_[0, np.cumsum(np.cos(a[:-1]) * np.diff(s))]; q = np.interp(Q[:, 2], s, a); y0 = Q[:, 1]
        Q[:, 1], Q[:, 2] = np.interp(Q[:, 2], s, cy) + y0 * np.cos(q), np.interp(Q[:, 2], s, cz) + y0 * np.sin(q); return Q
    return rest, bend, F, W, bk, z


rest, bend, FF, FW, FBK, FZ = finger(); R3 = rest.reshape(-1, 3)
PU = R3[np.argmin(np.abs(R3[:, 0]) * 2 + np.abs(R3[:, 2] - .58) - (R3[:, 1] < 0) * 5)]                    # 刺到的點（指腹下半）
dP = np.linalg.norm(R3 - PU, axis=1)
mS = Mt("fskin", hx("#d99a78"), .42, .35, .12, fog=False)
rst = mS.attr("rest", "Vector"); sp = mS.N.new("ShaderNodeSeparateXYZ"); mS.L.new(rst, sp.inputs[0]); n1, n2 = mS.noise(1.1, 5, attr="rest"), mS.noise(7, 4, attr="rest"); c = mS.mix(mS.rng(n1, 0, 1), hx("#c98465"), hx("#e3ab8a")); c = mS.mix(mS.rng(n2, 0, .35, .5, .75), c, hx("#c4715a"))
tipr = mS.rng(sp.outputs["Z"], .55, 0, .3, 2.0); c = mS.mix(tipr, c, hx("#d57c68")); vd = mS.N.new("ShaderNodeVectorMath"); vd.operation = "DISTANCE"; mS.L.new(rst, vd.inputs[0]); vd.inputs[1].default_value = PU; dist = vd.outputs["Value"]; RED = mS.value(0); HOLE = mS.value(0)
c = mS.mix(mS.math("MULTIPLY", mS.rng(dist, .78, 0, .10, .92, True), RED), c, hx("#c92a3a")); c = mS.mix(mS.math("MULTIPLY", mS.rng(dist, 1, 0, .015, .085, True), HOLE), c, hx("#7a0a14")); mS.base(c)
def ridges(mt_):                           # 指紋：繞著指腹中心的同心弧，往上變成橫紋；只有指腹有
    w = mt_.N.new("ShaderNodeCombineXYZ"); a = mt_.math("MULTIPLY", sp.outputs["X"], 1.0); mt_.L.new(a, w.inputs[0]); mt_.L.new(mt_.math("MULTIPLY", mt_.math("SUBTRACT", sp.outputs["Z"], 1.15), .72), w.inputs[1]); ln = mt_.N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; mt_.L.new(w.outputs[0], ln.inputs[0])
    ph_ = mt_.math("ADD", mt_.math("MULTIPLY", ln.outputs["Value"], 105.0), mt_.math("MULTIPLY", mt_.noise(1.6, 2, attr="rest"), 26.0)); return mt_.math("MULTIPLY", mt_.math("SINE", ph_), mt_.rng(sp.outputs["Y"], 1, 0, -.62, -.30))
mS.L.new(mS.math('SUBTRACT', .42, mS.math('MULTIPLY', mS.rng(dist, .10, 0, .2, .6), RED)), mS.b.inputs['Roughness']); mS.bump(mS.math("ADD", mS.math('MULTIPLY', ridges(mS), mS.math('SUBTRACT', 1.0, mS.math('MULTIPLY', mS.rng(dist, .8, 0, .25, .75), RED))), mS.math("MULTIPLY", mS.noise(26, 3, attr="rest"), 1.4)), .33, .012)
FIN = mesh_ob("finger", bend(R3), FF, mS, C_R, attrs={"rest": ("FLOAT_VECTOR", R3)})
FIN.shape_key_add(name="b"); nr = R3 * [1, 1, 0] + [0, 0, -.5]; nr /= np.linalg.norm(nr, axis=1)[:, None]
for nm, dv in (("swell", nr * (.33 * np.exp(-(dP / .43) ** 2.6))[:, None]), ("dent", -nr * (.17 * np.exp(-(dP / .26) ** 2))[:, None])): k = FIN.shape_key_add(name=nm, from_mix=False); k.data.foreach_set("co", bend(R3 + dv).astype(np.float32).ravel())
KEYS = FIN.data.shape_keys.key_blocks


def nail():
    nu, nv = 40, 60; u, v = np.linspace(-1, 1, nu), np.linspace(0, 1, nv); U, VV = np.meshgrid(u, v, indexing="ij"); z = .15 + 1.38 * VV; hw = .59 * (1 - np.abs(2 * VV - 1) ** 5 * .35); z = np.where(VV < .5, z + .16 * U**2 * (1 - 2 * VV), z - .10 * U**2 * (2 * VV - 1)); x = hw * U
    W = np.interp(z, FZ, FW) + .03; b = np.interp(np.maximum(z, .5), FZ, FBK); y = b * np.clip(1 - np.abs(x / W) ** 2.1, 0, 1) ** .465 + .012 - .05 * ss(VV, .9, 1) - .02 * np.abs(U) ** 6; V = np.stack([x, y, z], -1); i = np.arange(nu - 1)[:, None]; j = np.arange(nv - 1)[None]; F = np.stack([i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1], -1).reshape(-1, 4)
    m = Mt("nail", hx("#e8b5a0"), .2, .15, .5, fog=False); s_ = m.N.new("ShaderNodeSeparateXYZ"); m.L.new(m.attr("uvn", "Vector"), s_.inputs[0]); c = m.mix(m.rng(s_.outputs["Y"], 1, 0, .07, .12), hx("#e2a08c"), hx("#f2e4d2")); c = m.mix(m.rng(s_.outputs["Y"], 0, .45, .80, .88), c, hx("#f3d3c6")); m.base(c); m.bump(m.noise(14, 2, (6, 1, .3), "uvn"), .12, .01)
    o = mesh_ob("nail", bend(V), F, m, C_R, attrs={"uvn": ("FLOAT_VECTOR", np.stack([U, VV, 0 * U], -1))}); md = o.modifiers.new("t", "SOLIDIFY"); md.thickness = .035; md.offset = -1; o.parent = FIN; return o
nail()
_puB = Vector(bend(PU[None] * 1.0)[0])


def bench():
    wd = wood("plank", False, .55, "#5e3a1c", "#b98650"); V, F = splinter(TIPR, 1.25, 110, 40, 0); V = V.copy(); _t = np.clip((TIPR - V[:, 2]) / .42, 0, 1) ** .8; V[:, 1] *= .75 * _t; V[:, 0] = SHEAR * (V[:, 2] - TIPR) + (V[:, 0] - SHEAR * (V[:, 2] - TIPR)) * .75 * _t; o = mesh_ob("sliver", V, F, wood("sliverw", False, 3.0), C_R); o.location = (OX, 0, 0)
    g = np.random.default_rng(6); nx, ny = 220, 170; xs, ys = np.linspace(-11, 11, nx), np.linspace(-2.6, 5.5, ny); X, Y = np.meshgrid(xs, ys, indexing="ij"); Z = np.zeros_like(X)      # 木紋沿 X 的台面：溝、裂縫、木刺翹起的缺口
    for k in range(70): c, w, a = g.uniform(-2.6, 5.5), g.uniform(.02, .10), g.uniform(-.07, .02); Z += a * np.exp(-((Y - c - .12 * np.sin(X * .35 + k)) / w) ** 2) * (.5 + .5 * np.sin(X * g.uniform(.2, .6) + k))
    Z -= .16 * np.exp(-((Y - .02) / .10) ** 2) * np.exp(-((X - 1.0) / 1.0) ** 2); Z -= .05 * ss(-Y, 2.45, 2.6)
    V = np.stack([X, Y, Z], -1).reshape(-1, 3); i = np.arange(nx - 1)[:, None]; j = np.arange(ny - 1)[None]; F = np.stack([i * ny + j, (i + 1) * ny + j, (i + 1) * ny + j + 1, i * ny + j + 1], -1).reshape(-1, 4); e = np.array([i_ * ny for i_ in range(nx)]); Vb = V[e] + [0, .04, -1.6]; n0 = len(V); V = np.concatenate([V, Vb]); F = np.concatenate([F, np.stack([e[:-1], n0 + np.arange(nx - 1), n0 + np.arange(1, nx), e[1:]], -1)])
    Vq = V[:, [2, 1, 0]]; wd2 = wood("plankx", False, .55, "#5a371b", "#b07d49")            # 材質的紋路沿物件 Z；整塊轉 90° 讓紋路沿世界 X
    o = mesh_ob("plank", Vq, F[:, ::-1], wd2, C_R); o.rotation_euler = (0, 0, 0); o.matrix_world = Matrix(((0, 0, 1, OX), (0, 1, 0, 0), (1, 0, 0, 0), (0, 0, 0, 1)))
    parts = []
    for k in range(26): x, y = g.uniform(-3.2, 3.2), g.uniform(-2.0, 2.5); l_ = g.uniform(.05, .22); a = g.uniform(0, 3.14); u = np.linspace(-1, 1, 6); parts.append(tube(np.stack([x + l_ * u * math.cos(a), y + l_ * u * math.sin(a), .02 + .03 * u**2 + 0 * u], -1), .018 * (1.1 - u**2), 5))
    o = mesh_ob("dust", *merge(parts), wood("dustw", False, 4), C_R); o.location = (OX, 0, .01)
    def bx(n, lo, hi, m):
        bm = bmesh.new(); vs = bmesh.ops.create_cube(bm, size=1)["verts"]; bmesh.ops.scale(bm, vec=[b - a for a, b in zip(lo, hi)], verts=vs); bmesh.ops.translate(bm, vec=[(a + b) / 2 for a, b in zip(lo, hi)], verts=vs); bmesh.ops.bevel(bm, geom=bm.edges[:], offset=.12, segments=3, affect="EDGES"); me = bpy.data.meshes.new(n); bm.to_mesh(me); bm.free(); me.materials.append(m.m); o = bpy.data.objects.new(n, me); o.location.x = OX; C_R.objects.link(o)
    bx("bk1", (-16, 14, -2), (-3, 20, 3.2), wd); bx("bk2", (-14, 15, 3.3), (-4, 20, 6), wood("wk", False, .4, "#3c2413", "#84592f")); bx("jar", (5.5, 22, -2), (9.0, 25, 5), Mt("jar", hx("#4d6a70"), .3, 0, .3, fog=False)); bx("jar2", (-1.5, 26, -2), (3, 30, 4), Mt("jar2", hx("#b5652a"), .3, 0, .3, fog=False)); bx("table", (-40, 5.6, -3), (40, 60, -2), Mt("tb", hx("#3a2a20"), .5, fog=False))
    w = Mt("wall", hx("#2c2f33"), .9, fog=False); n = w.noise(.05, 3); w.base(w.mix(w.rng(n, 0, 1), hx("#33383f"), hx("#8a7058"))); w.b.inputs["Emission Color"].default_value = (*hx("#6b5848"), 1); w.b.inputs["Emission Strength"].default_value = .35; mesh_ob("wall", [(OX - 60, 42, -30), (OX + 60, 42, -30), (OX + 60, 42, 60), (OX - 60, 42, 60)], [(0, 1, 2, 3)], w, C_R, False)
    for k, (x, y, z, r, c_, s) in enumerate(((-8, 36, 7, .7, "#ffb45a", 14), (-2, 38, 11, .8, "#ffc87a", 12), (4, 37, 6, .6, "#ff9a48", 12), (-11, 38, 1, .5, "#ffd79a", 9), (9, 38, 12, .7, "#ffb45a", 11), (12, 38, 4, .6, "#ffcf8a", 9))): D, _, Fb = uvs(12, 16); o = mesh_ob(f"bokeh{k}", D * r, Fb, Mt(f"bk{k}", hx(c_), fog=False, emit=s), C_R); o.location = (OX + x, y, z)
bench()


def basis(padw, up):                        # 手指局部：+Z＝往手掌、-Y＝指腹方向
    z = Vector(up).normalized(); y = -Vector(padw); y = (y - z * y.dot(z)).normalized(); x = y.cross(z); return Matrix((x, y, z)).transposed().to_quaternion()
Q_PRESS = basis((.76, .12, -.64), (.64, .05, .77)); Q_SHOW = basis((.10, -.98, -.15), (.20, -.12, .97))
def fing(f):
    """刺點離木刺尖多高、轉向指腹朝鏡頭的程度、紅腫量。第 469 格＝第 1 格。"""
    if f < 200: h = pchip([1, 12, F_POKE, 34, 52], [1.10, .62, 0.0, -.46, -.48], f); return h, 0.0, 0.0
    h = pchip([400, 418, 432, 446, 458, 469, 480], [-.48, -.44, .75, 1.55, 1.42, 1.10, .7], f); t = float(ss(f, 421, 440) * (1 - ss(f, 452, 468.5))); red = float(1 - ss(f, 455, 468.9)); return h, t, red
def set_finger(f):
    h, t, red = fing(f); q = Q_PRESS.slerp(Q_SHOW, t); FIN.rotation_mode = "QUATERNION"; FIN.rotation_quaternion = q; tip = Vector((OX, 0, TIPR + h)); FIN.location = tip - q @ _puB + Vector((.25 * t, -.2 * t, .1 * t)); RED.default_value = red; HOLE.default_value = red * (1.0 if f > 400 else 0) + (1.0 if F_POKE < f < 200 else 0); KEYS["swell"].value = red; KEYS["dent"].value = float(np.exp(-((h + .0) / .10) ** 2)) * .9 + (.55 if h < -.05 else 0) * float(ss(-h, .05, .25))


# ============================================================ 燈光
def area(name, loc, aim, size, power, col, c):
    l = bpy.data.lights.new(name, "AREA"); l.size = size; l.energy = power; l.color = col; o = bpy.data.objects.new(name, l); o.location = loc; o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); c.objects.link(o); return o
area("key", (-9, -15, 14), (0, 0, 1), 9, 5200, (1, .93, .86), C_M); area("rimL", (-12, 9, 9), (0, 0, 0), 7, 5200, (.7, .82, 1), C_M); area("rimR", (12, 7, 3), (0, 0, 0), 7, 3000, (1, .62, .5), C_M); area("fill", (8, -16, -6), (0, 0, 0), 12, 1500, (1, .75, .72), C_M)
area("rkey", (OX - 7, -8, 10), (OX, 0, 1), 5, 2600, (1, .94, .86), C_R); area("rrim", (OX + 7, 7, 7), (OX, 0, 2), 4, 1900, (1, .78, .55), C_R); area("rfill", (OX + 6, -10, 3), (OX, 0, 1.5), 8, 900, (.8, .88, 1), C_R); area("rback", (OX, 24, 14), (OX, 18, 0), 14, 6000, (1, .78, .55), C_R)
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; BG = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")

# ============================================================ 相機：（格, 目標 x, z, 看得到的高度 D, 方位, 仰角）
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 50; cam.data.clip_end = 300; LENSK = 50 / 36
KM = [(CUT1 - 2, -.2, -9.6, 11, 8, 2), (CUT1 + 4, -.2, -7.6, 11.5, 8, 2), (76, .0, -.9, 14.5, 4, 5), (100, -2.6, .2, 13.8, -4, 6), (120, -4.1, .7, 12.4, -7, 6), (160, -4.0, 1.0, 12.6, -5, 5), (196, -1.3, 6.3, 17.6, 1, 3), (238, -1.2, 6.4, 17.4, 2, 3), (256, 1.0, 6.6, 12.2, 6, 3), (310, 1.5, 5.6, 11.6, -4, 2), (334, .0, 1.2, 19.5, -6, 4), (398, -.1, .4, 18.5, 7, 5), (405, -.1, -3.6, 15, 6, 3), (CUT2 + 2, -.2, -10.2, 11, 6, 2)]
KR = [(1, .45, 1.95, 7.0, 10, 9), (18, .40, 1.70, 6.5, 8, 8), (30, .20, .98, 4.0, 3, 6), (42, .03, .62, 1.5, 0, 4), (CUT1 + 1, .02, 1.02, .75, 0, 3)]
KR2 = [(CUT2 - 1, .02, .50, .75, 0, 3), (CUT2 + 6, .03, .72, 1.5, 1, 4), (430, .35, 1.55, 4.6, 5, 7), (446, .50, 2.15, 6.0, 9, 8), (458, .47, 2.05, 6.7, 10, 9), (469, .45, 1.95, 7.0, 10, 9)]
def set_cam(f):
    K = KR if f < CUT1 else KM if f < CUT2 else KR2; v = [pchip([k[0] for k in K], ([math.log(k[3]) for k in K] if j == 3 else [k[j] for k in K]), f) for j in range(1, 6)]; x, z, D, az, el = v[0], v[1], math.exp(v[2]), math.radians(v[3]), math.radians(v[4]); real = K is not KM
    g = Vector((x + (OX if real else 0), 0, z)); L = D * LENSK; j = D * .0013; g += Vector((math.sin(f * .094) + .5 * math.sin(f * .23), 0, .8 * math.sin(f * .121 + 1))) * j * min(1, abs(f - 1) / 20, abs(469 - f) / 20)
    p = g + Vector((-math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * L; cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.clip_start = L * .05
    d = cam.data.dof; d.use_dof = P.get("dof", True); d.focus_distance = L * (1.0 if real else .985); d.aperture_fstop = (1.15 / D if real else 1.0) if real else .35
    return D


def goto(f):
    f = float(f); real = f < CUT1 or f >= CUT2; C_M.hide_render = real; C_R.hide_render = not real; D = set_cam(f); BG.inputs[0].default_value = (.32, .30, .30, 1) if real else (.45, .20, .22, 1); BG.inputs[1].default_value = .35 if real else .75
    if real: set_finger(f)
    else:
        o = spl_off(f); SPL.location.z = o; SPL.location.x = 0; setco(SK, push(SK_V, o)); W = push(SKN_V, o); setco(SKN, W); R = set_vessel(f); set_muscle(R); set_rbc(f, R); set_cells(f); set_bact(f); set_sig(f)
    bpy.context.view_layer.update(); return round(D, 2)


# ============================================================ 渲染設定
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try: r.engine = eng; break
    except TypeError: pass
r.resolution_x, r.resolution_y, r.resolution_percentage = P.get("w", 720), P.get("h", 1280), P.get("pct", 100)
for a_, v_ in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", 2), ("use_shadow_jitter_viewport", False)):
    try: setattr(sc.eevee, a_, v_)
    except Exception as ex: print("eevee", a_, ex)
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - Punchy")
except TypeError: pass
sc.view_settings.exposure = P.get("exposure", .55); r.use_motion_blur = False
ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng; ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl, hs, gl, go_ = (ng.nodes.new(k) for k in ("CompositorNodeRLayers", "CompositorNodeHueSat", "CompositorNodeGlare", "NodeGroupOutput")); hs.inputs["Saturation"].default_value = P.get("sat", 1.12)
for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.4), ("Strength", .22), ("Size", .5)): gl.inputs[k_].default_value = v_
ng.links.new(rl.outputs["Image"], hs.inputs["Image"]); ng.links.new(hs.outputs[0], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], go_.inputs[0]); r.use_compositing = True
sc.frame_start, sc.frame_end = 1, NF; r.image_settings.file_format = "PNG"; json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"))
print("BUILD sec", round(time.time() - T00, 1), flush=True)
if P.get("sim_only"): print("DONE"); sys.exit(0)
if P.get("anim"):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _smooth
    F0, F1 = P.get("frames", [1, NF])
    for i, t in _smooth.out_times(F0, F1, FPS, P.get("out_fps", FPS)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path): continue
        goto(t); r.filepath = path; bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [1]):
        sc.frame_set(int(fr)); t_ = time.time(); q = goto(fr); t2 = time.time(); r.filepath = os.path.join(OUT, f"prev_{int(fr):04d}.png"); bpy.ops.render.render(write_still=True)
        print("RENDER", fr, q, "state", round(t2 - t_, 2), "render", round(time.time() - t2, 2), flush=True)
bpy.app.driver_namespace["goto"] = goto      # framing_check.py 直接叫這個擺位；換格 handler 裡改網格會讓 Blender 5.3 當掉
print("DONE")
