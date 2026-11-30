"""Write the shared layer of a film's HyperFrames project at <project>/hf/ from narration.json and align.py's
timing/ outputs. Run it after every align.py; it never touches a scene file that exists.
  hf/index.html              root: paper ground, one host per scene at its exact start and length, the
                             frame and subtitle hosts, the narration audio, the look (fonts, colours, .ev-head)
                             and the timing helpers WORD, AT, END and EV.head / EV.hold (from timing/words.json);
                             previews, snapshots, review stills and hyperframes check use it
  hf-cache/page/<id>/index.html  one chapter's page: that scene alone from 0 s, without the frame and subtitle
                             hosts, beside links to hf/compositions and hf/assets; make-video.sh renders each chapter
                             from its page, so a chapter's frames depend on that chapter alone
  hf/overlay.ass             the frame and the subtitles again, for libass: make-video.sh burns it into each rendered
                             chapter (fonts: hf/overlay-fonts/, static cuts of the same fonts)
  hf/compositions/frame.html masthead (rule, chapter label, subject) and timeline bar with clock
  hf/compositions/subs.html  burned-in subtitles timed from timing/captions.json
  hf/compositions/<id>.html  a scene skeleton, only when the scene has no file yet (templates/hf/scene.template.html)
  hf/compositions/components/  registry components to copy from (templates/hf/components)
  hf/assets/fonts/, hf/assets/grain.png, hf/assets/narration.wav, hf/hyperframes.json, hf/meta.json
Every timed element in the shared layer is written in the HTML with a stable id; only the scenes are hand-written.
`--keys` prints each chapter's render-cache key instead; `--overlay-keys "<encoder args>"` each chapter's
overlaid-segment key (make-video.sh uses both; env FPS and QUALITY go into both).
Usage: python3 hf_build.py <project> [--keys | --overlay-keys "<encoder args>"]"""
import hashlib, html, json, os, re, shutil, sys

import runtime
try: import progress
except ImportError: progress = None

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, '..', 'templates', 'hf')
SPEC_MOTION = open(os.path.join(TPL, 'spec-motion.js')).read()
W, H, X0, X1, BAR1 = 1920, 1080, 140, 1780, 1620  # BAR1: the timeline bar ends here; the clock sits right of it
CAP_TOP, CAP_H, CAP_PX, CAP_LH = 862, 124, 40, 52  # subtitle box top and height, font size and line height (1.3)
PAL = {'ground': '#f7f3ea', 'ink': '#23221f', 'ink2': '#4c4a44', 'ink3': '#7d7a71', 'rule': '#ddd6c7',
       'card': '#fffdf8', 'accent': '#b47f1f', 'main': '#2f7d78', 'wrong': '#b8543f', 'right': '#4f8a5b'}
FONTS = [('Newsreader', 'Newsreader.woff2', '200 800'), ('Libre Franklin', 'LibreFranklin.woff2', '100 900'),
         ('JetBrains Mono', 'JetBrainsMono.woff2', '100 800')]
# The overlay's weights as static fonts for libass (tools/static_fonts.py cuts them into templates/hf/fonts/static/).
# Chrome sets Newsreader's optical size to the font size; the subtitles are 40 px.
STATIC_FONTS = {'EV Newsreader 400': ('Newsreader.woff2', {'wght': 400, 'opsz': 40}),
                'EV Newsreader 600': ('Newsreader.woff2', {'wght': 600, 'opsz': 40}),
                'EV Franklin 500': ('LibreFranklin.woff2', {'wght': 500}),
                'EV Franklin 600': ('LibreFranklin.woff2', {'wght': 600}),
                'EV Franklin 700': ('LibreFranklin.woff2', {'wght': 700}),
                'EV Franklin 800': ('LibreFranklin.woff2', {'wght': 800}),
                'EV Mono 400': ('JetBrainsMono.woff2', {'wght': 400})}
FONT_CSS = ''.join(f'@font-face{{font-family:"{f}";src:url("assets/fonts/{n}") format("woff2");font-weight:{w};'
                   f'font-display:block;}}' for f, n, w in FONTS)
E = lambda s: html.escape(str(s), quote=True)
num = lambda x: f'{x:.3f}'.rstrip('0').rstrip('.') or '0'

