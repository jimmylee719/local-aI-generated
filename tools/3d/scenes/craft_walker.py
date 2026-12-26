"""走去月球的太空人（布料太空衣、腳跟→腳掌滾動的步態、會留下腳印）。長片直接 import：
    import craft_walker as W; a = W.Walker(parent=None); a.update(t)      # +Y 是前進方向，腳底 z=0，單位公尺；路往後退，人留在原點
試片：blender -b --factory-startup -noaudio -P craft_walker.py -- Walker 輸出資料夾 [build|check|still|still02|motion] [寬]

做法（2026-12-26）：軀幹是一張融合的皮（骨盆和胸口兩個座標系線性混合），手腳每格沿關節重新放樣，根部法線接到軀幹。
步態照 Doodley「Animating LEGS (Walk Cycles and Weight)」：接觸→下沉→通過→最高；腳跟先著地、從腳掌剝離；骨盆和胸口反向轉；腳落地前不減速。
布料皺褶＝|sin|（圓的鼓包、尖的谷），不是雜訊起伏。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_diver as D  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_space as X  # noqa: E402
import craft_subs as B  # noqa: E402
import craft_voyage as V_  # noqa: E402
from craft_station import bar, block, drum  # noqa: E402

TAU = C.TAU
ring = B.Bathysphere._ring


def coords(o):
    V = np.empty(len(o.data.vertices) * 3, "f")
    o.data.vertices.foreach_get("co", V)
    return V.reshape(-1, 3).astype(float)


def setco(o, V):
    o.data.vertices.foreach_set("co", np.asarray(V, "f").ravel())
    o.data.update()


def puff(q, sharp=.62):
    """布料的皺褶：鼓起的地方圓、凹下去的地方尖。平均約 0。"""
    return np.abs(np.sin(q)) ** sharp - .70


def fuse(parts, name, voxel, smooth, mat):
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = parts[0]
    o.name = name
    for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=voxel)), ("SMOOTH", dict(factor=.5, iterations=smooth))):
        md = o.modifiers.new(kind, kind)
        for a, v in kw.items():
            setattr(md, a, v)
        bpy.ops.object.modifier_apply(modifier=md.name)
    o.data.materials.clear()
    o.data.materials.append(mat)
    o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    return o


def normals(o):
    N = np.empty(len(o.data.vertices) * 3, "f")
    o.data.vertices.foreach_get("normal", N)
    return N.reshape(-1, 3).astype(float)


def fabric(name, col, dirt=(.20, .19, .18), weave=520., rough=.82, seams=True):
    """太空衣外層布：織紋、車縫線（屬性 seam）、沾到的月塵（屬性 dirt，越靠近靴子越多）。"""
    k = S.Nodes(name)
    p = k.rest()

    def at(nm):
        a = k.N.new("ShaderNodeAttribute")
        a.attribute_name = nm
        return a.outputs["Fac"]
    big = k.noise(p, 4.5, 6, .62)
    c = k.mix(k.ramp(big, .32, .72), col, tuple(x * .84 for x in col))
    blot = k.math("ADD", at("dirt"), k.math("MULTIPLY", k.math("SUBTRACT", k.noise(p, 15, 8, .68), .5), 1.1))
    c = k.mix(k.math("MULTIPLY", k.ramp(blot, .22, .95), .86), c, dirt)
    c = k.mix(at("crease"), c, tuple(x * .50 for x in col))                                       # 皺褶谷底沾灰，遠看才讀得出褶
    c = k.mix(k.math("MULTIPLY", at("band"), .92), c, (.46, .045, .022))
    n = None
    if seams:
        s = at("seam")
        c = k.mix(k.math("MULTIPLY", s, .45), c, tuple(x * .42 for x in col))
        n = k.bump(s, .7, .003)
    k.put(k.b.inputs["Base Color"], c)
    k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, 30, 4), .3, .7, rough - .10, rough + .08))
    k.b.inputs["Sheen Weight"].default_value, k.b.inputs["Sheen Roughness"].default_value = .18, .5
    k.b.inputs["Specular IOR Level"].default_value = .30
    n = k.bump(k.noise(p, 46, 5, .6, .4), .30, .004, n)
    k.put(k.b.inputs["Normal"], k.bump(k.noise(p, weave, 2, .5), .42, .0016, n))
    return k.m


class Walker:
    speed, freq, duty = 1.39, 1.0, .61
    PH = {-1: 0., 1: .5}
    tstill, t0, dt = 2.04, 1.0, .1111
    HIP, L1, L2, UP = .950, .462, .466, .090                        # UP：量過腿要多長才能幾乎伸直，整個身體抬高
    SH, A1, A2 = (.232, -.006, 1.432), .295, .275
    HEEL, BALL, ANK = -.105, .115, (.0, .118)
    C0 = .298                                                          # 腳跟著地時在骨盆前方多遠

    def __init__(self, parent=None, road=True):
        self.root = r = B.empty("walker", parent)
        P = C.paint
        self.M = M = dict(
            suit=fabric("wk_suit", (.60, .59, .555)), canvas=fabric("wk_canvas", (.43, .415, .365), weave=260., rough=.9), grey=fabric("wk_grey", (.175, .180, .195), weave=340.),
            glove=fabric("wk_glove", (.60, .60, .57), weave=300), tip=P("wk_tip", (.10, .17, .27), .55, scale=30, micro=.1),
            rub=P("wk_rub", (.030, .031, .034), .72, scale=24, grime=.4, micro=.3), alu=P("wk_alu", (.72, .73, .75), .26, 1, scale=9),
            red=P("wk_red", (.52, .035, .020), .30, .75, coat=.4, scale=20), blue=P("wk_blue", (.030, .10, .42), .30, .75, coat=.4, scale=20),
            white=P("wk_white", (.70, .70, .69), .20, coat=1., scale=8, grime=.16), dark=P("wk_dark", (.030, .031, .034), .45, scale=14),
            hose=P("wk_hose", (.050, .052, .058), .50, scale=20), strap=fabric("wk_strap", (.27, .265, .24), weave=700, seams=False),
            led=B.glow("wk_led", (.25, .9, 1.), 2.2), orange=P("wk_or", (.72, .19, .025), .5, scale=12))
        self._torso(M, r)
        self.chest = B.empty("chest", r)
        self._helmet(M, self.chest)
        self.pk = B.empty("pack", self.chest)
        self._pack(M, self.pk)
        self._front(M, self.chest)
        self.limb = {}
        for s in (-1, 1):
            for kind in ("arm", "leg"):
                self._limb(kind, s, M, r)
            self._hand(s, M, r)
            self._pocket(s, M, r)
            self._boot(s, M, r)
        if road:
            self._road(M, r)
        self._dust(M, r)
        self.update(0)

    # ---------------------------------------------------------------- 軀幹
    def _torso(self, M, r):
        T = D.sections
        d = S.simple("tmp", (.1, .1, .1), .5)
        parts = [T("t", [((0, -.004, .845), .110, .100, 2.4), ((0, -.006, .91), .176, .142, 2.5), ((0, -.006, .99), .190, .150, 2.6), ((0, .000, 1.08), .182, .142, 2.6), ((0, .004, 1.18), .192, .150, 2.6),
                         ((0, .006, 1.30), .212, .164, 2.7), ((0, .004, 1.41), .212, .160, 2.6), ((0, .000, 1.49), .165, .138, 2.3), ((0, .000, 1.55), .125, .125, 2.1)], d, r)]
        for s in (-1, 1):
            parts += [T("h", [((s * .085, 0, .97), .100, .118, 2.2), ((s * .108, .002, .89), .112, .124, 2.2), ((s * .112, .004, .83), .104, .112, 2.1)], d, r),
                      T("s", [((s * .100, -.004, 1.468), .078, .092, 2), ((s * .160, -.006, 1.456), .080, .092, 2), ((s * .205, -.006, 1.436), .072, .080, 2), ((s * .222, -.006, 1.420), .058, .064, 2)], d, r, 36)]
        o = self.body = fuse(parts, "torso", .0085, 14, M["suit"])
        V, N = coords(o), normals(o)
        x, y, z = V.T
        w = S.fbm(V * [1, 1, .8], 6.5, 3, 3)
        a = np.arctan2(y, x)
        h = .0125 * puff(z * 66 + 2.2 * w + .8 * np.sin(a * 2 + 1)) * np.exp(-((z - 1.075) / .060) ** 2)                    # 腰：一圈圈壓出來的褶
        h += .0105 * puff(z * 40 + 26 * np.abs(x) + 2.4 * w) * np.exp(-((z - .93) / .06) ** 2)                               # 髖：往胯下斜
        h += .0100 * puff(z * 30 - 30 * np.abs(x) + 2.6 * w) * np.exp(-((z - 1.40) / .10) ** 2) * S.smooth(np.abs(x), .06, .16)
        h += .0085 * puff(x * 34 + z * 12 + 3 * w) * S.smooth(z, 1.12, 1.2) * S.smooth(-z, -1.40, -1.30)
        S.paint_attr(o, "crease", .75 * S.smooth(-h, .0015, .0070))
        V = V + N * h[:, None]
        setco(o, V)
        self.V0 = V
        o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", V.astype("f").ravel())
        S.paint_attr(o, "dirt", .05 + .30 * S.smooth(-z, -1.0, -.84))
        line = lambda q, wd=.0032: np.exp(-(q / wd) ** 2)
        S.paint_attr(o, "seam", np.maximum.reduce([line(x) * (y > 0) * S.smooth(z, 1.0, 1.03), line(z - 1.150 - .012 * np.sin(a * 2)), line(np.abs(x) - .150) * (y < 0) * (z > 1.15), line(z - 1.005)]))
        self.w = S.smooth(z, 1.00, 1.24)

    def _surf(self, x, z, side=1):
        """軀幹正面（side=1）或背面在 (x, z) 的 y。"""
        V = self.V0
        k = V[(V[:, 1] * side > .02) & (np.abs(V[:, 0] - x) < .02) & (np.abs(V[:, 2] - z) < .02)]
        return float(np.percentile(k[:, 1], 85 if side > 0 else 15)) if len(k) else side * .15

    # ---------------------------------------------------------------- 頭盔
    def _helmet(self, M, c):
        H = Vector((0, .012, 1.700))
        e = self.head = B.empty("helmet", c, H)
        rx, ry, rz = .158, .176, .170
        nu, nv = 97, 160
        U, W = np.meshgrid(np.linspace(.02, math.pi - .02, nu), np.linspace(0, TAU, nv, endpoint=False), indexing="ij")
        E = np.stack([np.sin(U) * np.sin(W), np.sin(U) * np.cos(W), np.cos(U)], -1).reshape(-1, 3)                       # W=0 朝正面 +Y
        F = np.array([(i * nv + j, (i + 1) * nv + j, (i + 1) * nv + (j + 1) % nv, i * nv + (j + 1) % nv) for i in range(nu - 1) for j in range(nv)])

        def opening(D_, gx=.98, up=.52, dn=.62):                                                                       # 面罩開口：<1 在開口裡
            az, el = np.arctan2(D_[:, 0], D_[:, 1]), np.arcsin(np.clip(D_[:, 2], -1, 1))
            return (np.abs(az / gx) ** 2.6 + np.abs(np.where(el > 0, el / up, el / dn)) ** 2.6) ** (1 / 2.6)
        q = opening(E)
        # 開口邊緣的點吸到開口線上，才不會有鋸齒
        keep = F[(q[F].max(1) > 1.0) & (E[F][:, :, 2].min(1) > -.93)]
        E2 = E.copy()
        for i in np.unique(keep[q[keep] < 1]):
            for _ in range(6):
                az, el = math.atan2(E2[i, 0], E2[i, 1]), math.asin(max(-1, min(1, E2[i, 2])))
                k = 1 / opening(E2[i:i + 1])[0]
                az, el = az * k, el * k
                E2[i] = [math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el)]
        sh = S.mesh("shell", E2 * [rx, ry, rz], [tuple(f) for f in keep], M["white"], e, rest=False)
        m = sh.modifiers.new("t", "SOLIDIFY")
        m.thickness, m.offset = .010, 1.
        k = S.Nodes("wk_visor")                                                                                          # 鍍金面罩：鏡面，邊緣偏橘，有細刮痕和指印
        tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
        # 面罩反射：用反射方向算出「路面、兩條發光路緣、星空」，不靠世界光的燈片（評審：一看就是攝影棚燈）
        k.b.inputs["Base Color"].default_value = (.055, .028, .006, 1)
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Reflection"], sp.inputs[0])
        dn = k.math("MAXIMUM", k.math("MULTIPLY", sp.outputs[2], -1.), .004)
        gx, gy = (k.math("DIVIDE", k.math("MULTIPLY", sp.outputs[a_], 1.68), dn) for a_ in (0, 1))
        on = k.ramp(sp.outputs[2], .004, -.012)
        ag = k.math("ABSOLUTE", gx)
        cb = k.N.new("ShaderNodeCombineXYZ")
        k.L.new(gx, cb.inputs[0]), k.L.new(gy, cb.inputs[1])
        rd = k.math("MULTIPLY", k.ramp(ag, 1.75, 1.70), k.ramp(k.noise(cb.outputs[0], 1.6, 5, .6), .2, .8, .10, .24))
        gl = k.ramp(k.math("ABSOLUTE", k.math("SUBTRACT", ag, 1.66)), k.math("ADD", .10, k.math("MULTIPLY", ag, .02)), .03)
        em = k.math("MULTIPLY", on, k.math("ADD", rd, k.math("MULTIPLY", gl, 1.5)))
        em = k.math("ADD", em, k.math("MULTIPLY", k.ramp(sp.outputs[2], -.02, .55, .055, .0), 1.))
        k.put(k.b.inputs["Emission Color"], (1., .60, .20))
        k.put(k.b.inputs["Emission Strength"], em)
        k.b.inputs["Specular IOR Level"].default_value = .35
        k.put(k.b.inputs["Roughness"], k.ramp(k.noise(tc, 24, 7, .7), .45, .8, .035, .16))
        k.b.inputs["Coat Weight"].default_value = 0.
        S.mesh("visor", E * [rx * .972, ry * .975, rz * .968], [tuple(f) for f in F[(q[F].min(1) < 1.14)]], k.m, e, rest=False)
        A = np.linspace(0, TAU, 121)
        rim = []
        for a in A:
            c_, s_ = math.cos(a), math.sin(a)
            az, el = .98 * np.sign(c_) * abs(c_) ** (2 / 2.6), (.52 if s_ > 0 else .62) * np.sign(s_) * abs(s_) ** (2 / 2.6)
            rim.append((math.cos(el) * math.sin(az) * (rx + .008), math.cos(el) * math.cos(az) * (ry + .008), math.sin(el) * (rz + .008)))
        B.tube("rim", rim, .0062, M["dark"], e, 12)
        B.tube("rim2", [tuple(Vector(p) * 1.028) for p in rim], .0032, M["alu"], e, 8)
        for s in (-1, 1):                                                                                                # 兩側：遮陽片的轉軸、遮陽片
            h = B.empty("hinge", e, (s * (rx + .010), .012, .012), (s, 0, 0))
            C.finish(drum([(-.004, .036), (.009, .036), (.013, .031), (.013, .016), (.020, .015), (.022, .010)], 48, [M["alu"]], h), .0014, None, 2)
            for j in range(6):
                drum([(.012, .0034), (.0155, .0034)], 12, [M["dark"]], B.empty("hs", h, (.0235 * math.cos(j * TAU / 6), .0, .0235 * math.sin(j * TAU / 6))))
            Q = []
            for i in range(15):
                for j in range(9):
                    az, el = s * (.98 + .40 * j / 8), -.40 + .86 * i / 14
                    kk = 1.095 + .016 * math.sin(j / 8 * math.pi)
                    Q.append((math.cos(el) * math.sin(az) * rx * kk, math.cos(el) * math.cos(az) * ry * kk, math.sin(el) * rz * kk))
            p_ = S.mesh("shade", Q, [(i * 9 + j, i * 9 + j + 1, (i + 1) * 9 + j + 1, (i + 1) * 9 + j) for i in range(14) for j in range(8)], M["white"], e, rest=False)
            m = p_.modifiers.new("t", "SOLIDIFY")
            m.thickness, m.offset = .004, 0
            C.finish(p_, .0012, None, 2)
        Q = []                                                                                                           # 額頭上的遮陽片
        for i in range(9):
            for j in range(25):
                az, el = -.62 + 1.24 * j / 24, .50 + .34 * i / 8
                kk = 1.10 + (.05 * (1 - i / 8) ** 2)
                Q.append((math.cos(el) * math.sin(az) * rx * kk, math.cos(el) * math.cos(az) * ry * kk, math.sin(el) * rz * kk))
        p_ = S.mesh("brow", Q, [(i * 25 + j, i * 25 + j + 1, (i + 1) * 25 + j + 1, (i + 1) * 25 + j) for i in range(8) for j in range(24)], M["white"], e, rest=False)
        m = p_.modifiers.new("t", "SOLIDIFY")
        m.thickness, m.offset = .004, 0
        C.finish(p_, .0012, None, 2)
        n = B.empty("neck", c, (0, .004, 1.545), (0, 0, 1))                                                              # 頸環：鋁圈、鎖扣、布領
        C.finish(ring(n, [(-.012, .150), (.006, .154), (.018, .150), (.018, .128), (-.012, .128)], M["alu"], 96), .002, None, 2)
        C.finish(ring(n, [(.020, .140), (.034, .143), (.046, .138), (.046, .120), (.020, .120)], M["red"], 96), .002, None, 2)
        for j in range(12):
            a = TAU * j / 12
            C.finish(block((.153 * math.cos(a), .004, .153 * math.sin(a)), (.018, .012, .010), [M["dark"]], n, .002), .002, None, 1)

    # ---------------------------------------------------------------- 背包
    def _pack(self, M, c):
        T = D.sections
        d = S.simple("tmp", (.1, .1, .1), .5)

        def soft(name, st, seed, amp, mat, vox=.0085):
            o = fuse([T("p", st, d, c, 72, 12)], name, vox, 5, mat)
            V, N = coords(o), normals(o)
            w = S.fbm(V, 5.5, seed, 3)
            E = 1 - np.clip(np.max(np.abs(N), 1), 0, 1)                                                                    # 靠近稜邊皺得多、大面平
            h = amp * (.35 + 2.2 * E) * (puff(V[:, 2] * 34 + 3 * w) * .6 + puff(V[:, 0] * 30 + V[:, 1] * 22 + 3.4 * w + 1) * .7) + amp * .8 * w * .5
            V = V + N * h[:, None]
            setco(o, V)
            o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", V.astype("f").ravel())
            x, y, z = V.T
            zl, zh = z.min(), z.max()
            S.paint_attr(o, "dirt", .05 + .30 * S.smooth(-z, -(zl + .16), -zl))
            ln = lambda q: np.exp(-(q / .0030) ** 2)
            S.paint_attr(o, "seam", np.maximum.reduce([ln(z - zl - .30 * (zh - zl)), ln(np.abs(x) - (x.max() - .045)) * (N[:, 1] < -.5), ln(z - zh + .05)]))
            return o
        Y = -.305
        self.plss = soft("plss", [((0, Y, 1.000), .200, .110, 5), ((0, Y, 1.015), .236, .134, 6), ((0, Y, 1.10), .246, .142, 7), ((0, Y, 1.40), .246, .142, 7), ((0, Y, 1.585), .238, .136, 6), ((0, Y, 1.600), .205, .112, 5)], 5, .0035, M["canvas"])
        soft("ops", [((-.215, Y - .004, 1.690), .076, .086, 5), ((-.200, Y - .004, 1.690), .086, .100, 6), ((.0, Y - .004, 1.692), .088, .102, 6), ((.200, Y - .004, 1.690), .086, .100, 6), ((.215, Y - .004, 1.690), .076, .086, 5)], 9, .0030, M["suit"]) if False else None
        o = soft("ops", [((0, Y + .004, 1.612), .188, .096, 5), ((0, Y + .004, 1.625), .214, .118, 6), ((0, Y + .004, 1.740), .214, .118, 6), ((0, Y + .004, 1.755), .186, .094, 5)], 9, .0030, M["canvas"])
        yb = Y - .146
        pt = B.empty("panel", c, (0, yb, 1.34))                                                                           # 背面的蓋板、標示字、反光條、把手
        C.finish(block((0, -.002, .075), (.330, .012, .205), [M["white"]], pt, .010), .008, None, 3)
        B.hexbolts("pb", [((x, -.008, z), (0, -1, 0), x * 9) for x in (-.150, .150) for z in (-.012, .075, .162)], .0062, .004, M["alu"], pt)
        for body, sz, z in (("384,400 KM", .058, .092), ("TO GO", .046, .032)):
            B.text(body, sz, M["dark"], pt, (0, -.0088, z), (math.pi / 2, 0, 0), .0006)
        C.finish(block((0, -.003, -.120), (.400, .008, .038), [M["orange"]], pt, .003), .003, None, 2)
        C.finish(block((0, -.003, -.180), (.400, .008, .018), [M["alu"]], pt, .003), .003, None, 2)
        for x in (-.10, .10):                                                                                            # 下方兩個接頭、一個表
            q = B.empty("pc", pt, (x, -.004, -.250), (0, -1, 0))
            C.finish(drum([(0, .026), (.010, .026), (.014, .020), (.028, .019), (.032, .014)], 40, [M["blue" if x < 0 else "red"]], q), .0014, None, 2)
        q = B.empty("gauge", pt, (0, -.004, -.250), (0, -1, 0))
        C.finish(drum([(0, .024), (.012, .024), (.012, .020), (.008, .019)], 40, [M["alu"]], q), .0012, None, 2)
        drum([(.006, .0185), (.0085, .0185)], 32, [M["led"]], q)
        for s in (-1, 1):                                                                                                # 側邊扣帶
            for z in (1.13, 1.47):
                B.tube("sb", B.spline([(s * .235, Y - .118, z), (s * .254, Y - .02, z + .004), (s * .250, Y + .11, z), (s * .212, Y + .20, z - .004)], 30), .0052, M["strap"], c, 8)
                C.finish(block((s * .256, Y - .02, z + .004), (.012, .044, .034), [M["alu"]], c, .003), .003, None, 2)
        # 天線：會甩
        self.ant = B.empty("ant", c, (.150, Y + .02, 1.752))
        C.finish(drum([(0, .013), (.018, .013), (.026, .008), (.040, .006)], 24, [M["alu"]], B.empty("ab", self.ant, (0, 0, 0), (0, 0, 1))), .001, None, 1)
        self.whip = B.tube("whip", [(0, 0, .03 + .30 * q) for q in np.linspace(0, 1, 24)], [.0032 - .0014 * q for q in np.linspace(0, 1, 24)], M["dark"], self.ant, 8)
        self.bead = drum([(-.006, .0052), (0, .0070), (.006, .0052)], 16, [M["orange"]], self.ant)
        # 捲起來的睡袋（要走 8.8 年）：扣在背包上方
        roll = B.empty("roll", c, (0, Y + .000, 1.835), (1, 0, 0))
        prof = [(-.225, .030), (-.222, .058), (-.214, .070)] + [(-.205 + .41 * i / 60, .074 + .0035 * math.sin(i * 1.3) + .0025 * math.sin(i * .7 + 1) - .013 * (abs(i - 15) < 2) - .013 * (abs(i - 45) < 2)) for i in range(61)] + [(.214, .070), (.222, .058), (.225, .030)]
        o = drum(prof, 64, [M["orange"]], roll)
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
        for y in (-.1025, .1025):
            C.finish(ring(roll, [(y - .011, .062), (y - .011, .071), (y + .011, .071), (y + .011, .062)], M["dark"], 64), .002, None, 1)
        for s in (-1, 1):
            P_ = [(.013 * a_ / 6.3 * math.cos(a_ * 2.2), s * .2262, .013 * a_ / 6.3 * math.sin(a_ * 2.2)) for a_ in np.linspace(.5, 26, 130)]
            B.tube("spiral", P_, .0018, M["dark"], roll, 6)

    # ---------------------------------------------------------------- 胸前
    def _front(self, M, c):
        T = D.sections
        y0 = self._surf(0, 1.27)
        b = self.rcu = B.empty("rcu", c, (0, y0 + .052, 1.265))
        b.rotation_euler.x = -.16
        C.finish(block((0, 0, 0), (.250, .088, .165), [M["white"]], b, .014), .014, None, 4)
        C.finish(block((0, .046, .012), (.196, .010, .092), [M["dark"]], b, .006), .006, None, 2)
        C.finish(block((-.040, .052, .018), (.092, .006, .056), [M["led"]], b, .002), .002, None, 2)
        B.text("8.8 Y", .034, M["dark"], b, (-.040, .0558, .008), (math.pi / 2, 0, math.pi), .0006)
        for x, z, m in ((.050, .036, "red"), (.050, .000, "white"), (.076, .036, "white"), (.076, .000, "blue")):
            C.finish(drum([(0, .0095), (.010, .0095), (.012, .007)], 20, [M[m]], B.empty("kn", b, (x, .050, z), (0, 1, 0))), .0008, None, 1)
        C.finish(drum([(0, .024), (.008, .024), (.010, .017), (.030, .016), (.033, .011)], 40, [M["alu"]], B.empty("dial", b, (.078, 0, .080), (0, 0, 1))), .0014, None, 2)
        C.finish(block((-.05, .005, .088), (.060, .030, .016), [M["dark"]], b, .003), .003, None, 2)                        # 相機座
        B.hexbolts("rb", [((x, .045, z), (0, 1, 0), x * 7) for x in (-.112, .112) for z in (-.068, .068)], .0062, .004, M["alu"], b)
        for s in (-1, 1):                                                                                                # 背帶：肩膀 → 控制盒
            for (z0, z1), xa, xb in (((1.500, 1.345), .100, .100), ((1.09, 1.195), .150, .100)):
                P_ = []
                for q in np.linspace(0, 1, 14):
                    z = z0 + (z1 - z0) * q
                    x = xa + (xb - xa) * q
                    P_.append((s * x, self._surf(s * x, min(z, 1.49)) - (.030 * (1 - q) ** 3 if z0 > 1.3 else 0) + .010 + .010 * q ** 4, z + (.010 if q == 0 and z0 > 1.3 else 0)))
                P_ = np.array(P_)
                P_[1:-1, 1] = (P_[:-2, 1] + P_[1:-1, 1] + P_[2:, 1]) / 3
                w = .017
                G = np.concatenate([np.array([p + [-w, 0, 0], p + [w, 0, 0], p + [w, .004, 0], p + [-w, .004, 0]]) for p in P_])
                n = len(P_)
                o = S.mesh("belt", G, [(i * 4 + a, i * 4 + (a + 1) % 4, i * 4 + 4 + (a + 1) % 4, i * 4 + 4 + a) for i in range(n - 1) for a in range(4)], M["strap"], c)
                B.bm_fix(o) if hasattr(B, "bm_fix") else None
                C.finish(o, .0012, None, 1)
                p = P_[n // 2]
                C.finish(block((p[0], p[1] + .006, p[2]), (.044, .008, .030), [M["alu"]], c, .003), .003, None, 2)
        # 四個接頭（紅＝出、藍＝進）和波紋管，從胸口繞過腋下接到背包
        for s in (-1, 1):
            for z, m, dz in ((1.400, "red", 0.), (1.318, "blue", -.06)):
                x = s * .148
                y = self._surf(x, z) + .004
                q = B.empty("cn", c, (x, y, z), (s * .38, 1, 0))
                C.finish(drum([(-.012, .031), (.006, .031), (.010, .027), (.020, .027), (.024, .022), (.034, .021)], 48, [M[m]], q), .0014, None, 2)
                C.finish(ring(q, [(.011, .0285), (.011, .0305), (.018, .0305), (.018, .0285)], M["alu"], 48), .0008, None, 1)
                a = Vector((x, y, z)) + Vector((s * .38, 1, 0)).normalized() * .030
                P_ = B.spline([tuple(a), tuple(a + Vector((s * .010, .030, -.020))), (s * (.190 if dz else .182), y - .004, z - .085 + dz * .4), (s * .213, .060, z - .165 + dz * .6), (s * .216, -.060, z - .185 + dz * .6), (s * .222, -.200, z - .165 + dz * .6)], 170)
                rr = [.0135 + .0021 * math.sin(i * 1.55) for i in range(len(P_))]
                B.tube("hose", P_, rr, M["hose"], c, 16)
        # 腰側垂下來的安全繩：扣環接在接頭上，會甩
        self.teth = B.tube("tether", [(0, 0, q) for q in np.linspace(0, 1, 40)], .0042, M["orange"], self.root, 8)
        self.hook = B.empty("hook", self.root)
        B.tube("carab", [(.013 * math.cos(a) * (1 + .15 * math.sin(a)), 0, -.026 - .026 * math.sin(a)) for a in np.linspace(0, TAU, 33)], .0032, M["alu"], self.hook, 8)

    # ---------------------------------------------------------------- 手腳：每格重新放樣
    def _limb(self, kind, s, M, r):
        n, seg = (120, 60)
        self.nl, self.sl = n, seg
        o = S.mesh(kind, np.zeros((n * seg, 3)) + np.random.default_rng(1).normal(size=(n * seg, 3)) * 1e-3, [(i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j) for i in range(n - 1) for j in range(seg)] + [tuple(range((n - 1) * seg, n * seg))], M["suit"], r)
        u, a = np.linspace(0, 1, n), np.linspace(0, TAU, seg, endpoint=False)
        U, A = np.meshgrid(u, a, indexing="ij")
        L = self.A1 + self.A2 if kind == "arm" else self.L1 + self.L2
        R0 = .075 if kind == "arm" else .095
        rest = np.stack([R0 * np.cos(A) + s * 3 + (7 if kind == "arm" else 0), R0 * np.sin(A), U * L], -1).reshape(-1, 3)
        o.data.attributes["rest"].data.foreach_set("vector", rest.astype("f").ravel())
        ln = lambda q, w: np.exp(-(q / w) ** 2)
        if kind == "arm":
            sm = np.maximum.reduce([ln((np.abs((U - .30) * L) - .005), .0018), ln((np.abs((U - .66) * L) - .005), .0018), ln((np.mod(A - .4 + math.pi, TAU) - math.pi) * R0, .0032)])
            dt = .04 + .16 * S.smooth(U, .75, 1)
        else:
            sm = np.maximum.reduce([ln((np.abs((U - .385) * L) - .005), .0018), ln((np.abs((U - .60) * L) - .005), .0018), ln((np.mod(A - (0 if s > 0 else math.pi) + math.pi, TAU) - math.pi) * R0, .0032)])
            dt = .08 + 1.25 * S.smooth(U, .40, .80) + .28 * ln(U - .50, .055) * (np.sin(A) > .2)                                       # 膝蓋跪過
        S.paint_attr(o, "seam", sm.ravel())
        S.paint_attr(o, "dirt", dt.ravel())
        # 皺褶：關節處一圈圈、其他地方斜著繞
        g = np.stack([np.cos(A) * R0, np.sin(A) * R0, U * L], -1).reshape(-1, 3)
        w = S.fbm(g * [1, 1, .7], 8., 11 + s + (5 if kind == "arm" else 0), 3).reshape(n, seg)
        w2 = S.fbm(g + 3, 5., 23 + s, 2).reshape(n, seg)
        J = self.A1 / L if kind == "arm" else self.L1 / L
        J_ = self.A1 / L if kind == "arm" else self.L1 / L
        bd = ln(np.maximum(np.abs((U - (.27 if kind == "arm" else .20)) * L) - .016, 0), .0022)
        S.paint_attr(o, "band", bd.ravel())
        self.limb[kind, s] = dict(o=o, U=U, A=A, L=L, J=J,
            joint=puff((U - J) * L * (92 if kind == "arm" else 74) + 1.1 * w + .9 * np.cos(A)), jw=np.exp(-((U - J) * L / (.075 if kind == "arm" else .090)) ** 2),
            diag=puff(U * L * 46 + (2 * A if s > 0 else -2 * A) + 2.6 * w, .75) * np.clip(.80 + .5 * w2, .45, 1.3), low=w2)
        dd = self.limb[kind, s]
        S.paint_attr(o, "crease", (.8 * np.maximum(dd["jw"] * S.smooth(-dd["joint"], .18, .60), .75 * S.smooth(-dd["diag"], .16, .5) * (1 - dd["jw"]))).ravel())
        X_ = self._pose(kind, s, 0.)
        setco(o, X_[0])
        # 手腳根部不借軀幹的法線（blend_root）：布蓋在外面，會抓到內側變成黑斑；真的太空衣肩和髖本來就有一圈縫

    def _pocket(self, s, M, r):
        """大腿外側的口袋：立體袋身、蓋布、子母扣、插一支筆燈。"""
        e = self.limb["pocket", s] = B.empty("pocket", r)
        o = fuse([D.sections("pk", [((0, 0, -.092), .060, .012, 5), ((0, .004, -.084), .074, .024, 6), ((0, .006, .0), .078, .030, 6), ((0, .003, .080), .074, .022, 6), ((0, 0, .088), .062, .012, 5)], M["suit"], e, 48, 8)], "pocket", .0045, 4, M["suit"])
        V, N = coords(o), normals(o)
        h = .0045 * puff(V[:, 2] * 52 + V[:, 0] * 30 + 2.2 * S.fbm(V, 14, 5 + s, 2))
        S.paint_attr(o, "crease", .6 * S.smooth(-h, .0006, .0025))
        setco(o, V + N * h[:, None])
        o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", V.astype("f").ravel())
        S.paint_attr(o, "dirt", np.full(len(V), .22))
        f = block((0, .031, .058), (.166, .010, .062), [M["strap"]], e, .004)
        C.finish(f, .004, None, 2)
        C.finish(block((0, .038, .034), (.034, .006, .016), [M["alu"]], e, .002), .002, None, 1)
        q = B.empty("pen", e, (.045, .022, .096), (0, 0, 1))
        C.finish(drum([(-.02, .0085), (.030, .0085), (.034, .0105), (.046, .0105), (.048, .008)], 24, [M["orange"]], q), .001, None, 1)

    def _tubeV(self, d, P0, P1, P2, side, prof, bend, amp):
        """沿 P0→P1→P2 放樣：關節用圓弧帶過；bend＝彎的內側擠出更深的褶。side＝關節軸方向。"""
        U, A, L, J = d["U"], d["A"], d["L"], d["J"]
        u = U[:, 0]
        a, b, c = (np.array(p) for p in (P0, P1, P2))
        P = np.where(u[:, None] < J, a + (b - a) * (u / J)[:, None], b + (c - b) * ((u - J) / (1 - J))[:, None])
        ker = np.exp(-(np.arange(-12, 13) / 6.) ** 2)
        ker /= ker.sum()
        Q = np.stack([np.convolve(np.pad(P[:, i], 12, "edge"), ker, "valid") for i in range(3)], -1)
        bl = np.exp(-((u - J) / .13) ** 2)[:, None]
        P = P * (1 - bl) + Q * bl
        T = np.gradient(P, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        X0 = np.array(side) - T * (T @ np.array(side))[:, None]
        X0 /= np.linalg.norm(X0, axis=1, keepdims=True)
        Y0 = np.cross(T, X0)                                                     # 腳：往前；手：往前（關節內側相反）
        if float(np.dot(Y0[len(u) // 2], [0, 1, 0])) < 0:
            Y0 = -Y0
        ca, sa = np.cos(A), np.sin(A)
        R = prof(U, ca, sa)
        ins = .5 - .5 * sa if bend > 0 else .5 + .5 * sa                          # 內側：膝後（−Y）、肘前（＋Y）
        fl = abs(bend)
        h = amp * (d["jw"] * d["joint"] * (.55 + 1.5 * fl * ins) + (1 - .75 * d["jw"]) * d["diag"] * .62) + amp * .5 * d["low"]
        h = h * S.smooth(U, .02, .16)
        out = (1 - ins) * d["jw"] * fl * .010                                       # 關節外側撐開
        G = P[:, None] + X0[:, None] * (ca * (R + h + out))[..., None] + Y0[:, None] * (sa * (R + h + out))[..., None]
        return G.reshape(-1, 3), T, X0, Y0

    # ---------------------------------------------------------------- 步態（數字都是量出來再調的，改了要跑 check）
    def _st(self, p):
        """著地期（p 可以略超出範圍，拿來算兩端速度）：腳踝 y, z、俯仰、腳趾彎。支點一直釘在路面上。"""
        ay, az = self.ANK
        g = self.C0 - self.speed * p / self.freq                                                   # 腳跟的地面位置
        if p < .25:
            th = .40 * (1 - float(S.smooth(p, -.045, .115)))
            y, z = ay - self.HEEL, az
            return g + y * math.cos(th) - z * math.sin(th), y * math.sin(th) + z * math.cos(th), th, 0.
        th = -1.02 * float(S.smooth(p, .30, .715))
        y, z = ay - self.BALL, az
        return g + (self.BALL - self.HEEL) + y * math.cos(th) - z * math.sin(th), y * math.sin(th) + z * math.cos(th), th, -th

    def step(self, s, t):
        p = (t * self.freq + self.PH[s]) % 1
        if p < self.duty:
            return (*self._st(p), True, p)
        e, w = 1e-4, 1 - self.duty
        a, a0 = np.array(self._st(self.duty)), np.array(self._st(self.duty - e))
        b, b1 = np.array(self._st(0.)), np.array(self._st(e))
        va, vb, u = (a - a0) / e * w, (b1 - b) / e * w, (p - self.duty) / w
        h = (2 * u**3 - 3 * u * u + 1) * a + (u**3 - 2 * u * u + u) * va + (-2 * u**3 + 3 * u * u) * b + (u**3 - u * u) * vb
        h[1] += .030 * math.sin(math.pi * u) ** 2                                                   # 靴子厚，抬高一點
        toe = a[3] * (1 - float(S.smooth(u, 0., .55))) - .16 * math.sin(math.pi * u) ** 2
        return h[0], h[1], h[2], toe, False, p

    def frames(self, t):
        """骨盆、胸口的矩陣。身體在單腳中間最高、換腳時最低；骨盆帶著前腳轉，胸口反向、慢一點。"""
        f = t * self.freq + self.PH[1]                                                              # 右腳（+X）的相位
        m = self.duty / 2
        c = lambda q: math.cos(TAU * q)
        z = .024 * c(2 * (f - m)) - .012 + self.UP
        x = .026 * c(f - m)
        yaw, roll = .150 * c(f), .060 * c(f - m + .02)                                                # 右腳往前時骨盆右側往前
        sw = Matrix.Translation((x, .010 * c(2 * (f - .18)), z))
        H = Matrix.Translation((0, 0, self.HIP))
        Mp = sw @ H @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(roll, 4, "Y") @ Matrix.Rotation(-.03, 4, "X") @ H.inverted()
        K = Matrix.Translation((0, 0, 1.12))
        ty, tr = -.185 * c(f - .035), -.036 * c(f - m - .03)
        lean = -.085 - .014 * c(2 * (f - .10))
        Mc = Matrix.Translation((x * .82, .010 * c(2 * (f - .20)), z)) @ K @ Matrix.Rotation(ty, 4, "Z") @ Matrix.Rotation(tr, 4, "Y") @ Matrix.Rotation(lean, 4, "X") @ K.inverted()
        return Mp, Mc

    def joints(self, t):
        """所有關節點（檢查用，也給放樣用）。"""
        Mp, Mc = self.frames(t)
        J = {}
        for s in (-1, 1):
            y, z, th, toe, on, p = self.step(s, t)
            hip, ank = Mp @ Vector((s * .108, 0, self.HIP - .015)), Vector((s * .100, y, z))
            knee, _ = C.ik(hip, ank, self.L1, self.L2, (s * .10, 1, 0))
            J["leg", s] = (hip, knee, ank, th, toe, on, p)
            f = t * self.freq + self.PH[-s]                                                           # 手跟著對側的腳
            al = .36 * math.cos(TAU * (f - .02)) - .02
            fl = .50 + .20 * math.cos(TAU * (f - .09))
            sh = Vector((s * self.SH[0], *self.SH[1:]))
            d1 = Vector((s * .50, math.sin(al), -math.cos(al))).normalized()
            q = al + fl
            d2 = Vector((s * .10, math.sin(q), -math.cos(q))).normalized()
            J["arm", s] = (Mc @ sh, Mc @ (sh + d1 * self.A1), Mc @ (sh + d1 * self.A1 + d2 * self.A2), (Mc.to_3x3() @ d2).normalized(), fl)
        return Mp, Mc, J

    def _pose(self, kind, s, t, J=None):
        J = J or self.joints(t)[2]
        d = self.limb[kind, s]
        k = J[kind, s]
        if kind == "leg":
            hip, knee, ank = k[:3]
            top = hip + (hip - knee).normalized() * .055
            v = (knee - hip).cross(ank - knee)
            side = Vector((1, 0, 0))
            bend = 1 - max(-1, min(1, (knee - hip).normalized().dot((ank - knee).normalized())))
            R = S.curve([0, .06, .16, .32, .46, .52, .60, .70, .79, .86, 1.], [.050, .098, .113, .103, .090, .088, .088, .092, .082, .058, .044])

            def prof(U, ca, sa):
                calf = .010 * np.exp(-((U - .68) / .10) ** 2) * (.5 - .5 * sa)
                return R(U) * (1 + .06 * sa * (U < .3)) + calf
            return self._tubeV(d, top, knee, ank, side, prof, min(1., bend * 2.2) + .05, .0125)
        sh, el, wr = k[:3]
        top = sh - (el - sh).normalized() * .034 + Vector((-s * .052, 0, .004))
        R = S.curve([0, .06, .16, .34, .50, .58, .72, .90, 1.], [.062, .090, .0960, .0830, .0745, .0745, .0720, .0590, .0500])
        bend = 1 - max(-1, min(1, (el - sh).normalized().dot((wr - el).normalized())))
        return self._tubeV(d, top, el, wr, Vector((1, 0, 0)), lambda U, ca, sa: R(U), -(min(1., bend * 2.6) + .05), .0108)

    # ---------------------------------------------------------------- 手套
    def _hand(self, s, M, r):
        """放鬆的手套：局部 −Z 是手指方向、手心朝身體（−s·X）、+Y 是大拇指那側。指尖是藍色矽膠。"""
        e = self.limb["hand", s] = B.empty("hand", r)
        T = D.sections
        d = S.simple("tmp", (.1, .1, .1), .5)
        q = -s
        parts = [T("palm", [((0, 0, .010), .040, .034, 2.2), ((0, .002, -.030), .037, .043, 2.4), ((q * .002, .002, -.070), .031, .052, 2.6), ((q * .004, .000, -.102), .027, .050, 2.6), ((q * .006, -.002, -.118), .020, .043, 2.3)], d, e, 40, 8)]
        tips = []
        for i, (y, rr, ln, cv) in enumerate(((.036, .0150, .92, .75), (.012, .0155, 1.02, .85), (-.012, .0150, .98, .98), (-.035, .0135, .80, 1.12))):
            P_, a, p = [], .20 + .06 * i, np.array([q * .004, y, -.096])
            for j in range(26):
                P_.append(p.copy())
                p = p + np.array([q * math.sin(a), -.03 * (y > 0) + .02 * (y < 0), -math.cos(a)]) * (.100 * ln / 25)
                a += cv * 1.25 / 25
            w = np.linspace(0, 1, 26)
            R = rr * (1 - .10 * w + .07 * np.cos(w * TAU * 2.5)) * np.sqrt(np.maximum(.06, 1 - np.maximum(0, (w - .88) / .125) ** 2))
            parts.append(B.tube("f", P_, list(R), d, e, 16))
            tips.append((P_[17:], list(R[17:] + .0012)))
        P_ = B.spline([(0, .030, -.020), (q * .010, .058, -.044), (q * .022, .072, -.074), (q * .034, .072, -.104)], 26)
        w = np.linspace(0, 1, 26)
        R = (.0190 - .003 * w) * np.sqrt(np.maximum(.06, 1 - np.maximum(0, (w - .86) / .145) ** 2))
        parts.append(B.tube("th", P_, list(R), d, e, 16))
        tips.append((P_[17:], list(R[17:] + .0012)))
        o = fuse(parts, "glove", .0030, 5, M["glove"])
        V, N = coords(o), normals(o)
        h = .0016 * puff(V[:, 2] * 150 + 2 * S.fbm(V, 26, 4, 2)) * S.smooth(V[:, 2], -.150, -.120)
        setco(o, V + N * h[:, None])
        o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", V.astype("f").ravel())
        S.paint_attr(o, "dirt", .12 + .3 * S.smooth(-V[:, 2], .08, .18))
        S.paint_attr(o, "seam", np.exp(-((V[:, 2] + .020) / .0025) ** 2))
        for P_, R in tips:
            B.tube("tip", P_, R, M["tip"], e, 18)
        w = B.empty("wr", e, (0, 0, 0), (0, 0, 1))                                                                      # 腕環
        C.finish(ring(w, [(.010, .046), (.014, .0545), (.026, .0545), (.030, .0505), (.030, .044)], M["red" if s > 0 else "blue"], 64), .0014, None, 2)
        C.finish(ring(w, [(.031, .046), (.033, .0535), (.044, .0535), (.046, .046)], M["alu"], 64), .0012, None, 2)
        for j in range(8):
            a = TAU * j / 8
            block((.0545 * math.cos(a), .0385, .0545 * math.sin(a)), (.009, .008, .009), [M["dark"]], w, .0015)
        if s < 0:                                                                                                      # 左腕：里程本
            q = B.empty("book", e, (s * .062, .004, .090))
            q.rotation_euler = (0, s * -.10, 0)
            C.finish(block((0, 0, 0), (.010, .080, .100), [M["white"]], q, .002), .002, None, 2)
            for j in range(5):
                block((s * .0056, 0, .030 - j * .014), (.0008, .056 - .012 * (j % 3), .0035), [M["dark"]], q, .0002)
            B.tube("coil", [(.004 * math.cos(a), -.036 + .072 * i / 90, .050 + .004 * math.sin(a)) for i, a in enumerate(np.linspace(0, TAU * 12, 91))], .0010, M["alu"], q, 6)

    # ---------------------------------------------------------------- 靴子
    def _boot(self, s, M, r):
        """月面套靴：織布鞋面、矽膠鞋底和橫向凸條、鞋帶扣；鞋底在腳掌處會彎。局部原點在腳踝正下方的路面。"""
        e = B.empty("boot", r)
        T = D.sections
        d = S.simple("tmp", (.1, .1, .1), .5)
        up = fuse([T("a", [((0, -.080, .062), .046, .034, 2.4), ((0, -.066, .070), .055, .045, 2.5), ((0, .000, .078), .059, .052, 2.6), ((0, .070, .070), .064, .044, 2.6), ((0, .130, .058), .065, .032, 2.7), ((0, .180, .052), .056, .025, 2.6), ((0, .200, .050), .040, .017, 2.4)], d, e, 48, 8),
                   T("b", [((0, -.006, .060), .056, .070, 2.2), ((0, -.006, .115), .061, .073, 2.2), ((0, -.002, .170), .070, .080, 2.1), ((0, .002, .225), .083, .091, 2.05), ((0, .002, .246), .080, .088, 2.05)], d, e, 48, 8)], "upper", .0055, 8, M["grey"])
        V, N = coords(up), normals(up)
        w = S.fbm(V, 11, 6 + s, 3)
        h = .0036 * puff(V[:, 2] * 60 + V[:, 1] * 40 + 2 * w) * np.exp(-((V[:, 2] - .125) / .035) ** 2) + .0022 * puff(V[:, 1] * 74 + 2.2 * w) * S.smooth(V[:, 1], .04, .08) * (N[:, 2] > .1) + .0030 * puff(V[:, 2] * 44 + 3 * w) * S.smooth(V[:, 2], .16, .20)
        V = V + N * h[:, None]
        setco(up, V)
        up.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", V.astype("f").ravel())
        S.paint_attr(up, "dirt", .62 + .60 * S.smooth(-V[:, 2], -.24, -.05))
        S.paint_attr(up, "seam", np.maximum.reduce([np.exp(-((V[:, 2] - .175) / .003) ** 2), np.exp(-((V[:, 1] - .128 + 6 * V[:, 0] ** 2) / .0032) ** 2) * (V[:, 2] < .12), np.exp(-(V[:, 0] / .003) ** 2) * (V[:, 1] < -.03), np.exp(-((V[:, 1] + .035 - .25 * (V[:, 2] - .05)) / .003) ** 2) * (V[:, 2] < .15)]))      # 鞋頭片、後跟片、後中縫
        # 鞋底：外形線往上收兩階，底下一條條橫紋（側面看得到）
        Y = np.linspace(0, 1, 60)
        yy = -.112 + .332 * (1 - np.cos(Y * math.pi)) / 2
        hw = S.curve([-.112, -.100, -.06, .02, .11, .165, .205, .220], [.004, .036, .054, .053, .069, .066, .038, .004])(yy)
        out = [(hw[i], yy[i]) for i in range(60)] + [(-hw[i], yy[i]) for i in range(58, 0, -1)]
        lv = [(.000, .93), (.004, 1.0), (.018, 1.0), (.021, .965), (.027, .965), (.030, 1.0), (.043, 1.0), (.048, .95)]
        n = len(out)
        V = [(x * f, .05 + (y - .05) * (f if f > .95 else f), z) for z, f in lv for x, y in out]
        F = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(lv) - 1) for j in range(n)] + [tuple(reversed(range(n))), tuple(range((len(lv) - 1) * n, len(lv) * n))]
        so = S.mesh("sole", V, F, M["rub"], e, rest=False)
        so.data.set_sharp_from_angle(angle=.6)
        self.tread = []
        objs = [up, so]
        for i in range(13):
            y = -.092 + i * .0235
            w_ = float(np.interp(y, yy, hw)) * 2 * .985
            objs.append(S.mesh("rib", [(x, y + b, z) for z in (-.007, .002) for b in (-.0062, .0062) for x in np.linspace(-w_ / 2, w_ / 2, 5)],
                               [(k, k + 1, k + 6, k + 5) for k in range(4)] + [(10 + k, 15 + k, 16 + k, 11 + k) for k in range(4)] + [(k, 10 + k, 11 + k, k + 1) for k in range(4)] + [(5 + k, 6 + k, 16 + k, 15 + k) for k in range(4)] + [(0, 5, 15, 10), (4, 14, 19, 9)], M["rub"], e, rest=False))
        for y, z, wx in ((.060, .1135, .064), (.018, .1360, .060)):                                                        # 兩條扣帶
            P_ = [(wx * 1.03 * math.cos(a), y - .010 * math.sin(a), .050 + (z - .050) * math.sin(a) ** .8) for a in np.linspace(.02, math.pi - .02, 40)]
            for q in (-.0085, -.0043, 0, .0043, .0085):
                objs.append(B.tube("st", [(a, b + q, c_) for a, b, c_ in P_], .0040, M["strap"], e, 8))
            objs.append(block((s * wx * .86, y, .088), (.012, .030, .024), [M["alu"]], e, .003))
        for o in objs:                                                                                                    # 全部變成純網格，之後一起彎
            for md in list(o.modifiers):
                o.modifiers.remove(md)
        self.limb["boot", s] = dict(e=e, items=[(o, coords(o)) for o in objs])

    def _bendboot(self, s, th, toe, ank, shank=0., lean=0.):
        d = self.limb["boot", s]
        c, sn = math.cos(th), math.sin(th)
        for o, V in d["items"]:
            y, z = V[:, 1], V[:, 2]
            a = toe * S.smooth(y, self.BALL - .035, self.BALL + .035)
            k = self.BALL
            dy, dz = y - k, z
            y1, z1 = np.where(y > k - .035, k + dy * np.cos(a) - dz * np.sin(a), y), np.where(y > k - .035, dy * np.sin(a) + dz * np.cos(a), z)
            y1, z1 = y1 - self.ANK[0], z1 - self.ANK[1]
            w = S.smooth(z1, -.040, .050) * S.smooth(-y, -.10, -.05)                                  # 靴筒跟著小腿倒，不是跟著鞋底
            cs, ss = np.cos(shank * w), np.sin(shank * w)
            y1, z1 = y1 * cs - z1 * ss, y1 * ss + z1 * cs
            setco(o, np.stack([V[:, 0] + ank.x + lean * np.maximum(z1, 0) * w, ank.y + y1 * c - z1 * sn, ank.z + y1 * sn + z1 * c], -1))

    # ---------------------------------------------------------------- 路、腳印、揚起的塵
    def _road(self, M, r):
        """發光路緣的月塵路：人留在原點，路往後退（不繞回，花紋不會跳）。"""
        self.road = e = B.empty("road", r)
        k = S.Nodes("wk_road")
        tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
        c = k.mix(k.ramp(k.noise(tc, .9, 7, .62), .34, .68), (.125, .120, .114), (.205, .198, .188))
        c = k.mix(k.ramp(k.noise(tc, 34, 5, .7), .52, .78, 0, .6), c, (.070, .067, .064))
        k.put(k.b.inputs["Base Color"], c)
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = 1., .08
        n = k.bump(k.noise(tc, 5.5, 7, .62), .55, .035)
        n = k.bump(k.noise(tc, 40, 6, .68), .55, .008, n)
        k.put(k.b.inputs["Normal"], k.bump(k.noise(tc, 210, 3, .6), .5, .0018, n))
        self.reg = k.m
        W, y0, y1 = 1.55, -34., 74.
        rng = np.random.default_rng(12)
        ny, nx = 1400, 63
        yy, xx = np.linspace(y0, y1, ny), np.linspace(-W, W, nx)
        G = np.stack(np.meshgrid(xx, yy), -1).reshape(-1, 2)
        P3 = np.c_[G, np.zeros(len(G))]
        z = self._ground(G[:, 0], G[:, 1]) - .05 * (np.abs(G[:, 0]) < .222) + .05 * S.smooth(np.abs(G[:, 0]), 1.15, 1.55)
        S.mesh("bed", np.c_[G, z], [(i * nx + j, i * nx + j + 1, (i + 1) * nx + j + 1, (i + 1) * nx + j) for i in range(ny - 1) for j in range(nx - 1)], k.m, e, rest=False)
        glow = B.glow("wk_path", (.30, .70, 1.), 5.)
        edge = C.paint("wk_edge", (.34, .35, .37), .42, .6, scale=2., grime=.3)
        L = y1 - y0
        for s in (-1, 1):
            q = int(L / 3)
            for i in range(q):
                y = y0 + (i + .5) * 3
                C.finish(block((s * (W + .10), y, -.045), (.20, 2.975, .20), [edge], e, .016), .016, None, 3)
                if abs(y - 12) < 30:
                    B.hexbolts("kb", [((s * (W + .10), y + d, .056), (0, 0, 1), d) for d in (-1.36, 1.36)], .015, .010, M["alu"], e)
            block((s * (W + .10), (y0 + y1) / 2, .058), (.040, L, .012), [glow], e, .002)
            block((s * (W + .215), (y0 + y1) / 2, -.03), (.012, L, .040), [glow], e, .002)
        for i in range(24):                                                                                              # 里程樁：左右輪流，掠過去才看得出在走
            y, s = -30 + i * 4.2, (-1 if i % 2 else 1)
            p = B.empty("post", e, (s * (W + .34), y, 0))
            C.finish(drum([(-.12, .030), (.62, .030), (.64, .024)], 24, [edge], B.empty("pp", p, (0, 0, 0), (0, 0, 1))), .003, None, 2)
            C.finish(drum([(.645, .024), (.705, .024), (.715, .017)], 24, [glow], B.empty("pl", p, (0, 0, 0), (0, 0, 1))), .002, None, 2)
            C.finish(block((0, 0, .46), (.20, .030, .13), [M["white"]], p, .008), .008, None, 2)
            for d in (-1, 1):
                B.text(str(3 + i), .080, M["dark"], p, (0, d * .0165, .432), (math.pi / 2, 0, math.pi if d > 0 else 0), .0006)
        V, F, n0 = [], [], 0                                                                                             # 碎石：有稜角、大小懸殊
        for i in range(2600):
            q = rng.normal(size=(9, 3))
            q /= np.linalg.norm(q, axis=1, keepdims=True)
            sz = min(.05, .0045 * (1 - rng.random()) ** (-1 / 1.9))
            x = rng.uniform(-W, W)
            if abs(x) < .34 and sz > .010:
                continue
            import bmesh
            bm = bmesh.new()
            for p in q * rng.uniform(.7, 1.1, (9, 1)) * [1.1, .9, .7]:
                bm.verts.new(p)
            bmesh.ops.convex_hull(bm, input=list(bm.verts))
            bmesh.ops.triangulate(bm, faces=list(bm.faces))
            bm.verts.index_update()
            c0 = np.array([x, rng.uniform(-16, 40), sz * .15 + .012])
            V += [tuple(np.array(v.co) * sz + c0) for v in bm.verts]
            F += [tuple(v.index + n0 for v in f.verts) for f in bm.faces]
            n0 += len(bm.verts)
            bm.free()
        o = S.mesh("grit", V, F, k.m, e, rest=False)
        o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
        # 腳印：走道中間一條細網格，踩過的地方真的往下壓 2 公分，兩旁擠出不規則的土堆；鞋底會陷進去
        px, py = np.linspace(-.27, .27, 100), np.arange(-7., 17., .0058)
        Gy, Gx = np.meshgrid(py, px, indexing="ij")
        P3 = np.stack([Gx, Gy, 0 * Gx], -1)
        ed = 1 - S.smooth(np.abs(Gx), .20, .262)                                                                       # 邊緣和路面同高，看不出接縫
        self.pz = self._ground(Gx, Gy) + ed * (.0022 * S.fbm(P3, 26, 5, 3) + .0012 * S.fbm(P3, 90, 6, 2)) + .0012
        nx = len(px)
        self.path = S.mesh("path", np.stack([Gx, Gy, self.pz], -1).reshape(-1, 3), [(i * nx + j, i * nx + j + 1, (i + 1) * nx + j + 1, (i + 1) * nx + j) for i in range(len(py) - 1) for j in range(nx - 1)], k.m, e, rest=False)
        self.prints = []
        for s in (-1, 1):
            for n in range(-10, 26):
                tk = (n - self.PH[s]) / self.freq
                yc = self.C0 - self.HEEL + self.speed * tk
                a, b = np.searchsorted(py, yc - .165), np.searchsorted(py, yc + .275)
                if a < 5 or b > len(py) - 5:
                    continue
                X_, Y_ = Gx[a:b] - s * .100, Gy[a:b] - yc
                hw = S.curve([-.165, -.114, -.100, -.06, .02, .11, .165, .207, .222, .275], [-.05, .004, .036, .054, .053, .069, .066, .038, .004, -.05])(Y_)
                w = S.fbm(np.stack([X_ + n, Y_ + 3 * s, 0 * X_], -1), 34, 4, 3)
                q = np.abs(X_) - hw + .0022 * w
                rib = .0075 * S.smooth(np.abs(np.mod(Y_ + .092 + .01175, .0235) - .01175), .0055, .0078)
                floor = -.0060 + rib
                ins = 1 - S.smooth(q, -.004, .009)
                berm = (.0095 + .0065 * w) * np.exp(-((q - .017) / .011) ** 2) + .004 * np.exp(-((q - .040) / .016) ** 2) * np.clip(w, 0, 2)
                z0 = self.pz[a:b]
                self.prints.append((tk, a, b, (floor - z0) * ins + berm * (1 - ins), S.smooth(Y_, -.12, .22)))

    @staticmethod
    def _ground(x, y):
        """路面高度：平均比鞋底高 2 公分（鞋子陷進去的深度）。"""
        P3 = np.stack([x, y, 0 * np.asarray(x)], -1)
        return .0165 + .0028 * S.fbm(P3, 2.3, 4, 3) + .010 * S.fbm(P3, 1.3, 7, 3) * S.smooth(np.abs(x), .30, .75)

    def _press(self, t):
        z = self.pz.copy()
        for tk, a, b, dz, yn in self.prints:
            p = (t - tk) * self.freq
            if p > -.01:
                z[a:b] += dz * S.smooth(p - .10 * yn, -.01, .035)                    # 腳跟先壓、腳尖後壓
        V = coords(self.path) if not hasattr(self, "pv") else self.pv
        self.pv = V
        V[:, 2] = z.ravel()
        setco(self.path, V)

    def _dust(self, M, r):
        """腳跟踩下、腳尖離地時踢起的月塵：真空裡每一粒各走各的拋物線，不會變成雲。"""
        self.ng = 1500
        rng = np.random.default_rng(8)
        self.dr = rng.random((self.ng, 6))
        k = S.simple("wk_grain", (.155, .150, .142), 1.)
        ic = np.array([(1, 0, -.7), (-1, 0, -.7), (0, 1, .7), (0, -1, .7)], float) * .7
        self.ic = ic
        n = self.ng * 4
        self.gr = S.mesh("grains", np.random.default_rng(1).normal(size=(n * 4, 3)), [(i * 4 + a, i * 4 + b, i * 4 + c) for i in range(n) for a, b, c in ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))], k, r, rest=False)
        self.gr.data.polygons.foreach_set("use_smooth", [False] * len(self.gr.data.polygons))

    def _grains(self, t):
        out = []
        R = self.dr
        for s in (-1, 1):
            for q0, kick in ((.02, 0), (self.duty - .02, 1)):
                n = math.floor(t * self.freq + self.PH[s] - q0)
                tk = (n + q0 - self.PH[s]) / self.freq
                age = t - tk
                yg = self.C0 - self.speed * q0 / self.freq + (0 if not kick else self.BALL - self.HEEL + .06)          # 發生那一刻支點的位置
                vy = np.where(kick, .25 + 1.05 * R[:, 0], -.35 + .9 * R[:, 0])
                vx, vz = (R[:, 1] - .5) * (.55 if kick else .8), (.30 + 1.05 * R[:, 2] ** 1.5) * (1. if kick else .62)
                g = 3.2
                x = s * .100 + (R[:, 3] - .5) * .11 + vx * age
                y = yg + (R[:, 4] - .5) * .06 + vy * age - self.speed * age
                z = .018 + vz * age - .5 * g * age * age
                sz = (.0006 + .0016 * R[:, 5] ** 7) * np.where(z > 0, 1, 0.)
                P = np.stack([x, y, np.maximum(z, -.02)], -1)
                out.append((P[:, None] + self.ic[None] * sz[:, None, None]).reshape(-1, 3))
        return np.concatenate(out)

    # ---------------------------------------------------------------- 每格
    def update(self, t):
        Mp, Mc, J = self.joints(t)
        V1 = np.c_[self.V0, np.ones(len(self.V0))]
        a, b = V1 @ np.array(Mp).T[:, :3], V1 @ np.array(Mc).T[:, :3]
        setco(self.body, a * (1 - self.w[:, None]) + b * self.w[:, None])
        self.chest.matrix_basis = Mc
        f = t * self.freq
        self.head.rotation_euler = (.035 + .020 * math.cos(2 * TAU * (f - .16)), 0, .085 * math.cos(TAU * (f + self.PH[1] - .05)))   # 頭大致看前方：抵銷胸口的轉動
        K = Matrix.Translation((0, -.12, 1.42))                                                                          # 背包比胸口慢約 2–3 格：左右擺、上下頓
        self.pk.matrix_basis = Matrix.Translation((0, 0, .007 * math.cos(2 * TAU * (f + self.PH[1] - self.duty / 2 - .09)))) @ K @ Matrix.Rotation(.045 * math.cos(TAU * (f + self.PH[1] - .16)), 4, "Z") @ Matrix.Rotation(.020 * math.cos(TAU * (f - .22)), 4, "Y") @ Matrix.Rotation(-.018 * math.cos(2 * TAU * (f - .20)), 4, "X") @ K.inverted()
        for s in (-1, 1):
            setco(self.limb["leg", s]["o"], self._pose("leg", s, t, J)[0])
            G, T, X0, Y0 = self._pose("arm", s, t, J)
            setco(self.limb["arm", s]["o"], G)
            wr, d2, fl = J["arm", s][2], J["arm", s][3], J["arm", s][4]
            zz = -d2
            fw = (Mc.to_3x3() @ Vector((s * -.25, 1, 0)))
            yy = (fw - zz * fw.dot(zz)).normalized()
            wv = .10 * math.cos(TAU * (f + self.PH[-s] - .16))                                                             # 手慢半拍甩
            self.limb["hand", s].matrix_basis = Matrix.Translation(wr) @ Matrix((yy.cross(zz), yy, zz)).transposed().to_4x4() @ Matrix.Rotation(wv, 4, "X")
            hip, knee, ank, th, toe, on, p = J["leg", s]
            sk = (knee - ank).normalized()
            self._bendboot(s, th, toe, ank, math.atan2(-sk.y, sk.z) - th, (sk.x))
            zz = (hip - knee).normalized()
            ox = Vector((s * .92, .40, 0))
            ox = (ox - zz * ox.dot(zz)).normalized()
            self.limb["pocket", s].matrix_basis = Matrix.Translation(hip.lerp(knee, .56) + ox * .100) @ Matrix((ox.cross(zz), ox, zz)).transposed().to_4x4()
        # 天線、安全繩
        w = np.linspace(0, 1, 24)
        dx, dy = .040 * math.cos(TAU * (f + .5 - .22)), .030 * math.cos(2 * TAU * (f - .30))
        P = np.stack([dx * w ** 2, dy * w ** 2 - .02 * w ** 2, .03 + .30 * w], -1)
        setco(self.whip, B.Bathysphere._tv(P, np.array([.0032 - .0014 * q for q in w])[:, None, None], 8))
        self.bead.location = P[-1]
        p0 = Mc @ Vector((-.150, self._surf(-.150, 1.318) + .034, 1.292))
        p1 = Mp @ Vector((-.205, .085, .985))
        q = np.linspace(0, 1, 40)
        sag = np.sin(math.pi * q)
        sw = .035 * math.cos(TAU * (f - .30))
        P = np.array(p0) * (1 - q)[:, None] + np.array(p1) * q[:, None] + np.stack([-.075 * sag + .010 * np.sin(TAU * q) * math.cos(TAU * f), .055 * sag + sw * sag, -.115 * sag], -1)
        setco(self.teth, B.Bathysphere._tv(P, .0042, 8))
        self.hook.location = p1
        self.hook.rotation_euler = (.35 * math.cos(TAU * (f - .33)), 0, .6)
        if hasattr(self, "road"):
            self.road.location.y = -self.speed * t
            self._press(t)
        setco(self.gr, self._grains(t))


def gait_check(a):
    """滑步、離地、折點、腿太直。取樣加倍時最大加速度不能跟著變大。"""
    hz, T = 240, 1 / a.freq
    worst, low, reach = 0., 9., 0.
    for s in (-1, 1):
        ref = {}
        for i in range(int(3 * T * hz)):
            t = 2 + i / hz
            y, z, th, toe, on, p = a.step(s, t)
            c, sn = math.cos(th), math.sin(th)
            pt = lambda yy: (y + (yy - a.ANK[0]) * c + a.ANK[1] * sn, z + (yy - a.ANK[0]) * sn - a.ANK[1] * c)      # 鞋底上一點
            low = min(low, pt(a.HEEL)[1], pt(a.BALL)[1])
            if on:
                n = math.floor(t * a.freq + a.PH[s])
                k = a.HEEL if p < .25 else a.BALL
                v = pt(k)[0] + a.speed * t
                r = ref.setdefault((n, k), v)
                worst = max(worst, abs(v - r))
            J = a.joints(t)[2]["leg", s]
            reach = max(reach, (J[2] - J[0]).length / (a.L1 + a.L2))
    def peak(h):
        out = {}
        F = [a.joints(2 + i / h)[2] for i in range(int(1.2 * T * h))]
        for key in F[0]:
            for j in range(3):
                P = np.array([f[key][j] for f in F])
                out[key, j] = np.linalg.norm(P[2:] - 2 * P[1:-1] + P[:-2], axis=1).max() * h * h
        return out
    lo, hi = peak(480), peak(960)
    j = max((hi[k] / max(lo[k], 8), k) for k in hi)
    if hasattr(a, "chest"):
        from mathutils.bvhtree import BVHTree
        hs = [o for o in a.chest.children if o.name.startswith("hose")]
        bad, near = 0, 9.
        for i in range(24):
            a.update(2 + i / 24 / a.freq)
            bpy.context.view_layer.update()
            tr = [BVHTree.FromPolygons([Vector(v) for v in coords(a.limb["arm", s]["o"])], [tuple(p.vertices) for p in a.limb["arm", s]["o"].data.polygons]) for s in (-1, 1)]
            for o in hs:
                P = [a.chest.matrix_basis @ Vector(v) for v in coords(o)[::40]]
                for T in tr:
                    c, n, _, _ = T.find_nearest(Vector((0, 9, 1)))
                    sg = 1 if (Vector((0, 9, 1)) - c).dot(n) > 0 else -1                   # 網格法線可能朝內，先用遠處一點校正
                    for v in P:
                        c, n, _, d = T.find_nearest(v)
                        ins = (v - c).dot(n) * sg < 0
                        bad += ins
                        near = min(near, -d if ins else d)
        print("TRIS CHECK 管子碰到手臂的取樣點 %d｜最近 %.3f m" % (bad, near))
    print("TRIS CHECK 滑步 %.4f m｜鞋底最低 %.4f m｜腿伸展 %.3f｜折點倍數 %.2f %s" % (worst, low, reach, *j))


VIEWS = {"Walker": [((2.35, 4.15, 1.50), (0, .0, 1.05), 38), ((.92, 1.50, 1.70), (0, -.02, 1.55), 44), ((2.45, -3.30, 1.70), (0, -.05, 1.04), 42), ((1.25, .95, .30), (.02, .06, .24), 38)]}
MVIEW = {"Walker": ((3.95, 1.55, 1.15), (0, .06, 1.04), 38)}

if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    if len(av) > 2 and av[2] == "check":
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
        gait_check(Walker(road=False))
    else:
        V_.VIEWS.update(VIEWS)
        V_.MVIEW.update(MVIEW)
        V_.SUN["Walker"], V_.SUNE["Walker"], V_.FILL["Walker"], V_.STRIP["Walker"] = (.93, .12, .46), 4.6, 150, 90
        V_.DRIFT["Walker"] = (0, 0, 0)
        V_.EARTH["Walker"] = ((-60, -88, 12), 30)
        V_.MOON["Walker"] = ((-6, 74, 20), 9)
        V_.Walker = Walker
        V_._demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
