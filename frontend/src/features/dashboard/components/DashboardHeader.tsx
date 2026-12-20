import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Brand } from '@/shared/ui/Brand';
import { ROUTES } from '@/shared/config/routes';

export interface DashboardHeaderProps {
  userFullName: string;
  isLoggingOut: boolean;
  onLogout: () => void;
}

export function DashboardHeader({
  userFullName,
  isLoggingOut,
  onLogout,
}: DashboardHeaderProps) {
  return (
    <header className="border-b bg-header">
      <div className="mx-auto flex w-full max-w-[1440px] flex-wrap items-center justify-between gap-3 px-5 py-5 sm:px-8 sm:py-8">
        <Link
          to={ROUTES.DASHBOARD}
          className="inline-flex min-h-9 items-center gap-3 rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
        >
          <Brand />
        </Link>

        <div className="flex min-w-0 items-center gap-3 sm:gap-5">
          {userFullName && (
            <span
              className="max-w-40 truncate font-semibold sm:max-w-64"
              title={userFullName}
            >
              {userFullName}
            </span>
          )}
          <Button
            type="button"
            variant="outline"
            className="h-10 bg-card font-semibold text-primary"
            disabled={isLoggingOut}
            onClick={onLogout}
          >
            {isLoggingOut ? 'Выход...' : 'Выйти'}
          </Button>
        </div>
      </div>
    </header>
  );
}
