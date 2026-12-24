"""用 _craft.py 做的動物（連續的皮＋骨架＋有物理依據的步態）。3D 比較長片直接 import：
    import craft_animals; cat = craft_animals.Cheetah(parent=None); cat.update(t)      # 身體在原點，地面以 cat.speed 往 −Y 捲
也可以自己渲一段試片：Blender -b --factory-startup -noaudio -P craft_animals.py -- cheetah 輸出資料夾 [格數] [寬]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402


def _tube(pts, rad, seg=16, squash=1.):
    """靜止姿勢的一段肉：沿 pts 的粗細變化圓管，兩端封口（之後會重新網格化成一張皮）。"""
    import bmesh
    P = [Vector(p) for p in pts]
    V, F = [], []
    for i, p in enumerate(P):
        d = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
        s = Vector((1, 0, 0))
        u = d.cross(s).normalized()
        V += [tuple(p + (s * math.cos(C.TAU * k / seg) * squash + u * math.sin(C.TAU * k / seg)) * rad[i]) for k in range(seg)]
    for i in range(len(P) - 1):
        F += [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for k in range(seg)]
    F += [tuple(range(seg)), tuple(range((len(P) - 1) * seg, len(P) * seg))]
    me = bpy.data.meshes.new("part")
    me.from_pydata(V, [], F)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("part", me)
    bpy.context.scene.collection.objects.link(o)
    return o


def _ball(c, s, seg=20):
    import bmesh
    me = bpy.data.meshes.new("part")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2 + 2, radius=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * s[0] + c[0], v.co.y * s[1] + c[1], v.co.z * s[2] + c[2]))
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("part", me)
    bpy.context.scene.collection.objects.link(o)
    return o


def _paw(c):
    """四趾腳掌：掌球＋四顆趾頭，不是一顆橢圓。"""
    return [_ball((c.x, c.y, c.z + .020), (.034, .044, .024))] + [_ball((c.x + dx, c.y + .040 - abs(dx) * .45, c.z + .015), (.0125, .024, .016), 14) for dx in (-.026, -.009, .009, .026)]


def _simple(name, col, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*col, 1), rough
    return m


def cheetah_fur():
    """黃褐底、實心黑斑（越靠背越大）、奶油色肚子與腿內側、尾端黑環。花紋跟著靜止座標，不會游走。"""
    m = bpy.data.materials.new("cheetah_fur")
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    at = N.new("ShaderNodeAttribute")
    at.attribute_name = "rest"
    sp = N.new("ShaderNodeSeparateXYZ")
    L.new(at.outputs["Vector"], sp.inputs[0])

    def math_(op, a, c=None, clamp=False):
        n = N.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        for i, v in enumerate((a, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def rng(v, a, z, lo=0., hi=1.):
        n = N.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        for k, x in zip(("From Min", "From Max", "To Min", "To Max"), (a, z, lo, hi)):
            n.inputs[k].default_value = x
        L.new(v, n.inputs["Value"])
        return n.outputs["Result"]

    def mix(f, a, c):
        n = N.new("ShaderNodeMix")
        n.data_type = "RGBA"
        S = [s for s in n.inputs if s.type == "RGBA"]
        L.new(f, n.inputs[0])
        for s, v in zip(S, (a, c)):
            if isinstance(v, tuple):
                s.default_value = (*v, 1)
            else:
                L.new(v, s)
        return next(s for s in n.outputs if s.type == "RGBA")

    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 14, 5
    L.new(at.outputs["Vector"], nz.inputs["Vector"])
    wob = N.new("ShaderNodeVectorMath")
    wob.operation = "MULTIPLY_ADD"
    wob.inputs[1].default_value = (.02, .02, .02)
    L.new(nz.outputs["Color"], wob.inputs[0])
    L.new(at.outputs["Vector"], wob.inputs[2])
    vo = N.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value, vo.inputs["Randomness"].default_value = 19, .72
    L.new(wob.outputs[0], vo.inputs["Vector"])
    y, z = sp.outputs[1], sp.outputs[2]
    size = rng(z, .25, .72, .20, .36)
    spot = rng(math_("SUBTRACT", size, vo.outputs["Distance"]), -.02, .035)
    belly = math_("MULTIPLY", math_("MULTIPLY", rng(z, .58, .63, 1, 0), rng(z, .515, .545)), math_("MULTIPLY", rng(y, -.20, -.10), rng(y, .12, .20, 1, 0)))
    throat = math_("MULTIPLY", rng(y, .40, .48), rng(math_("SUBTRACT", z, math_("MULTIPLY", y, .75)), .335, .375, 1, 0))
    under = math_("MAXIMUM", belly, throat)                                     # 肚子和喉嚨（不含腿，腿上會變成一圈白）
    tan = mix(nz.outputs["Fac"], (.50, .25, .075), (.68, .39, .15))
    base = mix(math_("MULTIPLY", under, .85), tan, (.80, .68, .50))
    spot = math_("MULTIPLY", spot, math_("SUBTRACT", 1., math_("MULTIPLY", under, .9)))
    face = rng(y, .74, .80, 1, 0)
    tail = math_("MULTIPLY", rng(y, -1.0, -.93, 1, 0), rng(math_("SINE", math_("MULTIPLY", y, 58.)), -.1, .1))
    dark = math_("MAXIMUM", math_("MULTIPLY", spot, face), tail)
    L.new(mix(dark, base, (.012, .008, .006)), b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .68
    b.inputs["Sheen Weight"].default_value = .25
    fine = N.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value, fine.inputs["Detail"].default_value = 260, 3
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1, .22, 1)                              # 毛順著身體的方向
    L.new(at.outputs["Vector"], mp.inputs[0])
    L.new(mp.outputs[0], fine.inputs["Vector"])
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .35, .003
    L.new(fine.outputs["Fac"], bp.inputs["Height"])
    L.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


class Cheetah:
    """奔跑的獵豹。步態依據：獵豹有兩段騰空——伸展（脊椎打直、前後腿張開）和收縮（脊椎弓起、四腳收在肚子下）；
    重心上下和身體俯仰都很小，靠脊椎彎曲加大步幅（Kamimura 等 2021／2022）。旋轉式腳序：左後 → 右後 → 右前 → 左前。"""
    speed, freq, duty = 26., 3.6, .105
    PH = {"HL": .0, "HR": .10, "FR": .47, "FL": .57}

    LF = (.29, .30, .10)         # 前腿：上臂、前臂、腳掌
    LH = (.30, .31, .22)          # 後腿：大腿、小腿、蹠骨
    TAIL = [.13] * 6

    def __init__(self, parent=None):
        J = self.joints(None)
        parts = [
            # 軀幹：深胸、細腰、有力的臀
            _tube([(0, -.42, .70), (0, -.36, .705), (0, -.24, .70), (0, -.08, .705), (0, .08, .69), (0, .22, .66), (0, .36, .665), (0, .45, .70)],
                  [.045, .098, .112, .088, .100, .128, .112, .06], 24, .80),
            _tube([(0, .34, .70), (0, .46, .765), (0, .58, .84), (0, .66, .875)], [.105, .092, .078, .066], 20, .88),
            # 頭：小而圓、短吻
            _ball((0, .70, .888), (.076, .094, .080)), _ball((0, .778, .864), (.044, .058, .040)), _ball((0, .752, .846), (.038, .05, .028)),
            _ball((.030, .735, .868), (.030, .036, .028)), _ball((-.030, .735, .868), (.030, .036, .028)),
            _tube([J[f"T{k}"][0] for k in range(6)] + [J["T5"][1]], [.042, .036, .032, .030, .029, .030, .021], 12)]
        for s, q in ((-1, "L"), (1, "R")):
            a, b_, c, d = J["F1" + q][0], J["F1" + q][1], J["F2" + q][1], J["F3" + q][1]
            parts += [_ball((s * .070, .30, .655), (.050, .085, .115)), _tube([a, a.lerp(b_, .5), b_, b_.lerp(c, .35), c, c.lerp(d, .5)], [.066, .054, .042, .039, .029, .030], 14),
                      *_paw(d + Vector((0, -.018, .0)))]
            a, b_, c, d = J["H1" + q][0], J["H1" + q][1], J["H2" + q][1], J["H3" + q][1]
            parts += [_ball((s * .062, -.30, .66), (.056, .105, .12)), _tube([a, a.lerp(b_, .45), b_, b_.lerp(c, .3), b_.lerp(c, .8), c, c.lerp(d, .5), d], [.092, .084, .060, .052, .031, .031, .027, .029], 14),
                      *_paw(d + Vector((0, .012, .0)))]
        self.body, self.arm = C.skin("cheetah", parts, J, cheetah_fur(), .0085, 5)
        self.arm.parent = parent
        black, eye = _simple("cat_black", (.01, .008, .007), .35), _simple("cat_eye", (.55, .24, .02), .08)
        cream = _simple("cat_cream", (.8, .68, .5), .75)
        self.extra = []
        hd = self.arm.data.bones["head"].matrix_local

        def on_head(o, mat):
            o.data.materials.append(mat)
            o.data.transform(hd.inverted())
            o.parent, o.parent_type, o.parent_bone = self.arm, "BONE", "head"
            o.matrix_parent_inverse.identity()
            o.location = (0, -self.arm.data.bones["head"].length, 0)
            self.extra.append(o)
        on_head(_ball((0, .834, .874), (.016, .010, .012)), black)
        for s in (-1, 1):
            on_head(_ball((s * .049, .752, .902), (.0155, .014, .0145)), eye)
            on_head(_ball((s * .053, .762, .903), (.0075, .0065, .0075)), black)
            tear = _tube([(s * .045, .770, .892), (s * .041, .794, .876), (s * .038, .812, .854)], [.005, .006, .0045], 8)   # 淚線
            on_head(tear, black)
            on_head(_ball((s * .058, .668, .960), (.030, .013, .029)), black)                                              # 耳背
            on_head(_ball((s * .056, .678, .958), (.023, .010, .022)), cream)
            on_head(_ball((s * .020, .800, .846), (.022, .026, .017)), cream)                                              # 吻部
        self.sway = [C.Follow(lambda t: self._base_tail(t), hz=5.0 - .55 * k, damp=.42) for k in range(6)]
        self.yaw = [C.Follow(lambda t: .30 * math.sin(t * 3.1) + .12 * math.sin(t * 7.3), hz=3.4 - .35 * k, damp=.4) for k in range(6)]

    def _base_tail(self, t):
        return .22 * C.beat(t * self.freq, .80)

    def update(self, t):
        C.pose(self.arm, self.joints(t))

    def joints(self, t):
        """t＝None：靜止姿勢（建模用）。"""
        J = {}
        V = Vector
        if t is None:
            pel, che, flex = V((0, -.30, .71)), V((0, .30, .70)), 0.
            pitch_p = pitch_c = 0.
        else:
            ph = t * self.freq
            flex = C.beat(ph, .86)                      # 1＝收縮騰空（弓背），−1＝伸展騰空
            bob = .022 * C.beat(ph * 2, .70)            # 每週期兩次騰空
            mid = .655 + bob
            half = .300 - .052 * flex
            pel = V((0, -half - .01, mid + .012 * C.beat(ph, .30)))
            che = V((0, half, mid + .005 * C.beat(ph, .72)))
            pitch_p, pitch_c = .34 * flex + .05, -.26 * flex       # 骨盆和胸腔反向轉，合起來就是脊椎彎曲
        up, fw = V((0, 0, 1)), V((0, 1, 0))
        dp = fw * math.cos(pitch_p) + up * math.sin(pitch_p)
        dc = fw * math.cos(pitch_c) + up * math.sin(pitch_c)
        arch = .055 * (.35 + .65 * flex)
        m1, m2 = pel + dp * .13 + up * arch * .6, che - dc * .13 + up * arch * .6
        J["pelvis"] = (pel - dp * .10, m1)
        J["lumbar"] = (m1, m2)
        J["chest"] = (m2, che + dc * .12)
        # 頭幾乎不動（盯住獵物），脖子吸收胸腔的動作
        nk = che + dc * .10 + up * .045
        hb = V((0, .625, .858)) if t is None else V((0, .625 - .012 * flex, .800 + .30 * (che.z - .655)))
        J["neck"] = (nk, hb)
        J["head"] = (hb, hb + (V((0, .20, .012)) if t is None else V((0, .20, -.022 + .006 * flex))))
        for s, q in ((-1, "L"), (1, "R")):
            sh = che + V((s * .078, 0, 0)) - dc * .015 - up * .055
            hp = pel + V((s * .078, 0, 0)) - dp * .01 - up * .02
            if t is None:
                ft_f, ft_h, on_f, on_h, pf, phh = V((s * .078, .31, .0)), V((s * .078, -.38, .0)), True, True, 0, 0
            else:
                pf, phh = (ph - self.PH["F" + q]) % 1, (ph - self.PH["H" + q]) % 1
                y, z, on_f = C.foot(pf, self.duty, self.speed, self.freq, .28, .29)
                ft_f = V((s * .055, y, z + .012))
                y, z, on_h = C.foot(phh, self.duty, self.speed, self.freq, .27, -.22)
                ft_h = V((s * .060, y, z + .012))
                sh = sh + fw * .16 * math.tanh((ft_f.y - .29) / .5)            # 肩胛跟著前腳滑動，步幅更大
            # 前腿：腳踝角度由「著地→離地→收腿」決定
            swing = 0. if on_f else (pf - self.duty) / (1 - self.duty)
            curl = 0. if t is None else math.sin(math.pi * swing) ** 2
            lean = 0. if t is None else math.tanh((ft_f.y - .29) / .5)
            wrist = ft_f + V((0, -.030 - .050 * curl - .02 * lean, .092 - .085 * curl))
            el, wr = C.ik(sh, wrist, self.LF[0], self.LF[1], V((0, -1, -.1)))
            J["F1" + q], J["F2" + q] = (sh, el), (el, wr)
            J["F3" + q] = (wr, wr + (ft_f - wrist).normalized() * self.LF[2])
            # 後腿：蹠骨先定方向，再解大腿和小腿
            swing = 0. if on_h else (phh - self.duty) / (1 - self.duty)
            tuck = 0. if t is None else math.sin(math.pi * swing) ** 2
            lean = 0. if t is None else math.tanh((ft_h.y + .22) / .5)
            a = math.radians(96 + 26 * lean * (1 - tuck) + 52 * tuck)          # 從 +Y 算起
            hock = ft_h + V((0, math.cos(a), math.sin(a))) * self.LH[2]
            kn, hk = C.ik(hp, hock, self.LH[0], self.LH[1], V((0, 1, .15)))
            J["H1" + q], J["H2" + q] = (hp, kn), (kn, hk)
            J["H3" + q] = (hk, hk + (ft_h - hock).normalized() * self.LH[2])
        p = pel - dp * .13 + up * .015
        for k, L_ in enumerate(self.TAIL):
            if t is None:
                e, w = -.12 - .02 * k, 0.
            else:
                e, w = -.22 + .10 * k + self.sway[k](t) * (.7 + .22 * k), self.yaw[k](t) * (.35 + .22 * k)
            n = p + V((math.sin(w) * math.cos(e), -math.cos(w) * math.cos(e), math.sin(e))) * L_
            J[f"T{k}"] = (p, n)
            p = n
        return J


def _demo(which, out, n, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    a = Cheetah()
    wd = bpy.data.worlds.new("w")
    sc.world = wd
    wd.use_nodes = True
    next(x for x in wd.node_tree.nodes if x.type == "BACKGROUND").inputs[0].default_value = (.16, .22, .34, 1)
    for rot, e, c in (((.75, 0, .9), 3.6, (1, .84, .62)), ((1.15, 0, -2.3), .7, (.65, .78, 1))):
        d = bpy.data.lights.new("s", "SUN")
        d.energy, d.color, d.angle = e, c, .03
        o = bpy.data.objects.new("s", d)
        sc.collection.objects.link(o)
        o.rotation_euler = rot
    me = bpy.data.meshes.new("g")
    me.from_pydata([(-60, -90, 0), (60, -90, 0), (60, 90, 0), (-60, 90, 0)], [], [(0, 1, 2, 3)])
    g = bpy.data.objects.new("ground", me)
    sc.collection.objects.link(g)
    g.data.materials.append(C.paint("soil", (.36, .25, .15), .9, scale=1.4, micro=.5))
    marks = bpy.data.objects.new("marks", bpy.data.meshes.new("k"))
    V = [(x, y, .004) for k in range(-12, 13) for x, y in ((-.9, k), (.9, k), (.9, k + .05), (-.9, k + .05))]
    marks.data.from_pydata(V, [], [tuple(range(i, i + 4)) for i in range(0, len(V), 4)])
    marks.data.materials.append(_simple("mk", (.75, .7, .6), .8))
    sc.collection.objects.link(marks)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 50
    cam.location = (2.75, .75, .95)
    cam.rotation_euler = (Vector((0, 0, .56)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = e
            break
        except TypeError:
            pass
    sc.eevee.taa_render_samples = 16
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)
    for i in range(n):
        t = 2 + i / 60
        a.update(t)
        marks.location.y = -(a.speed * t % 1)
        sc.render.filepath = os.path.join(out, f"f{i:04d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    _demo(av[0], os.path.abspath(av[1]), int(av[2]) if len(av) > 2 else 19, int(av[3]) if len(av) > 3 else 960)