# The timing helpers every scene uses. Times are seconds into the scene (the scene's own timeline starts at 0).
HELPERS = r'''
window.WORD = function (id, phrase, offset, nth) {
  // seconds into scene `id` when `phrase` starts being spoken, plus offset; nth = which occurrence (0-based).
  // Matches whole words of the voiced script (narration.json say: numbers spelled out), ignoring case and punctuation.
  var norm = function (w) { return w.toLowerCase().replace(/[^a-z0-9]/g, ''); };
  var want = phrase.split(/\s+/).map(norm).filter(Boolean), all = [], seen = 0;
  (EV.words[id] || []).forEach(function (l) { l.words.forEach(function (w) { all.push(w); }); });
  for (var i = 0; i + want.length <= all.length; i++) {
    var hit = true;
    for (var k = 0; k < want.length; k++) if (norm(all[i + k][0]) !== want[k]) { hit = false; break; }
    if (hit && seen++ === (nth || 0)) return Math.max(0, all[i][1] + (offset || 0));
  }
  console.warn('WORD: "' + phrase + '" is not spoken in scene "' + id + '", so its beat lands at 0 s');
  return 0;
};
// seconds into scene `id` when narration line `line` (0-based) starts, plus offset
window.AT = function (id, line, offset) { var l = (EV.words[id] || [])[line]; return l ? Math.max(0, l.start + (offset || 0)) : 0; };
// seconds into scene `id` that is `before` seconds before it ends
window.END = function (id, before) { return Math.max(0, (EV.dur[id] || 0) - (before || 0)); };
// the headline: words blur in one after another at `at`, then hold, dead still, until the scene ends
EV.head = function (tl, sel, at) {
  var el = document.querySelector(sel); if (!el) return;
  var words = el.textContent.trim().split(/\s+/); el.textContent = '';
  words.forEach(function (w, i) {
    var s = document.createElement('span'); s.textContent = w; s.style.display = 'inline-block';
    el.appendChild(s); if (i < words.length - 1) el.appendChild(document.createTextNode(' '));
    if (at <= 0) tl.set(s, { opacity: 1, filter: 'blur(0px)' }, 0);
    else tl.fromTo(s, { opacity: 0, filter: 'blur(6px)' }, { opacity: 1, filter: 'blur(0px)', duration: 0.16, ease: 'power2.out' }, at + i * 0.07);
  });
};
// stretch the scene's timeline to its slot, so everything it shows holds until the cut
EV.hold = function (tl, id) { tl.set({}, {}, END(id, 0.04)); };
// sound cues are read from the scene file by tools/sfx.py, not played by the page
EV.sfx = function () {};
'''

SHARED_CSS = f'''
:root{{{';'.join(f'--{k}:{v}' for k, v in PAL.items())};--second:var(--ink);--lift:0 26px 50px -26px rgba(35,34,31,.42), 0 2px 6px rgba(35,34,31,.06);--flat:0 1px 2px rgba(35,34,31,.06)}}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:var(--ground)}}
#paper{{position:absolute;left:0;top:0;width:{W}px;height:{H}px;background:var(--ground)}}
#paper::after{{content:"";position:absolute;inset:0;background:url(assets/grain.png);opacity:.07;mix-blend-mode:multiply}}
#paper::before{{content:"";position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%, transparent 55%, rgba(120,100,60,.06) 100%)}}
.host{{position:absolute;left:0;top:0;width:{W}px;height:{H}px}}
.ev-head{{position:absolute;left:{X0}px;top:112px;width:{X1 - X0}px;font-family:"Newsreader",serif;font-size:84px;line-height:1.05;font-weight:500;letter-spacing:-0.01em;color:var(--ink);white-space:nowrap}}
'''


def load(proj):
    nar = json.load(open(f'{proj}/narration.json'))
    t = f'{proj}/timing'
    if not os.path.exists(f'{t}/timeline.json'):
        sys.exit('no timing/timeline.json: run align.py first')
    return nar, json.load(open(f'{t}/timeline.json')), json.load(open(f'{t}/captions.json')), json.load(open(f'{t}/words.json'))


def sections(tl):
    secs = []
    for c in tl['chapters']:
        s = c.get('section') or c['name']
        if secs and secs[-1]['name'] == s:
            secs[-1]['end'] = c['start'] + c['dur']
        else:
            secs.append({'name': s, 'start': c['start'], 'end': c['start'] + c['dur']})
    return secs


def bar_layout(tl):
    """The timeline bar's geometry, shared by frame.html and overlay.ass: x(t), each section's bar (left, width) and
    label left, the chapter ticks inside a section, and the clock's whole seconds."""
    total, ch = tl['total'], tl['chapters']
    x = lambda t: X0 + (BAR1 - X0) * t / total
    secs, name_x = [], 0  # a section label never starts before the previous label ends (short sections on long films)
    for j, s in enumerate(sections(tl)):
        l = x(s['start']) + (5 if j else 0)
        nl = max(l, name_x)
        name_x = nl + len(s['name']) * 15.5 + 24  # 18px uppercase, .12em tracking, bold "now" state
        w = x(s['end']) - x(s['start']) - (5 if j else 0) - (5 if s['end'] < total - 1e-6 else 0)
        secs.append({**s, 'l': round(l, 1), 'w': round(w, 1), 'nl': round(nl, 1)})
    ticks = [(j, round(x(c['start']), 1)) for j, c in enumerate(ch)
             if j and (c.get('section') or c['name']) == (ch[j - 1].get('section') or ch[j - 1]['name'])]
    fmt = lambda s: f'{int(s) // 60}:{int(s) % 60:02d}'
    clock = [(i, min(1, total - i), f'{fmt(i)} / {fmt(total)}') for i in range(int(total) + (1 if total % 1 else 0))]
    return x, secs, ticks, clock


