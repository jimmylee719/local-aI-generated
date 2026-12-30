# 完整安裝教學

這份教學分成三部分：
1. **只有你能做的步驟**：要輸入密碼或登入帳號，AI 不能也不該代做。
2. **交給 AI 的步驟**：貼一段話給 Claude Code，它會照 repo 裡的 `CLAUDE.md` 自動做完，下載前會先問你。
3. **不用 AI、全部手動**：每一行指令都列出來。

全部本機執行，安裝完成後生成素材不需要網路，也不會上傳你的資料。

---

## 0. 需要什麼

| 項目 | 需求 |
|---|---|
| 電腦 | Apple Silicon Mac（M1 以後），**16GB 統一記憶體以上**（8GB 跑不動影片與音效） |
| 硬碟 | 至少 **75GB** 可用空間（模型約 55GB、軟體約 8GB、暫存與成品） |
| 系統 | macOS 14 以後 |
| 網路 | 安裝時要下載約 55GB；之後可以離線使用 |
| 時間 | 軟體 10–20 分鐘；模型下載看網速（100Mbps 約 1–1.5 小時） |

記憶體更大（24GB、32GB、64GB）也是裝同一套，速度會比較快；適合大記憶體的更強模型列在 `skill/local-media-studio/references/model-watch.md`「值得注意但目前沒採用」，可以請 Claude 幫你評估升級。

---

## 1. 只有你能做的步驟（約 10 分鐘，一次就好）

打開「終端機」（應用程式 → 工具程式 → 終端機），依序做：

### 1-1. 安裝 Homebrew（需要輸入你的 Mac 密碼）

到 <https://brew.sh> 複製首頁那一行安裝指令，貼到終端機執行。輸入密碼時畫面不會顯示字，這是正常的。
如果系統跳出「安裝命令列開發者工具」的視窗，按「安裝」。

裝完後，照終端機最後的「Next steps」把 brew 加進 PATH（通常是兩行 `echo ... >> ~/.zprofile` 和 `eval ...`），然後確認：

```bash
brew --version
```

### 1-2. 安裝 Claude Code 並登入

依官方說明安裝：<https://claude.com/claude-code>（桌面 App 或終端機版都可以），第一次開啟時用你的帳號登入。

### 1-3.（選用）讓 `earshot` 指令找得到

安裝腳本會把 earshot 放在 `~/.local/bin`。如果之後出現「earshot: command not found」，執行一次：

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zprofile && source ~/.zprofile
```

### 1-4.（選用）安裝 Blender：要用控制台的 3D 鏡頭、3D 場景、Blender 才需要

商品轉台、環繞鏡頭這類 3D 動畫影片要用 Blender。圖轉 3D（做出 `.glb`）和成品庫裡的 3D 預覽不需要。到 <https://www.blender.org/download/> 下載 macOS Apple Silicon 版，拖進「應用程式」即可（實測 5.3.1，免費、GPL）。不做 3D 動畫可以跳過。裝在別的位置時，用環境變數 `BLENDER=/路徑/Blender` 指定。

同一個 Blender 也用在「動漫打鬥」（`tools/3d/fight/`）和「程式生成整個世界」（`tools/3d/world_temple_dusk.py`）。世界範例不需要任何額外檔案；動漫打鬥要另外下載 VRoid 官方的 CC0 範例角色（不放在 repo 裡）：

1. 到 OpenGameArt 搜尋「VRoid Studio CC0 models」，下載 `avatarsample_d_0.zip`（女生，約 13.6MB）和 `hairsample_male.zip`（男生，約 15.5MB）。只用官方標明 CC0 的 β 版 AvatarSample_1–4、HairSample 與基本模型；AvatarSample_A–C、Sakurada、Sendagaya **不是** CC0，不要用。
2. 解壓後把 `.vrm` 改名成 `.glb`（例如 `girl_d.glb`、`boy_hair.glb`），放到 `~/Desktop/AI素材/3d/vroid_cc0/`。
3. 執行 `tools/3d/fight/run.sh preview 預覽.png` 確認角色載得進來（預設用 `boy_hair.glb`；換對手用 `ARGS="--foe 角色.glb"`）。

也可以直接對 Claude 說「幫我準備動漫打鬥用的 CC0 角色」，它會列出檔名、大小、授權，你同意後才下載。

> AI 不會代你輸入密碼、登入帳號、接受授權條款，也不需要 sudo（系統管理員權限）。上面三件做完，其他都可以交給 AI。

---

## 2. 交給 AI 安裝（推薦）

1. 在 Finder 建一個空資料夾（例如「AI工作室」），用 Claude Code 打開它。
2. 貼上這段話：

```text
請把 https://github.com/jimmylee719/local-aI-generated 下載到這個資料夾並完整啟用：
照 repo 裡的 CLAUDE.md 檢查我的 Mac、安裝軟體環境（install.sh）、
把要下載的模型清單（檔名、大小、授權）列給我確認後再下載、
安裝全域 skill，最後跑全流程測試，告訴我結果和成品位置。
```

3. Claude 會依序做這些事，每一步都會回報：

| 步驟 | 內容 | 你要做的事 |
|---|---|---|
| 檢查 | `zsh setup/install.sh --check`：晶片、記憶體、硬碟、缺什麼 | 缺 Homebrew 時回到第 1 步 |
| 軟體 | `zsh setup/install.sh`：ffmpeg、whisper-cpp、OpenCC、ComfyUI v0.49.0、各獨立環境、earshot | 等就好（不需要密碼） |
| 模型清單 | `python3 -I setup/download_models.py --list` | **確認後回答「同意」**；也可以只裝部分 |
| 下載模型 | 背景下載，可續傳，逐檔驗證 SHA-256 | 等（可以先做別的事） |
| 全域 skill | 在 `~/.claude/skills/` 建一個指到 `skill/local-media-studio/` 的捷徑 | — |
| 測試 | `zsh examples/smoke-test/run.sh`（約 12 分鐘） | 聽聽看、看看成品 |

4. 完成後直接說要什麼就好，例如：
   - 「幫我生 5 張不同畫風的早安圖」
   - 「做一首 2 分半的 lo-fi 讀書音樂」
   - 「做一組柔和風格的 App 介面音效」
   - 「用中文女聲念這段旁白，配上這張圖做成影片，加繁中字幕」
   - 「讓這張圖動起來 3 秒」「把這張道具圖轉成 3D 模型」

---

## 3. 全部手動安裝（不用 AI）

```bash
# 3-1. 下載專案（放在 ~/ai-studio 最簡單；放別處也行，install.sh 會建捷徑）
git clone https://github.com/jimmylee719/local-aI-generated.git ~/ai-studio
cd ~/ai-studio

