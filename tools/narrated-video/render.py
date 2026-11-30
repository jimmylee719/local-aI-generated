#!/usr/bin/env python3
"""旁白影片渲染：依 project.json + <build_dir>/<id>/timing.json（tts.py 產生）畫出每段 16:9、1080p30 影片。
背景：AI 生成插畫（緩慢推近、交叉淡化）；前景：程式畫的標題、卡片、圖表、時間軸等（數字由你提供，不讓 AI 畫）；
底部：英文＋繁體中文雙語字幕（燒進畫面）。
一次輸出兩支：<id>_sub.mp4（燒字幕）與 <id>_nosub.mp4（無字幕，給剪接用），另輸出 en / zh / 雙語 .srt。
用法：~/ai-studio/comfyui/.venv/bin/python -I render.py project.json [段落id...] [--preview 秒數 out.png]
畫面元素（scene.items[].type）：heading、title、caption、stat、stat3、card、rq、banner、timeline、bars、layers、
factbox、compare、note、check、flow、flowout。欄位寫法見 examples/narrated-video/project.json 與 docs/narrated-video.md。
"""
import json, math, os, subprocess, sys
STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))  # 安裝根目錄
OUTPUT = os.environ.get("AI_OUTPUT", os.path.expanduser("~/Desktop/AI素材"))  # 成品輸出根目錄
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1920, 1080, 30
BG_DIR = OUT_DIR = BUILD_DIR = None  # 由 project.json 決定
AV = "/System/Library/Fonts/Avenir Next.ttc"
PF = None  # 見 _find_pingfang()
AV_IDX = {"bold": 0, "demi": 2, "medium": 5, "regular": 7, "heavy": 8}
PF_IDX = {"bold": 10, "demi": 10, "medium": 6, "regular": 2, "heavy": 10}

TEAL = (46, 196, 182); GOLD = (255, 209, 102); CORAL = (255, 107, 107)
WHITE = (255, 255, 255); GREY = (190, 200, 215); PANEL = (12, 22, 48)
ZH_SUB = (255, 236, 160)

def _find_pingfang():
    """PingFang 在 macOS 是隨系統下載的字型資產，路徑每台機器不同，用搜尋的。"""
    import glob as _g
    for pat in ("/System/Library/AssetsV2/com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc",
                "/System/Library/Fonts/PingFang.ttc", "/Library/Fonts/PingFang.ttc"):
        hit = sorted(_g.glob(pat))
        if hit:
            return hit[0]
    raise FileNotFoundError("找不到 PingFang 字型：請在「字體冊」搜尋 PingFang TC 並下載")


_fc = {}


