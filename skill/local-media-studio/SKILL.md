---
name: local-media-studio
description: 在 Apple Silicon Mac（16GB 統一記憶體起）本機生成影音素材的完整工具包：圖片（Z-Image-Turbo，含 ControlNet 固定姿勢、局部重繪、中文字修正）、音樂與歌曲（ACE-Step 1.5）、音效（MOSS-SoundEffect v2.0，日常音效搭配 earshot）、圖生影片（FastWan2.2 5B 三步版）、英文 AI 配音（Kokoro-82M）、中英文旁白與角色配音（VoxCPM2，首選）、日韓文與方言配音（Qwen3-TTS）、影片口白自動聽打成繁中／英文字幕（Whisper）、英文＋繁體中文雙語字幕（硬字幕或可開關字幕軌）、旁白簡報影片、lo-fi 後製、無縫循環動畫、1 小時長播放背景音樂影片與合輯、3D 影片轉成寫實影片（Blender 定動作，AI 換質感）、Blender 3D 動畫影片（商品轉台、環繞鏡頭、高速追車與第一人稱，背景渲染成 MP4）。內含安裝與自動下載模型、批次腳本、實測速度、提示詞踩過的坑、驗收方法、授權規則，以及「何時該換更好的模型」的檢查流程。只要使用者要生圖、生音樂、生音效、做影片或動畫、配音、上字幕、做簡報／論文／YouTube 影片素材、遊戲美術與遊戲音效（角色、sprite、方向圖、頭像、卡牌、地板磚、UI 音、8-bit）、遊戲用 3D 模型（.glb）或道具、用 Blender 做 3D 動畫影片，或要安裝、啟用、更新這套工具（例如貼上 github.com/jimmylee719/local-aI-generated 說要下載並啟用）就使用——即使沒說「本機」或「ComfyUI」也適用。Use for any local image / music / SFX / video / voice-over / subtitle generation on a Mac.
---

# 本機 AI 影音工作室（local-media-studio）

一台 16GB 的 Apple Silicon Mac mini 上，全部離線執行、只用 Apache-2.0、MIT 或 BSD 授權模型的影音生成工具包。
專案原始碼：https://github.com/jimmylee719/local-aI-generated （安裝後的根目錄以下稱 **STUDIO**，預設 `~/ai-studio`；安裝腳本會把 `~/ai-studio` 指到 clone 下來的資料夾）。成品輸出根目錄預設 `~/Desktop/AI素材`（環境變數 `AI_OUTPUT` 可改）。

## 創意沒有上限（最先讀）

- 這份 skill 是輔助：配方用來避開踩過的坑、省時間，不是天花板。自己的點子比配方好時就用自己的，做好了再記成新配方。
- 隨時可以自己去學，不用先問：上網查、看 YouTube（只截圖）、讀 GitHub 和官方文件。看到別人做到的效果就拆解，找出突破口，做出一樣甚至更好的。
- 不被「找得到的素材」限制：Blender 加程式可以蓋出任何世界（見 `references/blender.md`「程式生成整個世界」）；AI 模型做不穩的，改用程式、3D、後製組合。
- 第一版就瞄準接近成品，之後一輪改一件事，越做越好。
- 創意沒有限制，安全規則照舊：授權、先問再刪或下載、隱私、不用雲端生成。

## 0. 先判斷要做什麼

| 使用者說 | 去哪一節 |
|---|---|
| 「下載並啟用」「幫我安裝」、貼了 GitHub 網址 | §1 安裝 |
| 生圖、插畫、角色、封面、商品圖、早安圖 | §3 圖片 + `references/image-prompts.md` |
| 圖上要有中文字 | §3 + `references/chinese-text.md`（AI 寫中文常錯，用字型疊上） |
| 音樂、BGM、歌曲、lo-fi | §4 音樂 + `references/audio.md` |
| 音效、環境聲 | §5 音效（UI 音整組、循環環境聲、佔位音用 earshot；照描述的特定音效用 MOSS） |
| 讓圖動起來、短影片 | §6 影片 + `references/video.md` |
| 產品爆炸圖（零件分層浮起）、拆解動畫、「照這支 YouTube 的效果做」 | `references/video.md` §3e「產品爆炸圖」、§4「沒用的寫法／換方法」＋ `image-prompts.md`「照 YouTube 範例重現畫面」 |
| 「練到跟參考一樣」、新題材要反覆調提示詞、品質一直不穩 | `references/training-method.md`（一輪只改一件事、量化、換種子驗證、做不到就換方法、記錄後 commit） |
| 讓角色開口說話、對嘴、眨眼；故事片的對話鏡頭；學語言的小卡 | `tools/video/talkface/`，做法在 `references/video.md` §3g（不用模型、不用排隊） |
| 簡報／論文／教學影片、AI 配音、雙語字幕 | §7 旁白影片 + `references/narrated-video.md` |
| 做遊戲：遊戲美術、sprite、方向圖、頭像、卡牌、地板磚、遊戲音效、照 ART_PROMPTS 批次出圖 | 先讀 `references/game-assets.md` 列素材清單，再分到各節 |
| 3D 模型、.glb、遊戲道具 | 用 Blender 建模：`references/blender.md`（圖轉 3D 的模型已於 2026-12-31 移除：背面是猜的、細節不足） |
| 3D 影片變寫實、像真的拍的（使用者點名要實拍感才用；高速追車這類預設交 3D 版） | §6「3D 轉寫實」+ `references/video.md` §3f |
| 3D 動畫影片：商品轉台、環繞、推鏡、片頭；「用 Blender 做影片」 | §7c-2 Blender 鏡頭腳本 |
| 用 Blender 程式生成整個場景／世界（山寺、奇幻場景，不靠下載素材） | `references/blender.md`「程式生成整個世界」、`tools/3d/world_temple_dusk.py` |
| 3D 鏡頭要有真人手持感；用 iPhone 當 Blender 攝影機；從手持影片量出鏡頭晃動 | `references/blender.md`「手持攝影機」、`tools/3d/handheld/` |
| 自然風景、湖面水波、晨霧逆光，或「從純色一層一層加到成品」的教學片 | `references/blender.md`「一層一層加上去的風景短片」、`tools/3d/dawn_lake/run.sh` |
| 高速追車、第一人稱、俯衝、飛躍、速度感（車、滑雪、飛行） | `references/blender.md`「高速追車短片」、`tools/3d/ridge_chase/run.sh`；預設交 3D 版，不先轉寫實 |
| Blender 任何建模或動畫（先看這個） | `references/blender.md`「精細與流暢」：`_craft.py` 三層細節、倒角磨損、連續的皮、不滑步步態、`craft_check.py` 檢查 |
| 3D 比較長片（16:9、旁白、字卡、配樂） | `tools/3d/longform/README.md` 範本 |
| 動漫打鬥、角色出拳等身體大動作；動漫角色（VRoid CC0） | `references/video.md` §6、`references/blender.md`「VRoid／VRM 動漫角色」 |
| 遊戲角色動作（走路、跑步）要像真的動物、要放進遊戲測試 | `references/blender.md`「動作要量化」「逐關節擬合」「放進遊戲引擎驗收」 |
| 已有影片要上字幕、自動字幕、中英雙語字幕 | §7「字幕」＋ `references/subtitles.md` |
| 長時間播放的背景音樂影片、合輯（YouTube 頻道） | §6「長播放影片」＋ `references/video.md` |
| 剪接、裁切、直式、調音量、各平台匯出、Shorts 動態字幕 | §7d 與 ffmpeg-skill 分工 |
| 檢查音樂、配音、影片的聲音（Claude 聽不到） | §7b 耳朵 + `references/ears.md`；裝了 earshot 聆聽功能時也用它 |
| 角色跨多張不走樣、YouTube 標題縮圖章節、Shorts 選段、IG 文案、Remotion／Blender | `references/companion-skills.md`（其他 skill 的分工；雲端付費的預設不用） |
| 超過 3.4 秒的 AI 影片 | §6「多段串接」 |
| 一次排很多素材、排到半夜跑、「睡前排好」 | §8b 夜間佇列 |
| 口播剪接（去停頓、嗯啊、重拍、jump cut） | §7d：video-editing-skill（`--engine local`） |
| 逐字跳出的動態字幕、歌詞字幕 | §7d：ffmpeg-skill `caption.py`；要 39 種樣式才用 subtle |
| 數學、演算法、技術圖解動畫 | §7d：manim |
| 解說／劇情回顧剪輯、多來源剪成短片 | §7d：video-recap |
| 拆解參考影片的節奏與響度 | §7d：video-reference |
| 動態圖文影片要配音效、對拍點 | §7d：sound-effects（只用內附 CC0） |
| 想要更好的模型、出了新模型、換了更大的硬體 | §9 升級檢查 |

