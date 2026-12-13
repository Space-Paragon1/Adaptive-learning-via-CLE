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
