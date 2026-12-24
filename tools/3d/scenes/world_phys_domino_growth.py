"""骨牌放大鏈（Wrecktonic，2026-12-23）：13 塊骨牌，每一塊是前一塊的 1.5 倍，5 公分推倒 6.5 公尺，最後砸進一堆裝滿彩球的木箱。
- **骨牌自己算，不用 Bullet**：大小差 130 倍，Bullet 的碰撞邊界在小塊會失真。每塊是繞前底邊轉的剛體（I = m(h²+t²)/3），
  前後兩塊用彈簧阻尼接觸＋庫侖摩擦，步長 4e-5 秒（減半結果差 < 0.01 秒）。標準骨牌厚度比 0.156 在這個模型推不動 1.5 倍，
  所以厚度 = 高的 1/10、間距 = 高的 0.65 倍（掃描過的可行範圍）。
- 木箱與彩球用 Blender 剛體，最大那塊是 kinematic（15 公噸對幾十公斤，反作用力用固定阻力矩近似）。
- **自相似運鏡**：骨牌位置是等比級數，存在一個縮放中心 A（P_i − A = 1.6 h_i），鏡位 = A + h(κ)·v 就會每塊看起來一樣大，
  只有旁邊的硬幣、杯子、足球、假人告訴你變大了多少。
- 468 格（24 格時間軸）：A 跟拍 → B 巨塊砸箱（慢動作）→ C 整段倒帶、鏡頭飛回第 1 塊（最後一格＝第 1 格）。
用法：Blender -b --factory-startup -noaudio -P world_phys_domino_growth.py -- params.json outdir
"""
import bpy, bmesh, math, random, json, sys, os, time, hashlib, tempfile
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(11)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
FPS, SIM_FPS = 24, 120
sc.render.fps = SIM_FPS
STATS = {}

# ---------- 骨牌鏈 ----------
N, H1, RATIO = P.get("n", 13), P.get("h1", 0.05), P.get("ratio", 1.5)
GAP, TR, WR, RHO, MU = P.get("gap", 0.65), P.get("tr", 0.10), 0.5, 1100.0, P.get("mu", 0.25)
H = H1 * RATIO ** np.arange(N); T_ = TR * H; W = WR * H; MASS = RHO * H * T_ * W
PX = np.zeros(N)
for i in range(1, N):
    PX[i] = PX[i - 1] + GAP * H[i - 1] + T_[i]
APEX = PX[0] - (GAP + TR * RATIO) * H[0] / (RATIO - 1)
KH = float((PX[0] - APEX) / H[0])
CR = 0.9                                  # 木箱邊長
CX0 = PX[-1] + P.get("crate_d", 2.4)      # 木箱堆前緣
CNX, CNY, CNZ = 2, 4, 3
HIT_TH = math.atan2(CX0 - PX[-1], CR * CNZ)
END_TH = math.radians(85)


def chain(T, dt=4e-5):
    h, t, m = H, T_, MASS
    I = m * (h * h + t * t) / 3
    g = 9.81; th = np.zeros(N); om = np.zeros(N); th[0] = P.get("th0", 0.2)
    k = 3e4 * m[:-1] * g / h[:-1]; c = 0.7 * np.sqrt(k * m[:-1] / 3)
    kg = 2e3 * m * g * h; cg = 1.2 * np.sqrt(kg * I)
    lim = np.full(N, np.pi / 2); lim[-1] = END_TH
    out, hit, land = [], [None] * N, [None] * N
    every = int(round(1 / SIM_FPS / dt)); dt = 1 / SIM_FPS / every
    x0, x1, H0, HB, T0, T1 = PX[:-1], PX[1:], h[:-1], h[1:], t[:-1], t[1:]
    vs = 0.02 * np.sqrt(g * h[:-1])
    for s in range(int(T / dt)):
        if s % every == 0:
            out.append(th.copy())
        S, C = np.sin(th), np.cos(th)
        tq = m * g * (h / 2 * S - t / 2 * C)
        tq += np.where(th < 0, -kg * th - cg * om, 0) + np.where(th > lim, np.minimum(0, -kg * (th - lim) - cg * om), 0)
        if HIT_TH < th[-1] and om[-1] > 0:
            tq[-1] -= 0.12 * m[-1] * g * h[-1]        # 木箱被壓爛的阻力（近似）
        S0, C0, S1, C1 = S[:-1], C[:-1], S[1:], C[1:]

        def contact(px, pz, nx, nz, d, on):
            rx = om[:-1] * pz - om[1:] * pz
            rz = -om[:-1] * (px - x0) + om[1:] * (px - x1)
            f = np.where(on, np.maximum(0, k * d + c * (rx * nx + rz * nz)), 0)
            ff = MU * f * np.tanh((-rx * nz + rz * nx) / vs)
            Fx, Fz = f * nx - ff * nz, f * nz + ff * nx
            tq[1:] += pz * Fx - (px - x1) * Fz
            tq[:-1] -= pz * Fx - (px - x0) * Fz
        ax, az = x0 + H0 * S0, H0 * C0
        dx = ax - x1; u = dx * C1 - az * S1; v = dx * S1 + az * C1
        d = u + T1; on = (d > 0) & (d < 0.5 * T1) & (v > 0) & (v < HB)
        for j in np.nonzero(on)[0]:
            if hit[j + 1] is None:
                hit[j + 1] = s * dt
        contact(ax, az, C1, -S1, d, on)
        for q in (0, 1):
            bx = x1 - T1 * C1 + q * HB * S1; bz = T1 * S1 + q * HB * C1
            dx = bx - x0; d2 = -(dx * C0 - bz * S0); v = dx * S0 + bz * C0
            contact(bx, bz, C0, -S0, d2, (d2 > 0) & (d2 < 0.5 * T0) & (v > 0) & (v < H0) & ~on)
        om += tq / I * dt; th += om * dt
        if land[-1] is None and th[-1] > lim[-1] - 0.01:
            land[-1] = s * dt
    return np.array(out), hit, land


SIM_T = P.get("sim_t", 11.0)
t0 = time.time()
# 骨牌軌跡只看這幾個參數：算一次存在暫存資料夾（檢查、預覽、接著渲時不用每次重算 10 秒）
_key = hashlib.sha256(json.dumps([N, H1, RATIO, GAP, TR, WR, RHO, MU, P.get("th0", 0.2), HIT_TH, END_TH, SIM_T, SIM_FPS, 2]).encode()).hexdigest()[:16]
_cf = os.path.join(tempfile.gettempdir(), f"domino_chain_{_key}.json")
try:
    _d = json.load(open(_cf)); TH, HIT, LAND = np.array(_d["th"]), _d["hit"], _d["land"]
