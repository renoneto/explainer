"""Read the sound cues out of a film's scene files and write <project>/timing/sfx.json.
A cue is a call in a scene's script: EV.sfx('<sound>', <when>[, <gainDb>]) where <when> is exactly one of
  WORD('<id>', '<phrase>'[, offset[, nth]])   AT('<id>', line[, offset])   END('<id>'[, before])
evaluated like the helpers of the same name in hf_build.py (seconds into the scene). The cue plays one frame
(1/30 s) after the picture, so the light comes before the sound.
Sounds are families. Takes rotate per family in film order after nearby cues have been thinned.
timing/sfx.json is a list of {"t": film seconds, "file": "pop2.wav", "db": -14, "scene": id}, sorted by t.
`sfx.py --ffmpeg-args <project> <first input index>` prints {"inputs": [...], "filter": "..."} as JSON and writes the final mix manifest:
the extra ffmpeg -i arguments for the cues and the filter fragment that mixes them into the label [sfx]
(null when there are no cues).
Usage: python3 sfx.py <project> | python3 sfx.py --ffmpeg-args <project> <first input index>"""
from array import array
import json, math, os, re, sys, wave

HERE = os.path.dirname(os.path.abspath(__file__))
SOUND_DIR = os.path.join(HERE, '..', 'templates', 'sound')
FAMILIES = {
    'pop': ['pop1.wav', 'pop2.wav', 'pop3.wav', 'pop4.wav', 'pop5.wav'],
    'tick': ['tick1.wav', 'tick2.wav', 'tick3.wav'],
    'whoosh': ['whoosh1.wav', 'whoosh2.wav', 'whoosh3.wav'],
    'settle': ['settle.wav', 'settle2.wav', 'settle3.wav'],
    'mark': ['mark1.wav', 'mark2.wav', 'mark3.wav'],
    'keys': ['keys1.wav', 'keys2.wav', 'keys3.wav'],
    'swipe': ['swipe1.wav', 'swipe2.wav', 'swipe3.wav'],
    'confirm': ['confirm1.wav', 'confirm2.wav', 'confirm3.wav'],
}
DEFAULT_DB = {'pop': -14, 'tick': -12, 'whoosh': -10, 'settle': -16,
              'mark': -21, 'keys': -19, 'swipe': -19, 'confirm': -23}
# These takes have more sustained energy than the original settle at the same peak.
TAKE_TRIM_DB = {'settle2.wav': -5, 'settle3.wav': -8}
MIN_GAP_MS = 400
FEATURE_CUES = {'mark', 'keys', 'swipe', 'confirm'}
LEAD = 1 / 30  # a cue sounds one frame after the picture
NUM = r'-?(?:\d+(?:\.\d*)?|\.\d+)'
STR = r'''(?:'([^']*)'|"([^"]*)")'''
WORD_RE = re.compile(rf'WORD\(\s*{STR}\s*,\s*{STR}\s*(?:,\s*({NUM})\s*(?:,\s*(\d+)\s*)?)?\)')
AT_RE = re.compile(rf'AT\(\s*{STR}\s*,\s*(\d+)\s*(?:,\s*({NUM})\s*)?\)')
END_RE = re.compile(rf'END\(\s*{STR}\s*(?:,\s*({NUM})\s*)?\)')


class CueError(Exception):
    """A cue that cannot be turned into a time; the message names the scene and the call."""


def norm(w):  # same as WORD() in hf_build.py
    return re.sub(r'[^a-z0-9]', '', w.lower())


def strip_comments(js):
    """The script without /* */ and // comments, so a cue shown in a comment is not played."""
    js = re.sub(r'/\*.*?\*/', '', js, flags=re.S)
    return re.sub(r'(?m)(^|\s)//.*$', r'\1', js)


def split_args(text):
    """Split call arguments at the commas outside quotes and brackets."""
    out, depth, quote, cur = [], 0, None, ''
    for ch in text:
        if quote:
            quote = None if ch == quote else quote
        elif ch in '\'"':
            quote = ch
        elif ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        elif ch == ',' and depth == 0:
            out.append(cur.strip()); cur = ''
            continue
        cur += ch
    out.append(cur.strip())
    return out


