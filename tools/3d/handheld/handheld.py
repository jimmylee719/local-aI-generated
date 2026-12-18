"""手持攝影機：讓 Blender 鏡頭有「真人拿手機拍」的晃動與節奏（學 Dan Kieft「iPhone 當 Blender 攝影機」2026-12）。

三種來源，最後都變成同一種軌跡（track）再套到相機：
1. procedural(...)  ：程式模擬手持（站著呼吸、走路步伐、緊張手抖），不用手機。
2. 錄好的軌跡 JSON  ：phonecam 網頁（iPhone 陀螺儀）錄的，或 video2track.py 從任何手持影片量出來的。
3. 即時：live_phone.py（開著的 Blender 視窗裡跑），手機轉，Blender 鏡頭跟著轉。

軌跡格式（角度用度，位移用公尺，都相對於開始那一刻）：
{"fps": 60, "source": "phone|video|procedural",
 "samples": [{"t": 0.0, "yaw": 0, "pitch": 0, "roll": 0, "x": 0, "y": 0, "z": 0, "lens": 26}, ...]}
yaw 往左為正、pitch 往上為正、roll 逆時針為正（從相機後面看）；x 往右、y 往前、z 往上（相機開始時的方向）。

在 Blender 腳本裡：
    import sys, os; sys.path.insert(0, os.path.expanduser("~/ai-studio/tools/3d/handheld"))
    import handheld
    tr = handheld.procedural(seconds=6, fps=24, style="walk", seed=3)
    handheld.apply(cam_obj, tr, frame_start=1, scene_fps=24)
"""
import json, math, random

STYLES = {
    #        擺動角度(度) 擺動頻率  抖動(度) 呼吸(度) 步伐上下(m) 步頻(Hz) 前進速度(m/s)
    "stand":   dict(sway=0.9, sway_hz=0.18, jitter=0.12, breath=0.25, bob=0.0, step_hz=0.0, speed=0.0),
    "walk":    dict(sway=1.4, sway_hz=0.25, jitter=0.18, breath=0.2, bob=0.022, step_hz=1.85, speed=1.1),
    "nervous": dict(sway=2.2, sway_hz=0.45, jitter=0.45, breath=0.5, bob=0.0, step_hz=0.0, speed=0.0),
    "run":     dict(sway=2.5, sway_hz=0.4, jitter=0.5, breath=0.3, bob=0.05, step_hz=2.8, speed=3.2),
}


class _Smooth1D:
    """平滑隨機訊號：幾個不同頻率、隨機相位的正弦相加（像 Perlin，但不用 Blender 也能算、可重現）。"""

    def __init__(self, rng, base_hz, octaves=3):
        self.parts = []
        for k in range(octaves):
            hz = base_hz * (1.9 ** k) * rng.uniform(0.8, 1.25)
            self.parts.append((hz, rng.uniform(0, 2 * math.pi), 0.55 ** k))
        self.norm = sum(a for _, _, a in self.parts)

    def __call__(self, t):
        return sum(a * math.sin(2 * math.pi * hz * t + ph) for hz, ph, a in self.parts) / self.norm


def procedural(seconds=6.0, fps=24, style="stand", seed=1, amount=1.0, lens=None):
    """模擬手持軌跡。amount 是整體強度（0.5 = 穩一點、2 = 很晃）。"""
    S = STYLES[style]
    rng = random.Random(seed)
    yaw_n, pit_n, rol_n = (_Smooth1D(rng, S["sway_hz"]) for _ in range(3))
    jy, jp = _Smooth1D(rng, 6.0, 2), _Smooth1D(rng, 7.0, 2)
    br_hz = rng.uniform(0.22, 0.3)
    out = []
    n = int(round(seconds * fps)) + 1
    for i in range(n):
        t = i / fps
        breath = math.sin(2 * math.pi * br_hz * t)
        step = math.sin(2 * math.pi * S["step_hz"] * t) if S["step_hz"] else 0.0
        yaw = S["sway"] * yaw_n(t) + S["jitter"] * jy(t)
        pitch = 0.7 * S["sway"] * pit_n(t) + S["jitter"] * jp(t) + S["breath"] * breath
        roll = 0.6 * S["sway"] * rol_n(t) + (0.6 * step if S["step_hz"] else 0.0)
        # 走路：每一步重心下沉兩次（|sin|），左右換腳時輕微側移
        bob = -S["bob"] * abs(step)
        side = 0.35 * S["bob"] * math.sin(math.pi * S["step_hz"] * t) if S["step_hz"] else 0.0
        s = {"t": round(t, 4), "yaw": yaw * amount, "pitch": pitch * amount, "roll": roll * amount,
             "x": side * amount, "y": S["speed"] * t, "z": bob * amount}
        if lens:
            s["lens"] = lens
        out.append(s)
    return {"fps": fps, "source": "procedural", "style": style, "seed": seed, "samples": out}


