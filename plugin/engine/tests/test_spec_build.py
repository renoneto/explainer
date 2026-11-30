"""Spec-first scenes: check_spec.py (validator) and spec_build.py (generator), on a public made-up film in fixtures/spec."""
import copy, json, os, re, shutil, struct, subprocess, sys, zlib
import pytest
from conftest import HERE, TOOLS

import check_spec, spec_beats, spec_build, sfx
from check_anchors import find_anchors, occurrences
from probe_scenes import fixed_beats, screen_text as probe_text

FIX = f'{HERE}/fixtures/spec'
SCENES = ['compound', 'habits', 'fees', 'plan']
SHORT_FIX = f'{HERE}/fixtures/short-agent'
SHORT_TEMPLATES = [
    ('message', 'ask', 'items', 'text', 120, 'bubble.0'),
    ('timeline', 'work', 'items', 'title', 40, 'item.0'),
    ('tree', 'work', 'items', 'path', 48, 'node.0'),
    ('diff', 'change', 'lines', 'text', 64, 'line.0'),
    ('tests', 'verify', 'rows', 'name', 40, 'row.0'),
]


def synth_timing(p, step=0.36):
    """Synthetic word times and subtitles so fixtures can be built and sampled without voicing."""
    nar = json.load(open(f'{p}/narration.json'))
    words, captions, chapters, start = {}, {}, [], 0.0
    for s in nar['scenes']:
        t, lines = 0.3, []
        for ln in s['lines']:
            ws = []
            for w in ln['say'].split():
                ws.append([w, round(t, 2), round(t + step - 0.04, 2)])
                t += step
            lines.append({'start': ws[0][1], 'end': ws[-1][2], 'words': ws})
            t += 0.6
        words[s['id']] = lines
        captions[s['id']] = [[w['start'], w['end'], ln['show']]
                             for w, ln in zip(lines, s['lines']) if ln.get('show')]
        chapters.append({'id': s['id'], 'name': s.get('name', s['id']), 'kick': s.get('name', ''),
                         'section': s.get('section', ''), 'start': round(start, 2), 'dur': round(t, 2)})
        start += t
    os.makedirs(f'{p}/timing', exist_ok=True)
    json.dump(words, open(f'{p}/timing/words.json', 'w'))
    json.dump(captions, open(f'{p}/timing/captions.json', 'w'))
    json.dump({'total': round(start, 2), 'chapters': chapters}, open(f'{p}/timing/timeline.json', 'w'))


@pytest.fixture
def proj(tmp_path):
    p = tmp_path / 'film'
    shutil.copytree(FIX, p)
    (p / 'hf' / 'compositions').mkdir(parents=True)
    synth_timing(str(p))
    return str(p)


def spec(p, sid):
    return json.load(open(f'{p}/specs/{sid}.json'))


def put(p, sid, s):
    json.dump(s, open(f'{p}/specs/{sid}.json', 'w'))


def errors(p, sid=None):
    return check_spec.check(p, [sid] if sid else None)[0]


def build(p, *sids):
    r = subprocess.run([sys.executable, f'{TOOLS}/spec_build.py', p, *sids], capture_output=True, text=True)
    return r.stdout + r.stderr, r.returncode


def tool(name, p):
    r = subprocess.run([sys.executable, f'{TOOLS}/{name}', p], capture_output=True, text=True)
    return r.stdout + r.stderr, r.returncode


# ------------------------------------------------------------------------------------------------ validator

def test_good_specs_pass(proj):
    assert errors(proj) == []


def test_palette_matches_hf_build():
    import hf_build
    assert spec_beats.PAL == {k: v for k, v in hf_build.PAL.items() if k in spec_beats.PAL}
    assert set(spec_beats.PAL) <= set(hf_build.PAL)


def test_anchor_not_in_its_line_names_the_beat(proj):
    s = spec(proj, 'compound')
    s['beats'][1]['reveal'][0]['at'] = 'ninety dollars'
    put(proj, 'compound', s)
    errs = errors(proj, 'compound')
    assert errs and any('beat 1' in e and 'ninety dollars' in e for e in errs), errs


def test_anchor_from_another_line_fails(proj):
    s = spec(proj, 'compound')
    s['beats'][0]['reveal'][0]['at'] = 'after one year'  # spoken, but on line 1
    put(proj, 'compound', s)
    assert any('beat 0' in e for e in errors(proj, 'compound'))


def test_unsourced_number_names_the_beat(proj):
    s = spec(proj, 'compound')
    s['beats'][0]['slots']['caption'] = 'at 9% a year'
    put(proj, 'compound', s)
    errs = errors(proj, 'compound')
    assert any('9' in e and 'beat 0' in e for e in errs), errs


