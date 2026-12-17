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

## 開頭跳色與顏色鎖定（2026-12-16 實測）

- **FastWan 每支片前 5–6 格（約 0.25 秒）會「跳」一下**：第 0 格和起始圖一樣，之後對比 +30～50%、飽和 +10～25%，到第 6 格才穩定。接片時看起來像閃一下，也是「顏色飄」的主因之一。
- 之後還會慢慢變暗、變飽和（knock 片實測 8 段：亮度 -2～-19%、飽和 -1～+19%）。
- 解法：`tools/video/color_lock.py 輸入.mp4 輸出.mp4`。丟掉開頭 6 格，其餘每格的亮度、對比、飽和度鎖定在第一個穩定格，修正量做時間平滑。只用 numpy 和 ffmpeg，一支約 5 秒。
  - 控制台的「短片」流程與 shorts-pilot 都已自動套用，原片保留。
  - `--ref 起始圖` 要看起始圖：曝光正常、照明單純的圖（例如月光走路貓）鎖得很準；暗部很多的圖用了會發灰，那就不加 `--ref`。
- 解析度：直式 704×1280 和 544×960 比，細節更清楚，全像疊合這類特效也保留得比較久，但時間約 2.2 倍（81 格：9 分鐘比 4 分鐘）。

## 動作提示詞寫法（2026-12-16 A/B 實測）

- 公式：一句主體動作，加 slowly 或 gently，加一個運鏡，再加 `steady lighting, colors remain stable`，總共 20–40 個英文字。
  - 不要把畫面描述再寫一次。
  - 舊寫法是「畫面描述＋通用小動作」，新寫法的特效保留得比較久，亮度飄移也比較小（+4% 比 +12%）。
- 寫實貓的動作提示裡不要寫 purr：貓會張嘴。改寫 breathes slowly。
- 全像、X 光疊合這種「畫上去的特效」，模型會在 1–3 秒內慢慢擦掉，貓也會轉頭看鏡頭。
  - 加 `the glowing holographic overlay stays clearly visible` 有一點幫助，704×1280 也比較好，但都擋不完全。
  - 玻璃透明貓也撐不住：不到 1 秒就變回一隻普通的貓，骨頭還變成玩具的樣子。結論是影片模型會把「認得出的動物」拉回正常的樣子。
  - 抽象的器官剖面、組織特寫就很穩。
  - 動物加上透視或疊合效果的鏡頭，改用靜態圖慢慢推近；shorts-pilot 的腳本可以在那一段寫 `"i2v": false`。
- 單獨漂浮的物體（例如器官模型）做成影片時，模型可能會補一隻手拿著它，還會加出滴下來的液體。動作提示請加上 `It floats alone in empty dark space and nothing else enters the frame.`；「air streams flow upward」這種寫法容易變成噴霧。
- **真實動物鏡頭的精細配方**（2026-12-16 實測，畫面最穩，亮度飄移 ≤2%）：
  - 畫面描述：品種／毛色花紋／眼睛顏色＋一個好認的特徵（白腳掌、白下巴），姿勢停在「影片要接著做的動作中途」（跨步中抬起一隻前腳、手已經放在貓背上），只寫一個光源和方向（窗外月光從背後打、左邊一盞檯燈），最後寫鏡頭（平視、50mm 感、淺景深、對焦在臉）。
  - 動作提示：延續同一個動作，依身體部位寫（`paws placed one after another, head level and steady`），加 `Its face and markings stay the same.`，結尾 `Fixed camera, the moonlight stays soft and steady, colors remain stable.`。完整範例見下一節。
  - 讓動物橫越畫面或只走幾步，不要直直朝鏡頭走：走到後面會塞滿畫面、對焦變軟。
  - 寫 `in slow motion` 沒有變慢，反而走更近更糊；耳朵抖一下這種小反應模型會忽略。摸貓的寫法見下方「摸貓完美版」。
- 動作或畫面描述寫了「sound waves」，模型會把主體變成麥克風，背景還會多出喇叭。改寫成 `soft amber rings ripple outward`，不要出現 sound、audio 這類字。

## 貓走路完美版：完整提示詞與優化方法（2026-12-16，使用者評「每一幀都沒失真、各角度動作跟真貓一樣、顏色很準」）

