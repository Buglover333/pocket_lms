import { Link, useParams } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { ROUTES } from '@/shared/config/routes';

export function CoursePlaceholderPage() {
  const { courseId } = useParams();

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-2xl flex-col items-start justify-center gap-4 px-6 py-12">
      <h1 className="text-2xl font-semibold text-foreground">Страница курса</h1>
      <p className="text-sm text-muted-foreground">
        Раздел курса находится в разработке
        {courseId ? ` (ID: ${courseId})` : ''}.
      </p>
      <Button asChild variant="outline">
        <Link to={ROUTES.DASHBOARD}>Вернуться к курсам</Link>
      </Button>
    </main>
  );
}
