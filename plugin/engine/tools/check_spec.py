"""Check chapter specs (<project>/specs/<scene>.json) before spec_build.py writes any scene, in well under a second.
Each problem names the scene, the beat and its line:
  - schema: unknown keys, templates, variants and slots; missing or empty required slots; wrong types; slot length limits;
  - anchors: every phrase is spoken in its beat's own line (or the line it names);
  - numbers: every number on screen is in the script or the source, and every number a subtitle gives is on screen
    (the probe_scenes.py rules, on the spec's own text);
  - icons are files in templates/icons/lucide/, tones are palette meanings (accent, main, wrong, right, ink);
  - every narration line has a beat or a reveal; every rail chip is lit; reveal parts and emphasis targets exist;
  - html beats: no <script>, every id and class starts with "<scene>-"; at most 3 camera moves.
Warnings (not failures): items that land together, cards that echo a subtitle, and long visual holds.
Exit status 1 when anything but a warning is reported.
Usage: python3 check_spec.py <project> [scene ...]"""
import json, os, re, sys
from bisect import bisect_left
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_beats as B  # noqa: E402
import sfx  # noqa: E402
from numwords import NUM, numbers, same  # noqa: E402
from probe_scenes import CALL, top_args  # noqa: E402

TOP_KEYS = {'$schema', 'scene', 'headline', 'rail', 'beats', 'note'}
BEAT_KEYS = {'line', 'template', 'variant', 'slots', 'in', 'at', 'reveal', 'emphasis', 'exit_prev', 'camera', 'html', 'id',
             'rail', 'note'}
MOVES = ('dim', 'highlight', 'ring', 'badge', 'strike', 'swap', 'settle', 'mark', 'fixed')
MARK_STYLES = ('ring', 'underline', 'arrow', 'strike')
PAIRED_EXITS = ('grow', 'focus', 'match')
EXITS = ('dim', 'blur', 'corner', 'keep', *PAIRED_EXITS)
HEADLINE_MAX, RAIL_MAX, RAIL_LEN = 42, 4, 22
SFX_WINDOW, SFX_LIMIT = 10, 5  # the v27 reference cut peaks at 5 in any 10 seconds


class Shown(list):
    """Texts the spec puts on screen, each remembered with the beat that shows it (for error messages)."""
    def __init__(self, owner):
        super().__init__()
        self.owner, self.at = owner, []

    def append(self, v):
        super().append(v)
        self.at.append(self.owner.cur)

    def __iadd__(self, vs):
        for v in vs:
            self.append(v)
        return self


