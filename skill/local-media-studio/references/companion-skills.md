# 搭配的其他 skill：誰負責什麼

**整理日期：2026-12-14**。本工具包負責「本機生成」；下面這些另外安裝的 skill 各有專長，照表分工。
沒安裝的就跳過，用本工具包自己的做法，並如實說明。

## 本機、可直接用（不必問）

| skill | 負責 | 什麼時候用 | 注意 |
|---|---|---|---|
| **earshot**（MIT） | ① 秒出音效：UI 音（點擊、成功、錯誤、通知）、腳步、門、水、火、雨、街道、動物、8-bit、鼓；可無縫循環的環境底噪 ② 「聽」音訊：描述、比對、挑最佳片段、判斷真實錄音或合成、影片聲音時間軸與同步、混音評分 | UI 音整組、可無縫循環的環境底噪（營火、雨、海浪）、遊戲裡要很多版本的重複音（腳步、金幣）、先放佔位音時用它（約 2 秒／個）；要「照描述」的特定音效用 §5 的 MOSS（實測見下） | 寫實聲音是公有領域錄音的新版本，可商用免標示。只有 3 段短音樂、不會說話唱歌。聆聽功能要另裝（見下） |
| **ffmpeg-skill** | 剪接、橫轉直、Shorts 逐字字幕、壓背景音、各平台匯出與檢查 | 見 SKILL.md §7d | — |
| **remotion-best-practices／remotion-create** | 用程式做的動態圖文影片（數據動畫、片頭、產品介紹） | 需要精準排版、文字動畫、可重複套版的影片 | 要 Node.js；畫面中的文字比 AI 影片可靠 |
| **blender-*** | 3D 場景、渲染、動畫、影片剪輯（VSE） | TripoSR 出的 .glb 要修模型、細調材質 | 要先開 Blender。單純轉台／環繞出片用 studio 自己的 `tools/3d/blender_shot.py`（不用開 Blender） |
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

**2026-12-14 實測：同樣 5 個描述，earshot 與 MOSS 各做一份，用 earshot 的耳朵評分**

| 聲音 | 符合描述（z，≥3 清楚、<2 不符） | 真實感 p_real | 結論 |
|---|---|---|---|
| 雪地腳步 | MOSS 4.9／earshot 2.6 | 0.85／0.80 | MOSS 較像（earshot 被聽成踩乾樹葉） |
| 厚重木門甩上 | MOSS 5.5／earshot 1.8 | 0.92／0.30 | MOSS 明顯較好（earshot 只有 0.28 秒） |
| 營火 20 秒 | MOSS 5.0／earshot **6.0** | 0.97／0.97 | earshot 較好，且是無縫循環 |
| 柔和成功提示音 | MOSS 2.7／earshot −2.2 | 0.27／0.96 | earshot 給的是「快門聲」，不符描述 |
| 巨獸吼叫 | MOSS 5.2／earshot 4.3 | 0.92／0.97 | 接近；**MOSS 那版破音**（峰值 1.00，gen-sfx.py 已加自動降到 −1 dBFS） |

速度：earshot 約 2 秒／個；MOSS 約 100–120 秒／個（5 個共 571 秒）。
注意：這是模型評分不是人耳，CLAP 可能偏好 MOSS 這類用文字描述訓練的模型；最後以使用者試聽為準。

### earshot 的「耳朵」（聆聽功能，本機 2026-12-14 已安裝）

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

## 連接器（connector）現況：2026-12-15 檢查

| 連接器 | 狀態 | 在本工具包的角色 |
|---|---|---|
| Hugging Face | 已連線 | §9 升級檢查用：查模型授權、檔案大小（只查不下載） |
| Context7 | 已連線 | 查 ComfyUI、Remotion、ffmpeg 等最新文件 |
| Blender（MCP for Blender） | 已設定；要先開 Blender 並在側邊欄按 Connect 才連得上 | 互動修 .glb、細調場景（轉台、環繞出片用 `blender_shot.py`，不用連線）。它的 generate_3d／generate_image／generate_video 是雲端、會扣點：預設不用 |
| Figma、Canva | 已連線 | 版面、縮圖排版（素材先在本機生成再放進去）；Canva 生圖是雲端 |
| vidIQ、ElevenLabs、HyperFrames by HeyGen、Descript、OpusClip、runway-dev、Speko、Abracadabrax | 已連線 | **雲端付費生成或剪輯**：預設不用；使用者指名才用，並先說明會扣點、素材會離開這台電腦。vidIQ 的關鍵字、頻道分析（不生成）可以在使用者要時用 |
| Adobe、Cloudinary、TikTok、Canva（small-business 外掛版） | 需要登入 | 本工具包用不到，不必接 |

結論：本機生成這條線**不需要任何連接器**；連接器只用在查資料（Hugging Face、Context7）和使用者指名的雲端服務。

## 發佈前的文案與包裝（純文字，不生成素材，可直接用）

| skill | 用途 |
|---|---|
| yt-package | 標題＋縮圖文字一起寫並檢查長度、重複 |
| yt-chapters | 用字幕檔產生合規的 YouTube 章節（可接 `listen.py transcribe --subs` 的 srt） |
| yt-shorts、yt-edit | 從逐字稿找可剪成 Shorts 的段落、列出要剪掉的停頓與重拍 |
| yt-script、yt-seo、yt-plan、yt-retention、yt-audit | 腳本、SEO、排程、留存分析、頻道健檢 |
| ig-reel、ig-caption、ig-carousel、ig-story 等 | Instagram 腳本、文案、輪播、限動 |

這些 skill 都不會自動發佈：寫好交給使用者，由使用者決定上傳。
