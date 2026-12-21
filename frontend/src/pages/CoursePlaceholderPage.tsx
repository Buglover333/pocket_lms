import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Copy } from 'lucide-react';
import { z } from 'zod';
import { Button } from '@/components/ui/button';
import { getCourse, type Course } from '@/features/course/api';
import { CourseSection } from '@/features/course/CourseSection';
import { Resource } from '@/features/course/Resource';
import { ROUTES } from '@/shared/config/routes';
import { Brand } from '@/shared/ui/Brand';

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
  const [activeTab, setActiveTab] = useState<'materials' | 'assignments'>(
    'assignments',
  );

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

      <div
        role="tablist"
        aria-label="Разделы курса"
        className="flex flex-wrap items-center gap-2"
      >
        <Button
          type="button"
          role="tab"
          aria-selected={activeTab === 'materials'}
          variant={activeTab === 'materials' ? 'default' : 'outline'}
          className={activeTab === 'materials' ? 'font-semibold' : 'bg-card font-semibold text-primary'}
          onClick={() => setActiveTab('materials')}
        >
          Материалы
        </Button>
        <Button
          type="button"
          role="tab"
          aria-selected={activeTab === 'assignments'}
          variant={activeTab === 'assignments' ? 'default' : 'outline'}
          className={activeTab === 'assignments' ? 'font-semibold' : 'bg-card font-semibold text-primary'}
          onClick={() => setActiveTab('assignments')}
        >
          Задания
        </Button>
      </div>

      {activeTab === 'materials' ? (
        <CourseSection key="materials" courseId={id} owner={owner} />
      ) : (
        <CourseSection key="assignments" courseId={id} owner={owner} assignment />
      )}
    </>
  );
}

export function CoursePlaceholderPage() {
  const { courseId = '' } = useParams();

  useEffect(() => {
    document.title = 'Икс.Класс';
  }, []);

  return (
    <>
      <header className="border-b bg-header">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-5 py-5 sm:px-9 sm:py-8">
          <Link
            to={ROUTES.DASHBOARD}
            className="inline-flex min-h-9 items-center gap-3 rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            <Brand />
          </Link>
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
          <Resource
            key={courseId}
            id={courseId}
            load={getCourse}
            label="курс"
            renderError={(status) => {
              if (status === 403) {
                return (
                  <div className="mx-auto w-full max-w-sm space-y-4 rounded-lg border bg-card p-6 text-center">
                    <h1 className="text-2xl font-semibold">403 — Нет доступа</h1>
                    <p className="text-sm text-muted-foreground">
                      У вас недостаточно прав для просмотра этого курса.
                    </p>
                    <Button asChild className="w-full">
                      <Link to={ROUTES.DASHBOARD}>Вернуться на главную</Link>
                    </Button>
                  </div>
                );
              }
              if (status === 404) {
                return (
                  <div className="mx-auto w-full max-w-sm space-y-4 rounded-lg border bg-card p-6 text-center">
                    <h1 className="text-2xl font-semibold">
                      404 — Курс не найден
                    </h1>
                    <p className="text-sm text-muted-foreground">
                      Запрошенный курс не существует или был удалён.
                    </p>
                    <Button asChild className="w-full">
                      <Link to={ROUTES.DASHBOARD}>Вернуться на главную</Link>
                    </Button>
                  </div>
                );
              }
              return null;
            }}
          >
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
