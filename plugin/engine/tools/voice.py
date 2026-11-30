"""Voice every line of <project>/narration.json, loading the model once (and only if a line needs voicing).
Writes <project>/audio/<scene>/<nn>.wav. Clips are reused by their text, voice and speed, so dropping, inserting or
moving a line voices only the new text. Progress goes to <project>/progress.json.

Two engines, picked from the voice name:
- Optional Ming 3.0: voices such as UK_Charlotte or US_James. About 4.2 GB of
  memory and about 11 s a sentence on an M3 Pro. It reads about 25% faster than a calm narrator and its own speed
  setting barely changes that, so each clip is slowed afterwards with ffmpeg atempo (pitch kept); --speed is that
  factor, default 0.8.
- Kokoro: voices such as bm_george (first letter = language). --speed is Kokoro's own speed, default 0.9.

Run with mlx-audio's own Python:
  "$(uv tool dir)/mlx-audio/bin/python" voice.py <project> [--voice UK_Charlotte --speed 0.8] [--fast]
A "voice" (and optional "speed") key in narration.json pins a film's narrator; a flag overrides it.
Kokoro bm_george is the default."""
import argparse, glob, json, os, re, shutil, subprocess

from quiet import run_quietly

run_quietly()  # background priority unless --fast: the model otherwise hogs the GPU that draws the screen
from mlx_audio.tts.generate import generate_audio
from mlx_audio.tts.utils import load_model

import clips
from models import KOKORO, KOKORO_VOICE, MING
try:
    import progress, busy
except ImportError:
    progress = busy = None

FFMPEG = shutil.which('ffmpeg') or '/opt/homebrew/bin/ffmpeg'


def is_ming(voice):
    """Ming voices look like UK_Charlotte or US_James; Kokoro voices like bm_george."""
    return re.fullmatch(r'(US|UK)_[A-Z][a-z]+', voice) is not None


ap = argparse.ArgumentParser()
ap.add_argument('project')
ap.add_argument('--voice', help='default: narration.json "voice", else bm_george')
ap.add_argument('--speed', type=float, help='Ming: slow-down factor after voicing (default 0.8); Kokoro: speed (default 0.9)')
ap.add_argument('--only', help='voice just this one line, written to <project>/sample-<voice>-<speed>.wav (for auditioning)')
a, _ = ap.parse_known_args()
# a film can pin its voice in narration.json ("voice", "speed"), so edits to an older film keep its narrator
pinned = json.load(open(os.path.join(a.project, 'narration.json')))
a.voice = a.voice or pinned.get('voice') or KOKORO_VOICE
if a.speed is None and 'speed' in pinned:
    a.speed = float(pinned['speed'])
ming = is_ming(a.voice)
model_id = MING if ming else KOKORO
speed = a.speed if a.speed is not None else (0.8 if ming else 0.9)
a.project_abs = os.path.abspath(a.project)
os.chdir(a.project)
model = None


def say(text, out_dir, name):
    """Voice one line into <out_dir>/<name>.wav (Ming clips slowed by `speed` afterwards)."""
    global model
    model = model or load_model(model_path=model_id)
    kw = dict(model=model, voice=a.voice, output_path=out_dir, file_prefix=name, join_audio=True, verbose=False)
    if ming:
        generate_audio(text, lang_code='en', **kw)
    else:
        generate_audio(text, speed=speed, lang_code=a.voice[0], **kw)
    produced = sorted(glob.glob(f'{out_dir}/{name}*.wav'), key=os.path.getmtime)[-1]
    target = f'{out_dir}/{name}.wav'
    if ming and abs(speed - 1) > 1e-6:
        subprocess.run([FFMPEG, '-nostdin', '-y', '-loglevel', 'error', '-i', produced, '-af', f'atempo={speed}',
                        f'{target}.tmp.wav'], check=True)
        os.replace(f'{target}.tmp.wav', target)
        if produced != target:
            os.remove(produced)
    elif produced != target:
        os.replace(produced, target)


if a.only:
    say(a.only, '.', f'sample-{a.voice}-{speed}')
    raise SystemExit
scenes = json.load(open('narration.json'))['scenes']
to_voice = clips.prepare(a.project_abs, scenes, lambda t: clips.clip_key(model_id, a.voice, speed, t))
total, proj = len(to_voice), a.project_abs
note = f'{to_voice.reused} reused, {total} to voice'
if busy:
    others = busy.summary(proj)
    print(others, flush=True)
    note += f' | {others}'
if progress:
    progress.write(proj, 'voice', 0, total, note=note, pid=os.getpid())
for done, (sid, n, text) in enumerate(to_voice, 1):
    say(text, f'audio/{sid}', f'{n:02d}')
    open(f'audio/{sid}/{n:02d}.key', 'w').write(clips.clip_key(model_id, a.voice, speed, text))
    print(sid, f'{n:02d}', flush=True)
    if progress:
        progress.write(proj, 'voice', done, total, note=note, pid=os.getpid())
if progress:
    progress.finish(proj, 'voice', note=note)
