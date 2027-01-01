"""3D 比較長片「能量」（第三頻道，16:9）。12 位選手由小到大，一站可以有好幾個鏡頭（硬切），換站時鏡頭往右甩過去接起來（能量尺是橫的）。
模型、場景都在各自的 craft_*.py；這裡只管：每站怎麼建、每個鏡頭的路線、甩鏡、渲染設定。一次只載入一位，記憶體小。
用法：~/ai-studio/tools/3d/blender -b --factory-startup -noaudio -P world_cmp_energy.py -- params.json 輸出資料夾
params：who、shots（timeline.py 算好的鏡頭表：{who,start,dur,cam,u:[起,迄],tm:[每格的模型時間],in,out,ev}）、fps、res、samples、stills [格…] 或 step、zoom、shift、keys
"""
import importlib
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
import craft_peaks as K  # noqa: E402

# 站：m 模組、c 類別或 make、n 手震比例；鏡頭名 → [(比例, 位置, 看哪裡, 焦段)…] 或模組裡的函數名（吃模型時間）
ST = {
    "mosquito": dict(m="craft_mosquito", c="Mosquito", n=.0025, cams=dict(
        orbit=[(0, (29., 6.5, 2.4), (0, -.9, -.45), 81), (.44, (7.3, 7.6, 4.8), (0, 1.15, .06), 100), (.60, (8.4, 5.6, 6.6), (.4, .4, .2), 96), (1, (19., 20., 6.0), (.1, -.9, -.55), 86)],
        face=[(0, (6.6, 7.6, 4.2), (0, 1.22, .12), 101), (1, (7.2, 6.6, 5.2), (0, 1.22, .12), 101)],
        wide=[(0, (22., 17., 5.4), (.1, -.9, -.55), 86), (1, (19., 20., 6.0), (.1, -.9, -.55), 86)])),
    "heart": dict(m="craft_heart", c="Heart", n=.0015, cams=dict(
        orbit=[(0, (-13., -49., 5.), (.4, .3, .1), 66), (.50, (4.5, -27., -.5), (1.6, -1.6, -2.0), 90), (1, (17., -47., 1.5), (.6, .2, -.1), 68)],
        front=[(0, (-6., -50., 3.), (.4, .3, -.1), 68), (1, (4., -46., 2.), (.4, .3, -.1), 68)])),
    "trebuchet": dict(m="craft_trebuchet", c="make", n=.0025, cams=dict(
        wheel=[(0, (-10.6, -6.9, 2.0), (-4.9, -1.2, 2.5), 33), (1, (-8.2, -7.6, 3.0), (-4.2, -1.0, 2.9), 33)],
        axle=[(0, (3.9, -5.2, 8.1), (-.3, -.3, 6.4), 40), (1, (2.5, -5.0, 8.9), (-.4, -.3, 6.5), 40)],
        swing=lambda t: swing(t))),
    "chocolate": dict(m="craft_chocolate", c="make", n=.0012, cams=dict(
        push="push",
        label=[(0, (15.5, -22, 17.5), (3.6, 0, 8.2), 70), (1, (12.0, -21, 16.0), (3.2, 0, 8.4), 70)],
        crack=[(0, (-9.5, -21.5, 15.), (-1.0, -.2, 8.0), 66), (1, (-3.0, -23.5, 13.4), (-.4, 0, 8.0), 66)],
        wide=[(0, (6.5, -40, 16.), (.9, 0, 7.0), 56), (1, (-2.0, -43, 17.5), (.9, 0, 7.0), 56)])),
    "lightning": dict(m="craft_lightning", c="make", n=.0004, cams=dict(
        wide="wide",
        strike=[(0, (1.2, -9.1, 1.6), (1.1, .9, 4.6), 22), (1, (1.1, -8.7, 1.6), (1.05, 1.2, 4.6), 22)])),
    "saturn": dict(m="craft_saturn", c="Saturn", n=.0006, cams=dict(
        pad=[(0, (64, -158, -20), (-6, 0, 24), 36), (1, (54, -146, -19), (-6, 0, 24), 36)],
        engine=[(0, (10.5, -19.5, 3.4), (.3, 0, 6.6), 26), (1, (9, -17, 3.2), (.3, 0, 6.9), 26)],      # 低機位仰看：五個鐘形噴嘴和歧管都在畫面裡（評審 73 → 81）
        follow="follow")),
    "hurricane": dict(m="craft_hurricane", c="Hurricane", n=.0004, cams=dict(dive="dive")),
    "humanity": dict(m="craft_nightearth", c="NightEarth", n=.0004, cams=dict(orbit="orbit")),
    "verne": dict(m="craft_polarcannon", c="PolarCannon", n=.0006, cams=dict(
        view=lambda t: wider(M_("craft_polarcannon").view(t), .84),                       # 退一點：雪山頂和腳下的人都要在字卡以外
        bore=[(0, (-40, -70, 11.5), (0, 0, 17.), 27), (1, (-29, -56, 9.0), (0, 0, 17.8), 27)])),
    "asteroid": dict(m="craft_asteroid", c="Asteroid", n=.0004, sharp=(-9., 3.3), cams=dict(
        follow=lambda t: wider(M_("craft_asteroid").follow(t), 1 - .30 * G.ss(t, 4.2, 6.8)))),
    "sun": dict(m="craft_sun", c="Sun", n=.0003, cams=dict(close="close")),
    "merger": dict(m="craft_merger", c="Merger", n=.0004, cams=dict(
        orbit="orbit",
        wave=[(0, (-6., -31., 5.6), (0, 0, .3), 34), (1, (5., -23., 8.4), (0, 0, -.5), 38)])),
}


