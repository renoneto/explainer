# Writing a scene spec

You write one small JSON file per chapter, `<proj>/specs/<scene>.json`. The engine turns it into the scene
`hf/compositions/<scene>.html` from tested templates. You never write HTML, CSS, GSAP or seconds.

The engine derives everything else:

- ids prefixed `<scene>-`;
- the headline;
- the opening from the previous chapter's last frame;
- the step rail;
- exits and the hold to the cut;
- sound cues;
- every `WORD(...)` call, with `nth` chosen so the phrase lands on the beat's own line.

Run these in order:

```
python3 tools/check_spec.py <proj> [scene ...]   # fails fast, names the beat
python3 tools/spec_build.py <proj> [scene ...]   # writes hf/compositions/<scene>.html (after hf_build.py)
```

`spec_build.py` runs the checker first and writes nothing on an error. It also refuses to overwrite a hand-written
scene unless you pass `--force`. Then run the render checks from the plugin.
The first chapter opens on its first picture. Later chapters hold the previous chapter's final picture until the
new picture arrives. If you rebuild just one chapter, rebuild the next spec-built chapter too so its opening stays in sync.

## The file

```json
{"scene": "fees", "headline": "Fees compound against you", "rail": ["step one", "step two"],
 "beats": [ {beat}, {beat}, ... ]}
```

- `headline`: a claim, not a label. At most 42 characters.
- `rail` (optional): 2 to 4 counted steps, each at most 22 characters. Light each chip with a beat or reveal `"rail": i`.
  The checker fails a chip that is never lit.

## A beat

| key | meaning |
|---|---|
| `line` | the narration line (0-based) the beat belongs to. Beats go in line order. |
| `template` | one of the catalogue below, `html`, or `none` (emphasis only, draws nothing). |
| `variant` | the template's variant. The first one listed is the default. |
| `slots` | the template's content. Only the slots listed below are allowed. |
| `at` | when the beat lands: a phrase spoken on its line. Default: the line's start. |
| `reveal` | `[{"part": "<part>", "at": "<phrase>"}]`: a part appears on its word. `{"rail": i, "at": ...}` lights a chip. |
| `emphasis` | `[{"do": "<move>", "target": "<ref>", "at": "<phrase>", ...}]` (see Emphasis). |
| `exit_prev` | how the previous main beat gives way to this one. Use `dim` (default), `blur`, `corner`, `keep`, `grow`, `focus` or `match`. |
| `camera` | `"push:<ref>"` moves in on a part. `"pull"` moves back. At most 3 moves a scene. |
| `in` | `"<ref>"`: draw this beat inside a part of an earlier beat, not as a new main element. |
| `id` | a name so later beats can address this beat (`"id": "costs"` gives `costs.left`). |
| `rail` | lights rail chip i when the beat lands. |
| `html` | the escape hatch's markup (template `html` only). |

**Anchors.** A phrase must be spoken on the beat's own line, with words exactly as in `say`. Matching ignores case
and punctuation. Write numbers as they are voiced ("seven percent", not "7%"). Other anchor forms:

- `{"word": "<phrase>", "offset": 0.4}` adds an offset in seconds.
- `{"word": ..., "line": 3}` anchors on another line.
- `{"line": 3, "offset": 0.5}` anchors on a line's start.

Phrases cannot contain `'`.

Parts are hidden until their reveal, item `at` or `move.at`. List, table and tree rows reveal in reading order.
Use row anchors to time them to the voice. Without anchors, they stagger by 0.12 s. When the first row has an anchor and
the beat does not, the whole sheet lands on the first row. The first chapter may show its first unanchored row at frame zero.

Verdict and recap words follow the matching spoken words. A word with no match waits for the next matched word or the
end of that line. Use the spoken wording for the most precise reveal. During a hold over 3 s with no other motion, the
engine eases no properties except the focused layer's linear 100%–103% zoom. It stops before any transition or mark.

**Numbers.** Every number a slot shows must be in the script's `show` text or the source file. Every number a
subtitle gives must be shown by some slot. A slot or label reading "Example value" turns the first rule into a
warning. Step markers (rail chips, numbered lists) are drawn by CSS, so they never count as numbers.
The rule also covers code and paths in agent-work templates. Include the relevant excerpt in the source.