## 1. 安裝與啟用（新機器）

使用者在一個空資料夾打開 Claude Code、貼上專案網址說「下載並啟用」時，照這個順序做（每一步回報結果）：

1. `git clone https://github.com/jimmylee719/local-aI-generated.git` 到目前資料夾（或使用者指定的位置），讀 repo 根目錄的 `CLAUDE.md`。
2. `zsh setup/install.sh --check` 看機器與現況。沒有 Homebrew 時**不要**代裝：請使用者到 https://brew.sh 自己裝（需要輸入密碼）。
3. `zsh setup/install.sh`：裝 ffmpeg、espeak-ng、uv、git、whisper-cpp、opencc，ComfyUI v0.49.0＋官方 Registry 的 ComfyUI-GGUF 1.1.10，建立 `sfx-env`、`tts-env`，建立 `~/ai-studio` 捷徑。不需要 sudo，可重複執行。
4. `python3 -I setup/download_models.py --list`，把清單（每組大小、授權、總共約 53GB）告訴使用者，**取得同意後**再下載：`python3 -I setup/download_models.py`（或 `--only image music video sfx voice voice-zh voice-vox ears listen 3d` 只裝部分）。支援續傳與 SHA-256 驗證；FastWan 會自動轉成 ComfyUI 格式。
5. 在 repo 根目錄建捷徑 `ln -s "$PWD/skill/local-media-studio" ~/.claude/skills/local-media-studio`（全域 skill；不要複製，複本會過期），之後任何資料夾都能用。
6. 跑一次 `zsh examples/smoke-test/run.sh`（約 10 分鐘），全部通過再告訴使用者「可以開始說要做什麼素材了」。

## 2. 規則（每一步都要對照）

- **先問再做**：刪除任何檔案、單一下載超過 10GB、改系統設定、需要 sudo 的事。新版本素材用新檔名（`_v2`），不要覆蓋舊檔。
- **只做這次要的**：使用者要什麼素材就只生那個（例如只要音樂就只生音樂），不要順便重做、重新渲染其他專案（之前的影片、圖、測試）。想改進別的東西只能一句話提議，等使用者同意。
- **模型只用 Apache-2.0、MIT 或 BSD（2-Clause／3-Clause）**（2026-12-18 使用者同意加入 BSD；重新打包版也要查原始模型）。不屬於這三種的一律不用，包括非商用（CC BY-NC）、OpenRAIL、各家自訂授權（license: other、Community License）。下載前列出檔名、大小、授權給使用者核准，下載後記到 `LICENSES.md`。明確不用：FLUX.1 Dev、FLUX.2 klein、Stable Audio Open、MusicGen（CC BY-NC）、YuE2（CC BY-NC）、LeVo 2、LTX-2／2.3（license: other）。
- **ComfyUI 擴充節點只從官方 ComfyUI Registry 裝**，能用內建節點就不要裝。
- **ComfyUI 只聽 127.0.0.1**，不能改成 `0.0.0.0` 或 `--listen` 不帶位址。
- 不動使用者其他 AI 代理或本機 LLM 服務（例如 Ollama）的檔案與模型；生成前請使用者先把它們的模型卸載以釋放記憶體。
- **同時只跑一條管線**（16GB）：音效、配音、影片都很吃記憶體。跑非 ComfyUI 的工具前，先送 `POST http://127.0.0.1:8188/free {"unload_models":true,"free_memory":true}`。生成腳本、`tools/video/realize.py` 和 `tools/3d/blender` 會自己排全機的隊，輪到了才開 ComfyUI；印「[排隊]」就是在等別人，不要重送也不要中斷。
- 不確定 ComfyUI 的做法時查 docs.comfy.org 或 STUDIO/comfyui 原始碼，不要憑記憶。
- **報告要老實**：Claude 聽不到聲音、看圖也可能看錯；數據正常不等於好聽好看，沒確認就說沒確認。
- 使用者資料（未發表研究、公司內部資料）不要送到雲端服務；本工具包全部本機執行就是為了這點。

## 3. 圖片：Z-Image-Turbo（ComfyUI）

