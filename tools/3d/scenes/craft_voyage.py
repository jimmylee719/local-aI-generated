"""去月球的車、飛機、砲彈（硬表面）。長片直接 import：
    import craft_voyage as V; a = V.SteamTrain(parent=None); a.update(t)      # +Y 是前進方向，單位公尺
試片：blender -b --factory-startup -noaudio -P craft_voyage.py -- SteamTrain 輸出資料夾 [still|motion] [寬]

做法（2026-12-26）：鐵皮外殼先用平滑曲線放樣，分色線和板縫用材質畫（曲面上永遠是順的），鉚釘照同一條曲線排；
連桿機構每格用幾何解（兩圓交點），不調關鍵格。看過的教學：Steam Train Tutorial Part 11（磨損遮罩用低頻雜訊打散、刮痕驅動粗糙度）、
Tramfabriek「Animated train wheels and working coupling rod」（連結桿跟著曲柄銷平移、不轉）。
"""
import math
import os
import random
import subprocess
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_sea as S  # noqa: E402
import craft_space as X  # noqa: E402
import craft_subs as B  # noqa: E402
from craft_station import bar, block, drum  # noqa: E402

TAU = C.TAU
ring = B.Bathysphere._ring


# ---------------------------------------------------------------- 共用
def plate(name, pts, x0, x1, mat, parent, bevel=.006, groove=None, worn=None):
    """(y, z) 平面的外形往 x 方向拉出厚度。groove＝(邊寬, 深)：外側面（x1 那面）挖一道槽（連桿的工字斷面）。"""
    bm = bmesh.new()
    a = [bm.verts.new((x0, y, z)) for y, z in pts]
    b = [bm.verts.new((x1, y, z)) for y, z in pts]
    n = len(pts)
    bm.faces.new(a)
    top = bm.faces.new(list(reversed(b)))
    for k in range(n):
        bm.faces.new((a[k], b[k], b[(k + 1) % n], a[(k + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if groove:
        bmesh.ops.inset_region(bm, faces=[top], thickness=groove[0], depth=0)
        bmesh.ops.inset_region(bm, faces=[top], thickness=groove[1] * .4, depth=-groove[1])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    return C.finish(o, bevel, worn, 2)


def label(body, size, mats, parent, loc, rot, font=None, shade=(), ext=.003):
    """字：mats[0] 是面，後面每一層往 shade 方向錯開（立體陰影字）。"""
    out = []
    for i, m in enumerate(mats):
        d = Vector((0, 0, 0)) if i == 0 else Vector(shade[i - 1])
        o = B.text(body, size, m, parent, loc, rot, ext)
        o = o or bpy.context.scene.collection.objects[-1]
        out.append(o)
        o.location = Vector(loc) + d
    return out


def circ2(c0, r0, c1, r1, side):
    """兩圓交點（連桿機構）：side＝+1／−1 選哪一邊。"""
    d = c1 - c0
    L = d.length
    a = (r0 * r0 - r1 * r1 + L * L) / (2 * L)
    h = math.sqrt(max(0., r0 * r0 - a * a))
    u = d / L
    return c0 + u * a + Vector((-u.y, u.x)) * h * side


def livery(name, col, seams=(), region=None, rough=.20, w=.007, streak=.5, span=16., cells=None, soot=None):
    """亮面烤漆鐵皮：板縫（seams＝沿 y 的位置）、第二色區域、分界線的白紅細線、往後拖的煤灰、淺淺的鐵皮波浪。
    region＝(第二色, [(z, y)…])：y 大於曲線的地方換第二色。用靜止座標 rest。"""
    k = S.Nodes(name)
    p = k.rest()
    sp = k.N.new("ShaderNodeSeparateXYZ")
    k.L.new(p, sp.inputs[0])
    y, z = sp.outputs[1], sp.outputs[2]
    dust, broad = k.noise(k.rest((1, .10, 1)), 5, 7, .66), k.noise(p, .9, 4, .5)
    c = k.mix(k.ramp(broad, .3, .7), col, tuple(x * .86 for x in col))
    if cells:                                                             # 每塊蒙皮深淺、粗糙度不同（大白機身才不像塑膠）
        fl = k.N.new("ShaderNodeVectorMath")
        fl.operation = "SNAP"
        fl.inputs[1].default_value = cells
        k.L.new(p, fl.inputs[0])
        wn = k.N.new("ShaderNodeTexWhiteNoise")
        k.L.new(fl.outputs[0], wn.inputs[0])
        cell = wn.outputs[0]
        c = k.mix(k.ramp(cell, 0, 1), c, tuple(x * .76 for x in col))
    if region:
        col2, cv = region
        lo, hi = cv[0][0], cv[-1][0]
        f = k.N.new("ShaderNodeFloatCurve")
        cu = f.mapping.curves[0]
        ys = [q[1] for q in cv]
        y0, y1 = min(ys) - .2, max(ys) + .2
        for i, (a, b) in enumerate(cv):
            q = ((a - lo) / (hi - lo), (b - y0) / (y1 - y0))
            if i == 0:
                cu.points[0].location = q
            elif i == len(cv) - 1:
                cu.points[len(cu.points) - 1].location = q
            else:
                cu.points.new(*q)
        f.mapping.update()
        k.put(f.inputs["Value"], k.math("DIVIDE", k.math("SUBTRACT", z, lo), hi - lo, True))
        d = k.math("SUBTRACT", y, k.math("ADD", k.math("MULTIPLY", f.outputs[0], y1 - y0), y0))
        ad = k.math("ABSOLUTE", d)
        c = k.mix(k.ramp(d, -.002, .002), c, col2)
        c = k.mix(k.ramp(k.math("ABSOLUTE", k.math("ADD", d, .026)), .005, .008, 1, 0), c, (.45, .030, .022))
        c = k.mix(k.ramp(ad, .009, .012, 1, 0), c, (.78, .76, .70))
    n = None
    if seams:
        m = None
        for v in seams:
            ax, v = (1, v) if isinstance(v, (int, float)) else v
            q = k.math("ABSOLUTE", k.math("SUBTRACT", sp.outputs[ax] if ax else k.math("ABSOLUTE", sp.outputs[0]), v))
            m = q if m is None else k.math("MINIMUM", m, q)
        c = k.mix(k.ramp(m, w * .4, w, .85, 0), c, (.012, .013, .016))
        n = k.bump(k.ramp(m, w * .4, w * 1.4), .8, .005)
    if soot:                                                              # 排氣熏痕：soot＝(y 起點, y 終點)，越後面越深
        c = k.mix(k.math("MULTIPLY", k.ramp(y, soot[0], soot[1]), k.ramp(k.noise(k.rest((1.1, .07, 1.1)), 2.4, 6, .6), .36, .66, .15, .8)), c, (.11, .095, .08))
    c = k.mix(k.math("MULTIPLY", k.ramp(dust, .50, .80), .42 * streak), c, (.055, .050, .045))                          # 煤灰
    k.put(k.b.inputs["Base Color"], c)
    rg = k.ramp(dust, .35, .75, rough - .04, rough + .22 * streak)
    k.put(k.b.inputs["Roughness"], k.math("ADD", rg, k.math("MULTIPLY", cell, .16)) if cells else rg)
    k.b.inputs["Coat Weight"].default_value, k.b.inputs["Coat Roughness"].default_value = 1., .045
    n = k.bump(k.noise(p, 1.7, 3, .5), .22, .020, n)                                                                     # 鐵皮不會完全平
    k.put(k.b.inputs["Normal"], k.bump(k.noise(p, 60, 3, .5), .03, .002, n))
    return k.m


class MoonBall:
    """月球正面：真實位置的月海、放射紋坑和大坑（經緯度），其他坑照冪次分布。center、R 自己給；face＝正面（經緯 0,0）朝哪裡，不給就朝原點；不投影子。
    做法（2026-12-27，Two Dancing Clams「Procedural Moon Generator」）：由大到小一層一層打，新坑先抹平舊地形再挖；月海把底下的坑填平、只留少數新坑。
    網格以 face 為極點，看得到的半球密、背面粗。nu＝看得到那半球的圈數：佔滿畫面用 760，遠景小月亮 260 就夠。"""
    # 月海：緯度、經度（東正）、南北半徑、東西半徑（度）
    MARE = [(33, -16, 17, 19), (28, 17.5, 10, 11.5), (8.5, 31, 11, 14), (17, 59, 6.5, 9), (-8, 51, 13, 9), (-15.5, 35, 5.5, 5.5), (-21, -16, 10, 12), (-24, -39, 6.5, 6.5), (24, -56, 15, 13), (9, -51, 13, 15),
            (-4, -44, 10, 12), (42, -56, 10, 10), (-10, -23, 6, 7), (7, -31, 8, 9), (56, 5, 3.5, 32), (54, -32, 4, 14), (44, -32, 5, 6), (13, 87, 8, 5), (-3, 86, 6, 5)]
    # 有名的坑：緯度、經度、半徑（度）、新不新（放射紋長度，度）、坑底是不是深色
    NAMED = [(-43.3, -11.4, 1.45, 62, 0), (9.6, -20.1, 1.6, 21, 0), (8.1, -38, .62, 13, 0), (23.7, -47.4, .75, 13, 0), (16.1, 46.8, .5, 9, 0), (-8.9, 61.1, 2.2, 10, 0), (51.6, -9.4, 1.75, 0, 1), (-58.4, -14.4, 3.7, 0, 0),
             (-9.2, -1.8, 2.6, 0, .35), (-5.2, -68.6, 2.8, 0, 1), (-11.4, 26.4, 1.7, 0, 0), (-13.4, -2.8, 1.9, 0, .2), (-18.2, -1.9, 1.6, 0, 0), (-32.5, .5, 1.9, 0, 0), (-41, 14, 1.9, 0, 0), (-50, 6, 2.3, 0, 0), (29.7, -4, 1.4, 0, .9),
             (46.7, 44.4, 1.45, 0, 0), (-25.3, 60.4, 2.9, 0, 0), (-44.3, -55, 3.5, 0, .5), (-49.5, 24, 2.3, 0, 0), (32, 30, 1.6, 0, .3), (-8.9, 38, .5, 8, 0), (36, 40, 1., 0, 0), (-66, -50, 2.4, 0, 0), (63, 60, 2, 7, 0)]

    def __init__(self, center, R, parent=None, seed=3, craters=15000, nu=420, face=None):
        rng = np.random.default_rng(seed)
        fw = Vector(face) if face is not None else -Vector(center)
        fw = fw.normalized() if fw.length > 1e-6 else Vector((0, 1, 0))
        east = Vector((0, 0, 1)).cross(fw).normalized()                                       # 從地球看：北在上、東經在右
        B_ = np.array([fw, east, fw.cross(east)], float)                                      # 月面座標 (正面, 東, 北) → 世界
        th = np.concatenate([np.linspace(.0008, math.radians(97), nu), np.linspace(math.radians(97), math.pi - .001, 22)[1:]])
        n = nu * 2
        ph = np.linspace(0, TAU, n, endpoint=False)
        T, P = np.meshgrid(th, ph, indexing="ij")
        D3 = np.stack([np.cos(T), np.sin(T) * np.cos(P), np.sin(T) * np.sin(P)], -1)
        D = D3.reshape(-1, 3)

        def at(lat, lon):
            a, o = math.radians(lat), math.radians(lon)
            return np.array([math.cos(a) * math.cos(o), math.cos(a) * math.sin(o), math.sin(a)])

        def nrm(f):
            return (f - f.mean()) / f.std()
        warp = np.stack([S.fbm(D, 3.2, seed + q, 5) for q in (11, 12, 13)], -1)
        w2 = np.stack([S.fbm(D, 11, seed + q, 6) for q in (14, 15, 16)], -1)                  # 大小兩層扭曲：海岸才會有海灣和岬角，不是橢圓貼紙
        W = D + warp / warp.std() * .072 + w2 / w2.std() * .026
        W /= np.linalg.norm(W, axis=1, keepdims=True)
        lat, lon = np.degrees(np.arcsin(np.clip(W[:, 2], -1, 1))), np.degrees(np.arctan2(W[:, 1], W[:, 0]))
        g1, g2 = nrm(S.fbm(D, 5, seed + 1, 6)), nrm(S.fbm(D, 17, seed + 2, 5))
        keep = np.ones(len(D))
        for la, lo, a, b in self.MARE:
            dl = (lon - lo + 180) % 360 - 180
            q = np.hypot((lat - la) / a, dl * math.cos(math.radians(la)) / b)
            keep *= S.smooth(q + .10 * g2, .82, 1.24)
        mare = 1 - keep
        h = .0022 * g1 + .0009 * g2
        fresh = np.zeros(len(D))
        shp = T.shape
        h2, m2, f2 = h.reshape(shp), mare.reshape(shp), fresh.reshape(shp)
        dph = TAU / n

        def dig(c, a, mix, fr, peak, k=1.):
            """c 單位向量、a 半徑（弧度）。只算附近的格子。"""
            tc, pc = math.acos(max(-1, min(1, c[0]))), math.atan2(c[2], c[1])
            w = a * 2.3
            i0, i1 = np.searchsorted(th, tc - w), np.searchsorted(th, tc + w)
            if i1 - i0 < 1 or tc > 1.75:
                return
            if tc - w < .02 or w / math.sin(tc) > 1.4:
                J = np.arange(n)
            else:
                hw = int(w / math.sin(max(tc - w, .02)) / dph) + 2
                J = (np.arange(-hw, hw + 1) + int(round(pc / dph))) % n if hw < n // 2 else np.arange(n)
            I = np.ix_(np.arange(i0, i1), J)
            q = D3[I] @ c
            r = np.arccos(np.clip(q, -1, 1)) / a
            r = r * (1 + .07 * np.sin(3 * np.arctan2(D3[I][..., 2] - c[2], D3[I][..., 1] - c[1]) + a * 900))      # 不是正圓
            H = h2[I]
            ins = 1 - S.smooth(r, .75, 1.15)
            base = (H * ins).sum() / max(ins.sum(), 1e-6)
            H = H + (base - H) * ins * mix                                                    # 新坑把舊地形抹掉
            dep = a * (.21 if a < .012 else .21 * (.012 / a) ** .55) * k                      # 大坑比較淺、底是平的
            fl = .30 if a < .012 else .62
            bowl = -dep * (1 - S.smooth(r, fl, 1.0))
            rim = dep * .32 * np.exp(-((np.maximum(r, .9) - 1.0) / .28) ** 2) * S.smooth(r, .8, 1.0)
            pk = dep * .45 * np.exp(-(r / .13) ** 2) if peak else 0
            h2[I] = H + bowl + rim + pk
            if fr:
                f2[I] = np.maximum(f2[I], fr * np.exp(-np.maximum(r - .9, 0) / .55) * (r < 2.2))
        lim = 1.6 * math.radians(97) / nu                                                     # 比網格還小的坑不挖
        sz = np.sort(np.minimum(.055, .0042 * (1 - rng.random(craters)) ** (-1 / 1.9)))[::-1]
        old = int(craters * .62)
        order = rng.permutation(craters)
        pre = np.sort(sz[order[:old]])[::-1]
        for a in pre:                                                                         # 月海流出來以前的坑
            if a > lim:
                dig(self._dir(rng), a, .8, 0, a > .02 and rng.random() < .5, rng.uniform(.45, 1.))
        flat = np.median(h2[m2 > .9]) - .0035 if (m2 > .9).any() else 0.
        h2[:] = h2 * (1 - m2 * .93) + m2 * .93 * flat                                          # 熔岩填平
        ridge = nrm(S.fbm(D * [1, 1, .6], 4.5, seed + 5, 4)).reshape(shp)
        h2 += m2 * .0011 * np.exp(-(ridge / .10) ** 2)                                         # 月海的皺脊
        dark = np.zeros(shp)
        for la, lo, r_, ray, dk in self.NAMED:
            c = at(la, lo)
            dig(c, math.radians(r_), 1., .9 if ray else 0, r_ < 2.4 and dk < .3, 1.15)
            if dk:
                rr = np.arccos(np.clip(D3 @ c, -1, 1)) / math.radians(r_)
                dark = np.maximum(dark, dk * (1 - S.smooth(rr, .62, .84)))
        post = np.sort(sz[order[old:]])[::-1]
        for a in post:
            c = self._dir(rng)
            i = min(len(th) - 1, np.searchsorted(th, math.acos(c[0])))
            j = int(round(math.atan2(c[2], c[1]) / dph)) % n
            if a > lim and (m2[i, j] < .5 or (a < .012 and rng.random() < .55)):
                dig(c, a, .85, .55 * (rng.random() < .10), a > .02, rng.uniform(.7, 1.1))
        ray = np.zeros(len(D))
        for la, lo, r_, L, _ in self.NAMED:
            if not L:
                continue
            c = at(la, lo)
            t = np.cross(c, [.0, .0, 1.])
            t /= np.linalg.norm(t)
            b = np.cross(c, t)
            m = np.nonzero(D @ c > math.cos(math.radians(min(L * 1.25, 100))))[0]
            q = D[m]
            r = np.degrees(np.arccos(np.clip(q @ c, -1, 1)))
            az = np.arctan2(q @ b, q @ t)
            wob = g2[m] * .10
            v = .85 * np.exp(-np.maximum(r - r_, 0) / (r_ * 1.5)) * (.75 + .25 * g1[m].clip(-1, 1))      # 坑四周一圈亮的噴出物
            for _ in range(90 if L > 40 else 70 if L > 15 else 34):
                a0, le, wd = rng.uniform(-math.pi, math.pi), L * rng.uniform(.25, 1.) ** 1.2, rng.uniform(.10, .42) * (1 if L > 15 else .7)
                da = np.abs((az - a0 + math.pi) % TAU - math.pi)
                off = np.degrees(np.sin(np.minimum(da, 1.5)) * np.sin(np.radians(r)))
                s = np.exp(-(off / (wd * (.6 + r / L * 1.3))) ** 2) * (da < 1.4) * (1 - S.smooth(r, le * .45, le)) * S.smooth(r, r_ * .9, r_ * 1.6)
                v = np.maximum(v, s * np.clip(.42 + .34 * g2[m] + .2 * g1[m] + wob, .03, .85))
            ray[m] = np.maximum(ray[m], v)
        rows = len(th)
        F = np.array([(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(rows - 1) for k in range(n)])
        k = S.Nodes("moonball")
        self.o = o = S.mesh("moonball", (D * (1 + h2.reshape(-1))[:, None] * R) @ B_, F, k.m, parent, rest=False)
        dkr = np.maximum(mare, dark.reshape(-1))
        tone = np.clip(.5 + .16 * g1 + .13 * g2, 0, 1)
        for nm, v in (("mare", dkr), ("ray", np.clip(np.maximum(ray, fresh), 0, 1)), ("tone", tone)):
            o.data.attributes.new(nm, "FLOAT", "POINT").data.foreach_set("value", v.astype("f"))

        def attr(nm):
            a = k.N.new("ShaderNodeAttribute")
            a.attribute_name = nm
            return a.outputs["Fac"]
        tc = k.N.new("ShaderNodeTexCoord").outputs["Object"]
        fine = k.noise(tc, 60 / R, 9, .72)
        c = k.mix(attr("tone"), (.175, .168, .158), (.330, .320, .302))
        d = k.mix(attr("tone"), (.044, .045, .048), (.125, .119, .110))
        c = k.mix(k.math("MULTIPLY", attr("mare"), .93), c, d)
        c = k.mix(k.math("MULTIPLY", attr("ray"), .72), c, (.50, .49, .465))
        c = k.mix(k.ramp(fine, .30, .72, .34, 0), c, (.05, .049, .047))
        k.put(k.b.inputs["Base Color"], c)
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = 1., 0.
        k.put(k.b.inputs["Normal"], k.bump(k.noise(tc, 95 / R, 9, .70), .45, .0035 * R, k.bump(k.noise(tc, 30 / R, 6, .6), .25, .004 * R)))
        o.location, o.visible_shadow = center, False

    @staticmethod
    def _dir(rng):
        c = rng.normal(size=3)
        c[0] = abs(c[0]) if rng.random() < .97 else c[0]                                       # 坑集中打在看得到的那一面
        return c / np.linalg.norm(c)


class EarthBall:
    """遠景的地球：真實大陸（earth_mask.py 自畫遮罩）、淺海漸層、拉絲的雲另外一層（會投影、會慢慢轉）、大氣邊光、夜面城市燈。"""

    def __init__(self, center, R, sun, parent=None, turn=(.35, 0, .5)):
        mask = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_cache", "earth_mask.png")
        if not os.path.exists(mask):
            os.makedirs(os.path.dirname(mask), exist_ok=True)
            subprocess.run([os.path.expanduser("~/.local/share/video-skills/venv/bin/python"), os.path.join(os.path.dirname(os.path.abspath(__file__)), "earth_mask.py"), mask], check=True)
        self.e = e = B.empty("earth", parent, center)
        e.rotation_euler = turn
        nu = 128
        T, P = np.meshgrid(np.linspace(.002, math.pi - .002, nu), np.linspace(0, TAU, nu * 2, endpoint=False), indexing="ij")
        D = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1).reshape(-1, 3)
        n = nu * 2
        F = [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n) for i in range(nu - 1) for j in range(n)]
        k = S.Nodes("earth")

        def unit(k):
            v = k.N.new("ShaderNodeVectorMath")
            v.operation = "NORMALIZE"
            k.L.new(k.N.new("ShaderNodeTexCoord").outputs["Object"], v.inputs[0])
            return v.outputs[0]
        p = unit(k)
        ev = k.N.new("ShaderNodeTexEnvironment")
        ev.image = bpy.data.images.load(mask)
        ev.image.colorspace_settings.name = "Non-Color"
        wv = p                                                                               # 扭曲查表座標：海岸線才會有海灣和半島
        for sc_, am in ((9., .055), (34., .020)):
            nn = k.N.new("ShaderNodeTexNoise")
            nn.inputs["Scale"].default_value, nn.inputs["Detail"].default_value, nn.inputs["Roughness"].default_value = sc_, 9, .62
            k.L.new(p, nn.inputs["Vector"])
            m1, m2 = k.N.new("ShaderNodeVectorMath"), k.N.new("ShaderNodeVectorMath")
            m1.operation, m2.operation = "SUBTRACT", "MULTIPLY_ADD"
            k.L.new(nn.outputs["Color"], m1.inputs[0])
            m1.inputs[1].default_value = (.5, .5, .5)
            k.L.new(m1.outputs[0], m2.inputs[0])
            m2.inputs[1].default_value = (am,) * 3
            k.L.new(wv, m2.inputs[2])
            wv = m2.outputs[0]
        k.L.new(wv, ev.inputs[0])
        sh = k.math("ADD", ev.outputs[0], k.math("MULTIPLY", k.math("SUBTRACT", k.noise(p, 14, 12, .62), .5), .62))
        land = k.ramp(sh, .49, .53)
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(p, sp.inputs[0])
        lat = k.math("ADD", k.math("ABSOLUTE", sp.outputs[2]), k.math("MULTIPLY", k.math("SUBTRACT", k.noise(p, 4, 8, .6), .5), .30))
        lr = k.N.new("ShaderNodeValToRGB")
        el = lr.color_ramp.elements
        el[0].color, el[1].position, el[1].color = (.022, .062, .016, 1), .97, (.80, .84, .88, 1)
        for q, c in ((.17, (.045, .085, .020)), (.30, (.38, .25, .115)), (.47, (.30, .205, .095)), (.60, (.065, .115, .036)), (.80, (.055, .078, .042)), (.90, (.25, .29, .27))):
            el.new(q).color = (*c, 1)
        k.L.new(lat, lr.inputs[0])
        c = k.mix(k.math("MULTIPLY", k.ramp(k.noise(p, 22, 10, .7), .35, .7), .45), lr.outputs[0], (.035, .045, .022))
        sea = k.mix(k.ramp(sh, .25, .56), (.004, .018, .062), (.008, .055, .095))
        k.put(k.b.inputs["Base Color"], k.mix(land, sea, c))
        k.put(k.b.inputs["Roughness"], k.ramp(land, 0, 1, .30, .9))
        k.put(k.b.inputs["Specular IOR Level"], k.ramp(land, 0, 1, .35, .05))
        g = k.N.new("ShaderNodeNewGeometry").outputs["Normal"]
        d = k.N.new("ShaderNodeVectorMath")
        d.operation = "DOT_PRODUCT"
        k.L.new(g, d.inputs[0])
        d.inputs[1].default_value = Vector(sun).normalized()
        vo = k.N.new("ShaderNodeTexVoronoi")
        vo.inputs["Scale"].default_value = 90
        k.L.new(p, vo.inputs["Vector"])
        city = k.math("MULTIPLY", k.math("MULTIPLY", k.ramp(vo.outputs["Distance"], .22, .05), k.ramp(k.noise(p, 5, 6, .7), .5, .68)), k.math("MULTIPLY", land, k.ramp(d.outputs["Value"], .05, -.12)))
        k.put(k.b.inputs["Emission Color"], (1., .56, .2))
        k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", city, 7.))
        o = S.mesh("earth", D * R, F, k.m, e, rest=False)
        k = S.Nodes("clouds")
        p = unit(k)
        st = k.N.new("ShaderNodeVectorMath")
        st.operation = "MULTIPLY"
        st.inputs[1].default_value = (1, 1, 1.9)                                             # 雲沿緯度拉長
        k.L.new(p, st.inputs[0])
        a = k.math("MULTIPLY", k.ramp(k.noise(st.outputs[0], 3.4, 14, .62, 1.1), .50, .72), k.ramp(k.noise(p, 1.6, 4, .55), .34, .60, .15, 1.))
        k.put(k.b.inputs["Base Color"], (.86, .87, .88))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = 1., 0.
        k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", a, .95))
        k.m.surface_render_method = "BLENDED"
        self.cl = S.mesh("clouds", D * R * 1.006, F, k.m, e, rest=False)
        k = S.Nodes("air")
        k.b.inputs["Base Color"].default_value, k.b.inputs["Specular IOR Level"].default_value = (0, 0, 0, 1), 0.
        lw = k.N.new("ShaderNodeLayerWeight")
        lw.inputs[0].default_value = .5
        g = k.N.new("ShaderNodeNewGeometry").outputs["Normal"]
        d = k.N.new("ShaderNodeVectorMath")
        d.operation = "DOT_PRODUCT"
        k.L.new(g, d.inputs[0])
        d.inputs[1].default_value = Vector(sun).normalized()
        f = lw.outputs["Facing"]
        rim = k.math("MULTIPLY", k.math("POWER", f, 3.5), k.ramp(f, 1., .86))
        rim = k.math("MULTIPLY", rim, k.ramp(d.outputs["Value"], -.25, .45))
        k.put(k.b.inputs["Emission Color"], (.16, .44, 1.))
        k.put(k.b.inputs["Emission Strength"], 2.4)
        k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", rim, 1.6, True))
        k.m.surface_render_method = "BLENDED"
        ar = S.mesh("air", D * R * 1.028, F, k.m, e, rest=False)
        for q in (o, self.cl, ar):
            q.visible_shadow = False

    def update(self, t):
        self.cl.rotation_euler.z = .004 * t


def track_tile(L, mats, parent, seed=1, stones=5200, half=1.75):
    """一段會重複的軌道（長 L＝枕木間距的整數倍）：枕木、鐵座、鋼軌、道碴。發光路緣在外側。"""
    rng = np.random.default_rng(seed)
    e = B.empty("tile", parent)
    n = round(L / .76)
    for i in range(n):
        y = (i + .5) * L / n
        C.finish(block((0, y, -.205), (2.6, .25, .13), [mats["wood"]], e, .012), .012, None, 2)
        for s in (-1, 1):
            block((s * .7525, y, -.132), (.38, .20, .030), [mats["iron"]], e, .006)
            for g in (-1, 1):
                block((s * .7525 + g * .095, y, -.095), (.045, .11, .055), [mats["iron"]], e, .010)
            B.hexbolts("cb", [((s * .7525 + g * .155, y + h * .055, -.117), (0, 0, 1), i) for g in (-1, 1) for h in (-1, 1)], .014, .018, mats["iron"], e)
    V, F, ico = [], [], []
    for j in range(7):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1)
        q = np.array([v.co[:] for v in bm.verts])
        q *= (1 + rng.uniform(-.28, .22, (len(q), 1)))
        q *= rng.uniform(.6, 1.15, 3)
        ico.append((q, [[v.index for v in f.verts] for f in bm.faces]))
        bm.free()
    P = np.c_[rng.uniform(-half - .1, half + .1, stones), rng.uniform(0, L, stones)]
    Q = np.c_[rng.uniform(-half - .45, half + .45, stones // 2), rng.uniform(0, L, stones // 2)]
    for i, (x, y) in enumerate(np.r_[P, Q]):
        a = rng.normal(size=4)
        a /= np.linalg.norm(a)
        w, b, c, d = a
        R = np.array([[1 - 2 * (c * c + d * d), 2 * (b * c - d * w), 2 * (b * d + c * w)], [2 * (b * c + d * w), 1 - 2 * (b * b + d * d), 2 * (c * d - b * w)], [2 * (b * d - c * w), 2 * (c * d + b * w), 1 - 2 * (b * b + c * c)]])
        q, f = ico[i % 7]
        r = rng.uniform(.026, .052)
        z = -.235 - .30 * max(0, abs(x) - 1.42) + rng.uniform(-.015, .02) - (.0 if i < stones else .02)
        k = len(V)
        V += [tuple(v) for v in q @ R.T * r + (x, y, z)]
        F += [tuple(k + a for a in g) for g in f]
    o = S.mesh("ballast", V, F, mats["stone"], e)
    o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
    block((0, L / 2, -.40), (2 * half + .9, L, .20), [mats["bed"]], e, .001)
    for s in (-1, 1):
        prof = [(-.068, 0), (.068, 0), (.068, .010), (.012, .024), (.008, .095), (.035, .110), (.035, .142), (.028, .150), (-.028, .150), (-.035, .142), (-.035, .110), (-.008, .095), (-.012, .024), (-.068, .010)]
        rl = S.mesh("rail", [(s * .7525 + a, y, b - .150) for y in (0, L) for a, b in prof], [(i, (i + 1) % 14, 14 + (i + 1) % 14, 14 + i) for i in range(14)], mats["rail"], e, rest=False)
        rl.data.set_sharp_from_angle(angle=.5)
        S.mesh("shine", [(s * .7525 + a, y, .0012) for y in (0, L) for a in (-.024, .024)], [(0, 1, 3, 2)], mats["shine"], e, rest=False)
        block((s * (half + .52), L / 2, -.34), (.16, L, .30), [mats["kerb"]], e, .001)
        block((s * (half + .52), L / 2, -.185), (.055, L, .02), [mats["glow"]], e, .001)
    return e


def plume(name, box, mat_args, parent):
    """煙：一個方塊裡的程序化體積。中心線往後彎、半徑越來越大、邊緣被雜訊咬碎；雜訊跟著氣流往後走、同時自己翻滾。
    回傳 (物件, 設定時間的函數)。mat_args＝dict(at=(x,y,z) 出口, v=相對風速, rise, r0, grow, L, dens, beat=每公尺幾團)"""
    a = dict(rise=1.1, r0=.22, grow=.30, L=16., dens=2.2, beat=.35, col=(.985, .985, .99), cell=1.5, bend=2.6, floor=.5, lift=.16)
    a.update(mat_args)
    (x0, y0, z0), (x1, y1, z1) = box
    o = block(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), [], parent, 0)
    o.modifiers.clear()
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.clear()
    k = S.Nodes.__new__(S.Nodes)
    k.m, k.N, k.L = m, N, L
    out = N.new("ShaderNodeOutputMaterial")
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    sp = N.new("ShaderNodeSeparateXYZ")
    L.new(tc, sp.inputs[0])
    px, py, pz = a["at"]
    u = k.math("MAXIMUM", k.math("SUBTRACT", py, sp.outputs[1]), 0.)
    clock = N.new("ShaderNodeValue")
    mv = N.new("ShaderNodeCombineXYZ")
    L.new(sp.outputs[0], mv.inputs[0])
    L.new(k.math("ADD", sp.outputs[1], k.math("MULTIPLY", clock.outputs[0], a["v"])), mv.inputs[1])
    L.new(k.math("SUBTRACT", sp.outputs[2], k.math("MULTIPLY", clock.outputs[0], .35)), mv.inputs[2])

    def n4(s, det, r, w):
        n = N.new("ShaderNodeTexNoise")
        n.noise_dimensions = "4D"
        for q, v in (("Scale", s), ("Detail", det), ("Roughness", r)):
            n.inputs[q].default_value = v
        L.new(mv.outputs[0], n.inputs["Vector"])
        L.new(k.math("MULTIPLY", clock.outputs[0], w), n.inputs["W"])
        return n.outputs["Fac"]
    big, fine = n4(a["cell"] * .36, 2, .5, .25), n4(a["cell"], 6, .62, .7)
    amp = k.math("MULTIPLY", k.math("SUBTRACT", 1., k.math("EXPONENT", k.math("MULTIPLY", u, -.35))), 1.)
    zc = k.math("ADD", pz, k.math("MULTIPLY", k.math("SUBTRACT", 1., k.math("EXPONENT", k.math("DIVIDE", u, -a["bend"]))), a["rise"]))
    zc = k.math("ADD", zc, k.math("MULTIPLY", k.math("MULTIPLY", k.math("SUBTRACT", big, .5), 2.2), amp))
    puff = k.math("ADD", .82, k.math("MULTIPLY", k.math("SINE", k.math("MULTIPLY", k.math("ADD", sp.outputs[1], k.math("MULTIPLY", clock.outputs[0], a["v"])), TAU * a["beat"])), .30))
    r = k.math("MULTIPLY", k.math("ADD", a["r0"], k.math("MULTIPLY", k.math("POWER", u, .75), a["grow"])), puff)
    dx, dz = k.math("SUBTRACT", sp.outputs[0], px), k.math("SUBTRACT", sp.outputs[2], zc)
    d = k.math("DIVIDE", k.math("SQRT", k.math("ADD", k.math("MULTIPLY", dx, dx), k.math("MULTIPLY", dz, dz))), r)
    body = k.math("ADD", k.math("SUBTRACT", 1., d), k.math("MULTIPLY", k.math("SUBTRACT", fine, .5), 2.6))
    dens = k.ramp(body, .02, .50)
    dens = k.math("MULTIPLY", dens, k.ramp(sp.outputs[1], py - .05, py + .05, 1, 0))
    dens = k.math("MULTIPLY", dens, k.math("MULTIPLY", k.ramp(u, a["L"] * .35, a["L"], 1, 0), k.math("DIVIDE", a["dens"], k.math("ADD", 1., k.math("MULTIPLY", u, .16)))))
    dens = k.math("MULTIPLY", dens, k.ramp(sp.outputs[2], z0, z0 + a["floor"]))                    # 方塊底邊淡掉，煙才不會被切平
    ph = k.math("SINE", k.math("MULTIPLY", k.math("ADD", sp.outputs[1], k.math("MULTIPLY", clock.outputs[0], a["v"])), TAU * a["beat"]))
    gap = k.math("MULTIPLY", k.ramp(ph, .1, -.75), k.math("EXPONENT", k.math("MULTIPLY", u, -.10)))
    dens = k.math("MULTIPLY", dens, k.math("SUBTRACT", 1., k.math("MULTIPLY", gap, .93)))
    v = N.new("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*a["col"], 1)
    v.inputs["Anisotropy"].default_value = .15
    v.inputs["Emission Color"].default_value = (.80, .88, 1, 1)
    L.new(k.math("MULTIPLY", dens, a["lift"]), v.inputs["Emission Strength"])
    L.new(dens, v.inputs["Density"])
    L.new(v.outputs[0], out.inputs["Volume"])
    o.data.materials.append(m)
    o.visible_shadow = False
    return o, lambda t: setattr(clock.outputs[0], "default_value", t)


# ---------------------------------------------------------------- 流線蒸汽火車
class SteamTrain:
    """1938 年創紀錄的流線蒸汽機車（照 NRM 實車照片）：4-6-2，動輪直徑 2.03 公尺，翼形裙板、楔形車頭、煤水車。
    原點＝軌面、車長中間；車輪轉角＝走的距離÷半徑，連桿、十字頭、月牙板都用幾何解。speed 是畫面速度（真的 56 m/s 每秒轉近 9 圈，看不清楚）。"""
    tstill, t0, dt = 1.03, .4, .085
    speed, tile = 15., 7.6
    RD, RB, RT, RW = 1.016, .483, .559, .635                           # 動輪、導輪、從輪、煤水車輪
    RC, ZA, XC, XM = .33, 1.016, .955, 1.055                         # 曲柄、軸高、連結桿和主連桿的 x
    DR, LM = (1.37, -.84, -3.05), 3.20

    def __init__(self, parent=None, road=True, coaches=0):
        P = C.paint
        self.root = r = B.empty("steam", parent)
        self.e = e = B.empty("sprung", r)                                # 車身（會在彈簧上晃）
        self.k = kin = B.empty("unsprung", r)
        blue = (.0045, .034, .150)
        zc = [(1.0, 5.75), (1.75, 5.05), (2.05, 4.05), (2.30, 3.28), (2.7, 3.02), (3.1, 3.02), (3.45, 3.20), (3.75, 3.55), (4.05, 3.95)]
        M = self.M = {"blue": livery("st_blue", blue, (2.45, .30, -1.75, -3.35), ((.012, .013, .015), zc), .15), "skirt": livery("st_skirt", blue, (3.9, 1.95, -.35, -2.6), ((.012, .013, .015), [(.7, 5.55), (1.2, 5.6), (1.7, 5.15), (2.4, 4.0)]), .17),
                      "cab": livery("st_cab", blue, (), None, .16), "tend": livery("st_tend", blue, (-9.1, -11.4), None, .17), "black": P("st_black", (.016, .017, .018), .36, 0, .25, scale=3, grime=.3), "frame": P("st_frame", (.020, .020, .021), .55, .2, scale=5, grime=.4),
                      "red": P("st_red", (.20, .012, .014), .30, 0, .35, scale=4, grime=.35), "steel": P("st_steel", (.56, .56, .55), .24, 1, scale=5, grime=.28), "rod": P("st_rod", (.62, .62, .61), .19, 1, scale=4, grime=.18), "brass": P("st_brass", (.72, .47, .16), .24, 1, scale=7, grime=.18),
                      "white": P("st_white", (.80, .79, .75), .34, coat=.4, scale=8, grime=.12), "teak": P("st_teak", (.33, .115, .030), .32, coat=.5, scale=14, grime=.4), "gold": P("st_gold", (.82, .56, .16), .30, .6, scale=9, grime=.1), "crim": P("st_crim", (.42, .018, .016), .4),
                      "glass": P("st_glass", (.010, .014, .018), .04, coat=1), "rub": P("st_rub", (.022, .022, .022), .6, scale=20), "coal": P("st_coal", (.010, .010, .011), .26, scale=22, micro=.8), "lens": B.glow("st_lens", (1., .84, .55), 7.), "fire": B.glow("st_fire", (1., .36, .08), 6.),
                      "wood": P("st_wood", (.085, .062, .045), .85, scale=9, grime=.5, micro=.8), "iron": P("st_iron", (.10, .065, .045), .7, .5, scale=16, grime=.4), "stone": P("st_stone", (.165, .158, .150), .92, scale=2.2, grime=.55, micro=.5), "bed": P("st_bed", (.035, .034, .033), .95),
                      "rail": P("st_rail", (.12, .075, .050), .6, .6, scale=12), "shine": P("st_shine", (.72, .73, .74), .14, 1, scale=6), "kerb": P("st_kerb", (.045, .048, .055), .4, .6, scale=2), "glow": B.glow("st_glow", (1., .70, .36), 9.)}
        self._casing(e, M)
        self._skirt(e, M)
        self._front(e, M)
        self._cab(e, M)
        self._tender(r, M)
        self._gear(kin, M)
        # 煙：煙囪一股往後貼著車頂，汽缸排水一小股在腳邊
        self.smoke = [plume("smoke", ((-3.2, -24., 3.3), (3.2, 3.75, 8.6)), dict(at=(0, 3.62, 4.05), v=self.speed, rise=.95, r0=.20, grow=.215, L=27., floor=1.1, dens=6.5, beat=.30, bend=4.5), e),
                      plume("cocks", ((.6, 1.2, .02), (2.7, 4.8, 1.5)), dict(at=(1.42, 4.5, .55), v=self.speed * .7, rise=.12, r0=.06, grow=.20, L=3.4, floor=.2, dens=2.2, beat=.9, cell=4.), e)]
        self.road = None
        if road:
            self.road = B.empty("road", r)
            t = track_tile(self.tile, M, self.road)
            t.location.y = -4 * self.tile
            for i in range(-16, 6):                                        # 同一段網格重複用，不佔記憶體
                q = B.empty("tile", self.road, (0, i * self.tile, 0))
                for c in list(t.children):
                    n = bpy.data.objects.new(c.name, c.data)
                    bpy.context.scene.collection.objects.link(n)
                    n.parent, n.matrix_local = q, c.matrix_local
                    for md in c.modifiers:
                        g = n.modifiers.new(md.name, md.type)
                        if md.type == "BEVEL":
                            g.width, g.segments, g.limit_method, g.angle_limit, g.harden_normals = md.width, md.segments, md.limit_method, md.angle_limit, True
        self.update(self.tstill)

    # ---- 曲線
    top = staticmethod(S.curve([-4.6, -2, 1, 2.6, 3.4, 4.2, 4.9, 5.5, 6.0, 6.32, 6.46], [3.90, 3.90, 3.88, 3.84, 3.72, 3.46, 3.10, 2.66, 2.16, 1.72, 1.50]))
    wid = staticmethod(S.curve([-4.6, -2, 1, 3, 4.5, 5.4, 6.0, 6.32, 6.46], [1.27, 1.25, 1.19, 1.17, 1.15, 1.10, .98, .80, .62]))
    sq = staticmethod(S.curve([-4.6, 1, 3, 4.5, 5.5, 6.46], [2.35, 2.3, 2.5, 3.2, 4.2, 4.6]))
    hi = staticmethod(S.curve([-6.5, -5.2, -4, -2, 0, 1.5, 3, 4, 5, 6, 6.6], [1.38, 1.42, 1.54, 1.80, 2.05, 2.21, 2.28, 2.21, 2.00, 1.72, 1.54]))
    lo = staticmethod(S.curve([-6.5, -4.5, -3, -1.5, 0, 1.3, 2.4, 3.5, 5, 6.2, 6.6], [1.20, 1.27, 1.39, 1.50, 1.54, 1.45, 1.14, .90, .84, .88, .98]))

    def on(self, y, a):
        """外殼上的點（a＝角度，π/2＝正上方）和法線。"""
        def p(y, a):
            w, t, q, z0 = float(self.wid(y)), float(self.top(y)), float(self.sq(y)), float(self.hi(y)) - .12
            c, s = math.cos(a), math.sin(a)
            return Vector((w * math.copysign(abs(c) ** (2 / q), c), y, z0 + (t - z0) * abs(s) ** (2 / q)))
        n = (p(y, a + .01) - p(y, a - .01)).cross(p(y + .02, a) - p(y - .02, a)).normalized()
        q = p(y, a)
        return q, n if n.dot(q - Vector((0, y, float(self.hi(y))))) > 0 else -n

    def _casing(self, e, M):
        y = np.concatenate([np.linspace(-4.6, 3, 90), np.linspace(3.05, 6.46, 130)])

        def sec(Y, A):
            z0 = self.hi(Y) - .12
            w, h, q = self.wid(Y), self.top(Y) - z0, self.sq(Y)
            c, s = np.cos(A), np.sin(A)
            return w * np.sign(c) * np.abs(c) ** (2 / q), z0 + np.where(s >= 0, h * np.abs(s) ** (2 / q), -.05 * np.abs(s))
        S.loft("casing", y, sec, M["blue"], e, 260)
        # 鉚釘和螺絲：沿板縫兩側
        sp = [self.on(ys + d, a) for ys in (2.45, .30, -1.75, -3.35) for d in (-.035, .035) for a in np.linspace(.12, math.pi - .12, 46)]
        C.rivets("cr", sp, .0085, M["blue"], e)
        sp = [self.on(y, a) for y in np.linspace(-4.3, 4.6, 74) for a in (.10, math.pi - .10)]
        C.rivets("cr2", sp, .010, M["blue"], e)
        # 前蓋的橫縫、鉸鏈（清煙箱用的「鱷魚嘴」）
        for yy in (5.72, 4.72):
            L = [self.on(yy, a)[0] + self.on(yy, a)[1] * .002 for a in np.linspace(.42, math.pi - .42, 60)]
            B.tube("seam", L, .006, M["rub"], e, 6)
        for a in (1.05, math.pi - 1.05):
            for yy in (5.72, 4.72):
                p, n = self.on(yy, a)
                q = B.empty("h", e, p, (1, 0, 0))
                C.finish(drum([(-.09, .020), (.09, .020)], 16, [M["black"]], q), .004, None, 2)
        # 扶手：沿外殼走、有立柱
        for s in (0, 1):
            Y = np.linspace(-4.35, 4.15, 90)
            aa = np.interp(Y, [-4.35, 2.2, 4.15], [.62, .70, .98])
            Q = [self.on(yy, a if s == 0 else math.pi - a) for yy, a in zip(Y, aa)]
            B.tube("rail", [p + n * .065 for p, n in Q], .0135, M["steel"], e, 10)
            for i in range(3, 90, 11):
                p, n = Q[i]
                bar(p, p + n * .065, .009, M["steel"], e, 10)
                C.finish(drum([(0, .024), (.010, .020), (.014, .010)], 16, [M["steel"]], B.empty("st", e, p, n)), .002, None, 1)
        # 側面小件：洗爐塞、檢修蓋、砂箱蓋、名牌、廠牌
        for s in (0, 1):
            def A(a):
                return a if s == 0 else math.pi - a
            for yy, a in ((-2.5, .72), (-3.0, .72), (-3.8, .75), (-3.8, .50), (-1.2, .74), (.9, .72), (-2.75, .42), (1.5, .44)):
                p, n = self.on(yy, A(a))
                q = B.empty("plug", e, p, n)
                C.finish(drum([(-.01, .052), (.008, .052), (.014, .042)], 32, [M["blue"]], q), .002, None, 2)
                drum([(.012, .019), (.024, .017)], 6, [M["brass"]], q)
            for yy, a, w, h in ((1.35, .36, .52, .20), (-1.0, .34, .46, .24), (-3.1, .30, .40, .20)):
                p, n = self.on(yy, A(a))
                q = B.empty("hatch", e, p, n)
                C.finish(block((0, .004, 0), (w, .012, h), [M["cab"]], q, .003), .003, None, 2)
                C.rivets("hr", [((i * (w / 2 - .02), .010, j * (h / 2 - .02)), (0, 1, 0)) for i in (-1, 0, 1) for j in (-1, 1)], .007, M["steel"], q)
            p, n = self.on(2.05, A(.62))
            q = B.empty("name", e, p, n)
            C.finish(block((0, .014, 0), (.98, .022, .185), [M["brass"]], q, .006), .006, None, 2)
            C.finish(block((0, .022, 0), (.945, .012, .150), [M["black"]], q, .003), .003, None, 1)
            B.text("MALLARD", .128, M["brass"], q, (0, .030, 0), (math.pi / 2, 0, math.pi), .004)
            p, n = self.on(-.35, A(.62))
            q = B.empty("badge", e, p, n)
            o = C.finish(drum([(0, .10), (.012, .10), (.016, .088)], 48, [M["brass"]], q), .002, None, 2)
            o.scale = (.72, 1, 1.35)
        # 雙煙囪（流線整流罩）、汽笛、安全閥、汽包蓋
        y = np.linspace(2.92, 4.02, 40)
        u = (y - 2.92) / 1.10
        w = .235 * np.clip(1 - np.abs(2 * u - 1) ** 2.6, 0, 1) ** .5 + .012
        V = []
        n = 40
        Q = [(yy, ww) for yy, ww in zip(y, w)] + [(yy, -ww) for yy, ww in zip(y[::-1], w[::-1])]
        for zz, k in ((3.30, 1.10), (3.95, 1.0), (4.075, .97), (4.09, .93), (4.09, .80), (3.80, .78)):
            V += [(x * k, 3.47 + (yy - 3.47) * k, zz - (.05 * (yy - 3.47) if zz > 3.5 else 0)) for yy, x in Q]
        m = len(Q)
        F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(5) for j in range(m)] + [tuple(range(5 * m, 6 * m))]
        o = S.mesh("chimney", V, F, M["black"], e, rest=False)
        B.bm_fix(o)
        o.data.set_sharp_from_angle(angle=.6)
        for yy in (3.24, 3.70):
            ring(B.empty("pet", e, (0, yy, 4.0), (0, 0, 1)), [(0, .150), (.10, .150), (.10, .128), (0, .128)], M["frame"], 40)
        q = B.empty("whistle", e, (0, 4.30, float(self.top(4.3)) - .02), (0, 0, 1))
        C.finish(drum([(0, .05), (.03, .05), (.04, .022), (.10, .022), (.11, .040), (.13, .040), (.14, .052), (.30, .052), (.33, .030), (.36, .012)], 28, [M["brass"]], q), .002, None, 2)
        for yy in (-3.55, -3.95):
            q = B.empty("safety", e, (0, yy, 3.88), (0, 0, 1))
            C.finish(drum([(0, .085), (.05, .085), (.06, .060), (.11, .052), (.12, .030)], 32, [M["brass"]], q), .003, None, 2)
        C.finish(block((0, -.6, 3.895), (.50, 1.9, .05), [M["cab"]], e, .02), .02, None, 3)

    def _skirt(self, e, M):
        """裙板：一張連續的鐵皮，從駕駛室繞過車頭到另一側；上緣有圓角翻進去接外殼、下緣往內捲。"""
        side = np.concatenate([np.linspace(-6.42, 3, 90), np.linspace(3.1, 5.9, 50)])
        a = np.linspace(0, math.pi / 2, 34)[1:]
        W, nose, cr = 1.335, 6.62, .72
        pl = [(W, y) for y in side] + [(W - cr + cr * math.cos(t), 5.9 + cr * math.sin(t)) for t in a]
        fr = [(x, nose + .02 * (1 - (x / (W - cr)) ** 2)) for x in np.linspace(W - cr, 0, 14)[1:]]
        half = pl + fr
        pts = np.array(half + [(-x, y) for x, y in half[-2::-1]])
        T = np.gradient(pts, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        N = np.c_[T[:, 1], -T[:, 0]]                                      # 往外
        yy = np.minimum(pts[:, 1], 6.6)
        lo, hi = self.lo(yy), self.hi(yy)
        self.sk = (pts, N, lo, hi)
        prof = []                                                      # (高度比例, 離下緣 m, 離上緣 m, 往內 m)
        for t in np.linspace(0, 1, 6):
            prof.append(("lo", .05 * (1 - math.cos(t * math.pi / 2)), .05 * (1 - math.sin(t * math.pi / 2))))
        for t in np.linspace(.12, .88, 6):
            prof.append(("mid", t, 0))
        for t in np.linspace(0, 1, 8):
            prof.append(("hi", .07 * (1 - math.sin(t * math.pi / 2)), .07 * (1 - math.cos(t * math.pi / 2))))
        for d in (.13, .24, .36):
            prof.append(("top", d, d))
        V = []
        for i in range(len(pts)):
            for kd, h, d in prof:
                z = {"lo": lo[i] + h, "mid": lo[i] + .05 + (hi[i] - lo[i] - .12) * h, "hi": hi[i] - h, "top": hi[i] + .035 * (h - .07)}[kd]
                V.append((*(pts[i] - N[i] * d), z))
        m, n = len(prof), len(pts)
        F = [(i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1) for i in range(n - 1) for j in range(m - 1)]
        o = S.mesh("skirt", V, F, M["skirt"], e)
        s = o.modifiers.new("solid", "SOLIDIFY")
        s.thickness, s.offset = .022, -1 if o.data.polygons[m * 20].normal.x > 0 else 1
        sp = []
        for i in range(2, n - 2):
            y = pts[i][1]
            if abs(pts[i][0]) < .55:
                continue
            nn = Vector((*N[i], 0))
            if i % 2:
                sp += [((*pts[i], hi[i] - .10), nn), ((*pts[i], lo[i] + .075), nn)]
        for ys in (3.9, 1.95, -.35, -2.6):
            for d in (-.035, .035):
                i = int(np.argmin(np.abs(pts[:n // 2, 1] - ys - d)))
                for z in np.arange(lo[i] + .12, hi[i] - .12, .085):
                    for sx in (-1, 1):
                        sp.append(((sx * W, ys + d, z), (sx, 0, 0)))
        C.rivets("sr", sp, .0105, M["skirt"], e)
        for sx in (-1, 1):                                              # 裙板上的加油口、檢修蓋
            for y, z in ((4.55, 1.52), (2.9, 1.62), (.85, 1.80), (-1.4, 1.66)):
                q = B.empty("oil", e, (sx * W, y, z), (sx, 0, 0))
                C.finish(ring(q, [(0, .070), (.012, .070), (.012, .046), (0, .046)], M["steel"], 32), .002, None, 1)
                drum([(.001, .046), (.003, .046)], 32, [M["glass"]], q)
            C.finish(block((sx * W, 3.3, 1.35), (.014, .62, .34), [M["cab"]], e, .004), .004, None, 2)
            C.rivets("ir", [((sx * (W + .008), 3.3 + i * .28, 1.35 + j * .14), (sx, 0, 0)) for i in (-1, -.33, .33, 1) for j in (-1, 1)], .010, M["steel"], e)
        block((0, -.2, 1.72), (2.3, 11.6, .05), [M["frame"]], e, .005)          # 底板
        for sx in (-1, 1):
            block((sx * .56, 0, 1.12), (.04, 12.4, .52), [M["frame"]], e, .005)

    def _front(self, e, M):
        for sx in (-1, 1):
            q = B.empty("buf", e, (sx * .87, 6.50, 1.05), (0, 1, 0))
            C.finish(drum([(-.1, .125), (.10, .125), (.12, .150), (.15, .150), (.16, .105), (.40, .100)], 44, [M["black"]], q), .004, None, 2)
            C.finish(drum([(.40, .070), (.52, .070)], 36, [M["steel"]], q), .002, None, 1)
            C.finish(drum([(.50, .10), (.515, .225), (.53, .232), (.545, .222), (.556, .12), (.560, .02)], 64, [M["steel"]], q), .004, None, 2)
            B.hexbolts("bb", [((.137 * math.cos(TAU * k / 4 + .78), .15, .137 * math.sin(TAU * k / 4 + .78)), (0, 1, 0), 0) for k in range(4)], .013, .016, M["steel"], q)
            # 車頭燈：白鐵皮燈箱、提把、凸透鏡、屋頂
            p, n = self.on(6.10, .96 if sx > 0 else math.pi - .96)
            q = B.empty("lamp", e, (sx * .78, 6.36, 1.70))
            block((0, -.03, -.01), (.17, .20, .03), [M["black"]], q, .006)
            C.finish(block((0, -.03, -.12), (.085, .10, .24), [M["black"]], q, .012), .012, None, 2)
            B.hexbolts("lbk", [((i * .062, -.03 + j * .07, .004), (0, 0, 1), 0) for i in (-1, 1) for j in (-1, 1)], .009, .010, M["steel"], q)
            C.finish(drum([(0, .085), (.02, .092), (.21, .092), (.225, .070), (.26, .052), (.28, .052), (.30, .030)], 32, [M["white"]], B.empty("lb", q, (0, 0, 0), (0, 0, 1))), .003, None, 2)
            f = B.empty("lf", q, (0, .075, .12), (0, 1, 0))
            C.finish(ring(f, [(0, .064), (.035, .064), (.035, .050), (0, .050)], M["brass"], 36), .002, None, 1)
            drum([(.0, .050), (.022, .047), (.034, .032), (.038, .01)], 36, [M["lens"]], f)
            B.tube("lh", B.spline([(-.085, 0, .20), (-.088, 0, .32), (-.055, 0, .395), (0, 0, .412), (.055, 0, .395), (.088, 0, .32), (.085, 0, .20)], 40), .0065, M["steel"], q, 10)
            # 掃軌器、腳踏
            plate("guard", [(6.0, .82), (6.18, .82), (6.05, .12), (5.97, .12)], sx * .74 - .012, sx * .74 + .012, M["black"], e, .003)
            block((sx * 1.10, 6.15, .56), (.34, .24, .020), [M["frame"]], e, .004)
            for yy in (6.05, 6.25):
                bar((sx * 1.10, yy, .56), (sx * 1.10, yy, .95), .013, M["frame"], e)
        C.finish(block((0, 6.60, 1.06), (2.05, .05, .30), [M["black"]], e, .01), .01, None, 2)
        C.rivets("bbr", [((x, 6.626, z), (0, 1, 0)) for x in np.linspace(-.95, .95, 24) if abs(abs(x) - .87) > .16 for z in (.94, 1.18)], .010, M["black"], e)
        for i, m in enumerate((M["gold"], M["crim"])):
            B.text("No 4468", .155, m, e, (0 - .010 * i, 6.655 - .006 * i, 1.30 - .010 * i), (math.pi / 2, 0, math.pi), .004)
        # 掛鉤、螺旋車鉤、真空軟管
        C.finish(block((0, 6.68, 1.05), (.12, .12, .16), [M["steel"]], e, .02), .02, None, 3)
        B.tube("hook", [(0, 6.72 + .10 * math.sin(t), 1.05 - .075 + .075 * math.cos(t)) for t in np.linspace(0, 3.6, 24)], np.linspace(.034, .018, 24), M["steel"], e, 12)
        for x in (-.05, .05):
            B.tube("shk", B.spline([(x, 6.74, .98), (x * 1.4, 6.80, .80), (x * .9, 6.78, .64)], 20), .014, M["steel"], e, 8)
        bar((-.09, 6.79, .72), (.09, 6.79, .72), .017, M["steel"], e)
        H = B.spline([(.30, 6.62, 1.20), (.30, 6.74, 1.22), (.31, 6.80, 1.04), (.36, 6.80, .74), (.46, 6.74, .60), (.56, 6.66, .72)], 90)
        B.tube("hose", H, [.030 + .0045 * math.sin(i * 1.9) for i in range(90)], M["rub"], e, 14)
        C.finish(drum([(-.03, .042), (.05, .042)], 20, [M["steel"]], B.empty("hc", e, H[2], (0, 1, .1))), .003, None, 1)

    def _cab(self, e, M):
        W = 1.338
        y0, y1 = -6.42, -4.35
        prof = [(W, 1.30), (W, 2.95)] + [(W * math.cos(a) ** .55, 2.95 + 1.0 * math.sin(a) ** .9) for a in np.linspace(.06, math.pi / 2, 22)]
        prof = np.array(prof + [(-x, z) for x, z in prof[-2::-1]])
        m = len(prof)
        Y = np.linspace(y0, y1, 24)
        V = [(x, y, z) for y in Y for x, z in prof]
        F = [(i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1) for i in range(23) for j in range(m - 1)]
        F.append(tuple(range(23 * m, 24 * m)))
        o = S.mesh("cab", V, F, M["cab"], e)
        B.bm_fix(o)
        o.data.set_sharp_from_angle(angle=.6)
        s = o.modifiers.new("solid", "SOLIDIFY")
        s.thickness, s.offset = .03, -1
        C.rivets("cbr", [((sx * W, y, z), (sx, 0, 0)) for sx in (-1, 1) for z in (1.42, 2.98) for y in np.linspace(y0 + .06, y1 - .05, 28)] + [((sx * W, y1 - .04, z), (sx, 0, 0)) for sx in (-1, 1) for z in np.linspace(1.5, 2.9, 20)], .0095, M["cab"], e)
        for sx in (-1, 1):
            for c in (-4.88, -5.50):                                        # 兩扇柚木框窗
                block((sx * (W + .002), c, 2.62), (.010, .50, .50), [M["glass"]], e, .002)
                for dy, dz, a, b in ((0, .275, .62, .055), (0, -.275, .62, .055), (.283, 0, .055, .50), (-.283, 0, .055, .50)):
                    C.finish(block((sx * (W + .012), c + dy, 2.62 + dz), (.030, a, b), [M["teak"]], e, .006), .006, None, 2)
                block((sx * (W + .010), c + .02, 2.62), (.016, .022, .50), [M["teak"]], e, .003)
            B.tube("cr", [(sx * (W + .055), y, 2.245) for y in np.linspace(-5.95, -4.45, 12)], .016, M["steel"], e, 12)
            for y in (-5.93, -5.2, -4.47):
                bar((sx * W, y, 2.245), (sx * (W + .055), y, 2.245), .010, M["steel"], e)
            for y in (-6.36,):
                B.tube("cv", [(sx * (W + .055), y, z) for z in np.linspace(1.45, 3.05, 12)], .017, M["steel"], e, 12)
                for z in (1.47, 3.03):
                    bar((sx * W, y, z), (sx * (W + .055), y, z), .012, M["steel"], e)
            for i, mt in enumerate((M["gold"], M["crim"], M["black"])):
                B.text("4468", .36, mt, e, (sx * (W + .010 - .003 * i), -5.22 - sx * 0 - .016 * i, 1.93 - .016 * i), (math.pi / 2, 0, sx * math.pi / 2), .002)
            q = B.empty("works", e, (sx * W, -5.22, 1.56), (sx, 0, 0))
            C.finish(drum([(0, .085), (.012, .085), (.016, .072)], 40, [M["brass"]], q), .002, None, 1).scale = (1.5, 1, .8)
            for z in (.55, .92):                                           # 腳踏板
                block((sx * 1.18, -6.15, z), (.30, .40, .022), [M["frame"]], e, .005)
            for y in (-6.32, -5.98):
                bar((sx * 1.05, y, .55), (sx * 1.05, y, 1.3), .016, M["frame"], e)
        # 車頂通風器、火箱口的光（從側門縫看得到）
        C.finish(block((0, -5.45, 3.955), (.95, .9, .045), [M["black"]], e, .015), .015, None, 3)
        l = bpy.data.lights.new("fire", "POINT")
        l.energy, l.color, l.shadow_soft_size = 90, (1, .42, .12), .15
        self.fire = lo = bpy.data.objects.new("fire", l)
        bpy.context.scene.collection.objects.link(lo)
        lo.parent, lo.location = e, (0, -6.2, 1.9)

    def _tender(self, r, M):
        self.t = t = B.empty("tender", r)
        W, y0, y1 = 1.338, -14.1, -6.95
        prof = [(W, 1.32), (W, 2.95), (W - .02, 3.10), (W - .10, 3.25), (W - .25, 3.36), (W - .42, 3.42)]
        prof = np.array(prof + [(-x, z) for x, z in prof[::-1]])
        m = len(prof)
        Y = np.linspace(y0, y1, 40)
        V = [(x, y, z) for y in Y for x, z in prof]
        F = [(i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1) for i in range(39) for j in range(m - 1)] + [tuple(range(m)), tuple(reversed(range(39 * m, 40 * m)))]
        o = S.mesh("tbody", V, F, M["tend"], t)
        B.bm_fix(o)
        o.data.set_sharp_from_angle(angle=.7)
        sp = [((sx * W, y, z), (sx, 0, 0)) for sx in (-1, 1) for y in np.linspace(y0 + .06, y1 - .06, 84) for z in (1.42, 2.93)]
        sp += [((sx * W, ys + d, z), (sx, 0, 0)) for sx in (-1, 1) for ys in (-9.1, -11.4) for d in (-.035, .035) for z in np.arange(1.52, 2.9, .085)]
        C.rivets("tr", sp, .0095, M["tend"], t)
        # 煤：一堆有稜角的塊
        rng = np.random.default_rng(8)
        VV, FF = [], []
        for i in range(620):
            bm = bmesh.new()
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1)
            q = np.array([v.co[:] for v in bm.verts]) * (1 + rng.uniform(-.35, .3, (12, 1)) if len(bm.verts) == 12 else 1) * rng.uniform(.6, 1.2, 3)
            y = rng.uniform(-11.2, -7.25)
            x = rng.uniform(-.92, .92)
            z = 3.30 + .30 * (1 - (x / .95) ** 2) * math.sin(math.pi * min(1, (y + 11.5) / 4.6)) + rng.uniform(-.05, .05)
            k = len(VV)
            VV += [tuple(v) for v in q * rng.uniform(.06, .13) + (x, y, z)]
            FF += [tuple(k + v.index for v in f.verts) for f in bm.faces]
            bm.free()
        S.mesh("coal", VV, FF, M["coal"], t, rest=False).data.polygons.foreach_set("use_smooth", [False] * len(FF))
        for y in (-12.0, -13.2):                                          # 加水口
            q = B.empty("fill", t, (0, y, 3.42), (0, 0, 1))
            C.finish(drum([(0, .26), (.06, .26), (.075, .235)], 48, [M["black"]], q), .006, None, 2)
            bar((-.22, .085, 0), (.22, .085, 0), .014, M["steel"], q)
        # 駕駛室和煤水車之間的風琴擋布
        n = 9
        for i in range(n):
            y = -6.90 + .44 * i / (n - 1)
            w = 1.24 + (.028 if i % 2 else 0)
            Q = [(w, 1.5), (w, 2.9), (w * .8, 3.36), (0, 3.52), (-w * .8, 3.36), (-w, 2.9), (-w, 1.5)]
            B.tube("gang", B.spline([(x, y, z) for x, z in Q], 60), .034, M["rub"], t, 8)
        # 外框架、軸箱、疊板彈簧、輪子
        for sx in (-1, 1):
            pts = [(-14.0, 1.32), (-14.0, .92)]
            for w in (-13.15, -11.45, -9.75, -8.05):
                pts += [(w - .62, .80), (w - .40, .62), (w - .17, .48), (w - .17, .40), (w + .17, .40), (w + .17, .48), (w + .40, .62), (w + .62, .80)]
            pts += [(-7.05, .92), (-7.05, 1.32)]
            plate("tf", pts, sx * 1.10, sx * 1.135, M["frame"], t, .005)
            C.rivets("tfr", [((sx * 1.137, y, 1.24), (sx, 0, 0)) for y in np.linspace(-13.9, -7.15, 58)], .010, M["frame"], t)
            for w in (-13.15, -11.45, -9.75, -8.05):
                C.finish(block((sx * 1.18, w, .635), (.16, .27, .30), [M["black"]], t, .018), .018, None, 3)
                C.finish(block((sx * 1.27, w, .60), (.030, .19, .17), [M["frame"]], t, .008), .008, None, 2)
                B.hexbolts("ab", [((sx * 1.286, w + i * .075, .60 + j * .065), (sx, 0, 0), 0) for i in (-1, 1) for j in (-1, 1)], .010, .012, M["steel"], t)
                for j in range(7):                                         # 疊板彈簧：越上面越長，微彎
                    L = .20 + .072 * j
                    P = [(sx * 1.19, w + u * L, .83 + .021 * j + .10 * (u * L / .63) ** 2) for u in np.linspace(-1, 1, 14)]
                    B.tube("leaf", P, .0105, M["frame"], t, 4).scale = (1, 1, 1)
                block((sx * 1.19, w, .90), (.10, .11, .20), [M["black"]], t, .008)
                for d in (-.63, .63):
                    bar((sx * 1.19, w + d, .98), (sx * 1.19, w + d, 1.27), .017, M["steel"], t)
        self.tw = [self._wheel(self.k, w, self.RW, s, 12, M, None, .30) for w in (-13.15, -11.45, -9.75, -8.05) for s in (-1, 1)]

    def _wheel(self, par, y, R, sx, ns, M, crank=None, hub=.24):
        """輪子：車削的輪箍（有踏面和輪緣）、錐形輻條、輪轂；動輪加曲柄座和月牙形平衡塊。回傳會轉的空物件。"""
        ax = B.empty("axle", par, (sx * .7525, y, R), (sx, 0, 0))
        e = B.empty("spin", ax)
        T = .075
        ring(e, [(-.075, R + .028), (-.050, R + .030), (-.040, R + .006), (.062, R), (.070, R - .010), (.070, R - T), (-.075, R - T)], M["steel"], 96)
        ring(e, [(-.055, R - T + .002), (.055, R - T + .002), (.055, R - T - .050), (.030, R - T - .068), (-.030, R - T - .068), (-.055, R - T - .050)], M["red"], 96)
        rh = hub * R * .62
        C.finish(drum([(-.09, rh), (.085, rh), (.105, rh * .82), (.108, rh * .5)], 48, [M["red"]], e), .008, None, 3)
        C.finish(drum([(.10, rh * .46), (.135, rh * .46), (.142, rh * .36)], 36, [M["steel"]], e), .004, None, 2)
        V, F = [], []
        seg = 12
        for i in range(ns):
            a = TAU * (i + .5) / ns
            u, w = Vector((math.cos(a), 0, math.sin(a))), Vector((-math.sin(a), 0, math.cos(a)))
            k0 = len(V)
            S_ = np.linspace(rh * .9, R - T - .055, 9)
            for j, s in enumerate(S_):
                q = j / 8
                hw = .034 * R * (1.28 - .55 * q) + .020 * R * (q > .9) + .012 * R * (j == 0)
                hy = .046 - .010 * q
                V += [tuple(u * s + w * hw * math.cos(TAU * c / seg) + Vector((0, 1, 0)) * hy * math.sin(TAU * c / seg)) for c in range(seg)]
            F += [(k0 + j * seg + c, k0 + j * seg + (c + 1) % seg, k0 + (j + 1) * seg + (c + 1) % seg, k0 + (j + 1) * seg + c) for j in range(8) for c in range(seg)]
        B.bm_fix(S.mesh("spokes", V, F, M["red"], e, rest=False))
        if crank is not None:
            ph, pin, out = crank
            cx, cz = -sx * math.cos(ph) * pin, math.sin(ph) * pin
            # 曲柄座
            n = 22
            d = math.atan2(cz, cx)
            Q = [(rh * .95 * math.cos(t), rh * .95 * math.sin(t)) for t in np.linspace(d + 1.75, d + TAU - 1.75, n)] + [(cx + .135 * math.cos(t), cz + .135 * math.sin(t)) for t in np.linspace(d - 1.4, d + 1.4, n)]
            bm = bmesh.new()
            f = bm.faces.new([bm.verts.new((x, .095, z)) for x, z in Q])
            g = bmesh.ops.extrude_face_region(bm, geom=[f])
            for v in (v for v in g["geom"] if isinstance(v, bmesh.types.BMVert)):
                v.co.y = -.02
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            me = bpy.data.meshes.new("boss")
            bm.to_mesh(me)
            bm.free()
            me.materials.append(M["red"])
            o = bpy.data.objects.new("boss", me)
            bpy.context.scene.collection.objects.link(o)
            o.parent = e
            C.finish(o, .010, None, 2)
            q = B.empty("pin", e, (cx, 0, cz))
            C.finish(drum([(.09, .066), (out, .066), (out + .012, .058)], 32, [M["rod"]], q), .003, None, 2)
            # 平衡塊：和曲柄相對的月牙
            ri, ro, w = R * .60, R - T - .03, .62
            A = np.linspace(d + math.pi - w, d + math.pi + w, 28)
            Q = [(ro * math.cos(t), ro * math.sin(t)) for t in A] + [((ri + (ro - ri) * (abs(t - d - math.pi) / w) ** 2) * math.cos(t), (ri + (ro - ri) * (abs(t - d - math.pi) / w) ** 2) * math.sin(t)) for t in A[::-1][1:-1]]
            for yy0, yy1 in ((.035, .066),):
                VV = [(x, yy, z) for yy in (yy0, yy1) for x, z in Q]
                m = len(Q)
                o = S.mesh("bal", VV, [tuple(range(m)), tuple(reversed(range(m, 2 * m)))] + [(j, (j + 1) % m, m + (j + 1) % m, m + j) for j in range(m)], M["red"], e, rest=False)
                B.bm_fix(o)
                C.finish(o, .006, None, 2)
        return e, R, sx

    def _rod(self, par, L, h0, h1, r0, r1, x0, x1, M, name):
        """連桿：兩端圓眼、中間錐形工字斷面，原點在 r0 那端，往 +y 長。"""
        e = B.empty(name, par)
        plate(name, [(r0 * .7, -h0), (L - r1 * .7, -h1), (L - r1 * .7, h1), (r0 * .7, h0)], x0, x1, M["rod"], e, .005, (.022, .012))
        for y, rr in ((0, r0), (L, r1)):
            q = B.empty("eye", e, ((x0 + x1) / 2, y, 0), (math.copysign(1, x1), 0, 0))
            w = abs(x1 - x0) / 2 + .010
            C.finish(drum([(-w, rr), (w, rr)], 44, [M["rod"]], q), .008, None, 3)
            C.finish(drum([(w, rr * .60), (w + .010, rr * .60), (w + .016, rr * .45)], 32, [M["brass"]], q), .003, None, 2)
            q2 = B.empty("cup", e, ((x0 + x1) / 2, y, rr - .006), (0, 0, 1))
            C.finish(drum([(0, .026), (.030, .026), (.036, .016)], 20, [M["brass"]], q2), .003, None, 1)
        return e

    def _gear(self, e, M):
        self.wh = [self._wheel(e, y, self.RD, s, 20, M, (.0 if s > 0 else -math.pi / 2, self.RC, .245 if i != 1 else .350), .26) for i, y in enumerate(self.DR) for s in (-1, 1)]
        self.wh += [self._wheel(e, y, self.RB, s, 10, M, None, .30) for y in (4.95, 3.05) for s in (-1, 1)]
        self.wh += [self._wheel(e, -5.72, self.RT, s, 10, M, None, .30) for s in (-1, 1)]
        self.side = []
        for s in (-1, 1):
            d = {}
            xc, xm = s * self.XC, s * self.XM
            d["cpl"] = B.empty("cpl", e)
            for a, b in ((self.DR[2], self.DR[1]), (self.DR[1], self.DR[0])):
                q = self._rod(d["cpl"], b - a, .062, .062, .115, .115, xc - s * .028, xc + s * .028, M, "couple")
                q.location.y = a - self.DR[1]
            d["main"] = self._rod(e, self.LM, .085, .058, .150, .095, xm - s * .032, xm + s * .032, M, "main")
            # 十字頭、活塞桿、導軌、汽缸
            h = d["head"] = B.empty("head", e, (0, 0, self.ZA))
            C.finish(block((xm, 0, 0), (.15, .30, .20), [M["steel"]], h, .015), .015, None, 3)
            C.finish(block((xm, 0, .135), (.17, .40, .055), [M["brass"]], h, .008), .008, None, 2)
            q = B.empty("xp", h, (xm, 0, 0), (s, 0, 0))
            C.finish(drum([(.06, .062), (.095, .062), (.105, .045)], 6, [M["steel"]], q), .004, None, 1)
            bar((xm, .1, 0), (xm, 1.75, 0), .040, M["rod"], h, 24)
            plate("arm", [(-.05, -.08), (.05, -.08), (.035, -.34), (-.035, -.34)], xm + s * .075, xm + s * .105, M["rod"], h, .004)
            for z in (.19, .245):
                C.finish(block((xm, 2.45, self.ZA + z), (.13, 1.55, .045), [M["steel"]], e, .006), .006, None, 2)
            block((xm - s * .06, 1.66, self.ZA + .22), (.26, .07, .24), [M["frame"]], e, .008)
            q = B.empty("cyl", e, (xm - s * .02, 0, self.ZA), (0, 1, 0))
            C.finish(drum([(3.32, .10), (3.40, .215), (3.42, .245), (3.50, .245), (3.52, .22), (4.42, .22), (4.44, .245), (4.52, .245), (4.54, .20), (4.58, .10)], 64, [M["black"]], q), .006, None, 2)
            for yy, nn in ((3.42, -1), (4.52, 1)):
                B.hexbolts("cb", [((.228 * math.cos(TAU * k / 14), yy, .228 * math.sin(TAU * k / 14)), (0, nn, 0), 0) for k in range(14)], .013, .016, M["steel"], q)
            for yy in (3.55, 4.40):                                        # 排水閥
                bar((xm, yy, self.ZA - .20), (xm, yy, self.ZA - .36), .018, M["brass"], e)
                bar((xm, yy, self.ZA - .36), (xm + s * .06, yy + .10, self.ZA - .44), .012, M["brass"], e)
            # 回曲柄、偏心桿、月牙板、合併桿
            d["ret"] = B.empty("ret", e)
            plate("ret", [(-.045, -.06), (.045, -.06), (.035, .27), (-.035, .27)], xm + s * .05, xm + s * .085, M["rod"], d["ret"], .006)
            d["ecc"] = self._rod(e, 1.94, .034, .034, .058, .052, xm + s * .095, xm + s * .130, M, "ecc")
            d["link"] = B.empty("link", e, (0, 1.12, 1.56))
            pts = [(.060 + .10 * math.cos(t), .30 * math.sin(t)) for t in np.linspace(-1.25, 1.25, 14)]
            plate("exp", [(a - .10, b) for a, b in pts] + [(a - .185, b * .94) for a, b in pts[::-1]], xm + s * .02, xm + s * .06, M["rod"], d["link"], .005)
            plate("foot", [(-.05, -.24), (.03, -.24), (.03, -.53), (-.03, -.53)], xm + s * .06, xm + s * .09, M["rod"], d["link"], .005)
            d["lev"] = self._rod(e, .78, .030, .024, .042, .038, xm + s * .110, xm + s * .135, M, "lever")
            d["s"], d["ph"] = s, .0 if s > 0 else -math.pi / 2
            self.side.append(d)
            # 閘瓦、砂管、從輪軸箱
            for y in self.DR:
                yy = y - self.RD - .055
                plate("brake", [(yy + .02, 1.30), (yy + .075, 1.30), (yy + .10, 1.02), (yy + .075, .74), (yy + .01, .74), (yy + .025, 1.02)], s * .70, s * .80, M["frame"], e, .008)
                B.tube("sand", B.spline([(s * .80, y + self.RD + .16, 1.5), (s * .80, y + self.RD + .10, .9), (s * .76, y + self.RD * .62, .10)], 24), .016, M["frame"], e, 8)
            C.finish(block((s * 1.02, -5.72, .56), (.22, .34, .36), [M["black"]], e, .02), .02, None, 3)
            plate("trail", [(-6.40, 1.2), (-4.6, 1.2), (-5.1, .74), (-6.3, .74)], s * .96, s * .99, M["frame"], e, .005)
            bar((s * .98, -4.2, .42), (s * .98, 1.7, .42), .018, M["frame"], e)

    def height(self, t):
        return 0.

    def update(self, t):
        s = self.speed * t
        for e, R, sx in self.wh + self.tw:
            e.rotation_euler = (0, -sx * s / R, 0)
        th = s / self.RD
        for d in self.side:
            a = d["ph"] - th
            pin = Vector((self.DR[1] + self.RC * math.cos(a), self.ZA + self.RC * math.sin(a)))
            d["cpl"].location = (0, pin.x, pin.y)
            hy = pin.x + math.sqrt(self.LM ** 2 - (self.ZA - pin.y) ** 2)
            d["main"].location = (0, pin.x, pin.y)
            d["main"].rotation_euler = (math.atan2(self.ZA - pin.y, hy - pin.x), 0, 0)
            d["head"].location.y = hy
            # 回曲柄末端：離軸心 .2、落後曲柄 90 度
            E = Vector((self.DR[1] + .20 * math.cos(a - math.pi / 2), self.ZA + .20 * math.sin(a - math.pi / 2)))
            v = E - pin
            d["ret"].location = (0, pin.x, pin.y)
            d["ret"].rotation_euler = (math.atan2(v.y, v.x) - math.pi / 2, 0, 0)
            d["ret"].scale = (1, 1, v.length / .25)
            Pv = Vector((1.12, 1.56))
            Q = circ2(E, 1.94, Pv, .50, -1)                                          # 桿長要讓兩圓全程相交，太短會卡住頓一下
            d["ecc"].location = (0, E.x, E.y)
            d["ecc"].rotation_euler = (math.atan2(Q.y - E.y, Q.x - E.x), 0, 0)
            f = Q - Pv
            swing = math.atan2(f.x, -f.y)
            d["link"].rotation_euler = (swing, 0, 0)
            lo = Vector((hy, self.ZA - .33))
            hi = Vector((2.62 + .09 * math.sin(swing * 2) + .12 * (hy - 2.36), lo.y + .74))
            v = hi - lo
            d["lev"].location = (0, lo.x, lo.y)
            d["lev"].rotation_euler = (math.atan2(v.y, v.x), 0, 0)
        # 彈簧上的車身：三個不同頻率的小晃動，煤水車慢一點、方向錯開
        n = .006 * math.sin(t * 9.1) + .004 * math.sin(t * 14.3 + 1)
        self.e.location = (.006 * math.sin(t * 6.3), .010 * math.sin(2 * th), n)
        self.e.rotation_euler = (.0010 * math.sin(t * 7.7 + .4), .0040 * math.sin(t * 5.1), .0011 * math.sin(t * 6.3 + 1.2))
        self.t.location = (.008 * math.sin(t * 5.6 - .8), 0, .006 * math.sin(t * 8.3 - 1.1))
        self.t.rotation_euler = (0, .0050 * math.sin(t * 4.6 - .9), 0)
        self.fire.data.energy = 90 * (1 + .25 * math.sin(t * 23) * math.sin(t * 9.7))
        for _, clock in self.smoke:
            clock(t)
        if self.road:
            self.road.location.y = -(s % self.tile)


# ---------------------------------------------------------------- 協和號
def duct(name, st, mat, parent, seg=72):
    """一整圈的殼，可以有內壁：st＝[(y, 半寬, 半高, 方圓度, x, z)…]，從外壁後面走到前緣、再翻進去。"""
    A = np.linspace(0, TAU, seg, endpoint=False)
    V = []
    for y, rx, rz, e, cx, cz in st:
        x, z = S.superellipse(A, rx, rz, rz, e)
        V += [(cx + a, y, cz + b) for a, b in zip(x, z)]
    F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(st) - 1) for k in range(seg)]
    o = S.mesh(name, V, F, mat, parent)
    o.data.set_sharp_from_angle(angle=.7)
    return o


def flame(parent, at, r, L, col, core, n=6):
    """加力燃燒的火焰：外層淡、越靠邊越透明；裡面一串震波鑽石。往 −y 噴。回傳設定亮度的函數。"""
    e = B.empty("flame", parent, at)
    amps = []
    for nm, R, LL, c, st, pw in (("fl_out", 1.0, 1., col, 2.6, 2.0), ("fl_in", .62, .70, core, 7., 1.7)):
        k = S.Nodes(nm)
        k.b.inputs["Base Color"].default_value, k.b.inputs["Specular IOR Level"].default_value = (0, 0, 0, 1), 0.
        k.put(k.b.inputs["Emission Color"], c)
        lw = k.N.new("ShaderNodeLayerWeight")
        lw.inputs[0].default_value = .35
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(k.rest(), sp.inputs[0])
        v = k.N.new("ShaderNodeValue")
        fade = k.math("POWER", k.ramp(sp.outputs[1], -L * LL, 0), 1.7)
        k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", k.math("MULTIPLY", k.math("POWER", k.math("SUBTRACT", 1., lw.outputs["Facing"]), pw), fade), k.math("MULTIPLY", v.outputs[0], .8), True))
        k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", v.outputs[0], st))
        k.m.surface_render_method = "BLENDED"
        y = np.linspace(0, 1, 40)
        rr = r * R * (1 + .16 * np.sin(y * 34) * np.exp(-3 * y)) * (1 - y ** 1.6) ** .8 + .004
        o = S.mesh(nm, [(a * math.cos(t), -q * L * LL, a * math.sin(t)) for q, a in zip(y, rr) for t in np.linspace(0, TAU, 32, endpoint=False)],
                   [(i * 32 + j, i * 32 + (j + 1) % 32, (i + 1) * 32 + (j + 1) % 32, (i + 1) * 32 + j) for i in range(39) for j in range(32)], k.m, e)
        o.visible_shadow = False
        amps.append((v.outputs[0], 1.))
    k = S.Nodes("diamond")
    k.b.inputs["Base Color"].default_value, k.b.inputs["Specular IOR Level"].default_value = (0, 0, 0, 1), 0.
    k.put(k.b.inputs["Emission Color"], (1., .62, .34))
    lw = k.N.new("ShaderNodeLayerWeight")
    lw.inputs[0].default_value = .5
    v = k.N.new("ShaderNodeValue")
    k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", k.math("POWER", k.math("SUBTRACT", 1., lw.outputs["Facing"]), 3.2), k.math("MULTIPLY", v.outputs[0], .55), True))
    k.put(k.b.inputs["Emission Strength"], 9.)
    k.m.surface_render_method = "BLENDED"
    for i in range(n):
        q = r * (.60 - .060 * i)
        y0 = -r * (1.1 + 1.62 * i)
        P = [(1.5 * math.cos(w_), abs(math.sin(w_)) ** 1.25 + .004) for w_ in np.linspace(math.pi, 0, 17)]
        o = S.mesh("dia", [(q * b * math.cos(t), y0 + a * r * .72, q * b * math.sin(t)) for a, b in P for t in np.linspace(0, TAU, 24, endpoint=False)], [(a * 24 + j, a * 24 + (j + 1) % 24, (a + 1) * 24 + (j + 1) % 24, (a + 1) * 24 + j) for a in range(16) for j in range(24)], k.m, e, rest=False)
        o.visible_shadow = False
    amps.append((v.outputs[0], .8))
    l = bpy.data.lights.new("burn", "POINT")
    l.color, l.shadow_soft_size = (1, .5, .2), r
    l.specular_factor = 0.                                                # 不然亮面漆上會映出一顆亮球
    o = bpy.data.objects.new("burn", l)
    bpy.context.scene.collection.objects.link(o)
    o.parent, o.location = e, (0, -r * 2, 0)

    def level(a):
        for s_, g in amps:
            s_.default_value = max(0., a) * g
        l.energy = 2600 * r * r * max(0., a)
        e.scale = (1, .55 + .45 * a, 1)
    return level


class Concorde:
    """協和號（照三視圖量的尺寸：長 61.66、翼展 25.6、機身寬 2.87 高 3.32 公尺）。不畫任何航空公司的標誌。
    update(t)：垂下的機鼻抬平 → 擋風罩升起 → 加力燃燒點燃 → 副翼先動、機身慢半拍才傾斜。"""
    tstill, t0, dt = 7.2, .5, .74
    d0 = 30.8                                                            # 模型 y ＝ d0 − 離機鼻的距離
    HX = 7.35                                                            # 機鼻鉸鏈

    W = staticmethod(S.curve([0, .5, 2, 4, 6, 7.5, 10, 13, 40, 46, 52, 57, 61, 61.66], [.012, .11, .36, .65, .92, 1.10, 1.32, 1.435, 1.435, 1.28, .84, .42, .09, .02]))
    TOP = staticmethod(S.curve([0, .5, 3, 5.4, 6.6, 7.6, 9, 12, 14, 44, 52, 57, 61.66], [-.62, -.52, -.10, .22, .62, 1.06, 1.40, 1.62, 1.66, 1.66, 1.50, 1.28, .98]))
    BOT = staticmethod(S.curve([0, .5, 3, 5.4, 8, 13, 40, 46, 52, 57, 61.66], [-.66, -.76, -1.02, -1.20, -1.42, -1.66, -1.66, -1.36, -.50, .28, .94]))
    LE = [(.3, 15.8), (1.35, 17.4), (2.0, 20.1), (3.06, 23.4), (4.35, 27.2), (5.9, 31.3), (7.4, 34.6), (9.06, 37.3), (11.06, 40.3), (12.3, 43.0), (12.8, 45.6)]
    HL = 44.9                                                            # 升降副翼的鉸鏈線

    def zw(self, s):
        return -1.02 - .95 * (np.asarray(s, float) / 12.8) ** 1.8

    def __init__(self, parent=None):
        P = C.paint
        self.root = r = B.empty("concorde", parent)
        Y = lambda d: self.d0 - d  # noqa: E731
        white = (.80, .805, .80)
        M = self.M = {"fus": livery("cc_fus", white, [Y(d) for d in (9.6, 13.2, 17, 21.5, 26, 30.5, 35, 39.5, 44, 48.5, 53)], None, .20, .022, .6, cells=(50, 2.2, 1.12), soot=(Y(50), Y(60))), "nose": livery("cc_nose", white, [Y(d) for d in (1.35, 4.3)], None, .20, .012, .35),
                      "wing": livery("cc_wing", (.70, .705, .70), [Y(d) for d in (24, 29, 34, 39, 43.2, self.HL)] + [(0, v) for v in (2.35, 4.2, 7.15, 9.75, 12.1)], None, .26, .026, 1., cells=(1.45, 2.45, 50), soot=(Y(41.5), Y(47.5))), "fin": livery("cc_fin", white, [Y(d) for d in (48.2, 51.6, 54.6)] + [(2, 3.4), (2, 5.2)], None, .2, .022, .6, cells=(50, 1.7, 1.75)),
                      "nac": livery("cc_nac", (.60, .605, .60), [Y(d) for d in (38.2, 41, 44.2)], None, .30, .022, 1., cells=(50, 1.4, .55), soot=(Y(41), Y(46.5))), "navy": P("cc_navy", (.010, .020, .075), .22, coat=.8, scale=1.), "red": P("cc_red", (.45, .015, .018), .22, coat=.8, scale=1.),
                      "glass": P("cc_glass", (.008, .012, .018), .05, coat=1), "dark": P("cc_dark", (.030, .031, .034), .5, .4, scale=3), "ti": P("cc_ti", (.20, .165, .135), .34, 1, scale=3, grime=.5), "steel": P("cc_steel", (.55, .55, .56), .26, 1, scale=5, grime=.2),
                      "grey": P("cc_grey", (.20, .205, .21), .45, scale=2), "lamp": B.glow("cc_lamp", (1, .95, .85), 12.), "rl": B.glow("cc_rl", (1, .05, .03), 14.), "gl": B.glow("cc_gl", (.05, 1, .3), 14.), "warm": B.glow("cc_warm", (1., .80, .52), 1.6)}

        def sec(Yv, A, grow=0.):
            d = self.d0 - Yv
            t, b, w = self.TOP(d), self.BOT(d), self.W(d)
            c = (t + b) / 2 - .06 * (t - b)
            x, z = S.superellipse(A, w + grow, t - c + grow, c - b + grow, 2.0)
            return x, c + z
        self.sec = sec
        dd = np.concatenate([np.linspace(self.HX, 14, 70), np.linspace(14.3, 43, 90), np.linspace(43.3, 61.66, 70)])
        S.loft("fuselage", Y(dd)[::-1], sec, M["fus"], r, 160)
        n = self.nose = B.empty("nose", r, (0, Y(self.HX), -.75))              # 機鼻：獨立一段，繞鉸鏈轉
        dn = np.concatenate([[0, .04, .10, .2, .35], np.linspace(.5, self.HX - .015, 80)])
        o = S.loft("nosecone", Y(dn)[::-1], sec, M["nose"], n, 160)
        o.location = (0, -Y(self.HX), .75)
        self.nose_o = o

        def patch(name, d0, d1, a0, a1, off, mat, par, nd=24, na=24, taper=0.):
            """貼著外殼的一塊（玻璃、色帶、門）：從外殼往外浮 off。"""
            V = []
            for d in np.linspace(d0, d1, nd):
                q = taper * (d1 - d) / (d1 - d0)
                for a in np.linspace(a0 + q, a1 - q, na):
                    x, z = sec(np.array(Y(d)), np.array(a), off)
                    V.append((float(x), Y(d), float(z)))
            o = S.mesh(name, V, [(i * na + j, (i + 1) * na + j, (i + 1) * na + j + 1, i * na + j + 1) for i in range(nd - 1) for j in range(na - 1)], mat, par)
            B.bm_fix(o)
            if sum(p.normal.z if abs(a0 + a1 - math.pi) < .1 else p.normal.x * math.cos((a0 + a1) / 2) for p in o.data.polygons) < 0:
                o.data.flip_normals()
            return o
        # 擋風罩（可收放的玻璃）＋框
        v = self.visor = B.empty("visor", n)
        o = patch("visor", 5.25, 7.30, .86, math.pi - .86, .012, M["glass"], v, 24, 40, .22)
        o.location = (0, -Y(self.HX), .75)
        for a in (.86, 1.22, math.pi / 2, math.pi - 1.22, math.pi - .86):
            L = []
            for d in np.linspace(5.25, 7.30, 16):
                q = .22 * (7.30 - d) / 2.05
                aa = math.pi / 2 + (a - math.pi / 2) * (1 - q / (math.pi / 2 - .86))
                x, z = sec(np.array(Y(d)), np.array(aa), .014)
                L.append((float(x), Y(d) - Y(self.HX), float(z) + .75))
            B.tube("vf", L, .016, M["steel"], v, 8)
        patch("flatwin", 7.40, 7.80, .98, math.pi - .98, .008, M["glass"], r, 6, 30)            # 擋風罩放下時看到的平面前窗
        for a in (.98, 1.28, math.pi / 2, math.pi - 1.28, math.pi - .98):
            L = [tuple(float(q) for q in (sec(np.array(Y(d)), np.array(a), .012)[0], Y(d), sec(np.array(Y(d)), np.array(a), .012)[1])) for d in np.linspace(7.40, 7.80, 6)]
            B.tube("ff", L, .020, M["fus"], r, 8)
        for s in (-1, 1):                                                      # 駕駛艙側窗
            for d0, d1 in ((7.52, 8.02), (8.10, 8.62)):
                a = .62
                patch("sidewin", d0, d1, *((a, a + .36) if s > 0 else (math.pi - a - .36, math.pi - a)), .010, M["glass"], r, 8, 10)
        q = B.empty("pitot", n, (0, Y(0) - Y(self.HX), -.64 + .75), (0, 1, 0))
        C.finish(drum([(-.25, .055), (.2, .034), (1.15, .020), (1.16, .012)], 24, [M["steel"]], q), .002, None, 1)
        # 客艙窗：小圓角窗，一側 46 扇；窗後有暖光。門、色帶
        for s in (-1, 1):
            V, F = [], []
            W2, F2 = [], []
            for i in range(58):
                d = 11.9 + i * .535
                if min(abs(d - 13.6), abs(d - 26.4), abs(d - 40.6)) < .55:
                    continue
                for (VV, FF, k, off) in ((V, F, 1., .012), (W2, F2, 1.42, .007)):
                    i0 = len(VV)
                    for t in np.linspace(0, TAU, 20, endpoint=False):
                        a = .315 + .036 * k * math.copysign(abs(math.sin(t)) ** .7, math.sin(t))
                        x, z = sec(np.array(Y(d)), np.array(a if s > 0 else math.pi - a), off)
                        VV.append((float(x), Y(d) + .080 * k * math.copysign(abs(math.cos(t)) ** .7, math.cos(t)), float(z)))
                    FF.append(tuple(range(i0, i0 + 20)) if s < 0 else tuple(reversed(range(i0, i0 + 20))))
            S.mesh("win", V, F, M["glass"], r)
            S.mesh("wframe", W2, F2, M["steel"], r)
            for a0, a1, mt in ((-.10, .005, "navy"), (-.145, -.118, "red")):
                patch("stripe", 9.2, 45.5, *((a0, a1) if s > 0 else (math.pi - a1, math.pi - a0)), .005, M[mt], r, 120, 4)
            for d in (13.6, 26.4, 40.6):                                          # 門：四邊凹縫、把手、小窗
                E = [(d - .38, -.42), (d + .38, -.42), (d + .38, .78), (d - .38, .78)]
                Q = []
                for (d1, a1), (d2, a2) in zip(E, E[1:] + E[:1]):
                    Q += [(d1 + (d2 - d1) * u, a1 + (a2 - a1) * u) for u in np.linspace(0, 1, 16, endpoint=False)]
                L = []
                for dq, a in Q + Q[:2]:
                    x, z = sec(np.array(Y(dq)), np.array(a if s > 0 else math.pi - a), .004)
                    L.append((float(x), Y(dq), float(z)))
                B.tube("door", L, .014, M["dark"], r, 6)
                x, z = sec(np.array(Y(d + .2)), np.array(.08 if s > 0 else math.pi - .08), .02)
                block((float(x), Y(d + .2), float(z)), (.03, .22, .06), [M["steel"]], r, .01)
            x, z = sec(np.array(Y(18.2)), np.array(.62 if s > 0 else math.pi - .62), .006)
            t = B.text("CONCORDE", .72, M["navy"], r, (float(x), Y(18.2), float(z)), (math.pi / 2 - .62, 0, s * math.pi / 2), .004)
            t.rotation_euler = (Matrix.Rotation(s * math.pi / 2, 3, "Z") @ Matrix.Rotation(math.pi / 2 - .52, 3, "X")).to_euler()
        # 機翼：蛋形前緣（ogee），左右各一片；後緣的升降副翼直接推頂點
        self.wings = []
        for s in (-1, 1):
            st = []
            for sp, d in self.LE:
                te = 47.5 - 1.0 * (sp / 12.8) ** 2
                th = .036 * (te - d) * .5 * (1 - .25 * sp / 12.8)
                z = float(self.zw(sp))
                st.append(((s * sp, Y(d), z - .012 * (te - d) * .5), (s * sp, Y(te), z), max(.028, th)))
            o = S.foil("wing", st, M["wing"], r, 176, 16)
            B.bm_fix(o)
            self.wings.append((o, np.array([v.co[:] for v in o.data.vertices]), s))
            k = np.arange(len(self.LE), dtype=float)
            u = np.linspace(1.2, len(self.LE) - 1, 90)
            ls, ld = S.curve(k, [a for a, _ in self.LE])(u), S.curve(k, [b for _, b in self.LE])(u)
            B.tube("lead", [(s * a, Y(b) + .012, float(self.zw(a)) - .012 * (47.5 - b) * .5) for a, b in zip(ls, ld)], .030, M["steel"], r, 10)
            block((s * 12.80, Y(46.0), float(self.zw(12.8))), (.05, .5, .08), [M["gl"] if s > 0 else M["rl"]], r, .02)
            for a in (3.0, 8.4, 11.0):                                      # 副翼致動器整流罩
                q = B.empty("act", r, (s * a, Y(44.6), float(self.zw(a)) - .10))
                S.loft("fair", np.linspace(-1.1, 1.0, 26), lambda y_, A: S.superellipse(A, .13 * np.sqrt(np.clip(1 - (y_ / 1.12) ** 2, 0, 1)) + .004, .15 * np.sqrt(np.clip(1 - (y_ / 1.12) ** 2, 0, 1)) + .004, .17 * np.sqrt(np.clip(1 - (y_ / 1.12) ** 2, 0, 1)) + .004, 2.), M["wing"], q, 24)
        self._nacelles(r, M, Y)
        self._fin(r, M, Y)
        # 小件：天線、排水管、機背整流脊、尾部保險輪蓋、防撞燈
        for d, a, h in ((15.5, math.pi / 2, .34), (31, math.pi / 2, .30), (20, -math.pi / 2, .34), (12.2, -math.pi / 2, .28)):
            x, z = sec(np.array(Y(d)), np.array(a))
            sg = 1 if a > 0 else -1
            S.foil("ant", [((0, Y(d) + .26, float(z) - .02 * sg), (0, Y(d) - .26, float(z) - .02 * sg), .035), ((0, Y(d) + .02, float(z) + h * sg), (0, Y(d) - .24, float(z) + h * sg), .018)], M["fus"], r, 24, 6)
        for d0, d1, w in ((26.5, 35.5, .20), (36.5, 39, .16)):
            S.loft("spine", np.linspace(Y(d1), Y(d0), 60), lambda y_, A, a=Y(d1), b=Y(d0), w=w: (lambda x, z: (x, 1.635 + z))(*S.superellipse(A, w * np.clip(4 * (y_ - a) * (b - y_) / (b - a) ** 2, 0, 1) ** .3 + .002, .11 * np.clip(4 * (y_ - a) * (b - y_) / (b - a) ** 2, 0, 1) ** .4 + .001, .05, 2.)), M["fus"], r, 32)
        for d, z in ((30.2, -1.70), (33, 1.72)):
            C.finish(drum([(0, .10), (.06, .10), (.13, .05)], 24, [M["rl"]], B.empty("bcn", r, (0, Y(d), z - (.0 if z > 0 else .0)), (0, 0, 1 if z > 0 else -1))), .01, None, 2)
        self.update(self.tstill)

    def _nacelles(self, r, M, Y):
        self.burn = []
        for s in (-1, 1):
            e = B.empty("nac", r, (s * 5.65, 0, float(self.zw(5.65)) - 1.02))
            for i, x in enumerate((-.80, .80)):
                st = [(Y(46.6), .66, .66, 2.05, x, .10), (Y(45.8), .72, .72, 2.4, x, .09), (Y(44), .785, .76, 4.5, x, .05), (Y(41), .79, .77, 9., x, 0), (Y(38.4), .79, .77, 12., x, 0), (Y(36.75), .79, .765, 14., x, 0)]
                st += [(Y(36.70), .775, .75, 14., x, 0), (Y(36.9), .735, .71, 14., x, 0), (Y(39.0), .72, .66, 10., x, -.03), (Y(41.5), .64, .60, 2.6, x, 0), (Y(43.5), .60, .60, 2.0, x, .04)]
                duct("cowl", st[:8], M["nac"], e, 96)
                duct("inner", st[7:], M["dark"], e, 96)
                # 進氣口裡的可動斜板、壓縮機葉片
                rp = plate("ramp", [(Y(37.0), .70), (Y(39.6), .22), (Y(39.7), .27), (Y(37.0), .74)], x - .70, x + .70, M["steel"], e, .004)
                rp.name = "ramp"
                f = B.empty("fan", e, (x, Y(42.6), .02), (0, 1, 0))
                C.finish(drum([(-.05, .60), (0, .60)], 48, [M["dark"]], f), .002, None, 1)
                C.finish(drum([(0, .16), (.10, .13), (.18, .05)], 32, [M["steel"]], f), .004, None, 2)
                g = B.empty("blades", f)
                for j in range(19):
                    b = block((.37, .03, 0), (.44, .012, .115), [M["ti"]], B.empty("b", g), .003)
                    b.parent.rotation_euler, b.rotation_euler = (0, TAU * j / 19, 0), (.6, 0, 0)
                self.burn.append([f, g])
                # 噴嘴：可變主噴嘴的花瓣、外圈反推蚌殼門
                q = B.empty("noz", e, (x, Y(46.4), .10), (0, -1, 0))
                C.finish(ring(q, [(-.2, .66), (.55, .60), (.95, .575), (.96, .555), (.3, .57), (-.2, .60)], M["ti"], 72), .004, None, 1)
                for j in range(24):
                    a = TAU * j / 24
                    b = block((0, .62, .596), (.118, .66, .016), [M["ti"]], B.empty("p", q), .004)
                    b.parent.rotation_euler, b.rotation_euler = (0, a, 0), (.052, 0, 0)
                C.finish(ring(q, [(.0, .50), (.7, .43), (.72, .41), (.0, .47)], M["dark"], 60), .003, None, 1)
                glow = B.glow("cc_hot", (1., .34, .08), 9.)
                drum([(.10, .47), (.11, .47)], 48, [glow], q)
                fl = flame(e, (x, Y(47.2), .10), .47, 8.5, (1., .36, .10), (.30, .50, 1.))
                self.burn[-1] += [fl, next(n for n in glow.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Emission Strength"], i + (2 if s > 0 else 0)]
            C.finish(plate("split", [(Y(36.2), .74), (Y(39), .74), (Y(39), -.74), (Y(36.75), -.74)], -.03, .03, M["steel"], e, .006), .006)
            # 掛架：把引擎艙接到機翼下面、檢修蓋、螺絲、散熱口
            block((0, Y(41.2), .84), (3.0, 8.4, .30), [M["nac"]], e, .05)
            sp = []
            for d in (37.6, 38.15, 38.25, 40.95, 41.05, 43.4):
                sp += [((x_, Y(d), -.772), (0, 0, -1)) for x_ in np.linspace(-1.5, 1.5, 34)] + [((sx * 1.592, Y(d), z), (sx, 0, 0)) for sx in (-1, 1) for z in np.linspace(-.6, .6, 12)]
            C.rivets("nr", sp, .016, M["nac"], e, 8)
            for sx in (-1, 1):
                for d, w, h in ((39.5, 1.5, .62), (42.2, 1.2, .55)):
                    C.finish(block((sx * 1.592, Y(d), 0), (.02, w, h), [M["nac"]], e, .008), .008, None, 2)
                    for j in (-1, 0, 1):
                        block((sx * 1.606, Y(d) + j * w * .36, -h / 2 + .06), (.012, .10, .035), [M["steel"]], e, .003)
                for j in range(6):
                    block((sx * 1.598, Y(40.75) - j * .0, .36 - j * .10), (.03, .34, .035), [M["dark"]], e, .004)

    def _fin(self, r, M, Y):
        z0 = 1.40
        st = [((0, Y(42.6), z0), (0, Y(57.3), z0 - .1), .05), ((0, Y(45.4), z0 + .46), (0, Y(57.2), z0 + .46), .13), ((0, Y(48.0), z0 + 1.45), (0, Y(56.95), z0 + 1.45), .15), ((0, Y(50.4), z0 + 3.4), (0, Y(56.4), z0 + 3.4), .12), ((0, Y(52.6), z0 + 5.85), (0, Y(55.75), z0 + 5.85), .07)]
        o = S.foil("fin", st, M["fin"], r, 120, 14)
        B.bm_fix(o)
        self.fin = (o, np.array([v.co[:] for v in o.data.vertices]))
        self.finz = z0

    def bank(self, t):
        return .34 * float(S.smooth(np.array(t), 5.0, 6.7)) - .20 * float(S.smooth(np.array(t), 7.4, 9.4))

    def update(self, t):
        T = np.array(t, float)
        nose = 12.5 * (1 - float(S.smooth(T, .5, 2.4)))
        self.nose.rotation_euler = (-math.radians(nose), 0, 0)
        v = 1 - float(S.smooth(T, 1.8, 5.0))
        self.visor.location = (0, -.75 * v, -.46 * v)                              # 擋風罩滑下去藏在機鼻裡
        roll = self.bank(t)
        ail = (self.bank(t + .35) - self.bank(t - .05)) / .4 * .55 + .012 * math.sin(t * 7.3)
        pitch = .035 * math.sin(t * .8 + .6)
        el = -.05 * math.cos(t * .8 + .6) + .035
        for o, V, s in self.wings:
            Q = V.copy()
            d, sp = self.d0 - V[:, 1], np.abs(V[:, 0])
            w = np.clip(d - self.HL, 0, None)
            g = np.select([sp < 2.35, sp < 4.2, sp < 7.15, sp < 9.75, sp < 12.1], [0, .7, 0, 1., 1.], 0)
            Q[:, 2] -= w * g * math.tan(1) * (el - s * ail) * 1.0
            o.data.vertices.foreach_set("co", Q.astype("f").ravel())
            o.data.update()
        o, V = self.fin
        Q = V.copy()
        w = np.clip((self.d0 - V[:, 1]) - (54.7 + .12 * (V[:, 2] - self.finz)), 0, None) * (V[:, 2] > self.finz + .5)
        Q[:, 0] += w * .22 * ail
        o.data.vertices.foreach_set("co", Q.astype("f").ravel())
        o.data.update()
        # 副翼先動、機身晚 0.25 秒跟上；點火那一下往前竄
        self.root.rotation_euler = (pitch + .05 * float(S.smooth(T, .6, 2.6)), self.bank(t - .25), .02 * math.sin(t * .5))
        kick = float(S.smooth(T, 4.8, 6.6))
        self.root.location = (.35 * math.sin(t * .7), 2.4 * kick, .30 * math.sin(t * .9))
        for f, g, fl, hot, i in self.burn:
            g.rotation_euler.y = t * 9.
            a = float(S.smooth(T, 4.7 + .16 * i, 5.15 + .16 * i))
            pop = math.exp(-((t - 5.15 - .16 * i) / .14) ** 2)
            fl(a * (.86 + .07 * math.sin(t * 41 + i * 2) + .07 * math.sin(t * 27 + i)) + .35 * pop)
            hot.default_value = 1.2 + 9 * a

    def height(self, t):
        return 0.


# ---------------------------------------------------------------- 凡爾納的月球砲彈
class VerneShell:
    """《從地球到月球》（1865）的砲彈車廂，照原文：鋁製、外徑 9 呎、圓柱加圓錐頂、牆裡有軟墊、四面有厚透鏡窗，窗外有可以打開的護板。
    原點＝圓柱中心，尖端朝 +Y。update(t)：護板一扇一扇轉開、透出屋裡的燈，丟出去的酒瓶和帽子跟著一起飛（書裡的橋段）。"""
    tstill, t0, dt = 6.2, .6, .66
    R, y0, y1, tip = 1.372, -1.55, 1.05, 3.05
    PORT = [(TAU * k / 4 + .52, -.02) for k in range(4)]                         # 四扇窗的方位角
    rp = .335

    def prof(self, y):
        """外輪廓半徑（圓柱 → 弧形尖頂）。"""
        y = np.asarray(y, float)
        u = np.clip((y - self.y1) / (self.tip - self.y1), 0, 1)
        return self.R * np.where(y < self.y1, 1., np.sqrt(np.clip(1 - u ** 1.75, 0, 1)) * (1 - .10 * u))

    def __init__(self, parent=None):
        P = C.paint
        self.root = r = B.empty("verne", parent)
        self.b = b = B.empty("shell", r)
        M = self.M = {"alu": X.polished("vs_alu", (.80, .805, .81), .27), "band": X.polished("vs_band", (.56, .565, .57), .24), "brass": X.polished("vs_brass", (.78, .50, .17), .19), "copper": X.polished("vs_copper", (.68, .30, .15), .24),
                      "dark": P("vs_dark", (.035, .034, .034), .45, .6, scale=6), "leather": self._leather(), "wood": P("vs_wood", (.16, .060, .022), .30, coat=.6, scale=9, grime=.5), "iron": P("vs_iron", (.075, .072, .070), .42, .9, scale=5, grime=.3),
                      "lensg": P("vs_lensg", (.012, .030, .055), .04, coat=1), "flame": B.glow("vs_flame", (1., .62, .22), 26.), "paper": P("vs_paper", (.62, .54, .38), .8, scale=6), "green": P("vs_green", (.020, .10, .040), .06, coat=1, scale=5), "felt": P("vs_felt", (.014, .013, .015), .55, coat=.2, scale=30, micro=.3), "silk": P("vs_silk", (.30, .02, .03), .3), "glass": self._glass()}
        # 外殼：板縫焊線、手工敲的微凹；窗口挖洞
        yy = np.concatenate([np.linspace(self.y0, self.y1, 150), self.y1 + (self.tip - self.y1) * (1 - (1 - np.linspace(0, 1, 111)[1:]) ** 1.6)])
        yy[-1] = self.tip - .004

        def relief(V, A):
            y = V[..., 1]
            hs = np.minimum.reduce([np.abs(y - q) for q in (-.86, .74, 1.75, 2.45)])
            return -.0022 * np.exp(-(hs / .011) ** 2) + .0024 * S.fbm(V.reshape(-1, 3), 3.1, 5, 3).reshape(A.shape) + .0010 * S.fbm(V.reshape(-1, 3), 11, 6, 2).reshape(A.shape)
        o = S.loft("hull", yy, lambda Y, A: (self.prof(Y) * np.cos(A), self.prof(Y) * np.sin(A)), M["alu"], b, 480, relief)
        self._cut(o, .36)
        # 內壁：菱格軟墊皮革
        yi = np.linspace(self.y0 + .16, 2.2, 190)
        Ri = lambda y: self.prof(y) - .20  # noqa: E731

        def quilt(V, A):
            a, q = A / TAU * 28, V[..., 1] / .30
            u, v = np.abs(np.sin(math.pi * (a + q))), np.abs(np.sin(math.pi * (a - q)))
            return .050 * (u * v) ** .55
        o = S.loft("padding", yi, lambda Y, A: (Ri(Y) * np.cos(A), Ri(Y) * np.sin(A)), M["leather"], b, 560, lambda V, A: -quilt(V, A))
        self._cut(o, .35)
        # 環帶：銅的導引環、黃銅花邊、鉚釘
        for y, w, h, m in ((-1.42, .13, .040, "copper"), (-1.16, .10, .032, "copper"), (-.66, .055, .018, "brass"), (.62, .055, .018, "brass"), (1.02, .11, .030, "band")):
            Rr = float(self.prof(y))
            C.finish(ring(b, [(y - w / 2, Rr + h), (y + w / 2, Rr + h), (y + w / 2, Rr - .03), (y - w / 2, Rr - .03)], M[m], 180), .008, None, 3)
            if m == "copper":                                                    # 滾花
                V = [((Rr + h + .004 * (k % 2)) * math.cos(TAU * k / 360), yq, (Rr + h + .004 * (k % 2)) * math.sin(TAU * k / 360)) for yq in (y - w * .28, y + w * .28) for k in range(360)]
                S.mesh("knurl", V, [(k, (k + 1) % 360, 360 + (k + 1) % 360, 360 + k) for k in range(360)], M[m], b, rest=False).data.polygons.foreach_set("use_smooth", [False] * 360)
        sp = []
        for y in (-.78, -.94, .74 - .07, .74 + .07, 1.75 - .06, 1.75 + .06, 2.45 - .045, 2.45 + .045):
            Rr = float(self.prof(y))
            sl = (float(self.prof(y + .02)) - float(self.prof(y - .02))) / .04
            n = max(24, int(Rr / 1.372 * 96))
            sp += [((Rr * math.cos(TAU * k / n), y, Rr * math.sin(TAU * k / n)), (math.cos(TAU * k / n), -sl, math.sin(TAU * k / n))) for k in range(n)]
        C.rivets("hr", sp, .0125, M["band"], b, 12)
        sp = []
        for k in range(8):                                                       # 直的板縫：壓條＋兩排鉚釘
            a = TAU * k / 8 + .13
            c, s_ = math.cos(a), math.sin(a)
            for ya, yb in ((-.84, -.69), (.65, .97)):
                pass
            Y_ = np.linspace(1.10, 2.86, 40)
            L = [(float(self.prof(y) + .004) * c, y, float(self.prof(y) + .004) * s_) for y in Y_]
            B.tube("rib", L, np.linspace(.024, .012, 40), M["band"], b, 10)
        C.rivets("vr", sp, .012, M["band"], b, 12) if sp else None
        # 尖端：黃銅頂、通風口
        q = B.empty("cap", b, (0, self.tip - .16, 0), (0, 1, 0))
        C.finish(drum([(-.06, .33), (.0, .335), (.03, .30), (.10, .21), (.15, .16), (.17, .165), (.20, .165), (.22, .12), (.34, .055), (.42, .012)], 72, [M["brass"]], q), .005, None, 3)
        B.hexbolts("capb", [((.29 * math.cos(TAU * k / 12), .035, .29 * math.sin(TAU * k / 12)), (0, 1, 0), 0) for k in range(12)], .014, .016, M["iron"], q)
        # 底：厚底板、彈簧緩衝、同心溝、底窗
        q = B.empty("base", b, (0, self.y0, 0), (0, -1, 0))
        C.finish(drum([(-.20, 1.33), (.0, 1.33), (.05, 1.28), (.05, 1.05), (.02, 1.03), (.02, .80), (.06, .78), (.06, .45), (.03, .43)], 120, [M["band"]], q), .008, None, 2)
        B.hexbolts("bb", [((1.16 * math.cos(TAU * k / 30), .05, 1.16 * math.sin(TAU * k / 30)), (0, 1, 0), k) for k in range(30)], .028, .032, M["iron"], q)
        for k in range(12):                                                      # 反推火箭（書裡有）
            a = TAU * k / 12
            g = B.empty("rk", q, (.62 * math.cos(a), .05, .62 * math.sin(a)), (0, -1, 0))
            C.finish(ring(g, [(-.14, .075), (.02, .055), (.02, .035), (-.14, .060)], M["brass"], 28), .003, None, 1)
        self.lids = []
        for k, (a, y) in enumerate(self.PORT):
            self._port(b, a, y, k, M)
        self._name(b, M)
        self._inside(b, M)
        self._debris(r, M)
        self.update(self.tstill)

    def _cut(self, o, rad):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        dead = []
        for f in bm.faces:
            c = f.calc_center_median()
            for a, y in self.PORT:
                n = Vector((math.cos(a), 0, math.sin(a)))
                if c.dot(n) > 0 and (c - Vector((0, y, 0)) - n * c.dot(n)).length < rad:
                    dead.append(f)
                    break
        bmesh.ops.delete(bm, geom=dead, context="FACES")
        bm.to_mesh(o.data)
        bm.free()

    @staticmethod
    def _leather():
        k = S.Nodes("vs_leather")
        p = k.rest()
        c = k.mix(k.ramp(k.noise(p, 3, 6, .6), .3, .7), (.20, .022, .018), (.13, .014, .012))
        k.put(k.b.inputs["Base Color"], c)
        k.put(k.b.inputs["Roughness"], k.ramp(k.noise(p, 9, 5, .6), .3, .7, .30, .48))
        k.put(k.b.inputs["Normal"], k.bump(k.noise(p, 90, 3, .6), .25, .002))
        return k.m

    @staticmethod
    def _glass():
        k = S.Nodes("vs_glass")
        lw = k.N.new("ShaderNodeLayerWeight")
        lw.inputs[0].default_value = .25
        k.put(k.b.inputs["Base Color"], (.02, .03, .03))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Coat Weight"].default_value = .03, 1.
        k.put(k.b.inputs["Alpha"], k.math("ADD", .03, k.math("MULTIPLY", lw.outputs["Fresnel"], .30)))
        k.m.surface_render_method = "BLENDED"
        return k.m

    def _port(self, b, a, y, k, M):
        """透鏡窗：兩層法蘭、十二根黃銅螺絲、深筒、鼓起的厚玻璃；外面一片鉸鏈護板。"""
        n = Vector((math.cos(a), 0, math.sin(a)))
        e = B.empty("port", b, n * (self.R - .02) + Vector((0, y, 0)))
        t = Vector((-math.sin(a), 0, math.cos(a)))
        e.matrix_local = Matrix.Translation(e.location) @ Matrix((t, n, Vector((0, 1, 0)))).transposed().to_4x4() @ Matrix.Diagonal((-1, 1, 1, 1)) if False else Matrix.Translation(e.location) @ Matrix((Vector((0, 1, 0)).cross(n) * -1, n, Vector((0, 1, 0)))).transposed().to_4x4()
        rp = self.rp
        C.finish(ring(e, [(-.09, rp + .155), (.040, rp + .150), (.052, rp + .135), (.052, rp + .02), (-.09, rp + .02)], M["band"], 96), .006, None, 3)
        C.finish(ring(e, [(.045, rp + .062), (.088, rp + .050), (.096, rp + .030), (.088, rp - .004), (-.02, rp - .010), (-.02, rp + .03)], M["brass"], 96), .005, None, 3)
        B.hexbolts("pb", [(((rp + .102) * math.cos(TAU * j / 16), .052, (rp + .102) * math.sin(TAU * j / 16)), (0, 1, 0), j * .7) for j in range(16)], .019, .022, M["brass"], e)
        ring(e, [(.05, rp - .002), (-.26, rp - .02), (-.26, rp + .03), (.05, rp + .03)], M["brass"], 72)           # 深筒
        u = np.linspace(0, 1, 12)
        V = [(rp * q * math.cos(TAU * j / 64), .018 + .040 * (1 - q * q), rp * q * math.sin(TAU * j / 64)) for q in np.maximum(u, .001) for j in range(64)]
        o = S.mesh("lens", V, [(i * 64 + j, (i + 1) * 64 + j, (i + 1) * 64 + (j + 1) % 64, i * 64 + (j + 1) % 64) for i in range(11) for j in range(64)], M["glass"], e, rest=False)
        o.visible_shadow = False
        lens = o
        # 護板：鉸鏈在窗的尾端側（−Z），從外面看是一片有加強筋的圓盤
        h = B.empty("hinge", e, (0, .125, -(rp + .125)))
        d = B.empty("lid", h, (0, .0, rp + .125))
        C.finish(drum([(-.012, rp + .045), (.026, rp + .045), (.040, rp + .020), (.044, rp - .06), (.058, rp - .085), (.064, .10), (.075, .085), (.082, .02)], 96, [M["alu"]], d), .006, None, 3)
        if k == 0:
            lens.parent, lens.location = d, (0, -.10, 0)
        for j in range(8):
            g = B.empty("rib", d)
            g.rotation_euler = (0, TAU * j / 8, 0)
            C.finish(block((.19, .066, 0), (.20, .018, .026), [M["band"]], g, .006), .006, None, 2)
        B.hexbolts("lb", [(((rp + .010) * math.cos(TAU * j / 12 + .2), .042, (rp + .010) * math.sin(TAU * j / 12 + .2)), (0, 1, 0), j) for j in range(12)], .014, .015, M["brass"], d)
        ring(d, [(-.030, rp - .01), (-.012, rp - .01), (-.012, rp - .05), (-.030, rp - .05)], M["dark"], 72)           # 皮墊圈
        for x in (-.11, .11):
            q = B.empty("kn", h, (x, 0, 0), (1, 0, 0))
            C.finish(drum([(-.045, .034), (.045, .034)], 28, [M["brass"]], q), .005, None, 2)
            plate("strap", [(-.026, -.03), (.044, -.03), (.052, .26), (-.0, .26)], x - .026, x + .026, M["band"], h, .005)
            block((x, .055 - .125 + .02, -(rp + .125)), (.17, .10, .085), [M["band"]], e, .01)
        # 開關護板的弧形螺桿
        bar((-.16, 0, 0), (.16, 0, 0), .014, M["iron"], h, 16)
        self.lids.append((h, k))

    def _name(self, b, M):
        """兩扇窗之間的銘板與鑄飾。"""
        for k in range(4):
            a = TAU * k / 4 + .52 + math.pi / 4
            n = Vector((math.cos(a), 0, math.sin(a)))
            e = B.empty("plaque", b, n * (self.R + .002))
            m = Matrix.Translation(n * (self.R + .002)) @ Matrix((Vector((0, 1, 0)).cross(n) * -1, n, Vector((0, 1, 0)))).transposed().to_4x4()
            e.matrix_local = m @ Matrix.Rotation(math.pi / 2, 4, "Y") if k % 2 == 0 else m          # 名牌橫過來，火箭躺著飛時才讀得到
            if k % 2 == 0:
                C.finish(block((0, .012, .06), (.56, .034, .33), [M["brass"]], e, .012), .012, None, 3)
                C.finish(block((0, .024, .06), (.52, .022, .29), [M["iron"]], e, .008), .008, None, 2)
                for tx, sz, z in (("COLUMBIAD", .082, .125), ("1865", .10, .005)):
                    B.text(tx, sz, M["brass"], e, (0, .037, z), (math.pi / 2, 0, math.pi), .004)
                B.hexbolts("pl", [((i * .255, .029, .06 + j * .14), (0, 1, 0), 0) for i in (-1, 1) for j in (-1, 1)], .010, .010, M["brass"], e)
            else:                                                                 # 登艇的小艙門
                C.finish(block((0, .010, .02), (.50, .040, .66), [M["band"]], e, .05), .05, None, 5)
                C.finish(block((0, .024, .02), (.40, .030, .56), [M["alu"]], e, .04), .04, None, 5)
                B.hexbolts("db", [((x, .030, .02 + z), (0, 1, 0), 0) for x, z in [(sx * .225, z) for sx in (-1, 1) for z in np.linspace(-.27, .27, 7)] + [(x, sz * .305) for sz in (-1, 1) for x in (-.13, 0, .13)]], .013, .014, M["brass"], e)
                w = B.empty("wheel", e, (0, .085, .02))
                ring(w, [(-.010, .125), (.010, .125), (.010, .103), (-.010, .103)], M["brass"], 48)
                for j in range(4):
                    bar((0, 0, 0), (.112 * math.cos(TAU * j / 4), 0, .112 * math.sin(TAU * j / 4)), .008, M["brass"], w)
                C.finish(drum([(-.06, .024), (.018, .024), (.026, .012)], 24, [M["brass"]], w), .003, None, 1)
            for s in (-1, 1):                                                       # 扶手
                B.tube("grab", B.spline([(s * .37, .0, -.22), (s * .37, .075, -.17), (s * .37, .075, .20), (s * .37, .0, .25)], 30), .014, M["brass"], e, 10)
                for z in (-.22, .25):                                               # 扶手底座
                    C.finish(drum([(-.03, .036), (.010, .036), (.022, .022), (.034, .017)], 28, [M["brass"]], B.empty("gf", e, (s * .37, 0, z), (0, 1, 0))), .002, None, 2)

    def _inside(self, b, M):
        """窗裡看得到的房間：煤氣燈、圓沙發、書架、望遠鏡、釘在牆上的月圖。"""
        drum([(self.y0 + .17, 1.17), (self.y0 + .20, 1.17)], 72, [M["wood"]], b)
        for a, y in self.PORT[:4]:
            pass
        for k in range(3):                                                          # 三盞煤氣燈（中央柱）
            a = TAU * k / 3
            q = B.empty("lampb", b, (.17 * math.cos(a), .12, .17 * math.sin(a)), (0, 1, 0))
            C.finish(drum([(-.16, .02), (-.03, .02), (-.02, .05), (0, .05), (.01, .03)], 28, [M["brass"]], q), .003, None, 1)
            S.mesh("fl", [(.026 * r_ * math.cos(t), .02 + y, .026 * r_ * math.sin(t)) for y, r_ in ((0, .4), (.03, 1), (.07, .7), (.12, .05)) for t in np.linspace(0, TAU, 16, endpoint=False)], [(i * 16 + j, i * 16 + (j + 1) % 16, (i + 1) * 16 + (j + 1) % 16, (i + 1) * 16 + j) for i in range(3) for j in range(16)], M["flame"], q, rest=False)
            ring(q, [(.0, .055), (.17, .048), (.17, .045), (.0, .052)], M["glass"], 32)
        C.finish(drum([(self.y0 + .2, .06), (.0, .045), (1.6, .045)], 28, [M["brass"]], b), .003, None, 1)
        l = bpy.data.lights.new("gas", "POINT")
        l.energy, l.color, l.shadow_soft_size = 900, (1, .60, .26), .12
        self.gas = o = bpy.data.objects.new("gas", l)
        bpy.context.scene.collection.objects.link(o)
        o.parent, o.location = b, (0, .35, 0)
        C.finish(ring(b, [(-1.0, 1.10), (-.72, 1.10), (-.66, .98), (-.70, .72), (-1.0, .70)], M["leather"], 96), .04, None, 4)      # 圓沙發
        rng = random.Random(5)
        for a0 in (.52 + math.pi / 4 + math.pi / 2, .52 - math.pi / 4):               # 書架
            for sh in (-.2, .22):
                for j in range(13):
                    a = a0 + (j - 6) * .045
                    h = rng.uniform(.20, .29)
                    q = B.empty("bk", b, (1.00 * math.cos(a), sh + h / 2, 1.00 * math.sin(a)))
                    q.rotation_euler = (0, -a, 0)
                    block((0, 0, 0), (.14, h, .038), [M[rng.choice(["wood", "leather", "green", "paper", "silk"])]], q, .004)
        for k, (a, y) in enumerate(self.PORT):                                       # 每扇窗後的東西：望遠鏡、扶手、時鐘
            n = Vector((math.cos(a), 0, math.sin(a)))
            if k % 2 == 0:
                sd = Vector((-math.sin(a), 0, math.cos(a))) * -.52                    # 放旁邊，讓出窗口給飄出去的東西
                q = B.empty("tele", b, n * .42 + sd + Vector((0, -.05, 0)), n * .8 - sd * .55 + Vector((0, .20, 0)))
                C.finish(drum([(-.34, .034), (-.1, .034), (-.09, .045), (.16, .045), (.17, .058), (.42, .058), (.44, .066), (.47, .066)], 36, [M["brass"]], q), .004, None, 2)
                C.finish(ring(q, [(.46, .068), (.52, .070), (.525, .062), (.46, .058)], M["brass"], 40), .002, None, 1)
                drum([(.47, .058), (.485, .050), (.492, .030), (.494, .005)], 36, [M["lensg"]], q)
                bar((0, 0, 0), (-n.x * .2, -.55, -n.z * .2), .012, M["iron"], q)

    def _debris(self, r, M):
        """跟著一起飛的東西：香檳瓶、軟木塞、高帽、一張月圖、幾本書。"""
        self.junk = []

        def add(e, p, amp, w, ph):
            self.junk.append((e, Vector(p), amp, w, ph, 1.75 + .55 * len(self.junk)))
        e = B.empty("bottle", r)
        g = B.empty("ba", e, (0, 0, 0), (0, 0, 1))
        C.finish(drum([(-.155, .030), (-.16, .044), (-.15, .048), (.03, .048), (.07, .040), (.11, .020), (.16, .0165), (.163, .019), (.175, .019), (.178, .0165)], 48, [M["green"]], g), .002, None, 2)
        drum([(-.10, .0486), (-.01, .0486)], 48, [M["paper"]], g)
        drum([(.105, .0225), (.16, .0178), (.178, .0195), (.182, .010)], 36, [M["brass"]], g)
        e.scale = (1.5,) * 3
        add(e, (2.35, 1.75, -.10), .10, (.22, .16, .45), 1.1)
        e = B.empty("hat", r)
        g = B.empty("ha", e, (0, 0, 0), (0, 0, 1))
        k = 48
        for pr, m in (([(0, .150), (.006, .152), (.010, .148), (.012, .095), (.05, .088), (.15, .092), (.165, .088), (.168, .02)], "felt"), ([(.013, .0965), (.045, .0905)], "silk")):
            C.finish(drum(pr, k, [M[m]], g), .002, None, 1)
        e.scale = (1.35,) * 3
        add(e, (2.75, -.45, 1.35), .08, (.10, .16, -.45), .3)
        e = B.empty("cork", r)
        C.finish(drum([(-.022, .014), (.012, .015), (.014, .020), (.028, .018)], 20, [M["paper"]], B.empty("ca", e, (0, 0, 0), (0, 0, 1))), .002, None, 1)
        add(e, (1.95, 2.15, .42), .12, (1.6, 1.1, .4), 2.)
        for i, p in enumerate(((2.1, 2.75, -.75),)):                 # 翻開的書
            e = B.empty("book", r)
            for s in (-1, 1):
                V = []
                for off in (0, .022):
                    for u in np.linspace(0, 1, 12):
                        for w in (-.10, .10):
                            V.append((s * u * .15, w, .035 * math.sin(math.pi * u) ** .7 * (1 - .3 * u) + off * (1 - .4 * u) - .022))
                n = 24
                F = [(q * n + i_ * 2, q * n + i_ * 2 + 1, q * n + i_ * 2 + 3, q * n + i_ * 2 + 2) for q in (0, 1) for i_ in range(11)] + [(i_ * 2 + w, i_ * 2 + 2 + w, n + i_ * 2 + 2 + w, n + i_ * 2 + w) for i_ in range(11) for w in (0, 1)] + [(22, 23, n + 23, n + 22)]
                o = S.mesh("pages", V, F, M["paper"], e, rest=False)
                B.bm_fix(o)
                o.data.set_sharp_from_angle(angle=.6)
                cv = S.mesh("cover", [(s * u * .158, w, .035 * math.sin(math.pi * u) ** .7 * (1 - .3 * u) - .027) for u in np.linspace(0, 1, 12) for w in (-.106, .106)], [(j * 2, j * 2 + 1, j * 2 + 3, j * 2 + 2) for j in range(11)], M["silk" if i else "green"], e, rest=False)
                so = cv.modifiers.new("s", "SOLIDIFY")
                so.thickness = .005
            e.scale = (.78,) * 3
            add(e, p, .06, (.4 + i * .2, .3, .5 - i), 3. + i)

    def view(self, i):
        """第 1 個鏡頭：跟著殼轉，斜斜看進第一扇窗。"""
        if i != 1:
            return None
        bpy.context.view_layer.update()
        m = self.b.matrix_world
        a, y = self.PORT[0]
        n, u = Vector((math.cos(a), 0, math.sin(a))), Vector((-math.sin(a), 0, math.cos(a)))
        return m @ (n * 3.25 + Vector((0, y + .62, 0)) + u * .55), m @ (n * 1.2 + Vector((0, y + .10, 0))), 46

    def height(self, t):
        return 0.

    def update(self, t):
        for h, k in self.lids:                                                     # 護板：先鬆開一點，再加速轉開，到底輕輕回彈
            s0 = .9 + .75 * [0, 2, 3, 1][k]
            u = t - s0
            crack = .10 * float(S.smooth(np.array(u), 0, .35))
            q = max(0., u - .45)
            w = 1 - math.exp(-2.6 * q) * (math.cos(3.4 * q) + .75 * math.sin(3.4 * q))
            h.rotation_euler = (-crack - 2.02 * w, 0, 0)
        self.gas.data.energy = 900 * (1 + .06 * math.sin(t * 13) + .05 * math.sin(t * 21 + 1))
        self.b.rotation_euler = (0, .16 * t, 0)
        self.root.rotation_euler = (.40 + .05 * math.sin(t * .5), .05 * math.sin(t * .37 + 1), -.10 + .05 * math.sin(t * .43))
        self.root.location = (0, .10 * math.sin(t * .4), .07 * math.sin(t * .6))
        for e, p, a, w, ph, ts in self.junk:                                       # 窗開了才飄出來：先直直穿過窗口，再各自散開
            x_ = max(0., t - ts)
            q = 1 - math.exp(-.75 * x_ ** 3 / (x_ * x_ + .35))
            aa = self.PORT[0][0] - .16 * (t - .3 * math.log1p(math.exp((t - ts - 1.2) / .3)))      # 先跟著殼轉，出窗後慢慢脫離
            n = Vector((math.cos(aa), 0, math.sin(aa)))
            e.location = n * .62 * (1 - q) ** 2 + (n * 3.1 + Vector((0, .15, 0))) * 2 * q * (1 - q) + p * q * q
            e.location += q * Vector((a * math.sin(t * .42 + ph), a * 1.4 * math.sin(t * .31 + ph * 2), a * math.cos(t * .37 + ph)))
            e.rotation_euler = (w[0] * t + ph, w[1] * t + ph * .7, w[2] * t)


# ---------------------------------------------------------------- 世界最快的電梯
class Elevator:
    """高速電梯（2019 金氏紀錄 75.6 km/h）：上下兩個流線整流罩、三面玻璃車廂、鋼框、四組導輪貼著 T 型導軌、六條鋼索、後面有配重。+Z 是上升方向，原點＝車廂地板。
    導輪轉速＝速度÷半徑；導軌往下流；配重每隔幾秒以兩倍相對速度往下掠過；里程數字真的在跳。speed 是畫面速度。"""
    tstill, t0, dt = .62, .22, .10
    speed, tile = 11., 2.4
    W, D, H = 1.02, .92, 2.55

    def __init__(self, parent=None):
        P = C.paint
        self.root = r = B.empty("elevator", parent)
        self.c = c = B.empty("car", r)
        M = self.M = {"white": livery("el_white", (.80, .81, .82), [(2, v) for v in (3.42, 3.95, -.72, -1.22)], None, .16, .008, .15), "steel": X.polished("el_steel", (.60, .61, .62), .24), "dark": P("el_dark", (.030, .032, .036), .42, .5, scale=5, grime=.25), "frame": P("el_frame", (.055, .060, .070), .40, .7, scale=4, grime=.25),
                      "orange": P("el_orange", (.72, .16, .020), .34, coat=.5, scale=5, grime=.2), "rub": P("el_rub", (.10, .022, .018), .55, scale=16), "brass": X.polished("el_brass", (.78, .52, .20), .20), "wood": P("el_wood", (.23, .098, .038), .30, coat=.7, scale=5, grime=.45), "stone": P("el_stone", (.42, .39, .34), .18, coat=.6, scale=2.2, grime=.4),
                      "rail": P("el_rail", (.50, .51, .52), .20, 1, scale=5, grime=.2), "rope": P("el_rope", (.30, .30, .31), .32, 1, scale=20, grime=.4), "leaf": P("el_leaf", (.030, .135, .030), .38, coat=.3, scale=8, grime=.35), "pot": P("el_pot", (.70, .69, .66), .30, coat=.5, scale=6), "case": P("el_case", (.24, .090, .035), .42, coat=.2, scale=12, grime=.4),
                      "warm": B.glow("el_warm", (1., .80, .55), 7.), "cool": B.glow("el_cool", (.45, .78, 1.), 9.), "led": B.glow("el_led", (1., .36, .06), 9.), "btn": B.glow("el_btn", (1., .72, .35), 3.), "path": B.glow("el_path", (1., .70, .36), 9.), "glass": self._glass()}
        self._shrouds(c, M)
        self._cabin(c, M)
        self._sling(c, M)
        self._shaft(r, M)
        self.update(self.tstill)

    @staticmethod
    def _glass():
        k = S.Nodes("el_glass")
        lw = k.N.new("ShaderNodeLayerWeight")
        lw.inputs[0].default_value = .30
        k.put(k.b.inputs["Base Color"], (.03, .05, .06))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Coat Weight"].default_value = .02, 1.
        k.put(k.b.inputs["Alpha"], k.math("ADD", .05, k.math("MULTIPLY", lw.outputs["Fresnel"], .55)))
        k.m.surface_render_method = "BLENDED"
        return k.m

    def _box(self, z, f=1., e=9.):
        return (z, self.W * f, self.D * f, e)

    def _loftz(self, name, st, mat, par, seg=160):
        """沿 +Z 的放樣：st＝[(z, 半寬, 半深, 方圓度)…]。兩端封起來。"""
        A = np.linspace(0, TAU, seg, endpoint=False)
        V = []
        for z, w, d, e in st:
            x, y = S.superellipse(A, w, d, d, e)
            V += [(a, b, z) for a, b in zip(x, y)]
        n = len(st)
        F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(n - 1) for k in range(seg)] + [tuple(reversed(range(seg))), tuple(range((n - 1) * seg, n * seg))]
        o = S.mesh(name, V, F, mat, par)
        o.data.set_sharp_from_angle(angle=.6)
        return o

    def _shrouds(self, c, M):
        for sg in (1, -1):
            z0 = self.H + .12 if sg > 0 else -.12
            st = []
            for u in np.linspace(0, 1, 46):
                f = (1 - u ** 2.3) ** .62
                st.append((z0 + sg * u * 1.62, max(.02, (self.W + .10) * f), max(.02, (self.D + .10) * f), 6 - 3.6 * u))
            self._loftz("shroud", st if sg > 0 else st[::-1], M["white"], c)
            for z, f, m in ((0, 1.0, "steel"), (.075, .995, "cool")):               # 接縫的鋼環和一圈藍光
                e = [(z0 + sg * (z - .03), self.W + .115, self.D + .115, 6.), (z0 + sg * (z + (.03 if m == "steel" else -.008)), self.W + .115, self.D + .115, 6.)]
                self._loftz("band", e if sg > 0 else e[::-1], M[m], c, 120)
            sp = []
            for u in (.22, .30, .53, .61):                                           # 沿板縫一圈沉頭螺絲
                f = (1 - u ** 2.3) ** .62
                for a in np.linspace(0, TAU, 56, endpoint=False):
                    x, y = S.superellipse(np.array(a), (self.W + .10) * f, (self.D + .10) * f, (self.D + .10) * f, 6 - 3.6 * u)
                    n = Vector((math.cos(a), math.sin(a), sg * (.10 + u * .9)))
                    sp.append(((float(x), float(y), z0 + sg * u * 1.62), n))
            C.rivets("scr", sp, .0075, M["steel"], c, 10)
            for u, w_ in ((.70, .020), (.735, .007)):                                 # 橘色飾帶
                e = []
                for uu in (u - w_, u + w_):
                    f = (1 - uu ** 2.3) ** .62
                    e.append((z0 + sg * uu * 1.62, (self.W + .10) * f + .004, (self.D + .10) * f + .004, 6 - 3.6 * uu))
                self._loftz("stripe", e if sg > 0 else e[::-1], M["orange"], c)

    def _cabin(self, c, M):
        W, D, H = self.W, self.D, self.H
        self._loftz("floor", [(-.09, W + .06, D + .06, 7.), (-.0, W + .06, D + .06, 7.)], M["steel"], c)
        self._loftz("stone", [(.0, W - .04, D - .04, 7.), (.012, W - .04, D - .04, 7.)], M["stone"], c)
        for i in range(5):
            block((-.8 + i * .4, 0, .0135), (.006, 1.7, .002), [M["brass"]], c, .0005)
        self._loftz("ceil", [(H, W + .06, D + .06, 7.), (H + .09, W + .06, D + .06, 7.)], M["steel"], c)
        self._loftz("lamp", [(H - .045, W * .62, D * .60, 5.), (H - .03, W * .62, D * .60, 5.)], M["warm"], c, 96)
        self._loftz("lampf", [(H - .035, W * .68, D * .66, 5.), (H, W * .68, D * .66, 5.)], M["brass"], c, 96)
        A = np.linspace(-.62, math.pi + .62, 90)                                      # 三面玻璃：右 → 正面 → 左
        x, y = S.superellipse(A, W + .02, D + .02, D + .02, 7.)
        g = S.mesh("glass", [(a, b, z) for z in (.02, H - .02) for a, b in zip(x, y)], [(i, i + 1, 90 + i + 1, 90 + i) for i in range(89)], M["glass"], c, rest=False)
        g.visible_shadow = False
        for z in (.05, .92, H - .05):                                                  # 玻璃壓條和扶手
            B.tube("mull", [(a * 1.004, b * 1.004, z) for a, b in zip(x, y)], .016 if z != .92 else .010, M["steel"], c, 10)
        for a in (.62, math.pi / 2, math.pi - .62):
            xx, yy = S.superellipse(np.array(a), W + .025, D + .025, D + .025, 7.)
            bar((float(xx), float(yy), .02), (float(xx), float(yy), H), .017, M["steel"], c, 14)
        hx, hy = S.superellipse(np.linspace(-.35, math.pi + .35, 80), W - .09, D - .09, D - .09, 7.)
        B.tube("hand", [(a, b, .98) for a, b in zip(hx, hy)], .019, M["brass"], c, 14)
        for i in range(4, 80, 12):
            k = 1.118
            bar((hx[i], hy[i], .98), (hx[i] * k, hy[i] * k, .94), .008, M["brass"], c)
        # 背板：木條牆、鏡面鋼帶、操作面板（按鈕發光）、里程顯示
        block((0, -D + .02, H / 2), (2 * W - .12, .05, H - .02), [M["dark"]], c, .004)
        for i in range(22):
            C.finish(block((-W + .115 + i * .0855, -D + .058, H / 2 - .02), (.058, .034, H - .14), [M["wood"]], c, .008), .008, None, 2)
        C.finish(block((.62, -D + .095, 1.32), (.30, .030, 1.02), [M["steel"]], c, .010), .010, None, 3)
        self.btn = []
        for j in range(9):
            for i in (-1, 1):
                q = B.empty("b", c, (.62 + i * .065, -D + .110, .92 + j * .072), (0, 1, 0))
                C.finish(ring(q, [(0, .026), (.008, .026), (.008, .020), (0, .020)], M["brass"], 28), .001, None, 1)
                drum([(0, .019), (.005, .019)], 24, [M["btn"] if (i + j * 2) % 5 else M["white"]], q)
        C.finish(block((-.30, -D + .092, 1.80), (.98, .030, .36), [M["steel"]], c, .010), .010, None, 2)
        block((-.30, -D + .108, 1.80), (.92, .012, .30), [M["dark"]], c, .004)
        self.dig = []
        for k, x in enumerate((-.545, -.435, -.285, -.175, -.065, .045)):                # 0000.00 公里，每位預先做好 0–9，顯示其中一個。跳的速度要等於標示的時速（評審抓到舊版快了幾百倍）
            self.dig.append([B.text(str(n), .195, M["led"], c, (x, -D + .118, 1.80), (math.pi / 2, 0, math.pi), .001) for n in range(10)])
        B.text(".", .195, M["led"], c, (-.360, -D + .118, 1.80), (math.pi / 2, 0, math.pi), .001)
        B.text("KM", .085, M["led"], c, (-.675, -D + .118, 1.755), (math.pi / 2, 0, math.pi), .001)
        C.finish(block((-.45, -D + .085, 2.16), (.62, .020, .16), [M["steel"]], c, .006), .006, None, 2)
        B.text("TO THE MOON", .070, M["dark"], c, (-.45, -D + .098, 2.16), (math.pi / 2, 0, math.pi), .001)
        for i in range(16):                                                             # 喇叭孔（同一首歌聽 212 天）
            drum([(0, .008), (.002, .008)], 12, [M["dark"]], B.empty("s", c, (-.45 + (i % 8 - 3.5) * .03, -D + .097, 1.98 + (i // 8) * .03), (0, 1, 0)))
        # 皮箱、盆栽
        q = B.empty("case", c, (-.40, .10, .012))
        q.rotation_euler.z = .35
        C.finish(block((0, 0, .22), (.62, .20, .42), [M["case"]], q, .03), .03, None, 4)
        for x in (-.18, .18):
            C.finish(block((x, 0, .22), (.040, .212, .432), [M["dark"]], q, .008), .008, None, 2)
            block((x, .108, .30), (.055, .012, .05), [M["brass"]], q, .004)
        for x in (-.29, .29):
            for z in (.03, .41):
                C.finish(block((x, 0, z), (.07, .214, .07), [M["brass"]], q, .012), .012, None, 2)
        B.tube("hd", B.spline([(-.09, 0, .43), (-.075, 0, .485), (.075, 0, .485), (.09, 0, .43)], 24), .013, M["dark"], q, 10)
        q = B.empty("plant", c, (.52, .30, .012))
        C.finish(drum([(0, .125), (.30, .165), (.325, .172), (.335, .165), (.33, .15), (.29, .145)], 48, [M["pot"]], B.empty("pt", q, (0, 0, 0), (0, 0, 1))), .004, None, 2)
        self.leaves = []
        rng = random.Random(4)
        for i in range(26):
            a, L, up = TAU * i * .382, rng.uniform(.34, .56), rng.uniform(.5, 1.25)
            e = B.empty("lf", q, (.03 * math.cos(a), .03 * math.sin(a), .30))
            V, n = [], 12
            for j in range(n):
                u = j / (n - 1)
                h = L * (u * math.sin(up) - .55 * u * u * math.cos(up) * .8) + .10 * u
                w = .036 * math.sin(math.pi * min(1, u * .95 + .06)) ** .8
                for s_ in (-1, 0, 1):
                    V.append((L * u * math.cos(up) * 1.05, s_ * w, h - .010 * (s_ != 0) * 0 + .012 * abs(s_)))
            o = S.mesh("leaf", V, [(j * 3 + b, j * 3 + b + 1, j * 3 + b + 4, j * 3 + b + 3) for j in range(n - 1) for b in (0, 1)], M["leaf"], e, rest=False)
            e.rotation_euler.z = a
            self.leaves.append((e, i))
        for z, en in ((H - .12, 26), (1.3, 5)):
            l = bpy.data.lights.new("cab", "POINT")
            l.energy, l.color, l.shadow_soft_size = en, (1., .80, .56), .30
            o = bpy.data.objects.new("cab", l)
            bpy.context.scene.collection.objects.link(o)
            o.parent, o.location = c, (0, .1, z)

    def _sling(self, c, M):
        """承重鋼框＋四組導輪：每組三個輪子夾住導軌，臂上有彈簧。"""
        W = self.W
        self.rol = []
        for s in (-1, 1):
            for y in (-.13, .13):
                C.finish(block((s * (W + .135), y, 1.27), (.075, .040, 3.92), [M["frame"]], c, .006), .006, None, 2)
            for z in np.arange(-.3, 2.95, .54):
                C.finish(block((s * (W + .135), 0, z), (.060, .24, .075), [M["frame"]], c, .006), .006, None, 2)
                B.hexbolts("sb", [((s * (W + .175), y, z), (s, 0, 0), y) for y in (-.13, .13)], .014, .015, M["steel"], c)
            for zz, sg in ((3.12, 1), (-.60, -1)):
                b = B.empty("guide", c, (s * (W + .20), 0, zz))
                C.finish(block((0, 0, 0), (.20, .42, .045), [M["orange"]], b, .008), .008, None, 2)
                C.finish(block((-s * .06, 0, sg * .16), (.05, .16, .30), [M["orange"]], b, .010), .010, None, 2)
                for (x, y), ax in (((s * .02, .118), (1, 0, 0)), ((s * .02, -.118), (1, 0, 0)), ((-s * -.002, 0), (0, 1, 0))):
                    zc = sg * (.14 if y else .34)
                    w = B.empty("w", b, (x + (0 if y else -s * .095 + s * .06), y, zc), ax)
                    C.finish(ring(w, [(-.026, .098), (.026, .098), (.030, .090), (.030, .070), (-.030, .070), (-.030, .090)], M["rub"], 56), .003, None, 2)
                    C.finish(drum([(-.022, .070), (.022, .070), (.026, .030), (.040, .026)], 40, [M["steel"]], w), .003, None, 2)
                    for k in range(5):
                        a = TAU * k / 5
                        drum([(.0225, .0115), (.026, .0115)], 16, [M["dark"]], B.empty("hl", w, (.048 * math.cos(a), .001, .048 * math.sin(a))))
                    self.rol.append((w, .098, (1 if y > 0 else -1) if y else s))
                    if y:
                        C.finish(block((x, y * 1.02, zc / 2), (.030, .036, abs(zc)), [M["frame"]], b, .005), .005, None, 2)
                        P_ = [(x + .016 * math.cos(u * 1.05), y + math.copysign(.055 + .0021 * u, y), zc * .45 + .016 * math.sin(u * 1.05)) for u in range(44)]
                        B.tube("spg", P_, .0032, M["steel"], b, 6)
        C.finish(block((0, 0, 3.02), (2 * W + .52, .20, .11), [M["frame"]], c, .010), .010, None, 2)

    def _shaft(self, r, M):
        """會重複的井道：兩支 T 型導軌、後面兩根發光的柱子、X 斜撐、托架。"""
        self.shaft = B.empty("shaft", r)
        X0 = self.W + .20
        src = B.empty("tile0", self.shaft)
        h = self.tile
        for s in (-1, 1):
            prof = [(s * (X0 + .040), -.062), (s * (X0 + .040), .062), (s * (X0 + .054), .062), (s * (X0 + .054), .010), (s * (X0 + .100), .008)]
            C.finish(block((s * (X0 + .065), 0, h / 2), (.075, .014, h), [M["rail"]], src, .002), .002, None, 1)
            block((s * (X0 + .108), 0, h / 2), (.014, .125, h), [M["rail"]], src, .002)
            for z in (.02, h - .02):
                pass
            C.finish(block((s * (X0 + .125), 0, .12), (.022, .10, .30), [M["steel"]], src, .003), .003, None, 1)
            B.hexbolts("fb", [((s * (X0 + .136), y, .12 + d), (s, 0, 0), d * 9) for y in (-.032, .032) for d in (-.11, -.04, .04, .11)], .010, .011, M["steel"], src)
            for z in (.55, 1.75):                                                        # 托架
                C.finish(block((s * (X0 + .16), -.74, z), (.050, 1.50, .075), [M["frame"]], src, .006), .006, None, 2)
                C.finish(block((s * (X0 + .135), 0, z), (.040, .20, .16), [M["frame"]], src, .006), .006, None, 2)
                B.hexbolts("rb", [((s * (X0 + .158), y, z + d), (s, 0, 0), 0) for y in (-.07, .07) for d in (-.05, .05)], .010, .011, M["steel"], src)
            C.finish(block((s * (X0 + .16), -1.52, h / 2), (.20, .20, h), [M["frame"]], src, .012), .012, None, 2)
            block((s * (X0 + .264), -1.52, h / 2), (.012, .055, h), [M["path"]], src, .001)
            block((s * (X0 + .16), -1.414, h / 2), (.055, .012, h), [M["path"]], src, .001)
        q = X0 + .10
        for a, b in (((-q, 0.05), (q, h - .05)), ((q, 0.05), (-q, h - .05))):
            bar((a[0], -1.56, a[1]), (b[0], -1.56, b[1]), .030, M["frame"], src, 12)
        for z in (0., h / 2):
            C.finish(block((0, -1.56, z + .001), (2 * q, .09, .11), [M["frame"]], src, .008), .008, None, 2)
        C.finish(block((0, -1.56, h / 2), (.34, .05, .34), [M["steel"]], src, .01), .01, None, 2)
        B.hexbolts("gb", [((x, -1.53, h / 2 + z), (0, 1, 0), 0) for x in (-.12, 0, .12) for z in (-.12, .12)], .016, .016, M["steel"], src)
        for i in list(range(-22, 0)) + list(range(1, 30)):
            e = B.empty("tile", self.shaft, (0, 0, i * h))
            for ch in src.children:
                n = bpy.data.objects.new(ch.name, ch.data)
                bpy.context.scene.collection.objects.link(n)
                n.parent, n.matrix_local = e, ch.matrix_local
                for md in ch.modifiers:
                    if md.type == "BEVEL" and -5 < i < 6:                                # 遠的不用倒角
                        g = n.modifiers.new("b", "BEVEL")
                        g.width, g.segments, g.limit_method, g.angle_limit, g.harden_normals = md.width, md.segments, md.limit_method, md.angle_limit, True
        for s in (-1, 1):                                                                # 配重自己的導軌
            block((-2.35 + s * .50, -.35, 20), (.030, .10, 150), [M["rail"]], r, .002)
        self.gates = []
        for i in range(7):                                                               # 每 9.6 公尺一圈發光的環：從旁邊掠過才看得出在上升
            e = B.empty("gate", r)
            for q, rr, m in ((1.0, .055, "frame"), (.985, .022, "path")):
                P_ = [(-.42 + 2.62 * q * math.cos(a), -.45 + 2.05 * q * math.sin(a), 0) for a in np.linspace(0, TAU, 97)]
                B.tube("hoop", P_, rr, M[m], e, 10)
            for a in np.linspace(0, TAU, 12, endpoint=False):
                C.finish(block((-.42 + 2.62 * math.cos(a), -.45 + 2.05 * math.sin(a), 0), (.14, .14, .19), [M["orange"]], e, .012), .012, None, 2)
            self.gates.append(e)
        self.ropes = []
        for k in range(6):
            x = -.20 + k * .08
            Z = np.linspace(self.H + 1.60, 70, 60)
            o, mv = B.rope("rope", [(x, 0, z) for z in Z], .013, M["rope"], r, 5, .22, 6)
            self.ropes.append((mv, x, Z, k))
        for k in range(6):
            C.finish(drum([(0, .024), (.16, .024), (.19, .015)], 24, [M["steel"]], B.empty("so", self.c, (-.20 + k * .08, 0, self.H + 1.56), (0, 0, 1))), .002, None, 1)
        # 配重：鋼框裡一疊鑄鐵塊
        self.cw = w = B.empty("cw", r)
        y, w.location.x = -.35, -2.35
        for s in (-1, 1):
            C.finish(block((s * .42, y, 0), (.07, .20, 3.1), [M["orange"]], w, .008), .008, None, 2)
        for z in (-1.5, 1.5):
            C.finish(block((0, y, z), (.91, .22, .14), [M["orange"]], w, .01), .01, None, 2)
        for i in range(17):
            C.finish(block((0, y, -1.30 + i * .150), (.76, .18, .138), [M["dark"]], w, .012), .012, None, 2)
        for k in range(6):
            bar((-.2 + k * .08, y, 1.5), (-.2 + k * .08, y, 60), .012, M["rope"], w, 8)

    def height(self, t):
        return 0.

    def update(self, t):
        s = self.speed * t
        self.shaft.location.z = -(s % self.tile)
        for w, R, d in self.rol:
            w.rotation_euler = (w.rotation_euler.x, w.rotation_euler.y, w.rotation_euler.z)
            q = w.get("q0")
            if q is None:
                w["q0"] = q = list(w.rotation_euler.to_quaternion())
            from mathutils import Quaternion
            w.rotation_mode = "QUATERNION"
            w.rotation_quaternion = Quaternion(q) @ Quaternion((0, 1, 0), d * s / R)
        # 車廂在彈簧導輪上輕輕晃；植物葉子慢半拍
        sw = lambda u: .006 * math.sin(u * 5.3) + .004 * math.sin(u * 8.9 + 1)  # noqa: E731
        self.c.location = (sw(t), .004 * math.sin(t * 6.1 + .5), .006 * math.sin(t * 7.7))
        self.c.rotation_euler = (.0014 * math.sin(t * 4.9), .0018 * math.sin(t * 5.3 + .9), 0)
        for e, i in self.leaves:
            e.rotation_euler.y = .055 * math.sin(t * 6.4 - .5 + i * .35) + .03 * math.sin(t * 10.7 + i)
        self.cw.location.z = 14. - 2 * self.speed * ((t + .05) % 2.6)
        for i, e in enumerate(self.gates):
            e.location.z = -22. + (i * 7.2 - s) % 50.4
        n = 421300 + int(t * 75.6 / 3600 * 100)                                          # 百分之一公里：75.6 km/h 每秒走 2.1 格
        for k, row in enumerate(self.dig):
            v = n // 10 ** k % 10
            for j, o in enumerate(row):
                o.hide_render = j != v
        for mv, x, Z, k in self.ropes:                                                   # 鋼索的駐波：每條相位不同
            a = .020 * np.sin((Z - Z[0]) * .55 + k) * np.sin(t * 15 + k * 1.3) * S.smooth(Z, Z[0], Z[0] + 4)
            mv(np.stack([x + a, a * .4, Z], 1))



VIEWS = {"SteamTrain": [((8.8, 14.0, 2.5), (.0, .9, 2.0), 36), ((3.7, 3.4, 1.35), (.9, -.2, 1.35), 30), ((7.4, -9.5, 3.1), (.3, -4.6, 1.95), 32), ((2.6, 10.2, 2.4), (0, 5.4, 2.1), 40)],
         "Elevator": [((5.0, 7.6, 2.6), (-.55, -.3, 1.45), 26), ((2.0, 3.4, 1.75), (0, -.1, 1.35), 32), ((3.3, 2.7, 5.4), (.35, -.1, 3.2), 38), ((3.0, 2.3, -.9), (.75, 0, -.35), 40)],
         "Concorde": [((36, 47, 27), (-.5, 1.5, -.6), 37), ((8.5, 36.5, 2.2), (0, 22.5, .1), 36), ((21, -36, -6.5), (2, -11, -.6), 34), ((-15.5, 7.5, -5.5), (-5.0, -9.0, -.6), 34)],
         "VerneShell": [((6.2, 1.0, 3.4), (.55, .55, .30), 35), ((2.95, .15, 2.35), (.75, .05, .62), 42), ((4.6, -5.2, .9), (0, -.1, .1), 38), ((3.6, 1.3, 2.5), (.95, .35, .62), 40)]}
MVIEW = {"SteamTrain": ((11.8, 12.6, 2.3), (.2, .75, 2.0), 32), "Elevator": ((5.0, 7.6, 2.6), (-.55, -.3, 1.45), 26), "Concorde": ((30, 53, 21), (.0, 7.0, -.8), 36), "VerneShell": ((6.2, 1.0, 3.4), (.55, .55, .30), 35)}
SUN = {"Elevator": (.80, .35, .48), "Concorde": (.62, -.40, .66), "VerneShell": (.30, -.62, .72), "SteamTrain": (.86, .02, .50)}
DRIFT = {"SteamTrain": (-.05, -.24, .05), "Concorde": (.9, -.9, .25), "VerneShell": (-.05, .05, 0), "Elevator": (-.16, .03, .03)}      # 試片每格鏡頭滑多少
EARTH = {"Elevator": ((-52, -95, -66), 52), "Concorde": ((-470, -300, -330), 215), "VerneShell": ((-46, -34, -13), 17), "SteamTrain": ((-330, -250, 62), 92)}
FILL, STRIP = {"Concorde": 700}, {"VerneShell": 180}                      # 補光、長條燈強度
SUNE = {"Concorde": 6.8, "VerneShell": 2.6}                                 # 太陽強度
MOON = {"Elevator": ((-88, -58, 9), 9)}


def _demo(which, out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T0 = time.time()
    a = globals()[which]()
    print("TRIS build %.1fs" % (time.time() - T0))
    if mode == "build":                                                  # 只建模、動一輪，抓錯用（幾秒）
        for i in range(9):
            a.update(a.t0 + i * a.dt)
        return
    pick = [int(c) for c in mode[5:]] if mode.startswith("still") else None                            # still02 ＝ 只渲第 0、2 個鏡頭
    mode = mode[:5] if mode.startswith("still") else mode
    s = Vector(SUN[which]).normalized()
    X.studio_world(s, (.17, .18, .20))
    X.sunlight(s, SUNE.get(which, 5.2))
    if which in EARTH:
        eb = EarthBall(*EARTH[which], s)
    if which in MOON:
        MoonBall(*MOON[which])
    S.area(Vector((-15, 9, 6)), (0, 0, 1.5), 14, FILL.get(which, 900), (.50, .68, 1), "DISK")
    for x, z, en in ((7.5, 9.5, STRIP.get(which, 700)), (-6, 8, STRIP.get(which, 700) * .5 if which in STRIP and which != "VerneShell" else 350)):                          # 長條燈：亮面漆要有一條連續的反光才看得出曲面
        l = S.area(Vector((x, 0, z)), (0, 0, 2.6), 30, en, (.92, .95, 1), "RECTANGLE") or bpy.context.scene.collection.objects[-1]
        l.data.size, l.data.size_y = (30, 1.1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.clip_start, cam.data.clip_end = .05, 5000
    sc.render.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    ev.taa_render_samples = 32 if mode == "still" else 20
    ev.use_raytracing = True
    ev.ray_tracing_options.resolution_scale, ev.ray_tracing_options.trace_max_roughness = "1", .30
    for k, v in (("shadow_ray_count", 2), ("shadow_step_count", 8), ("volumetric_tile_size", "2"), ("volumetric_samples", 128), ("use_volumetric_shadows", True), ("volumetric_shadow_samples", 32), ("volumetric_start", 1.), ("volumetric_end", 60.), ("use_volume_custom_range", True)):
        if hasattr(ev, k):
            setattr(ev, k, v)
        elif hasattr(sc.eevee, k):
            print("no", k)
    sc.view_settings.view_transform = "AgX"
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def shot(v, name):
        p, tgt, lens = v
        cam.location, cam.data.lens = Vector(p), lens
        cam.rotation_euler = (Vector(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
    if mode == "still":
        a.update(a.tstill)
        for i, v in enumerate(VIEWS[which]):
            if pick and i not in pick:
                continue
            shot((a.view(i) if hasattr(a, "view") else None) or v, f"s{i}.png")
    else:
        for i in range(9):
            a.update(a.t0 + i * a.dt)
            if which == "Elevator":                                       # 越升越高：地球往下沉、變小
                eb.e.scale = (.97 ** i,) * 3
                eb.e.location.z = EARTH[which][0][2] - 2.2 * i
            v, d = MVIEW[which], Vector(DRIFT.get(which, (0, 0, 0)))
            shot((Vector(v[0]) + d * i, v[1], v[2]), f"m{i}.png")
    dg = bpy.context.evaluated_depsgraph_get()
    print("TRIS", sum(len(o.evaluated_get(dg).to_mesh().loop_triangles) for o in sc.objects if o.type == "MESH"))


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    _demo(av[0], os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
