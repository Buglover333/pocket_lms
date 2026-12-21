import { Skeleton } from '@/components/ui/skeleton';

export function AssignmentSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Загрузка задания">
      <div className="rounded-[18px] border border-border bg-card p-6 space-y-3">
        <Skeleton className="h-4 w-[62%] rounded-full bg-muted" />
        <Skeleton className="h-4 w-[56%] rounded-full bg-muted" />
        <Skeleton className="h-4 w-[50%] rounded-full bg-muted" />
      </div>
      <div className="rounded-[18px] border border-border bg-card p-6 space-y-3">
        <Skeleton className="h-4 w-[62%] rounded-full bg-muted" />
        <Skeleton className="h-4 w-[56%] rounded-full bg-muted" />
        <Skeleton className="h-4 w-[50%] rounded-full bg-muted" />
      </div>
    </div>
  );
}
