import json, math, os, re, subprocess, sys

import pytest

HF_BUILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'hf_build.py')

CHAPTERS = [
    {'id': 'a', 'name': 'Alpha', 'kick': 'Kick A', 'section': 'One', 'start': 0.0, 'dur': 3.0},
    {'id': 'b', 'name': 'Beta', 'kick': 'Kick B', 'section': 'One', 'start': 3.0, 'dur': 3.4},
    {'id': 'c', 'name': 'Gamma', 'kick': 'Kick C', 'section': 'Two', 'start': 6.4, 'dur': 3.1},
]
TOTAL = 9.5
CAPTIONS = {'a': [[0.5, 2.0, 'Hello there']], 'b': [[0.5, 1.5, 'First b'], [2.0, 3.0, 'Second b']], 'c': []}


def build(proj, *args):
    r = subprocess.run([sys.executable, HF_BUILD, proj, *args], capture_output=True, text=True)
    return r.stdout, r.stderr, r.returncode


def write_timing(proj, chapters=CHAPTERS, total=TOTAL, captions=CAPTIONS):
    json.dump({'total': total, 'chapters': chapters}, open(f'{proj}/timing/timeline.json', 'w'))
    json.dump(captions, open(f'{proj}/timing/captions.json', 'w'))
    json.dump({c['id']: [{'start': 0.5, 'end': 2.0, 'words': [['hello', 0.5, 0.9]]}] for c in chapters},
              open(f'{proj}/timing/words.json', 'w'))


@pytest.fixture
def proj(tmp_path):
    p = tmp_path / 'hfp'
    (p / 'timing').mkdir(parents=True)
    nar = {'mast': 'The Mast', 'scenes': [{'id': c['id'], 'name': c['name'], 'kick': c['kick'], 'section': c['section'],
                                           'lines': [{'say': 'hello', 'show': 'Hello'}]} for c in CHAPTERS]}
    json.dump(nar, open(p / 'narration.json', 'w'))
    write_timing(str(p))
    out, err, code = build(str(p))
    assert code == 0, out + err
    return str(p)


def keys(proj):
    out, err, code = build(proj, '--keys')
    assert code == 0, err
    return dict(l.split() for l in out.splitlines())


def clips(doc):
    """{id: {attribute: value}} for every element carrying data-start."""
    return {m.group(1): dict(re.findall(r'data-(start|duration)="([^"]*)"', m.group(0)))
            for m in re.finditer(r'<[^>]*\bid="([^"]+)"[^>]*\bdata-start="[^"]*"[^>]*>', doc)}


def test_scene_hosts_match_timeline(proj):
    idx = open(f'{proj}/hf/index.html').read()
    c = clips(idx)
    for ch in CHAPTERS:
        assert float(c[ch['id']]['start']) == ch['start'] and float(c[ch['id']]['duration']) == ch['dur']
        assert f'data-composition-src="compositions/{ch["id"]}.html"' in idx
    assert float(c['frame']['duration']) == TOTAL and float(c['subs']['duration']) == TOTAL


def test_frame_has_one_kick_clip_per_chapter_and_one_clock_clip_per_second(proj):
    doc = open(f'{proj}/hf/compositions/frame.html').read()
    c = clips(doc)
    for ch in CHAPTERS:
        assert float(c[f'fr-k-{ch["id"]}']['start']) == ch['start'] and float(c[f'fr-k-{ch["id"]}']['duration']) == ch['dur']
        assert re.search(rf'id="fr-k-{ch["id"]}"[^>]*>{ch["kick"]}</p>', doc)
    assert 'The Mast' in doc
    clock = sorted((k for k in c if re.fullmatch(r'fr-c\d+', k)), key=lambda k: int(k[4:]))
    assert len(clock) == math.ceil(TOTAL) == 10
    assert [float(c[k]['start']) for k in clock] == list(range(10))
    assert float(c['fr-c9']['duration']) == 0.5


