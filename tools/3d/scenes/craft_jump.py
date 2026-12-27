"""怪獸卡車＋美式校車（world_phys_moon_jump.py 用，別支也能 import）。單位公尺、+X 是卡車前方、Z 向上。
- MonsterTruck：原點＝質心參考點（輪心上方 HCG）。update(車身角外的懸吊量 sf/sr, 輪子轉角)；四連桿、線圈彈簧、傳動軸都跟著動。
- bus_parts()：一台校車的頂點、面、材質編號（車頭朝 -Y）；crush() 把車頂壓扁（柱子往外折）。
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_subs as B  # noqa: E402
import craft_voyage as Y  # noqa: E402
from _jump_sim import HCG, RT, WB  # noqa: E402
from craft_station import bar, block  # noqa: E402

TAU = 2 * math.pi


def flat(name, col, rough=.5, metal=0., emit=0., coat=0., alpha=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value, b.inputs["Coat Weight"].default_value = rough, metal, coat
    if emit:
        b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (*col, 1), emit
    return m


def rrect(hw, z0, z1, r0, r1, n=6):
    """圓角矩形截面 (y, z)，從底部右側逆時針。r0 底角、r1 頂角。"""
    P = []
    for cy, cz, r, a in ((hw - r0, z0 + r0, r0, -90), (hw - r1, z1 - r1, r1, 0), (-hw + r1, z1 - r1, r1, 90), (-hw + r0, z0 + r0, r0, 180)):
        P += [(cy + r * math.cos(math.radians(a + 90 * k / n)), cz + r * math.sin(math.radians(a + 90 * k / n))) for k in range(n + 1)]
    return P


def loft_x(name, st, mat, parent, axis=0):
    """st＝[(x, 截面點)]；頭尾封起來。"""
    n = len(st[0][1])
    V = [((x, p[0], p[1]) if axis == 0 else (p[0], x, p[1])) for x, s in st for p in s]
    F = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(st) - 1) for k in range(n)]
    F += [tuple(range(n)), tuple(range((len(st) - 1) * n, len(st) * n))]
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in V]
    for f in F:
        bm.faces.new([vs[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(38))
    return o


def rpoly(P, r, n=5):
    """多邊形圓角（3D 平面多邊形）。"""
    P, out = [Vector(p) for p in P], []
    for i, p in enumerate(P):
        a, b = (P[i - 1] - p), (P[(i + 1) % len(P)] - p)
        q = min(r, a.length * .45, b.length * .45)
        a, b = p + a.normalized() * q, p + b.normalized() * q
        out += [(a * (1 - t) ** 2 + p * 2 * t * (1 - t) + b * t * t) for t in (k / n for k in range(n + 1))]
    return out


def panel(name, P, mat, parent, lift=.006, r=.05, frame=None, fw=.022):
    """平面貼片（窗、貼花）：沿法線浮起；frame＝外框材質（有厚度的膠條）。"""
    Q = rpoly(P, r)
    n = (Vector(P[1]) - Vector(P[0])).cross(Vector(P[2]) - Vector(P[1])).normalized()
    o = S.mesh(name, [q + n * lift for q in Q], [tuple(range(len(Q)))], mat, parent, rest=False)
    o.data.polygons[0].use_smooth = False
    if frame:
        c = sum(Q, Vector()) / len(Q)
        rings = [[q + (q - c).normalized() * a + n * h for q in Q] for a, h in ((-fw * .4, lift), (-fw * .3, lift + .012), (fw * .7, lift + .012), (fw, -.004))]
        m = len(Q)
        S.mesh(name + "_f", [v for g in rings for v in g], [(i * m + k, i * m + (k + 1) % m, (i + 1) * m + (k + 1) % m, (i + 1) * m + k) for i in range(3) for k in range(m)], frame, parent, rest=False)
    return o


def stretch(o, a, b):
    """單位長（沿 Z，0→1）的零件擺成從 a 到 b。"""
    a, b = Vector(a), Vector(b)
    d = b - a
    o.matrix_basis = Matrix.Translation(a) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Diagonal((1, 1, d.length, 1))


def rod(r, mat, parent, name="rod", seg=14):
    o = bar((0, 0, 0), (0, 0, 1), r, mat, parent, seg)
    o.name = name
    return o


def coil(r, wire, turns, mat, parent):
    n = int(turns * 18)
    P = [(r * math.cos(TAU * turns * k / n), r * math.sin(TAU * turns * k / n), k / n) for k in range(n + 1)]
    # 單位長彈簧：線徑在 z 方向先除以約定長度 .9
    V, F, m = [], [], 8
    for k, p in enumerate(P):
        a = TAU * turns * k / n
        for j in range(m):
            q = TAU * j / m
            V.append(((r + wire * math.cos(q)) * math.cos(a), (r + wire * math.cos(q)) * math.sin(a), p[2] + wire / .8 * math.sin(q)))
    F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(n) for j in range(m)]
    return S.mesh("coil", V, F, mat, parent, rest=False)


def tyre(parent, M, sy):
    """66 吋胎：胎面弧形、兩排人字胎塊、胎側環；鋼圈有防脫圈和螺栓。軸＝Y，外側＝sy。"""
    hw, seg = .54, 96
    prof = [(-hw + .03, .43), (-hw - .015, .50), (-hw - .03, .62), (-hw - .01, .71), (-hw + .05, .755), (-.25, .775), (0, .78), (.25, .775), (hw - .05, .755), (hw + .01, .71), (hw + .03, .62), (hw + .015, .50), (hw - .03, .43)]
    yy, rr = [p[0] for p in prof], [p[1] for p in prof]
    V = [(r * math.cos(TAU * k / seg), y, r * math.sin(TAU * k / seg)) for y, r in prof for k in range(seg)]
    F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(prof) - 1) for k in range(seg)]
    S.mesh("tyre", V, F, M["rubber"], parent, rest=False)
    V, F = [], []
    N = 20
    for side in (-1, 1):
        for q in range(N):
            a0 = TAU * (q + (.5 if side > 0 else 0)) / N
            rows = 9
            i0 = len(V)
            for j in range(rows):
                u = j / (rows - 1)
                y = side * (.03 + u * (hw - .01))
                a = a0 + .36 * u ** 1.15
                w = .052 + .020 * u
                low = np.interp(y, yy[3:10], rr[3:10]) - .02
                top = RT - .012 * u * u - (.05 if j == rows - 1 else 0)
                yo = y + (side * .035 if j == rows - 1 else 0)
                for da, r in ((-w - .02, low), (-w + .012, top), (w - .012, top), (w + .02, low)):
                    V.append((r * math.cos(a + da), yo, r * math.sin(a + da)))
            for j in range(rows - 1):
                F += [(i0 + j * 4 + k, i0 + j * 4 + k + 1, i0 + j * 4 + k + 5, i0 + j * 4 + k + 4) for k in range(3)]
            F += [(i0, i0 + 1, i0 + 2, i0 + 3), tuple(i0 + (rows - 1) * 4 + k for k in (3, 2, 1, 0))]
    o = S.mesh("lugs", V, F, M["lug"], parent, rest=False)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(o.data)
    bm.free()
    o.data.set_sharp_from_angle(angle=math.radians(35))
    # 鋼圈：外側深碗
    def rev(name, pr, m, n=64):
        VV = [(r * math.cos(TAU * k / n), sy * y, r * math.sin(TAU * k / n)) for y, r in pr for k in range(n)]
        FF = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(pr) - 1) for k in range(n)]
        oo = S.mesh(name, VV, FF, m, parent, rest=False)
        oo.data.set_sharp_from_angle(angle=math.radians(32))
        return oo
    rev("rim", [(-.50, .445), (-.50, .40), (.18, .385), (.47, .40), (.50, .425), (.535, .43), (.545, .455), (.545, .497), (.53, .505), (.49, .505)], M["rim"])
    rev("dish", [(.20, .386), (.17, .30), (.19, .22), (.24, .17), (.25, .001)], M["accent"])
    rev("hub", [(.24, .13), (.36, .125), (.385, .10), (.39, .001)], M["chrome"], 32)
    C.rivets("bead", [((.476 * math.cos(TAU * k / 28), sy * .545, .476 * math.sin(TAU * k / 28)), (0, sy, 0)) for k in range(28)], .014, M["chrome"], parent, 6)
    C.rivets("lugnut", [((.155 * math.cos(TAU * k / 10), sy * .246, .155 * math.sin(TAU * k / 10)), (0, sy, 0)) for k in range(10)], .020, M["chrome"], parent, 6)
    for k in range(8):                                               # 輻板開孔（深色凹窗）和加強筋
        a = TAU * k / 8
        q = [(rad * math.cos(a + d), sy * yv, rad * math.sin(a + d)) for rad, d, yv in ((.345, -.22, .196), (.345, .22, .196), (.255, .20, .196), (.255, -.20, .196))]
        if sy > 0:
            q.reverse()
        panel("hole", q, M["black"], parent, .004, .03)


class MonsterTruck:
    TY = 1.52

    def __init__(self, col=(.012, .10, .62), accent=(1., .42, .02)):
        self.e = e = B.empty("truck")
        self.M = M = dict(
            body=C.paint("tk_body", col, .28, 0., .8, grime=.10, scale=1.5, micro=0.), worn=flat("tk_edge", tuple(min(1, c * 1.5 + .05) for c in col), .3, 0, 0, .5),
            accent=C.paint("tk_acc", accent, .34, 0., .5, grime=.12, micro=.03), white=flat("tk_white", (.85, .86, .88), .35, 0, 0, .5), black=flat("tk_black", (.012, .012, .014), .55),
            rubber=C.paint("tk_rub", (.022, .022, .024), .78, grime=.2, scale=6, micro=.3), lug=C.paint("tk_lug", (.034, .033, .033), .70, grime=.25, scale=9, micro=.3),
            rim=flat("tk_rim", (.62, .64, .67), .22, 1.), chrome=flat("tk_chr", (.80, .81, .83), .12, 1.), frame=C.paint("tk_frame", accent, .36, 0, .4, grime=.15, micro=.03),
            steel=flat("tk_steel", (.28, .29, .31), .36, .9), glass=flat("tk_glass", (.012, .018, .026), .05, 0, 0, 1.), lamp=flat("tk_lamp", (1., .93, .78), .2, 0, 2.2), tail=flat("tk_tail", (.9, .02, .012), .3, 0, .8), spring=flat("tk_spr", (.90, .90, .92), .3, .3))
        self._body(M, e)
        self._frame(M, e)
        self.ax, self.wh = [], []
        for k, sx in enumerate((1, -1)):
            a = B.empty(f"axle{k}", e, (sx * WB / 2, 0, -HCG))
            bar((0, -1.02, 0), (0, 1.02, 0), .085, M["steel"], a, 20)
            d = S.mesh("diff", *self._ball(.24, (1., .95, 1.)), M["steel"], a, rest=False)
            d.location = (0, 0, 0)
            C.rivets("diffb", [((-sx * .10 + 0 * q, .19 * math.cos(TAU * q / 10), .19 * math.sin(TAU * q / 10)), (sx * -1, 0, 0)) for q in range(10)], .018, M["chrome"], a, 6)
            ws = []
            for sy in (-1, 1):
                w = B.empty(f"wheel{k}{sy}", a, (0, sy * self.TY, 0))
                tyre(w, M, sy)
                bar((0, sy * .55, -.02), (0, sy * 1.0, -.02), .13, M["frame"], a, 18)
                for zz in (-.13, .13):
                    block((0, sy * .62, zz), (.22, .16, .05), [M["frame"]], a, .012)
                ws.append(w)
            self.ax.append(a)
            self.wh += ws
        self.links = []
        for k, sx in enumerate((1, -1)):
            for sy in (-1, 1):
                self.links.append((rod(.038, M["frame"], e), Vector((sx * .32, sy * .46, -.18)), k, Vector((-sx * .02, sy * .62, -.13))))
                self.links.append((rod(.032, M["frame"], e), Vector((sx * .42, sy * .30, .08)), k, Vector((-sx * .02, sy * .34, .15))))
                for dx in (-.20, .20):
                    top, bot = Vector((sx * WB / 2 - sx * .28 + dx, sy * .50, .62)), Vector((dx * .8, sy * .70, .10))
                    self.links.append((coil(.075, .014, 9, M["spring"], e), top, k, bot))
                    self.links.append((rod(.030, M["chrome"], e), top, k, bot))
                    c = rod(.052, M["accent"], e)
                    self.links.append((c, top, k, None, bot))
            self.links.append((rod(.045, M["steel"], e), Vector((0, 0, -.02)), k, Vector((-sx * .22, 0, 0))))
        self.update(0, 0, 0)

    @staticmethod
    def _ball(r, s, n=20):
        T, P = np.meshgrid(np.linspace(.01, math.pi - .01, n), np.linspace(0, TAU, n * 2, endpoint=False), indexing="ij")
        V = np.stack([np.sin(T) * np.cos(P) * r * s[0], np.sin(T) * np.sin(P) * r * s[1], np.cos(T) * r * s[2]], -1).reshape(-1, 3)
        m = n * 2
        return V, [(i * m + j, (i + 1) * m + j, (i + 1) * m + (j + 1) % m, i * m + (j + 1) % m) for i in range(n - 1) for j in range(m)]

    def _body(self, M, e):
        L0, L1 = -2.72, 2.70
        xs = np.unique(np.r_[np.linspace(L0, L1, 120), L0 + .02, L0 + .06, L1 - .02, L1 - .07, L1 - .15])
        st = []
        for x in xs:
            f = np.clip((x - (L1 - .30)) / .30, 0, 1)
            b = np.clip(((L0 + .12) - x) / .12, 0, 1)
            hw = .985 - .16 * f ** 2.2 - .04 * b ** 2
            z1 = np.interp(x, [L0, -.8, .95, 2.3, L1], [1.06, 1.06, 1.05, .97, .86]) - .10 * f ** 2.5 - .03 * b ** 2
            z0 = .36 + .16 * f ** 2
            for xa in (WB / 2, -WB / 2):
                q = 1.02 ** 2 - (x - xa) ** 2
                if q > 0:
                    z0 = max(z0, min(.80, math.sqrt(q) - .30))
            r1 = .075 + .05 * f
            st.append((x, rrect(hw, z0, z1, min(.05, (z1 - z0) * .3), min(r1, (z1 - z0) * .45), 6)))
        loft_x("body", st, M["body"], e)
        # 輪拱唇、腰線、車斗蓋、引擎蓋鼓包
        for xa in (WB / 2, -WB / 2):
            for sy in (-1, 1):
                P = [(xa + 1.02 * math.cos(a), sy * .992, min(.80, 1.02 * math.sin(a) - .30)) for a in np.linspace(math.radians(41), math.radians(139), 40)]
                B.tube("lip", P, .028, M["black"], e, 10)
        block((-1.78, 0, 1.066), (1.72, 1.70, .03), [M["black"]], e, .012)
        # 駕駛艙：截頭角錐
        lo, hi = [(1.12, .90), (1.12, -.90), (-.86, -.90), (-.86, .90)], [(.34, .74), (.34, -.74), (-.66, -.74), (-.66, .74)]
        z0, z1 = 1.02, 1.70
        bm = bmesh.new()
        A = [bm.verts.new((x, y, z0)) for x, y in lo]
        T = [bm.verts.new((x, y, z1)) for x, y in hi]
        bm.faces.new(A)
        bm.faces.new(T)
        for k in range(4):
            bm.faces.new((A[k], A[(k + 1) % 4], T[(k + 1) % 4], T[k]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        me = bpy.data.meshes.new("cab")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(M["body"])
        cab = bpy.data.objects.new("cab", me)
        bpy.context.scene.collection.objects.link(cab)
        cab.parent = e
        C.finish(cab, .075, None, 5)

        def on(k, u, v):                                             # 第 k 面上 (u 左右 0–1, v 上下 0–1)
            a, b = Vector((*lo[k], z0)), Vector((*lo[(k + 1) % 4], z0))
            c, d = Vector((*hi[k], z1)), Vector((*hi[(k + 1) % 4], z1))
            return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v

        def win(k, uv):
            P = [on(k, *q) for q in uv]
            n = (P[1] - P[0]).cross(P[2] - P[1])
            c = on(k, .5, .5) - Vector((0, 0, 1.35))
            if n.dot(Vector((c.x, c.y, .2))) < 0:
                P.reverse()
            panel("win", P, M["glass"], e, .007, .06, M["black"])
        win(0, [(.07, .16), (.93, .16), (.92, .88), (.08, .88)])
        win(2, [(.10, .22), (.90, .22), (.90, .85), (.10, .85)])
        for k, uv in ((1, [(.17, .16), (.56, .16), (.56, .87), (.36, .87)]), (1, [(.61, .16), (.90, .16), (.88, .87), (.61, .87)]), (3, [(.83, .16), (.44, .16), (.44, .87), (.64, .87)]), (3, [(.39, .16), (.10, .16), (.12, .87), (.39, .87)])):
            win(k, uv)
        for sy in (-1, 1):                                           # 側面：閃電貼花、門縫、把手、後視鏡
            y = sy * .9865
            Z = [(2.05, .93), (.55, .93), (.86, .80), (-.42, .80), (-.10, .66), (-1.02, .66), (.10, .50), (-.10, .62), (.78, .62), (.50, .74), (1.52, .74), (1.25, .86)]
            o = self._decal([(x, y, z) for x, z in Z], sy, M["accent"], e)
            o.name = "bolt"
            for x0, x1 in ((-2.60, -1.15),):
                for zz, h in ((.95, .035), (.885, .02)):
                    self._decal([(x0, y, zz - h / 2), (x1, y, zz - h / 2), (x1 + .05, y, zz + h / 2), (x0, y, zz + h / 2)], sy, M["white"], e)
            for xx in (.98, -.30):
                self._decal([(xx - .006, y, .40), (xx + .006, y, .40), (xx + .006, y, 1.0), (xx - .006, y, 1.0)], sy, M["black"], e, .0012)
            block((-.12, sy * .995, .90), (.16, .03, .035), [M["chrome"]], e, .010)
            block((.92, sy * 1.10, 1.20), (.09, .15, .13), [M["body"]], e, .03)
            bar((.90, sy * .90, 1.12), (.92, sy * 1.06, 1.18), .014, M["black"], e)
            t = B.text("GRAVITY", .20, M["white"], e, (1.62 if sy < 0 else 1.62, sy * .990, .50), (math.pi / 2, 0, 0 if sy < 0 else math.pi), .002)
            t.location.x = -.02
            t.location.z = .475
            C.rivets("dz", [((x, sy * .985, z), (0, sy, 0)) for x in (-1.12, -.70, .62, .94) for z in (.42, 1.0)], .013, M["chrome"], e, 8)
        t = B.text("GRAVITY", .34, M["white"], e, (L0 - .004, 0, .80), (math.pi / 2, 0, -math.pi / 2), .002)
        for yy in (-.45, .45):
            C.rivets("pin", [((2.35, yy, 1.0 - .03), (0, 0, 1)), ((1.0, yy * 1.5, 1.05), (0, 0, 1))], .022, M["chrome"], e, 10)
        # 車頭：水箱罩、四燈、防撞管；引擎蓋上的進氣口
        xf = 2.70
        block((xf - .02, 0, .66), (.05, 1.10, .20), [M["black"]], e, .02)
        for q in range(5):
            block((xf + .012, 0, .585 + q * .038), (.02, 1.06, .012), [M["chrome"]], e, .004)
        for sy in (-1, 1):
            for yy in (.62, .74):
                b = S.mesh("lampf", *self._ball(.055, (.5, 1, 1), 12), M["lamp"], e, rest=False)
                b.location = (xf - .035 - (yy - .6) * .25, sy * yy, .67)
            block((L0 + .005, sy * .80, .80), (.03, .13, .24), [M["tail"]], e, .012)
        for zz, w in ((.40, .84), (.24, .70)):
            B.tube("bumper", B.spline([(xf - .30, -w - .06, zz + .02), (xf + .05, -w, zz), (xf + .14, -w * .5, zz), (xf + .15, 0, zz), (xf + .14, w * .5, zz), (xf + .05, w, zz), (xf - .30, w + .06, zz + .02)], 40), .038, M["frame"], e)
        for yy in (-.5, 0, .5):
            bar((xf + .14, yy, .24), (xf + .14, yy, .40), .028, M["frame"], e)
        block((1.72, 0, 1.08), (.62, .52, .20), [M["black"]], e, .03)
        block((1.72, 0, 1.24), (.58, .60, .14), [M["chrome"]], e, .035)
        for q in range(3):
            c = S.mesh("butter", *self._ball(.075, (.5, 1, 1), 12), M["accent"], e, rest=False)
            c.location = (2.012, (q - 1) * .18, 1.24)
        for sy in (-1, 1):                                           # 直排氣管、車斗防滾籠
            B.tube("stack", B.spline([(-.98, sy * .72, .9), (-.98, sy * .72, 1.5), (-1.0, sy * .72, 1.86), (-1.09, sy * .73, 1.95)], 24), .055, M["chrome"], e, 16)
            B.tube("cage", B.spline([(-1.20, sy * .66, 1.04), (-1.20, sy * .64, 1.52), (-1.34, sy * .60, 1.63), (-2.0, sy * .62, 1.30), (-2.52, sy * .66, 1.06)], 40), .034, M["frame"], e)
        bar((-1.27, -.62, 1.60), (-1.27, .62, 1.60), .034, M["frame"], e)
        bar((-1.22, -.64, 1.10), (-1.27, .62, 1.58), .028, M["frame"], e)
        for q in range(4):
            b = S.mesh("lampt", *self._ball(.085, (.55, 1, 1), 14), M["lamp"], e, rest=False)
            b.location = (-1.20, (q - 1.5) * .28, 1.72)
            c = S.mesh("lampc", *self._ball(.098, (.8, 1, 1), 14), M["black"], e, rest=False)
            c.location = (-1.245, (q - 1.5) * .28, 1.72)

    def _decal(self, P, sy, mat, e, lift=.0025):
        """凹多邊形也行的貼花（三角化）。"""
        bm = bmesh.new()
        f = bm.faces.new([bm.verts.new((x, y + sy * lift, z)) for x, y, z in P])
        f.normal_update()
        if f.normal.y * sy < 0:
            f.normal_flip()
        bmesh.ops.triangulate(bm, faces=[f])
        me = bpy.data.meshes.new("decal")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        o = bpy.data.objects.new("decal", me)
        bpy.context.scene.collection.objects.link(o)
        o.parent = e
        return o

    def _frame(self, M, e):
        """管狀車架：上下縱管、立柱、斜撐，中間引擎和變速箱、油箱。"""
        F = M["frame"]
        for sy in (-1, 1):
            B.tube("rail", B.spline([(2.35, sy * .42, .30), (1.4, sy * .46, .34), (.55, sy * .48, -.16), (-.55, sy * .48, -.16), (-1.4, sy * .46, .34), (-2.4, sy * .42, .30)], 60), .045, F, e)
            B.tube("rail2", [(x, sy * .48, .34) for x in np.linspace(-1.5, 1.5, 6)], .038, F, e)
            for x in (-1.0, -.5, 0, .5, 1.0):
                bar((x, sy * .48, .34), (x * .62, sy * .48, -.16 if abs(x) < .9 else .06), .026, F, e)
            for sx in (-1, 1):
                bar((sx * 1.55, sy * .46, .34), (sx * 1.58, sy * .50, .66), .036, F, e)
                bar((sx * 2.2, sy * .43, .30), (sx * 1.58, sy * .50, .64), .028, F, e)
        for x, z in ((-1.4, .34), (-.55, -.16), (0, -.16), (.55, -.16), (1.4, .34), (-1.58, .66), (1.58, .66)):
            bar((x, -.5, z), (x, .5, z), .034, F, e)
        block((.62, 0, .16), (.95, .58, .50), [M["steel"]], e, .05)
        block((-.35, 0, .06), (.90, .42, .36), [M["steel"]], e, .07)
        for q in range(4):
            for sy in (-1, 1):
                bar((.30 + q * .22, sy * .27, .22), (.26 + q * .22, sy * .44, .10), .028, M["chrome"], e)

    def update(self, sf, sr, spin):
        for a, s, sx in zip(self.ax, (sf, sr), (1, -1)):
            a.location = (sx * WB / 2, 0, -HCG + s)
        for i, w in enumerate(self.wh):
            w.rotation_euler = (0, spin + i * .4, 0)
        for L in self.links:
            o, top, k, bot = L[:4]
            c = Vector(self.ax[k].location)
            if bot is None:
                b = c + L[4]
                stretch(o, top, top + (b - top) * .42)
            else:
                stretch(o, top, c + bot)


# ---------------------------------------------------------------- 校車
BM = ["yellow", "black", "glass", "roof", "chrome", "lamp", "amber", "red", "rubber", "dark", "sign", "rim"]
YF, YB, ZT, ZS = -2.45, 6.9, 3.10, 1.62        # 車廂前緣、尾端、車頂、開始壓扁的高度


def bus_mats(lit):
    M = dict(yellow=C.paint("bus_y", (.90, .40, .010), .38, 0, .4, grime=.34, scale=1.2, micro=.03), black=flat("bus_k", (.014, .014, .015), .5), glass=flat("bus_g", (.016, .024, .032), .06, 0, 0, 1.),
             roof=C.paint("bus_w", (.92, .47, .035), .42, 0, .3, grime=.36, scale=.9, micro=.04), chrome=flat("bus_c", (.72, .73, .75), .2, 1.), lamp=flat("bus_l", (1., .90, .66), .2, 0, 9. if lit else .12), amber=flat("bus_a", (1., .32, .01), .3, 0, 5. if lit else .15), red=flat("bus_r", (.75, .015, .01), .3, 0, .2),
             rubber=flat("bus_t", (.022, .022, .024), .8), dark=flat("bus_d", (.02, .02, .022), .8), sign=flat("bus_s", (.02, .02, .02), .6), rim=flat("bus_m", (.80, .80, .78), .5))
    return [M[k] for k in BM]


def bus_mesh(mats):
    """一台校車合成一個網格（車頭朝 -Y、x 左右、地面 z=0）。"""
    sc = bpy.context.scene
    before = set(sc.objects)
    K = dict(zip(BM, mats))
    hw = 1.22
    # 車廂：截面沿 Y，柱子高度多切幾刀才壓得彎
    def sec(hw, z0, z1, r):
        P = []
        for z in np.linspace(z0, z1 - r, 16):
            P.append((hw, z))
        P += [(hw - r + r * math.cos(a), z1 - r + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, 8)[1:]]
        P += [(x, z1 + .035 * (1 - (x / (hw - r)) ** 2)) for x in np.linspace(hw - r, -hw + r, 13)[1:-1]]
        P += [(-x, z) for x, z in reversed(P[:23])]
        return P
    ys = np.r_[YF, YF + .02, YF + .07, YF + .16, np.linspace(YF + .3, YB - .3, 44), YB - .15, YB - .05, YB]
    st = []
    for y in ys:
        d = max(YF + .16 - y, 0) / .16 + max(y - YB + .15, 0) / .15
        st.append((y, sec(hw - .07 * d ** 2, .62, ZT - .10 * d ** 2, .30)))
    b = loft_x("shell", st, K["yellow"], None, axis=1)
    b.data.materials.append(K["roof"])
    bm = bmesh.new()                                                  # 拿掉平的前蓋，換成下面的細格子
    bm.from_mesh(b.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if len(f.verts) > 20 and f.calc_center_median().y < 0], context="FACES")
    bm.to_mesh(b.data)
    bm.free()
    for p in b.data.polygons:
        if p.center.z > 2.86 and p.normal.z > .3:
            p.material_index = 1
    for z, h in ((1.62, .05), (1.20, .05), (.80, .06)):                # 防撞條
        for sx in (-1, 1):
            block((sx * (hw + .008), (YF + YB) / 2, z), (.022, YB - YF - .3, h), [K["black"]], None, .008)
    for sx in (-1, 1):                                                # 側窗：一格一格
        for q in range(10):
            y0 = YF + .55 + q * .86
            P = [(sx * hw, y0, 1.74), (sx * hw, y0 + .74, 1.74), (sx * hw, y0 + .74, 2.52), (sx * hw, y0, 2.52)]
            if sx < 0:
                P.reverse()
            panel("sw", P, K["glass"], None, .006, .07, K["black"], .02)
            block((sx * (hw + .012), y0 + .37, 2.13), (.012, .72, .022), [K["black"]], None, .004)
    for q in range(9):                                                # 車頂弧形加強筋
        y = YF + .75 + q * .95
        P = [(p[0] * 1.004, y, p[1] + .008) for p in sec(hw, 2.55, ZT, .30)[1:-1] if p[1] > 2.60]
        B.tube("rib", P, .016, K["roof"], None, 6)
    for y in (.6, 4.4):
        block((0, y, ZT + .055), (.62, .62, .07), [K["roof"]], None, .03)
    # 前臉：擋風玻璃兩片、上方招牌與警示燈
    for sx in (-1, 1):
        P = [(sx * .035, YF, 1.70), (sx * 1.03, YF, 1.70), (sx * .99, YF, 2.52), (sx * .035, YF, 2.52)]
        if sx < 0:
            P.reverse()
        panel("ws", P, K["glass"], None, .010, .07, K["black"], .035)
        for i, m in ((0, "red"), (1, "amber")):
            x = sx * (.98 - i * .21)
            c = B.tube("wl", [(x, YF + .02, 2.77), (x, YF - .035, 2.77)], .080, K["black"], None, 20)
            c = B.tube("wl2", [(x, YF - .02, 2.77), (x, YF - .050, 2.77)], .062, K[m], None, 20)
    # 前臉底板：切細的格子（壓扁時跟著彎），窗的範圍是深色
    gx = np.array([-1.14, -1.03, -.80, -.54, -.28, -.035, .035, .28, .54, .80, 1.03, 1.14])
    gx[0], gx[-1] = -1.15, 1.15
    gz = np.r_[.62, 1.10, 1.45, 1.62, 1.70, np.linspace(1.80, 2.42, 6), 2.52, 2.62, 2.70, 2.78, 2.85, 2.91, 2.96, 2.995]
    Vp = [(x * (1 if z < 2.7 else (.85 + math.sqrt(max(.09 - (z - 2.7) ** 2, 0))) / 1.15), YF, z) for x in gx for z in gz]
    n_, op = len(gz), {True: [], False: []}
    for i in range(len(gx) - 1):
        for j in range(n_ - 1):
            xm, zm = abs((gx[i] + gx[i + 1]) / 2), (gz[j] + gz[j + 1]) / 2
            op[.035 < xm < 1.03 and 1.70 < zm < 2.52].append((i * n_ + j, (i + 1) * n_ + j, (i + 1) * n_ + j + 1, i * n_ + j + 1))
    for k_, F_ in op.items():
        S.mesh("face", Vp, F_, K["glass" if k_ else "yellow"], None, rest=False)
    bx, bz = np.linspace(-.55, .55, 23), np.linspace(2.675, 2.865, 6)      # 招牌底板切細，壓扁時才會和字一起彎
    S.mesh("sign", [(x, YF - .020 * (0 if i in (0, 22) or j in (0, 5) else 1), z) for i, x in enumerate(bx) for j, z in enumerate(bz)], [(i * 6 + j, (i + 1) * 6 + j, (i + 1) * 6 + j + 1, i * 6 + j + 1) for i in range(22) for j in range(5)], K["yellow"], None, rest=False)
    B.text("SCHOOL BUS", .155, K["sign"], None, (0, YF - .030, 2.77), (math.pi / 2, 0, 0), .001)
    # 引擎蓋與葉子板
    st = []
    for u in np.linspace(0, 1, 26):
        y = YF + .05 - 1.72 * u
        f = max(0, (u - .82) / .18)
        st.append((y, rrect(.93 - .05 * u - .10 * f ** 2, .62 + .03 * f, 1.62 - .13 * u - .10 * f ** 2.2, .05, .16, 7)))
    loft_x("hood", st, K["yellow"], None, axis=1)
    yn = YF - 1.67
    for sx in (-1, 1):
        P = [(sx * 1.0, YF - .85 + .60 * math.cos(a), .50 + .60 * math.sin(a)) for a in np.linspace(math.radians(-8), math.radians(188), 26)]
        o = B.tube("fender", P, .10, K["yellow"], None, 14)
        for wy, xx in ((YF - .85, 1.0), (4.3, .98)):
            t = B.tube("bt", [(sx * (xx - .15), wy, .50), (sx * (xx - .13), wy, .50), (sx * (xx + .11), wy, .50), (sx * (xx + .13), wy, .50)], [.44, .49, .49, .44], K["rubber"], None, 36)
            t = B.tube("bw", [(sx * (xx + .10), wy, .50), (sx * (xx + .138), wy, .50)], [.29, .26], K["rim"], None, 24)
            B.tube("bh", [(sx * (xx + .12), wy, .50), (sx * (xx + .18), wy, .50)], .09, K["black"], None, 14)
        block((sx * .66, yn - .012, 1.03), (.30, .06, .22), [K["chrome"]], None, .03)
        block((sx * .66, yn - .040, 1.03), (.24, .03, .16), [K["lamp"]], None, .02)
        block((sx * .66, yn - .020, .84), (.26, .05, .075), [K["amber"]], None, .015)
        a = [(sx * 1.10, YF + .02, 1.90), (sx * 1.30, YF - .35, 2.05), (sx * 1.32, YF - .42, 1.75)]          # 後視鏡
        B.tube("arm", B.spline(a, 14), .014, K["black"], None, 8)
        block((sx * 1.32, YF - .42, 1.62), (.17, .05, .30), [K["black"]], None, .02)
        B.tube("cross", [(sx * .78, YF - 1.45, 1.42), (sx * .92, YF - 1.72, 1.72)], .012, K["black"], None, 8)
        m = S.mesh("cm", *MonsterTruck._ball(.12, (1, .5, 1), 12), K["black"], None, rest=False)
        m.location = (sx * .93, YF - 1.74, 1.78)
        for q in range(4):
            block((sx * (.915), YF - .75 - q * .10, 1.18), (.03, .05, .22), [K["black"]], None, .006)
    block((0, yn - .005, 1.02), (.92, .06, .46), [K["black"]], None, .03)
    for q in range(7):
        block((0, yn - .040, .84 + q * .06), (.86, .03, .022), [K["chrome"]], None, .008)
    block((0, yn - .16, .62), (2.30, .14, .30), [K["black"]], None, .04)
    block((0, (YF + YB) / 2 + .2, .52), (1.9, YB - YF - .8, .26), [K["dark"]], None, .02)
    block((0, YB + .05, .62), (2.35, .12, .26), [K["black"]], None, .03)
    # 合併
    new = [o for o in sc.objects if o not in before]
    dg = bpy.context.evaluated_depsgraph_get()
    bpy.context.view_layer.update()
    bm = bmesh.new()
    for o in new:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        me.transform(o.matrix_world)
        idx = [mats.index(s) if s in mats else 0 for s in me.materials]
        for p in me.polygons:
            p.material_index = idx[p.material_index] if idx else 0
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    out = bpy.data.meshes.new("bus")
    bm.to_mesh(out)
    bm.free()
    for m in mats:
        out.materials.append(m)
    for o in new:
        bpy.data.objects.remove(o)
    out.set_sharp_from_angle(angle=math.radians(40))
    return out


def crush(V, D):
    """V＝校車頂點（n,3），D＝每個頂點那條 x 的壓下量。車頂平平壓下去，柱子往外折，輪子走過的兩條更深。"""
    x, y, z = V.T
    fy = np.where(y < 2.3, 1., np.exp(-((y - 2.3) / 1.5) ** 2))
    d = D * fy
    u = np.clip((z - ZS) / (ZT - ZS), 0, 1.06)
    W = V.copy()
    mid = np.abs(y) < .95
    d = d * np.where(mid & (z > 2.8), .93 + .07 * (np.abs(y) / .95) ** 4, 1)
    wav = 1 + .16 * np.sin(y * 7.3 + x * 3.1) * np.sin(x * 5.7 - y * 2.2)
    W[:, 2] = z - d * u ** 1.25 * np.where(u > .93, 1, wav)
    k = np.sin(np.pi * np.clip(u, 0, 1)) * np.minimum(d, .9)
    W[:, 1] -= .42 * k * S.smooth(-y, -YF - .35, -YF) * wav
    W[:, 0] += np.sign(x) * .20 * k * S.smooth(np.abs(x), 1.05, 1.2) * np.where(np.sin(y * 3.7) > 0, 1, -.5)
    return W
