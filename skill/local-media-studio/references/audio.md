# 音樂與音效

## ACE-Step 1.5（音樂）

用 ComfyUI 內建節點（官方範本 `audio_ace_step_1_5_split.json`）。

**模型檔**
- `acestep_v1.5_turbo.safetensors`（diffusion_models）
- `qwen_0.6b_ace15.safetensors` 和 `qwen_1.7b_ace15.safetensors`（text_encoders）：兩個都必須有，用 DualCLIPLoader、type `ace` 載入。只放 0.6B 會被誤認成別的模型。
- `ace_1.5_vae.safetensors`（vae）
- 10GB 的 XL 版在 16GB 記憶體上太吃緊，所以沒裝。

**工作檔欄位**（`gen-music.py`）

| 欄位 | 說明 |
|---|---|
| `tags` | 曲風、樂器、情緒、速度感，英文效果較好。例如 `dark ambient survival horror game soundtrack, cold arctic research station, slow droning synth pads, sparse piano notes, low cello, tense and lonely, instrumental` |
| `lyrics` | 純音樂填 `[Instrumental]`。有人聲時用段落標記 `[Intro] [Verse] [Pre-Chorus] [Chorus] [Bridge] [Outro]`，每段幾行歌詞。中文歌詞要設 `"language": "zh"` |
| `seconds` | 長度，預設 60 |
| `bpm` | 速度，預設 120 |
| `key` | 調性，例如 `D minor`、`E minor`。預設 `C major` |
| `timesig` | 拍號 2、3、4 或 6，預設 4 |
| `seed` | 換 seed 會得到不同版本 |

**實測**
- 30 秒的曲子生成約 75 秒。
- 曲子結尾常會淡出，最後幾秒幾乎無聲。
- ACE-Step 輸出常超過音量上限，存成 mp3 時會削波破音（第一次 3.5 分鐘爵士有 0.1–0.4% 樣本削波）。`gen-music.py` 已在存檔前用內建 AudioAdjustVolume 降 4dB（job 可用 `gain_db` 調整），降後削波趨近 0。驗收時用 audio_check 看峰值，接近 1.0 就再降。
- 3.5 分鐘（210 秒）的曲子生成約 6–7 分鐘。

**遊戲 BGM 要循環播放時**
- 生成稍長一點，再在播放端做淡入淡出或交叉淡化。
- 或者告訴使用者，循環點需要用剪輯軟體修。

**一次產出多版／自動挑選**（`scripts/gen-music-best.py`＋`tools/audio/music_qc.py`）
- 同一份描述用不同 seed 各生一版。要交付的曲子用 gen-music-best：先生 `takes`（預設 2）版，都不合格就多生到 `max_takes`（預設 4）。
- music_qc 只用 ffmpeg 的 ebur128（3 秒短期響度），系統 python3 就能跑。判定：
  - 開頭空白 ≤ 2 秒
  - keep 範圍內（略過頭 3 秒、尾 4 秒）沒有「連續 1 秒以上低於整首中位數 `dip` dB」的段落（預設 -8；不到 1 秒的換氣、空拍不算）
  - 聲音一直持續到 keep 結束
  - 真峰值 > -0.5 dBTP 只提醒，後製 loudnorm 會處理
- 排名：通過優先 → 太安靜秒數少 → 最低點高 → 起伏小。
- 用 2026-12 的 80 年代配樂驗證：第一輪自動判定 old_film、rainy_window 不合格（長段安靜、126 秒就結束），和人工判斷一致；最後交付的 10 首全部通過。
- **ACE-Step 會提前收尾**：要 131 秒時，seconds=140 常在 122–130 秒就沒聲音；seconds 設 keep＋15 較穩。
- 數據平穩不等於好聽，挑完仍要請使用者聽。

## MOSS-SoundEffect v2.0（音效）

**擺放位置**
- 獨立的 Python 環境 `~/ai-studio/sfx-env`（Python 3.12，套件版本照官方釘選），不經過 ComfyUI。
- 官方程式碼：`~/ai-studio/vendor/moss-tts/moss_soundeffect_v2`（commit 934d682）。
- 模型：`~/ai-studio/models-sfx/MOSS-SoundEffect-v2.0`（11.2GB）。