def find_calls(js):
    """The argument list (a string) of every EV.sfx(...) call in the script, in file order."""
    js, calls = strip_comments(js), []
    for m in re.finditer(r'\bEV\.sfx\s*\(', js):
        depth, quote = 1, None
        for i in range(m.end(), len(js)):
            ch = js[i]
            if quote:
                quote = None if ch == quote else quote
            elif ch in '\'"':
                quote = ch
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
                if depth == 0:
                    calls.append(js[m.end():i])
                    break
        else:
            raise CueError(f"EV.sfx({js[m.end():m.end() + 40]}: the call is never closed")
    return calls


def word_time(words, sid, phrase, offset, nth):
    """Seconds into the scene when the phrase starts, plus offset (WORD in hf_build.py)."""
    want = [x for x in (norm(p) for p in phrase.split()) if x]
    flat = [w for line in words.get(sid, []) for w in line['words']]
    seen = 0
    for i in range(len(flat) - len(want) + 1):
        if want and all(norm(flat[i + k][0]) == w for k, w in enumerate(want)):
            if seen == nth:
                return max(0.0, flat[i][1] + offset)
            seen += 1
    raise CueError(f"WORD '{phrase}' (occurrence {nth + 1}) is not spoken in scene '{sid}'")


def when(expr, scene, words, durs):
    """Seconds into `scene` for a WORD / AT / END expression."""
    def sid_of(m):
        sid = m.group(1) if m.group(1) is not None else m.group(2)
        if sid != scene:
            raise CueError(f"names scene '{sid}', but the cue is in scene '{scene}'")
        return sid
    if m := WORD_RE.fullmatch(expr):
        sid = sid_of(m)
        g = m.groups()
        phrase = g[3] if g[3] is not None else g[2]
        return word_time(words, sid, phrase, float(g[4] or 0), int(g[5] or 0))
    if m := AT_RE.fullmatch(expr):
        sid = sid_of(m)
        lines, line = words.get(sid, []), int(m.group(3))
        if line >= len(lines):
            raise CueError(f"AT line {line} does not exist in scene '{sid}' ({len(lines)} lines)")
        return max(0.0, lines[line]['start'] + float(m.group(4) or 0))
    if m := END_RE.fullmatch(expr):
        sid = sid_of(m)
        return max(0.0, durs[sid] - float(m.group(3) or 0))
    raise CueError('the time is not WORD(...), AT(...) or END(...) with literal arguments')


def parse_call(args, scene, words, durs):
    """(family, scene seconds, explicit gain or None) for one EV.sfx argument list."""
    parts = split_args(args)
    if not 2 <= len(parts) <= 3:
        raise CueError('expected EV.sfx(sound, time[, gainDb])')
    m = re.fullmatch(STR, parts[0])
    family = (m.group(1) if m.group(1) is not None else m.group(2)) if m else None
    if family not in FAMILIES:
        raise CueError(f"unknown sound {parts[0]} (use {', '.join(FAMILIES)})")
    gain = None
    if len(parts) == 3:
        if not re.fullmatch(NUM, parts[2]):
            raise CueError(f'the gain {parts[2]} is not a number')
        gain = float(parts[2])
    return family, when(parts[1], scene, words, durs), gain


