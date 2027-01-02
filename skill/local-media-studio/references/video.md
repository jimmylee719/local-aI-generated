# 影片

這份只放**使用者驗收過的配方**、**沒用的寫法（一行一條）**、**工具用法**。
- 有更好的配方就直接取代舊的，舊的不留對照（要看舊版翻 git 歷史）。
- 失敗的做法不寫過程，只在 §4「沒用的寫法／換方法」留一行「不要 X，改 Y」，避免重犯。影片相關的都集中在 §4，不要散在別的段落或別的檔案。
- 配方改了，同一個 commit 也要更新 `shorts-prompt-rules.md`（自動管線讀的精簡版）。

## 1. 模型：FastWan2.2-TI2V-5B

- Wan2.2 TI2V-5B 的 DMD 蒸餾版，3 步出片，Apache-2.0。主模型 `FastWan2.2-TI2V-5B-Q6_K-comfy.gguf`（4.14GB）、文字編碼器 `umt5-xxl-encoder-Q4_K_M.gguf`、VAE `wan2.2_vae.safetensors`。`setup/download_models.py` 會自動用 `scripts/fix_sdcpp_gguf.py` 轉成 ComfyUI 格式。
- 取樣：`SamplerCustom` + `lcm` + `ManualSigmas("1, 0.757, 0.522, 0")`，cfg 1，`gen-wan-i2v.py` 的預設。
- 寬高 32 的倍數，格數 4n+1，24fps。

| 設定（Apple M6、16GB） | 時間 |
|---|---|
| 640×352、81 格 | 80 秒 |
| 960×544、81 格 | 約 230 秒 |
| 704×1280 直式、81 格 | 約 9 分鐘 |
| 1280×704、81 格（分塊解碼，預設品質） | 約 10 分鐘 |

## 2. 每支片都要走的流程

1. **起始圖**決定八成品質：照 `image-prompts.md`、`prompt-quality.md` 做到 A+。寫實片的起始圖要**清楚、顏色真實**（見 §4 第一條）。
2. **動作提示**照下面公式寫。
3. 生成後一律 `tools/video/color_lock.py 原片.mp4 新片.mp4 --ref 起始圖.png`（丟掉開頭 6 格跳色，鎖亮度／對比／飽和）。暗部很多的起始圖用 `--ref` 會發灰，就不加。
4. 鎖色**之後**才用 `tools/video/i2v_drift.py 新片.mp4 --vs 起始圖.png` 量漂移、抽格拼圖看；原始檔的數字會誤判成變形。
5. 要慢就後製慢放（模型不理速度字）：
   `ffmpeg -i 輸入.mp4 -vf "minterpolate=fps=36:mi_mode=mci:mc_mode=aobmc:vsbmc=1,setpts=1.5*PTS,fps=24" -an -c:v libx264 -crf 18 輸出_slow1.5x.mp4`
6. 每鏡只留最好的 2–3 秒。

**動作提示公式**（20–50 個英文字，順序固定）：主體 → 一個具體小動作 → 什麼保持不變 → `Fixed camera, <光源> stays soft and steady, colors remain stable.`
- 動作要接著起始圖「已經在做」的那一刻；照**生成出來的圖**寫，不是照當初的圖片提示詞（圖裡尾巴豎著，就不能寫 tail low）。
- 會動的部位寫小幅度、跟身體走（`swaying slowly and only a little`、`like a soft rope`）。
- 說出不動的東西是最大的品質槓桿：姿勢／朝向（`stays in side profile facing right`）、原地動作（`bobs up and down in place`）、外觀（`its face, stripes and white paws stay the same`）、顏色（`keeps its jade green and gold colors`）。
- 不要把畫面描述再寫一次。

## 3. 驗收過的配方

