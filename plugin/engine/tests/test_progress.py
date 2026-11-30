import os
import json, os, subprocess, sys
from datetime import datetime, timedelta
import pytest
import progress

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'progress.py')


@pytest.fixture
def clock(monkeypatch):
    t = [datetime(2026, 11, 23, 9, 0, 0)]
    monkeypatch.setattr(progress, '_now', lambda: t[0])
    return t


def cli(proj, *a):
    r = subprocess.run([sys.executable, TOOL, str(proj), *a], capture_output=True, text=True)
    return r.stdout + r.stderr, r.returncode


def test_new_step_pushes_previous_running(tmp_path, clock):
    progress.write(tmp_path, 'voice', 1, 10)
    clock[0] += timedelta(seconds=60)
    progress.write(tmp_path, 'align')
    d = progress.read(tmp_path)
    assert d['step'] == 'align' and d['started'] == '2026-11-23T09:01:00'
    assert [(s['step'], s['finished']) for s in d['steps']] == [('voice', '2026-11-23T09:01:00')]


def test_same_step_keeps_started_note_and_pid(tmp_path, clock):
    progress.write(tmp_path, 'voice', 1, 10, note='hello', pid=4242)
    clock[0] += timedelta(seconds=30)
    progress.write(tmp_path, 'voice', 2, 10)
    d = progress.read(tmp_path)
    assert d['started'] == '2026-11-23T09:00:00' and d['updated'] == '2026-11-23T09:00:30'
    assert d['note'] == 'hello' and d['pid'] == 4242 and d['done'] == 2 and d['steps'] == []


def test_eta_math(tmp_path, clock):
    progress.write(tmp_path, 'voice', 0, 40)
    clock[0] += timedelta(seconds=120)
    progress.write(tmp_path, 'voice', 10, 40)
    assert progress.read(tmp_path)['eta_s'] == 360


def test_finish_appends_history(tmp_path, clock):
    progress.write(tmp_path, 'voice', 3, 3)
    clock[0] += timedelta(seconds=10)
    progress.finish(tmp_path, 'voice', note='ok')
    progress.finish(tmp_path, 'align')
    d = progress.read(tmp_path)
    assert d['state'] == 'done' and d['step'] == 'align'
    assert [s['step'] for s in d['steps']] == ['voice', 'align']
    assert d['steps'][0]['note'] == 'ok' and d['steps'][1]['started'] == d['steps'][1]['finished']
    assert 'done: voice 09:00 to 09:00 (10 s)' in progress.status(tmp_path)


def test_history_capped(tmp_path):
    for i in range(40):
        progress.finish(tmp_path, f's{i}')
    assert len(progress.read(tmp_path)['steps']) == 30


def test_status_live_and_stopped(tmp_path, clock):
    progress.write(tmp_path, 'voice', 0, 40, pid=os.getpid())
    clock[0] += timedelta(seconds=240)
    progress.write(tmp_path, 'voice', 12, 40)
    s = progress.status(tmp_path)
    assert s.startswith('voice: 12 of 40, started 09:00, 4 min so far, about 9 min left') and f'(pid {os.getpid()})' in s
    p = subprocess.Popen(['true'])
    p.wait()
    progress.write(tmp_path, 'voice', 12, 40, pid=p.pid)
    assert f'voice: STOPPED at 12 of 40 (pid {p.pid} is not running)' in progress.status(tmp_path)


def test_no_file():
    assert progress.status('/nonexistent-dir-x') == 'no progress.json yet in /nonexistent-dir-x'


def test_write_to_bad_dir_does_not_raise(tmp_path):
    progress.write(str(tmp_path / 'nope' / 'deeper'), 'voice', 1, 2)
    progress.finish(str(tmp_path / 'nope'), 'voice')
    f = tmp_path / 'f'
    f.write_text('x')
    progress.write(str(f), 'voice')


def test_cli_set_and_finish(tmp_path):
    out, rc = cli(tmp_path, 'set', 'render', '3', '9', '--note', 'hi')
    assert (out, rc) == ('', 0)
    d = progress.read(tmp_path)
    assert d['step'] == 'render' and d['done'] == 3 and d['total'] == 9 and d['note'] == 'hi'
    assert cli(tmp_path, 'finish', 'render')[1] == 0 and progress.read(tmp_path)['state'] == 'done'
    assert cli(tmp_path)[1] == 0


def test_stop_refuses_foreign_command(tmp_path):
    p = subprocess.Popen(['sleep', '30'])
    try:
        progress.write(tmp_path, 'voice', 1, 2, pid=p.pid)
        out, rc = cli(tmp_path, 'stop')
        assert rc == 1 and 'refusing' in out and p.poll() is None
    finally:
        p.kill()
        p.wait()


def test_stop_nothing_running(tmp_path):
    assert cli(tmp_path, 'stop')[1] == 1
    progress.finish(tmp_path, 'voice')
    assert cli(tmp_path, 'stop')[1] == 1


def test_estimate(tmp_path):
    nar = {'scenes': [{'id': 'a', 'lines': [{'say': 'one two three', 'show': ''}, {'say': 'four five', 'show': ''}]},
                      {'id': 'b', 'lines': [{'say': 'six seven', 'show': ''}]}]}
    (tmp_path / 'narration.json').write_text(json.dumps(nar))
    (tmp_path / 'audio' / 'a').mkdir(parents=True)
    (tmp_path / 'audio' / 'a' / '00.wav').write_bytes(b'x')
    (tmp_path / 'audio' / 'a' / '00.words.json').write_text(json.dumps({'key': 'k', 'words': [['one', 0, 1], ['two', 1, 2], ['three', 2, 3]]}))
    (tmp_path / 'audio' / 'a' / '01.wav').write_bytes(b'x')
    (tmp_path / 'audio' / 'a' / '01.words.json').write_text(json.dumps({'key': 'k', 'words': [['four', 0, 1], ['FIVE', 1, 2]]}))
    before = sorted(str(p) for p in tmp_path.rglob('*'))
    out, rc = cli(tmp_path, 'estimate')
    assert rc == 0 and '2 of 3 lines to voice' in out
    assert progress.read(tmp_path)['estimate'] == out.strip()
    new = set(str(p) for p in tmp_path.rglob('*')) - set(before)
    assert new == {str(tmp_path / 'progress.json')}


def test_finish_of_a_sub_step_keeps_the_running_step(tmp_path):
    import progress
    p = str(tmp_path)
    progress.write(p, 'render-checks', pid=os.getpid())
    progress.finish(p, 'hf_build')  # make-video.sh runs hf_build.py inside its checks step
    d = progress.read(p)
    assert d['step'] == 'render-checks' and d['state'] == 'running'
    assert d['steps'][-1]['step'] == 'hf_build'
