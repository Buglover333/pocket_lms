import { zodResolver } from '@hookform/resolvers/zod';
import axios from 'axios';
import { useForm } from 'react-hook-form';
import { useLocation, useNavigate } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { registerRequest } from '@/features/auth/api';
import { AuthField } from '@/features/auth/components/AuthField';
import { AuthLayout } from '@/features/auth/components/AuthLayout';
import { mapAuthError } from '@/features/auth/mapAuthError';
import { registerSchema } from '@/features/auth/schemas';
import type { RegisterPayload } from '@/shared/api/types';
import { ROUTES } from '@/shared/config/routes';

export function RegisterPage() {
  const navigate = useNavigate();
  const { state } = useLocation();
  const {
    register, handleSubmit, setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterPayload>({
    resolver: zodResolver(registerSchema),
    mode: 'onTouched',
  });

  const onSubmit = async (values: RegisterPayload) => {
    try {
      const account = await registerRequest(values);
      navigate(ROUTES.LOGIN, {
        replace: true,
        state: { registeredEmail: account.email, from: state?.from },
      });
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 409) {
        setError('email', {
          type: 'server',
          message: mapAuthError(error, 'Эта почта уже зарегистрирована.'),
        });
        return;
      }
      setError('root.server', {
        message: mapAuthError(error, 'Не удалось создать аккаунт. Попробуйте ещё раз.'),
      });
    }
  };

  return (
    <AuthLayout mode="register" error={errors.root?.server?.message}>
      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <fieldset className="min-w-0 space-y-3" disabled={isSubmitting}>
          <div className="grid gap-3 sm:grid-cols-2">
            <AuthField
              id="register-first-name"
              label="Имя"
              autoComplete="given-name"
              error={errors.first_name?.message}
              {...register('first_name')}
            />
            <AuthField
              id="register-last-name"
              label="Фамилия"
              autoComplete="family-name"
              error={errors.last_name?.message}
              {...register('last_name')}
            />
          </div>
          <AuthField
            id="register-email"
            label="Email"
            type="email"
            autoComplete="email"
            autoCapitalize="none"
            spellCheck={false}
            placeholder="student@mail.ru"
            hint="Подойдёт почта Яндекса, Mail, VK или Рамблера."
            error={errors.email?.message}
            {...register('email')}
          />
          <AuthField
            id="register-password"
            label="Пароль"
            type="password"
            autoComplete="new-password"
            hint="От 8 до 64 символов, хотя бы одна заглавная буква и цифра."
            error={errors.password?.message}
            {...register('password', { deps: 'password_confirm' })}
          />
          <AuthField
            id="register-confirm"
            label="Подтверждение пароля"
            type="password"
            autoComplete="new-password"
            error={errors.password_confirm?.message}
            {...register('password_confirm')}
          />
          <Button type="submit" size="lg" className="mt-1 w-full font-semibold" disabled={isSubmitting}>
            {isSubmitting ? 'Создаём аккаунт…' : 'Зарегистрироваться'}
          </Button>
        </fieldset>
      </form>
    </AuthLayout>
  );
}
