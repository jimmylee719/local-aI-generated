"""一集故事的全部內容（第一集「One Small Word」：使用者 2027-01-02 說火焰、眨眼、嘴形都很棒；同一天把教學改到 B1）。新的一集複製這份改，欄位說明見 README.md。"""
NORA="a 60-year-old woman with a short silver bob haircut, thin round glasses, a mustard yellow wool coat and a dark green scarf"
OWEN="a heavy 50-year-old man with a thick ginger beard, a white shirt with rolled sleeves and a dark green apron"
FINCH="a thin 75-year-old bald man with a white moustache, a brown tweed jacket and a blue bow tie"
CLARA="a 28-year-old woman with curly black shoulder-length hair and a burgundy red knitted sweater"
POT="a round white porcelain teapot with one blue stripe"
STYLE=("Still frame from a stylized 3D animated feature film for grown-ups, clean detailed character models with natural adult proportions and expressive faces, "
       "realistic wool, wood and glass materials, warm amber lamplight, deep blue winter night, sharp focus on the subject, cinematic framing")
STYLE_ENV=("Establishing landscape shot from a stylized 3D animated feature film, detailed realistic wood, snow and stone materials, cinematic framing, sharp focus")
STYLE_OBJ=("Macro still frame from a stylized 3D animated feature film, detailed realistic porcelain, wood, metal and fabric materials, warm amber lamplight, sharp focus on the object, cinematic framing")
ROOM="inside an old wooden mountain lodge lounge with a stone fireplace, amber lamps and dark blue snowy windows"
IMAGES={
 "ext_night":"A small old three-storey wooden mountain hotel standing alone in an empty landscape on a steep snowy slope at night, a few warm amber glowing windows, heavy falling snow, dark pine trees, deep blue sky, wide shot, large empty sky in the upper half",
 "nora_window":f"Medium shot of {NORA}, standing beside a frosted window {ROOM}, calm attentive face, mouth closed, looking toward the camera, holding a small cup",
 "owen_desk":f"Medium wide shot of {OWEN}, standing behind a dark wooden reception counter with brass keys hanging on the wall behind him, worried face, both hands on the counter, one amber desk lamp",
 "owen_close":f"Close-up portrait of {OWEN}, frightened worried eyes, leaning forward into amber lamplight, dark wooden wall behind",
 "box_empty":"Close-up of an open small dark wooden jewellery box lined with empty deep red velvet with a round hollow in the middle, on a dark wooden counter, amber lamp glow from the left, shallow depth of field",
 "whisper":f"Two people standing close together and talking quietly in a dark wooden hallway lit by one wall lamp: on the left {NORA}; on the right {OWEN}",
 "lounge":f"Wide shot {ROOM}. On the left {FINCH} sits in a green armchair. On the right {CLARA} sits in a separate red armchair holding {POT}. A burning fire in the middle between them. A low wooden table in front of the fire with only a brown clay teapot and a white cup on it",
 "finch":f"Medium shot of {FINCH}, sitting in a green armchair beside the fire, friendly smile, a steaming cup and a brown clay teapot on a small table next to him, {ROOM}",
 "finch_cup":"Close-up of a white cup full of hot amber tea on a saucer next to a brown clay teapot on a small wooden table, a blurred fireplace glowing behind, dark background above the cup",
 "clara":f"Medium shot of {CLARA}, sitting in a red armchair, tense nervous face, holding {POT} tightly against her body with both hands, {ROOM}",
 "clara_close":f"Close-up portrait of {CLARA}, nervous eyes looking sideways, mouth closed, firelight on one side of her face, dark background",
 "pot_close":f"Close-up of two hands of a woman in burgundy knitted sleeves tightly holding {POT} on her lap, the lid is closed, firelight from the right, dark background",
 "nora_think":f"Side view of {NORA}, standing alone at a large dark window with heavy snow falling outside, her faint reflection in the glass, blue moonlight on her face, amber room light behind her",
 "nora_talk":f"Medium close-up of {NORA}, standing in front of the fireplace {ROOM}, serious kind face, one hand raised slightly as she explains something",
 "finch_shock":f"Close-up portrait of {FINCH}, very surprised wide open eyes and raised eyebrows, firelight, dark background",
 "clara_down":f"Medium close-up of {CLARA}, looking down in shame, eyes lowered, holding {POT} on her lap, firelight, dark quiet room",
 "pot_open":"Close-up view from above into an open round white porcelain teapot with one blue stripe, its lid lying beside it on a dark wooden table, a shiny round gold pocket watch with a chain lies inside the dry empty teapot, warm firelight",
 "clara_tears":f"Close-up portrait of {CLARA}, sad wet eyes, one tear on her cheek, speaking softly, warm firelight, dark background",
 "owen_watch":f"Medium shot of {OWEN}, standing by the fireplace and looking down at a round gold pocket watch lying in his open palm, his face softening, {ROOM}",
 "ext_morning":"A small old three-storey wooden mountain hotel on a steep snowy slope on a bright clear winter morning, golden sunrise light on fresh snow, a cleared road winding down the mountain, dark pine trees, pale blue sky, wide shot",
 "nora_leave":f"Bright daylight scene. Medium shot of {NORA}, standing on the snowy porch of a wooden mountain hotel on a bright sunny winter morning, small warm smile, a brown leather bag over her shoulder, golden sunlight, snowy mountains behind",
 "nora_ask":f"Medium close-up of {NORA}, standing {ROOM}, gentle curious face, lips slightly parted, looking slightly to the right of the camera at someone who is sitting, both eyes clearly visible, hands together",
 "owen_porch":f"Bright daylight scene. Medium close-up of {OWEN}, standing on the snowy porch of a wooden mountain hotel on a bright sunny winter morning, curious friendly face, both eyes clearly visible, looking slightly to the left of the camera, snowy mountains behind",
}
def style(k):
    """每張圖前面接哪一段畫風"""
    if k.startswith("ext_"): return STYLE_ENV
    if k in ("box_empty","finch_cup","pot_close","pot_open"): return STYLE_OBJ
    if k in ("nora_leave","owen_porch"): return STYLE.replace("warm amber lamplight, deep blue winter night","golden morning sunlight, clear blue sky")
    return STYLE