**能做的聲音**
- 自然環境、城市環境、動物與生物、人的動作，以及短的打擊樂或音樂片段。
- 最長 30 秒，48kHz 單聲道。
- 描述可以用英文或中文，寫成完整的一句話會比較好。例如：`Slow footsteps crunching on deep snow, one person walking, quiet windy arctic night.`

**參數**

| 參數 | 說明 |
|---|---|
| `steps` | 官方預設 100。我們用 50，約 1.5 分鐘一個（gen-sfx.py 把主模型轉 bf16；若是 float32，16GB 會 swap、慢 3–20 倍） |
| `cfg` | 預設 4.0 |
| `seconds` | 輸出長度 |
| `seed` | 換 seed 會得到不同版本 |

**速度**
- 模型每次都會算滿 30 秒的長度再裁切，所以 1 秒的音效和 30 秒的一樣慢。
- 短音效可以一次生成較長的片段，再請使用者剪出想要的部分；或者在描述裡寫進好幾個變化，一次產出多個可用片段。

**`gen-sfx.py` 為了在 Mac 上跑做的調整**（全部寫在腳本裡，沒有改官方程式碼）
- 用 `TORCHDYNAMO_DISABLE=1` 關掉只給 NVIDIA 用的 `torch.compile`。
- 時間嵌入在 CPU 上用 float64 算，再搬回 MPS，因為 MPS 不支援 float64。
- RoPE 頻率改存成 complex64（原始碼註解也是 complex64）。
- 音訊解碼器 `vae_128d_48k.pth` 原本的 `DAC.load` 會先嘗試執行檔案裡打包的程式碼。腳本改成用 `torch.load(weights_only=True)` 只讀權重。之前已確認這個檔案裡沒有打包的程式碼。
- 設 `HF_HUB_OFFLINE=1`，只讀本機模型，不連網。

**已知狀況**
- 第一次測試的雪地腳步聲，整段音量很平均，不一定聽得出一步一步。如果使用者覺得不像，可以試：
  - 步數改回 100（時間約加倍）
  - 換 seed
  - 描述寫得更具體，例如 `distinct individual footsteps, about two steps per second`

## 沒用的寫法／換方法（一行一條：不要 X，改 Y）

音樂、音效的失敗寫法只寫在這裡。
- 不要只寫 `lofi piano`：出來是乾淨的鋼琴曲。改用下面「Lo-fi」的 tags 骨架，生成後一定過 `lofi_fx.py`。
- 不要把 `seconds` 設成剛好要用的長度：ACE-Step 常提前 5–10 秒收尾。改設 keep＋15，用 gen-music-best 挑。
- 鋼琴獨奏、慢板抒情不要一首只生一版：最常出現長段安靜（鋼琴曲 7 版才 1 版可用）。tags 寫「持續的分解和弦／每小節都有輕鼓」，`max_takes` 放大。
- 不要信一版就交：要交付的曲子一律 gen-music-best，並看 `_pick_report.md` 的 FAIL。
- 照描述的特定音效（厚重木門、雪地腳步、巨獸吼叫）不要用 earshot：常不符描述。改 MOSS；UI 音、循環環境底噪才用 earshot（實測見 `companion-skills.md`）。
- MOSS 主模型不要用 float32：16GB 會 swap、慢 3–20 倍。gen-sfx.py 已轉 bf16。
- 影片背景音樂不要寫 `building up`、`epic`、`trailer`、`heavy drums`、`taiko`、`driving percussion`、`rising tension`、`cinematic build-up`：ACE-Step 會在中段突然進鼓、整段變大聲，或先安靜幾秒再爆開。2026-12-19 使用者聽 10 支 Blender 短片抱怨「有時候會有斷點，或是鼓聲突然變大」；量出來水車小屋那首 2 秒內大 11.7 dB、彈珠 6.7 dB、蒸汽火車 6.6 dB。改寫成 lo-fi、downtempo、ambient、folk 這類穩定曲風，結尾固定加 `steady even groove, consistent volume, smooth mellow mix, no breakdown, instrumental`。
- 不要只靠 tags 保證平穩：`music_qc.py` 已加「突然變大」判定（2 秒內短期響度升高 > 5 dB 就 FAIL），gen-music-best 會重生；後製再過一道壓縮＋慢速自動音量 `acompressor=threshold=0.1:ratio=4:attack=20:release=400:makeup=2,dynaudnorm=f=400:g=9:m=8:p=0.9`（實測水車那首 FAIL→PASS、彈珠起伏 11.7→3.9 dB）。段落整個換掉（例如管弦樂突然進來）壓不掉，只能換一版。

