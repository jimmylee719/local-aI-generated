#!/usr/bin/env python3
"""給 Claude 的「耳朵」：把聲音轉成文字與數字，讓沒有聽覺的 AI 也能檢查音樂、配音、影片聲音。

用法（用 sfx-env 執行，裡面已有 librosa）：
  PY=~/ai-studio/sfx-env/bin/python
  $PY -I listen.py analyze  歌曲.mp3 [更多檔案...] [--json out.json]   # 速度、調性、段落、音量起伏、亮度、立體聲寬度
  $PY -I listen.py transcribe 影片或音檔 [--lang auto|zh|en|ja] [--out 輸出前綴] [--subs] [--no-trad]
      # 語音／歌詞轉文字＋srt（whisper.cpp）；--subs 切成字幕用的短句；中文預設轉成繁體（台灣用詞，OpenCC）
  $PY -I listen.py compare  A.mp3 B.mp3                                  # 兩段音樂的速度、調性、和聲、音色相似度

注意：這些是「分析數據」，不是人耳的感受。速度可能抓成一半或兩倍；調性在關係大小調之間可能互換；
好不好聽仍要人來判斷。
需要：librosa（sfx-env 已有）、ffmpeg、whisper.cpp（brew install whisper-cpp，MIT）與模型
  ~/ai-studio/models-ears/ggml-large-v3-turbo-q8_0.bin（MIT，874MB，setup/download_models.py --only ears）
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
import numpy as np

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
WHISPER_MODEL = os.path.join(STUDIO, "models-ears", "ggml-large-v3-turbo-q8_0.bin")
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# Krumhansl-Schmuckler 調性輪廓
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def load(path, sr=22050, mono=True):
    import librosa
    y, sr = librosa.load(path, sr=sr, mono=mono)
    return y, sr


def lufs(path):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    res = {}
    for line in out.splitlines()[::-1]:
        s = line.strip()
        if s.startswith("I:") and "I" not in res: res["I"] = float(s.split()[1])
        if s.startswith("LRA:") and "LRA" not in res: res["LRA"] = float(s.split()[1])
        if s.startswith("Peak:") and "peak" not in res: res["peak"] = float(s.split()[1])
    return res


def key_of(chroma_mean):
    best = None
    for i in range(12):
        for prof, mode in ((MAJ, "major"), (MIN, "minor")):
            r = np.corrcoef(np.roll(prof, i), chroma_mean)[0, 1]
            if best is None or r > best[0]:
                best = (r, f"{NOTES[i]} {mode}")
    return best[1], round(float(best[0]), 2)


def sections(y, sr, n=6):
    import librosa
    hop = 512
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13, hop_length=hop)
    feat = np.vstack([librosa.util.normalize(chroma, axis=1), librosa.util.normalize(mfcc, axis=1)])
    dur = len(y) / sr
    k = int(max(2, min(n, dur // 15)))
    bounds = librosa.segment.agglomerative(feat, k)
    times = librosa.frames_to_time(bounds, sr=sr, hop_length=hop).tolist() + [dur]
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]
    out = []
    for a, b in zip(times[:-1], times[1:]):
        fa, fb = int(a * sr / hop), max(int(a * sr / hop) + 1, int(b * sr / hop))
        out.append({"start": round(a, 1), "end": round(b, 1), "loudness_rms": round(float(rms[fa:fb].mean()), 3)})
    return out


def analyze(path):
    import librosa
    y, sr = load(path)
    dur = len(y) / sr
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
    tempo = float(np.atleast_1d(tempo)[0])
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr).mean(1)
    key, conf = key_of(chroma)
    cent = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    onset = librosa.onset.onset_detect(y=y, sr=sr, units="time")
    harm, perc = librosa.effects.hpss(y)
    hp = float(np.sqrt((harm ** 2).mean()) / (np.sqrt((perc ** 2).mean()) + 1e-9))
    ys, _ = load(path, mono=False)
    width = None
    if ys.ndim == 2 and ys.shape[0] == 2:
        mid, side = (ys[0] + ys[1]) / 2, (ys[0] - ys[1]) / 2
        width = round(float(np.sqrt((side ** 2).mean()) / (np.sqrt((mid ** 2).mean()) + 1e-9)), 2)
    tail = y[int(max(0, dur - 8) * sr):]
    rep = {
        "file": os.path.basename(path), "duration_s": round(dur, 1),
        "tempo_bpm": round(tempo, 1), "key": key, "key_confidence": conf,
        "loudness": lufs(path),
        "brightness_hz": int(np.median(cent)), "onsets_per_s": round(len(onset) / dur, 2),
        "harmonic_to_percussive": round(hp, 2), "stereo_width": width,
        "silence_at_end_s": round(float((np.abs(tail) < 0.005).mean() * min(8, dur)), 1),
        "sections": sections(y, sr),
    }
    return rep


def describe(r):
    L = r["loudness"]
    lines = [f"■ {r['file']}（{r['duration_s']} 秒）",
             f"  速度約 {r['tempo_bpm']} BPM；調性推估 {r['key']}（信心 {r['key_confidence']}）",
             f"  響度 {L.get('I', '?')} LUFS、動態範圍 LRA {L.get('LRA', '?')} LU、真峰值 {L.get('peak', '?')} dBFS",
             f"  亮度（頻譜重心中位數）{r['brightness_hz']} Hz；每秒起音 {r['onsets_per_s']} 次；和聲／打擊比 {r['harmonic_to_percussive']}",
             f"  立體聲寬度 {r['stereo_width']}（0＝單聲道，>0.5 很寬）；結尾約 {r['silence_at_end_s']} 秒接近無聲"]
    secs = r["sections"]
    m = max(s["loudness_rms"] for s in secs) or 1
    lines.append("  段落：" + " | ".join(f"{s['start']:.0f}–{s['end']:.0f}s {'█' * max(1, int(8 * s['loudness_rms'] / m))}" for s in secs))
    return "\n".join(lines)


def resegment(json_path, srt_path, lang):
    """用 whisper 的逐字時間戳重新切句：中日韓每段最多約 18 字、其他語言約 42 字元，遇到標點優先切。"""
    d = json.load(open(json_path, encoding="utf-8", errors="replace"))
    cjk_lang = lang in ("zh", "ja", "ko")
    maxc = 18 if cjk_lang else 42
    cues, cur, t0, t1 = [], "", None, None

    def flush():
        nonlocal cur, t0
        text = cur.strip()
        if cjk_lang:
            text = text.translate(str.maketrans({",": "，", "?": "？", "!": "！", ":": "：", ";": "；"})).rstrip("，、。 ")
        if text:
            cues.append((t0, t1, text))
        cur, t0 = "", None

    for seg in d.get("transcription", []):
        toks = [t for t in seg.get("tokens", []) if not t["text"].startswith("[_")]
        buf, bf = "", None
        for t in toks:
            buf += t["text"]; bf = t["offsets"]["from"] if bf is None else bf
            if "\ufffd" in buf:  # 一個中文字被拆成兩個 token，等下一個接起來
                continue
            piece, buf = buf, ""
            if t0 is None:
                t0 = bf / 1000; piece = piece.lstrip()
            bf = None
            is_punct = piece.strip() != "" and all(c in "，。！？、,.!?；;：:…」』）)" for c in piece.strip())
            if is_punct and not cur.strip() and cues:  # 標點不要掉到下一句開頭，接回上一句
                a_, b_, txt_ = cues[-1]; cues[-1] = (a_, t["offsets"]["to"] / 1000, txt_ if cjk_lang else txt_ + piece.strip())
                t0 = None; continue
            new_word = (cjk_lang or piece.startswith(" ")) and not is_punct
            if new_word and len((cur + piece).strip()) > maxc and cur.strip():
                flush(); t0 = t["offsets"]["from"] / 1000; piece = piece.lstrip()
            cur += piece; t1 = t["offsets"]["to"] / 1000
            if piece.strip()[-1:] in "，。！？,.!?；;" and len(cur.strip()) >= maxc * 0.4:
                flush()
        if cur.strip():
            flush()
    # 太短的最後一小段（例如只剩一個字）併回上一句
    merged = []
    for c in cues:
        if merged and len(c[2]) <= (3 if cjk_lang else 8) and len(merged[-1][2]) + len(c[2]) <= maxc * 1.3:
            a_, _, txt_ = merged[-1]; merged[-1] = (a_, c[1], txt_ + ("" if cjk_lang else " ") + c[2])
        else:
            merged.append(c)
    cues = merged

    def ts(x):
        ms = int(round(x * 1000))
        return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
    with open(srt_path, "w", encoding="utf-8") as f:
        for i, (a_, b_, text) in enumerate(cues, 1):
            f.write(f"{i}\n{ts(a_)} --> {ts(max(b_, a_ + 0.3))}\n{text}\n\n")


def transcribe(path, lang="auto", out=None, subs=False, trad=True):
    cli = shutil.which("whisper-cli")
    if not cli:
        sys.exit("找不到 whisper-cli：brew install whisper-cpp")
    if not os.path.isfile(WHISPER_MODEL):
        sys.exit(f"找不到模型 {WHISPER_MODEL}：python3 -I setup/download_models.py --only ears")
    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "a.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-ar", "16000", "-ac", "1", wav], check=True)
    out = out or os.path.splitext(path)[0] + "_transcript"
    cmd = [cli, "-m", WHISPER_MODEL, "-f", wav, "-l", lang, "-osrt", "-otxt", "-oj", "-of", out, "-np"]
    if subs:  # 字幕用：另外輸出逐字時間戳，之後自己切成短句
        cmd += ["-ojf"]
    if lang == "zh" and trad:  # 用繁體中文的提示句，讓輸出偏向繁體
        cmd += ["--prompt", "以下是繁體中文的逐字稿，使用台灣慣用的用字與標點。"]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if subs:
        resegment(out + ".json", out + ".srt", lang)
    txt = open(out + ".txt").read().strip()
    if trad and (lang == "zh" or re.search(r"[\u4e00-\u9fff]", txt)) and shutil.which("opencc"):
        for ext in (".srt", ".txt"):  # 再用 OpenCC（簡→繁台灣用詞）補一次，避免漏網的簡體字
            r = subprocess.run(["opencc", "-c", "s2twp", "-i", out + ext], capture_output=True, text=True)
            if r.returncode == 0 and r.stdout.strip():
                open(out + ext, "w", encoding="utf-8").write(r.stdout)
        if lang == "zh":  # 中文用全形標點
            t_ = open(out + ".txt").read().translate(str.maketrans({",": "，", "?": "？", "!": "！", ":": "：", ";": "；"}))
            open(out + ".txt", "w", encoding="utf-8").write(t_)
        txt = open(out + ".txt").read().strip()
    print(f"■ {os.path.basename(path)} → {out}.srt / .txt / .json")
    print(txt if txt else "（沒有辨識到語音：可能是純音樂）")


def vec(path):
    import librosa
    y, sr = load(path)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr).mean(1)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=20).mean(1)
    tempo = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=sr)[0])[0])
    return chroma, mfcc, tempo


def cos(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def compare(a, b):
    ca, ma, ta = vec(a); cb, mb, tb = vec(b)
    ka, kb = key_of(ca)[0], key_of(cb)[0]
    tr = min(ta, tb) / max(ta, tb)
    tr = max(tr, min(2 * min(ta, tb), max(ta, tb)) / max(2 * min(ta, tb), max(ta, tb)))  # 容許一半／兩倍
    print(f"■ {os.path.basename(a)}  vs  {os.path.basename(b)}")
    print(f"  速度 {ta:.0f} vs {tb:.0f} BPM（相近度 {tr:.2f}）；調性 {ka} vs {kb}")
    print(f"  和聲輪廓相似度 {cos(ca, cb):.2f}；音色（MFCC）相似度 {cos(ma[1:], mb[1:]):.2f}（1＝非常像）")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["analyze", "transcribe", "compare"])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json"); ap.add_argument("--lang", default="auto"); ap.add_argument("--out")
    ap.add_argument("--subs", action="store_true", help="transcribe：切成適合當字幕的短句")
    ap.add_argument("--no-trad", action="store_true", help="transcribe：中文不要轉成繁體")
    a = ap.parse_args()
    if a.cmd == "analyze":
        reps = [analyze(f) for f in a.files]
        for r in reps: print(describe(r))
        if a.json: json.dump(reps, open(a.json, "w"), ensure_ascii=False, indent=1)
    elif a.cmd == "transcribe":
        for f in a.files: transcribe(f, a.lang, a.out if len(a.files) == 1 else None, a.subs, not a.no_trad)
    else:
        compare(a.files[0], a.files[1])
