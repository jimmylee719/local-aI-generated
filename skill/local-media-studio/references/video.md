# 影片

## FastWan2.2-TI2V-5B（目前的 AI 影片模型）

- Wan2.2 TI2V-5B 的 DMD 蒸餾版（FastVideo 團隊），3 步出片，Apache-2.0。
- 檔案：`comfyui/models/diffusion_models/FastWan2.2-TI2V-5B-Q6_K-comfy.gguf`（4.14GB），文字編碼器 `umt5-xxl-encoder-Q4_K_M.gguf`，VAE `wan2.2_vae.safetensors`。
- 來源是 stable-diffusion.cpp 格式，`setup/download_models.py` 會自動用 `scripts/fix_sdcpp_gguf.py` 轉換（大矩陣原封不動、519 個小層換存法），轉完 SHA-256 與作者機器上的檔案相同。
- 取樣：`SamplerCustom` + `KSamplerSelect(lcm)` + `ManualSigmas("1, 0.757, 0.522, 0")`，cfg 1。這是 `gen-wan-i2v.py` 的預設。ComfyUI 側邊欄的工作流程是 KSampler lcm 3 步的近似版。

### 實測（Apple M6、16GB，2026-11-30）

| 設定 | 時間 |
|---|---|
| 640×352、81 格（3.4 秒） | 80 秒（舊版 Wan2.2 20 步：616 秒） |
| 960×544、81 格 | 227 秒 |
| 768×768、81 格 | 469 秒 |
| 1280×704、81 格（原生解析度，分塊解碼） | 612 秒 |

### 提示詞

- 英文，描述動作與鏡頭：`static camera` 很重要，不寫容易亂飄。
- 一段只寫 1–2 個動作（打哈欠、舔爪；揮手、微笑）。
- 起始圖要清楚、主體明確；寬高比跟輸出一致（程式會直接縮放）。

### 已知限制

- 第一格與起始圖幾乎相同，但後半段顏色變暗、飽和度改變，細節（例如貓的花色）會變。可做簡單校色（每格的平均與標準差拉回起始圖），能改善一部分顏色，改不回細節。
- 畫面中的文字會變亂碼。
- 動物、人臉在大動作時可能變形；同一張圖換 seed 多跑幾次挑。
- 要更長的影片：多段接起來（每段用上一段最後一格當起始圖），或改用程式動畫。

## 電影感鏡頭配方（2026-12-14 十秒預告第二幕，使用者評為最佳）

使用者說這一鏡「整個畫面真的有電影感，光影效果跟畫面穩定度」最好。

> **2026-12-15 已有更好的 v2**：使用者確認 v2 比原版好（臉從頭到尾有光、背景不漂移）。新做的鏡頭先照 `prompt-recipes.md`「女主角特寫 v2」與 `prompt-quality.md` 影片段；以下原版留作對照。之後要做有電影感、又不會變形的 AI 影片，先照這個配方，再依題材改內容。

**為什麼穩**：特寫只有一個主體，鏡頭不動、只有很小的動作（抬頭、頭髮飄、眼睛睜大）。FastWan 要改變的東西少，臉就不會跑掉。淺景深把背景糊掉，背景的顏色漂移看不出來。光影在起始圖就定好（逆光金邊、灰塵粒子），影片只要維持，不用自己發明。

**1. 起始圖（Z-Image-Turbo，1920×1088）**
- 共用畫風（放 `style`）：`cinematic film still, shot on ARRI Alexa 65, anamorphic lens, Hollywood sci-fi blockbuster, dramatic volumetric light, atmospheric haze, teal and orange color grade, photorealistic, highly detailed`
- 鏡頭內容的寫法：`dramatic close-up portrait of <人物：年齡、髮型、服裝>, standing on <地點> at dawn, looking up at the sky in awe, warm golden rim light on her face, soft dust particles floating in the air, shallow depth of field, <背景> blurred in background, face centered in frame, serious determined expression`
- 重點：特寫、臉置中、一種明確的光源（逆光金邊）、空氣中的粒子、淺景深、明確的表情。當時 seed 7202。

**2. 圖生影片（FastWan，960×544、81 格）**
- 動作提示：`the woman slowly looks up at the sky, her hair blowing in the wind, her eyes widen in awe, light flickers across her face, static camera, subtle slow push in`
- 重點：只寫 2–3 個小動作＋`static camera`＋`subtle slow push in`（很慢的推近，有鏡頭感但不會亂飄）。當時 seed 2。

**3. 後製**
- 從第 8 格開始用（前幾格顏色會跳），取 67 格約 2.8 秒，最後的漂移段不用。
- 放大到 1920 寬，裁成 2.39:1（1920×804，上下黑邊各 138 px）；人像往上移約 110 px，讓眼睛落在上三分之一。
- 調色：柔和 S 曲線、暗部偏青、亮部偏橘、暗角、輕微底片顆粒（逐格套用）：

