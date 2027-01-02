# storyfilm：對話故事短片（3D 動畫電影風、對嘴、學習小卡、字幕）

一集＝一個資料夾＋一份 `story.py`（台詞、分鏡提示詞、角色聲音、小卡全部寫在裡面）。複製 [example_story.py](example_story.py) 改。
2027-01-01 使用者看過試片的對嘴和畫風後認可（「很自然了」）；2027-01-02 再看一次：「火焰、眨眼、嘴形等都很棒，就這個方向」。範例就是那一集，教學內容已改到 B1（約 PTE 43–58）、片長 5 分鐘內。

```bash
F="$HOME/ai-studio/comfyui/.venv/bin/python $HOME/ai-studio/tools/video/storyfilm/film.py <資料夾>"
```

| 順序 | 指令 | 說明 |
|---|---|---|
| 1 | `times` | 片長、字數、每張小卡的時間、還缺哪些圖 |
| 2 | `images` | 寫 `img.json`；用 `gen-batch.py` 畫完再跑一次，把圖收進 `shots/` |
| 2b | `fire` | 有壁爐的圖填好 `FIRE` 後跑：切圖並寫 `fire.json`；用 `gen-wan-i2v.py fire.json` 做完再跑一次，收進 `fire/` |
| 3 | `voices` | 寫 `vox.json`；`AI_OUTPUT=<資料夾>` 跑 `gen-voice-vox.py`，存到 `voice/lines/` |
| 4 | `prep` | 對每個音的時間、抓臉；**一定要看 `build/faces.jpg`** |
| 5 | `mix` | 說話時配樂自動壓低，-14 LUFS；同時寫中英字幕 |
| 6 | `sheet 圖.jpg 秒 秒…` | 抽幾格檢查 |
| 7 | `all 成片.mp4` | 5 段同時算，用 `tools/heavy.py` 包起來排隊 |
| 8 | `meta`、`heard` | shorts-pilot 品管要的資料；`heard` 從成片逐句聽寫（54 句約 21 秒） |

- **直式短片**（1080×1920）：在集資料夾開 `short/`，把 `shots fire voice music` 連結進來，複製 [example_short.py](example_short.py) 成 `short/story.py`，同一組指令照跑（圖、火、配音都沿用，只錄新台詞）。
  `VERTICAL=True` 打開直式；`CROP` 每張圖裁切的中心（0–1）；`HOOK` 開頭大字；`SCREENS` 可放 `big` 大字和 `count` 倒數；`stack` 把兩張特寫上下並排（中心和取景寬寫在 `STACK`），`quotes` 把兩個人的話各放在自己那一格下緣，`cy` 是倒數的高度（1200 以下＝放字幕區，倒數時會收掉字幕）；`CARD_Y` 小卡高度（預設在上方，臉在上方的圖要往下移，840 剛好在胸口）；`LEAD_IN` 開頭留白。下方 30% 留給 YouTube 按鈕，不放字。
- **小卡欄位**：`k`（word／phrase／grammar／tense／sound／fix）、`head`（`*星號*`＝上色）、`note`、`ex`、`hi`（字幕裡一起變色）、`left`、`line`（時間軸）、`gse`（文法在 GSE Teacher Toolkit 查到的分數，只記錄、不顯示）。`THEME`、`LEVEL` 也會寫進 `meta`。
- **配音要一致**：同一句錄 5–6 個種子（`gen-voice-vox.py` 換 `seed`），挑音高離那個人平常 1.5 個半音以內、每分鐘 180 字以下的；挑不到就用 `PITCH`（升降半音）、`PACE`（再放慢，乘在 `SLOW` 上）微調。
- **台詞定稿前先請「英文老師」挑錯**：第一集改到第四版才抓到一個漏洞：她說「茶涼了」，偵探卻拿「沒有熱氣」當證據。改成「還很燙」才是謊話。越早抓，要重錄、重算的越少。
- 配音檔用台詞命名：改一個字就會自動重錄，中間插句不會配錯。
- 圖名開頭決定是誰的臉（`FACES`）；名字像但沒有臉的圖（例如 `finch_cup`）列進 `NOFACE`。
- 臉抓錯：在圖旁邊放 `<圖名>.hint.json`，寫法見 `../talkface/`；試片 13 張臉有 5 張需要。
- **誰說話就拍誰**：每句台詞的圖裡都要看得到說話的人，而且嘴會動。對方的臉配別人的聲音，觀眾會以為對嘴壞了（2027-01-01 使用者反映）。
- **兩個人同一個畫面**：`DUO={"圖名":{"V":(x,y,邊長),"O":(…)}}`，`prep` 會把每張臉切下來放大成 `shots/圖名@V.png` 各自對嘴。側臉自動抓不準，要寫 hint（`eyes` 只寫看得見的那一隻，加 `head`、`neck`）；鏡頭用 `CAM` 推近到臉夠大，遠景的嘴動了也看不出來。
- **壁爐的火**：`FIRE={"圖名":{"box":(x,y,邊長),"at":(中心x,y,半寬,半高),"keep":[(x,y,半寬,半高)]}}`。`fire` 指令切圖、`gen-wan-i2v.py` 做 512×512、81 格的燃燒影片（約 2 分鐘一段），存成 `fire/圖名.mp4`；**每一張看得到火的圖都要做**，漏一張就會一場會燒、一場不動；程式自動對色、羽化、首尾相接，只蓋住火的範圍，人物不動。`keep` 是擋在火前面的茶壺、杯子。影片檔還沒做時會退回 `FX` 的 flame（只是把靜止的火扭一扭，使用者評「很不行」，只當預覽）。
- 火焰（預覽用）、熱氣、窗外雪、遠景人物晃動寫在 `FX`，座標是原圖 1920×1088 的像素，看過圖再填。
- `nora`、`documentary_male` 是 `~/ai-studio/voices/` 裡的聲音檔，不在 repo；換機器時用 `gen-voice-vox.py` 照描述重做一個。
