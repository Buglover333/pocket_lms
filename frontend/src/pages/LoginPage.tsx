import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/features/auth/AuthContext';
import { AuthField } from '@/features/auth/components/AuthField';
import { AuthLayout } from '@/features/auth/components/AuthLayout';
import { loginSchema } from '@/features/auth/schemas';
import { getApiErrorMessage } from '@/shared/api/http';
import type { LoginPayload } from '@/shared/api/types';
import { ROUTES } from '@/shared/config/routes';

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const { state } = useLocation();
  const from = state?.from;
  const {
    register, handleSubmit, setError,
    formState: { errors, isSubmitting, isSubmitted },
  } = useForm<LoginPayload>({
    resolver: zodResolver(loginSchema),
    mode: 'onTouched',
    defaultValues: { email: state?.registeredEmail ?? '', password: '' },
  });

  const onSubmit = async (values: LoginPayload) => {
    try {
      await login(values);
      navigate(from?.pathname ? {
        pathname: from.pathname, search: from.search, hash: from.hash,
      } : ROUTES.DASHBOARD, { replace: true });
    } catch (error) {
      setError('root.server', {
        message: getApiErrorMessage(error, 'Не удалось войти. Попробуйте ещё раз.'),
      });
    }
  };

  return (
    <AuthLayout mode="login" error={errors.root?.server?.message}>
      {state?.registeredEmail && !isSubmitted && (
        <Alert role="status">
          <AlertDescription>Аккаунт создан. Введите пароль, чтобы войти.</AlertDescription>
        </Alert>
      )}
      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <fieldset className="min-w-0 space-y-5" disabled={isSubmitting}>
          <AuthField
            id="login-email"
            label="Email"
            type="email"
            placeholder="student@mail.ru"
            autoComplete="email"
            autoCapitalize="none"
            spellCheck={false}
            error={errors.email?.message}
            {...register('email')}
          />
          <AuthField
            id="login-password"
            label="Пароль"
            type="password"
            autoComplete="current-password"
            error={errors.password?.message}
            action={
              <Link to={ROUTES.RESET_PASSWORD} className="text-muted-foreground underline-offset-4 hover:underline">
                Забыли пароль?
              </Link>
            }
            {...register('password')}
          />
          <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? 'Входим…' : 'Войти'}
          </Button>
        </fieldset>
      </form>
    </AuthLayout>
  );
}
