"""人類的夜景地球（長片「能量」第 8 位，ALL OF US, ONE YEAR）。地球半徑 100 單位（1 單位＝63.7 公里），球心在原點，北極 +Z。
    import craft_nightearth as N; a = N.NightEarth(); a.update(t)     # t＝影片秒；地球自轉，夜線掃過去城市才亮
試片：blender -b --factory-startup -noaudio -P craft_nightearth.py -- NightEarth 輸出資料夾 [check|still|motion] [寬]
燈不是貼圖：每一盞是貼地的小光片（約 25 萬片），照真的城市經緯度和人口撒開，城市之間沿道路連成鏈，海上不會有。
每盞各有自己的開燈時刻（天黑到什麼程度才亮），所以夜線不是一刀切。極光、雷雨閃光、飛機的航跡另外做。"""
import math
import os
import subprocess
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_hurricane as H  # noqa: E402
import craft_peaks as K  # noqa: E402
import craft_people as P  # noqa: E402

TAU, V3, ss, nss = C.TAU, Vector, G.ss, G.nss
R = 100.
# 都會區：經度, 緯度, 人口（百萬，約略；只用來決定燈有多少）
CITY = [(139.7,35.7,37),(77.2,28.6,32),(121.5,31.2,28),(90.4,23.8,22),(-46.6,-23.5,22),(-99.1,19.4,22),(31.2,30.1,22),(116.4,39.9,21),(72.9,19.1,21),(135.5,34.7,19),(-74,40.7,19),(67,24.9,17),(106.5,29.6,16),(29,41,16),(-58.4,-34.6,15),(88.4,22.6,15),(3.4,6.5,15),(15.3,-4.3,15),(121,14.6,14),(117.2,39.1,14),(-43.2,-22.9,13),(113.3,23.1,14),(74.3,31.5,13),(77.6,13,13),(37.6,55.8,12.6),(114.1,22.6,12.6),(-118.2,34.1,12.5),(80.3,13.1,11.5),(2.35,48.86,11),(-74.1,4.7,11),(106.8,-6.2,11),(-77,-12,11),(100.5,13.8,10.7),(78.5,17.4,10.5),(127,37.5,10),(-.1,51.5,9.5),(118.8,32,9.5),(51.4,35.7,9.3),(104.1,30.7,9.3),(-87.7,41.9,8.9),(106.6,10.8,9),(114.3,30.6,8.6),(120.6,31.3,7.5),(120.2,30.3,7.8),(44.4,33.3,7.5),(123.4,41.8,7.3),(101.7,3.1,8),(114.2,22.3,7.6),(46.7,24.7,7.5),(108.9,34.3,8),(72.6,23,8.3),(73.9,18.5,7),(72.8,21.2,7.5),(39.3,-6.8,7),(130.4,33.6,5.5),(-95.4,29.8,6.5),(-96.8,32.8,6.5),(-80.2,25.8,6.2),(-84.4,33.7,5.9),(-77,38.9,5.4),(-75.2,40,5.8),(-3.7,40.4,6.7),(103.8,1.35,6),(-79.4,43.7,6.3),(117,36.7,5.5),(126.6,45.8,6),(113.6,34.8,6),(120.4,36.1,6),(121.6,38.9,5.8),(2.2,41.4,5.6),(28,-26.2,10),(18.4,-33.9,4.8),(31,-29.9,3.2),(36.8,-1.3,5),(38.7,9,5),(32.5,15.6,6),(-7.6,33.6,3.8),(3,36.75,2.8),(10.2,36.8,2.4),(13.2,32.9,1.2),(29.9,31.2,5.4),(35.2,31.8,1.5),(34.8,32.1,4.2),(35.9,32,2.2),(36.3,33.5,2.5),(35.5,33.9,2.4),(47.98,29.4,3.2),(51.5,25.3,2.4),(55.3,25.2,3.5),(54.4,24.5,1.6),(58.4,23.6,1.6),(39.2,21.5,4.8),(39.8,21.4,2.1),(50.1,26.4,1.5),(44.2,15.4,3),(48.5,30.5,1.4),(46.3,38.1,1.6),(59.6,36.3,3.2),(51.7,32.7,2.1),(32.9,39.9,5.3),(27.1,38.4,3),(23.7,38,3.2),(12.5,41.9,4.3),(9.2,45.5,4.9),(14.3,40.9,3.1),(7.7,45.1,1.8),(4.8,45.8,1.9),(5.4,43.3,1.7),(-9.1,38.7,3),(-8.6,41.1,1.3),(-.4,39.5,1.6),(-6,37.4,1.3),(-1.5,43.4,.6),(-.6,44.8,1),(1.4,43.6,1),(4.35,50.85,2.1),(4.9,52.4,2.5),(4.5,51.9,1.9),(6.96,50.9,2.2),(7.1,51.5,5),(8.7,50.1,2.7),(9.2,48.8,2.8),(11.6,48.1,2.9),(13.4,52.5,4),(10,53.55,2.7),(12.4,51.3,1),(13.7,51,.9),(14.4,50.1,2.2),(16.4,48.2,2.4),(19,47.5,2.5),(21,52.2,3),(19,50.3,2.7),(17,51.1,.9),(18.6,54.4,1),(26.1,44.4,2.1),(23.3,42.7,1.4),(20.5,44.8,1.5),(16,45.8,.9),(30.5,50.45,3),(36.2,50,1.4),(30.7,46.5,1),(35,48.5,1),(27.6,53.9,2),(24.1,57,.7),(25.3,54.7,.6),(24.7,59.4,.5),(25,60.2,1.4),(30.3,59.9,5.5),(18.1,59.3,2),(12,57.7,.8),(12.6,55.7,1.7),(10.75,59.9,1.2),(-1.9,52.5,3),(-2.2,53.5,2.8),(-1.5,53.8,2),(-4.2,55.9,1.3),(-3.2,55.95,.7),(-6.3,53.3,1.5),(-1.6,55,.9),(8.5,47.4,1.4),(6.1,46.2,.7),(11.3,44.5,.8),(13.4,38.1,1),(44.5,40.2,1.1),(44.8,41.7,1.2),(49.9,40.4,2.4),(44,56.3,1.3),(49.1,55.8,1.3),(50.2,53.2,1.2),(44.5,48.7,1),(39.7,47.2,1.1),(56,54.7,1.1),(60.6,56.8,1.5),(61.4,55.2,1.2),(73.4,55,1.2),(82.9,55,1.6),(92.9,56,1.1),(104.3,52.3,.7),(135.1,48.5,.6),(131.9,43.1,.7),(69.3,41.3,2.6),(76.9,43.2,2),(71.4,51.2,1.3),(69.2,34.5,4.5),(73.1,33.6,2.4),(73.1,31.4,3.6),(71.5,30.2,2),(75.8,26.9,4),(80.9,26.8,3.8),(80.3,26.4,3.2),(79.1,21.1,3),(75.9,22.7,3.2),(77.4,23.3,2.5),(85.1,25.6,2.6),(83,25.3,1.7),(77,11,3),(76.3,10,3),(83.3,17.7,2.3),(85.3,27.7,1.6),(79.9,6.9,2.5),(91.8,22.4,5.2),(96.2,16.8,5.5),(105.85,21,5.2),(108.2,16.1,1.2),(104.9,11.6,2.2),(98.7,3.6,2.6),(104.7,-3,1.8),(107.6,-6.9,6),(110.4,-7,2),(112.75,-7.25,6.5),(110.4,-7.8,2),(115.2,-8.7,1.2),(119.4,-5.1,1.6),(123.9,10.3,3),(125.6,7.1,1.8),(121.5,25,7),(120.7,24.15,2.8),(120.3,22.65,2.8),(119.3,26.1,4),(118.1,24.5,5),(116.7,23.4,4),(108.3,22.8,4),(102.7,25,4.6),(106.7,26.6,3.5),(113,28.2,4.8),(115.9,28.7,3.8),(117.3,31.8,5),(112.5,37.9,4),(114.5,38,4.2),(111.7,40.8,2.2),(103.8,36.1,3),(87.6,43.8,3.6),(91.1,29.7,.5),(125.3,43.9,4.3),(129.1,35.2,3.4),(128.6,35.9,2.4),(126.9,35.2,1.5),(136.9,35.2,9),(141.35,43.1,2.6),(140.9,38.3,2.2),(132.5,34.4,2),(138.4,35,1.5),(139,37.9,.9),(151.2,-33.9,5),(145,-37.8,5),(153,-27.5,2.6),(115.9,-32,2.1),(138.6,-34.9,1.4),(174.8,-36.85,1.6),(172.6,-43.5,.4),(-122.4,37.8,6.5),(-122.3,47.6,3.5),(-123.1,49.25,2.6),(-122.7,45.5,2.2),(-121.5,38.6,2.2),(-117.2,32.7,5.2),(-112.1,33.5,4.8),(-115.1,36.2,2.3),(-111.9,40.8,2.2),(-105,39.7,2.9),(-106.5,31.8,2.4),(-98.5,29.4,2.6),(-97.7,30.3,2.3),(-97.5,35.5,1.4),(-94.6,39.1,2.2),(-90.2,38.6,2.8),(-93.3,45,3.6),(-87.9,43,1.6),(-83,42.3,4.3),(-81.7,41.5,2.1),(-83,40,2.1),(-84.5,39.1,2.2),(-86.2,39.8,2.1),(-80,40.4,2.3),(-79.9,43.2,.8),(-78.9,42.9,1.1),(-73.6,45.5,4.3),(-75.7,45.4,1.4),(-71.2,46.8,.8),(-71.1,42.4,4.9),(-76.6,39.3,2.8),(-77.4,37.5,1.3),(-76.3,36.9,1.8),(-78.6,35.8,2),(-80.8,35.2,2.7),(-86.8,36.2,2),(-90,35.1,1.3),(-90.1,30,1.3),(-86.8,33.5,1.1),(-81.7,30.3,1.6),(-81.4,28.5,2.7),(-82.5,27.95,3.2),(-114.1,51,1.5),(-113.5,53.5,1.4),(-97.1,49.9,.8),(-100.3,25.7,5.3),(-103.3,20.7,5.3),(-98.2,19,3.2),(-101.7,21.1,1.8),(-89.6,21,1.2),(-82.4,23.1,2.1),(-69.9,18.5,3.5),(-72.3,18.5,2.9),(-66.1,18.4,2.4),(-90.5,14.6,3),(-89.2,13.7,1.1),(-87.2,14.1,1.4),(-84.1,9.9,1.4),(-79.5,9,1.9),(-66.9,10.5,2.9),(-71.6,10.7,2.2),(-75.6,6.2,4),(-76.5,3.4,2.8),(-74.8,11,2.3),(-78.5,-.2,1.9),(-79.9,-2.2,3.1),(-63.2,-17.8,1.8),(-68.1,-16.5,1.9),(-70.7,-33.5,6.8),(-64.2,-31.4,1.6),(-60.7,-33,1.5),(-56.2,-34.9,1.8),(-57.6,-25.3,3.4),(-51.2,-30,4.2),(-49.3,-25.4,3.7),(-43.9,-19.9,6.1),(-47.9,-15.8,4.7),(-49.3,-16.7,2.7),(-38.5,-13,3.9),(-34.9,-8.05,4.1),(-38.5,-3.7,4.1),(-48.5,-1.45,2.3),(-60,-3.1,2.3),(-17.4,14.7,3.3),(-4,5.35,5.5),(-.2,5.6,2.6),(-1.6,6.7,3.5),(3.9,7.4,3.7),(8.5,12,4.2),(7.4,9.05,3.6),(9.7,4,3.9),(11.5,3.9,4.3),(13.2,-8.8,8.8),(32.6,-25.9,1.8),(31,-17.8,1.6),(28.3,-15.4,2.9),(32.6,.35,3.6),(30.1,-1.95,1.2),(47.5,-18.9,3.6),(45.3,2,2.5),(-8,12.6,2.8),(-1.5,12.4,2.9),(27.5,-11.7,2.6)]
# 沿河、沿海特別密的燈鏈（尼羅河是夜景最好認的一條）
CHAIN = [([(31.2,30),(31.1,29),(30.75,28.1),(31.2,27.2),(31.7,26.55),(32.7,26.2),(32.65,25.7),(32.9,25),(32.9,24.1)], 2600, .10), ([(30.4,31),(31,31.1),(31.4,30.9),(31.9,31),(32.3,30.6),(32.3,31.2)], 1700, .22),
         ([(7.7,45.1),(9.2,45.5),(11,45.4),(12.3,45.5)], 900, .16), ([(4.3,52),(4.4,51),(7,51.2),(8.6,50)], 1000, .25), ([(-77,38.9),(-75.2,40),(-74,40.7),(-72.7,41.5),(-71.1,42.4)], 1500, .20), ([(135.5,34.7),(136.9,35.2),(138.4,35),(139.7,35.7)], 1200, .10), ([(77.2,28.6),(80.3,26.4),(83,25.3),(85.1,25.6),(88.4,22.6)], 1700, .45), ([(120.2,30.3),(121.4,31.2),(120,31.7),(118.8,32)], 1500, .25), ([(113.3,23.1),(113.8,22.8),(114.2,22.4)], 1100, .15)]
