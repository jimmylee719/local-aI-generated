# 給 Claude Code 的說明

這個專案是「本機 AI 影音生成工具包」：在 Apple Silicon Mac（16GB 起）離線生成圖片、音樂、音效、影片、英文配音與中英雙語字幕。使用者通常不是工程師，請用繁體中文、白話回覆。

## 使用者說「下載並啟用」「幫我安裝」時

照 `skill/local-media-studio/SKILL.md` §1 的步驟做，重點：

0. 完整步驟與「哪些要使用者自己做」寫在 `docs/INSTALL.md`：Homebrew（要密碼）、Claude Code 登入只能請使用者做；不要代輸密碼、不要用 sudo。
1. 已經在這個 repo 裡就不用再 clone。先跑 `zsh setup/install.sh --check` 回報機器狀況（晶片、記憶體、硬碟、缺哪些）。
2. 沒有 Homebrew 時，請使用者自己到 https://brew.sh 安裝（要輸入密碼，不要代為輸入或繞過），裝好再繼續。
3. `zsh setup/install.sh`（約 10–20 分鐘，下載約 3GB 套件）。不需要 sudo；失敗時看錯誤訊息修正後重跑，它會跳過已完成的步驟。
4. `python3 -I setup/download_models.py --list`，把各組大小與授權列給使用者（全部約 53GB：圖片 7.5、姿勢控制 2、音樂 10、影片 9.2、3D 轉寫實 video-control 4.9、音效 11.2、英文配音 0.35、中文配音 voice-zh 4.5、描述聲音配音 voice-vox 3.2、耳朵 0.87、聆聽 listen 1.1（含 BSD-3 的 AST））。**使用者同意後**才執行 `python3 -I setup/download_models.py`（可用 `--only` 只裝部分）。下載時間長，用背景執行。
5. 建捷徑 `ln -s "$PWD/skill/local-media-studio" ~/.claude/skills/local-media-studio`（不要複製，複本會過期），讓之後在任何資料夾都能直接說要做什麼素材。若已存在舊版，先比較差異並問使用者是否覆蓋。
6. 跑 `zsh examples/smoke-test/run.sh`（約 12 分鐘，含中文配音與 earshot）驗證全部管線，把結果與成品位置（`~/Desktop/AI素材/*/toolkit-demo/`）告訴使用者。
7. 告訴使用者兩種用法：(a) 雙擊 `~/ai-studio/AI 工作室.app` 開本機控制台，不用 Claude 也能操作全部功能（說明在 `docs/CONSOLE.md`；沒建好就跑 `zsh setup/make-console-app.sh`）；(b) 直接對 Claude 說要做什麼素材，例如「幫我生 5 張早安圖範本」「做一首 3 分鐘的 lo-fi」「把這份簡報做成 4 分鐘的英文旁白影片，加中英字幕」。

## 平常做素材時

創意沒有上限：skill 的配方是用來避坑的，不是天花板。隨時可以自己上網、看 YouTube（只截圖）、讀 GitHub 學新做法，找突破口；安全規則照舊。

一律依 `skill/local-media-studio/SKILL.md` 的規則與步驟（或已安裝的全域 skill `local-media-studio`）。最重要的：

- 模型只用 Apache-2.0、MIT 或 BSD（2-Clause／3-Clause）這類可商用的寬鬆授權（2026-12-18 起含 BSD）；新模型下載前列出檔名、大小、授權，取得同意。
- 刪除任何檔案、超過 10GB 的單一下載、改系統設定、需要 sudo：先問。
- ComfyUI 只聽 127.0.0.1；擴充節點只從官方 Registry 裝。
- 16GB 同時只跑一條管線。`scripts/` 的生成腳本、`tools/video/realize.py` 和 `tools/3d/blender` 會自己排全機的隊（`tools/heavy.py`；印「[排隊]」就是在等別人，不要重送）；其他吃好幾 GB 的指令自己加 `python3 -I tools/heavy.py`。控制台（127.0.0.1:8790）開著時，大工作優先排進控制台佇列（POST /api/jobs，標頭 `X-Studio: 1`），不要另外並行跑。
- 成品資料夾以 `AI_OUTPUT` → `~/ai-studio/settings.json` 的 `output` → `~/Desktop/AI素材` 的順序決定。
- 聽不到的聲音、沒仔細看過的圖，不要說「很好」；照實回報。

## 目錄

- `scripts/`：各管線的批次腳本（gen-batch 圖片、gen-music 音樂、gen-music-best 多版本自動挑選、gen-sfx 音效、gen-wan-i2v 影片、gen-wan-control 3D 轉寫實、gen-inpaint、img2img、ComfyUI 啟停）
- `tools/`：ears（耳朵：音樂分析、語音轉文字）、video（多段串接長影片、無縫循環動畫 scene_loop、1 小時長播放 longplay）、narrated-video（配音＋字幕影片）、subtitles（自動聽打字幕 auto_subs、中英字幕 burn_subs）、audio（lo-fi 後製、音訊檢查）、images（總覽圖、姿勢骨架、中文字修正）
- `tools/console/`：本機控制台（`studio_console.py` 伺服器、`index.html` 介面、`presets.json` 選項與版本紀錄、`lib/` 3D 預覽）。改功能時四處一起更新：介面、`index.html` 的 `HELP`、`presets.json` 版本紀錄、`docs/CONSOLE.md`
- `setup/`：install.sh、download_models.py、models.json（模型清單、大小、SHA-256）、各環境套件版本
- `tools/video/realize.py`：3D 影片轉寫實（參考圖 → 輪廓線 → Fun-Control → 接片），做法見 `skill/local-media-studio/references/video.md` §3f
- Blender 工具（需另裝 Blender）：`tools/3d/blender_shot.py`（商品轉台等 3D 動畫）、`fight/run.sh`（動漫打鬥鏡頭，CC0 VRoid 角色；`fight/vrm_actor.py` 是可重用的人物動作工具）、`ridge_chase/run.sh`（高速追車短片，含寫實版流程）、`dawn_lake/run.sh`（一層一層加到寫實的湖景短片）、`world_temple_dusk.py`（程式生成整個世界），做法見 `skill/local-media-studio/references/blender.md`
- `tools/training/log.py`：共用訓練紀錄。做新題材前 `brief <類型>` 看以前常犯的落差，做完 `add` 記分數與教訓（方法見 `references/training-method.md`）
- `workflows/`：ComfyUI 側邊欄可直接開的工作流程。使用者要手動開 ComfyUI 時，請他第一次開 `預設工作流程_z-image-turbo_GGUF` 並關掉其他分頁（之後瀏覽器會自動恢復）；不要讓他用內建 Z-Image 範本（載入 bf16 原版模型，GGUF 環境會報「找到 2 個問題」）
- `examples/`：煙霧測試、旁白影片、無縫循環場景（scene-loop）、長播放（longplay）範例
- `skill/local-media-studio/`：全域 skill 本體
- 安裝後才會出現（不進 git）：`comfyui/`、`sfx-env/`、`tts-env/`、`tts-zh-env/`、`voxcpm-env/`、`earshot-env/`、`vendor/`、`models-sfx/`、`models-tts-zh/`、`models-voxcpm2/`、`logs/`
