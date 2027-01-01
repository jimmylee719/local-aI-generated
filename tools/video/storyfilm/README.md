# storyfilm：對話故事短片（3D 動畫電影風、對嘴、學習小卡、字幕）

一集＝一個資料夾＋一份 `story.py`（台詞、分鏡提示詞、角色聲音、小卡全部寫在裡面）。複製 [example_story.py](example_story.py) 改。
2027-01-01 使用者看過試片的對嘴和畫風後認可（「很自然了」）；範例就是那支試片，用這個工具重算，時間軸和字幕和原版完全相同。

```bash
F="$HOME/ai-studio/comfyui/.venv/bin/python $HOME/ai-studio/tools/video/storyfilm/film.py <資料夾>"
```

| 順序 | 指令 | 說明 |
|---|---|---|
| 1 | `times` | 片長、字數、每張小卡的時間、還缺哪些圖 |
| 2 | `images` | 寫 `img.json`；用 `gen-batch.py` 畫完再跑一次，把圖收進 `shots/` |
| 3 | `voices` | 寫 `vox.json`；`AI_OUTPUT=<資料夾>` 跑 `gen-voice-vox.py`，存到 `voice/lines/` |
| 4 | `prep` | 對每個音的時間、抓臉；**一定要看 `build/faces.jpg`** |
| 5 | `mix` | 說話時配樂自動壓低，-14 LUFS；同時寫中英字幕 |
| 6 | `sheet 圖.jpg 秒 秒…` | 抽幾格檢查 |
| 7 | `all 成片.mp4` | 5 段同時算，用 `tools/heavy.py` 包起來排隊 |
| 8 | `meta`、`heard` | shorts-pilot 品管要的資料；`heard` 從成片逐句聽寫（54 句約 21 秒） |

- 配音檔用台詞命名：改一個字就會自動重錄，中間插句不會配錯。
- 圖名開頭決定是誰的臉（`FACES`）；名字像但沒有臉的圖（例如 `finch_cup`）列進 `NOFACE`。
- 臉抓錯：在圖旁邊放 `<圖名>.hint.json`，寫法見 `../talkface/`；試片 13 張臉有 5 張需要。
- 火焰、熱氣、窗外雪、遠景人物晃動寫在 `FX`，座標是原圖 1920×1088 的像素，看過圖再填。
- `nora`、`documentary_male` 是 `~/ai-studio/voices/` 裡的聲音檔，不在 repo；換機器時用 `gen-voice-vox.py` 照描述重做一個。