# 小鎮多的地方：經度起迄、緯度起迄、小鎮數
TOWN = [(-9,20,43,54,900), (-5.5,1.8,50.5,55,220), (7,18.5,38,46,260), (20,40,46,57,420), (-95,-72,30,45,1100), (-100,-94,28,46,260), (74,88,22,31,900), (73,80,9,22,560), (106,122,23,41,1500), (105.5,114.4,-8.5,-6,330), (130,141,31.5,40.5,330), (126,129.4,34.5,38,140), (27,42,36.5,41.5,220), (-52,-38,-25,-14,300), (3,9,5,12,200), (-104,-96,18,23,180), (44,60,28,38,260), (100,107,8,20,220), (24,32,-34,-22,170), (-64,-57,-37,-30,120)]


def geo(lon, lat):
    a, b = np.radians(lon), np.radians(lat)
    return np.stack([np.cos(b) * np.cos(a), np.cos(b) * np.sin(a), np.sin(b)], -1)


def ball(name, r, nu=300):
    """經緯球（面朝外），屬性 geo＝單位方向。"""
    nt = nu * 2
    T, F_ = np.meshgrid(np.linspace(.001, math.pi - .001, nu), np.arange(nt) * TAU / nt, indexing="ij")
    D = np.stack([np.sin(T) * np.cos(F_), np.sin(T) * np.sin(F_), np.cos(T)], -1).reshape(-1, 3)
    i = np.arange((nu - 1) * nt).reshape(nu - 1, nt)
    o = H.Hurricane._mesh(name, len(D), np.stack([i, i + nt, np.roll(i, -1, 1) + nt, np.roll(i, -1, 1)], -1).reshape(-1, 4))
    P.setv(o, D * r)
    P.attr(o, "geo", D, "FLOAT_VECTOR")
    return o


