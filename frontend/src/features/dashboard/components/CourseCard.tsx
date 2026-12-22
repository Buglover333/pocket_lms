import { Link } from 'react-router-dom';
import type { CourseItem } from '@/features/dashboard/api/types';

export interface CourseCardProps {
  course: CourseItem;
}

export function CourseCard({ course }: CourseCardProps) {
  const description = course.description?.trim() ?? '';
  const authorName =
    `${course.author_first_name} ${course.author_last_name}`.trim();

  return (
    <Link
      to={`/courses/${course.id}`}
      className="group flex h-full min-h-24 flex-col rounded-lg border border-border bg-card p-6 transition-colors outline-none hover:bg-accent/50 focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      <h3
        className="line-clamp-1 text-[22px] font-bold text-card-foreground"
        title={course.title}
      >
        {course.title}
      </h3>
      {description && (
        <p
          className="mt-1.5 line-clamp-2 text-[17px] font-medium"
          title={description}
        >
          {description}
        </p>
      )}
      <p
        className="mt-auto truncate pt-1 text-[15px] text-muted-foreground"
        title={`Автор: ${authorName}`}
      >
        Автор: {authorName}
      </p>
    </Link>
  );
}