```bash
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8188/   # 200 = 開著；否則 STUDIO/scripts/comfyui-open.sh
python3 -I ~/ai-studio/scripts/gen-batch.py jobs.json
```
```json
{"root": "images", "cfg": 1, "style": "共用畫風（接在每張前面）", "suffix": "",
 "jobs": [{"folder": "專案/子資料夾", "name": "檔名", "text": "完整英文提示詞", "seed": 1001, "w": 1024, "h": 1024,
           "control": "/絕對路徑/姿勢骨架.png", "control_strength": 1.0}]}
```
- 輸出 `AI_OUTPUT/<root>/<folder>/<name>_00001_.png`。約 65 秒／張（1024²），1920×1088 約 130 秒。
- 寬高用 16 的倍數；16:9 影片背景用 1920×1088 再裁成 1080。
- **品質加強（A→A+）**：使用者給的一句話，先照 `references/prompt-quality.md` 擴寫成完整提示詞；同類素材先查 `references/prompt-recipes.md`。新題材或重要素材用 `tools/images/ab_prompt.py` 做 A/B 對照（同 seed 只換提示詞）。Z-Image 換 seed 變化很小，要變好只能改提示詞。
- **寫提示詞前讀 `references/image-prompts.md`**（反向提示無效、寫 "no text" 反而出字、背面圖會轉回正面…）。
- 局部重繪：`scripts/gen-inpaint.py`（遮罩白色＝重畫，會羽化貼回原圖）。圖生圖：`scripts/img2img.py`。
- 姿勢骨架：`tools/images/poses.py`。總覽圖驗收：`tools/images/contact_sheet.py OUT.jpg "<glob>"`。
- 中文字：模型常寫成簡體或錯字。用 `tools/images/text_overlay.py` 擦掉重寫（見 `references/chinese-text.md`）。
- **使用者自己在 ComfyUI 畫面操作時**：請他開側邊欄「工作流程」的 `預設工作流程_z-image-turbo_GGUF`，關掉其他分頁；前端會把開著的工作流程記在瀏覽器（Comfy.Workflow.Persist），之後打開自動恢復。ComfyUI 內建的 Z-Image 範本載入 bf16 原版模型（`z_image_turbo_bf16`、`qwen_3_4b`，16GB 放不下），在本環境會報「找到 2 個問題」、VAE 顯示 `pixel_space`：改用 `Unet Loader (GGUF)`＋`CLIPLoader (GGUF)`（type `lumina2`）＋VAE `ae.safetensors`。官方建議值：8 步、cfg 1、res_multistep／simple、AuraFlow 偏移 3；cfg 1 時反向提示無效。Claude in Chrome 擴充功能讀不到 127.0.0.1 的頁面，沒辦法替使用者點；要確認畫面就用 computer-use 以唯讀方式截 Chrome 的圖。

## 4. 音樂：ACE-Step 1.5 turbo（ComfyUI）

```bash
python3 -I ~/ai-studio/scripts/gen-music.py music_jobs.json
```
```json
{"root": "music", "jobs": [{"folder": "專案", "name": "bgm_01", "seconds": 60, "bpm": 90, "key": "D minor",
  "language": "en", "seed": 1, "tags": "曲風、樂器、情緒（英文）", "lyrics": "[Instrumental]", "gain_db": -4}]}
```
- 30 秒約 75 秒；150 秒約 4 分鐘。輸出 mp3。有歌詞用 `[Verse] [Chorus]`，中文歌詞 `"language": "zh"`。
- lo-fi 要另外後製：`tools/audio/lofi_fx.py in.mp3 outprefix`（低通、卡帶晃動、黑膠底噪、-14 LUFS），細節見 `references/audio.md`。
- 驗收：`~/ai-studio/sfx-env/bin/python -I tools/audio/audio_check.py 檔案...`（峰值 ≥0.99 = 破音；整段音量接近 0 = 無聲）。
- **要交付、要平穩的曲子（配樂、長播放頻道、App 背景音樂）一律用自動挑選**，不要一首只生一版：
  ```bash
  python3 -I ~/ai-studio/scripts/gen-music-best.py music_jobs.json [--takes 2] [--max-takes 4]
  ```
  工作檔同上，每首多寫 `"keep": 131`（要用到的長度）並把 `"seconds"` 設成 keep＋15（ACE-Step 常提前 5～10 秒自己收尾）。
  每首先生 2 版，用 `tools/audio/music_qc.py` 量開頭空白、連續 1 秒以上太安靜的段落（低於中位數 8 dB）、提早結束；都不合格就自動多生到 4 版。
  全部版本留在 `<folder>/takes/`，最好的一版複製成 `<folder>/<name>.mp3`，報告在 `<folder>/_pick_report.md`。
  已有的檔案也能直接評分：`python3 -I tools/audio/music_qc.py *.mp3 --keep 131`。
  鋼琴獨奏、慢板抒情最常出現長段安靜（2026-12 實測 80 年代配樂 10 首：3 首第一版不合格，鋼琴曲重做 7 版才 1 版可用），這類曲子 tags 要寫「持續的分解和弦／每小節都有輕鼓」並 `max_takes` 放大。

## 5. 音效：MOSS-SoundEffect v2.0（不經 ComfyUI，獨立環境 sfx-env）

```bash
~/ai-studio/sfx-env/bin/python -I ~/ai-studio/scripts/gen-sfx.py sfx_jobs.json
```
```json
{"folder": "專案", "steps": 50, "jobs": [{"name": "rain_on_window", "seconds": 5, "seed": 1, "text": "完整一句英文或中文描述"}]}
```
- 約 1.5 分鐘／個（模型每次都算滿 30 秒；主模型已改 bf16）。多個音效放同一個工作檔（模型只載入一次），背景執行。
- 輸出 `AI_OUTPUT/sfx/<folder>/<name>.wav`（48kHz 單聲道）。同名會覆蓋，新版本換名字。

**earshot（有安裝時）**：不用跑模型，約 2 秒一個，可商用免標示。適合 UI 音整組、可無縫循環的環境底噪、遊戲重複音、先放佔位音。
```bash
earshot make "footsteps on snow, 4 seconds" -o ~/Desktop/AI素材/sfx/專案/snow.wav     # 讀第一行：clean？有沒有「makes no X」
earshot make --set ui --theme soft -o ~/Desktop/AI素材/sfx/專案/ui/                  # 一整組 UI 音
```
要「照描述」的特定音效（例如厚重木門、雪地腳步、巨獸吼叫）用上面的 MOSS：2026-12-14 用耳朵評分，5 個裡 MOSS 有 4 個更符合描述，earshot 只有營火較好（見 `references/companion-skills.md`）。