def load(path):
    return json.load(open(path))


def resample(track, scene_fps, smooth=0.0):
    """把任意取樣率的軌跡換成每格一筆（線性內插）；smooth>0 時做該秒數的移動平均（去掉手機感測雜訊）。"""
    S = track["samples"]
    if not S:
        return []
    t_end = S[-1]["t"]
    keys = [k for k in ("yaw", "pitch", "roll", "x", "y", "z", "lens") if k in S[0]]
    frames, j = [], 0
    n = int(t_end * scene_fps) + 1
    for i in range(n):
        t = i / scene_fps
        while j < len(S) - 2 and S[j + 1]["t"] < t:
            j += 1
        a, b = S[j], S[min(j + 1, len(S) - 1)]
        u = 0.0 if b["t"] == a["t"] else min(max((t - a["t"]) / (b["t"] - a["t"]), 0.0), 1.0)
        frames.append({k: a[k] + (b[k] - a[k]) * u for k in keys})
    if smooth > 0:
        w = max(1, int(round(smooth * scene_fps)))
        sm = []
        for i in range(len(frames)):
            lo, hi = max(0, i - w // 2), min(len(frames), i + w // 2 + 1)
            sm.append({k: sum(f[k] for f in frames[lo:hi]) / (hi - lo) for k in keys})
        frames = sm
    return frames


def apply(cam, track, frame_start=1, scene_fps=24, smooth=0.0, scale_rot=1.0, scale_move=1.0, keep_existing=True):
    """把軌跡疊到相機上：以相機「現在的位置與方向」為起點，每格打關鍵影格。
    keep_existing=True 時，相機原本若有動畫（例如推軌），手持晃動會疊在上面（用 delta 通道）。"""
    from mathutils import Euler, Matrix, Vector
    frames = resample(track, scene_fps, smooth)
    use_delta = keep_existing and cam.animation_data and cam.animation_data.action
    base_rot = cam.rotation_euler.to_matrix()
    for i, f in enumerate(frames):
        fr = frame_start + i
        # 相機座標：-Z 往前、+Y 往上、+X 往右。R = Ry(yaw)·Rx(pitch)·Rz(roll)（Euler 'ZXY'，和 phonecam 網頁一致）
        local = (Euler((math.radians(f.get("pitch", 0) * scale_rot),
                        math.radians(f.get("yaw", 0) * scale_rot),
                        math.radians(f.get("roll", 0) * scale_rot)), "ZXY")).to_matrix()
        move_local = Vector((f.get("x", 0), f.get("z", 0), -f.get("y", 0))) * scale_move
        if use_delta:
            cam.delta_rotation_euler = local.to_euler()
            cam.delta_location = base_rot @ move_local
            cam.keyframe_insert("delta_rotation_euler", frame=fr)
            cam.keyframe_insert("delta_location", frame=fr)
        else:
            if i == 0:
                loc0, rot0 = cam.location.copy(), base_rot.copy()
            cam.rotation_euler = (rot0 @ local).to_euler()
            cam.location = loc0 + rot0 @ move_local
            cam.keyframe_insert("rotation_euler", frame=fr)
            cam.keyframe_insert("location", frame=fr)
        if "lens" in f:
            cam.data.lens = f["lens"]
            cam.data.keyframe_insert("lens", frame=fr)
    return len(frames)


def stats(track, fps=None):
    """量一條軌跡的「手持感」：角速度的 RMS、主要晃動頻率範圍，用來比較程式模擬和真人錄的。"""
    S = track["samples"]
    if len(S) < 3:
        return {}
    v = []
    for a, b in zip(S, S[1:]):
        dt = max(b["t"] - a["t"], 1e-6)
        v.append(math.sqrt(sum(((b[k] - a[k]) / dt) ** 2 for k in ("yaw", "pitch", "roll"))))
    rms = math.sqrt(sum(x * x for x in v) / len(v))
    span = {k: round(max(s[k] for s in S) - min(s[k] for s in S), 2) for k in ("yaw", "pitch", "roll")}
    return {"ang_speed_rms_deg_s": round(rms, 2), "range_deg": span, "seconds": round(S[-1]["t"], 2)}


if __name__ == "__main__":
    import sys
    st = sys.argv[1] if len(sys.argv) > 1 else "stand"
    tr = procedural(6, 60, st, 1)
    print(st, stats(tr))
