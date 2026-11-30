import json, os, subprocess, sys, wave
from pathlib import Path

import sfx

import pytest

SFX = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'sfx.py')

CHAPTERS = [{'id': 'a', 'name': 'A', 'kick': 'A', 'section': 'S', 'start': 0.0, 'dur': 5.0},
            {'id': 'b', 'name': 'B', 'kick': 'B', 'section': 'S', 'start': 5.0, 'dur': 4.0}]
WORDS = {
    'a': [{'start': 0.5, 'end': 2.0, 'words': [['The', 0.5, 0.7], ['cat,', 0.8, 1.0], ['sat.', 1.1, 1.4]]},
          {'start': 2.5, 'end': 4.0, 'words': [['The', 2.5, 2.7], ['cat', 2.8, 3.0], ['ran', 3.1, 3.4]]}],
    'b': [{'start': 0.2, 'end': 1.0, 'words': [['Go', 0.2, 0.4], ['now', 0.5, 0.8]]}],
}
LEAD = 1 / 30


def make(tmp_path, scenes):
    """A tiny project: scenes maps scene id to the script text of its file."""
    for d in ('timing', 'hf/compositions'):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    json.dump({'total': 9.0, 'chapters': CHAPTERS}, open(tmp_path / 'timing/timeline.json', 'w'))
    json.dump(WORDS, open(tmp_path / 'timing/words.json', 'w'))
    for sid, js in scenes.items():
        (tmp_path / f'hf/compositions/{sid}.html').write_text(f'<template><script>\n{js}\n</script></template>')
    return str(tmp_path)


def run(proj, *args):
    r = subprocess.run([sys.executable, SFX, *args, proj], capture_output=True, text=True)
    return r.stdout + r.stderr, r.returncode


def cues(tmp_path, scenes):
    out, code = run(make(tmp_path, scenes))
    assert code == 0, out
    return json.load(open(tmp_path / 'timing/sfx.json')), out


def test_word_at_end_with_chapter_offset(tmp_path):
    c, out = cues(tmp_path, {'a': "EV.sfx('pop', WORD('a', 'cat sat'));\nEV.sfx('tick', AT('a', 1, 0.25));\nEV.sfx('settle', END('a', 0.5));",
                             'b': "EV.sfx('whoosh', WORD(\"b\", \"now\", 0.1));"})
    assert out.strip() == 'sfx: 4 cues'
    got = [(x['t'], x['file'], x['db'], x['scene']) for x in c]
    assert got == [(round(0.8 + LEAD, 3), 'pop1.wav', -14, 'a'), (round(2.75 + LEAD, 3), 'tick1.wav', -12, 'a'),
                   (round(4.5 + LEAD, 3), 'settle.wav', -16, 'a'), (round(5.6 + LEAD, 3), 'whoosh1.wav', -10, 'b')]


def test_nth_and_negative_offset_and_clamp(tmp_path):
    c, _ = cues(tmp_path, {'a': "EV.sfx('pop', WORD('a', 'cat', -0.3, 1));\nEV.sfx('tick', WORD('a', 'the', -2));\nEV.sfx('tick', AT('a', 0, -5));"})
    assert [x['t'] for x in c] == [round(0 + LEAD, 3), round(2.5 + LEAD, 3)]
    assert c[1]['file'] == 'pop1.wav'


def test_rotation_in_film_order_not_file_order(tmp_path):
    c, _ = cues(tmp_path, {'a': "EV.sfx('pop', END('a', 0));\nEV.sfx('pop', AT('a', 0));\nEV.sfx('pop', AT('a', 1));",
                           'b': "EV.sfx('pop', AT('b', 0, 0.4));\nEV.sfx('whoosh', AT('b', 0, 1));\nEV.sfx('whoosh', AT('b', 0, 2));\nEV.sfx('whoosh', AT('b', 0, 3));"})
    assert [(x['t'], x['file']) for x in c if x['file'].startswith('pop')] == [
        (round(0.5 + LEAD, 3), 'pop1.wav'), (round(2.5 + LEAD, 3), 'pop2.wav'), (round(5.0 + LEAD, 3), 'pop3.wav'),
        (round(5.6 + LEAD, 3), 'pop4.wav')]
    assert [x['file'] for x in c if x['file'].startswith('whoosh')] == ['whoosh1.wav', 'whoosh2.wav', 'whoosh3.wav']


def test_explicit_gain_replaces_default(tmp_path):
    c, _ = cues(tmp_path, {'a': "EV.sfx('pop', AT('a', 0), -20);\nEV.sfx('tick', AT('a', 1), -7.5);\nEV.sfx('pop', AT('a', 1, 0.4));"})
    assert [(x['file'], x['db']) for x in c] == [('pop1.wav', -20), ('tick1.wav', -7.5), ('pop2.wav', -14)]


def test_zero_cues_writes_empty_list(tmp_path):
    c, out = cues(tmp_path, {'a': "// EV.sfx('pop', AT('a', 0));\nvar x = 1;"})
    assert c == [] and out.strip() == 'sfx: 0 cues'


