import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { ROUTES } from '@/shared/config/routes';

export function RegisterPage() {
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-sm space-y-4 rounded-lg border bg-card p-6">
        <div className="space-y-1">
          <h1 className="text-xl font-semibold">Регистрация</h1>
          <p className="text-sm text-muted-foreground">
            Заглушка маршрута /register (POST /register).
          </p>
        </div>
        <Button asChild variant="outline" className="w-full">
          <Link to={ROUTES.LOGIN}>Вернуться ко входу</Link>
        </Button>
      </div>
    </main>
  );
}