NAME_STATES = (('future', '#6b675e', 500), ('now', PAL['ink'], 800), ('past', PAL['ink2'], 600))


def frame_html(nar, tl):
    total, ch = tl['total'], tl['chapters']
    x, secs, ticks, clock = bar_layout(tl)
    css = f'''{FONT_CSS}
#root{{position:absolute;inset:0;pointer-events:none;font-family:"Libre Franklin",sans-serif}}
.fr-rule{{position:absolute;left:{X0}px;top:56px;width:{X1 - X0}px;height:2px;background:var(--ink)}}
.fr-kick{{position:absolute;left:{X0}px;top:70px;font-size:22px;font-weight:700;letter-spacing:.18em;text-transform:uppercase;color:var(--main);white-space:nowrap}}
.fr-mast{{position:absolute;right:{W - X1}px;top:70px;font-size:22px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;color:var(--ink2);white-space:nowrap}}
.fr-sec{{position:absolute;top:1044px;height:4px;border-radius:2px;background:var(--rule);overflow:hidden}}
.fr-past{{position:absolute;top:1044px;height:4px;border-radius:2px;background:var(--main)}}
.fr-fill{{position:absolute;left:0;top:0;width:100%;height:100%;background:var(--accent);transform-origin:0 50%}}
.fr-tick{{position:absolute;top:1040px;width:2px;height:12px;background:var(--ink3)}}
.fr-name{{position:absolute;top:1010px;font-size:18px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;white-space:nowrap}}
.fr-name.future{{color:#6b675e;font-weight:500}} .fr-name.past{{color:var(--ink2)}} .fr-name.now{{color:var(--ink);font-weight:800}}
.fr-dot{{position:absolute;left:0;top:1040px;width:12px;height:12px;border-radius:50%;background:var(--accent);box-shadow:0 0 0 3px var(--ground)}}
.fr-clock{{position:absolute;right:{W - X1}px;top:1034px;font-family:"JetBrains Mono",monospace;font-size:18px;line-height:24px;color:var(--ink2)}}'''
    el = ['<div id="fr-rule" class="fr-rule"></div>']
    if nar.get('mast'):
        el.append(f'<p id="fr-mast" class="fr-mast">{E(nar["mast"])}</p>')
    for c in ch:
        el.append(f'<p id="fr-k-{E(c["id"])}" class="clip fr-kick" data-start="{num(c["start"])}" data-duration="{num(c["dur"])}">{E(c.get("kick") or c["name"])}</p>')
    js = []
    for j, s in enumerate(secs):
        geo = f'left:{s["l"]:.1f}px;width:{s["w"]:.1f}px'
        el.append(f'<div id="fr-s{j}" class="fr-sec" style="{geo}"><div id="fr-f{j}" class="fr-fill"></div></div>')
        js.append(f'tl.fromTo("#fr-f{j}",{{scaleX:0}},{{scaleX:1,duration:{num(s["end"] - s["start"])},ease:"none"}},{num(s["start"])});')
        if total - s['end'] > 1e-6:
            el.append(f'<div id="fr-p{j}" class="clip fr-past" data-start="{num(s["end"])}" data-duration="{num(total - s["end"])}" style="{geo}"></div>')
        for state, a, b in (('future', 0, s['start']), ('now', s['start'], s['end']), ('past', s['end'], total)):
            if b - a > 1e-6:
                el.append(f'<p id="fr-n{j}-{state}" class="clip fr-name {state}" data-start="{num(a)}" data-duration="{num(b - a)}" style="left:{s["nl"]:.1f}px">{E(s["name"])}</p>')
    for j, tx in ticks:
        el.append(f'<div id="fr-t{j}" class="fr-tick" style="left:{tx:.1f}px"></div>')
    el.append('<div id="fr-dot" class="fr-dot"></div>')
    js.append(f'tl.fromTo("#fr-dot",{{x:{x(0) - 6:.1f}}},{{x:{x(total) - 6:.1f},duration:{num(total)},ease:"none"}},0);')
    for i, d, text in clock:
        el.append(f'<p id="fr-c{i}" class="clip fr-clock" data-start="{i}" data-duration="{num(d)}">{text}</p>')
    return composition('frame', css, el, js)


