#!/usr/bin/env python3
"""音樂自動驗收：量「整首是否平穩、開頭有沒有空白、是不是提早結束、會不會破音」，給每個檔案一個分數。
只用 ffmpeg（ebur128 響度量測），系統 python3 就能跑，不需要 numpy／librosa。

用法：
  python3 -I music_qc.py 檔案.mp3 [更多檔案...] [--keep 131] [--dip -8] [--json out.json]

  --keep  要用到的長度（秒）。檢查從聲音開始起算 keep 秒內是否一直有聲音、音量平穩。不給＝整個檔案。
  --dip   允許的最低音量（相對整首中位數，dB，3 秒短期響度）。預設 -8：連續 1 秒以上低於這個就算「有太安靜的段落」。

判定（全部通過才算 PASS）：
  開頭空白 ≤ 2 秒；keep 範圍內沒有低於 --dip 的段落；2 秒內不會突然大聲 5 dB 以上；聲音一直持續到 keep 結束（沒提早收尾）。
  真峰值 > -0.5 dBTP 只提醒（後製 loudnorm 會處理），不算失敗。
排名：PASS 優先，再比「太安靜的秒數」少、「突然變大」小、「最低點」高、「音量起伏」小。

數據平穩不等於好聽；這只是把明顯不能用的版本先篩掉，最後仍要人聽。
"""
import argparse, json, re, subprocess, sys

LEAD_MAX = 2.0     # 開頭空白上限（秒）
SILENT = -20.0     # 比中位數低 20 dB 以上＝視為沒聲音（用來找開頭與結尾）
MIN_QUIET = 1.0   # 太安靜要連續超過 1 秒才算
EDGE = (3.0, 4.0)  # 評估平穩度時，略過開頭 3 秒與結尾 4 秒（淡入淡出區）
JUMP = (5.0, 2.0)  # 2 秒內短期響度升高超過 5 dB＝鼓聲／段落突然變大（2026-12-19 使用者抱怨；實測水車 +11.7、彈珠 +6.7 都被聽出來）


def measure(path):
    """回傳每 0.1 秒的 (t, M 瞬時響度, S 3 秒短期響度)，以及真峰值與長度。"""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=metadata=1:peak=true,ametadata=print",
                        "-f", "null", "-"], capture_output=True, text=True)
    f = lambda x: max(-120.0, float(x)) if "inf" not in x and "nan" not in x else -120.0
    rows = [(float(t), f(M), f(S)) for t, M, S in re.findall(
        r"pts_time:([\d.]+)\s*\n.*?lavfi\.r128\.M=(\S+)\s*\n.*?lavfi\.r128\.S=(\S+)", p.stderr)]
    peak = re.findall(r"Peak:\s*(-?[\d.inf]+)\s*dBFS", p.stderr)
    tp = float(peak[-1]) if peak and "inf" not in peak[-1] else -120.0
    return rows, tp


def score(path, keep=None, dip=-8.0):
    rows, tp = measure(path)
    if not rows:
        return {"file": path, "pass": False, "problems": ["量不到聲音（檔案壞了？）"]}
    dur = rows[-1][0]
    Ms = sorted(r[1] for r in rows); med = Ms[len(Ms) // 2]
    loud = [r for r in rows if r[1] > med + SILENT]
    start = max(0.0, loud[0][0] - 0.4) if loud else 0.0           # M 是 0.4 秒窗，往前補
    end_sound = loud[-1][0] if loud else 0.0
    keep = keep or (dur - start)
    stop = start + keep
    win = [r for r in rows if start + EDGE[0] <= r[0] <= stop - EDGE[1] and r[0] >= 3.0]   # S 要 3 秒才有效
    Ss = sorted(r[2] for r in win) or [med]; smed = Ss[len(Ss) // 2]
    rel = [(r[0], r[2] - smed) for r in win]
    quiet = [t for t, d in rel if d < dip]
    segs = []
    for t in quiet:
        if segs and t - segs[-1][1] <= 0.15: segs[-1][1] = t
        else: segs.append([t, t])
    segs = [(a, b) for a, b in segs if b - a >= MIN_QUIET]   # 不到 1 秒的瞬間低點（換氣、鼓點空拍）不算
    S_at = {round(r[0], 1): r[2] for r in win}
    jumps = []
    for t, s_ in ((r[0], r[2]) for r in win):
        prev = S_at.get(round(t - JUMP[1], 1))
        if prev is not None and s_ - prev > JUMP[0] and not (jumps and t - jumps[-1][0] < 3):
            jumps.append((t, s_ - prev))
    jump_db = max((d for _, d in jumps), default=0.0)
    worst = min((d for _, d in rel), default=0.0)
    spread = max((d for _, d in rel), default=0.0) - worst
    problems = []
    if start > LEAD_MAX:
        problems.append(f"開頭空白 {start:.1f} 秒")
    if segs:
        problems.append("太安靜：" + "、".join(f"{x - start:.0f}–{y - start:.0f}s" for x, y in segs[:6]))
    if jumps:
        problems.append("突然變大：" + "、".join(f"{t - start:.0f}s +{d:.1f}dB" for t, d in jumps[:4]))
    if end_sound < stop - 1.0:
        problems.append(f"提早結束：聲音在 {end_sound - start:.0f}s 就沒了（需要 {keep:.0f}s）")
    notes = [f"真峰值 {tp:+.1f} dBTP（後製會壓下來）"] if tp > -0.5 else []
    return {"file": path, "pass": not problems, "problems": problems, "notes": notes,
            "duration": round(dur, 1), "lead": round(start, 2), "sound_until": round(end_sound - start, 1),
            "quiet_s": round(sum(b - a for a, b in segs), 1), "worst_db": round(worst, 1), "spread_db": round(spread, 1),
            "true_peak": round(tp, 1), "keep": round(keep, 1), "jump_db": round(jump_db, 1)}


def rank_key(r):
    return (not r["pass"], r.get("quiet_s", 999), r.get("jump_db", 99), -r.get("worst_db", -99), r.get("spread_db", 99))


def line(r):
    flag = "PASS" if r["pass"] else "FAIL"
    if "worst_db" not in r:
        return f"{flag}  {r['file']}  {'；'.join(r['problems'])}"
    msg = "；".join(r["problems"] + r["notes"]) or "平穩"
    return (f"{flag}  {r['file'].split('/')[-1]}  長{r['duration']}s 開頭空白{r['lead']}s 最低{r['worst_db']:+.1f}dB "
            f"起伏{r['spread_db']:.1f}dB 太安靜{r['quiet_s']}s  {msg}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--keep", type=float)
    ap.add_argument("--dip", type=float, default=-8.0)
    ap.add_argument("--json")
    a = ap.parse_args()
    res = sorted((score(f, a.keep, a.dip) for f in a.files), key=rank_key)
    for r in res:
        print(line(r))
    if a.json:
        json.dump(res, open(a.json, "w"), ensure_ascii=False, indent=1)
    return 0 if any(r["pass"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
