# Scene spec

You write some of this film's scenes as HyperFrames scene files. Read this whole file first, then:
- `{PROJ}/narration.json`: what is said, scene by scene (`say` is voiced, `show` is the subtitle);
- `{PROJ}/timing/words.json`: every line's `start`, `end` and timed words, in seconds into its scene;
- your scene files `{PROJ}/hf/compositions/<id>.html` (skeletons written by `hf_build.py`; you fill them in);
- the registry components in `{PROJ}/hf/compositions/components/` (each has a "Timeline integration" comment);
- {PATTERN_SCENE}
- the house pattern scene `~/.claude/skills/explainer-video/templates/hf/pattern-scene.html` (structure only: carry-over
  opening, one main element, step rail, camera push and pull back, corner thumbnail, recap card, sound cues);
- icons: `~/.claude/skills/explainer-video/templates/icons/lucide/<name>.svg` (ISC licence): copy the `<path>`/`<circle>`
  lines into an inline `<svg viewBox="0 0 24 24">`; one icon set for the whole film, never hand-drawn icons.

The source the film explains: `{SOURCE}`. Write only your own scene files. Never edit `index.html`, `frame.html` or
`subs.html`: `hf_build.py` rewrites them from the script and timing on every run.

## Your scenes

{SCENE_ASSIGNMENTS}

## The frame (1920 x 1080): what is already drawn for you

| Zone | y range | What |
|---|---|---|
| Masthead | 56 to 96 | rule, chapter label, subject (frame.html). Keep clear. |
| Headline | 112 to 205 | your scene's `<h1 class="ev-head">` (84 px Newsreader), a claim, not a label. Already in the skeleton. |
| Content | 240 to 845 | your scene. Fill it: this is 1640 x 605 px. |
| Subtitles | 862 to 986 | subs.html. Keep clear. |
| Timeline | 1005 to 1060 | bar, section names and clock (frame.html). Keep clear. |

Side margins 140 px. The paper ground is drawn by the root; your scene has no background.

## The scene file contract (`hyperframes check` enforces most of it)

- Everything inside `<template>`: one `<style>`, the `<div id="root" data-composition-id="<id>">`, one `<script>`.
- Keep the skeleton's three `@font-face` lines; families: "Newsreader" (headlines, big numbers), "Libre Franklin"
  (labels), "JetBrains Mono" (code, data). Colours only from the variables: `--ink`, `--ink2`, `--card`, `--rule`,
  `--accent` (ochre), `--main` (teal), `--wrong` (rose), `--right` (sage); shades only by `color-mix` of them.
- One paused timeline, registered last: `window.__timelines["<id>"] = tl`. Keep `EV.head` and `EV.hold` as written.
- Every id and every class you add starts with `<id>-` (`ticket-note`, `ticket-hl1`, `ticket-hl2`). A second copy of
  a block gets its own numbered ids. `probe_scenes.py` fails a scene that breaks this.
- Use `tl.fromTo`, never `tl.from` (the runtime seeks back and forth). No CSS `transform` on an element you animate
  with GSAP (set the start state inside `fromTo`). No timers, `Date.now()`, `Math.random()`, CSS transitions,
  `repeat: -1` or `tl.play()`. No `class="clip"` or `data-start` inside a scene: everything moves on `tl`.

## Placing beats (required: no fixed seconds)

**Trap:** `WORD` finds the FIRST time a phrase is spoken in the scene. A common word ("passes", "one", "first",
"rules", "A.I.") often appears on an earlier line, so the beat fires lines early. Anchor on a two- or three-word phrase
unique to its line, and read `check_anchors.py`'s new-anchor printout: each must name the line you meant.

Every tween's position is one of these, all in seconds into your scene:
- `WORD('<id>', 'spoken words', offset)`: when those words start being spoken, plus `offset` (may be negative).
  Match the voiced text (`say`: numbers spelled out, so `WORD('stall', 'seventy')`). A 4th argument picks the nth
  occurrence (0-based). Write the scene id and the phrase as literal single-quoted strings: `check_anchors.py` reads them.
- `AT('<id>', line, offset)`: `offset` seconds after narration line `line` (0-based) starts.
- `END('<id>', before)`: `before` seconds before the scene ends.
- GSAP's relative positions (`"<"`, `"<0.2"`, `"+=0.3"`) chained after one of those.

A beat written this way follows its words after any re-voice. A literal number (`tl.to(x, {...}, 4.2)`) does not,
and `probe_scenes.py` fails it.

## Registry blocks: how they hold for the scene

