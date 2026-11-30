import re

import pytest

import spec_build


def plan_for(*beats, say='First then the final words clearly'):
    nar = {'scenes': [{'id': 'scene', 'lines': [{'say': say}]}]}
    words = {'scene': [{'start': 1, 'end': 8, 'words': [[w, i+1, i+1.5] for i, w in enumerate(say.split())]}]}
    return spec_build.Plan({'beats': beats}, nar, 'scene', words)


def test_numbers_roll_by_default_and_keep_the_original_format():
    plan = plan_for({'template': 'number', 'slots': {'value': '1m 55s'}},
                    {'template': 'number', 'at': 'final', 'slots': {'value': '19m 55s'}})
    markup, _, js, _ = plan.write()
    assert 'font-variant-numeric:tabular-nums' in ''.join(markup)
    assert 'data-ev-counter-pad' in ''.join(markup) and 'contain:inline-size' in ''.join(markup)
    assert re.search(r'EV\.count\(tl, "#scene-b1-value-v0", 115\.0, 1195, .*"19m 55s"', '\n'.join(js))
    assert '["", "s", 0, false, 2, "m ", ""]' in '\n'.join(js)


@pytest.mark.parametrize(('template', 'slots', 'stroke'), [
    ('flow', {'nodes': [{'title': 'First'}, {'title': 'Final', 'at': 'final'}]}, 'edge-0-path'),
    ('timeline', {'items': [{'title': 'First'}, {'title': 'Then'}]}, 'item-0-spine'),
    ('scale', {'ends': [0, 5], 'marks': [{'value': 5, 'label': '5'}]}, 'axis'),
])
def test_lines_draw_on(template, slots, stroke):
    plan = plan_for({'template': template, 'slots': slots})
    _, _, js, _ = plan.write()
    assert re.search(rf'tl\.to\("#scene-b0-{stroke}", \{{strokeDashoffset: 0', '\n'.join(js))
    if template == 'flow':
        assert sum(line.count('motionPath:') for line in js) == 1
        assert "WORD('scene', 'final', 0)" in '\n'.join(js)


@pytest.mark.parametrize(('template', 'slots', 'parts'), [
    ('list', {'items': [{'text': 'One', 'at': 'final'}, {'text': 'Two'}, {'text': 'Three', 'at': 'words'}]}, ['0', '1', '2']),
    ('table', {'columns': ['Name'], 'rows': [{'cells': ['One'], 'at': 'final'}, {'cells': ['Two']}, {'cells': ['Three'], 'at': 'words'}],
               'highlight': {'row': 0, 'column': 0}}, ['row.0', 'row.1', 'row.2']),
    ('tree', {'items': [{'path': 'one/', 'at': 'final'}, {'path': 'two'}, {'path': 'three', 'at': 'words'}]},
     ['node.0', 'node.1', 'node.2']),
])
def test_row_timing_stays_in_display_order(template, slots, parts):
    plan = plan_for({'template': template, 'slots': slots})
    _, _, js, _ = plan.write()
    out = '\n'.join(js)
    times = [re.search(rf'tl\.fromTo\("#scene-b0-{part.replace(".", "-")}".*?, (row\d+)\);', out)[1] for part in parts]
    assert times == ['row0', 'row1', 'row2']
    assert 'row0 = ' in out and "WORD('scene', 'final', 0)" in out
    assert 'row1 = row0 + 0.12' in out
    assert 'row2 = Math.max(row1 + 0.12,' in out and "WORD('scene', 'words', 0)" in out


def test_verdict_reveals_use_ordered_spoken_times():
    plan = plan_for({'template': 'recap', 'slots': {'text': 'The final words', 'highlight': 'final words'}})
    markup, _, js, _ = plan.write()
    assert ''.join(markup).count('opacity:0;">') >= 3
    out = '\n'.join(js)
    for i, word_index in enumerate((2, 3, 4)):
        assert f'tl.set("#scene-b0-word-{i}", {{opacity: 1}}, Math.max(' in out
        assert f'EV.spoken("scene", 0, {word_index})' in out


@pytest.mark.parametrize(('template', 'slots', 'target', 'want'), [
    ('cards', {'items': [{'title': 'Failed', 'icon': 'x', 'tone': 'wrong'}]}, '0', ('new-icon', 'borderColor')),
    ('table', {'columns': ['Name'], 'rows': [{'cells': ['One']}], 'highlight': {'row': 0, 'column': 0, 'tone': 'wrong'}},
     'cell.0.0', ('boxShadow', 'highlight')),
    ('tests', {'total': 1, 'passed': 0, 'rows': [{'name': 'Example test', 'state': 'fail'}]}, 'row.0', ('new-icon', 'new-state')),
    ('tree', {'items': [{'path': 'sample.txt', 'state': 'changed'}]}, 'node.0', ('new-icon', 'backgroundColor')),
])
def test_fixed_states_need_an_explicit_change(template, slots, target, want):
    normal = {'template': template, 'slots': slots}
    markup, _, js, _ = plan_for(normal).write()
    assert '-new-icon' not in ''.join(markup)
    fixed = {**normal, 'emphasis': [{'do': 'fixed', 'at': 'final', 'target': target}]}
    _, _, js, _ = plan_for(fixed).write()
    out = '\n'.join(js)
    assert all(w in out for w in want)
    assert "WORD('scene', 'final', 0)" in out


