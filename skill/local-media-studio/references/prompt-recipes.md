# 成功配方庫

使用者評為好、或 A/B 對照明顯勝出的提示詞，連同 seed 與參數記在這裡。下次同類素材從這裡改起。
格式：日期、用途、模型與尺寸、提示詞全文、seed、為什麼好、還不夠好的地方。

## 圖片（Z-Image-Turbo）

### 2026-12-15 野生動物寫實照：非洲野貓在岩縫（A/B 勝出，待使用者確認）
- 864×1536，seed 1001／2001 都好
- A（原稿）：`a wild african wildcat crouching hidden inside a narrow rock crevice in a dry savanna at golden hour, eyes glowing, watchful`。結果品種畫成豹紋的藪貓，看不到草原，也沒有金色光。
- A+：
  > An award-winning wildlife photograph of an African wildcat, a slender sandy-grey wild cat with faint tabby stripes on its legs, a ringed tail and reddish backs of the ears, crouched low and alert in the shadow of a narrow crevice between weathered granite boulders. Behind the rocks a dry golden savanna stretches away with sparse acacia trees. A low golden-hour sun from behind and to the left rims its fur with warm light, and its amber eyes catch the light as it stares straight at the camera. Shot at eye level with a 300mm telephoto lens, shallow depth of field, the background melting into a soft warm blur, fine fur detail, natural colors, vertical composition with the cat in the lower third of the frame.
- 為什麼好：寫出品種外觀，物種就對了；寫出背景的具體物件（金合歡、草原），場景就出現了；光的方向寫清楚，岩石就有金色輪廓光。
- 還不夠：貓是坐著，不是伏低；也沒有躲在岩縫裡面。姿勢要再加強（例如 `belly close to the ground`）。

### 2026-12-15 居家寫實照：多隻貓坐在紙箱裡（A/B 勝出，待使用者確認）
- 864×1536，seed 1005 最好
- A（原稿）用了 `illustration-like lighting`，整張變成扁平插畫，跟同一支影片的其他寫實照片不搭。
- A+：
  > A warm photorealistic interior photograph of a cozy living room in late afternoon. Five cats of different colors, an orange tabby, a black cat, a white cat, a grey tabby and a calico, each sit inside their own plain brown cardboard box of a different size, scattered on a light oak floor in front of a beige linen sofa. One cat peeks over the rim, one is curled up asleep, one rests a paw on the edge of its box. Soft golden sunlight streams through a window on the left, casting long gentle shadows, with dust motes glowing in the light. Shot from a low angle at the cats' eye level with a 35mm lens at f/2.8, the nearest box in sharp focus and the room behind it gently blurred, natural warm color grade, vertical composition.
- 為什麼好：開頭寫明媒材（寫實照片），風格就跟整個系列一致；`plain brown cardboard box` 讓紙箱上沒有印字；光線和鏡頭寫清楚，畫面有景深和午後陽光。
- 還不夠：指定 5 隻不同花色，實際的數量和花色不完全對（兩隻三花擠同一箱，seed 2005 有一隻跑到沙發上）。數量、每隻的位置，模型很難精確照做；要精確就減少隻數，或分開生成再合成。

## 影片（FastWan2.2）

- 2026-12-14 預告第二幕：女主角特寫，使用者評為最佳。配方在 `video.md`「電影感鏡頭配方」。
