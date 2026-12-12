import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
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
    <header className="border-b border-border bg-muted/40">
      <div className="mx-auto flex min-h-16 w-full max-w-6xl items-center justify-between gap-4 px-6 py-3">
        <Link
          to={ROUTES.DASHBOARD}
          className="inline-flex min-h-9 items-center gap-3 rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
        >
          <span
            aria-hidden="true"
            className="size-7 shrink-0 rounded-sm bg-muted-foreground/40"
          />
          <span className="text-base font-semibold text-foreground">
            Учебное пространство
          </span>
        </Link>

        <div className="flex items-center gap-4">
          {userFullName && (
            <span
              className="max-w-48 truncate text-sm text-foreground sm:max-w-64"
              title={userFullName}
            >
              {userFullName}
            </span>
          )}
          <Button
            type="button"
            variant="outline"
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
