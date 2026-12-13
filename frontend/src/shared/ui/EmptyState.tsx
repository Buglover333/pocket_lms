import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

export interface EmptyStateProps {
  title: string;
  description?: string;
  actions?: ReactNode;
  headingLevel?: 'h2' | 'h3';
  className?: string;
}

export function EmptyState({
  title,
  description,
  actions,
  headingLevel = 'h3',
  className,
}: EmptyStateProps) {
  const Heading = headingLevel;

  return (
    <div className={cn('space-y-4', className)}>
      <div className="rounded-lg border border-border bg-muted/50 p-5">
        <Heading className="text-base font-semibold text-foreground">
          {title}
        </Heading>
        {description && (
          <p className="mt-1.5 text-sm text-muted-foreground">{description}</p>
        )}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center gap-3">{actions}</div>
      )}
    </div>
  );
}