except Exception:
    TH, HIT, LAND = chain(SIM_T)
    json.dump({"th": TH.tolist(), "hit": HIT, "land": LAND}, open(_cf + f".{os.getpid()}", "w")); os.replace(_cf + f".{os.getpid()}", _cf)
SIM_END = len(TH)
i_ = int(np.argmax(TH[:, -1] > HIT_TH)); T_CRATE = i_ / SIM_FPS      # 最大那塊碰到木箱
T_LAND = LAND[-1]
E_RATIO = float((RATIO ** 4) ** (N - 1))
print("CHAIN sec", round(time.time() - t0, 1), "hit", [None if x is None else round(x, 3) for x in HIT], "crate", round(T_CRATE, 3), "land", T_LAND)

# ---------- 小工具 ----------
def coll(n):
    c = bpy.data.collections.new(n); sc.collection.children.link(c); return c


C_W, C_RB = coll("world"), coll("bodies")
def hexc(h):
    h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))
def smooth(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, t): return a + (b - a) * t


M = {}
def mat(name, col=(1, 1, 1), rough=0.5, metal=0.0, kind=None, coat=0.0):
    if name in M:
        return M[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; N_, L = nt.nodes, nt.links
    b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = 0.08
    tc = N_.new("ShaderNodeTexCoord")

    def noise(scale, detail=5, vec=None, stretch=None):
        n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
        v = vec or tc.outputs["Object"]
        if stretch:
            mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch; L.new(v, mp.inputs["Vector"]); v = mp.outputs["Vector"]
        L.new(v, n.inputs["Vector"]); return n.outputs["Fac"]

    def rng(fac, lo, hi, a=0.3, z=0.7):
        r_ = N_.new("ShaderNodeMapRange"); L.new(fac, r_.inputs["Value"])
        for k_, v_ in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi)):
            r_.inputs[k_].default_value = v_
        return r_.outputs["Result"]

    def mul(a, b_):
        x = N_.new("ShaderNodeMath"); x.operation = "MULTIPLY"; L.new(a, x.inputs[0]); L.new(b_, x.inputs[1]); return x.outputs[0]

    def tint(fac, colsock=None):      # 底色 × 灰階
        mx = N_.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 1
        A = [s for s in mx.inputs if s.type == "RGBA"]
        if colsock:
            L.new(colsock, A[0])
        else:
            A[0].default_value = (*col, 1)
        L.new(fac, A[1]); L.new([s for s in mx.outputs if s.type == "RGBA"][0], b.inputs["Base Color"])

    def bump(fac, k, dist):
        bp = N_.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = k; bp.inputs["Distance"].default_value = dist
        L.new(fac, bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
    if kind in ("objcol", "wood", "steelpaint"):
        oi = N_.new("ShaderNodeObjectInfo")
    if kind == "objcol":
        L.new(oi.outputs["Color"], b.inputs["Base Color"])
    elif kind == "domino":            # 烤漆木：細微粗糙度變化，紋理跟著骨牌大小走（Generated）
        L.new(rng(noise(5, 4, tc.outputs["Generated"]), rough - 0.06, rough + 0.14), b.inputs["Roughness"])
        tint(rng(noise(4, 8, tc.outputs["Generated"], (1.5, 2.2, 1.0)), 0.92, 1.04))
    elif kind == "wood":
        g_ = noise(3.0, 6, stretch=(1.2, 14, 14)); tint(rng(g_, 0.55, 1.15), oi.outputs["Color"]); bump(g_, 0.25, 0.004)
    elif kind == "steelpaint":        # 貨櫃：掉漆、水痕
        g_ = noise(1.2, 8, stretch=(2.5, 2.5, 0.25)); tint(rng(g_, 0.62, 1.05), oi.outputs["Color"])
        L.new(rng(noise(3), 0.35, 0.65), b.inputs["Roughness"])
    elif kind == "ground":            # 混凝土碼頭：大塊污漬＋中＋細砂粒（貼地特寫也有細節）
        f1, f2, f3 = noise(0.16, 7), noise(3.0, 12), noise(900, 6)
        tint(mul(mul(rng(f1, 0.62, 1.1), rng(f2, 0.80, 1.08)), rng(f3, 0.62, 1.22, 0.36, 0.64)))
        L.new(rng(f1, 0.42, 0.78), b.inputs["Roughness"]); bump(f3, 0.5, 0.0012)
    elif kind == "sea":
        g_ = noise(0.35, 5, stretch=(1, 2.5, 1)); bump(g_, 0.5, 0.6)
    M[name] = m
    return m


def ob_from(name, bm, mats, smooth_sh=False, c=C_W, data=False):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for x in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(x)
    if smooth_sh:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        try:
            me.set_sharp_from_angle(angle=math.radians(35))
        except Exception:
            pass
    if data:
        return me
    ob = bpy.data.objects.new(name, me); c.objects.link(ob); return ob


def inst(name, me, loc, rz=0, col=None, c=C_W):
    ob = bpy.data.objects.new(name, me); ob.location = loc; ob.rotation_euler = (0, 0, rz)
    if col:
        ob.color = (*col, 1)
    c.objects.link(ob); return ob


def box(bm, lo, hi, bevel=0.0, seg=2, mi=0):
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    lo, hi = Vector(lo), Vector(hi)
    for v in vs:
        v.co = Vector((lerp(lo[i], hi[i], v.co[i] + 0.5) for i in range(3)))
    fs = {f for v in vs for f in v.link_faces}
    for f in fs:
        f.material_index = mi
    if bevel > 0:
        r_ = bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=bevel, segments=seg, affect="EDGES", profile=0.5)
        for f in r_["faces"]:
            f.material_index = mi


def lathe(bm, prof, seg=40, mi=0):
    rings = [[bm.verts.new((r_ * math.cos(2 * math.pi * j / seg), r_ * math.sin(2 * math.pi * j / seg), z)) for j in range(seg)] for r_, z in prof]
    for a, b_ in zip(rings, rings[1:]):
        for j in range(seg):
            f = bm.faces.new((a[j], a[(j + 1) % seg], b_[(j + 1) % seg], b_[j])); f.material_index = mi
    for r_, flip in ((rings[0], True), (rings[-1], False)):
        f = bm.faces.new(r_[::-1] if flip else r_); f.material_index = mi