def sunward(k, sun):
    """面朝太陽的程度 −1..1（世界座標；地球在轉、太陽不動）。"""
    d = k.N.new("ShaderNodeVectorMath")
    d.operation = "DOT_PRODUCT"
    k.L.new(k.N.new("ShaderNodeNewGeometry").outputs["Normal"], d.inputs[0])
    d.inputs[1].default_value = sun
    return d.outputs["Value"]


def emit(k, col, power, alpha):
    """自發光＋透明。"""
    em, tr, mx = k.N.new("ShaderNodeEmission"), k.N.new("ShaderNodeBsdfTransparent"), k.N.new("ShaderNodeMixShader")
    k.put(em.inputs[0], col); k.put(em.inputs[1], power); k.put(mx.inputs[0], alpha)
    k.L.new(tr.outputs[0], mx.inputs[1]); k.L.new(em.outputs[0], mx.inputs[2])
    k.L.new(mx.outputs[0], next(x for x in k.N if x.type == "OUTPUT_MATERIAL").inputs[0])
    k.m.surface_render_method = "BLENDED"


class NightEarth:
    near, clip, speed = .5, 3000., 0.
    t0, dt, tstill = 0., 1.1, 5.
    SPIN = math.radians(2.6)                                                                   # 每影片秒轉幾度

    def __init__(self, lon0=30., sun=(-.83, .30, .10)):
        """lon0：t＝tstill 時正對 −Y 鏡頭的經度。"""
        self.sun, self.lon0 = tuple(C._unit(np.array(sun, float))), lon0
        self.e = bpy.data.objects.new("spin", None)
        bpy.context.scene.collection.objects.link(self.e)
        here = os.path.dirname(os.path.abspath(__file__))
        mp = os.path.join(here, "_cache", "earth_mask_fine.png")
        if not os.path.exists(mp):
            subprocess.run([os.path.expanduser("~/.local/share/video-skills/venv/bin/python"), os.path.join(here, "earth_mask.py"), mp, "fine"], check=True)
        im = bpy.data.images.load(mp)
        im.colorspace_settings.name = "Non-Color"
        w, h = im.size
        px = np.empty(w * h * im.channels, "f")
        im.pixels.foreach_get(px)
        self.mask, self.im = px.reshape(h, w, -1)[..., 0], im
        for o in (self._globe(), self._lights(), self._clouds()):
            o.parent = self.e
        self._air(); self._aurora(); self._planes(); self._storm()

    def land(self, lon, lat):
        h, w = self.mask.shape
        x = ((180 - lon) / 360 * w).astype(int) % w                                             # 遮罩左右反轉（見 earth_mask.py）
        y = np.clip(((90 + lat) / 180 * h).astype(int), 0, h - 1)                               # Blender 的影像從最下面一列開始
        return self.mask[y, x]

    # ------------------------------------------------------------ 燈
    def lamps(self, seed=2):
        """回傳 lon, lat, 大小, 亮度, 色溫(0 橘 1 白)。"""
        r = np.random.default_rng(seed)
        A = np.array(CITY)
        out = []

        def add(lon, lat, s, b, c):
            out.append(np.stack([lon, lat, s, b, c], -1))
        for lon, lat, p in A:                                                                   # 城市：中心亮而密，沿幾條放射道路伸出去
            n = int(320 + 760 * p ** .74)
            rad = .115 * p ** .40
            m = r.integers(4, 8)
            ang = r.uniform(0, TAU, m)[r.integers(0, m, n)] + r.normal(0, .09, n)
            iso = r.random(n) < .62
            a = np.where(iso, r.uniform(0, TAU, n), ang)
            d = np.where(iso, rad * np.abs(r.normal(0, .75, n)) ** 1.1, rad * r.exponential(1.25, n))
            core = np.exp(-(d / rad) ** 2 * 1.2)
            add(lon + d * np.cos(a) / math.cos(math.radians(lat)), lat + d * np.sin(a), .008 + .024 * core * r.random(n) ** 2 + .008 * r.random(n), .35 + 1.5 * core, np.clip(r.normal(.35 + .35 * core, .2, n), 0, 1))
        D = geo(A[:, 0], A[:, 1])
        cs = D @ D.T
        done = set()
        for i in range(len(A)):                                                                  # 道路：每座城連到最近的三座
            for j in np.argsort(-cs[i])[1:4]:
                km = 6371 * math.acos(min(1, cs[i, j]))
                if km > 1100 or (min(i, j), max(i, j)) in done:
                    continue
                done.add((min(i, j), max(i, j)))
                n = int(km / 5)
                u = np.sort(r.random(n))
                q = A[i, :2] + (A[j, :2] - A[i, :2]) * u[:, None]
                wob = sum(r.normal(0, .16 / k_) * np.sin(math.pi * k_ * u) for k_ in range(1, 7)) * min(2.4, km / 330)
                nrm = np.array([-(A[j, 1] - A[i, 1]), A[j, 0] - A[i, 0]])
                nrm = nrm / np.linalg.norm(nrm)
                q = q + nrm * wob[:, None] + r.normal(0, .02, (n, 2))
                clump = np.sin(u * km / 60 + i) > .55
                add(q[:, 0], q[:, 1], np.where(clump, .012, .007) + .005 * r.random(n), np.where(clump, .8, .30), r.uniform(.1, .5, n))
        for pts, n, wid in CHAIN:
            pts = np.array(pts, float)
            L = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
            u = r.random(n) * L[-1]
            add(np.interp(u, L, pts[:, 0]) + r.normal(0, wid, n), np.interp(u, L, pts[:, 1]) + r.normal(0, wid, n), .007 + .013 * r.random(n) ** 2, .4 + .8 * r.random(n) ** 2, r.uniform(.1, .6, n))
        for a, b, c, d, m in TOWN:                                                              # 小鎮：圍著大城越遠越稀，才不會排成一個方框
            near = A[(A[:, 0] > a - 2) & (A[:, 0] < b + 2) & (A[:, 1] > c - 2) & (A[:, 1] < d + 2)]
            m = int(m * 6)
            w = near[:, 2] ** .45
            q = near[r.choice(len(near), m, p=w / w.sum())]
            an, di = r.uniform(0, TAU, m), r.exponential(2.1, m) + .12
            for lon, lat, z in zip(q[:, 0] + di * np.cos(an) * 1.25, q[:, 1] + di * np.sin(an), r.pareto(1.5, m)):
                n = int(min(46, 2 + 6 * z))
                s = .030 + .034 * min(4, z)
                add(lon + r.normal(0, s, n), lat + r.normal(0, s * .8, n), (.0055 + .0075 * r.random(n) + .011 * (r.random(n) < .12)) * (1 + .22 * min(z, 3)), .30 + .9 * r.random(n) ** 2, np.clip(r.uniform(-.1, .75, n) + .6 * (r.random(n) < .08), 0, 1))
        for lon, lat, p in A[A[:, 2] > 1.5]:                                                    # 大城外面一圈淡淡的光暈
            add(np.array([lon]), np.array([lat]), np.array([.30 * p ** .38]), np.array([.13]), np.array([.25]))
        L = np.concatenate(out)
        return L[self.land(L[:, 0], L[:, 1]) > .42]

    def _lights(self):
        L = self.lamps()
        n = len(L)
        self.n = n
        D = geo(L[:, 0], L[:, 1])
        E = C._unit(np.cross([0, 0, 1.], D))
        N = np.cross(D, E)
        Q = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)], float)
        s = L[:, 2, None, None] * 1.9
        V = D[:, None] * (R * 1.0009) + s * (Q[None, :, :1] * E[:, None] + Q[None, :, 1:] * N[:, None])
        i = np.arange(n * 4).reshape(n, 4)
        o = H.Hurricane._mesh("lamps", n * 4, i)
        P.setv(o, V.reshape(-1, 3))
        r = np.random.default_rng(8)
        rep = lambda v: np.repeat(v, 4)
        P.attr(o, "uv", np.tile(np.c_[Q, np.zeros(4)], (n, 1)), "FLOAT_VECTOR")
        P.attr(o, "pw", rep(L[:, 3] * r.uniform(.6, 1.3, n)))
        P.attr(o, "ct", rep(L[:, 4]))
        P.attr(o, "on", rep(r.uniform(-.13, .015, n)))
        k = G.Nodes("n_lamp")
        ln = k.N.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        k.L.new(k.attr("uv", "Vector"), ln.inputs[0])
        f = k.math("POWER", k.rng(ln.outputs["Value"], 1., 0.), 1.6)
        lw = k.N.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
        f = k.math("MULTIPLY", f, k.rng(k.math("SUBTRACT", 1., lw.outputs["Facing"]), .06, .42))                 # 地球邊緣斜看會疊成一條條直紋
        night = k.rng(k.math("SUBTRACT", k.attr("on"), sunward(k, self.sun)), 0., .02)
        col = k.mix(k.attr("ct"), (1., .27, .035), (1., .74, .44))
        emit(k, col, k.math("ADD", 1., k.math("MULTIPLY", k.attr("pw"), 4.4)), k.math("MULTIPLY", k.math("MULTIPLY", f, k.math("MULTIPLY", k.attr("pw"), 1.15, True)), night, True))
        o.data.materials.append(k.m)
        o.visible_shadow = False
        return o

    # ------------------------------------------------------------ 地面、雲、大氣
    def _globe(self):
        o = ball("globe", R, 420)
        k = G.Nodes("n_globe")
        p = k.attr("geo", "Vector")
        ev = k.N.new("ShaderNodeTexEnvironment")
        ev.image = self.im
        nn = k.N.new("ShaderNodeTexNoise")
        nn.inputs["Scale"].default_value, nn.inputs["Detail"].default_value, nn.inputs["Roughness"].default_value = 34., 10, .64
        k.L.new(p, nn.inputs["Vector"])
        wv = p                                                                                    # 海岸線：三層大小的扭曲疊起來，才有半島和海灣
        for sc_, am in ((26., .010), (80., .007), (240., .0030)):
            nn = k.N.new("ShaderNodeTexNoise")
            nn.inputs["Scale"].default_value, nn.inputs["Detail"].default_value, nn.inputs["Roughness"].default_value = sc_, 9, .62
            k.L.new(p, nn.inputs["Vector"])
            m1, m2 = k.N.new("ShaderNodeVectorMath"), k.N.new("ShaderNodeVectorMath")
            m1.operation, m2.operation = "SUBTRACT", "MULTIPLY_ADD"
            k.L.new(nn.outputs["Color"], m1.inputs[0]); m1.inputs[1].default_value = (.5,) * 3
            k.L.new(m1.outputs[0], m2.inputs[0]); m2.inputs[1].default_value = (am,) * 3
            k.L.new(wv, m2.inputs[2]); wv = m2.outputs[0]
        k.L.new(wv, ev.inputs[0])
        sh = k.math("ADD", ev.outputs[0], k.math("MULTIPLY", k.math("SUBTRACT", k.noise(p, 80, 12, .62), .5), .24))
        land = k.rng(sh, .48, .52)
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(p, sp.inputs[0])
        lat = k.math("ADD", k.math("ABSOLUTE", sp.outputs[2]), k.math("MULTIPLY", k.math("SUBTRACT", k.noise(p, 5, 8, .6), .5), .26))
        rp = k.N.new("ShaderNodeValToRGB")
        el = rp.color_ramp.elements
        el[0].color, el[1].position, el[1].color = (.022, .055, .016, 1), .97, (.80, .84, .88, 1)
        for q, c in ((.17, (.05, .08, .022)), (.30, (.36, .25, .125)), (.47, (.30, .205, .10)), (.60, (.07, .11, .038)), (.80, (.06, .08, .044)), (.90, (.30, .33, .33))):
            el.new(q).color = (*c, 1)
        k.L.new(lat, rp.inputs[0])
        mt = k.noise(p, 26, 12, .68)
        gr = k.mix(k.math("MULTIPLY", k.rng(mt, .4, .7), .55), rp.outputs[0], (.05, .045, .03))
        sea = k.mix(k.rng(sh, .30, .52), (.004, .017, .052), (.010, .070, .100))
        c = k.mix(land, sea, gr)
        k.put(k.b.inputs["Base Color"], c)
        k.put(k.b.inputs["Roughness"], k.rng(land, 0, 1, .52, .95))
        k.put(k.b.inputs["Specular IOR Level"], k.rng(land, 0, 1, .045, .03))
        k.put(k.b.inputs["Normal"], k.bump(k.math("MULTIPLY", mt, land), .8, .35))
        k.put(k.b.inputs["Emission Color"], k.mix(land, (.10, .20, .46), k.mix(.62, c, (.26, .40, .95))))   # 月光：看得出海岸和山
        k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", k.rng(sunward(k, self.sun), .10, -.12), k.math("MULTIPLY", k.math("ADD", .42, k.math("MULTIPLY", k.rng(mt, .30, .74), .62)), k.rng(land, 0, 1, .036, .105))))
        o.data.materials.append(k.m)
        o.visible_shadow = False
        return o

    def _clouds(self):
        self.cl = o = ball("nclouds", R * 1.004, 300)
        k = G.Nodes("n_cloud")
        p = k.attr("geo", "Vector")
        wv = k.N.new("ShaderNodeTexNoise")
        wv.inputs["Scale"].default_value, wv.inputs["Detail"].default_value = 3.2, 3
        k.L.new(p, wv.inputs["Vector"])
        m2 = k.N.new("ShaderNodeVectorMath")
        m2.operation = "MULTIPLY_ADD"
        k.L.new(wv.outputs["Color"], m2.inputs[0]); m2.inputs[1].default_value = (.26, .26, .16); k.L.new(p, m2.inputs[2])
        q = m2.outputs[0]
        d = k.math("ADD", k.math("MULTIPLY", k.noise(q, 3.6, 5, .55, (1, 1, 1.8)), .6), k.math("ADD", k.math("MULTIPLY", k.noise(q, 17, 12, .66, (1, 1, 1.6)), .36), k.math("MULTIPLY", k.noise(q, 120, 8, .66), .16)))
        k.b.inputs["Base Color"].default_value = (.92, .93, .95, 1)
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = 1., 0.
        k.put(k.b.inputs["Normal"], k.bump(d, .4, .7))
        k.put(k.b.inputs["Emission Color"], (.30, .44, .80))
        k.put(k.b.inputs["Emission Strength"], k.rng(sunward(k, self.sun), .08, -.12, 0, .050))
        k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", k.rng(d, .575, .72), .86))
        k.m.surface_render_method = "BLENDED"
        o.data.materials.append(k.m)
        o.visible_shadow = False
        return o

    def _air(self):
        """大氣殼：日側藍、夜線橘、夜側一圈很薄的綠色氣輝。"""
        h = 1.6
        o = ball("nair", R + h, 220)
        k = G.Nodes("n_air")
        lw = k.N.new("ShaderNodeLayerWeight")
        lw.inputs[0].default_value = .5
        cs = k.math("SUBTRACT", 1., lw.outputs["Facing"])
        e = math.sqrt(1 - (R / (R + h)) ** 2)
        s = sunward(k, self.sun)
        body = k.math("MULTIPLY", k.math("POWER", 2.71828, k.math("MULTIPLY", cs, -7.)), k.math("POWER", k.rng(cs, 0., e), 1.6))
        day = k.math("MULTIPLY", body, k.rng(s, -.16, .30))
        glow = k.math("MULTIPLY", k.math("MULTIPLY", k.rng(cs, e * .28, e * .46), k.rng(cs, e * .78, e * .52)), k.rng(s, .02, -.22, 0, .16))
        col = k.mix(k.rng(s, -.14, .16), (1., .34, .09), (.20, .48, 1.))
        col = k.mix(k.rng(s, -.10, -.24), col, (.30, .85, .42))
        emit(k, col, 1.5, k.math("MULTIPLY", k.math("ADD", day, glow), 1.15, True))
        o.data.materials.append(k.m)
        o.visible_shadow = False

    # ------------------------------------------------------------ 會動的：極光、航班、雷雨
    def _aurora(self):
        n, m = 900, 14
        self.au = o = H.Hurricane._mesh("aurora", n * m, np.stack([(i := np.arange((n - 1) * m).reshape(n - 1, m)[:, :-1]), i + m, i + m + 1, i + 1], -1).reshape(-1, 4))
        k = G.Nodes("n_aurora")
        a = k.attr("au", "Vector")
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(a, sp.inputs[0])
        ray = k.noise(a, 2.2, 5, .7, (60, 0, 1))
        band = k.noise(a, 1., 3, .5, (7, 0, .6))
        endf = k.math("MULTIPLY", k.rng(sp.outputs[0], .0, .12), k.rng(sp.outputs[0], 1., .88))
        u = sp.outputs[1]
        up = k.math("MULTIPLY", k.rng(u, 0., .10), k.math("POWER", k.math("SUBTRACT", 1., u), 2.2))
        al = k.math("MULTIPLY", k.math("MULTIPLY", up, k.rng(ray, .32, .72)), k.math("MULTIPLY", k.rng(band, .36, .62), k.math("MULTIPLY", endf, .44)))
        emit(k, k.mix(k.rng(u, .15, .75), (.10, 1., .36), (.55, .16, .75)), 1.7, al)
        o.data.materials.append(k.m)
        o.visible_shadow = False
        self.aun = n, m

    def _planes(self, n=1500):
        """航班：大圓航線，只畫一小段尾光。"""
        r = np.random.default_rng(12)
        A = np.array(CITY)
        w = A[:, 2] ** 1.25                                                                     # 集中在大城之間的航線，才像車流不像刮痕
        i, j = r.choice(len(A), (2, n * 3), p=w / w.sum())
        D = geo(A[:, 0], A[:, 1])
        om = np.arccos(np.clip((D[i] * D[j]).sum(1), -1, 1))
        ok = np.where((om > .12) & (om < 1.5))[0][:n]
        self.pa, self.pb, self.po, self.ph = D[i[ok]], D[j[ok]], om[ok], r.random(len(ok))
        n, self.pm = len(ok), 7
        m = self.pm
        q = (np.arange(n)[:, None] * m * 2 + np.arange(m - 1)[None] * 2).ravel()
        self.pl = o = H.Hurricane._mesh("planes", n * m * 2, np.stack([q, q + 1, q + 3, q + 2], -1))
        P.attr(o, "hd", np.tile(np.repeat(np.linspace(0, 1, m), 2), n))
        k = G.Nodes("n_plane")
        emit(k, k.mix(k.attr("hd"), (.35, .65, 1.), (1., .97, .9)), 1.7, k.math("MULTIPLY", k.math("POWER", k.attr("hd"), 2.4), k.rng(sunward(k, self.sun), .06, -.06, 0., .6)))
        o.data.materials.append(k.m)
        o.parent, o.visible_shadow = self.e, False

    def _storm(self, n=26):
        """赤道附近的雷雨：雲裡一閃一閃（小而短，不會全畫面閃）。"""
        r = np.random.default_rng(21)
        box = [(8, 30, -8, 9), (95, 125, -8, 8), (-75, -50, -12, 6), (15, 32, -26, -14), (-6, 12, 5, 11)]
        self.fl = []
        k = G.Nodes("n_flash")
        ln = k.N.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        k.L.new(k.attr("uv", "Vector"), ln.inputs[0])
        p = k.attr("geo", "Vector")
        emit(k, (.62, .74, 1.), 3.4, k.math("MULTIPLY", k.math("MULTIPLY", k.math("POWER", k.rng(ln.outputs["Value"], 1., 0.), 1.5), k.rng(k.noise(p, 90, 6, .7), .34, .62)), k.N.new("ShaderNodeObjectInfo").outputs["Alpha"]))
        g = np.linspace(-1, 1, 9)
        for i in range(n):
            a, b, c, d = box[i % len(box)]
            lon, lat, s = r.uniform(a, b), r.uniform(c, d), r.uniform(.8, 1.9)
            D = geo(np.array(lon), np.array(lat))
            E = C._unit(np.cross([0, 0, 1.], D)); N = np.cross(D, E)
            X, Y = np.meshgrid(g, g, indexing="ij")
            V = C._unit(D * R + s * (X[..., None] * E + Y[..., None] * N)).reshape(-1, 3)
            q = np.arange(72).reshape(8, 9)[:, :8]
            o = H.Hurricane._mesh("flash", 81, np.stack([q, q + 9, q + 10, q + 1], -1).reshape(-1, 4))
            P.setv(o, V * R * 1.006)
            P.attr(o, "geo", V, "FLOAT_VECTOR")
            P.attr(o, "uv", np.stack([X, Y, 0 * X], -1), "FLOAT_VECTOR")
            o.data.materials.append(k.m)
            o.parent, o.visible_shadow = self.e, False
            self.fl.append((o, r.uniform(0, 3), r.uniform(1.6, 3.4)))

    def update(self, t):
        self.e.rotation_euler.z = -math.pi / 2 - math.radians(self.lon0) + self.SPIN * (t - self.tstill) + math.radians(26) * ss(t, 5.6, 10.6)         # 收尾加速轉：西歐、非洲一片片進入夜晚亮起來
        self.cl.rotation_euler.z = .006 * t
        # 極光：繞地磁北極的一圈，會擺、會往前流
        n, m = self.aun
        a = np.linspace(0, TAU, n)
        col = np.radians(20.5 + 1.5 * np.sin(2 * a + .25 * t) + .75 * np.sin(7 * a - .8 * t) + .38 * np.sin(17 * a + 1.3 * t) + .18 * np.sin(41 * a - 2.1 * t))
        u = np.linspace(0, 1, m)
        ax = np.array(self.e.rotation_euler.to_matrix() @ V3(geo(np.array(-72.), np.array(80.7)).tolist()))
        e1 = C._unit(np.array([0, 1., 0]) - ax[1] * ax); e2 = np.cross(ax, e1)                             # 接縫放在地球背面，正面才不會有一端被切平
        D = np.cos(col)[:, None] * ax + np.sin(col)[:, None] * (np.cos(a)[:, None] * e1 + np.sin(a)[:, None] * e2)
        P.setv(self.au, (D[:, None] * (R + 1.5 + 4.2 * u[None, :, None])).reshape(-1, 3))
        P.attr(self.au, "au", np.stack([np.repeat(a / TAU, m), np.tile(u, n), np.full(n * m, .35 * t)], -1), "FLOAT_VECTOR")
        # 航班
        f = (self.ph + .026 * t / self.po) % 1
        s = np.linspace(-1, 0, self.pm)
        w = np.clip(f[:, None] + s[None] * (.0085 / self.po)[:, None], 0, 1)
        so = np.sin(self.po)[:, None]
        X = (np.sin((1 - w) * self.po[:, None]) / so)[..., None] * self.pa[:, None] + (np.sin(w * self.po[:, None]) / so)[..., None] * self.pb[:, None]
        tn = C._unit(np.cross(X, self.pb[:, None] - self.pa[:, None]))
        wd = (.0125 * (.25 + .75 * np.linspace(0, 1, self.pm)))[None, :, None]
        P.setv(self.pl, np.stack([X * R * 1.006 - tn * wd, X * R * 1.006 + tn * wd], 2).reshape(-1, 3))
        for o, p, T in self.fl:
            q = (t + p) % T
            o.color = (1, 1, 1, .85 * math.exp(-q / .07) + (.6 * math.exp(-(q - .16) / .06) if q > .16 else 0))

    def check(self):
        print("TRIS CHECK 燈 %d 盞；城市都在陸上 %.0f%%" % (self.n, 100 * np.mean(self.land(np.array(CITY)[:, 0], np.array(CITY)[:, 1]) > .3)))


