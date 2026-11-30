import json, os, subprocess, sys

import pytest

PROBE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'probe_scenes.py')


def scene_doc(sid, markup='', script='', ids=None):
    ids = ids if ids is not None else [f'{sid}-head']
    body = ''.join(f'<p id="{i}">{markup}</p>' for i in ids) if ids else markup
    return (f'<template>\n<div id="root" data-composition-id="{sid}">{body}</div>\n<script>\n(function () {{\n'
            f'var tl = gsap.timeline({{ paused: true }});\n{script}\nwindow.__timelines["{sid}"] = tl;\n}})();\n</script>\n</template>\n')


def make(tmp_path, scenes, source=None):
    """scenes: {id: (show text or list of show texts, doc)}; returns the project path."""
    p = tmp_path / 'pp'
    (p / 'hf' / 'compositions').mkdir(parents=True)
    nar = {'scenes': [{'id': sid, 'lines': [{'say': 'x', 'show': s} for s in (shows if isinstance(shows, list) else [shows])]}
                      for sid, (shows, _) in scenes.items()]}
    if source is not None:
        (p / 'source.txt').write_text(source)
        nar['source'] = 'source.txt'
    json.dump(nar, open(p / 'narration.json', 'w'))
    for sid, (_, doc) in scenes.items():
        (p / 'hf' / 'compositions' / f'{sid}.html').write_text(doc)
    return str(p)


def probe(proj, *args):
    r = subprocess.run([sys.executable, PROBE, proj, *args], capture_output=True, text=True)
    return r.stdout + r.stderr, r.returncode


def test_clean_scene_passes(tmp_path):
    out, code = probe(make(tmp_path, {'a': ('Costs 70 dollars', scene_doc('a', 'Costs 70 dollars'))}))
    assert code == 0 and out.strip().splitlines()[-1] == '1 scenes probed, 0 problems'


def test_subtitle_number_missing_from_markup_is_a_problem(tmp_path):
    out, code = probe(make(tmp_path, {'a': ('Costs 70 dollars', scene_doc('a', 'Costs some dollars'))}))
    assert code == 1 and 'the subtitle and voice give 70, but the scene never shows it' in out
    assert out.strip().splitlines()[-1] == '1 scenes probed, 1 problems'


def test_number_in_markup_but_not_in_script_or_source_is_a_problem(tmp_path):
    out, code = probe(make(tmp_path, {'a': ('Costs 70 dollars', scene_doc('a', 'Costs 70 dollars and 99 cents'))}))
    assert code == 1 and '99 is on screen but in neither the script nor the source' in out and 'note:' not in out


def test_number_in_source_is_known(tmp_path):
    out, code = probe(make(tmp_path, {'a': ('Costs 70 dollars', scene_doc('a', 'Costs 70 dollars and 99 cents'))},
                           source='the plan lists 99 cents'))
    assert code == 0 and '99' not in out.split('probed')[0]


def test_number_in_hyphenated_source_version_is_known(tmp_path):
    out, code = probe(make(tmp_path, {'a': ('Check the branch', scene_doc('a', '3.5: merge conflicts'))},
                           source='branch-3.5'))
    assert code == 0 and out == '1 scenes probed, 0 problems\n'


def test_example_value_scene_makes_it_only_a_note_and_exit_0(tmp_path):
    out, code = probe(make(tmp_path, {'a': ('Costs 70 dollars', scene_doc('a', 'Example value: Costs 70 dollars and 99 cents'))}))
    assert code == 0
    assert 'note: 99 is on screen but in neither the script nor the source' in out
    assert out.strip().splitlines()[-1] == '1 scenes probed, 0 problems, 1 notes'


def test_id_without_scene_prefix_is_a_problem(tmp_path):
    out, code = probe(make(tmp_path, {'a': ('Hello', scene_doc('a', 'Hello', ids=['a-head', 'head2']))}))
    assert code == 1 and 'id "head2" does not start with "a-"' in out and 'id "a-head"' not in out


def test_same_id_in_two_scene_files_is_a_problem(tmp_path):
    out, code = probe(make(tmp_path, {'a': ('Hello', scene_doc('a', 'Hello', ids=['a-x'])),
                                      'b': ('Hello', scene_doc('b', 'Hello', ids=['a-x']))}))
    assert code == 1 and 'id "a-x" is also used in' in out


@pytest.mark.parametrize('beat, bad', [
    ("tl.to('#a-x', {}, 4.2);", True),
    ("tl.to('#a-x', {}, WORD('a', 'x', 0.2));", False),
    ("tl.to('#a-x', {}, \"<0.1\");", False),
    ("tl.to('#a-x', {}, 0);", False),
])
def test_beats_at_a_fixed_second(tmp_path, beat, bad):
    out, code = probe(make(tmp_path, {'a': ('Hello', scene_doc('a', 'Hello', script=beat, ids=['a-x']))}))
    assert (code == 1) == bad
    assert ('1 beats at a fixed second' in out) == bad


def test_scene_ids_argument_limits_the_probe(tmp_path):
    p = make(tmp_path, {'a': ('Hello', scene_doc('a', 'Hello')), 'b': ('Costs 70', scene_doc('b', 'nothing', ids=['b-x']))})
    out, code = probe(p, 'a')
    assert code == 0 and out.strip().splitlines()[-1] == '1 scenes probed, 0 problems'
    assert probe(p, 'b')[1] == 1
