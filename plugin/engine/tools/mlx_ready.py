"""Import the voice and word-timing dependencies with their actual interpreter."""
from importlib.metadata import version

import en_core_web_sm
import misaki.en
from mlx_audio.stt.models.whisper import Model
from mlx_audio.tts.models.kokoro import Model as Kokoro

if version('mlx-audio') != '0.6.8':
    raise SystemExit('expected mlx-audio 0.6.8')
