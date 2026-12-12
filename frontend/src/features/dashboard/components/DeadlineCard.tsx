import { Link } from 'react-router-dom';
import type { DeadlineItem } from '@/features/dashboard/api/types';
import { formatDeadlineDate } from '@/features/dashboard/utils/dateFormat';

export interface DeadlineCardProps {
  deadline: DeadlineItem;
  now?: Date;
}

export function DeadlineCard({ deadline, now }: DeadlineCardProps) {
  const formattedDue = formatDeadlineDate(deadline.due_date, now);

  return (
    <Link
      to={`/assignments/${deadline.assignment_id}`}
      className="group block h-full min-h-20 rounded-lg border border-border bg-card p-5 transition-colors outline-none hover:bg-accent/50 focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      <h3
        className="truncate text-base font-semibold text-card-foreground"
        title={deadline.title}
      >
        {deadline.title}
      </h3>
      <p className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-sm text-muted-foreground">
        <span
          className="max-w-full truncate"
          title={deadline.discipline_title}
        >
          {deadline.discipline_title}
        </span>
        {formattedDue && (
          <>
            <span aria-hidden="true">·</span>
            <span>{formattedDue}</span>
          </>
        )}
        <span
          aria-hidden="true"
          className="transition-transform group-hover:translate-x-0.5"
        >
          →
        </span>
      </p>
    </Link>
  );
}
