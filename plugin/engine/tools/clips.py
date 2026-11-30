"""Decide which lines still need voicing. A clip belongs to its text (its key), not to its position, so dropping,
inserting or moving a line moves the clips that already exist instead of voicing them again.
Clips live at <project>/audio/<scene>/<nn>.wav with <nn>.key (and <nn>.words.json once words.py has run)."""
import glob, hashlib, os, shutil


def clip_key(model_id, voice, speed, say):
    """The stamp of one voiced line: changes when the text, voice, speed or model changes."""
    return hashlib.sha1(f'{model_id}|{voice}|{speed}|{say}'.encode()).hexdigest()


class ToVoice(list):
    """The (scene_id, n, say) still to voice; .reused counts the positions filled from an existing clip."""
    reused = 0


def _read(path):
    return open(path).read() if os.path.exists(path) else None


def prepare(proj, scenes, key_of):
    audio = f'{proj}/audio'
    pool_dir = f'{audio}/.pool'
    wanted = [(s['id'], n, line['say'], key_of(line['say'])) for s in scenes for n, line in enumerate(s['lines'])]
    in_place = lambda sid, n, key: (os.path.exists(f'{audio}/{sid}/{n:02d}.wav')
                                    and _read(f'{audio}/{sid}/{n:02d}.key') == key)
    needed = {key for sid, n, _, key in wanted if not in_place(sid, n, key)}
    todo = ToVoice()
    try:
        existing = {}  # key -> (scene, nn, path without extension)
        for kf in sorted(glob.glob(f'{audio}/*/*.key')):
            base = kf[:-4]
            key = _read(kf)
            if os.path.exists(f'{base}.wav'):
                existing.setdefault(key, (os.path.basename(os.path.dirname(base)), os.path.basename(base), base))
        # copy out first: an insert overwrites a clip before the line that needs it is reached
        os.makedirs(pool_dir, exist_ok=True)
        for key in needed & existing.keys():
            base = existing[key][2]
            shutil.copy(f'{base}.wav', f'{pool_dir}/{key}.wav')
            if os.path.exists(f'{base}.words.json'):
                shutil.copy(f'{base}.words.json', f'{pool_dir}/{key}.words.json')
        for sid, n, say, key in wanted:
            base = f'{audio}/{sid}/{n:02d}'
            os.makedirs(f'{audio}/{sid}', exist_ok=True)
            if in_place(sid, n, key):
                continue
            if os.path.exists(f'{pool_dir}/{key}.wav'):
                shutil.copy(f'{pool_dir}/{key}.wav', f'{base}.wav')
                if os.path.exists(f'{pool_dir}/{key}.words.json'):
                    shutil.copy(f'{pool_dir}/{key}.words.json', f'{base}.words.json')
                elif os.path.exists(f'{base}.words.json'):
                    os.remove(f'{base}.words.json')
                open(f'{base}.key', 'w').write(key)
                todo.reused += 1
                print(f'reused {sid} {n:02d} (was {existing[key][0]} {existing[key][1]})', flush=True)
            else:
                if os.path.exists(f'{base}.words.json'):
                    os.remove(f'{base}.words.json')
                todo.append((sid, n, say))
        for s in scenes:  # clips for lines that no longer exist
            for f in glob.glob(f'{audio}/{s["id"]}/*.wav'):
                stem = f[:-4]
                if os.path.basename(stem)[:2].isdigit() and int(os.path.basename(stem)[:2]) >= len(s['lines']):
                    for ext in ('.wav', '.key', '.words.json'):
                        if os.path.exists(stem + ext):
                            os.remove(stem + ext)
    finally:
        shutil.rmtree(pool_dir, ignore_errors=True)
    return todo
