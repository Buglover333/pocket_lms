import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AxiosError, AxiosHeaders } from 'axios';
import { sendComment } from '../comments';
import { AssignmentPage } from '@/pages/AssignmentPage';
import {
  downloadSubmissionFile,
  getAssignmentData,
  getAssignmentStudentSubmissions,
  getSubmissionData,
  getSubmissions,
  gradeSubmission,
  uploadSubmission,
} from '@/features/assignment/api';
import { getCourse } from '@/features/course/api';
import { splitDescriptionMarkdown } from '@/features/assignment/utils';

vi.mock('../comments', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../comments')>()),
  readComments: vi.fn().mockResolvedValue([]),
  sendComment: vi.fn().mockRejectedValue(new Error('offline')),
}));

vi.mock('@/features/auth/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'u1', first_name: 'Анна', last_name: 'Орлова' },
    logout: vi.fn(),
  }),
}));

vi.mock('@/features/assignment/api', () => ({
  getAssignmentData: vi.fn(),
  getAssignmentStudentSubmissions: vi.fn(),
  getSubmissions: vi.fn(),
  getSubmissionData: vi.fn(),
  gradeSubmission: vi.fn(),
  uploadSubmission: vi.fn(),
  downloadSubmissionFile: vi.fn(),
}));

vi.mock('@/features/course/api', () => ({
  getCourse: vi.fn(),
}));

const mockedGetAssignmentData = vi.mocked(getAssignmentData);
const mockedGetTeacherSubmissions = vi.mocked(getAssignmentStudentSubmissions);
const mockedGetSubmissions = vi.mocked(getSubmissions);
const mockedGetSubmissionData = vi.mocked(getSubmissionData);
const mockedGradeSubmission = vi.mocked(gradeSubmission);
const mockedUploadSubmission = vi.mocked(uploadSubmission);
const mockedDownloadFile = vi.mocked(downloadSubmissionFile);
const mockedGetCourse = vi.mocked(getCourse);

const baseAssignment = {
  id: 'a1',
  discipline_id: 'c1',
  lesson_id: null,
  title: 'Лабораторная № 3. Запросы SQL',
  description_markdown:
    'Напишите три SQL-запроса к учебной базе.\n\n## Критерии оценивания\nВерные результаты — 60 баллов',
  max_score: 100,
  due_date: '2026-12-12T20:59:00Z',
  template_file_id: null,
  created_by: 't1',
  created_at: '2026-12-01T10:00:00Z',
  updated_at: null,
};