# 3-2. 檢查機器
zsh setup/install.sh --check

# 3-3. 安裝軟體環境（約 8GB，10–20 分鐘，可重複執行）
zsh setup/install.sh

# 3-4. 看模型清單，再下載（可續傳、會驗證 SHA-256）
python3 -I setup/download_models.py --list
python3 -I setup/download_models.py                       # 全部，約 55GB
#   或只裝部分，例如：
#   python3 -I setup/download_models.py --only image music voice-zh ears listen

# 3-5. 安裝 Claude Code 全域 skill（之後在任何資料夾都能直接說要做什麼）
#     用捷徑不用複製：之後 git pull 就是最新版，不會漏同步（已有舊的複本先比對、移走再建）
mkdir -p ~/.claude/skills && ln -s "$PWD/skill/local-media-studio" ~/.claude/skills/local-media-studio

# 3-6. 全流程測試
zsh examples/smoke-test/run.sh

# 3-7. 開啟控制台（install.sh 已建立 App；沒有的話先跑 zsh setup/make-console-app.sh）
open ~/ai-studio/"AI 工作室.app"
```

裝好之後完全不用 Claude 也能用：雙擊「AI 工作室.app」，在網頁表單裡操作全部功能。說明見 [控制台使用手冊](CONSOLE.md)。成品資料夾可以在控制台的「設定」改。

只裝部分模型也可以開控制台：沒裝的功能會在選單上標「未安裝」，「設定」會列出要補裝哪一組。

### 模型分組（`--only` 可用的名稱）

| 組 | 內容 | 大小 | 授權 |
|---|---|---|---|
| `image` | Z-Image-Turbo（生圖）＋文字編碼器＋VAE | 7.5GB | Apache-2.0 |
| `image-control` | 固定姿勢／背面圖的 ControlNet | 2GB | Apache-2.0 |
| `music` | ACE-Step 1.5 turbo（音樂、歌曲） | 10GB | MIT |
| `video` | FastWan2.2 5B（圖生影片） | 9.2GB | Apache-2.0 |
| `video-control` | 3D 動畫轉寫實影片（照輪廓線走）＋加速檔；需要先裝 `video` | 4.9GB | Apache-2.0 |
| `sfx` | MOSS-SoundEffect v2.0（照描述生音效） | 11.2GB | Apache-2.0 |
| `voice` | Kokoro-82M（英文配音） | 0.35GB | Apache-2.0 |
| `voice-zh` | Qwen3-TTS 1.7B（中文等 10 語配音） | 4.5GB | Apache-2.0 |
| `voice-vox` | VoxCPM2 8-bit（用一句話描述聲音的配音） | 3.2GB | Apache-2.0 |
| `ears` | Whisper large-v3-turbo（聽打、字幕） | 0.87GB | MIT |
| `listen` | earshot 聆聽模型 CLAP＋AST（讓 AI 判斷聲音） | 1.1GB | Apache-2.0／BSD-3-Clause |
| `3d` | TripoSR（圖轉 3D） | 1.7GB | MIT |

earshot 本身做音效不需要模型（UI 音、環境聲、腳步等，約 2 秒一個）。

---

## 4. 確認安裝成功

```bash
cd ~/ai-studio
zsh setup/install.sh --check                        # 每一項都是 ✓
python3 -I setup/download_models.py --verify        # 最後一行「全部完成」
```

測試成品在 `~/Desktop/AI素材/{images,music,sfx,videos,voice}/toolkit-demo/`。

再雙擊 `~/ai-studio/AI 工作室.app`。瀏覽器打開控制台後，按左下角「設定」，每一項都顯示「可以用」就代表一切就緒。第一次想試的話，在首頁選「寫實短影音」，從第一步生一張圖開始（約 2 分鐘）。

---

## 5. 常見問題

| 狀況 | 解法 |
|---|---|
| `brew: command not found` | Homebrew 沒裝好或沒加進 PATH：重看 1-1 最後的「Next steps」 |
| `earshot: command not found` | 做 1-3 |
| 下載中斷 | 重跑 `python3 -I setup/download_models.py`，會從斷點續傳 |
| 「大小或雜湊不符」 | 那個檔案已自動刪除，重跑即可 |
| 生圖或影片很慢、卡住 | 關掉其他吃記憶體的 App 與本機 LLM（例如 Ollama 的模型先卸載）；同時只跑一條管線 |
| ComfyUI 開不起來 | `scripts/start-comfyui.sh` 看錯誤；它只聽 127.0.0.1（本機），不會開放到網路 |
| 控制台的功能標「未安裝」 | 按左下角「設定」，照那一列的指令補裝，再重新整理網頁 |
| 更新後控制台還是舊畫面 | 按左下角「關閉工作室」再重開 App |
| 3D 鏡頭一直在等 | 16GB 一次只跑一個 Blender，會等別的算完自動開始；原因寫在那一項的紀錄裡 |
| 硬碟不夠 | 用 `--only` 只裝需要的組；不需要影片可以先不裝 `video` |
| 出現 `SoX could not be found` | 中文配音的無害提示，可以忽略 |

## 5b. 讓 Claude 每次都選對工具（skill 不要裝太多）

Claude Code 每次對話開始時，會讀一份「已安裝 skill 清單」來決定用哪個。**清單太長時，大部分 skill 的說明會被截掉、只剩名字**，Claude 只能靠名字猜，就容易選錯；名字很通用的 skill（例如 `image`、`video`）還會把「生一張圖」「做支影片」搶去，改走雲端付費服務。

建議：
1. **影音圖文只留一個總入口**：`local-media-studio`。它的說明涵蓋圖片、音樂、音效、影片、配音、字幕、遊戲美術、3D、Blender，沒說「本機」也會被選中；其他專門 skill 的分工寫在 `skill/local-media-studio/references/companion-skills.md`。
2. **停用或移除會搶入口的通用生成 skill**，特別是導向雲端的（例如會把生圖、生影片直接導向雲端服務的通用 skill），以及跟你工作無關的大型外掛（業務、財務、法務、客服等）。
3. **同功能只留一份**：同一個 skill 同時裝在個人資料夾和外掛裡，只留一份。
4. 總數盡量壓在 **150 個以內**，Claude 才看得到每個 skill 的完整說明。
5. 改完要**開新對話**才會生效。驗證方式：新對話說「生一張森林裡的貓」，看 Claude 第一個用的是不是 `local-media-studio`。

外掛（plugins）在 Claude 桌面 App 的外掛設定裡開關；個人 skill 在 `~/.claude/skills/`，刪除前可以先移到垃圾桶。

## 6. 更新與移除

- **更新**：在專案資料夾 `git pull`，再跑一次 `zsh setup/install.sh` 和 `python3 -I setup/download_models.py`（只會補新的部分），全域 skill 是捷徑，會跟著更新（以前用複製的，請照 3-5 換成捷徑）。控制台開著的話，按左下角「關閉工作室」再重開，新功能就會生效；改了什麼，點左下角的版本號看。
- **移除**：刪除專案資料夾（含「AI 工作室.app」與 settings.json）、`~/ai-studio` 捷徑、`~/.claude/skills/local-media-studio`，以及 earshot 的聆聽模型快取 `~/.cache/earshot`。成品在 `~/Desktop/AI素材`，要不要留由你決定。

## 7. 授權與規則摘要

- 模型全部是 Apache-2.0、MIT 或 BSD（2／3-Clause）這類寬鬆授權，成品可以商用；明細與來源在 `LICENSES.md`。
- ComfyUI 擴充節點只從官方 Registry 安裝；ComfyUI 只聽本機 127.0.0.1。
