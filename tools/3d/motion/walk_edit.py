"""動作修改工具（一次一種改法）：先把動作每一格烤成關鍵格，在「骨架空間」改數字，再寫回。
用法：Blender -b ... in.blend -P walk_edit.py -- 動作名 out.blend 操作 [操作...]
操作：
  stride:K          四隻腳 IK 目標的前後擺幅（骨架 Y，繞整圈平均）乘 K
  lift:K            四隻腳抬腳高度（骨架 Z 高於最低點的部分）乘 K
  head:DY,DZ        頭部控制器位移（公尺，骨架空間；-Y 是前方）
  body:DZ           身體所有根骨頭（不含腳 IK）上下平移
  shift:GROUP,DF    把某組骨頭的時間錯開 DF 格（循環內插），GROUP=front|hind
  spread:GF,GH      前腳／後腳 IK 目標整體前後移（公尺，-Y 是前）
  bodybob:A         身體上下起伏乘 A（繞平均）
  gait:D[,LIFT]     依真貓步態重建四隻腳軌跡：著地比例 D、共用步幅與地面速度、保留原落地時間
  tilt:DZ           身體前後傾：臀部抬 DZ、肩膀壓 DZ（依骨頭前後位置線性）
  shiftfoot:FL,DF   單隻腳（FL/FR/BL/BR）時間錯開 DF 格
  stridef:K / strideh:K   前腳／後腳步幅
  liftf:K / lifth:K       前腳／後腳抬腳高度
  frontunit:DY      前肩＋前腳整組前後移（-Y 往前）
  frontback:K       前腳往後推的那半段乘 K（早點抬腳）
  spine:DZ          背中段控制器上下 DZ，臀部反向 DZ/2
"""
import bpy, sys, numpy as np
from mathutils import Vector, Quaternion
a = sys.argv[sys.argv.index("--") + 1:]
ACT, OUT, OPS = a[0], a[1], a[2:]
arm = bpy.data.objects["Armature"]; act = bpy.data.actions[ACT]
arm.animation_data.action = act; arm.animation_data.action_slot = act.slots[0]
s, e = int(act.frame_range[0]), int(act.frame_range[1]); L = e - s          # 最後一格 = 第一格
FEET = ["Foot_front_IK_L", "Foot_front_IK_R", "Foot_Back_IK_L", "Foot_Back_IK_R"]
FRONT = ["Foot_front_IK_L", "Foot_front_IK_R", "Knee_front_IK_L", "Knee_front_IK_R", "Shoulder_front_L", "Thigh_front_L", "Thigh_front_R"]
HIND = ["Foot_Back_IK_L", "Foot_Back_IK_R", "Knee_back_IK_L", "Knee_back_IK_R"]
roots = [b.name for b in arm.data.bones if b.parent is None]
BODY = [b for b in roots if b not in FEET]
sc = bpy.context.scene
# 1) 取樣：每格每根骨頭的 location / rotation_quaternion
bag = act.layers[0].strips[0].channelbag(act.slots[0])
animated = sorted({fc.data_path.split('"')[1] for fc in bag.fcurves if fc.data_path.startswith("pose.bones")})
data = {}
for f in range(s, e):
    sc.frame_set(f)
    for n in animated:
        pb = arm.pose.bones[n]
        data.setdefault(n, {"loc": [], "rot": []})
        data[n]["loc"].append(np.array(pb.location)); data[n]["rot"].append(np.array(pb.rotation_quaternion))
for n in data: data[n]["loc"] = np.array(data[n]["loc"]); data[n]["rot"] = np.array(data[n]["rot"])
R = {n: np.array(arm.data.bones[n].matrix_local.to_3x3()) for n in animated}          # 根骨頭：骨架空間位移 = R @ loc
def arm_pos(n): return data[n]["loc"] @ R[n].T
def set_arm(n, P): data[n]["loc"] = P @ np.linalg.inv(R[n]).T
def ensure(n):
    if n not in data:
        pb = arm.pose.bones[n]; data[n] = {"loc": np.tile(np.array(pb.location), (L, 1)), "rot": np.tile(np.array(pb.rotation_quaternion), (L, 1))}
        R[n] = np.array(arm.data.bones[n].matrix_local.to_3x3())
