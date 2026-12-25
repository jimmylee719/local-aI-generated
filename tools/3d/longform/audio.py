import sys,os; sys.path.insert(0,os.path.expanduser("~/AI_Project/shorts-pilot/src")); sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from shorts_pilot.pipeline import studio
from script import R
H=os.getcwd(); log=lambda *a: print(*a,flush=True)
with studio.studio_session(log,need_comfy=False):
    studio.voice([(r[0],r[4]) for r in R],H,H,log,speaker="Ryan",instruct="Cinematic documentary narrator, warm and confident American English, a sense of wonder, natural pace",language="English")
with studio.studio_session(log):
    from shorts_pilot.paths import *
    jobs={"root":"_lap","jobs":[{"folder":"music","name":"bgm","tags":"cinematic electronic, hybrid orchestral, pulsing synth arpeggio, warm string ostinato, deep steady bass pulse, wide ambient pads, sense of wonder and motion, steady even groove, consistent volume, smooth mix, no breakdown, instrumental","lyrics":"[Instrumental]","seconds":235,"keep":220,"bpm":110,"key":"D minor","language":"en","seed":11,"takes":1,"max_takes":3}]}
    studio._run(os.path.join(studio.STUDIO,"comfyui/.venv/bin/python"),"gen-music-best.py",jobs,H,log,"配樂")   # 配樂一定在 ~/Desktop/AI素材/<root>/music/，不可以指定輸出資料夾（ComfyUI 不吃，會誤判檔案壞了）
print("AUDIO DONE")