### 3a. 電影感特寫（2026-12-15 v2，使用者評目前影片最佳）
完整提示詞在 `prompt-recipes.md`「女主角特寫：電影感、動作小」。重點：
- 起始圖 1920×1088：特寫、臉置中、**臉上有正面主光**＋背後金色輪廓光、空氣粒子、淺景深、明確表情。共用畫風 `cinematic film still, shot on ARRI Alexa 65, anamorphic lens, dramatic volumetric light, teal and orange color grade, photorealistic, highly detailed`（背景可以有霧，主體要清楚）。
- 影片 960×544、81 格、seed 2：只寫 2–3 個小動作＋`static camera, subtle slow push in`。
- 後製：從第 8 格起取 67 格（約 2.8 秒）→ 放大到 1920 寬裁 2.39:1（1920×804），人往上移讓眼睛在上三分之一 → 調色：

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
- 情緒鏡頭用特寫；大場景（母艦、城市）細節多容易糊，用很慢的推近、鏡頭短一點。

### 3b. 寫實貓走路 D／E（2026-12-16，使用者評「每一幀都沒失真、動作跟真貓一樣、顏色很準」）
起始圖 864×1536，seed 2001，前綴 `Vertical 9:16 frame, photorealistic cinematic photograph, true-to-life colors, subtle film grain`：
> A real adult brown tabby domestic shorthair cat with clear dark mackerel stripes, a white chin and white front paws, amber-green eyes, walking toward the camera across a dark polished wooden living room floor at night, caught mid-stride with one front paw lifted, body low and relaxed, tail held low behind it. The only light is cool pale blue moonlight from a window behind the cat, rim-lighting its fur and ears and reflecting softly on the floorboards; the room behind is dim and softly out of focus. Eye-level camera close to the floor, 50mm lens look, shallow depth of field, sharp focus on the cat's face

影片 704×1280、97 格、seed 8（生成的圖尾巴是豎的，所以寫 upright），兩版都通過，之後 `color_lock --ref`：
- D：`The tabby cat walks slowly toward the camera with a smooth natural cat gait, paws placed one after another, shoulders rolling gently, head level and steady. Its tail stays held upright behind it with a soft relaxed curve at the tip, swaying slowly and only a little from side to side in rhythm with its steps. Its face, stripes and white paws stay the same. Fixed camera, the moonlight stays soft and steady, colors remain stable.`
- E：`The tabby cat walks slowly toward the camera with a smooth natural cat gait, paws placed one after another, head level and steady. Its upright tail follows the body naturally, the tip bending loosely and swaying gently like a soft rope. Its face, stripes and white paws stay the same. Fixed camera, the moonlight stays soft and steady, colors remain stable.`

### 3c. 摸貓 F＋慢放 1.5 倍（2026-12-16，使用者評最好：「頭也會因為撫摸的力道稍微移動，最自然」）
起始圖 864×1536，seed 2002，同一個前綴：
> A real orange tabby domestic cat with soft fluffy fur, curled up asleep in a round ball on the lap of a person in a dark green knit sweater, eyes gently closed, mouth closed, chin tucked onto its front paws, tail wrapped around its body. The person's relaxed hand rests flat on the cat's back, fingers slightly spread in the fur. Framed from the person's chest down, face not visible, sitting on a charcoal grey fabric sofa. One warm table lamp on the left is the only light, a soft warm glow from the side; the living room behind falls into soft bokeh. Camera at chest height looking slightly down, 50mm lens look, shallow depth of field, focus on the cat

影片 704×1280、97 格、seed 8，之後 §2 第 5 步慢放 1.5 倍：
`The person's hand rests on the sleeping ginger cat's shoulder, fingers relaxed and spread in the fur. It slides slowly a short way down the cat's back in one smooth natural stroke, the soft fur parting under the fingers, the wrist relaxed. The cat stays curled up asleep on the lap with eyes closed, its body rising and falling gently with each breath. The cat's face, stripes and the green sweater stay the same. Fixed camera, the lamp light stays soft and steady, colors remain stable.`
- 寫法：手「已經放在」貓身上 → 一段短而具體的撫摸路徑 → 手和毛的接觸細節。模型會自己補出貓被推動的反應。

