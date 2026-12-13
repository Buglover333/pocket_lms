import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { AppRouter } from '@/app/AppRouter';
import { AuthProvider } from '@/features/auth/AuthContext';
import { LoginPage } from '@/pages/LoginPage';
import { ProtectedRoute } from '@/features/auth/ProtectedRoute';
import { PublicOnlyRoute } from '@/features/auth/PublicOnlyRoute';
import { registerSchema } from '@/features/auth/schemas';

const server = setupServer();
// MSW 3 uses onUnhandledFrame for HTTP requests and WebSockets.
beforeAll(() => server.listen({ onUnhandledFrame: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const account = {
  first_name: 'Анна',
  last_name: 'Иванова',
  email: 'anna@mail.ru',
  password: 'Тестовый1',
  password_confirm: 'Тестовый1',
};

function openPage(path: string) {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider skipInitialCheck>
        <AppRouter />
      </AuthProvider>
    </MemoryRouter>,
  );
  return user;
}

async function fillRegistration(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Имя'), ' Анна ');
  await user.type(screen.getByLabelText('Фамилия'), account.last_name);
  await user.type(screen.getByLabelText('Email'), account.email);
  await user.type(screen.getByLabelText('Пароль'), account.password);
  await user.type(screen.getByLabelText('Подтверждение пароля'), account.password);
}

function Destination() {
  const { pathname, search, hash } = useLocation();
  return <h1>{pathname + search + hash}</h1>;
}

describe('Auth pages', () => {
  it.each(['/login', '/courses/42?tab=tasks#first'])(
    'loads the profile before redirecting from %s',
    async path => {
      const requests: string[] = [];
      server.use(
        http.post('*/api/auth', () => {
          requests.push('login');
          return HttpResponse.json({
            user_id: '42', session_id: 'session', access_token: 'token',
          });
        }),
        http.get('*/api/get_user_info', ({ request }) => {
          requests.push('profile-' + new URL(request.url).searchParams.get('user_id'));
          return HttpResponse.json({ id: '42', email: account.email });
        }),
      );
      const user = userEvent.setup();
      render(
        <MemoryRouter initialEntries={[path]}>
          <AuthProvider skipInitialCheck>
            <Routes>
              <Route element={<PublicOnlyRoute />}>
                <Route path="/login" element={<LoginPage />} />
              </Route>
              <Route element={<ProtectedRoute />}>
                <Route path="*" element={<Destination />} />
              </Route>
            </Routes>
          </AuthProvider>
        </MemoryRouter>,
      );
      expect(screen.queryByRole('link', { name: /Забыли пароль/ })).toBeNull();
      expect(screen.getByText(/Обратитесь к администратору/)).toBeVisible();
      await user.type(screen.getByLabelText('Email'), account.email);
      await user.type(screen.getByLabelText('Пароль'), account.password);
      await user.click(screen.getByRole('button', { name: 'Войти' }));
      const name = path === '/login' ? '/' : path;
      expect(await screen.findByRole('heading', { name })).toBeVisible();
      expect(requests).toEqual(['login', 'profile-42']);
    },
  );

  it.each([
    ['/login', 422, 'Проверьте правильность введённых данных'],
    ['/register', 422, 'Проверьте правильность введённых данных'],
    ['/login', 503, 'Сервис временно недоступен'],
    ['/register', 503, 'Сервис временно недоступен'],
    ['/login', 0, 'Нет связи с сервером'],
    ['/register', 0, 'Нет связи с сервером'],
  ] as const)('shows a Russian message on %s for status %i', async (path, status, message) => {
    const isLogin = path === '/login';
    server.use(http.post(isLogin ? '*/api/auth' : '*/api/register', () =>
      status ? HttpResponse.json({ detail: 'Invalid input' }, { status }) : HttpResponse.error(),
    ));
    const user = openPage(path);
    if (isLogin) {
      await user.type(screen.getByLabelText('Email'), account.email);
      await user.type(screen.getByLabelText('Пароль'), account.password);
    } else {
      await fillRegistration(user);
    }
    const name = isLogin ? 'Войти' : 'Зарегистрироваться';
    await user.click(screen.getByRole('button', { name }));
    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.queryByText('Invalid input')).toBeNull();
  });

  it('keeps password requirements visible alongside the error', async () => {
    const user = openPage('/register');
    const password = screen.getByLabelText('Пароль');
    await user.type(password, 'abc');
    await user.tab();
    expect(await screen.findByText('Минимум 8 символов')).toBeVisible();
    expect(password).toHaveAccessibleDescription(/От 8 до 64 символов/);
  });

  it('creates an account and returns to login with only the email filled', async () => {
    let payload: unknown;
    server.use(http.post('*/api/register', async ({ request }) => {
      payload = await request.json();
      return HttpResponse.json({ id: '1', email: account.email }, { status: 201 });
    }));
    const user = openPage('/login');
    await user.click(screen.getByRole('link', { name: 'Зарегистрироваться' }));
    await fillRegistration(user);
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Аккаунт создан');
    expect(payload).toEqual(account);
    expect(screen.getByLabelText('Email')).toHaveValue(account.email);
    expect(screen.getByLabelText('Пароль')).toHaveValue('');
  });

  it('retains the input when the server reports a duplicate email', async () => {
    server.use(http.post('*/api/register', () => HttpResponse.json(
      { detail: 'Почта уже занята' }, { status: 409 },
    )));
    const user = openPage('/register');
    await fillRegistration(user);
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }));
    expect(await screen.findByText('Почта уже занята')).toBeVisible();
    const email = screen.getByLabelText('Email');
    expect(email).toHaveAttribute('aria-invalid', 'true');
    expect(email).toHaveAccessibleDescription(/Почта уже занята/);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Фамилия')).toHaveValue(account.last_name);
  });

  it('checks confirmation again when the password changes', async () => {
    const user = openPage('/register');
    await fillRegistration(user);
    await user.tab();
    await user.type(screen.getByLabelText('Пароль'), '2');
    expect(await screen.findByText('Пароли не совпадают')).toBeVisible();
  });

  it('reveals and hides the password and handles invalid credentials', async () => {
    server.use(http.post('*/api/auth', () => HttpResponse.json(
      { detail: 'Неверный email или пароль' }, { status: 401 },
    )));
    const user = openPage('/login');
    await user.type(screen.getByLabelText('Email'), 'anna@example.com');
    const password = screen.getByLabelText('Пароль');
    await user.type(password, 'test');
    await user.click(screen.getByLabelText('Показать пароль'));
    expect(password).toHaveAttribute('type', 'text');
    await user.click(screen.getByLabelText('Скрыть пароль'));
    expect(password).toHaveAttribute('type', 'password');
    await user.click(screen.getByRole('button', { name: 'Войти' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Неверный email или пароль');
  });

  it.each([
    { email: 'anna@example.com' },
    { first_name: '  ' },
    { last_name: 'я'.repeat(101) },
    ...['Ab1', 'password1', 'Password', 'Ab1'.repeat(22)].map(password => ({
      password, password_confirm: password,
    })),
  ])('rejects invalid registration data %o', changes => {
    expect(registerSchema.safeParse({ ...account, ...changes }).success).toBe(false);
  });
});
