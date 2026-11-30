#!/bin/zsh
# Render <project>/hf (the HyperFrames project) to <project>/<name>.mp4 with <project>/narration-full.wav under it.
# Each chapter is rendered alone from its own page, hf-cache/page/<id> (hf_build.py: that chapter only, starting at 0,
# without the overlay: paper and scene, no masthead, timeline bar or subtitles) with hyperframes render into <project>/hf-cache/<id>-<key>.mp4 and reused while its key holds
# (hf_build.py --keys: its scene file and assets, its own words and length, fonts, components), so an edit re-renders
# only the chapter it touched, even one that changes that chapter's length. ffmpeg then burns hf/overlay.ass (masthead,
# timeline bar, clock, subtitles; libass) into each chapter, cached as hf-cache/overlay/<id>-<key>.mp4
# (hf_build.py --overlay-keys), and joins the overlaid chapters without re-encoding.
# Usage: zsh make-video.sh <project> [name]   (env: FPS=30, QUALITY=looks (draft|looks|delivery), WORKERS (hyperframes
#   render workers; 3 when the default audio output is Bluetooth, else hyperframes' auto), MUSIC=bed (default: templates/sound/bed.opus,
#   looped)|off|pad|<file>, MUSIC_DB=-21, SFX=on|off (default on), SKIP_CHECKS=1 to render past failing checks)
# Sound cues (EV.sfx in the scene files) are read by sfx.py into timing/sfx.json and mixed with the narration and the bed;
# the mix is normalised to -16 LUFS (loudnorm I=-16 TP=-1.5 LRA=11) at 48 kHz.
# Progress goes to <project>/progress.json (python3 progress.py <project> shows it); the first lines name other voice/render jobs on this Mac.
set -e
TOOLS="${0:A:h}"; PROJ="${1:A}"; NAME="${2:-explainer}"
FPS="${FPS:-30}"; QUALITY="${QUALITY:-looks}"; export FPS QUALITY
export HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1 HYPERFRAMES_NO_AUTO_INSTALL=1
if [ -n "${EXPLAINER_HF_PACKAGE:-}" ]; then
  HFX=(node "$EXPLAINER_HF_PACKAGE/bin/hyperframes.mjs")
else
  HFX=(npx --yes hyperframes@0.9.16)
fi
# The overlay needs libass. Homebrew's plain ffmpeg can lack it while ffmpeg-full has it, so take the first build that does.
FF=""
for c in "$(command -v ffmpeg)" /opt/homebrew/opt/ffmpeg-full/bin/ffmpeg /opt/homebrew/bin/ffmpeg; do
  [ -x "$c" ] && "$c" -hide_banner -filters 2>/dev/null | grep -q ' ass ' && { FF=$c; break; }
done
[ -n "$FF" ] || { echo "No ffmpeg with libass (subtitles). Install it: brew install ffmpeg-full"; exit 1; }
FP="${FF:h}/ffprobe"
dur() { $FP -v error -show_entries format=duration -of csv=p=0 "$1"; }
# Rendering on many Chrome pages makes Bluetooth audio (AirPods) drop out; 3 are clean. WORKERS set by the user wins.
if [ -z "${WORKERS:-}" ] && [ "$(python3 "$TOOLS/audio_transport.py" 2>/dev/null)" = Bluetooth ]; then
  WORKERS=3; echo "bluetooth audio output: 3 workers (set WORKERS to override)"
fi
WARGS=(); [ -n "${WORKERS:-}" ] && WARGS=(--workers "$WORKERS")
# One render per project at a time: two runs would write the same cache and picture.
LOCK="$PROJ/.render.lock"
# The lock holds the owner's pid; a lock whose owner is gone (killed with -9, crashed) is taken over.
if ! mkdir "$LOCK" 2>/dev/null; then
  OWNER=$(cat "$LOCK/pid" 2>/dev/null)
  if [ -n "$OWNER" ] && kill -0 "$OWNER" 2>/dev/null; then echo "another render of $PROJ is running (pid $OWNER)"; exit 1; fi
  echo "taking over a stale render lock (pid ${OWNER:-unknown} is gone)"
