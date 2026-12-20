import { useEffect, useState, type ReactNode } from 'react';
import { Skeleton } from '@/components/ui/skeleton';
import { ErrorState } from '@/shared/ui/ErrorState';

interface Props<T> {
  id: string;
  load: (id: string, signal: AbortSignal) => Promise<T>;
  label: string;
  children: (data: T) => ReactNode;
}

export function Resource<T>({ id, load, label, children }: Props<T>) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{ data: T } | 'error' | 'loading'>(
    'loading',
  );

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    load(id, signal).then(
      (data) => {
        if (!signal.aborted) setState({ data });
      },
      () => {
        if (!signal.aborted) setState('error');
      },
    );
    return () => controller.abort();
  }, [id, load, attempt]);

  if (state === 'loading') {
    return (
      <div role="status" aria-label="Загрузка" className="space-y-3">
        <Skeleton className="h-6 w-2/3" />
        <Skeleton className="h-16 w-full" />
      </div>
    );
  }
  if (state === 'error') {
    return (
      <ErrorState
        title={`Не удалось загрузить ${label}`}
        retryVariant="outline"
        onRetry={() => {
          setState('loading');
          setAttempt((n) => n + 1);
        }}
      />
    );
  }
  return children(state.data);
}
