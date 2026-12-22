import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest';
import { CoursePlaceholderPage } from '@/pages/CoursePlaceholderPage';
import { ROUTES } from '@/shared/config/routes';

vi.mock('@/features/auth/AuthContext', () => ({
  useAuth: () => ({
    user: { first_name: 'Анна', last_name: 'Орлова' },
    logout: vi.fn(),
  }),
}));

const id = '682860fc-a325-4044-98aa-12de5eab009d';
const material = {
  id: '60cce7c7-62c0-4790-acd6-3aea84e93f41',
  title: 'Введение',
  files: [
    { file_type: 'document', mime_type: 'application/pdf' },
    { file_type: 'link' },
  ],
};
const assignment = {
  id: '9128948d-122f-4cab-bbee-cf6a6829d973',
  title: 'Практика',
};
const course = {
  title: 'Базы данных',
  description: 'Основы SQL',
  author_first_name: 'Ирина',
  author_last_name: 'Волкова',
  role: 'owner',
  invite_code: 'SQL12345',
};

function query(request: Request, key = 'course_id', expected = id) {
  return new URL(request.url).searchParams.get(key) === expected;
}
const server = setupServer(
  http.get('*/api/get_course_data', ({ request }) =>
    query(request) ? HttpResponse.json(course) : HttpResponse.error(),
  ),
  http.get('*/api/get_materials', ({ request }) =>
    query(request) ? HttpResponse.json({ items: [] }) : HttpResponse.error(),
  ),
  http.get('*/api/get_assignments', ({ request }) =>
    query(request) ? HttpResponse.json([]) : HttpResponse.error(),
  ),
);

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function openCourse() {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={['/courses/' + id]}>
      <Routes>
        <Route path={ROUTES.COURSE} element={<CoursePlaceholderPage />} />
      </Routes>
    </MemoryRouter>,
  );
  return user;
}

it('loads the owner view, copies the invite and links back', async () => {
  const user = openCourse();
  expect(screen.getByRole('status', { name: 'Загрузка' })).toBeVisible();
  expect(
    await screen.findByRole('heading', { name: 'Базы данных' }),
  ).toBeVisible();
  expect(screen.getByText('Основы SQL')).toBeVisible();
  expect(await screen.findByText('Заданий пока нет.')).toBeVisible();
  expect(screen.getByText('Автор курса: Ирина Волкова')).toBeVisible();
  await user.click(screen.getByRole('tab', { name: 'Материалы' }));
  expect(await screen.findByText('Материалов пока нет.')).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Скопировать код' }));
  expect(await navigator.clipboard.readText()).toBe(course.invite_code);
  expect(screen.getByRole('link', { name: 'Мои курсы' })).toHaveAttribute(
    'href',
    ROUTES.DASHBOARD,
  );
});

it.each(['student', 'teacher', null])(
  'hides owner controls for %s and opens material details',
  async (role) => {
    server.use(
      http.get('*/api/get_course_data', () =>
        HttpResponse.json({ ...course, role }),
      ),
      http.get('*/api/get_materials', () =>
        HttpResponse.json({ items: [material] }),
      ),
      http.get('*/api/get_assignments', () => HttpResponse.json([assignment])),
      http.get('*/api/get_material_data', ({ request }) =>
        query(request, 'material_id', material.id)
          ? HttpResponse.json({
              material: { ...material, content_markdown: 'Конспект' },
              files: [
                {
                  id: 'f',
                  url: 'https://example.org/doc',
                  file_name: 'Лекция',
                },
              ],
            })
          : HttpResponse.error(),
      ),
    );
    const user = openCourse();
    expect(
      await screen.findByRole('link', { name: /Практика/ }),
    ).toHaveAttribute('href', '/assignments/' + assignment.id);
    expect(screen.queryByText(course.invite_code)).toBeNull();
    expect(screen.queryByRole('button', { name: /Создать/ })).toBeNull();
    await user.click(screen.getByRole('tab', { name: 'Материалы' }));
    expect(await screen.findByText('Файл PDF · Ссылка')).toBeVisible();
    await user.click(await screen.findByText(material.title));
    expect(await screen.findByText('Конспект')).toBeVisible();
    expect(screen.getByRole('link', { name: 'Лекция' })).toHaveAttribute(
      'href',
      'https://example.org/doc',
    );
  },
);

it('retries failed course and materials requests independently', async () => {
  const fail = () => new HttpResponse(null, { status: 500 });
  server.use(
    http.get('*/api/get_course_data', fail, { once: true }),
    http.get('*/api/get_materials', fail, { once: true }),
  );
  const user = openCourse();
  await user.click(await screen.findByText('Повторить'));
  expect(await screen.findByText('Заданий пока нет.')).toBeVisible();
  await user.click(screen.getByRole('tab', { name: 'Материалы' }));
  await user.click(await screen.findByText('Повторить'));
  expect(await screen.findByText('Материалов пока нет.')).toBeVisible();
});

it.each([true, false])(
  'creates and reloads the relevant list (assignment: %s)',
  async (isTask) => {
    const sent = vi.fn();
    const due = '2027-01-20T11:30';
    server.use(
      http.post(
        isTask ? '*/api/create_assignment' : '*/api/create_material',
        async ({ request }) => {
          sent(await request.json());
          server.use(
            isTask
              ? http.get('*/api/get_assignments', () =>
                  HttpResponse.json([assignment]),
                )
              : http.get('*/api/get_materials', () =>
                  HttpResponse.json({ items: [material] }),
                ),
          );
          return HttpResponse.json(isTask ? assignment : material, {
            status: 201,
          });
        },
      ),
    );
    const user = openCourse();
    if (!isTask)
      await user.click(await screen.findByRole('tab', { name: 'Материалы' }));
    const title = isTask ? assignment.title : material.title;
    await user.click(
      await screen.findByText(isTask ? 'Создать задание' : 'Создать материал'),
    );
    const dialog = within(screen.getByRole('dialog'));
    await user.type(dialog.getByLabelText('Название'), title);
    await user.type(
      dialog.getByLabelText(isTask ? 'Описание задания' : 'Текст материала'),
      'SQL',
    );
    if (isTask)
      await user.type(dialog.getByLabelText(/Критерии/), 'Все запросы');
    if (isTask)
      fireEvent.change(dialog.getByLabelText(/Дедлайн/), {
        target: { value: due },
      });
    await user.click(dialog.getByText('Создать'));
    expect(
      await screen.findByText(isTask ? 'Задание создано' : 'Материал создан'),
    ).toBeVisible();
    expect(sent).toHaveBeenCalledWith({
      discipline_id: id,
      title,
      ...(isTask
        ? {
            description_markdown:
              'SQL\n\n## Критерии оценивания\n\nВсе запросы',
            due_date: new Date(due).toISOString(),
          }
        : { content_markdown: 'SQL' }),
    });
    expect(await screen.findByText(title)).toBeVisible();
  },
);

it.each([
  [
    { submission_status: 'graded', score: 0, max_score: 100 },
    'Оценено · 0/100',
  ],
  [{ submission_status: 'submitted' }, 'Сдано · На проверке'],
  [{ submission_status: 'not_submitted' }, 'Не сдано'],
  [
    { student_count: 7, submitted_count: 5, ungraded_count: 3 },
    'Сдали: 5 из 7 · Проверить: 3',
  ],
])('shows assignment progress %o', async (fields, label) => {
  server.use(
    http.get('*/api/get_assignments', () =>
      HttpResponse.json([{ ...assignment, ...fields }]),
    ),
  );
  openCourse();
  expect(await screen.findByText(label)).toBeVisible();
});
