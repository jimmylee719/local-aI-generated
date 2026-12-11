#!/usr/bin/env python3
"""長時間播放（YouTube 背景音樂頻道）：把一批曲子做成母帶、整張合輯，以及「循環畫面＋音樂」的 1 小時影片。

用法（系統 python3 即可，只用到 ffmpeg）：
  python3 -I longplay.py plan.json master        每首：剪到 keep 秒、淡入淡出、兩段式響度到 -14 LUFS／真峰值 -1.5 → masters/
  python3 -I longplay.py plan.json compilation   依 plan 的順序接成一整張合輯（m4a 256k）＋YouTube 章節時間軸
  python3 -I longplay.py plan.json video [名稱…]  每支影片：曲庫照順序排、第二輪起洗牌，接到 minutes 分鐘；循環畫面 -stream_loop 重複、不重新編碼
  python3 -I longplay.py plan.json all           以上全部
已經做好的母帶不會重做（要重做就把該首的 .wav 移走或改名）；影片同名會覆蓋，改版請換 name。

plan.json（範例 examples/longplay/plan.json）：
{"out": "~/Desktop/AI素材/my-channel/v1",
 "keep": 195, "gap": 1, "fade_in": 1.5, "fade_out": 6, "lufs": -14, "true_peak": -1.5,
 "sets": {"campfire": ["~/Desktop/AI素材/music/my-channel/campfire/*.mp3"],
          "vinyl":    ["~/Desktop/AI素材/music/my-channel/vinyl/v01.mp3", "..."]},
 "compilation": ["campfire", "vinyl"],
 "videos": [{"name": "01_營火_1小時", "loop": "~/.../campfire_loop30s.mp4", "set": "campfire", "minutes": 60, "rot": 0}]}
- sets 的值可以是檔案或萬用字元；曲名取自檔名（去掉 c01_ 這類前綴與 _t1_00001 這類版本尾巴）。
- rot：同一個曲庫做好幾支影片時，讓每支從不同首開始（例如 0、4、8）。
"""
import glob, json, os, random, re, subprocess, sys


def sh(*a):
    return subprocess.run(a, check=True, capture_output=True, text=True)


def dur(f):
    return float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f).stdout)


def hms(t):
    return f"{int(t//3600)}:{int(t%3600//60):02d}:{int(t%60):02d}"


def stem(p):
    return os.path.splitext(os.path.basename(p))[0]


def title(p):
    s = re.sub(r"_t\d+(_\d+)?$", "", stem(p))
    s = re.sub(r"^[A-Za-z]{0,3}\d{1,3}[_\- ]+", "", s)
    return " ".join(w[:1].upper() + w[1:] for w in re.split(r"[_\-]+", s) if w)


def load(path):
    P = json.load(open(path, encoding="utf-8"))
    P["out"] = os.path.expanduser(P["out"])
    P.setdefault("keep", 195); P.setdefault("gap", 1.0); P.setdefault("fade_in", 1.5); P.setdefault("fade_out", 6.0)
    P.setdefault("lufs", -14); P.setdefault("true_peak", -1.5)
    sets = {}
    for name, items in P["sets"].items():
        files = []
        for it in items:
            g = sorted(glob.glob(os.path.expanduser(it)))
            files += g if g else ([os.path.expanduser(it)] if os.path.exists(os.path.expanduser(it)) else [])
        sets[name] = files
        if not files:
            print(f"⚠ 曲庫 {name} 沒有找到任何檔案：{items}")
    P["_sets"] = sets
    P["_mst"] = os.path.join(P["out"], "masters")
    return P


def master_path(P, src):
    return os.path.join(P["_mst"], stem(src) + ".wav")


