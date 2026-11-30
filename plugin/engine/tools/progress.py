"""Say where a run is and how long is left. Every pipeline step writes <project>/progress.json, so one read answers it.
Writing never raises into the caller: a progress failure must not stop a voice run or a render.
Usage: python3 progress.py <project>                           print the status
       python3 progress.py <project> set <step> [<done> <total>] [--note TEXT] [--pid PID]
       python3 progress.py <project> finish <step> [--note TEXT]
       python3 progress.py <project> stop                     stop this project's running step by its recorded pid (exit 1 if none)
       python3 progress.py <project> estimate                 print and store an up-front time estimate (voices and renders nothing)
Stopping by the recorded pid touches only this project's run; pkill -f on the script name also kills another film's."""
import json, os, signal, subprocess, sys, wave
from datetime import datetime

# Seconds per line to voice. VOICE_IDLE_S: Ming at default priority, measured 2026-11-19 (11 lines in 119 s).
# VOICE_SHARED_S: while another film was voicing at --fast, 2026-11-23 (medians 17 to 29 s per clip).
VOICE_IDLE_S = 11
VOICE_SHARED_S = 25
# Render seconds per second of film. Looks quality, idle-ish machine, 2026-11-05: 246 s for 253 s.
# Delivery quality with another render on the Mac, 2026-11-23: 722 s for 541.5 s.
RENDER_S_PER_FILM_S = (1.0, 1.35)
KEEP = 30


def _now():
    return datetime.now()


def _iso(t=None):
    return (t or _now()).isoformat(timespec='seconds')


def _path(proj):
    return os.path.join(proj, 'progress.json')


def read(proj):
    try:
        return json.load(open(_path(proj)))
    except (OSError, ValueError):
        return None


def _save(proj, d):
    try:
        tmp = _path(proj) + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _path(proj))
    except (OSError, ValueError, TypeError):
        pass


def _running(d):
    return bool(d.get('step')) and d.get('state') == 'running'


def write(proj, step, done=None, total=None, note=None, pid=None):
    try:
        d = read(proj) or {}
        steps = d.get('steps', [])
        now = _iso()
        if _running(d) and d['step'] == step:
            started = d['started']
            note = d.get('note') if note is None else note
            pid = d.get('pid') if pid is None else pid
        else:
            if _running(d):
                steps.append({k: d.get(k) for k in ('step', 'started', 'done', 'total', 'note')} | {'finished': now})
            started = now
            pid = os.getpid() if pid is None else pid
        eta = None
        if done and total:
            el = (datetime.fromisoformat(now) - datetime.fromisoformat(started)).total_seconds()
            eta = round(el / done * (total - done))
        new = {'step': step, 'state': 'running', 'pid': pid, 'started': started, 'updated': now,
               'done': done, 'total': total, 'note': note, 'eta_s': eta, 'steps': steps[-KEEP:]}
        if d.get('estimate'):
            new['estimate'] = d['estimate']
        _save(proj, new)
    except Exception:
        pass


def finish(proj, step, note=None):
    try:
        d = read(proj) or {}
        now = _iso()
        if d.get('step') == step and d.get('state') == 'running':
            rec = {'step': step, 'started': d.get('started'), 'finished': now, 'done': d.get('done'),
                   'total': d.get('total'), 'note': note if note is not None else d.get('note')}
        else:
            rec = {'step': step, 'started': now, 'finished': now, 'done': None, 'total': None, 'note': note}
            if _running(d):  # a sub-step (hf_build inside make-video): log it, keep the running step current
                _save(proj, d | {'steps': ((d.get('steps') or []) + [rec])[-KEEP:]})
                return
        steps = (d.get('steps') or []) + [rec]
        new = {'step': step, 'state': 'done', 'pid': d.get('pid') if d.get('step') == step else None,
               'started': rec['started'], 'updated': now, 'done': rec['done'], 'total': rec['total'],
               'note': rec['note'], 'eta_s': None, 'steps': steps[-KEEP:]}
        if d.get('estimate'):
            new['estimate'] = d['estimate']
        _save(proj, new)
    except Exception:
        pass


def _alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, TypeError, ValueError, OverflowError):
        return pid is not None
    return True


def _dur(s):
    s = round(s)
    return f'{s} s' if s < 60 else f'{round(s / 60)} min'


def _hm(iso):
    try:
        return datetime.fromisoformat(iso).strftime('%H:%M')
    except (TypeError, ValueError):
        return '?'


