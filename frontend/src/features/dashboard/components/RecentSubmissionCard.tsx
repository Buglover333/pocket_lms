import { Link } from 'react-router-dom';
import type { RecentSubmissionItem } from '@/features/dashboard/api/types';
import { formatSubmissionDate } from '@/features/dashboard/utils/dateFormat';

export interface RecentSubmissionCardProps {
  submission: RecentSubmissionItem;
  now?: Date;
}

export function RecentSubmissionCard({
  submission,
  now,
}: RecentSubmissionCardProps) {
  const studentName =
    `${submission.student_first_name} ${submission.student_last_name}`.trim();
  const headingText = `${studentName} · ${submission.assignment_title}`;
  const formattedSubmittedAt = formatSubmissionDate(
    submission.submitted_at,
    now,
  );

  return (
    <Link
      to={`/assignments/${submission.assignment_id}?submission=${submission.submission_id}`}
      className="group block h-full min-h-20 rounded-lg border border-border bg-card p-6 transition-colors outline-none hover:bg-accent/50 focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      <h3
        className="truncate text-[19px] font-bold text-card-foreground"
        title={headingText}
      >
        {headingText}
      </h3>
      <p className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-base text-muted-foreground">
        <span
          className="max-w-full truncate"
          title={submission.discipline_title}
        >
          {submission.discipline_title}
        </span>
        {formattedSubmittedAt && (
          <>
            <span aria-hidden="true">·</span>
            <span>{formattedSubmittedAt}</span>
          </>
        )}
        <span aria-hidden="true">·</span>
        <span className="inline-flex items-center gap-1 text-foreground">
          Проверить
          <span
            aria-hidden="true"
            className="transition-transform group-hover:translate-x-0.5"
          >
            →
          </span>
        </span>
      </p>
    </Link>
  );
}
