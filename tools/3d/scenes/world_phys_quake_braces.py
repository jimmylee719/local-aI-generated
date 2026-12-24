"""地震台：兩座一樣的八層鋼架塔，只有右邊加 X 斜撐（Impact Lab，2026-12-24）。同一座地震台、同一場地震，左塔底層側折倒塌，右塔幾乎不動。
- **只差斜撐**：樓板 250 kg、樓高 0.6 m、4 根 40×10 mm 鋼條柱都一樣；右塔前後兩面加直徑 8 mm 圓鋼 X 斜撐。
- **左塔力學自己算**：每層一個側傾角 θ（平行四邊形機構），八個自由度的拉格朗日方程：柱子彈塑性彎曲（降伏後不再變硬）＋重力 P-Δ＋台面加速度。底層先降伏、越歪越垮（軟弱層）。
- **右塔**：線性多自由度，剪切（柱＋受拉斜撐）加整體彎曲（柱子伸縮）柔度。
- **地震**：0.8–5 Hz 隨機相位的合成波（不是真實紀錄），先定義台面位移再微分兩次得到加速度，畫面上台面的動作就是受力。
- **倒塌後半段**：底層側傾 42° 時，樓板（切成 8 塊、膠合可斷）、柱子、彩色箱子連同速度交給 Blender 剛體；讀出全部位置存暫存檔，之後照物理時間擺，慢動作和倒帶直接有。
- 468 格（24 格時間軸）：A 全景 → B 右塔近景（受拉的斜撐發亮）→ C 左塔近景（方格變菱形，接著強震底層折斷）→ D 拉開看慢動作倒塌 → E 瓦礫旁右塔還站著 → F 倒帶接回第 1 格。
用法：Blender -b --factory-startup -noaudio -P world_phys_quake_braces.py -- params.json outdir
"""
import bpy, bmesh, math, random, json, sys, os, time, hashlib, tempfile
import numpy as np
from mathutils import Vector, Matrix, Quaternion

argv = sys.argv[sys.argv.index("--") + 1:]
P = json.load(open(argv[0])); OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
FPS = 24; sc.render.fps = FPS
OUT_END = 468
STATS = {}
T00 = time.time()
def s01(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, t): return a + (b - a) * t

# ============================================================ 物理
#<SIM
G=9.81; NF=8; HS=.60; MF=250.; BW=1.0
KC=4*12*200e9*(.04*.01**3/12)/HS**3; DY=4*2*450e6*(.04*.01**2/4)/HS/KC
def s5(x): x=np.clip(x,0,1); return x**3*(10-15*x+6*x*x)
def quake(seed,lo,hi,t1,t2,t3,T,dt):
    r=np.random.RandomState(seed); f=np.linspace(.8,5,30); S=1/(1+((f-1.2)/.7)**2)+.10; a=S*r.uniform(.6,1.2,30); p=r.uniform(0,6.283,30); w=2*np.pi*f
    t=np.arange(int(T/dt)+3)*dt; base=np.zeros(len(t))
    for q in range(30): base-=a[q]/w[q]**2*np.sin(w[q]*t+p[q])
    e=lo+(hi-lo)*s5((t-t1)/(t2-t1)); e=e*s5(t/1.5)*(1-s5((t-t3)/2.5))
    acc0=np.gradient(np.gradient(base,dt),dt); k=G/np.abs(acc0[5:-5]).max(); d=base*k*e; ag=np.gradient(np.gradient(d,dt),dt); return t[:-3],d[:-3],ag[:-3]
def unbraced(ag,dt,stop=1.2):
    n=NF;h=HS;m=MF; th=np.zeros(n);om=np.zeros(n);pl=np.zeros(n); ii=np.arange(n); N=(n-np.maximum.outer(ii,ii)).astype(float);Nj=n-ii; out=np.zeros((len(ag),n))
    for s in range(len(ag)):
        st=np.sin(th);c=np.cos(th);d=st*h;V=KC*(d-pl);Vy=KC*DY*np.clip(1-(np.abs(pl)-.10)/.25,.15,1);ov=np.abs(V)>Vy
        pl=np.where(ov,d-np.sign(V)*Vy/KC,pl);V=np.clip(V,-Vy,Vy); D=th[:,None]-th[None,:]
        M=m*h*h*N*np.cos(D);C=m*h*h*(N*np.sin(D))@(om*om)
        om=om+dt*np.linalg.solve(M,m*G*h*Nj*st-m*Nj*h*c*ag[s]-V*h*c-900*h*h*om-C);th=th+dt*om;out[s]=th
        if np.abs(th).max()>stop: return out[:s+1]
    return out
def braced(ag,dt):
    n=NF;h=HS;E=200e9;Lb=math.hypot(BW,h);Kb=KC+2*E*math.pi*.004**2/Lb*(BW/Lb)**2;EI=E*4*400e-6*(BW/2)**2;z=h*np.arange(1,n+1)
    F=np.minimum.outer(z,z)/h/Kb+np.array([[min(a,b)**2*(3*max(a,b)-min(a,b))/6/EI for b in z] for a in z]);w2,Ph=np.linalg.eigh(np.linalg.inv(F)/MF)
    q=np.zeros(n);v=np.zeros(n);g_=Ph.T@np.ones(n);W=np.sqrt(w2);o=np.zeros((len(ag),n))
    for s in range(len(ag)): v=v+dt*(-g_*ag[s]-2*.03*W*v-w2*q);q=q+dt*v;o[s]=Ph@q
    return o
DT = 4e-4; T_ALL = 16.0; T0 = 3.2; TILT = math.radians(42)
SEED, LO, HI = P.get("seed", 4), P.get("weak_g", .2), P.get("strong_g", .6)
QT, QD, QA = quake(SEED, LO, HI, 7.5, 10, 12.5, T_ALL, DT)
THL = unbraced(QA, DT); UR = braced(QA, DT)
_hit = np.nonzero(np.abs(THL).max(1) > TILT)[0]; T_H = float(_hit[0] * DT) if len(_hit) else None
XL, XR, TOP, SLH, SW = -1.05, 1.05, .46, .085, .56        # 兩塔中心、台面高、樓板厚、半寬
def tab(arr, t, dt=DT):
    x = min(max(t / dt, 0), len(arr) - 1.001); i = int(x); return arr[i] + (arr[i + 1] - arr[i]) * (x - i)
def floors_left(t):
    th = tab(THL, t); return np.cumsum(np.sin(th)) * HS + tab(QD, t) + XL, np.cumsum(np.cos(th)) * HS + TOP, th
#SIM>
print("PHYS sec", round(time.time() - T00, 1), "T_H", T_H)

# ============================================================ 小工具
def coll(n):
    c = bpy.data.collections.new(n); sc.collection.children.link(c); return c
C_W = coll("world")
def hexc(h):
    h = h.lstrip("#"); return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))