def scene(sun, fade=None):
    w = bpy.data.worlds.new("space")
    bpy.context.scene.world, w.use_nodes = w, True
    k = G.Nodes.__new__(G.Nodes)
    k.N, k.L, k.m = w.node_tree.nodes, w.node_tree.links, w
    bg = next(n for n in k.N if n.type == "BACKGROUND")
    tc = k.N.new("ShaderNodeTexCoord").outputs["Generated"]
    def stars(sc, r0, r1, g):
        vo = k.N.new("ShaderNodeTexVoronoi")
        vo.inputs["Scale"].default_value = sc
        k.L.new(tc, vo.inputs["Vector"])
        sp = k.N.new("ShaderNodeSeparateColor")
        k.L.new(vo.outputs["Color"], sp.inputs[0])
        return k.math("MULTIPLY", k.rng(vo.outputs["Distance"], r1, r0), k.math("MULTIPLY", k.math("POWER", sp.outputs[0], 5.), g))
    st = k.math("ADD", stars(170, .02, .09, 1.6), stars(60, .01, .035, 2.4), True)
    if fade:                                                                                    # 大氣光帶裡不能透出星星：低於這個仰角（sin）就淡掉
        z = k.N.new("ShaderNodeSeparateXYZ"); k.L.new(tc, z.inputs[0])
        st = k.math("MULTIPLY", st, k.rng(z.outputs[2], *fade))
    k.L.new(k.mix(st, (.0009, .0013, .0030), (.85, .91, 1.)), bg.inputs[0])
    K.sunlamp(sun, (1., .93, .84), 4.6, .009, False).data.specular_factor = .12


