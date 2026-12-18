"""在「開著的 Blender」裡跑（Scripting 分頁 → 開啟此檔 → 執行，或 Blender MCP 執行同樣內容）：
場景相機即時跟著手機轉、走、變焦（phonecam/server.py 要先開著）。
手機按「● 錄」時，時間軸會從開頭往前跑、每格打關鍵格——就像 Dan Kieft 用 iPhone 在 Blender 裡「演」一次鏡頭；
再按停止，時間軸停住，相機動畫留在場景裡，直接渲染即可。重跑一次就覆蓋那段關鍵格。

停止跟隨：在 Python Console 執行  bpy.app.driver_namespace["phonecam_stop"]()
"""
import bpy, gpu, json, math, os, ssl, tempfile, time, urllib.request
import numpy as np
from mathutils import Quaternion, Vector

URL = "https://127.0.0.1:8797/latest"
FRAME_URL = URL.replace("/latest", "/frame")
PREVIEW_W, PREVIEW_FPS = 640, 10   # 傳回手機的畫面寬度與每秒張數
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE  # 自己這台的自簽憑證
state = {"last_frame": 0, "align": None, "cam0": None, "loc0": None, "reset": None, "rec": False, "t0": 0, "f0": 1, "run": True}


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
    if time.time() - state["last_frame"] > 1 / PREVIEW_FPS:
        state["last_frame"] = time.time()
        try:
            send_frame(sc, cam)
        except Exception as ex:
            if not state.get("frame_err"):
                print("傳畫面失敗：", ex); state["frame_err"] = True
    return 1 / 30


def send_frame(sc, cam):
    """用視窗的 OpenGL 畫一張鏡頭視角（Material Preview 那種，很快），存成 JPEG 送給 server。"""
    area = next((a for w in bpy.context.window_manager.windows for a in w.screen.areas if a.type == "VIEW_3D"), None)
    if area is None:
        return
    region = next(r for r in area.regions if r.type == "WINDOW")
    w = PREVIEW_W; h = int(w * sc.render.resolution_y / sc.render.resolution_x) // 2 * 2
    dg = bpy.context.evaluated_depsgraph_get()
    off = state.get("off")
    if off is None or off.width != w or off.height != h:
        off = state["off"] = gpu.types.GPUOffScreen(w, h)
    view = cam.matrix_world.inverted()
    proj = cam.calc_matrix_camera(dg, x=w, y=h)
    sp = area.spaces.active
    ov = sp.overlay.show_overlays
    sp.overlay.show_overlays = False                 # 不要燈光圖示、輔助線
    try:
        off.draw_view3d(sc, bpy.context.view_layer, sp, region, view, proj, do_color_management=True)
    finally:
        sp.overlay.show_overlays = ov
    with off.bind():
        buf = gpu.state.active_framebuffer_get().read_color(0, 0, w, h, 4, 0, "FLOAT")
    px = np.asarray(buf, dtype=np.float32).reshape(h, w, 4).copy()
    px[..., 3] = 1.0
    img = state.get("img")
    if img is None or tuple(img.size) != (w, h):
        img = state["img"] = bpy.data.images.new("phonecam_preview", w, h)
    img.pixels.foreach_set(px.ravel())
    path = os.path.join(tempfile.gettempdir(), "phonecam_preview.jpg")
    img.filepath_raw = path; img.file_format = "JPEG"
    sc.render.image_settings.quality = 70
    img.save()
    req = urllib.request.Request(FRAME_URL, open(path, "rb").read(), {"Content-Type": "image/jpeg"})
    urllib.request.urlopen(req, timeout=0.3, context=CTX)


def stop():
    state["run"] = False


bpy.app.driver_namespace["phonecam_stop"] = stop
bpy.app.timers.register(poll, first_interval=0.1)
print("手機攝影機跟隨中：", URL)