### 3d. 黏土小丑魚（2026-12-17，使用者評「非常好」）
- 起始圖（1280×720，seed 1001）：`Claymation stop-motion film still, a round chubby handmade plasticine orange clownfish with huge glossy cartoon eyes and white stripes swimming over a colorful clay coral reef with purple and red anemones, a pink jellyfish on the right, visible fingerprint texture on the clay, bright turquoise water, soft studio lighting, shallow depth of field, charming`
- 動作（960×544，81 格，seed 2）：`Stop-motion claymation, the round plasticine clownfish stays in side profile facing right and gently bobs up and down in place, flapping its small fins, its big round cartoon eyes and shape stay the same, the pink jellyfish pulses slowly, static camera, steady lighting, colors remain stable`
- 後製 `color_lock --ref`。結果：魚全程側面、眼睛和形狀不變。魚只在原地浮動，不會游過畫面。
- 3D 黏土、玩具質感可以用 FastWan；紙上的水彩、水粉要用程式動畫（§5）。

### 3e. 產品爆炸圖（2026-12-17，程式動畫，零件形狀顏色全程不變）
AI 只生圖，動畫交給程式；直接叫 FastWan 爆開完全不會分開。
1. 爆炸圖（Z-Image 1280×720）：`Premium product photography exploded view of a modern silver vinyl turntable on a white matte cube pedestal, three-quarter view from slightly above, every component separated and floating in evenly spaced horizontal layers stacked straight up above the base: black vinyl record at the top, then the aluminum platter, rubber mat, tonearm assembly, green circuit board, small motor, and the brushed aluminum chassis resting on the pedestal, all layers perfectly aligned on one vertical axis, clean white seamless studio background, soft diffused light, photorealistic, crisp technical detail`
   - 換產品只改零件清單（由上到下）。白色無縫背景＋展示台是切層的前提；深色背景只能當靜態圖。多生 2 張挑。
2. 動畫：`tools/video/exploded_anim.py 爆炸圖.png out.mp4 --base-y 底座頂端y --land-y 轉盤中心y [--cut y ...] [--keep x0,y0,x1,y1] [--pingpong]`
   - 先在圖上畫 y 座標網格再填數字；看程式印出的 `layers:`，每層應只有一個零件，切不開的加 `--cut`，底座上本來就有的東西用 `--keep` 框住。
   - 不要另外生「組合好的起始格」，也不要用局部重繪改出組合圖：都會變成另一台機器。起始格由程式把各層收合產生。
3. 鑽進內部：另生一張同風格內部特寫，從爆炸圖放大到 2.6 倍、後 1/3 交叉淡化。整支＝組合 → 爆開 → 鑽進 → 退回 → 倒回組合，約 15 秒。

### 3f. 3D 轉寫實：Blender 管動作和運鏡，AI 管質感（2026-12-30 試做 3 秒，使用者評「真的很棒，我們可以做電影了」）
適合 AI 做不出來的大動作、長運鏡：動作、鏡頭、節奏在 Blender 定好，AI 只負責把畫面變成照片。
**先用這支**：`~/ai-studio/comfyui/.venv/bin/python -I tools/video/realize.py job.json`（控制台「3D 轉寫實」同一支）。工作檔 `{"video", "text", "name", "folder", "strength": 0.38, "seed", "still": true}`；`still` 只做一格參考圖，看過再做整段。它會自己抽輪廓線、分段、接片，最長 20 秒。有 Blender 原始資料、要後加動態模糊時，照下面手動做（整支範例 `tools/3d/ridge_chase/run.sh`）。
1. **Blender 出兩支影片**：3D 畫面（不加動態模糊），和細輪廓線（黑底白線，人物、地形邊緣）。
2. **做一張真實化參考圖**：挑一格 3D 畫面，用 Z-Image 圖生圖，denoise 0.38，構圖不變、質感變照片。衣服、安全帽顏色以這張為準。
3. **生成**：`scripts/gen-wan-control.py`，control＝輪廓線、ref＝參考圖、init＝3D 畫面、denoise 0.88、960×544、81 格。提示詞寫「真實空拍／運動攝影紀錄片」，把每個人的衣服顏色寫清楚。
4. **動態模糊最後才加**：用 3D 的深度和相機資料逐像素算，AI 看到的原料要清楚。
- **長片分段**：一段最多 81 格，切點放在掃描、轉場或定格底下，接縫就看不到；看得見的接點用 9 格淡化。25 秒登山車片分七段實際做完（2026-12-31）；和 3D 版二選一時使用者選了 **3D 版**，所以高速、第一人稱的片預設不轉寫實，範例 `tools/3d/ridge_chase/`。
- **整支片實測出來的修法**：
  - 每段的參考圖要涵蓋那一段主要會看到的東西。參考圖取在樹林裡、後面卻露出天空，後半段就會變暗、天空多出雲；拆成兩段各給一張就好。
  - 第一人稱高速段 `denoise` 用 0.6（預設 0.88），保留較多 3D 細節，再加動態模糊，網紋就看不見。
  - 遠處小小的人車，AI 會把腳踏車畫散：背景用 AI，人車用 3D 遮罩貼回來，邊緣柔化約 10 像素，看不出接縫。
  - 鏡頭穿過人物的那一兩格 AI 畫不出來，直接用調過色的 3D 格補。
  - 畫面最下緣常冒出一排像字幕的假字：把上面的地面往下拉長 44 列（1080p）蓋掉。
  - 地上多出的小東西：沿著路的消失點方向，複製同一格較遠或較近的乾淨地面蓋掉，透視會自動對上；用左右顏色漸層補會留下圓印。
