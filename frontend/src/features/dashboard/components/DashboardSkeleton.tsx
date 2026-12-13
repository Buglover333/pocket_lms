import { Skeleton } from '@/components/ui/skeleton';

function SectionSkeletonBlock() {
  return (
    <div className="space-y-3 rounded-lg border border-border bg-card p-5">
      <Skeleton className="h-4 w-3/5" />
      <Skeleton className="h-3.5 w-1/2" />
      <Skeleton className="h-3.5 w-2/5" />
    </div>
  );
}

export function DashboardSkeleton() {
  return (
    <div
      className="space-y-8"
      aria-busy="true"
      aria-label="Загрузка данных дашборда"
    >
      <section className="space-y-3" aria-label="Загрузка ближайших дедлайнов">
        <h2 className="text-xl font-semibold text-foreground">
          Ближайшие дедлайны
        </h2>
        <SectionSkeletonBlock />
      </section>

      <section className="space-y-3" aria-label="Загрузка списка курсов">
        <h2 className="text-xl font-semibold text-foreground">Курсы</h2>
        <SectionSkeletonBlock />
      </section>
    </div>
  );
}
