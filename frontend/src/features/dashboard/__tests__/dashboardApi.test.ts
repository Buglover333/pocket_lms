import { AxiosError, AxiosHeaders, type AxiosResponse } from 'axios';
import { describe, expect, it } from 'vitest';
import {
  mapCreateCourseError,
  mapJoinCourseError,
  normalizeInviteCode,
} from '@/features/dashboard/api/dashboardApi';
import {
  formatDeadlineDate,
  formatSubmissionDate,
} from '@/features/dashboard/utils/dateFormat';

function makeAxiosError(
  status?: number,
  data?: unknown,
): AxiosError {
  const headers = new AxiosHeaders();
  const config = { headers };
  const response =
    status !== undefined
      ? ({
          status,
          statusText: String(status),
          headers,
          config,
          data,
        } as AxiosResponse)
      : undefined;

  return new AxiosError(
    status ? `Request failed with status code ${status}` : 'Network Error',
    status ? 'ERR_BAD_REQUEST' : 'ERR_NETWORK',
    config,
    undefined,
    response,
  );
}

describe('normalizeInviteCode', () => {
  it('trims and uppercases 8-character course invite codes', () => {
    expect(normalizeInviteCode('  b7k4p2mx  ')).toBe('B7K4P2MX');
    expect(normalizeInviteCode('ab12cd')).toBe('AB12CD');
  });

  it('preserves case for longer personal invitation tokens', () => {
    const token = 'aBcDeFgHiJkLmNoPqRsTuVwXyZ012345';
    expect(normalizeInviteCode(`  ${token}  `)).toBe(token);
  });
});

describe('mapJoinCourseError', () => {
  it('maps 404 to not-found message', () => {
    expect(mapJoinCourseError(makeAxiosError(404, { detail: 'Not found' }))).toEqual({
      message: 'Курс с таким кодом не найден или приглашение недействительно.',
    });
  });

  it('maps 403 course unavailable to closed course message', () => {
    expect(
      mapJoinCourseError(
        makeAxiosError(403, {
          detail:
            'Запись на курс невозможна: курс не опубликован или находится в архиве',
        }),
      ),
    ).toEqual({
      message: 'Курс закрыт для вступления.',
    });
  });

  it('maps 403 excluded (left) status to a clear Russian explanation', () => {
    expect(
      mapJoinCourseError(
        makeAxiosError(403, {
          detail:
            'Вы были исключены из этого курса. Для возврата запросите новое приглашение у преподавателя',
        }),
      ),
    ).toEqual({
      message:
        'Вы были исключены из этого курса. Запросите новое приглашение у преподавателя.',
    });
  });

  it('maps 409 AlreadyMemberErrorResponse with discipline_id', () => {
    expect(
      mapJoinCourseError(
        makeAxiosError(409, {
          detail: 'Вы уже являетесь участником этого курса',
          discipline_id: 'course-123',
        }),
      ),
    ).toEqual({
      message: 'Вы уже состоите в этом курсе.',
      alreadyMemberDisciplineId: 'course-123',
    });
  });

  it('maps 409 without discipline_id (exhausted invitation) without alreadyMemberDisciplineId', () => {
    expect(
      mapJoinCourseError(
        makeAxiosError(409, {
          detail: 'Приглашение недействительно, отозвано или исчерпано',
        }),
      ),
    ).toEqual({
      message: 'Приглашение недействительно, отозвано или исчерпано.',
    });
  });

  it('maps 500 and network failures without leaking raw English messages', () => {
    expect(
      mapJoinCourseError(makeAxiosError(500, { detail: 'Internal Server Error' })),
    ).toEqual({
      message: 'Не удалось вступить в курс. Попробуйте ещё раз.',
    });

    expect(mapJoinCourseError(makeAxiosError(undefined))).toEqual({
      message:
        'Не удалось подключиться к серверу. Проверьте соединение и попробуйте ещё раз.',
    });
  });
});

describe('mapCreateCourseError', () => {
  it('maps network, 403, 422, and 500 errors to Russian copy', () => {
    expect(mapCreateCourseError(makeAxiosError(undefined))).toBe(
      'Не удалось подключиться к серверу. Проверьте соединение и попробуйте ещё раз.',
    );
    expect(mapCreateCourseError(makeAxiosError(403))).toBe(
      'У вас нет прав на создание курса.',
    );
    expect(mapCreateCourseError(makeAxiosError(422))).toBe(
      'Проверьте корректность введённых данных.',
    );
    expect(mapCreateCourseError(makeAxiosError(500))).toBe(
      'Не удалось создать курс. Попробуйте ещё раз.',
    );
  });
});

describe('dateFormat utilities', () => {
  it('formats deadlines in local timezone with Russian month name', () => {
    const now = new Date(2026, 11, 12, 10, 0, 0);
    const sameYearDue = new Date(2026, 11, 14, 18, 0, 0).toISOString();
    expect(formatDeadlineDate(sameYearDue, now)).toBe('До 14 декабря, 18:00');

    const nextYearDue = new Date(2027, 0, 5, 9, 30, 0).toISOString();
    expect(formatDeadlineDate(nextYearDue, now)).toBe('До 5 января 2027, 09:30');
    expect(formatDeadlineDate('not-a-date', now)).toBe('');
  });

  it('formats submission times as Сегодня / Вчера / calendar date', () => {
    const now = new Date(2026, 11, 12, 15, 0, 0);
    const today = new Date(2026, 11, 12, 10, 35, 0).toISOString();
    const yesterday = new Date(2026, 11, 11, 19, 5, 0).toISOString();
    const earlier = new Date(2026, 11, 8, 10, 35, 0).toISOString();

    expect(formatSubmissionDate(today, now)).toBe('Сегодня в 10:35');
    expect(formatSubmissionDate(yesterday, now)).toBe('Вчера в 19:05');
    expect(formatSubmissionDate(earlier, now)).toBe('8 декабря, 10:35');
    expect(formatSubmissionDate('invalid', now)).toBe('');
  });
});
