import axios from 'axios';
import type { ApiErrorResponse } from '@/shared/api/types';

export const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024;

export interface ParsedDescription {
  taskText: string;
  criteriaText: string | null;
}

const CRITERIA_HEADING_RE = /(?:^|\n)#{1,3}\s*Критерии оценивания[^\n]*\n?/i;

export function splitDescriptionMarkdown(markdown: string): ParsedDescription {
  const normalized = (markdown ?? '').replace(/\r\n/g, '\n').trim();
  if (!normalized) {
    return { taskText: '', criteriaText: null };
  }

  const match = CRITERIA_HEADING_RE.exec(normalized);
  if (!match || match.index === undefined) {
    return { taskText: normalized, criteriaText: null };
  }

  const taskText = normalized
    .slice(0, match.index)
    .replace(/^#{1,3}\s*Задание[^\n]*\n?/i, '')
    .trim();
  const criteriaText = normalized.slice(match.index + match[0].length).trim();

  if (!criteriaText) {
    return { taskText: normalized, criteriaText: null };
  }

  return {
    taskText: taskText || '',
    criteriaText,
  };
}

export function formatFileSize(bytes: number | null | undefined): string {
  if (bytes == null || !Number.isFinite(bytes) || bytes < 0) {
    return '';
  }
  if (bytes < 1024) {
    return `${bytes} Б`;
  }
  if (bytes < 1024 * 1024) {
    const kb = bytes / 1024;
    return `${kb < 10 ? kb.toFixed(1).replace('.', ',') : Math.round(kb)} КБ`;
  }
  const mb = bytes / (1024 * 1024);
  return `${mb < 10 ? mb.toFixed(1).replace('.', ',') : Math.round(mb)} МБ`;
}

const RU_DATE_TIME = new Intl.DateTimeFormat('ru-RU', {
  day: 'numeric',
  month: 'long',
  hour: '2-digit',
  minute: '2-digit',
});

export function formatAssignmentDeadline(iso: string | null | undefined): string {
  if (!iso) return 'Без срока сдачи';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return 'Без срока сдачи';
  return `До ${RU_DATE_TIME.format(date).replace(' в ', ', ')}`;
}

export function formatSubmittedAt(iso: string | null | undefined): string {
  if (!iso) return 'Сдано';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return 'Сдано';
  return `Сдано · ${RU_DATE_TIME.format(date).replace(' в ', ', ')}`;
}

export function getInitials(fullName: string): string {
  const parts = fullName
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return 'С';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0] ?? ''}${parts[1][0] ?? ''}`.toUpperCase();
}

export type SubmitErrorKind = 'network' | 'validation' | 'conflict' | 'server';

export interface MappedSubmitError {
  kind: SubmitErrorKind;
  message: string;
}

export function mapSubmitError(error: unknown): MappedSubmitError {
  if (axios.isAxiosError<ApiErrorResponse>(error)) {
    const status = error.response?.status;
    const detail =
      typeof error.response?.data?.detail === 'string'
        ? error.response.data.detail.trim()
        : '';

    if (!error.response) {
      return {
        kind: 'network',
        message: 'Связь прервалась. Файл сохранён для повторной отправки.',
      };
    }

    if (status === 400) {
      return {
        kind: 'validation',
        message: detail || 'Файл пустой или некорректный.',
      };
    }

    if (status === 415) {
      return {
        kind: 'validation',
        message: detail || 'Недопустимый формат файла.',
      };
    }

    if (status === 413) {
      return {
        kind: 'validation',
        message: 'Файл превышает лимит 25 МБ.',
      };
    }

    if (status === 409) {
      return {
        kind: 'conflict',
        message: detail || 'Работа уже оценена, замена файла недоступна.',
      };
    }

    if (status === 422) {
      return {
        kind: 'validation',
        message: detail || 'Проверьте прикреплённый файл и попробуйте снова.',
      };
    }

    return {
      kind: 'server',
      message: detail || 'Не удалось отправить работу. Попробуйте ещё раз.',
    };
  }

  return {
    kind: 'network',
    message: 'Связь прервалась. Файл сохранён для повторной отправки.',
  };
}
