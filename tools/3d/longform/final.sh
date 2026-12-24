# 用法：zsh final.sh <這支片的工作資料夾>（裡面要有 script.py comp.py timeline.json voice/ sfx.wav 和配樂）
cd "$1"; P=~/.local/share/video-skills/venv/bin/python
for k in 0 1 2; do $P comp.py c$k.mp4 $((k*3900)) $((k*3900+3900)) & done; wait
printf "file c0.mp4\nfile c1.mp4\nfile c2.mp4\n" > c.txt; ffmpeg -v error -y -f concat -i c.txt -c copy v.mp4
$P - <<'P'
import json,subprocess,os,glob
TL=json.load(open("timeline.json")); m=(glob.glob("**/bgm.mp3",recursive=True)+["synth.wav"])[0]; print("music",m)
a=[]; f=""
for i,s in enumerate(TL): a+=["-i",f"voice/vo/{s['id']}.wav"]; d=int((s["start"]+.55)*1000); f+=f"[{i}]aresample=48000,adelay={d}:all=1[v{i}];"
n=len(TL); T=TL[-1]["start"]+TL[-1]["dur"]
f+="".join(f"[v{i}]" for i in range(n))+f"amix=inputs={n}:normalize=0,loudnorm=I=-15:TP=-2:LRA=9,aresample=48000,pan=stereo|c0=c0|c1=c0,apad,atrim=0:{T},asplit[vo][sc];[{n}]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-24:TP=-3,aresample=48000,apad,atrim=0:{T},afade=t=out:st={T-2.5}:d=2.5[m];[m][sc]sidechaincompress=threshold=0.03:ratio=3:attack=40:release=450[md];[{n+1}]volume=-9dB[fx];[vo][md][fx]amix=inputs=3:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[o]"
subprocess.run(["ffmpeg","-v","error","-y",*a,"-i",m,"-i","sfx.wav","-filter_complex",f,"-map","[o]","mix.wav"],check=True)
subprocess.run(["ffmpeg","-v","error","-y","-i","v.mp4","-i","mix.wav","-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","256k","-shortest","-movflags","+faststart","lap_final.mp4"],check=True)
P
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,nb_frames -of compact lap_final.mp4