def collect(proj):
    """Every cue in the film as sorted dicts {"t", "file", "db", "scene"}; raises CueError."""
    tl = json.load(open(f'{proj}/timing/timeline.json'))
    words = json.load(open(f'{proj}/timing/words.json'))
    durs = {c['id']: c['dur'] for c in tl['chapters']}
    raw = []
    for c in tl['chapters']:
        path = f'{proj}/hf/compositions/{c["id"]}.html'
        if not os.path.exists(path):
            continue
        for args in find_calls(open(path).read()):
            try:
                family, t, gain = parse_call(args, c['id'], words, durs)
            except CueError as e:
                raise CueError(f"scene '{c['id']}': EV.sfx({args}): {e}")
            if c['start'] + t + LEAD < tl['total']:
                raw.append((round((c['start'] + t + LEAD) * 1000), family, gain, c['id']))
    # Preserve a cue tied to a specific move over a nearby routine entrance. Never shift the survivor off its beat.
    kept = []
    for cue in sorted(raw, key=lambda r: (r[1] not in FEATURE_CUES, r[0])):
        if all(abs(cue[0] - previous[0]) >= MIN_GAP_MS for previous in kept):
            kept.append(cue)
    used, cues = {}, []
    for ms, family, gain, sid in sorted(kept, key=lambda r: r[0]):
        n = used[family] = used.get(family, -1) + 1
        takes = FAMILIES[family]
        take = takes[n % len(takes)]
        db = DEFAULT_DB[family] + TAKE_TRIM_DB.get(take, 0) if gain is None else gain
        cues.append({'t': ms / 1000, 'file': take, 'db': int(db) if db == int(db) else db, 'scene': sid})
    return cues


def pcm16(path):
    with wave.open(path, 'rb') as w:
        if w.getsampwidth() != 2:
            raise CueError(f'{path} must be 16-bit PCM to measure cue levels')
        pcm = array('h', w.readframes(w.getnframes()))
        if sys.byteorder != 'little':
            pcm.byteswap()
        return pcm, w.getframerate(), w.getnchannels()


def quiet_cues(cues, narration):
    """Cap each effect 12 dB below the voice in its window, leaving 2 dB for resampling."""
    voice, rate, channels = pcm16(narration)
    frames = rate * channels
    takes = {}
    for cue in cues:
        name = cue['file']
        if name not in takes:
            pcm, sr, ch = pcm16(os.path.join(SOUND_DIR, name))
            takes[name] = (max(map(abs, pcm)), len(pcm) / (sr * ch))
        peak, length = takes[name]
        start, end = round(cue['t'] * rate) * channels, round((cue['t'] + length) * rate) * channels
        voice_peak = max(map(abs, voice[start:end]), default=0)
        if not voice_peak:  # During a digital pause, reference the nearest speech instead.
            voice_peak = max(map(abs, voice[max(0, start - frames // 4):end + frames // 4]), default=0)
        if peak and voice_peak:
            cap = math.floor(10 * (20 * math.log10(voice_peak / peak) - 12)) / 10
            cue['db'] = min(cue['db'], cap)
    return cues


def ffmpeg_args(cues, first):
    """{"inputs": [-i args], "filter": fragment ending in [sfx]} for ffmpeg; inputs are numbered from `first`."""
    if not cues:
        return {'inputs': [], 'filter': None}
    inputs, chains = [], []
    for k, c in enumerate(cues):
        inputs += ['-i', os.path.abspath(os.path.join(SOUND_DIR, c['file']))]
        ms = round(c['t'] * 1000)
        chains.append(f"[{first + k}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={c['db']}dB,adelay={ms}|{ms}[s{k}]")
    labels = ''.join(f'[s{k}]' for k in range(len(cues)))
    chains.append(f'{labels}amix=inputs={len(cues)}:normalize=0:duration=longest[sfx]' if len(cues) > 1 else '[s0]anull[sfx]')
    return {'inputs': inputs, 'filter': ';'.join(chains)}


def main():
    args = sys.argv[1:]
    mode = args[0] == '--ffmpeg-args' if args else False
    rest = args[1:] if mode else args
    if len(rest) != (2 if mode else 1):
        sys.exit(__doc__)
    proj = os.path.abspath(rest[0])
    try:
        cues = collect(proj)
        narration = f'{proj}/narration-full.wav'
        if mode and cues and os.path.isfile(narration):
            quiet_cues(cues, narration)
    except (CueError, OSError, wave.Error) as e:
        sys.exit(f'sfx: {e}')
    with open(f'{proj}/timing/sfx.json', 'w') as out:
        json.dump(cues, out, indent=1)
    if mode:
        print(json.dumps(ffmpeg_args(cues, int(rest[1]))))
    else:
        print(f'sfx: {len(cues)} cues')


if __name__ == '__main__':
    main()
