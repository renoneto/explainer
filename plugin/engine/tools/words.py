"""Time every spoken word: run speech-to-text (Whisper, word timestamps) on each voiced clip and pin its word times
onto the script's own words from narration.json, so scenes can put a beat on an exact word (WORD, in the HyperFrames project hf_build.py writes).
Writes <project>/audio/<scene>/<nn>.words.json next to each clip: [[word, start, end], ...] in seconds into the clip.
A clip whose words file matches its voice stamp (<nn>.key) is skipped, so re-run it after every voice.py run.
Progress goes to <project>/progress.json.
align.py then joins them into timing/words.json in scene seconds.
Run with mlx-audio's own Python:  "$(uv tool dir)/mlx-audio/bin/python" words.py <project> [--fast]"""
import json, os, re, sys
from difflib import SequenceMatcher

from quiet import run_quietly
from models import WHISPER as MODEL

run_quietly()  # background priority unless --fast (see quiet.py)
from mlx_audio.stt.utils import load_model

try:
    import progress
except ImportError:
    progress = None

norm = lambda w: re.sub(r'[^a-z0-9]', '', w.lower())


def pin(script, heard):
    """The script's words, each with a time: copied from the matching heard word, otherwise spread by length over
    the gap between its timed neighbours (Whisper writes "$50" where the script says "fifty dollars")."""
    a, b = [norm(w) for w in script], [norm(w[0]) for w in heard]
    times = [None] * len(script)
    for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(m.size):
            times[m.a + k] = heard[m.b + k][1:]
    end = heard[-1][2] if heard else 0.0
    i = 0
    while i < len(script):
        if times[i]:
            i += 1
            continue
        j = i
        while j < len(script) and not times[j]:
            j += 1
        t0 = times[i - 1][1] if i else (heard[0][1] if heard else 0.0)
        t1 = times[j][0] if j < len(script) else end
        size = [len(w) + 1 for w in script[i:j]]
        t = t0
        for k, n in zip(range(i, j), size):
            d = (t1 - t0) * n / sum(size)
            times[k] = (t, t + d)
            t += d
        i = j
    return [[w, round(s, 3), round(e, 3)] for w, (s, e) in zip(script, times)]


def main():
    proj = os.path.abspath(sys.argv[1])
    model = None
    todo = []
    for s in json.load(open(f'{proj}/narration.json'))['scenes']:
        for n, line in enumerate(s['lines']):
            base = f'{proj}/audio/{s["id"]}/{n:02d}'
            key = open(f'{base}.key').read() + '|' + MODEL
            if os.path.exists(f'{base}.words.json') and json.load(open(f'{base}.words.json')).get('key') == key:
                continue
            todo.append((s['id'], n, line, base, key))
    for i, (sid, n, line, base, key) in enumerate(todo):
        if progress:
            progress.write(proj, 'words', i, len(todo))
        model = model or load_model(MODEL)
        r = model.generate(f'{base}.wav', word_timestamps=True, language='en')
        heard = [[w['word'].strip(), w['start'], w['end']] for seg in r.segments for w in seg['words']]
        words = pin(line['say'].split(), heard)
        json.dump({'key': key, 'words': words}, open(f'{base}.words.json', 'w'))
        print(sid, f'{n:02d}', len(words), 'words', flush=True)
    if progress:
        progress.finish(proj, 'words')


if __name__ == '__main__':
    main()
