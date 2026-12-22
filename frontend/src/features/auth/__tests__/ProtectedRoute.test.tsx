import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { AppRouter } from '@/app/AppRouter';
import {
  AuthContext,
  type AuthContextValue,
  type AuthStatus,
} from '@/features/auth/AuthContext';
import type { UserProfile } from '@/shared/api/types';
import { ROUTES } from '@/shared/config/routes';

const mockUser: UserProfile = {
  id: '00000000-0000-0000-0000-000000000001',
  email: 'student@example.com',
  first_name: 'Анна',
  last_name: 'Иванова',
  middle_name: null,
  avatar_id: null,
  is_active: true,
  is_admin: false,
  created_at: '2026-10-25T10:00:00Z',
  updated_at: null,
};

function makeAuthValue(
  status: AuthStatus,
  user: UserProfile | null = null,
): AuthContextValue {
  return {
    status,
    user,
    isAuthenticated: status === 'authenticated',
    login: vi.fn(),
    loginDemo: vi.fn(),
    logout: vi.fn(),
    checkSession: vi.fn(),
  };
}

function LoginLocationSpy() {
  const location = useLocation();
  const fromPath = (location.state as { from?: { pathname?: string } } | null)
    ?.from?.pathname;
  return (
    <div>
      <span>Вход в Икс.Класс</span>
      {fromPath && <span data-testid="redirect-from">{fromPath}</span>}
    </div>
  );
}

describe('ProtectedRoute & PublicOnlyRoute', () => {
  it('redirects unauthenticated users to /login and preserves target location', () => {
    render(
      <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
        <AuthContext.Provider value={makeAuthValue('unauthenticated')}>
          <Routes>
            <Route path={ROUTES.LOGIN} element={<LoginLocationSpy />} />
            <Route path="*" element={<AppRouter />} />
          </Routes>
        </AuthContext.Provider>
      </MemoryRouter>,
    );

    expect(screen.getByText('Вход в Икс.Класс')).toBeInTheDocument();
    expect(screen.getByTestId('redirect-from')).toHaveTextContent('/');
  });

  it('does not redirect prematurely while auth status is loading', () => {
    render(
      <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
        <AuthContext.Provider value={makeAuthValue('loading')}>
          <AppRouter />
        </AuthContext.Provider>
      </MemoryRouter>,
    );

    expect(screen.getByRole('status')).toHaveTextContent('Проверка сессии...');
    expect(screen.queryByText('Вход в Икс.Класс')).not.toBeInTheDocument();
  });

  it('allows authenticated users to access / and renders DashboardPage', () => {
    render(
      <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
        <AuthContext.Provider value={makeAuthValue('authenticated', mockUser)}>
          <AppRouter />
        </AuthContext.Provider>
      </MemoryRouter>,
    );

    expect(
      screen.getByRole('heading', { name: 'Мои курсы' }),
    ).toBeInTheDocument();
    expect(screen.getByText('Анна Иванова')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Выйти' })).toBeInTheDocument();
  });

  it('redirects authenticated users away from /login to /', () => {
    render(
      <MemoryRouter initialEntries={[ROUTES.LOGIN]}>
        <AuthContext.Provider value={makeAuthValue('authenticated', mockUser)}>
          <AppRouter />
        </AuthContext.Provider>
      </MemoryRouter>,
    );

    expect(
      screen.getByRole('heading', { name: 'Мои курсы' }),
    ).toBeInTheDocument();
  });
});
