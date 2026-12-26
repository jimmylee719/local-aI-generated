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

## Blender 程式生成（整個場景都用程式蓋）

### 2026-12-18 黃昏貓街逐層搭建：55 秒 Shorts（使用者確認：「這就是我想要的感覺，光是這個就能經營社群」）
- 腳本、鏡頭路線、發光強度、音效都寫在 `blender.md`「逐層搭建短片『黃昏貓街』」。
- 為什麼好：一個連續鏡頭從空地蓋到黃昏，每一層都看得懂；燈一盞盞亮起來；最後貓走進來，給整條街生命。開頭 2 秒先放成品當鉤子。
- 還不夠好：解析度用 720×1280 渲，再放大到 1080×1920。

### 2026-12-18 黑膠唱盤 3D 爆炸圖：54 秒 Shorts（使用者確認：「比以前好太多了」）
- 全部零件用程式建模、整段都在動。做法和坑寫在 `blender.md`「產品 3D 爆炸圖」。
- 還不夠好：爆開時最上層有點出畫；唱針特寫太近；細節（材質、零件數）還能再加。
- 2026-12-19 使用者補充：「黑膠爆炸，也很棒，但是細節沒有做出來，這個未來要在優化，整個爆炸工程運作的細節」→ 下次要示範每個零件怎麼運作（見 `blender.md`）。

### 2026-12-19 熱門題材 10 支逐層建模／動畫 Shorts（使用者確認：「整體都很好，甚至細節也有做到」）
- 片型：`iso_gamer_room`、`watermill_cottage`、`mech_spider`、`ramen_rain`、`prop_plane`、`dusk_treehouse`、`mecha_walker`、`marble_machine`、`storm_lighthouse`、`steam_train`（腳本在 `tools/3d/scenes/`，做法在 `blender.md`「場景片型」）。
- 使用者原話（2026-12-19）：「蝴蝶飛舞，白煙，音效也有對到點上」；飛機「整個起飛過程」很好；「燈塔的閃電，海浪，海做的效果都很好」；「小攤販的天氣，道路上的積水，都做得很好」；「機器人很棒」；「森林小屋的配音，蟲鳴鳥叫，螢火蟲做得很好」；「整體音效都很棒」。
- 為什麼好：每層都有會動的小生命（蝴蝶、煙、螢火蟲、雨），音效打在動作的那一格，環境音（蟲鳴、雨聲、浪聲）撐起氣氛。
- 還不夠好：飛機「起飛之後跑道會閃爍」（已修，見 `blender.md` 共面閃爍）；背景音樂「有時候會有斷點，或是鼓聲突然變大」（已改，見 `audio.md`）。

### 2026-12-20 彈子鎖剖面 20 秒循環版：Slicepedia 第一支正式片（使用者確認：「最後那一版非常清楚，可以上了」）
- 腳本：`tools/3d/scenes/world_how_pin_lock_v2.py`；shorts-pilot 片型 `how_pin_lock_v2`（字卡、旁白時間點、音效時間點都在 `resources/scenes.yaml`）。
- 結構（20 秒）：問題鉤子「為什麼錯的鑰匙轉不動」→ 彈簧壓住五組彈子 → 錯的鑰匙：彈子跨在剪切線上、鎖芯卡住 → 對的鑰匙：每道縫隙推到剪切線 → 鎖芯轉、凸輪拉回門栓。
- 為什麼好：一次只講一個因果，每段旁白都對著正在動的那個零件；callout 字卡只寫 1–3 個字的部件名（Springs、Shear line、Cam + bolt）；卡住、對齊、轉動都有對到那一格的音效。
- 踩過的坑：旁白「push」連兩次被聽寫成「pushed」，改成「press」才過品管（換成不容易聽錯的字，不是重配）。
- 還不能做變化版：腳本只有燈光、鏡頭、黏土模式可以調；要做變化版得先把鑰匙齒形、彈子數量、錯誤鑰匙的齒形改成參數。

## 影片（FastWan2.2）

### 2026-12-18 橘貓用前爪按住羽毛玩具：直式 704×1280、121 格（使用者確認：「做得很棒，有速度感也有流暢感」）
- 來源：shorts-pilot「街頭快跑貓」第 6 段（b05），流程是 FastWan i2v → color_lock。
- 起始圖（Z-Image 864×1536，seed 1005，共用風格 `vertical 9:16 composition, cinematic soft lighting, rich color, clean subject`）：
  `Photorealistic cinematic photograph, true-to-life colors, subtle film grain. Wooden floor in a cozy room. The same orange tabby, white chest and paws, amber eyes, in side profile facing right, both front paws pinning a small gray feather toy to the floor, hind legs bent, tail straight back, ears forward, mouth closed. It fills the lower half. Warm lamp light from the left. Sharp focus on the cat.`
- 動作（seed 6）：
  `The orange tabby cat keeps both front paws pressed on the gray feather toy and gently kneads it against the floor, the paws pressing down a little and the toes spreading. The feathers flutter slightly under its paws. The cat stays in side profile facing right, head lowered toward the toy, and its mouth stays closed. Its face, stripes and white paws stay the same. Fixed camera, the warm lamp light from the left stays soft and steady, colors remain stable.`
