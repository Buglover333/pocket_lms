import type { ReactNode } from 'react';
import { Navigate, Outlet, useLocation, type Location } from 'react-router-dom';
import { useAuth } from '@/features/auth/AuthContext';
import { ROUTES } from '@/shared/config/routes';

interface PublicOnlyRouteProps {
  children?: ReactNode;
}

export function PublicOnlyRoute({ children }: PublicOnlyRouteProps) {
  const { state } = useLocation();
  const { status } = useAuth();

  if (status === 'loading') {
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex min-h-screen items-center justify-center p-6 text-sm text-muted-foreground"
      >
        Проверка сессии...
      </div>
    );
  }

  if (status === 'authenticated') {
    const from: Location | undefined = state?.from;
    const target = from?.pathname?.startsWith('/') && !from.pathname.startsWith('//')
      ? { pathname: from.pathname, search: from.search, hash: from.hash }
      : ROUTES.DASHBOARD;
    return <Navigate to={target} replace />;
  }

  return children ? <>{children}</> : <Outlet />;
}
