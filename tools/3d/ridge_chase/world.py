"""山脊世界：路徑、地形、草、樹叢、遠山、天空。單位公尺，路徑參數 s（弧長）。"""
import math, sys, os
import bpy, numpy as np
from scipy_free import gauss1
sys.path.insert(0, os.path.expanduser("~/ai-studio/tools/3d/scenes"))
import craft_peaks as PK

RNG = np.random.default_rng(7)
TEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tex")
# ---------------------------------------------------------------- 路徑
S = np.arange(-120, 270, .05)
_psi = np.interp(S, [-120, -60, -22, -8, 4, 14, 26, 38, 50, 62, 74, 86, 110, 126, 142, 158, 185, 270],
                 [16, 16, 13, 10, 4, -8, -25, -25, -6, 4, 0, -4, -3, 5, 14, 8, 11, 11])
PSI = np.radians(gauss1(_psi, 4 / .05))
X = np.cumsum(-np.sin(PSI)) * .05
Y = np.cumsum(np.cos(PSI)) * .05
i0 = np.searchsorted(S, 0.)
X -= X[i0]; Y -= Y[i0]
LIP = 90.; TAU_ = 2 * math.pi
_za = np.interp(S, [-120, -90, -60, -32, -14, 0, 12, 22, 34, 46, 58, 70, 78, 90], [-44, -28, -13, -3, 0, -1.9, -6.2, -8.2, -7.2, -3.4, -.4, 1.2, 2.4, 7.9])
_zb = np.interp(S, [90, 91.6, 100, 108, 116, 126, 138, 150, 165, 185, 200, 270], [6.6, 5.6, 5.3, 4.5, 2.5, -2.6, -12.5, -14.5, -12, -6, -2, -3])
Z = np.where(S <= LIP, gauss1(np.where(S <= LIP, _za, _za[np.searchsorted(S, LIP)] + (S - LIP) * .45), 2.2 / .05), 0)
zb = gauss1(np.where(S > LIP, _zb, 6.6), 1.5 / .05)
Z = np.where(S <= LIP, Z, zb)


def P(s):
    return np.array([np.interp(s, S, X), np.interp(s, S, Y), np.interp(s, S, Z)])


def psi(s):
    return float(np.interp(s, S, PSI))


def left(s):
    a = psi(s)
    return np.array([-math.cos(a), -math.sin(a), 0.])


# ---------------------------------------------------------------- 雜訊
def vn(x, y, f, seed, octv=5, ridged=False):
    return PK.vnoise(np.asarray(x, float) * 1., np.asarray(y, float) * 1., f, seed, octv, .5, ridged)


_n0 = vn(np.linspace(0, 900, 200), np.linspace(0, 700, 200), .05, 3)
NMID, NAMP = float(np.mean(_n0)), max(1e-6, float(np.ptp(_n0)) / 2)


def nz(x, y, f, seed, octv=5):
    """約 -1..1"""
    return np.clip((vn(x, y, f, seed, octv) - NMID) / NAMP, -1.3, 1.3)


# ---------------------------------------------------------------- 地形
_cs = slice(None, None, 8)
CX, CY, CS, CZ, CP = X[_cs], Y[_cs], S[_cs], Z[_cs], PSI[_cs]


def nearest(x, y):
    x, y = np.ravel(x), np.ravel(y)
    s, d = np.empty(len(x)), np.empty(len(x))
    for i in range(0, len(x), 20000):
        j = slice(i, i + 20000)
        D = (x[j, None] - CX) ** 2 + (y[j, None] - CY) ** 2
        k = D.argmin(1)
        t = (x[j] - CX[k]) * -np.sin(CP[k]) + (y[j] - CY[k]) * np.cos(CP[k])
        s[j] = CS[k] + np.clip(t, -.25, .25)
        d[j] = (x[j] - CX[k]) * -np.cos(CP[k]) + (y[j] - CY[k]) * -np.sin(CP[k])
        far = (k == 0) | (k == len(CX) - 1)
        d[j] = np.where(far, np.sqrt(D[np.arange(len(k)), k]) * np.sign(d[j] + 1e-9), d[j])
    return s, d


def smax(a, b, k):
    h = np.clip(.5 + .5 * (a - b) / k, 0, 1)
    return b + (a - b) * h + k * h * (1 - h)


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


MESA = P(222)
WALL = P(200)


def height(x, y, s=None, d=None):
    sh = np.shape(x)
    x, y = np.ravel(x).astype(float), np.ravel(y).astype(float)
    if s is None:
        s, d = nearest(x, y)
    s, d = np.ravel(s), np.ravel(d)
    a = np.maximum(0, np.abs(d) - .95)
    zc = np.interp(s, S, Z)
    # 起跳台只有小徑寬，兩旁圓滑帶過
    off = ss(1.2, 6, np.abs(d))
    zc = zc * (1 - off) + np.interp(s, S, gauss1(Z, 90)) * off
    # 刀背：窄頂、兩側直落；坡面有順坡的褶（像布摺），越往下越深
    ad = np.abs(d); sg = np.sign(d)
    steep = 1.22 + .20 * nz(x, y, .02, 5, 2) + .22 * ss(4, 16, ad)
    base = zc - steep * (np.sqrt(a * a + 9.) - 3.)
    fl = 1 - 2 * np.abs(nz(s + 300 * (sg > 0) + 3 * nz(x, y, .05, 15, 2), ad * .10, .075, 14, 2)); f2 = 1 - 2 * np.abs(nz(s + 500 * (sg > 0), ad * .16, .21, 16, 2))
    base += (fl * 7.5 * ss(3, 34, ad) + f2 * 2.3 * ss(2., 14, ad)) + nz(x, y, .045, 11, 4) * 3.5 * ss(8, 45, ad) + nz(x, y, .16, 12, 4) * .9 * ss(3, 14, ad) + nz(x, y, .5, 13, 3) * .13 * ss(.9, 2.5, ad)
    valley = -118 + 30 * nz(x, y, .0062, 21, 5) + 8 * nz(x, y, .022, 22, 5)
    r = np.hypot(x - 30, y - 60)
    hills = (70 * nz(x, y, .0016, 31, 5) + 62 * nz(x, y, .0042, 33, 5) + 90 * (vn(x, y, .0009, 32, 5, True) - .3)) * ss(120, 700, r) + 105 * ss(900, 4500, r)
    h = smax(base, valley + hills, 12)
    # 終點的岩頂
    m = np.hypot((x - MESA[0]) / 1.25, y - MESA[1]) + 5.5 * nz(x, y, .07, 51, 5)
    ms = MESA[2] + 7 - 9 * ss(8, 11, m) - 1.45 * np.maximum(0, m - 11); ms = np.where(ms < -110, -110, ms)
    k2 = np.maximum(ss(3, 12, ad), ss(198, 206, s))
    h = h * (1 - k2) + smax(h, ms, 3.) * k2
    # 小徑：淺 U、車轍、碎顛
    tr = 1 - ss(.55, 1.0, np.abs(d) + .16 * nz(x, y, .9, 61, 3))
    h = h - tr * (.07 - .05 * np.minimum(1, (d / .7) ** 2)) + tr * .018 * nz(x, y, 2.2, 62, 3)
    return h.reshape(sh)


