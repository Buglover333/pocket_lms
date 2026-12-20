import { useEffect, type ReactNode } from 'react';
import { Brand } from '@/shared/ui/Brand';
import { Link, useLocation } from 'react-router-dom';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { ROUTES } from '@/shared/config/routes';

interface AuthLayoutProps {
  mode: 'login' | 'register';
  error?: string;
  notice?: string;
  children: ReactNode;
}

export function AuthLayout({ mode, error, notice, children }: AuthLayoutProps) {
  const { state } = useLocation();
  const isLogin = mode === 'login';
  const title = isLogin ? 'Вход в Икс.Класс' : 'Регистрация';

  useEffect(() => {
    const previousTitle = document.title;
    document.title = isLogin ? title : 'Регистрация — Икс.Класс';
    return () => {
      document.title = previousTitle;
    };
  }, [isLogin, title]);

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b bg-header">
        <div className="mx-auto flex max-w-[1440px] items-center px-5 py-5 sm:px-8 sm:py-8">
          <Brand />
        </div>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-8">
        <section className="w-full max-w-md space-y-4 rounded-lg border bg-card p-5 sm:p-8">
          <div className="space-y-2">
            <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
            <div className="flex min-h-14 items-center sm:min-h-12">
              {error || notice ? (
                <Alert
                  role={error ? 'alert' : 'status'}
                  variant={error ? 'destructive' : 'default'}
                  className="px-3 py-2 wrap-anywhere"
                >
                  <AlertDescription>{error || notice}</AlertDescription>
                </Alert>
              ) : (
                <p className="text-sm text-muted-foreground">
                  {isLogin
                    ? 'Введите email и пароль, чтобы перейти к курсам.'
                    : 'Укажите имя и фамилию, по которым вас узнают на курсе.'}
                </p>
              )}
            </div>
          </div>
          {children}
          <p className="border-t pt-4 text-center text-sm text-muted-foreground">
            {isLogin ? 'Нет аккаунта?' : 'Уже есть аккаунт?'}{' '}
            <Link
              className="font-semibold text-primary underline-offset-4 hover:underline"
              state={{ from: state?.from }}
              to={isLogin ? ROUTES.REGISTER : ROUTES.LOGIN}
            >
              {isLogin ? 'Зарегистрироваться' : 'Войти'}
            </Link>
          </p>
        </section>
      </main>
    </div>
  );
}