- **速度**（Mac mini 16GB，同一段 960×544、81 格）：原本 20 步 24 分 40 秒；**加速檔強度 0.6、6 步、cfg 1 是 7 分 9 秒**，輪廓吻合 0.415（原本 0.437），閃爍還低一點，車手和小徑看起來更乾淨。
- **`realize.py` 不會加動態模糊，第一人稱高速往前衝不要直接用預設值（工作檔加 `"denoise": 0.6`）**：近處地面每格移動太多，草地變糊、出現網紋，比 3D 原圖還差（2026-12-31，`realize.py` 98 格兩段接片；接縫本身正常）。空拍、跟拍沒有這個問題。
- 參考圖常見錯誤，生成影片前一定要看：遠處多一個人（寫 `a single rider … the trail beyond is empty`）、背對的人被轉成正面（寫 `seen directly from behind, only the back of … visible`）、角落多出怪東西（換種子、寫明旁邊只有什麼）。
- 對照：3D 整支約 6 秒一格，AI 約 5 秒一格。

### 3g. 角色說話：`talkface`（2027-01-01 使用者評「很自然了」；2027-01-02「火焰、眨眼、嘴形都很棒，就這個方向」）

一張圖＋英文錄音 → 嘴型對上每個音、會眨眼、轉眼神、抬眉、點頭。只移動原圖的像素，不用生成模型、不用排隊，長相和畫風完全不變。
1. **起始圖**（`gen-batch.py`）：正面或微側、兩隻眼睛和嘴都看得到、嘴閉著或微張。臉部特寫最好；遠景裡很小的臉沒試過，先讓它閉嘴當背景。
2. **錄音**（`gen-voice-vox.py`）：一句一個檔，台詞文字要和錄音一字不差。
3. **抓臉**：`~/ai-studio/comfyui/.venv/bin/python tools/video/talkface/fit.py 圖.png … --check 總覽.jpg`。看總覽：綠＝上緣、青＝下緣、紫紅＝虹膜。13 張試過：8 張全自動，鬍子多或中景的 5 張要寫 `.hint.json`（格式在 `fit.py` 開頭，只要大概位置）。
4. **做成影片**：`talk.py 工作.json`（格式在檔案開頭）。7 秒 1080p 約 11 秒做完。
5. **接進自己的剪接程式**（有鏡頭推移、多角色對話）：`from rig import Talker`，用 `still(t)`＋`offset(X,Y,t)`；把對方講完話的秒數給 `others`，角色會在那時眨眼，像在聽。整支片切 5 段平行算再接起來。
- 學習小卡（單字、片語、文法、時態、發音、常見錯誤）：`talkface/cards.py`。每分鐘最多 3 張、停至少 4.6 秒、放在沒有臉的那一邊；下一句換畫面就把停頓拉長。會洩漏劇情答案的卡放到揭曉之後。
- 為什麼有效：m／b／p 閉嘴的準確度從 58%（跟音量）提高到 9 成以上（跟每個音，±30 毫秒內）；眼皮是畫上去的皮膚漸層，不是拉長睫毛。
- 對話：誰說話就拍誰，不要讓聽的人的臉配別人的聲音。兩人同框用 `storyfilm` 的 `DUO`（每張臉切下來各自對嘴再貼回），微側臉可以，hint 只寫看得見的那隻眼睛；鏡頭要推近，臉太小嘴動了也看不出來。
- 插畫裡的火：不要把靜止的火扭一扭（使用者：「很不行」）。把壁爐那塊切成 512×512 用 FastWan 燒 81 格，對色後羽化貼回（`storyfilm` 的 `FIRE`），人物像素完全不動。
- 直式短片：同一組圖裁成直式就好（`storyfilm` 的 `VERTICAL`），臉在上半、字幕在三分之二處、最下面三成留空；小卡放胸口，不要蓋到臉。
- 做不到：全側臉、轉身、走路、手勢；只支援英文台詞（中文要另做發音表）。真人臉沒試過；只用自己生成的角色或本人同意的照片。