# ---------- 骨牌（原點＝前底邊，+X 是倒下方向） ----------
GRAD = [hexc(h) for h in ("#f7b500", "#f58200", "#f05000", "#e02414", "#c80f38", "#b00c70", "#7a18a8", "#4526c0", "#1846d0", "#0670c4", "#008c9c", "#058a50", "#d00c14")]
PIP = {0: [], 1: [(0, 0)], 2: [(-1, 1), (1, -1)], 3: [(-1, 1), (0, 0), (1, -1)], 4: [(-1, 1), (1, 1), (-1, -1), (1, -1)],
       5: [(-1, 1), (1, 1), (0, 0), (-1, -1), (1, -1)], 6: [(-1, 1), (-1, 0), (-1, -1), (1, 1), (1, 0), (1, -1)]}
PIPM = mat("pip", (0.86, 0.85, 0.80), 0.35, coat=0.3)
DOM = []
for i in range(N):
    h, t, w = float(H[i]), float(T_[i]), float(W[i])
    bm = bmesh.new()
    box(bm, (-t, -w / 2, 0), (0, w / 2, h), bevel=0.012 * h, seg=3)
    tot = min(12, i + 1); top = tot // 2; bot = tot - top
    for side in (0, 1):
        x = 0.0 if side == 0 else -t
        s = 1 if side == 0 else -1
        for half, cnt in ((0.75, top), (0.25, bot)):
            for (a, b_) in PIP[cnt]:
                m_ = Matrix.Translation((x, a * 0.125 * h, half * h + b_ * 0.135 * h)) @ Matrix.Rotation(math.pi / 2, 4, "Y")
                r_ = bmesh.ops.create_cone(bm, cap_ends=True, segments=28, radius1=0.043 * h, radius2=0.043 * h, depth=0.008 * h, matrix=m_)
                for f in {f for v in r_["verts"] for f in v.link_faces}:
                    f.material_index = 1
        box(bm, (x - 0.003 * h, -w * 0.40, 0.494 * h), (x + 0.003 * h, w * 0.40, 0.506 * h), mi=1)
    ob = ob_from(f"dom{i + 1}", bm, [mat(f"lacq{i}", GRAD[i % len(GRAD)], 0.28, kind="domino", coat=0.5), PIPM], True)
    ob.location = (PX[i], 0, 0); DOM.append(ob)

# 巨塊的碰撞代理
bm = bmesh.new(); box(bm, (-T_[-1], -W[-1] / 2, 0), (0, W[-1] / 2, H[-1]))
PROXY = ob_from("giant_col", bm, mat("proxy")); PROXY.location = DOM[-1].location; PROXY.hide_render = True
for ob in DOM + [PROXY]:
    i = N - 1 if ob is PROXY else DOM.index(ob)
    ob.rotation_mode = "XYZ"
    ob.keyframe_insert("rotation_euler", index=1, frame=1)
    act = ob.animation_data.action
    fc = act.layers[0].strips[0].channelbags[0].fcurves[0]
    fc.keyframe_points.clear(); fc.keyframe_points.add(SIM_END)
    co = np.empty(SIM_END * 2); co[0::2] = np.arange(1, SIM_END + 1); co[1::2] = TH[:, i]
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [1] * SIM_END)
    fc.update()

# ---------- 碼頭 ----------
gm = mat("ground", (0.30, 0.285, 0.265), 0.6, kind="ground")
bm = bmesh.new(); box(bm, (-60, -40, -1), (75, 26, 0)); GROUND = ob_from("ground", bm, gm)
dark = mat("joint", (0.035, 0.033, 0.03), 0.9)
bm = bmesh.new()                                         # 伸縮縫（路線避開骨牌正下方）
for x in range(-58, 75, 6):
    if x + 3 < 0 or x > 14:
        box(bm, (x + 2.985, -40, 0.0), (x + 3.015, 26, 0.004))
for y in (-15, -9, -3.6, 3.6, 9, 15):
    box(bm, (-60, y - 0.015, 0.0), (75, y + 0.015, 0.004))
ob_from("joints", bm, dark)
yel = mat("line", (0.72, 0.42, 0.03), 0.6)
bm = bmesh.new()
for s in (-1, 1):
    box(bm, (-60, s * 5.0 - 0.07, 0), (75, s * 5.0 + 0.07, 0.022))
ob_from("lines", bm, yel)
bm = bmesh.new(); box(bm, (-600, 27, -3.2), (900, 1500, -3.0)); ob_from("sea", bm, mat("sea", (0.02, 0.06, 0.09), 0.12, kind="sea"))
bm = bmesh.new()
box(bm, (-60, 25.4, 0.0), (75, 26.0, 0.35), bevel=0.03, mi=0)
ob_from("curb", bm, mat("curb", (0.55, 0.40, 0.05), 0.6))


def container_mesh():
    bm = bmesh.new(); L_, W_, Hc = 6.06, 2.44, 2.59
    def corr(p0, du, n, dep):      # 梯形浪板
        us = []
        for k in range(n):
            a = k / n
            for q, d in ((0.0, 0), (0.25, 0), (0.42, 1), (0.83, 1)):
                us.append((a + q / n, d))
        us.append((1.0, 0)); prev = None
        for u, d in us:
            b0 = p0 + du * u + dep * d
            row = (bm.verts.new(b0 + Vector((0, 0, 0.14))), bm.verts.new(b0 + Vector((0, 0, Hc - 0.12))))
            if prev:
                bm.faces.new((prev[0], row[0], row[1], prev[1]))
            prev = row
    x, y = L_ / 2 - 0.08, W_ / 2 - 0.03
    corr(Vector((-x, -y, 0)), Vector((2 * x, 0, 0)), 20, Vector((0, 0.05, 0)))
    corr(Vector((x, y, 0)), Vector((-2 * x, 0, 0)), 20, Vector((0, -0.05, 0)))
    corr(Vector((-x + .02, y, 0)), Vector((0, -2 * y, 0)), 8, Vector((0.05, 0, 0)))
    corr(Vector((x - .02, -y, 0)), Vector((0, 2 * y, 0)), 8, Vector((-0.05, 0, 0)))
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(bm, (sx * L_ / 2 - (0.14 if sx > 0 else 0), sy * W_ / 2 - (0.12 if sy > 0 else 0), 0), (sx * L_ / 2 + (0.14 if sx < 0 else 0), sy * W_ / 2 + (0.12 if sy < 0 else 0), Hc), 0.01, 1)
    for z0, z1 in ((0, 0.16), (Hc - 0.13, Hc)):
        for sy in (-1, 1):
            box(bm, (-L_ / 2 + .13, sy * W_ / 2 - (0.08 if sy > 0 else 0), z0 + .004), (L_ / 2 - .13, sy * W_ / 2 + (0.08 if sy < 0 else 0), z1 - .004))
        for sx in (-1, 1):
            box(bm, (sx * L_ / 2 - (0.08 if sx > 0 else 0), -W_ / 2 + .11, z0 + .004), (sx * L_ / 2 + (0.08 if sx < 0 else 0), W_ / 2 - .11, z1 - .004))
    box(bm, (-L_ / 2 + 0.05, -W_ / 2 + 0.05, Hc - 0.07), (L_ / 2 - 0.05, W_ / 2 - 0.05, Hc - 0.03))
    return ob_from("container", bm, mat("steelpaint", kind="steelpaint"), data=True)


