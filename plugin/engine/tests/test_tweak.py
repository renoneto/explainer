import json, subprocess

import pytest

import tweak
from tweak import apply_rename

SHOW_ONLY = ['align.py', 'hf_build.py', 'check_script.py', 'check_anchors.py', 'probe_scenes.py', 'review_pack.py']


def test_rename_changes_screen_text_not_anchors():
    js = "kit.h('<p class=\"x\">Pretraining</p>'); WORD('map', 'pretraining', -0.3);"
    out = apply_rename(js, 'Pretraining', 'Pre-training')
    assert ">Pre-training<" in out and "WORD('map', 'pretraining'" in out


def test_rename_skips_class_names():
    js = "kit.h('<p class=\"Pretraining-box\">Pretraining</p>');"
    out = apply_rename(js, 'Pretraining', 'Pre-training')
    assert 'class="Pretraining-box"' in out and ">Pre-training<" in out


def test_rename_skips_anchor_arguments_and_wrappers():
    js = "const W = (p, o) => WORD('map', p, o);\nW('Pretraining', 1); AT('Pretraining', 2); kit.el('p', {class: 'Pretraining', text: 'Pretraining'});"
    out = apply_rename(js, 'Pretraining', 'Pre-training')
    assert "W('Pretraining'" in out and "AT('Pretraining'" in out
    assert "class: 'Pretraining'" in out and "text: 'Pre-training'" in out


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout='', stderr='')

    def names(self):
        return [c[1].rsplit('/', 1)[-1] for c in self.calls]


def run_tweak(proj, tmp_path, monkeypatch, edits, capsys):
    ef = tmp_path / 'edits.json'
    ef.write_text(json.dumps(edits))
    rec = Recorder()
    monkeypatch.setattr(tweak.subprocess, 'run', rec)
    monkeypatch.setattr('sys.argv', ['tweak.py', proj, str(ef)])
    tweak.main()
    return rec, capsys.readouterr().out


def scene_file(proj):
    return open(f'{proj}/hf/compositions/map.html').read()


def narration(proj):
    return json.load(open(f'{proj}/narration.json'))


RENAME = {'rename': [{'from': 'Pretraining', 'to': 'Pre-training'}]}


def test_show_only_edit_does_not_revoice(tweak_project, tmp_path, monkeypatch, capsys):
    rec, out = run_tweak(tweak_project, tmp_path, monkeypatch,
                         {'lines': [{'scene': 'map', 'line': 1, 'show': 'Then it tunes.'}]}, capsys)
    assert rec.names() == SHOW_ONLY
    assert 'voice.py' not in rec.names() and 'words.py' not in rec.names()
    assert rec.calls[-1][-1] == 'map'
    assert out.rstrip().splitlines()[-1] == 'doc sync: map'


def test_say_edit_runs_voice_and_words_first(tweak_project, tmp_path, monkeypatch, capsys):
    rec, _ = run_tweak(tweak_project, tmp_path, monkeypatch,
                       {'lines': [{'scene': 'map', 'line': 0, 'say': 'First comes the long read.'}]}, capsys)
    assert rec.names() == ['voice.py', 'words.py'] + SHOW_ONLY
    assert '--fast' in rec.calls[0]
    assert narration(tweak_project)['scenes'][0]['lines'][0]['say'] == 'First comes the long read.'


def test_rename_changes_markup_and_string_not_anchor_id_or_class(tweak_project, tmp_path, monkeypatch, capsys):
    run_tweak(tweak_project, tmp_path, monkeypatch, RENAME, capsys)
    n = narration(tweak_project)['scenes'][0]['lines'][0]
    assert n['say'] == 'First comes pretraining on the library.' and n['show'] == 'First comes Pre-training.'
    html = scene_file(tweak_project)
    assert '<p class="map-pretraining">Pre-training</p>' in html
    assert "var label = 'Pre-training';" in html
    assert "WORD('map', 'pretraining', -0.3)" in html
    assert 'data-composition-id="map"' in html and 'class="map-pretraining"' in html
    assert "Pretraining" not in html


def test_mast_rename_prints_whole_film_message_once(tweak_project, tmp_path, monkeypatch, capsys):
    _, out = run_tweak(tweak_project, tmp_path, monkeypatch, RENAME, capsys)
    assert out.count('mast changed: no chapter re-renders') == 1
    assert narration(tweak_project)['mast'] == 'About Pre-training'


def test_kick_only_rename_does_not_print_mast_message(tweak_project, tmp_path, monkeypatch, capsys):
    n = narration(tweak_project)
    n['mast'] = 'Something else'
    json.dump(n, open(f'{tweak_project}/narration.json', 'w'))
    _, out = run_tweak(tweak_project, tmp_path, monkeypatch, RENAME, capsys)
    assert 'mast changed' not in out and 'chapter ' not in out
    assert narration(tweak_project)['scenes'][0]['kick'] == 'Pre-training'


