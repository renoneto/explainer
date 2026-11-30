"""Scene templates for spec_build.py: each template turns one beat of a chapter spec into markup with known geometry.
A builder gets the beat, a box in frame pixels (x, y, w, h) inside the content zone, and a Ctx, and returns a Built:
the markup, the parts a spec may name (reveal, emphasis, camera), and the box it really covers.
Builders only lay out; spec_build.py writes every tween. Positions are absolute frame pixels (1920 x 1080), so a ring,
badge or camera push can be placed on any part without measuring the page.
SLOTS (below each builder) is what check_spec.py validates: slot type, required, length limit, allowed variants."""
import difflib, html, json, keyword, math, os, re, unicodedata
from functools import lru_cache
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(HERE, '..', 'templates', 'icons', 'lucide')
X0, X1, Y0, Y1 = 140, 1780, 240, 845          # the content zone (look.md)
ZONE = (X0, Y0, X1 - X0, Y1 - Y0)
TONES = ('accent', 'main', 'wrong', 'right', 'ink')
# the palette, as hex for GSAP colour tweens (same values as hf_build.PAL; tests/test_spec_build.py keeps them equal)
PAL = {'ground': '#f7f3ea', 'ink': '#23221f', 'ink2': '#4c4a44', 'rule': '#ddd6c7', 'card': '#fffdf8',
       'accent': '#b47f1f', 'main': '#2f7d78', 'wrong': '#b8543f', 'right': '#4f8a5b'}
# average glyph width as a share of the font size, kept on the wide side so estimates overflow less often than text
CW_SANS, CW_SERIF, CW_NUM = 0.6, 0.5, 0.56
MIN_PX = 28

E = lambda s: html.escape(str(s), quote=True)


def num(x):
    """A number for JS or CSS: at most 3 decimals, no trailing zeros, never '-0'."""
    s = f'{x:.3f}'.rstrip('0').rstrip('.')
    return '0' if s in ('', '-0') else s


def ab(x, y, w=None, h=None):
    s = f'position:absolute;left:{round(x)}px;top:{round(y)}px;'
    if w is not None:
        s += f'width:{round(w)}px;'
    if h is not None:
        s += f'height:{round(h)}px;'
    return s


def tone_var(t):
    return f'var(--{t or "ink"})'


def mix(a, b, share):
    """Hex colour `share` of a over b (for GSAP, which cannot tween CSS variables)."""
    ca, cb = (tuple(int(PAL[k][i:i + 2], 16) for i in (1, 3, 5)) for k in (a, b))
    return '#' + ''.join(f'{round(x * share + y * (1 - share)):02x}' for x, y in zip(ca, cb))


def wrap(text, width, glyph):
    """Lines a greedy word wrap needs for `text` in `width` px at `glyph` px per character."""
    cap = max(1, int(width / max(glyph, 1)))
    lines, cur = 1, 0
    for w in str(text).split():
        n = len(w)
        if cur and cur + 1 + n > cap:
            lines, cur = lines + 1, 0
        cur = n if not cur else cur + 1 + n
        while cur > cap:  # a word longer than the line spills onto more lines
            lines, cur = lines + 1, cur - cap
    return lines


def fit(text, width, hi, lo=MIN_PX, cw=CW_SANS, lines=1):
    """The largest font size from hi down to lo (never under 28) at which text fits `lines` lines of `width`."""
    lo = max(lo, MIN_PX)
    for px in range(int(hi), int(lo) - 1, -2):
        if wrap(text, width, px * cw) <= lines:
            return px
    return lo


def text_w(text, px, cw=CW_SANS):
    return len(str(text)) * px * cw


@lru_cache(maxsize=1)
def icon_catalogue():
    icons = {}
    for part in sorted(Path(ICON_DIR).glob('icons-*.json')):
        icons.update(json.loads(part.read_text()))
    return icons


def icon_names():
    return set(icon_catalogue())


def icon_svg(name, color, size, sw=1.7, extra='', pid=None):
    """A Lucide icon as an inline svg in `color` (CSS colour), `size` px square."""
    doc = icon_catalogue()[name]
    inner = re.sub(r'\s+', ' ', doc.split('>', 2)[2].rsplit('</svg>', 1)[0]).strip() if doc.lstrip().startswith('<!--') \
        else re.sub(r'\s+', ' ', doc.split('>', 1)[1].rsplit('</svg>', 1)[0]).strip()
    ident = f' id="{pid}"' if pid else ''
    return (f'<svg{ident} viewBox="0 0 24 24" width="{round(size)}" height="{round(size)}" fill="none" stroke="{color}" '
            f'stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round" style="{extra}">{inner}</svg>')


class Part:
    """Something a spec can name. box: frame px (x, y, w, h). kind: card | item | text | value | line.
    anim: how it is revealed (fade, pop, grow, seg, draw, sweep, strike, needle, color, tip, grid).
    auto: 'with' shows with its main element; 'stagger' is hidden and lands just after it unless the spec times it."""

    def __init__(self, pid, box, group=None, kind='item', anim='fade', sfx=None, auto='with', **kw):
        self.id, self.box, self.group, self.kind, self.anim, self.sfx, self.auto = pid, box, group, kind, anim, sfx, auto
        self.badge_at = kw.pop('badge_at', None)  # (x, y) of a badge's left edge, vertical centre
        self.value_id = kw.pop('value_id', None)  # the grid span holding swappable text
        self.extra = kw

    def center(self):
        x, y, w, h = self.box
        return x + w / 2, y + h / 2


class Built:
    def __init__(self, markup, parts, bbox, sfx='pop', aliases=None, card=True):
        self.html, self.parts, self.bbox, self.sfx, self.aliases, self.card = markup, parts, bbox, sfx, aliases or {}, card


class Ctx:
    """What a builder needs besides the beat: the id prefix, which parts start hidden, and the swap texts per part."""

    def __init__(self, scene, pid, hide=(), swaps=None, root='.', matches=None, fixes=()):
        self.scene, self.pid, self.hide, self.swaps, self.root = scene, pid, set(hide), swaps or {}, root
        self.matches = matches or {}
        self.fixes = set(fixes)

    def id(self, part):
        return f'{self.pid}-{part.replace(".", "-")}'

    def h(self, part):
        return 'opacity:0;' if part in self.hide else ''


FIX_ICONS = {'x': 'check', 'circle-x': 'circle-check', 'file': 'file-check', 'file-text': 'file-check'}


def state_icon(c, part, icon, tone, size, sw=1.7, extra=''):
    """Keep the two states in the same square so a scaled crossfade cannot shift related text."""
    if part not in c.fixes:
        return icon_svg(icon, tone_var(tone), size, sw, extra)
    pid = c.id(part)
    style = 'grid-area:1/1;'
    return (f'<span style="display:inline-grid;flex:none;width:{size}px;height:{size}px;">'
            f'{icon_svg(icon, tone_var(tone), size, sw, style, pid + "-old-icon")}'
            f'{icon_svg(FIX_ICONS.get(icon, icon), tone_var("right"), size, sw, style + "opacity:0;", pid + "-new-icon")}'
            '</span>')


def state_label(c, part, text, fixed, style):
    if part not in c.fixes:
        return f'<span style="{style}">{text}</span>'
    pid = c.id(part)
    return (f'<span style="{style}display:inline-grid;"><span id="{pid}-old-state" style="grid-area:1/1;">{text}</span>'
            f'<span id="{pid}-new-state" style="grid-area:1/1;color:{mix("ink", "right", .65)};opacity:0;">{fixed}</span></span>')


def value_html(c, part, text, align='start', *, count=False, next_values=()):
    """Swappable text: every later text sits in the same grid cell, hidden until its swap."""
    vid = c.id(part) + '-v'
    if part in c.matches:
        return match_html(c, part, text), None
    texts = [text, *next_values, *c.swaps.get(part, [])]
    reserve = (f'<span data-ev-counter-pad aria-hidden="true" '
               f'style="grid-area:1/1;visibility:hidden;white-space:nowrap;">{E(longest(texts))}</span>' if count else '')
    live = 'width:100%;contain:inline-size;text-align:right;' if count else ''
    spans = ''.join(f'<span id="{vid}{i}" style="grid-area:1/1;white-space:nowrap;{live}{"opacity:0;" if i else ""}">{E(t)}</span>'
                    for i, t in enumerate(texts))
    align = 'end' if count else align
    return f'<span id="{vid}" style="display:inline-grid;justify-items:{align};{TABULAR if count else ""}">{reserve}{spans}</span>', vid


def longest(texts):
    return max((str(t) for t in texts if t is not None), key=len, default='')


def match_runs(old, new):
    """Static grid tracks for equal and changed runs. Both beats get the same widths."""
    return [(tag == 'equal', old[i:j], new[k:l])
            for tag, i, j, k, l in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()]


def match_html(c, part, text):
    runs = c.matches[part]
    # The old and new alternatives occupy the same grid cell, even when one is invisible.
    out = []
    for col, (equal, old, new) in enumerate(runs, 1):
        css = f'font-style:normal;grid-area:1/{col};white-space:pre;'
        if equal:
            out.append(f'<i style="{css}">{E(old)}</i>')
        else:
            pid = c.id(part)
            if old:
                out.append(f'<i id="{pid}-match-old-{col}" style="{css}">{E(old)}</i>')
            if new:
                out.append(f'<i id="{pid}-match-new-{col}" style="{css}opacity:0;">{E(new)}</i>')
    # The probe and assistive text see the exact unsplit value for this beat.
    return (f'<span data-ev-match-text="{E(text)}" role="img" aria-label="{E(text)}" style="display:inline-grid;'
            f'vertical-align:top;justify-items:start;"><b aria-hidden="true" style="display:contents;font-weight:inherit;">'
            f'{"".join(out)}</b></span>')


CARD = 'box-sizing:border-box;background:var(--card);border-radius:22px;'
LIFT = 'box-shadow:var(--lift);'
SERIF = "font-family:'Newsreader',serif;"
TABULAR = 'font-variant-numeric:tabular-nums;font-kerning:none;'
LAYER = 'position:absolute;left:0;top:0;width:1920px;height:1080px;'  # a part that groups pieces placed in frame px


def border(tone, px=4):
    return f'border:{px}px solid {tone_var(tone)};' if tone else 'border:2px solid var(--rule);'


def parse_number(text):
    """('$', 1967.0, '', 0) for '$1,967': prefix, value, suffix, decimals; None when the text holds no single number."""
    m = re.fullmatch(r'([^\d]*?)(\d[\d,]*(?:\.\d+)?)([^\d]*)', str(text).strip())
    if not m:
        return None
    digits = m.group(2).replace(',', '')
    return m.group(1), float(digits), m.group(3), len(digits.split('.')[1]) if '.' in digits else 0


def count_format(text):
    """(value, format) for a single quantity or an m/s duration, not a date or a multi-number label."""
    clock = re.fullmatch(r'(\d+)([mM]\s*)(\d{1,2})([sS])', str(text).strip())
    if clock and int(clock[3]) < 60:
        return 60 * int(clock[1]) + int(clock[3]), ['', clock[4], 0, False, len(clock[3]), clock[2], '']
    m = re.fullmatch(r'(\s*[$£€]?)([+−-]?)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,8}))?([^\d]*)', str(text))
    if not m or re.search(r'[:/]', m[5]):
        return None
    whole = m[3].replace(',', '')
    val = float(whole + ('.' + m[4] if m[4] else ''))
    sign = m[2]
    return (-val if sign in ('-', '−') else val,
            [m[1], m[5], len(m[4] or ''), ',' in m[3], len(whole) if whole.startswith('0') else 1, '', sign])


def counter_unit(fmt):
    prefix, suffix, *_, clock, _sign = fmt
    unit = suffix.strip().lower()
    if clock or unit in ('s', 'sec', 'secs', 'second', 'seconds'):
        return 'time', 1
    if unit in ('m', 'min', 'mins', 'minute', 'minutes'):
        return 'time', 60
    return (prefix.strip(), unit), 1


def count_start(text, fmt):
    parsed = count_format(text)
    if parsed:
        val, other = parsed
        unit, factor = counter_unit(fmt)
        other_unit, other_factor = counter_unit(other)
        if unit == other_unit or other_unit == ('', ''):
            return val * other_factor / factor if unit == other_unit else val
    return None


def stroke_path(pid, d, color, width, extra=''):
    return (f'<path id="{pid}" d="{d}" pathLength="100" stroke="{color}" stroke-width="{width}" fill="none" '
            f'stroke-dasharray="100 101" stroke-dashoffset="100" {extra}/>')