def test_subs_has_one_clip_per_caption_at_chapter_start_plus_caption_start(proj):
    c = clips(open(f'{proj}/hf/compositions/subs.html').read())
    ids = {k for k in c if re.fullmatch(r'cap-[a-z]+-\d+', k)}
    assert ids == {'cap-a-0', 'cap-b-0', 'cap-b-1'}
    assert float(c['cap-a-0']['start']) == 0.5 and float(c['cap-a-0']['duration']) == 1.5
    assert float(c['cap-b-0']['start']) == 3.5 and float(c['cap-b-1']['start']) == 5.0
    assert float(c['cap-b-1']['duration']) == 1.0


def test_existing_scene_file_is_never_overwritten_and_missing_one_gets_skeleton(proj):
    comp = f'{proj}/hf/compositions'
    skeleton = open(f'{comp}/a.html').read()
    assert 'data-composition-id="a"' in skeleton and 'window.__timelines["a"]' in skeleton and 'id="a-head"' in skeleton
    open(f'{comp}/a.html', 'w').write('MINE')
    os.remove(f'{comp}/b.html')
    out, _, code = build(proj)
    assert code == 0 and 'new scene skeletons: b' in out
    assert open(f'{comp}/a.html').read() == 'MINE'
    assert 'data-composition-id="b"' in open(f'{comp}/b.html').read()
    assert 'data-composition-id="c"' in open(f'{comp}/c.html').read()


def test_keys_one_per_chapter_in_hex(proj):
    k = keys(proj)
    assert list(k) == ['a', 'b', 'c'] and all(re.fullmatch(r'[0-9a-f]{16}', v) for v in k.values())
    assert keys(proj) == k


def overlay_keys(proj, enc='-crf 16'):
    out, err, code = build(proj, '--overlay-keys', enc)
    assert code == 0, err
    return dict(l.split() for l in out.splitlines())


def test_caption_edit_changes_no_render_key_and_only_that_chapters_overlay_key(proj):
    before, obefore = keys(proj), overlay_keys(proj)
    caps = {**CAPTIONS, 'b': [[0.5, 1.5, 'First b changed'], [2.0, 3.0, 'Second b']]}
    json.dump(caps, open(f'{proj}/timing/captions.json', 'w'))
    assert keys(proj) == before
    after = overlay_keys(proj)
    assert after['b'] != obefore['b'] and after['a'] == obefore['a'] and after['c'] == obefore['c']


def test_one_chapters_length_changes_only_its_render_key(proj):
    before, obefore = keys(proj), overlay_keys(proj)
    chapters = [dict(c) for c in CHAPTERS]
    chapters[1]['dur'] = 3.5
    chapters[2]['start'] = 6.5
    write_timing(proj, chapters, total=9.6)
    after = keys(proj)
    assert after['b'] != before['b'] and after['a'] == before['a'] and after['c'] == before['c']
    oafter = overlay_keys(proj)  # the timeline bar moved in every chapter: every overlaid copy is burned again
    assert all(oafter[i] != obefore[i] for i in obefore)


def test_words_edit_changes_only_its_render_key(proj):
    before = keys(proj)
    words = json.load(open(f'{proj}/timing/words.json'))
    words['a'][0]['words'][0][1] = 0.6
    json.dump(words, open(f'{proj}/timing/words.json', 'w'))
    after = keys(proj)
    assert after['a'] != before['a'] and after['b'] == before['b'] and after['c'] == before['c']


def test_carry_page_and_key_follow_the_previous_chapters_timing(proj):
    with open(f'{proj}/hf/compositions/b.html', 'a') as f:
        f.write('<div data-ev-carry="a"></div>')
    before = keys(proj)
    words = json.load(open(f'{proj}/timing/words.json'))
    words['a'][0]['words'][0][1] = 0.65
    json.dump(words, open(f'{proj}/timing/words.json', 'w'))
    after = keys(proj)
    assert before['a'] != after['a'] and before['b'] != after['b'] and before['c'] == after['c']
    out, err, rc = build(proj)
    assert rc == 0, out + err
    page = open(f'{proj}/hf-cache/page/b/index.html').read()
    timing = json.loads(re.search(r'window\.EV = (.*);', page)[1])
    assert timing['words']['a'][0]['words'][0][1] == 0.65
    assert timing['last']['a'] == 89 / 30
    assert 'compositions/a.html' not in page


