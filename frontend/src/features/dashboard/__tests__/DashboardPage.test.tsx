import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { MemoryRouter } from 'react-router-dom';
import {
  afterAll,
  afterEach,
  beforeAll,
  describe,
  expect,
  it,
  vi,
} from 'vitest';
import { AppRouter } from '@/app/AppRouter';
import { AuthContext, type AuthContextValue } from '@/features/auth/AuthContext';
import type {
  CourseItem,
  DeadlineItem,
  RecentSubmissionItem,
} from '@/features/dashboard/api/types';
import type { UserProfile } from '@/shared/api/types';
import { ROUTES } from '@/shared/config/routes';

const server = setupServer();

const mockUser: UserProfile = {
  id: '00000000-0000-4000-8000-000000000042',
  email: 'anna@example.com',
  first_name: 'Анна',
  last_name: 'Орлова',
  middle_name: null,
  avatar_id: null,
  is_active: true,
  is_admin: false,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: null,
};

const studentCourseDb: CourseItem = {
  id: 'course-db',
  title: 'Базы данных',
  discipline_type: 'module',
  status: 'published',
  description: 'Проектирование таблиц и запросы SQL',
  ends_at: null,
  module_id: null,
  author_id: 'author-1',
  cover_file_id: null,
  created_at: '2026-10-10T10:00:00Z',
  updated_at: null,
  role: 'student',
  team_id: null,
  author_first_name: 'Ирина',
  author_last_name: 'Волкова',
};

const studentCourseNet: CourseItem = {
  id: 'course-net',
  title: 'Компьютерные сети',
  discipline_type: 'module',
  status: 'published',
  description: 'Протоколы и сетевые службы',
  ends_at: null,
  module_id: null,
  author_id: 'author-2',
  cover_file_id: null,
  created_at: '2026-10-11T10:00:00Z',
  updated_at: null,
  role: 'student',
  team_id: null,
  author_first_name: 'Егор',
  author_last_name: 'Павлов',
};

const teacherCourseAlgo: CourseItem = {
  id: 'course-algo',
  title: 'Основы алгоритмов',
  discipline_type: 'module',
  status: 'published',
  description: 'Задачи и разбор решений',
  ends_at: null,
  module_id: null,
  author_id: mockUser.id,
  cover_file_id: null,
  created_at: '2026-10-12T10:00:00Z',
  updated_at: null,
  role: 'owner',
  team_id: null,
  author_first_name: 'Анна',
  author_last_name: 'Орлова',
};

const sampleDeadline: DeadlineItem = {
  assignment_id: 'asgn-sql-3',
  title: 'Лабораторная № 3. Запросы SQL',
  due_date: '2026-12-12T20:59:00Z',
  discipline_id: 'course-db',
  discipline_title: 'Базы данных',
  course_role: 'student',
  submission_status: 'not_submitted',
};

const sampleSubmission: RecentSubmissionItem = {
  submission_id: 'sub-1',
  assignment_id: 'asgn-algo-2',
  assignment_title: 'Практика № 2',
  discipline_id: 'course-algo',
  discipline_title: 'Основы алгоритмов',
  student_id: 'student-1',
  student_first_name: 'Мария',
  student_last_name: 'Лебедева',
  submitted_at: '2026-12-12T07:35:00Z',
  is_late: false,
  status: 'submitted',
};

