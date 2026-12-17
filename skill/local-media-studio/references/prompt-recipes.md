# 成功配方庫

使用者評為好、或 A/B 對照明顯勝出的提示詞，連同 seed 與參數記在這裡。下次同類素材從這裡改起。
格式：日期、用途、模型與尺寸、提示詞全文、seed、為什麼好、還不夠好的地方。

## 圖片（Z-Image-Turbo）

### 2026-12-15 野生動物寫實照：非洲野貓在岩縫（使用者確認：品質不錯）
- 864×1536，seed 1001／2001 都好
- A（原稿）：`a wild african wildcat crouching hidden inside a narrow rock crevice in a dry savanna at golden hour, eyes glowing, watchful`。結果品種畫成豹紋的藪貓，看不到草原，也沒有金色光。
- A+：
  > An award-winning wildlife photograph of an African wildcat, a slender sandy-grey wild cat with faint tabby stripes on its legs, a ringed tail and reddish backs of the ears, crouched low and alert in the shadow of a narrow crevice between weathered granite boulders. Behind the rocks a dry golden savanna stretches away with sparse acacia trees. A low golden-hour sun from behind and to the left rims its fur with warm light, and its amber eyes catch the light as it stares straight at the camera. Shot at eye level with a 300mm telephoto lens, shallow depth of field, the background melting into a soft warm blur, fine fur detail, natural colors, vertical composition with the cat in the lower third of the frame.
- 為什麼好：寫出品種外觀，物種就對了；寫出背景的具體物件（金合歡、草原），場景就出現了；光的方向寫清楚，岩石就有金色輪廓光。
- 還不夠：貓是坐著，不是伏低；也沒有躲在岩縫裡面。姿勢要再加強（例如 `belly close to the ground`）。

### 2026-12-15 居家寫實照：多隻貓坐在紙箱裡（使用者確認：品質不錯）
- 864×1536，seed 1005 最好
- A（原稿）用了 `illustration-like lighting`，整張變成扁平插畫，跟同一支影片的其他寫實照片不搭。
- A+：
  > A warm photorealistic interior photograph of a cozy living room in late afternoon. Five cats of different colors, an orange tabby, a black cat, a white cat, a grey tabby and a calico, each sit inside their own plain brown cardboard box of a different size, scattered on a light oak floor in front of a beige linen sofa. One cat peeks over the rim, one is curled up asleep, one rests a paw on the edge of its box. Soft golden sunlight streams through a window on the left, casting long gentle shadows, with dust motes glowing in the light. Shot from a low angle at the cats' eye level with a 35mm lens at f/2.8, the nearest box in sharp focus and the room behind it gently blurred, natural warm color grade, vertical composition.
- 為什麼好：開頭寫明媒材（寫實照片），風格就跟整個系列一致；`plain brown cardboard box` 讓紙箱上沒有印字；光線和鏡頭寫清楚，畫面有景深和午後陽光。
- 還不夠：指定 5 隻不同花色，實際的數量和花色不完全對（兩隻三花擠同一箱，seed 2005 有一隻跑到沙發上）。數量、每隻的位置，模型很難精確照做；要精確就減少隻數，或分開生成再合成。

## 影片（FastWan2.2）

### 2026-12-17 黏土小丑魚：3D 黏土魚在水裡浮動（使用者確認：非常好）
- 起始圖、動作提示詞全文、種子和後製見 `video.md` §3d「黏土小丑魚」。
- 為什麼好：寫明保持側面朝右、只在原地上下浮動、眼睛和形狀不變，再用 color_lock 對起始圖校色；黏土質感、大眼睛全程不變，鰭和水母都在動。

- 2026-12-14 預告第二幕：女主角特寫，使用者評為最佳（但覺得光線不足）。v2 的重點與後製調色在 `video.md` §3a「電影感特寫」。

### 2026-12-15 女主角特寫 v2：補臉部主光＋光線／背景不變（使用者確認 V3 較好，目前影片的最佳配方）
- 起始圖 1920×1088 seed 7202；影片 960×544、81 格、seed 2；後製取第 8 格起 67 格。
- 起始圖 A+（畫風同原配方）：
  > dramatic close-up portrait of a young woman in her late twenties with dark windswept hair and a weathered leather jacket, standing on a stone temple terrace at dawn, looking up at the sky in awe. Her face is clearly lit and well exposed by a soft warm key light from the front left, like low sunrise light bouncing off pale stone, with gentle fill in the shadows and bright catchlights in her eyes. A strong golden rim light from behind outlines her hair and shoulders. Soft dust particles glow in the air, shallow depth of field, misty mountains blurred in a bright hazy background, face centered in frame, serious determined expression, luminous high dynamic range image with detailed skin texture
- 動作 A+：
  > She slowly lifts her gaze toward the sky in one smooth continuous motion across the whole shot, her lips parting slightly in awe. Loose strands of her dark hair drift gently in a light breeze and fine dust particles float through the warm sunlight. Her face stays evenly lit by the same soft golden morning light from start to end, the misty background stays still and softly blurred. Static camera with a very subtle slow push in, smooth cinematic motion.
- 結果（後製後畫面平均亮度，0–255）：V1 原版 92 → V2 只換起始圖 111～113 → V3 起始圖＋動作都換 110～111。
  - V2：比較亮，但開頭幾格臉偏洋紅，中後段臉又變成半邊陰影，背景的霧變成清楚的湖面（偏離起始圖）。
  - V3：臉從頭到尾都有光，背景的霧也保留下來，最貼近起始圖。
- 還不夠：V3 中後段嘴唇變成很搶眼的橘紅色，下一版拿掉 `lips parting` 那句。後製改用 `bright` 調色（暗角較輕、暗部稍微提亮），比原本的 `film` 調色不悶。

### 2026-12-15 女主角特寫：官方公式動作提示詞（使用者選這版：動作小、破綻少）
- 起始圖同 v2（A+ 起始圖），seed 2、960×544、81 格。
- 動作提示詞（Wan 官方 I2V 寫法：只寫動作＋運鏡）：
  > She slowly lifts her gaze toward the sky and her eyes widen slightly in awe, while a few loose strands of hair drift in a light breeze. Her face stays softly lit from the front left by warm sunrise light, exactly as in the first frame, with a golden rim light on her hair. Fixed camera with a very slow, subtle push-in.
- 和 V3 比：動作比較小、比較穩、沒有橘色嘴唇；但霧變成湖面，右半邊臉陰影較重（亮度 110 → 107）。
- 使用者的判斷：選它不是因為官方寫法本身比較好，而是**動作小、破綻少**。動作多比較像電影，但需要更精細的微調。下一步：以這版為底，一次加一點動作做 A/B。
- 後製建議加顏色拉回起始圖（強度 0.8）。

## 配音（Qwen3-TTS）

### 2026-12-15 溫度 0.7（使用者確認：聽起來舒服多了）
- `temperature 0.7`、`top_p 0.9`，speaker Serena，instruct `用台灣口音、自然有精神的短影音旁白語氣說，語速稍快`。
- 6 句貓窩稿：0.7 兩組 0 錯字；0.9 兩組各 1、5 個錯字（收容所→社容所、紙板→指板、貓→貌、縮→鎖）。
