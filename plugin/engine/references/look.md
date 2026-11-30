# The look (editorial diagrams on warm paper)

Read at steps 6 and 7. The house style is a magazine graphics desk on warm paper, not a dark slide deck: diagrams,
cards, arrows and big numbers that move on the spoken word. `hf_build.py` writes the shared parts (ground, masthead,
subtitles, timeline, fonts, colour variables); scenes use them.

## What may be on screen

- **Nothing beyond the script and the source.** Every label, value, step and action on screen comes from
  `narration.json` or the source. Never invent content to fill a box: a made-up step ("asked for a deploy"), a field,
  a message, a result. If the story needs a concrete thing the source does not give, ask for it in the script first.
- **Invented values keep an "Example value" label** beside them on screen (a sample JSON note, a ticket number), and
  the voice says "for example". `probe_scenes.py` reports an on-screen number found in neither script nor source.
- **Diagram-first.** Cards, arrows, lists, bars, counts, Lucide icons (`templates/icons/lucide/`). No paintings or figurative
  illustration unless the user asks for one.

## Palette and colour meanings

Colour carries meaning, never decoration, and keeps the same meaning in every scene.

| Role | Value | CSS variable | Means |
|---|---|---|---|
| Paper | `#f7f3ea` | `--ground` | the ground (drawn by the root) |
| Ink | `#23221f` | `--ink` | text, axes, outlines (`--ink2` `#4c4a44` for secondary text) |
| Ochre | `#b47f1f` | `--accent` | **the answer, the winner, the thing the video is about** |
| Teal | `#2f7d78` | `--main` | the other options, neutral data, chapter labels |
| Rose | `#b8543f` | `--wrong` | wrong values, errors, harm |
| Sage | `#4f8a5b` | `--right` | right values, fixed, on track |