def trailmask(x, y, d):
    w = .56 + .26 * nz(x, y, .55, 63, 4) + .16 * nz(x, y, 2.6, 64, 3)
    s_, _ = nearest(x, y)
    return (1 - ss(w - .16, w + .20, np.abs(d))) * (1 - ss(192, 200, s_))


# ---------------------------------------------------------------- 網格工具
def mesh(name, V, F, mat=None, col=None, smooth=True, attrs=None):
    """F：[(k 邊形陣列)…]"""
    me = bpy.data.meshes.new(name)
    V = np.asarray(V, "f")
    F = F if isinstance(F, list) else [F]
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel())
    tot = sum(f.size for f in F)
    me.loops.add(tot); me.loops.foreach_set("vertex_index", np.concatenate([f.ravel() for f in F]).astype("i"))
    st, o = [], 0
    for f in F:
        st.append(o + np.arange(len(f)) * f.shape[1]); o += f.size
    st = np.concatenate(st)
    me.polygons.add(len(st)); me.polygons.foreach_set("loop_start", st.astype("i"))
    me.polygons.foreach_set("use_smooth", np.full(len(st), smooth))
    me.update(calc_edges=True); me.validate()
    for k, v in (attrs or {}).items():
        v = np.asarray(v, "f")
        kind, key = ("FLOAT", "value") if v.ndim == 1 else ("FLOAT_VECTOR", "vector")
        me.attributes.new(k, kind, "POINT").data.foreach_set(key, v.ravel())
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    (col or bpy.context.scene.collection).objects.link(ob)
    return ob


def quads(n, m):
    i = np.arange((n - 1) * m).reshape(n - 1, m)[:, :-1].ravel()
    return np.stack([i, i + m, i + m + 1, i + 1], 1)


# ---------------------------------------------------------------- 材質（含霧、AOV 遮罩）
HAZE = dict(col=(.58, .66, .73), low=(.115, .165, .185), dens=1 / 1500., top=.93)


class K:
    """小型節點建構器"""
    def __init__(self, name, mask=0.):
        self.m = bpy.data.materials.new(name); self.m.use_nodes = True
        self.N, self.L = self.m.node_tree.nodes, self.m.node_tree.links
        self.b = next(n for n in self.N if n.type == "BSDF_PRINCIPLED")
        self.out = next(n for n in self.N if n.type == "OUTPUT_MATERIAL")
        self.b.inputs["Specular IOR Level"].default_value = .25
        a = self.N.new("ShaderNodeOutputAOV"); a.aov_name = "mask"
        a.inputs["Value"].default_value = mask

    def n(self, t, **kw):
        x = self.N.new("ShaderNode" + t)
        for k, v in kw.items(): setattr(x, k, v)
        return x

    def attr(self, a, inst=False, vec=False):
        x = self.n("Attribute"); x.attribute_name = a
        if inst: x.attribute_type = "INSTANCER"
        return x.outputs["Vector" if vec else "Fac"]

    def math(self, op, a, b=None, c=None):
        x = self.n("Math"); x.operation = op
        for i, v in enumerate((a, b, c)):
            if v is None: continue
            if isinstance(v, (int, float)): x.inputs[i].default_value = v
            else: self.L.new(v, x.inputs[i])
        return x.outputs[0]

    def noise(self, scale, detail=5, rough=.6, vec=None):
        x = self.n("TexNoise"); x.inputs["Scale"].default_value = scale
        x.inputs["Detail"].default_value = detail; x.inputs["Roughness"].default_value = rough
        self.L.new(vec or self.pos(), x.inputs["Vector"])
        return x.outputs["Fac"]

    def scale(self, v, k):
        x = self.n("VectorMath"); x.operation = "SCALE"; self.L.new(v, x.inputs[0])
        if isinstance(k, (int, float)): x.inputs["Scale"].default_value = k
        else: self.L.new(k, x.inputs["Scale"])
        return x.outputs[0]

    def tex(self, name, vec, size, blend=.28):
        """貼圖（RGB 顏色、A 高度）：兩種大小、角度交錯，看不出重複"""
        im = bpy.data.images.get(name + ".png") or bpy.data.images.load(f"{TEX}/{name}.png"); im.alpha_mode = "CHANNEL_PACKED"; r = []
        for sz, rot, off in ((size, 0., 0.), (size * 1.61, .9 if blend else 0., .37)):
            m = self.n("Mapping"); self.L.new(vec, m.inputs["Vector"]); m.inputs["Scale"].default_value = (1 / sz,) * 3; m.inputs["Rotation"].default_value = (0, 0, rot); m.inputs["Location"].default_value = (off, off * 1.7, 0)
            t = self.n("TexImage"); t.image = im; self.L.new(m.outputs[0], t.inputs["Vector"]); r.append(t)
        f = self.ramp(self.noise(.9 / size, 3, .5, vec), [(.44, (0, 0, 0)), (.56, (1, 1, 1))])
        a = self.n("Mix"); a.data_type = "FLOAT"; self.L.new(f, a.inputs[0]); self.L.new(r[0].outputs["Alpha"], a.inputs[2]); self.L.new(r[1].outputs["Alpha"], a.inputs[3])
        return self.mix(f, r[0].outputs[0], r[1].outputs[0]), a.outputs[0]

    def fmix(self, f, a, b):
        x = self.n("Mix"); x.data_type = "FLOAT"
        for i, v in enumerate((f, a, b)):
            q = x.inputs[(0, 2, 3)[i]]
            if isinstance(v, (int, float)): q.default_value = v
            else: self.L.new(v, q)
        return x.outputs[0]

    def step(self, x, a, b):
        m = self.n("MapRange"); m.interpolation_type = "SMOOTHSTEP"; self.L.new(x, m.inputs[0]); m.inputs[1].default_value, m.inputs[2].default_value = a, b; return m.outputs[0]

    def pos(self):
        return self.n("NewGeometry").outputs["Position"]

    def ramp(self, f, stops):
        x = self.n("ValToRGB"); cr = x.color_ramp
        cr.elements[0].position, cr.elements[0].color = stops[0][0], (*stops[0][1], 1)
        cr.elements[1].position, cr.elements[1].color = stops[-1][0], (*stops[-1][1], 1)
        for q, c in stops[1:-1]: cr.elements.new(q).color = (*c, 1)
        self.L.new(f, x.inputs[0]); return x.outputs[0]

    def mix(self, f, a, b, mode="MIX"):
        x = self.n("Mix"); x.data_type = "RGBA"; x.blend_type = mode
        A = [i for i in x.inputs if i.type == "RGBA"]
        if isinstance(f, (int, float)): x.inputs[0].default_value = f
        else: self.L.new(f, x.inputs[0])
        for s, c in zip(A, (a, b)):
            if isinstance(c, tuple): s.default_value = (*c, 1)
            else: self.L.new(c, s)
        return next(o for o in x.outputs if o.type == "RGBA")

    def base(self, c, rough=.8):
        if isinstance(c, tuple): self.b.inputs["Base Color"].default_value = (*c, 1)
        else: self.L.new(c, self.b.inputs["Base Color"])
        self.b.inputs["Roughness"].default_value = rough
        return self

    def bump(self, h, dist=.03, strength=.6):
        x = self.n("Bump"); x.inputs["Strength"].default_value = strength; x.inputs["Distance"].default_value = dist
        self.L.new(h, x.inputs["Height"]); self.L.new(x.outputs[0], self.b.inputs["Normal"]); return self

    def haze(self):
        fg = self.n("Emission"); mx = self.n("MixShader")
        gi = self.n("SeparateXYZ"); self.L.new(self.n("NewGeometry").outputs["Incoming"], gi.inputs[0])   # 往下看霧暗、平視霧亮
        self.L.new(self.ramp(gi.outputs[2], [(0., HAZE["col"]), (.05, HAZE["col"]), (.24, HAZE["low"]), (1., HAZE["low"])]), fg.inputs[0])
        cd = self.n("CameraData").outputs["View Distance"]
        f = self.math("MULTIPLY", self.math("SUBTRACT", 1., self.math("POWER", 2.71828, self.math("MULTIPLY", cd, -HAZE["dens"]))), HAZE["top"])
        self.L.new(f, mx.inputs[0]); self.L.new(self.b.outputs[0], mx.inputs[1]); self.L.new(fg.outputs[0], mx.inputs[2])
        self.L.new(mx.outputs[0], self.out.inputs[0]); return self.m


