# 授權紀錄

允許的授權：Apache-2.0、MIT、BSD（2-Clause／3-Clause）；BSD 於 2026-12-18 經使用者同意加入。非商用（CC BY-NC）、OpenRAIL、各家自訂授權一律不用。

查核方式：Hugging Face／GitHub／ComfyUI Registry 官方頁面的授權標示。查核日期：2026-11-18。

## 軟體

| 名稱 | 版本 | 授權 | 來源 | 查核日期 |
|---|---|---|---|---|
| ComfyUI | v0.49.0 | GPL-3.0 | https://github.com/Comfy-Org/ComfyUI | 2026-12-21 |
| ComfyUI Manager（ComfyUI 內建） | 4.2.2 | GPL-3.0 | https://github.com/Comfy-Org/ComfyUI-Manager | 2026-11-18 |
| ComfyUI-GGUF（擴充節點，官方 Registry） | 1.1.10 | Apache-2.0 | https://registry.comfy.org/nodes/ComfyUI-GGUF ／ https://github.com/city96/ComfyUI-GGUF | 2026-11-18 |

**GPL-3.0 說明：** 自己用 ComfyUI 生成的圖片、影片不受 GPL 影響，可自由使用。若日後修改 ComfyUI 程式碼並對外散布（例如分享修改過的版本），需先另行確認 GPL 的授權義務。

## 模型

| 名稱 | 檔案（版本） | 授權 | 來源 | 查核日期 |
|---|---|---|---|---|
| Z-Image-Turbo（原始模型） | — | Apache-2.0 | https://huggingface.co/Tongyi-MAI/Z-Image-Turbo | 2026-11-18 |
| Z-Image-Turbo GGUF 量化版（**日常使用**） | z-image-turbo-Q5_K_M.gguf | Apache-2.0 | https://huggingface.co/unsloth/Z-Image-Turbo-GGUF | 2026-11-18 |
| Z-Image-Turbo GGUF 量化版（測試用，16GB 太慢，2026-11-18 已刪除） | z-image-turbo-Q8_0.gguf | Apache-2.0 | https://huggingface.co/unsloth/Z-Image-Turbo-GGUF | 2026-11-18 |
| Qwen3-4B（文字編碼器原始模型） | — | Apache-2.0 | https://huggingface.co/Qwen/Qwen3-4B | 2026-11-18 |
| Qwen3-4B GGUF 量化版（**日常使用**） | Qwen3-4B-Q4_K_M.gguf | Apache-2.0 | https://huggingface.co/unsloth/Qwen3-4B-GGUF | 2026-11-18 |
| Qwen3-4B GGUF 量化版（測試用，16GB 太慢，2026-11-18 已刪除） | Qwen3-4B-Q8_0.gguf | Apache-2.0 | https://huggingface.co/unsloth/Qwen3-4B-GGUF | 2026-11-18 |
| Z-Image-Turbo VAE（ComfyUI 官方重新打包） | ae.safetensors | Apache-2.0 | https://huggingface.co/Comfy-Org/z_image_turbo | 2026-11-18 |
| Z-Image-Turbo ControlNet Union 2.1 輕量版（姿勢／方向控制，放 model_patches，用 ComfyUI 內建節點載入） | Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2602-8steps.safetensors | Apache-2.0 | https://huggingface.co/alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1 | 2026-11-24 |

### 影片

