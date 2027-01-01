"""一張臉＋配音 → 會說話的影片（程式移位，不用模型、不用排隊）。
用法：~/ai-studio/comfyui/.venv/bin/python talk.py 工作.json
{"fps":30,"jobs":[{"image":"圖.png","out":"片.mp4","lines":[{"wav":"a.wav","text":"英文台詞","start":0.5}],"seconds":6,"seed":1}]}
seconds 不寫＝最後一句講完再留 0.8 秒。第一次會自動產生 <圖>.face.json；用 fit.py --check 看有沒有抓準。目前只支援英文台詞（發音表是英文的）。"""
import json,os,subprocess,sys,tempfile,time,wave,numpy as np
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H)
import rig
def phones(items):
    with tempfile.TemporaryDirectory() as d:
        json.dump(items,open(d+"/i.json","w")); subprocess.run([os.path.expanduser("~/ai-studio/sfx-env/bin/python"),H+"/phones.py",d+"/i.json",d+"/o.json"],check=True,stdout=subprocess.DEVNULL); return json.load(open(d+"/o.json"))
if __name__=="__main__":
    J=json.load(open(sys.argv[1])); fps=J.get("fps",30); U=os.path.expanduser; P=phones([dict(id=f"{i}_{k}",wav=U(l["wav"]),en=l["text"]) for i,j in enumerate(J["jobs"]) for k,l in enumerate(j["lines"])])
    for i,j in enumerate(J["jobs"]):
        L=[(l["start"],P[f"{i}_{k}"],1.) for k,l in enumerate(j["lines"])]; sec=j.get("seconds") or max(a+p["dur"] for a,p,_ in L)+.8; k=rig.Talker(U(j["image"]),L,seed=j.get("seed",i),end=sec+5); h,w=k.face.a.shape[:2]; w2,h2=w//2*2,h//2*2; t0=time.time(); out=U(j["out"])
        if os.path.exists(out): raise SystemExit("已經有同名檔，請換名字："+j["out"])
        A=np.zeros(round(sec*48000)+1,np.float32)        # 聲音自己疊好；輸出一定要雙聲道：單聲道 192k 會讓 ffmpeg 的 AAC 編碼器卡死
        for l in j["lines"]: y=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",U(l["wav"]),"-f","f32le","-ac","1","-ar","48000","-"],capture_output=True,check=True).stdout,np.float32); q=int(l["start"]*48000); y=y[:len(A)-q]; A[q:q+len(y)]+=y
        tw=tempfile.NamedTemporaryFile(suffix=".wav"); w_=wave.open(tw.name,"wb"); w_.setparams((1,2,48000,0,"NONE","")); w_.writeframes((np.clip(A,-1,1)*32767).astype(np.int16).tobytes()); w_.close()
        p=subprocess.Popen(["ffmpeg","-v","error","-n","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w2}x{h2}","-r",str(fps),"-i","-","-i",tw.name,"-c:v","libx264","-crf","17","-pix_fmt","yuv420p","-c:a","aac","-ac","2","-b:a","192k","-shortest",out],stdin=subprocess.PIPE)
        for f in range(round(sec*fps)): p.stdin.write(k.frame(f/fps)[:h2,:w2].astype(np.uint8).tobytes())
        p.stdin.close(); p.wait(); print(f"{j['out']}  {sec:.1f} 秒，算 {time.time()-t0:.0f} 秒")