# ---------------------------------------------------------------------------------------------------------------- number
def b_number(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    tone, icon = s.get('tone', 'main'), s.get('icon')
    delta = s.get('delta') if b.get('variant') == 'delta' else None
    roll = s.get('count_up', True) and 'value' not in c.matches and count_format(s['value'])
    over, cap = s.get('over'), s.get('caption')
    W = min(bw - 40, 1100)
    pad, iw = 64, (170 if icon else 0)
    tw = W - 2 * pad - (iw + 56 if icon else 0)
    value = longest([s.get('value', '')] + c.swaps.get('value', []))
    if 'value' in c.matches:
        runs = c.matches['value']
        value = '0' * sum(max(len(old), len(new)) for _, old, new in runs)
        if text_w(value, 96, CW_SANS) > tw:
            raise ValueError('match value does not fit at 96 px')
    vpx = fit(value, tw, 170, 96, CW_SANS if 'value' in c.matches else CW_NUM)
    opx = fit(over, tw, 38, 30) if over else 0
    cpx = fit(cap, tw, 50, 32, CW_SANS, 2) if cap else 0
    clines = wrap(cap, tw, cpx * CW_SANS) if cap else 0
    dpx = fit(delta, tw - 64, 42, 30) if delta else 0
    rows = [r for r in (('over', opx * 1.3), ('value', vpx * 1.04), ('caption', clines * cpx * 1.22),
                        ('delta', dpx + 40 if delta else 0)) if r[1]]
    content = sum(h for _, h in rows) + 20 * (len(rows) - 1)
    H = max(350, content + 2 * 56)
    x, y = bx + (bw - W) / 2, by + (bh - H) / 2
    tx = x + pad + (iw + 56 if icon else 0)
    align = 'left' if icon else 'center'
    parts, out = {}, []
    out.append(f'<div id="{c.id("card")}" style="{ab(x, y, W, H)}{CARD}{LIFT}{border(tone, 4)}"></div>')
    parts['card'] = Part(c.id('card'), (x, y, W, H), kind='card', fix='card' if tone == 'wrong' else None, icon=icon)
    if icon:
        iy = y + (H - iw) / 2
        out.append(f'<div id="{c.id("icon")}" style="{ab(x + pad, iy, iw, iw)}{c.h("icon")}">{state_icon(c, "card", icon, tone, iw, 1.5)}</div>')
        parts['icon'] = Part(c.id('icon'), (x + pad, iy, iw, iw), anim='pop')
    cy = y + (H - content) / 2
    for name, hgt in rows:
        style = f'{ab(tx, cy, tw, hgt)}text-align:{align};white-space:nowrap;{c.h(name)}'
        text = s.get(name) if name != 'delta' else delta
        if name == 'value':
            inner, vid = value_html(c, 'value', s['value'], 'start' if icon else 'center', count=bool(roll))
            out.append(f'<div id="{c.id(name)}" style="{style}{SERIF}font-size:{vpx}px;font-weight:700;line-height:1;'
                       f'color:{tone_var(tone)};{"font-variant-numeric:tabular-nums;" if "value" in c.matches else ""}">{inner}</div>')
            vw = text_w(value, vpx, CW_NUM)
            vx = tx if icon else tx + (tw - vw) / 2
            parts[name] = Part(c.id(name), (vx, cy, vw, hgt), kind='value', value_id=vid, badge_at=(vx + vw + 24, cy + hgt / 2),
                               tone=tone, count=s['value'] if roll else None, count_start=s.get('start') or
                               (delta[4:] if delta and delta.lower().startswith('was ') else None))
        elif name == 'delta':
            pw = text_w(delta, dpx) + 64
            px_ = tx if icon else tx + (tw - pw) / 2
            out.append(f'<div id="{c.id(name)}" style="{style}"><span style="display:inline-block;height:{dpx + 40}px;'
                       f'line-height:{dpx + 40}px;padding:0 32px;border-radius:{(dpx + 40) // 2}px;background:{tone_var(tone)};'
                       f'color:var(--card);font-size:{dpx}px;font-weight:700;">{E(delta)}</span></div>')
            parts[name] = Part(c.id(name), (px_, cy, pw, hgt), anim='pop', sfx='pop')
        else:
            size, weight, color = (opx, 600, 'var(--ink2)') if name == 'over' else (cpx, 600, 'var(--ink)')
            ws = 'normal' if name == 'caption' else 'nowrap'
            out.append(f'<div id="{c.id(name)}" style="{style}white-space:{ws};font-size:{size}px;font-weight:{weight};'
                       f'line-height:1.22;color:{color};">{E(text)}</div>')
            lw = min(tw, text_w(text, size))
            parts[name] = Part(c.id(name), (tx if icon else tx + (tw - lw) / 2, cy, lw, hgt), kind='text')
        cy += hgt + 20
    return Built(''.join(out), parts, (x, y, W, H), sfx='pop')


# ------------------------------------------------------------------------------------------------------------------ bars
def fmt_value(v, unit=''):
    t = f'{v:,.0f}' if float(v).is_integer() else f'{v:,}'
    return f'{unit}{t}' if unit in ('$', '£', '€') else f'{t}{unit}'


def b_bars(c, b, box):
    s = b.get('slots', {})
    return (b_stacked if s.get('mode') == 'stacked' else b_grouped)(c, b, box)


def _title(c, s, x, y, w, out, parts):
    if not s.get('title'):
        return 0
    px = fit(s['title'], w, 40, 30)
    out.append(f'<div id="{c.id("title")}" style="{ab(x, y, w, px * 1.3)}font-size:{px}px;font-weight:600;color:var(--ink2);'
               f'white-space:nowrap;{c.h("title")}">{E(s["title"])}</div>')
    parts['title'] = Part(c.id('title'), (x, y, min(w, text_w(s['title'], px)), px * 1.3), kind='text')
    return px * 1.3 + 24


def b_grouped(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    items, unit = s.get('items', []), s.get('unit', '')
    n = max(1, len(items))
    out, parts = [], {}
    top = by + 16 + _title(c, s, bx + 20, by + 10, bw - 40, out, parts)
    area = by + bh - 10 - top
    row_h = min(150, area / n)
    thick = min(84, row_h * 0.6)
    labels = [it.get('label', '') for it in items]
    lpx = fit(longest(labels), 520, 42, 30)
    label_w = min(560, text_w(longest(labels), lpx) + 20)
    vpx = 56 if row_h >= 110 else 44
    shows = [[it.get('display') or fmt_value(it.get('value', 0), unit)] + c.swaps.get(str(i), []) for i, it in enumerate(items)]
    value_w = max(text_w(longest(t), vpx, CW_NUM) for t in shows) + 30 if shows else 0
    tx0 = bx + 20 + label_w + 28
    tw = bx + bw - 20 - value_w - 20 - tx0
    vals = [float(it.get('value', 0)) for it in items] + [v for v in c.swaps.get('_values', []) if v is not None]
    mx = float(s.get('max') or (max(vals) * 1.05 if vals and max(vals) > 0 else 1))
    top += (area - row_h * n) / 2
    for i, it in enumerate(items):
        ry, tone = top + i * row_h, it.get('tone', 'main')
        cy = ry + row_h / 2
        fw = max(8, min(1, float(it.get('value', 0)) / mx) * tw)
        name = str(i)
        inner, vid = value_html(c, name, shows[i][0])
        out.append(f'<div id="{c.id(name)}" style="{LAYER}{c.h(name)}">'
                   f'<div style="{ab(bx + 20, cy - lpx * 0.62, label_w, lpx * 1.25)}text-align:right;white-space:nowrap;'
                   f'font-size:{lpx}px;font-weight:600;line-height:1.25;color:var(--ink);">{E(it.get("label", ""))}</div>'
                   f'<div id="{c.id(name)}-fill" style="{ab(tx0, cy - thick / 2, fw, thick)}background:{tone_var(tone)};'
                   f'border-radius:0 10px 10px 0;transform-origin:0% 50%;"></div>'
                   f'<div id="{c.id(name)}-val" style="{ab(tx0 + fw + 20, cy - vpx * 0.6, value_w, vpx * 1.2)}{SERIF}'
                   f'font-size:{vpx}px;font-weight:700;line-height:1.2;color:var(--ink);white-space:nowrap;">{inner}</div></div>')
        parts[name] = Part(c.id(name), (bx, ry, bw, row_h), group='bars', anim='grow', sfx='tick', auto='stagger',
                           value_id=vid, badge_at=(tx0 + fw + 20 + text_w(shows[i][0], vpx, CW_NUM) + 24, cy),
                           fill=f'{c.id(name)}-fill', val=f'{c.id(name)}-val', fw=fw, tw=tw, mx=mx,
                           value=float(it.get('value', 0)), vpx=vpx, cy=cy, x_val=tx0 + fw + 20)
    return Built(''.join(out), parts, (bx, by, bw, bh), sfx='pop', aliases={'bar': '', 'item': ''}, card=False)


def b_stacked(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    items, unit = s.get('items', []), s.get('unit', '')
    out, parts = [], {}
    t_h = _title(c, s, bx + 20, by + 10, bw - 40, out, parts)
    bar_h = 140
    x0, tw = bx + 30, bw - 60
    y = by + t_h + (bh - t_h - bar_h - 150) / 2 + 20
    total = float(s.get('max') or sum(float(it.get('value', 0)) for it in items) or 1)
    x, below = x0, 0
    prev_end = -1e9
    for i, it in enumerate(items):
        tone, name = it.get('tone', 'main'), str(i)
        w = max(6, float(it.get('value', 0)) / total * tw)
        show = it.get('display') or fmt_value(it.get('value', 0), unit)
        inner, vid = value_html(c, name, show, 'center')
        lab = it.get('label', '')
        lpx = fit(lab, max(w, 360), 38, 30)
        lw = text_w(lab, lpx)
        lx = min(max(x + w / 2 - lw / 2, X0), X1 - lw)
        row = 1 if lx < prev_end + 16 else 0  # a label that would touch the one before drops a row
        prev_end = lx + lw if row == 0 else prev_end
        vpx = 48
        inside = w > text_w(show, vpx, CW_NUM) + 36
        vy = y + (bar_h - vpx * 1.2) / 2 if inside else y - vpx * 1.3 - 10
        out.append(f'<div id="{c.id(name)}" style="{LAYER}{c.h(name)}">'
                   f'<div id="{c.id(name)}-fill" style="{ab(x, y, w, bar_h)}background:{tone_var(tone)};transform-origin:0% 50%;'
                   f'{"border-radius:14px 0 0 14px;" if i == 0 else ""}{"border-radius:0 14px 14px 0;" if i == len(items) - 1 else ""}'
                   f'box-shadow:inset -3px 0 0 var(--card);"></div>'
                   f'<div id="{c.id(name)}-val" style="{ab(x, vy, w, vpx * 1.2)}{SERIF}font-size:{vpx}px;font-weight:700;'
                   f'line-height:1.2;text-align:center;white-space:nowrap;color:{"var(--card)" if inside else "var(--ink)"};">{inner}</div>'
                   f'<div style="{ab(lx, y + bar_h + 22 + row * 58, lw + 4, lpx * 1.3)}font-size:{lpx}px;font-weight:600;'
                   f'white-space:nowrap;color:var(--ink);">{E(lab)}</div></div>')
        parts[name] = Part(c.id(name), (x, y, w, bar_h), group='bars', anim='seg', sfx='tick', auto='stagger', value_id=vid,
                           badge_at=(x + w / 2, y - 40), fill=f'{c.id(name)}-fill')
        x += w
    return Built(''.join(out), parts, (bx, by, bw, bh), sfx='pop', aliases={'bar': '', 'item': '', 'seg': ''}, card=False)


# ----------------------------------------------------------------------------------------------------------------- cards
def _card_inner(c, it, w, h, pad, big=False, part=None):
    """Icon, title and text of one card, laid out in a w x h box; returns (markup, title y offset)."""
    icon, title, text, tone = it.get('icon'), it.get('title', ''), it.get('text'), it.get('tone', 'main')
    out = []
    if big:  # a concept card: icon left, words right
        iw = 172 if icon else 0
        tw = w - 2 * pad - (iw + 48 if icon else 0)
        tpx = fit(title, tw, 82, 40, CW_SERIF, 2)
        tl = wrap(title, tw, tpx * CW_SERIF)
        xpx = fit(text, tw, 48, 30, CW_SANS, 3) if text else 0
        xl = wrap(text, tw, xpx * CW_SANS) if text else 0
        content = tl * tpx * 1.12 + (16 + xl * xpx * 1.3 if text else 0)
        ty = (h - content) / 2
        tx = pad + (iw + 48 if icon else 0)
        if icon:
            out.append(f'<div style="{ab(pad, (h - iw) / 2, iw, iw)}">{state_icon(c, part, icon, tone, iw, 1.5)}</div>')
        out.append(f'<div style="{ab(tx, ty, tw)}{SERIF}font-size:{tpx}px;font-weight:600;line-height:1.12;color:var(--ink);">{E(title)}</div>')
        if text:
            out.append(f'<div style="{ab(tx, ty + tl * tpx * 1.12 + 16, tw)}font-size:{xpx}px;font-weight:500;line-height:1.3;'
                       f'color:var(--ink2);">{E(text)}</div>')
        return ''.join(out), ty
    iw = 92 if icon else 0
    tw = w - 2 * pad
    for tpx in range(48, MIN_PX - 1, -2):
        tl = wrap(title, tw, tpx * CW_SANS)
        xpx = max(MIN_PX, min(36, tpx - 8)) if text else 0
        xl = wrap(text, tw, xpx * CW_SANS) if text else 0
        need = pad + (iw + 22 if icon else 0) + tl * tpx * 1.15 + (14 + xl * xpx * 1.3 if text else 0) + pad
        if need <= h and tl <= 3:
            break
    y = pad + (h - need) / 2
    if icon:
        out.append(f'<div style="{ab(pad, y, iw, iw)}">{state_icon(c, part, icon, tone, iw, 1.6)}</div>')
        y += iw + 22
    out.append(f'<div style="{ab(pad, y, tw)}font-size:{tpx}px;font-weight:700;line-height:1.15;color:var(--ink);">{E(title)}</div>')
    ty = y
    if text:
        out.append(f'<div style="{ab(pad, y + tl * tpx * 1.15 + 14, tw)}font-size:{xpx}px;font-weight:500;line-height:1.3;'
                   f'color:var(--ink2);">{E(text)}</div>')
    return ''.join(out), ty


def word_spans(c, text, highlight=None, tone='ink'):
    tokens = list(re.finditer(r'\S+', text))
    at = text.find(highlight) if highlight else -1
    accented = [i for i, token in enumerate(tokens) if at >= 0 and token.start() < at + len(highlight) and token.end() > at]
    if accented:
        col = f'color-mix(in srgb, {tone_var(tone)} 30%, transparent)'
        start = (f'<span id="{c.id("highlight")}" style="background-image:linear-gradient({col},{col});'
                 'background-repeat:no-repeat;background-position:0 88%;background-size:0% 38%;">')
    out, offset = [], 0
    for i, token in enumerate(tokens):
        out.append(E(text[offset:token.start()]))
        if accented and i == accented[0]:
            out.append(start)
        out.append(f'<span id="{c.id(f"word.{i}")}" style="opacity:0;">{E(token[0])}</span>')
        if accented and i == accented[-1]:
            out.append('</span>')
        offset = token.end()
    return ''.join(out) + E(text[offset:])


def _verdict(c, s, cx, y, out, parts, tone='ink'):
    v = s.get('verdict')
    if not v:
        return
    px = fit(v, 1200, 42, 32)
    w = text_w(v, px) + 72
    out.append(f'<div id="{c.id("verdict")}" style="{ab(cx - w / 2, y, w, px + 40)}border-radius:{(px + 40) // 2}px;'
               f'background:{tone_var(s.get("verdict_tone", tone))};color:var(--card);font-size:{px}px;font-weight:700;'
               f'line-height:{px + 40}px;text-align:center;white-space:nowrap;{c.h("verdict")}">{word_spans(c, v)}</div>')
    parts['verdict'] = Part(c.id('verdict'), (cx - w / 2, y, w, px + 40), anim='pop', sfx='pop', auto='stagger', spoken=v, fix='verdict' if s.get('verdict_tone', tone) == 'wrong' else None)


def b_cards(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    items = s.get('items', [])
    n = max(1, len(items))
    vh = 110 if s.get('verdict') else 0
    out, parts = [], {}
    if n == 1:
        W, H = min(bw - 48, 1460), min(bh - vh - 48, 486)
    else:
        gap = 36
        W = (bw - 40 - gap * (n - 1)) / n
        H = min(bh - vh - 20, 470)
    total = W * n + (36 * (n - 1) if n > 1 else 0)
    x, y = bx + (bw - total) / 2, by + (bh - vh - H) / 2
    for i, it in enumerate(items):
        name = str(i)
        inner, ty = _card_inner(c, it, W, H, 56 if n == 1 else 34, big=(n == 1), part=name)
        out.append(f'<div id="{c.id(name)}" style="{ab(x, y, W, H)}{CARD}{LIFT}{border(it.get("tone", "main") if it.get("tone") else None)}'
                   f'{c.h(name)}">{inner}</div>')
        parts[name] = Part(c.id(name), (x, y, W, H), group='cards', kind='card', anim='fade', sfx='pop',
                           auto='with' if n == 1 else 'stagger', badge_at=(x + W - 60, y), icon=it.get('icon'),
                           fix='card' if it.get('tone') == 'wrong' else 'icon' if it.get('icon') in FIX_ICONS else None)
        x += W + 36
    _verdict(c, s, bx + bw / 2, y + H + 30, out, parts)
    return Built(''.join(out), parts, (bx + (bw - total) / 2, y, total, H + vh), sfx='pop', aliases={'card': '', 'item': ''}, card=False)


# ------------------------------------------------------------------------------------------------------------------ list
def b_list(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    items, title = s.get('items', []), s.get('title')
    n = max(1, len(items))
    W = min(bw - 40, 1400)
    pad, mk = 52, 68
    t_h = 76 if title else 0
    row_h = min({1: 176, 2: 152}.get(n, 116), (bh - 40 - t_h - 2 * pad) / n)
    H = 2 * pad + t_h + n * row_h
    tw = W - 2 * pad - mk - 30
    px = fit(longest(it.get('text', '') for it in items), tw, 58 if n <= 2 else 46, 30)
    if n > 2:
        need = max([mk + 30 + text_w(it.get('text', ''), px) for it in items]
                   + ([text_w(title, fit(title, W - 2 * pad, 40, 30))] if title else []))
        W = max(min(W, 760), min(W, 2 * pad + need + 80))
    tw = W - 2 * pad - mk - 30
    x, y = bx + (bw - W) / 2, by + (bh - H) / 2
    out, parts = [f'<div id="{c.id("sheet")}" style="{ab(x, y, W, H)}{CARD}{LIFT}border:2px solid var(--rule);"></div>'], {}
    parts['sheet'] = Part(c.id('sheet'), (x, y, W, H), kind='card')
    if title:
        tpx = fit(title, W - 2 * pad, 40, 30)
        out.append(f'<div id="{c.id("title")}" style="{ab(x + pad, y + pad - 8, W - 2 * pad, tpx * 1.3)}font-size:{tpx}px;'
                   f'font-weight:600;color:var(--ink2);white-space:nowrap;{c.h("title")}">{E(title)}</div>')
        parts['title'] = Part(c.id('title'), (x + pad, y + pad - 8, text_w(title, tpx), tpx * 1.3), kind='text')
    for i, it in enumerate(items):
        name, tone = str(i), it.get('tone', 'main')
        ry = y + pad + t_h + i * row_h
        if s.get('numbered'):  # the ordinal is drawn by CSS: a position marker, not a number the probe must source
            marker = (f'<div data-n="{i + 1}" class="{c.scene}-ord" style="width:{mk}px;height:{mk}px;border-radius:50%;'
                      f'border:3px solid {tone_var(tone)};color:{tone_var(tone)};{SERIF}font-size:38px;font-weight:700;'
                      f'display:flex;align-items:center;justify-content:center;flex:none;"></div>')
        elif it.get('icon'):
            marker = f'<div style="flex:none;width:{mk}px;height:{mk}px;">{icon_svg(it["icon"], tone_var(tone), mk, 1.7)}</div>'
        else:
            marker = f'<div style="flex:none;width:22px;height:22px;margin:0 23px;border-radius:50%;background:{tone_var(tone)};"></div>'
        out.append(f'<div id="{c.id(name)}" style="{ab(x + pad, ry, W - 2 * pad, row_h)}display:flex;align-items:center;gap:30px;'
                   f'{c.h(name)}">{marker}<div style="font-size:{px}px;font-weight:600;line-height:1.2;color:var(--ink);'
                   f'white-space:nowrap;">{E(it.get("text", ""))}</div></div>')
        parts[name] = Part(c.id(name), (x + pad, ry, min(W - 2 * pad, mk + 30 + text_w(it.get('text', ''), px)), row_h),
                           group='list', anim='fade', sfx='tick', auto='stagger')
    return Built(''.join(out), parts, (x, y, W, H), sfx='pop', aliases={'item': ''})


# ---------------------------------------------------------------------------------------------------------------- table
def b_table(c, b, box):
    s = b['slots']
    columns, rows = s['columns'], s['rows']
    bx, by, bw, bh = box
    w, h = min(bw - 48, 1480), min(bh - 40, max(360, 74 + 100 * len(rows)))
    x, y = bx + (bw - w) / 2, by + (bh - h) / 2
    head_h, title_h = 74, 58 if s.get('title') else 0
    col_w, row_h = w / len(columns), (h - head_h - title_h) / len(rows)
    if row_h < 48:
        raise ValueError('table rows do not fit (use fewer rows or a larger box)')
    bounds = x, y, w, h
    parts = {'sheet': Part(c.id('sheet'), bounds, kind='card')}
    out = [f'<div id="{c.id("sheet")}" style="{ab(*bounds)}{CARD}{LIFT}border:2px solid var(--rule);"></div>']
    if title_h:
        px = fit(s['title'], w - 64, 40, 30)
        out.append(f'<div id="{c.id("title")}" style="{ab(x + 32, y, w - 64, title_h)}font-size:{px}px;font-weight:700;'
                   f'line-height:{title_h}px;{c.h("title")}">{E(s["title"])}</div>')
        parts['title'] = Part(c.id('title'), (x + 32, y, w - 64, title_h), kind='text')
    table_y = y + title_h
    # The 2px inset leaves the panel's rule and rounded corners visible.
    out.append(f'<table style="{ab(x + 2, table_y + 2, w - 4, h - title_h - 4)}table-layout:fixed;'
               'border-spacing:0;text-align:left;border-radius:20px;overflow:hidden;">')
    out.append(f'<thead><tr style="height:{head_h - 2}px;background:{mix("main", "card", .12)};">')
    cell_css = ('position:relative;box-sizing:border-box;padding:0 26px;vertical-align:middle;'
                'box-shadow:inset -1px -1px var(--rule);white-space:nowrap;')
    for col, label in enumerate(columns):
        px = fit(label, col_w - 56, 36, 28)
        if text_w(label, px) > col_w - 56:
            raise ValueError(f'table column {col} heading does not fit (shorten it)')
        out.append(f'<th scope="col" style="{cell_css}font-size:{px}px;color:var(--ink2);">{E(label)}</th>')
    out.append('</tr></thead><tbody>')
    highlight = s['highlight']
    for r, row in enumerate(rows):
        rn = f'row.{r}'
        rb = (x, table_y + head_h + r * row_h, w, row_h)
        parts[rn] = Part(c.id(rn), rb, group='table-rows', anim='row', auto='with' if c.matches else 'stagger')
        out.append(f'<tr id="{c.id(rn)}" style="height:{num(row_h - 2 / len(rows))}px;{c.h(rn)}">')
        for col, text in enumerate(row['cells']):
            name = f'cell.{r}.{col}'
            cell_box = (x + col * col_w, table_y + head_h + r * row_h, col_w, row_h)
            cols = code_cols(text) if name not in c.matches else sum(
                max(code_cols(old), code_cols(new)) for _, old, new in c.matches[name])
            px = min(54, int((row_h - 8) / 1.2), int((col_w - 58) / (max(1, cols) * .62)))
            if px < MIN_PX:
                raise ValueError(f'table cell {r}.{col} does not fit at {MIN_PX} px (shorten it or use fewer columns)')
            # Keep the cell surface and grid in place when the highlight lands.
            mark = ''
            if (r, col) == (highlight['row'], highlight['column']):
                tone = highlight.get('tone', 'accent')
                pid = c.id('highlight')
                mark = (f'<span id="{pid}" aria-hidden="true" style="position:absolute;inset:5px;border-radius:10px;'
                        f'background:{mix(tone, "card", .19)};box-shadow:inset 0 0 0 4px {tone_var(tone)};{c.h("highlight")}"></span>')
                parts['highlight'] = Part(pid, cell_box, anim='tint', sfx='tick', tone=tone,
                                          fix='cell' if tone == 'wrong' else None)
            inner = match_html(c, name, text) if name in c.matches else E(text)
            pid = c.id(name)
            out.append(f'<td style="{cell_css}background:{mix("ink", "card", .025) if r % 2 else "var(--card)"};">{mark}'
                       f'<span id="{pid}" style="position:relative;{MONO}font-size:{px}px;line-height:1.2;'
                       f'font-weight:550;{c.h(name)}">{inner}</span></td>')
            parts[name] = Part(pid, cell_box, kind='text', sfx='tick', group='cells', tight_ring=True,
                               cell_highlight=(c.id('highlight') if (r, col) == (highlight['row'], highlight['column'])
                                               and highlight.get('tone') == 'wrong' else None))
        out.append('</tr>')
    return Built(''.join(out) + '</tbody></table>', parts, bounds)


# ----------------------------------------------------------------------------------------------------------------- recap
def _highlighted(c, text, hl, tone, part='highlight'):
    """Text with the `hl` substring in a highlighter span (background-size swept from 0 to 100%)."""
    i = text.find(hl) if hl else -1
    if i < 0:
        return E(text)
    col = f'color-mix(in srgb, {tone_var(tone)} 30%, transparent)'
    return (f'{E(text[:i])}<span id="{c.id(part)}" style="background-image:linear-gradient({col},{col});'
            f'background-repeat:no-repeat;background-position:0 88%;background-size:0% 38%;">{E(hl)}</span>{E(text[i + len(hl):])}')


def b_recap(c, b, box):
    s = b.get('slots', {})
    tone, icon, text = s.get('tone', 'right'), s.get('icon'), s.get('text', '')
    W, pad = 1100, 70
    iw = 170 if icon else 0
    tw = W - 2 * pad - (iw + 48 if icon else 0)
    px = fit(text, tw, 72, 44, CW_SERIF, 3)
    lines = wrap(text, tw, px * CW_SERIF)
    H = max(330, lines * px * 1.15 + 130)
    x, y = 960 - W / 2, (Y0 + Y1) / 2 - H / 2
    out = [f'<div id="{c.id("card")}" style="{ab(x, y, W, H)}{CARD}{LIFT}border:2px solid var(--rule);">']
    if icon:
        out.append(f'<div style="{ab(pad, (H - iw) / 2, iw, iw)}">{icon_svg(icon, tone_var(tone), iw, 1.6)}</div>')
    tx = pad + (iw + 48 if icon else 0)
    out.append(f'<div style="{ab(tx, (H - lines * px * 1.15) / 2, tw)}{SERIF}font-size:{px}px;font-weight:600;line-height:1.15;'
               f'color:var(--ink);">{word_spans(c, text, s.get("highlight"), tone)}</div></div>')
    parts = {'card': Part(c.id('card'), (x, y, W, H), kind='card', spoken=text)}
    if s.get('highlight') and s['highlight'] in text:
        parts['highlight'] = Part(c.id('highlight'), (x + tx, y, tw, H), kind='text', anim='sweep')
    return Built(''.join(out), parts, (x, y, W, H), sfx='whoosh')


# ----------------------------------------------------------------------------------------------------------------- split
def b_split(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    v = b.get('variant', 'versus')
    mid = 150
    pw = (min(bw - 40, 1640) - mid) / 2
    ph = min(bh - 40, 440)
    x0, y = bx + (bw - (2 * pw + mid)) / 2, by + (bh - ph) / 2
    defaults = {'myth_fact': ('wrong', 'right')}.get(v, ('main', 'main'))
    out, parts = [], {}
    title_mid = {}
    for k, side in enumerate(('left', 'right')):
        it = s.get(side, {})
        tone = it.get('tone', defaults[k])
        px_ = x0 + k * (pw + mid)
        pad = 44
        inner, lab_h = [], 0
        if it.get('label'):
            lpx = fit(it['label'], pw - 2 * pad, 32, 28)
            inner.append(f'<div data-ev-label style="{ab(pad, pad - 6, pw - 2 * pad)}font-size:{lpx}px;font-weight:700;letter-spacing:0.08em;'
                         f'text-transform:uppercase;color:{tone_var(tone)};white-space:nowrap;">{E(it["label"])}</div>')
            lab_h = lpx * 1.3 + 10
        iw = 110 if it.get('icon') else 0
        tw = pw - 2 * pad
        tpx = fit(it.get('title', ''), tw, 56, 34, CW_SERIF, 3)
        tl = wrap(it.get('title', ''), tw, tpx * CW_SERIF)
        xpx = fit(it.get('text'), tw, 38, 28, CW_SANS, 3) if it.get('text') else 0
        xl = wrap(it.get('text'), tw, xpx * CW_SANS) if it.get('text') else 0
        content = (iw + 24 if iw else 0) + tl * tpx * 1.12 + (14 + xl * xpx * 1.3 if xl else 0)
        cy = lab_h + (ph - lab_h - content) / 2
        if iw:
            inner.append(f'<div style="{ab(pad, cy, iw, iw)}">{state_icon(c, side, it["icon"], tone, iw, 1.5)}</div>')
            cy += iw + 24
        title = it.get('title', '')
        roll = count_format(title) if side == 'right' and v != 'versus' else None
        # Older before/after specs use the default variant with labelled sides.
        if side == 'right' and it.get('label', '').lower() == 'after':
            roll = count_format(title)
        start = count_start(s.get('left', {}).get('title', ''), roll[1]) if roll else None
        value, vid = value_html(c, side, title, count=True) if start is not None else (E(title), None)
        inner.append(f'<div style="{ab(pad, cy, tw)}{SERIF}font-size:{tpx}px;font-weight:600;line-height:1.12;color:var(--ink);">'
                     f'{value}</div>')
        title_mid[side] = (y + cy + tl * tpx * 1.12 / 2, min(tw, text_w(it.get('title', ''), tpx, CW_SERIF)) if tl == 1 else tw, px_ + pad)
        if xl:
            inner.append(f'<div style="{ab(pad, cy + tl * tpx * 1.12 + 14, tw)}font-size:{xpx}px;font-weight:500;line-height:1.3;'
                         f'color:var(--ink2);">{E(it["text"])}</div>')
        out.append(f'<div id="{c.id(side)}" style="{ab(px_, y, pw, ph)}{CARD}{LIFT}{border(tone)}{c.h(side)}">{"".join(inner)}</div>')
        parts[side] = Part(c.id(side), (px_, y, pw, ph), group='split', kind='card', anim='fade', sfx='pop', auto='stagger',
                           badge_at=(px_ + pw - 80, y), value_id=vid, count=title if vid else None, count_start=start, icon=it.get('icon'),
                           fix='card' if tone == 'wrong' else 'icon' if it.get('icon') in FIX_ICONS else None)
    mx, my = x0 + pw + mid / 2, y + ph / 2
    if v == 'versus':
        out.append(f'<div id="{c.id("mid")}" style="{ab(mx - 54, my - 54, 108, 108)}border-radius:50%;background:var(--ink);'
                   f'color:var(--card);{SERIF}font-size:44px;font-weight:700;display:flex;align-items:center;justify-content:center;'
                   f'{c.h("mid")}">vs</div>')
    else:
        out.append(f'<div id="{c.id("mid")}" style="{ab(mx - 52, my - 52, 104, 104)}{c.h("mid")}">'
                   f'{icon_svg("arrow-right", "var(--ink)", 104, 2.2)}</div>')
    parts['mid'] = Part(c.id('mid'), (mx - 54, my - 54, 108, 108), anim='pop')
    if v == 'myth_fact' or s.get('strike'):
        ty, tw_, tx = title_mid['left']
        out.append(f'<div id="{c.id("left.strike")}" style="{ab(tx - 12, ty - 4, tw_ + 24, 8)}border-radius:4px;'
                   f'background:var(--wrong);transform-origin:0% 50%;{c.h("left.strike")}"></div>')
        parts['left.strike'] = Part(c.id('left.strike'), (tx - 12, ty - 4, tw_ + 24, 8), kind='line', anim='strike', sfx='tick',
                                    auto='stagger', dims=c.id('left'))
    return Built(''.join(out), parts, (x0, y, 2 * pw + mid, ph), sfx='pop', card=False)


# ----------------------------------------------------------------------------------------------------------------- scale
def b_scale(c, b, box):
    if b.get('variant') == 'dial':
        return b_dial(c, b, box)
    s = b.get('slots', {})
    bx, by, bw, bh = box
    v = b.get('variant', 'range')
    marks = s.get('marks', [])
    out, parts = [], {}
    t_h = _title(c, s, bx + 20, by + 10, bw - 40, out, parts)
    ax0, ax1 = bx + 90, bx + bw - 90
    ay = by + t_h + (bh - t_h) * 0.52
    numeric = all(isinstance(m.get('value'), (int, float)) for m in marks)
    lo, hi = (s.get('ends') or [None, None])[:2] if s.get('ends') else (None, None)
    if numeric and marks and (lo is None or hi is None):
        vals = [m['value'] for m in marks]
        lo, hi = min(vals), max(vals)
        pad = (hi - lo) * 0.15 or 1
        lo, hi = lo - pad, hi + pad

    def pos(val, i=0):
        if numeric and hi != lo:
            return ax0 + (float(val) - lo) / (hi - lo) * (ax1 - ax0)
        return ax0 + (i + 0.5) / max(1, len(marks)) * (ax1 - ax0)

    end_ticks = ''.join(stroke_path(c.id(f'axis.{k}'), f'M {num(x)} {num(ay - 19)} V {num(ay + 19)}',
                                    'var(--ink)', 6, 'stroke-linecap="round"') for k, x in enumerate((ax0, ax1)))
    axis = stroke_path(c.id('axis'), f'M {num(ax0 - 7)} {num(ay)} H {num(ax1 + 7)}', 'var(--ink)', 6, 'stroke-linecap="round"')
    out.append(f'<svg viewBox="0 0 1920 1080" style="{LAYER}" aria-hidden="true">{axis}{end_ticks}</svg>')
    parts['axis'] = Part(c.id('axis'), (ax0 - 10, ay - 22, ax1 - ax0 + 20, 44), kind='line', anim='stroke',
                         ticks=[c.id('axis.0'), c.id('axis.1')])
    for k, x in enumerate((ax0, ax1)):
        el = (s.get('ends_labels') or [None, None])[k] if s.get('ends_labels') else None
        if el:
            px = fit(el, 300, 34, 28)
            w = text_w(el, px)
            out.append(f'<div style="{ab(min(max(x - w / 2, X0), X1 - w), ay + 34, w + 4, px * 1.3)}font-size:{px}px;font-weight:600;'
                       f'color:var(--ink2);white-space:nowrap;">{E(el)}</div>')
    band = s.get('band')
    if band:
        x_a, x_b = sorted((pos(band['from']), pos(band['to'])))
        tone = band.get('tone', 'main')
        lab = band.get('label', '')
        fill = c.id('band') + '-fill'
        roll = count_format(lab) if v != 'dates' else None
        value, vid = value_html(c, 'band', lab, count=True) if roll else (E(lab), None)
        out.append(f'<div id="{c.id("band")}" style="{LAYER}{c.h("band")}"><div id="{fill}" '
                   f'style="{ab(x_a, ay - 36, x_b - x_a, 72)}border-radius:12px;transform-origin:0% 50%;'
                   f'background:color-mix(in srgb, {tone_var(tone)} 22%, transparent);border:3px solid {tone_var(tone)};"></div>'
                   + (f'<div style="{ab(x_a, ay + 46, max(x_b - x_a, text_w(lab, 32) + 8), 42)}font-size:32px;font-weight:700;'
                      f'color:{tone_var(tone)};white-space:nowrap;">{value}</div>' if lab else '') + '</div>')
        parts['band'] = Part(c.id('band'), (x_a, ay - 36, x_b - x_a, 72), anim='grow', sfx='pop', auto='stagger',
                             fill=fill, value_id=vid, count=lab if roll else None, count_start=band['from'])
    mv = s.get('move')
    for i, m in enumerate(marks):
        name, tone = f'mark.{i}', m.get('tone', 'main')
        x = pos(m.get('value', 0), i)
        up = (i % 2 == 0) or v == 'dates'
        lab = m.get('label', '')
        lpx = fit(lab, 520, 38, 30)
        next_label = mv.get('label') if mv and i == 0 else None
        widest = longest((lab, next_label))
        if widest != lab:
            lpx = fit(widest, 520, 38, 30)
        lw = text_w(widest, lpx) + 44
        lx = min(max(x - lw / 2, X0), X1 - lw)
        ly = ay - 92 - lpx - 26 if up else ay + 92
        stem = (ay - 92, 92 - 17) if up else (ay + 17, 75)
        roll = v != 'dates' and count_format(lab)
        inner, vid = value_html(c, name, lab, 'center', count=bool(roll), next_values=[next_label] if next_label else [])
        date = ''
        if v == 'dates' and m.get('date'):
            dpx = 32
            dw = text_w(m['date'], dpx, CW_NUM)
            date = (f'<div style="{ab(min(max(x - dw / 2, X0), X1 - dw), ay + 36, dw + 6, 42)}font-family:\'JetBrains Mono\',monospace;'
                    f'font-size:{dpx}px;font-weight:600;color:var(--ink2);white-space:nowrap;">{E(m["date"])}</div>')
        out.append(f'<div id="{c.id(name)}" style="{LAYER}{c.h(name)}">'
                   f'<div style="{ab(x - 2, stem[0], 4, stem[1])}background:{tone_var(tone)};"></div>'
                   f'<div style="{ab(x - 17, ay - 17, 34, 34)}border-radius:50%;background:{tone_var(tone)};border:4px solid var(--card);'
                   f'box-shadow:0 0 0 2px {tone_var(tone)};"></div>'
                   f'<div style="{ab(lx, ly, lw, lpx + 26)}{CARD}border-radius:{(lpx + 26) // 2}px;border:3px solid {tone_var(tone)};'
                   f'font-size:{lpx}px;font-weight:700;line-height:{lpx + 20}px;text-align:center;color:var(--ink);white-space:nowrap;">'
                   f'{inner}</div>{date}</div>')
        parts[name] = Part(c.id(name), (lx, min(ly, ay - 17), lw, abs(ay - ly) + 40), group='marks', anim='fade', sfx='tick',
                           auto='stagger', value_id=vid, badge_at=(lx + lw + 16, ly + (lpx + 26) / 2),
                           count=lab if roll else None, count_start=lo)
    if mv and marks:
        dx = pos(mv['to']) - pos(marks[0].get('value', 0), 0)
        parts['move'] = Part(c.id('mark.0'), parts['mark.0'].box, anim='slide', sfx='tick', auto='stagger', dx=dx,
                             label=mv.get('label'), value_id=parts['mark.0'].value_id, previous=marks[0]['label'])
    return Built(''.join(out), parts, (bx, by, bw, bh), sfx='pop', aliases={'mark': 'mark.'}, card=False)


def b_dial(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    marks = s.get('marks', [])
    out, parts = [], {}
    t_h = _title(c, s, bx + 20, by + 10, bw - 40, out, parts)
    lo, hi = (s.get('ends') or [0, 1])[:2]
    R = min(bh - t_h - 110, bw / 2 - 260, 330)
    cx, cy = bx + bw / 2, by + bh - 60
    ang = lambda val: math.pi * (1 - (float(val) - lo) / ((hi - lo) or 1))
    pt = lambda a, r: (cx + r * math.cos(a), cy - r * math.sin(a))

    def arc(a0, a1, r):
        (x0, y0), (x1, y1) = pt(a0, r), pt(a1, r)
        return f'M {num(x0)} {num(y0)} A {num(r)} {num(r)} 0 0 1 {num(x1)} {num(y1)}'

    svg = [stroke_path(c.id('axis'), arc(math.pi, 0, R), 'var(--rule)', 34, 'stroke-linecap="round"')]
    parts['axis'] = Part(c.id('axis'), (cx - R, cy - R, 2 * R, R), kind='line', anim='stroke')
    band = s.get('band')
    if band:
        a0, a1 = sorted((ang(band['from']), ang(band['to'])), reverse=True)
        svg.append(stroke_path(c.id('band'), arc(a0, a1, R), tone_var(band.get('tone', 'main')), 34))
        parts['band'] = Part(c.id('band'), (cx - R, cy - R, 2 * R, R), kind='line', anim='stroke', sfx='pop')
    out.append(f'<svg id="{c.id("arc")}" viewBox="0 0 1920 1080" style="{LAYER}overflow:visible;">{"".join(svg)}</svg>')
    for k, el in enumerate((s.get('ends_labels') or [None, None])[:2] if s.get('ends_labels') else ()):
        if el:
            x = cx - R if k == 0 else cx + R
            w = text_w(el, 32) + 6
            out.append(f'<div style="{ab(x - w / 2, cy + 30, w, 42)}font-size:32px;font-weight:600;color:var(--ink2);'
                       f'text-align:center;white-space:nowrap;">{E(el)}</div>')
    for i, m in enumerate(marks):
        name, tone = f'mark.{i}', m.get('tone', 'main')
        a = ang(m.get('value', lo))
        (tx0, ty0), (tx1, ty1) = pt(a, R - 30), pt(a, R + 30)
        lab = m.get('label', '')
        lpx = fit(lab, 380, 36, 28)
        lw = text_w(lab, lpx) + 8
        lxc, lyc = pt(a, R + 62)
        lx = lxc - lw / 2 + math.cos(a) * lw / 2
        lx = min(max(lx, X0), X1 - lw)
        roll = count_format(lab)
        inner, vid = value_html(c, name, lab, 'center', count=bool(roll))
        out.append(f'<div id="{c.id(name)}" style="{LAYER}{c.h(name)}"><svg viewBox="0 0 1920 1080" style="{LAYER}overflow:visible;">'
                   f'<line x1="{num(tx0)}" y1="{num(ty0)}" x2="{num(tx1)}" y2="{num(ty1)}" stroke="{tone_var(tone)}" stroke-width="8" '
                   f'stroke-linecap="round"/></svg><div style="{ab(lx, lyc - lpx * 0.65, lw, lpx * 1.3)}font-size:{lpx}px;font-weight:700;'
                   f'color:{tone_var(tone)};text-align:center;white-space:nowrap;">{inner}</div></div>')
        parts[name] = Part(c.id(name), (lx, lyc - lpx * 0.65, lw, lpx * 1.3), group='marks', anim='fade', sfx='tick',
                           auto='stagger', value_id=vid, count=lab if roll else None, count_start=lo)
    target = s.get('needle', marks[0].get('value', lo) if marks else lo)
    rot = 180 - math.degrees(ang(target))
    out.append(f'<svg id="{c.id("needle")}" viewBox="0 0 1920 1080" style="{LAYER}overflow:visible;{c.h("needle")}">'
               f'<line x1="{num(cx)}" y1="{num(cy)}" x2="{num(cx - R + 54)}" y2="{num(cy)}" stroke="var(--ink)" stroke-width="10" '
               f'stroke-linecap="round"/><circle cx="{num(cx)}" cy="{num(cy)}" r="20" fill="var(--ink)"/></svg>')
    parts['needle'] = Part(c.id('needle'), (cx - R, cy - R, 2 * R, R), anim='needle', sfx='tick', auto='stagger',
                           rot=rot, origin=(cx, cy))
    mv = s.get('move')
    if mv:
        parts['move'] = Part(c.id('needle'), (cx - R, cy - R, 2 * R, R), anim='needle', sfx='tick', auto='stagger',
                             rot=180 - math.degrees(ang(mv['to'])), origin=(cx, cy), turn=True)
    return Built(''.join(out), parts, (cx - R - 60, cy - R - 60, 2 * R + 120, R + 100), sfx='pop', aliases={'mark': 'mark.'}, card=False)


# ------------------------------------------------------------------------------------------------------------------ flow
def _clip(cx, cy, hw, hh, dx, dy, gap=14):
    """Where a line from a node's centre in direction (dx, dy) leaves its box, plus a gap."""
    d = math.hypot(dx, dy) or 1
    ux, uy = dx / d, dy / d
    t = min(hw / abs(ux) if ux else 1e9, hh / abs(uy) if uy else 1e9) + gap
    return cx + ux * t, cy + uy * t


def b_flow(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    v = b.get('variant', 'chain')
    nodes = s.get('nodes', [])
    n = max(1, len(nodes))
    rects = []
    if v == 'fork' and n > 1:
        w0, h0 = min(380, bw * 0.28), min(300, bh - 60)
        w2 = min(460, bw * 0.34)
        k = n - 1
        h2 = min(190, (bh - 20 - 24 * (k - 1)) / k)
        rects.append((bx + 40, by + (bh - h0) / 2, w0, h0))
        y = by + (bh - (k * h2 + 24 * (k - 1))) / 2
        for i in range(k):
            rects.append((bx + bw - 40 - w2, y + i * (h2 + 24), w2, h2))
        edges = s.get('edges') or [{'from': 0, 'to': i} for i in range(1, n)]
    elif v == 'cycle' and n > 2:
        w, h = min(340, bw * 0.25), min(210, bh * 0.36)
        rx, ry = min((bw - w) / 2 - 30, 560), (bh - h) / 2 - 10
        pts = [(math.cos(-math.pi / 2 + 2 * math.pi * i / n), math.sin(-math.pi / 2 + 2 * math.pi * i / n)) for i in range(n)]
        ys = [p[1] for p in pts]
        span = (max(ys) - min(ys)) or 1
        ry = (bh - h - 20) / span
        cx, cy = bx + bw / 2, by + 10 + h / 2 - min(ys) * ry
        rects = [(cx + px * rx - w / 2, cy + py * ry - h / 2, w, h) for px, py in pts]
        edges = s.get('edges') or [{'from': i, 'to': (i + 1) % n} for i in range(n)]
    else:
        gap = 120
        w = min(360, (bw - 40 - gap * (n - 1)) / n)
        h = min(300, bh - 80)
        x = bx + (bw - (n * w + (n - 1) * gap)) / 2
        rects = [(x + i * (w + gap), by + (bh - h) / 2, w, h) for i in range(n)]
        edges = s.get('edges') or [{'from': i, 'to': i + 1} for i in range(n - 1)]
    out, parts = [], {}
    ccx = sum(r[0] + r[2] / 2 for r in rects) / n
    ccy = sum(r[1] + r[3] / 2 for r in rects) / n
    for j, e in enumerate(edges):
        a, z = rects[e['from']], rects[e['to']]
        ax_, ay_ = a[0] + a[2] / 2, a[1] + a[3] / 2
        zx, zy = z[0] + z[2] / 2, z[1] + z[3] / 2
        p0 = _clip(ax_, ay_, a[2] / 2, a[3] / 2, zx - ax_, zy - ay_)
        p1 = _clip(zx, zy, z[2] / 2, z[3] / 2, ax_ - zx, ay_ - zy, 22)
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        if v == 'cycle':  # bow each edge away from the cycle's centre
            ox, oy = mx - ccx, my - ccy
            d = math.hypot(ox, oy) or 1
            L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            ctl = (mx + ox / d * L * 0.2, my + oy / d * L * 0.2)
        else:
            ctl = (mx, my)
        path = f'M {num(p0[0])} {num(p0[1])} Q {num(ctl[0])} {num(ctl[1])} {num(p1[0])} {num(p1[1])}'
        name = f'edge.{j}'
        lab = ''
        if e.get('label'):
            lx, ly = 0.25 * p0[0] + 0.5 * ctl[0] + 0.25 * p1[0], 0.25 * p0[1] + 0.5 * ctl[1] + 0.25 * p1[1]
            lw = text_w(e['label'], 30) + 32
            lab = (f'<div style="{ab(lx - lw / 2, ly - 24, lw, 48)}{CARD}border:2px solid var(--rule);border-radius:24px;font-size:30px;'
                   f'font-weight:700;line-height:44px;text-align:center;color:var(--ink2);white-space:nowrap;">{E(e["label"])}</div>')
        mid = c.id(name) + '-ah'
        out.append(f'<div id="{c.id(name)}" style="{LAYER}{c.h(name)}"><svg viewBox="0 0 1920 1080" style="{LAYER}overflow:visible;">'
                   f'<defs><marker id="{mid}" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="4.5" markerHeight="4.5" orient="auto">'
                   f'<path id="{c.id(name)}-tip" d="M0 0 L10 5 L0 10 z" fill="var(--ink2)" opacity="0"/></marker></defs>'
                   + stroke_path(c.id(name) + '-path', path, 'var(--ink2)', 7, f'stroke-linecap="round" marker-end="url(#{mid})"')
                   + f'<circle id="{c.id(name)}-dot" cx="0" cy="0" r="9" fill="var(--main)" style="opacity:0;"/>'
                   f'</svg>{lab}</div>')
        parts[name] = Part(c.id(name), (min(p0[0], p1[0]), min(p0[1], p1[1]), abs(p1[0] - p0[0]), abs(p1[1] - p0[1])),
                           group='edges', kind='line', anim='draw', auto='stagger', path=f'{c.id(name)}-path',
                           ends=(e['from'], e['to']), handoff=e.get('at'))
    for i, nd in enumerate(nodes):
        x, y, w, h = rects[i]
        name, tone = f'node.{i}', nd.get('tone', 'main')
        icon = nd.get('icon')
        iw = min(84, h * 0.36) if icon else 0
        tpx = fit(nd.get('title', ''), w - 40, 40, 30, CW_SANS, 2)
        tl = wrap(nd.get('title', ''), w - 40, tpx * CW_SANS)
        xpx = 30 if nd.get('text') else 0
        xl = wrap(nd.get('text'), w - 40, xpx * CW_SANS) if xpx else 0
        content = (iw + 14 if iw else 0) + tl * tpx * 1.15 + (8 + xl * xpx * 1.25 if xl else 0)
        cy = (h - content) / 2
        inner = ''
        if iw:
            inner += f'<div style="{ab((w - iw) / 2, cy, iw, iw)}">{icon_svg(icon, tone_var(tone), iw, 1.6)}</div>'
            cy += iw + 14
        inner += (f'<div style="{ab(20, cy, w - 40)}font-size:{tpx}px;font-weight:700;line-height:1.15;text-align:center;'
                  f'color:var(--ink);">{E(nd.get("title", ""))}</div>')
        if xl:
            inner += (f'<div style="{ab(20, cy + tl * tpx * 1.15 + 8, w - 40)}font-size:{xpx}px;font-weight:500;line-height:1.25;'
                      f'text-align:center;color:var(--ink2);">{E(nd["text"])}</div>')
        out.append(f'<div id="{c.id(name)}" style="{ab(x, y, w, h)}{CARD}{LIFT}{border(tone if nd.get("tone") else None, 4)}'
                   f'{c.h(name)}">{inner}</div>')
        parts[name] = Part(c.id(name), (x, y, w, h), group='nodes', kind='card', anim='fade', sfx='pop', auto='stagger',
                           badge_at=(x + w - 60, y))
    xs = [r[0] for r in rects] + [r[0] + r[2] for r in rects]
    ys = [r[1] for r in rects] + [r[1] + r[3] for r in rects]
    return Built(''.join(out), parts, (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)), sfx='pop',
                 aliases={'node': 'node.', 'edge': 'edge.'}, card=False)


# ----------------------------------------------------------------------------------------------------------------- quote
def b_quote(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    tone, text, who = s.get('tone', 'main'), s.get('text', ''), s.get('who')
    W, pad, iw = min(bw - 40, 1400), 64, 110
    tw = W - 2 * pad - iw - 40
    px = fit(text, tw, 64, 40, CW_SERIF, 4)
    lines = wrap(text, tw, px * CW_SERIF)
    wpx = 36 if who else 0
    H = min(bh - 20, max(360, lines * px * 1.2 + (wpx * 1.4 + 30 if who else 0) + 2 * pad))
    x, y = bx + (bw - W) / 2, by + (bh - H) / 2
    ty = y + (H - lines * px * 1.2 - (wpx * 1.4 + 30 if who else 0)) / 2
    tx = x + pad + iw + 40
    out = [f'<div id="{c.id("card")}" style="{ab(x, y, W, H)}{CARD}{LIFT}border:2px solid var(--rule);"></div>',
           f'<div id="{c.id("mark")}" style="{ab(x + pad, y + pad, iw, iw)}">{icon_svg("quote", tone_var(tone), iw, 1.5)}</div>',
           f'<div id="{c.id("text")}" style="{ab(tx, ty, tw)}{SERIF}font-style:italic;font-size:{px}px;font-weight:500;line-height:1.2;'
           f'color:var(--ink);{c.h("text")}">{_highlighted(c, text, s.get("highlight"), tone)}</div>']
    parts = {'card': Part(c.id('card'), (x, y, W, H), kind='card'),
             'text': Part(c.id('text'), (tx, ty, tw, lines * px * 1.2), kind='text', auto='with')}
    if who:
        wy = ty + lines * px * 1.2 + 30
        out.append(f'<div id="{c.id("who")}" style="{ab(tx, wy, tw, wpx * 1.4)}font-size:{wpx}px;font-weight:600;color:var(--ink2);'
                   f'white-space:nowrap;{c.h("who")}">{E("— " + who)}</div>')
        parts['who'] = Part(c.id('who'), (tx, wy, text_w(who, wpx) + 40, wpx * 1.4), kind='text', auto='stagger')
    if s.get('highlight') and s['highlight'] in text:
        parts['highlight'] = Part(c.id('highlight'), (tx, ty, tw, lines * px * 1.2), kind='text', anim='sweep')
    return Built(''.join(out), parts, (x, y, W, H), sfx='pop')


# --------------------------------------------------------------------------------------------------------------- balance
def b_balance(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    cx = bx + bw / 2
    beam_w = min(bw - 160, 1240)
    beam_y = by + 110
    pan_w = min(470, beam_w / 2 - 40)
    out, parts = [], {}
    tri_top, tri_bot = beam_y + 10, by + bh - 10
    out.append(f'<svg id="{c.id("post")}" viewBox="0 0 1920 1080" style="{LAYER}overflow:visible;">'
               f'<path d="M {num(cx)} {num(tri_top)} L {num(cx + 90)} {num(tri_bot)} L {num(cx - 90)} {num(tri_bot)} Z" '
               f'fill="color-mix(in srgb, var(--ink) 12%, transparent)" stroke="var(--ink)" stroke-width="5" stroke-linejoin="round"/></svg>')
    out.append(f'<div id="{c.id("beam")}" style="{ab(cx - beam_w / 2, beam_y - 8, beam_w, 16)}border-radius:8px;background:var(--ink);"></div>')
    hang = 64
    for k, side in enumerate(('left', 'right')):
        it = s.get(side, {})
        tone = it.get('tone', 'main')
        ex = cx - beam_w / 2 + 30 if k == 0 else cx + beam_w / 2 - 30
        items = it.get('items', [])
        lpx = fit(it.get('label', ''), pan_w - 60, 46, 32)
        ipx = fit(longest(items), pan_w - 60, 38, 28) if items else 0
        ph = 40 + lpx * 1.25 + (16 + len(items) * ipx * 1.35 if items else 0) + 34
        px_ = ex - pan_w / 2
        rows = ''.join(f'<div style="font-size:{ipx}px;font-weight:600;line-height:1.35;color:var(--ink2);white-space:nowrap;">{E(t)}</div>'
                       for t in items)
        out.append(f'<div id="{c.id(side)}" style="{LAYER}{c.h(side)}">'
                   f'<div style="{ab(ex - 2, beam_y, 4, hang)}background:var(--ink);"></div>'
                   f'<div style="{ab(px_, beam_y + hang, pan_w, ph)}{CARD}{LIFT}{border(tone)}text-align:center;padding-top:36px;">'
                   f'<div style="{SERIF}font-size:{lpx}px;font-weight:700;line-height:1.25;color:{tone_var(tone)};white-space:nowrap;">'
                   f'{E(it.get("label", ""))}</div>{rows}</div></div>')
        parts[side] = Part(c.id(side), (px_, beam_y + hang, pan_w, ph), group='balance', kind='card', anim='fade', sfx='pop',
                           auto='stagger', badge_at=(px_ + pan_w - 60, beam_y + hang))
    tip = s.get('tip', 'level')
    deg = {'left': -5, 'right': 5}.get(tip, 0)
    parts['tip'] = Part(c.id('beam'), (cx - beam_w / 2, beam_y - 8, beam_w, 16), anim='tip', sfx='settle', auto='stagger', deg=deg,
                        origin=(beam_w / 2, 8), dy=math.sin(math.radians(abs(deg))) * (beam_w / 2 - 30),
                        sides=(c.id('left'), c.id('right')))
    return Built(''.join(out), parts, (cx - beam_w / 2, beam_y - 8, beam_w, by + bh - beam_y), sfx='pop', card=False)


# ------------------------------------------------------------------------------------------------------------- icon_grid
def b_icon_grid(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    total, lit = int(s.get('total', 1)), int(s.get('lit', 0))
    icon, tone, label = s.get('icon', 'circle'), s.get('tone', 'main'), s.get('label')
    lab_h = 90 if label else 0
    aw, ah = bw - 80, bh - lab_h - 20
    best = (0, 1)
    for cols in range(1, total + 1):
        rows = math.ceil(total / cols)
        size = min(aw / cols, ah / rows)
        if size > best[0]:
            best = (size, cols)
    cell, cols = min(best[0], 150), best[1]
    size = cell * 0.78
    rows = math.ceil(total / cols)
    gx, gy = bx + (bw - cols * cell) / 2, by + (bh - lab_h - rows * cell) / 2
    dim = mix('ink', 'ground', 0.28)
    icons = ''.join(f'<div class="{c.scene}-gi" id="{c.id(f"i{i}")}" style="{ab(gx + (i % cols) * cell + (cell - size) / 2, gy + (i // cols) * cell + (cell - size) / 2, size, size)}'
                    f'color:{dim};">{icon_svg(icon, "currentColor", size, 1.8)}</div>'
                    for i in range(total))
    out = [f'<div id="{c.id("grid")}" style="{LAYER}">{icons}</div>']
    parts = {'grid': Part(c.id('grid'), (gx, gy, cols * cell, rows * cell), anim='grid', auto='with', n=total),
             'lit': Part(c.id('grid'), (gx, gy, cols * cell, rows * cell), anim='color', sfx='pop', auto='stagger',
                         ids=[c.id(f'i{i}') for i in range(lit)], to=PAL[tone], frm=dim)}
    if label:
        px = fit(label, bw - 80, 46, 32)
        ly = gy + rows * cell + 24
        out.append(f'<div id="{c.id("label")}" style="{ab(bx + 40, ly, bw - 80, px * 1.3)}font-size:{px}px;font-weight:700;'
                   f'text-align:center;white-space:nowrap;color:{tone_var(tone)};{c.h("label")}">{E(label)}</div>')
        lw = text_w(label, px)
        parts['label'] = Part(c.id('label'), (bx + bw / 2 - lw / 2, ly, lw, px * 1.3), kind='text', auto='stagger')
    return Built(''.join(out), parts, (gx, gy, cols * cell, rows * cell + lab_h), sfx='pop', card=False)


# ---------------------------------------------------------------------------------------------------------------- figure
def image_size(path):
    """(width, height) of a PNG or JPEG file, read from its header."""
    data = open(path, 'rb').read(65536)
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
    if data[:2] == b'\xff\xd8':
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            m, ln = data[i + 1], int.from_bytes(data[i + 2:i + 4], 'big')
            if m in (0xC0, 0xC1, 0xC2):
                return int.from_bytes(data[i + 7:i + 9], 'big'), int.from_bytes(data[i + 5:i + 7], 'big')
            i += 2 + ln
    raise ValueError(f'{path}: not a PNG or JPEG')


def b_figure(c, b, box):
    s = b.get('slots', {})
    bx, by, bw, bh = box
    side = s.get('side')
    src = s.get('src', '')
    try:
        iw, ih = image_size(os.path.join(c.root, src))
    except (OSError, ValueError):
        iw, ih = 16, 9
    cred = s.get('source')
    cred_h = 44 if cred else 0
    aw = bw - 40 - (500 if side else 0)
    ah = bh - 20 - cred_h
    k = min(aw / iw, ah / ih)
    w, h = iw * k, ih * k
    x = bx + 20 + (aw - w) / 2
    y = by + (bh - h - cred_h) / 2
    out = [f'<div id="{c.id("img")}" style="{ab(x, y, w, h)}{CARD}{LIFT}border-radius:10px;overflow:hidden;">'
           f'<img src="assets/figures/{E(os.path.basename(src))}" alt="" style="width:100%;height:100%;display:block;"></div>']
    parts = {'img': Part(c.id('img'), (x, y, w, h), kind='card', anim='wipe', auto='with')}
    if cred:
        out.append(f'<div style="{ab(x, y + h + 10, w, 36)}font-size:28px;font-weight:500;color:var(--ink2);white-space:nowrap;'
                   f'overflow:hidden;">{E(cred)}</div>')
    for i, m in enumerate(s.get('marks', [])):
        fx, fy, fw, fh = m['box']
        tone = m.get('tone', 'accent')
        rx, ry, rw, rh = x + fx * w, y + fy * h, fw * w, fh * h
        name = f'mark.{i}'
        lab = m.get('label', '')
        lw = text_w(lab, 32) + 36
        lx = min(max(rx + rw - lw, X0), X1 - lw)
        ly = ry - 58 if ry - 58 > Y0 else ry + rh + 10
        shape = 'border-radius:50%;' if m.get('shape') == 'ring' else 'border-radius:14px;'
        out.append(f'<div id="{c.id(name)}" style="{LAYER}{c.h(name)}"><div style="{ab(rx - 6, ry - 6, rw + 12, rh + 12)}{shape}'
                   f'border:6px solid {tone_var(tone)};"></div>'
                   + (f'<div style="{ab(lx, ly, lw, 48)}border-radius:24px;background:{tone_var(tone)};color:var(--card);font-size:32px;'
                      f'font-weight:700;line-height:48px;text-align:center;white-space:nowrap;">{E(lab)}</div>' if lab else '') + '</div>')
        parts[name] = Part(c.id(name), (rx, ry, rw, rh), group='marks', anim='pop', sfx='pop', auto='stagger')
    if side:
        sx = bx + bw - 480
        inner, _ = _card_inner(c, side, 460, min(bh - 40, 420), 34)
        sh = min(bh - 40, 420)
        out.append(f'<div id="{c.id("side")}" style="{ab(sx, by + (bh - sh) / 2, 460, sh)}{CARD}{LIFT}{border(side.get("tone"))}'
                   f'{c.h("side")}">{inner}</div>')
        parts['side'] = Part(c.id('side'), (sx, by + (bh - sh) / 2, 460, sh), kind='card', anim='fade', sfx='pop', auto='stagger')
    if s.get('pill'):
        _verdict(c, {'verdict': s['pill']}, x + w / 2, min(y + h + cred_h + 6, Y1 - 76), out, parts)
        parts['pill'] = parts.pop('verdict')
    return Built(''.join(out), parts, (x, y, w + (500 if side else 0), h + cred_h), sfx='pop', aliases={'mark': 'mark.'}, card=False)


# ------------------------------------------------------------------------------------------------------------- agent work
MONO = "font-family:'JetBrains Mono',ui-monospace,monospace;"


def agent_panel(box, width, height):
    bx, by, bw, bh = box
    w = min(bw - 20, width)
    x, y = bx + (bw - w) / 2, by + (bh - height) / 2
    panel = f'<div style="{ab(x, y, w, height)}{CARD}{LIFT}{border(None)}"></div>'
    return (x, y, w, height), panel


def agent_part(c, parts, name, box, inner, style='', group=None, **extra):
    parts[name] = Part(c.id(name), box, group=group, kind='item' if group else 'text',
                       anim='fade', sfx='tick', auto='stagger' if group else 'with',
                       tight_ring=group in ('lines', 'nodes', 'items', 'rows'), **extra)
    return f'<div id="{c.id(name)}" style="{ab(*box)}{style}{c.h(name)}">{inner}</div>'


def b_diff(c, b, box):
    s = b['slots']
    lines, caption = s['lines'], s.get('caption')
    header, footer = 80, 74 if caption else 14  # 74: the 56 px caption row plus room above the card's bottom edge
    row = min(88, (box[3] - 16 - header - footer) / len(lines))
    bounds, panel = agent_panel(box, 1480, header + len(lines) * row + footer)
    x, y, w, _ = bounds
    parts, out = {}, [panel]
    path = s['path']
    px = fit(path, w - 92, 38, cw=0.62)
    out.append(agent_part(c, parts, 'path', (x + 28, y + 10, w - 56, 60),
                          icon_svg('file', tone_var('main'), 34) + f'<span>{E(path)}</span>',
                          f'{MONO}display:flex;align-items:center;gap:16px;font-size:{px}px;font-weight:600;'))
    for i, line in enumerate(lines):
        mark, tone = {'add': ('+', 'right'), 'del': ('−', 'wrong'), 'ctx': ('', 'ink2')}[line.get('kind', 'ctx')]
        text = line['text']
        px = fit(text, w - 60, min(38, int(row - 7)), cw=0.62)
        inner = (f'<span style="flex:0 0 38px;text-align:center;color:{mix("ink", tone, .65)};">{mark}</span>'
                 f'<span style="white-space:pre;tab-size:2;">{E(text)}</span>')
        out.append(agent_part(c, parts, f'line.{i}', (x + 10, y + header + i * row, w - 20, row),
                              inner, f'{MONO}display:flex;align-items:center;font-size:{px}px;line-height:1.1;'
                              f'border-radius:6px;background:{mix(tone, "card", .14 if mark else .04)};', 'lines'))
    if caption:
        out.append(agent_part(c, parts, 'caption', (x + 28, y + header + len(lines) * row, w - 56, footer),
                              E(caption), 'font-size:30px;font-weight:600;line-height:56px;color:var(--ink2);'))
    return Built(''.join(out), parts, bounds)


CODE_PX, CODE_COL, CODE_ROW = 40, 24, 56  # JetBrains Mono is 0.6 em wide
CODE_TOKEN = re.compile(r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\w+|[^\w\s]''')
CODE_KEYWORDS = set(keyword.kwlist) | {'async', 'await', 'catch', 'const', 'function', 'let', 'new', 'null', 'throw', 'var'}


def code_lines(text):
    return text.rstrip('\r\n').expandtabs(4).splitlines() or ['']


def code_cols(text):
    return sum(0 if unicodedata.combining(ch) else 2 if unicodedata.east_asian_width(ch) in 'WF' else 1 for ch in text)


def code_tokens(lines):
    out = []
    for i, line in enumerate(lines):
        trimmed = line.lstrip()
        if trimmed.startswith(('# ', '// ')):
            out.append((trimmed, i, len(line) - len(trimmed)))
        else:
            out += [(m[0], i, code_cols(line[:m.start()])) for m in CODE_TOKEN.finditer(line)]
    return out


def b_code(c, b, box):
    s = b['slots']
    before, after = (code_lines(s[key]) for key in ('before', 'after'))
    old, new = map(code_tokens, (before, after))
    rows = max(len(before), len(after))
    col = max(code_cols(line) for line in before + after)
    meta = ' · '.join(s[k] for k in ('path', 'lang') if k in s)
    header = 76 if meta else 40
    height = header + rows * CODE_ROW + 36
    width = max(1080, col * CODE_COL + 88, code_cols(meta) * 18 + 88)
    bounds, panel = agent_panel(box, width, height)
    x, y, w, _ = bounds
    if height > box[3] - 16 or col * CODE_COL + 88 > w:
        raise ValueError(f'code does not fit at {CODE_PX} px (use a shorter excerpt for this box)')
    if code_cols(meta) * 16.8 + 88 > w:
        raise ValueError('code path and language do not fit (shorten the display path)')
    if meta:
        px = 30 if code_cols(meta) * 18 + 88 <= w else 28
        panel += (f'<div style="{ab(x + 44, y + 22)}{MONO}font-size:{px}px;color:var(--ink2);">{E(meta)}</div>'
                  f'<div style="{ab(x + 32, y + 65, w - 64, 2)}background:var(--rule);"></div>')

    # First match identical runs in order, then reuse leftover identical tokens for blocks that moved.
    a, z = ([t[0] for t in ts] for ts in (old, new))
    matcher = difflib.SequenceMatcher(None, a, z, autojunk=False)
    matched = {i + n: j + n for i, j, size in matcher.get_matching_blocks() for n in range(size)}
    used = set(matched.values())
    for i, token in enumerate(a):
        if i in matched:
            continue
        j = next((j for j, other in enumerate(z) if j not in used and token == other), None)
        if j is not None:
            matched[i] = j
            used.add(j)

    code_box = x + 44, y + header, w - 88, rows * CODE_ROW
    marks = set()
    for tag, _, _, j, end in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if tag != 'equal':
            marks.update(range(j, end) if end > j else [min(j, len(after) - 1)])
    changed = c.id('changed')
    lines = ''.join(f'<span style="{ab(0, i * CODE_ROW + 2, w - 64, CODE_ROW - 4)}border-radius:8px;'
                    f'background:{mix("right", "card", .16)};"></span>' for i in sorted(marks))
    band = f'<span id="{changed}" style="{ab(-12, 0)}opacity:0;">{lines}</span>'
    parts = {'code': Part(c.id('code'), code_box),
             'changed': Part(changed, (x + 32, y + header + min(marks, default=0) * CODE_ROW, w - 64,
                                       (max(marks, default=0) - min(marks, default=0) + 1) * CODE_ROW), anim='morph')}

    def token(i, t, added=False):
        text, row, col = t
        color = mix('main', 'ink', .7) if text in CODE_KEYWORDS else 'var(--ink2)' if text.startswith(('"', "'", '# ', '// ')) else 'var(--ink)'
        return (f'<span id="{c.id(f"token-{i}")}" style="{ab(col * CODE_COL, row * CODE_ROW)}color:{color};'
                f'{"opacity:0;" if added else ""}">{E(text)}</span>')

    motions, tokens = [], []
    for i, t in enumerate(old):
        tokens.append(token(i, t))
        if i not in matched:
            motions.append((c.id(f'token-{i}'), 'remove', 0, 0))
        else:
            _, row, col = new[matched[i]]
            dx, dy = (col - t[2]) * CODE_COL, (row - t[1]) * CODE_ROW
            if dx or dy:
                motions.append((c.id(f'token-{i}'), 'move', dx, dy))
    for j, t in enumerate(new):
        if j not in used:
            i = len(old) + j
            tokens.append(token(i, t, added=True))
            motions.append((c.id(f'token-{i}'), 'add', 0, 0))
    parts['changed'].extra['motions'] = motions
    # Keep exact snippet text for the source probe. The positioned spans are not in reading order after a move.
    snippets = f'data-ev-before="{E(s["before"])}" data-ev-after="{E(s["after"])}"'
    return Built(panel + f'<pre id="{c.id("code")}" {snippets} style="{ab(*code_box)}{MONO}font-size:{CODE_PX}px;'
                 f'line-height:{CODE_ROW}px;font-variant-ligatures:none;{c.h("code")}">{band}{"".join(tokens)}</pre>', parts, bounds)


def b_tree(c, b, box):
    items = b['slots']['items']
    row = min(82, (box[3] - 52) / len(items))
    bounds, panel = agent_panel(box, 1460, len(items) * row + 36)
    x, y, w, _ = bounds
    parts, out = {}, [panel]
    states = {'same': ('Unchanged', 'ink2'), 'added': ('Added', 'right'), 'changed': ('Changed', 'main'),
              'removed': ('Removed', 'wrong')}
    for i, it in enumerate(items):
        path, depth, note = it['path'], it.get('depth', 0), it.get('note')
        label, tone = states[it.get('state', 'same')]
        rx, rw = x + 20 + depth * 36, w - 40 - depth * 36
        icon = 'folder' if path.endswith('/') else 'file'
        px = fit(path, rw - (350 if note else 240), 36, cw=0.62)
        desc = (f'<span style="margin-left:auto;font-size:28px;color:var(--ink2);overflow-wrap:anywhere;">{E(note)}</span>'
                if note else '')
        status_margin = '' if note else 'margin-left:auto;'
        name = f'node.{i}'
        inner = (state_icon(c, name, icon, tone, 32, extra='flex:none;')
                 + f'<span style="{MONO}font-size:{px}px;font-weight:600;min-width:0;overflow-wrap:anywhere;">{E(path)}</span>'
                 + desc + state_label(c, name, label, 'Fixed', f'{status_margin}flex:0 0 144px;text-align:right;'
                                     f'font-weight:700;color:{mix("ink", tone, .65)};'))
        style = ('box-sizing:border-box;display:flex;align-items:center;gap:17px;padding:0 16px;'
                 f'font-size:28px;line-height:1.05;border-radius:10px;background:{mix(tone, "card", .09)};')
        out.append(agent_part(c, parts, name, (rx, y + 18 + i * row, rw, row - 4), inner, style, 'nodes',
                              fix='file' if icon == 'file' else None, icon=icon))
    return Built(''.join(out), parts, bounds)


def b_timeline(c, b, box):
    items = b['slots']['items']
    row = min(136, (box[3] - 56) / len(items))
    bounds, panel = agent_panel(box, 1310, len(items) * row + 32)
    x, y, w, _ = bounds
    parts, out = {}, [panel]
    kinds = {'commit': ('git-commit-horizontal', 'main'), 'decision': ('signpost', 'accent'),
             'test': ('flask-conical', 'right'), 'message': ('message-circle', 'ink2')}
    date_w = 222 if any(it.get('when') for it in items) else 0
    dot_x = date_w + (26 if date_w else 0)
    for i, it in enumerate(items):
        icon, tone = kinds[it.get('kind', 'commit')]
        when, title = it.get('when', ''), it['title']
        tpx = fit(title, w - 180 - dot_x, 58)
        connector = ''
        if i + 1 < len(items):
            name = f'item.{i}.spine'
            line = stroke_path(c.id(name), f'M 1.5 0 V {num(row)}', 'var(--rule)', 3)
            connector = (f'<svg viewBox="0 0 3 {num(row)}" style="position:absolute;left:{dot_x + 31}px;'
                         f'top:50%;height:100%;width:3px;" aria-hidden="true">{line}</svg>')
            parts[name] = Part(c.id(name), (x + 32 + dot_x + 31, y + (i + .5) * row, 3, row),
                               kind='line', anim='stroke', follows=f'item.{i}')
        tag = (f'<span style="flex:0 0 {date_w}px;text-align:right;overflow-wrap:anywhere;font-size:28px;font-weight:700;'
               f'color:{mix("ink", tone, .6)};">{E(when)}</span>' if date_w else '')
        inner = (connector + tag + '<span style="z-index:1;width:64px;height:64px;border-radius:50%;display:grid;place-items:center;'
                 f'background:{mix(tone, "card", .16)};flex:none;">{icon_svg(icon, mix("ink", tone, .25), 36)}</span>'
                 f'<span style="{SERIF}font-size:{tpx}px;font-weight:650;min-width:0;overflow-wrap:anywhere;">{E(title)}</span>')
        out.append(agent_part(c, parts, f'item.{i}', (x + 32, y + 16 + i * row, w - 64, row), inner,
                              'display:flex;align-items:center;gap:26px;line-height:1.04;', 'items'))
    return Built(''.join(out), parts, bounds)


def b_tests(c, b, box):
    s = b['slots']
    rows, label = s.get('rows', []), s.get('label')
    counts = [('total', 'Total', 'ink2'), ('passed', 'Passed', 'right')]
    if 'failed' in s:
        counts.append(('failed', 'Failed', 'wrong'))
    nrows = math.ceil(len(rows) / 2)
    label_h, row_h = 56 if label else 0, 76
    grid_h = min(240, box[3] - 72 - label_h - row_h * nrows)
    bounds, panel = agent_panel(box, 1460, 48 + label_h + grid_h + row_h * nrows)
    x, y, w, _ = bounds
    parts, out = {}, [panel]
    if label:
        out.append(agent_part(c, parts, 'label', (x + 30, y + 18, w - 60, label_h), E(label),
                              'font-size:36px;font-weight:700;color:var(--ink2);'))
    gy = y + 24 + label_h
    grid = []
    for key, title, tone in counts:
        count = f'{s[key]:,}'
        if key == 'failed' and s[key] == 0:
            tone = 'ink2'
        px = fit(count, (w - 60) / len(counts) - 44, min(128, grid_h - 54), 40, CW_NUM)
        grid.append(f'<div style="flex:1;display:grid;place-content:center;text-align:center;line-height:1.03;'
                    f'border-radius:16px;background:{mix(tone, "card", .12)};color:{mix("ink", tone, .75)};">'
                    f'<strong style="{SERIF}font-size:{px}px;">{E(count)}</strong>'
                    f'<span style="font-size:32px;font-weight:700;">{title}</span></div>')
    out.append(agent_part(c, parts, 'grid', (x + 30, gy, w - 60, grid_h), ''.join(grid), 'display:flex;gap:16px;'))
    states = {'pass': ('check', 'Pass', 'right'), 'fail': ('x', 'Fail', 'wrong'), 'skip': ('minus', 'Skip', 'ink2')}
    rw = (w - 76) / 2
    for i, entry in enumerate(rows):
        icon, state, tone = states[entry.get('state', 'pass')]
        rx, ry = x + 30 + i % 2 * (rw + 16), gy + grid_h + 12 + i // 2 * row_h
        name = f'row.{i}'
        inner = (state_icon(c, name, icon, tone, 32, extra='flex:none;')
                 + f'<span style="min-width:0;overflow-wrap:anywhere;">{E(entry["name"])}</span>'
                 + state_label(c, name, state, 'Pass', f'margin-left:auto;color:{mix("ink", tone, .65)};font-weight:750;'))
        out.append(agent_part(c, parts, name, (rx, ry, rw, row_h - 10), inner,
                              'box-sizing:border-box;display:flex;align-items:center;gap:12px;padding:0 15px;'
                              'font-size:28px;line-height:1.03;border-top:2px solid var(--rule);', 'rows',
                              fix='test' if icon == 'x' else None, icon=icon))
    return Built(''.join(out), parts, bounds)


def b_message(c, b, box):
    bx, by, bw, bh = box
    items = b['slots']['items']
    w, gap = min(bw - 72, 1160), 24
    rh = min(164, (bh - 20 - gap * (len(items) - 1)) / len(items))
    h = rh * len(items) + gap * (len(items) - 1)
    y = by + (bh - h) / 2
    parts, out = {}, []
    for i, it in enumerate(items):
        user = it.get('who', 'agent') == 'user'
        who, tone, side = ('You', 'ink2', 'right') if user else ('Agent', 'main', 'left')
        x = bx + bw - w - 12 if user else bx + 12
        if len(items) == 1:
            x = bx + (bw - w) / 2
        text = it['text']
        px = fit(text, w - 204, 44, lines=max(1, int((rh - 16) / 42)))
        inner = (f'<span style="flex:0 0 106px;text-align:center;border-radius:24px;padding:8px 0;'
                 f'background:{mix(tone, "card", .17)};color:{mix("ink", tone, .7)};font-size:28px;font-weight:750;">{who}</span>'
                 f'<span style="min-width:0;overflow-wrap:anywhere;font-size:{px}px;line-height:1.1;font-weight:600;">{E(text)}</span>')
        style = (f'{CARD}{LIFT}border:2px solid var(--rule);border-{side}:6px solid {tone_var(tone)};'
                 'display:flex;align-items:center;gap:24px;padding:8px 30px;')
        out.append(agent_part(c, parts, f'bubble.{i}', (x, y + i * (rh + gap), w, rh), inner, style, 'bubbles'))
    left = min(p.box[0] for p in parts.values())
    right = max(p.box[0] + p.box[2] for p in parts.values())
    return Built(''.join(out), parts, (left, y, right - left, h), card=False)


# ------------------------------------------------------------------------------------------------------------------ html
def b_html(c, b, box):
    """The escape hatch: a fragment written for this beat only, placed in the box (its own coordinates start at the box's
    top left). Parts are the fragment's ids, named with or without the scene prefix."""
    bx, by, bw, bh = box
    frag = b.get('html', '')
    parts = {}
    for i in re.findall(r'\bid="([^"]+)"', frag):
        short = i[len(c.scene) + 1:] if i.startswith(c.scene + '-') else i
        parts[short] = Part(i, (bx, by, bw, bh), anim='fade', sfx='pop', auto='with')
    return Built(f'<div id="{c.id("box")}" style="{ab(bx, by, bw, bh)}">{frag}</div>', parts, (bx, by, bw, bh), sfx='pop', card=False)


TEXT = lambda n, req=False: {'type': 'text', 'max': n, 'required': req}
ICON = {'type': 'icon'}
TONE = {'type': 'tone'}
AT = {'type': 'anchor'}
NUMBER = {'type': 'number'}


def enum(*values):
    return {'type': 'enum', 'values': values}


def items(low, high, **fields):
    return {'type': 'items', 'min': low, 'max': high, 'required': low > 0, 'of': fields}


def whole(low, high=None, required=False):
    return {'type': 'integer', 'min': low, 'max': high, 'required': required}


CARDSPEC = {'icon': ICON, 'title': TEXT(40, True), 'text': TEXT(80), 'tone': TONE, 'label': TEXT(24)}

# template: (builder, variants (first is the default), slots, part names a spec may use besides numbered items)
TEMPLATES = {
    'number': (b_number, ('plain', 'delta'), {
        'value': TEXT(12, True), 'caption': TEXT(48), 'over': TEXT(40), 'icon': ICON, 'tone': TONE,
        'count_up': {'type': 'bool'}, 'start': TEXT(12), 'delta': TEXT(32)}, ('card', 'value', 'caption', 'over', 'icon', 'delta')),
    'bars': (b_bars, ('grouped', 'stacked'), {
        'mode': {'type': 'enum', 'values': ('grouped', 'stacked')}, 'unit': TEXT(4), 'max': NUMBER, 'title': TEXT(56),
        'items': {'type': 'items', 'min': 1, 'max': 6, 'of': {'label': TEXT(28, True), 'value': dict(NUMBER, required=True),
                                                             'display': TEXT(12), 'tone': TONE, 'at': AT}}}, ('title',)),
    'cards': (b_cards, ('row',), {
        'verdict': TEXT(44), 'verdict_tone': TONE,
        'items': {'type': 'items', 'min': 1, 'max': 5, 'of': {'icon': ICON, 'title': TEXT(32, True), 'text': TEXT(90),
                                                             'tone': TONE, 'at': AT, 'takeaway': {'type': 'bool'}}}}, ('verdict',)),
    'list': (b_list, ('plain',), {
        'title': TEXT(48), 'numbered': {'type': 'bool'},
        'items': {'type': 'items', 'min': 1, 'max': 6, 'of': {'text': TEXT(52, True), 'icon': ICON, 'tone': TONE, 'at': AT}}},
        ('title', 'sheet')),
    'table': (b_table, ('plain',), {
        'title': TEXT(48),
        'columns': {'type': 'texts', 'required': True, 'least': 1, 'most': 4, 'max': 24},
        'rows': items(1, 5, cells={'type': 'texts', 'required': True, 'most': 4, 'max': 40}, at=AT),
        'highlight': {'type': 'card', 'required': True, 'of': {
            'row': whole(0, required=True), 'column': whole(0, required=True), 'tone': TONE}}},
        ('title', 'sheet', 'highlight', 'row.N', 'cell.row.column')),
    'recap': (b_recap, ('plain',), {'text': TEXT(90, True), 'highlight': TEXT(60), 'icon': ICON, 'tone': TONE},
              ('card', 'highlight')),
    'split': (b_split, ('versus', 'shift', 'myth_fact', 'before_after'), {
        'left': {'type': 'card', 'of': CARDSPEC, 'required': True}, 'right': {'type': 'card', 'of': CARDSPEC, 'required': True},
        'strike': {'type': 'bool'}}, ('left', 'right', 'mid', 'left.strike')),
    'scale': (b_scale, ('range', 'dial', 'dates'), {
        'title': TEXT(56), 'ends': {'type': 'numbers', 'len': 2}, 'ends_labels': {'type': 'texts', 'len': 2, 'max': 16},
        'needle': NUMBER,
        'band': {'type': 'card', 'of': {'from': dict(NUMBER, required=True), 'to': dict(NUMBER, required=True),
                                        'label': TEXT(28), 'tone': TONE}},
        'move': {'type': 'card', 'of': {'to': dict(NUMBER, required=True), 'label': TEXT(30), 'at': AT}},
        'marks': {'type': 'items', 'min': 1, 'max': 6, 'of': {'value': NUMBER, 'label': TEXT(30, True), 'date': TEXT(16),
                                                             'tone': TONE, 'at': AT}}},
        ('band', 'needle', 'move', 'title', 'axis')),
    'flow': (b_flow, ('chain', 'fork', 'cycle'), {
        'nodes': {'type': 'items', 'min': 2, 'max': 5, 'of': {'title': TEXT(26, True), 'text': TEXT(44), 'icon': ICON,
                                                             'tone': TONE, 'at': AT}},
        'edges': {'type': 'items', 'min': 1, 'max': 8, 'of': {'from': dict(NUMBER, required=True), 'to': dict(NUMBER, required=True),
                                                             'label': TEXT(20), 'at': AT}}}, ()),
    'figure': (b_figure, ('plain',), {
        'src': TEXT(200, True), 'source': TEXT(70), 'pill': TEXT(40), 'side': {'type': 'card', 'of': CARDSPEC},
        'marks': {'type': 'items', 'min': 1, 'max': 5, 'of': {'box': {'type': 'numbers', 'len': 4, 'required': True},
                                                             'shape': {'type': 'enum', 'values': ('box', 'ring')},
                                                             'label': TEXT(24), 'tone': TONE, 'at': AT}}},
        ('img', 'side', 'pill')),
    'quote': (b_quote, ('plain',), {'text': TEXT(160, True), 'who': TEXT(40), 'highlight': TEXT(80), 'tone': TONE},
              ('card', 'text', 'who', 'highlight', 'mark')),
    'balance': (b_balance, ('plain',), {
        'left': {'type': 'card', 'of': {'label': TEXT(24, True), 'items': {'type': 'texts', 'max': 26, 'most': 3}, 'tone': TONE},
                 'required': True},
        'right': {'type': 'card', 'of': {'label': TEXT(24, True), 'items': {'type': 'texts', 'max': 26, 'most': 3}, 'tone': TONE},
                  'required': True},
        'tip': {'type': 'enum', 'values': ('left', 'right', 'level')}}, ('left', 'right', 'tip')),
    'icon_grid': (b_icon_grid, ('plain',), {
        'total': dict(NUMBER, required=True), 'lit': dict(NUMBER, required=True), 'icon': dict(ICON, required=True),
        'label': TEXT(48), 'tone': TONE}, ('grid', 'lit', 'label')),
    'diff': (b_diff, ('plain',), {
        'path': TEXT(60, True), 'lines': items(1, 10, kind=enum('add', 'del', 'ctx'), text=TEXT(64, True), at=AT),
        'caption': TEXT(48)}, ('path', 'caption')),
    'code': (b_code, ('plain',), {'before': {'type': 'code', 'required': True}, 'after': {'type': 'code', 'required': True},
                                 'path': TEXT(60), 'lang': TEXT(20)}, ('code', 'changed')),
    'tree': (b_tree, ('plain',), {
        'items': items(1, 8, path=TEXT(48, True), depth=whole(0, 3), state=enum('added', 'changed', 'removed', 'same'),
                       note=TEXT(24), at=AT)}, ()),
    'timeline': (b_timeline, ('plain',), {
        'items': items(2, 6, when=TEXT(16), title=TEXT(40, True), kind=enum('commit', 'decision', 'test', 'message'),
                       at=AT)}, ()),
    'tests': (b_tests, ('plain',), {
        'total': whole(0, required=True), 'passed': whole(0, required=True), 'failed': whole(0), 'label': TEXT(48),
        'rows': items(0, 6, name=TEXT(40, True), state=enum('pass', 'fail', 'skip'), at=AT)}, ('grid', 'label')),
    'message': (b_message, ('plain',), {'items': items(1, 4, who=enum('user', 'agent'), text=TEXT(120, True), at=AT)}, ()),
    'html': (b_html, ('plain',), {}, ()),
    'none': (None, ('plain',), {}, ()),
}
# item lists a spec names by index ('0', 'item.0', 'node.1') and their slot name
ITEM_SLOTS = {'bars': ('items', ''), 'cards': ('items', ''), 'list': ('items', ''), 'scale': ('marks', 'mark.'),
              'flow': ('nodes', 'node.'), 'figure': ('marks', 'mark.'), 'diff': ('lines', 'line.'),
              'tree': ('items', 'node.'), 'timeline': ('items', 'item.'), 'tests': ('rows', 'row.'),
              'message': ('items', 'bubble.'), 'table': ('rows', 'row.')}
