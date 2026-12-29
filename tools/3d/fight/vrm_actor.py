"""VRoid／VRM 角色動作工具（2026-12-29 出拳 v4）：整個人每格用公式算，不靠 Blender 的 IK 限制。

Actor(glb, 名字, 世界位置, 面向角度) → .solve(控制) 算出每根骨頭 → .bake(時間表) 打關鍵格。
自己的座標：前＝+Y、右＝+X、上＝+Z。角度用度：yaw 正＝往左轉、lean 正＝往前傾、side 正＝往右倒。
"""
import json
import math
import struct

import bpy
from mathutils import Matrix, Quaternion, Vector

FN = ("Thumb", "Index", "Middle", "Ring", "Little")
V = Vector


def R(yaw=0., lean=0., side=0.):
    r = math.radians
    return Matrix.Rotation(r(yaw), 3, "Z") @ Matrix.Rotation(-r(lean), 3, "X") @ Matrix.Rotation(r(side), 3, "Y")


def frame(d, up):
    """欄＝(d×up, d, up) 的正交座標。"""
    d = V(d).normalized()
    u = V(up) - d * V(up).dot(d)
    if u.length < 1e-5:
        u = d.orthogonal()
    u.normalize()
    return Matrix((d.cross(u), d, u)).transposed()


def turn(d0, u0, d1, u1):
    return frame(d1, u1) @ frame(d0, u0).transposed()


def slerp(A, B, k):
    return A.to_quaternion().slerp(B.to_quaternion(), k).to_matrix()


class Track:
    """[(時間, 值)…] → 平滑曲線（單調三次，不會衝過頭）；值可以是數字或 tuple。"""

    def __init__(self, *keys):
        self.t = [k[0] for k in keys]
        v = [k[1] if isinstance(k[1], (tuple, list)) else (k[1],) for k in keys]
        self.scalar = not isinstance(keys[0][1], (tuple, list))
        self.v, self.m = v, []
        n = len(keys)
        for c in range(len(v[0])):
            s = [(v[i + 1][c] - v[i][c]) / (self.t[i + 1] - self.t[i]) for i in range(n - 1)]
            m = [0.] * n
            for i in range(1, n - 1):
                if s[i - 1] * s[i] > 0:
                    h0, h1 = self.t[i] - self.t[i - 1], self.t[i + 1] - self.t[i]
                    w1, w2 = 2 * h1 + h0, h1 + 2 * h0
                    m[i] = (w1 + w2) / (w1 / s[i - 1] + w2 / s[i])
            self.m.append(m)

    def __call__(self, t):
        T = self.t
        if t <= T[0]:
            r = self.v[0]
        elif t >= T[-1]:
            r = self.v[-1]
        else:
            i = max(k for k in range(len(T)) if T[k] <= t)
            h = T[i + 1] - T[i]
            u = (t - T[i]) / h
            a, b, c, d = 2 * u**3 - 3 * u * u + 1, u**3 - 2 * u * u + u, -2 * u**3 + 3 * u * u, u**3 - u * u
            r = [a * self.v[i][k] + b * h * self.m[k][i] + c * self.v[i + 1][k] + d * h * self.m[k][i + 1] for k in range(len(self.v[0]))]
        return r[0] if self.scalar else V(r)