@pytest.mark.parametrize('source, shown, accepted', [
    ('branch-3.5', '3.5', True),
    ('branch2-3.5', '3.5', True),
    ('branch-3.5', '-3.5', False),
    (' -3.5', '-3.5', True),
    ('(-3.5', '-3.5', True),
    ('= -3.5', '-3.5', True),
    (' -3.5', '3.5', False),
    ('(-3.5', '3.5', False),
    ('= -3.5', '3.5', False),
])
def test_source_number_sign_in_list(tmp_path, source, shown, accepted):
    (tmp_path / 'source.txt').write_text(source)
    (tmp_path / 'narration.json').write_text(json.dumps({
        'source': 'source.txt',
        'scenes': [{'id': 'merge', 'lines': [
            {'say': 'Check the merge conflicts.', 'show': 'Check the merge conflicts.'},
        ]}],
    }))
    (tmp_path / 'specs').mkdir()
    put(tmp_path, 'merge', {
        'scene': 'merge', 'headline': 'Check the merge conflicts',
        'beats': [{'line': 0, 'template': 'list',
                   'slots': {'items': [{'text': f'{shown}: merge conflicts'}]}}],
    })
    out, code = tool('check_spec.py', str(tmp_path))
    if accepted:
        assert code == 0, out
        assert out == '0 spec errors\n'
    else:
        assert code == 1, out
        assert f'{shown} is on screen ("{shown}: merge conflicts") but in neither the script nor the source' in out


def test_bad_icon_names_the_beat(proj):
    s = spec(proj, 'compound')
    s['beats'][0]['slots']['icon'] = 'no-such-icon-xyz'
    put(proj, 'compound', s)
    errs = errors(proj, 'compound')
    assert any('beat 0' in e and 'no-such-icon-xyz' in e for e in errs), errs


def test_unknown_slot_names_the_beat(proj):
    s = spec(proj, 'compound')
    s['beats'][0]['slots']['subtitle'] = 'hi'
    put(proj, 'compound', s)
    errs = errors(proj, 'compound')
    assert any('beat 0' in e and 'subtitle' in e for e in errs), errs


def test_unknown_template_and_tone_fail(proj):
    s = spec(proj, 'compound')
    s['beats'][0]['template'] = 'piechart'
    s['beats'][1]['slots']['tone'] = 'purple'
    put(proj, 'compound', s)
    errs = errors(proj, 'compound')
    assert any('beat 0' in e and 'piechart' in e for e in errs), errs
    assert any('beat 1' in e and 'purple' in e for e in errs), errs


def test_slot_too_long_fails(proj):
    s = spec(proj, 'compound')
    s['beats'][0]['slots']['caption'] = 'word ' * 60
    put(proj, 'compound', s)
    assert any('beat 0' in e and 'caption' in e for e in errors(proj, 'compound'))


def test_line_without_beat_fails(proj):
    s = spec(proj, 'compound')
    s['beats'] = [b for b in s['beats'] if b['line'] != 6]
    put(proj, 'compound', s)
    assert any('line 6' in e and 'no beat' in e for e in errors(proj, 'compound'))


def test_html_beat_with_unprefixed_id_or_script_fails(proj):
    s = spec(proj, 'plan')
    b = next(b for b in s['beats'] if b.get('template') == 'html')
    good = b['html']
    b['html'] = good.replace('id="plan-', 'id="x-', 1)
    put(proj, 'plan', s)
    assert any('beat' in e and 'x-' in e for e in errors(proj, 'plan'))
    b['html'] = good + '<script>alert(1)</script>'
    put(proj, 'plan', s)
    assert errors(proj, 'plan')


# ------------------------------------------------------------------------------------------------ generator

def test_build_output_contract(proj):
    out, code = build(proj)
    assert code == 0, out
    words = json.load(open(f'{proj}/timing/words.json'))
    for sid in SCENES:
        doc = open(f'{proj}/hf/compositions/{sid}.html').read()
        assert spec_build.MARK in doc
        for i in re.findall(r'(?<![\w-])id="([^"]+)"', doc):
            assert i == 'root' or i.startswith(f'{sid}-'), i
        for c in re.findall(r'class="([^"]+)"', doc):
            for k in c.split():
                assert k.startswith(f'{sid}-') or k.startswith('ev-'), k
        assert fixed_beats(doc) == [], sid
        anchors = find_anchors(doc)[0]
        assert len(anchors) >= 4, sid
        for a_sid, phrase, nth in [(a[0], a[1], a[2]) for a in anchors]:
            assert a_sid == sid
            assert occurrences(words, sid, phrase), phrase
        assert 'EV.sfx(' in doc and 'EV.head(' in doc and 'tl.from(' not in doc
        assert f'window.__timelines["{sid}"]' in doc


def test_word_anchor_lands_on_the_beats_line(proj):
    """'interest' is spoken on several lines; nth must pick the beat's own line."""
    words = json.load(open(f'{proj}/timing/words.json'))
    s = spec(proj, 'compound')
    s['beats'][2]['reveal'][0]['at'] = 'interest'
    put(proj, 'compound', s)
    out, code = build(proj, 'compound')
    assert code == 0, out
    doc = open(f'{proj}/hf/compositions/compound.html').read()
    hits = [a for a in find_anchors(doc)[0] if a[1] == 'interest']
    assert hits
    for _, phrase, nth in [(a[0], a[1], a[2]) for a in hits]:
        lines = occurrences(words, 'compound', phrase)
        assert lines[nth or 0] == 2, (nth, lines)