function renderDashboard(authOverrides: Partial<AuthContextValue> = {}) {
  const authValue: AuthContextValue = {
    status: 'authenticated',
    user: mockUser,
    isAuthenticated: true,
    login: vi.fn(),
    loginDemo: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
    checkSession: vi.fn().mockResolvedValue(mockUser),
    ...authOverrides,
  };

  return render(
    <MemoryRouter initialEntries={[ROUTES.DASHBOARD]}>
      <AuthContext.Provider value={authValue}>
        <AppRouter />
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

beforeAll(() => {
  server.listen({ onUnhandledFrame: 'error' });
});

afterEach(() => {
  server.resetHandlers();
  vi.restoreAllMocks();
});

afterAll(() => {
  server.close();
});

describe('DashboardPage', () => {
  it('shows initial skeletons while courses are loading, then renders dual-role sections in order', async () => {
    let resolveCourses!: () => void;
    const coursesGate = new Promise<void>((resolve) => {
      resolveCourses = resolve;
    });
    const requestedUrls: string[] = [];

    server.use(
      http.get('*/get_courses', async ({ request }) => {
        requestedUrls.push(request.url);
        await coursesGate;
        return HttpResponse.json([
          studentCourseDb,
          studentCourseNet,
          teacherCourseAlgo,
        ]);
      }),
      http.get('*/deadlines', ({ request }) => {
        requestedUrls.push(request.url);
        return HttpResponse.json([sampleDeadline]);
      }),
      http.get('*/submissions/recent', ({ request }) => {
        requestedUrls.push(request.url);
        return HttpResponse.json([sampleSubmission]);
      }),
    );

    renderDashboard();

    expect(screen.getByRole('link', { name: 'Икс.Класс' })).toBeInTheDocument();
    expect(document.title).toBe('Мои курсы — Икс.Класс');
    expect(screen.getByText('Анна Орлова')).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { level: 1, name: 'Мои курсы' }),
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText('Загрузка данных дашборда'),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Создать курс' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Присоединиться по коду' }),
    ).toBeInTheDocument();

    // Verify all 3 requests started in parallel before courses resolved.
    await waitFor(() => {
      expect(requestedUrls).toHaveLength(3);
    });
    expect(requestedUrls.some((url) => url.includes(`user_id=${mockUser.id}`))).toBe(true);
    expect(
      requestedUrls.some(
        (url) =>
          url.includes('/deadlines') &&
          url.includes('role=student') &&
          url.includes('only_unsubmitted=true') &&
          url.includes('limit=10'),
      ),
    ).toBe(true);
    expect(
      requestedUrls.some(
        (url) =>
          url.includes('/submissions/recent') &&
          url.includes('limit=10') &&
          url.includes('only_ungraded=true'),
      ),
    ).toBe(true);

    resolveCourses();

    await waitFor(() => {
      expect(screen.getByText('Лабораторная № 3. Запросы SQL')).toBeInTheDocument();
    });

    const sectionHeadings = screen
      .getAllByRole('heading', { level: 2 })
      .map((heading) => heading.textContent);
    expect(sectionHeadings).toEqual([
      'Ближайшие дедлайны',
      'Учусь',
    ]);

    expect(
      screen.getByRole('link', { name: /Лабораторная № 3\. Запросы SQL/ }),
    ).toHaveAttribute('href', '/assignments/asgn-sql-3');
    await userEvent.click(screen.getByRole('tab', {name: /Преподаю/}));
    expect(screen.getAllByRole('heading', { level: 2 }).map(h => h.textContent))
      .toEqual(['Новые сданные работы', 'Преподаю']);
    expect(
      screen.getByRole('link', { name: /Мария Лебедева · Практика № 2/ }),
    ).toHaveAttribute('href', '/assignments/asgn-algo-2?submission=sub-1');
    const teachingSection = screen
      .getByRole('heading', { level: 2, name: 'Преподаю' })
      .closest('section');
    expect(teachingSection).not.toBeNull();
    expect(
      within(teachingSection!).getByRole('link', { name: /Основы алгоритмов/ }),
    ).toHaveAttribute('href', '/courses/course-algo');
  });

  it('hides teacher sections when user has only student courses', async () => {
    server.use(
      http.get('*/get_courses', () =>
        HttpResponse.json([studentCourseDb, studentCourseNet]),
      ),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
    );

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('Ближайших дедлайнов нет')).toBeInTheDocument();
    });

    expect(
      screen.getByText('Здесь появятся задания со сроком сдачи.'),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { level: 2, name: 'Учусь' }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { level: 2, name: 'Новые сданные работы' }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { level: 2, name: 'Преподаю' }),
    ).not.toBeInTheDocument();
  });

  it('hides student sections when user has only teacher/owner courses', async () => {
    server.use(
      http.get('*/get_courses', () => HttpResponse.json([teacherCourseAlgo])),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
    );

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('Новых сданных работ нет')).toBeInTheDocument();
    });

    expect(
      screen.getByText('Здесь появятся решения студентов, ожидающие проверки.'),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { level: 2, name: 'Преподаю' }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { level: 2, name: 'Ближайшие дедлайны' }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { level: 2, name: 'Учусь' }),
    ).not.toBeInTheDocument();
  });

  it('renders empty state with a single pair of action buttons below the card when user has 0 courses', async () => {
    server.use(
      http.get('*/get_courses', () => HttpResponse.json([])),
      http.get('*/deadlines', () => HttpResponse.json([sampleDeadline])),
      http.get('*/submissions/recent', () =>
        HttpResponse.json([sampleSubmission]),
      ),
    );

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('У вас пока нет курсов')).toBeInTheDocument();
    });

    expect(
      screen.getByText(
        'Создайте первый курс или присоединитесь к существующему по коду.',
      ),
    ).toBeInTheDocument();
    expect(
      screen.getAllByRole('button', { name: 'Создать курс' }),
    ).toHaveLength(1);
    expect(
      screen.getAllByRole('button', { name: 'Присоединиться по коду' }),
    ).toHaveLength(1);
    expect(
      screen.queryByRole('heading', { level: 2, name: 'Ближайшие дедлайны' }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('heading', { level: 2, name: 'Новые сданные работы' }),
    ).not.toBeInTheDocument();
  });

  it('renders global ErrorState when get_courses fails and recovers on Retry', async () => {
    let attempts = 0;
    server.use(
      http.get('*/get_courses', () => {
        attempts += 1;
        if (attempts === 1) {
          return HttpResponse.json({ detail: 'DB error' }, { status: 500 });
        }
        return HttpResponse.json([studentCourseDb]);
      }),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
    );

    renderDashboard();

    await waitFor(() => {
      expect(
        screen.getByText('Не удалось загрузить курсы'),
      ).toBeInTheDocument();
    });

    const user = userEvent.setup();
    const retry = screen.getByRole('button', { name: 'Повторить' });
    expect(retry).toHaveAttribute('data-variant', 'outline');
    await user.click(retry);

    await waitFor(() => {
      expect(screen.getByText('Базы данных')).toBeInTheDocument();
    });
    expect(attempts).toBe(2);
  });

  it('keeps courses visible when deadlines and recent submissions temporarily return 404, and retries each locally', async () => {
    let deadlineCalls = 0;
    let submissionCalls = 0;

    server.use(
      http.get('*/get_courses', () =>
        HttpResponse.json([studentCourseDb, teacherCourseAlgo]),
      ),
      http.get('*/deadlines', () => {
        deadlineCalls += 1;
        if (deadlineCalls === 1) {
          return HttpResponse.json({ detail: 'Not Found' }, { status: 404 });
        }
        return HttpResponse.json([sampleDeadline]);
      }),
      http.get('*/submissions/recent', () => {
        submissionCalls += 1;
        if (submissionCalls === 1) {
          return HttpResponse.json({ detail: 'Not Found' }, { status: 404 });
        }
        return HttpResponse.json([sampleSubmission]);
      }),
    );

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('Базы данных')).toBeInTheDocument();
      expect(
        screen.getByText('Не удалось загрузить дедлайны'),
      ).toBeInTheDocument();
    });

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', {name:'Повторить'}));
    await waitFor(() => {
      expect(
        screen.getByText('Лабораторная № 3. Запросы SQL'),
      ).toBeInTheDocument();
    });
    expect(deadlineCalls).toBe(2);
    expect(submissionCalls).toBe(1);
    await user.click(screen.getByRole('tab', {name: /Преподаю/}));
    expect(screen.getByText('Основы алгоритмов')).toBeVisible();
    expect(screen.getByText('Не удалось загрузить сданные работы')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Повторить' }));
    await waitFor(() => {
      expect(
        screen.getByText('Мария Лебедева · Практика № 2'),
      ).toBeInTheDocument();
    });
    expect(submissionCalls).toBe(2);
  });

  it('validates, preserves inputs on error, creates a course, copies invite code, revalidates, and navigates', async () => {
    let createAttempt = 0;
    let createBody: Record<string, unknown> | null = null;
    const coursesList: CourseItem[] = [];

    server.use(
      http.get('*/get_courses', () => HttpResponse.json(coursesList)),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
      http.post('*/create_course', async ({ request }) => {
        createAttempt += 1;
        createBody = (await request.json()) as Record<string, unknown>;
        if (createAttempt === 1) {
          return HttpResponse.json({ detail: 'Server error' }, { status: 500 });
        }
        const created: CourseItem = {
          id: 'course-new-1',
          title: String(createBody.title),
          discipline_type: 'module',
          status: 'published',
          description: (createBody.description as string | null) ?? null,
          ends_at: null,
          module_id: null,
          author_id: mockUser.id,
          cover_file_id: null,
          created_at: '2026-12-12T12:00:00Z',
          updated_at: null,
          role: 'owner',
          team_id: null,
          author_first_name: mockUser.first_name,
          author_last_name: mockUser.last_name,
        };
        coursesList.push(created);
        return HttpResponse.json(
          { ...created, invite_code: 'B7K4P2MX' },
          { status: 201 },
        );
      }),
    );

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('У вас пока нет курсов')).toBeInTheDocument();
    });

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Создать курс' }));

    const dialog = screen.getByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: 'Создать' }));

    expect(
      within(dialog).getByText('Введите название курса.'),
    ).toBeInTheDocument();
    expect(within(dialog).getByLabelText('Название курса')).toHaveAttribute(
      'aria-invalid',
      'true',
    );

    await user.type(
      within(dialog).getByLabelText('Название курса'),
      '  Веб-разработка  ',
    );
    await user.type(
      within(dialog).getByLabelText('Описание · необязательно'),
      'Практический курс',
    );
    await user.click(within(dialog).getByRole('button', { name: 'Создать' }));

    // On API error, dialog stays open and form values remain intact.
    await waitFor(() => {
      expect(
        within(dialog).getByText('Не удалось создать курс. Попробуйте ещё раз.'),
      ).toBeInTheDocument();
    });
    expect(within(dialog).getByLabelText('Название курса')).toHaveValue(
      '  Веб-разработка  ',
    );
    expect(
      within(dialog).getByLabelText('Описание · необязательно'),
    ).toHaveValue('Практический курс');

    // Retry succeeds and moves to Step 2 inside the same dialog.
    await user.click(within(dialog).getByRole('button', { name: 'Создать' }));

    await waitFor(() => {
      expect(
        within(dialog).getByRole('heading', { name: 'Курс создан' }),
      ).toBeInTheDocument();
    });
    expect(createBody).toEqual({
      title: 'Веб-разработка',
      description: 'Практический курс',
      status: 'published',
      author_id: mockUser.id,
    });
    expect(
      within(dialog).getByText('Вы преподаватель курса «Веб-разработка».'),
    ).toBeInTheDocument();
    expect(within(dialog).getByTestId('created-invite-code')).toHaveTextContent(
      'B7K4P2MX',
    );

    await user.click(
      within(dialog).getByRole('button', { name: 'Скопировать код' }),
    );
    await waitFor(() => {
      expect(
        within(dialog).getByRole('button', { name: 'Скопировано' }),
      ).toBeInTheDocument();
    });
    expect(await navigator.clipboard.readText()).toBe('B7K4P2MX');

    // Revalidation immediately updates dashboard in the background.
    await waitFor(() => {
      expect(screen.getByText('Веб-разработка')).toBeInTheDocument();
    });

    await user.click(
      within(dialog).getByRole('button', { name: 'Открыть курс' }),
    );
    await waitFor(() => {
      expect(screen.getByText('Страница курса')).toBeInTheDocument();
    });
  });

  it('handles join course errors (403, 404, 409 with Open Course) inline and succeeds on 200 with revalidation', async () => {
    const receivedCodes: string[] = [];
    const coursesList: CourseItem[] = [];

    server.use(
      http.get('*/get_courses', () => HttpResponse.json(coursesList)),
      http.get('*/deadlines', () => HttpResponse.json([])),
      http.get('*/submissions/recent', () => HttpResponse.json([])),
      http.post('*/accept_invitation', ({ request }) => {
        const code = new URL(request.url).searchParams.get('invite_code') ?? '';
        receivedCodes.push(code);

        if (code === 'K3H7M9XP') {
          return HttpResponse.json(
            {
              detail:
                'Запись на курс невозможна: курс не опубликован или находится в архиве',
            },
            { status: 403 },
          );
        }
        if (code === 'MISSING1') {
          return HttpResponse.json(
            { detail: 'Приглашение или код курса не найдены' },
            { status: 404 },
          );
        }
        if (code === 'ALREADY1') {
          return HttpResponse.json(
            {
              detail: 'Вы уже являетесь участником этого курса',
              discipline_id: 'course-existing-99',
            },
            { status: 409 },
          );
        }

        coursesList.push(studentCourseDb);
        return HttpResponse.json({
          invitation_id: null,
          discipline_id: studentCourseDb.id,
          module_id: null,
          course_ids: [studentCourseDb.id],
          role: 'student',
          already_accepted: false,
        });
      }),
    );

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('У вас пока нет курсов')).toBeInTheDocument();
    });

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Присоединиться по коду' }));

    const dialog = screen.getByRole('dialog');
    const input = within(dialog).getByLabelText('Инвайт-код');
    expect(within(dialog).getByText('8 символов')).toBeInTheDocument();

    // Empty submit shows inline error
    await user.click(within(dialog).getByRole('button', { name: 'Присоединиться' }));
    expect(within(dialog).getByText('Введите инвайт-код.')).toBeInTheDocument();
    expect(input).toHaveAttribute('aria-invalid', 'true');

    // 403 closed course
    await user.type(input, '  k3h7m9xp  ');
    await user.click(within(dialog).getByRole('button', { name: 'Присоединиться' }));
    await waitFor(() => {
      expect(
        within(dialog).getByText('Курс закрыт для вступления.'),
      ).toBeInTheDocument();
    });
    expect(receivedCodes[0]).toBe('K3H7M9XP');
    expect(input).toHaveValue('  k3h7m9xp  ');

    // 404 not found
    await user.clear(input);
    await user.type(input, 'missing1');
    await user.click(within(dialog).getByRole('button', { name: 'Присоединиться' }));
    await waitFor(() => {
      expect(
        within(dialog).getByText(
          'Курс с таким кодом не найден или приглашение недействительно.',
        ),
      ).toBeInTheDocument();
    });

    // 200 success closes dialog and revalidates courses
    const personalToken = 'PersonalToken_AbCdEfGhIjKlMnOpQrSt';
    await user.clear(input);
    await user.type(input, personalToken);
    await user.click(within(dialog).getByRole('button', { name: 'Присоединиться' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(screen.getByText('Базы данных')).toBeInTheDocument();
    });
    expect(receivedCodes[2]).toBe(personalToken);

    // 409 already member shows inline Open Course button that navigates
    await user.click(screen.getByRole('button', { name: 'Присоединиться по коду' }));
    const secondDialog = screen.getByRole('dialog');
    await user.type(
      within(secondDialog).getByLabelText('Инвайт-код'),
      'already1',
    );
    await user.click(
      within(secondDialog).getByRole('button', { name: 'Присоединиться' }),
    );

    await waitFor(() => {
      expect(
        within(secondDialog).getByText('Вы уже состоите в этом курсе.'),
      ).toBeInTheDocument();
    });

    await user.click(
      within(secondDialog).getByRole('button', { name: 'Открыть курс' }),
    );
    await waitFor(() => {
      expect(screen.getByText('Страница курса')).toBeInTheDocument();
    });
  });
});