THEME="travel"; LEVEL="B1"; FOCUS="is → was"; SLOW=.9          # FOCUS：這一集的文法線索，整個系列不能重複
# 說話者：N 旁白、V Nora（固定聲音）、其他是這一集的配角（voice＝用文字描述，種子固定）
VOICES={"N":{"ref":"documentary_male"},"V":{"ref":"nora"},
 "O":{"voice":"Heavy middle-aged man, warm rough deep voice, worried, speaks slowly and clearly","seed":12},
 "F":{"voice":"Elderly British gentleman, light cheerful thin voice, polite, speaks slowly and clearly","seed":13},
 "C":{"voice":"Young woman in her twenties, soft nervous gentle voice, speaks slowly and clearly","seed":14}}
FACES={"V":"nora","O":"owen","F":"finch","C":"clara"}      # 圖名開頭 → 誰的臉（會對嘴、眨眼）
NOFACE=("finch_cup",)                                       # 圖名像某個人、但畫面沒有臉
# 會燒的火：fire/<圖名>.mp4（AI 影片）貼回壁爐。box 切的範圍 (x,y,邊長)、at 火的 (中心x,y,半寬,半高)、keep 擋在火前面不能動的東西
FIRE={"finch":{"box":(0,420,576),"at":(125,690,185,200),"keep":[(300,895,150,122)]},"finch_cup":{"box":(0,0,640),"at":(405,330,190,260)},
 "clara_tears":{"box":(0,540,548),"at":(375,891,190,230)},"clara_down":{"box":(0,560,528),"at":(255,846,150,190)},"nora_window":{"box":(1210,560,384),"at":(1401,755,110,85)},
 "clara":{"box":(190,500,384),"at":(366,711,100,110)},"owen_watch":{"box":(0,700,388),"at":(75,942,130,130),"keep":[(20,1050,60,50)]},
 "nora_ask":{"box":(1120,590,400),"at":(1302,772,64,78)},
 "lounge":{"box":(616,430,448),"at":(840,687,120,135),"keep":[(868,815,85,65)]},"pot_close":{"box":(1300,160,540),"at":(1470,372,150,210),"keep":[(1340,640,130,230)]}}
