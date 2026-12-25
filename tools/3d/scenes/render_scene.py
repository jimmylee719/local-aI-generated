#!/usr/bin/env python3
"""渲染一個程式建模的 Blender 場景（scenes.json 裡登記的片型），輸出一支無聲的 MP4。

用法（系統 python3 就能跑）：
  python3 -I ~/ai-studio/tools/3d/scenes/render_scene.py list                 # 列出場景（JSON）
  python3 -I ~/ai-studio/tools/3d/scenes/render_scene.py render <場景> <輸出資料夾> [--preview 幀,幀] [--params-json '{"masses":[5,10,20]}'] [--sim-only] [--allow-flicker]
  python3 -I ~/ai-studio/tools/3d/scenes/render_scene.py info <場景> [--params-json …]   # 單一場景＋這組參數的指紋（JSON）

- 先渲 PNG 序列（中途當掉重跑會接著做），全部格數到齊才用 ffmpeg 合成 <輸出資料夾>/render.mp4（crf 14），
  合成成功後刪掉 PNG（一支 1080×1920 約 3GB）。--preview 只渲那幾格 PNG，不合成。
- 不開 Blender 視窗；`--factory-startup` 不讀使用者設定。Blender 不在預設位置時設環境變數 BLENDER_APP。
- params 有 out_fps（例如 60）時輸出那個格率，總秒數不變；場景腳本用 _smooth.py 在 24 格之間補中間狀態。
- 完成時寫 <輸出資料夾>/done.json（場景、參數、腳本指紋、格數、秒數），同一份設定再跑會直接跳過。
- --params-json（2026-12-20，給 shorts-pilot 的「變化版」）：JSON 字串或 .json 檔，蓋過 scenes.json 的 params 同名鍵
  （例如破壞球換 masses、layers、ball_r、fric）。指紋含合併後的參數，所以每組參數各自快取；沒給就和以前完全一樣。
- 正式渲染前自動跑共面閃爍檢查（zfight_check.py，2026-12-22）：有閃爍就停下、不渲，把哪幾格寫出來；同一個指紋只查一次（zfight_ok.json）。
  看過確定不是閃爍才加 --allow-flicker。檢查本身沒跑成只提醒、照樣渲。
- --sim-only：腳本支援 sim_only 時只跑模擬、不渲染，把 stats.json 複製到輸出資料夾（給變化版先量結果再寫旁白）。
"""
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = os.environ.get("BLENDER", os.path.join(os.path.dirname(HERE), "blender"))   # 排隊用的替身：全機一次只跑一個 Blender


