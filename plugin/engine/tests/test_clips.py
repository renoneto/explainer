import json, os, time
from clips import clip_key, prepare

key_of = lambda s: clip_key('m', 'v', 0.8, s)


def build(proj, scenes):
    """Write a voiced clip for every line: wav bytes name the text, words.json holds the text's words."""
    for sid, lines in scenes.items():
        os.makedirs(f'{proj}/audio/{sid}', exist_ok=True)
        for n, t in enumerate(lines):
            b = f'{proj}/audio/{sid}/{n:02d}'
            open(b + '.wav', 'wb').write(t.encode())
            open(b + '.key', 'w').write(key_of(t))
            json.dump({'key': key_of(t) + '|w', 'words': [[x, 0, 1] for x in t.split()]}, open(b + '.words.json', 'w'))


def scenes_of(d):
    return [{'id': k, 'lines': [{'say': t} for t in v]} for k, v in d.items()]


def wav(proj, sid, n):
    return open(f'{proj}/audio/{sid}/{n:02d}.wav', 'rb').read().decode()


def test_drop_middle_line(tmp_path):
    p = str(tmp_path)
    build(p, {'a': ['one', 'two', 'three']})
    assert prepare(p, scenes_of({'a': ['one', 'three']}), key_of) == []
    assert wav(p, 'a', 1) == 'three'
    assert json.load(open(f'{p}/audio/a/01.words.json'))['words'][0][0] == 'three'
    assert open(f'{p}/audio/a/01.key').read() == key_of('three')
    assert sorted(os.listdir(f'{p}/audio/a')) == ['00.key', '00.wav', '00.words.json', '01.key', '01.wav', '01.words.json']


def test_insert_line(tmp_path):
    p = str(tmp_path)
    build(p, {'a': ['one', 'two']})
    todo = prepare(p, scenes_of({'a': ['one', 'new', 'two']}), key_of)
    assert todo == [('a', 1, 'new')]
    assert wav(p, 'a', 2) == 'two'
    assert json.load(open(f'{p}/audio/a/02.words.json'))['words'][0][0] == 'two'
    assert not os.path.exists(f'{p}/audio/a/01.words.json')


def test_swap_lines(tmp_path):
    p = str(tmp_path)
    build(p, {'a': ['one', 'two']})
    assert prepare(p, scenes_of({'a': ['two', 'one']}), key_of) == []
    assert (wav(p, 'a', 0), wav(p, 'a', 1)) == ('two', 'one')


def test_identical_lines_share_a_clip(tmp_path):
    p = str(tmp_path)
    build(p, {'a': ['same', 'other']})
    assert prepare(p, scenes_of({'a': ['same', 'same']}), key_of) == []
    assert (wav(p, 'a', 0), wav(p, 'a', 1)) == ('same', 'same')
    assert os.path.exists(f'{p}/audio/a/01.words.json')


def test_changed_text_is_voiced_and_loses_stale_words(tmp_path):
    p = str(tmp_path)
    build(p, {'a': ['one', 'two']})
    assert prepare(p, scenes_of({'a': ['one', 'changed']}), key_of) == [('a', 1, 'changed')]
    assert not os.path.exists(f'{p}/audio/a/01.words.json')


def test_unchanged_touches_nothing(tmp_path):
    p = str(tmp_path)
    build(p, {'a': ['one', 'two']})
    files = [f'{p}/audio/a/{f}' for f in os.listdir(f'{p}/audio/a')]
    old = time.time() - 1000
    for f in files:
        os.utime(f, (old, old))
    assert prepare(p, scenes_of({'a': ['one', 'two']}), key_of) == []
    assert all(os.path.getmtime(f) == old for f in files)


def test_pool_removed(tmp_path):
    p = str(tmp_path)
    build(p, {'a': ['one', 'two']})
    prepare(p, scenes_of({'a': ['two', 'one']}), key_of)
    assert not os.path.exists(f'{p}/audio/.pool')
