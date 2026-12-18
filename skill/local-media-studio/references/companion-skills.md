# 搭配的其他 skill：誰負責什麼

**整理日期：2026-12-18**（12-14 初版；12-18 依技能庫整併更新）。本工具包負責「本機生成」；下面這些另外安裝的 skill 各有專長，照表分工。
沒安裝的就跳過，用本工具包自己的做法，並如實說明。這張表只列技能庫（`~/claude-skills`）實際裝著的技能；技能被移除時，同一個 commit 把它從這裡和 SKILL.md 拿掉，不留「已移除」的名單。

## 本機、可直接用（不必問）

| skill | 負責 | 什麼時候用 | 注意 |
|---|---|---|---|
| **earshot**（MIT） | ① 秒出音效：UI 音（點擊、成功、錯誤、通知）、腳步、門、水、火、雨、街道、動物、8-bit、鼓；可無縫循環的環境底噪 ② 「聽」音訊：描述、比對、挑最佳片段、判斷真實錄音或合成、影片聲音時間軸與同步、混音評分 | UI 音整組、可無縫循環的環境底噪（營火、雨、海浪）、遊戲裡要很多版本的重複音（腳步、金幣）、先放佔位音時用它（約 2 秒／個）；要「照描述」的特定音效用 §5 的 MOSS（實測見下） | 寫實聲音是公有領域錄音的新版本，可商用免標示。只有 3 段短音樂、不會說話唱歌。聆聽功能要另裝（見下） |
| **ffmpeg-skill** | 剪接、橫轉直、Shorts 逐字字幕、壓背景音、各平台匯出與檢查 | 見 SKILL.md §7d | — |
| **remotion-best-practices／remotion-create** | 用程式做的動態圖文影片（數據動畫、片頭、產品介紹） | 需要精準排版、文字動畫、可重複套版的影片 | 要 Node.js；畫面中的文字比 AI 影片可靠 |
| **blender-*** | 3D 場景、渲染、動畫、影片剪輯（VSE） | TripoSR 出的 .glb 要修模型、細調材質 | 要先開 Blender。單純轉台／環繞出片用 studio 自己的 `tools/3d/blender_shot.py`（不用開 Blender） |
| **art-consistency** | 同一角色、同一畫風跨多張／多集不走樣的檢查清單 | 系列插畫、角色立繪、繪本、連續短片 | 只是方法，生圖仍用 §3 |
| **anthropic-skills:canvas-design**（Claude 內建外掛，不在技能庫） | 海報、單張設計稿（PNG／PDF） | 要排版設計感、文字多的單張圖 | 中文字仍照 `chinese-text.md` 用字型疊 |
| **3dviz-pro-max** | 3D 場景的設計判斷：先想物件輪廓、比例、接合，再決定哪個物件用 Blender、哪個用 Three.js；內建離線配方與知識庫 | 做 3D 場景、產品或科普 3D、互動模型之前先用它定方向，再照本工具包的 Blender 配方做 | 3D 素材不用付費 image-to-3D；貼圖、目標畫面用 §3 生成 |
| **blender-asset-qa** | 模型品質關卡：破面、法線反向、浮空零件、UV、權重 | 任何 Blender 建模或修模型做完、匯出前 | 跟 `blender_shot.py` 出片前各跑一次 |
| **video-editing-skill** | 口說影片粗剪：聽打後剪掉沉默、口誤、重錄 | 有人講話的原始錄影（教學、開箱、Vlog） | 文件裡的 `python3` 一律換成 `~/.local/share/video-skills/venv/bin/python` |
| **subtle** | 動態字幕（逐字跳字等多種樣式）或輸出 SRT，全在本機 | 要比 §7d 更有設計感的字幕 | 中文字型照 `chinese-text.md` |
| **motion-broll／sound-effects** | 依講者逐字稿自動配動態圖文 B-roll；替程式做的影片加一輪音效 | 口說影片要補畫面、HyperFrames／Remotion 成片要補音效 | 同上，用 video-skills 的 Python；音效素材先用 earshot／§5 |
| **hyperframes／hyperframes-cli** | 用 HTML 做動態圖文影片並在本機算圖 | 片頭、資訊圖表、文字動畫，和 Remotion 擇一（專案已用哪個就用哪個） | 不用它的 share（會上傳）；同套件的 media-use 找素材時改由本工具包生成 |
| **manim** | 數學、概念解說動畫 | 科普、教學影片的原理動畫 | — |
| **video-recap／video-reference** | 看畫面寫解說並混音成片、匯出剪映／CapCut 草稿；分析參考影片的節奏與響度 | 解說短片、照參考影片的節奏剪 | 配音改用本工具包的中文／英文配音，不用 macOS say |
| **video-shotcraft** | 把網頁或前端專案做成有運鏡的產品影片（Remotion） | App、網站的產品介紹片 | — |
| **create-game-assets、concept-art、character-design、pixel-art** | 遊戲美術的企劃、風格指南、檢查清單 | 遊戲素材開工前 | 只負責企劃與檢查，圖一律用 §3 生成 |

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

這台已安裝（2026-12-14）。新機器要裝時先問使用者（會下載約 1.1GB、佔約 2.2GB，AST 是 BSD-3-Clause，在允許名單內）：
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
| media-use（HyperFrames 套件） | 幫 HyperFrames 找素材時可能導向 HeyGen 等雲端；素材改由本工具包生成 |
| real-sound | 從 Freesound 等網站找授權錄音做影片配樂（要上網下載，每個檔案都要查授權並記在 CREDITS） |
| vidIQ、ElevenLabs、Runway、HeyGen／HyperFrames、Descript、OpusClip、Canva 連接器 | 雲端生成或剪輯，多半扣點數 |

## 連接器（connector）現況：2026-12-15 檢查

2026-12-18 起使用者陸續移除用不到的外掛與連接器，下表若和實際不符，以帳號裡的實際狀態為準。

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
| short-video-distribution | 一支直式影片同時發 TikTok、Shorts、Reels：檢查各平台規格、寫各平台文案 |
| humanizer、ig-human | 去掉文案的 AI 味 |

這些 skill 本身都不會發佈。社群自動經營（shorts-pilot）寫任何文案前先讀它的 `prompts/copy-playbook.md`，發佈由它的自動品管閘門決定；其他情況寫好交給使用者決定上傳。

## 經驗回寫：越用越準

- 生成素材的心得照 `training-method.md` §6：使用者認可的完整提示詞進 `prompt-recipes.md`，沒用的寫法寫進對應 references 的「沒用的寫法／換方法」。
- 搭配的 skill 給了差的結果、過時、或和本工具包規則衝突：回報使用者，從技能庫移除，並更新這份表。
- 社群成效（觀看倍數、留存、互動）不寫在這裡，寫進 shorts-pilot 的 `copy-playbook.md`；再回頭影響這裡的生成題材與配方。