fi
echo $$ > "$LOCK/pid"
# zsh skips the EXIT trap when a signal kills it (progress.py stop sends TERM), so exit on the signal to run it.
trap 'rm -rf "$LOCK"' EXIT
trap 'exit 143' TERM; trap 'exit 130' INT; trap 'exit 129' HUP
T0=$SECONDS; TSTART=$SECONDS
tick() { echo "time: $1 $(( SECONDS - T0 )) s"; T0=$SECONDS; }
prog() { python3 "$TOOLS/progress.py" "$PROJ" set "$@" --pid $$ >/dev/null 2>&1 || true; }
progfin() { python3 "$TOOLS/progress.py" "$PROJ" finish "$@" >/dev/null 2>&1 || true; }
BUSY=$(python3 "$TOOLS/busy.py" "$PROJ" 2>/dev/null || true); echo "$BUSY"
prog render-checks --note "$BUSY"
# The shared layer (masthead, subtitles, timeline, timing helpers) is rebuilt from narration.json and timing/ first.
python3 "$TOOLS/hf_build.py" "$PROJ" || { echo "HF_BUILD FAILED"; exit 1; }
# Catch a subtitle the voice never says, a beat off its words, a missing number or a broken scene before the render.
if [ "${SKIP_CHECKS:-}" = 1 ]; then echo "checks skipped (SKIP_CHECKS=1)"
else
  python3 "$TOOLS/check_script.py" "$PROJ" && python3 "$TOOLS/check_anchors.py" "$PROJ" && python3 "$TOOLS/probe_scenes.py" "$PROJ" &&
    "${HFX[@]}" check "$PROJ/hf" --json 2>/dev/null | python3 "$TOOLS/hf_check.py" ||
    { echo "CHECKS FAILED: fix the scenes above, or rerun with SKIP_CHECKS=1 to render anyway"; exit 1; }
fi
tick checks
# Render each stale chapter alone; a cached chapter is reused as it is.
CACHE="$PROJ/hf-cache"; mkdir -p "$CACHE/overlay"
# The overlay burn encodes as hyperframes does at the same QUALITY (draft ultrafast CRF 28, looks medium CRF 16, delivery
# fast CRF 15; no B-frames, BT.709). repeat-headers puts SPS/PPS in every keyframe, as in hyperframes' chapters: without
# it the concat join inserts them into each chapter's first frame and the order check fails.
case "$QUALITY" in draft) OVENC="-preset ultrafast -crf 28" ;; delivery) OVENC="-preset fast -crf 15" ;; *) OVENC="-preset medium -crf 16" ;; esac
OVENC="-c:v libx264 $OVENC -bf 0 -pix_fmt yuv420p -x264-params aq-mode=3:aq-strength=0.8:deblock=1,1:colorprim=bt709:transfer=bt709:colormatrix=bt709:repeat-headers=1 -color_range tv"
python3 "$TOOLS/hf_build.py" "$PROJ" --keys > "$CACHE/keys.txt"
python3 "$TOOLS/hf_build.py" "$PROJ" --overlay-keys "$OVENC" > "$CACHE/overlay-keys.txt"
python3 - "$PROJ/timing/timeline.json" "$CACHE/keys.txt" "$CACHE/overlay-keys.txt" "$FPS" > "$CACHE/plan.txt" <<'PY'
import json, sys
tl, fps = json.load(open(sys.argv[1])), int(sys.argv[4])
keys, okeys = (dict(l.split() for l in open(f)) for f in sys.argv[2:4])
for c in tl['chapters']:  # id key start end frames overlay-key
    print(c['id'], keys[c['id']], f"{c['start']:.3f}", f"{c['start'] + c['dur']:.3f}", round(c['dur'] * fps), okeys[c['id']])
PY
STALE=0; OSTALE=0; TOTAL=0
while read -r ID KEY S E N OKEY; do
  TOTAL=$(( TOTAL + 1 )); [ -s "$CACHE/$ID-$KEY.mp4" ] || STALE=$(( STALE + 1 )); [ -s "$CACHE/overlay/$ID-$OKEY.mp4" ] || OSTALE=$(( OSTALE + 1 ))