```python
yy, xx = np.mgrid[0:H, 0:W]
vig = 1 - 0.38 * (((xx - W/2) / (W/2))**2 * 0.7 + ((yy - H/2) / (H/2))**2 * 0.5)
vig = np.clip(vig, 0.55, 1)[..., None].astype(np.float32)

def grade(img):                      # img: H×W×3 uint8
    x = img.astype(np.float32) / 255
    x = x * x * (3 - 2 * x) * 0.55 + x * 0.45                 # 柔和 S 曲線
    lum = x.mean(axis=2, keepdims=True)
    x += np.clip(1 - lum * 2, 0, 1) * np.array([-0.03, 0.01, 0.035])   # 暗部偏青
    x += np.clip(lum * 2 - 1, 0, 1) * np.array([0.04, 0.012, -0.03])   # 亮部偏橘
    x = x * vig + rng.normal(0, 0.018, x.shape[:2])[..., None]         # 暗角＋顆粒
    return np.clip(x * 255, 0, 255).astype(np.uint8)
```

**同一支預告裡效果較差的對照**：大場景（母艦、城市）細節多、要動的東西多，後半段比較容易糊或變形；仰拍母艦裁成 2.39:1 時切掉了船頂。所以重要的情緒鏡頭用特寫，大場景用很慢的推近、鏡頭短一點。

## 程式動畫（不用 AI 影片模型、不會變形）

適合：會循環播放的背景（lo-fi 直播、早安圖）、要精準控制的畫面。做法是一張 AI 插畫＋程式讓局部動起來：

- 位移場變形：`torch.nn.functional.grid_sample`，用平滑的橢圓權重讓胸口呼吸、尾巴與耳朵繞軸心轉動。
- 黑膠唱片：只轉標籤（把橢圓拉成正圓 → 旋轉 → 壓回），轉軸先塗掉再貼回，唱臂區塊另外保留，不要整張唱片一起轉。
- 雨滴只畫在窗戶玻璃的暗區、燈光微微呼吸、熱氣、灰塵粒子、底片顆粒。
- **無縫循環**：所有週期性動作在片長內都要轉整數圈。例：30 秒、30fps＝900 格，唱片 17 圈、呼吸週期 3.75 秒、顆粒 10 張輪播。驗證：第 0 格與第 N 格差異應接近 0。
- 1920×1088 的圖裁掉上下各 4px 成 1080p。
- 工具：`tools/video/scene_loop.py scene.json out.mp4`（效果清單寫在檔案開頭；範例 `examples/scene-loop/` 有營火、黑膠房間、夜間開車）。先 `--preview 秒數 out.png` 確認座標，再渲染整段。30 秒 1080p 約 2 分鐘（CPU）。
- 同時會動的元素控制在 2–3 種，長時間看比較不累、也比較穩：營火＝火焰＋火星＋杯子熱氣；黑膠房間＝唱片＋窗外雨＋檯燈；夜間開車＝擋風玻璃雨＋路燈掃光。
- 畫面裡的字（唱片標籤、儀表板）是 AI 畫的亂碼，近看看得出來；能裁掉或局部重繪就先處理。
- 驗證無縫：第 0 格與最後一格的平均差異應接近相鄰兩格的差異（實測 1.15 vs 2.3，壓縮造成，看不出來）。

## 長播放影片（1 小時背景音樂、整張合輯）

`tools/video/longplay.py plan.json all`（範例 `examples/longplay/plan.json`）：
1. **master**：每首剪到 `keep` 秒、淡入 1.5 秒／淡出 6 秒、兩段式 loudnorm 到 -14 LUFS、真峰值 -1.5，輸出 48k WAV＋320k MP3。已做好的不重做。
2. **compilation**：依指定的組別順序接成一整張 m4a，曲間 1 秒，附「0:00:00 曲名」時間軸（可直接貼 YouTube 說明欄當章節）。
3. **video**：同一組曲庫照順序排、第二輪起每輪洗牌，接到 `minutes` 分鐘；30 秒循環畫面用 `-stream_loop` 重複、`-c:v copy` 不重新編碼，所以 1 小時影片約 1 分鐘就組好（每支約 2.5–3.4GB）。`rot` 讓同曲庫的不同影片從不同首開始。

實測（2026-12，28 首藍調爵士、5 支 62 分鐘影片）：
- 音樂先用 `gen-music-best.py`（每首 2 版自動挑）。挑選器偶爾會選到開頭空白很長的那版（實測一首選中的版本開頭空白 64 秒），**一定要看 `_pick_report.md` 的 FAIL**，必要時手動換成另一版再做母帶。
- 母帶後 28 首響度 -13.7 到 -14.2 LUFS、真峰值 -1.3 到 -1.5 dBTP。
- 曲庫 8 首做 1 小時會重播約 2.4 輪；時間軸檔會標「第二輪起重複」。要減少重複就每組生 15 首以上。
- 交付前：ffprobe 確認影片與音樂長度一致、抽第 30 分鐘的畫面、時間軸與實際順序相符。

背景批次的坑：在 zsh 腳本裡寫 `P="python3 -I x.py"; $P master` 會失敗（zsh 不會把變數依空格拆開，變成找一個叫「python3 -I x.py」的指令）。用函式 `P() { python3 -I x.py "$@"; }` 或直接寫完整指令。

## 不要用的

- Wan2.2 14B：16GB 太慢（有人回報 M1 Max 2 秒影片 80 分鐘以上）。
- LTX-2／2.3：授權是 license: other。
- FastWan MLX 版（lBroth/FastWan2.2-TI2V-5B-MLX）：bf16 共 24GB，文字編碼器 11.4GB，16GB 放不下。
