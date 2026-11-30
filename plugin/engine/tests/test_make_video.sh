#!/bin/zsh
# End to end on a tiny synthetic project (2 scenes, 2 s of silence each): align.py, hf_build.py, then a cold render
# with make-video.sh, then a one-line change in scene 2 that must re-render exactly one chapter, then scene 1 made
# longer (its chapter alone re-renders; the overlay is burned again into both), then a subtitle-only edit (no chapter
# renders; one overlaid chapter is burned again).
# Renders with npx hyperframes@0.9.16 (local, about 10 to 30 s per run). KEEP=1 keeps the temp dir.
# Run: zsh tests/test_make_video.sh
set -e
HERE="${0:A:h}"; TOOLS="${HERE:h}/tools"
export CHROMIUM_PATH="${CHROMIUM_PATH:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}" NODE_PATH= NODE_OPTIONS=
FF=$(command -v ffmpeg || echo /opt/homebrew/bin/ffmpeg); FP=$(command -v ffprobe || echo /opt/homebrew/bin/ffprobe)
W=$(mktemp -d "${TMPDIR:-/tmp}/make-video-test.XXXXXX"); trap '[ -n "$KEEP" ] || rm -rf "$W"' EXIT
fail() { echo "FAIL: $*"; exit 1; }
P="$W/proj"; mkdir -p "$P"
cat > "$P/narration.json" <<'JSON'
{"mast": "Test Film", "scenes": [
  {"id": "one", "name": "First", "section": "Part", "lines": [{"say": "This is the first scene.", "show": "This is the first scene."}]},
  {"id": "two", "name": "Second", "section": "Part", "lines": [{"say": "This is the second scene.", "show": "This is the second scene."}]}
]}
JSON
for id in one two; do
  mkdir -p "$P/audio/$id"
  $FF -y -loglevel error -f lavfi -i "anullsrc=r=24000:cl=mono" -t 2.0 -c:a pcm_s16le "$P/audio/$id/00.wav"
