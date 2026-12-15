import { askBody, askTutor, failureText, rateReply, segments } from '../lib/aiTutor';
import { API_BASE, ApiError } from '../lib/api';

const mockFetch = jest.fn();
(globalThis as unknown as { fetch: jest.Mock }).fetch = mockFetch;

beforeEach(() => mockFetch.mockReset());

describe('askBody', () => {
  it('trims the question, joins and caps errors, and defaults more to false', () => {
    const b = askBody({
      sessionId: 's', problemId: 'p', kind: 'explain', code: 'x',
      errors: ['TypeError: a', '', 'line 2'], question: '  why?  ',
    });
    expect(b).toEqual({
      session_id: 's', problem_id: 'p', kind: 'explain', code: 'x',
      error: 'TypeError: a\nline 2', question: 'why?', more: false,
    });
  });

  it('sends null for an empty question or no errors, and caps long input', () => {
    const b = askBody({
      sessionId: 's', problemId: 'p', kind: 'hint', code: 'c'.repeat(30000),
      errors: ['e'.repeat(5000)], question: '   ', more: true,
    });
    expect(b.question).toBeNull();
    expect(b.error).toHaveLength(4000);
    expect(b.code).toHaveLength(20000);
    expect(b.more).toBe(true);
    expect(askBody({ sessionId: 's', problemId: 'p', kind: 'hint', code: '' }).error).toBeNull();
    expect(askBody({ sessionId: 's', problemId: 'p', kind: 'hint', code: '', question: 'q'.repeat(900) })
      .question).toHaveLength(500);
  });
});

describe('API calls', () => {
  it('posts to /tutor/ask and the rating endpoint', async () => {
    const reply = { response_id: 7, message: 'Try `return`.', level: 2, level_name: 'hint', source: 'llm', concept: 'x' };
    mockFetch.mockResolvedValueOnce({ ok: true, json: async () => reply });
    await expect(askTutor({ sessionId: 's', problemId: 'p', kind: 'hint', code: '' })).resolves.toEqual(reply);
    expect(mockFetch.mock.calls[0][0]).toBe(`${API_BASE}/tutor/ask`);
    mockFetch.mockResolvedValueOnce({ ok: true, json: async () => ({ ok: true }) });
    await rateReply(7, false);
    expect(mockFetch.mock.calls[1][0]).toBe(`${API_BASE}/tutor/responses/7/rating`);
    expect(JSON.parse(mockFetch.mock.calls[1][1].body)).toEqual({ helpful: false });
  });
});

describe('failureText', () => {
  it('explains rate limits and a turned-off tutor, and falls back otherwise', () => {
    expect(failureText(new ApiError(429, 'tutor_session_limit'))).toMatch(/asked a lot/);
    expect(failureText(new ApiError(403, 'tutor_off'))).toMatch(/isn't available/);
    expect(failureText(new Error('network'))).toMatch(/couldn't answer/);
  });
});

describe('segments', () => {
  it('splits inline code from text and keeps everything else as text', () => {
    expect(segments('Use `return x;` here')).toEqual([
      { text: 'Use ', code: false }, { text: 'return x;', code: true }, { text: ' here', code: false },
    ]);
    expect(segments('<b>no html</b>')).toEqual([{ text: '<b>no html</b>', code: false }]);
    expect(segments('`a``b`')).toEqual([{ text: 'a', code: true }, { text: 'b', code: true }]);
    expect(segments('')).toEqual([]);
  });
});
