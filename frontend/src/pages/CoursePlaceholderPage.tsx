import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Copy } from 'lucide-react';
import { z } from 'zod';
import { Button } from '@/components/ui/button';
import { getCourse, type Course } from '@/features/course/api';
import { CourseSection } from '@/features/course/CourseSection';
import { Resource } from '@/features/course/Resource';
import { ROUTES } from '@/shared/config/routes';
import { useAuth } from '@/features/auth/AuthContext';
import { DashboardHeader } from '@/features/dashboard/components/DashboardHeader';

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
  const [expanded, setExpanded] = useState(false);
  const author = [course.author_first_name, course.author_last_name]
    .filter(Boolean)
    .join(' ');
  const owner = course.role === 'owner';
  const [activeTab, setActiveTab] = useState<'materials' | 'assignments'>(
    'assignments',
  );

  return (
    <>
      <div className="space-y-4">
        <nav
          aria-label="Хлебные крошки"
          className="text-[15px] text-muted-foreground"
        >
          <Link className="hover:underline" to={ROUTES.DASHBOARD}>
            Мои курсы
          </Link>
          <span aria-hidden> / </span>
          <span aria-current="page">{course.title}</span>
        </nav>
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="min-w-0 max-w-4xl space-y-3">
            <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
              {course.title}
            </h1>
            {author && (
              <p className="text-[17px] font-medium text-muted-foreground">
                Автор курса: {author}
              </p>
            )}
            {course.description && (
              <>
                <p className="whitespace-pre-wrap text-[17px] font-medium">
                  {!expanded && course.description.length > 150
                    ? course.description.slice(0, 150) + '…'
                    : course.description}
                </p>
                {course.description.length > 150 && (
                  <Button
                    variant="outline"
                    aria-expanded={expanded}
                    className="h-10 bg-card text-primary"
                    onClick={() => setExpanded(!expanded)}
                  >
                    {expanded ? 'Свернуть описание' : 'Раскрыть описание'}
                  </Button>
                )}
              </>
            )}
          </div>
          {owner && course.invite_code && (
            <InviteCode code={course.invite_code} />
          )}
        </div>
      </div>

      <div
        role="tablist"
        aria-label="Разделы курса"
        className="flex flex-wrap items-center gap-3"
      >
        <Button
          type="button"
          role="tab"
          aria-selected={activeTab === 'materials'}
          variant={activeTab === 'materials' ? 'default' : 'outline'}
          className={
            activeTab === 'materials'
              ? 'h-10 font-semibold'
              : 'h-10 bg-card font-semibold text-primary'
          }
          onClick={() => setActiveTab('materials')}
        >
          Материалы
        </Button>
        <Button
          type="button"
          role="tab"
          aria-selected={activeTab === 'assignments'}
          variant={activeTab === 'assignments' ? 'default' : 'outline'}
          className={
            activeTab === 'assignments'
              ? 'h-10 font-semibold'
              : 'h-10 bg-card font-semibold text-primary'
          }
          onClick={() => setActiveTab('assignments')}
        >
          Задания
        </Button>
      </div>

      {activeTab === 'materials' ? (
        <CourseSection key="materials" courseId={id} owner={owner} />
      ) : (
        <CourseSection
          key="assignments"
          courseId={id}
          owner={owner}
          assignment
        />
      )}
    </>
  );
}

export function CoursePlaceholderPage() {
  const { user, logout } = useAuth();
  const [loggingOut, setLoggingOut] = useState(false);
  const { courseId = '' } = useParams();

  useEffect(() => {
    document.title = 'Икс.Класс';
  }, []);

  return (
    <>
      <DashboardHeader
        userFullName={[user?.first_name, user?.last_name]
          .filter(Boolean)
          .join(' ')}
        isLoggingOut={loggingOut}
        onLogout={async () => {
          setLoggingOut(true);
          try {
            await logout();
          } finally {
            setLoggingOut(false);
          }
        }}
      />
      <main className="mx-auto grid max-w-[1440px] gap-6 px-5 py-10 wrap-anywhere sm:px-11">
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
                    <h1 className="text-2xl font-semibold">
                      403 — Нет доступа
                    </h1>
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