DUO={"whisper":{"V":(470,180,420),"O":(860,80,420)}}            # 兩人同框：每張臉切一塊 (x,y,邊長)，各自對嘴
PITCH={'Someone in this house is a thief':1.7,'Nobody can come in, and nobody can leave':1.9,'This is Owen':-1.9,'The first guest is Mr':2.0,'What were you doing':-1.6}
PACE={'I was working in my room':.92,'Now say it with me. The watch':.93,'There is a pot of tea':.92}      # 唸太快的句子再放慢（乘在 SLOW 上）                  # 音高偏掉的句子微調幾個半音（先多錄幾版，還是偏才用）
MUSIC=[("music/mystery.wav",None,"ext_morning"),("music/warm.wav","ext_morning",None)]   # (檔, 從哪個畫面, 到哪個畫面)
# 特殊畫面：over＝底圖，kind＝title／quiz／recap／say／replay，或不寫（同一張圖再用一次）
SCREENS={"TITLE":{"over":"ext_night","kind":"title","main":"One Small Word","sub":"A slow English mystery"},
 "QUIZ":{"over":"lounge","kind":"quiz","sides":[("“It *is* beautiful.”","Mr. Finch"),("“It *was* beautiful.”","Clara")],"seconds":5},
 "RECAP_IS":{"over":"owen_watch","kind":"recap","line":"It *is* beautiful.","note":"True now, or I think so."},
 "RECAP_WAS":{"over":"pot_open","kind":"recap","line":"It *was* beautiful.","note":"That time is finished."},
 "SAY1":{"over":"box_empty","kind":"say"},"SAY2":{"over":"pot_close","kind":"say"},"nora_leave2":{"over":"nora_leave"}}
CAM={"whisper":(1.72,1.84,-.12,-.44,-.12,-.42),"RECAP_IS":(1.9,2.1,0,.45,0,.45)}                      # (起始倍率,結束倍率,起x,起y,終x,終y)，不寫就自動慢推拉
# 環境動態，座標＝原圖 1920×1088，看過圖再填。flame (中心x,y,半寬,半高)、glow (x,y,半徑,強度)、steam (x,y,大小)、window 窗戶範圍、body 沒有特寫臉的遠景人物
FX={"ext_night":{"snow":True},"nora_window":{"flame":[(1394,745,65,80)],"window":(50,0,480,930)},"nora_think":{"window":(70,0,560,1000)},
 "finch":{"flame":[(149,764,140,200)]},"finch_cup":{"flame":[(379,381,210,300)],"steam":[(1056,435,1.1)]},"clara":{"flame":[(366,702,90,105)]},
 "pot_close":{"glow":[(1517,408,288,.10)]},"clara_down":{"flame":[(255,850,130,190)]},"clara_tears":{"flame":[(362,870,170,230)]},"owen_watch":{"flame":[(70,966,100,130)]},
 "lounge":{"flame":[(846,663,110,140)],"body":[(360,420,120,390,660,150),(1440,350,150,1480,600,170)]}}
