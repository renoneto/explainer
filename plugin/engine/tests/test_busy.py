import os
import busy

V = '/example/.local/share/uv/tools/mlx-audio/bin/python /example/.claude/skills/explainer-video/tools/voice.py'
NOT = [
    "10 1 /bin/zsh -c source /x/shell-snapshots/snapshot.sh 2>/dev/null || true && ~/.local/share/uv/tools/mlx-audio/bin/python /x/.claude/skills/explainer-video/tools/voice.py . > voice.log",
    '11 1 pgrep -f explainer-video/tools/voice.py',
    '12 1 python3 probe.py ... pgrep ... explainer-video/tools/(voice|words).py ...',
    '13 1 vim /x/explainer-video/tools/voice.py',
    '14 1 zsh /x/.claude/skills/explainer-video/tests/test_make_video.sh',
    '15 1 grep make-video.sh',
    '16 1 python3 -m pytest -q tests',
]
MATCH = f"""123 1 {V} .
124 1 /opt/homebrew/bin/python3.12 /example/.claude/skills/explainer-video/tools/words.py /a/other --fast
125 1 /bin/zsh /example/.claude/skills/explainer-video/tools/make-video.sh /a/other name
126 125 node /example/.npm/_npx/abc/node_modules/.bin/hyperframes render /a/other/hf --start 0 --end 5 --quiet -o x.mp4
"""


def cwd(pid):
    return '/a/other'


def test_matches():
    js = busy.jobs(ps_text=MATCH, cwd_of=cwd)
    assert [(j['pid'], j['kind'], j['project']) for j in js] == [
        (123, 'voice', '/a/other'), (124, 'words', '/a/other'), (125, 'render', '/a/other'), (126, 'hyperframes render', '/a/other')]


def test_idle_machine():
    ps = '\n'.join(NOT)
    assert busy.jobs(ps_text=ps, cwd_of=cwd) == []
    assert busy.summary(ps_text=ps, cwd_of=cwd).startswith('no other explainer jobs')


def test_each_non_match_alone():
    for line in NOT:
        assert busy.jobs(ps_text=line, cwd_of=cwd) == [], line


def test_own_project_excluded(tmp_path):
    proj = tmp_path / 'p'
    proj.mkdir()
    ps = f'5 1 {V} {proj}\n6 1 {V} /a/other'
    js = busy.jobs(str(proj), ps_text=ps, cwd_of=cwd)
    assert [j['pid'] for j in js] == [6]


def test_leftover_folders_are_not_jobs(tmp_path):
    (tmp_path / 'hf-cache').mkdir()
    (tmp_path / '.render.lock').mkdir()
    assert busy.jobs(str(tmp_path), ps_text='\n'.join(NOT), cwd_of=cwd) == []


def test_relative_project_unknown_cwd():
    js = busy.jobs(ps_text=f'123 1 {V} .', cwd_of=lambda pid: None)
    assert js == [{'pid': 123, 'kind': 'voice', 'project': None}]


def test_python_flags_skipped():
    js = busy.jobs(ps_text='9 1 /usr/bin/Python -u -I /x/explainer-video/tools/voice.py /a/p', cwd_of=cwd)
    assert js[0]['project'] == '/a/p'


def test_summary_groups_render():
    s = busy.summary(ps_text=MATCH, cwd_of=cwd)
    assert s.startswith('other jobs on this Mac: voice of /a/other (pid 123)')
    assert s.count('render of /a/other') == 1
    assert 'load average' in s
