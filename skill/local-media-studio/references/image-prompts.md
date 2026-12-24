# Z-Image-Turbo 提示詞與素材寫法

這些都是在之前的專案中實測得到的結論：機器人格鬥遊戲 PROMPT CAGE、像素生存恐怖遊戲《驚蟄》DEEPWAKE、電暖器商品圖。

## 模型特性

- **設定**：8 步、`res_multistep` 取樣器、CFG 1。這些參數都寫在 `gen-batch.py` 裡，不用改。
- **CFG 1 時反向提示詞完全無效**。工作檔裡的 `negative` 只留作參考，不會產生任何效果。CFG 調高雖然會啟用反向提示詞，但時間大約會變成兩倍，通常不值得。
- **提示詞用英文寫**。角色描述、畫風、背景各寫成常數，所有圖共用同一份，角色才會一致。
- **同一個角色在不同方向、不同動作都用同一組 seed**（例如 1001、2002），看起來會比較像同一個人。換 seed 畫面變化很小（2026-12-15 實測），要變好只能改提示詞；個別 seed 偶爾有固定的小毛病（例如 1001 的背景常偏灰），遇到就換一個。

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
- 研究：爆紅的人體機轉 Shorts（10–44 秒，觀看數十萬到數千萬）都是單一主角、單色或暗色背景、一個發亮的器官，鏡頭跟著一樣東西走。貓的體內機轉幾乎沒人做，是可以切入的缺口。

## 照 YouTube 範例重現畫面（2026-12-17 實測，每項 2–3 輪達到參考畫面的效果）

逐項對照參考截圖寫檢查清單，一次只改沒過的那幾項。有效的寫法：

- **商品廣告五塊框架**（影片 2 的手錶例）：產品描述（材質、顏色、零件）＋鏡頭（角度、距離）＋場景（背景顏色、表面）＋光（輪廓光、反光顏色）＋質感（`photorealistic 3D product render`）。比「做一支手錶廣告」好非常多。時長、比例是影片參數，不寫進生圖提示詞。
  - 錶盤近景：`dramatic low angle close-up of a ... dive watch face tilted toward the camera, deep teal blue sunburst gradient dial with a soft light sweep, thick polished steel bezel with coarse coin edge knurling in the foreground ...`。錶盤上會出現假品牌字（參考片也有字，可以接受；要乾淨就局部重繪）。
  - 機芯微距：`extreme macro shot inside a mechanical automatic watch movement: a large polished gold spoked gear wheel ..., silver steel bridges with fine circular perlage pattern`。
- **金龍**：寫 `a golden Chinese dragon flying to the right above a sea of clouds at sunset ..., an enormous mane of hundreds of long thin flowing ribbon strands in pale gold, cream and bronze streaming backward to the left, polished gold scales with jade green accents, glowing warm golden sky` 兩個種子都是金色，構圖（頭在右、鬃毛往左飄、雲海在下）也和參考片一樣。寫了 head and neck 還是會畫出全身，但這個構圖剛好就是參考片的樣子。
- **真的水彩感**：`Delicate loose watercolor illustration on very pale warm cream paper with lots of empty space, soft bleeding pigment edges and visible paper grain, ... thin branching pink and red coral sprigs drawn with fine ink lines along the bottom edge, ... pastel colors, gentle hand painted children's book style`，才有暈開的邊、紙紋、細線珊瑚。
- **做舊質感**（影片 2 的寫實 3D 機關一）：`glossy red and gold glass baubles with tiny scratches, worn paint and frost`，球上會有積雪和霜，比光溜溜的塑膠感真實。
- **構圖分上下**：`the tree fills the lower half of the frame ... a vast deep blue night sky full of stars in the upper half with one bright shooting star on the left`，比只寫 low angle 準。（流星只適合靜態圖；要做成影片的別寫，見 `video.md` §4。）
- **雨後山城**：`at blue hour dusk, ... hundreds of stacked old residential apartment blocks with many warm orange glowing windows, a big red steel arch bridge in the middle ground spanning a wide misty river valley`。沒寫 blue hour 和 many windows 會像白天。
- **爆炸圖**：見 `video.md` §3e「產品爆炸圖」。