def test_ffmpeg_args(tmp_path):
    proj = make(tmp_path, {'a': "EV.sfx('pop', AT('a', 0));\nEV.sfx('tick', AT('a', 1));"})
    out, code = run(proj, '--ffmpeg-args')
    assert code != 0  # needs the first input index
    r = subprocess.run([sys.executable, SFX, '--ffmpeg-args', proj, '2'], capture_output=True, text=True)
    d = json.loads(r.stdout)
    assert d['inputs'][0] == '-i' and d['inputs'][1].endswith('pop1.wav') and len(d['inputs']) == 4
    assert '[2:a]aformat' in d['filter'] and '[3:a]' in d['filter'] and 'adelay=533|533' in d['filter'] and d['filter'].endswith('[sfx]')


@pytest.mark.parametrize('js,msg', [
    ("EV.sfx('boom', AT('a', 0));", "unknown sound"),
    ("EV.sfx('pop', foo(1));", "not WORD"),
    ("EV.sfx('pop', WORD('a', 'dog'));", "not spoken"),
    ("EV.sfx('pop', WORD('a', 'cat', 0, 2));", "not spoken"),
    ("EV.sfx('pop', AT('b', 0, 0.4));", "names scene 'b'"),
    ("EV.sfx('pop', AT('a', 9));", "does not exist"),
])
def test_errors_name_scene_and_call(tmp_path, js, msg):
    out, code = run(make(tmp_path, {'a': js}))
    assert code == 1 and msg in out and "scene 'a'" in out and js[len("EV.sfx("):-2] in out


def test_rotation_deterministic_with_no_consecutive_repeats(tmp_path):
    scenes = {'a': '\n'.join(f"EV.sfx('settle', AT('a', 0, {i * 0.5}));" for i in range(8))}
    first, _ = cues(tmp_path, scenes)
    second, _ = cues(tmp_path, scenes)
    assert first == second and len(first) == 8
    files = [cue['file'] for cue in first]
    assert files == (sfx.FAMILIES['settle'] * 3)[:8]
    assert all(a != b for a, b in zip(files, files[1:]))


def test_spacing_preserves_move_cue_and_chapter_boundary(tmp_path):
    mixed, _ = cues(tmp_path, {'a': "EV.sfx('pop', AT('a', 0)); EV.sfx('mark', AT('a', 0, 0.15));"
                                  "EV.sfx('tick', END('a', 0.05));",
                               'b': "EV.sfx('pop', AT('b', 0)); EV.sfx('keys', AT('b', 0, 0.1));"})
    assert [c['file'] for c in mixed] == ['mark1.wav', 'keys1.wav']
    assert [c['t'] for c in mixed] == [0.683, 5.333]


@pytest.mark.parametrize('family', sfx.FAMILIES)
def test_family_has_distinct_short_normalized_takes(family):
    files = [Path(sfx.SOUND_DIR) / name for name in sfx.FAMILIES[family]]
    assert len(set(files)) == len(files) >= 3
    assert len({f.read_bytes() for f in files}) == len(files)
    for path in files:
        with wave.open(str(path), 'rb') as wav:
            assert wav.getnchannels() == 1 and wav.getframerate() == 48000
            assert wav.getnframes() / wav.getframerate() < 0.6


def test_mixed_cue_peak_sits_ten_db_below_narration(tmp_path):
    from array import array
    import math
    import shutil

    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        pytest.skip('ffmpeg is required to measure the audio mix')
    proj = Path(make(tmp_path, {'a': "EV.sfx('whoosh', AT('a', 0));"}))
    narration = proj / 'narration-full.wav'
    subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=250:sample_rate=48000',
                    '-af', 'volume=-14dB', '-t', '2', str(narration)], check=True)
    args = json.loads(subprocess.check_output([sys.executable, SFX, '--ffmpeg-args', str(proj), '1']))
    read_pcm = lambda *args: array('f', subprocess.check_output(
        [ffmpeg, '-v', 'error', *args, '-f', 'f32le', '-']))
    voice = read_pcm('-i', str(narration), '-ac', '2')
    mixed = read_pcm('-i', str(narration), *args['inputs'], '-filter_complex',
                     args['filter'] + ';[0:a]aformat=channel_layouts=stereo[n];'
                     '[n][sfx]amix=inputs=2:normalize=0:duration=first[mixed]', '-map', '[mixed]')
    peak = max(abs(a - b) for a, b in zip(voice, mixed))
    assert len(voice) == len(mixed)
    assert peak > 0
    assert 20 * math.log10(max(map(abs, voice)) / peak) >= 10


def test_chimes_do_not_exceed_the_original_settle_loudness(tmp_path):
    script = '\n'.join(f"EV.sfx('{family}', AT('a', 0, {i * 0.5}));"
                       for i, family in enumerate(['settle'] * 3 + ['confirm'] * 3))
    mixed, _ = cues(tmp_path, {'a': script})

    def levels(cue):
        pcm, _, _ = sfx.pcm16(os.path.join(sfx.SOUND_DIR, cue['file']))
        gain = 10 ** (cue['db'] / 20)
        return max(map(abs, pcm)) * gain, sum(x*x for x in pcm) / len(pcm) * gain**2

    ceiling = levels(mixed[0])
    assert mixed[0]['file'] == 'settle.wav' and len(mixed) == 6
    assert all(all(actual <= cap for actual, cap in zip(levels(cue), ceiling)) for cue in mixed[1:])
