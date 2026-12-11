# 字幕：自動聽打、雙語、硬字幕與軟字幕

## 選哪個工具

| 需求 | 用什麼 |
|---|---|
| 影片口白 → 自動字幕（中文、英文、日文…） | `tools/subtitles/auto_subs.sh in.mp4 out.mp4 zh`（一行完成：聽打＋燒字幕） |
| 已有 srt，16:9 影片要中英雙語（英上中下） | `tools/subtitles/burn_subs.py in.mp4 out.mp4 --en en.srt --zh zh.srt` |
| 不想重新編碼、要讓觀眾自己開關字幕 | `burn_subs.py ... --soft`（mov_text 字幕軌，英文＋繁中兩軌） |
| 上傳 YouTube | 最好的做法是**影片不燒字**，另外上傳 `.srt`（YouTube 可多語、可搜尋）；要燒字的版本另存 |
| 直式 Shorts／Reels／TikTok、逐字跳出（karaoke）、字幕動畫、避開平台介面 | 若有安裝 ffmpeg-skill（MIT，另外的全域 skill）：`caption.py in.mp4 --srt subs.srt [--animate pop --karaoke]`，它會檢查安全區、自動縮字；實測繁中正常 |
| 旁白簡報影片（Kokoro 配音） | `narrated-video/render.py` 本身就會輸出有字幕、無字幕兩版和 en／zh／bi 三種 srt |

## 自動聽打（whisper.cpp，Whisper large-v3-turbo）

```bash
PY=~/ai-studio/sfx-env/bin/python
$PY -I ~/ai-studio/tools/ears/listen.py transcribe 影片.mp4 --lang zh --subs --out 輸出前綴
```
- `--subs`：用逐字時間戳重新切句。中文每段最多約 18 字、英文約 42 字元，遇到標點優先切；標點不會掉到下一句開頭、太短的尾巴併回上一句；中文句尾的「，。」拿掉、改成全形標點。
- 中文預設輸出**繁體（台灣用詞）**：先給 Whisper 繁體提示句，再用 OpenCC `s2twp` 補一次。要保留原樣用 `--no-trad`。
- 一定要指定 `--lang`（auto 偶爾把中英夾雜判成別的語言）。速度：36 秒語音不到 2 秒。
- **專有名詞、人名一定要人工看過**。Whisper 會把沒聽過的詞猜成相近的常見詞；做好 srt 後先請 Claude 依腳本或使用者提供的名詞表修正，再燒進影片。

## 雙語字幕的做法

1. 聽打得到原語言 srt（例如英文）。
2. Claude 逐段翻譯成另一種語言，**時間軸與段數完全不動**，存成 `xx_zh.srt`。翻譯要口語、短，一段不超過約 18 個中文字；太長就拆成兩段並平分時間。
3. `burn_subs.py in.mp4 out.mp4 --en xx_en.srt --zh xx_zh.srt`。兩個 srt 時間不同也可以，程式會自動對齊。

## burn_subs.py 細節

- 預設 `--engine auto`：ffmpeg 有 libass（`ffmpeg -filters | grep " ass "`；2026-12 Homebrew 的 ffmpeg 9.1 有，舊版可能沒有）就產生 `.ass` 一次燒好；沒有才退回逐格 PIL 畫字。兩種外觀相同：英文白色 Avenir Next Demi Bold、繁中淡黃 PingFang TC、半透明黑底（libass 版每行各自一個底框，PIL 版是一整個圓角框）。
- 中文換行由程式依實際字寬計算，不需要空格。
- `--keep-ass` 留下 .ass，可以再用 Aegisub 手動微調位置、顏色。
- `--en-size 34 --zh-size 38 --bottom 28` 以 1080p 為準，依影片高度自動縮放。
- 不會覆蓋原檔：輸出和輸入同名會直接拒絕。
- 驗收：抽 3 格（字幕開始、中間、換句時）看字有沒有超出畫面、中英是否對應同一句。

## 常見問題

- **字變成方塊或簡體字形**：字型找不到。確認 macOS 有 PingFang（系統內建），或改用 `--engine pil`。
- **字幕比聲音早／晚**：多半是原影片開頭有剪接或可變幀率。用 `listen.py transcribe` 重新聽打這支成品影片，不要沿用剪接前的 srt。
- **Shorts 字幕被按讚按鈕擋住**：16:9 的 burn_subs 版面不適合直式；改用 ffmpeg-skill 的 `caption.py`（有平台安全區）。
