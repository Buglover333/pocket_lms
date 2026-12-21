import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/features/auth/AuthContext';
import {
  acceptInvitation,
  createCourse,
} from '@/features/dashboard/api/dashboardApi';
import { CoursesSection } from '@/features/dashboard/components/CoursesSection';
import {
  CreateCourseDialog,
  type CreateCourseFormValues,
} from '@/features/dashboard/components/CreateCourseDialog';
import { DashboardHeader } from '@/features/dashboard/components/DashboardHeader';
import { DashboardSkeleton } from '@/features/dashboard/components/DashboardSkeleton';
import { DeadlinesSection } from '@/features/dashboard/components/DeadlinesSection';
import { JoinCourseDialog } from '@/features/dashboard/components/JoinCourseDialog';
import { RecentSubmissionsSection } from '@/features/dashboard/components/RecentSubmissionsSection';
import { useDashboardData } from '@/features/dashboard/hooks/useDashboardData';
import { getApiErrorMessage } from '@/shared/api/http';
import { EmptyState } from '@/shared/ui/EmptyState';
import { ErrorState } from '@/shared/ui/ErrorState';

export function DashboardPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const [isCreateDialogOpen, setIsCreateDialogOpen] = useState(false);
  const [isJoinDialogOpen, setIsJoinDialogOpen] = useState(false);
  const [roleTab, setRoleTab] = useState<'student' | 'teacher'>('student');

  const {
    courses,
    deadlines,
    recentSubmissions,
    studentCourses,
    teacherCourses,
    refetchCourses,
    refetchDeadlines,
    refetchRecentSubmissions,
  } = useDashboardData(user?.id);

  useEffect(() => {
    document.title = 'Мои курсы — Икс.Класс';
  }, []);

  const userFullName = user
    ? `${user.first_name} ${user.last_name}`.trim()
    : '';

  const isEmptyCourses =
    courses.status === 'success' && courses.data.length === 0;

  const handleLogout = async () => {
    if (isLoggingOut) {
      return;
    }
    setLogoutError(null);
    setIsLoggingOut(true);
    try {
      await logout();
    } catch (error) {
      setLogoutError(
        getApiErrorMessage(
          error,
          'Не удалось завершить сессию на сервере. Проверьте подключение и повторите выход',
        ),
      );
    } finally {
      setIsLoggingOut(false);
    }
  };

  const handleCreateCourse = async (values: CreateCourseFormValues) => {
    if (!user) {
      throw new Error('Пользователь не авторизован');
    }
    const created = await createCourse({
      title: values.title,
      description: values.description,
      status: 'published',
      author_id: user.id,
    });
    void refetchCourses();
    void refetchRecentSubmissions();
    return created;
  };

  const handleJoinCourse = async (rawCode: string) => {
    await acceptInvitation(rawCode);
    void refetchCourses();
    void refetchDeadlines();
  };

  const handleOpenCourse = (courseId: string) => {
    navigate(`/courses/${courseId}`);
  };

  const courseActionButtons = (
    <>
      <Button type="button" size="lg" className="font-semibold" onClick={() => setIsCreateDialogOpen(true)}>
        Создать курс
      </Button>
      <Button
        type="button"
        variant="outline"
        size="lg"
        className="border-input bg-card font-semibold text-primary"
        onClick={() => setIsJoinDialogOpen(true)}
      >
        Присоединиться по коду
      </Button>
    </>
  );

  return (
    <div className="min-h-screen bg-background text-foreground">
      <DashboardHeader
        userFullName={userFullName}
        isLoggingOut={isLoggingOut}
        onLogout={() => void handleLogout()}
      />

      <main className="mx-auto w-full max-w-[1440px] space-y-8 px-5 py-8 sm:px-9">
        {logoutError && (
          <Alert variant="destructive">
            <AlertDescription className="flex w-full flex-wrap items-center justify-between gap-3">
              <span>{logoutError}</span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isLoggingOut}
                onClick={() => void handleLogout()}
              >
                Повторить выход
              </Button>
            </AlertDescription>
          </Alert>
        )}

        <div className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
            Мои курсы
          </h1>
          <div className="flex flex-wrap items-center gap-3">
            {courseActionButtons}
          </div>
        </div>

        {courses.status === 'success' &&
          studentCourses.length > 0 &&
          teacherCourses.length > 0 && (
            <div
              role="tablist"
              aria-label="Фильтр ролей"
              className="flex flex-wrap items-center gap-2"
            >
              <Button
                type="button"
                role="tab"
                aria-selected={roleTab === 'student'}
                variant={roleTab === 'student' ? 'default' : 'outline'}
                className={
                  roleTab === 'student'
                    ? 'font-semibold'
                    : 'bg-card font-semibold text-primary'
                }
                onClick={() => setRoleTab('student')}
              >
                Учусь ({studentCourses.length})
              </Button>
              <Button
                type="button"
                role="tab"
                aria-selected={roleTab === 'teacher'}
                variant={roleTab === 'teacher' ? 'default' : 'outline'}
                className={
                  roleTab === 'teacher'
                    ? 'font-semibold'
                    : 'bg-card font-semibold text-primary'
                }
                onClick={() => setRoleTab('teacher')}
              >
                Преподаю ({teacherCourses.length})
              </Button>
            </div>
          )}

        {courses.status === 'loading' && <DashboardSkeleton />}

        {courses.status === 'error' && (
          <ErrorState
            retryVariant="outline"
            className="pt-4 [&>div:first-child]:bg-card"
            headingLevel="h2"
            title="Не удалось загрузить курсы"
            description="Проверьте соединение и попробуйте ещё раз."
            onRetry={() => void refetchCourses()}
            isRetrying={courses.isFetching}
          />
        )}

        {isEmptyCourses && (
          <EmptyState
            headingLevel="h2"
            title="У вас пока нет курсов"
            description="Создайте первый курс или присоединитесь к существующему по коду."
            className="pt-4 [&>div]:bg-card [&_h2]:text-2xl [&_h2]:font-bold [&_p]:text-base [&_p]:text-foreground"
          />
        )}

        {courses.status === 'success' && courses.data.length > 0 && (
          <div className="space-y-8">
            {studentCourses.length > 0 &&
              (teacherCourses.length === 0 || roleTab === 'student') && (
                <>
                  <DeadlinesSection
                    state={deadlines}
                    onRetry={() => void refetchDeadlines()}
                  />
                  <CoursesSection title="Учусь" courses={studentCourses} />
                </>
              )}

            {teacherCourses.length > 0 &&
              (studentCourses.length === 0 || roleTab === 'teacher') && (
                <>
                  <RecentSubmissionsSection
                    state={recentSubmissions}
                    onRetry={() => void refetchRecentSubmissions()}
                  />
                  <CoursesSection title="Преподаю" courses={teacherCourses} />
                </>
              )}
          </div>
        )}
      </main>

      <CreateCourseDialog
        open={isCreateDialogOpen}
        onOpenChange={setIsCreateDialogOpen}
        onSubmitCourse={handleCreateCourse}
        onOpenCourse={handleOpenCourse}
      />

      <JoinCourseDialog
        open={isJoinDialogOpen}
        onOpenChange={setIsJoinDialogOpen}
        onSubmitCode={handleJoinCourse}
        onOpenCourse={handleOpenCourse}
      />
    </div>
  );
}
