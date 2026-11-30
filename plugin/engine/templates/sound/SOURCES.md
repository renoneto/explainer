# SFX sources

Original takes: Kenney Interface Sounds (1.0), https://kenney.nl/assets/interface-sounds. Licence quoted from the page: "Creative Commons CC0"; from the pack's License.txt: "License: (Creative Commons Zero, CC0) http://creativecommons.org/publicdomain/zero/1.0/". Archive: raw/is.zip (extracted raw/is/Audio). Processing: mono 48 kHz WAV, leading silence trimmed (-50 dB), peak -6 dBFS.

| Output | Source file (Kenney) | Duration |
|---|---|---|
| pop1.wav | drop_002.ogg | 0.19 s |
| pop2.wav | drop_001.ogg | 0.13 s |
| pop3.wav | drop_004.ogg | 0.28 s |
| tick1.wav | tick_001.ogg | 0.045 s |
| tick2.wav | tick_002.ogg | 0.020 s |
| whoosh1.wav | maximize_005.ogg | 0.50 s |
| whoosh2.wav | minimize_005.ogg | 0.53 s |
| settle.wav | confirmation_003.ogg | 0.32 s |

Notes: the pack has no files named whoosh; whoosh1/2 are the longest sweep-type UI sounds (maximize/minimize). Picked by name and duration only, not listened to. settle.wav is unverified as non-chime.

## Additional takes (2.8.0)

Kenney [Interface Sounds](https://kenney.nl/assets/interface-sounds) (I) and [Impact Sounds](https://kenney.nl/assets/impact-sounds) (F), both version 1.0. The original `License.txt` in both archives says “License: (Creative Commons Zero, CC0)” and gives [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The archives were fetched from the [Interface Sounds](https://hydecogames.com/art/sounds/data/packs/kenney-interface-sounds.zip) and [Impact Sounds](https://hydecogames.com/art/sounds/data/packs/kenney-impact-sounds.zip) mirrors after the upstream ZIP URLs returned 403. Sources are the unchanged OGG files in each pack’s `Audio/` directory.

Every new take is 16-bit mono WAV at 48 kHz, with leading samples below −50 dBFS trimmed and peaks set to −6 dBFS. The picks were made by filename, duration and spectrum, not by listening. The new families use conservative gains. The two new settle takes have an extra 5 dB and 8 dB of attenuation, respectively. Those takes and the two-note confirmations stay below the original settle in both peak and mean-square level at default gain. The carpet and scratch takes are used as pen-like textures.

| Output | Pack | Source file | Duration | Extra processing |
|---|---|---|---|---|
| pop4.wav | I | drop_003.ogg | 0.188 s | None |
| pop5.wav | F | impactSoft_medium_002.ogg | 0.132 s | Low-pass at 2600 Hz |
| tick3.wav | I | tick_004.ogg | 0.055 s | None |
| whoosh3.wav | I | maximize_003.ogg | 0.205 s | Low-pass at 2800 Hz |
| settle2.wav | I | confirmation_001.ogg | 0.290 s | Fade from 180 ms |
| settle3.wav | I | confirmation_004.ogg | 0.260 s | Fade from 130 ms, trim at 260 ms |
| mark1.wav | I | scratch_004.ogg | 0.325 s | Band-pass 380–3900 Hz |
| mark2.wav | I | scratch_005.ogg | 0.325 s | Band-pass 380–3200 Hz |
| mark3.wav | F | footstep_carpet_000.ogg | 0.167 s | Band-pass 480–3700 Hz |
| keys1.wav | I | click_001.ogg | 0.097 s | Low-pass at 3300 Hz |
| keys2.wav | I | click_002.ogg | 0.012 s | Low-pass at 3300 Hz |
| keys3.wav | I | click_005.ogg | 0.007 s | Low-pass at 3300 Hz |
| swipe1.wav | I | maximize_006.ogg | 0.380 s | Band-pass 130–2700 Hz |
| swipe2.wav | I | minimize_009.ogg | 0.204 s | Band-pass 130–2700 Hz |
| swipe3.wav | I | maximize_007.ogg | 0.183 s | Band-pass 130–2700 Hz |
| confirm1.wav | I | pluck_001.ogg | 0.189 s | Two notes, second raised 4 semitones |
| confirm2.wav | I | pluck_002.ogg | 0.231 s | Two notes, second raised 5 semitones |
| confirm3.wav | I | confirmation_001.ogg | 0.303 s | Two notes, second raised 7 semitones |

For each two-note take, low-pass at 2700 Hz, cap each note at 240 ms, fade the last 50 ms and start the second note 110 ms after the first, at 78% of its gain.

## bed.opus
- Source: "Calm Ambient Piano Loop" by Jadis0x, Freesound, https://freesound.org/people/Jadis0x/sounds/832628/ (preview https://cdn.freesound.org/previews/832/832628_11915007-hq.mp3, saved as raw/bed_src.mp3)
- Licence: page shows "Creative Commons 0" linking http://creativecommons.org/publicdomain/zero/1.0/
- Duration 86.4 s, 48 kHz stereo, peak -3 dBFS. Drum-free by title only, not listened to. The source was an MP3 preview, so it was already lossy.
- The plugin preserves this bed as 128 kbps Opus to fit the per-file size limit.
