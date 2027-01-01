"""精細模型＋流暢動作的共用工具（2026-12-24，使用者：「模型再精細一點、動作再流暢一點，下一支要越來越好」）。

場景腳本 `import _craft`，不要每支重寫一次。做法來自看過的教學（references/blender.md「精細與流暢」有來源）：
精細：三層細節（大形 → 面板溝 → 鉚釘小件）、每條邊都倒角＋加權法線、倒角面用「磨損材質」、粗糙度要有變化。
流暢：腳著地時跟地面同速（不滑步）、擺盪腳走半橢圓、脊椎先動四肢跟上、頭穩、尾巴一節一節延遲、翅膀根部先動翼尖慢半拍。
角色用一張連續的皮（重新網格化＋骨架權重），不要用一段一段的管子拼關節。
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

TAU = 2 * math.pi


# ---------------------------------------------------------------- 材質
def paint(name, col, rough=.4, metal=0., coat=0., worn=None, grime=.35, scale=6., micro=.12):
    """有生命的表面：粗糙度大小兩層變化、凹處髒污色差、細微凹凸。worn＝(露出的底色, 比例)：給倒角面用的磨損版。"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tc = N.new("ShaderNodeTexCoord")

    def noise(s, detail=6, r=.6):
        n = N.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = s, detail, r
        L.new(tc.outputs["Object"], n.inputs["Vector"])
        return n.outputs["Fac"]

    def remap(sock, a, z, lo, hi):
        n = N.new("ShaderNodeMapRange")
        for k, v in zip(("From Min", "From Max", "To Min", "To Max"), (a, z, lo, hi)):
            n.inputs[k].default_value = v
        L.new(sock, n.inputs["Value"])
        return n.outputs["Result"]

    def mix(fac, c1, c2):
        n = N.new("ShaderNodeMix")
        n.data_type = "RGBA"
        A = next(s for s in n.inputs if s.name == "A" and s.type == "RGBA")
        B = next(s for s in n.inputs if s.name == "B" and s.type == "RGBA")
        L.new(fac, n.inputs[0])
        for s, c in ((A, c1), (B, c2)):
            if isinstance(c, tuple):
                s.default_value = (*c[:3], 1)
            else:
                L.new(c, s)
        return next(s for s in n.outputs if s.type == "RGBA")

    big, small = noise(scale), noise(scale * 9, 4)
    dirty = tuple(c * (1 - grime) for c in col)
    base = mix(remap(big, .42, .68, 0, 1), col, dirty)
    r = remap(small, .3, .7, max(.03, rough - .12), min(1, rough + .16))
    if worn:
        bare, share = worn
        k = remap(noise(scale * 5, 8, .7), .62 - share * .4, .66 - share * .4, 0, 1)
        base = mix(k, base, bare)
        L.new(remap(k, 0, 1, metal, 1), b.inputs["Metallic"])
    else:
        b.inputs["Metallic"].default_value = metal
    L.new(base, b.inputs["Base Color"])
    L.new(r, b.inputs["Roughness"])
    b.inputs["Coat Weight"].default_value = coat
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = micro, .004
    L.new(small, bp.inputs["Height"])
    L.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


# ---------------------------------------------------------------- 硬表面細節
def finish(o, width, worn=None, segments=2, angle=30):
    """每條硬邊倒角＋加權法線。worn 給材質時，倒角面自動換成那個材質（邊緣磨損，EEVEE 也能用、不會閃）。"""
    for p in o.data.polygons:
        p.use_smooth = True
    b = o.modifiers.new("bevel", "BEVEL")
    b.width, b.segments, b.limit_method, b.angle_limit = width, segments, "ANGLE", math.radians(angle)
    b.use_clamp_overlap, b.harden_normals = True, True
    if worn:
        o.data.materials.append(worn)
        b.material = len(o.data.materials) - 1
    w = o.modifiers.new("wn", "WEIGHTED_NORMAL")
    w.keep_sharp = True
    return o


def panels(o, group, gap, depth, skip=None, even=True):
    """把面分組成面板，組和組之間留溝（depth 要給正值：面板往外浮，溝留在原位；給負值會變成面板下陷、鉚釘浮空）。group(面中心, 法線) → 任何可比較的值；None＝不動。溝的底面用 skip 材質編號。
    曲面收尖或面很細長的外殼給 even=False：等寬內縮在尖角會射出一根根長刺（Alvin 首版）。"""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    G = {}
    for f in bm.faces:
        k = group(f.calc_center_median(), f.normal)
        if k is not None:
            G.setdefault(k, []).append(f)
    n = 0
    for k in sorted(G, key=str):
        faces = [f for f in G[k] if f.is_valid]
        if not faces:
            continue
        r = bmesh.ops.inset_region(bm, faces=faces, thickness=gap, depth=0, use_even_offset=even, use_boundary=True)
        bmesh.ops.inset_region(bm, faces=faces, thickness=depth * .5, depth=depth, use_even_offset=even, use_boundary=True)
        if skip is not None:
            for f in r["faces"]:
                f.material_index = skip
        n += 1
    bm.to_mesh(o.data)
    bm.free()
    return n


