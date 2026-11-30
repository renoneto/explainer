# Writing the script (`narration.json`)

Read at steps 1 and 2. The script is the single source of truth for words: subtitles, chapter names and the numbers on screen all come from it.

## What may appear beyond the source

- **Every number and claim on screen comes from the source.** List each number you will use with its location (section, table, line) before writing.
- **Background the source assumes** (what the system is, who uses it, who checks it) may come from the user or the request. State it plainly and add no figures to it.
- **Allowed additions:** a plain translation of a source number (0.95 as "19 times in 20"); scale anchors (axis ticks, a perfect case drawn without a number); labelled examples.
- **Not allowed:** any new measurement, estimate or claim.
- **Illustrative values** (a sample table, an invented invoice) carry an on-screen "Example values" label, and the voice says "for example".

## Chapter sets

Set each scene's `name` (the chapter title, shown in the MP4 chapter list) and `section` (groups chapters on the timeline). Start from `templates/narration.template.json`. Pick the set that matches the report; mix when a report is two kinds at once.

### Experiment or analysis (the default)

| # | Chapter | Length | Job |
|---|---|---|---|
| 1 | Hook (Setup) | 15 to 25 s | One person, one concrete consequence, then the question. Label invented example values "Example". |
| 2 | The answer up front (Setup) | 15 to 25 s | The headline in a sentence, and the status (experiment, proposal or live), so a viewer can stop here. |
| 3 | The world (Setup) | 30 to 40 s | What the system is and who touches it. Define only what later chapters need. |
| 4 | What was tested, on what (The test) | 30 to 60 s | The candidates, the data, how the sample was chosen and what its rate does and doesn't mean. |
| 5 | How "good" is judged (Results) | 20 to 30 s | The metric through an everyday analogy, the perfect case first. |
| 6 | Results (Results) | 20 to 40 s each | One scene per claim: claim, number, plain translation, so-what. Put the mechanism beside its result. Show the losers' figures when they decide the case. |
| 7 | Limits and status (Wrap-up) | 25 to 40 s | What is unproven and how it could move the answer. |
| 8 | Takeaways (Wrap-up) | 20 to 30 s | Three numbered sentences, each 15 words or fewer, spoken word for word, the same as chapter 2. |
| 9 | Next and the decision (Wrap-up) | 15 to 25 s | Who does what next; end on the title card. |

### Incident review or postmortem

| # | Chapter | Section | Job |
|---|---|---|---|
| 1 | What happened | What happened | The failure in one sentence, as a user felt it. Status: resolved, mitigated or open. |
| 2 | Impact | What happened | Who and how many, for how long, with bases ("312 of 4,100 jobs"). |
| 3 | Timeline | What happened | Start, detection, mitigation, resolution, on a drawn clock. Name the gap between start and detection. |
| 4 | Root cause | Why | The chain from trigger to harm, one link per line. The cause, not the person. |
| 5 | The fix | Why | What changed, and what it guards against. |
| 6 | Follow-ups | What next | Each action, its owner role and its state (done, in progress, not started). |
| 7 | Takeaways | What next | Three sentences, the same as chapter 1's opening claim where they overlap. |

### Status or quarterly report

| # | Chapter | Section | Job |
|---|---|---|---|
| 1 | The headline | Summary | The one thing to know this period, and whether it is on track. |
| 2 | Goals and where they stand | Summary | Each goal with its status colour, counts before percentages. |
| 3 | What moved | Progress | One scene per real change, with the from-value and the to-value. |
| 4 | What slipped and why | Progress | Misses with their cause, beside the goal they hit. |
| 5 | Risks | Ahead | What could move the next period, and what would show it early. |
| 6 | Next period | Ahead | Commitments and asks: who decides what. |
| 7 | Takeaways | Ahead | Three sentences, spoken word for word. |

**Write the three takeaways first,** whatever the set. Then write the rest to earn them.

## Short films about agent work

For a pull request, a working session or a decision, set top-level `"format": "short"` in `narration.json`.
Use 250 to 380 spoken words across 3 to 6 chapters, with no more than 5 lines in any chapter.
Aim for 120 to 180 seconds after voicing. Check the total with `align.py --plan`.

| Default chapter | What to show |
|---|---|
| What was asked | The request and what success would look like for the person who made it. |
| What the agent did | The few actions or decisions that led to the result. Leave out routine steps. |
| What changed | The smallest useful before-and-after. Show the relevant file or decision in context. |
| The evidence | Tests and checks that actually ran, what passed or failed, and what they did not cover. |
| What you should check or decide | One concrete review step or decision, and who owns it if the source says. |

Combine neighboring chapters when they make one point. Keep the short film useful on its own.
A separate "go deeper" film can pick up the same example where the short ends. Use it for the
mechanism, alternatives, or test details the viewer does not need for the first decision.

## How the narration talks (every chapter)


Every chapter follows this shape:

1. **Say the one idea first.** One sentence, plain words, before any detail. The viewer knows what to listen for. A chapter with two ideas is two chapters, or one idea is cut.
2. **Walk it in two or three counted steps** ("First... Second... Third..."), inside the running example. Counting lets a viewer who drifted find their place.
3. **Show it, then name it.** Describe what happens in the example, then give it the term: "the model writes a short note: deploy the front end. That note is what people call a tool call." Never open a line with a term the viewer hasn't seen happen.
4. **Close on a one-line recap**, short enough to repeat: "The model suggests, and your code acts." The takeaways chapter reuses these recap lines word for word.

Line rules:

