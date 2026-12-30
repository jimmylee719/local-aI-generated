# 模型觀察清單

**上次調查：2026-11-30；複查：2026-12-14**（Hugging Face 各類別熱門模型，結論：目前組合仍是 16GB 的最佳解）（條件：Apple M6 Mac mini、16GB 統一記憶體、只用 Apache-2.0／MIT／BSD（2026-12-18 起含 BSD，下次調查要一併查 BSD 授權的模型）、全部本機）。
超過 60 天、使用者要求更好品質、或換了硬體時，照 SKILL.md §9 重新檢查並更新本檔。

## 目前採用

| 類別 | 模型 | 授權 | 為什麼選它 |
|---|---|---|---|
| 圖片 | Z-Image-Turbo 6B（GGUF Q5_K_M）＋ Qwen3-4B Q4_K_M | Apache-2.0 | 16GB 上品質／速度最好的 Apache 模型；約 65 秒／張 |
| 圖片控制 | Z-Image-Turbo Fun ControlNet Union 2.1 lite | Apache-2.0 | 固定姿勢、背面圖 |
| 音樂 | ACE-Step 1.5 turbo | MIT | 公開評測（SongEval、AudioBox）開源第一；30 秒約 75 秒 |
| 音效 | MOSS-SoundEffect v2.0 | Apache-2.0 | 少數可商用的開源音效模型 |
| 影片 | FastWan2.2-TI2V-5B（GGUF Q6_K） | Apache-2.0 | 3 步蒸餾，比 Wan2.2 5B 快 7.7 倍、動作更完整 |
| 英文配音 | Kokoro-82M | Apache-2.0 | 小、快、自然；82M 參數 |
| 中文等 10 語配音 | Qwen3-TTS-12Hz-1.7B（CustomVoice） | Apache-2.0 | 2026-12-14 實測後採用（`tts-zh-env`）；約 1 秒做 1 秒語音；繁體先轉簡體、溫度 0.7 後錯字 0–1 處 |
| 配音首選（中英文旁白、頻道、遊戲角色） | VoxCPM2 2B（MLX 8-bit） | Apache-2.0 | 2026-12-26 使用者試聽後採用（`voxcpm-env`）：有抑揚頓挫、像真人；約 1 秒做 1 秒語音，記憶體約 6GB（一兩句一段；一次念 20 秒約 9GB）；Qwen3-TTS 留作日韓文、方言備用 |
| 日常音效＋聆聽 | earshot（工具）＋ CLAP（laion/larger_clap_general）＋ AST | MIT／Apache-2.0／BSD-3-Clause | 2026-12-14 安裝；UI 音、循環底噪約 2 秒／個；聆聽功能讓 Claude 用數字判斷聲音 |
| 耳朵（語音轉文字） | Whisper large-v3-turbo（whisper.cpp ggml Q8_0） | MIT | 多語言、Metal 加速，36 秒語音不到 2 秒 |
| 耳朵（音樂分析） | librosa | ISC | 速度、調性、段落、響度 |
| 3D 轉寫實影片 | Wan2.2-Fun-5B-Control（GGUF Q6_K）＋FastWan 加速 LoRA | Apache-2.0 | 照輪廓線影片的動作和運鏡生成；強度 0.6、6 步，每段 25 分鐘 → 7 分鐘（2026-12-31 加入） |

## 值得注意但目前沒採用

| 模型 | 授權 | 狀況 | 什麼時候可以考慮 |
|---|---|---|---|
| Qwen-Image-2512（20B） | Apache-2.0 | 中文字最強，但 Q4_K_M 13.2GB，16GB 會大量 swap | 32GB 以上的機器 |
| Qwen-Image-Edit-2511 | Apache-2.0 | 改圖（換物件、換衣服）很強，同樣太大 | 32GB 以上 |
| Z-Image（base） | Apache-2.0 | 品質略好、支援反向提示，但步數多、慢很多 | 需要反向提示、時間不急時 |
| HeartMuLa-oss-3B | Apache-2.0 | 有人聲歌曲、多語（含中文）；約 6GB；ComfyUI 節點未確認在 Registry | 想做中文流行歌時，用官方 heartlib 在獨立環境試 |
| Wan2.2 A14B（GGUF） | Apache-2.0 | 畫質更好但 16GB 極慢 | 32GB 以上 |
| mlx-video（MIT）＋ Wan2.2 MLX | MIT／Apache-2.0 | Apple 原生；但 5B 的 bf16 文字編碼器 11.4GB | 出現量化版 UMT5 MLX，或 24GB 以上 |
| Wan2.2 Lightning（4 步 LoRA） | Apache-2.0 | 目前只有 14B 版；5B 版未發布 | 5B 4 步版發布時 |
| TRELLIS.2（4B） | MIT | 圖轉 3D 品質與貼圖好很多；Mac 社群移植版需 24GB 以上（建議 32GB），節點不在官方 Registry | 換 32GB 以上的機器時 |
| TripoSG | MIT | 只輸出形狀沒有貼圖，以 NVIDIA 為主 | 只需要形狀時 |
| Qwen2-Audio／Qwen2.5-Omni（7B） | 標示 Apache-2.0（待查核） | 能用文字描述音樂；16GB 速度未知 | 想讓 Claude 描述曲風、比較版本時先小量實測 |

## 2026-12-14 複查：新出現但沒採用

| 模型 | 授權 | 為什麼沒採用 | 什麼時候可以考慮 |
|---|---|---|---|
| ACE-Step v1.5 XL turbo | MIT | 比現用 turbo 大很多（repo 約 20GB），16GB 可能要大量 swap | 嫌音樂品質不夠、或 24GB 以上機器 |
| SANA-Video 2.5、PAN2／FastPAN2、Kandinsky 6.0 FastGen | 標示 Apache-2.0／MIT | 新的大型影片模型，repo 70–150GB，16GB 跑不動 | 32GB 以上（最好 64GB） |
| MiniMax-H3 | other（非 Apache／MIT／BSD），33B | 授權不符、太大 | 不考慮 |
| Idol（圖轉 3D 高斯點雲） | 標示 Apache-2.0 | 必須搭配 DINOv3（Meta 授權）與 FLUX.2-dev VAE（非商用），整體不符 | 不考慮 |
| Direct3D-V3 | MIT | repo 約 27GB，以 NVIDIA 為主 | 32GB 以上 |

## 排除（授權不符或使用者明確不用）

FLUX.1 Dev、FLUX.2 klein（使用者決定不用）、Stable Audio Open（Stability Community License）、MusicGen（CC BY-NC）、YuE2（CC BY-NC）、LeVo 2（非商用）、LTX-2／2.3（license: other）、HunyuanVideo（Tencent 授權，有地區限制）、Qwen-Image-2.1（非商用）、Hunyuan3D（騰訊社群授權，排除歐盟／英國／南韓並有人數上限）、Stable Fast 3D（Stability 社群授權）、MiniMax-H3（license: other）、Idol（依賴 DINOv3 與 FLUX.2-dev）。

## 換硬體時

- **24GB**：可試 mlx-video、Qwen-Image-2512 Q3。
- **32GB 以上**：Qwen-Image-2512 Q4／Q5、Qwen-Image-Edit、Wan2.2 A14B GGUF、ACE-Step XL、TRELLIS.2（圖轉 3D）。
- 先用 `torch.mps.recommended_max_memory()` 看 GPU 可用上限（16GB 機器是 11.84GB），主模型與文字編碼器各自要低於它。
