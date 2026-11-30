"""Locate the pinned local renderer and its browser without installing either."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess

HYPERFRAMES = '0.9.16'
CHROME = '152.0.7977.30'  # the managed macOS ARM build selected by HyperFrames 0.9.16
GSAP = '3.15.0'  # the GSAP bundle in that same npm release
JS_FILES = ('gsap.min.js', 'MotionPathPlugin.min.js')


def js_dir(package):
    return package / 'dist' / 'vendor' / 'npm' / f'gsap@{GSAP}' / 'dist'


def hyperframes_package():
    package = os.environ.get('EXPLAINER_HF_PACKAGE')
    if package:
        return Path(package)
    cache = Path(subprocess.check_output(['npm', 'config', 'get', 'cache'], text=True).strip())
    local_modules = Path(subprocess.check_output(['npm', 'root'], text=True).strip())
    for manifest in [local_modules / 'hyperframes/package.json',
                     *sorted(cache.glob('_npx/*/node_modules/hyperframes/package.json'))]:
        try:
            if (json.loads(manifest.read_text())['version'] == HYPERFRAMES
                    and (manifest.parent / 'bin' / 'hyperframes.mjs').is_file()
                    and all((js_dir(manifest.parent) / f).is_file() for f in JS_FILES)):
                return manifest.parent
        except (OSError, ValueError, KeyError):
            continue
    raise FileNotFoundError(f'HyperFrames {HYPERFRAMES} is not in the npm execution cache')


def chrome():
    home = Path.home()
    shell = Path('chrome-headless-shell-mac-arm64/chrome-headless-shell')
    cache = Path(os.environ.get('HYPERFRAMES_CACHE_DIR') or home / '.cache/hyperframes')
    build = '150.0.7871.124' if int(platform.release().split('.')[0]) < 22 else CHROME
    candidates = [
        os.environ.get('HYPERFRAMES_BROWSER_PATH'),
        os.environ.get('CHROMIUM_PATH'),
        cache / 'chrome/chrome-headless-shell' / f'mac_arm-{build}' / shell,
        *sorted((home / '.cache/puppeteer/chrome-headless-shell').glob(f'mac_arm-*/{shell}'), reverse=True),
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        home / 'Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        shutil.which('google-chrome'),
        shutil.which('chromium'),
    ]
    for p in candidates:
        if p and Path(p).is_file() and os.access(p, os.X_OK) and Path(p).stat().st_size:
            try:
                subprocess.run([str(p), '--version'], capture_output=True, check=True, timeout=10)
                return p
            except (OSError, subprocess.SubprocessError):
                continue
    raise FileNotFoundError('no usable Chrome executable')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dependency', choices=('hyperframes', 'chrome'))
    try:
        print({'hyperframes': hyperframes_package, 'chrome': chrome}[parser.parse_args().dependency]())
    except (OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f'{error}\n')
