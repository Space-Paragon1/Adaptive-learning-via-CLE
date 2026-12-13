import { Telemetry } from '../components/Telemetry';

describe('Telemetry', () => {
  it('constructor sets sessionId', () => {
    const t = new Telemetry('sess-123');
    expect(t.sessionId).toBe('sess-123');
  });

  it('buffer accumulates events via .log()', () => {
    const t = new Telemetry('sess-456');
    expect(t.buffer.length).toBe(0);

    t.log('compile_error', { problem_id: 'sum_two', mode: 'local' });
    t.log('run_code', { problem_id: 'sum_two', code_len: 3, mode: 'local' });
    t.log('hint_open', { hint_id: 'h1' });

    expect(t.buffer.length).toBe(3);
    expect(t.buffer[0].name).toBe('compile_error');
    expect(t.buffer[0].payload).toEqual({ problem_id: 'sum_two', mode: 'local' });
    expect(t.buffer[1].name).toBe('run_code');
    expect(t.buffer[2].name).toBe('hint_open');

    // Each event should have a ts_ms timestamp
    for (const evt of t.buffer) {
      expect(typeof evt.ts_ms).toBe('number');
      expect(evt.ts_ms).toBeGreaterThan(0);
    }
  });
});