done
python3 "$TOOLS/align.py" "$P" > "$W/align.log" 2>&1 || { cat "$W/align.log"; fail "align.py failed"; }
python3 "$TOOLS/hf_build.py" "$P" > "$W/build.log" 2>&1 || { cat "$W/build.log"; fail "hf_build.py failed"; }
run() { SKIP_CHECKS=1 zsh "$TOOLS/make-video.sh" "$P" out > "$W/$1.log" 2>&1; }
ok() {
  local S=$(date +%s)
  run "$1" || { cat "$W/$1.log"; fail "make-video.sh exited non-zero ($1)"; }
  echo "$1 run: $(( $(date +%s) - S )) s"
  grep -q '^order check passed$' "$W/$1.log" || { cat "$W/$1.log"; fail "$1: order check did not pass"; }
  grep -q '^duration check passed$' "$W/$1.log" || { cat "$W/$1.log"; fail "$1: duration check did not pass"; }
}
python3 - "$P/hf/compositions/one.html" <<'PYFIX'
from pathlib import Path
import sys
p = Path(sys.argv[1])
p.write_text(p.read_text().replace("</script>", "EV.sfx('pop', AT('one', 0, 0.5));</script>", 1))
PYFIX
ok cold
grep -q '^chapters: 0 cached, 2 rendered$' "$W/cold.log" || { cat "$W/cold.log"; fail "cold run: expected 'chapters: 0 cached, 2 rendered'"; }
[ -s "$P/out.mp4" ] || fail "cold run: out.mp4 missing"
N=$($FP -v error -show_chapters -of csv=p=0 "$P/out.mp4" | wc -l | tr -d ' ')
[ "$N" = 2 ] || fail "out.mp4 has $N chapters, expected 2"
grep '^chapters: [0-9]' "$W/cold.log"
grep -q 'sound cues: 1 (on)' "$W/cold.log" || { cat "$W/cold.log"; fail "default mix omitted its cue"; }
mv "$P/out.mp4" "$P/on.mp4"
SFX=off ok effects-off
grep -q 'sound cues: 0 (off)' "$W/effects-off.log" || { cat "$W/effects-off.log"; fail "effects-off still mixed cues"; }
grep -q '^chapters: 2 cached, 0 rendered$' "$W/effects-off.log" || { cat "$W/effects-off.log"; fail "effects-off rendered a chapter"; }
grep -q '^overlay: 2 cached, 0 burned$' "$W/effects-off.log" || { cat "$W/effects-off.log"; fail "effects-off burned an overlay"; }
[ "$(cat "$P/timing/sfx.json")" = '[]' ] || fail "effects-off manifest is not empty"
stream_hash() { $FF -v error -i "$1" -map "0:$2" -c copy -f hash -; }
[ "$(stream_hash "$P/on.mp4" v)" = "$(stream_hash "$P/out.mp4" v)" ] || fail "effects-off changed picture packets"
[ "$(stream_hash "$P/on.mp4" a)" != "$(stream_hash "$P/out.mp4" a)" ] || fail "effects-off did not change audio"
# One text change in scene 2.
python3 - "$P/hf/compositions/two.html" <<'PY'
import re, sys
f = sys.argv[1]
s = open(f).read()
s2 = re.sub(r'(<h1 [^>]*>)([^<]*)', r'\1\2 (edited)', s, count=1)
assert s2 != s, 'no <h1> to change in scene two'
open(f, 'w').write(s2)
PY
ok warm
grep -q '^chapters: 1 cached, 1 rendered$' "$W/warm.log" || { cat "$W/warm.log"; fail "warm run: expected 'chapters: 1 cached, 1 rendered'"; }
grep -q '^overlay: 1 cached, 1 burned$' "$W/warm.log" || { cat "$W/warm.log"; fail "warm run: expected 'overlay: 1 cached, 1 burned'"; }
grep '^chapters: [0-9]' "$W/warm.log"
# Scene 1 grows by a second: only its chapter renders again; the timeline bar moved, so both overlaid copies are new.
$FF -y -loglevel error -f lavfi -i "anullsrc=r=24000:cl=mono" -t 3.0 -c:a pcm_s16le "$P/audio/one/00.wav"
python3 "$TOOLS/align.py" "$P" > "$W/align2.log" 2>&1 || { cat "$W/align2.log"; fail "align.py failed after the length change"; }
ok longer
grep -q '^chapters: 1 cached, 1 rendered$' "$W/longer.log" || { cat "$W/longer.log"; fail "length change: expected 'chapters: 1 cached, 1 rendered'"; }
grep -q '^overlay: 0 cached, 2 burned$' "$W/longer.log" || { cat "$W/longer.log"; fail "length change: expected 'overlay: 0 cached, 2 burned'"; }
grep '^chapters: [0-9]' "$W/longer.log"
# A subtitle-only edit in scene 2: nothing renders; one overlaid chapter is burned again.
python3 - "$P/narration.json" <<'PY'
import json, sys
n = json.load(open(sys.argv[1])); n['scenes'][1]['lines'][0]['show'] = 'This is the second scene, edited.'
json.dump(n, open(sys.argv[1], 'w'))
PY
python3 "$TOOLS/align.py" "$P" > "$W/align3.log" 2>&1 || { cat "$W/align3.log"; fail "align.py failed after the subtitle edit"; }
ok subtitle
grep -q '^chapters: 2 cached, 0 rendered$' "$W/subtitle.log" || { cat "$W/subtitle.log"; fail "subtitle edit: expected 'chapters: 2 cached, 0 rendered'"; }
grep -q '^overlay: 1 cached, 1 burned$' "$W/subtitle.log" || { cat "$W/subtitle.log"; fail "subtitle edit: expected 'overlay: 1 cached, 1 burned'"; }
grep '^chapters: [0-9]' "$W/subtitle.log"
# The render lock: gone after a run; a lock whose owner is dead is taken over; a live owner's lock refuses the run.
[ ! -e "$P/.render.lock" ] || fail "render lock left behind after a finished run"
mkdir "$P/.render.lock"; echo 999999 > "$P/.render.lock/pid"
ok stale
grep -q '^taking over a stale render lock' "$W/stale.log" || { cat "$W/stale.log"; fail "stale lock: not taken over"; }
mkdir "$P/.render.lock"; echo $$ > "$P/.render.lock/pid"
if run live; then fail "live lock: the run was not refused"; fi
grep -q '^another render of .* is running' "$W/live.log" || { cat "$W/live.log"; fail "live lock: wrong message"; }
rm -rf "$P/.render.lock"
echo "PASS"