## 沒用的寫法／換方法（一行一條：不要 X，改 Y）

圖片相關的失敗寫法只寫在這裡（影片的在 `video.md` §4、3D 來源圖的在 `3d-models.md`）。寫提示詞前先看一遍。

**文字與否定句**
- 不要寫 `no text`、`no title`、`no logo`、`no watermark`：CFG 1 時反向無效，寫了反而更容易出字。改成刪掉會引出字的東西（招牌、書、螢幕、標籤；紙箱寫 `plain brown cardboard box`）。
- 不要寫 words、text、title、label、ID 編號（`key: A1`）、`game box art`、`... league`、品牌、雜誌、遊戲名稱：會冒出標題字、盒子封面、logo（刪掉後 6/6 正常）。

**畫風與前綴**
- 不要寫相機器材（`shot on a full-frame camera with an 85mm lens`）：畫面會出現一台相機。改 `85mm lens look, f/1.8 shallow depth of field`。
- 共用畫風前綴不要放主體細節（`fine fur strands, realistic eyes`）：所有鏡頭都會長出毛茸茸大眼生物。前綴只放光線、色調、鏡頭感，主體細節寫在每一張自己的描述。
- 寫實照片系列不要混插畫字眼（`illustration-like lighting`）：整張會變扁平插畫。開頭寫明媒材（`A warm photorealistic interior photograph of…`）。
- 不要靠 `desaturated, high-contrast bleach-bypass color` 調出低飽和高反差：木頭、杯子照樣很暖，反差沒變高（2026-12-24 同場景同種子比過，1 次）。改生成後調色。
- 不要靠 `a halation glow around the highlights` 做亮部光暈：燈罩邊緣還是乾淨的，沒有光暈（同上，1 次）。改後製加。
- 不要在有白天窗景的畫面只加 `lit only by practical lamps visible in the scene`：窗外天光一樣亮，跟沒寫差不多（同上，1 次）。要只靠燈，場景裡就不要有亮的窗。
- 不要只寫風格名稱（`watercolor`）：只得到乾淨的卡通。改寫看得到的特徵（暈開的邊、紙紋、留白、細墨線）。
- 要動的寫實起始圖不要用柔焦、霧面、低對比的畫風：見 `video.md` §4 第一條。

**主體與構圖**
- 不要只寫名稱（器官、零件、`Chinese dragon`）：喉頭會變腰子、龍會變綠色。改描述形狀、顏色、材質（`a short pale tube of ring-shaped cartilage bands`、`polished gold scales`）。
- 畫動物的腦、神經不要只寫器官：會畫成人頭。加物種特徵（`feline skull, pointed ears, whiskers`）。
- 喉嚨、發聲類描述（`opening and closing`、`meow`）會讓動物張嘴：要閉嘴就直接寫 `mouth closed`。
- 不要寫「A and B among ...」：兩個主體會黏在一起（小丑魚坐在海龜背上）。改 `A on the left, a separate B in the upper right`。
- 只要頭部特寫時不要寫 `close-up side view of a dragon head`：還是畫整條龍。改 `Extreme close-up portrait of only the head ..., the head fills the right half of the frame, the rest of the body out of frame`。
- 頭像不要列褲子、靴子：會畫成全身像。改用「只有上半身」的角色描述。
- 前景框景不要只寫 `blurred branches framing the foreground`：會畫成清楚的樹。改 `seen through very close ... branches in the immediate foreground that are heavily blurred out of focus and frame the left, right and top edges`。
- 背面、斜後方不要只靠文字（20 張 1 張對）：改「背面專用描述＋ControlNet 骨架＋strength 1.0」（見上方「俯視遊戲的角色方向圖」）。
- 數量、每隻的位置不要指望模型精確照做（5 隻不同花色的貓會擠在一起、跑位）：減少數量，或分開生成再合成。

**顏色**
- 紅寶石不要一直改字（ruby、crimson、traffic-light red 都還是紫）：改用 `tools/images/hue_fix.py 圖.png 新圖.png` 把紫色轉紅。
- 不要靠換 seed 碰運氣變好：Z-Image-Turbo 換 seed 幾乎是同一張圖。要變好只能改提示詞。

