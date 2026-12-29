"""雕像和人共用的零件：臉（古典女、古典男、小孩）、手、天空、霧、鳥（2026-12-28）。
臉的座標和 craft_micro 一樣：原點在寰椎、+Y 朝前、下巴 z≈0、頭頂 z≈.198（真人 1.8 高的比例）。"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402

TAU, V3, ss, nss, flesh, obj, ball = C.TAU, Vector, G.ss, G.nss, G.flesh, G.obj, G.ball


def empty(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.parent, e.location = parent, loc
    return e


def give(o, mat, parent=None):
    o.data.materials.clear()
    o.data.materials.append(mat)
    o.parent = parent
    return o


def join(L, name=None):
    bpy.ops.object.select_all(action="DESELECT")
    for p in L:
        p.select_set(True)
    bpy.context.view_layer.objects.active = L[0]
    bpy.ops.object.join()
    if name:
        L[0].name = name
    return L[0]


def fuse(parts, name, voxel, smooth, mat, parent=None, shape=None):
    o = join(parts, name)
    for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=voxel)), ("SMOOTH", dict(factor=.5, iterations=smooth))):
        md = o.modifiers.new(kind, kind)
        for a, v in kw.items():
            setattr(md, a, v)
        bpy.ops.object.modifier_apply(modifier=md.name)
    o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    if shape:
        shape(o)
    o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", [c for v in o.data.vertices for c in v.co])
    return give(o, mat, parent)


def setv(o, V):
    o.data.vertices.foreach_set("co", np.asarray(V, "f").ravel())
    o.data.update()


def attr(o, name, val, kind="FLOAT", dom="POINT"):
    a = o.data.attributes.get(name) or o.data.attributes.new(name, kind, dom)
    a.data.foreach_set("value" if kind == "FLOAT" else "vector", np.asarray(val, "f").ravel())


KIND = {  # 顱寬、顱高、臉寬、顴、鼻長、鼻寬、鼻突、唇厚、唇寬、下巴寬、下巴突、眼大、眉弓
    "goddess": dict(cw=1.0, ch=1.0, fw=1.06, ck=1.30, nl=1.0, nw=.92, no=.9, lt=1.25, lw=.84, jw=1.06, jo=.70, ey=1.12, br=.55, greek=1.),
    "god": dict(cw=1.0, ch=1.0, fw=1.03, ck=.95, nl=1.05, nw=1.05, no=1.0, lt=1.1, lw=.95, jw=1.16, jo=1.25, ey=1.1, br=1.15, greek=1.),
    "child": dict(cw=1.06, ch=1.05, fw=.98, ck=1.18, nl=.62, nw=.90, no=.55, lt=1.05, lw=.78, jw=.84, jo=.80, ey=1.22, br=.15, greek=0.),
}


def calm(o, V, weight, n):
    """有遮罩的抹平（Taubin：一收一放，臉不會縮小）。weight(|x|, y, z) → 0–1，0 的地方不動。"""
    E = np.empty(len(o.data.edges) * 2, "i")
    o.data.edges.foreach_get("vertices", E)
    a, b = E.reshape(-1, 2).T
    V, m = np.array(V, float), len(V)
    dg = np.maximum(np.bincount(a, minlength=m) + np.bincount(b, minlength=m), 1)[:, None]
    w = np.clip(weight(np.abs(V[:, 0]), V[:, 1], V[:, 2]), 0, 1)[:, None]
    for i in range(n):
        for lam in (.60, -.56):
            S_ = np.stack([np.bincount(a, V[b, c], m) + np.bincount(b, V[a, c], m) for c in range(3)], 1) / dg
            V = V + lam * w * (S_ - V)
    return V


def face(kind, mat, parent, stone=True, voxel=.0024, neck=True, eye=(.0315, .0735, .1065)):
    """stone＝雕像：眼球和眼瞼直接雕進皮裡；False＝活人：留空眼窩，眼球另外做（live_eyes）。"""
    k = KIND[kind]
    F = flesh
    fw, ck, nw, no = k["fw"], k["ck"], k["nw"], k["no"]
    ez = eye[2]
    nb = ez - .040 * (.45 + .55 * k["nl"])                                                        # 鼻頭高度
    P = [ball((0, -.012, .118), (.073 * k["cw"], .092, .080 * k["ch"]), 44),
         F([(0, .044, .170), (0, .060, .130), (0, .059, .092), (0, .053, .058), (0, .049, .022), (0, .050, -.004)], [.052 * k["cw"], .063 * fw, .061 * fw, .053 * fw, .042 * k["jw"], .026 * k["jw"]], [.030, .034, .036, .036, .034, .022], 36),
         ball((0, .078 + .004 * k["jo"], -.002), (.020 * k["jw"], .014, .0145), 24)]
    for s in (-1, 1):
        P += [F([(s * .051 * k["jw"], -.010, .052), (s * .047 * k["jw"], .022, .022), (s * .027 * k["jw"], .055, .002), (0, .066, -.004)], [.018, .018, .017, .017], [.026, .023, .018, .016], 20),
              F([(s * .058, .000, .080), (s * .050, .034, .068), (s * .038, .058, .058), (s * .022, .068, .040)], [.016, .017, .018, .015], [.022, .023, .024, .020], 22),
              ball((s * .038, .058, .070), (.022 * (.7 + .3 * ck), .017 * ck, .021 * (.6 + .4 * ck)), 26),
              F([(s * .060, .020, .142), (s * .060, .034, .114), (s * .054, .042, .088)], [.016, .017, .018], [.030, .026, .024], 18),
              F([(s * .073, -.012, .108), (s * .083, -.020, .112), (s * .083, -.023, .090), (s * .074, -.012, .066)], [.007, .008, .008, .007], [.012, .015, .012, .009], 14),
              F([(s * .010, .084, ez + .0225), (s * .030, .082, ez + .0245), (s * .049, .066, ez + .0185)], [.008] * 3, [.0055 + .003 * k["br"]] * 3, 14),
              ball((s * .0135 * nw, .0985 * (.93 + .07 * no), nb - .002), (.0080 * nw, .0110, .0078), 20)]
    y = lambda q: .070 + (q - .070) * no
    g = k["greek"]
    P += [F([(0, .077 + .003 * g, ez + .030), (0, .0835 + .0045 * g, ez + .012), (0, y(.094) if no < 1 else .094, ez - .010), (0, y(.103), nb + .012), (0, y(.1105), nb + .001), (0, y(.103), nb - .008)], [.012, .0098, .0098 * nw, .0110 * nw, .0130 * nw, .010 * nw], [.012, .012, .013, .013, .0115, .008], 20),
          F([(-.026 * k["lw"], .0755, .034), (-.010, .0870, .0365), (0, .0862, .0355), (.010, .0870, .0365), (.026 * k["lw"], .0755, .034)], [.0085] * 5, [.004, .0068 * k["lt"], .0062 * k["lt"], .0068 * k["lt"], .004], 16),
          F([(-.022 * k["lw"], .0755, .0265), (0, .0855, .0225), (.022 * k["lw"], .0755, .0265)], [.0085, .010, .0085], [.0045, .0082 * k["lt"], .0045], 16)]
    if kind in ("child", "goddess", "god"):                                                       # 臉頰到下顎墊滿：不然頰和下巴之間有一道像木偶的溝
        for s in (-1, 1):
            q = dict(child=1., goddess=.92).get(kind, .98)
            P += [ball((s * .044, .020, .046), (.027 * q, .042, .036), 26), ball((s * .036, .046, .032), (.026 * q, .024, .030), 26), ball((s * .055, .012, .076), (.020 * q, .036, .034), 26), ball((s * .056, .024, .060), (.021 * q, .038, .040), 26)]
    if neck:
        th = .85 if kind == "child" else 1.12 if kind == "god" else 1.0
        P.append(F([(0, -.016, .06), (0, -.018, .0), (0, -.026, -.06), (0, -.034, -.13)], [.052 * th, .049 * th, .051 * th, .062 * th], [.056 * th, .052 * th, .054 * th, .060 * th], 32))
    r = .0132 * k["ey"]
    if stone:
        P += [ball((s * eye[0], eye[1], ez), (r, r, r), 28) for s in (-1, 1)]
    A = {}

    def sculpt(o):
        V, N = C.arrays(o)
        e = k["ey"]
        if kind in ("child", "goddess", "god"):                                                   # 融合後的腫塊先抹平：只抹額、頰、下顎，眼鼻口留著，再刻五官
            V = calm(o, V, lambda x, y, z: 1 - np.maximum.reduce([
                nss(y, .070, .084) * np.exp(-((x / (.021 * nw)) ** 4 + ((z - (nb + .012)) / .034) ** 4)),
                np.exp(-(((x - eye[0]) / .021) ** 4 + ((z - ez - .004) / .016) ** 4)) * nss(y, .035, .055),
                np.exp(-((x / (.034 * k["lw"])) ** 4 + ((z - .030) / .015) ** 4)) * nss(y, .055, .070),
                nss(x, .066, .074) * nss(y, .010, -.004)]), 140 if kind == "child" else 90)
            setv(o, V)
            V, N = C.arrays(o)
        L = [((.030, .084, ez), (.036, .078, ez), .0175 * e, -.0125 if not stone else -.0035, .10), ((.0155, .092, ez + .003), (.0165, .088, ez - .004), .0070, -.0050, 0),
             ((.021, .097, .056), (.034, .076, .026), .006, -.0010 * (0 if kind == "child" else 1), 0), ((.0, .104, nb - .012), (0, .098, .041), .0042, -.0026, 0),
             ((.0125 * nw, .110, nb - .0065), (.0135 * nw, .104, nb - .0075), .0042, -.0055, 0), ((.0205 * nw, .100, nb + .003), (.0190 * nw, .095, nb - .006), .0038, -.0026, 0),
             ((0, .096, .0105), (.012, .092, .0105), .0095, -.0042, 0), ((.082, -.016, .104), (.080, -.018, .084), .0055, -.0060, .3)]
        V = C.muscles(V, N, L)
        x, yy, z = np.abs(V[:, 0]), V[:, 1], V[:, 2]
        fr = nss(yy, .055, .078)
        w = .027 * k["lw"]
        lz = .0300 - .0018 * np.cos(np.clip(x / w, 0, 1) * math.pi * 1.5) + (.0022 * np.clip(x / w, 0, 1) ** 2 if kind == "child" else 0)
        V += N * (-.0052 * np.exp(-((z - lz) / .0015) ** 2) * nss(x, w * 1.16, w * .9) * fr)[:, None]
        A["lip"] = np.exp(-(((z - lz) / (.0074 * k["lt"] * np.sqrt(np.clip(1 - (x / (w * 1.05)) ** 2, .02, 1)))) ** 2) ** 2) * nss(x, w * 1.1, w * .9) * nss(yy, .074, .082)
        A["blush"] = .7 * np.exp(-(((x - .043) / .017) ** 2 + ((z - .068) / .016) ** 2)) * fr + .45 * np.exp(-((x / .016) ** 2 + ((z - nb) / .012) ** 2)) * nss(yy, .085, .10)
        A["beard"] = np.zeros(len(V))
        bz = ez + .0245 + .0032 * np.sin(np.clip((x - .012) / .042, 0, 1) * math.pi) - .0045 * np.clip((x - .036) / .02, 0, 1)
        A["brow"] = np.exp(-((z - bz) / (.0036 - .0016 * np.clip((x - .02) / .035, 0, 1))) ** 4) * nss(x, .010, .016) * nss(x, .056, .048) * nss(yy, .05, .065)
        V += N * (A["lip"] * .0013 + A["brow"] * (.0008 if not stone else .0004))[:, None]
        if stone:                                                                                 # 杏仁形的眼：眼瞼一圈凸邊、上眼瞼摺線、眼球微凹
            X = (x - eye[0]) / (.0175 * e)
            q = np.clip(1 - X * X, 0, 1)
            up, lo = ez + .0072 * e * q ** .8 + .0010 * X, ez - .0052 * e * q ** .9 + .0010 * X
            on = nss(np.abs(X), 1.12, .92) * fr
            ins = nss(z, lo - .0006, lo + .0010) * nss(z, up + .0006, up - .0010)
            V += N * (on * (-.0016 * ins + .0015 * np.exp(-((z - up - .0010) / .0014) ** 2) + .0010 * np.exp(-((z - lo + .0009) / .0013) ** 2) - .0016 * np.exp(-((z - up - .0052) / .0013) ** 2)))[:, None]
            A["eye"] = ins * on
        if kind == "goddess":                                                                     # 太陽穴和臉頰下緣補圓，臉才柔
            for c, r_, h_ in (((.064, .026, .102), .022, .0045), ((.053, .034, .046), .022, .0040), ((.040, .062, .046), .018, .0022)):
                q = np.stack([x, yy, z], 1) - c
                V += N * (h_ * np.exp(-np.einsum("ij,ij->i", q, q) / r_ ** 2))[:, None]
        if kind == "child":                                                                       # 小孩：臉頰圓、太陽穴飽滿、下半臉短、下巴小
            for c, r_, h_ in (((.044, .058, .050), .024, .0070), ((.064, .026, .100), .022, .0050), ((.052, .030, .040), .022, .0045), ((.060, .022, .072), .020, .0060), ((.046, .046, .026), .020, .0050)):
                q = np.stack([x, yy, z], 1) - c
                V += N * (h_ * np.exp(-np.einsum("ij,ij->i", q, q) / r_ ** 2))[:, None]
            dz = V[:, 2] - (ez - .012)
            V[:, 2] = np.where(dz < 0, ez - .012 + dz * .84, V[:, 2])
        setv(o, V)
    o = fuse(P, "face", voxel, 22 if kind == "goddess" else 16 if kind == "god" else 9 if stone else 26 if kind == "child" else 12, mat, parent, sculpt)
    for n, v in A.items():
        attr(o, n, v)
    return o


def live_eyes(kind, skin, parent, iris=(.16, .26, .30), eye=(.0315, .0735, .1065)):
    """活人的眼球、虹膜、瞳孔、亮點、上下眼瞼殼、睫毛。回傳 (眼球, 上眼瞼)。"""
    e_ = KIND[kind]["ey"]
    R = .0132 * e_
    white, ir, pup, gl, lash = G.flat("p_eye", (.80, .77, .73), .12, coat=.7), G.flat("p_iris", iris, .10, coat=.8), G.flat("p_pup", (.004, .004, .005), .06, coat=.8), G.flat("p_glint", (1, 1, 1), .2), G.flat("p_lash", (.05, .030, .020), .6)
    b = next(n for n in gl.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (.9, .95, 1, 1), 1.4
    E, U = [], []
    for s in (-1, 1):
        c = V3((s * eye[0], eye[1], eye[2]))
        e = empty("eye", parent, c)
        give(ball((0, 0, 0), (R,) * 3, 32), white, e)
        for rr, dd, m in ((.0074, .925, ir), (.0036, .985, pup)):
            give(ball((0, R * dd - .0010, 0), (rr * e_ * .92, .0021, rr * e_ * .92), 28), m, e)
        give(ball((.0024, R * 1.055, .0034), (.0013, .0006, .0014), 10), gl, e)
        E.append(e)
        for a0, a1, up in ((-105, -42, False), (25, 118, True)) if kind == "child" else ((-105, -34, False), (16, 118, True)):
            r = R * 1.07
            W = [(r * math.cos(p) * 1.12, r * math.sin(p) * math.cos(g), r * math.sin(p) * math.sin(g)) for g in np.radians(np.linspace(a0, a1, 9)) for p in np.linspace(.02, math.pi - .02, 22)]
            o = give(obj("lid", W, [(i * 22 + j, i * 22 + j + 1, i * 22 + 23 + j, i * 22 + 22 + j) for i in range(8) for j in range(21)]), skin, parent)
            o.location = c
            md = o.modifiers.new("s", "SOLIDIFY")
            md.thickness, md.offset = .0019, 1
            if up:
                U.append(o)
                g = math.radians(a0)
                L = [flesh([(r * 1.09 * math.cos(p) * 1.12, r * 1.09 * math.sin(p) * math.cos(g - .03), r * 1.09 * math.sin(p) * math.sin(g - .03)) for p in np.linspace(.12, math.pi - .12, 15)], [.0003] + [.0009] * 13 + [.0003], [.0003] + [.0008] * 13 + [.0003], 6, 2)]
                for p in (np.linspace(.35, .95, 5) if s > 0 else math.pi - np.linspace(.35, .95, 5)):           # 只有外眼角幾根，整排會像縫線
                    q = V3((r * 1.10 * math.cos(p) * 1.12, r * 1.10 * math.sin(p) * math.cos(g), r * 1.10 * math.sin(p) * math.sin(g)))
                    d = V3((math.cos(p) * .8, .9, .55))
                    L.append(flesh([q, q + d * .0018, q + d * .0032 + V3((0, 0, .0009))], [.0006, .0005, .0002], [.0006, .0005, .0002], 5, 2))
                give(join(L), lash, o)
    return E, U


def hand(s, mat, parent, bend=(.35, .45, .30), spread=1., thumb=.0, voxel=.0024):
    """手腕在原點、手指往 −Z、拇指在 +Y、手心朝 −s·X。bend＝三個指節彎的角度（握拳約 1.3, 1.5, .8）。"""
    e = empty("hand", parent)
    P = [flesh([(0, 0, .040), (0, 0, 0), (s * .002, .004, -.045), (s * .003, .004, -.088)], [.021, .021, .018, .0145], [.028, .029, .041, .040], 20)]
    for j, (y, l, b) in enumerate(((.031, .074, .85), (.011, .083, 1.), (-.010, .078, 1.05), (-.029, .062, 1.12))):
        p, a, Q, R = V3((s * .003, y, -.078)), .06, [], []
        for i, (f, r0, r1) in enumerate(((.46, .0108, .0098), (.30, .0100, .0088), (.24, .0090, .0064))):
            a += bend[i] * b
            d = V3((-s * math.sin(a), y * .7 * spread * math.cos(a), -math.cos(a))).normalized()
            Q += [p.copy(), p + d * l * f * .5]
            R += [r0, (r0 + r1) / 2 * .93]
            p = p + d * l * f
        Q.append(p)
        R.append(.0060)
        P.append(flesh(Q, R, R, 14, 4))
    t = V3((-s * thumb, 0, 0))
    P.append(flesh([(0, .022, -.018), V3((-s * .006, .046, -.044)) + t * .4, V3((-s * .012, .055 - thumb * .5, -.070)) + t, V3((-s * .015, .058 - thumb * 1.2, -.094)) + t * 1.4], [.013, .0125, .0105, .0075], [.014, .013, .011, .008], 14))
    fuse(P, "hand_skin", voxel, 4, mat, e)
    return e


# ---------------------------------------------------------------- 天空、霧、鳥
def sky(stops, sun, energy, col, strength=.55, rim=None, angle=.010):
    """stops＝[(高度 0–1, 顏色)]；sun＝朝太陽的方向。回傳 (世界漸層, 太陽物件)。"""
    sc = bpy.context.scene
    w = bpy.data.worlds.new("sky")
    sc.world = w
    w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    bg = next(n for n in N if n.type == "BACKGROUND")
    tc, sp, rp = N.new("ShaderNodeTexCoord"), N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeValToRGB")
    L.new(tc.outputs["Generated"], sp.inputs[0])
    L.new(sp.outputs[2], rp.inputs[0])
    L.new(rp.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = strength
    cr = rp.color_ramp
    for e, (p, c) in zip(cr.elements, (stops[0], stops[-1])):
        e.position, e.color = p, (*c, 1)
    for p, c in stops[1:-1]:
        cr.elements.new(p).color = (*c, 1)
    out = None
    for nm, d, en, c, an in [("sun", sun, energy, col, angle)] + ([("rim", *rim, .05)] if rim else []):
        l_ = bpy.data.lights.new(nm, "SUN")
        l_.energy, l_.color, l_.angle = en, c, an
        o = bpy.data.objects.new(nm, l_)
        sc.collection.objects.link(o)
        o.rotation_euler = V3(d).to_track_quat("Z", "Y").to_euler()
        out = out or o
    return cr, out


def fogged(k, col, dens, low=None, near=None):
    """距離霧：遠處融進天邊。low＝(高度, 倍數)：越低越濃。near＝(近, 遠)：這段距離內霧從無到有，主角才不會被洗白。"""
    fg, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeMixShader")
    fg.inputs[0].default_value = (*col, 1)
    d = k.math("MULTIPLY", k.N.new("ShaderNodeCameraData").outputs["View Distance"], -dens)
    if low:
        z = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.N.new("ShaderNodeNewGeometry").outputs["Position"], z.inputs[0])
        d = k.math("MULTIPLY", d, k.rng(z.outputs[2], 0, low[0], low[1], 1.))
    if near:
        d = k.math("MULTIPLY", d, k.rng(k.N.new("ShaderNodeCameraData").outputs["View Distance"], near[0], near[1], .12, 1.))
    k.L.new(k.math("SUBTRACT", 1., k.math("POWER", 2.71828, d)), mx.inputs[0])
    out = next(n for n in k.N if n.type == "OUTPUT_MATERIAL")
    k.L.new(out.inputs[0].links[0].from_socket, mx.inputs[1])
    k.L.new(fg.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], out.inputs[0])
    return k.m


class Birds:
    """一小群鳥（海鷗、烏鴉）：身體＋兩節翅膀，全部一個網格，每格重算；拍一陣、滑翔一陣。path(i, t) → 位置。"""
    def __init__(self, n, path, span=1.4, col=(.75, .75, .74), tip=(.05, .05, .06), seed=1, hz=2.6):
        self.n, self.path, self.sp, self.hz = n, path, span, hz
        r = np.random.default_rng(seed)
        self.ph, self.k = r.uniform(0, 6, n), r.uniform(.85, 1.15, n)
        B = [(0, .24, .0, .0), (.045, .13, .0, 0), (.055, -.05, 0, 0), (.0, -.26, 0, 0)]
        W = [(.04, .10), (.04, -.07), (.24, .13), (.24, -.05), (.50, .02), (.50, -.03)]          # 翅膀：根、腕、尖 的前後緣
        self.B, self.W = np.array(B), np.array(W)
        F, base = [], 0
        for i in range(n):
            F += [(base, base + 1, base + 2, base + 3), (base, base + 4, base + 2 + 3, base + 3), (base, base + 1, base + 6, base + 4), (base + 6, base + 1, base + 2), (base + 6, base + 2, base + 3), (base + 6, base + 3, base + 5), (base + 6, base + 5, base + 4)]
            for s in range(2):
                q = base + 7 + 6 * s
                F += [(q, q + 1, q + 3, q + 2), (q + 2, q + 3, q + 5, q + 4)]
            base += 19
        k = G.Nodes("bird")
        k.put(k.b.inputs["Base Color"], k.mix(k.attr("tip"), col, tip))
        k.b.inputs["Roughness"].default_value = .7
        self.o = obj("birds", np.zeros((19 * n, 3)), F, k.m, False)
        attr(self.o, "tip", np.tile([0] * 7 + [0, 0, .1, .1, 1, 1] * 2, n))

    def update(self, t):
        V = []
        for i in range(self.n):
            p, q = np.array(self.path(i, t)), np.array(self.path(i, t + .05))
            f = (q - p) / (np.linalg.norm(q - p) + 1e-9)
            r = np.cross(f, (0, 0, 1.))
            r /= np.linalg.norm(r) + 1e-9
            u = np.cross(r, f)
            w = TAU * self.hz * self.k[i] * t + self.ph[i]
            g = .30 + .70 * float(nss(np.array(math.sin(t * .8 + self.ph[i] * 2)), -.3, .3))
            a, b = g * .75 * math.sin(w) + .12, g * .55 * math.sin(w - .9) - .10
            p = p - u * g * .05 * self.sp * math.sin(w)
            L = [(0, .24, 0), (.045, .13, .01), (.055, -.05, .01), (0, -.26, 0), (-.045, .13, .01), (-.055, -.05, .01), (0, .05, -.055)]
            for s in (1, -1):
                for j, (x, y) in enumerate(self.W):
                    x1, x2 = min(x, .24), max(0, x - .24)
                    L.append((s * (x1 * math.cos(a) + x2 * math.cos(a + b)), y, x1 * math.sin(a) + x2 * math.sin(a + b)))
            L = np.array(L) * self.sp
            V.append(p + L[:, :1] * r + L[:, 1:2] * f + L[:, 2:] * u)
        setv(self.o, np.concatenate(V))


def person(mat, skin, pose=0, seed=0):
    """遠景小人（1.7 m）：兩條腿、衣服、手臂、頭。pose 0 站、1 跑。原點在腳下、面向 +Y。"""
    r = np.random.default_rng(seed)
    k = .34 if pose else .05
    B = []
    for s in (-1, 1):
        B.append(flesh([(s * .09, 0, .86), (s * .10, s * k * .6 + (.10 if pose else 0), .46), (s * .10, s * k * 1.1 - (.16 if pose and s < 0 else 0), .05), (s * .10, s * k * 1.1 + .11, .03)], [.085, .06, .045, .04], [.09, .065, .05, .03], 8, 2))
        a = -s * k * 1.2 + r.normal(0, .06)
        B.append(flesh([(s * .19, 0, 1.40), (s * .25, a * .5, 1.14), (s * .22, a + .14, .98 + (.16 if pose else 0))], [.055, .045, .035], [.055, .045, .035], 8, 2))
    B.append(flesh([(0, 0, .70), (0, 0, .95), (0, 0, 1.28), (0, 0, 1.44)], [.175, .150, .185, .09], [.14, .11, .12, .08], 12, 2))
    b = give(join(B), mat)
    give(ball((0, .01, 1.60), (.078, .092, .112), 12), skin, b)
    return b
