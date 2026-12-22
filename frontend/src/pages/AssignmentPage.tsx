import { useCallback, useEffect, useState } from 'react';
import axios from 'axios';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '@/features/auth/AuthContext';
import { DashboardHeader } from '@/features/dashboard/components/DashboardHeader';
import { getCourse } from '@/features/course/api';
import {
  downloadSubmissionFile,
  getAssignmentData,
  getAssignmentStudentSubmissions,
  getSubmissionData,
  getSubmissions,
  uploadSubmission,
} from '@/features/assignment/api';
import { AssignmentDescriptionCard } from '@/features/assignment/components/AssignmentDescriptionCard';
import { AssignmentError } from '@/features/assignment/components/AssignmentError';
import { AssignmentSkeleton } from '@/features/assignment/components/AssignmentSkeleton';
import { AssignmentComments } from '@/features/assignment/components/AssignmentComments';
import { StudentWorkCard } from '@/features/assignment/components/StudentWorkCard';
import { TeacherGradingView } from '@/features/assignment/components/TeacherGradingView';
import type {
  AssignmentResponse,
  AssignmentRole,
  AssignmentStudentSubmissionItem,
  SubmissionFileResponse,
  SubmissionResponse,
} from '@/features/assignment/types';
import {
  formatAssignmentDeadline,
  mapSubmitError,
  MAX_FILE_SIZE_BYTES,
} from '@/features/assignment/utils';
import { ForbiddenPage } from '@/pages/ForbiddenPage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { ROUTES } from '@/shared/config/routes';

type LoadStatus = 'loading' | 'success' | 'error' | 'forbidden' | 'not_found';

export function AssignmentPage() {
  const { assignmentId = '' } = useParams();
  const { user, logout } = useAuth();
  return (
    <AssignmentContent
      key={assignmentId + ':' + user?.id}
      assignmentId={assignmentId}
      logout={logout}
      user={user}
    />
  );
}

