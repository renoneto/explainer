import json
from check_anchors import find_anchors, resolve
from conftest import run_cli


def lock_path(p): return f'{p}/anchors.lock.json'
def write_lock(p, d): json.dump(d, open(lock_path(p), 'w'))
def edit_words(p, fn):
    path = f'{p}/timing/words.json'
    w = json.load(open(path)); fn(w); json.dump(w, open(path, 'w'))


def test_finds_literal_word_calls():
    js = "const a = WORD('map', 'practice exams', -0.3); const b = WORD('map', CHIPS[i][1], 0);"
    anchors, skipped = find_anchors(js)
    assert [(a[0], a[1], a[2]) for a in anchors] == [('map', 'practice exams', 0)]
    assert skipped == 1


def test_nth_argument_parsed():
    anchors, _ = find_anchors("WORD('map', 'practice exams', -0.3, 1)")
    assert anchors[0][2] == 1


def test_resolve_returns_line_of_occurrence(fixture_words):
    assert resolve(fixture_words, 'a', 'practice exams', 0) == 1
    assert resolve(fixture_words, 'a', 'practice exams', 1) == 4
    assert resolve(fixture_words, 'a', 'not spoken anywhere', 0) is None


def test_resolve_matches_across_lines_and_ignores_punctuation(fixture_words):
    assert resolve(fixture_words, 'b', 'Beta, GAMMA', 0) == 0


def test_drift_against_lock_is_reported(tmp_project):
    write_lock(tmp_project, {'a': {'practice exams#0': 4, 'practice exams#1': 4}, 'b': {'gamma delta#0': 1}})
    out, code = run_cli(tmp_project)
    assert code == 1
    assert "a: WORD 'practice exams' was written for line 5, now lands on line 2" in out
    assert out.strip().splitlines()[-1] == '3 anchors checked, 0 skipped (not literal)'


def test_missing_phrase_is_reported(tmp_project):
    edit_words(tmp_project, lambda w: w['b'].pop())
    write_lock(tmp_project, {})
    out, code = run_cli(tmp_project)
    assert code == 1 and "'gamma delta' is not spoken" in out


def test_nth_past_last_occurrence_is_reported(tmp_project):
    edit_words(tmp_project, lambda w: w['a'].pop())
    out, code = run_cli(tmp_project)
    assert code == 1 and "only 1 time" in out


def test_nth_past_two_occurrences_says_only_2_times(tmp_project):
    open(f'{tmp_project}/hf/compositions/b.html', 'w').write("WORD('a', 'practice exams', 0, 2)")
    out, code = run_cli(tmp_project)
    assert code == 1 and "only 2 times" in out


def test_accept_writes_lock_and_passes(tmp_project):
    write_lock(tmp_project, {'a': {'practice exams#0': 4}})
    assert run_cli(tmp_project)[1] == 1
    assert run_cli(tmp_project, '--accept')[1] == 0
    assert json.load(open(lock_path(tmp_project)))['a']['practice exams#0'] == 1
    assert run_cli(tmp_project)[1] == 0


def test_first_run_without_lock_creates_it_and_passes(tmp_project):
    out, code = run_cli(tmp_project)
    assert code == 0
    assert json.load(open(lock_path(tmp_project))) == {'a': {'practice exams#0': 1, 'practice exams#1': 4}, 'b': {'gamma delta#0': 1}}
    assert run_cli(tmp_project)[1] == 0


def test_scene_filter_only_checks_named_scene(tmp_project):
    write_lock(tmp_project, {'a': {'practice exams#0': 4}, 'b': {'gamma delta#0': 1}})
    assert run_cli(tmp_project, 'b')[1] == 0


def test_dropping_the_nth_argument_is_drift_not_a_new_anchor(tmp_project):
    assert run_cli(tmp_project)[1] == 0  # lock: practice exams#0 -> 1, #1 -> 4
    open(f'{tmp_project}/hf/compositions/a.html', 'w').write("WORD('a', 'practice exams', -0.3)")
    open(f'{tmp_project}/hf/compositions/b.html', 'w').write("")
    write_lock(tmp_project, {'a': {'practice exams#1': 4}})
    out, code = run_cli(tmp_project)
    assert code == 1
    assert "a: WORD 'practice exams' was written for line 5, now lands on line 2" in out


def test_lock_lives_in_the_project_root_not_in_hf(tmp_project):
    import os
    run_cli(tmp_project)
    assert os.path.exists(f'{tmp_project}/anchors.lock.json')
    assert not os.path.exists(f'{tmp_project}/hf/anchors.lock.json')


def test_accept_says_a_missing_beat_lands_at_zero(tmp_project):
    edit_words(tmp_project, lambda w: w['b'].pop())
    out, code = run_cli(tmp_project, '--accept')
    assert code == 0 and "b: accepted, but the beat for 'gamma delta' will land at 0 s" in out
