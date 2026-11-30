#!/usr/bin/env python3
"""把英文／繁體中文字幕燒進任何影片（不需要 ffmpeg 的 libass：逐格用 PIL 畫字，再重新編碼，音訊原樣保留）。

用法：
  ~/ai-studio/comfyui/.venv/bin/python -I burn_subs.py 輸入.mp4 輸出.mp4 [--en en.srt] [--zh zh.srt] [--bi bi.srt]
  - --en / --zh 可以只給一種，也可以兩種都給（同一時間的英文在上、中文在下）
  - --bi：一個 srt 裡每段兩行（第一行英文、第二行中文），例如 narrated-video 產生的 *_bi.srt
  - 選項：--en-size 34 --zh-size 38（以 1080p 為準，會依影片高度自動縮放）、--bottom 28（離底部的像素）
字型：英文 Avenir Next Demi Bold、中文 PingFang TC（macOS 內建）。
"""
import argparse, glob, json, re, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("dst")
ap.add_argument("--en"); ap.add_argument("--zh"); ap.add_argument("--bi")
ap.add_argument("--en-size", type=int, default=34); ap.add_argument("--zh-size", type=int, default=38)
ap.add_argument("--bottom", type=int, default=28)
a = ap.parse_args()

AV = "/System/Library/Fonts/Avenir Next.ttc"
PF = next(iter(sorted(glob.glob("/System/Library/AssetsV2/com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc"))), "/System/Library/Fonts/PingFang.ttc")


def parse_srt(path):
    cues = []
    for block in open(path, encoding="utf-8-sig").read().strip().split("\n\n"):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        if len(lines) < 2 or "-->" not in lines[1]:
            continue
        def sec(s):
            h, m, rest = s.strip().split(":"); ss, ms = rest.replace(".", ",").split(",")
            return int(h) * 3600 + int(m) * 60 + int(ss) + int(ms) / 1000
        t0, t1 = [sec(s) for s in lines[1].split("-->")]
        cues.append((t0, t1, lines[2:]))
    return cues


en_cues = parse_srt(a.en) if a.en else []
zh_cues = parse_srt(a.zh) if a.zh else []
if a.bi:
    for t0, t1, ls in parse_srt(a.bi):
        en_cues.append((t0, t1, ls[:1])); zh_cues.append((t0, t1, ls[1:2]))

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
                        "-i", "-", "-i", a.src, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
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
print("ok", a.dst, n, "frames")