Cards are `--card` `#fffdf8` with a rule border (`--rule` `#ddd6c7`) or a 4 px meaning-colour border. **Define ochre
per film,** in one phrase, before writing any scene ("ochre = Opus, the recommended scorer"; "ochre = what you own
and control") and put it in the scene spec. Nothing else is ochre. New shades only via `color-mix` of the variables.

Fonts, shipped as local files in `templates/hf/fonts/` and copied into every project: Newsreader (headlines,
subtitles, big numbers), Libre Franklin (labels), JetBrains Mono (code, data, the clock).

## Frame zones (1920 x 1080)

| Zone | y range | Owner |
|---|---|---|
| Masthead | 56 to 96 | frame.html: 2 px ink rule, chapter label left (`kick` or `name`, teal caps), subject right (`mast`) |
| Headline | 112 to 205 | the scene's `<h1 class="ev-head">`: 84 px Newsreader, a claim not a label ("Opus ranks best"); words blur in, then hold |
| Content | 240 to 845 | the scene: 1640 x 605 px, fill it |
| Subtitles | 862 to 986 | subs.html |
| Timeline | 1005 to 1060 | frame.html |

Side margins 140 px. The first scene's headline is in at frame 0, for the thumbnail.

## The timeline and subtitles

- **Timeline** (frame.html, from `timing/timeline.json`): section names over a segmented bar, past sections teal,
  the current one filling ochre to a moving dot, thin ticks between chapters of one section, and an elapsed / total
  clock right of the bar. The MP4 also carries chapter markers named by each scene's `name`, and `chapters.txt` holds
  the timestamps.
- **Subtitles** (subs.html, from `timing/captions.json`): centred Newsreader 40 px in ink, split into two lines when
  long; the half being read is bold. `subtitles.srt` ships beside the MP4. No subtitle track inside the MP4: players
  such as QuickTime show it on top of the burned-in ones and the format will not keep it switched off.

## Motion rules

- **Every subtitle line triggers a visible change near its start:** a reveal, a highlight, a count, a move, placed
  with `WORD` on the word that names it.
- **No loops.** While a scene holds for more than three seconds without any other motion, its focused card gets
  one linear push from 100% to 103%. Never push during an entrance, transition, highlight or pen mark.
- **Let the change do the moving.** Count a quantity in place with tabular digits. Draw arrows, the timeline spine
  and scale axes, and grow fills from zero. A single dot follows a flow arrow on the hand-off word.
- **Reveal in reading order.** Stagger list, table and file-tree rows. Reveal a verdict word as it is said,
  never before. Change a failure icon or a red tone to its passing state only when the spec establishes that it was fixed.
- **The timeline owns the picture.** These moves live on the paused GSAP timeline. They survive forward and backward
  seeks with callbacks suppressed. Keep sound on the existing cue families, after its picture, without adding a cue to every move.
- **If the voice says a number, the picture shows it.** A count can start on the word and settle on the exact stated value.
- **Highlight what is being spoken about** and dim the rest.
- **Labels in place, never a legend.** No on-screen sentence that repeats the subtitle (takeaway cards excepted).
- **Counts as things where it helps:** icon grids, stacks, "1 in 200" drawn out.
- **Arrive slow, leave clean:** arrivals on a long ease-out (`power3.out`), exits 40 to 50% shorter.

## Layout

Use at least three layouts across a film (cards; a diagram with arrows; a full-width chart or bar; a list) and do not
run two scenes of one layout back to back unless the second continues the first. Text at 28 px or more (labels 32 to
44 px, key numbers 96 to 160 px): `hyperframes check` warns under 28 px. A frame of small labels with empty paper
around them is a fault, not restraint.
Aim for at least 35% stage cover. Show the real rows and highlight the cell that matters. Give a single card or
short list room to read without crowding the headline, rail or subtitles.

## Common layout bugs (look for each on the contact sheets)

| Bug | Fix |
|---|---|
| Text runs into the subtitles | Keep content above y 845; a `<p>` in a flex item keeps its margins, set `margin:0` |
| A number wraps inside a card | `white-space:nowrap` and a smaller size, or a wider card |
| Two labels on near points collide | Put one above the mark and one below |
| Code or JSON runs past its card | Smaller mono size or a wider card; `check` reports `text_box_overflow` |
| Something appears long before or after its line | Place it with `WORD('<id>', 'the word', offset)` |
| A block vanishes mid-scene | It kept its own timeline; drive it from the scene's `tl` |
| Contrast error from `check` | Use `--ink` or `--ink2` for small text, never a pale grey |

## Lessons from review rounds

- **No placeholder boxes or empty slots** waiting for content: things appear when their line starts.
- **Lists appear item by item as each is spoken** (each on its own `WORD`), never all at once.
- **A "can't see it" result is never a bar.** A method with no signal is a dashed empty outline with its label.
- **Don't stack two markers on one point** (a ring and a dot); fade the earlier one when the next arrives.
- **Unspoken numbers in pale small type crowd a chart.** Cut them, or make them full-strength labels by their marks.
- **One concrete example, drawn the same way every time it returns** (same card, same colours), so the viewer reads
  each appearance as the same thing.
- **Takeaways are the one exception to "no on-screen sentence that repeats the subtitle":** the takeaway cards show
  each takeaway in short form while it is spoken.

## The finish (since 2.1.0, chosen 2026-11-18 from a three-way trial)

A comparison of three versions of one chapter picked the
last. The rules below are what made the difference; the scene brief (rules 11 to 17) carries them to every writer,
and `templates/hf/pattern-scene.html` shows all of them in one finished scene.

- **No hard cut onto empty paper.** Each scene opens on the previous scene's last frame and carries one shared
  element into place while the rest blurs out. Chapters are rendered apart, so the copy is drawn by the new scene.
- **One main element per line**, near the centre, at least 900 x 350 px; the old one dims or shrinks to a corner
  thumbnail. Measured on the Nov 2026 films, the median still covered 27 to 34% of the stage with card fill counted
  as covered; every chapter opened on a near-empty stage.
- **Depth:** `--lift` shadow on the main element, `--flat` on the rest, dimmed past items, paper grain and a faint
  vignette on the ground (`hf_build.py`). Cards stay clean.
- **Camera:** at most 3 gentle moves a scene on a wrapper, scale 1.1 or less, nothing leaving x 140 to 1780.
- **Icons:** Lucide only (`templates/icons/lucide/`, ISC), stroke icons in ink or a meaning colour.
- **Sound:** a quiet piano bed under the whole film, ducked under the voice (`MUSIC=off` to drop it), and soft
  effects on landings (`EV.sfx`), rotated between takes so no cue repeats twice in a row. The film is levelled to
  -16 LUFS (it shipped at -25 before). Sound files are CC0: `templates/sound/SOURCES.md`.
- **Ochre stays one meaning.** A step chip, a STOP badge or an active state is ink or teal, never ochre.
