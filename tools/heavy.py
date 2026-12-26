#!/usr/bin/env python3
"""全機共用的隊伍：吃記憶體的程式（背景 Blender、Godot 錄影、大模型）一次只跑一個。

2026-12-25：兩個背景 Blender 同時算圖，各吃約 8GB，16GB 的 Mac 一天當機兩次。所以不管哪個專案、哪個排程，都先在這裡排隊。

用法：
  python3 -I ~/ai-studio/tools/heavy.py <程式> [參數…]    # 輪到了才啟動，程式結束自動讓位
  ~/ai-studio/tools/3d/blender -b …                       # Blender 用這個（用法和原本的 Blender 一樣）
  python3 -I ~/ai-studio/tools/heavy.py --status          # 現在是誰在用
  heavy.py --comfy <程式>：輪到後先確認 ComfyUI 開著（沒開就開）；heavy.py --free <程式>：輪到後先請 ComfyUI 放掉模型
  scripts/ 的生成腳本會自己排隊，直接執行就好（控制台、遠端、別的專案都一樣）。

- 和 shorts-pilot 的生成鎖是同一把（~/ai-studio/logs/studio.lock），每晚做片時別人的 Blender 會等，反過來也一樣。
- 已經拿著鎖的流程會設 STUDIO_LOCK_HELD=1，底下啟動的程式直接跑，不會自己等自己。
- 鎖跟著程式走：程式結束、當掉、被停掉都會自動放開，不會卡住。
- 輪到時可用記憶體不到 30% 會再等最多 10 分鐘。最多排 6 小時（HEAVY_WAIT 秒數可改），逾時結束代碼 75，不會硬跑。
"""
import fcntl
import os
import subprocess
import sys
import time
import urllib.request

LOCK = os.environ.get("STUDIO_LOCK", os.path.expanduser("~/ai-studio/logs/studio.lock"))
NEXT = LOCK + ".next"          # shorts-pilot 每晚做片在排隊時會一直更新這個檔：讓它先
MIN_FREE = os.environ.get("HEAVY_MIN_FREE")
STUDIO = os.environ.get("AI_STUDIO", os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
COMFY = "http://127.0.0.1:8188"


def say(m):
    print(f"[排隊] {m}", file=sys.stderr, flush=True)


def free_percent():
    try:
        return int(subprocess.run(["/usr/sbin/sysctl", "-n", "kern.memorystatus_level"], capture_output=True, text=True, timeout=5).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 100


def owner():
    try:
        with open(LOCK, encoding="utf-8") as f:
            return f.read().strip()[:200] or "別的工作"
    except OSError:
        return "別的工作"


def engine_first():
    try:
        return time.time() - os.path.getmtime(NEXT) < 40
    except OSError:
        return False


def comfy(path="/", data=None):
    try:
        req = urllib.request.Request(COMFY + path, data, {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()
        return True
    except OSError:
        return False


def comfy_start():
    """輪到了才開 ComfyUI：排隊前就開的話，前一個工作結束時可能把它關掉。"""
    if comfy():
        return True
    print("ComfyUI 沒開，正在啟動（約 20–60 秒）…", file=sys.stderr, flush=True)
    studio = os.path.expanduser("~/ai-studio") if not os.path.isdir(os.path.join(STUDIO, "comfyui")) else STUDIO
    os.makedirs(os.path.join(studio, "logs"), exist_ok=True)
    with open(os.path.join(studio, "logs", "comfyui.log"), "a") as log:
        subprocess.Popen([os.path.join(studio, "scripts", "start-comfyui.sh"), "--disable-auto-launch"],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(120):
        if comfy():
            return True
        time.sleep(1)
    return False


def acquire(what, max_wait, poll=3.0, mode=None):
    """拿到鎖回傳檔案代號（要留著不關）；逾時回傳 None。"""
    os.makedirs(os.path.dirname(LOCK), exist_ok=True)
    fd = os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o644)
    t0, told = time.time(), None
    while True:
        why = "每晚做片在排隊，讓它先" if engine_first() else None
        if not why:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                why = f"正在用的是：{owner()}"
        if why != told:
            say(f"{why}；等它結束再開始（最多等 {max_wait / 60:.0f} 分鐘）")
            told = why
        if time.time() - t0 >= max_wait:
            os.close(fd)
            return None
        time.sleep(poll)
    # 一拿到鎖就寫上名字（等記憶體時別人才看得到是誰在用）
    os.ftruncate(fd, 0)
    os.pwrite(fd, f"{what}（{os.getcwd()}，{time.strftime('%H:%M')} 開始，pid {os.getpid()}）".encode(), 0)
    mark = os.environ.get("HEAVY_MARK")     # 遠端用：記下真正開始的時間，才不會把排隊時別人做的成品也抓走
    if mark and not os.path.exists(mark):
        open(mark, "w").close()
    if mode == "--free":
        comfy("/free", b'{"unload_models": true, "free_memory": true}')
    need = int(MIN_FREE or (15 if mode == "--comfy" else 30))   # ComfyUI 會留著上一個模型，門檻不能太高
    t1 = time.time()
    while free_percent() < need and time.time() - t1 < 600:
        say(f"可用記憶體只剩 {free_percent()}%，等別的程式放開（最多 10 分鐘）")
        told = True
        time.sleep(30)
    if told:
        say(f"輪到了（等了 {(time.time() - t0) / 60:.0f} 分鐘）")
    return fd


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--status":
        fd = os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            print(f"沒有人在用；可用記憶體 {free_percent()}%")
        except BlockingIOError:
            print(f"使用中：{owner()}；可用記憶體 {free_percent()}%")
        return 0
    mode = argv.pop(0) if argv[0] in ("--comfy", "--free") else None
    if not argv:
        print(__doc__)
        return 2
    if os.environ.get("STUDIO_LOCK_HELD") != "1":
        tail = next((os.path.basename(a) for a in argv if a.endswith((".py", ".blend", ".gd"))), "")
        fd = acquire(f"{os.path.basename(argv[0])} {tail}".strip(), float(os.environ.get("HEAVY_WAIT", 6 * 3600)), mode=mode)
        if fd is None:
            say("還沒輪到，這次先不跑（結束代碼 75）。先做不用算圖的事，晚點再試")
            return 75
        os.set_inheritable(fd, True)       # 換成那個程式之後鎖還在，它結束時系統自動放開
        os.environ["STUDIO_LOCK_HELD"] = "1"
    if mode == "--comfy" and not comfy_start():
        print("ComfyUI 啟動失敗，看 ~/ai-studio/logs/comfyui.log", file=sys.stderr)
        return 3
    try:
        os.execvp(argv[0], argv)
    except OSError as e:
        say(f"啟動不了 {argv[0]}：{e}")
        return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
