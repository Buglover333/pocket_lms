import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/features/auth/AuthContext';
import { mapAuthError } from '@/features/auth/mapAuthError';
import type { DemoRole } from '@/shared/api/types';
import { ROUTES } from '@/shared/config/routes';

interface DemoLoginButtonsProps {
  variant?: 'full' | 'compact';
  disabled?: boolean;
  onError?: (message: string | undefined) => void;
  onPendingChange?: (pending: boolean) => void;
}

const DEMO_ERROR_FALLBACK =
  'Не удалось запустить демо-доступ. Попробуйте ещё раз чуть позже.';

export function DemoLoginButtons({
  variant = 'full',
  disabled = false,
  onError,
  onPendingChange,
}: DemoLoginButtonsProps) {
  const { loginDemo } = useAuth();
  const navigate = useNavigate();
  const [loadingRole, setLoadingRole] = useState<DemoRole | null>(null);

  const isBusy = disabled || loadingRole !== null;

  const handleDemoLogin = async (role: DemoRole) => {
    onError?.(undefined);
    setLoadingRole(role);
    onPendingChange?.(true);

    try {
      await loginDemo(role);
      navigate(ROUTES.DASHBOARD, { replace: true });
    } catch (error) {
      onError?.(mapAuthError(error, DEMO_ERROR_FALLBACK));
    } finally {
      setLoadingRole(null);
      onPendingChange?.(false);
    }
  };

  const teacherLabel =
    variant === 'compact' ? 'Преподаватель (демо)' : 'Войти как преподаватель';
  const studentLabel =
    variant === 'compact' ? 'Студент (демо)' : 'Войти как студент';

  return (
    <div className={variant === 'compact' ? 'grid grid-cols-1 gap-2 sm:grid-cols-2' : 'space-y-3'}>
      <Button
        type="button"
        variant={variant === 'compact' ? 'outline' : 'default'}
        size={variant === 'compact' ? 'default' : 'lg'}
        className="w-full font-semibold"
        disabled={isBusy}
        onClick={() => void handleDemoLogin('teacher')}
      >
        {loadingRole === 'teacher' ? 'Входим…' : teacherLabel}
      </Button>
      <Button
        type="button"
        variant="outline"
        size={variant === 'compact' ? 'default' : 'lg'}
        className="w-full font-semibold"
        disabled={isBusy}
        onClick={() => void handleDemoLogin('student')}
      >
        {loadingRole === 'student' ? 'Входим…' : studentLabel}
      </Button>
    </div>
  );
}