def status(proj, now=None):
    d = read(proj)
    if d is None:
        return f'no progress.json yet in {proj}'
    now = now or _now()
    out = []
    if _running(d):
        step, pid = d['step'], d.get('pid')
        prog = f' at {d["done"]} of {d["total"]}' if d.get('done') is not None and d.get('total') else ''
        if not _alive(pid):
            out.append(f'{step}: STOPPED{prog} (pid {pid} is not running)')
        else:
            of = f': {d["done"]} of {d["total"]}' if prog else ': running'
            so_far = (now - datetime.fromisoformat(d['started'])).total_seconds()
            eta = f', about {_dur(d["eta_s"])} left' if d.get('eta_s') is not None else ''
            out.append(f'{step}{of}, started {_hm(d["started"])}, {_dur(so_far)} so far{eta} (pid {pid})')
        if d.get('note'):
            out.append(f'  note: {d["note"]}')
    for s in d.get('steps', []):
        try:
            secs = (datetime.fromisoformat(s['finished']) - datetime.fromisoformat(s['started'])).total_seconds()
            out.append(f'  done: {s["step"]} {_hm(s["started"])} to {_hm(s["finished"])} ({_dur(secs)})')
        except (KeyError, TypeError, ValueError):
            out.append(f'  done: {s.get("step")}')
    if d.get('estimate'):
        out.append(d['estimate'])
    return '\n'.join(out) or f'progress.json in {proj} has no steps yet'


def _film_s(proj, nar):
    try:
        return float(json.load(open(f'{proj}/timing/timeline.json'))['total']), None
    except (OSError, ValueError, KeyError, TypeError):
        pass
    words = sum(len(l['say'].split()) for s in nar['scenes'] for l in s['lines'])
    return words / 2.0 + 1.3 * len(nar['scenes']) + 0.35 * sum(len(s['lines']) for s in nar['scenes']), 1


def estimate(proj):
    proj = os.path.abspath(proj)
    nar = json.load(open(f'{proj}/narration.json'))
    todo = total = 0
    for s in nar['scenes']:
        for n, line in enumerate(s['lines']):
            total += 1
            base = f'{proj}/audio/{s["id"]}/{n:02d}'
            try:
                ok = os.path.exists(base + '.wav') and \
                    [w[0] for w in json.load(open(base + '.words.json'))['words']] == line['say'].split()
            except (OSError, ValueError, KeyError, TypeError, IndexError):
                ok = False
            todo += not ok
    film, _ = _film_s(proj, nar)
    try:
        import busy
        other = busy.summary(proj)
    except Exception:
        other = 'unknown'
    m = lambda s: max(1, round(s / 60))
    lo, hi = film * RENDER_S_PER_FILM_S[0], film * RENDER_S_PER_FILM_S[1]
    text = (f'estimate for {proj}: {todo} of {total} lines to voice: about {m(todo * VOICE_IDLE_S)} min '
            f'({m(todo * VOICE_SHARED_S)} min if another film is voicing); render of {int(film // 60)}:{int(film % 60):02d} '
            f'of film: about {m(lo)} to {m(hi)} min; other jobs: {other}')
    d = read(proj) or {'step': None, 'state': 'done', 'steps': []}
    d['estimate'] = text
    _save(proj, d)
    return text


def stop(proj):
    d = read(proj)
    if not d or not _running(d) or not _alive(d.get('pid')):
        print('nothing to stop: no running step with a live pid')
        return 1
    pid = int(d['pid'])
    cmd = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True).stdout.strip()
    if 'explainer-video' not in cmd and 'make-video.sh' not in cmd:
        print(f'refusing: pid {pid} is running "{cmd}", not an explainer-video job (the pid may have been reused)')
        return 1
    subprocess.run(['pkill', '-TERM', '-P', str(pid)])
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
    print(f'stopped {d["step"]} (pid {pid}) and its child processes')
    return 0


def _opt(args, flag):
    if flag in args:
        i = args.index(flag)
        v = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
        return v


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    proj, cmd, rest = a[0], (a[1] if len(a) > 1 else None), a[2:]
    if cmd is None:
        print(status(proj))
    elif cmd == 'set' and rest:
        note, pid = _opt(rest, '--note'), _opt(rest, '--pid')
        nums = [int(x) for x in rest[1:3] if x.lstrip('-').isdigit()]
        write(proj, rest[0], *(nums if len(nums) == 2 else []), note=note, pid=int(pid) if pid and pid.isdigit() else None)
    elif cmd == 'finish' and rest:
        finish(proj, rest[0], note=_opt(rest, '--note'))
    elif cmd == 'stop':
        sys.exit(stop(proj))
    elif cmd == 'estimate':
        print(estimate(proj))
    else:
        print(f'unknown command: {cmd}')


if __name__ == '__main__':
    main()