class Actor:
    def __init__(self, glb, name, loc=(0, 0, 0), yaw=0.):
        old = set(bpy.data.objects)
        oldm = set(bpy.data.materials)
        bpy.ops.import_scene.gltf(filepath=glb)
        new = [o for o in bpy.data.objects if o not in old]
        for o in [o for o in new if o.name.startswith("Icosphere")]:
            new.remove(o)
            bpy.data.objects.remove(o, do_unlink=True)
        self.mats = [m for m in bpy.data.materials if m not in oldm]
        self.arm = next(o for o in new if o.type == "ARMATURE")
        self.arm.name = name
        self.mesh = {k: next(o for o in new if o.type == "MESH" and o.name.startswith(k)) for k in ("Face", "Body", "Hair")}
        self.arm.rotation_mode = "XYZ"
        self.arm.location, self.arm.rotation_euler = loc, (0, 0, math.radians(yaw))
        self.W = Matrix.Translation(loc) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
        f = open(glb, "rb")
        f.read(12)
        n, _ = struct.unpack("<II", f.read(8))
        G = json.loads(f.read(n))
        f.close()
        fm = next(m for m in G["meshes"] if m["name"].startswith("Face"))
        names = (fm.get("extras") or fm["primitives"][0].get("extras"))["targetNames"]
        self.fcl = {x.split("Fcl_", 1)[-1]: i for i, x in enumerate(names)}
        self.kb = self.mesh["Face"].data.shape_keys.key_blocks
        B = self.arm.data.bones
        self.H = {b.name: b.head_local.copy() for b in B}
        self.rest = {b.name: b.matrix_local.copy() for b in B}
        self.par = {b.name: b.parent.name if b.parent else None for b in B}
        self.order = [b.name for b in B]
        self.order.sort(key=lambda x: len(B[x].parent_recursive))
        g = lambda a, b: (self.H["J_Bip_" + b] - self.H["J_Bip_" + a])
        self.la, self.lf = g("R_UpperArm", "R_LowerArm").length, g("R_LowerArm", "R_Hand").length
        self.lt, self.ls = g("R_UpperLeg", "R_LowerLeg").length, g("R_LowerLeg", "R_Foot").length
        self.hl = g("R_Hand", "R_Middle1").length + .022                  # 手腕到拳面中心
        self.chains = self._chains(G)
        for b in self.arm.pose.bones:
            b.rotation_mode = "QUATERNION"
        self.lastq = {}

    # ------------------------------------------------ 一格
    def solve(self, c):
        """c：hips(位置偏移) hipR chestR headR(3x3) fist{R,L}(拳心位置) back{R,L}(手背朝向) elbow{R,L}(肘往哪)
        shrug{R,L}(肩往前送 0–1) foot{R,L}(腳掌球位置 xyz) toe{R,L}(腳尖角度) heel{R,L}(腳跟抬起角度) knee{R,L} curl{R,L}。回傳 {骨名: 旋轉差, 位置}。"""
        H, b, D, P = self.H, "J_Bip_", {}, {}
        hip = c["hipR"]
        P["C_Hips"], D["C_Hips"] = H[b + "C_Hips"] + V(c["hips"]), hip

        def child(n, p, rot):
            P[n] = P[p] + D[p] @ (H[b + n] - H[b + p])
            D[n] = rot
        child("C_Spine", "C_Hips", slerp(hip, c["chestR"], .30))
        child("C_Chest", "C_Spine", slerp(hip, c["chestR"], .68))
        child("C_UpperChest", "C_Chest", c["chestR"])
        child("C_Neck", "C_UpperChest", slerp(c["chestR"], c["headR"], .45))
        child("C_Head", "C_Neck", c["headR"])
        CH = c["chestR"]
        for s, x in (("R", 1), ("L", -1)):
            q = c["shrug" + s]
            child(s + "_Shoulder", "C_UpperChest", CH @ Matrix.Rotation(x * q * .5, 3, "Z") @ Matrix.Rotation(-x * q * .16, 3, "Y"))
            ua, la, ha = s + "_UpperArm", s + "_LowerArm", s + "_Hand"
            P[ua] = P[s + "_Shoulder"] + D[s + "_Shoulder"] @ (H[b + ua] - H[b + s + "_Shoulder"])
            f_, S = c["fist" + s], P[ua]
            if isinstance(f_, dict):                                       # c＝跟著胸口走的點、w＝自己座標的固定點、k＝混合
                tgt = P["C_UpperChest"] + CH @ (V(f_["c"]) - H[b + "C_UpperChest"])
                tgt = tgt.lerp(V(f_["w"]), f_["k"])
            else:
                tgt = V(f_)
            d = (tgt - S).normalized()
            for _ in range(5):
                w = tgt - d * self.hl
                v = w - S
                L = v.length
                top = (self.la + self.lf) * .997
                k = top * .94
                r = L if L <= k else k + (top - k) * (1 - math.exp(-(L - k) / (top - k)))
                u = v / L
                m = (self.la**2 - self.lf**2 + r * r) / (2 * r)
                pole = V(c["elbow" + s])
                pole = (pole - u * pole.dot(u)).normalized()
                E = S + u * m + pole * math.sqrt(max(0, self.la**2 - m * m))
                w = S + u * r
                d = (w - E).normalized()
            rd = V((x, 0, 0))
            back = V(c["back" + s])
            D[ua] = turn(rd, V((0, -1, 0)), E - S, pole)
            P[la] = E
            hand = turn(rd, V((0, 0, 1)), d, back)
            D[la] = slerp(turn(rd, V((0, -1, 0)), d, pole), hand, .55)
            P[ha], D[ha] = w, hand
            # 手指：每一節往掌心捲；拇指壓在食指、中指外面
            cu = c["curl" + s]
            for fi, f in enumerate(FN):
                acc = Matrix.Identity(3)
                for i in (1, 2, 3):
                    n = f"{s}_{f}{i}"
                    pr = ha if i == 1 else f"{s}_{f}{i - 1}"
                    P[n] = P[pr] + D[pr] @ (H[b + n] - H[b + pr])
                    if f == "Thumb":
                        nx = f"{s}_{f}{min(3, i + 1)}"
                        d0 = (H[b + nx] - H[b + n]) if i < 3 else (H[b + n] - H[b + f"{s}_{f}2"])
                        td = V((x * .84, .22, -.50)) if i == 1 else V((x * .50, -.68, -.54)) if i == 2 else V((x * .22, -.97, -.10))
                        k = V(d0).normalized().rotation_difference(td.normalized()).to_matrix()
                        D[n] = hand @ slerp(Matrix.Identity(3), k, cu)
                    else:
                        a = (72, 98, 62)[i - 1] + (fi - 2) * (3 if i == 1 else 0)
                        acc = Matrix.Rotation(x * math.radians(a) * cu, 3, "Y") @ acc
                        D[n] = hand @ acc
            # 腿：腳掌球釘住，腳跟抬起繞著它轉
            ul, ll, ft, tb = s + "_UpperLeg", s + "_LowerLeg", s + "_Foot", s + "_ToeBase"
            P[ul] = P["C_Hips"] + hip @ (H[b + ul] - H[b + "C_Hips"])
            yaw = Matrix.Rotation(math.radians(c["toe" + s]), 3, "Z")
            F = yaw @ Matrix.Rotation(-math.radians(c["heel" + s]), 3, "X")
            ball = V(c["foot" + s]) + V((0, 0, H[b + tb].z))
            ank = ball + F @ (H[b + ft] - H[b + tb])
            v = ank - P[ul]
            top = (self.lt + self.ls) * .998
            r = min(v.length, top)
            u = v.normalized()
            m = (self.lt**2 - self.ls**2 + r * r) / (2 * r)
            kn = V(c.get("knee" + s) or yaw @ V((0, 1, 0)))
            kn = (kn - u * kn.dot(u)).normalized()
            K = P[ul] + u * m + kn * math.sqrt(max(0, self.lt**2 - m * m))
            A = P[ul] + u * r
            self.gap = max(getattr(self, "gap", 0), (A - ank).length)
            z = V((0, 0, -1))
            D[ul] = turn(z, V((0, 1, 0)), K - P[ul], kn)
            P[ll], D[ll] = K, turn(z, V((0, 1, 0)), A - K, kn)
            P[ft], D[ft] = A, F
            P[tb], D[tb] = A + F @ (H[b + tb] - H[b + ft]), slerp(F, yaw, .85)
        return {b + n: (D[n], P[n]) for n in D}

    # ------------------------------------------------ 頭髮、帽繩：VRM 彈簧骨
    def _chains(self, G):
        nm = [n.get("name") for n in G["nodes"]]
        kids = {n.get("name"): [nm[c] for c in n.get("children", [])] for n in G["nodes"]}
        out = []
        for g in G["extensions"]["VRM"]["secondaryAnimation"]["boneGroups"]:
            for r in g["bones"]:
                n, ch = nm[r], []
                while n and n in self.H:
                    ch.append(n)
                    k = [x for x in kids.get(n, []) if x in self.H]
                    n = k[0] if k else None
                out.append((ch, g["stiffiness"]))
        return out

    def simulate(self, ctrl, t0, t1, hz=240, stiff=1., drag=.055, grav=2.2, warm=.5):
        """用動作時間積分一次，之後任何時間都能查。"""
        self.sim, dt = [], 1 / hz
        self.simt0, self.simhz = t0, hz
        W, Wr = self.W, self.W.to_3x3()
        g = self.par
        state = {}
        n = int((t1 - t0 + warm) * hz) + 2
        for i in range(n):
            t = t0 - warm + i * dt
            S = self.solve(ctrl(max(t, t0)))
            rot = {}
            for ci, (ch, k) in enumerate(self.chains):
                root = g[ch[0]]
                anc = root
                while anc not in S:
                    anc = g[anc]
                Dp, Pp = S[anc]
                hp = self.H[anc]
                hd = Pp + Dp @ (self.H[ch[0]] - hp)
                for j, b in enumerate(ch):
                    if j == len(ch) - 1 and len(ch) > 1:
                        continue
                    axis = (self.H[ch[j + 1]] - self.H[b]) if j + 1 < len(ch) else (self.H[b] - self.H[anc]).normalized() * .07
                    L = axis.length
                    hw = W @ hd
                    want = hw + Wr @ (Dp @ axis)
                    x, v = state.get((ci, j), (want.copy(), V((0, 0, 0))))
                    om = (7 + 9 * k) * stiff * 6.283 / 2.2
                    a = (want - x) * om * om - v * 2 * .28 * om + V((0, 0, -grav))
                    v = v + a * dt
                    x = x + v * dt
                    e = (x - hw).normalized()
                    w0 = (want - hw).normalized()
                    if e.dot(w0) < .45:                                   # 最多彎約 63 度
                        q = w0.rotation_difference(e)
                        q = Quaternion(q.axis, 1.10)
                        e = q @ w0
                    nx = hw + e * L
                    v = v - e * v.dot(e)
                    state[(ci, j)] = (nx, v)
                    el = Wr.transposed() @ e
                    Dn = (Dp @ axis).normalized().rotation_difference(el).to_matrix() @ Dp
                    rot[b] = Dn
                    hd, Dp = hd + el * L, Dn
            if t >= t0 - dt:
                self.sim.append({b: m.to_quaternion() for b, m in rot.items()})

    def _spring(self, t):
        i = (t - self.simt0) * self.simhz
        a = max(0, min(len(self.sim) - 2, int(i)))
        f = max(0, min(1, i - a))
        return {b: q.slerp(self.sim[a + 1][b], f).to_matrix() for b, q in self.sim[a].items()}

    # ------------------------------------------------ 打關鍵格
    def apply(self, c, t=None, fr=None):
        S = self.solve(c)
        sp = self._spring(t) if t is not None and hasattr(self, "sim") else {}
        M = {}
        sc = c.get("scale", {})
        for n in self.order:
            rest, p = self.rest[n], self.par[n]
            pm = M[p] @ self.rest[p].inverted() @ rest if p else rest
            pb = self.arm.pose.bones[n]
            if n in S:
                D, P = S[n]
                m = (D @ rest.to_3x3()).to_4x4()
                m.translation = P if n.endswith("C_Hips") else pm.translation
            elif n in sp:
                m = (sp[n] @ rest.to_3x3()).to_4x4()
                m.translation = pm.translation
            else:
                m = pm
            basis = pm.inverted() @ m
            q = basis.to_quaternion()
            if n in self.lastq and self.lastq[n].dot(q) < 0:
                q.negate()
            self.lastq[n] = q
            M[n] = m.copy()
            pb.rotation_quaternion = q
            if n.endswith("C_Hips"):
                pb.location = basis.translation
            if n in sc:
                pb.scale = sc[n]
            if fr is not None:
                if n in S or n in sp:
                    pb.keyframe_insert("rotation_quaternion", frame=fr)
                if n.endswith("C_Hips"):
                    pb.keyframe_insert("location", frame=fr)
                if n in sc:
                    pb.keyframe_insert("scale", frame=fr)
        for n, w in c.get("face", {}).items():
            k = self.kb[f"target_{self.fcl[n]}"]
            k.value = w
            if fr is not None:
                k.keyframe_insert("value", frame=fr)
        return S

    def point(self, S, bone, rest_pt):
        """某根骨頭上的點（用靜止座標指定）→ 世界座標。"""
        D, P = S[bone]
        return self.W @ (P + D @ (V(rest_pt) - self.H[bone]))

    def local(self, w):
        return self.W.inverted() @ V(w)