**優化方法**（每輪只改一個變因，同一張起始圖、同一個 seed，左右並排對照）：
1. 先用起始圖做一支，逐格拼成一張看，找出唯一的毛病（這次是尾巴不自然）。
2. **對照起始圖本身**，不是對照當初的畫面提示詞：圖片提示詞寫 `tail held low`，實際生成的圖尾巴卻是豎直的；動作提示照抄 `tail swaying low`，兩者矛盾，尾巴就亂動。動作提示要描述「圖裡真的長什麼樣」。
3. 動的部位寫成小幅度、跟著身體自然動（`swaying slowly and only a little`、`follows the body naturally ... like a soft rope`）。尾巴區域的畫面抖動量從 8.4 降到 5.2–5.5。
4. 成品用 `color_lock.py 輸入 輸出 --ref 起始圖` 鎖色（這一組照明正常的起始圖用 `--ref` 顏色很準）。
5. 每輪的結論寫回這份文件與控制台的提示小技巧。

**起始圖**（Z-Image-Turbo，864×1536，seed 2001；前綴 `Vertical 9:16 frame, photorealistic cinematic photograph, true-to-life colors, subtle film grain`）：
> A real adult brown tabby domestic shorthair cat with clear dark mackerel stripes, a white chin and white front paws, amber-green eyes, walking toward the camera across a dark polished wooden living room floor at night, caught mid-stride with one front paw lifted, body low and relaxed, tail held low behind it. The only light is cool pale blue moonlight from a window behind the cat, rim-lighting its fur and ears and reflecting softly on the floorboards; the room behind is dim and softly out of focus. Eye-level camera close to the floor, 50mm lens look, shallow depth of field, sharp focus on the cat's face

（生成出來尾巴是豎直的，所以動作提示寫 upright。）

**影片**（FastWan，704×1280，97 格，seed 8）兩版都通過：
- D：`The tabby cat walks slowly toward the camera with a smooth natural cat gait, paws placed one after another, shoulders rolling gently, head level and steady. Its tail stays held upright behind it with a soft relaxed curve at the tip, swaying slowly and only a little from side to side in rhythm with its steps. Its face, stripes and white paws stay the same. Fixed camera, the moonlight stays soft and steady, colors remain stable.`
- E：`The tabby cat walks slowly toward the camera with a smooth natural cat gait, paws placed one after another, head level and steady. Its upright tail follows the body naturally, the tip bending loosely and swaying gently like a soft rope. Its face, stripes and white paws stay the same. Fixed camera, the moonlight stays soft and steady, colors remain stable.`

**速度**：這個 3 步模型不理會提示詞裡的速度字（`calm, unhurried pace`、`never lifts or pats` 都沒讓摸貓的手變慢，手部動作量 11.2 → 12.8）。要慢就後製：
`ffmpeg -i 輸入.mp4 -vf "minterpolate=fps=36:mi_mode=mci:mc_mode=aobmc:vsbmc=1,setpts=1.5*PTS,fps=24" -an -c:v libx264 -crf 18 輸出_slow1.5x.mp4`（慢 1.5 倍，使用者評「不錯」，抽格沒看到變形）。

## 摸貓完美版：F＋後製慢放 1.5 倍（2026-12-16 第 3 輪，使用者評最好）

使用者的理由：「貓被撫摸時，頭也會因為撫摸的力道稍微移動，最自然」。第 2 輪只加速度字（D、E）沒用；第 3 輪改成走路的寫法才成功。
- 寫法重點：先寫手「已經放在」貓身上（和起始圖一致），再寫一個具體、幅度小的撫摸路徑（從肩膀往背滑一小段），加上手和毛的接觸細節（毛在指間分開、手腕放鬆）。模型會自己補出貓身體被推動的反應。
- 手部動作量：B 11.2 → E 9.6 → **F 7.5**（G 8.0）。之後再用上面的 minterpolate 指令慢放 1.5 倍。

**起始圖**（864×1536，seed 2002，同一個前綴）：
> A real orange tabby domestic cat with soft fluffy fur, curled up asleep in a round ball on the lap of a person in a dark green knit sweater, eyes gently closed, mouth closed, chin tucked onto its front paws, tail wrapped around its body. The person's relaxed hand rests flat on the cat's back, fingers slightly spread in the fur. Framed from the person's chest down, face not visible, sitting on a charcoal grey fabric sofa. One warm table lamp on the left is the only light, a soft warm glow from the side; the living room behind falls into soft bokeh. Camera at chest height looking slightly down, 50mm lens look, shallow depth of field, focus on the cat

