"""用 _craft.py 做的太空站艙段（硬表面三層細節示範：大形 → 面板 → 小件）。長片直接 import：
    import craft_station; root = craft_station.module(parent, length=8, r=2.1)
試片：Blender -b --factory-startup -noaudio -P craft_station.py -- 輸出資料夾 [寬]
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402


def _mesh(name, V, F, mats, parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], F)
    for m in mats:
        me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    return o


def drum(prof, seg, mats, parent, name="drum"):
    """沿 Y 的旋轉體。prof＝[(y, 半徑)]。"""
    V = [(r * math.cos(C.TAU * k / seg), y, r * math.sin(C.TAU * k / seg)) for y, r in prof for k in range(seg)]
    F = [(i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg, i * seg + (k + 1) % seg) for i in range(len(prof) - 1) for k in range(seg)]
    F += [tuple(range(seg)), tuple(reversed(range((len(prof) - 1) * seg, len(prof) * seg)))]
    return _mesh(name, V, F, mats, parent)


def bar(a, b, r, mat, parent, seg=10):
    a, b = Vector(a), Vector(b)
    q = (b - a).to_track_quat("Z", "Y").to_matrix()
    V = [tuple(p + q @ Vector((r * math.cos(C.TAU * k / seg), r * math.sin(C.TAU * k / seg), 0))) for p in (a, b) for k in range(seg)]
    o = _mesh("bar", V, [(k, (k + 1) % seg, seg + (k + 1) % seg, seg + k) for k in range(seg)] + [tuple(range(seg)), tuple(range(seg, 2 * seg))], [mat], parent)
    for p in o.data.polygons:
        p.use_smooth = len(p.vertices) == 4
    return o


def block(c, s, mats, parent, bevel=.02, worn=None):
    x, y, z = (k / 2 for k in s)
    V = [(c[0] + i * x, c[1] + j * y, c[2] + k * z) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    o = _mesh("block", V, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], mats, parent)
    return C.finish(o, bevel, worn)


def module(parent=None, length=8., r=2.1):
    rng = random.Random(4)
    root = bpy.data.objects.new("module", None)
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent
    white = C.paint("st_white", (.72, .72, .69), .48, scale=1.1, grime=.22)
    worn = C.paint("st_worn", (.60, .60, .58), .4, worn=((.42, .43, .45), .55), scale=2)
    gap = C.paint("st_gap", (.05, .052, .06), .8)
    alu = C.paint("st_alu", (.62, .64, .67), .32, 1, scale=3)
    dark = C.paint("st_dark", (.05, .055, .065), .45, .3, scale=4)
    gold = C.paint("st_gold", (.95, .58, .18), .28, 1, scale=9, micro=.5)
    glass = C.paint("st_glass", (.012, .02, .035), .05, coat=1)
    red = C.paint("st_red", (.62, .05, .03), .4)
    h, seg, rings = length / 2, 48, 16
    prof = [(-h - .55, r * .52), (-h, r)] + [(-h + length * (i + 1) / rings, r) for i in range(rings - 1)] + [(h, r), (h + .55, r * .52)]
    hull = drum(prof, seg, [white, gap], root, "hull")
    step = length / rings

    def group(c, n):                                    # 錯開的隔熱板：每四圈一排、每排錯半塊
        if abs(c.y) > h or abs(n.y) > .5:
            return ("cone", int((math.atan2(c.z, c.x) + math.pi) / C.TAU * 12 + .01), c.y > 0) if abs(n.y) < .95 else None
        row = int((c.y + h) / step) // 4
        return row, int(((math.atan2(c.z, c.x) + math.pi) / C.TAU * seg + (3 if row % 2 else 0)) % seg) // 6
    C.panels(hull, group, .022, .030, 1)
    C.finish(hull, .010, worn, 2, 25)
    spots = []
    for row in range(5):
        for k in range(96):
            a = C.TAU * (k + .5) / 96
            n = (math.cos(a), 0, math.sin(a))
            y = -h + length * row / 4
            spots += [((n[0] * (r + .026), y + d, n[2] * (r + .026)), n) for d in (-.085, .085) if abs(y + d) < h]
    C.rivets("rivets", spots, .017, alu, root)
    for s in (-1, 1):                                   # 對接口：法蘭、內圈、螺栓、導引片、艙門
        y = s * (h + .55)
        fl = drum([(y - s * .02, r * .60), (y + s * .16, r * .60)][::s], 64, [alu], root, "flange")
        C.finish(fl, .02, None, 3)
        C.finish(drum([(y + s * .10, r * .50), (y + s * .34, r * .47)][::s], 64, [dark], root, "neck"), .02, None, 3)
        C.finish(drum([(y + s * .335, r * .33), (y + s * .40, r * .31)][::s], 48, [alu], root, "hatch"), .015, None, 2)
        C.rivets("bolts", [((r * .56 * math.cos(C.TAU * k / 28), y + s * .16, r * .56 * math.sin(C.TAU * k / 28)), (0, s, 0)) for k in range(28)], .035, dark, root, 6)
        for k in range(3):
            a = C.TAU * k / 3 + .4
            block((r * .50 * math.cos(a), y + s * .44, r * .50 * math.sin(a)), (.16, .34, .16), [gold], root, .03)
    for a in (.35, 2.3, 4.0):                           # 觀景窗：外框、內框、玻璃、螺栓、開啟的護蓋
        e = bpy.data.objects.new("win", None)
        bpy.context.scene.collection.objects.link(e)
        e.parent = root
        e.location = (r * math.cos(a), .75, r * math.sin(a))
        e.rotation_euler = Vector((math.cos(a), 0, math.sin(a))).to_track_quat("Y", "Z").to_euler()
        C.finish(drum([(-.06, .40), (.07, .40)], 48, [alu], e, "wf"), .02, None, 3)
        C.finish(drum([(.03, .32), (.10, .30)], 48, [dark], e, "wi"), .012, None, 2)
        C.finish(drum([(.05, .25), (.115, .24)], 48, [glass], e, "wg"), .02, None, 3)
        C.rivets("wb", [((.36 * math.cos(C.TAU * k / 16), .07, .36 * math.sin(C.TAU * k / 16)), (0, 1, 0)) for k in range(16)], .016, dark, e, 6)
        lid = drum([(-.02, .38), (.03, .36)], 40, [white], e, "lid")
        C.finish(lid, .012, worn, 2)
        lid.location, lid.rotation_euler = (0, .36, .56), (math.radians(68), 0, 0)
        bar((-.12, .06, .40), (.12, .06, .40), .025, alu, e)
    for a in (.95, 1.55, 3.2, 5.2):                     # 扶手：橫桿＋立柱
        n = Vector((math.cos(a), 0, math.sin(a)))
        for y0 in (-2.9, .9 if a != .95 else 1.6):
            p, q = n * (r + .13) + Vector((0, y0, 0)), n * (r + .13) + Vector((0, y0 + 1.15, 0))
            bar(p, q, .022, gold, root)
            for u in (p, q):
                bar(u - n * .15, u, .022, gold, root)
                C.rivets("hb", [(u - n * .125, n)], .05, alu, root, 8)
    for a0, off in ((1.25, 0), (1.30, .1), (1.35, .05), (4.6, 0), (4.66, .08)):      # 沿著外殼走的管線，用夾子固定
        P = [Vector(((r + .035) * math.cos(a0 + .05 * math.sin(y * 1.1 + off * 9)), y, (r + .035) * math.sin(a0 + .05 * math.sin(y * 1.1 + off * 9)))) for y in [-h + .15 + (length - .3) * i / 40 for i in range(41)]]
        cu = bpy.data.curves.new("hose", "CURVE")
        cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", .022, 3
        sp = cu.splines.new("POLY")
        sp.points.add(len(P) - 1)
        for i, p in enumerate(P):
            sp.points[i].co = (*p, 1)
        cu.materials.append(dark if off else alu)
        o = bpy.data.objects.new("hose", cu)
        bpy.context.scene.collection.objects.link(o)
        o.parent = root
        for i in range(3, 40, 7):
            n = Vector((P[i].x, 0, P[i].z)).normalized()
            C.rivets("clip", [(P[i] - n * .02, n)], .045, alu, root, 6)
    for k in range(9):                                  # 大小不一的設備箱、散熱格
        a, y = rng.choice((.62, 1.9, 2.75, 3.6, 5.7)), -3.2 + 6.2 * rng.random()
        if abs(y - .75) < .7:
            y += 1.4
        e = bpy.data.objects.new("eq", None)
        bpy.context.scene.collection.objects.link(e)
        e.parent = root
        e.location = (r * math.cos(a), y, r * math.sin(a))
        e.rotation_euler = Vector((math.cos(a), 0, math.sin(a))).to_track_quat("Z", "Y").to_euler()
        w, d, z = .28 + .3 * rng.random(), .3 + .45 * rng.random(), .10 + .16 * rng.random()
        block((0, 0, z / 2 - .03), (w, d, z), [rng.choice((white, alu, dark))], e, .018, worn)
        for i in range(5):
            block((0, -d * .32 + d * .16 * i, z - .02), (w * .7, d * .05, .03), [dark], e, .005)
        C.rivets("eb", [((i * w * .42, j * d * .43, z - .03), (0, 0, 1)) for i in (-1, 1) for j in (-1, 1)], .016, alu, e, 6)
    for a in (0.0, math.pi):                            # 識別條
        block((0, -h + .32, 0), (.01, .01, .01), [red], root, .001)
    return root


def solar(parent, x0, x1, width=2.4, bays=9):
    """太陽能翼：電池格、框、對角拉索、折疊桅桿。"""
    cell = bpy.data.materials.new("cells")
    cell.use_nodes = True
    N, L = cell.node_tree.nodes, cell.node_tree.links
    b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tc, br = N.new("ShaderNodeTexCoord"), N.new("ShaderNodeTexBrick")
    br.offset = 0
    for k, v in (("Scale", 1.), ("Brick Width", .16), ("Row Height", .16), ("Mortar Size", .006)):
        br.inputs[k].default_value = v
    br.inputs["Color1"].default_value, br.inputs["Color2"].default_value, br.inputs["Mortar"].default_value = (.012, .022, .085, 1), (.018, .034, .12, 1), (.55, .45, .28, 1)
    L.new(tc.outputs["Object"], br.inputs["Vector"])
    L.new(br.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value, b.inputs["Coat Weight"].default_value = .22, .8
    alu = bpy.data.materials["st_alu"]
    gold = bpy.data.materials["st_gold"]
    d = (x1 - x0) / bays
    for i in range(bays):
        for s in (-1, 1):
            block((x0 + d * (i + .5), s * (width / 4 + .13), 0), (abs(d) * .95, width / 2, .018), [cell], parent, .004)
        a, c = x0 + d * i, x0 + d * (i + 1)
        for y, z in ((-.07, -.07), (.07, -.07), (0, .06)):
            bar((a, y, z), (c, y, z), .012, alu, parent, 8)
        bar((a, -.07, -.07), (c, .07, -.07), .007, gold, parent, 6)
        bar((a, .07, -.07), (c, 0, .06), .007, gold, parent, 6)
        bar((a, 0, .06), (c, -.07, -.07), .007, gold, parent, 6)


def _demo(out, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    m = module()
    for s in (-1, 1):
        e = bpy.data.objects.new("wing", None)
        sc.collection.objects.link(e)
        e.location, e.rotation_euler = (0, -2.4, .3), (math.radians(18), 0, 0)
        solar(e, s * 2.3, s * 11)
    wd = bpy.data.worlds.new("w")
    sc.world = wd
    wd.use_nodes = True
    next(x for x in wd.node_tree.nodes if x.type == "BACKGROUND").inputs[0].default_value = (.004, .006, .012, 1)
    for rot, e, c in (((.95, 0, .75), 4.2, (1, .95, .88)), ((2.6, 0, .4), 1.1, (.35, .55, 1)), ((1.3, 0, 3.4), 1.4, (.7, .82, 1))):
        d = bpy.data.lights.new("s", "SUN")
        d.energy, d.color, d.angle = e, c, .01
        o = bpy.data.objects.new("s", d)
        sc.collection.objects.link(o)
        o.rotation_euler = rot
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 32
    sc.eevee.use_raytracing = True
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)
    for i, (p, tgt, lens) in enumerate((((9.5, 9.5, 5.5), (0, 0, 0), 42), ((4.8, 3.6, 2.6), (1.2, .6, .5), 45))):
        cam.location, cam.data.lens = p, lens
        cam.rotation_euler = (Vector(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, f"s{i}.png")
        bpy.ops.render.render(write_still=True)
    print("TRIS", sum(len(o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh().loop_triangles) for o in sc.objects if o.type == "MESH"), len(m.children_recursive))


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    _demo(os.path.abspath(av[0]), int(av[1]) if len(av) > 1 else 1280)