def ground_mat():
    """地面：土路、草皮、草坡、岩壁、遠方林地都用貼圖（顏色＋高度），照高度互相咬進去"""
    k = K("ground"); P_ = k.pos(); uv = k.attr("uv", vec=True)
    tr, rock, far, out = k.attr("trail"), k.attr("rock"), k.attr("far"), k.attr("out")
    dc, dh = k.tex("dirt", P_, 1.7); gc, gh = k.tex("grassground", P_, 2.3); sc_, sh = k.tex("slope", uv, 24.); rc, rh = k.tex("cliff", uv, 15., 0); fc, fh = k.tex("forest", P_, 260.); f2, fh2 = k.tex("forest", P_, 74.)
    # 大範圍色調：乾濕、枯綠
    tone = k.ramp(k.noise(.16, 5), [(.34, (.62, .80, .62)), (.5, (1., 1., .95)), (.66, (1.55, 1.25, .95))])
    gc = k.mix(1., gc, tone, "MULTIPLY"); sc_ = k.mix(1., sc_, tone, "MULTIPLY")
    wide = k.ramp(k.noise(.0075, 7, .62), [(.36, (.50, .62, .48)), (.50, (.95, 1., .85)), (.62, (1.75, 1.45, 1.15))])
    fc = k.mix(1., k.mix(.5, fc, f2), wide, "MULTIPLY")
    c = k.mix(out, gc, sc_); h = k.fmix(out, k.math("MULTIPLY", gh, .05), k.math("MULTIPLY", sh, .55))
    c = k.mix(far, c, fc); h = k.fmix(far, h, k.math("ADD", k.math("MULTIPLY", fh, 9.), k.math("MULTIPLY", fh2, 3.)))
    rk = k.step(k.math("ADD", rock, k.math("MULTIPLY", k.math("SUBTRACT", rh, .5), .7)), .32, .62)
    c = k.mix(rk, c, rc); h = k.fmix(rk, h, k.math("MULTIPLY", rh, .9))
    # 土路：車轍壓實偏暗、邊緣鬆沙偏亮
    big = k.ramp(k.noise(.9, 6, .6), [(.32, (.70, .66, .64)), (.52, (1., 1., 1.)), (.70, (1.35, 1.32, 1.25))])
    dc = k.mix(1., dc, big, "MULTIPLY"); edge = k.math("MULTIPLY", k.step(tr, .10, .45), k.math("SUBTRACT", 1., k.step(tr, .55, .98)))
    dc = k.mix(k.math("MULTIPLY", edge, .55), dc, k.mix(1., dc, (1.30, 1.55, 1.70), "MULTIPLY"))
    dc = k.mix(1., dc, (.60, .82, .92), "MULTIPLY")
    t2 = k.step(k.math("ADD", tr, k.math("MULTIPLY", k.math("SUBTRACT", dh, .5), .8)), .22, .48)
    c = k.mix(t2, c, dc); h = k.fmix(t2, h, k.math("MULTIPLY", dh, k.fmix(k.step(tr, .72, 1.), .030, .017)))
    k.base(c, .93); x = k.n("Bump"); x.inputs["Strength"].default_value = .9; x.inputs["Distance"].default_value = 1.; k.L.new(h, x.inputs["Height"]); k.L.new(x.outputs[0], k.b.inputs["Normal"])
    return k.haze()


def leaf_mat(name, stops, tip=1.7, up=.55, trans=.25):
    """草葉：每株亂數色、根暗尖亮、法線偏向天空（遠看才不會刺眼閃爍）"""
    k = K(name)
    r = k.n("ObjectInfo").outputs["Random"]
    c = k.ramp(k.math("ADD", k.math("MULTIPLY", r, .62), k.math("MULTIPLY", k.attr("lv"), .38)), stops)
    h = k.attr("h")
    f = k.math("ADD", .32, k.math("MULTIPLY", h, tip - .32))
    x = k.n("VectorMath"); x.operation = "SCALE"; k.L.new(c, x.inputs[0]); k.L.new(f, x.inputs["Scale"])
    k.base(x.outputs[0], .62)
    ge = k.n("NewGeometry").outputs["Normal"]
    v = k.n("VectorMath"); v.operation = "SCALE"; k.L.new(ge, v.inputs[0]); v.inputs["Scale"].default_value = 1 - up
    w = k.n("VectorMath"); w.operation = "ADD"; k.L.new(v.outputs[0], w.inputs[0]); w.inputs[1].default_value = (0, 0, up)
    q = k.n("VectorMath"); q.operation = "NORMALIZE"; k.L.new(w.outputs[0], q.inputs[0]); k.L.new(q.outputs[0], k.b.inputs["Normal"])
    k.b.inputs["Transmission Weight"].default_value = 0
    k.b.inputs["Emission Strength"].default_value = trans; k.L.new(x.outputs[0], k.b.inputs["Emission Color"])
    return k.haze()


