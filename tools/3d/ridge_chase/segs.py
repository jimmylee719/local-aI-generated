"""整支真實版的分段（影片格號）。接點藏在掃描轉場後面；看得到的只有 A→B 俯衝、E→F 落地"""
SEG = dict(A=list(range(0, 49)) + list(range(189, 201)), B=list(range(189, 238)), C=list(range(266, 307)), D=list(range(314, 387)), E=list(range(464, 545)), F=list(range(530, 607)))
REF = dict(A=48, B=211, C=283, D=350, E=487, F=540)          # 參考圖對應的格
XF = [("A", "B", 193, 197), ("E", "F", 533, 541)]             # 交叉淡化
for k, v in SEG.items(): assert len(v) % 4 == 1, (k, len(v))
