"""兩個黑洞合併（長片「能量」壓軸，TWO BLACK HOLES MERGE，GW150914）。1 單位約 100 公里，質心在原點，時空片在 z=SHEET。
    import craft_merger as M; a = M.Merger(); a.update(t)      # t＝影片秒；MERGE 那一刻合併，真實的 0.2 秒放慢約 40 倍
試片：blender -b --factory-startup -noaudio -P craft_merger.py -- Merger 輸出資料夾 [check|still|motion] [寬]
真的部分：36＋29 個太陽質量 → 62；軌道半徑照 τ^(1/4) 縮、角速度照 τ^(−3/8) 加快（重力輻射的牛頓近似），合併後振鈴指數衰減；
重力波用延遲時間 t−r/c 算，所以波紋是真的四極螺旋，越往裡越密。黑洞四周沒有吸積盤（GW150914 沒有看到光），
看得到它們是因為背後的星光被彎了：天空每個方向照點質量透鏡公式 β＝θ−θE²/θ 去取星空，愛因斯坦環和弧會自己出來。
畫成一張片子的「時空」是示意，說明欄要寫。"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _craft as C  # noqa: E402
import craft_giants as G  # noqa: E402
import craft_hurricane as H  # noqa: E402
import craft_nightearth as N  # noqa: E402
import craft_peaks as K  # noqa: E402
import craft_people as P  # noqa: E402

TAU, V3, ss, nss = C.TAU, Vector, G.ss, G.nss
MERGE, M1, M2, MF = 6.0, 36 / 65, 29 / 65, 62 / 65
A0, CW, SHEET, WMAX, RS = 7.6, 9.5, 1.0, 13.5, 1.75             # 開始的距離、波速、片子高度、最快角速度、總質量對應的黑洞半徑


class Orbit:
    """先積分成表，之後用內插：延遲時間要查很多個過去的時刻。"""
    def __init__(self, kc=8.6):
        self.t = t = np.arange(-14, 30, 1 / 480)
        tau = np.maximum(MERGE - t, 1e-3)
        w = np.minimum(.625 * kc * tau ** -.375, WMAX)
        w = np.where(t > MERGE - .02, WMAX, w)
        self.ph = np.cumsum(w) / 480
        self.ph -= np.interp(0, t, self.ph)
        a = A0 * (tau / MERGE) ** .25
        self.a = np.where(t < MERGE, a, 0) * np.interp(t, [MERGE - .16, MERGE + .05], [1, 0])
        amp = .34 * (tau / MERGE) ** -.25
        rise = np.minimum(amp, 1.22)
        self.am = np.where(t < MERGE, rise, 1.22 * np.exp(-np.maximum(t - MERGE, 0) / .34))

    def __call__(self, t, what):
        return np.interp(t, self.t, getattr(self, what))


GLOW = int(os.environ.get("MERGER_GLOW", "0"))
BEAM = int(os.environ.get("MERGER_BEAM", "1"))                  # 光子環照視線算：一側亮一側暗（_craft.photon_ring）
KERR = float(os.environ.get("MERGER_KERR", "0")) if BEAM else 0.                # 光子環照視線算：一側亮一側暗、黑影壓成 D 形（_craft.photon_ring）；數字＝D 形壓多深，.05 上下


class Merger:
    near, clip, speed = .1, 4000., 0.
    t0, dt, tstill = 0., 1., 4.4

    def __init__(self):
        self.orb = Orbit()
        nr, nt = 560, 900
        r = np.concatenate([np.linspace(.05, 34, 420, endpoint=False), np.linspace(34, 95, 140)])
        X, T = np.meshgrid(r, np.arange(nt) * TAU / nt, indexing="ij")
        self.r, self.th = X.ravel(), T.ravel()
        i = np.arange((nr - 1) * nt).reshape(nr - 1, nt)
        self.s = o = H.Hurricane._mesh("sheet", nr * nt, np.stack([i, i + nt, np.roll(i, -1, 1) + nt, np.roll(i, -1, 1)], -1).reshape(-1, 4))
        self.x, self.y = self.r * np.cos(self.th), self.r * np.sin(self.th)
        P.attr(o, "xy", np.stack([self.x, self.y, 0 * self.x], -1), "FLOAT_VECTOR")
        o.data.materials.append(self._sheet())
        o.visible_shadow = False
        self.h = []
        for m in ("h1", "h2", "hf"):
            b = N.ball(m, 1., 90)
            k = G.Nodes(m)
            k.put(k.b.inputs["Base Color"], (0, 0, 0)); k.b.inputs["Specular IOR Level"].default_value = 0.
            b.data.materials.append(k.m)
            S_ = 1.9 if GLOW or BEAM else 1.32                                                            # GLOW：殼放大到 1.9，環外多一圈往外淡掉的暖光（只有細白線會被看成「描白邊的黑圓片」）
            e_, w_ = math.sqrt(1 - 1 / S_ ** 2), 1.14 / (S_ * math.sqrt(1 - 1 / S_ ** 2) / (1 / S_))   # 黑影邊緣的 cos；w_＝同樣粗細的環在這個殼上要縮幾倍
            q = N.ball(m + "ring", S_, 90)                                                        # 光子環：貼著黑影的一圈細光
            k = G.Nodes(m + "r")
            lw = k.N.new("ShaderNodeLayerWeight")
            lw.inputs[0].default_value = .5
            cs = k.math("SUBTRACT", 1., lw.outputs["Facing"])                                     # 殼 1.32，黑影邊緣在 cos＝.653
            ring = k.math("MULTIPLY", k.rng(cs, e_ - .025 * w_, e_ - .007 * w_), k.rng(cs, e_ + .011 * w_, e_ - .003 * w_))
            ring = k.math("MULTIPLY", ring, k.rng(N.sunward(k, (.80, -.10, .59)), -.95, .75, .16, 1.))     # 迎面轉過來的那側亮、另一側暗，才不像畫上去的白圈
            halo = k.math("MULTIPLY", k.rng(cs, .0, .64), k.math("MULTIPLY", k.rng(cs, .67, .64), .022))
            oa = k.N.new("ShaderNodeObjectInfo").outputs["Alpha"]
            side = k.rng(N.sunward(k, (.80, -.10, .59)), -.95, .85, .05, 1.)
            glow = k.math("MULTIPLY", k.math("MULTIPLY", k.math("POWER", k.rng(cs, .45, e_), 5.), k.rng(cs, e_ + .011 * w_, e_ - .003 * w_)), .07)
            if BEAM:
                sp = .35 if m != "hf" else 1.                                                      # 合併前兩顆幾乎不轉，合併後的那顆轉得快（真實約 .67）
                ring, dark, lr = C.photon_ring(k, cs, e_, w_ * .8, beam=.30 + .28 * sp, flat=KERR * sp)
                side = k.rng(lr, -1., 1., .05, 1.)
                pw = k.math("MULTIPLY", k.math("MULTIPLY", side, k.math("ADD", 1.6, k.math("MULTIPLY", k.noise(k.N.new("ShaderNodeTexCoord").outputs["Object"], 2.1, 5, .7), 4.6))), k.math("SUBTRACT", 1., dark))
                N.emit(k, k.mix(side, (1., .52, .20), (1., .90, .74)), pw, k.math("MAXIMUM", dark, k.math("ADD", k.math("MULTIPLY", ring, oa), k.math("MULTIPLY", k.math("MULTIPLY", glow, k.math("ADD", .5, side)), k.math("MAXIMUM", oa, .7)), True)))
            else:
                N.emit(k, k.mix(side, (1., .52, .20), (1., .90, .74)), k.math("MULTIPLY", k.math("MULTIPLY", side, side), k.math("ADD", 1.6, k.math("MULTIPLY", k.noise(k.N.new("ShaderNodeTexCoord").outputs["Object"], 2.1, 5, .7), 4.6))), k.math("MULTIPLY", k.math("ADD", ring, glow) if GLOW else ring, oa, True))
            q.data.materials.append(k.m)
            for z in (b, q):
                z.visible_shadow = False
            self.h.append((b, q))
        self._sky()

    # ------------------------------------------------------------ 時空片
    def _sheet(self):
        k = G.Nodes("m_sheet")
        xy, h, f = k.attr("xy", "Vector"), k.attr("h"), k.attr("fade")
        sp = k.N.new("ShaderNodeSeparateXYZ")
        k.L.new(xy, sp.inputs[0])

        def lines(step, w):
            out = None
            for s in sp.outputs[:2]:
                x = k.math("ABSOLUTE", k.math("SUBTRACT", k.math("FRACT", k.math("ADD", k.math("DIVIDE", s, step), 500.)), .5))
                x = k.rng(x, w / step, w / step * .35)
                out = x if out is None else k.math("MAXIMUM", out, x)
            return out
        g = k.math("ADD", k.math("MULTIPLY", lines(2., .040), .9), k.math("MULTIPLY", lines(.5, .017), .30), True)
        up, dn = k.rng(h, .03, .75), k.rng(h, -.03, -.75)
        base = k.mix(dn, k.mix(up, (.10, .30, .62), (1., .56, .16)), (.16, .10, .62))
        glow = k.math("ADD", k.math("MULTIPLY", g, k.math("ADD", .75, k.math("MULTIPLY", up, 5.5))), k.math("ADD", k.math("MULTIPLY", up, .20), k.math("ADD", k.math("MULTIPLY", dn, .22), .030)))
        k.put(k.b.inputs["Base Color"], (.010, .016, .034))
        k.b.inputs["Roughness"].default_value, k.b.inputs["Specular IOR Level"].default_value = .5, .0
        k.put(k.b.inputs["Emission Color"], base)
        k.put(k.b.inputs["Emission Strength"], k.math("MULTIPLY", glow, f))
        hide, self.mask = None, []                                                                 # 黑影就是黑的：從鏡頭看過去落在黑洞圓盤裡的網格一律不畫
        inc = k.N.new("ShaderNodeNewGeometry").outputs["Incoming"]
        for _ in range(3):
            c, lim, d = k.N.new("ShaderNodeCombineXYZ"), k.N.new("ShaderNodeValue"), k.N.new("ShaderNodeVectorMath")
            d.operation = "DOT_PRODUCT"
            k.L.new(inc, d.inputs[0]); k.L.new(c.outputs[0], d.inputs[1])
            self.mask.append((c, lim.outputs[0]))
            x = k.math("LESS_THAN", k.math("MULTIPLY", d.outputs["Value"], -1.), lim.outputs[0])
            hide = x if hide is None else k.math("MULTIPLY", hide, x)
        f = k.math("MULTIPLY", f, hide)
        k.put(k.b.inputs["Alpha"], k.math("MULTIPLY", f, k.math("ADD", k.math("ADD", .44, k.math("MULTIPLY", up, .22)), k.math("MULTIPLY", g, .45)), True))
        k.m.surface_render_method = "DITHERED"
        return k.m

    # ------------------------------------------------------------ 天空：銀河＋兩個重力透鏡
    def _sky(self):
        w = bpy.data.worlds.new("lensed")
        bpy.context.scene.world, w.use_nodes = w, True
        k = G.Nodes.__new__(G.Nodes)
        k.N, k.L, k.m = w.node_tree.nodes, w.node_tree.links, w
        bg = next(n for n in k.N if n.type == "BACKGROUND")

        def vm(op, a, b=None, sc=None):
            n = k.N.new("ShaderNodeVectorMath")
            n.operation = op
            for s, v in zip(n.inputs, (a, b)):
                if v is not None:
                    k.put(s, v) if not isinstance(v, tuple) else setattr(s, "default_value", v)
            if sc is not None:
                k.put(n.inputs["Scale"], sc)
            return n.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else "Vector"]
        d = vm("NORMALIZE", k.N.new("ShaderNodeTexCoord").outputs["Generated"])
        self.lens, tot = [], d
        for _ in range(2):
            c, e = k.N.new("ShaderNodeCombineXYZ"), k.N.new("ShaderNodeValue")
            self.lens.append((c, e.outputs[0]))
            off = vm("SUBTRACT", d, c.outputs[0])
            r2 = k.math("ADD", vm("DOT_PRODUCT", off, off), 1e-5)
            tot = vm("SUBTRACT", tot, vm("SCALE", off, None, k.math("DIVIDE", e.outputs[0], r2)))
        p = vm("NORMALIZE", tot)
        # 銀河：一條帶子，雲氣＋暗塵
        axis = tuple(C._unit(np.array((.57, -.02, -.82))))
        q = k.math("ABSOLUTE", k.math("ADD", vm("DOT_PRODUCT", p, axis), k.math("MULTIPLY", k.math("SUBTRACT", k.noise(p, 2.2, 4, .55), .5), .22)))
        band = k.math("POWER", 2.71828, k.math("MULTIPLY", k.math("MULTIPLY", q, q), -22.))
        neb, dust = k.noise(p, 4.5, 12, .64), k.noise(p, 6.5, 12, .66, (1, 1, 1.4))
        core = k.rng(vm("DOT_PRODUCT", p, tuple(C._unit(np.array((.16, .97, .14))))), .25, 1.)
        lum = k.math("MULTIPLY", band, k.math("MULTIPLY", k.rng(neb, .28, .78), k.math("ADD", .28, k.math("MULTIPLY", core, .95))))
        lum = k.math("MULTIPLY", lum, k.math("SUBTRACT", 1., k.math("MULTIPLY", k.rng(dust, .50, .66), k.math("MULTIPLY", band, .93))))
        gas = k.mix(k.rng(neb, .40, .75), (.20, .30, .62), (1., .74, .50))
        # 星星：三種大小，顏色不同，銀河裡更密
        st = None
        for sc_, r0, g, pw in ((230., .16, 1.5, 3.), (95., .10, 2.6, 5.), (34., .050, 5., 6.)):
            vo = k.N.new("ShaderNodeTexVoronoi")
            vo.inputs["Scale"].default_value = sc_
            k.L.new(p, vo.inputs["Vector"])
            s3 = k.N.new("ShaderNodeSeparateColor")
            k.L.new(vo.outputs["Color"], s3.inputs[0])
            x = k.math("MULTIPLY", k.rng(vo.outputs["Distance"], r0, r0 * .2), k.math("MULTIPLY", k.math("POWER", s3.outputs[0], pw), k.math("MULTIPLY", g, k.math("ADD", .45, k.math("MULTIPLY", band, 1.1)))))
            c = k.mix(k.math("MULTIPLY", x, 1.), (0, 0, 0), k.mix(s3.outputs[1], (.62, .76, 1.), (1., .78, .54)))
            x_ = vm("SCALE", c, None, k.math("MAXIMUM", x, 1.))
            st = x_ if st is None else vm("ADD", st, x_)
        col = vm("ADD", vm("SCALE", gas, None, k.math("MULTIPLY", lum, .62)), st)
        k.L.new(vm("ADD", col, (.0010, .0014, .0032)), bg.inputs[0])

    def holes(self, t):
        a, ph = float(self.orb(t, "a")), float(self.orb(t, "ph"))
        u = V3((math.cos(ph), math.sin(ph), 0))
        return u * a * M2, -u * a * M1

    def update(self, t):
        p1, p2 = self.holes(t)
        j = ss(t, MERGE - .10, MERGE + .06)
        ring = .24 * math.exp(-max(0, t - MERGE) / .55) * math.cos(2 * float(self.orb(t, "ph"))) * j
        rad = (RS * M1 * (1 - j) + .001, RS * M2 * (1 - j) + .001, RS * MF * (j if j > .01 else .001))
        ph = float(self.orb(t, "ph"))
        for (b, q), p, r in zip(self.h, (p1, p2, V3((0, 0, 0))), rad):
            for o in (b, q):
                o.location = p
                near = float(ss(2.9 - (p1 - p2).length, 0., 1.4)) * (1 - j)                       # 快碰到時互相拉長，中間接成一座黑橋
                if b.name.startswith("hf"):
                    near = 0.
                o.color = (1, 1, 1, (1 - .97 * near) if near else 1 + 3.4 * math.exp(-max(0, t - MERGE) / .38) * j)
                o.scale = (r * (1 + ring), r * (1 - ring), r) if o.name.startswith("hf") else (r * (1 + .42 * near), r, r)
                if KERR and o is b:
                    o.scale = o.scale * .80
                o.rotation_euler.z = ph
        cam = bpy.context.scene.camera
        if cam:
            for (c, e), p, m in zip(self.lens, (p1, p2), (M1, M2)):
                v = p - cam.location
                D = v.length
                v = v / D
                for i in range(3):
                    c.inputs[i].default_value = v[i]
                e.default_value = (RS * m * 3.1 / D) ** 2 * (1 if j < 1 else MF)                   # 愛因斯坦角的平方；比真的小一點，環才看得完整
            for (c, lim), p, r in zip(self.mask, (p1, p2, V3((0, 0, 0))), rad):
                v = p - cam.location
                D = v.length
                for i in range(3):
                    c.inputs[i].default_value = v[i] / D
                lim.default_value = math.sqrt(max(0., 1 - (r * 1.0 / D) ** 2)) if r > .01 else 2.
        # 時空片：兩口井＋往外跑的四極螺旋波
        tr = t - self.r / CW
        amp, phr = self.orb(tr, "am"), self.orb(tr, "ph")
        w = amp * np.cos(2 * self.th - 2 * phr) * 2.1 / np.sqrt(self.r + 3.2) * nss(self.r, .6, 5.)
        w *= 1 + .12 * np.exp(-((tr - MERGE) / .40) ** 2)                                              # 合併那一刻的波最高
        z = SHEET + w
        for p, m in ((p1, M1), (p2, M2)):
            z = z - 2.2 * m / np.sqrt((self.x - p.x) ** 2 + (self.y - p.y) ** 2 + (.8 * (RS * m * (1 - j) + RS * MF * j)) ** 2)               # 漏斗口剛好接在黑洞的赤道上：黑洞坐在自己壓出來的洞裡
        P.setv(self.s, np.stack([self.x, self.y, z], -1))
        P.attr(self.s, "h", w * np.sqrt(self.r + 3.2) / 2.6 * nss(self.r, 90, 30))
        P.attr(self.s, "fade", nss(self.r, 92, 26))
        self.s.data.update()

    def check(self):
        o = self.orb
        n = (o(MERGE, "ph") - o(0, "ph")) / TAU
        print("TRIS CHECK 合併前 %.1f 圈；最快每格轉 %.1f 度；開始 %.2f、合併前 .2 秒 %.2f 距離" % (n, math.degrees(WMAX / 60), o(0, "a"), o(MERGE - .2, "a")))


def orbit(t):
    a = math.radians(-96 + 3.0 * t)
    d = 24 - 6.5 * ss(t, 0, 5.6) + 9.5 * ss(t, 5.9, 9.4)
    e = math.radians(9.5 + 2 * ss(t, 0, 4.4) + 15 * ss(t, 3.6, 6.4))                        # 先平視，看背後的銀河被彎；合併前升高看螺旋
    return (d * math.cos(e) * math.cos(a), d * math.cos(e) * math.sin(a), d * math.sin(e)), (0, 0, 1.6 - 1.8 * ss(t, 3.6, 6.4)), 34


VIEW = [(1.0, orbit), (4.9, ((3.2, -11.5, 4.3), (0, 0, .1), 36)), (5.96, orbit), (7.6, orbit)]


def demo(out, mode, w):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    T = time.time()
    a = Merger()
    print("TRIS build %.1fs" % (time.time() - T))
    if "check" in mode:
        a.check()
    if not any(m in mode for m in ("still", "motion")):
        return
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera, cam.data.clip_start, cam.data.clip_end = cam, a.near, a.clip
    K.sunlamp((-.5, .75, .35), (.55, .70, 1.), 1.6, .2, False)
    K.sunlamp((.8, .3, .25), (1., .70, .45), 1.0, .2, False)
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
        bpy.context.view_layer.update()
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
                shot((.6, 2.2, 3.8, 4.9, 5.6, 5.94, 6.25, 6.8, 8.0)[i], orbit, f"m{i}.png", 50, 16)


if __name__ == "__main__" and "--" in sys.argv:
    av = sys.argv[sys.argv.index("--") + 1:]
    demo(os.path.abspath(av[1]), av[2] if len(av) > 2 else "still", int(av[3]) if len(av) > 3 else 960)
