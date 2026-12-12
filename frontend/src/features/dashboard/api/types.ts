export type CourseRole = 'owner' | 'teacher' | 'student';
export type DisciplineType = 'module' | 'core' | 'elective';
export type DisciplineStatus = 'draft' | 'published' | 'archived';
export type DeadlineSubmissionStatus = 'not_submitted' | 'submitted' | 'graded';

export interface CourseItem {
  id: string;
  title: string;
  discipline_type: DisciplineType;
  status: DisciplineStatus;
  description: string | null;
  ends_at: string | null;
  module_id: string | null;
  author_id: string;
  cover_file_id: string | null;
  created_at: string;
  updated_at: string | null;
  role: CourseRole | null;
  team_id: string | null;
  author_first_name: string;
  author_last_name: string;
}

export interface CreateCoursePayload {
  title: string;
  description?: string | null;
  status: 'draft' | 'published';
  author_id: string;
  discipline_type?: DisciplineType;
}

export interface CourseCreatedResponse {
  id: string;
  title: string;
  discipline_type: DisciplineType;
  status: DisciplineStatus;
  description: string | null;
  ends_at: string | null;
  module_id: string | null;
  author_id: string;
  cover_file_id: string | null;
  created_at: string;
  updated_at: string | null;
  invite_code: string;
}

export interface InvitationAcceptanceResponse {
  invitation_id: string | null;
  discipline_id: string | null;
  module_id: string | null;
  course_ids: string[];
  role: 'student' | 'teacher';
  already_accepted: boolean;
}

export interface DeadlineItem {
  assignment_id: string;
  title: string;
  due_date: string;
  discipline_id: string;
  discipline_title: string;
  course_role: CourseRole;
  submission_status: DeadlineSubmissionStatus | null;
}

export interface RecentSubmissionItem {
  submission_id: string;
  assignment_id: string;
  assignment_title: string;
  discipline_id: string;
  discipline_title: string;
  student_id: string;
  student_first_name: string;
  student_last_name: string;
  submitted_at: string;
  is_late: boolean;
  status: 'submitted' | 'graded';
}

export interface AlreadyMemberErrorBody {
  detail?: string;
  discipline_id?: string | null;
}

export interface JoinCourseError {
  message: string;
  alreadyMemberDisciplineId?: string;
}

export type AsyncResourceStatus = 'loading' | 'success' | 'error';

export interface AsyncResourceState<T> {
  status: AsyncResourceStatus;
  data: T;
  isFetching: boolean;
}