function renderPage(path = '/assignments/a1') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/assignments/:assignmentId" element={<AssignmentPage />} />
        <Route path="/" element={<div>Дашборд</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('splitDescriptionMarkdown', () => {
  it('splits task text and criteria heading', () => {
    const parsed = splitDescriptionMarkdown(
      baseAssignment.description_markdown,
    );
    expect(parsed.taskText).toContain('Напишите три SQL-запроса');
    expect(parsed.criteriaText).toContain('Верные результаты — 60 баллов');
  });

  it('falls back to full text when no criteria heading exists', () => {
    const parsed = splitDescriptionMarkdown('Только текст задания.');
    expect(parsed.taskText).toBe('Только текст задания.');
    expect(parsed.criteriaText).toBeNull();
  });
});

describe('AssignmentPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedGetCourse.mockResolvedValue({
      title: 'Базы данных',
      role: 'student',
    });
    mockedGetAssignmentData.mockResolvedValue({
      assignment: baseAssignment,
      targets: [],
    });
    mockedGetSubmissions.mockResolvedValue({ items: [] });
  });

  it('renders error state and retries on button click', async () => {
    mockedGetAssignmentData.mockRejectedValueOnce(new Error('boom'));
    renderPage();

    expect(
      await screen.findByText('Не удалось загрузить задание'),
    ).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Повторить' }));
    expect(
      await screen.findByText('Лабораторная № 3. Запросы SQL'),
    ).toBeInTheDocument();
  });

  it('shows submission load error instead of empty form and retries', async () => {
    mockedGetSubmissions.mockRejectedValueOnce(new Error('network fail'));
    renderPage();

    expect(
      await screen.findByText('Не удалось загрузить информацию о работе'),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Сдать работу' }),
    ).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Повторить' }));
    expect(
      await screen.findByRole('button', { name: 'Сдать работу' }),
    ).toBeDisabled();
  });

  it('shows submission load error when submission details fail and retries', async () => {
    const sub = {
      id: 's1',
      assignment_id: 'a1',
      team_id: null,
      submitted_by: 'u1',
      status: 'submitted',
      attempt_number: 1,
      answer_text: 'Ответ студента',
      submitted_at: '2026-12-10T11:32:00Z',
      is_late: false,
      updated_at: null,
      score: null,
      feedback: null,
      grader_id: null,
      graded_at: null,
    };
    mockedGetSubmissions.mockResolvedValue({ items: [sub] });
    mockedGetSubmissionData
      .mockRejectedValueOnce(new Error('details fail'))
      .mockResolvedValueOnce({ submission: sub, files: [] });

    renderPage();

    expect(
      await screen.findByText('Не удалось загрузить информацию о работе'),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Сдать работу' }),
    ).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Повторить' }));
    expect(await screen.findByText('Ответ студента')).toBeInTheDocument();
  });

  it('renders before-submission state with parsed criteria and disabled submit', async () => {
    renderPage();

    expect(
      await screen.findByText('Лабораторная № 3. Запросы SQL'),
    ).toBeInTheDocument();
    expect(screen.getByText('Базы данных')).toBeInTheDocument();
    expect(screen.getByText('Критерии оценивания')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Сдать работу' })).toBeDisabled();
  });

  it('sends a question before submission and retains its request ID on retry', async () => {
    vi.mocked(sendComment)
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce({
        id: 1,
        body: 'Вопрос',
        first_name: 'Анна',
        last_name: 'Орлова',
        author_id: 'u1',
        created_at: '2026-12-01T10:00:00Z',
      });
    renderPage();
    const input = await screen.findByLabelText('Комментарий');
    const send = screen.getByRole('button', { name: 'Отправить комментарий' });
    expect(send).toBeDisabled();
    await userEvent.type(input, 'Вопрос');
    await userEvent.click(send);
    expect(await screen.findByText(/Не удалось отправить/)).toBeVisible();
    expect(input).toHaveValue('Вопрос');
    await userEvent.click(send);
    expect(await screen.findByText('Вопрос')).toBeVisible();
    expect(input).toHaveValue('');
    expect(vi.mocked(sendComment).mock.calls[0]).toEqual(
      vi.mocked(sendComment).mock.calls[1],
    );
    expect(sendComment).toHaveBeenCalledWith(
      '/assignments/a1/students/u1/comments',
      'Вопрос',
      expect.any(String),
    );
    expect(mockedUploadSubmission).not.toHaveBeenCalled();
  });

  it('blocks file larger than 25 MB', async () => {
    renderPage();
    await screen.findByText('Лабораторная № 3. Запросы SQL');

    const input = screen.getByLabelText('Выбрать файл');
    const bigFile = new File(['x'], 'big.zip', { type: 'application/zip' });
    Object.defineProperty(bigFile, 'size', { value: 32 * 1024 * 1024 });

    await userEvent.upload(input, bigFile);

    expect(screen.getByText('Файл превышает лимит 25 МБ.')).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Сдать работу' }),
    ).not.toBeInTheDocument();
  });

  it('preserves file and text on network error and allows retry', async () => {
    mockedUploadSubmission.mockRejectedValueOnce(
      new AxiosError('Network Error', 'ERR_NETWORK'),
    );
    renderPage();
    await screen.findByText('Лабораторная № 3. Запросы SQL');

    const input = screen.getByLabelText('Выбрать файл');
    const file = new File(['ok'], 'lab3.zip', { type: 'application/zip' });
    await userEvent.upload(input, file);
    await userEvent.type(
      screen.getByPlaceholderText('Добавьте комментарий'),
      'Мой комментарий',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Сдать работу' }));

    expect(
      await screen.findByText(
        'Связь прервалась. Файл сохранён для повторной отправки.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Повторить' })).toBeEnabled();
    expect(screen.getByDisplayValue('Мой комментарий')).toBeInTheDocument();
  });

  it('renders submitted state and downloads file via blob', async () => {
    const sub = {
      id: 's1',
      assignment_id: 'a1',
      team_id: null,
      submitted_by: 'u1',
      status: 'submitted',
      attempt_number: 1,
      answer_text: 'В архиве три запроса.',
      submitted_at: '2026-12-10T11:32:00Z',
      is_late: false,
      updated_at: null,
      score: null,
      feedback: null,
      grader_id: null,
      graded_at: null,
    };
    const fileItem = {
      id: 'f1',
      file_type: 'archive',
      url: '/api/files/f1/download',
      file_name: 'lab3_orlova.zip',
      size_bytes: 2516582,
      mime_type: 'application/zip',
      uploader_id: 'u1',
      lesson_id: null,
      submission_id: 's1',
      created_at: '2026-12-10T11:32:00Z',
    };
    mockedGetSubmissions.mockResolvedValue({ items: [sub] });
    mockedGetSubmissionData.mockResolvedValue({
      submission: sub,
      files: [fileItem],
    });
    mockedDownloadFile.mockResolvedValue();

    renderPage();

    const fileBtn = await screen.findByRole('button', {
      name: /lab3_orlova\.zip/,
    });
    expect(screen.getByText('В архиве три запроса.')).toBeInTheDocument();

    await userEvent.click(fileBtn);
    await waitFor(() => {
      expect(mockedDownloadFile).toHaveBeenCalledWith('f1', 'lab3_orlova.zip');
    });
  });

  it('renders graded state with disabled replace button and feedback', async () => {
    const sub = {
      id: 's1',
      assignment_id: 'a1',
      team_id: null,
      submitted_by: 'u1',
      status: 'graded',
      attempt_number: 1,
      answer_text: 'В архиве три запроса.',
      submitted_at: '2026-12-10T11:32:00Z',
      is_late: false,
      updated_at: null,
      score: 90,
      feedback: 'Запросы верны.',
      grader_id: 't1',
      graded_at: '2026-12-11T10:00:00Z',
    };
    mockedGetSubmissions.mockResolvedValue({ items: [sub] });
    mockedGetSubmissionData.mockResolvedValue({
      submission: sub,
      files: [],
    });

    renderPage();

    expect(await screen.findByText('Оценка: 90 / 100')).toBeInTheDocument();
    expect(screen.getByText('Работа уже оценена')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Заменить файл' }),
    ).toBeDisabled();
    expect(screen.getByText('Запросы верны.')).toBeInTheDocument();
  });

  it('renders 403 page when forbidden', async () => {
    mockedGetAssignmentData.mockRejectedValueOnce(
      new AxiosError('Forbidden', 'ERR_BAD_REQUEST', undefined, undefined, {
        status: 403,
        statusText: 'Forbidden',
        data: {},
        headers: {},
        config: { headers: new AxiosHeaders() },
      }),
    );

    renderPage();
    expect(await screen.findByText(/403|доступ/i)).toBeInTheDocument();
  });
});