# ---------------------------------------------------------------- 草叢、灌木的範本
def lib(name):
    c = bpy.data.collections.new(name)
    return c


def tuft(name, col, mat, n, h, w, lean, seed, rad):
    r = np.random.default_rng(seed)
    a = r.uniform(0, 2 * np.pi, n); R = rad * np.sqrt(r.uniform(0, 1, n))
    H = h * r.uniform(.45, 1.1, n); le = lean * r.uniform(.3, 1.2, n) * H; az = a + r.normal(0, .8, n)
    base = np.stack([R * np.cos(a), R * np.sin(a), np.full(n, -.03)], 1)
    out = np.stack([np.cos(az), np.sin(az), 0 * az], 1); side = np.stack([-np.sin(az), np.cos(az), 0 * az], 1)
    V, hh = [], []
    for t, ww in ((0, 1.), (.4, .85), (.75, .5)):
        c = base + out * (le * t ** 2)[:, None] + np.array([0, 0, 1.]) * (H * (t - .18 * t * t * lean))[:, None]
        for sg in (-1, 1):
            V.append(c + side * (sg * w * ww * .5)); hh.append(np.full(n, t))
    V.append(base + out * le[:, None] + np.array([0, 0, 1.]) * (H * (1 - .18 * lean))[:, None]); hh.append(np.ones(n))
    V, hh = np.concatenate(V), np.concatenate(hh)
    i = np.arange(n)
    Q = np.concatenate([np.stack([i + n * k, i + n * (k + 1), i + n * (k + 3), i + n * (k + 2)], 1) for k in (0, 2)])
    T = np.stack([i + 4 * n, i + 5 * n, i + 6 * n], 1)
    lv = r.uniform(0, 1, n) ** 1.5; return mesh(name, V, [Q, T], mat, col, True, dict(h=hh, lv=np.tile(lv, 7)))


def bush(name, col, mat, seed, leaves=1500, leaf=.102, core=.38):
    r = np.random.default_rng(seed)
    k = r.integers(5, 9)
    C = r.normal(0, .42, (k, 3)); C[:, 2] = np.abs(C[:, 2]) * .9 + .25; R = r.uniform(.38, .62, k)
    j = r.integers(0, k, leaves); n = r.normal(size=(leaves, 3)); n[:, 2] = np.abs(n[:, 2]) * 1.1 - .2
    n /= np.linalg.norm(n, axis=1)[:, None]
    p = C[j] + n * (R[j] * np.where(np.arange(leaves) % 3 == 0, r.uniform(.42, .75, leaves), r.uniform(.75, 1.16, leaves)))[:, None]
    t = np.cross(n, r.normal(size=(leaves, 3))); t /= np.linalg.norm(t, axis=1)[:, None]; b = np.cross(n, t)
    b = b * .8 + n * r.uniform(-.5, .5, leaves)[:, None]
    L = leaf * r.uniform(.6, 1.3, leaves)[:, None]
    cup = n * L * .16; V = np.concatenate([p - t * L * .34 + cup, p - b * L * .62, p + t * L * .34 + cup, p + b * L * .62])
    i = np.arange(leaves); Q = np.stack([i, i + leaves, i + 2 * leaves, i + 3 * leaves], 1)
    h = np.clip(p[:, 2] / 1.3, 0, 1) * .75 + r.uniform(0, .25, leaves); H = np.tile(h, 4); lv = np.tile(r.uniform(0, 1, leaves), 4)
    # 內芯：暗色球，擋住透光的洞
    th, ph = np.meshgrid(np.linspace(0, np.pi, 6), np.linspace(0, 2 * np.pi, 9)[:-1], indexing="ij")
    sp = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1).reshape(-1, 3)
    F2 = []
    vs, hs, o = [V], [H], len(V)
    for c, q in zip(C, R):
        vs.append(c + sp * q * core); hs.append(np.zeros(len(sp)))
        a = np.arange(5 * 8).reshape(5, 8)
        F2.append(np.stack([a, a + 8, np.roll(a, -1, 1) + 8, np.roll(a, -1, 1)], -1).reshape(-1, 4) + o); o += len(sp)
    return mesh(name, np.concatenate(vs), [Q] + F2, mat, col, True, dict(h=np.concatenate(hs), lv=np.concatenate([lv, np.zeros(sum(map(len, hs[1:])))])))


def rock(name, col, mat, seed):
    r = np.random.default_rng(seed)
    import bmesh
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=3, radius=.5); v = np.array([q.co[:] for q in bm.verts])
    for _ in range(11):                                   # 切出平面，再加粗細起伏
        n = r.normal(size=3); n /= np.linalg.norm(n); q = r.uniform(.30, .43); d = v @ n; v = v - np.maximum(0, d - q)[:, None] * n
    import _craft as C
    u = v / np.linalg.norm(v, axis=1)[:, None]; v = v + u * ((C.vnoise(v, 3.2, 3, .5, seed) - .5) * .11 + (C.vnoise(v, 11, 2, .5, seed) - .5) * .035)[:, None]; v = v * (1, r.uniform(.65, .95), r.uniform(.5, .75))
    for q, c in zip(bm.verts, v): q.co = c
    me = bpy.data.meshes.new(name); bm.to_mesh(me); me.materials.append(mat); me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.set_sharp_from_angle(angle=.62)
    o = bpy.data.objects.new(name, me); col.objects.link(o); return o


