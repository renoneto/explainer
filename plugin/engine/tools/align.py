"""Fit the film to the narration. Each scene's clip is its voiced lines joined with short pauses.
Writes <project>/narration-full.wav, <project>/subtitles.srt and, in <project>/timing/:
  words.json     every line's start, end and timed words (from words.py), in seconds into its scene
  captions.json  when each subtitle shows: [start, end, show] per line that has a show
  timeline.json  {total, chapters: [{id, name, kick, section, start, dur}]} in film seconds
Scene beats are placed on these times by WORD() and AT() at render time (hf_build.py copies them into the
HyperFrames project), so a re-voice moves every beat with its words and nothing here has to be re-authored.
A clip whose words are not the words of its line in narration.json (a line was dropped, added or moved since voicing)
stops the run with exit 1 before anything is written; run voice.py and words.py again.
Usage: python3 align.py <project> [--plan]   (--plan prints scene lengths and line starts and writes nothing)"""
import json, math, os, sys, wave

try:
    import progress
except ImportError:
    progress = None

LEAD, GAP, TAIL = 0.5, 0.35, 0.8
SHORT_SECONDS = (120, 180)


def main():
    proj = os.path.abspath(sys.argv[1])
    plan = '--plan' in sys.argv
    nar = json.load(open(f'{proj}/narration.json'))
    params, pcm, captions, durs, words, stale, wrong = None, b'', {}, {}, {}, set(), []
    for s in nar['scenes']:
        t, chunks = LEAD, []
        captions[s['id']] = []
        for n, line in enumerate(s['lines']):
            w = wave.open(f'{proj}/audio/{s["id"]}/{n:02d}.wav')
            p = w.getparams()
            params = params or p
            assert (p.nchannels, p.sampwidth, p.framerate) == (params.nchannels, params.sampwidth, params.framerate)
            d = p.nframes / p.framerate
            chunks.append((t, w.readframes(p.nframes)))
            wf = f'{proj}/audio/{s["id"]}/{n:02d}.words.json'
            wd = json.load(open(wf)) if os.path.exists(wf) else None
            key = f'{proj}/audio/{s["id"]}/{n:02d}.key'
            fresh = wd is not None and os.path.exists(key) and wd.get('key', '').startswith(open(key).read() + '|')
            if not fresh:
                stale.add(s['id'])
            elif [x[0] for x in wd['words']] != line['say'].split():
                wrong.append(f'{s["id"]} {n:02d}')
            words.setdefault(s['id'], []).append({'start': round(t, 3), 'end': round(t + d, 3),
                'words': [[x, round(t + a, 3), round(t + b, 3)] for x, a, b in wd['words']] if fresh else []})
            if line.get('show'):
                captions[s['id']].append([round(t, 3), round(t + d, 3), line['show']])
            t += d + GAP
        # whole tenths: at 30 fps every chapter starts on a whole frame, so cached chapter clips join exactly
        durs[s['id']] = dur = math.ceil((t - GAP + TAIL) * 10) / 10
        bpf, sr = params.nchannels * params.sampwidth, params.framerate
        buf = bytearray(int(round(dur * sr)) * bpf)
        for start, data in chunks:
            i = int(round(start * sr)) * bpf
            buf[i:i + len(data)] = data
        pcm += bytes(buf)

    if wrong:
        print('STALE CLIPS: these clips were voiced for different words than narration.json says (a line was dropped, '
              'added or moved since voicing):', ', '.join(wrong), file=sys.stderr)
        print('run voice.py, then words.py, then align.py again', file=sys.stderr)
        sys.exit(1)
    if plan:
        print('scene lengths and line starts (seconds into the scene):')
        for i in durs:
            print(f'  {i}: dur {durs[i]} | lines start at', [l['start'] for l in words[i]])
        total = round(sum(durs.values()), 1)
        if nar.get('format') == 'short':
            low, high = SHORT_SECONDS
            note = 'WARNING: outside short-film target' if not low <= total <= high else 'within short-film target'
            print(f'total {total} s ({note}: {low} to {high} s)')
        else:
            print('total', total, 's')
        return

    out = wave.open(f'{proj}/narration-full.wav', 'wb')
    out.setparams(params)
    out.writeframes(pcm)
    out.close()
    os.makedirs(f'{proj}/timing', exist_ok=True)
    start, chapters = 0.0, []
    for s in nar['scenes']:
        chapters.append({'id': s['id'], 'name': s.get('name', s['id']), 'kick': s.get('kick') or s.get('name', s['id']),
                         'section': s.get('section', ''), 'start': round(start, 3), 'dur': durs[s['id']]})
        start += durs[s['id']]
    json.dump(words, open(f'{proj}/timing/words.json', 'w'))
    json.dump(captions, open(f'{proj}/timing/captions.json', 'w'))
    json.dump({'total': round(start, 3), 'chapters': chapters}, open(f'{proj}/timing/timeline.json', 'w'))
    srt, k = [], 1
    fmt = lambda x: '%02d:%02d:%02d,%03d' % (x // 3600, x % 3600 // 60, x % 60, round((x - int(x)) * 1000) % 1000)
    for c in chapters:
        for a, b, text in captions[c['id']]:
            srt.append(f"{k}\n{fmt(c['start'] + a)} --> {fmt(c['start'] + b)}\n{text}\n")
            k += 1
    open(f'{proj}/subtitles.srt', 'w').write('\n'.join(srt))
    if stale:
        print('WARNING: no word times (run words.py after voice.py) for:', sorted(stale), '; WORD() beats there land at 0 s')
    print('total', round(start, 1), 's')
    if progress:
        progress.finish(proj, 'align', note=f'{round(start, 1)} s')
    for c in chapters:
        print(f"  {c['id']}: {c['dur']} s")


if __name__ == '__main__':
    main()
