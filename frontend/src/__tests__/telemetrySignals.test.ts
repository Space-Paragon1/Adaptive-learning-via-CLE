import { ActivityTracker, IDLE_MS, errorTypeOf, summarizeKeystrokes } from '../lib/telemetrySignals';

describe('summarizeKeystrokes', () => {
  it('computes inter-key interval stats', () => {
    const s = summarizeKeystrokes([0, 100, 300, 600, 3600], null, 5, 1);
    // intervals: 100, 200, 300, 3000
    expect(s.iki_count).toBe(4);
    expect(s.iki_mean_ms).toBe(900);
    expect(s.pause_mean_ms).toBe(900);
    expect(s.iki_median_ms).toBe(250);
    expect(s.iki_max_ms).toBe(3000);
    expect(s.long_pauses).toBe(1);
    expect(s.chars_typed).toBe(5);
    expect(s.deletes).toBe(1);
  });

  it('counts the gap across a batch boundary once', () => {
    expect(summarizeKeystrokes([1000], 800, 1, 0).iki_count).toBe(1);
    expect(summarizeKeystrokes([1000], null, 1, 0).iki_count).toBe(0);
  });

  it('leaves idle gaps out', () => {
    const s = summarizeKeystrokes([IDLE_MS + 10, IDLE_MS + 110], 0, 2, 0);
    expect(s.iki_count).toBe(1);
    expect(s.iki_max_ms).toBe(100);
  });

  it('is all zeros for a single edit', () => {
    const s = summarizeKeystrokes([5], null, 1, 0);
    expect([s.iki_mean_ms, s.iki_median_ms, s.iki_p90_ms, s.iki_max_ms]).toEqual([0, 0, 0, 0]);
  });
});

describe('errorTypeOf', () => {
  it.each([
    ['TypeError: x is not a function', 'TypeError'],
    ['Test 2: RangeError: Maximum call stack size exceeded', 'RangeError'],
    ["SyntaxError: Unexpected token '}'", 'SyntaxError'],
    ['Timeout: code took too long', undefined],
    [undefined, undefined],
  ])('%s -> %s', (msg, expected) => {
    expect(errorTypeOf(msg)).toBe(expected);
  });

  it('never returns message text', () => {
    expect(errorTypeOf('ReferenceError: secretVariable is not defined')).toBe('ReferenceError');
  });
});

describe('ActivityTracker', () => {
  function setup() {
    const idle: number[] = [];
    const vis: [string, number | undefined][] = [];
    const t = new ActivityTracker(0, { idle: (d) => idle.push(d), visibility: (s, h) => vis.push([s, h]) });
    return { t, idle, vis };
  }

  it('reports idle time when activity resumes after the threshold', () => {
    const { t, idle } = setup();
    t.activity(1_000);
    t.activity(1_000 + IDLE_MS - 1);
    expect(idle).toEqual([]);
    t.activity(1_000 + IDLE_MS - 1 + 45_000);
    expect(idle).toEqual([45_000]);
  });

  it('reports tab switches with hidden time, not as idle', () => {
    const { t, idle, vis } = setup();
    t.hidden(5_000);
    t.hidden(6_000); // duplicate events are ignored
    t.visible(125_000);
    t.activity(126_000);
    expect(vis).toEqual([['hidden', undefined], ['visible', 120_000]]);
    expect(idle).toEqual([]);
  });

  it('reports idle time before the tab was hidden', () => {
    const { t, idle } = setup();
    t.hidden(40_000);
    expect(idle).toEqual([40_000]);
  });
});

import { MAX_CHAR_CELLS, REREAD_MIN_MS, RereadTracker, editDistance } from '../lib/telemetrySignals';

describe('editDistance', () => {
  it.each([
    ['', '', 0],
    ['abc', 'abc', 0],
    ['kitten', 'sitting', 3],
    ['function f() {}', 'function f() { return 1; }', 11],
    ['', 'abc', 3],
  ])('%j -> %j = %i', (a, b, d) => {
    expect(editDistance(a, b)).toBe(d);
    expect(editDistance(b, a)).toBe(d);
  });

  it('falls back to lines for long code, still bounded and sensible', () => {
    const lines = Array.from({ length: 400 }, (_, i) => `const v${i} = ${i} * 2; // line ${i}`);
    const a = lines.join('\n');
    const b = [...lines.slice(0, 200), 'const inserted = 1;', ...lines.slice(200)].join('\n');
    const c = lines.map((l, i) => (i % 2 ? l + ' x' : l)).join('\n');
    expect(a.length * c.length).toBeGreaterThan(MAX_CHAR_CELLS);
    expect(editDistance(a, b)).toBe('const inserted = 1;\n'.length);
    const t0 = Date.now();
    expect(editDistance(a, c)).toBeGreaterThan(0);
    expect(Date.now() - t0).toBeLessThan(1000);
  });
});

describe('RereadTracker', () => {
  function setup() {
    const out: [string, number | undefined][] = [];
    const t = new RereadTracker((via, dwell) => out.push([via, dwell]));
    return { t, out };
  }

  it('counts pointer dwell only after coding started and long enough', () => {
    const { t, out } = setup();
    t.pointerEnter(0);
    t.pointerLeave(5_000); // before the first keystroke: first read, not a re-read
    t.start();
    t.pointerEnter(10_000);
    t.pointerLeave(10_000 + REREAD_MIN_MS - 1); // a pass-over
    t.pointerEnter(20_000);
    t.pointerLeave(23_000);
    expect(out).toEqual([['pointer', 3_000]]);
  });

  it('counts scrolling the text back into view', () => {
    const { t, out } = setup();
    t.start();
    t.visibility(1);
    t.visibility(0.1);
    t.visibility(0.3); // partly back: not yet
    t.visibility(0.8);
    t.visibility(0.9); // still in view: no second event
    expect(out).toEqual([['scroll', undefined]]);
  });

  it('starts over for a new problem', () => {
    const { t, out } = setup();
    t.start();
    t.reset();
    t.pointerEnter(0);
    t.pointerLeave(5_000);
    expect(out).toEqual([]);
  });
});
