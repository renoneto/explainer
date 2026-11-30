# Explainer

Explainer turns a document into a two- to three-minute narrated film. Name a report, a design doc or a write-up of what your agent did, and get back an MP4 with a voice, animated scenes, subtitles and chapters. The script cites the document for each claim, and the numbers on screen are checked against it. It is free and runs on your own Apple Silicon Mac: the plugin uploads nothing, and only your own Claude Code session reads the document.

## How it works

Your own Claude Code session reads the document you name and writes a sourced script and scene specs. The bundled Python checks compare the script, picture and numbers. MLX Audio voices the script with Kokoro and times each word with Whisper. HyperFrames drives Chrome to render the scenes. FFmpeg joins the picture and audio, burns in subtitles and adds chapter markers, a quiet CC0 piano bed and optional CC0 sound effects.

## Install

In Claude Code, run:

```
/plugin install explainer --marketplace renoneto/explainer
```

Then run `explain doctor` (see below) once to check the setup.

## Load from a checkout

From the repository root, load the plugin for one Claude Code session:

```sh
claude --plugin-dir ./plugin
```

In that session, run `/explain ./report.md`. If another skill already owns that short name, use `/explainer:explain ./report.md`. The finished `explainer.mp4` and `subtitles.srt` are in the new film folder under `.explainer/`. Add `--no-sound-effects` to keep only the narration and piano. Kokoro's British English narrator runs at the engine's 0.9 speed. `--ming` selects the optional Ming narrator at the engine's 0.8 slowdown. The Ming model's licence has not been verified.

## Setup and downloads

Run `./plugin/scripts/explain doctor` from this repository, or run `scripts/explain doctor` from the plugin folder. It prints commands for anything missing and installs nothing. Follow the commands, then run it again. For Ming, use `doctor --ming` instead.

Setup may use Homebrew to install Python 3, Node.js 22 or later (with npm and npx), FFmpeg with libass and libx264 (`ffmpeg-full`), and uv. The pinned HyperFrames 0.9.16 npm package includes the GSAP code used for animation. If Chrome is missing, HyperFrames' browser setup downloads Chrome Headless Shell from Google. The uv setup downloads MLX Audio and its English speech dependencies, including the spaCy language model. Model setup downloads `mlx-community/Kokoro-82M-bf16` and `mlx-community/whisper-large-v3-turbo-asr-fp16` from Hugging Face. Ming users download `mlx-community/Ming-3.0-tts-0.5B-bf16` in place of Kokoro. Budget several GB for the tools and cached models.

Those setup requests download dependencies, not your document or film. Only your own Claude Code model calls send document content off the Mac. The plugin doesn't upload the source pack, scene files, audio or MP4. The rendering pipeline uses the local caches, with HyperFrames telemetry and update checks disabled.

The bundled engine comes from explainer-video 2.9.0 (commit `3773c72`). Sound credits are in [SOURCES.md](engine/templates/sound/SOURCES.md).

Licence: MIT (see `LICENSE`). HyperFrames is Apache-2.0; the sound files are CC0 (see `engine/templates/sound/SOURCES.md`).