| 名稱 | 檔案（版本） | 授權 | 來源 | 查核日期 |
|---|---|---|---|---|
| Wan2.2-TI2V-5B（原始模型） | — | Apache-2.0 | https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B | 2026-11-18 |
| ~~Wan2.2-TI2V-5B GGUF 量化版~~（2026-11-30 經使用者同意刪除，改用 FastWan） | Wan2.2-TI2V-5B-Q5_K_M.gguf | Apache-2.0 | https://huggingface.co/QuantStack/Wan2.2-TI2V-5B-GGUF | 2026-11-18 |
| FastWan2.2-TI2V-5B（3 步蒸餾版，原始模型） | — | Apache-2.0 | https://huggingface.co/FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers | 2026-11-30 |
| FastWan2.2-TI2V-5B GGUF Q6_K（stable-diffusion.cpp 格式，SHA-256 已核對；本機轉成 ComfyUI 格式後原檔經同意刪除） | FastWan2.2-TI2V-5B-Q6_K-comfy.gguf | Apache-2.0 | https://huggingface.co/PatiPix/FastWan2.2-TI2V-5B-GGUF | 2026-11-30 |
| Wan2.2-Fun-5B-Control GGUF Q6_K（影片控制：照輪廓／深度影片生成；4.2GB，SHA-256 已核對；原始模型 alibaba-pai/Wan2.2-Fun-5B-Control 為 Apache-2.0） | Wan2.2-Fun-5B-Control-Q6_K.gguf | Apache-2.0 | https://huggingface.co/QuantStack/Wan2.2-Fun-5B-Control-GGUF | 2026-12-30 |
| FastWan 5B 加速 LoRA rank 128（給上面的控制模型用；661MB，SHA-256 79290493…2f681c；由 Apache-2.0 的 FastWan2.2-TI2V-5B 抽出，轉檔頁面本身沒有標授權） | Wan2_2_5B_FastWanFullAttn_lora_rank_128_bf16.safetensors | Apache-2.0（依原始模型） | https://huggingface.co/Kijai/WanVideo_comfy | 2026-12-31 |
| umt5-xxl（文字編碼器原始模型） | — | Apache-2.0 | https://huggingface.co/google/umt5-xxl | 2026-11-18 |
| umt5-xxl GGUF 量化版 | umt5-xxl-encoder-Q4_K_M.gguf | Apache-2.0 | https://huggingface.co/city96/umt5-xxl-encoder-gguf | 2026-11-18 |
| Wan 2.2 VAE（ComfyUI 官方重新打包） | wan2.2_vae.safetensors | Apache-2.0 | https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged | 2026-11-18 |
| ACE-Step 1.5（音樂，原始模型） | — | MIT | https://huggingface.co/ACE-Step/Ace-Step1.5 | 2026-11-25 |
| ACE-Step 1.5 turbo（ComfyUI 官方重新打包） | acestep_v1.5_turbo.safetensors | Apache-2.0（重新打包）／MIT（原始） | https://huggingface.co/Comfy-Org/ACE-Step-1.5 | 2026-11-25 |
| ACE-Step 1.5 文字編碼器 | qwen_0.6b_ace15.safetensors、qwen_1.7b_ace15.safetensors | Apache-2.0（重新打包）／MIT（原始） | https://huggingface.co/Comfy-Org/ACE-Step-1.5 | 2026-11-25 |
| MOSS-SoundEffect v2.0（音效，獨立環境 sfx-env，不經 ComfyUI） | models-sfx/MOSS-SoundEffect-v2.0/（全套） | Apache-2.0 | https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0 | 2026-11-25 |
| MOSS-TTS 程式碼（moss_soundeffect_v2） | vendor/moss-tts（commit 934d682） | Apache-2.0 | https://github.com/OpenMOSS/MOSS-TTS | 2026-11-25 |
| ACE-Step 1.5 VAE | ace_1.5_vae.safetensors | Apache-2.0（重新打包）／MIT（原始） | https://huggingface.co/Comfy-Org/ACE-Step-1.5 | 2026-11-25 |

## 明確不使用

- FLUX.1 Dev、FLUX.2 klein 等非商業授權模型。
- Stable Audio Open（1.0 與 small）：Stability AI Community License，不是 Apache/MIT（2026-11-25 查核）。

## 英文語音（2026-11-29）
| 項目 | 來源 | 授權 | 備註 |
|---|---|---|---|
| Kokoro-82M（kokoro 0.9.4） | huggingface.co/hexgrad/Kokoro-82M | Apache-2.0 | 本機英文 TTS，環境 `tts-env` |
| misaki 0.9.4（G2P） | PyPI | Apache-2.0 | |
| espeak-ng 1.52.0 | Homebrew | GPL-3.0（獨立程式，經 phonemizer 呼叫） | 處理字典外單字發音；輸出的語音不受 GPL 限制 |
| spaCy en_core_web_sm 3.8.0 | github.com/explosion/spacy-models | MIT | |