function AssignmentContent({
  assignmentId,
  logout,
  user,
}: Pick<ReturnType<typeof useAuth>, 'logout' | 'user'> & {
  assignmentId: string;
}) {
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const [loadStatus, setLoadStatus] = useState<LoadStatus>('loading');
  const [loadErrorMessage, setLoadErrorMessage] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const [assignment, setAssignment] = useState<AssignmentResponse | null>(null);
  const [disciplineTitle, setDisciplineTitle] = useState<string | null>(null);
  const [courseRole, setCourseRole] = useState<AssignmentRole | null>(null);
  const [teacherStudents, setTeacherStudents] = useState<
    AssignmentStudentSubmissionItem[]
  >([]);
  const [submission, setSubmission] = useState<SubmissionResponse | null>(null);
  const [submittedFiles, setSubmittedFiles] = useState<
    SubmissionFileResponse[]
  >([]);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isFileTooLarge, setIsFileTooLarge] = useState(false);

  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isNetworkError, setIsNetworkError] = useState(false);

  const [isDownloadingId, setIsDownloadingId] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const userFullName = user
    ? [user.first_name, user.last_name].filter(Boolean).join(' ')
    : '';

  useEffect(() => {
    if (assignment?.title) {
      document.title = `${assignment.title} — Икс.Класс`;
    } else {
      document.title = 'Задание — Икс.Класс';
    }
  }, [assignment?.title]);

  useEffect(() => {
    if (!assignmentId) {
      return;
    }

    const controller = new AbortController();

    (async () => {
      try {
        const data = await getAssignmentData(assignmentId, controller.signal);
        setAssignment(data.assignment);

        let resolvedTitle = data.discipline_title ?? null;
        let resolvedRole: AssignmentRole | null = data.role ?? null;
        if (
          (!resolvedTitle || !resolvedRole) &&
          data.assignment.discipline_id
        ) {
          try {
            const course = await getCourse(
              data.assignment.discipline_id,
              controller.signal,
            );
            if (!resolvedTitle) resolvedTitle = course.title;
            if (!resolvedRole) {
              resolvedRole = (course.role as AssignmentRole) ?? null;
            }
          } catch {
            // Non-fatal fallback for breadcrumb/role
          }
        }
        setDisciplineTitle(resolvedTitle);
        setCourseRole(resolvedRole);

        setLoadErrorMessage(null);

        const isTeacher =
          resolvedRole === 'owner' || resolvedRole === 'teacher';

        if (isTeacher) {
          const studentList = await getAssignmentStudentSubmissions(
            assignmentId,
            controller.signal,
          );
          setTeacherStudents(studentList);
          setSubmission(null);
          setSubmittedFiles([]);
        } else {
          setTeacherStudents([]);
          try {
            const subsResp = await getSubmissions(
              assignmentId,
              controller.signal,
            );
            const ownSub =
              subsResp.items.find((item) => item.submitted_by === user?.id) ??
              subsResp.items[0] ??
              null;

            if (ownSub) {
              const detail = await getSubmissionData(
                ownSub.id,
                controller.signal,
              );
              setSubmission(detail.submission);
              setSubmittedFiles(detail.files ?? []);
            } else {
              setSubmission(null);
              setSubmittedFiles([]);
            }
          } catch (subErr) {
            if (axios.isCancel(subErr)) throw subErr;
            setSubmission(null);
            setSubmittedFiles([]);
            setLoadErrorMessage('Не удалось загрузить информацию о работе');
            setLoadStatus('error');
            return;
          }
        }

        setLoadStatus('success');
      } catch (err) {
        if (axios.isCancel(err)) return;
        if (axios.isAxiosError(err)) {
          const status = err.response?.status;
          if (status === 403) {
            setLoadStatus('forbidden');
            return;
          }
          if (status === 404) {
            setLoadStatus('not_found');
            return;
          }
        }
        setLoadStatus('error');
      }
    })();

    return () => {
      controller.abort();
    };
  }, [assignmentId, reloadKey, user?.id]);

  const handleLogout = useCallback(async () => {
    setIsLoggingOut(true);
    try {
      await logout();
    } finally {
      setIsLoggingOut(false);
    }
  }, [logout]);

  const handleFileSelect = useCallback((file: File) => {
    setSelectedFile(file);
    setSubmitError(null);
    setIsNetworkError(false);
    setIsFileTooLarge(file.size > MAX_FILE_SIZE_BYTES);
  }, []);

  const handleSubmit = useCallback(async () => {
    if (!assignmentId || !selectedFile || isFileTooLarge || isUploading) {
      return;
    }

    setIsUploading(true);
    setUploadProgress(15);
    setSubmitError(null);
    setIsNetworkError(false);

    try {
      const result = await uploadSubmission(
        assignmentId,
        selectedFile,
        (percent) => setUploadProgress(percent),
      );
      setUploadProgress(100);
      setSubmission(result.submission);
      setSubmittedFiles(result.files ?? []);
      setSelectedFile(null);
      setIsFileTooLarge(false);
    } catch (err) {
      const mapped = mapSubmitError(err);
      setSubmitError(mapped.message);
      setIsNetworkError(mapped.kind === 'network');
    } finally {
      setIsUploading(false);
    }
  }, [assignmentId, isFileTooLarge, isUploading, selectedFile]);

  const handleDownload = useCallback(async (file: SubmissionFileResponse) => {
    setDownloadError(null);
    setIsDownloadingId(file.id);
    try {
      await downloadSubmissionFile(file.id, file.file_name ?? 'file');
    } catch {
      setDownloadError('Не удалось скачать файл. Попробуйте ещё раз.');
    } finally {
      setIsDownloadingId(null);
    }
  }, []);

  if (loadStatus === 'forbidden') {
    return <ForbiddenPage />;
  }

  if (!assignmentId || loadStatus === 'not_found') {
    return <NotFoundPage />;
  }

  const courseHref = assignment?.discipline_id
    ? `/courses/${assignment.discipline_id}`
    : ROUTES.DASHBOARD;

  const teacher = courseRole === 'owner' || courseRole === 'teacher';

  return (
    <div className="min-h-screen bg-background">
      <DashboardHeader
        userFullName={userFullName}
        isLoggingOut={isLoggingOut}
        onLogout={handleLogout}
      />

      <main
        className={`mx-auto w-full max-w-[1440px] px-5 py-8 wrap-anywhere ${teacher ? 'sm:px-9 sm:pt-[33px] sm:pb-9' : 'sm:pl-11 sm:pr-11 xl:pr-[66px] sm:py-10'}`}
      >
        <nav
          aria-label="Хлебные крошки"
          className={`flex flex-wrap items-center gap-2 text-[15px] font-medium text-muted-foreground ${teacher ? 'mb-2' : 'mb-9'}`}
        >
          <Link
            to={ROUTES.DASHBOARD}
            className="hover:text-foreground hover:underline underline-offset-4"
          >
            Мои курсы
          </Link>
          <span aria-hidden="true">/</span>
          {disciplineTitle ? (
            <>
              <Link
                to={courseHref}
                className="hover:text-foreground hover:underline underline-offset-4"
              >
                {disciplineTitle}
              </Link>
              <span aria-hidden="true">/</span>
            </>
          ) : null}
          <span>Задания</span>
        </nav>

        {loadStatus === 'loading' && <AssignmentSkeleton />}

        {loadStatus === 'error' && (
          <AssignmentError
            message={loadErrorMessage ?? undefined}
            onRetry={() => {
              setLoadErrorMessage(null);
              setLoadStatus('loading');
              setReloadKey((k) => k + 1);
            }}
          />
        )}

        {loadStatus === 'success' && assignment && (
          <div className={teacher ? 'space-y-2.5' : 'space-y-9'}>
            <header className={teacher ? 'space-y-2.5' : 'space-y-9'}>
              <h1 className="text-[32px] font-bold leading-tight text-foreground sm:text-[36px] tracking-tight">
                {assignment.title}
              </h1>
              <p className="text-[17px] font-medium text-muted-foreground">
                {formatAssignmentDeadline(assignment.due_date)}
              </p>
            </header>

            {teacher ? (
              <TeacherGradingView
                assignment={assignment}
                students={teacherStudents}
                onStudentUpdated={(updated) => {
                  setTeacherStudents((prev) =>
                    prev.map((item) =>
                      item.user_id === updated.user_id ? updated : item,
                    ),
                  );
                }}
              />
            ) : (
              <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1.37fr)_minmax(340px,1fr)]">
                <AssignmentDescriptionCard
                  descriptionMarkdown={assignment.description_markdown}
                />

                <div className="min-w-0 space-y-4">
                  <StudentWorkCard
                    maxScore={assignment.max_score}
                    submission={submission}
                    submittedFiles={submittedFiles}
                    selectedFile={selectedFile}
                    isFileTooLarge={isFileTooLarge}
                    isUploading={isUploading}
                    uploadProgress={uploadProgress}
                    submitError={submitError}
                    isNetworkError={isNetworkError}
                    isDownloadingId={isDownloadingId}
                    downloadError={downloadError}
                    onFileSelect={handleFileSelect}
                    onSubmit={handleSubmit}
                    onDownload={handleDownload}
                  />

                  {user && (
                    <AssignmentComments
                      assignmentId={assignmentId}
                      studentId={user.id}
                      studentName={userFullName}
                      answer={submission?.answer_text}
                      feedback={submission?.feedback}
                    />
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
