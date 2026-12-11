#!/usr/bin/env python3
"""把英文／繁體中文字幕加進任何影片：燒進畫面（硬字幕），或做成可開關的字幕軌（軟字幕）。

用法：
  ~/ai-studio/comfyui/.venv/bin/python -I burn_subs.py 輸入.mp4 輸出.mp4 [--en en.srt] [--zh zh.srt] [--bi bi.srt]
  - --en / --zh 可以只給一種，也可以兩種都給（同一時間英文在上、中文在下；兩個 srt 時間不同也可以）
  - --bi：一個 srt 裡每段兩行（第一行英文、第二行中文），例如 narrated-video 產生的 *_bi.srt
  - --soft：不重新編碼畫面，把 srt 放成可開關的字幕軌（mov_text，QuickTime／手機／VLC 都能切換）
  - --engine auto|ass|pil：燒字幕的方式。auto（預設）＝ffmpeg 有 libass 就用（快很多），沒有才逐格用 PIL 畫
  - --keep-ass：留下產生的 .ass 檔（可以用 Aegisub 等軟體再手動微調）
  - 選項：--en-size 34 --zh-size 38（以 1080p 為準，依影片高度自動縮放）、--bottom 28（離底部的像素）、--crf 18
字型：英文 Avenir Next Demi Bold、中文 PingFang TC（macOS 內建）。換行由本程式用實際字寬計算（中文不需要空格也會正確換行）。
"""
import argparse, glob, json, os, re, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("dst")
ap.add_argument("--en"); ap.add_argument("--zh"); ap.add_argument("--bi")
ap.add_argument("--en-size", type=int, default=34); ap.add_argument("--zh-size", type=int, default=38)
ap.add_argument("--bottom", type=int, default=28)
ap.add_argument("--engine", choices=["auto", "ass", "pil"], default="auto")
ap.add_argument("--soft", action="store_true")
ap.add_argument("--keep-ass", action="store_true")
ap.add_argument("--crf", type=int, default=18)
a = ap.parse_args()
if not (a.en or a.zh or a.bi):
    sys.exit("至少要給 --en、--zh 或 --bi 其中一個")
if os.path.abspath(a.src) == os.path.abspath(a.dst):
    sys.exit("輸出不能跟輸入同一個檔案（不覆蓋原檔）")

AV = "/System/Library/Fonts/Avenir Next.ttc"
PF = next(iter(sorted(glob.glob("/System/Library/AssetsV2/com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc"))), "/System/Library/Fonts/PingFang.ttc")


def sec(s):
    h, m, rest = s.strip().split(":"); ss, ms = rest.replace(".", ",").split(",")
    return int(h) * 3600 + int(m) * 60 + int(ss) + int(ms) / 1000


def parse_srt(path):
    cues = []
    for block in re.split(r"\n\s*\n", open(path, encoding="utf-8-sig").read().replace("\r", "").strip()):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        i = next((k for k, l in enumerate(lines) if "-->" in l), None)
        if i is None or i + 1 >= len(lines):
            continue
        t0, t1 = [sec(s) for s in lines[i].split("-->")]
        cues.append((t0, t1, [re.sub(r"<[^>]+>", "", l) for l in lines[i + 1:]]))
    return cues


en_cues = parse_srt(a.en) if a.en else []
zh_cues = parse_srt(a.zh) if a.zh else []
if a.bi:
    for t0, t1, ls in parse_srt(a.bi):
        en_cues.append((t0, t1, ls[:1])); zh_cues.append((t0, t1, ls[1:2]))


def has_filter(name):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return any(l.split()[1:2] == [name] for l in out.splitlines() if len(l.split()) > 1)


def srt_ts(t):
    ms = int(round(t * 1000))
    return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"


# ---------- 軟字幕：不重新編碼 ----------
if a.soft:
    tracks, tmp = [], tempfile.mkdtemp()
    def write_srt(cues, name):
        p = os.path.join(tmp, name)
        with open(p, "w", encoding="utf-8") as f:
            for i, (t0, t1, ls) in enumerate(cues, 1):
                f.write(f"{i}\n{srt_ts(t0)} --> {srt_ts(t1)}\n" + "\n".join(ls) + "\n\n")
        return p
    if en_cues: tracks.append((write_srt(en_cues, "en.srt"), "eng", "English"))
    if zh_cues: tracks.append((write_srt(zh_cues, "zh.srt"), "chi", "繁體中文"))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", a.src]
    for p, _, _ in tracks: cmd += ["-i", p]
    cmd += ["-map", "0:v", "-map", "0:a?"]
    for i in range(len(tracks)): cmd += ["-map", f"{i+1}:0"]
    cmd += ["-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text"]
    for i, (_, lang, title) in enumerate(tracks):
        cmd += [f"-metadata:s:s:{i}", f"language={lang}", f"-metadata:s:s:{i}", f"title={title}"]
    cmd += ["-disposition:s:0", "default", "-movflags", "+faststart", a.dst]
    subprocess.run(cmd, check=True)
    print("ok（軟字幕）", a.dst, "字幕軌：", "、".join(t for _, _, t in tracks))
    sys.exit()

info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                                  "-of", "json", a.src], capture_output=True, text=True).stdout)["streams"][0]
W, H = info["width"], info["height"]
num, den = map(int, info["r_frame_rate"].split("/")); fps = num / den
k = H / 1080
fen = ImageFont.truetype(AV, max(12, int(a.en_size * k)), index=2)
fzh = ImageFont.truetype(PF, max(12, int(a.zh_size * k)), index=6)