def rivets(name, spots, r, mat, parent=None, seg=10):
    """一次做很多顆鉚釘（同一個網格，不拖慢）。spots＝[(位置, 法線)]。圓頂，不是球。"""
    V, F = [], []
    prof = [(1, 0), (.92, .32), (.62, .58), (.2, .68)]
    for p, n in spots:
        q, p = Vector(n).normalized().to_track_quat("Z", "Y").to_matrix(), Vector(p)
        i0 = len(V)
        for rr, h in prof:
            V += [tuple(p + q @ Vector((r * rr * math.cos(TAU * k / seg), r * rr * math.sin(TAU * k / seg), r * h))) for k in range(seg)]
        for j in range(len(prof) - 1):
            F += [(i0 + j * seg + k, i0 + j * seg + (k + 1) % seg, i0 + (j + 1) * seg + (k + 1) % seg, i0 + (j + 1) * seg + k) for k in range(seg)]
        F.append(tuple(i0 + (len(prof) - 1) * seg + k for k in range(seg)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], F)
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    return o


def blend_root(part, body, weight, name="root"):
    """接縫消失：零件根部的法線改用身體的法線（CG Boost、Shieverski 兩支教學同一招：Data Transfer 自訂法線）。
    weight＝每個頂點 0–1（根部 1、往外漸漸 0）。形狀要先插進身體一點，這個函數只騙光影、不補洞。變形後每格自動重算。"""
    g = part.vertex_groups.new(name=name)
    for i, w in enumerate(weight):
        if w > .004:
            g.add([i], min(1., float(w)), "REPLACE")
    m = part.modifiers.new("blend_root", "DATA_TRANSFER")
    m.object, m.use_loop_data, m.data_types_loops = body, True, {"CUSTOM_NORMAL"}
    m.loop_mapping, m.vertex_group = "POLYINTERP_NEAREST", g.name
    return m


def near_weight(part, body, near, far):
    """給 blend_root 用的權重：離身體表面 near 以內 1、far 以外 0，而且兩邊的面要朝同一側。
    扁的零件（尾鰭、背鰭）一定用這個：只照距離根部幾公分給權重，會抓到身體另一面的法線，整塊發黑（鯨尾 12-25）。"""
    from mathutils.bvhtree import BVHTree
    b = BVHTree.FromPolygons([v.co for v in body.data.vertices], [tuple(p.vertices) for p in body.data.polygons])
    out = []
    for v in part.data.vertices:
        co, n, _, d = b.find_nearest(v.co)
        u = min(1., max(0., (far - d) / (far - near)))
        g = min(1., max(0., (n.dot(v.normal) - .15) / .45))
        out.append(u * u * (3 - 2 * u) * g)
    return out


# ---------------------------------------------------------------- 連續的皮
def skin(name, parts, bones, mat, voxel=.012, smooth=6, shape=None):
    """parts：重疊的網格物件（靜止姿勢）→ 合成一張連續的皮，綁到 bones {名: (頭, 尾)}。
    骨頭全部不設父子：每格直接用 pose() 給頭尾的位置，不會有誤差累積。靜止座標存在屬性 rest，花紋用它就不會在身上游走。"""
    sc, vl = bpy.context.scene, bpy.context.view_layer
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    vl.objects.active = parts[0]
    bpy.ops.object.join()
    o = parts[0]
    o.name = name
    for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=voxel)), ("SMOOTH", dict(factor=.5, iterations=smooth))):
        md = o.modifiers.new(kind, kind)
        for k, v in kw.items():
            setattr(md, k, v)
        bpy.ops.object.modifier_apply(modifier=md.name)
    o.data.materials.clear()
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    if shape:                                           # 融合後再推肌肉、溝、皺褶（在靜止姿勢、綁骨架之前）：shape(o)
        shape(o)
    at = o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT")
    at.data.foreach_set("vector", [c for v in o.data.vertices for c in v.co])
    ad = bpy.data.armatures.new(name + "_rig")
    arm = bpy.data.objects.new(name + "_rig", ad)
    sc.collection.objects.link(arm)
    bpy.ops.object.select_all(action="DESELECT")
    vl.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for n, (h, t) in bones.items():
        eb = ad.edit_bones.new(n)
        eb.head, eb.tail = h, t
    bpy.ops.object.mode_set(mode="OBJECT")
    o.select_set(True)
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    left = sum(1 for v in o.data.vertices if not v.groups)
    if left:
        raise RuntimeError(f"{name}：有 {left} 個點沒有骨架權重，骨頭要在身體裡面")
    arm.hide_render = True
    return o, arm