def test_renames_of_mast_kick_name_and_section_change_no_render_key(proj):
    before = keys(proj)
    nar = json.load(open(f'{proj}/narration.json'))
    nar['mast'] = 'Another Mast'
    json.dump(nar, open(f'{proj}/narration.json', 'w'))
    write_timing(proj, [{**c, 'kick': c['kick'] + '!', 'name': c['name'] + '!', 'section': 'Renamed'} for c in CHAPTERS])
    assert keys(proj) == before


def test_render_key_ignores_encoder_but_overlay_key_does_not(proj):
    assert overlay_keys(proj, '-crf 16') != overlay_keys(proj, '-crf 28')
    out, _, _ = build(proj, '--keys')
    env = dict(os.environ, FPS='60')
    r = subprocess.run([sys.executable, HF_BUILD, proj, '--keys'], capture_output=True, text=True, env=env)
    assert r.stdout != out  # FPS is in the render key


def test_scene_asset_is_in_its_key(proj):
    os.makedirs(f'{proj}/hf/assets/figures', exist_ok=True)
    open(f'{proj}/hf/assets/figures/f.png', 'wb').write(b'one')
    with open(f'{proj}/hf/compositions/a.html', 'a') as f:
        f.write('<img src="assets/figures/f.png">\n')
    before = keys(proj)
    open(f'{proj}/hf/assets/figures/f.png', 'wb').write(b'two')
    after = keys(proj)
    assert after['a'] != before['a'] and after['b'] == before['b'] and after['c'] == before['c']


def test_render_page_has_no_overlay_and_index_keeps_it(proj):
    idx = open(f'{proj}/hf/index.html').read()
    assert 'compositions/frame.html' in idx and 'compositions/subs.html' in idx
    for ch in CHAPTERS:
        page = open(f'{proj}/hf-cache/page/{ch["id"]}/index.html').read()
        assert 'compositions/frame.html' not in page and 'compositions/subs.html' not in page
        assert f'data-composition-src="compositions/{ch["id"]}.html"' in page
        assert all(f'compositions/{o["id"]}.html' not in page for o in CHAPTERS if o['id'] != ch['id'])
        for n in ('compositions', 'assets', 'hyperframes.json', 'meta.json'):
            assert os.readlink(f'{proj}/hf-cache/page/{ch["id"]}/{n}') == f'../../../hf/{n}'
    assert not os.path.exists(f'{proj}/hf/render.html')


def ass_events(proj):
    """[(layer, start s, end s, text)] from hf/overlay.ass."""
    t = lambda v: (lambda h, m, x: int(h) * 3600 + int(m) * 60 + float(x))(*v.split(':'))
    out = []
    for line in open(f'{proj}/hf/overlay.ass').read().splitlines():
        if line.startswith('Dialogue:'):
            f = line[len('Dialogue: '):].split(',', 9)
            out.append((int(f[0]), t(f[1]), t(f[2]), f[9]))
    return out


def test_overlay_ass_has_the_frame_and_subtitles_at_film_times(proj):
    doc = open(f'{proj}/hf/overlay.ass').read()
    assert 'PlayResX: 1920' in doc and 'PlayResY: 1080' in doc and 'Kerning: yes' in doc
    ev = ass_events(proj)
    kicks = [(a, b, txt) for _, a, b, txt in ev if r'\fnEV Franklin 700' in txt]
    assert [(a, b) for a, b, _ in kicks] == [(c['start'], round(c['start'] + c['dur'], 2)) for c in CHAPTERS]
    assert [txt.rsplit('}', 1)[1] for _, _, txt in kicks] == ['KICK A', 'KICK B', 'KICK C']
    assert all(r'\pos(140,' in txt for _, _, txt in kicks)
    assert any(r'\an9' in t and t.endswith('}THE MAST') and r'\pos(1780,' in t for _, _, _, t in ev)
    clock = [(a, b, t.rsplit('}', 1)[1]) for _, a, b, t in ev if r'\fnEV Mono 400' in t]
    assert len(clock) == math.ceil(TOTAL) == 10 and clock[0] == (0, 1, '0:00 / 0:09') and clock[-1] == (9, 9.5, '0:09 / 0:09')
    subs = [(a, b, t.rsplit('}', 1)[1]) for layer, a, b, t in ev if layer == 7]
    assert subs == [(0.5, 2.0, 'Hello there'), (3.5, 4.5, 'First b'), (5.0, 6.0, 'Second b')]
    dot = [t for _, a, b, t in ev if r'\move(' in t]
    assert len(dot) == 1 and r'\move(134.00,1040,1614.00,1040,0,9500)' in dot[0]
    fills = [(a, b, t) for layer, a, b, t in ev if layer == 1]  # one growing fill per section, over the section's span
    assert [(a, b) for a, b, _ in fills] == [(0, 6.4), (6.4, 9.5)] and all(r'\t(0,' in t and r'\clip(' in t for *_, t in fills)


