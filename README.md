<div align="center">

# 🎬 本機 AI 影音圖文工作室

### 專為 **Apple M6・16GB** Mac 打造的最強免費地端 AI 生成工作室

圖片・音樂・音效・影片・中英配音・雙語字幕・遊戲素材・3D 動畫 —— **全部離線、全部免費、可商用**

![Apple Silicon](https://img.shields.io/badge/Apple%20Silicon-M6%20%C2%B7%2016GB-black?logo=apple)
![Offline](https://img.shields.io/badge/100%25-%E9%9B%A2%E7%B7%9A%E6%9C%AC%E6%A9%9F-2ea44f)
![Models](https://img.shields.io/badge/%E6%A8%A1%E5%9E%8B-Apache--2.0%20%2F%20MIT-blue)
![Cost](https://img.shields.io/badge/%E8%B2%BB%E7%94%A8-%E5%85%8D%E8%B2%BB-orange)
![License](https://img.shields.io/badge/%E7%A8%8B%E5%BC%8F%E7%A2%BC-MIT-green)
![Claude Code](https://img.shields.io/badge/Claude%20Code-%E4%B8%80%E5%8F%A5%E8%A9%B1%E5%AE%89%E8%A3%9D-d97757)

**[English](README.en.md)** ・ **[安裝教學](docs/INSTALL.md)** ・ **[控制台（不用 Claude）](docs/CONSOLE.md)** ・ **[使用教學](docs/TUTORIAL.md)** ・ **[模型與實測速度](#搭載的模型與實測速度)** ・ **[授權](LICENSES.md)**

</div>

> Free, fully offline AI media studio tuned for a 16GB Apple Silicon (M6) Mac: images, music, sound effects, image-to-video, English & Chinese voice-over, bilingual subtitles, game assets and 3D-to-photoreal video — Apache-2.0 / MIT models only, installed and driven by Claude Code with one sentence.

![AI 工作室首頁：每條製作流程畫成一條時間軸](docs/images/console-home.jpg)

## 為什麼選這套

- **為 16GB 調到極限**：每個模型都在 16GB 統一記憶體上實測過量化版本、速度與品質，挑出這個規格下「最強又跑得動」的組合；記憶體不夠的大模型直接排除，不讓你踩坑。
- **免費、離線、資料不外流**：沒有訂閱、沒有點數、不用 API key；未發表的研究、公司資料、遊戲美術都不會離開你的電腦。
- **可以商用**：只用 Apache-2.0、MIT、BSD 這類可商用的寬鬆授權模型，每個模型的授權查核都記在 [`LICENSES.md`](LICENSES.md)。
- **用說的就好**：搭配 Claude Code 的全域 skill，「做 10 首 lo-fi」「幫遊戲做一組金幣音效」「把簡報做成中英字幕影片」直接講，它會照實測過的參數、踩過的坑與驗收方法完成。
- **會自己檢查品質**：AI「耳朵」把聲音變成數字（速度、調性、破音、念錯字、像不像描述），出圖會做總覽圖檢查；數據正常不代表好聽，最後仍請你確認。
- **提示詞越練越好**：每種素材都一輪只改一個地方、並排比較，把評為最好的提示詞寫成實測配方（例如寫實貓咪走路、摸貓的影片「每一幀不失真」），Claude 之後一律照配方寫；和社群自動化共用同一份訓練紀錄，兩邊學到的加在一起，見[越用越好：訓練迴圈](#越用越好訓練迴圈)。
- **會跟著升級**：定期在 Hugging Face 複查新模型（每週一次），比現在的好、而且 16GB 跑得動才換。

## 能做什麼

| | 功能 | 模型 | 實測（M6・16GB） |
|---|---|---|---|
| 🖼️ | 圖片：插畫、角色、封面、商品圖；固定姿勢、局部重繪、修正中文字 | Z-Image-Turbo 6B＋ControlNet | 1024² 約 65 秒 |
| 🎵 | 音樂與歌曲：BGM、lo-fi、有歌詞的歌、1 小時長播放合輯 | ACE-Step 1.5 turbo | 30 秒曲約 75 秒 |
| 🔊 | 音效：照描述的特定音效＋整組 UI／遊戲音、循環環境聲 | MOSS-SoundEffect v2.0＋earshot | 1.5 分鐘／個；earshot 2 秒／個 |
| 🎬 | 圖生影片、多段串接長影片、無縫循環動畫 | FastWan2.2 5B（3 步蒸餾） | 3.4 秒片段 80 秒起 |
| 🗣️ | 配音：中英文旁白與角色（首選 VoxCPM2，一句話描述就能做出聲線）、日韓文與方言；長旁白會自動檢查有沒有忽高忽低 | VoxCPM2、Qwen3-TTS 1.7B、Kokoro-82M | 約即時速度或更快 |
| 💬 | 自動聽打字幕、英文＋繁中雙語字幕、旁白簡報影片 | Whisper large-v3-turbo | 36 秒語音不到 2 秒 |
| 🎮 | 遊戲素材：素材清單規劃、方向圖、頭像、卡牌、地板磚、遊戲音效 | 以上組合 | — |
| 👄 | **圖片說話**：一張角色圖＋英文錄音，嘴型對上每個音，會眨眼和點頭，長相不變（`tools/video/talkface/`，控制台「圖片說話」） | 不用模型（macOS 臉部偵測＋espeak-ng） | 7 秒影片約 11 秒 |
| 📖 | **故事短片**：一份劇本做成對話故事片，含分鏡圖、角色配音、對嘴、學習小卡、中英字幕（`tools/video/storyfilm/`） | 用上面的圖、配音、配樂模型 | 合成本身不用模型 |
| 🎞️ | **3D 影片轉寫實**：Blender 定動作和鏡頭，AI 換成照片質感（`tools/video/realize.py`，控制台「3D 轉寫實」） | Wan2.2-Fun-5B-Control＋FastWan 加速檔、Z-Image | 每 3.4 秒約 10 分鐘（960×544） |
| 🎥 | 3D 動畫影片：商品轉台、環繞、推鏡（Blender 背景渲染） | Blender（GPL 軟體，不是模型） | 寫實 15 秒／格；快速 0.7 秒／格 |
| 🥊 | 動漫打鬥：兩個 CC0 VRoid 角色在八角籠對打，閃拳、直拳命中、慢動作，含卡通光影、表情、衝擊特效與音效 | Blender＋VRoid CC0 角色 | 3.2 秒 1080p 60 格，一個指令出片 |
| 🌅 | 一層一層加到寫實的風景短片：純色塊 → 材質 → 反射 → 水波 → 霧 → 逆光 → 真鏡頭（`tools/3d/dawn_lake/run.sh`） | Blender Cycles 全程式建模、水波方程、光線追蹤反射 | 56 秒直式 1080p 約 1.7 小時 |
| 🚵 | 高速追車短片：空拍追登山車 → 定格掃描 3D 分層 → 俯衝進第一人稱 → 慢動作飛躍（`tools/3d/ridge_chase/run.sh`，可再變成寫實版） | Blender 程式建模＋深度動態模糊；寫實版加 Wan2.2-Fun-5B-Control | 25 秒 1080p 約 1 小時；寫實版再加約 1.5 小時 |
| 🏯 | 程式生成整個世界：地形、建築、櫻花樹、草、動物、天空全用 Python 蓋，不下載任何素材 | Blender 幾何節點 | 720×1280 約 1.4 秒／格 |
| 👂 | AI 耳朵：音樂分析、語音轉文字、音效像不像描述 | librosa、earshot 聆聽模型 | 數秒 |

所有模型都是 **Apache-2.0、MIT 或 BSD 授權**（earshot 的分析模型 AST 為 BSD-3）。組合是 **2026-11-30** 調查、之後每週複查，在「16GB、只用 Apache/MIT、全部本機」條件下的最佳解；有更好的模型推出時，搭配的 Claude skill 會提醒你檢查（見〈升級〉）。

---

> 🛠 **安裝：看 [完整安裝教學](docs/INSTALL.md)**（哪些步驟要自己做、哪些交給 AI、全部手動的指令）。
> 📘 **第一次使用？請看 [完整教學](docs/TUTORIAL.md)**：安裝、各功能怎麼跟 Claude 說、成品在哪、商用規則、常見問題。

## 不用 Claude：本機控制台 App

裝好之後雙擊 **`~/ai-studio/AI 工作室.app`**，瀏覽器會打開一個只在你電腦上跑的控制台（`http://127.0.0.1:8790`）。首頁把常見成品排成製作流程，照著色塊一步步做，上一步的成品會自動帶到下一步；也可以直接選單一功能。

![無縫循環：在圖上框出會動的地方](docs/images/console-tool.jpg)

| | 功能 | 做什麼 |
|---|---|---|
| 畫面 | 圖片 | 點選風格、鏡頭、構圖、光線、調色，即時組成英文提示詞；可固定種子 |
| | 修圖 | 在圖上塗掉不滿意的地方重畫，或整張換畫風、光線 |
| 影片 | 圖生影片 | 動作＋運鏡＋穩定鎖定，3.4–15 秒（自動串接） |
| | 短片 | 13 種片型 × 6 套分鏡模板，畫面、配音、中英字幕、配樂、調色一次做完 |
| | 3D 轉寫實 | 放一支 3D 影片，動作和鏡頭不變，畫面變成照片質感；可先看一格 |
| | 圖片說話 | 一張角色圖加一段英文錄音，嘴型對上每個音，會眨眼和點頭；可先看一格 |
| | 無縫循環 | 在圖上框出燈光、熱氣、火、雨、水波，做成首尾相接的 1080p 背景動畫 |
| 聲音 | 音樂、配音、音效 | 16 種曲風範本；固定旁白聲音或一句話描述聲線；環境聲與動作音效 |
| 3D | 3D 鏡頭 | 即時取景器調構圖，選打光和運鏡，算成影片（需另裝 Blender） |
| | 3D 場景 | 程式建好的完整場景，選一個直接算（需另裝 Blender） |
| | Blender | 讀出骨架、動作、面數；一鍵轉台、算動作、匯出與驗收 `.glb`；沙盒裡跑 Python |
| 完成 | 後製合成、自動字幕 | 任何影片加旁白、自動壓低的配樂、中英字幕 |
| | 長播放 | 循環畫面加一批音樂，接成最長 3 小時的影片，附曲目時間軸 |

- **成品庫**：搜尋、分類、放大、直接轉動 3D 模型、看當時的描述、用同樣設定再做、送到下一個功能、移到垃圾桶。
- **回放**：每次生成都自動錄下每一步的畫面和當次的提示詞，用來對照「這樣寫會得到什麼」。不會自己存檔，想留的再存成影片。
- **排隊**：一次跑一項，可以排很多項去睡覺；關掉網頁也會做完，之後自動關閉引擎釋放記憶體。
- **看得到狀況**：記憶體剩多少、誰在用、硬碟剩多少、哪些功能還沒裝。

完整說明見 **[docs/CONSOLE.md](docs/CONSOLE.md)**。

## 快速開始（新用戶）

需要：Apple Silicon Mac（16GB 以上）、約 70GB 硬碟空間、[Homebrew](https://brew.sh)（要你自己裝，需輸入密碼）、[Claude Code](https://claude.com/claude-code)（要你自己登入）。其餘交給 AI，詳見 [安裝教學](docs/INSTALL.md)。

1. 建一個空資料夾，用 Claude Code 打開它。
2. 對 Claude 說：

   > 請把 https://github.com/jimmylee719/local-aI-generated 下載到這個資料夾並啟用

3. Claude 會依 repo 裡的 `CLAUDE.md`：檢查你的 Mac → 安裝軟體環境 → 列出要下載的模型（約 53GB，會先問你）→ 自動下載並驗證 → 安裝全域 skill → 跑一次全流程測試。
4. 完成後，直接說你要什麼素材就好，例如：
   - 「幫我生 5 張不同畫風的早安圖範本，媽媽、小男孩和一隻長頸鹿」
   - 「做 10 首 lo-fi 讀書音樂，每首 2 分半」
   - 「生一段雨打在窗戶上的音效」
   - 「讓這張圖動起來，3 秒」
   - 「把這份簡報做成 4 分鐘的英文旁白影片，加中英字幕」
   - 「幫我的遊戲做一組 UI 音效、金幣音效和 4 個方向的角色圖」
   - 「用溫柔的女聲念這段中文介紹」

### 手動安裝（不用 Claude 也可以）

```bash
git clone https://github.com/jimmylee719/local-aI-generated.git ~/ai-studio
cd ~/ai-studio
zsh setup/install.sh                          # 軟體環境（約 8GB）
python3 -I setup/download_models.py --list    # 看模型清單與大小
python3 -I setup/download_models.py           # 下載全部模型（約 53GB，可續傳、會驗證 SHA-256）
mkdir -p ~/.claude/skills && ln -s "$PWD/skill/local-media-studio" ~/.claude/skills/local-media-studio   # Claude Code 全域 skill（用捷徑，git pull 後自動是最新版）
zsh examples/smoke-test/run.sh                # 全流程測試（約 12 分鐘）
open ~/ai-studio/"AI 工作室.app"              # 開控制台（install.sh 已建立；沒有的話 zsh setup/make-console-app.sh）
```

clone 到別的位置也可以：`install.sh` 會把 `~/ai-studio` 建成捷徑指過去（所有腳本預設找 `~/ai-studio`，也可用環境變數 `AI_STUDIO`、`AI_OUTPUT` 改）。成品預設存在 `~/Desktop/AI素材/`，可以在控制台「設定」改。

---

## 搭載的模型與實測速度

| 功能 | 模型 | 授權 | 檔案 | 實測（Apple M6、16GB） | 在哪裡跑 |
|---|---|---|---|---|---|
| 圖片 | [Z-Image-Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo) 6B（GGUF Q5_K_M）＋ Qwen3-4B 文字編碼器 | Apache-2.0 | 7.5 GB | 1024×1024 約 65 秒 | ComfyUI |
| 姿勢控制 | Z-Image-Turbo Fun ControlNet Union 2.1 lite | Apache-2.0 | 2.0 GB | 約 100–250 秒 | ComfyUI |
| 音樂 | [ACE-Step 1.5](https://huggingface.co/ACE-Step/Ace-Step1.5) turbo | MIT | 10.0 GB | 30 秒曲子約 75 秒 | ComfyUI |
| 音效 | [MOSS-SoundEffect v2.0](https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0) | Apache-2.0 | 11.2 GB | 約 1.5 分鐘／個 | 獨立環境 `sfx-env` |
| 日常音效＋聆聽 | [earshot](https://github.com/Leonxlnx/earshot)（工具）＋聆聽模型 CLAP／AST | MIT（AST 為 BSD-3） | 1.1 GB | 約 2 秒／個 | UI 音整組、循環環境聲；並讓 AI 用數字判斷聲音（`install.sh` 會裝） |
| 配音備用（日韓文、方言） | [Qwen3-TTS 1.7B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) | Apache-2.0 | 4.5 GB | 約 1 秒做 1 秒語音 | 獨立環境 `tts-zh-env`，`scripts/gen-voice-zh.py` |
| 配音首選（中英文、可描述聲音） | [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2)（MLX 8-bit） | Apache-2.0 | 3.2 GB | 約 1 秒做 1 秒語音，記憶體約 6GB（一兩句一段） | 獨立環境 `voxcpm-env`，`scripts/gen-voice-vox.py` |
| 影片 | [FastWan2.2-TI2V-5B](https://huggingface.co/FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers)（Wan2.2 5B 三步蒸餾版，GGUF Q6_K） | Apache-2.0 | 9.2 GB（含 UMT5 編碼器、VAE） | 640×352、3.4 秒：80 秒；960×544：約 4 分鐘 | ComfyUI |
| 英文配音 | [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | Apache-2.0 | 0.35 GB | 約 4 倍即時速度 | 獨立環境 `tts-env` |
| 耳朵：語音轉文字 | [Whisper large-v3-turbo](https://huggingface.co/ggerganov/whisper.cpp)（whisper.cpp，Q8_0） | MIT | 0.87 GB | 36 秒語音不到 2 秒 | whisper-cli（Homebrew） |
| 耳朵：音樂分析 | librosa | ISC | — | 3 分鐘的歌約 10 秒 | 獨立環境 `sfx-env` |
| 3D 影片轉寫實 | [Wan2.2-Fun-5B-Control](https://huggingface.co/QuantStack/Wan2.2-Fun-5B-Control-GGUF)＋[FastWan 加速檔](https://huggingface.co/Kijai/WanVideo_comfy) | Apache-2.0 | 4.9 GB | 81 格約 7 分鐘（960×544，不含參考圖） | ComfyUI |
| 字幕、旁白影片、lo-fi 後製 | 本專案的程式（PIL＋ffmpeg） | — | — | 1080p30，約 1 分鐘渲染 1 分鐘影片 | ComfyUI 的 Python 環境 |

速度比較：同一張圖、同樣 640×352、81 格的影片，原本的 Wan2.2 5B（20 步）要 616 秒，FastWan 只要 80 秒（7.7 倍），動作也更完整。

完整的檔案清單、來源網址、大小、SHA-256 在 [`setup/models.json`](setup/models.json)，授權查核紀錄在 [`LICENSES.md`](LICENSES.md)。

---

## 架構：哪些在 ComfyUI 裡、哪些不在

```
                       你（或 Claude）寫的 jobs.json / project.json
                                        │
        ┌───────────────────────────────┼────────────────────────────────┐
        ▼                               ▼                                ▼
  ComfyUI（127.0.0.1:8188）        sfx-env（Python 3.12）           tts-env（Python 3.12）
  scripts/gen-batch.py   圖片       scripts/gen-sfx.py  音效          tools/narrated-video/tts.py
  scripts/gen-inpaint.py 局部重繪   MOSS-SoundEffect v2.0             Kokoro-82M 英文配音
  scripts/img2img.py     圖生圖                                        ＋每句時間軸 timing.json
  scripts/gen-music.py   音樂                                                 │
  scripts/gen-wan-i2v.py 影片                                                  ▼
        │                               │                    tools/narrated-video/render.py
        ▼                               ▼                    （背景插畫＋圖表動畫＋雙語字幕）
  ~/Desktop/AI素材/images, music,   ~/Desktop/AI素材/sfx     tools/narrated-video/concat.py
  videos                                                     tools/subtitles/burn_subs.py
                                                                     │
                                                                     ▼
                                                        ~/Desktop/AI素材/videos（_sub／_nosub＋srt）
```

**ComfyUI** 是開源（GPL-3.0）的「工作台」：負責把載入模型、編碼、取樣、解碼、存檔一步步串起來，並管理記憶體。它本身不含 AI 模型；你放進 `comfyui/models/` 的模型才是核心。本專案的腳本透過它的本機 API（只聽 127.0.0.1）送工作，你也可以在瀏覽器打開 http://127.0.0.1:8188 用側邊欄的工作流程手動操作：第一次請開 `預設工作流程_z-image-turbo_GGUF` 並關掉其他分頁，之後每次打開都會自動恢復。**不要用 ComfyUI 內建的 Z-Image 範本**，它預設載入 16GB Mac 放不下的原版 bf16 模型，會顯示「找到 2 個問題」（詳見 [教學第 11 章](docs/TUTORIAL.md#第-11-章自己打開-comfyui-手動操作選用)）。

**不在 ComfyUI 裡的部分**，各自有獨立的 Python 環境，彼此不衝突：

- **音效 `sfx-env`**：MOSS-SoundEffect 的官方程式碼（`vendor/moss-tts`，固定 commit）＋釘選版本的套件。`gen-sfx.py` 在不改官方程式碼的前提下，加了幾個讓它能在 Mac（MPS）跑的修正，並且只讀權重、不連網。跑音效前先讓 ComfyUI 釋放記憶體（`POST /free`，煙霧測試腳本示範了怎麼做）。
- **配音 `tts-env`**：Kokoro＋misaki（英文發音）＋espeak-ng（字典外的單字）。`tts.py` 一句一句生成，記錄每句的開始與結束時間，字幕就照這個時間軸對齊。
- **字幕與影片合成**：`render.py` 用 PIL 畫每一格（背景慢慢推近、卡片／數字／長條圖／時間軸動畫、底部雙語字幕），用 ffmpeg 編碼並混入配音；一次輸出「燒字幕版」與「無字幕版」，加上英文、中文、雙語三種 `.srt`。任何現成影片也能用 `burn_subs.py` 加字幕（ffmpeg 有 libass 就一次燒好，沒有才逐格畫；`--soft` 做成可開關的字幕軌）。

---

## 各功能怎麼用

給 Claude 用時只要用說的；以下是背後的指令，自己用也可以。所有工作檔範例在 [`examples/smoke-test/`](examples/smoke-test/)。

### 圖片
```bash
scripts/comfyui-open.sh                                   # 背景啟動 ComfyUI（已開就略過）
python3 -I scripts/gen-batch.py examples/smoke-test/image_jobs.json
```
- 提示詞用英文。CFG 1 時反向提示無效；寫 "no text" 反而會出現字 → 直接刪掉會引出文字的詞。
- 圖上的中文字常被寫成簡體或錯字：用 `tools/images/text_overlay.py` 擦掉重寫（蘋方繁體）。
- 更多踩過的坑：[`skill/local-media-studio/references/image-prompts.md`](skill/local-media-studio/references/image-prompts.md)、[`chinese-text.md`](skill/local-media-studio/references/chinese-text.md)

### 音樂
```bash
python3 -I scripts/gen-music.py examples/smoke-test/music_jobs.json
~/ai-studio/sfx-env/bin/python -I tools/audio/lofi_fx.py in.mp3 out_prefix   # lo-fi 質感＋-14 LUFS 母帶（選用）
```

### 音效
```bash
~/ai-studio/sfx-env/bin/python -I scripts/gen-sfx.py examples/smoke-test/sfx_jobs.json
```

### 影片
```bash
~/ai-studio/comfyui/.venv/bin/python -I scripts/gen-wan-i2v.py examples/smoke-test/video_jobs.json
```
- 一段 81 格＝3.4 秒（24fps）。寫 `static camera`、一段只寫 1–2 個動作。
- 預設 1280×704（模型原生解析度，約 10 分鐘／段，畫質優先、適合排在半夜）；白天急用改 `"w": 960, "h": 544`（約 4 分鐘）。用分塊解碼，16GB 不會記憶體不足。
- 已知限制：後半段顏色會偏離原圖；畫面裡的字會變亂碼 → 用沒有字的圖做，字後製疊上。
- **顏色鎖定**：每段開頭約 0.25 秒會跳色，`tools/video/color_lock.py 輸入 輸出 [--ref 起始圖]` 去掉並鎖回穩定的顏色（控制台的短片流程會自動做）。
- **直式短影音**用 704×1280，細節比 544×960 好很多（約 2.2 倍時間）。
- **寫實動物的實測配方**（走路貓、摸貓，評為「每一幀不失真、跟真貓一樣」）：完整提示詞與寫法在 [`references/video.md`](skill/local-media-studio/references/video.md)§3b「寫實貓走路」、§3c「摸貓」。重點是動作提示照「生成出來的起始圖」寫、會動的部位幅度小且跟著身體走、加一句鎖住長相、結尾固定寫鏡頭與光線穩定。
- 這個 3 步模型不理會「慢一點」這類字；要慢就後製：`ffmpeg -i in.mp4 -vf "minterpolate=fps=36:mi_mode=mci:mc_mode=aobmc:vsbmc=1,setpts=1.5*PTS,fps=24" out.mp4`（放慢 1.5 倍，摸貓鏡頭最自然）。

### 英文配音＋雙語字幕的旁白影片
```bash
export PHONEMIZER_ESPEAK_LIBRARY=/opt/homebrew/lib/libespeak-ng.dylib
P=examples/narrated-video/project.json
~/ai-studio/tts-env/bin/python -I tools/narrated-video/tts.py $P
~/ai-studio/comfyui/.venv/bin/python -I tools/narrated-video/render.py $P
~/ai-studio/comfyui/.venv/bin/python -I tools/narrated-video/concat.py $P
```
寫法（元素類型、發音修正、控制總長）：[`references/narrated-video.md`](skill/local-media-studio/references/narrated-video.md)

### 超過 3.4 秒的影片（多段串接）
```bash
~/ai-studio/comfyui/.venv/bin/python -I tools/video/chain_i2v.py chain.json   # 例：15 秒＝5 段，1280×704 約 50 分鐘（960×544 約 20 分鐘）
```
每段用上一段校色後的最後一格接下去。動作連貫，但越後面越偏離起始圖（飽和度變高、背景可能多出東西）。

### 耳朵：讓 Claude「聽」
```bash
PY=~/ai-studio/sfx-env/bin/python
$PY -I tools/ears/listen.py analyze 歌.mp3            # 速度、調性、響度與起伏、亮度、段落
$PY -I tools/ears/listen.py transcribe 影片.mp4 --lang zh --subs   # 轉文字＋字幕用 srt（中文自動轉繁體）
$PY -I tools/ears/listen.py compare A.mp3 B.mp3      # 粗略相似度
```
Claude 本身聽不到聲音；這些工具把聲音轉成數字與文字，讓它能檢查速度、起伏、配音念錯的字（例如 AI 把 Xience 念成像「Zion's」）。好不好聽仍要人判斷。解讀方式：[`references/ears.md`](skill/local-media-studio/references/ears.md)

### 3D 影片轉寫實
```bash
cat > real.json <<'J'
{"video": "~/Desktop/我的3D影片.mp4", "name": "ridge_real", "folder": "demo",
 "text": "two mountain bikers riding on a narrow dirt trail along a grassy ridge, the near rider in a blue jersey and white helmet"}
J
~/ai-studio/comfyui/.venv/bin/python -I tools/video/realize.py real.json     # 加 "still": true 先看一格
```
AI 做不好大動作和長運鏡，3D 做不出真實質感，這裡把兩個接起來：每段挑一格做成寫實參考圖 → 抽輪廓線 → 照輪廓線的動作生成 → 接回一支影片。最長 20 秒。原片要清楚，不要有動態模糊和字。空拍、跟拍、慢動作效果最好；第一人稱高速往前衝，近處地面會糊。做法與限制：[`references/video.md`](skill/local-media-studio/references/video.md) §3f

### Blender 鏡頭腳本：3D 動畫直接出 MP4
```bash
python3 -I tools/3d/blender_shot.py examples/blender-shot/perfume_turntable.json --still 30   # 先看構圖
python3 -I tools/3d/blender_shot.py examples/blender-shot/perfume_turntable.json             # 出片
```
一個 JSON 寫主體（內建香水瓶／馬克杯，或自己的 .glb）、攝影機運動（轉台、環繞、推近、升降）、燈光風格（白棚、暖色、夜色、夕陽）和背景顏色，有骨架動作的模型可以指定播哪個動作（例如走路，循環到片尾；`--actions 模型.glb` 列出動作），也能出直式 9:16（1080×1920，會自動把整個主體框進畫面）。Blender 不開視窗在背景渲染，再用 ffmpeg 合成 MP4。形狀和顏色從頭到尾不會飄、長度不受限、畫面裡的字是清楚的。需要先從 [blender.org](https://www.blender.org/download/) 安裝 Blender（實測 5.3.1）。速度（1080p）：寫實 Cycles 約 15 秒／格（6 秒影片 35 分鐘，建議排夜間佇列），快速 Eevee 約 0.7 秒／格。

### 會動的 3D 角色：先找現成模型，再跟 YouTube 比動作
做遊戲角色動作時，**先找已經有骨架和動作的現成模型來改**（GitHub、BlendSwap、Quaternius、Sketchfab…），比從零做快得多也準得多。流程：
1. 找模型＋現成動作（授權：CC0 最好；CC BY 要標註作者；CC BY-NC 只能用在不賺錢的作品。**改過不等於沒有版權**，原作授權條件照樣要遵守）。
2. YouTube 找同一個動作的側面影片，抓格當參考（不下載影片）。
3. `tools/3d/motion/` 算動作相似度（剪影、著地、背線），逐關節擬合到不再進步。
4. `tools/3d/ground_to_origin.py`：每個動作的腳底對齊原點，放進遊戲才不會陷進地裡或浮空。
5. `zsh tools/3d/godot_glb_test/run.sh 模型.glb 輸出資料夾`：自動丟進 Godot 4 跑走路、跑步、10 隻同時播，輸出截圖、FPS 報告、影片。

詳細做法與踩過的坑：[`references/blender.md`](skill/local-media-studio/references/blender.md)

### 動漫打鬥：Blender＋CC0 VRoid 角色對打
```bash
tools/3d/fight/run.sh preview 預覽.png    # 9 格＋特寫，先確認姿勢和表情
tools/3d/fight/run.sh full 打鬥.mp4       # 1080p、60 格，含特效與音效；會自動排隊
```
身體大動作（出拳、閃躲、被打中）用 AI 影片模型會變形，改用 Blender 做：全身動作用公式算、腳不會滑、頭髮會甩，加上卡通光影與衝擊特效。角色用 VRoid 官方 CC0 範例模型，**不在 repo 裡**，要自己下載放到 `~/Desktop/AI素材/3d/vroid_cc0/`（步驟見安裝教學 1-4）。音效放 `~/Desktop/AI素材/sfx/fight/`（`knife_swish`、`whoosh_heavy`、`punch_body`、`boom_heavy` 四個 .wav，可以用 earshot 做）；沒有就出無聲影片。配方：[`references/video.md`](skill/local-media-studio/references/video.md) §6。

### 程式生成整個世界：場景不受限於找得到的素材
```bash
B=~/ai-studio/tools/3d/blender   # 會自動排隊，全機一次只跑一個 Blender
$B -b --factory-startup -noaudio -P tools/3d/world_temple_dusk.py -- examples/blender-world/temple_dusk.json out_world
ffmpeg -framerate 24 -i out_world/f%04d.png -c:v libx264 -pix_fmt yuv420p -crf 17 黃昏山寺.mp4
```
範例「黃昏山寺」：29 階石階、三層塔、6 座點亮的石燈籠、4 棵櫻花樹（約 27 萬朵花）、約 21 萬根草、會眨眼的鹿、跳下台階的兔、406 隻螢火蟲、飄落的花瓣、星空與新月，全部由 Python 一層一層蓋出來，沒有下載任何模型或貼圖。設定檔的 `stage` 1–7 可以只渲到某一層，做「粗模 → 細模 → 材質 → 草 → 櫻花 → 黃昏 → 生命」的拆解圖。換掉地形函數、建築與生物骨架，就能蓋出完全不同的世界。做法：[`references/blender.md`](skill/local-media-studio/references/blender.md)「程式生成整個世界」。

### 字幕：自動聽打、中英雙語
```bash
zsh tools/subtitles/auto_subs.sh 影片.mp4 影片_字幕.mp4 zh          # 口白自動聽打 → 繁中字幕燒進影片（--soft 做成可開關字幕軌）
~/ai-studio/comfyui/.venv/bin/python -I tools/subtitles/burn_subs.py in.mp4 out.mp4 --en en.srt --zh zh.srt [--soft]
```
中文聽打自動轉繁體（台灣用詞）、切成每段約 18 字的字幕。雙語：Claude 把聽打的 srt 逐段翻譯（時間軸不動）再一起燒。說明：[`references/subtitles.md`](skill/local-media-studio/references/subtitles.md)

### 無縫循環動畫與 1 小時長播放影片
```bash
~/ai-studio/comfyui/.venv/bin/python -I tools/video/scene_loop.py examples/scene-loop/campfire_real.json loop.mp4   # 插畫 → 30 秒無縫循環
python3 -I tools/video/longplay.py examples/longplay/plan.json all   # 母帶 -14 LUFS、整張合輯＋時間軸、循環畫面＋音樂的 1 小時影片
```
火焰、火星、熱氣、雨、黑膠、燈光、路燈掃光都用程式畫，不會變形；1 小時影片不重新編碼畫面，約 1 分鐘組好。

### 夜間佇列：睡前排好，早上看報告
```bash
python3 -I tools/pipeline/night_queue.py queue.json --dry-run   # 先列出會跑什麼
python3 -I tools/pipeline/night_queue.py queue.json             # 依序跑完
python3 -I tools/pipeline/night_queue.py --preflight            # 只檢查記憶體
```
圖、音樂、音效、配音、影片排成一條依序跑（16GB 同時只跑一條）：換工作前讓 ComfyUI 釋放記憶體、每項有逾時、失敗就接著跑下一項、跑完前 Mac 不睡眠（不改系統設定）。開跑前檢查記憶體與 Ollama，只提醒、不關任何程式。報告在 `logs/queue_<名稱>_<時間>/report.md`。工作檔格式見 [`SKILL.md` §8b](skill/local-media-studio/SKILL.md)。

### 跟其他 Claude skill 分工
本工具包負責**本機生成**；剪接、動態字幕、動畫、音效拍點交給專門的 skill（有裝才用），規則寫在 [`SKILL.md` §7d](skill/local-media-studio/SKILL.md) 與 [`companion-skills.md`](skill/local-media-studio/references/companion-skills.md)：

| 工作 | 交給 | 界線 |
|---|---|---|
| 剪接、直式、平台匯出 | ffmpeg-skill | — |
| 口播剪接（停頓、嗯啊、重拍） | video-editing-skill | 只用本機聽打，不接自動發佈 |
| 動態字幕 | ffmpeg-skill；樣式多時用 subtle | subtle 首次要下載套件與模型，先問 |
| 數學／技術動畫、HTML 動畫 | manim、hyperframes、remotion | Remotion 公司規模大要付費授權 |
| 音效拍點與混音 | sound-effects | 只用內附 CC0 音效 |
| 參考影片節奏、解說剪輯 | video-reference、video-recap | 聽打與配音用本工具包 |

**skill 不要裝太多**：清單太長時 Claude 只看得到名字，通用名稱的生成 skill（如 image、video）會搶走「生圖、做影片」改走雲端。精簡方法見 [安裝教學 5b](docs/INSTALL.md#5b-讓-claude-每次都選對工具skill-不要裝太多)。

聽打一律用本工具包的 whisper.cpp（Metal 加速），產生的 srt 再交給其他 skill。雲端付費的連接器（vidIQ、ElevenLabs、HeyGen、Runway…）預設不用。

成品編碼用 x264 `medium`：2026-12-15 實測 1080p，`slow` 慢 3.6 倍、VMAF 只多 0.14。

---

## 全域 Claude skill

[`skill/local-media-studio/`](skill/local-media-studio/) 是給 Claude Code 的全域技能：安裝流程、每條管線的工作檔格式、實測速度、提示詞的坑、驗收方法、授權與安全規則、以及「什麼時候該換更好的模型」的檢查流程。安裝方式：

```bash
mkdir -p ~/.claude/skills && ln -s "$PWD/skill/local-media-studio" ~/.claude/skills/local-media-studio
```

裝好後在任何資料夾跟 Claude 說要做什麼素材，它就會照這套規則做。

### 越用越好：訓練迴圈

AI 工作室和社群自動化（[shorts-pilot](https://github.com/jimmylee719/shorts-pilot)）是同一套系統的兩半：工作室負責把素材做好，社群那邊每天拿去做片、看成效。兩邊讀寫同一份[訓練紀錄](skill/local-media-studio/training-log.jsonl)。

```mermaid
flowchart LR
  A[開工前<br>先看以前錯在哪] --> B[做素材或 3D 場景]
  B --> C[自動檢查<br>穿模・閃爍・構圖・曝光・音高]
  C --> D[獨立評審<br>先盲看再打分]
  D --> E[記下分數、落差、教訓]
  E --> F[同一種落差第 3 次<br>就做成自動檢查或改範本]
  F --> A
  D --> G[shorts-pilot 上片<br>看觀看與留存]
  G --> A
```

- **有沒有進步看得到**：`python3 -I tools/training/log.py brief blender-scene` 會列出每種落差前半段和後半段各占幾成、怎麼解過。到 2026-12-29，3D 場景第一輪的評審平均從 69 分升到 82 分；做成自動檢查的「曝光」「閃爍」，後半段都沒有再出現。
- **卡住時查以前怎麼解的**：`log.py gap 看不懂`，分數進步最多的排前面。
- 方法全文在 [`references/training-method.md`](skill/local-media-studio/references/training-method.md)。

### 提示詞怎麼練

這套 skill 不是寫完就不動：每次實測出更好的寫法，就寫回 `references/`（例如 `video.md` 的寫實動物配方、`image-prompts.md` 的坑）。練法是固定的：同一張起始圖、同一個 seed，**每輪只改一個地方**，做成左右並排的對照影片，加上逐格總覽與動作量數據，看過再決定留哪個寫法。

- **更新到最新的寫法**：skill 是捷徑，`git pull` 就會生效。以前用複製的，先刪掉 `~/.claude/skills/local-media-studio` 那份複本，再照上面建捷徑，不然會一直用到舊寫法。
- **讓所有素材都走這套**：其他 skill（廣告、Shorts、剪輯…）或雲端生成工具也可能幫你做素材，就用不到練好的寫法。想統一的話，在 `~/.claude/CLAUDE.md` 加一條規則，例如：「圖片、影片、音樂、音效、配音、字幕的生成一律用 skill local-media-studio；其他 skill 只負責企劃與剪輯；雲端生成服務只有我點名時才用。」

## 升級：有更好的模型時

[`references/model-watch.md`](skill/local-media-studio/references/model-watch.md) 記錄目前採用的模型、值得注意但還沒採用的候選（例如 Qwen-Image-2512、HeartMuLa、Wan2.2 14B、mlx-video）、被排除的模型與原因，以及換成 24GB／32GB 機器時可以升級什麼。skill 會在「距上次調查超過 60 天」「你嫌品質或速度」「換了硬體」時先做一次只查不裝的檢查，有更好的選擇再問你要不要試；試過比較好才換。

---

## 規則與安全

- 本專案的程式碼（腳本、工具、skill、文件）採 [MIT 授權](LICENSE)；模型與第三方軟體各依其授權，見 [`LICENSES.md`](LICENSES.md)。
- 只用 Apache-2.0、MIT 或 BSD（2／3-Clause）授權的模型；下載新模型前列出檔名、大小、授權，經同意才下載，並記到 `LICENSES.md`。
- ComfyUI 只聽 `127.0.0.1`（`scripts/start-comfyui.sh`），不要改成對外開放。
- ComfyUI 擴充節點只從官方 [ComfyUI Registry](https://registry.comfy.org) 安裝（目前只有 ComfyUI-GGUF 1.1.10）。
- 16GB 機器同時只跑一條管線；生成前把其他本機 LLM（例如 Ollama）的模型卸載。
- 純 AI 生成內容的著作權保護有限；上傳 YouTube 請勾選「經過修改或合成的內容」，並先私人上傳確認沒有 Content ID 問題。

## 已知限制

- 旁白影片流程（narrated-video）目前仍只接英文 Kokoro；中文旁白先用 VoxCPM2 做好聲音檔再合成。繁體稿會自動轉簡體再送進模型（繁體字容易被唸錯），仍建議用耳朵（Whisper）回聽檢查。
- 影片模型只適合 3–5 秒的短片段；長影片用多段拼接或程式動畫。
- 音質、畫質需要人工確認：Claude 聽不到聲音，數據正常不代表好聽。
- ComfyUI 的 PyTorch：作者機器用的是 nightly（2.16.0.dev20261117）；nightly 會下架，所以 `install.sh` 先裝穩定版，失敗才改 nightly。各環境的實測套件版本在 `setup/requirements-*.lock.txt`。

## 目錄

```
CLAUDE.md                 給 Claude Code 的安裝與使用說明
docs/TUTORIAL.md          給使用者的完整教學（中文）
docs/CONSOLE.md           控制台 App 使用手冊（不用 Claude）＋版本紀錄
tools/console/            控制台：studio_console.py（本機伺服器）、index.html（介面）、presets.json（提示詞積木、範本、說明）
LICENSES.md               模型與軟體授權紀錄
setup/                    install.sh、download_models.py、models.json、fastwan_comfy_shapes.json、套件版本
scripts/                  ComfyUI 啟停、生圖／音樂／音效／影片批次腳本、FastWan 格式轉換
tools/narrated-video/     tts.py、render.py、concat.py（配音＋雙語字幕影片）
tools/subtitles/          burn_subs.py（任意影片加中英字幕：硬字幕／軟字幕）、auto_subs.sh（口白自動聽打成字幕）
tools/audio/              lofi_fx.py、audio_check.py、music_qc.py（音樂自動驗收）、voice_steady.py（長旁白有沒有忽高忽低）
tools/images/             contact_sheet.py、poses.py、text_overlay.py
tools/video/              chain_i2v.py（多段串接長影片）、scene_loop.py（插畫做成無縫循環）、longplay.py（1 小時背景音樂影片＋合輯）
tools/pipeline/           night_queue.py（夜間佇列）、short_film.py（一鍵短片）、post_mix.py（後製合成）
tools/ears/               listen.py（音樂分析、語音轉文字、比較）
tools/3d/                 blender_shot.py（Blender 3D 動畫出片）、fight/（動漫打鬥鏡頭與可重用的 VRoid 人物動作工具）、ridge_chase/（登山車追車短片）、dawn_lake/（一層一層加到寫實的湖景短片）、world_temple_dusk.py（程式生成整個世界）、motion/（跟真實影片比動作相似度、逐關節擬合）、ground_to_origin.py（每個動作腳底對齊地面）、godot_glb_test/（.glb 丟進 Godot 自動驗收）
workflows/                ComfyUI 側邊欄工作流程
examples/                 煙霧測試、旁白影片範例
skill/local-media-studio/ 全域 Claude skill
```
安裝後才會出現、不進 git 的：`comfyui/`（含模型）、`sfx-env/`、`tts-env/`、`tts-zh-env/`、`voxcpm-env/`、`earshot-env/`、`models-tts-zh/`、`models-voxcpm2/`、`vendor/`、`models-sfx/`、`models-ears/`、`logs/`。
