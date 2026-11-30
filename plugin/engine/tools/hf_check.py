"""Print the HyperFrames check findings and fail if it did not pass."""
import json
import sys

d = json.load(sys.stdin)
errs = [f for k in ('lint', 'runtime', 'layout', 'motion', 'contrast', 'craft', 'audio') if isinstance(d.get(k), dict)
        for f in d[k].get('findings', []) if f.get('severity') == 'error']
warn = sum(d[k].get('warningCount', 0) for k in ('lint', 'layout', 'contrast', 'craft') if isinstance(d.get(k), dict))
for f in errs:
    print(f"hyperframes check: {f.get('code')} {f.get('selector')} at {f.get('time')}: {f.get('message')}")
print(f'hyperframes check: {len(errs)} errors, {warn} warnings')
sys.exit(1 if errs or not d.get('ok') else 0)
