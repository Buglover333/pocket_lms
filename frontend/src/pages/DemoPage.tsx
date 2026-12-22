import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { DemoLoginButtons } from '@/features/auth/components/DemoLoginButtons';
import { ROUTES } from '@/shared/config/routes';
import { Brand } from '@/shared/ui/Brand';

export function DemoPage() {
  const [error, setError] = useState<string | undefined>(undefined);

  useEffect(() => {
    const previousTitle = document.title;
    document.title = 'Демо-доступ — Икс.Класс';
    return () => {
      document.title = previousTitle;
    };
  }, []);

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b bg-header">
        <div className="mx-auto flex max-w-[1440px] items-center px-5 py-5 sm:px-8 sm:py-8">
          <Brand />
        </div>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-8">
        <section className="w-full max-w-md space-y-5 rounded-lg border bg-card p-5 sm:p-8">
          <div className="space-y-2">
            <h1 className="text-3xl font-bold tracking-tight">Демо-доступ</h1>
            <p className="text-sm text-muted-foreground">
              Быстрый вход без регистрации для просмотра платформы Икс.Класс.
              Выберите роль, чтобы открыть дашборд с тестовыми курсами и заданиями.
            </p>
          </div>

          {error ? (
            <Alert role="alert" variant="destructive" className="px-3 py-2 wrap-anywhere">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}

          <DemoLoginButtons variant="full" onError={setError} />

          <p className="border-t pt-4 text-center text-sm text-muted-foreground">
            Есть свой аккаунт?{' '}
            <Link
              className="font-semibold text-primary underline-offset-4 hover:underline"
              to={ROUTES.LOGIN}
            >
              Обычный вход
            </Link>
          </p>
        </section>
      </main>
    </div>
  );
}
