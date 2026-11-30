"""Turn a voiced script back into digit-form paragraphs for the source doc.
Number words become digits ("two thousand and twenty-five" -> 2025, "eight thousand" -> 8,000,
"ninety-three point three percent" -> 93.3%); million, billion and trillion stay as words after the digits
("two trillion", "35 billion"). A lone "one", and a number under 10 that opens a sentence, stay as words.
The project's doc_names.json ({"H one hundred": "H100"}) is applied first, longest key first, on the spoken text.
Usage: python3 doc_text.py <project> <scene_id ...>   (one paragraph per scene; a takeaway line becomes
"**Takeaway card:** ...")"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from numwords import ONES, TENS, SCALE

BIG = {'million', 'billion', 'trillion'}
GROUP = {k for k in SCALE if k not in BIG}  # hundred, thousand
VAL = {w: i for i, w in enumerate(ONES)}
VAL.update(TENS)
DIGITS = {w: str(i) for i, w in enumerate(ONES[:10])}
YEAR_AFTER = {'in', 'since', 'by', 'of', 'until', 'from', 'mid', 'early', 'late', 'before', 'after', 'during', 'year',
              'around'}
TOKEN = re.compile(r"[A-Za-z']+|[^A-Za-z']+")


def _kind(w):
    if w in VAL:
        return 'ones' if VAL[w] < 20 else 'tens'
    return 'group' if w in GROUP else None


def _ok_next(prev, w):
    k, p = _kind(w), _kind(prev)
    if k is None:
        return False
    if p == 'ones':
        return k == 'group'
    if p == 'tens':
        return k == 'group' or (k == 'ones' and VAL[w] < 10 and VAL[w] > 0)
    if p == 'group' and prev == 'hundred':
        return w != 'hundred'
    return True


def _value(words):
    total = cur = 0
    for w in words:
        if w == 'and':
            continue
        if w == 'hundred':
            cur = max(cur, 1) * 100
        elif w in GROUP:
            total += max(cur, 1) * SCALE[w]
            cur = 0
        else:
            cur += VAL[w]
    return total + cur


def digitize(say, names=None):
    for k in sorted(names or {}, key=len, reverse=True):
        say = re.sub(rf'\b{re.escape(k)}\b', lambda m: names[k], say)
    toks = TOKEN.findall(say)
    out, i = [], 0
    while i < len(toks):
        t = toks[i]
        w = t.lower()
        start = i
        words = []
        if w == 'a' and i + 2 < len(toks) and toks[i + 1] == ' ' and toks[i + 2].lower() in ('hundred', 'thousand'):
            words, i = ['one'], i + 2
            w = toks[i].lower()
        if _kind(w) is None or (w in GROUP and not words):
            out.append(t)
            i += 1
            continue
        words.append(w)
        j = i
        has_and = False
        while True:
            if j + 4 < len(toks) and toks[j + 1] == ' ' and toks[j + 2].lower() == 'and' and toks[j + 3] == ' ' \
                    and words[-1] in GROUP and _kind(toks[j + 4].lower()) in ('ones', 'tens'):
                words.append(toks[j + 4].lower())
                j += 4
                has_and = True
            elif j + 2 < len(toks) and toks[j + 1] in (' ', '-') and _ok_next(words[-1], toks[j + 2].lower()):
                words.append(toks[j + 2].lower())
                j += 2
            else:
                break
        i = j + 1
        val = _value(words)
        num = f'{val:,}'
        prev = next((x.lower() for x in reversed(toks[:start]) if x[0].isalpha()), '')
        before_ok = toks[start - 1] == ' ' and prev in YEAR_AFTER
        after_ok = i >= len(toks) or not toks[i].startswith(' ')
        year = 'thousand' in words and 1900 <= val <= 2100 and val % 1000 and (has_and or _kind(words[-1]) != 'group') \
            and (before_ok or after_ok)
        if year:
            num = str(val)
        frac = ''
        k = i
        digs = []
        if k + 1 < len(toks) and toks[k] == ' ' and toks[k + 1].lower() == 'point':
            k += 2
            while k + 1 < len(toks) and toks[k] == ' ' and toks[k + 1].lower() in DIGITS:
                digs.append(DIGITS[toks[k + 1].lower()])
                k += 2
            if digs:
                frac, i = '.' + ''.join(digs), k
        tail, unit = '', ''
        if i + 1 < len(toks) and toks[i + 1].lower() in BIG and toks[i] in (' ', '-'):
            tail = toks[i] + toks[i + 1]
            i += 2
        elif i + 1 < len(toks) and toks[i] == ' ' and toks[i + 1].lower() == 'percent':
            unit, i = '%', i + 2
        elif i + 1 < len(toks) and toks[i] == ' ' and toks[i + 1].lower() in ('dollar', 'dollars'):
            unit, i = '$', i + 2
        plain = not (frac or tail or unit or year)
        opens = start == 0 or re.search(r'[.?!:]\s*$', ''.join(toks[:start])) is not None
        hyph = i < len(toks) and toks[i].startswith('-')
        if plain and (words == ['one'] or (val < 10 and opens and not hyph)):
            out.append(''.join(toks[start:i]))
            continue
        out.append(('$' if unit == '$' else '') + num + frac + tail + ('%' if unit == '%' else ''))
    return ''.join(out)


def paragraph(scene, names):
    body, take = [], []
    for ln in scene['lines']:
        say = digitize(ln['say'].strip(), names)
        m = re.match(r'The takeaway:\s*(.*)', say)
        if m:
            take.append(m.group(1)[:1].upper() + m.group(1)[1:])
        else:
            body.append(say)
    out = ' '.join(body)
    return out + ''.join(f'\n\n**Takeaway card:** {t}' for t in take)


def main():
    proj, ids = sys.argv[1], sys.argv[2:]
    narr = json.load(open(f'{proj}/narration.json'))['scenes']
    npath = f'{proj}/doc_names.json'
    names = json.load(open(npath)) if os.path.exists(npath) else {}
    by_id = {s['id']: s for s in narr}
    for sid in ids:
        print(paragraph(by_id[sid], names), end='\n\n')


if __name__ == '__main__':
    main()
