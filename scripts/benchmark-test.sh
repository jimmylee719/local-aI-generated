#!/bin/zsh
# 送出測試（預設 1024×1024 圖；影片用 test_video_api_prompt.json），記錄生成時間、系統記憶體與 swap 尖峰
# 超過 30 分鐘會自動中止
# 用法：benchmark-test.sh [API prompt JSON]   （ComfyUI 需已在執行）
URL="http://127.0.0.1:8188"
PROMPT_FILE="${1:-${AI_STUDIO:-$HOME/ai-studio}/scripts/test_api_prompt.json}"
PAGE=$(sysctl -n hw.pagesize)

mem_used_gb() {  # 已使用記憶體 = active + wired + compressed（與活動監視器「已使用記憶體」近似）
  vm_stat | awk -v p=$PAGE '/Pages active/{a=$3}/Pages wired/{w=$4}/occupied by compressor/{c=$5}END{printf "%.2f",(a+w+c)*p/1073741824}'
}
swap_used_gb() { sysctl -n vm.swapusage | awk '{gsub("M","",$6); printf "%.2f",$6/1024}'; }

echo "開始前：已用記憶體 $(mem_used_gb) GB，swap $(swap_used_gb) GB"
START=$(date +%s)
ID=$(curl -s -X POST "$URL/prompt" -H 'Content-Type: application/json' --data-binary @"$PROMPT_FILE" | /usr/bin/python3 -I -c "import json,sys;print(json.load(sys.stdin)['prompt_id'])") || { echo "送出失敗"; exit 1; }

PEAK=0; PEAKSWAP=0
while true; do
  m=$(mem_used_gb); s=$(swap_used_gb)
  (( m > PEAK )) && PEAK=$m
  (( s > PEAKSWAP )) && PEAKSWAP=$s
  STATUS=$(curl -s "$URL/history/$ID" | /usr/bin/python3 -I -c "import json,sys;d=json.load(sys.stdin);print(d[next(iter(d))]['status']['status_str'] if d else 'running')" 2>/dev/null)
  [[ "$STATUS" != "running" ]] && break
  (( $(date +%s) - START > 1800 )) && { STATUS="timeout(30min)，已中止"; curl -s -X POST "$URL/interrupt" >/dev/null; break; }
  sleep 1
done
END=$(date +%s)
echo "狀態：$STATUS"
echo "總時間：$((END-START)) 秒（含載入模型）"
echo "尖峰已用記憶體：$PEAK GB / 16 GB，尖峰 swap：$PEAKSWAP GB"
curl -s "$URL/history/$ID" | /usr/bin/python3 -I -c "
import json,sys;d=json.load(sys.stdin);h=d[next(iter(d))]
for o in h['outputs'].values():
  for im in o.get('images',[]): print('輸出檔案：',im['subfolder']+'/'+im['filename'])
for m in h['status'].get('messages',[]):
  if m[0]=='execution_error': print('錯誤：',m[1].get('exception_message'))"
