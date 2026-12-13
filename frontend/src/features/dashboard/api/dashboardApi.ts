import axios from 'axios';
import { apiClient } from '@/shared/api/http';
import type {
  AlreadyMemberErrorBody,
  CourseCreatedResponse,
  CourseItem,
  CreateCoursePayload,
  DeadlineItem,
  InvitationAcceptanceResponse,
  JoinCourseError,
  RecentSubmissionItem,
} from '@/features/dashboard/api/types';

export const COURSE_INVITE_CODE_LENGTH = 8;
export const MAX_INVITE_CODE_LENGTH = 128;

/**
 * Normalizes a course invite code before submission.
 * Short 8-character course codes are case-insensitive and uppercased, while
 * longer personal invitation tokens (e.g. 32-char URL-safe base64 from
 * POST /api/create_invitation) are case-sensitive on the backend and kept as-is.
 */
export function normalizeInviteCode(rawCode: string): string {
  const trimmed = rawCode.trim();
  if (trimmed.length <= COURSE_INVITE_CODE_LENGTH) {
    return trimmed.toUpperCase();
  }
  return trimmed;
}

export async function getCourses(
  userId: string,
  signal?: AbortSignal,
): Promise<CourseItem[]> {
  const response = await apiClient.get<CourseItem[]>('/get_courses', {
    params: { user_id: userId },
    signal,
  });
  return response.data;
}

export async function getDeadlines(
  signal?: AbortSignal,
): Promise<DeadlineItem[]> {
  const response = await apiClient.get<DeadlineItem[]>('/deadlines', {
    params: {
      role: 'student',
      only_unsubmitted: true,
      limit: 10,
    },
    signal,
  });
  return response.data;
}

export async function getRecentSubmissions(
  signal?: AbortSignal,
): Promise<RecentSubmissionItem[]> {
  const response = await apiClient.get<RecentSubmissionItem[]>(
    '/submissions/recent',
    {
      params: {
        limit: 10,
        only_ungraded: true,
      },
      signal,
    },
  );
  return response.data;
}

export async function createCourse(
  payload: CreateCoursePayload,
): Promise<CourseCreatedResponse> {
  const response = await apiClient.post<CourseCreatedResponse>(
    '/create_course',
    payload,
  );
  return response.data;
}

export async function acceptInvitation(
  rawCode: string,
): Promise<InvitationAcceptanceResponse> {
  const inviteCode = normalizeInviteCode(rawCode);
  const response = await apiClient.post<InvitationAcceptanceResponse>(
    '/accept_invitation',
    undefined,
    {
      params: { invite_code: inviteCode },
    },
  );
  return response.data;
}

export function mapJoinCourseError(error: unknown): JoinCourseError {
  if (!axios.isAxiosError<AlreadyMemberErrorBody>(error)) {
    return {
      message: 'Не удалось вступить в курс. Попробуйте ещё раз.',
    };
  }

  if (!error.response) {
    return {
      message:
        'Не удалось подключиться к серверу. Проверьте соединение и попробуйте ещё раз.',
    };
  }

  const { status, data } = error.response;
  const detail = typeof data?.detail === 'string' ? data.detail : '';

  if (status === 404) {
    return {
      message: 'Курс с таким кодом не найден или приглашение недействительно.',
    };
  }

  if (status === 403) {
    if (/исключ|excluded|\bleft\b/i.test(detail)) {
      return {
        message:
          'Вы были исключены из этого курса. Запросите новое приглашение у преподавателя.',
      };
    }
    return {
      message: 'Курс закрыт для вступления.',
    };
  }

  if (status === 409) {
    const disciplineId =
      typeof data?.discipline_id === 'string' &&
      data.discipline_id.trim().length > 0
        ? data.discipline_id.trim()
        : undefined;

    if (disciplineId) {
      return {
        message: 'Вы уже состоите в этом курсе.',
        alreadyMemberDisciplineId: disciplineId,
      };
    }

    if (/участник|already_member|already member/i.test(detail)) {
      return {
        message: 'Вы уже состоите в этом курсе.',
      };
    }

    return {
      message: 'Приглашение недействительно, отозвано или исчерпано.',
    };
  }

  if (status === 422) {
    return {
      message: 'Некорректный формат инвайт-кода.',
    };
  }

  if (status === 429) {
    return {
      message: 'Слишком много попыток. Попробуйте немного позже.',
    };
  }

  return {
    message: 'Не удалось вступить в курс. Попробуйте ещё раз.',
  };
}

export function mapCreateCourseError(error: unknown): string {
  if (!axios.isAxiosError<{ detail?: unknown }>(error)) {
    return 'Не удалось создать курс. Попробуйте ещё раз.';
  }

  if (!error.response) {
    return 'Не удалось подключиться к серверу. Проверьте соединение и попробуйте ещё раз.';
  }

  const { status } = error.response;
  if (status === 403) {
    return 'У вас нет прав на создание курса.';
  }
  if (status === 422) {
    return 'Проверьте корректность введённых данных.';
  }

  return 'Не удалось создать курс. Попробуйте ещё раз.';
}
