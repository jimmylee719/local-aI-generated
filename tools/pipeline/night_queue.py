#!/usr/bin/env python3
"""夜間佇列：把圖、音樂、音效、影片、配音等工作排成一條，依序跑完（16GB 同時只跑一條管線）。

用法：
  python3 -I ~/ai-studio/tools/pipeline/night_queue.py queue.json            # 依序執行
  python3 -I ~/ai-studio/tools/pipeline/night_queue.py queue.json --dry-run  # 只列出會跑什麼
  python3 -I ~/ai-studio/tools/pipeline/night_queue.py --preflight            # 只做開跑前的記憶體檢查

queue.json：
  {"name": "1216_夜間", "jobs": [
    {"kind": "image",   "file": "jobs_cover.json"},
    {"kind": "music_best", "file": "music.json", "args": ["--takes", "2"]},
    {"kind": "sfx",     "file": "sfx.json"},
    {"kind": "voice_zh","file": "voice.json"},
    {"kind": "video",   "file": "video.json", "timeout_min": 120},
    {"kind": "chain",   "file": "chain.json", "timeout_min": 240},
    {"kind": "cmd",     "argv": ["zsh", "~/ai-studio/tools/subtitles/auto_subs.sh", "in.mp4", "out.mp4", "zh"]}
  ]}
相對路徑以 queue.json 所在資料夾為準。kind：image、inpaint、img2img、music、music_best、sfx、video、chain、
voice_zh、voice_vox、cmd（任意指令，argv 清單）。

做的事：
- 開跑前檢查記憶體（可用比例、swap、Ollama 是否載入模型、最吃記憶體的程式），只提醒、不關任何程式。
- ComfyUI 的工作前確認 ComfyUI 有開（沒開就用 scripts/start-comfyui.sh 開，結束時只關自己開的那個）。
- 非 ComfyUI 的工作前先送 /free，讓 ComfyUI 釋放模型。
- 每項有逾時（預設 90 分鐘，可寫 timeout_min），逾時或失敗就記下來、接著跑下一項。
- 用 caffeinate 讓 Mac 在佇列跑完前不睡眠（佇列結束自動解除，不改系統設定）。
- log 與報告在 ~/ai-studio/logs/queue_<名稱>_<時間>/，報告 report.md。
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import datetime

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
COMFY = "http://127.0.0.1:8188"
PY_COMFY = os.path.join(STUDIO, "comfyui/.venv/bin/python")
PY_SFX = os.path.join(STUDIO, "sfx-env/bin/python")
PY_TTSZH = os.path.join(STUDIO, "tts-zh-env/bin/python")
PY_VOX = os.path.join(STUDIO, "voxcpm-env/bin/python")
S = os.path.join(STUDIO, "scripts")

KINDS = {  # kind: (直譯器, 腳本, 需要 ComfyUI)
    "image": ("python3", os.path.join(S, "gen-batch.py"), True),
    "inpaint": ("python3", os.path.join(S, "gen-inpaint.py"), True),
    "img2img": ("python3", os.path.join(S, "img2img.py"), True),
    "music": ("python3", os.path.join(S, "gen-music.py"), True),
    "music_best": ("python3", os.path.join(S, "gen-music-best.py"), True),
    "video": (PY_COMFY, os.path.join(S, "gen-wan-i2v.py"), True),
    "chain": (PY_COMFY, os.path.join(STUDIO, "tools/video/chain_i2v.py"), True),
    "sfx": (PY_SFX, os.path.join(S, "gen-sfx.py"), False),
    "voice_zh": (PY_TTSZH, os.path.join(S, "gen-voice-zh.py"), False),
    "voice_vox": (PY_VOX, os.path.join(S, "gen-voice-vox.py"), False),
}


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return ""


def comfy_up():
    try:
        return urllib.request.urlopen(COMFY + "/", timeout=3).status == 200
    except Exception:
        return False


def comfy_free():
    if not comfy_up():
        return
    req = urllib.request.Request(COMFY + "/free", json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                 {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except Exception:
        pass


def preflight():
    """回傳 (文字報告, 警告清單)。只讀資訊，不關任何程式。"""
    lines, warns = [], []
    mp = sh(["memory_pressure", "-Q"])
    free_pct = None
    for ln in mp.splitlines():
        if "free percentage" in ln:
            free_pct = int(ln.rsplit(":", 1)[1].strip().rstrip("%"))
    swap = sh(["sysctl", "-n", "vm.swapusage"]).strip()
    lines.append(f"- 可用記憶體比例：{free_pct if free_pct is not None else '?'}%")
    lines.append(f"- swap：{swap}")
    if free_pct is not None and free_pct < 35:
        warns.append(f"可用記憶體只剩 {free_pct}%：建議先關掉瀏覽器分頁或其他大型程式")
    if sh(["pgrep", "-f", "ollama/llama-server"]).strip():
        warns.append("Ollama 有模型載入中（約 6GB）：請用 `ollama ps` 查名稱、`ollama stop <名稱>` 卸載")
    top = sh(["ps", "-axo", "rss=,comm="]).splitlines()
    procs = sorted(((int(a.split(None, 1)[0]), a.split(None, 1)[1]) for a in top if a.strip() and a.split(None, 1)[0].isdigit()),
                   reverse=True)[:6]
    lines.append("- 最吃記憶體的程式：" + "、".join(f"{os.path.basename(c)} {r / 1048576:.1f}GB" for r, c in procs))
    return "\n".join(lines), warns


def build_cmd(job, base):
    def p(x):
        x = os.path.expanduser(x)
        return x if os.path.isabs(x) else os.path.join(base, x)
    kind = job["kind"]
    if kind == "cmd":
        return [os.path.expanduser(a) for a in job["argv"]], job.get("needs_comfy", False)
    if kind not in KINDS:
        raise ValueError(f"不認得的 kind：{kind}")
    py, script, needs = KINDS[kind]
    head = [py, "-I", script] if py != "python3" else ["python3", "-I", script]
    return head + [p(job["file"])] + list(job.get("args", [])), needs


def main():
    args = sys.argv[1:]
    if args == ["--preflight"]:
        rep, warns = preflight()
        print(rep)
        for w in warns:
            print("⚠️ ", w)
        return 0
    if not args:
        print(__doc__)
        return 2
    qpath = os.path.abspath(args[0])
    dry = "--dry-run" in args
    q = json.load(open(qpath, encoding="utf-8"))
    base = os.path.dirname(qpath)
    name = q.get("name", os.path.splitext(os.path.basename(qpath))[0])
    plan = []
    for i, job in enumerate(q["jobs"], 1):
        cmd, needs = build_cmd(job, base)
        plan.append((i, job, cmd, needs))
    if dry:
        for i, job, cmd, needs in plan:
            print(f"[{i}] {job['kind']:10s} {'ComfyUI' if needs else '獨立環境'}  逾時 {job.get('timeout_min', 90)} 分  {' '.join(cmd)}")
        rep, warns = preflight()
        print(rep)
        for w in warns:
            print("⚠️ ", w)
        return 0

    outdir = os.path.join(STUDIO, "logs", f"queue_{name}_{datetime.now():%Y%m%d_%H%M}")
    os.makedirs(outdir, exist_ok=True)
    awake = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())]) if shutil.which("caffeinate") else None
    pre, warns = preflight()
    report = [f"# 夜間佇列 {name}", f"開始：{datetime.now():%Y-%m-%d %H:%M}", "", "## 開跑前檢查", pre]
    report += [f"- ⚠️ {w}" for w in warns] + ["", "## 結果", "| # | 工作 | 結果 | 耗時 | log |", "|---|---|---|---|---|"]
    my_comfy, failed = None, 0
    try:
        for i, job, cmd, needs in plan:
            label = job.get("name") or os.path.basename(job.get("file", job["kind"]))
            if needs and not comfy_up():
                log = open(os.path.join(outdir, "comfyui.log"), "a")
                my_comfy = subprocess.Popen(["zsh", os.path.join(S, "start-comfyui.sh")], stdout=log, stderr=log,
                                            start_new_session=True)
                for _ in range(100):
                    if comfy_up():
                        break
                    time.sleep(3)
            if not needs:
                comfy_free()
            logf = os.path.join(outdir, f"{i:02d}_{job['kind']}.log")
            t0 = time.time()
            print(f"[{i}/{len(plan)}] {job['kind']} {label} …", flush=True)
            with open(logf, "w") as lf:
                proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=base, start_new_session=True)
                try:
                    rc = proc.wait(timeout=job.get("timeout_min", 90) * 60)
                    status = "成功" if rc == 0 else f"失敗（rc={rc}）"
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGTERM)  # 只停這一項自己開的程式
                    if needs:
                        try:
                            urllib.request.urlopen(urllib.request.Request(COMFY + "/interrupt", b"", method="POST"), timeout=5)
                        except Exception:
                            pass
                    proc.wait()
                    rc, status = -1, "逾時中止"
            dt = time.time() - t0
            failed += rc != 0
            print(f"    → {status}，{dt / 60:.1f} 分", flush=True)
            report.append(f"| {i} | {job['kind']} {label} | {status} | {dt / 60:.1f} 分 | {os.path.basename(logf)} |")
    finally:
        comfy_free()
        if my_comfy:  # 只關佇列自己開的 ComfyUI
            os.killpg(my_comfy.pid, signal.SIGTERM)
        report += ["", f"結束：{datetime.now():%Y-%m-%d %H:%M}；失敗 {failed} 項", "", "## 結束時記憶體", preflight()[0]]
        open(os.path.join(outdir, "report.md"), "w", encoding="utf-8").write("\n".join(report) + "\n")
        if awake:
            awake.terminate()
    print(f"報告：{os.path.join(outdir, 'report.md')}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