def test_scene_name_rename_prints_timeline_bar_message(tweak_project, tmp_path, monkeypatch, capsys):
    rec, out = run_tweak(tweak_project, tmp_path, monkeypatch, {'rename': [{'from': 'Map', 'to': 'Chart'}]}, capsys)
    assert 'chapter name changed: no chapter re-renders' in out
    assert narration(tweak_project)['scenes'][0]['name'] == 'Chart'
    assert 'mast changed' not in out
    assert rec.names() == SHOW_ONLY


def test_failing_step_stops_later_steps_and_exits_1(tweak_project, tmp_path, monkeypatch, capsys):
    rec = Recorder()

    def fail(cmd, **kw):
        rec.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1 if 'check_anchors.py' in cmd[1] else 0, stdout='', stderr='bad anchor')
    ef = tmp_path / 'e.json'
    ef.write_text(json.dumps({'lines': [{'scene': 'map', 'line': 1, 'show': 'Then it tunes.'}]}))
    monkeypatch.setattr(tweak.subprocess, 'run', fail)
    monkeypatch.setattr('sys.argv', ['tweak.py', tweak_project, str(ef)])
    with pytest.raises(SystemExit) as e:
        tweak.main()
    out = capsys.readouterr().out
    assert e.value.code == 1 and 'FAILED: check_anchors.py' in out and 'doc sync' not in out
    assert rec.names() == SHOW_ONLY[:4]


@pytest.mark.parametrize('edit', [{'scene': 'nope', 'line': 0, 'show': 'x'}, {'scene': 'map', 'line': 9, 'show': 'x'},
                                  {'line': 0, 'show': 'x'}, {'scene': 'map', 'line': 'one'}])
def test_bad_edit_exits_with_one_line(tweak_project, tmp_path, monkeypatch, capsys, edit):
    ef = tmp_path / 'bad.json'
    ef.write_text(json.dumps({'lines': [edit]}))
    monkeypatch.setattr('sys.argv', ['tweak.py', tweak_project, str(ef)])
    with pytest.raises(SystemExit) as e:
        tweak.main()
    assert isinstance(e.value.code, str) and '\n' not in e.value.code


def snapshot_files(proj):
    return {f: open(f'{proj}/{f}').read() for f in ('narration.json', 'hf/compositions/map.html')}


def test_bad_second_rename_writes_nothing(tweak_project, tmp_path, monkeypatch):
    before = snapshot_files(tweak_project)
    ef = tmp_path / 'bad.json'
    ef.write_text(json.dumps({'rename': [{'from': 'Pretraining', 'to': 'X'}, {'from': '', 'to': 'y'}]}))
    monkeypatch.setattr('sys.argv', ['tweak.py', tweak_project, str(ef)])
    with pytest.raises(SystemExit):
        tweak.main()
    assert snapshot_files(tweak_project) == before


def test_bad_second_line_edit_writes_nothing(tweak_project, tmp_path, monkeypatch):
    before = snapshot_files(tweak_project)
    ef = tmp_path / 'bad.json'
    ef.write_text(json.dumps({'rename': [{'from': 'Pretraining', 'to': 'X'}], 'lines': [
        {'scene': 'map', 'line': 0, 'show': 'ok'}, {'scene': 'map', 'line': 7, 'show': 'x'}]}))
    monkeypatch.setattr('sys.argv', ['tweak.py', tweak_project, str(ef)])
    with pytest.raises(SystemExit):
        tweak.main()
    assert snapshot_files(tweak_project) == before


def test_rerun_of_applied_edits_runs_checks_again(tweak_project, tmp_path, monkeypatch, capsys):
    edits = {'lines': [{'scene': 'map', 'line': 1, 'show': 'Then it tunes.'}]}
    run_tweak(tweak_project, tmp_path, monkeypatch, edits, capsys)
    rec, out = run_tweak(tweak_project, tmp_path, monkeypatch, edits, capsys)
    assert 'already applied, re-running checks' in out
    assert rec.names() == SHOW_ONLY
    assert out.rstrip().splitlines()[-1] == 'doc sync: map'


def test_narration_formatting_is_kept(tweak_project, tmp_path, monkeypatch, capsys):
    p = f'{tweak_project}/narration.json'
    for kw in ({'indent': 4}, {'indent': 1, 'ensure_ascii': False}, {}):
        n = json.load(open(p))
        n['scenes'][0]['lines'][1]['show'] = 'Then fine-tuning é.'
        open(p, 'w').write(json.dumps(n, **kw) + '\n')
        run_tweak(tweak_project, tmp_path, monkeypatch, {'lines': [{'scene': 'map', 'line': 0, 'show': 'First comes it.'}]}, capsys)
        n['scenes'][0]['lines'][0]['show'] = 'First comes it.'
        assert open(p).read() == json.dumps(n, **kw) + '\n'
        n['scenes'][0]['lines'][0]['show'] = 'First comes Pretraining.'
        open(p, 'w').write(json.dumps(n, **kw) + '\n')