## 4. 沒用的寫法／換方法（一行一條：不要 X，改 Y）

**長片結構**
- 不要把爆炸圖做成 50 秒長片的「一張圖換一張圖＋慢推」：使用者評「完全不行，影片都沒有動」（2026-12-18 黑膠 54 秒，只有開頭爆開、結尾組回那 10 秒在動）。`exploded_anim.py` 只適合約 15 秒的短片（§3e）。長片的零件要整段都在動，改用 Blender 程式建模的真 3D 爆炸圖（`blender.md`「產品 3D 爆炸圖」，2026-12-18 使用者確認好很多）。

**起始圖**
- 寫實要動的鏡頭，不要用柔焦、霧面、低對比的畫風（`cinematic soft lighting`、`dreamy`、`soft haze`、`rich color`）：FastWan 6 格內就重畫成清楚高對比，光影全跑掉，color_lock 救不回。改用 `photorealistic cinematic photograph, true-to-life colors, subtle film grain`＋`sharp focus on <主體>`。（2026-12-17 shorts-pilot 貓鬍鬚片）
- 畫面裡不要有字（招牌、螢幕、標籤）：影片裡一定變亂碼。字後製疊上。
- 要用程式疊流星，生圖時就不要寫 shooting star：會變成一道停住的粗彗星。

**動作提示**
- 不要寫速度字（`slowly`、`calm pace`、`in slow motion`）來變慢：沒用，slow motion 還會走近變糊。改後製慢放。
- 不要用文字叫鏡頭平移、繞弧線、升高（`pans right`、`moves in a smooth curve around the main subject`、`cranes up`）：平移不理、弧線變推近、升高幅度很小，後兩種片尾還會疊影（2026-12-24 各 1 次，使用者判定沒加分）。平移、升高改後製裁切移動，環繞改 Blender。
- 寫實貓不要寫 purr：會張嘴。改 `breathes slowly`。
- 不要寫光在變（`light flickers across her face`）：模型會把臉打暗一半。改寫同一種光從頭到尾不變。
- 不要特別寫嘴唇、妝（`lips parting`）：嘴唇會變成很搶眼的橘紅色。
- 不要寫 sound waves、audio：主體會變麥克風。改 `soft amber rings ripple outward`。
- 動物不要直直朝鏡頭走很多步：會塞滿畫面、對焦變軟。改橫越畫面或只走幾步。
- 漂浮的單一物體會被補一隻手、滴液體：加 `It floats alone in empty dark space and nothing else enters the frame.`
- 耳朵抖一下這種小反應模型會忽略；不要指望它。
- 霧、流星、全像疊合、X 光、透明動物：模型不會做或 1–3 秒就擦掉（會把認得出的動物拉回正常樣子）。霧和流星用 `fx_overlay.py`；疊合特效那一段改靜態圖慢推（shorts-pilot 寫 `"i2v": false`）。
- 大動作（打鬥、翻滾、臉被打變形、甩頭）：5B 做不出、會變形。改「關鍵圖＋小動作＋程式運鏡與特效」（§5 anime_fx）。

