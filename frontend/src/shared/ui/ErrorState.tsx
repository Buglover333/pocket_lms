import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';

export interface ErrorStateProps {
  title: string;
  description?: string;
  onRetry?: () => void;
  retryLabel?: string;
  retryVariant?: 'default' | 'outline';
  isRetrying?: boolean;
  headingLevel?: 'h2' | 'h3';
  className?: string;
}

export function ErrorState({
  title,
  description,
  onRetry,
  retryLabel = 'Повторить',
  retryVariant = 'default',
  isRetrying = false,
  headingLevel = 'h3',
  className,
}: ErrorStateProps) {
  const Heading = headingLevel;

  return (
    <div role="alert" className={cn('space-y-4', className)}>
      <div className="rounded-lg border border-border bg-muted/50 p-5">
        <Heading className="text-base font-semibold text-foreground">
          {title}
        </Heading>
        {description && (
          <p className="mt-1.5 text-sm text-muted-foreground">{description}</p>
        )}
      </div>
      {onRetry && (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            variant={retryVariant}
            disabled={isRetrying}
            onClick={onRetry}
          >
            {isRetrying ? 'Повтор...' : retryLabel}
          </Button>
        </div>
      )}
    </div>
  );
}