CM = container_mesh()
CC = [hexc(h) for h in ("#a83a22", "#1f4f7a", "#2f6b4f", "#b8791d", "#7a7f84", "#6b2230", "#d0cdc4", "#1d6f7d")]
rg = random.Random(5)
def stack(x, y, n, rz=0.0):
    for k in range(n):
        inst("cont", CM, (x + rg.uniform(-.06, .06), y + rg.uniform(-.04, .04), k * 2.6), rz, rg.choice(CC))
for k in range(8):                                        # 遠端（鏡頭往 +X 看的背景）
    stack(46 + rg.uniform(-1, 1), -26 + k * 6.3, rg.choice((2, 3, 4, 3)), math.pi / 2)
for k in range(9):                                        # 右側（+Y，貼著海）
    if k not in (3,):
        stack(-22 + k * 6.6, 19.5, rg.choice((1, 2, 3, 2)))
for k in range(9):                                        # 左側後方（只在砸箱鏡頭和倒帶出現）
    stack(-34 + k * 6.6, -34, rg.choice((2, 3, 4)))
for k in range(7):
    stack(-44, -22 + k * 6.3, rg.choice((2, 3)), math.pi / 2)


def gantry(x, y, s, rz):                                  # 岸邊起重機剪影
    bm = bmesh.new()
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(bm, (sx * 9 - .7, sy * 8 - .7, 0), (sx * 9 + .7, sy * 8 + .7, 38))
        box(bm, (sx * 9 - .5, -8, 13), (sx * 9 + .5, 8, 14.5)); box(bm, (sx * 9 - .5, -8, 36), (sx * 9 + .5, 8, 38))
    for sy in (-1, 1):
        box(bm, (-22, sy * 2.5 - .6, 38), (52, sy * 2.5 + .6, 40.4))
        box(bm, (-9, sy * 2.5 - .5, 40), (-7.6, sy * 2.5 + .5, 60))
    box(bm, (-20, -4, 40.4), (-11, 4, 45))
    ob = ob_from("gantry", bm, mat("gantry", hexc("#c4452a"), 0.5)); ob.location = (x, y, -1); ob.rotation_euler = (0, 0, rz); ob.scale = (s,) * 3
    for sy in (-1, 1):
        bm = bmesh.new(); a, b_ = Vector((-8, sy * 2.5, 60)), Vector((48, sy * 2.5, 40.5)); d = b_ - a
        bmesh.ops.create_cone(bm, segments=8, radius1=.22, radius2=.22, depth=d.length, matrix=Matrix.Translation((a + b_) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4())
        o2 = ob_from("stay", bm, M["gantry"]); o2.parent = ob
gantry(120, 62, 1.0, 1.9); gantry(185, 78, 1.0, 1.75)

# ---------- 尺度參照 ----------
def side(i, k=0.0):      # 第 i 塊旁邊（右側 +Y），k＝再往外幾倍寬
    return Vector((PX[i - 1] - 0.05 * H[i - 1], W[i - 1] * (0.5 + k), 0))


bm = bmesh.new()                                          # 硬幣（直徑 24 mm）平放
lathe(bm, [(0.0105, 0), (0.012, 0.0003), (0.012, 0.0015), (0.0112, 0.0018), (0.0106, 0.0013), (0.0076, 0.0013), (0.0072, 0.0017), (0.0045, 0.0019), (0.002, 0.0017)], 64)
COIN = ob_from("coin", bm, mat("coin", hexc("#d8b25c"), 0.30, 0.85), True); COIN.location = Vector((PX[0] + 0.012, -0.052, 0))
bm = bmesh.new()                                          # 馬克杯（高 9.5 cm）
lathe(bm, [(0.030, 0), (0.037, 0.003), (0.040, 0.012), (0.041, 0.092), (0.0395, 0.095), (0.037, 0.092), (0.036, 0.012), (0.01, 0.009)], 56)
pts = [Vector((0.040 + 0.028 * math.sin(a), 0, 0.050 - 0.030 * math.cos(a))) for a in np.linspace(0, math.pi, 15)]
prev = None
for q, p in enumerate(pts):
    tg = (pts[min(q + 1, 14)] - pts[max(q - 1, 0)]).normalized(); n_ = tg.cross(Vector((0, 1, 0)))
    ring = [bm.verts.new(p + 0.0055 * (math.cos(b_) * n_ + math.sin(b_) * Vector((0, 1.3, 0)))) for b_ in np.linspace(0, 2 * math.pi, 12, endpoint=False)]
    if prev:
        for j in range(12):
            bm.faces.new((prev[j], prev[(j + 1) % 12], ring[(j + 1) % 12], ring[j]))
    prev = ring
MUG = ob_from("mug", bm, mat("mug", hexc("#e9e4d8"), 0.25, coat=0.6), True); MUG.location = side(3, 0.62); MUG.rotation_euler = (0, 0, 0.7)
bm = bmesh.new()                                          # 足球（直徑 22 cm）：截角二十面體上色
bmesh.ops.create_icosphere(bm, subdivisions=4, radius=0.11)
ico = bmesh.new(); bmesh.ops.create_icosphere(ico, subdivisions=1, radius=1.0); cs = [v.co.normalized() for v in ico.verts]; ico.free()
for f in bm.faces:
    c_ = f.calc_center_median().normalized()
    f.material_index = 1 if max(c_.dot(q) for q in cs) > 0.945 else 0
BALL = ob_from("football", bm, [mat("fb_w", (0.80, 0.80, 0.78), 0.4), mat("fb_b", (0.02, 0.02, 0.022), 0.4)], True); BALL.location = side(5, 0.75) + Vector((0, 0, 0.11))
bm = bmesh.new()                                          # 交通錐（70 cm）
box(bm, (-.19, -.19, 0), (.19, .19, .035), .01)
lathe(bm, [(.135, .034), (.105, .20)], 32); lathe(bm, [(.105, .20), (.075, .37)], 32, 1); lathe(bm, [(.075, .37), (.055, .48)], 32); lathe(bm, [(.055, .48), (.040, .57)], 32, 1); lathe(bm, [(.040, .57), (.022, .70)], 32)
CONE = ob_from("cone", bm, [mat("cone_o", hexc("#ff5a14"), 0.5), mat("cone_w", (.82, .82, .80), 0.4)], True); CONE.location = side(8, 0.62)


def person(loc, yaw, col):                                # 碰撞測試假人（1.75 m），站著
    bm = bmesh.new()
    def cap(a, b_, r0, r1, mi=0):
        a, b_ = Vector(a), Vector(b_); d = b_ - a; q = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        for g in (bmesh.ops.create_cone(bm, segments=20, radius1=r0, radius2=r1, depth=d.length, matrix=Matrix.Translation((a + b_) / 2) @ q)["verts"],
                  bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=r0, matrix=Matrix.Translation(a))["verts"],
                  bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=r1, matrix=Matrix.Translation(b_))["verts"]):
            for f in {f for v in g for f in v.link_faces}:
                f.material_index = mi
    for s in (-1, 1):
        cap((0, s * .10, .88), (0, s * .115, .49), .085, .062); cap((0, s * .115, .47), (-.01, s * .12, .10), .062, .045)
        box(bm, (-.07, s * .12 - .05, 0), (.19, s * .12 + .05, .09), .03, 3, 1)
        cap((0, s * .22, 1.40), (-.01, s * .27, 1.12), .055, .046); cap((-.01, s * .27, 1.10), (.05, s * .28, .86), .045, .036)
        bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=.048, matrix=Matrix.Translation((.06, s * .28, .81)))
    box(bm, (-.10, -.17, .86), (.10, .17, 1.02), .05, 3, 1)
    box(bm, (-.115, -.19, 1.03), (.115, .19, 1.47), .07, 4, 2)
    cap((0, 0, 1.45), (0, 0, 1.55), .05, .05, 1)
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=14, radius=.108, matrix=Matrix.Translation((.01, 0, 1.635)) @ Matrix.Diagonal((1.05, .92, 1.12, 1)))
    ob = ob_from("dummy", bm, [mat("dm_y", hexc("#f2c40f"), 0.45), mat("dm_k", (.02, .02, .022), 0.5), mat("dm_vest", col, 0.6)], True)
    ob.location = loc; ob.rotation_euler = (0, 0, yaw); return ob
