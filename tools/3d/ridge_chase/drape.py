"""布料模擬：衣服比身體大一號，收縮在身體外面 → 真的皺褶。算一次就存檔（cloth/*.npz）"""
import os, hashlib
import bpy, numpy as np
import _craft as C
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cloth"); os.makedirs(D, exist_ok=True)


def drape(o, key, pin, grow=.10, inset=.010, frames=45, grav=.5, stiff=12., bend=.35, wind=0.):
    """o：衣服網格（靜止姿勢、世界座標）。pin 0–1 每點固定程度；grow 布多出來的比例；inset 身體比衣服小多少。直接改 o 的點，回傳皺褶凹處 0–1。"""
    v0, n0 = C.arrays(o); sig = hashlib.md5(np.round(v0, 4).tobytes() + repr((pin.sum().round(2), grow, float(np.sum(inset)), frames, grav, stiff, bend)).encode()).hexdigest()[:10]; f = f"{D}/{key}_{sig}.npz"
    if os.path.exists(f): v = np.load(f)["v"]
    else:
        sc = bpy.context.scene; body = o.copy(); body.data = o.data.copy(); body.name = key + "_body"; sc.collection.objects.link(body); body.modifiers.clear()
        body.data.vertices.foreach_set("co", (v0 - n0 * np.broadcast_to(inset, len(v0))[:, None]).ravel().astype("f")); body.data.update(); cm = body.modifiers.new("c", "COLLISION"); body.collision.thickness_outer = .002; body.collision.cloth_friction = 12
        w = o.copy(); w.data = o.data.copy(); w.name = key + "_cloth"; sc.collection.objects.link(w); w.modifiers.clear(); w.vertex_groups.clear(); g = w.vertex_groups.new(name="pin")
        for lv in np.unique(np.round(pin, 1)):
            if lv > 0: g.add(np.nonzero(np.round(pin, 1) == lv)[0].tolist(), float(lv), "REPLACE")
        md = w.modifiers.new("cloth", "CLOTH"); s = md.settings; s.quality = 7; s.mass = .25; s.tension_stiffness = s.compression_stiffness = stiff; s.shear_stiffness = stiff * .4; s.bending_stiffness = bend; s.air_damping = 2.; s.shrink_min = -grow; s.vertex_group_mass = "pin"; s.pin_stiffness = 1.
        s.effector_weights.gravity = grav; c = md.collision_settings; c.use_collision = True; c.distance_min = .003; c.collision_quality = 3; c.use_self_collision = True; c.self_distance_min = .003
        md.point_cache.frame_start, md.point_cache.frame_end = 1, frames; cur = sc.frame_current
        for i in range(1, frames + 1): sc.frame_set(i)
        ev = w.evaluated_get(bpy.context.evaluated_depsgraph_get()); v = np.empty(len(v0) * 3); ev.data.vertices.foreach_get("co", v); v = v.reshape(-1, 3); sc.frame_set(cur)
        for q in (w, body): bpy.data.objects.remove(q, do_unlink=True)
        np.savez_compressed(f, v=v); print("布料", key, len(v0), "點，平均位移", round(float(np.linalg.norm(v - v0, axis=1).mean()) * 1000, 1), "mm 最大", round(float(np.linalg.norm(v - v0, axis=1).max()) * 1000, 1), flush=True)
    o.data.vertices.foreach_set("co", v.ravel().astype("f")); o.data.update(); return cavity(o)


def cavity(o, it=10, amp=.0035):
    """凹處：跟周圍平均比，低的地方暗"""
    v, n = C.arrays(o); e = np.empty(len(o.data.edges) * 2, "i"); o.data.edges.foreach_get("vertices", e); a, b = e.reshape(-1, 2).T; c = np.bincount(np.r_[a, b], minlength=len(v)); s = v.copy()
    for _ in range(it): s = np.stack([np.bincount(np.r_[a, b], np.r_[s[b, k], s[a, k]], len(v)) for k in range(3)], 1) / np.maximum(1, c)[:, None]
    return np.clip(((s - v) * n).sum(1) / amp, 0, 1)
