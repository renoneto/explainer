import json, os, shutil, subprocess, sys
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', 'tools')
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)


@pytest.fixture
def fixture_words():
    return json.load(open(f'{HERE}/fixtures/anchors/timing/words.json'))


@pytest.fixture
def tmp_project(tmp_path):
    p = tmp_path / 'proj'
    shutil.copytree(f'{HERE}/fixtures/anchors', p)
    return str(p)


def run_cli(proj, *args):
    r = subprocess.run([sys.executable, f'{TOOLS}/check_anchors.py', proj, *args], capture_output=True, text=True)
    return r.stdout + r.stderr, r.returncode


@pytest.fixture
def tweak_project(tmp_path):
    """A tiny finished film for tweak.py: one scene 'map' with two lines and a scene file with a WORD anchor."""
    p = tmp_path / 'tw'
    comp = p / 'hf' / 'compositions'
    comp.mkdir(parents=True)
    (p / 'timing').mkdir()
    narr = {'mast': 'About Pretraining', 'scenes': [{'id': 'map', 'name': 'Map', 'kick': 'Pretraining', 'section': 'S', 'lines': [
        {'say': 'First comes pretraining on the library.', 'show': 'First comes Pretraining.'},
        {'say': 'Then fine tuning.', 'show': 'Then fine-tuning.'}]}]}
    (p / 'narration.json').write_text(json.dumps(narr))
    (comp / 'map.html').write_text(
        '<template>\n  <div id="root" data-composition-id="map">\n    <p class="map-pretraining">Pretraining</p>\n  </div>\n'
        "  <script>\n    (function () {\n      var tl = gsap.timeline({ paused: true });\n"
        "      tl.to('.map-pretraining', {opacity: 1}, WORD('map', 'pretraining', -0.3));\n      var label = 'Pretraining';\n"
        '      window.__timelines["map"] = tl;\n    })();\n  </script>\n</template>\n')
    (p / 'timing' / 'words.json').write_text(json.dumps({'map': [{'start': 0.5, 'end': 3, 'words': []}, {'start': 4.0, 'end': 6, 'words': []}]}))
    return str(p)