def wrap(text, f, maxw):
    out, cur = [], ""
    toks = re.findall(r"[　-鿿＀-￯]|[^\s　-鿿＀-￯]+\s*|\s+", text)
    for t in toks:
        if f.getlength(cur + t) > maxw and cur.strip():
            out.append(cur.rstrip()); cur = t.lstrip()
        else:
            cur += t
    if cur.strip(): out.append(cur.rstrip())
    return out


def at(cues, t):
    for t0, t1, ls in cues:
        if t0 <= t < t1:
            return " ".join(ls)
    return ""


engine = a.engine
if engine == "auto":
    engine = "ass" if has_filter("ass") else "pil"
elif engine == "ass" and not has_filter("ass"):
    sys.exit("這個 ffmpeg 沒有 libass（ass 濾鏡），請改用 --engine pil 或 brew upgrade ffmpeg")

# ---------- libass：產生 .ass 再讓 ffmpeg 一次燒好（快） ----------
if engine == "ass":
    # 英文、中文的時間可能不一樣：用所有起訖點切成小段，每段放「當下的英文＋中文」，相同內容的相鄰小段再合併
    edges = sorted({t for c in en_cues + zh_cues for t in c[:2]})
    def ts(t):
        cs = int(round(t * 100))
        return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"
    def esc(s):
        return s.replace("\\", "＼").replace("{", "｛").replace("}", "｝")
    ev = []
    for t0, t1 in zip(edges, edges[1:]):
        mid = (t0 + t1) / 2
        en, zh = at(en_cues, mid), at(zh_cues, mid)
        if not (en or zh):
            continue
        parts = []
        if en: parts.append("{\\rEN}" + "\\N".join(esc(l) for l in wrap(en, fen, W * 0.88)))
        if zh: parts.append("{\\rZH}" + "\\N".join(esc(l) for l in wrap(zh, fzh, W * 0.88)))
        line = "\\N".join(parts)
        if ev and ev[-1][2] == line and abs(ev[-1][1] - t0) < 1e-6:
            ev[-1][1] = t1
        else:
            ev.append([t0, t1, line])
    ASS_K = 1.25  # libass 的 Fontsize 是整行高度，比 PIL 的字級小；乘上這個值兩種方式字一樣大
    pad = max(2, int(12 * k))
    def style(name, font, size, col, bold):
        return (f"Style: {name},{font},{size},{col},&H00FFFFFF,&H6A000000,&H6A000000,{bold},0,0,0,100,100,0,0,3,{pad},0,2,"
                f"{int(60*k)},{int(60*k)},{int(a.bottom*k)},1")
    ass = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        style("EN", "Avenir Next Demi Bold", round(fen.size * ASS_K), "&H00FFFFFF", 0),
        style("ZH", "PingFang TC", round(fzh.size * ASS_K), "&H00A0ECFF", -1),
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ] + [f"Dialogue: 0,{ts(t0)},{ts(t1)},EN,,0,0,0,,{txt}" for t0, t1, txt in ev]) + "\n"
    ass_path = os.path.splitext(a.dst)[0] + ".ass" if a.keep_ass else os.path.join(tempfile.mkdtemp(), "subs.ass")
    open(ass_path, "w", encoding="utf-8").write(ass)
    fpath = ass_path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", a.src, "-vf", f"ass='{fpath}'", "-map", "0:v", "-map", "0:a?",
                    "-c:v", "libx264", "-crf", str(a.crf), "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-movflags", "+faststart", a.dst], check=True)
    print("ok（libass）", a.dst, len(ev), "段字幕" + (f"；ass 檔：{ass_path}" if a.keep_ass else ""))
    sys.exit()

# ---------- PIL：逐格畫字（ffmpeg 沒有 libass 時的備案，較慢） ----------
cache = {}


def overlay(en, zh):
    key = (en, zh)
    if key in cache: return cache[key]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if en or zh:
        d = ImageDraw.Draw(lay)
        le = wrap(en, fen, W * 0.88) if en else []
        lz = wrap(zh, fzh, W * 0.88) if zh else []
        he, hz = int(fen.size * 1.35), int(fzh.size * 1.37)
        h = len(le) * he + len(lz) * hz + int(34 * k)
        y0 = H - int(a.bottom * k) - h
        wmax = max([fen.getlength(l) for l in le] + [fzh.getlength(l) for l in lz])
        d.rounded_rectangle(((W - wmax) / 2 - 36 * k, y0, (W + wmax) / 2 + 36 * k, y0 + h), int(18 * k), fill=(0, 0, 0, 150))
        y = y0 + 16 * k
        for l in le:
            d.text(((W - fen.getlength(l)) / 2, y), l, font=fen, fill=(255, 255, 255)); y += he
        for l in lz:
            d.text(((W - fzh.getlength(l)) / 2, y + fzh.size * 0.06), l, font=fzh, fill=(255, 236, 160)); y += hz
    cache[key] = lay
    return lay


dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", a.src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", info["r_frame_rate"],
                        "-i", "-", "-i", a.src, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", str(a.crf), "-preset", "medium",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", a.dst], stdin=subprocess.PIPE)
n, fsz = 0, W * H * 3
while True:
    buf = dec.stdout.read(fsz)
    if len(buf) < fsz: break
    t = n / fps
    en, zh = at(en_cues, t), at(zh_cues, t)
    if en or zh:
        im = Image.frombuffer("RGB", (W, H), buf).convert("RGBA")
        im.alpha_composite(overlay(en, zh))
        buf = im.convert("RGB").tobytes()
    enc.stdin.write(buf); n += 1
enc.stdin.close(); enc.wait(); dec.wait()
print("ok（PIL）", a.dst, n, "frames")
