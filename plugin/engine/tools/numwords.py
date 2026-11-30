"""Numbers in subtitles and in spoken words: shared by check_script.py, probe_scenes.py and doc_text.py (named so it never shadows the standard library's numbers module).
numbers(text) finds digit numbers ("70 to 80%" -> [70, 80]); spoken(words) finds number words in timed words
("fifty dollars" -> (50, t)); same(a, b) treats 0.8 and 80 (percent) and 1.2 and 1,200,000 (million) as one value."""
import re

# Skip attached IDs and clock times. A source can also cite a decimal version after a word's hyphen.
NUMBER_START = r'(?<![\w#.:-])\$?'
NUMBER_BODY = r'(-?(?:\d[\d,]*(?:\.\d+)?|\.\d+))%?(?![\w-]|[.:]\d)'
NUM = re.compile(NUMBER_START + NUMBER_BODY)
SOURCE_NUM = re.compile(rf'(?:{NUMBER_START}|(?<=[^\W_]-)(?=\d[\d,]*\.\d+)){NUMBER_BODY}')
ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen ' \
       'seventeen eighteen nineteen'.split()
TENS = {w: 10 * i for i, w in enumerate('_ _ twenty thirty forty fifty sixty seventy eighty ninety'.split()) if i > 1}
SCALE = {'hundred': 100, 'thousand': 1000, 'million': 10 ** 6, 'billion': 10 ** 9}
# dates are said as ordinals: "the fourteenth" is the 14 in "14 March"
ORD = dict(zip('first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth '
               'fifteenth sixteenth seventeenth eighteenth nineteenth'.split(), range(1, 20)))
ORD.update({w[:-1] + 'ieth': v for w, v in TENS.items()})


def numbers(text, *, source=False):
    pattern = SOURCE_NUM if source else NUM
    return [float(m.group(1).replace(',', '')) for m in pattern.finditer(text)]


def spoken(words):
    """(value, start) for number words, including alternative readings like 'twelve ten' -> 1210."""
    out, run = [], []
    toks = []
    for w in words:  # a comma or full stop after a word ends any number running through it
        ps = re.sub(r'[^a-z0-9. -]', '', w[0].lower().replace('-', ' ')).split()
        ps = [p.rstrip('.') for p in ps]
        ps = [next((k for k, v in {**{x: i for i, x in enumerate(ONES)}, **TENS}.items() if v == ORD[x]), x) if x in ORD else x for x in ps]
        toks += [(p.rstrip('.'), w[1]) for p in ps] + ([('|', w[1])] if re.search(r'[.;:!?]$', w[0]) or (w[0].endswith(',') and ps[-1:] != [] and ps[-1].strip(',') not in ('thousand', 'million', 'billion')) else [])
    previous = None
    for i, (tok, t) in enumerate(toks + [('', None)]):
        last = run[-1][0] if run else ''
        unit = tok in ONES or tok in TENS
        # "nine ten" is two numbers; "forty nine", "two hundred and six" and "point three one" are one
        joins = not run or tok in SCALE or 'point' in [x for x, _ in run] or (last in TENS and tok in ONES[1:10]) \
            or last in SCALE or last == 'and'
        if (unit or tok in SCALE or re.fullmatch(r'\d+(\.\d+)?', tok)) and joins \
                or (tok == 'point' and run) or (tok == 'and' and last in ('hundred', 'thousand')):
            run.append((tok, t))
            continue
        if run:
            total, cur, dec, frac = 0, 0, None, ''
            for w, _ in run:
                if w == 'and': continue
                if re.fullmatch(r'\d+(\.\d+)?', w): cur += float(w)
                elif w == 'point': dec = True
                elif dec and w in ONES: frac += str(ONES.index(w))
                elif w in ONES: cur += ONES.index(w)
                elif w in TENS: cur += TENS[w]
                elif w == 'hundred': cur = max(cur, 1) * 100
                else:  # thousand, million: "one point two million" scales the 1.2
                    total, cur, dec, frac = total + max(cur + (float('0.' + frac) if frac else 0), 1) * SCALE[w], 0, None, ''
            v = total + cur + (float('0.' + frac) if frac else 0)
            start = i - len(run)
            two_digits = 10 <= v < 100 and all(w in ONES or w in TENS for w, _ in run)
            # Keep the ordinary readings and offer a year reading across adjacent number groups.
            if previous:
                first, end, time = previous
                if ((two_digits and start == end)
                        or (10 <= first < 20 and start == end + 1 and toks[end][0] == 'oh'
                            and len(run) == 1 and run[0][0] in ONES[:10])):
                    out.append((first * 100 + v, time))
            if start and toks[start - 1][0] in ('minus', 'negative'):
                out.append((-v, toks[start - 1][1]))
            out.append((v, run[0][1]))
            previous = (v, i, run[0][1]) if two_digits else None
            run = [(tok, t)] if tok in ONES or tok in TENS or re.fullmatch(r'\d+(\.\d+)?', tok) else []
    return out


def same(a, b):
    return any(abs(a - b * k) < 1e-6 * max(1, abs(a)) for k in (1, 100, 0.01, 1000, 10 ** 6, 10 ** 9))