def test_overlay_two_line_caption_moves_the_bold_half(proj):
    text = 'This caption is long enough that it has to be split into two lines on the screen'
    write_timing(proj, captions={'a': [[0.5, 2.9, text]], 'b': [], 'c': []})
    out, err, code = build(proj)
    assert code == 0, out + err
    subs = [(a, b, t) for layer, a, b, t in ass_events(proj) if layer == 7]
    assert len(subs) == 4  # two lines, each before and after the switch
    first = [s for s in subs if s[2].endswith('}This caption is long enough that it has')]
    assert [r'\fnEV Newsreader 600' in t for _, _, t in first] == [True, False]
    assert first[0][0] == 0.5 and first[0][1] == first[1][0] and first[1][1] == 2.9
    second = [s for s in subs if s not in first]
    assert [r'\fnEV Newsreader 600' in t for _, _, t in second] == [False, True]
    assert all(r'\alpha&HFF&\fscx96' in t for a, _, t in subs if a == 0.5)  # entrance on the first piece only
    assert not any(r'\alpha&HFF&\fscx96' in t for a, _, t in subs if a != 0.5)


def test_overlay_escapes_braces_and_backslashes(proj):
    write_timing(proj, captions={'a': [[0.5, 2.0, r'a {b} c\N d']], 'b': [], 'c': []})
    out, err, code = build(proj)
    assert code == 0, out + err
    sub = [t for layer, _, _, t in ass_events(proj) if layer == 7][0]
    assert sub.endswith('}a (b) c\\⁠N d')


def test_scene_file_edit_changes_only_its_key(proj):
    before = keys(proj)
    with open(f'{proj}/hf/compositions/c.html', 'a') as f:
        f.write('<!-- edited -->\n')
    after = keys(proj)
    assert after['c'] != before['c'] and after['a'] == before['a'] and after['b'] == before['b']


def test_grain_texture_and_sfx_noop(proj):
    idx = open(f'{proj}/hf/index.html').read()
    assert os.path.getsize(f'{proj}/hf/assets/grain.png') > 0
    assert '#paper::after{content:"";position:absolute;inset:0;background:url(assets/grain.png);opacity:.07;mix-blend-mode:multiply}' in idx
    assert '#paper::before{' in idx and '--lift:' in idx and '--flat:' in idx
    assert 'EV.sfx = function () {};' in idx


def test_grain_is_in_the_render_key(proj):
    before = keys(proj)
    with open(f'{proj}/hf/assets/grain.png', 'ab') as f:
        f.write(b'x')
    assert all(keys(proj)[k] != v for k, v in before.items())


def test_short_section_labels_do_not_overlap(proj):
    # a 1 s section on a long film is narrower than its label: the next label moves right instead of overlapping
    chs = [{'id': 'a', 'name': 'Alpha', 'kick': 'K', 'section': 'The letter', 'start': 0.0, 'dur': 1.0},
           {'id': 'b', 'name': 'Beta', 'kick': 'K', 'section': 'The gap', 'start': 1.0, 'dur': 3.0},
           {'id': 'c', 'name': 'Gamma', 'kick': 'K', 'section': 'Other views', 'start': 4.0, 'dur': 60.0}]
    write_timing(proj, chs, 64.0, {c['id']: [] for c in chs})
    out, err, code = build(proj)
    assert code == 0, out + err
    fr = open(f'{proj}/hf/compositions/frame.html').read()
    left = {j: float(re.search(rf'id="fr-n{j}-now"[^>]*left:([\d.]+)px', fr).group(1)) for j in range(3)}
    assert left[1] >= left[0] + len('The letter') * 15.5
    assert left[2] >= left[1] + len('The gap') * 15.5