**Subtitle overlap.** The checker warns when a card repeats more than half of the subtitle's words on its reveal line.
Show the value or example instead. Recaps, verdicts and cards marked `takeaway: true` are exempt.

**Every line needs a visible change:** a beat, a reveal, an emphasis or a chip.
After timing, the checker warns if the picture holds still for more than five seconds inside one narration line.
Add a highlight, mark or swap where the voice names the change.

### Choose a transition

- Use `dim` to leave a faint reminder, `blur` to clear the stage, or `corner` when the old picture is still useful for comparison.
- Use `keep` when both pictures should stay at full strength.
- Use `grow` when the old picture expands into a fuller view of the same idea.
- Use `focus` to shift attention from one object to another.
- Use `match` when a number or table value changes and the rest should stay put.

The last three join two main beats in the same chapter. A `match` joins two number cards with only the value changed,
or two tables with the same title, headings and row count. Use each beat in at most one match. A match replaces
the value roll and row staggers for that pair. Do not set `start`, enable `count_up` explicitly, swap or reveal
individual parts of either beat, apart from the table highlight.

## Parts and references

A `<ref>` is one of these:

- a part of the current beat: `delta`, `node.1`, `left.strike`;
- `<template>.<part>` for the most recent beat of that template: `bars.1`;
- `<id>.<part>` for a beat with that id;
- just `<template>` or `<id>` for the whole beat.

Item parts take their index: `bars.0`, `cards.2`, `list.1`, `node.0`, `mark.1`. Misspelled parts fail and list the
parts that exist.

## Emphasis

