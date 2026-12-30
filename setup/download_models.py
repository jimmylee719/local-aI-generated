#!/usr/bin/env python3
"""自動下載本工具包用到的所有模型（依 setup/models.json），支援續傳、檔案大小與 SHA-256 驗證。
只用 Python 標準函式庫＋系統的 curl，可直接用 macOS 的 python3 執行。

用法（在專案根目錄）：
  python3 -I setup/download_models.py --list                 # 只列出要下載的檔案、大小、授權（不下載）
  python3 -I setup/download_models.py                        # 下載全部（約 55GB）
  python3 -I setup/download_models.py --only image music     # 只下載某幾組：image image-control music video video-control sfx voice voice-zh voice-vox ears listen 3d
  python3 -I setup/download_models.py --verify               # 只檢查已下載的檔案是否完整

已存在且大小、雜湊正確的檔案會跳過；中斷後重跑會從斷點續傳。
FastWan 下載的是 stable-diffusion.cpp 格式，會自動用 scripts/fix_sdcpp_gguf.py 轉成 ComfyUI 格式，轉完驗證雜湊後刪除原始檔。
voice 組（Kokoro-82M，約 0.35GB）由 tts-env 第一次執行時從 Hugging Face 取得，這裡會預先觸發一次。
listen 組（earshot 的聆聽模型 CLAP Apache-2.0＋AST BSD-3-Clause，約 1.1GB）用 `earshot doctor --fetch` 下載到 ~/.cache/earshot。
"""
import argparse, hashlib, json, os, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STUDIO = os.environ.get("AI_STUDIO", ROOT)
man = json.load(open(os.path.join(ROOT, "setup", "models.json")))

ap = argparse.ArgumentParser()
ap.add_argument("--list", action="store_true")
ap.add_argument("--verify", action="store_true")
ap.add_argument("--only", nargs="*")
ap.add_argument("--no-hash", action="store_true", help="只比對大小，不算 SHA-256（較快）")
a = ap.parse_args()
groups = set(a.only) if a.only else None
files = [m for m in man["files"] if not groups or m["group"] in groups]


def gb(n):
    return f"{n / 1e9:.2f} GB" if n > 5e7 else f"{n / 1e6:.1f} MB"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ok(path, size, sha):
    if not os.path.isfile(path) or os.path.getsize(path) != size:
        return False
    return a.no_hash or not sha or sha256(path) == sha


if a.list:
    tot = 0
    print(f"{'組別':<14}{'大小':>10}  授權 / 檔案")
    for m in files:
        final = m.get("convert", {}).get("result_size", m["size"])
        tot += m["size"]
        print(f"{m['group']:<14}{gb(m['size']):>10}  {m['license']}  {m['dest']}")
    if not groups or "voice" in groups:
        print(f"{'voice':<14}{'0.35 GB':>10}  Apache-2.0  hexgrad/Kokoro-82M（Hugging Face 快取）")
    if not groups or "listen" in groups:
        print(f"{'listen':<14}{'0.78 GB':>10}  Apache-2.0  laion/larger_clap_general（earshot 聆聽，~/.cache/earshot）")
        print(f"{'listen':<14}{'0.35 GB':>10}  BSD-3-Clause  MIT/ast-finetuned-audioset-10-10-0.4593")
    print(f"合計約 {tot / 1e9:.1f} GB（另需約 4GB 暫存空間給 FastWan 轉檔）")
    sys.exit(0)

bad = []
for i, m in enumerate(files, 1):
    dest = os.path.join(STUDIO, m["dest"])
    conv = m.get("convert")
    want_size = conv["result_size"] if conv else m["size"]
    want_sha = conv["result_sha256"] if conv else m["sha256"]
    tag = f"[{i}/{len(files)}] {m['dest']}"
    if ok(dest, want_size, want_sha):
        print(tag, "已存在，驗證通過"); continue
    if a.verify:
        print(tag, "缺少或不完整"); bad.append(m["dest"]); continue
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    dl = dest + ".src.gguf" if conv else dest
    if not ok(dl, m["size"], m["sha256"]):
        print(tag, f"下載 {gb(m['size'])} ← {m['source']}", flush=True)
        r = subprocess.run(["curl", "-L", "--fail", "--retry", "5", "--retry-delay", "5", "-C", "-", "-o", dl, m["url"]])
        if r.returncode not in (0, 33):  # 33 = 伺服器不支援續傳，重新下載
            print(tag, "下載失敗，重跑本程式即可續傳"); bad.append(m["dest"]); continue
        if not ok(dl, m["size"], m["sha256"]):
            print(tag, "大小或雜湊不符，已刪除，請重跑"); os.remove(dl); bad.append(m["dest"]); continue
    if conv:
        py = os.path.join(STUDIO, "comfyui", ".venv", "bin", "python")
        print(tag, "轉換成 ComfyUI 格式…", flush=True)
        subprocess.run([py, "-I", os.path.join(ROOT, conv["script"]), dl, dest], check=True)
        if not ok(dest, want_size, want_sha):
            print(tag, "轉換結果雜湊不符"); bad.append(m["dest"]); continue
        os.remove(dl)
    print(tag, "完成", flush=True)

if (not groups or "voice" in groups) and not a.verify:
    py = os.path.join(STUDIO, "tts-env", "bin", "python")
    if os.path.isfile(py):
        print("[voice] 預先下載 Kokoro-82M 與男聲 am_michael、女聲 af_heart…", flush=True)
        env = dict(os.environ, PHONEMIZER_ESPEAK_LIBRARY="/opt/homebrew/lib/libespeak-ng.dylib")
        code = ("from kokoro import KPipeline\np=KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M')\n"
                "[list(p('Hello.', voice=v)) for v in ('am_michael','af_heart')]\nprint('voice ok')")
        subprocess.run([py, "-I", "-c", code], env=env)
    else:
        print("[voice] 找不到 tts-env，先執行 setup/install.sh")

if (not groups or "listen" in groups) and not a.verify:
    import shutil
    es = shutil.which("earshot") or os.path.expanduser("~/.local/bin/earshot")
    if os.path.exists(es):
        print("[listen] 下載 earshot 聆聽模型（約 1.1GB）…", flush=True)
        if subprocess.run([es, "doctor", "--fetch"]).returncode != 0:
            bad.append("listen")
    else:
        print("[listen] 找不到 earshot，先執行 setup/install.sh")

print("全部完成" if not bad else f"有 {len(bad)} 個檔案沒完成：{bad}")
sys.exit(1 if bad else 0)