HAZE = hexc("#bcd3e6"); M = {}
def mat(name, col=(1, 1, 1), rough=0.5, metal=0.0, kind=None, coat=0.0, haze=0.0, emit=0.0):
    if name in M: return M[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N_, L = nt.nodes, nt.links
    b = next(n for n in N_ if n.type == "BSDF_PRINCIPLED"); out = next(n for n in N_ if n.type == "OUTPUT_MATERIAL")
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = 0.08
    if emit: b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
    tc = N_.new("ShaderNodeTexCoord")
    def noise(scale, detail=5, stretch=None, vec=None):
        n = N_.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
        v = vec or tc.outputs["Object"]
        if stretch:
            mp = N_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch; L.new(v, mp.inputs["Vector"]); v = mp.outputs["Vector"]
        L.new(v, n.inputs["Vector"]); return n.outputs["Fac"]
    def rng_(fac, lo, hi, a=0.3, z=0.7):
        r_ = N_.new("ShaderNodeMapRange"); L.new(fac, r_.inputs["Value"])
        for k_, v_ in (("From Min", a), ("From Max", z), ("To Min", lo), ("To Max", hi)): r_.inputs[k_].default_value = v_
        return r_.outputs["Result"]
    def mix(fac, A, B, mode="MIX"):
        x = N_.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = mode
        (L.new(fac, x.inputs["Factor"]) if hasattr(fac, "links") else setattr(x.inputs["Factor"], "default_value", fac))
        S = [s for s in x.inputs if s.type == "RGBA"]
        for s, v in zip(S, (A, B)):
            (L.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
        return next(s for s in x.outputs if s.type == "RGBA")
    def bump(fac, k, dist):
        bp = N_.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = k; bp.inputs["Distance"].default_value = dist
        L.new(fac, bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
    bc = b.inputs["Base Color"]
    if kind == "wood":                 # 物件顏色 × 沿 X 的木紋
        oi = N_.new("ShaderNodeObjectInfo"); g_ = noise(2.2, 6, (0.8, 11, 11)); kn = noise(1.1, 3, (0.6, 3, 3))
        L.new(mix(1.0, mix(1.0, col, rng_(g_, 0.45, 1.2), "MULTIPLY"), rng_(kn, 0.72, 1.12), "MULTIPLY"), bc); bump(g_, 0.35, 0.01)
    elif kind == "conc":               # 混凝土：斑駁加細孔
        g_, h_ = noise(2.2, 9), noise(60, 4); L.new(mix(1.0, mix(1.0, col, rng_(g_, .72, 1.12), "MULTIPLY"), rng_(h_, .82, 1.1), "MULTIPLY"), bc); bump(h_, .25, .003)
    elif kind == "ground":             # 混凝土地坪：大塊污漬＋中＋細砂粒
        g_, h_, k_ = noise(.16, 7), noise(2.6, 11), noise(140, 5); L.new(mix(1.0, mix(1.0, mix(1.0, col, rng_(g_, .66, 1.1), "MULTIPLY"), rng_(h_, .82, 1.08), "MULTIPLY"), rng_(k_, .75, 1.15, .36, .64), "MULTIPLY"), bc); L.new(rng_(g_, .5, .8), b.inputs["Roughness"]); bump(k_, .3, .002)
    elif kind == "brace":              # 斜撐：受拉越大越亮橘
        at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = "vc"; L.new(mix(at_.outputs["Fac"], col, hexc("#ff6a00")), bc); b.inputs["Emission Color"].default_value = (*hexc("#ff6200"), 1)
        x_ = N_.new("ShaderNodeMath"); x_.operation = "MULTIPLY"; L.new(at_.outputs["Fac"], x_.inputs[0]); x_.inputs[1].default_value = 1.5; L.new(x_.outputs[0], b.inputs["Emission Strength"])
    elif kind == "vcol":               # 每片瓦不同深淺（頂點色）
        at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = "vc"; g_ = noise(9, 5, (6, 1, 1))
        L.new(mix(1.0, at_.outputs["Color"], rng_(g_, 0.65, 1.15), "MULTIPLY"), bc); bump(g_, 0.3, 0.006)
    elif kind == "paint":              # 工業烤漆：磨損
        g_ = noise(3.5, 8); L.new(mix(rng_(g_, 0, 0.55, 0.52, 0.72), col, tuple(x * 0.45 for x in col)), bc); L.new(rng_(noise(8), 0.28, 0.6), b.inputs["Roughness"])
    elif kind == "meadow":
        a_, c_, d_ = noise(0.05, 6), noise(0.55, 8), noise(9, 6)
        base = mix(rng_(a_, 0, 1, .4, .62), hexc("#3f6326"), hexc("#7d9440")); base = mix(rng_(c_, 0, .7, .45, .7), base, hexc("#55752c")); base = mix(rng_(noise(1.7, 7), 0, .55, .5, .66), base, hexc("#6b5a35"))
        path = N_.new("ShaderNodeAttribute"); path.attribute_name = "path"
        e_ = noise(38, 4); dirt = mix(rng_(d_, 0, 1), hexc("#7a5f43"), hexc("#a88b64")); dirt = mix(1.0, dirt, rng_(e_, .62, 1.2), "MULTIPLY")
        L.new(mix(path.outputs["Fac"], mix(1.0, base, rng_(d_, .6, 1.25), "MULTIPLY"), dirt), bc); bump(d_, 0.4, 0.04)
    elif kind == "leaf":
        oi = N_.new("ShaderNodeObjectInfo"); at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = "vc"
        c_ = mix(oi.outputs["Random"], col, tuple(x * y for x, y in zip(col, (1.7, 1.35, 1.1)))); L.new(mix(1.0, c_, at_.outputs["Color"], "MULTIPLY"), bc)
    elif kind == "grass":
        at_ = N_.new("ShaderNodeAttribute"); at_.attribute_name = "vc"; pr = N_.new("ShaderNodeAttribute"); pr.attribute_type = "INSTANCER"; pr.attribute_name = "rnd"
        c_ = mix(pr.outputs["Fac"], hexc("#4b7326"), hexc("#9fb24c")); L.new(mix(1.0, c_, at_.outputs["Color"], "MULTIPLY"), bc)
    elif kind == "hill":
        g_ = noise(0.03, 8); L.new(mix(rng_(g_, 0, 1), hexc("#38562c"), hexc("#6d8a48")), bc)
    elif kind == "icol":
        at_ = N_.new("ShaderNodeAttribute"); at_.attribute_type = "INSTANCER"; at_.attribute_name = "col"; L.new(at_.outputs["Color"], bc)
        tr = N_.new("ShaderNodeBsdfTranslucent"); L.new(at_.outputs["Color"], tr.inputs["Color"])      # 乳膠透光
        mx = N_.new("ShaderNodeMixShader"); mx.inputs[0].default_value = P.get("translu", 0.34); L.new(b.outputs[0], mx.inputs[1]); L.new(tr.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
    if haze:                           # 空氣透視：離鏡頭越遠越接近天色
        cd = N_.new("ShaderNodeCameraData"); em = N_.new("ShaderNodeEmission"); em.inputs[0].default_value = (*HAZE, 1); em.inputs[1].default_value = 0.8
        e1 = N_.new("ShaderNodeMath"); e1.operation = "DIVIDE"; L.new(cd.outputs["View Distance"], e1.inputs[0]); e1.inputs[1].default_value = -haze
        e2 = N_.new("ShaderNodeMath"); e2.operation = "EXPONENT"; L.new(e1.outputs[0], e2.inputs[0])
        mx = N_.new("ShaderNodeMixShader"); L.new(e2.outputs[0], mx.inputs[0]); L.new(em.outputs[0], mx.inputs[1]); L.new(b.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs["Surface"])
    M[name] = m; return m
def ob_from(name, bm, mats, smooth_sh=False, c=C_W, data=False, parent=None):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for x in (mats if isinstance(mats, (list, tuple)) else [mats]): me.materials.append(x)
    if smooth_sh:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        try: me.set_sharp_from_angle(angle=math.radians(35))
        except Exception: pass
    if data: return me
    ob = bpy.data.objects.new(name, me); c.objects.link(ob)
    if parent: ob.parent = parent
    return ob
def box(bm, lo, hi, bevel=0.0, seg=2, mi=0, m=None):
    vs = bmesh.ops.create_cube(bm, size=1.0)["verts"]; lo, hi = Vector(lo), Vector(hi)
    for v in vs: v.co = Vector((lerp(lo[i], hi[i], v.co[i] + 0.5) for i in range(3)))
    if bevel > 0:
        r_ = bmesh.ops.bevel(bm, geom=list({e for v in vs for e in v.link_edges}), offset=bevel, segments=seg, affect="EDGES", profile=0.5); vs = list({v for f in r_["faces"] for v in f.verts} | {v for v in vs if v.is_valid})
    for f in {f for v in vs for f in v.link_faces}: f.material_index = mi
    if m is not None: bmesh.ops.transform(bm, matrix=m, verts=vs)
    return vs
def cyl(bm, a, b, r0, r1=None, seg=20, mi=0):
    a, b = Vector(a), Vector(b); d = b - a
    vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r0 if r1 is None else r1, depth=d.length, matrix=Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4())["verts"]
    for f in {f for v in vs for f in v.link_faces}: f.material_index = mi
    return vs
def ball(bm, c, r, mi=0, sx=(1, 1, 1), seg=20):
    vs = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r, matrix=Matrix.Translation(c) @ Matrix.Diagonal((*sx, 1)))["verts"]
    for f in {f for v in vs for f in v.link_faces}: f.material_index = mi
def text(s, size, loc, m, parent=None, ext=0.006):
    cu = bpy.data.curves.new("t", "FONT"); cu.body = s; cu.size = size; cu.extrude = ext; cu.align_x = "CENTER"; cu.align_y = "CENTER"; cu.materials.append(m)
    o = bpy.data.objects.new("t_" + s, cu); C_W.objects.link(o); o.location = loc; o.rotation_euler = (math.pi / 2, 0, 0)
    if parent: o.parent = parent
    return o

# ============================================================ 塔：樓板切成 8 塊（預先切好、縫看不見），柱、箱子
GRAD = [hexc(h) for h in ("#ffc800", "#ff9000", "#f55a00", "#e01e10", "#d00a4a", "#b80a90", "#7d18b8", "#4326c8")]
conc = mat("slab", hexc("#b9b5aa"), .8, kind="conc"); rough_ = mat("cut", hexc("#8d887d"), .95, kind="conc")
STEEL = mat("post", hexc("#1b232c"), .3, .4, coat=.4)
rc = random.Random(5)
def cut_slab(k):
    """1.12 × 1.12 樓板切 8 塊：頂底＝混凝土、外側＝這一層的顏色、切面＝粗面。回傳 [(網格, 中心)]，座標以樓板中心頂面為原點。"""
    ec = mat(f"edge{k}", GRAD[k], .3, kind="paint", coat=.5); bm = bmesh.new(); box(bm, (-SW, -SW, -SLH), (SW, SW, 0))
    bm.normal_update()
    for f in bm.faces: f.material_index = 0 if abs(f.normal.z) > .5 else 1
    parts = [bm]
    for (a, off) in ((rc.uniform(-.2, .2), rc.uniform(-.08, .08)), (math.pi / 2 + rc.uniform(-.2, .2), rc.uniform(-.08, .08)), (rc.uniform(.6, .95), rc.uniform(-.1, .1))):
        nx = []
        for b_ in parts:
            for s in (1, -1):
                c_ = b_.copy(); n_ = Vector((math.cos(a) * s, math.sin(a) * s, rc.uniform(-.12, .12))); r_ = bmesh.ops.bisect_plane(c_, geom=c_.verts[:] + c_.edges[:] + c_.faces[:], plane_co=Vector((math.cos(a), math.sin(a), 0)) * off + Vector((0, 0, -SLH / 2)), plane_no=n_ if s > 0 else n_, clear_outer=True)
                ed = [e for e in r_["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
                if ed:
                    for f in bmesh.ops.holes_fill(c_, edges=ed)["faces"]: f.material_index = 2
                if len(c_.faces) > 3: nx.append(c_)
                else: c_.free()
            b_.free()
        parts = nx
    out = []
    for q, b_ in enumerate(parts):
        bmesh.ops.recalc_face_normals(b_, faces=b_.faces[:]); vol = b_.calc_volume(); lo = [min(v.co[i] for v in b_.verts) for i in range(3)]; hi = [max(v.co[i] for v in b_.verts) for i in range(3)]; c = Vector([(lo[i] + hi[i]) / 2 for i in range(3)])
        bmesh.ops.translate(b_, vec=-c, verts=b_.verts[:]); out.append((ob_from(f"piece{k}_{q}", b_, [conc, ec, rough_], data=True), c, abs(vol)))
    return out
CUTS = [cut_slab(k) for k in range(NF)]
BOXC = [hexc(h) for h in ("#ff3b30", "#ffcc00", "#34c759", "#0a84ff", "#ff2d95", "#f4f4f0", "#ff9500")]
PIECES, BOXES = [], []                     # (物件, 層, 中心, 體積／尺寸)
R_SLABS, R_BOXES, L_SOLID = [], [], []
def link(nm, me, c=None):
    o = bpy.data.objects.new(nm, me); C_W.objects.link(o); return o
for k in range(NF):
    for q, (me, c, vol) in enumerate(CUTS[k]):
        PIECES.append((link(f"L{k}_{q}", me), k, c, vol))
    bm = bmesh.new(); box(bm, (-SW, -SW, -SLH), (SW, SW, 0), .012, 3); bm.normal_update()      # 完整樓板：右塔一直用，左塔放手前用（預切縫在近景看得到）
    for f in bm.faces: f.material_index = 0 if abs(f.normal.z) > .8 else 1
    me = ob_from("solid", bm, [conc, M[f"edge{k}"]], data=True); R_SLABS.append((link(f"R{k}", me), k, Vector((0, 0, 0)))); L_SOLID.append((link(f"Ls{k}", me), k))
    if k == NF - 1: continue
    for q in range(6):                    # 每層六個彩色木箱（兩塔一樣）
        a = (q + .5 + rc.uniform(-.2, .2)) * math.pi / 3; rr = rc.uniform(.22, .36); s = [rc.uniform(.09, .17), rc.uniform(.09, .15), rc.uniform(.09, .20)]
        bm = bmesh.new(); box(bm, [-x / 2 for x in s], [x / 2 for x in s], .008, 2); col = rc.randrange(len(BOXC)); me = ob_from("bx", bm, mat(f"bx{col}", BOXC[col], .42, coat=.2), True, data=True)
        c = Vector((rr * math.cos(a), rr * math.sin(a), s[2] / 2 + .002)); rz = rc.uniform(0, 3)
        for L_, nm in ((BOXES, "Lb"), (R_BOXES, "Rb")): L_.append((link(f"{nm}{k}_{q}", me), k, c, s, rz))

# ---------- 柱子：S 形彎曲的鋼條（一根 12 段），每格重算頂點 ----------
CS = 12; CX, CY = .010, .024
CORN = [(-.5, -.5), (.5, -.5), (-.5, .5), (.5, .5)]
def strip_mesh(nm, n, seg, mats, vc=False):
    V = np.zeros((n * (seg + 1) * 4, 3)); F = []
    for q in range(n):
        o_ = q * (seg + 1) * 4
        for i in range(seg):
            for j in range(4): F.append((o_ + i * 4 + j, o_ + i * 4 + (j + 1) % 4, o_ + i * 4 + 4 + (j + 1) % 4, o_ + i * 4 + 4 + j))
        F.append((o_ + 3, o_ + 2, o_ + 1, o_)); e = o_ + seg * 4; F.append((e, e + 1, e + 2, e + 3))
    me = bpy.data.meshes.new(nm); me.from_pydata(V.tolist(), [], F); me.materials.append(mats)
    if vc: me.attributes.new("vc", "FLOAT_COLOR", "POINT")
    me.update(); o = bpy.data.objects.new(nm, me); C_W.objects.link(o); return o
def col_verts(x0, z0, x1, z1, y):
    """下端 (x0,z0) 到上端 (x1,z1)：兩端垂直夾住的 S 形；傾角大時變直、兩端折彎（塑性鉸）。"""
    t = np.linspace(0, 1, CS + 1); tilt = abs(math.atan2(x1 - x0, max(.02, z1 - z0))); k = s01((tilt - .12) / .45); s = t * t * (3 - 2 * t); u = np.clip((t - .08) / .84, 0, 1); s = (1 - k) * s + k * (.35 * u * u * (3 - 2 * u) + .65 * u)
    x = x0 + (x1 - x0) * s; z = z0 + (z1 - z0) * t; dx, dz = np.gradient(x), np.gradient(z); l = np.hypot(dx, dz) + 1e-9; nx, nz = dz / l, -dx / l
    return np.stack([np.stack([x + a * CX * nx, np.full(CS + 1, y + b_ * CY), z + a * CX * nz], 1) for a, b_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 1).reshape(-1, 3)
COLR = strip_mesh("R_cols", NF * 4, CS, STEEL)
COLL_ = [[strip_mesh(f"Lc{k}_{q}", 1, CS, STEEL) for q in range(4)] for k in range(NF)]       # 左塔每根獨立（倒塌後各自飛）
BR = NF * 4
BRM = mat("brace", hexc("#0f7bff"), .3, .2, kind="brace", coat=.3)
BRO = strip_mesh("R_braces", BR, 1, BRM, True)
def pane(nm, h):                          # 半透明面板：貼著正面每一格，跟著變形（左：正方變菱形；右：不變）
    m = bpy.data.materials.new(nm); m.use_nodes = True; N_, L = m.node_tree.nodes, m.node_tree.links; N_.clear(); o_ = N_.new("ShaderNodeOutputMaterial"); t_ = N_.new("ShaderNodeBsdfTransparent"); e_ = N_.new("ShaderNodeEmission"); e_.inputs[0].default_value = (*hexc(h), 1); e_.inputs[1].default_value = .9
    x_ = N_.new("ShaderNodeMixShader"); oi = N_.new("ShaderNodeObjectInfo"); L.new(oi.outputs["Alpha"], x_.inputs[0]); L.new(t_.outputs[0], x_.inputs[1]); L.new(e_.outputs[0], x_.inputs[2]); L.new(x_.outputs[0], o_.inputs["Surface"]); m.surface_render_method = "BLENDED"
    me = bpy.data.meshes.new(nm); me.from_pydata([(0, 0, 0)] * (NF * 4), [], [(i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 3) for i in range(NF)]); me.materials.append(m); o = bpy.data.objects.new(nm, me); C_W.objects.link(o); o.visible_shadow = False; return o
PANL, PANR = pane("panL", "#ff5a1e"), pane("panR", "#2f9bff")
def set_pane(o, X, Z, a):
    o.hide_render = a < .005; o.color = (1, 1, 1, a)
    if a >= .005: y = -.5 - CY + .02; setv(o, [p for k in range(NF) for p in ((X[k] - .5, y, Z[k] + .01), (X[k] + .5, y, Z[k] + .01), (X[k + 1] + .5, y, Z[k + 1] - SLH), (X[k + 1] - .5, y, Z[k + 1] - SLH))])
PAN_A = [0, 0]
ND = 1; GH = pane("ghost", "#ffffff"); GH.data.clear_geometry(); GH.data.from_pydata([(0, 0, 0)] * (NF * 2 * ND * 4), [], [(i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 3) for i in range(NF * 2 * ND)])
def set_ghost(X, Z, a):                   # 細白線：每一格「原本的直角」，柱子歪多少一眼看得出來
    GH.hide_render = a < .005; GH.color = (1, 1, 1, a)
    if a < .005: return
    vs = []; y = -.5 - CY - .04
    for k in range(NF):
        for x in (-.5, .5):
            for i in range(ND): z0 = Z[k] + .02 + (HS - SLH - .02) * i / ND; z1 = z0 + (HS - SLH) / ND; vs += [(X[k] + x - .006, y, z0), (X[k] + x + .006, y, z0), (X[k] + x + .006, y, z1), (X[k] + x - .006, y, z1)]
    setv(GH, vs)
def setv(o, V):
    o.data.vertices.foreach_set("co", np.asarray(V, np.float32).ravel()); o.data.update(); o.update_tag()
bm = bmesh.new()                          # 底板（兩塔）與每層角鋼接頭
for X in (XL, XR):
    for (x, y) in CORN: box(bm, (X + x - .06, y - .07, TOP), (X + x + .06, y + .07, TOP + .018), .003, 1); [cyl(bm, (X + x + a * .042, y + b_ * .05, TOP + .018), (X + x + a * .042, y + b_ * .05, TOP + .032), .009, seg=8) for a in (-1, 1) for b_ in (-1, 1)]
FEET = ob_from("feet", bm, mat("feet", hexc("#59636c"), .35, .7))

# ============================================================ 剛體：倒塌後半段
SHZ = 240; PRE = 16; SOFT = 3; PIN = P.get("pin", [400.0, 60.0, 60.0]); SN = int(P.get("sim_s", 4.8) * SHZ)
def clip_strip(k, q, t):
    x, z, _ = floors_left(t); b = tab(QD, t) + XL; x0, z0 = (b, TOP) if k == 0 else (x[k - 1], z[k - 1]); return col_verts(x0 + CORN[q][0], z0, x[k] + CORN[q][0], z[k] - SLH, CORN[q][1])
if T_H is None: raise SystemExit("左塔沒有倒，換一組地震參數")
_src = open(os.path.abspath(__file__), encoding="utf-8").read(); _key = _src.split("#<SIM")[1].split("#SIM>")[0] + _src.split("# ============================================================ 塔：", 1)[1].rsplit("# ---- 剛體結束", 1)[0] + json.dumps([SEED, LO, HI, SHZ, SN, P.get("glue"), P.get("frame_glue"), P.get("pin")])
_cf = os.path.join(tempfile.gettempdir(), "quake_rb_" + hashlib.md5(_key.encode()).hexdigest()[:12] + ".npz")
MOV = [p[0] for p in PIECES] + [b[0] for b in BOXES] + [c for r_ in COLL_ for c in r_]
def set_left(t):
    x, z, _ = floors_left(t)
    for o, k, c, v in PIECES: o.matrix_world = Matrix.Translation((x[k] + c.x, c.y, z[k] + c.z))
    for o, k, c, s, rz in BOXES: o.matrix_world = Matrix.Translation((x[k] + c.x, c.y, z[k] + c.z)) @ Matrix.Rotation(rz, 4, "Z")
CV = {}
for k in range(NF):
    for q in range(4): V = clip_strip(k, q, T_H); m_ = V.mean(0); CV[k, q] = (V - m_, m_)
def bake(gl, fg):
    t1 = time.time(); sc.render.fps = SHZ; sc.frame_start, sc.frame_end = 1, SN
    with bpy.context.temp_override(scene=sc): bpy.ops.rigidbody.world_add()
    rbw = sc.rigidbody_world; rbw.substeps_per_frame = 8; rbw.solver_iterations = 50; rbw.point_cache.frame_start, rbw.point_cache.frame_end = 1, SN
    if rbw.collection is None: rbw.collection = bpy.data.collections.new("RBW")
    if rbw.constraints is None: rbw.constraints = bpy.data.collections.new("RBC")
    def add_rb(objs, typ):
        with bpy.context.temp_override(selected_objects=objs, active_object=objs[0], object=objs[0]): bpy.ops.rigidbody.objects_add(type=typ)
    proxies = []                          # 柱子的碰撞盒
    tH = T_H
    for k in range(NF):
        for q in range(4):
            V, m_ = CV[k, q]; a, b_ = V[:4].mean(0), V[-4:].mean(0); d = Vector(b_ - a); bm = bmesh.new(); box(bm, (-CX, -CY, -d.length * .47), (CX, CY, d.length * .47)); o = ob_from("cp", bm, STEEL); o["k"], o["q"] = k, q
            o.matrix_world = Matrix.LocRotScale(Vector(m_), Matrix.Rotation(math.atan2(d.x, d.z), 3, "Y").to_quaternion(), None); proxies.append(o)
    bm = bmesh.new(); box(bm, (-30, -30, -1), (30, 30, 0)); gr = ob_from("gcol", bm, STEEL)
    bm = bmesh.new(); box(bm, (-1.95, -.95, .08), (1.95, .95, TOP)); tb = ob_from("tcol", bm, STEEL); st = []
    for k in range(NF): bm = bmesh.new(); box(bm, (-SW, -SW, -SLH), (SW, SW, 0)); o = ob_from("rcol", bm, STEEL); o.location = (XR, 0, TOP + (k + 1) * HS); st.append(o)
    bpy.context.view_layer.update()
    pcs, bxs = [p[0] for p in PIECES], [b[0] for b in BOXES]; act = pcs + bxs + proxies; set_left(tH); bpy.context.view_layer.update()
    add_rb(act, "ACTIVE"); add_rb([gr, tb] + st, "PASSIVE")
    for o in act + [gr, tb] + st:
        r_ = o.rigid_body; r_.collision_shape = "CONVEX_HULL"; r_.use_margin = True; r_.collision_margin = .001; r_.friction = .65; r_.restitution = .08; r_.linear_damping = .02; r_.angular_damping = .08; r_.use_deactivation = False
    for o, k, c, v in PIECES: o.rigid_body.mass = v * 2300
    for o, k, c, s, rz in BOXES: o.rigid_body.mass = 2.0; o.rigid_body.restitution = .25; o.rigid_body.friction = .5
    for o in proxies: o.rigid_body.mass = 6.0; o.rigid_body.collision_collections = [i == 1 for i in range(20)]; o.rigid_body.angular_damping = .3      # 細柱被重樓板夾住會彈飛：只碰地面和台面
    for o in [gr, tb]: o.rigid_body.collision_collections = [i < 2 for i in range(20)]
    tb.rigid_body.kinematic = True
    for f in range(1, SN + 1, 2): tb.location = (tab(QD, tH + (f - PRE) / SHZ), 0, 0); tb.keyframe_insert("location", frame=f)
    for o in act: o.rotation_mode = "QUATERNION"
    base = {o: o.matrix_world.copy() for o in proxies}
    for f in range(1, PRE + 1, 3):         # 倒塌前幾格由力學算好的位置帶著走，放手時速度就接得上
        t = tH + (f - PRE) / SHZ; set_left(t); x, z, _ = floors_left(t); b0 = tab(QD, t) + XL
        for o in proxies:
            k, q = o["k"], o["q"]; x0, z0 = (b0, TOP) if k == 0 else (x[k - 1], z[k - 1]); a, b_ = Vector((x0 + CORN[q][0], CORN[q][1], z0)), Vector((x[k] + CORN[q][0], CORN[q][1], z[k] - SLH)); d = b_ - a
            o.matrix_world = Matrix.LocRotScale((a + b_) / 2, Matrix.Rotation(math.atan2(d.x, d.z), 3, "Y").to_quaternion(), None)
        bpy.context.view_layer.update()
        for o in act: o.keyframe_insert("location", frame=f); o.keyframe_insert("rotation_quaternion", frame=f)
    for o in act:
        o.rigid_body.kinematic = True; o.keyframe_insert("rigid_body.kinematic", frame=1); o.keyframe_insert("rigid_body.kinematic", frame=PRE - 1); o.rigid_body.kinematic = False; o.keyframe_insert("rigid_body.kinematic", frame=PRE)
    CJ = coll("joints")
    def joint(a, b_, loc, typ, thr):
        e = bpy.data.objects.new("j", None); CJ.objects.link(e); e.location = loc
        with bpy.context.temp_override(object=e, active_object=e, selected_objects=[e]): bpy.ops.rigidbody.constraint_add(type=typ)
        c_ = e.rigid_body_constraint; c_.object1, c_.object2 = a, b_; c_.disable_collisions = True; c_.use_breaking = True; c_.breaking_threshold = thr
    sc.frame_set(1); bpy.context.view_layer.update(); byk = [[p for p in PIECES if p[1] == k] for k in range(NF)]
    for k in range(NF):
        L_ = byk[k]
        for i in range(len(L_)):
            for j in range(i): 
                if (L_[i][2] - L_[j][2]).length < .75: joint(L_[i][0], L_[j][0], (L_[i][0].matrix_world.translation + L_[j][0].matrix_world.translation) / 2, "FIXED", gl)
        for q in range(4):
            px = next(o for o in proxies if o["k"] == k and o["q"] == q); tgt = Vector((CORN[q][0], CORN[q][1], -SLH / 2))
            near = lambda S_: min(S_, key=lambda p: (p[2].xy - tgt.xy).length)[0]; hi = near(L_)
            if k < SOFT:                   # 已經降伏的樓層：柱子兩端是鉸，繼續折下去
                lo = tb if k == 0 else near(byk[k - 1]); h2 = (CV[k, q][0][-4:].mean(0) - CV[k, q][0][:4].mean(0)); h2 = Vector(h2) * .47
                joint(px, lo, px.matrix_world.translation - h2, "POINT", PIN[k]); joint(px, hi, px.matrix_world.translation + h2, "POINT", PIN[k])
            else: lo = near(byk[k - 1]); joint(lo, hi, px.matrix_world.translation, "FIXED", fg * (1 - .06 * k)); joint(px, hi if (k + q) % 2 else lo, px.matrix_world.translation, "FIXED", 300.0)
    order = pcs + bxs + proxies; D_ = np.zeros((SN - PRE + 1, len(order), 7), np.float32); tr = []
    for f in range(1, SN + 1):
        sc.frame_set(f)
        if f >= PRE:
            for i, o in enumerate(order): m = o.matrix_world; D_[f - PRE, i, :3] = m.translation; D_[f - PRE, i, 3:] = m.to_quaternion()
    with bpy.context.temp_override(scene=sc): bpy.ops.rigidbody.world_remove()
    for o in act: o.animation_data_clear(); o.rotation_mode = "XYZ"
    for o in proxies + [gr, tb] + st + list(CJ.objects): bpy.data.objects.remove(o, do_unlink=True)
    sc.render.fps = FPS; print("BAKE sec", round(time.time() - t1, 1)); return D_
if os.path.exists(_cf): RB = np.load(_cf)["d"]
else:                                     # 剛體對接合強度很敏感，偶爾有碎塊被夾飛：試幾組，挑收得最乾淨的
    best = None
    for gl, fg in ([(P["glue"], P["frame_glue"])] if P.get("glue") else [(40, 3), (45, 3), (35, 3), (40, 2.5), (50, 3.5), (30, 2.5), (60, 3), (40, 4)]):
        d_ = bake(gl, fg); q_ = d_[:, :len(PIECES), :3]; bad = max(0, -4.8 - q_[:, :, 0].min()) + max(0, q_[:, :, 0].max() - .15) * 3 + max(0, -3.2 - q_[:, :, 1].min()) + max(0, q_[:, :, 1].max() - 3.5) + 4 * max(0, q_[-1, :, 2].max() - 1.3); print("TRY", gl, fg, round(float(bad), 2), flush=True)
        if best is None or bad < best[0]: best = (bad, d_)
        if bad < .05: break
    RB = best[1]; np.savez_compressed(_cf + f".{os.getpid()}.npz", d=RB); os.replace(_cf + f".{os.getpid()}.npz", _cf)
# ---- 剛體結束
for i in range(1, len(RB)):               # 四元數同號，內插才不會繞遠路
    s = np.sign((RB[i, :, 3:] * RB[i - 1, :, 3:]).sum(1)); s[s == 0] = 1; RB[i, :, 3:] *= s[:, None]
NP_, NB_ = len(PIECES), len(BOXES)
T_END = T_H + (len(RB) - 2) / SHZ
QC0 = {}                                   # 柱子網格已照放手那一刻的世界方向建好：扣掉當時的旋轉
for k in range(NF):
    for q in range(4): QC0[k, q] = (Quaternion(RB[0, NP_ + NB_ + k * 4 + q, 3:]).to_matrix().to_4x4().inverted(), Vector(RB[0, NP_ + NB_ + k * 4 + q, :3]))
_mode = [None]
def tower_state(t):
    d = tab(QD, t); u = tab(UR, t); xs = XR + d + u; zs = TOP + HS * np.arange(1, NF + 1)
    TABLE.location.x = d; FEET.location.x = d; ROD.location.x = d
    for L_ in (R_SLABS, R_BOXES):
        for it in L_:
            o, k, c = it[:3]; o.location = (xs[k] + c.x, c.y, zs[k] + c.z)
            if len(it) > 4: o.rotation_euler = (0, 0, it[4])
    X = np.r_[XR + d, xs]; Z = np.r_[TOP, zs]; vs = []
    for k in range(NF):
        for (x, y) in CORN: vs.append(col_verts(X[k] + x, Z[k], X[k + 1] + x, Z[k + 1] - SLH, y))
    setv(COLR, np.concatenate(vs)); vs, cs = [], []
    for k in range(NF):
        dr = (X[k + 1] - X[k])
        for y in (-.5 - CY - .012, .5 + CY + .012):
            for s in (-1, 1):              # s=+1：左下→右上（往右晃時受拉）
                a = np.array([X[k] - s * .5, y + s * .009, Z[k] + (.05 if k == 0 else 0)]); b_ = np.array([X[k + 1] + s * .5, y + s * .009, Z[k + 1] - SLH]); v = b_ - a; v /= np.linalg.norm(v); n1 = np.array([-v[2], 0, v[0]]); r_ = .0145
                for p in (a, b_): vs += [p + r_ * n1, p + np.array([0, r_, 0]), p - r_ * n1, p - np.array([0, r_, 0])]
                cs += [s01((s * dr / BR_REF - .16) / .10)] * 8
    setv(BRO, vs); cs = np.array(cs); BRO.data.attributes["vc"].data.foreach_set("color", np.stack([cs, cs, cs, np.ones_like(cs)], 1).astype(np.float32).ravel())
    set_pane(PANR, X, Z, PAN_A[1])
    for o, *_ in L_SOLID: o.hide_render = t > T_H
    for p in PIECES: p[0].hide_render = t <= T_H
    PANL.hide_render = GH.hide_render = True
    if t <= T_H:
        set_left(t); xl, zl, th3 = floors_left(t); set_pane(PANL, np.r_[XL + d, xl], np.r_[TOP, zl], 0); set_ghost(np.r_[XL + d, xl], np.r_[TOP, zl], PAN_A[0] * s01((float(np.abs(th3).max()) - .055) / .035))
        for o, k in L_SOLID: o.location = (xl[k], 0, zl[k])
        for k in range(NF):
            for q in range(4): o = COLL_[k][q]; o.matrix_world = Matrix(); setv(o, clip_strip(k, q, t))
        _mode[0] = "ode"
    else:
        if _mode[0] != "rb":
            for k in range(NF):
                for q in range(4): setv(COLL_[k][q], CV[k, q][0] + CV[k, q][1])
            _mode[0] = "rb"
        x = min((t - T_H) * SHZ, len(RB) - 1.001); i = int(x); a = x - i; R_ = RB[i] * (1 - a) + RB[i + 1] * a
        for j, o in enumerate(MOV):
            q_ = Quaternion(R_[j, 3:]).normalized().to_matrix().to_4x4()
            if j < NP_ + NB_: o.matrix_world = Matrix.Translation(R_[j, :3].tolist()) @ q_
            else: kq = divmod(j - NP_ - NB_, 4); iq, c0 = QC0[kq]; o.matrix_world = Matrix.Translation(R_[j, :3].tolist()) @ q_ @ iq @ Matrix.Translation(-c0)
_dr = np.abs(np.diff(np.concatenate([np.zeros((len(UR), 1)), UR], 1), axis=1)); BR_REF = float(_dr[int(T0 / DT):int(7.5 / DT)].max()) * .8

# ============================================================ 地震台
yel = mat("yel", hexc("#f4b81a"), .5); dark = mat("dark", (.03, .032, .036), .5); steelm = mat("plate", (.40, .42, .44), .36, .85, kind="paint")
bm = bmesh.new(); box(bm, (-1.95, -.95, .16), (1.95, .95, TOP - .02), .02, 2); box(bm, (-1.93, -.93, TOP - .02), (1.93, .93, TOP), .004, 1, 1)
for x in np.arange(-1.7, 1.75, .34):
    for y in (-.8, 0, .8): cyl(bm, (x, y, TOP - .001), (x, y, TOP + .003), .018, seg=12, mi=2)
for q in range(26):
    x0 = -1.93 + q * .149
    if x0 + .13 < 1.93: vs = [bm.verts.new(v) for v in ((x0, -.957, .21), (x0 + .07, -.957, .21), (x0 + .125, -.957, .39), (x0 + .055, -.957, .39))]; bm.faces.new(vs).material_index = 3
for x in (-1.5, 1.5):
    for y in (-.75, .75): box(bm, (x - .22, y - .10, .075), (x + .22, y + .10, .16), .01, 1, 2)
TABLE = ob_from("table", bm, [mat("tblue", hexc("#1d4e6b"), .4, kind="paint", coat=.2), steelm, dark, yel])
bm = bmesh.new()
for y in (-.75, .75): box(bm, (-2.35, y - .05, .02), (2.35, y + .05, .075), .006, 1); box(bm, (-2.4, y - .14, 0), (2.4, y + .14, .022), .004, 1)
ob_from("rails", bm, mat("rail", (.5, .52, .54), .25, .95))
bm = bmesh.new()                          # 油壓致動器：筒固定在反力座，桿子推台面
ROD = None
for y in (-.45, .45): cyl(bm, (2.60, y, .30), (3.5, y, .30), .11, seg=28); cyl(bm, (2.57, y, .30), (2.66, y, .30), .135, seg=28); cyl(bm, (3.0, y, .30), (3.05, y, .30), .13, seg=28)
ob_from("act_body", bm, mat("actred", hexc("#c8321f"), .35, kind="paint", coat=.3), True)
bm = bmesh.new()
for y in (-.45, .45): cyl(bm, (1.95, y, .30), (2.75, y, .30), .055, seg=24); cyl(bm, (1.95, y, .30), (2.03, y, .30), .10, seg=24)
ROD = ob_from("act_rod", bm, mat("chrome", (.75, .76, .78), .12, 1.0), True)
bm = bmesh.new(); box(bm, (3.5, -1.1, 0), (4.4, 1.1, .85), .03, 2); ob_from("act_block", bm, mat("concw", hexc("#a8a49a"), .85, kind="conc"))

# ============================================================ 試驗場
bm = bmesh.new(); box(bm, (-45, -40, -1), (45, 16, 0)); ob_from("ground", bm, mat("yard", hexc("#938e84"), .75, kind="ground"))
bm = bmesh.new()
for x in np.arange(-42, 43, 6.0): box(bm, (x + 2.985, -40, 0), (x + 3.015, 16, .004))
for y in (-13.5, -7.5, -1.9, 4.2, 10): box(bm, (-45, y - .015, 0), (45, y + .015, .004))
ob_from("joints", bm, mat("joint", (.05, .048, .045), .9))
bm = bmesh.new()
for a, b_ in (((-4.9, -2.3), (4.9, -2.3)), ((-4.9, 2.6), (4.9, 2.6))): box(bm, (a[0], a[1] - .06, 0), (b_[0], b_[1] + .06, .02))
box(bm, (-4.96, -2.3, 0), (-4.84, 2.6, .02)); ob_from("lines", bm, yel)
WY = 7.2                                   # 反力牆：大塊混凝土、滿滿的錨孔
bm = bmesh.new()
for r_ in range(2):
    for q in range(-6, 7): box(bm, (q * 2.0 + r_ * .0 - .985, WY, r_ * 1.9 + .02), (q * 2.0 + .985, WY + 1.6, r_ * 1.9 + 1.885), .03, 2)
ob_from("rwall", bm, mat("wallc", hexc("#6f7780"), .85, kind="conc"))
bm = bmesh.new()
for x in np.arange(-12.5, 12.6, .5):
    for z in np.arange(.45, 3.7, .475): cyl(bm, (x, WY - .004, z), (x, WY + .05, z), .055, seg=14)
ob_from("holes", bm, dark)
bm = bmesh.new(); cyl(bm, (-13, WY + .3, 3.8), (13, WY + .3, 3.8), .02)
for x in np.arange(-13, 13.1, 1.3): cyl(bm, (x, WY + .3, 3.75), (x, WY + .3, 4.75), .022, seg=8)
for z in (4.3, 4.75): cyl(bm, (-13, WY + .3, z), (13, WY + .3, z), .02, seg=8)
ob_from("wrail", bm, yel)
def barrier(x, y, rz):
    bm = bmesh.new()
    for sx in (-.95, .95): box(bm, (sx - .03, -.03, 0), (sx + .03, .03, 1.05), .008, 1); box(bm, (sx - .05, -.28, 0), (sx + .05, .28, .04), .008, 1)
    for z in (.55, .9):
        for q in range(8): x0 = -.92 + q * .23; box(bm, (x0, -.02, z), (x0 + .23, .02, z + .16), 0, 1, q % 2)
    o = ob_from("barrier", bm, [mat("bw", (.85, .85, .83), .45), mat("br", hexc("#e23a1c"), .45)]); o.location = (x, y, 0); o.rotation_euler = (0, 0, rz)
barrier(-6.2, 3.2, .15); barrier(-8.4, 3.0, -.1)
# ============================================================ 假人（抬頭、一手指天）
def dummy(loc, yaw, col, point=True):
    bm = bmesh.new()
    def cap(a, b_, r0, r1, mi=0): cyl(bm, a, b_, r0, r1, 20, mi); ball(bm, a, r0, mi); ball(bm, b_, r1, mi)
    for s in (-1, 1):
        cap((0, s * .10, .88), (0, s * .115, .49), .085, .062); cap((0, s * .115, .47), (-.01, s * .12, .10), .062, .045); box(bm, (-.07, s * .12 - .05, 0), (.19, s * .12 + .05, .09), .03, 3, 1)
        if s > 0 and point: cap((0, .22, 1.40), (.17, .30, 1.62), .055, .046); cap((.18, .30, 1.64), (.30, .30, 1.90), .045, .036); ball(bm, (.315, .30, 1.94), .048)
        else: cap((0, s * .22, 1.40), (-.01, s * .27, 1.12), .055, .046); cap((-.01, s * .27, 1.10), (.05, s * .28, .86), .045, .036); ball(bm, (.06, s * .28, .81), .048)
    box(bm, (-.10, -.17, .86), (.10, .17, 1.02), .05, 3, 1); box(bm, (-.115, -.19, 1.03), (.115, .19, 1.47), .07, 4, 2); cap((0, 0, 1.45), (-.02, 0, 1.55), .05, .05, 1)
    ball(bm, (-.03, 0, 1.64), .108, 0, (1.05, .92, 1.12), 28)
    for s in (-1, 1): ball(bm, (.068, s * .042, 1.672), .024, 1, (.6, 1, 1.25), 12)
    def target(c, n, r_):          # 黑白四分校準標
        q_ = Vector(n).to_track_quat("Z", "Y").to_matrix().to_4x4(); m_ = Matrix.Translation(c) @ q_
        for i in range(24):
            a0, a1 = i * math.pi / 12, (i + 1) * math.pi / 12; f = bm.faces.new([bm.verts.new(m_ @ Vector(v)) for v in ((0, 0, 0), (r_ * math.cos(a0), r_ * math.sin(a0), 0), (r_ * math.cos(a1), r_ * math.sin(a1), 0))]); f.material_index = 1 if (i // 6) % 2 else 3
    target((.128, 0, 1.30), (1, 0, 0), .085)
    for s in (-1, 1): target((-.03, s * .112, 1.65), (0, s, .05), .052)
    ob = ob_from("dummy", bm, [mat("dm_y", hexc("#f2c40f"), .45), mat("dm_k", (.02, .02, .022), .5), mat("dm_v" + str(col), hexc(col), .6), mat("dm_w", (.85, .85, .83), .5)], True); ob.location = loc; ob.scale = (1.28, 1.28, 1.04); ob.rotation_euler = (0, 0, yaw); return ob
MAN = dummy((4.4, 5.8, 0), math.pi + .85, "#ff6a1a"); m_ = MAN; m_.scale = (1.12, 1.12, 1.04)
rg = random.Random(3)
def gz(x, y): return -.05
# 樹：松（一圈圈下垂枝葉片）和闊葉（葉片雲），各做一棵再複製
def leafcard(bm, vc, c, n, up, w, h, tone):
    s = n.cross(up); s = s.normalized() if s.length > 1e-4 else Vector((1, 0, 0)); u_ = s.cross(n).normalized()
    f = bm.faces.new([bm.verts.new(c - s * w * .3 - u_ * h * .5), bm.verts.new(c + s * w * .3 - u_ * h * .5), bm.verts.new(c + s * w * .5), bm.verts.new(c + u_ * h * .5), bm.verts.new(c - s * w * .5)])
    for l in f.loops: l[vc] = (tone, tone, tone, 1)
    f.material_index = 1
def pine(seed):
    rd = random.Random(seed); bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc"); H_ = 11.0; cyl(bm, (0, 0, 0), (0, 0, H_ * .95), .24, .03, 8)
    z_ = 1.3
    while z_ < H_ - .15:
        R_ = 2.7 * (1 - z_ / H_) ** .85 + .12; nb = max(5, int(15 * R_ / 2.7) + 4); a0 = rd.uniform(0, 6)
        for q in range(nb):
            a = a0 + 6.283 * q / nb + rd.uniform(-.2, .2); d_ = Vector((math.cos(a), math.sin(a), 0)); L_ = R_ * rd.uniform(.75, 1.12)
            for i in range(int(4 + L_ * 5)):
                t = (i + .5) / int(4 + L_ * 5); c_ = d_ * L_ * t + Vector((0, 0, z_ - .42 * L_ * t * t + rd.uniform(-.06, .06)))
                for s in (-1, 1): sd = Vector((-d_.y, d_.x, 0)) * s; leafcard(bm, vc, c_ + sd * .14 * (1.2 - t), (Vector((0, 0, 1)) + d_ * .5 + sd * rd.uniform(-.4, .6)).normalized(), (sd + d_ * .9).normalized(), .17, .46, .35 + .85 * t * rd.uniform(.7, 1.15))
        z_ += .40
    return ob_from("pine", bm, [mat("bark", hexc("#5a4230"), .9, haze=700), mat("needle", hexc("#2c4d2a"), .75, kind="leaf", haze=700)], data=True)
def oak(seed):
    rd = random.Random(seed); bm = bmesh.new(); vc = bm.loops.layers.float_color.new("vc"); cyl(bm, (0, 0, 0), (.1, 0, 3.4), .34, .2, 9); C_ = []
    for q in range(17):
        a = rd.uniform(0, 6.28); r_ = 2.5 * math.sqrt(rd.random()); c_ = Vector((r_ * math.cos(a), r_ * math.sin(a), 5.0 + rd.uniform(-1.3, 2.3) * (1 - r_ / 4))); C_.append((c_, rd.uniform(1.0, 1.55))); cyl(bm, (.1, 0, 3.0), c_, .10, .03, 5)
    for c_, r_ in C_:
        for i in range(300):
            z_ = rd.uniform(-.75, 1); a = rd.uniform(0, 6.28); s_ = math.sqrt(1 - z_ * z_); d_ = Vector((s_ * math.cos(a), s_ * math.sin(a), z_)); p_ = c_ + d_ * r_ * rd.uniform(.78, 1.08)
            leafcard(bm, vc, p_, (d_ + Vector((rd.uniform(-.7, .7), rd.uniform(-.7, .7), rd.uniform(-.3, .8)))).normalized(), Vector((rd.uniform(-1, 1), rd.uniform(-1, 1), rd.uniform(-1, .4))).normalized(), .24, .34, .5 + .35 * (z_ + .75) + rd.uniform(-.12, .15))
    return ob_from("oak", bm, [M["bark"], mat("oakleaf", hexc("#44682a"), .7, kind="leaf", haze=700)], data=True)
PINES, OAKS = [pine(1), pine(2)], [oak(1), oak(2)]
def tree(x, y, s, kind):
    o = bpy.data.objects.new("tree", rg.choice(PINES if kind else OAKS)); C_W.objects.link(o); o.location = (x, y, gz(x, y) - .1); o.rotation_euler = (0, 0, rg.uniform(0, 6.28)); o.scale = (s * rg.uniform(.9, 1.1), s * rg.uniform(.9, 1.1), s)
bm = bmesh.new(); box(bm, (-300, 16, -1.2), (300, 400, -.06)); ob_from("grass", bm, mat("lawn", hexc("#6f8a3e"), .95, kind="hill", haze=420))
for q in range(64):
    a = q / 63; tree(lerp(-52, 52, a) + rg.uniform(-1, 1), rg.uniform(20, 46), rg.uniform(.75, 1.25), rg.random() < .45)
bm = bmesh.new()                                               # 遠山（兩層）
for ring, (rad, hh, sd) in enumerate(((330, 62, 1), (560, 130, 5))):
    pr = None
    for q in range(161):
        a = 6.283 * q / 160; h_ = hh * (.45 + .3 * math.sin(a * 3 + sd) + .2 * math.sin(a * 7 + sd * 2) + .10 * math.sin(a * 17 + sd) + .05 * math.sin(a * 41)); col_ = [bm.verts.new((r2 * math.cos(a), r2 * math.sin(a), z2)) for r2, z2 in ((rad - 110, -6), (rad - 50, max(0, h_) * .55), (rad, max(4, h_)), (rad + 40, -5))]
        if pr:
            for i in range(3): bm.faces.new((pr[i], col_[i], col_[i + 1], pr[i + 1]))
        pr = col_
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); ob_from("hills", bm, mat("hill", rough=.95, kind="hill", haze=420), True)
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=1, matrix=Matrix.Translation((48, 118, .9)) @ Matrix.Diagonal((46, 34, 1, 1))); ob_from("lake", bm, mat("lake", hexc("#3f7fa8"), .06, coat=.5))
# ============================================================ 光與天空
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; WN, WL = w.node_tree.nodes, w.node_tree.links; bg = next(n for n in WN if n.type == "BACKGROUND")
SUN = Vector(P.get("sun_dir", (.86, .34, -.46))).normalized()
tc = WN.new("ShaderNodeTexCoord"); sp = WN.new("ShaderNodeSeparateXYZ"); WL.new(tc.outputs["Generated"], sp.inputs[0])
cr = WN.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements; e[0].position, e[0].color = 0, (*hexc("#f0e6d6"), 1); e[1].position, e[1].color = .9, (*hexc("#5f9ad2"), 1)
for p_, h_ in ((.10, "#c6dcea"), (.32, "#a0cbea"), (.6, "#78afdf")): cr.color_ramp.elements.new(p_).color = (*hexc(h_), 1)
WL.new(sp.outputs["Z"], cr.inputs["Fac"])
def wm(op, a, b_, cl=False):
    x = WN.new("ShaderNodeMath"); x.operation = op; x.use_clamp = cl
    for i, v in enumerate((a, b_)): (WL.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v))
    return x.outputs[0]
den = wm("ADD", wm("MAXIMUM", sp.outputs["Z"], 0.0), .16); cb = WN.new("ShaderNodeCombineXYZ"); WL.new(wm("DIVIDE", sp.outputs["X"], den), cb.inputs[0]); WL.new(wm("DIVIDE", sp.outputs["Y"], den), cb.inputs[1])
def cloud(off):
    mp = WN.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = off; WL.new(cb.outputs[0], mp.inputs["Vector"]); n_ = WN.new("ShaderNodeTexNoise"); n_.inputs["Scale"].default_value = 1.15; n_.inputs["Detail"].default_value = 9; n_.inputs["Roughness"].default_value = .56; WL.new(mp.outputs[0], n_.inputs["Vector"]); return n_.outputs["Fac"]
S_ = P.get("cloud_off", (3.1, 1.7, 0)); c0_, c1_ = cloud(S_), cloud((S_[0] - .10, S_[1] - .08, 0))
cov = wm("MULTIPLY", wm("MULTIPLY", wm("SUBTRACT", c0_, .52), 8.5, True), wm("MULTIPLY", sp.outputs["Z"], 9, True)); lit = wm("ADD", wm("MULTIPLY", wm("SUBTRACT", c0_, c1_), 5.0), .62, True)
def wmix(f, A, B):
    x = WN.new("ShaderNodeMix"); x.data_type = "RGBA"; WL.new(f, x.inputs["Factor"]); S = [s for s in x.inputs if s.type == "RGBA"]
    for s, v in zip(S, (A, B)): (WL.new(v, s) if hasattr(v, "links") else setattr(s, "default_value", (*v, 1)))
    return next(s for s in x.outputs if s.type == "RGBA")
WL.new(wmix(cov, cr.outputs["Color"], wmix(lit, hexc("#d9dfe8"), (2.1, 1.95, 1.75))), bg.inputs["Color"]); bg.inputs["Strength"].default_value = P.get("world", .58)
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = P.get("sun", 12.5); sun.angle = math.radians(1.0); sun.color = (1, .78, .50)
for k_, v_ in (("use_shadow_jitter", True), ("shadow_filter_radius", 1.5), ("shadow_maximum_resolution", .002)):
    try: setattr(sun, k_, v_)
    except Exception as ex: print("sun", k_, ex)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so); so.rotation_euler = SUN.to_track_quat("-Z", "Y").to_euler()

fl_ = bpy.data.lights.new("fill", "AREA"); fl_.size = 9; fl_.energy = P.get("fill", 240); fl_.color = (1, .90, .78); fl_.use_shadow = False      # 氣球團遮住太陽時，屋子正面不要全黑
flo = bpy.data.objects.new("fill", fl_); sc.collection.objects.link(flo); flo.location = (-5, -13, 7); flo.rotation_euler = (Vector((0, 0, 2)) - flo.location).to_track_quat("-Z", "Y").to_euler()

bl_ = bpy.data.lights.new("bounce", "AREA"); bl_.size = 5; bl_.energy = P.get("bounce", 60); bl_.color = (1, .86, .70); bl_.use_shadow = False      # 地面反射：樓板底面不要死灰
blo = bpy.data.objects.new("bounce", bl_); sc.collection.objects.link(blo); blo.location = (-1.5, -4.5, .15); blo.rotation_euler = (Vector((0, 0, 3.4)) - blo.location).to_track_quat("-Z", "Y").to_euler()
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
PUFF = []                                 # 揚塵：樓板碎塊第一次重摔的地方
rd = random.Random(4); _z = RB[:, :NP_, :3]; _v = np.linalg.norm(np.diff(_z, axis=0), axis=2) * SHZ
for i in range(NP_):
    dv = _v[:-6, i] - _v[6:, i]; j = int(np.argmax(dv))
    g = 0 if _z[j, i, 0] < -2.0 else TOP
    if dv[j] > 1.2 and _z[j, i, 2] < g + .55 and len(PUFF) < 60:
        o = bpy.data.objects.new("puff", ME_D); C_W.objects.link(o); o.visible_shadow = False
        PUFF.append((o, T_H + j / SHZ, Vector((float(_z[j, i, 0]), float(_z[j, i, 1]), max(g, float(_z[j, i, 2]) - .1))), Vector((rd.uniform(-.7, .4), rd.uniform(-.7, .4), rd.uniform(.05, .3))), rd.uniform(.25, .55), rd.uniform(.5, .8)))
def dust_state(t):
    for o, t0, p, d, s, k in PUFF:
        a = t - t0; o.hide_render = not 0 < a < 2.6
        if 0 < a < 2.6: e = 1 - math.exp(-a * 2.6); o.location = p + d * e; o.scale = [.10 + s * e] * 3; o.color = (1, 1, 1, .42 * k * min(1, a / .08) * (1 - s01(a / 2.6)) )

# ============================================================ 時間：輸出秒 U → 物理秒 t
SLOW = P.get("slow", .26); U_R = P.get("u_rew", 16.2); U_ALL = OUT_END / FPS
def rate(t): return lerp(lerp(lerp(1.0, .45, s01((t - (T_H - 1.6)) / .25)), SLOW, s01((t - (T_H - .5)) / .3)), .9, s01((t - (T_H + 1.0)) / .5))
_t = [T0]
for q in range(int(U_R * 600)): _t.append(min(T_END - .02, _t[-1] + rate(_t[-1]) / 600))
_t = np.array(_t); T_LAST = float(_t[-1])
def t_of(U):
    if U <= U_R: return float(np.interp(U * 600, np.arange(len(_t)), _t))
    k = min(1.0, (U - U_R) / (U_ALL - 1 / FPS - U_R)); return T_LAST + (T0 - T_LAST) * (.6 * s01(k) + .4 * k)
def u_of(t): return float(np.interp(t, _t, np.arange(len(_t)) / 600))
# ---------- 相機 ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_end = 1500
def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float); h = np.diff(xs)[:, None]; d = np.diff(ys, axis=0) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; ok = d[i - 1] * d[i] > 0; m[i] = np.where(ok, (w1 + w2) / np.where(ok, w1 / np.where(ok, d[i - 1], 1) + w2 / np.where(ok, d[i], 1), 1), 0)
    m[0], m[-1] = d[0], d[-1]; x = min(max(x, xs[0]), xs[-1]); i = min(len(xs) - 2, int(np.searchsorted(xs, x, "right") - 1)); t = (x - xs[i]) / h[i, 0]; H_ = h[i, 0]
    return (1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * H_ * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * H_ * m[i + 1]
W_ = (-.8, -8.5, 1.35, .12, 0, 3.08, 35)
KC_ = [(0, W_), (1.4, (-.7, -8.3, 1.35, .10, 0, 3.0, 35)), (2.8, (.75, -4.25, 1.66, .90, 0, 1.76, 35)), (4.8, (.86, -4.25, 1.66, .90, 0, 1.80, 35)), (6.0, (-1.45, -4.2, 1.60, -1.08, 0, 1.68, 35)), (8.3, (-1.65, -4.35, 1.50, -1.14, 0, 1.68, 35)),
       (10.0, (-.5, -8.7, 1.2, -.62, 0, 3.0, 35)), (12.4, (-.8, -8.7, 1.1, -.62, 0, 2.95, 35)), (13.6, (-1.3, -8.6, 1.1, -.55, 0, 2.9, 35)), (15.3, (.15, -7.2, 1.1, .12, 0, 2.95, 35)), (16.3, (.3, -6.9, 1.1, .2, 0, 2.95, 35)), (17.9, (-.35, -8.2, 1.3, .14, 0, 3.02, 35)), (U_ALL, W_)]
def pose(U): v = pchip(*zip(*KC_), U); return Vector(v[:3]), Vector(v[3:6]), float(v[6])
def goto(fr):
    U = (fr - 1) / FPS; t = t_of(U) if not P.get("tdbg") else P["tdbg"][int(fr) - 1]; p, g, lens = pose(U if not P.get("tdbg") else 12.0)
    w_ = U * 2 * math.pi / U_ALL; g = g + Vector((math.sin(w_ * 7) + .5 * math.sin(w_ * 19 + 2), 0, .8 * math.sin(w_ * 9 + 1) + .4 * math.sin(w_ * 23))) * .012
    for i in range(3):                    # 落地震動
        a = t - T_IMP[i] if i < len(T_IMP) else -1
        if 0 < a < .8 and U < U_R: g = g + Vector((math.sin(a * 60), 0, math.cos(a * 71))) * .035 * math.exp(-a / .14)
    cam.location = p; cam.rotation_euler = (g - p).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens; cam.data.clip_start = .3
    PAN_A[1] = 0 * s01((U - 2.6) / .5) * (1 - s01((U - 5.0) / .5)); PAN_A[0] = .85 * s01((U - 5.7) / .5) * (1 - s01((U - 8.8) / .5))
    tower_state(t); dust_state(t); return round(U, 2), round(t, 2)
_cz = RB[:, :NP_, 2].mean(1); _first = [T_H + np.argmax(RB[:, [i for i in range(NP_) if PIECES[i][1] == k], 2].min(1) < TOP + .12) / SHZ for k in range(NF)]
T_IMP = sorted(x for x in _first if x > T_H + .01)[:3]

# ---------- 量測 ----------
def win(a, b_): return slice(int(a / DT), int(b_ / DT))
rfL = np.abs(np.sin(THL).sum(1) * HS) * 100; w1 = win(T0, 7.5)
_all = RB[-1, :NP_, :3]; STATS.update(seed=SEED, weak_g=round(float(np.abs(QA[w1]).max() / G), 2), peak_g=round(float(np.abs(QA[:int(T_H / DT)]).max() / G), 2), peak_all_g=round(float(np.abs(QA).max() / G), 2), table_cm=round(float(np.abs(QD).max() * 100), 1),
    sway_plain_cm=round(float(rfL[w1].max()), 1), sway_braced_cm=round(float(np.abs(UR[w1, -1]).max() * 100), 2), sway_braced_max_cm=round(float(np.abs(UR[:, -1]).max() * 100), 2), brace_kg=round(NF * 4 * math.hypot(1, HS) * math.pi * .004 ** 2 * 7850, 1), tower_kg=NF * MF,
    t_h=round(T_H, 2), t_h_out=round(u_of(T_H), 2), imp_out=[round(u_of(x), 2) for x in T_IMP], t_last=round(T_LAST, 2), pieces_down=int((_all[:, 2] < 1.0).sum()), pieces=NP_, reach_left=round(float(_all[:, 0].min()), 2), max_right=round(float(RB[:, :NP_, 0].max()), 2), zmax_end=round(float(_all[:, 2].max()), 2), fall_s=round(float(T_H + np.argmax(_cz < .4 * _cz[0]) / SHZ - T_H), 2))
print("STATS", json.dumps(STATS)); json.dump(STATS, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
if P.get("sim_only"): print("DONE"); sys.exit(0)

# ---------- 渲染設定 ----------
r = sc.render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try: r.engine = eng; break
    except TypeError: pass
for a_, v_ in (("taa_render_samples", P.get("samples", 16)), ("use_raytracing", P.get("raytrace", True)), ("use_shadows", True), ("shadow_ray_count", 1)):
    try: setattr(sc.eevee, a_, v_)
    except Exception as ex: print("eevee", a_, ex)
r.resolution_x, r.resolution_y, r.resolution_percentage = P.get("w", 720), P.get("h", 1280), P.get("pct", 100)
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = P.get("look", "AgX - Punchy")
except TypeError: pass
sc.view_settings.exposure = P.get("exposure", .72); r.use_motion_blur = False      # 慢速升空、60 格輸出，不需要動態模糊
try:
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers"); hs = ng.nodes.new("CompositorNodeHueSat"); gl = ng.nodes.new("CompositorNodeGlare"); go_ = ng.nodes.new("NodeGroupOutput")
    hs.inputs["Saturation"].default_value = P.get("sat", 1.12)
    for k_, v_ in (("Type", "Bloom"), ("Threshold", 1.6), ("Strength", .22), ("Size", .5)): gl.inputs[k_].default_value = v_
    ng.links.new(rl.outputs["Image"], hs.inputs["Image"]); ng.links.new(hs.outputs[0], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], go_.inputs[0]); r.use_compositing = True
except Exception as ex: print("COMP 失敗", ex)
sc.frame_start, sc.frame_end = 1, OUT_END; r.image_settings.file_format = "PNG"
print("BUILD sec", round(time.time() - T00, 1))
if P.get("anim"):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _smooth
    F0, F1 = P.get("frames", [1, OUT_END])
    for i, t in _smooth.out_times(F0, F1, FPS, P.get("out_fps", FPS)):
        path = os.path.join(OUT, f"f{i:04d}.png")
        if os.path.exists(path): continue
        goto(t); r.filepath = path; bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames", [1]):
        sc.frame_set(int(fr)); t_ = time.time(); q = goto(fr); t2 = time.time(); r.filepath = os.path.join(OUT, f"prev_{int(fr):04d}.png"); bpy.ops.render.render(write_still=True)
        print("RENDER", fr, q, "state", round(t2 - t_, 2), "render", round(time.time() - t2, 2), flush=True)
if os.environ.get("FRAMING"):          # framing_check.py 用 frame_set 換格
    _busy = [False]
    def _on(scene, *a):
        if not _busy[0]: goto(scene.frame_current)
    bpy.app.handlers.frame_change_post.append(_on)
    bpy.app.handlers.render_init.append(lambda *a: _busy.__setitem__(0, True))
    for h_ in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel): h_.append(lambda *a: _busy.__setitem__(0, False))
print("DONE")