| move | does | extra keys |
|---|---|---|
| `dim` | fades everything else in the beat back (or the target's siblings) | `target` optional |
| `highlight` | brings the target forward with an accent edge and dims its siblings | `tone` |
| `ring` | draws a ring around the target | `tone` |
| `settle` | a soft confirming glow (with sound; at most 2 a scene) | `tone` (default right) |
| `badge` | a small pill on the target's corner | `text` (at most 24 characters), `icon`, `tone` |
| `strike` | strikes the target through | `tone` (default wrong) |
| `mark` | draws a pen stroke on the spoken word | `style` (`ring`, `underline`, `arrow` or `strike`), optional `note` (24 characters), `tone` (ink or accent) |
| `swap` | replaces a value in place; on bars it also rescales the bar | `text`, optional numeric `value` |
| `fixed` | changes a bad card or red table highlight to green, a failing test to passing, or a file icon to file-check | none |

Use at most one `mark` per narrated line. Anchor it to a spoken word. Use ink unless the mark points to the
film's answer, which may be ochre (`accent`). The optional note sits on a short drawn line.
Use `fixed` on the spoken resolution, for example `{"do":"fixed","target":"tests.row.0","at":"now passes"}`.
A named test result changes in place. Author aggregate test counts for the snapshot you want to show.

## Templates

Tones: `accent` (ochre, the one thing that matters), `main` (teal), `wrong` (red), `right` (green), `ink`.
Icons are Lucide names from the bundled catalogue.

Each catalogue entry gives its variants, its slots (a number is the character limit; `*` marks a required slot), and
its parts.

- **number** (`plain`, `delta`): one key number, drawn at 96 px or more.
  - Slots: `value*`(12), `caption`(48), `over`(40), `icon`, `tone`, `start`(12), `count_up`(bool, default true), `delta`(32, delta variant).
  - Parts: card, icon, over, value, caption, delta.
  - Single quantities and durations (such as `1m 55s`) roll from `start`, a compatible `was …` delta or an earlier
    compatible number in the same scene, otherwise zero. The final text is exactly as written. Before/after splits
    and numeric scale labels also roll where the existing slots give a start. Use `count_up: false` for static identifiers.
- **bars** (`grouped`, `stacked`): sizes against each other, or shares of one whole.
  - Slots: `mode`, `unit`(4), `max`, `title`(56).
  - Items (1–6): `label*`(28), `value*`, `display`(12), `tone`, `at`.
  - Parts: `0`, `1`, ... and title.
  - Fills grow from zero. A `swap` changes a bar's value and length.
- **cards** (`row`): 1 to 5 cards. A single card is drawn as one large concept card.
  - Slots: `verdict`(44), `verdict_tone`.
  - Items: `icon`, `title*`(32), `text`(90), `tone`, `at`, `takeaway` (bool, only for a takeaway).
  - Parts: `0`.., verdict.
- **list** (`plain`): a sheet of short rows.
  - Slots: `title`(48), `numbered`(bool).
  - Items (1–6): `text*`(52), `icon`, `tone`, `at`.
  - Parts: sheet, title, `0`...
- **table** (`plain`): real rows from the script or source, with one cell marked in a meaning colour.
  - Slots: `title`(48), `columns*` (1–4 headings, 24 characters each), `rows*` (1–5 objects with a `cells` array of
    matching length, 40 characters per cell, optional `at`), `highlight*` (`row`, `column`, optional `tone`, default ochre).
  - Row and column indexes start at zero. Target `row.1` for the second row or `cell.1.0` for the second row's first cell, or time the colour with a reveal of `highlight`.
- **recap** (`plain`): the closing one-line card, centred, with the scene dimmed behind it.
  - Slots: `text*`(90), `highlight`(60, must be part of text), `icon`, `tone`.
  - Parts: card, highlight.
- **split** (`versus`, `shift`, `myth_fact`, `before_after`): two cards side by side.
  - Slots: `left*`, `right*`, each a card {`icon`, `title*`(40), `text`(80), `tone`, `label`(24)}; `strike`(bool).
  - Parts: left, right, mid, left.strike.
- **scale** (`range`, `dial`, `dates`): where values sit on an axis, a gauge, or a timeline.
  - Slots: `title`(56), `ends`[2 numbers], `ends_labels`[2 texts], `needle`, `band` {`from*`, `to*`, `label`, `tone`},
    `move` {`to*`, `label`, `at`}.
  - Marks (1–6): `value`, `label*`(30), `date`(16), `tone`, `at`.
  - Parts: axis, band, mark.N, needle, move. The axis draws on and the band grows from zero.
- **flow** (`chain`, `fork`, `cycle`): steps joined by arrows. A cycle needs 3 or more nodes.
  - Nodes (2–5): `title*`(26), `text`(44), `icon`, `tone`, `at`.
  - Edges: {`from`, `to`, `label`(20), `at`}. Arrows draw on. An edge `at` sends one dot along it on the
    hand-off word. Otherwise a timed destination node supplies the word. Untimed arrows do not get a dot.
  - Parts: node.N, edge.N.
- **figure** (`plain`): an image from the project (`src`, PNG or JPEG), wiped in, with marks on it.
  - Slots: `src*`, `source`(70), `pill`(40), `side` card.
  - Marks (1–5): `box*`[x, y, w, h in image pixels], `shape`(box|ring), `label`(24), `tone`, `at`.
  - Parts: img, mark.N, side, pill.
- **quote** (`plain`): a sourced quote.
  - Slots: `text*`(160), `who`(40), `highlight`(80), `tone`.
  - Parts: card, text, who, highlight, mark.
- **balance** (`plain`): two weights on a beam.
  - Slots: `left*`, `right*`, each {`label*`(24), `items`[up to 3, 26 each], `tone`}; `tip` (left|right|level).
  - Parts: left, right, tip (reveal `tip` to tip the beam on a word).
- **icon_grid** (`plain`): "n in total": a grid of icons with some lit.
  - Slots: `total*`, `lit*`, `icon*`, `label`(48), `tone`.
  - Parts: grid, lit, label.
- **diff** (`plain`): a one-file code diff, with green added rows and red removed rows.
  - Slots: `path*`(60), `caption`(48).
  - `lines` (1–10): `text*`(64), `kind` (add|del|ctx, default ctx), `at`. Keep the code indent. The template adds the signs.
  - Parts: path, line.N, caption.
- **code** (`plain`): a before-and-after excerpt on paper. Shared tokens glide, removed tokens fade, and new tokens rise.
  - Slots: `before*` and `after*` (code strings), `path`(60), `lang`(20). Use only the source lines that fit at 40 px.
  - Parts: `code` (the excerpt), `changed` (the changed rows). Reveal `changed` on the words that explain the edit.
    If you omit the reveal, the move starts just after the card lands. A soft highlight appears after the move.
- **tree** (`plain`): the relevant part of a file tree.
  - `items` (1–8): `path*`(48), `depth` (whole number 0–3, default 0), `state` (added|changed|removed|same, default same),
    `note`(24), `at`. End a directory path with `/` to show a folder icon.
  - Parts: node.N.
- **timeline** (`plain`): the commits, decisions, checks or messages in the order they happened.
  - `items` (2–6): `when`(16), `title*`(40), `kind` (commit|decision|test|message, default commit), `at`.
  - Parts: item.N and item.N.spine. Each segment of the spine draws when its item arrives.
- **tests** (`plain`): a grid of test counts and optional named results.
  - Slots: `total*`, `passed*`, `failed` (nonnegative whole numbers, passed plus failed cannot exceed total), `label`(48).
  - `rows` (0–6): `name*`(40), `state` (pass|fail|skip, default pass), `at`. The count grid lands with the beat.
  - Parts: grid, row.N, label.
- **message** (`plain`): chat bubbles between a person and an agent.
  - `items` (1–4): `who` (user|agent, default agent), `text*`(120), `at`.
  - Parts: bubble.N.
- **html**: the escape hatch for a one-off picture no template draws.
  - Put the markup in the beat's `html` key: absolute positions inside the 1640 x 605 content zone, palette
    variables, text 28 px or more.
  - Every id and class must start with `<scene>-`. No `<script>`.
  - Each id becomes a part (address it without the prefix: `"part": "note-msg"`).
- **none**: no drawing. Use it for emphasis on an earlier beat (for example a swap on the next line).

## Example

```json
{"scene": "compound", "headline": "Interest earns interest", "beats": [
 {"line": 0, "template": "number", "slots": {"value": "$1,000", "caption": "at 7% a year", "icon": "piggy-bank", "tone": "main"},
  "reveal": [{"part": "caption", "at": "seven percent"}]},
 {"line": 1, "template": "number", "variant": "delta", "exit_prev": "corner", "at": "after one year",
  "slots": {"value": "$1,070", "caption": "after one year", "delta": "+$70 interest", "tone": "accent"},
  "reveal": [{"part": "delta", "at": "the seventy"}]},
 {"line": 2, "template": "flow", "variant": "cycle",
  "slots": {"nodes": [{"title": "balance", "icon": "wallet"}, {"title": "interest", "icon": "percent", "tone": "accent"},
                      {"title": "bigger balance", "icon": "trending-up"}]},
  "reveal": [{"part": "node.1", "at": "interest on that"}, {"part": "node.2", "at": "that is compounding"}]},
 {"line": 3, "template": "bars", "exit_prev": "blur", "slots": {"mode": "grouped", "unit": "$", "max": 8000, "items": [
   {"label": "simple", "value": 1700, "display": "$1,700", "tone": "main", "at": "simple interest"},
   {"label": "compound", "value": 1967, "display": "$1,967", "tone": "accent", "at": "compounding gives"}]}},
 {"line": 4, "template": "none", "emphasis": [
   {"do": "swap", "target": "bars.1", "text": "≈$7,600", "at": "seven thousand six hundred"},
   {"do": "badge", "target": "bars.1", "text": "30 years", "tone": "ink", "at": "thirty years"}]},
 {"line": 5, "template": "recap", "slots": {"icon": "clock", "text": "Interest on interest turns time into money.",
  "highlight": "turns time into money", "tone": "accent"}}
]}
```

This example is shortened from the public example film in `tests/fixtures/spec/` (four chapters, every template but figure), which passes every check.

## Choosing a template

| the line says | template |
|---|---|
| one number matters | number |
| A is bigger than B, or parts of a whole | bars |
| two to five named things | cards |
| a short list | list |
| this, not that | split (`versus`, `myth_fact`) |
| it changed from A to B | split (`before_after`, `shift`) |
| where a value sits | scale |
| one thing leads to another | flow |
| a chart or screenshot from the source | figure |
| someone said it | quote |
| a trade-off | balance |
| n in m | icon_grid |
| what changed in one file | diff |
| how a source excerpt changes in place | code |
| which files were touched | tree |
| what the agent did in order | timeline |
| which checks passed or failed | tests |
| what the person and agent said | message |
| the chapter's one sentence | recap (last beat) |
| nothing above fits | html |