done < "$CACHE/plan.txt"
echo "chapters: $(( TOTAL - STALE )) cached, $STALE rendered"
echo "overlay: $(( TOTAL - OSTALE )) cached, $OSTALE burned"
DONE=0
while read -r ID KEY S E N OKEY; do
  OUT="$CACHE/$ID-$KEY.mp4"
  if [ ! -s "$OUT" ]; then
    prog render "$DONE" "$STALE" --note "chapter $ID ($N frames)"
    "${HFX[@]}" render "$CACHE/page/$ID" --fps "$FPS" --quality "$QUALITY" "${WARGS[@]}" --quiet -o "$CACHE/$ID.tmp.mp4" < /dev/null > "$CACHE/$ID.log" 2>&1 ||
      { tail -20 "$CACHE/$ID.log"; echo "RENDER FAILED in chapter $ID (log: $CACHE/$ID.log)"; exit 1; }
    GOT=$($FP -v error -select_streams v:0 -count_packets -show_entries stream=nb_read_packets -of csv=p=0 "$CACHE/$ID.tmp.mp4")
    [ "$GOT" = "$N" ] || { echo "CHAPTER $ID has $GOT frames, expected $N"; exit 1; }
    find "$CACHE" -maxdepth 1 -name "$ID-*.mp4" -delete  # this chapter's older renders
    mv "$CACHE/$ID.tmp.mp4" "$OUT"; rm -f "$CACHE/$ID.log"
    echo "rendered $ID ($N frames)"; DONE=$(( DONE + 1 ))
  fi
done < "$CACHE/plan.txt"
tick render
# Burn the overlay into each chapter whose overlay key changed. The chapter's frames are shifted to film time for
# libass, then back to 0, so each overlaid chapter is a stand-alone file that joins like the renders did.
: > "$CACHE/join.txt"; DONE=0
while read -r ID KEY S E N OKEY; do
  OUT="$CACHE/overlay/$ID-$OKEY.mp4"
  if [ ! -s "$OUT" ]; then
    prog overlay "$DONE" "$OSTALE" --note "chapter $ID ($N frames)"
    ( cd "$PROJ/hf" && $FF -nostdin -y -loglevel error -i "$CACHE/$ID-$KEY.mp4" -an -fps_mode passthrough \
        -vf "setpts=PTS+$S/TB,ass=overlay.ass:fontsdir=overlay-fonts:shaping=complex,setpts=PTS-STARTPTS" ${=OVENC} "$CACHE/overlay/$ID.tmp.mp4" ) ||
      { echo "OVERLAY FAILED in chapter $ID"; exit 1; }
    GOT=$($FP -v error -select_streams v:0 -count_packets -show_entries stream=nb_read_packets -of csv=p=0 "$CACHE/overlay/$ID.tmp.mp4")
    [ "$GOT" = "$N" ] || { echo "OVERLAID CHAPTER $ID has $GOT frames, expected $N"; exit 1; }
    find "$CACHE/overlay" -maxdepth 1 -name "$ID-*.mp4" -delete  # this chapter's older overlaid copies
    mv "$CACHE/overlay/$ID.tmp.mp4" "$OUT"; DONE=$(( DONE + 1 ))
  fi
  # an exact duration per file: without it the concat demuxer drifts a few ms at every join (0.14 s over 36 chapters)
  printf "file 'overlay/%s'\nduration %.9f\n" "${OUT:t}" "$(( 1.0 * N / FPS ))" >> "$CACHE/join.txt"
