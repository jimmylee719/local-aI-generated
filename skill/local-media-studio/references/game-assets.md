# 遊戲素材：先規劃，再分給各管線

做遊戲美術或遊戲聲音時先讀這份（2026-12-14 由舊的 game-asset-studio skill 併入）。生成、規則、速度一律照 SKILL.md。

## 1. 先列素材清單（和使用者確認後才開始生）

| 欄位 | 內容 |
|---|---|
| 類型 | 角色、方向圖、頭像、道具、地板磚、UI 圖示、卡牌、背景、封面、BGM、音效、3D 道具 |
| 數量與變化 | 幾個角色 × 幾個方向 × 幾個動作；音效每種要幾個版本（重複動作建議 3–5 個） |
| 規格 | 生成尺寸（16 的倍數，常用 1024²）、遊戲內尺寸（例如 64px、72px webp）、是否要透明背景 |
| 命名 | `角色_動作_方向_01`，新版本加 `_v2`，不覆蓋 |
| 共用畫風 | 一段固定的 `style` 字串＋固定 seed（例如 1001、2002），整個專案共用 |

大量素材用一支 `make_jobs.py` 產生工作檔（角色、畫風、方向寫成常數），改提示詞只改一處。
工作檔與腳本放 `STUDIO/projects/<專案>/`，成品在 `AI_OUTPUT/<root>/`。

## 2. 交給哪條管線

| 素材 | 去哪 | 遊戲專用提醒 |
|---|---|---|
| 角色、道具、地板磚、背景、封面 | §3 圖片＋`image-prompts.md`（俯視方向圖、頭像、地板磚、道具的寫法） | 不要寫 "game box art"、"... league" 這類字，會冒出標題字和盒子 |
| 背面、固定朝向 | §3 ControlNet＋`tools/images/poses.py` 畫骨架 | 左側方向用水平翻轉，不另外生 |
| 系列角色不走樣 | `companion-skills.md` → art-consistency | 同角色同 seed、同 style 字串 |
| 圖上的字（標題、卡牌數值） | `chinese-text.md` | 一律後製疊字，不讓模型寫 |
| BGM、戰鬥曲、迴圈音樂 | §4 音樂＋`audio.md`（迴圈 BGM 做法） | — |
| UI 音、金幣、8-bit、重複動作音、環境底噪 | §5 earshot：`earshot make --set game -o 資料夾/`（set：ui／game／arcade） | 約 2 秒一個 |
| 照描述的特定音效（怪物吼叫、厚重門、特殊材質腳步） | §5 MOSS-SoundEffect | 2026-12-14 評分：特定描述 MOSS 較符合 |
| 3D 道具 .glb | Blender 程式建模（`blender.md`＋blender-* skill） | 匯出後照 `blender.md` 的慣例驗收 |
| 像素風 | 先生高解析，再縮圖＋減色；可參考 pixel-art skill | — |
| 網頁遊戲的小插圖（卡牌、頭像、圖示） | §3，縮成 72px webp；程式框架見 pixel-web-game skill | — |

## 3. 驗收（遊戲素材額外要看的）

照 SKILL.md §8，再加上：
- 方向圖：每個方向是否真的朝那邊、背面有沒有被畫回正面。
- 同一角色在所有圖的髮色、服裝、比例一致（總覽圖：`tools/images/contact_sheet.py`）。
- 要去背的素材背景是否乾淨；縮到遊戲內尺寸後還看得清楚。
- 音效：`earshot ab` 選版本、`tools/audio/audio_check.py` 看破音；最後請使用者實際聽。
