import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { ROUTES } from '@/shared/config/routes';
import { Brand } from '@/shared/ui/Brand';

export function ForbiddenPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b bg-header">
        <div className="mx-auto flex w-full max-w-[1440px] items-center justify-between px-5 py-5 sm:px-9 sm:py-8">
          <Link
            to={ROUTES.DASHBOARD}
            className="inline-flex min-h-9 items-center gap-3 rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            <Brand />
          </Link>
        </div>
      </header>
      <main className="flex flex-1 items-center justify-center p-6">
        <div className="w-full max-w-sm space-y-4 rounded-lg border bg-card p-6 text-center">
          <h1 className="text-2xl font-semibold">403 — Нет доступа</h1>
          <p className="text-sm text-muted-foreground">
            У вас недостаточно прав для просмотра этой страницы.
          </p>
          <Button asChild className="w-full">
            <Link to={ROUTES.DASHBOARD}>Вернуться на главную</Link>
          </Button>
        </div>
      </main>
    </div>
  );
}