**影片 F**（704×1280，97 格，seed 8）：
`The person's hand rests on the sleeping ginger cat's shoulder, fingers relaxed and spread in the fur. It slides slowly a short way down the cat's back in one smooth natural stroke, the soft fur parting under the fingers, the wrist relaxed. The cat stays curled up asleep on the lap with eyes closed, its body rising and falling gently with each breath. The cat's face, stripes and the green sweater stay the same. Fixed camera, the lamp light stays soft and steady, colors remain stable.`

## 爆炸圖動畫（2026-12-17 重現 YouTube「AI 爆炸圖」效果）

影片裡的做法是：產品圖 → 生一張爆炸圖當結束格 → 影片模型用起訖兩格做「組合 → 爆開」動畫 → 接一段鏡頭鑽進內部特寫 → 倒轉接回去。本機 FastWan 沒有起訖格模式，零件也會融化、變色，所以改成「AI 只生圖，動畫用程式」，結果更穩（零件形狀、顏色從頭到尾一樣）。

1. **爆炸圖（結束格）提示詞**（Z-Image 一次就很好，1280×720）：
   `Premium product photography exploded view of a modern silver vinyl turntable on a white matte cube pedestal, three-quarter view from slightly above, every component separated and floating in evenly spaced horizontal layers stacked straight up above the base: black vinyl record at the top, then the aluminum platter, rubber mat, tonearm assembly, green circuit board, small motor, and the brushed aluminum chassis resting on the pedestal, all layers perfectly aligned on one vertical axis, clean white seamless studio background, soft diffused light, photorealistic, crisp technical detail`
   - 換產品只改「零件清單」，依由上到下的順序寫；白色無縫背景＋展示台是動畫能切層的前提。
   - 鍵盤也一次成功（`its layers separated and floating straight up in evenly spaced horizontal slices: keycaps, switches, aluminum plate, PCB, case with RGB strip`），但深色桌面背景沒辦法用下面的程式補背景，只能當靜態圖。要有影片裡的 RGB 燈，加 `bright rainbow RGB underglow spilling onto the dark wooden desk, ... a large monitor glowing softly behind`。
   - 寫 `every part appears only once` 反而多出一張唱片；同 seed 不同句子結果差很多，多生 2 張挑。
2. **不要另外生「組合好的起始格」**：兩次生圖是兩台不同的機器（外型、鏡頭高度都不同）。用局部重繪從爆炸圖改出組合圖也失敗（在底座上又長出一台唱盤）。
3. **動畫**：`tools/video/exploded_anim.py 爆炸圖.png out.mp4 --base-y 底座頂端y --land-y 轉盤中心y [--cut y] [--keep 框] [--pingpong]`
   - 程式把底座線以上的零件依空白列切層，挖掉的地方用同一列左右背景內插補回；起始格＝各層往下收合疊在底座上（下層先畫），看起來就是組好的機器。
   - 先在圖上畫 y 座標網格再填數字。兩層被唱臂連在一起切不開時用 `--cut`；底座上本來就有、不該飛起來的東西（底座的唱臂）用 `--keep x0,y0,x1,y1` 框住。
   - 補背景要用外擴 15px 的遮罩，否則起始格會留下零件的淡淡輪廓。
   - 上層先動、三次方減速＋最後一點回彈＝影片裡說的「機械感」。
   - 驗證（新種子再生一張爆炸圖重跑）：同一個提示詞這次底座上本來就放著一台完整唱盤，三片唱片之間又被陰影連住，要加兩個 `--cut`（可重複寫）才切得開；收合後的起始格比較厚，像唱盤上疊了一疊唱片，比第一張差一點。所以每張新圖都要先看層數（程式會印出 `layers:`），每層應該只有一個零件。
4. **鏡頭鑽進內部**：另外生一張同風格的內部特寫（`Macro close-up product photography of the inside of a disassembled ... floating just above ..., clean white seamless studio background`），從爆炸圖放大到 2.6 倍、後 1/3 交叉淡化到特寫。淡化太早會看到兩張疊在一起。
5. 完整片＝組合 → 爆開 → 鑽進特寫 → 退回 → 倒回組合，約 15 秒：用 ffmpeg 把爆開片、放大推進片、停 1 秒接起來，後兩段再倒轉接回去（`reverse` 濾鏡）。
6. 對照：直接叫 FastWan 做（起始圖＋`The turntable slowly comes apart into an exploded view, the record, platter, circuit board and motor rise straight up and separate into evenly spaced floating layers`），**完全沒有分開**，反而多長出一個防塵蓋。爆炸圖一定要走程式動畫。