def scenes():
    with open(os.path.join(HERE, "scenes.json"), encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def latest(pattern):
    """路徑有 * 時挑版本號最大的檔（v10 > v9）。"""
    files = glob.glob(os.path.expanduser(pattern))
    if not files:
        return os.path.expanduser(pattern)
    return max(files, key=lambda f: ([int(x) for x in re.findall(r"\d+", os.path.basename(f))], os.path.getmtime(f)))


def load_override(arg):
    """--params-json 的值：JSON 字串或 .json 檔路徑。"""
    if not arg:
        return {}
    if os.path.exists(os.path.expanduser(arg)):
        with open(os.path.expanduser(arg), encoding="utf-8") as f:
            o = json.load(f)
    else:
        o = json.loads(arg)
    if not isinstance(o, dict):
        raise SystemExit("--params-json 要是 JSON 物件")
    return o


def params(sc, override=None):
    p = dict(sc["params"])
    p.update(override or {})
    for k in sc.get("needs", []):
        p[k] = latest(p[k])
        if not os.path.exists(p[k]):
            raise SystemExit(f"找不到 {k}：{p[k]}")
    return p


def fingerprint(sid, override=None):
    """腳本內容＋參數（含模型檔的修改時間、--params-json 蓋過的參數）：任何一樣改了就要重渲。"""
    sc = scenes()[sid]
    h = hashlib.sha256()
    with open(os.path.join(HERE, sc["script"]), "rb") as f:
        src = f.read()
    h.update(src)
    if b"_smooth" in src:       # 用到 60 格補格工具的腳本：工具改了也要重渲
        with open(os.path.join(HERE, "_smooth.py"), "rb") as f:
            h.update(f.read())
    p = params(sc, override)
    h.update(json.dumps(p, sort_keys=True).encode())
    for k in sc.get("needs", []):
        h.update(str(os.path.getmtime(p[k])).encode())
    return h.hexdigest()[:16]


def flicker_gate(sid, out, fp, override):
    """正式渲染前查共面閃爍：飛機片渲完、上了片才被使用者看到跑道在閃（2026-12-19），所以改在渲染前擋。"""
    ok = os.path.join(out, "zfight_ok.json")
    if os.path.exists(ok):
        with open(ok, encoding="utf-8") as f:
            if json.load(f).get("fingerprint") == fp:
                return
    cmd = [sys.executable, "-I", os.path.join(HERE, "zfight_check.py"), sid, "--out", os.path.join(out, "zfight")]
    if override:
        cmd += ["--params-json", json.dumps(override)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode == 0:
        with open(ok, "w", encoding="utf-8") as f:
            json.dump({"fingerprint": fp, "worst": json.loads(r.stdout)["worst"]}, f)
        shutil.rmtree(os.path.join(out, "zfight"), ignore_errors=True)
        print("共面閃爍檢查：通過", flush=True)
    elif r.returncode == 2:
        d = json.loads(r.stdout)
        raise SystemExit(f"共面閃爍：第 {[b['frame'] for b in d['bad_frames']]} 格有面在搶位置（最多 {d['worst']['pct']}% 畫面），"
                         f"紅色標記圖在 {d['out']}。薄層抬離至少 2 cm、clip_start 跟著鏡頭距離放大，修好再渲。")
    else:
        print(f"共面閃爍檢查沒跑成，照樣渲：{(r.stdout + r.stderr).strip()[-200:]}", flush=True)


def render(sid, out, preview=None, override=None, sim_only=False, allow_flicker=False):
    sc = scenes()[sid]
    os.makedirs(out, exist_ok=True)
    fp = fingerprint(sid, override)
    done = os.path.join(out, "done.json")
    if not preview and not sim_only and os.path.exists(done):
        with open(done, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("fingerprint") == fp and os.path.exists(os.path.join(out, "render.mp4")):
            print("已經渲染過，跳過", flush=True)
            return d
    frames_dir = os.path.join(out, "frames")
    if not preview and not sim_only and not allow_flicker:
        flicker_gate(sid, out, fp, override)
    p = params(sc, override)
    if sim_only:
        p.pop("anim", None)
        p["sim_only"] = True
    if preview:
        p.pop("anim", None)
        with open(os.path.join(HERE, sc["script"]), encoding="utf-8") as f:
            reads_pf = "preview_frames" in f.read()
        if sc["kind"] == "build" or reads_pf:
            p["preview_frames"] = preview    # world_cat_street：frames 是整段範圍，預覽格另外給
        else:
            p["frames"] = preview            # world_turntable：只渲這幾格
    pj = os.path.join(out, "params.json")
    with open(pj, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=1)
    t = time.time()
    print(f"渲染 {sc['title']}（{sc['frames']} 格，約 {sc.get('est_min', '?')} 分鐘）", flush=True)
    with open(os.path.join(out, "blender.log"), "a", encoding="utf-8") as logf:
        r = subprocess.run([BLENDER, "-b", "--factory-startup", "-noaudio", "-P", os.path.join(HERE, sc["script"]),
                            "--", pj, frames_dir], stdout=logf, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise SystemExit(f"Blender 結束代碼 {r.returncode}，看 {out}/blender.log")
    if sim_only:
        st = os.path.join(frames_dir, "stats.json")
        if not os.path.exists(st):
            raise SystemExit(f"這個場景腳本不支援 sim_only（沒有寫出 stats.json），看 {out}/blender.log")
        shutil.copy(st, os.path.join(out, "stats.json"))
        print("模擬結果在", os.path.join(out, "stats.json"))
        return {"scene": sid, "fingerprint": fp, "params": p, "stats": os.path.join(out, "stats.json")}
    if preview:
        print("預覽在", frames_dir)
        return None
    fps = p.get("out_fps", sc["fps"])          # params.out_fps：腳本照 sc["fps"] 寫時間軸，輸出更多格（_smooth.py）
    n_out = int(round(sc["frames"] * fps / sc["fps"]))
    got = sorted(glob.glob(os.path.join(frames_dir, "f[0-9][0-9][0-9][0-9].png")))
    if len(got) < n_out:
        raise SystemExit(f"只渲出 {len(got)}/{n_out} 格，看 {out}/blender.log")
    mp4 = os.path.join(out, "render.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-start_number", "1",
                    "-i", os.path.join(frames_dir, "f%04d.png"), "-c:v", "libx264", "-crf", "14", "-preset", "medium",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4], check=True)
    for extra in ("stats.json",):  # 場景腳本另外寫的資料（例如逐層搭建的時間軸）留下來
        if os.path.exists(os.path.join(frames_dir, extra)):
            shutil.copy(os.path.join(frames_dir, extra), os.path.join(out, extra))
    shutil.rmtree(frames_dir)
    d = {"scene": sid, "fingerprint": fp, "frames": n_out, "fps": fps,
         "seconds": round(sc["frames"] / sc["fps"], 3), "params": p, "minutes": round((time.time() - t) / 60, 1)}
    with open(done, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print(f"完成：{mp4}（{d['minutes']} 分鐘）", flush=True)
    return d


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "list":
        print(json.dumps({k: {**v, "fingerprint": fingerprint(k)} for k, v in scenes().items()}, ensure_ascii=False, indent=1))
    elif a[0] == "info" and len(a) >= 2:
        ov = load_override(a[a.index("--params-json") + 1]) if "--params-json" in a else {}
        sc = scenes()[a[1]]
        print(json.dumps({**sc, "params": params(sc, ov), "fingerprint": fingerprint(a[1], ov)}, ensure_ascii=False, indent=1))
    elif a[0] == "render" and len(a) >= 3:
        pv = None
        if "--preview" in a:
            pv = [int(x) for x in a[a.index("--preview") + 1].split(",")]
        ov = load_override(a[a.index("--params-json") + 1]) if "--params-json" in a else {}
        render(a[1], os.path.abspath(os.path.expanduser(a[2])), pv, ov, sim_only="--sim-only" in a,
               allow_flicker="--allow-flicker" in a)
    else:
        raise SystemExit(__doc__)
