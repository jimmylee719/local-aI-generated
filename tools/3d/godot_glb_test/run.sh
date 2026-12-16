#!/bin/zsh
# Usage: zsh run.sh MODEL.glb OUT_DIR
# Puts an animated .glb into a throwaway Godot 4 project, plays it like a game character
# (walk clip on a circle, run clip, then 10 copies), and saves screenshots, report.txt and test.mp4 to OUT_DIR.
set -e
GLB=${1:?model.glb}; OUT=${2:?out dir}
GODOT=${GODOT:-/Applications/Godot.app/Contents/MacOS/Godot}
HERE=${0:A:h}
W=$(mktemp -d)/proj; mkdir -p $W/shots
cp $HERE/template/* $W/ && cp "$GLB" $W/cat.glb
"$GODOT" --headless --import --path $W >/dev/null 2>&1 || true
"$GODOT" --path $W --resolution 1280x720 --write-movie $W/test.avi --fixed-fps 30 >/dev/null 2>&1
mkdir -p "$OUT"; cp $W/shots/* "$OUT"/
ffmpeg -y -loglevel error -i $W/test.avi -c:v libx264 -pix_fmt yuv420p -crf 22 "$OUT/test.mp4"
cat "$OUT/report.txt"
