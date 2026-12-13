import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { useLocation } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/features/auth/AuthContext';
import { AuthField } from '@/features/auth/components/AuthField';
import { AuthLayout } from '@/features/auth/components/AuthLayout';
import { mapAuthError } from '@/features/auth/mapAuthError';
import { loginSchema } from '@/features/auth/schemas';
import type { LoginPayload } from '@/shared/api/types';

export function LoginPage() {
  const { login } = useAuth();
  const { state } = useLocation();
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
    } catch (error) {
      setError('root.server', {
        message: mapAuthError(error, 'Не удалось войти. Попробуйте ещё раз.'),
      });
    }
  };

  return (
    <AuthLayout
      mode="login"
      error={errors.root?.server?.message}
      notice={state?.registeredEmail && !isSubmitted
        ? 'Аккаунт создан. Введите пароль, чтобы войти.'
        : undefined}
    >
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
            {...register('password')}
          />
          <p className="text-sm text-muted-foreground wrap-anywhere">
            Забыли пароль? Обратитесь к администратору
            <span className="block font-medium text-foreground">alison.dl.333@gmail.com</span>
          </p>
          <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? 'Входим…' : 'Войти'}
          </Button>
        </fieldset>
      </form>
    </AuthLayout>
  );
}