MAN = person(side(10, 0.55) + Vector((0.1, 0, 0)), -1.9, hexc("#ff6a1a"))
MAN2 = person((PX[-1] + 4.1, -4.1, 0), 2.3, hexc("#2f8fe0"))

# ---------- 木箱＋彩球 ----------
WOOD = mat("wood", kind="wood", rough=0.7); BM_ = mat("playball", kind="objcol", rough=0.3, coat=0.25)
th = 0.028; hc = CR / 2 - 0.004
def plank(name, sx, sy, sz):
    bm = bmesh.new(); box(bm, (-sx / 2, -sy / 2, -sz / 2), (sx / 2, sy / 2, sz / 2), 0.005, 1); return ob_from(name, bm, WOOD, data=True)
SL = (2 * hc - 0.05) / 3
ME_SIDE = plank("slat", 2 * hc - 2 * th - .004, th, SL - 0.045)
ME_LID = plank("lid", 2 * hc, SL - 0.03, th)
ME_POST = plank("post", 0.05, 0.05, 2 * hc - 2 * th - .004)
ME_BOT = plank("bot", 2 * hc, 2 * hc, th)
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.118); ME_BALL = ob_from("pball", bm, BM_, True, data=True)
BC = [hexc(h) for h in ("#ff3b30", "#ffcc00", "#34c759", "#0a84ff", "#ff9500", "#ff2d95", "#f4f4f0")]
WC = [hexc(h) for h in ("#c79a62", "#b98a52", "#d2a870", "#a97c48")]
PLANKS, BALLS, GLUE = [], [], []
def crate(cx, cy, z0):
    c = Vector((cx, cy, z0 + CR / 2)); col = rg.choice(WC)
    def add(me, off, rz=0.0):
        k = rg.uniform(.85, 1.12); o = inst("pl", me, c + Vector(off), rz, tuple(x * k for x in col), C_RB); PLANKS.append(o); return o
    bot = add(ME_BOT, (0, 0, -hc + th / 2)); posts = {}
    q = hc - th - 0.026
    for sx in (-1, 1):
        for sy in (-1, 1):
            posts[sx, sy] = add(ME_POST, (sx * q, sy * q, 0)); GLUE.append((bot, posts[sx, sy]))
    for k in range(3):
        z = -hc + th + 0.01 + SL * (k + 0.5) - 0.01
        for s in (-1, 1):
            a = add(ME_SIDE, (0, s * (hc - th / 2), z)); GLUE.extend([(a, posts[-1, s]), (a, posts[1, s])])
            a = add(ME_SIDE, (s * (hc - th / 2), 0, z), math.pi / 2); GLUE.extend([(a, posts[s, -1]), (a, posts[s, 1])])
        yk = (k - 1) * SL
        a = add(ME_LID, (0, yk * 1.02, hc - th / 2)); sy = -1 if k == 0 else 1
        GLUE.extend([(a, posts[-1, sy]), (a, posts[1, sy])])
    for ix in range(3):
        for iy in range(3):
            for iz in range(3):
                o = inst("ball", ME_BALL, c + Vector(((ix - 1) * .243, (iy - 1) * .243, -hc + th + .12 + iz * .24)), 0, rg.choice(BC), C_RB); BALLS.append(o)
for ix in range(CNX):
    for iy in range(CNY):
        for iz in range(CNZ):
            crate(CX0 + CR / 2 + ix * (CR + .01), (iy - (CNY - 1) / 2) * (CR + .01), iz * CR)

# ---------- 剛體 ----------
sc.frame_start, sc.frame_end = 1, SIM_END
sc.frame_set(1)
with bpy.context.temp_override(scene=sc):
    bpy.ops.rigidbody.world_add()