def test_checks_pass_on_the_built_film(proj):
    out, code = build(proj)
    assert code == 0, out
    out, code = tool('probe_scenes.py', proj)
    assert code == 0 and '0 problems' in out, out
    out, code = tool('check_anchors.py', proj)
    assert code == 0, out
    cues = sfx.collect(proj)
    assert len(cues) >= 10
    assert {c['scene'] for c in cues} == set(SCENES)


def test_refuses_to_overwrite_a_hand_written_scene(proj):
    open(f'{proj}/hf/compositions/compound.html', 'w').write('<template>by hand</template>')
    out, code = build(proj, 'compound')
    assert code != 0 and 'by hand' in out
    assert open(f'{proj}/hf/compositions/compound.html').read() == '<template>by hand</template>'


def test_spec_errors_write_nothing(proj):
    s = spec(proj, 'compound')
    s['beats'][0]['slots']['icon'] = 'no-such-icon-xyz'
    put(proj, 'compound', s)
    out, code = build(proj)
    assert code != 0 and 'nothing written' in out
    assert os.listdir(f'{proj}/hf/compositions') == []


# ------------------------------------------------------------------------------------------------ edge values

def test_empty_slot_values_fail_cleanly(proj):
    s = spec(proj, 'compound')
    s['beats'][0]['slots']['value'] = ''
    s['beats'][2]['slots']['nodes'] = []
    put(proj, 'compound', s)
    errs = errors(proj, 'compound')
    assert any('beat 0' in e for e in errs) and any('beat 2' in e for e in errs), errs


def test_huge_values_are_rejected_not_drawn_tiny(proj):
    s = spec(proj, 'plan')
    b = next(b for b in s['beats'] if b.get('template') == 'cards')
    b['slots']['items'] = b['slots']['items'] * 10
    b['slots']['items'][0] = dict(b['slots']['items'][0], title='x' * 5000)
    put(proj, 'plan', s)
    errs = errors(proj, 'plan')
    assert errs and all('Traceback' not in e for e in errs)


def test_unicode_values_build_and_keep_text_size(proj):
    s = spec(proj, 'habits')
    b = next(b for b in s['beats'] if b.get('template') == 'split')
    b['slots']['left']['text'] = 'naïve café — 日本語 ✓'
    put(proj, 'habits', s)
    assert errors(proj, 'habits') == []
    out, code = build(proj, 'habits')
    assert code == 0, out
    doc = open(f'{proj}/hf/compositions/habits.html').read()
    assert 'naïve café — 日本語 ✓' in doc
    sizes = [int(x) for x in re.findall(r'font-size:(\d+)px', doc)]
    assert sizes and min(sizes) >= spec_beats.MIN_PX


def test_html_special_characters_are_escaped(proj):
    s = spec(proj, 'habits')
    b = next(b for b in s['beats'] if b.get('template') == 'split')
    b['slots']['left']['text'] = 'a <b> & "c"'
    put(proj, 'habits', s)
    out, code = build(proj, 'habits')
    assert code == 0, out
    doc = open(f'{proj}/hf/compositions/habits.html').read()
    assert 'a &lt;b&gt; &amp;' in doc