## 6. 影片：FastWan2.2-TI2V-5B（ComfyUI，圖生影片）

```bash
~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/scripts/gen-wan-i2v.py video_jobs.json
```
```json
{"jobs": [{"image": "~/Desktop/AI素材/images/x/start.png", "text": "英文動作描述＋static camera", "name": "clip01",
           "folder": "專案", "w": 1280, "h": 704, "frames": 81, "seed": 1}]}
```
- **品質加強**：起始圖和動作提示詞都照 `references/prompt-quality.md` 的影片段寫（臉上要有主光、明寫光線與背景保持不變、不要寫「光在閃」）；重要鏡頭用 `tools/video/ab_video.py` 做對照。
- **解析度：預設 1280×704（畫質優先，約 10 分鐘／段）**。使用者偏好畫質，大量生成排在半夜；只有使用者說白天急用時才降到 960×544（約 4 分鐘）。
- 3 步蒸餾版（ManualSigmas `1, 0.757, 0.522, 0` + lcm，cfg 1），預設就是這組，不用寫 steps。
- 實測：640×352／81 格 80 秒；960×544 約 230 秒；768×768 約 470 秒；**1280×704（模型原生解析度）約 10 分鐘**，皮膚、髮絲比 960×544 細。腳本預設分塊解碼（VAEDecodeTiled）：一般解碼在 1280×704 會記憶體不足、拖到一小時以上。寬高 32 的倍數，格數 4n+1，24fps（81 格 = 3.4 秒）。
- **限制**：後半段顏色與細節會偏離起始圖；畫面中的字一定會變亂碼 → 用沒有字的圖做，文字後製疊上。細節與替代做法（程式動畫、無縫循環）見 `references/video.md`。
- **寫動作提示前先讀 `references/video.md`**：先看 §2 流程與 §4「沒用的寫法／換方法」；§3b「寫實貓走路」、§3c「摸貓」是使用者評為每一幀不失真的實測配方（動作照生成出來的起始圖寫、部位小幅度、長相鎖定句、固定結尾）。做完用 `tools/video/color_lock.py` 鎖色；要慢用 minterpolate 後製慢放（模型不理會速度字）。直式短影音用 704×1280。
- **要電影感又要穩**：先照 `references/video.md` §3a「電影感特寫」：特寫、單一主體、起始圖先定好光影（逆光金邊、粒子、淺景深）、`static camera, subtle slow push in`、只寫 2–3 個小動作，後製去頭尾＋2.39:1＋青橘調色。使用者評為目前最好的一鏡。
- **角色說話（對嘴）**：`tools/video/talkface/talk.py job.json`：一張圖＋英文錄音，嘴型對上每個音，會眨眼、點頭，長相不變；7 秒約 11 秒做完。先用 `fit.py --check` 看有沒有抓準。步驟見 `references/video.md` §3g。
- **整支對話故事片**：`tools/video/storyfilm/film.py <資料夾> …`：一份 `story.py` 管台詞、分鏡、配音、小卡、字幕、合成，步驟見 `tools/video/storyfilm/README.md`。
- **3D 轉寫實（大動作、長運鏡）**：Blender 定動作和鏡頭，一支指令 `tools/video/realize.py job.json`（控制台「3D 轉寫實」同一支）自動切段、做參考圖、抽輪廓線、生成、接片，最長 20 秒；要自己控制每段時用 `scripts/gen-wan-control.py`。960×544、81 格約 7 分鐘，加參考圖約 10 分鐘。步驟見 `references/video.md` §3f。
- **程式動畫無縫循環（不變形、不出亂碼字）**：一張 1920×1088 插畫＋`scene.json` 指定哪裡動（火焰、火星、熱氣、雨、黑膠、燈光、浮塵、路燈掃光、水面、呼吸、尾巴）：
  `~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/tools/video/scene_loop.py scene.json out.mp4 [--seconds 30]`，先用 `--preview 秒數 out.png` 對座標。30 秒 1080p 約 2 分鐘。範例 `examples/scene-loop/`。
- **長播放影片（1 小時背景音樂、合輯）**：`python3 -I ~/ai-studio/tools/video/longplay.py plan.json all` → 每首母帶（-14 LUFS、淡入淡出）、整張合輯＋時間軸、每支影片（循環畫面重複、不重新編碼，曲庫第二輪起洗牌）。範例 `examples/longplay/plan.json`；音樂先用 `gen-music-best.py` 挑過版本。做法與驗收見 `references/video.md` §5 `longplay.py`。
- **多段串接（長影片）**：`tools/video/chain_i2v.py chain.json`，每段用上一段校色後的最後一格接續，15 秒＝5 段，1280×704 約 50 分鐘（排進 §8b 夜間佇列），白天急用 960×544 約 20 分鐘。實測：動作連貫，但越後面越偏離起始圖（飽和度變高、背景長出新東西，例如雪景冒出房子），交件前一定要抽格檢查並如實告訴使用者。

## 7. 旁白影片、AI 配音、雙語字幕（不經 ComfyUI）

**旁白影片**（簡報、論文、教學）：一個 `project.json` 描述每段的英文旁白、繁中字幕、背景圖、畫面元素（標題、卡片、統計數字、長條圖、時間軸…），三個指令做完：
```bash
export PHONEMIZER_ESPEAK_LIBRARY=/opt/homebrew/lib/libespeak-ng.dylib
~/ai-studio/tts-env/bin/python -I ~/ai-studio/tools/narrated-video/tts.py project.json      # Kokoro 英文配音＋每句時間軸
~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/tools/narrated-video/render.py project.json   # 每段 _sub.mp4／_nosub.mp4＋三種 srt
~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/tools/narrated-video/concat.py project.json   # 接成完整版
```
範例：`examples/narrated-video/project.json`。寫法、版面、發音修正、控制總長的方法見 `references/narrated-video.md`。