# 半徑 100；鏡頭在 −Y。
VIEW = [(5., ((-34, -215, 92), (4, -10, 30), 50)), (5., ((30, -128, 62), (18, -78, 47), 34)), (5., ((0, -330, 60), (0, 0, 8), 50)), (5., ((-4, -150, 118), (2, -46, 82), 40))]


def orbit(t):
    """從尼羅河三角洲上空起飛，一路拉遠到整顆地球（極光在最上面），燈從一座城長成一整片。"""
    u = ss(t, .6, 9.4)
    d = math.exp(math.log(133) + (math.log(318) - math.log(133)) * u)
    a, e = math.radians(-101 + 9 * u), math.radians(33 + 3 * u)
    tg = V3((2, -80, 50)) * (1 - ss(t, .3, 7.5)) + V3((4, -6, 14)) * ss(t, .3, 7.5)
    return (d * math.cos(e) * math.cos(a), d * math.cos(e) * math.sin(a), d * math.sin(e)), tuple(tg), 38 + 8 * u


def demo(out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T = time.time()
    a = NightEarth()
    print("TRIS build %.1fs" % (time.time() - T))
    if "check" in mode:
        a.check()
    if not any(m in mode for m in ("still", "motion")):
        return
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera, cam.data.clip_start, cam.data.clip_end = cam, a.near, a.clip
    scene(a.sun)
    sc.render.engine = "BLENDER_EEVEE"
    ev = sc.eevee
    ev.use_raytracing = False
    sc.view_settings.view_transform = "AgX"
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            sc.view_settings.look = lk
            break
        except TypeError:
            pass
    sc.render.resolution_x, sc.render.resolution_y = w, w * 9 // 16
    os.makedirs(out, exist_ok=True)

    def shot(t, v, name, pc, sa):
        p, tg, lens = v(t) if callable(v) else v
        cam.location, cam.data.lens = V3(p), lens
        cam.rotation_euler = (V3(tg) - cam.location).to_track_quat("-Z", "Y").to_euler()
        a.update(t)
        q = time.time()
        sc.render.resolution_percentage, ev.taa_render_samples = pc, sa
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
        print("TRIS %s 算圖 %.1fs" % (name, time.time() - q))
    for m in mode.split("+"):
        if m.startswith("still"):
            for i, (t, v) in enumerate(VIEW):
                if len(m) == 5 or str(i) in m[5:]:
                    shot(t, v, f"s{i}.png", 100, 32)
        if m == "motion":
            for i in range(9):
                shot(.3 + i * 1.15, orbit, f"m{i}.png", 50, 16)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    demo(os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