describe('AssignmentPage (Teacher Step 5)', () => {
  const teacherStudents = [
    {
      user_id: 's-user-1',
      first_name: 'Иван',
      last_name: 'Петров',
      middle_name: null,
      email: 'ivan@example.com',
      status: 'submitted' as const,
      submission_id: 'sub-1',
      submitted_at: '2026-12-10T11:32:00Z',
      is_late: true,
      score: null,
      feedback: null,
      graded_at: null,
      file: {
        file_id: 'f-1',
        file_name: 'petrov_lab3.zip',
        size_bytes: 102400,
        mime_type: 'application/zip',
        download_url: '/api/files/f-1/download',
      },
    },
    {
      user_id: 's-user-2',
      first_name: 'Мария',
      last_name: 'Сидорова',
      middle_name: null,
      email: 'maria@example.com',
      status: 'not_submitted' as const,
      submission_id: null,
      submitted_at: null,
      is_late: false,
      score: null,
      feedback: null,
      graded_at: null,
      file: null,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    mockedGetCourse.mockResolvedValue({
      title: 'Базы данных',
      role: 'teacher',
    });
    mockedGetAssignmentData.mockResolvedValue({
      assignment: baseAssignment,
      targets: [],
      discipline_title: 'Базы данных',
      role: 'teacher',
    });
    mockedGetTeacherSubmissions.mockResolvedValue(teacherStudents);
    mockedGetSubmissionData.mockResolvedValue({
      submission: {
        id: 'sub-1',
        assignment_id: 'a1',
        team_id: null,
        submitted_by: 's-user-1',
        status: 'submitted',
        attempt_number: 1,
        answer_text: 'Решение лабораторной.',
        submitted_at: '2026-12-10T11:32:00Z',
        is_late: true,
        updated_at: null,
        score: null,
        feedback: null,
        grader_id: null,
        graded_at: null,
      },
      files: [],
    });
  });

  it('opens the requested submission and student from the dashboard', async () => {
    mockedGetTeacherSubmissions.mockResolvedValueOnce([
      teacherStudents[1],
      teacherStudents[0],
    ]);
    renderPage('/assignments/a1?submission=sub-1');
    expect(
      await screen.findByRole('button', { name: /Иван Петров/ }),
    ).toBeVisible();
    expect(mockedGetSubmissionData).toHaveBeenCalledWith(
      'sub-1',
      expect.any(AbortSignal),
    );
  });

  it('shows empty state when course has no students', async () => {
    mockedGetTeacherSubmissions.mockResolvedValueOnce([]);
    renderPage();

    expect(await screen.findByText('Пока нет работ')).toBeInTheDocument();
  });

  it('expands full assignment description on toggle click', async () => {
    renderPage();
    const toggle = await screen.findByRole('button', {
      name: 'Показать полное условие +',
    });
    expect(screen.getByText('Критерии оценивания')).toBeVisible();
    expect(screen.queryByText(/Напишите три SQL/)).toBeNull();

    await userEvent.click(toggle);
    expect(screen.getByText(/Напишите три SQL/)).toBeVisible();
    expect(screen.getByText('Критерии оценивания')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Скрыть полное условие −' }),
    ).toBeInTheDocument();
  });

  it('switches students and disables grading for not_submitted', async () => {
    renderPage();
    await screen.findByText('Решение лабораторной.');

    await userEvent.click(screen.getByRole('button', { name: /Иван Петров/i }));
    await userEvent.click(
      screen.getByRole('button', { name: /Мария Сидорова/i }),
    );

    expect(await screen.findByText('Работа ещё не сдана')).toBeInTheDocument();
    await userEvent.type(
      screen.getByLabelText('Комментарий'),
      'Есть вопросы?{Enter}',
    );
    expect(sendComment).toHaveBeenCalledWith(
      '/assignments/a1/students/s-user-2/comments',
      'Есть вопросы?',
      expect.any(String),
    );
    expect(mockedGradeSubmission).not.toHaveBeenCalled();
    expect(
      screen.getByRole('button', { name: 'Сохранить оценку' }),
    ).toBeDisabled();
  });

  it('validates score range 0..max_score', async () => {
    renderPage();
    const scoreInput = await screen.findByLabelText(/Балл/);
    await waitFor(() => expect(scoreInput).toBeEnabled());
    await userEvent.clear(scoreInput);
    await userEvent.type(scoreInput, '150');
    await userEvent.click(
      screen.getByRole('button', { name: 'Сохранить оценку' }),
    );

    expect(
      screen.getByText('Введите целое число от 0 до 100'),
    ).toBeInTheDocument();
    expect(mockedGradeSubmission).not.toHaveBeenCalled();
  });

  it('saves grade without posting the unsent message', async () => {
    mockedGradeSubmission.mockResolvedValueOnce({
      id: 'sub-1',
      assignment_id: 'a1',
      team_id: null,
      submitted_by: 's-user-1',
      status: 'graded',
      attempt_number: 1,
      answer_text: 'Решение лабораторной.',
      submitted_at: '2026-12-10T11:32:00Z',
      is_late: true,
      updated_at: null,
      score: 95,
      feedback: 'Отличная работа!',
      grader_id: 'u1',
      graded_at: '2026-12-11T10:00:00Z',
    });

    renderPage();
    const scoreInput = await screen.findByLabelText(/Балл/);
    await waitFor(() => expect(scoreInput).toBeEnabled());
    const feedbackInput = screen.getByLabelText('Комментарий');

    await userEvent.type(scoreInput, '95');
    await userEvent.type(feedbackInput, 'Отличная работа!');
    await userEvent.click(
      screen.getByRole('button', { name: 'Сохранить оценку' }),
    );

    expect(await screen.findByText('Оценка сохранена.')).toBeInTheDocument();
    expect(mockedGradeSubmission).toHaveBeenCalledWith('sub-1', {
      score: 95,
    });
    expect(feedbackInput).toHaveValue('Отличная работа!');
    expect(sendComment).not.toHaveBeenCalled();
  });

  it('preserves score and feedback on save failure and allows retry', async () => {
    mockedGradeSubmission.mockRejectedValueOnce(new Error('save failed'));

    renderPage();
    const scoreInput = await screen.findByLabelText(/Балл/);
    await waitFor(() => expect(scoreInput).toBeEnabled());
    const feedbackInput = screen.getByLabelText('Комментарий');

    await userEvent.type(scoreInput, '88');
    await userEvent.type(feedbackInput, 'Проверить третий запрос');
    await userEvent.click(
      screen.getByRole('button', { name: 'Сохранить оценку' }),
    );

    expect(
      await screen.findByText(/Не удалось сохранить оценку/),
    ).toBeInTheDocument();
    expect(scoreInput).toHaveValue(88);
    expect(feedbackInput).toHaveValue('Проверить третий запрос');
    expect(screen.getByRole('button', { name: 'Повторить' })).toBeEnabled();
  });

  it('rejects decimal, negative, and out-of-range scores without calling API', async () => {
    renderPage();
    const scoreInput = await screen.findByLabelText(/Балл/);
    await waitFor(() => expect(scoreInput).toBeEnabled());
    const saveBtn = screen.getByRole('button', { name: 'Сохранить оценку' });

    for (const invalid of ['9.5', '-1', '101']) {
      await userEvent.clear(scoreInput);
      await userEvent.type(scoreInput, invalid);
      await userEvent.click(saveBtn);
      expect(
        await screen.findByText('Введите целое число от 0 до 100'),
      ).toBeInTheDocument();
    }

    expect(mockedGradeSubmission).not.toHaveBeenCalled();
  });

  it('does not reset draft score and feedback when re-selecting current student', async () => {
    renderPage();
    const scoreInput = await screen.findByLabelText(/Балл/);
    await waitFor(() => expect(scoreInput).toBeEnabled());
    const feedbackInput = screen.getByLabelText('Комментарий');

    await userEvent.type(scoreInput, '77');
    await userEvent.type(feedbackInput, 'Черновик комментария');

    await userEvent.click(screen.getByRole('button', { name: /Иван Петров/i }));
    const options = screen.getAllByRole('button', { name: /Иван Петров/i });
    await userEvent.click(options[options.length - 1]);

    expect(scoreInput).toHaveValue(77);
    expect(feedbackInput).toHaveValue('Черновик комментария');
  });

  it('does not show saved confirmation on another student when save resolves late', async () => {
    let resolveSave!: (value: unknown) => void;
    const savePromise = new Promise((resolve) => {
      resolveSave = resolve;
    });
    mockedGradeSubmission.mockReturnValueOnce(savePromise as never);

    renderPage();
    const scoreInput = await screen.findByLabelText(/Балл/);
    await waitFor(() => expect(scoreInput).toBeEnabled());
    await userEvent.type(scoreInput, '91');
    await userEvent.click(
      screen.getByRole('button', { name: 'Сохранить оценку' }),
    );

    await userEvent.click(screen.getByRole('button', { name: /Иван Петров/i }));
    await userEvent.click(
      screen.getByRole('button', { name: /Мария Сидорова/i }),
    );

    resolveSave({
      id: 'sub-1',
      assignment_id: 'a1',
      team_id: null,
      submitted_by: 's-user-1',
      status: 'graded',
      attempt_number: 1,
      answer_text: 'Ответ первого студента',
      submitted_at: '2026-12-10T11:32:00Z',
      is_late: true,
      updated_at: null,
      score: 91,
      feedback: null,
      grader_id: 'u1',
      graded_at: '2026-12-11T10:00:00Z',
    });

    await waitFor(() => {
      expect(mockedGradeSubmission).toHaveBeenCalledTimes(1);
    });
    expect(screen.queryByText('Оценка сохранена.')).not.toBeInTheDocument();
  });
});