**畫風與參數**
- 水彩、水粉這類紙上風格：FastWan 會重畫成卡通，提高解析度更糟。改 `scene_loop.py` 程式動畫。
- 3D 卡通角色（大眼睛、圓鼻子）：不要用 FastWan 讓臉動（會換成另一張偏寫實的臉，4 段全部如此），也不要用 `gen-inpaint.py` 重畫閉眼、張嘴再貼回、嘴跟著音量開合（使用者：「反而是扣分」）。改 §3g `talkface`。
- 不要用 ffmpeg 輸出單聲道 192k AAC：編碼器會卡死不結束（2027-01-01 連續三次，取樣確認卡在 aac）。改 `-ac 2`。
- 不要看原始檔的漂移數字就判變形：開頭 6 格跳色會讓數字很難看。先 color_lock 再量。

**3D 轉寫實（Fun-Control）**
- 不要把加速檔開到 1.0：對比過重，車輪方向會畫錯，輪廓吻合掉到 0.30。改 0.6。
- 不要邊跑 AI 影片邊跑後製：記憶體不夠，同一段從約 8 分鐘拖到 13 分鐘。後製也用 `heavy.py` 排隊。

**動漫打鬥**
- 不要用 FastWan 做打鬥大動作：只動得了背景沙石、口水，身體不會真的出拳（「張力三鏡」被評「差太多」）。改 §6 Blender。
- 不要用程式拼的橢球假人：沒臉沒表情，出拳時上臂會擋臉。改用 VRoid CC0 角色。
- 一個人對著鏡頭空揮（舊「一拳 v3」）：沒有被打的人就沒有力道，使用者評「實在很不好」，已移除。

**不要用的方法與模型**
- 關鍵格＋RIFE 補幀的逐格動畫：使用者 2026-12-15 判定太差（鏡頭距離不一致、中間格融化），2026-12-18 已從工具包移除。要讓角色做動作改用圖生影片或 Blender。
- Wan2.2 14B：16GB 太慢。LTX-2／2.3：授權 license: other。FastWan MLX 版：bf16 共 24GB 放不下。

## 5. 工具

- `tools/video/color_lock.py 輸入 輸出 [--ref 起始圖]`：去開頭跳色、鎖色，約 5 秒。控制台短片與 shorts-pilot 已自動套用。
- `tools/video/i2v_drift.py 影片 [--vs 起始圖]`：0→8 格差、8 格→最後差、飽和變化、最後一格對起始圖相似度。
- `tools/video/fx_overlay.py 輸入 輸出 fx.json`：`fog`（霧，至少兩層 alpha 0.6／0.35 才看得出在飄）、`meteor`（流星劃過）、`petals`（花瓣，要亮中心＋深色根部）。先 color_lock 再疊。
- `tools/video/anime_fx.py 輸入 輸出 fx.json`：zoom、shake、whip 甩鏡、speed_lines 集中線、shockwave 爆風圈（要粗、邊緣不規則、內側帶塵霧）、impact 墨線衝擊幀（1–2 格、逐格反轉）、flash、step 一拍二、trim 切暖機幀、grade 統一調色加顆粒。
- `tools/video/scene_loop.py scene.json out.mp4`：一張圖＋程式讓局部動（呼吸、尾巴／魚鰭擺、唱片轉、雨、燈光、熱氣、顆粒），畫風 100% 不變。先 `--preview 秒數 out.png` 對座標。範例 `examples/scene-loop/`。
  - 無縫循環：所有週期動作在片長內轉整數圈（30 秒 900 格：唱片 17 圈、呼吸 3.75 秒）；第 0 格與最後一格的差應接近相鄰兩格的差。
  - 同時會動的元素 2–3 種就好。1920×1088 裁上下各 4px 成 1080p。
