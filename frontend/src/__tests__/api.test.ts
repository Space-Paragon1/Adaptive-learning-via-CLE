import { postJSON, getJSON, API_BASE, networkErrorMessage } from '../lib/api';

// Mock global fetch
const mockFetch = jest.fn();
(globalThis as unknown as { fetch: jest.Mock }).fetch = mockFetch;

// Mock localStorage
const mockLocalStorage: Record<string, string> = {};
Object.defineProperty(global, 'localStorage', {
  value: {
    getItem: (key: string) => mockLocalStorage[key] ?? null,
    setItem: (key: string, val: string) => { mockLocalStorage[key] = val; },
    removeItem: (key: string) => { delete mockLocalStorage[key]; },
  },
  writable: true,
});

beforeEach(() => {
  mockFetch.mockReset();
  for (const key in mockLocalStorage) delete mockLocalStorage[key];
});

describe('postJSON', () => {
  it('sends POST with correct headers and body', async () => {
    const responseBody = { ingested: 3 };
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => responseBody,
      text: async () => JSON.stringify(responseBody),
    });

    const result = await postJSON('/events/batch', { session_id: 's1', events: [] });

    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [url, options] = mockFetch.mock.calls[0];
    expect(url).toBe(`${API_BASE}/events/batch`);
    expect(options.method).toBe('POST');
    expect(options.headers['Content-Type']).toBe('application/json');
    expect(JSON.parse(options.body)).toEqual({ session_id: 's1', events: [] });
    expect(options.credentials).toBe('include');
    expect(options.headers.Authorization).toBeUndefined();
    expect(result).toEqual(responseBody);
  });
});

describe('getJSON', () => {
  it('sends GET request', async () => {
    const responseBody = { ok: true };
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => responseBody,
      text: async () => JSON.stringify(responseBody),
    });

    const result = await getJSON('/health');

    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [url, options] = mockFetch.mock.calls[0];
    expect(url).toBe(`${API_BASE}/health`);
    // GET should not have a method set explicitly (defaults to GET), or could be undefined
    expect(options.method).toBeUndefined();
    expect(result).toEqual(responseBody);
  });
});

describe('error handling', () => {
  it('throws on error response', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      text: async () => 'Internal Server Error',
    });

    await expect(getJSON('/bad-endpoint')).rejects.toThrow('Internal Server Error');
  });

  it('extracts FastAPI detail and status', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 403,
      text: async () => JSON.stringify({ detail: 'Requires researcher role' }),
    });

    await expect(getJSON('/analytics/aggregate')).rejects.toMatchObject({
      name: 'ApiError',
      status: 403,
      message: 'Requires researcher role',
    });
  });
});

describe('monitoring scrubbing', () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const { scrubEvent, keepBreadcrumb } = require('../lib/monitoring');

  it('drops identity, cookies, bodies and query strings', () => {
    const e = scrubEvent({
      user: { id: '1', email: 'a@b.c' },
      request: { url: 'https://x/y?token=1', cookies: { a: '1' }, headers: { h: '1' }, data: 'code', query_string: 'q' },
    });
    expect(e.user).toBeUndefined();
    expect(e.request).toEqual({ url: 'https://x/y' });
  });

  it('drops typing and console breadcrumbs, keeps navigation', () => {
    expect(keepBreadcrumb({ category: 'ui.input' })).toBeNull();
    expect(keepBreadcrumb({ category: 'console', message: 'function f() {}' })).toBeNull();
    expect(keepBreadcrumb({ category: 'navigation' })).toEqual({ category: 'navigation' });
  });
});

describe('ApiError request id', () => {
  it('carries the X-Request-ID header', async () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const { getJSON, ApiError } = require('../lib/api');
    (global as unknown as { fetch: unknown }).fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 404,
      text: async () => '{"detail":"Not found"}',
      headers: { get: (h: string) => (h === 'X-Request-ID' ? 'req-123' : null) },
    });
    const err = await getJSON('/x').catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.requestId).toBe('req-123');
  });
});

describe('network failures', () => {
  it('turns "Failed to fetch" into a readable error with status 0', async () => {
    (globalThis as unknown as { fetch: unknown }).fetch = jest.fn().mockRejectedValue(new TypeError('Failed to fetch'));
    const err = await getJSON('/auth/me').catch((e) => e);
    expect(err.status).toBe(0);
    expect(err.message).not.toMatch(/Failed to fetch/);
    expect(err.message).toMatch(/couldn't reach the server/);
  });
});

describe('networkErrorMessage', () => {
  it('names the local server and asks to check it is running', () => {
    expect(networkErrorMessage('http://localhost:8000', 'http://localhost:3000/'))
      .toBe("We couldn't reach the server at http://localhost:8000. Check that the backend is running, then try again.");
  });

  it('points out a page opened at the Network address', () => {
    const m = networkErrorMessage('http://localhost:8000', 'http://192.168.4.150:3000/');
    expect(m).toContain('open this page at http://localhost:3000 rather than http://192.168.4.150:3000');
  });

  it('does the same for 127.0.0.1', () => {
    expect(networkErrorMessage('http://localhost:8000', 'http://127.0.0.1:3000/')).toContain('http://localhost:3000');
  });

  it('stays generic for a hosted API and never mentions localhost', () => {
    const m = networkErrorMessage('/api', 'https://tutor.example.edu/');
    expect(m).toBe("We couldn't reach the server. Check your connection and try again.");
  });
});
