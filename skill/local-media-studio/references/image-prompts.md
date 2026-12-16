# Z-Image-Turbo 提示詞與素材寫法

這些都是在之前的專案中實測得到的結論：機器人格鬥遊戲 PROMPT CAGE、像素生存恐怖遊戲《驚蟄》DEEPWAKE、電暖器商品圖。

## 模型特性

- **設定**：8 步、`res_multistep` 取樣器、CFG 1。這些參數都寫在 `gen-batch.py` 裡，不用改。
- **CFG 1 時反向提示詞完全無效**。工作檔裡的 `negative` 只留作參考，不會產生任何效果。CFG 調高雖然會啟用反向提示詞，但時間大約會變成兩倍，通常不值得。
- **在正向提示詞裡寫出不想要的東西，反而會把它畫出來**。例如寫 "no text"、"no title"、"no logo"，出現文字的機率會更高。正確做法是刪掉會引出文字的字眼。
  - 實例：寫了 "robot fight league" 或 "game box art"，大約一半的圖會出現標題字和盒子封面；刪掉這兩個詞後 6/6 都正常。
  - 提示詞裡不要出現 words、text、title、label、ID 編號（例如 "key: A1"）。
- **提示詞用英文寫**。角色描述、畫風、背景各寫成常數，所有圖共用同一份，角色才會一致。
- **同一個角色在不同方向、不同動作都用同一組 seed**（例如 1001、2002），看起來會比較像同一個人。不同 seed 的結果差異可能很大：例如 seed 1001 的背景常常偏灰，2002 比較純。

## 背景與去背

- 要去背的素材（角色、道具）用洋紅色背景：`plain solid magenta background filling the entire frame edge to edge`。
- 這時要把畫風裡的 "flat solid background" 拿掉，兩種背景描述會互相打架。
- 即使這樣寫，有些 seed 還是會出現偏灰的粉紅、漸層，或地上的大片陰影。驗收時要挑出來，告訴使用者這幾張需要手動去背或重生。
- 圖示（icon）改用 `plain solid black background`。

## 俯視遊戲的角色方向圖

- **視角描述**：`high top-down 3/4 view, orthographic camera, no perspective`，再加上 `viewed from a high angle above looking down at the character, top of the head and shoulders visible`。
- **正面、斜前、側面**（down、downright、right）：直接寫 `facing down toward camera`、`facing down-right`、`facing right, side view` 就有效。左邊的方向用水平翻轉做就好，不用另外生。
- **背面與斜後方**（up、upright）只靠文字幾乎都會失敗，20 張裡只有 1 張正確，角色會轉回來面向鏡頭。原因是角色描述裡的臉部細節（表情、眼睛、下巴）會把角色拉回正面。有效的做法要三個一起用：
  1. **背面專用描述**：只描述從背後看得到的東西，例如後腦、外套背面、背上的結晶，完全不提臉。開頭寫 `<角色> seen from behind`，再加上 `seen from behind, back of the head and back of the clothing visible, face hidden`。
  2. **ControlNet 姿勢骨架**：用 `tools/images/poses.py` 畫出背面的 OpenPose 骨架，在 job 裡加 `"control": "<骨架圖的絕對路徑>"`。
     - 背面版：左右鏡像，不畫鼻子和眼睛。
     - 斜後版：x 方向壓到 0.6 倍、往右偏移 25，並把遠側的耳朵也拿掉。
     - 要新增姿勢，就在 FRONT 裡加 18 個關鍵點。
  3. **`"control_strength": 1.0`**：用 0.8 時，描述裡有臉部細節的角色還是會轉回正面。
  - 用這套方法 20/20 都轉成背面。
  - 副作用：駝背、蹲低這類身體特徵會被骨架拉直。這種角色要改骨架的姿勢，並在描述裡加強那個特徵。
- **動作**：`standing idle pose`、`walking mid-stride`、`crouching low, sneaking` 都有效。

## 頭像與特寫

- 描述裡只要列出褲子、靴子，就會畫成全身像。頭像要用「只有上半身」的角色描述。
- 有效的寫法：`pixel art close-up face portrait, extreme close-up of the head, face fills the frame, only the head and the top of the shoulders, <上半身描述>, <表情> expression, ...`，6/6 成功。
- 非像素風的插圖頭像可以寫 `Close-up bust portrait cropped at the chest`。

