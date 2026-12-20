import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, BookOpen, Copy } from 'lucide-react';
import { z } from 'zod';
import { Button } from '@/components/ui/button';
import { getCourse, type Course } from '@/features/course/api';
import { CourseSection } from '@/features/course/CourseSection';
import { Resource } from '@/features/course/Resource';
import { ROUTES } from '@/shared/config/routes';

const roles = {
  owner: 'Владелец',
  teacher: 'Преподаватель',
  student: 'Студент',
};

function InviteCode({ code }: { code: string }) {
  const [message, setMessage] = useState('');
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setMessage('Код скопирован');
    } catch {
      setMessage('Выделите код и скопируйте вручную.');
    }
  }

  return (
    <div className="grid gap-1 text-sm">
      Код приглашения
      <div className="flex items-center gap-2">
        <span className="select-all text-lg font-bold tracking-wider">
          {code}
        </span>
        <Button
          size="icon"
          variant="ghost"
          aria-label="Скопировать код"
          onClick={copy}
        >
          <Copy />
        </Button>
      </div>
      <span aria-live="polite">{message}</span>
    </div>
  );
}

function CourseContent({ course, id }: { course: Course; id: string }) {
  const owner = course.role === 'owner';
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div className="min-w-0 max-w-3xl space-y-3">
          {course.role && (
            <span className="inline-block rounded-full bg-accent px-3 py-1 text-sm text-accent-foreground">
              {roles[course.role]}
            </span>
          )}
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
            {course.title}
          </h1>
          {course.description && (
            <p className="whitespace-pre-wrap">{course.description}</p>
          )}
        </div>
        {owner && course.invite_code && (
          <InviteCode code={course.invite_code} />
        )}
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <CourseSection courseId={id} owner={owner} />
        <CourseSection courseId={id} owner={owner} assignment />
      </div>
    </>
  );
}

export function CoursePlaceholderPage() {
  const { courseId = '' } = useParams();
  return (
    <>
      <header className="border-b bg-header">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-5 py-5 sm:px-9 sm:py-8">
          <span className="flex items-center gap-3 text-xl font-bold">
            <BookOpen className="size-8 text-primary" aria-hidden />
            Икс.Класс
          </span>
          <Button asChild variant="outline" className="bg-card">
            <Link to={ROUTES.DASHBOARD}>
              <ArrowLeft />
              Вернуться к курсам
            </Link>
          </Button>
        </div>
      </header>
      <main className="mx-auto grid max-w-[1440px] gap-8 px-5 py-8 wrap-anywhere sm:px-9">
        {z.guid().safeParse(courseId).success ? (
          <Resource key={courseId} id={courseId} load={getCourse} label="курс">
            {(course) => <CourseContent course={course} id={courseId} />}
          </Resource>
        ) : (
          <>
            <h1 className="text-3xl font-bold">Страница курса</h1>
            <p role="alert">
              Некорректная ссылка на курс. Откройте его из списка курсов.
            </p>
          </>
        )}
      </main>
    </>
  );
}
