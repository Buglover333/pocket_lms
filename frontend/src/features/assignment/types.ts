export type AssignmentRole = 'owner' | 'teacher' | 'student';

export type SubmissionStatus =
  | 'draft'
  | 'submitted'
  | 'in_review'
  | 'returned'
  | 'graded'
  | string;

export interface AssignmentResponse {
  id: string;
  discipline_id: string | null;
  lesson_id: string | null;
  title: string;
  description_markdown: string;
  target_type?: 'all' | 'selective';
  is_team_work?: boolean;
  max_score: number;
  due_date: string | null;
  template_file_id: string | null;
  is_published?: boolean;
  created_by: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface AssignmentDataResponse {
  assignment: AssignmentResponse;
  targets: unknown[];
  discipline_title?: string | null;
  role?: AssignmentRole | null;
}

export interface SubmissionResponse {
  id: string;
  assignment_id: string;
  team_id: string | null;
  submitted_by: string | null;
  status: SubmissionStatus;
  attempt_number: number;
  answer_text: string | null;
  submitted_at: string | null;
  is_late: boolean;
  updated_at: string | null;
  score: number | null;
  feedback: string | null;
  grader_id: string | null;
  graded_at: string | null;
}

export interface SubmissionsResponse {
  items: SubmissionResponse[];
}

export interface SubmissionFileResponse {
  id: string;
  file_type: 'link' | 'document' | 'video' | 'image' | 'archive' | string;
  url: string;
  file_name: string | null;
  size_bytes: number | null;
  mime_type: string | null;
  uploader_id: string | null;
  lesson_id: string | null;
  submission_id: string | null;
  created_at: string;
}

export interface SubmissionDataResponse {
  submission: SubmissionResponse;
  files: SubmissionFileResponse[];
}

export interface AssignmentStudentSubmissionFile {
  file_id: string;
  file_name: string | null;
  size_bytes: number | null;
  mime_type: string | null;
  download_url: string;
}

export interface AssignmentStudentSubmissionItem {
  user_id: string;
  first_name: string;
  last_name: string;
  middle_name: string | null;
  email: string;
  status: SubmissionStatus | 'not_submitted';
  submission_id: string | null;
  submitted_at: string | null;
  is_late: boolean;
  score: number | null;
  feedback: string | null;
  graded_at: string | null;
  file: AssignmentStudentSubmissionFile | null;
}

export interface GradeSubmissionPayload {
  score: number;
  feedback: string | null;
}
