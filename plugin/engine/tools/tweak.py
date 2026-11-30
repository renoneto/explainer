"""One command for a small change to a finished film: re-word, re-voice or rename, then run only the steps the
edit needs, in order. Never renders the film (make-video.sh does that: it re-renders only chapters whose scene or
spoken words changed, and re-burns the subtitle and timeline overlay where it changed).
  narration.json written -> (a spoken line changed: voice.py --fast, words.py) -> (any text changed: align.py)
  -> hf_build.py -> check_script.py -> check_anchors.py <touched> -> probe_scenes.py <touched>
  -> review_pack.py <touched> (a still per line of the touched scenes, into review/)
Stops at the first failing step and names it (exit 1). Progress goes to <project>/progress.json (step tweak, then each step's own). On success prints the still paths, then "doc sync: <scene ids>".
edits.json: {"lines": [{"scene": "map", "line": 2, "say": "...", "show": "..."}],
             "rename": [{"from": "Pretraining", "to": "Pre-training"}]}
  line is 0-based; say and show are each optional. A rename changes on-screen text only: subtitles (show), the
  film's mast and each scene's name, kick and section in narration.json, and the visible text of the scene files
  (hf/compositions/<id>.html: text between tags and string literals in their script). Spoken text (say), ids,
  classes and WORD/AT anchor phrases never change. Every entry is checked before any file is written, and
  narration.json keeps its indent, so an edit changes only the edited lines.
Usage: python3 tweak.py <project> <edits.json>"""
import glob, json, os, re, subprocess, sys
try: import progress
except ImportError: progress = None

TOOLS = os.path.dirname(os.path.abspath(__file__))
MLX_PY = os.path.expanduser('~/.local/share/uv/tools/mlx-audio/bin/python')

STRING = re.compile(r"//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`", re.S)
CLASS_ATTR = re.compile(r'''(class=\\?["'])(.*?)(\\?["'])''', re.S)
ANCHOR_ARGS = r"(?:WORD|AT)"


def _wrappers(js):
    """Names of local helpers defined as `const W = (p, o) => WORD('id', p, ...)`: their first argument is an anchor."""
    return set(re.findall(r"const\s+(\w+)\s*=\s*\([^)]*\)\s*=>\s*" + ANCHOR_ARGS + r"\(", js))


def apply_rename(js_text, old, new, keys=False):
    """Replace old with new inside string literals only, except the 1st and 2nd argument of WORD( / AT( (and of a
    local helper that wraps them), the value of class="..." and `class:` keys, and comments. keys=True also leaves a
    string that is an object key (followed by a colon) alone."""
    names = '|'.join([ANCHOR_ARGS] + [re.escape(n) for n in sorted(_wrappers(js_text))])
    arg1 = re.compile(r"(?:\b(?:" + names + r")\(\s*)$")
    arg2 = re.compile(r"\b" + ANCHOR_ARGS + r"\(\s*(?:'[^']*'|\"[^\"]*\"|\w+)\s*,\s*$")
    class_key = re.compile(r"\bclass\s*:\s*$")

    def sub(m):
        lit = m.group(0)
        if lit.startswith(('//', '/*')) or old not in lit:
            return lit
        before = js_text[max(0, m.start() - 200):m.start()]
        if arg1.search(before) or arg2.search(before) or class_key.search(before):
            return lit
        if keys and re.match(r'\s*:', js_text[m.end():m.end() + 20]):
            return lit
        parts, last = [], 0
        for c in CLASS_ATTR.finditer(lit):  # keep class="..." values as they are
            parts.append(lit[last:c.start(2)].replace(old, new))
            parts.append(c.group(2))
            last = c.end(2)
        parts.append(lit[last:].replace(old, new))
        return ''.join(parts)

    return STRING.sub(sub, js_text)


SCRIPT = re.compile(r'(<script[^>]*>)(.*?)(</script>)', re.S)
STYLE_OR_TAG = re.compile(r'<style.*?</style>|<!--.*?-->|<[^>]+>', re.S)


def rename_html(doc, old, new):
    """Rename in a scene file's visible text (between tags) and in its script's string literals (apply_rename);
    tags with their ids, classes and attributes, styles and comments stay as they are."""
    out, last = [], 0
    for m in SCRIPT.finditer(doc):
        out.append(_rename_markup(doc[last:m.start()], old, new))
        out.append(m.group(1) + apply_rename(m.group(2), old, new) + m.group(3))
        last = m.end()
    out.append(_rename_markup(doc[last:], old, new))
    return ''.join(out)


def _rename_markup(part, old, new):
    out, last = [], 0
    for m in STYLE_OR_TAG.finditer(part):
        out.append(part[last:m.start()].replace(old, new))
        out.append(m.group(0))
        last = m.end()
    out.append(part[last:].replace(old, new))
    return ''.join(out)


SHARED = {'frame.html', 'subs.html'}


def scene_files(proj):
    return [f for f in sorted(glob.glob(f'{proj}/hf/compositions/*.html')) if os.path.basename(f) not in SHARED]


def dump_like(raw, data):
    """json text for data in the layout of raw (indent or compact, ascii escapes, trailing newline)."""
    ind = re.search(r'\n([ \t]+)\S', raw)
    if ind:
        kw = {'indent': '\t' if ind.group(1).startswith('\t') else len(ind.group(1))}
    else:
        kw = {'separators': (', ', ': ') if re.search(r'[,:] ', raw) else (',', ':')}
    out = json.dumps(data, ensure_ascii=bool(re.search(r'\\u[0-9a-fA-F]{4}', raw)), **kw)
    return out + ('\n' if raw.endswith('\n') else '')