- **One idea per line**, about 20 spoken words or fewer. A line that needs "and" to join two claims becomes two lines.
- **Write to be heard, not read.** No parentheses, no lists of four, no "meaning ..." asides mid-sentence. Read every `say` aloud once; if you'd stumble or need to re-read it, rewrite it.
- **One running example for the whole film** (see "Lessons from review rounds"). Every chapter opens by returning to it ("Back to the deploy bot.") unless the chapter is the hook.
- **An analogy only when the example can't show the idea**, at most one per chapter, and never alongside the example in the same line. An analogy that competes with the example is cut.
- **Pace: about one idea a minute.** Short is fine: a chapter is done when its recap lands, not when it reaches a length.

Reference scripts (copied into the skill): `templates/style-examples/B-story.json` (show then name, one example) and `templates/style-examples/C-teacher.json` (idea first, counted steps, recap); the chosen style takes C's frame and B's way of introducing terms.

## Choosing analogies (only where the example can't show it)

A method, metric or mechanism the running example cannot show gets an everyday analogy that one diagram can show. The method: **name what the thing does, in a verb phrase, then name the everyday activity that does the same job.** "Repeats a measurement to see if it holds" leads to "the same witness asked five times". Check the analogy fails in the same places as the real thing; drop it if it suggests a property the real thing lacks. Keep it to 3 or fewer per film; each one costs the viewer a switch away from the example.

Starting points by domain:

- **Measurement and scoring:** the same witness asked five times (a repeated measurement); an editor with a style guide (a judge with instructions); a balance-scale contest (ranking, AUC); a weather forecaster (calibration); a sorting gate (a threshold).
- **Incidents:** a domino chain (cause to effect, one link per line); a blast radius (who was hit and who was not); a smoke detector (alerting, and how late it went off); a fuse box (a circuit breaker).
- **Process changes:** a relay baton handoff (ownership passing between teams); a checklist on a clipboard (a new review step); a traffic light (a gate that holds work until ready); a photocopier (copied records); a rubber stamp (a repeated mistake).
- **Money:** a leaky bucket (churn or waste); a jar filling with coins (savings building up); a scale with weights on each pan (cost against benefit); a household budget envelope (allocation).

## Words and numbers

- **One word, one meaning.** Keep a list of defined terms. Rename a common word given a narrow meaning ("plan option", not "plan"). Never swap synonyms: pick "rating" or "score", not both.
- **Counts before percentages,** always with the base: "1 in 200", "4 of every 5 mistakes the auditors found".
- **State the status** (experiment, proposal, live, resolved, on track) and never call a recommendation "the conclusion". Give a sample's origin when it was not random, and never present a sample rate as the system's general rate.
- **Caveats beside the claim they qualify,** and repeated in the limits chapter.
- **Cut detours that change no decision.** Give cost in the unit the decision uses, or say plainly that it is unknown.
- **Talk to the viewer:** "you", short sentences (under about 20 words), one number per sentence where possible. Never four numbers in one breath.
- **`say` spells numbers out** ("zero point eight nine", "A.U.C."); `show` uses digits.

## Word budget

`UK_Charlotte` (Ming, slowed to 0.8) speaks about 2 words a second, about as fast as the old `bm_george` at 0.9 (one chapter: 48.4 s against 47.3 s). Each scene adds about 1.3 s and each line about 0.35 s of pauses. A 6 to 9 minute film is about 700 to 1,000 words. `align.py --plan` gives the real total after voicing.

## Cold-viewer test (before building any scene)

Give `narration.json` alone to a fresh subagent. Ask for: its takeaways, the numbers it remembers, what is decided versus proposed, its open questions, and any term used before it was defined or with two meanings. Also ask it to check each chapter against "How the narration talks": does the chapter state its idea first, show each term before naming it, stay on the running example, and end on a recap line? And to list every `say` line it would have to hear twice. Fix the script until its answers match the source.

## People and privacy check

No real customer, client, employer or personal name appears on screen or in the voice unless the user says so. Use a role ("a benefits lead", "the on-call engineer") or a labelled example name. Check every `say`, `show` and on-screen label, plus `mast`, before the first scene is written.

## Lessons from review rounds (apply to every film)

- **Follow one concrete example from the hook to the resolution.** Pick one value, record or case in the hook (a wrong $50 deductible, a missed alert, a late payment). Show it where each result touches it: rated low, caught in review, flipped to the right value just before the end card. Draw it as the same card every time it returns, never as ad-hoc tiny tags. A viewer who remembers nothing else remembers the example's fate.
- **One spoken number per line, at most two.** Lists ("Haiku 0.75, consensus 0.72, Qwen 0.66 and Ministral 0.57") lose the viewer. Say the number that decides, plus the one that makes it vivid ("barely better than a coin flip"). Leave the rest on screen, unspoken.
- **Don't introduce four things in one breath.** Name the one to watch; group the rest ("the other three were tried as alternatives").
- **The ask is the most important line.** In the next chapter, say plainly what is being decided and by whom, and show it full size on screen.
- **Length:** 6 to 8 minutes for a full report. First-time viewers called 9 minutes a drag in the middle. Cut caveat lists to one line each; give the caveats chapter no more than 4 lines.
- **Derived numbers:** simple arithmetic on source numbers (a difference between two clock times, a sum, a ratio) may go on screen if the line says what it was derived from ("5 h 35 min from the first failure to the first report"). Never compute a new rate or estimate.
- **Incident and status sets: lengths.** Give each chapter 15 to 30 s; a 2 to 3 minute film is about 250 to 330 spoken words. The takeaways chapter repeats the hook's claim where they overlap, so the film ends on what it opened with.