def split_caption(text):
    w = text.split(' ')
    if len(text) <= 60 or len(w) < 4:
        return [text]
    best, bd = 1, 1e9
    for i in range(1, len(w)):
        a = len(' '.join(w[:i]))
        if abs(a - (len(text) - a - 1)) < bd:
            best, bd = i, abs(a - (len(text) - a - 1))
    return [' '.join(w[:best]), ' '.join(w[best:])]


def captions(tl, caps):
    """Every subtitle as (id, film start, film end, lines, switch): lines is one or two halves; with two, the half
    being read is bold, and the weight moves to the second half at `switch` (its share of the letters)."""
    for c in tl['chapters']:
        for n, (a, b, text) in enumerate(caps.get(c['id'], [])):
            s, e, parts = c['start'] + a, c['start'] + b, split_caption(text)
            yield f'cap-{c["id"]}-{n}', s, e, parts, (s + (e - s) * len(parts[0]) / len(text) if len(parts) == 2 else None)


def subs_html(tl, caps):
    css = f'''{FONT_CSS}
#root{{position:absolute;inset:0;pointer-events:none}}
.cap{{position:absolute;left:0;width:{W}px;top:{CAP_TOP}px;height:{CAP_H}px;display:flex;flex-direction:column;align-items:center;justify-content:center}}
.cap-in{{display:flex;flex-direction:column;align-items:center}}
.cap-line{{max-width:1600px;white-space:nowrap;text-align:center;color:var(--ink);font-family:"Newsreader",serif;font-size:{CAP_PX}px;line-height:1.3;font-weight:400}}'''
    el, js = [], []
    for cid, s, e, parts, sw in captions(tl, caps):
        lines = ''.join(f'<div id="{cid}-{k}" class="cap-line">{E(p)}</div>' for k, p in enumerate(parts))
        el.append(f'<div id="{cid}" class="clip cap" data-start="{num(s)}" data-duration="{num(e - s)}"><div id="{cid}-in" class="cap-in">{lines}</div></div>')
        js.append(f'tl.fromTo("#{cid}-in",{{opacity:0,scale:0.96}},{{opacity:1,scale:1,duration:0.14,ease:"power3.out"}},{num(s)});')
        if sw is not None:  # the half being read is bold (caption-weight-shift)
            js.append(f'tl.fromTo("#{cid}-0",{{fontWeight:600}},{{fontWeight:400,duration:0.12}},{num(sw)});')
            js.append(f'tl.fromTo("#{cid}-1",{{fontWeight:400}},{{fontWeight:600,duration:0.12}},{num(sw)});')
        js.append(f'tl.to("#{cid}-in",{{opacity:0,duration:0.12,ease:"power2.in"}},{num(max(s, e - 0.12))});')
    return composition('subs', css, el, js)


# overlay.ass: the same masthead, timeline bar, clock and subtitles as frame.html and subs.html, for libass.
# make-video.sh burns it into the joined chapters, so chapter renders hold only paper and scene and a length change
# re-renders one chapter. Per static font: units per em, hhea ascent and descent (Chrome's line box, rounded to whole
# pixels as Blink does) and OS/2 win ascent and descent (libass sizes a font so win ascent + descent = \fs, and puts
# the baseline win ascent below the top of the line).
ASS_METRICS = {'EV Newsreader': (2000, 1470, 530, 2326, 531), 'EV Franklin': (1000, 966, 246, 1177, 246),
               'EV Mono': (1000, 1020, 300, 1020, 300)}


def ass_color(hex6):
    return f'&H00{hex6[5:7]}{hex6[3:5]}{hex6[1:3]}&'.upper()


def ass_time(t):
    cs = max(0, round(t * 100))
    return f'{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}'


def ass_font(family, weight, px, top, line_h=None, align=7, spacing=0.0):
    r"""Override tags that set a font and place its line like a CSS box at `top` (line-height normal or line_h px).
    Returns (tags, y): y is the \pos y for the given alignment (7/9 top, 5 middle)."""
    upm, ha, hd, wa, wd = ASS_METRICS[family]
    asc, desc = round(px * ha / upm), round(px * hd / upm)
    base = top + asc + ((line_h - asc - desc) / 2 if line_h else 0)
    fs = px * (wa + wd) / upm
    y = base - px * wa / upm + (fs / 2 if align == 5 else 0)
    tags = rf'\an{align}\fn{family} {weight}\fs{fs:.2f}\fsp{spacing * px:.2f}\bord0\shad0'
    return tags, y


