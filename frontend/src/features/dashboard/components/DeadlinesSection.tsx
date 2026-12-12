import { Skeleton } from '@/components/ui/skeleton';
import type {
  AsyncResourceState,
  DeadlineItem,
} from '@/features/dashboard/api/types';
import { DeadlineCard } from '@/features/dashboard/components/DeadlineCard';
import { EmptyState } from '@/shared/ui/EmptyState';
import { ErrorState } from '@/shared/ui/ErrorState';

export interface DeadlinesSectionProps {
  state: AsyncResourceState<DeadlineItem[]>;
  onRetry: () => void;
}

export function DeadlinesSection({ state, onRetry }: DeadlinesSectionProps) {
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold text-foreground">
        Ближайшие дедлайны
      </h2>

      {state.status === 'loading' && (
        <div
          className="grid grid-cols-1 gap-4 md:grid-cols-2"
          aria-busy="true"
          aria-label="Загрузка ближайших дедлайнов"
        >
          <div className="space-y-2.5 rounded-lg border border-border bg-card p-5">
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-3.5 w-1/2" />
          </div>
          <div className="space-y-2.5 rounded-lg border border-border bg-card p-5">
            <Skeleton className="h-4 w-2/3" />
            <Skeleton className="h-3.5 w-1/2" />
          </div>
        </div>
      )}

      {state.status === 'error' && (
        <ErrorState
          title="Не удалось загрузить дедлайны"
          description="Проверьте соединение и попробуйте ещё раз."
          onRetry={onRetry}
          retryVariant="outline"
          isRetrying={state.isFetching}
        />
      )}

      {state.status === 'success' && state.data.length === 0 && (
        <EmptyState
          title="Ближайших дедлайнов нет"
          description="Здесь появятся задания со сроком сдачи."
        />
      )}

      {state.status === 'success' && state.data.length > 0 && (
        <ul role="list" className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {state.data.map((deadline) => (
            <li key={deadline.assignment_id} className="min-w-0">
              <DeadlineCard deadline={deadline} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