- `tools/video/exploded_anim.py`：見 §3e。
- `tools/3d/pose_proxy.py`：Blender 假人定姿勢與鏡頭，輸出深度圖給 Z-Image ControlNet（大動作鏡頭的構圖用，測試中）。
- `tools/3d/fight/`：動漫打鬥鏡頭（VRM 角色、八角籠、衝擊特效），見 §6。
- `tools/video/longplay.py plan.json all`（範例 `examples/longplay/plan.json`）：1 小時背景音樂影片／合輯。
  - master：剪到 keep 秒、淡入 1.5／淡出 6 秒、-14 LUFS、真峰值 -1.5。compilation：整張 m4a＋時間軸（可貼 YouTube 章節）。video：循環畫面 `-stream_loop`＋`-c:v copy`，1 小時約 1 分鐘組好。
  - 音樂先用 `gen-music-best.py`，**一定看 `_pick_report.md` 的 FAIL**（會選到開頭空白很長的版本）。每組 15 首以上才不會一直重播。
  - 交付前 ffprobe 確認影音長度一致、抽第 30 分鐘畫面、時間軸與順序相符。
  - zsh 腳本不要寫 `P="python3 -I x.py"; $P`（不會拆空格），改用函式。
- 更長的 AI 影片：多段接起來（每段用上一段最後一格當起始圖，`chain_i2v`）。

## 6. 動漫打鬥：身體動作用 Blender（2026-12-29 驗收「出拳 v4」，取代 v3）

**身體大動作一律用 Blender 做**；AI 影片模型只留給背景、氣氛。使用者對 v4：「比原本的好太多了」。

**驗收配方：八角籠，閃刺拳 → 右直拳打中臉 → 慢動作**（3.2 秒、1920×1080、60 格）
```bash
tools/3d/fight/run.sh preview 預覽.png      # 9 格＋拳頭與兩張臉特寫，先看再出片
tools/3d/fight/run.sh full 成片.mp4         # 可接 fps 寬 高；換角色：ARGS="--foe 角色.glb"
```
做別的招式：複製 `punch_shot.py`，改對手 `f`、主角 `h` 兩組時間表。人物動作 `vrm_actor.py`、場景燈光鏡頭 `ring_set.py`、特效音效 `impact_post.py` 可以直接沿用。角色與材質的坑見 `references/blender.md`「VRoid／VRM 動漫角色」。

1. **先看真人**：參考 UFC 慢動作與拳擊教學逐格看，再排時間。出拳從腳和髖開始，依序是髖 → 胸 → 肩 → 手，手最後走、最快到；後腳跟抬起。從架勢到打中約 0.3 秒，出拳那段只留幾格。
2. **被打的人才是力道的來源**：頭先被甩開（0.05 秒內），胸和髖晚半拍跟上，再後退一步、手放鬆。閉眼、張嘴要在打中之後才開始，早了像預知。
3. **兩個時鐘**：動作照真實速度排，再用 `WARP` 把影片時間對到動作時間：真實速度 → 打中停約 0.09 秒 → 慢動作 → 加速收尾。改節奏不用動姿勢。
4. **側面對打的鏡位**：兩個人的臉都看得到、拳頭路徑橫越畫面，打中時鏡頭推近，收尾拉開看到全身。
5. **打中的特效**（`impact_post.py`）：1/30 秒藍黑底剪影＋白星芒 → 0.1 秒內消掉的火花與集中線 → 短色散；出拳前 0.13 秒淡入集中線。星芒超過 0.12 秒會擋住臉的反應。
6. **音效**：揮空聲、重揮、拳肉聲、低頻，全部用檔案的峰值對齊畫面，不是用檔頭。
7. **自動檢查**（渲染前會印）：腳離目標要 0.000；拳心離打點 5cm 內；折點比值超過 1.6 代表動作有硬轉折（v4 主角出拳手是 2.1，看起來順，還可以再磨）。

還做不到：衣服不會跟著甩，只有頭髮和帽繩會。

**其他已確認的結論**
- 分鏡原則：先畫分鏡定每鏡起始圖；仰強俯弱斜不安；開頭結尾各一個遠景；蓄力 → 一擊 → 停頓；快切時主角留在畫面同一區。
- 若要 AI 畫關鍵圖（背景、海報格），畫風前綴：`1990s cel-shaded anime film still, sakuga action key frame, bold clean black ink outlines, flat cel shading with hard-edged shadows, saturated cobalt blue sky, warm orange sand, high contrast, `；原創長相寫具體特徵（光頭、眉上有疤），不要寫「黑色刺蝟頭」這種會像知名角色的描述。

打鬥的沒用寫法見 §4「動漫打鬥」。
