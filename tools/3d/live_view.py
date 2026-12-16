"""在 Blender 腳本裡把每一步的畫面送到「AI 工作室」控制台的「即時監看」。

用法（在 Blender -b -P 的腳本裡）：
    import sys, os; sys.path.insert(0, os.path.expanduser("~/ai-studio/tools/3d"))
    from live_view import Live
    lv = Live("真實家貓 第 3 輪", prompt="這一輪要做什麼、用了哪些參數（控制台錄影模式會顯示）")
    lv.snap("載入底模")            # 用 Workbench 快速拍一張（約 1 秒），控制台馬上看得到
    ...
    lv.turntable(36)               # 拍一圈 36 張，控制台可以用滑鼠拖著轉
    lv.done("完成")

控制台會把每一次 Live 自動錄下來（錄影模式可 1／2／4 倍速回放、按存檔才存成 MP4），prompt 會一起顯示。
快照存在 AI素材/3d/_live/<時間_標題>/（不進成品庫，不會刪），狀態寫 ~/ai-studio/logs/live/blender.json。
只用 Blender 內建功能，不連網路。
"""
import bpy, json, math, os, re, time
from datetime import datetime
from mathutils import Vector

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))


def _output():
    try:
        out = json.load(open(os.path.join(STUDIO, "settings.json"))).get("output")
    except Exception:
        out = None
    return os.environ.get("AI_OUTPUT") or out or os.path.expanduser("~/Desktop/AI素材")


class Live:
    def __init__(self, title, res=(960, 600), prompt=""):
        self.title, self.res, self.n, self.history = title, res, 0, []
        self.prompt, self.t0 = prompt, time.time()
        slug = re.sub(r"[^\w\-]+", "_", title)[:40]
        self.dir = os.path.join(_output(), "3d", "_live", f"{datetime.now():%Y%m%d_%H%M%S}_{slug}")
        os.makedirs(self.dir, exist_ok=True)
        self.status = os.path.join(STUDIO, "logs", "live", "blender.json")
        os.makedirs(os.path.dirname(self.status), exist_ok=True)
        self._write(state="running", msg="開始", image=None, frames=[])

    def _write(self, **kw):
        st = {"title": self.title, "step": self.n, "t": time.time(), "t0": self.t0, "prompt": self.prompt,
              "dir": self.dir, "history": self.history[-40:]}
        st.update(kw)
        tmp = self.status + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(tmp, self.status)

    def _objects(self):
        return [o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get()
                and not any(c.name == "glTF_not_exported" for c in o.users_collection) and o.name != "live_floor"]

    def _frame(self, objs):
        pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
        if not pts:
            return Vector((0, 0, 0)), 1.0
        lo = Vector([min(p[i] for p in pts) for i in range(3)])
        hi = Vector([max(p[i] for p in pts) for i in range(3)])
        return (lo + hi) / 2, max((hi - lo).length, 1e-3)

    def _render(self, path, direction, objs=None):
        sc = bpy.context.scene
        objs = objs or self._objects()
        center, size = self._frame(objs)
        old = (sc.render.engine, sc.camera, sc.render.filepath, sc.render.resolution_x, sc.render.resolution_y,
               sc.render.film_transparent)
        cam = bpy.data.objects.get("live_cam") or bpy.data.objects.new("live_cam", bpy.data.cameras.new("live_cam"))
        if cam.name not in sc.collection.objects:
            sc.collection.objects.link(cam)
        cam.data.lens = 50
        cam.location = center + direction.normalized() * size * 1.55
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        try:
            sc.render.engine = "BLENDER_WORKBENCH"
        except TypeError:
            pass
        sh = sc.display.shading
        sh.light, sh.color_type, sh.show_cavity, sh.show_shadows = "STUDIO", "TEXTURE", True, True
        sc.camera, sc.render.filepath = cam, path
        sc.render.resolution_x, sc.render.resolution_y = self.res
        sc.render.film_transparent = False
        im = sc.render.image_settings
        fmt = (getattr(im, "media_type", None), im.file_format)
        if hasattr(im, "media_type"):
            im.media_type = "IMAGE"          # 5.0+：要先設 media_type 才能設 file_format
        im.file_format = "PNG"
        bpy.ops.render.render(write_still=True)
        try:
            if fmt[0]:
                im.media_type = fmt[0]
            im.file_format = fmt[1]
        except TypeError:
            pass
        (sc.render.engine, sc.camera, sc.render.filepath, sc.render.resolution_x, sc.render.resolution_y,
         sc.render.film_transparent) = old
        return path

    def snap(self, msg, direction=(0.8, -0.75, 0.35), objs=None):
        """拍一張目前的樣子並更新控制台。direction 是相機從物體中心看過去的方向。"""
        self.n += 1
        p = self._render(os.path.join(self.dir, f"step_{self.n:03d}.png"), Vector(direction), objs)
        self.history.append({"image": p, "msg": msg, "step": self.n, "t": time.time()})
        self._write(state="running", msg=msg, image=p, frames=[])
        return p

    def turntable(self, n=36, msg="轉一圈（可拖著轉）", height=0.3, objs=None):
        frames = []
        d = os.path.join(self.dir, f"turn_{self.n:03d}")
        os.makedirs(d, exist_ok=True)
        for i in range(n):
            a = 2 * math.pi * i / n - math.pi / 2
            frames.append(self._render(os.path.join(d, f"{i:03d}.png"), Vector((math.cos(a), math.sin(a), height)), objs))
            self._write(state="running", msg=f"{msg}：{i + 1}/{n}", image=frames[-1], frames=[])
        self._write(state="running", msg=msg, image=frames[0], frames=frames)
        return frames

    def done(self, msg="完成", frames=None):
        st = json.load(open(self.status)) if os.path.exists(self.status) else {}
        self._write(state="done", msg=msg, image=st.get("image"), frames=frames or st.get("frames") or [])
