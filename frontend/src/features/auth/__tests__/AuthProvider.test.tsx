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
      expect(screen.getByText('Pocket LMS — Дашборд')).toBeInTheDocument();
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
});
