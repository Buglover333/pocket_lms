import type { CourseItem } from '@/features/dashboard/api/types';
import { CourseCard } from '@/features/dashboard/components/CourseCard';

export interface CoursesSectionProps {
  title: string;
  courses: CourseItem[];
}

export function CoursesSection({ title, courses }: CoursesSectionProps) {
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold text-foreground">{title}</h2>
      <ul role="list" className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {courses.map((course) => (
          <li key={course.id} className="min-w-0">
            <CourseCard course={course} />
          </li>
        ))}
      </ul>
    </section>
  );
}
