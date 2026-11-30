// All picture updates are timeline properties, including during a seek with callbacks suppressed.
EV.count = function (tl, selector, from, to, format, final, at, duration) {
  const el = document.querySelector(selector);
  const [prefix, suffix, decimals, grouped, padded, clock, plus] = format;
  const render = p => {
    if (p >= 1) return final;
    const value = from + (to - from) * p;
    if (clock) {
      const seconds = Math.max(0, Math.round(value));
      return Math.floor(seconds / 60) + clock + String(seconds % 60).padStart(padded, '0') + suffix;
    }
    let [whole, fraction] = Math.abs(value).toFixed(decimals).split('.');
    whole = whole.padStart(padded, '0');
    if (grouped) whole = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    const sign = value < 0 ? (plus === '−' ? plus : '-') : (plus === '+' ? plus : '');
    return prefix + sign + whole + (decimals ? '.' + fraction : '') + suffix;
  };
  let progress = 0;
  const initial = render(0);
  const pad = el.parentElement?.querySelector('[data-ev-counter-pad]');
  if (pad) {
    // Reserve the widest formatted value even when counting down or borrowing seconds.
    const max = Math.max(from, to);
    const widestClock = clock && max - Math.min(from, to) > 1
      ? Math.floor(max / 60) + clock + '59' + suffix : '';
    pad.textContent = [pad.textContent, initial, final, widestClock]
      .reduce((a, b) => b.length > a.length ? b : a);
  }
  el.textContent = initial;
  const counter = {
    get progress() { return progress; },
    set progress(p) {
      progress = p;
      const text = render(p);
      if (el.textContent !== text) el.textContent = text;
    }
  };
  tl.to(counter, {progress: 1, duration, ease: 'power2.out'}, at);
};

EV.spoken = function (id, line, word) {
  const voice = EV.words[id]?.[line];
  return voice?.words[word]?.[1] ?? voice?.end ?? END(id, 0);
};

// Plan after every authored tween (including headline, transitions and marks) is on the
// scene timeline. A separate transform layer lets the original transitions keep their geometry.
EV.idlePush = function (tl, end, focus) {
  focus.sort((a, b) => a[0] - b[0]);
  const busy = tl.getChildren(false, true, true)
    .map(tween => [tween.startTime(), tween.endTime()])
    .concat(focus.map(([at]) => [at, at]), [[end, end]])
    .sort((a, b) => a[0] - b[0]);
  let cursor = 0, active = -1;
  const moved = new Set();
  for (const [start, stop] of busy) {
    const cut = Math.min(start, end);
    while (active + 1 < focus.length && focus[active + 1][0] <= cursor) {
      const prev = focus[active]?.[1];
      const [at, target, origin, match] = focus[++active];
      if (match && moved.has(prev)) {
        tl.set(target, {scale: 1.03, transformOrigin: origin}, at);
        moved.add(target);
      }
    }
    if (active >= 0 && cut - cursor > 3) {
      const [, target, origin] = focus[active];
      if (target) {
        const reset = moved.has(target) ? 0.25 : 0;
        if (reset) tl.to(target, {scale: 1, duration: reset, ease: 'none'}, cursor);
        tl.fromTo(target, {scale: 1}, {scale: 1.03, transformOrigin: origin,
          duration: cut - cursor - reset, ease: 'none', immediateRender: false, id: 'ev-idle-push'}, cursor + reset);
        moved.add(target);
      }
    }
    if (start >= end) break;
    cursor = Math.max(cursor, stop);
  }
};
