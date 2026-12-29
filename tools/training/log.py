#!/usr/bin/env python3
"""訓練紀錄：每次練習的分數、落差、教訓都記在同一份檔，開工前先看「這類題材以前錯在哪」。
AI 工作室和 shorts-pilot（每天自動做新場景）共用同一份，兩邊學到的東西才會加在一起。

檔案：skill/local-media-studio/training-log.jsonl（一行一筆，跟著 skill 走，所以 MacBook 也有）
用法（系統 python3）：
  python3 -I log.py brief <類型>          開工前看：重複的落差有沒有變少、怎麼解過、最近幾次、首輪平均
  python3 -I log.py gap <落差> [類型]      卡在某個落差時看：以前每一次怎麼解的（不會被最近的紀錄洗掉）
  python3 -I log.py add '<JSON>'          收工記一筆（或給 .json 檔）
  python3 -I log.py tags                  落差標籤清單

一筆的欄位：
  kind   類型：blender-scene、image、video、music、sfx、voice、3d-model、game-video
  name   題材或場景代號
  by     誰做的：studio（AI 工作室）或 shorts-pilot
  scores 獨立評審每輪分數 [40, 50, 55]；沒請評審就 []
  gaps   落差標籤（從 tags 裡選；真的沒有合適的才在 TAGS 加新的）
  result approved（使用者認可）、passed（自動關卡過）、failed、trial（等使用者看）
  lesson 一句話：下次怎麼做；細節寫進對應的 references，不要塞在這裡
  user   使用者原話（有才寫）
分數是評審給的進度參考，不能代替使用者評分。同一個標籤第 3 次出現，就要做成自動檢查或改進範本，不要只再寫一條文字。
不寫：頻道／影片 ID、信箱、電腦路徑、主機名稱（這份會公開）。
"""
import collections
import datetime as dt
import json
import os
import re
import sys

PATH = os.environ.get("TRAINING_LOG") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "skill", "local-media-studio", "training-log.jsonl")
KINDS = ["blender-scene", "image", "video", "music", "sfx", "voice", "3d-model", "game-video"]
RESULTS = ["approved", "passed", "failed", "trial"]
TAGS = {
    "構圖": "太緊、太空、主體出畫或太小", "曝光": "過曝、太暗、燈光搶戲", "材質": "雜訊、塑膠感、反射不對",
    "穿模": "零件插進別的零件、浮空", "閃爍": "共面閃爍、忽明忽滅", "頓動": "掉格、卡住、不順",
    "看不懂": "機構或故事不清楚、少了運作細節", "接縫": "循環頭尾接不起來", "變形": "主體走樣、手腳錯亂",
    "漂移": "顏色或畫風跑掉", "比較不公平": "一次變了兩個以上的條件", "配樂": "斷點、忽大忽小、不搭",
    "音效": "沒對到動作、缺環境音", "配音": "唸錯、被聽錯、太長、忽高忽低", "重複": "跟以前的片太像", "文字": "錯字、亂碼、假字",
}
# 已經有自動檢查的落差
AUTO = {"穿模": "tools/3d/scenes/clip_check.py（送評審前跑，scenes.json 要寫 clip）", "閃爍": "tools/3d/scenes/zfight_check.py（正式渲染前自動跑）", "配樂": "tools/audio/music_qc.py（不過會自動重生）",
        "配音": "shorts-pilot 品管的聽寫比對；tools/audio/voice_steady.py（音高，shorts-pilot 會自動重錄）", "頓動": "shorts-pilot 品管的停格、60 格檢查",
        "漂移": "tools/video/i2v_drift.py",
        "構圖": "tools/3d/scenes/framing_check.py（送評審前跑，scenes.json 要寫 framing）",
        "曝光": "tools/3d/scenes/framing_check.py（送評審前跑，查死白像素）"}
# 程式判斷不了、已經改進範本或流程的落差：做之前照這裡，不用再另外寫一條
FIXED = {"看不懂": "new-scene 技能 §3「先排好這三件」＋評審先盲看（不給說明，請他講出誰推誰、結果是什麼，講錯就是沒過）",
         "材質": "tools/3d/scenes/_craft.py 的 panels、rivets、finish（三層細節、倒角磨損、粗糙度變化）"}
PRIVATE = re.compile(r"/Users/|/home/|[\w.+-]+@[\w-]+\.\w+|\b\d{1,3}(?:\.\d{1,3}){3}\b|\.local\b|\bUC[\w-]{22}\b")


