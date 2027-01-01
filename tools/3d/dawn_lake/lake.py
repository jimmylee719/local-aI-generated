"""晨湖主程式：blender -b -P lake.py -- f=0,30,60 dir=out/s w=540 spp=24 [L=6]
一層一層：0 色塊 1 材質 2 反射 3 水波 4 晨霧 5 逆光 6 鏡頭"""
import bpy, sys, os, math, time
import numpy as np
from mathutils import Vector, Matrix
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import nature as N, drone as D, film
A = dict(x.split("=", 1) for x in sys.argv[sys.argv.index("--") + 1:])
W_ = int(A.get("w", 540)); SPP = int(A.get("spp", 24)); OUT = os.path.join(H, A.get("dir", "out/s")); os.makedirs(OUT, exist_ok=True)
def frames(s):
    o = []
    for p in s.split(","): a = p.split("-"); o += range(int(a[0]), int(a[-1]) + 1, int(A.get("step", 1)))
    return o
FR = frames(A["f"]); LVS = [int(q) for q in A["L"].split(",")] if "L" in A else [None]
T0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene

# ------------------------------------------------------------ 節點小工具
CUR = [None]
class K:
    def __init__(s, tree): CUR[0] = s; s.t = tree; s.N = tree.nodes; s.x = 0
    def n(s, typ, *ins, out=0, **kw):
        o = s.N.new(typ)
        for k, v in kw.items(): setattr(o, k, v)
        for i, v in enumerate(ins):
            if v is None: continue
            if hasattr(v, "is_output"): s.t.links.new(v, o.inputs[i])
            else: o.inputs[i].default_value = v
        return o.outputs[out] if out is not None else o
    def m(s, op, a, b=None, c=None, clamp=False): return s.n("ShaderNodeMath", a, b, c, operation=op, use_clamp=clamp)
    def v(s, op, a, b=None, out=0): return s.n("ShaderNodeVectorMath", a, b, operation=op, out=out)
    def sc(s, a, f): o = s.n("ShaderNodeVectorMath", a, out=None, operation="SCALE"); (s.t.links.new(f, o.inputs[3]) if hasattr(f, "is_output") else setattr(o.inputs[3], "default_value", f)); return o.outputs[0]
    def mix(s, f, a, b):
        o = s.N.new("ShaderNodeMix"); o.data_type = "RGBA"
        for i, v in ((0, f), (6, a), (7, b)):
            if hasattr(v, "is_output"): s.t.links.new(v, o.inputs[i])
            else: o.inputs[i].default_value = v if i == 0 or len(v) == 4 else (*v, 1)
        return o.outputs[2]
    def rng(s, x, a, b, c=0., d=1., smooth=False): return s.n("ShaderNodeMapRange", x, a, b, c, d, interpolation_type="SMOOTHSTEP" if smooth else "LINEAR")
    def noise(s, vec, scale, detail=4., rough=.55, w=None, out=0):
        o = s.N.new("ShaderNodeTexNoise")
        if w is not None: o.noise_dimensions = "4D"; s.t.links.new(w, o.inputs["W"])
        if vec is not None: s.t.links.new(vec, o.inputs["Vector"])
        o.inputs["Scale"].default_value = scale; o.inputs["Detail"].default_value = detail; o.inputs["Roughness"].default_value = rough
        return o.outputs[out]
    def attr(s, name): return s.n("ShaderNodeAttribute", attribute_name=name, out=2)
    def mul(s, v, xyz): return s.v("MULTIPLY", v, xyz)

def group(name, ins, outs):
    g = bpy.data.node_groups.new(name, "ShaderNodeTree")
    for n, t in ins: g.interface.new_socket(n, in_out="INPUT", socket_type=t)
    for n, t in outs: g.interface.new_socket(n, in_out="OUTPUT", socket_type=t)
    k = K(g); return g, k, g.nodes.new("NodeGroupInput"), g.nodes.new("NodeGroupOutput")

# ------------------------------------------------------------ 天空與霧（一層一組參數，換層只改數值）
SUNDIR = film.SUN; sd = tuple(SUNDIR)
gs, k, gi, go = group("SKY", [("Dir", "NodeSocketVector"), ("Cl", "NodeSocketFloat")], [("Color", "NodeSocketColor")])
P_ = {}
def val(name, v=0.):
    o = CUR[0].N.new("ShaderNodeValue"); o.outputs[0].default_value = v; P_[name] = o.outputs[0]; return o.outputs[0]
