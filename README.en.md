<div align="center">

# Local AI Media Studio

### A free, fully offline AI studio for a 16GB Apple Silicon Mac

Images · music · sound effects · image-to-video · voice-over · bilingual subtitles · game assets · 3D models — all on your own machine, with commercially usable models.

**[中文說明](README.md)** · **[Install guide (Chinese)](docs/INSTALL.md)** · **[Model licences](LICENSES.md)** · **[MIT licence](LICENSE)**

</div>

> This is the English overview. The full install guide and tutorial are currently in Traditional Chinese.

![Studio home: each production workflow is drawn as a timeline](docs/images/console-home.jpg)

## Why this exists

- **Tuned for 16GB of unified memory.** Every model was tested on an Apple M6 Mac with 16GB, including the quantised version, speed and quality. Models that do not fit are left out.
- **Offline and private.** No subscription, no credits, no API keys. Unpublished research, company files and game art never leave your computer.
- **Commercially usable.** Only permissively licensed models: Apache-2.0, MIT or BSD (2/3-Clause). The licence check for each model is recorded in [`LICENSES.md`](LICENSES.md).
- **Driven by plain requests.** With the bundled Claude Code skill you can say "make ten lo-fi tracks" or "make a set of coin sound effects for my game", and it runs the tested settings and checks the output.
- **Checks its own output.** Audio is turned into numbers (tempo, key, clipping, mispronounced words, how well a sound matches its description) and images are reviewed on contact sheets. Good numbers do not guarantee a good result, so the final call is yours.
- **Prompts that keep improving.** Prompts are refined one change per round and compared side by side. The winners become tested recipes (for example realistic cat walking and petting clips with no distorted frames), and Claude writes new prompts from them. The recipes live in [`references/video.md`](skill/local-media-studio/references/video.md) and the other `references/` files.
- **Reviewed over time.** New models on Hugging Face are checked every week. A model is replaced only when a better one fits in 16GB.

## What it can make

| | Task | Model | Measured on M6 · 16GB |
|---|---|---|---|
| 🖼️ | Images: illustrations, characters, covers, product shots; fixed poses, inpainting, fixing Chinese text | Z-Image-Turbo 6B + ControlNet | ~65 s at 1024² |
| 🎵 | Music and songs: background music, lo-fi, songs with lyrics, one-hour compilations | ACE-Step 1.5 turbo | ~75 s for a 30 s track |
| 🔊 | Sound effects from a description, UI and game sound sets, seamless ambience loops | MOSS-SoundEffect v2.0 + earshot | ~1.5 min each; earshot ~2 s each |
| 🎬 | Image-to-video, chained longer clips, seamless loops | FastWan2.2 5B (3-step distilled) | from 80 s for a 3.4 s clip |
| 🗣️ | Voice-over: English and Chinese narration and characters (VoxCPM2 first, voices designed from a one-line description), Japanese, Korean and dialects; long narration is checked for uneven pitch | VoxCPM2, Qwen3-TTS 1.7B, Kokoro-82M | about real time or faster |
| 💬 | Automatic transcription, English + Traditional Chinese subtitles, narrated slide videos | Whisper large-v3-turbo | under 2 s for 36 s of speech |
| 🎮 | Game assets: asset lists, directional sprites, portraits, cards, floor tiles, game sounds | combinations of the above | — |
| 👄 | **Talking pictures**: one character image + an English recording; the mouth follows every sound, with blinks and nods, and the face never changes (`tools/video/talkface/`, or the console tab) | No model (macOS face detection + espeak-ng) | about 11 s for 7 s of video |
| 📖 | **Story films**: one script file becomes a dialogue film with shots, character voices, lip sync, learning cards and subtitles (`tools/video/storyfilm/`) | Uses the image, voice and music models above | Compositing needs no model |
| 🎞️ | **3D render to photoreal video**: Blender sets the motion and camera, AI replaces the look (`tools/video/realize.py`, or the console tab) | Wan2.2-Fun-5B-Control + FastWan LoRA, Z-Image | ~10 min per 3.4 s at 960×544 |
| 🎥 | 3D animation to MP4: product turntables, orbits, push-ins, rigged characters playing a looped action, 16:9 or 9:16 (headless Blender, `tools/3d/blender_shot.py`) | Blender (GPL app, not a model) | Cycles ~15 s/frame, Eevee ~0.7 s/frame at 1080p |
| 🥊 | Anime fight shot: two CC0 VRoid characters spar in an octagon: slip, straight right, slow-motion reaction, with toon lighting, expressions, impact effects and sound (`tools/3d/fight/run.sh`; the VRoid models are downloaded separately, see docs/INSTALL.md 1-4) | Blender + CC0 VRoid characters | 3.2 s at 1080p60, one command |
| 🏯 | Whole worlds built from code: terrain, buildings, cherry trees, grass, animals and sky made in Python with geometry nodes, no downloaded assets (`tools/3d/world_temple_dusk.py`, example in `examples/blender-world/`; `stage` 1–7 renders a layer-by-layer breakdown) | Blender geometry nodes | ~1.4 s/frame at 720×1280 |
| 👂 | "Ears": music analysis, speech-to-text, does this sound match its description | librosa, earshot listening models | seconds |