done < "$CACHE/plan.txt"
echo "overlay burned into $DONE chapters"
tick overlay
prog join
# Join without re-encoding, then prove every chapter's compressed frames sit in order in the joined picture.
$FF -nostdin -y -loglevel error -f concat -safe 0 -i "$CACHE/join.txt" -map 0:v -c copy "$PROJ/picture.mp4"
python3 - "$FP" "$CACHE/join.txt" "$PROJ/picture.mp4" <<'PY' || { echo "ORDER CHECK FAILED"; exit 1; }
from pathlib import Path
import subprocess, sys
fp = sys.argv[1]
sizes = lambda f: subprocess.run([fp, '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'packet=size', '-of', 'csv=p=0', f],
                                 capture_output=True, text=True, check=True).stdout.split()
want = []
for line in open(sys.argv[2]):
    if line.startswith('file '):
        want += sizes(Path(sys.argv[2]).parent / line.strip()[6:-1])
got = sizes(sys.argv[3])
if got != want:
    sys.exit(f'joined picture has {len(got)} frames, the chapters {len(want)}, or their order differs')
print('order check passed')
PY
python3 - "$(dur "$PROJ/picture.mp4")" "$(dur "$PROJ/narration-full.wav")" <<'PY' ||
import sys
v, a = map(float, sys.argv[1:])
print(f'picture {v:.2f} s, narration {a:.2f} s')
sys.exit(abs(v - a) > 0.1)
PY
  { echo "DURATION CHECK FAILED: picture and narration differ by more than 0.1 s"; exit 1; }
tick join
# Chapters: markers inside the MP4 (QuickTime, VLC and IINA list them) and a timestamp list to paste.
python3 - "$PROJ" <<'PY'
import json, sys
proj = sys.argv[1]
tl = json.load(open(f'{proj}/timing/timeline.json'))
meta, lines = [';FFMETADATA1'], []
for c in tl['chapters']:
    a, b = int(c['start'] * 1000), int((c['start'] + c['dur']) * 1000)
    meta += ['[CHAPTER]', 'TIMEBASE=1/1000', f'START={a}', f'END={b}', f"title={c['name']}"]
    s = int(c['start']); lines.append(f"{s // 60}:{s % 60:02d} {c['name']}")
open(f'{proj}/chapters.ffmeta', 'w').write('\n'.join(meta) + '\n')
open(f'{proj}/chapters.txt', 'w').write('\n'.join(lines) + '\n')
PY
# The audio is encoded once into hf-cache/audio-<key>.m4a and reused while the narration, the music, the sound cues and the
# encoder settings stay the same. Music bed (MUSIC=bed by default, off to disable, pad, or an audio file), the cues from
# sfx.py, then loudnorm to -16 LUFS. The narration stays the first input and sets the length (amix duration=first).
prog audio
AUDIO="$CACHE/mix.m4a"
FFMPEG="$FF" zsh "$TOOLS/mix-audio.sh" "$PROJ" "$AUDIO"
$FF -nostdin -y -loglevel error -i "$PROJ/picture.mp4" -i "$AUDIO" -f ffmetadata -i "$PROJ/chapters.ffmeta" -map 0:v -map 1:a -map_chapters 2 -c:v copy -c:a copy "$PROJ/$NAME.mp4"
# No subtitle track inside the MP4: subtitles are burned into the picture, and players (QuickTime) show an embedded
# track on top of them by default, which the MP4 format will not let us switch off. subtitles.srt ships beside it.
echo "chapter list: $PROJ/chapters.txt"
# Check the finished file: video and audio match each other AND the full picture length.
python3 - "$PROJ/$NAME.mp4" "$FP" "$PROJ/picture.mp4" <<'PY' || { echo "DURATION CHECK FAILED in the MP4"; exit 1; }
import subprocess, sys
out = subprocess.run([sys.argv[2], '-v', 'error', '-show_entries', 'stream=codec_type,duration', '-of', 'csv=p=0', sys.argv[1]],
                     capture_output=True, text=True, check=True).stdout.split()
d = {k: float(v) for k, v in (r.split(',') for r in out) if k in ('video', 'audio')}
pic = float(subprocess.run([sys.argv[2], '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', sys.argv[3]], capture_output=True, text=True, check=True).stdout)
print('mp4 streams:', d, 'picture:', pic)
sys.exit(abs(d['video'] - d['audio']) > 0.1 or d['video'] < pic - 0.1)
PY
echo "duration check passed"
tick "chapters+mux"
echo "time: total $(( SECONDS - TSTART )) s"
progfin audio; progfin make-video --note "$NAME.mp4, $(( SECONDS - TSTART )) s"
echo "$PROJ/$NAME.mp4"
