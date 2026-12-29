# 提示詞加強：從 A 到 A+

同一個模型，提示詞寫得具體，品質通常會明顯變好。使用者給的往往是一句話（「貓躲在紙箱裡」）；照下面的規則把它**擴寫**成完整的提示詞，再用 A/B 對照確認真的變好，好的結果記進 `prompt-recipes.md`。

## 流程（每次生成都照做）

1. **擴寫**：照該模型的清單把缺的項目補齊。使用者原本的意思不能改，只補細節。
2. **A/B 對照**（新題材、重要素材、或品質不穩時做；例行批次可省略）：
   ```bash
   ~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/tools/images/ab_prompt.py ab.json
   ```
   同樣的 seed 只換提示詞，做出「列 = 版本、欄 = seed」的對照圖。至少 2 個 seed，才分得出是提示詞的功勞還是 seed 運氣好。
   - **實測發現：Z-Image-Turbo 換 seed 變化很小**（同一句提示詞、兩個 seed 幾乎是同一張圖）。所以「多抽幾次碰運氣」沒什麼用，**要變好、要不同，只能改提示詞**。
3. **自己先看**：逐格對照使用者的需求（主體對不對、光線、構圖、有沒有假文字或怪東西），寫下哪一版好、好在哪。
4. **使用者決定**：把對照圖傳給使用者。使用者評為好的，記進 `prompt-recipes.md`（提示詞全文、seed、尺寸、日期、為什麼好）。
5. **下次先查配方庫**：同類素材從配方開始改，不要從零寫。

要照參考影片練到很像、或改了幾輪還是不穩時，照 `training-method.md` 的完整流程做。

## 圖片：Z-Image-Turbo

Z-Image 的文字編碼器是大型語言模型，**看得懂完整的英文句子**。寫成一段自然的描述，比一串逗號關鍵字效果好。長度大約 60–130 個英文字。

依序補齊這幾項（缺哪項補哪項）：

| 項目 | 寫什麼 | 例子 |
|---|---|---|
| 媒材 | 照片、插畫、像素…說清楚，跟同系列一致 | `An award-winning wildlife photograph of…`、`A warm photorealistic interior photograph of…` |
| 主體 | 具體到品種、毛色、體型、姿勢、表情、視線 | `a slender sandy-grey wild cat with faint tabby stripes on its legs, a ringed tail…, crouched low and alert` |
| 場景 | 2–3 個具體的物件，不要只寫地名 | `narrow crevice between weathered granite boulders… dry golden savanna with sparse acacia trees` |
| 光線 | 方向＋性質＋時間＋色溫 | `low golden-hour sun from behind and to the left rims its fur with warm light` |
| 鏡頭 | 景別、高度、焦距、光圈／景深 | `shot at eye level with a 300mm telephoto lens, shallow depth of field` |
| 構圖 | 主體放在畫面哪裡、直式或橫式 | `vertical composition with the cat in the lower third of the frame` |
| 色調質感 | 整體調色、細節 | `natural warm color grade, fine fur detail` |

**不要寫的東西**（否定句、品牌名、互相打架的畫風…）集中在 `image-prompts.md`「沒用的寫法／換方法」，擴寫前先看。

**一系列圖要一致**：媒材、光線、調色寫成共用的一句，每張都用；只有主體和場景換。

更多 Z-Image 的特性與踩過的坑見 `image-prompts.md`。

## 影片：FastWan2.2（圖生影片）

影片的品質大半取決於**起始圖**，所以起始圖先照上一節做到 A+（寫實要動的鏡頭要清楚、顏色真實，臉上要有主光）。
動作提示詞的公式、驗收過的配方、沒用的寫法都在 `video.md`（§2 公式、§3 配方、§4 沒用的寫法），這裡不重複，以那份為準。

**動作大小是取捨（2026-12-15 使用者的判斷）**：動作小 → 破綻少、比較穩；動作多 → 比較像電影，但需要更精細的微調。目前「穩」優先。要加大動作時一次只加一項，做 A/B 確認沒有新的破綻再往上加。

**參數實測（2026-12-15）**：`shift` 對這套流程沒有作用（ManualSigmas 直接給定數值，不用調）。解析度與速度見 `video.md` §1；後製校色一律用 `color_lock.py`（見 `video.md` §2）。

對照工具：`tools/video/ab_video.py`（多支片段套同一套後製排成對照影片，並列出每支的亮度變化）。

## 音樂：ACE-Step 1.5

`tags` 依序寫：曲風與年代 → 主奏樂器與編制 → 速度與律動 → 情緒 → 錄音／混音質感。
例：`slow blues, 1960s Chicago, tenor saxophone lead with piano trio, brushed drums, 70 bpm laid-back swing, smoky late-night mood, warm analog recording, room reverb`。
`bpm`、`key` 用欄位給，不要只寫在 tags。純音樂歌詞欄寫 `[Instrumental]`。更多見 `audio.md`。

## 音效：MOSS-SoundEffect

寫成一句完整的描述：**聲源＋動作＋材質＋空間＋距離**。
例：`heavy rain drumming on a tin roof, recorded from inside a small wooden cabin, distant thunder rolling`。

## 備用配音：Qwen3-TTS

- `instruct` 寫語氣、口音、速度、情緒，例如 `用台灣口音、自然有精神的短影音旁白語氣說，語速稍快`。
- 文字寫繁體即可（腳本會自動轉簡體以免唸錯，見 SKILL.md）。數字、英文縮寫寫成要唸出來的樣子（「3 隻」→「三隻」）。
- 取樣溫度預設 `temperature 0.7`、`top_p 0.9`（實測與理由見 `prompt-recipes.md`「配音」）。
- 做完用耳朵（§7b）聽打回來核對；也可以量音高起伏、語速、停頓比例，確認沒有變平板。

## 配音首選：VoxCPM2

- 一般旁白不用寫描述，直接 `"ref": "warm_female"`。

- `voice` 寫「性別年齡＋音色＋情緒＋語速」，例如 `台灣年輕女性，聲音溫柔自然，語速平穩的旁白`、`年老的男巫師，沙啞低沉，神祕緩慢`。
- 描述只用來做第一段參考聲音；之後每句都用 `ref`，一兩句一段（理由見 SKILL.md §7）。
- 很多句的長旁白，錄完一定要量音高：`tools/audio/voice_steady.py 資料夾`。同一個 `ref`，每次取樣還是會飄：137 句裡有 69 句離中位數超過 2 個半音，使用者聽得出「有高有低」（2026-12-29）；三個頻道的英文旁白也一樣，7 句裡有 1–3 句。偏掉的多錄幾版、挑最接近的。實測中英文各 12 句、每句 4 版：只錄一次有 48/96 句離參考聲音超過 2 個半音，4 版挑最接近的剩 2/24（英文 0/12）。**固定 `seed` 沒有比較穩**（平均偏差和隨機差不多），只在要重做同一句時有用。只有幾個字的短句（「謝謝。」）最容易變成氣音，要用耳朵聽。
- 描述寫太低沉、沙啞（量到 80Hz 以下）會整段變成氣泡音，聽不清楚；低沉男聲挑參考聲音時，選 95–110Hz 左右的。
- 聽打回來會抓到同音誤聽或念錯的詞：換個寫法再錄（「校對」會念錯，改成「檢查」）。
