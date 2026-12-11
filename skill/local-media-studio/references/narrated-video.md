# 旁白影片、AI 配音、雙語字幕

## 流程

1. **先寫腳本給使用者審**：依內容分 5–8 段，每段一個重點；英文旁白、繁中翻譯、每段畫面規劃。數字、圖表只用使用者提供的資料，不自己補。未公開資料（例如合作廠商內部數據）先問能不能放。
2. 腳本確認後寫 `project.json`（範例 `examples/narrated-video/project.json`）。
3. `tts.py` → 量總長，超過目標就改稿（刪字、合併短句），不要只靠加速。
4. 背景圖用 `gen-batch.py` 生（1920×1088、留左側空白給文字，見下方提示詞），檔名對到 scene 的 `bg`。
5. `render.py project.json 段落id --preview 秒數 out.png` 先看幾格版面，再全部渲染。
6. `concat.py` 接成完整版。**改版重做時把 `output_dir` 換成新資料夾（例如 `.../v2`）**，不要覆蓋已交付的版本。交付：有字幕版、無字幕版、en／zh／bi 三種 srt，加一支 720p 預覽傳給使用者。

## project.json

```json
{"name": "my-video", "voice": "am_michael", "speed": 1.0, "gap": 0.25,
 "backgrounds_dir": "~/Desktop/AI素材/images/my-video/backgrounds",
 "output_dir": "~/Desktop/AI素材/videos/my-video", "build_dir": "build",
 "segments": [{"id": "seg1", "tail": 1.5,
   "cues": [{"en": "英文字幕＝旁白", "zh": "繁中字幕", "tts": "（選填）實際念法", "sub": "（選填）英文字幕若要和念法不同"}],
   "scenes": [{"at": 0, "bg": "bg_heart", "dim": 0.7, "items": [{"at": 0, "type": "heading", "text": "1.1  Background"}]}]}]}
```

- `at` 是句子編號：場景或元素在第幾句開始時出現；同一句裡要錯開用 `"delay": 秒數`。
- 換場景時背景交叉淡化、舊元素淡出。每段頭尾自動淡入淡出。
- 元素類型與主要欄位：
  - `heading`(text)、`caption`(text)、`title`(title, subtitle, zh, foot)
  - `stat`(value, label, sub, pos: "right" 會自動往下堆疊)、`stat3`(stats: [{at, value, label}])
  - `card`(slot, n, tag, head, body[])、`rq`(slot, tag, head, body)、`flow`(slot, tag, head, body[]) + `flowout`(text)
  - `banner`(text)、`note`(text)、`check`(slot, text)、`factbox`(lines[], foot)
  - `timeline`(events: [{at, year, label}])、`bars`(unit, max, rows: [{label, value, show, hl}])、`compare`(title, a, b, foot)、`layers`(layers[], note)
- 內容區在 y < 880，下方留給字幕。

## 配音（Kokoro-82M）

- 男聲 `am_michael`（預設）、`am_fenrir`；女聲 `af_heart`、`af_bella`。約 4 倍即時速度。
- 發音修正寫在 `tts`：縮寫拆字母（"R Q one"、"T F D A"、"O C T"），小數念出來（"1 point 3 0"），特殊名詞用音標 `[Xience](/zˈIəns/)`。字幕仍用 `en`（或 `sub`）。
- 字典外的字靠 espeak-ng（`PHONEMIZER_ESPEAK_LIBRARY=/opt/homebrew/lib/libespeak-ng.dylib`）。
- 速度參考：每分鐘約 150 字；5 分鐘的影片約 650 個英文字。
- Claude 聽不到聲音：配音後用 `tools/ears/listen.py transcribe build/<段>/narration.wav --lang en` 轉回文字跟腳本比對，聽錯的字就是發音問題（實測 Xience 被聽成 Zion's、Supraflex 聽成 Superflex）。最後仍請使用者確認專有名詞。

## 字幕

- 字幕跟著每句的真實時間（tts 時算好），英文在上（白色 Avenir Next Demi Bold 34px）、繁中在下（淡黃 PingFang TC 38px），半透明黑色圓角底框。
- 已有影片加字幕：`tools/subtitles/burn_subs.py in.mp4 out.mp4 --en en.srt --zh zh.srt`（或 `--bi`；`--soft` 做成可開關字幕軌）。口白自動聽打、雙語做法見 `subtitles.md`。

## 背景插畫提示詞（醫學、科技類實測可用）

`Cinematic scientific medical 3D illustration, deep navy blue background, soft volumetric light, glowing red and teal accents, high detail, clean composition with empty space on the left side, <主題>`
