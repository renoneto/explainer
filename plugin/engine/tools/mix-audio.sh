#!/bin/zsh
# Mix the existing narration, bed and optional effects without touching any picture files.
# Usage: zsh mix-audio.sh <project> [output.m4a]
set -e
TOOLS="${0:A:h}"; PROJ="${1:A}"; CACHE="$PROJ/hf-cache"
FF="${FFMPEG:-$(command -v ffmpeg)}"
[ -x "$FF" ] || FF=/opt/homebrew/bin/ffmpeg
FP="${FF:h}/ffprobe"
dur() { "$FP" -v error -show_entries format=duration -of csv=p=0 "$1"; }
mkdir -p "$CACHE"
SFX="${SFX-on}"
case "$SFX" in
  on) ;;
  off) echo '[]' > "$PROJ/timing/sfx.json" ;;
  *) echo "SFX must be on or off"; exit 1 ;;
esac
MUSIC="${MUSIC-bed}"; DB="${MUSIC_DB:--21}"; LOUD="loudnorm=I=-16:TP=-1.5:LRA=11"
D=$(dur "$PROJ/narration-full.wav"); FADE=$(( D > 3 ? D - 3.0 : 0 ))
AIN=(-i "$PROJ/narration-full.wav"); MUSICFILE=""; BED=""
case "$MUSIC" in
  off) ;;
  pad)
    # Two calm chords (C and F major) crossfading every ~8 s, slow tremolo, lowpass and a little echo: a soft pad, not a drone.
    C1='sin(2*PI*130.81*t)+0.7*sin(2*PI*164.81*t)+0.6*sin(2*PI*196*t)+0.4*sin(2*PI*261.63*t)'
    C2='sin(2*PI*174.61*t)+0.7*sin(2*PI*220*t)+0.6*sin(2*PI*261.63*t)+0.4*sin(2*PI*349.23*t)'
    BED="aevalsrc='0.45*((0.5+0.5*sin(2*PI*t/16))*($C1)+(0.5-0.5*sin(2*PI*t/16))*($C2))':s=48000:d=$(( D + 1.0 )),tremolo=f=0.15:d=0.3,lowpass=f=1200,aecho=0.8:0.6:400|700:0.3|0.2" ;;
  *)
    [ "$MUSIC" = bed ] && MUSICFILE="$TOOLS/../templates/sound/bed.opus" || MUSICFILE="$MUSIC"
    AIN+=(-stream_loop -1 -i "$MUSICFILE"); BED="[1:a]atrim=0:$D" ;;
esac
SFXF=""
if [ "$SFX" = on ]; then
  NIN=${#${(M)AIN:#-i}}  # inputs so far: one per -i
  SFXJSON=$(python3 "$TOOLS/sfx.py" --ffmpeg-args "$PROJ" "$NIN") || { echo "SFX FAILED"; exit 1; }
  SFXIN=("${(@f)$(python3 - "$SFXJSON" <<'PY'
import json, sys
print('\n'.join(json.loads(sys.argv[1])['inputs']))
PY
)}"); SFXIN=("${(@)SFXIN:#}")
  SFXF=$(python3 - "$SFXJSON" <<'PY'
import json, sys
print(json.loads(sys.argv[1])['filter'] or '')
PY
)
  AIN+=("${SFXIN[@]}")
fi
# The bed dips under the voice (sidechain keyed by the narration); amix with normalize=0, narration first, leaves the voice and the length untouched.
FG="[0:a]aformat=sample_rates=48000:channel_layouts=stereo[n]"; MIX="[n]"; NMIX=1
if [ -n "$BED" ]; then
  FG="[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[n][k];$BED,aformat=sample_rates=48000:channel_layouts=stereo,volume=${DB}dB,afade=t=in:d=2,afade=t=out:st=$FADE:d=3[bed];[bed][k]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=600[duck]"
  MIX="${MIX}[duck]"; NMIX=2
fi
[ -n "$SFXF" ] && { FG="$FG;$SFXF"; MIX="${MIX}[sfx]"; NMIX=$(( NMIX + 1 )); }
FC=(-filter_complex "$FG;${MIX}amix=inputs=$NMIX:normalize=0:duration=first,$LOUD,aresample=48000[a]")
AMAP=(-map "[a]")
CUES=$(python3 - "$PROJ/timing/sfx.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    print(len(json.load(f)))
PY
)
echo "music: ${MUSIC} at $DB dB, ducked under the voice; sound cues: $CUES ($SFX); loudness -16 LUFS"
AENC=(-c:a aac -b:a 192k -ar 48000)
AKEY=$(python3 - "$PROJ/narration-full.wav" "$MUSIC" "$MUSICFILE" "$DB" "$PROJ/timing/sfx.json" "$TOOLS/../templates/sound" "$LOUD" "$SFX" "${AIN[*]} ${FC[*]} ${AMAP[*]} ${AENC[*]} faststart" <<'PY'
import hashlib, json, os, sys
narr, music, musicfile, db, sfx, sounds, loud, mode, args = sys.argv[1:]
cues = open(sfx, 'rb').read()
used = sorted({c['file'] for c in json.loads(cues)})
h = hashlib.sha256()
parts = [('narration', open(narr, 'rb').read()), ('music', music.encode()),
         ('music bytes', open(musicfile, 'rb').read() if musicfile and os.path.isfile(musicfile) else b''),
         ('db', db.encode()), ('sfx mode', mode.encode()), ('sfx', cues), ('loudness', loud.encode()), ('args', args.encode())]
parts += [(f'sound {f}', open(os.path.join(sounds, f), 'rb').read()) for f in used]
for label, data in parts:
    h.update(label.encode() + b'\0' + str(len(data)).encode() + b'\0' + data + b'\0')
print(h.hexdigest()[:16])
PY
)
AUDIO="$CACHE/audio-$AKEY.m4a"
if [ -s "$AUDIO" ]; then echo "audio: reused"
else
  find "$CACHE" -maxdepth 1 -name 'audio-*.m4a' -delete
  $FF -nostdin -y -loglevel error "${AIN[@]}" "${FC[@]}" "${AMAP[@]}" "${AENC[@]}" -movflags +faststart -f ipod "$AUDIO.tmp" && mv "$AUDIO.tmp" "$AUDIO" || { rm -f "$AUDIO.tmp"; echo "AUDIO ENCODE FAILED: see the message above"; exit 1; }
  echo "audio: encoded"
fi
if [ -n "${2:-}" ]; then
  cp "$AUDIO" "$2"
else
  echo "$AUDIO"
fi
