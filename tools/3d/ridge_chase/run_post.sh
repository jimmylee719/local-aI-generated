#!/bin/zsh
# 用法：run_post.sh 來源EXR資料夾 輸出資料夾 格數 [份數]
PY=$(ls -d /Applications/Blender.app/Contents/Resources/*/python/bin/python3.* | grep -E 'python3\.[0-9]+$' | head -1); cd ${0:a:h}; N=${4:-4}
for i in $(seq 0 $((N-1))); do OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 $PY post.py $1 $2 $3 $i $N & done; wait