def ass_shape(x, y, w, h, r):
    r"""An ASS drawing (\p3: coordinates in quarter pixels) of a w x h rectangle at x, y with corner radius r."""
    r, k = min(r, w / 2, h / 2), 0.5523
    q = lambda *v: ' '.join(str(round(c * 4)) for c in v)
    x1, y1 = x + w, y + h
    return (f'm {q(x + r, y)} l {q(x1 - r, y)} b {q(x1 - r + k * r, y, x1, y + r - k * r, x1, y + r)} '
            f'l {q(x1, y1 - r)} b {q(x1, y1 - r + k * r, x1 - r + k * r, y1, x1 - r, y1)} '
            f'l {q(x + r, y1)} b {q(x + r - k * r, y1, x, y1 - r + k * r, x, y1 - r)} '
            f'l {q(x, y + r)} b {q(x, y + r - k * r, x + r - k * r, y, x + r, y)}')


def ass_escape(text):
    # libass has no escape for braces (they open override tags) and reads \N, \n, \h as breaks and spaces
    return str(text).replace('\\', '\\⁠').replace('{', '(').replace('}', ')').replace('\n', ' ')


def overlay_ass(nar, tl, caps):
    total, ch = tl['total'], tl['chapters']
    x, secs, ticks, clock = bar_layout(tl)
    ev = []
    add = lambda layer, a, b, text: ev.append(f'Dialogue: {layer},{ass_time(a)},{ass_time(b)},D,,0,0,0,,{text}')
    shape = lambda color, d: rf'{{\an7\pos(0,0)\bord0\shad0\1c{color}\p3}}{d}{{\p0}}'
    add(3, 0, total, shape(ass_color(PAL['ink']), ass_shape(X0, 56, X1 - X0, 2, 0)))
    if nar.get('mast'):
        t, y = ass_font('EV Franklin', 600, 22, 70, align=9, spacing=.12)
        add(3, 0, total, rf'{{{t}\pos({X1},{y:.2f})\1c{ass_color(PAL["ink2"])}}}{ass_escape(nar["mast"].upper())}')
    for c in ch:
        t, y = ass_font('EV Franklin', 700, 22, 70, spacing=.18)
        add(3, c['start'], c['start'] + c['dur'], rf'{{{t}\pos({X0},{y:.2f})\1c{ass_color(PAL["main"])}}}{ass_escape((c.get("kick") or c["name"]).upper())}')
    for s in secs:
        if s['w'] > 0:
            add(0, 0, total, shape(ass_color(PAL['rule']), ass_shape(s['l'], 1044, s['w'], 4, 2)))
            l, r = s['l'], s['l'] + s['w']
            add(1, s['start'], s['end'], rf'{{\an7\pos(0,0)\bord0\shad0\1c{ass_color(PAL["accent"])}\clip({l:.1f},1044,{l:.1f},1048)'
                                         rf'\t(0,{round((s["end"] - s["start"]) * 1000)},\clip({l:.1f},1044,{r:.1f},1048))\p3}}{ass_shape(l, 1044, s["w"], 4, 2)}{{\p0}}')
            if total - s['end'] > 1e-6:
                add(2, s['end'], total, shape(ass_color(PAL['main']), ass_shape(s['l'], 1044, s['w'], 4, 2)))
        for (state, color, weight), (a, b) in zip(NAME_STATES, ((0, s['start']), (s['start'], s['end']), (s['end'], total))):
            if b - a > 1e-6:
                t, y = ass_font('EV Franklin', weight, 18, 1010, spacing=.12)
                add(3, a, b, rf'{{{t}\pos({s["nl"]:.1f},{y:.2f})\1c{ass_color(color)}}}{ass_escape(s["name"].upper())}')
    for _, tx in ticks:
        add(4, 0, total, shape(ass_color(PAL['ink3']), ass_shape(tx, 1040, 2, 12, 0)))
    add(5, 0, total, rf'{{\an7\move({x(0) - 6:.2f},1040,{x(total) - 6:.2f},1040,0,{round(total * 1000)})\bord3\shad0'
                     rf'\1c{ass_color(PAL["accent"])}\3c{ass_color(PAL["ground"])}\p3}}{ass_shape(0, 0, 12, 12, 6)}{{\p0}}')
    t, y = ass_font('EV Mono', 400, 18, 1034, line_h=24, align=9)
    for i, d, text in clock:
        add(6, i, i + d, rf'{{{t}\pos({X1},{y:.2f})\1c{ass_color(PAL["ink2"])}}}{text}')
    for cid, s, e, parts, sw in captions(tl, caps):
        top0 = CAP_TOP + (CAP_H - CAP_LH * len(parts)) / 2
        if sw is not None:  # the weight switches at once (libass cannot tween it), outside the fade in and out
            sw = min(max(sw, s + 0.14), max(s + 0.14, e - 0.12))
        cuts = [s] + ([sw] if sw is not None and sw < e - 1e-6 else []) + [e]
        for k, part in enumerate(parts):
            for pi, (a, b) in enumerate(zip(cuts, cuts[1:])):
                weight = (600 if (k == 0) == (pi == 0) else 400) if len(parts) == 2 else 400
                t, y = ass_font('EV Newsreader', weight, CAP_PX, top0 + CAP_LH * k, line_h=CAP_LH, align=5)
                anim = ''
                if a == s:
                    anim += r'\alpha&HFF&\fscx96\fscy96\t(0,140,0.3,\alpha&H00&\fscx100\fscy100)'
                if b == e:
                    t1 = round((max(s, e - 0.12) - a) * 1000)
                    anim += rf'\t({t1},{t1 + 120},2,\alpha&HFF&)'
                add(7, a, b, rf'{{{t}\pos({W / 2:.0f},{y:.2f})\1c{ass_color(PAL["ink"])}{anim}}}{ass_escape(part)}')
    head = ['[Script Info]', '; Written by explainer-video tools/hf_build.py: do not edit.', 'ScriptType: v4.00+',
            f'PlayResX: {W}', f'PlayResY: {H}', 'WrapStyle: 2', 'ScaledBorderAndShadow: yes', 'Kerning: yes', 'YCbCr Matrix: TV.709', '',
            '[V4+ Styles]',
            'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, '
            'StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
            'Style: D,EV Franklin 600,22,&H00000000,&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1', '',
            '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    return '\n'.join(head + ev) + '\n'


def composition(cid, css, el, js):
    return ('<template>\n  <style>' + css + '\n  </style>\n'
            f'  <div id="root" data-composition-id="{cid}" data-width="{W}" data-height="{H}">\n    '
            + '\n    '.join(el) + '\n  </div>\n  <script>\n    (function () {\n      var tl = gsap.timeline({ paused: true });\n      '
            + '\n      '.join(js) + f'\n      window.__timelines["{cid}"] = tl;\n    }})();\n  </script>\n</template>\n')


def index_html(tl, words, overlay=True, carry=None, fps='30'):
    """The root page. overlay=False leaves out the frame and subtitle hosts, for the chapter pages make-video.sh
    renders (the overlay is burned in afterwards from overlay.ass)."""
    total = tl['total']
    durs = {c['id']: c['dur'] for c in tl['chapters']}
    if carry:
        durs[carry['id']] = carry['dur']
    ev = {'words': words, 'dur': durs}
    if carry or overlay:
        rate = float(fps)
        ev['last'] = {i: max(0, round(d * rate) - 1) / rate for i, d in durs.items()}
    hosts = [f'<div id="{c["id"]}" class="host" data-composition-id="{c["id"]}" data-composition-src="compositions/{c["id"]}.html" '
             f'data-start="{num(c["start"])}" data-duration="{num(c["dur"])}" data-track-index="1" data-track-kind="graphics" '
             f'data-width="{W}" data-height="{H}" style="z-index:2"></div>' for c in tl['chapters']]
    shared = lambda cid, kind, z, ti: (f'<div id="{cid}" class="host" data-composition-id="{cid}" data-composition-src="compositions/{cid}.html" '
                                       f'data-start="0" data-duration="{num(total)}" data-track-index="{ti}" data-track-kind="{kind}" '
                                       f'data-width="{W}" data-height="{H}" style="z-index:{z}"></div>')
    return f'''<!doctype html>
<!-- Written by explainer-video tools/hf_build.py from narration.json and timing/: do not edit; edit the scenes in compositions/. -->
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="assets/js/gsap.min.js"></script>
    <script src="assets/js/MotionPathPlugin.min.js"></script>
    <style>{FONT_CSS}{SHARED_CSS}</style>
    <script>
window.__timelines = window.__timelines || {{}};
window.EV = {json.dumps(ev, separators=(',', ':'))};{HELPERS}{SPEC_MOTION}    </script>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{num(total)}" data-width="{W}" data-height="{H}">
      <div id="paper"></div>
      {chr(10).join('      ' + h for h in hosts).lstrip()}
      {(shared('frame', 'graphics', 9, 2) + chr(10) + '      ' + shared('subs', 'captions', 10, 3)) if overlay else '<!-- no overlay: make-video.sh burns in overlay.ass -->'}
      <audio id="narration" src="assets/narration.wav" data-start="0" data-duration="{num(total)}" data-track-index="10" data-volume="1"></audio>
    </div>
    <script>
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
'''


def write_if_changed(path, data, binary=False):
    old = open(path, 'rb' if binary else 'r').read() if os.path.exists(path) else None
    if old != data:
        open(path, 'wb' if binary else 'w').write(data)


def chapter_keys(proj, fps='30', quality='looks'):
    """{scene id: 16-hex key}: everything one chapter's render depends on, and nothing about the other chapters: its
    scene file and the assets it names, the timing for its picture and carry-over, the render page, fonts,
    components, grain, FPS and QUALITY. The overlay (timeline bar, clock, masthead, subtitles) is not in a chapter's
    render, so a subtitle edit or a length change elsewhere leaves the key as it is."""
    nar, tl, caps, words = load(proj)
    hf = f'{proj}/hf'
    common = hashlib.sha256(json.dumps([fps, quality]).encode())
    for d in ('assets/fonts', 'assets/js', 'compositions/components'):
        for f in sorted(os.listdir(f'{hf}/{d}')) if os.path.isdir(f'{hf}/{d}') else []:
            if os.path.isfile(f'{hf}/{d}/{f}'):
                common.update(f.encode() + b'\0' + open(f'{hf}/{d}/{f}', 'rb').read())
    grain = f'{hf}/assets/grain.png'
    common.update(b'grain\0' + (open(grain, 'rb').read() if os.path.exists(grain) else b''))
    out = {}
    for i, c in enumerate(tl['chapters']):
        h = common.copy()
        f = f'{hf}/compositions/{c["id"]}.html'
        doc = open(f, 'rb').read() if os.path.exists(f) else b''
        h.update(doc)
        for a in sorted(set(re.findall(rb'assets/[\w./-]+', doc))):  # figures and images the scene shows
            p = f'{hf}/{a.decode()}'
            h.update(a + b'\0' + (open(p, 'rb').read() if os.path.isfile(p) else b''))
        prev = tl['chapters'][i - 1] if i else None
        h.update(chapter_page(c, words, doc, prev, fps).encode())
        out[c['id']] = h.hexdigest()[:16]
    return out


def chapter_page(c, words, doc, prev, fps):
    """Render only this scene. A generated carry-over needs the prior timing, not another scene host."""
    carry = prev if prev and f'data-ev-carry="{prev["id"]}"'.encode() in doc else None
    timing = {c['id']: words.get(c['id'])}
    if carry:
        timing[carry['id']] = words.get(carry['id'])
    return index_html({'total': c['dur'], 'chapters': [{**c, 'start': 0}]}, timing, overlay=False, carry=carry, fps=fps)


def overlay_keys(proj, encode='', fps='30', quality='looks'):
    """{scene id: 16-hex key} for a chapter's overlaid segment (make-video.sh burns overlay.ass into each rendered
    chapter): the chapter's render key, its place in the film, the overlay.ass header and every event shown during
    it, the overlay fonts and the encoder arguments. A subtitle edit changes only its chapter's key; a length change
    moves the timeline bar, which every chapter shows, so it changes all of them (a cheap burn, not a render)."""
    nar, tl, caps, words = load(proj)
    render = chapter_keys(proj, fps, quality)
    ass = overlay_ass(nar, tl, caps)
    head, _, body = ass.partition('\n[Events]\n')
    common = hashlib.sha256((head + '\0' + encode + '\0' + json.dumps([fps, quality])).encode())
    fdir = f'{TPL}/fonts/static'
    for n in sorted(os.listdir(fdir)):
        common.update(n.encode() + b'\0' + open(f'{fdir}/{n}', 'rb').read())
    sec = lambda t: (lambda h, m, x: int(h) * 3600 + int(m) * 60 + float(x))(*t.split(':'))
    events = []
    for line in body.splitlines():
        if line.startswith('Dialogue:'):
            f = line.split(',', 3)
            events.append((sec(f[1]), sec(f[2]), line))
    out = {}
    for c in tl['chapters']:
        a, b = c['start'], c['start'] + c['dur']
        h = common.copy()
        h.update(json.dumps([render[c['id']], num(a), num(b)]).encode())
        for s0, e0, line in events:
            if s0 < b and e0 > a:
                h.update(line.encode() + b'\n')
        out[c['id']] = h.hexdigest()[:16]
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    proj = os.path.abspath(sys.argv[1])
    fps, quality = os.environ.get('FPS', '30'), os.environ.get('QUALITY', 'looks')
    if '--keys' in sys.argv:
        for k, v in chapter_keys(proj, fps, quality).items():
            print(k, v)
        return
    if '--overlay-keys' in sys.argv:
        i = sys.argv.index('--overlay-keys')
        for k, v in overlay_keys(proj, sys.argv[i + 1] if i + 1 < len(sys.argv) else '', fps, quality).items():
            print(k, v)
        return
    nar, tl, caps, words = load(proj)
    hf = f'{proj}/hf'
    for d in ('compositions/components', 'assets/fonts', 'assets/js', 'overlay-fonts'):
        os.makedirs(f'{hf}/{d}', exist_ok=True)
    animation = runtime.js_dir(runtime.hyperframes_package())
    for n in runtime.JS_FILES:
        write_if_changed(f'{hf}/assets/js/{n}', (animation / n).read_bytes(), True)
    for _, n, _ in FONTS:
        write_if_changed(f'{hf}/assets/fonts/{n}', open(f'{TPL}/fonts/{n}', 'rb').read(), True)
    for fam in STATIC_FONTS:  # libass reads these (overlay.ass); outside assets/, so no chapter key depends on them
        n = fam.replace(' ', '-') + '.ttf'
        write_if_changed(f'{hf}/overlay-fonts/{n}', open(f'{TPL}/fonts/static/{n}', 'rb').read(), True)
    write_if_changed(f'{hf}/assets/grain.png', open(f'{TPL}/grain.png', 'rb').read(), True)
    for n in sorted(os.listdir(f'{TPL}/components')):
        if not os.path.exists(f'{hf}/compositions/components/{n}'):  # a project may have edited its copy
            shutil.copy(f'{TPL}/components/{n}', f'{hf}/compositions/components/{n}')
    if os.path.exists(f'{proj}/narration-full.wav'):
        write_if_changed(f'{hf}/assets/narration.wav', open(f'{proj}/narration-full.wav', 'rb').read(), True)
    write_if_changed(f'{hf}/hyperframes.json', json.dumps({'paths': {'blocks': 'compositions', 'components': 'compositions/components',
                                                                   'assets': 'assets'}}, indent=2) + '\n')
    if not os.path.exists(f'{hf}/meta.json'):
        json.dump({'id': os.path.basename(proj), 'name': os.path.basename(proj)}, open(f'{hf}/meta.json', 'w'), indent=2)
    write_if_changed(f'{hf}/index.html', index_html(tl, words, fps=fps))
    write_if_changed(f'{hf}/compositions/frame.html', frame_html(nar, tl))
    write_if_changed(f'{hf}/compositions/subs.html', subs_html(tl, caps))
    # Each chapter renders from its own page, a project of its own (one root page per project, or check fails) that
    # links to hf/. A one-chapter page also keeps hyperframes' static-frame pass to that chapter: on a whole-film page
    # without the moving timeline dot it scanned the whole film on every chapter render (4 min a chapter, 51 min film).
    pages = f'{proj}/hf-cache/page'
    ids = {c['id'] for c in tl['chapters']}
    for d in os.listdir(pages) if os.path.isdir(pages) else []:
        if d not in ids:
            shutil.rmtree(f'{pages}/{d}', ignore_errors=True) if os.path.isdir(f'{pages}/{d}') else os.remove(f'{pages}/{d}')
    for i, c in enumerate(tl['chapters']):
        page = f'{pages}/{c["id"]}'
        os.makedirs(page, exist_ok=True)
        scene = f'{hf}/compositions/{c["id"]}.html'
        doc = open(scene, 'rb').read() if os.path.exists(scene) else b''
        prev = tl['chapters'][i - 1] if i else None
        write_if_changed(f'{page}/index.html', chapter_page(c, words, doc, prev, fps))
        for n in ('compositions', 'assets', 'hyperframes.json', 'meta.json'):
            link = f'{page}/{n}'
            if not (os.path.islink(link) and os.readlink(link) == f'../../../hf/{n}'):
                if os.path.lexists(link):
                    os.remove(link)
                os.symlink(f'../../../hf/{n}', link)
    write_if_changed(f'{hf}/overlay.ass', overlay_ass(nar, tl, caps))
    tpl, made = open(f'{TPL}/scene.template.html').read(), []
    names = {s['id']: s.get('name', s['id']) for s in nar['scenes']}
    for j, c in enumerate(tl['chapters']):
        f = f'{hf}/compositions/{c["id"]}.html'
        if not os.path.exists(f):
            open(f, 'w').write(tpl.replace('{ID}', c['id']).replace('{HEADLINE}', E(names[c['id']]))
                               .replace('{HEAD_AT}', '0' if j == 0 else '0.1'))
            made.append(c['id'])
    print(f'{hf}: {len(tl["chapters"])} scenes, {tl["total"]} s' + (f'; new scene skeletons: {" ".join(made)}' if made else ''))
    if progress:
        progress.finish(proj, 'hf_build')


if __name__ == '__main__':
    main()
