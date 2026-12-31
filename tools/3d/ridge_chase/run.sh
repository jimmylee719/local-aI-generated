#!/bin/zsh
# 山脊登山車追車短片：25 秒、1080p、全程式建模（Blender）。會自動排隊，全機一次只跑一個大程式。
#   run.sh still 20,330          看幾格（影格號 0–606；掃描轉場 42–48、217–254、402–445 要整支才看得到），約 8 秒一格
#   run.sh 3d 輸出.mp4 [音軌資料夾]   整支 3D 版，約 1 小時（音軌資料夾裡放 mix.wav，波形列另外要 music.wav、sfx.wav、wind.wav）
#   run.sh refs                  寫實版第一步：七段各做一張寫實參考圖，約 15 分鐘，先看過再往下
#   run.sh real 輸出.mp4 [音軌資料夾] 寫實版：要先跑完 3d 和 refs，約 1.2 小時
set -e
H=${0:A:h}; cd $H; S=~/ai-studio; B=$S/tools/3d/blender; CP=$S/comfyui/.venv/bin/python; O=${AI_OUTPUT:-$HOME/Desktop/AI素材}; X=$H/out/exr
BP=$(ls -d /Applications/Blender.app/Contents/Resources/*/python/bin/python3.* | grep -E 'python3\.[0-9]+$' | head -1); export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
tex() { [[ -f tex/slope.png ]] && return; echo "先生七張地表貼圖（約 12 分鐘）"; for j in tex/jobs.json tex/jobs2.json; do python3 -I $S/scripts/gen-batch.py $j; done; $CP -I tex_make.py $O/3d/ridge_chase/tex tex; }
blend() { $B -b -P shot.py -- "$@" 2>&1 | grep -E "格|建好|Error|Trace" || true; }
case $1 in
  still) tex; blend exr dir=$H/out/s f=$2 w=1920 spp=16 ps=base; ./run_post.sh $H/out/s $H/out/sp $2 3; echo "看 $H/out/sp" ;;
  3d) tex; blend exr dir=$X f=0-48,189-606 w=1920 spp=16 ps=base; blend exr dir=$X f=48,217-254,402-445 w=1920 spp=12 ps=clay; blend exr dir=$X f=42-48 w=1920 spp=12 ps=wire
      python3 -I $S/tools/heavy.py ./run_post.sh $X $H/out/pf 0-606 5; $CP -I finish.py out/pf $2 $3 ;;
  refs) mkdir -p film; $BP film_src.py; python3 film_jobs.py refs; python3 -I $S/scripts/img2img.py film/refs.json ;;
  real) for G in A B C D E F G; do
        ffmpeg -y -loglevel error -i $(ls -t $O/images/ridge_chase/ref_${G}_*.png | head -1) -vf scale=1920:1088 film/ref_$G.png; for i in 0 1 2; do $BP ctlf.py $G $i 3 & done; wait
        for k in v e; do ffmpeg -y -loglevel error -framerate 24 -i film/ctl/$G$k/${k}_%04d.png -c:v libx264 -crf 8 -pix_fmt yuv420p film/$G$k.mp4; done; done
      python3 film_jobs.py clips A B C D E F G; $CP -I $S/scripts/gen-wan-control.py film/clips.json
      for G in A B C D E F G; do mkdir -p film/ai/$G; ffmpeg -y -loglevel error -i $(ls -t $O/videos/ridge_chase/${G}_*.mp4 | head -1) -vf "scale=1920:1088:flags=lanczos" film/ai/$G/a_%04d.png; for i in 0 1 2 3; do $BP postf.py $G $i 4 & done; wait; done
      for i in 0 1 2 3; do $BP cut.py $X $H/film/pf 0-606 $i 4 & done; wait; VFX="AI REALISM" $CP -I finish.py film/pf $2 $3 ;;
  *) sed -n 2,7p $0 ;;
esac