**字幕**（細節、雙語做法、YouTube／Shorts 建議見 `references/subtitles.md`）：
```bash
zsh ~/ai-studio/tools/subtitles/auto_subs.sh in.mp4 out.mp4 zh [--soft]     # 口白自動聽打 → 繁中字幕（en／ja 也可以）
~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/tools/subtitles/burn_subs.py in.mp4 out.mp4 --en en.srt --zh zh.srt [--soft]
```
- 燒字幕用 libass（快），ffmpeg 沒有 libass 時自動退回 PIL 逐格畫；`--soft` 不重新編碼、做成可開關的英文＋繁中字幕軌。
- 中文聽打預設轉繁體（台灣用詞）、切成每段約 18 字；專有名詞、人名一定要人工或依腳本修正後再燒。
- 雙語：聽打得到一種語言，Claude 逐段翻譯另一種（時間軸不動），再用 `--en --zh` 燒。

**配音首選：VoxCPM2（2B，Apache-2.0，環境 voxcpm-env）**：所有旁白、頻道、角色配音都先用這個，中英文都可以。使用者 2026-12-26 試聽中英文整篇後認可：「有抑揚頓挫，比較像真正的人在講話」「非常好」。
```bash
~/ai-studio/voxcpm-env/bin/python -I ~/ai-studio/scripts/gen-voice-vox.py vox_jobs.json     # 會自己排隊，不用包 heavy.py
```
```json
{"folder": "專案", "jobs": [
  {"name": "s01", "text": "Ever wonder how a rice cooker knows the rice is done?", "ref": "warm_female"},
  {"name": "s02", "text": "The secret is a magnet hidden under the pot.", "ref": "warm_female"},
  {"name": "wizard", "text": "年輕人，你終於來了。", "voice": "年老的男巫師，沙啞低沉，神祕緩慢", "seed": 1}]}
```
- **旁白預設 `"ref": "warm_female"`**：使用者認可的溫柔女聲，依文字自動用中文或英文版（檔案在 `~/ai-studio/voices/`，沒有時自動用同描述＋種子重做，結果相同）。後製合成、短片的預設也是它。
- **自動經營頻道的英文旁白例外**：固定用深沉男聲 `"ref": "documentary_male"`（使用者 2026-12-26 比過三版選的），不要換成女聲；故事片的角色聲音由 `storyfilm` 的 `story.py` 指定。
- **要別的聲線**：先用 `voice` 做一段給使用者聽，認可後把那段存成 `~/ai-studio/voices/<名字>.wav`，之後 `"ref": "<名字>"`。整支片每一句都用同一個 `ref`，不要每句只寫 `voice`（實測音色差距 44–60 → 13–22）。
- **記憶體**：約 6GB，做完就釋放。長文腳本會自動拆成一兩句一段再接起來；不要和算圖、生影片同時跑：腳本會排全機的隊，也會等 ComfyUI（含遠端送來的生圖）做完；等太久會以代碼 75 結束，不會硬跑。
- **排程**：一支片的所有句子放同一份工作檔，不要一句跑一次（每次都要重新排隊、載入模型）；配音本身約 1 秒做 1 秒語音，時間都花在等別的大工作，急用就排在算圖前面。
- `ref` 只能用 AI 生成的聲音、使用者自己的聲音，或本人同意的錄音；不模仿真人。
- **很多句的旁白一定要量音高**：`~/ai-studio/sfx-env/bin/python -I tools/audio/voice_steady.py 資料夾`，差超過 2 個半音或量不到的那幾句多錄幾版挑最接近的。使用者聽得出「有高有低」（2026-12-29），shorts-pilot 已經自動做這一步。
- 音量自動拉到 -18 LUFS，同名不覆蓋。做完用 §7b 聽打比對；狀聲詞（喀、咔）容易被聽成別的字，要人耳確認。

**備用：Qwen3-TTS（日文、韓文、方言，或指定要這些聲音時才用；1.7B，Apache-2.0，環境 tts-zh-env）**：也支援英日韓等 10 種語言，約 1 秒做 1 秒語音（M6 16GB 實測）。
```bash
~/ai-studio/tts-zh-env/bin/python -I ~/ai-studio/scripts/gen-voice-zh.py voice_jobs.json
```
```json
{"folder": "專案", "jobs": [{"name": "intro", "text": "要念的文字", "speaker": "Serena", "instruct": "用台灣口音、自然平穩的旁白語氣說"}]}
```
- 聲音：Serena 溫柔女聲、Vivian 明亮女聲、Uncle_Fu 低沉男聲（Dylan 北京腔、Eric 四川腔）；英文 Ryan／Aiden。
- **文字照寫繁體**：模型主要學簡體，繁體專用字（獵、導、縮、壓、裹…）會被唸成別的字（獵人→「迪安人」、包裹→「寶貨」）。腳本送進模型前會自動用 OpenCC（`tw2s`，只換字不換詞）轉簡體，字幕仍用繁體原稿；`"simplify": false` 可關掉。2026-12-14 實測一支 42 秒旁白：錯字從十幾處降到 0–1 處。
- 取樣預設 `temperature 0.7`、`top_p 0.9`（官方是 0.9／1.0）：2026-12-15 實測錯字從 1–5 個降到 0，音高起伏沒變小，使用者聽了覺得舒服很多。要更有變化可在工作檔寫 `"gen": {"temperature": 0.9}`。
- 做完一定用 §7b `transcribe --lang zh` 聽打回來比對；還有錯的那段換一次再生（每次取樣不同），通常 1–2 次就對。牠／他／它、導／倒這類同音字是 Whisper 的限制，不算錯。口音是否接受由使用者試聽決定。
- 旁白影片（`tools/narrated-video/`）目前只接 Kokoro 英文；中文旁白先用 VoxCPM2 做 wav，再用 ffmpeg 配圖、`auto_subs.sh` 上字幕。

## 7b. 耳朵：音訊分析與語音轉文字（Claude 聽不到聲音時用）

```bash
~/ai-studio/sfx-env/bin/python -I ~/ai-studio/tools/ears/listen.py analyze 歌.mp3 ...      # 速度、調性、響度與起伏、亮度、段落
~/ai-studio/sfx-env/bin/python -I ~/ai-studio/tools/ears/listen.py transcribe 檔案 --lang en   # Whisper 轉文字＋srt（自動字幕、檢查配音發音）
~/ai-studio/sfx-env/bin/python -I ~/ai-studio/tools/ears/listen.py compare A.mp3 B.mp3         # 粗略相似度
```
- 生成音樂後跑 analyze，回報哪一版有起伏、哪一版太平（LRA < 2）、速度與調性是否照設定；仍請使用者聽。
- AI 配音後一定跑 transcribe 跟腳本比對，被聽錯的專有名詞就修 `tts` 念法。
- transcribe 加 `--subs` 會切成字幕用短句；中文預設轉繁體（`--no-trad` 保留原樣）。
- 解讀方式與限制見 `references/ears.md`。
- **earshot 聆聽功能（已安裝，2026-12-14）**：`earshot describe／ab／realness／timeline／critique`。交付音效前先 `earshot ab A B --query "描述"` 選版本、`realness` 看真實感，回報時附數字（z、p_real、LUFS）。每次 CLI 呼叫要先載入模型約 20–40 秒，多個檔案寫成一支 Python（`from earshot import api`）。新機器要裝時先問使用者（約 1.1GB，含一個 BSD-3 分析模型），見 `references/companion-skills.md`。

