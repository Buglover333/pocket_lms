import { Button } from '@/components/ui/button';

export interface AssignmentErrorProps {
  message?: string;
  onRetry: () => void;
}

export function AssignmentError({
  message = 'Проверьте соединение и повторите попытку.',
  onRetry,
}: AssignmentErrorProps) {
  return (
    <div className="space-y-6">
      <div
        role="alert"
        className="rounded-[18px] border border-border bg-card p-6 space-y-2"
      >
        <h1 className="text-xl font-bold text-destructive">
          Не удалось загрузить задание
        </h1>
        <p className="text-base font-medium text-foreground">{message}</p>
      </div>
      <div>
        <Button type="button" onClick={onRetry}>
          Повторить
        </Button>
      </div>
    </div>
  );
}