All models are Apache-2.0, MIT or BSD. earshot's analysis model (AST) is BSD-3. The line-up was chosen on 2026-11-30 and is reviewed every week under three conditions: 16GB, Apache/MIT only, fully local.

## Studio console (no Claude needed)

After installing, double-click **`~/ai-studio/AI 工作室.app`**. A local-only web console opens at `http://127.0.0.1:8790`. The home page lays out common productions as timelines. Pick one and each finished step is handed to the next tool, or open a single tool from the menu.

![Seamless loop editor: draw boxes on the picture where things should move](docs/images/console-tool.jpg)

- **Pictures**: image generation with style, lens and light presets and a fixed seed; retouching by painting over the part to redraw, or restyling the whole picture.
- **Video**: image-to-video (3.4–15 s), one-click short films (13 styles × 6 storyboards), and seamless 1080p loops made by boxing the lights, steam, fire, rain or water on a picture.
- **Sound**: music (16 genre recipes), voice-over with a fixed narrator or a voice described in one line, and sound effects.
- **3D**: image to `.glb`; 3D shots with a live viewfinder, lighting and camera moves; ready-made procedural scenes; and Blender tools for inspecting, rendering, exporting and verifying models. The last three need Blender installed.
- **Finishing**: narration, ducked music and subtitles on any video; automatic transcription; long-play videos up to 3 hours with a track list.
- **Library**: search, filter, enlarge, rotate 3D models, see the original description, reuse the same settings, send to another tool, or move to the macOS Trash.
- **Replay**: every generation is recorded step by step with its exact prompt and parameters. Nothing is saved as a video unless you ask.
- **Queue**: one job at a time, as many as you like. Closing the page does not stop it, and the engine shuts down 3 minutes after the last job.

The UI is in Traditional Chinese; see [docs/CONSOLE.md](docs/CONSOLE.md).

## Quick start