Components in `hf/compositions/components/` are snippets. Copy the CSS and markup you need into your scene, rename
their classes and ids with your prefix, and drive them from your own `tl` as their "Timeline integration" comment
shows. Never mount a block as its own host or keep its own timeline: blocks carry internal timings (a headline that
leaves after 2 s, an outline that fades at 4 s) that fight the scene's length. With your `tl` driving them, an element
appears on its word and holds until the cut (`EV.hold` stretches the timeline to the scene's slot); it leaves only
when the story moves on. To find more: `npx --yes hyperframes@0.9.16 catalog --query "<the move>" --json` (search is
local); copy from an item's source the same way. Never run `add` from a scene writer (parallel writers would race).

## Rules (follow all)

1. **Nothing on screen beyond the script and the source.** Every label, value and action comes from narration.json or
   the source. Do not make up a step, a field, a message or a result to fill a box ("asked for a deploy" when nobody
   said it). An invented illustrative value (a sample JSON note, a ticket number) carries a visible "Example value"
   label right beside it.
2. **Every subtitle line triggers a visible change** near its start: a reveal, a highlight, a count, a move. No
   breathing or floating loops to fake motion; one new element or a highlight per spoken idea is enough.
3. **If the voice says a number, that number is on screen** by the time it is said (`probe_scenes.py` checks it).
4. **Highlight what is being spoken about** as it is spoken: dim the rest, underline, tint.
5. **Labels in place, no legends.** No on-screen sentence that repeats the subtitle (takeaway cards are the exception).
6. **Colour means one thing:** ochre = {MEANING_OF_OCHRE}, and nothing else. Teal = the other options, neutral data.
   Rose = wrong values, errors. Sage = right values, fixed. Ink for text and lines.
7. **Big and full.** Text at 28 px or more (chip numbers included) (labels 32 to 44 px, key numbers 96 to 160 px). The content zone is
   1640 x 605 px: use most of it. A frame of small labels with empty paper around them is a fault.
8. **Diagrams, not pictures.** Cards, arrows, lists, bars, simple icons in inline SVG. No painted or figurative
   illustration unless this spec asks for one.
9. **No real customer or personal names** beyond what narration.json says.
10. **Vary the layout** between neighbouring scenes: cards, a diagram, a full-width chart, a list.
11. **Open on the last frame before you.** Unless you write the film's first scene, your scene starts on a copy of the
    previous scene's last frame (its cards and tags at the same place and size, read them from that scene's file) and
    leaves it in under a second: one element the two scenes share travels into place (a tag into a badge, a card into
    the main element) while the rest blur out (blur 10 px, opacity 0, `power3.in`, about 0.3 s). Never open on empty paper.
12. **One main element.** Each line has one element that carries it, at least 900 x 350 px or the biggest thing on the
    stage, near the centre of the content zone; supporting items sit around it. When a new main element arrives, the
    old one dims (opacity 0.4) or moves to a corner as a small thumbnail (scale 0.5, opacity about 0.4), never lingers
    at full strength beside it.
13. **Depth, three levels.** The main element is a `--card` sheet with `box-shadow: var(--lift)`; supporting cards use
    `var(--flat)` and a 2 px `--rule` border; past items are dimmed. The paper grain is drawn by the root; cards stay
    clean so they read as sheets on paper.
14. **Camera.** Put the diagram in a `<id>-cam` wrapper and move that, never the page: at most 3 moves a scene, a push
    of scale 1.1 or less toward what the line names (`power2.inOut`, about 1 s), and a pull back when the story widens.
    Nothing visible may leave x 140 to 1780 or cross y 845 during a move. Animate `x`, `y`, `scale`, never `left`/`top`
    (`check` fails it).
15. **Counted steps on a rail.** When the narration counts ("First", "Second", "Third"), a small rail of numbered chips
    with each step's label from the script sits top right of the content zone; each chip appears on its word, the
    current one is ink-filled, past ones go back to outline.
16. **Recap card.** The scene's last line ("one-line recap") is a single shadowed card centred on the stage, the rest
    blurred to 0.12, with a highlighter sweep (`background-size` 0 to 100%) under its key words as they are said.
17. **Sound cues.** Every landing a viewer should feel gets one cue on the same word as its beat:
    `EV.sfx('pop', WORD('<id>', 'words', offset))` for a card, badge or number landing; `'tick'` for a step chip or a
    list item; `'whoosh'` for the carry-over opening and a big camera move; `'settle'` for the fix or the answer landing
    (at most two a scene). About one cue every 2 to 3 seconds; never one on every tween. `tools/sfx.py` turns them into
    the sound track, so place them with `WORD`/`AT`/`END` exactly like beats.

## Checking your work (required, for every scene)

```
python3 ~/.claude/skills/explainer-video/tools/probe_scenes.py {PROJ} <id>
python3 ~/.claude/skills/explainer-video/tools/check_anchors.py {PROJ} <id>
npx --yes hyperframes@0.9.16 check {PROJ}/hf --json 2>/dev/null > <scratch>/check.json   # fix every error naming your ids
npx --yes hyperframes@0.9.16 snapshot {PROJ}/hf --at <t1,t2,...> --no-end -o <scratch>/<id>
```

Stills: take one 1.2 s after each line starts and one 1 s before the scene ends. The film time is the chapter's
`start` in `{PROJ}/timing/timeline.json` plus the time into the scene. READ every still: fix overlaps, overflow, empty
or sparse frames, unreadable labels, and anything that does not match what is said at that moment. If `check`
reports a layout or contrast error on one of your ids, fix it; a deliberate overlap gets `data-layout-allow-overlap`
on that block only.

Return: per scene, what the probe, the anchor check and `check` reported and what you fixed, the still paths you
read, and one line per subtitle line on its visible change.