M_ = importlib.import_module
SAMPLES = dict(sun=8, hurricane=10, merger=10, humanity=12)                                 # 自發光或每格很貴的站：取樣少一點看不出差別


def wider(v, k):
    return v[0], v[1], v[2] * k


def swing(t):
    """投石機揮臂：鏡頭後退時機器留在畫面右半，石球往右上飛出去；左下留給名牌。"""
    u, w = G.ss(t, .1, 1.9), G.ss(t, 2.6, 5.2)
    return (-12.5 - 3.5 * u - 3 * w, -18.0 - 8.0 * u - 4 * w, 2.0 + .3 * u + .3 * w), (-3.0 + 3.4 * u + 2.2 * w, 0, 5.2 + 5.8 * u + .5 * w), 24


def stage(who, sc, cam):
    """建這一站：回傳 (主角, 每格更新函數)。引擎設定照各自的試片（評審看過的那套）。"""
    cfg, ee = ST[who], sc.eevee
    M = importlib.import_module(cfg["m"])
    a = getattr(M, cfg["c"])()
    ee.use_raytracing, ee.shadow_ray_count, ee.shadow_step_count = False, 1, 6
    step = None
    if who in ("mosquito", "heart", "trebuchet", "chocolate"):
        ee.use_raytracing, ee.shadow_ray_count, ee.shadow_step_count = True, 2, 8
        step = G.SCENE[cfg["m"][6:].capitalize()]()
    elif who == "lightning":
        ee.use_raytracing, ee.shadow_ray_count, ee.shadow_step_count, ee.shadow_pool_size = True, 2, 8, "1024"
        ee.shadow_resolution_scale = .6                                                     # 1080p 會印 Shadow buffer full（影子會漏掉、閃），降一點就不會
        step = M.scene()
    elif who == "humanity":
        M.scene(a.sun)
    elif who == "merger":
        K.sunlamp((-.5, .75, .35), (.55, .70, 1.), 1.6, .2, False)
        K.sunlamp((.8, .3, .25), (1., .70, .45), 1.0, .2, False)
    elif who == "sun":
        import craft_nightearth as N
        N.scene((-.5, .8, .25))
    else:
        M.scene()
        ee.shadow_resolution_scale = .5
        if who in ("saturn", "hurricane"):
            ee.shadow_pool_size = "1024" if who == "saturn" else "512"

    def update(t):
        bpy.context.view_layer.update()
        a.update(t)
        if step:
            step(t)
        if who == "hurricane":
            M.horizon(cam.location.z)
    return M, a, update


