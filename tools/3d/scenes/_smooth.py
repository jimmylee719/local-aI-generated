"""場景片渲成 60 格／秒（或任何輸出格率），動作才會像真的一樣順。

場景腳本照 24 格寫時間軸（T、關鍵格、模擬都不用改），輸出時每一格對應一個「來源時間」t（可帶小數）：
- 關鍵格動畫、剛體快取：Blender 本身會照小數格內插（2026-12-19 實測 frame_set(f, subframe) 與渲染都會）。
- 腳本自己用 Python 擺的物件（apply_state(f)、只看整數格的 handler）：取整數格 f 和 f+1 兩個狀態，
  位置／縮放線性內插、旋轉球面內插。
- 一步比前後兩步都大 4 倍以上（瞬移、換場）或隱藏顯示切換時不內插，取比較近的那一格；相機這樣跳就整格用最近的整數格（剪接點不會出現半途畫面）。
  不用固定距離判斷：2026-12-19 第一版用 1.5 單位，引擎和小鎮場景單位大，相機每格正常移動就超過，被當成剪接點而退回 24 格頓動。

2026-12-19 為什麼：24 格渲完再用 ffmpeg 加快 1.25 倍會每 5 格丟 1 格，畫面每 4 格頓一下（使用者：鐵球落下有頓點）；
24 格在 60Hz 手機上本來就會抖。改成直接渲 60 格。

用法（場景腳本的動畫迴圈）：
    import _smooth
    for i, t in _smooth.out_times(F0, F1, FPS, P.get("out_fps", FPS)):
        _smooth.goto(sc, t, apply_state)      # 沒有 apply_state 就傳 None
        r.filepath = os.path.join(OUT, f"f{i:04d}.png"); bpy.ops.render.render(write_still=True)
"""
import math

import bpy
from mathutils import Matrix


def out_times(f0, f1, src_fps, out_fps):
    """[(輸出格編號從 1 起, 來源時間)]，總長度和原本 f0..f1 一樣（(f1-f0+1)/src_fps 秒）。"""
    n = int(round((f1 - f0 + 1) * out_fps / src_fps))
    return [(i + 1, min(f1, f0 + i * src_fps / out_fps)) for i in range(n)]


def blur(sc, on=True, shutter=0.5):
    """動態模糊（快門 0.5 = 180°，和一般攝影機一樣）。只給關鍵格／剛體驅動的場景用。"""
    sc.render.use_motion_blur = bool(on)
    sc.render.motion_blur_shutter = shutter


def _state(objs):
    return [(o.matrix_basis.copy(), o.hide_render) for o in objs]


def _set(sc, f, sub, apply):
    sc.frame_set(f, subframe=sub)
    if apply:
        apply(f)


_MEMO = {}


def _at(sc, f, apply, objs):
    """整數格 f 的狀態（物件 matrix_basis／隱藏、相機世界座標），算過就記住。"""
    f = max(sc.frame_start, min(sc.frame_end, f))
    if f not in _MEMO:
        if len(_MEMO) > 6:
            _MEMO.pop(min(_MEMO))
        _set(sc, f, 0.0, apply)
        cam = sc.camera
        _MEMO[f] = (_state(objs), cam.matrix_world.copy() if cam else None)
    return _MEMO[f]


def _move(ma, mb):
    return (ma.translation - mb.translation).length, ma.to_quaternion().rotation_difference(mb.to_quaternion()).angle


def _jump(m0, m1, m2, m3, ratio=4.0, d_min=1e-4):
    """m1→m2 這一步比前一步、後一步都大很多 → 瞬移或剪接點。用比例，不用固定距離（場景單位大小不一）。
    d_min：相機用「到原點距離的 3%」，不然撞擊震動（每格方向亂跳）會被當成剪接點，整段退回整數格。"""
    d, r = _move(m1, m2)
    dp, rp = _move(m0, m1)
    dn, rn = _move(m2, m3)
    return (d > d_min and d > ratio * max(dp, dn)) or (r > 0.05 and r > ratio * max(rp, rn))


def goto(sc, t, apply=None, lerp=True):
    """lerp=False：handler 已經照小數格算（例如引擎曲軸一格轉 200°，內插會轉錯方向），只檢查剪接點。"""
    f = int(math.floor(t + 1e-6))
    a = t - f
    if a < 1e-4 or f >= sc.frame_end:
        _set(sc, int(round(t)), 0.0, apply)
        return
    objs = list(sc.objects)
    (S0, C0), (A, CA), (B, CB), (S3, C3) = (_at(sc, g, apply, objs) for g in (f - 1, f, f + 1, f + 2))
    if CA is not None and _jump(C0, CA, CB, C3, d_min=0.03 * max(1.0, CA.translation.length)):      # 相機剪接點：整格用最近的整數格
        _set(sc, f if a < 0.5 else f + 1, 0.0, apply)
        return
    _set(sc, f, a, apply)
    if not lerp:
        return
    rw = sc.rigidbody_world
    live_rb = bool(rw and rw.enabled)
    for o, s0, (ma, ha), (mb, hb), s3 in zip(objs, S0, A, B, S3):
        if (live_rb and o.rigid_body is not None) or (ma == mb and ha == hb):
            continue        # 物理快取 Blender 自己會內插（物理世界關掉、改由程式讀模擬資料擺位置的不算）
        dt, dr = _move(ma, o.matrix_basis)
        if dt > 1e-5 or dr > 1e-5 or (o.matrix_basis.to_scale() - ma.to_scale()).length > 1e-5:
            continue        # 關鍵格動畫：Blender 已照小數格內插過（比對要容許浮點誤差，不能用 !=）
        # 只在整數格被程式擺位置的物件（例如從模擬資料逐格讀位置；身上有「出現」關鍵格也算）
        if ha != hb or _jump(s0[0], ma, mb, s3[0]):
            o.matrix_basis, o.hide_render = (ma, ha) if a < 0.5 else (mb, hb)
        else:
            la, ra, sa = ma.decompose()
            lb, rb, sb = mb.decompose()
            o.matrix_basis = Matrix.LocRotScale(la.lerp(lb, a), ra.slerp(rb, a), sa.lerp(sb, a))