## 7c-2. Blender 鏡頭腳本：3D 場景直接渲染成 MP4（不經 ComfyUI）

```bash
python3 -I ~/ai-studio/tools/3d/blender_shot.py shot.json --still 30   # 先看一格構圖（約 20 秒）
python3 -I ~/ai-studio/tools/3d/blender_shot.py shot.json              # 正式渲染 → PNG 序列 → x264 MP4
```
範例：`examples/blender-shot/perfume_turntable.json`（內建香水瓶）、`model_orbit.json`（自己的 .glb）。欄位說明在腳本開頭。
- **主體**：`{"builtin": "perfume"|"mug"|"monkey"}` 或 `{"model": "x.glb", "height": 1.0}`（.glb/.gltf/.obj/.fbx；自動縮放、放到展示台上置中）。.glb 可以直接用。
- **會動的角色**：有骨架動作的 .glb 在主體加 `"action": "walk"`（循環播到影片結束）、`"action_speed": 1.0`；先用 `blender_shot.py --actions 模型.glb` 列出有哪些動作。動作是原地播放，配 `turntable`／`orbit` 最自然。
- **即時監看**：spec 加 `"live": {"title": "…", "prompt": "這段要做什麼、參數、理由"}`，渲染前先拍主體快照、渲染中每格更新控制台「生成過程」，控制台會自動錄影並顯示 prompt（照 references/blender.md「即時監看」規則；其他程式呼叫時也要帶）。
- **直式 9:16**（Shorts／Reels）：`"w": 1080, "h": 1920`，腳本會依寬度重算距離，整個主體都在畫面裡；`"fit"` 大於 1 拉遠、小於 1 拉近。實測 CC0 Vuena 貓 540×960、Eevee 3 秒約 38 秒。
- **運動** `move`：`turntable` 物件自轉（360 度可無縫循環）、`orbit` 攝影機繞、`push` 推近、`crane` 由低升高。背景牆會跟著攝影機轉，不會穿幫。
- **燈光** `light`：studio／warm／night／sunset；`backdrop` 背景牆 RGB，`"none"` 只留地板陰影；`exposure` 整體亮度。
- **引擎與速度（M6 16GB 實測，1080p）**：`cycles`（寫實、玻璃金屬最好）約 15 秒／格，6 秒影片 35 分鐘 → 排夜間佇列；`eevee` 約 0.5–0.7 秒／格，適合預覽與動態圖文。第一次用 Cycles 會先編譯 GPU 程式約 1.5 分鐘。
- 跟 AI 影片比：形狀、顏色不會飄，長度不受限，畫面裡的字清楚。限制：會走路、有表情的角色要骨架；寫實度取決於模型與材質。
- 夜間佇列用 `cmd` 類型：`{"kind": "cmd", "args": ["python3", "-I", ".../blender_shot.py", "shot.json"], "timeout_min": 90}`。跑之前 ComfyUI 先 `/free`（佇列會自動做）。
- 中途當掉重跑會跳過已渲染的格子；PNG 序列留在 `<輸出>_frames/`，確認影片沒問題後問使用者要不要刪。
- **3D 需求先上網找現成的模型或範本來改**（CC0 優先；CC BY、非商用的用法照 `references/blender.md`「第一步：先找現成的」），找不到才從零做；下載前列檔名、大小、授權給使用者核准。建遊戲用模型（bpy 腳本、匯出 .glb）的規則與實測配方見 `references/blender.md`。
- 不用 Blender connector 的 generate_3d／generate_image／generate_video（雲端付費）。素材庫（Poly Haven 等）要上網下載，先問使用者。

## 7d. 剪接與平台匯出：跟 ffmpeg-skill 分工

本工具包負責**生成**（圖、音樂、音效、AI 影片、程式動畫、配音、中英字幕、長播放組裝）。生成之後的**一般剪接與交付**，如果使用者有裝 ffmpeg-skill（MIT，全域 skill，`npx ffmpeg-skill` 安裝），就交給它，不要自己手寫一長串 ffmpeg：

| 需求 | ffmpeg-skill 的工具 |
|---|---|
| 剪掉片段、去掉停頓與「嗯啊」、找某句話的位置 | `cut.py`、`silence.py`、`scenes.py --find` |
| 橫轉直（9:16）、方形、加黑邊或模糊背景 | `fit.py --aspect 9:16 --fit crop/pad/blur` |
| Shorts／Reels 逐字跳出的字幕、字幕動畫、平台安全區 | `caption.py --srt ... --animate pop --karaoke` |
| 背景音樂墊在說話底下（自動壓低）、降噪 | `audio.py --music bed.mp3 --duck`、`--voice` |
| 各平台匯出與檢查（YouTube、Reels、TikTok、響度） | `export.py --preset youtube`、`check.py --platform` |
| Logo、浮水印、子母畫面、標題卡 | `overlay.py`、`graphics.py` |

它的規則照它自己的 SKILL.md（例如不直接跑 ffmpeg、先 `--dry-run`、做完用 `look.py` 看畫面）。沒有安裝時就用 ffmpeg 直接做，並如實說明。

### 其他影片類 skill 的界線（2026-12-15 檢查）

這些 skill 可以拿來剪接、排版、做動畫，但**生成素材一律走本工具包**，它們內建的生成路線會違反 §2 規則：