def rgb(name): o = CUR[0].N.new("ShaderNodeRGB"); P_[name] = o.outputs[0]; return o.outputs[0]
d = k.v("NORMALIZE", gi.outputs[0]); z = k.n("ShaderNodeSeparateXYZ", d, out=2); dots = k.m("MAXIMUM", k.v("DOT_PRODUCT", d, sd, out=1), 0.)
az = k.rng(dots, .35, 1., 0, 1, True)
hor = k.mix(az, rgb("hor_far"), rgb("hor_sun")); c = k.mix(k.rng(z, 0., .26, 0, 1, True), hor, rgb("mid")); c = k.mix(k.rng(z, .14, .60, 0, 1, True), c, rgb("zen"))
gl = val("glow"); 
for pw, col in ((7., (.55, .23, .07)), (55., (.85, .42, .15)), (700., (2.6, 1.7, .85))): c = k.v("ADD", c, k.sc(k.sc(col, k.m("POWER", dots, pw)), gl))
q = k.n("ShaderNodeSeparateXYZ", d, out=None); iz = k.m("DIVIDE", 1., k.m("ADD", k.m("MAXIMUM", z, 0.), .10)); uv = k.n("ShaderNodeCombineXYZ", k.m("MULTIPLY", k.m("MULTIPLY", q.outputs[0], iz), .42), k.m("MULTIPLY", q.outputs[1], iz), 0.)
wv = k.noise(uv, 1.1, 3, .5, out=1); cl = k.noise(k.v("ADD", uv, k.sc(wv, .55)), 1.5, 7, .62); cl = k.m("MULTIPLY", k.rng(cl, .43, .68, 0, 1, True), k.rng(z, .035, .2, 0, 1, True))
c = k.mix(k.m("MULTIPLY", k.m("MULTIPLY", cl, val("cloud")), gi.outputs[1]), c, k.mix(az, rgb("cl_far"), rgb("cl_sun")))
gs.links.new(c, go.inputs[0])

gf, k2, gi2, go2 = group("FOG", [("Shader", "NodeSocketShader")], [("Shader", "NodeSocketShader")])
k = k2; ge = k.N.new("ShaderNodeNewGeometry"); lp = k.N.new("ShaderNodeLightPath"); Pp, I = ge.outputs["Position"], ge.outputs["Incoming"]; L = lp.outputs["Ray Length"]
z1 = k.n("ShaderNodeSeparateXYZ", Pp, out=2); iz = k.n("ShaderNodeSeparateXYZ", I, out=2); dz = k.m("MULTIPLY", iz, k.m("MULTIPLY", L, -1.)); dz = k.m("ADD", dz, .00137); z0 = k.m("SUBTRACT", z1, dz)
Hh = val("fogH", 1.); ex = lambda a: k.m("EXPONENT", k.m("DIVIDE", k.m("MULTIPLY", k.m("MAXIMUM", a, 0.), -1.), Hh))
tm = val("time"); mid = k.v("ADD", Pp, k.sc(I, k.m("MULTIPLY", L, .25))); pn = k.noise(k.mul(mid, (.055, .11, .35)), 1., 4, .6, w=tm)
if int(A.get("fogn", 1)) > 1:                                # 沿視線多取幾點平均：遠樹不會被霧切成浮在空中的一團
    pn = k.m("MULTIPLY", pn, .34)
    for q_ in (.08, .5): pn = k.m("ADD", pn, k.m("MULTIPLY", k.noise(k.mul(k.v("ADD", Pp, k.sc(I, k.m("MULTIPLY", L, q_))), (.055, .11, .18)), 1., 3, .6, w=tm), .33))