rbw = sc.rigidbody_world
rbw.substeps_per_frame = P.get("substeps", 4); rbw.solver_iterations = P.get("iters", 14)
rbw.point_cache.frame_start, rbw.point_cache.frame_end = 1, SIM_END
if rbw.collection is None:
    rbw.collection = bpy.data.collections.new("RBW")
if rbw.constraints is None:
    rbw.constraints = bpy.data.collections.new("RBC")
def add_rb(objs, typ):
    with bpy.context.temp_override(selected_objects=objs, active_object=objs[0], object=objs[0]):
        bpy.ops.rigidbody.objects_add(type=typ)
add_rb(PLANKS + BALLS, "ACTIVE")
for o in PLANKS + BALLS:
    rb = o.rigid_body; ball = o.data is ME_BALL
    rb.collision_shape = "SPHERE" if ball else "BOX"
    rb.mass = 0.12 if ball else 1.2
    rb.friction = 0.5 if ball else 0.7; rb.restitution = 0.55 if ball else 0.1
    rb.linear_damping = 0.05; rb.angular_damping = 0.25 if ball else 0.15
    rb.use_margin = True; rb.collision_margin = 0.002
    rb.use_deactivation = True; rb.use_start_deactivated = True
STATIC = [GROUND]
for o in (MAN2, MAN):
    bm = bmesh.new(); box(bm, (-.15, -.3, 0), (.2, .3, 1.75)); p_ = ob_from("mancol", bm, M["proxy"]); p_.location = o.location; p_.rotation_euler = o.rotation_euler; p_.hide_render = True; STATIC.append(p_)
add_rb(STATIC + [PROXY], "PASSIVE")
for o in STATIC + [PROXY]:
    rb = o.rigid_body; rb.collision_shape = "CONVEX_HULL"; rb.friction = 0.7; rb.restitution = 0.3; rb.use_margin = True; rb.collision_margin = 0.002
PROXY.rigid_body.kinematic = True
C_J = coll("joints")
with bpy.context.temp_override(scene=sc):
    _e = bpy.data.objects.new("glue0", None); C_J.objects.link(_e)
with bpy.context.temp_override(object=_e, active_object=_e, selected_objects=[_e]):
    bpy.ops.rigidbody.constraint_add(type="FIXED")
for n_, (a, b_) in enumerate(GLUE):          # 複製第一個（一個一個呼叫 constraint_add 要 15 秒）
    e = _e if n_ == 0 else _e.copy()
    if n_:
        C_J.objects.link(e)      # 複製時已自動進 constraints 集合
    e.location = (a.location + b_.location) / 2
    c_ = e.rigid_body_constraint; c_.object1, c_.object2 = a, b_
    c_.use_breaking = True; c_.breaking_threshold = P.get("glue", 2.0); c_.disable_collisions = True

# ---------- 光 ----------
world = bpy.data.worlds.new("w"); sc.world = world
try:
    world.use_nodes = True
except Exception:
    pass
WN, WL = world.node_tree.nodes, world.node_tree.links
bg = next(n for n in WN if n.type == "BACKGROUND")
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
e[0].position, e[0].color = 0.0, (*hexc("#ffd2a0"), 1); e[1].position, e[1].color = 0.85, (*hexc("#3f8fe0"), 1)
for p_, h_ in ((0.10, "#ffdcb8"), (0.24, "#bcdcf6"), (0.5, "#74b6f0")):
    cr.color_ramp.elements.new(p_).color = (*hexc(h_), 1)
nz = WN.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 7      # 薄雲
mp = WN.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, 1, 5.0); WL.new(tc.outputs["Generated"], mp.inputs["Vector"]); WL.new(mp.outputs["Vector"], nz.inputs["Vector"])
mr = WN.new("ShaderNodeMapRange"); WL.new(nz.outputs["Fac"], mr.inputs["Value"])
for k_, v_ in (("From Min", .52), ("From Max", .78), ("To Min", 0), ("To Max", .65)):
    mr.inputs[k_].default_value = v_
mx = WN.new("ShaderNodeMix"); mx.data_type = "RGBA"; cs_ = [s for s in mx.inputs if s.type == "RGBA"]
WL.new(sp.outputs["Z"], cr.inputs["Fac"]); WL.new(mr.outputs["Result"], mx.inputs["Factor"]); WL.new(cr.outputs["Color"], cs_[0]); cs_[1].default_value = (*hexc("#fff0e2"), 1)
WL.new([s for s in mx.outputs if s.type == "RGBA"][0], bg.inputs["Color"])
bg.inputs["Strength"].default_value = P.get("world", 0.72)
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 8.5); sun.angle = math.radians(1.2); sun.color = (1.0, 0.72, 0.44)
for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 1.5), ("shadow_maximum_resolution", 0.0005)):
    try:
        setattr(sun, k_, v_)
    except Exception as ex:
        print("sun", k_, ex)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
so.rotation_euler = Vector(P.get("sun_dir", (0.62, 0.70, -0.52))).to_track_quat("-Z", "Y").to_euler()
def area(name, loc, aim, size, energy, col):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = energy; ld.color = col
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo); lo.location = loc
    lo.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
area("front_fill", (PX[-1] + 20, -12, 9), (PX[-1], 0, 2.5), 10, P.get("fill", 5200), (0.86, 0.92, 1.0))

# ---------- 揚塵（軟邊半透明球，透明度放物件顏色 alpha；可倒放） ----------
dm = bpy.data.materials.new("dust"); dm.use_nodes = True; dn, dl = dm.node_tree.nodes, dm.node_tree.links
dn.clear(); do = dn.new("ShaderNodeOutputMaterial"); dt_ = dn.new("ShaderNodeBsdfTransparent"); dd = dn.new("ShaderNodeBsdfDiffuse"); dd.inputs[0].default_value = (0.62, 0.54, 0.45, 1)
dmx = dn.new("ShaderNodeMixShader"); lw = dn.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = 0.35; doi = dn.new("ShaderNodeObjectInfo")
dnz = dn.new("ShaderNodeTexNoise"); dnz.inputs["Scale"].default_value = 1.6; dnz.inputs["Detail"].default_value = 6; dtc = dn.new("ShaderNodeTexCoord"); dva = dn.new("ShaderNodeVectorMath")
dl.new(dtc.outputs["Object"], dva.inputs[0]); dl.new(doi.outputs["Location"], dva.inputs[1]); dl.new(dva.outputs[0], dnz.inputs["Vector"])
def dmath(op, a, b_=None):
    x = dn.new("ShaderNodeMath"); x.operation = op; x.use_clamp = True; dl.new(a, x.inputs[0])
    if b_ is not None:
        (dl.new(b_, x.inputs[1]) if hasattr(b_, "links") else setattr(x.inputs[1], "default_value", b_))
    return x.outputs[0]