def arrays(o):
    """網格的點和法線（numpy，n×3）。"""
    import numpy as np
    V, N = np.empty(len(o.data.vertices) * 3), np.empty(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get("co", V)
    o.data.vertices.foreach_get("normal", N)
    return V.reshape(-1, 3), N.reshape(-1, 3)


def muscles(V, N, L):
    """融合後的皮上推出肌肉：L＝[(起點, 終點, 半徑, 高度, 溝深比例)]，自動左右對稱（x 取正的寫）。
    每條肌肉中間鼓、旁邊一圈淺溝，相鄰肌肉的溝連起來才讀得出分區；高度給負值就是凹（跟腱前面、眼窩）。回傳新的點。"""
    import numpy as np
    out = np.zeros(len(V))
    Q = V * np.array([1, 1, 1.])
    Q[:, 0] = np.abs(Q[:, 0])
    for a, b, r, amp, groove in L:
        a, b = np.array(a, float), np.array(b, float)
        u = np.clip((Q - a) @ (b - a) / max(1e-9, (b - a) @ (b - a)), 0, 1)
        d = np.linalg.norm(Q - a - u[:, None] * (b - a), axis=1)
        body = np.sin(np.pi * (.12 + .76 * u)) ** .7                       # 兩端細、肌腹粗
        out += amp * body * np.exp(-(d / r) ** 2) - amp * groove * body * np.exp(-((d - 1.55 * r) / (.38 * r)) ** 2)
    return V + N * out[:, None]


def patches(V, N, size, seed=1, wobble=.05):
    """長在體表上的斑塊（長頸鹿、龜甲、裂泥）：照部位給大小 size（每點一個值），撒點後算到最近兩塊的差。
    比在空間裡用 Voronoi 好：腿細斑小、身體大，而且不會隔著身體透到另一側。回傳 (edge 0＝縫, 離中心, 每塊亂數)。"""
    import numpy as np
    rng = np.random.default_rng(seed)
    f = 1 / wobble / 2.2
    W = V + wobble * np.stack([np.sin(V @ rng.normal(size=3) * f + rng.uniform(0, 6)) * np.sin(V @ rng.normal(size=3) * f * 1.7 + rng.uniform(0, 6)) for _ in range(3)], 1)
    C, S, M = [], [], []
    for i in rng.permutation(len(V))[:14000]:
        if not C or (np.linalg.norm(np.array(C) - W[i], axis=1) + .5 * size[i] * (1 - np.array(M) @ N[i]) > size[i]).all():
            C.append(W[i]); S.append(size[i]); M.append(N[i])
    C, S, M = map(np.array, (C, S, M))
    e, c, k = (np.empty(len(V)) for _ in range(3))
    tone = rng.uniform(0, 1, len(C))
    for i in range(0, len(V), 4000):
        j = slice(i, i + 4000)
        D = np.linalg.norm(W[j, None] - C[None], axis=2) / S[None] + .45 * (1 - N[j] @ M.T)
        o = np.argpartition(D, 1, axis=1)[:, :2]
        d = np.take_along_axis(D, o, 1)
        w = d.argmin(1)
        c[j], e[j], k[j] = d.min(1), np.abs(d[:, 0] - d[:, 1]), tone[o[np.arange(len(w)), w]]
    return e, c, k


def pose(arm, joints):
    """joints {骨名: (頭, 尾)}（骨架物件的座標）。長度照靜止骨頭，不拉長。"""
    for n, (h, t) in joints.items():
        pb = arm.pose.bones[n]
        rest = pb.bone.matrix_local
        d = (Vector(t) - Vector(h)).normalized()
        q = (rest.to_3x3() @ Vector((0, 1, 0))).rotation_difference(d)
        pb.matrix_basis = rest.inverted() @ (Matrix.Translation(h) @ q.to_matrix().to_4x4() @ rest.to_3x3().to_4x4())


def ik(a, c, l1, l2, bend):
    """兩段骨頭：回傳中間關節和實際摸得到的末端。bend＝關節往哪邊彎的方向向量。"""
    a, c = Vector(a), Vector(c)
    d = c - a
    L = max(1e-6, d.length)
    top, k = (l1 + l2) * .995, (l1 + l2) * .93          # 快伸直時慢慢煞住：直接夾住會讓膝蓋頓一下
    reach = L if L <= k else k + (top - k) * (1 - math.exp(-(L - k) / (top - k)))
    u = d / L
    c = a + u * reach
    x = (l1 * l1 - l2 * l2 + reach * reach) / (2 * reach)
    h = math.sqrt(max(0, l1 * l1 - x * x))
    p = Vector(bend) - u * Vector(bend).dot(u)
    return a + u * x + p.normalized() * h, c


# ---------------------------------------------------------------- 動作
def foot(phase, duty, speed, freq, lift, mid=0.):
    """一隻腳在一個步態週期裡的 (前後, 高度, 是否著地)。著地時往後的速度＝地面速度（不滑步）；
    擺盪用三次曲線接回來，兩端速度也等於地面速度，所以落地不會頓一下。speed 公尺/秒、freq 步態週期/秒。"""
    p = phase % 1
    half = speed * duty / freq / 2
    if p < duty:
        return mid + half - speed * p / freq, 0., True
    T = (1 - duty) / freq
    u = (p - duty) / (1 - duty)
    v = -speed * T
    h00, h10, h01, h11 = 2 * u**3 - 3 * u * u + 1, u**3 - 2 * u * u + u, -2 * u**3 + 3 * u * u, u**3 - u * u
    y = h00 * -half + h10 * v + h01 * half + h11 * v
    return mid + y, lift * math.sin(math.pi * u) ** 2 * (1.15 - .3 * u), False


def beat(phase, peak=0.):
    """週期訊號：phase＝peak 時是 1，差半圈是 −1。脊椎、起伏都用它，不同部位給不同 peak 就有先後。"""
    return math.cos(TAU * (phase - peak))


def flap(phase, amp=.75, lag=.13, twist=.45, down=.55):
    """拍翅：回傳 (翼根角, 翼尖多出的角, 扭轉)。下拍占 down、比上拍慢；翼尖慢半拍；下拍前緣朝下、上拍前緣朝上。"""
    p = phase % 1
    w = p / down * .5 if p < down else .5 + (p - down) / (1 - down) * .5
    return amp * math.cos(TAU * w), amp * .55 * math.cos(TAU * (w - lag)) - amp * .25, -twist * math.sin(TAU * w)


class Follow:
    """延遲跟隨（尾巴、耳朵、天線、鬆的布）：目標動了，它晚一點才到、還會稍微過頭。
    用時間直接積分，同一格不管從哪裡開始渲都一樣：每次從 t−warm 秒算起。"""

    def __init__(self, target, hz=3., damp=.45, warm=1.2, step=1 / 240):
        self.target, self.w, self.z, self.warm, self.dt = target, TAU * hz, damp, warm, step

    def __call__(self, t):
        n = int(round(self.warm / self.dt))
        s = t - n * self.dt
        x, v = self.target(s), 0.
        for k in range(1, n + 1):
            a = self.w * self.w * (self.target(s + k * self.dt) - x) - 2 * self.z * self.w * v
            v += a * self.dt
            x += v * self.dt
        return x


# ---------------------------------------------------------------- 雜訊與布料皺褶（2026-12-28）
def vnoise(P, freq=1., octaves=4, rough=.5, seed=0):
    """numpy 三維值雜訊，回傳 0–1（平均約 .5）。P＝(…, 3)。拿來推真幾何（樹皮、岩石、皺褶抖動）。"""
    import numpy as np
    P = np.asarray(P, float) * freq + seed * 17.31
    out, amp, tot = np.zeros(P.shape[:-1]), 1., 0.
    for _ in range(octaves):
        i = np.floor(P).astype(np.int64)
        f = P - i
        f = f * f * f * (f * (6 * f - 15) + 10)
        v = 0.
        for c in range(8):
            o = np.array([c & 1, c >> 1 & 1, c >> 2 & 1])
            j = i + o
            h = (j[..., 0] * 374761393 + j[..., 1] * 668265263 + j[..., 2] * 2147483647 % 1274126177 + j[..., 2] * 1103515245) & 0xffffffff
            h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
            h = (h ^ (h >> 16)) & 0xffff
            v = v + h / 65535. * np.prod(np.where(o, f, 1 - f), axis=-1)
        out += amp * v
        tot += amp
        amp *= rough
        P = P * 2.03 + 11.7
    return out / tot


def drop_folds(v, u, K, seed=0, width=1.15, closed=True, late=.35, drift=.5):
    """垂墜褶（pipe／drop fold）：從張力點（u=0）往下掉的一根根圓筒，上面窄而密、往下變寬、有的半路才出現。
    v＝繞身體 0–1、u＝離張力點 0–1。回傳 0–1（1＝褶頂、0＝谷底，谷底是尖的）。
    原理：Marco Bucci「Understanding Every Type Of Clothing Fold」——先找張力點，褶是圓筒，寬窄不一，離張力點越遠越寬越淡。"""
    import numpy as np
    r = np.random.default_rng(seed)
    out = np.zeros(np.broadcast(v, u).shape)
    for k in range(K):
        c, a, w, u0 = (k + .5 + r.uniform(-.32, .32)) / K, r.uniform(.45, 1.), r.uniform(.65, 1.35), r.uniform(-.3, late)
        d1, d2 = r.uniform(-1, 1) * drift / K, r.uniform(0, 6)
        x = v - c - d1 * u - .25 / K * np.sin(u * 5 + d2) * u
        if closed:
            x = (x + .5) % 1 - .5
        x = x / (width * w / K * (.55 + .45 * np.clip(u, 0, 1.4)))
        q = np.clip((u - u0) / .22, 0, 1)
        out = np.maximum(out, a * np.sqrt(np.clip(1 - x * x, 0, 1)) * q * q * (3 - 2 * q))
    return out


def swag_folds(s, h, N=6, seed=0):
    """垂掛褶（diaper fold）：布掛在兩個張力點之間，一層一層往下垂的弧。s＝兩點之間 0–1、h＝往下的距離（兩點連線為 0、最低那條弧的底為 1）。"""
    import numpy as np
    r = np.random.default_rng(seed)
    sag = np.clip(4 * s * (1 - s), 0, 1) ** .8
    q = h / (.12 + .88 * sag)
    ph = q * N + .35 * np.sin(s * 5 + r.uniform(0, 6)) + .2 * np.sin(s * 11 + r.uniform(0, 6))
    return np.abs(np.sin(ph * np.pi)) ** .7 * np.clip(q * 5, 0, 1) * np.clip((1.12 - q) * 5, 0, 1) * (.35 + .65 * sag)


# ---------------------------------------------------------------- 鱗片、毛、細管（2026-12-30，蚊子 craft_mosquito.py）
def _unit(v):
    import numpy as np
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def frames(P):
    """一串點的切線和兩個橫向（平行移動，不會打轉）。"""
    import numpy as np
    T = _unit(np.gradient(P, axis=0))
    n = np.cross(T[0], [0, 0, 1.])
    n = n if np.linalg.norm(n) > .1 else np.cross(T[0], [1., 0, 0])
    N = [n / np.linalg.norm(n)]
    for i in range(1, len(P)):
        v = N[-1] - T[i] * (N[-1] @ T[i])
        N.append(v / np.linalg.norm(v))
    N = np.array(N)
    return T, N, np.cross(T, N)


def tubev(P, R, seg):
    import numpy as np
    T, N, B = frames(P)
    a = np.linspace(0, TAU, seg, endpoint=False)
    return P[:, None] + np.asarray(R)[:, None, None] * (N[:, None] * np.cos(a)[None, :, None] + B[:, None] * np.sin(a)[None, :, None])


def quads(n, seg, o=0, cap=True):
    F = [(o + i * seg + k, o + i * seg + (k + 1) % seg, o + (i + 1) * seg + (k + 1) % seg, o + (i + 1) * seg + k) for i in range(n - 1) for k in range(seg)]
    return F + ([tuple(o + k for k in reversed(range(seg))), tuple(o + (n - 1) * seg + k for k in range(seg))] if cap else [])


LEAF = ([[0, 0], [.35, .8], [.35, -.8], [.75, .95], [.75, -.95], [1., .30], [1., -.30]])     # 沿長度、半寬


def leaves(p, d, n, L, W, lift, curl=.18):
    """很多小葉片（鱗、緣毛）：p 根、d 往哪邊倒、n 表面法線、lift 翹起的角度。回傳 (m, 7, 3)。"""
    import numpy as np
    d = _unit(d - n * np.sum(d * n, -1, keepdims=True))
    s = np.cross(n, d)
    c, z = np.cos(lift)[:, None], np.sin(lift)[:, None]
    f, up = d * c + n * z, n * c - d * z
    u, w = np.array(LEAF).T
    return (p[:, None] + f[:, None] * (u[None] * L[:, None])[..., None] + s[:, None] * (w[None] * W[:, None])[..., None]
            + up[:, None] * ((-curl * u ** 2 - .10 * np.abs(w))[None] * L[:, None] * .5)[..., None])


def leaf_faces(m, o=0):
    b = [(0, 2, 4, 3), (0, 3, 1), (3, 4, 6, 5)]
    return [tuple(o + i * 7 + k for k in f) for i in range(m) for f in b]


def scatter(V, F, n, rng, dens=None):
    """照面積在四邊形網格上撒點：回傳 (點, 法線, 面編號, 雙線性座標)。"""
    import numpy as np
    Q = V[F]
    nn = np.cross(Q[:, 2] - Q[:, 0], Q[:, 3] - Q[:, 1])
    A = np.linalg.norm(nn, axis=1) * (1 if dens is None else dens)
    i = rng.choice(len(F), n, p=A / A.sum())
    s, t = rng.random((2, n))
    w = np.stack([(1 - s) * (1 - t), s * (1 - t), s * t, (1 - s) * t], -1)
    return np.sum(Q[i] * w[..., None], 1), _unit(nn[i]), i, w


# ---------------------------------------------------------------- 手工木樑、鍛鐵、碎石（2026-12-30，投石機 craft_trebuchet.py；船、房子、橋都能用）
import numpy as np  # noqa: E402


def oak(name, new=(.33, .185, .085), old=(.185, .150, .115), dark=(.060, .036, .021), rough=.66):
    """手斧削的舊橡木。座標 rest＝(沿長度, 橫, 橫)＋每根自己的偏移；屬性 end 端面、crack 裂縫、tone 每根深淺、wear 磨亮。
    木紋照教學的順序：先用雜訊扭座標 → 粗紋 → 節疤 → 極長的細刮痕，粗細三層都進凹凸。"""
    import craft_giants as G
    k = G.Nodes(name)
    r, tone, end, crack, wear = k.attr("rest", "Vector"), k.attr("tone"), k.attr("end"), k.attr("crack"), k.attr("wear")

    def stretch(v, s):
        n = k.N.new("ShaderNodeVectorMath")
        n.operation = "MULTIPLY"
        n.inputs[1].default_value = s
        k.L.new(v, n.inputs[0])
        return n.outputs[0]

    def add(a, b):
        n = k.N.new("ShaderNodeVectorMath")
        k.L.new(a, n.inputs[0])
        k.L.new(b, n.inputs[1])
        return n.outputs[0]
    w = k.N.new("ShaderNodeTexNoise")
    w.inputs["Scale"].default_value, w.inputs["Detail"].default_value = 1.0, 3
    k.L.new(stretch(r, (.55, 2.2, 2.2)), w.inputs["Vector"])
    q = add(r, stretch(w.outputs["Color"], (.30, .11, .11)))                                  # 扭過的木紋座標
    big, mid = k.noise(q, 9, 6, .6, (.09, 1, 1)), k.noise(q, 34, 6, .62, (.035, 1, 1))
    fine = k.noise(r, 150, 4, .7, (.012, 1, 1))
    kn = k.N.new("ShaderNodeTexVoronoi")                                                      # 節疤：稀疏的橢圓，紋路繞著它走
    kn.inputs["Scale"].default_value = 1.0
    k.L.new(stretch(q, (.95, 3.1, 3.1)), kn.inputs["Vector"])
    knot = k.rng(kn.outputs["Distance"], .13, .055)
    halo = k.math("MULTIPLY", k.rng(kn.outputs["Distance"], .34, .10), k.math("ADD", .5, k.math("MULTIPLY", k.math("SINE", k.math("MULTIPLY", kn.outputs["Distance"], 95.)), .5)))
    c = k.mix(k.rng(big, .34, .66), new, tuple(x * .56 for x in new))
    c = k.mix(k.rng(k.math("ADD", k.math("MULTIPLY", k.noise(r, 1.3, 6, .65), .7), k.math("MULTIPLY", tone, .5)),   .36, .66, .15, .97), c, k.mix(k.rng(mid, .35, .65), old, tuple(x * .60 for x in old)))
    c = k.mix(k.rng(mid, .50, .70, 0, .62), c, dark)
    c = k.mix(k.math("MULTIPLY", halo, .42), c, dark)
    c = k.mix(k.math("MULTIPLY", knot, .85), c, tuple(x * .55 for x in dark))
    c = k.mix(k.rng(fine, .57, .66, 0, .55), c, tuple(x * .7 for x in dark))
    sp = k.N.new("ShaderNodeSeparateXYZ")                                                     # 端面：年輪＋放射裂
    k.L.new(add(k.attr("ring", "Vector"), stretch(w.outputs["Color"], (.05, .05, .05))), sp.inputs[0])
    rad = k.math("SQRT", k.math("ADD", k.math("POWER", sp.outputs[1], 2.), k.math("POWER", sp.outputs[2], 2.)))
    rg = k.math("ADD", .5, k.math("MULTIPLY", k.math("SINE", k.math("MULTIPLY", rad, 420.)), .5))
    ray = k.rng(k.noise(k.attr("ring", "Vector"), 11, 5, .7), .58, .66)
    ec = k.mix(rg, tuple(x * 1.05 for x in new), tuple(x * .55 for x in new))
    ec = k.mix(k.math("MULTIPLY", ray, .7), ec, dark)
    c = k.mix(end, c, ec)
    c = k.mix(k.math("MULTIPLY", wear, .55), c, tuple(x * 1.05 for x in new))
    c = k.mix(crack, c, (.012, .009, .007))
    ge = k.N.new("ShaderNodeNewGeometry")                                                     # 朝上的面曬成銀灰
    nz = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(ge.outputs["Normal"], nz.inputs[0])
    c = k.mix(k.math("MULTIPLY", k.rng(nz.outputs[2], .35, .95), .34), c, (.35, .325, .29))
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Roughness"], k.math("SUBTRACT", k.rng(mid, .3, .7, rough - .08, rough + .14), k.math("MULTIPLY", wear, .26)))
    k.b.inputs["Specular IOR Level"].default_value = .38
    n = k.bump(big, .35, .012)
    n = k.bump(mid, .55, .006, n)
    n = k.bump(k.math("SUBTRACT", 1., k.rng(fine, .54, .66)), .5, .003, n)
    k.put(k.b.inputs["Normal"], n)
    return k.m


class Timber:
    """很多根手工削的樑放進同一個網格。beam(a, b, 寬, 高) → 這根的座標函數 at(u 公尺, 寬向, 高向)。"""

    def __init__(self, seed=1):
        self.r, self.V, self.F, self.o = np.random.default_rng(seed), [], [], 0
        self.A = {k: [] for k in ("rest", "ring", "tone", "end", "crack", "wear")}

    def beam(self, a, b, w, h, up=(0, 0, 1), w1=None, h1=None, cracks=2, hew=1., step=.10, wear=None, tone=None, round_=.11, bend=0.):
        r = self.r
        a, b = np.array(a, float), np.array(b, float)
        L = np.linalg.norm(b - a)
        d = (b - a) / L
        up = np.array(up, float)
        s = np.cross(up, d)
        s = s / np.linalg.norm(s) if np.linalg.norm(s) > .05 else np.array([0, 1., 0])
        t = np.cross(d, s)
        w1, h1 = w if w1 is None else w1, h if h1 is None else h1
        per = 2 * (w + h)
        base = np.linspace(0, 1, max(16, int(per / .055)), endpoint=False)
        cr = [(r.uniform(.06, .94), r.uniform(-.1, .75), r.uniform(.25, .8), r.uniform(.5, 1.)) for _ in range(cracks if L > .8 else 0)]       # 裂縫：(周長位置, 起點, 長度, 深淺)
        e = .0045 / per
        sx = np.unique(np.concatenate([base] + [[c[0] - 2.6 * e, c[0] - e, c[0], c[0] + e, c[0] + 2.6 * e] for c in cr]))
        n = max(4, int(L / step))
        u = np.linspace(0, 1, n + 1)
        U_, Q = np.meshgrid(u, sx, indexing="ij")
        D = np.zeros_like(U_)
        ck = np.zeros_like(U_)
        off = r.uniform(0, 40, 3)
        for p, u0, ln, dp in cr:
            q = np.clip((U_ - u0) / ln, 0, 1)
            open_ = np.sin(np.pi * q) ** .6 * dp * (.6 + .8 * vnoise(np.stack([U_ * L * 2.2, U_ * 0, U_ * 0], -1), 1, 2, seed=int(p * 99)))
            g = np.exp(-((sx - p) / (.75 * e)) ** 2)[None]
            ck = np.maximum(ck, g * np.clip(open_ * 1.8, 0, 1))
            Q = Q + (vnoise(np.stack([U_ * L * .8, U_ * 0 + p * 50, U_ * 0], -1), 1, 3) - .5) * .05 * np.exp(-((sx - p) / .035) ** 2)[None]
        # 圓角方形的截面（超橢圓），棱角被手斧削得寬窄不一
        A = TAU * (Q + .125)
        k_ = 1 / round_ * (.75 + .5 * vnoise(np.stack([U_ * L * .9, np.cos(A) * .8, np.sin(A) * .8], -1) + off, 1, 2))
        k_ = np.clip(k_, 3.2, 16)
        co, si = np.cos(A), np.sin(A)
        rr = (np.abs(co) ** k_ + np.abs(si) ** k_) ** (-1 / k_)
        W, H = (w + (w1 - w) * U_) / 2, (h + (h1 - h) * U_) / 2
        cell = vnoise(np.stack([U_ * L * 5.2, co * 1.4, si * 1.4], -1) + off, 1, 2)                      # 手斧一刀一刀的淺窩
        D = -hew * .009 * np.abs(np.sin(cell * 9)) + .010 * hew * (vnoise(np.stack([U_ * L * .7, co, si], -1) + off, 1, 2) - .5) - .020 * ck
        y, z = co * rr * W + np.sign(co) * np.abs(co) * D, si * rr * H + np.sign(si) * np.abs(si) * D
        curve = bend * np.sin(np.pi * U_)
        m = len(sx)
        X_ = U_ * L
        X_[0] += .012 * (vnoise(np.stack([y[0] * 9, z[0] * 9, 0 * y[0]], -1) + off) - .5)
        V = a + X_[..., None] * d + y[..., None] * s + (z + curve)[..., None] * t
        lo = np.stack([X_, y, z], -1)
        ringV, F = [V.reshape(-1, 3)], quads(n + 1, m, self.o, False)
        rest, ring = [(lo + off).reshape(-1, 3)], [np.stack([X_ * 0, y + .3 * w * (off[1] / 40 - .5), z + .3 * h], -1).reshape(-1, 3)]
        end, crack = [np.zeros((n + 1) * m)], [ck.ravel()]
        nv = (n + 1) * m
        for j, sg in ((0, -1), (n, 1)):                                                             # 兩個端面：先倒角、再一圈一圈往心縮
            prev = None
            for i, (f, dx) in enumerate(((.965, .008), (.955, .010), (.55, .010), (.12, .009))):
                yy, zz = y[j] * f, z[j] * f
                V2 = a + (X_[j] + sg * dx)[:, None] * d + yy[:, None] * s + (zz + curve[j])[:, None] * t
                ringV.append(V2)
                rest.append(np.stack([X_[j], yy, zz], -1) + off)
                ring.append(np.stack([yy * 0, yy + .3 * w * (off[1] / 40 - .5), zz + .3 * h], -1))
                end.append(np.full(m, 1. if i else .3))
                crack.append(ck[j] * (1 if f > .5 else 0))
                o0, o1 = self.o + (j * m if prev is None else prev), self.o + nv
                F += [((o0 + q, o0 + (q + 1) % m, o1 + (q + 1) % m, o1 + q) if sg > 0 else (o0 + (q + 1) % m, o0 + q, o1 + q, o1 + (q + 1) % m)) for q in range(m)]
                prev = nv
                nv += m
            F.append(tuple(self.o + prev + q for q in (range(m) if sg > 0 else reversed(range(m)))))
        self.V.append(np.concatenate(ringV))
        self.F += F
        self.o += nv
        N_ = nv
        A_ = self.A
        A_["rest"].append(np.concatenate(rest))
        A_["ring"].append(np.concatenate(ring))
        A_["end"].append(np.concatenate(end))
        A_["crack"].append(np.concatenate(crack))
        A_["tone"].append(np.full(N_, r.random() if tone is None else tone))
        wv = np.zeros(N_)
        if wear:
            uu = np.concatenate(rest)[:, 0] - off[0]
            for c_, w_ in wear:
                wv = np.maximum(wv, np.exp(-((uu - c_) / w_) ** 2))
        A_["wear"].append(wv)

        def at(u_, y_=0., z_=0.):
            f = u_ / L
            return a + d * u_ + s * y_ * (w + (w1 - w) * f) / 2 + t * (z_ * (h + (h1 - h) * f) / 2 + bend * math.sin(math.pi * min(1, max(0, f))))
        at.d, at.s, at.t, at.L, at.w, at.h = d, s, t, L, lambda u_: w + (w1 - w) * u_ / L, lambda u_: h + (h1 - h) * u_ / L
        return at

    def make(self, name, mat, parent):
        import craft_sea
        o = craft_sea.mesh(name, np.concatenate(self.V), self.F, mat, parent, rest=False)
        for k, v in self.A.items():
            v = np.concatenate(v)
            o.data.attributes.new(k, "FLOAT_VECTOR" if v.ndim == 2 else "FLOAT", "POINT").data.foreach_set("vector" if v.ndim == 2 else "value", v.astype("f").ravel())
        me = o.data
        n = len(me.polygons)
        me.polygons.foreach_set("use_smooth", np.array([len(p.vertices) == 4 for p in me.polygons]) if n < 1 else [True] * n)
        return o


class Iron:
    """鍛鐵：箍、鉚頭釘、插銷，全部放進一個網格。"""

    def __init__(self):
        self.V, self.F, self.o, self.nails = [], [], 0, []

    def add(self, V, F):
        self.V.append(np.asarray(V, float))
        self.F += [tuple(self.o + i for i in f) for f in F]
        self.o += len(V)

    def band(self, at, u, wide=.075, thick=.012, nails=2):
        """箍住一根樑：圓角方圈，四面各釘幾顆釘。"""
        w, h = at.w(u) / 2 + .004, at.h(u) / 2 + .004
        a = np.linspace(0, TAU, 44, endpoint=False) + TAU / 88
        c, s = np.cos(a), np.sin(a)
        rr = (np.abs(c) ** 9 + np.abs(s) ** 9) ** (-1 / 9)
        prof = [(-wide / 2, 0), (-wide / 2, thick * .7), (-wide / 2 + .005, thick), (wide / 2 - .005, thick), (wide / 2, thick * .7), (wide / 2, 0)]
        p0 = at(u)
        V = np.concatenate([p0 + du * at.d + np.outer(c * rr * (w + e), at.s) + np.outer(s * rr * (h + e), at.t) for du, e in prof])
        self.add(V, quads(len(prof), 44, 0, False))
        for ax, o, hw, hh in ((at.s, at.t, w, h), (at.t, at.s, h, w)):
            for sg in (-1, 1):
                for f in np.linspace(-.6, .6, nails) if nails > 1 else [0]:
                    self.nails.append((p0 + ax * sg * (hw + thick * .8) + o * f * hh, ax * sg))

    def strap(self, P_, n, wide=.07, thick=.012, nails=5):
        """沿折線貼著表面的扁鐵。n＝每點往外的法線。"""
        P_, n = np.array(P_, float), np.array(n, float)
        T = _unit(np.gradient(P_, axis=0))
        n = _unit(n)
        b = np.cross(T, n)
        V = np.stack([P_ + b * x + n * y for x, y in ((-wide / 2, -.004), (-wide / 2, thick * .7), (-wide / 2 + .006, thick), (wide / 2 - .006, thick), (wide / 2, thick * .7), (wide / 2, -.004))], 1).reshape(-1, 3)
        self.add(V, quads(len(P_), 6))
        L = np.linspace(.04, .96, nails) * (len(P_) - 1)
        for x in L:
            i = min(int(x), len(P_) - 2)
            self.nails.append((P_[i] + (P_[i + 1] - P_[i]) * (x - i) + n[i] * thick * .9, n[i]))

    def rod(self, P_, r, seg=14):
        P_ = np.array(P_, float)
        self.add(tubev(P_, np.broadcast_to(r, len(P_)), seg).reshape(-1, 3), quads(len(P_), seg))

    def make(self, name, mat, parent, nail=.017):
        import craft_sea
        o = craft_sea.mesh(name, np.concatenate(self.V), self.F, mat, parent)
        finish(o, .002, None, 1, 40)
        if self.nails:
            rivets(name + "_nails", self.nails, nail, mat, parent, 8)
        return o


def boulders(items, seed=1, seg=20, rough=.30):
    """一堆石頭 [(中心, 半徑)]：球用雜訊推、再削平幾面，不是圓球。"""
    rng = np.random.default_rng(seed)
    u, v = np.meshgrid(np.linspace(0, math.pi, seg // 2 + 2)[1:-1], np.linspace(0, TAU, seg, endpoint=False), indexing="ij")
    D = np.stack([np.sin(u) * np.cos(v), np.sin(u) * np.sin(v), np.cos(u)], -1).reshape(-1, 3)
    n, V, F, R = seg // 2, [], [], []
    for i, (c, r) in enumerate(items):
        q = np.ones(len(D)) * (1 + rough * (vnoise(D * 1.5 + i * 7.1, 1, 3) - .5) * 2)
        for _ in range(7 if rough > .1 else 0):
            nn = _unit(rng.normal(size=3))
            q = np.minimum(q, rng.uniform(.74, .95) / np.maximum(D @ nn, .05))
        W = D * q[:, None] * r * (rng.uniform(.8, 1.15, 3) if rough > .1 else 1)
        F += quads(n, seg, len(D) * i)
        V.append(W + np.array(c))
        R.append(W + i * 3.3)
    return np.concatenate(V), F, np.concatenate(R)


def photon_ring(k, cs, edge, w=1., axis=(0., 0., 1.), beam=.5, flat=.0):
    """黑洞外殼（比黑球大的透明球）上的光子環，照視線算，不是畫在球上的圈。k＝節點工具（math、rng、N、L），cs＝|法線·視線|，
    edge＝黑影邊緣在殼上的 cs，w＝環的粗細倍數，axis＝自轉軸，beam＝轉速（環一側迎面而來變亮、另一側變暗，亮度照都卜勒因子的 3 次方），
    flat＝迎面那一側黑影往裡縮多少（克爾黑洞的 D 形；從自轉軸正上方看自然變回圓）。回傳 (環的亮度, 黑影遮罩, 左右 −1..1)。
    用 flat 時黑球要縮小，黑影改由殼來畫（遮罩＝1 的地方不透明、不發光）。"""
    g = k.N.new("ShaderNodeNewGeometry")
    cr, d = k.N.new("ShaderNodeVectorMath"), k.N.new("ShaderNodeVectorMath")
    cr.operation, d.operation = "CROSS_PRODUCT", "DOT_PRODUCT"
    cr.inputs[0].default_value = axis
    k.L.new(g.outputs["Incoming"], cr.inputs[1])
    k.L.new(cr.outputs["Vector"], d.inputs[0]); k.L.new(g.outputs["Normal"], d.inputs[1])
    s = k.math("MAXIMUM", k.math("MINIMUM", k.math("MULTIPLY", d.outputs["Value"], 1 / math.sqrt(max(1e-4, 1 - edge * edge))), 1.), -1.)
    e2 = k.math("ADD", edge, k.math("MULTIPLY", k.rng(s, 0., 1.), flat)) if flat else edge
    a, b = k.math("SUBTRACT", cs, e2), None
    ring = k.math("MULTIPLY", k.rng(a, -.025 * w, -.007 * w), k.rng(a, .011 * w, -.003 * w))
    ring = k.math("MULTIPLY", ring, k.math("POWER", k.math("ADD", 1., k.math("MULTIPLY", s, beam)), 3.))
    return ring, k.rng(a, -.004 * w, .004 * w), s