## 耳朵：音訊分析與語音轉文字（2026-11-30）
| 項目 | 來源 | 授權 | 備註 |
|---|---|---|---|
| whisper.cpp（whisper-cli 1.9.x） | Homebrew／github.com/ggml-org/whisper.cpp | MIT | Apple Metal 加速 |
| Whisper large-v3-turbo ggml Q8_0 | huggingface.co/ggerganov/whisper.cpp（ggml-large-v3-turbo-q8_0.bin，874MB，SHA-1 已核對） | MIT（原始模型 openai/whisper-large-v3-turbo，MIT） | 語音、歌詞轉文字 |
| librosa 0.11.0 | PyPI | ISC | 速度、調性、段落、音色分析（sfx-env 內建） |

## 圖轉 3D（2026-12-02 加入）

| 項目 | 來源 | 授權 | 備註 |
|---|---|---|---|
| TripoSR 權重 model.ckpt（1,677,246,742 bytes，sha256 429e2c6b…970ee）與 config.yaml | https://huggingface.co/stabilityai/TripoSR | MIT | 模型卡標示 `license: mit` |
| TripoSR 程式碼（vendor/TripoSR，commit 107cefd） | https://github.com/VAST-AI-Research/TripoSR | MIT | Copyright (c) 2024 Tripo AI & Stability AI |
| torchmcubes | https://github.com/tatsy/torchmcubes | MIT | 安裝時從原始碼編譯 |
| DINO ViT-B/16 設定檔 | https://huggingface.co/facebook/dino-vitb16 | Apache-2.0 | 只讀設定，權重包在 TripoSR 的 model.ckpt 裡 |

排除：Hunyuan3D（騰訊社群授權）、Stable Fast 3D（Stability 社群授權）；TRELLIS.2（MIT）因 16GB 記憶體不足暫不採用。

## 2026-12-14 測試加入

| 項目 | 來源 | 授權 | 用途／備註 |
|---|---|---|---|
| Qwen3-TTS-12Hz-1.7B-CustomVoice（model.safetensors 3.83GB＋speech_tokenizer 0.68GB） | https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice | Apache-2.0 | 中文配音，環境 `tts-zh-env`，存於 `models-tts-zh/` |
| qwen-tts 0.1.1（Python 套件） | https://pypi.org/project/qwen-tts/ | Apache-2.0 | 上面模型的執行程式 |
| earshot 1.0.0 | https://github.com/Leonxlnx/earshot | MIT | 音效生成（公有領域／CC0 錄音學習而來，輸出可商用免標示）與聆聽分析，安裝在 `~/.local/share/earshot/venv` |
| laion/larger_clap_general（約 776MB） | https://huggingface.co/laion/larger_clap_general | Apache-2.0 | earshot 聆聽：聲音與文字比對（只分析，不產生素材） |
| MIT/ast-finetuned-audioset-10-10-0.4593（約 346MB） | https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593 | **BSD-3-Clause** | earshot 聆聽：AudioSet 分類（只分析，不產生素材）；使用者 2026-12-14 同意安裝 |

## 2026-12-26 加入

| 項目 | 來源 | 授權 | 用途／備註 |
|---|---|---|---|
| VoxCPM2 8-bit（model.safetensors 3.22GB，sha256 c07c59ac…4a72f） | https://huggingface.co/mlx-community/VoxCPM2-8bit （原始模型 https://huggingface.co/openbmb/VoxCPM2） | Apache-2.0 | 用文字描述聲音的配音，環境 `voxcpm-env`，存於 `models-voxcpm2/`。官方說明禁止冒充他人或詐騙，並建議標示 AI 生成 |
| mlx-audio 0.6.13（Python 套件） | https://pypi.org/project/mlx-audio/ | MIT | 上面模型的執行程式 |
| three.js r170（`tools/console/lib/three/`，含 GLTFLoader、OrbitControls、BufferGeometryUtils、RoomEnvironment） | https://github.com/mrdoob/three.js | MIT | 控制台的 3D 模型預覽，隨 repo 附上，授權全文在 `tools/console/lib/three/LICENSE` |