## 機器人、非人角色

- 加上 `The robots are mechanical machines with metal armor plating, not humans.`，否則容易畫成穿盔甲的人。
- 插圖要填滿畫面：`Pure illustration filling the entire frame edge to edge over a solid dark navy background.`

## 地板磚、牆、道具

- 地板磚寫 `seamless tileable texture, one continuous <材質> surface filling the entire frame edge to edge, viewed straight from above`，但成品常常帶邊框，不是真的無縫。要拿來拼接，需要後製（裁切、做成 offset 再修接縫），或者跟使用者說明這是參考圖。
- 牆壁用文字很難生成「頂面＋立面」的 3/4 視角牆，容易長得像一塊地板。要用的話，先少量測試。
- 機械類道具（配電箱、儀表板）有時會長得像一張臉，驗收時要特別看。
- 道具寫法：`pixel art game prop, high top-down 3/4 view, <物件>, ..., single object, centered`。

## 畫風

- 每個專案先定一段畫風描述，給使用者核准後放進所有提示詞。
- 已核准的畫風：
  - **機器人格鬥 v2**：`retro arcade fighting game art, bold cel shading, thick black outlines, limited palette of deep navy, hazard yellow, signal red and cyan glow, dramatic rim lighting, halftone dots, gritty underground robot fighting pit, 1990s video game illustration, high contrast, clean silhouette`
  - **《驚蟄》像素風**：`pixel art, 16-bit era survival horror game asset, high top-down 3/4 view, orthographic camera, no perspective, clean pixel clusters, limited palette, cold desaturated blue-grey tones, subtle rim light, dark atmospheric lighting, crisp silhouette, readable at small size`
- 商品照（例如電暖器）如果合成感太重，使用者會要求重做。寫法上要偏向真實攝影：真實的居家場景、自然光、景深，避免「完美棚拍」加上「漂浮的產品」這種組合。

## 小尺寸遊戲用圖

- 網頁遊戲裡的卡牌、頭像如果只需要 72px，就用 PIL 縮成 webp。再打包進遊戲。
- 本機能生的，就不用 Hugging Face 的線上額度。

## 科普 Shorts 畫風（2026-12-16 實測，貓咪呼嚕機轉）

- **寫實貓＋全像 X 光疊合**效果最好，看起來寫實，又一眼看得出是科普。寫法：`Photorealistic cinematic photograph of a real cat ..., with a glowing semi-transparent holographic x-ray overlay revealing the anatomy inside its body in cyan and amber light lines, documentary science film look`。
- **3D 醫學透視**：`High-end 3D medical animation still, photorealistic biological render, subsurface scattering on tissue, translucent anatomy, volumetric light, dark deep-teal background with soft floating particles`。玻璃透明貓、喉頭剖面都很穩。
- **畫動物的腦、神經時要寫物種特徵**（`feline skull, pointed ears, whiskers`），否則解剖圖會畫成人頭。
- **不要寫相機器材**：寫 `shot on a full-frame camera with an 85mm lens` 時，畫面裡出現了一台相機。只寫 `85mm lens look, f/1.8 shallow depth of field`。
- **同一支片的共用畫風前綴要「主體中立」**：前綴裡放了 `fine fur strands, realistic eyes`，結果所有微距、組織鏡頭都長出有大眼睛的毛茸茸生物；寫「cells」也容易變成有臉的小生物。毛髮、眼睛這類主體細節寫在每一張自己的描述裡，前綴只放光線、色調、鏡頭感。
- **只寫器官名稱會畫錯**：喉頭會變成腰子、湯匙。要直接描述形狀，例如 `a short pale tube of ring-shaped cartilage bands`。
- **喉嚨、發聲類的描述會讓貓張嘴**（opening and closing、meow）：要閉嘴就直接寫 `mouth closed`。
- 研究：爆紅的人體機轉 Shorts（10–44 秒，觀看數十萬到數千萬）都是單一主角、單色或暗色背景、一個發亮的器官，鏡頭跟著一樣東西走。貓的體內機轉幾乎沒人做，是可以切入的缺口。
