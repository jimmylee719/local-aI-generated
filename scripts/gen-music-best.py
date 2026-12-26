#!/usr/bin/env python3
"""每首生多個版本，自動挑出最平穩的一版（不能用的版本自動多生，直到通過或到上限）。
用法：python3 -I gen-music-best.py music_jobs.json [--takes 2] [--max-takes 4] [--dip -8] [--dry-run]

工作檔和 gen-music.py 一樣，每首可多寫：
  "keep": 131        要用到的長度（秒）。建議 "seconds" 設成 keep + 15：ACE-Step 常在結尾前 5～10 秒就自己收掉。
  "takes": 2         先生幾個版本（預設 --takes）
  "max_takes": 4     都不合格時最多生到幾個版本（預設 --max-takes）
  "dip": -8          允許的最低音量（相對整首中位數 dB）；稀疏的獨奏曲可放寬到 -10

做的事（每首）：
  1. 依序生 seed、seed+1… 的版本，存到 <folder>/takes/<name>_t1、_t2…（保留全部，不刪）
  2. 每生完一版就用 tools/audio/music_qc.py 量：開頭空白、太安靜的段落（連續 1 秒以上）、提早結束
  3. 生滿 takes 個且至少一個通過就停；都不通過就繼續生到 max_takes
  4. 最好的一版複製成 <folder>/<name>.mp3（通過的優先，再比太安靜秒數、最低點、起伏）
  5. 寫報告 <folder>/_pick_report.md 與 .json（每個版本的數據、選了哪個、為什麼）
沒有任何版本通過時仍會選出「最不差」的一版，但報告會標 FAIL，交付前要告訴使用者。
數據平穩不代表好聽：挑完仍要請使用者聽。
"""
import argparse, importlib.util, json, os, shutil, sys, time

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    # 全機一次只跑一個大程式：自己去排隊（tools/heavy.py），輪到了再重新執行這支
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "tools", "heavy.py"),
                                  "--comfy", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
OUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


gm = load(os.path.join(STUDIO, "scripts", "gen-music.py"), "gen_music")
qc = load(os.path.join(STUDIO, "tools", "audio", "music_qc.py"), "music_qc")


def run_one(job, seed):
    pid = gm.post("/prompt", {"extra_data": {"studio_job": os.environ.get("STUDIO_JOB", "")}, "prompt": gm.build(job, seed)})["prompt_id"]
    t = time.time()
    while True:
        h = gm.get(f"/history/{pid}")
        if h:
            h = h[pid]; break
        if time.time() - t > 1800:
            gm.post("/interrupt", {}); raise RuntimeError("超過 30 分鐘，已中止")
        time.sleep(1)
    if h["status"]["status_str"] != "success":
        raise RuntimeError(json.dumps(h["status"].get("messages", [])[-1:], ensure_ascii=False)[:1500])
    files = [a["subfolder"] + "/" + a["filename"] for o in h["outputs"].values() for a in o.get("audio", [])]
    return os.path.join(OUT, files[0]), time.time() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jobs"); ap.add_argument("--takes", type=int, default=2); ap.add_argument("--max-takes", type=int, default=4)
    ap.add_argument("--dip", type=float, default=-8.0); ap.add_argument("--dry-run", action="store_true", help="只列出會生什麼")
    a = ap.parse_args()
    cfg = json.load(open(a.jobs)); root = cfg.get("root", "music"); t0 = time.time(); summary = []
    for i, job in enumerate(cfg["jobs"], 1):
        job.setdefault("root", root)
        keep = job.get("keep") or job.get("seconds", 60)
        takes, maxt, dip = job.get("takes", a.takes), job.get("max_takes", a.max_takes), job.get("dip", a.dip)
        if job.get("keep") and job.get("seconds", 60) < keep + 10:
            print(f"  提醒：{job['name']} seconds={job.get('seconds')} 只比 keep={keep} 多不到 10 秒，容易提早結束", flush=True)
        base = job.get("seed", 1000 + i * 100)
        if a.dry_run:
            print(f"[{i}] {job['name']}：先生 {takes} 版（seed {base}…），不合格最多到 {maxt} 版，keep {keep}s"); continue
        dest = os.path.join(OUT, root, job["folder"]); results = []
        for k in range(1, maxt + 1):
            tj = dict(job, folder=f"{job['folder']}/takes", name=f"{job['name']}_t{k}")
            try:
                path, secs = run_one(tj, base + k - 1)
            except Exception as e:
                print(f"[{i}/{len(cfg['jobs'])}] {tj['name']} 生成失敗：{e}", flush=True); return 1
            r = qc.score(path, keep, dip); r.update(seed=base + k - 1, gen_seconds=round(secs))
            results.append(r)
            print(f"[{i}/{len(cfg['jobs'])}] {secs:.0f}s seed={base + k - 1}  {qc.line(r)}", flush=True)
            if k >= takes and any(x["pass"] for x in results):
                break
        results.sort(key=qc.rank_key); best = results[0]
        shutil.copy2(best["file"], os.path.join(dest, job["name"] + ".mp3"))
        summary.append({"name": job["name"], "keep": keep, "picked": os.path.basename(best["file"]), "pass": best["pass"],
                        "takes": len(results), "results": results})
        print(f"  → 選 {os.path.basename(best['file'])}（{'PASS' if best['pass'] else 'FAIL，全部版本都不合格'}）"
              f" 存成 {job['folder']}/{job['name']}.mp3", flush=True)
    if a.dry_run:
        return 0
    folders = sorted({j["folder"] for j in cfg["jobs"]})
    for fo in folders:
        items = [s for s, j in zip(summary, cfg["jobs"]) if j["folder"] == fo]
        d = os.path.join(OUT, root, fo)
        json.dump(items, open(os.path.join(d, "_pick_report.json"), "w"), ensure_ascii=False, indent=1)
        with open(os.path.join(d, "_pick_report.md"), "w") as f:
            f.write(f"# 自動挑選報告（{time.strftime('%Y-%m-%d %H:%M')}）\n\n| 曲名 | 選中 | 結果 | 版本數 | 最低 dB | 起伏 dB | 問題 |\n|---|---|---|---|---|---|---|\n")
            for s in items:
                b = s["results"][0]
                f.write(f"| {s['name']} | {s['picked']} | {'PASS' if s['pass'] else 'FAIL'} | {s['takes']} | {b.get('worst_db')} | "
                        f"{b.get('spread_db')} | {'；'.join(b['problems']) or '—'} |\n")
            f.write("\n## 每個版本\n\n")
            for s in items:
                for r in s["results"]:
                    f.write(f"- {qc.line(r)}\n")
    bad = [s["name"] for s in summary if not s["pass"]]
    print(f"完成 {len(summary)} 首，共生 {sum(s['takes'] for s in summary)} 個版本，{time.time() - t0:.0f} 秒。"
          + (f" 全部版本都不合格：{', '.join(bad)}" if bad else " 全部有合格版本。"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
