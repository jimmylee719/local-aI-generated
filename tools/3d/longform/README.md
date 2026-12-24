# 3D 比較長片的製作範本（16:9、1080p60）

「繞地球一圈」（2026-12-24，使用者認可方向）的製作檔。每支新片先把整個資料夾複製到自己的工作資料夾再改，**不要在這裡直接改**。

| 檔案 | 做什麼 | 每支要改 |
|---|---|---|
| `script.py` | 選手清單：代號、名稱、數值、畫面字、旁白；`lap()` 換算比較尺 | 全部 |
| `audio.py` | 旁白（Qwen3-TTS Ryan）＋配樂（ACE-Step），透過 shorts-pilot 的 studio 模組拿鎖 | 配樂描述、長度 |
| `sfx.py` | 音效軌 | 動作點 |
| `comp.py` | 疊字卡、尺、字幕，接成影片；`comp.py x.png --at 秒` 看單格 | `KIND`、`NUM`、尺的刻度、片尾字 |
| `cover_beam.py <地球格> <輸出>` | 封面用：把影片裡的地球補乾淨、加一道繞地球的光束 | 位置、角度 |
| `final.sh <工作資料夾>` | 三段平行合成 → 混音（旁白 −15、配樂 −24 並讓位、總 −14 LUFS）→ 成片 | 通常不用 |

場景腳本在 `tools/3d/scenes/world_cmp_speed_lap.py`；精細模型與步態用 `tools/3d/scenes/_craft.py`、`craft_animals.py`、`craft_station.py`。
