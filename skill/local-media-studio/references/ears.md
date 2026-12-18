# 耳朵：讓 Claude「聽」音訊

Claude 本身聽不到聲音。`tools/ears/listen.py` 把聲音轉成數字與文字，讓 Claude 能做客觀檢查；
主觀的「好不好聽」仍然要請使用者聽。

```bash
PY=~/ai-studio/sfx-env/bin/python   # 這個環境內建 librosa
$PY -I ~/ai-studio/tools/ears/listen.py analyze 歌.mp3 [...] [--json out.json]
$PY -I ~/ai-studio/tools/ears/listen.py transcribe 影片或音檔 [--lang auto|zh|en|ja] [--out 前綴] [--subs] [--no-trad]
$PY -I ~/ai-studio/tools/ears/listen.py compare A.mp3 B.mp3
```

## analyze（librosa，約 10 秒／首 3 分鐘的歌）

| 欄位 | 怎麼解讀 |
|---|---|
| 速度 BPM | 常抓成一半或兩倍（實測 132 BPM 的歌抓成 66）；跟工作檔設定的 bpm 比，相差 2 倍也算對 |
| 調性＋信心 | Krumhansl 輪廓比對；信心 < 0.6 時大小調可能判錯。實測 3 首中 2 首與設定相同 |
| 響度 LUFS、LRA、真峰值 | 串流平台目標約 -14 LUFS；**LRA < 2 代表整首幾乎沒有起伏**（可能單調）；真峰值 > -1 dBFS 有破音風險 |
| 亮度 Hz | 頻譜重心：lo-fi 悶悶的約 1000–1800；明亮吉他、合成器 2000 以上 |
| 每秒起音 | 音符／鼓點密度：慢歌 < 2，舞曲 3–5 |
| 和聲／打擊比 | > 1.5 旋律與和聲為主；< 1 鼓組主導 |
| 立體聲寬度 | 0 單聲道；0.2–0.4 一般；> 0.5 很寬 |
| 結尾無聲秒數 | ACE-Step 常在最後 5–7 秒淡出到無聲，串接時可以裁掉 |
| 段落 | 依和聲與音色變化切段，█ 長短是相對音量：看得出前奏、主歌、間奏（變小聲）、副歌、結尾 |

用法：生成多版音樂後跑一次，配合工作檔的設定，回報「哪一版最有起伏、哪一版太平」、「速度／調性有沒有照設定」，再請使用者聽。

## transcribe（whisper.cpp + Whisper large-v3-turbo Q8_0，36 秒語音不到 2 秒）

- 輸出 `.srt`（有時間軸的字幕）、`.txt`、`.json`。純音樂會輸出 `*music*`。
- **檢查 AI 配音發音**：Kokoro 配音後轉回文字，跟腳本比對；被聽錯的字就是發音有問題的地方。
  實測醫學簡報配音：Xience → 「Zion's」、Supraflex → 「Superflex」、sirolimus → 「serolimus」。修正方式見 `narrated-video.md`（改 `tts` 念法再重聽一次）。
- **自動字幕**：`--subs` 會用逐字時間戳切成字幕用短句（中文約 18 字、英文約 42 字元，標點優先切）。中文 `--lang zh` 預設輸出繁體台灣用詞（繁體提示句＋OpenCC s2twp），全形標點。一行完成聽打＋燒字幕：`tools/subtitles/auto_subs.sh`，見 `subtitles.md`。
- 歌詞辨識：有人聲的歌可以聽出大概的歌詞，但伴奏大聲時準確度會下降。

## compare（粗略）

輸出兩段音樂的速度、調性、和聲輪廓與音色（MFCC 平均）的餘弦相似度。**這是很粗的指標**：
實測兩首完全不同的歌，音色相似度也有 0.84–0.99，只適合「同一首的不同版本」之間比較，不能拿來判斷是否抄襲。

## 還沒有的

- 用文字描述聲音、比對兩版、判斷真實感：已由 earshot 聆聽功能補上（`describe`、`ab`、`realness`、`critique`，見 SKILL.md §7b、`companion-skills.md`）。
- 「聽懂音樂」的完整音訊語言模型（細到曲風、樂器編制、情緒）：候選 Qwen2-Audio／Qwen2.5-Omni（標示 Apache-2.0，下載前要再查核），7B 在 16GB 上需要實測速度與準確度。見 `model-watch.md`。
