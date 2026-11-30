"""Validate the short-film inputs or its measured running time."""
import argparse
import json
from pathlib import Path
import re

from align import SHORT_SECONDS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('--duration', action='store_true')
    args = parser.parse_args()
    project = args.project
    try:
        if args.duration:
            total = json.loads((project / 'timing/timeline.json').read_text())['total']
            low, high = SHORT_SECONDS
            print(f'Timed film: {total:.1f} seconds (target {low}–{high}).')
            if not low <= total <= high:
                raise ValueError('adjust the narration length and retry at the same voice speed')
            return
        narration = json.loads((project / 'narration.json').read_text())
        if narration['format'] != 'short' or narration['source'] != 'source.md':
            raise ValueError('narration.json must set "format": "short" and "source": "source.md"')
        if not (project / 'source.md').read_text().strip():
            raise ValueError('source.md must not be empty')
        ids = [s['id'] for s in narration['scenes']]
        specs = {p.stem: p for p in (project / 'specs').glob('*.json')}
        if len(ids) != len(set(ids)) or not all(re.fullmatch(r'[a-z][a-z0-9-]*', i) for i in ids):
            raise ValueError('use unique lowercase chapter ids with letters, digits and hyphens')
        if specs.keys() != set(ids):
            raise ValueError('write exactly one specs/<chapter-id>.json file per chapter')
        for scene, file in specs.items():
            spec = json.loads(file.read_text())
            if spec['scene'] != scene:
                raise ValueError(f'{file.name}: scene must be {scene}')
            if any(b['template'] in {'html', 'figure'} for b in spec['beats']):
                raise ValueError(f'{file.name}: use built-in templates without raw HTML or image files')
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f'Explainer: {error}\n')


if __name__ == '__main__':
    main()
