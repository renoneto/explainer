# Explainer

Explainer turns a document into a two- to three-minute narrated film. Name a report, a design doc or a write-up of what your agent did, and get back an MP4 with a voice, animated scenes, subtitles and chapters. The script cites the document for each claim, and the numbers on screen are checked against it. It is free and runs on your own Apple Silicon Mac.

## What this plugin contains

This plugin is one skill, `/explain`, written in Markdown. It contains no code, no scripts and no hooks. It installs nothing and downloads nothing.

The skill uses the Explainer engine, which you install yourself. The engine is open source and lives at [github.com/renoneto/explainer](https://github.com/renoneto/explainer). Its `plugin/README.md` lists every tool and model it needs.

## Set up the engine

1. Get a copy of [github.com/renoneto/explainer](https://github.com/renoneto/explainer) on your Mac. The skill looks for it in `~/explainer`. To keep it somewhere else, set the `EXPLAINER_HOME` environment variable to that folder.
2. Follow the "Setup and downloads" section of `plugin/README.md` in that copy. Its `doctor` check lists anything missing and installs nothing.

## Use it

In Claude Code, run `/explain ./report.md`. If another skill already uses that name, run `/explainer:explain ./report.md`. The finished `explainer.mp4` and `subtitles.srt` are in a new film folder under `.explainer/` in the current folder.

## What runs and what leaves your Mac

When you run `/explain`, Claude Code reads the document you name and runs the engine's `explain` command from your engine folder. The engine voices, times and renders the film on your Mac. Only your own Claude Code session sends document content off the Mac. The skill and the engine do not upload your document, the scenes, the audio or the film.

## Privacy

Explainer collects no personal data, and Reno Labs receives nothing from it: no accounts, analytics or telemetry. The skill and the engine run on your Mac and do not upload your document, scenes, audio or film. To write the script, your own Claude Code session reads the document you name, the same way it reads anything else you ask it to, under your Claude account's terms. Films stay in the `.explainer/` folder on your Mac until you delete them.

## Licence

MIT.
