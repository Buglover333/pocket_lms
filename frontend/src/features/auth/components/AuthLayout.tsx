import { useEffect, type ReactNode } from 'react';
import { BookOpen } from 'lucide-react';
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
  const title = isLogin ? 'Вход в Pocket LMS' : 'Регистрация';

  useEffect(() => {
    const previousTitle = document.title;
    document.title = `${title} — Учебное пространство`;
    return () => {
      document.title = previousTitle;
    };
  }, [title]);

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b bg-muted/40">
        <div className="mx-auto flex min-h-16 max-w-6xl items-center gap-3 px-6 py-3 font-semibold">
          <span className="grid size-7 place-items-center rounded-sm bg-primary text-primary-foreground">
            <BookOpen className="size-4" aria-hidden="true" />
          </span>
          Учебное пространство
        </div>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-8">
        <section className="w-full max-w-md space-y-3 rounded-xl border bg-card p-5 shadow-sm sm:p-8">
          <div className="space-y-2">
            <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
            <div className="flex min-h-20 items-center sm:min-h-16">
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
          <p className="border-t pt-5 text-center text-sm text-muted-foreground">
            {isLogin ? 'Нет аккаунта?' : 'Уже есть аккаунт?'}{' '}
            <Link
              className="font-medium text-primary underline-offset-4 hover:underline"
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