def cyc_shift(x, df):            # 循環內插平移
    t = (np.arange(L) - df) % L; i0 = np.floor(t).astype(int); w = (t - i0)[:, None]
    return x[i0] * (1 - w) + x[(i0 + 1) % L] * w
for op in OPS:
    k, v = op.split(":")
    if k == "stride":
        K = float(v)
        for n in FEET:
            P = arm_pos(n); m = P[:, 1].mean(); P[:, 1] = m + (P[:, 1] - m) * K; set_arm(n, P)
    elif k == "lift":
        K = float(v)
        for n in FEET:
            P = arm_pos(n); lo = P[:, 2].min(); P[:, 2] = lo + (P[:, 2] - lo) * K; set_arm(n, P)
    elif k == "head":
        dy, dz = map(float, v.split(",")); ensure("Head_controller")
        P = arm_pos("Head_controller"); P[:, 1] += dy; P[:, 2] += dz; set_arm("Head_controller", P)
    elif k == "body":
        dz = float(v)
        for n in BODY:
            ensure(n); P = arm_pos(n); P[:, 2] += dz; set_arm(n, P)
    elif k == "bodybob":
        A = float(v)
        bob = arm_pos("Hip")[:, 2] - arm_pos("Hip")[:, 2].mean() if "Hip" in data else None
        for n in BODY:
            if n not in data: continue
            P = arm_pos(n); P[:, 2] = P[:, 2] + bob * (A - 1); set_arm(n, P)
    elif k == "shift":
        g, df = v.split(","); df = float(df)
        for n in (FRONT if g == "front" else HIND):
            if n in data:
                data[n]["loc"] = cyc_shift(data[n]["loc"], df); q = cyc_shift(data[n]["rot"], df)
                data[n]["rot"] = q / np.linalg.norm(q, axis=1, keepdims=True)
    elif k == "spread":
        gf, gh = map(float, v.split(","))
        for n, d in (("Foot_front_IK_L", gf), ("Foot_front_IK_R", gf), ("Foot_Back_IK_L", gh), ("Foot_Back_IK_R", gh)):
            P = arm_pos(n); P[:, 1] += d; set_arm(n, P)
    elif k == "gait":            # 依真貓步態重建四隻腳：著地比例 D、同一步幅、同一地面速度，保留每隻腳原本的落地時間
        D = float(v.split(",")[0]); LIFT = float(v.split(",")[1]) if "," in v else None
        info = {}
        for n in FEET:
            P = arm_pos(n); z0 = P[:, 2].min(); st = P[:, 2] < z0 + 0.006
            # 最長的著地段（循環）
            best = (0, 0)
            for i in range(L):
                if st[i] and not st[i - 1]:
                    j = 0
                    while st[(i + j) % L] and j < L: j += 1
                    if j > best[0]: best = (j, i)
            info[n] = dict(P=P, z0=z0, td=best[1], y_front=P[best[1], 1], y_back=P[(best[1] + best[0] - 1) % L, 1], lift=P[:, 2].max() - z0)
        stride = float(np.mean([i["y_back"] - i["y_front"] for i in info.values()]))
        for n, i in info.items():
            mid = (i["y_back"] + i["y_front"]) / 2; yf, yb = mid - stride / 2, mid + stride / 2
            lift = LIFT if LIFT else max(i["lift"], 0.025)
            P = i["P"].copy()
            for f in range(L):
                u = ((f - i["td"]) % L) / L
                if u < D: P[f, 1] = yf + (yb - yf) * u / D; P[f, 2] = i["z0"]
                else:
                    sw = (u - D) / (1 - D); e3 = sw * sw * (3 - 2 * sw)
                    P[f, 1] = yb + (yf - yb) * e3; P[f, 2] = i["z0"] + lift * np.sin(np.pi * sw) ** 1.5
            set_arm(n, P)
        print("GAIT stride", round(stride, 3), {n: (i["td"], round(i["lift"], 3)) for n, i in info.items()})
    elif k == "tilt":            # 身體前後傾：依骨頭靜止位置的 Y 線性分配，後端（+Y 臀）抬高 DZ、前端（-Y 肩）壓低 DZ（以 ±0.2m 為滿）
        DZ = float(v)
        for n in BODY:
            ensure(n); y = arm.data.bones[n].head_local.y
            P = arm_pos(n); P[:, 2] += DZ * float(np.clip((y - 0.0) / 0.2, -1.5, 1.5)); set_arm(n, P)
    elif k == "shiftfoot":       # 單隻腳（含對應膝蓋方向目標）時間錯開 DF 格
        w, df = v.split(","); df = float(df)
        side = w[1]; fb = "front" if w[0] == "F" else "Back"; kb = "front" if w[0] == "F" else "back"
        for n in (f"Foot_{fb}_IK_{side}", f"Knee_{kb}_IK_{side}"):
            if n in data:
                data[n]["loc"] = cyc_shift(data[n]["loc"], df); q = cyc_shift(data[n]["rot"], df)
                data[n]["rot"] = q / np.linalg.norm(q, axis=1, keepdims=True)
    elif k in ("stridef", "strideh"):
        K = float(v)
        for n in (FEET[:2] if k == "stridef" else FEET[2:]):
            P = arm_pos(n); m = P[:, 1].mean(); P[:, 1] = m + (P[:, 1] - m) * K; set_arm(n, P)
    elif k in ("liftf", "lifth"):
        K = float(v)
        for n in (FEET[:2] if k == "liftf" else FEET[2:]):
            P = arm_pos(n); lo = P[:, 2].min(); P[:, 2] = lo + (P[:, 2] - lo) * K; set_arm(n, P)
    elif k == "frontunit":       # 前肩＋前腳整組前後移（-Y 往前）：改變前腳從身體出來的位置
        dy = float(v)
        for n in ("Shoulder_front_L", "Thigh_front_L", "Thigh_front_R", "Knee_front_IK_L", "Knee_front_IK_R", "Foot_front_IK_L", "Foot_front_IK_R"):
            ensure(n); P = arm_pos(n); P[:, 1] += dy; set_arm(n, P)
    elif k == "frontback":       # 前腳往後推的那半段（骨架 +Y＝往後）縮短，讓前腳早點離地
        K = float(v)
        for n in ("Foot_front_IK_L", "Foot_front_IK_R"):
            P = arm_pos(n); m = P[:, 1].mean(); d = P[:, 1] - m; P[:, 1] = m + np.where(d > 0, d * K, d); set_arm(n, P)
    elif k == "spine":           # 背中段（Spine_controller_1/2）上下，後臀（Hip, Tail 根）反向一半
        dz = float(v)
        for n in ("Spine_controller_1", "Spine_controller_2", "Spine"):
            ensure(n); P = arm_pos(n); P[:, 2] += dz; set_arm(n, P)
        for n in ("Hip",):
            ensure(n); P = arm_pos(n); P[:, 2] -= dz * 0.5; set_arm(n, P)
    else:
        raise SystemExit("unknown op " + op)
# 2) 寫回：刪掉這些骨頭的 location / rotation 曲線，每格重插（最後一格 = 第一格，循環無縫）
for n in data:
    for fc in [fc for fc in bag.fcurves if fc.data_path in (f'pose.bones["{n}"].location', f'pose.bones["{n}"].rotation_quaternion')]:
        bag.fcurves.remove(fc)
    pb = arm.pose.bones[n]
    for i in range(L + 1):
        j = i % L
        pb.location = data[n]["loc"][j]; pb.rotation_quaternion = data[n]["rot"][j]
        pb.keyframe_insert("location", frame=s + i, group=n); pb.keyframe_insert("rotation_quaternion", frame=s + i, group=n)
for fc in bag.fcurves:
    for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
print("EDITED", ACT, OPS, "bones", len(data), "->", OUT)
