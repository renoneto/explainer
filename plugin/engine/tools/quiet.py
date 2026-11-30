"""Keep the Mac usable while a voice model runs. The models saturate the GPU, which also draws the screen, so:
- the script re-runs itself at macOS background priority (taskpolicy -c background), which makes its GPU work yield
  to everything else: about 2 to 2.5 times slower, with the machine responsive;
- MLX's buffer cache is capped, which halved Kokoro's peak memory (4.7 GB to 2.4 GB).
Pass --fast (or set EXPLAINER_FAST=1) to run at full priority when nobody is using the machine.
Measured 2026-10-23 on an M3 Pro: running on the CPU instead frees the GPU but is 6 to 40 times slower."""
import os, shutil, sys


def run_quietly():
    fast = '--fast' in sys.argv or os.environ.get('EXPLAINER_FAST') == '1'
    sys.argv = [a for a in sys.argv if a != '--fast']
    if not fast and not os.environ.get('_EXPLAINER_QUIET') and shutil.which('taskpolicy'):
        os.environ['_EXPLAINER_QUIET'] = '1'
        os.execvp('taskpolicy', ['taskpolicy', '-c', 'background', sys.executable, *sys.argv])
    import mlx.core as mx
    mx.set_cache_limit(256 * 2 ** 20)
