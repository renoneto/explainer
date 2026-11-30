import json, subprocess, sys

import pytest
from conftest import TOOLS


@pytest.mark.parametrize('say, show, missing', [
    ('Eleven ninety five.', '1195.', None),
    ('Twelve ten.', '1210.', None),
    ('Twenty twenty-six.', '2026.', None),
    ('Nineteen oh five.', '1905.', None),
    ('Twelve hundred and ten.', '1210.', None),
    ('Eleven ninety five.', '11, then 95.', None),
    ('Five ten-minute breaks.', '5 breaks of 10 minutes.', None),
    ('Five ten-minute breaks.', '510 minutes of breaks.', 510),
    ('Eleven, ninety five.', '1195.', 1195),
    ('Minus three point five.', '-3.5.', None),
    ('Seven minus three.', '7 - 3.', None),
], ids=['eleven-ninety-five', 'twelve-ten', 'twenty-twenty-six', 'teen-oh-five',
        'hundred', 'separate-groups', 'five-and-ten', 'not-five-ten', 'comma-break',
        'negative-subtitle', 'subtraction'])
def test_spoken_number_candidates(tmp_path, say, show, missing):
    (tmp_path / 'narration.json').write_text(json.dumps({
        'scenes': [{'id': 'dates', 'lines': [{'say': say, 'show': show}]}],
    }))
    result = subprocess.run([sys.executable, f'{TOOLS}/check_script.py', str(tmp_path)],
                            capture_output=True, text=True)
    if missing is None:
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout == 'script check passed (1 lines)\n'
    else:
        assert result.returncode == 1, result.stdout + result.stderr
        assert result.stdout == f'dates line 1: the subtitle shows {missing} but the voice never says it\n'
