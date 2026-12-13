import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { MemoryRouter } from 'react-router-dom';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';
import { AppRouter } from '@/app/AppRouter';
import { AuthProvider } from '@/features/auth/AuthContext';
import { registerSchema } from '@/features/auth/schemas';

const server = setupServer();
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

describe('Auth pages', () => {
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
    expect(await screen.findByRole('alert')).toHaveTextContent('Почта уже занята');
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
