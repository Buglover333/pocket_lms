import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { MemoryRouter } from 'react-router-dom';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { AppRouter } from '@/app/AppRouter';
import { AuthProvider } from '@/features/auth/AuthContext';
import { tokenStore } from '@/shared/api/tokenStore';
import { ROUTES } from '@/shared/config/routes';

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

describe('AuthProvider startup session resolution & logout', () => {
  it('restores session on startup via POST /auth/refresh + GET /get_user_info without premature redirect', async () => {
    let requestedUserId: string | null = null;

    server.use(
      http.post('*/auth/refresh', async () => {
        await new Promise((resolve) => setTimeout(resolve, 20));
        return HttpResponse.json({
          access_token: 'restored-token',
          token_type: 'bearer',
          user_id: 'user-42',
          session_id: 'session-42',
          expires_in: 900,
        });
      }),
      http.get('*/get_user_info', ({ request }) => {
        const url = new URL(request.url);
        requestedUserId = url.searchParams.get('user_id');
        return HttpResponse.json({
          id: 'user-42',
          email: 'anna@example.com',
          first_name: 'Анна',
          last_name: 'Иванова',
          middle_name: null,
          avatar_id: null,
          is_active: true,
          is_admin: false,
          created_at: '2026-10-25T10:00:00Z',
          updated_at: null,
        });
      }),
      http.post('*/auth/logout', () => HttpResponse.json({ ok: true })),
      http.get('*/get_courses', () => HttpResponse.json([])),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
    );

    render(
      <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
        <AuthProvider>
          <AppRouter />
        </AuthProvider>
      </MemoryRouter>,
    );

    expect(screen.getByRole('status')).toHaveTextContent('Проверка сессии...');

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Мои курсы' })).toBeInTheDocument();
    });
    expect(requestedUserId).toBe('user-42');
    expect(screen.getByText(/Анна Иванова/)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Выйти' }));

    await waitFor(() => {
      expect(screen.getByText('Вход в Pocket LMS')).toBeInTheDocument();
    });
    expect(tokenStore.getAccessToken()).toBeNull();
  });

  it('redirects to /login when cold-start POST /auth/refresh returns 401', async () => {
    server.use(
      http.post('*/auth/refresh', () =>
        HttpResponse.json(
          { detail: 'Сессия отсутствует. Войдите снова' },
          { status: 401 },
        ),
      ),
    );

    render(
      <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
        <AuthProvider>
          <AppRouter />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText('Вход в Pocket LMS')).toBeInTheDocument();
    });
  });

  it('keeps session on network/500 logout failure, shows error and retry button, then succeeds on 200', async () => {
    let logoutAttempt = 0;

    server.use(
      http.post('*/auth/refresh', () =>
        HttpResponse.json({
          access_token: 'restored-token',
          token_type: 'bearer',
          user_id: 'user-42',
          session_id: 'session-42',
          expires_in: 900,
        }),
      ),
      http.get('*/get_user_info', () =>
        HttpResponse.json({
          id: 'user-42',
          email: 'anna@example.com',
          first_name: 'Анна',
          last_name: 'Иванова',
          middle_name: null,
          avatar_id: null,
          is_active: true,
          is_admin: false,
          created_at: '2026-10-25T10:00:00Z',
          updated_at: null,
        }),
      ),
      http.post('*/auth/logout', () => {
        logoutAttempt += 1;
        if (logoutAttempt === 1) {
          return HttpResponse.error();
        }
        if (logoutAttempt === 2) {
          return HttpResponse.json(
            { detail: 'Сервер временно недоступен' },
            { status: 500 },
          );
        }
        return HttpResponse.json({ ok: true });
      }),
      http.get('*/get_courses', () => HttpResponse.json([])),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
    );

    render(
      <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
        <AuthProvider>
          <AppRouter />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Мои курсы' })).toBeInTheDocument();
    });

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Выйти' }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Не удалось завершить сессию на сервере. Проверьте подключение и повторите выход',
      );
    });
    expect(screen.getByRole('heading', { name: 'Мои курсы' })).toBeInTheDocument();
    expect(tokenStore.getAccessToken()).toBe('restored-token');

    await user.click(screen.getByRole('button', { name: 'Повторить выход' }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Сервер временно недоступен',
      );
    });
    expect(screen.getByRole('heading', { name: 'Мои курсы' })).toBeInTheDocument();
    expect(tokenStore.getAccessToken()).toBe('restored-token');

    await user.click(screen.getByRole('button', { name: 'Повторить выход' }));

    await waitFor(() => {
      expect(screen.getByText('Вход в Pocket LMS')).toBeInTheDocument();
    });
    expect(tokenStore.getAccessToken()).toBeNull();
  });

  it('clears local session and redirects to /login when POST /auth/logout and refresh both return 401', async () => {
    let refreshAttempt = 0;
    let logoutCalls = 0;

    server.use(
      http.post('*/auth/refresh', () => {
        refreshAttempt += 1;
        if (refreshAttempt === 1) {
          return HttpResponse.json({
            access_token: 'restored-token',
            token_type: 'bearer',
            user_id: 'user-42',
            session_id: 'session-42',
            expires_in: 900,
          });
        }
        return HttpResponse.json(
          { detail: 'Сессия завершена. Войдите снова' },
          { status: 401 },
        );
      }),
      http.get('*/get_user_info', () =>
        HttpResponse.json({
          id: 'user-42',
          email: 'anna@example.com',
          first_name: 'Анна',
          last_name: 'Иванова',
          middle_name: null,
          avatar_id: null,
          is_active: true,
          is_admin: false,
          created_at: '2026-10-25T10:00:00Z',
          updated_at: null,
        }),
      ),
      http.post('*/auth/logout', () => {
        logoutCalls += 1;
        return HttpResponse.json(
          { detail: 'Сессия завершена. Войдите снова' },
          { status: 401 },
        );
      }),
      http.get('*/get_courses', () => HttpResponse.json([])),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
    );

    render(
      <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
        <AuthProvider>
          <AppRouter />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Мои курсы' })).toBeInTheDocument();
    });

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Выйти' }));

    await waitFor(() => {
      expect(screen.getByText('Вход в Pocket LMS')).toBeInTheDocument();
    });
    expect(logoutCalls).toBe(1);
    expect(refreshAttempt).toBe(2);
    expect(tokenStore.getAccessToken()).toBeNull();
  });

  it('deduplicates rapid repeated clicks while logout request is in flight', async () => {
    let logoutCalls = 0;
    let resolveLogout!: () => void;
    const logoutGate = new Promise<void>((resolve) => {
      resolveLogout = resolve;
    });

    server.use(
      http.post('*/auth/refresh', () =>
        HttpResponse.json({
          access_token: 'restored-token',
          token_type: 'bearer',
          user_id: 'user-42',
          session_id: 'session-42',
          expires_in: 900,
        }),
      ),
      http.get('*/get_user_info', () =>
        HttpResponse.json({
          id: 'user-42',
          email: 'anna@example.com',
          first_name: 'Анна',
          last_name: 'Иванова',
          middle_name: null,
          avatar_id: null,
          is_active: true,
          is_admin: false,
          created_at: '2026-10-25T10:00:00Z',
          updated_at: null,
        }),
      ),
      http.post('*/auth/logout', async () => {
        logoutCalls += 1;
        await logoutGate;
        return HttpResponse.json({ ok: true });
      }),
      http.get('*/get_courses', () => HttpResponse.json([])),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
    );

    render(
      <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
        <AuthProvider>
          <AppRouter />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Мои курсы' })).toBeInTheDocument();
    });

    const user = userEvent.setup();
    const logoutButton = screen.getByRole('button', { name: 'Выйти' });
    await user.click(logoutButton);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Выход...' })).toBeDisabled();
    });

    await user.click(screen.getByRole('button', { name: 'Выход...' }));
    expect(logoutCalls).toBe(1);

    resolveLogout();

    await waitFor(() => {
      expect(screen.getByText('Вход в Pocket LMS')).toBeInTheDocument();
    });
    expect(logoutCalls).toBe(1);
  });
});