class Checker:
    def __init__(self, proj, nar, sid, spec):
        self.proj, self.nar, self.sid, self.spec = proj, nar, sid, spec
        self.errors, self.warnings, self.cur = [], [], sid
        self.shown = Shown(self)
        self.code_text = Shown(self)
        self.icons = B.icon_names()

    def err(self, where, msg):
        self.errors.append(f'{where}: {msg}')

    # ------------------------------------------------------------------------------------------- slot values
    def anchor(self, where, a):
        ok = isinstance(a, str) or (isinstance(a, dict) and set(a) <= {'word', 'offset', 'line'} and
                                    ('word' in a or 'line' in a))
        if not ok:
            self.err(where, f'an anchor is a phrase, {{"word", "offset"}} or {{"line", "offset"}}, not {json.dumps(a)[:60]}')
        elif isinstance(a, dict) and 'offset' in a and not isinstance(a['offset'], (int, float)):
            self.err(where, 'offset must be a number of seconds')

    def value(self, where, key, rule, v):
        t = rule['type']
        if t == 'text':
            if not isinstance(v, str):
                return self.err(where, f'{key} must be text')
            if not v.strip():
                return self.err(where, f'{key} is empty')
            if len(v) > rule['max']:
                self.err(where, f'{key} is {len(v)} characters; the limit is {rule["max"]} (shorten it so it fits the frame)')
            self.shown.append(v)
        elif t == 'code':
            if not isinstance(v, str):
                return self.err(where, f'{key} must be code text')
            if len(v) > 720:
                self.err(where, f'{key} is {len(v)} characters; the limit is 720 (use a shorter excerpt)')
            self.shown.append(v)
            self.code_text.append(v)
        elif t == 'icon':
            if not isinstance(v, str) or v not in self.icons:
                self.err(where, f'icon "{v}" is not a Lucide icon in templates/icons/lucide/')
        elif t == 'tone':
            if v not in B.TONES:
                self.err(where, f'tone "{v}" is not a palette meaning ({", ".join(B.TONES)})')
        elif t == 'number':
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                self.err(where, f'{key} must be a number')
        elif t == 'integer':
            if type(v) is not int or v < rule['min'] or (rule['max'] is not None and v > rule['max']):
                limit = f'{rule["min"]} to {rule["max"]}' if rule['max'] is not None else f'{rule["min"]} or more'
                self.err(where, f'{key} must be a whole number ({limit})')
        elif t == 'bool':
            if not isinstance(v, bool):
                self.err(where, f'{key} must be true or false')
        elif t == 'enum':
            if v not in rule['values']:
                self.err(where, f'{key} "{v}" is not one of {", ".join(rule["values"])}')
        elif t == 'anchor':
            self.anchor(f'{where}: {key}', v)
        elif t == 'numbers':
            if not (isinstance(v, list) and len(v) == rule['len'] and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)):
                self.err(where, f'{key} must be a list of {rule["len"]} numbers')
        elif t == 'texts':
            if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
                return self.err(where, f'{key} must be a list of texts')
            if rule.get('len') and len(v) != rule['len']:
                self.err(where, f'{key} must have {rule["len"]} texts')
            if len(v) < rule.get('least', 0):
                self.err(where, f'{key} needs at least {rule["least"]} texts')
            if rule.get('most') and len(v) > rule['most']:
                self.err(where, f'{key} has {len(v)} texts; the limit is {rule["most"]}')
            for x in v:
                if len(x) > rule['max']:
                    self.err(where, f'{key} text "{x[:30]}" is {len(x)} characters; the limit is {rule["max"]}')
            self.shown += v
        elif t == 'card':
            if not isinstance(v, dict):
                return self.err(where, f'{key} must be an object')
            self.slots(f'{where}: {key}', rule['of'], v)
        elif t == 'items':
            if not isinstance(v, list):
                return self.err(where, f'{key} must be a list')
            if not rule['min'] <= len(v) <= rule['max']:
                self.err(where, f'{key} has {len(v)} entries; it takes {rule["min"]} to {rule["max"]}')
            for i, it in enumerate(v):
                if not isinstance(it, dict):
                    self.err(where, f'{key}[{i}] must be an object')
                else:
                    self.slots(f'{where}: {key}[{i}]', rule['of'], it)

    def slots(self, where, rules, given):
        for k in given:
            if k not in rules:
                self.err(where, f'unknown slot "{k}" (this template takes: {", ".join(rules) or "none"})')
        for k, rule in rules.items():
            if k in given:
                self.value(where, k, rule, given[k])
            elif rule.get('required'):
                self.err(where, f'missing required slot "{k}"')

    # ------------------------------------------------------------------------------------------- the spec
    def run(self):
        sp, sid = self.spec, self.sid
        if not isinstance(sp, dict):
            return self.err(sid, f'the spec is not a JSON object ({sp})')
        for k in sp:
            if k not in TOP_KEYS:
                self.err(sid, f'unknown key "{k}" (a spec has: scene, headline, rail, beats)')
        if sp.get('scene') != sid:
            self.err(sid, f'"scene" is "{sp.get("scene")}" but the file is specs/{sid}.json')
        scenes = {s['id']: s for s in self.nar['scenes']}
        if sid not in scenes:
            return self.err(sid, 'no scene with this id in narration.json')
        lines = scenes[sid]['lines']
        h = sp.get('headline')
        if not isinstance(h, str) or not h.strip():
            self.err(sid, 'headline is missing or empty (a claim, not a label)')
        elif len(h) > HEADLINE_MAX:
            self.err(sid, f'headline is {len(h)} characters; the limit is {HEADLINE_MAX} (it is one line of 84 px type)')
        else:
            self.shown.append(h)
        rail = sp.get('rail', [])
        if not isinstance(rail, list) or len(rail) > RAIL_MAX or not all(isinstance(t, str) and t.strip() and len(t) <= RAIL_LEN for t in rail):
            self.err(sid, f'rail is a list of at most {RAIL_MAX} step labels, each at most {RAIL_LEN} characters')
        else:
            self.shown += rail
        beats = sp.get('beats')
        if not isinstance(beats, list) or not beats:
            return self.err(sid, 'beats must be a non-empty list')
        last, moves = -1, 0
        for k, b in enumerate(beats):
            if not isinstance(b, dict):
                self.err(f'{sid} beat {k}', 'a beat is an object')
                continue
            line = b.get('line')
            where = f'{sid} beat {k} (line {line})'
            self.cur = where
            for key in b:
                if key not in BEAT_KEYS:
                    self.err(where, f'unknown key "{key}"')
            if not isinstance(line, int) or isinstance(line, bool) or not 0 <= line < len(lines):
                self.err(where, f'line must be 0 to {len(lines) - 1} (0-based narration line)')
                continue
            if line < last:
                self.err(where, f'beats go in line order (line {line} comes after line {last})')
            last = line
            tpl = b.get('template')
            if tpl not in B.TEMPLATES:
                self.err(where, f'unknown template "{tpl}" ({", ".join(B.TEMPLATES)})')
                continue
            _, variants, rules, _ = B.TEMPLATES[tpl]
            if 'variant' in b and b['variant'] not in variants:
                self.err(where, f'{tpl} has no variant "{b["variant"]}" ({", ".join(variants)})')
            slots = b.get('slots', {})
            if not isinstance(slots, dict):
                self.err(where, 'slots must be an object')
                slots = {}
            if tpl in ('none', 'html') and slots:
                self.err(where, f'template {tpl} takes no slots')
            self.slots(where, rules, slots)
            self.template_rules(where, tpl, b, slots)
            for key in ('at',):
                if key in b:
                    self.anchor(f'{where}: at', b[key])
            if b.get('exit_prev', 'dim') not in EXITS:
                self.err(where, f'exit_prev "{b.get("exit_prev")}" is not one of {", ".join(EXITS)}')
            elif b.get('exit_prev') in PAIRED_EXITS and (tpl in ('none', 'recap') or b.get('in')):
                self.err(where, f'exit_prev "{b["exit_prev"]}" needs an incoming main beat')
            for i, r in enumerate(b.get('reveal', []) or []):
                if not isinstance(r, dict) or ('part' not in r and 'rail' not in r) or 'at' not in r:
                    self.err(where, f'reveal {i} needs "part" (or "rail") and "at"')
                    continue
                self.anchor(f'{where}: reveal {i}', r['at'])
            for i, e in enumerate(b.get('emphasis', []) or []):
                w = f'{where}: emphasis {i}'
                if not isinstance(e, dict) or e.get('do') not in MOVES or 'at' not in e:
                    self.err(w, f'an emphasis needs "do" ({", ".join(MOVES)}) and "at"')
                    continue
                self.anchor(w, e['at'])
                if e['do'] == 'mark':
                    if e.get('style') not in MARK_STYLES:
                        self.err(w, f'mark style must be {", ".join(MARK_STYLES)}')
                    if isinstance(e['at'], dict) and not e['at'].get('word'):
                        self.err(w, 'a mark needs a spoken word anchor')
                    if e.get('tone', 'ink') not in ('ink', 'accent'):
                        self.err(w, 'mark tone must be ink or accent (ochre is for the answer)')
                    if 'note' in e:
                        self.value(w, 'note', B.TEXT(24), e['note'])
                        if isinstance(e['note'], str) and len(e['note'].splitlines()) > 1:
                            self.err(w, 'mark note must be one line')
                if e['do'] in ('badge', 'swap'):
                    if not isinstance(e.get('text'), str) or not e['text'].strip():
                        self.err(w, f'{e["do"]} needs "text"')
                    elif len(e['text']) > 24:
                        self.err(w, f'{e["do"]} text is {len(e["text"])} characters; the limit is 24')
                    else:
                        self.shown.append(e['text'])
                if e.get('icon') is not None:
                    self.value(w, 'icon', {'type': 'icon'}, e['icon'])
                if e.get('tone') is not None:
                    self.value(w, 'tone', {'type': 'tone'}, e['tone'])
                if e['do'] != 'dim' and not e.get('target'):
                    self.err(w, f'{e["do"]} needs a "target" (a part, e.g. "bars.1")')
            cam = b.get('camera')
            if cam is not None:
                moves += 1
                if not (cam == 'pull' or (isinstance(cam, str) and cam.startswith('push:') and len(cam) > 5)):
                    self.err(where, f'camera is "push:<part>" or "pull", not "{cam}"')
        if moves > 3:
            self.err(sid, f'{moves} camera moves; the limit is 3 a scene')
        if self.errors:
            return
        self.plan_checks(lines)
        self.number_checks(lines)

    def template_rules(self, where, tpl, b, s):
        if tpl == 'html':
            frag = b.get('html')
            if not isinstance(frag, str) or not frag.strip():
                return self.err(where, 'an html beat needs "html", a fragment for this beat only')
            if len(frag) > 8000:
                self.err(where, f'html is {len(frag)} characters; keep a one-off under 8000')
            if re.search(r'<\s*script|\son\w+\s*=', frag, re.I):
                self.err(where, 'html may not contain scripts or event handlers: the scene timeline drives it')
            for i in re.findall(r'\bid="([^"]+)"', frag):
                if not i.startswith(self.sid + '-'):
                    self.err(where, f'html id "{i}" must start with "{self.sid}-"')
            for cl in re.findall(r'\bclass="([^"]+)"', frag):
                for c in cl.split():
                    if not c.startswith(self.sid + '-'):
                        self.err(where, f'html class "{c}" must start with "{self.sid}-"')
            self.shown.append(re.sub(r'<style.*?</style>|<[^>]+>', ' ', frag, flags=re.S))
        elif 'html' in b:
            self.err(where, '"html" belongs to template "html" only')
        if tpl in ('recap', 'quote') and s.get('highlight') and isinstance(s.get('text'), str) and s['highlight'] not in s['text']:
            self.err(where, f'highlight "{s["highlight"]}" is not part of the text')
        if tpl == 'bars':
            for i, it in enumerate(s.get('items', []) if isinstance(s.get('items'), list) else []):
                if isinstance(it, dict) and 'display' not in it and isinstance(it.get('value'), (int, float)):
                    self.shown.append(B.fmt_value(it['value'], s.get('unit', '')))
                if isinstance(it, dict) and isinstance(it.get('value'), (int, float)) and it['value'] < 0:
                    self.err(where, f'items[{i}].value is negative; bars start at 0')
        if tpl == 'table' and isinstance(s.get('columns'), list) and isinstance(s.get('rows'), list):
            columns, rows = s['columns'], s['rows']
            self.code_text += [text for text in columns if isinstance(text, str)]
            for i, row in enumerate(rows):
                cells = row.get('cells') if isinstance(row, dict) else None
                if isinstance(cells, list):
                    if len(cells) != len(columns):
                        self.err(where, f'rows[{i}] has {len(cells)} cells; expected {len(columns)}')
                    self.code_text += [text for text in cells if isinstance(text, str)]
            h = s.get('highlight')
            if isinstance(h, dict) and not all(type(h.get(k)) is int and 0 <= h[k] < size
                                               for k, size in (('row', len(rows)), ('column', len(columns)))):
                self.err(where, 'highlight must name an existing cell (row and column are 0-based)')
        if tpl == 'flow' and isinstance(s.get('edges'), list) and isinstance(s.get('nodes'), list):
            for i, e in enumerate(s['edges']):
                if isinstance(e, dict) and not all(isinstance(e.get(k), int) and 0 <= e[k] < len(s['nodes']) for k in ('from', 'to')):
                    self.err(where, f'edges[{i}] from/to must be node indexes 0 to {len(s["nodes"]) - 1}')
        if tpl == 'flow' and b.get('variant') == 'cycle' and isinstance(s.get('nodes'), list) and len(s['nodes']) < 3:
            self.err(where, 'a cycle needs at least 3 nodes')
        if tpl == 'scale':
            v = b.get('variant', 'range')
            if v in ('range', 'dial') and isinstance(s.get('marks'), list):
                if any(isinstance(m, dict) and not isinstance(m.get('value'), (int, float)) for m in s['marks']):
                    self.err(where, f'every mark of a {v} needs a numeric "value"')
            if v == 'dial' and 'ends' not in s:
                self.err(where, 'a dial needs "ends": [low, high]')
            if 'move' in s and not s.get('marks'):
                self.err(where, 'move needs a mark to move')
        if tpl == 'icon_grid':
            t, l = s.get('total'), s.get('lit')
            if isinstance(t, (int, float)) and isinstance(l, (int, float)) and not (1 <= t <= 100 and 0 <= l <= t):
                self.err(where, 'icon_grid needs 1 <= total <= 100 and 0 <= lit <= total')
        if tpl == 'tests':
            counts = [s[k] for k in ('total', 'passed', 'failed') if k in s and type(s[k]) is int]
            self.shown += [f'{v:,}' for v in counts]
            if type(s.get('total')) is int and type(s.get('passed')) is int and type(s.get('failed', 0)) is int:
                if s['passed'] + s.get('failed', 0) > s['total']:
                    self.err(where, 'tests needs passed plus failed to be no more than total')
        if tpl == 'code':
            if isinstance(s.get('path'), str):
                self.code_text.append(s['path'])
            if isinstance(s.get('before'), str) and isinstance(s.get('after'), str):
                if B.code_lines(s['before']) == B.code_lines(s['after']):
                    self.err(where, 'code before and after must show a change')
        if tpl in ('diff', 'tree'):
            slot, key = ('lines', 'text') if tpl == 'diff' else ('items', 'path')
            values = [it.get(key) for it in s.get(slot, []) if isinstance(it, dict)] if isinstance(s.get(slot), list) else []
            if tpl == 'diff':
                values.append(s.get('path'))
            self.code_text += [v for v in values if isinstance(v, str)]
        if tpl == 'figure' and isinstance(s.get('src'), str):
            path = os.path.join(self.proj, s['src'])
            if not os.path.exists(path):
                self.err(where, f'figure src "{s["src"]}" is not a file in the project')
            else:
                try:
                    B.image_size(path)
                except (OSError, ValueError):
                    self.err(where, f'figure src "{s["src"]}" is not a PNG or JPEG')
            for i, m in enumerate(s.get('marks', []) if isinstance(s.get('marks'), list) else []):
                bx = m.get('box') if isinstance(m, dict) else None
                if isinstance(bx, list) and len(bx) == 4 and not all(0 <= x <= 1 for x in bx if isinstance(x, (int, float))):
                    self.err(where, f'marks[{i}].box is [x, y, w, h] as fractions of the image (0 to 1)')
        if tpl in ('list', 'cards', 'diff', 'tree', 'timeline', 'tests', 'message'):
            slot, _ = B.ITEM_SLOTS[tpl]
            items = s.get(slot)
            timed = {r.get('part') for r in b.get('reveal', []) or [] if isinstance(r, dict)}
            if isinstance(items, list) and len(items) > 1 and not timed and not any(
                    isinstance(it, dict) and it.get('at') for it in items):
                self.warnings.append(f'{where}: {len(items)} {tpl} items have no "at": they stagger evenly, not as each is said')

    def plan_checks(self, lines):
        """Resolve anchors, parts and targets the way spec_build.py will (a dry run of the layout and timeline)."""
        import spec_build
        words = None
        wf = f'{self.proj}/timing/words.json'
        if os.path.exists(wf):
            words = json.load(open(wf))
        try:
            first = self.sid == self.nar['scenes'][0]['id']
            plan = spec_build.Plan(self.spec, self.nar, self.sid, words, self.proj, first=first)
            _, _, js, _ = plan.write()
        except spec_build.SpecError as e:
            return self.errors.append(str(e))
        except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as e:
            return self.errors.append(f'{self.sid}: the spec could not be laid out ({type(e).__name__}: {e})')
        covered, marked = {b.line for b in plan.beats}, set()
        for b in plan.beats:
            covered |= {a.line for a in b.explicit.values()}
            if b.t:
                covered.add(b.t.line)
            for e in b.spec.get('emphasis', []) or []:
                line = plan.sc.anchor(e.get('at'), b.line, 0, '').line
                covered.add(line)
                if e['do'] == 'mark':
                    if line in marked:
                        self.err(f'{self.sid} line {line}', 'use at most one mark per line')
                    marked.add(line)
            for r in b.spec.get('reveal', []) or []:
                covered.add(plan.sc.anchor(r.get('at'), b.line, 0, '').line)
        for n in range(len(lines)):
            if n not in covered:
                self.err(self.sid, f'line {n} ("{lines[n].get("say", "")[:60]}") has no beat or reveal: every line needs a visible change')
        self.subtitle_checks(plan, lines)
        if words and plan.sc.words[self.sid] is words.get(self.sid):
            self.hold_checks(js, words)
            self.sound_density(js, words)

    def sound_density(self, js, words):
        times = sorted(sfx.parse_call(call, self.sid, words, {})[1]
                       for call in sfx.find_calls('\n'.join(js)))
        peak = max((bisect_left(times, t + SFX_WINDOW) - i for i, t in enumerate(times)), default=0)
        if peak > SFX_LIMIT:
            self.warnings.append(f'{self.sid}: {peak} sound cues in {SFX_WINDOW} s (aim for at most {SFX_LIMIT})')

    def subtitle_checks(self, plan, lines):
        def words(text):
            return Counter(re.findall(r"\w+(?:['’]\w+)*", text.casefold().replace('’', "'")))

        subs = [words(line.get('show', '')) for line in lines]
        for b in plan.beats:
            s = b.spec.get('slots', {})
            cards = []
            if b.tpl == 'number':
                cards = [('value', [s.get(k, '') for k in ('over', 'value', 'caption', 'delta')])]
            elif b.tpl == 'cards':
                cards = [(str(i), [it['title'], it.get('text', '')]) for i, it in enumerate(s['items'])
                         if not it.get('takeaway')]
            elif b.tpl in ('split', 'figure'):
                cards = [(part, [s[part].get(k, '') for k in ('label', 'title', 'text')])
                         for part in ('left', 'right', 'side') if part in s]
            elif b.tpl == 'message':
                cards = [(f'bubble.{i}', [it['text']]) for i, it in enumerate(s['items'])]
            elif b.tpl == 'list':
                by_line = {}
                for part, text in [('title', s.get('title', ''))] + [(str(i), it['text']) for i, it in enumerate(s['items'])]:
                    line = b.explicit.get(part, b.t).line
                    by_line.setdefault(line, []).append(text)
                cards = [(f'sheet on line {line}', texts, line) for line, texts in by_line.items()]
            for part, texts, *line_hint in cards:
                line = line_hint[0] if line_hint else b.explicit.get(part, b.t).line
                total = sum(subs[line].values())
                copied = sum((words(' '.join(texts)) & subs[line]).values())
                if copied * 2 > total:
                    self.warnings.append(f'{b.where}: {b.tpl}.{part} repeats {copied}/{total} subtitle words on line {line}; '
                                         'show the values or example instead')

    def hold_checks(self, js, words):
        """Measure gaps between the generated visual tweens, clipped to each spoken line."""
        intervals = []
        for stmt in js:
            for call in CALL.finditer(stmt):
                args, _ = top_args(stmt, call.end())
                if len(args) < 3:
                    continue
                pos = args[-1]
                anchors = sorted((m.start(), m.end(), m[0]) for rx in (sfx.AT_RE, sfx.WORD_RE)
                                 for m in rx.finditer(pos))
                if not anchors:
                    continue
                start = max(sfx.when(a, self.sid, words, {}) for _, _, a in anchors)
                if off := re.search(r'([+-])\s*([\d.]+)$', pos[anchors[-1][1]:]):
                    start += float(off[1] + off[2])
                duration = re.search(r'\bduration:\s*([\d.]+)', args[-2])
                intervals.append((start, start + (float(duration[1]) if duration else 0)))
        intervals.sort()
        for n, line in enumerate(words[self.sid]):
            start, end = line['start'], line['end']
            last, longest = start, 0
            for a, z in intervals:
                if z < start:
                    continue
                if a > end:
                    break
                longest = max(longest, a - last)
                last = max(last, z)
            longest = max(longest, end - last)
            if longest > 5 + 1e-6:
                self.warnings.append(f'{self.sid} line {n}: picture holds still for {longest:.1f}s; add a highlight, mark or swap')

    def number_checks(self, lines):
        nar = self.nar
        known = ' '.join(ln.get('show', '') for s in nar['scenes'] for ln in s['lines'])
        known_nums = numbers(known)
        src = nar.get('source')
        if src and os.path.exists(os.path.join(self.proj, src)):
            source = open(os.path.join(self.proj, src)).read()
            known_nums += numbers(source, source=True)
            known += ' ' + source
        text = ' \n '.join(self.shown)
        on_screen = numbers(text)
        example = re.search(r'example value', text, re.I)
        for v in sorted(set(on_screen)):
            if not any(same(v, k) or same(k, v) for k in known_nums):
                i = next((i for i, t in enumerate(self.shown) if any(same(v, x) for x in numbers(t))), None)
                text, at = (self.shown[i], self.shown.at[i]) if i is not None else ('', self.sid)
                msg = f'{v:g} is on screen ("{text[:40]}") but in neither the script nor the source'
                (self.warnings if example else self.errors).append(f'{at}: {msg}')
        # Unlike prose, code and paths can contain numbers attached to an identifier, a colon or a minus sign.
        known_digits = set(re.findall(r'\d+', known))
        for text, at in zip(self.code_text, self.code_text.at):
            spans = [m.span(1) for m in NUM.finditer(text)]
            missing = {m[0] for m in re.finditer(r'\d+', text) if m[0] not in known_digits
                       and not any(a <= m.start() < z for a, z in spans)}
            for digits in sorted(missing):
                msg = f'{digits} is on screen ("{text[:40]}") but in neither the script nor the source'
                (self.warnings if example else self.errors).append(f'{at}: {msg}')
        for n, ln in enumerate(lines):
            for v in numbers(ln.get('show', '')):
                if not any(same(x, v) for x in on_screen):
                    self.err(self.sid, f'line {n}: the subtitle and voice give {v:g}, but no slot shows it')


def check(proj, sids=None):
    """(errors, warnings) for the specs of the given scenes (default: every spec in <proj>/specs/)."""
    import spec_build
    nar = json.load(open(f'{proj}/narration.json'))
    specs = spec_build.load_specs(proj)
    errors, warnings = [], []
    for sid in sids or list(specs):
        if sid not in specs:
            errors.append(f'{sid}: no spec at specs/{sid}.json')
            continue
        if isinstance(specs[sid], ValueError):
            errors.append(f'{sid}: specs/{sid}.json is not valid JSON ({specs[sid]})')
            continue
        c = Checker(proj, nar, sid, specs[sid])
        c.run()
        errors += c.errors
        warnings += c.warnings
    return errors, warnings


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    proj = os.path.abspath(sys.argv[1])
    errors, warnings = check(proj, sys.argv[2:] or None)
    for w in warnings:
        print(f'warning: {w}')
    for e in errors:
        print(e)
    print(f'{len(errors)} spec errors' + (f', {len(warnings)} warnings' if warnings else ''))
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
