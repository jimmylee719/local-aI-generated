"""3D 比較長片「巨人有多高」（第三頻道，16:9）。12 位選手一站一位，由矮到高；換站時鏡頭往上甩過去接起來（尺是直的）。
模型、場景、鏡位都在各自的 craft_*.py，這裡只管：站內時間怎麼對到模型時間、鏡頭路線、甩鏡、渲染設定。一次只載入一位，記憶體小。
用法：~/ai-studio/tools/3d/blender -b --factory-startup -noaudio -P world_cmp_giants.py -- params.json 輸出資料夾
params：who、timeline（[{id,start,dur}] 秒）、marks（{quake}：地震的整片秒數）、cuts（片頭片尾快切）、fps、res、samples、stills [格…] 或 step
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import craft_giants as G  # noqa: E402
import craft_sea as S  # noqa: E402

ss = G.ss

# 站：模組、類別、場景函數（要不要傳主角）、模型時間 tm（站內秒 s, 站長 d, 標記 m）、鏡頭 rows [(時間比例, 位置, 看哪裡, 焦段)] 或 fn（模型時間 → 鏡頭）、sl＝甩鏡位移
real = lambda s, d, m: 2. + s  # noqa: E731
over = lambda a, b: (lambda s, d, m: a + (b - a) * s / d)  # noqa: E731
ST = {
    "giraffe": dict(m="craft_giants", c="Giraffe", scene="giraffe_scene", tm=real, sl=2.2,
                    cam=[(0, (13.0, 6.2, 1.5), (0, .45, 2.85), 34), (.46, (4.6, 6.6, 4.4), (0, 1.3, 4.25), 38), (1, (13.6, 4.2, 1.6), (0, .45, 2.85), 34)]),
    "titan": dict(m="craft_titan", c="Titan", scene="floodplain", tm=real, sl=4.5,
                  cam=[(0, (45., 32., 1.5), (0, 1.5, 4.2), 48), (.45, (19., 35., 3.6), (0, 6.6, 5.5), 53), (1, (56., 24., 1.8), (0, -1.5, 4.2), 49)]),
    "girl": dict(m="craft_girl", c="Girl", scene="lane", arg=1, tm=real, sl=4.5,
                 cam=[(0, (10.2, 25.4, 4.6), (-.2, 0, 6.1), 31), (.46, (7.0, 19.5, 8.6), (-.3, .4, 8.3), 38), (1, (8.6, 26.0, 5.0), (-.2, .2, 6.1), 31)]),
    "tripod": dict(m="craft_tripod", c="Tripod", scene="heath", tm=real, sl=9, vol=(8., 95., 180, .3),
                   cam=[(0, (52, 31, 3.0), (-1, 1, 15.2), 28), (.46, (21, 27, 21), (0, .9, 22.8), 32), (1, (44, 45, 2.6), (-1, 1, 15.2), 28)]),
    "colossus": dict(m="craft_colossus", c="Colossus", scene="rhodes", arg=1, tm=lambda s, d, m: 4.6 + s - m, sl=9, after="cam", sy=0.,
                     cam=[(0, (-13, 27, 30.5), (0, 0, 30), 33), (.45, (-16, 38, 17), (0, 0, 24.5), 30), (1, (-22, 66, 5.5), (1, 0, 20.5), 29)]),
    "whale": dict(m="craft_bluewhale", c="BlueWhale", scene="harbour", tm=real, sl=9,
                  cam=[(0, (24, 24, 3.2), (1.5, .5, 7.4), 27), (.46, (25., 20., 25.), (0, .3, 25.2), 30), (1, (53, 40, 4.0), (-1., 0, 16.6), 27)]),
    "liberty": dict(m="craft_liberty", c="Liberty", scene="harbor", arg=1, tm=over(2., 8.6), sl=22, fn=("orbit", 2., 7.3), base=.18, sy=0.),
    "redwood": dict(m="craft_redwood", c="Redwood", scene="valley", arg=1, tm=real, sl=2.5, fn=("crane", 2., 8.), base=.10, sy=-.02),
    "burj": dict(m="craft_burj", c="Burj", scene="city", arg=1, tm=over(0., 6.1), sl=170,
                 cam=[(0, (330, -760, 34), (0, 0, 300), 24), (.42, (600, -560, 560), (0, 0, 640), 30), (1, (1550, -626, 60), (0, 0, 408), 28)]),
    "everest": dict(m="craft_peaks", c="Everest", scene="himal", arg=1, tm=over(.2, 7.3), sl=1.4, fn=("fly", 0., 9.), base=.5),
    "olympus": dict(m="craft_peaks", c="Olympus", scene="mars", arg=1, tm=over(0., 7.4), sl=40,
                    cam=[(0, (43, -385, 4.4), (10, -320, .9), 33), (.38, (4, -396, 6.2), (11, -320, .2), 33), (.68, (-40, -540, 62), (6, -240, -4), 38), (1, (-150, -850, 235), (0, -75, -8), 40)]),
    "micro": dict(m="craft_micro", c="Micro", scene="earth", arg=1, tm=real, sl=.5,
                  cam=[(0, (1.5, 1.75, .34), (0, .06, .26), 34), (.24, (2.75, 4.2, .95), (0, .05, .90), 36), (.47, (1.25, 2.45, 1.44), (0, .03, 1.42), 38), (.755, (1.75, 1.95, .66), (0, .06, .24), 36), (.88, (4.2, 3.6, 1.00), (0, .05, .92), 37), (1, (5.0, 4.2, 1.08), (0, .05, .93), 37)]),
}


def main():
    av = sys.argv[sys.argv.index("--") + 1:]
    P, OUT = json.load(open(av[0])), os.path.abspath(av[1])
    os.makedirs(OUT, exist_ok=True)
    who, FPS, tl = P["who"], P.get("fps", 60), P["timeline"]
    cfg, sc = ST[who], bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    M = __import__(cfg["m"])
    t0 = time.time()
    a = getattr(M, cfg["c"])()
    r, ee = sc.render, sc.eevee
    r.engine = "BLENDER_EEVEE"
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    roll = getattr(M, cfg["scene"])(*([a] if cfg.get("arg") else []))
    step = roll if callable(roll) else None
    base = []
    for o, span in ([] if step else roll):
        base.append((o, o.location.y))
        if span:                                                                           # 近處的草：試片每 3 公尺繞回一次會跳，長片改成前面再接兩段
            for k in (1, 2):
                c = o.copy()
                sc.collection.objects.link(c)
                base.append((c, o.location.y + 30 * k))
    print("BUILD %.1fs" % (time.time() - t0))
    cam.data.clip_start, cam.data.clip_end = getattr(a, "near", .1), getattr(a, "clip", 1500)

    flock = None
    if who == "titan":                                                                      # 一群翼龍從脖子旁邊飛過：有小東西對照，才看得出多大
        import craft_people
        flock = craft_people.Birds(11, lambda i, t: (-5. + 1.5 * (i % 5) + .5 * math.sin(.7 * t + i), -26 + 4.6 * t + 1.7 * i - 3 * (i % 3), 6.4 + 1.1 * (i % 4) + .6 * math.sin(.9 * t + 2 * i)), 1.5, (.30, .22, .16), (.10, .07, .05), 4, 2.0)

    main_ = next((x for x in tl if x["id"] == who), None)
    mk = P.get("marks", {}).get("quake", 0) - (main_["start"] if main_ else 0)
    SG = [(main_["start"], main_["start"] + main_["dur"], 0., 1., "both", None)] if main_ else []
    SG += [(c["start"], c["start"] + c["dur"], c["a"], c["b"], "", c.get("t0", 3.)) for c in P.get("cuts", []) if c["who"] == who]
    SG.sort()

    def route(rows_):
        U, rows = [c[0] for c in rows_], []
        for _, p, tg, lens in rows_:
            d = Vector(p) - Vector(tg)
            rows.append((math.atan2(d.y, d.x), math.asin(d.z / d.length), math.log(d.length), *tg, lens))
        R = np.array(rows)
        R[:, 0] = np.unwrap(R[:, 0])
        return [S.curve(U, R[:, i]) for i in range(7)]
    path = route(cfg["cam"]) if "cam" in cfg else None
    IN, OUTS = .95, .40

    def model_t(t, sg):
        if sg[5] is not None:
            return sg[5] + t - sg[0]
        return cfg["tm"](t - sg[0], sg[1] - sg[0], mk)

    def look(t, sg):
        """鏡頭位置、看哪裡、焦段（還沒加甩鏡）"""
        s0, s1, a0, a1 = sg[:4]
        u = min(1, max(0, (t - s0) / (s1 - s0)))
        if cfg.get("after") and sg[4]:                                                     # 倒塌：地震前走完路線，之後照試片的跟拍
            e = mk - .8
            if t - s0 >= e:
                p, tg, lens = getattr(M, cfg["after"])(model_t(t, sg))
                return Vector(p), Vector(tg), lens
            u = max(0., (t - s0) / e)
        if "fn" in cfg:
            n, x0, x1 = cfg["fn"]
            b = cfg["base"]                                                                # 函數自己有緩進緩出；再混一點等速，頭尾才不會停住
            q = a0 + (a1 - a0) * u
            p, tg, lens = getattr(M, n)(x0 + (x1 - x0) * q)
            if b < .5:
                p2 = Vector(p) + (Vector(p) - Vector(tg)) * b * .25 * (u - .5)
                return p2, Vector(tg), lens
            return Vector(p), Vector(tg), lens
        q = a0 + (a1 - a0) * (.22 * u + .78 * (u * u * (3 - 2 * u)))
        az, el, ld, x, y, z, lens = (float(f(q)) for f in path)
        lk = P.get("lk", 1.)                                                              # 同樣大小、換長鏡頭：背景被拉近變大
        d, tg, lens = math.exp(ld) * lk, Vector((x, y, z)), lens * lk
        return tg + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * d, tg, lens
    last = next((x["start"] for x in tl if x["id"] == "outro"), 1e9)

    def scene_at(t, sg):
        p, tg, lens = look(t, sg)
        d = (p - tg).length
        s0, s1, mode = sg[0], sg[1], sg[4]
        off = pit = 0.
        if mode == "both":                                                                 # 進場：從下面升上來、煞住；出場：往上甩進天空
            e = min(1, (t - s0) / IN)
            off -= min(cfg["sl"], .55 * max(0., p.z)) * (1 - e) ** 3
            pit -= .62 * (1 - e) ** 3.4
            if s1 < last + .01:
                e = max(0, (t - (s1 - OUTS)) / OUTS)
                off += cfg["sl"] * e ** 2.6
                pit += .95 * e ** 2.8
        n = Vector((noise.noise((t * .35, 0, 0)), noise.noise((0, t * .31, 5)), noise.noise((3, 0, t * .33)))) * .004 * d
        p = p + n + Vector((0, 0, off))
        q = (tg + Vector((0, 0, off)) - p).to_track_quat("-Z", "Y") @ Matrix.Rotation(pit, 3, "X").to_quaternion()
        return p, q.to_euler(), lens

    r.resolution_x, r.resolution_y = P.get("res", [1920, 1080])
    r.fps = FPS
    r.image_settings.file_format, r.image_settings.quality = "JPEG", 95
    ee.taa_render_samples, ee.use_raytracing = P.get("samples", 16), P.get("rt", True)
    ee.shadow_ray_count, ee.shadow_step_count = 2, 8
    if cfg.get("vol"):
        ee.volumetric_tile_size, ee.use_volume_custom_range = "2", True
        ee.volumetric_start, ee.volumetric_end, ee.volumetric_samples, ee.volumetric_sample_distribution = cfg["vol"]
    r.use_motion_blur, r.motion_blur_shutter = P.get("blur", True), .45
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = next((i.identifier for i in type(sc.view_settings).bl_rna.properties["look"].enum_items if "Medium High" in i.identifier), sc.view_settings.look)
    sc.view_settings.exposure = cfg.get("ev", 0.)
    cam.data.shift_x, cam.data.shift_y = P.get("shift") or (cfg.get("sx", -.012), cfg.get("sy", -.050))          # 右邊是尺、左邊是對照圖、下面是名牌和字幕
    cam.rotation_mode = "XYZ"

    def frame(f, sg):
        t = f / FPS
        T = model_t(t, sg)
        cam.animation_data_clear()
        p, e, lens = scene_at(t, sg)
        z = P.get("zoom", 1.)
        if P.get("keys"):                                      # 直式預告：[[格, zoom, shift_y], …] 平滑內插，頭被標題蓋住的那幾秒先退遠再接回
            K = np.array(P["keys"], float); i = int(np.clip(np.searchsorted(K[:, 0], f) - 1, 0, len(K) - 2)); u = float(np.clip((f - K[i, 0]) / (K[i + 1, 0] - K[i, 0]), 0, 1)); u = u * u * (3 - 2 * u)
            z, cam.data.shift_y = (K[i, 1:] * (1 - u) + K[i + 1, 1:] * u).tolist()
        cam.location, cam.rotation_euler, cam.data.lens = p, e, lens * z                        # 煙、雲片、光束要讀鏡頭方向：鏡頭先擺好再更新
        a.update(T)
        if step:
            step(T)
        if flock:
            flock.update(T)
        for o, y in base:
            o.location.y = y - a.speed * (T - 2)
        old = None
        for df in (-1, 0, 1):
            p, e, lens = scene_at((f + df) / FPS, sg)
            if old:
                e = e.to_quaternion().to_euler("XYZ", old)                                      # 同一個方向有兩組角度：make_compatible 只補 360°，換組時插值會翻一圈，動態模糊把整格掃花（2026-12-29）
            old = e
            cam.location, cam.rotation_euler = p, e
            cam.keyframe_insert("location", frame=f + df)
            cam.keyframe_insert("rotation_euler", frame=f + df)
        qa, qb = (scene_at(t + h / FPS, sg)[1].to_quaternion() for h in (-.5, .5))
        fast = qa.rotation_difference(qb).angle > .02
        for own in (r, ee):
            if hasattr(own, "motion_blur_steps"):
                own.motion_blur_steps = 8 if fast else 1
        sc.frame_set(f)
        r.filepath = os.path.join(OUT, f"f{f:05d}.jpg")
        bpy.ops.render.render(write_still=True)

    t0, n = time.time(), 0
    want = set(P["stills"]) if P.get("stills") else None
    for sg in SG:
        for f in range(int(round(sg[0] * FPS)), int(round(sg[1] * FPS))):
            if (f in want) if want is not None else (f % P.get("step", 1) == 0):
                if os.path.exists(os.path.join(OUT, f"f{f:05d}.jpg")) and not P.get("force"):
                    continue
                frame(f, sg)
                n += 1
    print(f"DONE {who} {n} 格 {time.time() - t0:.1f} 秒")


if __name__ == "__main__" and "--" in sys.argv:
    main()
