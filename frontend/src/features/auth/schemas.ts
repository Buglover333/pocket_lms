import { z } from 'zod';

const email = z.string().trim().min(1, 'Введите email')
  .max(255, 'Не больше 255 символов')
  .pipe(z.email({ error: 'Введите корректный email' }));

// Keep in sync with src/backend/schemas/email_policy.py.
const registrationDomains = new Set([
  'yandex.ru', 'ya.ru', 'yandex.com', 'mail.ru', 'inbox.ru', 'list.ru',
  'bk.ru', 'internet.ru', 'vk.com', 'vk.ru', 'rambler.ru', 'lenta.ru',
  'autorambler.ru', 'myrambler.ru', 'ro.ru',
]);

const password = z.string().min(1, 'Введите пароль')
  .refine(value => [...value].length <= 64, 'Не больше 64 символов');

export const loginSchema = z.object({ email, password });

export const registerSchema = z.object({
  first_name: z.string().trim().min(1, 'Введите имя').max(100, 'Не больше 100 символов'),
  last_name: z.string().trim().min(1, 'Введите фамилию').max(100, 'Не больше 100 символов'),
  email: email.refine(
    value => registrationDomains.has(value.split('@')[1]?.toLowerCase()),
    'Используйте почту Яндекса, Mail, VK или Рамблера',
  ),
  password: password
    .refine(value => [...value].length >= 8, 'Минимум 8 символов')
    .regex(/\p{Lu}/u, 'Добавьте заглавную букву')
    .regex(/\p{Nd}/u, 'Добавьте цифру'),
  password_confirm: z.string().min(1, 'Повторите пароль'),
}).refine(data => data.password === data.password_confirm, {
  path: ['password_confirm'],
  message: 'Пароли не совпадают',
});
