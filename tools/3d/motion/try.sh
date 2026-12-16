#!/bin/zsh
# 用法：motion/try.sh 來源.blend 名稱 操作...   → motion/v/名稱.blend、motion/v/名稱_masks、motion/v/名稱_score.{json,png}
cd ~/ai-studio/projects/blender-lab/cat/realcat; mkdir -p motion/v
SRC=$1; N=$2; shift 2
B=/Applications/Blender.app/Contents/MacOS/Blender
$B -b --factory-startup --disable-autoexec -noaudio $SRC -P motion/walk_edit.py -- Walk $PWD/motion/v/$N.blend "$@" 2>&1 | grep -aE "^EDITED|Traceback|Error" 
ELEV=8 $B -b --factory-startup --disable-autoexec -noaudio motion/v/$N.blend -P motion/render_masks.py -- Walk 16 $PWD/motion/v/${N}_masks 1 28 2>&1 | grep -aE "Traceback|Error"
~/ai-studio/comfyui/.venv/bin/python -I motion/motion_score.py $PWD/motion_ref/walk_yt_qHexBb35ens $PWD/motion/v/${N}_masks $PWD/motion/v/${N}_score | sed "s/^SCORE/$N/"
