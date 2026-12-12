import { Skeleton } from '@/components/ui/skeleton';
import type {
  AsyncResourceState,
  RecentSubmissionItem,
} from '@/features/dashboard/api/types';
import { RecentSubmissionCard } from '@/features/dashboard/components/RecentSubmissionCard';
import { EmptyState } from '@/shared/ui/EmptyState';
import { ErrorState } from '@/shared/ui/ErrorState';

export interface RecentSubmissionsSectionProps {
  state: AsyncResourceState<RecentSubmissionItem[]>;
  onRetry: () => void;
}

export function RecentSubmissionsSection({
  state,
  onRetry,
}: RecentSubmissionsSectionProps) {
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold text-foreground">
        Новые сданные работы
      </h2>

      {state.status === 'loading' && (
        <div
          className="grid grid-cols-1 gap-4 md:grid-cols-2"
          aria-busy="true"
          aria-label="Загрузка новых сданных работ"
        >
          <div className="space-y-2.5 rounded-lg border border-border bg-card p-5">
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-3.5 w-2/3" />
          </div>
          <div className="space-y-2.5 rounded-lg border border-border bg-card p-5">
            <Skeleton className="h-4 w-2/3" />
            <Skeleton className="h-3.5 w-1/2" />
          </div>
        </div>
      )}

      {state.status === 'error' && (
        <ErrorState
          title="Не удалось загрузить сданные работы"
          description="Проверьте соединение и попробуйте ещё раз."
          onRetry={onRetry}
          retryVariant="outline"
          isRetrying={state.isFetching}
        />
      )}

      {state.status === 'success' && state.data.length === 0 && (
        <EmptyState
          title="Новых сданных работ нет"
          description="Здесь появятся решения студентов, ожидающие проверки."
        />
      )}

      {state.status === 'success' && state.data.length > 0 && (
        <ul role="list" className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {state.data.map((submission) => (
            <li key={submission.submission_id} className="min-w-0">
              <RecentSubmissionCard submission={submission} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