## FastWan 會「重畫」風格化的圖（2026-12-17 實測 10 支）

- 第 0 格是原圖，第 1 格起模型用自己的畫風重畫一次：**寫實場景**（山城、聖誕樹、手錶）0→8 格差 18–30（0–255），之後很穩；**風格化或大片淺景深**的圖（水彩、前景模糊的桃花）差 37–46（這些是原始檔的數字，有一部分是開頭的亮度跳動，要 color_lock 後再判斷）：水彩變成飽和卡通、海龜從粉綠變成寫實褐色，遠處的小騎士變成近景大騎士。
- 黏土小丑魚第一版（只寫 swims forward）會轉頭面向鏡頭、大眼睛變小（和「動物會被拉回正常樣子」同一個問題）；第二版寫明「保持側面、形狀不變」＋ color_lock 就成功了，見下方「黏土小丑魚 AI 影片」。龍的鱗片到後段變成彩虹色。
- `color_lock.py --ref 起始圖` 能把亮度、飽和拉回（0→8 差降到 2–14），但**改不回畫風**。
- **提高解析度沒用**：同一張水彩圖用 1280×704 做，重畫得更嚴重（0→8 差 51.5，544p 是 46），時間還多一倍。
- 量法：`tools/video/i2v_drift.py 影片.mp4`（0→8 格與 8 格→最後一格的差、飽和度變化）。
- **風格化的圖改用程式動畫**：`scene_loop.py` 的 `tail`（尾巴、魚鰭、海龜鰭、珊瑚、水母觸手繞根部擺）＋`breath`（身體呼吸），畫風 100% 不變（漂移 0.9 對 AI 的 37–46）。缺點是魚只在原地擺動、不會游過畫面。
- 寫實場景照用 FastWan，但有些動作做不出來（重試一輪的結果）：
  - 山城的霧：`Low clouds and fog drift slowly ...`、加強成 `Thick white fog and low clouds roll visibly across the mountain ridges ... from left to right` 都幾乎不動；第二次還把畫面調成紫色天空、窗燈變多。要會動的霧，改用程式疊一層半透明霧往旁邊飄。
  - 聖誕樹的流星：寫 `streaks slowly across` 或 `a small thin shooting star moves quickly across the sky ... and fades out` 都一樣，會變成一道很粗的藍色彗星停在天上，不會劃過去。要劃過的流星用程式畫。
  - 龍：寫 `The dragon head stays in place ... keeps its jade green and gold colors, only the long mane strands ripple gently` 之後，頭不亂動、顏色不再變彩虹（8 格→最後一格的差 53 → 16）。**動作提示裡寫出「哪裡不動、顏色保持什麼」有用**。
  - **做不出來的動作用程式疊上去**：`tools/video/fx_overlay.py 輸入.mp4 輸出.mp4 fx.json`，有 `fog`（一層霧在指定高度橫向飄）、`meteor`（流星在指定秒數從 A 劃到 B，尾巴漸淡）、`petals`（花瓣飄落，前景大顆模糊）。原片不動只疊上去，先 color_lock 再疊。山城疊兩層霧（alpha 0.6 與 0.35、速度 0.05 與 0.08）才看得出在飄；alpha 0.35 幾乎看不見。花瓣要有亮的中心和深色根部，單色橢圓看起來像貼紙。
  - 要用程式畫流星，生圖時就**不要**寫 shooting star：圖上畫好的流星會被 FastWan 變成停住的彗星，再疊一顆就重複了。
  - **黏土小丑魚 AI 影片（使用者 2026-12-17 評為「非常好」，3D 魚在水中游的感覺）**：一開始我看原始檔 0→8 差 31 就誤判成變形，其實那是開頭幾格亮度、飽和跳一下（飽和 72.6→84.6），`color_lock.py --ref 起始圖` 之後 0→8 差 5.0、8 格→最後 9.2、最後一格對起始圖 91.1%，魚全程保持側面、大眼睛和形狀不變、鰭在擺、身體上下浮動。**教訓：判斷變形前先 color_lock 再量，不要看原始檔的數字就下結論。**
    - 起始圖（Z-Image，seed 1001，1280×720）：`Claymation stop-motion film still, a round chubby handmade plasticine orange clownfish with huge glossy cartoon eyes and white stripes swimming over a colorful clay coral reef with purple and red anemones, a pink jellyfish on the right, visible fingerprint texture on the clay, bright turquoise water, soft studio lighting, shallow depth of field, charming`
    - 動作（FastWan，seed 2，960×544，81 格）：`Stop-motion claymation, the round plasticine clownfish stays in side profile facing right and gently bobs up and down in place, flapping its small fins, its big round cartoon eyes and shape stay the same, the pink jellyfish pulses slowly, static camera, steady lighting, colors remain stable`
    - 後製：`color_lock.py 原片.mp4 新片.mp4 --ref 起始圖.png`（去掉開頭 6 格，3.1 秒）。
    - 對照：第一版 `The clay clownfish swims slowly forward wiggling its fins and tail, ...`（seed 1）會轉向，校色後最後一格只剩 82%。差別在第二版**說出姿勢要保持（stays in side profile facing right）、動作只在原地（bobs up and down in place）、外形不變（eyes and shape stay the same）**。
    - 寫實／3D 黏土質感的圖可以用 FastWan；畫在紙上的水彩才需要改用程式動畫。魚還是不會游過畫面。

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