def font(kind, w, size):
    k = (kind, w, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(AV if kind == "av" else (PF or _find_pingfang()), size, index=(AV_IDX if kind == "av" else PF_IDX)[w])
    return _fc[k]


def is_cjk_or_symbol(ch):
    o = ord(ch)
    return o > 0x2000 and ch not in "–—‘’“”…·" or ch in "↓↑→≈≥≤×"


def runs(text):
    out, cur, curk = [], "", None
    for ch in text:
        k = "pf" if is_cjk_or_symbol(ch) else "av"
        if k != curk and cur:
            out.append((curk, cur)); cur = ""
        cur += ch; curk = k
    if cur:
        out.append((curk, cur))
    return out


def tlen(text, w, size):
    return sum(font(k, w, size).getlength(s) for k, s in runs(text))


def draw_text(d, xy, text, w, size, fill):
    x, y = xy
    for k, s in runs(text):
        f = font(k, w, size)
        dy = int(size * 0.06) if k == "pf" else 0
        d.text((x, y + dy), s, font=f, fill=fill)
        x += f.getlength(s)


def wrap(text, w, size, maxw):
    """英文以空白斷行；中文逐字斷行。"""
    lines, cur = [], ""
    tokens = []
    buf = ""
    for ch in text:
        if is_cjk_or_symbol(ch) and ch not in "↓↑→≈≥≤×":
            if buf: tokens.append(buf); buf = ""
            tokens.append(ch)
        elif ch == " ":
            buf += ch; tokens.append(buf); buf = ""
        else:
            buf += ch
    if buf: tokens.append(buf)
    for t in tokens:
        if tlen(cur + t, w, size) > maxw and cur.strip():
            lines.append(cur.rstrip()); cur = t.lstrip()
        else:
            cur += t
    if cur.strip(): lines.append(cur.rstrip())
    return lines


def ease(u):
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 3


def panel(d, box, fill=PANEL, alpha=205, r=26):
    d.rounded_rectangle(box, r, fill=fill + (alpha,))


# ---------------- 各種畫面元素：回傳 RGBA 圖層（整張 1920x1080）----------------
def layer():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def el_heading(it, prog, ctx):
    im, d = layer()
    draw_text(d, (110, 70), it["text"], "demi", 46, WHITE)
    return im


def el_stat(it, prog, ctx):
    im, d = layer()
    right = it.get("pos") == "right"
    if right:
        k = ctx["right_index"][id(it)]
        x, y = 1200, 215 + k * 345
        vs, lw = 96, 580
    else:
        x, y = 120, 330
        vs, lw = 140, 1000
    lab = wrap(it["label"], "demi", 36, lw)
    sub = wrap(it.get("sub", ""), "regular", 26, lw) if it.get("sub") else []
    h = int(vs * 1.15) + 46 * len(lab) + 36 * len(sub) + 30
    if right:
        panel(d, (x - 40, y - 26, 1840, y + h + 10), alpha=195)
    draw_text(d, (x, y - 10), it["value"], "heavy", vs, GOLD)
    yy = y + int(vs * 1.15)
    for ln in lab:
        draw_text(d, (x, yy), ln, "demi", 36, WHITE); yy += 46
    for ln in sub:
        draw_text(d, (x, yy + 6), ln, "regular", 26, GREY); yy += 36
    return im


def el_caption(it, prog, ctx):
    im, d = layer()
    draw_text(d, (120, 700), it["text"], "demi", 60, WHITE)
    return im


def el_title(it, prog, ctx):
    im, d = layer()
    panel(d, (150, 150, 1770, 820), alpha=175, r=34)
    y = 210
    for ln in wrap(it["title"], "bold", 62, 1440):
        tw = tlen(ln, "bold", 62); draw_text(d, ((W - tw) / 2, y), ln, "bold", 62, WHITE); y += 80
    y += 14
    for ln in wrap(it["subtitle"], "medium", 36, 1400):
        tw = tlen(ln, "medium", 36); draw_text(d, ((W - tw) / 2, y), ln, "medium", 36, TEAL); y += 50
    y += 36
    tw = tlen(it["zh"], "demi", 42); draw_text(d, ((W - tw) / 2, y), it["zh"], "demi", 42, GOLD); y += 90
    tw = tlen(it["foot"], "regular", 30); draw_text(d, ((W - tw) / 2, y), it["foot"], "regular", 30, GREY)
    return im


def card_x(slot, n=3, cw=530, gap=45):
    x0 = (W - (n * cw + (n - 1) * gap)) / 2
    return x0 + slot * (cw + gap), cw


def el_card(it, prog, ctx):
    im, d = layer()
    x, cw = card_x(it["slot"], it.get("n", 3))
    y = 220
    panel(d, (x, y, x + cw, y + 570), alpha=215)
    draw_text(d, (x + 40, y + 36), it["tag"], "bold", 28, TEAL)
    yy = y + 84
    for ln in wrap(it["head"], "bold", 44, cw - 80):
        draw_text(d, (x + 40, yy), ln, "bold", 44, WHITE); yy += 56
    yy += 24
    for b in it["body"]:
        d.ellipse((x + 42, yy + 16, x + 54, yy + 28), fill=GOLD + (255,))
        for j, ln in enumerate(wrap(b, "medium", 32, cw - 120)):
            draw_text(d, (x + 72, yy), ln, "medium", 32, (230, 236, 245)); yy += 42
        yy += 22
    return im


def el_rq(it, prog, ctx):
    im, d = layer()
    y = 200 + it["slot"] * 180
    panel(d, (130, y, 1790, y + 155), alpha=210)
    d.ellipse((160, y + 22, 270, y + 132), fill=TEAL + (255,))
    tw = tlen(it["tag"], "heavy", 34); draw_text(d, (215 - tw / 2, y + 54), it["tag"], "heavy", 34, PANEL)
    draw_text(d, (310, y + 22), it["head"], "bold", 44, WHITE)
    draw_text(d, (310, y + 86), it["body"], "medium", 32, (225, 232, 242))
    return im


def el_banner(it, prog, ctx):
    im, d = layer()
    lines = wrap(it["text"], "demi", 32, 1560)
    h = 40 + 44 * len(lines)
    y = 870 - h
    panel(d, (130, y, 1790, y + h), fill=GOLD, alpha=235, r=22)
    yy = y + 20
    for ln in lines:
        draw_text(d, (170, yy), ln, "demi", 32, PANEL); yy += 44
    return im


def el_timeline(it, prog, ctx):
    im, d = layer()
    ev = it["events"]; n = len(ev)
    x0, x1, y = 200, 1720, 540
    shown = ctx["shown_events"]
    panel(d, (110, 400, 1810, 720), alpha=200)
    last = max([i for i in range(n) if shown[i] > 0], default=-1)
    if last >= 0:
        xe = x0 + (x1 - x0) * last / (n - 1)
        d.line((x0, y, xe, y), fill=TEAL + (255,), width=6)
    for i, e in enumerate(ev):
        a = shown[i]
        if a <= 0: continue
        x = x0 + (x1 - x0) * i / (n - 1)
        al = int(255 * a)
        d.ellipse((x - 16, y - 16, x + 16, y + 16), fill=GOLD + (al,), outline=WHITE + (al,), width=4)
        tw = tlen(e["year"], "heavy", 46)
        draw_text(d, (x - tw / 2, y - 92), e["year"], "heavy", 46, GOLD + (al,))
        yy = y + 40
        for ln in wrap(e["label"], "demi", 28, 210):
            tw = tlen(ln, "demi", 28); draw_text(d, (x - tw / 2, yy), ln, "demi", 28, WHITE + (al,)); yy += 36
    return im


def el_bars(it, prog, ctx):
    im, d = layer()
    x, y, bw = 130, 215, 760
    panel(d, (x - 30, y - 25, x + bw + 230, y + 5 * 118), alpha=190)
    for i, r in enumerate(it["rows"]):
        p = ease((prog - i * 0.25) / 0.8)
        yy = y + i * 118
        draw_text(d, (x, yy), r["label"], "demi", 28, WHITE)
        L = bw * r["value"] / it["max"] * p
        col = GOLD if r.get("hl") else TEAL
        d.rounded_rectangle((x, yy + 44, x + max(L, 8), yy + 86), 10, fill=col + (255,))
        if p > 0.05:
            txt = f"{r.get('show', r['value'])} {it['unit']}"
            draw_text(d, (x + L + 16, yy + 44), txt, "bold", 32, col)
    return im


def el_layers(it, prog, ctx):
    im, d = layer()
    cols = [(120, 220, 210), (70, 180, 200), (40, 140, 190), (150, 160, 175)]
    x0, y0, w, h = 330, 250, 1260, 96
    for i, txt in enumerate(it["layers"]):
        p = ease((prog - i * 0.3) / 0.6)
        if p <= 0: continue
        y = y0 + i * (h + 14) - int((1 - p) * 30)
        d.rounded_rectangle((x0, y, x0 + w, y + h), 20, fill=cols[i] + (int(240 * p),))
        tw = tlen(txt, "bold", 36); draw_text(d, (x0 + (w - tw) / 2, y + 26), txt, "bold", 36, PANEL + (int(255 * p),))
    if prog > 1.2:
        a = int(255 * ease((prog - 1.2) / 0.5))
        tw = tlen(it["note"], "demi", 32); draw_text(d, ((W - tw) / 2, y0 + 4 * (h + 14) + 24), it["note"], "demi", 32, GOLD + (a,))
    return im


def el_stat3(it, prog, ctx):
    im, d = layer()
    t = ctx["t"]
    for i, s in enumerate(it["stats"]):
        a = ease((t - ctx["cue_t"](s["at"])) / 0.5)
        if a <= 0: continue
        x, cw = card_x(i)
        y = 230 + int((1 - a) * 25)
        al = int(255 * a)
        panel(d, (x, y, x + cw, y + 340), alpha=int(215 * a))
        size = 84 if len(s["value"]) < 8 else 60
        tw = tlen(s["value"], "heavy", size)
        draw_text(d, (x + (cw - tw) / 2, y + 50), s["value"], "heavy", size, GOLD + (al,))
        yy = y + 180
        for ln in wrap(s["label"], "demi", 31, cw - 70):
            tw = tlen(ln, "demi", 31); draw_text(d, (x + (cw - tw) / 2, yy), ln, "demi", 31, WHITE + (al,)); yy += 42
    return im


def el_factbox(it, prog, ctx):
    im, d = layer()
    x, y = 120, 220
    panel(d, (x, y, x + 860, y + 100 + 64 * len(it["lines"]) + 40), alpha=200)
    yy = y + 50
    for ln in it["lines"]:
        d.ellipse((x + 44, yy + 18, x + 58, yy + 32), fill=TEAL + (255,))
        draw_text(d, (x + 82, yy), ln, "demi", 38, WHITE); yy += 64
    draw_text(d, (x + 44, yy + 20), it["foot"], "regular", 25, GREY)
    return im


def el_compare(it, prog, ctx):
    im, d = layer()
    x, y, bw = 130, 210, 900
    panel(d, (x - 30, y - 20, x + bw + 230, y + 380), alpha=200)
    draw_text(d, (x, y + 4), it["title"], "bold", 42, WHITE)
    mx = max(it["a"]["value"], it["b"]["value"])
    for i, r in enumerate([it["a"], it["b"]]):
        p = ease((prog - i * 0.6) / 0.9)
        yy = y + 90 + i * 130
        draw_text(d, (x, yy), r["label"], "demi", 30, GREY if i == 0 else WHITE)
        L = bw * r["value"] / mx * p
        col = (150, 160, 175) if i == 0 else GOLD
        d.rounded_rectangle((x, yy + 44, x + max(L, 8), yy + 100), 12, fill=col + (255,))
        if p > 0.05:
            draw_text(d, (x + L + 18, yy + 48), f"{r['value']:.2f}", "heavy", 42, col)
    draw_text(d, (x, y + 330), it["foot"], "regular", 25, GREY)
    return im


def el_note(it, prog, ctx):
    im, d = layer()
    lines = wrap(it["text"], "demi", 32, 1500)
    y = 650
    panel(d, (100, y, 1660, y + 40 + 44 * len(lines)), fill=(20, 70, 80), alpha=215, r=22)
    yy = y + 20
    for ln in lines:
        draw_text(d, (140, yy), ln, "demi", 32, WHITE); yy += 44
    return im


def el_check(it, prog, ctx):
    im, d = layer()
    y = 215 + it["slot"] * 150
    panel(d, (130, y, 1790, y + 125), alpha=210)
    d.ellipse((165, y + 22, 245, y + 102), fill=CORAL + (255,))
    tw = tlen("!", "heavy", 52); draw_text(d, (205 - tw / 2, y + 26), "!", "heavy", 52, WHITE)
    draw_text(d, (290, y + 36), it["text"], "demi", 42, WHITE)
    return im


def el_flow(it, prog, ctx):
    im, d = layer()
    x, cw = card_x(it["slot"])
    y = 210
    panel(d, (x, y, x + cw, y + 300), alpha=215)
    d.rounded_rectangle((x + 36, y + 32, x + 156, y + 82), 25, fill=TEAL + (255,))
    tw = tlen(it["tag"], "heavy", 30); draw_text(d, (x + 96 - tw / 2, y + 38), it["tag"], "heavy", 30, PANEL)
    draw_text(d, (x + 180, y + 34), it["head"], "bold", 38, WHITE)
    yy = y + 120
    for b in it["body"]:
        d.ellipse((x + 42, yy + 16, x + 54, yy + 28), fill=GOLD + (255,))
        draw_text(d, (x + 72, yy), b, "medium", 32, (230, 236, 245)); yy += 54
    # 往下的箭頭
    cx = x + cw / 2
    d.line((cx, y + 310, cx, y + 400), fill=GOLD + (255,), width=6)
    d.polygon([(cx - 16, y + 395), (cx + 16, y + 395), (cx, y + 420)], fill=GOLD + (255,))
    return im


def el_flowout(it, prog, ctx):
    im, d = layer()
    y = 640
    panel(d, (190, y, 1730, y + 130), fill=GOLD, alpha=240, r=26)
    tw = tlen(it["text"], "bold", 40); draw_text(d, ((W - tw) / 2, y + 40), it["text"], "bold", 40, PANEL)
    return im


ELEMENTS = {k[3:]: v for k, v in globals().items() if k.startswith("el_")}
ANIMATED = {"bars", "layers", "compare", "timeline", "stat3"}


# ---------------- 背景 ----------------
_bg = {}


def bg_image(name):
    if name not in _bg:
        cand = [name, os.path.join(BG_DIR, name), os.path.join(BG_DIR, name + ".png"), os.path.join(BG_DIR, name + "_00001_.png")]
        path = next(c for c in cand if os.path.isfile(c))
        im = Image.open(path).convert("RGB")
        im = im.resize((W, int(im.height * W / im.width)), Image.LANCZOS)
        top = (im.height - H) // 2
        _bg[name] = im.crop((0, top, W, top + H))
    return _bg[name]


yy_, xx_ = np.mgrid[0:H, 0:W].astype(np.float32)
VIGNETTE = (1 - 0.45 * np.clip(((xx_ - W / 2) / (W * 0.62)) ** 2 + ((yy_ - H / 2) / (H * 0.62)) ** 2, 0, 1))[..., None]


def bg_frame(name, u, dim, seed):
    """u：0→1 場景進度。緩慢推近 + 平移。"""
    im = bg_image(name)
    s = 1.0 + 0.07 * u
    cw, ch = W / s, H / s
    dx = (W - cw) * (0.5 + 0.35 * math.sin(seed))
    dy = (H - ch) * 0.5
    crop = im.resize((W, H), Image.BICUBIC, box=(dx, dy, dx + cw, dy + ch))
    a = np.asarray(crop).astype(np.float32) * dim * VIGNETTE
    return a


# ---------------- 字幕 ----------------
def draw_subs(img, cue):
    d = ImageDraw.Draw(img)
    en = wrap(cue.get("sub", cue["en"]), "demi", 34, 1700)
    zh = wrap(cue["zh"], "medium", 38, 1700)
    lh_en, lh_zh = 46, 52
    h = len(en) * lh_en + len(zh) * lh_zh + 34
    y0 = H - 28 - h
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    wmax = max([tlen(l, "demi", 34) for l in en] + [tlen(l, "medium", 38) for l in zh])
    od.rounded_rectangle(((W - wmax) / 2 - 36, y0, (W + wmax) / 2 + 36, y0 + h), 18, fill=(0, 0, 0, 150))
    img.alpha_composite(ov)
    d = ImageDraw.Draw(img)
    y = y0 + 16
    for l in en:
        tw = tlen(l, "demi", 34); draw_text(d, ((W - tw) / 2, y), l, "demi", 34, WHITE); y += lh_en
    for l in zh:
        tw = tlen(l, "medium", 38); draw_text(d, ((W - tw) / 2, y), l, "medium", 38, ZH_SUB); y += lh_zh


def srt_time(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# ---------------- 主程式 ----------------
def build(seg, preview=None):
    tm = json.load(open(os.path.join(BUILD_DIR, seg["id"], "timing.json")))
    cues, T = tm["cues"], tm["duration"]
    def cue_t(i):
        return 0.0 if i == 0 else max(0.0, cues[i]["start"] - 0.25)
    scenes = seg["scenes"]
    starts = [cue_t(s["at"]) for s in scenes] + [T]
    XF = 0.7  # 背景交叉淡化
    # 右側統計框的堆疊順序
    right_index = {}
    for sc in scenes:
        k = 0
        for it in sc["items"]:
            if it.get("type") == "stat" and it.get("pos") == "right":
                right_index[id(it)] = k; k += 1
    cache = {}

    def scene_overlay(si, t, fade):
        sc = scenes[si]
        out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for j, it in enumerate(sc["items"]):
            t0 = cue_t(it["at"]) + it.get("delay", 0)
            if si > 0 and it["at"] == sc["at"]:
                t0 = max(t0, starts[si] + 0.3)
            if t < t0: continue
            prog = t - t0
            a = ease(prog / 0.55) * fade
            if a <= 0: continue
            typ = it["type"]
            ctx = {"right_index": right_index, "t": t, "cue_t": cue_t}
            if typ == "timeline":
                seen = {}
                sh = []
                for e in it["events"]:
                    k = seen.get(e["at"], 0); seen[e["at"]] = k + 1
                    sh.append(ease((t - cue_t(e["at"]) - k * 1.2) / 0.5))
                ctx["shown_events"] = sh
                key = (si, j, tuple(round(x, 2) for x in sh))
            elif typ in ANIMATED:
                key = (si, j, round(min(prog, 3.0), 2) if typ != "stat3" else tuple(round(min(1, max(0, (t - cue_t(s["at"])) / 0.5)), 2) for s in it["stats"]))
            else:
                key = (si, j)
            if key not in cache:
                if len(cache) > 400: cache.clear()
                cache[key] = ELEMENTS[typ](it, prog, ctx)
            lay = cache[key]
            if typ not in ("timeline", "stat3"):
                dy = int((1 - ease(prog / 0.55)) * 24)
            else:
                dy = 0
            if a < 0.999:
                al = lay.getchannel("A").point(lambda v, a=a: int(v * a))
                lay = lay.copy(); lay.putalpha(al)
            out.alpha_composite(lay, (0, dy))
        return out

    def frame(t, with_subs):
        si = max(i for i in range(len(scenes)) if starts[i] <= t + 1e-6)
        s0, s1 = starts[si], starts[si + 1]
        u = (t - s0) / max(1e-3, (s1 - s0))
        base = bg_frame(scenes[si]["bg"], u, scenes[si].get("dim", 0.7), si * 1.7)
        # 交叉淡化到上一個場景
        if si > 0 and t - s0 < XF:
            w = ease((t - s0) / XF)
            prev = bg_frame(scenes[si - 1]["bg"], 1.0, scenes[si - 1].get("dim", 0.7), (si - 1) * 1.7)
            base = prev * (1 - w) + base * w
        img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
        # 前一場景的元素淡出
        if si > 0 and t - s0 < 0.45:
            img.alpha_composite(scene_overlay(si - 1, t, 1 - (t - s0) / 0.45))
        fade_out = 1.0
        if si + 1 < len(scenes) and s1 - t < 0.0:
            fade_out = 0
        img.alpha_composite(scene_overlay(si, t, fade_out))
        clean = img.convert("RGB")
        subbed = None
        if with_subs:
            cur = [c for c in cues if c["start"] - 0.05 <= t < c["end"] + 0.2]
            sub = img.copy()
            if cur:
                draw_subs(sub, seg["cues"][cur[-1]["i"]])
            subbed = sub.convert("RGB")
        # 段落頭尾淡入淡出
        g = min(1.0, t / 0.5, (T - t) / 0.6)
        def f(im):
            if g >= 1: return im
            return Image.fromarray((np.asarray(im).astype(np.float32) * max(0, g)).astype(np.uint8))
        return f(clean), (f(subbed) if subbed else None)

    if preview is not None:
        c, s = frame(preview[0], True)
        s.save(preview[1]); return

    os.makedirs(OUT_DIR, exist_ok=True)
    base = os.path.join(OUT_DIR, seg["id"])
    wav = os.path.join(BUILD_DIR, seg["id"], "narration.wav")
    def enc(path):
        return subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                                 "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                                 "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", path], stdin=subprocess.PIPE)
    p1, p2 = enc(base + "_nosub.mp4"), enc(base + "_sub.mp4")
    N = int(round(T * FPS))
    for i in range(N):
        c, s = frame(i / FPS, True)
        p1.stdin.write(c.tobytes()); p2.stdin.write(s.tobytes())
    p1.stdin.close(); p2.stdin.close(); p1.wait(); p2.wait()
    # 字幕檔
    for kind in ("en", "zh", "bi"):
        with open(f"{base}_{kind}.srt", "w") as fh:
            for n, c in enumerate(cues, 1):
                cc = seg["cues"][c["i"]]
                txt = {"en": cc.get("sub", cc["en"]), "zh": cc["zh"], "bi": cc.get("sub", cc["en"]) + "\n" + cc["zh"]}[kind]
                fh.write(f"{n}\n{srt_time(c['start'])} --> {srt_time(c['end'] + 0.2)}\n{txt}\n\n")
    print(seg["id"], f"{T:.1f}s", "->", base + "_sub.mp4", flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    proj = os.path.abspath(args.pop(0))
    base = os.path.dirname(proj)
    cfg = json.load(open(proj))
    name = cfg.get("name", "narrated")
    BG_DIR = os.path.join(base, os.path.expanduser(cfg.get("backgrounds_dir", "backgrounds")))
    OUT_DIR = os.path.join(base, os.path.expanduser(cfg.get("output_dir", os.path.join(OUTPUT, "videos", name))))
    BUILD_DIR = os.path.join(base, os.path.expanduser(cfg.get("build_dir", "build")))
    preview = None
    if "--preview" in args:
        k = args.index("--preview"); preview = (float(args[k + 1]), args[k + 2]); args = args[:k] + args[k + 3:]
    for seg in cfg["segments"]:
        if args and seg["id"] not in args: continue
        build(seg, preview)