def test_scale_move_rolls_its_numeric_label_and_grows_band():
    plan = plan_for({'template': 'scale', 'slots': {
        'marks': [{'value': 120, 'label': '120 s'}], 'ends': [0, 1200],
        'band': {'from': 0, 'to': 120, 'label': '120 s'},
        'move': {'at': 'final', 'to': 1200, 'label': '1200 s'},
    }})
    markup, _, js, _ = plan.write()
    assert 'id="scene-b0-mark-0-v1"' in ''.join(markup)
    assert re.search(r'data-ev-counter-pad[^>]*>1200 s</span>', ''.join(markup))
    assert 'EV.count(tl, "#scene-b0-mark-0-v1", 120.0, 1200.0' in '\n'.join(js)
    assert 'tl.fromTo("#scene-b0-band-fill", {scaleX: 0}' in '\n'.join(js)


def test_runtime_timing_and_seek_contract():
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which('node')
    if not node:
        pytest.skip('Node is required by HyperFrames')
    helper = Path(__file__).resolve().parents[1] / 'templates/hf/spec-motion.js'
    subprocess.run([node, '-e', r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const pad = {};
const label = {parentElement: {querySelector: () => pad}};
global.EV = {words: {scene: [{end: 4, words: [['the', 1], ['end', 2.2]]}]}};
global.document = {querySelector: () => label};
vm.runInThisContext(fs.readFileSync(process.argv[1], 'utf8'));

const count = (from, to, format, final, mid, initial) => {
  let seek;
  const tl = {to(target, vars) {
    assert.equal(vars.onUpdate, undefined);
    // Exercise the timeline property directly, including callback-suppressed seeks.
    seek = progress => target.progress = progress;
  }};
  pad.textContent = final;
  EV.count(tl, '#value', from, to, format, final, 2, 0.9);
  assert.equal(label.textContent, initial);
  seek(1);
  assert.equal(label.textContent, final);
  seek(0.5);
  assert.equal(label.textContent, mid);
  seek(0);
  assert.equal(label.textContent, initial);
};
count(115, 1195, ['', 's', 0, false, 1, 'm ', ''], '19m 55s', '10m 55s', '1m 55s');
count(120, 1200, ['', '', 0, false, 1, '', ''], '1200', '660', '120');
count(1200, 120, ['', '', 0, false, 1, '', ''], '120', '660', '1200');
assert.equal(pad.textContent, '1200');
count(0, 1200.5, ['$', ' ', 2, true, 1, '', ''], '$1,200.50 ', '$600.25 ', '$0.00 ');
assert.equal(EV.spoken('scene', 0, 1), 2.2);
assert.equal(EV.spoken('scene', 0, 3), 4);

const busy = [[0, 1], [4, 4.5], [9, 9.6], [10, 10.5], [15, 15.6]];
const pushes = [];
const resets = [];
const tl = {
  getChildren: () => busy.map(([a, b]) => ({startTime: () => a, endTime: () => b})),
  fromTo: (target, from, vars, at) => pushes.push([target, from.scale, vars.scale, vars.ease, at, at + vars.duration]),
  to: (target, vars, at) => resets.push([target, vars.scale, at, at + vars.duration])
};
EV.idlePush(tl, 18.5, [[0, '#old', '960px 540px'], [10, '#new', '960px 540px']]);
assert.deepEqual(pushes, [
  ['#old', 1, 1.03, 'none', 4.5, 9],
  ['#new', 1, 1.03, 'none', 10.5, 15],
]);
assert.deepEqual(resets, []);
const joins = [];
tl.set = (target, vars, at) => joins.push([target, vars.scale, at]);
EV.idlePush(tl, 18.5, [[0, '#old', '960px 540px'], [10, '#new', '960px 540px', true]]);
assert.deepEqual(joins, [['#new', 1.03, 10]]);
""", str(helper)], check=True)


def test_matched_tables_do_not_inherit_hidden_row_styles():
    old = {'columns': ['Name'], 'rows': [{'cells': ['First']}, {'cells': ['Expected']}],
           'highlight': {'row': 1, 'column': 0}}
    new = {**old, 'rows': [{'cells': ['First']}, {'cells': ['Actual']}]}
    plan = plan_for({'template': 'table', 'slots': old},
                    {'template': 'table', 'slots': new, 'exit_prev': 'match', 'at': 'final'})
    markup, _, _, _ = plan.write()
    rows = re.findall(r'<tr id="scene-b[01]-row-\d+" style="([^"]+)"', ''.join(markup))
    assert len(rows) == 4
    assert all('opacity' not in style for style in rows)