inv = dn.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0; dl.new(lw.outputs["Facing"], inv.inputs[1])
nr = dn.new("ShaderNodeMapRange"); dl.new(dnz.outputs["Fac"], nr.inputs["Value"]); nr.inputs["From Min"].default_value = 0.44; nr.inputs["From Max"].default_value = 0.72
dl.new(dmath("MULTIPLY", dmath("MULTIPLY", dmath("POWER", inv.outputs[0], 3.2), nr.outputs["Result"]), doi.outputs["Alpha"]), dmx.inputs[0])
dl.new(dt_.outputs[0], dmx.inputs[1]); dl.new(dd.outputs[0], dmx.inputs[2]); dl.new(dmx.outputs[0], do.inputs["Surface"])
try:
    dm.surface_render_method = "BLENDED"; dm.use_transparent_shadow = True
except Exception as ex:
    print("dust", ex)
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0); ME_D = ob_from("puff", bm, dm, True, data=True)
rd = random.Random(3)
for q in range(P.get("puffs", 46)):
    big = q >= 5; ts0 = (T_LAND - 0.05 if big else T_CRATE + rd.uniform(.05, .3)); s_ = rd.choice((-1, 1))
    x_ = PX[-1] + (rd.uniform(1.2, 7.2) if big else rd.uniform(2.6, 4.4)); y_ = s_ * W[-1] * (0.5 if big else rd.uniform(0, .6)); o = bpy.data.objects.new("puff", ME_D); C_W.objects.link(o); o.visible_shadow = False
    end = big and q % 4 == 0
    if end:
        x_, y_ = PX[-1] + 6.4, rd.uniform(-1.4, 1.4)
    dst = Vector((rd.uniform(.8, 2.6) if end else rd.uniform(-.5, .8), 0 if end else s_ * rd.uniform(.9, 2.6), rd.uniform(.05, .35)))
    for ds_, k_, al in ((0, .0, 0.0), (.06, .18, .42), (.2, .5, .32), (.5, .8, .16), (1.1, 1.0, .04)):
        f_ = 1 + (ts0 + ds_) * SIM_FPS; o.location = Vector((x_, y_, .15)) + dst * k_; o.scale = [lerp(.25, rd.uniform(1.0, 1.7), k_)] * 3; o.color = (1, 1, 1, al)
        for dp in ("location", "scale", "color"):
            o.keyframe_insert(dp, frame=f_)

# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.clip_end = 2500; cam.data.dof.use_dof = P.get("dof", True)
VC = Vector(P.get("vc", (-2.05, -2.45, 0.66))); VT = Vector(P.get("vt", (2.75, -0.30, 1.05))); LENS_A = P.get("lens_a", 32)
KMAX = P.get("kmax", 10.4)
KAP_T = [0.0] + [x for x in HIT[1:]] + [T_CRATE + 0.6]        # 第 κ 塊被撞到的時刻
def kappa(ts):
    """模擬時間 → 連續的「輪到第幾塊」（1 起）；平滑過，不會一格一格頓。"""
    ks = np.arange(1, N + 2)
    k = float(np.mean([np.interp(ts * q, KAP_T, ks) for q in np.linspace(0.86, 1.14, 15)]))
    return KMAX - math.log1p(math.exp((KMAX - k) * 2.2)) / 2.2      # 後面沒有更大的了：平滑停在 KMAX，巨塊才不會變小
def pose_a(ts):
    h = H1 * RATIO ** (kappa(ts) - 1.0); A = Vector((APEX, 0, 0))
    return A + VC * h, A + VT * h, LENS_A, h
GX = float(PX[-1])
def pose_b(k):                     # 砸箱：低角度，從側前方看巨塊壓下來
    p = Vector((GX + lerp(9.4, 9.2, k), lerp(-8.0, -7.4, k), lerp(0.45, 4.3, smooth((k - .45) / .55)))); tg = Vector((GX + lerp(2.0, 4.1, smooth((k - .62) / .38)), 0, lerp(2.75, 0.5, k)))
    return p, tg, lerp(33, 36, k), 6.0

# 時間軸：A 跟拍 → B 砸箱 → C 倒帶（輸出秒 → 模擬秒）
DA, DB, DC = P.get("da", 9.2), P.get("db", 6.3), P.get("dc", 4.0)
OUT_END = int(round((DA + DB + DC) * FPS))
TA_END, TB0 = HIT[12] + 0.35, HIT[12] - 0.15
def curve_a():
    """A 段速度：小塊慢動作、大塊接近真速（每塊在畫面上的時間差不多），整段剛好 DA 秒。"""
    n = 600; best = None
    for v1 in np.linspace(0.6, 2.5, 191):
        s, xs = 0.0, [0.0]
        for q in range(n):
            u = q / n; s += lerp(P.get("v0", 0.30), v1, u ** 0.9) * DA / n; xs.append(s)
        if best is None or abs(s - TA_END) < abs(best[0] - TA_END):
            best = (s, xs, v1)
    return best
_s, _xs, V1 = curve_a(); _xs = np.array(_xs) * TA_END / _s
SLOW = P.get("slow", 0.28)
def rate_b(ts):                    # 碰到木箱前後放慢，再回真速
    a = smooth((ts - (T_CRATE - 0.45)) / 0.4); b_ = smooth((ts - (T_CRATE + 0.55)) / 0.5)
    return lerp(lerp(1.0, SLOW, a), 1.0, b_)
_b = [TB0]
for q in range(int(DB * 600)):
    _b.append(_b[-1] + rate_b(_b[-1]) / 600)
_b = np.array(_b); TB_END = float(min(_b[-1], (SIM_END - 2) / SIM_FPS))
def omap(t):
    U = (t - 1) / FPS
    if U < DA:
        return "A", U, float(np.interp(U / DA * 600, np.arange(601), _xs))
    U -= DA
    if U < DB:
        return "B", U, float(min(TB_END, np.interp(U * 600, np.arange(len(_b)), _b)))
    U -= DB; k = min(1.0, U / (DC - 1 / FPS))
    return "C", U, TB_END * (1 - (smooth(k) * 0.55 + 0.45 * k ** 0.8 * (2 - k ** 0.8)))      # 倒帶：先快後慢，剛好停在 0
