"""直式短片：同一集的圖、火、聲音，只換台詞順序。film.py short 資料夾照一般步驟跑（voices、prep、mix、sheet、all）。"""
import os
exec(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"story.py")).read())
VERTICAL=True; CARD_Y=840; HOOK_Y=562; LEAD_IN=.12
HOOK=("One small word","catches a *thief*")
CROP={"lounge":.5,"nora_ask":.5,"finch":.5,"clara_close":.5,"nora_think":.5}       # 裁直式時的中心（0–1）
STACK={"finch_shock":(700,475,1400),"clara_close":(960,500,1130)}
SCREENS={"OPEN":{"over":"lounge","stack":("finch_shock","clara_close")},
 "ASK":{"over":"lounge","stack":("finch_shock","clara_close"),"quotes":[(("“It *is* beautiful.”",),556),(("“It *was* beautiful.”",),1195)],"count":3,"cy":1330},
 "END":{"over":"lounge","stack":("finch_shock","clara_close"),"big":("Who is the *thief*?","Full story on our channel"),"y":562}}
MUSIC=[("music/mystery.wav",None,None)]
CAM={}
L=[
 ('OPEN','N','A gold watch has been stolen. One of these two people is the thief.','一只金錶被偷了。這兩個人之中，有一個是小偷。',0.35,None),
 ('nora_ask','V',"Good evening, Mr. Finch. Do you know Owen's gold watch?",'晚安，芬奇先生。你知道歐文的金錶嗎？',0.25,None),
 ('finch','F','Of course! It is beautiful. I look at it every morning.','當然！它很漂亮，我每天早上都會看看它。',0.4,'is'),
 ('nora_ask','V',"Good evening, Clara. Do you know Owen's gold watch?",'晚安，克拉拉。你知道歐文的金錶嗎？',0.25,None),
 ('clara_close','C','Yes. It was beautiful.','知道。它那時很漂亮。',0.6,'was'),
 ('ASK','N','One small word is different. Did you hear it?','有一個小小的字不一樣。你聽出來了嗎？',3.1,None),
 ('nora_think','N','He said is. She said was. We use was to talk about the past.','他說 is，她說 was。was 用來說過去的事。',0.6,{'k':'tense','head':'is → *was*','note':'The past. Often finished, or gone.','line':[('was',.2,True),('now',.62,False)],'hi':'was','gse':32}),
 ('END','N','But one word is not enough. Who is the thief? Watch the full story.','但是，光憑一個字還不夠。誰是小偷？看完整的故事。',1.2,None),
]