## 逐格動畫：關鍵格＋RIFE 補幀（2026-12-15 後空翻實測）

腳本 `tools/pipeline/frame_anim.py`（控制台「🤸 逐格動畫」分頁）：姿勢骨架 → Z-Image ControlNet 生關鍵格（同 seed、同角色描述）→ RIFE 4.26 補幀 → ffmpeg 組片。

- 實測：後空翻 9 張關鍵格（1024²，control 0.9）＋RIFE ×4 → 33 格、24fps、約 2.2 秒，共 48 分鐘（關鍵格每張 93–341 秒，記憶體剩 20%、有 swap 時明顯變慢；補幀只要 7 秒）。
- **好的**：同一個角色（紅帽 T、黑褲、白鞋）在 9 張裡都很一致；骨架有控制住大部分姿勢（蹲、起跳、空中翻轉）。
- **問題**：
  - 關鍵格的鏡頭距離不一致（起跳那張人變很小、落地那張變很大）、朝向偶爾左右顛倒 → RIFE 補出來的中間格有殘影和融化感。
  - 有一張應該是落地前的倒立翻轉，模型畫成單手撐地的倒立。
  - 相鄰兩張姿勢差太大時（例如站→蹲、空中→落地），RIFE 只能「溶接」，不會產生真實動作。
- **建議**：動作大的用 13 格（`detail: 13`）讓相鄰格差小一點；提示詞加 "full body, same camera distance, fixed side view, centered"；適合風格化、短的 GIF／貼圖動作，寫實連續動作仍以圖生影片（§6）或程式動畫為主。

## 動漫打鬥「張力」：研究筆記與第一輪實測（2026-12-17）

目標參考：Kling 4.5 Preview 的動漫打鬥開場（約 16 秒）。逐 0.1 秒截圖量到的特徵：
- 約 16 秒內 15 個以上的鏡頭，一鏡 0.5–1.5 秒；24fps 且幾乎每格都在動，相鄰格平均差異 20–30（我們 FastWan 片子 8 格才差 5–13），換鏡時差異跳到 50–90。
- 張力手法：拳頭朝鏡頭的極端透視（近大遠小）、仰角／俯角／斜角（Dutch）、魚眼、甩鏡（whip pan）、黑白墨線衝擊幀、拖影（smear）、速度線、高空大遠景加衝擊波圓環、同一擊用遠景和特寫各播一次。