def _png(path, w=40, h=30):
    raw = b''.join(b'\0' + b'\xcc\xcc\xcc' * w for _ in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def test_figure_needs_a_real_file(proj):
    s = spec(proj, 'plan')
    i = next(k for k, b in enumerate(s['beats']) if b.get('template') == 'html')
    s['beats'][i] = {'line': s['beats'][i]['line'], 'template': 'figure', 'exit_prev': 'blur',
                     'slots': {'src': 'figures/chart.png', 'pill': 'a chart'}}
    put(proj, 'plan', s)
    assert any('chart.png' in e for e in errors(proj, 'plan'))
    os.makedirs(f'{proj}/figures')
    _png(f'{proj}/figures/chart.png')
    assert errors(proj, 'plan') == []
    out, code = build(proj, 'plan')
    assert code == 0, out
    assert os.path.exists(f'{proj}/hf/assets/figures/chart.png')


@pytest.fixture
def short_proj(tmp_path):
    p = tmp_path / 'short-agent'
    shutil.copytree(SHORT_FIX, p, ignore=shutil.ignore_patterns('stills'))
    (p / 'hf' / 'compositions').mkdir(parents=True)
    synth_timing(str(p), step=0.46)
    return str(p)


def short_beat(p, sid, tpl):
    s = spec(p, sid)
    return s, next(b for b in s['beats'] if b['template'] == tpl)


def test_short_fixture_checks_and_builds(short_proj):
    for name in ('check_script.py', 'check_spec.py', 'hf_build.py', 'spec_build.py', 'check_anchors.py', 'probe_scenes.py'):
        out, code = tool(name, short_proj)
        assert code == 0, (name, out)
    assert {cue['scene'] for cue in sfx.collect(short_proj)} == {'ask', 'work', 'change', 'verify'}


@pytest.mark.parametrize('tpl,sid,slot,key,limit,part', SHORT_TEMPLATES)
def test_short_template_parts_reveal_and_sound(short_proj, tpl, sid, slot, key, limit, part):
    s, beat = short_beat(short_proj, sid, tpl)
    nar = json.load(open(f'{short_proj}/narration.json'))
    plan = spec_build.Plan(s, nar, sid, proj=short_proj, first=True)
    b = plan.beats[s['beats'].index(beat)]
    assert part in b.explicit
    assert b.built.parts[part].sfx
    out, code = build(short_proj, sid)
    assert code == 0, out
    doc = open(f'{short_proj}/hf/compositions/{sid}.html').read()
    assert f'id="{b.built.parts[part].id}"' in doc
    assert fixed_beats(doc) == []
    assert min(map(int, re.findall(r'font-size:(\d+)px', doc))) >= 28


@pytest.mark.parametrize('tpl,sid,slot,key,limit,part', SHORT_TEMPLATES)
def test_short_template_rejects_bad_slots_and_parts(short_proj, tpl, sid, slot, key, limit, part):
    s, beat = short_beat(short_proj, sid, tpl)
    entry = beat['slots'][slot][0]
    original = entry[key]
    entry[key] = 'x' * (limit + 1)
    put(short_proj, sid, s)
    assert any(f'{slot}[0]' in e and f'limit is {limit}' in e for e in errors(short_proj, sid))
    entry[key] = original
    misspelled = 'oops.' + part
    for field, move in [('reveal', {'part': misspelled}), ('emphasis', {'do': 'ring', 'target': misspelled})]:
        original = beat.get(field, [])
        beat[field] = original + [dict(move, at={'line': beat['line']})]
        put(short_proj, sid, s)
        assert any(misspelled in e and part in e for e in errors(short_proj, sid))
        beat[field] = original


@pytest.mark.parametrize('tpl,sid,slot,key,limit,part', SHORT_TEMPLATES)
def test_short_template_escapes_content(short_proj, tpl, sid, slot, key, limit, part):
    s, beat = short_beat(short_proj, sid, tpl)
    injection = '<script> " onload="bad\''
    beat['slots'][slot][0][key] = injection
    if tpl == 'diff':
        beat['slots']['path'] = injection
    put(short_proj, sid, s)
    out, code = build(short_proj, sid)
    assert code == 0, out
    doc = open(f'{short_proj}/hf/compositions/{sid}.html').read()
    assert injection not in doc
    assert doc.count(spec_beats.E(injection)) == (2 if tpl == 'diff' else 1)
    assert all(i == 'root' or i.startswith(f'{sid}-') for i in re.findall(r'(?<![\w-])id="([^"]+)"', doc))


@pytest.mark.parametrize('tpl,sid,slot,key', [('diff', 'change', 'lines', 'text'), ('tree', 'work', 'items', 'path')])
def test_short_code_and_paths_require_sourced_numbers(short_proj, tpl, sid, slot, key):
    s, beat = short_beat(short_proj, sid, tpl)
    beat['slots'][slot][0][key] = 'modes-v472.py'
    put(short_proj, sid, s)
    assert any('472' in e and 'neither the script nor the source' in e for e in errors(short_proj, sid))
    with open(f'{short_proj}/source.txt', 'a') as f:
        f.write('\nmodes-v472.py\n')
    assert errors(short_proj, sid) == []


@pytest.mark.parametrize('template, slots', [
    ('list', {'items': [{'text': 'Every month'}]}),
    ('list', {'title': 'Habit', 'items': [{'text': 'Save'}, {'text': 'Wait'}]}),
    ('cards', {'items': [{'title': 'Save', 'icon': 'coins'}]}),
])
def test_short_stage_elements_use_the_stage(template, slots):
    box = spec_beats.ZONE
    built = spec_beats.TEMPLATES[template][0](spec_beats.Ctx('habit', 'habit-b0'), {'slots': slots}, box)
    x, y, w, h = built.bbox
    assert x >= box[0] and y >= box[1] and x + w <= box[0] + box[2] and y + h <= box[1] + box[3]
    assert w * h >= .35 * box[2] * box[3]
    if template == 'cards':
        assert w * h >= .6 * box[2] * box[3]


def test_badges_fade_when_their_card_parks_in_the_corner(proj):
    out, rc = build(proj, 'habits')
    assert rc == 0, out
    html_ = open(f'{proj}/hf/compositions/habits.html').read()
    badge_ids = re.findall(r'<div id="(habits-b[^"]+)"[^>]*border-radius:30px;background:', html_)
    assert badge_ids, 'fixture has a badge'
    for i in badge_ids:
        assert re.search(rf'tl\.to\(\[[^\]]*"#{re.escape(i)}"[^\]]*\], \{{opacity: 0', html_), i


def test_right_edge_card_badge_stays_clear_of_the_step_rail(proj):
    s = spec(proj, 'habits')
    k, beat = next((k, b) for k, b in enumerate(s['beats']) if b['template'] == 'split')
    beat['emphasis'] = [{'do': 'badge', 'target': 'right', 'text': 'done', 'icon': 'circle-check',
                         'tone': 'right', 'at': 'every withdrawal'}]
    put(proj, 'habits', s)
    out, rc = build(proj, 'habits')
    assert rc == 0, out
    doc = open(f'{proj}/hf/compositions/habits.html').read()

    def pixels(id_, *keys):
        style = re.search(rf'id="{id_}" style="([^"]+)"', doc)[1]
        return [int(re.search(rf'(?:^|;){key}:(\d+)px;', style)[1]) for key in keys]

    rail_top, = pixels('habits-rail', 'top')
    chip_height, = pixels(f'habits-chip{beat["rail"]}', 'height')
    badge_x, badge_y, badge_w, badge_h = pixels(f'habits-b{k}-e{k}x0', 'left', 'top', 'width', 'height')
    card_x, card_y, card_w = pixels(f'habits-b{k}-right', 'left', 'top', 'width')
    assert badge_y - (rail_top + chip_height) >= 20
    assert badge_x + badge_w == card_x + card_w
    assert badge_y < card_y < badge_y + badge_h


def test_later_highlight_clears_the_earlier_ring_in_its_group(short_proj):
    """A second highlight on another timeline item must not leave the first item's ring lit."""
    s = spec(short_proj, 'work')
    s['beats'][0]['emphasis'] = [{'do': 'highlight', 'target': 'item.0', 'at': 'traced the screen'}]
    s['beats'].insert(1, {'line': 1, 'template': 'none',
                          'emphasis': [{'do': 'highlight', 'target': 'timeline.item.1', 'at': 'small fix'}]})
    put(short_proj, 'work', s)
    out, rc = build(short_proj, 'work')
    assert rc == 0, out
    doc = open(f'{short_proj}/hf/compositions/work.html').read()
    first, second = re.findall(r'<div id="(work-b[^"]*-e\d+x0)"[^>]*border-radius:\d+px;border:', doc)
    shown = re.search(rf'tl\.fromTo\("#{second}", \{{opacity: 0[^}}]*\}}, \{{opacity: 1[^}}]*\}}, (WORD\([^)]*\))\);', doc)[1]
    assert re.search(rf'tl\.to\(\[?[^;]*"#{first}"[^;]*\{{opacity: 0, [^}}]*\}}, {re.escape(shown)}\);', doc), 'earlier ring stays lit'


@pytest.fixture
def picture_proj(tmp_path):
    p = tmp_path / 'picture-upgrades'
    shutil.copytree(f'{HERE}/fixtures/picture-upgrades', p)
    (p / 'hf' / 'compositions').mkdir(parents=True)
    synth_timing(str(p))
    return str(p)


def test_open_with_picture_and_carry_the_entire_previous_stage(picture_proj):
    # Isolate the entrance from the new templates and moves so this test can fail on the old builder by itself.
    s = spec(picture_proj, 'symptom')
    s['beats'][1].pop('emphasis')
    put(picture_proj, 'symptom', s)
    s = spec(picture_proj, 'fix')
    s['beats'] = [{'line': 0, 'template': 'recap', 'slots': {'text': 'The typed branch stays the same'}},
                  {'line': 1, 'template': 'none'}]
    put(picture_proj, 'fix', s)
    out, rc = build(picture_proj)
    assert rc == 0, out
    first = open(f'{picture_proj}/hf/compositions/symptom.html').read()
    next_ = open(f'{picture_proj}/hf/compositions/fix.html').read()
    assert 'id="symptom-b0" style="' + spec_beats.LAYER + 'opacity:1;' in first
    assert 'fix-co-rail' in next_ and 'fix-co-b0-left' in next_
    assert 'fix-co-chip1' in next_
    assert 'carryTimeline.seek(' in next_


def test_carry_from_a_handwritten_scene_keeps_styles_and_not_sound_cues(picture_proj):
    os.remove(f'{picture_proj}/specs/symptom.json')
    with open(f'{picture_proj}/hf/compositions/symptom.html', 'w') as f:
        f.write('''<template>
<style>#root {position:absolute;inset:0} .symptom-card {font-size:40px}</style>
<div id="root" data-composition-id="symptom"><h1 class="ev-head">The symptom</h1>
<div class="symptom-card" id="symptom-demo">Only the apple</div></div>
<script>
  var tl = gsap.timeline({paused:true});
  tl.to("#symptom-demo", {x: 140, duration: 0.4}, WORD('symptom', 'apple', 0));
  EV.sfx('pop', WORD('symptom', 'apple', 0));
  window.__timelines["symptom"] = tl;
</script></template>''')
    out, rc = build(picture_proj, 'fix')
    assert rc == 0, out
    doc = open(f'{picture_proj}/hf/compositions/fix.html').read()
    assert '.fix-co-card {font-size:40px}' in doc and 'id="fix-co-demo"' in doc
    assert 'tl.to("#fix-co-demo"' in doc and 'carryTimeline.seek(' in doc
    assert [x["file"] for x in sfx.collect(picture_proj)] == ["pop1.wav", "whoosh1.wav", "pop2.wav", "keys1.wav"]
    assert all(a[0] == 'fix' for a in find_anchors(doc)[0])


def test_warns_only_for_long_gaps_within_a_line(proj):
    s = spec(proj, 'compound')
    words_path = f'{proj}/timing/words.json'
    words = json.load(open(words_path))
    last = len(words['compound']) - 1
    words['compound'][last]['end'] = words['compound'][last]['start'] + 12.5
    json.dump(words, open(words_path, 'w'))
    errs, warnings = check_spec.check(proj, ['compound'])
    assert errs == []
    assert any(f'compound line {last}' in w and 's' in w and 'highlight, mark or swap' in w for w in warnings)
    prior = next(b for b in reversed(s['beats']) if b['template'] == 'recap')
    # Two changes break up this long line, including one anchored from a different beat.
    prior['emphasis'] = [{'do': 'highlight', 'target': 'card', 'at': {'line': last, 'offset': 4.5}},
                         {'do': 'ring', 'target': 'card', 'at': {'line': last, 'offset': 8.5}}]
    put(proj, 'compound', s)
    errs, warnings = check_spec.check(proj, ['compound'])
    assert errs == []
    assert not any(f'compound line {last}' in w for w in warnings)


@pytest.mark.parametrize('style', ['ring', 'underline', 'arrow', 'strike'])
def test_pen_mark_draws_on_the_word_with_a_deterministic_path(picture_proj, style):
    s = spec(picture_proj, 'symptom')
    mark = s['beats'][1]['emphasis'][0]
    mark.update(style=style, note='Expected <list>')
    put(picture_proj, 'symptom', s)
    path = f'{picture_proj}/hf/compositions/symptom.html'
    for _ in range(2):
        out, rc = build(picture_proj, 'symptom')
        assert rc == 0, out
        doc = open(path).read()
        if _ == 0:
            original = doc
        else:
            assert doc == original
    assert 'pathLength="100"' in doc and 'stroke="var(--ink)"' in doc
    assert 'strokeDashoffset: 0' in doc and "WORD('symptom', 'whole list', 0)" in doc
    assert 'Expected &lt;list&gt;' in doc


def test_rejects_a_second_mark_on_the_same_spoken_line(picture_proj):
    s = spec(picture_proj, 'symptom')
    mark = s['beats'][1]['emphasis'][0]
    s['beats'][0]['emphasis'] = [dict(mark, target='left', at={'line': 1, 'word': 'show'})]
    put(picture_proj, 'symptom', s)
    assert any('line 1' in e and 'one mark' in e for e in errors(picture_proj, 'symptom'))


@pytest.mark.parametrize('patch,issue', [
    ({'style': 'star'}, 'style'), ({'note': 'a' * 25}, 'limit is 24'),
    ({'tone': 'wrong'}, 'ink or accent'), ({'at': {'line': 1}}, 'spoken word'),
])
def test_rejects_invalid_marks(picture_proj, patch, issue):
    s = spec(picture_proj, 'symptom')
    s['beats'][1]['emphasis'][0].update(patch)
    put(picture_proj, 'symptom', s)
    assert any(issue in e for e in errors(picture_proj, 'symptom'))


def test_code_morph_glides_fades_and_rises_on_the_timeline(picture_proj):
    assert errors(picture_proj, 'fix') == []
    out, rc = build(picture_proj, 'fix')
    assert rc == 0, out
    doc = open(f'{picture_proj}/hf/compositions/fix.html').read()
    assert 'id="fix-b0-code"' in doc and 'id="fix-b0-changed"' in doc
    assert 'font-size:40px' in doc and 'transition:' not in doc
    assert re.search(r'tl\.to\("#fix-b0-token-\d+", \{x: -?\d+, y: -?\d+,', doc)
    assert re.search(r'tl\.to\("#fix-b0-token-\d+", \{opacity: 0,', doc)
    assert re.search(r'tl\.fromTo\("#fix-b0-token-\d+", \{opacity: 0, y: 18\}', doc)
    assert "WORD('fix', 'full list', -0.15) + " in doc
    assert fixed_beats(doc) == []


def test_code_rejects_tiny_type_and_keeps_exact_source_for_the_probe(picture_proj):
    s = spec(picture_proj, 'fix')
    original = s['beats'][0]['slots']['before']
    s['beats'][0]['slots']['before'] = 'x' * 100
    put(picture_proj, 'fix', s)
    assert any('does not fit at 40 px' in e for e in errors(picture_proj, 'fix'))
    s['beats'][0]['slots']['before'] = original + '\nreturn "<tag>"'
    put(picture_proj, 'fix', s)
    out, rc = build(picture_proj)
    assert rc == 0, out
    doc = open(f'{picture_proj}/hf/compositions/fix.html').read()
    assert 'return "<tag>"' not in doc
    assert 'return "<tag>"' in probe_text(doc)
    out, rc = tool('probe_scenes.py', picture_proj)
    assert rc == 0, out


@pytest.mark.parametrize('slot', ['before', 'after', 'path'])
def test_code_checks_unsourced_digits_like_diff(picture_proj, slot):
    s = spec(picture_proj, 'fix')
    s['beats'][0]['slots'][slot] = 'mode472'
    put(picture_proj, 'fix', s)
    assert any('472' in e and 'neither the script nor the source' in e for e in errors(picture_proj, 'fix'))
    with open(f'{picture_proj}/source.txt', 'a') as f:
        f.write('\nmode472\n')
    assert errors(picture_proj, 'fix') == []


def test_ring_note_sits_clear_of_the_ring(picture_proj):
    """A note above a ring must not lay its underline on the ring's top stroke."""
    s = spec(picture_proj, 'symptom')
    s['beats'][1]['emphasis'][0].update(style='ring', note='Expected')
    put(picture_proj, 'symptom', s)
    out, rc = build(picture_proj, 'symptom')
    assert rc == 0, out
    doc = open(f'{picture_proj}/hf/compositions/symptom.html').read()
    eid = re.search(r'id="([^"]+)-note"', doc)[1]
    note_top = int(re.search(rf'id="{eid}-note" style="[^"]*top:(\d+)px', doc)[1])
    ring = re.search(rf'id="{eid}-stroke0" d="([^"]+)"', doc)[1]
    ys = [float(v) for v in re.findall(r'-?[\d.]+', ring)[1::2]]
    card_top = int(re.search(r'id="symptom-b\d+-left" style="[^"]*top:(\d+)px', doc)[1])
    legend = 'background:var(--ground)' in re.search(rf'id="{eid}-note" style="([^"]*)"', doc)[1]
    if legend:  # set into the top stroke: paper behind it and no underline crossing the ring
        assert f'id="{eid}-stroke1"' not in doc
    elif note_top < min(ys):
        assert note_top + 44 <= min(ys), (note_top, min(ys))
    assert card_top - min(ys) >= 14, 'ring hugs the card like a second border'


def picture_pair(p, template, old, new, exit_prev):
    s = spec(p, 'symptom')
    s.pop('rail', None)
    s['beats'] = [{'line': 0, 'template': template, 'slots': old},
                  {'line': 1, 'template': template, 'slots': new, 'exit_prev': exit_prev, 'at': 'whole list'}]
    put(p, 'symptom', s)
    return s


def table_slots():
    return {'columns': ['Input', 'Output'], 'rows': [{'cells': ['a < b', 'Apple']}],
            'highlight': {'row': 0, 'column': 1, 'tone': 'wrong'}}


def test_table_has_real_cells_and_one_timed_highlight(picture_proj):
    slots = table_slots()
    s = picture_pair(picture_proj, 'table', slots, slots, 'blur')
    s['beats'][1]['reveal'] = [{'part': 'highlight', 'at': 'whole list'}]
    put(picture_proj, 'symptom', s)
    out, rc = build(picture_proj, 'symptom')
    assert rc == 0, out
    doc = open(f'{picture_proj}/hf/compositions/symptom.html').read()
    assert doc.count('<table ') == 2 and doc.count('<th ') == 4 and doc.count('<td ') == 4
    assert 'a &lt; b' in doc and 'symptom-b0-cell-0-1' in doc
    assert re.search(r"""tl\.fromTo\("#symptom-b1-highlight".*WORD\('symptom', 'whole list',""", doc)
    assert fixed_beats(doc) == []


@pytest.mark.parametrize('edit, issue', [
    (lambda s: s['rows'][0].update(cells=['Apple']), 'has 1 cells; expected 2'),
    (lambda s: s['highlight'].update(column=2), 'highlight must name an existing cell'),
    (lambda s: s['rows'][0].update(cells=['472 ms', 'Apple']), 'neither the script nor the source'),
    (lambda s: s['rows'][0].update(cells=['item_472', 'Apple']), 'neither the script nor the source'),
])
def test_table_rejects_invalid_shape_or_unsourced_values(picture_proj, edit, issue):
    slots = table_slots()
    edit(slots)
    picture_pair(picture_proj, 'table', slots, table_slots(), 'blur')
    assert any(issue in e for e in errors(picture_proj, 'symptom'))


def test_warns_for_repeated_subtitle_words_except_takeaways(picture_proj):
    path = f'{picture_proj}/narration.json'
    nar = json.load(open(path))
    nar['scenes'][0]['lines'][0]['show'] += ' Still.'
    json.dump(nar, open(path, 'w'))
    old = {'items': [{'title': 'Only the apple', 'text': 'Clearing the search leaves only the apple.'}]}
    new = {'items': [{'title': 'Should show the whole list', 'takeaway': True}], 'verdict': 'A blank search should show the whole list'}
    s = picture_pair(picture_proj, 'cards', old, new, 'blur')
    es, warnings = check_spec.check(picture_proj, ['symptom'])
    assert not es
    assert [w.split(':')[0] for w in warnings if 'subtitle words' in w] == ['symptom beat 0 (line 0)']
    s['beats'][1] = {'line': 1, 'template': 'recap', 'slots': {'text': new['verdict']}}
    s['beats'][0]['slots']['items'][0] = {'title': 'Clearing the search', 'text': 'only the apple'}
    put(picture_proj, 'symptom', s)
    es, warnings = check_spec.check(picture_proj, ['symptom'])
    assert not es and not any('subtitle words' in w for w in warnings)  # exactly half


@pytest.mark.parametrize('kind, old, new', [
    ('grow', 'scaleX:', 'scaleY:'),
    ('focus', 'filter: "blur(16px)"', 'filter: "blur(0px)"'),
])
def test_transition_uses_seekable_tweens(picture_proj, kind, old, new):
    with open(f'{picture_proj}/source.txt', 'a') as f:
        f.write('\n1 item\n')
    s = picture_pair(picture_proj, 'number', {'value': '1'}, {'value': '1'}, kind)
    s['beats'][1].update(template='cards', slots={'items': [{'title': 'Whole list'}]})
    put(picture_proj, 'symptom', s)
    out, rc = build(picture_proj, 'symptom')
    assert rc == 0, out
    doc = open(f'{picture_proj}/hf/compositions/symptom.html').read()
    assert re.search(r'tl\.to\("#symptom-b0", \{[^}]*' + re.escape(old), doc)
    assert re.search(r'tl\.fromTo\("#symptom-b1", \{[^}]*\}, \{[^}]*' + re.escape(new), doc)
    assert 'transition:' not in doc and not fixed_beats(doc)
    assert "EV.sfx('swipe'," in doc


@pytest.mark.parametrize('template', ['number', 'table'])
def test_match_keeps_shared_text_and_probes_both_exact_values(picture_proj, template):
    with open(f'{picture_proj}/source.txt', 'a') as f:
        f.write('\n1200 s, 1195 s, activity_50 and ctivity_50_\n')
    if template == 'number':
        old, new = {'value': '1200 s'}, {'value': '1195 s'}
        before, after, shared = '1200 s', '1195 s', ' s'
    else:
        old, new = table_slots(), table_slots()
        before, after, shared = 'activity_50', 'ctivity_50_', 'ctivity_50'
        old['rows'][0]['cells'][1] = before
        new['rows'][0]['cells'][1] = after
    picture_pair(picture_proj, template, old, new, 'match')
    out, rc = build(picture_proj)
    assert rc == 0, out
    doc = open(f'{picture_proj}/hf/compositions/symptom.html').read()
    assert f'>{shared}</i>' in doc
    assert before in probe_text(doc) and after in probe_text(doc)
    assert 'tl.set("#symptom-b0", {opacity: 0}' in doc
    assert "EV.sfx('keys'," in doc
    assert re.search(r'tl\.to\(\[[^\]]+match-old[^\]]+\], \{opacity: 0', doc)
    assert re.search(r'tl\.fromTo\(\[[^\]]+match-new[^\]]+\], \{opacity: 0', doc)
    assert not fixed_beats(doc)
    out, rc = tool('probe_scenes.py', picture_proj)
    assert rc == 0, out


def test_crowded_spec_warns_at_six_cues_per_ten_seconds(picture_proj):
    synth_timing(picture_proj, step=0.19)
    s = spec(picture_proj, 'symptom')
    s['beats'][0]['emphasis'] = [
        {'do': 'badge', 'target': 'split.left', 'at': word, 'text': 'Note'}
        for word in ('apple', 'search', 'clearing')
    ]
    s['beats'][1]['emphasis'] = [
        {'do': 'badge', 'target': 'split.left', 'at': word, 'text': 'Note'}
        for word in ('whole', 'should', 'list')
    ]
    put(picture_proj, 'symptom', s)
    errs, warnings = check_spec.check(picture_proj, ['symptom'])
    assert not errs, errs
    assert "symptom: 6 sound cues in 10 s (aim for at most 5)" in warnings


def test_specs_emit_move_specific_cues_that_have_takes(picture_proj):
    fix = spec(picture_proj, 'fix')
    fix['beats'][1] = {'line': 1, 'template': 'recap', 'slots': {'text': 'Keep all the bread'}}
    put(picture_proj, 'fix', fix)
    out, rc = build(picture_proj)
    assert rc == 0, out
    js = ''.join(open(f'{picture_proj}/hf/compositions/{sid}.html').read()
                 for sid in ('symptom', 'fix'))
    families = {sfx.split_args(args)[0].strip("'") for args in sfx.find_calls(js)}
    assert {'mark', 'keys', 'confirm'} <= families
    assert families <= sfx.FAMILIES.keys()