# 每一句：(畫面, 說話者, 英文, 繁中, 句後停頓秒, 小卡 dict／要變色的字／None)。英文寫 "=台詞" ＝原速重播那一句、沒有字幕
L=[
 ('ext_night','N','Someone in this house is a thief.','這間屋子裡，有一個小偷。',0.7,None),
 ('ext_night','N','And one small word will catch them.','而一個小小的字，會讓那個人露出馬腳。',0.7,None),
 ('ext_night','N','Listen carefully. Can you hear it?','仔細聽。你聽得出來嗎？',0.9,None),
 ('TITLE',None,'','',3.2,None),
 ('ext_night','N','It is a cold winter night. A small hotel stands on a mountain.','寒冷的冬夜，山上有一間小旅館。',0.8,None),
 ('ext_night','N','The snow is deep. The road is closed.','雪很深，路封了。',0.6,'closed'),
 ('ext_night','N','Nobody can come in, and nobody can leave.','沒有人進得來，也沒有人出得去。',1,None),
 ('nora_window','N','This is Nora. For thirty years, she carried letters. Now she is retired.','這是諾拉。她送了三十年的信，現在退休了。',0.8,{'k': 'word', 'head': 'retired', 'note': 'Stopped working, usually because of age.', 'hi': 'retired'}),
 ('nora_window','N','Nora is a quiet woman. But she listens to every word.','諾拉話不多，但每一個字她都聽進去。',1,None),
 ('owen_desk','N','This is Owen. The hotel is his. Tonight, his hands are shaking.','這是歐文，旅館是他的。今晚，他的手在發抖。',0.8,None),
 ('owen_close','O','Nora, please help me. My gold watch has been stolen.','諾拉，拜託幫幫我。我的金錶被偷了。',0.8,{'k': 'grammar', 'head': 'has been *stolen*', 'note': 'We don’t say who did it.', 'ex': 'My watch *has* *been* *stolen*.', 'hi': 'has been stolen', 'gse': 52}),
 ('box_empty','O',"It was in this box at half past seven. Now the box is empty.",'七點半的時候它還在這個盒子裡，現在盒子空了。',0.9,'empty'),
 ('whisper','V','Who knows about this?','這件事有誰知道？',0.5,None),
 ('whisper','O','Only you and me. I told nobody.','只有你和我，我沒有告訴任何人。',0.6,None),
 ('whisper','V',"You, me, and the thief. Let's keep this to ourselves.",'你、我，還有小偷。這件事我們先別說出去。',0.9,{'k': 'phrase', 'head': '*keep* this *to* *ourselves*', 'note': 'We don’t tell other people.', 'hi': 'keep to ourselves', 'left': True}),
 ('lounge','N','There are two guests in the warm room. They are sitting by the fire.','溫暖的大廳裡有兩位客人，坐在爐火旁。',0.6,None),
 ('lounge','N','There is a pot of tea on the table.','桌上有一壺茶。',1,{'k': 'sound', 'head': 'a *pot* *of* *tea*', 'note': 'Say it like one long word: pot-of-tea.', 'hi': 'pot of tea', 'left': True}),
 ('finch','N','The first guest is Mr. Finch. He is a teacher, and he loves old things.','第一位是芬奇先生。他是老師，喜歡老東西。',0.7,None),
 ('nora_ask','V',"Good evening, Mr. Finch. Do you know Owen's gold watch?",'晚安，芬奇先生。你知道歐文的金錶嗎？',0.5,None),
 ('finch','F','Of course! It is beautiful. I look at it every morning.','當然！它很漂亮，我每天早上都會看看它。',0.7,None),
 ('nora_ask','V',"What were you doing at eight o'clock?",'八點的時候你在做什麼？',0.5,None),
 ('finch_cup','F','I was reading, here in this chair. This is a fresh pot of tea. Look, it is still hot.','我就坐在這張椅子上看書。這是剛泡的一壺茶，你看，還是熱的。',0.8,{'k': 'tense', 'head': 'was *reading*', 'note': 'In the middle of it at that time.', 'ex': 'At eight, I *was* *reading*.', 'hi': 'was reading', 'gse': 40}),
 ('clara','N','The second guest is Clara. She makes clothes in the city.','第二位是克拉拉，她在城裡做衣服。',0.6,None),
 ('clara','N','She is holding her teapot with both hands.','她用兩隻手抱著茶壺。',0.8,None),
 ('nora_ask','V',"Good evening, Clara. Do you know Owen's gold watch?",'晚安，克拉拉。你知道歐文的金錶嗎？',0.5,None),
 ('clara_close','C','Yes. It was beautiful.','知道。它那時很漂亮。',0.9,None),
 ('nora_ask','V',"What were you doing at eight o'clock?",'八點的時候你在做什麼？',0.5,None),
 ('clara_close','C','I was working in my room. Then I came here and made some tea.','我在房間裡工作。後來我下來泡了茶。',0.8,None),
 ('pot_close','N','Nora looks at the teapot. She says nothing.','諾拉看著那個茶壺，什麼也沒說。',1.2,None),
 ('nora_think','N','Nora stands by the window. She thinks about the two answers.','諾拉站在窗邊，想著這兩個回答。',.8,None),
 ('QUIZ','N','Now it is your turn. Who is the thief?','現在換你了。誰是小偷？',0.6,None),
 ('QUIZ','N','Mr. Finch said, it is beautiful. Clara said, it was beautiful.','芬奇先生說：它「is」漂亮。克拉拉說：它「was」漂亮。',5.6,None),
 ('nora_talk','V','Clara, may I have some of your tea?','克拉拉，可以分我一點茶嗎？',0.5,{'k': 'phrase', 'head': 'May I have…?', 'note': 'A polite way to ask for something.', 'ex': '*May* *I* *have* some tea?', 'hi': 'may i have', 'left': True, 'gse': 41}),
 ('clara_close','C','No! I mean, it is still very hot.','不行！我是說……茶還很燙。',0.9,None),
 ('nora_talk','V','I asked about the watch. Mr. Finch said, it is beautiful. You said, it was beautiful.','我問起那只錶。芬奇先生說「is」，你說「was」。',0.8,None),
 ('nora_talk','V','We use was to talk about the past. Often, the thing is finished, or gone.','was 用來說過去的事。很多時候，那件事結束了，或東西已經不在了。',0.8,{'k': 'tense', 'head': 'is → *was*', 'note': 'The past. Often finished, or gone.', 'line': [('was', 0.2, True), ('now', 0.62, False)], 'hi': 'was', 'left': True, 'focus': True, 'gse': 32}),
 ('nora_talk','V','But nobody told you that the watch was gone.','可是，沒有人告訴過你，錶不見了。',1,None),
 ('finch_shock','F','The watch is gone?','錶不見了？',0.9,None),
 ('nora_talk','V','One word is not enough. But there is no steam coming from your tea.','光憑一個字還不夠。可是，你的茶沒有冒熱氣。',0.7,{'k': 'word', 'head': 'steam', 'note': 'White mist above hot water.', 'hi': 'steam', 'left': True}),
 ('nora_talk','V','And you never put that teapot down. You must be hiding something.','而且你一直沒有放下那個茶壺。你一定藏著什麼。',1,{'k': 'grammar', 'head': '*must* be hiding', 'note': 'I am almost sure it is true.', 'ex': 'She *must* *be* *sleeping*.', 'hi': 'must be hiding', 'left': True, 'gse': 49}),
 ('clara_down','N','The room is very quiet. Slowly, Clara opens the teapot.','房間裡很安靜。克拉拉慢慢打開茶壺。',0.8,None),
 ('pot_open','N','There is no tea inside. There is a gold watch.','裡面沒有茶，只有一只金錶。',1.3,None),
 ('clara_tears','C','I am sorry. My grandfather made this watch. He had to sell it when he was poor.','對不起。這只錶是我爺爺做的。他窮的時候，不得不把它賣掉。',0.7,{'k': 'grammar', 'head': '*had* *to* sell', 'note': 'He had no choice then.', 'ex': 'I *had* *to* go home.', 'hi': 'had to sell', 'left': True, 'gse': 46}),
 ('clara_tears','C','He talked about it every day. I wanted to hold it, just once.','他每天都會說起它。我只是想拿在手裡，一次就好。',1,None),
 ('owen_watch','N','Owen is angry. Then he looks at the watch for a long time.','歐文很生氣。然後他看著那只錶，看了很久。',0.8,None),
 ('owen_watch','O',"You should have asked, Clara. You shouldn't have taken it.",'克拉拉，你當時應該先問我的，不該把它拿走。',0.7,{'k': 'fix', 'head': 'should *have* asked', 'note': 'Not “should of”. She didn’t ask.', 'hi': 'should have asked', 'gse': 58}),
 ('owen_watch','O','But come back every winter. Then you can hold it again.','但是，每年冬天都回來吧，到時候，你可以再把它拿在手裡。',1.2,None),
 ('ext_morning','N','In the morning, the snow stops. The road is open.','早上，雪停了，路通了。',0.9,None),
 ('owen_porch','O','Nora, how did you know?','諾拉，你是怎麼知道的？',0.5,None),
 ('nora_leave','V','People can hide a watch in a teapot. But it is hard to hide the truth in words.','人可以把錶藏在茶壺裡，但很難把真相藏在話裡。',1.5,{'k': 'grammar', 'head': 'hard *to* *hide*', 'note': 'It is + hard / easy + *to* + verb.', 'ex': 'It is easy *to* *say*.', 'hi': 'hard to hide', 'gse': 46}),
 ('RECAP_IS','N',"Let's look at that small word again. It is beautiful. The watch is here now.",'再看一次那個小小的字。It is beautiful：錶現在還在。',0.8,None),
 ('RECAP_WAS','N','It was beautiful. That time is finished, or the watch is gone.','It was beautiful：那段時間結束了，或錶不在了。',.8,None),
 ('SAY1','N','Now say it with me. The watch was in the box. Now it is gone.','跟我說一次：錶原本在盒子裡，現在不見了。',4.5,None),
 ('SAY2','N','She must be hiding something.','她一定藏著什麼。',3.2,None),
 ('nora_leave2','N','Next time, listen carefully. Every word is a clue.','下一次，仔細聽。每一個字都是線索。',2.5,{'k': 'word', 'head': 'clue', 'note': 'It helps you find the answer.', 'hi': 'clue'}),
]