| skill | 可以用 | 不要用／先問 |
|---|---|---|
| hyperframes、hyperframes-cli、remotion-to-hyperframes | HTML 動畫轉影片、字幕、標題卡、圖表 | 啟動時會傳使用紀錄（usage note）回它們的伺服器：先問使用者，使用者說不要就跳過 |
| media-use | 本機 Kokoro 配音、LUT 調色、混音 | **不要讓它自己生圖／影片**：本機後備是 LTX-2（授權 other）與 FLUX.2 Klein（禁用），預設先走 HeyGen 雲端（扣點、素材外傳）。圖、影片、音樂、音效改用 §3–§6 生成後再放進專案 |
| video-shotcraft | 鏡頭配方卡、Remotion 範本（skill 本身 Apache-2.0） | Freesound 音效只抓 CC0（CC BY 要附署名，先問）；Remotion 有自己的授權，個人和小團隊免費，公司規模大要付費授權，商用前提醒使用者 |
| threejs-* | 程式 3D 動畫 | — |
| video-editing-skill（MIT） | 口播剪接計畫與輸出、響度、章節；可直接吃本工具包 §7b 產生的 srt | 一律 `--engine local`（設了 Groq／OpenAI 金鑰時 auto 會把音訊上傳）；**WoopSocial 發佈不要接**，除非使用者要求且逐篇同意 |
| subtle（MIT） | 39 種動態字幕樣式、文字在人後面 | 第一次渲染會 `npm ci` 並下載約 1.6GB 的 mlx whisper 模型：先問；有 `uv` 時會繞過 venv 自己裝套件。只是要逐字字幕就先用 ffmpeg-skill |
| motion-broll（MIT） | 跟著口白文字的動態圖形 B-roll | `setup.sh` 會用 pip 裝到系統 Python、裝 Playwright＋Chromium：先問，pip 那行改用 `~/.local/share/video-skills/venv/bin/python` |
| sound-effects（MIT） | 動態圖文影片的音效清單、拍點、混到 −16 LUFS、量測驗收 | 內附 103 個 CC0 音效可直接用；**預設打字聲會從 Mixkit 下載（非 CC0）**：用 `--swaps` 換成內附的 `typing/fs-447909`；配樂用 §4 ACE-Step，不用它建議的 Mixkit 音樂 |
| manim（MIT） | 數學、演算法、技術圖解動畫 | 本機還沒裝 manim 套件（裝之前先問）；沒有 LaTeX，只能用 `Text`，不能用 `MathTex` |
| video-recap | 多來源剪輯、解說、`timeline.json`、剪映草稿匯出 | 聽打用 `--provider whisper` 並在指令前加 `WHISPER_MODEL_PATH=~/ai-studio/models-ears/ggml-large-v3-turbo-q8_0.bin`；配音不要用它的（本機只有 macOS say），先用 §7 Kokoro／Qwen3-TTS 做 wav 再匯入；不要設 Fish／OpenAI 金鑰。skill 本身沒寫授權 |
| video-reference | 量參考影片的鏡頭節奏、響度、抽格 | 只分析使用者有權分析的影片；skill 本身沒寫授權 |
| real-sound | 用真實授權錄音做配樂 | 要上網找素材：先問；只用 CC0（它允許的 CC BY、Pixabay、Mixkit 都要使用者同意）；音樂用 ACE-Step |

**聽打統一用本工具包的 whisper.cpp（Metal 加速、large-v3-turbo）**：其他 skill 能吃 srt 的（video-editing-skill、yt-chapters、ffmpeg-skill caption）都先跑 §7b `listen.py transcribe --subs` 再交給它們，不要讓各 skill 各自下載自己的 whisper 模型。

## 7e. 本機控制台與一條龍管線（不用 Claude 也能用）

- **控制台**：`zsh ~/ai-studio/scripts/studio-console.sh`（或雙擊 `~/ai-studio/AI 工作室.app`，用 `setup/make-console-app.sh` 建立），網址 `http://127.0.0.1:8790`。程式在 `tools/console/`（`studio_console.py`、`index.html`、`presets.json`），使用手冊 `docs/CONSOLE.md`。
  - 功能代號（`kind`）：`image edit video film talk loop music voice sfx 3d shot3d scene3d post subs longplay`；Blender 檢查與 Python 指令走 `/api/blender/*`。參數以 `studio_console.py` 的 `build()` 為準。
  - 單一佇列，一次跑一件。需要 ComfyUI 的工作會自動開引擎；其他工作會先 `/free` 釋放記憶體。關掉網頁、工作做完 180 秒後自動關閉。
  - 控制台開著時，大工作優先用 `POST /api/jobs`（標頭 `X-Studio: 1`，body `{"kind": ..., "params": {...}}`）排進去，避免兩條管線並行。
  - 成品資料夾的決定順序：`AI_OUTPUT` → `~/ai-studio/settings.json` 的 `output` → `~/Desktop/AI素材`。控制台「設定」會寫入 settings.json，改的時候也會重開 ComfyUI。
- **一鍵短片** `tools/pipeline/short_film.py job.json`：分鏡圖 → 每鏡影片（≤3.4 秒用 gen-wan-i2v，更長用 chain_i2v）→ Qwen3 配音 → ACE-Step 配樂 → 調色、黑邊、淡入淡出 → 接片＋旁白＋配樂壓低 → 依旁白時間產生中英 srt 並燒進影片。已完成的步驟會跳過，可以續跑。
- **後製合成** `tools/pipeline/post_mix.py job.json`：任何影片＋旁白（tts 或檔案）＋配樂（gen 或檔案，自動壓低）＋字幕（script、whisper、custom：SRT 或一行一句）。旁白較長時，影片會停在最後一格拉長。

## 8. 驗收與交付

- 每批做總覽圖自己看過再傳：方向、背景、角色一致、怪東西、假文字、中文錯字。
- 影片：抽 4–6 格拼成一張看；燒字幕的確認字有沒有超出底框、中英是否同一句；長播放影片確認影片與音樂長度一致（ffprobe）、時間軸檔與實際順序相符。
- 音訊：跑 audio_check；音樂再跑 music_qc（或直接用 gen-music-best）；超過 5 句的旁白再跑 voice_steady；請使用者實際聽。
- 成品用 SendUserFile 傳（30MB 上限：影片先另存 720p 預覽版）。
- 回報：做了幾個、存在哪、花多久、哪些有問題、還沒確認的部分、留著沒刪的舊版本。

## 8b. 夜間佇列與分工流程（大量生成一律走這裡）