def conifer(name, col, mat, seed, tiers=13, per=8):
    """針葉樹：一層層下垂的枝，每枝三片折面加鋸齒側枝；高約 3 單位"""
    r = np.random.default_rng(seed); V, F, h = [], [], []; H = r.uniform(2.6, 3.4); o = 0
    for i in range(tiers):
        u = i / tiers; z0 = H * (.14 + .84 * u); L = (1 - u) ** .85 * r.uniform(.72, .86) + .05
        for j in range(per if u < .7 else per - 2):
            a = j * TAU_ / per + i * 1.1 + r.normal(0, .16); l = L * r.uniform(.68, 1.15); d = np.array([np.cos(a), np.sin(a), 0]); s_ = np.array([-np.sin(a), np.cos(a), 0]); dr = r.uniform(.28, .52)
            for t0, t1, w, sg in ((0, 1., .10, 0), (.25, .85, .09, 1), (.25, .85, .09, -1), (.5, .95, .07, 1), (.5, .95, .07, -1)):
                p0 = d * l * t0; p1 = p0 + (d * .62 + s_ * sg * .62) * l * (t1 - t0) * (1 if sg else 1.6); q = (p1 - p0); e = np.cross(q / np.linalg.norm(q), [0, 0, 1.]); z = lambda p, k: np.array([0, 0, z0 - dr * np.hypot(p[0], p[1]) ** 1.25 / max(l, .1) ** .25 + k])
                m = p0 * .45 + p1 * .55; V += [p0 + z(p0, .02), m - e * w * l + z(m, -.03), p1 + z(p1, -.01), m + e * w * l + z(m, -.03)]; F.append([o, o + 1, o + 2, o + 3]); o += 4; h += [.05 + .3 * u, .35 + .4 * u, .8, .35 + .4 * u]
    k = 6; a = np.arange(k) * TAU_ / k
    for z, R in ((-.4, .06), (H * .97, .012)): V += [np.array([R * np.cos(q), R * np.sin(q), z]) for q in a]; h += [0.] * k
    F += [[o + i, o + (i + 1) % k, o + k + (i + 1) % k, o + k + i] for i in range(k)]
    lv = np.repeat(r.uniform(0, 1, len(V) // 4 + 1), 4)[:len(V)]; return mesh(name, np.array(V), np.array(F), mat, col, True, dict(h=np.array(h), lv=lv))


def fern(name, col, mat, seed):
    """蕨類、羽狀葉：拱起的葉軸，兩側小葉由大變小"""
    r = np.random.default_rng(seed); V, F, h, lv = [], [], [], []; o = 0
    for i in range(int(r.integers(7, 11))):
        a = i * 2.4 + r.normal(0, .2); L = r.uniform(.38, .62); d = np.array([np.cos(a), np.sin(a), 0]); s_ = np.array([-np.sin(a), np.cos(a), 0]); q = r.uniform(0, 1)
        P_ = lambda t: d * L * t * .85 + np.array([0, 0, L * (1.25 * t - 1.05 * t * t)])
        for t in np.linspace(.18, 1, 15):
            w = L * .30 * np.sin(np.pi * min(1, .22 + .78 * (1 - t) ** .8)) + .012
            for sg in (-1, 1):
                c = P_(t); tip = c + s_ * sg * w + d * w * .45 - (0, 0, w * .25); m = c * .5 + tip * .5; b = d * w * .16
                V += [c, m - b, tip, m + b + (0, 0, w * .05)]; F.append([o, o + 1, o + 2, o + 3]); o += 4; h += [.35, .6, .85, .6]; lv += [q] * 4
    return mesh(name, np.array(V), np.array(F), mat, col, True, dict(h=np.array(h), lv=np.array(lv)))


def flower(name, col, white, seed):
    """小雛菊：花瓣、黃花心、細莖"""
    r = np.random.default_rng(seed); V, Q, T, k = [], [], [], []
    for q in range(3):
        c = np.array([*r.normal(0, .08, 2), r.uniform(.20, .34)]); m = 11; tl = r.normal(0, .35, 2); up = np.array([*tl, 1.]); up /= np.linalg.norm(up); e = np.cross(up, [0, 1., 0]); e /= np.linalg.norm(e); f = np.cross(up, e); R = r.uniform(.017, .023)
        for i in range(m):
            a = i * 6.283 / m + r.normal(0, .06); d, w = e * np.cos(a) + f * np.sin(a), -e * np.sin(a) + f * np.cos(a); o = sum(map(len, V)); V.append(np.stack([c + d * .004 - w * .0015, c + d * R * .7 - w * .0045 + up * .001, c + d * R - up * .002, c + d * R * .7 + w * .0045 + up * .001])); Q.append(np.arange(4)[None] + o); k.append(np.zeros(4))
        a = np.arange(8) * 6.283 / 8; o = sum(map(len, V)); V.append(np.concatenate([c + .0058 * (np.cos(a)[:, None] * e + np.sin(a)[:, None] * f) + up * .0012, [c + up * .004]])); T.append(np.stack([np.arange(8), (np.arange(8) + 1) % 8, np.full(8, 8)], 1) + o); k.append(np.full(9, .5))
        o = sum(map(len, V)); g = np.array([*(c[:2] * .5), -.02]); V.append(np.stack([g - (.0012, 0, 0), g + (.0012, 0, 0), c + (.001, 0, -.001), c - (.001, 0, .001)])); Q.append(np.arange(4)[None] + o); k.append(np.ones(4))
    return mesh(name, np.concatenate(V), [np.concatenate(Q), np.concatenate(T)], white, col, True, dict(k=np.concatenate(k)))


def weed(name, col, mat, seed):
    """路邊貼地的闊葉小草：一圈葉子，中間有折線"""
    r = np.random.default_rng(seed); n = int(r.integers(9, 16)); V, F, h = [], [], []
    for i in range(n):
        a = i * 2.4 + r.normal(0, .2); L = r.uniform(.05, .13); w = L * r.uniform(.09, .15); el = r.uniform(.15, .9); d = np.array([np.cos(a), np.sin(a), 0]); s_ = np.array([-np.sin(a), np.cos(a), 0]); o = len(V) * 9; q = []
        for t, ww in ((.05, .25), (.5, 1.), (1., .08)):
            c = d * L * t * math.cos(el * .7) + np.array([0, 0, 1.]) * (L * (math.sin(el) * t - .55 * t * t)) + (0, 0, .008)
            q += [c - s_ * w * ww + (0, 0, w * .35 * ww), c, c + s_ * w * ww + (0, 0, w * .35 * ww)]
        V.append(np.array(q)); h.append(np.array([.25] * 3 + [.6, .45, .6] + [.9] * 3)); F.append(np.array([[0, 3, 4, 1], [1, 4, 5, 2], [3, 6, 7, 4], [4, 7, 8, 5]]) + o)
    return mesh(name, np.concatenate(V), np.concatenate(F), mat, col, True, dict(h=np.concatenate(h), lv=np.repeat(r.uniform(0, 1, n), 9)))


# ---------------------------------------------------------------- 撒點（幾何節點，一塊一塊，鏡頭過了就關掉）
def scatter(name, pts, scale, coll, tilt=None, zs=None):
    n = len(pts)
    if n == 0: return None
    kinds = len(coll.objects)
    r = np.random.default_rng(abs(hash(name)) % 9999 if False else n)
    rot = np.stack([r.normal(0, .10, n), r.normal(0, .10, n), r.uniform(0, 6.283, n)], 1) if tilt is None else tilt
    sc = np.stack([scale, scale, scale * (r.uniform(.75, 1.2, n) if zs is None else zs)], 1)
    me = bpy.data.meshes.new(name); me.vertices.add(n); me.vertices.foreach_set("co", np.asarray(pts, "f").ravel())
    for k, v in (("rot", rot), ("sc", sc)): me.attributes.new(k, "FLOAT_VECTOR", "POINT").data.foreach_set("vector", v.astype("f").ravel())
    me.attributes.new("kind", "INT", "POINT").data.foreach_set("value", r.integers(0, kinds, n).astype("i"))
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("G", in_out="INPUT", socket_type="NodeSocketGeometry"); ng.interface.new_socket("G", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    a, b = N.new("NodeGroupInput"), N.new("NodeGroupOutput"); iop = N.new("GeometryNodeInstanceOnPoints"); ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = coll; ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    m2p = N.new("GeometryNodeMeshToPoints")
    L.new(a.outputs[0], m2p.inputs["Mesh"]); L.new(m2p.outputs[0], iop.inputs["Points"]); L.new(ci.outputs[0], iop.inputs["Instance"]); iop.inputs["Pick Instance"].default_value = True

    def at(nm, ty):
        x = N.new("GeometryNodeInputNamedAttribute"); x.data_type = ty; x.inputs[0].default_value = nm
        return next(q for q in x.outputs if q.enabled and q.name == "Attribute")
    L.new(at("kind", "INT"), iop.inputs["Instance Index"]); L.new(at("sc", "FLOAT_VECTOR"), iop.inputs["Scale"])
    e = N.new("FunctionNodeEulerToRotation"); L.new(at("rot", "FLOAT_VECTOR"), e.inputs[0]); L.new(e.outputs[0], iop.inputs["Rotation"])
    L.new(iop.outputs[0], b.inputs[0])
    md = o.modifiers.new("gn", "NODES"); md.node_group = ng
    return o


CHUNKS = []  # (物件, s0, s1)


def build(draft=False):
    G = ground_mat()
    # 近地形帶：沿路徑
    sv = np.arange(-100, 246, .16 if not draft else .4)
    dv = np.concatenate([np.linspace(0, 1.4, 19), 1.4 + np.cumsum(np.geomspace(.09, 1.3, 46))]); dv = np.concatenate([-dv[:0:-1], dv])
    psv, xs, ys = np.interp(sv, S, PSI), np.interp(sv, S, X), np.interp(sv, S, Y)
    Dm, Sm = np.meshgrid(dv, sv)
    x = xs[:, None] - np.cos(psv)[:, None] * dv; y = ys[:, None] - np.sin(psv)[:, None] * dv
    x, y = x.astype(float), y.astype(float)
    s2, d2 = nearest(x, y)
    z = height(x, y, s2, d2)
    edge = ss(17, dv.max(), np.abs(Dm)) * 0
    gx = np.gradient(z, axis=1) / np.maximum(1e-3, np.gradient(np.broadcast_to(dv, z.shape), axis=1)); gy = np.gradient(z, sv, axis=0)
    sl = np.hypot(gx, gy)
    tr = trailmask(x.ravel(), y.ravel(), d2)
    rk = ss(1.60, 2.3, sl.ravel() + .35 * nz(x.ravel(), y.ravel(), .3, 71, 4)) * ss(3, 7, np.abs(d2))
    arc = np.zeros_like(z); ds = np.hypot(np.diff(np.broadcast_to(dv, z.shape), axis=1), np.diff(z, axis=1)); arc[:, 1:] = np.cumsum(ds, 1); arc -= arc[:, [len(dv) // 2]]
    cl_ = ss(5, 10, d2) * ss(8, 20, s2) * (1 - ss(66, 78, s2)); rk = np.maximum(rk, cl_ * ss(-.35, .25, nz(x.ravel(), y.ravel(), .06, 73, 4) + .5 * ss(8, 20, d2)))
    UV = np.stack([s2, arc.ravel(), 0 * s2], 1); GO = mesh("strip", np.stack([x, y, z - edge], -1).reshape(-1, 3), quads(*z.shape), G, None, True, dict(trail=tr, rock=rk, far=0 * tr, uv=UV, out=ss(3.2, 8, np.abs(d2)))); GO.color = (.16, .52, .55, 0)
    half = dv.max()
    # 中、遠景
    for nm, c, w, st, hole in (("far", (25, 85), 6500, 21, 400), ("mid", (25, 85), 420, 2.4 if not draft else 5, None)):
        gx_ = np.arange(c[0] - w, c[0] + w + .1, st); gy_ = np.arange(c[1] - w, c[1] + w + .1, st)
        xx, yy = np.meshgrid(gx_, gy_, indexing="ij"); s3, d3 = nearest(xx, yy); zz = height(xx, yy, s3, d3)
        if nm == "far": FAR = (gx_, gy_, zz.copy())
        else:                                                # 中景外緣貼合遠景，才不會有接縫黑線
            fx, fy, fz = FAR; i, j = np.clip(((xx - fx[0]) / 21).astype(int), 0, len(fx) - 2), np.clip(((yy - fy[0]) / 21).astype(int), 0, len(fy) - 2); u, v = (xx - fx[i]) / 21, (yy - fy[j]) / 21
            zf = (fz[i, j] * (1 - u) + fz[i + 1, j] * u) * (1 - v) + (fz[i, j + 1] * (1 - u) + fz[i + 1, j + 1] * u) * v; e = ss(w - 75, w - 45, np.maximum(np.abs(xx - c[0]), np.abs(yy - c[1]))); zz = zz * (1 - e) + (zf + .6) * e
        a, b = np.gradient(zz, st); sl = np.hypot(a, b)
        inside = (np.abs(d3) < half - 3.5) & (s3 > -98) & (s3 < 243)
        z4 = zz - np.where(inside.reshape(zz.shape), 5., .0) - (.35 if nm == "mid" else 0)
        if hole: z4 -= 60 * (np.maximum(np.abs(xx - c[0]), np.abs(yy - c[1])) < hole - 30)
        rk = ss(1.75, 2.5, sl.ravel() + .3 * nz(xx.ravel(), yy.ravel(), .12, 72, 4)) * (1 - ss(300, 900, np.hypot(xx - 25, yy - 85).ravel()))
        rk = rk * (1 - .75 * ss(30, 70, np.abs(d3))); GO2 = mesh(nm, np.stack([xx, yy, z4], -1).reshape(-1, 3), quads(*zz.shape), G, None, True, dict(trail=0 * rk, rock=rk, far=ss(24, 60, np.abs(d3)), out=1 + 0 * rk, uv=np.stack([(xx.ravel() + yy.ravel()) * .7, z4.ravel(), 0 * rk], 1))); GO2.color = (.16, .52, .55, 0)
    # 範本
    green = [(0., (.040, .070, .012)), (.40, (.085, .110, .020)), (.75, (.19, .165, .038)), (1., (.36, .27, .10))]
    gm = leaf_mat("grass", green, 1.75, .6, .12)
    bm_ = leaf_mat("bushleaf", [(0., (.034, .075, .012)), (.6, (.070, .120, .020)), (1., (.16, .180, .036))], 2.0, .35, .08)
    wm = K("petal"); wm.base(wm.ramp(wm.attr("k"), [(0., (.60, .60, .55)), (.25, (.60, .60, .55)), (.30, (.80, .42, .03)), (.7, (.80, .42, .03)), (.75, (.06, .10, .02))]), .6); wm = wm.haze()
    km = K("stone"); oc = km.n("TexCoord").outputs["Object"]; ri = km.n("ObjectInfo").outputs["Random"]; sv_ = km.n("VectorMath"); sv_.operation = "ADD"; km.L.new(oc, sv_.inputs[0]); km.L.new(km.scale(km.n("CombineXYZ").outputs[0], 1.), sv_.inputs[1])
    nn = km.noise(6., 8, .66, oc); base_ = km.mix(ri, (.13, .115, .100), (.30, .235, .180)); cc = km.mix(1., base_, km.ramp(nn, [(.32, (.45, .44, .42)), (.55, (1., 1., 1.)), (.72, (1.6, 1.55, 1.45))]), "MULTIPLY")
    nz_ = km.n("SeparateXYZ"); km.L.new(km.n("NewGeometry").outputs["Normal"], nz_.inputs[0]); cc = km.mix(km.math("MULTIPLY", km.step(nz_.outputs[2], .35, .95), .40), cc, (.24, .175, .120))
    km.base(cc, .9); km.bump(nn, .03, .7); km = km.haze()
    cg, cb, cr_, cf, ct, cw = map(lib, ("L_grass", "L_bush", "L_rock", "L_flower", "L_tuft", "L_weed"))
    for i in range(5): weed(f"w{i}", cw, gm, 30 + i)
    for i in range(6): tuft(f"g{i}", cg, gm, 44, .25, .0068, .75, i, .17)
    for i in range(3): tuft(f"t{i}", ct, gm, 46, .62, .014, 1.0, 40 + i, .09)
    for i in range(6): bush(f"b{i}", cb, bm_, 90 + i)
    cl = lib("L_far")
    for i in range(4): bush(f"l{i}", cl, bm_, 190 + i, 340, .21, .50)
    fm = leaf_mat("fernleaf", [(0., (.045, .10, .014)), (.6, (.085, .150, .022)), (1., (.20, .22, .045))], 1.6, .45, .10)
    nm_ = leaf_mat("needle", [(0., (.022, .046, .016)), (.45, (.042, .078, .024)), (.75, (.075, .105, .030)), (.92, (.13, .135, .038)), (1., (.19, .145, .045))], 1.9, .62, .10)
    next(n for n in nm_.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Specular IOR Level"].default_value = 0.
    ce, cn, cm = lib("L_fern"), lib("L_pine"), lib("L_mix")
    for i in range(4): fern(f"e{i}", ce, fm, 300 + i)
    for i in range(5): conifer(f"n{i}", cn, nm_, 320 + i, 17, 9)
    for i in range(6): conifer(f"m{i}", cm, nm_, 340 + i, 10, 7)
    for i in range(3): bush(f"mb{i}", cm, bm_, 360 + i, 340, .21, .50)
    for i in range(5): rock(f"r{i}", cr_, km, 60 + i)
    for i in range(3): flower(f"f{i}", cf, wm, i)
    r = np.random.default_rng(3); q = .35 if draft else 1.

    def ring(s0, s1, a, b, dens):
        n = int(dens * (s1 - s0) * (b - a) * 2 * q); s = r.uniform(s0, s1, n); d = r.uniform(a, b, n) * r.choice([-1, 1], n)
        p = np.interp(s, S, PSI); x = np.interp(s, S, X) - np.cos(p) * d; y = np.interp(s, S, Y) - np.sin(p) * d
        s2, d2 = nearest(x, y)
        return x, y, s2, d2

    def add(nm, x, y, s, d, sc, coll, s0, sink=0., zs=None, slope=9.):
        z = height(x, y, s, d); o = scatter(nm, np.stack([x, y, z - sink * sc], 1), sc, coll, zs=zs)
        if o: CHUNKS.append((o, s0, s0 + 16))
    for s0 in range(-96, 236, 16):
        x, y, s, d = ring(s0, s0 + 16, .5, 5.5, 34); m = trailmask(x, y, d) < r.uniform(.05, .55, len(x)); m &= nz(x, y, .8, 81, 3) > -.75
        x, y, s, d = x[m], y[m], s[m], d[m]
        add(f"grassA{s0}", x, y, s, d, (.55 + .55 * ss(.7, 2.4, np.abs(d))) * r.uniform(.7, 1.25, len(x)), cg, s0)
        x, y, s, d = ring(s0, s0 + 16, 5.5, 19, 9); m = nz(x, y, .22, 82, 3) > -.55; x, y, s, d = x[m], y[m], s[m], d[m]
        add(f"grassB{s0}", x, y, s, d, r.uniform(1.2, 2.1, len(x)), cg, s0)
        x, y, s, d = ring(s0, s0 + 16, 1.0, 12, 1.25); add(f"tuft{s0}", x, y, s, d, r.uniform(.6, 1.25, len(x)), ct, s0)
        x, y, s, d = ring(s0, s0 + 16, 2.8, 8., 1.8); m = nz(x, y, .5, 83, 3) > .25; x, y, s, d = x[m], y[m], s[m], d[m]
        add(f"flower{s0}", x, y, s, d, r.uniform(.9, 1.4, len(x)), cf, s0)
        x, y, s, d = ring(s0, s0 + 16, .05, 2.2, 6.5); sc = .022 + .15 * r.power(.30, len(x)) * ss(.45, 1.1, np.abs(d)); add(f"rock{s0}", x, y, s, d, sc, cr_, s0, .12)
        x, y, s, d = ring(s0, s0 + 16, .0, 1.15, 95); m = r.uniform(0, 1, len(x)) < .10 + .80 * ss(.34, .75, np.abs(d)); m &= nz(x, y, 1.1, 91, 3) > -.35; x, y, s, d = x[m], y[m], s[m], d[m]
        add(f"rockgrit{s0}", x, y, s, d, .007 + .026 * r.power(.45, len(x)), cr_, s0, .10)
        x, y, s, d = ring(s0, s0 + 16, .42, 2.6, 7.); m = nz(x, y, .7, 92, 3) > -.15; x, y, s, d = x[m], y[m], s[m], d[m]
        add(f"flowerweed{s0}", x, y, s, d, r.uniform(.40, .95, len(x)), cw, s0)
        x, y, s, d = ring(s0, s0 + 16, 1.5, 15, .75); m = nz(x, y, .28, 95, 3) > .05; x, y, s, d = x[m], y[m], s[m], d[m]
        add(f"tuftfern{s0}", x, y, s, d, r.uniform(.6, 1.35, len(x)), ce, s0)
        x, y, s, d = ring(s0, s0 + 16, .55, 3.2, .42); add(f"rockslab{s0}", x, y, s, d, r.uniform(.14, .42, len(x)), cr_, s0, .22)
        x, y, s, d = ring(s0, s0 + 16, 9, 30, .055); add(f"pine{s0}", x, y, s, d, r.uniform(.8, 1.9, len(x)), cn, s0, .02)
        x, y, s, d = ring(s0, s0 + 16, 7, 24, .55); m = (nz(x, y, .07, 84, 4) > .28 - .035 * np.abs(d)); x, y, s, d = x[m], y[m], s[m], d[m]
        add(f"bushA{s0}", x, y, s, d, r.uniform(.45, 1.35, len(x)), cb, s0, .1)
    # 山坡、主峰、谷地的樹叢（常駐）
    n = int(190000 * q); R = 26 + 900 * r.uniform(0, 1, n) ** 1.7; th = r.uniform(0, 6.283, n); s = r.uniform(-60, 240, n)
    d = R * r.choice([-1, 1], n); p = np.interp(s, S, PSI); x = np.interp(s, S, X) - np.cos(p) * d; y = np.interp(s, S, Y) - np.sin(p) * d
    m = nz(x, y, .022, 85, 5) + .5 * nz(x, y, .09, 88, 3) > -.42; x, y = x[m], y[m]; s, d = nearest(x, y); m = np.abs(d) > 22; x, y, s, d = x[m], y[m], s[m], d[m]
    sz = r.uniform(1.6, 4.6, len(x)) * (1 + np.abs(d) / 190); pt = np.stack([x, y, height(x, y, s, d) - .3], 1); nr = np.abs(d) < 60
    ct_ = lib("L_tiny")
    for i in range(6): conifer(f"y{i}", ct_, nm_, 380 + i, 6, 5)
    n = int(230000 * q); R = 160 + 2100 * r.uniform(0, 1, n) ** 1.35; th = r.uniform(0, 6.283, n); x, y = 30 + R * np.cos(th), 60 + R * np.sin(th); m = nz(x, y, .006, 97, 4) + .7 * nz(x, y, .022, 98, 3) > -.02; x, y = x[m], y[m]; s, d = nearest(x, y); h_ = height(x, y, s, d); m = (np.abs(d) > 120) & (h_ < -62 + 26 * r.normal(size=len(x))) & (np.hypot(x - 30, y - 60) < 1500); x, y, s, d, h_ = x[m], y[m], s[m], d[m], h_[m]
    scatter("woodsFar", np.stack([x, y, h_ - .4], 1), (2.2 + 4.6 * r.uniform(0, 1, len(x)) ** 1.6) * (1 + np.hypot(x - 30, y - 60) / 1500), ct_); print("遠林", len(x))
    scatter("woods", pt[~nr], sz[~nr] * 1.15, cm); scatter("woodsN", pt[nr], sz[nr] * .62, cb)
    # 山脊兩側的樹：右坡成片、左坡一叢一叢
    n = int(52000 * q); s = r.uniform(-60, 215, n); d = (5.5 + 60 * r.uniform(0, 1, n) ** 1.25) * r.choice([-1, 1], n, p=[.6, .4])
    p = np.interp(s, S, PSI); x = np.interp(s, S, X) - np.cos(p) * d; y = np.interp(s, S, Y) - np.sin(p) * d; s, d = nearest(x, y)
    m = (np.abs(d) > 5.5) & (nz(x, y, .085, 86, 4) > .22 - .62 * ss(6, 26, np.abs(d)) - .10 * (d < 0) + 1.1 * (d > 0) * ss(10, 20, s) * (1 - ss(62, 74, s)) * ss(5, 8, d)); x, y, s, d = x[m], y[m], s[m], d[m]
    pt = np.stack([x, y, height(x, y, s, d) - .2], 1); sz = r.uniform(.5, 1.25, len(x)) * (1 + .9 * ss(8, 40, np.abs(d))); nr = np.abs(d) < 20
    scatter("ridgeN", pt[nr], sz[nr], cb); scatter("ridgeF", pt[~nr], sz[~nr] * 1.15, cl)
    n = int(9000 * q); a, R = r.uniform(0, 6.283, n), r.uniform(12, 60, n); x, y = MESA[0] + R * np.cos(a) * 1.25, MESA[1] + R * np.sin(a)
    s, d = nearest(x, y); m = (np.abs(d) > 9) & (nz(x, y, .1, 87, 4) > -.05); x, y, s, d = x[m], y[m], s[m], d[m]
    scatter("mesawoods", np.stack([x, y, height(x, y, s, d) - .15], 1), r.uniform(.6, 1.7, len(x)), cb)


SUN = np.array([math.sin(math.radians(27)) * math.cos(math.radians(19)), math.cos(math.radians(27)) * math.cos(math.radians(19)), math.sin(math.radians(19))])


def light():
    PK.sunlamp(SUN, (1., .89, .70), 7.0, .012)
    w = bpy.data.worlds.new("sky"); bpy.context.scene.world = w; w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in N if n.type == "BACKGROUND")
    tc = N.new("ShaderNodeTexCoord").outputs["Generated"]; sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc, sp.inputs[0])
    rp = N.new("ShaderNodeValToRGB"); L.new(sp.outputs[2], rp.inputs[0]); cr = rp.color_ramp
    st = [(0., (.62, .69, .74)), (.06, (.72, .78, .82)), (.20, (.52, .65, .80)), (.6, (.26, .42, .66))]
    cr.elements[0].position, cr.elements[0].color = st[0][0], (*st[0][1], 1); cr.elements[1].position, cr.elements[1].color = st[-1][0], (*st[-1][1], 1)
    for q, c in st[1:-1]: cr.elements.new(q).color = (*c, 1)
    dt = N.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; L.new(tc, dt.inputs[0]); dt.inputs[1].default_value = SUN
    prev = rp.outputs[0]
    for pw, amp, col in ((14, .55, (1, .93, .82)), (120, 1.3, (1, .95, .85)), (900, 7., (1, .96, .88))):
        c = N.new("ShaderNodeMath"); c.operation = "MAXIMUM"; L.new(dt.outputs["Value"], c.inputs[0]); c.inputs[1].default_value = 0
        p = N.new("ShaderNodeMath"); p.operation = "POWER"; L.new(c.outputs[0], p.inputs[0]); p.inputs[1].default_value = pw
        v = N.new("ShaderNodeVectorMath"); v.operation = "SCALE"; v.inputs[0].default_value = [amp * q for q in col]; L.new(p.outputs[0], v.inputs["Scale"])
        a = N.new("ShaderNodeVectorMath"); a.operation = "ADD"; L.new(prev, a.inputs[0]); L.new(v.outputs[0], a.inputs[1]); prev = a.outputs[0]
    L.new(prev, bg.inputs[0]); lp = N.new("ShaderNodeLightPath"); mm = N.new("ShaderNodeMapRange"); L.new(lp.outputs["Is Camera Ray"], mm.inputs[0]); mm.inputs[3].default_value = .40; mm.inputs[4].default_value = .85; L.new(mm.outputs[0], bg.inputs[1])