rho = k.m("MULTIPLY", val("rho"), k.rng(pn, .34, .68, .12, 2.1, True))
tau = k.m("DIVIDE", k.m("MULTIPLY", k.m("MULTIPLY", rho, Hh), k.m("MULTIPLY", L, k.m("SUBTRACT", ex(z0), ex(z1)))), dz)
tau = k.m("ADD", k.m("MAXIMUM", tau, 0.), k.m("MULTIPLY", L, val("aer")))
fac = k.m("SUBTRACT", 1., k.m("EXPONENT", k.m("MULTIPLY", tau, -1.)))
fac = k.m("MULTIPLY", fac, k.m("MAXIMUM", lp.outputs["Is Camera Ray"], lp.outputs["Is Glossy Ray"]))
dr = k.v("ADD", k.mul(I, (-1., -1., -.35)), (0, 0, .03)); sk = k.N.new("ShaderNodeGroup"); sk.node_tree = gs; gf.links.new(dr, sk.inputs[0]); sk.inputs[1].default_value = 0.
em = k.n("ShaderNodeEmission", k.v("MULTIPLY", sk.outputs[0], rgb("fogtint")), 1.)
gf.links.new(k.n("ShaderNodeMixShader", fac, gi2.outputs[0], em), go2.inputs[0])

DAWN = dict(hor_far=(.25, .22, .29), hor_sun=(.92, .45, .20), mid=(.33, .27, .34), zen=(.040, .115, .270), cl_far=(.50, .30, .34), cl_sun=(1.35, .66, .36), glow=1., cloud=.75, fogtint=(.90, .90, 1.0), fogH=.75, rho=.016, aer=.00040)
DAY = dict(hor_far=(.42, .70, .90), hor_sun=(.42, .70, .90), mid=(.27, .58, .88), zen=(.17, .43, .80), cl_far=(.8, .87, .95), cl_sun=(.8, .87, .95), glow=0., cloud=0., fogtint=(1, 1, 1), fogH=1., rho=0., aer=0.)
MIST = dict(DAY, hor_far=(.60, .68, .73), hor_sun=(.66, .72, .75), mid=(.45, .56, .65), zen=(.30, .43, .56), cloud=.5, fogH=.8, rho=.040, aer=.0022)
SKYP = {0: DAY, 1: DAY, 2: DAY, 3: DAY, 4: MIST, 5: DAWN, 6: DAWN}

w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes.clear(); k = K(w.node_tree)
dirv = k.n("ShaderNodeTexCoord", out=0); sk = k.N.new("ShaderNodeGroup"); sk.node_tree = gs; w.node_tree.links.new(dirv, sk.inputs[0]); sk.inputs[1].default_value = 1.; lp = k.N.new("ShaderNodeLightPath")
disc = k.rng(k.v("DOT_PRODUCT", k.v("NORMALIZE", dirv), sd, out=1), math.cos(math.radians(.62)), math.cos(math.radians(.46)), 0, 1, True)
c = k.v("ADD", sk.outputs[0], k.sc((38., 25., 13.), k.m("MULTIPLY", k.m("MULTIPLY", disc, lp.outputs["Is Camera Ray"]), val("disc"))))
flat = rgb("flatsky"); fl = val("isflat"); c = k.mix(fl, c, flat)
w.node_tree.links.new(k.n("ShaderNodeBackground", c, 1.), k.N.new("ShaderNodeOutputWorld").inputs[0])