def master(P):
    os.makedirs(P["_mst"], exist_ok=True)
    for name, files in P["_sets"].items():
        for src in files:
            wav = master_path(P, src)
            if os.path.exists(wav):
                continue
            keep = min(P["keep"], dur(src))
            pre = f"atrim=0:{keep},afade=t=in:d={P['fade_in']},afade=t=out:st={max(0, keep - P['fade_out'])}:d={P['fade_out']}"
            ln = f"loudnorm=I={P['lufs']}:TP={P['true_peak']}:LRA=11"
            r = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-af", pre + "," + ln + ":print_format=json", "-f", "null", "-"],
                               capture_output=True, text=True).stderr
            m = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
            af = pre + (f",{ln}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                        f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
            sh("ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", af, "-ar", "48000", wav)
            sh("ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libmp3lame", "-b:a", "320k", wav[:-4] + ".mp3")
            print("母帶", name, stem(src), flush=True)


def join(P, srcs, out_audio, out_txt, header):
    sil = os.path.join(P["_mst"], "_gap.wav")
    if not os.path.exists(sil):
        sh("ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(P["gap"]), "-c:a", "pcm_s16le", sil)
    lst = out_audio + ".list.txt"
    t, lines = 0.0, [header, ""]
    with open(lst, "w") as f:
        for src in srcs:
            w = master_path(P, src)
            f.write(f"file '{w}'\nfile '{sil}'\n")
            lines.append(f"{hms(t)} {title(src)}")
            t += dur(w) + P["gap"]
    sh("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c:a", "aac", "-b:a", "256k", out_audio)
    os.remove(lst)
    lines += ["", f"總長 {int(t//60)} 分 {int(t%60)} 秒"]
    open(out_txt, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return t


def ready(P, files):
    ok = [f for f in files if os.path.exists(master_path(P, f))]
    if len(ok) < len(files):
        print(f"⚠ {len(files) - len(ok)} 首還沒有母帶（先跑 master），這次略過")
    return ok


def compilation(P):
    order = P.get("compilation", list(P["_sets"]))
    srcs = ready(P, [f for s in order for f in P["_sets"][s]])
    d = os.path.join(P["out"], "compilation"); os.makedirs(d, exist_ok=True)
    t = join(P, srcs, f"{d}/全合輯_{len(srcs)}首.m4a", f"{d}/全合輯_時間軸.txt", f"全合輯 {len(srcs)} 首（{'→'.join(order)}）")
    print("合輯", round(t / 60, 1), "分鐘")


def video(P, only=()):
    d = os.path.join(P["out"], "videos"); os.makedirs(d, exist_ok=True)
    for v in P.get("videos", []):
        if only and v["name"] not in only:
            continue
        pool = ready(P, P["_sets"][v["set"]])
        if not pool:
            print("✗", v["name"], "曲庫是空的"); continue
        target = v.get("minutes", 60) * 60
        rot = int(v.get("rot", 0)) % len(pool)
        order, rnd = pool[rot:] + pool[:rot], random.Random(rot + 7)
        names, total = [], 0.0
        while total < target:  # 第一輪照順序，之後每輪重新洗牌，直到滿指定長度
            for n in order:
                names.append(n); total += min(P["keep"], dur(master_path(P, n))) + P["gap"]
                if total >= target:
                    break
            order = pool[:]; rnd.shuffle(order)
        aud = f"{d}/{v['name']}.m4a"
        rep = f"（{len(names)} 段，曲庫 {len(pool)} 首" + ("，第二輪起重複）" if len(names) > len(pool) else "）")
        t = join(P, names, aud, f"{d}/{v['name']}_時間軸.txt", v["name"] + rep)
        loop = os.path.expanduser(v["loop"])
        sh("ffmpeg", "-y", "-loglevel", "error", "-stream_loop", str(int(t // dur(loop)) + 1), "-i", loop, "-i", aud,
           "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-shortest", "-movflags", "+faststart", f"{d}/{v['name']}.mp4")
        os.remove(aud)
        got = dur(f"{d}/{v['name']}.mp4")
        print("影片", v["name"], round(got / 60, 1), "分鐘", "" if abs(got - t) < 2 else f"⚠ 長度 {got:.0f}s 與音樂 {t:.0f}s 不一致")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[2] not in ("master", "compilation", "video", "all"):
        sys.exit(__doc__)
    P = load(sys.argv[1])
    cmd = sys.argv[2]
    if cmd in ("master", "all"): master(P)
    if cmd in ("compilation", "all"): compilation(P)
    if cmd in ("video", "all"): video(P, sys.argv[3:])
