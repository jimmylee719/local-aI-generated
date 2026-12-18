"""在「開著的 Blender」裡跑（Scripting 分頁 → 開啟此檔 → 執行，或 Blender MCP 執行同樣內容）：
場景相機即時跟著手機轉、走、變焦（phonecam/server.py 要先開著）。
手機按「● 錄」時，時間軸會從開頭往前跑、每格打關鍵格——就像 Dan Kieft 用 iPhone 在 Blender 裡「演」一次鏡頭；
再按停止，時間軸停住，相機動畫留在場景裡，直接渲染即可。重跑一次就覆蓋那段關鍵格。

停止跟隨：在 Python Console 執行  bpy.app.driver_namespace["phonecam_stop"]()
"""
import bpy, json, math, ssl, time, urllib.request
from mathutils import Quaternion, Vector

URL = "https://127.0.0.1:8797/latest"
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE  # 自己這台的自簽憑證
state = {"align": None, "cam0": None, "loc0": None, "reset": None, "rec": False, "t0": 0, "f0": 1, "run": True}


def _yaw(q):
    f = q @ Vector((0, 0, -1))
    return math.atan2(f.y, f.x)


def poll():
    if not state["run"]:
        return None
    sc = bpy.context.scene; cam = sc.camera
    if cam is None:
        return 0.2
    try:
        d = json.load(urllib.request.urlopen(URL, timeout=0.2, context=CTX))
    except Exception:
        return 0.5
    q = Quaternion(d["q"])
    if state["cam0"] is None or d.get("reset") != state["reset"]:
        cam.rotation_mode = "QUATERNION"
        state["cam0"] = cam.matrix_world.to_quaternion(); state["loc0"] = cam.location.copy()
        state["align"] = _yaw(state["cam0"]) - _yaw(q); state["reset"] = d.get("reset")
        state["pos0"] = Vector(d.get("pos", (0, 0, 0)))
    rz = Quaternion((0, 0, 1), state["align"])
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = rz @ q
    cam.location = state["loc0"] + rz @ (Vector(d.get("pos", (0, 0, 0))) - state["pos0"])
    cam.data.lens = d.get("lens", cam.data.lens)
    rec = bool(d.get("rec"))
    if rec and not state["rec"]:
        state["t0"], state["f0"] = time.time(), sc.frame_start
    state["rec"] = rec
    if rec:
        fr = state["f0"] + int((time.time() - state["t0"]) * sc.render.fps / sc.render.fps_base)
        if fr <= sc.frame_end:
            sc.frame_set(fr)                       # 讓場景裡的角色跟著時間動
            cam.rotation_quaternion = rz @ q       # frame_set 會套用舊動畫，重新設定
            cam.location = state["loc0"] + rz @ (Vector(d.get("pos", (0, 0, 0))) - state["pos0"])
            cam.keyframe_insert("rotation_quaternion", frame=fr)
            cam.keyframe_insert("location", frame=fr)
            cam.data.keyframe_insert("lens", frame=fr)
    return 1 / 30


def stop():
    state["run"] = False


bpy.app.driver_namespace["phonecam_stop"] = stop
bpy.app.timers.register(poll, first_interval=0.1)
print("手機攝影機跟隨中：", URL)
