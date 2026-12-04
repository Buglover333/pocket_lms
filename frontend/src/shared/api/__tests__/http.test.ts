import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import {
  apiClient,
  CSRF_HEADER_NAME,
  CSRF_HEADER_VALUE,
  extractEndpointPath,
  isNonRefreshableEndpoint,
} from '@/shared/api/http';
import { tokenStore } from '@/shared/api/tokenStore';

const server = setupServer();

beforeAll(() => {
  server.listen({ onUnhandledFrame: 'error' });
});

afterEach(() => {
  server.resetHandlers();
  tokenStore.clearSession();
});

afterAll(() => {
  server.close();
});

describe('HTTP client 401 refresh queue and loop protection', () => {
  it('queues concurrent 401 requests, triggers POST /auth/refresh strictly once, and retries all requests', async () => {
    tokenStore.setSession('expired-token', 'user-1', 'session-1');

    let refreshCount = 0;
    let observedCsrfHeader: string | null = null;
    const retriedAuthHeaders: Array<string | null> = [];

    server.use(
      http.get('*/get_courses', ({ request }) => {
        const auth = request.headers.get('authorization');
        if (auth === 'Bearer fresh-token') {
          retriedAuthHeaders.push(auth);
          return HttpResponse.json({ items: ['course-1'] });
        }
        return HttpResponse.json(
          { detail: 'Сессия завершена. Войдите снова' },
          { status: 401 },
        );
      }),
      http.get('*/get_modules', ({ request }) => {
        const auth = request.headers.get('authorization');
        if (auth === 'Bearer fresh-token') {
          retriedAuthHeaders.push(auth);
          return HttpResponse.json({ items: ['module-1'] });
        }
        return HttpResponse.json(
          { detail: 'Сессия завершена. Войдите снова' },
          { status: 401 },
        );
      }),
      http.get('*/get_user_info', ({ request }) => {
        const auth = request.headers.get('authorization');
        if (auth === 'Bearer fresh-token') {
          retriedAuthHeaders.push(auth);
          return HttpResponse.json({ id: 'user-1', email: 'u@example.com' });
        }
        return HttpResponse.json(
          { detail: 'Сессия завершена. Войдите снова' },
          { status: 401 },
        );
      }),
      http.post('*/auth/refresh', async ({ request }) => {
        refreshCount += 1;
        observedCsrfHeader = request.headers.get(CSRF_HEADER_NAME);
        await new Promise((resolve) => setTimeout(resolve, 25));
        return HttpResponse.json({
          access_token: 'fresh-token',
          token_type: 'bearer',
          user_id: 'user-1',
          session_id: 'session-1',
          expires_in: 900,
        });
      }),
    );

    const [coursesRes, modulesRes, userRes] = await Promise.all([
      apiClient.get('/get_courses'),
      apiClient.get('/get_modules'),
      apiClient.get('/get_user_info', { params: { user_id: 'user-1' } }),
    ]);

    expect(refreshCount).toBe(1);
    expect(observedCsrfHeader).toBe(CSRF_HEADER_VALUE);
    expect(retriedAuthHeaders).toEqual([
      'Bearer fresh-token',
      'Bearer fresh-token',
      'Bearer fresh-token',
    ]);
    expect(coursesRes.data).toEqual({ items: ['course-1'] });
    expect(modulesRes.data).toEqual({ items: ['module-1'] });
    expect(userRes.data).toEqual({ id: 'user-1', email: 'u@example.com' });
    expect(tokenStore.getAccessToken()).toBe('fresh-token');
  });

  it('rejects all queued requests without looping and fires session-expired handler when refresh fails with 401', async () => {
    tokenStore.setSession('expired-token', 'user-1', 'session-1');

    const onSessionExpired = vi.fn();
    const unsubscribe = tokenStore.subscribeSessionExpired(onSessionExpired);

    let refreshCount = 0;
    let protectedEndpointCalls = 0;

    server.use(
      http.get('*/get_courses', () => {
        protectedEndpointCalls += 1;
        return HttpResponse.json(
          { detail: 'Требуется авторизация' },
          { status: 401 },
        );
      }),
      http.post('*/auth/refresh', async () => {
        refreshCount += 1;
        await new Promise((resolve) => setTimeout(resolve, 20));
        return HttpResponse.json(
          { detail: 'Сессия завершена. Войдите снова' },
          { status: 401 },
        );
      }),
    );

    const results = await Promise.allSettled([
      apiClient.get('/get_courses'),
      apiClient.get('/get_courses'),
      apiClient.get('/get_courses'),
    ]);

    unsubscribe();

    expect(refreshCount).toBe(1);
    expect(protectedEndpointCalls).toBe(3);
    expect(results.every((r) => r.status === 'rejected')).toBe(true);
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
    expect(tokenStore.getAccessToken()).toBeNull();
  });

  it('does not call POST /auth/refresh when 401 comes from /auth, /auth/refresh, or /register', async () => {
    let refreshCalls = 0;

    server.use(
      http.post('*/auth', () =>
        HttpResponse.json(
          { detail: 'Неверный email или пароль' },
          { status: 401 },
        ),
      ),
      http.post('*/register', () =>
        HttpResponse.json({ detail: 'Unauthorized' }, { status: 401 }),
      ),
      http.post('*/auth/refresh', () => {
        refreshCalls += 1;
        return HttpResponse.json(
          { detail: 'Сессия отсутствует. Войдите снова' },
          { status: 401 },
        );
      }),
    );

    await expect(
      apiClient.post('/auth', { email: 'a@b.com', password: 'wrong' }),
    ).rejects.toThrow();
    expect(refreshCalls).toBe(0);

    await expect(apiClient.post('/register', {})).rejects.toThrow();
    expect(refreshCalls).toBe(0);

    await expect(apiClient.post('/auth/refresh')).rejects.toThrow();
    expect(refreshCalls).toBe(1);
  });

  it('stops after one retry if the retried request also returns 401', async () => {
    tokenStore.setSession('stale-token', 'user-1', 'session-1');

    let refreshCount = 0;
    let protectedCalls = 0;

    server.use(
      http.get('*/get_courses', () => {
        protectedCalls += 1;
        return HttpResponse.json({ detail: 'Unauthorized' }, { status: 401 });
      }),
      http.post('*/auth/refresh', () => {
        refreshCount += 1;
        return HttpResponse.json({
          access_token: 'still-rejected-token',
          token_type: 'bearer',
          user_id: 'user-1',
          session_id: 'session-1',
          expires_in: 900,
        });
      }),
    );

    await expect(apiClient.get('/get_courses')).rejects.toThrow();
    expect(refreshCount).toBe(1);
    expect(protectedCalls).toBe(2);
  });

  it('uses navigator.locks for cross-tab refresh serialization when available', async () => {
    tokenStore.setSession('expired-token', 'user-1', 'session-1');

    const lockRequests: string[] = [];
    const originalLocks = navigator.locks;
    Object.defineProperty(navigator, 'locks', {
      configurable: true,
      value: {
        request: vi.fn(
          async (name: string, callback: () => Promise<unknown>) => {
            lockRequests.push(name);
            return callback();
          },
        ),
      },
    });

    server.use(
      http.get('*/get_courses', ({ request }) => {
        if (request.headers.get('authorization') === 'Bearer locked-token') {
          return HttpResponse.json({ items: [] });
        }
        return HttpResponse.json({ detail: 'Unauthorized' }, { status: 401 });
      }),
      http.post('*/auth/refresh', () =>
        HttpResponse.json({
          access_token: 'locked-token',
          token_type: 'bearer',
          user_id: 'user-1',
          session_id: 'session-1',
          expires_in: 900,
        }),
      ),
    );

    try {
      const response = await apiClient.get('/get_courses');
      expect(response.data).toEqual({ items: [] });
      expect(lockRequests).toEqual(['pocket-lms-refresh']);
    } finally {
      Object.defineProperty(navigator, 'locks', {
        configurable: true,
        value: originalLocks,
      });
    }
  });

  it('defaults baseURL to /api and strips /api prefix before checking non-refreshable paths', async () => {
    expect(apiClient.defaults.baseURL).toBe('/api');
    expect(extractEndpointPath('/api/auth', '/api')).toBe('/auth');
    expect(extractEndpointPath('/api/auth/refresh', '/api')).toBe('/auth/refresh');
    expect(extractEndpointPath('/api/auth/logout', '/api')).toBe('/auth/logout');
    expect(isNonRefreshableEndpoint('/api/auth', '/api')).toBe(true);
    expect(isNonRefreshableEndpoint('/api/register', '/api')).toBe(true);
    expect(isNonRefreshableEndpoint('/api/auth/logout', '/api')).toBe(false);

    let requestedPath: string | null = null;
    let refreshCalls = 0;

    server.use(
      http.post('*/api/auth', ({ request }) => {
        requestedPath = new URL(request.url).pathname;
        return HttpResponse.json(
          { detail: 'Неверный email или пароль' },
          { status: 401 },
        );
      }),
      http.post('*/api/auth/refresh', () => {
        refreshCalls += 1;
        return HttpResponse.json({ status: 'should not happen' }, { status: 500 });
      }),
    );

    await expect(
      apiClient.post('/auth', { email: 'a@b.com', password: 'wrong' }),
    ).rejects.toThrow();
    expect(requestedPath).toBe('/api/auth');
    expect(refreshCalls).toBe(0);
  });
});