def handheld(U, a):
    return Vector((math.sin(U * 2.6) + .5 * math.sin(U * 7.9 + 2), .7 * math.sin(U * 3.1 + 1), .8 * math.sin(U * 2.2 + 4) + .4 * math.sin(U * 8.8))) * a
def set_view(t):
    nm, U, ts = omap(t)
    if nm == "A":
        p, tg, lens, h = pose_a(ts)
    elif nm == "B":
        p, tg, lens, h = pose_b(smooth(U / DB))
        ds = (ts - T_CRATE); dg = (ts - T_LAND)
        for d_, a_ in ((ds, .05), (dg, .11)):
            if 0 < d_ < 1.0:
                tg = tg + Vector((math.sin(d_ * 61), .5 * math.sin(d_ * 83 + 1), math.cos(d_ * 71))) * a_ * math.exp(-d_ / .16)
    else:
        k = U / (DC - 1 / FPS); p0, g0, l0, h0 = pose_b(1.0)
        # 倒帶運鏡：巨塊鏡位 → 沿著自相似路線縮回第 1 塊
        kk = lerp(KMAX, kappa(0), smooth(k) ** 0.9)
        h = H1 * RATIO ** (kk - 1); A = Vector((APEX, 0, 0)); p1, g1 = A + VC * h, A + VT * h
        w_ = smooth(k / 0.42); p, tg, lens = p0.lerp(p1, w_), g0.lerp(g1, w_), lerp(l0, LENS_A, w_); h = lerp(h0, h, w_)
        p = p + Vector((0.5, -4.2, 0.6)) * math.sin(math.pi * w_)      # 繞遠一點，中途骨牌不出畫
    tg = tg + handheld((t - 1) / FPS * 2 * math.pi / ((OUT_END - 1) / FPS) * 3, 0.006 * h)
    cam.location = p; cam.rotation_euler = (tg - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens
    d = (tg - p).length
    cam.data.clip_start = max(0.004, 0.06 * d)
    foc = (Vector((PX[0] + (h - H1) * KH, 0, 0.5 * h)) - p).length if nm != "B" else (Vector((CX0, 0, 1.5)) - p).length
    cam.data.dof.focus_distance = foc
    cam.data.dof.aperture_fstop = max(0.8, lens / (1000 * min(0.006, P.get("ap", 0.028) * h)))
    return nm, ts

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        r.engine = eng; break
    except TypeError:
        pass
for a_, v_ in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", 2)):
    try:
        setattr(sc.eevee, a_, v_)
    except Exception as ex:
        print("eevee", a_, ex)
r.resolution_x, r.resolution_y, r.resolution_percentage = P.get("w", 720), P.get("h", 1280), P.get("pct", 100)
try:
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - Punchy")
except TypeError:
    pass
sc.view_settings.exposure = P.get("exposure", 0.38)
print("BUILD sec", round(time.time() - t0, 1), "planks", len(PLANKS), "balls", len(BALLS), "glue", len(GLUE))

# ---------- 模擬 ----------
t1 = time.time(); p0 = [o.location.copy() for o in PLANKS + BALLS]
if P.get("sim", True):
    for f in range(1, SIM_END + 1):
        sc.frame_set(f)
moved = [(o.matrix_world.translation - q).length for o, q in zip(PLANKS + BALLS, p0)]
def outf(seg, ts):
    c_ = [t for t in range(1, OUT_END + 1) if omap(t)[0] == seg]
    return min(c_, key=lambda t: abs(omap(t)[2] - ts))
STATS.update(dominoes=N, ratio=RATIO, heights_m=[round(float(x), 4) for x in H], first_g=round(float(MASS[0]) * 1000, 2), last_t=round(float(MASS[-1]) / 1000, 2),
             energy_ratio=E_RATIO, hit_s=[None if x is None else round(x, 3) for x in HIT], crate_s=round(T_CRATE, 3), land_s=round(T_LAND, 3), chain_real_s=round(T_LAND, 2),
             balls=len(BALLS), planks=len(PLANKS), moved_over_03m=int(sum(x > .3 for x in moved)), max_moved=round(max(moved), 1), sim_sec=round(time.time() - t1, 1), out_end=OUT_END, v1=round(V1, 2),
             segs={"A": [0, DA], "B": [DA, DA + DB], "C": [DA + DB, DA + DB + DC]},
             hit_out_s=[round((outf("A", x) - 1) / FPS, 2) for x in HIT[1:12]], crate_out_s=round((outf("B", T_CRATE) - 1) / FPS, 2), land_out_s=round((outf("B", T_LAND) - 1) / FPS, 2), b_end_sim=round(TB_END, 2))
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("sim_only"):
    print("DONE"); sys.exit(0)


def goto(t):
    nm, U, ts = omap(t); sf = 1 + ts * SIM_FPS
    sc.frame_set(int(sf), subframe=sf - int(sf)); set_view(t)
    return abs(omap(min(OUT_END, t + .25))[2] - omap(max(1, t - .25))[2]) / .5 * FPS       # 目前的速度（模擬秒／輸出秒）


r.image_settings.file_format = "PNG"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if P.get("anim"):
    import _smooth
    ofps = P.get("out_fps", FPS); F0, F1 = P.get("frames", [1, OUT_END]); _smooth.blur(sc, P.get("blur", False))
    for i, t in _smooth.out_times(F0, F1, FPS, ofps):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path):
            continue
        rate = goto(t); r.motion_blur_shutter = max(0.01, min(3.0, 0.5 * rate * SIM_FPS / ofps))
        r.filepath = path; bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [1]):
        goto(fr); r.filepath = os.path.join(OUT, f"prev_{fr:04d}.png"); ts_ = time.time(); bpy.ops.render.render(write_still=True)
        print("RENDER", fr, omap(fr)[0], round(omap(fr)[2], 2), round(time.time() - ts_, 2), flush=True)
if os.environ.get("FRAMING"):     # framing_check.py 會 frame_set(輸出格)：轉成模擬格＋鏡位
    sc.frame_end = OUT_END; _busy = [False]
    def _on_frame(scene, *a):
        if not _busy[0]:
            _busy[0] = True
            try:
                goto(scene.frame_current)
            finally:
                _busy[0] = False
    bpy.app.handlers.frame_change_post.append(_on_frame)
    # 渲染時 Blender 會用「模擬格」再觸發一次換格；不擋掉的話每張都會變成同一個鏡位
    bpy.app.handlers.render_init.append(lambda *a: _busy.__setitem__(0, True))
    for h_ in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel):
        h_.append(lambda *a: _busy.__setitem__(0, False))
print("DONE")
