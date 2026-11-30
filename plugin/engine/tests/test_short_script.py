import json, subprocess, sys

import pytest
from conftest import TOOLS


@pytest.mark.parametrize('counts, problem', [
    ([[25] * 4, [25] * 3, [25] * 3], None),  # 250 words, 3 chapters
    ([[19] * 5] * 4, None),  # 380 words, 5 lines per chapter
    ([[19] * 5] * 3 + [[19] * 4 + [20]], '381 spoken words'),
    ([[13] * 4] * 7, 'chapter chap-7'),
    ([[15] * 6, [20] * 4, [20] * 4], 'chapter chap-1 has 6 lines'),
    ([[25] * 4] * 2, '2 chapters'),
    ([[15] * 5] * 3, '225 spoken words'),
])
def test_short_script_budget(tmp_path, counts, problem):
    nar = {'format': 'short', 'scenes': [
        {'id': f'chap-{i}', 'lines': [{'say': ' '.join(['word'] * n)} for n in scene]}
        for i, scene in enumerate(counts, 1)]}
    path = tmp_path / 'narration.json'
    path.write_text(json.dumps(nar))

    def check():
        return subprocess.run([sys.executable, f'{TOOLS}/check_script.py', str(tmp_path)],
                              capture_output=True, text=True)

    result = check()
    if problem:
        assert result.returncode == 1 and problem in result.stdout, result.stdout
    else:
        assert result.returncode == 0, result.stdout
    del nar['format']
    path.write_text(json.dumps(nar))
    result = check()
    assert result.returncode == 0 and result.stdout.startswith('script check passed'), result.stdout
