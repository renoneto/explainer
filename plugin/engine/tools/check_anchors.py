"""Check that every WORD('scene', 'phrase', offset, nth) in the scene files (hf/compositions/<id>.html) still lands on
the narration line it was written for. A re-voiced or re-worded line moves the spoken words, and a beat tied to a phrase then silently fires on
the wrong line (or at 0 s). The first run, and --accept, record where each phrase lands in <project>/anchors.lock.json (beside narration.json);
later runs report any phrase that is missing, has fewer occurrences than asked, or landed on a different line.
Only calls whose scene and phrase are quoted strings can be checked; the rest are counted and skipped.
Exit status 1 when anything is reported.
Usage: python3 check_anchors.py <project> [--accept] [scene_id ...]"""
import glob, json, os, re, sys

CALL = re.compile(r"WORD\(\s*'([^']+)'\s*,\s*'([^']+)'\s*(?:,\s*([^,)]+))?(?:,\s*(\d+))?\s*\)")
START = re.compile(r"\bWORD\(")


SHARED = {'frame.html', 'subs.html'}  # written by hf_build.py, not scenes


def scene_files(proj):
    return [f for f in glob.glob(f'{proj}/hf/compositions/*.html') if os.path.basename(f) not in SHARED]


def norm(w):  # same as WORD() in hf_build.py
    return re.sub(r'[^a-z0-9]', '', w.lower())


def find_anchors(js_text):
    """([(scene_id, phrase, nth, offset_src, lineno)], skipped): calls with a quoted scene and phrase, and a count of the rest."""
    found, taken = [], set()
    for m in CALL.finditer(js_text):
        taken.add(m.start())
        found.append((m.group(1), m.group(2), int(m.group(4) or 0), (m.group(3) or '').strip(),
                      js_text.count('\n', 0, m.start()) + 1))
    skipped = sum(1 for m in START.finditer(js_text) if m.start() not in taken)
    return found, skipped


def occurrences(words, scene_id, phrase):
    """0-based narration line of each place the phrase is spoken (whole words, across line breaks)."""
    want = [x for x in (norm(p) for p in phrase.split()) if x]
    flat = [(norm(w[0]), i) for i, l in enumerate(words.get(scene_id, [])) for w in l['words']]
    if not want:
        return []
    return [flat[i][1] for i in range(len(flat) - len(want) + 1)
            if all(flat[i + k][0] == w for k, w in enumerate(want))]


def resolve(words, scene_id, phrase, nth):
    occ = occurrences(words, scene_id, phrase)
    return occ[nth] if nth < len(occ) else None


def main():
    args = sys.argv[1:]
    accept = '--accept' in args
    args = [a for a in args if a != '--accept']
    if not args:
        sys.exit(__doc__)
    proj, only = os.path.abspath(args[0]), set(args[1:])
    if not os.path.exists(f'{proj}/timing/words.json'):
        sys.exit('no timing/words.json: run words.py, then align.py')
    words = json.load(open(f'{proj}/timing/words.json'))
    lock_path = f'{proj}/anchors.lock.json'
    lock = json.load(open(lock_path)) if os.path.exists(lock_path) else None

    anchors, skipped = [], 0
    for f in sorted(scene_files(proj)):
        a, s = find_anchors(open(f).read())
        anchors += a
        skipped += s
    anchors = [a for a in anchors if not only or a[0] in only]

    problems, current, seen, at_zero = [], {}, set(), []
    for sid, phrase, nth, _, lineno in anchors:
        key = f'{phrase}#{nth}'
        if (sid, key) in seen:
            continue
        seen.add((sid, key))
        occ = occurrences(words, sid, phrase)
        if not occ:
            problems.append(f"{sid}: WORD '{phrase}' is not spoken in this scene, so its beat would land at 0 s")
            at_zero.append((sid, phrase))
        elif nth >= len(occ):
            problems.append(f"{sid}: WORD '{phrase}' asks for occurrence {nth + 1} but it is spoken only {len(occ)} "
                            f"time{'s' if len(occ) != 1 else ''}")
            at_zero.append((sid, phrase))
        else:
            current.setdefault(sid, {})[key] = occ[nth]

    if lock is None or accept:
        out = {} if lock is None or not only else {k: dict(v) for k, v in lock.items()}
        if lock is not None and only:
            for s in only: out.pop(s, None)
        for sid, d in current.items():
            out.setdefault(sid, {}).update(d)
        json.dump(out, open(lock_path, 'w'), indent=1, sort_keys=True)
        print(f"anchor lock {'written' if lock is None else 'updated'}: {lock_path}")
    else:
        added, new_by_scene = 0, {}
        for sid, d in current.items():
            for key, line in d.items():
                was = lock.get(sid, {}).get(key)
                if was is None:  # a changed nth is a new key: compare with the locked occurrence of the same phrase it replaced
                    phrase = key.rsplit('#', 1)[0]
                    orphans = sorted((k for k in lock.get(sid, {}) if k.rsplit('#', 1)[0] == phrase and k not in d),
                                     key=lambda k: int(k.rsplit('#', 1)[1]))
                    was = lock[sid][orphans[0]] if orphans else None
                    if was is not None and was == line:
                        was = None
                if was is None:
                    lock.setdefault(sid, {})[key] = line
                    added += 1
                    new_by_scene.setdefault(sid, []).append((key, line))
                elif was != line:
                    problems.append(f"{sid}: WORD '{key.rsplit('#', 1)[0]}' was written for line {was + 1}, now lands on "
                                    f"line {line + 1} (fix the WORD call, or run check_anchors.py --accept if the move is intended)")
        if added:
            json.dump(lock, open(lock_path, 'w'), indent=1, sort_keys=True)
            print(f'{added} new anchors added to the lock')
            say = {}
            if os.path.exists(f'{proj}/narration.json'):
                say = {sc['id']: [ln.get('say', '') for ln in sc.get('lines', [])]
                       for sc in json.load(open(f'{proj}/narration.json')).get('scenes', [])}
            for sid, items in new_by_scene.items():
                for key, line in items:
                    text = say.get(sid, [])[line] if line < len(say.get(sid, [])) else ''
                    print(f"{sid}: new '{key.rsplit('#', 1)[0]}' lands on line {line + 1}: \"{text[:60]}\"")
                if len(items) * 2 > len(current[sid]):
                    print(f'scene {sid} looks re-scripted: read each new anchor above before rendering')
    for p in problems:
        print(p)
    if accept:
        for sid, phrase in at_zero:
            print(f"{sid}: accepted, but the beat for '{phrase}' will land at 0 s in the film")
    print(f'{len(seen)} anchors checked, {skipped} skipped (not literal)')
    if problems and not accept:
        sys.exit(1)


if __name__ == '__main__':
    main()
