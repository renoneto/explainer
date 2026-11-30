"""Cheap static checks on the scene files (hf/compositions/<id>.html) that `hyperframes check` cannot know about.
Per scene it reports:
  1. a number in a line's subtitle that is not in the scene's on-screen text (the voice says it, the screen must show it);
  2. a number on screen that is in neither the script (narration.json) nor the source (narration.json "source", a
     path beside it); in a scene that shows an "Example value" label it is a note, not a problem;
  3. an id that does not start with "<id>-" (copies of one registry block in two scenes must not collide), or an id
     used twice anywhere in the project;
  4. a scene file whose root or timeline key is not its own id;
  5. a beat placed at a fixed second (tl.to(..., 4.2)): it would not follow its words after a re-voice; use
     WORD('<id>', 'words', offset), AT('<id>', line, offset) or END('<id>', before).
Reads files only (well under a second). Exit status 1 when anything but a note is reported.
Usage: python3 probe_scenes.py <project> [scene_id ...]"""
import html, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numwords import numbers, same  # noqa: E402

CALL = re.compile(r'\btl\.(?:to|from|fromTo|set|call|add|addLabel)\(')


def screen_text(doc):
    """The visible words a scene writes in its markup (styles, scripts and tags removed)."""
    body = re.sub(r'<style.*?</style>|<script.*?</script>|<!--.*?-->', ' ', doc, flags=re.S)
    # A code morph draws independent tokens. Read the two exact snippets, not the order of those spans.
    body = re.sub(r'<pre\b[^>]*\bdata-ev-before="([^"]*)" data-ev-after="([^"]*)"[^>]*>.*?</pre>',
                  lambda m: f'\n{m[1]}\n{m[2]}\n', body, flags=re.S)
    # Matching splits one value into animated runs, which are not individual source numbers.
    body = re.sub(r'<span data-ev-match-text="([^"]*)"[^>]*>.*?</span>',
                  lambda m: f'\n{m[1]}\n', body, flags=re.S)
    return html.unescape(re.sub(r'<[^>]+>', ' ', body))


def top_args(s, i):
    """Top-level arguments of the call whose '(' is at s[i - 1]; returns (args, end index)."""
    depth, args, cur, q = 0, [], '', None
    while i < len(s):
        ch = s[i]
        if q:
            cur += ch
            if ch == '\\':
                cur += s[i + 1]; i += 1
            elif ch == q:
                q = None
        elif ch in '\'"`':
            q = ch; cur += ch
        elif ch in '([{':
            depth += 1; cur += ch
        elif ch in ')]}':
            if depth == 0:
                args.append(cur.strip())
                return args, i
            depth -= 1; cur += ch
        elif ch == ',' and depth == 0:
            args.append(cur.strip()); cur = ''
        else:
            cur += ch
        i += 1
    return args, i


def fixed_beats(doc):
    js = ' '.join(re.findall(r'<script>(.*?)</script>', doc, flags=re.S))
    out = []
    for m in CALL.finditer(js):
        args, _ = top_args(js, m.end())
        if len(args) >= 2 and re.fullmatch(r'\d+(\.\d+)?', args[-1]) and float(args[-1]) > 0:
            out.append(js.count('\n', 0, m.start()) + 1)
    return out


def main():
    proj, only = os.path.abspath(sys.argv[1]), set(sys.argv[2:])
    nar = json.load(open(f'{proj}/narration.json'))
    src = nar.get('source')
    known_nums = numbers(' '.join(ln.get('show', '') for s in nar['scenes'] for ln in s['lines']))
    if src and os.path.exists(os.path.join(proj, src)):
        known_nums += numbers(open(os.path.join(proj, src)).read(), source=True)
    comp = f'{proj}/hf/compositions'
    seen_ids, problems, notes = {}, 0, 0
    files = {s['id']: f'{comp}/{s["id"]}.html' for s in nar['scenes']}
    for f in os.listdir(comp):
        if f.endswith('.html'):
            for i in re.findall(r'(?<![\w-])id="([^"]+)"', open(f'{comp}/{f}').read()):
                if i != 'root':
                    seen_ids.setdefault(i, set()).add(f)
    for s in nar['scenes']:
        sid = s['id']
        if only and sid not in only:
            continue
        if not os.path.exists(files[sid]):
            print(f'{sid}: no scene file {files[sid]} (run hf_build.py)')
            problems += 1
            continue
        doc = open(files[sid]).read()
        text, out = screen_text(doc), []
        on_screen = numbers(text)
        for n, ln in enumerate(s['lines']):
            for v in numbers(ln.get('show', '')):
                if not any(same(x, v) for x in on_screen):
                    out.append(('problem', f'line {n}: the subtitle and voice give {v:g}, but the scene never shows it'))
        example = re.search(r'example value', text, re.I)
        for v in sorted(set(on_screen)):
            if not any(same(v, k) or same(k, v) for k in known_nums):
                out.append(('note' if example else 'problem',
                            f'{v:g} is on screen but in neither the script nor the source' +
                            (' (the scene has an "Example value" label: check it sits on this number)' if example else '')))
        for i in re.findall(r'(?<![\w-])id="([^"]+)"', doc):
            if i != 'root' and not i.startswith(sid + '-'):
                out.append(('problem', f'id "{i}" does not start with "{sid}-"'))
            elif len(seen_ids.get(i, ())) > 1:
                out.append(('problem', f'id "{i}" is also used in {sorted(seen_ids[i] - {sid + ".html"})}'))
        if f'data-composition-id="{sid}"' not in doc or not re.search(r'__timelines\[\s*["\']' + re.escape(sid) + r'["\']\s*\]', doc):
            out.append(('problem', f'the root needs data-composition-id="{sid}" and the timeline window.__timelines["{sid}"]'))
        beats = fixed_beats(doc)
        if beats:
            out.append(('problem', f'{len(beats)} beats at a fixed second (script lines {beats[:8]}): use WORD, AT or END'))
        if out:
            print(f'{sid}:')
            for kind, msg in out:
                print(f'  {"note: " if kind == "note" else ""}{msg}')
            problems += sum(k == 'problem' for k, _ in out)
            notes += sum(k == 'note' for k, _ in out)
    n = len([s for s in nar['scenes'] if not only or s['id'] in only])
    print(f'{n} scenes probed, {problems} problems' + (f', {notes} notes' if notes else ''))
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