def load():
    if not os.path.exists(PATH):
        return []
    with open(PATH, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def check(e):
    err = []
    for k in ("kind", "name", "by", "scores", "gaps", "result", "lesson"):
        if k not in e:
            err.append(f"少了 {k}")
    if e.get("kind") not in KINDS:
        err.append(f"kind 要是 {KINDS}")
    if e.get("by") not in ("studio", "shorts-pilot"):
        err.append("by 要是 studio 或 shorts-pilot")
    if e.get("result") not in RESULTS:
        err.append(f"result 要是 {RESULTS}")
    if e.get("result") == "approved" and not e.get("user"):
        err.append("approved 要附 user（使用者原話）；沒有就寫 passed 或 trial")
    if not isinstance(e.get("scores"), list) or not all(isinstance(x, (int, float)) and 0 <= x <= 100 for x in e.get("scores") or []):
        err.append("scores 要是 0–100 的數字清單")
    err += [f"沒有這個標籤：{t}（看 tags）" for t in e.get("gaps") or [] if t not in TAGS]
    if PRIVATE.search(json.dumps(e, ensure_ascii=False)):
        err.append("裡面有路徑、信箱、IP 或頻道 ID：這份會公開，拿掉再記")
    return err


def add(arg):
    if os.path.exists(arg):
        with open(arg, encoding="utf-8") as f:
            arg = f.read()
    e = {"date": dt.date.today().isoformat(), **json.loads(arg)}
    err = check(e)
    if err:
        raise SystemExit("沒記：\n- " + "\n- ".join(err))
    if any(x["name"] == e["name"] and x["date"] == e["date"] and x["scores"] == e["scores"] and x["lesson"] == e["lesson"] for x in load()):
        raise SystemExit("這筆已經記過了")
    with open(PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("已記：", e["name"])
    repeat(e["kind"])


def repeat(kind):
    rows = [e for e in load() if e["kind"] == kind]
    n = collections.Counter(t for e in rows for t in e["gaps"])
    h = len(rows) // 2
    for t, c in n.most_common():
        if c < 2:
            continue
        line = f"- {t} 出現 {c} 次（{TAGS[t]}）"
        if h >= 5:      # 前後半各至少 5 筆才看得出趨勢
            a, b = (round(100 * sum(t in e["gaps"] for e in part) / len(part)) for part in (rows[:h], rows[h:]))
            line += f"；前半 {a}% → 後半 {b}%" + ("（還是常被挑出來，優先處理）" if b >= a and b >= 30 else "")
        if t in AUTO:
            line += f"；自動檢查：{AUTO[t]}"
        elif t in FIXED:
            line += f"；做法：{FIXED[t]}"
        elif c >= 3:
            line += "；**第 3 次了：要做成自動檢查或改範本**"
        print(line)


def gap(tag, kind=None):
    if tag not in TAGS:
        raise SystemExit("沒有這個標籤，看 tags")
    rows = [e for e in load() if tag in e["gaps"] and kind in (None, e["kind"])]
    print(f"# {tag}：{len(rows)} 筆，分數進步最多的排前面")
    up = lambda e: max(e["scores"]) - e["scores"][0] if e["scores"] else 0
    for e in sorted(rows, key=up, reverse=True):
        print(f"- {e['date']} {e['name']}（{e['kind']}，{up(e):+g} 分）{e['lesson']}")


def brief(kind):
    if kind not in KINDS:
        raise SystemExit(f"類型要是 {KINDS}")
    rows = [e for e in load() if e["kind"] == kind]
    if not rows:
        print("這個類型還沒有紀錄")
        return
    print(f"# {kind}：{len(rows)} 筆\n\n## 重複出現的落差（開工前先避開）")
    repeat(kind)
    top = [t for t, c in collections.Counter(t for e in rows for t in e["gaps"]).most_common() if c >= 3 and t not in AUTO][:2]
    if top:
        print("\n看以前怎麼解的：" + "、".join(f"`log.py gap {t} {kind}`" for t in top))
    print("\n## 最近 8 次")
    for e in rows[-8:][::-1]:
        s = "→".join(f"{x:g}" for x in e["scores"]) or "沒請評審"
        print(f"- {e['date']} {e['name']}（{e['by']}，{s}，{e['result']}）{e['lesson']}")
    first = [e["scores"][0] for e in rows if e["scores"]]
    if len(first) >= 6:
        h = len(first) // 2
        a, b = sum(first[:h]) / h, sum(first[h:]) / (len(first) - h)
        print(f"\n首輪平均：前半 {a:.0f} 分 → 後半 {b:.0f} 分（首輪就高＝教訓真的有用上；評審不同次會有誤差）")
    else:
        print(f"\n有評審分數的只有 {len(first)} 筆，滿 6 筆才比較得出有沒有進步")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "add":
        add(a[1])
    elif len(a) == 2 and a[0] == "brief":
        brief(a[1])
    elif len(a) in (2, 3) and a[0] == "gap":
        gap(*a[1:])
    elif a[:1] == ["tags"]:
        for t, d in TAGS.items():
            print(f"{t}：{d}" + (f"［自動檢查：{AUTO[t]}］" if t in AUTO else f"［做法：{FIXED[t]}］" if t in FIXED else ""))
    else:
        raise SystemExit(__doc__)
