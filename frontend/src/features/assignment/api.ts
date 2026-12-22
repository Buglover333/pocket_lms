import { apiClient } from '@/shared/api/http';
import type {
  AssignmentDataResponse,
  AssignmentStudentSubmissionItem,
  GradeSubmissionPayload,
  SubmissionDataResponse,
  SubmissionResponse,
  SubmissionsResponse,
} from '@/features/assignment/types';

export async function getAssignmentData(
  assignmentId: string,
  signal: AbortSignal,
): Promise<AssignmentDataResponse> {
  const { data } = await apiClient.get<AssignmentDataResponse>(
    '/get_assignment_data',
    {
      params: { assignment_id: assignmentId },
      signal,
    },
  );
  return data;
}

export async function getSubmissions(
  assignmentId: string,
  signal: AbortSignal,
): Promise<SubmissionsResponse> {
  const { data } = await apiClient.get<SubmissionsResponse>(
    '/get_submissions',
    {
      params: { assignment_id: assignmentId },
      signal,
    },
  );
  return data;
}

export async function getSubmissionData(
  submissionId: string,
  signal: AbortSignal,
): Promise<SubmissionDataResponse> {
  const { data } = await apiClient.get<SubmissionDataResponse>(
    '/get_submission_data',
    {
      params: { submission_id: submissionId },
      signal,
    },
  );
  return data;
}

export async function uploadSubmission(
  assignmentId: string,
  file: File,
  answerText: string,
  onProgress?: (percent: number) => void,
): Promise<SubmissionDataResponse> {
  const formData = new FormData();
  formData.append('file', file);
  const trimmed = answerText.trim();
  if (trimmed) {
    formData.append('answer_text', trimmed);
  }

  const { data } = await apiClient.post<SubmissionDataResponse>(
    `/assignments/${encodeURIComponent(assignmentId)}/submit`,
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress: (event) => {
        if (!onProgress) return;
        const total = event.total;
        if (total && total > 0) {
          onProgress(Math.min(99, Math.round((event.loaded / total) * 100)));
        }
      },
    },
  );
  return data;
}

export async function downloadSubmissionFile(
  fileId: string,
  fallbackFileName: string,
): Promise<void> {
  const response = await apiClient.get<Blob>(
    `/files/${encodeURIComponent(fileId)}/download`,
    {
      responseType: 'blob',
    },
  );

  const blobUrl = URL.createObjectURL(response.data);
  const anchor = document.createElement('a');
  anchor.href = blobUrl;
  anchor.download = fallbackFileName || 'file';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(blobUrl);
}

export async function getAssignmentStudentSubmissions(
  assignmentId: string,
  signal: AbortSignal,
): Promise<AssignmentStudentSubmissionItem[]> {
  const { data } = await apiClient.get<AssignmentStudentSubmissionItem[]>(
    `/assignments/${encodeURIComponent(assignmentId)}/submissions`,
    { signal },
  );
  return data;
}

export async function gradeSubmission(
  submissionId: string,
  payload: GradeSubmissionPayload,
): Promise<SubmissionResponse> {
  const { data } = await apiClient.post<SubmissionResponse>(
    '/grade_submission',
    payload,
    {
      params: { submission_id: submissionId },
    },
  );
  return data;
}
