"""A storyboard for reviewers who cannot watch video: one still per subtitle line (1.2 s after it starts) and one
1 s before each scene's end, as <project>/review/NNN-<scene>-l<line>.png, plus review/index.md listing each still's
film time, chapter, subtitle and voice text, and contact sheets of six stills (review/sheet-NN.png).
Stills come from the HyperFrames project (hyperframes snapshot, one browser session), so it ignores the render lock.
Usage: python3 review_pack.py <project> [scene_id ...]   (scene ids: only those scenes' stills, written to review/
next to the others; contact sheets and index.md are rebuilt only on a full run)"""
import glob, json, os, re, shutil, subprocess, sys, tempfile

AFTER, BEFORE_END, WIDTH = 1.2, 1.0, 1280
HFX = ['npx', '--yes', 'hyperframes@0.9.16']


def moments(proj, only=()):
    """[(scene, line number 1-based or 'end', film time)] in film order."""
    narr = {s['id']: s for s in json.load(open(f'{proj}/narration.json'))['scenes']}
    caps = json.load(open(f'{proj}/timing/captions.json'))
    out = []
    for c in json.load(open(f'{proj}/timing/timeline.json'))['chapters']:
        sid, dur = c['id'], c['dur']
        shown = [n for n, ln in enumerate(narr[sid]['lines']) if ln.get('show')]
        for k, cap in enumerate(caps.get(sid, [])):
            if not only or sid in only:
                out.append((sid, shown[k] + 1, c['start'] + min(dur - 0.05, cap[0] + AFTER)))
        if not only or sid in only:
            out.append((sid, 'end', c['start'] + max(0.0, dur - BEFORE_END)))
    return out


def snapshot(proj, times):
    """Full-size PNG paths for the film times, in order."""
    tmp = tempfile.mkdtemp()
    r = subprocess.run(HFX + ['snapshot', f'{proj}/hf', '--at', ','.join(f'{t:.3f}' for t in times), '--no-end', '-o', tmp, '--json'],
                       capture_output=True, text=True)
    try:
        frames = json.loads(r.stdout)['frames']
    except (ValueError, KeyError):
        sys.exit(f'hyperframes snapshot failed:\n{(r.stdout + r.stderr)[-1500:]}')
    if len(frames) != len(times):
        sys.exit(f'hyperframes snapshot gave {len(frames)} stills for {len(times)} moments')
    return tmp, [f['path'] for f in frames]


def main():
    proj, only = os.path.abspath(sys.argv[1]), set(sys.argv[2:])
    from PIL import Image, ImageDraw
    narr = {s['id']: s for s in json.load(open(f'{proj}/narration.json'))['scenes']}
    chapters = {c['id']: c for c in json.load(open(f'{proj}/timing/timeline.json'))['chapters']}
    allm = moments(proj)
    names = {m: f'{i:03d}-{m[0]}-' + ('end' if m[1] == 'end' else f'l{m[1]}') + '.png' for i, m in enumerate(allm, 1)}
    todo = [m for m in allm if not only or m[0] in only]
    out = f'{proj}/review'
    os.makedirs(out, exist_ok=True)
    tmp, pngs = snapshot(proj, [m[2] for m in todo])
    try:
        if not only:  # its own outputs only: reviewers' reports and briefs in review/ survive a rebuild
            for f in glob.glob(f'{out}/[0-9][0-9][0-9]-*.png') + glob.glob(f'{out}/sheet-*.png'):
                os.remove(f)
        for m, png in zip(todo, pngs):
            im = Image.open(png)
            im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS).save(f'{out}/{names[m]}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if only:
        for m in todo:
            print(f'{out}/{names[m]}')
        return
    rows = ['| still | film time | chapter | subtitle | voice |', '|---|---|---|---|---|']
    cell = lambda s: s.replace('|', '/').replace('\n', ' ')
    for m in allm:
        sid, line, g = m
        ln = {} if line == 'end' else narr[sid]['lines'][line - 1]
        rows.append(f'| {names[m]} | {int(g // 60)}:{int(g % 60):02d} | {chapters[sid]["name"]} | {cell(ln.get("show", ""))} | {cell(ln.get("say", ""))} |')
    open(f'{out}/index.md', 'w').write('\n'.join(rows) + '\n')
    # Contact sheets, 6 stills each with their names: an agent that opened 78 full-size stills one by one looped for
    # an hour on one real run, so reviewers scan these and open full size only what looks wrong.
    files = sorted(n for n in os.listdir(out) if re.match(r'\d{3}-.*\.png$', n))
    W, H = 960, 540
    for k in range(0, len(files), 6):
        sheet = Image.new('RGB', (W * 2, (H + 40) * 3), 'white')
        d = ImageDraw.Draw(sheet)
        for j, n in enumerate(files[k:k + 6]):
            x, y = (j % 2) * W, (j // 2) * (H + 40)
            sheet.paste(Image.open(f'{out}/{n}').convert('RGB').resize((W, H)), (x, y + 40))
            d.text((x + 10, y + 8), n, fill='black', font_size=26)
        sheet.save(f'{out}/sheet-{k // 6 + 1:02d}.png')
    print(f'{(len(files) + 5) // 6} contact sheets (review/sheet-NN.png)')
    print(f'{out}/index.md')
    print(f'{len(allm)} stills')


if __name__ == '__main__':
    main()