使用者偏好畫質、大量生成排在半夜。超過兩項工作，或任何一支 1280×704 影片，就寫成一個佇列：
```bash
python3 -I ~/ai-studio/tools/pipeline/night_queue.py queue.json --dry-run   # 先列出來給使用者看
python3 -I ~/ai-studio/tools/pipeline/night_queue.py queue.json             # 背景執行
python3 -I ~/ai-studio/tools/pipeline/night_queue.py --preflight            # 只看記憶體
```
```json
{"name": "1216_夜間", "jobs": [
  {"kind": "image", "file": "jobs_keyframes.json"},
  {"kind": "music_best", "file": "music.json"},
  {"kind": "sfx", "file": "sfx.json"},
  {"kind": "voice_zh", "file": "voice.json"},
  {"kind": "voice_vox", "file": "vox.json"},
  {"kind": "video", "file": "video.json", "timeout_min": 120},
  {"kind": "chain", "file": "chain.json", "timeout_min": 240},
  {"kind": "cmd", "argv": ["zsh", "~/ai-studio/tools/subtitles/auto_subs.sh", "in.mp4", "out.mp4", "zh"]}]}
```
- 依序執行、同時只跑一條；非 ComfyUI 的工作前自動 `/free`；ComfyUI 沒開會自己開，結束只關自己開的那個。
- 每項有逾時（預設 90 分），失敗或逾時就記下、接著跑下一項；Mac 在佇列跑完前不睡眠（caffeinate，佇列結束自動解除）。
- 開跑前檢查記憶體：可用比例、swap、Ollama 是否載入模型、最吃記憶體的程式。**只提醒、不關任何程式**。
- 報告在 `~/ai-studio/logs/queue_<名稱>_<時間>/report.md`，早上照報告驗收（§8）再回報。
- **排序**：先圖（影片要用的起始圖）→ 音樂、音效、配音（模型較小）→ 影片最後（最久、最吃記憶體）。起始圖要先給使用者看過再排影片；使用者說「直接跑」才整條一起排。

**一支完整影片的分工**（每一步誰做）：

| 步驟 | 負責 |
|---|---|
| 腳本、分鏡、標題 | yt-script／ig-reel（文字）；鏡頭配方查 `references/video.md` |
| 起始圖、插畫 | §3 Z-Image |
| AI 影片、長鏡頭 | §6 FastWan（1280×704，佇列夜間跑） |
| 程式動畫、圖表、字卡 | scene_loop／hyperframes／remotion／manim |
| 配樂、音效、配音 | §4 ACE-Step、§5 MOSS＋earshot、§7 VoxCPM2（首選）／Qwen3-TTS／Kokoro |
| 聽打、字幕 | §7b whisper.cpp → srt；燒字幕 §7 或 ffmpeg-skill caption |
| 剪接、拍點、混音 | ffmpeg-skill；口播用 video-editing-skill；音效拍點用 sound-effects |
| 驗收 | §8 抽格、audio_check、earshot `critique`、ffmpeg-skill `check.py` |
| 發佈 | 只交檔案，由使用者自己上傳 |

**編碼設定**（2026-12-15 實測 1080p）：x264 `slow` 比 `medium` 慢 3.6 倍，VMAF 只多 0.14，所以成品一律用 `medium`、crf 17–18。VideoToolbox 硬體編碼快 4–7 倍，但 VMAF 低 3–5 分：只用在預覽版、給手機看的 720p，不用在成品。

## 9. 升級檢查：什麼時候換更好的模型

目前組合是 **2026-11-30** 調查、**2026-12-14** 複查 在「16GB、只用 Apache／MIT／BSD、全部本機」條件下調查的最佳解（詳表與排除原因見 `references/model-watch.md`）。以下情況要先做一次快速檢查，再開始大工作：

- 距離上次調查（`references/model-watch.md` 最上方的日期）超過 60 天；
- 使用者抱怨品質、速度，或說「有沒有更好的」；
- 使用者換了機器（看 `sysctl hw.memsize`、`machdep.cpu.brand_string`）。

檢查方式（只查不裝）：
1. Hugging Face 依類別查熱門／最新模型（text-to-image、image-to-video、text-to-audio、text-to-speech），只看 `license:apache-2.0`、`license:mit` 或 BSD（`bsd-2-clause`、`bsd-3-clause`）。
2. 看 docs.comfy.org 的教學與 ComfyUI release notes 有沒有內建支援新模型。
3. 估記憶體：GGUF 量化後主模型＋文字編碼器要能分開載入、各自 < 約 11GB（16GB 機器 MPS 建議上限 11.84GB）。
4. 有更好的候選就整理成表（模型、授權、檔案大小、預期好處、風險）問使用者，同意後小量實測，比舊的好才換，舊的刪除前也要問。
5. 換完更新 `LICENSES.md`、`setup/models.json`、`references/model-watch.md` 的日期與表格，以及本 SKILL 的速度數字。

## 參考檔

- `references/prompt-quality.md`：各模型的提示詞擴寫規則（A→A+）與 A/B 對照流程
- `references/prompt-recipes.md`：實測勝出的提示詞配方庫
- `references/training-method.md`：訓練流程（參考截圖→檢查清單→一輪只改一件事→量化→換種子驗證→記錄），以及提示詞怎麼疊加才有效
- `training-log.jsonl`：訓練紀錄（AI 工作室與 shorts-pilot 共用）；用 `tools/training/log.py brief／add` 看和記，不要手改

- `references/shorts-prompt-rules.md`：給 shorts-pilot 等自動管線讀的英文精簡版規則（配方改了要同一個 commit 更新）

- `references/image-prompts.md`：Z-Image 提示詞寫法與「沒用的寫法／換方法」
- `references/chinese-text.md`：圖上的中文字怎麼做才不會錯
- `references/audio.md`：音樂、lo-fi、音效細節
- `references/video.md`：FastWan 用法、驗收過的鏡頭配方、「沒用的寫法／換方法」、程式動畫、長播放影片、動漫打鬥
- `references/narrated-video.md`：旁白影片、配音
- `references/subtitles.md`：自動聽打、雙語字幕、硬字幕／軟字幕、YouTube 與 Shorts 的字幕建議
- `references/ears.md`：耳朵（分析、轉文字）的解讀方式與限制
- `references/blender.md`：Blender 建模、動作量化、VRoid 角色、程式生成整個世界、現成 3D 素材的授權規則
- `references/game-assets.md`：遊戲素材清單怎麼列、分給哪條管線
- `references/companion-skills.md`：earshot、ffmpeg-skill、Remotion、Blender、art-consistency、yt-*／ig-* 等其他 skill 的分工
- `references/model-watch.md`：目前最佳組合、被排除的模型與原因、硬體升級時的候選