## 不要用的模型（授權不符）

以下都已查過授權，不符合使用者的規則：
- Stable Audio Open 1.0 和 small：Stability AI Community License。
- MusicGen：權重是 CC BY-NC，不能商用。
- LeVo 2：非商用授權。

## Lo-fi（讀書／放鬆頻道）實測心得

- ACE-Step 直接寫 "lofi piano" 出來的是乾淨的鋼琴曲，聽起來不像 lo-fi。有效的 tags 骨架：
  `lofi hip hop, chillhop, jazzhop, boom bap beat, dusty swung drum loop, lazy off-beat hi-hats, soft knocking kick, muffled snare, mellow rhodes and sampled jazz piano chords, minor seventh and ninth chords, low-pass filtered, warm and muffled, vinyl crackle, tape hiss, wow and flutter, warm round bass, repetitive four bar loop, relaxed head nodding groove, beats to study and relax to, instrumental`，再加每首的情緒描述。BPM 68–86。
- 熱門 lo-fi 頻道一首約 2–3 分鐘；150 秒一首、10 首約 25 分鐘。
- 生成後一定要過 `tools/audio/lofi_fx.py`：35Hz 高通、約 7kHz 低通、0.45Hz 與 6.5Hz 的音高晃動、tanh 軟削波、程式合成的黑膠底噪與爆豆聲、兩段式 loudnorm 到 -14 LUFS／-1.5 dBTP、開頭 1.5 秒淡入、結尾 4 秒淡出。`--strength` 調整強度。
- 串接預覽：ffmpeg `acrossfade=d=3`。

## 商用提醒（YouTube）

- 模型授權允許商用，但純 AI 生成內容的著作權保護有限。
- YouTube 對大量模板化、重複上傳的內容會判定為不適合營利；上傳時勾選「經過修改或合成的內容」。
- 先私人上傳，確認沒有 Content ID 聲明再公開。

## 「我喜歡這首歌，做類似的」

1. 先找出原曲：開使用者給的網址（社群貼文常要登入，只讀公開看得到的標題與說明，不要代為登入），再查原曲與翻唱者。
2. 查客觀資料：速度、調性（Hooktheory 的人工採譜比自動分析可靠）、年代與曲風、代表樂器；使用者另外提供的音檔可以用 `tools/ears/listen.py analyze` 量。
3. **告訴使用者不能做「幾乎一樣」的歌**（旋律與歌詞受著作權保護，翻唱也要授權），改做「同速度、同調性、同曲風與樂器、同氛圍」的原創曲；hook 也要換成不同的音節（例：不用原曲的 "Ma-ia-hii"）。
4. 歌詞自己寫（英文、中文都可），結構用 `[Verse] [Pre-Chorus] [Chorus] [Bridge]`；一次做 3 個方向（貼近原曲／貼近翻唱的改編風格／換語言）讓使用者挑。
5. 做完用 `listen.py analyze` 確認速度與調性，`listen.py transcribe` 聽回歌詞，回報哪裡唱錯或含糊。

實例（2026-11-30）：O-Zone〈Dragostea Din Tei〉＝130 BPM、A 小調、2000s Eurodance／Italodance；Maromaro 的 "Retro Poland" 翻唱＝東歐 1960–70 年代 big beat 吉他風（spring reverb、tremolo、磁帶感，自稱 "soviet cowboys from outer space"）。
