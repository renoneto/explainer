"""Check narration.json alone, before any voicing:
  1. every number in a line's subtitle (show) is said in its voice text (say);
  2. no subtitle is longer than 120 characters;
  3. no voice text contains digits (say must spell numbers out).
For format "short", also check the spoken word, chapter and line budgets.
Exit status 1 when anything is reported.
Usage: python3 check_script.py <project>"""
import json, os, re, sys

from numwords import numbers, same, spoken

MAX_SHOW = 120
SHORT_WORDS = (250, 380)
SHORT_CHAPTERS = (3, 6)
SHORT_LINES = 5


def short_budget(scenes):
    notes = []
    low, high = SHORT_CHAPTERS
    if len(scenes) < low:
        notes.append(f'short film: {len(scenes)} chapters; use {low} to {high}')
    for s in scenes[high:]:
        notes.append(f'short film: chapter {s["id"]} exceeds the {high}-chapter limit ({len(scenes)} chapters)')
    low, high = SHORT_WORDS
    words, over = 0, ''
    for s in scenes:
        count = len(s['lines'])
        if count > SHORT_LINES:
            notes.append(f'short film: chapter {s["id"]} has {count} lines; the limit is {SHORT_LINES}')
        words += sum(len(line.get('say', '').split()) for line in s['lines'])
        if words > high and not over:
            over = s['id']
    if not low <= words <= high:
        where = f' (over the limit in chapter {over})' if over else ''
        notes.append(f'short film: {words} spoken words{where}; use {low} to {high}')
    return notes


def main():
    proj = os.path.abspath(sys.argv[1])
    nar = json.load(open(f'{proj}/narration.json'))
    scenes = nar['scenes']
    notes, total = short_budget(scenes) if nar.get('format') == 'short' else [], 0
    for s in scenes:
        for n, ln in enumerate(s['lines']):
            total += 1
            say, show, where = ln.get('say', ''), ln.get('show', ''), f'{s["id"]} line {n + 1}'
            said = spoken([(w, i) for i, w in enumerate(say.split())])  # the position stands in for the time
            for v in numbers(show):
                if not any(same(sv, v) for sv, _ in said):
                    notes.append(f'{where}: the subtitle shows {v:g} but the voice never says it')
            if len(show) > MAX_SHOW:
                notes.append(f'{where}: the subtitle is {len(show)} characters, over {MAX_SHOW}')
            if re.search(r'\d', say):  # the voice engine reads digits unpredictably
                notes.append(f'{where}: the voice text has digits, spell them out: "{say[:60]}"')
    for x in notes:
        print(x)
    if notes:
        sys.exit(1)
    print(f'script check passed ({total} lines)')


if __name__ == '__main__':
    main()
