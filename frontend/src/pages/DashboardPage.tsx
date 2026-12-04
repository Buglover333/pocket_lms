import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/features/auth/AuthContext';
import { getApiErrorMessage } from '@/shared/api/http';
import { ROUTES } from '@/shared/config/routes';

export function DashboardPage() {
  const { user, logout } = useAuth();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);

  const handleLogout = async () => {
    if (isLoggingOut) {
      return;
    }
    setLogoutError(null);
    setIsLoggingOut(true);
    try {
      await logout();
    } catch (error) {
      setLogoutError(
        getApiErrorMessage(
          error,
          'Не удалось завершить сессию на сервере. Проверьте подключение и повторите выход',
        ),
      );
    } finally {
      setIsLoggingOut(false);
    }
  };

  return (
    <main className="mx-auto max-w-2xl space-y-6 p-6">
      <header className="flex items-center justify-between border-b pb-4">
        <div className="space-y-1">
          <h1 className="text-xl font-semibold">Pocket LMS — Дашборд</h1>
          <p className="text-sm text-muted-foreground">
            Статус: <span className="font-medium text-foreground">Авторизован</span>
            {user ? ` (${user.first_name} ${user.last_name} — ${user.email})` : ''}
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          disabled={isLoggingOut}
          onClick={() => void handleLogout()}
        >
          {isLoggingOut ? 'Выход...' : 'Выйти'}
        </Button>
      </header>

      {logoutError && (
        <Alert variant="destructive">
          <AlertDescription className="flex w-full flex-wrap items-center justify-between gap-3">
            <span>{logoutError}</span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isLoggingOut}
              onClick={() => void handleLogout()}
            >
              Повторить выход
            </Button>
          </AlertDescription>
        </Alert>
      )}

      <nav aria-label="Заглушки навигации" className="space-y-2">
        <h2 className="text-sm font-medium text-muted-foreground">
          Проверка маршрутов
        </h2>
        <ul className="flex flex-wrap gap-3 text-sm">
          <li>
            <Link to={ROUTES.DASHBOARD} className="underline">
              Главная (/)
            </Link>
          </li>
          <li>
            <Link to={ROUTES.FORBIDDEN} className="underline">
              Нет доступа (/403)
            </Link>
          </li>
          <li>
            <Link to="/non-existent-route" className="underline">
              Неизвестный маршрут (404)
            </Link>
          </li>
        </ul>
      </nav>
    </main>
  );
}