教學整理（11 支 YouTube 教學的共同結論）：
1. **自己當原畫師**：先畫分鏡、拆成一鏡一鏡，每鏡先做好起始圖（必要時加結束圖），再讓模型動。不要把角色丟給模型就祈禱。
2. **鏡頭三件事**：角度（仰＝強、俯＝弱、斜＝不安）、鏡頭焦段（魚眼 8mm 誇張衝擊、50mm 自然、200mm 壓縮孤立）、景別（開頭和結尾各一個遠景交代位置，中間遠中近切換製造節奏）。
3. **節奏比速度重要**：全部都快就不覺得快；蓄力 → 一擊 → 停頓。衝擊點前的預備動作和之後的反應才是力量所在。快切時主角保持在畫面同一區域，觀眾眼睛不用找。
4. **衝擊幀**：1–2 格就好（要「感覺到」不是「看到」）；轉黑白、對比拉滿、下一格黑白反轉；線條全部從衝擊點放射出去。拖影要「每格都畫」（on ones），出現在衝擊前。
5. **AI 影片常犯錯**：直接文生影片（要先做錨定圖再圖生影片）；留著開頭「發呆暖機」幀（要切掉，一鏡 2–3 秒以內，進得晚、出得早）；沒有音效（環境＋擬音＋配樂三層，配樂放小聲）；各鏡顏色不一致（統一調色＋加一層細顆粒雜訊去塑膠感）。
6. **Wan 2.2 系提示詞**：主體 → 具體動作 → 運鏡 → 風格，固定這個順序；運鏡用專業詞（push in、orbit、pull back）。長片要分 81 格一段，段與段接縫可用 VACE 給前後 8 格上下文修順。
7. **Blender**：先用方塊搭場景定鏡頭；Shakeify 類的鏡頭晃動一鍵加；速度線、拖影、尾跡用 Eevee 透明著色器（雜訊貼圖拉長＋ColorRamp 常數插值＋動畫化）做在平面或錐體上；衝擊幀可用合成器轉黑白拉對比再手繪放射線。

**第一輪實測（3 個代表鏡頭，約 40 分鐘，成品 4.8 秒）**：
- 關鍵圖風格前綴（有效）：`1990s cel-shaded anime film still, sakuga action key frame, bold clean black ink outlines, flat cel shading with hard-edged shadows, saturated cobalt blue sky, warm orange sand, high contrast, `
- 拳頭朝鏡頭：`extreme foreshortening fisheye low-angle shot ... throws a straight punch directly at the camera, her clenched fist is enormous in the foreground filling the left third of the frame` → seed 11 一次就有斜角＋大拳頭。FastWan 只讓背景沙石炸開，拳頭本身幾乎不動，靠程式推近＋晃動＋集中線。
- 被打的臉：寫「黑色刺蝟頭」會畫成像知名角色，改「光頭、眉上有疤、鬍渣」才是原創長相。Z-Image 畫不出臉被打變形，只會咬牙；FastWan 也不會甩頭，只會噴口水。張力全靠「白閃 1 格 → 墨線衝擊幀 4 格（逐格反轉）→ 大晃動」。
- 高空衝擊波：FastWan 幾乎不動（開頭還跳色），衝擊波用程式畫。細圓線像水波，要粗、邊緣不規則、內側帶塵霧才像沙塵爆風。
- 工具：`tools/video/anime_fx.py 輸入 輸出 fx.json`（zoom、shake、whip 甩鏡、speed_lines 集中線、shockwave 爆風圈、impact 墨線衝擊幀、flash、step 一拍二、trim 切暖機幀、grade 統一調色加顆粒）。音效用 earshot：whoosh/heavy、knife/swish、punch/body＋boom/heavy、explosion/far，用 ffmpeg adelay 對到衝擊點；AAC 會超出限制器，limit 0.8 再乘 0.85 峰值才不到 1。

我們的工具能做到多少（老實評估）：
- FastWan 5B 做不出參考那種每格都大幅移動的打鬥動作（大動作會變形、不理速度字）。
- 可以接近的部分：構圖與透視（Z-Image＋ControlNet）、衝擊幀、速度線、甩鏡、鏡頭晃動、衝擊波、剪輯節奏、音效，多半是後製與程式。
- 做法建議：一鏡一鏡做「關鍵圖＋FastWan 小動作（只取最好的 1 秒）＋程式運鏡與特效」；需要大動作的鏡頭改用 Blender 3D 假人定姿勢與鏡頭，再當 ControlNet 骨架生圖（解決逐格動畫鏡頭距離不一致的問題）。
- 預估：特效／構圖型的鏡頭有機會接近參考；連續大動作的鏡頭目前到不了 95%。

## 不要用的

- Wan2.2 14B：16GB 太慢（有人回報 M1 Max 2 秒影片 80 分鐘以上）。
- LTX-2／2.3：授權是 license: other。
- FastWan MLX 版（lBroth/FastWan2.2-TI2V-5B-MLX）：bf16 共 24GB，文字編碼器 11.4GB，16GB 放不下。
