"""See whether another film's voicing or render is running on this Mac before starting yours. Two jobs at once are slower
(2026-11-23: voicing took 17 to 29 s a line instead of 11). Warns only: always exits 0 and never blocks.
Jobs are found by their processes (ps), not by leftover folders. Usage: python3 busy.py [<project>]"""
import os, subprocess, sys

SCRIPTS = {'explainer-video/tools/voice.py': 'voice', 'explainer-video/tools/words.py': 'words'}


def _ps():
    try:
        return subprocess.run(['ps', '-axo', 'pid=,ppid=,command='], capture_output=True, text=True).stdout
    except OSError:
        return ''


def _cwd(pid):
    try:
        out = subprocess.run(['lsof', '-a', '-p', str(pid), '-d', 'cwd', '-Fn'], capture_output=True, text=True).stdout
    except OSError:
        return None
    for l in out.splitlines():
        if l.startswith('n'):
            return l[1:].strip() or None


def _resolve(p, pid, cwd_of):
    if p is None:
        return None
    if os.path.isabs(p):
        return os.path.normpath(p)
    cwd = cwd_of(pid)
    return os.path.normpath(os.path.join(cwd, p)) if cwd else None


def _classify(argv):
    """-> (kind, project token) or None"""
    if not argv:
        return None
    exe = os.path.basename(argv[0])
    i = 1
    if exe.lower().startswith('python'):
        while i < len(argv) and argv[i].startswith('-'):
            i += 1
        if i < len(argv):
            for suffix, kind in SCRIPTS.items():
                if argv[i].endswith(suffix):
                    return kind, next((t for t in argv[i + 1:] if not t.startswith('-')), None)
    elif exe in ('zsh', 'bash', 'sh'):
        if len(argv) > 1 and argv[1].endswith('explainer-video/tools/make-video.sh'):
            return 'render', argv[2] if len(argv) > 2 else None
    elif exe in ('node', 'npm', 'npx'):
        for j, t in enumerate(argv):
            if 'hyperframes' in t and 'render' in argv[j + 1:]:
                k = argv.index('render', j + 1)
                p = argv[k + 1] if k + 1 < len(argv) else None
                return 'hyperframes render', p
    return None


def jobs(own_proj=None, ps_text=None, cwd_of=None):
    ps_text = _ps() if ps_text is None else ps_text
    cwd_of = cwd_of or _cwd
    skip = {os.getpid(), os.getppid()}
    own = os.path.realpath(own_proj) if own_proj else None
    out = []
    for line in ps_text.splitlines():
        parts = line.split(None, 2)
        if len(parts) < 3 or not parts[0].isdigit():
            continue
        pid = int(parts[0])
        hit = _classify(parts[2].split())
        if pid in skip or not hit:
            continue
        kind, tok = hit
        proj = _resolve(tok, pid, cwd_of)
        if proj and kind == 'hyperframes render' and proj.endswith('/hf'):
            proj = os.path.dirname(proj)
        if own and proj and os.path.realpath(proj) == own:
            continue
        out.append({'pid': pid, 'kind': kind, 'project': proj})
    return out


def load():
    try:
        return os.getloadavg()[0], os.cpu_count()
    except OSError:
        return 0.0, os.cpu_count()


def summary(own_proj=None, **kw):
    js = jobs(own_proj, **kw)
    l1, n = load()
    if not js:
        return f'no other explainer jobs on this Mac; load average {l1:.1f} on {n} cores'
    seen, parts = set(), []
    for j in js:
        key = (j['project'], 'render' if 'render' in j['kind'] else j['kind'])
        if j['project'] and key in seen:
            continue
        seen.add(key)
        kind = 'render' if j['kind'] == 'hyperframes render' else j['kind']
        parts.append(f'{kind} of {j["project"] or "an unknown project"} (pid {j["pid"]})')
    return (f'other jobs on this Mac: {", ".join(parts)}; load average {l1:.1f} on {n} cores: voicing and rendering '
            'will run slower (2026-11-23: 17 to 29 s a line instead of 11)')


if __name__ == '__main__':
    print(summary(sys.argv[1] if len(sys.argv) > 1 else None))
