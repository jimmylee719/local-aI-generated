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

**不要寫**：
- `no text`、`no letters`、`no watermark` 這類否定句（CFG 1 時反向無效，寫了反而會出字）。要避免文字，就把會引出字的東西換成不會有字的寫法，例如紙箱寫 `plain brown cardboard box`。
- 品牌、雜誌、遊戲名稱（容易畫出 logo 或標題字）。
- 互相打架的描述（例如 `illustration-like lighting` 放在寫實照片系列裡，會整張變插畫）。

**一系列圖要一致**：媒材、光線、調色寫成共用的一句，每張都用；只有主體和場景換。

更多 Z-Image 的特性與踩過的坑見 `image-prompts.md`。

## 影片：FastWan2.2（圖生影片）

影片的品質大半取決於**起始圖**，所以起始圖先照上一節做到 A+。影片提示詞只寫「會動的部分」和「要保持不變的部分」。CFG 1 時反向提示無效，跟圖片一樣不要寫否定句。

**起始圖（給影片用的）要多寫的**：
- **臉上要有主光**：只寫逆光金邊，臉會有一半在陰影裡，影片模型還會把側光加重。寫 `face clearly lit and well exposed by a soft warm key light from the front left, gentle fill in the shadows, bright catchlights in her eyes`，再保留 `golden rim light from behind`。
- 背景寫明亮的霧或空氣感（`bright hazy background`），整體不會悶。

**動作提示詞**寫成完整句子，依序：

| 項目 | 寫什麼 | 例子 |
|---|---|---|
| 一個主要動作＋節奏 | 只一個，慢，貫穿整段 | `She slowly lifts her gaze toward the sky in one smooth continuous motion across the whole shot` |
| 小的物理細節 | 頭髮、布料、灰塵 | `loose strands of her dark hair drift gently in a light breeze and fine dust particles float through the warm sunlight` |
| **光線保持不變** | 明寫同一種光從頭到尾 | `her face stays evenly lit by the same soft golden morning light from start to end` |
| **背景保持不變** | 明寫背景不動、保持模糊 | `the misty background stays still and softly blurred` |
| 鏡頭 | 預設不動，最多很慢的推近 | `static camera with a very subtle slow push in, smooth cinematic motion` |

**不要寫**：`light flickers across her face` 這類「光在變」的描述（模型會把臉的一半打暗）；也不要特別寫嘴唇、妝（實測寫 `lips parting` 後嘴唇顏色變得很搶眼）。

**動作大小是取捨（2026-12-15 使用者的判斷）**：動作小 → 破綻少、比較穩；動作多 → 比較像真的電影，但細節多，需要更精細的微調。目前「穩」優先（使用者在第一輪選了動作較小的官方公式版）。要加大動作時一次只加一項，做 A/B 確認沒有新的破綻再往上加。官方公式寫法（只寫動作＋運鏡，一段平實的句子）見 `prompt-recipes.md`。

**參數實測（2026-12-15）**：
- `shift` 對這套流程沒有作用：ManualSigmas 直接給定數值，8 改 5 畫面平均只差 1.2/255，不用調。
- 1280×704（模型原生解析度）可以用了，但一定要分塊解碼（腳本已預設）。原因：一般解碼在 1280×704 記憶體不足（ComfyUI 紀錄：Ran out of memory when regular VAE decoding），自動改分塊前已經大量 swap，81 格跑一小時沒完成。改成分塊解碼後 81 格 612 秒、swap 最高 7.8GB，皮膚紋理和髮絲比 960×544 細。要快就用 960×544（約 4 分鐘），要畫質就用 1280×704（約 10 分鐘）。
- 後製加「顏色拉回起始圖」（`ab_video.py` 的 `match`，強度 0.8）：嘴唇不再過橘、膚色回到起始圖，亮度 110 → 114。

特寫、單一主體、淺景深最穩；大場景、多人、快動作容易糊。對照工具：`tools/video/ab_video.py`（多支片段套同一套後製排成對照影片，並列出每支的亮度變化）。實測紀錄見 `prompt-recipes.md`、`video.md` §3a「電影感特寫」。

## 音樂：ACE-Step 1.5

`tags` 依序寫：曲風與年代 → 主奏樂器與編制 → 速度與律動 → 情緒 → 錄音／混音質感。
例：`slow blues, 1960s Chicago, tenor saxophone lead with piano trio, brushed drums, 70 bpm laid-back swing, smoky late-night mood, warm analog recording, room reverb`。
`bpm`、`key` 用欄位給，不要只寫在 tags。純音樂歌詞欄寫 `[Instrumental]`。更多見 `audio.md`。

## 音效：MOSS-SoundEffect

寫成一句完整的描述：**聲源＋動作＋材質＋空間＋距離**。
例：`heavy rain drumming on a tin roof, recorded from inside a small wooden cabin, distant thunder rolling`。

## 中文配音：Qwen3-TTS

- `instruct` 寫語氣、口音、速度、情緒，例如 `用台灣口音、自然有精神的短影音旁白語氣說，語速稍快`。
- 文字寫繁體即可（腳本會自動轉簡體以免唸錯，見 SKILL.md）。數字、英文縮寫寫成要唸出來的樣子（「3 隻」→「三隻」）。
- 取樣溫度預設 `temperature 0.7`、`top_p 0.9`（gen-voice-zh.py 已改成預設）：2026-12-15 同 6 句稿各做 2 組，0.7 兩組都 0 錯字、0.9 有 1 和 5 個錯字；音高起伏沒有變小（3.8 vs 3.7 半音），使用者聽了覺得 0.7 舒服很多。生成也比較快（約 62 秒 vs 97 秒）。
- 做完用耳朵（§7b）聽打回來核對；也可以量音高起伏、語速、停頓比例，確認沒有變平板。

## 實測紀錄

- 2026-12-15 貓紙箱影片 b01、b05：見 `prompt-recipes.md`。
- 2026-12-15 第一輪（不用下載的品質測試）：影片顏色拉回、官方公式提示詞、shift、1280×704、配音溫度。見上方各節與 `prompt-recipes.md`。
