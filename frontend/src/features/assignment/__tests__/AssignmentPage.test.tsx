import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AxiosError, AxiosHeaders } from 'axios';
import { AssignmentPage } from '@/pages/AssignmentPage';
import {
  downloadSubmissionFile,
  getAssignmentData,
  getSubmissionData,
  getSubmissions,
  uploadSubmission,
} from '@/features/assignment/api';
import { getCourse } from '@/features/course/api';
import { splitDescriptionMarkdown } from '@/features/assignment/utils';

vi.mock('@/features/auth/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'u1', first_name: 'Анна', last_name: 'Орлова' },
    logout: vi.fn(),
  }),
}));

vi.mock('@/features/assignment/api', () => ({
  getAssignmentData: vi.fn(),
  getSubmissions: vi.fn(),
  getSubmissionData: vi.fn(),
  uploadSubmission: vi.fn(),
  downloadSubmissionFile: vi.fn(),
}));

vi.mock('@/features/course/api', () => ({
  getCourse: vi.fn(),
}));

const mockedGetAssignmentData = vi.mocked(getAssignmentData);
const mockedGetSubmissions = vi.mocked(getSubmissions);
const mockedGetSubmissionData = vi.mocked(getSubmissionData);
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

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/assignments/a1']}>
      <Routes>
        <Route path="/assignments/:assignmentId" element={<AssignmentPage />} />
        <Route path="/" element={<div>Дашборд</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('splitDescriptionMarkdown', () => {
  it('splits task text and criteria heading', () => {
    const parsed = splitDescriptionMarkdown(baseAssignment.description_markdown);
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
    mockedGetCourse.mockResolvedValue({ title: 'Базы данных', role: 'student' });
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

  it('blocks file larger than 25 MB', async () => {
    renderPage();
    await screen.findByText('Лабораторная № 3. Запросы SQL');

    const input = screen.getByLabelText('Выбрать файл');
    const bigFile = new File(['x'], 'big.zip', { type: 'application/zip' });
    Object.defineProperty(bigFile, 'size', { value: 32 * 1024 * 1024 });

    await userEvent.upload(input, bigFile);

    expect(
      screen.getByText('Файл превышает лимит 25 МБ.'),
    ).toBeInTheDocument();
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
      screen.getByPlaceholderText('Добавьте комментарий к работе'),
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
    expect(screen.getByRole('button', { name: 'Заменить файл' })).toBeDisabled();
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
