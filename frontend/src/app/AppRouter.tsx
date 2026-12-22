import { Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from '@/features/auth/ProtectedRoute';
import { PublicOnlyRoute } from '@/features/auth/PublicOnlyRoute';
import { AssignmentPlaceholderPage } from '@/pages/AssignmentPlaceholderPage';
import { CoursePlaceholderPage } from '@/pages/CoursePlaceholderPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { DemoPage } from '@/pages/DemoPage';
import { ForbiddenPage } from '@/pages/ForbiddenPage';
import { LoginPage } from '@/pages/LoginPage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { RegisterPage } from '@/pages/RegisterPage';
import { ResetPasswordPage } from '@/pages/ResetPasswordPage';
import { ROUTES } from '@/shared/config/routes';

export function AppRouter() {
  return (
    <Routes>
      <Route element={<PublicOnlyRoute />}>
        <Route path={ROUTES.LOGIN} element={<LoginPage />} />
        <Route path={ROUTES.REGISTER} element={<RegisterPage />} />
      </Route>

      <Route path={ROUTES.DEMO} element={<DemoPage />} />
      <Route path={ROUTES.RESET_PASSWORD} element={<ResetPasswordPage />} />

      <Route element={<ProtectedRoute />}>
        <Route path={ROUTES.DASHBOARD} element={<DashboardPage />} />
        <Route path={ROUTES.COURSE} element={<CoursePlaceholderPage />} />
        <Route
          path={ROUTES.ASSIGNMENT}
          element={<AssignmentPlaceholderPage />}
        />
      </Route>

      <Route path={ROUTES.FORBIDDEN} element={<ForbiddenPage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