def main():
    av = sys.argv[sys.argv.index("--") + 1:]
    P, OUT = json.load(open(av[0])), os.path.abspath(av[1])
    os.makedirs(OUT, exist_ok=True)
    who, FPS = P["who"], P.get("fps", 60)
    cfg, sc = ST[who], bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    t0 = time.time()
    r, ee = sc.render, sc.eevee
    r.engine = "BLENDER_EEVEE"
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    M, a, update = stage(who, sc, cam)
    print("BUILD %.1fs" % (time.time() - t0))
    cam.data.clip_start, cam.data.clip_end = getattr(a, "near", .1), getattr(a, "clip", 1500)
    SH = [dict(s, f0=int(round(s["start"] * FPS)), n=int(round(s["dur"] * FPS))) for s in P["shots"] if s["who"] == who]

    def route(rows_):
        U, rows = [c[0] for c in rows_], []
        for _, p, tg, lens in rows_:
            d = Vector(p) - Vector(tg)
            rows.append((math.atan2(d.y, d.x), math.asin(d.z / d.length), math.log(d.length), *tg, lens))
        R = np.array(rows)
        R[:, 0] = np.unwrap(R[:, 0])
        return [S.curve(U, R[:, i]) for i in range(7)]
    path = {k: v if callable(v) else getattr(M, v) if isinstance(v, str) else route(v) for k, v in cfg["cams"].items()}
    IN, OUTS = .95, .40

    def look(x, sh):
        """x＝這個鏡頭的第幾格（可以有小數、可以稍微超出頭尾）→ 位置、看哪裡、焦段、模型時間"""
        tm = sh["tm"]
        i = min(max(x, 0), len(tm) - 1)
        j = min(int(i), len(tm) - 2)
        T = tm[j] + (tm[j + 1] - tm[j]) * (x - j)                                          # 頭尾照同樣速度外插，動態模糊才不會少半格
        c = path[sh["cam"]]
        if callable(c):
            p, tg, lens = c(T)
            return Vector(p), Vector(tg), lens, T
        u = x / sh["n"]
        if sh.get("ease", 1):
            v = min(1, max(0, u))
            u = .35 * u + .65 * (v * v * (3 - 2 * v))
        q = sh["u"][0] + (sh["u"][1] - sh["u"][0]) * u
        az, el, ld, tx, ty, tz, lens = (float(f(q)) for f in c)
        d, tg = math.exp(ld), Vector((tx, ty, tz))
        return tg + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * d, tg, lens, T

    def scene_at(x, sh):
        p, tg, lens, T = look(x, sh)
        t, yaw = (sh["f0"] + x) / FPS, 0.
        if sh.get("in"):                                                                   # 進場：從左邊甩進來、煞住；出場：往右甩走。只轉頭不移動，任何尺度都適用
            yaw += .62 * (1 - min(1, max(0, x / FPS / IN))) ** 3.4
        if sh.get("out"):
            yaw -= .95 * max(0, (x / FPS - (sh["n"] / FPS - OUTS)) / OUTS) ** 2.8
        n = Vector((noise.noise((t * .35, 0, 0)), noise.noise((0, t * .31, 5)), noise.noise((3, 0, t * .33)))) * cfg["n"] * (p - tg).length
        q = (tg - p - n).to_track_quat("-Z", "Y") @ Matrix.Rotation(yaw, 3, "Y").to_quaternion()
        return p + n, q.to_euler(), lens, T

    r.resolution_x, r.resolution_y = P.get("res", [1920, 1080])
    r.fps = FPS
    r.image_settings.file_format, r.image_settings.quality = "JPEG", 95
    ee.taa_render_samples = P.get("samples") or SAMPLES.get(who, 16)
    r.use_motion_blur, r.motion_blur_shutter = P.get("blur", True), .45
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = next((i.identifier for i in type(sc.view_settings).bl_rna.properties["look"].enum_items if "Medium High" in i.identifier), sc.view_settings.look)
    cam.data.shift_x, cam.data.shift_y = P.get("shift") or (0., -.030)                      # 上面是能量尺、下面是名牌和字幕
    cam.rotation_mode = "XYZ"

    def frame(f, sh):
        x = f - sh["f0"]
        cam.animation_data_clear()
        p, e, lens, T = scene_at(x, sh)
        z = P.get("zoom", 1.)
        if P.get("keys"):                                                                  # 直式預告：[[格, zoom, shift_y], …]
            Q = np.array(P["keys"], float); i = int(np.clip(np.searchsorted(Q[:, 0], f) - 1, 0, len(Q) - 2)); u = float(np.clip((f - Q[i, 0]) / (Q[i + 1, 0] - Q[i, 0]), 0, 1)); u = u * u * (3 - 2 * u)
            z, cam.data.shift_y = (Q[i, 1:] * (1 - u) + Q[i + 1, 1:] * u).tolist()
        if not P.get("keys"):
            cam.data.shift_x, cam.data.shift_y = P.get("shift") or (sh.get("sx", 0.), sh.get("sy", -.030))
        cam["lens0"] = lens
        cam.location, cam.rotation_euler, cam.data.lens = p, e, lens * z                    # 煙、雲片、光環要讀鏡頭方向：鏡頭先擺好再更新
        sc.view_settings.exposure = sh.get("ev", 0.)
        update(T)
        old = None
        for df in (-1, 0, 1):
            p, e, _, _ = scene_at(x + df, sh)
            if old:
                e = e.to_quaternion().to_euler("XYZ", old)                                  # 同一個方向有兩組角度，換組時插值會翻一圈（2026-12-29）
            old = e
            cam.location, cam.rotation_euler = p, e
            cam.keyframe_insert("location", frame=f + df)
            cam.keyframe_insert("rotation_euler", frame=f + df)
        qa, qb = (scene_at(x + h, sh)[1].to_quaternion() for h in (-.5, .5))
        fast = qa.rotation_difference(qb).angle > .02
        lo, hi = cfg.get("sharp", (0, 0))                                                   # 鏡頭跟著主角一起飛的段落：主角沒打關鍵格，開模糊會整顆糊掉
        r.use_motion_blur = P.get("blur", True) and (fast or not lo < T < hi)
        for own in (r, ee):
            if hasattr(own, "motion_blur_steps"):
                own.motion_blur_steps = 8 if fast else 1
        sc.frame_set(f)
        r.filepath = os.path.join(OUT, f"f{f:05d}.jpg")
        bpy.ops.render.render(write_still=True)

    t0, n = time.time(), 0
    want = set(P["stills"]) if P.get("stills") else None
    for sh in SH:
        t1, m = time.time(), 0
        for f in range(sh["f0"], sh["f0"] + sh["n"]):
            if (f in want) if want is not None else (f % P.get("step", 1) == 0):
                if os.path.exists(os.path.join(OUT, f"f{f:05d}.jpg")) and not P.get("force"):
                    continue
                frame(f, sh)
                m += 1
        n += m
        if m:
            print("SHOT %s %s %.1fs/格" % (who, sh["cam"], (time.time() - t1) / m))
    print(f"DONE {who} {n} 格 {time.time() - t0:.1f} 秒")


if __name__ == "__main__" and "--" in sys.argv:
    main()
