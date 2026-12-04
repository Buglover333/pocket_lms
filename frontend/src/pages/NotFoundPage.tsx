import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { ROUTES } from '@/shared/config/routes';

export function NotFoundPage() {
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-sm space-y-4 rounded-lg border bg-card p-6 text-center">
        <h1 className="text-2xl font-semibold">404 — Страница не найдена</h1>
        <p className="text-sm text-muted-foreground">
          Запрошенный маршрут не существует.
        </p>
        <Button asChild className="w-full">
          <Link to={ROUTES.DASHBOARD}>Вернуться на главную</Link>
        </Button>
      </div>
    </main>
  );
}