# ------------------------------------------------------------ 材質：每個都有「色塊版」和「真材質版」，用同一個開關
FLAT = []
def mat(name, flatcol, fn, shade=.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; m.node_tree.nodes.clear(); k = K(m.node_tree); s = fn(k)
    f = k.N.new("ShaderNodeGroup"); f.node_tree = gf; m.node_tree.links.new(s, f.inputs[0])
    nz = k.n("ShaderNodeSeparateXYZ", k.n("ShaderNodeNewGeometry", out=1), out=2)
    e = k.n("ShaderNodeEmission", (*flatcol, 1), k.m("ADD", 1. - shade, k.m("MULTIPLY", nz, shade)))
    v = k.N.new("ShaderNodeValue"); mx = k.n("ShaderNodeMixShader", v.outputs[0], f.outputs[0], e); FLAT.append((name, v.outputs[0]))
    m.node_tree.links.new(mx, k.N.new("ShaderNodeOutputMaterial").inputs[0]); m.cycles.emission_sampling = "NONE"; return m
def bsdf(k, col, rough, metal=0., nrm=None, coat=0., spec=.5, em=None):
    o = k.N.new("ShaderNodeBsdfPrincipled")
    for n, v in (("Base Color", col), ("Roughness", rough), ("Metallic", metal), ("Normal", nrm), ("Coat Weight", coat), ("Specular IOR Level", spec)):
        if v is None: continue
        if hasattr(v, "is_output"): k.t.links.new(v, o.inputs[n])
        else: o.inputs[n].default_value = (*v, 1) if n == "Base Color" else v
    if em: o.inputs["Emission Color"].default_value = (*em[0], 1); o.inputs["Emission Strength"].default_value = em[1]
    return o.outputs[0]
def bump(k, h, dist, st=1.):
    o = k.N.new("ShaderNodeBump"); o.inputs["Strength"].default_value = st; o.inputs["Distance"].default_value = dist; k.t.links.new(h, o.inputs["Height"]); return o.outputs[0]
obj = lambda k: k.n("ShaderNodeTexCoord", out=3)
pos = lambda k: k.n("ShaderNodeNewGeometry", out=0)
zof = lambda k: k.n("ShaderNodeSeparateXYZ", pos(k), out=2)
wet = lambda k, h=.22: k.rng(k.m("ADD", zof(k), k.m("MULTIPLY", k.noise(pos(k), 3., 3), -.25)), h - .25, h + .02, 1., 0., True)   # 水線以上一圈濕痕

def f_bark(k):
    p = obj(k); st = k.mul(p, (1, 1, .22)); a = k.noise(st, 9., 6, .62); r = k.m("SUBTRACT", 1., k.m("ABSOLUTE", k.m("SUBTRACT", k.m("MULTIPLY", a, 2.), 1.))); r = k.m("POWER", r, 4.)
    b = k.noise(p, 38., 4, .6); moss = k.m("MULTIPLY", k.rng(k.noise(p, 2.4, 4), .50, .66, 0, 1, True), k.rng(k.n("ShaderNodeSeparateXYZ", k.n("ShaderNodeNewGeometry", out=1), out=2), -.35, .6))
    c = k.mix(b, (.055, .040, .028), (.20, .155, .115)); c = k.mix(k.m("MULTIPLY", r, .85), c, (.012, .009, .007)); c = k.mix(moss, c, (.060, .080, .018)); we = wet(k, .28); c = k.mix(we, c, (.012, .010, .007))
    return bsdf(k, c, k.m("SUBTRACT", .86, k.m("MULTIPLY", we, .55)), nrm=bump(k, k.m("ADD", k.m("MULTIPLY", r, -1.), k.m("MULTIPLY", b, .35)), .028, .9))
def f_leaf(k):
    r = k.attr("rnd"); mid = k.attr("mid"); c = k.mix(k.rng(r, 0, .8), (.030, .062, .010), (.105, .125, .022)); c = k.mix(k.rng(r, .86, .96), c, (.26, .13, .018)); c = k.mix(k.m("MULTIPLY", mid, .22), c, (.16, .17, .05))
    t = k.v("MULTIPLY", k.v("ADD", c, (.02, .02, 0)), (4.6, 3.6, 1.7)); s = k.n("ShaderNodeMixShader", .52, bsdf(k, c, .42, spec=.45), k.n("ShaderNodeBsdfTranslucent", t)); return s
def f_reed(k):
    r = k.attr("rnd"); h = k.attr("hgt"); c = k.mix(r, (.075, .105, .022), (.20, .165, .060)); c = k.mix(k.rng(h, .55, 1.), c, (.33, .235, .105)); c = k.mix(k.rng(h, .30, .18), c, (.035, .035, .015))
    return k.n("ShaderNodeMixShader", .45, bsdf(k, c, .5), k.n("ShaderNodeBsdfTranslucent", k.sc(c, 2.)))
def f_wood(k):
    p = obj(k); g = k.noise(k.mul(p, (1, 1, .06)), 55., 5, .65); g2 = k.noise(k.mul(p, (1, 1, .12)), 11., 4); cr = k.rng(k.noise(k.mul(p, (1, 1, .05)), 24., 3, .5), .60, .67, 0, 1, True)
    c = k.mix(g, (.085, .070, .055), (.30, .265, .225)); c = k.mix(k.m("MULTIPLY", g2, .5), c, (.12, .085, .055)); c = k.mix(cr, c, (.010, .008, .006)); al = k.rng(zof(k), .42, .12, 0, 1, True); c = k.mix(k.m("MULTIPLY", al, .85), c, (.018, .024, .009))
    return bsdf(k, c, k.m("SUBTRACT", .82, k.m("MULTIPLY", al, .5)), nrm=bump(k, k.m("SUBTRACT", g, k.m("MULTIPLY", cr, 1.6)), .010))
def f_hill(k):
    p = pos(k); a = k.noise(p, .012, 5); b = k.noise(p, .16, 5, .7); r = k.attr("rnd"); c = k.mix(k.rng(a, .35, .65), (.020, .040, .014), (.060, .078, .026)); c = k.mix(k.rng(r, .35, .7), k.sc(c, .45), c)
    return bsdf(k, c, .95, nrm=bump(k, b, 3.5, .8), spec=.1)
def shell(col, r):
    def f(k):
        p = obj(k); n = k.noise(p, 900., 2, .5); sm = k.noise(k.mul(p, (1, 1, 1)), 26., 5, .65); return bsdf(k, k.mix(k.rng(sm, .4, .8), col, tuple(min(x * 1.5 + .012, 1) for x in col)), k.rng(sm, .3, .75, r - .07, r + .13), nrm=bump(k, n, .00022, .6))
    return f
WT = {}
def f_water(k):
    p = pos(k); L = k.n("ShaderNodeLightPath", out=None).outputs["Ray Length"]; near = k.rng(L, 2., 22., 1., 0., True); st = val("ripple"); t = val("wt")
    b = k.noise(k.mul(p, (1., .62, 1.)), 9., 3, .55, w=t); b2 = k.noise(k.mul(p, (1., .7, 1.)), 31., 2, .5, w=t); h = k.m("ADD", b, k.m("MULTIPLY", b2, .30))
    bu = k.N.new("ShaderNodeBump"); k.t.links.new(k.m("MULTIPLY", near, st), bu.inputs["Strength"]); bu.inputs["Distance"].default_value = .0042; k.t.links.new(h, bu.inputs["Height"]); n = bu.outputs[0]
    f = k.N.new("ShaderNodeFresnel"); f.inputs[0].default_value = 1.333; k.t.links.new(n, f.inputs[1])
    ro = k.m("ADD", .012, k.m("MULTIPLY", k.rng(L, 8., 160., 0., .11), st)); g = k.N.new("ShaderNodeBsdfAnisotropic"); g.inputs["Color"].default_value = (1, 1, 1, 1); k.t.links.new(ro, g.inputs["Roughness"]); k.t.links.new(n, g.inputs["Normal"])
    mu = k.noise(p, .35, 4); body = k.mix(mu, rgb("wat_a"), rgb("wat_b")); df = k.n("ShaderNodeBsdfDiffuse", body); return k.n("ShaderNodeMixShader", f.outputs[0], df, g.outputs[0])

M = {n: mat(n, c, f, s) for n, c, f, s in (
    ("bark", (.02, .30, .06), f_bark, .3), ("leaf", (.01, .33, .05), f_leaf, .45), ("reed", (.05, .45, .04), f_reed, .2), ("wood", (.30, .10, .04), f_wood, .2), ("hill", (.02, .92, .02), f_hill, .12), ("water", (0., .17, .83), f_water, 0.),
    ("fleaf", (0., .17, .83), f_leaf, 0.), ("bird", (.85, .9, .95), lambda k: bsdf(k, (.30, .29, .28), .7), .1),
    ("shell", (.62, .66, .70), shell((.055, .058, .063), .42), .45), ("dark", (.30, .33, .37), shell((.010, .010, .011), .5), .4), ("metal", (.7, .72, .75), lambda k: bsdf(k, (.42, .41, .40), .24, 1.), .4),
    ("glass", (.1, .12, .2), lambda k: bsdf(k, (.004, .005, .012), .03, coat=1.), 0.), ("prop", (.5, .53, .56), shell((.018, .018, .020), .32), .3),
    ("red", (1, .05, .05), lambda k: bsdf(k, (.2, .005, .005), .3, em=((1, .03, .02), 3.)), 0.), ("green", (.05, 1, .2), lambda k: bsdf(k, (.005, .2, .03), .3, em=((.03, 1, .22), 4.)), 0.), ("white", (1, 1, 1), lambda k: bsdf(k, (.5, .5, .5), .3, em=((.7, .9, 1), 5.)), 0.))}

# ------------------------------------------------------------ 場景
sm = float(A.get("lk", 1.))
TR = [N.tree("treeA", 21, M["bark"], M["leaf"], 8.2, .30, 2, sm), N.tree("treeB", 5, M["bark"], M["leaf"], 7.4, .50, 2, sm), N.tree("treeC", 34, M["bark"], M["leaf"], 9.4, .16, 1, sm)]
for o in TR: o.location = (0, -400, 0)
r = np.random.default_rng(12)
for i, x, y, rz, s in film.TREES: N.inst(TR[i], (x, y, 0), rz, s)
for i in range(34):                                         # 對岸樹線
    x = r.uniform(-75, 75); y = r.uniform(92, 128); N.inst(TR[r.integers(3)], (x, y, .5 + (y - 92) * .02), r.uniform(0, 6), r.uniform(.8, 1.5))
RD = [N.reeds("reed%d" % i, i, M["reed"], n) for i, n in enumerate((170, 120, 220))]
for o in RD: o.location = (0, -400, 0)
for x, y, s in film.REEDS: N.inst(RD[r.integers(3)], (x, y, 0), r.uniform(0, 6), s)
for i in range(150):
    x = r.uniform(-85, 85); N.inst(RD[r.integers(3)], (x, 88 + r.uniform(0, 4), 0), r.uniform(0, 6), r.uniform(1., 1.7))
for i, (x, y, h_) in enumerate(film.STAKES): N.stake("stake%d" % i, i, M["wood"], h_, .055 + .02 * r.random()).location = (x, y, 0)
N.ridge("bank", 2, M["hill"], 90, 420, 3.2, 60, rough=.25)
for i, (y, W, h_, dp) in enumerate([(230, 520, 26, 160), (560, 1100, 120, 330), (1150, 2100, 330, 600), (2300, 3900, 860, 1100)]): N.ridge("ridge%d" % i, 7 + i * 5, M["hill"], y, W, h_, dp, rough=.45 if i == 0 else 1.)
bpy.context.view_layer.update(); HL = [bpy.data.objects["bank"], bpy.data.objects["ridge0"]]
for i in range(420):                                        # 對岸山坡上的樹
    y = 96 + 250 * r.random() ** 1.5; x = r.uniform(-1.05, .95) * y; zz = [h_[1].z for h_ in (o.ray_cast((x, y, 900), (0, 0, -1)) for o in HL) if h_[0]]
    if zz and max(zz) > .4: N.inst(TR[r.integers(3)], (x, y, max(zz) - .2), r.uniform(0, 6), r.uniform(.7, 1.35))
WM = N.Water(M["water"], 620 if W_ > 700 else 420, 1000 if W_ > 700 else 640); FL, flu = N.leaves_float("floats", M["fleaf"]); BD = N.Birds(M["bird"])
DR, PROPS, GIM = D.build(M)
su = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(su); su.rotation_mode = "QUATERNION"
ca = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(ca); sc.camera = ca; ca.rotation_mode = "QUATERNION"; ca.data.sensor_fit = "VERTICAL"; ca.data.clip_end = 9000; ca.data.clip_start = .02
for o in (DR, ca): o.rotation_mode = "QUATERNION"

def setv(n, v): P_[n].default_value = v if not isinstance(v, tuple) else (*v, 1)
def layer(L):
    for n, s in FLAT: s.default_value = 1. if L == 0 or (L == 1 and n in ("water", "fleaf")) else 0.
    for a, b in SKYP[L].items(): setv(a, b)
    setv("flatsky", (.24, .62, .86)); setv("isflat", 1. if L < 4 else 0.); setv("disc", 1. if L >= 5 else 0.); setv("ripple", 1. if L >= 3 else 0.)
    dawn = L >= 5; setv("wat_a", (.005, .024, .030) if dawn else (.008, .050, .056)); setv("wat_b", (.009, .036, .042) if dawn else (.014, .078, .080))
    v = Vector(sd) if dawn else Vector((-.45, -.55, .75)).normalized()
    su.rotation_quaternion = v.to_track_quat("Z", "Y"); su.data.energy = 8.5 if dawn else (1.0 if L == 4 else 3.4); su.data.color = (1., .52, .22) if dawn else (1., .96, .90); su.data.angle = math.radians(.9 if dawn else (14 if L == 4 else 1.))
    ca.data.dof.use_dof = L >= 6; sc.render.use_motion_blur = L >= 6 and "nomb" not in A

# ------------------------------------------------------------ 算圖設定
sc.render.engine = "CYCLES"; pr = bpy.context.preferences.addons["cycles"].preferences; pr.compute_device_type = "METAL"; pr.get_devices()
for q in pr.devices: q.use = q.type == "METAL"
cy = sc.cycles; cy.device = "GPU"; cy.samples = SPP; cy.use_adaptive_sampling = True; cy.adaptive_threshold = .02; cy.use_denoising = True; cy.denoiser = "OPENIMAGEDENOISE"; cy.denoising_use_gpu = True
cy.max_bounces = 6; cy.diffuse_bounces = 2; cy.glossy_bounces = 3; cy.transmission_bounces = 3; cy.sample_clamp_indirect = 6.; cy.caustics_reflective = False; cy.caustics_refractive = False; cy.blur_glossy = .4
sc.render.resolution_x, sc.render.resolution_y = W_, W_ * 16 // 9; sc.render.use_persistent_data = A.get("pers", "1") == "1"; sc.render.fps = 30; sc.render.motion_blur_shutter = .5
i_ = sc.render.image_settings; i_.media_type = "IMAGE"; i_.file_format = "OPEN_EXR"; i_.color_depth = "16"; i_.exr_codec = "DWAA"; i_.color_mode = "RGB"
print("建好 %.0f 秒" % (time.time() - T0), flush=True)

def key(o, m, f):
    l, q, _ = m.decompose(); o.location = l; o.rotation_quaternion = q; o.keyframe_insert("location", frame=f); o.keyframe_insert("rotation_quaternion", frame=f)
lake = None; shot0 = None
for fr, LV in [(a, b) for a in FR for b in LVS]:
    t1 = time.time(); S = film.at(fr); L = S["L"] if LV is None else LV
    suf = "_L%d" % L
    fn = os.path.join(OUT, "f%04d%s.exr" % (fr, suf))
    if os.path.exists(fn) and "force" not in A: continue
    layer(L); T = S["T"]; setv("time", T * .10); setv("wt", T * .55)
    if L >= 3:
        fi = int(round(T * 30))
        if lake is None or S["shot"] != shot0 or fi < lake.f: lake = N.Lake(); lake.f = fi - 260; shot0 = S["shot"]
        while lake.f < fi: q = film.drone(S["shot"], lake.f / 30.); lake.step((q[0], q[1], q[2]), None)
        g = lake.height(); print('格 波高 cm', round(100 * float(np.abs(g).max()), 1), '99.9%', round(100 * float(np.percentile(np.abs(g[::3, ::3]), 99.9)), 1), flush=True)
    else: g = None
    amp = 1. if L >= 3 else 0.
    for o in (ca, DR, *[p for p, _ in PROPS]):
        o.animation_data_clear()
    for df in (-1, 0, 1):
        s2 = film.at(fr, T + df / 30.); key(ca, s2["cam"], df + 10); key(DR, s2["dr"], df + 10)
        for i, (p, sg) in enumerate(PROPS): p.rotation_euler[2] = sg * (i * .9 + (T * 30 + df) * 1.02); p.keyframe_insert("rotation_euler", index=2, frame=df + 10)
    for o in (ca, DR, *[p for p, _ in PROPS]):
        for fc in o.animation_data.action.layers[0].strips[0].channelbags[0].fcurves:
            for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
    ca.data.angle_y = math.radians(S["fov"]); cp = S["cam"].translation; dp = S["dr"].translation
    ca.data.dof.focus_distance = (dp - cp).length if S.get("focus") is None else S["focus"]; ca.data.dof.aperture_fstop = S.get("fstop", 1.4)
    fw = S["cam"].to_quaternion() @ Vector((0, 0, -1)); WM.update(cp, math.atan2(-fw.x, fw.y), lake, g, T, amp, hfov=max(.46, math.radians(S["fov"]) * .36 + .12) if S["fov"] < 75 else .8)
    flu(lake, g, T, amp); b = film.birds(T); BD.update(b[0], b[1], T)
    GIM.rotation_euler = (-.12, 0, .1 * math.sin(T))
    t2 = time.time(); sc.frame_set(10); sc.render.filepath = fn
    from bpy_extras.object_utils import world_to_camera_view as wc
    u = wc(sc, ca, cp + SUNDIR * 5000); open(fn[:-4] + ".sun", "w").write("%.5f %.5f %.5f" % (u.x, 1 - u.y, u.z)); bpy.ops.render.render(write_still=True)
    print("格 %d L%d %.1f 秒（算圖 %.1f）" % (fr, L, time.time() - t1, time.time() - t2), flush=True)