You need an Apple Silicon Mac with 16GB or more, about 65GB of free disk space, [Homebrew](https://brew.sh) (you install it; it asks for your password) and [Claude Code](https://claude.com/claude-code) (you sign in).

1. Create an empty folder and open it in Claude Code.
2. Tell Claude:

   > Download https://github.com/jimmylee719/local-aI-generated into this folder and set it up

3. Following the repo's `CLAUDE.md`, Claude checks your Mac, installs the software, lists the models to download (about 53GB, and it asks first), downloads and verifies them, installs the global skill and runs an end-to-end test.
4. Then just ask for what you need, for example:
   - "Make ten lo-fi study tracks, 2½ minutes each"
   - "Generate the sound of rain on a window"
   - "Animate this image for 3 seconds"
   - "Turn this deck into a 4-minute narrated video with English and Chinese subtitles"
   - "Make UI sounds, coin sounds and a four-direction character for my game"

### Manual install (without Claude)

```bash
git clone https://github.com/jimmylee719/local-aI-generated.git ~/ai-studio
cd ~/ai-studio
zsh setup/install.sh                          # software environment (~8GB)
python3 -I setup/download_models.py --list    # model list and sizes
python3 -I setup/download_models.py           # all models (~53GB, resumable, SHA-256 verified)
mkdir -p ~/.claude/skills && ln -s "$PWD/skill/local-media-studio" ~/.claude/skills/local-media-studio   # Claude Code global skill
zsh examples/smoke-test/run.sh                # end-to-end test (~12 minutes)
open ~/ai-studio/"AI 工作室.app"              # open the console
```

You can clone elsewhere: `install.sh` links `~/ai-studio` to your clone (override with the `AI_STUDIO` and `AI_OUTPUT` environment variables). Output goes to `~/Desktop/AI素材/` by default.

## How it is put together

- **ComfyUI** (GPL-3.0) runs images, music and video. It listens on `127.0.0.1` only. The scripts in `scripts/` send jobs to its local API.
- **Separate Python environments** run the rest so they do not conflict: sound effects (`sfx-env`), English voice-over (`tts-env`), Chinese voice-over (`tts-zh-env`) and voice design (`voxcpm-env`).
- **Subtitles and video assembly** use this project's own code (PIL + ffmpeg): each render produces a version with burned-in subtitles, one without, and English, Chinese and bilingual `.srt` files.

- **Overnight queue** (`tools/pipeline/night_queue.py queue.json`): images, music, sound effects, voice-over and video run one after another (one pipeline at a time on 16GB). ComfyUI is told to free memory between tools, every job has a timeout, a failed job does not stop the rest, the Mac stays awake until the queue ends, and a `report.md` is written to `logs/`. It checks memory and Ollama before starting and only warns; it never closes other programs.
- **Companion skills**: this kit generates; editing and packaging go to other Claude skills when installed: ffmpeg-skill (cuts, reframing, exports), video-editing-skill (talking-head cuts, local transcription only), subtle (styled captions), manim / HyperFrames / Remotion (programmatic animation), sound-effects (beat-synced SFX, bundled CC0 only), video-reference and video-recap. Transcription always uses this kit's whisper.cpp and the `.srt` is handed over. Rules: `SKILL.md` §7d and §8b.
- **Video defaults**: 1280×704 (the model's native size, ~10 min per clip, meant for overnight runs) with tiled VAE decoding; 960×544 when you need it fast. Final encodes use x264 `medium` (measured: `slow` is 3.6× slower for +0.14 VMAF).

- **Colour lock**: FastWan clips jump in contrast and saturation for the first ~0.25 s. `tools/video/color_lock.py in out [--ref start-image]` drops those frames and locks the colour (the console's short-film flow does it automatically). Vertical shorts use 704×1280.
- **A shared training loop**: this studio and its social-media half, [shorts-pilot](https://github.com/jimmylee719/shorts-pilot), read and write one [training log](skill/local-media-studio/training-log.jsonl). Before each job they read past mistakes; afterwards they record scores, gaps and one lesson. A gap seen three times becomes an automatic check or a better template. `python3 -I tools/training/log.py brief blender-scene` shows whether each gap is shrinking, and `log.py gap <gap>` shows how it was solved before. As of 2026-12-29, first-round judge scores for 3D scenes rose from an average of 69 to 82, and the two lighting and flicker gaps with automatic checks have not come back in the second half of the log.
- **Prompt recipes that keep improving**: tested recipes are written back into the skill's `references/`. Example: the realistic cat walk and petting shots rated distortion-free are in `references/video.md` with full prompts. The method: same start image and seed, change one thing per round, compare side by side. FastWan ignores speed words, so slow-downs are done in post with `minterpolate` (1.5× for gentle petting).
- **Keep it current**: the skill is linked, so `git pull` is enough. If you copied it in the past, replace the copy with the link above. To make every media task use these recipes, add a rule to `~/.claude/CLAUDE.md` that all image, video, music, sound and voice generation goes through the local-media-studio skill.

Every model file, its source URL, size and SHA-256 is listed in [`setup/models.json`](setup/models.json).

## Rules and safety

- The code in this repository (scripts, tools, skill, docs) is [MIT-licensed](LICENSE). Models and third-party software keep their own licences; see [`LICENSES.md`](LICENSES.md).
- Only Apache-2.0, MIT or BSD (2/3-Clause) models. Before a new model is downloaded, its file names, size and licence are listed for your approval and recorded in `LICENSES.md`.
- ComfyUI listens on `127.0.0.1` only. Do not expose it to the network.
- ComfyUI custom nodes come only from the official [ComfyUI Registry](https://registry.comfy.org) (currently ComfyUI-GGUF 1.1.10).
- On a 16GB machine, run one pipeline at a time and unload other local LLMs first.
- Purely AI-generated content has limited copyright protection. When uploading to YouTube, mark it as altered or synthetic content.

## Known limitations

- The video model suits clips of 3–5 seconds; longer videos are chained or animated in code, and colours drift in later segments.
- Chinese voice-over sometimes misreads homophones; check it with the Whisper "ears".
- Claude cannot hear. Good measurements do not mean something sounds good, so a person still has to listen and look.

## Licence

MIT for this project's code. Each model and third-party tool is covered by its own licence, recorded in [`LICENSES.md`](LICENSES.md).
