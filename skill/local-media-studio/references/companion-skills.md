# 搭配的其他 skill：誰負責什麼

**整理日期：2026-12-14**。本工具包負責「本機生成」；下面這些另外安裝的 skill 各有專長，照表分工。
沒安裝的就跳過，用本工具包自己的做法，並如實說明。

## 本機、可直接用（不必問）

| skill | 負責 | 什麼時候用 | 注意 |
|---|---|---|---|
| **earshot**（MIT） | ① 秒出音效：UI 音（點擊、成功、錯誤、通知）、腳步、門、水、火、雨、街道、動物、8-bit、鼓；可無縫循環的環境底噪 ② 「聽」音訊：描述、比對、挑最佳片段、判斷真實錄音或合成、影片聲音時間軸與同步、混音評分 | 一般音效先用它（約 2 秒／個，不載入模型）；它說「makes no X」或要奇幻／特殊聲音時，才用 §5 的 MOSS-SoundEffect | 寫實聲音是公有領域錄音的新版本，可商用免標示。只有 3 段短音樂、不會說話唱歌。聆聽功能要另裝（見下） |
| **ffmpeg-skill** | 剪接、橫轉直、Shorts 逐字字幕、壓背景音、各平台匯出與檢查 | 見 SKILL.md §7d | — |
| **remotion-best-practices／remotion-create** | 用程式做的動態圖文影片（數據動畫、片頭、產品介紹） | 需要精準排版、文字動畫、可重複套版的影片 | 要 Node.js；畫面中的文字比 AI 影片可靠 |
| **blender-*** | 3D 場景、渲染、動畫、影片剪輯（VSE） | TripoSR 出的 .glb 要修、要打光渲染、要做轉台動畫 | 要先開 Blender |
| **art-consistency** | 同一角色、同一畫風跨多張／多集不走樣的檢查清單 | 系列插畫、角色立繪、繪本、連續短片 | 只是方法，生圖仍用 §3 |
| **canvas-design** | 海報、單張設計稿（PNG／PDF） | 要排版設計感、文字多的單張圖 | 中文字仍照 `chinese-text.md` 用字型疊 |

### earshot 常用指令

```bash
earshot make "a soft success sound for a finance app" -o success.ogg     # 一個音效；讀第一行是否 clean
earshot make "footsteps on snow, 4 seconds" -o snow.wav                  # 會自動排成走路節奏
earshot make "campfire crackling, 30 seconds" -o fire.wav               # 環境底噪，預設就做成無縫循環（--no-loop 關掉）
earshot make --set ui --theme soft -o ui/                                # 一整組 17 個 UI 音；set: ui/game/arcade/film；theme: soft/glass/wood/felt/tine/metal/electric/digital/retro
earshot build "WORDS" -o x.wav --part "..." --part "..."                 # 目錄沒有時用錄音零件組合
```

2026-12-14 實測（本機）：成功音約 2 秒做完、雪地腳步 4 秒、營火 20 秒無縫循環、soft 主題 UI 音 17 個都 clean；「龍吼」目錄沒有，給的是獅吼並提示 `--recipe dragon_roar` 草稿 → 這類奇幻聲音改用 MOSS-SoundEffect。

### earshot 的「耳朵」（聆聽功能，**目前未安裝**）

裝了之後 Claude 能用數字判斷聲音（不再只能說「請你聽」）：
`describe`（聽起來像什麼）、`rank`／`find`（從一堆檔案或一段長錄音挑最符合描述的片段）、`realness`（真錄音或合成）、
`timeline`／`sheet`（影片聲音事件時間軸、與畫面同步、出一張標註圖）、`critique`（對照專業影片的響度與混音評分）、`ab`（兩版比較）。

安裝需要使用者同意（會下載約 1.1GB、佔約 2.2GB，**其中 AST 是 BSD-3-Clause，不在 Apache／MIT 名單內**，只用來分析、不產生素材）：
```bash
~/.local/share/earshot/venv/bin/pip install "torch>=2.6" "transformers>=4.40" "mcp>=2"
earshot doctor --load
```
- CLAP：laion/larger_clap_general（Apache-2.0）
- AST：MIT/ast-finetuned-audioset-10-10-0.4593（BSD-3-Clause）
- `earshot llm` 會把音訊上傳到 Google Gemini：**不要用**（違反本機原則），除非使用者明確同意。

## 雲端或付費（預設不用；使用者指名才用，並先說明資料會離開這台電腦、可能要付費）

| skill／連接器 | 內容 |
|---|---|
| video、image、sprite-gen | 主要導向 Veo、Sora、Runway、Flux API、GPT／Grok 等雲端服務 |
| real-sound | 從 Freesound 等網站找授權錄音做影片配樂（要上網下載，每個檔案都要查授權並記在 CREDITS） |
| vidIQ、ElevenLabs、Runway、HeyGen／HyperFrames、Descript、OpusClip、Canva 連接器 | 雲端生成或剪輯，多半扣點數 |

## 發佈前的文案與包裝（純文字，不生成素材，可直接用）

| skill | 用途 |
|---|---|
| yt-package | 標題＋縮圖文字一起寫並檢查長度、重複 |
| yt-chapters | 用字幕檔產生合規的 YouTube 章節（可接 `listen.py transcribe --subs` 的 srt） |
| yt-shorts、yt-edit | 從逐字稿找可剪成 Shorts 的段落、列出要剪掉的停頓與重拍 |
| yt-script、yt-seo、yt-plan、yt-retention、yt-audit | 腳本、SEO、排程、留存分析、頻道健檢 |
| ig-reel、ig-caption、ig-carousel、ig-story 等 | Instagram 腳本、文案、輪播、限動 |

這些 skill 都不會自動發佈：寫好交給使用者，由使用者決定上傳。