def run_step(name, cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout or '') + (r.stderr or '')
    if out.strip():
        print(out.rstrip())
    if r.returncode != 0:
        print(f'FAILED: {name} (exit {r.returncode}). Nothing after it was run.')
        sys.exit(1)
    return r.stdout or ''


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    proj, edits = os.path.abspath(sys.argv[1]), json.load(open(sys.argv[2]))
    raw = open(f'{proj}/narration.json').read()
    nar = json.loads(raw)
    by_id = {s['id']: s for s in nar['scenes']}

    # Check every entry first: nothing is written until all of them are good.
    for e in edits.get('lines', []):
        if not isinstance(e, dict) or not isinstance(e.get('scene'), str) or not isinstance(e.get('line'), int):
            sys.exit(f'bad edit {e!r}: each line edit needs "scene" (text) and "line" (a whole number, 0-based)')
        s = by_id.get(e['scene'])
        if s is None or not 0 <= e['line'] < len(s['lines']):
            sys.exit(f"no line {e['line']} in scene {e['scene']}")
        for k in ('say', 'show'):
            if k in e and not isinstance(e[k], str):
                sys.exit(f'bad edit {e!r}: "{k}" must be text')
    for r in edits.get('rename', []):
        if not isinstance(r, dict) or not isinstance(r.get('from'), str) or not r['from'] or not isinstance(r.get('to'), str):
            sys.exit(f'bad rename {r!r}: needs "from" and "to" text')

    say_changed, touched = False, []

    def touch(sid):
        if sid not in touched:
            touched.append(sid)

    named = []  # scenes the edits name, changed or not, for a re-run after a failed check
    for e in edits.get('lines', []):
        ln = by_id[e['scene']]['lines'][e['line']]
        before = dict(ln)
        for k in ('say', 'show'):
            if k in e:
                ln[k] = e[k]
        if e['scene'] not in named:
            named.append(e['scene'])
        if ln != before:
            say_changed |= ln['say'] != before['say']
            touch(e['scene'])

    text_changed, all_ids = bool(touched), [s['id'] for s in nar['scenes']]
    for r in edits.get('rename', []):
        if isinstance(nar.get('mast'), str) and r['from'] in nar['mast']:
            nar['mast'] = nar['mast'].replace(r['from'], r['to'])
            text_changed = True
            touch(all_ids[0])  # every chapter shows it; one still is enough to see it
            print('mast changed: no chapter re-renders; make-video.sh burns the overlay into every chapter again')
        for s in nar['scenes']:
            for ln in s['lines']:
                if r['from'] in ln.get('show', ''):
                    ln['show'] = ln['show'].replace(r['from'], r['to'])
                    text_changed = True
                    touch(s['id'])
            for k in ('name', 'kick', 'section'):  # align.py copies these into the timeline (chapter names, masthead, sections)
                if isinstance(s.get(k), str) and r['from'] in s[k]:
                    s[k] = s[k].replace(r['from'], r['to'])
                    text_changed = True
                    touch(s['id'])
                    if k != 'kick':
                        print(f'chapter {k} changed: no chapter re-renders; make-video.sh burns the timeline overlay into every chapter again')
        for f in scene_files(proj):
            doc = open(f).read()
            out = rename_html(doc, r['from'], r['to'])
            if out != doc:
                open(f, 'w').write(out)
                touch(os.path.basename(f)[:-5])

    open(f'{proj}/narration.json', 'w').write(dump_like(raw, nar))
    if not touched:  # a re-run of edits already written (a check failed last time): run the checks again
        for r in edits.get('rename', []):
            for s in nar['scenes']:
                f = f"{proj}/hf/compositions/{s['id']}.html"
                if any(r['to'] in ln.get('show', '') for ln in s['lines']) or any(r['to'] in str(s.get(k, '')) for k in ('name', 'kick', 'section')) \
                        or (os.path.exists(f) and r['to'] in open(f).read()):
                    named.append(s['id'])
        touched = list(dict.fromkeys(named))
        if not touched:
            sys.exit('the edit changed nothing')
        print('already applied, re-running checks')
        say_changed = any('say' in e for e in edits.get('lines', []))
        text_changed = True

    if progress:
        progress.write(proj, 'tweak', note=' '.join(touched))
    if say_changed:
        run_step('voice.py', [MLX_PY, f'{TOOLS}/voice.py', proj, '--fast'])
        run_step('words.py', [MLX_PY, f'{TOOLS}/words.py', proj, '--fast'])
    if text_changed:
        run_step('align.py', ['python3', f'{TOOLS}/align.py', proj])
    run_step('hf_build.py', ['python3', f'{TOOLS}/hf_build.py', proj])
    run_step('check_script.py', ['python3', f'{TOOLS}/check_script.py', proj])
    run_step('check_anchors.py', ['python3', f'{TOOLS}/check_anchors.py', proj, *touched])
    run_step('probe_scenes.py', ['python3', f'{TOOLS}/probe_scenes.py', proj, *touched])
    run_step('review_pack.py', ['python3', f'{TOOLS}/review_pack.py', proj, *touched])  # prints the still paths
    if progress:
        progress.finish(proj, 'tweak', note=' '.join(touched))
    print('doc sync: ' + ' '.join(touched))


if __name__ == '__main__':
    main()
