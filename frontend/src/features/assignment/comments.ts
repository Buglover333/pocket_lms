import { apiClient } from '@/shared/api/http';

export interface Comment {
  id: number;
  author_id: string;
  first_name: string;
  last_name: string;
  body: string;
  created_at: string;
}

export function threadPath(assignmentId: string, studentId: string) {
  return `/assignments/${encodeURIComponent(assignmentId)}/students/${encodeURIComponent(studentId)}/comments`;
}

export async function readComments(
  path: string,
  signal: AbortSignal,
  before?: number,
) {
  const { data } = await apiClient.get<Comment[]>(path, {
    signal,
    params: { before },
  });
  return data;
}

export async function sendComment(
  path: string,
  body: string,
  requestId: string,
) {
  const { data } = await apiClient.post<Comment>(path, {
    body,
    request_id: requestId,
  });
  return data;
}
