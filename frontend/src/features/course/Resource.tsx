import { useEffect, useState, type ReactNode } from 'react';
import { isAxiosError } from 'axios';
import { Skeleton } from '@/components/ui/skeleton';
import { ErrorState } from '@/shared/ui/ErrorState';

interface Props<T> {
  id: string;
  load: (id: string, signal: AbortSignal) => Promise<T>;
  label: string;
  renderError?: (status: number | undefined, retry: () => void) => ReactNode;
  children: (data: T) => ReactNode;
}

export function Resource<T>({
  id,
  load,
  label,
  renderError,
  children,
}: Props<T>) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<
    { data: T } | { error: true; status?: number } | 'loading'
  >('loading');

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    load(id, signal).then(
      (data) => {
        if (!signal.aborted) setState({ data });
      },
      (err: unknown) => {
        if (!signal.aborted) {
          const status = isAxiosError(err) ? err.response?.status : undefined;
          setState({ error: true, status });
        }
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
  if ('error' in state) {
    const retry = () => {
      setState('loading');
      setAttempt((n) => n + 1);
    };
    if (renderError) {
      const custom = renderError(state.status, retry);
      if (custom) return custom;
    }
    return (
      <ErrorState
        title={`Не удалось загрузить ${label}`}
        retryVariant="outline"
        onRetry={retry}
      />
    );
  }
  return children(state.data);
}
