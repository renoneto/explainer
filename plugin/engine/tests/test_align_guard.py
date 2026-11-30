import json, os, subprocess, sys, wave
from clips import clip_key
from conftest import TOOLS

LINES = ['hello there', 'second line here']


def align(proj, *args):
    r = subprocess.run([sys.executable, f'{TOOLS}/align.py', proj, *args], capture_output=True, text=True)
    return r.stdout + r.stderr, r.returncode


def make(tmp_path, with_words=True, seconds=1):
    p = tmp_path / 'proj'
    d = p / 'audio' / 's1'
    d.mkdir(parents=True)
    (p / 'narration.json').write_text(json.dumps({'scenes': [{'id': 's1', 'lines': [{'say': t} for t in LINES]}]}))
    for n, t in enumerate(LINES):
        w = wave.open(f'{d}/{n:02d}.wav', 'wb')
        w.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        w.writeframes(b'\0\0' * (24000 * seconds))
        w.close()
        key = clip_key('m', 'v', 0.8, t)
        (d / f'{n:02d}.key').write_text(key)
        if with_words:
            (d / f'{n:02d}.words.json').write_text(json.dumps({'key': key + '|whatever', 'words': [[x, 0, 1] for x in t.split()]}))
    return str(p)


def test_matching_clips_pass(tmp_path):
    p = make(tmp_path)
    out, code = align(p)
    assert code == 0, out
    assert os.path.exists(f'{p}/narration-full.wav')


def test_dropped_line_stops_align_and_writes_nothing(tmp_path):
    p = make(tmp_path)
    nar = {'scenes': [{'id': 's1', 'lines': [{'say': LINES[1]}]}]}
    open(f'{p}/narration.json', 'w').write(json.dumps(nar))
    for args in ((), ('--plan',)):
        out, code = align(p, *args)
        assert code == 1 and 'STALE CLIPS' in out and 's1 00' in out
        for f in ('timing', 'narration-full.wav', 'progress.json', 'subtitles.srt'):
            assert not os.path.exists(f'{p}/{f}')


def test_old_project_without_words_only_warns(tmp_path):
    p = make(tmp_path, with_words=False)
    out, code = align(p)
    assert code == 0 and 'WARNING' in out


def test_short_plan_only_warns_outside_target(tmp_path):
    for seconds in (1, 65, 100):
        p = make(tmp_path / str(seconds), seconds=seconds)
        out, code = align(p, '--plan')
        assert code == 0 and '120' not in out, out
        path = f'{p}/narration.json'
        nar = json.load(open(path))
        nar['format'] = 'short'
        json.dump(nar, open(path, 'w'))
        out, code = align(p, '--plan')
        assert code == 0 and '120 to 180 s' in out, out
        assert ('WARNING' in out) == (seconds != 65), out
        assert not os.path.exists(f'{p}/timing')