- 為什麼好：
  - 動作只在原地發生（爪子按壓、腳趾張開），讓輕的東西（羽毛）跟著抖，所以有速度感，卻沒有走位變形。
  - 側面朝右、閉嘴、花紋不變都寫明了。
  - 鏡頭固定，光從頭到尾不變。
- 同一支片裡大幅度跑動的段落，使用者評「動作不太流暢」。貓要有速度感，就照這個寫法：身體不動、局部動，讓羽毛這類小東西跟著動。

### 2026-12-17 黏土小丑魚：3D 黏土魚在水裡浮動（使用者確認：非常好）
- 起始圖、動作提示詞全文、種子和後製見 `video.md` §3d「黏土小丑魚」。
- 為什麼好：寫明保持側面朝右、只在原地上下浮動、眼睛和形狀不變，再用 color_lock 對起始圖校色；黏土質感、大眼睛全程不變，鰭和水母都在動。

### 2026-12-15 女主角特寫：電影感、動作小（使用者選定，目前影片最佳配方）
- 起始圖 1920×1088 seed 7202；影片 960×544、81 格、seed 2；後製取第 8 格起 67 格，裁 2.39:1、調色見 `video.md` §3a。
- 起始圖（共用畫風見 `video.md` §3a）：
  > dramatic close-up portrait of a young woman in her late twenties with dark windswept hair and a weathered leather jacket, standing on a stone temple terrace at dawn, looking up at the sky in awe. Her face is clearly lit and well exposed by a soft warm key light from the front left, like low sunrise light bouncing off pale stone, with gentle fill in the shadows and bright catchlights in her eyes. A strong golden rim light from behind outlines her hair and shoulders. Soft dust particles glow in the air, shallow depth of field, misty mountains blurred in a bright hazy background, face centered in frame, serious determined expression, luminous high dynamic range image with detailed skin texture
- 動作（Wan 官方 I2V 寫法：只寫動作＋運鏡）：
  > She slowly lifts her gaze toward the sky and her eyes widen slightly in awe, while a few loose strands of hair drift in a light breeze. Her face stays softly lit from the front left by warm sunrise light, exactly as in the first frame, with a golden rim light on her hair. Fixed camera with a very slow, subtle push-in.
- 為什麼好：起始圖臉上有正面主光（舊版只有逆光，臉一半在陰影裡）；動作只有抬眼、髮絲飄，破綻最少。使用者選它是因為「動作小、破綻少」。
- 還不夠：背景的霧後段會變成湖面，右半邊臉陰影稍重。要加大動作時以這版為底，一次加一項做 A/B。
- 被取代：同一天的「動作較多版」（加 `lips parting`、明寫光線背景不變）嘴唇變得很搶眼，使用者沒選，已刪除。

## 配音（VoxCPM2）

### 2026-12-26 台灣女聲旁白（使用者確認：「有抑揚頓挫，比較像真正的人在講話」，要用在頻道）
- `voice`：`台灣年輕女性，聲音溫柔自然，語速平穩的旁白`，種子 1，其餘用 `scripts/gen-voice-vox.py` 預設。
- 為什麼好：語調有起伏，不像逐字念。
- 整篇旁白（同日使用者確認：4 句「像」同一個人，「可以用」）：種子 1 那段當 `ref`，4 句各自生成（種子 11–14，不寫 `voice`），句間留 0.35 秒接起來，共 23 秒。
- 現在直接寫 `"ref": "warm_female"` 就是這個聲音。

### 2026-12-26 英文女聲旁白（使用者確認：「可以用，非常好」，英文頻道與所有配音都可以用）
- 參考聲音 `voice`：`Young American woman, warm and gentle voice, natural storytelling narration, steady relaxed pace`，種子 1，台詞 `Hi there, and welcome back. Today, let's take a closer look at something you use every day.`
- 正式稿：每段一兩句，`"ref": "warm_female"`（英文自動用這個聲音），試聽版種子 11–14，句間 0.35 秒，4 句共 23 秒。
- 為什麼好：同一段參考聲音讓整篇像同一個人；語調自然，聽打和原稿一字不差。各句音高差到 2.8 半音，使用者聽了仍認可。

## 配音（Qwen3-TTS）

### 2026-12-15 溫度 0.7（使用者確認：聽起來舒服多了）
- `temperature 0.7`、`top_p 0.9`，speaker Serena，instruct `用台灣口音、自然有精神的短影音旁白語氣說，語速稍快`。
- 6 句貓窩稿：0.7 兩組 0 錯字；0.9 兩組各 1、5 個錯字（收容所→社容所、紙板→指板、貓→貌、縮→鎖）。
- 音高起伏沒有變小（3.8 vs 3.7 半音），生成也比較快（約 62 秒 vs 97 秒）。`gen-voice-zh.py` 已改成預設。
